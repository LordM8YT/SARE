//! Content-pack characters and vehicles in the game: the player's own
//! customisable character (walking and seated at the wheel), other players'
//! characters with the look the server sent, pack vehicle paint, and
//! getting in and out of server vehicles. See sa_scene::character,
//! sa_scene::pack_vehicle and the server's vehicles.rs.
use super::{wardrobe::Wardrobe, GpuBatch, State, ORIGIN};
use glam::{Quat, Vec3};
use sa_net::appearance::Appearance;
use sa_scene::character::{
    Animator, CharacterModel, Doing, Motion, Over, Play, Posed, Worn, CLIPS,
};
use sa_scene::content_pack::VehicleSpec;
use sa_scene::Scene;
use serde_json::Value as Json;
use std::collections::HashMap;
use std::path::Path;
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Must match the server (crates/server/src/vehicles.rs).
pub const ENTER: &str = "__sare:enterVehicle";
pub const EXIT: &str = "__sare:exitVehicle";
pub const GRANTED: &str = "__sare:vehicleGranted";
pub const REFUSED: &str = "__sare:vehicleRefused";
pub const REVOKED: &str = "__sare:vehicleRevoked";
/// How close a server vehicle must be for F to ask for it.
const REACH: f32 = 4.5;

/// SARE's own player character, used by every world that does not bring
/// its own `characters` (instead of the blocky stand-in): men and women with
/// faces, hair, clothes and props to pick, and all the animations. Made by
/// tools/characters (CC0).
pub const DEFAULT_CHARACTERS: &[u8] = include_bytes!("../../../assets/characters/sare-default.glb");

/// The built-in character set; None (with a log line) if it does not load.
pub fn default_characters() -> Option<CharacterModel> {
    match CharacterModel::parse(DEFAULT_CHARACTERS, Path::new(".")) {
        Ok(model) => {
            crate::runtime_log::line("Characters: SARE default");
            Some(model)
        }
        Err(error) => {
            crate::runtime_log::line(format!(
                "SARE default characters FAILED, using the stand-in: {error:#}"
            ));
            None
        }
    }
}

/// Is this SARE's own character file from before 0.94? Worlds shared until then
/// hold a copy of it; they get the new people too.
fn former_characters(folder: &Path, name: &str) -> bool {
    use sha2::{Digest, Sha256};
    const SIZE: u64 = 4_504_504;
    const HASH: &str = "62e0fd56d21f9b9769cd4c0c335c2ca0ed9752991bb1093bcbe77bad5e5f5a37";
    let file = folder.join(name);
    std::fs::metadata(&file).is_ok_and(|m| m.len() == SIZE)
        && std::fs::read(&file).is_ok_and(|b| format!("{:x}", Sha256::digest(b)) == HASH)
}

/// What a content pack adds besides its world.
#[derive(Default)]
pub struct PackAssets {
    pub characters: Option<CharacterModel>,
    pub vehicles: Vec<(VehicleSpec, Scene)>,
}
impl PackAssets {
    /// A world without a pack (SARE Testbed): the default character only.
    pub fn testbed() -> Self {
        Self {
            characters: default_characters(),
            vehicles: Vec::new(),
        }
    }

    pub fn load(folder: &Path) -> Self {
        use crate::runtime_log::line;
        let mut manifest = match sa_scene::content_pack::Manifest::read(folder) {
            Ok(manifest) => manifest,
            Err(error) => {
                line(format!("Content pack manifest unreadable: {error:#}"));
                return Self::default();
            }
        };
        if (manifest.characters.as_deref()).is_some_and(|name| former_characters(folder, name)) {
            manifest.characters = None;
        }
        let characters = match sa_scene::content_pack::load_characters(folder, &manifest) {
            Ok(Some(model)) => {
                line(format!(
                    "Characters loaded: {} (clips {:?})",
                    manifest.characters.as_deref().unwrap_or_default(),
                    model.clip_names()
                ));
                Some(model)
            }
            Ok(None) => default_characters(),
            Err(error) => {
                line(format!(
                    "Characters FAILED, using SARE's default character: {error:#}"
                ));
                default_characters()
            }
        };
        let (vehicles, failed) = sa_scene::content_pack::load_vehicles_reporting(folder, &manifest);
        for (spec, scene) in &vehicles {
            line(format!(
                "Vehicle loaded: {} ({}, {} triangles)",
                spec.model, spec.scene, scene.triangles
            ));
        }
        for (model, error) in failed {
            line(format!("Vehicle FAILED: {model}: {error}"));
        }
        Self {
            characters,
            vehicles,
        }
    }
}

/// Runtime state for pack characters and server vehicles.
#[derive(Default)]
pub struct PackActors {
    pub characters: Option<Arc<CharacterModel>>,
    /// The local player's character, one batch for each picture it wears.
    pub batches: Vec<GpuBatch>,
    /// There when `characters` is.
    pub wardrobe: Option<Wardrobe>,
    pub animator: Animator,
    pub scratch: Posed,
    /// Looks the server sent, by player id.
    pub looks: HashMap<u32, Appearance>,
    /// Driver seat per car menu name (model space).
    pub seats: HashMap<String, Vec3>,
    /// The server vehicle the player drives, by entity handle.
    pub server_vehicle: Option<u32>,
    /// Paint of the player's car when it is not the model's own.
    pub paint: Option<[u8; 3]>,
    pub rendered_paint: Option<[u8; 3]>,
    /// The personal car is put away (after leaving a server vehicle).
    pub car_stowed: bool,
    /// The local character stands still for a picture (`--smoke-views`).
    pub posed: bool,
    pub asked: Option<Instant>,
}

/// How somebody at `feet` stands, or lies when `tilt` is -90 degrees: on their
/// back, with their middle where they stood.
pub fn standing(yaw: f32, tilt: f32, feet: Vec3) -> (Quat, Vec3) {
    let turn = Quat::from_rotation_y(yaw);
    let fallen = -tilt.sin();
    let moved = turn * Vec3::Z * 0.9 * fallen + Vec3::Y * 0.12 * fallen;
    (turn * Quat::from_rotation_x(tilt), feet + moved)
}

/// Write a posed character into `out` (only the pieces its look wears, see
/// `CharacterModel::pose`), turned by `rotation` and moved to
/// `offset`.
pub fn pose_character(
    model: &CharacterModel,
    animator: &Animator,
    worn: &Worn,
    rotation: Quat,
    offset: Vec3,
    out: &mut Posed,
) {
    model.pose(&animator.plays(model), worn, out);
    place(out, rotation, offset);
}

/// A look with what its hands hold, seen from near by.
pub fn worn(look: Appearance, doing: Option<&Doing>) -> Worn<'_> {
    Worn {
        look,
        held: doing.map_or("", |doing| &doing.held),
        detail: 0,
    }
}

fn place(out: &mut Posed, rotation: Quat, offset: Vec3) {
    let parts = out.parts.iter_mut();
    for v in parts.flat_map(|(_, raw)| raw.as_chunks_mut::<9>().0) {
        let p = rotation * Vec3::new(v[0], v[1], v[2]) + offset;
        v[..3].copy_from_slice(&p.to_array());
    }
}

/// Recolour a posed car batch if it is a pack vehicle's paint.
pub fn repaint(batch: &GpuBatch, raw: &mut [f32], paint: Option<[u8; 3]>) {
    if let (Some(paint), Some(default)) = (
        paint,
        sa_scene::pack_vehicle::paint_default(&batch.texture_key),
    ) {
        sa_scene::pack_vehicle::repaint(raw, default, paint);
    }
}

fn rgb(value: Option<&Json>) -> Option<[u8; 3]> {
    let parts = value?.as_array()?;
    if parts.len() != 3 {
        return None;
    }
    let mut out = [0u8; 3];
    for (slot, part) in out.iter_mut().zip(parts) {
        *slot = part.as_f64()?.clamp(0.0, 255.0) as u8;
    }
    Some(out)
}

impl State {
    pub(super) fn local_look(&self) -> Appearance {
        self.pack
            .looks
            .get(&self.script_local_id)
            .copied()
            .unwrap_or_default()
    }
    /// Driver seat of the active car, if it is a pack vehicle.
    pub(super) fn active_seat(&self) -> Option<Vec3> {
        self.menu
            .cars
            .get(self.active_car)
            .and_then(|name| self.pack.seats.get(name))
            .copied()
    }
    pub(super) fn seat_of(&self, car_index: usize) -> Option<Vec3> {
        self.menu
            .cars
            .get(car_index)
            .and_then(|name| self.pack.seats.get(name))
            .copied()
    }
    /// Pose the local character walking at `feet`.
    pub(super) fn pose_local_character(&mut self, feet: Vec3, speed: f32, airborne: bool, dt: f32) {
        let Some(model) = self.pack.characters.clone() else {
            return;
        };
        if self.pack.posed {
            return;
        }
        let look = self.local_look();
        let doing = self.script_view.wishes.doing.as_ref();
        self.pack.animator.act(doing, &model, dt);
        self.pack.animator.update(
            Motion {
                speed,
                airborne,
                seated: false,
            },
            dt,
        );
        let mut raw = std::mem::take(&mut self.pack.scratch);
        let (rotation, feet) = standing(self.ped_yaw, self.tilt, feet);
        let worn = worn(look, doing);
        pose_character(&model, &self.pack.animator, &worn, rotation, feet, &mut raw);
        self.upload_local_character(raw);
    }
    /// Put the local character somewhere for a picture.
    pub(super) fn pose_for_picture(
        &mut self,
        feet: Vec3,
        yaw: f32,
        worn: &Worn,
        (clips, time): (&str, f32),
    ) {
        let Some(model) = self.pack.characters.clone() else {
            return;
        };
        let mut raw = Posed::default();
        let (base, over): (Vec<&str>, Vec<&str>) =
            clips.split('+').partition(|clip| CLIPS.contains(clip));
        let legs = if base.is_empty() { 1.0 } else { 0.0 };
        let play = |clip, over| Play {
            clip,
            time,
            weight: 1.0,
            over,
        };
        let base = base.into_iter().map(|clip| play(clip, Over::Mixed));
        let over = over.into_iter().map(|clip| play(clip, Over::Laid(legs)));
        model.pose(&base.chain(over).collect::<Vec<_>>(), worn, &mut raw);
        place(&mut raw, Quat::from_rotation_y(yaw), feet);
        self.upload_local_character(raw);
    }
    /// Draw the local character like this.
    fn upload_local_character(&mut self, raw: Posed) {
        let mut batches = std::mem::take(&mut self.pack.batches);
        if let Some(mut wardrobe) = self.pack.wardrobe.take() {
            wardrobe.at_once = self.pack.posed;
            wardrobe.dress(&self.card(), &mut batches, &raw);
            self.pack.wardrobe = Some(wardrobe);
        }
        self.pack.batches = batches;
        self.pack.scratch = raw;
    }
    /// Pose the local character in the driver seat of the player's car.
    pub(super) fn pose_seated_character(&mut self, dt: f32) {
        let (Some(model), Some(seat)) = (self.pack.characters.clone(), self.active_seat()) else {
            return;
        };
        let Some((car, _)) = &self.car else {
            return;
        };
        let rotation = car.model_orientation();
        let offset = car.position + rotation * seat;
        let look = self.local_look();
        let doing = self.script_view.wishes.doing.as_ref();
        self.pack.animator.act(doing, &model, dt);
        self.pack.animator.update(
            Motion {
                seated: true,
                ..Default::default()
            },
            dt,
        );
        let mut raw = std::mem::take(&mut self.pack.scratch);
        pose_character(
            &model,
            &self.pack.animator,
            &worn(look, doing),
            rotation * Quat::from_rotation_y(std::f32::consts::PI),
            offset,
            &mut raw,
        );
        self.upload_local_character(raw);
    }
    /// Is the local character drawn this frame?
    pub(super) fn character_drawn(&self) -> bool {
        if self.pack.posed {
            return true;
        }
        self.ped.is_none()
            && self.pack.characters.is_some()
            && self.third_person
            && self.ped_visible
            && ((self.walking && !self.driving) || (self.driving && self.active_seat().is_some()))
    }

    /// F near a server vehicle: ask the server for it. True if asked.
    pub(super) fn request_server_vehicle(&mut self) -> bool {
        if self.driving || self.network_session.is_none() {
            return false;
        }
        if self
            .pack
            .asked
            .is_some_and(|at| at.elapsed() < Duration::from_millis(800))
        {
            return true;
        }
        let feet = self.player.as_ref().map_or(self.position, |p| p.feet);
        let own = self
            .car
            .as_ref()
            .filter(|_| !self.pack.car_stowed)
            .map_or(f32::MAX, |(car, _)| car.position.distance(feet));
        let nearest = self
            .remote_actors
            .iter()
            .filter(|a| a.entity == Some(sa_net::entities::EntityKind::Vehicle))
            // Nobody can drive what only a script here made.
            .filter(|a| a.id < crate::server_entities::LOCAL_ACTORS)
            .filter_map(|a| {
                let car = a.current.vehicle?;
                Some((a.id, Vec3::from_array(car.position).distance(feet)))
            })
            .filter(|(_, d)| *d < REACH && *d < own)
            .min_by(|a, b| a.1.total_cmp(&b.1));
        let Some((handle, _)) = nearest else {
            return false;
        };
        // A script locked it, perhaps on this machine only.
        if self.scripts.vehicle_locked(handle) {
            self.pack.asked = Some(Instant::now());
            let grey = egui::Color32::GRAY;
            self.chat.add_message("Vehicle", "It is locked.", grey);
            return true;
        }
        if let Some(session) = &self.network_session {
            let _ = session.trigger(
                None,
                ENTER,
                &Json::from(vec![Json::from(handle)]).to_string(),
            );
        }
        self.pack.asked = Some(Instant::now());
        true
    }

    /// The server let the player drive one of its vehicles.
    pub(super) fn take_server_vehicle(&mut self, args: &[Json]) {
        use crate::server_entities::resolve_model;
        let number = |i: usize| args.get(i).and_then(Json::as_f64).map(|v| v as f32);
        let (Some(handle), Some(x), Some(y), Some(z), Some(heading)) = (
            args.first().and_then(Json::as_u64).map(|h| h as u32),
            number(2),
            number(3),
            number(4),
            number(5),
        ) else {
            return;
        };
        let model = match args.get(1) {
            Some(Json::String(name)) => sa_net::entities::ModelRef::Name(name.clone()),
            Some(value) => sa_net::entities::ModelRef::Hash(value.as_i64().unwrap_or(0)),
            None => return,
        };
        self.pack.asked = None;
        let Some(index) = resolve_model(
            &model,
            &self.menu.cars,
            &self.original_car_models,
            &self.car_ids,
        ) else {
            self.menu.message = format!("Vehicle model {model:?} is not available");
            self.release_server_vehicle();
            return;
        };
        self.ensure_car_loaded(index);
        if index != self.active_car {
            let Some(next) = self.car_catalog.get_mut(index).and_then(Option::take) else {
                self.release_server_vehicle();
                return;
            };
            self.car_catalog[self.active_car] = self.car.replace(next);
            self.active_car = index;
        }
        let Some((car, _)) = &mut self.car else {
            return;
        };
        car.stop();
        let ground = Vec3::new(x - ORIGIN[0], z, ORIGIN[1] - y);
        car.position = ground + Vec3::Y * car.clearance;
        car.yaw = heading.to_radians();
        car.pitch = 0.0;
        car.roll = 0.0;
        car.damage = Default::default();
        // A wreck would be no use: scripts repair or delete it.
        if let Some(health) = self.scripts.vehicle_health(handle) {
            car.damage.health = health.max(1.0);
        }
        // A server moves a driven car far away: the map loads around the
        // view, which cannot leave the loaded area by itself.
        if crate::streaming::distance([x, y], self.region) > crate::streaming::RADIUS - 60.0 {
            self.position = car.position;
        }
        self.car_render_pose = None;
        self.leave_passenger();
        self.pack.server_vehicle = Some(handle);
        self.pack.paint = rgb(args.get(6));
        self.pack.car_stowed = false;
        self.driving = true;
        self.walking = true;
        self.network_car_spawned = true;
        self.keys.clear();
    }
    /// Tell the server the player left its vehicle and put the car away.
    pub(super) fn release_server_vehicle(&mut self) {
        let Some(handle) = self.pack.server_vehicle.take() else {
            return;
        };
        if let Some(session) = &self.network_session {
            let _ = session.trigger(
                None,
                EXIT,
                &Json::from(vec![Json::from(handle)]).to_string(),
            );
        }
        self.stow_car();
    }
    /// Hide the personal car: it is the server's vehicle again.
    pub(super) fn stow_car(&mut self) {
        self.pack.paint = None;
        self.pack.car_stowed = true;
        self.network_car_spawned = false;
        if let Some((car, _)) = &mut self.car {
            car.stop();
            car.position = Vec3::new(0.0, -5000.0, 0.0);
        }
        self.car_render_pose = None;
    }
    /// The server took its vehicle back (deleted, or `TaskLeaveVehicle`).
    pub(super) fn server_vehicle_revoked(&mut self, handle: u32) {
        if self.pack.server_vehicle != Some(handle) {
            return;
        }
        if self.driving {
            if let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) {
                if let Some(player) = car.exit_player(world) {
                    self.position = player.eye();
                    self.ped_yaw = car.yaw;
                    self.player = Some(player);
                }
            }
            self.driving = false;
            self.walking = true;
        }
        self.pack.server_vehicle = None;
        self.stow_car();
    }
    pub(super) fn handle_pack_event(&mut self, name: &str, args: &[Json], payload: &str) -> bool {
        match name {
            sa_net::appearance::APPEARANCE_EVENT => {
                for (id, look) in sa_net::appearance::parse_event(payload) {
                    self.scripts.looks(id, look);
                    match look {
                        Some(look) => {
                            self.pack.looks.insert(id, look);
                        }
                        None => {
                            self.pack.looks.remove(&id);
                        }
                    }
                }
            }
            GRANTED => self.take_server_vehicle(args),
            REFUSED => {
                self.pack.asked = None;
                if let Some(reason) = args.get(1).and_then(Json::as_str) {
                    let reason: String = reason.chars().take(120).collect();
                    self.chat.add_message(
                        "Vehicle",
                        &reason,
                        egui::Color32::from_rgb(255, 200, 120),
                    );
                }
            }
            REVOKED => {
                if let Some(handle) = args.first().and_then(Json::as_u64) {
                    self.server_vehicle_revoked(handle as u32);
                }
            }
            _ => return false,
        }
        true
    }
}

#[cfg(test)]
mod default_character_tests {
    #[test]
    fn the_default_character_loads_with_its_clips() {
        let model =
            super::CharacterModel::parse(super::DEFAULT_CHARACTERS, std::path::Path::new("."))
                .expect("the built-in characters load");
        let clips = model.clip_names();
        for clip in ["idle", "walk", "run", "sit", "fall"] {
            assert!(clips.contains(&clip), "missing clip {clip}: {clips:?}");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn colours_parse_from_events() {
        assert_eq!(
            rgb(Some(&serde_json::json!([1, 300, 2.5]))),
            Some([1, 255, 2])
        );
        assert_eq!(rgb(Some(&serde_json::json!([1, 2]))), None);
        assert_eq!(rgb(Some(&Json::Null)), None);
    }
}
