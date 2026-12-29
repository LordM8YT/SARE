//! Voice chat: which frames of speech reach whom. The sound itself is Opus
//! made by the games; the host passes it on without listening.
//!
//! By itself a voice reaches the players around the speaker, in the same
//! routing bucket. Scripts may choose instead, the way FiveM's Mumble natives
//! do: the players in some channels, and some players wherever they are.
use super::*;
use replication::bytes::{varint, Reader};
use std::collections::BTreeSet;

/// Bytes of one frame of speech, 20 ms.
pub const MAX_FRAME_BYTES: usize = 400;
/// The furthest a voice carries, metres.
pub const MAX_RANGE: f32 = 127.0;
/// How far a voice carries when neither server nor scripts say.
pub const DEFAULT_RANGE: f32 = 15.0;
/// Players and channels one player may speak to.
pub const MAX_TARGETS: usize = 256;
/// Frames a game may send per second, and at once: 50 is speech.
const RATE: f32 = 60.0;
const BURST: f32 = 25.0;
/// Frames waiting for a game that does not fetch them: a second or two of
/// several voices.
const MAX_WAITING: usize = 512;
/// Speech is not worth sending late: skip a TCP connection with more queued.
const LATE: usize = 2 * 1024;

/// Who a player speaks to, when scripts choose.
#[derive(Clone, Debug, Default, PartialEq, Eq, Serialize, Deserialize)]
pub struct Targets {
    /// Off: everybody near, whatever the lists say.
    pub chosen: bool,
    /// The channel this player is in. 0 = none.
    pub channel: u32,
    pub channels: BTreeSet<u32>,
    pub players: BTreeSet<u32>,
}
impl Targets {
    pub(super) fn valid(&self) -> bool {
        self.channels.len() <= MAX_TARGETS && self.players.len() <= MAX_TARGETS
    }
}
/// 20 ms of somebody's voice.
#[derive(Clone, Debug, PartialEq)]
pub struct Frame {
    /// The player who speaks.
    pub from: u32,
    /// Counts up by one per frame, and starts over after 65535.
    pub number: u16,
    /// How far the voice carries, metres.
    pub range: f32,
    pub opus: Vec<u8>,
}

/// Half metres, so whispering fits.
pub(super) fn pack_range(range: f32) -> u8 {
    (range.clamp(0.0, MAX_RANGE) * 2.0).round() as u8
}
fn unpack_range(range: u8) -> f32 {
    f32::from(range) / 2.0
}
/// From a game to the host: number, range, sound.
pub(super) fn write(number: u16, range: f32, opus: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(opus.len() + 4);
    out.push(packets::VOICE);
    out.extend(number.to_le_bytes());
    out.push(pack_range(range));
    out.extend(opus);
    out
}
/// From the host to a game: the speaker, and then the same. `body` is what
/// the speaker sent, without its first byte.
fn write_from(from: u32, body: &[u8]) -> Vec<u8> {
    let mut out = Vec::with_capacity(body.len() + 6);
    out.push(packets::VOICE_FROM);
    varint(&mut out, from.into());
    out.extend(body);
    out
}
/// Both without their first byte. `None` when malformed.
fn read(from: u32, body: &[u8]) -> Option<Frame> {
    let (head, opus) = body.split_at_checked(3)?;
    let fits = !opus.is_empty() && opus.len() <= MAX_FRAME_BYTES;
    fits.then(|| Frame {
        from,
        number: u16::from_le_bytes([head[0], head[1]]),
        range: unpack_range(head[2]),
        opus: opus.to_vec(),
    })
}
pub(super) fn read_from(body: &[u8]) -> Option<Frame> {
    let mut reader = Reader(body);
    let from = reader.int()?;
    read(from, reader.0)
}

/// The sound of a session, to use from any thread.
#[derive(Clone)]
pub struct VoiceLink(pub(super) Arc<Mailbox>);
impl VoiceLink {
    /// Say 20 ms, heard `range` metres around.
    pub fn say(&self, range: f32, opus: Vec<u8>) {
        if opus.len() <= MAX_FRAME_BYTES {
            keep(&self.0.voice.said, (range, opus));
        }
    }
    /// What the others said since the last time.
    pub fn heard(&self) -> Vec<Frame> {
        self.0.voice.heard.lock().unwrap().drain(..).collect()
    }
}
/// The newest frames matter most.
fn keep<T>(queue: &Mutex<VecDeque<T>>, frame: T) {
    let mut queue = queue.lock().unwrap();
    if queue.len() >= MAX_WAITING {
        queue.pop_front();
    }
    queue.push_back(frame);
}
/// A session's voice on its way between threads.
#[derive(Default)]
pub(super) struct Post {
    /// This player's own frames, and the others'.
    said: Mutex<VecDeque<(f32, Vec<u8>)>>,
    heard: Mutex<VecDeque<Frame>>,
    /// Games: who this player speaks to.
    pub targets: Mutex<Targets>,
    /// Games: the channel each player is in.
    pub channels: Mutex<HashMap<u32, u32>>,
    /// Hosts: how far voices carry, in half metres; 0 = no voice chat.
    pub range: std::sync::atomic::AtomicU8,
    /// Hosts: players nobody hears.
    pub muted: Mutex<HashSet<u32>>,
}
impl Post {
    pub fn said(&self) -> Vec<(f32, Vec<u8>)> {
        self.said.lock().unwrap().drain(..).collect()
    }
    pub fn hear(&self, frame: Frame) {
        keep(&self.heard, frame);
    }
}

/// A host's knowledge of one player's voice.
#[derive(Default)]
pub(super) struct Speaker {
    /// The game understands voice.
    pub able: bool,
    pub targets: Targets,
    /// The game knows the channels as they were at this revision.
    pub told: u64,
    allowance: Option<(Instant, f32)>,
}
impl Speaker {
    /// Take one frame from the allowance.
    pub fn may_speak(&mut self, now: Instant) -> bool {
        let (at, left) = self.allowance.unwrap_or((now, BURST));
        let left = (left + now.duration_since(at).as_secs_f32() * RATE).min(BURST);
        let may = left >= 1.0;
        self.allowance = Some((now, if may { left - 1.0 } else { left }));
        may
    }
}
/// Somebody who may hear or be heard.
#[derive(Clone, Copy)]
pub(super) struct Place<'a> {
    pub id: u32,
    pub at: [f32; 3],
    pub bucket: u32,
    pub targets: &'a Targets,
}
/// Whether a voice that carries `range` metres reaches a player.
pub(super) fn reaches(from: Place, range: f32, to: Place) -> bool {
    if from.id == to.id {
        return false;
    }
    if from.targets.chosen {
        return from.targets.players.contains(&to.id)
            || (to.targets.channel != 0 && from.targets.channels.contains(&to.targets.channel));
    }
    let gap: f32 = from
        .at
        .iter()
        .zip(to.at)
        .map(|(a, b)| (a - b).powi(2))
        .sum();
    from.bucket == to.bucket && gap <= range * range
}
/// A frame ready for the others, or `None` when it breaks the rules.
/// `most`: how far voices may carry by themselves, in half metres.
pub(super) fn relay(from: u32, body: &[u8], targets: &Targets, most: u8) -> Option<(f32, Vec<u8>)> {
    let mut body = body.to_vec();
    let range = body.get_mut(2)?;
    if !targets.chosen {
        *range = (*range).min(most);
    }
    let range = unpack_range(*range);
    read(from, &body)?;
    Some((range, write_from(from, &body)))
}
pub(super) fn too_late(wire: &Wire) -> bool {
    wire.backlog() > LATE
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frames_travel_through_the_host_unchanged() {
        let sent = write(65535, 7.5, b"opus");
        assert_eq!(sent[0], packets::VOICE);
        let near = Targets::default();
        let (range, passed) = relay(70_000, &sent[1..], &near, 255).unwrap();
        assert_eq!((range, passed[0]), (7.5, packets::VOICE_FROM));
        let frame = read_from(&passed[1..]).unwrap();
        let expected = Frame {
            from: 70_000,
            number: 65535,
            range: 7.5,
            opus: b"opus".to_vec(),
        };
        assert_eq!(frame, expected);
        // A game cannot shout across the map by itself.
        let loud = write(1, 100.0, b"opus");
        assert_eq!(relay(1, &loud[1..], &near, 30).unwrap().0, 15.0);
        for bad in [
            &sent[1..3],
            &sent[1..4],
            &write(1, 1.0, &[0; MAX_FRAME_BYTES + 1])[1..],
        ] {
            assert!(relay(1, bad, &near, 255).is_none());
        }
    }
    #[test]
    fn voices_reach_the_near_or_the_chosen() {
        let (none, mut chosen) = (Targets::default(), Targets::default());
        let here = |id, x, bucket, targets| Place {
            id,
            at: [x, 0.0, 0.0],
            bucket,
            targets,
        };
        let me = here(1, 0.0, 0, &none);
        assert!(reaches(me, 10.0, here(2, 9.0, 0, &none)));
        assert!(!reaches(me, 10.0, here(2, 11.0, 0, &none)));
        assert!(!reaches(me, 10.0, here(2, 9.0, 1, &none)));
        assert!(!reaches(me, 10.0, me));
        chosen.chosen = true;
        chosen.players.insert(5);
        chosen.channels.extend([0, 7]);
        let me = here(1, 0.0, 0, &chosen);
        let seven = Targets {
            channel: 7,
            ..Targets::default()
        };
        assert!(reaches(me, 1.0, here(5, 900.0, 3, &none)));
        assert!(reaches(me, 1.0, here(6, 900.0, 0, &seven)));
        assert!(
            !reaches(me, 10.0, here(2, 1.0, 0, &none)),
            "channel 0 is none"
        );
    }
    #[test]
    fn speech_has_a_limit() {
        let mut speaker = Speaker::default();
        let start = Instant::now();
        let sent = |speaker: &mut Speaker, count: u32, gap: f32| {
            let at = |i: u32| start + Duration::from_secs_f32(i as f32 * gap);
            (0..count).filter(|i| speaker.may_speak(at(*i))).count()
        };
        assert_eq!(sent(&mut speaker, 500, 0.02), 500, "speech");
        assert!(sent(&mut Speaker::default(), 1000, 0.001) < 100, "flood");
    }
}
