//! The server's entities as client scripts see them, and the ones this
//! player controls: a script moves those here at once, the game shows them
//! there and tells the server, which has the last word.
use super::{player, push, Host, Output, Shared, SharedRef};
use mlua::{Function, Lua, Value};
use serde_json::{json, Value as Json};
use std::collections::{btree_map::Entry, BTreeMap};

/// State bag key with what the server lets players do with an entity.
const INTERACTION_KEY: &str = "sare:interaction";
/// Shortest time between two requests for control of one entity.
const ASK_EVERY_MS: i64 = 500;

/// One server entity this frame, in San Andreas world coordinates.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct EntityView {
    pub handle: u32,
    /// 1 ped, 2 vehicle, 3 object.
    pub kind: u8,
    /// Name hash or model ID.
    pub model: i64,
    pub position: [f32; 3],
    pub heading: f32,
    /// Metres a second.
    pub velocity: [f32; 3],
    /// The player who controls it; 0 = the server.
    pub owner: u32,
    pub epoch: u32,
}
/// The connection to the server.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct NetworkView {
    pub ping: u32,
    /// Share of updates lost, 0-1.
    pub loss: f32,
    pub udp: bool,
    /// False while the game tries to come back.
    pub connected: bool,
}
#[derive(Default)]
pub(super) struct Entities {
    /// What this player controls, where scripts moved it.
    controlled: BTreeMap<u32, EntityView>,
    /// When control was last asked for.
    asked: BTreeMap<u32, i64>,
}

fn number(value: &Value) -> Option<u32> {
    match value {
        Value::Integer(i) => u32::try_from(*i).ok(),
        Value::Number(n) if *n >= 0.0 => Some(*n as u32),
        Value::String(s) => s.to_str().ok()?.trim().parse().ok(),
        _ => None,
    }
}
impl Shared {
    fn entity(&self, handle: u32) -> Option<&EntityView> {
        let own = self.entities.controlled.get(&handle);
        own.or_else(|| self.view.entities.iter().find(|e| e.handle == handle))
    }
    /// Follow the server: what is ours starts where the server has it, and
    /// starts over when the server overruled us.
    pub(super) fn follow_entities(&mut self, seconds: f32) {
        let local = self.view.local_id;
        let mine = self.view.entities.iter().filter(|e| e.owner == local);
        let mut controlled = BTreeMap::new();
        for server in mine.filter(|_| local != 0) {
            let mut own = match self.entities.controlled.remove(&server.handle) {
                Some(own) if own.epoch == server.epoch => own,
                _ => server.clone(),
            };
            for (p, v) in own.position.iter_mut().zip(own.velocity) {
                *p += v * seconds;
            }
            controlled.insert(server.handle, own);
        }
        self.entities.controlled = controlled;
        let now = self.now_ms;
        self.entities.asked.retain(|_, at| now - *at < ASK_EVERY_MS);
    }
}
impl Host {
    /// Where the entities this player controls are, for the server and to
    /// draw them.
    pub fn controlled(&self) -> Vec<EntityView> {
        let state = self.shared.borrow();
        state.entities.controlled.values().cloned().collect()
    }
    /// The nearest entity the player at `position` can use, and its label.
    pub fn interaction(&self, position: [f32; 3]) -> Option<(u32, String)> {
        let state = self.shared.borrow();
        let reach = |(name, bag): (&String, &BTreeMap<String, Json>)| {
            let handle = name.strip_prefix("entity:")?.parse().ok()?;
            let what = bag.get(INTERACTION_KEY)?;
            let entity = state.entity(handle)?;
            let gap = entity.position.iter().zip(position);
            let gap = gap.map(|(a, b)| (a - b).powi(2)).sum::<f32>().sqrt();
            (gap <= what["distance"].as_f64()? as f32)
                .then(|| Some((gap, handle, what["label"].as_str()?.to_string())))?
        };
        let near = state.bags.iter().filter_map(reach);
        near.min_by(|a, b| a.0.total_cmp(&b.0))
            .map(|(_, handle, label)| (handle, label))
    }
}

fn ask(shared: &SharedRef, name: &str, handle: u32) {
    push(
        shared,
        Output::ServerEvent {
            name: name.into(),
            payload: json!([handle]).to_string(),
        },
    );
}
/// Use an entity, if the server agrees.
pub const INTERACT: &str = "__sare:interactEntity";
const REQUEST: &str = "__sare:requestControl";
const RELEASE: &str = "__sare:releaseControl";

pub(super) fn natives(lua: &Lua, shared: &SharedRef) -> mlua::Result<()> {
    let g = lua.globals();
    macro_rules! native {
        ($name:expr, |$shared:ident, $args:tt : $ty:ty| $body:expr) => {{
            let $shared = shared.clone();
            g.set($name, lua.create_function(move |_, $args: $ty| Ok($body))?)?;
        }};
    }
    /// Read something of a server entity, or `None` for players and unknowns.
    fn read<T>(shared: &SharedRef, id: &Value, get: impl FnOnce(&EntityView) -> T) -> Option<T> {
        let state = shared.borrow();
        state.entity(number(id)?).map(get)
    }
    /// Change an entity this player controls.
    fn change(shared: &SharedRef, id: &Value, set: impl FnOnce(&mut EntityView)) -> bool {
        let Some(handle) = number(id) else {
            return false;
        };
        let mut state = shared.borrow_mut();
        state
            .entities
            .controlled
            .get_mut(&handle)
            .map(set)
            .is_some()
    }
    fn vector(lua: &Lua, [x, y, z]: [f32; 3]) -> mlua::Result<Value> {
        let make: Function = lua.globals().get("vector3")?;
        make.call((x, y, z))
    }
    // Scripts read back at once what they set, as in FiveM.
    let turn_me = |shared: &SharedRef, set: &dyn Fn(&mut super::PlayerView)| {
        let mut state = shared.borrow_mut();
        let id = state.view.local_id;
        if let Some(me) = state.view.players.iter_mut().find(|p| p.id == id) {
            set(me);
        }
    };
    let is_me = |shared: &SharedRef, id: &Value| {
        player(shared, id).is_some_and(|p| p.id == shared.borrow().view.local_id)
    };

    // As the hash literal `name` gives, to compare with GetEntityModel.
    native!("GetHashKey", |_shared, name: String| {
        i64::from(crate::cfxlua::joaat(&name))
    });
    native!("DoesEntityExist", |shared, id: Value| {
        player(&shared, &id).is_some() || read(&shared, &id, |_| ()).is_some()
    });
    native!("GetEntityType", |shared, id: Value| {
        let kind = read(&shared, &id, |e| e.kind);
        kind.unwrap_or_else(|| player(&shared, &id).is_some().into())
    });
    native!("GetEntityModel", |shared, id: Value| {
        read(&shared, &id, |e| e.model).unwrap_or(0)
    });
    native!("GetEntityHeading", |shared, id: Value| {
        let heading = read(&shared, &id, |e| e.heading);
        heading.unwrap_or_else(|| player(&shared, &id).map_or(0.0, |p| p.heading))
    });
    native!("GetEntitySpeed", |shared, id: Value| {
        read(&shared, &id, |e| {
            e.velocity.iter().map(|v| v * v).sum::<f32>().sqrt()
        })
        .unwrap_or(0.0)
    });
    for (name, velocity) in [("GetEntityCoords", false), ("GetEntityVelocity", true)] {
        let shared = shared.clone();
        g.set(
            name,
            lua.create_function(move |lua, id: Value| {
                let of = |e: &EntityView| if velocity { e.velocity } else { e.position };
                let at = read(&shared, &id, of).or_else(|| {
                    let player = player(&shared, &id).filter(|_| !velocity);
                    player.map(|p| p.position)
                });
                vector(lua, at.unwrap_or_default())
            })?,
        )?;
    }
    // The player themselves, or an entity they control.
    for name in ["SetEntityCoords", "SetEntityCoordsNoOffset"] {
        native!(name, |shared, (id, x, y, z): (Value, f32, f32, f32)| {
            let to = [x, y, z];
            if to.iter().all(|v| v.is_finite() && v.abs() < 100_000.0) {
                if is_me(&shared, &id) {
                    push(&shared, Output::Teleport(to));
                    turn_me(&shared, &|me| me.position = to);
                } else {
                    change(&shared, &id, |e| e.position = to);
                }
            }
        });
    }
    native!("SetEntityHeading", |shared, (id, to): (Value, f32)| {
        if to.is_finite() {
            if is_me(&shared, &id) {
                push(&shared, Output::Heading(to));
                turn_me(&shared, &|me| me.heading = to.rem_euclid(360.0));
            } else {
                change(&shared, &id, |e| e.heading = to.rem_euclid(360.0));
            }
        }
    });
    native!("SetEntityVelocity", |shared,
                                  (id, x, y, z): (
        Value,
        f32,
        f32,
        f32
    )| {
        if [x, y, z].iter().all(|v| v.is_finite()) {
            let to = [x, y, z].map(|v| v.clamp(-200.0, 200.0));
            change(&shared, &id, |e| e.velocity = to);
        }
    });
    // CVehicle, CPed (players included) and CObject.
    native!("GetGamePool", |shared, pool: String| {
        let kind = match pool.as_str() {
            "CPed" => 1,
            "CVehicle" => 2,
            "CObject" => 3,
            _ => 0,
        };
        let state = shared.borrow();
        let players = state.view.players.iter().filter(|_| kind == 1);
        let entities = state.view.entities.iter().filter(|e| e.kind == kind);
        let all = players.map(|p| p.id).chain(entities.map(|e| e.handle));
        all.collect::<Vec<u32>>()
    });
    // Network IDs are the handles.
    for name in [
        "NetworkGetNetworkIdFromEntity",
        "NetworkGetEntityFromNetworkId",
    ] {
        native!(name, |shared, id: Value| {
            let found = read(&shared, &id, |e| e.handle);
            found
                .or_else(|| player(&shared, &id).map(|p| p.id))
                .unwrap_or(0)
        });
    }
    native!("NetworkDoesNetworkIdExist", |shared, id: Value| {
        player(&shared, &id).is_some() || read(&shared, &id, |_| ()).is_some()
    });
    native!("NetworkGetEntityOwner", |shared, id: Value| {
        let owner = read(&shared, &id, |e| e.owner);
        owner.unwrap_or_else(|| player(&shared, &id).map_or(0, |p| p.id))
    });
    native!("NetworkHasControlOfEntity", |shared, id: Value| {
        is_me(&shared, &id) || change(&shared, &id, |_| ())
    });
    // True once the player has control: call it until then, as in FiveM.
    native!("NetworkRequestControlOfEntity", |shared, id: Value| {
        if is_me(&shared, &id) || change(&shared, &id, |_| ()) {
            true
        } else {
            if let Some(handle) = read(&shared, &id, |e| e.handle) {
                let mut state = shared.borrow_mut();
                let now = state.now_ms;
                // Asking on does not renew the time: `follow_entities` lets
                // it ask again.
                if let Entry::Vacant(entry) = state.entities.asked.entry(handle) {
                    entry.insert(now);
                    drop(state);
                    ask(&shared, REQUEST, handle);
                }
            }
            false
        }
    });
    // SARE: let go of it.
    native!("NetworkReleaseControlOfEntity", |shared, id: Value| {
        if let Some(handle) = number(&id).filter(|_| change(&shared, &id, |_| ())) {
            ask(&shared, RELEASE, handle);
        }
    });
    // SARE: use an entity (`SetEntityInteraction`), like pressing E at it.
    native!("InteractWithEntity", |shared, id: Value| {
        if let Some(handle) = read(&shared, &id, |e| e.handle) {
            ask(&shared, INTERACT, handle);
        }
    });
    // SARE: { ping, loss, udp, connected }.
    {
        let shared = shared.clone();
        g.set(
            "GetNetworkStatus",
            lua.create_function(move |lua, ()| {
                let network = shared.borrow().view.network;
                let table = lua.create_table()?;
                table.set("ping", network.ping)?;
                table.set("loss", network.loss)?;
                table.set("udp", network.udp)?;
                table.set("connected", network.connected)?;
                Ok(table)
            })?,
        )?;
    }
    Ok(())
}
