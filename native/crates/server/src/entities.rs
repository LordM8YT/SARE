//! Server-owned vehicles, peds and objects (FiveM's server-side
//! `CreateVehicle`, `CreatePed`, `CreateObject`). The server keeps the
//! authoritative list; every player gets the entities in their own routing
//! bucket near them by replication (`take_changes`), and loses them again
//! when they are deleted or out of reach. Older games get every entity of
//! the bucket through `sa_net::entities` events (`pending`). Entities belong
//! to the resource that created them and are deleted when it stops.
//!
//! The server moves entities itself, by script or with a velocity. A script
//! can let players take control of one (`set_controllable`): its owner then
//! says where it is, within [`CONTROL_SPEED`] and [`CONTROL_RANGE`], until
//! they let go, leave, get too far away or the server overrules them.
use sa_net::entities::{
    EntityKind, EntityState, ModelRef, NetEntity, ENTITIES_PER_EVENT, FIRST_HANDLE, MAX_ENTITIES,
    MAX_ENTITY_SPEED,
};
use sa_net::{replication::Placement, EntityMove, MAX_MOVES};
use std::collections::{BTreeMap, BTreeSet};
use std::time::{Duration, Instant};

/// How far away players get an entity unless a script says otherwise, metres.
pub const DEFAULT_RANGE: f32 = 500.0;
/// Fastest a player may move an entity they control, metres a second.
pub const CONTROL_SPEED: f32 = 60.0;
/// Movement a player may catch up on after a pause, metres.
const CONTROL_BURST: f32 = 20.0;
/// How near a player must be to take control of an entity, metres.
pub const CONTROL_RANGE: f32 = 50.0;
/// Control ends beyond this, metres.
const CONTROL_KEEP: f32 = 150.0;
/// Entities with a velocity move this often.
const STEP: Duration = Duration::from_millis(50);
/// Older games get moving entities this often: each update is an event.
const EVENT_STEP: Duration = Duration::from_millis(500);

/// What players can do with an entity (`SetEntityInteraction`).
#[derive(Clone, Debug, PartialEq)]
pub struct Interaction {
    pub label: String,
    /// Metres.
    pub distance: f32,
    /// After one player used it, everyone waits this long.
    pub cooldown: Duration,
}

#[derive(Clone, Debug)]
pub struct Entity {
    pub state: EntityState,
    pub bucket: u32,
    pub resource: String,
    /// Bumped on every change, so players get the new state once.
    pub revision: u64,
    /// The player driving it. A driven vehicle is the driver's own synced
    /// car meanwhile, so players do not get it as an entity.
    pub driver: Option<u32>,
    /// Who drove it last; 0 = nobody yet.
    pub last_driver: u32,
    /// Metres a second along the world axes; the server moves it.
    pub velocity: [f32; 3],
    /// The player who controls it; 0 = the server.
    pub owner: u32,
    /// See `NetEntity::epoch`.
    pub epoch: u32,
    /// Players may ask for control.
    pub controllable: bool,
    /// How far away players get it, metres.
    pub range: f32,
    pub interaction: Option<Interaction>,
    pub last_used: Option<Instant>,
    /// Metres the owner may move it now, and when that was worked out.
    allowance: (f32, Instant),
    /// Older games still have to hear where it moved to.
    moved: bool,
}
impl Entity {
    fn net(&self) -> NetEntity {
        NetEntity {
            state: self.state.clone(),
            velocity: self.velocity,
            owner: self.owner,
            epoch: self.epoch,
        }
    }
}

/// A change for the players that get entities by replication.
#[derive(Debug, PartialEq)]
pub enum Change {
    Put(Box<NetEntity>, Placement),
    Remove(u32),
}
/// An entity changed hands.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OwnerChange {
    pub handle: u32,
    pub owner: u32,
    pub previous: u32,
}

#[derive(Default)]
pub struct Registry {
    entities: BTreeMap<u32, Entity>,
    next: u32,
    revision: u64,
    /// What each player was last sent: handle -> revision.
    known: BTreeMap<u32, BTreeMap<u32, u64>>,
    /// Changed, or gone, since `take_changes`.
    dirty: BTreeSet<u32>,
    owner_changes: Vec<OwnerChange>,
    stepped: Option<Instant>,
    events_stepped: Option<Instant>,
}

/// Events for one player: entity batches to send, then handles to delete.
#[derive(Debug, Default, PartialEq)]
pub struct Update {
    pub upserts: Vec<Vec<EntityState>>,
    pub deletes: Vec<u32>,
}
impl Update {
    pub fn is_empty(&self) -> bool {
        self.upserts.is_empty() && self.deletes.is_empty()
    }
}

impl Registry {
    pub fn create(
        &mut self,
        resource: &str,
        kind: EntityKind,
        model: ModelRef,
        position: [f32; 3],
        heading: f32,
    ) -> Result<u32, &'static str> {
        if !model.valid() {
            return Err("invalid model name");
        }
        if !position
            .iter()
            .all(|v| v.is_finite() && v.abs() < 100_000.0)
            || !heading.is_finite()
        {
            return Err("invalid position or heading");
        }
        if self.entities.len() >= MAX_ENTITIES {
            return Err("too many server entities");
        }
        // Handles are never reused while the server runs, so a stale
        // handle cannot reach a newer entity.
        let handle = FIRST_HANDLE
            .checked_add(self.next)
            .ok_or("entity handles exhausted")?;
        self.next += 1;
        self.revision += 1;
        self.entities.insert(
            handle,
            Entity {
                state: EntityState {
                    handle,
                    kind,
                    model,
                    position,
                    heading: heading.rem_euclid(360.0),
                    color: None,
                },
                bucket: 0,
                resource: resource.to_string(),
                revision: self.revision,
                driver: None,
                last_driver: 0,
                velocity: [0.0; 3],
                owner: 0,
                epoch: 0,
                controllable: false,
                range: DEFAULT_RANGE,
                interaction: None,
                last_used: None,
                allowance: (0.0, Instant::now()),
                moved: false,
            },
        );
        self.dirty.insert(handle);
        Ok(handle)
    }
    pub fn get(&self, handle: u32) -> Option<&Entity> {
        self.entities.get(&handle)
    }
    fn change(&mut self, handle: u32, edit: impl FnOnce(&mut Entity)) -> bool {
        let Some(entity) = self.entities.get_mut(&handle) else {
            return false;
        };
        edit(entity);
        self.revision += 1;
        entity.revision = self.revision;
        self.dirty.insert(handle);
        true
    }
    /// The server moved it: whatever its owner says about the time before
    /// no longer counts.
    fn overrule(entity: &mut Entity) {
        if entity.owner != 0 {
            entity.epoch += 1;
        }
    }
    pub fn set_position(&mut self, handle: u32, position: [f32; 3]) -> bool {
        position
            .iter()
            .all(|v| v.is_finite() && v.abs() < 100_000.0)
            && self.change(handle, |e| {
                e.state.position = position;
                Self::overrule(e);
            })
    }
    pub fn set_heading(&mut self, handle: u32, heading: f32) -> bool {
        heading.is_finite()
            && self.change(handle, |e| {
                e.state.heading = heading.rem_euclid(360.0);
                Self::overrule(e);
            })
    }
    /// Move an entity along with what it hangs on.
    pub fn carry(&mut self, handle: u32, position: [f32; 3], heading: f32) {
        let heading = heading.rem_euclid(360.0);
        let there = |e: &&Entity| e.state.position != position || e.state.heading != heading;
        if self.entities.get(&handle).filter(there).is_some() {
            self.change(handle, |e| {
                (e.state.position, e.state.heading) = (position, heading);
                e.velocity = [0.0; 3];
            });
        }
    }
    /// False for an entity that is gone or a speed over `MAX_ENTITY_SPEED`.
    pub fn set_velocity(&mut self, handle: u32, velocity: [f32; 3]) -> bool {
        velocity
            .iter()
            .all(|v| v.is_finite() && v.abs() <= MAX_ENTITY_SPEED)
            && self.change(handle, |e| {
                e.velocity = velocity;
                Self::overrule(e);
            })
    }
    pub fn set_range(&mut self, handle: u32, range: f32) -> bool {
        range.is_finite() && self.change(handle, |e| e.range = range.clamp(10.0, 20_000.0))
    }
    /// Let players take control, or not any more.
    pub fn set_controllable(&mut self, handle: u32, on: bool) -> bool {
        let known = self
            .entities
            .get_mut(&handle)
            .map(|e| e.controllable = on)
            .is_some();
        if !on {
            self.set_owner(handle, 0);
        }
        known
    }
    pub fn set_interaction(&mut self, handle: u32, interaction: Option<Interaction>) -> bool {
        self.entities
            .get_mut(&handle)
            .map(|e| e.interaction = interaction)
            .is_some()
    }
    /// Note a use of the entity.
    pub fn used(&mut self, handle: u32, now: Instant) {
        if let Some(e) = self.entities.get_mut(&handle) {
            e.last_used = Some(now);
        }
    }
    pub fn owned(&self, player: u32) -> Vec<u32> {
        let owned = self.entities.iter().filter(|(_, e)| e.owner == player);
        owned.map(|(h, _)| *h).collect()
    }
    /// Give control to `owner` (0 = the server). False when it is gone or
    /// that player controls as many as they can already.
    pub fn set_owner(&mut self, handle: u32, owner: u32) -> bool {
        let Some(previous) = self.entities.get(&handle).map(|e| e.owner) else {
            return false;
        };
        if previous == owner {
            return true;
        }
        if owner != 0 && self.owned(owner).len() >= MAX_MOVES {
            return false;
        }
        self.owner_changes.push(OwnerChange {
            handle,
            owner,
            previous,
        });
        self.change(handle, |e| {
            e.owner = owner;
            e.epoch += 1;
            e.velocity = [0.0; 3];
            e.allowance = (CONTROL_BURST, Instant::now());
        })
    }
    /// Take back what players can no longer control. `player` gives a
    /// connected player's bucket and world position.
    pub fn reclaim(&mut self, player: impl Fn(u32) -> Option<(u32, [f32; 3])>) {
        let lost: Vec<u32> = self
            .entities
            .iter()
            .filter(|(_, e)| e.owner != 0)
            .filter(|(_, e)| {
                e.driver.is_some()
                    || player(e.owner).is_none_or(|(bucket, at)| {
                        bucket != e.bucket || distance(at, e.state.position) > CONTROL_KEEP
                    })
            })
            .map(|(h, _)| *h)
            .collect();
        for handle in lost {
            self.set_owner(handle, 0);
        }
    }
    /// The player `owner` says where an entity they control is. Moves faster
    /// than [`CONTROL_SPEED`] are refused and undone.
    pub fn owner_move(&mut self, owner: u32, to: &EntityMove, now: Instant) -> bool {
        let Some(e) = self.entities.get_mut(&to.handle) else {
            return false;
        };
        // Sent before control changed or the server overruled them.
        if owner == 0 || e.owner != owner || e.epoch != to.epoch || e.driver.is_some() {
            return false;
        }
        let (left, at) = e.allowance;
        let gained = now.saturating_duration_since(at).as_secs_f32() * CONTROL_SPEED;
        let left = (left + gained).min(CONTROL_BURST);
        let step = distance(e.state.position, to.position);
        let valid = to
            .position
            .iter()
            .all(|v| v.is_finite() && v.abs() < 100_000.0)
            && to
                .velocity
                .iter()
                .all(|v| v.is_finite() && v.abs() <= MAX_ENTITY_SPEED)
            && to.heading.is_finite();
        if !valid || step > left {
            e.allowance = (left, now);
            e.epoch += 1;
            self.dirty.insert(to.handle);
            return false;
        }
        e.allowance = (left - step, now);
        let heading = to.heading.rem_euclid(360.0);
        if (e.state.position, e.state.heading, e.velocity) != (to.position, heading, to.velocity) {
            (e.state.position, e.state.heading, e.velocity) = (to.position, heading, to.velocity);
            e.moved = true;
            self.dirty.insert(to.handle);
        }
        true
    }
    /// Move the entities that have a velocity.
    pub fn advance(&mut self, now: Instant) {
        let last = *self.stepped.get_or_insert(now);
        let passed = now.saturating_duration_since(last);
        if passed >= STEP {
            self.stepped = Some(now);
            let seconds = passed.as_secs_f32().min(1.0);
            for (handle, e) in &mut self.entities {
                if e.owner != 0 || e.driver.is_some() || e.velocity == [0.0; 3] {
                    continue;
                }
                for (p, v) in e.state.position.iter_mut().zip(&mut e.velocity) {
                    *p += *v * seconds;
                    // The end of the world stops it.
                    if p.abs() >= 99_999.0 {
                        *p = p.clamp(-99_999.0, 99_999.0);
                        *v = 0.0;
                    }
                }
                e.moved = true;
                self.dirty.insert(*handle);
            }
        }
        let last = *self.events_stepped.get_or_insert(now);
        if now.saturating_duration_since(last) >= EVENT_STEP {
            self.events_stepped = Some(now);
            for e in self.entities.values_mut().filter(|e| e.moved) {
                e.moved = false;
                self.revision += 1;
                e.revision = self.revision;
            }
        }
    }
    /// Everything that changed since the last call, for replication.
    pub fn take_changes(&mut self) -> Vec<Change> {
        std::mem::take(&mut self.dirty)
            .into_iter()
            .map(|handle| match self.entities.get(&handle) {
                Some(e) if e.driver.is_none() => Change::Put(
                    Box::new(e.net()),
                    Placement {
                        bucket: e.bucket,
                        position: crate::natives::runtime_position(e.state.position),
                        range: e.range,
                        everywhere: false,
                    },
                ),
                _ => Change::Remove(handle),
            })
            .collect()
    }
    pub fn take_owner_changes(&mut self) -> Vec<OwnerChange> {
        std::mem::take(&mut self.owner_changes)
    }
    pub fn set_bucket(&mut self, handle: u32, bucket: u32) -> bool {
        self.change(handle, |e| e.bucket = bucket)
    }
    pub fn set_color(&mut self, handle: u32, color: Option<[u8; 3]>) -> bool {
        self.change(handle, |e| e.state.color = color)
    }
    pub fn set_driver(&mut self, handle: u32, driver: Option<u32>) -> bool {
        if driver.is_some() {
            self.set_owner(handle, 0);
        }
        self.change(handle, |e| {
            e.driver = driver;
            e.last_driver = driver.unwrap_or(e.last_driver);
            e.velocity = [0.0; 3];
        })
    }
    /// Move a driven vehicle along with its driver. Players do not get
    /// driven vehicles, so this does not count as a change for them.
    pub fn follow(&mut self, handle: u32, position: [f32; 3], heading: f32) {
        if let Some(e) = self.entities.get_mut(&handle) {
            if position
                .iter()
                .all(|v| v.is_finite() && v.abs() < 100_000.0)
                && heading.is_finite()
            {
                e.state.position = position;
                e.state.heading = heading.rem_euclid(360.0);
            }
        }
    }
    pub fn delete(&mut self, handle: u32) -> bool {
        self.dirty.insert(handle);
        self.entities.remove(&handle).is_some()
    }
    /// Delete every entity `resource` created; returns their handles.
    pub fn delete_owned_by(&mut self, resource: &str) -> Vec<u32> {
        let handles: Vec<u32> = self
            .entities
            .iter()
            .filter(|(_, e)| e.resource == resource)
            .map(|(h, _)| *h)
            .collect();
        for handle in &handles {
            self.delete(*handle);
        }
        handles
    }
    /// Handles of one kind, in creation order (`GetAllVehicles` ...).
    pub fn all(&self, kind: EntityKind) -> Vec<u32> {
        self.entities
            .values()
            .filter(|e| e.state.kind == kind)
            .map(|e| e.state.handle)
            .collect()
    }
    /// What `player`, now in `bucket`, still needs. Call `confirm` once the
    /// events are queued; until then the same update is produced again.
    pub fn pending(&self, player: u32, bucket: u32) -> Update {
        let empty = BTreeMap::new();
        let known = self.known.get(&player).unwrap_or(&empty);
        let changed: Vec<EntityState> = self
            .entities
            .values()
            .filter(|e| {
                e.bucket == bucket
                    && e.driver.is_none()
                    && known.get(&e.state.handle) != Some(&e.revision)
            })
            .map(|e| e.state.clone())
            .collect();
        let deletes = known
            .keys()
            .filter(|h| {
                self.entities
                    .get(h)
                    .is_none_or(|e| e.bucket != bucket || e.driver.is_some())
            })
            .copied()
            .collect();
        Update {
            upserts: changed
                .chunks(ENTITIES_PER_EVENT)
                .map(<[EntityState]>::to_vec)
                .collect(),
            deletes,
        }
    }
    /// Record what was sent: the upsert batches in `sent_batches` (a prefix
    /// of the update) and, if `deletes_sent`, its deletions.
    pub fn confirm(
        &mut self,
        player: u32,
        update: &Update,
        sent_batches: usize,
        deletes_sent: bool,
    ) {
        let known = self.known.entry(player).or_default();
        for state in update.upserts.iter().take(sent_batches).flatten() {
            if let Some(entity) = self.entities.get(&state.handle) {
                known.insert(state.handle, entity.revision);
            }
        }
        if deletes_sent {
            for handle in &update.deletes {
                known.remove(handle);
            }
        }
    }
    /// Forget players who left, so a reused player ID starts from scratch.
    pub fn retain_players(&mut self, players: &BTreeSet<u32>) {
        self.known.retain(|id, _| players.contains(id));
    }
}

fn distance(a: [f32; 3], b: [f32; 3]) -> f32 {
    let squares = a.iter().zip(b).map(|(a, b)| (a - b).powi(2));
    squares.sum::<f32>().sqrt()
}

#[cfg(test)]
mod tests {
    use super::*;
    fn crate_at(r: &mut Registry, x: f32) -> u32 {
        let model = ModelRef::Name("crate".into());
        r.create("a", EntityKind::Object, model, [x, 0.0, 0.0], 0.0)
            .unwrap()
    }
    fn to(r: &Registry, handle: u32, x: f32) -> EntityMove {
        EntityMove {
            handle,
            epoch: r.get(handle).unwrap().epoch,
            position: [x, 0.0, 0.0],
            heading: 90.0,
            velocity: [0.0; 3],
        }
    }
    #[test]
    fn owners_move_their_entity_and_nobody_else_does() {
        let mut r = Registry::default();
        let (a, start) = (crate_at(&mut r, 0.0), Instant::now());
        let at = |s: f32| start + Duration::from_secs_f32(s);
        // The server owns it at first.
        assert!(!r.owner_move(1, &to(&r, a, 1.0), at(0.1)));
        assert!(r.set_owner(a, 1));
        assert!(!r.owner_move(2, &to(&r, a, 1.0), at(0.1)));
        assert!(r.owner_move(1, &to(&r, a, 1.0), at(0.2)));
        assert_eq!(r.get(a).unwrap().state.position[0], 1.0);
        assert_eq!(r.get(a).unwrap().state.heading, 90.0);
        // Too fast: refused, and what the game sent meanwhile is void.
        let old = to(&r, a, 2.0);
        assert!(!r.owner_move(1, &to(&r, a, 500.0), at(0.3)));
        assert!(!r.owner_move(1, &old, at(0.4)));
        assert_eq!(r.get(a).unwrap().state.position[0], 1.0);
        assert!(r.owner_move(1, &to(&r, a, 2.0), at(0.5)));
        // The same goes when a script moves it, or takes it away.
        let old = to(&r, a, 3.0);
        assert!(r.set_position(a, [100.0, 0.0, 0.0]));
        assert!(!r.owner_move(1, &old, at(0.6)));
        let old = to(&r, a, 101.0);
        r.set_controllable(a, false);
        assert!(!r.owner_move(1, &old, at(0.7)));
        assert_eq!(r.get(a).unwrap().owner, 0);
        let changes: Vec<_> = r.take_owner_changes().iter().map(|c| c.owner).collect();
        assert_eq!(changes, [1, 0]);
    }
    #[test]
    fn sustained_moves_stay_under_the_speed_limit() {
        let mut r = Registry::default();
        let a = crate_at(&mut r, 0.0);
        r.set_owner(a, 1);
        let start = Instant::now();
        // 5 m every 50 ms is 100 m/s: some of it has to be refused.
        for i in 1..=100_u32 {
            let x = r.get(a).unwrap().state.position[0] + 5.0;
            r.owner_move(1, &to(&r, a, x), start + Duration::from_millis(50) * i);
        }
        let went = r.get(a).unwrap().state.position[0];
        assert!(
            (250.0..=5.0 * CONTROL_SPEED + CONTROL_BURST + 1.0).contains(&went),
            "{went}"
        );
    }
    #[test]
    fn control_returns_to_the_server_when_the_owner_leaves_or_is_far_away() {
        let mut r = Registry::default();
        let all: Vec<u32> = (0..4).map(|_| crate_at(&mut r, 0.0)).collect();
        for (handle, owner) in all.iter().zip([1, 2, 3, 4]) {
            assert!(r.set_owner(*handle, owner));
        }
        r.reclaim(|p| match p {
            1 => Some((0, [10.0, 0.0, 0.0])),
            2 => Some((0, [900.0, 0.0, 0.0])),
            3 => Some((7, [10.0, 0.0, 0.0])),
            _ => None,
        });
        let owners: Vec<u32> = all.iter().map(|h| r.get(*h).unwrap().owner).collect();
        assert_eq!(owners, [1, 0, 0, 0]);
        // One player cannot hoard them.
        for _ in 0..MAX_MOVES {
            let handle = crate_at(&mut r, 0.0);
            r.set_owner(handle, 1);
        }
        assert_eq!(r.owned(1).len(), MAX_MOVES);
    }
    #[test]
    fn a_velocity_moves_an_entity_and_changes_are_reported_once() {
        let mut r = Registry::default();
        let a = crate_at(&mut r, 2500.0);
        assert!(matches!(&r.take_changes()[..], [Change::Put(e, place)]
            if e.state.handle == a && place.position[0] == 0.0 && place.range == DEFAULT_RANGE));
        assert!(r.take_changes().is_empty());
        let start = Instant::now();
        assert!(!r.set_velocity(a, [f32::NAN, 0.0, 0.0]));
        assert!(!r.set_velocity(a, [1e4, 0.0, 0.0]));
        assert!(r.set_velocity(a, [4.0, 0.0, 0.0]));
        sync(&mut r, 1, 0);
        for i in 0..=100 {
            r.advance(start + Duration::from_millis(20) * i);
        }
        let x = r.get(a).unwrap().state.position[0];
        assert!((x - 2508.0).abs() < 0.3, "{x}");
        assert_eq!(r.take_changes().len(), 1);
        // Older games hear it too, now and then.
        assert_eq!(handles(&sync(&mut r, 1, 0)), [a]);
        r.set_driver(a, Some(3));
        assert_eq!(r.take_changes(), [Change::Remove(a)]);
        r.delete(a);
        assert_eq!(r.take_changes(), [Change::Remove(a)]);
    }
    fn sync(r: &mut Registry, player: u32, bucket: u32) -> Update {
        let update = r.pending(player, bucket);
        r.confirm(player, &update, update.upserts.len(), true);
        update
    }
    fn handles(update: &Update) -> Vec<u32> {
        update.upserts.iter().flatten().map(|s| s.handle).collect()
    }
    #[test]
    fn driven_vehicles_leave_every_player_and_come_back_where_they_were_left() {
        let mut r = Registry::default();
        let car = r
            .create(
                "a",
                EntityKind::Vehicle,
                ModelRef::Name("sedan".into()),
                [1.0, 2.0, 3.0],
                0.0,
            )
            .unwrap();
        assert_eq!(handles(&sync(&mut r, 1, 0)), [car]);
        assert!(r.set_driver(car, Some(1)));
        assert_eq!(sync(&mut r, 1, 0).deletes, [car]);
        assert!(sync(&mut r, 2, 0).is_empty());
        r.follow(car, [40.0, 50.0, 3.0], 450.0);
        assert!(sync(&mut r, 1, 0).is_empty());
        assert!(r.set_driver(car, None));
        let back = sync(&mut r, 2, 0);
        assert_eq!(back.upserts[0][0].position, [40.0, 50.0, 3.0]);
        assert_eq!(back.upserts[0][0].heading, 90.0);
        assert!(r.set_color(car, Some([1, 2, 3])));
        assert_eq!(sync(&mut r, 2, 0).upserts[0][0].color, Some([1, 2, 3]));
    }
    #[test]
    fn players_get_entities_of_their_bucket_once_and_lose_them_on_change() {
        let mut r = Registry::default();
        let car = r
            .create(
                "a",
                EntityKind::Vehicle,
                ModelRef::Name("infernus".into()),
                [1.0, 2.0, 3.0],
                -90.0,
            )
            .unwrap();
        let ped = r
            .create("b", EntityKind::Ped, ModelRef::Hash(7), [0.0; 3], 0.0)
            .unwrap();
        assert!(car >= FIRST_HANDLE);
        assert_eq!(r.get(car).unwrap().state.heading, 270.0);
        assert_eq!(handles(&sync(&mut r, 1, 0)), [car, ped]);
        assert!(sync(&mut r, 1, 0).is_empty());
        // A change is sent again; the other player in bucket 5 sees nothing.
        assert!(r.set_position(car, [5.0, 5.0, 5.0]));
        assert_eq!(handles(&sync(&mut r, 1, 0)), [car]);
        assert!(sync(&mut r, 2, 5).is_empty());
        // Moving the car to bucket 5 swaps who has it.
        r.set_bucket(car, 5);
        assert_eq!(sync(&mut r, 1, 0).deletes, [car]);
        assert_eq!(handles(&sync(&mut r, 2, 5)), [car]);
        // The player follows into bucket 5: the ped leaves, the car arrives.
        let update = sync(&mut r, 1, 5);
        assert_eq!((handles(&update), update.deletes), (vec![car], vec![ped]));
        // Stopping resource "a" deletes its car for everyone who had it.
        assert_eq!(r.delete_owned_by("a"), [car]);
        assert_eq!(sync(&mut r, 1, 5).deletes, [car]);
        assert_eq!(sync(&mut r, 2, 5).deletes, [car]);
        assert_eq!(r.all(EntityKind::Ped), [ped]);
        // Unsent batches are produced again; departed players are forgotten.
        let fresh = r.pending(3, 0);
        r.confirm(3, &fresh, 0, true);
        assert_eq!(r.pending(3, 0), fresh);
        r.retain_players(&BTreeSet::from([1]));
        assert!(!r.known.contains_key(&2));
    }
    #[test]
    fn limits_and_invalid_input_are_refused_and_batches_are_bounded() {
        let mut r = Registry::default();
        let bad = ModelRef::Name("../x".into());
        assert!(r
            .create("a", EntityKind::Object, bad, [0.0; 3], 0.0)
            .is_err());
        let model = ModelRef::Name("prop".into());
        assert!(r
            .create(
                "a",
                EntityKind::Object,
                model.clone(),
                [f32::NAN, 0.0, 0.0],
                0.0
            )
            .is_err());
        for _ in 0..MAX_ENTITIES {
            r.create("a", EntityKind::Object, model.clone(), [0.0; 3], 0.0)
                .unwrap();
        }
        assert!(r
            .create("a", EntityKind::Object, model, [0.0; 3], 0.0)
            .is_err());
        let update = r.pending(1, 0);
        assert_eq!(
            update.upserts.len(),
            MAX_ENTITIES.div_ceil(ENTITIES_PER_EVENT)
        );
        assert!(update.upserts.iter().all(|b| b.len() <= ENTITIES_PER_EVENT));
        assert!(!r.set_position(FIRST_HANDLE, [f32::INFINITY, 0.0, 0.0]));
        assert!(!r.delete(1));
    }
}
