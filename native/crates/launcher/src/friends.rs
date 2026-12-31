//! Friends and online status through a SARE directory (`sa_net::directory`).
//! The launcher sends a signed heartbeat about once a minute while it is
//! open, and shows the friends who are online and have added the player
//! back. Without a directory the page still shows the friend code and the
//! list, so codes can be swapped before a directory exists.
use sa_client::LauncherConfig;
use sa_net::directory::{self, AddedBy, Heartbeat, Playing, Reply};
use std::{
    sync::mpsc,
    time::{Duration, Instant},
};

/// The official directory (Render, docs/sare-directory.md). `SARE_DIRECTORY` or the setting
/// override it.
pub const DEFAULT_DIRECTORY: &str = sa_net::directory::OFFICIAL_URL;

pub struct Friends {
    key: Option<ed25519_dalek::SigningKey>,
    /// This SARE ID's owner tag in the published world catalog.
    pub owner: Option<String>,
    /// This player's friend code, or why there is none.
    pub code: Result<String, String>,
    /// The last answer: friends online now, keyed by code.
    pub online: Vec<directory::Friend>,
    /// Players who added this one, from the last answer.
    pub added_by: Vec<AddedBy>,
    /// Who the player was just told about, until they close the notice.
    pub notices: Vec<AddedBy>,
    pub error: Option<String>,
    pub last: Option<Instant>,
    worker: Option<mpsc::Receiver<Result<Reply, String>>>,
    /// What the game the launcher started is in, shown to friends.
    pub playing: Option<Playing>,
}
impl Friends {
    pub fn new(secret: Result<String, String>) -> Self {
        let key = secret.as_deref().ok().map(directory::sare_id);
        Self {
            code: match &key {
                Some(key) => Ok(directory::friend_code(&key.verifying_key())),
                None => Err(secret.err().unwrap_or_default()),
            },
            owner: key
                .as_ref()
                .map(|k| sa_net::worlds::owner_of(&k.verifying_key())),
            key,
            online: Vec::new(),
            added_by: Vec::new(),
            notices: Vec::new(),
            error: None,
            last: None,
            worker: None,
            playing: None,
        }
    }
    pub fn busy(&self) -> bool {
        self.worker.is_some()
    }
    /// Collect a finished heartbeat. True when the directory answered.
    pub fn poll(&mut self) -> bool {
        let Some(worker) = &self.worker else {
            return false;
        };
        let outcome = match worker.try_recv() {
            Ok(outcome) => outcome,
            Err(mpsc::TryRecvError::Empty) => return false,
            Err(mpsc::TryRecvError::Disconnected) => Err("Heartbeat task stopped.".into()),
        };
        self.worker = None;
        match outcome {
            Ok(reply) => {
                self.online = reply.online;
                self.added_by = reply.added_by;
                self.error = None;
                true
            }
            Err(error) => {
                self.online.clear();
                self.error = Some(error);
                false
            }
        }
    }
    /// Add a notice for everyone in the last answer the player was not told
    /// about before. True when there is one; then `config` needs saving.
    pub fn notice_adders(&mut self, config: &mut LauncherConfig) -> bool {
        // On the first answer ever, friends who already added each other
        // are old news.
        let first = config.known_adders.is_none();
        let known = config.known_adders.get_or_insert_default();
        let mut changed = first;
        for adder in &self.added_by {
            if known.contains(&adder.code) {
                continue;
            }
            changed = true;
            known.push(adder.code.clone());
            let friend = config.friends.iter().any(|f| f.code == adder.code);
            if !(first && friend || config.ignored_adders.contains(&adder.code)) {
                self.notices.push(adder.clone());
            }
        }
        keep_newest(known);
        changed
    }
    /// Players who added this one and wait for an answer.
    pub fn requests(&self, config: &LauncherConfig) -> Vec<AddedBy> {
        self.added_by
            .iter()
            .filter(|a| {
                !config.friends.iter().any(|f| f.code == a.code)
                    && !config.ignored_adders.contains(&a.code)
            })
            .cloned()
            .collect()
    }
    pub fn has_added_me(&self, code: &str) -> bool {
        self.added_by.iter().any(|a| a.code == code)
    }
    /// Do not show this player as a request again.
    pub fn ignore(&mut self, code: &str, config: &mut LauncherConfig) {
        self.notices.retain(|n| n.code != code);
        if !config.ignored_adders.iter().any(|c| c == code) {
            config.ignored_adders.push(code.to_owned());
            keep_newest(&mut config.ignored_adders);
        }
    }
    /// Send a heartbeat when one is due (or `now`), in the background.
    pub fn tick(&mut self, url: &str, name: &str, friends: Vec<String>, now: bool) {
        let due = self
            .last
            .is_none_or(|at| at.elapsed() >= directory::HEARTBEAT_EVERY);
        if url.is_empty() || self.worker.is_some() || !(due || now) {
            return;
        }
        let Some(key) = &self.key else { return };
        self.last = Some(Instant::now());
        let heartbeat = Heartbeat {
            key: sa_net::identity::hex(key.verifying_key().as_bytes()),
            name: name.to_owned(),
            time: std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map(|d| d.as_secs())
                .unwrap_or(0),
            playing: self.playing.clone(),
            friends,
        };
        let signed = directory::sign(key, &heartbeat);
        let url = format!("{}/v1/heartbeat", url.trim_end_matches('/'));
        let (tx, rx) = mpsc::channel();
        self.worker = Some(rx);
        std::thread::spawn(move || {
            let _ = tx.send(send(&url, &signed));
        });
    }
}

/// Keep the code lists small: `launcher.json` may be 64 KiB at most.
fn keep_newest(codes: &mut Vec<String>) {
    codes.drain(..codes.len().saturating_sub(500));
}

fn send(url: &str, signed: &directory::Signed) -> Result<Reply, String> {
    let agent: ureq::Agent = ureq::Agent::config_builder()
        // A local test directory runs on http://127.0.0.1. The timeout is
        // long because a free host (Render) can take ~30 s to wake up.
        .https_only(!url.starts_with("http://127.0.0.1") && !url.starts_with("http://localhost"))
        .timeout_global(Some(Duration::from_secs(45)))
        .http_status_as_error(false)
        .build()
        .into();
    let mut response = agent
        .post(url)
        .header("Content-Type", "application/json")
        .send(serde_json::to_vec(signed).map_err(|e| e.to_string())?)
        .map_err(|e| format!("The SARE directory could not be reached: {e}"))?;
    let status = response.status();
    let body = response
        .body_mut()
        .with_config()
        .limit(256 * 1024)
        .read_to_vec()
        .map_err(|e| e.to_string())?;
    if !status.is_success() {
        let reason = serde_json::from_slice::<serde_json::Value>(&body)
            .ok()
            .and_then(|v| v.get("error")?.as_str().map(str::to_owned))
            .unwrap_or_else(|| format!("HTTP {status}"));
        return Err(format!("The SARE directory said: {reason}"));
    }
    serde_json::from_slice(&body).map_err(|_| "The SARE directory sent an invalid answer.".into())
}

/// The directory URL in use: the setting, `SARE_DIRECTORY`, or the default.
pub fn directory_url(setting: &str) -> String {
    let setting = setting.trim();
    if !setting.is_empty() {
        return setting.to_owned();
    }
    std::env::var("SARE_DIRECTORY")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| DEFAULT_DIRECTORY.into())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn two_launchers_see_each_other_once_both_added_the_other() {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        std::thread::spawn(move || directory::serve(listener));
        let mut alice = Friends::new(Ok("alice-secret".into()));
        let mut bob = Friends::new(Ok("bob-secret".into()));
        let (a, b) = (alice.code.clone().unwrap(), bob.code.clone().unwrap());
        bob.playing = Some(Playing {
            world: "Harbor RP".into(),
            server: Some("127.0.0.1:7777".into()),
        });
        let wait = |f: &mut Friends| {
            let start = Instant::now();
            while f.busy() {
                f.poll();
                assert!(start.elapsed() < Duration::from_secs(10));
                std::thread::sleep(Duration::from_millis(10));
            }
        };
        bob.tick(&url, "Bob", vec![a.clone()], true);
        wait(&mut bob);
        assert!(bob.error.is_none(), "{:?}", bob.error);
        assert!(bob.added_by.is_empty());
        alice.tick(&url, "Alice", vec![b.clone()], true);
        wait(&mut alice);
        assert_eq!(alice.online.len(), 1);
        assert_eq!(alice.online[0].name, "Bob");
        assert!(alice.has_added_me(&b));
        assert_eq!(
            alice.online[0].playing.as_ref().unwrap().server.as_deref(),
            Some("127.0.0.1:7777")
        );
        // Not due again yet, so nothing is sent.
        alice.tick(&url, "Alice", vec![b], false);
        assert!(!alice.busy());
    }

    #[test]
    fn being_added_is_told_once_and_can_be_ignored() {
        let adder = |code: &str| AddedBy {
            code: code.into(),
            name: code.to_lowercase(),
        };
        let mut config = LauncherConfig::default();
        config.friends.push(sa_client::FriendEntry {
            code: "OLD".into(),
            name: String::new(),
        });
        let mut me = Friends::new(Ok("me".into()));
        // The first answer: an old friend is no news, a stranger is.
        me.added_by = vec![adder("OLD"), adder("NEW")];
        assert!(me.notice_adders(&mut config));
        assert_eq!(me.notices, [adder("NEW")]);
        assert_eq!(me.requests(&config), [adder("NEW")]);
        // The same answer a minute later, or after a restart of SARE or of
        // the directory, says nothing new.
        assert!(!me.notice_adders(&mut config));
        me.notices.clear();
        me.added_by.clear();
        assert!(!me.notice_adders(&mut config));
        me.added_by = vec![adder("OLD"), adder("NEW")];
        assert!(!me.notice_adders(&mut config));
        assert!(me.notices.is_empty());
        me.ignore("NEW", &mut config);
        assert!(me.requests(&config).is_empty());
        // A friend who adds the player back later is news, not a request.
        config.friends.push(sa_client::FriendEntry {
            code: "BACK".into(),
            name: String::new(),
        });
        me.added_by.push(adder("BACK"));
        assert!(me.notice_adders(&mut config));
        assert_eq!(me.notices, [adder("BACK")]);
        assert!(me.requests(&config).is_empty());
    }

    #[test]
    fn unreachable_directories_report_an_error() {
        let closed = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", closed.local_addr().unwrap());
        drop(closed);
        let mut me = Friends::new(Ok("me".into()));
        me.tick(&url, "Me", vec![], true);
        let start = Instant::now();
        while me.busy() {
            me.poll();
            assert!(start.elapsed() < Duration::from_secs(15));
            std::thread::sleep(Duration::from_millis(10));
        }
        assert!(me.error.is_some());
    }
}
