//! State replication: entities on the server, copies in every nearby game.
//!
//! An entity is an ID, a [`Kind`], a position for relevance and up to
//! [`FIELDS`] small encoded fields (codec.rs gives them meaning). The server
//! ([`World`]) remembers when each field last changed, and per player
//! ([`Viewer`]) which change that player has confirmed. A packet carries, for
//! each entity, only the fields changed since then, with absolute values. So
//! a lost packet needs no resend of its own (the next one covers it), and
//! nothing is sent again once confirmed. Packets may be lost, repeated or
//! reordered; the game's copy ([`Replicas`]) still ends up the same.
pub mod bytes;
pub mod codec;
mod grid;
mod replicas;
#[cfg(test)]
mod tests;
mod viewer;
mod world;
pub use replicas::{Header, Replica, Replicas};
pub use viewer::{Focus, Viewer};
pub use world::{Placement, World};

/// Most fields an entity can have.
pub const FIELDS: usize = 15;
/// Mask bit: every field is here, the entity starts over.
const FULL: u16 = 1 << 15;
/// Largest encoded field.
pub const MAX_FIELD: usize = 255;
/// Contents of one packet: fits a UDP datagram on ordinary internet paths
/// with room for headers and encryption.
pub const MAX_PACKET: usize = 1150;
/// Encoded fields; an empty one means the default value.
pub type Fields = [Vec<u8>; FIELDS];

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
#[repr(u8)]
pub enum Kind {
    Player = 0,
    Vehicle = 1,
    Ped = 2,
    Object = 3,
}
impl Kind {
    fn from_u8(value: u8) -> Option<Self> {
        Some(match value {
            0 => Self::Player,
            1 => Self::Vehicle,
            2 => Self::Ped,
            3 => Self::Object,
            _ => return None,
        })
    }
}
/// `a` is a later sequence number than `b`, also after wrapping around.
pub fn later(a: u32, b: u32) -> bool {
    a != b && a.wrapping_sub(b) < u32::MAX / 2
}
/// Which of the last packets arrived: the newest and the 64 before it.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Ack {
    pub latest: u32,
    pub bits: u64,
}
impl Ack {
    /// Note packet `seq` as received; false when it already was (or is too
    /// old to tell).
    pub fn receive(&mut self, seq: u32) -> bool {
        if self.latest == 0 {
            *self = Self {
                latest: seq,
                bits: 0,
            };
            return true;
        }
        if later(seq, self.latest) {
            let shift = seq.wrapping_sub(self.latest);
            self.bits = if shift > 64 {
                0
            } else {
                self.bits.checked_shl(shift).unwrap_or(0) | 1 << (shift - 1)
            };
            self.latest = seq;
            return true;
        }
        let back = self.latest.wrapping_sub(seq);
        if back == 0 || back > 64 || self.bits & (1 << (back - 1)) != 0 {
            return false;
        }
        self.bits |= 1 << (back - 1);
        true
    }
    pub fn contains(&self, seq: u32) -> bool {
        let back = self.latest.wrapping_sub(seq);
        self.latest != 0 && (back == 0 || back <= 64 && self.bits & (1 << (back - 1)) != 0)
    }
}
