//! Server-owned player health, damage and deaths.
//!
//! The server keeps every player's health. Games only report what they hit
//! ([`HIT`]); the server checks the weapon's range and fire rate and that
//! both players are alive and in the same routing bucket, lets resources
//! cancel it through `weaponDamageEvent` (as in FiveM), and only then takes
//! the health away. Games learn their health from [`HEALTH`]. At zero the
//! player dies (`baseevents:onPlayerKilled` / `onPlayerDied`), and after
//! `sv_respawnTime` seconds (default 5; 0 = scripts call `RespawnPlayer`)
//! the server revives them with [`RESPAWN`], approving the jump.
//!
//! With `sv_clientHealth true` a player's own scripts may change their health,
//! armour and life ([`LIFE`]), as FiveM's do. A cheater can use it too, so it is
//! off unless the server's scripts need it.
use crate::natives::send_client;
use crate::script::{self, Shared};
use serde_json::{json, Value as Json};
use std::collections::BTreeMap;
use std::time::{Duration, Instant};

/// Client -> server: `[target player, weapon name]`, a hit the game saw.
pub const HIT: &str = "__sare:hit";
/// Client -> server: `["health" | "max" | "armour" | "invincible" | "revive", value]`.
pub const LIFE: &str = "__sare:life";
/// Server -> client: `[health, max health, armour, who hit (0 = nobody), weapon]`.
pub const HEALTH: &str = "__sare:health";
/// Server -> client: `[]`, back to life at the spawn point.
pub const RESPAWN: &str = "__sare:respawn";
pub const MAX_HEALTH: f32 = 100.0;
/// Extra reach for lag between the two players' poses, metres.
const SLACK: f32 = 4.0;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Weapon {
    pub damage: f32,
    pub range: f32,
    /// Shortest time between two hits from one player, seconds.
    pub interval: f32,
}
/// The server's own numbers: what a game claims a gun does is ignored.
pub fn weapon(name: &str) -> Weapon {
    let (damage, range, interval) = match name.to_ascii_uppercase().as_str() {
        "FIST" | "UNARMED" => (8.0, 2.5, 0.3),
        "PISTOL" | "COLT45" => (25.0, 35.0, 0.25),
        "SILENCED" => (25.0, 35.0, 0.3),
        "DESERT_EAGLE" => (70.0, 35.0, 0.6),
        "SHOTGUN" | "SAWNOFF" | "SPAS12" => (40.0, 30.0, 0.5),
        "UZI" | "MP5" | "TEC9" => (12.0, 45.0, 0.07),
        "AK47" | "M4" => (25.0, 90.0, 0.1),
        "RIFLE" | "SNIPER" => (75.0, 150.0, 0.8),
        // Unknown weapons: a cautious middle.
        _ => (15.0, 50.0, 0.15),
    };
    Weapon {
        damage,
        range,
        interval,
    }
}

#[derive(Clone, Debug)]
pub struct Life {
    pub health: f32,
    pub max: f32,
    /// Taken before health when somebody shoots, 0-100.
    pub armour: f32,
    /// Nobody's hits count.
    invincible: bool,
    pub dead_since: Option<Instant>,
    /// When this player last landed a hit (fire-rate check).
    last_hit: Option<Instant>,
}
impl Default for Life {
    fn default() -> Self {
        Self {
            health: MAX_HEALTH,
            max: MAX_HEALTH,
            armour: 0.0,
            invincible: false,
            dead_since: None,
            last_hit: None,
        }
    }
}
pub type Lives = BTreeMap<u32, Life>;

fn player_arg(args: &[Json]) -> Option<u32> {
    args.first()
        .and_then(Json::as_f64)
        .filter(|v| v.is_finite() && *v >= 1.0 && *v <= u32::MAX as f64)
        .map(|v| v as u32)
}

/// Why the server ignored a hit; `None` when it counted.
fn check(
    shared: &Shared,
    source: u32,
    target: u32,
    weapon: Weapon,
    now: Instant,
) -> Option<&'static str> {
    if source == target {
        return Some("self");
    }
    let state = shared.borrow();
    let (Some(from), Some(to)) = (
        state.peers.iter().find(|p| p.id == source),
        state.peers.iter().find(|p| p.id == target),
    ) else {
        return Some("unknown player");
    };
    let alive = |id| state.lives.get(&id).is_none_or(|l| l.dead_since.is_none());
    if !alive(source) || !alive(target) {
        return Some("dead");
    }
    if state.lives.get(&target).is_some_and(|l| l.invincible) {
        return Some("invincible");
    }
    if let Some(session) = &state.session {
        if session.routing_bucket(source) != session.routing_bucket(target) {
            return Some("other bucket");
        }
    }
    let (a, b) = (from.pose.position, to.pose.position);
    let distance = ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2) + (a[2] - b[2]).powi(2)).sqrt();
    if distance > weapon.range + SLACK {
        return Some("out of range");
    }
    let last = state.lives.get(&source).and_then(|l| l.last_hit);
    if last.is_some_and(|at| now.duration_since(at).as_secs_f32() < weapon.interval * 0.8) {
        return Some("too fast");
    }
    None
}

/// Handle a hit report from a game; false for other events.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    if name == LIFE {
        own_life(shared, source, args);
        return true;
    }
    if name != HIT {
        return false;
    }
    let (Some(target), Some(weapon_name)) = (player_arg(args), args.get(1).and_then(Json::as_str))
    else {
        return true;
    };
    let weapon_name: String = weapon_name
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || *c == '_')
        .take(32)
        .collect();
    let now = Instant::now();
    let stats = weapon(&weapon_name);
    if check(shared, source, target, stats, now).is_some() {
        return true;
    }
    shared
        .borrow_mut()
        .lives
        .entry(source)
        .or_default()
        .last_hit = Some(now);
    let data = json!({
        "hitGlobalId": target,
        "weaponType": weapon_name,
        "weaponDamage": stats.damage,
    });
    // FiveM: weaponDamageEvent(sender, data); CancelEvent() stops it.
    if script::dispatch(
        shared,
        "weaponDamageEvent",
        source,
        &[Json::from(source), data],
        false,
    ) {
        return true;
    }
    damage(shared, target, stats.damage, Some((source, &weapon_name)));
    true
}

/// Take health from a player (or give it back with a negative amount).
/// Returns false for unknown or dead players.
pub fn damage(shared: &Shared, id: u32, amount: f32, by: Option<(u32, &str)>) -> bool {
    if !amount.is_finite() || !shared.borrow().peers.iter().any(|p| p.id == id) {
        return false;
    }
    let died = {
        let mut state = shared.borrow_mut();
        let life = state.lives.entry(id).or_default();
        if life.dead_since.is_some() {
            return false;
        }
        let stopped = by.map_or(0.0, |_| life.armour.min(amount.max(0.0)));
        life.armour -= stopped;
        life.health = (life.health - amount + stopped).clamp(0.0, life.max);
        let died = life.health <= 0.0;
        if died {
            life.dead_since = Some(Instant::now());
        }
        died
    };
    tell(shared, id, by);
    if died {
        died_event(shared, id, by);
    }
    true
}

/// Tell a player's game how they are, and who did it.
fn tell(shared: &Shared, id: u32, by: Option<(u32, &str)>) {
    let life = shared.borrow().lives.get(&id).cloned().unwrap_or_default();
    let (who, weapon) = by.unwrap_or((0, ""));
    let args = [
        life.health.into(),
        life.max.into(),
        life.armour.into(),
        who.into(),
        weapon.into(),
    ];
    send_client(shared, Some(id), HEALTH, &args);
}

/// What a player's own scripts want of their life.
fn own_life(shared: &Shared, id: u32, args: &[Json]) {
    let allowed = shared
        .borrow()
        .convar("sv_clientHealth")
        .is_some_and(|v| v.trim().eq_ignore_ascii_case("true"));
    if !allowed {
        static TOLD: std::sync::Once = std::sync::Once::new();
        TOLD.call_once(|| {
            let why = "A client script wants to change its player's health. The server decides unless server.cfg has `set sv_clientHealth true`.";
            script::out(shared, why);
        });
        return;
    }
    let what = args.first().and_then(Json::as_str).unwrap_or_default();
    let value = args.get(1).and_then(Json::as_f64).unwrap_or(0.0) as f32;
    match what {
        "health" => {
            set_health(shared, id, value);
        }
        "max" => set_max_health(shared, id, value),
        "armour" => set_armour(shared, id, value),
        "invincible" => {
            shared.borrow_mut().lives.entry(id).or_default().invincible = value != 0.0;
        }
        "revive" => {
            revive(shared, id);
            tell(shared, id, None);
        }
        _ => {}
    }
}

/// Alive, with full health.
fn revive(shared: &Shared, id: u32) {
    let mut state = shared.borrow_mut();
    let life = state.lives.entry(id).or_default();
    life.dead_since = None;
    life.health = life.max;
}

pub fn set_armour(shared: &Shared, id: u32, armour: f32) {
    if !armour.is_finite() || !shared.borrow().peers.iter().any(|p| p.id == id) {
        return;
    }
    shared.borrow_mut().lives.entry(id).or_default().armour = armour.clamp(0.0, 100.0);
    tell(shared, id, None);
}

/// Set a player's health outright (`SetEntityHealth`). 0 kills.
pub fn set_health(shared: &Shared, id: u32, health: f32) -> bool {
    let current = shared
        .borrow()
        .lives
        .get(&id)
        .map_or(MAX_HEALTH, |l| l.health);
    if !health.is_finite() {
        return false;
    }
    damage(shared, id, current - health, None)
}

pub fn set_max_health(shared: &Shared, id: u32, max: f32) {
    if !max.is_finite() || max < 1.0 || !shared.borrow().peers.iter().any(|p| p.id == id) {
        return;
    }
    {
        let mut state = shared.borrow_mut();
        let life = state.lives.entry(id).or_default();
        life.max = max.min(10_000.0);
        life.health = life.health.min(life.max);
    }
    tell(shared, id, None);
}

fn died_event(shared: &Shared, id: u32, by: Option<(u32, &str)>) {
    let name = |id: u32| {
        shared
            .borrow()
            .peers
            .iter()
            .find(|p| p.id == id)
            .map_or_else(|| format!("player {id}"), |p| p.name.clone())
    };
    match by {
        Some((killer, weapon)) => {
            script::out(
                shared,
                format!(
                    "{} ({id}) was killed by {} ({killer}) with {weapon}.",
                    name(id),
                    name(killer)
                ),
            );
            script::dispatch(
                shared,
                "baseevents:onPlayerKilled",
                id,
                &[
                    Json::from(killer),
                    json!({ "weaponhash": weapon, "killerType": "player" }),
                ],
                false,
            );
        }
        None => {
            script::dispatch(
                shared,
                "baseevents:onPlayerDied",
                id,
                &[Json::from(0), json!([])],
                false,
            );
        }
    }
}

/// Bring a dead (or living) player back with full health at their spawn.
pub fn respawn(shared: &Shared, id: u32) -> bool {
    if !shared.borrow().peers.iter().any(|p| p.id == id) {
        return false;
    }
    revive(shared, id);
    if let Some(session) = shared.borrow().session.clone() {
        session.approve_teleport(id, None);
    }
    send_client(shared, Some(id), RESPAWN, &[]);
    tell(shared, id, None);
    script::dispatch(shared, "sare:playerRespawned", id, &[Json::from(id)], false);
    true
}

/// Revive players whose respawn time is up, and forget players who left.
pub fn tick(shared: &Shared) {
    let due: Vec<u32> = {
        let mut state = shared.borrow_mut();
        let online: Vec<u32> = state.peers.iter().map(|p| p.id).collect();
        state.lives.retain(|id, _| online.contains(id));
        let Some(wait) = respawn_time_of(&state) else {
            return;
        };
        state
            .lives
            .iter()
            .filter(|(_, l)| l.dead_since.is_some_and(|at| at.elapsed() >= wait))
            .map(|(id, _)| *id)
            .collect()
    };
    for id in due {
        respawn(shared, id);
    }
}
fn respawn_time_of(state: &script::State) -> Option<Duration> {
    let seconds = state
        .convar("sv_respawnTime")
        .and_then(|v| v.trim().parse::<f32>().ok())
        .filter(|s| s.is_finite() && *s >= 0.0)
        .unwrap_or(5.0);
    (seconds > 0.0).then(|| Duration::from_secs_f32(seconds.min(600.0)))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn server_weapon_table_ignores_unknown_names_safely() {
        assert_eq!(weapon("fist").range, 2.5);
        assert!(weapon("AK47").range > weapon("PISTOL").range);
        let unknown = weapon("RAILGUN9000");
        assert!(unknown.damage <= 15.0 && unknown.range <= 50.0);
    }
}
