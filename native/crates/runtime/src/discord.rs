//! Discord "Playing" status (Rich Presence) through the Discord app's
//! local IPC socket: which server the player is on and how many play there.
//! Nothing is sent anywhere but the Discord app on this PC, and nothing
//! happens when Discord is not running. Settings > Interface turns it off.
use std::io::Write;
use std::net::SocketAddr;
use std::sync::mpsc::{self, Receiver, RecvTimeoutError, Sender};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

/// The SARE application in the Discord Developer Portal.
const APPLICATION_ID: &str = "1583467383186530388";
const RETRY: Duration = Duration::from_secs(20);

/// What the player is doing, as the game sees it.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Doing {
    pub enabled: bool,
    /// A server this player joined (not hosting).
    pub server: Option<SocketAddr>,
    pub hosting: bool,
    pub players: usize,
    /// The world (content pack) name when known.
    pub world: Option<String>,
}

pub struct Presence {
    send: Option<Sender<Doing>>,
    last: Option<Doing>,
}
impl Presence {
    pub fn new() -> Self {
        let (send, receive) = mpsc::channel();
        let started = std::thread::Builder::new()
            .name("discord-presence".into())
            .spawn(move || worker(receive))
            .is_ok();
        Self {
            send: started.then_some(send),
            last: None,
        }
    }
    /// Call often; only changes reach the worker.
    pub fn update(&mut self, doing: Doing) {
        if self.last.as_ref() == Some(&doing) {
            return;
        }
        if let Some(send) = &self.send {
            let _ = send.send(doing.clone());
        }
        self.last = Some(doing);
    }
}

/// The status text: (details, state).
pub fn text(doing: &Doing, server_name: Option<&str>) -> (String, String) {
    let players = match doing.players {
        0 => String::new(),
        1 => "1 player online".into(),
        n => format!("{n} players online"),
    };
    if doing.server.is_some() {
        let name = server_name.unwrap_or("a SARE server");
        return (format!("Playing on {name}"), players);
    }
    if doing.hosting {
        return ("Hosting a game".into(), players);
    }
    match &doing.world {
        Some(world) => (format!("Exploring {world}"), String::new()),
        None => ("In SARE".into(), String::new()),
    }
}

fn worker(receive: Receiver<Doing>) {
    let started = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_secs());
    let mut doing = Doing::default();
    let mut connection: Option<Box<dyn Write + Send>> = None;
    let mut last_try: Option<Instant> = None;
    let mut sent: Option<(String, String)> = None;
    let mut nonce = 0u64;
    // Server names already asked for: address -> name.
    let mut names: std::collections::HashMap<SocketAddr, Option<String>> = Default::default();
    loop {
        match receive.recv_timeout(Duration::from_secs(5)) {
            Ok(next) => doing = next,
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => return,
        }
        if !doing.enabled {
            if connection.is_some() {
                // Closing the socket clears the status.
                connection = None;
                sent = None;
            }
            continue;
        }
        if connection.is_none() && last_try.is_none_or(|at| at.elapsed() >= RETRY) {
            last_try = Some(Instant::now());
            connection = connect();
            sent = None;
        }
        let Some(stream) = &mut connection else {
            continue;
        };
        let name = doing.server.and_then(|address| {
            names
                .entry(address)
                .or_insert_with(|| sa_net::query(address).ok().map(|info| info.name))
                .clone()
        });
        let text = text(&doing, name.as_deref());
        if sent.as_ref() == Some(&text) {
            continue;
        }
        let mut activity = serde_json::json!({
            "details": text.0,
            "timestamps": { "start": started },
        });
        if !text.1.is_empty() {
            activity["state"] = text.1.clone().into();
        }
        let message = serde_json::json!({
            "cmd": "SET_ACTIVITY",
            "args": { "pid": std::process::id(), "activity": activity },
            "nonce": format!("sare-{started}-{}", { nonce += 1; nonce }),
        });
        if frame(stream, 1, &message).is_ok() {
            sent = Some(text);
        } else {
            connection = None;
        }
    }
}

/// One IPC frame: opcode, length, JSON (little endian).
fn frame(stream: &mut dyn Write, op: u32, body: &serde_json::Value) -> std::io::Result<()> {
    let data = serde_json::to_vec(body)?;
    let mut bytes = Vec::with_capacity(data.len() + 8);
    bytes.extend(op.to_le_bytes());
    bytes.extend((data.len() as u32).to_le_bytes());
    bytes.extend(data);
    stream.write_all(&bytes)?;
    stream.flush()
}

fn connect() -> Option<Box<dyn Write + Send>> {
    let mut stream = open()?;
    let hello = serde_json::json!({ "v": 1, "client_id": APPLICATION_ID });
    frame(stream.as_mut(), 0, &hello).ok()?;
    Some(stream)
}

#[cfg(windows)]
fn open() -> Option<Box<dyn Write + Send>> {
    (0..10).find_map(|i| {
        std::fs::OpenOptions::new()
            .read(true)
            .write(true)
            .open(format!(r"\\?\pipe\discord-ipc-{i}"))
            .ok()
            .map(|file| Box::new(file) as Box<dyn Write + Send>)
    })
}

#[cfg(unix)]
fn open() -> Option<Box<dyn Write + Send>> {
    let mut roots: Vec<std::path::PathBuf> = ["XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"]
        .iter()
        .filter_map(std::env::var_os)
        .map(Into::into)
        .collect();
    roots.push("/tmp".into());
    // Flatpak and Snap Discord keep the socket in a subfolder.
    let subfolders = ["", "app/com.discordapp.Discord", "snap.discord"];
    for root in &roots {
        for sub in subfolders {
            for i in 0..10 {
                let path = root.join(sub).join(format!("discord-ipc-{i}"));
                if let Ok(stream) = std::os::unix::net::UnixStream::connect(&path) {
                    return Some(Box::new(stream));
                }
            }
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn status_names_the_server_or_what_the_player_does() {
        let server = Doing {
            enabled: true,
            server: Some("127.0.0.1:7777".parse().unwrap()),
            players: 12,
            ..Doing::default()
        };
        assert_eq!(
            text(&server, Some("Oslo RP")),
            ("Playing on Oslo RP".into(), "12 players online".into())
        );
        assert_eq!(text(&server, None).0, "Playing on a SARE server");
        let host = Doing {
            hosting: true,
            players: 1,
            ..Doing::default()
        };
        assert_eq!(
            text(&host, None),
            ("Hosting a game".into(), "1 player online".into())
        );
        let alone = Doing {
            world: Some("RP Town".into()),
            ..Doing::default()
        };
        assert_eq!(text(&alone, None).0, "Exploring RP Town");
    }

    #[test]
    fn frames_carry_opcode_and_length() {
        let mut out = Vec::new();
        frame(&mut out, 1, &serde_json::json!({ "a": 1 })).unwrap();
        assert_eq!(&out[..4], &1u32.to_le_bytes());
        assert_eq!(&out[4..8], &7u32.to_le_bytes());
        assert_eq!(&out[8..], br#"{"a":1}"#);
    }
}
