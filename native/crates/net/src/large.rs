//! Script events that do not fit in one message.
//!
//! A payload over [`MAX_EVENT_PAYLOAD`](crate::MAX_EVENT_PAYLOAD) is cut into
//! parts, each an ordinary event called [`PART`]. The parts of one event are
//! sent right after each other on a connection that keeps order and loses
//! nothing, so the receiver only ever puts together one event per sender.
//! Games and servers from before this ignore the parts.
use crate::{valid_event_name, NetEvent, MAX_EVENT_PAYLOAD};
use serde_json::Value as Json;
use std::{
    collections::HashMap,
    time::{Duration, Instant},
};

pub const PART: &str = "__sare:part";
/// The largest payload of a script event, in bytes of JSON.
pub const MAX_LARGE_PAYLOAD: usize = 256 * 1024;
/// Room in a part for its numbers and the event's name.
const ENVELOPE: usize = 128;
const MAX_PARTS: usize = 2 * MAX_LARGE_PAYLOAD / (MAX_EVENT_PAYLOAD - ENVELOPE) + 1;
/// A sender that stops halfway is forgotten after this long.
const STALE: Duration = Duration::from_secs(30);

/// The payloads of the parts that carry `payload`: `[index, count, text]`,
/// and the event's name in the first.
pub fn split(name: &str, payload: &str) -> Vec<String> {
    let mut texts = Vec::new();
    let (mut start, mut size) = (0, 0);
    for (at, c) in payload.char_indices() {
        // What the character takes inside a JSON string.
        let width = match c {
            '"' | '\\' => 2,
            c if (c as u32) < 0x20 => 6,
            c => c.len_utf8(),
        };
        if size + width > MAX_EVENT_PAYLOAD - ENVELOPE {
            texts.push(&payload[start..at]);
            (start, size) = (at, 0);
        }
        size += width;
    }
    texts.push(&payload[start..]);
    let count = texts.len();
    texts
        .iter()
        .enumerate()
        .map(|(index, text)| {
            if index == 0 {
                serde_json::json!([index, count, text, name]).to_string()
            } else {
                serde_json::json!([index, count, text]).to_string()
            }
        })
        .collect()
}

struct Assembly {
    name: String,
    payload: String,
    next: usize,
    count: usize,
    at: Instant,
}
/// Puts parts together again, for each sender.
#[derive(Default)]
pub struct Assembler {
    open: HashMap<u32, Assembly>,
}
impl Assembler {
    /// Other events pass through. A part gives nothing until it completes
    /// its event; parts that do not fit together are dropped.
    pub fn accept(&mut self, event: NetEvent) -> Option<NetEvent> {
        if event.name != PART {
            return Some(event);
        }
        let source = event.source;
        let done = self.add(source, &event.payload);
        if done.is_none() {
            self.open.remove(&source);
        }
        if !done? {
            return None;
        }
        let whole = self.open.remove(&source)?;
        serde_json::from_str::<Vec<Json>>(&whole.payload).ok()?;
        Some(NetEvent {
            source,
            name: whole.name,
            payload: whole.payload,
        })
    }
    /// `Some(true)`: that was the last part. `None`: not a usable part.
    fn add(&mut self, source: u32, payload: &str) -> Option<bool> {
        let part: Vec<Json> = serde_json::from_str(payload).ok()?;
        let index = part.first()?.as_u64()? as usize;
        let count = part.get(1)?.as_u64()? as usize;
        let text = part.get(2)?.as_str()?;
        if index == 0 {
            let name = part.get(3)?.as_str()?;
            if !valid_event_name(name) || name == PART || !(1..=MAX_PARTS).contains(&count) {
                return None;
            }
            self.open.insert(
                source,
                Assembly {
                    name: name.into(),
                    payload: String::new(),
                    next: 0,
                    count,
                    at: Instant::now(),
                },
            );
        }
        let open = self.open.get_mut(&source)?;
        if open.next != index
            || open.count != count
            || open.payload.len() + text.len() > MAX_LARGE_PAYLOAD
        {
            return None;
        }
        open.payload.push_str(text);
        open.next += 1;
        open.at = Instant::now();
        Some(open.next == count)
    }
    pub fn forget_stale(&mut self) {
        self.open.retain(|_, a| a.at.elapsed() < STALE);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn part(source: u32, payload: &str) -> NetEvent {
        NetEvent {
            source,
            name: PART.into(),
            payload: payload.into(),
        }
    }

    #[test]
    fn parts_fit_in_messages_and_come_back_whole() {
        // Quotes, backslashes and letters of several bytes at every border.
        let text = "a\"\\æ🚗\n".repeat(9000);
        let payload = serde_json::json!([text, { "n": 1 }]).to_string();
        assert!(payload.len() < MAX_LARGE_PAYLOAD);
        let parts = split("inventory:open", &payload);
        assert!(parts.len() > 20 && parts.len() <= MAX_PARTS);
        let mut assembler = Assembler::default();
        for (i, text) in parts.iter().enumerate() {
            assert!(crate::valid_event(PART, text), "part {i}: {}", text.len());
            // Another sender's parts and small events in between.
            assembler.accept(part(9, &split("other", &payload)[0]));
            let small = NetEvent {
                source: 1,
                name: "small".into(),
                payload: "[]".into(),
            };
            assert!(assembler.accept(small).is_some());
            let whole = assembler.accept(part(1, text));
            assert_eq!(whole.is_some(), i + 1 == parts.len());
            if let Some(whole) = whole {
                assert_eq!((whole.source, whole.name.as_str()), (1, "inventory:open"));
                assert_eq!(whole.payload, payload);
            }
        }
        // The worst case still fits in the number of parts allowed.
        let worst = format!("[\"{}\"]", "\\\"".repeat(MAX_LARGE_PAYLOAD / 2 - 2));
        assert_eq!(worst.len(), MAX_LARGE_PAYLOAD);
        assert!(split("x", &worst).len() <= MAX_PARTS);
    }

    #[test]
    fn broken_and_oversized_parts_are_dropped() {
        let mut assembler = Assembler::default();
        let mut feed = |text: &str| assembler.accept(part(1, text)).is_some();
        for bad in [
            "[]",
            "[0,1,\"[]\"]",
            "[0,1,\"[]\",\"bad name\"]",
            "[0,1,\"[]\",\"__sare:part\"]",
            "[0,1,\"not json\",\"x\"]",
            "[0,99999,\"[]\",\"x\"]",
            "[1,2,\"no beginning\"]",
        ] {
            assert!(!feed(bad), "{bad}");
        }
        // A gap ends the event, also when the rest arrives.
        assert!(!feed("[0,3,\"[1\",\"x\"]") && !feed("[2,3,\"]\"]") && !feed("[1,3,\"]\"]"));
        assert!(feed("[0,1,\"[]\",\"x\"]"));
        // More bytes than an event may have.
        let big = "1".repeat(4000);
        assert!(!feed(&format!("[0,{MAX_PARTS},\"[\",\"x\"]")));
        for i in 1..MAX_PARTS {
            assert!(!feed(&format!("[{i},{MAX_PARTS},\"{big}\"]")));
        }
        assert!(assembler.open.is_empty());
    }
}
