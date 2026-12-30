//! Client resources: Lua from the server, run in a sandbox on the player's
//! machine. Each resource gets its own Lua state with only `table`, `string`,
//! `math`, `utf8`, `coroutine` and a read-only `os` subset: no files, no
//! processes, no `debug`, no binary chunks. Memory is capped per resource and
//! a call into Lua that runs too long is aborted.
//!
//! The game feeds a [`View`] each frame and applies the [`Output`]s; scripts
//! reach the game only through the natives defined here.
use crate::{
    bundle::{valid_resource_name, Bundle},
    cfxlua,
    ui::{Owner, Ui},
    web,
};
use mlua::{
    serde::SerializeOptions, Function, HookTriggers, Lua, LuaOptions, LuaSerdeExt, StdLib, Table,
    Value, VmState,
};
use serde_json::{json, Value as Json};
use std::{
    cell::{Cell, RefCell},
    collections::{BTreeMap, BTreeSet},
    rc::Rc,
    time::{Duration, Instant},
};

mod clothes;
mod entities;
mod game;
mod keys;
mod locals;
mod vehicles;
mod voice;
pub use entities::{EntityView, NetworkView, INTERACT};
pub use game::{weapon_hash, Camera, Draw, GameView, Minimap, Ray, RayHit, Street, Wishes};
pub use keys::KeyMapping;
pub use locals::LocalActor;
pub use voice::{VoiceView, VoiceWish};

const MEMORY_LIMIT: usize = 64 * 1024 * 1024;
/// Longest a single call into Lua (a tick, an event, a command) may run.
const CALL_LIMIT: Duration = Duration::from_millis(250);
/// All files of a resource, once when it starts. A phone brings megabytes of
/// texts, and the game is still loading.
const START_LIMIT: Duration = Duration::from_secs(3);
/// How long after its start a resource may still say what it answers.
const EARLY_MS: i64 = 10_000;
const MAX_EARLY_CALLS: usize = 64;
/// The largest event, as `sa_net::MAX_LARGE_PAYLOAD`.
const MAX_EVENT: usize = 256 * 1024;
const MAX_OUTPUTS: usize = 256;
/// State bag of the resources that run on the server alone, with their
/// versions: `GetResourceState` and `GetResourceMetadata` know them.
pub const RESOURCES: &str = "sare:resources";
const MAX_RESOURCES: usize = 64;

#[derive(Clone, Debug, Default, PartialEq)]
pub struct PlayerView {
    pub id: u32,
    pub name: String,
    /// San Andreas world coordinates.
    pub position: [f32; 3],
    pub heading: f32,
    pub in_vehicle: bool,
    /// The car they drive: where, heading and metres a second.
    pub car: Option<([f32; 3], f32, f32)>,
    /// Whose car they are a passenger in, and on which seat, 1-3.
    pub ride: Option<(u32, u8)>,
}
/// What scripts can read about the game this frame.
#[derive(Clone, Debug, Default)]
pub struct View {
    pub local_id: u32,
    /// Everyone in the session, the local player included.
    pub players: Vec<PlayerView>,
    /// The server's entities near the player.
    pub entities: Vec<EntityView>,
    pub network: NetworkView,
    /// Keys held down, by FiveM key name; empty while a menu or the chat is open.
    pub keys: Vec<&'static str>,
    pub game: GameView,
    /// Where the rays of [`Wishes::rays`] met the world.
    pub rays: Vec<(u32, Option<RayHit>)>,
    pub voice: VoiceView,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Output {
    /// Send to the server as a script event (`payload` is a JSON array).
    ServerEvent {
        name: String,
        payload: String,
    },
    /// Get out of the car they drive.
    LeaveVehicle,
    /// The health of the car they drive, 0-1000. A full one has no dents.
    VehicleHealth(f32),
    /// Move the local player (SA world coordinates).
    Teleport([f32; 3]),
    Heading(f32),
    /// Put the cursor there, 0-1 across and down, once it shows.
    Cursor([f32; 2]),
    /// The player's mark on the map; `None` takes it away.
    Waypoint(Option<[f32; 2]>),
    /// A line for the F8 console.
    Console(String),
    /// A script's own `chat:addMessage` and the like (`payload` is a JSON array).
    Chat {
        name: String,
        payload: String,
    },
    /// For the web view that draws the pages of resources.
    Web(web::Order),
}

/// A map marker a client script placed (`AddBlipForCoord`).
#[derive(Clone, Debug, PartialEq)]
pub struct Blip {
    pub handle: i64,
    /// San Andreas world coordinates.
    pub position: [f32; 3],
    /// FiveM blip colour index.
    pub colour: i64,
    pub sprite: i64,
    pub label: Option<String>,
    /// Show the GPS route to it.
    pub route: bool,
    /// Only on the radar when it is in range (no arrow at the edge).
    pub short_range: bool,
    /// An area in metres around it (`AddBlipForRadius`); 0 for a plain mark.
    pub radius: f32,
}
const MAX_BLIPS: usize = 256;

struct Resource {
    lua: Lua,
    /// `now_ms` when it started.
    since: i64,
    bundle: Rc<Bundle>,
    sha256: String,
}
struct WebCall {
    resource: String,
    name: String,
    data: Json,
    id: u64,
}
#[derive(Default)]
struct Shared {
    view: View,
    clothes: clothes::Clothes,
    /// Requests of pages that were ready before their resource's scripts.
    early_calls: Vec<WebCall>,
    /// `view.keys` of the frame before.
    last_keys: Vec<&'static str>,
    /// The vehicle the player sits in, or sat in last.
    last_vehicle: u32,
    now_ms: i64,
    outputs: Vec<Output>,
    ui: Ui,
    resources: BTreeMap<String, Resource>,
    /// Bundles that are here while their resources start one by one.
    arrived: Vec<Rc<Bundle>>,
    exports: BTreeSet<(String, String)>,
    commands: BTreeMap<String, String>,
    keys: keys::Keys,
    refs: BTreeMap<String, usize>,
    next_ref: u64,
    entities: entities::Entities,
    ref_checks: Vec<String>,
    invoking: Vec<String>,
    cancelled: bool,
    /// Blips by handle, with the resource that placed them.
    blips: BTreeMap<i64, (String, Blip)>,
    next_blip: i64,
    /// Name collected by Begin/AddTextComponent for EndTextCommandSetBlipName.
    blip_text: String,
    /// Replicated state bags from the server: bag -> key -> value.
    bags: BTreeMap<String, BTreeMap<String, Json>>,
    web_focus: web::Focus,
    game: game::Game,
    voice: voice::Voice,
    locals: locals::Locals,
    vehicles: vehicles::Vehicles,
    kvp: crate::kvp::Store,
}
type SharedRef = Rc<RefCell<Shared>>;

/// `source` in a handler of an event from the server, as in FiveM. It is ''
/// for events of this game's own scripts.
const FROM_SERVER: u32 = 65535;

fn serialize() -> SerializeOptions {
    SerializeOptions::new()
        .serialize_none_to_null(false)
        .serialize_unit_to_null(false)
        .set_array_metatable(false)
}
/// A game asks the server to replicate a state bag value: bag, key, value.
pub const SET_BAG: &str = "__sare:setBag";
fn pack_to_json(_lua: &Lua, args: &Table) -> mlua::Result<Vec<Json>> {
    let n: Option<usize> = args.get("n")?;
    let n = n.unwrap_or(args.raw_len()).min(256);
    (1..=n)
        .map(|i| crate::json::to_message(&args.raw_get::<Value>(i)?))
        .collect()
}
fn json_to_pack(lua: &Lua, args: &[Json]) -> mlua::Result<Table> {
    let table = lua.create_table()?;
    for (i, value) in args.iter().enumerate() {
        table.raw_set(i + 1, lua.to_value_with(value, serialize())?)?;
    }
    table.raw_set("n", args.len())?;
    Ok(table)
}
fn push(shared: &SharedRef, output: Output) {
    let mut state = shared.borrow_mut();
    if state.outputs.len() < MAX_OUTPUTS {
        state.outputs.push(output);
    }
}
fn console(shared: &SharedRef, text: String) {
    push(shared, Output::Console(text));
}
fn states(shared: &SharedRef) -> Vec<(String, Lua)> {
    shared
        .borrow()
        .resources
        .iter()
        .map(|(n, r)| (n.clone(), r.lua.clone()))
        .collect()
}
/// Store a state bag value (`null` removes it) and call every resource's
/// change handlers. `false` when it already was like that.
fn store_bag(shared: &SharedRef, bag: &str, key: &str, value: &Json, replicated: bool) -> bool {
    {
        let mut state = shared.borrow_mut();
        let entries = state.bags.entry(bag.to_string()).or_default();
        let same = match entries.get(key) {
            Some(old) => old == value,
            None => value.is_null(),
        };
        if !same && value.is_null() {
            entries.remove(key);
        } else if !same {
            entries.insert(key.to_string(), value.clone());
        }
        if entries.is_empty() {
            state.bags.remove(bag);
        }
        if same {
            return false;
        }
    }
    for (resource, lua) in states(shared) {
        let result = (|| -> mlua::Result<()> {
            let Ok(handler) = lua.globals().get::<Function>("__sare_bag_change") else {
                return Ok(());
            };
            let value = lua.to_value_with(value, serialize())?;
            handler.call::<()>((bag, key, value, replicated))
        })();
        if let Err(error) = result {
            console(shared, format!("SCRIPT ERROR in {resource}: {error}"));
        }
    }
    true
}
fn player(shared: &SharedRef, id: &Value) -> Option<PlayerView> {
    let state = shared.borrow();
    let id = match id {
        Value::Integer(i) if *i == -1 => state.view.local_id,
        Value::Integer(i) => u32::try_from(*i).ok()?,
        Value::Number(n) => *n as u32,
        Value::String(s) => s.to_str().ok()?.trim().parse().ok()?,
        _ => return None,
    };
    state.view.players.iter().find(|p| p.id == id).cloned()
}

pub struct Host {
    shared: SharedRef,
    /// Announced bundles not loaded yet: SHA-256 -> resource.
    wanted: BTreeMap<String, String>,
    /// Every hash that was asked for from this server.
    asked: BTreeSet<String>,
    /// Downloaded bundles waiting for a resource they include to start first.
    ready: Vec<(String, Rc<Bundle>)>,
    requests: Vec<String>,
    deadline: Rc<Cell<Option<Instant>>>,
    started: Instant,
}
impl Default for Host {
    fn default() -> Self {
        Self::new()
    }
}

impl Host {
    pub fn new() -> Self {
        Self {
            shared: Rc::default(),
            wanted: BTreeMap::new(),
            asked: BTreeSet::new(),
            ready: Vec::new(),
            requests: Vec::new(),
            deadline: Rc::default(),
            started: Instant::now(),
        }
    }
    /// Where the scripts' `SetResourceKvp` values are kept, before they start.
    pub fn keep_data_in(&mut self, folder: std::path::PathBuf) {
        self.save_data(true);
        self.shared.borrow_mut().kvp = crate::kvp::Store::new(folder);
    }
    fn save_data(&self, now: bool) {
        let mut state = self.shared.borrow_mut();
        let mut lines = state.kvp.take_warnings();
        lines.extend(state.kvp.flush(now));
        drop(state);
        for line in lines {
            console(&self.shared, line);
        }
    }
    pub fn resources(&self) -> Vec<String> {
        self.shared.borrow().resources.keys().cloned().collect()
    }
    pub fn ui(&self) -> std::cell::Ref<'_, Ui> {
        std::cell::Ref::map(self.shared.borrow(), |s| &s.ui)
    }
    pub fn ui_mut(&self) -> std::cell::RefMut<'_, Ui> {
        std::cell::RefMut::map(self.shared.borrow_mut(), |s| &mut s.ui)
    }
    /// Map markers, oldest first.
    pub fn blips(&self) -> Vec<Blip> {
        let state = self.shared.borrow();
        state.blips.values().map(|(_, b)| b.clone()).collect()
    }
    pub fn now_ms(&self) -> i64 {
        self.shared.borrow().now_ms
    }
    /// Bundles to fetch from the server (`Session::request_script`).
    pub fn take_requests(&mut self) -> Vec<String> {
        std::mem::take(&mut self.requests)
    }
    pub fn take_outputs(&mut self) -> Vec<Output> {
        std::mem::take(&mut self.shared.borrow_mut().outputs)
    }

    /// Run `f` with the per-call time limit armed.
    fn guarded<T>(&self, f: impl FnOnce() -> T) -> T {
        self.guarded_for(CALL_LIMIT, f)
    }
    fn guarded_for<T>(&self, limit: Duration, f: impl FnOnce() -> T) -> T {
        let outer = self.deadline.get();
        if outer.is_none() {
            self.deadline.set(Some(Instant::now() + limit));
        }
        let result = f();
        self.deadline.set(outer);
        result
    }

    /// A server event. Returns false when nothing on the client handles it.
    pub fn handle_event(&mut self, name: &str, payload: &str) -> bool {
        let Ok(args) = serde_json::from_str::<Vec<Json>>(payload) else {
            return false;
        };
        let arg = |i: usize| args.get(i).cloned().unwrap_or(Json::Null);
        let now = self.shared.borrow().now_ms;
        match name {
            // Replicated state bags: [bag, key, value] or a list of them.
            "__sare:bag" => {
                if let (Some(bag), Some(key)) = (arg(0).as_str(), arg(1).as_str()) {
                    self.bag_changed(bag, key, arg(2));
                }
                return true;
            }
            "__sare:bags" => {
                for entry in args.iter().filter_map(Json::as_array).take(4096) {
                    if let (Some(bag), Some(key)) = (
                        entry.first().and_then(Json::as_str),
                        entry.get(1).and_then(Json::as_str),
                    ) {
                        self.bag_changed(bag, key, entry.get(2).cloned().unwrap_or(Json::Null));
                    }
                }
                return true;
            }
            "__sare:resource" => {
                let (Some(resource), Some(sha)) = (
                    arg(0).as_str().map(str::to_string),
                    arg(1).as_str().map(str::to_string),
                ) else {
                    return true;
                };
                let valid_sha = sha.len() == 64 && sha.bytes().all(|b| b.is_ascii_hexdigit());
                let running = self
                    .shared
                    .borrow()
                    .resources
                    .get(&resource)
                    .is_some_and(|r| r.sha256 == sha);
                // A repeated announcement (a start broadcast racing the
                // join announcement) must not download the bundle twice.
                let requested = self.wanted.get(&sha) == Some(&resource);
                if valid_resource_name(&resource) && valid_sha && !running && !requested {
                    self.wanted.retain(|_, r| r != &resource);
                    self.wanted.insert(sha.clone(), resource);
                    self.asked.insert(sha.clone());
                    self.requests.push(sha);
                }
            }
            // Before the resource itself: the page its scripts will talk to.
            "__sare:web" => {
                if let Some(page) = web::Page::parse(&args) {
                    push(&self.shared, Output::Web(web::Order::Open(page)));
                }
            }
            "__sare:resourceStop" => {
                if let Some(resource) = arg(0).as_str() {
                    let close = web::Order::Close(resource.into());
                    push(&self.shared, Output::Web(close));
                    self.wanted.retain(|_, r| r != resource);
                    self.ready.retain(|(_, b)| b.resource != resource);
                    self.stop(resource);
                    // The others may have waited for this one alone.
                    if let Err(error) = self.start_when_all_here() {
                        console(&self.shared, error);
                    }
                }
            }
            // The server refused `NetworkRequestControlOfEntity` or a use.
            "__sare:entityRefused" => self.dispatch_local(&["sare:entityRefused"], &args),
            "__sare:freeze" => {
                let mut state = self.shared.borrow_mut();
                state.game.freeze("", arg(0) == true);
            }
            "sare:ui:notify" => self.ui_mut().notify(&arg(0), now),
            "sare:ui:context" => {
                self.ui_mut().context = Ui::parse_context(&arg(0), Owner::Server);
            }
            "sare:ui:hideContext" => {
                let mut ui = self.ui_mut();
                if ui
                    .context
                    .as_ref()
                    .is_some_and(|c| c.owner == Owner::Server)
                {
                    ui.context = None;
                }
            }
            "sare:ui:text" => {
                let text = arg(0).as_str().map(|t| crate::ui::text(&json!(t)));
                self.ui_mut().set_text(Owner::Server, text);
            }
            "sare:ui:dialog" => {
                let token = arg(0).as_i64().unwrap_or(0);
                let dialog = Ui::parse_dialog(&arg(1), &arg(2), Owner::Server, token);
                self.replace_dialog(dialog);
            }
            "sare:ui:progress" => {
                let token = arg(0).as_i64().unwrap_or(0);
                let data = arg(1);
                self.replace_progress(Some(crate::ui::Progress {
                    label: crate::ui::text(&data["label"]),
                    started_ms: now,
                    duration_ms: data["duration"]
                        .as_i64()
                        .unwrap_or(1000)
                        .clamp(100, 120_000),
                    owner: Owner::Server,
                    token,
                }));
            }
            _ => {
                let states = states(&self.shared);
                if states.is_empty() {
                    return false;
                }
                self.guarded(|| {
                    for (resource, lua) in &states {
                        let result = (|| -> mlua::Result<()> {
                            let handler: Function = lua.globals().get("__sare_event")?;
                            handler.call::<Value>((
                                name,
                                FROM_SERVER,
                                json_to_pack(lua, &args)?,
                                true,
                            ))?;
                            Ok(())
                        })();
                        if let Err(error) = result {
                            console(&self.shared, format!("SCRIPT ERROR in {resource}: {error}"));
                        }
                    }
                });
            }
        }
        true
    }

    /// A downloaded bundle announced with `__sare:resource`. Resources start
    /// when all that were announced are here, in that order: one may read the
    /// files of another that starts later. One that includes `@other/...`
    /// starts after `other`.
    pub fn load(&mut self, sha256: &str, bytes: &[u8]) -> Result<(), String> {
        let Some(name) = self.wanted.remove(sha256) else {
            // One that a quick restart asked for twice, or that was on its way
            // when its resource stopped, is not an error.
            if self.asked.contains(sha256) {
                return Ok(());
            }
            return Err("bundle was not announced".into());
        };
        let bundle = Bundle::from_bytes(bytes).and_then(|bundle| {
            if bundle.resource == name {
                return Ok(bundle);
            }
            Err(format!(
                "bundle for {} announced as {name}",
                bundle.resource
            ))
        });
        // The others start without one that is broken.
        let broken = match bundle {
            Ok(bundle) => {
                self.ready.retain(|(_, b)| b.resource != name);
                self.ready.push((sha256.to_string(), Rc::new(bundle)));
                Ok(())
            }
            Err(error) => Err(error),
        };
        broken.and(self.start_when_all_here())
    }
    fn start_when_all_here(&mut self) -> Result<(), String> {
        if !self.wanted.is_empty() {
            return Ok(());
        }
        let here = self.ready.iter().map(|(_, b)| b.clone()).collect();
        self.shared.borrow_mut().arrived = here;
        let result = self.start_ready();
        self.shared.borrow_mut().arrived.clear();
        result
    }
    fn start_ready(&mut self) -> Result<(), String> {
        let mut result = Ok(());
        loop {
            let waiting = |other: &str, this: &str| {
                other != this && self.ready.iter().any(|(_, b)| b.resource == other)
            };
            let next = self.ready.iter().position(|(_, bundle)| {
                !bundle.scripts.iter().any(|path| {
                    path.strip_prefix('@')
                        .and_then(|p| p.split_once('/'))
                        .is_some_and(|(other, _)| waiting(other, &bundle.resource))
                })
            });
            // Includes that wait on each other: start in arrival order.
            let index = match next {
                Some(index) => index,
                None if self.ready.is_empty() => return result,
                None => 0,
            };
            let (sha256, bundle) = self.ready.remove(index);
            if let Err(error) = self.start(&sha256, bundle) {
                result = Err(error);
            }
        }
    }
    fn start(&mut self, sha256: &str, bundle: Rc<Bundle>) -> Result<(), String> {
        let name = bundle.resource.clone();
        if self.shared.borrow().resources.len() >= MAX_RESOURCES {
            return Err("too many client resources".into());
        }
        self.stop(&name);
        let lua = create_state(&self.shared, &name, &self.deadline).map_err(|e| e.to_string())?;
        let since = self.shared.borrow().now_ms;
        self.shared.borrow_mut().resources.insert(
            name.clone(),
            Resource {
                lua: lua.clone(),
                since,
                bundle: bundle.clone(),
                sha256: sha256.to_string(),
            },
        );
        self.guarded_for(START_LIMIT, || {
            for path in &bundle.scripts {
                let source = cfxlua::translate(&bundle.files[path])
                    .unwrap_or_else(|_| bundle.files[path].clone());
                let chunk = match path.strip_prefix('@') {
                    Some(other) => format!("@@{other}"),
                    None => format!("@@{name}/{path}"),
                };
                if let Err(error) = lua
                    .load(&source)
                    .set_name(chunk)
                    .set_mode(mlua::chunk::ChunkMode::Text)
                    .into_function()
                    .and_then(|chunk| crate::run_script(&lua, chunk))
                {
                    console(&self.shared, format!("SCRIPT ERROR in {name}: {error}"));
                }
            }
        });
        console(&self.shared, format!("Started client resource {name}"));
        self.dispatch_local(
            &["onClientResourceStart", "onResourceStart"],
            &[json!(name)],
        );
        Ok(())
    }

    pub fn stop(&mut self, name: &str) {
        if !self.shared.borrow().resources.contains_key(name) {
            return;
        }
        self.dispatch_local(&["onClientResourceStop", "onResourceStop"], &[json!(name)]);
        let mut state = self.shared.borrow_mut();
        state.resources.remove(name);
        state.exports.retain(|(r, _)| r != name);
        state.commands.retain(|_, r| r != name);
        state.forget_keys(name);
        state
            .refs
            .retain(|key, _| key.rsplit_once(':').map(|(o, _)| o) != Some(name));
        // Menus, dialogs, progress bars, text and blips it left go with it.
        state.ui.clear_owner(&Owner::Resource(name.to_string()));
        state.blips.retain(|_, (owner, _)| owner != name);
        state.web_focus.set(name, false, false);
        state.game.forget(name);
        state.voice.forget(name);
        state.locals.forget(name);
    }
    /// Disconnecting: stop every client resource and clear the UI.
    pub fn stop_all(&mut self) {
        for name in self.resources() {
            self.stop(&name);
        }
        self.wanted.clear();
        self.asked.clear();
        self.ready.clear();
        self.requests.clear();
        self.save_data(true);
        let mut state = self.shared.borrow_mut();
        state.ui = Ui::default();
        state.blips.clear();
        state.bags.clear();
        state.entities = Default::default();
        state.view = View::default();
        state.last_vehicle = 0;
        state.web_focus = Default::default();
        state.early_calls.clear();
        state.game = Default::default();
        state.voice = Default::default();
        state.vehicles = Default::default();
        state.kvp = Default::default();
    }
    /// Which page has the mouse and keyboard.
    pub fn web_focus(&self) -> web::Focus {
        self.shared.borrow().web_focus.clone()
    }
    /// The player took the mouse back from a page that would not let go.
    pub fn drop_web_focus(&mut self) {
        self.shared.borrow_mut().web_focus = Default::default();
    }
    /// A page asked its resource for something (`RegisterNUICallback`). The
    /// answer comes as `web::Order::Reply`, at once when nobody listens.
    pub fn web_call(&mut self, resource: &str, name: &str, data: &Json, id: u64) {
        let running = {
            let state = self.shared.borrow();
            // Browsers write the names in addresses in lower case.
            let mut all = state.resources.iter();
            all.find(|(name, _)| name.eq_ignore_ascii_case(resource))
                .map(|(_, r)| (r.lua.clone(), state.now_ms - r.since))
        };
        // A page can be ready before the scripts, and says so only once.
        let mut early = running.as_ref().is_none_or(|(_, age)| *age < EARLY_MS);
        let heard = running.is_some_and(|(lua, _)| {
            let result = self.guarded(|| {
                let call: Function = lua.globals().get("__sare_web_call")?;
                call.call::<bool>((name, lua.to_value_with(data, serialize())?, id))
            });
            result.unwrap_or_else(|error| {
                early = false;
                console(&self.shared, format!("SCRIPT ERROR in {resource}: {error}"));
                false
            })
        });
        if heard {
            return;
        }
        let mut state = self.shared.borrow_mut();
        if early && state.early_calls.len() < MAX_EARLY_CALLS {
            state.early_calls.push(WebCall {
                resource: resource.into(),
                name: name.into(),
                data: data.clone(),
                id,
            });
            return;
        }
        drop(state);
        let json = "null".into();
        push(&self.shared, Output::Web(web::Order::Reply { id, json }));
    }
    fn repeat_early_calls(&mut self) {
        let calls = std::mem::take(&mut self.shared.borrow_mut().early_calls);
        for call in calls {
            self.web_call(&call.resource, &call.name, &call.data, call.id);
        }
    }
    /// Store a replicated state bag value and tell every resource's
    /// change handlers, as FiveM does on the client.
    fn bag_changed(&self, bag: &str, key: &str, value: Json) {
        self.guarded(|| store_bag(&self.shared, bag, key, &value, true));
    }

    fn dispatch_local(&self, names: &[&str], args: &[Json]) {
        self.dispatch_to(states(&self.shared), names, args);
    }
    fn dispatch_to(&self, states: Vec<(String, Lua)>, names: &[&str], args: &[Json]) {
        self.guarded(|| {
            for name in names {
                for (resource, lua) in &states {
                    let result = (|| -> mlua::Result<()> {
                        let handler: Function = lua.globals().get("__sare_event")?;
                        handler.call::<Value>((*name, "", json_to_pack(lua, args)?, false))?;
                        Ok(())
                    })();
                    if let Err(error) = result {
                        console(&self.shared, format!("SCRIPT ERROR in {resource}: {error}"));
                    }
                }
            }
        });
    }

    /// One frame: script threads, timers, expiring UI and freed references.
    pub fn tick(&mut self, view: View) {
        let now = self.started.elapsed().as_millis() as i64;
        let hurt = {
            let game = &view.game;
            let mut state = self.shared.borrow_mut();
            let before = state.view.game;
            let hurt = game.health < before.health || game.armour < before.armour;
            if hurt {
                state.game.hit = game.hit;
            }
            hurt.then_some((view.local_id, *game))
        };
        {
            let mut state = self.shared.borrow_mut();
            state.last_keys = std::mem::replace(&mut state.view, view).keys;
            if state.view.game.vehicle == 0 {
                state.view.game.vehicle = state.vehicle_of(state.view.local_id);
            }
            let vehicle = state.view.game.vehicle;
            state.game.boarded(vehicle, now);
            if state.view.game.vehicle != 0 {
                state.last_vehicle = state.view.game.vehicle;
            }
            let seconds = (now - state.now_ms).clamp(0, 1000) as f32 / 1000.0;
            state.now_ms = now;
            state.game.next_frame();
            state.voice.next_frame();
            let landed = std::mem::take(&mut state.view.rays);
            state.game.land(landed);
            state.follow_entities(seconds);
            state.follow_vehicles(seconds);
            state.ui.expire(now);
            state.tell_doing();
            state.tell_clothes();
        }
        let finished = self
            .shared
            .borrow()
            .ui
            .progress
            .as_ref()
            .filter(|p| now >= p.started_ms + p.duration_ms)
            .map(|p| (p.owner.clone(), p.token));
        if let Some((owner, token)) = finished {
            self.shared.borrow_mut().ui.progress = None;
            self.reply(owner, token, "sare:ui:progressResult", json!(true));
        }
        if let Some((id, game)) = hurt {
            let (by, weapon) = game.hit;
            let by = if by == 0 { -1 } else { i64::from(by) };
            // As FiveM has it: the victim, who did it, and at 6 whether it killed.
            let data = json!([id, by, 0, 0, 0, i32::from(game.dead), weapon]);
            self.dispatch_local(
                &["gameEventTriggered"],
                &[json!("CEventNetworkEntityDamage"), data],
            );
        }
        self.tell_of_voice();
        self.free_unclaimed_refs();
        self.save_data(false);
        self.repeat_early_calls();
        let states = states(&self.shared);
        self.guarded(|| {
            for (resource, lua) in &states {
                let result = lua
                    .globals()
                    .get::<Function>("__sare_tick")
                    .and_then(|tick| tick.call::<()>(now));
                if let Err(error) = result {
                    console(&self.shared, format!("SCRIPT ERROR in {resource}: {error}"));
                }
            }
        });
    }
    /// Once voice chat is there, every resource hears it, also a later one.
    fn tell_of_voice(&self) {
        let new: Vec<(String, Lua)> = {
            let state = &mut *self.shared.borrow_mut();
            if state.view.voice.range <= 0.0 {
                state.voice.told.clear();
                return;
            }
            let told = &mut state.voice.told;
            let resources = state.resources.iter();
            let new = resources.filter(|(name, _)| told.insert((*name).clone()));
            new.map(|(name, r)| (name.clone(), r.lua.clone())).collect()
        };
        self.dispatch_to(new, &["mumbleConnected"], &[json!("sare"), json!(false)]);
    }
    fn free_unclaimed_refs(&self) {
        let unclaimed: Vec<String> = {
            let mut state = self.shared.borrow_mut();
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
            let lua = self
                .shared
                .borrow()
                .resources
                .get(owner)
                .map(|r| r.lua.clone());
            if let (Some(lua), Ok(id)) = (lua, id.parse::<i64>()) {
                let _ = lua
                    .globals()
                    .get::<Function>("__sare_ref_free")
                    .and_then(|free| free.call::<()>(id));
            }
        }
    }

    /// A `/command` typed by the player. True when a client resource has it.
    pub fn command(&mut self, line: &str) -> bool {
        let line = line.trim().trim_start_matches('/');
        let mut words = line.split_whitespace();
        let Some(name) = words.next().map(str::to_ascii_lowercase) else {
            return false;
        };
        let args: Vec<String> = words.map(str::to_string).collect();
        let lua = {
            let state = self.shared.borrow();
            let Some(resource) = state.commands.get(&name) else {
                return false;
            };
            state
                .resources
                .get(resource)
                .map(|r| (resource.clone(), r.lua.clone()))
        };
        let Some((resource, lua)) = lua else {
            return false;
        };
        let local = self.shared.borrow().view.local_id;
        let result = self.guarded(|| {
            lua.globals()
                .get::<Function>("__sare_command")
                .and_then(|f| f.call::<()>((name.as_str(), local, args, line)))
        });
        if let Err(error) = result {
            console(&self.shared, format!("SCRIPT ERROR in {resource}: {error}"));
        }
        true
    }
    /// The player picked an option of the open context menu.
    pub fn select_context(&mut self, index: usize) {
        let Some(context) = self.shared.borrow_mut().ui.context.take() else {
            return;
        };
        let Some(option) = context.options.get(index).filter(|o| !o.disabled) else {
            return;
        };
        match &context.owner {
            Owner::Resource(resource) => {
                self.call_ui(
                    resource,
                    "__sare_ui_select",
                    (context.id.as_str(), index + 1),
                );
            }
            Owner::Server => {
                if let Some(event) = &option.event {
                    let args = vec![option.args.clone()];
                    let payload = Json::Array(args).to_string();
                    self.handle_event(event, &payload);
                }
                if let Some(event) = &option.server_event {
                    push(
                        &self.shared,
                        Output::ServerEvent {
                            name: event.clone(),
                            payload: json!([option.args]).to_string(),
                        },
                    );
                }
            }
        }
    }
    /// The player closed the menu; ignored when the script does not allow it.
    pub fn close_context(&mut self) {
        let context = {
            let ui = &mut self.shared.borrow_mut().ui;
            ui.context.take_if(|c| c.can_close)
        };
        if let Some(Owner::Resource(resource)) = context.as_ref().map(|c| &c.owner) {
            let id = context.as_ref().map_or("", |c| c.id.as_str());
            self.call_ui(resource, "__sare_ui_close", id);
        }
    }
    /// Tells a resource what the player did in its menu.
    fn call_ui(&self, resource: &str, function: &str, args: impl mlua::IntoLuaMulti) {
        let lua = {
            let shared = self.shared.borrow();
            shared.resources.get(resource).map(|r| r.lua.clone())
        };
        let Some(lua) = lua else { return };
        let result = self.guarded(|| {
            let f: Function = lua.globals().get(function)?;
            f.call::<()>(args)
        });
        if let Err(error) = result {
            console(&self.shared, format!("SCRIPT ERROR in {resource}: {error}"));
        }
    }
    /// The open dialog was confirmed (`Some(values)`) or cancelled (`None`).
    pub fn submit_dialog(&mut self, values: Option<Vec<Json>>) {
        let Some(dialog) = self.shared.borrow_mut().ui.dialog.take() else {
            return;
        };
        let value = values.map_or(Json::Null, Json::Array);
        self.reply(dialog.owner, dialog.token, "sare:ui:dialogResult", value);
    }
    /// The player cancelled the running progress bar.
    pub fn cancel_progress(&mut self) {
        let Some(progress) = self.shared.borrow_mut().ui.progress.take() else {
            return;
        };
        self.reply(
            progress.owner,
            progress.token,
            "sare:ui:progressResult",
            json!(false),
        );
    }
    fn replace_dialog(&mut self, dialog: Option<crate::ui::Dialog>) {
        let old = std::mem::replace(&mut self.shared.borrow_mut().ui.dialog, dialog);
        if let Some(old) = old {
            self.reply(old.owner, old.token, "sare:ui:dialogResult", Json::Null);
        }
    }
    fn replace_progress(&mut self, progress: Option<crate::ui::Progress>) {
        let old = std::mem::replace(&mut self.shared.borrow_mut().ui.progress, progress);
        if let Some(old) = old {
            self.reply(old.owner, old.token, "sare:ui:progressResult", json!(false));
        }
    }
    fn reply(&self, owner: Owner, token: i64, server_event: &str, value: Json) {
        reply(
            &self.shared,
            &self.deadline,
            owner,
            token,
            server_event,
            value,
        );
    }
}

fn reply(
    shared: &SharedRef,
    deadline: &Rc<Cell<Option<Instant>>>,
    owner: Owner,
    token: i64,
    server_event: &str,
    value: Json,
) {
    match owner {
        Owner::Server => push(
            shared,
            Output::ServerEvent {
                name: server_event.into(),
                payload: json!([token, value]).to_string(),
            },
        ),
        Owner::Resource(resource) => {
            let lua = shared
                .borrow()
                .resources
                .get(&resource)
                .map(|r| r.lua.clone());
            if let Some(lua) = lua {
                let outer = deadline.get();
                if outer.is_none() {
                    deadline.set(Some(Instant::now() + CALL_LIMIT));
                }
                let result = (|| -> mlua::Result<()> {
                    let f: Function = lua.globals().get("__sare_ui_reply")?;
                    f.call((token, lua.to_value_with(&value, serialize())?))
                })();
                deadline.set(outer);
                if let Err(error) = result {
                    console(shared, format!("SCRIPT ERROR in {resource}: {error}"));
                }
            }
        }
    }
}

#[allow(unused_braces)] // rustfmt wraps some macro closures in braces
fn create_state(
    shared: &SharedRef,
    resource: &str,
    deadline: &Rc<Cell<Option<Instant>>>,
) -> mlua::Result<Lua> {
    let lua = Lua::new_with(
        StdLib::TABLE | StdLib::STRING | StdLib::MATH | StdLib::UTF8 | StdLib::COROUTINE,
        LuaOptions::new(),
    )?;
    lua.set_memory_limit(MEMORY_LIMIT)?;
    {
        let deadline = deadline.clone();
        lua.set_global_hook(
            HookTriggers::new().every_nth_instruction(10_000),
            move |_, _| match deadline.get() {
                Some(limit) if Instant::now() > limit => {
                    Err(mlua::Error::runtime("script ran too long and was stopped"))
                }
                _ => Ok(VmState::Continue),
            },
        )?;
    }
    let g = lua.globals();
    // Text chunks only: binary chunks could crash the game.
    let raw_load: Function = g.get("load")?;
    g.set(
        "load",
        lua.create_function(move |lua, args: mlua::MultiValue| {
            // Keep the argument count: an explicit nil env differs from none.
            let mut args: Vec<Value> = args.into_iter().collect();
            args.resize(args.len().max(3), Value::Nil);
            args[2] = Value::String(lua.create_string("t")?);
            raw_load.call::<mlua::MultiValue>(mlua::MultiValue::from_iter(args))
        })?,
    )?;
    g.set("dofile", Value::Nil)?;
    g.set("loadfile", Value::Nil)?;
    // A read-only os subset.
    let os = lua.create_table()?;
    let started = Instant::now();
    os.set(
        "clock",
        lua.create_function(move |_, ()| Ok(started.elapsed().as_secs_f64()))?,
    )?;
    os.set(
        "time",
        lua.create_function(|_, _: Value| {
            Ok(std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .map_or(0, |d| d.as_secs() as i64))
        })?,
    )?;
    crate::add_clocks(&lua, &os)?;
    g.set("os", os)?;
    // `debug.getinfo(level, what)` tells where code is, as ox_lib's `require`
    // needs. It gives no functions, so nothing leaks out of the sandbox.
    let debug = lua.create_table()?;
    debug.set(
        "getinfo",
        lua.create_function(|lua, (level, _what): (usize, Option<String>)| {
            lua.inspect_stack(level, |frame| {
                let info = lua.create_table()?;
                let source = frame.source();
                info.set("source", source.source.as_deref())?;
                info.set("short_src", source.short_src.as_deref())?;
                info.set("what", source.what)?;
                info.set("currentline", frame.current_line())?;
                Ok(info)
            })
            .transpose()
        })?,
    )?;
    g.set("debug", debug)?;
    g.set("msgpack", crate::msgpack::table(&lua, serialize())?)?;

    let native = lua.create_table()?;
    let name = resource.to_string();
    macro_rules! func {
        ($table:expr, $key:expr, $shared:ident, $name:ident, $deadline:ident, |$lua:ident, $args:tt : $ty:ty| $body:expr) => {{
            let $shared = $shared.clone();
            let $name = $name.clone();
            let $deadline = $deadline.clone();
            #[allow(unused_variables)]
            $table.set(
                $key,
                lua.create_function(move |$lua, $args: $ty| {
                    let ($shared, $name, $deadline) = (&$shared, &$name, &$deadline);
                    $body
                })?,
            )?;
        }};
    }

    func!(
        native,
        "print",
        shared,
        name,
        deadline,
        |_lua, text: String| {
            console(shared, format!("[{name}] {text}"));
            Ok(())
        }
    );
    func!(
        native,
        "error",
        shared,
        name,
        deadline,
        |_lua, text: String| {
            console(shared, format!("SCRIPT ERROR in {name}: {text}"));
            Ok(())
        }
    );
    func!(native, "trigger", shared, name, deadline, |lua,
                                                      (
        event,
        args,
    ): (
        String,
        Table
    )| {
        let args = pack_to_json(lua, &args)?;
        if event.starts_with("chat:") || event == "chatMessage" {
            let payload = Json::from(args.clone()).to_string();
            push(
                shared,
                Output::Chat {
                    name: event.clone(),
                    payload,
                },
            );
        }
        let mut cancelled = false;
        for (resource, other) in states(shared) {
            let result = (|| -> mlua::Result<bool> {
                let handler: Function = other.globals().get("__sare_event")?;
                handler.call((event.as_str(), "", json_to_pack(&other, &args)?, false))
            })();
            match result {
                Ok(c) => cancelled |= c,
                Err(error) => console(shared, format!("SCRIPT ERROR in {resource}: {error}")),
            }
        }
        shared.borrow_mut().cancelled = cancelled;
        Ok(())
    });
    func!(
        native,
        "trigger_server",
        shared,
        name,
        deadline,
        |lua, (event, args): (String, Table)| {
            let payload = Json::Array(pack_to_json(lua, &args)?).to_string();
            if event.is_empty() || event.len() > 64 || payload.len() > MAX_EVENT {
                return Err(mlua::Error::runtime(format!(
                    "TriggerServerEvent {event}: name or arguments too large (256 KiB)"
                )));
            }
            push(
                shared,
                Output::ServerEvent {
                    name: event,
                    payload,
                },
            );
            Ok(())
        }
    );
    func!(
        native,
        "was_cancelled",
        shared,
        name,
        deadline,
        |_lua, (): ()| Ok(shared.borrow().cancelled)
    );
    func!(
        native,
        "register_command",
        shared,
        name,
        deadline,
        |_lua, (command, _restricted): (String, bool)| {
            shared
                .borrow_mut()
                .commands
                .insert(command.to_ascii_lowercase(), name.clone());
            Ok(())
        }
    );
    func!(native, "key_mapping", shared, name, deadline, |_lua,
                                                          (
        command,
        description,
        key,
    ): (
        String,
        String,
        String
    )| {
        shared
            .borrow_mut()
            .map_key(name, command.to_ascii_lowercase(), description, &key);
        Ok(())
    });
    func!(
        native,
        "export",
        shared,
        name,
        deadline,
        |_lua, export: String| {
            shared.borrow_mut().exports.insert((name.clone(), export));
            Ok(())
        }
    );
    func!(native, "call_export", shared, name, deadline, |lua,
                                                          (
        target,
        export,
        args,
    ): (
        String,
        String,
        Table
    )| {
        let resource = resolve(shared, target.clone());
        let (target, export) =
            crate::find_export(&shared.borrow().exports, &target, resource, export)?;
        let args = pack_to_json(lua, &args)?;
        let result = call_into(shared, name, &target, "__sare_export_call", &export, &args)?;
        json_to_pack(lua, &result)
    });
    func!(native, "ref_new", shared, name, deadline, |_lua, (): ()| {
        let mut state = shared.borrow_mut();
        state.next_ref += 1;
        let id = state.next_ref;
        let key = format!("{name}:{id}");
        state.refs.insert(key.clone(), 0);
        state.ref_checks.push(key.clone());
        Ok((key, id))
    });
    func!(
        native,
        "ref_retain",
        shared,
        name,
        deadline,
        |_lua, key: String| {
            if let Some(count) = shared.borrow_mut().refs.get_mut(&key) {
                *count += 1;
            }
            Ok(())
        }
    );
    func!(
        native,
        "ref_release",
        shared,
        name,
        deadline,
        |_lua, keys: Vec<String>| {
            let mut state = shared.borrow_mut();
            for key in keys {
                if let Some(count) = state.refs.get_mut(&key) {
                    *count = count.saturating_sub(1);
                    if *count == 0 {
                        state.ref_checks.push(key);
                    }
                }
            }
            Ok(())
        }
    );
    func!(
        native,
        "call_ref",
        shared,
        name,
        deadline,
        |lua, (key, args): (String, Table)| {
            let Some((owner, id)) = key.rsplit_once(':') else {
                return Err(mlua::Error::runtime(format!(
                    "Invalid function reference {key}"
                )));
            };
            if !shared.borrow().refs.contains_key(&key) {
                return Err(mlua::Error::runtime(format!(
                    "Function reference {key} no longer exists"
                )));
            }
            let args = pack_to_json(lua, &args)?;
            let result = call_into(shared, name, owner, "__sare_ref_call", id, &args)?;
            json_to_pack(lua, &result)
        }
    );
    func!(
        native,
        "json_encode",
        shared,
        name,
        deadline,
        |lua, value: Value| {
            let json: Json = crate::json::to_json(&value)?;
            Ok(json.to_string())
        }
    );
    func!(
        native,
        "json_decode",
        shared,
        name,
        deadline,
        |lua, text: String| {
            match serde_json::from_str::<Json>(&text) {
                Ok(json) => lua.to_value_with(&json, serialize()),
                Err(_) => Ok(Value::Nil),
            }
        }
    );
    func!(
        native,
        "cfxlua",
        shared,
        name,
        deadline,
        |lua, source: mlua::LuaString| {
            match source.to_str() {
                Ok(text) => match cfxlua::translate(&text) {
                    Ok(translated) => Ok(lua.create_string(translated)?),
                    Err(_) => Ok(source.clone()),
                },
                // Not text: `load` rejects it as a binary chunk.
                Err(_) => Ok(source.clone()),
            }
        }
    );
    func!(
        native,
        "web_message",
        shared,
        name,
        deadline,
        |_lua, json: String| {
            let resource = name.clone();
            push(shared, Output::Web(web::Order::Message { resource, json }));
            Ok(())
        }
    );
    func!(native, "web_focus", shared, name, deadline, |_lua,
                                                        (
        focus,
        cursor,
    ): (
        bool,
        bool
    )| {
        shared.borrow_mut().web_focus.set(name, focus, cursor);
        Ok(())
    });
    func!(
        native,
        "web_keep_input",
        shared,
        name,
        deadline,
        |_lua, keep: bool| {
            shared.borrow_mut().web_focus.keep_input = keep;
            Ok(())
        }
    );
    func!(
        native,
        "web_focused",
        shared,
        name,
        deadline,
        |_lua, (): ()| {
            let focus = &shared.borrow().web_focus;
            Ok((focus.page().is_some(), focus.keep_input))
        }
    );
    func!(
        native,
        "web_reply",
        shared,
        name,
        deadline,
        |_lua, (id, json): (u64, String)| {
            push(shared, Output::Web(web::Order::Reply { id, json }));
            Ok(())
        }
    );
    func!(
        native,
        "ui_notify",
        shared,
        name,
        deadline,
        |lua, data: Value| {
            let data: Json = crate::json::to_json(&data)?;
            let mut state = shared.borrow_mut();
            let now = state.now_ms;
            state.ui.notify(&data, now);
            Ok(())
        }
    );
    func!(
        native,
        "ui_context",
        shared,
        name,
        deadline,
        |lua, data: Value| {
            let data: Json = crate::json::to_json(&data)?;
            shared.borrow_mut().ui.context =
                Ui::parse_context(&data, Owner::Resource(name.clone()));
            Ok(())
        }
    );
    func!(native, "bag_get", shared, name, deadline, |lua,
                                                      (bag, key): (
        String,
        String
    )| {
        let value = shared
            .borrow()
            .bags
            .get(&bag)
            .and_then(|b| b.get(&key))
            .cloned();
        match value {
            Some(value) => lua.to_value_with(&value, serialize()),
            None => Ok(Value::Nil),
        }
    });
    func!(native, "bag_set", shared, name, deadline, |_lua,
                                                      (
        bag,
        key,
        value,
        replicated,
    ): (
        String,
        String,
        Value,
        bool
    )| {
        // The engine's own keys come from the server only.
        if key.starts_with("sare:") {
            return Ok(());
        }
        let value = crate::json::to_message(&value)?;
        if store_bag(shared, &bag, &key, &value, replicated) && replicated {
            let payload = Json::Array(vec![bag.into(), key.into(), value]).to_string();
            let name = SET_BAG.into();
            push(shared, Output::ServerEvent { name, payload });
        }
        Ok(())
    });
    func!(native, "ui_hide_context", shared, name, deadline, |_lua,
                                                              (): (
    )| {
        // Only the resource's own menu: it cannot close another's.
        let mut state = shared.borrow_mut();
        let own = Owner::Resource(name.clone());
        if state.ui.context.as_ref().is_some_and(|c| c.owner == own) {
            state.ui.context = None;
        }
        Ok(())
    });
    func!(native, "ui_text", shared, name, deadline, |_lua,
                                                      text: Option<
        String,
    >| {
        let text = text.map(|t| crate::ui::text(&json!(t)));
        shared
            .borrow_mut()
            .ui
            .set_text(Owner::Resource(name.clone()), text);
        Ok(())
    });
    func!(native, "ui_dialog", shared, name, deadline, |lua,
                                                        (
        heading,
        rows,
        token,
    ): (
        Value,
        Value,
        i64
    )| {
        let heading: Json = crate::json::to_json(&heading)?;
        let rows: Json = crate::json::to_json(&rows)?;
        let dialog = Ui::parse_dialog(&heading, &rows, Owner::Resource(name.clone()), token)
            .ok_or_else(|| mlua::Error::runtime("inputDialog rows must be a list"))?;
        let old = shared.borrow_mut().ui.dialog.replace(dialog);
        if let Some(old) = old {
            reply(
                shared,
                deadline,
                old.owner,
                old.token,
                "sare:ui:dialogResult",
                Json::Null,
            );
        }
        Ok(())
    });
    func!(
        native,
        "ui_cancel_progress",
        shared,
        name,
        deadline,
        |_lua, (): ()| {
            let own = |p: &mut crate::ui::Progress| p.owner == Owner::Resource(name.clone());
            let progress = shared.borrow_mut().ui.progress.take_if(own);
            let stopped = progress.is_some();
            if let Some(p) = progress {
                let event = "sare:ui:progressResult";
                reply(shared, deadline, p.owner, p.token, event, json!(false));
            }
            Ok(stopped)
        }
    );
    func!(native, "ui_progress", shared, name, deadline, |lua,
                                                          (
        data,
        token,
    ): (
        Value,
        i64
    )| {
        let data: Json = crate::json::to_json(&data)?;
        let now = shared.borrow().now_ms;
        let progress = crate::ui::Progress {
            label: crate::ui::text(&data["label"]),
            started_ms: now,
            duration_ms: data["duration"]
                .as_i64()
                .unwrap_or(1000)
                .clamp(100, 120_000),
            owner: Owner::Resource(name.clone()),
            token,
        };
        let old = shared.borrow_mut().ui.progress.replace(progress);
        if let Some(old) = old {
            reply(
                shared,
                deadline,
                old.owner,
                old.token,
                "sare:ui:progressResult",
                json!(false),
            );
        }
        Ok(())
    });
    game::natives(&lua, &native, shared, resource)?;
    locals::natives(&lua, &native, shared, resource)?;
    clothes::natives(&lua, &native, shared)?;
    voice::natives(&lua, &native, shared, resource)?;
    vehicles::natives(&lua, &native, shared)?;
    g.set("__sare", native)?;

    func!(
        g,
        "GetCurrentResourceName",
        shared,
        name,
        deadline,
        |_lua, (): ()| Ok(name.clone())
    );
    func!(g, "GetInvokingResource", shared, name, deadline, |_lua,
                                                             (): (
    )| Ok(
        shared.borrow().invoking.last().cloned()
    ));
    func!(
        g,
        "GetGameTimer",
        shared,
        name,
        deadline,
        |_lua, (): ()| Ok(shared.borrow().now_ms)
    );
    func!(g, "GetGameName", shared, name, deadline, |_lua, (): ()| Ok(
        "sare"
    ));
    func!(
        g,
        "IsDuplicityVersion",
        shared,
        name,
        deadline,
        |_lua, (): ()| Ok(false)
    );
    func!(
        g,
        "GetConvar",
        shared,
        name,
        deadline,
        |_lua, (key, default): (String, Option<String>)| Ok(convar(shared, &key)
            .or(default)
            .unwrap_or_default())
    );
    func!(g, "GetConvarBool", shared, name, deadline, |_lua,
                                                       (
        key,
        default,
    ): (
        String,
        Option<bool>
    )| {
        let set = convar(shared, &key).map(|v| crate::convars::flag(&v));
        Ok(set.or(default).unwrap_or(false))
    });
    func!(g, "GetConvarInt", shared, name, deadline, |_lua,
                                                      (
        key,
        default,
    ): (
        String,
        Option<i64>
    )| {
        let set = convar(shared, &key).and_then(|v| crate::convars::int(&v));
        Ok(set.or(default).unwrap_or(0))
    });
    func!(
        g,
        "GetResourceState",
        shared,
        name,
        deadline,
        |_lua, resource: String| {
            let resource = resolve(shared, resource);
            let state = shared.borrow();
            let runs =
                state.resources.contains_key(&resource) || state.server_only(&resource).is_some();
            Ok(if runs { "started" } else { "missing" })
        }
    );
    func!(
        g,
        "GetNumResourceMetadata",
        shared,
        name,
        deadline,
        |_lua, (resource, key): (String, String)| { Ok(metadata(shared, resource, &key).len()) }
    );
    func!(
        g,
        "GetResourceMetadata",
        shared,
        name,
        deadline,
        |_lua, (resource, key, index): (String, String, Option<usize>)| {
            Ok(metadata(shared, resource, &key)
                .into_iter()
                .nth(index.unwrap_or(0)))
        }
    );
    func!(g, "LoadResourceFile", shared, name, deadline, |_lua,
                                                          (
        resource,
        file,
    ): (
        String,
        String
    )| {
        let resource = resolve(shared, resource);
        let state = shared.borrow();
        let file = file.trim_start_matches("./").replace('\\', "/");
        let running = state.resources.get(&resource).map(|r| &r.bundle);
        let bundle = running.or_else(|| state.arrived.iter().find(|b| b.resource == resource));
        Ok(bundle.and_then(|b| b.files.get(&file).cloned()))
    });
    func!(g, "PlayerId", shared, name, deadline, |_lua, (): ()| Ok(
        shared.borrow().view.local_id
    ));
    func!(g, "PlayerPedId", shared, name, deadline, |_lua, (): ()| Ok(
        shared.borrow().view.local_id
    ));
    func!(
        g,
        "GetPlayerServerId",
        shared,
        name,
        deadline,
        |_lua, player_id: Value| { Ok(player(shared, &player_id).map_or(0, |p| p.id)) }
    );
    func!(
        g,
        "GetPlayerFromServerId",
        shared,
        name,
        deadline,
        |_lua, id: Value| { Ok(player(shared, &id).map_or(-1, |p| p.id as i64)) }
    );
    func!(
        g,
        "GetPlayerPed",
        shared,
        name,
        deadline,
        |_lua, player_id: Value| { Ok(player(shared, &player_id).map_or(0, |p| p.id)) }
    );
    func!(
        g,
        "GetPlayerName",
        shared,
        name,
        deadline,
        |_lua, player_id: Value| Ok(player(shared, &player_id).map(|p| p.name))
    );
    func!(
        g,
        "NetworkIsPlayerActive",
        shared,
        name,
        deadline,
        |_lua, player_id: Value| Ok(player(shared, &player_id).is_some())
    );
    func!(
        g,
        "GetActivePlayers",
        shared,
        name,
        deadline,
        |_lua, (): ()| {
            Ok(shared
                .borrow()
                .view
                .players
                .iter()
                .map(|p| p.id)
                .collect::<Vec<_>>())
        }
    );
    func!(
        g,
        "IsPedAPlayer",
        shared,
        name,
        deadline,
        |_lua, entity: Value| Ok(player(shared, &entity).is_some())
    );
    func!(g, "IsPedInAnyVehicle", shared, name, deadline, |_lua,
                                                           (
        ped,
        _last,
    ): (
        Value,
        Option<bool>
    )| {
        Ok(player(shared, &ped).is_some_and(|p| p.in_vehicle))
    });
    // The first argument is GTA V's input group; the keys are the same in all.
    macro_rules! control {
        ($($names:expr),+ => $test:expr) => {
            $(func!(g, $names, shared, name, deadline, |_lua, (_group, control): (Value, i64)| {
                let state = shared.borrow();
                let now = crate::controls::held(&state.view.keys, control);
                let before = crate::controls::held(&state.last_keys, control);
                let test: fn(bool, bool) -> bool = $test;
                Ok(test(before, now))
            });)+
        };
    }
    control!("IsControlPressed" => |_, now| now);
    control!("IsControlReleased" => |_, now| !now);
    control!("IsControlJustPressed" => |before, now| now && !before);
    control!("IsControlJustReleased" => |before, now| before && !now);
    entities::natives(&lua, shared)?;
    func!(
        g,
        "ExecuteCommand",
        shared,
        name,
        deadline,
        |_lua, line: String| {
            // A client resource's command runs here; anything else goes to the server.
            let line = line.trim().trim_start_matches('/').to_string();
            let mut words = line.split_whitespace();
            let command = words.next().unwrap_or_default().to_ascii_lowercase();
            let args: Vec<String> = words.map(str::to_string).collect();
            let target = {
                let state = shared.borrow();
                state
                    .commands
                    .get(&command)
                    .and_then(|r| state.resources.get(r))
                    .map(|r| (r.lua.clone(), state.view.local_id))
            };
            match target {
                Some((lua, local)) => lua
                    .globals()
                    .get::<Function>("__sare_command")?
                    .call::<()>((command, local, args, line)),
                None => {
                    push(
                        shared,
                        Output::ServerEvent {
                            name: "__cfx_internal:commandFallback".into(),
                            payload: json!([line]).to_string(),
                        },
                    );
                    Ok(())
                }
            }
        }
    );

    // Blips: a resource changes only the blips it placed.
    fn with_blip(shared: &SharedRef, name: &str, handle: i64, f: impl FnOnce(&mut Blip)) {
        if let Some((owner, blip)) = shared.borrow_mut().blips.get_mut(&handle) {
            if owner == name {
                f(blip);
            }
        }
    }
    func!(g, "AddBlipForCoord", shared, name, deadline, |_lua,
                                                         (
        x,
        y,
        z,
        radius,
    ): (
        f32,
        f32,
        Option<f32>,
        Option<f32>
    )| {
        let z = z.unwrap_or(0.0);
        let radius = radius.unwrap_or(0.0).clamp(0.0, 10_000.0);
        let mut state = shared.borrow_mut();
        if ![x, y, z].iter().all(|v| v.is_finite()) || state.blips.len() >= MAX_BLIPS {
            return Ok(0);
        }
        state.next_blip += 1;
        let handle = state.next_blip;
        let blip = Blip {
            handle,
            position: [x, y, z],
            colour: 0,
            sprite: 1,
            label: None,
            route: false,
            short_range: false,
            radius,
        };
        state.blips.insert(handle, (name.clone(), blip));
        Ok(handle)
    });
    func!(
        g,
        "RemoveBlip",
        shared,
        name,
        deadline,
        |_lua, handle: i64| {
            let mut state = shared.borrow_mut();
            if state
                .blips
                .get(&handle)
                .is_some_and(|(owner, _)| owner == name)
            {
                state.blips.remove(&handle);
            }
            Ok(())
        }
    );
    func!(
        g,
        "DoesBlipExist",
        shared,
        name,
        deadline,
        |_lua, handle: Option<i64>| Ok(
            handle.is_some_and(|h| shared.borrow().blips.contains_key(&h))
        )
    );
    func!(g, "SetBlipCoords", shared, name, deadline, |_lua,
                                                       (
        handle,
        x,
        y,
        z,
    ): (
        i64,
        f32,
        f32,
        Option<f32>
    )| {
        let z = z.unwrap_or(0.0);
        if [x, y, z].iter().all(|v| v.is_finite()) {
            with_blip(shared, name, handle, |b| b.position = [x, y, z]);
        }
        Ok(())
    });
    func!(
        g,
        "GetBlipCoords",
        shared,
        name,
        deadline,
        |lua, handle: i64| {
            let [x, y, z] = shared
                .borrow()
                .blips
                .get(&handle)
                .map_or([0.0; 3], |(_, b)| b.position);
            let make: Function = lua.globals().get("vector3")?;
            make.call::<Value>((x, y, z))
        }
    );
    func!(g, "SetBlipColour", shared, name, deadline, |_lua,
                                                       (
        handle,
        colour,
    ): (
        i64,
        i64
    )| {
        with_blip(shared, name, handle, |b| b.colour = colour);
        Ok(())
    });
    func!(g, "SetBlipSprite", shared, name, deadline, |_lua,
                                                       (
        handle,
        sprite,
    ): (
        i64,
        i64
    )| {
        with_blip(shared, name, handle, |b| b.sprite = sprite);
        Ok(())
    });
    func!(
        g,
        "ClearAllBlipRoutes",
        shared,
        name,
        deadline,
        |_lua, (): ()| {
            let mut state = shared.borrow_mut();
            let own = state.blips.values_mut().filter(|(owner, _)| owner == name);
            own.for_each(|(_, blip)| blip.route = false);
            Ok(())
        }
    );
    func!(g, "SetBlipRoute", shared, name, deadline, |_lua,
                                                      (
        handle,
        enabled,
    ): (
        i64,
        bool
    )| {
        with_blip(shared, name, handle, |b| b.route = enabled);
        Ok(())
    });
    func!(
        g,
        "SetBlipAsShortRange",
        shared,
        name,
        deadline,
        |_lua, (handle, enabled): (i64, bool)| {
            with_blip(shared, name, handle, |b| b.short_range = enabled);
            Ok(())
        }
    );
    func!(
        g,
        "BeginTextCommandSetBlipName",
        shared,
        name,
        deadline,
        |_lua, _kind: Option<String>| {
            shared.borrow_mut().blip_text.clear();
            Ok(())
        }
    );
    for component in [
        "AddTextComponentString",
        "AddTextComponentSubstringPlayerName",
    ] {
        func!(
            g,
            component,
            shared,
            name,
            deadline,
            |_lua, text: String| {
                let mut state = shared.borrow_mut();
                if state.blip_text.len() + text.len() <= 128 {
                    state.blip_text.push_str(&text);
                }
                Ok(())
            }
        );
    }
    func!(
        g,
        "EndTextCommandSetBlipName",
        shared,
        name,
        deadline,
        |_lua, handle: i64| {
            let text = std::mem::take(&mut shared.borrow_mut().blip_text);
            with_blip(shared, name, handle, |b| {
                b.label = (!text.is_empty()).then_some(text)
            });
            Ok(())
        }
    );

    let prelude = [
        crate::COMMON_PRELUDE,
        include_str!("client.lua"),
        crate::vehicle::PRELUDE,
        include_str!("client/game.lua"),
        include_str!("client/animations.lua"),
        include_str!("client/local_entities.lua"),
        include_str!("client/clothes.lua"),
        include_str!("client/voice.lua"),
    ]
    .join("\n");
    lua.load(&prelude)
        .set_name("@citizen:/scripting/lua/scheduler.lua")
        .exec()?;
    Ok(lua)
}

/// A setting the server shares with every game (`setr`).
fn convar(shared: &SharedRef, key: &str) -> Option<String> {
    let state = shared.borrow();
    let value = state.bags.get(crate::convars::BAG)?.get(key)?;
    value.as_str().map(str::to_string)
}

/// The values of one key in a resource's fxmanifest.lua.
fn metadata(shared: &SharedRef, resource: String, key: &str) -> Vec<String> {
    let resource = resolve(shared, resource);
    let state = shared.borrow();
    if let ("version", Some(version)) = (key, state.server_only(&resource)) {
        return vec![version.to_string()];
    }
    let entries = state.resources.get(&resource).map(|r| &r.bundle.metadata);
    let values = entries.into_iter().flatten().filter(|(k, _)| k == key);
    values.map(|(_, value)| value.clone()).collect()
}

impl Shared {
    /// The version of a resource that runs on the server alone.
    fn server_only(&self, resource: &str) -> Option<&str> {
        self.bags.get(RESOURCES)?.get(resource)?.as_str()
    }
}

/// A resource name, or the running resource that `provide`s it.
fn resolve(shared: &SharedRef, name: String) -> String {
    let state = shared.borrow();
    if state.resources.contains_key(&name) {
        return name;
    }
    let provider = state
        .resources
        .iter()
        .find(|(_, r)| r.bundle.provides.contains(&name));
    provider.map_or(name, |(provider, _)| provider.clone())
}
fn call_into(
    shared: &SharedRef,
    caller: &str,
    target: &str,
    entry: &str,
    key: &str,
    args: &[Json],
) -> mlua::Result<Vec<Json>> {
    let other = shared
        .borrow()
        .resources
        .get(target)
        .map(|r| r.lua.clone())
        .ok_or_else(|| mlua::Error::runtime(format!("Resource {target} is not started")))?;
    shared.borrow_mut().invoking.push(caller.to_string());
    let result = (|| {
        let call: Function = other.globals().get(entry)?;
        let packed: Table = call.call((key, json_to_pack(&other, args)?))?;
        pack_to_json(&other, &packed)
    })();
    shared.borrow_mut().invoking.pop();
    result
}

#[cfg(test)]
mod tests {
    use super::*;

    fn sha(n: u8) -> String {
        format!("{n:064x}")
    }
    pub(super) fn start(host: &mut Host, n: u8, resource: &str, files: &[(&str, &str)]) {
        assert!(host.handle_event("__sare:resource", &json!([resource, sha(n)]).to_string()));
        assert_eq!(host.take_requests(), vec![sha(n)]);
        let bundle = Bundle {
            resource: resource.into(),
            scripts: files
                .iter()
                .filter(|(p, _)| p.ends_with(".lua"))
                .map(|(p, _)| p.to_string())
                .collect(),
            files: files
                .iter()
                .map(|(p, s)| (p.to_string(), s.to_string()))
                .collect(),
            provides: vec![format!("{resource}-core")],
            metadata: vec![
                ("version".into(), "1.0".into()),
                ("version".into(), "b".into()),
            ],
        };
        host.load(&sha(n), &bundle.to_bytes()).unwrap();
    }
    pub(super) fn view() -> View {
        View {
            local_id: 3,
            players: vec![PlayerView {
                id: 3,
                name: "CJ".into(),
                position: [2495.0, -1687.0, 13.5],
                heading: 90.0,
                in_vehicle: false,
                car: None,
                ride: None,
            }],
            ..View::default()
        }
    }
    #[test]
    fn a_page_gets_messages_and_its_requests_are_answered() {
        let mut host = Host::new();
        let sha = "b".repeat(64);
        let page = json!(["phone", "web/index.html", [sha]]);
        host.handle_event("__sare:web", &page.to_string());
        // The page is faster than the scripts.
        host.web_call("phone", "late", &json!(null), 6);
        start(
            &mut host,
            1,
            "phone",
            &[(
                "client.lua",
                "SendNUIMessage({ action = 'open' }) SetNuiFocus(true, true)
                 RegisterNUICallback('close', function(data, cb)
                   Wait(0) SetNuiFocus(false, false) cb({ was = data.app }) cb('twice') end)
                 SetTimeout(0, function() RegisterNUICallback('late', function(_, cb) cb('here') end) end)
                 RegisterNuiCallbackType('old')
                 AddEventHandler('__cfx_nui:old', function(data, cb) cb(data[1]) end)",
            )],
        );
        let web = |host: &mut Host| -> Vec<web::Order> {
            let outputs = host.take_outputs().into_iter();
            outputs
                .filter_map(|o| match o {
                    Output::Web(order) => Some(order),
                    _ => None,
                })
                .collect()
        };
        let orders = web(&mut host);
        assert!(matches!(&orders[0], web::Order::Open(p) if p.page == "web/index.html"));
        assert!(
            matches!(&orders[1], web::Order::Message { resource, json }
            if resource == "phone" && json == "{\"action\":\"open\"}"),
            "{orders:?}"
        );
        assert_eq!(host.web_focus().page(), Some("phone"));
        host.web_call("phone", "close", &json!({ "app": "maps" }), 7);
        host.web_call("Phone", "old", &json!([5]), 8);
        host.tick(view());
        host.tick(view());
        let phone = |host: &mut Host, since| {
            let mut state = host.shared.borrow_mut();
            state.resources.get_mut("phone").unwrap().since = since;
        };
        phone(&mut host, -EARLY_MS);
        host.web_call("phone", "nobody", &json!(null), 9);
        let reply = |id, json: &str| web::Order::Reply {
            id,
            json: json.into(),
        };
        let mut orders = web(&mut host);
        orders.sort_by_key(|o| match o {
            web::Order::Reply { id, .. } => *id,
            _ => 0,
        });
        assert_eq!(
            orders,
            [
                reply(6, "\"here\""),
                reply(7, "{\"was\":\"maps\"}"),
                reply(8, "5"),
                reply(9, "null"),
            ]
        );
        assert_eq!(host.web_focus().page(), None);
        // A resource that stops lets go of the mouse.
        host.shared.borrow_mut().web_focus.set("phone", true, true);
        host.handle_event("__sare:resourceStop", "[\"phone\"]");
        assert!(!host.web_focus().cursor());
        assert_eq!(web(&mut host), [web::Order::Close("phone".into())]);
    }
    #[test]
    fn scripts_set_state_and_vectors_stay_vectors() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "state",
            &[(
                "client.lua",
                "AddStateBagChangeHandler('spot', '', function(bag, _, v) print(bag, v.z and 3, v) end)
                 LocalPlayer.state:set('spot', vector(vec2(1, 2), 3), true)
                 LocalPlayer.state:set('here', { at = vec(1, 2, 3, 4) }, false)
                 print(#(LocalPlayer.state.spot - vec3(1, 2, 0)), LocalPlayer.state.here.at.w, 5 - vec2(1, 2))
                 LocalPlayer.state['sare:vehicle'] = 1
                 AddEventHandler('go', function(v) print(type(v), v.xy, v[3]) end)
                 AddEventHandler('keys', function(t) print(t[70], t['70'], t.__sare_numbered) end) TriggerEvent('keys', { [70] = 'x' })
                 TriggerEvent('go', vec3(7, 8, 9))
                 local sin, cos = require 'glm'.sincos(require 'glm'.rad(vec3(0, 90, 180))) assert(sin.y == 1.0 and cos.z == -1.0)
                 assert(glm.cross(vec3(1, 0, 0), vec3(0, 1, 0)) == vec3(0, 0, 1) and glm.clamp(3.0, 0.0, 2.0) == 2.0)
                 print(json.encode(vec2(1, 2)), vec4(1, 2, 3, 4).b, vec3(1, 2, 3).zx, vec2(1, 2).z, vec2(1, 2).xyz)",
            )],
        );
        let outputs = host.take_outputs();
        let sent = outputs.iter().filter_map(|o| match o {
            Output::ServerEvent { name, payload } if name == SET_BAG => Some(payload.as_str()),
            _ => None,
        });
        let sent: Vec<Json> = sent.map(|s| serde_json::from_str(s).unwrap()).collect();
        assert_eq!(sent.len(), 1);
        assert_eq!(sent[0][1], "spot");
        assert_eq!(sent[0][2]["z"], 3.0);
        let lines: Vec<&str> = outputs
            .iter()
            .filter_map(|o| match o {
                Output::Console(line) => line.strip_prefix("[state] "),
                _ => None,
            })
            .collect();
        assert!(
            lines[0].ends_with("\t3\tvector3(1.0, 2.0, 3.0)"),
            "{lines:?}"
        );
        assert_eq!(lines[1], "3.0\t4.0\tvector2(4.0, 3.0)");
        assert_eq!(lines[3], "table\tvector2(7.0, 8.0)\t9.0");
        assert_eq!(
            lines[4],
            "{\"x\":1.0,\"y\":2.0}\t3.0\tvector2(3.0, 1.0)\tnil\tnil"
        );
        assert_eq!(lines[2], "x\tnil\tnil");
    }
    #[test]
    fn a_late_resource_starts_with_the_same_clock() {
        let mut host = Host::new();
        // Ten seconds into the game; a slow machine may use some between two frames.
        host.started -= Duration::from_secs(10);
        host.tick(view());
        start(
            &mut host,
            1,
            "late",
            &[(
                "client.lua",
                "SetTimeout(9000, function() print('too soon') end)
                 print(GetClockYear() >= 2026, GetClockMonth() < 12, GetClockDayOfMonth() > 0)",
            )],
        );
        host.tick(view());
        let lines = consoles(&mut host).join(",");
        assert!(lines.contains("true\ttrue\ttrue"), "{lines}");
        assert!(!lines.contains("too soon"), "{lines}");
    }

    #[test]
    fn threads_have_numbers() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "threads",
            &[(
                "client.lua",
                "local id = CreateThread(function(ref)
                   print('late', type(ref)) Wait(0) print('never')
                 end)
                 CreateThreadNow(function(ref)
                   print('now', type(ref)) Wait(0)
                   print(IsThreadActive(id)) TerminateThread(id) print(IsThreadActive(id))
                 end)",
            )],
        );
        host.tick(view());
        host.tick(view());
        let lines = consoles(&mut host).join(",");
        assert!(
            lines.contains("[threads] now\tnumber,Started client resource threads,[threads] late\tnumber,[threads] true,[threads] false"),
            "{lines}"
        );
        assert!(!lines.contains("never"), "{lines}");
    }
    #[test]
    fn controls_follow_the_keys() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "keys",
            &[(
                "client.lua",
                "CreateThread(function()
                   while true do
                     Wait(0)
                     if IsControlJustPressed(0, 38) then print('pressed') end
                     if IsControlPressed(0, 51) then print('held') end
                     if IsControlJustReleased(0, 46) then print('released') end
                     if IsControlPressed(0, 47) or IsControlPressed(0, 9999) then print('wrong') end
                   end
                 end)",
            )],
        );
        host.tick(view());
        host.tick(view());
        let quiet = consoles(&mut host).join(",");
        assert!(!quiet.contains("released"), "{quiet}");
        let mut frame = |keys: &[&'static str]| {
            host.tick(View {
                keys: keys.to_vec(),
                ..view()
            });
            consoles(&mut host).join(",").replace("[keys] ", "")
        };
        assert_eq!(frame(&["W", "E"]), "pressed,held");
        assert_eq!(frame(&["E"]), "held");
        assert_eq!(frame(&[]), "released");
        assert_eq!(frame(&[]), "");
    }
    pub(super) fn consoles(host: &mut Host) -> Vec<String> {
        host.take_outputs()
            .into_iter()
            .filter_map(|o| match o {
                Output::Console(text) => Some(text),
                _ => None,
            })
            .collect()
    }

    #[test]
    fn sandbox_has_no_files_processes_or_debug_hooks() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "probe",
            &[(
                "client.lua",
                "print(io, debug.sethook, debug.getupvalue, pcall(require, 'io') and 1 or nil, dofile, os.execute, os.getenv, package)\n\
                 print(load(string.dump(function() end)))\n\
                 print(type(os.time()), CfxLuaCheck?.x, `prop` ~= 0)",
            )],
        );
        let lines = consoles(&mut host);
        assert_eq!(lines[0], "[probe] nil\tnil\tnil\tnil\tnil\tnil\tnil\tnil");
        assert!(lines[1].starts_with("[probe] nil\t"), "{lines:?}");
        assert!(lines[1].contains("binary"), "{lines:?}");
        assert_eq!(lines[2], "[probe] number\tnil\ttrue");
    }

    #[test]
    fn runaway_scripts_are_stopped() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "spin",
            &[(
                "client.lua",
                "CreateThread(function() while true do end end)",
            )],
        );
        host.tick(view());
        let lines = consoles(&mut host);
        assert!(
            lines.iter().any(|l| l.contains("ran too long")),
            "{lines:?}"
        );
        // The host keeps working after the abort.
        host.tick(view());
        start(
            &mut host,
            2,
            "ok",
            &[(
                "client.lua",
                "print(GetPlayerName(PlayerId()), GetEntityCoords(PlayerPedId()).x)",
            )],
        );
        assert!(consoles(&mut host).contains(&"[ok] CJ\t2495.0".to_string()));
    }

    #[test]
    fn entities_can_be_read_by_all_and_moved_by_who_controls_them() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "app",
            &[(
                "client.lua",
                "RegisterCommand('look', function()
                   print(#GetGamePool('CObject'), GetEntityType(7), GetEntityCoords(7).x,
                     NetworkGetEntityOwner(7), DoesEntityExist(8), GetNetworkStatus().ping)
                 end)
                 RegisterCommand('take', function() print(NetworkRequestControlOfEntity(7)) end)
                 RegisterCommand('move', function() SetEntityCoords(7, 50.0, 0.0, 0.0) end)
                 RegisterCommand('push', function() SetEntityVelocity(7, 0.0, 10.0, 0.0) end)
                 AddEventHandler('sare:entityRefused', function(e, why) print(e, why) end)",
            )],
        );
        let see = |owner: u32, epoch: u32, x: f32| View {
            entities: vec![EntityView {
                handle: 7,
                kind: 3,
                position: [x, 0.0, 0.0],
                owner,
                epoch,
                ..EntityView::default()
            }],
            network: NetworkView {
                ping: 40,
                ..NetworkView::default()
            },
            ..view()
        };
        host.take_outputs();
        host.tick(see(0, 0, 1.0));
        host.command("look");
        host.command("move");
        host.command("take");
        host.command("take");
        assert!(host.controlled().is_empty());
        let out = host.take_outputs();
        assert_eq!(
            out[0],
            Output::Console("[app] 1\t3\t1.0\t0\tfalse\t40".into())
        );
        // Asked once, however often the script tries.
        let asks = |o: &&Output| matches!(o, Output::ServerEvent { name, .. } if name == "__sare:requestControl");
        assert_eq!(out.iter().filter(asks).count(), 1, "{out:?}");
        assert!(host.handle_event("__sare:entityRefused", "[7,\"taken\"]"));
        assert_eq!(consoles(&mut host), ["[app] 7\ttaken"]);
        // Ours now: moves at once, whatever older state still arrives.
        host.tick(see(3, 1, 1.0));
        host.command("take");
        assert_eq!(consoles(&mut host), ["[app] true"]);
        host.command("move");
        host.tick(see(3, 1, 1.0));
        assert_eq!(host.controlled()[0].position[0], 50.0);
        host.command("push");
        std::thread::sleep(std::time::Duration::from_millis(30));
        host.tick(see(3, 1, 20.0));
        let own = &host.controlled()[0];
        assert!(own.position[0] == 50.0 && own.position[1] > 0.2, "{own:?}");
        // The server overrules it, then takes it back.
        host.tick(see(3, 2, 5.0));
        assert_eq!(host.controlled()[0].position, [5.0, 0.0, 0.0]);
        host.tick(see(0, 3, 5.0));
        assert!(host.controlled().is_empty());
    }
    #[test]
    fn the_nearest_usable_entity_in_reach_gets_the_prompt() {
        let mut host = Host::new();
        let entity = |handle: u32, x: f32| EntityView {
            handle,
            position: [x, 0.0, 0.0],
            ..EntityView::default()
        };
        host.tick(View {
            entities: vec![entity(7, 2.0), entity(8, 1.0), entity(9, 0.5)],
            ..view()
        });
        for (handle, label) in [(7, "Open"), (8, "Sit")] {
            let what = json!([format!("entity:{handle}"), "sare:interaction",
                { "label": label, "distance": 2.5 }]);
            host.handle_event("__sare:bag", &what.to_string());
        }
        assert_eq!(host.interaction([0.0; 3]), Some((8, "Sit".into())));
        assert_eq!(host.interaction([4.0, 0.0, 0.0]), Some((7, "Open".into())));
        assert_eq!(host.interaction([9.0, 0.0, 0.0]), None);
    }
    #[test]
    fn events_commands_and_exports_cross_resources() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "lib",
            &[(
                "client.lua",
                "exports('greet', function(name, cb) return 'hi ' .. tostring(name), cb(2) end)\n\
                 RegisterNetEvent('demo:ping', function(n) TriggerServerEvent('demo:pong', n + 1) end)\n\
                 AddEventHandler('demo:local', function() print('local only') end)",
            )],
        );
        start(
            &mut host,
            2,
            "app",
            &[(
                "client.lua",
                "RegisterCommand('hello', function(_, args)\n\
                   print(exports.lib:greet(args[1], function(x) return x * 10 end))\n\
                   SetEntityCoords(PlayerPedId(), 1.0, 2.0, 3.0)\n\
                   SetEntityCoords(99, 1.0, 2.0, 3.0)\n\
                 end)\n\
                 RegisterKeyMapping('hello', 'Say hello', 'keyboard', 'F5')",
            )],
        );
        host.tick(view());
        host.take_outputs();
        assert!(host.handle_event("demo:ping", "[41]"));
        assert!(host.handle_event("demo:local", "[]"));
        assert_eq!(
            host.take_outputs(),
            vec![
                Output::ServerEvent {
                    name: "demo:pong".into(),
                    payload: "[42]".into()
                },
                Output::Console(
                    "[lib] event demo:local was not safe for net, use RegisterNetEvent".into()
                ),
            ]
        );
        assert!(host.command("/hello CJ"));
        assert!(!host.command("/unknown"));
        assert!(host.key_pressed("F5"));
        let outputs = host.take_outputs();
        assert_eq!(outputs[0], Output::Console("[app] hi CJ\t20".into()));
        assert_eq!(outputs[1], Output::Teleport([1.0, 2.0, 3.0]));
        assert_eq!(outputs.len(), 4, "{outputs:?}");
        host.handle_event("__sare:resourceStop", "[\"app\"]");
        assert!(!host.command("/hello"));
        assert_eq!(host.resources(), vec!["lib".to_string()]);
    }

    #[test]
    fn players_choose_the_keys_and_held_keys_are_let_go() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "phone",
            &[(
                "client.lua",
                "for _, name in ipairs({ '+phone', '-phone', 'flash' }) do
                   RegisterCommand(name, function() print(name) end) end
                 RegisterKeyMapping('+phone', 'Open phone', 'keyboard', 'm')
                 RegisterKeyMapping('flash', 'Flash light', 'keyboard', '')",
            )],
        );
        let said = |host: &mut Host| -> Vec<String> {
            let lines = host.take_outputs().into_iter().filter_map(|o| match o {
                Output::Console(line) => line.strip_prefix("[phone] ").map(str::to_owned),
                _ => None,
            });
            lines.collect()
        };
        said(&mut host);
        assert!(host.key_pressed("M"));
        assert_eq!(said(&mut host), ["+phone"]);
        host.key_released("F1");
        assert!(said(&mut host).is_empty());
        host.key_released("M");
        host.key_released("M");
        assert_eq!(said(&mut host), ["-phone"]);
        // The player's own key, also after the script starts again.
        let own = BTreeMap::from([("phone:+phone".to_string(), "TAB".to_string())]);
        host.choose_keys(&own);
        assert!(!host.key_mapped("M") && host.key_pressed("TAB"));
        assert_eq!(host.key_mappings()[0].default, "M");
        host.choose_keys(&BTreeMap::new());
        assert!(host.key_mapped("M") && !host.key_pressed("TAB"));
        host.handle_event("__sare:resourceStop", "[\"phone\"]");
        assert!(host.key_mappings().is_empty());
    }

    #[test]
    fn exports_find_provided_names_and_keep_number_keys() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "lib",
            &[(
                "client.lua",
                "exports('grades', function(t) return { [0] = 'new', [t[7]] = 'boss', list = { 'a', 'b' } } end)\n\
                 for _, name in ipairs({ 'lib-core_Core', 'gone_Core' }) do\n\
                   AddEventHandler('__cfx_export_' .. name, function(set)\n\
                     set(function(x) return { Twice = function() return x * 2 end } end)\n\
                   end)\n\
                 end",
            )],
        );
        start(
            &mut host,
            2,
            "app",
            &[(
                "client.lua",
                "print('core', exports['lib-core']:Core(4).Twice(), exports.gone:Core(5).Twice(), pcall(exports.gone.Other))\n\
                 local t = exports['lib-core']:grades({ [7] = 3 })\n\
                 print(t[0], t[3], t.list[2], t['0'], t.__sare_numbered)\n\
                 print(GetResourceState('lib-core'), GetResourceState('gone'))\n\
                 print(GetNumResourceMetadata('lib-core', 'version'), GetResourceMetadata('lib', 'version', 1), GetResourceMetadata('lib', 'x', 0))\n\
                 print('same', LoadResourceFile('lib-core', 'client.lua') == LoadResourceFile('lib', 'client.lua'))",
            )],
        );
        let text = format!("{:?}", host.take_outputs());
        assert!(text.contains("core\\t8\\t10\\tfalse"), "{text}");
        assert!(text.contains("new\\tboss\\tb\\tnil\\tnil"), "{text}");
        assert!(text.contains("started\\tmissing"), "{text}");
        assert!(text.contains("same\\ttrue"), "{text}");
        assert!(text.contains("2\\tb\\tnil"), "{text}");
    }

    #[test]
    fn promises_chain_and_getinfo_gives_the_place_only() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "app",
            &[(
                "client.lua",
                "local p = promise.new()\n\
                 p:next(function(v) return v + 1 end):next(function(v) error('at ' .. v, 0) end)\n\
                   :next(nil, function(err) print('caught', err, p.state) end)\n\
                 print('waiting', p.state)\n\
                 do local _ <close> = defer(function() print('closed') end) print('open') end\n\
                 p:resolve(4)\n\
                 p:resolve(9)\n\
                 print(pcall(function()\n\
                   local info = debug.getinfo(1, 'fS')\n\
                   print(info.source, info.currentline, info.func, debug.getregistry, debug.getinfo(99))\n\
                 end))",
            )],
        );
        let text = format!("{:?}", host.take_outputs());
        assert!(text.contains("waiting\\t0"), "{text}");
        assert!(text.contains("open\"), Console(\"[app] closed"), "{text}");
        assert!(text.contains("caught\\tat 5\\t3"), "{text}");
        assert!(
            text.contains("@app/client.lua\\t9\\tnil\\tnil\\tnil"),
            "{text}"
        );
    }

    #[test]
    fn a_menu_can_refuse_to_close_and_tells_when_it_does() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "app",
            &[(
                "client.lua",
                "local options = { { title = 'Go' } }\n\
                 UI.registerContext({ id = 'a', canClose = false, options = options })\n\
                 UI.registerContext({ id = 'b', options = options, onExit = function() print('left b') end })\n\
                 RegisterCommand('open', function(_, args) UI.showContext(args[1]) end)",
            )],
        );
        host.command("/open a");
        host.close_context();
        assert!(host.ui().context.is_some());
        host.command("/open b");
        host.close_context();
        assert!(host.ui().context.is_none());
        let text = format!("{:?}", host.take_outputs());
        assert!(text.contains("left b"), "{text}");
    }

    #[test]
    fn scripts_and_exports_can_wait() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "lib",
            &[(
                "client.lua",
                "exports('slow', function(a, cb) Wait(0) return a, cb(a), nil end)\n\
                 exports('fails', function() Wait(0) error('too late', 0) end)",
            )],
        );
        start(
            &mut host,
            2,
            "app",
            &[(
                "client.lua",
                "local n = select('#', exports.lib:slow(1, function() end))\n\
                 local a, b = exports.lib:slow(2, function(v) Wait(0) return v * 10 end)\n\
                 print('got', n, a, b)\n\
                 print(pcall(function() exports.lib:fails() end))\n\
                 RegisterNetEvent('from', function() print('source', source) end)\n\
                 TriggerEvent('from') TriggerEvent('chat:addMessage', { args = { 'hi' } })",
            )],
        );
        for _ in 0..20 {
            host.tick(view());
        }
        host.handle_event("from", "[]");
        let text = format!("{:?}", host.take_outputs());
        assert!(text.contains("got\\t3\\t2\\t20"), "{text}");
        assert!(text.contains("Chat { name: \"chat:addMessage\""), "{text}");
        assert!(text.contains("false\\ttoo late"), "{text}");
        assert!(text.contains("source\\t\""), "{text}");
        assert!(text.contains("source\\t65535"), "{text}");
    }

    #[test]
    fn replicated_state_bags_reach_client_scripts() {
        let mut host = Host::new();
        // Values that arrived before any resource started are kept.
        assert!(host.handle_event("__sare:bags", r#"[["global","weather","rain"]]"#));
        start(
            &mut host,
            1,
            "bags",
            &[(
                "client.lua",
                "AddStateBagChangeHandler('job', nil, function(bag, key, value)\n\
                   print('changed', bag, key, value)\n\
                 end)\n\
                 RegisterCommand('show', function()\n\
                   print(GlobalState.weather, LocalPlayer.state.job, Player(4).state.job)\n\
                   print(pcall(function() GlobalState.weather = 'sun' end))\n\
                 end)",
            )],
        );
        host.tick(view());
        host.take_outputs();
        assert!(host.handle_event("__sare:bag", r#"["player:3","job","police"]"#));
        // The same value again changes nothing.
        assert!(host.handle_event("__sare:bag", r#"["player:3","job","police"]"#));
        host.tick(view());
        assert!(host.command("/show"));
        let lines = consoles(&mut host);
        assert_eq!(
            lines[0], "[bags] changed\tplayer:3\tjob\tpolice",
            "{lines:?}"
        );
        assert_eq!(lines[1], "[bags] rain\tpolice\tnil", "{lines:?}");
        assert!(
            lines[2].contains("false") && lines[2].contains("set by the server"),
            "{lines:?}"
        );
        assert_eq!(lines.len(), 3, "{lines:?}");
        // Clearing removes it.
        assert!(host.handle_event("__sare:bag", r#"["player:3","job",null]"#));
        host.tick(view());
        assert!(host.command("/show"));
        let lines = consoles(&mut host);
        assert!(
            lines.iter().any(|l| l == "[bags] rain\tnil\tnil"),
            "{lines:?}"
        );
    }

    #[test]
    fn a_script_stops_its_own_progress_bar() {
        let mut host = Host::new();
        let script = "CreateThread(function() print('done', UI.progressBar({ duration = 9000 })) end)
            RegisterCommand('stop', function() print('stopped', UI.cancelProgress(), UI.cancelProgress()) end)";
        start(&mut host, 1, "bar", &[("client.lua", script)]);
        start(
            &mut host,
            2,
            "other",
            &[("client.lua", "print(UI.cancelProgress())")],
        );
        host.tick(view());
        assert!(host.ui().progress.is_some());
        assert!(host.command("stop"));
        assert!(host.ui().progress.is_none());
        host.tick(view());
        let said = consoles(&mut host).join("\n");
        assert!(said.contains("done\tfalse"), "{said}");
        assert!(said.contains("stopped\ttrue\tfalse"), "{said}");
    }
    #[test]
    fn text_ui_is_per_resource_and_stopping_clears_its_ui() {
        let mut host = Host::new();
        let script = |label: &str| {
            format!(
                "UI.showTextUI('{label}')\n\
                 UI.registerContext({{ id = 'm', title = '{label}', options = {{ {{ title = 'x' }} }} }})\n\
                 RegisterCommand('{label}', function() UI.showContext('m') end)\n\
                 RegisterCommand('{label}close', function() UI.hideContext() end)"
            )
        };
        start(&mut host, 1, "hud", &[("client.lua", &script("hud"))]);
        start(&mut host, 2, "job", &[("client.lua", &script("job"))]);
        host.handle_event("sare:ui:text", r#"["server"]"#);
        assert_eq!(host.ui().text.as_deref(), Some("hud\n\njob\n\nserver"));
        // Another resource cannot close this resource's menu.
        host.command("hud");
        host.command("jobclose");
        assert!(host.ui().context.is_some());
        // Stopping the owner removes its text and menu; others stay.
        host.handle_event("__sare:resourceStop", r#"["hud"]"#);
        assert!(host.ui().context.is_none());
        assert_eq!(host.ui().text.as_deref(), Some("job\n\nserver"));
        // A quick restart that delivers the same bundle twice runs it once.
        start(&mut host, 1, "hud", &[("client.lua", &script("hud"))]);
        host.handle_event("__sare:resource", &json!(["hud", sha(1)]).to_string());
        assert!(host.take_requests().is_empty());
        assert!(host.load(&sha(1), b"ignored").is_ok());
        assert_eq!(host.ui().text.as_deref(), Some("job\n\nserver\n\nhud"));
        // A bundle still on its way when its resource stops is left alone.
        host.handle_event("__sare:resource", &json!(["late", sha(3)]).to_string());
        host.handle_event("__sare:resourceStop", r#"["late"]"#);
        assert!(host.load(&sha(3), b"ignored").is_ok());
        host.handle_event("sare:ui:text", "[null]");
        host.handle_event("__sare:resourceStop", r#"["job"]"#);
        assert_eq!(host.ui().text.as_deref(), Some("hud"));
    }

    #[test]
    fn bundles_must_be_announced_and_match() {
        let mut host = Host::new();
        let bundle = Bundle {
            resource: "x".into(),
            ..Bundle::default()
        };
        assert!(host.load(&sha(1), &bundle.to_bytes()).is_err());
        host.handle_event("__sare:resource", &json!(["y", sha(1)]).to_string());
        assert!(host.load(&sha(1), &bundle.to_bytes()).is_err());
        host.handle_event("__sare:resource", &json!(["../x", sha(2)]).to_string());
        host.handle_event("__sare:resource", &json!(["x", "nothex"]).to_string());
        assert!(host.take_requests().len() == 1);

        // A broken or stopped resource does not hold the others back.
        for (n, stop) in [(3, false), (5, true)] {
            for (name, n) in [("x", n), ("bad", n + 1)] {
                host.handle_event("__sare:resource", &json!([name, sha(n)]).to_string());
            }
            host.load(&sha(n), &bundle.to_bytes()).unwrap();
            assert!(!host.shared.borrow().resources.contains_key("x"));
            if stop {
                host.handle_event("__sare:resourceStop", r#"["bad"]"#);
            } else {
                assert!(host.load(&sha(n + 1), b"{").is_err());
            }
            assert!(host.shared.borrow().resources.contains_key("x"));
            host.handle_event("__sare:resourceStop", r#"["x"]"#);
        }
    }

    #[test]
    fn ui_menus_dialogs_and_progress_reply_to_their_owner() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "menu",
            &[(
                "client.lua",
                "UI.registerContext({ id = 'main', title = 'Menu', options = {\n\
                   { title = 'Bank', onSelect = function()\n\
                       local values = UI.inputDialog('Deposit', { { type = 'number', label = 'Amount', required = true } })\n\
                       print('dialog', values and values[1])\n\
                       print('progress', UI.progressBar({ label = 'Counting', duration = 100 }))\n\
                     end },\n\
                   { title = 'Locked', disabled = true },\n\
                 } })\n\
                 RegisterCommand('menu', function() UI.showContext('main') end)",
            )],
        );
        host.command("menu");
        assert_eq!(host.ui().context.as_ref().unwrap().options.len(), 2);
        assert!(host.ui().wants_cursor());
        host.select_context(1);
        assert!(
            host.ui().context.is_none(),
            "disabled options close the menu without running"
        );
        host.command("menu");
        host.select_context(0);
        host.tick(view());
        assert_eq!(host.ui().dialog.as_ref().unwrap().heading, "Deposit");
        host.submit_dialog(Some(vec![json!(250)]));
        host.tick(view());
        assert!(host.ui().progress.is_some());
        std::thread::sleep(Duration::from_millis(120));
        host.tick(view());
        host.tick(view());
        let lines = consoles(&mut host);
        assert!(
            lines.contains(&"[menu] dialog\t250".to_string()),
            "{lines:?}"
        );
        assert!(
            lines.contains(&"[menu] progress\ttrue".to_string()),
            "{lines:?}"
        );

        // Server-owned UI answers the server.
        host.handle_event("sare:ui:dialog", &json!([7, "Name", ["First"]]).to_string());
        host.submit_dialog(None);
        host.handle_event(
            "sare:ui:context",
            &json!([{ "title": "Shop", "options": [{ "title": "Buy", "serverEvent": "shop:buy", "args": { "item": "bread" } }] }]).to_string(),
        );
        host.select_context(0);
        assert_eq!(
            host.take_outputs(),
            vec![
                Output::ServerEvent {
                    name: "sare:ui:dialogResult".into(),
                    payload: "[7,null]".into()
                },
                Output::ServerEvent {
                    name: "shop:buy".into(),
                    payload: r#"[{"item":"bread"}]"#.into()
                },
            ]
        );
    }
    #[test]
    fn blips_belong_to_their_resource_and_go_when_it_stops() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "taxi",
            &[(
                "client.lua",
                r#"
                blip = AddBlipForCoord(100.5, -200.0, 13.0)
                SetBlipColour(blip, 5)
                SetBlipRoute(blip, true)
                BeginTextCommandSetBlipName('STRING')
                AddTextComponentString('Dispatch')
                EndTextCommandSetBlipName(blip)
                RegisterCommand('drop', function() RemoveBlip(blip) end)
                "#,
            )],
        );
        start(
            &mut host,
            2,
            "other",
            &[(
                "client.lua",
                r#"
                RemoveBlip(1)
                SetBlipRoute(1, false)
                assert(DoesBlipExist(1))
                assert(not DoesBlipExist(99))
                assert(GetBlipCoords(1).x == 100.5)
                AddBlipForCoord(0/0, 1, 1)
                AddBlipForCoord(5, 6)
                "#,
            )],
        );
        let blips = host.blips();
        assert_eq!(blips.len(), 2, "{:?}", host.take_outputs());
        assert_eq!(
            blips[0],
            Blip {
                handle: 1,
                position: [100.5, -200.0, 13.0],
                colour: 5,
                sprite: 1,
                label: Some("Dispatch".into()),
                route: true,
                short_range: false,
                radius: 0.0,
            }
        );
        assert_eq!(blips[1].position, [5.0, 6.0, 0.0]);
        host.stop("other");
        assert_eq!(host.blips().len(), 1);
        assert!(host.command("drop"));
        assert!(host.blips().is_empty());
    }
}
