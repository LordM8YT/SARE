//! Player-hosted prototype. Networking never runs on the render thread.
//! Host assigns identities and relays poses; movement is client-authoritative.
use serde::{Deserialize, Serialize};
pub mod appearance;
pub mod check;
mod client;
pub mod conditioner;
mod delivery;
pub mod directory;
pub mod doing;
pub mod entities;
mod host;
pub mod identity;
mod large;
pub mod market;
pub mod movement;
mod packets;
pub mod passengers;
pub mod relay;
pub mod replication;
pub mod resources;
pub mod s3;
pub mod screens;
mod secure;
#[cfg(test)]
mod session_tests;
pub mod smooth;
pub mod stats;
pub mod stripe;
pub mod voice;
pub mod worlds;
pub use large::MAX_LARGE_PAYLOAD;
pub use packets::{EntityMove, MAX_MOVES};
pub use passengers::{PassengerSeat, RideReply, RideRequest, RideResult};
use std::{
    collections::{HashMap, HashSet, VecDeque},
    io::{self, Read, Write},
    net::{SocketAddr, TcpListener, TcpStream, UdpSocket},
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering},
        Arc, Mutex,
    },
    thread,
    time::{Duration, Instant},
};

/// Longest wait for a goodbye to arrive.
const GOODBYE: Duration = Duration::from_millis(300);
/// Most players one server admits (`sv_maxclients` upper bound).
pub const MAX_PLAYERS: usize = 128;
/// Player slots when a server does not set `sv_maxclients`.
pub const DEFAULT_MAX_CLIENTS: usize = 20;
/// Most players in one snapshot: the player plus the nearest others in the
/// same routing bucket, like FiveM's OneSync scope. Keeps every frame small
/// and stays readable by clients built when the player cap was 20.
pub const SNAPSHOT_PEERS: usize = 20;
pub const DEFAULT_PORT: u16 = 7777;
pub const VERSION: u32 = 9;
/// How long after a server teleport a player's jump is allowed.
const TELEPORT_GRACE: Duration = Duration::from_secs(10);
/// When the server moved a player, and where to if it is known.
type Approved = (Instant, Option<[f32; 3]>);
/// How long a slow computer may load before the player turns up where the
/// server sent them.
const ARRIVAL_GRACE: Duration = Duration::from_secs(180);
/// Script events: FiveM-style `TriggerServerEvent` / `TriggerClientEvent`.
/// Names are ASCII identifiers; payloads are JSON arrays of arguments.
pub const MAX_EVENT_NAME: usize = 64;
pub const MAX_EVENT_PAYLOAD: usize = 4 * 1024;
const MAX_INBOX: usize = 4096;
/// Events a game may send per second for long; more are discarded, not queued.
const EVENT_RATE: f32 = 30.0;
/// Events it may send at once after a quiet time: room for one large event.
const EVENT_BURST: f32 = 150.0;
/// Discarded events are reported this often.
const DROP_REPORT: Duration = Duration::from_secs(5);
// 30 Hz network simulation baseline (33.333 ms).
const TICK: Duration = Duration::from_nanos(33_333_333);
const TIMEOUT: Duration = Duration::from_secs(10);
/// Seconds a lost player's place is kept when a host does not say.
/// Seconds a lost player may come back in, unless the server sets it.
pub const DEFAULT_GRACE: u32 = 30;
/// How often a waiting player hears their place in the join queue.
const QUEUE_TELL: Duration = Duration::from_secs(2);
/// A server that requires identities drops players who have not signed by then.
pub const AUTH_DEADLINE: Duration = Duration::from_secs(5);
const UNVERIFIED: &str = "This server only accepts verified SARE players. Update SARE, or check that your identity.key can be read.";
/// Refusal for a game that comes back too late.
const SESSION_OVER: &str = "Your place on the server is gone. Join again.";
const MAX_FRAME: usize = 16 * 1024;
/// Largest client script bundle a host serves or a client accepts.
pub const MAX_SCRIPT_BYTES: usize = 8 * 1024 * 1024;
/// Script bundles a guest may have requested at once.
const MAX_SCRIPT_REQUESTS: usize = 64;

#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq)]
pub struct Pose {
    /// Feet or vehicle ground contact, relative to runtime ORIGIN.
    pub position: [f32; 3],
    pub yaw: f32,
    pub pitch: f32,
    pub roll: f32,
    pub speed: f32,
    pub driving: bool,
    pub moving: bool,
    pub interior: u8,
    /// Indices in the version-checked, ordered session catalogs.
    #[serde(default)]
    pub car_model: u16,
    #[serde(default)]
    pub ped_model: u16,
    #[serde(default)]
    pub clothes: u16,
    /// The peer's one personal car, independently of their walking pose.
    /// Membership identity owns this record; no arbitrary vehicle IDs accepted.
    #[serde(default)]
    pub vehicle: Option<VehiclePose>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ride: Option<PassengerSeat>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ride_request: Option<RideRequest>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub ride_reply: Option<RideReply>,
    /// Wanted stars, 0 to 6.
    #[serde(default, skip_serializing_if = "is_zero")]
    pub wanted: u8,
    /// Paint of `vehicle` as sRGB, when it is not the model's own colour.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub paint: Option<[u8; 3]>,
}
fn is_zero(value: &u8) -> bool {
    *value == 0
}
#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq)]
pub struct VehiclePose {
    pub position: [f32; 3],
    pub yaw: f32,
    pub pitch: f32,
    pub roll: f32,
    pub speed: f32,
    pub interior: u8,
}
impl VehiclePose {
    fn valid(self) -> bool {
        valid_motion(self.position, self.yaw, self.pitch, self.roll, self.speed)
    }
}
fn valid_motion(position: [f32; 3], yaw: f32, pitch: f32, roll: f32, speed: f32) -> bool {
    position.iter().all(|v| v.is_finite() && v.abs() <= 20000.0)
        && [yaw, pitch, roll, speed].iter().all(|v| v.is_finite())
        && yaw.abs() <= 100000.0
        && pitch.abs() <= 4.0
        && roll.abs() <= 4.0
        && speed.abs() <= 200.0
}
impl Pose {
    fn valid(self) -> bool {
        valid_motion(self.position, self.yaw, self.pitch, self.roll, self.speed)
            && self.car_model < 256
            && self.ped_model < 256
            && self.vehicle.is_none_or(VehiclePose::valid)
            && (!self.driving || self.vehicle.is_some())
            && self.ride.is_none_or(PassengerSeat::valid)
            && self
                .ride_request
                .is_none_or(|request| request.sequence != 0)
            && self.wanted <= 6
    }
}
/// Traffic cars one player's game may share at once.
pub const MAX_TRAFFIC: usize = 32;
/// Players this far apart do not receive each other's traffic.
const TRAFFIC_RANGE: f32 = 400.0;
/// Traffic not refreshed for this long is gone (its owner left or moved away).
const TRAFFIC_STALE: Duration = Duration::from_millis(800);
/// One ambient traffic car a player's game drives, as the other players see
/// it. Compact on the wire: centimetres, milliradians, decimetres a second.
/// Each game settles the car on its own road surface, so no height detail
/// is needed beyond the rough position.
#[derive(Clone, Copy, Debug, Default, Serialize, Deserialize, PartialEq, Eq)]
pub struct TrafficPose {
    /// Stable while the car exists in its owner's game.
    pub id: u32,
    /// Index in the session's car catalog.
    pub model: u16,
    pub position: [i32; 3],
    pub yaw: i16,
    pub speed: i16,
    /// A police car with its siren and lights on.
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub siren: bool,
}
impl TrafficPose {
    pub fn new(id: u32, model: u16, position: [f32; 3], yaw: f32, speed: f32) -> Self {
        let yaw = yaw.sin().atan2(yaw.cos());
        Self {
            id,
            model,
            position: position.map(|v| (v.clamp(-20000.0, 20000.0) * 100.0).round() as i32),
            yaw: (yaw * 1000.0).round() as i16,
            speed: (speed.clamp(-200.0, 200.0) * 10.0).round() as i16,
            siren: false,
        }
    }
    pub fn position(&self) -> [f32; 3] {
        self.position.map(|v| v as f32 / 100.0)
    }
    pub fn yaw(&self) -> f32 {
        f32::from(self.yaw) / 1000.0
    }
    pub fn speed(&self) -> f32 {
        f32::from(self.speed) / 10.0
    }
    fn valid(&self) -> bool {
        self.model < 256
            && self.position.iter().all(|v| v.abs() <= 2_000_000)
            && self.yaw.abs() <= 3150
            && self.speed.abs() <= 2000
    }
}
fn valid_traffic(cars: &[TrafficPose]) -> bool {
    cars.len() <= MAX_TRAFFIC && cars.iter().all(TrafficPose::valid)
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Peer {
    pub id: u32,
    pub name: String,
    pub pose: Pose,
}
/// One script event. On a server, `source` is the sending player's ID; on a
/// client, events always come from the server (`source == 0`).
#[derive(Clone, Debug, PartialEq)]
pub struct NetEvent {
    pub source: u32,
    pub name: String,
    pub payload: String,
}
static IDENTITY_SECRET: std::sync::OnceLock<String> = std::sync::OnceLock::new();
/// The player's secret key for every session this process joins. Servers
/// never see it: they get a signature from a key derived from it for that
/// server only (see [`identity`]).
pub fn set_identity_secret(secret: &str) {
    let _ = IDENTITY_SECRET.set(secret.to_string());
}
/// The unsigned identity of protocol 8 and earlier: a hash of the secret and
/// the server's salt. Anyone who learns it can repeat it, so it is only sent
/// as a claim for migrating old characters, never used as a license.
fn legacy_identity(secret: &str, salt: &str) -> String {
    resources::hash(format!("sare-identity\n{secret}\n{salt}").as_bytes())
}
/// A player's identity on a host, after the signature check.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct PlayerIdentity {
    /// The player's public key for this server (64 hex digits).
    pub license: String,
    /// The protocol 8 identity the player's game computed for this server,
    /// when the server still has its `identity.salt`. A claim, not a proof.
    pub legacy: Option<String>,
}
/// Sent with `Welcome` when the host has a server key.
#[derive(Clone, Debug, Serialize, Deserialize)]
struct Challenge {
    server_key: String,
    nonce: String,
    /// Signature over both nonces and the player ID (identity.rs).
    proof: String,
    /// Old servers' salt, so the game can name its old identity.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    legacy_salt: Option<String>,
}

pub fn valid_event_name(name: &str) -> bool {
    !name.is_empty()
        && name.len() <= MAX_EVENT_NAME
        && name
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"_:-.".contains(&b))
}
/// An event that fits in one message.
pub fn valid_event(name: &str, payload: &str) -> bool {
    valid_event_name(name)
        && payload.len() <= MAX_EVENT_PAYLOAD
        && serde_json::from_str::<Vec<serde_json::Value>>(payload).is_ok()
}
enum Outbound {
    Event {
        target: Option<u32>,
        name: String,
        payload: String,
    },
    Drop {
        target: u32,
        reason: String,
    },
}
/// How a game's connection is doing.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Quality {
    /// Snapshots come over UDP; otherwise over the TCP connection.
    pub udp: bool,
    /// Share of the server's packets lost over the last seconds.
    pub loss: f32,
    /// Bytes a second from the server, all packets together.
    pub down: u32,
    pub up: u32,
}
/// A player's connection as the server sees it.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct LinkQuality {
    /// Milliseconds there and back, the wait for a server tick included.
    pub ping: u32,
    /// Share of the server's updates that got lost, 0-1.
    pub loss: f32,
    pub udp: bool,
    /// False while a lost player may still come back.
    pub connected: bool,
}
#[derive(Clone, Debug, Default)]
pub struct Report {
    /// Round trip through the gameplay connection, including relay and host processing.
    pub round_trip: Option<Duration>,
    pub quality: Quality,
    /// The connection broke and the game is trying to get back in. The
    /// session goes on: `connected` stays true and `peers` as they were.
    pub reconnecting: bool,
    /// Server time in milliseconds of each peer's newest pose, for
    /// interpolation. Empty when the host is older.
    pub times: HashMap<u32, u32>,
    /// Newest server time heard, and when it arrived here.
    pub server_time: Option<(u32, Instant)>,
    /// The server's entities near this player, with the server time of
    /// their newest state. `None`: an older host, which sends them as
    /// script events.
    pub entities: Option<Arc<Vec<(entities::NetEntity, u32)>>>,
    /// Raised when `entities` changes.
    pub entities_revision: u64,
    /// How far voices carry on this server, metres. 0 = no voice chat.
    pub voice_range: f32,
    /// The server refused where this player went: number and position to go
    /// back to.
    pub correction: Option<Correction>,
    pub status: String,
    pub connected: bool,
    pub local_id: u32,
    pub peers: Vec<Peer>,
    pub revision: u64,
}
/// The server overruling where a player is. Applied once per number, and
/// confirmed with [`Session::corrected`].
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Correction {
    pub number: u32,
    /// Feet or vehicle ground contact, runtime coordinates.
    pub position: [f32; 3],
}
/// A player's connection broke, or came back in time (hosts).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LinkChange {
    Lost,
    Back,
}
#[derive(Serialize, Deserialize)]
enum Message {
    Ping(u64),
    Pong(u64),
    Hello {
        version: u32,
        name: String,
        #[serde(default)]
        resources: Option<String>,
        /// Client nonce for the identity check; absent before protocol 8.1.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        nonce: Option<String>,
        /// The game shares traffic. Older games leave it out and never
        /// receive traffic messages.
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        traffic: bool,
        /// The game's X25519 key for this connection (secure.rs).
        #[serde(default)]
        kx: String,
        /// The game speaks replication, UDP and reconnect (packets.rs).
        #[serde(default, skip_serializing_if = "Option::is_none")]
        net2: Option<packets::Offer>,
    },
    Welcome {
        id: u32,
        /// Protocol 8 salt. Always empty now, so older games send no
        /// unsigned identity.
        #[serde(default)]
        salt: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        challenge: Option<Challenge>,
        /// The host relays traffic; games only send theirs when it does.
        #[serde(default, skip_serializing_if = "std::ops::Not::not")]
        traffic: bool,
        /// The host's X25519 key; every later frame is sealed.
        #[serde(default)]
        kx: String,
        /// The host does too: no `Pose`, `Snapshot` or `Event` from here on.
        #[serde(default, skip_serializing_if = "Option::is_none")]
        net2: Option<packets::Accept>,
    },
    /// Older games: an unsigned identity hash. Ignored.
    Identity(String),
    /// Clients: the signed answer to `Welcome`'s challenge.
    Auth {
        key: String,
        signature: String,
        #[serde(default, skip_serializing_if = "Option::is_none")]
        legacy: Option<String>,
    },
    Pose(Pose),
    Snapshot(Vec<Peer>),
    Reject(String),
    ResourceQuery {
        version: u32,
    },
    ResourceManifest(resources::Manifest),
    ResourceFile {
        sha256: String,
    },
    ResourceChunk {
        sha256: String,
        offset: usize,
        data: Vec<u8>,
        done: bool,
    },
    Event {
        name: String,
        payload: String,
    },
    /// Client -> host during gameplay: send this published script bundle as
    /// `ResourceChunk`s. Only clients told a hash by a script event ask.
    ScriptFile {
        sha256: String,
    },
    /// Client -> host: the traffic this game drives right now.
    Traffic(Vec<TrafficPose>),
    /// Host -> client: another player's traffic near this one.
    TrafficOf {
        owner: u32,
        cars: Vec<TrafficPose>,
    },
    /// A server browser asks for the public status, then closes. Hosts
    /// older than 0.62 drop the connection instead.
    Info,
    InfoReply(ServerInfo),
    /// Before joining: which world files does the host share? The answer is
    /// the inventory's hash and size, fetched with `ResourceFile`.
    WorldQuery {
        version: u32,
    },
    /// Host -> client while the server is full: the place in its join
    /// queue (1 = next). Sent every couple of seconds until there is room.
    Queued {
        position: usize,
    },
    WorldOffer {
        sha256: String,
        bytes: usize,
    },
    // Between a game and host that agreed on `net2`:
    /// A script event that is kept until confirmed (delivery.rs).
    Numbered {
        number: u64,
        name: String,
        payload: String,
    },
    /// Every event up to this number arrived.
    Received(u64),
    /// Host -> client: the secret for coming back after a lost connection.
    Secret(String),
    /// Client -> host: who this player speaks to.
    Speak(voice::Targets),
    /// Host -> client: the voice channel of every player who is in one.
    Channels(HashMap<u32, u32>),
    /// Client -> host: leaving on purpose, do not wait for a reconnect.
    Leave,
    /// A packet from packets.rs. Not JSON: its first byte tells.
    #[serde(skip)]
    Binary(Vec<u8>),
}
/// What any host tells a server browser before a player joins.
#[derive(Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct ServerInfo {
    pub name: String,
    pub players: usize,
    pub capacity: usize,
    /// Protocol version; a different one means one side needs an update.
    pub version: u32,
    /// The content pack the server plays on; `None`: the San Andreas map.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub content_pack: Option<String>,
    /// What the server tells the server list about itself.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub card: Option<ServerCard>,
}
/// A server's card in the server list (`sv_projectDesc`, `tags`, `locale`,
/// `sv_rules`, `sv_discord`).
#[derive(Clone, Debug, Default, Serialize, Deserialize, PartialEq)]
pub struct ServerCard {
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub description: String,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub tags: Vec<String>,
    /// Language, such as `en` or `nb-NO`.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub locale: String,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    pub rules: Vec<String>,
    /// A `https://discord.gg/...` invite.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub discord: String,
}
impl ServerCard {
    pub const MAX_DESCRIPTION: usize = 200;
    pub const MAX_TAGS: usize = 8;
    pub const MAX_RULES: usize = 10;
    /// A card from free text: overlong parts are cut, control characters
    /// dropped, and a Discord link kept only when it is a discord.gg or
    /// discord.com invite.
    pub fn new(description: &str, tags: &str, locale: &str, rules: &str, discord: &str) -> Self {
        fn clean(text: &str, max: usize) -> String {
            text.chars()
                .filter(|c| !c.is_control())
                .take(max)
                .collect::<String>()
                .trim()
                .to_string()
        }
        let discord = discord.trim();
        let invite = ["https://discord.gg/", "https://discord.com/invite/"]
            .iter()
            .find_map(|prefix| discord.strip_prefix(prefix))
            .filter(|code| {
                !code.is_empty()
                    && code.len() <= 32
                    && code.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
            })
            .map_or(String::new(), |_| discord.to_string());
        Self {
            description: clean(description, Self::MAX_DESCRIPTION),
            tags: tags
                .split(',')
                .map(|t| clean(t, 24))
                .filter(|t| !t.is_empty())
                .take(Self::MAX_TAGS)
                .collect(),
            locale: clean(locale, 8),
            rules: rules
                .split('|')
                .map(|r| clean(r, 120))
                .filter(|r| !r.is_empty())
                .take(Self::MAX_RULES)
                .collect(),
            discord: invite,
        }
    }
    pub fn is_empty(&self) -> bool {
        *self == Self::default()
    }
    fn valid(&self) -> bool {
        let short = |text: &str, max: usize| {
            text.chars().count() <= max && !text.chars().any(char::is_control)
        };
        short(&self.description, Self::MAX_DESCRIPTION)
            && self.tags.len() <= Self::MAX_TAGS
            && self.tags.iter().all(|t| short(t, 24))
            && short(&self.locale, 8)
            && self.rules.len() <= Self::MAX_RULES
            && self.rules.iter().all(|r| short(r, 120))
            && *self
                == Self::new(
                    &self.description,
                    &self.tags.join(","),
                    &self.locale,
                    &self.rules.join("|"),
                    &self.discord,
                )
    }
}
impl ServerInfo {
    fn valid(&self) -> bool {
        self.name.chars().count() <= 24
            && !self.name.chars().any(char::is_control)
            && self.capacity >= 1
            && self.capacity <= MAX_PLAYERS
            && self.players <= self.capacity
            && self
                .content_pack
                .as_deref()
                .is_none_or(resources::valid_pack_id)
            && self.card.as_ref().is_none_or(ServerCard::valid)
    }
}
const QUERY_TIMEOUT: Duration = Duration::from_secs(3);
/// Ask a host for its name, player count and world without joining it.
pub fn query(address: SocketAddr) -> io::Result<ServerInfo> {
    let mut stream = TcpStream::connect_timeout(&address, QUERY_TIMEOUT)?;
    stream.set_nodelay(true)?;
    stream.set_write_timeout(Some(QUERY_TIMEOUT))?;
    let request = serde_json::to_vec(&Message::Info).map_err(|_| invalid())?;
    stream.write_all(&(request.len() as u32).to_le_bytes())?;
    stream.write_all(&request)?;
    let deadline = Instant::now() + QUERY_TIMEOUT;
    let mut read = |bytes: &mut [u8]| -> io::Result<()> {
        let mut filled = 0;
        while filled < bytes.len() {
            let remaining = deadline
                .checked_duration_since(Instant::now())
                .ok_or(io::ErrorKind::TimedOut)?;
            stream.set_read_timeout(Some(remaining.max(Duration::from_millis(1))))?;
            match stream.read(&mut bytes[filled..])? {
                0 => return Err(io::ErrorKind::UnexpectedEof.into()),
                n => filled += n,
            }
        }
        Ok(())
    };
    let mut size = [0; 4];
    read(&mut size)?;
    let size = u32::from_le_bytes(size) as usize;
    if size == 0 || size > MAX_FRAME {
        return Err(invalid());
    }
    let mut bytes = vec![0; size];
    read(&mut bytes)?;
    match serde_json::from_slice(&bytes).map_err(|_| invalid())? {
        Message::InfoReply(info) if info.valid() => Ok(info),
        Message::Reject(reason) => Err(io::Error::other(reason)),
        _ => Err(invalid()),
    }
}
fn safe_name(name: &str) -> String {
    let name: String = name.chars().filter(|c| !c.is_control()).take(24).collect();
    if name.trim().is_empty() {
        "Player".into()
    } else {
        name
    }
}
/// A ban reason as players see it: one line, at most 120 characters.
fn safe_reason(reason: &str) -> String {
    reason
        .chars()
        .filter(|c| !c.is_control())
        .take(120)
        .collect::<String>()
        .trim()
        .to_string()
}
fn invalid() -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, "Invalid multiplayer packet")
}

struct Wire {
    stream: TcpStream,
    incoming: Vec<u8>,
    outgoing: Vec<u8>,
    sent: usize,
    last: Instant,
    closed: bool,
    /// Set once `Hello`/`Welcome` agreed keys: later frames are sealed.
    keys: Option<secure::Keys>,
    /// The peer has sent a sealed frame, so plain ones are refused.
    sealed_in: bool,
    /// When queued bytes last moved on (or there were none).
    moved: Instant,
    /// Bytes read and written so far.
    traffic: (u64, u64),
}
/// Length-prefix bit that marks a sealed frame.
const SEALED: u32 = 1 << 31;
impl Drop for Wire {
    // Closing a socket with unread input makes Windows send a reset, which
    // can discard a Reject the peer has not read yet. Close the sending side
    // and drain the input briefly so the last message arrives.
    fn drop(&mut self) {
        if self.closed || self.stream.shutdown(std::net::Shutdown::Write).is_err() {
            return;
        }
        let Ok(mut stream) = self.stream.try_clone() else {
            return;
        };
        let _ = thread::Builder::new()
            .name("wire-close".into())
            .spawn(move || {
                let _ = stream.set_nonblocking(false);
                let _ = stream.set_read_timeout(Some(Duration::from_millis(100)));
                let deadline = Instant::now() + Duration::from_secs(2);
                let mut buffer = [0_u8; 4096];
                while Instant::now() < deadline {
                    match stream.read(&mut buffer) {
                        Ok(0) => break,
                        Ok(_) => {}
                        Err(e)
                            if matches!(
                                e.kind(),
                                io::ErrorKind::WouldBlock | io::ErrorKind::TimedOut
                            ) => {}
                        Err(_) => break,
                    }
                }
            });
    }
}
/// Close connections so that what was written last still arrives. Closing
/// with unread data resets a connection, and a reset throws away what the
/// other side had not read yet (on macOS and Windows, even what it had
/// received), so first wait a moment for the other side to close.
fn close_gently<'a>(streams: impl IntoIterator<Item = &'a TcpStream>) {
    let mut open: Vec<&TcpStream> = streams.into_iter().collect();
    for stream in &open {
        let _ = stream.set_nonblocking(true);
        let _ = stream.shutdown(std::net::Shutdown::Write);
    }
    let start = Instant::now();
    let mut buffer = [0; 4096];
    while !open.is_empty() && start.elapsed() < GOODBYE {
        open.retain(|stream| {
            let mut stream = *stream;
            match stream.read(&mut buffer) {
                Ok(size) => size > 0,
                Err(e) => e.kind() == io::ErrorKind::WouldBlock,
            }
        });
        thread::sleep(Duration::from_millis(2));
    }
}
/// Tell the other sides that the session ends here, and close.
fn say_goodbye(mut wires: Vec<&mut Wire>) {
    for wire in &mut wires {
        let _ = wire.queue(&Message::Leave);
    }
    let start = Instant::now();
    let waiting = |w: &mut &mut Wire| w.flush().is_ok() && w.backlog() > 0;
    while wires.iter_mut().map(waiting).filter(|w| *w).count() > 0 && start.elapsed() < GOODBYE {
        thread::sleep(Duration::from_millis(2));
    }
    close_gently(wires.iter().map(|w| &w.stream));
}
impl Wire {
    fn new(stream: TcpStream) -> io::Result<Self> {
        stream.set_nonblocking(true)?;
        stream.set_nodelay(true)?;
        Ok(Self {
            stream,
            incoming: Vec::new(),
            outgoing: Vec::new(),
            sent: 0,
            last: Instant::now(),
            closed: false,
            keys: None,
            sealed_in: false,
            moved: Instant::now(),
            traffic: (0, 0),
        })
    }
    /// Bytes waiting for the connection to take them.
    fn backlog(&self) -> usize {
        self.outgoing.len() - self.sent
    }
    fn queue(&mut self, message: &Message) -> io::Result<()> {
        self.queue_bytes(&serde_json::to_vec(message).map_err(|_| invalid())?)
    }
    /// Queue a frame: JSON, or a packet of packets.rs.
    fn queue_bytes(&mut self, data: &[u8]) -> io::Result<()> {
        if data.len() > MAX_FRAME
            || self.outgoing.len() - self.sent + data.len() + secure::TAG + 4 > MAX_FRAME * 4
        {
            return Err(invalid());
        }
        let (data, flag) = match &mut self.keys {
            Some(keys) => (keys.seal(data), SEALED),
            None => (data.to_vec(), 0),
        };
        self.outgoing.drain(..self.sent);
        self.sent = 0;
        self.outgoing
            .extend((data.len() as u32 | flag).to_le_bytes());
        self.outgoing.extend(data);
        Ok(())
    }
    fn flush(&mut self) -> io::Result<()> {
        // Bounded work per peer, including partial writes.
        for _ in 0..4 {
            if self.sent == self.outgoing.len() {
                self.moved = Instant::now();
                break;
            }
            match self.stream.write(&self.outgoing[self.sent..]) {
                Ok(0) => return Err(io::ErrorKind::UnexpectedEof.into()),
                Ok(n) => {
                    self.sent += n;
                    self.traffic.1 += n as u64;
                    self.moved = Instant::now();
                }
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => {
                    // The peer takes nothing any more, whatever it sends.
                    if self.moved.elapsed() > TIMEOUT {
                        return Err(io::ErrorKind::TimedOut.into());
                    }
                    break;
                }
                Err(e) => return Err(e),
            }
        }
        Ok(())
    }
    fn read(&mut self) -> io::Result<Vec<Message>> {
        if self.closed {
            return Err(io::ErrorKind::UnexpectedEof.into());
        }
        let mut buffer = [0; 4096];
        let mut messages = Vec::new();
        for _ in 0..4 {
            // A burst of small messages takes several calls to work through.
            // The rest waits in the socket, so the buffer stays bounded.
            if self.incoming.len() >= MAX_FRAME + secure::TAG + 4 {
                break;
            }
            match self.stream.read(&mut buffer) {
                Ok(0) => {
                    self.closed = true;
                    break;
                }
                Ok(n) => {
                    self.incoming.extend(&buffer[..n]);
                    self.traffic.0 += n as u64;
                }
                Err(e) if e.kind() == io::ErrorKind::WouldBlock => break,
                Err(e) => return Err(e),
            }
        }
        while self.incoming.len() >= 4 && messages.len() < 32 {
            let prefix = u32::from_le_bytes(self.incoming[..4].try_into().unwrap());
            let sealed = prefix & SEALED != 0;
            let len = (prefix & !SEALED) as usize;
            let limit = if sealed {
                MAX_FRAME + secure::TAG
            } else {
                MAX_FRAME
            };
            if len == 0 || len > limit || (!sealed && self.sealed_in) {
                return Err(invalid());
            }
            // Sealed frames right behind `Welcome`: the caller sets the
            // keys from it first, then the next read opens them.
            if sealed && self.keys.is_none() {
                break;
            }
            if self.incoming.len() < len + 4 {
                break;
            }
            let frame = &self.incoming[4..len + 4];
            let message = match &mut self.keys {
                Some(keys) if sealed => {
                    self.sealed_in = true;
                    let opened = keys.open(frame).ok_or_else(invalid)?;
                    // JSON starts with '{' or '"', packets below a space.
                    if opened.first().is_some_and(|b| *b < b' ') {
                        Ok(Message::Binary(opened))
                    } else {
                        serde_json::from_slice(&opened)
                    }
                }
                _ => serde_json::from_slice(frame),
            };
            messages.push(message.map_err(|_| invalid())?);
            self.incoming.drain(..len + 4);
            self.last = Instant::now();
        }
        Ok(messages)
    }
}

pub struct Session {
    pub address: SocketAddr,
    stop: Arc<AtomicBool>,
    local: Arc<Mutex<Pose>>,
    report: Arc<Mutex<Report>>,
    mail: Arc<Mailbox>,
    script_keys: Mutex<HashMap<String, String>>,
    /// Large events on their way in.
    parts: Mutex<large::Assembler>,
    discards_told: Mutex<Option<Instant>>,
}
#[derive(Default)]
struct Mailbox {
    outbox: Mutex<Vec<Outbound>>,
    inbox: Mutex<VecDeque<NetEvent>>,
    /// Hosts only: admitted players, including a player host. 0 = DEFAULT_MAX_CLIENTS.
    max_clients: std::sync::atomic::AtomicUsize,
    /// Hosts: published client script bundles by SHA-256.
    scripts: Mutex<HashMap<String, Arc<[u8]>>>,
    /// Clients: bundles to request, and verified bundles received.
    script_requests: Mutex<Vec<String>>,
    script_files: Mutex<Vec<(String, Vec<u8>)>>,
    /// Hosts: the server key, the old salt for migration claims, and
    /// joined players' checked identities.
    server_key: Mutex<Option<Arc<identity::ServerKey>>>,
    identity_salt: Mutex<String>,
    identities: Mutex<HashMap<u32, PlayerIdentity>>,
    /// This game's own traffic, and other players' traffic by owner.
    traffic_out: Mutex<Vec<TrafficPose>>,
    traffic_in: Mutex<HashMap<u32, (Instant, Vec<TrafficPose>)>>,
    /// Hosts: routing buckets (FiveM-style instances). Players not listed
    /// are in bucket 0; buckets listed in `quiet_buckets` share no traffic.
    buckets: Mutex<HashMap<u32, u32>>,
    quiet_buckets: Mutex<HashSet<u32>>,
    /// Hosts with a server key: only players who pass the identity check
    /// may play (see [`Session::set_require_identity`]).
    require_identity: AtomicBool,
    /// Hosts: banned licenses and the reason shown to the player.
    bans: Mutex<HashMap<String, String>>,
    /// Hosts: check players' sustained speed (movement.rs), and the players
    /// caught since the server last asked.
    movement_checks: AtomicBool,
    /// Hosts: players that may wait for a slot when the server is full
    /// (0 = no queue: full servers refuse at once).
    queue_limit: std::sync::atomic::AtomicUsize,
    /// Hosts: when set, only these licenses may join.
    whitelist: Mutex<Option<HashSet<String>>>,
    strikes: Mutex<Vec<(u32, movement::Strike)>>,
    /// Hosts: events discarded per player because they sent too many, with
    /// the name of the last one.
    discarded: Mutex<HashMap<u32, (u32, String)>>,
    /// Hosts: players the server just moved, when and where to if it is
    /// known (allowed jumps).
    teleports: Mutex<HashMap<u32, Approved>>,
    /// Hosts: clients may not share their ambient traffic (`sv_entityLockdown`).
    lockdown: AtomicBool,
    /// Hosts: the server list card.
    card: Mutex<Option<ServerCard>>,
    /// Hosts: speed and teleports are refused, not only reported.
    movement_enforced: AtomicBool,
    /// Hosts: places players may jump to by themselves (spawn points).
    safe_places: Mutex<Vec<[f32; 3]>>,
    /// Hosts: seconds a lost player's place is kept.
    grace: std::sync::atomic::AtomicU32,
    link_changes: Mutex<Vec<(u32, LinkChange)>>,
    /// Hosts: how the players' connections do.
    links: Mutex<HashMap<u32, LinkQuality>>,
    /// Hosts: bytes from and to all players, brought up to date every second.
    bytes: (AtomicU64, AtomicU64),
    /// Hosts: entity changes for the network thread, in order.
    entity_changes: Mutex<Vec<EntityChange>>,
    /// Hosts: players that get entities by replication, not events.
    replicated_to: Mutex<HashSet<u32>>,
    /// Hosts: where owners moved their entities, newest only. Games: the
    /// owned entities to move.
    moves: Mutex<HashMap<(u32, u32), packets::EntityMove>>,
    /// Games: act like one from before `net2`, for tests and comparisons.
    older_game: AtomicBool,
    /// Games: the last correction applied.
    corrected: std::sync::atomic::AtomicU32,
    /// Hosts: the UDP socket, and packets on it that are not the game's.
    socket: Mutex<Option<Arc<UdpSocket>>>,
    strays: Mutex<VecDeque<(SocketAddr, Vec<u8>)>>,
    voice: voice::Post,
}
enum EntityChange {
    Put(Box<entities::NetEntity>, replication::Placement),
    Remove(u32),
}
impl Mailbox {
    fn receive(&self, event: NetEvent) {
        let mut inbox = self.inbox.lock().unwrap();
        if inbox.len() < MAX_INBOX {
            inbox.push_back(event);
        }
    }
    fn take(&self) -> Vec<Outbound> {
        std::mem::take(&mut *self.outbox.lock().unwrap())
    }
    fn link_change(&self, id: u32, change: LinkChange) {
        self.link_changes.lock().unwrap().push((id, change));
    }
    fn bucket_of(&self, id: u32) -> u32 {
        self.buckets.lock().unwrap().get(&id).copied().unwrap_or(0)
    }
    fn capacity(&self) -> usize {
        match self.max_clients.load(Ordering::Relaxed) {
            0 => DEFAULT_MAX_CLIENTS,
            n => n.min(MAX_PLAYERS),
        }
    }
}
impl Session {
    pub fn host(address: SocketAddr, name: &str) -> io::Result<Self> {
        Self::host_resources(address, name, resources::Share::default())
    }
    pub fn host_resources(
        address: SocketAddr,
        name: &str,
        share: resources::Share,
    ) -> io::Result<Self> {
        Self::host_resources_kind(address, name, share, true)
    }
    /// Headless membership host: all twenty slots belong to actual clients.
    pub fn dedicated_resources(
        address: SocketAddr,
        name: &str,
        share: resources::Share,
    ) -> io::Result<Self> {
        Self::host_resources_kind(address, name, share, false)
    }
    fn host_resources_kind(
        address: SocketAddr,
        name: &str,
        share: resources::Share,
        host_player: bool,
    ) -> io::Result<Self> {
        share.manifest.validate()?;
        let (listener, socket) = host::bind(address)?;
        let session = Self::new(listener.local_addr()?, "Starting host");
        let (stop, local, report) = session.shared();
        let mail = session.mail.clone();
        mail.grace.store(DEFAULT_GRACE, Ordering::Relaxed);
        session.set_voice_range(voice::DEFAULT_RANGE);
        session.report.lock().unwrap().voice_range = voice::DEFAULT_RANGE;
        *mail.socket.lock().unwrap() = socket.map(Arc::new);
        let name = safe_name(name);
        thread::Builder::new()
            .name("multiplayer-host".into())
            .spawn(move || {
                host::worker(
                    listener,
                    name,
                    stop,
                    local,
                    report,
                    share,
                    host_player,
                    mail,
                );
            })?;
        Ok(session)
    }
    pub fn join(address: SocketAddr, name: &str) -> io::Result<Self> {
        Self::join_resources(address, name, None)
    }
    pub fn join_resources(
        address: SocketAddr,
        name: &str,
        fingerprint: Option<String>,
    ) -> io::Result<Self> {
        Self::join_kind(address, name, fingerprint, false)
    }
    /// Join the way games did before replication, UDP and reconnect. For
    /// tests and for comparing the two.
    #[doc(hidden)]
    pub fn join_as_older_game(address: SocketAddr, name: &str) -> io::Result<Self> {
        Self::join_kind(address, name, None, true)
    }
    fn join_kind(
        address: SocketAddr,
        name: &str,
        fingerprint: Option<String>,
        older: bool,
    ) -> io::Result<Self> {
        let session = Self::new(address, "Connecting...");
        session.mail.older_game.store(older, Ordering::Relaxed);
        let (stop, local, report) = session.shared();
        let mail = session.mail.clone();
        let name = safe_name(name);
        thread::Builder::new()
            .name("multiplayer-client".into())
            .spawn(move || {
                let connect = || TcpStream::connect_timeout(&address, Duration::from_secs(3));
                let result = client::Game {
                    address,
                    udp: Some(address),
                    name,
                    fingerprint,
                    stop: &stop,
                    local: &local,
                    report: &report,
                    mail: &mail,
                }
                .run(connect);
                let status = match result {
                    Ok(()) => "Disconnected".into(),
                    Err(e)
                        if matches!(
                            e.kind(),
                            io::ErrorKind::UnexpectedEof
                                | io::ErrorKind::ConnectionReset
                                | io::ErrorKind::ConnectionAborted
                        ) =>
                    {
                        "Host disconnected".into()
                    }
                    Err(e) => format!("Connection ended: {e}"),
                };
                publish(&report, &status, false, 0, Vec::new());
            })?;
        Ok(session)
    }
    fn new(address: SocketAddr, status: &str) -> Self {
        Self {
            address,
            stop: Arc::new(AtomicBool::new(false)),
            local: Arc::new(Mutex::new(Pose::default())),
            report: Arc::new(Mutex::new(Report {
                status: status.into(),
                ..Report::default()
            })),
            mail: Arc::default(),
            script_keys: Mutex::default(),
            parts: Mutex::default(),
            discards_told: Mutex::default(),
        }
    }
    #[allow(clippy::type_complexity)]
    fn shared(&self) -> (Arc<AtomicBool>, Arc<Mutex<Pose>>, Arc<Mutex<Report>>) {
        (self.stop.clone(), self.local.clone(), self.report.clone())
    }
    /// Share the traffic this game drives with nearby players.
    pub fn set_traffic(&self, mut cars: Vec<TrafficPose>) {
        cars.truncate(MAX_TRAFFIC);
        *self.mail.traffic_out.lock().unwrap() = cars;
    }
    /// Other players' traffic near this player, by owner.
    pub fn traffic(&self) -> Vec<(u32, Vec<TrafficPose>)> {
        let mut incoming = self.mail.traffic_in.lock().unwrap();
        incoming.retain(|_, (at, _)| at.elapsed() < TRAFFIC_STALE);
        incoming
            .iter()
            .map(|(owner, (_, cars))| (*owner, cars.clone()))
            .collect()
    }
    /// Latest-only mailbox: a slow renderer cannot grow a network queue.
    /// Queue a script event. Hosts send to one player (`Some(id)`) or all
    /// (`None`); clients always send to the server and ignore `target`.
    /// Payloads over one message (4 KiB) travel in parts, up to
    /// [`MAX_LARGE_PAYLOAD`].
    pub fn trigger(&self, target: Option<u32>, name: &str, payload: &str) -> io::Result<()> {
        let large = payload.len() > MAX_EVENT_PAYLOAD;
        let parts = if large {
            if !valid_event_name(name)
                || payload.len() > MAX_LARGE_PAYLOAD
                || serde_json::from_str::<Vec<serde_json::Value>>(payload).is_err()
            {
                return Err(invalid());
            }
            large::split(name, payload)
        } else if valid_event(name, payload) {
            vec![payload.to_string()]
        } else {
            return Err(invalid());
        };
        let mut outbox = self.mail.outbox.lock().unwrap();
        if outbox.len() + parts.len() > MAX_INBOX {
            return Err(io::ErrorKind::WouldBlock.into());
        }
        outbox.extend(parts.into_iter().map(|payload| Outbound::Event {
            target,
            name: if large { large::PART } else { name }.into(),
            payload,
        }));
        Ok(())
    }
    /// Received script events, oldest first.
    pub fn events(&self) -> Vec<NetEvent> {
        let received: Vec<NetEvent> = self.mail.inbox.lock().unwrap().drain(..).collect();
        let mut parts = self.parts.lock().unwrap();
        parts.forget_stale();
        received
            .into_iter()
            .filter_map(|event| parts.accept(event))
            .collect()
    }
    /// Hosts only: players whose events were discarded because they sent
    /// more than the limit, with how many and the last one's name. Empty
    /// until a few seconds after the last report.
    pub fn take_discarded_events(&self) -> HashMap<u32, (u32, String)> {
        let mut told = self.discards_told.lock().unwrap();
        if told.is_some_and(|at| at.elapsed() < DROP_REPORT) {
            return HashMap::new();
        }
        let discarded = std::mem::take(&mut *self.mail.discarded.lock().unwrap());
        if !discarded.is_empty() {
            *told = Some(Instant::now());
        }
        discarded
    }
    /// Hosts only: disconnect a player with a reason shown to them.
    pub fn drop_player(&self, id: u32, reason: &str) {
        self.mail.outbox.lock().unwrap().push(Outbound::Drop {
            target: id,
            reason: reason
                .chars()
                .filter(|c| !c.is_control())
                .take(256)
                .collect(),
        });
    }
    /// Hosts only: serve `data` to clients that request its SHA-256, which is
    /// returned. Publishing again under the same `key` replaces the old bundle.
    pub fn publish_script(&self, key: &str, data: Vec<u8>) -> io::Result<String> {
        if data.len() > MAX_SCRIPT_BYTES {
            return Err(io::Error::other("Client script bundle is too large"));
        }
        let sha256 = resources::hash(&data);
        let mut keys = self.script_keys.lock().unwrap();
        let mut scripts = self.mail.scripts.lock().unwrap();
        if let Some(old) = keys.insert(key.to_string(), sha256.clone()) {
            if old != sha256 && !keys.values().any(|v| v == &old) {
                scripts.remove(&old);
            }
        }
        scripts.insert(sha256.clone(), data.into());
        Ok(sha256)
    }
    /// Hosts only: stop serving the bundle published under `key`.
    pub fn unpublish_script(&self, key: &str) {
        let mut keys = self.script_keys.lock().unwrap();
        if let Some(old) = keys.remove(key) {
            if !keys.values().any(|v| v == &old) {
                self.mail.scripts.lock().unwrap().remove(&old);
            }
        }
    }
    /// Clients only: ask the host for a published bundle.
    pub fn request_script(&self, sha256: &str) {
        let mut requests = self.mail.script_requests.lock().unwrap();
        if requests.len() < MAX_SCRIPT_REQUESTS {
            requests.push(sha256.to_string());
        }
    }
    /// Clients only: bundles received and verified against their SHA-256.
    pub fn take_scripts(&self) -> Vec<(String, Vec<u8>)> {
        std::mem::take(&mut *self.mail.script_files.lock().unwrap())
    }
    /// Hosts only: the key that players sign their identity for. Set it
    /// before players join; without one, players have no license.
    pub fn set_server_key(&self, key: identity::ServerKey) {
        *self.mail.server_key.lock().unwrap() = Some(Arc::new(key));
    }
    /// Hosts only: refuse players who do not pass the identity check. Only
    /// takes effect with a server key. Unverified players cannot move,
    /// send events or download scripts, and are dropped after
    /// [`AUTH_DEADLINE`] without a valid signature.
    pub fn set_require_identity(&self, required: bool) {
        self.mail
            .require_identity
            .store(required, Ordering::Relaxed);
    }
    /// Hosts only: let up to `limit` players wait in a join queue when the
    /// server is full, first come first served (0 turns it off).
    pub fn set_join_queue(&self, limit: usize) {
        self.mail
            .queue_limit
            .store(limit.min(256), Ordering::Relaxed);
    }
    /// Hosts only: `Some` lets only these licenses (64 hex digits) join and
    /// requires the identity check; `None` turns the whitelist off. Players
    /// already in the session stay.
    pub fn set_whitelist(&self, licenses: Option<HashSet<String>>) {
        *self.mail.whitelist.lock().unwrap() =
            licenses.map(|set| set.into_iter().map(|l| l.to_ascii_lowercase()).collect());
    }
    /// Hosts only: watch players' sustained speed; players moving faster
    /// than the game allows are reported by [`Session::take_movement_strikes`].
    pub fn set_movement_checks(&self, on: bool) {
        self.mail.movement_checks.store(on, Ordering::Relaxed);
    }
    /// Hosts only: the server is moving this player (`SetEntityCoords`), so
    /// the jump is not a teleport hack. With the place (as poses have it),
    /// a game that loads for long may arrive late.
    pub fn approve_teleport(&self, id: u32, to: Option<[f32; 3]>) {
        let mut teleports = self.mail.teleports.lock().unwrap();
        teleports.retain(|_, (at, _)| at.elapsed() < ARRIVAL_GRACE);
        teleports.insert(id, (Instant::now(), to));
    }
    /// Hosts only: what the server list shows about this server (`None` or
    /// an empty card: nothing beyond the name).
    pub fn set_card(&self, card: Option<ServerCard>) {
        *self.mail.card.lock().unwrap() = card.filter(|c| !c.is_empty());
    }
    /// Hosts only: clients stop sharing their ambient traffic cars; only the
    /// server's own entities are networked (FiveM's `sv_entityLockdown`).
    pub fn set_entity_lockdown(&self, on: bool) {
        self.mail.lockdown.store(on, Ordering::Relaxed);
    }
    /// Hosts only: players caught moving too fast since the last call.
    pub fn take_movement_strikes(&self) -> Vec<(u32, movement::Strike)> {
        std::mem::take(&mut *self.mail.strikes.lock().unwrap())
    }
    /// Hosts only: licenses (64 hex digits) that may not join, with the
    /// reason the player sees. Replaces the whole list. Players already in
    /// the session are not dropped; use [`Session::drop_player`] for that.
    pub fn set_bans(&self, bans: HashMap<String, String>) {
        *self.mail.bans.lock().unwrap() = bans
            .into_iter()
            .map(|(license, reason)| (license.to_ascii_lowercase(), safe_reason(&reason)))
            .collect();
    }
    /// Hosts only: the salt of protocol 8 identities. With one, players'
    /// games also report their old identity as a migration claim.
    pub fn set_identity_salt(&self, salt: &str) {
        *self.mail.identity_salt.lock().unwrap() =
            salt.chars().filter(|c| !c.is_control()).take(128).collect();
    }
    /// Hosts only: a joined player's license (their signature-checked
    /// public key for this server, 64 hex digits).
    pub fn identity(&self, id: u32) -> Option<String> {
        self.player_identity(id).map(|i| i.license)
    }
    /// Hosts only: the license and any old-identity claim.
    pub fn player_identity(&self, id: u32) -> Option<PlayerIdentity> {
        self.mail.identities.lock().unwrap().get(&id).cloned()
    }
    /// Hosts only: admitted player limit (1..=MAX_PLAYERS), like `sv_maxclients`.
    pub fn set_max_clients(&self, count: usize) {
        self.mail
            .max_clients
            .store(count.clamp(1, MAX_PLAYERS), Ordering::Relaxed);
    }
    pub fn max_clients(&self) -> usize {
        self.mail.capacity()
    }
    /// Hosts only: move a player into a routing bucket, like FiveM's
    /// `SetPlayerRoutingBucket`. Players only see, and share traffic and
    /// passenger seats with, players in their own bucket. Bucket 0 is the
    /// default world. Script events are not filtered.
    pub fn set_routing_bucket(&self, id: u32, bucket: u32) {
        let mut buckets = self.mail.buckets.lock().unwrap();
        if bucket == 0 {
            buckets.remove(&id);
        } else if buckets.len() < MAX_PLAYERS * 2 || buckets.contains_key(&id) {
            buckets.insert(id, bucket);
        }
    }
    /// Hosts only: the player's routing bucket (0 when never set).
    pub fn routing_bucket(&self, id: u32) -> u32 {
        self.mail.bucket_of(id)
    }
    /// Hosts only: whether players in `bucket` share their traffic NPCs,
    /// like FiveM's `SetRoutingBucketPopulationEnabled`. Enabled by default.
    pub fn set_bucket_population(&self, bucket: u32, enabled: bool) {
        let mut quiet = self.mail.quiet_buckets.lock().unwrap();
        if enabled {
            quiet.remove(&bucket);
        } else if quiet.len() < 1024 {
            quiet.insert(bucket);
        }
    }
    pub fn bucket_population(&self, bucket: u32) -> bool {
        !self.mail.quiet_buckets.lock().unwrap().contains(&bucket)
    }
    /// Hosts only: refuse impossible movement instead of only reporting it.
    /// The player is sent back to where the server last accepted them.
    /// Needs [`Session::set_movement_checks`].
    pub fn set_movement_enforced(&self, on: bool) {
        self.mail.movement_enforced.store(on, Ordering::Relaxed);
    }
    /// Hosts only: places (runtime coordinates) a game may put its player
    /// by itself, such as the world's spawn points.
    pub fn set_safe_places(&self, places: Vec<[f32; 3]>) {
        *self.mail.safe_places.lock().unwrap() = places;
    }
    /// Hosts only: how long a player who lost the connection may come back
    /// to the same place (0-300 seconds, 0 turns it off).
    pub fn set_reconnect_grace(&self, seconds: u32) {
        self.mail.grace.store(seconds.min(300), Ordering::Relaxed);
    }
    /// Hosts only: players whose connection broke or came back since the
    /// last call. A player who does not return simply leaves `peers`.
    pub fn take_link_changes(&self) -> Vec<(u32, LinkChange)> {
        std::mem::take(&mut *self.mail.link_changes.lock().unwrap())
    }
    /// Hosts only: how well this player's game reaches the server, checked
    /// every second. `None` for older games.
    pub fn link_quality(&self, id: u32) -> Option<LinkQuality> {
        self.mail.links.lock().unwrap().get(&id).copied()
    }
    /// Hosts only: bytes received from and sent to players since the start,
    /// brought up to date every second.
    pub fn total_bytes(&self) -> (u64, u64) {
        let (read, written) = &self.mail.bytes;
        (
            read.load(Ordering::Relaxed),
            written.load(Ordering::Relaxed),
        )
    }
    /// Hosts only: add an entity or update it. Players near `place` get it.
    pub fn put_entity(&self, entity: entities::NetEntity, place: replication::Placement) {
        let change = EntityChange::Put(Box::new(entity), place);
        self.mail.entity_changes.lock().unwrap().push(change);
    }
    /// Hosts only: take an entity away from every player.
    pub fn remove_entity(&self, handle: u32) {
        let change = EntityChange::Remove(handle);
        self.mail.entity_changes.lock().unwrap().push(change);
    }
    /// Hosts only: whether this player gets [`Session::put_entity`]
    /// entities. Older games need them as script events.
    pub fn replicates_to(&self, id: u32) -> bool {
        self.mail.replicated_to.lock().unwrap().contains(&id)
    }
    /// Hosts only: moves players made to entities since the last call, by
    /// player. The caller checks that they own the entity.
    pub fn take_entity_moves(&self) -> Vec<(u32, EntityMove)> {
        let moves = std::mem::take(&mut *self.mail.moves.lock().unwrap());
        moves.into_iter().map(|((id, _), m)| (id, m)).collect()
    }
    /// Games only: where the entities this player owns are now. Sent with
    /// every input until replaced; at most [`MAX_MOVES`].
    pub fn set_entity_moves(&self, moves: &[EntityMove]) {
        *self.mail.moves.lock().unwrap() = moves
            .iter()
            .take(MAX_MOVES)
            .map(|m| ((0, m.handle), *m))
            .collect();
    }
    /// Games only: this correction has been applied to the player.
    pub fn corrected(&self, number: u32) {
        self.mail.corrected.store(number, Ordering::Relaxed);
    }
    /// This session's voices, for the thread that plays and records them.
    pub fn voice(&self) -> voice::VoiceLink {
        voice::VoiceLink(self.mail.clone())
    }
    /// Games only: speak to these from now on.
    pub fn set_voice_targets(&self, targets: voice::Targets) {
        *self.mail.voice.targets.lock().unwrap() = targets;
    }
    /// The voice channel of every player who is in one.
    pub fn voice_channels(&self) -> HashMap<u32, u32> {
        self.mail.voice.channels.lock().unwrap().clone()
    }
    /// Hosts only: how far voices carry by themselves; 0 turns voice chat off.
    pub fn set_voice_range(&self, metres: f32) {
        let range = voice::pack_range(metres);
        self.mail.voice.range.store(range, Ordering::Relaxed);
    }
    /// Hosts only: nobody hears this player until it is taken back.
    pub fn set_voice_muted(&self, id: u32, muted: bool) {
        let mut all = self.mail.voice.muted.lock().unwrap();
        if muted {
            all.insert(id);
        } else {
            all.remove(&id);
        }
    }
    pub fn voice_muted(&self, id: u32) -> bool {
        self.mail.voice.muted.lock().unwrap().contains(&id)
    }
    /// Hosts only: UDP packets that arrived on the game's port but are not
    /// the game's (remote console).
    pub fn take_stray_packets(&self) -> Vec<(SocketAddr, Vec<u8>)> {
        self.mail.strays.lock().unwrap().drain(..).collect()
    }
    /// Hosts only: answer such a packet. False without UDP.
    pub fn send_packet(&self, to: SocketAddr, data: &[u8]) -> bool {
        let socket = self.mail.socket.lock().unwrap().clone();
        socket.is_some_and(|s| s.send_to(data, to).is_ok())
    }
    /// Hosts only: whether UDP is open next to TCP on the same port.
    pub fn has_udp(&self) -> bool {
        self.mail.socket.lock().unwrap().is_some()
    }
    pub fn update(&self, pose: Pose) -> Option<Report> {
        if pose.valid() {
            if let Ok(mut local) = self.local.try_lock() {
                *local = pose;
            }
        }
        self.report.try_lock().ok().map(|r| r.clone())
    }
}
impl Drop for Session {
    fn drop(&mut self) {
        self.stop.store(true, Ordering::Relaxed);
    }
}
fn publish(report: &Mutex<Report>, status: &str, connected: bool, id: u32, peers: Vec<Peer>) {
    let mut r = report.lock().unwrap();
    r.status = status.into();
    r.connected = connected;
    r.reconnecting = false;
    if !connected {
        r.round_trip = None;
    }
    r.local_id = id;
    r.peers = peers;
    r.revision = r.revision.wrapping_add(1);
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn traffic_reaches_nearby_players_and_skips_older_games() {
        let host = Session::host(address(), "Host").unwrap();
        let a = Session::join(host.address, "A").unwrap();
        let b = Session::join(host.address, "B").unwrap();
        // An older game that never announced traffic support.
        let (mut old, _, _) = handshake(&host, None);
        old.queue(&Message::Pose(Pose::default())).unwrap();
        old.flush().unwrap();
        let car = TrafficPose::new(7, 12, [10.0, 2.5, -40.25], 3.0, 13.4);
        assert_eq!(car.position(), [10.0, 2.5, -40.25]);
        assert!((car.yaw() - 3.0).abs() < 0.001 && (car.speed() - 13.4).abs() < 0.01);
        a.set_traffic(vec![car]);
        host.set_traffic(vec![TrafficPose::new(1, 3, [0.0; 3], 0.0, 0.0)]);
        let far = Pose {
            position: [5000.0, 0.0, 5000.0],
            ..Pose::default()
        };
        let deadline = Instant::now() + Duration::from_secs(30);
        let (mut b_saw_a, mut b_saw_host, mut host_saw_a, mut a_saw_host) =
            (false, false, false, false);
        while !(b_saw_a && b_saw_host && host_saw_a && a_saw_host) {
            assert!(Instant::now() < deadline, "traffic never arrived");
            for session in [&host, &a, &b] {
                session.update(Pose::default());
            }
            let ids = |s: &Session| {
                s.traffic()
                    .into_iter()
                    .map(|(owner, cars)| (owner, cars.len()))
                    .collect::<Vec<_>>()
            };
            let (seen_b, seen_host, seen_a) = (ids(&b), ids(&host), ids(&a));
            let a_id = a.report.lock().unwrap().local_id;
            b_saw_a |= seen_b.contains(&(a_id, 1));
            b_saw_host |= seen_b.contains(&(0, 1));
            host_saw_a |= seen_host.contains(&(a_id, 1));
            a_saw_host |= seen_a.contains(&(0, 1));
            assert!(
                seen_a.iter().all(|(owner, _)| *owner != a_id),
                "own traffic echoed"
            );
            thread::sleep(Duration::from_millis(20));
        }
        assert_eq!(b.traffic().iter().find(|(o, _)| *o != 0).unwrap().1[0], car);
        // The older game got no traffic messages and is still connected.
        let mut messages = Vec::new();
        let until = Instant::now() + Duration::from_millis(300);
        while Instant::now() < until {
            old.queue(&Message::Pose(Pose::default())).unwrap();
            old.flush().unwrap();
            messages.extend(old.read().unwrap());
            thread::sleep(Duration::from_millis(20));
        }
        assert!(messages
            .iter()
            .all(|m| !matches!(m, Message::TrafficOf { .. })));
        // A player far away stops receiving it.
        let deadline = Instant::now() + Duration::from_secs(30);
        loop {
            assert!(Instant::now() < deadline, "far player kept traffic");
            host.update(Pose::default());
            a.update(Pose::default());
            b.update(far);
            if b.traffic().is_empty() {
                break;
            }
            thread::sleep(Duration::from_millis(50));
        }
    }
    #[test]
    fn gameplay_round_trip_is_measured_on_the_active_connection() {
        let host = Session::host(address(), "Host").unwrap();
        let guest = Session::join(host.address, "Guest").unwrap();
        wait(|| {
            host.update(Pose::default());
            guest.update(Pose::default());
            report(&guest).round_trip.is_some()
        });
        let measured = report(&guest).round_trip.unwrap();
        assert!(measured > Duration::ZERO && measured < TIMEOUT);
    }
    #[test]
    fn players_through_the_conditioner_see_its_ping() {
        let host = Session::host(address(), "Host").unwrap();
        let link = conditioner::Link {
            ping_ms: 150,
            ..conditioner::Link::PERFECT
        };
        let relay = conditioner::Conditioner::start(host.address, link).unwrap();
        let guest = Session::join(relay.address(), "Guest").unwrap();
        wait(|| {
            host.update(Pose::default());
            guest.update(Pose::default());
            report(&guest).connected && report(&guest).round_trip.is_some()
        });
        let measured = report(&guest).round_trip.unwrap();
        assert!(measured >= Duration::from_millis(145), "{measured:?}");
        assert!(relay.traffic()[0].down.load(Ordering::Relaxed) > 0);
    }
    #[test]
    fn published_script_bundles_reach_requesting_clients_verified() {
        let host = Session::host(address(), "Host").unwrap();
        let guest = Session::join(host.address, "Guest").unwrap();
        wait(|| {
            host.update(Pose::default());
            report(&guest).local_id != 0
        });
        let big: Vec<u8> = (0..20_000).map(|i| (i % 251) as u8).collect();
        let sha = host.publish_script("demo", big.clone()).unwrap();
        // Unknown hashes end immediately; later requests still arrive.
        guest.request_script(&"0".repeat(64));
        guest.request_script(&sha);
        let mut received = Vec::new();
        wait(|| {
            host.update(Pose::default());
            guest.update(Pose::default());
            received.extend(guest.take_scripts());
            !received.is_empty()
        });
        assert_eq!(received, vec![(sha.clone(), big)]);
        // Replaced bundles are no longer served.
        let newer = host.publish_script("demo", b"new".to_vec()).unwrap();
        assert!(!host.mail.scripts.lock().unwrap().contains_key(&sha));
        host.unpublish_script("demo");
        assert!(!host.mail.scripts.lock().unwrap().contains_key(&newer));
    }
    #[test]
    fn identities_are_signed_per_server_and_stay_off_snapshots() {
        set_identity_secret("player-secret");
        let secret = IDENTITY_SECRET.get().unwrap().clone();
        let mut seen = Vec::new();
        for salt in ["", "old-salt"] {
            let key = identity::ServerKey::generate();
            let public = key.public_hex();
            let host = Session::host(address(), "Host").unwrap();
            host.set_server_key(key);
            host.set_identity_salt(salt);
            let guest = Session::join(host.address, "Guest").unwrap();
            let mut id = 0;
            wait(|| {
                host.update(Pose::default());
                id = report(&guest).local_id;
                id != 0 && host.identity(id).is_some()
            });
            let checked = host.player_identity(id).unwrap();
            assert_eq!(checked.license, identity::license(&secret, &public));
            // Old servers also get the old identity, as a claim only.
            let legacy = (!salt.is_empty()).then(|| legacy_identity(&secret, salt));
            assert_eq!(checked.legacy, legacy);
            assert!(!serde_json::to_string(&report(&guest).peers)
                .unwrap()
                .contains(&checked.license));
            seen.push(checked.license);
        }
        assert_ne!(seen[0], seen[1]);
        // Without a server key the server gets no identity.
        let host = Session::host(address(), "Host").unwrap();
        let guest = Session::join(host.address, "Guest").unwrap();
        wait(|| report(&guest).local_id != 0 && report(&host).peers.len() >= 2);
        assert_eq!(host.identity(report(&guest).local_id), None);
    }

    #[test]
    fn wanted_stars_and_sirens_travel_only_when_set() {
        let quiet = serde_json::to_string(&Pose::default()).unwrap();
        assert!(!quiet.contains("wanted"), "older games see nothing new");
        let old: Pose = serde_json::from_str(&quiet).unwrap();
        assert_eq!(old.wanted, 0);
        let wanted = Pose {
            wanted: 3,
            ..Pose::default()
        };
        let back: Pose = serde_json::from_str(&serde_json::to_string(&wanted).unwrap()).unwrap();
        assert_eq!(back.wanted, 3);
        assert!(back.valid());
        assert!(!Pose {
            wanted: 7,
            ..wanted
        }
        .valid());
        let mut car = TrafficPose::new(1, 2, [0.0; 3], 0.0, 0.0);
        assert!(!serde_json::to_string(&car).unwrap().contains("siren"));
        car.siren = true;
        let back: TrafficPose =
            serde_json::from_str(&serde_json::to_string(&car).unwrap()).unwrap();
        assert!(back.siren);
    }

    /// Sends `Hello` without waiting for an answer.
    fn handshake_raw(host: &Session, nonce: Option<String>) -> (Wire, u32, Option<Challenge>) {
        let mut wire = Wire::new(TcpStream::connect(host.address).unwrap()).unwrap();
        wire.queue(&Message::Hello {
            version: VERSION,
            name: "Raw".into(),
            resources: None,
            nonce,
            traffic: false,
            kx: secure::Exchange::generate().public_hex(),
            net2: None,
        })
        .unwrap();
        wire.flush().unwrap();
        (wire, 0, None)
    }
    /// A raw client speaking the protocol by hand.
    fn handshake(host: &Session, nonce: Option<String>) -> (Wire, u32, Option<Challenge>) {
        let (wire, id, challenge, _) = handshake_kx(host, nonce);
        (wire, id, challenge)
    }
    /// Like `handshake`, and also the connection's two X25519 keys.
    fn handshake_kx(
        host: &Session,
        nonce: Option<String>,
    ) -> (Wire, u32, Option<Challenge>, (String, String)) {
        let mut wire = Wire::new(TcpStream::connect(host.address).unwrap()).unwrap();
        let mut exchange = Some(secure::Exchange::generate());
        wire.queue(&Message::Hello {
            version: VERSION,
            name: "Raw".into(),
            resources: None,
            nonce,
            traffic: false,
            kx: exchange.as_ref().unwrap().public_hex(),
            net2: None,
        })
        .unwrap();
        wire.flush().unwrap();
        let mut welcome = None;
        wait(|| {
            host.update(Pose::default());
            for message in wire.read().unwrap() {
                if let Message::Welcome {
                    id, challenge, kx, ..
                } = message
                {
                    let exchange = exchange.take().unwrap();
                    let client_kx = exchange.public_hex();
                    wire.keys = exchange.finish(&kx, true);
                    welcome = Some((id, challenge, (client_kx, kx)));
                }
            }
            welcome.is_some()
        });
        let (id, challenge, kx) = welcome.unwrap();
        (wire, id, challenge, kx)
    }
    fn closed(host: &Session, wire: &mut Wire) {
        wait(|| {
            host.update(Pose::default());
            let _ = wire.flush();
            wire.read().is_err() || wire.closed
        });
    }

    #[test]
    fn replayed_forged_and_unsigned_identities_are_refused() {
        let host = Session::host(address(), "Host").unwrap();
        host.set_server_key(identity::ServerKey::generate());
        host.set_identity_salt("old-salt");

        // An honest answer, recorded by an eavesdropper.
        let client = identity::nonce();
        let (mut wire, id, challenge, (client_kx, server_kx)) =
            handshake_kx(&host, Some(client.clone()));
        let challenge = challenge.expect("signed challenge");
        assert!(identity::verify_welcome(
            &challenge.server_key,
            &client,
            &challenge.nonce,
            id,
            &client_kx,
            &server_kx,
            &challenge.proof
        ));
        // A middleman who swaps in their own key breaks the signature.
        assert!(!identity::verify_welcome(
            &challenge.server_key,
            &client,
            &challenge.nonce,
            id,
            &secure::Exchange::generate().public_hex(),
            &server_kx,
            &challenge.proof
        ));
        let (key, signature) = identity::sign_auth(
            "victim",
            &challenge.server_key,
            &client,
            &challenge.nonce,
            id,
            None,
        );
        let recorded = Message::Auth {
            key: key.clone(),
            signature,
            legacy: None,
        };
        wire.queue(&recorded).unwrap();
        wire.flush().unwrap();
        wait(|| {
            host.update(Pose::default());
            host.identity(id).is_some()
        });
        assert_eq!(host.identity(id), Some(key.clone()));

        // Replaying it on a new connection fails: new nonces, new player ID.
        let (mut replay, other, _) = handshake(&host, Some(client.clone()));
        replay.queue(&recorded).unwrap();
        closed(&host, &mut replay);
        assert_eq!(host.identity(other), None);

        // Claiming someone's old identity without a matching signature fails.
        let client = identity::nonce();
        let (mut forged, other, challenge) = handshake(&host, Some(client.clone()));
        let challenge = challenge.unwrap();
        let (key, signature) = identity::sign_auth(
            "attacker",
            &challenge.server_key,
            &client,
            &challenge.nonce,
            other,
            None,
        );
        forged
            .queue(&Message::Auth {
                key,
                signature,
                legacy: Some("a".repeat(64)),
            })
            .unwrap();
        closed(&host, &mut forged);
        assert_eq!(host.identity(other), None);

        // An older game's unsigned identity is accepted as a connection
        // but gives no license.
        let (mut old, other, challenge) = handshake(&host, None);
        assert!(challenge.is_none());
        old.queue(&Message::Identity("b".repeat(64))).unwrap();
        old.queue(&Message::Pose(Pose::default())).unwrap();
        wait(|| {
            host.update(Pose::default());
            let _ = old.flush();
            let _ = old.read();
            report(&host).peers.iter().any(|p| p.id == other)
        });
        assert_eq!(host.identity(other), None);
        drop(wire);
    }
    /// Reads until the host closes the connection; returns its `Reject`.
    fn rejection(host: &Session, wire: &mut Wire) -> Option<String> {
        let mut reason = None;
        wait_up_to(AUTH_DEADLINE + Duration::from_secs(5), || {
            host.update(Pose::default());
            let _ = wire.flush();
            match wire.read() {
                Ok(messages) => {
                    for message in messages {
                        if let Message::Reject(text) = message {
                            reason = Some(text);
                        }
                    }
                    wire.closed
                }
                Err(_) => true,
            }
        });
        reason
    }
    fn honest_auth(
        wire: &mut Wire,
        secret: &str,
        client: &str,
        id: u32,
        challenge: &Challenge,
    ) -> String {
        let (key, signature) = identity::sign_auth(
            secret,
            &challenge.server_key,
            client,
            &challenge.nonce,
            id,
            None,
        );
        wire.queue(&Message::Auth {
            key: key.clone(),
            signature,
            legacy: None,
        })
        .unwrap();
        wire.flush().unwrap();
        key
    }

    #[test]
    fn servers_that_require_identity_admit_only_verified_unbanned_players() {
        let host =
            Session::dedicated_resources(address(), "Strict", resources::Share::default()).unwrap();
        host.set_server_key(identity::ServerKey::generate());
        host.set_require_identity(true);

        // No nonce: an unsigned or older game is refused at once.
        let (mut unsigned, _, _) = handshake_raw(&host, None);
        assert_eq!(rejection(&host, &mut unsigned).as_deref(), Some(UNVERIFIED));

        // Moving before signing ends the connection; the player never shows.
        let (mut early, early_id, challenge) = handshake(&host, Some(identity::nonce()));
        assert!(challenge.is_some());
        early.queue(&Message::Pose(Pose::default())).unwrap();
        rejection(&host, &mut early);
        assert!(report(&host).peers.iter().all(|p| p.id != early_id));

        // An honest player signs, then plays.
        let client = identity::nonce();
        let (mut honest, id, challenge) = handshake(&host, Some(client.clone()));
        let license = honest_auth(&mut honest, "good player", &client, id, &challenge.unwrap());
        honest.queue(&Message::Pose(Pose::default())).unwrap();
        wait(|| {
            host.update(Pose::default());
            let _ = honest.flush();
            let _ = honest.read();
            report(&host).peers.iter().any(|p| p.id == id)
        });
        assert_eq!(host.identity(id), Some(license));

        // A banned license is refused with the reason.
        let client = identity::nonce();
        let (probe, probe_id, challenge) = handshake(&host, Some(client.clone()));
        let challenge = challenge.unwrap();
        let (banned, _) = identity::sign_auth(
            "cheater",
            &challenge.server_key,
            &client,
            &challenge.nonce,
            probe_id,
            None,
        );
        drop(probe);
        host.set_bans(HashMap::from([(
            banned.to_ascii_uppercase(),
            "Speed hacks\n".to_string(),
        )]));
        let client = identity::nonce();
        let (mut cheater, cheater_id, challenge) = handshake(&host, Some(client.clone()));
        honest_auth(
            &mut cheater,
            "cheater",
            &client,
            cheater_id,
            &challenge.unwrap(),
        );
        assert_eq!(
            rejection(&host, &mut cheater).as_deref(),
            Some("You are banned from this server: Speed hacks")
        );
        assert_eq!(host.identity(cheater_id), None);

        // Saying hello and never signing times out.
        let (mut silent, silent_id, _) = handshake(&host, Some(identity::nonce()));
        assert_eq!(
            rejection(&host, &mut silent).as_deref(),
            Some("Player identity check timed out.")
        );
        assert!(report(&host).peers.iter().all(|p| p.id != silent_id));
        // The honest player is still there.
        assert!(report(&host).peers.iter().any(|p| p.id == id));
        drop(honest);
    }
    #[test]
    fn whitelisted_servers_admit_only_listed_licenses() {
        let host =
            Session::dedicated_resources(address(), "Club", resources::Share::default()).unwrap();
        host.set_server_key(identity::ServerKey::generate());
        // No set_require_identity: the whitelist alone requires signing.
        let client = identity::nonce();
        let (probe, id, challenge) = handshake(&host, Some(client.clone()));
        let challenge = challenge.unwrap();
        let (friend, _) = identity::sign_auth(
            "friend",
            &challenge.server_key,
            &client,
            &challenge.nonce,
            id,
            None,
        );
        drop(probe);
        host.set_whitelist(Some(HashSet::from([friend.to_ascii_uppercase()])));

        let (mut unsigned, _, _) = handshake_raw(&host, None);
        assert_eq!(rejection(&host, &mut unsigned).as_deref(), Some(UNVERIFIED));

        let client = identity::nonce();
        let (mut stranger, sid, challenge) = handshake(&host, Some(client.clone()));
        let key = honest_auth(&mut stranger, "stranger", &client, sid, &challenge.unwrap());
        let reason = rejection(&host, &mut stranger).unwrap();
        assert_eq!(
            reason,
            format!("This server is whitelisted. Ask its staff to add you: license:{key}")
        );

        let client = identity::nonce();
        let (mut ok, fid, challenge) = handshake(&host, Some(client.clone()));
        honest_auth(&mut ok, "friend", &client, fid, &challenge.unwrap());
        wait(|| {
            host.update(Pose::default());
            let _ = ok.read();
            host.identity(fid).is_some()
        });
        assert_eq!(host.identity(fid), Some(friend));
    }
    fn address() -> SocketAddr {
        "127.0.0.1:0".parse().unwrap()
    }
    fn wait(condition: impl FnMut() -> bool) {
        wait_up_to(Duration::from_secs(5), condition);
    }
    /// For tests with many sessions: on a busy CI runner, with the other
    /// tests running alongside, 30 players take longer than 5 s to connect.
    fn wait_up_to(limit: Duration, condition: impl FnMut() -> bool) {
        wait_or_explain(limit, condition, String::new);
    }
    /// Like `wait_up_to`, and on a timeout the panic says what `explain`
    /// sees then, so a CI failure shows where the test got stuck.
    fn wait_or_explain(
        limit: Duration,
        mut condition: impl FnMut() -> bool,
        explain: impl Fn() -> String,
    ) {
        let start = Instant::now();
        while !condition() {
            assert!(
                start.elapsed() < limit,
                "network test timed out after {limit:?}. {}",
                explain()
            );
            thread::sleep(Duration::from_millis(10));
        }
    }
    fn report(s: &Session) -> Report {
        s.update(Pose::default());
        s.report.lock().unwrap().clone()
    }
    fn pair() -> (TcpStream, Wire) {
        let listener = TcpListener::bind(address()).unwrap();
        let sender = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let receiver = Wire::new(listener.accept().unwrap().0).unwrap();
        (sender, receiver)
    }
    #[test]
    fn server_browsers_read_live_status_without_joining() {
        let mut share = resources::Share::default();
        share.manifest.content_pack = Some("sare-rp-town".into());
        let host = Session::dedicated_resources(address(), "Town RP", share).unwrap();
        host.set_max_clients(8);
        let info = query(host.address).unwrap();
        assert_eq!(
            info,
            ServerInfo {
                name: "Town RP".into(),
                players: 0,
                capacity: 8,
                version: VERSION,
                content_pack: Some("sare-rp-town".into()),
                card: None,
            }
        );
        host.set_card(Some(ServerCard::new(
            "Serious RP\u{7}, Norwegian city",
            "rp, norsk, , whitelist",
            "nb-NO",
            "No RDM|No VDM| ",
            "https://discord.gg/abc-123",
        )));
        let card = query(host.address).unwrap().card.unwrap();
        assert_eq!(card.description, "Serious RP, Norwegian city");
        assert_eq!(card.tags, ["rp", "norsk", "whitelist"]);
        assert_eq!(card.rules, ["No RDM", "No VDM"]);
        assert_eq!(card.discord, "https://discord.gg/abc-123");
        // Anything that is not a Discord invite is dropped.
        assert!(
            ServerCard::new("", "", "", "", "https://evil.example/discord.gg/x")
                .discord
                .is_empty()
        );
        let guest = Session::join(host.address, "Guest").unwrap();
        wait(|| report(&guest).connected);
        wait(|| query(host.address).is_ok_and(|i| i.players == 1));
        // A query is not a player and leaves no peer behind.
        assert_eq!(report(&host).peers.len(), 1);
        let player_host = Session::host(address(), "Sam").unwrap();
        let info = query(player_host.address).unwrap();
        assert_eq!(
            (info.name.as_str(), info.players, info.content_pack),
            ("Sam", 1, None)
        );
    }
    #[test]
    fn fragmented_and_combined_frames_preserve_message_boundaries() {
        let (mut sender, mut wire) = pair();
        let data = serde_json::to_vec(&Message::Welcome {
            id: 7,
            salt: String::new(),
            challenge: None,
            traffic: false,
            kx: String::new(),
            net2: None,
        })
        .unwrap();
        let mut frame = (data.len() as u32).to_le_bytes().to_vec();
        frame.extend(data);
        sender.write_all(&frame[..2]).unwrap();
        thread::sleep(Duration::from_millis(20));
        assert!(wire.read().unwrap().is_empty());
        sender.write_all(&frame[2..]).unwrap();
        sender.write_all(&frame).unwrap();
        let mut received = Vec::new();
        wait(|| {
            received.extend(wire.read().unwrap());
            received.len() == 2
        });
        assert!(received
            .iter()
            .all(|m| matches!(m, Message::Welcome { id: 7, .. })));
    }
    #[test]
    fn a_burst_of_small_messages_is_not_refused() {
        let (mut sender, mut wire) = pair();
        let frame = serde_json::to_vec(&Message::Ping(7)).unwrap();
        let mut burst = Vec::new();
        for _ in 0..4000 {
            burst.extend((frame.len() as u32).to_le_bytes());
            burst.extend(&frame);
        }
        let writer = std::thread::spawn(move || sender.write_all(&burst).map(|()| sender));
        let mut received = 0;
        wait(|| {
            // One read gives a few messages at a time: pause only when there
            // are none, or slow machines sleep away the time limit.
            loop {
                let count = wire.read().unwrap().len();
                received += count;
                if count == 0 {
                    break;
                }
            }
            received == 4000
        });
        writer.join().unwrap().unwrap();
    }
    #[test]
    fn oversized_frames_and_slow_writer_queues_are_bounded() {
        let (mut sender, mut wire) = pair();
        sender
            .write_all(&((MAX_FRAME + 1) as u32).to_le_bytes())
            .unwrap();
        wait(|| wire.read().is_err());
        let (_, mut wire) = pair();
        let message = Message::Reject("x".repeat(8000));
        for _ in 0..8 {
            wire.queue(&message).unwrap();
        }
        assert!(wire.queue(&message).is_err());
    }
    #[test]
    fn rejects_invalid_pose_and_sanitizes_names() {
        assert!(Pose::default().valid());
        assert!(!Pose {
            yaw: f32::NAN,
            ..Pose::default()
        }
        .valid());
        assert!(!Pose {
            position: [f32::INFINITY, 0.0, 0.0],
            ..Pose::default()
        }
        .valid());
        assert!(!Pose {
            speed: 300.0,
            ..Pose::default()
        }
        .valid());
        assert!(!Pose {
            car_model: 256,
            ..Pose::default()
        }
        .valid());
        assert!(!Pose {
            ped_model: u16::MAX,
            ..Pose::default()
        }
        .valid());
        assert_eq!(safe_name("\n\0"), "Player");
        assert!(!Pose {
            driving: true,
            ..Pose::default()
        }
        .valid());
        for car in [
            VehiclePose {
                position: [f32::NAN, 0.0, 0.0],
                ..VehiclePose::default()
            },
            VehiclePose {
                position: [20001.0, 0.0, 0.0],
                ..VehiclePose::default()
            },
            VehiclePose {
                speed: 201.0,
                ..VehiclePose::default()
            },
            VehiclePose {
                pitch: f32::INFINITY,
                ..VehiclePose::default()
            },
        ] {
            assert!(!Pose {
                vehicle: Some(car),
                ..Pose::default()
            }
            .valid());
        }
        assert_eq!(safe_name(&"p".repeat(50)).len(), 24);
    }
    #[test]
    fn passenger_request_roundtrip_follows_driver_and_leaves_without_disconnect() {
        let host = Session::host(address(), "Driver").unwrap();
        let guest = Session::join(host.address, "Passenger").unwrap();
        let mut driver = Pose {
            vehicle: Some(VehiclePose::default()),
            ..Pose::default()
        };
        wait(|| {
            host.update(driver);
            guest.update(Pose::default());
            guest
                .report
                .lock()
                .unwrap()
                .clone()
                .peers
                .iter()
                .any(|p| p.id == 0 && p.pose.vehicle.is_some())
        });
        let mut rider = Pose {
            ride_request: Some(RideRequest {
                sequence: 1,
                owner: Some(0),
            }),
            ..Pose::default()
        };
        wait(|| {
            host.update(driver);
            guest.update(rider);
            guest
                .report
                .lock()
                .unwrap()
                .clone()
                .peers
                .iter()
                .any(|p| p.name == "Passenger" && p.pose.ride.is_some())
        });
        driver.vehicle.as_mut().unwrap().position = [10.0, 0.0, 0.0];
        driver.vehicle.as_mut().unwrap().speed = 10.0;
        wait(|| {
            host.update(driver);
            guest.update(rider);
            guest
                .report
                .lock()
                .unwrap()
                .clone()
                .peers
                .iter()
                .any(|p| p.name == "Passenger" && p.pose.position[0] > 10.0 && p.pose.speed == 10.0)
        });
        rider.ride_request = Some(RideRequest {
            sequence: 2,
            owner: None,
        });
        wait(|| {
            guest.update(rider);
            let r = guest.report.lock().unwrap().clone();
            r.connected
                && r.peers.iter().any(|p| {
                    p.name == "Passenger"
                        && p.pose.ride.is_none()
                        && p.pose
                            .ride_reply
                            .is_some_and(|reply| reply.result == RideResult::Left)
                })
        });
        rider.ride_request = Some(RideRequest {
            sequence: 3,
            owner: Some(0),
        });
        wait(|| {
            guest.update(rider);
            let r = guest.report.lock().unwrap().clone();
            r.connected
                && r.peers.iter().any(|p| {
                    p.name == "Passenger"
                        && p.pose
                            .ride_reply
                            .is_some_and(|reply| reply.result == RideResult::TooFar)
                })
        });
    }
    #[test]
    fn twenty_passenger_snapshots_fit_the_bounded_frame() {
        let pose = Pose {
            position: [-20000.0, 20000.0, -20000.0],
            yaw: 100000.0,
            pitch: 4.0,
            roll: 4.0,
            speed: 200.0,
            car_model: 255,
            ped_model: 255,
            clothes: u16::MAX,
            vehicle: Some(VehiclePose {
                position: [-20000.0, 20000.0, -20000.0],
                yaw: 100000.0,
                pitch: 4.0,
                roll: 4.0,
                speed: 200.0,
                interior: 255,
            }),
            ride: Some(PassengerSeat {
                owner: u32::MAX,
                seat: 3,
            }),
            ride_reply: Some(RideReply {
                sequence: u32::MAX,
                result: RideResult::Interior,
            }),
            ..Pose::default()
        };
        let peers: Vec<_> = (0..SNAPSHOT_PEERS)
            .map(|id| Peer {
                id: id as u32,
                name: "p".repeat(24),
                pose,
            })
            .collect();
        assert!(serde_json::to_vec(&Message::Snapshot(peers)).unwrap().len() < MAX_FRAME);
    }
    #[test]
    fn twenty_players_relay_poses_reject_overflow_and_reuse_a_departed_slot() {
        let host = Session::host(address(), "Host").unwrap();
        let mut clients: Vec<_> = (1..DEFAULT_MAX_CLIENTS)
            .map(|i| Session::join(host.address, &format!("Player{i}")).unwrap())
            .collect();
        let pose = Pose {
            position: [12.0, 3.0, -4.0],
            car_model: 7,
            ped_model: 3,
            clothes: 0b101,
            driving: true,
            speed: 20.0,
            vehicle: Some(VehiclePose {
                position: [12.0, 3.0, -4.0],
                speed: 20.0,
                ..VehiclePose::default()
            }),
            ..Pose::default()
        };
        wait(|| {
            for client in &clients {
                client.update(pose);
            }
            let r = report(&host);
            r.peers.len() == DEFAULT_MAX_CLIENTS
                && r.peers.iter().skip(1).all(|p| p.pose == pose)
                && clients.iter().all(|c| {
                    c.update(pose)
                        .is_some_and(|r| r.peers.len() == DEFAULT_MAX_CLIENTS)
                })
        });
        let overflow = Session::join(host.address, "Overflow").unwrap();
        wait(|| report(&overflow).status.contains("Session full"));
        assert_eq!(report(&host).peers.len(), DEFAULT_MAX_CLIENTS);
        let parked = Pose {
            driving: false,
            position: [400.0, 3.0, -4.0],
            speed: 0.0,
            vehicle: Some(VehiclePose {
                speed: 0.0,
                ..pose.vehicle.unwrap()
            }),
            ..pose
        };
        wait(|| {
            for client in &clients {
                client.update(parked);
            }
            report(&host).peers.iter().skip(1).all(|p| p.pose == parked)
        });
        drop(clients.pop());
        wait(|| report(&host).peers.len() == DEFAULT_MAX_CLIENTS - 1);
        let replacement = Session::join(host.address, "Replacement").unwrap();
        wait(|| report(&replacement).connected && report(&host).peers.len() == DEFAULT_MAX_CLIENTS);
        wait(|| {
            let r = report(&replacement);
            let parked_owners: Vec<_> = r
                .peers
                .iter()
                .filter(|p| p.name.starts_with("Player"))
                .collect();
            parked_owners.len() == DEFAULT_MAX_CLIENTS - 2
                && parked_owners.iter().all(|p| p.pose == parked)
        });
        drop(host);
        wait(|| !report(&replacement).connected);
    }
    #[test]
    fn big_servers_send_each_older_game_only_the_nearest_others() {
        let players = SNAPSHOT_PEERS + 10;
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        server.set_max_clients(players);
        wait(|| report(&server).connected);
        // Player i stands i * 100 m east, so the nearest others are the
        // players with the closest numbers.
        let clients: Vec<_> = (0..players)
            .map(|i| Session::join_as_older_game(server.address, &format!("Player{i}")).unwrap())
            .collect();
        let pose = |i: usize| Pose {
            position: [i as f32 * 100.0, 3.0, 0.0],
            ..Pose::default()
        };
        let slow = Duration::from_secs(30);
        // `report` sends a default pose, which would move a client back to
        // x = 0 and change who is nearest; read the clients without it.
        let peek = |s: &Session| s.report.lock().unwrap().clone();
        let explain = || {
            let host = report(&server);
            let placed = host
                .peers
                .iter()
                .filter(|p| p.pose.position[0] > 0.0 || p.name == "Player0")
                .count();
            let behind: Vec<String> = clients
                .iter()
                .enumerate()
                .map(|(i, c)| (i, peek(c)))
                .filter(|(_, r)| r.peers.len() != SNAPSHOT_PEERS)
                .map(|(i, r)| {
                    format!(
                        "Player{i}: connected {}, sees {}, status {:?}",
                        r.connected,
                        r.peers.len(),
                        r.status
                    )
                })
                .collect();
            format!(
                "Server sees {} of {players} players ({placed} placed), {:?}; clients not at {SNAPSHOT_PEERS} peers: {behind:?}",
                host.peers.len(),
                host.status
            )
        };
        wait_or_explain(
            slow,
            || {
                for (i, client) in clients.iter().enumerate() {
                    client.update(pose(i));
                }
                report(&server).peers.len() == players
                    && report(&server)
                        .peers
                        .iter()
                        .all(|p| p.pose.position[0] > 0.0 || p.name == "Player0")
                    && clients
                        .iter()
                        .all(|c| peek(c).peers.len() == SNAPSHOT_PEERS)
            },
            explain,
        );
        let names = |c: &Session| -> Vec<String> {
            let mut n: Vec<_> = peek(c).peers.into_iter().map(|p| p.name).collect();
            n.sort();
            n
        };
        let mut first: Vec<_> = (0..SNAPSHOT_PEERS).map(|i| format!("Player{i}")).collect();
        first.sort();
        wait_or_explain(
            slow,
            || names(&clients[0]) == first,
            || format!("Player0 sees {:?}", names(&clients[0])),
        );
        let last = &clients[players - 1];
        let mut far: Vec<_> = (players - SNAPSHOT_PEERS..players)
            .map(|i| format!("Player{i}"))
            .collect();
        far.sort();
        wait_or_explain(
            slow,
            || names(last) == far,
            || format!("the last player sees {:?}", names(last)),
        );
        let ids: Vec<u32> = peek(last).peers.iter().map(|p| p.id).collect();
        assert!(
            ids.windows(2).all(|w| w[0] < w[1]),
            "snapshot stays in id order"
        );
    }
    #[test]
    fn bad_version_and_impersonated_snapshots_are_rejected_without_losing_host() {
        let host = Session::host(address(), "Host").unwrap();
        let mut intruder = Wire::new(TcpStream::connect(host.address).unwrap()).unwrap();
        intruder
            .queue(&Message::Hello {
                version: VERSION + 1,
                name: "Bad".into(),
                resources: None,
                nonce: None,
                traffic: false,
                kx: String::new(),
                net2: None,
            })
            .unwrap();
        intruder.flush().unwrap();
        let mut rejected = false;
        wait(|| {
            for m in intruder.read().unwrap() {
                rejected |= matches!(m, Message::Reject(_));
            }
            rejected
        });
        let client = Session::join(host.address, "Good").unwrap();
        wait(|| report(&client).connected);
        let mut intruder = Wire::new(TcpStream::connect(host.address).unwrap()).unwrap();
        intruder.queue(&Message::Snapshot(vec![])).unwrap();
        intruder.flush().unwrap();
        wait(|| intruder.read().is_err());
        assert!(report(&host).connected);
        assert!(report(&client).connected);
    }
    #[test]
    fn script_events_flow_both_ways_and_hosts_can_drop_and_cap_players() {
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        server.set_max_clients(1);
        let guest = Session::join(server.address, "Guest").unwrap();
        wait(|| report(&server).peers.len() == 1);
        guest
            .trigger(None, "chat:messageEntered", r#"["Guest","hi"]"#)
            .unwrap();
        let mut received = Vec::new();
        wait(|| {
            received.extend(server.events());
            !received.is_empty()
        });
        let id = report(&server).peers[0].id;
        assert_eq!(received[0].source, id);
        assert_eq!(received[0].payload, r#"["Guest","hi"]"#);
        server
            .trigger(Some(id), "chat:addMessage", r#"[{"args":["hi"]}]"#)
            .unwrap();
        let mut delivered = Vec::new();
        wait(|| {
            report(&guest);
            delivered.extend(guest.events());
            !delivered.is_empty()
        });
        assert_eq!(delivered[0].name, "chat:addMessage");
        assert!(guest.trigger(None, "bad name", "[]").is_err());
        assert!(guest.trigger(None, "ok", "{}").is_err());
        let overflow = Session::join(server.address, "Overflow").unwrap();
        wait(|| {
            report(&overflow)
                .status
                .contains("Session full (1 players)")
        });
        server.drop_player(id, "Kicked by admin");
        wait(|| report(&guest).status.contains("Kicked by admin"));
        wait(|| report(&server).peers.is_empty());
    }
    #[test]
    fn game_traffic_is_encrypted_on_the_wire() {
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        // A middle box that records every byte in both directions.
        let proxy = TcpListener::bind(address()).unwrap();
        let proxy_address = proxy.local_addr().unwrap();
        let seen = Arc::new(Mutex::new(Vec::<u8>::new()));
        let target = server.address;
        let record = seen.clone();
        thread::spawn(move || {
            let (game, _) = proxy.accept().unwrap();
            let host = TcpStream::connect(target).unwrap();
            for (mut from, mut to) in [
                (game.try_clone().unwrap(), host.try_clone().unwrap()),
                (host, game),
            ] {
                let record = record.clone();
                thread::spawn(move || {
                    let mut buffer = [0_u8; 4096];
                    while let Ok(n @ 1..) = from.read(&mut buffer) {
                        record.lock().unwrap().extend(&buffer[..n]);
                        if to.write_all(&buffer[..n]).is_err() {
                            break;
                        }
                    }
                });
            }
        });
        let guest = Session::join(proxy_address, "Sniffed").unwrap();
        wait(|| report(&guest).connected && report(&server).peers.len() == 1);
        guest
            .trigger(
                None,
                "chat:messageEntered",
                r#"["Sniffed","my-secret-words"]"#,
            )
            .unwrap();
        let mut received = Vec::new();
        wait(|| {
            report(&guest);
            received.extend(server.events());
            !received.is_empty()
        });
        assert!(received[0].payload.contains("my-secret-words"));
        let id = report(&server).peers[0].id;
        server
            .trigger(Some(id), "chat:addMessage", r#"["server-reply-words"]"#)
            .unwrap();
        let mut delivered = Vec::new();
        wait(|| {
            report(&server);
            report(&guest);
            delivered.extend(guest.events());
            !delivered.is_empty()
        });
        let bytes = String::from_utf8_lossy(&seen.lock().unwrap()).into_owned();
        // The handshake is readable; nothing after it is.
        assert!(bytes.contains("Welcome"));
        for secret in ["my-secret-words", "server-reply-words", "Snapshot", "Pose"] {
            assert!(
                !bytes.contains(secret),
                "{secret} crossed the wire in the clear"
            );
        }
    }
    #[test]
    fn entity_lockdown_tells_games_not_to_share_traffic() {
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        let welcome_traffic = |server: &Session| {
            let mut wire = Wire::new(TcpStream::connect(server.address).unwrap()).unwrap();
            wire.queue(&Message::Hello {
                version: VERSION,
                name: "Raw".into(),
                resources: None,
                nonce: None,
                traffic: true,
                kx: secure::Exchange::generate().public_hex(),
                net2: None,
            })
            .unwrap();
            wire.flush().unwrap();
            let mut traffic = None;
            wait(|| {
                server.update(Pose::default());
                for message in wire.read().unwrap_or_default() {
                    if let Message::Welcome { traffic: t, .. } = message {
                        traffic = Some(t);
                    }
                }
                traffic.is_some()
            });
            traffic.unwrap()
        };
        assert!(welcome_traffic(&server));
        server.set_entity_lockdown(true);
        assert!(!welcome_traffic(&server));
    }
    #[test]
    fn full_servers_queue_players_in_order_and_let_them_in() {
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        server.set_max_clients(1);
        server.set_join_queue(2);
        let first = Session::join(server.address, "First").unwrap();
        wait(|| report(&first).connected && report(&server).peers.len() == 1);
        let second = Session::join(server.address, "Second").unwrap();
        wait(|| report(&second).status.contains("in queue, position 1"));
        let third = Session::join(server.address, "Third").unwrap();
        wait(|| report(&third).status.contains("in queue, position 2"));
        // The queue is full too: the next player is turned away.
        let fourth = Session::join(server.address, "Fourth").unwrap();
        wait(|| report(&fourth).status.contains("Session full (1 players)"));
        assert!(!report(&second).connected);

        drop(first);
        wait(|| report(&second).connected);
        wait(|| report(&third).status.contains("in queue, position 1"));
        assert_eq!(report(&server).peers.len(), 1);
        assert_eq!(report(&server).peers[0].name, "Second");
        drop(second);
        wait(|| report(&third).connected);
    }
    #[test]
    fn dedicated_server_has_twenty_real_slots_and_no_phantom_host() {
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        wait(|| report(&server).connected);
        assert!(report(&server).peers.is_empty());
        let mut clients: Vec<_> = (0..DEFAULT_MAX_CLIENTS)
            .map(|i| Session::join(server.address, &format!("Client{i}")).unwrap())
            .collect();
        wait(|| {
            report(&server).peers.len() == DEFAULT_MAX_CLIENTS
                && clients
                    .iter()
                    .all(|c| report(c).peers.len() == DEFAULT_MAX_CLIENTS)
        });
        assert!(report(&server)
            .peers
            .iter()
            .all(|p| p.id != 0 && p.name != "Server"));
        let overflow = Session::join(server.address, "Overflow").unwrap();
        wait(|| report(&overflow).status.contains("Session full"));
        drop(clients.pop());
        wait(|| report(&server).peers.len() == DEFAULT_MAX_CLIENTS - 1);
        let replacement = Session::join(server.address, "Replacement").unwrap();
        wait(|| {
            report(&replacement).connected && report(&server).peers.len() == DEFAULT_MAX_CLIENTS
        });
        drop(server);
        wait(|| !report(&replacement).connected);
    }
    #[test]
    fn routing_buckets_split_snapshots_traffic_and_reset_on_leave() {
        let server =
            Session::dedicated_resources(address(), "Server", resources::Share::default()).unwrap();
        let a = Session::join(server.address, "A").unwrap();
        let b = Session::join(server.address, "B").unwrap();
        let c = Session::join(server.address, "C").unwrap();
        let pose = Pose::default();
        let seen = |s: &Session| {
            let mut names: Vec<String> = s
                .update(pose)
                .map(|r| r.peers.into_iter().map(|p| p.name).collect())
                .unwrap_or_default();
            names.sort();
            names
        };
        wait(|| {
            server.update(pose);
            [&a, &b, &c].iter().all(|s| seen(s) == ["A", "B", "C"])
        });
        let id = |s: &Session| s.report.lock().unwrap().local_id;
        let (a_id, b_id, c_id) = (id(&a), id(&b), id(&c));
        assert_eq!(server.routing_bucket(a_id), 0);
        server.set_routing_bucket(a_id, 7);
        server.set_routing_bucket(b_id, 7);
        assert_eq!(server.routing_bucket(b_id), 7);
        wait(|| {
            server.update(pose);
            seen(&a) == ["A", "B"] && seen(&b) == ["A", "B"] && seen(&c) == ["C"]
        });
        // The server itself still sees everyone.
        assert_eq!(report(&server).peers.len(), 3);

        // Traffic stays in its bucket; a bucket without population shares none.
        a.set_traffic(vec![TrafficPose::new(1, 3, [0.0; 3], 0.0, 0.0)]);
        wait(|| {
            server.update(pose);
            seen(&a);
            seen(&c);
            b.update(pose);
            b.traffic().iter().any(|(owner, _)| *owner == a_id)
        });
        let deadline = Instant::now() + Duration::from_millis(400);
        while Instant::now() < deadline {
            c.update(pose);
            assert!(c.traffic().is_empty(), "traffic leaked across buckets");
            thread::sleep(Duration::from_millis(20));
        }
        assert!(server.bucket_population(7));
        server.set_bucket_population(7, false);
        assert!(!server.bucket_population(7));
        wait(|| {
            server.update(pose);
            a.update(pose);
            b.update(pose);
            b.traffic().is_empty()
        });

        // Back to the default bucket: everyone is visible again.
        server.set_routing_bucket(a_id, 0);
        server.set_routing_bucket(b_id, 0);
        wait(|| {
            server.update(pose);
            [&a, &b, &c].iter().all(|s| seen(s) == ["A", "B", "C"])
        });
        // A departed player's bucket is forgotten.
        server.set_routing_bucket(c_id, 3);
        drop(c);
        wait(|| {
            server.update(pose);
            seen(&a);
            seen(&b);
            report(&server).peers.len() == 2 && server.routing_bucket(c_id) == 0
        });
    }
}
