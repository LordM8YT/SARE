//! Songs that light a world: what a song's bass, mids and treble do from
//! moment to moment, worked out from the whole file before it is needed.
//!
//! Everyone who has the file gets the same numbers, so in a session the
//! lights do the same for everyone by knowing only where in the song they are.

use anyhow::{bail, ensure, Context, Result};
use kira::{
    sound::{
        streaming::{StreamingSoundData, StreamingSoundHandle},
        FromFileError, PlaybackState,
    },
    track::TrackHandle,
    Decibels, Tween,
};
use std::{path::Path, time::Duration};
use symphonia::core::{
    codecs::CodecParameters,
    formats::{probe::Hint, TrackType},
    io::MediaSourceStream,
};

/// Bass, low mids, high mids and treble.
pub const BANDS: usize = 4;
/// Where the bands meet, in Hz.
const EDGES: [f32; BANDS + 1] = [20.0, 140.0, 500.0, 2200.0, 14000.0];
/// Bars of a spectrum, low to high.
pub const BARS: usize = 24;
/// Samples looked at for one moment.
const WINDOW: usize = 2048;
/// Moments per second, about.
const RATE: usize = 60;
/// Longer files are refused, in seconds.
const LONGEST: usize = 3 * 60 * 60;
/// How fast a light fades after a beat: seconds until a third is left.
const FADE: f32 = 0.16;

/// What the lights do through a song.
pub struct Analysis {
    /// Moments per second, exactly.
    rate: f64,
    levels: Vec<[f32; BANDS]>,
    bars: Vec<[u8; BARS]>,
}
impl Analysis {
    /// Reads a whole song (MP3, OGG, FLAC or WAV). Takes a moment: not for
    /// the thread that draws.
    pub fn read(path: &Path) -> Result<Self> {
        let file = std::fs::File::open(path)?;
        let mut reader = symphonia::default::get_probe().probe(
            &Hint::default(),
            MediaSourceStream::new(Box::new(file), Default::default()),
            Default::default(),
            Default::default(),
        )?;
        let track = reader
            .default_track(TrackType::Audio)
            .context("no sound in the file")?;
        let id = track.id;
        let Some(CodecParameters::Audio(format)) = track.codec_params.as_ref() else {
            bail!("no sound in the file");
        };
        let mut decoder =
            symphonia::default::get_codecs().make_audio_decoder(format, &Default::default())?;
        let mut meter = None;
        let mut samples = Vec::new();
        while let Some(packet) = reader.next_packet()? {
            if packet.track_id != id {
                continue;
            }
            let sound = decoder.decode(&packet)?;
            let (rate, channels) = (sound.spec().rate(), sound.spec().channels().count());
            samples.clear();
            sound.copy_to_vec_interleaved::<f32>(&mut samples);
            let meter = match &mut meter {
                Some(meter) => meter,
                None => meter.insert(Meter::new(rate)?),
            };
            for frame in samples.chunks_exact(channels.max(1)) {
                meter.hear(frame.iter().sum::<f32>() / channels as f32);
            }
            ensure!(
                meter.powers.len() < LONGEST * RATE,
                "the song is longer than three hours"
            );
        }
        meter.context("no sound in the file")?.finish()
    }
    /// How long the song is, in seconds.
    pub fn seconds(&self) -> f64 {
        self.levels.len() as f64 / self.rate
    }
    /// How strong each band is at `seconds` into the song, 0 to 1. Songs
    /// play in a loop.
    pub fn levels(&self, seconds: f64) -> [f32; BANDS] {
        let (a, b, t) = self.around(seconds);
        std::array::from_fn(|i| {
            self.levels[a][i] + (self.levels[b][i] - self.levels[a][i]) * t as f32
        })
    }
    /// The spectrum there, low to high, 0 to 1.
    pub fn bars(&self, seconds: f64) -> [f32; BARS] {
        let (a, ..) = self.around(seconds);
        self.bars[a].map(|bar| f32::from(bar) / 255.0)
    }
    fn around(&self, seconds: f64) -> (usize, usize, f64) {
        let count = self.levels.len();
        let at = (seconds.max(0.0) * self.rate) % count as f64;
        let a = (at as usize).min(count - 1);
        (a, (a + 1) % count, at.fract())
    }
}

/// Measures a song as its samples come by.
struct Meter {
    rate: u32,
    hop: usize,
    fft: Fft,
    /// The last samples; the first window has silence in front of the song.
    heard: Vec<f32>,
    /// Per moment: the strength of each band, and of each bar.
    powers: Vec<[f32; BANDS]>,
    bars: Vec<[f32; BARS]>,
}
impl Meter {
    fn new(rate: u32) -> Result<Self> {
        ensure!((8000..=192_000).contains(&rate), "{rate} samples a second");
        Ok(Self {
            rate,
            hop: rate as usize / RATE,
            fft: Fft::new(),
            heard: vec![0.0; WINDOW / 2],
            powers: Vec::new(),
            bars: Vec::new(),
        })
    }
    fn hear(&mut self, sample: f32) {
        self.heard
            .push(if sample.is_finite() { sample } else { 0.0 });
        if self.heard.len() == WINDOW {
            let power = self.fft.power(&self.heard);
            let step = self.rate as f32 / WINDOW as f32;
            let between = |low: f32, high: f32| {
                let first = ((low / step).round() as usize).clamp(1, WINDOW / 2 - 1);
                let last = ((high / step).round() as usize).clamp(first + 1, WINDOW / 2);
                power[first..last].iter().sum::<f32>().sqrt()
            };
            self.powers
                .push(std::array::from_fn(|i| between(EDGES[i], EDGES[i + 1])));
            let edge = |i: usize| 40.0 * (14000.0f32 / 40.0).powf(i as f32 / BARS as f32);
            self.bars
                .push(std::array::from_fn(|i| between(edge(i), edge(i + 1))));
            self.heard.drain(..self.hop);
        }
    }
    fn finish(mut self) -> Result<Analysis> {
        // The rest of the song is shorter than a window.
        for _ in 0..WINDOW / 2 {
            self.hear(0.0);
        }
        ensure!(!self.powers.is_empty(), "the song is empty");
        let rate = f64::from(self.rate) / self.hop as f64;
        let mut levels = vec![[0.0; BANDS]; self.powers.len()];
        for band in 0..BANDS {
            let strength: Vec<f32> = self.powers.iter().map(|p| p[band]).collect();
            for (level, value) in levels.iter_mut().zip(beats(&strength, rate as f32)) {
                level[band] = value;
            }
        }
        // Each bar against its own loudest, or treble would never show.
        let mut loudest = [1e-6f32; BARS];
        for bars in &self.bars {
            for (most, bar) in loudest.iter_mut().zip(bars) {
                *most = most.max(*bar);
            }
        }
        let bars = self
            .bars
            .iter()
            .map(|bars| std::array::from_fn(|i| ((bars[i] / loudest[i]).sqrt() * 255.0) as u8))
            .collect();
        Ok(Analysis { rate, levels, bars })
    }
}

/// One band's strength as light, 0 to 1: how far it rises over what the song
/// does around that moment, so quiet parts and loud songs both show a beat.
fn beats(strength: &[f32], rate: f32) -> Vec<f32> {
    const PART: usize = RATE / 2;
    /// Parts looked at to each side: two seconds.
    const NEAR: usize = 4;
    let mut sorted = strength.to_vec();
    sorted.sort_by(f32::total_cmp);
    let strong = sorted[(sorted.len() - 1) * 95 / 100];
    if strong <= 1e-5 {
        return vec![0.0; strength.len()];
    }
    let parts: Vec<(f32, f32)> = strength
        .chunks(PART)
        .map(|part| {
            part.iter().fold((f32::MAX, 0.0f32), |(low, high), v| {
                (low.min(*v), high.max(*v))
            })
        })
        .collect();
    let around: Vec<(f32, f32)> = (0..parts.len())
        .map(|i| {
            let near = &parts[i.saturating_sub(NEAR)..(i + NEAR + 1).min(parts.len())];
            let low = near.iter().fold(f32::MAX, |low, part| low.min(part.0));
            let high = near.iter().fold(0.0f32, |high, part| high.max(part.1));
            (low, high.max(strong * 0.3))
        })
        .collect();
    let fade = (-1.0 / (rate * FADE)).exp();
    let mut light = 0.0f32;
    strength
        .iter()
        .enumerate()
        .map(|(i, value)| {
            let (low, high) = around[i / PART];
            let beat = ((value - low) / (high - low).max(high * 0.35)).clamp(0.0, 1.0);
            // A long even note still gives a little light.
            let now = beat.powf(1.5) * 0.8 + (value / high).clamp(0.0, 1.0) * 0.2;
            light = now.max(light * fade);
            light
        })
        .collect()
}

/// A fast Fourier transform of [`WINDOW`] samples.
struct Fft {
    window: Vec<f32>,
    turns: Vec<(f32, f32)>,
    work: Vec<(f32, f32)>,
}
impl Fft {
    fn new() -> Self {
        let turn = |i: usize| std::f32::consts::TAU * i as f32 / WINDOW as f32;
        Self {
            window: (0..WINDOW).map(|i| 0.5 - 0.5 * turn(i).cos()).collect(),
            turns: (0..WINDOW / 2)
                .map(|i| (turn(i).cos(), -turn(i).sin()))
                .collect(),
            work: vec![(0.0, 0.0); WINDOW],
        }
    }
    /// The power at each frequency, from 0 up to half the sample rate.
    fn power(&mut self, samples: &[f32]) -> Vec<f32> {
        let bits = WINDOW.trailing_zeros();
        for (i, (sample, window)) in samples.iter().zip(&self.window).enumerate() {
            let to = i.reverse_bits() >> (usize::BITS - bits);
            self.work[to] = (sample * window, 0.0);
        }
        let mut size = 1;
        while size < WINDOW {
            for block in self.work.chunks_exact_mut(size * 2) {
                let (left, right) = block.split_at_mut(size);
                for (i, (a, b)) in left.iter_mut().zip(right).enumerate() {
                    let (cos, sin) = self.turns[i * (WINDOW / 2 / size)];
                    let turned = (b.0 * cos - b.1 * sin, b.0 * sin + b.1 * cos);
                    *b = (a.0 - turned.0, a.1 - turned.1);
                    *a = (a.0 + turned.0, a.1 + turned.1);
                }
            }
            size *= 2;
        }
        let scale = (4.0 / WINDOW as f32).powi(2);
        self.work[..WINDOW / 2]
            .iter()
            .map(|(re, im)| (re * re + im * im) * scale)
            .collect()
    }
}

/// A song that plays, in a loop, until this is dropped.
pub struct Song {
    handle: StreamingSoundHandle<FromFileError>,
}
impl Song {
    pub(crate) fn start(music: &mut TrackHandle, path: &Path, at: f64) -> Result<Self> {
        let data = StreamingSoundData::from_file(path)
            .with_context(|| format!("open {}", path.display()))?
            .loop_region(..)
            .start_position(at.max(0.0))
            .volume(Decibels::SILENCE);
        let handle = music.play(data).context("play the song")?;
        Ok(Self { handle })
    }
    /// Where in the song it is, in seconds.
    pub fn position(&self) -> f64 {
        self.handle.position()
    }
    pub fn playing(&self) -> bool {
        self.handle.state() == PlaybackState::Playing
    }
    pub fn seek(&mut self, seconds: f64) {
        self.handle.seek_to(seconds.max(0.0));
    }
    /// 0 to 1.
    pub fn set_volume(&mut self, volume: f32) {
        let volume = if volume <= 0.001 {
            Decibels::SILENCE
        } else {
            Decibels::from(20.0 * volume.min(1.0).log10())
        };
        let tween = Tween {
            duration: Duration::from_millis(80),
            ..Tween::default()
        };
        self.handle.set_volume(volume, tween);
    }
}
impl Drop for Song {
    fn drop(&mut self) {
        self.handle.stop(Tween {
            duration: Duration::from_millis(250),
            ..Tween::default()
        });
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A song of kick drums on the beat and hi-hats between them, 120 a
    /// minute, as a WAV file.
    fn song(path: &Path) {
        const HZ: u32 = 44100;
        let samples: Vec<u8> = (0..HZ * 6)
            .flat_map(|i| {
                let time = i as f32 / HZ as f32;
                let since = time % 0.5;
                let kick = (std::f32::consts::TAU * 60.0 * time).sin() * (-since * 18.0).exp();
                let after = (time + 0.25) % 0.5;
                let hat = (std::f32::consts::TAU * 8000.0 * time).sin() * (-after * 40.0).exp();
                (((kick * 0.7 + hat * 0.1) * 32000.0) as i16).to_le_bytes()
            })
            .collect();
        let mut wav = b"RIFF".to_vec();
        wav.extend((36 + samples.len() as u32).to_le_bytes());
        wav.extend(b"WAVEfmt \x10\0\0\0\x01\0\x01\0");
        wav.extend(HZ.to_le_bytes());
        wav.extend((HZ * 2).to_le_bytes());
        wav.extend(b"\x02\0\x10\0data");
        wav.extend((samples.len() as u32).to_le_bytes());
        wav.extend(samples);
        std::fs::write(path, wav).unwrap();
    }

    #[test]
    fn bass_follows_the_drum_and_treble_the_hats() {
        let path = std::env::temp_dir().join(format!("sare-song-{}.wav", std::process::id()));
        song(&path);
        let analysis = Analysis::read(&path);
        std::fs::remove_file(&path).unwrap();
        let analysis = analysis.unwrap();
        assert!((analysis.seconds() - 6.0).abs() < 0.1);
        for beat in 2..10 {
            let at = f64::from(beat) * 0.5;
            let (on, off) = (analysis.levels(at + 0.02), analysis.levels(at + 0.27));
            assert!(on[0] > 0.8 && off[0] < 0.4, "bass {beat}: {on:?} {off:?}");
            assert!(off[3] > 0.8 && on[3] < 0.4, "treble {beat}: {on:?} {off:?}");
        }
        // It loops, and says something sensible for any moment.
        assert_eq!(
            analysis.levels(1.0),
            analysis.levels(1.0 + analysis.seconds())
        );
        assert!(analysis
            .levels(-5.0)
            .iter()
            .all(|v| (0.0..=1.0).contains(v)));
        assert!(analysis.bars(2.0)[1] > 0.5);
    }

    #[test]
    fn silence_and_files_without_sound_give_no_light() {
        assert_eq!(beats(&[0.0; 100], 60.0), vec![0.0; 100]);
        let path = std::env::temp_dir().join(format!("sare-no-song-{}.mp3", std::process::id()));
        std::fs::write(&path, b"not a song").unwrap();
        assert!(Analysis::read(&path).is_err());
        std::fs::remove_file(&path).unwrap();
    }
}
