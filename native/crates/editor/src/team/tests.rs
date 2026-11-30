use super::*;
use crate::history::{Document, History, WorldInfo};
use crate::ops;
use sa_scene::world_layout::{AssetRef, Layout, NodeId, Transform};
use std::time::{Duration, Instant};

fn world() -> Document {
    Document {
        layout: Layout::default(),
        info: WorldInfo::new("Team test", "", [0.0, 0.0, 0.0]),
    }
}

/// Place a box at `x` in `doc` and return the command and the new id.
fn place(doc: &mut Document, x: f32) -> (Command, NodeId) {
    let (command, id) = ops::place(
        doc,
        AssetRef::Builtin("crate".into()),
        "Box",
        Transform::at([x, 0.0, 0.0]),
        None,
    )
    .unwrap();
    command.apply(doc).unwrap();
    (command, id)
}

/// Move object `id` to `x` in `doc`.
fn move_to(doc: &mut Document, id: NodeId, x: f32) -> Command {
    let before = doc.layout.node(id).unwrap().clone();
    let mut after = before.clone();
    after.transform.position[0] = x;
    let command = Command::Modify {
        label: "Move".into(),
        changes: vec![(before, after)],
    };
    command.apply(doc).unwrap();
    command
}

fn x_of(doc: &Document, id: NodeId) -> Option<f32> {
    doc.layout.node(id).map(|n| n.transform.position[0])
}

/// A host and guests wired together in memory: messages are delivered
/// when `deliver` is called, so tests choose the order things cross.
struct Session {
    host: Document,
    authority: Authority,
    guests: Vec<(Document, Replica)>,
    /// Waiting to reach the host: (from, message).
    to_host: Vec<(MemberId, Wire)>,
    /// Waiting to reach each guest.
    to_guest: Vec<Vec<Wire>>,
    events: Vec<Vec<Event>>,
}

impl Session {
    fn new(host: Document, guests: usize) -> Self {
        let mut host = host;
        let authority = Authority::new("Host", "ABC123", &mut host);
        let mut session = Self {
            host,
            authority,
            guests: Vec::new(),
            to_host: Vec::new(),
            to_guest: Vec::new(),
            events: Vec::new(),
        };
        for g in 0..guests {
            let id = g as MemberId + 1;
            let out = session.authority.admit(
                &session.host,
                id,
                PROTOCOL,
                &format!("Guest {id}"),
                "abc 123",
            );
            let Some(Outgoing::To(
                _,
                Wire::Welcome {
                    you,
                    snapshot,
                    ids,
                    members,
                },
            )) = out.into_iter().next()
            else {
                panic!("not admitted");
            };
            let mut doc = world();
            let replica = Replica::welcome(&mut doc, you, snapshot, ids, members);
            session.guests.push((doc, replica));
            session.to_guest.push(Vec::new());
            session.events.push(Vec::new());
        }
        session
    }
    fn route(&mut self, out: Vec<Outgoing>) {
        for outgoing in out {
            match outgoing {
                Outgoing::All(message) => {
                    for queue in &mut self.to_guest {
                        queue.push(message.clone());
                    }
                }
                Outgoing::To(id, message) => self.to_guest[id as usize - 1].push(message),
            }
        }
    }
    fn host_edit(&mut self, edit: impl FnOnce(&mut Document) -> Command) {
        let command = edit(&mut self.host);
        let out = self.authority.local(&mut self.host, command);
        self.route(out);
    }
    fn guest_edit(&mut self, g: usize, edit: impl FnOnce(&mut Document) -> Command) {
        let (doc, replica) = &mut self.guests[g];
        let command = edit(doc);
        for message in replica.local(doc, command) {
            self.to_host.push((g as MemberId + 1, message));
        }
    }
    /// Deliver everything on its way, until nothing moves.
    fn deliver(&mut self) {
        loop {
            let to_host = std::mem::take(&mut self.to_host);
            let mut moved = !to_host.is_empty();
            for (from, message) in to_host {
                let out = self.authority.receive(&mut self.host, from, message);
                self.route(out);
            }
            for g in 0..self.guests.len() {
                let messages = std::mem::take(&mut self.to_guest[g]);
                moved |= !messages.is_empty();
                for message in messages {
                    let (doc, replica) = &mut self.guests[g];
                    let (events, out) = replica.receive(doc, message);
                    self.events[g].extend(events);
                    for message in out {
                        self.to_host.push((g as MemberId + 1, message));
                    }
                }
            }
            if !moved {
                break;
            }
        }
    }
    fn assert_same(&self) {
        for (doc, replica) in &self.guests {
            assert_eq!(doc.layout.nodes, self.host.layout.nodes);
            assert_eq!(doc.info, self.host.info);
            assert_eq!(replica.unconfirmed(), 0);
            assert_eq!(replica.revision(), self.authority.revision());
        }
    }
}

#[test]
fn join_gets_the_world_and_edits_reach_everyone() {
    let mut start = world();
    let (_, crate_id) = place(&mut start, 1.0);
    let mut s = Session::new(start, 2);
    s.assert_same();
    assert_eq!(s.authority.members().len(), 3);

    s.host_edit(|doc| move_to(doc, crate_id, 5.0));
    s.guest_edit(0, |doc| place(doc, 2.0).0);
    s.guest_edit(1, |doc| place(doc, 3.0).0);
    s.deliver();
    s.assert_same();
    assert_eq!(s.host.layout.nodes.len(), 3);
    assert_eq!(x_of(&s.host, crate_id), Some(5.0));
}

#[test]
fn new_objects_never_share_an_id() {
    let mut s = Session::new(world(), 2);
    // Everyone places at once, before seeing anyone else's objects.
    s.host_edit(|doc| place(doc, 0.0).0);
    s.guest_edit(0, |doc| place(doc, 1.0).0);
    s.guest_edit(1, |doc| place(doc, 2.0).0);
    s.guest_edit(1, |doc| place(doc, 3.0).0);
    s.deliver();
    s.assert_same();
    assert_eq!(s.host.layout.nodes.len(), 4);
    s.host.layout.validate().unwrap();
    // Every id is below next_id, so the saved world opens alone later.
    let max = s.host.layout.nodes.iter().map(|n| n.id).max().unwrap();
    assert!(s.host.layout.next_id > max);
}

#[test]
fn own_edit_shows_at_once_and_survives_other_edits() {
    let mut start = world();
    let (_, a) = place(&mut start, 0.0);
    let (_, b) = place(&mut start, 0.0);
    let mut s = Session::new(start, 1);
    s.guest_edit(0, |doc| move_to(doc, a, 7.0));
    assert_eq!(
        x_of(&s.guests[0].0, a),
        Some(7.0),
        "no waiting for the host"
    );
    // The host's edit is ordered first; the guest's still lands on top.
    s.host_edit(|doc| move_to(doc, b, 3.0));
    s.deliver();
    s.assert_same();
    assert_eq!(x_of(&s.host, a), Some(7.0));
    assert_eq!(x_of(&s.host, b), Some(3.0));
}

#[test]
fn the_later_edit_of_one_object_wins_everywhere() {
    let mut start = world();
    let (_, a) = place(&mut start, 0.0);
    let mut s = Session::new(start, 2);
    s.guest_edit(0, |doc| move_to(doc, a, 1.0));
    s.guest_edit(1, |doc| move_to(doc, a, 2.0));
    s.deliver();
    s.assert_same();
    assert_eq!(x_of(&s.host, a), Some(2.0));
}

#[test]
fn an_edit_of_a_deleted_object_is_taken_back() {
    let mut start = world();
    let (_, a) = place(&mut start, 0.0);
    let mut s = Session::new(start, 1);
    s.host_edit(|doc| {
        let command = ops::delete(doc, &[a]).unwrap();
        command.apply(doc).unwrap();
        command
    });
    let moved = {
        let (doc, _) = &mut s.guests[0];
        move_to(doc, a, 9.0)
    };
    {
        let (doc, replica) = &mut s.guests[0];
        for message in replica.local(doc, moved.clone()) {
            s.to_host.push((1, message));
        }
    }
    s.deliver();
    s.assert_same();
    assert!(s.host.layout.node(a).is_none());
    assert!(s.events[0]
        .iter()
        .any(|e| matches!(e, Event::Dropped { command, .. } if **command == moved)));
}

#[test]
fn an_invalid_edit_is_refused_by_the_host() {
    let mut start = world();
    let (_, a) = place(&mut start, 0.0);
    let mut s = Session::new(start, 1);
    let bad = s.guests[0].0.layout.node(a).unwrap().clone();
    s.guest_edit(0, |doc| {
        let mut after = bad.clone();
        after.name = "x".repeat(300);
        let command = Command::Modify {
            label: "Rename".into(),
            changes: vec![(bad.clone(), after)],
        };
        command.apply(doc).unwrap();
        command
    });
    s.deliver();
    s.assert_same();
    assert_eq!(s.host.layout.node(a).unwrap().name, "Box");
    assert!(s.events[0]
        .iter()
        .any(|e| matches!(e, Event::Dropped { .. })));
}

#[test]
fn undo_is_sent_as_an_edit() {
    let mut start = world();
    let (_, a) = place(&mut start, 0.0);
    let mut s = Session::new(start, 1);
    let mut history = History::default();
    s.guest_edit(0, |doc| {
        let command = move_to(doc, a, 4.0);
        history.record(command.clone());
        command
    });
    s.deliver();
    s.guest_edit(0, |doc| {
        history.undo(doc).unwrap();
        history.last_undone().unwrap().inverse()
    });
    s.deliver();
    s.assert_same();
    assert_eq!(x_of(&s.host, a), Some(0.0));
}

#[test]
fn guests_get_more_ids_before_they_run_out() {
    let mut s = Session::new(world(), 1);
    let first = s.guests[0].0.layout.id_block.0.clone().unwrap();
    // Use up over half of the block.
    s.guests[0].0.layout.id_block.0.as_mut().unwrap().start += ID_BLOCK / 2 + 1;
    s.guest_edit(0, |doc| place(doc, 0.0).0);
    s.deliver();
    let second = s.guests[0].0.layout.id_block.0.clone().unwrap();
    assert!(second.start >= first.end, "a new block, after the old one");
    s.assert_same();
}

#[test]
fn wrong_code_or_version_is_refused() {
    let mut doc = world();
    let mut authority = Authority::new("Host", "ABC123", &mut doc);
    let out = authority.admit(&doc, 1, PROTOCOL, "Guest", "nope");
    assert!(matches!(&out[..], [Outgoing::To(1, Wire::Reject(_))]));
    let out = authority.admit(&doc, 2, PROTOCOL + 1, "Guest", "ABC123");
    assert!(matches!(&out[..], [Outgoing::To(2, Wire::Reject(_))]));
    assert_eq!(authority.members().len(), 1);
}

#[test]
fn join_codes_are_easy_to_read() {
    let code = join_code();
    assert_eq!(code.len(), 6);
    assert!(!code.contains(['0', 'O', '1', 'I']));
    assert!(same_code(&code.to_lowercase(), &code));
}

/// Wait until `poll` gives an event matching `want`.
fn wait_for(mut poll: impl FnMut() -> Vec<Event>, want: impl Fn(&Event) -> bool) -> Vec<Event> {
    let deadline = Instant::now() + Duration::from_secs(10);
    let mut seen = Vec::new();
    while Instant::now() < deadline {
        seen.extend(poll());
        if seen.iter().any(&want) {
            return seen;
        }
        std::thread::sleep(Duration::from_millis(5));
    }
    panic!("timed out; saw {seen:?}");
}

#[test]
fn host_and_guest_over_tcp() {
    let mut host_doc = world();
    let (_, a) = place(&mut host_doc, 0.0);
    let mut host = Host::start("127.0.0.1:0".parse().unwrap(), "Host", &mut host_doc).unwrap();
    let address = host.address();
    let code = host.code().to_owned();

    // A wrong code ends at once.
    let mut wrong = Guest::join(address, "Wrong", "ZZZZZZ");
    let mut scratch = world();
    let events = wait_for(
        || {
            host.poll(&mut host_doc);
            wrong.poll(&mut scratch)
        },
        |e| matches!(e, Event::Ended(_)),
    );
    assert!(!events.iter().any(|e| matches!(e, Event::Joined { .. })));

    let mut guest_doc = world();
    let mut guest = Guest::join(address, "Guest", &code);
    wait_for(
        || {
            host.poll(&mut host_doc);
            guest.poll(&mut guest_doc)
        },
        |e| matches!(e, Event::Joined { .. }),
    );
    assert_eq!(guest_doc.layout.nodes, host_doc.layout.nodes);

    // Guest edits reach the host, host edits reach the guest.
    let (command, b) = place(&mut guest_doc, 2.0);
    guest.local(&guest_doc, command);
    wait_for(
        || {
            guest.poll(&mut guest_doc);
            host.poll(&mut host_doc)
        },
        |e| matches!(e, Event::Changed { .. }),
    );
    assert!(host_doc.layout.node(b).is_some());
    let command = move_to(&mut host_doc, a, 6.0);
    host.local(&mut host_doc, command);
    wait_for(
        || {
            host.poll(&mut host_doc);
            guest.poll(&mut guest_doc)
        },
        |e| matches!(e, Event::Changed { by: HOST, .. }),
    );
    assert_eq!(x_of(&guest_doc, a), Some(6.0));
    assert_eq!(guest_doc.layout.nodes, host_doc.layout.nodes);

    // The host leaves: the guest is told.
    drop(host);
    let events = wait_for(
        || guest.poll(&mut guest_doc),
        |e| matches!(e, Event::Ended(_)),
    );
    assert!(events
        .iter()
        .any(|e| matches!(e, Event::Ended(reason) if reason.contains("ended"))));
}

#[test]
fn bad_world_settings_are_refused() {
    let mut s = Session::new(world(), 1);
    s.guest_edit(0, |doc| {
        let before = doc.info.clone();
        let mut after = before.clone();
        after.name = String::new();
        let command = Command::Info { before, after };
        command.apply(doc).unwrap();
        command
    });
    s.deliver();
    s.assert_same();
    assert_eq!(s.host.info.name, "Team test");
}
