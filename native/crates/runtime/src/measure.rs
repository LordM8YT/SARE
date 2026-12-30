//! `--smoke-views FILE --measure FRAMES`: how much work each view is, as one
//! line of JSON. `--company CARS,PEOPLE` puts that many in front of the
//! camera first, as on a busy server.
use crate::{gpu_times, State};
use glam::Vec3;
use sa_net::{appearance::Appearance, Peer, Pose, VehiclePose};
use std::time::Instant;

#[derive(Clone, Copy, Default)]
pub struct Plan {
    /// Frames to measure per view; 0 for none.
    pub frames: usize,
    cars: u32,
    people: u32,
}
impl Plan {
    pub fn from_args(args: &[String]) -> Self {
        let after = |name| args.windows(2).find(|w| w[0] == name).map(|w| &w[1]);
        let company = after("--company").map(|text| {
            let (cars, people) = text.split_once(',').expect("--company CARS,PEOPLE");
            [cars, people].map(|n| n.parse().expect("--company CARS,PEOPLE"))
        });
        let [cars, people] = company.unwrap_or_default();
        Self {
            frames: after("--measure").map_or(0, |n| n.parse().expect("--measure FRAMES")),
            cars,
            people,
        }
    }
}

/// What the frames of one view took.
#[derive(Default)]
pub struct Tally {
    frames: Vec<f64>,
    cpu: f64,
    gpu: Vec<gpu_times::Sample>,
}

impl State {
    /// Cars on both sides of the way the camera looks and people between them,
    /// the same ones every time, some of them behind it.
    pub(super) fn bring_company(&mut self, plan: Plan, eye: Vec3, target: Vec3) {
        self.remote_actors.clear();
        self.company = plan.cars + plan.people > 0;
        let ahead = (target - eye).with_y(0.0).normalize_or(Vec3::Z);
        let side = Vec3::new(-ahead.z, 0.0, ahead.x);
        let cars = self.car_catalog.len().max(1);
        for i in 0..plan.cars + plan.people {
            let person = i >= plan.cars;
            let n = if person { i - plan.cars } else { i };
            let left = if n.is_multiple_of(2) { -1.0 } else { 1.0 };
            let (far, wide) = if person {
                (n as f32 * 2.0 - 6.0, 1.0 + (n % 5) as f32 * 0.7)
            } else {
                (n as f32 * 4.0 - 8.0, 5.0)
            };
            let mut at = eye + ahead * far + side * wide * left;
            let ground = self
                .collision
                .as_ref()
                .and_then(|w| w.ground_below(at, eye.y));
            at.y = ground.unwrap_or(eye.y - 1.7);
            let yaw = ahead.x.atan2(ahead.z) + n as f32 * 0.4 * f32::from(u8::from(person));
            let id = 1000 + i;
            let mut pose = Pose {
                position: at.to_array(),
                yaw,
                ..Default::default()
            };
            if !person {
                pose.car_model = (n as usize % cars) as u16;
                pose.driving = true;
                pose.vehicle = Some(VehiclePose {
                    position: at.to_array(),
                    yaw,
                    ..Default::default()
                });
                self.ensure_car_loaded(usize::from(pose.car_model));
            }
            let look = Appearance {
                body: (n % 2) as u8,
                outfit: (n % 4) as u8,
                ..Default::default()
            };
            self.pack.looks.insert(id, look);
            let peer = Peer {
                id,
                name: String::new(),
                pose,
            };
            if let Some(actor) = self.make_remote(&peer) {
                self.remote_actors.push(actor);
            }
        }
    }
    /// Note what the frame just drawn took.
    pub(super) fn measure_frame(&mut self, tally: &mut Tally, started: Instant) {
        let _ = self.device.poll(wgpu::PollType::wait_indefinitely());
        tally.frames.push(started.elapsed().as_secs_f64() * 1000.0);
        tally.cpu += self.metrics.update_ms;
        if let Some(times) = &mut self.gpu_times {
            times.read();
            tally.gpu.extend(times.last.take());
        }
    }
}
impl Tally {
    /// Middle values, as a busy computer makes single frames slow.
    pub fn line(mut self, view: &str, draws: [usize; 2]) -> String {
        let middle = |values: &mut Vec<f64>| {
            values.sort_by(f64::total_cmp);
            values.get(values.len() / 2).copied().unwrap_or(0.0)
        };
        let cpu = self.cpu / self.frames.len().max(1) as f64;
        let mut out = serde_json::json!({
            "view": view, "frame_ms": middle(&mut self.frames), "update_ms": cpu,
            "draws": { "shadows": draws[0], "world": draws[1] },
        });
        // Not every frame draws the far shadows, so the shadows get their mean.
        let mean = |of: &dyn Fn(&gpu_times::Sample) -> f64| {
            self.gpu.iter().map(of).sum::<f64>() / self.gpu.len().max(1) as f64
        };
        for (i, part) in gpu_times::PARTS.iter().enumerate() {
            let mut all: Vec<f64> = self.gpu.iter().map(|s| s.ms[i].into()).collect();
            let ms = if i == 0 {
                mean(&|s| s.ms[0].into())
            } else {
                middle(&mut all)
            };
            out["gpu_ms"][part] = ms.into();
        }
        for (i, part) in gpu_times::PARTS[..2].iter().enumerate() {
            for (j, what) in ["corners", "triangles", "pixels"].iter().enumerate() {
                out[*what][part] = (mean(&|s| s.counts[i][j] as f64) as u64).into();
            }
        }
        out.to_string()
    }
}
