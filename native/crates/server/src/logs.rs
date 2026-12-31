//! The console in files: `logs/2026-12-31.log` next to server.cfg, a new one
//! every day and whenever one grows large. `sv_logDays` says how many days
//! stay (default 14, 0 = no files).
//!
//! A line is `2026-12-31 19:04:12 ERROR [resource] text`. The rest of a text
//! with several lines is indented, so nothing a player or script writes can
//! look like a line of its own.
use crate::{
    schedule,
    script::{Level, Shared, State},
};
use jiff::{tz::TimeZone, Timestamp, ToSpan, ZonedDateTime};
use std::{
    fs,
    io::{self, Write},
    path::{Path, PathBuf},
    sync::OnceLock,
    time::{Duration, Instant},
};

pub const DEFAULT_DAYS: u32 = 14;
/// A larger file is followed by `2026-12-31-2.log`.
const MAX_FILE: u64 = 8 * 1024 * 1024;
/// The oldest files go when all are larger together: a script that prints
/// without end must not fill the disk.
const MAX_ALL: u64 = 512 * 1024 * 1024;
/// The zone of the lines so far, for [`note`].
static ZONE: OnceLock<TimeZone> = OnceLock::new();
const RETRY: Duration = Duration::from_secs(60);

pub struct Logs {
    folder: PathBuf,
    /// Off until server.cfg has run, which may turn them off for good.
    on: bool,
    open: Option<Open>,
    failed: Option<Instant>,
    lost: u64,
}
struct Open {
    file: fs::File,
    day: String,
    part: u32,
    size: u64,
}
#[derive(Clone, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Name {
    day: String,
    part: u32,
}
impl Name {
    /// Reads only names that the server gives, which also keeps the panel
    /// inside the folder.
    pub fn read(name: &str) -> Option<Self> {
        let stem = name.strip_suffix(".log")?;
        let day = stem.get(..10)?;
        day.parse::<jiff::civil::Date>().ok()?;
        let part = match &stem[10..] {
            "" => 1,
            rest => rest.strip_prefix('-')?.parse().ok()?,
        };
        let day = day.to_string();
        Some(Self { day, part }).filter(|n| n.file() == name)
    }
    pub fn file(&self) -> String {
        match self.part {
            1 => format!("{}.log", self.day),
            part => format!("{}-{part}.log", self.day),
        }
    }
}
/// The log files with their sizes, oldest first.
pub fn list(folder: &Path) -> Vec<(Name, u64)> {
    let entries = fs::read_dir(folder).into_iter().flatten().flatten();
    let mut files: Vec<_> = entries
        .filter_map(|e| {
            let name = Name::read(e.file_name().to_str()?)?;
            let size = e.metadata().ok().filter(|m| m.is_file())?.len();
            Some((name, size))
        })
        .collect();
    files.sort();
    files
}
pub fn folder(resources_dir: &Path) -> PathBuf {
    resources_dir.parent().unwrap_or(Path::new("")).join("logs")
}

fn line(now: &ZonedDateTime, level: Level, resource: Option<&str>, text: &str) -> String {
    let level = match level {
        Level::Info => "INFO ",
        Level::Warning => "WARN ",
        Level::Error => "ERROR",
    };
    let from = resource.map_or(String::new(), |r| format!("[{r}] "));
    // `print` in a script says its name already.
    let from = if text.starts_with(&from) { "" } else { &from };
    let text = text.trim_end().replace('\r', "").replace('\n', "\n    ");
    format!(
        "{} {level} {from}{text}\n",
        now.strftime("%Y-%m-%d %H:%M:%S")
    )
}

impl Logs {
    pub fn new(resources_dir: &Path) -> Self {
        Self {
            folder: folder(resources_dir),
            on: false,
            open: None,
            failed: None,
            lost: 0,
        }
    }
    fn write(&mut self, now: &ZonedDateTime, days: u32, text: &str) {
        if !self.on || days == 0 {
            self.open = None;
            return;
        }
        if self.failed.is_some_and(|at| at.elapsed() < RETRY) {
            self.lost += 1;
            return;
        }
        if let Err(error) = self.try_write(now, days, text) {
            if self.failed.is_none() {
                eprintln!("Cannot write the log in {}: {error}", self.folder.display());
            }
            self.open = None;
            self.failed = Some(Instant::now());
            self.lost += 1;
        }
    }
    fn try_write(&mut self, now: &ZonedDateTime, days: u32, text: &str) -> io::Result<()> {
        let day = now.date().to_string();
        let full = |o: &Open| o.day != day || o.size >= MAX_FILE;
        if self.open.as_ref().is_none_or(full) {
            self.open = None;
            self.open = Some(self.next_file(&day)?);
            self.tidy(now, days);
        }
        let open = self.open.as_mut().expect("just opened");
        if self.lost > 0 {
            let missing = format!("{} lines are missing here.", self.lost);
            let missing = line(now, Level::Warning, None, &missing);
            open.file.write_all(missing.as_bytes())?;
            open.size += missing.len() as u64;
            self.lost = 0;
        }
        open.file.write_all(text.as_bytes())?;
        open.size += text.len() as u64;
        self.failed = None;
        Ok(())
    }
    /// Goes on in the day's last file if it has room.
    fn next_file(&self, day: &str) -> io::Result<Open> {
        let files = list(&self.folder);
        let last = files.iter().rfind(|(n, _)| n.day == day);
        let (part, size) = match last {
            Some((name, size)) if *size < MAX_FILE => (name.part, *size),
            Some((name, _)) => (name.part + 1, 0),
            None => (1, 0),
        };
        let day = day.to_string();
        let name = Name { day, part };
        Ok(Open {
            file: append(&self.folder.join(name.file()))?,
            day: name.day,
            part,
            size,
        })
    }
    /// Deletes files that are too old, and the oldest when all take too much.
    fn tidy(&self, now: &ZonedDateTime, days: u32) {
        let kept = i64::from(days) - 1;
        let oldest = now.date().checked_sub(kept.days());
        let oldest = oldest.map_or(String::new(), |d| d.to_string());
        let open = self.open.as_ref().map(|o| (&o.day, o.part));
        let files = list(&self.folder);
        let mut all: u64 = files.iter().map(|(_, size)| size).sum();
        for (name, size) in files {
            if open == Some((&name.day, name.part)) || (name.day >= oldest && all <= MAX_ALL) {
                continue;
            }
            if fs::remove_file(self.folder.join(name.file())).is_ok() {
                all -= size;
            }
        }
    }
}
/// Opens a file to add lines. Only the server's user may read it: it has the
/// licenses of players.
fn append(path: &Path) -> io::Result<fs::File> {
    crate::panel::files::append(path)
}

fn days(state: &State) -> u32 {
    let days = state.convar("sv_logDays");
    let days = days.and_then(|v| v.trim().parse::<u32>().ok());
    days.map_or(DEFAULT_DAYS, |d| d.min(365))
}
/// One console line.
pub fn write(state: &mut State, level: Level, resource: Option<&str>, text: &str) {
    if !state.logs.on {
        return;
    }
    let now = Timestamp::now().to_zoned_datetime(schedule::zone(state));
    let days = days(state);
    let text = line(&now, level, resource, text);
    state.logs.write(&now, days, &text);
}
/// Begins the files once server.cfg has run, with the lines from before.
pub fn begin(shared: &Shared) {
    let mut state = shared.borrow_mut();
    let state = &mut *state;
    state.logs.on = true;
    let zone = schedule::zone(state);
    let _ = ZONE.set(zone.clone());
    let days = days(state);
    let now = Timestamp::now().to_zoned_datetime(zone.clone());
    let version = state.convar("version").unwrap_or("").to_string();
    let mut text = line(&now, Level::Info, None, &format!("==== {version} starts"));
    for l in &state.console_log {
        let at = Timestamp::from_second(l.at as i64).unwrap_or(now.timestamp());
        let at = at.to_zoned_datetime(zone.clone());
        text.push_str(&line(&at, l.level, l.resource.as_deref(), &l.text));
    }
    state.logs.write(&now, days, &text);
}

/// Adds a line when the console is out of reach: the server crashes or cannot
/// start. Only where there are log files already.
pub fn note(folder: &Path, text: &str) {
    let zone = ZONE.get().cloned().unwrap_or_else(TimeZone::system);
    let now = Timestamp::now().to_zoned_datetime(zone);
    let Some((name, _)) = list(folder).pop() else {
        return;
    };
    let text = line(&now, Level::Error, None, text);
    // After midnight too, the end belongs with what came before it.
    let _ = append(&folder.join(name.file())).and_then(|mut f| f.write_all(text.as_bytes()));
}
/// Writes down where the server crashed.
pub fn note_panics(shared: &Shared) {
    let folder = {
        let state = shared.borrow();
        if days(&state) == 0 {
            return;
        }
        state.logs.folder.clone()
    };
    let before = std::panic::take_hook();
    std::panic::set_hook(Box::new(move |info| {
        let thread = std::thread::current();
        let name = thread.name().unwrap_or("unnamed").to_string();
        let trace = std::backtrace::Backtrace::force_capture();
        note(&folder, &format!("CRASH in {name}: {info}\n{trace}"));
        before(info);
    }));
}

/// Lines of one log file for the panel: the last `most` at `level` or worse
/// that contain `search`, and whether there were more.
pub fn search(text: &str, level: &str, search: &str, most: usize) -> (Vec<String>, bool) {
    let search = search.to_lowercase();
    let mut lines: Vec<String> = Vec::new();
    for l in text.lines() {
        match lines.last_mut() {
            Some(last) if l.starts_with(' ') => {
                last.push('\n');
                last.push_str(l);
            }
            _ => lines.push(l.into()),
        }
    }
    lines.retain(|l| {
        let word = l.get(20..25).unwrap_or("").trim_end();
        let bad = match level {
            "error" => word == "ERROR",
            "warning" => word == "ERROR" || word == "WARN",
            _ => true,
        };
        bad && (search.is_empty() || l.to_lowercase().contains(&search))
    });
    let more = lines.len().saturating_sub(most);
    (lines.split_off(more), more > 0)
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Folder(PathBuf);
    impl Folder {
        fn new() -> (Self, Logs) {
            let nonce = sa_net::identity::nonce();
            let root = std::env::temp_dir().join(format!("sare-logs-{nonce}"));
            let mut logs = Logs::new(&root.join("resources"));
            logs.on = true;
            (Self(root), logs)
        }
        fn names(&self) -> Vec<String> {
            let files = list(&self.0.join("logs"));
            files.iter().map(|(n, _)| n.file()).collect()
        }
        fn read(&self, name: &str) -> String {
            fs::read_to_string(self.0.join("logs").join(name)).unwrap()
        }
    }
    impl Drop for Folder {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    fn at(text: &str) -> ZonedDateTime {
        format!("{text}[Europe/Oslo]").parse().unwrap()
    }

    #[test]
    fn a_day_has_its_own_file_and_old_ones_go() {
        let (folder, mut logs) = Folder::new();
        let mut say = |when: &str, text: &str| {
            let now = at(when);
            logs.write(&now, 2, &line(&now, Level::Info, None, text));
        };
        say("2026-12-30T23:59:59", "before");
        say("2026-12-31T00:00:00", "after");
        assert_eq!(folder.names(), ["2026-12-30.log", "2026-12-31.log"]);
        assert_eq!(
            folder.read("2026-12-31.log"),
            "2026-12-31 00:00:00 INFO  after\n"
        );
        // A file of somebody else stays.
        fs::write(folder.0.join("logs/2026-notes.log"), "mine").unwrap();
        say("2027-01-01T00:00:00", "new year");
        assert_eq!(folder.names(), ["2026-12-31.log", "2027-01-01.log"]);
        assert_eq!(folder.read("2026-notes.log"), "mine");
    }
    #[test]
    fn large_files_are_split_and_a_restart_goes_on_in_the_last() {
        let (folder, mut logs) = Folder::new();
        let now = at("2026-12-31T12:00:00");
        let big = "x".repeat(MAX_FILE as usize);
        logs.write(&now, 14, &big);
        logs.write(&now, 14, "second\n");
        let mut again = Logs::new(&folder.0.join("resources"));
        again.on = true;
        again.write(&now, 14, "third\n");
        assert_eq!(folder.names(), ["2026-12-31.log", "2026-12-31-2.log"]);
        assert_eq!(folder.read("2026-12-31-2.log"), "second\nthird\n");
    }
    #[test]
    fn all_files_together_have_a_limit() {
        let (folder, mut logs) = Folder::new();
        fs::create_dir_all(folder.0.join("logs")).unwrap();
        for day in ["2026-12-28", "2026-12-29"] {
            let file = fs::File::create(folder.0.join(format!("logs/{day}.log"))).unwrap();
            file.set_len(MAX_ALL - 1000).unwrap();
        }
        logs.write(&at("2026-12-31T12:00:00"), 14, "now\n");
        assert_eq!(folder.names(), ["2026-12-29.log", "2026-12-31.log"]);
    }
    #[test]
    fn a_disk_that_is_full_says_what_is_missing() {
        let (folder, mut logs) = Folder::new();
        // A file where the folder should be cannot be written to either.
        fs::create_dir_all(&folder.0).unwrap();
        fs::write(folder.0.join("logs"), "").unwrap();
        let now = at("2026-12-31T12:00:00");
        logs.write(&now, 14, "one\n");
        logs.write(&now, 14, "two\n");
        fs::remove_file(folder.0.join("logs")).unwrap();
        logs.failed = None;
        logs.write(&now, 14, "three\n");
        assert_eq!(
            folder.read("2026-12-31.log"),
            "2026-12-31 12:00:00 WARN  2 lines are missing here.\nthree\n"
        );
    }
    #[test]
    fn names_stay_inside_the_folder() {
        for name in ["2026-12-31.log", "2026-12-31-12.log"] {
            assert_eq!(Name::read(name).unwrap().file(), name);
        }
        for name in [
            "../server.cfg",
            "2026-12-31",
            "2026-13-31.log",
            "2026-12-31-1.log",
            "2026-12-31-02.log",
            "2026-12-31/../../server.log",
            "ærlig-talt-ø.log",
        ] {
            assert_eq!(Name::read(name), None, "{name}");
        }
    }
    #[test]
    fn searching_keeps_long_errors_together() {
        let now = at("2026-12-31T12:00:00");
        let mut text = line(&now, Level::Info, None, "Player Ola (1) joined");
        // What a player writes cannot begin a line.
        let error = "error: no\r\n2026-12-31 12:00:00 INFO  fake";
        text += &line(&now, Level::Error, Some("bank"), error);
        text += &line(&now, Level::Warning, None, "slow");
        let find = |level: &str, words: &str, most| search(&text, level, words, most).0.len();
        assert_eq!(find("all", "", 10), 3);
        assert_eq!(find("warning", "", 10), 2);
        assert_eq!(find("error", "", 10), 1);
        assert_eq!(find("all", "ola", 10), 1);
        assert!(search(&text, "all", "FAKE", 10).0[0].contains("[bank] error: no\n    2026"));
        let (last, more) = search(&text, "all", "", 1);
        assert!(last[0].ends_with("slow") && more);
    }
}
