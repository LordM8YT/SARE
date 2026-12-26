//! How the server has been doing: a measurement every minute, and what
//! happened (starts, stops, crashes, players leaving). Kept for a week in
//! `panel/history.jsonl`, one JSON value per line.
use super::{audit, files};
use crate::script::{unix_now, Shared};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value as Json};
use std::{
    collections::VecDeque,
    io::Write,
    path::{Path, PathBuf},
    time::{Duration, Instant},
};

const KEPT_SECONDS: u64 = 7 * 24 * 60 * 60;
const LIVE_EVERY: Duration = Duration::from_secs(5);
const SAVE_EVERY: Duration = Duration::from_secs(60);
const MAX_POINTS: u64 = 240;
const MAX_EVENTS: usize = 5000;
/// Upper edges in milliseconds of the frame time groups; the last is open.
pub const FRAME_EDGES: [u32; 7] = [1, 2, 5, 10, 25, 50, 100];

/// One measurement. Times in milliseconds, memory in MiB, traffic in KiB/s.
#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct Sample {
    /// Unix time in seconds.
    pub t: u64,
    pub players: f32,
    /// Work per server frame: the average and the slowest.
    pub frame: f32,
    pub slowest: f32,
    /// Percent of one processor core, for the whole server.
    pub cpu: f32,
    pub memory: f32,
    pub received: f32,
    pub sent: f32,
    /// Average of the players.
    pub ping: f32,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Event {
    pub at: u64,
    /// `start`, `stop`, `crash` or `left`.
    pub kind: String,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub text: String,
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub name: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub license: Option<String>,
}
#[derive(Serialize, Deserialize)]
#[serde(untagged)]
enum Entry {
    Event(Event),
    Sample(Sample),
}

/// Frames since the last measurement.
#[derive(Default)]
struct Frames {
    count: u32,
    total: Duration,
    slowest: Duration,
}
impl Frames {
    fn add(&mut self, busy: Duration) {
        self.count += 1;
        self.total += busy;
        self.slowest = self.slowest.max(busy);
    }
}

pub struct History {
    path: PathBuf,
    samples: VecDeque<Sample>,
    events: VecDeque<Event>,
    pub live: Sample,
    frames: Frames,
    /// Frames per time group since the start.
    groups: [u64; FRAME_EDGES.len() + 1],
    minute: Vec<Sample>,
    measured: Instant,
    saved: Instant,
    bytes: (u64, u64),
    /// This process as the system sees it, where that is known.
    process: Option<(sysinfo::System, sysinfo::Pid)>,
}
impl History {
    pub fn load(path: PathBuf) -> Self {
        let oldest = unix_now().saturating_sub(KEPT_SECONDS);
        let (mut samples, mut events) = (VecDeque::new(), VecDeque::new());
        for entry in audit::lines::<Entry>(&path) {
            match entry {
                Entry::Event(event) if event.at >= oldest => events.push_back(event),
                Entry::Sample(sample) if sample.t >= oldest => samples.push_back(sample),
                _ => {}
            }
        }
        let mut history = Self {
            path,
            samples,
            events,
            live: Sample::default(),
            frames: Frames::default(),
            groups: Default::default(),
            minute: Vec::new(),
            measured: Instant::now(),
            saved: Instant::now(),
            bytes: (0, 0),
            process: sysinfo::System::new()
                .ok()
                .zip(sysinfo::get_current_pid().ok()),
        };
        // A start with neither a stop nor a crash after it: the process was
        // killed or the machine went down.
        let last = history
            .events
            .iter()
            .rev()
            .find(|e| e.kind != "left")
            .filter(|e| e.kind == "start")
            .map(|e| e.at);
        if let Some(started) = last {
            let seen = history.samples.back().map_or(started, |s| s.t.max(started));
            history.events.push_back(Event {
                at: seen,
                kind: "crash".into(),
                text:
                    "The server ended without stopping properly (killed, or the machine went down)."
                        .into(),
                name: String::new(),
                license: None,
            });
        }
        history.rewrite();
        history.event("start", env!("CARGO_PKG_VERSION"));
        history
    }
    /// Writes only what is still kept.
    fn rewrite(&self) {
        let events = self.events.iter().map(serde_json::to_string);
        let samples = self.samples.iter().map(serde_json::to_string);
        let mut text = String::new();
        for line in events.chain(samples) {
            text.push_str(&line.expect("plain data"));
            text.push('\n');
        }
        if let Err(error) = files::write_private(&self.path, text.as_bytes()) {
            eprintln!("Admin panel: cannot write the history: {error}");
        }
    }
    fn save(&self, lines: &[Entry]) {
        let mut text = String::new();
        for line in lines {
            text.push_str(&serde_json::to_string(line).expect("plain data"));
            text.push('\n');
        }
        let saved = files::append(&self.path).and_then(|mut f| f.write_all(text.as_bytes()));
        if let Err(error) = saved {
            eprintln!("Admin panel: cannot write the history: {error}");
        }
    }
    fn push(&mut self, event: Event) {
        self.save(&[Entry::Event(event.clone())]);
        self.events.push_back(event);
        if self.events.len() > MAX_EVENTS {
            self.events.pop_front();
        }
    }
    pub fn event(&mut self, kind: &str, text: &str) {
        self.push(Event {
            at: unix_now(),
            kind: kind.into(),
            text: text.into(),
            name: String::new(),
            license: None,
        });
    }
    /// Every server frame, with the time its work took.
    pub fn frame(&mut self, shared: &Shared, busy: Duration) {
        self.frames.add(busy);
        let ms = busy.as_secs_f32() * 1000.0;
        let group = FRAME_EDGES.iter().position(|edge| ms <= *edge as f32);
        self.groups[group.unwrap_or(FRAME_EDGES.len())] += 1;

        let left = std::mem::take(&mut shared.borrow_mut().departures);
        for departure in left {
            self.push(Event {
                at: unix_now(),
                kind: "left".into(),
                text: departure.reason,
                name: departure.name,
                license: departure.license,
            });
        }
        let elapsed = self.measured.elapsed();
        if elapsed >= LIVE_EVERY {
            self.measured = Instant::now();
            self.measure(shared, elapsed);
        }
        if self.saved.elapsed() >= SAVE_EVERY {
            self.saved = Instant::now();
            self.keep_minute();
        }
    }
    fn measure(&mut self, shared: &Shared, elapsed: Duration) {
        let frames = std::mem::take(&mut self.frames);
        let mut sample = Sample {
            t: unix_now(),
            frame: frames.total.as_secs_f32() * 1000.0 / frames.count.max(1) as f32,
            slowest: frames.slowest.as_secs_f32() * 1000.0,
            ..Sample::default()
        };
        if let Some((system, pid)) = &mut self.process {
            let pid = *pid;
            system.refresh_processes_specifics(
                sysinfo::ProcessesToUpdate::Some(&[pid]),
                false,
                sysinfo::ProcessRefreshKind::nothing()
                    .with_cpu()
                    .with_memory()
                    .without_tasks(),
            );
            if let Some(process) = system.process(pid) {
                sample.cpu = process.cpu_usage();
                sample.memory = process.memory() as f32 / (1024.0 * 1024.0);
            }
        }
        let state = shared.borrow();
        sample.players = state.peers.len() as f32;
        if let Some(session) = &state.session {
            let bytes = session.total_bytes();
            let rate = |now: u64, before: u64| {
                now.saturating_sub(before) as f32 / 1024.0 / elapsed.as_secs_f32()
            };
            sample.received = rate(bytes.0, self.bytes.0);
            sample.sent = rate(bytes.1, self.bytes.1);
            self.bytes = bytes;
            let pings: Vec<u32> = state
                .peers
                .iter()
                .filter_map(|p| session.link_quality(p.id))
                .map(|l| l.ping)
                .collect();
            sample.ping = pings.iter().sum::<u32>() as f32 / pings.len().max(1) as f32;
        }
        drop(state);
        self.live = sample;
        self.minute.push(sample);
    }
    fn keep_minute(&mut self) {
        let Some(sample) = merge(&std::mem::take(&mut self.minute)) else {
            return;
        };
        self.save(&[Entry::Sample(sample)]);
        self.samples.push_back(sample);
        let oldest = sample.t.saturating_sub(KEPT_SECONDS);
        while self.samples.front().is_some_and(|s| s.t < oldest) {
            self.samples.pop_front();
        }
    }
    /// The last `hours`, thinned out to what a chart can show.
    pub fn report(&self, hours: u64) -> Json {
        let hours = hours.clamp(1, KEPT_SECONDS / 3600);
        let now = unix_now();
        let from = now - hours * 3600;
        let step = (hours * 3600 / MAX_POINTS).max(60);
        let mut points: Vec<Sample> = Vec::new();
        let mut group: Vec<Sample> = Vec::new();
        for sample in self.samples.iter().filter(|s| s.t >= from) {
            if group.first().is_some_and(|f| f.t / step != sample.t / step) {
                points.extend(merge(&std::mem::take(&mut group)));
            }
            group.push(*sample);
        }
        points.extend(merge(&group));
        let events: Vec<&Event> = self.events.iter().filter(|e| e.at >= from).collect();
        json!({
            "from": from,
            "to": now,
            "step": step,
            "points": points,
            "events": events,
            "frames": { "edges": FRAME_EDGES, "counts": self.groups },
        })
    }
}
/// Averages, but the most players and the slowest frame.
fn merge(samples: &[Sample]) -> Option<Sample> {
    let last = samples.last()?;
    let average =
        |get: fn(&Sample) -> f32| samples.iter().map(get).sum::<f32>() / samples.len() as f32;
    let most = |get: fn(&Sample) -> f32| samples.iter().map(get).fold(0.0, f32::max);
    // Two decimals are plenty, and keep the file small.
    let round = |value: f32| (value * 100.0).round() / 100.0;
    Some(Sample {
        t: last.t,
        players: most(|s| s.players),
        frame: round(average(|s| s.frame)),
        slowest: round(most(|s| s.slowest)),
        cpu: round(average(|s| s.cpu)),
        memory: round(average(|s| s.memory)),
        received: round(average(|s| s.received)),
        sent: round(average(|s| s.sent)),
        ping: round(average(|s| s.ping)),
    })
}
/// Notes a crash of the server itself in the history before it ends.
pub fn note_panics(path: &Path) {
    let path = path.to_path_buf();
    let before = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        // Other threads may fail without taking the server down.
        if std::thread::current().name() == Some("main") {
            let event = Event {
                at: unix_now(),
                kind: "crash".into(),
                text: info.to_string().chars().take(500).collect(),
                name: String::new(),
                license: None,
            };
            if let (Ok(mut file), Ok(line)) = (files::append(&path), serde_json::to_string(&event))
            {
                let _ = writeln!(file, "{line}");
            }
        }
        before(info);
    }));
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn history_survives_restarts_and_notices_a_killed_server() {
        let dir = std::env::temp_dir().join(format!("sare-hist-{}", sa_net::identity::nonce()));
        let path = dir.join("history.jsonl");
        let kinds =
            |h: &History| -> Vec<String> { h.events.iter().map(|e| e.kind.clone()).collect() };
        let mut first = History::load(path.clone());
        for players in [2.0, 6.0, 4.0] {
            first.minute.push(Sample {
                t: unix_now(),
                players,
                frame: players,
                ..Sample::default()
            });
        }
        first.keep_minute();
        first.event("stop", "Bye");
        drop(first);

        let second = History::load(path.clone());
        assert_eq!(kinds(&second), ["start", "stop", "start"]);
        let report = second.report(24);
        assert_eq!(report["points"][0]["players"], 6.0);
        assert_eq!(report["points"][0]["frame"], 4.0);
        drop(second); // Killed: no stop.

        // A line cut off by the crash does not lose the others.
        writeln!(files::append(&path).unwrap(), "{{\"t\":17").unwrap();
        let third = History::load(path);
        assert_eq!(kinds(&third), ["start", "stop", "start", "crash", "start"]);
        assert_eq!(third.samples.len(), 1);
        let _ = std::fs::remove_dir_all(dir);
    }
    #[test]
    fn long_ranges_are_thinned_out() {
        let dir = std::env::temp_dir().join(format!("sare-hist-{}", sa_net::identity::nonce()));
        let mut history = History::load(dir.join("history.jsonl"));
        let now = unix_now();
        for minute in (0..7 * 24 * 60).rev() {
            history.samples.push_back(Sample {
                t: now - minute * 60,
                ..Sample::default()
            });
        }
        assert!(history.report(1)["points"].as_array().unwrap().len() >= 59);
        assert!(history.report(168)["points"].as_array().unwrap().len() <= 241);
        let _ = std::fs::remove_dir_all(dir);
    }
}
