//! Cars that move and break as in SA: wheels roll and steer, doors swing
//! open for whoever climbs in or out, crashes dent the panels that hit and
//! cost health, bullets hurt, a car below a quarter health catches fire and
//! blows up, and an explosion hurts everyone and every car around it.
//!
//! The graphics card moves a car's vertices; each part has its own place, so
//! turning a few wheels and doors costs next to nothing, even on weak PCs.
use super::car_contacts::Footprint;
use super::{GpuBatch, State};
use glam::{Affine3A, Quat, Vec3};
use sa_scene::vehicle::Look;
use wgpu::util::DeviceExt;

/// How far an explosion reaches, in metres.
const BLAST_RADIUS: f32 = 9.0;
/// Harm at the centre of an explosion to people and to other cars; it
/// falls off to nothing at the edge.
const BLAST_PEOPLE: f32 = 250.0;
const BLAST_CARS: f32 = 600.0;
/// Seconds an explosion's flash lasts.
const FLASH_SECONDS: f32 = 1.2;
/// Seconds a wreck keeps burning after it blew up.
const WRECK_FIRE_SECONDS: f32 = 10.0;
/// Fire and flash sprites drawn at most; the furthest are left out.
const FIRE_GLOWS: usize = 40;
pub const FIRE_VERTICES: usize = FIRE_GLOWS * 6;
const CORNERS: [[f32; 2]; 6] = [
    [-1.0, -1.0],
    [1.0, -1.0],
    [1.0, 1.0],
    [-1.0, -1.0],
    [1.0, 1.0],
    [-1.0, 1.0],
];

/// Where a car's batch is drawn and how: three rows that move its vertices
/// into the world, then how bright it is and its paint (0 for its own). The
/// shader does the moving, so that a detailed car costs no more than a box.
pub type Place = [f32; 16];

/// Things that stand where their vertices are.
#[rustfmt::skip]
pub const STILL: Place = [
    1.0, 0.0, 0.0, 0.0,
    0.0, 1.0, 0.0, 0.0,
    0.0, 0.0, 1.0, 0.0,
    1.0, 0.0, 0.0, 0.0,
];

/// The second vertex buffer of every pipeline that draws `sa_scene::Vertex`.
pub fn place_layout() -> wgpu::VertexBufferLayout<'static> {
    const ROWS: [wgpu::VertexAttribute; 4] =
        wgpu::vertex_attr_array![3=>Float32x4,4=>Float32x4,5=>Float32x4,6=>Float32x4];
    wgpu::VertexBufferLayout {
        array_stride: std::mem::size_of::<Place>() as u64,
        step_mode: wgpu::VertexStepMode::Instance,
        attributes: &ROWS,
    }
}

pub fn place_buffer(device: &wgpu::Device) -> wgpu::Buffer {
    device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
        label: Some("place"),
        contents: bytemuck::cast_slice(&STILL),
        usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
    })
}

/// Where one of a car's batches finds its [`Place`]: the parts that move
/// together have one between them.
#[derive(Clone)]
pub struct Placed {
    places: wgpu::Buffer,
    slot: u32,
}
const PLACE_BYTES: u64 = std::mem::size_of::<Place>() as u64;
impl Placed {
    pub fn slice(&self) -> wgpu::BufferSlice<'_> {
        let at = u64::from(self.slot) * PLACE_BYTES;
        self.places.slice(at..at + PLACE_BYTES)
    }
}

/// Let batches be moved as a whole by `place_car`.
pub fn movable(device: &wgpu::Device, batches: &mut [GpuBatch]) {
    let mut parts = Vec::new();
    let mut slots = Vec::new();
    for batch in batches.iter() {
        let part = (batch.piece, is_painted(batch));
        slots.push(parts.iter().position(|p| *p == part).unwrap_or(parts.len()));
        if slots.last() == Some(&parts.len()) {
            parts.push(part);
        }
    }
    let places = places(device, parts.len() as u64 * PLACE_BYTES);
    for (batch, slot) in batches.iter_mut().zip(slots) {
        batch.place = Some(Placed {
            places: places.clone(),
            slot: slot as u32,
        });
        batch.base = Vec::new();
    }
}
fn places(device: &wgpu::Device, size: u64) -> wgpu::Buffer {
    device.create_buffer(&wgpu::BufferDescriptor {
        label: Some("places"),
        size: size.max(PLACE_BYTES),
        usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
        mapped_at_creation: false,
    })
}
/// Let copies of a car stand somewhere else than the car.
pub fn move_apart(device: &wgpu::Device, copies: &mut [GpuBatch]) {
    let Some(size) = copies
        .iter()
        .find_map(|b| Some(b.place.as_ref()?.places.size()))
    else {
        return;
    };
    let own = places(device, size);
    for place in copies.iter_mut().filter_map(|b| b.place.as_mut()) {
        place.places = own.clone();
    }
}
fn is_painted(batch: &GpuBatch) -> bool {
    sa_scene::pack_vehicle::paint_default(&batch.texture_key).is_some()
}

/// Move a car's batches: its doors, wheels and panels for `look`, then the
/// whole car turned and moved into place, a pack vehicle's panels in `paint`.
/// Returns how many bytes that took.
pub fn place_car(
    queue: &wgpu::Queue,
    batches: &[GpuBatch],
    look: &Look,
    (rotation, offset): (Quat, Vec3),
    paint: Option<[u8; 3]>,
) -> u64 {
    let mut all: Vec<Option<Place>> = Vec::new();
    for batch in batches {
        let Some(placed) = &batch.place else { continue };
        let slot = placed.slot as usize;
        if all.len() <= slot {
            all.resize(slot + 1, None);
        }
        all[slot].get_or_insert_with(|| {
            let paint = paint.filter(|_| is_painted(batch));
            place(batch.piece, look, rotation, offset, paint)
        });
    }
    let bytes = all.len() as u64 * PLACE_BYTES;
    if let Some(placed) = batches.iter().find_map(|b| b.place.as_ref()) {
        let all: Vec<Place> = all.into_iter().map(|p| p.unwrap_or(STILL)).collect();
        queue.write_buffer(&placed.places, 0, bytemuck::cast_slice(&all));
    }
    bytes
}

fn place(
    piece: Option<sa_scene::vehicle::RigPiece>,
    look: &Look,
    rotation: Quat,
    offset: Vec3,
    paint: Option<[u8; 3]>,
) -> Place {
    let local = match piece {
        Some(piece) => piece.transform(look),
        None => Some(Affine3A::IDENTITY),
    };
    // Without one the other look of this part is drawn: fold this into a point.
    let nowhere = Affine3A::from_scale(Vec3::ZERO);
    let whole = Affine3A::from_rotation_translation(rotation, offset) * local.unwrap_or(nowhere);
    let [x, y, z] = glam::Mat3::from(whole.matrix3)
        .transpose()
        .to_cols_array_2d();
    let t = whole.translation;
    // A burnt-out shell is charred black.
    let bright = if look.burnt { 0.15 } else { 1.0 };
    let coat = paint.map_or(0.0, sa_scene::pack_vehicle::coat);
    [
        x[0], x[1], x[2], t.x, y[0], y[1], y[2], t.y, z[0], z[1], z[2], t.z, bright, coat, 0.0, 0.0,
    ]
}

/// Re-pose a named map-door batch around its world-space hinge.
pub fn pose_map_door(base: &[f32], pivot: Vec3, door: u8, amount: f32) -> Vec<f32> {
    let mut raw = base.to_vec();
    let side = if door.is_multiple_of(2) { -1.0 } else { 1.0 };
    let rotation =
        Quat::from_rotation_y(side * amount.clamp(0.0, 1.0) * sa_scene::vehicle::DOOR_SWING);
    for vertex in raw.as_chunks_mut::<9>().0 {
        let point = Vec3::new(vertex[0], vertex[1], vertex[2]);
        vertex[..3].copy_from_slice(&(rotation * (point - pivot) + pivot).to_array());
    }
    raw
}

/// A door swinging open and shut while someone climbs in or out.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct DoorSwing {
    /// 0 front left, 1 front right.
    pub door: usize,
    pub elapsed: f32,
    /// Seconds to swing fully open.
    pub opening: f32,
    /// When it starts to close, and when it is shut again.
    pub closing_at: f32,
    pub total: f32,
}

impl DoorSwing {
    /// Climbing in: open during the first clip, shut during the last.
    pub fn entering(door: usize, open: f32, climb: f32, shut: f32) -> Self {
        Self {
            door,
            elapsed: 0.0,
            opening: open,
            closing_at: open + climb,
            total: open + climb + shut,
        }
    }
    /// Climbing out: the door swings open at once, then shuts behind.
    pub fn leaving(door: usize, climb: f32, shut: f32) -> Self {
        Self {
            door,
            elapsed: 0.0,
            opening: 0.3,
            closing_at: climb,
            total: climb + shut,
        }
    }
    /// How far open the door is, 0 shut to 1 wide.
    pub fn open(&self) -> f32 {
        let opened = (self.elapsed / self.opening.max(0.05)).clamp(0.0, 1.0);
        let shut = ((self.elapsed - self.closing_at) / (self.total - self.closing_at).max(0.05))
            .clamp(0.0, 1.0);
        let amount = opened.min(1.0 - shut);
        // Ease in and out like a door on a hinge.
        amount * amount * (3.0 - 2.0 * amount)
    }
}

/// Which car a shot or a blast hit.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum CarRef {
    Own,
    /// A traffic car, by its id.
    Traffic(u64),
}

/// Where flames come out of a car: the engine under the bonnet.
fn engine(position: Vec3, yaw: f32, size: [f32; 3]) -> Vec3 {
    let forward = Vec3::new(yaw.sin(), 0.0, yaw.cos());
    position + forward * size[1] * 0.65 + Vec3::Y * size[2] * 0.6
}

impl State {
    /// The look of the player's car this frame, with the door anyone is
    /// climbing through.
    pub(super) fn own_car_look(&self) -> Option<Look> {
        let (car, _) = self.car.as_ref()?;
        let mut look = car.look();
        if let Some(swing) = &self.door_swing {
            look.doors[swing.door.min(3)] = swing.open();
        }
        Some(look)
    }

    /// The nearest car a shot from `origin` along unit `direction` hits
    /// within `range`, and how far along the ray.
    pub(super) fn first_car_hit(
        &self,
        origin: Vec3,
        direction: Vec3,
        range: f32,
    ) -> Option<(CarRef, f32)> {
        let own = self.car.as_ref().filter(|_| !self.driving).map(|(car, _)| {
            (
                CarRef::Own,
                Footprint::car(car.position - Vec3::Y * car.clearance, car.yaw, car.size),
            )
        });
        let traffic = self.traffic.cars.iter().map(|car| {
            (
                CarRef::Traffic(car.id),
                Footprint::car(car.position, car.yaw, car.size),
            )
        });
        own.into_iter()
            .chain(traffic)
            .filter_map(|(which, body)| {
                body.ray_hit(origin, direction, range)
                    .map(|distance| (which, distance))
            })
            .min_by(|a, b| a.1.total_cmp(&b.1))
    }

    /// Bullets or a blast take `amount` off a car's health.
    pub(super) fn hurt_car(&mut self, which: CarRef, amount: f32) {
        match which {
            CarRef::Own => {
                if let Some((car, _)) = &mut self.car {
                    car.damage.hurt(amount);
                }
            }
            CarRef::Traffic(id) => {
                if let Some(car) = self.traffic.cars.iter_mut().find(|car| car.id == id) {
                    car.damage.hurt(amount);
                    // A shot-at driver stops, like a knock.
                    car.knock(3.0, Vec3::ZERO);
                    let crime = if car.police.is_some() {
                        crate::wanted::Crime::HitPoliceCar
                    } else {
                        crate::wanted::Crime::DamageCar
                    };
                    let at = car.position;
                    self.report_crime(crime, at);
                }
            }
        }
    }

    /// Burn down cars on fire, blow up the ones with no health left and
    /// move doors along.
    pub(super) fn update_car_damage(&mut self, dt: f32) {
        if let Some(swing) = &mut self.door_swing {
            swing.elapsed += dt;
            if swing.elapsed >= swing.total {
                self.door_swing = None;
            }
        }
        let mut blasts = Vec::new();
        if let Some((car, _)) = &mut self.car {
            if car.damage.update(dt) {
                car.blast();
                blasts.push((car.position, CarRef::Own));
            }
        }
        let mut crimes = Vec::new();
        for car in &mut self.traffic.cars {
            if car.damage.update(dt) {
                blasts.push((car.position, CarRef::Traffic(car.id)));
                crimes.push((
                    if car.police.is_some() {
                        crate::wanted::Crime::BlowUpPolice
                    } else {
                        crate::wanted::Crime::BlowUpCar
                    },
                    car.position,
                ));
            }
        }
        for (at, source) in blasts {
            self.explode(at, source);
        }
        for (crime, at) in crimes {
            self.report_crime(crime, at);
        }
        for flash in &mut self.blast_flashes {
            flash.1 += dt;
        }
        self.blast_flashes.retain(|flash| flash.1 < FLASH_SECONDS);
        self.wreck_fire_seconds += dt;
    }

    /// A car blew up at `at`: people and cars around it are hurt, which can
    /// set off the next car, and whoever sat in it is thrown out.
    fn explode(&mut self, at: Vec3, source: CarRef) {
        self.blast_flashes.push((at, 0.0));
        self.crowd.blast(at, BLAST_RADIUS, BLAST_PEOPLE);
        let harm = |position: Vec3| {
            let distance = position.distance(at);
            (distance < BLAST_RADIUS).then_some(BLAST_CARS * (1.0 - distance / BLAST_RADIUS))
        };
        for car in &mut self.traffic.cars {
            if source == CarRef::Traffic(car.id) {
                continue;
            }
            if let Some(amount) = harm(car.position) {
                car.damage.hurt(amount);
            }
        }
        if source == CarRef::Own {
            if self.driving {
                self.bail_out();
            }
        } else if let Some((car, _)) = &mut self.car {
            if let Some(amount) = harm(car.position) {
                car.damage.hurt(amount);
                car.blast();
            }
        }
        if let (Some(audio), Some(sounds)) = (&mut self.audio, &self.gameplay_audio.sounds) {
            // The heaviest gunshot in the bank stands in for the blast.
            if let Some(sound) = sounds.gunshot("shotgun") {
                if let Err(error) = audio.play_spatial(sound, at.to_array()) {
                    eprintln!("Explosion sound unavailable: {error:#}");
                }
            }
        }
    }

    /// Thrown out of a car that blew up, or hauled out by the police.
    pub(super) fn bail_out(&mut self) {
        let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) else {
            return;
        };
        car.stop();
        if let Some(player) = car.exit_player(world) {
            self.position = player.eye();
            self.ped_yaw = car.yaw;
            self.ped_animator.reset();
            self.player = Some(player);
            self.driving = false;
            self.walking = true;
            self.entering_car = None;
            self.door_swing = None;
        }
    }

    /// Flames on burning cars and the flash of fresh explosions, as
    /// always-lit coronas. Returns the vertex count written to `out`.
    pub(super) fn fire_glows(&self, out: &mut [sa_scene::Vertex; FIRE_VERTICES]) -> u32 {
        let time = self.wreck_fire_seconds;
        let mut glows: Vec<(Vec3, f32, [f32; 4])> = Vec::new();
        let mut flame = |at: Vec3, seed: f32, strength: f32| {
            let flicker = 0.75
                + 0.25
                    * ((time * 13.0 + seed).sin() * 0.6 + (time * 23.0 + seed * 1.7).sin() * 0.4);
            glows.push((
                at + Vec3::Y * 0.1 * flicker,
                1.6 * flicker * strength,
                [1.0, 0.45, 0.1, 0.5],
            ));
        };
        if let Some((car, _)) = &self.car {
            let at = engine(car.position - Vec3::Y * car.clearance, car.yaw, car.size);
            if car.damage.burning() {
                flame(at, 0.0, 1.0);
            }
        }
        for car in &self.traffic.cars {
            let at = engine(car.position, car.yaw, car.size);
            if car.damage.burning() {
                flame(at, car.id as f32, 1.0);
            } else if car.damage.wrecked && car.burnt_for < WRECK_FIRE_SECONDS {
                flame(at, car.id as f32, 1.0 - car.burnt_for / WRECK_FIRE_SECONDS);
            }
        }
        glows.extend(self.light_bars(time));
        for (at, age) in &self.blast_flashes {
            let fade = 1.0 - age / FLASH_SECONDS;
            glows.push((
                *at + Vec3::Y,
                7.0 * (0.4 + 0.6 * fade),
                [2.4 * fade, 1.5 * fade, 0.5 * fade, 0.5],
            ));
        }
        glows.sort_by(|a, b| {
            a.0.distance_squared(self.position)
                .total_cmp(&b.0.distance_squared(self.position))
        });
        let mut count = 0;
        for (at, size, color) in glows.into_iter().take(FIRE_GLOWS) {
            for [x, y] in CORNERS {
                out[count] = sa_scene::Vertex {
                    position: at.to_array(),
                    uv: [x * size, y * size],
                    color,
                };
                count += 1;
            }
        }
        count as u32
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn map_door_rotates_around_its_hinge_and_preserves_material_data() {
        let base = vec![1.0, 0.0, 0.0, 0.25, 0.75, 1.0, 0.5, 0.25, 1.0];
        let posed = pose_map_door(&base, Vec3::ZERO, 0, 1.0);
        let point = Vec3::new(posed[0], posed[1], posed[2]);
        let expected = Quat::from_rotation_y(-sa_scene::vehicle::DOOR_SWING) * Vec3::X;
        assert!(point.abs_diff_eq(expected, 0.0001));
        assert_eq!(
            &posed[3..],
            &base[3..],
            "UV and vertex color stay unchanged"
        );
        let closed = pose_map_door(&base, Vec3::ZERO, 0, 0.0);
        assert_eq!(closed, base);
    }

    #[test]
    fn a_place_moves_a_point_like_the_car() {
        let (turn, at) = (Quat::from_rotation_y(0.7), Vec3::new(3.0, 1.0, -2.0));
        let look = Look {
            burnt: true,
            ..Default::default()
        };
        let place = place(None, &look, turn, at, Some([1, 2, 3]));
        let p = Vec3::new(0.5, 0.25, -1.5);
        let moved = [0, 4, 8].map(|i| Vec3::from_slice(&place[i..]).dot(p) + place[i + 3]);
        assert!(Vec3::from(moved).abs_diff_eq(turn * p + at, 1e-5));
        assert!(place[12] < 0.5 && place[13] < 0.0);
        let still = super::place(None, &Look::default(), Quat::IDENTITY, Vec3::ZERO, None);
        assert_eq!(still, STILL);
    }

    #[test]
    fn a_door_opens_while_climbing_in_and_shuts_after() {
        let mut swing = DoorSwing::entering(0, 0.5, 1.0, 0.5);
        assert_eq!(swing.open(), 0.0);
        swing.elapsed = 0.25;
        assert!((0.3..0.7).contains(&swing.open()), "{}", swing.open());
        swing.elapsed = 1.0;
        assert_eq!(swing.open(), 1.0, "held open while climbing in");
        swing.elapsed = 2.0;
        assert_eq!(swing.open(), 0.0, "shut at the end");
    }

    #[test]
    fn a_door_is_open_at_once_when_climbing_out() {
        let mut swing = DoorSwing::leaving(1, 1.0, 0.6);
        swing.elapsed = 0.4;
        assert_eq!(swing.open(), 1.0);
        swing.elapsed = 1.3;
        assert!(swing.open() > 0.0 && swing.open() < 1.0);
        swing.elapsed = 1.6;
        assert_eq!(swing.open(), 0.0);
    }
}
