//! Voice chat's sound: the microphone, the codec, and the other players'
//! voices. A thread of its own does the work, so a slow frame of the game
//! does not break up anybody's speech. How the frames travel is [`Line`]'s
//! business.
use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use kira::{info::Info, sound::Sound, Frame};
use nnnoiseless::DenoiseState;
use opus_pure::{Application, OpusDecoder, OpusEncoder};
use std::{
    collections::{HashMap, VecDeque},
    panic::{catch_unwind, AssertUnwindSafe},
    sync::{Arc, Mutex, MutexGuard},
    thread,
    time::{Duration, Instant},
};

const RATE: i32 = 48_000;
/// 20 ms.
const FRAME: usize = 960;
/// What the noise remover takes at a time: 10 ms.
const HALF: usize = DenoiseState::FRAME_SIZE;
/// Good speech; 60 bytes a frame.
const BITRATE: i32 = 24_000;
/// Speech waits this long before it plays, so late frames are in time.
const PATIENCE: usize = FRAME * 3;
/// More than this waiting is a delay to catch up on.
const TOO_MUCH: usize = FRAME * 12;
/// Frames missing in a row that are worth making up for.
const MAX_GAP: u16 = 5;
/// A voice is over when nothing came for this long.
const QUIET: Duration = Duration::from_millis(250);
/// The microphone closes when unused for this long.
const MIC_IDLE: Duration = Duration::from_secs(60);
/// A microphone that failed is tried again after this long.
const MIC_RETRY: Duration = Duration::from_secs(3);
/// An open microphone stays on this long after the last word.
const HANG: Duration = Duration::from_millis(400);
/// Letting go of the key a little early costs no half word.
const RELEASE: Duration = Duration::from_millis(120);
const MAX_SPEAKERS: usize = 64;
/// This player's own voice, when they listen to themselves.
const MYSELF: u32 = u32::MAX;

/// Where speech goes and comes from.
pub trait Line: Send {
    fn say(&mut self, range: f32, opus: Vec<u8>);
    fn heard(&mut self) -> Vec<Heard>;
}
/// 20 ms of another player's voice.
pub struct Heard {
    pub from: u32,
    /// Counts up by one per frame, wrapping.
    pub number: u16,
    /// How far it carries, metres.
    pub range: f32,
    pub opus: Vec<u8>,
}
#[derive(Clone, Debug, PartialEq)]
pub struct Controls {
    /// The key to talk is held.
    pub pressed: bool,
    /// Talk without a key, whenever speech is heard.
    pub open: bool,
    /// Play this player's own voice back instead of sending it.
    pub echo: bool,
    /// Metres.
    pub range: f32,
    /// Name of the microphone; empty = the system's choice.
    pub microphone: String,
    /// 1 = as the microphone delivers it.
    pub gain: f32,
}
impl Default for Controls {
    fn default() -> Self {
        Self {
            pressed: false,
            open: false,
            echo: false,
            range: 0.0,
            microphone: String::new(),
            gain: 1.0,
        }
    }
}
/// How loud a voice is in each ear, and whether it comes over a radio.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Ears {
    pub left: f32,
    pub right: f32,
    pub radio: bool,
}
impl Ears {
    /// A voice in the world: weaker with the distance, gone at `range`.
    /// `right` points to the listener's right.
    pub fn at(listener: [f32; 3], right: [f32; 3], voice: [f32; 3], range: f32) -> Self {
        let [to, right] = [
            glam::Vec3::from(voice) - glam::Vec3::from(listener),
            glam::Vec3::from(right),
        ];
        let distance = to.length();
        let near = (1.0 - distance / range.max(0.1)).clamp(0.0, 1.0);
        // Right beside each other there is no left or right.
        let side = to.normalize_or_zero().dot(right) * (distance / 1.5).min(1.0) * 0.7;
        Self {
            left: near * (1.0 - side).min(1.0),
            right: near * (1.0 + side).min(1.0),
            radio: false,
        }
    }
    /// The same in both ears, wherever the speaker is.
    pub fn flat(volume: f32, radio: bool) -> Self {
        Self {
            left: volume,
            right: volume,
            radio,
        }
    }
}
/// What this player's microphone is doing.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Mouth {
    /// Speech is being sent.
    pub talking: bool,
    /// Loudness, 0-1.
    pub level: f32,
    /// Why there is no microphone.
    pub problem: Option<String>,
}

/// One player's voice between the thread that unpacks it and the one that
/// plays it.
#[derive(Default)]
struct Speaker {
    samples: VecDeque<f32>,
    playing: bool,
    /// Samples played as silence since the first one arrived.
    waited: usize,
    patience: usize,
    /// How far into the first sample playback is, 0-1.
    part: f64,
    ears: Ears,
    now: [f32; 2],
    band: [f32; 4],
    range: f32,
    last: Option<Instant>,
}
impl Speaker {
    fn push(&mut self, samples: &[f32]) {
        self.samples.extend(samples);
        if self.samples.len() > TOO_MUCH {
            let late = self.samples.len() - PATIENCE;
            self.samples.drain(..late);
        }
    }
    /// The next sample, `step` samples of 48 kHz after the one before.
    fn next(&mut self, step: f64) -> f32 {
        if !self.playing {
            if self.samples.is_empty() {
                self.waited = 0;
                return 0.0;
            }
            self.waited += 1;
            if self.waited as f64 * step < self.patience.max(PATIENCE) as f64 {
                return 0.0;
            }
            (self.playing, self.part) = (true, 0.0);
        }
        let first = self.samples.front().copied().unwrap_or(0.0);
        let second = self.samples.get(1).copied().unwrap_or(first);
        let value = first + (second - first) * self.part as f32;
        self.part += step;
        while self.part >= 1.0 {
            self.part -= 1.0;
            self.samples.pop_front();
        }
        if self.samples.is_empty() {
            // Ran dry: wait a little longer the next time, as long as this
            // player keeps talking.
            self.playing = false;
            self.waited = 0;
            self.patience = (self.patience.max(PATIENCE) + FRAME).min(PATIENCE * 3);
        }
        value
    }
    /// A small loudspeaker: no bass, no treble, a little overdriven.
    fn over_radio(&mut self, value: f32) -> f32 {
        let [low, low2, high, high2] = &mut self.band;
        // One-pole filters at about 400 and 3000 Hz.
        *high += (value - *high) * 0.33;
        *high2 += (*high - *high2) * 0.33;
        *low += (*high2 - *low) * 0.05;
        *low2 += (*high2 - *low - *low2) * 0.05;
        ((*high2 - *low - *low2) * 2.5).tanh() * 0.7
    }
}
#[derive(Default)]
struct Shared {
    speakers: Mutex<HashMap<u32, Speaker>>,
    controls: Mutex<Controls>,
    mouth: Mutex<Mouth>,
    volume: Mutex<f32>,
}
impl Shared {
    fn speakers(&self) -> MutexGuard<'_, HashMap<u32, Speaker>> {
        self.speakers.lock().unwrap()
    }
}

/// Voice chat while it exists. Drop it to close the microphone and be quiet.
pub struct Voice {
    shared: Arc<Shared>,
}
impl Voice {
    /// `line`: `None` to only listen to oneself.
    pub fn start(line: Option<Box<dyn Line>>) -> std::io::Result<Self> {
        let shared = Arc::new(Shared::default());
        *shared.volume.lock().unwrap() = 1.0;
        let weak = Arc::downgrade(&shared);
        thread::Builder::new()
            .name("voice-chat".into())
            .spawn(move || {
                let mut worker = Worker::new(line);
                while let Some(shared) = weak.upgrade() {
                    worker.round(&shared);
                    drop(shared);
                    thread::sleep(Duration::from_millis(5));
                }
            })?;
        Ok(Self { shared })
    }
    pub(crate) fn sound(&self) -> VoiceSound {
        VoiceSound(Arc::downgrade(&self.shared))
    }
    pub fn control(&self, controls: Controls) {
        *self.shared.controls.lock().unwrap() = controls;
    }
    /// 1 = as they speak.
    pub fn set_volume(&self, volume: f32) {
        *self.shared.volume.lock().unwrap() = volume.clamp(0.0, 4.0);
    }
    pub fn mouth(&self) -> Mouth {
        self.shared.mouth.lock().unwrap().clone()
    }
    /// Who is talking now, and how far each voice carries. Voices are silent
    /// until [`Voice::place`] says how loud they are.
    pub fn talking(&self) -> Vec<(u32, f32)> {
        let speakers = self.shared.speakers();
        let mut talking: Vec<(u32, f32)> = speakers
            .iter()
            .filter(|(id, s)| **id != MYSELF && s.last.is_some_and(|at| at.elapsed() < QUIET))
            .map(|(id, s)| (*id, s.range))
            .collect();
        talking.sort_by_key(|(id, _)| *id);
        talking
    }
    pub fn place(&self, id: u32, ears: Ears) {
        if let Some(speaker) = self.shared.speakers().get_mut(&id) {
            speaker.ears = ears;
        }
    }
}
/// Names of the microphones on this computer.
pub fn microphones() -> Vec<String> {
    let Ok(devices) = cpal::default_host().input_devices() else {
        return Vec::new();
    };
    let mut names: Vec<String> = devices.filter_map(|d| name_of(&d)).collect();
    names.sort();
    names.dedup();
    names
}
fn name_of(device: &cpal::Device) -> Option<String> {
    device.description().ok().map(|d| d.name().to_string())
}

/// Every voice, mixed.
pub(crate) struct VoiceSound(std::sync::Weak<Shared>);
impl kira::sound::SoundData for VoiceSound {
    type Error = std::convert::Infallible;
    type Handle = ();
    fn into_sound(self) -> Result<(Box<dyn Sound>, ()), Self::Error> {
        Ok((Box::new(self), ()))
    }
}
impl Sound for VoiceSound {
    fn process(&mut self, out: &mut [Frame], dt: f64, _info: &Info) {
        out.fill(Frame::ZERO);
        let Some(shared) = self.0.upgrade() else {
            return;
        };
        let volume = *shared.volume.lock().unwrap();
        let step = dt * f64::from(RATE);
        for speaker in shared.speakers().values_mut() {
            if speaker.samples.is_empty() {
                speaker.now = [speaker.ears.left, speaker.ears.right];
                continue;
            }
            for frame in out.iter_mut() {
                let mut value = speaker.next(step);
                if speaker.ears.radio {
                    value = speaker.over_radio(value);
                }
                let [left, right] = &mut speaker.now;
                // Moving past somebody is no staircase.
                *left += (speaker.ears.left - *left) * 0.002;
                *right += (speaker.ears.right - *right) * 0.002;
                frame.left += value * *left * volume;
                frame.right += value * *right * volume;
            }
        }
    }
    fn finished(&self) -> bool {
        self.0.strong_count() == 0
    }
}

/// Unpacks one player's frames and makes up for the missing ones.
struct Ear {
    decoder: OpusDecoder,
    /// The number of the next frame.
    next: u16,
    last: Instant,
}
impl Ear {
    /// Sound for this frame and what was lost before it.
    fn hear(&mut self, number: u16, opus: &[u8], now: Instant) -> Vec<f32> {
        let fresh = now.duration_since(self.last) > QUIET;
        let gap = number.wrapping_sub(self.next);
        // Behind what was played already, unless a new sentence starts.
        if !fresh && gap > u16::MAX / 2 {
            return Vec::new();
        }
        self.last = now;
        self.next = number.wrapping_add(1);
        let mut samples: Vec<f32> = Vec::with_capacity(FRAME);
        let mut block = [0.0_f32; FRAME];
        if !fresh && gap <= MAX_GAP {
            for missing in 0..gap {
                // The frame after a lost one carries a rough copy of it.
                let made = if missing + 1 == gap {
                    self.decoder.decode_fec(opus, FRAME, &mut block)
                } else {
                    self.decoder.decode(&[], FRAME, &mut block)
                };
                samples.extend(&block[..made.unwrap_or(0).min(FRAME)]);
            }
        }
        let made = self.decoder.decode(opus, FRAME, &mut block).unwrap_or(0);
        samples.extend(&block[..made.min(FRAME)]);
        samples.retain(|v| v.is_finite());
        samples
    }
}

/// An open microphone. Its samples arrive as they are recorded.
struct Microphone {
    _stream: cpal::Stream,
    wanted: String,
    recorded: Arc<Mutex<VecDeque<f32>>>,
    failed: Arc<Mutex<Option<String>>>,
    /// 48 kHz samples per recorded one, and where between two it is.
    step: f64,
    part: f64,
    before: f32,
}
impl Microphone {
    fn open(wanted: &str) -> Result<Self, String> {
        let host = cpal::default_host();
        let named = || {
            let mut devices = host.input_devices().ok()?;
            devices.find(|d| name_of(d).as_deref() == Some(wanted))
        };
        // The chosen one may be unplugged; any is better than none.
        let device = (!wanted.is_empty())
            .then(named)
            .flatten()
            .or_else(|| host.default_input_device())
            .ok_or("No microphone found")?;
        let config = device.default_input_config().map_err(|e| e.to_string())?;
        let recorded = Arc::new(Mutex::new(VecDeque::new()));
        let failed = Arc::new(Mutex::new(None));
        let stream = Self::stream(&device, &config, &recorded, &failed)?;
        stream.play().map_err(|e| e.to_string())?;
        Ok(Self {
            _stream: stream,
            wanted: wanted.to_string(),
            recorded,
            failed,
            step: f64::from(config.sample_rate()) / f64::from(RATE),
            part: 0.0,
            before: 0.0,
        })
    }
    fn stream(
        device: &cpal::Device,
        config: &cpal::SupportedStreamConfig,
        recorded: &Arc<Mutex<VecDeque<f32>>>,
        failed: &Arc<Mutex<Option<String>>>,
    ) -> Result<cpal::Stream, String> {
        fn build<T: cpal::SizedSample>(
            device: &cpal::Device,
            config: &cpal::SupportedStreamConfig,
            recorded: Arc<Mutex<VecDeque<f32>>>,
            failed: Arc<Mutex<Option<String>>>,
        ) -> Result<cpal::Stream, String>
        where
            f32: cpal::FromSample<T>,
        {
            let channels = usize::from(config.channels()).max(1);
            let second = config.sample_rate() as usize;
            let record = move |data: &[T], _: &cpal::InputCallbackInfo| {
                let mut recorded = recorded.lock().unwrap();
                for frame in data.chunks_exact(channels) {
                    let sum: f32 = frame.iter().map(|v| v.to_sample::<f32>()).sum();
                    recorded.push_back(sum / channels as f32);
                }
                let late = recorded.len().saturating_sub(second);
                recorded.drain(..late);
            };
            let fail = move |e: cpal::Error| {
                *failed.lock().unwrap() = Some(e.to_string());
            };
            device
                .build_input_stream(config.config(), record, fail, None)
                .map_err(|e| e.to_string())
        }
        let (recorded, failed) = (recorded.clone(), failed.clone());
        use cpal::SampleFormat as F;
        match config.sample_format() {
            F::F32 => build::<f32>(device, config, recorded, failed),
            F::I16 => build::<i16>(device, config, recorded, failed),
            F::I32 => build::<i32>(device, config, recorded, failed),
            F::U16 => build::<u16>(device, config, recorded, failed),
            F::U8 => build::<u8>(device, config, recorded, failed),
            F::I8 => build::<i8>(device, config, recorded, failed),
            F::F64 => build::<f64>(device, config, recorded, failed),
            other => Err(format!(
                "The microphone records in an unknown way ({other})"
            )),
        }
    }
    /// What was recorded since the last time, at 48 kHz.
    fn take(&mut self) -> Vec<f32> {
        let recorded: Vec<f32> = self.recorded.lock().unwrap().drain(..).collect();
        resample(&recorded, self.step, &mut self.part, &mut self.before)
    }
}
/// Straight lines between the samples: plenty for speech, whose top octave
/// the codec drops anyway.
fn resample(from: &[f32], step: f64, part: &mut f64, before: &mut f32) -> Vec<f32> {
    let mut to = Vec::with_capacity((from.len() as f64 / step) as usize + 1);
    for value in from {
        while *part < 1.0 {
            to.push(*before + (value - *before) * *part as f32);
            *part += step;
        }
        *part -= 1.0;
        *before = *value;
    }
    to
}

struct Worker {
    line: Option<Box<dyn Line>>,
    ears: HashMap<u32, Ear>,
    microphone: Option<Microphone>,
    /// Last wanted, and last failed.
    used: Instant,
    failed: Option<Instant>,
    waiting: VecDeque<f32>,
    denoise: Box<DenoiseState<'static>>,
    encoder: Option<OpusEncoder>,
    /// Still talking until then.
    until: Option<Instant>,
    /// Frames played back to oneself.
    echoed: u16,
}
impl Worker {
    fn new(line: Option<Box<dyn Line>>) -> Self {
        Self {
            line,
            ears: HashMap::new(),
            microphone: None,
            used: Instant::now(),
            failed: None,
            waiting: VecDeque::new(),
            denoise: DenoiseState::new(),
            encoder: encoder(),
            until: None,
            echoed: 0,
        }
    }
    fn round(&mut self, shared: &Shared) {
        let heard = self.line.as_mut().map_or(Vec::new(), |line| line.heard());
        for frame in heard {
            self.hear(shared, frame);
        }
        if self.ears.values().any(|e| e.last.elapsed() > MIC_IDLE) {
            self.ears.retain(|_, e| e.last.elapsed() <= MIC_IDLE);
            shared.speakers().retain(|id, _| self.ears.contains_key(id));
        }
        self.speak(shared);
    }
    fn hear(&mut self, shared: &Shared, frame: Heard) {
        if !self.ears.contains_key(&frame.from) {
            if self.ears.len() >= MAX_SPEAKERS {
                return;
            }
            let Ok(decoder) = OpusDecoder::new(RATE, 1) else {
                return;
            };
            let ear = Ear {
                decoder,
                next: frame.number,
                last: Instant::now(),
            };
            self.ears.insert(frame.from, ear);
        }
        let ear = self.ears.get_mut(&frame.from).expect("just made");
        // Other games made these bytes: a decoder they break is replaced.
        let now = Instant::now();
        let sound = catch_unwind(AssertUnwindSafe(|| {
            ear.hear(frame.number, &frame.opus, now)
        }));
        let Ok(samples) = sound else {
            self.ears.remove(&frame.from);
            return;
        };
        let mut speakers = shared.speakers();
        let speaker = speakers.entry(frame.from).or_default();
        if speaker.last.is_none_or(|at| at.elapsed() > QUIET) {
            speaker.patience = PATIENCE;
        }
        speaker.range = frame.range;
        speaker.last = Some(now);
        speaker.push(&samples);
    }
    fn speak(&mut self, shared: &Shared) {
        let controls = shared.controls.lock().unwrap().clone();
        let wanted = controls.pressed || controls.open || controls.echo;
        // Another key press may come soon, but nobody listens until then.
        let idle = !wanted && self.until.is_none_or(|until| Instant::now() > until);
        if wanted {
            self.used = Instant::now();
        }
        let mut problem = shared.mouth.lock().unwrap().problem.clone();
        let changed = |m: &Microphone| m.wanted != controls.microphone;
        if self.used.elapsed() > MIC_IDLE || self.microphone.as_ref().is_some_and(changed) {
            self.microphone = None;
            self.failed = None;
        }
        if self.microphone.is_none()
            && wanted
            && self.failed.is_none_or(|at| at.elapsed() > MIC_RETRY)
        {
            match Microphone::open(&controls.microphone) {
                Ok(microphone) => {
                    (self.microphone, self.failed, problem) = (Some(microphone), None, None)
                }
                Err(why) => (self.failed, problem) = (Some(Instant::now()), Some(why)),
            }
        }
        if let Some(microphone) = &mut self.microphone {
            self.waiting.extend(microphone.take());
            let failed = microphone.failed.lock().unwrap().take();
            if let Some(why) = failed {
                (self.microphone, self.failed) = (None, Some(Instant::now()));
                problem = Some(why);
            }
        }
        if idle {
            self.waiting.clear();
        }
        while self.waiting.len() >= FRAME {
            let samples: Vec<f32> = self.waiting.drain(..FRAME).collect();
            let level = self.frame(shared, &controls, samples);
            shared.mouth.lock().unwrap().level = level;
        }
        let mut mouth = shared.mouth.lock().unwrap();
        if self.microphone.is_none() || idle {
            (mouth.talking, mouth.level) = (false, 0.0);
        }
        mouth.problem = problem;
    }
    /// 20 ms from the microphone. Returns how loud it is.
    fn frame(&mut self, shared: &Shared, controls: &Controls, samples: Vec<f32>) -> f32 {
        let (clean, speech) = self.clean(&samples, controls.gain);
        let now = Instant::now();
        if controls.pressed {
            self.until = self.until.max(Some(now + RELEASE));
        } else if controls.open && speech {
            self.until = Some(now + HANG);
        }
        let talking = controls.echo || self.until.is_some_and(|until| now < until);
        let power = clean.iter().map(|v| v * v).sum::<f32>() / FRAME as f32;
        shared.mouth.lock().unwrap().talking = talking && !controls.echo;
        if talking {
            let mut packet = [0_u8; 400];
            let made = self
                .encoder
                .as_mut()
                .and_then(|e| e.encode(&clean, FRAME, &mut packet).ok())
                .unwrap_or(0);
            let opus = packet[..made].to_vec();
            if controls.echo && made > 0 {
                self.echoed = self.echoed.wrapping_add(1);
                let frame = Heard {
                    from: MYSELF,
                    number: self.echoed,
                    range: 1.0,
                    opus,
                };
                self.hear(shared, frame);
                if let Some(me) = shared.speakers().get_mut(&MYSELF) {
                    me.ears = Ears::flat(1.0, false);
                }
            } else if let Some(line) = self.line.as_mut().filter(|_| made > 0) {
                line.say(controls.range, opus);
            }
        }
        (power.sqrt() * 6.0).min(1.0)
    }
    /// Without the noise around the speaker, and whether somebody speaks.
    fn clean(&mut self, samples: &[f32], gain: f32) -> (Vec<f32>, bool) {
        let mut clean = Vec::with_capacity(FRAME);
        let mut speech = false;
        for half in samples.as_chunks::<HALF>().0 {
            // It counts in 16 bits.
            let input: Vec<f32> = half.iter().map(|v| v * 32768.0).collect();
            let mut output = [0.0_f32; HALF];
            speech |= self.denoise.process_frame(&mut output, &input) > 0.75;
            let loud = |v: &f32| (v / 32768.0 * gain).clamp(-1.0, 1.0);
            clean.extend(output.iter().map(loud));
        }
        (clean, speech)
    }
}
fn encoder() -> Option<OpusEncoder> {
    let mut encoder = OpusEncoder::new(RATE, 1, Application::Voip).ok()?;
    encoder.bitrate_bps = BITRATE;
    encoder.use_inband_fec = true;
    encoder.packet_loss_perc = 10;
    encoder.complexity = 5;
    Some(encoder)
}

#[cfg(test)]
mod tests {
    use super::*;
    use kira::info::MockInfoBuilder;

    fn tone(frames: usize) -> Vec<f32> {
        let sample =
            |i: usize| (std::f32::consts::TAU * 220.0 * i as f32 / RATE as f32).sin() * 0.4;
        (0..frames * FRAME).map(sample).collect()
    }
    fn spoken(frames: usize) -> Vec<Vec<u8>> {
        let mut encoder = encoder().unwrap();
        let mut pack = |samples: &[f32]| {
            let mut packet = [0; 400];
            let made = encoder.encode(samples, FRAME, &mut packet).unwrap();
            packet[..made].to_vec()
        };
        let tone = tone(frames);
        let frames = tone.as_chunks::<FRAME>().0.iter();
        frames.map(|frame| pack(frame)).collect()
    }
    fn loudness(samples: &[f32]) -> f32 {
        (samples.iter().map(|v| v * v).sum::<f32>() / samples.len() as f32).sqrt()
    }
    fn played(sound: &mut VoiceSound, frames: usize) -> Vec<Frame> {
        let mut out = vec![Frame::ZERO; frames];
        let info = MockInfoBuilder::new().build();
        out.chunks_mut(128)
            .for_each(|part| sound.process(part, 1.0 / 48_000.0, &info));
        out
    }
    fn setting() -> (Arc<Shared>, Worker, VoiceSound) {
        let shared = Arc::new(Shared::default());
        *shared.volume.lock().unwrap() = 1.0;
        let sound = VoiceSound(Arc::downgrade(&shared));
        (shared, Worker::new(None), sound)
    }
    fn heard(from: u32, number: usize, opus: &[u8]) -> Heard {
        Heard {
            from,
            number: (65_530 + number) as u16,
            range: 10.0,
            opus: opus.to_vec(),
        }
    }

    #[test]
    fn a_voice_comes_through_in_the_right_ear_and_survives_lost_frames() {
        let (shared, mut worker, mut sound) = setting();
        let frames = spoken(20);
        assert!(frames.iter().all(|f| f.len() < 200));
        for (number, opus) in frames.iter().enumerate() {
            // The numbers wrap here, one is lost, and one comes twice.
            if number != 9 {
                worker.hear(&shared, heard(3, number, opus));
            }
            if number == 12 {
                worker.hear(&shared, heard(3, number, opus));
            }
            if number == 0 {
                let ears = Ears {
                    left: 1.0,
                    right: 0.0,
                    radio: false,
                };
                let mut speakers = shared.speakers();
                let me = speakers.get_mut(&3).unwrap();
                (me.ears, me.now) = (ears, [1.0, 0.0]);
            }
            played(&mut sound, 0);
        }
        // More than fits waits no longer than it must.
        assert_eq!(shared.speakers()[&3].samples.len(), PATIENCE + 7 * FRAME);
        let out = played(&mut sound, FRAME * 9);
        let left: Vec<f32> = out.iter().map(|f| f.left).collect();
        assert!(left[..PATIENCE - 1].iter().all(|v| *v == 0.0), "patience");
        let loud = loudness(&left[FRAME * 4..]);
        assert!((0.2..0.4).contains(&loud), "{loud}");
        assert!(out.iter().all(|f| f.right == 0.0));
        // Then the voice ends, and nothing is left hanging.
        played(&mut sound, FRAME * 10);
        assert_eq!(
            loudness(
                &played(&mut sound, FRAME)
                    .iter()
                    .map(|f| f.left)
                    .collect::<Vec<_>>()
            ),
            0.0
        );
    }
    #[test]
    fn nonsense_from_another_game_does_no_harm() {
        let (shared, mut worker, mut sound) = setting();
        let mut seed = 7_u32;
        for number in 0..400 {
            let mut random = || {
                seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                (seed >> 24) as u8
            };
            let opus: Vec<u8> = (0..=random() as usize).map(|_| random()).collect();
            worker.hear(&shared, heard(number % 90, number as usize, &opus));
        }
        assert!(shared.speakers().len() <= MAX_SPEAKERS);
        for speaker in shared.speakers().values_mut() {
            speaker.ears = Ears::flat(1.0, true);
        }
        let out = played(&mut sound, FRAME * 8);
        assert!(out
            .iter()
            .all(|f| f.left.is_finite() && f.right.is_finite()));
    }
    #[test]
    fn distance_and_direction_decide_how_loud() {
        let at = |x, z| Ears::at([0.0; 3], [1.0, 0.0, 0.0], [x, 0.0, z], 10.0);
        let (here, ahead, right, gone) = (at(0.0, 0.0), at(0.0, 5.0), at(5.0, 0.0), at(0.0, 11.0));
        assert_eq!((here.left, here.right), (1.0, 1.0));
        assert_eq!((ahead.left, ahead.right), (0.5, 0.5));
        assert!(right.right == 0.5 && right.left < 0.2);
        assert_eq!((gone.left, gone.right), (0.0, 0.0));
    }
    #[test]
    fn any_microphone_becomes_48_khz() {
        for rate in [16_000_usize, 44_100, 48_000, 96_000] {
            let (mut part, mut before, mut out) = (0.0, 0.0, Vec::new());
            let second = vec![0.5; rate];
            for piece in second.chunks(441) {
                out.extend(resample(
                    piece,
                    rate as f64 / 48_000.0,
                    &mut part,
                    &mut before,
                ));
            }
            assert!(out.len().abs_diff(48_000) <= 3, "{rate}: {}", out.len());
            assert!(out[10..].iter().all(|v| (v - 0.5).abs() < 1e-6));
        }
    }
    #[test]
    fn noise_is_taken_out() {
        let mut worker = Worker::new(None);
        let mut seed = 1_u32;
        let noise: Vec<f32> = (0..FRAME * 300)
            .map(|_| {
                seed = seed.wrapping_mul(1_664_525).wrapping_add(1_013_904_223);
                (seed as f32 / u32::MAX as f32 - 0.5) * 0.05
            })
            .collect();
        let clean: Vec<f32> = noise
            .as_chunks::<FRAME>()
            .0
            .iter()
            .flat_map(|frame| worker.clean(frame, 1.0).0)
            .collect();
        let (before, after) = (loudness(&noise), loudness(&clean[FRAME * 250..]));
        assert!(after < before * 0.2, "{before} {after}");
    }
}
