//! What the fields mean: players' poses and server entities as bytes.
use super::bytes::{self, Reader};
use super::{Fields, FIELDS};
use crate::entities::{EntityKind, EntityState, ModelRef, NetEntity};
use crate::{Correction, PassengerSeat, Pose, RideReply, RideRequest, RideResult, VehiclePose};

const POSITION: usize = 0;
const ROTATION: usize = 1;
// Players.
const MOTION: usize = 2;
const LOOK: usize = 3;
const CAR: usize = 4;
const RIDE: usize = 5;
const STATUS: usize = 6;
const NAME: usize = 7;
/// Only from games to the server.
const REQUEST: usize = 8;
/// Only for the player's own game.
const CORRECTION: usize = 9;
// Server entities.
const VELOCITY: usize = 2;
const MODEL: usize = 3;
const COLOR: usize = 4;
const OWNER: usize = 5;

/// What a player's own game does not need back from the server.
pub const OWN_SKIP: u16 = 1 << POSITION | 1 << ROTATION | 1 << MOTION | 1 << CAR;
const TILT: f32 = 8000.0;
/// Longest player name in bytes (24 characters).
const MAX_NAME: usize = 96;

fn position(at: [f32; 3]) -> Vec<u8> {
    let mut out = Vec::with_capacity(12);
    at.into_iter().for_each(|v| bytes::metres(&mut out, v));
    out
}
fn read_position(r: &mut Reader) -> Option<[f32; 3]> {
    Some([r.metres()?, r.metres()?, r.metres()?])
}
fn rotation(out: &mut Vec<u8>, yaw: f32, pitch: f32, roll: f32) {
    bytes::angle(out, yaw);
    let tilt = [pitch, roll].map(|v| (v * TILT).round().clamp(-32768.0, 32767.0) as i64);
    if tilt != [0, 0] {
        tilt.into_iter().for_each(|v| bytes::signed(out, v));
    }
}
fn read_rotation(r: &mut Reader) -> Option<[f32; 3]> {
    let yaw = r.angle()?;
    if r.is_empty() {
        return Some([yaw, 0.0, 0.0]);
    }
    Some([yaw, r.signed()? as f32 / TILT, r.signed()? as f32 / TILT])
}

pub fn pose_fields(name: &str, pose: &Pose) -> Fields {
    let mut fields: Fields = Default::default();
    fields[POSITION] = position(pose.position);
    rotation(&mut fields[ROTATION], pose.yaw, pose.pitch, pose.roll);
    if pose.driving || pose.moving || pose.speed != 0.0 {
        let out = &mut fields[MOTION];
        out.push(u8::from(pose.driving) | u8::from(pose.moving) << 1);
        bytes::speed(out, pose.speed);
    }
    if (pose.car_model, pose.ped_model, pose.clothes) != (0, 0, 0) {
        for v in [pose.car_model, pose.ped_model, pose.clothes] {
            bytes::varint(&mut fields[LOOK], v.into());
        }
    }
    if let Some(car) = pose.vehicle {
        let out = &mut fields[CAR];
        let body = VehiclePose {
            position: pose.position,
            yaw: pose.yaw,
            pitch: pose.pitch,
            roll: pose.roll,
            speed: pose.speed,
            interior: 0,
        };
        // A driver is where the car is: one byte.
        if car == body {
            out.push(1);
        } else {
            out.push(2);
            out.push(car.interior);
            car.position.into_iter().for_each(|v| bytes::metres(out, v));
            bytes::speed(out, car.speed);
            rotation(out, car.yaw, car.pitch, car.roll);
        }
    }
    if pose.ride.is_some() || pose.ride_reply.is_some() {
        let out = &mut fields[RIDE];
        out.push(u8::from(pose.ride.is_some()) | u8::from(pose.ride_reply.is_some()) << 1);
        if let Some(seat) = pose.ride {
            bytes::varint(out, seat.owner.into());
            out.push(seat.seat);
        }
        if let Some(reply) = pose.ride_reply {
            bytes::varint(out, reply.sequence.into());
            let code = RideResult::ALL.iter().position(|r| *r == reply.result);
            out.push(code.expect("every result is listed") as u8);
        }
    }
    if pose.interior != 0 || pose.wanted != 0 || pose.paint.is_some() {
        let out = &mut fields[STATUS];
        out.extend([pose.interior, pose.wanted]);
        out.extend(pose.paint.into_iter().flatten());
    }
    bytes::text(&mut fields[NAME], name);
    if let Some(request) = pose.ride_request {
        let out = &mut fields[REQUEST];
        bytes::varint(out, request.sequence.into());
        if let Some(owner) = request.owner {
            bytes::varint(out, owner.into());
        }
    }
    fields
}
/// Tell this player's game to go back to where the server has them.
pub fn set_correction(fields: &mut Fields, correction: Correction) {
    bytes::varint(&mut fields[CORRECTION], correction.number.into());
    correction
        .position
        .into_iter()
        .for_each(|v| bytes::metres(&mut fields[CORRECTION], v));
}
pub fn read_correction(fields: &Fields) -> Option<Correction> {
    let mut r = Reader(&fields[CORRECTION]);
    Some(Correction {
        number: r.int()?,
        position: read_position(&mut r)?,
    })
}
/// A player's name and pose, or `None` when anything is malformed.
pub fn read_pose(fields: &Fields) -> Option<(String, Pose)> {
    let mut pose = Pose {
        position: match fields[POSITION].as_slice() {
            // The own entity comes without a position.
            [] => [0.0; 3],
            data => read_position(&mut Reader(data))?,
        },
        ..Pose::default()
    };
    if !fields[ROTATION].is_empty() {
        [pose.yaw, pose.pitch, pose.roll] = read_rotation(&mut Reader(&fields[ROTATION]))?;
    }
    if !fields[MOTION].is_empty() {
        let mut r = Reader(&fields[MOTION]);
        let flags = r.u8()?;
        (pose.driving, pose.moving) = (flags & 1 != 0, flags & 2 != 0);
        pose.speed = r.speed()?;
    }
    if !fields[LOOK].is_empty() {
        let mut r = Reader(&fields[LOOK]);
        (pose.car_model, pose.ped_model, pose.clothes) = (r.int()?, r.int()?, r.int()?);
    }
    if !fields[CAR].is_empty() {
        let mut r = Reader(&fields[CAR]);
        pose.vehicle = Some(match r.u8()? {
            1 => VehiclePose {
                position: pose.position,
                yaw: pose.yaw,
                pitch: pose.pitch,
                roll: pose.roll,
                speed: pose.speed,
                interior: 0,
            },
            2 => {
                let interior = r.u8()?;
                let position = read_position(&mut r)?;
                let speed = r.speed()?;
                let [yaw, pitch, roll] = read_rotation(&mut r)?;
                VehiclePose {
                    position,
                    yaw,
                    pitch,
                    roll,
                    speed,
                    interior,
                }
            }
            _ => return None,
        });
    }
    if !fields[RIDE].is_empty() {
        let mut r = Reader(&fields[RIDE]);
        let flags = r.u8()?;
        if flags & 1 != 0 {
            pose.ride = Some(PassengerSeat {
                owner: r.int()?,
                seat: r.u8()?,
            });
        }
        if flags & 2 != 0 {
            pose.ride_reply = Some(RideReply {
                sequence: r.int()?,
                result: *RideResult::ALL.get(usize::from(r.u8()?))?,
            });
        }
    }
    if !fields[STATUS].is_empty() {
        let mut r = Reader(&fields[STATUS]);
        (pose.interior, pose.wanted) = (r.u8()?, r.u8()?);
        if !r.is_empty() {
            pose.paint = r.take(3)?.try_into().ok();
        }
    }
    if !fields[REQUEST].is_empty() {
        let mut r = Reader(&fields[REQUEST]);
        pose.ride_request = Some(RideRequest {
            sequence: r.int()?,
            owner: if r.is_empty() { None } else { Some(r.int()?) },
        });
    }
    let name = match fields[NAME].as_slice() {
        [] => "",
        data => Reader(data).text(MAX_NAME)?,
    };
    pose.valid().then(|| (name.to_string(), pose))
}

pub fn entity_fields(entity: &NetEntity) -> Fields {
    let mut fields: Fields = Default::default();
    let state = &entity.state;
    fields[POSITION] = position(state.position);
    // Hundredths of a degree, so the headings scripts write stay exact.
    bytes::varint(
        &mut fields[ROTATION],
        (state.heading.rem_euclid(360.0) * 100.0).round() as u64,
    );
    if entity.velocity.iter().any(|v| v.abs() >= 1.0 / 128.0) {
        for v in entity.velocity {
            bytes::speed(&mut fields[VELOCITY], v);
        }
    }
    let out = &mut fields[MODEL];
    match &state.model {
        ModelRef::Hash(hash) => {
            out.push(0);
            bytes::signed(out, *hash);
        }
        ModelRef::Name(name) => {
            out.push(1);
            bytes::text(out, name);
        }
    }
    fields[COLOR].extend(state.color.into_iter().flatten());
    if (entity.owner, entity.epoch) != (0, 0) {
        bytes::varint(&mut fields[OWNER], entity.owner.into());
        bytes::varint(&mut fields[OWNER], entity.epoch.into());
    }
    fields
}
pub fn read_entity(handle: u32, kind: EntityKind, fields: &Fields) -> Option<NetEntity> {
    let mut model = Reader(&fields[MODEL]);
    let mut velocity = [0.0; 3];
    if !fields[VELOCITY].is_empty() {
        let mut r = Reader(&fields[VELOCITY]);
        velocity = [r.speed()?, r.speed()?, r.speed()?];
    }
    let (mut owner, mut epoch) = (0, 0);
    if !fields[OWNER].is_empty() {
        let mut r = Reader(&fields[OWNER]);
        (owner, epoch) = (r.int()?, r.int()?);
    }
    let entity = NetEntity {
        state: EntityState {
            handle,
            kind,
            position: read_position(&mut Reader(&fields[POSITION]))?,
            heading: Reader(&fields[ROTATION]).varint()? as f32 / 100.0,
            model: match model.u8()? {
                0 => ModelRef::Hash(model.signed()?),
                1 => ModelRef::Name(model.text(32)?.to_string()),
                _ => return None,
            },
            color: match fields[COLOR].as_slice() {
                [] => None,
                data => Some(data.try_into().ok()?),
            },
        },
        velocity,
        owner,
        epoch,
    };
    entity.valid().then_some(entity)
}

/// Fields on their own, outside a snapshot (a game's input).
pub fn write_fields(out: &mut Vec<u8>, fields: &Fields) {
    let mut mask = 0_u16;
    for (index, field) in fields.iter().enumerate() {
        mask |= u16::from(!field.is_empty()) << index;
    }
    out.extend(mask.to_le_bytes());
    for field in fields.iter().filter(|f| !f.is_empty()) {
        out.push(field.len() as u8);
        out.extend(field);
    }
}
pub fn read_fields(r: &mut Reader) -> Option<Fields> {
    let mut fields: Fields = Default::default();
    let mask = r.u16()?;
    for index in (0..FIELDS).filter(|i| mask & (1 << i) != 0) {
        let len = r.u8()?;
        fields[index] = r.take(len.into())?.to_vec();
    }
    Some(fields)
}
