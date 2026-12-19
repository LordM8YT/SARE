//! Live SARE numbers for the community.
//!
//! Servers announce themselves to the directory about once a minute
//! (`POST /v1/servers/announce`, sent by sa-server unless `sv_master1 ""`).
//! The directory then asks the server itself for its name and players on
//! the address the announcement came from (`crate::query`), so only real
//! SARE servers are counted and the numbers come from the server. Players
//! are counted from the heartbeats SARE Client already sends
//! (`directory.rs`). Server addresses and player names never leave this
//! module: only totals and the names of servers that answered.
//!
//! With a Discord webhook set (`SARE_DISCORD_STATS_WEBHOOK`), the official
//! directory keeps one message in that channel up to date with these numbers
//! and a 24-hour history (docs/sare-directory.md#discord-stats).
use serde::Serialize;
use std::{
    collections::{HashMap, VecDeque},
    net::{IpAddr, SocketAddr},
    time::{Duration, Instant},
};

/// One count of everyone online, taken by the directory.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Serialize)]
pub struct Snapshot {
    /// SARE Clients that sent a heartbeat lately.
    pub online: usize,
    /// Of those, players in a world (alone, hosting or on a server).
    pub playing: usize,
    /// Of those, players on a server they joined by address.
    pub on_servers: usize,
    /// Different server addresses those players are on.
    pub servers: usize,
    /// Servers that announced themselves lately.
    pub servers_online: usize,
    /// Of those, servers the directory could reach (players can join them
    /// from the internet).
    pub servers_reachable: usize,
    /// Players on the reachable servers, as the servers report it.
    pub server_players: usize,
}

/// A server that announced itself.
struct Listed {
    /// What it answered; `None` when it could not be reached.
    info: Option<crate::ServerInfo>,
    seen: Instant,
}
/// One line of the top servers list.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct ServerLine {
    pub name: String,
    pub players: usize,
    pub capacity: usize,
    /// The world it plays, if it says.
    pub world: Option<String>,
}

/// Servers send an announcement about this often.
pub const ANNOUNCE_EVERY: Duration = Duration::from_secs(60);
/// A server counts this long after its last announcement.
const LISTED_FOR: Duration = Duration::from_secs(150);
/// Announcements closer together than this reuse the last check.
const RECHECK_AFTER: Duration = Duration::from_secs(45);
const MAX_PER_IP: usize = 8;
const MAX_SERVERS: usize = 5000;

/// The servers that announced themselves, in memory.
#[derive(Default)]
pub struct ServerBook {
    servers: HashMap<SocketAddr, Listed>,
}
impl ServerBook {
    fn sweep(&mut self) {
        self.servers.retain(|_, s| s.seen.elapsed() < LISTED_FOR);
    }
    /// What the last check of `address` found, when it was recent enough to
    /// reuse: `Some(reachable)`.
    pub fn recent(&self, address: SocketAddr) -> Option<bool> {
        let listed = self.servers.get(&address)?;
        if listed.seen.elapsed() >= RECHECK_AFTER {
            return None;
        }
        Some(listed.info.is_some())
    }
    /// Whether a new server at `address` may be added.
    pub fn admit(&mut self, address: SocketAddr) -> Result<(), &'static str> {
        self.sweep();
        if self.servers.contains_key(&address) {
            return Ok(());
        }
        let ip: IpAddr = address.ip();
        if self.servers.keys().filter(|a| a.ip() == ip).count() >= MAX_PER_IP {
            return Err("Too many servers on this address");
        }
        if self.servers.len() >= MAX_SERVERS {
            return Err("The directory is full; try again later");
        }
        // Reserve the slot while the network query runs outside the lock.
        // Otherwise concurrent announcements can all pass the limits before
        // any of them calls record(), bypassing both caps.
        self.servers.insert(
            address,
            Listed {
                info: None,
                seen: Instant::now(),
            },
        );
        Ok(())
    }
    /// Record a check of `address`: what the server answered, if anything.
    pub fn record(&mut self, address: SocketAddr, info: Option<crate::ServerInfo>) {
        self.servers.insert(
            address,
            Listed {
                info,
                seen: Instant::now(),
            },
        );
    }
    fn live(&self) -> impl Iterator<Item = &Listed> {
        self.servers
            .values()
            .filter(|s| s.seen.elapsed() < LISTED_FOR)
    }
    /// Add the server totals to `snapshot`.
    pub fn count(&self, snapshot: &mut Snapshot) {
        for listed in self.live() {
            snapshot.servers_online += 1;
            if let Some(info) = &listed.info {
                snapshot.servers_reachable += 1;
                snapshot.server_players += info.players;
            }
        }
    }
    /// The reachable servers with the most players, at most `n`.
    pub fn top(&self, n: usize) -> Vec<ServerLine> {
        let mut lines: Vec<ServerLine> = self
            .live()
            .filter_map(|s| s.info.as_ref())
            .map(|info| ServerLine {
                name: info.name.clone(),
                players: info.players,
                capacity: info.capacity,
                world: info.content_pack.clone(),
            })
            .collect();
        lines.sort_by(|a, b| b.players.cmp(&a.players).then_with(|| a.name.cmp(&b.name)));
        lines.truncate(n);
        lines
    }
}

/// `text` safe to show in a Discord message: one line, no formatting or
/// links, at most `max` characters.
fn discord_text(text: &str, max: usize) -> String {
    let mut out = String::new();
    for c in text.chars().filter(|c| !c.is_control()).take(max) {
        if "\\*_~`|>#[]()<@:-".contains(c) {
            out.push('\\');
        }
        out.push(c);
    }
    if out.trim().is_empty() {
        "SARE Server".into()
    } else {
        out
    }
}

/// How often a sample is kept, and for how long.
pub const SAMPLE_EVERY: u64 = 5 * 60;
const KEEP_FOR: u64 = 24 * 60 * 60;

/// Samples of the last 24 hours, in memory (a restart starts over).
#[derive(Default)]
pub struct History {
    samples: VecDeque<(u64, Snapshot)>,
}
impl History {
    /// Record `snapshot` taken at Unix second `now` and drop old samples.
    pub fn record(&mut self, now: u64, snapshot: Snapshot) {
        self.samples.push_back((now, snapshot));
        while self
            .samples
            .front()
            .is_some_and(|(at, _)| now.saturating_sub(*at) > KEEP_FOR)
        {
            self.samples.pop_front();
        }
    }
    /// The most players online at once, and the most servers online, over
    /// the kept samples.
    pub fn peak(&self) -> (usize, usize) {
        self.samples.iter().fold((0, 0), |(p, s), (_, snap)| {
            (p.max(snap.online), s.max(snap.servers_online))
        })
    }
    /// `value` of the samples per hour for the last `hours` hours, oldest
    /// first: the most seen in each hour, `None` for hours with no sample.
    pub fn hourly(
        &self,
        now: u64,
        hours: usize,
        value: impl Fn(&Snapshot) -> usize,
    ) -> Vec<Option<usize>> {
        let mut out = vec![None; hours];
        for (at, snap) in &self.samples {
            let ago = (now.saturating_sub(*at) / 3600) as usize;
            if ago < hours {
                let slot = &mut out[hours - 1 - ago];
                *slot = Some(slot.unwrap_or(0).max(value(snap)));
            }
        }
        out
    }
    /// How long the samples go back, in seconds.
    pub fn span(&self, now: u64) -> u64 {
        self.samples
            .front()
            .map_or(0, |(at, _)| now.saturating_sub(*at))
    }
}

/// A one-line bar chart of `values`, scaled to the largest one.
pub fn sparkline(values: &[Option<usize>]) -> String {
    const BARS: [char; 8] = ['▁', '▂', '▃', '▄', '▅', '▆', '▇', '█'];
    let max = values.iter().flatten().copied().max().unwrap_or(0);
    values
        .iter()
        .map(|v| match v {
            None => '·',
            Some(_) if max == 0 => BARS[0],
            Some(v) => BARS[(v * (BARS.len() - 1)).div_ceil(max).min(BARS.len() - 1)],
        })
        .collect()
}

/// The Discord message: one embed with the numbers and the top servers.
/// `now` is Unix seconds.
pub fn discord_message(
    snap: &Snapshot,
    top: &[ServerLine],
    history: &History,
    now: u64,
) -> serde_json::Value {
    let (peak_players, peak_servers) = history.peak();
    let span_hours = history.span(now).div_ceil(3600).clamp(1, 24);
    let field = |name: &str, value: String, inline: bool| serde_json::json!({ "name": name, "value": value, "inline": inline });
    let servers = if snap.servers_online == snap.servers_reachable {
        snap.servers_online.to_string()
    } else {
        format!(
            "{} ({} open to the internet)",
            snap.servers_online, snap.servers_reachable
        )
    };
    let top_text = if top.is_empty() {
        "No public servers right now.".to_string()
    } else {
        top.iter()
            .map(|s| {
                let world = s
                    .world
                    .as_deref()
                    .map(|w| format!(" · {}", discord_text(w, 32)))
                    .unwrap_or_default();
                format!(
                    "**{}** · {}/{}{world}",
                    discord_text(&s.name, 32),
                    s.players,
                    s.capacity
                )
            })
            .collect::<Vec<_>>()
            .join("\n")
    };
    let servers_day = history.hourly(now, 24, |s| s.servers_online);
    let players_day = history.hourly(now, 24, |s| s.online);
    serde_json::json!({
        // Never ping anyone, whatever a server name says.
        "allowed_mentions": { "parse": [] },
        "embeds": [{
            "title": "📊 SARE right now",
            "color": 0x2f9e6e,
            "fields": [
                field("🖥️ Servers online", servers, true),
                field("👥 Players on servers", snap.server_players.to_string(), true),
                field("🟢 Players in SARE", snap.online.to_string(), true),
                field(
                    &format!("🏆 Peak ({span_hours} h)"),
                    format!("{peak_servers} servers, {peak_players} players"),
                    false,
                ),
                field("🔥 Top servers", top_text, false),
                field(
                    "📈 Last 24 hours",
                    format!(
                        "Servers `{}`\nPlayers `{}`",
                        sparkline(&servers_day),
                        sparkline(&players_day)
                    ),
                    false,
                ),
            ],
            "footer": {
                "text": "Servers announce themselves to the SARE directory (sv_master1 \"\" hides one). Updates every 5 minutes."
            },
            "timestamp": rfc3339(now),
        }],
    })
}

/// `now` (Unix seconds) as `YYYY-MM-DDTHH:MM:SSZ`.
fn rfc3339(now: u64) -> String {
    let (days, rest) = (now / 86_400, now % 86_400);
    // Civil date from days since 1970-01-01 (Howard Hinnant's algorithm).
    let z = days as i64 + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}Z",
        rest / 3600,
        rest % 3600 / 60,
        rest % 60
    )
}

/// Keeps one message in a Discord channel up to date through a webhook.
#[cfg(feature = "directory")]
pub struct DiscordWebhook {
    url: String,
    message: Option<String>,
    agent: ureq::Agent,
}
#[cfg(feature = "directory")]
impl DiscordWebhook {
    /// `url` is the webhook (`https://discord.com/api/webhooks/<id>/<token>`).
    /// `message` is the id of a message this webhook posted before, to keep
    /// editing it after a restart; without one, the first update posts a new
    /// message and logs its id.
    pub fn new(url: &str, message: Option<String>) -> Result<Self, String> {
        let url = url.trim().trim_end_matches('/');
        let ok = [
            "https://discord.com/api/webhooks/",
            "https://discordapp.com/api/webhooks/",
        ]
        .iter()
        .any(|p| url.starts_with(p));
        if !ok || url.contains('?') {
            return Err("SARE_DISCORD_STATS_WEBHOOK must be a Discord webhook URL".into());
        }
        let agent = ureq::Agent::config_builder()
            .http_status_as_error(false)
            .timeout_global(Some(std::time::Duration::from_secs(20)))
            .build()
            .into();
        Ok(Self {
            url: url.into(),
            message: message.filter(|m| !m.is_empty() && m.bytes().all(|b| b.is_ascii_digit())),
            agent,
        })
    }
    /// Edit the message, or post it when there is none yet or it was deleted.
    pub fn update(&mut self, body: &serde_json::Value) -> Result<(), String> {
        let text = body.to_string();
        if let Some(id) = &self.message {
            let url = format!("{}/messages/{id}", self.url);
            let (status, _) = self.send("PATCH", &url, &text)?;
            match status {
                200..=299 => return Ok(()),
                // Deleted in Discord: post a new one below.
                404 => self.message = None,
                _ => return Err(format!("Discord refused the update ({status})")),
            }
        }
        let url = format!("{}?wait=true", self.url);
        let (status, reply) = self.send("POST", &url, &text)?;
        if !(200..=299).contains(&status) {
            return Err(format!("Discord refused the message ({status})"));
        }
        let id = reply
            .get("id")
            .and_then(|i| i.as_str())
            .ok_or("Discord did not return a message id")?;
        println!(
            "Discord stats: posted message {id}; set SARE_DISCORD_STATS_MESSAGE={id} \
             to keep editing it after a restart"
        );
        self.message = Some(id.into());
        Ok(())
    }
    fn send(
        &self,
        method: &str,
        url: &str,
        body: &str,
    ) -> Result<(u16, serde_json::Value), String> {
        let request = ureq::http::Request::builder()
            .method(method)
            .uri(url)
            .header("Content-Type", "application/json")
            .header("User-Agent", "sare-directory")
            .body(body.to_owned())
            .map_err(|e| e.to_string())?;
        // Errors never include the URL: it holds the webhook's secret token.
        let mut response = self
            .agent
            .run(request)
            .map_err(|_| "Discord is unreachable".to_string())?;
        let status = response.status().as_u16();
        let text = response
            .body_mut()
            .with_config()
            .limit(64 * 1024)
            .read_to_string()
            .unwrap_or_default();
        Ok((status, serde_json::from_str(&text).unwrap_or_default()))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn snap(online: usize, servers: usize) -> Snapshot {
        Snapshot {
            online,
            playing: online,
            on_servers: online,
            servers,
            servers_online: servers,
            servers_reachable: servers,
            server_players: online,
        }
    }

    #[test]
    fn history_keeps_a_day_and_finds_the_peak() {
        let mut history = History::default();
        let start = 1_000_000;
        history.record(start, snap(9, 4));
        history.record(start + 3600, snap(3, 1));
        assert_eq!(history.peak(), (9, 4));
        // A day later the first sample is gone.
        history.record(start + KEEP_FOR + 60, snap(5, 2));
        assert_eq!(history.peak(), (5, 2));
        assert_eq!(history.span(start + KEEP_FOR + 60), KEEP_FOR + 60 - 3600);
    }

    #[test]
    fn hourly_takes_the_most_seen_each_hour() {
        let mut history = History::default();
        let now = 10 * 3600;
        history.record(now - 2 * 3600 - 10, snap(2, 0));
        history.record(now - 2 * 3600 + 10, snap(7, 0));
        history.record(now - 2 * 3600 + 20, snap(5, 0));
        history.record(now, snap(4, 0));
        assert_eq!(
            history.hourly(now, 4, |s| s.online),
            vec![None, Some(2), Some(7), Some(4)]
        );
    }

    #[test]
    fn sparkline_scales_to_the_largest_value() {
        assert_eq!(sparkline(&[None, Some(0), Some(4), Some(8)]), "·▁▅█");
        assert_eq!(sparkline(&[Some(0), Some(0)]), "▁▁");
    }

    #[test]
    fn the_message_never_pings_and_dates_correctly() {
        let mut history = History::default();
        // 2026-12-18 20:07:01 UTC.
        let now = 1_797_624_421;
        assert_eq!(rfc3339(now), "2026-12-18T20:07:01Z");
        assert_eq!(rfc3339(0), "1970-01-01T00:00:00Z");
        history.record(now, snap(12, 3));
        let top = [ServerLine {
            name: "@everyone *Fjord* [RP](x)".into(),
            players: 5,
            capacity: 32,
            world: Some("Fjordvik".into()),
        }];
        let message = discord_message(&snap(12, 3), &top, &history, now);
        assert_eq!(message["allowed_mentions"]["parse"], serde_json::json!([]));
        let fields = message["embeds"][0]["fields"].as_array().unwrap();
        assert_eq!(fields[0]["value"], "3");
        assert_eq!(fields[1]["value"], "12");
        assert_eq!(fields[3]["value"], "3 servers, 12 players");
        assert_eq!(
            fields[4]["value"],
            "**\\@everyone \\*Fjord\\* \\[RP\\]\\(x\\)** · 5/32 · Fjordvik"
        );
    }

    fn info(name: &str, players: usize) -> crate::ServerInfo {
        crate::ServerInfo {
            name: name.into(),
            players,
            capacity: 32,
            version: crate::VERSION,
            content_pack: None,
            card: None,
        }
    }

    #[test]
    fn the_server_book_counts_checks_and_caps_each_address() {
        let mut book = ServerBook::default();
        let a: SocketAddr = "198.51.100.1:7777".parse().unwrap();
        let b: SocketAddr = "198.51.100.1:7778".parse().unwrap();
        let c: SocketAddr = "198.51.100.2:7777".parse().unwrap();
        assert_eq!(book.recent(a), None);
        book.record(a, Some(info("Small", 2)));
        book.record(b, Some(info("Big", 9)));
        book.record(c, None);
        // Announcing again right away reuses the check.
        assert_eq!(book.recent(a), Some(true));
        assert_eq!(book.recent(c), Some(false));
        let mut snap = Snapshot::default();
        book.count(&mut snap);
        assert_eq!(
            (
                snap.servers_online,
                snap.servers_reachable,
                snap.server_players
            ),
            (3, 2, 11)
        );
        let top = book.top(1);
        assert_eq!(top.len(), 1);
        assert_eq!(top[0].name, "Big");
        for port in 1..=6 {
            book.record(SocketAddr::new(a.ip(), port), None);
        }
        assert!(book.admit(a).is_ok(), "a known server is always let back");
        assert!(book.admit(SocketAddr::new(a.ip(), 9000)).is_err());
        assert!(book.admit(SocketAddr::new(c.ip(), 9000)).is_ok());

        // Admission reserves a slot immediately, even before the network
        // query finishes, so concurrent announcements cannot exceed the cap.
        let mut concurrent = ServerBook::default();
        for port in 10_000..10_000 + MAX_PER_IP as u16 {
            assert!(concurrent.admit(SocketAddr::new(a.ip(), port)).is_ok());
        }
        assert!(concurrent
            .admit(SocketAddr::new(a.ip(), 20_000))
            .is_err());
        assert_eq!(concurrent.servers.len(), MAX_PER_IP);
    }

    #[cfg(feature = "directory")]
    #[test]
    fn only_discord_webhooks_are_accepted() {
        assert!(DiscordWebhook::new("https://example.com/hook", None).is_err());
        assert!(
            DiscordWebhook::new("https://discord.com/api/webhooks/1/x?wait=true", None).is_err()
        );
        let hook =
            DiscordWebhook::new("https://discord.com/api/webhooks/1/abc/", Some("12".into()))
                .unwrap();
        assert_eq!(hook.url, "https://discord.com/api/webhooks/1/abc");
        assert_eq!(hook.message.as_deref(), Some("12"));
        let hook = DiscordWebhook::new("https://discord.com/api/webhooks/1/abc", Some("x".into()));
        assert!(hook.unwrap().message.is_none());
    }
}
