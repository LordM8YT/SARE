//! Live SARE numbers for the community: how many players are online, how many
//! play on a server and on how many different servers. The directory counts
//! them from the heartbeats it already gets (`directory.rs`) and keeps only
//! the totals: no names, codes or server addresses leave this module.
//!
//! With a Discord webhook set (`SARE_DISCORD_STATS_WEBHOOK`), the official
//! directory keeps one message in that channel up to date with these numbers
//! and a 24-hour history (docs/sare-directory.md#discord-stats).
use serde::Serialize;
use std::collections::VecDeque;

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
    /// The most players online at once, and the most servers in use, over the
    /// kept samples.
    pub fn peak(&self) -> (usize, usize) {
        self.samples.iter().fold((0, 0), |(p, s), (_, snap)| {
            (p.max(snap.online), s.max(snap.servers))
        })
    }
    /// Players online per hour for the last `hours` hours, oldest first:
    /// the most seen in each hour, `None` for hours with no sample.
    pub fn hourly(&self, now: u64, hours: usize) -> Vec<Option<usize>> {
        let mut out = vec![None; hours];
        for (at, snap) in &self.samples {
            let ago = (now.saturating_sub(*at) / 3600) as usize;
            if ago < hours {
                let slot = &mut out[hours - 1 - ago];
                *slot = Some(slot.unwrap_or(0).max(snap.online));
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

/// The Discord message: one embed with the numbers. `now` is Unix seconds.
pub fn discord_message(now_snap: &Snapshot, history: &History, now: u64) -> serde_json::Value {
    let (peak_players, peak_servers) = history.peak();
    let hours = history.hourly(now, 24);
    let span_hours = history.span(now).div_ceil(3600).clamp(1, 24);
    let field = |name: &str, value: String| serde_json::json!({ "name": name, "value": value, "inline": true });
    serde_json::json!({
        // Never ping anyone, whatever the text says.
        "allowed_mentions": { "parse": [] },
        "embeds": [{
            "title": "📊 SARE right now",
            "color": 0x2f9e6e,
            "fields": [
                field("🟢 Players online", now_snap.online.to_string()),
                field("🎮 In a world", now_snap.playing.to_string()),
                field("🌐 On servers", now_snap.on_servers.to_string()),
                field("🖥️ Servers in use", now_snap.servers.to_string()),
                field(
                    &format!("🏆 Peak ({span_hours} h)"),
                    format!("{peak_players} players, {peak_servers} servers"),
                ),
                {
                    "name": "📈 Players, last 24 hours",
                    "value": format!("`{}`", sparkline(&hours)),
                    "inline": false,
                },
            ],
            "footer": {
                "text": "Counted from open SARE Clients. Private and LAN games \
                         count as players but not as servers. Updates every 5 minutes."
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
            history.hourly(now, 4),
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
        let message = discord_message(&snap(12, 3), &history, now);
        assert_eq!(message["allowed_mentions"]["parse"], serde_json::json!([]));
        let fields = message["embeds"][0]["fields"].as_array().unwrap();
        assert_eq!(fields[0]["value"], "12");
        assert_eq!(fields[3]["value"], "3");
        assert_eq!(fields[4]["value"], "12 players, 3 servers");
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
