//! Server-side movement check: notices players who move faster than the
//! game allows for longer than a moment (speed hacks).
//!
//! It only looks at sustained horizontal speed over a few seconds. Single
//! big jumps are treated as teleports (interior doors, respawns, server and
//! script teleports all move players instantly) and start a new window, so
//! normal play never trips it. Falling is ignored because only horizontal
//! movement counts.
use crate::Pose;
use std::{
    collections::VecDeque,
    time::{Duration, Instant},
};

/// Fastest sustained speed on foot, m/s (sprinting is about 7).
pub const MAX_ON_FOOT: f32 = 25.0;
/// Fastest sustained speed in a vehicle, m/s (about 400 km/h).
pub const MAX_DRIVING: f32 = 110.0;
/// A step longer than this is a teleport, not movement.
const JUMP: f32 = 60.0;
const WINDOW: Duration = Duration::from_secs(3);
/// The window must cover this long before it judges, so one late packet
/// with a burst of movement does not count.
const MIN_SPAN: Duration = Duration::from_secs(2);

#[derive(Default)]
pub struct Tracker {
    samples: VecDeque<(Instant, [f32; 2], bool)>,
    interior: u8,
}

/// A player moving too fast: their sustained speed and the limit, m/s.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Strike {
    pub speed: f32,
    pub limit: f32,
}

impl Tracker {
    pub fn observe(&mut self, now: Instant, pose: &Pose) -> Option<Strike> {
        let driving = pose.driving && pose.vehicle.is_some();
        let p = match (driving, pose.vehicle) {
            (true, Some(car)) => car.position,
            _ => pose.position,
        };
        // Render space: Y is up, X and Z are the ground plane.
        let point = [p[0], p[2]];
        if pose.interior != self.interior {
            self.interior = pose.interior;
            self.samples.clear();
        }
        if let Some((_, last, _)) = self.samples.back() {
            if distance(*last, point) > JUMP {
                self.samples.clear();
            }
        }
        self.samples.push_back((now, point, driving));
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
        let travelled: f32 = self
            .samples
            .iter()
            .zip(self.samples.iter().skip(1))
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
            self.samples.clear();
            return Some(Strike { speed, limit });
        }
        None
    }
}

fn distance(a: [f32; 2], b: [f32; 2]) -> f32 {
    ((a[0] - b[0]).powi(2) + (a[1] - b[1]).powi(2)).sqrt()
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
            strike = strike.or(tracker.observe(start + Duration::from_secs_f32(t), &pose));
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

        // Teleports (big single jumps) and interior changes are not speed.
        let mut tracker = Tracker::default();
        for i in 0..100 {
            let pose = Pose {
                position: [i as f32 * 500.0, 0.0, 0.0],
                ..Pose::default()
            };
            let at = now + Duration::from_millis(i * 50);
            assert_eq!(tracker.observe(at, &pose), None);
        }
        // Falling straight down fast counts for nothing.
        let mut tracker = Tracker::default();
        for i in 0..100 {
            let pose = Pose {
                position: [0.0, 500.0 - i as f32 * 3.0, 0.0],
                ..Pose::default()
            };
            assert_eq!(
                tracker.observe(now + Duration::from_millis(i * 50), &pose),
                None
            );
        }
    }
}
