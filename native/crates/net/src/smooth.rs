//! Smooth movement out of updates that come 20 times a second, sometimes
//! late and sometimes not at all.
//!
//! Everything is shown a moment in the past ([`Clock`]), so there usually is
//! an update on both sides of that moment to blend between ([`Track`]). When
//! updates stop coming, movement carries on for a short while, and what
//! turns out wrong is blended away instead of jumping.
use crate::{Pose, VehiclePose};
use std::{
    collections::VecDeque,
    time::{Duration, Instant},
};

/// The server's tick, milliseconds.
const TICK: f32 = 50.0;
/// Shown at least this far in the past, plus what the connection varies: a
/// tick, and the rest is for the screen: it only looks for updates once a frame.
const MIN_DELAY: f32 = 70.0;
const MAX_DELAY: f32 = 300.0;
/// The best moment of this long tells the time difference.
const WINDOW: Duration = Duration::from_secs(3);
/// A longer pause between two updates means it stood still, not that it
/// moved slowly: distant entities get at least 5 updates a second.
const STILL: f32 = 350.0;
/// Without updates, movement carries on this long.
const CARRY: f32 = 200.0;
/// A step longer than this is a teleport, metres.
const JUMP: f32 = 30.0;
/// Errors up to this are blended away, metres.
const BLEND: f32 = 4.0;
const SAMPLES: usize = 24;

/// A moment on the server's clock.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Moment {
    ms: u32,
    part: f32,
}
impl Moment {
    /// Milliseconds since `ms`; negative when that is still to come.
    fn since(self, ms: u32) -> f32 {
        self.ms.wrapping_sub(ms) as i32 as f32 + self.part
    }
    fn earlier(self, by: f32) -> Self {
        let at = f64::from(self.part) - f64::from(by);
        let whole = at.floor();
        Self {
            ms: self.ms.wrapping_add(whole as i64 as u32),
            part: (at - whole) as f32,
        }
    }
}

/// Works out the server's time and how evenly its updates arrive.
#[derive(Default)]
pub struct Clock {
    /// The first update: when it came and its server time.
    start: Option<(Instant, u32)>,
    /// When an update came, and how late: arrival minus server time.
    late: VecDeque<(Instant, f64)>,
    offset: f64,
    delay: f32,
    latest: u32,
    slewed: Option<Instant>,
}
impl Clock {
    /// An update made at `server_ms` arrived. Repeats are ignored.
    pub fn observe(&mut self, server_ms: u32, at: Instant) {
        let (start, first) = *self.start.get_or_insert((at, server_ms));
        if !self.late.is_empty() && !crate::replication::later(server_ms, self.latest) {
            return;
        }
        self.latest = server_ms;
        let server = f64::from(server_ms.wrapping_sub(first));
        let arrival = at.saturating_duration_since(start).as_secs_f64() * 1000.0;
        self.late.push_back((at, arrival - server));
        while self
            .late
            .front()
            .is_some_and(|(t, _)| at.saturating_duration_since(*t) > WINDOW)
        {
            self.late.pop_front();
        }
        let best = self.late.iter().map(|l| l.1).fold(f64::INFINITY, f64::min);
        let mut spread: Vec<f32> = self.late.iter().map(|l| (l.1 - best) as f32).collect();
        spread.sort_by(f32::total_cmp);
        // One late update in twenty may be guessed instead of waited for.
        let jitter = spread[(spread.len() - 1) * 19 / 20];
        let delay = (MIN_DELAY + jitter).min(MAX_DELAY);
        // Small steps: a jump in time is a jump on the screen.
        let passed = self.slewed.replace(at).map_or(f32::INFINITY, |last| {
            at.saturating_duration_since(last).as_secs_f32() * 1000.0
        });
        let most = f64::from(passed) * 0.05;
        if (best - self.offset).abs() > 500.0 || passed.is_infinite() {
            self.offset = best;
            self.delay = delay;
        } else {
            self.offset += (best - self.offset).clamp(-most, most);
            let most = most as f32;
            self.delay += (delay - self.delay).clamp(-most, most);
        }
    }
    /// The server's time now, as far as its fastest updates tell.
    pub fn now(&self, at: Instant) -> Option<Moment> {
        let (start, first) = self.start?;
        let ms = at.saturating_duration_since(start).as_secs_f64() * 1000.0 - self.offset;
        let whole = ms.floor();
        Some(Moment {
            ms: first.wrapping_add(whole as i64 as u32),
            part: (ms - whole) as f32,
        })
    }
    /// How far in the past things are shown, milliseconds.
    pub fn delay(&self) -> f32 {
        self.delay
    }
    /// The server time of the newest update.
    pub fn latest(&self) -> u32 {
        self.latest
    }
}

/// The movement of one player or entity.
#[derive(Default)]
pub struct Track {
    samples: VecDeque<(u32, Pose)>,
    /// Usual time between updates; 0 = not known yet.
    spacing: f32,
    /// How far in the past it is shown.
    delay: f32,
    /// What was shown last and, if that was a guess, its speed (per second).
    shown: Option<(Instant, Pose, Option<[f32; 3]>)>,
    /// Error left from a guess.
    error: [f32; 3],
}
impl Track {
    /// It was at `pose` at server time `ms`. The same time again replaces it.
    pub fn push(&mut self, ms: u32, pose: Pose) {
        if let Some((last, before)) = self.samples.back_mut() {
            if *last == ms {
                *before = pose;
                return;
            }
            if !crate::replication::later(ms, *last) {
                return;
            }
            let gap = ms.wrapping_sub(*last) as f32;
            let before = *before;
            if gap > STILL {
                self.samples
                    .push_back((ms.wrapping_sub(TICK as u32), before));
            } else if self.spacing == 0.0 {
                self.spacing = gap;
            } else {
                self.spacing += (gap - self.spacing) * 0.2;
            }
            if apart(&before, &pose) {
                self.samples.clear();
                self.error = [0.0; 3];
                self.shown = None;
            }
        }
        self.samples.push_back((ms, pose));
        while self.samples.len() > SAMPLES {
            self.samples.pop_front();
        }
    }
    /// Where to show it at `at`.
    pub fn at(&mut self, clock: &Clock, at: Instant) -> Option<Pose> {
        let newest = *self.samples.back()?;
        let spacing = self.spacing.max(TICK);
        let wanted = clock.delay() + spacing - TICK;
        self.delay = match self.shown {
            // Time never runs backwards on the screen, nor visibly slower.
            Some((last, ..)) => {
                let most = at.saturating_duration_since(last).as_secs_f32() * 100.0;
                self.delay + (wanted - self.delay).clamp(-most, most)
            }
            None => wanted,
        };
        let moment = clock.now(at)?.earlier(self.delay);
        while self.samples.len() > 2 && moment.since(self.samples[1].0) >= 0.0 {
            self.samples.pop_front();
        }
        let after = moment.since(newest.0);
        let mut guess = None;
        let mut pose = if after < 0.0 && self.samples.len() > 1 {
            let (from, to) = (self.samples[0], self.samples[1]);
            let span = to.0.wrapping_sub(from.0) as f32;
            blend(
                &from.1,
                &to.1,
                (moment.since(from.0) / span).clamp(0.0, 1.0),
            )
        } else {
            // Newer updates that do not mention it say that it rests.
            let silent = clock.latest().wrapping_sub(newest.0) as f32;
            match self.samples.iter().rev().nth(1) {
                Some((ms, before)) if after > 0.0 && silent < spacing * 0.8 => {
                    let span = (newest.0.wrapping_sub(*ms) as f32).max(1.0);
                    guess = Some(std::array::from_fn(|i| {
                        let step = newest.1.position[i] - before.position[i];
                        if after < CARRY {
                            step / span * 1000.0
                        } else {
                            0.0
                        }
                    }));
                    carry(before, &newest.1, after.min(CARRY) / span)
                }
                _ => newest.1,
            }
        };
        if let Some((last, shown, guessed)) = self.shown {
            let passed = at.saturating_duration_since(last).as_secs_f32();
            if let (Some(speed), None) = (guessed, guess) {
                // How far the guess would be off by now.
                let gap: [f32; 3] = std::array::from_fn(|i| {
                    shown.position[i] + speed[i] * passed - pose.position[i]
                });
                let near = gap.iter().all(|v| v.abs() < BLEND);
                self.error = if near { gap } else { [0.0; 3] };
            }
            let fade = (-10.0 * passed).exp();
            self.error = self
                .error
                .map(|v| if v.abs() < 0.001 { 0.0 } else { v * fade });
        }
        if guess.is_none() {
            shift(&mut pose, self.error);
        }
        self.shown = Some((at, pose, guess));
        Some(pose)
    }
}

fn shift(pose: &mut Pose, by: [f32; 3]) {
    let add = |p: &mut [f32; 3]| p.iter_mut().zip(by).for_each(|(p, b)| *p += b);
    // Their car too, unless they left it somewhere.
    if let Some(car) = &mut pose.vehicle {
        if distance(car.position, pose.position) < 0.5 {
            add(&mut car.position);
        }
    }
    add(&mut pose.position);
}
/// Too different to blend: a teleport, a door, getting into a car.
fn apart(a: &Pose, b: &Pose) -> bool {
    a.interior != b.interior
        || a.driving != b.driving
        || a.ride != b.ride
        || distance(a.position, b.position) > JUMP
}
fn distance(a: [f32; 3], b: [f32; 3]) -> f32 {
    let squares = a.iter().zip(b).map(|(a, b)| (a - b).powi(2));
    squares.sum::<f32>().sqrt()
}
fn mix(a: f32, b: f32, t: f32) -> f32 {
    a + (b - a) * t
}
/// The short way round.
fn turn(a: f32, b: f32, t: f32) -> f32 {
    let delta = b - a;
    a + delta.sin().atan2(delta.cos()) * t
}
/// Between two updates (`t` over 1 is after the second). What cannot be
/// blended comes from the later one.
fn blend(a: &Pose, b: &Pose, t: f32) -> Pose {
    let point = |a: [f32; 3], b: [f32; 3]| std::array::from_fn(|i| mix(a[i], b[i], t));
    Pose {
        position: point(a.position, b.position),
        yaw: turn(a.yaw, b.yaw, t),
        pitch: turn(a.pitch, b.pitch, t),
        roll: turn(a.roll, b.roll, t),
        vehicle: match (a.vehicle, b.vehicle) {
            (Some(a), Some(b))
                if a.interior == b.interior && distance(a.position, b.position) <= JUMP =>
            {
                Some(VehiclePose {
                    position: point(a.position, b.position),
                    yaw: turn(a.yaw, b.yaw, t),
                    pitch: turn(a.pitch, b.pitch, t),
                    roll: turn(a.roll, b.roll, t),
                    ..b
                })
            }
            (_, car) => car,
        },
        ..*b
    }
}
/// `ahead` steps on from `b`, as it went from `a` to `b`.
fn carry(a: &Pose, b: &Pose, ahead: f32) -> Pose {
    let moved = blend(a, b, 1.0 + ahead);
    Pose {
        position: moved.position,
        // Extrapolate the car's orientation as well as its position. Keeping
        // the last yaw/pitch/roll during a short packet gap makes turns visibly
        // stutter even when the translational prediction is smooth.
        vehicle: moved.vehicle,
        ..*b
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn short_packet_gap_carries_vehicle_position_and_rotation() {
        let a = Pose {
            vehicle: Some(VehiclePose {
                position: [0.0, 0.0, 0.0],
                yaw: 0.0,
                pitch: 0.0,
                roll: 0.0,
                speed: 10.0,
                interior: 0,
            }),
            ..Pose::default()
        };
        let b = Pose {
            vehicle: Some(VehiclePose {
                position: [1.0, 0.0, 0.0],
                yaw: 0.5,
                pitch: 0.1,
                roll: -0.1,
                speed: 10.0,
                interior: 0,
            }),
            ..Pose::default()
        };

        let predicted = carry(&a, &b, 0.5).vehicle.unwrap();
        assert!((predicted.position[0] - 1.5).abs() < 0.001);
        assert!((predicted.yaw - 0.75).abs() < 0.001);
        assert!((predicted.pitch - 0.15).abs() < 0.001);
        assert!((predicted.roll + 0.15).abs() < 0.001);
    }

    fn pose(x: f32) -> Pose {
        Pose {
            position: [x, 0.0, 0.0],
            ..Pose::default()
        }
    }
    /// Shows something moving at `speed` m/s until `stop` seconds on a
    /// 60 Hz screen, over a line that delays each update by `delay(n)` ms
    /// (`None` loses it). Returns (seconds, shown x) per frame.
    fn watch(
        speed: f32,
        stop: f32,
        every: u32,
        delay: impl Fn(u32) -> Option<u32>,
    ) -> Vec<(f32, f32)> {
        let zero = Instant::now();
        // Close to where the server's clock wraps around.
        let base = u32::MAX - 2_000;
        let mut arrivals: Vec<(u32, u32, Option<f32>)> = Vec::new();
        let mut last = f32::NAN;
        for n in 0..120 {
            let ms = n * 50;
            let x = speed * (ms as f32 / 1000.0).min(stop);
            let Some(delay) = delay(n) else { continue };
            // Only changes are sent, and distant things less often.
            let send = x != last && n % every == 0;
            if send {
                last = x;
            }
            arrivals.push((ms + delay, ms, send.then_some(x)));
        }
        arrivals.sort_by_key(|a| a.0);
        let mut arrivals = arrivals.into_iter().peekable();
        let (mut clock, mut track, mut frames) = (Clock::default(), Track::default(), Vec::new());
        for frame in 0..330 {
            let ms = frame as f32 * 1000.0 / 60.0;
            let at = zero + Duration::from_secs_f32(ms / 1000.0);
            while let Some((came, sent, x)) = arrivals.next_if(|a| a.0 as f32 <= ms) {
                let came = zero + Duration::from_millis(came.into());
                clock.observe(base.wrapping_add(sent), came);
                if let Some(x) = x {
                    track.push(base.wrapping_add(sent), pose(x));
                }
            }
            if let Some(pose) = track.at(&clock, at) {
                frames.push((ms / 1000.0, pose.position[0]));
            }
        }
        frames
    }
    /// The largest and smallest speed on the screen after the first second.
    fn speeds(frames: &[(f32, f32)], from: f32, to: f32) -> (f32, f32) {
        let mut range = (f32::INFINITY, f32::NEG_INFINITY);
        for pair in frames.windows(2).filter(|p| (from..to).contains(&p[0].0)) {
            let speed = (pair[1].1 - pair[0].1) / (pair[1].0 - pair[0].0);
            range = (range.0.min(speed), range.1.max(speed));
        }
        range
    }

    #[test]
    fn movement_is_even_on_a_good_and_on_a_shaky_line() {
        let good = watch(20.0, 99.0, 1, |_| Some(30));
        let (min, max) = speeds(&good, 1.0, 5.0);
        assert!(min > 18.0 && max < 22.0, "{min} {max} {}", line!());
        // The delay is small: under 0.15 s behind.
        let (at, x) = good[240];
        assert!(at * 20.0 - x < 3.0, "{x} at {at}");
        // 0-60 ms of jitter and every tenth update lost.
        let jitter = |n: u32| (n % 10 != 7).then_some(40 + (n * 37) % 60);
        let (min, max) = speeds(&watch(20.0, 99.0, 1, jitter), 1.5, 5.0);
        assert!(min > 8.0 && max < 34.0, "{min} {max} {}", line!());
        // Far away, four times fewer updates.
        let (min, max) = speeds(&watch(20.0, 99.0, 4, |_| Some(30)), 2.0, 5.0);
        assert!(min > 14.0 && max < 26.0, "{min} {max} {}", line!());
    }
    #[test]
    fn stopping_does_not_overshoot() {
        let frames = watch(20.0, 2.0, 1, |_| Some(30));
        let furthest = frames.iter().map(|f| f.1).fold(0.0, f32::max);
        assert!(furthest <= 40.01, "{furthest}");
        assert_eq!(frames.last().unwrap().1, 40.0);
    }
    #[test]
    fn a_short_silence_is_carried_over_without_a_jump() {
        // Nothing for 200 ms, then everything new again.
        let frames = watch(20.0, 99.0, 1, |n| (!(50..54).contains(&n)).then_some(30));
        let (min, max) = speeds(&frames, 1.5, 5.0);
        assert!(min > 5.0 && max < 45.0, "{min} {max} {}", line!());
    }
    #[test]
    fn starting_again_after_standing_still_is_not_slow_motion() {
        let (mut clock, mut track) = (Clock::default(), Track::default());
        let zero = Instant::now();
        let at = |ms: u64| zero + Duration::from_millis(ms);
        track.push(0, pose(0.0));
        for ms in (0..=5_000).step_by(50) {
            clock.observe(ms, at(ms.into()));
        }
        track.push(5_000, pose(1.0));
        clock.observe(5_050, at(5_050));
        // Shown half way through the last tick, not the last 5 seconds.
        assert_eq!(track.at(&clock, at(4_900)).unwrap().position[0], 0.0);
        assert_eq!(track.at(&clock, at(5_100)).unwrap().position[0], 1.0);
    }
    #[test]
    fn teleports_and_doors_are_immediate_and_angles_take_the_short_way() {
        let (mut clock, mut track) = (Clock::default(), Track::default());
        let zero = Instant::now();
        clock.observe(0, zero);
        track.push(0, pose(0.0));
        clock.observe(50, zero + Duration::from_millis(50));
        track.push(50, pose(500.0));
        let shown = track.at(&clock, zero + Duration::from_millis(50)).unwrap();
        assert_eq!(shown.position[0], 500.0);
        let half = blend(
            &Pose {
                yaw: 3.1,
                ..pose(0.0)
            },
            &Pose {
                yaw: -3.1,
                ..pose(1.0)
            },
            0.5,
        );
        assert!(half.yaw.cos() < -0.99, "{}", half.yaw);
        assert_eq!(half.position[0], 0.5);
    }
}
