//! Songs from a world's own `music` folder, played at a screen: surfaces and
//! lamps that follow the music light up with it, and the screen shows it.
//!
//! What the lights do comes from reading the song itself (`sa_audio::music`),
//! never from a YouTube or Twitch video: their sound is not SARE's to use.
use crate::runtime_log;
use anyhow::Result;
use sa_audio::music::{Analysis, BANDS, BARS};
use std::{
    path::{Path, PathBuf},
    sync::mpsc,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

/// The light show when no song plays repeats after this many seconds.
const SHOW: f64 = 32.0;
/// The game's sound may be this far from the moment everyone is at, in
/// seconds, before it jumps there.
const DRIFT: f64 = 0.12;
const CHECK: Duration = Duration::from_secs(3);
/// The picture a screen shows of a song.
const PICTURE: (usize, usize) = (384, 216);
const PICTURE_EVERY: Duration = Duration::from_millis(33);

/// The songs of the world in `folder`, by file name.
pub(crate) fn songs(folder: &Path) -> Vec<String> {
    let mut songs: Vec<String> = std::fs::read_dir(folder)
        .into_iter()
        .flatten()
        .flatten()
        .filter(|entry| entry.path().is_file())
        .filter_map(|entry| entry.file_name().into_string().ok())
        .filter(|name| sa_net::screens::Video::new("music", name, 0).is_some())
        .take(200)
        .collect();
    songs.sort_by_key(|name| name.to_lowercase());
    songs
}

/// The light show when nothing plays. It goes by the
/// computer's clock, so players next to each other see the same without a word
/// from the server.
pub(crate) fn show_now() -> [f32; BANDS] {
    let clock = SystemTime::now().duration_since(UNIX_EPOCH);
    show(clock.unwrap_or_default().as_secs_f64())
}
/// Slow waves only, with no beat to miss.
fn show(seconds: f64) -> [f32; BANDS] {
    let through = (seconds.rem_euclid(SHOW) / SHOW) as f32;
    let wave = |turns: f32| 0.5 - 0.5 * (std::f32::consts::TAU * turns).cos();
    // One look after the other, each fading into the next.
    let swap = ((wave(through) - 0.5) * 4.0 + 0.5).clamp(0.0, 1.0);
    std::array::from_fn(|band| {
        // Bass to treble, one after the other, every four seconds.
        let chase = wave(through * 8.0 - band as f32 / BANDS as f32).powi(3);
        // Every other one, swapping places.
        let pairs = wave(through * 6.0 + (band % 2) as f32 * 0.5);
        0.08 + 0.6 * (chase * (1.0 - swap) + pairs * swap)
    })
}

/// The video the screen shows during `song`: the one with its name, or else
/// the one for every song.
pub(crate) fn visuals(folder: &Path, song: &str) -> Option<PathBuf> {
    let title = song.rsplit_once('.').map_or(song, |name| name.0);
    [title, "visuals"]
        .iter()
        .flat_map(|name| ["mp4", "webm"].map(|kind| folder.join(format!("{name}.{kind}"))))
        .find(|file| file.is_file())
}

/// A song that is on.
pub(crate) struct Song {
    path: PathBuf,
    /// Where in it everyone was, and when that was.
    position: f64,
    since: Instant,
    reading: mpsc::Receiver<Result<Analysis>>,
    analysis: Option<Analysis>,
    sound: Option<sa_audio::music::Song>,
    /// The sound could not start; the lights go on by the clock.
    silent: bool,
    checked: Instant,
    pictured: Option<Instant>,
}
impl Song {
    pub fn start(path: PathBuf, position: f64) -> Self {
        let (tell, reading) = mpsc::channel();
        let file = path.clone();
        std::thread::spawn(move || {
            let _ = tell.send(Analysis::read(&file));
        });
        let now = Instant::now();
        Self {
            path,
            position,
            since: now,
            reading,
            analysis: None,
            sound: None,
            silent: false,
            checked: now,
            pictured: None,
        }
    }
    /// Keeps the sound where everyone is. False when the song can't be read.
    pub fn update(
        &mut self,
        audio: Option<&mut sa_audio::AudioEngine>,
        volume: f32,
        now: Instant,
    ) -> bool {
        match self.reading.try_recv() {
            Ok(Ok(analysis)) => self.analysis = Some(analysis),
            Ok(Err(error)) => {
                runtime_log::line(format!("Song {} FAILED: {error:#}", self.path.display()));
                return false;
            }
            Err(_) => {}
        }
        // The length says where a song that repeats has come to.
        let Some(analysis) = &self.analysis else {
            return true;
        };
        let due = self.due(now) % analysis.seconds();
        if self.sound.is_none() && !self.silent {
            if let Some(audio) = audio {
                match audio.play_song(&self.path, due) {
                    Ok(sound) => self.sound = Some(sound),
                    Err(error) => {
                        runtime_log::line(format!("Song without sound: {error:#}"));
                        self.silent = true;
                    }
                }
                self.checked = now;
            }
        }
        if let Some(sound) = &mut self.sound {
            sound.set_volume(volume);
            if sound.playing() && now - self.checked >= CHECK {
                self.checked = now;
                let apart = (sound.position() - due).abs();
                // Near the end the one may have started over and not the other.
                if apart > DRIFT && analysis.seconds() - apart > DRIFT {
                    sound.seek(due);
                }
            }
        }
        true
    }
    pub fn due(&self, now: Instant) -> f64 {
        self.position + (now - self.since).as_secs_f64()
    }
    /// Where in the song the player hears it.
    fn heard(&self, now: Instant) -> f64 {
        match &self.sound {
            Some(sound) if sound.playing() => sound.position(),
            _ => self.due(now),
        }
    }
    pub fn levels(&self, now: Instant) -> [f32; BANDS] {
        // Squared, for eyes see a light at a fifth of its power as half.
        self.analysis.as_ref().map_or_else(show_now, |analysis| {
            analysis.levels(self.heard(now)).map(|level| level * level)
        })
    }
    /// A new picture for the screen, when it is time: width, height and
    /// pixels, blue first.
    pub fn picture(&mut self, now: Instant) -> Option<(u32, u32, Vec<u8>)> {
        if self.pictured.is_some_and(|at| now - at < PICTURE_EVERY) {
            return None;
        }
        let at = self.heard(now);
        let analysis = self.analysis.as_ref()?;
        self.pictured = Some(now);
        let pixels = picture(&analysis.bars(at), analysis.levels(at)[0]);
        Some((PICTURE.0 as u32, PICTURE.1 as u32, pixels))
    }
}

/// The spectrum as mirrored bars, over a floor that glows with the bass.
fn picture(bars: &[f32; BARS], bass: f32) -> Vec<u8> {
    let (width, height) = PICTURE;
    let slot = width / BARS;
    let middle = height as f32 * 0.5;
    let mut pixels = Vec::with_capacity(width * height * 4);
    for y in 0..height {
        let away = (y as f32 + 0.5 - middle).abs() / middle;
        let glow = 6.0 + 60.0 * bass * (1.0 - away);
        for x in 0..width {
            let bar = (x / slot).min(BARS - 1);
            let along = bar as f32 / (BARS - 1) as f32;
            let inside = (3..slot - 3).contains(&(x % slot)) && away < bars[bar].max(0.02) * 0.9;
            // Pink bass to cyan treble.
            let [r, g, b] = if inside {
                [
                    255.0 - 215.0 * along,
                    45.0 + 185.0 * along,
                    160.0 + 95.0 * along,
                ]
            } else {
                [glow * 0.7, glow * 0.1, glow]
            };
            pixels.extend([b as u8, g as u8, r as u8, 255]);
        }
    }
    pixels
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_picture_has_tall_bars_for_strong_sounds() {
        let mut bars = [0.0; BARS];
        bars[0] = 1.0;
        let picture = picture(&bars, 0.0);
        let (width, height) = PICTURE;
        assert_eq!(picture.len(), width * height * 4);
        let red = |x: usize, y: usize| picture[(y * width + x) * 4 + 2];
        assert!(red(8, height / 4) > 200, "the first bar reaches up");
        assert!(red(width - 8, height / 4) < 50, "the last one does not");
    }

    #[test]
    fn the_show_without_a_song_moves_softly_and_repeats() {
        let step = 1.0 / 60.0;
        let mut brightest = [0.0_f32; BANDS];
        for frame in 0..(SHOW / step) as u32 {
            let at = f64::from(frame) * step;
            let (now, next) = (show(at), show(at + step));
            for band in 0..BANDS {
                assert!((0.0..=1.0).contains(&now[band]));
                assert!((now[band] - next[band]).abs() < 0.04, "no flashes");
                brightest[band] = brightest[band].max(now[band]);
            }
            let apart = now.iter().cloned().fold(0.0, f32::max);
            assert!(apart > 0.15, "never dark: {now:?}");
        }
        assert!(brightest.iter().all(|&level| level > 0.6));
        for (start, end) in show(0.0).iter().zip(show(SHOW)) {
            assert!((start - end).abs() < 1e-4);
        }
    }

    #[test]
    fn a_world_offers_only_its_songs() {
        let folder = std::env::temp_dir().join(format!("sare-music-{}", std::process::id()));
        std::fs::create_dir_all(folder.join("folder.mp3")).unwrap();
        for name in ["b.ogg", "A song.mp3", "notes.txt", ".hidden.wav"] {
            std::fs::write(folder.join(name), b"").unwrap();
        }
        assert_eq!(songs(&folder), ["A song.mp3", "b.ogg"]);
        assert!(songs(&folder.join("none")).is_empty());
        assert_eq!(visuals(&folder, "b.ogg"), None);
        std::fs::write(folder.join("visuals.webm"), b"").unwrap();
        std::fs::write(folder.join("b.mp4"), b"").unwrap();
        assert_eq!(visuals(&folder, "b.ogg"), Some(folder.join("b.mp4")));
        let every = Some(folder.join("visuals.webm"));
        assert_eq!(visuals(&folder, "A song.mp3"), every);
        std::fs::remove_dir_all(&folder).unwrap();
    }
}
