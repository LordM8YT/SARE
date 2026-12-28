//! Entities that hang on other entities (`AttachEntityToEntity`): a car on a
//! tow truck, a box on a cart. The server moves them along; games know from
//! the state bag [`KEY`] and draw them right where they hang. A game may ask
//! for it with [`ATTACH`] when its player drives, or drove last, what the
//! other entity hangs on, or moves the entity itself.
use crate::natives::{player_id, server_entity};
use crate::script::{self, Shared};
use mlua::{Lua, Value};
use serde_json::{json, Value as Json};
use std::collections::BTreeMap;

/// Client -> server: `[handle, to, x, y, z, turn]`, or `[handle]` to let go.
pub const ATTACH: &str = "__sare:attachEntity";
/// State bag key of what hangs: `{ to, x, y, z, turn }`.
pub const KEY: &str = "sare:attached";
/// How far apart a game may join two entities, and hang one from the other.
const REACH: f32 = 20.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Attachment {
    pub to: u32,
    /// Metres to the right, ahead and up, seen from `to`.
    pub at: [f32; 3],
    /// Degrees turned from it.
    pub turn: f32,
}
/// What hangs, by handle.
pub type Attached = BTreeMap<u32, Attachment>;

impl Attachment {
    fn place(&self, [x, y, z]: [f32; 3], heading: f32) -> ([f32; 3], f32) {
        let (sin, cos) = heading.to_radians().sin_cos();
        let [right, ahead, up] = self.at;
        // A heading of 0 looks south.
        let at = [
            x + sin * ahead - cos * right,
            y - cos * ahead - sin * right,
            z + up,
        ];
        (at, heading + self.turn)
    }
}

/// Hang `child` on another entity, or let go of it with `None`: it then stands
/// at the height of what it hung on. False when either is gone, someone
/// drives the child, or one of them would hang on what hangs itself.
pub fn attach(shared: &Shared, child: u32, to: Option<Attachment>) -> bool {
    {
        let mut state = shared.borrow_mut();
        let state = &mut *state;
        let Some(entity) = state.entities.get(child) else {
            state.attached.remove(&child);
            return false;
        };
        match to {
            Some(new) => {
                let fine = new.at.iter().all(|v| v.is_finite() && v.abs() <= 100.0)
                    && new.turn.is_finite()
                    && entity.driver.is_none()
                    && child != new.to
                    && state.entities.get(new.to).map(|e| e.bucket) == Some(entity.bucket)
                    && !state.attached.contains_key(&new.to)
                    && !state.attached.values().any(|a| a.to == child);
                if !fine {
                    return false;
                }
                state.entities.set_owner(child, 0);
                state.attached.insert(child, new);
            }
            None => {
                let Some(old) = state.attached.remove(&child) else {
                    return false;
                };
                let [x, y, z] = entity.state.position;
                let ground = state.entities.get(old.to).map(|e| e.state.position[2]);
                state
                    .entities
                    .set_position(child, [x, y, ground.unwrap_or(z)]);
            }
        }
    }
    let value = to.map_or(
        Json::Null,
        |a| json!({ "to": a.to, "x": a.at[0], "y": a.at[1], "z": a.at[2], "turn": a.turn }),
    );
    script::set_bag(shared, &format!("entity:{child}"), KEY, value, true);
    true
}

/// Every frame, after the driven vehicles moved.
pub fn track(shared: &Shared) {
    let all: Vec<_> = {
        let state = shared.borrow();
        state.attached.iter().map(|(c, a)| (*c, *a)).collect()
    };
    for (child, hangs) in all {
        let mut state = shared.borrow_mut();
        let place = |e: &crate::entities::Entity| (e.state.position, e.state.heading);
        let to = state.entities.get(hangs.to).map(place);
        match to.filter(|_| state.entities.get(child).is_some()) {
            Some((at, heading)) => {
                let (at, heading) = hangs.place(at, heading);
                state.entities.carry(child, at, heading);
            }
            None => {
                drop(state);
                attach(shared, child, None);
            }
        }
    }
}

/// Whether `player` may join these two, or part them.
fn allowed(shared: &Shared, player: u32, child: u32, to: u32) -> Option<()> {
    let drives = crate::vehicles::in_charge(shared, to) == player;
    let state = shared.borrow();
    let (child, to) = (state.entities.get(child)?, state.entities.get(to)?);
    let gap = child.state.position.iter().zip(to.state.position);
    let gap = gap.map(|(a, b)| (a - b).powi(2)).sum::<f32>().sqrt();
    ((drives || child.owner == player) && gap <= REACH).then_some(())
}

/// Handle a request from a game; false for other events.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    if name != ATTACH {
        return false;
    }
    let handle = |i: usize| u32::try_from(args.get(i)?.as_u64()?).ok();
    let number = |i: usize| Some(args.get(i)?.as_f64()? as f32);
    let hangs = |child: u32| shared.borrow().attached.get(&child).copied();
    let Some(child) = handle(0) else { return true };
    // What hangs already is the business of who carries it.
    if let Some(now) = hangs(child) {
        if allowed(shared, source, child, now.to).is_none() {
            return true;
        }
    }
    let wanted = || {
        let to = handle(1)?;
        allowed(shared, source, child, to)?;
        let at = [number(2)?, number(3)?, number(4)?];
        let near = at.iter().all(|v| v.abs() <= REACH);
        let turn = number(5)?;
        near.then_some(Attachment { to, at, turn })
    };
    if args.len() == 1 {
        attach(shared, child, None);
    } else if let Some(to) = wanted() {
        attach(shared, child, Some(to));
    }
    true
}

pub fn natives(lua: &Lua, shared: &Shared) -> mlua::Result<()> {
    let g = lua.globals();
    let s = shared.clone();
    type Args = (Value, Value, Value, f32, f32, f32, Value, Value, f32);
    g.set(
        "AttachEntityToEntity",
        lua.create_function(
            move |_, (child, to, _bone, x, y, z, _rx, _ry, turn): Args| {
                let (child, to) = (server_entity(&s, &child), server_entity(&s, &to));
                let hung = child.zip(to).is_some_and(|(child, to)| {
                    let (to, at) = (to.state.handle, [x, y, z]);
                    attach(&s, child.state.handle, Some(Attachment { to, at, turn }))
                });
                Ok(hung)
            },
        )?,
    )?;
    let s = shared.clone();
    g.set(
        "DetachEntity",
        lua.create_function(move |_, child: Value| {
            Ok(player_id(&child).is_some_and(|child| attach(&s, child, None)))
        })?,
    )?;
    let s = shared.clone();
    g.set(
        "GetEntityAttachedTo",
        lua.create_function(move |_, child: Value| {
            let state = s.borrow();
            let hangs = player_id(&child).and_then(|child| state.attached.get(&child));
            Ok(hangs.map_or(0, |a| a.to))
        })?,
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn what_hangs_is_placed_as_scripts_compute_it() {
        let hangs = Attachment {
            to: 1,
            at: [1.0, 2.0, 3.0],
            turn: 45.0,
        };
        // The same sum as in GetOffsetFromEntityInWorldCoords: 90 looks east.
        let (at, heading) = hangs.place([2495.0, -1687.0, 13.5], 90.0);
        let gap = at.iter().zip([2497.0, -1688.0, 16.5]);
        assert!(gap.map(|(a, b): (&f32, f32)| (a - b).abs()).sum::<f32>() < 1e-3);
        assert_eq!(heading, 135.0);
    }
}
