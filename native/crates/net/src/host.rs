//! The host's network thread: membership, checks, and what each player gets.
use super::*;
use packets::{Accept, Input, Offer, Resume, Resumed};
use replication::{codec, later, Fields, Focus, Kind, Placement, Viewer, World};

/// Players this near see each other's every move; the rest of the bucket
/// only gets a position now and then, for player lists and maps.
const PLAYER_RANGE: f32 = 500.0;
/// A place the player may go to alone counts this far around it, metres.
const SAFE_RADIUS: f32 = 15.0;
/// Snapshots wait while this much is still queued on a TCP connection:
/// a newer one is worth more than a longer queue.
const FULL_ENOUGH: usize = 8 * 1024;
/// Events handed to a connection at a time, leaving room for the rest.
const EVENT_ROOM: usize = MAX_FRAME * 2;
/// Without input for this long over UDP, answer over TCP too.
const QUIET: Duration = Duration::from_secs(1);

/// TCP and UDP on the same port. UDP is a bonus: without it, everything
/// goes over TCP.
pub(super) fn bind(address: SocketAddr) -> io::Result<(TcpListener, Option<UdpSocket>)> {
    // Port 0 picks a port that is free for one of them and may be taken for the
    // other. Windows keeps whole ranges from one of them and hands out ports in
    // order, so take turns in who picks.
    for attempt in 0..if address.port() == 0 { 16 } else { 1 } {
        let pair = if attempt % 2 == 0 {
            let listener = TcpListener::bind(address)?;
            UdpSocket::bind(listener.local_addr()?).map(|socket| (listener, socket))
        } else {
            UdpSocket::bind(address).and_then(|socket| {
                let listener = TcpListener::bind(socket.local_addr()?)?;
                Ok((listener, socket))
            })
        };
        if let Ok((listener, socket)) = pair {
            listener.set_nonblocking(true)?;
            if socket.set_nonblocking(true).is_ok() {
                return Ok((listener, Some(socket)));
            }
        }
    }
    let listener = TcpListener::bind(address)?;
    listener.set_nonblocking(true)?;
    Ok((listener, None))
}

/// The part of a player's connection that games with `net2` have.
struct Link {
    datagrams: secure::Datagrams,
    /// Where their UDP packets come from.
    address: Option<SocketAddr>,
    /// They told us our UDP packets arrive.
    hears_udp: bool,
    input_seq: u32,
    input_at: Instant,
    viewer: Viewer,
    /// Proves that a reconnecting game is this player.
    secret: String,
    /// The one before: the new one may not have arrived.
    old_secret: Option<String>,
    inbox: delivery::Inbox,
    correction: Option<Correction>,
}
impl Link {
    fn new(datagrams: secure::Datagrams) -> Self {
        Self {
            datagrams,
            address: None,
            hears_udp: false,
            input_seq: 0,
            input_at: Instant::now(),
            viewer: Viewer::default(),
            secret: identity::nonce(),
            old_secret: None,
            inbox: Default::default(),
            correction: None,
        }
    }
    /// The secret a reconnecting game proved to hold.
    fn proven(&self, resume: &Resume, kx: &str) -> Option<&str> {
        [Some(&self.secret), self.old_secret.as_ref()]
            .into_iter()
            .flatten()
            .find(|s| delivery::resume_proof(s, resume.id, kx) == resume.proof)
            .map(String::as_str)
    }
}
struct Guest {
    wire: Wire,
    peer: Peer,
    ready: bool,
    hello: bool,
    assets: bool,
    transfer: Option<(String, Arc<[u8]>, usize)>,
    scripts: VecDeque<String>,
    /// Events the guest may still send now, and when that was counted.
    allowance: (Instant, f32),
    /// (client nonce, server nonce) while the identity check is open.
    challenge: Option<(String, String)>,
    /// When `Hello` arrived, for the identity deadline.
    hello_at: Instant,
    movement: movement::Tracker,
    /// The `Hello` of a player waiting in the join queue, and since when.
    waiting: Option<(Box<Message>, Instant)>,
    /// When the queue position was last sent.
    queue_told: Instant,
    identity: Option<PlayerIdentity>,
    /// Shares traffic, and the traffic it last sent.
    traffic_ok: bool,
    traffic: Vec<TrafficPose>,
    /// Script events on their way to this player.
    outbox: delivery::Outbox,
    voice: voice::Speaker,
    link: Option<Link>,
    /// Opened UDP packets, to be handled with the TCP messages.
    packets: Vec<Vec<u8>>,
    /// The connection broke; the place is kept for a while.
    offline: Option<Instant>,
    /// This connection wants to take over an earlier one: the request and
    /// the connection's key.
    resume: Option<(Resume, String)>,
}
impl Guest {
    fn new(wire: Wire, id: u32) -> Self {
        Self {
            wire,
            peer: Peer {
                id,
                name: String::new(),
                pose: Pose::default(),
            },
            ready: false,
            hello: false,
            assets: false,
            transfer: None,
            scripts: VecDeque::new(),
            allowance: (Instant::now(), EVENT_BURST),
            challenge: None,
            hello_at: Instant::now(),
            movement: movement::Tracker::default(),
            waiting: None,
            queue_told: Instant::now(),
            identity: None,
            traffic_ok: false,
            traffic: Vec::new(),
            outbox: Default::default(),
            voice: Default::default(),
            link: None,
            packets: Vec::new(),
            offline: None,
            resume: None,
        }
    }
    fn quality(&self) -> Option<LinkQuality> {
        let link = self.link.as_ref()?;
        let (ping, loss) = link.viewer.quality();
        Some(LinkQuality {
            ping,
            loss,
            udp: link.hears_udp && link.input_at.elapsed() < QUIET,
            connected: self.offline.is_none(),
        })
    }
    /// The connection broke. Whether to keep the player's place.
    fn lost(&mut self, mail: &Mailbox) -> bool {
        if self.link.is_none() || !self.ready || mail.grace.load(Ordering::Relaxed) == 0 {
            return false;
        }
        self.offline = Some(Instant::now());
        self.traffic.clear();
        self.packets.clear();
        self.transfer = None;
        self.scripts.clear();
        // They stand still meanwhile.
        self.peer.pose.speed = 0.0;
        self.peer.pose.moving = false;
        if let Some(car) = &mut self.peer.pose.vehicle {
            car.speed = 0.0;
        }
        mail.link_change(self.peer.id, LinkChange::Lost);
        true
    }
    /// Continue on a new connection, whose `Hello` proved to be this player.
    fn resume(&mut self, wire: Wire, resume: &Resume, client_kx: &str, mail: &Mailbox) -> bool {
        let Some(old) = &self.link else {
            return false;
        };
        let Some(secret) = old.proven(resume, client_kx) else {
            return false;
        };
        let exchange = secure::Exchange::generate();
        let server_kx = exchange.public_hex();
        let Some(mut keys) = exchange.finish(client_kx, false) else {
            return false;
        };
        let resumed = Resumed {
            proof: delivery::resumed_proof(secret, client_kx, &server_kx),
            received: old.inbox.last,
        };
        let link = Link {
            inbox: delivery::Inbox {
                last: old.inbox.last,
                told: old.inbox.last,
            },
            correction: old.correction,
            old_secret: Some(secret.to_string()),
            ..Link::new(keys.datagrams.take().expect("fresh keys"))
        };
        let secret = Message::Secret(link.secret.clone());
        self.link = Some(link);
        self.wire = wire;
        self.wire.last = Instant::now();
        // How far they may have walked meanwhile counts from the break.
        let pose = &self.peer.pose;
        let at = pose.vehicle.filter(|_| pose.driving);
        self.movement.back_to(
            self.offline.unwrap_or(self.wire.last),
            at.map_or(pose.position, |c| c.position),
            pose.driving,
        );
        self.outbox.resume(resume.received);
        self.voice.told = 0;
        // Without `Lost` first: the game noticed the break before we did.
        if self.offline.take().is_some() {
            mail.link_change(self.peer.id, LinkChange::Back);
        }
        let welcome = Message::Welcome {
            id: self.peer.id,
            salt: String::new(),
            challenge: None,
            traffic: !mail.lockdown.load(Ordering::Relaxed),
            kx: server_kx,
            net2: Some(Accept {
                resumed: Some(resumed),
                ..accept(mail)
            }),
        };
        if self.wire.queue(&welcome).is_err() {
            return false;
        }
        self.wire.keys = Some(keys);
        self.wire.queue(&secret).is_ok()
    }
    /// One frame of somebody's voice; lost when the line is busy.
    fn send_voice(&mut self, frame: &[u8], socket: Option<&UdpSocket>) {
        let Some(link) = &mut self.link else { return };
        let udp = socket
            .zip(link.address)
            .filter(|_| link.hears_udp && link.input_at.elapsed() < QUIET);
        if let Some((socket, address)) = udp {
            let packet = link.datagrams.seal(self.peer.id, frame);
            self.wire.traffic.1 += packet.len() as u64;
            let _ = socket.send_to(&packet, address);
        } else if !voice::too_late(&self.wire) {
            let _ = self.wire.queue_bytes(frame);
        }
    }
    /// Hand waiting events to the connection, as far as there is room.
    fn send_events(&mut self) -> io::Result<()> {
        let keep = self.link.is_some();
        while self.wire.backlog() < EVENT_ROOM {
            let Some(event) = self.outbox.next() else {
                break;
            };
            let (name, payload) = (event.name.clone(), event.payload.clone());
            self.wire.queue(&if keep {
                Message::Numbered {
                    number: event.number,
                    name,
                    payload,
                }
            } else {
                Message::Event { name, payload }
            })?;
            self.outbox.took(keep);
        }
        if let Some(link) = &mut self.link {
            if link.inbox.told != link.inbox.last && self.wire.backlog() < EVENT_ROOM {
                link.inbox.told = link.inbox.last;
                self.wire.queue(&Message::Received(link.inbox.last))?;
            }
        }
        Ok(())
    }
}
fn accept(mail: &Mailbox) -> Accept {
    Accept {
        udp: mail.socket.lock().unwrap().is_some(),
        grace: mail.grace.load(Ordering::Relaxed),
        voice: mail.voice.range.load(Ordering::Relaxed),
        resumed: None,
    }
}
/// Take in where a player says they are, if it is possible.
fn accept_pose(
    guest: &mut Guest,
    pose: Pose,
    source: &[Peer],
    bucket: &dyn Fn(u32) -> u32,
    seats: &mut passengers::SeatBook,
    mail: &Mailbox,
) {
    let id = guest.peer.id;
    if mail.movement_checks.load(Ordering::Relaxed) {
        let car = pose.vehicle.filter(|_| pose.driving);
        let at = car.map_or(pose.position, |c| c.position);
        let approved = || {
            let near = |place: &[f32; 3]| {
                let gap = place.iter().zip(at).map(|(a, b)| (a - b).powi(2));
                gap.sum::<f32>() <= SAFE_RADIUS * SAFE_RADIUS
            };
            let moved = mail.teleports.lock().unwrap().get(&id).copied();
            moved.is_some_and(|(at, to)| {
                at.elapsed() < TELEPORT_GRACE
                    || to.is_some_and(|to| at.elapsed() < ARRIVAL_GRACE && near(&to))
            }) || mail.safe_places.lock().unwrap().iter().any(near)
        };
        let now = Instant::now();
        if let Some(strike) = guest.movement.observe(now, &pose, approved) {
            let mut strikes = mail.strikes.lock().unwrap();
            if strikes.len() < 256 {
                strikes.push((id, strike));
            }
            drop(strikes);
            if guest.ready && mail.movement_enforced.load(Ordering::Relaxed) {
                guest.movement.back_to(now, strike.from, pose.driving);
                let kept = &mut guest.peer.pose;
                kept.position = strike.from;
                if let Some(car) = kept.vehicle.as_mut().filter(|_| kept.driving) {
                    car.position = strike.from;
                }
                if let Some(link) = &mut guest.link {
                    link.correction = Some(Correction {
                        number: link.correction.map_or(0, |c| c.number) + 1,
                        position: strike.from,
                    });
                }
                return;
            }
        }
    }
    // Only cars in the player's own bucket can be boarded.
    let own = bucket(id);
    let visible: Vec<Peer> = source
        .iter()
        .filter(|p| bucket(p.id) == own)
        .cloned()
        .collect();
    guest.peer.pose = seats.apply(id, pose, &visible);
    guest.ready = true;
}
/// Take in one input packet; false when it breaks the rules.
fn accept_input(
    guest: &mut Guest,
    data: &[u8],
    source: &[Peer],
    bucket: &dyn Fn(u32) -> u32,
    seats: &mut passengers::SeatBook,
    mail: &Mailbox,
    now_ms: u32,
) -> bool {
    let (Some(link), Some((&packets::INPUT, data))) = (&mut guest.link, data.split_first()) else {
        return false;
    };
    let Some(input) = Input::read(data) else {
        return false;
    };
    link.viewer.confirm(&input.ack, now_ms);
    // UDP may deliver an older input late.
    if link.input_seq != 0 && !later(input.seq, link.input_seq) {
        return true;
    }
    link.input_seq = input.seq;
    link.input_at = Instant::now();
    link.hears_udp = input.hears_udp;
    // Until the game is back where the server put it, it describes a place
    // it is not at.
    if link
        .correction
        .is_some_and(|c| c.number != input.correction)
    {
        return true;
    }
    accept_pose(guest, input.pose, source, bucket, seats, mail);
    if !input.moves.is_empty() {
        let mut moves = mail.moves.lock().unwrap();
        for m in input.moves {
            moves.insert((guest.peer.id, m.handle), m);
        }
    }
    true
}
/// Read everything waiting on the UDP socket.
fn receive_packets(socket: &UdpSocket, guests: &mut [Guest], mail: &Mailbox, buffer: &mut [u8]) {
    for _ in 0..guests.len() * 8 + 64 {
        let (size, from) = match socket.recv_from(buffer) {
            Ok(received) => received,
            Err(e) if e.kind() == io::ErrorKind::WouldBlock => break,
            // Windows reports a player's closed port here; read on.
            Err(_) => continue,
        };
        let packet = &buffer[..size];
        let Some(id) = secure::packet_id(packet) else {
            let mut strays = mail.strays.lock().unwrap();
            if packet.first() == Some(&0xff) && strays.len() < 64 {
                strays.push_back((from, packet.to_vec()));
            }
            continue;
        };
        // Nothing is ever answered before a packet proved to be a player's.
        let Some(guest) = guests
            .iter_mut()
            .find(|g| g.peer.id == id && g.offline.is_none())
        else {
            continue;
        };
        let Some(link) = &mut guest.link else {
            continue;
        };
        let Some((data, newest)) = link.datagrams.open(packet) else {
            continue;
        };
        guest.wire.traffic.0 += size as u64;
        if newest {
            // Follows a player whose router picks a new port.
            link.address = Some(from);
        }
        match data.split_first() {
            Some((&packets::PROBE, nonce)) if nonce.len() == 4 => {
                let mut reply = vec![packets::PROBE_REPLY];
                reply.extend(nonce);
                let _ = socket.send_to(&link.datagrams.seal(id, &reply), from);
            }
            Some((&(packets::INPUT | packets::VOICE), _)) if guest.packets.len() < 64 => {
                guest.packets.push(data)
            }
            _ => {}
        }
    }
}
/// Move players who came back onto their new connections.
fn resume_guests(guests: &mut Vec<Guest>, mail: &Mailbox) {
    while let Some(index) = guests.iter().position(|g| g.resume.is_some()) {
        let mut newcomer = guests.remove(index);
        let (resume, kx) = newcomer.resume.take().expect("just found");
        let old = guests.iter_mut().find(|g| {
            g.peer.id == resume.id
                && g.ready
                && g.link
                    .as_ref()
                    .is_some_and(|l| l.proven(&resume, &kx).is_some())
        });
        let Some(guest) = old else {
            let _ = newcomer.wire.queue(&Message::Reject(SESSION_OVER.into()));
            let _ = newcomer.wire.flush();
            continue;
        };
        let id = guest.peer.id;
        if !guest.resume(newcomer.wire, &resume, &kx, mail) {
            guests.retain(|g| g.peer.id != id);
        }
    }
    // Joined again from scratch: the place kept for them is not needed.
    if guests.iter().any(|g| g.offline.is_some()) {
        let returned: Vec<String> = guests
            .iter()
            .filter(|g| g.offline.is_none())
            .filter_map(|g| g.identity.as_ref().map(|i| i.license.clone()))
            .collect();
        guests.retain(|g| {
            g.offline.is_none()
                || g.identity
                    .as_ref()
                    .is_none_or(|i| !returned.contains(&i.license))
        });
    }
}
/// Bring the replicated world up to date: players, then server entities.
fn update_world(
    world: &mut World,
    peers: &[Peer],
    guests: &[Guest],
    mail: &Mailbox,
    bucket: &dyn Fn(u32) -> u32,
) {
    let corrections: HashMap<u32, Correction> = guests
        .iter()
        .filter_map(|g| Some((g.peer.id, g.link.as_ref()?.correction?)))
        .collect();
    let present: HashSet<u32> = peers.iter().map(|p| p.id).collect();
    for peer in peers {
        let mut fields: Fields = codec::pose_fields(&peer.name, &peer.pose);
        if let Some(correction) = corrections.get(&peer.id) {
            codec::set_correction(&mut fields, *correction);
        }
        let place = Placement {
            bucket: bucket(peer.id),
            position: peer.pose.position,
            range: PLAYER_RANGE,
            everywhere: true,
        };
        world.put(peer.id, Kind::Player, place, fields);
    }
    let gone: Vec<u32> = world
        .ids()
        .filter(|id| *id < entities::FIRST_HANDLE && !present.contains(id))
        .collect();
    for id in gone {
        world.remove(id);
    }
    for change in std::mem::take(&mut *mail.entity_changes.lock().unwrap()) {
        match change {
            EntityChange::Put(entity, place) if entity.valid() => {
                let kind = match entity.state.kind {
                    entities::EntityKind::Ped => Kind::Ped,
                    entities::EntityKind::Vehicle => Kind::Vehicle,
                    entities::EntityKind::Object => Kind::Object,
                };
                world.put(
                    entity.state.handle,
                    kind,
                    place,
                    codec::entity_fields(&entity),
                );
            }
            EntityChange::Put(..) => {}
            EntityChange::Remove(handle) => {
                world.remove(handle);
            }
        }
    }
}
/// One tick of the world for one player, over UDP when it reaches them.
fn send_snapshots(
    guest: &mut Guest,
    world: &World,
    socket: Option<&UdpSocket>,
    bucket: &dyn Fn(u32) -> u32,
    now_ms: u32,
) -> io::Result<()> {
    let id = guest.peer.id;
    let Some(link) = &mut guest.link else {
        return Ok(());
    };
    let udp = socket
        .zip(link.address)
        .filter(|_| link.hears_udp && link.input_at.elapsed() < QUIET);
    if udp.is_none() && guest.wire.backlog() > FULL_ENOUGH {
        return guest.wire.flush();
    }
    let focus = Focus {
        id,
        // A passenger goes where the driver goes.
        own_skip: if guest.peer.pose.ride.is_some() {
            0
        } else {
            codec::OWN_SKIP
        },
        bucket: bucket(id),
        position: guest.peer.pose.position,
    };
    for snapshot in link.viewer.build(world, &focus, now_ms, link.input_seq) {
        let mut data = Vec::with_capacity(snapshot.len() + 1);
        data.push(packets::SNAPSHOT);
        data.extend(snapshot);
        match udp {
            // A full or failing socket is a lost packet like any other.
            Some((socket, address)) => {
                let packet = link.datagrams.seal(id, &data);
                guest.wire.traffic.1 += packet.len() as u64;
                let _ = socket.send_to(&packet, address);
            }
            None => guest.wire.queue_bytes(&data)?,
        }
    }
    guest.wire.flush()
}
#[allow(clippy::too_many_arguments)]
pub(super) fn worker(
    listener: TcpListener,
    name: String,
    stop: Arc<AtomicBool>,
    local: Arc<Mutex<Pose>>,
    report: Arc<Mutex<Report>>,
    share: resources::Share,
    host_player: bool,
    mail: Arc<Mailbox>,
) {
    let fingerprint = share
        .manifest
        .fingerprint()
        .expect("validated host inventory");
    let mut guests: Vec<Guest> = Vec::new();
    let mut traffic_tick = false;
    let mut seats = passengers::SeatBook::default();
    let mut next_id = 1_u32;
    let mut next_tick = Instant::now();
    let status = format!("Hosting {}", listener.local_addr().unwrap());
    let socket = mail.socket.lock().unwrap().clone();
    let started = Instant::now();
    let mut linked = started;
    let mut world = World::default();
    let mut buffer = vec![0_u8; 2048];
    // The host player's own frames so far, and who is in which channel.
    let mut spoken = 0_u16;
    let mut channels = (1_u64, HashMap::new());
    while !stop.load(Ordering::Relaxed) {
        for _ in 0..MAX_PLAYERS {
            let Ok((stream, _)) = listener.accept() else {
                break;
            };
            let Ok(mut wire) = Wire::new(stream) else {
                continue;
            };
            if guests.len() >= MAX_PLAYERS * 2 {
                let _ = wire.queue(&Message::Reject("Session full".into()));
                let _ = wire.flush();
                continue;
            }
            guests.push(Guest::new(wire, next_id));
            next_id = next_id.wrapping_add(1).max(1);
        }
        if let Some(socket) = &socket {
            receive_packets(socket, &mut guests, &mail, &mut buffer);
        }
        let mut source = Vec::new();
        if host_player {
            source.push(Peer {
                id: 0,
                name: name.clone(),
                pose: *local.lock().unwrap(),
            });
        }
        source.extend(guests.iter().filter(|g| g.ready).map(|g| g.peer.clone()));
        // Forget buckets of players who left, so a reused ID starts in 0.
        mail.buckets
            .lock()
            .unwrap()
            .retain(|id, _| guests.iter().any(|g| g.peer.id == *id));
        mail.voice
            .muted
            .lock()
            .unwrap()
            .retain(|id| *id == 0 || guests.iter().any(|g| g.peer.id == *id));
        let buckets = mail.buckets.lock().unwrap().clone();
        let bucket = |id: u32| buckets.get(&id).copied().unwrap_or(0);
        seats.reconcile(&source);
        seats.release_across(bucket);
        let mut admitted = guests.iter().filter(|g| g.hello).count();
        // A whitelist needs signed licenses, so it always requires them.
        let strict = (mail.require_identity.load(Ordering::Relaxed)
            || mail.whitelist.lock().unwrap().is_some())
            && mail.server_key.lock().unwrap().is_some();
        // The join queue, oldest first; the head joins when a slot opens.
        let mut queue: Vec<(Instant, u32)> = guests
            .iter()
            .filter_map(|g| g.waiting.as_ref().map(|(_, at)| (*at, g.peer.id)))
            .collect();
        queue.sort();
        let queue_ids: Vec<u32> = queue.into_iter().map(|(_, id)| id).collect();
        let queue_limit = mail.queue_limit.load(Ordering::Relaxed);
        let guests_waiting = std::cell::Cell::new(queue_ids.len());
        let grace = Duration::from_secs(mail.grace.load(Ordering::Relaxed).into());
        let mut speech: Vec<(u32, Vec<u8>)> = Vec::new();
        guests.retain_mut(|guest| {
            if let Some(since) = guest.offline {
                return since.elapsed() < grace;
            }
            if guest.wire.last.elapsed() > TIMEOUT {
                return guest.lost(&mail);
            }
            // A waiting player: join when first in line and a slot is free,
            // otherwise hear the place in line now and then.
            let mut rejoin = None;
            if guest.waiting.is_some() {
                let position = queue_ids.iter().position(|id| *id == guest.peer.id).unwrap_or(0) + 1;
                let room = admitted < mail.capacity().saturating_sub(usize::from(host_player));
                if position == 1 && room {
                    rejoin = guest.waiting.take().map(|(hello, _)| *hello);
                } else if guest.queue_told.elapsed() >= QUEUE_TELL {
                    guest.queue_told = Instant::now();
                    if guest.wire.queue(&Message::Queued { position }).is_err() {
                        return false;
                    }
                    guest.wire.last = Instant::now();
                }
            }
            if strict && guest.hello && guest.identity.is_none() && guest.hello_at.elapsed() > AUTH_DEADLINE {
                let _ = guest.wire.queue(&Message::Reject("Player identity check timed out.".into()));
                let _ = guest.wire.flush();
                return false;
            }
            let mut messages = match guest.wire.read() {
                Ok(messages) => messages,
                // Broken rules end the session, a broken line does not.
                Err(e) if e.kind() == io::ErrorKind::InvalidData => return false,
                Err(_) => return guest.lost(&mail),
            };
            messages.extend(guest.packets.drain(..).map(Message::Binary));
            let rejoining = rejoin.is_some();
            if let Some(hello) = rejoin {
                messages.insert(0, hello);
            }
            // Nothing is accepted from a waiting player.
            if guest.waiting.is_some() && !messages.is_empty() {
                return false;
            }
            // With a required identity, gameplay (poses, events, traffic,
            // scripts) waits for a valid `Auth`; anything earlier drops the
            // connection.
            for message in messages {
                match message {
                    Message::Info if !guest.hello && !guest.assets => {
                        let capacity = mail.capacity();
                        let info = ServerInfo {
                            name: name.clone(),
                            players: (admitted + usize::from(host_player)).min(capacity),
                            capacity,
                            version: VERSION,
                            content_pack: share.manifest.content_pack.clone(),
                            card: mail.card.lock().unwrap().clone(),
                        };
                        let _ = guest.wire.queue(&Message::InfoReply(info));
                        let _ = guest.wire.flush();
                        return false;
                    }
                    Message::WorldQuery { version } if !guest.hello && !guest.assets && version == VERSION => {
                        guest.assets = true;
                        let Some((sha256, bytes)) = share.world_offer() else {
                            let _ = guest.wire.queue(&Message::Reject("This server does not share its world.".into()));
                            let _ = guest.wire.flush();
                            return false;
                        };
                        if guest.wire.queue(&Message::WorldOffer { sha256, bytes }).is_err() { return false; }
                    }
                    Message::ResourceQuery { version } if !guest.hello && !guest.assets && version == VERSION => {
                        guest.assets = true;
                        if guest.wire.queue(&Message::ResourceManifest(share.manifest.clone())).is_err() { return false; }
                    }
                    Message::ResourceQuery { .. } if !guest.hello && !guest.assets => {
                        let _=guest.wire.queue(&Message::Reject("Incompatible multiplayer version. Update client and host to the same build.".into()));let _=guest.wire.flush();return false;
                    }
                    Message::ScriptFile { sha256 } if guest.hello && (!strict || guest.identity.is_some()) => {
                        if guest.scripts.len() >= MAX_SCRIPT_REQUESTS { return false; }
                        guest.scripts.push_back(sha256);
                    }
                    Message::ResourceFile { sha256 } if guest.assets && guest.transfer.is_none() => {
                        let Some(data) = share.blob(&sha256) else { return false; };
                        guest.transfer = Some((sha256, data, 0));
                    }
                    Message::Hello { version, name, resources, nonce, traffic, kx, net2 } if !guest.hello && !guest.assets => {
                        if resources.as_ref().is_some_and(|value| value != &fingerprint)
                            || (!share.manifest.resources.is_empty() && resources.as_ref() != Some(&fingerprint)) {
                            let _ = guest.wire.queue(&Message::Reject("Server resource versions do not match. Prepare server mods before joining.".into()));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        if version != VERSION {
                            let _ = guest
                                .wire
                                .queue(&Message::Reject("Incompatible multiplayer version".into()));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        if let Some(Offer { resume: Some(resume), .. }) = net2 {
                            guest.resume = Some((resume, kx));
                            return true;
                        }
                        let capacity = mail.capacity();
                        // Newcomers do not jump the queue.
                        let full = admitted >= capacity.saturating_sub(usize::from(host_player))
                            || (!queue_ids.is_empty() && !rejoining);
                        let waiting = guests_waiting.get();
                        if full && waiting < queue_limit && !(strict && !nonce.as_deref().is_some_and(identity::valid_hex32)) {
                            guests_waiting.set(waiting + 1);
                            let position = waiting + 1;
                            guest.waiting = Some((Box::new(Message::Hello { version, name, resources, nonce, traffic, kx, net2 }), Instant::now()));
                            guest.queue_told = Instant::now();
                            if guest.wire.queue(&Message::Queued { position }).is_err() { return false; }
                            continue;
                        }
                        if full {
                            let _ = guest
                                .wire
                                .queue(&Message::Reject(format!("Session full ({capacity} players)")));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        if strict && !nonce.as_deref().is_some_and(identity::valid_hex32) {
                            let _ = guest.wire.queue(&Message::Reject(UNVERIFIED.into()));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        let exchange = secure::Exchange::generate();
                        let server_kx = exchange.public_hex();
                        let Some(mut keys) = exchange.finish(&kx, false) else {
                            let _ = guest.wire.queue(&Message::Reject("Update SARE: this server needs an encrypted connection.".into()));
                            let _ = guest.wire.flush();
                            return false;
                        };
                        admitted += 1;
                        guest.peer.name = safe_name(&name);
                        guest.hello = true;
                        guest.hello_at = Instant::now();
                        guest.traffic_ok = traffic;
                        let key = mail.server_key.lock().unwrap().clone();
                        let challenge = match (key, nonce) {
                            (Some(key), Some(client)) if identity::valid_hex32(&client) => {
                                let client = client.to_ascii_lowercase();
                                let server = identity::nonce();
                                let proof = identity::sign_welcome(&key, &client, &server, guest.peer.id, &kx.to_ascii_lowercase(), &server_kx);
                                let salt = mail.identity_salt.lock().unwrap().clone();
                                guest.challenge = Some((client, server.clone()));
                                Some(Challenge {
                                    server_key: key.public_hex(),
                                    nonce: server,
                                    proof,
                                    legacy_salt: (!salt.is_empty()).then_some(salt),
                                })
                            }
                            _ => None,
                        };
                        if guest
                            .wire
                            .queue(&Message::Welcome {
                                id: guest.peer.id,
                                salt: String::new(),
                                challenge,
                                traffic: !mail.lockdown.load(Ordering::Relaxed),
                                kx: server_kx,
                                net2: net2.is_some().then(|| accept(&mail)),
                            })
                            .is_err()
                        {
                            return false;
                        }
                        guest.voice.able = net2.as_ref().is_some_and(|n| n.voice);
                        let link = net2.map(|_| Link::new(keys.datagrams.take().expect("fresh keys")));
                        guest.wire.keys = Some(keys);
                        if let Some(link) = link {
                            let secret = Message::Secret(link.secret.clone());
                            guest.link = Some(link);
                            if guest.wire.queue(&secret).is_err() { return false; }
                        }
                    }
                    // Older games' unsigned identity: no license.
                    Message::Identity(_) if guest.hello => {}
                    Message::Auth { key, signature, legacy } if guest.hello && guest.identity.is_none() => {
                        let Some((client, server)) = guest.challenge.take() else { return false; };
                        let Some(server_key) = mail.server_key.lock().unwrap().as_ref().map(|k| k.public_hex()) else { return false; };
                        let key = key.to_ascii_lowercase();
                        let legacy = legacy.map(|l| l.to_ascii_lowercase());
                        let legacy_ok = legacy.as_deref().is_none_or(identity::valid_hex32)
                            && (legacy.is_none() || !mail.identity_salt.lock().unwrap().is_empty());
                        if !legacy_ok || !identity::verify_auth(&server_key, &client, &server, guest.peer.id, &key, legacy.as_deref(), &signature) {
                            let _ = guest.wire.queue(&Message::Reject("Player identity check failed.".into()));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        let banned = mail.bans.lock().unwrap().get(&key).cloned();
                        if let Some(reason) = banned {
                            let text = if reason.is_empty() { "You are banned from this server.".to_string() } else { format!("You are banned from this server: {reason}") };
                            let _ = guest.wire.queue(&Message::Reject(text));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        let listed = mail.whitelist.lock().unwrap().as_ref().is_none_or(|list| list.contains(&key));
                        if !listed {
                            // The player needs their license to ask staff to add them.
                            let text = format!("This server is whitelisted. Ask its staff to add you: license:{key}");
                            let _ = guest.wire.queue(&Message::Reject(text));
                            let _ = guest.wire.flush();
                            return false;
                        }
                        guest.identity = Some(PlayerIdentity { license: key, legacy });
                    }
                    Message::Ping(nonce) if guest.hello => {
                        if guest.wire.queue(&Message::Pong(nonce)).is_err(){return false;}
                    }
                    Message::Traffic(cars) if guest.hello && (!strict || guest.identity.is_some()) && guest.traffic_ok && !mail.lockdown.load(Ordering::Relaxed) && valid_traffic(&cars) => {
                        guest.traffic = cars;
                    }
                    Message::Pose(pose) if guest.hello && guest.link.is_none() && (!strict || guest.identity.is_some()) && pose.valid() => {
                        accept_pose(guest, pose, &source, &bucket, &mut seats, &mail);
                    }
                    Message::Binary(data) if guest.link.is_some() => {
                        // UDP can overtake `Auth`, which was sent before it.
                        if strict && guest.identity.is_none() { continue; }
                        if let Some((&packets::VOICE, frame)) = data.split_first() {
                            if guest.voice.may_speak(Instant::now()) {
                                speech.push((guest.peer.id, frame.to_vec()));
                            }
                            continue;
                        }
                        let now_ms = started.elapsed().as_millis() as u32;
                        if !accept_input(guest, &data, &source, &bucket, &mut seats, &mail, now_ms) { return false; }
                    }
                    Message::Speak(targets) if guest.voice.able && (!strict || guest.identity.is_some()) && targets.valid() => {
                        guest.voice.targets = targets;
                    }
                    Message::Received(number) if guest.link.is_some() => guest.outbox.confirm(number),
                    Message::Leave if guest.hello => return false,
                    message @ (Message::Event { .. } | Message::Numbered { .. }) if guest.hello && (!strict || guest.identity.is_some()) => {
                        let (name, payload) = match (message, &mut guest.link) {
                            (Message::Event { name, payload }, None) => (name, payload),
                            (Message::Numbered { number, name, payload }, Some(link)) => match link.inbox.receive(number) {
                                Some(true) => (name, payload),
                                Some(false) => continue,
                                None => return false,
                            },
                            _ => return false,
                        };
                        if !valid_event(&name, &payload) { return false; }
                        if spend_event(&mut guest.allowance, Instant::now()) {
                            mail.receive(NetEvent { source: guest.peer.id, name, payload });
                        } else {
                            let mut discarded = mail.discarded.lock().unwrap();
                            let entry = discarded.entry(guest.peer.id).or_default();
                            *entry = (entry.0 + 1, name);
                        }
                    }
                    _ => return false,
                }
            }
            if guest.transfer.is_none() {
                if let Some(sha256) = guest.scripts.pop_front() {
                    // An unknown or replaced bundle ends at once, so the
                    // client moves on to its next request.
                    let data = mail.scripts.lock().unwrap().get(&sha256).cloned();
                    guest.transfer = Some((sha256, data.unwrap_or_else(|| Arc::from([])), 0));
                }
            }
            // A few bounded chunks per iteration alongside gameplay, about a
            // megabyte a second: a phone's web page can be 15 MB. More while
            // a player is still downloading before joining.
            let chunks = if guest.hello { 4 } else { 8 };
            for _ in 0..chunks {
                let Some((sha256, data, offset)) = &mut guest.transfer else { break };
                if guest.wire.outgoing.len() - guest.wire.sent >= MAX_FRAME {
                    break;
                }
                let end = (*offset + 2048).min(data.len());
                let done = end == data.len();
                if guest.wire.queue(&Message::ResourceChunk { sha256: sha256.clone(), offset: *offset, data: data[*offset..end].to_vec(), done }).is_err() { return false; }
                *offset = end;
                guest.wire.last = Instant::now();
                if done { guest.transfer = None; }
                if guest.wire.flush().is_err() { return guest.lost(&mail); }
            }
            if guest.hello && guest.send_events().is_err() { return false; }
            guest.wire.flush().is_ok() || guest.lost(&mail)
        });
        if host_player {
            for (range, opus) in mail.voice.said() {
                spoken = spoken.wrapping_add(1);
                speech.push((0, voice::write(spoken, range, &opus)[1..].to_vec()));
            }
        }
        pass_speech(
            speech,
            &mut guests,
            &source,
            socket.as_deref(),
            &mail,
            &bucket,
        );
        resume_guests(&mut guests, &mail);
        for outbound in mail.take() {
            match outbound {
                Outbound::Event {
                    target,
                    name,
                    payload,
                } => {
                    guests.retain_mut(|guest| {
                        !guest.hello
                            || target.is_some_and(|id| id != guest.peer.id)
                            // False: so far behind that nothing arrives.
                            || guest.outbox.push(&name, &payload)
                    });
                }
                Outbound::Drop { target, reason } => {
                    guests.retain_mut(|guest| {
                        if guest.peer.id != target {
                            return true;
                        }
                        let _ = guest.wire.queue(&Message::Reject(reason.clone()));
                        let _ = guest.wire.flush();
                        false
                    });
                }
            }
        }
        if Instant::now() >= next_tick {
            next_tick = Instant::now() + TICK;
            let mut peers = Vec::new();
            if host_player {
                peers.push(Peer {
                    id: 0,
                    name: name.clone(),
                    pose: *local.lock().unwrap(),
                });
            }
            peers.extend(guests.iter().filter(|g| g.ready).map(|g| g.peer.clone()));
            seats.reconcile(&peers);
            seats.release_across(bucket);
            let source = peers.clone();
            for peer in &mut peers {
                peer.pose = if host_player && peer.id == 0 {
                    seats.apply(peer.id, peer.pose, &source)
                } else {
                    seats.decorate(peer.id, peer.pose, &source)
                };
            }
            *mail.identities.lock().unwrap() = guests
                .iter()
                .filter_map(|g| g.identity.clone().map(|i| (g.peer.id, i)))
                .collect();
            // Before `peers`, so whoever sees a new player knows this too.
            *mail.replicated_to.lock().unwrap() = guests
                .iter()
                .filter(|g| g.link.is_some())
                .map(|g| g.peer.id)
                .collect();
            publish(&report, &status, true, 0, peers.clone());
            // Players see their own routing bucket. A small bucket shares one
            // snapshot; a big one sends each player only the nearest others.
            let mut members: HashMap<u32, Vec<&Peer>> = HashMap::new();
            for peer in &peers {
                members.entry(bucket(peer.id)).or_default().push(peer);
            }
            let mut shared: HashMap<u32, Message> = HashMap::new();
            let now_ms = started.elapsed().as_millis() as u32;
            update_world(&mut world, &peers, &guests, &mail, &bucket);
            guests.retain_mut(|guest| {
                if !guest.ready || guest.offline.is_some() {
                    return true;
                }
                if guest.link.is_some() {
                    return send_snapshots(guest, &world, socket.as_deref(), &bucket, now_ms)
                        .is_ok()
                        || guest.lost(&mail);
                }
                // A slow line skips snapshots instead of losing the player.
                if guest.wire.backlog() > EVENT_ROOM {
                    return guest.wire.flush().is_ok();
                }
                let own = bucket(guest.peer.id);
                let everyone = members.get(&own).map_or(&[][..], Vec::as_slice);
                let nearby;
                let snapshot = if everyone.len() <= SNAPSHOT_PEERS {
                    shared.entry(own).or_insert_with(|| {
                        Message::Snapshot(everyone.iter().map(|p| (*p).clone()).collect())
                    })
                } else {
                    nearby = Message::Snapshot(nearest(guest.peer.id, everyone));
                    &nearby
                };
                guest.wire.queue(snapshot).is_ok() && guest.wire.flush().is_ok()
            });
            let now: HashMap<u32, u32> = guests
                .iter()
                .map(|g| (g.peer.id, g.voice.targets.channel))
                .filter(|(_, channel)| *channel != 0)
                .collect();
            if now != channels.1 {
                channels = (channels.0 + 1, now);
            }
            for guest in guests.iter_mut().filter(|g| {
                g.voice.able
                    && g.ready
                    && g.offline.is_none()
                    && g.voice.told != channels.0
                    && g.wire.backlog() < EVENT_ROOM
            }) {
                // Without room now, it is told at a later tick.
                let told = Message::Channels(channels.1.clone());
                if guest.wire.queue(&told).is_ok() {
                    guest.voice.told = channels.0;
                }
            }
            if linked.elapsed() >= Duration::from_secs(1) {
                linked = Instant::now();
                for guest in &mut guests {
                    let (read, written) = std::mem::take(&mut guest.wire.traffic);
                    mail.bytes.0.fetch_add(read, Ordering::Relaxed);
                    mail.bytes.1.fetch_add(written, Ordering::Relaxed);
                }
                *mail.links.lock().unwrap() = guests
                    .iter()
                    .filter(|g| g.ready)
                    .filter_map(|g| Some((g.peer.id, g.quality()?)))
                    .collect();
            }
            traffic_tick = !traffic_tick;
            if traffic_tick {
                relay_traffic(&mut guests, host_player, &local, &mail, &bucket);
            }
        }
        thread::sleep(Duration::from_millis(5));
    }
    // The session is over: games should not try to come back.
    let modern = guests
        .iter_mut()
        .filter(|g| g.link.is_some() && g.offline.is_none());
    say_goodbye(modern.map(|g| &mut g.wire).collect());
    publish(&report, "Disconnected", false, 0, Vec::new());
}
/// Pass on what players said since the last round.
fn pass_speech(
    speech: Vec<(u32, Vec<u8>)>,
    guests: &mut [Guest],
    source: &[Peer],
    socket: Option<&UdpSocket>,
    mail: &Mailbox,
    bucket: &dyn Fn(u32) -> u32,
) {
    let most = mail.voice.range.load(Ordering::Relaxed);
    if speech.is_empty() || most == 0 {
        return;
    }
    fn place<'a>(
        id: u32,
        targets: &'a voice::Targets,
        source: &[Peer],
        bucket: &dyn Fn(u32) -> u32,
    ) -> Option<voice::Place<'a>> {
        let peer = source.iter().find(|p| p.id == id)?;
        Some(voice::Place {
            id,
            at: peer.pose.position,
            bucket: bucket(id),
            targets,
        })
    }
    let nobody = voice::Targets::default();
    let muted = mail.voice.muted.lock().unwrap().clone();
    for (from, frame) in speech {
        let speaker = guests.iter().find(|g| g.peer.id == from);
        let targets = speaker.map_or(nobody.clone(), |g| g.voice.targets.clone());
        let Some(me) = place(from, &targets, source, bucket).filter(|_| !muted.contains(&from))
        else {
            continue;
        };
        let Some((range, passed)) = voice::relay(from, &frame, &targets, most) else {
            continue;
        };
        if place(0, &nobody, source, bucket).is_some_and(|host| voice::reaches(me, range, host)) {
            if let Some(frame) = voice::read_from(&passed[1..]) {
                mail.voice.hear(frame);
            }
        }
        for guest in guests.iter_mut() {
            let id = guest.peer.id;
            let able = guest.voice.able && guest.ready && guest.offline.is_none();
            let hears = place(id, &guest.voice.targets, source, bucket)
                .is_some_and(|there| voice::reaches(me, range, there));
            if able && hears {
                guest.send_voice(&passed, socket);
            }
        }
    }
}
/// The player `id` plus the `SNAPSHOT_PEERS - 1` others closest to them,
/// in id order like a full snapshot.
fn nearest(id: u32, everyone: &[&Peer]) -> Vec<Peer> {
    let Some(me) = everyone.iter().find(|p| p.id == id) else {
        return Vec::new();
    };
    let at = me.pose.position;
    let distance = |p: &Peer| {
        let (dx, dy, dz) = (
            p.pose.position[0] - at[0],
            p.pose.position[1] - at[1],
            p.pose.position[2] - at[2],
        );
        dx * dx + dy * dy + dz * dz
    };
    let mut others: Vec<&Peer> = everyone.iter().copied().filter(|p| p.id != id).collect();
    others.sort_by(|a, b| distance(a).total_cmp(&distance(b)));
    others.truncate(SNAPSHOT_PEERS - 1);
    others.push(me);
    others.sort_by_key(|p| p.id);
    others.into_iter().cloned().collect()
}
/// Pass every player's traffic to the nearby players, at half the pose rate.
/// Traffic stays inside its owner's routing bucket and is not shared at all
/// in buckets whose population is disabled.
fn relay_traffic(
    guests: &mut [Guest],
    host_player: bool,
    local: &Mutex<Pose>,
    mail: &Mailbox,
    bucket: &dyn Fn(u32) -> u32,
) {
    let near = |a: [f32; 3], b: [f32; 3]| {
        let (dx, dz) = (a[0] - b[0], a[2] - b[2]);
        dx * dx + dz * dz <= TRAFFIC_RANGE * TRAFFIC_RANGE
    };
    let quiet = mail.quiet_buckets.lock().unwrap().clone();
    let host_pose = host_player.then(|| local.lock().unwrap().position);
    let mut owners: Vec<(u32, [f32; 3], Vec<TrafficPose>)> = guests
        .iter()
        .filter(|g| g.ready && !g.traffic.is_empty())
        .map(|g| (g.peer.id, g.peer.pose.position, g.traffic.clone()))
        .collect();
    if let Some(at) = host_pose {
        let cars = mail.traffic_out.lock().unwrap().clone();
        if !cars.is_empty() {
            owners.push((0, at, cars));
        }
    }
    for (owner, at, cars) in owners {
        let own = bucket(owner);
        if quiet.contains(&own) {
            continue;
        }
        if let Some(host) = host_pose.filter(|_| owner != 0 && bucket(0) == own) {
            if near(at, host) {
                mail.traffic_in
                    .lock()
                    .unwrap()
                    .insert(owner, (Instant::now(), cars.clone()));
            }
        }
        let message = Message::TrafficOf { owner, cars };
        for guest in guests.iter_mut().filter(|g| {
            g.ready
                && g.offline.is_none()
                && g.wire.backlog() < EVENT_ROOM
                && g.traffic_ok
                && g.peer.id != owner
                && bucket(g.peer.id) == own
                && near(at, g.peer.pose.position)
        }) {
            // A full queue drops this update; the next one follows shortly.
            let _ = guest.wire.queue(&message);
        }
    }
}

/// Takes one event from the allowance, which refills with [`EVENT_RATE`].
fn spend_event(allowance: &mut (Instant, f32), now: Instant) -> bool {
    let refill = now.duration_since(allowance.0).as_secs_f32() * EVENT_RATE;
    *allowance = (now, (allowance.1 + refill).min(EVENT_BURST));
    if allowance.1 < 1.0 {
        return false;
    }
    allowance.1 -= 1.0;
    true
}
