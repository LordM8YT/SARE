//! Server natives with FiveM names. Player IDs are session IDs; a player's
//! ped handle is the same number, as in single-ped FiveM servers.
use crate::monitor::{self, Cause};
use crate::script::{self, json_to_pack, out, pack_to_json, Shared};
use anyhow::Result;
use mlua::{Function, Lua, LuaOptions, LuaSerdeExt, StdLib, Table, Value};
use sa_net::entities::{EntityKind, ModelRef};
use serde_json::Value as Json;
use std::fs;

/// Runtime origin, identical to `sa_client::ORIGIN`: pose positions are
/// `[x - ORIGIN.x, z, ORIGIN.y - y]` in San Andreas world coordinates.
const ORIGIN: [f32; 2] = [2500.0, -1670.0];
pub fn world_position(pose: &sa_net::Pose) -> [f32; 3] {
    [
        pose.position[0] + ORIGIN[0],
        ORIGIN[1] - pose.position[2],
        pose.position[1],
    ]
}
/// The other way round: world coordinates as poses have them.
pub fn runtime_position([x, y, z]: [f32; 3]) -> [f32; 3] {
    [x - ORIGIN[0], z, ORIGIN[1] - y]
}
pub fn heading(pose: &sa_net::Pose) -> f32 {
    pose.yaw.to_degrees().rem_euclid(360.0)
}

pub fn player_id(value: &Value) -> Option<u32> {
    match value {
        Value::Integer(i) => u32::try_from(*i).ok(),
        Value::Number(n) => Some(*n as u32),
        Value::String(s) => s.to_str().ok()?.trim().parse().ok(),
        _ => None,
    }
}
fn peer(shared: &Shared, id: &Value) -> Option<sa_net::Peer> {
    let id = player_id(id)?;
    shared.borrow().peers.iter().find(|p| p.id == id).cloned()
}
pub fn server_entity(shared: &Shared, entity: &Value) -> Option<crate::entities::Entity> {
    let handle = player_id(entity)?;
    shared.borrow().entities.get(handle).cloned()
}
/// A model argument: a name string or a number (hash or model ID).
fn model_ref(model: &Value) -> Option<ModelRef> {
    match model {
        Value::Integer(i) => Some(ModelRef::Hash(*i)),
        Value::Number(n) if n.fract() == 0.0 && n.abs() < 1e15 => Some(ModelRef::Hash(*n as i64)),
        Value::String(s) => Some(ModelRef::Name(s.to_str().ok()?.trim().to_string())),
        _ => None,
    }
}
fn create_entity(
    shared: &Shared,
    resource: &str,
    kind: EntityKind,
    model: &Value,
    position: [f32; 3],
    heading: f32,
) -> mlua::Result<u32> {
    let mut model =
        model_ref(model).ok_or_else(|| mlua::Error::runtime("model must be a name or a hash"))?;
    // Things in a world may be called anything ("Signal crate"); such names
    // travel as their hash, which games look up the same way.
    if let (EntityKind::Object, ModelRef::Name(name)) = (kind, &model) {
        if name.contains(' ') || !name.is_ascii() {
            model = ModelRef::Hash(sa_lua::cfxlua::joaat(name).into());
        }
    }
    let created =
        shared
            .borrow_mut()
            .entities
            .create(resource, kind, model.clone(), position, heading);
    match created {
        Ok(handle) => {
            if kind == EntityKind::Vehicle {
                crate::vehicles::created(shared, handle, &model);
            }
            Ok(handle)
        }
        Err(reason) => {
            out(
                shared,
                format!("[{resource}] Cannot create entity: {reason}"),
            );
            Ok(0)
        }
    }
}
/// How well a connected player's game reaches the server.
pub fn link(shared: &Shared, player: &Value) -> Option<sa_net::LinkQuality> {
    let session = shared.borrow().session.clone()?;
    session.link_quality(player_id(player)?)
}
pub fn vector3(lua: &Lua, [x, y, z]: [f32; 3]) -> mlua::Result<Value> {
    let make: Function = lua.globals().get("vector3")?;
    make.call((x, y, z))
}
/// `license:<hex>` when the player's game passed the signed identity check
/// (unique to this server's key), the session's `sare:<id>`, and
/// `legacy:<hex>` when the game also claimed an identity of the old unsigned
/// kind (for migrating characters; anyone can claim one, see sarebox.md).
pub fn identifiers(shared: &Shared, id: u32) -> Vec<String> {
    let session = shared.borrow().session.clone();
    let identity = session.and_then(|s| s.player_identity(id));
    let mut list = Vec::new();
    // The session forgets a player who leaves before playerDropped runs.
    let license = identity.as_ref().map(|i| i.license.clone()).or_else(|| {
        let state = shared.borrow();
        state
            .joined
            .get(&id)
            .and_then(|(license, _)| license.clone())
    });
    if let Some(license) = license {
        list.push(format!("license:{license}"));
    }
    list.push(format!("sare:{id}"));
    if let Some(legacy) = identity.and_then(|i| i.legacy) {
        list.push(format!("legacy:{legacy}"));
    }
    list
}
/// ACL principals of a player: `player.<id>` and `identifier.<identifier>`.
/// An unproven `legacy:` claim never grants permissions.
pub fn principals(shared: &Shared, id: u32) -> Vec<String> {
    let mut list = vec![format!("player.{id}")];
    list.extend(
        identifiers(shared, id)
            .into_iter()
            .filter(|i| !i.starts_with("legacy:"))
            .map(|i| format!("identifier.{i}")),
    );
    list
}
pub fn send_client(shared: &Shared, target: Option<u32>, name: &str, args: &[Json]) {
    let payload = Json::Array(args.to_vec()).to_string();
    let session = shared.borrow().session.clone();
    if let Some(session) = session {
        if session.trigger(target, name, &payload).is_err() {
            out(
                shared,
                format!(
                    "Event {name} dropped: invalid name or payload over {} bytes",
                    sa_net::MAX_LARGE_PAYLOAD
                ),
            );
        }
    }
}
/// Dress a player, and let everyone know.
pub fn set_appearance(shared: &Shared, id: u32, look: sa_net::appearance::Appearance) {
    let changed = shared.borrow_mut().appearances.insert(id, look) != Some(look);
    if changed {
        broadcast_appearance(shared, id, Some(look));
    }
}
/// Tell everyone about one player's look; `None` forgets it.
pub fn broadcast_appearance(
    shared: &Shared,
    id: u32,
    look: Option<sa_net::appearance::Appearance>,
) {
    let value = look.map_or(Json::Null, |l| l.to_json());
    let map = serde_json::Map::from_iter([(id.to_string(), value)]);
    send_client(
        shared,
        None,
        sa_net::appearance::APPEARANCE_EVENT,
        &[Json::Object(map)],
    );
}
/// Put one piece of clothing on a player; a drawable below 0 is none.
fn dress(shared: &Shared, ped: &Value, prop: bool, place: usize, drawable: i64, texture: u8) {
    use sa_net::appearance::{Wear, MAX_STYLE};
    let (Some(id), Some(_)) = (player_id(ped), peer(shared, ped)) else {
        return;
    };
    let known = shared.borrow().appearances.get(&id).copied();
    let mut look = known.unwrap_or_default();
    let wear = (drawable >= 0).then(|| Wear {
        drawable: drawable.min(MAX_STYLE.into()) as u16,
        texture,
    });
    look.wear(prop, place, wear);
    set_appearance(shared, id, look);
}
/// Send a joining player everyone's look, a few players per event.
pub fn send_appearances(shared: &Shared, target: u32) {
    let all: Vec<(u32, sa_net::appearance::Appearance)> = shared
        .borrow()
        .appearances
        .iter()
        .map(|(id, look)| (*id, *look))
        .collect();
    for chunk in all.chunks(8) {
        let map = serde_json::Map::from_iter(
            chunk
                .iter()
                .map(|(id, look)| (id.to_string(), look.to_json())),
        );
        send_client(
            shared,
            Some(target),
            sa_net::appearance::APPEARANCE_EVENT,
            &[Json::Object(map)],
        );
    }
}
fn resource_file(shared: &Shared, resource: &str, file: &str) -> Option<std::path::PathBuf> {
    let file = file.replace('\\', "/");
    if file.starts_with('/') || file.split('/').any(|p| p == ".." || p.contains(':')) {
        return None;
    }
    // As exports do, `@qb-core/...` reaches the resource that provides it.
    let resource = script::resolve(shared, resource)?;
    let folder = shared.borrow().resources.get(&resource)?.path.clone();
    Some(folder.join(file))
}

/// Call `entry(key, args)` in `target`'s Lua state on behalf of `caller`,
/// for exports and function references. Arguments and results are copies.
fn call_into(
    shared: &Shared,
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
        .and_then(|r| r.lua.clone())
        .ok_or_else(|| mlua::Error::runtime(format!("Resource {target} is not started")))?;
    shared.borrow_mut().invoking.push(caller.to_string());
    let cause = if entry == "__sare_export_call" {
        Cause::Export(key)
    } else {
        Cause::Callback
    };
    let result = monitor::enter(shared, target, cause, || {
        let call: Function = other.globals().get(entry)?;
        let packed: Table = call.call((key, json_to_pack(&other, args)?))?;
        pack_to_json(&other, &packed)
    });
    shared.borrow_mut().invoking.pop();
    result
}

pub fn create_state(shared: &Shared, resource: &str) -> Result<Lua> {
    // FiveM resources expect the `debug` library (ox_lib uses debug.getinfo).
    // Server resources are trusted code installed by the server owner.
    let lua = unsafe { Lua::unsafe_new_with(StdLib::ALL_SAFE | StdLib::DEBUG, LuaOptions::new()) };
    lua.set_memory_limit(256 * 1024 * 1024)?;
    monitor::install(&lua)?;
    let g = lua.globals();
    let native = lua.create_table()?;
    let name = resource.to_string();

    macro_rules! func {
        ($table:expr, $key:expr, $shared:ident, $name:ident, |$lua:ident, $args:tt : $ty:ty| $body:block) => {{
            let $shared = $shared.clone();
            let $name = $name.clone();
            #[allow(unused_variables)]
            $table.set(
                $key,
                lua.create_function(move |$lua, $args: $ty| {
                    let _ = (&$shared, &$name);
                    $body
                })?,
            )?;
        }};
    }

    // Internal natives used by prelude.lua.
    func!(native, "print", shared, name, |_lua, text: String| {
        script::out_for(&shared, &name, format!("[{name}] {text}"));
        Ok(())
    });
    func!(native, "error", shared, name, |_lua, text: String| {
        monitor::thread_failed(&shared, &name);
        script::out_for(&shared, &name, format!("SCRIPT ERROR in {name}: {text}"));
        Ok(())
    });
    func!(native, "listen", shared, name, |_lua, event: String| {
        if let Some(r) = shared.borrow_mut().resources.get_mut(&name) {
            r.listens.insert(event);
        }
        Ok(())
    });
    func!(native, "trigger", shared, name, |lua,
                                            (event, args): (
        String,
        Table
    )| {
        let args = pack_to_json(lua, &args)?;
        script::dispatch(&shared, &event, 0, &args, false);
        Ok(())
    });
    func!(native, "trigger_client", shared, name, |lua,
                                                   (
        event,
        target,
        args,
    ): (
        String,
        i64,
        Table
    )| {
        let args = pack_to_json(lua, &args)?;
        let target = (target >= 0).then_some(target as u32);
        send_client(&shared, target, &event, &args);
        Ok(())
    });
    func!(native, "was_cancelled", shared, name, |_lua, (): ()| {
        Ok(shared.borrow().cancelled)
    });
    func!(native, "register_command", shared, name, |_lua,
                                                     (
        command,
        restricted,
    ): (
        String,
        bool
    )| {
        shared.borrow_mut().commands.insert(
            command.to_ascii_lowercase(),
            script::Command {
                resource: name.clone(),
                restricted,
            },
        );
        Ok(())
    });
    func!(native, "export", shared, name, |_lua, export: String| {
        shared.borrow_mut().exports.insert((name.clone(), export));
        Ok(())
    });
    func!(native, "call_export", shared, name, |lua,
                                                (
        target,
        export,
        args,
    ): (
        String,
        String,
        Table
    )| {
        // `exports['qb-core']` reaches the resource that provides it.
        let resource = script::resolve(&shared, &target).unwrap_or_else(|| target.clone());
        let (target, export) =
            sa_lua::find_export(&shared.borrow().exports, &target, resource, export)?;
        let args = pack_to_json(lua, &args)?;
        let result = call_into(
            &shared,
            &name,
            &target,
            "__sare_export_call",
            &export,
            &args,
        )?;
        json_to_pack(lua, &result)
    });
    // Function references, see prelude.lua.
    // IDs are unique for the server's lifetime, so a proxy kept across a
    // restart of its owner never reaches a different function.
    func!(native, "ref_new", shared, name, |_lua, (): ()| {
        let mut state = shared.borrow_mut();
        state.next_ref += 1;
        let id = state.next_ref;
        let key = format!("{name}:{id}");
        state.refs.insert(key.clone(), 0);
        state.ref_checks.push(key.clone());
        Ok((key, id))
    });
    func!(native, "ref_retain", shared, name, |_lua, key: String| {
        if let Some(count) = shared.borrow_mut().refs.get_mut(&key) {
            *count += 1;
        }
        Ok(())
    });
    func!(
        native,
        "ref_release",
        shared,
        name,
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
    func!(native, "call_ref", shared, name, |lua,
                                             (key, args): (
        String,
        Table
    )| {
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
        let result = call_into(&shared, &name, owner, "__sare_ref_call", id, &args)?;
        json_to_pack(lua, &result)
    });
    // State bags, see prelude.lua.
    func!(native, "bag_get", shared, name, |lua,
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
            Some(value) => lua.to_value_with(&value, script::serialize()),
            None => Ok(Value::Nil),
        }
    });
    func!(native, "passenger", shared, name, |_lua,
                                              (vehicle, seat): (
        u32,
        u8
    )| {
        Ok(crate::vehicles::passenger(&shared.borrow(), vehicle, seat))
    });
    // Plate, lock, engine and the like, see sa_lua's vehicle.lua.
    func!(native, "vehicle_get", shared, name, |lua,
                                                (vehicle, field): (
        Value,
        String
    )| {
        let state = player_id(&vehicle).and_then(|h| crate::vehicles::state(&shared, h));
        match state.as_ref().map(|state| &state[&field]) {
            Some(value) => lua.to_value_with(value, script::serialize()),
            None => Ok(Value::Nil),
        }
    });
    func!(native, "vehicle_set", shared, name, |lua,
                                                (
        vehicle,
        field,
        value,
    ): (
        Value,
        String,
        Value
    )| {
        if let Some(handle) = player_id(&vehicle) {
            let fields = [(field, lua.from_value(value)?)].into_iter().collect();
            crate::vehicles::change(&shared, handle, sa_lua::vehicle::Side::Server, &fields);
        }
        Ok(())
    });
    func!(native, "bag_set", shared, name, |lua,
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
        let value: Json = sa_lua::json::to_message(&value)?;
        script::set_bag(&shared, &bag, &key, value, replicated);
        Ok(())
    });
    func!(native, "readdir", shared, name, |_lua, path: String| {
        let root = shared.borrow().resources_dir.canonicalize().ok();
        // `@resource/folder` is a folder in a resource.
        let path = match path
            .strip_prefix('@')
            .map(|p| p.split_once('/').unwrap_or((p, "")))
        {
            Some((resource, folder)) => {
                let Some(folder) = resource_file(&shared, resource, folder) else {
                    return Ok(None);
                };
                folder
            }
            None => std::path::PathBuf::from(&path),
        };
        let dir = path.canonicalize().ok();
        let (Some(root), Some(dir)) = (root, dir) else {
            return Ok(None);
        };
        if !dir.starts_with(&root) {
            return Ok(None);
        }
        let mut names: Vec<String> = fs::read_dir(dir)
            .map(|entries| {
                entries
                    .filter_map(|e| e.ok())
                    .map(|e| e.file_name().to_string_lossy().into_owned())
                    .collect()
            })
            .unwrap_or_default();
        names.sort();
        Ok(Some(names))
    });
    func!(
        native,
        "cfxlua",
        shared,
        name,
        |lua, source: mlua::LuaString| {
            match source.to_str() {
                Ok(text) => match sa_lua::cfxlua::translate(&text) {
                    Ok(translated) => Ok(lua.create_string(translated)?),
                    Err(_) => Ok(source.clone()),
                },
                Err(_) => Ok(source.clone()),
            }
        }
    );
    func!(native, "http", shared, name, |_lua,
                                         (
        url,
        method,
        body,
        headers,
        redirects,
    ): (
        String,
        String,
        mlua::LuaString,
        Table,
        bool
    )| {
        let headers = headers
            .pairs::<String, String>()
            .collect::<mlua::Result<Vec<_>>>()?;
        let mut state = shared.borrow_mut();
        let allowed = state.convar("sv_httpAllow").map(str::to_string);
        let request = crate::http::Request {
            url,
            method,
            body: body.as_bytes().to_vec(),
            headers,
            // A redirect could leave the listed hosts.
            redirects: redirects && allowed.as_deref().is_none_or(|a| a.trim().is_empty()),
        };
        Ok(state.http.begin(&name, request, allowed.as_deref()))
    });
    func!(native, "json_encode", shared, name, |lua, value: Value| {
        let json: Json = sa_lua::json::to_json(&value)?;
        Ok(json.to_string())
    });
    func!(native, "json_decode", shared, name, |lua, text: String| {
        match serde_json::from_str::<Json>(&text) {
            Ok(json) => lua.to_value_with(&json, script::serialize()),
            Err(_) => Ok(Value::Nil),
        }
    });
    // Health and the most of it; prelude.lua shows it as FiveM does.
    func!(native, "life", shared, name, |_lua, entity: Value| {
        let id = player_id(&entity).unwrap_or(0);
        let state = shared.borrow();
        if !state.peers.iter().any(|p| p.id == id) {
            return Ok((0, 0));
        }
        let full = crate::combat::MAX_HEALTH as i64;
        let life = state.lives.get(&id);
        Ok(life.map_or((full, full), |l| (l.health as i64, l.max as i64)))
    });
    func!(native, "set_life", shared, name, |_lua,
                                             (entity, health): (
        Value,
        f32
    )| {
        if let Some(id) = player_id(&entity) {
            crate::combat::set_health(&shared, id, health);
        }
        Ok(())
    });
    func!(native, "set_max_life", shared, name, |_lua,
                                                 (entity, max): (
        Value,
        f32
    )| {
        if let Some(id) = player_id(&entity) {
            crate::combat::set_max_health(&shared, id, max);
        }
        Ok(())
    });
    g.set("__sare", native)?;

    g.set(
        "msgpack",
        sa_lua::msgpack::table(&lua, script::serialize())?,
    )?;

    func!(g, "GetStateBagValue", shared, name, |lua,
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
            Some(value) => lua.to_value_with(&value, script::serialize()),
            None => Ok(Value::Nil),
        }
    });
    func!(g, "SetStateBagValue", shared, name, |_lua,
                                                (
        bag,
        key,
        data,
        _length,
        replicated,
    ): (
        String,
        String,
        mlua::LuaString,
        Option<i64>,
        Option<bool>
    )| {
        let value: Json = rmp_serde::from_slice(&data.as_bytes()).map_err(mlua::Error::external)?;
        script::set_bag(&shared, &bag, &key, value, replicated.unwrap_or(false));
        Ok(())
    });
    func!(g, "StateBagHasKey", shared, name, |_lua,
                                              (bag, key): (
        String,
        String
    )| {
        Ok(shared
            .borrow()
            .bags
            .get(&bag)
            .is_some_and(|b| b.contains_key(&key)))
    });
    func!(g, "GetStateBagKeys", shared, name, |_lua, bag: String| {
        Ok(shared
            .borrow()
            .bags
            .get(&bag)
            .map(|b| b.keys().cloned().collect::<Vec<_>>())
            .unwrap_or_default())
    });
    func!(
        g,
        "GetPlayerFromStateBagName",
        shared,
        name,
        |_lua, bag: String| {
            Ok(bag
                .strip_prefix("player:")
                .and_then(|id| id.parse::<u32>().ok())
                .unwrap_or(0))
        }
    );
    func!(
        g,
        "GetEntityFromStateBagName",
        shared,
        name,
        |_lua, bag: String| {
            Ok(bag
                .strip_prefix("entity:")
                .and_then(|id| id.parse::<u32>().ok())
                .unwrap_or(0))
        }
    );

    // Resource and server information.
    func!(g, "GetCurrentResourceName", shared, name, |_lua, (): ()| {
        Ok(name.clone())
    });
    func!(g, "GetInvokingResource", shared, name, |_lua, (): ()| {
        Ok(shared.borrow().invoking.last().cloned())
    });
    func!(g, "GetGameTimer", shared, name, |_lua, (): ()| {
        Ok(shared.borrow().started.elapsed().as_millis() as i64)
    });
    func!(g, "GetGameName", shared, name, |_lua, (): ()| {
        Ok("sare")
    });
    func!(g, "IsDuplicityVersion", shared, name, |_lua, (): ()| {
        Ok(true)
    });
    func!(g, "GetConvar", shared, name, |_lua,
                                         (key, default): (
        String,
        Option<String>
    )| {
        Ok(shared
            .borrow()
            .convar(&key)
            .map(str::to_string)
            .or(default)
            .unwrap_or_default())
    });
    func!(g, "GetConvarInt", shared, name, |_lua,
                                            (key, default): (
        String,
        Option<i64>
    )| {
        Ok(shared
            .borrow()
            .convar(&key)
            .and_then(sa_lua::convars::int)
            .or(default)
            .unwrap_or(0))
    });
    func!(g, "GetConvarBool", shared, name, |_lua,
                                             (key, default): (
        String,
        Option<bool>
    )| {
        let set = shared.borrow().convar(&key).map(sa_lua::convars::flag);
        Ok(set.or(default).unwrap_or(false))
    });
    func!(g, "SetConvar", shared, name, |_lua,
                                         (key, value): (
        String,
        String
    )| {
        script::set_convar(&shared, &key, value, false);
        Ok(())
    });
    func!(g, "SetConvarServerInfo", shared, name, |_lua,
                                                   (key, value): (
        String,
        String
    )| {
        let mut state = shared.borrow_mut();
        state.server_info.insert(key.clone());
        state.convars.insert(key, value);
        Ok(())
    });
    func!(g, "SetConvarReplicated", shared, name, |_lua,
                                                   (key, value): (
        String,
        String
    )| {
        script::set_convar(&shared, &key, value, true);
        Ok(())
    });
    func!(g, "SetGameType", shared, name, |_lua, value: String| {
        shared.borrow_mut().convars.insert("gametype".into(), value);
        Ok(())
    });
    func!(g, "SetMapName", shared, name, |_lua, value: String| {
        shared.borrow_mut().convars.insert("mapname".into(), value);
        Ok(())
    });
    func!(
        g,
        "GetResourceState",
        shared,
        name,
        |_lua, resource: String| {
            let resource = script::resolve(&shared, &resource).unwrap_or(resource);
            Ok(match shared.borrow().resources.get(&resource) {
                Some(r) if r.started => "started",
                Some(_) => "stopped",
                None => "missing",
            })
        }
    );
    func!(g, "GetNumResources", shared, name, |_lua, (): ()| {
        Ok(shared.borrow().resources.len())
    });
    func!(
        g,
        "GetResourceByFindIndex",
        shared,
        name,
        |_lua, index: usize| { Ok(shared.borrow().resources.keys().nth(index).cloned()) }
    );
    func!(
        g,
        "GetResourcePath",
        shared,
        name,
        |_lua, resource: String| {
            Ok(shared
                .borrow()
                .resources
                .get(&resource)
                .map(|r| r.path.display().to_string()))
        }
    );
    func!(g, "GetNumResourceMetadata", shared, name, |_lua,
                                                      (
        resource,
        key,
    ): (
        String,
        String
    )| {
        let resource = script::resolve(&shared, &resource).unwrap_or(resource);
        Ok(shared
            .borrow()
            .resources
            .get(&resource)
            .map_or(0, |r| r.manifest.values(&key).count()))
    });
    func!(g, "GetResourceMetadata", shared, name, |_lua,
                                                   (
        resource,
        key,
        index,
    ): (
        String,
        String,
        Option<usize>
    )| {
        let resource = script::resolve(&shared, &resource).unwrap_or(resource);
        let state = shared.borrow();
        let Some(r) = state.resources.get(&resource) else {
            return Ok(None);
        };
        if let Some(base) = key.strip_suffix("_extra") {
            return Ok(r.manifest.extra.get(base).cloned());
        }
        let value = r
            .manifest
            .values(&key)
            .nth(index.unwrap_or(0))
            .map(str::to_string);
        Ok(value)
    });
    func!(g, "LoadResourceFile", shared, name, |lua,
                                                (resource, file): (
        String,
        String
    )| {
        let Some(path) = resource_file(&shared, &resource, &file) else {
            return Ok(None);
        };
        fs::metadata(&path)
            .ok()
            .filter(|m| m.len() <= 16 * 1024 * 1024)
            .and_then(|_| fs::read(path).ok())
            // Any bytes, so that a script can read a sound or a picture too.
            .map(|bytes| lua.create_string(bytes))
            .transpose()
    });
    func!(g, "SaveResourceFile", shared, name, |_lua,
                                                (
        resource,
        file,
        data,
    ): (
        String,
        String,
        String
    )| {
        let Some(path) = resource_file(&shared, &resource, &file) else {
            return Ok(false);
        };
        if data.len() > 16 * 1024 * 1024 {
            return Ok(false);
        }
        if let Some(parent) = path.parent() {
            let _ = fs::create_dir_all(parent);
        }
        Ok(fs::write(path, data).is_ok())
    });
    func!(
        g,
        "StartResource",
        shared,
        name,
        |_lua, resource: String| {
            shared
                .borrow_mut()
                .pending
                .push((0, format!("start {resource}")));
            Ok(true)
        }
    );
    func!(g, "StopResource", shared, name, |_lua, resource: String| {
        shared
            .borrow_mut()
            .pending
            .push((0, format!("stop {resource}")));
        Ok(true)
    });
    func!(g, "ExecuteCommand", shared, name, |_lua, line: String| {
        shared.borrow_mut().pending.push((0, line));
        Ok(())
    });
    func!(g, "GetRegisteredCommands", shared, name, |lua, (): ()| {
        let list = lua.create_table()?;
        for (command, c) in &shared.borrow().commands {
            let entry = lua.create_table()?;
            entry.set("name", command.as_str())?;
            entry.set("resource", c.resource.as_str())?;
            entry.set("arity", -1)?;
            list.push(entry)?;
        }
        Ok(list)
    });

    // Access control.
    func!(
        g,
        "IsPlayerAceAllowed",
        shared,
        name,
        |_lua, (player, object): (Value, String)| {
            let Some(id) = player_id(&player) else {
                return Ok(false);
            };
            let principals = principals(&shared, id);
            Ok(shared.borrow().acl.allowed_any(&principals, &object))
        }
    );
    func!(g, "IsPrincipalAceAllowed", shared, name, |_lua,
                                                     (
        principal,
        object,
    ): (
        String,
        String
    )| {
        Ok(shared.borrow().acl.allowed(&principal, &object))
    });
    func!(g, "ExecuteCommandAsPlayer", shared, name, |_lua,
                                                      (
        player,
        line,
    ): (
        Value,
        String
    )| {
        if let Some(id) = player_id(&player) {
            shared.borrow_mut().pending.push((id, line));
        }
        Ok(())
    });

    // Players.
    func!(g, "GetPlayers", shared, name, |_lua, (): ()| {
        Ok(shared
            .borrow()
            .peers
            .iter()
            .map(|p| p.id.to_string())
            .collect::<Vec<_>>())
    });
    func!(g, "GetNumPlayerIndices", shared, name, |_lua, (): ()| {
        Ok(shared.borrow().peers.len())
    });
    func!(
        g,
        "GetPlayerFromIndex",
        shared,
        name,
        |_lua, index: usize| { Ok(shared.borrow().peers.get(index).map(|p| p.id.to_string())) }
    );
    func!(g, "GetPlayerName", shared, name, |_lua, player: Value| {
        Ok(peer(&shared, &player).map(|p| p.name))
    });
    func!(g, "DoesPlayerExist", shared, name, |_lua, player: Value| {
        Ok(peer(&shared, &player).is_some())
    });
    func!(g, "GetPlayerPed", shared, name, |_lua, player: Value| {
        Ok(peer(&shared, &player).map_or(0, |p| p.id))
    });
    func!(
        g,
        "GetPlayerIdentifiers",
        shared,
        name,
        |lua, player: Value| {
            let list = lua.create_table()?;
            if let Some(p) = peer(&shared, &player) {
                for identifier in identifiers(&shared, p.id) {
                    list.push(identifier)?;
                }
            }
            Ok(list)
        }
    );
    func!(
        g,
        "GetNumPlayerIdentifiers",
        shared,
        name,
        |_lua, player: Value| {
            Ok(peer(&shared, &player).map_or(0, |p| identifiers(&shared, p.id).len()))
        }
    );
    func!(
        g,
        "GetPlayerIdentifier",
        shared,
        name,
        |_lua, (player, index): (Value, usize)| {
            Ok(peer(&shared, &player)
                .and_then(|p| identifiers(&shared, p.id).into_iter().nth(index)))
        }
    );
    // `license` (signed, per server), `sare` and `legacy` exist; `discord`,
    // `fivem`, `steam` and others return nil.
    func!(g, "GetPlayerIdentifierByType", shared, name, |_lua,
                                                         (
        player,
        kind,
    ): (
        Value,
        String
    )| {
        let prefix = format!("{kind}:");
        Ok(peer(&shared, &player).and_then(|p| {
            identifiers(&shared, p.id)
                .into_iter()
                .find(|i| i.starts_with(&prefix))
        }))
    });
    // Resource KVP (see kvp.rs). The NoSync variants and FlushResourceKvp
    // behave the same: saving happens in the background once a second.
    for (native, kind) in [
        ("SetResourceKvp", "string"),
        ("SetResourceKvpNoSync", "string"),
        ("SetResourceKvpInt", "int"),
        ("SetResourceKvpIntNoSync", "int"),
        ("SetResourceKvpFloat", "float"),
        ("SetResourceKvpFloatNoSync", "float"),
    ] {
        func!(
            g,
            native,
            shared,
            name,
            |_lua, (key, value): (String, Value)| {
                let value = match (kind, value) {
                    ("string", Value::String(s)) => Json::String(s.to_string_lossy()),
                    ("int", Value::Integer(i)) => Json::from(i),
                    ("int", Value::Number(n)) => Json::from(n as i64),
                    ("float", Value::Integer(i)) => Json::from(i as f64),
                    ("float", Value::Number(n)) if n.is_finite() => Json::from(n),
                    (_, other) => {
                        return Err(mlua::Error::runtime(format!(
                            "{native}: expected a {kind} value, got {}",
                            other.type_name()
                        )))
                    }
                };
                let result = shared.borrow_mut().kvp.set(&name, &key, value);
                result.map_err(mlua::Error::runtime)
            }
        );
    }
    func!(
        g,
        "GetResourceKvpString",
        shared,
        name,
        |_lua, key: String| {
            let value = shared.borrow_mut().kvp.get(&name, &key);
            Ok(value.and_then(|v| v.as_str().map(str::to_string)))
        }
    );
    func!(g, "GetResourceKvpInt", shared, name, |_lua, key: String| {
        let value = shared.borrow_mut().kvp.get(&name, &key);
        Ok(value.and_then(|v| v.as_i64()).unwrap_or(0))
    });
    func!(
        g,
        "GetResourceKvpFloat",
        shared,
        name,
        |_lua, key: String| {
            let value = shared.borrow_mut().kvp.get(&name, &key);
            Ok(value.and_then(|v| v.as_f64()).unwrap_or(0.0))
        }
    );
    for native in ["DeleteResourceKvp", "DeleteResourceKvpNoSync"] {
        func!(g, native, shared, name, |_lua, key: String| {
            shared.borrow_mut().kvp.delete(&name, &key);
            Ok(())
        });
    }
    func!(g, "FlushResourceKvp", shared, name, |_lua, (): ()| {
        script::flush_kvp(&shared, true);
        Ok(())
    });
    func!(g, "StartFindKvp", shared, name, |_lua, prefix: String| {
        Ok(shared.borrow_mut().kvp.start_find(&name, &prefix))
    });
    func!(g, "FindKvp", shared, name, |_lua, handle: i64| {
        Ok(shared.borrow_mut().kvp.find(handle))
    });
    func!(g, "EndFindKvp", shared, name, |_lua, handle: i64| {
        shared.borrow_mut().kvp.end_find(handle);
        Ok(())
    });
    // For passwords that scripts keep, such as those of an account on a phone.
    func!(
        g,
        "GetPasswordHash",
        shared,
        name,
        |_lua, password: String| {
            crate::panel::accounts::hash(&password).map_err(mlua::Error::runtime)
        }
    );
    func!(
        g,
        "VerifyPasswordHash",
        shared,
        name,
        |_lua, (password, hash): (String, String)| {
            Ok(crate::panel::accounts::matches(&hash, &password))
        }
    );
    // Server database (see db.rs); `@oxmysql/lib/MySQL.lua` wraps these.
    func!(g, "SareDbExecute", shared, name, |lua,
                                             (mode, sql, params): (
        String,
        String,
        Value
    )| {
        let Some(mode) = crate::db::Mode::parse(&mode) else {
            return Err(mlua::Error::runtime(format!(
                "SareDbExecute: unknown mode {mode}"
            )));
        };
        let params = sa_lua::json::to_json(&params)?;
        let result = script::with_db(&shared, |conn| {
            crate::db::Db::execute(conn, mode, &sql, &params)
        })
        .map_err(|e| mlua::Error::runtime(format!("{e:#} (query: {sql})")))?;
        lua.to_value_with(&result, script::serialize())
    });
    func!(
        g,
        "SareDbTransaction",
        shared,
        name,
        |_lua, queries: Table| {
            let mut list = Vec::new();
            for entry in queries.sequence_values::<Table>() {
                let entry = entry?;
                let sql: String = entry.get(1)?;
                let params = sa_lua::json::to_json(&entry.get::<Value>(2)?)?;
                list.push((sql, params));
            }
            script::with_db(&shared, |conn| crate::db::Db::transaction(conn, &list))
                .map_err(|e| mlua::Error::runtime(format!("{e:#}")))
        }
    );
    func!(
        g,
        "GetNumPlayerTokens",
        shared,
        name,
        |_lua, _player: Value| { Ok(0) }
    );
    func!(g, "GetPlayerPing", shared, name, |_lua, player: Value| {
        Ok(link(&shared, &player).map_or(0, |l| l.ping))
    });
    func!(
        g,
        "GetPlayerEndpoint",
        shared,
        name,
        |_lua, _player: Value| { Ok("") }
    );
    // Voice chat: the players' games choose who hears them, the server who is
    // heard at all.
    func!(g, "MumbleSetPlayerMuted", shared, name, |_lua,
                                                    (
        player,
        muted,
    ): (
        Value,
        Value
    )| {
        let muted = !matches!(
            muted,
            Value::Nil | Value::Boolean(false) | Value::Integer(0)
        );
        if let (Some(session), Some(id)) = (shared.borrow().session.clone(), player_id(&player)) {
            session.set_voice_muted(id, muted);
        }
        Ok(())
    });
    func!(
        g,
        "MumbleIsPlayerMuted",
        shared,
        name,
        |_lua, player: Value| {
            let session = shared.borrow().session.clone();
            Ok(session
                .zip(player_id(&player))
                .is_some_and(|(session, id)| session.voice_muted(id)))
        }
    );
    // Channels are there as soon as somebody is in them.
    func!(
        g,
        "MumbleCreateChannel",
        shared,
        name,
        |_lua, _id: Value| { Ok(()) }
    );
    func!(g, "DropPlayer", shared, name, |_lua,
                                          (player, reason): (
        Value,
        Option<String>
    )| {
        let session = shared.borrow().session.clone();
        if let (Some(session), Some(id)) = (session, player_id(&player)) {
            let reason = reason.as_deref().unwrap_or("Dropped by the server.");
            let why = format!("Kicked: {reason}");
            shared.borrow_mut().leaving.insert(id, why);
            session.drop_player(id, reason);
        }
        Ok(())
    });
    // Entities: players' peds (handle = player ID) and server-owned
    // vehicles, peds and objects (handles from `sa_net::entities::FIRST_HANDLE`).
    func!(g, "DoesEntityExist", shared, name, |_lua, entity: Value| {
        Ok(server_entity(&shared, &entity).is_some() || peer(&shared, &entity).is_some())
    });
    func!(g, "GetEntityCoords", shared, name, |lua, entity: Value| {
        let position = match server_entity(&shared, &entity) {
            Some(e) => e.state.position,
            None => peer(&shared, &entity).map_or([0.0; 3], |p| world_position(&p.pose)),
        };
        vector3(lua, position)
    });
    func!(
        g,
        "GetEntityHeading",
        shared,
        name,
        |_lua, entity: Value| {
            Ok(match server_entity(&shared, &entity) {
                Some(e) => e.state.heading,
                None => peer(&shared, &entity).map_or(0.0, |p| heading(&p.pose)),
            })
        }
    );
    func!(g, "GetHashKey", shared, name, |_lua, text: String| {
        Ok(sa_lua::cfxlua::joaat(&text))
    });
    func!(g, "GetEntityModel", shared, name, |_lua, entity: Value| {
        Ok(
            match server_entity(&shared, &entity).map(|e| e.state.model) {
                Some(ModelRef::Hash(hash)) => hash,
                Some(ModelRef::Name(model)) => i64::from(sa_lua::cfxlua::joaat(&model)),
                None => 0,
            },
        )
    });
    func!(g, "GetEntityType", shared, name, |_lua, entity: Value| {
        Ok(match server_entity(&shared, &entity) {
            Some(e) => e.state.kind.type_id(),
            None => u8::from(peer(&shared, &entity).is_some()),
        })
    });
    for (key, kind) in [
        ("GetAllVehicles", Some(EntityKind::Vehicle)),
        ("GetAllObjects", Some(EntityKind::Object)),
        ("GetAllPeds", None),
    ] {
        func!(g, key, shared, name, |lua, (): ()| {
            let state = shared.borrow();
            let handles: Vec<u32> = match kind {
                Some(kind) => state.entities.all(kind),
                // Players' peds first, then server peds.
                None => state
                    .peers
                    .iter()
                    .map(|p| p.id)
                    .chain(state.entities.all(EntityKind::Ped))
                    .collect(),
            };
            drop(state);
            lua.create_sequence_from(handles)
        });
    }
    // FiveM: CreateVehicle(model, x, y, z, heading, isNetwork, netMissionEntity)
    func!(g, "CreateVehicle", shared, name, |_lua,
                                             (
        model,
        x,
        y,
        z,
        h,
        _rest,
    ): (
        Value,
        f32,
        f32,
        f32,
        Option<f32>,
        mlua::Variadic<Value>
    )| {
        create_entity(
            &shared,
            &name,
            EntityKind::Vehicle,
            &model,
            [x, y, z],
            h.unwrap_or(0.0),
        )
    });
    // FiveM: CreateVehicleServerSetter(model, type, x, y, z, heading)
    func!(g, "CreateVehicleServerSetter", shared, name, |_lua,
                                                         (
        model,
        _kind,
        x,
        y,
        z,
        h,
    ): (
        Value,
        Value,
        f32,
        f32,
        f32,
        Option<f32>
    )| {
        create_entity(
            &shared,
            &name,
            EntityKind::Vehicle,
            &model,
            [x, y, z],
            h.unwrap_or(0.0),
        )
    });
    // FiveM: CreatePed(pedType, model, x, y, z, heading, isNetwork, bScriptHostPed)
    func!(g, "CreatePed", shared, name, |_lua,
                                         (
        _ped_type,
        model,
        x,
        y,
        z,
        h,
        _rest,
    ): (
        Value,
        Value,
        f32,
        f32,
        f32,
        Option<f32>,
        mlua::Variadic<Value>
    )| {
        create_entity(
            &shared,
            &name,
            EntityKind::Ped,
            &model,
            [x, y, z],
            h.unwrap_or(0.0),
        )
    });
    // FiveM: CreateObject(model, x, y, z, isNetwork, netMissionEntity, doorFlag)
    for key in ["CreateObject", "CreateObjectNoOffset"] {
        func!(g, key, shared, name, |_lua,
                                     (model, x, y, z, _rest): (
            Value,
            f32,
            f32,
            f32,
            mlua::Variadic<Value>
        )| {
            create_entity(&shared, &name, EntityKind::Object, &model, [x, y, z], 0.0)
        });
    }
    func!(g, "DeleteEntity", shared, name, |_lua, entity: Value| {
        if let Some(handle) = player_id(&entity) {
            crate::vehicles::delete(&shared, handle);
        }
        Ok(())
    });
    // Character looks (content packs with characters): the server owns them.
    func!(
        g,
        "SetPlayerAppearance",
        shared,
        name,
        |lua, (player, look): (Value, Value)| {
            let Some(id) = player_id(&player) else {
                return Ok(false);
            };
            if peer(&shared, &player).is_none() {
                return Ok(false);
            }
            let json: Json = lua.from_value(look).unwrap_or(Json::Null);
            let Some(look) = sa_net::appearance::Appearance::from_json(&json) else {
                return Err(mlua::Error::runtime("SetPlayerAppearance needs a table"));
            };
            set_appearance(&shared, id, look);
            Ok(true)
        }
    );
    func!(
        g,
        "GetPlayerAppearance",
        shared,
        name,
        |lua, player: Value| {
            let look =
                player_id(&player).and_then(|id| shared.borrow().appearances.get(&id).copied());
            match look {
                Some(look) => lua.to_value_with(&look.to_json(), script::serialize()),
                None => Ok(Value::Nil),
            }
        }
    );
    for (native, prop) in [
        ("SetPedComponentVariation", false),
        ("SetPedPropIndex", true),
    ] {
        type Put = (Value, usize, i64, Option<u8>);
        func!(g, native, shared, name, |_lua,
                                        (
            ped,
            place,
            drawable,
            texture,
        ): Put| {
            dress(&shared, &ped, prop, place, drawable, texture.unwrap_or(0));
            Ok(())
        });
    }
    func!(g, "ClearPedProp", shared, name, |_lua,
                                            (ped, place): (
        Value,
        usize
    )| {
        dress(&shared, &ped, true, place, -1, 0);
        Ok(())
    });
    // Driving server vehicles; see vehicles.rs.
    func!(g, "GetVehiclePedIsIn", shared, name, |_lua,
                                                 (ped, _last): (
        Value,
        Option<bool>
    )| {
        Ok(player_id(&ped).map_or(0, |id| crate::vehicles::vehicle_of(&shared.borrow(), id)))
    });
    func!(g, "TaskWarpPedIntoVehicle", shared, name, |_lua,
                                                      (
        ped,
        vehicle,
        _seat,
    ): (
        Value,
        Value,
        Option<i64>
    )| {
        let (Some(id), Some(handle)) = (player_id(&ped), player_id(&vehicle)) else {
            return Ok(false);
        };
        Ok(crate::vehicles::enter(&shared, id, handle, false).is_ok())
    });
    func!(g, "TaskLeaveVehicle", shared, name, |_lua,
                                                (
        ped,
        _vehicle,
        _flags,
    ): (
        Value,
        Option<Value>,
        Option<i64>
    )| {
        let handle = player_id(&ped).and_then(|id| shared.borrow().drivers.get(&id).map(|d| d.0));
        if let Some(handle) = handle {
            crate::vehicles::revoke(&shared, handle);
        }
        Ok(())
    });
    // Network IDs are the entity handles.
    for key in [
        "NetworkGetNetworkIdFromEntity",
        "NetworkGetEntityFromNetworkId",
    ] {
        func!(g, key, shared, name, |_lua, entity: Value| {
            Ok(server_entity(&shared, &entity).map_or(0, |e| e.state.handle))
        });
    }
    func!(g, "GetVehicleType", shared, name, |_lua, vehicle: Value| {
        Ok(server_entity(&shared, &vehicle)
            .filter(|e| e.state.kind == EntityKind::Vehicle)
            .map(|_| "automobile"))
    });
    func!(g, "GetEntitySpeed", shared, name, |_lua, entity: Value| {
        if let Some(e) = server_entity(&shared, &entity) {
            return Ok(e.velocity.iter().map(|v| v * v).sum::<f32>().sqrt());
        }
        Ok(peer(&shared, &entity).map_or(0.0, |p| p.pose.speed))
    });
    crate::networking::natives(&lua, shared)?;
    crate::attach::natives(&lua, shared)?;
    func!(g, "IsPedInAnyVehicle", shared, name, |_lua,
                                                 (ped, _last): (
        Value,
        Option<bool>
    )| {
        Ok(peer(&shared, &ped).is_some_and(|p| p.pose.driving || p.pose.ride.is_some()))
    });
    // Routing buckets (instances): players only see, share traffic and ride
    // with players in the same bucket, and only get the server entities of
    // their own bucket. New server entities start in bucket 0.
    for key in ["SetPlayerRoutingBucket", "SetEntityRoutingBucket"] {
        func!(
            g,
            key,
            shared,
            name,
            |_lua, (entity, bucket): (Value, i64)| {
                let bucket = u32::try_from(bucket)
                    .map_err(|_| mlua::Error::runtime("routing bucket must be 0 or more"))?;
                if let Some(e) = server_entity(&shared, &entity) {
                    shared
                        .borrow_mut()
                        .entities
                        .set_bucket(e.state.handle, bucket);
                    return Ok(());
                }
                let session = shared.borrow().session.clone();
                if let (Some(session), Some(id)) = (session, peer(&shared, &entity).map(|p| p.id)) {
                    session.set_routing_bucket(id, bucket);
                }
                Ok(())
            }
        );
    }
    for key in ["GetPlayerRoutingBucket", "GetEntityRoutingBucket"] {
        func!(g, key, shared, name, |_lua, entity: Value| {
            if let Some(e) = server_entity(&shared, &entity) {
                return Ok(e.bucket);
            }
            let session = shared.borrow().session.clone();
            Ok(match (session, player_id(&entity)) {
                (Some(session), Some(id)) => session.routing_bucket(id),
                _ => 0,
            })
        });
    }
    // Build Mode gameplay of the content pack world (`world.rs`). Objects
    // are layout ids (or names); `bucket` defaults to 0, the main world.
    let world_object = |shared: &Shared, object: &Value| -> Option<u64> {
        let state = shared.borrow();
        let game = state.world.as_ref()?;
        match object {
            Value::Integer(id) => u64::try_from(*id).ok(),
            Value::Number(id) if id.fract() == 0.0 && *id >= 0.0 => Some(*id as u64),
            Value::String(name) => game.find(&name.to_string_lossy()),
            _ => None,
        }
    };
    let bucket_of = |bucket: Option<i64>| {
        u32::try_from(bucket.unwrap_or(0))
            .map_err(|_| mlua::Error::runtime("routing bucket must be 0 or more"))
    };
    {
        func!(g, "SetWorldObjectVisible", shared, name, |_lua,
                                                         (
            object,
            visible,
            bucket,
        ): (
            Value,
            bool,
            Option<i64>
        )| {
            let Some(node) = world_object(&shared, &object) else {
                return Ok(false);
            };
            let mut state = shared.borrow_mut();
            let Some(game) = state.world.as_mut() else {
                return Ok(false);
            };
            Ok(game.set_visible(bucket_of(bucket)?, node, visible))
        });
    }
    {
        func!(g, "IsWorldObjectVisible", shared, name, |_lua,
                                                        (
            object,
            bucket,
        ): (
            Value,
            Option<i64>
        )| {
            let Some(node) = world_object(&shared, &object) else {
                return Ok(false);
            };
            let mut state = shared.borrow_mut();
            let Some(game) = state.world.as_mut() else {
                return Ok(false);
            };
            if !game.has_object(node) {
                return Ok(false);
            }
            Ok(game.visible(bucket_of(bucket)?, node))
        });
    }
    func!(
        g,
        "GetWorldObjectByName",
        shared,
        name,
        |_lua, object: String| { Ok(shared.borrow().world.as_ref().and_then(|g| g.find(&object))) }
    );
    func!(g, "ResetWorldInstance", shared, name, |_lua,
                                                  bucket: Option<
        i64,
    >| {
        // Like the other world natives, nil is instance 0; the console's
        // world_reset resets them all.
        let bucket = bucket_of(bucket)?;
        Ok(shared
            .borrow_mut()
            .world
            .as_mut()
            .is_some_and(|game| game.reset(Some(bucket)) > 0))
    });
    func!(g, "SetWorldHour", shared, name, |_lua,
                                            (hour, bucket): (
        Option<i64>,
        Option<i64>
    )| {
        let hour = match hour {
            Some(h) if (0..=23).contains(&h) => Some(h as u8),
            Some(_) => {
                return Err(mlua::Error::runtime(
                    "hour must be 0-23, or nil to let the clock run",
                ))
            }
            None => None,
        };
        if let Some(game) = shared.borrow_mut().world.as_mut() {
            game.bucket(bucket_of(bucket)?).set_hour(hour);
        }
        Ok(())
    });
    func!(g, "SetWorldWeather", shared, name, |_lua,
                                               (weather, bucket): (
        Option<String>,
        Option<i64>
    )| {
        let weather = match weather.as_deref() {
            None => None,
            Some(text) => Some(sa_scene::world_logic::Weather::parse(text).ok_or_else(|| {
                mlua::Error::runtime("weather must be clear, cloudy, rain or fog (or nil)")
            })?),
        };
        if let Some(game) = shared.borrow_mut().world.as_mut() {
            game.bucket(bucket_of(bucket)?).set_weather(weather);
        }
        Ok(())
    });
    func!(
        g,
        "SetRoutingBucketPopulationEnabled",
        shared,
        name,
        |_lua, (bucket, enabled): (i64, bool)| {
            let bucket = u32::try_from(bucket)
                .map_err(|_| mlua::Error::runtime("routing bucket must be 0 or more"))?;
            let session = shared.borrow().session.clone();
            if let Some(session) = session {
                session.set_bucket_population(bucket, enabled);
            }
            Ok(())
        }
    );
    // Server entities move at once; players' peds are client-authoritative,
    // so these ask the owning client to move.
    for key in ["SetEntityCoords", "SetEntityCoordsNoOffset"] {
        func!(g, key, shared, name, |_lua,
                                     (entity, x, y, z, _rest): (
            Value,
            f32,
            f32,
            f32,
            mlua::Variadic<Value>
        )| {
            if let Some(e) = server_entity(&shared, &entity) {
                shared
                    .borrow_mut()
                    .entities
                    .set_position(e.state.handle, [x, y, z]);
                crate::vehicles::moved(&shared, e.state.handle);
            } else if let Some(id) = player_id(&entity) {
                let session = shared.borrow().session.clone();
                if let Some(session) = session {
                    session.approve_teleport(id, Some(runtime_position([x, y, z])));
                }
                send_client(
                    &shared,
                    Some(id),
                    "__sare:setCoords",
                    &[x.into(), y.into(), z.into(), Json::Null],
                );
            }
            Ok(())
        });
    }
    // Players' health is server-owned (combat.rs); a ped is its player id.
    func!(g, "ApplyDamageToPed", shared, name, |_lua,
                                                (
        entity,
        amount,
        _rest,
    ): (
        Value,
        f32,
        mlua::Variadic<Value>
    )| {
        if let Some(id) = player_id(&entity) {
            crate::combat::damage(&shared, id, amount.max(0.0), None);
        }
        Ok(())
    });
    func!(g, "GetPedArmour", shared, name, |_lua, ped: Value| {
        let id = player_id(&ped).unwrap_or(0);
        Ok(shared
            .borrow()
            .lives
            .get(&id)
            .map_or(0, |l| l.armour as i64))
    });
    func!(g, "SetPedArmour", shared, name, |_lua,
                                            (ped, armour): (
        Value,
        f32
    )| {
        if let Some(id) = player_id(&ped) {
            crate::combat::set_armour(&shared, id, armour);
        }
        Ok(())
    });
    for key in ["IsPedDeadOrDying", "IsEntityDead", "IsPlayerDead"] {
        func!(g, key, shared, name, |_lua,
                                     (entity, _rest): (
            Value,
            mlua::Variadic<Value>
        )| {
            let id = player_id(&entity).unwrap_or(0);
            Ok(shared
                .borrow()
                .lives
                .get(&id)
                .is_some_and(|l| l.dead_since.is_some()))
        });
    }
    // SARE: revive a player now (with `sv_respawnTime 0`, scripts decide when).
    func!(g, "RespawnPlayer", shared, name, |_lua, player: Value| {
        Ok(player_id(&player).is_some_and(|id| crate::combat::respawn(&shared, id)))
    });
    func!(g, "SetEntityHeading", shared, name, |_lua,
                                                (entity, value): (
        Value,
        f32
    )| {
        if let Some(e) = server_entity(&shared, &entity) {
            shared
                .borrow_mut()
                .entities
                .set_heading(e.state.handle, value);
            crate::vehicles::moved(&shared, e.state.handle);
        } else if let Some(id) = player_id(&entity) {
            send_client(&shared, Some(id), "__sare:setHeading", &[value.into()]);
        }
        Ok(())
    });

    func!(g, "FreezeEntityPosition", shared, name, |_lua,
                                                    (
        entity,
        frozen,
    ): (
        Value,
        Value
    )| {
        let frozen = !matches!(
            frozen,
            Value::Nil | Value::Boolean(false) | Value::Integer(0)
        );
        let id = player_id(&entity);
        if server_entity(&shared, &entity).is_some() {
            let fields = [("frozen".to_string(), frozen.into())]
                .into_iter()
                .collect();
            let side = sa_lua::vehicle::Side::Server;
            crate::vehicles::change(&shared, id.unwrap_or(0), side, &fields);
        } else if id.is_some() {
            send_client(&shared, id, "__sare:freeze", &[frozen.into()]);
        }
        Ok(())
    });

    sa_lua::add_clocks(&lua, &g.get("os")?)?;
    lua.load(format!(
        "{}\n{}\n{}",
        sa_lua::COMMON_PRELUDE,
        include_str!("prelude.lua"),
        sa_lua::vehicle::PRELUDE,
    ))
    .set_name("@citizen:/scripting/lua/scheduler.lua")
    .exec()?;
    Ok(lua)
}
