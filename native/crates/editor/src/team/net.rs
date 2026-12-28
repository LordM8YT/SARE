//! Team Create over TCP. Each connection has a reader and a writer thread;
//! the editor's `poll` only drains a channel, so a slow connection never
//! holds up a frame. Messages for several guests are encoded once.
use super::wire::{MAX_FROM_GUEST, MAX_FROM_HOST};
use super::{
    join_code, Authority, Event, Member, MemberId, Outgoing, Replica, Wire, HOST, PROTOCOL,
};
use crate::history::{Command, Document};
use std::collections::HashMap;
use std::io::{self, BufReader, BufWriter, Write};
use std::net::{Shutdown, SocketAddr, TcpListener, TcpStream};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::sync::Arc;
use std::thread;
use std::time::Duration;

/// Sent when a connection was quiet this long.
const PING: Duration = Duration::from_secs(5);
/// A connection that sent nothing (not even a ping) this long is dead.
const TIMEOUT: Duration = Duration::from_secs(20);
/// Time a new connection has to say hello.
const HELLO: Duration = Duration::from_secs(10);

type Frame = Arc<[u8]>;

/// What the threads hand the editor. Messages are boxed so the channel
/// moves pointers, not whole messages.
enum Inbound {
    Connected(MemberId, Sender<Frame>),
    Message(MemberId, Box<Wire>),
    Closed(MemberId, String),
}
/// [`Inbound`] unboxed for matching; lives only inside `poll`.
#[allow(clippy::large_enum_variant)]
enum Received {
    Connected(MemberId, Sender<Frame>),
    Message(MemberId, Wire),
    Closed(MemberId, String),
}
fn unbox(inbound: Inbound) -> Received {
    match inbound {
        Inbound::Connected(id, frames) => Received::Connected(id, frames),
        Inbound::Message(id, message) => Received::Message(id, *message),
        Inbound::Closed(id, reason) => Received::Closed(id, reason),
    }
}

/// Writes frames until the channel closes, pinging when quiet. Shuts the
/// socket down when it stops, which also ends the reader.
fn writer(stream: TcpStream, frames: Receiver<Frame>) {
    let mut out = BufWriter::new(match stream.try_clone() {
        Ok(s) => s,
        Err(_) => return,
    });
    let ping: Frame = Wire::Ping.encode().into();
    loop {
        let frame = match frames.recv_timeout(PING) {
            Ok(frame) => frame,
            Err(RecvTimeoutError::Timeout) => ping.clone(),
            Err(RecvTimeoutError::Disconnected) => break,
        };
        if out.write_all(&frame).and_then(|()| out.flush()).is_err() {
            break;
        }
    }
    stream.shutdown(Shutdown::Both).ok();
}

/// Reads messages into `inbound` until the connection ends.
fn reader(stream: TcpStream, id: MemberId, max: usize, inbound: Sender<Inbound>) {
    let mut input = BufReader::new(stream);
    let reason = loop {
        match Wire::read(&mut input, max) {
            Ok(Wire::Ping) => {}
            Ok(message) => {
                if inbound
                    .send(Inbound::Message(id, Box::new(message)))
                    .is_err()
                {
                    return;
                }
            }
            Err(error) => break describe(&error),
        }
    };
    inbound.send(Inbound::Closed(id, reason)).ok();
}

fn describe(error: &io::Error) -> String {
    match error.kind() {
        io::ErrorKind::UnexpectedEof
        | io::ErrorKind::ConnectionReset
        | io::ErrorKind::ConnectionAborted => "The connection was closed.".into(),
        io::ErrorKind::WouldBlock | io::ErrorKind::TimedOut => "The connection timed out.".into(),
        _ => format!("Connection lost: {error}"),
    }
}

/// Start a reader and a writer on `stream`; returns the writer's channel.
fn start(
    stream: TcpStream,
    id: MemberId,
    max: usize,
    inbound: Sender<Inbound>,
) -> io::Result<Sender<Frame>> {
    stream.set_nodelay(true)?;
    stream.set_read_timeout(Some(TIMEOUT))?;
    // A guest that stops reading must not pile up the host's memory.
    stream.set_write_timeout(Some(TIMEOUT))?;
    let (frames, queue) = mpsc::channel();
    let write = stream.try_clone()?;
    thread::Builder::new()
        .name("team-create-write".into())
        .spawn(move || writer(write, queue))?;
    thread::Builder::new()
        .name("team-create-read".into())
        .spawn(move || reader(stream, id, max, inbound))?;
    Ok(frames)
}

/// Hosting the open world.
pub struct Host {
    authority: Authority,
    address: SocketAddr,
    stop: Arc<AtomicBool>,
    inbound: Receiver<Inbound>,
    /// Connections that have not said hello yet, and members.
    waiting: HashMap<MemberId, Sender<Frame>>,
    guests: HashMap<MemberId, Sender<Frame>>,
}

impl Host {
    /// Host the world in `doc` on `address` (e.g. 0.0.0.0:7790).
    pub fn start(address: SocketAddr, name: &str, doc: &mut Document) -> io::Result<Self> {
        let listener = TcpListener::bind(address)?;
        listener.set_nonblocking(true)?;
        let address = listener.local_addr()?;
        let stop = Arc::new(AtomicBool::new(false));
        let (sender, inbound) = mpsc::channel();
        let accepting = stop.clone();
        thread::Builder::new()
            .name("team-create-host".into())
            .spawn(move || accept(listener, accepting, sender))?;
        Ok(Self {
            authority: Authority::new(name, &join_code(), doc),
            address,
            stop,
            inbound,
            waiting: HashMap::new(),
            guests: HashMap::new(),
        })
    }
    pub fn address(&self) -> SocketAddr {
        self.address
    }
    pub fn code(&self) -> &str {
        self.authority.code()
    }
    pub fn members(&self) -> &[Member] {
        self.authority.members()
    }

    /// The host made an edit; it is already in `doc`.
    pub fn local(&mut self, doc: &mut Document, command: Command) {
        let out = self.authority.local(doc, command);
        self.send(out);
    }

    /// Handle what arrived since the last call. Never blocks. Guests'
    /// edits are applied to `doc`, so the editor commits a live preview
    /// (a gizmo drag) before calling this.
    pub fn poll(&mut self, doc: &mut Document) -> Vec<Event> {
        let mut events = Vec::new();
        while let Ok(inbound) = self.inbound.try_recv() {
            match unbox(inbound) {
                Received::Connected(id, frames) => {
                    self.waiting.insert(id, frames);
                }
                Received::Message(
                    id,
                    Wire::Hello {
                        protocol,
                        name,
                        code,
                    },
                ) => {
                    let Some(frames) = self.waiting.remove(&id) else {
                        continue;
                    };
                    self.guests.insert(id, frames);
                    let out = self.authority.admit(doc, id, protocol, &name, &code);
                    let admitted = self.authority.members().iter().any(|m| m.id == id);
                    self.send(out);
                    if admitted {
                        events.push(Event::Members(self.authority.members().to_vec()));
                    } else {
                        // Dropping the channel closes the connection once
                        // the refusal is written.
                        self.guests.remove(&id);
                    }
                }
                Received::Message(id, message) => {
                    let change = match &message {
                        Wire::Propose { command, .. } => Some((command.label(), command.touched())),
                        _ => None,
                    };
                    let out = self.authority.receive(doc, id, message);
                    let applied = out
                        .iter()
                        .any(|o| matches!(o, Outgoing::All(Wire::Applied { .. })));
                    self.send(out);
                    if let (true, Some((label, touched))) = (applied, change) {
                        events.push(Event::Changed {
                            by: id,
                            label,
                            touched,
                        });
                    }
                }
                Received::Closed(id, _) => {
                    self.waiting.remove(&id);
                    if self.guests.remove(&id).is_some() {
                        let out = self.authority.leave(id);
                        if !out.is_empty() {
                            events.push(Event::Members(self.authority.members().to_vec()));
                        }
                        self.send(out);
                    }
                }
            }
        }
        events
    }

    /// Remove a guest from the session.
    pub fn kick(&mut self, id: MemberId) {
        if let Some(frames) = self.guests.remove(&id) {
            frames
                .send(
                    Wire::Reject("The host removed you from the session.".into())
                        .encode()
                        .into(),
                )
                .ok();
            let out = self.authority.leave(id);
            self.send(out);
        }
    }

    fn send(&mut self, out: Vec<Outgoing>) {
        for outgoing in out {
            match outgoing {
                Outgoing::All(message) => {
                    let frame: Frame = message.encode().into();
                    self.guests
                        .retain(|_, frames| frames.send(frame.clone()).is_ok());
                }
                Outgoing::To(id, message) => {
                    if let Some(frames) = self.guests.get(&id) {
                        frames.send(message.encode().into()).ok();
                    }
                }
            }
        }
    }
}

impl Drop for Host {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
        let bye: Frame = Wire::Reject("The host ended the session.".into())
            .encode()
            .into();
        for frames in self.guests.values() {
            frames.send(bye.clone()).ok();
        }
    }
}

fn accept(listener: TcpListener, stop: Arc<AtomicBool>, inbound: Sender<Inbound>) {
    let mut next: MemberId = HOST + 1;
    while !stop.load(Ordering::Relaxed) {
        match listener.accept() {
            Ok((stream, _)) => {
                let id = next;
                next = next.wrapping_add(1).max(HOST + 1);
                let setup = stream
                    .set_nonblocking(false)
                    .and_then(|()| start(stream, id, MAX_FROM_GUEST, inbound.clone()));
                match setup {
                    Ok(frames) => {
                        if inbound.send(Inbound::Connected(id, frames)).is_err() {
                            return;
                        }
                    }
                    Err(_) => continue,
                }
            }
            Err(error) if error.kind() == io::ErrorKind::WouldBlock => {
                thread::sleep(Duration::from_millis(100));
            }
            Err(_) => thread::sleep(Duration::from_millis(100)),
        }
    }
}

/// Building in someone else's world.
pub struct Guest {
    replica: Option<Replica>,
    frames: Option<Sender<Frame>>,
    inbound: Receiver<Inbound>,
    ended: bool,
}

impl Guest {
    /// Start joining; [`Event::Joined`] or [`Event::Ended`] follows from
    /// [`Guest::poll`]. Connecting happens on its own thread.
    pub fn join(address: SocketAddr, name: &str, code: &str) -> Self {
        let (sender, inbound) = mpsc::channel();
        let hello = Wire::Hello {
            protocol: PROTOCOL,
            name: name.to_owned(),
            code: code.to_owned(),
        };
        let spawned = thread::Builder::new()
            .name("team-create-join".into())
            .spawn({
                let sender = sender.clone();
                move || {
                    let connected = TcpStream::connect_timeout(&address, HELLO)
                        .and_then(|stream| start(stream, HOST, MAX_FROM_HOST, sender.clone()));
                    match connected {
                        Ok(frames) => {
                            frames.send(hello.encode().into()).ok();
                            sender.send(Inbound::Connected(HOST, frames)).ok();
                        }
                        Err(error) => {
                            sender
                                .send(Inbound::Closed(
                                    HOST,
                                    format!("Could not reach the host: {error}"),
                                ))
                                .ok();
                        }
                    }
                }
            });
        if let Err(error) = spawned {
            sender
                .send(Inbound::Closed(HOST, format!("Could not start: {error}")))
                .ok();
        }
        Self {
            replica: None,
            frames: None,
            inbound,
            ended: false,
        }
    }
    /// Joined and editing.
    pub fn joined(&self) -> bool {
        self.replica.is_some() && !self.ended
    }
    pub fn replica(&self) -> Option<&Replica> {
        self.replica.as_ref()
    }

    /// This guest made an edit; it is already in `doc`. Ignored before
    /// joining (the editor should not allow edits until then).
    pub fn local(&mut self, doc: &Document, command: Command) {
        if self.ended {
            return;
        }
        if let Some(replica) = &mut self.replica {
            let out = replica.local(doc, command);
            self.send(out);
        }
    }

    /// Handle what arrived since the last call. Never blocks.
    pub fn poll(&mut self, doc: &mut Document) -> Vec<Event> {
        let mut events = Vec::new();
        while let Ok(inbound) = self.inbound.try_recv() {
            if self.ended {
                break;
            }
            match unbox(inbound) {
                Received::Connected(_, frames) => self.frames = Some(frames),
                Received::Message(
                    _,
                    Wire::Welcome {
                        you,
                        snapshot,
                        ids,
                        members,
                    },
                ) if self.replica.is_none() => {
                    self.replica = Some(Replica::welcome(doc, you, snapshot, ids, members.clone()));
                    events.push(Event::Joined { you });
                    events.push(Event::Members(members));
                }
                Received::Message(_, Wire::Reject(reason)) => {
                    self.end(&mut events, reason);
                }
                Received::Message(_, message) => {
                    if let Some(replica) = &mut self.replica {
                        let (happened, out) = replica.receive(doc, message);
                        events.extend(happened);
                        self.send(out);
                    }
                }
                Received::Closed(_, reason) => self.end(&mut events, reason),
            }
        }
        events
    }

    fn end(&mut self, events: &mut Vec<Event>, reason: String) {
        self.ended = true;
        self.frames = None;
        events.push(Event::Ended(reason));
    }

    fn send(&mut self, out: Vec<Wire>) {
        if let Some(frames) = &self.frames {
            for message in out {
                frames.send(message.encode().into()).ok();
            }
        }
    }
}
