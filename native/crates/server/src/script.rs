//! Resource lifecycle and event dispatch. Each started resource owns one Lua
//! state, as in FiveM; resources talk through events and exports only.
//! Rule: never hold the `State` borrow while calling into Lua.
use crate::{
    acl::Acl,
    manifest::{self, Manifest},
    monitor::{self, Cause},
};
use anyhow::{bail, Context, Result};
use mlua::{serde::SerializeOptions, Function, Lua, LuaSerdeExt, Table, Value};
use serde_json::Value as Json;
use std::{
    cell::RefCell,
    collections::{BTreeMap, BTreeSet, VecDeque},
    path::{Path, PathBuf},
    rc::Rc,
    time::Instant,
};

pub type Shared = Rc<RefCell<State>>;

pub struct Resource {
    pub path: PathBuf,
    pub manifest: Manifest,
    pub started: bool,
    pub lua: Option<Lua>,
    /// Names from `provide`, read at refresh and start: `provide 'qb-core'`.
    pub provides: Vec<String>,
    /// Events the resource has ever added a handler for: it is not called
    /// for the others.
    pub listens: BTreeSet<String>,
}
pub struct Command {
    pub resource: String,
    pub restricted: bool,
}
pub struct State {
    pub session: Option<Rc<sa_net::Session>>,
    pub peers: Vec<sa_net::Peer>,
    pub convars: BTreeMap<String, String>,
    /// Convars set with `sets`, published as server information.
    pub server_info: BTreeSet<String>,
    pub acl: Acl,
    pub commands: BTreeMap<String, Command>,
    pub exports: BTreeSet<(String, String)>,
    pub resources: BTreeMap<String, Resource>,
    pub resources_dir: PathBuf,
    /// Queued `ExecuteCommand` lines with their source (0 = console).
    pub pending: Vec<(u32, String)>,
    /// Resources whose `onServerResourceStart` is sent on the next tick.
    just_started: Vec<String>,
    pub cancelled: bool,
    pub started: Instant,
    /// Where players find this server.
    pub reach: crate::announce::Reach,
    /// Captures console output for an rcon reply.
    pub capture: Option<String>,
    pub invoking: Vec<String>,
    /// Set by `assets_locked` once clients have the boot-time asset snapshot.
    pub assets_locked: bool,
    /// Function references by `resource:id`, with the number of live proxies
    /// in other resources. Owners keep the functions themselves.
    pub refs: BTreeMap<String, usize>,
    pub next_ref: u64,
    /// References to free at the next tick if nothing holds them by then.
    pub ref_checks: Vec<String>,
    /// Server-side state bags: `global`, `player:<id>`, `entity:<handle>`.
    pub bags: BTreeMap<String, BTreeMap<String, Json>>,
    /// Bag keys set with replication on: games get them too.
    pub replicated: std::collections::BTreeSet<(String, String)>,
    /// Published client script bundles (resource, SHA-256) in start order,
    /// announced to each joining player.
    pub client_bundles: Vec<(String, String)>,
    /// Web pages (`ui_page`) of running resources, sent before their scripts.
    pub web_pages: BTreeMap<String, sa_lua::web::Page>,
    /// Resource KVP, saved in `kvp/` next to server.cfg.
    pub kvp: sa_lua::kvp::Store,
    /// The SQLite database in `db/` next to server.cfg, opened on first use.
    pub db: crate::db::Db,
    /// Server-owned vehicles, peds and objects.
    pub entities: crate::entities::Registry,
    /// Players driving server vehicles.
    pub drivers: crate::vehicles::Drivers,
    /// Entities that hang on others.
    pub attached: crate::attach::Attached,
    /// Character looks set with `SetPlayerAppearance`, by player id.
    pub appearances: BTreeMap<u32, sa_net::appearance::Appearance>,
    /// Build Mode gameplay of the content pack world, run by the server.
    pub world: Option<crate::world::Game>,
    /// What the world's video screens show.
    pub screens: sa_net::screens::Board,
    /// Banned licenses, saved in `bans.json` next to server.cfg.
    pub bans: crate::bans::BanList,
    /// Licenses allowed when `sv_whitelist` is on, in `whitelist.json`
    /// (same format as bans.json; the reason is a note).
    pub whitelist: crate::bans::BanList,
    /// The last console lines, for the admin panel.
    pub console_log: VecDeque<Line>,
    pub console_seq: u64,
    /// Why resources did not start, or started with scripts missing.
    pub start_errors: BTreeMap<String, String>,
    /// Players online: their license and when they joined.
    pub joined: BTreeMap<u32, (Option<String>, Instant)>,
    /// Why players who are about to leave do so. Others leave by themselves.
    pub leaving: BTreeMap<u32, String>,
    /// Players who left, until the admin panel takes them.
    pub departures: VecDeque<Departure>,
    /// A server restart announced with `restart_in`.
    pub restart: Option<Restart>,
    /// The restarts of `sv_restartTimes`.
    pub schedule: crate::schedule::Schedule,
    /// The console in files, `logs/` next to server.cfg.
    pub logs: crate::logs::Logs,
    /// Recent speed strikes per player, for `sv_movementChecks kick`.
    pub movement_strikes: BTreeMap<u32, Vec<Instant>>,
    /// Where the world lets players start, world coordinates.
    pub spawns: Vec<[f32; 3]>,
    /// Players' requests about entities (networking.rs).
    pub requests: crate::networking::Requests,
    /// Players' health and deaths (combat.rs).
    pub lives: crate::combat::Lives,
    /// Processor time and errors per resource (monitor.rs).
    pub monitor: monitor::Monitor,
    /// Web requests of scripts (http.rs).
    pub http: crate::http::Http,
}
/// How serious a console line is.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Level {
    Info,
    Warning,
    Error,
}
/// A console line as the admin panel shows it.
pub struct Line {
    pub seq: u64,
    /// Unix time in seconds.
    pub at: u64,
    pub level: Level,
    /// The resource that wrote it or that it is about.
    pub resource: Option<String>,
    pub text: String,
}
pub struct Departure {
    pub name: String,
    pub license: Option<String>,
    pub reason: String,
}
pub struct Restart {
    pub at: Instant,
    pub reason: String,
    /// Seconds-before marks already announced in chat.
    pub announced: Vec<u64>,
    /// From `sv_restartTimes`, not from somebody.
    pub scheduled: bool,
}
impl State {
    pub fn new(resources_dir: PathBuf) -> Self {
        let root = resources_dir
            .parent()
            .unwrap_or(Path::new("."))
            .to_path_buf();
        let kvp = sa_lua::kvp::Store::new(root.join("kvp"));
        let bans = crate::bans::BanList::empty(root.join("bans.json"));
        let whitelist = crate::bans::BanList::empty(root.join("whitelist.json"));
        Self {
            bans,
            whitelist,
            console_log: VecDeque::new(),
            console_seq: 0,
            reach: Default::default(),
            start_errors: BTreeMap::new(),
            joined: BTreeMap::new(),
            leaving: BTreeMap::new(),
            departures: VecDeque::new(),
            restart: None,
            schedule: Default::default(),
            logs: crate::logs::Logs::new(&resources_dir),
            movement_strikes: BTreeMap::new(),
            spawns: Vec::new(),
            requests: Default::default(),
            lives: Default::default(),
            monitor: monitor::Monitor::new(),
            http: Default::default(),
            session: None,
            peers: Vec::new(),
            convars: BTreeMap::new(),
            server_info: BTreeSet::new(),
            acl: Acl::default(),
            commands: BTreeMap::new(),
            exports: BTreeSet::new(),
            resources: BTreeMap::new(),
            resources_dir,
            pending: Vec::new(),
            just_started: Vec::new(),
            cancelled: false,
            started: Instant::now(),
            capture: None,
            invoking: Vec::new(),
            assets_locked: false,
            refs: BTreeMap::new(),
            next_ref: 0,
            ref_checks: Vec::new(),
            bags: BTreeMap::new(),
            replicated: Default::default(),
            client_bundles: Vec::new(),
            web_pages: BTreeMap::new(),
            kvp,
            db: crate::db::Db::new(root),
            entities: crate::entities::Registry::default(),
            drivers: Default::default(),
            attached: Default::default(),
            appearances: BTreeMap::new(),
            world: None,
            screens: Default::default(),
        }
    }
    /// Drop a state bag whose owner is gone.
    pub fn forget_bag(&mut self, bag: &str) {
        self.bags.remove(bag);
        self.replicated.retain(|(b, _)| b != bag);
    }
    pub fn convar(&self, name: &str) -> Option<&str> {
        self.convars.get(name).map(String::as_str)
    }
}

/// Console lines the admin panel can scroll back through.
pub const CONSOLE_LOG: usize = 2000;
pub fn out(shared: &Shared, text: impl AsRef<str>) {
    write_line(shared, None, text.as_ref());
}
/// A line from or about one resource.
pub fn out_for(shared: &Shared, resource: &str, text: impl AsRef<str>) {
    write_line(shared, Some(resource), text.as_ref());
}
/// The server and scripts write plain text, so the words decide.
fn level(text: &str) -> Level {
    const ERRORS: [&str; 7] = [
        "error:",
        "error in",
        "couldn't",
        "cannot ",
        "could not ",
        "failed",
        "is damaged",
    ];
    const WARNINGS: [&str; 9] = [
        "warning:",
        "movement check",
        "access denied",
        "no file matches",
        "no such command",
        "too many",
        "stood still",
        "lost the connection",
        "dropped:",
    ];
    let text = text.to_lowercase();
    let has = |words: &[&str]| words.iter().any(|w| text.contains(w));
    if has(&ERRORS) {
        Level::Error
    } else if has(&WARNINGS) {
        Level::Warning
    } else {
        Level::Info
    }
}
pub fn unix_now() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}
fn write_line(shared: &Shared, resource: Option<&str>, text: &str) {
    println!("{text}");
    let mut state = shared.borrow_mut();
    let level = level(text);
    crate::logs::write(&mut state, level, resource, text);
    state.console_seq += 1;
    let seq = state.console_seq;
    state.console_log.push_back(Line {
        seq,
        at: unix_now(),
        level,
        resource: resource.map(str::to_string),
        text: text.chars().take(2000).collect(),
    });
    if state.console_log.len() > CONSOLE_LOG {
        state.console_log.pop_front();
    }
    if let Some(capture) = &mut state.capture {
        if capture.len() < 64 * 1024 {
            capture.push_str(text);
            capture.push('\n');
        }
    }
}

pub fn serialize() -> SerializeOptions {
    SerializeOptions::new()
        .serialize_none_to_null(false)
        .serialize_unit_to_null(false)
        .set_array_metatable(false)
}
/// `{ n = count, ... }` -> JSON arguments; `nil` becomes `null`.
pub fn pack_to_json(_lua: &Lua, args: &Table) -> mlua::Result<Vec<Json>> {
    let n: Option<usize> = args.get("n")?;
    let n = n.unwrap_or(args.raw_len()).min(256);
    (1..=n)
        .map(|i| sa_lua::json::to_message(&args.raw_get::<Value>(i)?))
        .collect()
}
pub fn json_to_pack(lua: &Lua, args: &[Json]) -> mlua::Result<Table> {
    let table = lua.create_table()?;
    for (i, value) in args.iter().enumerate() {
        table.raw_set(i + 1, lua.to_value_with(value, serialize())?)?;
    }
    table.raw_set("n", args.len())?;
    Ok(table)
}

fn started_states(shared: &Shared) -> Vec<(String, Lua)> {
    shared
        .borrow()
        .resources
        .iter()
        .filter_map(|(name, r)| r.lua.clone().map(|lua| (name.clone(), lua)))
        .collect()
}
pub fn report_error(shared: &Shared, resource: &str, error: impl std::fmt::Display) {
    shared.borrow_mut().monitor.error(resource);
    out_for(
        shared,
        resource,
        format!("SCRIPT ERROR in {resource}: {error}"),
    );
}

/// Fire an event in every started resource; returns whether one cancelled it.
pub fn dispatch(shared: &Shared, name: &str, source: u32, args: &[Json], from_net: bool) -> bool {
    let mut cancelled = false;
    let listeners: Vec<(String, Lua)> = shared
        .borrow()
        .resources
        .iter()
        .filter(|(_, r)| r.listens.contains(name))
        .filter_map(|(resource, r)| Some((resource.clone(), r.lua.clone()?)))
        .collect();
    for (resource, lua) in listeners {
        let own_start = matches!(name, "onResourceStart" | "onServerResourceStart")
            && args.first().and_then(Json::as_str) == Some(resource.as_str());
        let cause = if own_start {
            Cause::Start(name)
        } else {
            Cause::Event(name)
        };
        let result = monitor::enter(shared, &resource, cause, || {
            let handler: Function = lua.globals().get("__sare_event")?;
            let packed = json_to_pack(&lua, args)?;
            let source = if source == 0 {
                Value::String(lua.create_string("")?)
            } else {
                Value::Integer(source as i64)
            };
            handler.call::<bool>((name, source, packed, from_net))
        });
        match result {
            Ok(c) => cancelled |= c,
            Err(error) => report_error(shared, &resource, error),
        }
    }
    shared.borrow_mut().cancelled = cancelled;
    cancelled
}

/// Set a state bag value; `null` removes the key. As in FiveM, change
/// handlers run before the value is stored.
pub fn set_bag(shared: &Shared, bag: &str, key: &str, value: Json, replicated: bool) {
    for (resource, lua) in started_states(shared) {
        let result = monitor::enter(shared, &resource, Cause::StateBag(key), || {
            let handler: Function = lua.globals().get("__sare_bag_change")?;
            let value = lua.to_value_with(&value, serialize())?;
            handler.call::<()>((bag, key, value, replicated))
        });
        if let Err(error) = result {
            report_error(shared, &resource, error);
        }
    }
    let pair = (bag.to_string(), key.to_string());
    // Replicated keys (and keys that were, when they are cleared) reach games.
    let tell = {
        let mut state = shared.borrow_mut();
        let was = state.replicated.contains(&pair);
        if replicated && !value.is_null() {
            state.replicated.insert(pair.clone());
        } else if value.is_null() || !replicated {
            state.replicated.remove(&pair);
        }
        let entries = state.bags.entry(bag.to_string()).or_default();
        if value.is_null() {
            entries.remove(key);
        } else {
            entries.insert(key.to_string(), value.clone());
        }
        if entries.is_empty() {
            state.bags.remove(bag);
        }
        if replicated || was {
            Some(if replicated { value } else { Json::Null })
        } else {
            None
        }
    };
    if let Some(value) = tell {
        crate::natives::send_client(
            shared,
            None,
            "__sare:bag",
            &[Json::from(bag), Json::from(key), value],
        );
    }
}

/// Change a setting, and tell the games if they know it or shall `replicate`.
pub fn set_convar(shared: &Shared, key: &str, value: String, replicate: bool) {
    let known = {
        let mut state = shared.borrow_mut();
        state.convars.insert(key.into(), value.clone());
        let bag = state.bags.get(sa_lua::convars::BAG);
        bag.is_some_and(|bag| bag.contains_key(key))
    };
    if replicate || known {
        set_bag(shared, sa_lua::convars::BAG, key, value.into(), true);
    }
}

const CLIENT_BAG_BYTES: usize = 16 * 1024;
const CLIENT_BAG_KEYS: usize = 128;
/// A game sets a replicated value (`LocalPlayer.state:set(key, value, true)`).
/// Off unless `sv_stateBagStrictMode` is false, and only for the player and
/// the vehicle they drive: scripts may trust what is in a state bag.
pub fn client_bag(shared: &Shared, player: u32, args: &[Json]) {
    let [Json::String(bag), Json::String(key), value] = args else {
        return;
    };
    if crate::on_unless_off(shared, "sv_stateBagStrictMode") {
        return;
    }
    let driven = shared.borrow().drivers.get(&player).map(|d| d.0);
    let own = *bag == format!("player:{player}")
        || *bag == format!("entity:{player}")
        || driven.is_some_and(|car| *bag == format!("entity:{car}"));
    let room = shared
        .borrow()
        .bags
        .get(bag)
        .is_none_or(|entries| entries.contains_key(key) || entries.len() < CLIENT_BAG_KEYS);
    if own
        && room
        && !key.starts_with("sare:")
        && key.len() <= 128
        && value.to_string().len() <= CLIENT_BAG_BYTES
    {
        set_bag(shared, bag, key, value.clone(), true);
    }
}

const BAGS_PER_EVENT: usize = 256;
/// Every replicated bag value, for a game that just joined.
pub fn send_bags(shared: &Shared, id: u32) {
    let entries: Vec<Json> = {
        let state = shared.borrow();
        state
            .replicated
            .iter()
            .filter_map(|(bag, key)| {
                let value = state.bags.get(bag)?.get(key)?;
                Some(Json::Array(vec![
                    bag.as_str().into(),
                    key.as_str().into(),
                    value.clone(),
                ]))
            })
            .collect()
    };
    // Every vehicle has one: more than one event has room for on a big server.
    for part in entries.chunks(BAGS_PER_EVENT) {
        crate::natives::send_client(shared, Some(id), "__sare:bags", part);
    }
}

/// Free function references that no other resource claimed: callbacks
/// passed to an export or event that nobody kept.
fn free_unclaimed_refs(shared: &Shared) {
    let unclaimed: Vec<String> = {
        let mut state = shared.borrow_mut();
        let checks = std::mem::take(&mut state.ref_checks);
        let unclaimed: Vec<String> = checks
            .into_iter()
            .filter(|key| state.refs.get(key) == Some(&0))
            .collect();
        for key in &unclaimed {
            state.refs.remove(key);
        }
        unclaimed
    };
    for key in unclaimed {
        let Some((owner, id)) = key.rsplit_once(':') else {
            continue;
        };
        let lua = shared
            .borrow()
            .resources
            .get(owner)
            .and_then(|r| r.lua.clone());
        if let (Some(lua), Ok(id)) = (lua, id.parse::<i64>()) {
            let result = lua
                .globals()
                .get::<Function>("__sare_ref_free")
                .and_then(|free| free.call::<()>(id));
            if let Err(error) = result {
                report_error(shared, owner, error);
            }
        }
    }
}

pub fn tick(shared: &Shared) {
    free_unclaimed_refs(shared);
    flush_kvp(shared, false);
    let just_started = std::mem::take(&mut shared.borrow_mut().just_started);
    for name in just_started {
        dispatch(shared, "onServerResourceStart", 0, &[name.into()], false);
    }
    let now = shared.borrow().started.elapsed().as_millis() as i64;
    for (resource, lua) in started_states(shared) {
        let result = monitor::enter(shared, &resource, Cause::Timers, || {
            lua.globals()
                .get::<Function>("__sare_tick")
                .and_then(|tick| tick.call::<()>(now))
        });
        if let Err(error) = result {
            report_error(shared, &resource, error);
        }
    }
}

/// Give the network layer every change to server entities, and send players
/// with older games the entities of their routing bucket that they do not
/// have yet, and remove the ones that left their scope. Batches that
/// do not fit the outgoing queue are sent on a later frame.
pub fn replicate_entities(shared: &Shared) {
    use sa_net::entities::{ENTITIES_EVENT, ENTITY_DELETE_EVENT};
    let Some(session) = shared.borrow().session.clone() else {
        return;
    };
    for change in shared.borrow_mut().entities.take_changes() {
        match change {
            crate::entities::Change::Put(entity, place) => session.put_entity(*entity, place),
            crate::entities::Change::Remove(handle) => session.remove_entity(handle),
        }
    }
    let players: BTreeSet<u32> = shared
        .borrow()
        .peers
        .iter()
        .map(|p| p.id)
        .filter(|id| !session.replicates_to(*id))
        .collect();
    shared.borrow_mut().entities.retain_players(&players);
    for player in players {
        let bucket = session.routing_bucket(player);
        let update = shared.borrow().entities.pending(player, bucket);
        if update.is_empty() {
            continue;
        }
        let deletes_sent = update.deletes.is_empty()
            || session
                .trigger(
                    Some(player),
                    ENTITY_DELETE_EVENT,
                    &Json::Array(vec![Json::from(update.deletes.clone())]).to_string(),
                )
                .is_ok();
        let mut sent = 0;
        for batch in &update.upserts {
            let payload = serde_json::to_string(&(batch,)).unwrap_or_default();
            if session
                .trigger(Some(player), ENTITIES_EVENT, &payload)
                .is_err()
            {
                break;
            }
            sent += 1;
        }
        shared
            .borrow_mut()
            .entities
            .confirm(player, &update, sent, deletes_sent);
    }
}

pub fn flush_kvp(shared: &Shared, force: bool) {
    let errors = {
        let mut state = shared.borrow_mut();
        let mut lines = state.kvp.take_warnings();
        lines.extend(state.kvp.flush(force));
        lines
    };
    for error in errors {
        out(shared, error);
    }
}

/// Runs `f` on the server database, opening it on first use.
pub fn with_db<T>(
    shared: &Shared,
    f: impl FnOnce(&rusqlite::Connection) -> Result<T>,
) -> Result<T> {
    let (result, warnings) = {
        let mut state = shared.borrow_mut();
        let file = state.convar("sare_db_file").map(str::to_string);
        let mysql = state.convar("mysql_connection_string").map(str::to_string);
        let result = state.db.open(file.as_deref(), mysql.as_deref()).and_then(f);
        (result, state.db.take_warnings())
    };
    for warning in warnings {
        out(shared, warning);
    }
    result
}

/// Run a script command; returns false when no resource registered it.
pub fn run_command(shared: &Shared, name: &str, source: u32, args: &[String], raw: &str) -> bool {
    let (resource, lua) = {
        let state = shared.borrow();
        let Some(command) = state.commands.get(name) else {
            return false;
        };
        let Some(lua) = state
            .resources
            .get(&command.resource)
            .and_then(|r| r.lua.clone())
        else {
            return false;
        };
        (command.resource.clone(), lua)
    };
    let result = monitor::enter(shared, &resource, Cause::Command(name), || {
        let handler: Function = lua.globals().get("__sare_command")?;
        let source = if source == 0 {
            Value::Integer(0)
        } else {
            Value::Integer(source as i64)
        };
        handler.call::<()>((name, source, args.to_vec(), raw))
    });
    if let Err(error) = result {
        report_error(shared, &resource, error);
    }
    true
}

pub fn refresh(shared: &Shared) -> Result<usize> {
    let dir = shared.borrow().resources_dir.clone();
    let found = manifest::discover(&dir)?;
    let mut state = shared.borrow_mut();
    let mut added = 0;
    for (name, path) in found {
        let provides = provides(&path);
        if let Some(existing) = state.resources.get_mut(&name) {
            existing.path = path;
            if !existing.started {
                existing.provides = provides;
            }
        } else {
            added += 1;
            state.resources.insert(
                name,
                Resource {
                    path,
                    manifest: Manifest::default(),
                    started: false,
                    lua: None,
                    provides,
                    listens: BTreeSet::new(),
                },
            );
        }
    }
    Ok(added)
}
fn provides(folder: &std::path::Path) -> Vec<String> {
    manifest::read(folder)
        .map(|m| m.values("provide").map(str::to_string).collect())
        .unwrap_or_default()
}

/// A resource name, or the resource that `provide`s it (a started one first),
/// as FiveM resolves `provide 'qb-core'` for dependencies and exports.
pub fn resolve(shared: &Shared, name: &str) -> Option<String> {
    let state = shared.borrow();
    if state.resources.contains_key(name) {
        return Some(name.to_string());
    }
    let providers = || {
        state
            .resources
            .iter()
            .filter(|(_, r)| r.provides.iter().any(|p| p == name))
    };
    providers()
        .find(|(_, r)| r.started)
        .or_else(|| providers().next())
        .map(|(n, _)| n.clone())
}

pub fn start(shared: &Shared, name: &str) -> Result<()> {
    start_depth(shared, name, 0)
}
/// Starts `name` and remembers why if that goes wrong.
fn start_depth(shared: &Shared, name: &str, depth: usize) -> Result<()> {
    let result = start_one(shared, name, depth);
    if let Err(error) = &result {
        let text = format!("{error:#}");
        shared.borrow_mut().start_errors.insert(name.into(), text);
    }
    result
}
fn start_one(shared: &Shared, name: &str, depth: usize) -> Result<()> {
    anyhow::ensure!(depth < 16, "dependency chain too deep at {name}");
    let path = {
        let state = shared.borrow();
        let Some(resource) = state.resources.get(name) else {
            bail!("Couldn't find resource {name}.");
        };
        if resource.started {
            return Ok(());
        }
        resource.path.clone()
    };
    shared.borrow_mut().start_errors.remove(name);
    let manifest = manifest::read(&path)?;
    if manifest.native_assets && shared.borrow().assets_locked {
        bail!("{name} has native assets; clients receive assets at server start. Add `ensure {name}` to server.cfg and restart the server.");
    }
    for dependency in manifest.values("dependency") {
        if let Some(constraint) = dependency.strip_prefix('/') {
            check_constraint(name, constraint)?;
            continue;
        }
        let Some(target) = resolve(shared, dependency) else {
            bail!("{name} needs the resource {dependency}, which is not in resources/ (no resource is named or provides it).");
        };
        start_depth(shared, &target, depth + 1)
            .with_context(|| format!("{name} depends on {dependency}, which could not start"))?;
    }
    // Database tables first, so scripts can use them as soon as they load.
    if path.join("migrations").is_dir() {
        let applied = with_db(shared, |conn| crate::db::Db::migrate(conn, name, &path))
            .with_context(|| format!("{name}: database migrations failed, resource not started"))?;
        for file in applied {
            out(shared, format!("{name}: applied database migration {file}"));
        }
    }
    let scripts: Vec<String> = manifest
        .values("shared_script")
        .chain(manifest.values("server_script"))
        .map(str::to_string)
        .collect();
    let client_scripts = manifest.values("client_script").count();
    let lua = if scripts.is_empty() {
        None
    } else {
        Some(crate::natives::create_state(shared, name)?)
    };
    {
        let mut state = shared.borrow_mut();
        let resource = state.resources.get_mut(name).unwrap();
        resource.provides = manifest.values("provide").map(str::to_string).collect();
        resource.manifest = manifest;
        resource.started = true;
        resource.lua = lua.clone();
        state.monitor.forget(name);
    }
    let mut failed = 0;
    if let Some(lua) = &lua {
        for pattern in scripts {
            let (owner, folder, pattern) = script_source(shared, name, &path, &pattern)?;
            let files = manifest::expand(&folder, &pattern)?;
            if files.is_empty() {
                out_for(shared, name, format!("{name}: no file matches {pattern}."));
            }
            for file in files {
                if file.extension().is_some_and(|e| e == "js") {
                    let file = relative(&folder, &file);
                    out_for(shared, name, format!("{name}: {file} is JavaScript, which SARE's server does not run; the rest of {name} starts without it."));
                    continue;
                }
                let source = std::fs::read_to_string(&file)
                    .with_context(|| format!("Cannot read {}", file.display()))?;
                let chunk_name = format!("@@{owner}/{}", relative(&folder, &file));
                // FiveM's CfxLua syntax (`hash`, +=, ?.) becomes plain Lua;
                // on a translation error Lua reports the original syntax error.
                let source = sa_lua::cfxlua::translate(&source).unwrap_or(source);
                let cause = Cause::Start(&chunk_name[2..]);
                let loaded = monitor::enter(shared, name, cause, || {
                    lua.load(&source)
                        .set_name(chunk_name.as_str())
                        .into_function()
                        .and_then(|chunk| sa_lua::run_script(lua, chunk))
                });
                if let Err(error) = loaded {
                    report_error(shared, name, error);
                    failed += 1;
                }
            }
        }
    }
    if let Err(error) = publish_web(shared, name, &path) {
        out(shared, format!("{name}: web page not sent: {error:#}"));
    }
    if client_scripts > 0 {
        if let Err(error) = publish_client(shared, name, &path) {
            out(
                shared,
                format!("{name}: client scripts not sent: {error:#}"),
            );
        }
    } else {
        // Games know that it runs, and its version.
        let version = {
            let state = shared.borrow();
            let manifest = &state.resources[name].manifest;
            let version = manifest.values("version").next();
            version.unwrap_or("").to_string()
        };
        set_bag(
            shared,
            sa_lua::client::RESOURCES,
            name,
            version.into(),
            true,
        );
    }
    if failed > 0 {
        let text = format!("{failed} script file(s) failed to load");
        shared.borrow_mut().start_errors.insert(name.into(), text);
        out_for(
            shared,
            name,
            format!("Started resource {name}, but {failed} script file(s) failed to load (errors above); it may not work."),
        );
    } else {
        out_for(shared, name, format!("Started resource {name}"));
    }
    let args = [Json::String(name.into())];
    dispatch(shared, "onResourceStart", 0, &args, false);
    // As in FiveM, this one waits a tick: resources that server.cfg starts
    // later hear about this one too.
    shared.borrow_mut().just_started.push(name.into());
    Ok(())
}

/// `dependency '/sare:0.63'`: the resource needs that SARE version or a newer
/// one. Constraints of FiveM (`/server:5181`, `/onesync`) say nothing about
/// SARE and are skipped.
pub fn check_constraint(name: &str, constraint: &str) -> Result<()> {
    let Some(wanted) = constraint.strip_prefix("sare:") else {
        return Ok(());
    };
    let version = |text: &str| -> Option<Vec<u32>> {
        let parts: Option<Vec<u32>> = text.trim().split('.').map(|p| p.parse().ok()).collect();
        parts.filter(|p| p.len() <= 3).map(|mut p| {
            p.resize(3, 0);
            p
        })
    };
    let here = env!("CARGO_PKG_VERSION");
    let needed = version(wanted).with_context(|| {
        format!("{name}: '/{constraint}' is not a version; write it like '/sare:0.62'")
    })?;
    if version(here).is_some_and(|have| have < needed) {
        bail!("{name} needs SARE {wanted} or newer; this server is {here}. Update the server.");
    }
    Ok(())
}

/// Started resources whose `dependency` names `name` or something it
/// `provide`s.
pub fn dependents(shared: &Shared, name: &str) -> Vec<String> {
    let started: Vec<(String, Vec<String>)> = {
        let state = shared.borrow();
        state
            .resources
            .iter()
            .filter(|(other, r)| r.started && other.as_str() != name)
            .map(|(other, r)| {
                let wants = r.manifest.values("dependency").map(str::to_string);
                (other.clone(), wants.collect())
            })
            .collect()
    };
    let provides = shared
        .borrow()
        .resources
        .get(name)
        .map(|r| r.provides.clone())
        .unwrap_or_default();
    started
        .into_iter()
        .filter(|(_, wants)| {
            wants.iter().any(|d| {
                d == name || provides.contains(d) || resolve(shared, d).as_deref() == Some(name)
            })
        })
        .map(|(other, _)| other)
        .collect()
}

/// Stop `name` and, first, every started resource that depends on it, as
/// FiveM does: a dependent left running would keep stale exports and
/// function references. Returns the dependents in the order they stopped.
pub fn stop_tree(shared: &Shared, name: &str) -> Result<Vec<String>> {
    /// (dependent, the resource it depends on), dependents of dependents first.
    fn collect(shared: &Shared, name: &str, order: &mut Vec<(String, String)>, depth: usize) {
        if depth > 16 {
            return;
        }
        for dependent in dependents(shared, name) {
            if !order.iter().any(|(d, _)| *d == dependent) {
                collect(shared, &dependent, order, depth + 1);
                if !order.iter().any(|(d, _)| *d == dependent) {
                    order.push((dependent, name.to_string()));
                }
            }
        }
    }
    let mut order = Vec::new();
    collect(shared, name, &mut order, 0);
    for (other, _) in &order {
        check_stoppable(shared, other)?;
    }
    check_stoppable(shared, name)?;
    for (dependent, parent) in &order {
        out(
            shared,
            format!("{dependent} depends on {parent}; stopping it too."),
        );
        stop_one(shared, dependent)?;
    }
    stop_one(shared, name)?;
    Ok(order.into_iter().map(|(d, _)| d).collect())
}
fn check_stoppable(shared: &Shared, name: &str) -> Result<()> {
    let state = shared.borrow();
    let Some(resource) = state.resources.get(name) else {
        bail!("Couldn't find resource {name}.");
    };
    if resource.started && resource.manifest.native_assets && state.assets_locked {
        bail!("{name} has native assets that clients loaded at join; remove it from server.cfg and restart the server.");
    }
    Ok(())
}

pub fn stop(shared: &Shared, name: &str) -> Result<()> {
    stop_tree(shared, name).map(|_| ())
}
fn stop_one(shared: &Shared, name: &str) -> Result<()> {
    check_stoppable(shared, name)?;
    if !shared.borrow().resources[name].started {
        return Ok(());
    }
    let args = [Json::String(name.into())];
    dispatch(shared, "onResourceStop", 0, &args, false);
    dispatch(shared, "onServerResourceStop", 0, &args, false);
    unpublish_client(shared, name);
    set_bag(shared, sa_lua::client::RESOURCES, name, Json::Null, false);
    let mut state = shared.borrow_mut();
    let resource = state.resources.get_mut(name).unwrap();
    resource.started = false;
    resource.lua = None;
    resource.listens.clear();
    state.commands.retain(|_, c| c.resource != name);
    state.exports.retain(|(r, _)| r != name);
    state.http.forget(name);
    state
        .refs
        .retain(|key, _| key.rsplit_once(':').map(|(owner, _)| owner) != Some(name));
    let owned: Vec<u32> = state
        .entities
        .all(sa_net::entities::EntityKind::Vehicle)
        .into_iter()
        .filter(|h| state.entities.get(*h).is_some_and(|e| e.resource == name))
        .collect();
    drop(state);
    for handle in owned {
        crate::vehicles::revoke(shared, handle);
    }
    let mut state = shared.borrow_mut();
    // Entities a resource created leave with it, as in FiveM.
    for handle in state.entities.delete_owned_by(name) {
        state.forget_bag(&format!("entity:{handle}"));
    }
    drop(state);
    out(shared, format!("Stopping resource {name}"));
    Ok(())
}

/// Where a manifest script entry lives: `@other/file.lua` names another
/// resource's file, as `@ox_lib/init.lua` and `@oxmysql/lib/MySQL.lua` expect.
fn script_source(
    shared: &Shared,
    name: &str,
    path: &Path,
    pattern: &str,
) -> Result<(String, PathBuf, String)> {
    match pattern.strip_prefix('@') {
        Some(include) => {
            let Some((other, file)) = include.split_once('/') else {
                bail!("{name}: invalid script include {pattern}");
            };
            let other = resolve(shared, other)
                .with_context(|| format!("{name}: missing resource for {pattern}"))?;
            let folder = shared.borrow().resources[&other].path.clone();
            Ok((other, folder, file.to_string()))
        }
        None => Ok((name.to_string(), path.to_path_buf(), pattern.to_string())),
    }
}
fn relative(folder: &Path, file: &Path) -> String {
    file.strip_prefix(folder)
        .unwrap_or(file)
        .to_string_lossy()
        .replace('\\', "/")
}

/// Text files a client script may read with `LoadResourceFile`.
const CLIENT_TEXT: &[&str] = &[
    "lua", "json", "txt", "cfg", "md", "csv", "xml", "meta", "html",
];

/// Send the resource's `shared_script` and `client_script` files (and text
/// `files`) to players: shared first, then client, as FiveM loads them.
fn publish_client(shared: &Shared, name: &str, path: &Path) -> Result<()> {
    let manifest = shared.borrow().resources[name].manifest.clone();
    let mut bundle = sa_lua::bundle::Bundle {
        resource: name.to_string(),
        provides: shared.borrow().resources[name].provides.clone(),
        // Which files the server runs is not the players' business.
        metadata: (manifest.entries.iter())
            .filter(|(key, _)| !key.ends_with("script") && key != "file" && key != "dependency")
            .cloned()
            .collect(),
        ..Default::default()
    };
    let scripts: Vec<String> = manifest
        .values("shared_script")
        .chain(manifest.values("client_script"))
        .map(str::to_string)
        .collect();
    for pattern in scripts {
        let (owner, folder, pattern) = script_source(shared, name, path, &pattern)?;
        for file in manifest::expand(&folder, &pattern)? {
            let key = if owner == name {
                relative(&folder, &file)
            } else {
                format!("@{owner}/{}", relative(&folder, &file))
            };
            if !bundle.files.contains_key(&key) {
                let source = std::fs::read_to_string(&file)
                    .with_context(|| format!("Cannot read {}", file.display()))?;
                bundle.files.insert(key.clone(), source);
            }
            if !bundle.scripts.contains(&key) {
                bundle.scripts.push(key);
            }
        }
    }
    for pattern in manifest.values("file") {
        for file in manifest::expand(path, pattern).unwrap_or_default() {
            let text = file
                .extension()
                .and_then(|e| e.to_str())
                .is_some_and(|e| CLIENT_TEXT.contains(&e.to_ascii_lowercase().as_str()));
            if text {
                if let Ok(source) = std::fs::read_to_string(&file) {
                    bundle.files.entry(relative(path, &file)).or_insert(source);
                }
            }
        }
    }
    bundle.validate().map_err(anyhow::Error::msg)?;
    let Some(session) = shared.borrow().session.clone() else {
        return Ok(());
    };
    let sha = session.publish_script(name, bundle.to_bytes())?;
    // Only players who have the earlier ones: somebody who is joining right
    // now would start this one without the resources it includes. They get
    // all of them in order from `announce_client_bundles`.
    let players: Vec<u32> = {
        let mut state = shared.borrow_mut();
        state.client_bundles.retain(|(r, _)| r != name);
        state.client_bundles.push((name.to_string(), sha.clone()));
        state.joined.keys().copied().collect()
    };
    for player in players {
        let args = [Json::from(name), Json::from(sha.as_str())];
        crate::natives::send_client(shared, Some(player), "__sare:resource", &args);
    }
    Ok(())
}
/// The resource's own web page with the files its manifest lists, for the
/// browser that the game draws over itself.
fn publish_web(shared: &Shared, name: &str, path: &Path) -> Result<()> {
    let manifest = shared.borrow().resources[name].manifest.clone();
    let Some(page) = manifest.values("ui_page").next() else {
        return Ok(());
    };
    if page.contains("://") {
        bail!("ui_page {page} is on the internet; put the page's files in the resource");
    }
    let page = page.trim_start_matches("./");
    let mut files = BTreeMap::new();
    for pattern in std::iter::once(page).chain(manifest.values("file")) {
        let found = match manifest::expand(path, pattern) {
            Ok(found) => found,
            Err(error) if pattern == page => return Err(error),
            Err(_) => continue,
        };
        for file in found {
            let key = relative(path, &file);
            if let std::collections::btree_map::Entry::Vacant(entry) = files.entry(key) {
                let bytes = std::fs::read(&file)
                    .with_context(|| format!("Cannot read {}", file.display()))?;
                entry.insert(bytes);
            }
        }
    }
    // First, so that a resource with too many files still has its page.
    let first = files.remove(page).map(|bytes| (page.to_string(), bytes));
    let (parts, left_out) = sa_lua::web::pack(first.into_iter().chain(files).collect());
    if !left_out.is_empty() {
        out(
            shared,
            format!(
                "{name}: WARNING: {} file(s) of its web page are not sent to players, the first is {}. A file can be 8 MB and a page 64 MB.",
                left_out.len(),
                left_out[0]
            ),
        );
    }
    let Some(session) = shared.borrow().session.clone() else {
        return Ok(());
    };
    let parts = (parts.into_iter().enumerate())
        .map(|(i, part)| session.publish_script(&format!("{name}#web{i}"), part))
        .collect::<std::io::Result<Vec<_>>>()?;
    let page = sa_lua::web::Page {
        resource: name.into(),
        page: page.into(),
        parts,
    };
    let players: Vec<u32> = shared.borrow().joined.keys().copied().collect();
    for player in players {
        announce_web(shared, player, &page);
    }
    (shared.borrow_mut().web_pages).insert(name.into(), page);
    Ok(())
}
fn announce_web(shared: &Shared, player: u32, page: &sa_lua::web::Page) {
    let args = [
        Json::from(page.resource.as_str()),
        Json::from(page.page.as_str()),
        Json::from(page.parts.clone()),
    ];
    crate::natives::send_client(shared, Some(player), "__sare:web", &args);
}
fn unpublish_client(shared: &Shared, name: &str) {
    let (session, published, page) = {
        let mut state = shared.borrow_mut();
        let before = state.client_bundles.len();
        state.client_bundles.retain(|(r, _)| r != name);
        let published = state.client_bundles.len() != before;
        let page = state.web_pages.remove(name);
        (state.session.clone(), published, page)
    };
    if let (Some(session), true) = (session, published || page.is_some()) {
        session.unpublish_script(name);
        for i in 0..page.map_or(0, |page| page.parts.len()) {
            session.unpublish_script(&format!("{name}#web{i}"));
        }
        crate::natives::send_client(shared, None, "__sare:resourceStop", &[Json::from(name)]);
    }
}
/// A joining player gets every running resource's client scripts.
pub fn announce_client_bundles(shared: &Shared, player: u32) {
    let pages = shared.borrow().web_pages.clone();
    for page in pages.values() {
        announce_web(shared, player, page);
    }
    let bundles = shared.borrow().client_bundles.clone();
    for (name, sha) in bundles {
        crate::natives::send_client(
            shared,
            Some(player),
            "__sare:resource",
            &[Json::from(name), Json::from(sha)],
        );
    }
}

/// `ensure [category]`: every resource inside that bracket folder, sorted.
/// Native-only resources (no fxmanifest) join only when their manifest says
/// `"enabled": true`, so disabled demos stay off.
pub fn category_members(shared: &Shared, category: &str) -> Vec<String> {
    let state = shared.borrow();
    state
        .resources
        .iter()
        .filter(|(_, r)| {
            r.path
                .strip_prefix(&state.resources_dir)
                .is_ok_and(|p| p.components().any(|c| c.as_os_str() == category))
        })
        .filter(|(_, r)| {
            if r.path.join("fxmanifest.lua").is_file() || r.path.join("__resource.lua").is_file() {
                return true;
            }
            ["mod.json", "resource.json"].iter().any(|file| {
                std::fs::read(r.path.join(file))
                    .ok()
                    .and_then(|b| serde_json::from_slice::<Json>(&b).ok())
                    .is_some_and(|m| m["enabled"] == Json::Bool(true))
            })
        })
        .map(|(name, _)| name.clone())
        .collect()
}
pub fn is_category(name: &str) -> bool {
    name.len() > 2 && name.starts_with('[') && name.ends_with(']')
}
