//! Small binary reader and writer. Reading never panics: anything short or
//! malformed gives `None`.

/// Distances are sent in steps of 1/256 m, speeds in 1/64 m/s.
const METRE: f32 = 256.0;
const SPEED: f32 = 64.0;
const TURN: f32 = 65536.0 / std::f32::consts::TAU;

pub fn varint(out: &mut Vec<u8>, mut value: u64) {
    while value >= 0x80 {
        out.push(value as u8 | 0x80);
        value >>= 7;
    }
    out.push(value as u8);
}
pub fn signed(out: &mut Vec<u8>, value: i64) {
    varint(out, ((value << 1) ^ (value >> 63)) as u64);
}
pub fn metres(out: &mut Vec<u8>, value: f32) {
    signed(out, (value * METRE).round() as i64);
}
pub fn speed(out: &mut Vec<u8>, value: f32) {
    signed(out, (value * SPEED).round() as i64);
}
/// Any angle in radians, as 1/65536 of a turn.
pub fn angle(out: &mut Vec<u8>, value: f32) {
    let steps = (value.rem_euclid(std::f32::consts::TAU) * TURN).round() as u32;
    out.extend((steps as u16).to_le_bytes());
}
pub fn text(out: &mut Vec<u8>, value: &str) {
    varint(out, value.len() as u64);
    out.extend(value.as_bytes());
}

pub struct Reader<'a>(pub &'a [u8]);
impl<'a> Reader<'a> {
    pub fn is_empty(&self) -> bool {
        self.0.is_empty()
    }
    pub fn take(&mut self, count: usize) -> Option<&'a [u8]> {
        if count > self.0.len() {
            return None;
        }
        let (head, rest) = self.0.split_at(count);
        self.0 = rest;
        Some(head)
    }
    pub fn u8(&mut self) -> Option<u8> {
        self.take(1).map(|b| b[0])
    }
    pub fn u16(&mut self) -> Option<u16> {
        Some(u16::from_le_bytes(self.take(2)?.try_into().ok()?))
    }
    pub fn u32(&mut self) -> Option<u32> {
        Some(u32::from_le_bytes(self.take(4)?.try_into().ok()?))
    }
    pub fn u64(&mut self) -> Option<u64> {
        Some(u64::from_le_bytes(self.take(8)?.try_into().ok()?))
    }
    pub fn varint(&mut self) -> Option<u64> {
        let mut value = 0_u64;
        for shift in (0..64).step_by(7) {
            let byte = self.u8()?;
            value |= u64::from(byte & 0x7f) << shift;
            if byte & 0x80 == 0 {
                return Some(value);
            }
        }
        None
    }
    /// A varint that must fit the wanted type.
    pub fn int<T: TryFrom<u64>>(&mut self) -> Option<T> {
        self.varint()?.try_into().ok()
    }
    pub fn signed(&mut self) -> Option<i64> {
        let raw = self.varint()?;
        Some((raw >> 1) as i64 ^ -((raw & 1) as i64))
    }
    pub fn metres(&mut self) -> Option<f32> {
        Some(self.signed()? as f32 / METRE)
    }
    pub fn speed(&mut self) -> Option<f32> {
        Some(self.signed()? as f32 / SPEED)
    }
    pub fn angle(&mut self) -> Option<f32> {
        let value = f32::from(self.u16()?) / TURN;
        Some(if value > std::f32::consts::PI {
            value - std::f32::consts::TAU
        } else {
            value
        })
    }
    pub fn text(&mut self, max: usize) -> Option<&'a str> {
        let len: usize = self.int()?;
        if len > max {
            return None;
        }
        std::str::from_utf8(self.take(len)?).ok()
    }
}
