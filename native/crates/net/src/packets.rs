//! Latest-only packets: a game's input to the server, snapshots back, and
//! probes that find out whether UDP gets through. The same bytes travel as
//! UDP packets or, when UDP is blocked, as frames on the TCP connection.
use crate::replication::bytes::{self, Reader};
use crate::replication::{codec, Ack};
use crate::Pose;
use serde::{Deserialize, Serialize};

// First byte of each packet. JSON frames start with '{' or '"'.
pub const INPUT: u8 = 1;
pub const PROBE: u8 = 2;
pub const SNAPSHOT: u8 = 3;
pub const PROBE_REPLY: u8 = 4;
pub const VOICE: u8 = 5;
pub const VOICE_FROM: u8 = 6;
/// Entities one game may move at a time.
pub const MAX_MOVES: usize = 24;

/// What a game offers in `Hello`.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Offer {
    /// Coming back to a session after losing the connection.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub resume: Option<Resume>,
    /// The game understands voice chat (voice.rs).
    #[serde(default, skip_serializing_if = "std::ops::Not::not")]
    pub voice: bool,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Resume {
    pub id: u32,
    pub proof: String,
    /// The last event this game got from the server.
    pub received: u64,
}
/// What the server answers in `Welcome`.
#[derive(Clone, Debug, Default, Serialize, Deserialize)]
pub struct Accept {
    /// UDP is open on the port the game connected to.
    pub udp: bool,
    /// Seconds a lost player's place is kept; 0 = not at all.
    pub grace: u32,
    /// How far voices carry, in half metres; 0 = no voice chat.
    #[serde(default, skip_serializing_if = "crate::is_zero")]
    pub voice: u8,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub resumed: Option<Resumed>,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Resumed {
    pub proof: String,
    /// The last event the server got from this game.
    pub received: u64,
}

/// A game moving an entity it owns.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct EntityMove {
    pub handle: u32,
    /// The ownership this move was made under (see `NetEntity::epoch`).
    pub epoch: u32,
    pub position: [f32; 3],
    pub heading: f32,
    pub velocity: [f32; 3],
}
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Input {
    pub seq: u32,
    pub ack: Ack,
    /// The game hears the server over UDP.
    pub hears_udp: bool,
    /// The last server correction this game applied.
    pub correction: u32,
    pub pose: Pose,
    pub moves: Vec<EntityMove>,
}
impl Input {
    pub fn write(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(96);
        out.push(INPUT);
        out.push(u8::from(self.hears_udp));
        out.extend(self.seq.to_le_bytes());
        out.extend(self.ack.latest.to_le_bytes());
        out.extend(self.ack.bits.to_le_bytes());
        bytes::varint(&mut out, self.correction.into());
        codec::write_fields(&mut out, &codec::pose_fields("", &self.pose));
        for m in self.moves.iter().take(MAX_MOVES) {
            bytes::varint(&mut out, m.handle.into());
            bytes::varint(&mut out, m.epoch.into());
            m.position
                .into_iter()
                .for_each(|v| bytes::metres(&mut out, v));
            let heading = (m.heading.rem_euclid(360.0) * 100.0).round();
            bytes::varint(&mut out, heading as u64);
            m.velocity
                .into_iter()
                .for_each(|v| bytes::speed(&mut out, v));
        }
        out
    }
    /// Reads a packet without its first byte. `None` when malformed.
    pub fn read(data: &[u8]) -> Option<Self> {
        let mut r = Reader(data);
        let hears_udp = r.u8()? & 1 != 0;
        let seq = r.u32().filter(|s| *s != 0)?;
        let ack = Ack {
            latest: r.u32()?,
            bits: r.u64()?,
        };
        let correction = r.int()?;
        let (_, pose) = codec::read_pose(&codec::read_fields(&mut r)?)?;
        let mut moves = Vec::new();
        while !r.is_empty() {
            if moves.len() == MAX_MOVES {
                return None;
            }
            moves.push(EntityMove {
                handle: r.int()?,
                epoch: r.int()?,
                position: [r.metres()?, r.metres()?, r.metres()?],
                heading: r.int::<u16>()? as f32 / 100.0,
                velocity: [r.speed()?, r.speed()?, r.speed()?],
            });
        }
        Some(Self {
            seq,
            ack,
            hears_udp,
            correction,
            pose,
            moves,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::VehiclePose;
    #[test]
    fn inputs_round_trip_and_the_largest_fits_one_packet() {
        let car = VehiclePose {
            position: [-19_999.5, 19_999.5, -19_999.5],
            pitch: 3.9,
            roll: -3.9,
            ..VehiclePose::default()
        };
        let input = Input {
            seq: u32::MAX,
            ack: Ack {
                latest: u32::MAX,
                bits: u64::MAX,
            },
            hears_udp: true,
            correction: u32::MAX,
            pose: Pose {
                position: car.position,
                pitch: 3.9,
                roll: -3.9,
                speed: 200.0,
                vehicle: Some(VehiclePose {
                    speed: -200.0,
                    ..car
                }),
                ..Pose::default()
            },
            moves: vec![
                EntityMove {
                    handle: u32::MAX,
                    epoch: u32::MAX,
                    position: [-99_999.5; 3],
                    heading: 90.0,
                    velocity: [-200.0; 3],
                };
                MAX_MOVES
            ],
        };
        let bytes = input.write();
        assert!(
            bytes.len() <= crate::replication::MAX_PACKET,
            "{}",
            bytes.len()
        );
        assert_eq!((bytes[0], Input::read(&bytes[1..])), (INPUT, Some(input)));
        for cut in 1..bytes.len() - 1 {
            // Cut short: refused, or (at a move's edge) just fewer moves.
            if let Some(short) = Input::read(&bytes[1..cut]) {
                assert!(short.moves.len() < MAX_MOVES);
            }
        }
        let mut long = bytes.clone();
        long.extend(&bytes[bytes.len() - 40..]);
        assert_eq!(Input::read(&long[1..]), None);
    }
}
