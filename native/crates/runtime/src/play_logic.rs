//! Runs a world's Build Mode gameplay (`sa_scene::world_logic`) while it is
//! played: in Build Mode's playtest and when a content pack with a layout is
//! played from the launcher.
//!
//! The logic itself is plain data in `sa-scene`; this module feeds it the
//! player's feet each frame, applies what it asks for (messages, teleports,
//! showing and hiding objects, time and weather) and draws the message and
//! the "E" prompt.
use crate::build_mode::gpu::{render_matrix, Gpu};
use crate::server_entities::LOCAL_ACTORS;
use crate::ui_theme;
use crate::{GpuBatch, State};
use glam::{Quat, Vec3};
use sa_lua::client::LocalActor;
use sa_net::entities::EntityState;
use sa_scene::collision::Player;
use sa_scene::content_pack::AssetResolver;
use sa_scene::lights::Lamp;
use sa_scene::world_layout::{
    blender_to_gltf, euler_degrees, gltf_to_blender, Layout, NodeId, Transform, BLENDER_TO_GLTF,
};
use sa_scene::world_logic::{self, Effect, Logic, Pose, Weather};
use std::collections::{btree_map::Entry, HashMap, HashSet};
use std::time::{Duration, Instant};

pub struct PlayLogic {
    pub logic: Logic,
    /// The layout this gameplay came from.
    layout: Layout,
    /// A pack played from the launcher: the objects gameplay shows and hides
    /// (None in Build Mode's playtest, which draws every object itself).
    objects: Option<PackObjects>,
    message: Option<(String, Instant)>,
    prompt: Option<String>,
    /// Real time of the last step: frame `dt` is capped for physics, so the
    /// checkpoint clock uses the wall clock instead.
    last_step: Option<Instant>,
    /// A server runs this world's gameplay (it sent the world state): zones
    /// and actions are its decisions, and E asks it to use an object.
    remote: bool,
    /// The last clock jump taken from the server.
    last_jump: Option<u32>,
    /// `--smoke-build` over the network: the frame the server took over.
    smoke_remote_since: Option<usize>,
    /// ...and the frame the gate opened (a screenshot is taken after it).
    smoke_opened: Option<usize>,
    /// The world's scripts, when it has some and plays alone (a server runs
    /// them for worlds played on it). Started on the first frame played
    /// without a server, and again if the server goes away.
    scripts: Option<sa_scene::world_scripts::Scripts>,
    scripts_started: bool,
    /// The scripts were told the player joined.
    joined: bool,
    /// Where objects scripts moved are drawn and solid right now.
    placed: HashMap<NodeId, Transform>,
    /// The shared state revision the object colours were last drawn from.
    colors_drawn: Option<u64>,
    /// Copies scripts made that are drawn and solid: copy to the object it
    /// copies.
    copies: std::collections::BTreeMap<NodeId, NodeId>,
    /// Scripts' on-screen text for this player alone, by name.
    hud: std::collections::BTreeMap<String, String>,
    /// Server objects (`CreateObject`) drawn as copies of the world object
    /// with that name, by drawn id.
    server_objects: std::collections::BTreeMap<NodeId, ServerObject>,
    server_objects_revision: Option<u64>,
    /// Those of them that hang on a car (see [`State::sync_attached_objects`]).
    hanging: HashSet<NodeId>,
    /// Props client scripts made in this game only, as they asked for them,
    /// and where they are.
    local_objects: std::collections::BTreeMap<u32, (LocalActor, EntityState)>,
    /// What server objects can look like: the world's objects, then its props.
    known: Vec<sa_scene::world_layout::Node>,
}
struct ServerObject {
    /// The world object it copies.
    source: NodeId,
    /// Where it was made solid, and where it is drawn and solid now.
    made: Transform,
    now: Transform,
    track: sa_net::smooth::Track,
}
/// Lamps farther off than this never light per pixel (metres).
const LAMP_RANGE: f32 = 250.0;
/// Drawn ids of the objects of the server and of client scripts: far above any world or script copy id.
const SERVER_OBJECTS: NodeId = 1 << 48;
/// Ids of a pack's props as objects to copy (see [`State::sync_server_objects`]).
const PROPS: NodeId = 1 << 47;
/// Where each server object is drawn: drawn id -> (the object of `known`
/// with its name or name hash, its transform at the server's position).
fn server_object_nodes<'a>(
    known: &[sa_scene::world_layout::Node],
    entities: impl Iterator<Item = &'a sa_net::entities::EntityState>,
) -> std::collections::BTreeMap<NodeId, (NodeId, Transform)> {
    use sa_net::entities::{EntityKind, ModelRef};
    entities
        .filter(|e| e.kind == EntityKind::Object)
        .filter_map(|e| {
            let source = known.iter().find(|n| {
                n.asset.is_some()
                    && match &e.model {
                        ModelRef::Name(name) => n.name.eq_ignore_ascii_case(name),
                        ModelRef::Hash(hash) => sa_lua::cfxlua::joaat(&n.name) == *hash as i32,
                    }
            })?;
            let at = pack_transform(source.transform, e.position, e.heading);
            Some((SERVER_OBJECTS + u64::from(e.handle), (source.id, at)))
        })
        .collect()
}

/// `base` at a place in world coordinates. The pack's axes are the world's
/// (east, north, up) from another origin.
fn pack_transform(base: Transform, [x, y, z]: [f32; 3], heading: f32) -> Transform {
    let mut at = base;
    at.position = [x - crate::ORIGIN[0], y - crate::ORIGIN[1], z];
    at.rotation[2] = heading;
    at
}
/// A placed object as the smoother takes it.
fn object_pose(at: &Transform) -> sa_net::Pose {
    sa_net::Pose {
        position: at.position,
        yaw: at.rotation[2].to_radians(),
        ..Default::default()
    }
}

/// The rotation in a layout of an object turned like a car's model: cars
/// are drawn half a turn round from objects.
fn hung_rotation(car: Quat) -> [f32; 3] {
    let axes = Quat::from_mat3(&BLENDER_TO_GLTF);
    let turned = car * Quat::from_rotation_y(-std::f32::consts::PI);
    euler_degrees(axes.inverse() * turned * axes)
}

/// The pack's merged scene leaves out objects gameplay can show or hide
/// (`world_logic::switchable`); they are drawn one by one here, and their
/// collision is added to the world as switchable.
struct PackObjects {
    gpu: Gpu,
    resolver: AssetResolver,
    /// Only the switchable objects.
    layout: Layout,
    /// Their solid meshes in render space.
    solid: Vec<(NodeId, Vec<sa_scene::Batch>)>,
}

impl PlayLogic {
    /// Build Mode's playtest of `layout`.
    pub fn playtest(layout: &Layout, resolver: &mut AssetResolver) -> Self {
        let mut play = Self::with(layout, None);
        play.logic
            .set_physics(sa_scene::physics::Physics::new(layout, resolver));
        play
    }
    /// A content pack played from the launcher, from its `folder`.
    pub fn pack(layout: &Layout, folder: &std::path::Path) -> Self {
        let switchable = world_logic::switchable(layout);
        let flags = layout.effective_all();
        let mut resolver = AssetResolver::new(folder);
        let mut objects = Layout {
            nodes: Vec::new(),
            ..layout.clone()
        };
        let mut solid = Vec::new();
        for node in layout.nodes.iter().filter(|n| switchable.contains(&n.id)) {
            if node.asset.is_none() {
                continue;
            }
            if flags.get(&node.id).is_some_and(|f| f.collision) {
                match sa_scene::content_pack::node_model(node, &mut resolver) {
                    Ok(model) => {
                        let (_, batches) = model.transformed(render_matrix(&node.transform));
                        solid.push((node.id, batches));
                    }
                    Err(error) => crate::runtime_log::line(format!(
                        "World gameplay: no collision for {}: {error:#}",
                        node.name
                    )),
                }
            }
            let mut copy = node.clone();
            copy.parent = None;
            objects.nodes.push(copy);
        }
        let physics = sa_scene::physics::Physics::new(layout, &mut resolver);
        let mut play = Self::with(
            layout,
            Some(PackObjects {
                gpu: Gpu::default(),
                resolver,
                layout: objects,
                solid,
            }),
        );
        play.logic.set_physics(physics);
        let props = sa_scene::content_pack::Manifest::read(folder)
            .ok()
            .and_then(|m| sa_scene::pack_props::names(folder, &m.world.props?).ok());
        play.known.extend(
            (PROPS..)
                .zip(props.unwrap_or_default())
                .map(|(id, (name, model))| {
                    let asset = sa_scene::world_layout::AssetRef::Own(model);
                    sa_scene::world_layout::Node::object(id, name, asset, Transform::default())
                }),
        );
        play
    }
    fn with(layout: &Layout, objects: Option<PackObjects>) -> Self {
        Self {
            logic: Logic::new(layout),
            scripts: None,
            scripts_started: false,
            joined: false,
            placed: HashMap::new(),
            hud: Default::default(),
            server_objects: Default::default(),
            server_objects_revision: None,
            hanging: Default::default(),
            local_objects: Default::default(),
            colors_drawn: None,
            copies: Default::default(),
            known: layout.nodes.clone(),
            layout: layout.clone(),
            objects,
            message: None,
            prompt: None,
            last_step: None,
            remote: false,
            last_jump: None,
            smoke_remote_since: None,
            smoke_opened: None,
        }
    }
    /// The glow of the lights of the pack's switchable objects.
    pub fn glows(&self) -> impl Iterator<Item = (NodeId, &GpuBatch)> + '_ {
        self.objects
            .iter()
            .flat_map(|o| o.gpu.lights.iter())
            .filter(|(id, _)| self.logic.visible(**id))
            .flat_map(|(id, light)| light.object.batches.iter().map(move |b| (*id, b)))
    }
    /// Hot reload: take the scripts of `layout` (the same world, edited
    /// while playing) and start them again on the next frame. Everything
    /// else keeps playing: the player, cars, and what the old scripts
    /// changed (moved doors, colours, copies) stay as they are. Scripts on
    /// objects added since the playtest started are left out until the
    /// next playtest. Returns how many scripts will run.
    pub fn reload_scripts(&mut self, layout: &Layout) -> usize {
        self.layout.settings.scripts = layout.settings.scripts.clone();
        for node in &mut self.layout.nodes {
            node.scripts = layout
                .node(node.id)
                .map(|n| n.scripts.clone())
                .unwrap_or_default();
        }
        self.scripts = None;
        self.scripts_started = false;
        sa_scene::world_logic::script_sources(&self.layout).len()
    }
    /// The world settings of the layout being played.
    pub fn settings(&self) -> &sa_scene::world_layout::WorldSettings {
        &self.layout.settings
    }
    /// The pack's switchable objects as they are drawn right now.
    pub fn batches(&self) -> impl Iterator<Item = &GpuBatch> + '_ {
        self.objects
            .iter()
            .flat_map(|o| o.gpu.objects.iter())
            .filter(|(id, object)| self.logic.visible(**id) && !object.placeholder)
            .flat_map(|(_, object)| &object.batches)
    }
    /// The gameplay's own hour, overriding the clock.
    pub fn hour(&self) -> Option<u8> {
        self.logic.hour()
    }
    pub fn weather(&self) -> Option<Weather> {
        self.logic.weather()
    }
    /// The interaction prompt shown right now.
    pub fn prompt(&self) -> Option<&str> {
        self.prompt.as_deref()
    }
    /// The message shown right now.
    pub fn message(&self) -> Option<&str> {
        self.message.as_ref().map(|(text, _)| text.as_str())
    }
}

/// Objects the `--smoke-build` runs use: (id, position) of the first
/// interaction that toggles, the first that teleports, and the first
/// behaviour that sets the time. Made for `content/gameplay-sample`.
pub struct SmokeTargets {
    pub gate: (NodeId, [f32; 3]),
    pub door: (NodeId, [f32; 3]),
    pub night: (NodeId, [f32; 3]),
}
pub fn smoke_targets(layout: &Layout) -> SmokeTargets {
    use world_logic::{Action, Component, Kept};
    let find = |wanted: &dyn Fn(&Component) -> bool| {
        layout
            .nodes
            .iter()
            .find(|n| {
                n.gameplay
                    .as_ref()
                    .and_then(Kept::known)
                    .is_some_and(wanted)
            })
            .map(|n| (n.id, n.transform.position))
            .expect("the smoke world lacks a behaviour it needs (use content/gameplay-sample)")
    };
    let runs = |c: &Component, f: fn(&Action) -> bool| {
        c.action_lists()
            .into_iter()
            .flatten()
            .any(|a| a.known().is_some_and(f))
    };
    SmokeTargets {
        gate: find(&|c| {
            matches!(c, Component::Interact(_)) && runs(c, |a| matches!(a, Action::Toggle { .. }))
        }),
        door: find(&|c| {
            matches!(c, Component::Interact(_)) && runs(c, |a| matches!(a, Action::Teleport { .. }))
        }),
        night: find(&|c| runs(c, |a| matches!(a, Action::SetTime { .. }))),
    }
}

/// A Blender-axes point of the pack in render space.
pub fn blender_to_render(point: [f32; 3]) -> Vec3 {
    crate::build_mode::gpu::render_matrix(&Transform::default())
        .transform_point3(blender_to_gltf(point))
}
/// A render-space point in the pack's Blender axes.
pub fn render_to_blender(point: Vec3) -> [f32; 3] {
    gltf_to_blender(
        crate::build_mode::gpu::render_matrix(&Transform::default())
            .inverse()
            .transform_point3(point),
    )
}
/// Camera yaw facing a Blender heading (0 = north, degrees counter-clockwise).
/// The view looks along (sin yaw, 0, cos yaw), and north is render -Z.
pub fn yaw_for(heading: f32) -> f32 {
    std::f32::consts::PI + heading.to_radians()
}
/// The Blender heading (degrees, 0 = north) a camera yaw faces; the
/// inverse of [`yaw_for`], in -180..180.
pub fn heading_for(yaw: f32) -> f32 {
    let degrees = (yaw - std::f32::consts::PI).to_degrees();
    (degrees + 180.0).rem_euclid(360.0) - 180.0
}
/// Where to put the eye for a spawn at `pose`.
pub fn spawn_eye(pose: &Pose) -> Vec3 {
    blender_to_render(pose.position) + Vec3::Y * 2.0
}

/// Read the layout of a content pack folder, for playing it.
pub fn load_pack(folder: &std::path::Path) -> Option<Layout> {
    let manifest = sa_scene::content_pack::Manifest::read(folder).ok()?;
    let file = manifest.world.layout.as_ref()?;
    let path = sa_scene::content_pack::inside(folder, file).ok()?;
    match Layout::read(&path) {
        // Played with group pivots applied: world transforms only.
        Ok(layout) => Some(layout.resolved()),
        Err(error) => {
            crate::runtime_log::line(format!("World gameplay not loaded: {error:#}"));
            None
        }
    }
}

impl State {
    /// Once a frame while playing: move the logic on and apply its effects.
    pub(crate) fn play_logic_update(&mut self) {
        if self.build_mode_editing() {
            return;
        }
        self.sync_pack_objects();
        let paused = self.menu.page.is_some();
        let Some(play) = &mut self.play_logic else {
            return;
        };
        let now = Instant::now();
        let dt = match play.last_step.replace(now) {
            Some(last) if !paused => (now - last).as_secs_f32().min(1.0),
            _ => 0.0,
        };
        if let Some(hour) = play.hour() {
            self.daycycle.minutes = f32::from(hour.min(23)) * 60.0;
        }
        // Objects scripts move go on moving, here as on the server.
        play.logic.advance(dt);
        self.sync_copies();
        self.sync_moved_objects();
        self.sync_server_objects();
        self.sync_object_colors();
        let Some(play) = &mut self.play_logic else {
            return;
        };
        play.prompt = None;
        // Zones and checkpoints follow the player on foot or in a car;
        // interactions (E) too, when they work from vehicles.
        let at = if self.driving {
            // Where the car touches the ground, as the server measures it.
            self.car
                .as_ref()
                .map(|(car, _)| car.position - Vec3::Y * car.clearance)
        } else if self.walking {
            self.player.as_ref().map(|p| p.feet)
        } else {
            None
        };
        let Some(at) = at else { return };
        let feet = render_to_blender(at);
        play.prompt = play.logic.prompt_for(feet, self.driving);
        if play.remote {
            // The server steps the zones; its state and effects arrive as
            // events (`handle_world_event`).
            if self.network_session.is_none() {
                // The server went away: the world goes on alone, from the
                // start, with its own scripts (and none of the server's
                // text on screen).
                play.remote = false;
                play.logic.set_shared(play.logic.world().shared());
                play.hud.clear();
            }
            return;
        }
        let mut effects = play.logic.step(feet, dt);
        // What happened goes to the world's scripts, and what they ask for
        // is carried out like an action's effects.
        let happened = play.logic.player_mut().take_events();
        let mut lines = Vec::new();
        // Joined to a server that has not sent the world yet: it runs the
        // scripts, so none run here.
        let alone = self.network_session.is_none();
        if alone && !play.scripts_started {
            play.scripts_started = true;
            play.joined = false;
            // Nothing of other scripts stays on screen.
            play.hud.clear();
            play.scripts =
                sa_scene::world_scripts::Scripts::start(&play.layout, play.logic.shared());
        }
        if let Some(scripts) = play.scripts.as_mut().filter(|_| alone) {
            use sa_scene::world_scripts::{self as ws, PlayerInfo};
            let mut events: Vec<_> = happened.into_iter().map(|h| ws::event(1, h)).collect();
            if !play.joined {
                play.joined = true;
                events.insert(0, ws::joined(1));
            }
            let name = match self.menu.player_name.trim() {
                "" => "Player".to_string(),
                name => name.to_string(),
            };
            let players = vec![PlayerInfo {
                id: 1,
                name,
                position: Some(feet),
                driving: self.driving,
            }];
            let hour = (self.daycycle.minutes / 60.0).rem_euclid(24.0) as u8;
            let changes = scripts.tick(
                play.logic.world(),
                play.logic.shared(),
                dt,
                Some(hour),
                players,
                events,
            );
            for (_, change) in changes {
                effects.extend(play.logic.apply_script(change));
            }
            lines = scripts.take_output();
        }
        self.apply_play_effects(effects);
        for line in lines {
            let text = sa_scene::world_scripts::describe(&line);
            match &mut self.build {
                Some(build) if line.error => build.error(text),
                Some(build) => build.info(text),
                None => crate::runtime_log::line(text),
            }
        }
    }

    /// World gameplay events from a server: its shared state for this
    /// instance, and effects for this player. True when the event was one.
    pub(crate) fn handle_world_event(&mut self, name: &str, payload: &str) -> bool {
        use sa_scene::world_logic::{wire, Shared, Snapshot};
        match name {
            wire::STATE_EVENT => {
                let Ok((snapshot,)) = serde_json::from_str::<(Snapshot,)>(payload) else {
                    return true;
                };
                if let Some(play) = &mut self.play_logic {
                    if !play.remote {
                        crate::runtime_log::line("World gameplay: the server runs it");
                        play.hud.clear();
                    }
                    play.remote = true;
                    // The server runs the world's scripts too; they start
                    // here again if it goes away.
                    play.scripts = None;
                    play.scripts_started = false;
                    let shared = Shared::from_snapshot(play.logic.world(), &snapshot);
                    // A running clock that an action made jump.
                    if let Some((number, hour)) = shared.jump() {
                        if play.last_jump != Some(number) {
                            play.last_jump = Some(number);
                            self.daycycle.minutes = f32::from(hour) * 60.0;
                        }
                    }
                    play.logic.set_shared(shared);
                    if let Some(collision) = &mut self.collision {
                        collision.set_hidden(play.logic.hidden_by_actions());
                    }
                }
                true
            }
            wire::EFFECTS_EVENT => {
                let effects: Vec<Effect> = serde_json::from_str::<(Vec<wire::Personal>,)>(payload)
                    .map(|(list,)| list.iter().filter_map(wire::Personal::effect).collect())
                    .unwrap_or_default();
                if self.play_logic.as_ref().is_some_and(|p| p.remote) {
                    self.apply_play_effects(effects);
                }
                true
            }
            _ => false,
        }
    }

    /// Objects scripts coloured are drawn in their colour.
    fn sync_object_colors(&mut self) {
        let Some(play) = &mut self.play_logic else {
            return;
        };
        // Only when the shared state changed.
        let revision = play.logic.shared().revision();
        if play.colors_drawn == Some(revision) {
            return;
        }
        play.colors_drawn = Some(revision);
        let colors: HashMap<NodeId, [f32; 3]> = play
            .logic
            .shared()
            .colors()
            .iter()
            .map(|(id, c)| (*id, *c))
            .collect();
        let tints = match (&mut play.objects, &mut self.build) {
            (Some(objects), _) => &mut objects.gpu.tints,
            (None, Some(build)) => &mut build.gpu.tints,
            (None, None) => return,
        };
        if *tints != colors {
            *tints = colors;
        }
    }

    /// Copies scripts made: drawn and solid like the object they copy (where
    /// they are is up to [`Self::sync_moved_objects`]); destroyed ones go.
    pub(crate) fn sync_copies(&mut self) {
        let Some(play) = &mut self.play_logic else {
            return;
        };
        let now = play.logic.shared().copies();
        if now.is_empty() && play.copies.is_empty() {
            return;
        }
        let missing_collision = self.collision.as_ref().is_some_and(|collision| {
            now.iter().any(|(copy, source)| {
                collision.has_switchable(*source) && !collision.has_switchable(*copy)
            })
        });
        if *now == play.copies && !missing_collision {
            return;
        }
        let now = now.clone();
        let gone: Vec<NodeId> = play
            .copies
            .keys()
            .filter(|id| !now.contains_key(id))
            .copied()
            .collect();
        for id in &gone {
            play.placed.remove(id);
            if let Some(collision) = &mut self.collision {
                collision.remove_switchable(*id);
            }
            match (&mut play.objects, &mut self.build) {
                (Some(objects), _) => objects.layout.nodes.retain(|n| n.id != *id),
                (None, Some(build)) => {
                    build.gpu.copies.remove(id);
                    build.gpu.moved.remove(id);
                }
                (None, None) => {}
            }
        }
        for (copy, source) in &now {
            if !play.copies.contains_key(copy) {
                match (&mut play.objects, &mut self.build) {
                    (Some(objects), _) => {
                        // As placed: where it is goes by its pose.
                        if let Some(node) = play.layout.node(*source) {
                            let mut node = node.clone();
                            node.id = *copy;
                            node.parent = None;
                            node.scripts.clear();
                            node.gameplay = None;
                            node.light = None;
                            objects.layout.nodes.push(node);
                        }
                    }
                    (None, Some(build)) => {
                        build.gpu.copies.insert(*copy, *source);
                    }
                    (None, None) => {}
                }
            }
            // Solid like its source, moved to where it is drawn (a new
            // collision world brings none of the copies).
            let Some(collision) = &mut self.collision else {
                continue;
            };
            if !collision.has_switchable(*copy) && collision.copy_switchable(*source, *copy) {
                if let (Some(at), Some(node)) = (play.placed.get(copy), play.layout.node(*source)) {
                    let matrix = render_matrix(at) * render_matrix(&node.transform).inverse();
                    collision.move_switchable(*copy, matrix);
                }
            }
        }
        play.copies = now;
        if let Some(collision) = &mut self.collision {
            collision.set_hidden(play.logic.hidden_by_actions());
        }
    }

    /// Server objects (`CreateObject` with the name of a world object or of
    /// a prop, or its hash) in a played pack: drawn and solid where the server put them.
    pub(crate) fn sync_server_objects(&mut self) {
        let Some(play) = &mut self.play_logic else {
            return;
        };
        let Some(objects) = &mut play.objects else {
            return;
        };
        let revision = self.server_entities.revision;
        let actors = self.script_view.wishes.actors.iter();
        let locals: Vec<_> = actors.filter(|a| a.kind == 3).collect();
        let before = play.local_objects.len();
        (play.local_objects)
            .retain(|handle, _| locals.iter().any(|a| LOCAL_ACTORS + a.id == *handle));
        let mut changed = play.local_objects.len() != before;
        for asked in locals {
            let handle = LOCAL_ACTORS + asked.id;
            let known = play.local_objects.get(&handle);
            if known.is_some_and(|(before, _)| before == asked) {
                continue;
            }
            changed |= known.is_none();
            let [x, y, z] = asked.position;
            let mut position = asked.position;
            if asked.grounded {
                let at = Vec3::new(x - crate::ORIGIN[0], z, crate::ORIGIN[1] - y);
                let world = self.collision.as_ref();
                // Not there before the ground is loaded.
                let Some(ground) = world.and_then(|w| w.ground_below(at, z + 1.0)) else {
                    continue;
                };
                position[2] = if z - ground < 3.0 { ground } else { z };
            }
            let object = EntityState {
                handle,
                kind: sa_net::entities::EntityKind::Object,
                model: sa_net::entities::ModelRef::Hash(asked.model),
                position,
                heading: asked.heading,
                color: None,
            };
            play.local_objects.insert(handle, (asked.clone(), object));
        }
        if play.server_objects_revision != Some(revision) || changed {
            play.server_objects_revision = Some(revision);
            let locals = play.local_objects.values().map(|(_, object)| object);
            let all = self.server_entities.entities.values().chain(locals);
            let wanted = server_object_nodes(&play.known, all);
            play.server_objects.retain(|id, _| {
                let keep = wanted.contains_key(id);
                if !keep {
                    objects.layout.nodes.retain(|n| n.id != *id);
                    if let Some(collision) = &mut self.collision {
                        collision.remove_switchable(*id);
                    }
                }
                keep
            });
            for (id, (source, at)) in wanted {
                let object = match play.server_objects.entry(id) {
                    Entry::Occupied(entry) => entry.into_mut(),
                    Entry::Vacant(entry) => {
                        let Some(node) = play.known.iter().find(|n| n.id == source) else {
                            continue;
                        };
                        let mut node = node.clone();
                        node.id = id;
                        node.parent = None;
                        node.scripts.clear();
                        node.gameplay = None;
                        node.light = None;
                        node.transform = at;
                        objects.layout.nodes.push(node);
                        entry.insert(ServerObject {
                            source,
                            made: at,
                            now: at,
                            track: Default::default(),
                        })
                    }
                };
                let handle = (id - SERVER_OBJECTS) as u32;
                match self.server_entities.net.get(&handle) {
                    Some((_, time)) => object.track.push(*time, object_pose(&at)),
                    // Older servers: there at once.
                    None => object.track = Default::default(),
                }
            }
        }
        // Where they are at this moment.
        let now = std::time::Instant::now();
        let mut changes = Vec::new();
        for (id, object) in &mut play.server_objects {
            if play.hanging.contains(id) {
                continue;
            }
            let mut to = object.now;
            let handle = (id - SERVER_OBJECTS) as u32;
            match object.track.at(&self.network_clock, now) {
                // Ours to move: no waiting for the server.
                _ if self.controlled.contains_key(&handle) => {
                    let own = &self.controlled[&handle];
                    to = pack_transform(to, own.position, own.heading);
                }
                Some(pose) => {
                    to.position = pose.position;
                    to.rotation[2] = pose.yaw.to_degrees();
                }
                None => {
                    let local = || play.local_objects.get(&handle).map(|(_, object)| object);
                    if let Some(e) = self.server_entities.entities.get(&handle).or_else(local) {
                        to = pack_transform(to, e.position, e.heading);
                    }
                }
            }
            if to != object.now {
                changes.push((*id, object.made, object.now, to));
                object.now = to;
                if let Some(node) = objects.layout.node_mut(*id) {
                    node.transform = to;
                }
            }
        }
        // A newly loaded collision world has none of them yet.
        let Some(collision) = &mut self.collision else {
            return;
        };
        for (id, object) in &mut play.server_objects {
            if play.hanging.contains(id) || collision.has_switchable(*id) {
                continue;
            }
            let Some(node) = play.known.iter().find(|n| n.id == object.source) else {
                continue;
            };
            object.made = object.now;
            let mut node = node.clone();
            node.transform = object.now;
            match sa_scene::content_pack::node_model(&node, &mut objects.resolver) {
                Ok(model) => {
                    let (_, batches) = model.transformed(render_matrix(&object.now));
                    collision.add_switchable(*id, &batches);
                }
                // Not solid, and not tried again every frame.
                Err(_) => collision.add_switchable(*id, &[]),
            }
        }
        self.move_solids(&changes);
    }

    /// Server objects that hang on a car (`AttachEntityToEntity`): drawn right
    /// on it, after it moved this frame, and not solid, or the car would drive
    /// into its own load.
    pub(crate) fn sync_attached_objects(&mut self) {
        let Some(mut play) = self.play_logic.take() else {
            return;
        };
        if let Some(objects) = &mut play.objects {
            play.hanging.clear();
            let carried = match play.server_objects.is_empty() {
                true => Vec::new(),
                false => self.carried(),
            };
            for (handle, pose, turned) in carried {
                let id = SERVER_OBJECTS + NodeId::from(handle);
                let Some(object) = play.server_objects.get_mut(&id) else {
                    continue;
                };
                play.hanging.insert(id);
                object.now.position = gltf_to_blender(Vec3::from_array(pose.position));
                object.now.rotation = hung_rotation(turned);
                if let Some(node) = objects.layout.node_mut(id) {
                    node.transform = object.now;
                }
                objects.gpu.move_model(self, id, object.now);
                if let Some(collision) = &mut self.collision {
                    collision.remove_switchable(id);
                }
            }
        }
        self.play_logic = Some(play);
    }

    /// Objects scripts moved: drawn and solid where they are now. A player
    /// standing on one rides along.
    pub(crate) fn sync_moved_objects(&mut self) {
        let Some(play) = &mut self.play_logic else {
            return;
        };
        let now: HashMap<NodeId, Pose> = play.logic.shared().moved().collect();
        if now.is_empty() && play.placed.is_empty() {
            return;
        }
        // (object, as placed in the layout, where it was drawn, where it is now)
        let mut changes = Vec::new();
        for (id, pose) in &now {
            // A copy is placed where the object it copies was.
            let source = play.copies.get(id).copied().unwrap_or(*id);
            let Some(node) = play.layout.node(source) else {
                continue;
            };
            let mut to = node.transform;
            to.position = pose.position;
            to.rotation[2] = pose.heading;
            let from = play.placed.get(id).copied().unwrap_or(node.transform);
            if from != to {
                changes.push((*id, node.transform, from, to));
                play.placed.insert(*id, to);
            }
        }
        // Back where they were placed (the world was reset).
        let returned: Vec<NodeId> = play
            .placed
            .keys()
            .filter(|id| !now.contains_key(id))
            .copied()
            .collect();
        for id in returned {
            if let (Some(from), Some(node)) = (play.placed.remove(&id), play.layout.node(id)) {
                changes.push((id, node.transform, from, node.transform));
            }
        }
        if changes.is_empty() {
            return;
        }
        match (&mut play.objects, &mut self.build) {
            (Some(objects), _) => {
                for (id, _, _, to) in &changes {
                    if let Some(node) = objects.layout.node_mut(*id) {
                        node.transform = *to;
                    }
                }
            }
            (None, Some(build)) => {
                for (id, base, _, to) in &changes {
                    if to == base {
                        build.gpu.moved.remove(id);
                    } else {
                        build.gpu.moved.insert(*id, *to);
                    }
                }
            }
            (None, None) => {}
        }
        self.move_solids(&changes);
    }
    /// Move objects' collision: (object, where it was made solid, where it
    /// was, where it is now). A player standing on one rides along.
    fn move_solids(&mut self, changes: &[(NodeId, Transform, Transform, Transform)]) {
        if changes.is_empty() {
            return;
        }
        let Some(collision) = &mut self.collision else {
            return;
        };
        let feet = self
            .player
            .as_ref()
            .filter(|_| self.walking)
            .map(|p| p.feet);
        let mut carried = None;
        for (id, base, from, to) in changes {
            let (base, from, to) = (render_matrix(base), render_matrix(from), render_matrix(to));
            if feet.is_some_and(|feet| collision.standing_on(feet) == Some(*id)) {
                carried = Some(to * from.inverse());
            }
            collision.move_switchable(*id, to * base.inverse());
        }
        if let (Some(carry), Some(player)) = (carried, self.player.as_mut()) {
            player.feet = carry.transform_point3(player.feet);
            self.position = player.eye();
        }
    }

    /// A played pack's switchable objects: upload them once, and keep their
    /// collision in the world (a newly loaded world brings its own).
    fn sync_pack_objects(&mut self) {
        let Some(mut play) = self.play_logic.take() else {
            return;
        };
        if let Some(objects) = &mut play.objects {
            let mut problems = Vec::new();
            objects
                .gpu
                .sync(self, &mut objects.resolver, &objects.layout, &mut problems);
            objects
                .gpu
                .sync_lights(self, &objects.layout, &mut problems);
            for problem in problems {
                crate::runtime_log::line(format!(
                    "World gameplay: model failed to load: {problem}"
                ));
            }
            if let Some(collision) = &mut self.collision {
                let mut added = false;
                for (id, batches) in &objects.solid {
                    if !collision.has_switchable(*id) {
                        collision.add_switchable(*id, batches);
                        added = true;
                    }
                }
                if added {
                    collision.set_hidden(play.logic.hidden_by_actions());
                    // Objects scripts moved are solid where they are now.
                    for (id, at) in &play.placed {
                        if let Some(node) = play.layout.node(*id) {
                            let matrix =
                                render_matrix(at) * render_matrix(&node.transform).inverse();
                            collision.move_switchable(*id, matrix);
                        }
                    }
                }
            }
        }
        self.play_logic = Some(play);
    }

    /// `--smoke-build` on a pack played without Build Mode: the gate opens
    /// (not drawn, not solid) and closes, and the front door teleports.
    /// One rendered frame; true when it has passed.
    pub(crate) fn play_logic_smoke(
        &mut self,
        frame: usize,
        captures: Option<&std::path::Path>,
    ) -> bool {
        let play = self
            .play_logic
            .as_ref()
            .expect("--smoke-build needs a content pack with gameplay");
        let SmokeTargets { gate, door, .. } = smoke_targets(&play.layout);
        // The gate's own batches (scripted objects are drawn one by one too).
        let drawn = |state: &State| {
            let play = state.play_logic.as_ref().unwrap();
            play.objects.as_ref().map_or(0, |o| {
                o.gpu
                    .objects
                    .get(&gate.0)
                    .filter(|_| play.logic.visible(gate.0))
                    .map_or(0, |object| object.batches.len())
            })
        };
        let capture = |state: &mut State, name: &str| {
            if let Some(dir) = captures {
                state.capture_next = Some(dir.join(name));
            }
        };
        // A menu shown on a first start would take the E key: keep it shut.
        self.menu.page = None;
        if self.network_session.is_some() {
            return self.play_logic_smoke_remote(frame, captures);
        }
        match frame {
            1 => self.capture(false),
            10 => self.smoke_stand_at(gate.1),
            14 => {
                assert!(drawn(self) > 0, "the gate is not drawn on its own");
                assert!(self.interact_play_logic(), "E did nothing at the gate");
                let play = self.play_logic.as_ref().unwrap();
                assert!(!play.logic.visible(gate.0), "the gate did not open");
                assert_eq!(drawn(self), 0, "the open gate is still drawn");
                assert!(
                    self.collision.as_ref().unwrap().has_switchable(gate.0),
                    "the gate was never solid"
                );
                assert!(
                    self.smoke_walks_through(gate.1),
                    "the open gate still blocks the way"
                );
            }
            20 => capture(self, "pack-gate-open.png"),
            24 => {
                assert!(self.interact_play_logic(), "E did nothing at the open gate");
                assert!(drawn(self) > 0, "the closed gate is not drawn");
                assert!(
                    !self.smoke_walks_through(gate.1),
                    "the closed gate lets the player through"
                );
                capture(self, "pack-gate-closed.png");
            }
            // A script's copy of the gate, 6 m east: drawn on its own and
            // solid; destroyed, it goes.
            26 => {
                let play = self.play_logic.as_mut().unwrap();
                let id = play.logic.shared().next_copy();
                play.logic.apply_script(world_logic::ScriptChange::Copy {
                    source: gate.0,
                    id,
                    pose: Pose {
                        position: [gate.1[0] + 6.0, gate.1[1], gate.1[2]],
                        heading: 0.0,
                    },
                });
                assert!(
                    play.logic.shared().copies().contains_key(&id),
                    "the gate could not be copied"
                );
            }
            29 => {
                let play = self.play_logic.as_ref().unwrap();
                let id = *play.logic.shared().copies().keys().next().unwrap();
                let objects = play.objects.as_ref().unwrap();
                assert!(
                    objects
                        .gpu
                        .objects
                        .get(&id)
                        .is_some_and(|o| !o.batches.is_empty()),
                    "the gate's copy is not drawn"
                );
                assert!(
                    self.collision.as_ref().unwrap().has_switchable(id),
                    "the gate's copy is not solid"
                );
                capture(self, "pack-copy.png");
                let play = self.play_logic.as_mut().unwrap();
                play.logic
                    .apply_script(world_logic::ScriptChange::Destroy(id));
            }
            32 => {
                let play = self.play_logic.as_ref().unwrap();
                let copy = world_logic::COPY_BASE;
                assert!(play.logic.shared().copies().is_empty());
                assert!(
                    !play
                        .objects
                        .as_ref()
                        .unwrap()
                        .gpu
                        .objects
                        .contains_key(&copy),
                    "the destroyed copy is still drawn"
                );
                assert!(
                    !self.collision.as_ref().unwrap().has_switchable(copy),
                    "the destroyed copy is still solid"
                );
            }
            30 => self.smoke_stand_at(door.1),
            34 => {
                let before = self.player.as_ref().unwrap().feet;
                assert!(self.interact_play_logic(), "E did nothing at the door");
                let after = self.player.as_ref().unwrap().feet;
                assert!(
                    before.distance(after) > 20.0,
                    "the door did not teleport the player"
                );
            }
            40 => capture(self, "pack-inside.png"),
            45 => return true,
            _ => {}
        }
        false
    }

    /// `--smoke-build` joined to a server that runs the world: E at the gate
    /// asks the server, and the gate opens only when its state says so.
    fn play_logic_smoke_remote(
        &mut self,
        frame: usize,
        captures: Option<&std::path::Path>,
    ) -> bool {
        let play = self
            .play_logic
            .as_mut()
            .expect("--smoke-build needs a content pack with gameplay");
        let SmokeTargets { gate, .. } = smoke_targets(&play.layout);
        assert!(frame < 3000, "the server never ran the world's gameplay");
        let since = match (play.remote, play.smoke_remote_since) {
            (false, _) => return false,
            (true, Some(since)) => since,
            (true, None) => {
                println!("Remote smoke: the server runs the world (frame {frame})");
                *play.smoke_remote_since.insert(frame)
            }
        };
        match frame - since {
            5 => {
                self.capture(false);
                self.smoke_stand_at(gate.1);
            }
            // Give the server time to see where we stand.
            60 => assert!(self.interact_play_logic(), "E did not ask the server"),
            61..=1200 => {
                let play = self.play_logic.as_mut().unwrap();
                if let Some(opened) = play.smoke_opened {
                    // The screenshot was taken on the frames in between.
                    return frame >= opened + 3;
                }
                if !play.logic.visible(gate.0) {
                    // The world's scripts run on the server: its lift
                    // reaches this game as a move.
                    if let Some(lift) = play.layout.nodes.iter().find(|n| n.name == "Lift") {
                        assert!(
                            play.logic.shared().moved().any(|(id, _)| id == lift.id),
                            "the server's lift script did not reach this game"
                        );
                        assert!(
                            play.placed.contains_key(&lift.id),
                            "the lift is not drawn where it is"
                        );
                        println!("Remote smoke: the server's lift script moves the lift here too");
                    }
                    play.smoke_opened = Some(frame);
                    println!(
                        "Remote smoke: the server opened the gate {} frames after E",
                        frame - since - 60
                    );
                    assert!(
                        self.smoke_walks_through(gate.1),
                        "the gate opened but still blocks"
                    );
                    if let Some(dir) = captures {
                        self.capture_next = Some(dir.join("remote-gate-open.png"));
                    }
                }
            }
            1201.. => panic!("the server did not open the gate"),
            _ => {}
        }
        false
    }

    /// Walk a test player west through a gate standing at `at` (Blender axes):
    /// true when it gets past. The real player is not moved.
    fn smoke_walks_through(&self, at: [f32; 3]) -> bool {
        let collision = self.collision.as_ref().unwrap();
        let start = blender_to_render([at[0] + 1.5, at[1], at[2]]) + Vec3::Y * 2.0;
        let mut walker = Player::spawn(collision, start);
        for _ in 0..90 {
            walker.step(collision, Vec3::NEG_X * 3.0, false, 1.0 / 60.0);
        }
        walker.feet.x < blender_to_render(at).x - 0.5
    }

    /// The interact key: true when the world's gameplay used it.
    pub(crate) fn interact_play_logic(&mut self) -> bool {
        if !(self.walking || self.driving) || self.menu.page.is_some() {
            return false;
        }
        let driving = self.driving;
        let at = if driving {
            self.car
                .as_ref()
                .map(|(car, _)| car.position - Vec3::Y * car.clearance)
        } else {
            self.player.as_ref().map(|p| p.feet)
        };
        let (Some(play), Some(at)) = (&mut self.play_logic, at) else {
            return false;
        };
        let feet = render_to_blender(at);
        if play.remote {
            // The server checks we stand there and decides.
            let (Some(node), Some(session)) =
                (play.logic.interaction(feet, driving), &self.network_session)
            else {
                return false;
            };
            let _ = session.trigger(
                None,
                sa_scene::world_logic::wire::USE_EVENT,
                &format!("[{node}]"),
            );
            return true;
        }
        let Some(effects) = play.logic.interact_for(feet, driving) else {
            return false;
        };
        self.apply_play_effects(effects);
        true
    }

    fn apply_play_effects(&mut self, effects: Vec<Effect>) {
        let mut visibility_changed = false;
        for effect in effects {
            match effect {
                Effect::Message { text, seconds } => {
                    if let Some(play) = &mut self.play_logic {
                        crate::runtime_log::line(format!("World message: {text}"));
                        play.message =
                            Some((text, Instant::now() + Duration::from_secs_f32(seconds)));
                    }
                }
                Effect::Teleport(pose) if self.driving => {
                    // The car goes along, with the player at the wheel and
                    // its damage as it was, when there is room for it.
                    let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) else {
                        continue;
                    };
                    let yaw = yaw_for(pose.heading);
                    if car.teleport(world, spawn_eye(&pose), yaw) {
                        self.car_render_pose = None;
                        self.position = car.position;
                        self.yaw = yaw;
                        if let Some(play) = &mut self.play_logic {
                            play.logic.player_mut().moved();
                        }
                    } else if let Some(play) = &mut self.play_logic {
                        play.message = Some((
                            "No room for the car there".into(),
                            Instant::now() + Duration::from_secs(3),
                        ));
                    }
                }
                Effect::Teleport(pose) => {
                    if let Some(play) = &mut self.play_logic {
                        play.logic.player_mut().moved();
                    }
                    if let Some(collision) = &self.collision {
                        let player = Player::spawn(collision, spawn_eye(&pose));
                        self.position = player.eye();
                        self.player = Some(player);
                    }
                    self.yaw = yaw_for(pose.heading);
                    self.pitch = 0.0;
                }
                Effect::Visibility { .. } => visibility_changed = true,
                // A running clock jumps to the hour; a fixed one is set from
                // the logic every frame.
                Effect::Time(hour) => self.daycycle.minutes = f32::from(hour) * 60.0,
                Effect::Weather(_) => {}
                Effect::Hud { key, text } => {
                    if let Some(play) = &mut self.play_logic {
                        world_logic::set_hud(&mut play.hud, &key, text.as_deref());
                    }
                }
                Effect::HudClear => {
                    if let Some(play) = &mut self.play_logic {
                        play.hud.clear();
                    }
                }
            }
        }
        // Hidden objects (an opened door) let the player through.
        if let (true, Some(play), Some(collision)) =
            (visibility_changed, &self.play_logic, &mut self.collision)
        {
            collision.set_hidden(play.logic.hidden_by_actions());
        }
    }

    /// Is a Build Mode object shown right now while playtesting?
    pub(crate) fn play_logic_visible(&self, node: NodeId) -> Option<bool> {
        self.play_logic.as_ref().map(|p| p.logic.visible(node))
    }

    /// The world's weather right now (Build Mode while editing previews the
    /// world setting).
    /// Lights of Build Mode objects and of a played pack's switchable
    /// objects (the pack's other lights are part of its world batches).
    pub(crate) fn creator_glows(&self) -> impl Iterator<Item = (NodeId, &GpuBatch)> + '_ {
        let build = self.build.iter().flat_map(move |build| {
            build
                .gpu
                .lights
                .iter()
                .filter(move |(id, _)| {
                    if build.playtesting {
                        self.play_logic_visible(**id)
                            .unwrap_or_else(|| build.doc.layout.effective_visible(**id))
                    } else {
                        build.doc.layout.effective_visible(**id)
                    }
                })
                .flat_map(|(id, light)| light.object.batches.iter().map(move |b| (*id, b)))
        });
        build.chain(self.play_logic.iter().flat_map(PlayLogic::glows))
    }

    /// The lamps nearest the camera, for lighting per pixel, and how far out
    /// they do so: they fade there, and painted pools of light take over. By
    /// day only those that follow music shine. Lights of hidden objects are
    /// off; moved objects take theirs along. The lamps that are part of the
    /// loaded world (`State::lamps`) come on top of the objects drawn one by
    /// one: all of them in Build Mode, else those gameplay can switch.
    pub(crate) fn point_lights(&self, eye: Vec3, night: bool) -> (Vec<Lamp>, f32) {
        let objects: Option<(&Layout, &dyn Fn(NodeId) -> bool)> =
            match (&self.build, &self.play_logic) {
                (Some(build), _) if !build.playtesting => Some((&build.doc.layout, &|id| {
                    build.doc.layout.effective_visible(id)
                })),
                (Some(build), Some(play)) => Some((&build.doc.layout, &|id| {
                    play.logic.visible(id) && build.doc.layout.effective_visible(id)
                })),
                (None, Some(play)) => match &play.objects {
                    Some(objects) => Some((&objects.layout, &|id| play.logic.visible(id))),
                    None => None,
                },
                _ => None,
            };
        let placed = self.play_logic.as_ref().map(|p| &p.placed);
        let objects = objects.into_iter().flat_map(|(layout, visible)| {
            layout.nodes.iter().filter_map(move |node| {
                let light = node.light.as_ref().filter(|_| visible(node.id))?;
                let transform = placed
                    .and_then(|p| p.get(&node.id))
                    .copied()
                    .unwrap_or(node.transform);
                Lamp::of(light, render_matrix(&transform))
            })
        });
        let far = |lamp: &Lamp| lamp.position.distance(eye);
        let mut lamps: Vec<Lamp> = objects
            .chain(self.lamps.iter().copied())
            .filter(|lamp| (night || lamp.follows.is_some()) && far(lamp) < LAMP_RANGE)
            .collect();
        lamps.sort_by(|a, b| far(a).total_cmp(&far(b)));
        let range = lamps.get(crate::MAX_POINT_LIGHTS).map_or(LAMP_RANGE, far);
        lamps.truncate(crate::MAX_POINT_LIGHTS);
        (lamps, range)
    }

    /// The colour look of the world being built or played.
    pub(crate) fn world_look(&self) -> Option<sa_scene::world_layout::WorldLook> {
        match (&self.build, &self.play_logic) {
            (Some(build), _) => build.doc.layout.settings.look,
            (None, Some(play)) => play.settings().look,
            (None, None) => None,
        }
    }

    /// The world's own fog, sky colour and brightness, over the time and
    /// weather's lighting.
    pub(crate) fn apply_world_environment(&self, lighting: &mut crate::daycycle::Lighting) {
        let settings = match (&self.build, &self.play_logic) {
            (Some(build), _) => &build.doc.layout.settings,
            (None, Some(play)) => play.settings(),
            (None, None) => return,
        };
        if let Some(fog) = settings.fog {
            lighting.fog *= fog.clamp(0.2, 10.0);
        }
        if let Some(sky) = settings.sky {
            lighting.sky = Vec3::from_array(sky).clamp(Vec3::ZERO, Vec3::ONE);
            lighting.own_sky = Some(lighting.sky);
        }
        if let Some(brightness) = settings.brightness {
            lighting.brightness = brightness.clamp(0.3, 1.5);
            lighting.ambient *= lighting.brightness;
        }
    }

    pub(crate) fn world_weather(&self) -> Option<Weather> {
        if let Some(build) = self.build.as_ref().filter(|b| !b.playtesting) {
            return build
                .doc
                .layout
                .settings
                .weather
                .as_deref()
                .and_then(Weather::parse);
        }
        self.play_logic.as_ref().and_then(PlayLogic::weather)
    }

    /// The message and the interaction prompt, over the game.
    pub(crate) fn play_logic_ui(&mut self, ctx: &egui::Context, scale: f32) {
        if self.menu.page.is_some() || self.build_mode_editing() {
            return;
        }
        let panel = |ui: &mut egui::Ui, text: egui::RichText| {
            // Short lines stay on one line; long messages wrap at a readable width.
            let wrap = if text.text().chars().count() > 60 {
                ui.set_max_width(640.0 * scale);
                egui::TextWrapMode::Wrap
            } else {
                egui::TextWrapMode::Extend
            };
            egui::Frame::new()
                .fill(ui_theme::glass())
                .corner_radius(10.0)
                .inner_margin(egui::Margin::symmetric(16, 10))
                .show(ui, |ui| ui.add(egui::Label::new(text).wrap_mode(wrap)));
        };
        let world = self.play_logic.as_ref().and_then(|p| p.prompt.as_deref());
        let entity = self.entity_prompt.as_ref().map(|(_, label)| label.as_str());
        if let Some(prompt) = world.or(entity) {
            egui::Area::new("world-prompt".into())
                .anchor(egui::Align2::CENTER_BOTTOM, [0.0, -150.0 * scale])
                .interactable(false)
                .fade_in(false)
                .show(ctx, |ui| {
                    panel(
                        ui,
                        egui::RichText::new(format!("E   {prompt}"))
                            .size(17.0 * scale)
                            .color(ui_theme::TEXT),
                    )
                });
        }
        let Some(play) = &mut self.play_logic else {
            return;
        };
        if play
            .message
            .as_ref()
            .is_some_and(|(_, until)| Instant::now() >= *until)
        {
            play.message = None;
        }
        if let Some((text, _)) = &play.message {
            egui::Area::new("world-message".into())
                .anchor(egui::Align2::CENTER_CENTER, [0.0, -120.0 * scale])
                .interactable(false)
                .fade_in(false)
                .show(ctx, |ui| {
                    panel(
                        ui,
                        egui::RichText::new(text)
                            .size(22.0 * scale)
                            .color(ui_theme::TEXT),
                    )
                });
            ctx.request_repaint_after(Duration::from_millis(250));
        }
        // Scripts' on-screen text: the world's lines, then the player's own.
        let lines: Vec<(&String, &String)> = play
            .logic
            .shared()
            .hud()
            .iter()
            .chain(play.hud.iter())
            .collect();
        if !lines.is_empty() {
            egui::Area::new("world-hud".into())
                .anchor(egui::Align2::LEFT_CENTER, [24.0 * scale, -60.0 * scale])
                .interactable(false)
                .fade_in(false)
                .show(ctx, |ui| {
                    egui::Frame::new()
                        .fill(ui_theme::glass())
                        .corner_radius(10.0)
                        .inner_margin(egui::Margin::symmetric(14, 10))
                        .show(ui, |ui| {
                            ui.set_max_width(420.0 * scale);
                            for (_, text) in lines {
                                ui.add(
                                    egui::Label::new(
                                        egui::RichText::new(text.as_str())
                                            .size(17.0 * scale)
                                            .color(ui_theme::TEXT),
                                    )
                                    .wrap_mode(egui::TextWrapMode::Wrap),
                                );
                            }
                        });
                });
        }
    }
}

#[cfg(test)]
mod heading_tests {
    #[test]
    fn server_objects_copy_the_world_object_with_that_name() {
        use sa_net::entities::{EntityKind, EntityState, ModelRef};
        use sa_scene::world_layout::{Layout, Node, Transform};
        let mut layout = Layout::default();
        let size = Transform {
            scale: [2.0; 3],
            ..Default::default()
        };
        layout.nodes.push(Node::object(
            7,
            "Crate",
            sa_scene::world_layout::AssetRef::Builtin("cube".into()),
            size,
        ));
        layout.nodes.push(Node::group(8, "Empty"));
        let entity = |handle, kind, model: ModelRef| EntityState {
            handle,
            kind,
            model,
            position: [2510.0, -1650.0, 3.0],
            heading: 90.0,
            color: None,
        };
        let entities = [
            entity(1, EntityKind::Object, ModelRef::Name("crate".into())),
            entity(
                2,
                EntityKind::Object,
                ModelRef::Hash(i64::from(sa_lua::cfxlua::joaat("Crate"))),
            ),
            entity(3, EntityKind::Object, ModelRef::Name("Empty".into())),
            entity(4, EntityKind::Object, ModelRef::Name("missing".into())),
            entity(5, EntityKind::Vehicle, ModelRef::Name("Crate".into())),
        ];
        let nodes = super::server_object_nodes(&layout.nodes, entities.iter());
        assert_eq!(nodes.len(), 2, "{nodes:?}");
        let (source, at) = nodes[&(super::SERVER_OBJECTS + 1)];
        assert_eq!(source, 7);
        assert_eq!(at.position, [10.0, 20.0, 3.0]);
        assert_eq!(at.rotation[2], 90.0);
        assert_eq!(at.scale, [2.0; 3], "keeps the world object's size");
        assert!(nodes.contains_key(&(super::SERVER_OBJECTS + 2)));
    }
    #[test]
    fn a_load_turns_and_tips_with_its_truck() {
        use sa_scene::vehicle::model_rotation;
        use sa_scene::world_layout::Transform;
        let [x, y, z] = super::hung_rotation(model_rotation(90f32.to_radians(), 0.0, 0.0));
        assert!(x.abs() < 0.01 && y.abs() < 0.01 && (z - 90.0).abs() < 0.01);
        let truck = model_rotation(0.7, 0.2, -0.1);
        let load = Transform {
            rotation: super::hung_rotation(truck),
            ..Default::default()
        };
        // Its top points where the truck's does, its front away from it.
        for (axis, sign) in [(glam::Vec3::Y, 1.0), (glam::Vec3::Z, -1.0)] {
            let drawn = load.matrix().transform_vector3(axis);
            assert!(drawn.distance(truck * axis * sign) < 1e-3, "{axis} {drawn}");
        }
    }
    #[test]
    fn heading_and_yaw_round_trip() {
        for heading in [-170.0f32, -90.0, 0.0, 45.0, 90.0, 179.0] {
            let back = super::heading_for(super::yaw_for(heading));
            assert!((back - heading).abs() < 1e-3, "{heading} -> {back}");
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use sa_scene::world_layout::Script;

    #[test]
    fn hot_reload_takes_the_edited_scripts_and_starts_them_again() {
        let mut layout = Layout::default();
        layout.settings.scripts = vec![Script::new("Hello", "print('one')")];
        let mut play = PlayLogic::with(&layout, None);
        play.scripts_started = true;
        layout.settings.scripts = vec![
            Script::new("Hello", "print('two')"),
            Script::new("Score", "print('score')"),
        ];
        assert_eq!(play.reload_scripts(&layout), 2);
        assert!(!play.scripts_started, "the next frame starts them");
        assert_eq!(play.layout.settings.scripts[0].source, "print('two')");
        let mut off = Script::new("Score", "print('score')");
        off.enabled = false;
        layout.settings.scripts = vec![off];
        assert_eq!(play.reload_scripts(&layout), 0);
    }
}
