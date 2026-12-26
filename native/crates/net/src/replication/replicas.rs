//! A game's copies of the server's entities.
use super::{bytes::Reader, later, Ack, Fields, Kind, FIELDS, FULL};
use std::collections::{HashMap, VecDeque};

/// Removed entities remembered, so a late packet cannot bring them back.
const TOMBSTONES: usize = 1024;
/// Most entities a server can make a game keep.
const MAX_REPLICAS: usize = 16 * 1024;

pub struct Replica {
    pub kind: Kind,
    pub fields: Fields,
    /// Server time of the newest state, in milliseconds.
    pub time: u32,
    seq: u32,
    /// Kept from before a reconnect and not confirmed since.
    stale: bool,
}
/// A packet that is not what a host sends.
#[derive(Debug)]
pub struct Malformed;
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Header {
    pub seq: u32,
    pub server_ms: u32,
    /// The newest input the server had taken in.
    pub input_ack: u32,
}
#[derive(Default)]
pub struct Replicas {
    entities: HashMap<u32, Replica>,
    buried: VecDeque<(u32, u32)>,
    pub ack: Ack,
    /// Raised when anything but a player changes.
    pub revision: u64,
}
impl Replicas {
    pub fn get(&self, id: u32) -> Option<&Replica> {
        self.entities.get(&id)
    }
    pub fn iter(&self) -> impl Iterator<Item = (u32, &Replica)> {
        self.entities.iter().map(|(id, r)| (*id, r))
    }
    /// The connection starts over: the server counts packets from 1 again
    /// and sends everything in full. The old copies stay on screen until
    /// [`Replicas::drop_stale`].
    pub fn restart(&mut self) {
        self.ack = Ack::default();
        self.buried.clear();
        for replica in self.entities.values_mut() {
            replica.seq = 0;
            replica.stale = true;
        }
    }
    pub fn drop_stale(&mut self) {
        self.entities.retain(|_, r| !r.stale);
        self.revision += 1;
    }
    /// Take in one packet. `Ok(None)`: seen before. `Err`: malformed; the
    /// packet changed nothing and is not confirmed.
    pub fn apply(&mut self, packet: &[u8]) -> Result<Option<Header>, Malformed> {
        let mut r = Reader(packet);
        let mut header = || {
            Some(Header {
                seq: r.u32().filter(|s| *s != 0)?,
                server_ms: r.u32()?,
                input_ack: r.u32()?,
            })
        };
        let header = header().ok_or(Malformed)?;
        // Read it all first, so a bad packet leaves no half-applied state.
        type State<'a> = (u32, u16, Option<Kind>, Vec<(usize, &'a [u8])>);
        let mut parse = || -> Option<(Vec<u32>, Vec<State>)> {
            let mut removals = Vec::new();
            for _ in 0..r.varint()? {
                removals.push(r.int()?);
            }
            let mut states = Vec::new();
            while !r.is_empty() {
                let id = r.int()?;
                let mask = r.u16()?;
                let kind = if mask & FULL != 0 {
                    Some(Kind::from_u8(r.u8()?)?)
                } else {
                    None
                };
                let mut fields = Vec::new();
                for index in (0..FIELDS).filter(|i| mask & (1 << i) != 0) {
                    let len = r.u8()?;
                    fields.push((index, r.take(len.into())?));
                }
                states.push((id, mask, kind, fields));
            }
            Some((removals, states))
        };
        let (removals, states) = parse().ok_or(Malformed)?;
        let mut ack = self.ack;
        if !ack.receive(header.seq) {
            return Ok(None);
        }
        // Changes to an entity this game never got in full: the packet
        // with it is still on its way or lost. Leave this one unconfirmed.
        if states.iter().any(|(id, _, kind, _)| {
            kind.is_none()
                && !self.entities.contains_key(id)
                && !self
                    .buried
                    .iter()
                    .any(|(b, seq)| b == id && later(*seq, header.seq))
        }) {
            return Err(Malformed);
        }
        self.ack = ack;
        for id in removals {
            if self
                .entities
                .get(&id)
                .is_none_or(|e| !later(e.seq, header.seq))
            {
                self.entities.remove(&id);
                self.revision += 1;
                self.buried.push_back((id, header.seq));
                if self.buried.len() > TOMBSTONES {
                    self.buried.pop_front();
                }
            }
        }
        for (id, _, kind, fields) in states {
            if self
                .buried
                .iter()
                .any(|(b, seq)| *b == id && !later(header.seq, *seq))
            {
                continue;
            }
            if let Some(kind) = kind {
                let old = self.entities.get(&id);
                if old.is_some_and(|e| !later(header.seq, e.seq))
                    || old.is_none() && self.entities.len() >= MAX_REPLICAS
                {
                    continue;
                }
                let mut replica = Replica {
                    kind,
                    fields: Default::default(),
                    time: header.server_ms,
                    seq: header.seq,
                    stale: false,
                };
                for (index, data) in fields {
                    replica.fields[index] = data.to_vec();
                }
                self.revision += u64::from(kind != Kind::Player);
                self.entities.insert(id, replica);
            } else if let Some(replica) = self.entities.get_mut(&id) {
                if !later(header.seq, replica.seq) {
                    continue;
                }
                for (index, data) in fields {
                    replica.fields[index].clear();
                    replica.fields[index].extend(data);
                }
                self.revision += u64::from(replica.kind != Kind::Player);
                replica.time = header.server_ms;
                replica.seq = header.seq;
            }
        }
        Ok(Some(header))
    }
}
