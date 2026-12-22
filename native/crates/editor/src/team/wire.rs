//! Team Create messages and how they travel: a 4-byte little-endian length,
//! then the message as JSON.
use super::{Member, MemberId, Snapshot};
use crate::history::Command;
use serde::{Deserialize, Serialize};
use std::io::{self, Read, Write};
use std::ops::Range;

/// Largest message a guest sends (one edit, e.g. a big paste).
pub const MAX_FROM_GUEST: usize = 4 * 1024 * 1024;
/// Largest message the host sends (the whole world when someone joins).
pub const MAX_FROM_HOST: usize = 64 * 1024 * 1024;

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub enum Wire {
    /// Guest -> host, first message.
    Hello {
        protocol: u32,
        name: String,
        code: String,
    },
    /// Host -> new guest: you are in.
    Welcome {
        you: MemberId,
        snapshot: Snapshot,
        ids: Range<u64>,
        members: Vec<Member>,
    },
    /// Host -> guest: not admitted, or removed; the connection closes.
    Reject(String),
    /// Guest -> host: an edit the guest already made on its screen.
    /// `local` numbers the guest's own edits.
    Propose { local: u64, command: Command },
    /// Host -> everyone: edit number `revision`, by `author`.
    Applied {
        revision: u64,
        author: MemberId,
        local: u64,
        command: Command,
    },
    /// Host -> author: that edit did not fit the world; take it back.
    Refused { local: u64, reason: String },
    /// Guest -> host: running low on object ids.
    MoreIds,
    /// Host -> guest: hand out new objects' ids from here.
    Ids(Range<u64>),
    /// Guest -> host: my copy went wrong, send the whole world again.
    Resync,
    /// Host -> guest: the whole world, replacing the guest's copy.
    Snapshot(Snapshot),
    /// Host -> everyone: who is in the session.
    Members(Vec<Member>),
    /// Either way, when nothing else was sent for a while.
    Ping,
}

impl Wire {
    pub fn encode(&self) -> Vec<u8> {
        let json = serde_json::to_vec(self).expect("Team Create messages always serialize");
        let mut frame = Vec::with_capacity(json.len() + 4);
        frame.extend_from_slice(&(json.len() as u32).to_le_bytes());
        frame.extend_from_slice(&json);
        frame
    }
    /// Read one message of at most `max` bytes.
    pub fn read(reader: &mut impl Read, max: usize) -> io::Result<Self> {
        let mut length = [0; 4];
        reader.read_exact(&mut length)?;
        let length = u32::from_le_bytes(length) as usize;
        if length > max {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "Team Create message too large",
            ));
        }
        let mut json = vec![0; length];
        reader.read_exact(&mut json)?;
        serde_json::from_slice(&json).map_err(|e| io::Error::new(io::ErrorKind::InvalidData, e))
    }
    pub fn write(&self, writer: &mut impl Write) -> io::Result<()> {
        writer.write_all(&self.encode())?;
        writer.flush()
    }
}
