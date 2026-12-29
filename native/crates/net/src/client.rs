//! A game's network thread: joins a host, sends the player's input, keeps
//! the copies of the world, and comes back when the connection breaks.
use super::*;
use delivery::{Inbox, Outbox};
use packets::{Input, Offer, Resume};
use replication::{codec, Kind, Replicas};

/// Without a word from the host over any path for this long, the
/// connection is broken (the host sends 20 times a second).
const SILENCE: Duration = Duration::from_secs(4);
const PROBE_EVERY: Duration = Duration::from_millis(300);
/// UDP works while probes came back this recently: four tries.
const UDP_FRESH: Duration = Duration::from_millis(1250);
/// After coming back, copies the host did not mention by then are gone.
const SETTLE: Duration = Duration::from_secs(2);
/// Events kept for the game while it is busy, such as loading.
const MAX_UNREAD: usize = 32 * 1024;

/// Why a connection ended.
enum End {
    /// The host said no, or broke the rules. Coming back would not help.
    Refused(io::Error),
    Broken(io::Error),
}
impl From<io::Error> for End {
    fn from(error: io::Error) -> Self {
        match error.kind() {
            io::ErrorKind::InvalidData => Self::Refused(error),
            _ => Self::Broken(error),
        }
    }
}
fn refused(reason: impl Into<String>) -> End {
    End::Refused(io::Error::other(reason.into()))
}

/// What a session keeps while its connection changes.
struct Place {
    id: u32,
    /// The host speaks `net2`.
    modern: bool,
    secret: String,
    grace: Duration,
    outbox: Outbox,
    inbox: Inbox,
    replicas: Replicas,
    /// Script bundles: requested hashes in order, and the one arriving.
    wanted: VecDeque<String>,
    receiving: Vec<u8>,
}
/// The UDP side of a connection.
struct Path {
    socket: UdpSocket,
    datagrams: secure::Datagrams,
    probes: VecDeque<(u32, Instant)>,
    next_probe: Instant,
    answered: Option<Instant>,
    heard: Instant,
    traffic: (u64, u64),
}
impl Path {
    fn open(to: SocketAddr, datagrams: secure::Datagrams) -> io::Result<Self> {
        let any = if to.is_ipv4() { "0.0.0.0:0" } else { "[::]:0" };
        let socket = UdpSocket::bind(any)?;
        socket.connect(to)?;
        socket.set_nonblocking(true)?;
        Ok(Self {
            socket,
            datagrams,
            probes: VecDeque::new(),
            next_probe: Instant::now(),
            answered: None,
            heard: Instant::now(),
            traffic: (0, 0),
        })
    }
    fn works(&self) -> bool {
        self.answered.is_some_and(|at| at.elapsed() < UDP_FRESH)
    }
    fn send(&mut self, id: u32, data: &[u8]) {
        let packet = self.datagrams.seal(id, data);
        self.traffic.1 += packet.len() as u64;
        // A refused packet is a lost packet.
        let _ = self.socket.send(&packet);
    }
    fn probe(&mut self, id: u32, number: u32) {
        self.probes.push_back((number, Instant::now()));
        if self.probes.len() > 8 {
            self.probes.pop_front();
        }
        let mut probe = vec![packets::PROBE];
        probe.extend(number.to_le_bytes());
        self.send(id, &probe);
    }
    /// The host's snapshots and voices, and the round trip when a probe came back.
    fn receive(&mut self, buffer: &mut [u8]) -> (Vec<Vec<u8>>, Option<Duration>) {
        let (mut snapshots, mut round_trip) = (Vec::new(), None);
        for _ in 0..256 {
            let size = match self.socket.recv(buffer) {
                Ok(size) => size,
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => break,
                // "Port unreachable" from the other side; not fatal.
                Err(_) => continue,
            };
            let Some((data, _)) = self.datagrams.open(&buffer[..size]) else {
                continue;
            };
            self.traffic.0 += size as u64;
            self.heard = Instant::now();
            match data.split_first() {
                Some((&(packets::SNAPSHOT | packets::VOICE_FROM), _)) => snapshots.push(data),
                Some((&packets::PROBE_REPLY, number)) => {
                    let sent = self.probes.iter().find(|(n, _)| n.to_le_bytes() == number);
                    if let Some((_, sent)) = sent {
                        round_trip = Some(sent.elapsed());
                        self.answered = Some(Instant::now());
                    }
                }
                _ => {}
            }
        }
        (snapshots, round_trip)
    }
}

pub(super) struct Game<'a> {
    /// The host as shown to the player.
    pub address: SocketAddr,
    /// Where the host's UDP port is, when there can be one.
    pub udp: Option<SocketAddr>,
    pub name: String,
    pub fingerprint: Option<String>,
    pub stop: &'a AtomicBool,
    pub local: &'a Mutex<Pose>,
    pub report: &'a Mutex<Report>,
    pub mail: &'a Mailbox,
}
impl Game<'_> {
    /// Play until the player leaves (`Ok`) or the session is over.
    pub fn run(&self, mut connect: impl FnMut() -> io::Result<TcpStream>) -> io::Result<()> {
        let mut place = None;
        let mut stream = connect()?;
        let mut lost: Option<Instant> = None;
        loop {
            let error = match self.connection(stream, &mut place, &mut lost) {
                Ok(()) => return Ok(()),
                Err(End::Refused(error)) => return Err(error),
                Err(End::Broken(error)) => error,
            };
            let Some(kept) = place.as_ref().filter(|p| !p.secret.is_empty()) else {
                return Err(error);
            };
            let since = *lost.get_or_insert_with(Instant::now);
            {
                let mut report = self.report.lock().unwrap();
                report.reconnecting = true;
                report.round_trip = None;
                report.status = "Connection lost. Reconnecting...".into();
                report.revision = report.revision.wrapping_add(1);
            }
            let mut pause = Duration::from_millis(250);
            stream = loop {
                let until = Instant::now() + pause;
                while Instant::now() < until {
                    if self.stop.load(Ordering::Relaxed) {
                        return Ok(());
                    }
                    thread::sleep(Duration::from_millis(20));
                }
                if since.elapsed() >= kept.grace {
                    return Err(error);
                }
                match connect() {
                    Ok(stream) => break stream,
                    // Nobody is there any more, so nor is the player's place.
                    Err(e)
                        if matches!(
                            e.kind(),
                            io::ErrorKind::ConnectionRefused | io::ErrorKind::Other
                        ) =>
                    {
                        return Err(error);
                    }
                    Err(_) => {}
                }
                pause = (pause * 2).min(Duration::from_secs(3));
            };
        }
    }
    /// One connection from `Hello` to its end.
    fn connection(
        &self,
        stream: TcpStream,
        place: &mut Option<Place>,
        lost: &mut Option<Instant>,
    ) -> Result<(), End> {
        let mail = self.mail;
        let mut wire = Wire::new(stream)?;
        // Without a player secret there is nothing to sign: no identity check.
        let client_nonce = IDENTITY_SECRET.get().map(|_| identity::nonce());
        let exchange = secure::Exchange::generate();
        let client_kx = exchange.public_hex();
        let mut exchange = Some(exchange);
        let resume = place.as_ref().map(|p| Resume {
            id: p.id,
            proof: delivery::resume_proof(&p.secret, p.id, &client_kx),
            received: p.inbox.last,
        });
        wire.queue(&Message::Hello {
            version: VERSION,
            name: self.name.clone(),
            resources: self.fingerprint.clone(),
            nonce: client_nonce.clone(),
            traffic: true,
            kx: client_kx.clone(),
            net2: (!mail.older_game.load(Ordering::Relaxed)).then_some(Offer {
                resume,
                voice: true,
            }),
        })?;
        let mut welcomed = false;
        let mut path: Option<Path> = None;
        let mut buffer = vec![0_u8; 2048];
        let mut host_traffic = false;
        let mut traffic_tick = false;
        let mut next_tick = Instant::now();
        let mut next_ping = Instant::now();
        let mut ping: Option<(u64, Instant)> = None;
        let mut nonce = 0_u64;
        let mut input_seq = 0_u32;
        // Frames of speech sent, and who the host knows they are for.
        let mut spoken = 0_u16;
        let mut told = voice::Targets::default();
        let mut voice_range = 0_u8;
        let mut settle: Option<Instant> = None;
        // For `Quality`: when it was last worked out, bytes so far, and
        // snapshots received and the number they started from.
        let mut judged = (Instant::now(), (0_u64, 0_u64));
        let mut counted = (0_u32, 0_u32);
        while !self.stop.load(Ordering::Relaxed) {
            let heard = path.as_ref().map_or(wire.last, |p| p.heard.max(wire.last));
            let silent = if welcomed && place.as_ref().is_some_and(|p| p.modern) {
                heard.elapsed() > SILENCE
            } else {
                false
            };
            if silent || wire.last.elapsed() > TIMEOUT {
                return Err(End::Broken(io::ErrorKind::TimedOut.into()));
            }
            let mut snapshots = Vec::new();
            for message in wire.read()? {
                if !welcomed {
                    match message {
                        Message::Welcome {
                            id,
                            challenge,
                            traffic,
                            kx,
                            net2,
                            ..
                        } if id != 0 => {
                            let Some(mut keys) = exchange.take().and_then(|e| e.finish(&kx, true))
                            else {
                                return Err(refused(
                                    "The server did not set up an encrypted connection.",
                                ));
                            };
                            let datagrams = keys.datagrams.take().expect("fresh keys");
                            wire.keys = Some(keys);
                            welcomed = true;
                            host_traffic = traffic;
                            voice_range = net2.as_ref().map_or(0, |n| n.voice);
                            self.report.lock().unwrap().voice_range =
                                f32::from(voice_range) / 2.0;
                            if let Some(old) = place {
                                // The host must prove it is the same one.
                                let resumed = net2.as_ref().and_then(|n| n.resumed.as_ref());
                                let proof = delivery::resumed_proof(&old.secret, &client_kx, &kx);
                                let Some(resumed) =
                                    resumed.filter(|r| r.proof == proof && id == old.id)
                                else {
                                    return Err(refused("The server failed its identity check."));
                                };
                                old.outbox.resume(resumed.received);
                                old.inbox.told = old.inbox.last;
                                old.replicas.restart();
                                settle = Some(Instant::now());
                                // The bundle that was arriving starts over.
                                old.receiving.clear();
                                for sha256 in old.wanted.clone() {
                                    wire.queue(&Message::ScriptFile { sha256 })?;
                                }
                                *lost = None;
                                let mut report = self.report.lock().unwrap();
                                report.reconnecting = false;
                                report.status = format!("Connected to {}", self.address);
                                report.revision = report.revision.wrapping_add(1);
                            } else {
                                self.answer(
                                    &mut wire,
                                    challenge,
                                    id,
                                    client_nonce.as_deref(),
                                    &client_kx,
                                    &kx,
                                )?;
                                *place = Some(Place {
                                    id,
                                    modern: net2.is_some(),
                                    secret: String::new(),
                                    grace: Duration::from_secs(
                                        net2.as_ref().map_or(0, |n| n.grace.min(300)).into(),
                                    ),
                                    outbox: Outbox::default(),
                                    inbox: Inbox::default(),
                                    replicas: Replicas::default(),
                                    wanted: VecDeque::new(),
                                    receiving: Vec::new(),
                                });
                            }
                            if let Some(to) = self.udp.filter(|_| net2.is_some_and(|n| n.udp)) {
                                path = Path::open(to, datagrams).ok();
                            }
                        }
                        Message::Queued { position } if place.is_none() && position > 0 => {
                            let status = format!("Server full: in queue, position {position}");
                            publish(self.report, &status, false, 0, Vec::new());
                        }
                        Message::Reject(reason) => return Err(refused(reason)),
                        _ => return Err(End::Refused(invalid())),
                    }
                    continue;
                }
                let Some(place) = place.as_mut() else {
                    return Err(End::Refused(invalid()));
                };
                match message {
                    Message::Binary(data) if place.modern => snapshots.push(data),
                    Message::Secret(secret) if place.modern => place.secret = secret,
                    Message::Channels(channels) if place.modern => {
                        *mail.voice.channels.lock().unwrap() = channels;
                    }
                    Message::Received(number) if place.modern => place.outbox.confirm(number),
                    Message::Leave if place.modern => {
                        return Err(End::Refused(io::ErrorKind::UnexpectedEof.into()))
                    }
                    Message::Numbered {
                        number,
                        name,
                        payload,
                    } if place.modern => match place.inbox.receive(number) {
                        Some(true) => self.event(name, payload)?,
                        Some(false) => {}
                        None => return Err(End::Refused(invalid())),
                    },
                    Message::Event { name, payload } if !place.modern => {
                        self.event(name, payload)?
                    }
                    Message::Snapshot(peers) if !place.modern => {
                        self.old_snapshot(place.id, peers)?
                    }
                    Message::TrafficOf { owner, cars } if host_traffic => {
                        if !valid_traffic(&cars) || owner == place.id {
                            return Err(End::Refused(invalid()));
                        }
                        mail.traffic_in
                            .lock()
                            .unwrap()
                            .insert(owner, (Instant::now(), cars));
                    }
                    Message::Pong(reply) => match ping.take() {
                        Some((expected, sent)) if expected == reply => {
                            if !path.as_ref().is_some_and(Path::works) {
                                self.report.lock().unwrap().round_trip = Some(sent.elapsed());
                            }
                        }
                        _ => return Err(End::Refused(invalid())),
                    },
                    Message::ResourceChunk {
                        sha256,
                        offset,
                        data,
                        done,
                    } if place.wanted.front() == Some(&sha256) => {
                        let receiving = &mut place.receiving;
                        if offset != receiving.len()
                            || data.len() > 2048
                            || receiving.len() + data.len() > MAX_SCRIPT_BYTES
                            || (data.is_empty() && !done)
                        {
                            return Err(End::Refused(invalid()));
                        }
                        receiving.extend(data);
                        if done {
                            place.wanted.pop_front();
                            let bytes = std::mem::take(&mut place.receiving);
                            if resources::hash(&bytes) == sha256 {
                                mail.script_files.lock().unwrap().push((sha256, bytes));
                            }
                        }
                    }
                    Message::Reject(reason) => return Err(refused(reason)),
                    _ => return Err(End::Refused(invalid())),
                }
            }
            if let Some(path) = &mut path {
                let (packets, round_trip) = path.receive(&mut buffer);
                snapshots.extend(packets);
                if round_trip.is_some() {
                    self.report.lock().unwrap().round_trip = round_trip;
                }
            }
            let Some(place) = place.as_mut().filter(|_| welcomed) else {
                wire.flush()?;
                thread::sleep(Duration::from_millis(5));
                continue;
            };
            let revision = place.replicas.revision;
            let mut newest = None;
            for data in snapshots {
                let data = match data.split_first() {
                    Some((&packets::SNAPSHOT, data)) => data,
                    Some((&packets::VOICE_FROM, data)) => {
                        if let Some(frame) = voice::read_from(data) {
                            mail.voice.hear(frame);
                        }
                        continue;
                    }
                    _ => return Err(End::Refused(invalid())),
                };
                // `Err`: overtook the packet it builds on. The host sends
                // it again, because it stays unconfirmed.
                if let Ok(Some(header)) = place.replicas.apply(data) {
                    counted.0 += 1;
                    newest = Some(header.server_ms);
                }
            }
            if settle.is_some_and(|at| at.elapsed() > SETTLE) {
                settle = None;
                place.replicas.drop_stale();
                newest = newest.or(Some(0));
            }
            if let Some(server_ms) = newest {
                self.show(place, server_ms, revision != place.replicas.revision)?;
            }
            for sha256 in std::mem::take(&mut *mail.script_requests.lock().unwrap()) {
                if place.wanted.len() < MAX_SCRIPT_REQUESTS && !place.wanted.contains(&sha256) {
                    let request = Message::ScriptFile {
                        sha256: sha256.clone(),
                    };
                    if wire.queue(&request).is_ok() {
                        place.wanted.push_back(sha256);
                    }
                }
            }
            for outbound in mail.take() {
                if let Outbound::Event { name, payload, .. } = outbound {
                    if !place.outbox.push(&name, &payload) {
                        return Err(refused("The connection is too slow to play."));
                    }
                }
            }
            self.send_events(&mut wire, place)?;
            let said = mail.voice.said();
            if voice_range > 0 {
                let targets = mail.voice.targets.lock().unwrap().clone();
                if targets != told && wire.queue(&Message::Speak(targets.clone())).is_ok() {
                    told = targets;
                }
                for (range, opus) in said {
                    spoken = spoken.wrapping_add(1);
                    let frame = voice::write(spoken, range, &opus);
                    match path.as_mut().filter(|p| p.works()) {
                        Some(path) => path.send(place.id, &frame),
                        None if !voice::too_late(&wire) => wire.queue_bytes(&frame)?,
                        None => {}
                    }
                }
            }
            if Instant::now() >= next_tick {
                next_tick = Instant::now() + TICK;
                let pose = *self.local.lock().unwrap();
                if place.modern {
                    input_seq = input_seq.wrapping_add(1).max(1);
                    let udp = path.as_mut().filter(|p| p.works());
                    let input = Input {
                        seq: input_seq,
                        ack: place.replicas.ack,
                        hears_udp: udp.is_some(),
                        correction: mail.corrected.load(Ordering::Relaxed),
                        pose,
                        moves: mail.moves.lock().unwrap().values().copied().collect(),
                    }
                    .write();
                    match udp {
                        Some(path) => path.send(place.id, &input),
                        None if wire.backlog() < 8 * 1024 => wire.queue_bytes(&input)?,
                        None => {}
                    }
                } else {
                    wire.queue(&Message::Pose(pose))?;
                }
                traffic_tick = !traffic_tick;
                if host_traffic && traffic_tick && wire.backlog() < MAX_FRAME {
                    let cars = mail.traffic_out.lock().unwrap().clone();
                    wire.queue(&Message::Traffic(cars))?;
                }
            }
            if let Some(path) = path.as_mut().filter(|p| Instant::now() >= p.next_probe) {
                path.next_probe = Instant::now() + PROBE_EVERY;
                nonce = nonce.wrapping_add(1);
                path.probe(place.id, nonce as u32);
            }
            if ping.is_none() && Instant::now() >= next_ping {
                nonce = nonce.wrapping_add(1);
                ping = Some((nonce, Instant::now()));
                next_ping = Instant::now() + Duration::from_secs(1);
                wire.queue(&Message::Ping(nonce))?;
            }
            if judged.0.elapsed() >= Duration::from_secs(2) {
                let seconds = judged.0.elapsed().as_secs_f32();
                let udp = path.as_ref().map_or((0, 0), |p| p.traffic);
                let total = (wire.traffic.0 + udp.0, wire.traffic.1 + udp.1);
                let latest = place.replicas.ack.latest;
                let sent = latest.wrapping_sub(counted.1);
                let mut report = self.report.lock().unwrap();
                report.quality = Quality {
                    udp: path.as_ref().is_some_and(Path::works),
                    loss: if counted.1 == 0 || sent == 0 {
                        0.0
                    } else {
                        (1.0 - counted.0 as f32 / sent as f32).clamp(0.0, 1.0)
                    },
                    down: ((total.0 - judged.1 .0) as f32 / seconds) as u32,
                    up: ((total.1 - judged.1 .1) as f32 / seconds) as u32,
                };
                counted = (0, latest);
                judged = (Instant::now(), total);
            }
            wire.flush()?;
            thread::sleep(Duration::from_millis(5));
        }
        // Say goodbye, so the host does not keep the place.
        if place.as_ref().is_some_and(|p| p.modern) && welcomed {
            say_goodbye(vec![&mut wire]);
        }
        Ok(())
    }
    /// Sign the server's challenge, once it proved it holds its own key.
    fn answer(
        &self,
        wire: &mut Wire,
        challenge: Option<Challenge>,
        id: u32,
        client_nonce: Option<&str>,
        client_kx: &str,
        server_kx: &str,
    ) -> Result<(), End> {
        let (Some(secret), Some(client), Some(challenge)) =
            (IDENTITY_SECRET.get(), client_nonce, challenge)
        else {
            return Ok(());
        };
        if !identity::verify_welcome(
            &challenge.server_key,
            client,
            &challenge.nonce,
            id,
            client_kx,
            &server_kx.to_ascii_lowercase(),
            &challenge.proof,
        ) {
            return Err(refused("The server failed its identity check."));
        }
        let legacy = challenge
            .legacy_salt
            .as_deref()
            .map(|salt| legacy_identity(secret, salt));
        let (key, signature) = identity::sign_auth(
            secret,
            &challenge.server_key,
            client,
            &challenge.nonce,
            id,
            legacy.as_deref(),
        );
        wire.queue(&Message::Auth {
            key,
            signature,
            legacy,
        })?;
        Ok(())
    }
    fn event(&self, name: String, payload: String) -> Result<(), End> {
        if !valid_event(&name, &payload) {
            return Err(End::Refused(invalid()));
        }
        let mut inbox = self.mail.inbox.lock().unwrap();
        if inbox.len() >= MAX_UNREAD {
            return Err(refused("Too many server events waited for the game."));
        }
        inbox.push_back(NetEvent {
            source: 0,
            name,
            payload,
        });
        Ok(())
    }
    fn send_events(&self, wire: &mut Wire, place: &mut Place) -> io::Result<()> {
        while wire.backlog() < MAX_FRAME * 2 {
            let Some(event) = place.outbox.next() else {
                break;
            };
            let (name, payload) = (event.name.clone(), event.payload.clone());
            wire.queue(&if place.modern {
                Message::Numbered {
                    number: event.number,
                    name,
                    payload,
                }
            } else {
                Message::Event { name, payload }
            })?;
            place.outbox.took(place.modern);
        }
        if place.inbox.told != place.inbox.last && wire.backlog() < MAX_FRAME * 2 {
            place.inbox.told = place.inbox.last;
            wire.queue(&Message::Received(place.inbox.last))?;
        }
        Ok(())
    }
    /// Publish the copies of the world for the render thread.
    fn show(&self, place: &Place, server_ms: u32, entities_changed: bool) -> Result<(), End> {
        let mut peers = Vec::new();
        let mut times = HashMap::new();
        let mut correction = None;
        for (id, replica) in place
            .replicas
            .iter()
            .filter(|(_, r)| r.kind == Kind::Player)
        {
            let Some((name, mut pose)) = codec::read_pose(&replica.fields) else {
                return Err(End::Refused(invalid()));
            };
            if id == place.id {
                // The host leaves out what this game told it, except as a
                // passenger: then the car decides where they are.
                if pose.ride.is_none() {
                    pose = Pose {
                        ride_reply: pose.ride_reply,
                        ..*self.local.lock().unwrap()
                    };
                }
                correction = codec::read_correction(&replica.fields);
            }
            times.insert(id, replica.time);
            peers.push(Peer { id, name, pose });
        }
        peers.sort_by_key(|p| p.id);
        let joined = peers.iter().any(|p| p.id == place.id);
        let entities = (entities_changed || self.report.lock().unwrap().entities.is_none()).then(
            || -> Option<Vec<_>> {
                let mut list = Vec::new();
                for (id, replica) in place.replicas.iter() {
                    let kind = match replica.kind {
                        Kind::Player => continue,
                        Kind::Vehicle => entities::EntityKind::Vehicle,
                        Kind::Ped => entities::EntityKind::Ped,
                        Kind::Object => entities::EntityKind::Object,
                    };
                    list.push((codec::read_entity(id, kind, &replica.fields)?, replica.time));
                }
                list.sort_by_key(|(e, _)| e.state.handle);
                Some(list)
            },
        );
        let mut report = self.report.lock().unwrap();
        if let Some(entities) = entities {
            let Some(entities) = entities else {
                return Err(End::Refused(invalid()));
            };
            report.entities = Some(Arc::new(entities));
            report.entities_revision += 1;
        }
        if server_ms != 0 {
            report.server_time = Some((server_ms, Instant::now()));
        }
        report.connected = joined;
        report.status = format!("Connected to {}", self.address);
        report.local_id = place.id;
        report.peers = peers;
        report.times = times;
        report.correction = correction;
        report.revision = report.revision.wrapping_add(1);
        Ok(())
    }
    fn old_snapshot(&self, id: u32, peers: Vec<Peer>) -> Result<(), End> {
        if peers.len() > MAX_PLAYERS
            || peers.is_empty()
            || !peers.iter().any(|p| p.id == id)
            || peers.iter().any(|p| !p.pose.valid() || p.name.len() > 96)
            || peers
                .iter()
                .enumerate()
                .any(|(i, p)| peers[..i].iter().any(|other| other.id == p.id))
        {
            return Err(End::Refused(invalid()));
        }
        let status = format!("Connected to {}", self.address);
        publish(self.report, &status, true, id, peers);
        Ok(())
    }
}
