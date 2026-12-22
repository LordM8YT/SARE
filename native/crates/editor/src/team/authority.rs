//! The host's side of Team Create, without sockets.
use super::{
    block, half_used, same_code, Member, MemberId, Snapshot, Wire, HOST, MAX_MEMBERS, PROTOCOL,
};
use crate::history::{Command, Document, WorldInfo};
use sa_scene::world_layout::IdBlock;
use std::ops::Range;

/// Where a message from the host goes.
#[derive(Clone, Debug, PartialEq)]
pub enum Outgoing {
    /// Every guest.
    All(Wire),
    /// One guest.
    To(MemberId, Wire),
}

/// Keeps the order of edits, the members and the id blocks. The host's own
/// document is the session's world: proposals are applied to it here.
pub struct Authority {
    code: String,
    revision: u64,
    /// Ids below this are granted (or were used before the session).
    granted_until: u64,
    members: Vec<Member>,
}

impl Authority {
    /// Start a session on `doc`, hosted by `name`. Grants the host its
    /// first id block.
    pub fn new(name: &str, code: &str, doc: &mut Document) -> Self {
        let mut authority = Self {
            code: code.to_owned(),
            revision: 0,
            granted_until: 0,
            members: vec![Member {
                id: HOST,
                name: tidy_name(name),
            }],
        };
        let ids = authority.grant(doc);
        doc.layout.id_block = IdBlock(Some(ids));
        authority
    }
    pub fn code(&self) -> &str {
        &self.code
    }
    pub fn members(&self) -> &[Member] {
        &self.members
    }
    pub fn revision(&self) -> u64 {
        self.revision
    }
    pub fn snapshot(&self, doc: &Document) -> Snapshot {
        let mut layout = doc.layout.clone();
        layout.id_block = IdBlock::default();
        Snapshot {
            revision: self.revision,
            layout,
            info: doc.info.clone(),
        }
    }
    fn grant(&mut self, doc: &Document) -> Range<u64> {
        let start = self.granted_until.max(doc.layout.next_id).max(1);
        let ids = block(start);
        self.granted_until = ids.end;
        ids
    }

    /// Someone wants to join as `id` (a number the transport picked, never
    /// [`HOST`]). Returns what to send.
    pub fn admit(
        &mut self,
        doc: &Document,
        id: MemberId,
        protocol: u32,
        name: &str,
        code: &str,
    ) -> Vec<Outgoing> {
        let refusal = if protocol != PROTOCOL {
            Some("This Studio is a different version than the host's. Update SARE on both PCs.")
        } else if !same_code(code, &self.code) {
            Some("Wrong join code.")
        } else if self.members.len() >= MAX_MEMBERS {
            Some("This Team Create session is full.")
        } else if id == HOST || self.members.iter().any(|m| m.id == id) {
            Some("Could not join, try again.")
        } else {
            None
        };
        if let Some(reason) = refusal {
            return vec![Outgoing::To(id, Wire::Reject(reason.into()))];
        }
        self.members.push(Member {
            id,
            name: tidy_name(name),
        });
        let ids = self.grant(doc);
        vec![
            Outgoing::To(
                id,
                Wire::Welcome {
                    you: id,
                    snapshot: self.snapshot(doc),
                    ids,
                    members: self.members.clone(),
                },
            ),
            Outgoing::All(Wire::Members(self.members.clone())),
        ]
    }

    /// A member left or lost its connection.
    pub fn leave(&mut self, id: MemberId) -> Vec<Outgoing> {
        let before = self.members.len();
        self.members.retain(|m| m.id != id || id == HOST);
        if self.members.len() == before {
            return Vec::new();
        }
        vec![Outgoing::All(Wire::Members(self.members.clone()))]
    }

    /// The host made an edit; it is already in `doc`.
    pub fn local(&mut self, doc: &mut Document, command: Command) -> Vec<Outgoing> {
        if half_used(&doc.layout.id_block) {
            doc.layout.id_block = IdBlock(Some(self.grant(doc)));
        }
        self.revision += 1;
        vec![Outgoing::All(Wire::Applied {
            revision: self.revision,
            author: HOST,
            local: 0,
            command,
        })]
    }

    /// A message from guest `from`.
    pub fn receive(&mut self, doc: &mut Document, from: MemberId, message: Wire) -> Vec<Outgoing> {
        if !self.members.iter().any(|m| m.id == from) || from == HOST {
            return Vec::new();
        }
        match message {
            Wire::Propose { local, command } => match propose(doc, &command) {
                Ok(()) => {
                    self.revision += 1;
                    vec![Outgoing::All(Wire::Applied {
                        revision: self.revision,
                        author: from,
                        local,
                        command,
                    })]
                }
                Err(reason) => vec![Outgoing::To(from, Wire::Refused { local, reason })],
            },
            Wire::MoreIds => vec![Outgoing::To(from, Wire::Ids(self.grant(doc)))],
            Wire::Resync => vec![Outgoing::To(from, Wire::Snapshot(self.snapshot(doc)))],
            // Hello twice, or host-only messages: ignored.
            _ => Vec::new(),
        }
    }
}

/// Apply a guest's edit, keeping the world valid. On failure the document
/// is as it was.
fn propose(doc: &mut Document, command: &Command) -> Result<(), String> {
    command.apply(doc).map_err(|e| format!("{e:#}"))?;
    let valid = doc
        .layout
        .validate()
        .map_err(|e| format!("{e:#}"))
        .and_then(|()| check_info(&doc.info));
    if let Err(error) = valid {
        command.revert(doc).ok();
        return Err(error);
    }
    Ok(())
}

/// World settings a guest may set. Saving checks the rest (`content.json`
/// rules); this keeps the host's copy within sane bounds.
fn check_info(info: &WorldInfo) -> Result<(), String> {
    let short = [&info.name, &info.author, &info.version, &info.license]
        .iter()
        .all(|text| text.len() <= 256);
    if !short || info.description.len() > 16 * 1024 || info.name.trim().is_empty() {
        return Err(
            "the world's name, description or sharing details are too long or empty".into(),
        );
    }
    if !info.spawn.iter().all(|v| v.is_finite()) {
        return Err("the spawn point is outside the world".into());
    }
    Ok(())
}

fn tidy_name(name: &str) -> String {
    let name: String = name.chars().filter(|c| !c.is_control()).take(32).collect();
    match name.trim() {
        "" => "Builder".into(),
        name => name.into(),
    }
}
