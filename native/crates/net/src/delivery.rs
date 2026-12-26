//! Script events that survive full buffers and lost connections.
//!
//! Every event gets a number and is kept until the other side confirms it.
//! It is handed to the connection when there is room, never dropped. After a
//! reconnect both sides name the last number they got, and the rest is sent
//! again. Older games do not confirm: for them an event is done once the
//! connection took it.
use crate::resources;
use std::collections::VecDeque;

/// Unconfirmed events kept for one player. Someone this far behind is not
/// receiving at all.
const MAX_WAITING_BYTES: usize = 8 * 1024 * 1024;
const MAX_WAITING: usize = 32 * 1024;

pub struct Numbered {
    pub number: u64,
    pub name: String,
    pub payload: String,
}
#[derive(Default)]
pub struct Outbox {
    waiting: VecDeque<Numbered>,
    /// How many of `waiting` the connection already took.
    taken: usize,
    bytes: usize,
    last: u64,
}
impl Outbox {
    /// Queue an event. False: the other side is too far behind to keep.
    pub fn push(&mut self, name: &str, payload: &str) -> bool {
        if self.waiting.len() >= MAX_WAITING || self.bytes >= MAX_WAITING_BYTES {
            return false;
        }
        self.last += 1;
        self.bytes += name.len() + payload.len();
        self.waiting.push_back(Numbered {
            number: self.last,
            name: name.into(),
            payload: payload.into(),
        });
        true
    }
    /// The next event the connection has not taken yet.
    pub fn next(&self) -> Option<&Numbered> {
        self.waiting.get(self.taken)
    }
    /// The connection took [`Outbox::next`]; it stays until confirmed when
    /// `keep` is set.
    pub fn took(&mut self, keep: bool) {
        self.taken += 1;
        if !keep {
            self.confirm(self.waiting[self.taken - 1].number);
        }
    }
    /// The other side has everything up to `number`.
    pub fn confirm(&mut self, number: u64) {
        while self.waiting.front().is_some_and(|e| e.number <= number) {
            let event = self.waiting.pop_front().expect("checked");
            self.bytes -= event.name.len() + event.payload.len();
            self.taken = self.taken.saturating_sub(1);
        }
    }
    /// A new connection: send again what came after `number`.
    pub fn resume(&mut self, number: u64) {
        self.confirm(number);
        self.taken = 0;
    }
}
/// The receiving side: takes each event once, and says when to confirm.
#[derive(Default)]
pub struct Inbox {
    pub last: u64,
    pub told: u64,
}
impl Inbox {
    /// True for the next new event; false for one seen before. `None`: one
    /// is missing, which a stream cannot do.
    pub fn receive(&mut self, number: u64) -> Option<bool> {
        if number <= self.last {
            return Some(false);
        }
        if number != self.last + 1 {
            return None;
        }
        self.last = number;
        Some(true)
    }
}

/// Proof that a reconnecting game holds the secret the server gave it over
/// the old encrypted connection. It covers the new connection's key, so
/// somebody who sees it cannot use it.
pub fn resume_proof(secret: &str, id: u32, client_kx: &str) -> String {
    let client_kx = client_kx.to_ascii_lowercase();
    resources::hash(format!("SARE resume 1\n{secret}\n{id}\n{client_kx}").as_bytes())
}
/// The server's answer, proving the same to the game.
pub fn resumed_proof(secret: &str, client_kx: &str, server_kx: &str) -> String {
    let (client_kx, server_kx) = (
        client_kx.to_ascii_lowercase(),
        server_kx.to_ascii_lowercase(),
    );
    resources::hash(format!("SARE resumed 1\n{secret}\n{client_kx}\n{server_kx}").as_bytes())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn events_wait_for_confirmation_and_resume_where_the_other_side_stopped() {
        let (mut out, mut inbox) = (Outbox::default(), Inbox::default());
        for i in 1..=5 {
            assert!(out.push("e", &format!("[{i}]")));
        }
        let mut got = Vec::new();
        for _ in 0..3 {
            let event = out.next().unwrap();
            assert_eq!(inbox.receive(event.number), Some(true));
            got.push(event.payload.clone());
            out.took(true);
        }
        out.confirm(1);
        assert_eq!(out.next().unwrap().number, 4);
        // The connection breaks: 2 and 3 arrived, but unconfirmed.
        out.resume(1);
        while let Some(event) = out.next() {
            if inbox.receive(event.number).unwrap() {
                got.push(event.payload.clone());
            }
            out.took(true);
        }
        assert_eq!(got, ["[1]", "[2]", "[3]", "[4]", "[5]"]);
        out.confirm(5);
        assert_eq!((out.bytes, out.taken, out.waiting.len()), (0, 0, 0));
        assert_eq!(inbox.receive(9), None);
        // Without confirmations an event is done once taken.
        out.push("e", "[]");
        out.took(false);
        assert!(out.next().is_none() && out.waiting.is_empty());
    }
    #[test]
    fn a_player_who_never_receives_is_given_up_on() {
        let mut out = Outbox::default();
        let big = "x".repeat(4096);
        let mut kept = 0;
        while out.push("e", &big) {
            kept += 1;
        }
        assert!((1000..=MAX_WAITING_BYTES / 4096 + 1).contains(&kept));
    }
    #[test]
    fn resume_proofs_are_bound_to_the_connection() {
        let proof = resume_proof("s", 3, "AB");
        assert_eq!(proof, resume_proof("s", 3, "ab"));
        assert_ne!(proof, resume_proof("s", 3, "cd"));
        assert_ne!(proof, resume_proof("t", 3, "ab"));
        assert_ne!(resumed_proof("s", "a", "b"), resumed_proof("s", "a", "c"));
    }
}
