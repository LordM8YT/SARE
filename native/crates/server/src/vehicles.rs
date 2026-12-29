//! Players driving server vehicles (`CreateVehicle`). A player asks to get
//! in with [`ENTER`]; the server checks the vehicle is near, free and in
//! their routing bucket, lets resources refuse through the cancellable
//! `sare:enteringVehicle` event, and answers with [`GRANTED`]. While driven,
//! the vehicle is the driver's own synced car: other players see it through
//! the driver's pose, and the server entity follows that pose. On exit
//! ([`EXIT`]), disconnect or when the driver stops driving, the entity is
//! left where the car stopped and everyone gets it again.
use crate::natives::{send_client, world_position};
use crate::script::{self, Shared};
use sa_lua::vehicle::{self, Side, CHANGE, KEY};
use sa_net::entities::{EntityKind, ModelRef};
use serde_json::{json, Value as Json};
use std::time::{Duration, Instant};

/// Client -> server: `[handle]`, the player wants to drive this vehicle.
pub const ENTER: &str = "__sare:enterVehicle";
/// Client -> server: `[handle]`, the player got out.
pub const EXIT: &str = "__sare:exitVehicle";
/// Client -> server: `[handle]`, a script in the player's game deletes the
/// vehicle they drive or drove last, or an entity they control.
pub const DELETE: &str = "__sare:deleteEntity";
/// Server -> client: `[handle, model, x, y, z, heading, colour or null]`.
pub const GRANTED: &str = "__sare:vehicleGranted";
/// Server -> client: `[handle, reason]`.
pub const REFUSED: &str = "__sare:vehicleRefused";
/// Server -> client: `[handle]`, get out now (deleted or `TaskLeaveVehicle`).
pub const REVOKED: &str = "__sare:vehicleRevoked";
/// How close a player must be to get in, in metres.
pub const ENTER_RANGE: f32 = 7.0;
/// How long a driver may be out of the car before the server takes it back.
const GRACE: Duration = Duration::from_secs(3);

/// Who drives what: player id -> (handle, last time seen driving).
pub type Drivers = std::collections::BTreeMap<u32, (u32, Instant)>;

fn handle_arg(args: &[Json]) -> Option<u32> {
    args.first()
        .and_then(Json::as_f64)
        .filter(|v| v.is_finite() && *v >= 0.0 && *v <= u32::MAX as f64)
        .map(|v| v as u32)
}

/// Remove an entity; whoever drives it gets out first.
pub fn delete(shared: &Shared, handle: u32) {
    revoke(shared, handle);
    let mut state = shared.borrow_mut();
    if state.entities.delete(handle) {
        state.forget_bag(&format!("entity:{handle}"));
    }
}

/// Handle a vehicle request from a client; false for other events.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    match name {
        ENTER => {
            if let Some(handle) = handle_arg(args) {
                if let Err(reason) = enter(shared, source, handle, true) {
                    send_client(
                        shared,
                        Some(source),
                        REFUSED,
                        &[handle.into(), reason.into()],
                    );
                }
            }
            true
        }
        EXIT => {
            let handle = handle_arg(args);
            let current = shared.borrow().drivers.get(&source).map(|d| d.0);
            if current.is_some() && current == handle {
                release(shared, source);
            }
            true
        }
        DELETE => {
            let handle = handle_arg(args);
            if let Some(handle) = handle.filter(|h| in_charge(shared, *h) == source) {
                delete(shared, handle);
            }
            true
        }
        CHANGE => {
            let handle = handle_arg(args);
            let handle = handle.filter(|h| in_charge(shared, *h) == source);
            if let (Some(handle), Some(Json::Object(fields))) = (handle, args.get(1)) {
                change(shared, handle, Side::Driver, fields);
            }
            true
        }
        _ => false,
    }
}

/// The player whose game speaks for an entity: its driver, who controls it, or
/// who drove it last and is still here. 0 = nobody.
pub fn in_charge(shared: &Shared, handle: u32) -> u32 {
    let state = shared.borrow();
    let Some(entity) = state.entities.get(handle) else {
        return 0;
    };
    let last = entity.last_driver;
    let here = state.peers.iter().any(|p| p.id == last);
    match (entity.driver, entity.owner) {
        (Some(driver), _) => driver,
        (None, 0) if here => last,
        (None, owner) => owner,
    }
}

/// What scripts keep on a vehicle (`sa_lua::vehicle`); `None` for anything
/// that is not one.
pub fn state(shared: &Shared, handle: u32) -> Option<Json> {
    let state = shared.borrow();
    state
        .bags
        .get(&format!("entity:{handle}"))?
        .get(KEY)
        .cloned()
}
/// A new vehicle gets its plate and a full tank.
pub fn created(shared: &Shared, handle: u32, model: &ModelRef) {
    let model = match model {
        ModelRef::Name(name) => sa_lua::cfxlua::joaat(name).into(),
        ModelRef::Hash(hash) => *hash,
    };
    let state = vehicle::new(model, handle);
    script::set_bag(shared, &format!("entity:{handle}"), KEY, state, true);
}
/// Change some of it, and tell every game.
pub fn change(shared: &Shared, handle: u32, side: Side, fields: &serde_json::Map<String, Json>) {
    let Some(before) = state(shared, handle) else {
        return;
    };
    let mut after = before.clone();
    for (field, value) in fields {
        vehicle::change(&mut after, side, field, value);
    }
    if after != before {
        script::set_bag(shared, &format!("entity:{handle}"), KEY, after, true);
    }
}
/// Paint it, or give it back the paint of its model.
pub fn paint(shared: &Shared, handle: u32, color: Option<[u8; 3]>) {
    shared.borrow_mut().entities.set_color(handle, color);
    set(shared, handle, json!({ "color": color }));
}
fn set(shared: &Shared, handle: u32, fields: Json) {
    if let Json::Object(fields) = fields {
        change(shared, handle, Side::Server, &fields);
    }
}

fn model_json(model: &ModelRef) -> Json {
    match model {
        ModelRef::Name(name) => Json::from(name.as_str()),
        ModelRef::Hash(hash) => Json::from(*hash),
    }
}

/// Seat `player` in vehicle `handle`. `checked` applies the distance check
/// and the `sare:enteringVehicle` event (scripts warping a player skip them).
pub fn enter(shared: &Shared, player: u32, handle: u32, checked: bool) -> Result<(), &'static str> {
    let session = shared.borrow().session.clone();
    let bucket = session.as_ref().map_or(0, |s| s.routing_bucket(player));
    let (entity, pose) = {
        let state = shared.borrow();
        let entity = state
            .entities
            .get(handle)
            .cloned()
            .ok_or("That vehicle is gone.")?;
        let pose = state
            .peers
            .iter()
            .find(|p| p.id == player)
            .map(|p| p.pose)
            .ok_or("Not connected.")?;
        (entity, pose)
    };
    if entity.state.kind != EntityKind::Vehicle || entity.bucket != bucket {
        return Err("That vehicle is not here.");
    }
    if entity.driver.is_some_and(|d| d != player) {
        return Err("Someone is driving it.");
    }
    if checked {
        if state(shared, handle).is_some_and(|state| vehicle::locked(&state)) {
            return Err("It is locked.");
        }
        let at = world_position(&pose);
        let gap: f32 = at
            .iter()
            .zip(entity.state.position)
            .map(|(a, b)| (a - b).powi(2))
            .sum::<f32>()
            .sqrt();
        if gap > ENTER_RANGE {
            return Err("Too far away.");
        }
        if shared.borrow().attached.contains_key(&handle) {
            return Err("That vehicle is being towed.");
        }
        if script::dispatch(
            shared,
            "sare:enteringVehicle",
            player,
            &[handle.into()],
            false,
        ) {
            return Err("You cannot use this vehicle.");
        }
        // A handler may have deleted or taken it meanwhile.
        if shared
            .borrow()
            .entities
            .get(handle)
            .is_none_or(|e| e.driver.is_some_and(|d| d != player))
        {
            return Err("That vehicle is gone.");
        }
    }
    if shared
        .borrow()
        .drivers
        .get(&player)
        .is_some_and(|d| d.0 != handle)
    {
        release(shared, player);
    }
    crate::attach::attach(shared, handle, None);
    // A script may seat a player from across the street: not a teleport hack.
    if let Some(session) = session.filter(|_| !checked) {
        let to = crate::natives::runtime_position(entity.state.position);
        session.approve_teleport(player, Some(to));
    }
    {
        let mut state = shared.borrow_mut();
        state.entities.set_driver(handle, Some(player));
        state.drivers.insert(player, (handle, Instant::now()));
    }
    // Before the car itself, so that the game knows its state in time.
    set(shared, handle, json!({ "driver": player, "engine": true }));
    grant(shared, player, handle);
    script::dispatch(
        shared,
        "sare:vehicleEntered",
        player,
        &[handle.into()],
        false,
    );
    Ok(())
}

/// Put `player` behind the wheel where the server has the vehicle.
fn grant(shared: &Shared, player: u32, handle: u32) {
    let Some(entity) = shared.borrow().entities.get(handle).cloned() else {
        return;
    };
    let [x, y, z] = entity.state.position;
    let color = entity
        .state
        .color
        .map_or(Json::Null, |c| Json::from(c.to_vec()));
    send_client(
        shared,
        Some(player),
        GRANTED,
        &[
            handle.into(),
            model_json(&entity.state.model),
            x.into(),
            y.into(),
            z.into(),
            entity.state.heading.into(),
            color,
        ],
    );
}
/// The server moved a vehicle: its driver's car goes along, or it would be
/// pulled back to where the driver says it is.
pub fn moved(shared: &Shared, handle: u32) {
    let (driver, session, to) = {
        let state = shared.borrow();
        let Some(entity) = state.entities.get(handle) else {
            return;
        };
        let to = crate::natives::runtime_position(entity.state.position);
        (entity.driver, state.session.clone(), to)
    };
    let Some(driver) = driver else { return };
    if let Some(session) = session {
        session.approve_teleport(driver, Some(to));
    }
    grant(shared, driver, handle);
}

/// Take `player` out of their vehicle and give it back to everyone where
/// it stopped.
pub fn release(shared: &Shared, player: u32) {
    let Some((handle, _)) = shared.borrow_mut().drivers.remove(&player) else {
        return;
    };
    let released = shared.borrow_mut().entities.set_driver(handle, None);
    set(shared, handle, json!({ "driver": 0, "engine": false }));
    if released {
        script::dispatch(
            shared,
            "sare:vehicleExited",
            player,
            &[handle.into()],
            false,
        );
    }
}

/// Tell the driver of `handle`, if any, to get out (before deleting it).
pub fn revoke(shared: &Shared, handle: u32) {
    let driver = shared
        .borrow()
        .drivers
        .iter()
        .find(|(_, d)| d.0 == handle)
        .map(|(p, _)| *p);
    if let Some(player) = driver {
        send_client(shared, Some(player), REVOKED, &[handle.into()]);
        release(shared, player);
    }
}

/// The vehicle a player sits in, at the wheel or not; 0 for none.
pub fn vehicle_of(state: &script::State, player: u32) -> u32 {
    let mut peers = state.peers.iter().filter(|p| p.id == player);
    let ride = peers.next().and_then(|p| p.pose.ride);
    let driver = ride.map_or(player, |ride| ride.owner);
    state.drivers.get(&driver).map_or(0, |d| d.0)
}
/// Who sits on a passenger seat (1-3) of a vehicle; 0 for nobody.
pub fn passenger(state: &script::State, vehicle: u32, seat: u8) -> u32 {
    let there = state.peers.iter().find(|p| {
        let ride = p.pose.ride.filter(|ride| ride.seat == seat);
        ride.is_some_and(|ride| state.drivers.get(&ride.owner).map(|d| d.0) == Some(vehicle))
    });
    there.map_or(0, |p| p.id)
}
/// Every frame: driven vehicles follow their driver's car; drivers who left
/// or stopped driving give their vehicle back.
pub fn track(shared: &Shared) {
    let drivers: Vec<(u32, (u32, Instant))> = shared
        .borrow()
        .drivers
        .iter()
        .map(|(p, d)| (*p, *d))
        .collect();
    for (player, (handle, seen)) in drivers {
        let pose = shared
            .borrow()
            .peers
            .iter()
            .find(|p| p.id == player)
            .map(|p| p.pose);
        let gone = shared.borrow().entities.get(handle).is_none();
        match pose {
            _ if gone => {
                shared.borrow_mut().drivers.remove(&player);
            }
            Some(pose) if pose.driving => {
                let car = pose.vehicle.map_or(
                    (world_position(&pose), crate::natives::heading(&pose)),
                    |v| {
                        let as_pose = sa_net::Pose {
                            position: v.position,
                            yaw: v.yaw,
                            ..Default::default()
                        };
                        (world_position(&as_pose), crate::natives::heading(&as_pose))
                    },
                );
                let mut state = shared.borrow_mut();
                state.entities.follow(handle, car.0, car.1);
                state.drivers.insert(player, (handle, Instant::now()));
            }
            Some(_) if seen.elapsed() < GRACE => {}
            _ => release(shared, player),
        }
    }
}
