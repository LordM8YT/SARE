use super::{GpuBatch, State, ORIGIN};
use crate::server_entities::{entity_peer, look_of, resolve_model, LOCAL_ACTORS};
use glam::{Quat, Vec3};
use sa_net::{Peer, Pose, VehiclePose};
use sa_scene::character::Worn;
use std::time::{Duration, Instant};
use wgpu::util::DeviceExt;

pub(super) struct BrowserRequest {
    address: std::net::SocketAddr,
    receiver: std::sync::mpsc::Receiver<Result<Vec<sa_net::relay::Listing>, String>>,
}

#[cfg(test)]
mod parked_tests {
    use super::*;
    #[test]
    fn parked_mesh_updates_skip_small_jitter_but_keep_half_turns_and_motion() {
        let car = VehiclePose::default();
        assert!(car_changed(None, car));
        assert!(!car_changed(Some(car), car));
        assert!(!car_changed(
            Some(car),
            VehiclePose {
                position: [0.0001, 0.0, 0.0],
                ..car
            }
        ));
        assert!(car_changed(
            Some(car),
            VehiclePose {
                position: [0.01, 0.0, 0.0],
                ..car
            }
        ));
        assert!(car_changed(
            Some(car),
            VehiclePose {
                yaw: std::f32::consts::PI,
                ..car
            }
        ));
        assert!(!car_changed(
            Some(car),
            VehiclePose {
                yaw: std::f32::consts::TAU,
                ..car
            }
        ));
    }
    #[test]
    fn walking_and_teleporting_owner_do_not_move_their_parked_car() {
        let car = VehiclePose {
            position: [10.0, 3.0, 20.0],
            yaw: 1.0,
            ..VehiclePose::default()
        };
        let mut current = Pose {
            vehicle: Some(car),
            ..Pose::default()
        };
        let walking = Pose {
            position: [3.0, 0.0, 0.0],
            moving: true,
            vehicle: Some(car),
            ..Pose::default()
        };
        interpolate(&mut current, walking, 0.05);
        assert!(current.position[0] > 0.0 && current.position[0] < 3.0);
        assert_eq!(current.vehicle, Some(car));
        let distant = Pose {
            position: [350.0, 0.0, 0.0],
            ..walking
        };
        interpolate(&mut current, distant, 0.05);
        assert_eq!(current.position, distant.position);
        assert_eq!(current.vehicle, Some(car));
    }
    #[test]
    fn exiting_keeps_car_pose_and_large_vehicle_spawn_changes_are_immediate() {
        let car = VehiclePose {
            position: [0.0, 3.0, 0.0],
            ..VehiclePose::default()
        };
        let mut current = Pose {
            position: car.position,
            driving: true,
            vehicle: Some(car),
            ..Pose::default()
        };
        let walking = Pose {
            position: [2.0, 3.0, 0.0],
            vehicle: Some(car),
            ..Pose::default()
        };
        interpolate(&mut current, walking, 0.05);
        assert_eq!(current, walking);
        let moved = VehiclePose {
            position: [100.0, 3.0, 0.0],
            ..car
        };
        interpolate(
            &mut current,
            Pose {
                vehicle: Some(moved),
                ..walking
            },
            0.05,
        );
        assert_eq!(current.vehicle, Some(moved));
        interpolate(
            &mut current,
            Pose {
                vehicle: None,
                ..walking
            },
            0.05,
        );
        assert_eq!(current.vehicle, None);
    }
}

pub(super) struct RemoteActor {
    pub id: u32,
    /// A server-owned entity rather than another player.
    pub entity: Option<sa_net::entities::EntityKind>,
    pub current: Pose,
    pub target: Pose,
    /// Recent updates, to move evenly between them.
    track: sa_net::smooth::Track,
    pub visible: bool,
    pub car_visible: bool,
    pub ped_visible: bool,
    pub ped: Vec<GpuBatch>,
    pub car: Vec<GpuBatch>,
    clearance: f32,
    /// Body size of the car, for contacts with the local player.
    pub car_size: [f32; 3],
    pub ped_model: usize,
    pub car_model: usize,
    model_changed: Instant,
    car_render_pose: Option<VehiclePose>,
    /// Which of the car's shapes is drawn.
    pub car_level: u8,
    /// Clips for the remote ped, driven by how fast it moves on screen.
    animator: crate::animation::Animator,
    animated: Option<(Instant, Vec3)>,
    /// Content-pack character instead of a ped model, and its driver seat
    /// in the current car.
    character: Option<sa_scene::character::Animator>,
    seat: Option<Vec3>,
    /// Sitting at the wheel of its car, drawn with the car.
    pub seated_visible: bool,
    paint_rendered: Option<[u8; 3]>,
}
impl RemoteActor {
    pub fn car_at(&self) -> Option<Vec3> {
        let car = self.current.vehicle?;
        Some(Vec3::from_array(car.position) + Vec3::Y * self.clearance)
    }
    /// Where they stand, or sit in their car.
    pub fn body_at(&self) -> Vec3 {
        let standing = Vec3::from_array(self.current.position);
        self.car_at()
            .filter(|_| self.seated_visible)
            .unwrap_or(standing)
    }
    /// Its car's headlights, on while someone drives it.
    pub fn beam(&self) -> Option<crate::Beam> {
        let car = self.current.vehicle.filter(|_| {
            self.visible && self.car_visible && self.current.driving && !self.car.is_empty()
        })?;
        let at = Vec3::from_array(car.position) + Vec3::Y * self.clearance;
        let (yaw, pitch) = (car.yaw, car.pitch);
        Some(crate::Beam::new(
            at,
            yaw,
            pitch,
            self.car_size,
            self.clearance,
        ))
    }
}
pub(super) fn duplicate(device: &wgpu::Device, batches: &[GpuBatch]) -> Vec<GpuBatch> {
    let mut copies: Vec<_> = batches
        .iter()
        .map(|b| GpuBatch {
            bounds: None,
            texture_key: b.texture_key.clone(),
            // Cars share their vertices, each in its own place.
            buffer: match b.place {
                Some(_) => b.buffer.clone(),
                None => device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                    label: Some("remote player mesh"),
                    contents: bytemuck::cast_slice(&b.base),
                    usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
                }),
            },
            place: b.place.clone(),
            count: b.count,
            index: b.index.clone(),
            solid: b.solid,
            texture: b.texture.clone(),
            alpha: b.alpha,
            animated: b.animated,
            uv_animation: b.uv_animation.clone(),
            base: b.base.clone(),
            piece: b.piece,
            level: b.level,
            map_door: None,
            pieces: Vec::new(),
        })
        .collect();
    crate::car_damage::move_apart(device, &mut copies);
    copies
}
fn blend_angle(a: f32, b: f32, t: f32) -> f32 {
    let delta = (b - a).sin().atan2((b - a).cos());
    a + delta * t
}
pub(super) fn car_changed(previous: Option<VehiclePose>, current: VehiclePose) -> bool {
    previous.is_none_or(|previous| {
        previous.interior != current.interior
            || Vec3::from_array(previous.position)
                .distance_squared(Vec3::from_array(current.position))
                > 0.000_001
            || {
                let delta = previous.yaw - current.yaw;
                delta.sin().atan2(delta.cos()).abs() > 0.0001
            }
            || (previous.pitch - current.pitch).abs() > 0.0001
            || (previous.roll - current.roll).abs() > 0.0001
    })
}
fn interpolate(current: &mut Pose, target: Pose, dt: f32) {
    let a = Vec3::from_array(current.position);
    let b = Vec3::from_array(target.position);
    if current.interior != target.interior
        || current.driving != target.driving
        || current.ride != target.ride
        || a.distance(b) > 30.0
    {
        *current = target;
        return;
    }
    let t = 1.0 - (-16.0 * dt).exp();
    current.position = a.lerp(b, t).to_array();
    current.yaw = blend_angle(current.yaw, target.yaw, t);
    current.pitch += (target.pitch - current.pitch) * t;
    current.roll += (target.roll - current.roll) * t;
    current.speed = target.speed;
    current.moving = target.moving;
    current.ped_model = target.ped_model;
    current.car_model = target.car_model;
    current.clothes = target.clothes;
    current.ride = target.ride;
    current.ride_reply = target.ride_reply;
    match (&mut current.vehicle, target.vehicle) {
        (Some(car), Some(target))
            if car.interior == target.interior
                && Vec3::from_array(car.position).distance(Vec3::from_array(target.position))
                    <= 30.0 =>
        {
            car.position = Vec3::from_array(car.position)
                .lerp(Vec3::from_array(target.position), t)
                .to_array();
            car.yaw = blend_angle(car.yaw, target.yaw, t);
            car.pitch += (target.pitch - car.pitch) * t;
            car.roll += (target.roll - car.roll) * t;
            car.speed = target.speed;
        }
        (_, vehicle) => current.vehicle = vehicle,
    }
}
impl State {
    pub(super) fn request_ride(&mut self, owner: Option<u32>) {
        self.ride_sequence = self.ride_sequence.wrapping_add(1).max(1);
        self.ride_request = Some(sa_net::RideRequest {
            sequence: self.ride_sequence,
            owner,
        });
        self.keys.clear();
    }
    pub(super) fn try_passenger(&mut self, explicit: bool) -> bool {
        if self.network_session.is_none() || !self.menu.network_ready || self.driving {
            return false;
        }
        if self.passenger.is_some() {
            self.try_leave_passenger();
            return true;
        }
        let feet = self
            .player
            .as_ref()
            .map_or(self.position - Vec3::Y * 1.6, |p| p.feet);
        let nearest = self
            .remote_actors
            .iter()
            .filter(|actor| actor.entity.is_none())
            .filter_map(|actor| {
                let car = actor.target.vehicle?;
                if car.interior != self.interior {
                    return None;
                }
                let distance = feet.distance(Vec3::from_array(car.position));
                (distance < 6.0).then_some((actor.id, distance))
            })
            .min_by(|a, b| a.1.total_cmp(&b.1));
        if let Some((owner, distance)) = nearest {
            let own_distance = self
                .car
                .as_ref()
                .map_or(f32::INFINITY, |(car, _)| feet.distance(car.position));
            if explicit || distance < own_distance {
                self.request_ride(Some(owner));
                self.menu.ride_status = "Requesting a passenger seat...".into();
                return true;
            }
        }
        if explicit {
            self.menu.ride_status = "Move within 6 metres of another player's car.".into();
        }
        false
    }
    fn exit_passenger_position(&mut self) {
        if let Some(car) = self.passenger_car {
            if let Some(world) = &self.collision {
                let mut vehicle = sa_scene::vehicle::Car::new(Vec3::from_array(car.position), 0.0);
                vehicle.yaw = car.yaw;
                if let Some(player) = vehicle.exit_player(world) {
                    self.position = player.eye();
                    self.player = Some(player);
                } else {
                    let player = sa_scene::collision::Player::spawn(
                        world,
                        Vec3::from_array(car.position) + Vec3::Y * 3.0,
                    );
                    self.position = player.eye();
                    self.player = Some(player);
                }
            }
        }
        self.passenger = None;
        self.passenger_car = None;
        self.driving = false;
        self.walking = true;
        self.keys.clear();
    }
    pub(super) fn leave_passenger(&mut self) {
        if self.passenger.is_some() || self.ride_request.is_some_and(|r| r.owner.is_some()) {
            self.request_ride(None);
            if self.passenger.is_some() {
                self.exit_passenger_position();
            }
        }
    }
    pub(super) fn try_leave_passenger(&mut self) {
        if let Some(car) = self.passenger_car {
            if let Some(world) = &self.collision {
                let mut vehicle = sa_scene::vehicle::Car::new(Vec3::from_array(car.position), 0.0);
                vehicle.yaw = car.yaw;
                if vehicle.exit_player(world).is_none() {
                    self.menu.ride_status =
                        "No clear supported exit. Wait for an open road.".into();
                    return;
                }
            }
        }
        self.leave_passenger();
    }
    pub(super) fn network_action(&mut self, host: bool) {
        if let Err(error) = self.prepare_network(host) {
            self.menu.message = format!("Could not prepare multiplayer: {error:#}");
            crate::runtime_log::line(&self.menu.message);
        }
    }
    pub(super) fn disconnect_network(&mut self) {
        // Player IDs belong to one session.
        self.chat.blocked.clear();
        self.leave_passenger();
        self.ride_request = None;
        self.ride_reply = None;
        self.ride_sequence = 0;
        self.clear_session_resources();
        self.network_publication = None;
        self.network_session = None;
        self.remote_actors.clear();
        self.menu.network_status = "Offline".into();
        self.menu.ride_status.clear();
        self.menu.network_players.clear();
        self.menu.network_active = false;
        self.menu.session_code.clear();
        self.network_car_spawned = false;
        self.network_host = false;
        self.network_peer_ids.clear();
        self.pending_coords = None;
        self.health = None;
        self.dead = false;
        self.scripts.stop_all();
        self.script_view = Default::default();
        self.stop_web_ui();
        self.menu.script_keys.clear();
        self.script_peers.clear();
        self.stop_voice();
        self.server_entities = Default::default();
        self.network_clock = Default::default();
        self.network_corrected = 0;
        self.network_reconnecting = false;
        self.script_network = Default::default();
        self.controlled.clear();
        self.entity_prompt = None;
        self.release_script_cursor();
        self.chat.reset_server_state();
    }
    pub(super) fn browse_network(&mut self) {
        if self.network_browser.is_some() {
            return;
        }
        let Ok(address) = self.menu.relay_address.trim().parse() else {
            self.menu.browser_status = "Enter the relay's IP and port first.".into();
            return;
        };
        let (sender, receiver) = std::sync::mpsc::channel();
        match std::thread::Builder::new()
            .name("server-browser".into())
            .spawn(move || {
                let result = sa_net::relay::browse(address).map_err(|e| e.to_string());
                let _ = sender.send(result);
            }) {
            Ok(_) => {
                self.network_browser = Some(BrowserRequest { address, receiver });
                self.menu.server_list.clear();
                self.menu.browser_status = "Refreshing sessions...".into();
            }
            Err(e) => self.menu.browser_status = e.to_string(),
        }
    }
    pub(super) fn local_pose(&self) -> Pose {
        let vehicle = self
            .car
            .as_ref()
            .filter(|_| self.network_car_spawned || self.driving)
            .map(|(car, _)| VehiclePose {
                position: (car.position - Vec3::Y * car.clearance).to_array(),
                yaw: car.yaw,
                pitch: car.pitch,
                roll: car.roll,
                speed: car.speed,
                interior: 0,
            });
        if self.driving {
            if let Some((car, _)) = &self.car {
                return Pose {
                    position: (car.position - Vec3::Y * car.clearance).to_array(),
                    yaw: car.yaw,
                    pitch: car.pitch,
                    roll: car.roll,
                    speed: car.speed,
                    driving: true,
                    moving: car.speed.abs() > 0.1,
                    interior: self.interior,
                    car_model: self.active_car as u16,
                    ped_model: self.active_ped as u16,
                    clothes: self
                        .ped
                        .as_ref()
                        .map(|(ped, _)| ped.clothing_mask())
                        .unwrap_or(0),
                    vehicle,
                    ride_request: self.ride_request,
                    wanted: self.police.wanted.level(),
                    paint: self.pack.paint,
                    ..Pose::default()
                };
            }
        }
        let feet = if let Some((seat, car)) = self.passenger.zip(self.passenger_car) {
            Vec3::from_array(seat.feet(car))
        } else {
            self.player
                .as_ref()
                .filter(|_| self.walking)
                .map(|p| p.feet)
                .unwrap_or(self.position - Vec3::Y * 1.6)
        };
        Pose {
            position: feet.to_array(),
            yaw: if self.walking { self.ped_yaw } else { self.yaw },
            pitch: self.tilt,
            moving: self.walking && self.ped_animator.clip() != "idle_stance",
            interior: self.interior,
            car_model: self.active_car as u16,
            ped_model: self.active_ped as u16,
            clothes: self
                .ped
                .as_ref()
                .map(|(ped, _)| ped.clothing_mask())
                .unwrap_or(0),
            vehicle,
            ride_request: self.ride_request,
            wanted: self.police.wanted.level(),
            paint: self.pack.paint,
            ..Pose::default()
        }
    }
    pub(super) fn make_remote(&self, peer: &Peer) -> Option<RemoteActor> {
        let (ped_index, car_index) = self.appearance_indices(peer.pose)?;
        // Content packs with characters draw everyone with them.
        let character = self.pack.characters.is_some();
        let ped: &[GpuBatch] = if character {
            &[]
        } else if ped_index == self.active_ped {
            &self.ped.as_ref()?.1
        } else {
            &self.ped_catalog.get(ped_index)?.as_ref()?.1
        };
        let (car, car_batches) = if car_index == self.active_car {
            self.car.as_ref()
        } else {
            self.car_catalog.get(car_index)?.as_ref()
        }?;
        Some(RemoteActor {
            id: peer.id,
            entity: match self.server_entities.entities.get(&peer.id) {
                Some(entity) => Some(entity.kind),
                None => (peer.id >= LOCAL_ACTORS).then_some(match peer.pose.vehicle {
                    Some(_) => sa_net::entities::EntityKind::Vehicle,
                    None => sa_net::entities::EntityKind::Ped,
                }),
            },
            current: peer.pose,
            target: peer.pose,
            track: Default::default(),
            visible: false,
            car_visible: false,
            ped_visible: false,
            ped: duplicate(&self.device, ped),
            car: duplicate(&self.device, car_batches),
            clearance: car.clearance,
            car_size: car.size,
            ped_model: ped_index,
            car_model: car_index,
            model_changed: Instant::now(),
            car_render_pose: None,
            car_level: 0,
            animator: crate::animation::Animator::default(),
            animated: None,
            character: character.then(sa_scene::character::Animator::default),
            seat: self.seat_of(car_index),
            seated_visible: false,
            paint_rendered: None,
        })
    }
    /// Remote-actor poses of the server's vehicles and peds, rebuilt when the
    /// entity list changes. Entities with models this game lacks are left out.
    fn refresh_entity_peers(&mut self) {
        use sa_net::entities::EntityKind;
        if self.server_entities.peers_revision == Some(self.server_entities.revision) {
            return;
        }
        let no_ids = std::collections::HashMap::new();
        let catalogs = (self.menu.peds.len(), self.menu.cars.len());
        let mut peers = Vec::new();
        let handles: Vec<u32> = self.server_entities.entities.keys().copied().collect();
        for handle in handles {
            let (menu, ped, car) = (&self.menu, self.active_ped, self.active_car);
            let (cars, peds) = (&self.original_car_models, &self.original_ped_models);
            let ids = &self.car_ids;
            let find = |entity: &sa_net::entities::EntityState| match entity.kind {
                EntityKind::Vehicle => {
                    resolve_model(&entity.model, &menu.cars, cars, ids).map(|car| (ped, car))
                }
                EntityKind::Ped => {
                    resolve_model(&entity.model, &menu.peds, peds, &no_ids).map(|ped| (ped, car))
                }
                EntityKind::Object => None,
            };
            let (found, first) = self.server_entities.models(handle, catalogs, find);
            let entity = &self.server_entities.entities[&handle];
            match found.and_then(|(ped, car)| entity_peer(entity, ped, car)) {
                Some(peer) => peers.push(peer),
                None if first && entity.kind != EntityKind::Object => eprintln!(
                    "Server entity {}: model {:?} is not available",
                    entity.handle, entity.model
                ),
                None => {}
            }
        }
        self.server_entities.peers = peers;
        self.server_entities.peers_revision = Some(self.server_entities.revision);
    }
    /// Where the entities that hang on others are, right on what carries them
    /// instead of where the server last said.
    /// The turn is that of the entity's model as cars are drawn.
    pub(crate) fn carried(&self) -> Vec<(u32, VehiclePose, Quat)> {
        let pose_of = |handle: u32| {
            if self.driving && self.pack.server_vehicle == Some(handle) {
                return self.local_pose().vehicle;
            }
            let actor = |id: u32| self.remote_actors.iter().find(|a| a.id == id);
            let driver = self.scripts.driver_of(handle).and_then(actor);
            let carrier = driver.or_else(|| actor(handle))?;
            carrier.current.vehicle
        };
        let all = self.scripts.attached().into_iter();
        all.filter_map(|(child, to, [right, ahead, up], turn)| {
            let by = pose_of(to)?;
            let rotation = sa_scene::vehicle::model_rotation(by.yaw, by.pitch, by.roll);
            // Models look along -Z, with their right along +X.
            let at = Vec3::from_array(by.position) + rotation * Vec3::new(right, up, -ahead);
            let position = at.to_array();
            let yaw = by.yaw + turn.to_radians();
            let pose = VehiclePose {
                position,
                yaw,
                ..by
            };
            Some((
                child,
                pose,
                rotation * Quat::from_rotation_y(turn.to_radians()),
            ))
        })
        .collect()
    }
    /// Remote-actor poses of the peds and cars client scripts made. A ped this
    /// game lacks (FiveM scripts name GTA V's) becomes one it has, always the
    /// same; a car it lacks is not there.
    fn local_peers(&self) -> Vec<Peer> {
        use sa_net::entities::{EntityKind, EntityState, ModelRef};
        let known = self.menu.peds.len();
        let actors = self.script_view.wishes.actors.iter();
        let actors = actors.filter(|a| a.kind != 3);
        let peer = |ped: &sa_lua::client::LocalActor| {
            let entity = EntityState {
                handle: LOCAL_ACTORS + ped.id,
                kind: match ped.kind {
                    2 => EntityKind::Vehicle,
                    _ => EntityKind::Ped,
                },
                model: ModelRef::Hash(ped.model),
                position: ped.position,
                heading: ped.heading,
                color: ped.color,
            };
            let no_ids = std::collections::HashMap::new();
            let mut peer = if ped.kind == 2 {
                let models = &self.original_car_models;
                let car = resolve_model(&entity.model, &self.menu.cars, models, &self.car_ids)?;
                entity_peer(&entity, self.active_ped, car)?
            } else {
                let models = &self.original_ped_models;
                let index = resolve_model(&entity.model, &self.menu.peds, models, &no_ids)
                    .or_else(|| (ped.model as u32 as usize).checked_rem(known));
                entity_peer(&entity, index.unwrap_or(self.active_ped), self.active_car)?
            };
            peer.pose.moving = ped.moving;
            if let Some(collision) = self.collision.as_ref().filter(|_| ped.grounded) {
                let [x, y, z] = peer.pose.position;
                let ground = collision.ground_below(Vec3::new(x, y, z), y + 1.0);
                peer.pose.position[1] = ground.filter(|g| y - g < 3.0).unwrap_or(y);
                if let Some(car) = &mut peer.pose.vehicle {
                    car.position = peer.pose.position;
                }
            }
            Some(peer)
        };
        actors.filter_map(peer).collect()
    }
    fn appearance_indices(&self, pose: Pose) -> Option<(usize, usize)> {
        let ped = usize::from(pose.ped_model);
        let car = usize::from(pose.car_model);
        if self.pack.characters.is_some() {
            // The look comes from the server; any car index the catalog has.
            let car = if car < self.car_catalog.len() { car } else { 0 };
            return Some((0, car));
        }
        Some((
            if ped < self.ped_catalog.len() {
                ped
            } else {
                self.menu.peds.iter().rposition(|n| n == "Grove Street")?
            },
            if car < self.car_catalog.len() {
                car
            } else {
                self.menu.cars.iter().rposition(|n| n == "Taxi")?
            },
        ))
    }
    pub(super) fn update_network(&mut self) {
        let session = self.network_session.as_ref();
        self.presence.update(crate::discord::Doing {
            enabled: self.menu.settings.discord_presence,
            server: session.filter(|_| !self.network_host).map(|s| s.address),
            hosting: session.is_some() && self.network_host,
            players: self.menu.network_players.len(),
            world: None,
        });
        self.update_session_resources();
        self.handle_server_events();
        self.update_client_scripts();
        self.update_voice();
        self.process_chat();
        self.apply_pending_coords();
        if let Some(request) = &self.network_browser {
            match request.receiver.try_recv() {
                Ok(result) => {
                    if self.menu.relay_mode
                        && self
                            .menu
                            .relay_address
                            .trim()
                            .parse::<std::net::SocketAddr>()
                            .ok()
                            == Some(request.address)
                    {
                        match result {
                            Ok(servers) => {
                                self.menu.browser_status =
                                    format!("{} public sessions", servers.len());
                                self.menu.server_list = servers;
                            }
                            Err(e) => {
                                self.menu.browser_status = format!("Server list unavailable: {e}")
                            }
                        }
                    } else {
                        self.menu.server_list.clear();
                        self.menu.browser_status =
                            "Relay changed. Refresh the server browser.".into();
                    }
                    self.network_browser = None;
                }
                Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                    self.menu.browser_status = "Server list request ended.".into();
                    self.network_browser = None;
                }
                Err(std::sync::mpsc::TryRecvError::Empty) => {}
            }
        }
        let now = Instant::now();
        let dt = now
            .duration_since(self.network_last)
            .as_secs_f32()
            .min(0.25);
        self.network_last = now;
        let Some(session) = &self.network_session else {
            if self.company {
                self.move_actors(now, dt);
            }
            return;
        };
        if let Some(report) = session.update(self.local_pose()) {
            if let Some(peer) = report.peers.iter().find(|p| p.id == report.local_id) {
                if let Some(reply) = peer.pose.ride_reply {
                    if self.ride_reply != Some(reply) {
                        self.menu.ride_status = reply.result.label().into();
                        eprintln!("Passenger: {} ({})", reply.result.label(), reply.sequence);
                        self.ride_reply = Some(reply);
                    }
                    if self
                        .ride_request
                        .is_some_and(|request| request.sequence == reply.sequence)
                    {
                        self.ride_request = None;
                    }
                }
                // A pending leave must not be undone by an older snapshot.
                let grant = peer
                    .pose
                    .ride
                    .filter(|_| !self.ride_request.is_some_and(|r| r.owner.is_none()));
                if self.passenger.is_some() && grant.is_none() {
                    self.exit_passenger_position();
                }
                self.passenger = grant;
                if grant.is_some() {
                    if let Some(owner) = report
                        .peers
                        .iter()
                        .find(|p| Some(p.id) == grant.map(|s| s.owner))
                    {
                        self.passenger_car = owner.pose.vehicle;
                    }
                    self.driving = false;
                    self.walking = false;
                }
            }
            let ready = report.connected && report.peers.iter().any(|p| p.id == report.local_id);
            if ready && !self.menu.network_ready && report.local_id != 0 {
                self.spread_network_spawn(&report);
            }
            self.menu.network_ready = ready;
            if ready && self.auto_enter {
                self.auto_enter = false;
                self.apply_menu_action(Some(crate::menu::Action::Play));
                eprintln!("Launcher join entered prepared session");
            }
            if !report.connected && report.revision > 0 {
                let status = report.status.clone();
                self.disconnect_network();
                self.menu.message = status;
                crate::runtime_log::line(&self.menu.message);
                self.menu.open(crate::menu::Page::Network);
                return;
            }
            self.menu.network_status = match report.round_trip {
                Some(rtt) => format!(
                    "{} | RTT {:.0} ms",
                    report.status,
                    rtt.as_secs_f64() * 1000.
                ),
                None => report.status.clone(),
            };
            if let Some(publication) = &self.network_publication {
                let published = publication.report();
                if !published.code.is_empty() && self.menu.session_code != published.code {
                    eprintln!("Multiplayer join code: {}", published.code);
                }
                self.menu.session_code = published.code;
                self.menu.network_status =
                    format!("{} | {}", self.menu.network_status, published.status);
            }
            if report.reconnecting != self.network_reconnecting {
                self.network_reconnecting = report.reconnecting;
                let text = if report.reconnecting {
                    "Connection lost. Reconnecting..."
                } else {
                    "Connected again."
                };
                self.chat.add_message("", text, egui::Color32::GRAY);
            }
            if let Some(correction) = report.correction {
                if self.network_corrected != correction.number {
                    self.network_corrected = correction.number;
                    let [x, y, z] = correction.position;
                    self.pending_coords = Some([x + ORIGIN[0], ORIGIN[1] - z, y]);
                } else if self.pending_coords.is_none() {
                    // Back there: from now on our position counts again.
                    if let Some(session) = &self.network_session {
                        session.corrected(correction.number);
                    }
                }
            }
            self.script_network = sa_lua::client::NetworkView {
                ping: report.round_trip.map_or(0, |r| r.as_millis() as u32),
                loss: report.quality.loss,
                udp: report.quality.udp,
                connected: report.connected && !report.reconnecting,
            };
            if let Some((ms, at)) = report.server_time {
                self.network_clock.observe(ms, at);
            }
            self.menu.network_active = true;
            self.network_peer_ids = report.peers.iter().map(|p| p.id).collect();
            self.script_peers = report.peers.clone();
            self.speech.range = if report.connected {
                report.voice_range
            } else {
                0.0
            };
            self.script_local_id = report.local_id;
            self.menu.network_players = report
                .peers
                .iter()
                .map(|p| {
                    format!(
                        "{}{}{}",
                        p.name,
                        if p.id == report.local_id {
                            " (you)"
                        } else {
                            ""
                        },
                        match p.pose.wanted {
                            0 => String::new(),
                            stars => format!("  wanted {stars}/6"),
                        }
                    )
                })
                .collect();
            self.server_entities.take(&report);
            self.refresh_entity_peers();
            let local_peers = self.local_peers();
            let locals: Vec<_> = local_peers.iter().map(|p| (p.id, p.pose)).collect();
            let local_moved = locals != self.locals_seen;
            let mut actor_peers: std::collections::HashMap<u32, Peer> = report
                .peers
                .iter()
                .filter(|p| p.id != report.local_id)
                .chain(&self.server_entities.peers)
                .chain(&local_peers)
                .map(|p| (p.id, p.clone()))
                .collect();
            if report.revision != self.network_revision
                || self.server_entities.revision != self.server_entities_seen
                || local_moved
            {
                self.server_entities_seen = self.server_entities.revision;
                self.locals_seen = locals;
                self.network_revision = report.revision;
                self.remote_actors
                    .retain(|actor| actor_peers.contains_key(&actor.id));
                for actor in &mut self.remote_actors {
                    actor.target = actor_peers[&actor.id].pose;
                    let time = report.times.get(&actor.id).copied();
                    let entity = self.server_entities.net.get(&actor.id);
                    if let Some(time) = time.or(entity.map(|e| e.1)) {
                        actor.track.push(time, actor.target);
                    }
                }
            }
            // Bound model churn as well as initial allocation: one avatar per
            // frame, and at most one model replacement per peer per second.
            let changed = self.remote_actors.iter().position(|actor| {
                now.duration_since(actor.model_changed) >= Duration::from_secs(1)
                    && self
                        .appearance_indices(actor.target)
                        .is_some_and(|(ped, car)| ped != actor.ped_model || car != actor.car_model)
            });
            if let Some(index) = changed {
                let id = self.remote_actors[index].id;
                if let Some(peer) = actor_peers.get(&id) {
                    if let Some((ped, car)) = self.appearance_indices(peer.pose) {
                        self.ensure_ped_loaded(ped);
                        self.ensure_car_loaded(car);
                    }
                    if let Some(mut actor) = self.make_remote(peer) {
                        let old = &mut self.remote_actors[index];
                        actor.current = old.current;
                        actor.track = std::mem::take(&mut old.track);
                        self.remote_actors[index] = actor;
                        self.network_pose_last = now - Duration::from_secs(1);
                    }
                }
            } else if actor_peers.len() > self.remote_actors.len() {
                // The nearest first.
                for actor in &self.remote_actors {
                    actor_peers.remove(&actor.id);
                }
                let gap =
                    |p: &Peer| Vec3::from_array(p.pose.position).distance_squared(self.position);
                let nearest = actor_peers
                    .values()
                    .min_by(|a, b| gap(a).total_cmp(&gap(b)).then(a.id.cmp(&b.id)));
                if let Some(peer) = nearest {
                    if let Some((ped, car)) = self.appearance_indices(peer.pose) {
                        self.ensure_ped_loaded(ped);
                        self.ensure_car_loaded(car);
                    }
                    if let Some(actor) = self.make_remote(peer) {
                        self.remote_actors.push(actor);
                        self.network_pose_last = now - Duration::from_secs(1);
                    }
                }
            }
        }
        self.move_actors(now, dt);
    }
    /// Move everyone but the player to where they are now, and pose them.
    fn move_actors(&mut self, now: Instant, dt: f32) {
        let carried = self.carried();
        let mut visibility_changed = false;
        for actor in &mut self.remote_actors {
            match actor.track.at(&self.network_clock, now) {
                Some(pose) => actor.current = pose,
                // Servers from before snapshot times.
                None => interpolate(&mut actor.current, actor.target, dt),
            }
            if let Some(own) = self.controlled.get(&actor.id) {
                // Ours to move: no waiting for the server.
                let [x, y, z] = own.position;
                let (position, yaw) = ([x - ORIGIN[0], z, ORIGIN[1] - y], own.heading.to_radians());
                (actor.current.position, actor.current.yaw) = (position, yaw);
                if let Some(car) = &mut actor.current.vehicle {
                    (car.position, car.yaw) = (position, yaw);
                }
            }
            if let Some((_, pose, _)) = carried.iter().find(|(id, ..)| *id == actor.id) {
                (actor.current.position, actor.current.yaw) = (pose.position, pose.yaw);
                if let Some(car) = &mut actor.current.vehicle {
                    *car = *pose;
                }
            }
            let previous_visibility = (actor.ped_visible, actor.car_visible);
            actor.ped_visible = actor.entity != Some(sa_net::entities::EntityKind::Vehicle)
                && !actor.current.driving
                && actor.current.ride.is_none()
                && actor.current.interior == self.interior
                && Vec3::from_array(actor.current.position).distance(self.position) < 300.0;
            actor.car_visible = actor.current.vehicle.is_some_and(|car| {
                car.interior == self.interior
                    && Vec3::from_array(car.position).distance(self.position) < 300.0
            });
            actor.seated_visible = actor.character.is_some()
                && actor.entity.is_none()
                && actor.current.driving
                && actor.car_visible
                && actor.seat.is_some();
            actor.visible = actor.ped_visible || actor.car_visible;
            visibility_changed |= previous_visibility != (actor.ped_visible, actor.car_visible);
        }
        if visibility_changed {
            self.network_pose_last = now - Duration::from_secs(1);
        }
        if let Some(seat) = self.passenger {
            if let Some(car) = self
                .remote_actors
                .iter()
                .find(|a| a.id == seat.owner)
                .and_then(|a| a.current.vehicle)
            {
                self.passenger_car = Some(car);
                let center = Vec3::from_array(car.position) + Vec3::Y;
                let forward = Vec3::new(car.yaw.sin(), 0.0, car.yaw.cos());
                let desired = center - forward * 7.0 + Vec3::Y * 2.5;
                self.position = self
                    .collision
                    .as_ref()
                    .map_or(desired, |world| world.clip_camera(center, desired));
            }
        }
        if now.duration_since(self.network_pose_last) < Duration::from_millis(33) {
            return;
        }
        self.network_pose_last = now;
        let (mut wardrobe, mut posed) = (
            self.pack.wardrobe.take(),
            std::mem::take(&mut self.pack.scratch),
        );
        let card = crate::wardrobe::Card {
            device: &self.device,
            queue: &self.queue,
            image_layout: &self.image_layout,
            sampler: &self.sampler,
            mipmaps: &self.mipmaps,
        };
        for actor in self.remote_actors.iter_mut().filter(|a| a.visible) {
            let pose = actor.current;
            let feet = Vec3::from_array(pose.position);
            let rotation = Quat::from_rotation_y(pose.yaw + std::f32::consts::PI);
            let far = |car: VehiclePose| self.position.distance(car.position.into());
            let level = crate::pack_actors::car_level(&actor.car, pose.vehicle.map_or(0.0, far));
            actor.car_level = level;
            if let Some(car) = pose.vehicle.filter(|car| {
                actor.car_visible
                    && (car_changed(actor.car_render_pose, *car)
                        || actor.paint_rendered != pose.paint)
            }) {
                let feet = Vec3::from_array(car.position);
                let rotation = sa_scene::vehicle::model_rotation(car.yaw, car.pitch, car.roll);
                let place = (rotation, feet + Vec3::Y * actor.clearance);
                let queue = &self.queue;
                let look = Default::default();
                crate::car_damage::place_car(queue, &actor.car, &look, place, pose.paint);
                actor.car_render_pose = Some(car);
                actor.paint_rendered = pose.paint;
            }
            if let (Some(animator), Some(model)) =
                (actor.character.as_mut(), self.pack.characters.as_ref())
            {
                let look = self.pack.looks.get(&actor.id).copied();
                let mut peds = self.script_view.wishes.actors.iter();
                let ped = peds.find(|p| LOCAL_ACTORS + p.id == actor.id);
                let look = look.or_else(|| Some(ped?.look));
                let look = look.or_else(|| {
                    let entity = self.server_entities.entities.get(&actor.id)?;
                    Some(look_of(&entity.model))
                });
                let look = look.unwrap_or_default();
                let doing = match ped {
                    Some(ped) => ped.doing.clone(),
                    None if actor.entity.is_none() => self.scripts.doing(actor.id),
                    None => None,
                };
                let (dt, velocity) = match actor.animated {
                    Some((at, last)) => {
                        let dt = now.duration_since(at).as_secs_f32().max(1e-3);
                        (dt, (feet - last) / dt)
                    }
                    None => (0.0, Vec3::ZERO),
                };
                actor.animated = Some((now, feet));
                animator.act(doing.as_ref(), model, dt);
                let placed = if actor.ped_visible {
                    animator.update(
                        sa_scene::character::Motion {
                            speed: Vec3::new(velocity.x, 0.0, velocity.z).length(),
                            airborne: !(-4.0..2.0).contains(&velocity.y),
                            seated: false,
                        },
                        dt,
                    );
                    Some(crate::pack_actors::standing(pose.yaw, pose.pitch, feet))
                } else if let (true, Some(car), Some(seat)) =
                    (actor.seated_visible, pose.vehicle, actor.seat)
                {
                    animator.update(
                        sa_scene::character::Motion {
                            seated: true,
                            ..Default::default()
                        },
                        dt,
                    );
                    let rotation = sa_scene::vehicle::model_rotation(car.yaw, car.pitch, car.roll);
                    let origin = Vec3::from_array(car.position) + Vec3::Y * actor.clearance;
                    Some((
                        rotation * Quat::from_rotation_y(std::f32::consts::PI),
                        origin + rotation * seat,
                    ))
                } else {
                    None
                };
                if let (Some((rotation, offset)), Some(wardrobe)) = (placed, wardrobe.as_mut()) {
                    let worn = Worn {
                        detail: Worn::detail_at(offset.distance(self.position)),
                        ..crate::pack_actors::worn(look, doing.as_ref())
                    };
                    crate::pack_actors::pose_character(
                        model, animator, &worn, rotation, offset, &mut posed,
                    );
                    wardrobe.dress(&card, &mut actor.ped, &posed);
                }
                continue;
            }
            if let Some((ped, _)) = if !actor.ped_visible {
                None
            } else if actor.ped_model == self.active_ped {
                self.ped.as_ref()
            } else {
                self.ped_catalog
                    .get(actor.ped_model)
                    .and_then(|p| p.as_ref())
            } {
                // Only position comes over the network, so speed and jumps
                // are read from how far the ped moved since the last frame.
                let (dt, velocity) = match actor.animated {
                    Some((at, last)) => {
                        let dt = now.duration_since(at).as_secs_f32().max(1e-3);
                        (dt, (feet - last) / dt)
                    }
                    None => (0.0, Vec3::ZERO),
                };
                actor.animated = Some((now, feet));
                let horizontal = Vec3::new(velocity.x, 0.0, velocity.z).length();
                actor.animator.update(
                    crate::animation::Input {
                        // An old client only says moving or not.
                        speed: if pose.moving && horizontal < 0.15 {
                            crate::locomotion::WALK
                        } else {
                            horizontal
                        },
                        grounded: (-4.0..2.0).contains(&velocity.y),
                        vertical_speed: velocity.y,
                        dead: false,
                        aiming: false,
                    },
                    dt,
                    |name| ped.clip_duration(name),
                );
                if let Ok(posed) = ped.blend_with_clothing(&actor.animator.plays(), pose.clothes) {
                    for (mesh, batch) in posed.iter().zip(&actor.ped) {
                        if mesh.vertices.len() * 9 != batch.base.len() {
                            continue;
                        }
                        let mut raw = Vec::with_capacity(mesh.vertices.len() * 9);
                        for vertex in &mesh.vertices {
                            raw.extend(
                                (rotation * Vec3::from_array(vertex.position) + feet).to_array(),
                            );
                            raw.extend(vertex.uv);
                            raw.extend(vertex.color);
                        }
                        self.queue
                            .write_buffer(&batch.buffer, 0, bytemuck::cast_slice(&raw));
                    }
                }
            }
        }
        (self.pack.wardrobe, self.pack.scratch) = (wardrobe, posed);
    }
    fn spread_network_spawn(&mut self, report: &sa_net::Report) {
        let (Some(world), Some(player)) = (&self.collision, &self.player) else {
            return;
        };
        let base = player.feet;
        for attempt in 0..24 {
            let angle = (report.local_id as f32 + attempt as f32) * 2.399_963;
            let radius = 4.0 + (attempt / 8) as f32 * 2.0;
            let point = base + Vec3::new(angle.cos() * radius, 0.0, angle.sin() * radius);
            if report.peers.iter().any(|p| {
                p.id != report.local_id && Vec3::from_array(p.pose.position).distance(point) < 3.5
            }) {
                continue;
            }
            if let Some(player) = world.standing_at(point, base.y + 1.5) {
                self.position = player.eye();
                self.player = Some(player);
                self.car_at_start();
                self.network_car_spawned = false;
                return;
            }
        }
    }
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn interpolation_takes_short_yaw_arc_and_snaps_teleports_or_vehicle_changes() {
        let mut pose = Pose {
            yaw: 3.1,
            ..Pose::default()
        };
        interpolate(
            &mut pose,
            Pose {
                yaw: -3.1,
                car_model: 4,
                ped_model: 3,
                clothes: 2,
                position: [1.0, 0.0, 0.0],
                ..Pose::default()
            },
            0.02,
        );
        assert!(pose.yaw > 3.1 && pose.yaw < 3.2);
        assert!(pose.position[0] > 0.0 && pose.position[0] < 1.0);
        assert_eq!((pose.car_model, pose.ped_model, pose.clothes), (4, 3, 2));
        let teleport = Pose {
            position: [1000.0, 0.0, 0.0],
            ..Pose::default()
        };
        interpolate(&mut pose, teleport, 0.01);
        assert_eq!(pose, teleport);
        let driving = Pose {
            driving: true,
            ..teleport
        };
        interpolate(&mut pose, driving, 0.01);
        assert_eq!(pose, driving);
    }
}
