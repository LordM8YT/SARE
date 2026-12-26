//! What each resource costs the server, and the brake on scripts that hang.
//!
//! Every call from the server into a resource's Lua goes through [`enter`].
//! That gives three things from one place:
//!
//! - **`resmon`**: processor time per resource, its own part and not that of
//!   the exports it called, split by what caused it (event, timer, command).
//! - **Timeout**: a script that runs longer than `sv_scriptTimeout` seconds
//!   without giving control back gets an error instead of freezing the server
//!   for everyone. Only the event or thread that hangs ends.
//! - **`profiler record`**: every call on a time line, written as a Chrome
//!   trace file that Perfetto and Speedscope open.
//!
//! The server runs every resource on one thread, so the brake is thread-local.
use crate::script::{out, Shared};
use mlua::{ffi, Lua};
use serde_json::json;
use std::{
    cell::Cell,
    collections::{BTreeMap, HashMap},
    os::raw::c_int,
    path::PathBuf,
    time::{Duration, Instant},
};

/// `sv_scriptTimeout` when it is not set.
const DEFAULT_TIMEOUT: Duration = Duration::from_secs(10);
/// Loading files and `onResourceStart` may import data: they get longer.
const START_TIMEOUT: Duration = Duration::from_secs(60);
/// One call that holds up the server this long is worth a console line.
const HITCH: Duration = Duration::from_millis(250);
const HITCH_EVERY: Duration = Duration::from_secs(30);
/// Usage is measured over windows of this length.
const WINDOW: Duration = Duration::from_secs(5);
/// Different causes remembered per resource. Players choose event names, so
/// this must not grow without a limit.
const MAX_CAUSES: usize = 256;
const MAX_TRACE: usize = 200_000;
pub const MAX_RECORDING: u64 = 60;

// ---- The brake -----------------------------------------------------------

/// Lua instructions between two looks at the clock.
const CHECK_EVERY: c_int = 10_000;
/// How long other coroutines may go on after one was stopped, so that the
/// scheduler can report it.
const GRACE: Duration = Duration::from_secs(1);

thread_local! {
    static DEADLINE: Cell<Option<Instant>> = const { Cell::new(None) };
    /// The coroutine that ran past the deadline, and when it was stopped.
    static STOPPED: Cell<Option<(usize, Instant)>> = const { Cell::new(None) };
}

/// Puts the brake in a new Lua state. Coroutines inherit it.
pub fn install(lua: &Lua) -> mlua::Result<()> {
    // SAFETY: `state` is valid inside exec_raw, and `check` has the type of
    // a Lua hook. It touches only thread-local cells and the Lua stack.
    unsafe {
        lua.exec_raw::<()>((), |state| {
            ffi::lua_sethook(state, Some(check), ffi::LUA_MASKCOUNT, CHECK_EVERY);
        })
    }
}

unsafe extern "C-unwind" fn check(state: *mut ffi::lua_State, _: *mut ffi::lua_Debug) {
    // No value here may need a destructor: lua_error jumps out of this frame.
    let now = Instant::now();
    if DEADLINE.get().is_none_or(|limit| now <= limit) {
        if ffi::lua_gethookcount(state) != CHECK_EVERY {
            ffi::lua_sethook(state, Some(check), ffi::LUA_MASKCOUNT, CHECK_EVERY);
        }
        return;
    }
    match STOPPED.get() {
        None => STOPPED.set(Some((state as usize, now))),
        Some((stopped, _)) if stopped == state as usize => {}
        Some((_, at)) if now.duration_since(at) < GRACE => return,
        Some(_) => {}
    }
    // A pcall around the hanging code catches this error. Checking after
    // every instruction from now on stops the code around it as well.
    ffi::lua_sethook(state, Some(check), ffi::LUA_MASKCOUNT, 1);
    ffi::luaL_where(state, 0);
    ffi::lua_pushstring(
        state,
        c"script ran too long without Wait and was stopped (sv_scriptTimeout)".as_ptr(),
    );
    ffi::lua_concat(state, 2);
    ffi::lua_error(state);
}

/// `sv_scriptTimeout`: seconds a script may run without giving control back
/// (1-600, default 10). 0 turns the brake off.
fn timeout(shared: &Shared) -> Option<Duration> {
    let state = shared.borrow();
    match state
        .convar("sv_scriptTimeout")
        .and_then(|v| v.trim().parse::<u64>().ok())
    {
        Some(0) => None,
        Some(seconds) => Some(Duration::from_secs(seconds.min(600))),
        None => Some(DEFAULT_TIMEOUT),
    }
}

// ---- The meter -----------------------------------------------------------

/// Why the server called a script.
#[derive(Clone, Copy)]
pub enum Cause<'a> {
    /// Loading a script file, or `onResourceStart`.
    Start(&'a str),
    Event(&'a str),
    /// Threads and timeouts that were due.
    Timers,
    Command(&'a str),
    Export(&'a str),
    Callback,
    StateBag(&'a str),
}
impl<'a> Cause<'a> {
    fn parts(self) -> (&'static str, &'a str) {
        match self {
            Cause::Start(file) => ("start", file),
            Cause::Event(name) => ("event", name),
            Cause::Timers => ("threads", ""),
            Cause::Command(name) => ("command", name),
            Cause::Export(name) => ("export", name),
            Cause::Callback => ("callback", ""),
            Cause::StateBag(key) => ("state bag", key),
        }
    }
    fn label(self) -> String {
        let (kind, name) = self.parts();
        if name.is_empty() {
            kind.into()
        } else {
            format!("{kind} {name}")
        }
    }
}

struct Frame {
    begun: Instant,
    /// Time spent in calls to other resources from here.
    inside: Duration,
}
#[derive(Clone, Copy, Default)]
struct Spent {
    time: Duration,
    calls: u64,
}
#[derive(Default)]
struct Stats {
    /// This window, and the last whole one.
    now: Spent,
    last: Option<Spent>,
    /// The longest single call since the resource started.
    longest: Duration,
    longest_cause: String,
    errors: u64,
    causes: HashMap<&'static str, HashMap<String, Spent>>,
    cause_count: usize,
}
struct Recording {
    begun: Instant,
    until: Instant,
    events: Vec<serde_json::Value>,
}
/// One line of `resmon`.
pub struct Usage {
    pub resource: String,
    /// Percent of one processor core.
    pub cpu: f64,
    pub calls_per_second: f64,
    pub longest_ms: f64,
    pub longest_cause: String,
    pub memory: usize,
    pub errors: u64,
}

pub struct Monitor {
    frames: Vec<Frame>,
    /// The costliest single call inside the current outermost one.
    worst: (Duration, String, String),
    stats: BTreeMap<String, Stats>,
    window: Instant,
    last_window: Duration,
    hitch_said: Option<Instant>,
    recording: Option<Recording>,
}
impl Monitor {
    pub fn new() -> Self {
        Self {
            frames: Vec::new(),
            worst: Default::default(),
            stats: BTreeMap::new(),
            window: Instant::now(),
            last_window: WINDOW,
            hitch_said: None,
            recording: None,
        }
    }
    /// A resource starts from zero each time it starts.
    pub fn forget(&mut self, resource: &str) {
        self.stats.remove(resource);
    }
    pub fn error(&mut self, resource: &str) {
        self.stats.entry(resource.into()).or_default().errors += 1;
    }
    fn add(&mut self, resource: &str, cause: Cause, own: Duration) {
        if !self.stats.contains_key(resource) {
            self.stats.insert(resource.into(), Stats::default());
        }
        let stats = self.stats.get_mut(resource).unwrap();
        stats.now.time += own;
        stats.now.calls += 1;
        if own > stats.longest {
            stats.longest = own;
            stats.longest_cause = cause.label();
        }
        let (kind, name) = cause.parts();
        let known = stats.causes.entry(kind).or_default();
        let spent = match known.get_mut(name) {
            Some(spent) => spent,
            None if stats.cause_count < MAX_CAUSES => {
                stats.cause_count += 1;
                known.entry(name.into()).or_default()
            }
            None => known.entry("(others)".into()).or_default(),
        };
        spent.time += own;
        spent.calls += 1;
    }
    fn roll(&mut self, now: Instant) {
        let length = now.duration_since(self.window);
        if length < WINDOW {
            return;
        }
        self.window = now;
        self.last_window = length;
        for stats in self.stats.values_mut() {
            stats.last = Some(std::mem::take(&mut stats.now));
        }
    }
}

/// Runs `call`, which enters `resource`'s Lua, with the brake on and the
/// clock running. The caller must not hold a borrow of the state.
pub fn enter<T>(shared: &Shared, resource: &str, cause: Cause, call: impl FnOnce() -> T) -> T {
    let begun = Instant::now();
    let outermost = shared.borrow().monitor.frames.is_empty();
    // Calls from script to script share the time of the first one. Starting
    // a resource from inside a call (a dependency) gets its own.
    let before = DEADLINE.get();
    let starting = matches!(cause, Cause::Start(_));
    if outermost || starting {
        let limit = timeout(shared).map(|t| if starting { t.max(START_TIMEOUT) } else { t });
        DEADLINE.set(limit.map(|t| begun + t));
        STOPPED.set(None);
    }
    shared.borrow_mut().monitor.frames.push(Frame {
        begun,
        inside: Duration::ZERO,
    });

    let result = call();

    let now = Instant::now();
    let mut hitch = None;
    {
        let mut state = shared.borrow_mut();
        let monitor = &mut state.monitor;
        let frame = monitor.frames.pop().expect("enter pushed a frame");
        let total = now.duration_since(frame.begun);
        let own = total.saturating_sub(frame.inside);
        if let Some(outer) = monitor.frames.last_mut() {
            outer.inside += total;
        }
        monitor.add(resource, cause, own);
        if let Some(recording) = &mut monitor.recording {
            if recording.events.len() < MAX_TRACE && frame.begun >= recording.begun {
                recording.events.push(json!({
                    "name": format!("{resource}: {}", cause.label()),
                    "cat": resource,
                    "ph": "X",
                    "pid": 1,
                    "tid": 1,
                    "ts": frame.begun.duration_since(recording.begun).as_micros() as u64,
                    "dur": total.as_micros() as u64,
                }));
            }
        }
        if own > monitor.worst.0 && !starting {
            monitor.worst = (own, resource.into(), cause.label());
        }
        if outermost {
            let worst = std::mem::take(&mut monitor.worst);
            let quiet = monitor
                .hitch_said
                .is_none_or(|at| now.duration_since(at) >= HITCH_EVERY);
            if total >= HITCH && !starting && worst.0 >= HITCH / 2 && quiet {
                monitor.hitch_said = Some(now);
                hitch = Some((total, worst));
            }
            monitor.roll(now);
        }
    }
    if outermost || starting {
        DEADLINE.set(before.map(|limit| limit + now.duration_since(begun)));
        STOPPED.set(None);
    }
    if let Some((total, (own, who, why))) = hitch {
        out(
            shared,
            format!(
                "The server stood still for {} ms: {} ms of it in {who} ({why}). See resmon {who}.",
                total.as_millis(),
                own.as_millis()
            ),
        );
    }
    result
}

/// A coroutine ended with an error and its scheduler goes on. If the brake
/// stopped it, the other threads of this tick get a new deadline. Inside a
/// call from another script the time stays up, or a loop of such calls would
/// never end.
pub fn thread_failed(shared: &Shared, resource: &str) {
    let depth = {
        let mut state = shared.borrow_mut();
        state.monitor.error(resource);
        state.monitor.frames.len()
    };
    if STOPPED.take().is_some() && depth <= 1 {
        DEADLINE.set(timeout(shared).map(|t| Instant::now() + t));
    }
}

/// Usage of every started resource, the costliest first.
pub fn usage(shared: &Shared) -> Vec<Usage> {
    let state = shared.borrow();
    let monitor = &state.monitor;
    let running = monitor.window.elapsed().max(Duration::from_millis(1));
    let mut list: Vec<Usage> = state
        .resources
        .iter()
        .filter(|(_, r)| r.started)
        .map(|(name, r)| {
            let none = Stats::default();
            let stats = monitor.stats.get(name).unwrap_or(&none);
            let (spent, over) = match stats.last {
                Some(last) => (last, monitor.last_window),
                None => (stats.now, running),
            };
            Usage {
                resource: name.clone(),
                cpu: spent.time.as_secs_f64() / over.as_secs_f64() * 100.0,
                calls_per_second: spent.calls as f64 / over.as_secs_f64(),
                longest_ms: stats.longest.as_secs_f64() * 1000.0,
                longest_cause: stats.longest_cause.clone(),
                memory: r.lua.as_ref().map_or(0, |l| l.used_memory()),
                errors: stats.errors,
            }
        })
        .collect();
    list.sort_by(|a, b| b.cpu.total_cmp(&a.cpu));
    list
}

/// The `resmon` command: all resources, or what one of them spends time on.
pub fn report(shared: &Shared, resource: Option<&str>) -> Vec<String> {
    let Some(name) = resource else {
        let mut lines = vec![format!(
            "{:28} {:>7} {:>8} {:>10} {:>9} {:>7}",
            "Resource", "CPU %", "calls/s", "longest ms", "memory", "errors"
        )];
        let list = usage(shared);
        let total: f64 = list.iter().map(|u| u.cpu).sum();
        for u in list {
            lines.push(format!(
                "{:28} {:>7.2} {:>8.0} {:>10.1} {:>5.1} MiB {:>7}",
                u.resource,
                u.cpu,
                u.calls_per_second,
                u.longest_ms,
                u.memory as f64 / (1024.0 * 1024.0),
                u.errors
            ));
        }
        lines.push(format!(
            "Scripts use {total:.2} % of one core. resmon <resource> shows what the time goes to."
        ));
        return lines;
    };
    let name = crate::script::resolve(shared, name).unwrap_or_else(|| name.into());
    let state = shared.borrow();
    if !state.resources.get(&name).is_some_and(|r| r.started) {
        return vec![format!("{name} is not running.")];
    }
    let Some(stats) = state.monitor.stats.get(&name) else {
        return vec![format!("{name} has not run any script yet.")];
    };
    let mut causes: Vec<(String, Spent)> = stats
        .causes
        .iter()
        .flat_map(|(kind, names)| {
            names
                .iter()
                .map(move |(name, spent)| (format!("{kind} {name}"), *spent))
        })
        .collect();
    causes.sort_by_key(|(_, spent)| std::cmp::Reverse(spent.time));
    let mut lines = vec![format!(
        "{name} since it started. Longest call: {:.1} ms ({}).",
        stats.longest.as_secs_f64() * 1000.0,
        stats.longest_cause
    )];
    for (cause, spent) in causes.into_iter().take(15) {
        let ms = spent.time.as_secs_f64() * 1000.0;
        lines.push(format!(
            "{:>10.1} ms {:>9} calls {:>8.3} ms each  {}",
            ms,
            spent.calls,
            ms / spent.calls.max(1) as f64,
            cause.trim_end()
        ));
    }
    lines
}

/// `profiler record <seconds>`.
pub fn record(shared: &Shared, seconds: u64) -> String {
    let mut state = shared.borrow_mut();
    if state.monitor.recording.is_some() {
        return "A recording is already running.".into();
    }
    let seconds = seconds.clamp(1, MAX_RECORDING);
    let begun = Instant::now();
    state.monitor.recording = Some(Recording {
        begun,
        until: begun + Duration::from_secs(seconds),
        events: Vec::new(),
    });
    format!("Recording what scripts do for {seconds} s.")
}
/// Called every server frame: writes the recording when its time is up.
/// `stop` ends it now.
pub fn finish_recording(shared: &Shared, stop: bool) {
    let recording = {
        let mut state = shared.borrow_mut();
        let due = state
            .monitor
            .recording
            .as_ref()
            .is_some_and(|r| stop || Instant::now() >= r.until);
        if !due {
            return;
        }
        state.monitor.recording.take()
    };
    let Some(recording) = recording else { return };
    let message = match save(shared, &recording) {
        Ok(path) => format!(
            "Recorded {} calls to {}. Open the file at https://ui.perfetto.dev or https://speedscope.app.{}",
            recording.events.len(),
            path.display(),
            if recording.events.len() == MAX_TRACE {
                " The recording was full before its time was up."
            } else {
                ""
            }
        ),
        Err(error) => format!("Cannot save the recording: {error}"),
    };
    out(shared, message);
}
fn save(shared: &Shared, recording: &Recording) -> std::io::Result<PathBuf> {
    let folder = shared
        .borrow()
        .resources_dir
        .parent()
        .unwrap_or(std::path::Path::new("."))
        .join("profiles");
    std::fs::create_dir_all(&folder)?;
    let seconds = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_secs());
    let path = folder.join(format!("profile-{seconds}.json"));
    let trace = json!({ "displayTimeUnit": "ms", "traceEvents": recording.events });
    std::fs::write(&path, trace.to_string())?;
    Ok(path)
}
