//! Restarts at set times of the day (`sv_restartTimes`), and the time zone
//! that those times and the log files are in (`sv_timeZone`).
use crate::script::{self, out, Shared};
use jiff::{civil, tz::TimeZone, SignedDuration, Timestamp};
use std::time::{Duration, Instant};

/// Players hear about a planned restart this long before it.
const AHEAD: SignedDuration = SignedDuration::from_mins(30);
/// A server that started this recently skips a restart: without this a quick
/// restart just before the time would be followed by another one.
const FRESH: SignedDuration = SignedDuration::from_mins(10);
/// A restart planned by staff up to this long after a set time replaces it.
const SOON: SignedDuration = SignedDuration::from_hours(1);
const MOST: usize = 24;

pub struct Schedule {
    started: Timestamp,
    looked: Option<Instant>,
    /// The last time that got its restart. A cancelled one is not planned again.
    planned: Option<Timestamp>,
    told: bool,
}
impl Default for Schedule {
    fn default() -> Self {
        Self {
            started: Timestamp::now(),
            looked: None,
            planned: None,
            told: false,
        }
    }
}

/// `00:00 12:00 18:00`, separated by spaces or commas, sorted.
pub fn parse_times(text: &str) -> Result<Vec<civil::Time>, String> {
    let mut times = Vec::new();
    for word in text.split([' ', ',', ';']).filter(|w| !w.is_empty()) {
        let time = word.split_once([':', '.']).and_then(|(hour, minute)| {
            let digits = |s: &str| s.bytes().all(|b| b.is_ascii_digit());
            let right = (1..=2).contains(&hour.len()) && minute.len() == 2;
            if !right || !digits(hour) || !digits(minute) {
                return None;
            }
            civil::Time::new(hour.parse().ok()?, minute.parse().ok()?, 0, 0).ok()
        });
        times.push(time.ok_or_else(|| {
            format!("{word} is not a time of the day. Write them like 00:00 12:00 18:00.")
        })?);
    }
    times.sort();
    times.dedup();
    if times.len() > MOST {
        return Err(format!("At most {MOST} restarts a day."));
    }
    Ok(times)
}
/// The way [`parse_times`] reads them, written the same for everybody.
pub fn write_times(times: &[civil::Time]) -> String {
    let times = times
        .iter()
        .map(|t| format!("{:02}:{:02}", t.hour(), t.minute()));
    times.collect::<Vec<_>>().join(" ")
}
/// `Europe/Oslo`, or the computer's own time zone when it is empty.
pub fn find_zone(name: &str) -> Result<TimeZone, String> {
    match name.trim() {
        "" => Ok(TimeZone::system()),
        name => TimeZone::get(name)
            .map_err(|_| format!("{name} is not a time zone. Write it like Europe/Oslo.")),
    }
}
/// The server's time zone; the computer's own if `sv_timeZone` is wrong.
pub fn zone(state: &script::State) -> TimeZone {
    find_zone(state.convar("sv_timeZone").unwrap_or("")).unwrap_or_else(|_| TimeZone::system())
}

/// The first restart after `now` that a server started at `started` takes.
fn next(
    times: &[civil::Time],
    zone: &TimeZone,
    now: Timestamp,
    started: Timestamp,
) -> Option<Timestamp> {
    let today = now.to_zoned_datetime(zone.clone()).date();
    let days = [Some(today), today.tomorrow().ok()];
    let days = days.into_iter().flatten();
    // An hour that a clock change skips or repeats gives one moment.
    let at = days.flat_map(|day| {
        times.iter().filter_map(move |time| {
            let at = day
                .to_datetime(*time)
                .to_zoned_datetime(zone.clone())
                .ok()?;
            Some(at.timestamp())
        })
    });
    at.filter(|at| *at > now && at.duration_since(started) >= FRESH)
        .min()
}

/// When the next set restart is, for the panel.
pub fn upcoming(state: &script::State) -> Option<Timestamp> {
    let times = parse_times(state.convar("sv_restartTimes")?).ok()?;
    let schedule = &state.schedule;
    let after = schedule.planned.unwrap_or(Timestamp::MIN);
    // One that was cancelled is over.
    let cancelled = state.restart.is_none();
    let now = Timestamp::now();
    let now = if cancelled { now.max(after) } else { now };
    next(&times, &zone(state), now, schedule.started)
}

/// Every server frame. `supervised`: something starts the server again.
pub fn tick(shared: &Shared, supervised: bool) {
    {
        let mut state = shared.borrow_mut();
        let looked = &mut state.schedule.looked;
        if looked.is_some_and(|at| at.elapsed() < Duration::from_secs(1)) {
            return;
        }
        *looked = Some(Instant::now());
    }
    plan(shared, supervised, Timestamp::now());
}
/// Plans the next restart once it is near.
fn plan(shared: &Shared, supervised: bool, now: Timestamp) {
    let mut state = shared.borrow_mut();
    let Ok(times) = parse_times(state.convar("sv_restartTimes").unwrap_or("")) else {
        return; // Said when it was set.
    };
    if times.is_empty() {
        return;
    }
    if !supervised {
        let told = std::mem::replace(&mut state.schedule.told, true);
        drop(state);
        if !told {
            out(
                shared,
                "sv_restartTimes is off: not started by start-server.cmd/.sh, so nothing would start the server again.",
            );
        }
        return;
    }
    let Some(at) = next(&times, &zone(&state), now, state.schedule.started) else {
        return;
    };
    let left = at.duration_since(now);
    if left > AHEAD || state.schedule.planned == Some(at) {
        return;
    }
    state.schedule.planned = Some(at);
    let left = Duration::try_from(left).unwrap_or_default();
    let due = Instant::now() + left;
    let soon = due + Duration::try_from(SOON).unwrap_or_default();
    if state.restart.as_ref().is_some_and(|r| r.at <= soon) {
        return;
    }
    let clock = at
        .to_zoned_datetime(zone(&state))
        .strftime("%H:%M")
        .to_string();
    state.restart = Some(script::Restart {
        at: due,
        reason: "Scheduled restart".into(),
        announced: Vec::new(),
        scheduled: true,
    });
    drop(state);
    out(
        shared,
        format!("Scheduled restart at {clock}. Skip it with restart_cancel."),
    );
}

/// `sv_restartTimes` or `sv_timeZone` changed: checks them, and withdraws a
/// restart that came from the old times.
pub fn changed(shared: &Shared) {
    let (times, zone) = {
        let mut state = shared.borrow_mut();
        if state.restart.as_ref().is_some_and(|r| r.scheduled) {
            state.restart = None;
            state.schedule.planned = None;
        }
        state.schedule.told = false;
        let get = |name: &str| state.convar(name).unwrap_or("").to_string();
        (
            parse_times(&get("sv_restartTimes")),
            find_zone(&get("sv_timeZone")),
        )
    };
    if let Err(error) = times {
        out(shared, format!("Warning: no scheduled restarts. {error}"));
    }
    if let Err(error) = zone {
        out(
            shared,
            format!("Warning: using the computer's time zone. {error}"),
        );
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn at(text: &str) -> Timestamp {
        text.parse().unwrap()
    }
    fn oslo() -> TimeZone {
        find_zone("Europe/Oslo").unwrap()
    }

    #[test]
    fn times_are_read_the_way_people_write_them() {
        let read = |text: &str| parse_times(text).map(|t| write_times(&t));
        assert_eq!(
            read("18.00, 0:00 12:00 12:00").unwrap(),
            "00:00 12:00 18:00"
        );
        assert_eq!(read("").unwrap(), "");
        for wrong in ["24:00", "12", "12:60", "12:5", "+1:00", "noon", "12:00:00"] {
            assert!(read(wrong).is_err(), "{wrong}");
        }
        assert!(find_zone("Oslo").is_err());
        assert!(find_zone("").is_ok());
    }
    #[test]
    fn the_next_restart_follows_the_clock_on_the_wall() {
        let times = parse_times("00:00 12:00 18:00").unwrap();
        let long_ago = at("2026-01-01T00:00:00Z");
        let after = |now: &str| next(&times, &oslo(), at(now), long_ago).unwrap();
        // Winter: one hour before UTC. Across midnight and New Year.
        assert_eq!(after("2026-12-31T16:30:00Z"), at("2026-12-31T17:00:00Z"));
        assert_eq!(after("2026-12-31T17:00:00Z"), at("2026-12-31T23:00:00Z"));
        // Summer: two hours.
        assert_eq!(after("2026-07-01T09:00:00Z"), at("2026-07-01T10:00:00Z"));
        // The day the clock goes forward and the day it goes back.
        assert_eq!(after("2026-03-28T23:00:00Z"), at("2026-03-29T10:00:00Z"));
        assert_eq!(after("2026-10-24T22:00:00Z"), at("2026-10-25T11:00:00Z"));
        // 02:30 does not exist on one day and comes twice on another.
        let night = parse_times("02:30").unwrap();
        let after = |now: &str| next(&night, &oslo(), at(now), long_ago).unwrap();
        assert_eq!(after("2026-03-28T23:00:00Z"), at("2026-03-29T01:30:00Z"));
        assert_eq!(after("2026-10-24T23:00:00Z"), at("2026-10-25T00:30:00Z"));
        assert_eq!(after("2026-10-25T00:30:00Z"), at("2026-10-26T01:30:00Z"));
    }
    #[test]
    fn a_server_that_just_started_waits_for_the_next_time() {
        let times = parse_times("12:00 18:00").unwrap();
        let next = |now, started| next(&times, &oslo(), at(now), at(started)).unwrap();
        // Back a moment before the time it restarted for.
        let early = "2026-12-31T10:59:59Z";
        assert_eq!(next(early, early), at("2026-12-31T17:00:00Z"));
        assert_eq!(
            next(early, "2026-12-31T10:40:00Z"),
            at("2026-12-31T11:00:00Z")
        );
    }
    #[test]
    fn restarts_are_planned_once_and_can_be_skipped() {
        let root = crate::tests::temp_root();
        let shared: Shared = std::rc::Rc::new(std::cell::RefCell::new(script::State::new(
            root.join("resources"),
        )));
        let set = |name: &str, value: &str| {
            script::set_convar(&shared, name, value.into(), false);
            changed(&shared);
        };
        shared.borrow_mut().schedule.started = at("2026-12-30T00:00:00Z");
        set("sv_timeZone", "Europe/Oslo");
        set("sv_restartTimes", "12:00 18:00");
        let reason = || shared.borrow().restart.as_ref().map(|r| r.reason.clone());
        let scheduled = Some("Scheduled restart".to_string());

        plan(&shared, true, at("2026-12-31T10:00:00Z"));
        assert_eq!(reason(), None);
        // Nothing would start it again.
        plan(&shared, false, at("2026-12-31T10:45:00Z"));
        assert_eq!(reason(), None);
        plan(&shared, true, at("2026-12-31T10:45:00Z"));
        assert_eq!(reason(), scheduled);
        // Cancelled: only this one.
        shared.borrow_mut().restart = None;
        plan(&shared, true, at("2026-12-31T10:46:00Z"));
        assert_eq!(reason(), None);
        plan(&shared, true, at("2026-12-31T16:45:00Z"));
        assert_eq!(reason(), scheduled);
        // Other times withdraw it.
        set("sv_restartTimes", "20:00");
        assert_eq!(reason(), None);
        // Staff planned one themselves, a little later.
        shared.borrow_mut().restart = Some(script::Restart {
            at: Instant::now() + Duration::from_secs(40 * 60),
            reason: "Mine".into(),
            announced: Vec::new(),
            scheduled: false,
        });
        plan(&shared, true, at("2026-12-31T18:45:00Z"));
        assert_eq!(reason(), Some("Mine".into()));
        let _ = std::fs::remove_dir_all(root);
    }
}
