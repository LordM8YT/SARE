//! Peds, cars and props that scripts make in this game only (`CreatePed`,
//! `CreateVehicle`, `CreateObject`): the server and the other players know
//! nothing of them. `local_entities.lua` builds FiveM's natives on the
//! functions here. Every resource sees them, by handles below zero. The game
//! draws those that stand or walk in the world
//! ([`Wishes::actors`](super::Wishes)). A ped that sits in a car and a prop
//! in somebody's hands are not drawn yet.
use super::{Shared, SharedRef};
use crate::vehicle::{self, Side};
use mlua::{Lua, Table};
use sa_net::appearance::Appearance;
use sa_net::doing::Doing;
use serde_json::Value as Json;
use std::collections::BTreeMap;

/// Most a game may have, all resources together.
const MAX_LOCALS: usize = 256;
/// Metres a second at FiveM's move speeds: walk, run and sprint.
const PACE: [f32; 3] = [1.4, 3.5, 6.0];

struct Local {
    resource: String,
    /// 1 ped, 2 vehicle, 3 object.
    kind: u8,
    model: i64,
    at: [f32; 3],
    heading: f32,
    /// Where it walks, and from when to when.
    to: Option<([f32; 3], i64, i64)>,
    /// The entity it hangs on and where, seen from there.
    on: Option<(i64, [f32; 3])>,
    /// Its seat, when that entity is a car it sits in.
    seat: Option<i64>,
    /// What the character file shows in the hands of the one it hangs on.
    held: Option<String>,
    /// What it does, for a ped.
    act: Option<super::game::Act>,
    look: Appearance,
    shown: bool,
    /// Stands on the ground nearest to where it is.
    grounded: bool,
    /// Plate, lock, paint and the rest of a car, as server cars have them.
    car: Json,
}
impl Local {
    fn position(&self, now: i64) -> [f32; 3] {
        let Some((to, since, till)) = self.to else {
            return self.at;
        };
        let share = super::game::share(now, since, till - since);
        std::array::from_fn(|i| self.at[i] + (to[i] - self.at[i]) * share)
    }
    /// Stop where it is now.
    fn halt(&mut self, now: i64) {
        (self.at, self.to) = (self.position(now), None);
    }
}
/// A ped, a car or a prop to draw, in San Andreas world coordinates.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct LocalActor {
    /// Counts from 1 and is never used again.
    pub id: u32,
    /// As [`EntityView::kind`](super::EntityView::kind).
    pub kind: u8,
    pub model: i64,
    pub position: [f32; 3],
    pub heading: f32,
    pub moving: bool,
    /// It belongs on the ground, which scripts only know roughly.
    pub grounded: bool,
    /// What a ped does with its hands.
    pub doing: Option<Doing>,
    /// How a ped looks.
    pub look: Appearance,
    /// A car's paint, if it is not the model's own.
    pub color: Option<[u8; 3]>,
}
#[derive(Default)]
pub(super) struct Locals {
    all: BTreeMap<i64, Local>,
    /// Handles given out.
    made: u32,
}
impl Locals {
    /// What a stopped resource made goes with it.
    pub(super) fn forget(&mut self, resource: &str) {
        self.all.retain(|_, l| l.resource != resource);
    }
    pub(super) fn car(&self, handle: i64) -> Option<&Json> {
        self.all.get(&handle).map(|l| &l.car)
    }
    pub(super) fn set_car(&mut self, handle: i64, field: &str, value: &Json) {
        if let Some(l) = self.all.get_mut(&handle) {
            vehicle::change(&mut l.car, Side::Server, field, value);
        }
    }
    /// What hangs in the hands of this ped.
    pub(super) fn held(&self, by: i64) -> Option<&str> {
        let mut hanging = self.all.values().filter(|l| l.shown);
        let holds = |l: &&Local| l.held.is_some() && l.on.is_some_and(|(on, _)| on == by);
        hanging.find(holds)?.held.as_deref()
    }
    pub(super) fn act(&mut self, handle: i64, act: Option<super::game::Act>) {
        if let Some(l) = self.all.get_mut(&handle) {
            l.act = act;
        }
    }
    pub(super) fn look(&self, handle: i64) -> Option<Appearance> {
        self.all.get(&handle).map(|l| l.look)
    }
    pub(super) fn set_look(&mut self, handle: i64, look: Appearance) {
        if let Some(l) = self.all.get_mut(&handle) {
            l.look = look;
        }
    }
    pub(super) fn actors(&self, now: i64) -> Vec<LocalActor> {
        let shown = |l: &&Local| l.shown && l.on.is_none();
        let actors = self.all.iter().filter(|(_, l)| shown(l));
        let paint = |l: &Local| serde_json::from_value(l.car["color"].clone()).ok();
        actors
            .map(|(handle, l)| LocalActor {
                id: (-1 - handle) as u32,
                kind: l.kind,
                model: l.model,
                position: l.position(now),
                heading: l.heading,
                moving: l.to.is_some_and(|(_, _, till)| now < till),
                grounded: l.grounded,
                doing: super::game::doing(l.act.as_ref(), self.held(*handle), now),
                look: l.look,
                color: paint(l),
            })
            .collect()
    }
}
fn finite(values: &[f32]) -> bool {
    values.iter().all(|v| v.is_finite() && v.abs() < 100_000.0)
}

pub(super) fn natives(
    lua: &Lua,
    native: &Table,
    shared: &SharedRef,
    resource: &str,
) -> mlua::Result<()> {
    type Place = [f32; 3];
    let owner = resource.to_string();
    let s = shared.clone();
    native.set(
        "local_new",
        lua.create_function(
            move |_, (kind, model, [x, y, z], heading): (u8, i64, Place, f32)| {
                let locals = &mut s.borrow_mut().locals;
                if locals.all.len() >= MAX_LOCALS || !finite(&[x, y, z, heading]) {
                    return Ok(0);
                }
                locals.made += 1;
                // -1 is this player's own ped to many scripts.
                let handle = -1 - i64::from(locals.made);
                let local = Local {
                    resource: owner.clone(),
                    kind,
                    model,
                    at: [x, y, z],
                    heading,
                    to: None,
                    on: None,
                    seat: None,
                    held: None,
                    act: None,
                    look: Appearance::of_model(model),
                    shown: true,
                    grounded: kind == 2,
                    car: match kind {
                        2 => vehicle::new(model, locals.made),
                        _ => Json::Null,
                    },
                };
                locals.all.insert(handle, local);
                Ok(handle)
            },
        )?,
    )?;
    let s = shared.clone();
    native.set(
        "local_about",
        lua.create_function(move |lua, handle: i64| {
            let state = s.borrow();
            let Some(l) = state.locals.all.get(&handle) else {
                return Ok(None);
            };
            let about = lua.create_table()?;
            about.set("kind", l.kind)?;
            about.set("model", l.model)?;
            about.set("at", l.position(state.now_ms))?;
            about.set("heading", l.heading)?;
            about.set("seat", l.seat)?;
            if let Some((on, offset)) = l.on {
                about.set("on", on)?;
                about.set("offset", offset)?;
            }
            Ok(Some(about))
        })?,
    )?;
    let s = shared.clone();
    native.set(
        "local_all",
        lua.create_function(move |_, kind: u8| {
            let state = s.borrow();
            let of_kind = state.locals.all.iter().filter(|(_, l)| l.kind == kind);
            Ok(of_kind.map(|(handle, _)| *handle).collect::<Vec<_>>())
        })?,
    )?;
    let s = shared.clone();
    native.set(
        "local_delete",
        lua.create_function(move |_, handle: i64| {
            Ok(s.borrow_mut().locals.all.remove(&handle).is_some())
        })?,
    )?;
    macro_rules! change {
        ($name:expr, |$local:ident, $now:ident $(, $arg:pat => $ty:ty)*| $body:expr) => {{
            let s = shared.clone();
            native.set(
                $name,
                lua.create_function(move |_, (handle, $($arg,)*): (i64, $($ty,)*)| {
                    let state: &mut Shared = &mut s.borrow_mut();
                    let $now = state.now_ms;
                    if let Some($local) = state.locals.all.get_mut(&handle) {
                        $body
                    }
                    Ok(())
                })?,
            )?;
        }};
    }
    change!("local_put", |l, _now, [x, y, z] => Place| {
        if finite(&[x, y, z]) {
            (l.at, l.to, l.grounded) = ([x, y, z], None, l.kind == 2);
        }
    });
    change!("local_turn", |l, _now, heading => f32| {
        if finite(&[heading]) {
            l.heading = heading;
        }
    });
    change!("local_show", |l, _now, shown => bool| l.shown = shown);
    change!("local_ground", |l, _now| l.grounded = true);
    change!("local_stop", |l, now| l.halt(now));
    change!("local_go", |l, now, to => Place, speed => f32| {
        l.halt(now);
        let way: [f32; 3] = std::array::from_fn(|i| to[i] - l.at[i]);
        let length = way.iter().map(|v| v * v).sum::<f32>().sqrt();
        if finite(&to) && length > 0.05 {
            let pace = PACE[(speed.clamp(1.0, 3.0) - 1.0).round() as usize];
            // A heading of 0 looks south.
            l.heading = way[0].atan2(-way[1]).to_degrees().rem_euclid(360.0);
            l.grounded = true;
            l.to = Some((to, now, now + (length / pace * 1000.0) as i64));
        }
    });
    change!(
        "local_hang",
        |l, now, on => i64, [x, y, z] => Place, seat => Option<i64>| {
            if finite(&[x, y, z]) {
                l.halt(now);
                (l.on, l.seat) = (Some((on, [x, y, z])), seat);
            }
        }
    );
    change!("local_held", |l, _now, thing => String| l.held = Some(thing));
    change!("local_free", |l, _now, [x, y, z] => Place| {
        if finite(&[x, y, z]) {
            l.held = None;
            (l.at, l.on, l.seat) = ([x, y, z], None, None);
            l.grounded = l.kind < 3;
        }
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use crate::client::{tests::*, EntityView, Host, Output, View};

    /// A frame with server car 70 at (10, 20), one second after the last.
    fn frame(host: &mut Host) -> Vec<super::LocalActor> {
        let mut view: View = view();
        view.entities = vec![EntityView {
            handle: 70,
            kind: 2,
            position: [10.0, 20.0, 0.0],
            ..EntityView::default()
        }];
        host.tick(view);
        host.wishes().actors
    }
    fn run(host: &mut Host, n: u8, script: &str) -> String {
        start(host, n, "taxi", &[("client.lua", script)]);
        consoles(host).join("\n").replace("[taxi] ", "")
    }

    #[test]
    fn a_passenger_waits_rides_gets_out_and_goes_with_its_resource() {
        let mut host = Host::new();
        frame(&mut host);
        let said = run(
            &mut host,
            1,
            "Ped = CreatePed(3, 77, 1.0, 2.0, 0.5, 90.0, false, true)
             print(DoesEntityExist(Ped), IsEntityAPed(Ped), GetEntityModel(Ped), GetEntityHeading(Ped))
             print(IsVehicleSeatFree(70, 1), IsPedInAnyVehicle(Ped, false), #GetGamePool('CPed'))
             RegisterCommand('ride', function()
               TaskEnterVehicle(Ped, 70, -1, 1, 1.0, 0)
               print(IsVehicleSeatFree(70, 1), IsVehicleSeatFree(70, 0), GetVehiclePedIsIn(Ped, false), GetEntityCoords(Ped).x)
             end)
             RegisterCommand('out', function()
               TaskLeaveVehicle(Ped, 70, 0)
               print(IsVehicleSeatFree(70, 1), IsPedInAnyVehicle(Ped, false))
               SetEntityCoords(Ped, 10.0, 20.0, 0.0)
               TaskGoStraightToCoord(Ped, 1000.0, 20.0, 0.0, 1.0, -1, 0.0, 0.0)
             end)
             RegisterCommand('gone', function() DeletePed(Ped) print(DoesEntityExist(Ped)) DeleteVehicle(70) end)",
        );
        assert!(said.contains("true\ttrue\t77\t90.0"), "{said}");
        assert!(said.contains("true\tfalse\t2"), "{said}");
        let waits = frame(&mut host);
        assert_eq!(
            (waits.len(), waits[0].position, waits[0].moving),
            (1, [1.0, 2.0, 0.5], false)
        );
        host.command("ride");
        let said = consoles(&mut host).join("\n");
        assert!(said.contains("false\ttrue\t70\t10.0"), "{said}");
        assert_eq!(frame(&mut host), [], "who sits in a car is not drawn");
        host.command("out");
        let said = consoles(&mut host).join("\n");
        assert!(said.contains("true\tfalse"), "{said}");
        std::thread::sleep(std::time::Duration::from_millis(60));
        let walks = frame(&mut host);
        // East, for a heading of 0 looks south.
        assert_eq!((walks[0].moving, walks[0].heading), (true, 90.0));
        assert!((10.01..20.0).contains(&walks[0].position[0]), "{walks:?}");
        host.command("gone");
        assert_eq!(frame(&mut host), []);
        let asks = |o: &Output| matches!(o, Output::ServerEvent { name, payload } if name == "__sare:deleteEntity" && payload == "[70]");
        assert!(host.take_outputs().iter().any(asks));

        run(&mut host, 2, "CreatePed(3, 77, 1.0, 2.0, 0.5, 90.0)");
        assert_eq!(frame(&mut host).len(), 1);
        host.stop("taxi");
        assert_eq!(frame(&mut host), []);
    }

    #[test]
    fn a_car_in_this_game_only_has_a_plate_a_lock_and_paint() {
        let mut host = Host::new();
        frame(&mut host);
        let said = run(
            &mut host,
            1,
            "Car = CreateVehicle(5, 1.0, 2.0, 0.5, 90.0, false, false)
             SetVehicleNumberPlateText(Car, 'lot 1') SetVehicleDoorsLocked(Car, 3)
             SetVehicleCustomPrimaryColour(Car, 200, 10, 20)
             print(DoesEntityExist(Car), GetEntityType(Car), GetVehicleNumberPlateText(Car), GetVehicleDoorLockStatus(Car))
             print(GetVehicleCustomPrimaryColour(Car))
             print(GetClosestVehicle(1.0, 2.0, 0.5, 3.0, 0, 70) == Car, #GetGamePool('CVehicle'), IsVehicleSeatFree(Car, 0))
             print(CreateVehicle(5, 1.0, 2.0, 0.5, 90.0, true, false), GetVehicleNumberPlateText(-99))
             TaskWarpPedIntoVehicle(PlayerPedId(), Car, -1)
             RegisterCommand('gone', function() DeleteVehicle(Car) end)",
        );
        assert!(said.contains("true\t2\tLOT 1\t3"), "{said}");
        assert!(said.contains("200\t10\t20"), "{said}");
        assert!(said.contains("true\t2\ttrue"), "{said}");
        assert!(said.contains("0\tnil"), "{said}");
        let cars = frame(&mut host);
        assert_eq!((cars.len(), cars[0].kind), (1, 2));
        assert_eq!(cars[0].color, Some([200, 10, 20]));
        host.command("gone");
        assert_eq!(frame(&mut host), []);
    }
}
