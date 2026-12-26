//! What one player has been told, and what to tell them next.
use super::{bytes, Ack, World, FIELDS, FULL, MAX_PACKET};
use std::collections::{HashMap, VecDeque};

/// Entities stay until this much beyond their range, so walking along the
/// edge does not make them flicker.
const STAY: f32 = 1.1;
/// Packets remembered while waiting for a confirmation.
const HISTORY: usize = 256;
const MAX_REMOVALS: usize = 128;

/// The player a packet is for.
#[derive(Clone, Copy, Debug)]
pub struct Focus {
    /// The player's own entity. Always sent first.
    pub id: u32,
    /// Fields of the own entity to leave out (the game knows them best).
    pub own_skip: u16,
    pub bucket: u32,
    pub position: [f32; 3],
}
struct Known {
    /// Everything up to this change is confirmed; 0 = nothing yet.
    confirmed: u64,
    /// The change last sent, and when.
    sent: u64,
    sent_ms: Option<u32>,
    /// First packet of this life or, while leaving, of its removal.
    since: u32,
    leaving: bool,
}
struct Sent {
    seq: u32,
    at_ms: u32,
    states: Vec<(u32, u64)>,
    removals: Vec<u32>,
}
/// Bytes per tick a player gets: the start, and how far loss can push it
/// down or a good connection up.
const BUDGET: usize = 6_000;
const MIN_BUDGET: usize = 1_500;
const MAX_BUDGET: usize = 24_000;
/// More lost packets than this mean the connection is full, not just bad.
const HEAVY_LOSS: f32 = 0.15;

pub struct Viewer {
    known: HashMap<u32, Known>,
    history: VecDeque<Sent>,
    seq: u32,
    round_trip_ms: f32,
    budget: usize,
    arrived: u32,
    lost: u32,
    judged_ms: u32,
    loss: f32,
}
impl Default for Viewer {
    fn default() -> Self {
        Self {
            known: HashMap::new(),
            history: VecDeque::new(),
            seq: 0,
            round_trip_ms: 100.0,
            budget: BUDGET,
            arrived: 0,
            lost: 0,
            judged_ms: 0,
            loss: 0.0,
        }
    }
}

fn distance(a: [f32; 3], b: [f32; 3]) -> f32 {
    ((a[0] - b[0]).powi(2) + (a[2] - b[2]).powi(2)).sqrt()
}
/// Shortest time between two updates of an entity this far away.
fn interval(distance: f32, range: f32) -> u32 {
    match distance {
        d if d > range * STAY => 1000,
        d if d < 80.0 => 0,
        d if d < 200.0 => 100,
        _ => 200,
    }
}

impl Viewer {
    /// Entities this player has or is being sent.
    pub fn len(&self) -> usize {
        self.known.values().filter(|k| !k.leaving).count()
    }
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }
    #[cfg(test)]
    pub(super) fn known_is_forgotten(&self) -> bool {
        self.known.is_empty()
    }
    /// Bytes per tick this connection takes at the moment.
    pub fn budget(&self) -> usize {
        self.budget
    }
    /// Milliseconds until a confirmation, and the share of packets lost.
    pub fn quality(&self) -> (u32, f32) {
        (self.round_trip_ms as u32, self.loss)
    }
    #[cfg(test)]
    pub(super) fn set_budget(&mut self, bytes: usize) {
        self.budget = bytes;
    }
    /// How long to wait for a confirmation before sending again.
    fn patience(&self) -> u32 {
        (self.round_trip_ms * 1.5 + 100.0).min(1000.0) as u32
    }
    /// Take in which packets arrived.
    pub fn confirm(&mut self, ack: &Ack, now_ms: u32) {
        let patience = self.patience();
        let known = &mut self.known;
        self.history.retain(|sent| {
            let age = now_ms.wrapping_sub(sent.at_ms);
            if !ack.contains(sent.seq) {
                let overdue = super::later(ack.latest, sent.seq) && age > patience;
                self.lost += u32::from(overdue);
                return !overdue;
            }
            self.arrived += 1;
            if sent.seq == ack.latest {
                self.round_trip_ms += (age as f32 - self.round_trip_ms) * 0.1;
            }
            for (id, version) in &sent.states {
                if let Some(k) = known
                    .get_mut(id)
                    .filter(|k| !k.leaving && !super::later(k.since, sent.seq))
                {
                    k.confirmed = k.confirmed.max(*version);
                }
            }
            for id in &sent.removals {
                if known
                    .get(id)
                    .is_some_and(|k| k.leaving && !super::later(k.since, sent.seq))
                {
                    known.remove(id);
                }
            }
            false
        });
        if now_ms.wrapping_sub(self.judged_ms) >= 1000 && self.arrived + self.lost >= 10 {
            let loss = self.lost as f32 / (self.arrived + self.lost) as f32;
            self.loss = loss;
            self.budget = if loss > HEAVY_LOSS {
                (self.budget * 3 / 4).max(MIN_BUDGET)
            } else {
                (self.budget + self.budget / 8).min(MAX_BUDGET)
            };
            (self.arrived, self.lost, self.judged_ms) = (0, 0, now_ms);
        }
    }
    /// The packets for this tick, most important entities first, within
    /// the connection's budget. Always at least one, so the game hears the
    /// server's clock and which input arrived.
    pub fn build(
        &mut self,
        world: &World,
        focus: &Focus,
        now_ms: u32,
        input_ack: u32,
    ) -> Vec<Vec<u8>> {
        let first = self.seq.wrapping_add(1).max(1);
        let fresh = |since| Known {
            confirmed: 0,
            sent: 0,
            sent_ms: None,
            since,
            leaving: false,
        };
        let resend = self.patience();
        // Who is in scope now?
        let known = &mut self.known;
        let mut enter = |id: u32| {
            let k = known.entry(id).or_insert_with(|| fresh(first));
            if k.leaving {
                *k = fresh(first);
            }
        };
        world
            .grid
            .near(focus.bucket, focus.position, world.widest, |id| {
                let place = &world.slots[&id].place;
                if distance(place.position, focus.position) <= place.range {
                    enter(id);
                }
            });
        for id in world.everywhere.get(&focus.bucket).into_iter().flatten() {
            enter(*id);
        }
        // Who left, and what changed for the rest?
        let mut removals = Vec::new();
        let mut due = Vec::new();
        for (id, k) in known.iter_mut() {
            let slot = world.slots.get(id).filter(|s| {
                s.place.bucket == focus.bucket
                    && (s.place.everywhere
                        || distance(s.place.position, focus.position) <= s.place.range * STAY)
            });
            let waited = k.sent_ms.map(|at| now_ms.wrapping_sub(at));
            let Some(slot) = slot else {
                if !k.leaving {
                    *k = Known {
                        leaving: true,
                        ..fresh(first)
                    };
                    removals.push(*id);
                } else if waited.is_none_or(|w| w >= resend) {
                    removals.push(*id);
                }
                continue;
            };
            let mut mask = 0_u16;
            for (index, changed) in slot.changed.iter().enumerate() {
                if *changed > k.confirmed {
                    mask |= 1 << index;
                }
            }
            let own = *id == focus.id;
            if own {
                mask &= !focus.own_skip;
            }
            if mask == 0 && k.confirmed != 0 {
                continue;
            }
            let away = distance(slot.place.position, focus.position);
            // Ticks are not perfectly even; do not miss one by a hair.
            let pause = interval(away, slot.place.range).saturating_sub(10);
            let in_flight = k.sent == slot.version && waited.is_some_and(|w| w < resend);
            if !own && (in_flight || waited.is_some_and(|w| w < pause)) || own && in_flight {
                continue;
            }
            let urgency = if own {
                f32::INFINITY
            } else {
                waited.map_or(2000.0, |w| w as f32) / (1.0 + away / 40.0)
            };
            due.push((urgency, *id, mask));
        }
        due.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        removals.sort_unstable();
        removals.truncate(MAX_REMOVALS);

        let mut packets = Vec::new();
        let mut spent = 0;
        let mut due = due.into_iter().peekable();
        loop {
            self.seq = self.seq.wrapping_add(1).max(1);
            let mut packet = Vec::with_capacity(MAX_PACKET);
            packet.extend(self.seq.to_le_bytes());
            packet.extend(now_ms.to_le_bytes());
            packet.extend(input_ack.to_le_bytes());
            let gone = std::mem::take(&mut removals);
            bytes::varint(&mut packet, gone.len() as u64);
            for id in &gone {
                bytes::varint(&mut packet, u64::from(*id));
                if let Some(k) = self.known.get_mut(id) {
                    k.sent_ms = Some(now_ms);
                }
            }
            let mut states = Vec::new();
            while let Some((_, id, mask)) = due.peek().copied() {
                let slot = &world.slots[&id];
                let k = self.known.get_mut(&id).expect("due entities are known");
                let full = k.confirmed == 0;
                let start = packet.len();
                bytes::varint(&mut packet, u64::from(id));
                let mut sent = mask;
                for (index, field) in slot.fields.iter().enumerate() {
                    // In a full state, a missing field is the default.
                    if full && field.is_empty() {
                        sent &= !(1 << index);
                    }
                }
                packet.extend((sent | if full { FULL } else { 0 }).to_le_bytes());
                if full {
                    packet.push(slot.kind as u8);
                }
                for index in (0..FIELDS).filter(|i| sent & (1 << i) != 0) {
                    let field = &slot.fields[index];
                    packet.push(field.len() as u8);
                    packet.extend(field);
                }
                if packet.len() > MAX_PACKET && !states.is_empty() {
                    packet.truncate(start);
                    break;
                }
                due.next();
                k.sent = slot.version;
                k.sent_ms = Some(now_ms);
                states.push((id, slot.version));
            }
            spent += packet.len();
            packets.push(packet);
            self.history.push_back(Sent {
                seq: self.seq,
                at_ms: now_ms,
                states,
                removals: gone,
            });
            if self.history.len() > HISTORY {
                self.history.pop_front();
            }
            if due.peek().is_none() || spent + MAX_PACKET / 2 > self.budget {
                return packets;
            }
        }
    }
}
