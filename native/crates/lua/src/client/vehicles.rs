//! Server vehicles as this player's scripts see them: their state (plate,
//! lock, engine, fuel, damage) and the ones being driven, which the server
//! does not send as entities because they are their driver's own car.
//!
//! A script's change shows here at once. The server takes it only from the
//! driver, or from who drove it last while it stands empty, and passes it on;
//! anyone else's stays on their own machine.
use super::{push, EntityView, Host, Output, Shared, SharedRef};
use crate::vehicle::{change, locked, upgrades, Side, CHANGE, KEY};
use mlua::{Lua, LuaSerdeExt, Table, Value};
use serde_json::{json, Map, Value as Json};
use std::collections::BTreeMap;

/// Shortest time between two messages about the car, milliseconds.
const TELL_EVERY_MS: i64 = 500;
/// Ask the server to hang an entity on another, or let go of it.
const ATTACH: &str = "__sare:attachEntity";
/// State bag key of what hangs on what.
const ATTACHED: &str = "sare:attached";
/// Ask the server to delete an entity this player drives or controls.
const DELETE: &str = "__sare:deleteEntity";
/// Damage smaller than this is not worth a message.
const DAMAGE_STEP: f32 = 5.0;
/// Fuel (0-100) a car takes, times the scripts' multiplier: a tank lasts
/// 200 km, or 20 with the multiplier of 10 that fuel scripts like.
const FUEL_PER_METRE: f32 = 0.0005;
const FUEL_PER_SECOND: f32 = 0.0005;
/// As dirty as it gets (15) after 20 km.
const DIRT_PER_METRE: f32 = 0.00075;
/// Fuel and dirt change in steps of this.
const WEAR_STEP: f32 = 0.05;

#[derive(Default)]
pub(super) struct Vehicles {
    /// What the server has not been told about the car this player drives.
    untold: Map<String, Json>,
    /// The car it is about, and when the server was last told.
    about: u32,
    told: i64,
    /// `SetFuelConsumptionRateMultiplier`, while scripts want fuel used.
    thirst: Option<f32>,
    /// Fuel and dirt since the last [`WEAR_STEP`].
    used: [f32; 2],
}

fn bag(handle: u32) -> String {
    format!("entity:{handle}")
}
impl Shared {
    pub(super) fn vehicle(&self, handle: u32) -> Option<&Json> {
        self.bags.get(&bag(handle))?.get(KEY)
    }
    /// The driven vehicles, where their drivers are, and news of the
    /// player's own car for the server.
    pub(super) fn follow_vehicles(&mut self, seconds: f32) {
        let driven = self.bags.iter().filter_map(|(name, bag)| {
            let state = bag.get(KEY)?;
            let driver = state["driver"].as_u64().filter(|id| *id != 0)? as u32;
            let handle: u32 = name.strip_prefix("entity:")?.parse().ok()?;
            let player = self.view.players.iter().find(|p| p.id == driver)?;
            let (position, heading, speed) = player.car?;
            let turn = heading.to_radians();
            Some(EntityView {
                handle,
                kind: 2,
                model: state["model"].as_i64().unwrap_or(0),
                position,
                heading,
                velocity: [turn.sin() * speed, -turn.cos() * speed, 0.0],
                owner: driver,
                epoch: 0,
            })
        });
        let known = |e: &EntityView| self.view.entities.iter().any(|k| k.handle == e.handle);
        let driven: Vec<EntityView> = driven.filter(|e| !known(e)).collect();
        self.view.entities.extend(driven);

        let own = self.own_vehicle();
        if self.vehicles.about != own {
            self.vehicles = Vehicles {
                about: own,
                thirst: self.vehicles.thirst,
                ..Vehicles::default()
            };
        }
        let health = self.view.game.vehicle_health;
        let before = self
            .vehicle(self.view.game.vehicle)
            .map(|state| state["engineHealth"].as_f64());
        if let Some(before) = before {
            if (before.unwrap_or(0.0) as f32 - health).abs() >= DAMAGE_STEP {
                self.set_vehicle(own, "engineHealth", &json!(health));
            }
        }
        self.wear(self.view.game.vehicle, seconds);
        if !self.vehicles.untold.is_empty() && self.now_ms - self.vehicles.told >= TELL_EVERY_MS {
            let news = std::mem::take(&mut self.vehicles.untold);
            self.vehicles.told = self.now_ms;
            self.outputs.push(Output::ServerEvent {
                name: CHANGE.into(),
                payload: json!([own, news]).to_string(),
            });
        }
    }
    /// Driving takes fuel, if a script asked for that, and leaves dirt.
    fn wear(&mut self, vehicle: u32, seconds: f32) {
        let mut entities = self.view.entities.iter();
        let speed = entities.find(|e| e.handle == vehicle).map(|e| {
            let [x, y, _] = e.velocity;
            x.hypot(y)
        });
        let runs = |state: &Json| state["engine"] != json!(false);
        let (Some(speed), true) = (speed, self.vehicle(vehicle).is_some_and(runs)) else {
            return;
        };
        let metres = speed * seconds;
        let rate = self.vehicles.thirst.unwrap_or(0.0);
        self.vehicles.used[0] -= (metres * FUEL_PER_METRE + seconds * FUEL_PER_SECOND) * rate;
        self.vehicles.used[1] += metres * DIRT_PER_METRE;
        for (i, field) in ["fuel", "dirt"].into_iter().enumerate() {
            if self.vehicles.used[i].abs() < WEAR_STEP {
                continue;
            }
            let used = std::mem::take(&mut self.vehicles.used[i]);
            let before = self.vehicle(vehicle).and_then(|v| v[field].as_f64());
            let after = (before.unwrap_or(0.0) as f32 + used).max(0.0);
            self.set_vehicle(vehicle, field, &json!(after));
        }
    }
    /// The vehicle this player drives, or drove last.
    fn own_vehicle(&self) -> u32 {
        let me = self.view.players.iter();
        let me = me.clone().find(|p| p.id == self.view.local_id);
        match self.view.game.vehicle {
            _ if me.is_some_and(|me| me.ride.is_some()) => 0,
            0 => self.last_vehicle,
            driven => driven,
        }
    }
    /// Who drives a server vehicle.
    pub(super) fn driver_of(&self, vehicle: u32) -> Option<u32> {
        let driver = self.vehicle(vehicle)?["driver"].as_u64()?;
        u32::try_from(driver).ok().filter(|id| *id != 0)
    }
    /// The server vehicle a player sits in, at the wheel or not; 0 for none.
    pub(super) fn vehicle_of(&self, player: u32) -> u32 {
        let ride = self.view.players.iter().find(|p| p.id == player);
        let driver = ride.and_then(|p| p.ride).map_or(player, |(owner, _)| owner);
        let driven = self.bags.iter().find(|(_, bag)| {
            let at_wheel = bag.get(KEY).and_then(|v| v["driver"].as_u64());
            driver != 0 && at_wheel == Some(driver.into())
        });
        let handle = driven.and_then(|(name, _)| name.strip_prefix("entity:")?.parse().ok());
        handle.unwrap_or(0)
    }
    /// Who sits on a passenger seat (1-3) of a server vehicle; 0 for nobody.
    fn passenger(&self, vehicle: u32, seat: u8) -> u32 {
        let Some(driver) = self.driver_of(vehicle) else {
            return 0;
        };
        let mut players = self.view.players.iter();
        let there = players.find(|p| p.ride == Some((driver, seat)));
        there.map_or(0, |p| p.id)
    }
    fn set_vehicle(&mut self, handle: u32, field: &str, value: &Json) {
        let state = self.bags.get_mut(&bag(handle));
        let Some(state) = state.and_then(|bag| bag.get_mut(KEY)) else {
            return;
        };
        let before = state[field].clone();
        // What a script says of a car stays here unless its driver says it.
        if !change(state, Side::Server, field, value) || state[field] == before {
            return;
        }
        let value = state[field].clone();
        if handle == self.own_vehicle() && !matches!(field, "plate" | "driver") {
            self.vehicles.untold.insert(field.into(), value);
        }
    }
}
impl Host {
    /// Whether the doors of a server vehicle are locked, for all this game
    /// knows; the server has the last word.
    pub fn vehicle_locked(&self, handle: u32) -> bool {
        self.shared.borrow().vehicle(handle).is_some_and(locked)
    }
    /// Whether the server holds a vehicle still.
    pub fn vehicle_frozen(&self, handle: u32) -> bool {
        let state = self.shared.borrow();
        state.vehicle(handle).is_some_and(|v| v["frozen"] == true)
    }
    /// Entities that hang on others: which, on what, where seen from there
    /// (right, ahead, up) and how many degrees turned.
    pub fn attached(&self) -> Vec<(u32, u32, [f32; 3], f32)> {
        let state = self.shared.borrow();
        let read = |(name, bag): (&String, &BTreeMap<String, Json>)| {
            let value = bag.get(ATTACHED)?;
            let number = |key: &str| Some(value[key].as_f64()? as f32);
            let handle = name.strip_prefix("entity:")?.parse().ok()?;
            let to = u32::try_from(value["to"].as_u64()?).ok()?;
            let at = [number("x")?, number("y")?, number("z")?];
            Some((handle, to, at, number("turn")?))
        };
        state.bags.iter().filter_map(read).collect()
    }
    /// The player who drives a server vehicle.
    pub fn driver_of(&self, handle: u32) -> Option<u32> {
        let state = self.shared.borrow();
        let driver = state.vehicle(handle)?["driver"].as_u64()?;
        u32::try_from(driver).ok().filter(|id| *id != 0)
    }
    /// Whether its engine runs. One without a state (an older server) does,
    /// and where cars use fuel one with an empty tank does not.
    pub fn vehicle_runs(&self, handle: u32) -> bool {
        let state = self.shared.borrow();
        let empty = |v: &Json| state.vehicles.thirst.is_some() && v["fuel"] == json!(0.0);
        let runs = |v: &Json| v["engine"] != json!(false) && !empty(v);
        state.vehicle(handle).is_none_or(runs)
    }
    /// The paint a script gave it, or `None` in it for the model's own.
    pub fn vehicle_paint(&self, handle: u32) -> Option<Option<[u8; 3]>> {
        let state = self.shared.borrow();
        serde_json::from_value(state.vehicle(handle)?["color"].clone()).ok()
    }
    /// How much better than its model it pulls, runs and brakes.
    pub fn vehicle_upgrades(&self, handle: u32) -> [f32; 3] {
        let state = self.shared.borrow();
        state.vehicle(handle).map_or([1.0; 3], upgrades)
    }
    /// Its health, 0-1000.
    pub fn vehicle_health(&self, handle: u32) -> Option<f32> {
        let state = self.shared.borrow();
        let health = state.vehicle(handle)?["engineHealth"].as_f64()?;
        Some(health as f32)
    }
}

pub(super) fn natives(lua: &Lua, native: &Table, shared: &SharedRef) -> mlua::Result<()> {
    macro_rules! native {
        ($name:expr, |$lua:ident, $shared:ident, $args:tt : $ty:ty| $body:expr) => {{
            let $shared = shared.clone();
            native.set($name, lua.create_function(move |$lua, $args: $ty| $body)?)?;
        }};
    }
    native!(
        "vehicle_get",
        |lua, shared, (handle, field): (Option<i64>, String)| {
            let state = shared.borrow();
            let vehicle = handle.and_then(|h| match u32::try_from(h) {
                Ok(h) => state.vehicle(h),
                Err(_) => state.locals.car(h),
            });
            let value = vehicle.map(|v| &v[&field]).filter(|v| !v.is_null());
            value.map_or(Ok(Value::Nil), |value| lua.to_value(value))
        }
    );
    native!("vehicle_set", |lua,
                            shared,
                            (handle, field, value): (
        Option<i64>,
        String,
        Value
    )| {
        let value: Json = lua.from_value(value)?;
        let Some(handle) = handle else { return Ok(()) };
        let Ok(handle) = u32::try_from(handle) else {
            shared.borrow_mut().locals.set_car(handle, &field, &value);
            return Ok(());
        };
        shared.borrow_mut().set_vehicle(handle, &field, &value);
        let own = shared.borrow().view.game.vehicle == handle;
        if let (true, "engineHealth", Some(health)) = (own, &*field, value.as_f64()) {
            let health = (health as f32).clamp(0.0, 1000.0);
            shared.borrow_mut().view.game.vehicle_health = health;
            push(&shared, Output::VehicleHealth(health));
        }
        Ok(())
    });
    native!("thirst", |_lua, shared, rate: Option<f32>| {
        shared.borrow_mut().vehicles.thirst = rate.map(|r| r.clamp(0.0, 1000.0));
        Ok(())
    });
    native!("vehicle_of", |_lua, shared, player: u32| {
        Ok(shared.borrow().vehicle_of(player))
    });
    native!("passenger", |_lua, shared, (vehicle, seat): (i64, u8)| {
        let vehicle = u32::try_from(vehicle).unwrap_or(0);
        Ok(shared.borrow().passenger(vehicle, seat))
    });
    native!("leave_vehicle", |_lua, shared, (): ()| {
        push(&shared, Output::LeaveVehicle);
        Ok(())
    });
    native!("delete_entity", |_lua, shared, handle: u32| {
        let name = DELETE.into();
        let payload = json!([handle]).to_string();
        push(&shared, Output::ServerEvent { name, payload });
        Ok(())
    });
    native!("attach_entity", |_lua,
                              shared,
                              (handle, to, at, turn): (
        u32,
        Option<u32>,
        Option<[f32; 3]>,
        Option<f32>
    )| {
        let payload = match (to, at) {
            (Some(to), Some([x, y, z])) => json!([handle, to, x, y, z, turn.unwrap_or(0.0)]),
            _ => json!([handle]),
        };
        let (name, payload) = (ATTACH.into(), payload.to_string());
        push(&shared, Output::ServerEvent { name, payload });
        Ok(())
    });
    native!("enter_vehicle", |_lua, shared, handle: u32| {
        let name = "__sare:enterVehicle".into();
        let payload = json!([handle]).to_string();
        push(&shared, Output::ServerEvent { name, payload });
        Ok(())
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::client::{tests::*, GameView, PlayerView, View};

    fn frame(host: &mut Host, driving: bool, health: f32) {
        drive(host, driving, health, 5.0);
    }
    fn drive(host: &mut Host, driving: bool, health: f32, speed: f32) {
        let mut view: View = view();
        view.players[0].car = driving.then_some(([10.0, 20.0, 3.0], 90.0, speed));
        view.players.push(PlayerView {
            id: 9,
            car: Some(([50.0, 20.0, 3.0], 0.0, 0.0)),
            ..PlayerView::default()
        });
        view.game = GameView {
            vehicle: if driving { 70 } else { 0 },
            vehicle_health: health,
            ..GameView::default()
        };
        host.tick(view);
    }
    fn state(driver: u32) -> Json {
        let mut state = crate::vehicle::new(5, 70);
        change(&mut state, Side::Server, "driver", &json!(driver));
        state
    }
    fn news(host: &mut Host) -> Vec<Json> {
        let all = host.take_outputs().into_iter();
        all.filter_map(|o| match o {
            Output::ServerEvent { name, payload } if name == CHANGE => {
                serde_json::from_str(&payload).ok()
            }
            _ => None,
        })
        .collect()
    }

    #[test]
    fn a_crash_throws_out_who_has_no_seat_belt() {
        for (belt, thrown) in [(5.5, true), (44.0, false)] {
            let mut host = Host::new();
            let convar = json!([
                crate::convars::BAG,
                "game_enableFlyThroughWindscreen",
                "true"
            ]);
            let bags = json!([["entity:70", KEY, state(3)], convar]);
            assert!(host.handle_event("__sare:bags", &bags.to_string()));
            drive(&mut host, true, 1000.0, 20.0);
            let script = format!("SetFlyThroughWindscreenParams({belt}, 1.0, 17.0, 10.0)");
            start(&mut host, 1, "belt", &[("client.lua", &script)]);
            let mut left = false;
            for step in 0..7 {
                std::thread::sleep(std::time::Duration::from_millis(60));
                let (health, speed) = if step < 3 {
                    (1000.0, 20.0)
                } else {
                    (840.0, 0.0)
                };
                drive(&mut host, true, health, speed);
                left |= host.take_outputs().contains(&Output::LeaveVehicle);
            }
            assert_eq!(left, thrown, "{belt}");
        }
    }
    #[test]
    fn driving_takes_fuel_where_scripts_ask_for_it_and_an_empty_car_stops() {
        for (script, uses) in [
            ("SetFuelConsumptionRateMultiplier(1000.0)", false),
            (
                "SetFuelConsumptionRateMultiplier(1000.0) SetFuelConsumptionState(true)",
                true,
            ),
        ] {
            let mut host = Host::new();
            let mut car = state(3);
            change(&mut car, Side::Server, "fuel", &json!(3.0));
            change(&mut car, Side::Server, "engine", &json!(true));
            let bags = json!([["entity:70", KEY, car]]);
            assert!(host.handle_event("__sare:bags", &bags.to_string()));
            start(&mut host, 1, "fuel", &[("client.lua", script)]);
            for _ in 0..4 {
                drive(&mut host, true, 1000.0, 50.0);
                std::thread::sleep(std::time::Duration::from_millis(60));
            }
            let (fuel, dirt) = {
                let shared = host.shared.borrow();
                let car = shared.vehicle(70).unwrap();
                (car["fuel"].as_f64(), car["dirt"].as_f64())
            };
            assert_eq!(fuel, Some(if uses { 0.0 } else { 3.0 }));
            assert_eq!(host.vehicle_runs(70), !uses);
            // Not far enough to show.
            assert_eq!(dirt, Some(0.0));
        }
    }
    #[test]
    fn driven_cars_are_entities_with_a_state() {
        let mut host = Host::new();
        let bags = json!([["entity:70", KEY, state(3)], ["entity:71", KEY, state(9)]]);
        host.handle_event("__sare:bags", &bags.to_string());
        frame(&mut host, true, 1000.0);
        start(
            &mut host,
            1,
            "car",
            &[(
                "client.lua",
                "local car = GetVehiclePedIsIn(PlayerPedId(), false)
                 print(car, DoesEntityExist(car), GetEntityModel(car), #GetVehicleNumberPlateText(car))
                 print(GetEntitySpeed(car), GetEntityCoords(car).x, GetVehiclePedIsIn(9, false))
                 print(IsVehicleSeatFree(car, -1), GetPedInVehicleSeat(71, -1), GetClosestVehicle(vector3(49.0, 20.0, 3.0), 5.0, 0, 70))
                 SetVehicleEngineOn(car, false, false, true)
                 SetVehicleFuelLevel(car, 42.0)
                 SetVehicleDoorsLocked(71, 2)
                 print(GetIsVehicleEngineRunning(car), GetVehicleFuelLevel(car), GetVehicleDoorLockStatus(71))",
            )],
        );
        let said = consoles(&mut host).join("\n").replace("[car] ", "");
        assert!(said.contains("70\ttrue\t5\t8"), "{said}");
        assert!(said.contains("5.0\t10.0\t71"), "{said}");
        assert!(said.contains("false\t9\t71"), "{said}");
        assert!(said.contains("false\t42.0\t2"), "{said}");
        assert!(host.vehicle_locked(71) && !host.vehicle_runs(70));
        // Only what the player drives reaches the server, in one message.
        host.shared.borrow_mut().vehicles.told = -TELL_EVERY_MS;
        frame(&mut host, true, 700.0);
        let told = news(&mut host);
        assert_eq!(told.len(), 1);
        assert_eq!(told[0][0], 70);
        assert_eq!(told[0][1], json!({ "fuel": 42.0, "engineHealth": 700.0 }));
        frame(&mut host, false, 0.0);
        assert!(news(&mut host).is_empty());
    }

    #[test]
    fn a_ray_finds_the_car_to_tow_and_the_server_is_asked() {
        let mut host = Host::new();
        let hung = json!({ "to": 70, "x": 0.0, "y": -2.0, "z": 1.0, "turn": 0.0 });
        let bags = json!([
            ["entity:70", KEY, state(3)],
            ["entity:71", KEY, state(9)],
            ["entity:72", ATTACHED, hung]
        ]);
        host.handle_event("__sare:bags", &bags.to_string());
        assert_eq!(host.attached(), [(72, 70, [0.0, -2.0, 1.0], 0.0)]);
        assert_eq!(host.driver_of(71), Some(9));
        frame(&mut host, true, 1000.0);
        start(
            &mut host,
            1,
            "tow",
            &[(
                "client.lua",
                "local car = GetVehiclePedIsIn(PlayerPedId(), false)
                 local from = GetEntityCoords(car) + vector3(0.0, 0.0, 0.5)
                 local ray = CastRayPointToPoint(from, vector3(90.0, 20.0, 3.5), 10, PlayerPedId(), 0)
                 local _, hit, at, side, found = GetRaycastResult(ray)
                 print(hit, at.x, side.x, found)
                 ray = StartShapeTestRay(from.x, from.y, from.z, 10.0, 90.0, 3.5, 10, PlayerPedId(), 0)
                 print(select(2, GetShapeTestResult(ray)), 'none')
                 ray = StartShapeTestCapsule(48.0, 20.0, 3.5, 48.5, 20.0, 3.5, 2.2, 2, PlayerPedId(), 4)
                 print('close', select(5, GetShapeTestResult(ray)))
                 AttachEntityToEntity(found, car, 0, 0.0, -2.35, 1.15, 0, 0, 0, true, true, false, true, 0, true)
                 DetachEntity(found, true, true)",
            )],
        );
        let out = host.take_outputs();
        let asked = out.iter().filter_map(|o| match o {
            Output::ServerEvent { name, payload } if name == ATTACH => Some(payload.as_str()),
            _ => None,
        });
        let asked: Vec<_> = asked.collect();
        assert_eq!(asked.len(), 2, "{out:?}");
        assert!(asked[0].starts_with("[71,70,0.0,-2.3"), "{asked:?}");
        assert_eq!(asked[1], "[71]");
        let said: Vec<_> = out.iter().map(|o| format!("{o:?}")).collect();
        let said = said.join("\n").replace("\\t", " ");
        assert!(said.contains("true 49.0 -1.0 71"), "{said}");
        assert!(said.contains("false"), "{said}");
        assert!(said.contains("close 71"), "{said}");
    }

    #[test]
    fn a_driver_paints_and_tunes_the_car() {
        let mut host = Host::new();
        host.handle_event(
            "__sare:bags",
            &json!([["entity:70", KEY, state(3)]]).to_string(),
        );
        frame(&mut host, true, 1000.0);
        start(
            &mut host,
            1,
            "customs",
            &[(
                "client.lua",
                "local car = GetVehiclePedIsIn(PlayerPedId(), false)
                 SetVehicleColours(car, 27, 111)
                 print('paint', GetVehicleColours(car))
                 print('custom', GetIsVehiclePrimaryColourCustom(car))
                 SetVehicleMod(car, 11, 3, false)
                 SetVehicleMod(car, 12, 99, false)
                 SetVehicleMod(car, 0, 1, false)
                 ToggleVehicleMod(car, 18, true)
                 print('mods', GetNumVehicleMods(car, 11), GetVehicleMod(car, 11), GetVehicleMod(car, 12),
                   GetVehicleMod(car, 13), GetVehicleMod(car, 0), IsToggleModOn(car, 18))",
            )],
        );
        let out = host.take_outputs();
        let said: Vec<_> = out.iter().map(|o| format!("{o:?}")).collect();
        let said = said.join("\n").replace("\\t", " ");
        assert!(said.contains("paint 27 111"), "{said}");
        assert!(said.contains("custom false"), "{said}");
        assert!(said.contains("mods 4 3 2 -1 -1 true"), "{said}");
        let paint = host.vehicle_paint(70).flatten().unwrap();
        assert!(paint[0] > 150 && paint[1] < 60, "red: {paint:?}");
        assert!(host.vehicle_upgrades(70).iter().all(|part| *part > 0.0));
    }
}
