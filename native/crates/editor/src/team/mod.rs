//! Team Create: several people build one world together, live.
//!
//! One editor **hosts** the world it has open; the others **join** it with
//! the host's address and join code. The host's document is the real one:
//! only the host saves to disk.
//!
//! Every change in Build Mode is already a [`Command`], so editors share
//! commands rather than the world:
//!
//! 1. A guest applies its own edit at once (no waiting) and sends it to the
//!    host as a proposal.
//! 2. The host applies proposals in the order they arrive, numbers each one
//!    and sends it to everyone, the author included.
//! 3. Each guest keeps its own edits that the host has not confirmed yet on
//!    top of the confirmed world. When someone else's edit arrives, the
//!    guest takes its own unconfirmed edits back, applies the other edit and
//!    then its own again, so every editor ends up with the host's order.
//!
//! Conflicts: edits replace whole objects, so when two people change the
//! same object the later one wins. An edit that no longer fits (it moves an
//! object someone just deleted) is refused by the host and taken back on
//! the author's screen ([`Event::Dropped`]).
//!
//! New objects need ids nobody else picks. The host grants every editor a
//! block of [`ID_BLOCK`] ids ([`sa_scene::world_layout::IdBlock`]) and a
//! fresh block before one runs out.
//!
//! The pure logic is in [`Authority`] (host) and [`Replica`] (guest) so it
//! can be tested without sockets; [`Host`] and [`Guest`] carry it over TCP.
//! Networking runs on its own threads; the editor calls `poll` once a frame,
//! which never blocks.
use crate::history::{Command, WorldInfo};
use serde::{Deserialize, Serialize};
use std::ops::Range;

mod authority;
mod net;
mod replica;
mod wire;

pub use authority::{Authority, Outgoing};
pub use net::{Guest, Host};
pub use replica::Replica;
pub use wire::Wire;

/// The port Team Create uses unless the host picks another. Not the game's
/// port, so a world can be tested on a local server while it is edited.
pub const DEFAULT_PORT: u16 = 7790;
/// Bumped whenever [`Wire`] changes in a way older editors cannot read.
pub const PROTOCOL: u32 = 1;
/// People in one session, the host included.
pub const MAX_MEMBERS: usize = 16;
/// Object ids granted at a time.
pub const ID_BLOCK: u64 = 100_000;

/// An editor in the session. The host is always member 0.
pub type MemberId = u32;
pub const HOST: MemberId = 0;

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Member {
    pub id: MemberId,
    pub name: String,
}

/// What the world looks like when someone joins (or needs a fresh copy).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Snapshot {
    /// Number of the newest edit in it.
    pub revision: u64,
    pub layout: sa_scene::world_layout::Layout,
    pub info: WorldInfo,
}

/// What a session tells the editor.
#[derive(Clone, Debug, PartialEq)]
pub enum Event {
    /// Guests: joined. The document is now the host's world.
    Joined { you: MemberId },
    /// Who is in the session now.
    Members(Vec<Member>),
    /// Someone else changed the world.
    Changed {
        by: MemberId,
        label: String,
        touched: Vec<sa_scene::world_layout::NodeId>,
    },
    /// One of this editor's own edits did not go through and was taken
    /// back; forget it in the undo history.
    Dropped {
        command: Box<Command>,
        reason: String,
    },
    /// Guests: the document was replaced with a fresh copy from the host.
    Resynced,
    /// The session is over (left, refused, or the connection was lost).
    Ended(String),
}

/// A short code the host reads out to friends; checked when they join.
/// Not a password: anyone who can reach the port and knows it may build.
pub fn join_code() -> String {
    use std::hash::{BuildHasher, Hasher};
    // Without 0/O and 1/I, which are easy to mix up when read out.
    const LETTERS: &[u8] = b"ABCDEFGHJKLMNPQRSTUVWXYZ23456789";
    let mut hasher = std::collections::hash_map::RandomState::new().build_hasher();
    hasher.write_u128(
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_nanos()),
    );
    let mut bits = hasher.finish();
    (0..6)
        .map(|_| {
            let c = LETTERS[(bits % LETTERS.len() as u64) as usize] as char;
            bits /= LETTERS.len() as u64;
            c
        })
        .collect()
}

/// Codes are compared without case or spaces, as people type them.
pub(crate) fn same_code(a: &str, b: &str) -> bool {
    let tidy = |s: &str| {
        s.chars()
            .filter(|c| !c.is_whitespace())
            .flat_map(char::to_uppercase)
            .collect::<String>()
    };
    tidy(a) == tidy(b)
}

fn half_used(block: &sa_scene::world_layout::IdBlock) -> bool {
    block.remaining() < ID_BLOCK / 2
}

fn block(start: u64) -> Range<u64> {
    start..start + ID_BLOCK
}

#[cfg(test)]
mod tests;
