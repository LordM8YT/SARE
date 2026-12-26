//! What the video screens of a world show, for everyone in a session.
//!
//! The host (a dedicated server or a player who hosts) keeps a [`Board`]: a
//! player asks with [`ASK`], the board checks it, and everyone in the same
//! instance gets the whole list with [`LIST`]: also players who arrive later.
//! The list says how long each video has been on, so all see the same moment.
//! Only the name of a video travels, never an address: each game builds that
//! itself and opens nothing but YouTube, Twitch and the world's own songs.
use serde_json::{json, Value as Json};
use std::{
    collections::BTreeMap,
    time::{Duration, Instant},
};

/// Player to host: `[screen, link]`, or `[screen]` to turn it off.
pub const ASK: &str = "__sare:screenAsk";
/// Host to player: everything that is on, one object per screen.
pub const LIST: &str = "__sare:screens";
/// Host to player: `[why]` the request was refused.
pub const REFUSED: &str = "__sare:screenRefused";

/// The start of every screen's name (its texture key in the game).
pub const NAME: &str = "screen:";
/// Screens one instance can have on at the same time.
pub const MAX_ON: usize = 16;
/// Shortest time between two requests by one player.
pub const INTERVAL: Duration = Duration::from_secs(2);

/// What a screen shows. Only the parts of a link that name the video are
/// kept; the player builds the address itself.
#[derive(Clone, Debug, PartialEq)]
pub struct Video {
    pub service: &'static str,
    pub id: String,
    /// Seconds into the video.
    pub start: u32,
}
impl Video {
    /// A video by its service's own name for it; `None` when that is not one.
    pub fn new(service: &str, id: &str, start: u32) -> Option<Self> {
        let word = |c: char| c.is_ascii_alphanumeric() || c == '_';
        let (service, good) = match service {
            "youtube" => (
                "youtube",
                id.len() == 11 && id.chars().all(|c| word(c) || c == '-'),
            ),
            "twitch" => (
                "twitch",
                (3..=25).contains(&id.len()) && id.chars().all(word),
            ),
            "twitch_video" => (
                "twitch_video",
                (1..=12).contains(&id.len()) && id.chars().all(|c| c.is_ascii_digit()),
            ),
            // A file in the world's own `music` folder, which every player of
            // the world has. Only a name: no folders.
            "music" => ("music", is_song(id)),
            _ => return None,
        };
        good.then(|| Self {
            service,
            id: id.to_owned(),
            start,
        })
    }
    /// Reads a link to a YouTube video, a Twitch channel or a Twitch video,
    /// or `music:` and the name of a song in the world.
    pub fn from_link(link: &str) -> Option<Self> {
        let link = link.trim();
        if let Some(song) = link.strip_prefix("music:") {
            let (song, start) = song.split_once("?t=").unwrap_or((song, "0"));
            return Self::new("music", song, seconds(start));
        }
        let rest = link
            .strip_prefix("https://")
            .or_else(|| link.strip_prefix("http://"))
            .unwrap_or(link);
        let rest = rest.split('#').next()?;
        let (address, query) = rest.split_once('?').unwrap_or((rest, ""));
        let mut parts = address.split('/').filter(|part| !part.is_empty());
        let host = parts.next()?.to_ascii_lowercase();
        let host = host
            .strip_prefix("www.")
            .or_else(|| host.strip_prefix("m."))
            .unwrap_or(&host);
        let first = parts.next().unwrap_or("");
        let second = parts.next().unwrap_or("");
        let value = |name: &str| {
            query
                .split('&')
                .filter_map(|pair| pair.split_once('='))
                .find(|(key, _)| *key == name)
                .map(|(_, value)| value)
        };
        let (service, id) = match host {
            "youtu.be" => ("youtube", first),
            "youtube.com" | "music.youtube.com" | "youtube-nocookie.com" => match first {
                "watch" => ("youtube", value("v")?),
                "live" | "shorts" | "embed" => ("youtube", second),
                _ => return None,
            },
            "twitch.tv" if first == "videos" => ("twitch_video", second),
            "twitch.tv" if second.is_empty() => ("twitch", first),
            _ => return None,
        };
        let start = value("t").or(value("start")).map_or(0, seconds);
        Self::new(service, id, start)
    }
}
fn is_song(name: &str) -> bool {
    let name_only = |c: char| c.is_alphanumeric() || " _-.,()'&+!".contains(c);
    name.len() <= 120
        && !name.starts_with(['.', ' '])
        && name.chars().all(name_only)
        && name.rsplit_once('.').is_some_and(|(_, kind)| {
            ["mp3", "ogg", "flac", "wav"].contains(&kind.to_ascii_lowercase().as_str())
        })
}
/// `90`, `90s` or `1h2m3s` as seconds.
fn seconds(text: &str) -> u32 {
    let (mut total, mut number) = (0u32, 0u32);
    for c in text.chars() {
        let unit = match c {
            '0'..='9' => {
                number = number.saturating_mul(10).saturating_add(c as u32 - 48);
                continue;
            }
            'h' => 3600,
            'm' => 60,
            's' => 1,
            _ => return 0,
        };
        total = total.saturating_add(number.saturating_mul(unit));
        number = 0;
    }
    total.saturating_add(number)
}

/// A video that is on.
#[derive(Clone, Debug, PartialEq)]
pub struct Showing {
    pub video: Video,
    /// Tells one start from the next, also of the same video.
    pub turn: u64,
    /// How long it had been on when the host said so, in seconds.
    elapsed: f64,
    /// When this side heard that.
    heard: Instant,
}
impl Showing {
    /// Where in the video everyone is now, in seconds.
    pub fn position(&self, now: Instant) -> f64 {
        f64::from(self.video.start) + self.elapsed(now)
    }
    fn elapsed(&self, now: Instant) -> f64 {
        self.elapsed + now.saturating_duration_since(self.heard).as_secs_f64()
    }
}
/// What is on, by screen.
pub type Screens = BTreeMap<String, Showing>;

fn is_screen(name: &str) -> bool {
    name.starts_with(NAME)
        && name.len() <= 96
        && name.bytes().all(|b| b.is_ascii_graphic() || b == b' ')
}

/// Reads a [`LIST`]; entries that make no sense are left out.
pub fn read_list(args: &[Json], now: Instant) -> Screens {
    args.iter()
        .take(MAX_ON)
        .filter_map(|entry| {
            let text = |key: &str| entry.get(key)?.as_str();
            let screen = text("screen").filter(|s| is_screen(s))?;
            let start = u32::try_from(entry.get("start")?.as_u64()?).ok()?;
            let elapsed = entry.get("elapsed")?.as_f64()?;
            let showing = Showing {
                video: Video::new(text("service")?, text("id")?, start)?,
                turn: entry.get("turn")?.as_u64()?,
                elapsed: elapsed.max(0.0),
                heard: now,
            };
            Some((screen.to_owned(), showing))
        })
        .collect()
}

/// What a player's request did.
#[derive(Debug, PartialEq)]
pub enum Answer {
    Started(Video),
    Stopped,
    /// With the reason, for the player.
    Refused(&'static str),
}

/// The host's record of every screen, per instance (routing bucket).
#[derive(Default)]
pub struct Board {
    on: BTreeMap<u32, Screens>,
    turn: u64,
    /// Per player: the last request, and the instance and turn last sent.
    asked: BTreeMap<u32, Instant>,
    sent: BTreeMap<u32, (u32, u64)>,
}
impl Board {
    /// Handles an [`ASK`] from `player` in instance `bucket`.
    pub fn ask(&mut self, player: u32, bucket: u32, args: &[Json], now: Instant) -> Answer {
        let recent = |at: &Instant| now.saturating_duration_since(*at) < INTERVAL;
        if self.asked.get(&player).is_some_and(recent) {
            return Answer::Refused("Wait a moment before you change the video again.");
        }
        self.asked.insert(player, now);
        let Some(screen) = args.first().and_then(Json::as_str).filter(|s| is_screen(s)) else {
            return Answer::Refused("There is no such screen.");
        };
        let on = self.on.entry(bucket).or_default();
        let answer = match args.get(1) {
            None => {
                on.remove(screen);
                Answer::Stopped
            }
            Some(link) => {
                let link = link.as_str().filter(|l| l.len() <= 300);
                let Some(video) = link.and_then(Video::from_link) else {
                    return Answer::Refused("Paste a link to a YouTube video or a Twitch channel.");
                };
                if !on.contains_key(screen) && on.len() >= MAX_ON {
                    return Answer::Refused("Too many screens are on. Stop one first.");
                }
                let showing = Showing {
                    video: video.clone(),
                    turn: self.turn + 1,
                    elapsed: 0.0,
                    heard: now,
                };
                on.insert(screen.to_owned(), showing);
                Answer::Started(video)
            }
        };
        self.turn += 1;
        answer
    }
    /// The lists to send: to each player whose instance changed its screens
    /// or who is new there. `players` is everyone, with their instance.
    pub fn updates(&mut self, players: &[(u32, u32)], now: Instant) -> Vec<(u32, Vec<Json>)> {
        let here = |id: &u32| players.iter().any(|(player, _)| player == id);
        self.sent.retain(|id, _| here(id));
        self.asked.retain(|id, _| here(id));
        // An instance everyone has left starts with its screens off.
        self.on
            .retain(|bucket, _| players.iter().any(|(_, b)| b == bucket));
        let mut lists = Vec::new();
        for &(id, bucket) in players {
            let current = (bucket, self.turn);
            let before = self.sent.insert(id, current);
            if before == Some(current) {
                continue;
            }
            let on = self.on.get(&bucket);
            // Nothing is on and nothing ever was: a new game shows that already.
            if before.is_none() && on.is_none_or(Screens::is_empty) {
                continue;
            }
            let list = on.into_iter().flatten().map(|(screen, showing)| {
                json!({
                    "screen": screen,
                    "service": showing.video.service,
                    "id": showing.video.id,
                    "start": showing.video.start,
                    "turn": showing.turn,
                    "elapsed": showing.elapsed(now),
                })
            });
            lists.push((id, list.collect()));
        }
        lists
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn links_give_the_video_and_nothing_else() {
        let video = |service, id: &str, start| {
            Some(Video {
                service,
                id: id.into(),
                start,
            })
        };
        for (link, expected) in [
            (
                "https://www.youtube.com/watch?v=A32FYuuD7RU&list=x&t=1m5s",
                video("youtube", "A32FYuuD7RU", 65),
            ),
            (
                " youtu.be/A32FYuuD7RU?t=90 ",
                video("youtube", "A32FYuuD7RU", 90),
            ),
            (
                "https://m.youtube.com/shorts/A32FYuuD7RU",
                video("youtube", "A32FYuuD7RU", 0),
            ),
            (
                "https://www.twitch.tv/some_channel",
                video("twitch", "some_channel", 0),
            ),
            (
                "https://twitch.tv/videos/123456",
                video("twitch_video", "123456", 0),
            ),
            ("https://evil.example/watch?v=A32FYuuD7RU", None),
            ("https://youtube.com.evil.example/watch?v=A32FYuuD7RU", None),
            (
                "https://www.youtube.com@evil.example/watch?v=A32FYuuD7RU",
                None,
            ),
            ("https://www.youtube.com/watch?v=A32FYuuD7R%22", None),
            ("https://www.youtube.com/redirect?q=evil", None),
            ("https://www.twitch.tv/a&parent=x", None),
            ("file:///etc/passwd", None),
            (
                "music:Night Drive (club mix).ogg",
                video("music", "Night Drive (club mix).ogg", 0),
            ),
            ("music:a.mp3?t=1m5s", video("music", "a.mp3", 65)),
            ("music:../../secret.ogg", None),
            ("music:C:song.mp3", None),
            ("music:sub\\song.mp3", None),
            ("music:.mp3", None),
            ("music:world.lua", None),
            ("", None),
        ] {
            assert_eq!(Video::from_link(link), expected, "{link}");
        }
    }

    const SQUARE: &str = "screen:video_screen_square";
    const LINK: &str = "https://youtu.be/A32FYuuD7RU?t=60";

    #[test]
    fn everyone_gets_the_same_moment_also_who_comes_later() {
        let (mut board, start) = (Board::default(), Instant::now());
        let after = |seconds| start + Duration::from_secs(seconds);
        assert!(board.updates(&[(1, 0), (2, 0)], start).is_empty());
        let answer = board.ask(1, 0, &[json!(SQUARE), json!(LINK)], start);
        assert!(matches!(answer, Answer::Started(_)));
        let players = [(1, 0), (2, 0)];
        assert_eq!(board.updates(&players, start).len(), 2);
        assert!(board.updates(&players, after(1)).is_empty());
        // Player 3 comes 30 seconds later, and looks 10 seconds after that.
        let players = [(1, 0), (2, 0), (3, 0)];
        let lists = board.updates(&players, after(30));
        assert_eq!(lists.len(), 1);
        assert_eq!(lists[0].0, 3);
        let seen = read_list(&lists[0].1, after(30));
        assert!((seen[SQUARE].position(after(40)) - 100.0).abs() < 0.01);
        // Off for everyone.
        assert_eq!(
            board.ask(2, 0, &[json!(SQUARE)], after(50)),
            Answer::Stopped
        );
        let lists = board.updates(&players, after(50));
        assert_eq!(lists.len(), 3);
        assert!(lists.iter().all(|(_, list)| list.is_empty()));
    }

    #[test]
    fn instances_have_their_own_screens() {
        let (mut board, now) = (Board::default(), Instant::now());
        board.ask(1, 5, &[json!(SQUARE), json!(LINK)], now);
        let lists = board.updates(&[(1, 5), (2, 0)], now);
        assert_eq!(lists.len(), 1);
        assert_eq!(lists[0].0, 1);
        // Leaving the instance clears the list; it goes off when empty.
        let lists = board.updates(&[(1, 0), (2, 0)], now);
        assert_eq!(lists, [(1, Vec::new())]);
        assert!(board.updates(&[(1, 5), (2, 0)], now)[0].1.is_empty());
    }

    #[test]
    fn bad_requests_and_lists_are_refused() {
        let (mut board, mut now) = (Board::default(), Instant::now());
        for args in [
            vec![],
            vec![json!("wall"), json!(LINK)],
            vec![json!(SQUARE), json!("https://evil.example/")],
            vec![json!(SQUARE), json!(7)],
        ] {
            assert!(matches!(board.ask(1, 0, &args, now), Answer::Refused(_)));
            now += INTERVAL;
        }
        for i in 0..MAX_ON {
            let args = [json!(format!("{NAME}{i}")), json!(LINK)];
            assert!(matches!(board.ask(1, 0, &args, now), Answer::Started(_)));
            // Too soon after the last one.
            assert!(matches!(board.ask(1, 0, &args, now), Answer::Refused(_)));
            now += INTERVAL;
        }
        let args = [json!(SQUARE), json!(LINK)];
        assert!(matches!(board.ask(1, 0, &args, now), Answer::Refused(_)));
        let good = json!({ "screen": SQUARE, "service": "twitch", "id": "some_channel",
            "start": 0, "turn": 1, "elapsed": 0.0 });
        let mut bad = good.clone();
        bad["id"] = json!("a&parent=x");
        assert_eq!(read_list(&[bad, json!(1)], now).len(), 0);
        assert_eq!(read_list(&[good], now).len(), 1);
    }
}
