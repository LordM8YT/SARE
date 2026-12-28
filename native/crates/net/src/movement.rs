//! Server-side movement check: notices players who move faster than the
//! game allows for longer than a moment (speed hacks).
//!
//! It looks at sustained horizontal speed over a few seconds, and at single
//! big jumps (teleports). A jump is fine when the server moved the player
//! (`SetEntityCoords` approves it), on an interior change and in the first
//! seconds after joining; any other jump is reported as a possible teleport
//! hack. A short jump that is fine does not count as speed either.
//! Falling is ignored because only horizontal movement counts.
use crate::Pose;
use std::{
    collections::VecDeque,
    time::{Duration, Instant},
};

/// Fastest sustained speed on foot, m/s (sprinting is about 7).
pub const MAX_ON_FOOT: f32 = 25.0;
/// Fastest sustained speed in a vehicle, m/s (about 400 km/h).
pub const MAX_DRIVING: f32 = 110.0;
/// A step longer than this (plus what a car covers in the time since the
/// last update) is a teleport, not movement.
const JUMP: f32 = 60.0;
/// A step this much longer than the player can move in the time since the
/// last update is a jump too: being placed, if the server knows about it.
const SHORT_JUMP: f32 = 5.0;
/// How many of those in one window are being placed; more is running.
const PLACED: usize = 3;
/// Joining players are placed by the world or spawn scripts at first.
const JOIN_GRACE: Duration = Duration::from_secs(20);
const WINDOW: Duration = Duration::from_secs(3);
/// The window must cover this long before it judges, so one late packet
/// with a burst of movement does not count.
const MIN_SPAN: Duration = Duration::from_secs(2);

#[derive(Default)]
pub struct Tracker {
    /// When, where, driving, and whether the player was placed there.
    samples: VecDeque<(Instant, [f32; 3], bool, bool)>,
    interior: u8,
    joined: Option<Instant>,
}

/// A player moving too fast: their sustained speed and the limit, m/s.
/// For a teleport, `speed` is the jump in metres and `limit` the longest
/// step allowed then.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Strike {
    pub speed: f32,
    pub limit: f32,
    pub teleport: bool,
    /// Where the player was before it (runtime coordinates).
    pub from: [f32; 3],
}

impl Tracker {
    /// `approved`: whether the server moved this player just now.
    pub fn observe(
        &mut self,
        now: Instant,
        pose: &Pose,
        approved: impl FnOnce() -> bool,
    ) -> Option<Strike> {
        // Still loading: the clock starts when the game has a place for them.
        if self.joined.is_none() && *pose == Pose::default() {
            return None;
        }
        let joined = *self.joined.get_or_insert(now);
        let driving = pose.driving && pose.vehicle.is_some();
        let point = match (driving, pose.vehicle) {
            (true, Some(car)) => car.position,
            _ => pose.position,
        };
        if pose.interior != self.interior {
            self.interior = pose.interior;
            self.samples.clear();
        }
        let mut placed = false;
        if let Some((at, last, ..)) = self.samples.back() {
            let jump = distance(*last, point);
            let since = now.duration_since(*at).as_secs_f32();
            let allowed = JUMP + MAX_DRIVING * since;
            let pace = if driving { MAX_DRIVING } else { MAX_ON_FOOT };
            placed = jump > SHORT_JUMP + pace * since
                && (now.duration_since(joined) <= JOIN_GRACE || approved());
            let from = *last;
            if jump > JUMP {
                self.samples.clear();
            }
            if jump > allowed && !placed {
                self.samples.push_back((now, point, driving, placed));
                return Some(Strike {
                    speed: jump,
                    limit: allowed,
                    teleport: true,
                    from,
                });
            }
        }
        self.samples.push_back((now, point, driving, placed));
        while self
            .samples
            .front()
            .is_some_and(|(at, ..)| now.duration_since(*at) > WINDOW)
        {
            self.samples.pop_front();
        }
        let first = self.samples.front()?.0;
        let span = now.duration_since(first);
        if span < MIN_SPAN {
            return None;
        }
        let mut free = PLACED;
        let travelled: f32 = self
            .samples
            .iter()
            .zip(self.samples.iter().skip(1))
            .filter(|(_, b)| {
                let skip = b.3 && free > 0;
                free -= usize::from(skip);
                !skip
            })
            .map(|(a, b)| distance(a.1, b.1))
            .sum();
        let speed = travelled / span.as_secs_f32();
        let limit = if self.samples.iter().any(|s| s.2) {
            MAX_DRIVING
        } else {
            MAX_ON_FOOT
        };
        if speed > limit {
            // One strike per window.
            let from = self.samples.front()?.1;
            self.samples.clear();
            return Some(Strike {
                speed,
                limit,
                teleport: false,
                from,
            });
        }
        None
    }
    /// The server put the player back here: judge from this place on.
    pub fn back_to(&mut self, now: Instant, position: [f32; 3], driving: bool) {
        self.samples.clear();
        self.samples.push_back((now, position, driving, false));
    }
}

/// On the ground plane: Y is up.
fn distance(a: [f32; 3], b: [f32; 3]) -> f32 {
    ((a[0] - b[0]).powi(2) + (a[2] - b[2]).powi(2)).sqrt()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::VehiclePose;

    fn walk(
        tracker: &mut Tracker,
        start: Instant,
        speed: f32,
        seconds: f32,
        driving: bool,
    ) -> Option<Strike> {
        let mut strike = None;
        let steps = (seconds * 20.0) as usize;
        for i in 0..=steps {
            let t = i as f32 / 20.0;
            let x = speed * t;
            let mut pose = Pose {
                position: [x, 0.0, 0.0],
                ..Pose::default()
            };
            if driving {
                pose.driving = true;
                pose.vehicle = Some(VehiclePose {
                    position: [x, 0.0, 0.0],
                    ..VehiclePose::default()
                });
            }
            strike =
                strike.or(tracker.observe(start + Duration::from_secs_f32(t), &pose, || false));
        }
        strike
    }

    #[test]
    fn sustained_speed_is_caught_and_normal_play_is_not() {
        let now = Instant::now();
        // Sprinting and fast driving are fine.
        assert_eq!(walk(&mut Tracker::default(), now, 8.0, 10.0, false), None);
        assert_eq!(walk(&mut Tracker::default(), now, 70.0, 10.0, true), None);
        // Running at 60 m/s on foot, or 200 m/s in a car, is not.
        let strike = walk(&mut Tracker::default(), now, 60.0, 5.0, false).unwrap();
        assert!(
            strike.speed > 55.0 && strike.limit == MAX_ON_FOOT,
            "{strike:?}"
        );
        assert!(walk(&mut Tracker::default(), now, 200.0, 5.0, true).is_some());

        // Big jumps right after joining (spawn placement) are not speed.
        let mut tracker = Tracker::default();
        for i in 0..100 {
            let pose = Pose {
                position: [i as f32 * 500.0, 0.0, 0.0],
                ..Pose::default()
            };
            let at = now + Duration::from_millis(i * 50);
            assert_eq!(tracker.observe(at, &pose, || false), None);
        }
        // Neither is a short one: put down 56 m away, then standing still.
        let stand = |tracker: &mut Tracker, x: f32, from: f32, seconds: f32, approved: bool| {
            (0..(seconds * 20.0) as u32).find_map(|i| {
                let pose = Pose {
                    position: [x, 0.0, 1.0],
                    ..Pose::default()
                };
                let at = now + Duration::from_secs_f32(from + i as f32 / 20.0);
                tracker.observe(at, &pose, || approved)
            })
        };
        let mut tracker = Tracker::default();
        assert_eq!(stand(&mut tracker, 0.0, 0.0, 1.0, false), None);
        assert_eq!(stand(&mut tracker, 56.0, 1.0, 29.0, false), None);
        // Later on the server has to have done it.
        assert_eq!(stand(&mut tracker, 112.0, 30.0, 5.0, true), None);
        // Nor does running at 100 m/s right after joining on a slow line,
        // where every step looks like being placed.
        let mut tracker = Tracker::default();
        let run = |i: u32| {
            let pose = Pose {
                position: [i as f32 * 10.0, 0.0, 1.0],
                ..Pose::default()
            };
            tracker.observe(now + Duration::from_millis(100) * i, &pose, || false)
        };
        let strike = (0..60).find_map(run).expect("a speed hack");
        assert!(strike.speed > 80.0, "{strike:?}");
        let mut tracker = Tracker::default();
        assert_eq!(stand(&mut tracker, 112.0, 0.0, 35.0, false), None);
        // Hopping 20 m twice a second is speed.
        let hop = |i| {
            stand(
                &mut tracker,
                112.0 + 20.0 * i as f32,
                35.0 + i as f32 / 2.0,
                0.5,
                false,
            )
        };
        let strike = (1..10).find_map(hop).unwrap();
        assert!(!strike.teleport && strike.speed > MAX_ON_FOOT, "{strike:?}");
        // A minute of loading does not use up the time to be placed.
        let mut tracker = Tracker::default();
        for i in 0..60 {
            let at = now + Duration::from_secs(i);
            assert_eq!(tracker.observe(at, &Pose::default(), || false), None);
        }
        assert_eq!(stand(&mut tracker, 10.0, 60.0, 1.0, false), None);
        assert_eq!(stand(&mut tracker, 900.0, 61.0, 5.0, false), None);
        // Falling straight down fast counts for nothing.
        let mut tracker = Tracker::default();
        for i in 0..100 {
            let pose = Pose {
                position: [0.0, 500.0 - i as f32 * 3.0, 0.0],
                ..Pose::default()
            };
            assert_eq!(
                tracker.observe(now + Duration::from_millis(i * 50), &pose, || false),
                None
            );
        }
    }

    #[test]
    fn teleports_are_caught_unless_the_server_moved_the_player() {
        let start = Instant::now();
        let mut tracker = Tracker::default();
        let at = |s: f32| start + Duration::from_secs_f32(s);
        let pose = |x: f32, interior: u8| Pose {
            position: [x, 1.0, 0.0],
            interior,
            ..Pose::default()
        };
        assert_eq!(tracker.observe(at(0.0), &pose(0.0, 0), || false), None);
        // Walking normally after the join grace.
        assert_eq!(tracker.observe(at(30.0), &pose(5.0, 0), || false), None);
        // A server teleport (SetEntityCoords) is approved.
        assert_eq!(tracker.observe(at(30.1), &pose(2000.0, 0), || true), None);
        // An interior door moves the player too.
        assert_eq!(tracker.observe(at(30.2), &pose(-900.0, 3), || false), None);
        // A jump nobody allowed is a teleport hack.
        let strike = tracker
            .observe(at(30.3), &pose(1500.0, 3), || false)
            .unwrap();
        assert!(strike.teleport && strike.speed > 2000.0, "{strike:?}");
        // A long pause in a fast car is not: the allowance grows with time.
        assert_eq!(tracker.observe(at(33.3), &pose(1800.0, 3), || false), None);
    }
}
