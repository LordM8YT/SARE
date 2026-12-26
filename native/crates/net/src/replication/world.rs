//! The server's entities with change tracking.
use super::{grid, Fields, Kind, FIELDS, MAX_FIELD};
use std::collections::{HashMap, HashSet};

/// Where an entity is, for deciding who gets it.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Placement {
    pub bucket: u32,
    /// Runtime coordinates (Y up).
    pub position: [f32; 3],
    /// Players within this many metres get it.
    pub range: f32,
    /// Everyone in the bucket gets it, seldom when out of range.
    pub everywhere: bool,
}
pub(super) struct Slot {
    pub kind: Kind,
    pub place: Placement,
    pub fields: Fields,
    /// When each field last changed, and the newest of those.
    pub changed: [u64; FIELDS],
    pub version: u64,
    cell: grid::Cell,
}
#[derive(Default)]
pub struct World {
    pub(super) slots: HashMap<u32, Slot>,
    pub(super) grid: grid::Grid,
    pub(super) everywhere: HashMap<u32, HashSet<u32>>,
    /// Never shrinks: only bounds how far the grid is searched.
    pub(super) widest: f32,
    clock: u64,
}
impl World {
    pub fn len(&self) -> usize {
        self.slots.len()
    }
    pub fn is_empty(&self) -> bool {
        self.slots.is_empty()
    }
    pub fn ids(&self) -> impl Iterator<Item = u32> + '_ {
        self.slots.keys().copied()
    }
    /// Add an entity or take over its new state. Fields that stay the same
    /// cost nothing. False (and no change) for unusable input.
    pub fn put(&mut self, id: u32, kind: Kind, place: Placement, fields: Fields) -> bool {
        if !place.position.iter().all(|v| v.is_finite())
            || !(0.0..=20_000.0).contains(&place.range)
            || fields.iter().any(|f| f.len() > MAX_FIELD)
        {
            return false;
        }
        self.widest = self.widest.max(place.range);
        self.clock += 1;
        let clock = self.clock;
        let cell = grid::Grid::cell(place.bucket, place.position);
        if self.slots.get(&id).is_some_and(|s| s.kind != kind) {
            return false;
        }
        match self.slots.entry(id) {
            std::collections::hash_map::Entry::Vacant(entry) => {
                entry.insert(Slot {
                    kind,
                    place,
                    fields,
                    changed: [clock; FIELDS],
                    version: clock,
                    cell,
                });
                self.grid.insert(cell, id);
                if place.everywhere {
                    self.everywhere.entry(place.bucket).or_default().insert(id);
                }
            }
            std::collections::hash_map::Entry::Occupied(entry) => {
                let slot = entry.into_mut();
                if slot.cell != cell {
                    self.grid.remove(slot.cell, id);
                    self.grid.insert(cell, id);
                    slot.cell = cell;
                }
                if (slot.place.everywhere, slot.place.bucket) != (place.everywhere, place.bucket) {
                    if let Some(set) = self.everywhere.get_mut(&slot.place.bucket) {
                        set.remove(&id);
                    }
                    if place.everywhere {
                        self.everywhere.entry(place.bucket).or_default().insert(id);
                    }
                }
                slot.place = place;
                for (index, field) in fields.into_iter().enumerate() {
                    if slot.fields[index] != field {
                        slot.fields[index] = field;
                        slot.changed[index] = clock;
                        slot.version = clock;
                    }
                }
            }
        }
        true
    }
    pub fn remove(&mut self, id: u32) -> bool {
        let Some(slot) = self.slots.remove(&id) else {
            return false;
        };
        self.grid.remove(slot.cell, id);
        if let Some(set) = self.everywhere.get_mut(&slot.place.bucket) {
            set.remove(&id);
            if set.is_empty() {
                self.everywhere.remove(&slot.place.bucket);
            }
        }
        true
    }
}
