//! A guest's side of Team Create, without sockets.
use super::{half_used, Event, Member, MemberId, Snapshot, Wire};
use crate::history::{Command, Document};
use sa_scene::world_layout::IdBlock;
use std::collections::VecDeque;
use std::ops::Range;

/// The guest's copy of the world: the host's confirmed edits with this
/// guest's own unconfirmed edits on top.
pub struct Replica {
    you: MemberId,
    members: Vec<Member>,
    /// Own edits sent but not confirmed yet, oldest first.
    pending: VecDeque<(u64, Command)>,
    next_local: u64,
    revision: u64,
    asked_for_ids: bool,
    resyncing: bool,
}

impl Replica {
    /// Joined: `doc` becomes the host's world.
    pub fn welcome(
        doc: &mut Document,
        you: MemberId,
        snapshot: Snapshot,
        ids: Range<u64>,
        members: Vec<Member>,
    ) -> Self {
        let revision = snapshot.revision;
        load(doc, snapshot, IdBlock(Some(ids)));
        Self {
            you,
            members,
            pending: VecDeque::new(),
            next_local: 1,
            revision,
            asked_for_ids: false,
            resyncing: false,
        }
    }
    pub fn you(&self) -> MemberId {
        self.you
    }
    pub fn members(&self) -> &[Member] {
        &self.members
    }
    /// Own edits the host has not confirmed yet.
    pub fn unconfirmed(&self) -> usize {
        self.pending.len()
    }
    /// Number of the newest confirmed edit.
    pub fn revision(&self) -> u64 {
        self.revision
    }

    /// This guest made an edit; it is already in `doc`. Returns what to send.
    pub fn local(&mut self, doc: &Document, command: Command) -> Vec<Wire> {
        let local = self.next_local;
        self.next_local += 1;
        self.pending.push_back((local, command.clone()));
        let mut out = vec![Wire::Propose { local, command }];
        if half_used(&doc.layout.id_block) && !self.asked_for_ids {
            self.asked_for_ids = true;
            out.push(Wire::MoreIds);
        }
        out
    }

    /// A message from the host. Returns what happened and what to send.
    pub fn receive(&mut self, doc: &mut Document, message: Wire) -> (Vec<Event>, Vec<Wire>) {
        let mut events = Vec::new();
        let mut out = Vec::new();
        match message {
            Wire::Applied {
                revision,
                author,
                local,
                command,
            } => {
                if self.resyncing {
                    // The snapshot on its way already holds this edit.
                } else if author == self.you
                    && self.pending.front().is_some_and(|(l, _)| *l == local)
                {
                    // Our own edit, confirmed: it is already on screen.
                    self.pending.pop_front();
                    self.revision = revision;
                } else {
                    let touched = command.touched();
                    let label = command.label();
                    if self.rebase(doc, &mut events, None, |doc| command.apply(doc)) {
                        self.revision = revision;
                        events.push(Event::Changed {
                            by: author,
                            label,
                            touched,
                        });
                    } else {
                        self.resyncing = true;
                        out.push(Wire::Resync);
                    }
                }
            }
            Wire::Refused { local, reason } => {
                // It may be gone already: dropped when someone else's edit
                // came first, or with a fresh copy of the world.
                if self.pending.iter().any(|(l, _)| *l == local)
                    && !self.rebase(doc, &mut events, Some((local, reason)), |_| Ok(()))
                {
                    self.resyncing = true;
                    out.push(Wire::Resync);
                }
            }
            Wire::Ids(ids) => {
                doc.layout.id_block = IdBlock(Some(ids));
                self.asked_for_ids = false;
            }
            Wire::Snapshot(snapshot) => {
                // Own unconfirmed edits are lost with the old copy.
                for (_, command) in self.pending.drain(..) {
                    events.push(Event::Dropped {
                        command: Box::new(command),
                        reason: "the world was reloaded from the host".into(),
                    });
                }
                self.revision = snapshot.revision;
                let ids = std::mem::take(&mut doc.layout.id_block);
                load(doc, snapshot, ids);
                self.resyncing = false;
                events.push(Event::Resynced);
            }
            Wire::Members(members) => {
                self.members = members.clone();
                events.push(Event::Members(members));
            }
            Wire::Reject(reason) => events.push(Event::Ended(reason)),
            _ => {}
        }
        (events, out)
    }

    /// Take own unconfirmed edits back, run `change`, then put them back on
    /// top, leaving out `refused`. Edits that no longer fit are dropped.
    /// False if the copy no longer matches the host's (it then needs a fresh
    /// one).
    fn rebase(
        &mut self,
        doc: &mut Document,
        events: &mut Vec<Event>,
        refused: Option<(u64, String)>,
        change: impl FnOnce(&mut Document) -> anyhow::Result<()>,
    ) -> bool {
        for (_, command) in self.pending.iter().rev() {
            if command.revert(doc).is_err() {
                return false;
            }
        }
        if change(doc).is_err() {
            return false;
        }
        let mut kept = VecDeque::with_capacity(self.pending.len());
        for (local, command) in self.pending.drain(..) {
            if let Some((_, reason)) = refused.as_ref().filter(|(r, _)| *r == local) {
                events.push(Event::Dropped {
                    command: Box::new(command),
                    reason: reason.clone(),
                });
                continue;
            }
            match command.apply(doc) {
                Ok(()) => kept.push_back((local, command)),
                Err(error) => events.push(Event::Dropped {
                    command: Box::new(command),
                    reason: format!("someone else changed it first ({error:#})"),
                }),
            }
        }
        self.pending = kept;
        true
    }
}

fn load(doc: &mut Document, snapshot: Snapshot, ids: IdBlock) {
    doc.layout = snapshot.layout;
    doc.layout.id_block = ids;
    doc.info = snapshot.info;
}
