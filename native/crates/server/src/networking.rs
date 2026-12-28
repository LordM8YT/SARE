//! Networking for resources: who controls an entity, server-checked
//! interactions with entities, broken connections and the natives for them.
//!
//! A game only asks. For every request the server checks that the entity
//! exists, is in the player's instance and within reach, and that the player
//! is alive, before a script hears of it; the first of two players who use
//! the same thing at once wins.
use crate::entities::{Interaction, CONTROL_RANGE};
use crate::natives::{player_id, send_client, server_entity, world_position};
use crate::script::{self, out, Shared};
use mlua::{Lua, Table, Value};
use sa_net::LinkChange;
use serde_json::{json, Value as Json};
use std::time::{Duration, Instant};

/// Client -> server: `[handle]`, the player wants to control the entity.
pub const REQUEST_CONTROL: &str = "__sare:requestControl";
/// Client -> server: `[handle]`, the player lets go of it.
pub const RELEASE_CONTROL: &str = "__sare:releaseControl";
/// Client -> server: `[handle]`, the player uses the entity.
pub const INTERACT: &str = "__sare:interactEntity";
/// Server -> client: `[handle, reason]`, a request the server refused.
pub const REFUSED: &str = "__sare:entityRefused";
/// State bag key with the entity's interaction, for the prompt.
pub const INTERACTION_KEY: &str = "sare:interaction";
/// The player may have moved since the server last heard, metres.
const SLACK: f32 = 1.5;
/// Shortest time between two uses by one player.
const USE_INTERVAL: Duration = Duration::from_millis(250);
/// How often entities are taken back from players who are gone or far away.
const RECLAIM: Duration = Duration::from_millis(250);

#[derive(Default)]
pub struct Requests {
    last_use: std::collections::BTreeMap<u32, Instant>,
    reclaimed: Option<Instant>,
}

/// Where a living player is, if they can reach `handle` within `distance`.
fn reach(shared: &Shared, player: u32, handle: u32, distance: f32) -> Result<(), &'static str> {
    let state = shared.borrow();
    let entity = state
        .entities
        .get(handle)
        .filter(|e| e.driver.is_none())
        .ok_or("gone")?;
    let peer = state
        .peers
        .iter()
        .find(|p| p.id == player)
        .ok_or("not connected")?;
    let bucket = state.session.as_ref().map(|s| s.routing_bucket(player));
    if bucket != Some(entity.bucket) {
        return Err("gone");
    }
    let dead = |l: &crate::combat::Life| l.dead_since.is_some();
    if state.lives.get(&player).is_some_and(dead) {
        return Err("dead");
    }
    let at = world_position(&peer.pose);
    let gap = at.iter().zip(entity.state.position);
    let gap = gap.map(|(a, b)| (a - b).powi(2)).sum::<f32>().sqrt();
    if gap > distance + SLACK {
        return Err("too far away");
    }
    Ok(())
}

fn request_control(shared: &Shared, player: u32, handle: u32) -> Result<(), &'static str> {
    reach(shared, player, handle, CONTROL_RANGE)?;
    let check = |shared: &Shared| {
        let state = shared.borrow();
        let entity = state.entities.get(handle).ok_or("gone")?;
        match entity.owner {
            _ if !entity.controllable => Err("not controllable"),
            0 => Ok(false),
            owner if owner == player => Ok(true),
            _ => Err("taken"),
        }
    };
    if check(shared)? {
        return Ok(());
    }
    if script::dispatch(
        shared,
        "sare:entityControlRequested",
        player,
        &[handle.into()],
        false,
    ) {
        return Err("refused");
    }
    // A handler may have deleted it or given it to someone.
    if !check(shared)? && !shared.borrow_mut().entities.set_owner(handle, player) {
        return Err("too many");
    }
    Ok(())
}

fn interact(shared: &Shared, player: u32, handle: u32) -> Result<(), &'static str> {
    let now = Instant::now();
    let (interaction, last_used) = {
        let state = shared.borrow();
        let entity = state.entities.get(handle).ok_or("gone")?;
        let interaction = entity.interaction.clone().ok_or("not usable")?;
        (interaction, entity.last_used)
    };
    let driving = |p: &sa_net::Peer| p.id == player && p.pose.driving;
    if shared.borrow().peers.iter().any(driving) {
        return Err("on foot only");
    }
    reach(shared, player, handle, interaction.distance)?;
    if last_used.is_some_and(|at| now - at < interaction.cooldown) {
        return Err("busy");
    }
    {
        let mut state = shared.borrow_mut();
        let last = state.requests.last_use.insert(player, now);
        if last.is_some_and(|at| now - at < USE_INTERVAL) {
            return Err("too fast");
        }
        state.entities.used(handle, now);
    }
    script::dispatch(
        shared,
        "sare:entityInteract",
        player,
        &[handle.into()],
        false,
    );
    Ok(())
}

/// Handle a request from a game; false for other events.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    if ![REQUEST_CONTROL, RELEASE_CONTROL, INTERACT].contains(&name) {
        return false;
    }
    let handle = args.first().and_then(Json::as_u64);
    let Some(handle) = handle.and_then(|h| u32::try_from(h).ok()) else {
        return true;
    };
    let result = match name {
        REQUEST_CONTROL => request_control(shared, source, handle),
        INTERACT => interact(shared, source, handle),
        _ => {
            let mut state = shared.borrow_mut();
            if state
                .entities
                .get(handle)
                .is_some_and(|e| e.owner == source)
            {
                state.entities.set_owner(handle, 0);
            }
            Ok(())
        }
    };
    if let Err(reason) = result {
        send_client(
            shared,
            Some(source),
            REFUSED,
            &[handle.into(), reason.into()],
        );
    }
    true
}

/// Every frame: broken and restored connections, moves by owners, entities
/// with a velocity, and control that ended.
pub fn tick(shared: &Shared, session: &sa_net::Session) {
    for (player, change) in session.take_link_changes() {
        let (text, event) = match change {
            LinkChange::Lost => ("lost the connection", "sare:playerInterrupted"),
            LinkChange::Back => ("is back", "sare:playerResumed"),
        };
        let name = {
            let state = shared.borrow();
            let peer = state.peers.iter().find(|p| p.id == player);
            peer.map_or_else(|| format!("player {player}"), |p| p.name.clone())
        };
        out(shared, format!("Player {name} ({player}) {text}."));
        // A player who does not come back in time left for this reason.
        match change {
            LinkChange::Lost => {
                let mut state = shared.borrow_mut();
                let why = state.leaving.entry(player);
                why.or_insert_with(|| "Lost connection".into());
            }
            LinkChange::Back => {
                shared.borrow_mut().leaving.remove(&player);
            }
        }
        if change == LinkChange::Lost {
            // Nobody steers what they control any more.
            let mut state = shared.borrow_mut();
            for handle in state.entities.owned(player) {
                state.entities.set_owner(handle, 0);
            }
        }
        script::dispatch(shared, event, player, &[Json::from(player)], false);
    }
    let now = Instant::now();
    let changes = {
        let mut state = shared.borrow_mut();
        let state = &mut *state;
        for (owner, to) in session.take_entity_moves() {
            state.entities.owner_move(owner, &to, now);
        }
        state.entities.advance(now);
        let last = state.requests.reclaimed;
        if last.is_none_or(|at| now - at >= RECLAIM) {
            state.requests.reclaimed = Some(now);
            let peers = &state.peers;
            state.entities.reclaim(|player| {
                let peer = peers.iter().find(|p| p.id == player)?;
                Some((session.routing_bucket(player), world_position(&peer.pose)))
            });
            state
                .requests
                .last_use
                .retain(|id, _| peers.iter().any(|p| p.id == *id));
        }
        state.entities.take_owner_changes()
    };
    for c in changes {
        script::dispatch(
            shared,
            "sare:entityOwnerChanged",
            0,
            &[c.handle.into(), c.owner.into(), c.previous.into()],
            false,
        );
    }
}

/// The natives of this module.
pub fn natives(lua: &Lua, shared: &Shared) -> mlua::Result<()> {
    let g = lua.globals();
    macro_rules! native {
        ($name:expr, |$shared:ident, $args:tt : $ty:ty| $body:expr) => {{
            let $shared = shared.clone();
            g.set($name, lua.create_function(move |_, $args: $ty| Ok($body))?)?;
        }};
    }
    // An entity argument that is a server entity, as its handle.
    fn handle(shared: &Shared, entity: &Value) -> Option<u32> {
        server_entity(shared, entity).map(|e| e.state.handle)
    }
    native!("SetEntityVelocity", |shared,
                                  (entity, x, y, z): (
        Value,
        f32,
        f32,
        f32
    )| {
        handle(&shared, &entity)
            .is_some_and(|h| shared.borrow_mut().entities.set_velocity(h, [x, y, z]))
    });
    {
        let shared = shared.clone();
        g.set(
            "GetEntityVelocity",
            lua.create_function(move |lua, entity: Value| {
                let velocity = server_entity(&shared, &entity).map_or([0.0; 3], |e| e.velocity);
                crate::natives::vector3(lua, velocity)
            })?,
        )?;
    }
    native!("SetEntityDistanceCullingRadius", |shared,
                                               (entity, radius): (
        Value,
        f32
    )| {
        handle(&shared, &entity).is_some_and(|h| shared.borrow_mut().entities.set_range(h, radius))
    });
    native!("NetworkGetEntityOwner", |shared, entity: Value| {
        server_entity(&shared, &entity).map_or_else(
            // A player's ped belongs to that player.
            || player_id(&entity).unwrap_or(0),
            |e| crate::vehicles::in_charge(&shared, e.state.handle),
        )
    });
    // SARE: hand control to a player (0 takes it back).
    native!("NetworkSetEntityOwner", |shared,
                                      (entity, player): (
        Value,
        Value
    )| {
        let owner = player_id(&player).unwrap_or(0);
        let here = owner == 0 || shared.borrow().peers.iter().any(|p| p.id == owner);
        let free = server_entity(&shared, &entity).filter(|e| e.driver.is_none());
        match free {
            Some(e) if here => shared
                .borrow_mut()
                .entities
                .set_owner(e.state.handle, owner),
            _ => false,
        }
    });
    // SARE: whether players may take control with NetworkRequestControlOfEntity.
    native!(
        "SetEntityControllable",
        |shared, (entity, on): (Value, bool)| {
            handle(&shared, &entity)
                .is_some_and(|h| shared.borrow_mut().entities.set_controllable(h, on))
        }
    );
    // SARE: SetEntityInteraction(entity, { label, distance, cooldown }) lets
    // players use it (E); nil turns it off.
    {
        let shared = shared.clone();
        g.set(
            "SetEntityInteraction",
            lua.create_function(move |_, (entity, options): (Value, Option<Table>)| {
                let Some(handle) = handle(&shared, &entity) else {
                    return Ok(false);
                };
                let interaction = match options {
                    None => None,
                    Some(options) => Some(read_interaction(&options)?),
                };
                let prompt = interaction.as_ref().map_or(
                    Json::Null,
                    |i| json!({ "label": i.label, "distance": i.distance }),
                );
                shared
                    .borrow_mut()
                    .entities
                    .set_interaction(handle, interaction);
                let bag = format!("entity:{handle}");
                script::set_bag(&shared, &bag, INTERACTION_KEY, prompt, true);
                Ok(true)
            })?,
        )?;
    }
    // SARE: { ping, loss, udp, connected } of a player's connection.
    {
        let shared = shared.clone();
        g.set(
            "GetPlayerConnection",
            lua.create_function(move |lua, player: Value| {
                let Some(link) = crate::natives::link(&shared, &player) else {
                    return Ok(Value::Nil);
                };
                let table = lua.create_table()?;
                table.set("ping", link.ping)?;
                table.set("loss", link.loss)?;
                table.set("udp", link.udp)?;
                table.set("connected", link.connected)?;
                Ok(Value::Table(table))
            })?,
        )?;
    }
    Ok(())
}

fn read_interaction(options: &Table) -> mlua::Result<Interaction> {
    let label: Option<String> = options.get("label")?;
    let label: String = label
        .unwrap_or_else(|| "Use".into())
        .chars()
        .filter(|c| !c.is_control())
        .take(64)
        .collect();
    let distance = options.get::<Option<f32>>("distance")?.unwrap_or(2.5);
    let cooldown = options.get::<Option<f64>>("cooldown")?.unwrap_or(500.0);
    if !distance.is_finite() || !cooldown.is_finite() {
        return Err(mlua::Error::runtime(
            "distance and cooldown must be numbers",
        ));
    }
    Ok(Interaction {
        label,
        distance: distance.clamp(0.5, 50.0),
        cooldown: Duration::from_millis(cooldown.clamp(0.0, 3_600_000.0) as u64),
    })
}
