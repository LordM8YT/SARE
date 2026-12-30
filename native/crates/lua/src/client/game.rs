//! What scripts do to this player's own game: stop the player, take keys
//! away, fade the screen, hide the HUD, place the camera and draw. Scripts
//! ask through `game.lua`; the game reads the result each frame with
//! [`Host::game`]. Nothing here leaves the player's machine.
use super::{Host, Shared, SharedRef};
use mlua::{Lua, Table};
use sa_net::doing::Doing;
use serde::Deserialize;
use serde_json::Value as Json;
use std::collections::{BTreeMap, BTreeSet};
use std::rc::Rc;

/// Most shapes and texts one frame may have, all resources together.
const MAX_DRAWS: usize = 512;
const MAX_TEXT: usize = 400;

/// What scripts read about this player's game.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct GameView {
    /// Hour and minute in the world.
    pub clock: (u32, u32),
    pub health: f32,
    pub max_health: f32,
    pub dead: bool,
    pub armour: f32,
    /// Who took health last, as a player id, and with which weapon
    /// ([`weapon_hash`]). 0 = nobody.
    pub hit: (u32, i32),
    /// The pause menu or another page of it is open.
    pub paused: bool,
    /// How far the mouse turned the view since the last frame, in degrees to
    /// the right and down.
    pub look: [f32; 2],
    /// Pixels.
    pub screen: [f32; 2],
    /// San Andreas world coordinates.
    pub camera: Camera,
    /// World coordinates to clip space, column by column.
    pub projection: [f32; 16],
    /// The server vehicle this player drives; 0 = none.
    pub vehicle: u32,
    /// Its health, 0-1000.
    pub vehicle_health: f32,
    pub swimming: bool,
    /// The player's own mark on the map, in world coordinates.
    pub waypoint: Option<[f32; 2]>,
}
/// FiveM's hash of a weapon of San Andreas, or the nearest thing GTA V has.
pub fn weapon_hash(name: &str) -> i32 {
    let name = match name.to_ascii_uppercase().as_str() {
        "" => return 0,
        "FIST" | "UNARMED" => "UNARMED".into(),
        "COLT45" | "SILENCED" => "PISTOL".into(),
        "DESERT_EAGLE" => "PISTOL50".into(),
        "SHOTGUN" => "PUMPSHOTGUN".into(),
        "SAWNOFF" => "SAWNOFFSHOTGUN".into(),
        "SPAS12" => "ASSAULTSHOTGUN".into(),
        "UZI" => "MICROSMG".into(),
        "MP5" => "SMG".into(),
        "TEC9" => "MACHINEPISTOL".into(),
        "AK47" => "ASSAULTRIFLE".into(),
        "M4" => "CARBINERIFLE".into(),
        "RIFLE" => "MUSKET".into(),
        "SNIPER" => "SNIPERRIFLE".into(),
        other => other.to_string(),
    };
    crate::cfxlua::joaat(&format!("weapon_{name}"))
}
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Camera {
    pub position: [f32; 3],
    /// Degrees, as GTA has them: pitch, roll, and yaw from north to west.
    pub rotation: [f32; 3],
    pub fov: f32,
}
impl Camera {
    /// Which way it looks.
    pub fn forward(&self) -> [f32; 3] {
        let [pitch, _, yaw] = self.rotation.map(f32::to_radians);
        [
            -yaw.sin() * pitch.cos(),
            yaw.cos() * pitch.cos(),
            pitch.sin(),
        ]
    }
}
/// A shape or text for this frame. Screen places and sizes are 0-1, and
/// colours are red, green, blue and alpha.
#[derive(Clone, Debug, PartialEq)]
pub enum Draw {
    /// Around its middle.
    Rect {
        at: [f32; 2],
        size: [f32; 2],
        color: [u8; 4],
    },
    Line {
        from: [f32; 3],
        to: [f32; 3],
        color: [u8; 4],
    },
    Marker {
        /// FiveM's marker type.
        kind: i64,
        at: [f32; 3],
        rotation: [f32; 3],
        scale: [f32; 3],
        color: [u8; 4],
        bob: bool,
        face_camera: bool,
        spin: bool,
    },
    Text {
        text: String,
        at: [f32; 2],
        scale: f32,
        color: [u8; 4],
        centred: bool,
        shadow: bool,
    },
}
#[derive(Clone, Copy, Debug, PartialEq)]
struct Fade {
    from: f32,
    to: f32,
    since: i64,
    lasts: i64,
}
/// A name and the middle of the road, corner by corner.
pub type Street = (String, Vec<[f32; 2]>);
/// How long a player waits beside a car for somebody to drive it.
const BOARDING_MS: i64 = 60_000;
/// A setting that stays until it is changed or its resource stops.
type Held<T> = Option<(String, T)>;
#[derive(Default)]
pub(super) struct Game {
    /// This frame only.
    disabled: BTreeSet<i64>,
    all_disabled: bool,
    enabled: BTreeSet<i64>,
    hud_hidden: bool,
    draws: Vec<Draw>,
    /// Until changed.
    frozen: Held<()>,
    frozen_vehicle: Held<u32>,
    no_radar: Held<()>,
    no_hud: Held<()>,
    no_speedometer: Held<()>,
    no_status: Held<()>,
    minimap: Held<Minimap>,
    no_sprint: Held<()>,
    faster: Held<f32>,
    /// Until this moment, in the game's milliseconds.
    lying: Held<i64>,
    /// What the player's hands do.
    act: Held<Act>,
    /// Counts the animations, so that the same one can start again.
    acts: u32,
    /// What the server knows of it.
    told: Option<Doing>,
    /// The player hangs on this one: metres to the right, ahead and up.
    carried: Held<(u32, [f32; 3])>,
    /// A script puts the player in this vehicle, unless it takes too long.
    boarding: Held<(u32, i64)>,
    /// Until scripts clear it.
    pub(super) hit: (u32, i32),
    fade: Held<Fade>,
    camera: Held<(Camera, i64, i64)>,
    streets: Held<Rc<Vec<Street>>>,
    /// The camera the game goes back from, and since when and how long.
    leaving: Option<(Camera, i64, i64)>,
    noted: BTreeSet<(String, String)>,
    /// Rays to follow through the world, until their answer is here.
    rays: Vec<Ray>,
    last_ray: u32,
    /// Answers no script has fetched yet, the oldest first.
    landed: BTreeMap<u32, Option<RayHit>>,
}
impl Game {
    pub(super) fn land(&mut self, rays: Vec<(u32, Option<RayHit>)>) {
        self.rays
            .retain(|(id, ..)| !rays.iter().any(|(landed, _)| landed == id));
        self.landed.extend(rays);
        while self.landed.len() > 4 * MAX_RAYS {
            self.landed.pop_first();
        }
    }
    pub(super) fn next_frame(&mut self) {
        self.disabled.clear();
        self.enabled.clear();
        self.all_disabled = false;
        self.hud_hidden = false;
        self.draws.clear();
    }
    /// What a stopped resource left behind goes with it.
    pub(super) fn forget(&mut self, resource: &str) {
        fn drop_of<T>(held: &mut Held<T>, resource: &str) {
            if held.as_ref().is_some_and(|(owner, _)| owner == resource) {
                *held = None;
            }
        }
        drop_of(&mut self.frozen, resource);
        drop_of(&mut self.frozen_vehicle, resource);
        drop_of(&mut self.no_radar, resource);
        drop_of(&mut self.no_hud, resource);
        drop_of(&mut self.no_speedometer, resource);
        drop_of(&mut self.no_status, resource);
        drop_of(&mut self.minimap, resource);
        drop_of(&mut self.no_sprint, resource);
        drop_of(&mut self.faster, resource);
        drop_of(&mut self.lying, resource);
        drop_of(&mut self.act, resource);
        drop_of(&mut self.carried, resource);
        drop_of(&mut self.boarding, resource);
        drop_of(&mut self.fade, resource);
        drop_of(&mut self.camera, resource);
        drop_of(&mut self.streets, resource);
        self.noted.retain(|(owner, _)| owner != resource);
    }
    /// The player stands still for a resource; an empty name is the server.
    pub(super) fn freeze(&mut self, owner: &str, frozen: bool) {
        hold(&mut self.frozen, owner, frozen.then_some(()));
    }
    /// The player sits in `vehicle` (0 for none): nothing left to wait for.
    pub(super) fn boarded(&mut self, vehicle: u32, now: i64) {
        self.boarding
            .take_if(|(_, (wanted, till))| *wanted == vehicle || now > *till);
    }
    pub(super) fn disabled(&self, control: i64) -> bool {
        if control == 21 && self.no_sprint.is_some() {
            return true;
        }
        (self.all_disabled || self.disabled.contains(&control)) && !self.enabled.contains(&control)
    }
    fn darkness(&self, now: i64) -> f32 {
        self.fade.as_ref().map_or(0.0, |(_, f)| {
            f.from + (f.to - f.from) * share(now, f.since, f.lasts)
        })
    }
}
/// How far along something that lasts `lasts` milliseconds is, 0-1.
pub(super) fn share(now: i64, since: i64, lasts: i64) -> f32 {
    if lasts <= 0 {
        return 1.0;
    }
    ((now - since) as f32 / lasts as f32).clamp(0.0, 1.0)
}
/// What scripts want of the game this frame.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Wishes {
    /// The player stands still, in the air too.
    pub frozen: bool,
    /// How much faster than usual the player runs: 0.1 is a tenth.
    pub faster: f32,
    /// The player lies on the ground and cannot walk.
    pub lying: bool,
    /// What the player does with their hands.
    pub doing: Option<Doing>,
    /// Another player takes them along: the place in the world, and the heading.
    pub carried: Option<([f32; 3], f32)>,
    /// Become a passenger of this player.
    pub ride: Option<u32>,
    /// This vehicle stands still.
    pub frozen_vehicle: Option<u32>,
    pub hide_hud: bool,
    pub hide_radar: bool,
    pub hide_speedometer: bool,
    /// Only what no script knows: ammunition and wanted stars.
    pub hide_status: bool,
    pub minimap: Option<Minimap>,
    /// 0 = clear, 1 = black.
    pub darkness: f32,
    /// The script's camera, and how far the view has moved to it, 0-1.
    pub camera: Option<(Camera, f32)>,
    pub draws: Vec<Draw>,
    /// Peds, cars and props scripts made in this game only.
    pub actors: Vec<super::LocalActor>,
    /// Rays to answer in the next [`super::View::rays`].
    pub rays: Vec<Ray>,
    pub voice: super::VoiceWish,
}
/// The minimap as a script wants it.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Minimap {
    pub round: bool,
    /// From the bottom left corner to the right and down, and its size: shares
    /// of a 16:9 screen. SARE's own place when `None`.
    pub place: Option<[f32; 4]>,
}
/// A ray's number, where it starts and where it ends.
pub type Ray = (u32, [f32; 3], [f32; 3]);
/// How far along a ray something is, 0-1, and which way its surface faces.
pub type RayHit = (f32, [f32; 3]);
/// Rays through the world in a frame.
const MAX_RAYS: usize = 64;
/// Rays end after this many metres.
const RAY_RANGE: f32 = 300.0;
/// An animation until this moment, in the game's milliseconds.
#[derive(Clone, Debug)]
pub(super) struct Act {
    doing: Doing,
    till: i64,
}
/// What someone does now, with what they hold.
pub(super) fn doing(act: Option<&Act>, held: Option<&str>, now: i64) -> Option<Doing> {
    let act = act.filter(|act| now < act.till).map(|act| &act.doing);
    let mut doing = act.cloned().unwrap_or_default();
    if let Some(held) = held {
        doing.held = held.to_string();
    }
    // Nobody holds a box with one hand, or swings a full bag.
    let clip = match doing.held.as_str() {
        "box" => "carry",
        "bag" | "case" => "haul",
        _ => "",
    };
    if doing.clip.is_empty() && !clip.is_empty() {
        (doing.clip, doing.repeat, doing.upper) = (clip.into(), true, true);
    }
    (!doing.clip.is_empty() || !doing.held.is_empty()).then_some(doing)
}
impl Shared {
    fn doing(&self) -> Option<Doing> {
        let held = self.locals.held(self.view.local_id.into());
        let act = self.game.act.as_ref().map(|(_, act)| act);
        doing(act, held, self.now_ms)
    }
    /// Let the server, and through it everyone, know when it changed.
    pub(super) fn tell_doing(&mut self) {
        let doing = self.doing();
        if doing != self.game.told {
            self.outputs.push(super::Output::ServerEvent {
                name: sa_net::doing::EVENT.into(),
                payload: serde_json::json!([doing]).to_string(),
            });
            self.game.told = doing;
        }
    }
}
impl Host {
    /// What another player does with their hands, as the server says.
    pub fn doing(&self, player: u32) -> Option<Doing> {
        let state = self.shared.borrow();
        let bag = state.bags.get(&format!("player:{player}"))?;
        Doing::deserialize(bag.get(sa_net::doing::KEY)?).ok()
    }
    /// The streets a script gave the world. The same list is the same `Rc`.
    pub fn streets(&self) -> Option<Rc<Vec<Street>>> {
        let state = self.shared.borrow();
        state.game.streets.as_ref().map(|(_, all)| all.clone())
    }
    pub fn wishes(&self) -> Wishes {
        let state = self.shared.borrow();
        let (game, now) = (&state.game, state.now_ms);
        let camera = match (&game.camera, game.leaving) {
            (Some((_, (camera, since, lasts))), _) => Some((*camera, share(now, *since, *lasts))),
            (None, Some((camera, since, lasts))) => {
                Some((camera, 1.0 - share(now, since, lasts))).filter(|(_, share)| *share > 0.0)
            }
            _ => None,
        };
        let ride = (game.boarding.as_ref()).and_then(|(_, (vehicle, _))| state.driver_of(*vehicle));
        Wishes {
            frozen: game.frozen.is_some() || (game.boarding.is_some() && ride.is_none()),
            ride,
            faster: game.faster.as_ref().map_or(0.0, |(_, share)| *share),
            lying: game.lying.as_ref().is_some_and(|(_, till)| now < *till),
            doing: state.doing(),
            carried: game
                .carried
                .as_ref()
                .and_then(|(_, (to, [right, ahead, up]))| {
                    let them = state.view.players.iter().find(|p| p.id == *to)?;
                    let (sin, cos) = them.heading.to_radians().sin_cos();
                    let [x, y, z] = them.position;
                    // A heading of 0 looks south, 90 east.
                    let place = [
                        x + sin * ahead - cos * right,
                        y - cos * ahead - sin * right,
                        z + up,
                    ];
                    Some((place, them.heading))
                }),
            frozen_vehicle: game.frozen_vehicle.as_ref().map(|(_, handle)| *handle),
            hide_hud: game.hud_hidden || game.no_hud.is_some(),
            hide_radar: game.hud_hidden || game.no_radar.is_some(),
            hide_speedometer: game.no_speedometer.is_some(),
            hide_status: game.no_status.is_some(),
            minimap: game.minimap.as_ref().map(|(_, map)| *map),
            darkness: game.darkness(now),
            camera,
            draws: game.draws.clone(),
            actors: state.locals.actors(now),
            rays: game.rays.clone(),
            voice: state.voice.wish(),
        }
    }
    /// Whether a script took one of these controls away this frame.
    pub fn control_disabled(&self, controls: &[i64]) -> bool {
        let state = self.shared.borrow();
        controls.iter().any(|c| state.game.disabled(*c))
    }
}

/// Where a point in the world is on the screen, 0-1; `None` behind the camera.
fn project(view: &GameView, at: [f32; 3]) -> Option<[f32; 2]> {
    let row = |r: usize| {
        let m = &view.projection;
        m[r] * at[0] + m[4 + r] * at[1] + m[8 + r] * at[2] + m[12 + r]
    };
    let w = row(3);
    (w > 0.01).then(|| [0.5 + 0.5 * row(0) / w, 0.5 - 0.5 * row(1) / w])
}
fn finite<const N: usize>(values: [f32; N]) -> bool {
    values.iter().all(|v| v.is_finite() && v.abs() < 1.0e6)
}
fn hold<T>(slot: &mut Held<T>, resource: &str, value: Option<T>) {
    *slot = value.map(|value| (resource.to_string(), value));
}

/// The street at a point, and the one that crosses it there.
fn streets_at(streets: &[Street], at: [f32; 2]) -> (Option<String>, Option<String>) {
    /// Metres from the middle of a street to where its crossing begins.
    const CROSSING: f32 = 30.0;
    let away = |line: &[[f32; 2]]| {
        line.windows(2)
            .map(|ends| {
                let [a, b] = [ends[0], ends[1]];
                let (along, from) = ([b[0] - a[0], b[1] - a[1]], [at[0] - a[0], at[1] - a[1]]);
                let length = (along[0] * along[0] + along[1] * along[1]).max(0.01);
                let share = ((from[0] * along[0] + from[1] * along[1]) / length).clamp(0.0, 1.0);
                (from[0] - along[0] * share).hypot(from[1] - along[1] * share)
            })
            .fold(f32::MAX, f32::min)
    };
    let mut near: Vec<_> = streets.iter().map(|(n, line)| (away(line), n)).collect();
    near.sort_by(|a, b| a.0.total_cmp(&b.0));
    let street = near.first().map(|(_, name)| *name);
    let crossing = near
        .iter()
        .find(|(m, n)| *m < CROSSING && Some(*n) != street);
    (street.cloned(), crossing.map(|(_, name)| (*name).clone()))
}
/// The functions `game.lua` builds FiveM's natives on.
pub(super) fn natives(
    lua: &Lua,
    native: &Table,
    shared: &SharedRef,
    resource: &str,
) -> mlua::Result<()> {
    macro_rules! native {
        ($name:expr, |$state:ident, $name_of:ident, $args:tt : $ty:ty| $body:expr) => {{
            let shared = shared.clone();
            let owner = resource.to_string();
            native.set(
                $name,
                lua.create_function(move |_, $args: $ty| {
                    let $state = &mut *shared.borrow_mut();
                    let $name_of = owner.as_str();
                    Ok($body)
                })?,
            )?;
        }};
    }
    type Color = [u8; 4];
    type Vector = [f32; 3];
    fn draw(state: &mut Shared, shape: Draw) {
        if state.game.draws.len() < MAX_DRAWS {
            state.game.draws.push(shape);
        }
    }
    native!("clock", |state, _name, (): ()| state.view.game.clock);
    native!("life", |state, _name, (): ()| {
        let game = &state.view.game;
        (game.health, game.max_health, game.dead, game.armour)
    });
    native!("hit", |state, _name, (): ()| state.game.hit);
    native!("forget_hit", |state, _name, (): ()| state.game.hit = (0, 0));
    // The server has the last word (`sv_clientHealth`).
    native!("set_life", |state, _name, (what, value): (String, f32)| {
        state.outputs.push(super::Output::ServerEvent {
            name: "__sare:life".into(),
            payload: serde_json::json!([what, value]).to_string(),
        });
    });
    // 1.0 to 1.49, as in GTA V.
    native!("run_speed", |state, name, times: f32| {
        let faster = (times.is_finite() && times > 1.0).then(|| times.min(1.49) - 1.0);
        hold(&mut state.game.faster, name, faster)
    });
    native!("lie", |state, name, ms: Option<i64>| {
        let till = ms.map(|ms| state.now_ms.saturating_add(ms));
        hold(&mut state.game.lying, name, till)
    });
    // Clip, how long (ms, below zero for until it stops), whether it goes
    // round, whether it is for the upper body, and a thing that comes with it.
    type Asked = (
        i64,
        Option<String>,
        Option<i64>,
        Option<bool>,
        Option<bool>,
        Option<String>,
    );
    native!(
        "act",
        |state, name, (ped, clip, ms, repeat, upper, held): Asked| {
            state.game.acts += 1;
            let doing = Doing {
                clip: clip.unwrap_or_default(),
                turn: state.game.acts,
                repeat: repeat.unwrap_or(false),
                upper: upper.unwrap_or(false),
                held: held.unwrap_or_default(),
            };
            let some = doing.valid() && !(doing.clip.is_empty() && doing.held.is_empty());
            let till = match ms {
                Some(ms) if ms >= 0 => state.now_ms.saturating_add(ms),
                _ => i64::MAX,
            };
            let act = some.then_some(Act { doing, till });
            if ped == 0 {
                hold(&mut state.game.act, name, act);
            } else {
                state.locals.act(ped, act);
            }
        }
    );
    native!("carried", |state,
                        name,
                        (to, right, ahead, up): (
        Option<u32>,
        f32,
        f32,
        f32
    )| {
        hold(
            &mut state.game.carried,
            name,
            to.map(|id| (id, [right, ahead, up])),
        )
    });
    native!("board_vehicle", |state, name, vehicle: Option<u32>| {
        let till = state.now_ms + BOARDING_MS;
        hold(
            &mut state.game.boarding,
            name,
            vehicle.map(|vehicle| (vehicle, till)),
        )
    });
    native!("carrier", |state, _name, (): ()| {
        state.game.carried.as_ref().map_or(0, |(_, (to, _))| *to)
    });
    native!("sprint", |state, name, may: bool| {
        hold(&mut state.game.no_sprint, name, (!may).then_some(()))
    });
    native!("paused", |state, _name, (): ()| state.view.game.paused);
    native!("screen", |state, _name, (): ()| state.view.game.screen);
    native!("vehicle", |state, _name, (): ()| state.view.game.vehicle);
    native!("last_vehicle", |state, _name, (): ()| state.last_vehicle);
    native!("camera", |state, _name, (): ()| {
        let Camera {
            position: [x, y, z],
            rotation: [pitch, roll, yaw],
            fov,
        } = state.view.game.camera;
        (x, y, z, pitch, roll, yaw, fov)
    });
    native!("project", |state, _name, (x, y, z): (f32, f32, f32)| {
        let at = project(&state.view.game, [x, y, z]);
        (
            at.is_some(),
            at.map_or(0.0, |p| p[0]),
            at.map_or(0.0, |p| p[1]),
        )
    });
    native!("freeze", |state, name, frozen: bool| {
        state.game.freeze(name, frozen);
    });
    native!(
        "freeze_vehicle",
        |state, name, (handle, frozen): (u32, bool)| {
            hold(
                &mut state.game.frozen_vehicle,
                name,
                frozen.then_some(handle),
            )
        }
    );
    native!("radar", |state, name, show: bool| {
        hold(&mut state.game.no_radar, name, (!show).then_some(()))
    });
    native!("speedometer", |state, name, show: bool| {
        hold(&mut state.game.no_speedometer, name, (!show).then_some(()))
    });
    native!("status", |state, name, show: bool| {
        hold(&mut state.game.no_status, name, (!show).then_some(()))
    });
    native!("minimap_round", |state, name, round: bool| {
        let old = state.game.minimap.as_ref().map(|(_, map)| *map);
        let map = Minimap {
            round,
            ..old.unwrap_or_default()
        };
        hold(&mut state.game.minimap, name, Some(map))
    });
    native!("minimap_place", |state,
                              name,
                              (x, y, wide, high): (
        f32,
        f32,
        f32,
        f32
    )| {
        let old = state.game.minimap.as_ref().map(|(_, map)| *map);
        let fits = wide > 0.0 && high > 0.0 && [x, y, wide, high].iter().all(|n| n.abs() < 4.0);
        if fits {
            let map = Minimap {
                place: Some([x, y, wide, high]),
                ..old.unwrap_or_default()
            };
            hold(&mut state.game.minimap, name, Some(map))
        }
    });
    native!("hud", |state, name, show: bool| {
        hold(&mut state.game.no_hud, name, (!show).then_some(()))
    });
    native!("hide_hud", |state, _name, (): ()| state.game.hud_hidden =
        true);
    native!(
        "disable",
        |state, _name, (control, disable): (i64, bool)| {
            if disable {
                state.game.enabled.remove(&control);
                state.game.disabled.insert(control);
            } else {
                state.game.disabled.remove(&control);
                state.game.enabled.insert(control);
            }
        }
    );
    native!("disable_all", |state, _name, (): ()| state
        .game
        .all_disabled =
        true);
    // A control, or a command with a key: FiveM names it by its hash.
    native!("control_key", |state, _name, control: i64| {
        let mapped = state.keys.of_command(control);
        mapped.or_else(|| crate::controls::key(control).map(str::to_string))
    });
    native!("control_disabled", |state, _name, control: i64| state
        .game
        .disabled(control));
    native!("fade", |state, name, (to, lasts): (f32, i64)| {
        let now = state.now_ms;
        let from = state.game.darkness(now);
        let fade = Fade {
            from,
            to: to.clamp(0.0, 1.0),
            since: now,
            lasts: lasts.clamp(0, 60_000),
        };
        hold(&mut state.game.fade, name, Some(fade));
    });
    // How dark it is, and whether it gets darker.
    native!("darkness", |state, _name, (): ()| {
        let to = state.game.fade.as_ref().map_or(0.0, |(_, f)| f.to);
        (state.game.darkness(state.now_ms), to)
    });
    // The view of a script's camera, eased in over some milliseconds the
    // first time; later calls move it.
    native!("show_camera", |state,
                            name,
                            (position, rotation, fov, ease): (
        Vector,
        Vector,
        f32,
        i64
    )| {
        if finite(position) && finite(rotation) && fov.is_finite() {
            let camera = Camera {
                position,
                rotation,
                fov: fov.clamp(1.0, 130.0),
            };
            let (since, lasts) = match &state.game.camera {
                Some((_, (_, since, lasts))) => (*since, *lasts),
                None => (state.now_ms, ease.clamp(0, 60_000)),
            };
            state.game.leaving = None;
            hold(&mut state.game.camera, name, Some((camera, since, lasts)));
        }
    });
    native!("leave_camera", |state, _name, ease: i64| {
        if let Some((_, (camera, ..))) = state.game.camera.take() {
            state.game.leaving = Some((camera, state.now_ms, ease.clamp(0, 60_000)));
        }
    });
    native!("draw_rect", |state,
                          _name,
                          (at, size, color): (
        [f32; 2],
        [f32; 2],
        Color
    )| {
        if finite(at) && finite(size) {
            draw(state, Draw::Rect { at, size, color });
        }
    });
    native!(
        "draw_line",
        |state, _name, (from, to, color): (Vector, Vector, Color)| {
            if finite(from) && finite(to) {
                draw(state, Draw::Line { from, to, color });
            }
        }
    );
    type Marker = (i64, Vector, Vector, Vector, Color, bool, bool, bool);
    native!("draw_marker", |state,
                            _name,
                            (
        kind,
        at,
        rotation,
        scale,
        color,
        bob,
        face_camera,
        spin,
    ): Marker| {
        if finite(at) && finite(rotation) && finite(scale) {
            draw(
                state,
                Draw::Marker {
                    kind,
                    at,
                    rotation,
                    scale,
                    color,
                    bob,
                    face_camera,
                    spin,
                },
            );
        }
    });
    type Text = (String, [f32; 2], f32, Color, bool, bool);
    native!(
        "draw_text",
        |state, _name, (text, at, scale, color, centred, shadow): Text| {
            if finite(at) && scale.is_finite() {
                let text = text.chars().take(MAX_TEXT).collect();
                let scale = scale.clamp(0.0, 10.0);
                draw(
                    state,
                    Draw::Text {
                        text,
                        at,
                        scale,
                        color,
                        centred,
                        shadow,
                    },
                );
            }
        }
    );
    // The answer is there in the next frame.
    native!("cast", |state, _name, (from, to): (Vector, Vector)| {
        let length = (0..3)
            .map(|i| (to[i] - from[i]).powi(2))
            .sum::<f32>()
            .sqrt();
        let fits = length <= RAY_RANGE && finite(from) && finite(to);
        (fits && state.game.rays.len() < MAX_RAYS).then(|| {
            state.game.last_ray = state.game.last_ray.wrapping_add(1);
            state.game.rays.push((state.game.last_ray, from, to));
            state.game.last_ray
        })
    });
    // Whether it is there, how far along the ray and which way that faces.
    native!("landed", |state, _name, ray: u32| {
        let hit = state.game.landed.remove(&ray);
        let (at, normal) = hit.flatten().unzip();
        (hit.is_some(), at, normal)
    });
    native!("waypoint", |state, _name, (): ()| state.view.game.waypoint);
    // Scripts read back at once what they set, as in FiveM.
    native!("set_waypoint", |state, _name, at: Option<[f32; 2]>| {
        let at = at.filter(|at| finite(*at));
        state.view.game.waypoint = at;
        state.outputs.push(super::Output::Waypoint(at))
    });
    native!("cursor", |state, _name, at: [f32; 2]| {
        let at = at.map(|v| {
            if v.is_finite() {
                v.clamp(0.0, 1.0)
            } else {
                0.5
            }
        });
        state.outputs.push(super::Output::Cursor(at))
    });
    native!("look", |state, _name, (): ()| state.view.game.look);
    native!("swimming", |state, _name, (): ()| state.view.game.swimming);
    native!("set_streets", |state,
                            name,
                            (names, points): (
        Vec<String>,
        Vec<Vec<f32>>
    )| {
        let line = |points: Vec<f32>| points.as_chunks().0.to_vec();
        let streets = names.into_iter().zip(points).take(1024);
        let streets = streets.map(|(name, points)| (name, line(points))).collect();
        hold(&mut state.game.streets, name, Some(Rc::new(streets)))
    });
    native!("streets_at", |state, _name, (x, y): (f32, f32)| {
        let streets = state.game.streets.as_ref();
        streets.map_or((None, None), |(_, all)| streets_at(all, [x, y]))
    });
    native!("kvp_get", |state, name, key: String| {
        match state.kvp.get(name, &key) {
            Some(Json::String(text)) => (Some(text), None),
            Some(value) => (None, value.as_f64()),
            None => (None, None),
        }
    });
    native!("kvp_set", |state,
                        name,
                        (key, text, number): (
        String,
        Option<String>,
        Option<f64>
    )| {
        let value = text.map_or_else(|| Json::from(number), Json::String);
        let done = state.kvp.set(name, &key, value);
        done.map_err(mlua::Error::runtime)?
    });
    native!("kvp_delete", |state, name, key: String| state
        .kvp
        .delete(name, &key));
    native!("kvp_start", |state, name, prefix: String| state
        .kvp
        .start_find(name, &prefix));
    native!("kvp_find", |state, _name, handle: i64| state
        .kvp
        .find(handle));
    native!("kvp_end", |state, _name, handle: i64| state
        .kvp
        .end_find(handle));
    // True the first time this resource uses something SARE does not have.
    native!("first_use", |state, name, what: String| {
        state.game.noted.insert((name.to_string(), what))
    });
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::client::{tests::*, View};

    /// A game looking north from the origin, one metre a unit.
    fn frame(host: &mut Host) -> Wishes {
        let mut view: View = view();
        view.game = GameView {
            clock: (21, 5),
            health: 80.0,
            max_health: 100.0,
            screen: [1920.0, 1080.0],
            camera: Camera {
                position: [0.0, 0.0, 10.0],
                rotation: [0.0, 0.0, 90.0],
                fov: 60.0,
            },
            vehicle: 70,
            // x stays x, up is z, depth is y.
            projection: [
                1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0,
            ],
            ..GameView::default()
        };
        view.keys = vec!["E"];
        host.tick(view);
        host.wishes()
    }
    fn run(host: &mut Host, script: &str) -> String {
        start(host, 1, "game", &[("client.lua", script)]);
        consoles(host).join("\n").replace("[game] ", "")
    }

    #[test]
    fn scripts_read_the_game() {
        let mut host = Host::new();
        frame(&mut host);
        let said = run(
            &mut host,
            "print(GetClockHours(), GetClockMinutes(), GetEntityHealth(PlayerPedId()), IsPauseMenuActive())
             print(GetActiveScreenResolution())
             print(GetVehiclePedIsIn(PlayerPedId(), false), IsPedInVehicle(PlayerPedId(), 70, false))
             print(World3dToScreen2d(1.0, 2.0, 0.0), World3dToScreen2d(1.0, -2.0, 0.0))
             local to = GetEntityForwardVector(PlayerPedId())
             print(('%.2f %.2f'):format(to.x, to.y))
             local at = GetOffsetFromEntityInWorldCoords(PlayerPedId(), 1.0, 2.0, 3.0)
             print(('%.1f %.1f %.1f'):format(at.x, at.y, at.z))",
        );
        assert!(said.contains("21\t5\t80.0\tfalse"), "{said}");
        assert!(said.contains("1920\t1080"), "{said}");
        assert!(said.contains("70\ttrue"), "{said}");
        assert!(said.contains("true\tfalse\t0.0\t0.0"), "{said}");
        // The player at 2495, -1687 faces 90 degrees, which is east.
        assert!(said.contains("1.00 -0.00"), "{said}");
        assert!(said.contains("2497.0 -1688.0 16.5"), "{said}");
    }
    #[test]
    fn a_script_hears_who_hit_the_player_and_may_answer() {
        let mut host = Host::new();
        frame(&mut host);
        run(
            &mut host,
            "AddEventHandler('gameEventTriggered', function(name, data)
               print(name, data[2], data[6], HasPedBeenDamagedByWeapon(PlayerPedId(), `WEAPON_PISTOL`), IsEntityDead(PlayerPedId()))
               ClearEntityLastDamageEntity(PlayerPedId())
               print('forgotten', HasEntityBeenDamagedByAnyPed(PlayerPedId()))
               NetworkResurrectLocalPlayer(2495.0, -1687.0, 13.5, 0.0)
               SetEntityHeading(PlayerPedId(), 200.0)
               assert(GetEntityHeading(PlayerPedId()) == 200.0)
               for _ = 1, 3 do SetEntityHealth(PlayerPedId(), 50) end
               TaskPlayAnim(PlayerPedId(), 'dead', 'dead_a', 8.0, 1.0, -1, 1, 0, false, false, false)
             end)",
        );
        let mut dead: View = view();
        dead.game.dead = true;
        dead.game.hit = (7, weapon_hash("COLT45"));
        host.tick(dead);
        let outputs = host.take_outputs();
        let said = format!("{outputs:?}");
        assert!(
            said.contains("CEventNetworkEntityDamage\\t7\\t1\\ttrue\\ttrue"),
            "{said}"
        );
        assert!(said.contains("forgotten\\tfalse"), "{said}");
        assert_eq!(said.matches("__sare:life").count(), 2, "{said}");
        assert!(host.wishes().lying);
    }
    #[test]
    fn animations_and_props_in_the_hand_reach_the_server() {
        let mut host = Host::new();
        frame(&mut host);
        let me = "local ped = PlayerPedId() ";
        run(
            &mut host,
            &format!(
                "{me} TaskPlayAnim(ped, 'mp_common', 'givetake1_a', 8.0, 8.0, -1, 0, 0, false, false, false)
                 assert(IsEntityPlayingAnim(ped, 'mp_common', 'givetake1_a', 3))
                 RegisterCommand('box', function()
                   ClearPedTasks(ped)
                   Box = CreateObject(`prop_cs_cardbox_01`, 0.0, 0.0, 0.0, true, true, false)
                   AttachEntityToEntity(Box, ped, GetPedBoneIndex(ped, 60309), 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, true, true, false, true, 1, true)
                 end)
                 RegisterCommand('write', function()
                   DeleteEntity(Box)
                   TaskStartScenarioInPlace(ped, 'WORLD_HUMAN_CLIPBOARD', 0, true)
                   assert(IsPedUsingScenario(ped, 'WORLD_HUMAN_CLIPBOARD'))
                 end)
                 RegisterCommand('stop', function() ClearPedTasks(ped) end)"
            ),
        );
        let does = |host: &mut Host| {
            let doing = frame(host).doing.unwrap_or_default();
            (doing.clip, doing.upper, doing.held)
        };
        let is = |clip: &str, upper, held: &str| (clip.to_string(), upper, held.to_string());
        assert_eq!(does(&mut host), is("give", false, ""));
        let told = format!("{:?}", host.take_outputs());
        assert!(told.contains("__sare:doing"), "{told}");
        frame(&mut host);
        let told = format!("{:?}", host.take_outputs());
        assert!(!told.contains("__sare:doing"), "said once: {told}");
        host.command("box");
        assert_eq!(does(&mut host), is("carry", true, "box"));
        host.command("write");
        assert_eq!(does(&mut host), is("write", false, "clipboard"));
        host.command("stop");
        assert_eq!(does(&mut host), is("", false, ""));
        host.handle_event(
            "__sare:bags",
            r#"[["player:9","sare:doing",{"clip":"work","turn":3,"repeat":true}]]"#,
        );
        assert_eq!(host.doing(9).unwrap().clip, "work");
        assert_eq!(host.doing(8), None);
    }
    #[test]
    fn a_script_makes_the_player_faster_within_reason() {
        let mut host = Host::new();
        start(
            &mut host,
            1,
            "pills",
            &[("c.lua", "SetRunSprintMultiplierForPlayer(PlayerId(), 9.0)")],
        );
        assert!((host.wishes().faster - 0.49).abs() < 1e-6);
    }
    #[test]
    fn a_script_flies_a_camera_with_the_mouse() {
        let mut host = Host::new();
        let mut now = view();
        now.game.look = [30.0, -10.0];
        host.tick(now.clone());
        run(
            &mut host,
            "RegisterCommand('show', function()
             local cam = CreateCamWithParams('', 1.0, 2.0, 3.0, 30.0, 0.0, -90.0, 50.0)
             local right, ahead, up, at = GetCamMatrix(cam)
             print(('%.2f %.2f %.2f'):format(ahead.x, ahead.y, ahead.z), ('%.2f %.2f'):format(right.y, up.z), at.x)
             print(GetDisabledControlNormal(0, 1), GetControlNormal(0, 2))
             end)",
        );
        host.tick(now);
        assert!(host.command("show"));
        let said = consoles(&mut host).join("");
        assert!(said.contains("0.87 0.00 0.50\t-1.00 0.87\t1.0"), "{said}");
        assert!(said.contains("3.0\t-1.0"), "{said}");
    }
    #[test]
    fn a_ray_meets_the_world_a_frame_later() {
        let mut host = Host::new();
        host.tick(view());
        run(
            &mut host,
            "local ray = StartShapeTestLosProbe(0.0, 0.0, 10.0, 0.0, 0.0, -10.0, 511, PlayerPedId(), 4)
             CreateThread(function()
               local ready, hit, at, side, _, entity
               repeat Wait(0) ready, hit, at, side, _, entity = GetShapeTestResultIncludingMaterial(ray) until ready ~= 1
               print(ready, hit, at.z, side.z, entity)
             end)",
        );
        // Asked between two frames, as when a key is pressed.
        host.tick(view());
        let asked = host.wishes().rays;
        assert_eq!(asked, [(1, [0.0, 0.0, 10.0], [0.0, 0.0, -10.0])]);
        let mut next = view();
        next.rays = vec![(1, Some((0.25, [0.0, 0.0, 1.0])))];
        host.tick(next);
        assert!(host.wishes().rays.is_empty());
        host.tick(view());
        let said = consoles(&mut host).join("");
        assert!(said.contains("2\ttrue\t5.0\t1.0\t0"), "{said}");
    }
    #[test]
    fn help_says_which_key_and_goes_when_the_script_stops_saying_it() {
        let mut host = Host::new();
        host.tick(view());
        run(
            &mut host,
            "RegisterKeyMapping('startfueling', 'Fuel', 'keyboard', 'g')
             AddTextEntry('fuel', 'Press ~INPUT_C2939D45~ or ~INPUT_CONTEXT~ to ~r~fuel~s~')
             DisplayHelpTextThisFrame('fuel')
             SetNotificationTextEntry('STRING') AddTextComponentString('~g~Paid') DrawNotification(false, false)",
        );
        assert_eq!(host.ui().text.as_deref(), Some("Press [G] or [E] to fuel"));
        assert_eq!(host.ui().notifications[0].description, "Paid");
        std::thread::sleep(std::time::Duration::from_millis(270));
        host.tick(view());
        assert_eq!(host.ui().text, None);
    }
    #[test]
    fn a_player_is_led_by_another_until_let_go() {
        let mut host = Host::new();
        let mut near = view();
        near.players.push(crate::client::PlayerView {
            id: 7,
            position: [2500.0, -1700.0, 13.0],
            heading: 90.0,
            ..Default::default()
        });
        host.tick(near.clone());
        run(
            &mut host,
            "local them = GetPlayerPed(GetPlayerFromServerId(7))
             AttachEntityToEntity(PlayerPedId(), them, 11816, 0.5, 2.0, 0.0, 0.0, 0.0, 0.0, false, false, false, false, 2, true)
             assert(IsEntityAttachedToEntity(PlayerPedId(), them))
             RegisterCommand('off', function() DetachEntity(PlayerPedId(), true, false) assert(not IsEntityAttached(PlayerPedId())) end)
             local blip = AddBlipForEntity(them)
             assert(GetBlipFromEntity(them) == blip and GetBlipFromEntity(PlayerPedId()) == 0)",
        );
        host.tick(near.clone());
        let (place, heading) = host.wishes().carried.unwrap();
        // They look east: ahead is east, and their right hand is to the south.
        assert!((place[0] - 2502.0).abs() < 0.001, "{place:?}");
        assert!((place[1] + 1700.5).abs() < 0.001, "{place:?}");
        assert_eq!(heading, 90.0);
        // Gone with the one who leads.
        host.tick(view());
        assert_eq!(host.wishes().carried, None);
        host.tick(near.clone());
        assert!(host.command("off"));
        host.tick(near);
        assert_eq!(host.wishes().carried, None);
        assert!(!consoles(&mut host).join("").contains("ERROR"));
    }
    #[test]
    fn a_script_seats_the_player_beside_whoever_drives() {
        let mut host = Host::new();
        let car = |driver: u32| {
            let state = serde_json::json!({ "model": "police", "driver": driver });
            serde_json::json!([["entity:70", crate::vehicle::KEY, state]])
        };
        let mut near = view();
        near.players.push(crate::client::PlayerView {
            id: 7,
            in_vehicle: true,
            ..Default::default()
        });
        host.tick(near.clone());
        assert!(host.handle_event("__sare:bags", &car(0).to_string()));
        run(
            &mut host,
            "SetPedIntoVehicle(PlayerPedId(), 70, 1)
             RegisterCommand('who', function()
               print('seats', GetVehiclePedIsIn(PlayerPedId(), false), GetPedInVehicleSeat(70, 0) == PlayerPedId(), IsVehicleSeatFree(70, 1))
             end)",
        );
        host.tick(near.clone());
        let wishes = host.wishes();
        assert!(wishes.frozen && wishes.ride.is_none());
        assert!(host.handle_event("__sare:bags", &car(7).to_string()));
        host.tick(near.clone());
        let wishes = host.wishes();
        assert!(!wishes.frozen && wishes.ride == Some(7));
        near.players[0].ride = Some((7, 1));
        host.tick(near);
        assert_eq!(host.wishes().ride, None);
        assert!(host.command("who"));
        let said = consoles(&mut host).join("");
        assert!(said.contains("seats\t70\ttrue\ttrue"), "{said}");
    }
    #[test]
    fn what_a_resource_holds_ends_with_it() {
        let mut host = Host::new();
        frame(&mut host);
        run(
            &mut host,
            "FreezeEntityPosition(PlayerPedId(), true)
             FreezeEntityPosition(70, true)
             DisplayRadar(false)
             DisplaySpeedometer(false)
             DisplayStatus(false)
             SetMinimapComponentPosition('minimap', 'L', 'B', 0.0, -0.047, 0.1638, 0.183)
             SetMinimapComponentPosition('minimap_blur', 'L', 'B', 0.0, 0.0, 0.3, 0.3)
             SetMinimapClipType(1)
             DoScreenFadeOut(0)
             local cam = CreateCam('DEFAULT_SCRIPTED_CAMERA', true)
             SetCamCoord(cam, 1.0, 2.0, 3.0)
             PointCamAtCoord(cam, 1.0, 12.0, 3.0)
             SetCamFov(cam, 40.0)
             RenderScriptCams(true, false, 0, true, true)
             CreateThread(function() print(IsScreenFadedOut(), IsScreenFadedIn()) end)",
        );
        let wishes = frame(&mut host);
        assert!(wishes.frozen && wishes.hide_radar && !wishes.hide_hud);
        assert!(wishes.hide_speedometer && wishes.hide_status);
        let map = Minimap {
            round: true,
            place: Some([0.0, -0.047, 0.1638, 0.183]),
        };
        assert_eq!(wishes.minimap, Some(map));
        assert_eq!(wishes.frozen_vehicle, Some(70));
        assert_eq!(wishes.darkness, 1.0);
        let (camera, share) = wishes.camera.unwrap();
        assert_eq!(
            (camera.position, camera.fov, share),
            ([1.0, 2.0, 3.0], 40.0, 1.0)
        );
        let forward = camera.forward();
        assert!((forward[1] - 1.0).abs() < 0.001, "{forward:?}");
        assert!(consoles(&mut host).join("").contains("true\tfalse"));
        host.stop("game");
        assert_eq!(frame(&mut host), Wishes::default());
    }
    #[test]
    fn a_control_is_off_for_one_frame() {
        let mut host = Host::new();
        frame(&mut host);
        run(
            &mut host,
            "CreateThread(function()
               DisableControlAction(0, 38, true)
               print(IsControlPressed(0, 38), IsDisabledControlPressed(0, 38))
               DisableAllControlActions(0)
               EnableControlAction(0, 30, true)
             end)",
        );
        frame(&mut host);
        assert!(consoles(&mut host).join("").contains("false\ttrue"));
        assert!(host.control_disabled(&[24]));
        assert!(!host.control_disabled(&[30]));
        frame(&mut host);
        assert!(!host.control_disabled(&[24, 38]));
    }
    #[test]
    fn shapes_and_text_last_one_frame() {
        let mut host = Host::new();
        frame(&mut host);
        run(
            &mut host,
            "CreateThread(function()
               DrawRect(0.5, 0.5, 0.2, 0.1, 10, 20, 30, 40)
               DrawMarker(1, 1.0, 2.0, 3.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 1.5, 1.5, 0.5, 255, 0, 0, 100, false, true, 2, nil, nil, false)
               SetTextScale(0.35, 0.35) SetTextCentre(true) SetTextColour(255, 255, 255, 215)
               BeginTextCommandDisplayText('STRING')
               AddTextComponentSubstringPlayerName('~g~Hello')
               SetDrawOrigin(1.0, 2.0, 0.0, 0)
               EndTextCommandDisplayText(0.0, 0.0)
               DrawRect(0.0, 0.25, 0.2, 0.1, 0, 0, 0, 75)
               SetDrawOrigin(1.0, -2.0, 0.0, 0) -- behind the camera
               DrawRect(0.0, 0.0, 0.2, 0.1, 0, 0, 0, 75)
               ClearDrawOrigin()
               DrawMarker(1)
             end)",
        );
        let draws = frame(&mut host).draws;
        assert_eq!(draws.len(), 4, "{draws:?}");
        assert!(matches!(
            draws[3],
            Draw::Rect {
                at: [0.75, 0.75],
                ..
            }
        ));
        assert!(matches!(
            draws[1],
            Draw::Marker {
                kind: 1,
                face_camera: true,
                ..
            }
        ));
        let Draw::Text {
            text, at, centred, ..
        } = &draws[2]
        else {
            panic!("{draws:?}")
        };
        assert_eq!(
            (text.as_str(), *at, *centred),
            ("~g~Hello", [0.75, 0.5], true)
        );
        assert!(frame(&mut host).draws.is_empty());
    }
    #[test]
    fn what_sare_lacks_is_said_once() {
        let mut host = Host::new();
        frame(&mut host);
        let said = run(
            &mut host,
            "PlaySoundFrontend(-1, 'SELECT', 'SET', true) PlaySoundFrontend(-1, 'SELECT', 'SET', true)
             SetEntityAsMissionEntity(1, true, true)
             local box, me = CreateObject(5, 1.0, 2.0, 3.0, true, true, false), PlayerPedId()
             print(DoesEntityExist(box), GetEntityModel(box), GetEntityType(box), GetEntityCoords(box))
             AttachEntityToEntity(box, me, 0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, true)
             print(IsEntityAttachedToEntity(box, me), (GetEntityCoords(box) - GetEntityCoords(me)).z)
             DeleteObject(box)
             print(DoesEntityExist(box), DoesEntityExist(me), GetEntityCoords(me).x)",
        );
        assert!(
            said.contains("true\t5\t3\tvector3(1.0, 2.0, 3.0)\ntrue\t1.0\nfalse\ttrue\t2495.0"),
            "{said}"
        );
        assert_eq!(said.matches("PlaySoundFrontend").count(), 1, "{said}");
        assert!(!said.contains("MissionEntity"), "{said}");
    }

    #[test]
    fn a_script_names_the_streets_and_keeps_values_for_the_next_visit() {
        let folder = std::env::temp_dir().join(format!("sare-client-kvp-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&folder);
        let run = |script: &str| {
            let mut host = Host::new();
            host.keep_data_in(folder.clone());
            start(&mut host, 1, "hud", &[("client.lua", script)]);
            host.tick(View::default());
            let text = format!("{:?}", host.take_outputs());
            // The GPS follows them, until the script stops.
            let streets = host.streets().map_or(0, |all| all.len());
            assert_eq!(streets, script.matches("Street', {").count() * 2);
            host.stop_all();
            assert!(host.streets().is_none());
            text
        };
        let text = run("SetResourceKvp('look', '{}') SetResourceKvpInt('visits', 3) SetResourceKvpFloat('size', 1.5)
             SetResourceKvp('gone', 'x') DeleteResourceKvp('gone')
             print(pcall(SetResourceKvpFloat, 'size', 'big'))
             SetStreetNames({ { 'Main Street', { 0, 0, 100, 0 } }, { 'Hill Road', { 100, -50, 100, 0, 100, 50 } } })
             local function at(x, y)
               local street, crossing = GetStreetNameAtCoord(x, y, 0.0)
               return GetStreetNameFromHashKey(street) .. '/' .. GetStreetNameFromHashKey(crossing)
             end
             print('streets', at(20, 5), at(95, 2), at(120, 45))");
        assert!(
            text.contains("streets\\tMain Street/\\tMain Street/Hill Road\\tHill Road/"),
            "{text}"
        );
        assert!(text.contains("expected a number"), "{text}");
        let text = run(
            "print('kept', GetResourceKvpString('look'), GetResourceKvpInt('visits'),
               GetResourceKvpFloat('size'), GetResourceKvpString('gone'), GetResourceKvpInt('none'),
               GetStreetNameFromHashKey(GetStreetNameAtCoord(0.0, 0.0, 0.0)) == '', IsPedSwimming(PlayerPedId()))",
        );
        assert!(
            text.contains("kept\\t{}\\t3\\t1.5\\tnil\\t0\\ttrue\\tfalse"),
            "{text}"
        );
        let _ = std::fs::remove_dir_all(folder);
    }
    #[test]
    fn scripts_read_and_place_the_mark_on_the_map() {
        let mut host = Host::new();
        frame(&mut host);
        let said = run(
            &mut host,
            "print(GetFirstBlipInfoId(8), DoesBlipExist(GetFirstBlipInfoId(8)))
             SetNewWaypoint(10.0, 20)
             local mark = GetFirstBlipInfoId(8)
             print(DoesBlipExist(mark), GetBlipInfoIdCoord(mark).x, GetBlipInfoIdCoord(mark).y)",
        );
        assert!(said.contains("0\tfalse"), "{said}");
        assert!(said.contains("true\t10.0\t20.0"), "{said}");
    }
}
