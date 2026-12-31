use anyhow::{Context, Result};
use glam::{Mat4, Quat, Vec3};
use sa_scene::{
    collision::{CollisionWorld, Player},
    Scene,
};
use std::{collections::HashSet, path::PathBuf, sync::Arc, time::Instant};
mod animation;
mod browser;
mod build_mode;
mod capture;
mod car_contacts;
mod car_damage;
mod chat;
mod client_scripts;
mod controller;
mod crowd;
mod culling;
mod daycycle;
mod discord;
mod gameplay_audio;
mod gps;
mod gpu_times;
mod locomotion;
mod measure;
mod menu;
mod mesh;
mod metrics;
mod mipmaps;
mod multiplayer;
mod music;
mod natural;
mod pack_actors;
mod pickups;
mod play_logic;
mod police;
mod postprocess;
mod progress;
mod rain;
mod runtime_log;
mod screens;
mod script_ui;
mod script_view;
mod server_entities;
mod server_events;
mod session_resources;
mod settings;
mod shadow;
mod shared_traffic;
mod skids;
mod streaming;
mod temporal;
mod traffic;
mod trailer;
mod tyre_smoke;
#[path = "../../../ui/theme.rs"]
mod ui_theme;
mod upload;
mod voice_chat;
mod wanted;
mod wardrobe;
mod weapons;
mod web_ui;
mod zones;
use streaming::{Streamer, DESTINATIONS, ORIGIN, RADIUS};
use wgpu::util::DeviceExt;
use winit::{
    application::ApplicationHandler,
    event::{DeviceEvent, ElementState, MouseButton, WindowEvent},
    event_loop::{ActiveEventLoop, ControlFlow, EventLoop},
    keyboard::{KeyCode, PhysicalKey},
    window::{CursorGrabMode, Window, WindowId},
};

struct GpuBatch {
    bounds: Option<culling::Bounds>,
    texture_key: String,
    buffer: wgpu::Buffer,
    count: u32,
    /// The triangles as numbers of corners; none if each has its own.
    index: Option<wgpu::Buffer>,
    texture: wgpu::BindGroup,
    /// Nothing in it is see-through, so nobody has to look for holes.
    solid: bool,
    alpha: bool,
    animated: bool,
    uv_animation: Option<Arc<sa_assets::uvanim::UvAnimation>>,
    base: Vec<f32>,
    /// Where a car's part is, as its vertices stay where they were made.
    place: Option<car_damage::Placed>,
    /// The door, wheel or panel of a car this batch draws.
    piece: Option<sa_scene::vehicle::RigPiece>,
    /// How simple a shape this is, for cars that have more than one.
    level: u8,
    /// A named custom-map door, independent of the car rig.
    map_door: Option<MapDoorState>,
    /// What of a character file `index` holds the triangles of.
    pieces: Vec<u32>,
}
impl GpuBatch {
    /// `still` is the place of all that is not a car.
    fn draw(&self, pass: &mut wgpu::RenderPass<'_>, still: &wgpu::Buffer) {
        pass.set_vertex_buffer(0, self.buffer.slice(..));
        if let Some(place) = &self.place {
            pass.set_vertex_buffer(1, place.slice());
        }
        match &self.index {
            Some(index) => {
                pass.set_index_buffer(index.slice(..), wgpu::IndexFormat::Uint32);
                pass.draw_indexed(0..self.count, 0, 0..1);
            }
            None => pass.draw(0..self.count, 0..1),
        }
        if self.place.is_some() {
            pass.set_vertex_buffer(1, still.slice(..));
        }
    }
}
/// A picture on the graphics card.
#[derive(Clone)]
struct Picture {
    group: wgpu::BindGroup,
    /// It has no holes.
    solid: bool,
}
struct MapDoorState {
    id: String,
    pivot: Vec3,
    bounds: [[f32; 3]; 2],
    door: u8,
    angle: f32,
    target: f32,
}
impl From<sa_scene::MapDoor> for MapDoorState {
    fn from(door: sa_scene::MapDoor) -> Self {
        Self {
            id: door.id,
            pivot: Vec3::from_array(door.pivot),
            bounds: door.bounds,
            door: door.door,
            angle: 0.0,
            target: 0.0,
        }
    }
}
const HEADLIGHT_VERTICES: usize = 18;
/// Lamps that light surfaces per pixel at once (nearest first).
const MAX_POINT_LIGHTS: usize = 32;
/// Cars whose headlights shine at once (nearest first).
const MAX_BEAMS: usize = 6;
/// How far headlights reach, in metres.
const BEAM_REACH: f32 = 45.0;
/// A car with its lights on.
struct Beam {
    position: Vec3,
    forward: Vec3,
    /// From its middle to the lamps and to the ground.
    nose: f32,
    clearance: f32,
}
impl Beam {
    fn new(position: Vec3, yaw: f32, pitch: f32, size: [f32; 3], clearance: f32) -> Self {
        Self {
            position,
            forward: sa_scene::vehicle::model_rotation(yaw, pitch, 0.0) * Vec3::NEG_Z,
            nose: (size[1] - 0.05).clamp(0.5, 6.0),
            clearance,
        }
    }
    fn lamps(&self) -> Vec3 {
        self.position + self.forward * self.nose
    }
}
/// A light pool on the road ahead of the car and two coronas at its nose,
/// in the corona/pool vertex encoding of `sa_scene::lights`. The pool is only
/// seen where lamps do not light per pixel.
fn headlight_vertices(car: &Beam) -> [sa_scene::Vertex; HEADLIGHT_VERTICES] {
    let forward = car.forward;
    let side = Vec3::new(forward.z, 0.0, -forward.x).normalize_or_zero();
    let ground = car.position - Vec3::Y * (car.clearance - 0.05);
    let warm = [1.0, 0.92, 0.75, 1.0];
    let corners = [
        [-1.0, -1.0],
        [1.0, -1.0],
        [1.0, 1.0],
        [-1.0, -1.0],
        [1.0, 1.0],
        [-1.0, 1.0],
    ];
    let mut out = [sa_scene::Vertex::default(); HEADLIGHT_VERTICES];
    for (vertex, [x, z]) in out.iter_mut().zip(corners) {
        // 3 m wide at the bumper widening to 6 m, reaching 16 m ahead.
        let along = 2.0 + (z + 1.0) * 7.0;
        let half = 1.5 + (z + 1.0) * 0.75;
        *vertex = sa_scene::Vertex {
            position: (ground + forward * along + side * (x * half)).to_array(),
            uv: [x, z * 0.6 - 0.4],
            color: warm,
        };
    }
    for (lamp, offset) in [-0.65, 0.65].into_iter().enumerate() {
        let centre = car.lamps() + side * offset;
        for (i, [x, y]) in corners.into_iter().enumerate() {
            out[6 + lamp * 6 + i] = sa_scene::Vertex {
                position: centre.to_array(),
                uv: [x * 0.4, y * 0.4],
                color: warm,
            };
        }
    }
    out
}
/// Ground wetness after `dt` seconds of `rain`: soaks within a few seconds of
/// rain starting and takes about two minutes to dry once it stops.
fn dampen(wetness: f32, rain: f32, dt: f32) -> f32 {
    let rain = rain.clamp(0.0, 1.0);
    if rain > wetness {
        (wetness + dt / 4.0).min(rain)
    } else {
        (wetness - dt / 120.0).max(rain)
    }
}
/// Which door a ped at `offset` from a car uses: "lhs" on the driver's
/// side, the side `Car::exit_player` tries first, otherwise "rhs".
fn door_side(car_yaw: f32, offset: Vec3) -> &'static str {
    let driver = Vec3::new(car_yaw.cos(), 0.0, -car_yaw.sin());
    if offset.dot(driver) >= 0.0 {
        "lhs"
    } else {
        "rhs"
    }
}
/// The front door on a `door_side`: the driver's door on "lhs".
fn door_index(side: &str) -> usize {
    usize::from(side != "lhs")
}
/// Corona and light-pool batches, drawn by their own additive pipelines.
fn is_glow(batch: &GpuBatch) -> bool {
    batch.texture_key == sa_scene::lights::CORONA_KEY
        || batch.texture_key == sa_scene::lights::POOL_KEY
}
fn is_painted_sky(batch: &GpuBatch) -> bool {
    batch.texture_key.starts_with(sa_scene::gltf_model::SKY_KEY)
}
/// Room for the longest car round its middle, in metres.
const CAR_REACH: f32 = 8.0;
/// For somebody round their feet, with what they hold.
const PERSON_REACH: f32 = 3.0;
/// Who looks at the world: the camera, or the sun for its shadows.
struct Eyes<'a> {
    frustum: &'a culling::Frustum,
    /// Shadows show less than the camera does: nearby cars throw that of
    /// their simpler shape.
    simple: bool,
    /// The sharp shadow square, when what throws its shadow there is left out.
    besides: Option<&'a Mat4>,
}
impl<'a> Eyes<'a> {
    fn camera(frustum: &'a culling::Frustum) -> Self {
        Self {
            frustum,
            simple: false,
            besides: None,
        }
    }
    /// Is anything within `reach` of `at` to be drawn?
    fn see(&self, at: Vec3, reach: f32) -> bool {
        // Well inside, as the far square is a few frames older than the near.
        let inside = |light: &Mat4| {
            let place = light.project_point3(at).truncate().abs();
            place.max_element() + reach / shadow::NEAR_RADIUS < 0.7
        };
        let around = culling::Bounds::around(at, reach);
        self.frustum.visible(Some(around)) && !self.besides.is_some_and(inside)
    }
    /// The batches of a car that is drawn at `level`.
    fn car(
        &self,
        batches: &'a [GpuBatch],
        level: u8,
    ) -> impl Iterator<Item = &'a GpuBatch> + use<'a> {
        let simpler = self.simple && level == 0 && batches.iter().any(|b| b.level == 1);
        let level = if simpler { 1 } else { level };
        batches.iter().filter(move |b| b.level == level)
    }
}
/// What is close by covers itself many times over, such as a whole room in one
/// batch. Its depth is drawn first, so that light, shadows and surface are
/// worked out once for each point of the picture and not for all behind it.
struct Undercoat {
    depth: wgpu::RenderPipeline,
    /// `solid` for what already has its depth.
    over: wgpu::RenderPipeline,
}
impl Undercoat {
    const REACH: f32 = 12.0;
    /// Out in the open little is hidden by what is near, and the batches there
    /// are longer than this.
    const BUILDING: f32 = 120.0;

    fn covers(batch: &GpuBatch, eye: Vec3) -> bool {
        batch.solid && !batch.alpha && batch.bounds.is_some_and(|b| b.distance(eye) < Self::REACH)
    }
    /// Is `eye` inside a batch as big as the rooms of a building?
    fn indoors(batches: &[&GpuBatch], eye: Vec3) -> bool {
        batches
            .iter()
            .filter(|b| b.solid && b.count >= 3000)
            .any(|b| {
                b.bounds
                    .is_some_and(|b| b.distance(eye) == 0.0 && b.length() < Self::BUILDING)
            })
    }
}
/// The coarse shadow square of natural light, kept over a few frames.
#[derive(Default)]
struct FarShadow {
    matrix: glam::Mat4,
    frustum: culling::Frustum,
    focus: Vec3,
    age: u32,
    /// Drawn again this frame.
    due: bool,
}
/// Fills what no surface covers with the sky.
fn sky_pipeline(
    device: &wgpu::Device,
    shader: &wgpu::ShaderModule,
    layout: &wgpu::PipelineLayout,
) -> wgpu::RenderPipeline {
    device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
        label: Some("sky"),
        layout: Some(layout),
        vertex: wgpu::VertexState {
            module: shader,
            entry_point: Some("vs_sky"),
            compilation_options: Default::default(),
            buffers: &[],
        },
        fragment: Some(wgpu::FragmentState {
            module: shader,
            entry_point: Some("fs_sky"),
            compilation_options: Default::default(),
            targets: &[Some(postprocess::SCENE_FORMAT.into())],
        }),
        primitive: Default::default(),
        depth_stencil: Some(wgpu::DepthStencilState {
            format: wgpu::TextureFormat::Depth32Float,
            depth_write_enabled: Some(false),
            // Depth is reversed: the sky is at zero, the farthest there is.
            depth_compare: Some(wgpu::CompareFunction::GreaterEqual),
            stencil: Default::default(),
            bias: Default::default(),
        }),
        multisample: Default::default(),
        multiview_mask: None,
        cache: None,
    })
}
struct SpawnedPed {
    model: usize,
    feet: Vec3,
    yaw: f32,
    batches: Vec<GpuBatch>,
}
struct State {
    audio: Option<sa_audio::AudioEngine>,
    frontend_sounds: Option<sa_audio::FrontendSounds>,
    gameplay_audio: gameplay_audio::GameplayAudio,
    window: Arc<Window>,
    instance: wgpu::Instance,
    surface: wgpu::Surface<'static>,
    device: wgpu::Device,
    queue: wgpu::Queue,
    format: wgpu::TextureFormat,
    size: winit::dpi::PhysicalSize<u32>,
    postprocess: postprocess::PostProcess,
    camera: wgpu::Buffer,
    frustum: culling::Frustum,
    /// The camera this frame, for screen-space reflections.
    reflections: postprocess::Reflections,
    culling_enabled: bool,
    camera_group: wgpu::BindGroup,
    opaque: wgpu::RenderPipeline,
    /// `opaque` for what has no holes.
    solid: wgpu::RenderPipeline,
    undercoat: Undercoat,
    blended: wgpu::RenderPipeline,
    corona: wgpu::RenderPipeline,
    screen: wgpu::RenderPipeline,
    screens: screens::Screens,
    web: web_ui::WebUi,
    light_pool: wgpu::RenderPipeline,
    headlights: wgpu::Buffer,
    /// The nearest cars with their lights on this frame.
    beams: Vec<Beam>,
    skids: skids::Skids,
    locomotion: locomotion::Locomotion,
    skid_buffer: wgpu::Buffer,
    rain: rain::Rain,
    rain_buffer: wgpu::Buffer,
    white: wgpu::BindGroup,
    tyre_smoke: tyre_smoke::TyreSmoke,
    smoke_buffer: wgpu::Buffer,
    /// Soft round texture for smoke puffs.
    puff: wgpu::BindGroup,
    shadows: shadow::Shadows,
    sky: wgpu::RenderPipeline,
    /// Water that mirrors the sky, solid and see-through.
    water_pipelines: [wgpu::RenderPipeline; 2],
    /// Whether this frame has natural light, with a sky of its own.
    natural: bool,
    /// Seconds the clouds have drifted.
    cloud_time: f32,
    /// How much of a room the camera is in, 0 to 1.
    indoors: f32,
    far_shadow: FarShadow,
    pub(crate) daycycle: daycycle::DayCycle,
    zones: zones::Zones,
    lighting: daycycle::Lighting,
    /// How wet the outdoor ground is, 0..1. Follows rain and dries slowly.
    wetness: f32,
    light_frustum: culling::Frustum,
    near_light: Mat4,
    batches: Vec<GpuBatch>,
    position: Vec3,
    yaw: f32,
    pitch: f32,
    keys: HashSet<KeyCode>,
    /// Every key held, also those `keys` leaves out because the game acts on
    /// the press itself; scripts read these (`IsControlPressed`).
    held: HashSet<KeyCode>,
    gamepad: controller::Input,
    captured: bool,
    last: Instant,
    next_frame: Instant,
    animation: Option<sa_script::CutAnimation>,
    started: Instant,
    collision: Option<CollisionWorld>,
    water: Option<std::sync::Arc<sa_scene::water::WaterMap>>,
    player: Option<Player>,
    walking: bool,
    image_layout: wgpu::BindGroupLayout,
    sampler: wgpu::Sampler,
    mipmaps: mipmaps::Generator,
    streamer: Option<Streamer>,
    uploading: Option<(streaming::Region, upload::Upload)>,
    /// Captures: put a new region up in one frame, however long that takes.
    upload_at_once: bool,
    retired: Vec<streaming::Retired>,
    region: [f32; 2],
    interior: u8,
    interior_destination: Option<usize>,
    /// Interior dimension requested by the next streaming transition, including custom ENEX portals.
    pending_interior_id: Option<u8>,
    room_entry: Option<Vec3>,
    /// Prevents immediately re-entering the reverse side of the portal just used.
    portal_exit_guard: Option<([f32; 3], [f32; 3])>,
    destination: Option<[f32; 2]>,
    capture_next: Option<PathBuf>,
    /// Read the next rendered frame back into `captured_frame` (trailer recording).
    capture_raw: bool,
    captured_frame: Option<([u32; 2], Vec<u8>)>,
    /// Trailer camera eye, look-at target and field of view, replacing the
    /// gameplay camera. The streamed region stays put while it is set, so a
    /// shot never swaps neighbourhoods mid-take.
    trailer_camera: Option<(Vec3, Vec3, f32)>,
    gui_context: egui::Context,
    gui_input: egui_winit::State,
    gui_renderer: egui_wgpu::Renderer,
    /// Draws the server's web pages with colours blended as a browser does,
    /// where the graphics card can.
    web_renderer: Option<egui_wgpu::Renderer>,
    radar_tiles: Vec<menu::RadarTile>,
    _radar_textures: Vec<egui::TextureHandle>,
    /// Car paths for the GPS line; None without the game's path files.
    roads: Option<sa_scene::roads::RoadGraph>,
    gps: gps::Gps,
    /// The roads the GPS follows in a SARE world; traffic does not use them.
    world_roads: gps::WorldRoads,
    menu: menu::Menu,
    applied_settings: settings::Settings,
    /// The graphics adapter is integrated, virtual or a software renderer: the
    /// editor draws light there unless the player picks otherwise.
    integrated_gpu: bool,
    /// None when the graphics card cannot tell how long it takes.
    gpu_times: Option<gpu_times::GpuTimes>,
    /// `remote_actors` are extras of `--company`, not other players.
    company: bool,
    measuring: bool,
    persist_settings: bool,
    progress_path: Option<PathBuf>,
    last_progress: Option<progress::Save>,
    progress_retry: Option<Instant>,
    quit_requested: bool,
    /// Build Mode asked to open another world: start SARE again on it.
    build_restart: Option<PathBuf>,
    /// A server plays on another content pack: start SARE again with these
    /// arguments (that pack, then join).
    pack_restart: Option<Vec<String>>,
    /// The open content pack's id; `None` for San Andreas and the testbed.
    pack_id: Option<String>,
    car: Option<(sa_scene::vehicle::Car, Vec<GpuBatch>)>,
    car_uploads: u64,
    car_uploaded_bytes: u64,
    car_render_pose: Option<sa_net::VehiclePose>,
    /// Rotation the own car was last drawn with; the 3D body can tip past
    /// what the pose angles show.
    car_render_rotation: glam::Quat,
    driving: bool,
    car_catalog: Vec<Option<(sa_scene::vehicle::Car, Vec<GpuBatch>)>>,
    /// Menu name to gta3.img model for cars loaded on first use.
    original_car_models: std::collections::HashMap<String, String>,
    ped_catalog: Vec<Option<(sa_scene::ped::Ped, Vec<GpuBatch>)>>,
    /// Menu name to gta3.img model for peds loaded on first use.
    original_ped_models: std::collections::HashMap<String, String>,
    spawned_peds: Vec<SpawnedPed>,
    npc_seconds: f32,
    network_session: Option<sa_net::Session>,
    /// True when this game hosts the session (player-hosted, no Lua).
    network_host: bool,
    /// Session IDs in the same order as `menu.network_players`.
    network_peer_ids: Vec<u32>,
    /// Server-requested position (`SetEntityCoords`), SA world coordinates.
    pending_coords: Option<[f32; 3]>,
    /// Health and max health from a SARE server (server-owned); `None`
    /// offline and on servers that never sent any.
    health: Option<(f32, f32)>,
    /// Dead on a server: no moving or shooting until it respawns us.
    dead: bool,
    armour: f32,
    /// Who hit the player last, and with what, for scripts.
    hit: (u32, i32),
    /// How far the player has fallen over: 0 = up, -90 degrees = on their back.
    tilt: f32,
    /// Discord "Playing on ..." status.
    presence: discord::Presence,
    /// MTA map spawn points from the loaded resources, for `/spawns`.
    map_spawns: Vec<(String, [f32; 3])>,
    /// MTA map race pickups (nitro, repair, vehicle change) and the nitro tank.
    pickups: pickups::Pickups,
    /// Original vehicle models by vehicles.ide ID, for vehicle-change pickups.
    car_ids: std::collections::HashMap<i32, String>,
    chat: chat::Chat,
    /// The server's client scripts, sandboxed, and the UI they show.
    scripts: sa_lua::client::Host,
    /// Latest session snapshot for `GetEntityCoords` and friends.
    script_peers: Vec<sa_net::Peer>,
    speech: voice_chat::Speech,
    script_local_id: u32,
    /// The script UI released the mouse; take it back when the UI closes.
    script_cursor: bool,
    network_car_spawned: bool,
    passenger: Option<sa_net::PassengerSeat>,
    passenger_car: Option<sa_net::VehiclePose>,
    ride_request: Option<sa_net::RideRequest>,
    ride_sequence: u32,
    ride_reply: Option<sa_net::RideReply>,
    network_publication: Option<sa_net::relay::Publication>,
    network_browser: Option<multiplayer::BrowserRequest>,
    resource_game_dir: PathBuf,
    resource_local_mods: Option<PathBuf>,
    resource_cache_dir: PathBuf,
    cache_lease: Option<Arc<std::fs::File>>,
    metrics: metrics::Metrics,
    auto_enter: bool,
    next_autosave: Instant,
    resource_job: Option<session_resources::Job>,
    resource_installing: Option<session_resources::Installing>,
    offline_world: Option<session_resources::World>,
    /// A server's addon vehicles in a standalone world: the first catalog
    /// index they use and their menu names.
    addon_cars: Option<(usize, Vec<String>)>,
    remote_actors: Vec<multiplayer::RemoteActor>,
    /// Server-owned vehicles and peds in this player's routing bucket, and
    /// the list revision the remote actors were last built from.
    server_entities: server_entities::ServerEntities,
    server_entities_seen: u64,
    /// The peds of client scripts that the remote actors show.
    locals_seen: Vec<(u32, sa_net::Pose)>,
    /// Script errors already in the log.
    script_errors: std::collections::BTreeSet<String>,
    traffic: traffic::Traffic,
    police: police::Police,
    arsenal: weapons::Arsenal,
    arsenal_loaded: bool,
    weapon_anims: std::collections::HashMap<String, Option<weapons::WeaponAnims>>,
    punch_cooldown: f32,
    punches: usize,
    /// Seconds left of the get-in animation before the player drives.
    entering_car: Option<f32>,
    /// The player's car door swinging while CJ climbs in or out.
    door_swing: Option<car_damage::DoorSwing>,
    /// Explosions still flashing: where, and for how long so far.
    blast_flashes: Vec<(Vec3, f32)>,
    /// Clock for flickering flames.
    wreck_fire_seconds: f32,
    fire_glows: wgpu::Buffer,
    fire_glow_count: u32,
    /// Lamps of the loaded world, in render space.
    lamps: Vec<sa_scene::lights::Lamp>,
    /// Some of those near the camera follow the music.
    music_lamps: bool,
    /// The parts look the player's car was last drawn with.
    car_render_look: sa_scene::vehicle::Look,
    /// Weapon model id to (model, txd), and the meshes of guns drawn so far.
    weapon_models: Option<std::collections::HashMap<i32, (String, String)>>,
    gun_meshes: std::collections::HashMap<i32, Option<Vec<GpuBatch>>>,
    /// Model id of the gun drawn in CJ's hand this frame.
    gun_drawn: Option<i32>,
    /// Left and right mouse buttons: fire and aim.
    fire_held: bool,
    wheel: client_scripts::Wheel,
    /// Seconds since the mouse last moved the camera around a driven car.
    car_look_idle: f32,
    aim_held: bool,
    crowd: crowd::Crowd,
    crowd_meshes: Vec<crowd::WalkerMesh>,
    /// Ped catalog indices pedestrians may use, and the catalog size they were built for.
    crowd_models: Vec<usize>,
    crowd_models_for: usize,
    /// Footpaths, loaded the first time pedestrians are needed.
    ped_paths: Option<sa_scene::roads::RoadGraph>,
    ped_paths_tried: bool,
    traffic_meshes: Vec<traffic::TrafficMesh>,
    remote_traffic: Vec<shared_traffic::RemoteTraffic>,
    /// Catalog indices traffic may use, and the catalog size they were built for.
    traffic_models: Vec<usize>,
    traffic_models_for: usize,
    network_revision: u64,
    /// The server's time, for even movement of everyone else.
    network_clock: sa_net::smooth::Clock,
    /// The last time the server put this player back.
    network_corrected: u32,
    network_reconnecting: bool,
    /// What scripts may know about the connection.
    script_network: sa_lua::client::NetworkView,
    script_view: script_view::ScriptView,
    marker_buffer: wgpu::Buffer,
    marker: wgpu::RenderPipeline,
    /// Server entities this player moves, shown where scripts here put them.
    controlled: std::collections::HashMap<u32, sa_lua::client::EntityView>,
    /// The entity E would use, and what the prompt says.
    entity_prompt: Option<(u32, String)>,
    network_last: Instant,
    network_pose_last: Instant,
    active_car: usize,
    active_ped: usize,
    ped: Option<(sa_scene::ped::Ped, Vec<GpuBatch>)>,
    third_person: bool,
    ped_visible: bool,
    /// SARE Testbed or a content pack: running without game files.
    standalone: bool,
    /// The standalone world's name, shown where SA shows the area name.
    world_name: String,
    /// The blocky stand-in drawn for the player when no ped model exists.
    placeholder_player: Vec<GpuBatch>,
    /// The place of all that is not a car.
    still: wgpu::Buffer,
    ped_animator: animation::Animator,
    ped_yaw: f32,
    /// Content-pack characters and server vehicles.
    pack: pack_actors::PackActors,
    /// Build Mode, when SARE was started with `--build`.
    build: Option<build_mode::BuildMode>,
    /// The world's Build Mode gameplay while it is played (playtest, or a
    /// content pack with a layout).
    play_logic: Option<play_logic::PlayLogic>,
    /// Where a world without map streaming (a content pack, a playtest)
    /// puts the player back: eye position and camera yaw. R, falling out
    /// of the world and respawning all go here.
    world_spawn: Option<(Vec3, f32)>,
    /// A content-pack map point the player chose to travel to.
    travel_target: Option<[f32; 2]>,
}
impl State {
    fn play_menu_sound(&mut self, kind: sa_audio::MenuSound) {
        if let (Some(audio), Some(sounds)) = (&mut self.audio, &self.frontend_sounds) {
            if let Err(error) = audio.play_effect(sounds.sound(kind)) {
                eprintln!("Menu sound failed: {error:#}");
            }
        }
    }
    fn menu_feedback(&mut self, before: (Option<menu::Page>, usize), back: bool) {
        let after = self.menu.sound_position();
        if before != after {
            self.play_menu_sound(if back {
                sa_audio::MenuSound::Back
            } else if before.0 != after.0 {
                sa_audio::MenuSound::Select
            } else {
                sa_audio::MenuSound::Highlight
            });
        }
    }
    /// Load an original car the first time it is needed. The catalog only
    /// holds names for these, which keeps startup quick and memory low.
    fn ensure_car_loaded(&mut self, index: usize) {
        if index == self.active_car || !matches!(self.car_catalog.get(index), Some(None)) {
            return;
        }
        let Some(model) = self
            .menu
            .cars
            .get(index)
            .and_then(|name| self.original_car_models.get(name))
            .cloned()
        else {
            return;
        };
        match sa_scene::load_car_model(&self.resource_game_dir, &model) {
            Ok(scene) => match self.build_car(scene) {
                Ok(entry) => self.car_catalog[index] = Some(entry),
                Err(e) => eprintln!("Vehicle {model} upload failed: {e:#}"),
            },
            Err(e) => eprintln!("Vehicle {model} unavailable: {e:#}"),
        }
    }
    /// Load an original ped the first time it is needed, like `ensure_car_loaded`.
    fn ensure_ped_loaded(&mut self, index: usize) {
        if index == self.active_ped || !matches!(self.ped_catalog.get(index), Some(None)) {
            return;
        }
        let Some(model) = self
            .menu
            .peds
            .get(index)
            .and_then(|name| self.original_ped_models.get(name))
            .cloned()
        else {
            return;
        };
        let loaded =
            sa_scene::ped::Ped::load_model(&self.resource_game_dir, &model).and_then(|ped| {
                let batches = Self::upload_scene(
                    &self.device,
                    &self.queue,
                    &self.image_layout,
                    &self.sampler,
                    &self.mipmaps,
                    ped.scene()?,
                )?;
                Ok((ped, batches))
            });
        match loaded {
            Ok(entry) => self.ped_catalog[index] = Some(entry),
            Err(e) => eprintln!("Ped {model} unavailable: {e:#}"),
        }
    }
    /// Upload a car model without touching the player's own car. Loading a
    /// catalog model (for traffic, a peer or the menu) must not seat or eject
    /// the player.
    fn build_car(&self, scene: Scene) -> Result<(sa_scene::vehicle::Car, Vec<GpuBatch>)> {
        let handling = scene.vehicle_handling;
        let clearance = -scene
            .batches
            .iter()
            .flat_map(|b| &b.vertices)
            .map(|v| v.position[1])
            .fold(f32::INFINITY, f32::min);
        let size = sa_scene::vehicle::measure(
            scene
                .batches
                .iter()
                .flat_map(|b| &b.vertices)
                .map(|v| v.position),
        );
        let mut batches = Self::upload_scene(
            &self.device,
            &self.queue,
            &self.image_layout,
            &self.sampler,
            &self.mipmaps,
            scene,
        )?;
        car_damage::movable(&self.device, &mut batches);
        Ok((
            sa_scene::vehicle::Car::new(Vec3::ZERO, clearance)
                .with_handling(handling)
                .with_size(size),
            batches,
        ))
    }
    fn install_car(&mut self, scene: Scene) -> Result<()> {
        self.car = Some(self.build_car(scene)?);
        self.car_render_pose = None;
        self.car_at_start();
        Ok(())
    }
    /// The player's own car when a world (re)starts. San Andreas parks it
    /// beside the player; SARE's own worlds (content packs, Testbed) start
    /// empty, as their maker built them, and F9 or the car menu brings it.
    pub(crate) fn car_at_start(&mut self) {
        if self.standalone {
            self.stow_car();
            self.driving = false;
        } else {
            self.place_car();
            self.driving = false;
        }
    }
    fn place_car(&mut self) {
        self.leave_passenger();
        if self.interior != 0 {
            return;
        }
        if let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) {
            let origin = if self.driving {
                car.position + Vec3::Y * (1.6 - car.clearance)
            } else {
                self.position
            };
            if let Some(placed) =
                sa_scene::vehicle::Car::spawn_near(world, origin, self.yaw, car.clearance)
            {
                *car = placed.with_handling(car.handling).with_size(car.size);
                self.car_render_pose = None;
                self.pack.car_stowed = false;
                self.driving = true;
                self.network_car_spawned = true;
                self.keys.clear();
            }
        }
    }
    fn toggle_car(&mut self) {
        if self.passenger.is_some() {
            self.try_leave_passenger();
            return;
        }
        if self.ride_request.is_some_and(|r| r.owner.is_some()) {
            self.leave_passenger();
            return;
        }
        if !self.driving && self.try_passenger(false) {
            return;
        }
        if self.entering_car.is_some() {
            return;
        }
        if !self.driving && self.request_server_vehicle() {
            return;
        }
        let mut steal = false;
        if let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) {
            if self.driving {
                if let Some(player) = car.exit_player(world) {
                    self.position = player.eye();
                    // Step out facing the way the car points.
                    self.ped_yaw = car.yaw;
                    self.ped_animator.reset();
                    if let Some((ped, _)) = &self.ped {
                        // Climb out on the side the player ends up on, then
                        // shut the door behind.
                        let side = door_side(car.yaw, player.feet - car.position);
                        let steps = [format!("car_getout_{side}"), format!("car_close_{side}")];
                        let steps: Vec<&str> = steps.iter().map(String::as_str).collect();
                        self.ped_animator
                            .perform_chain(&steps, |name| ped.clip_duration(name));
                        let length = |name: &str| ped.clip_duration(name).unwrap_or(0.8);
                        self.door_swing = Some(car_damage::DoorSwing::leaving(
                            door_index(side),
                            length(steps[0]),
                            length(steps[1]),
                        ));
                    }
                    self.player = Some(player);
                    self.driving = false;
                    self.walking = true;
                }
                car.stop();
            } else if self.position.distance(car.position) < 6.0 && !car.damage.wrecked {
                // Turn to the car and climb in before driving off.
                let feet = self.player.as_ref().map_or(self.position, |p| p.feet);
                let to_car = car.position - feet;
                // Open the door on the side the player stands, climb in and
                // pull it shut, as in SA.
                let side = door_side(car.yaw, -to_car);
                let steps = [
                    format!("car_open_{side}"),
                    format!("car_getin_{side}"),
                    format!("car_closedoor_{side}"),
                ];
                let steps: Vec<&str> = steps.iter().map(String::as_str).collect();
                let climb =
                    self.ped
                        .as_ref()
                        .zip(self.player.as_ref())
                        .and_then(|((ped, _), _)| {
                            self.ped_animator
                                .perform_chain(&steps, |name| ped.clip_duration(name))
                        });
                match climb.filter(|_| self.walking && self.third_person) {
                    Some(length) => {
                        self.ped_yaw = to_car.x.atan2(to_car.z);
                        self.entering_car = Some(length.min(4.0));
                        if let Some((ped, _)) = &self.ped {
                            let clip = |name: &str| ped.clip_duration(name).unwrap_or(0.8);
                            self.door_swing = Some(car_damage::DoorSwing::entering(
                                door_index(side),
                                clip(steps[0]),
                                clip(steps[1]),
                                clip(steps[2]),
                            ));
                        }
                    }
                    None => {
                        self.driving = true;
                        self.network_car_spawned = true;
                    }
                }
            } else {
                steal = true;
            }
            self.keys.clear();
        }
        if !self.driving && self.pack.server_vehicle.is_some() {
            self.release_server_vehicle();
        }
        if steal {
            self.steal_traffic_car();
        }
    }
    /// Take the nearest passing traffic car, like jacking one in SA: the
    /// driver is gone and the player drives off in that model.
    fn steal_traffic_car(&mut self) {
        let feet = self.player.as_ref().map_or(self.position, |p| p.feet);
        let Some(index) = self
            .traffic
            .cars
            .iter()
            .enumerate()
            .filter(|(_, c)| !c.damage.wrecked && !c.damage.burning())
            .map(|(i, c)| (i, c.position.distance(feet)))
            .filter(|(_, d)| *d < 5.0)
            .min_by(|a, b| a.1.total_cmp(&b.1))
            .map(|(i, _)| i)
        else {
            return;
        };
        let stolen = self.traffic.cars.remove(index);
        self.report_crime(wanted::Crime::CarJack, stolen.position);
        if stolen.police.is_some() {
            self.report_crime(wanted::Crime::HitPoliceCar, stolen.position);
        }
        let catalog = stolen.catalog;
        self.ensure_car_loaded(catalog);
        if catalog != self.active_car {
            let Some(next) = self.car_catalog.get_mut(catalog).and_then(Option::take) else {
                return;
            };
            self.car_catalog[self.active_car] = self.car.replace(next);
            self.active_car = catalog;
        }
        let Some((car, _)) = &mut self.car else {
            return;
        };
        car.stop();
        car.position = stolen.position + Vec3::Y * car.clearance;
        car.yaw = stolen.yaw;
        // Dents and lost health come along with the car.
        car.damage = stolen.damage;
        self.car_render_pose = None;
        self.leave_passenger();
        self.driving = true;
        self.pack.car_stowed = false;
        self.network_car_spawned = true;
    }
    async fn new(
        window: Arc<Window>,
        mut scene: Scene,
        first_model: bool,
        radar_tiles: Vec<sa_scene::RadarTile>,
        streamer: Option<Streamer>,
    ) -> Result<Self> {
        let mut startup_settings = settings::Settings::load();
        match sa_client::identity_secret() {
            Ok(secret) => sa_net::set_identity_secret(&secret),
            Err(error) => eprintln!("Player identity unavailable: {error:#}"),
        }
        let args: Vec<_> = std::env::args().collect();
        if let Some(pair) = args.windows(2).find(|w| w[0] == "--renderer") {
            startup_settings.renderer = match pair[1].as_str() {
                "auto" => settings::Renderer::Auto,
                "vulkan" => settings::Renderer::Vulkan,
                "dx12" => settings::Renderer::DirectX12,
                other => anyhow::bail!("Unknown renderer {other}. Use auto, vulkan or dx12. OpenGL is not supported by this build."),
            };
            anyhow::ensure!(
                settings::Renderer::AVAILABLE.contains(&startup_settings.renderer),
                "The {} renderer does not exist on this system. Use --renderer auto.",
                pair[1]
            );
        }
        let instance = wgpu::Instance::new(wgpu::InstanceDescriptor {
            backends: startup_settings.renderer.backends(),
            ..wgpu::InstanceDescriptor::new_without_display_handle()
        });
        let surface = instance.create_surface(window.clone())?;
        let adapter = instance
            .request_adapter(&wgpu::RequestAdapterOptions {
                compatible_surface: Some(&surface),
                ..Default::default()
            })
            .await.context("Selected renderer could not create a GPU adapter. Try --renderer auto or --renderer vulkan")?;
        let (device, queue) = adapter
            .request_device(&wgpu::DeviceDescriptor {
                required_features: gpu_times::features(
                    &adapter,
                    args.iter().any(|a| a == "--measure"),
                ),
                ..Default::default()
            })
            .await?;
        let format = surface
            .get_capabilities(&adapter)
            .formats
            .into_iter()
            .find(|f| f.is_srgb())
            .context("no sRGB surface")?;
        let size = window.inner_size();
        let shader = device.create_shader_module(wgpu::ShaderModuleDescriptor {
            label: Some("SA scene"),
            source: wgpu::ShaderSource::Wgsl(include_str!("shader.wgsl").into()),
        });
        let camera = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("camera"),
            // The camera and lighting (224 bytes), then the object lights
            // and the music, then the natural light.
            size: 224
                + 16
                + ((MAX_POINT_LIGHTS + MAX_BEAMS) * 32) as u64
                + 16
                + (natural::FLOATS * 4) as u64,
            usage: wgpu::BufferUsages::UNIFORM | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let camera_layout = device.create_bind_group_layout(&wgpu::BindGroupLayoutDescriptor {
            label: Some("camera layout"),
            entries: &[wgpu::BindGroupLayoutEntry {
                binding: 0,
                visibility: wgpu::ShaderStages::VERTEX_FRAGMENT,
                ty: wgpu::BindingType::Buffer {
                    ty: wgpu::BufferBindingType::Uniform,
                    has_dynamic_offset: false,
                    min_binding_size: None,
                },
                count: None,
            }],
        });
        let camera_group = device.create_bind_group(&wgpu::BindGroupDescriptor {
            label: Some("camera group"),
            layout: &camera_layout,
            entries: &[wgpu::BindGroupEntry {
                binding: 0,
                resource: camera.as_entire_binding(),
            }],
        });
        let image_layout = mipmaps::image_layout(&device);
        let mipmaps = mipmaps::Generator::new(&device);
        let vertex = wgpu::VertexBufferLayout {
            array_stride: 36,
            step_mode: wgpu::VertexStepMode::Vertex,
            attributes: &wgpu::vertex_attr_array![0=>Float32x3,1=>Float32x2,2=>Float32x4],
        };
        let shadows = shadow::Shadows::new(
            &device,
            &shader,
            &camera_layout,
            &image_layout,
            vertex.clone(),
        );
        let layout = device.create_pipeline_layout(&wgpu::PipelineLayoutDescriptor {
            label: Some("SA layout"),
            bind_group_layouts: &[
                Some(&camera_layout),
                Some(&image_layout),
                Some(&shadows.layout),
            ],
            immediate_size: 0,
        });
        let make_pipeline_at =
            |alpha: bool, fragment: &str, holes: bool, compare: wgpu::CompareFunction| {
                device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
                    label: Some(fragment),
                    layout: Some(&layout),
                    vertex: wgpu::VertexState {
                        module: &shader,
                        entry_point: Some("vs_main"),
                        compilation_options: Default::default(),
                        buffers: &[Some(vertex.clone()), Some(car_damage::place_layout())],
                    },
                    fragment: Some(wgpu::FragmentState {
                        module: &shader,
                        entry_point: Some(fragment),
                        compilation_options: wgpu::PipelineCompilationOptions {
                            constants: &[("HOLES", f64::from(u8::from(holes)))],
                            ..Default::default()
                        },
                        targets: &[Some(wgpu::ColorTargetState {
                            format: postprocess::SCENE_FORMAT,
                            blend: if alpha {
                                Some(wgpu::BlendState::ALPHA_BLENDING)
                            } else {
                                None
                            },
                            write_mask: match fragment {
                                "fs_undercoat" => wgpu::ColorWrites::empty(),
                                _ => wgpu::ColorWrites::ALL,
                            },
                        })],
                    }),
                    primitive: wgpu::PrimitiveState {
                        cull_mode: None,
                        ..Default::default()
                    },
                    depth_stencil: Some(wgpu::DepthStencilState {
                        format: wgpu::TextureFormat::Depth32Float,
                        depth_write_enabled: Some(!alpha),
                        depth_compare: Some(compare),
                        stencil: Default::default(),
                        bias: Default::default(),
                    }),
                    multisample: Default::default(),
                    multiview_mask: None,
                    cache: None,
                })
            };
        let make_pipeline = |alpha: bool, fragment: &str, holes: bool| {
            make_pipeline_at(alpha, fragment, holes, wgpu::CompareFunction::Greater)
        };
        let opaque = make_pipeline(false, "fs_main", true);
        let solid = make_pipeline(false, "fs_main", false);
        let undercoat = Undercoat {
            depth: make_pipeline(false, "fs_undercoat", false),
            over: make_pipeline_at(false, "fs_main", false, wgpu::CompareFunction::GreaterEqual),
        };
        let blended = make_pipeline(true, "fs_blended", true);
        let screen = make_pipeline(false, "fs_screen", true);
        let water_pipelines = [
            make_pipeline(false, "fs_water", true),
            make_pipeline(true, "fs_water_blended", true),
        ];
        let sky = sky_pipeline(&device, &shader, &layout);
        let marker = make_pipeline(true, "fs_marker", true);
        let marker_buffer = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("script markers"),
            size: (script_view::MARKER_VERTICES * std::mem::size_of::<sa_scene::Vertex>()) as u64,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let make_glow = |vertex_entry: &str, fragment_entry: &str| {
            let additive = wgpu::BlendComponent {
                src_factor: wgpu::BlendFactor::One,
                dst_factor: wgpu::BlendFactor::One,
                operation: wgpu::BlendOperation::Add,
            };
            device.create_render_pipeline(&wgpu::RenderPipelineDescriptor {
                label: Some(fragment_entry),
                layout: Some(&layout),
                vertex: wgpu::VertexState {
                    module: &shader,
                    entry_point: Some(vertex_entry),
                    compilation_options: Default::default(),
                    buffers: &[Some(vertex.clone()), Some(car_damage::place_layout())],
                },
                fragment: Some(wgpu::FragmentState {
                    module: &shader,
                    entry_point: Some(fragment_entry),
                    compilation_options: Default::default(),
                    targets: &[Some(wgpu::ColorTargetState {
                        format: postprocess::SCENE_FORMAT,
                        blend: Some(wgpu::BlendState {
                            color: additive,
                            alpha: additive,
                        }),
                        write_mask: wgpu::ColorWrites::COLOR,
                    })],
                }),
                primitive: wgpu::PrimitiveState {
                    cull_mode: None,
                    ..Default::default()
                },
                depth_stencil: Some(wgpu::DepthStencilState {
                    format: wgpu::TextureFormat::Depth32Float,
                    depth_write_enabled: Some(false),
                    depth_compare: Some(wgpu::CompareFunction::GreaterEqual),
                    stencil: Default::default(),
                    bias: Default::default(),
                }),
                multisample: Default::default(),
                multiview_mask: None,
                cache: None,
            })
        };
        let corona = make_glow("vs_corona", "fs_corona");
        let still = car_damage::place_buffer(&device);
        let rain_buffer = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("rain"),
            size: (rain::VERTICES * std::mem::size_of::<sa_scene::Vertex>()) as u64,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let skid_buffer = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("skid marks"),
            size: (skids::VERTICES * std::mem::size_of::<sa_scene::Vertex>()) as u64,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let white_view = device
            .create_texture_with_data(
                &queue,
                &wgpu::TextureDescriptor {
                    label: Some("white"),
                    size: wgpu::Extent3d {
                        width: 1,
                        height: 1,
                        depth_or_array_layers: 1,
                    },
                    mip_level_count: 1,
                    sample_count: 1,
                    dimension: wgpu::TextureDimension::D2,
                    format: wgpu::TextureFormat::Rgba8UnormSrgb,
                    usage: wgpu::TextureUsages::TEXTURE_BINDING,
                    view_formats: &[],
                },
                Default::default(),
                &[255; 4],
            )
            .create_view(&Default::default());
        let headlights = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("headlights"),
            size: (MAX_BEAMS * HEADLIGHT_VERTICES * std::mem::size_of::<sa_scene::Vertex>()) as u64,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let fire_glows = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("fire glows"),
            size: (car_damage::FIRE_VERTICES * std::mem::size_of::<sa_scene::Vertex>()) as u64,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let light_pool = make_glow("vs_main", "fs_pool");
        let sampler = device.create_sampler(&wgpu::SamplerDescriptor {
            label: Some("SA textures"),
            address_mode_u: wgpu::AddressMode::Repeat,
            address_mode_v: wgpu::AddressMode::Repeat,
            mag_filter: wgpu::FilterMode::Linear,
            min_filter: wgpu::FilterMode::Linear,
            mipmap_filter: wgpu::MipmapFilterMode::Linear,
            anisotropy_clamp: if adapter
                .get_downlevel_capabilities()
                .flags
                .contains(wgpu::DownlevelFlags::ANISOTROPIC_FILTERING)
            {
                startup_settings.texture_anisotropy
            } else {
                1
            },
            ..Default::default()
        });
        let white = mipmaps.group(&device, "white", &image_layout, &sampler, &white_view, None);
        let smoke_buffer = device.create_buffer(&wgpu::BufferDescriptor {
            label: Some("tyre smoke"),
            size: (tyre_smoke::VERTICES * std::mem::size_of::<sa_scene::Vertex>()) as u64,
            usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            mapped_at_creation: false,
        });
        let puff_view = device
            .create_texture_with_data(
                &queue,
                &wgpu::TextureDescriptor {
                    label: Some("smoke puff"),
                    size: wgpu::Extent3d {
                        width: tyre_smoke::TEXTURE_SIZE,
                        height: tyre_smoke::TEXTURE_SIZE,
                        depth_or_array_layers: 1,
                    },
                    mip_level_count: 1,
                    sample_count: 1,
                    dimension: wgpu::TextureDimension::D2,
                    format: wgpu::TextureFormat::Rgba8UnormSrgb,
                    usage: wgpu::TextureUsages::TEXTURE_BINDING,
                    view_formats: &[],
                },
                Default::default(),
                &tyre_smoke::texture(),
            )
            .create_view(&Default::default());
        let puff = mipmaps.group(
            &device,
            "smoke puff",
            &image_layout,
            &sampler,
            &puff_view,
            None,
        );
        let animation = scene.animation.take();
        let collision = scene.collision.take();
        let water = scene.water.take();
        let lamps = std::mem::take(&mut scene.lamps);
        let (batches, initial_upload) = if streamer.is_some() && !first_model && animation.is_none()
        {
            (Vec::new(), Some(upload::Upload::new(scene).batches_only()))
        } else {
            (
                Self::upload_scene(&device, &queue, &image_layout, &sampler, &mipmaps, scene)?,
                None,
            )
        };
        let gui_context = egui::Context::default();
        ui_theme::apply(&gui_context);
        let mut radar_texture_handles = Vec::with_capacity(radar_tiles.len());
        let radar_tiles = radar_tiles
            .into_iter()
            .map(|tile| {
                let texture = gui_context.load_texture(
                    format!("radar-{}", radar_texture_handles.len()),
                    egui::ColorImage::from_rgba_unmultiplied(
                        [tile.texture.width as usize, tile.texture.height as usize],
                        &tile.texture.rgba,
                    ),
                    egui::TextureOptions::LINEAR,
                );
                let radar_tile = menu::RadarTile {
                    min: tile.min,
                    max: tile.max,
                    texture: texture.id(),
                };
                radar_texture_handles.push(texture);
                radar_tile
            })
            .collect::<Vec<_>>();
        let mut menu = menu::Menu::new(&gui_context, Vec::new());
        menu.settings = startup_settings;
        let chat_filter = menu.settings.chat_filter;
        let gpu = adapter.get_info();
        let integrated_gpu = matches!(
            gpu.device_type,
            wgpu::DeviceType::IntegratedGpu | wgpu::DeviceType::VirtualGpu | wgpu::DeviceType::Cpu
        );
        menu.graphics_device = format!("{} / {:?}", gpu.name, gpu.backend);
        runtime_log::line(format!("Renderer: {}", menu.graphics_device));
        if !args
            .iter()
            .any(|a| a.starts_with("--smoke") || a.starts_with("--probe"))
        {
            let _ = sa_client::atomic_json(
                &sa_client::config_dir().join("runtime-status.json"),
                &sa_client::diagnostics::Hardware {
                    gpu: gpu.name.clone(),
                    renderer: format!("{:?}", gpu.backend),
                },
            );
        }
        let postprocess = postprocess::PostProcess::new(
            &device,
            format,
            menu.settings.render_size(size.width, size.height),
            [size.width.max(1), size.height.max(1)],
        );
        if first_model || animation.is_some() {
            menu.page = None;
            menu.settings.show_hud = false;
        }
        let applied_settings = menu.settings.clone();
        let gui_input = egui_winit::State::new(
            gui_context.clone(),
            egui::ViewportId::ROOT,
            window.as_ref(),
            Some(window.scale_factor() as f32),
            None,
            None,
        );
        let gui_renderer =
            egui_wgpu::Renderer::new(&device, format, egui_wgpu::RendererOptions::default());
        let web_renderer = adapter
            .get_downlevel_capabilities()
            .flags
            .contains(wgpu::DownlevelFlags::SURFACE_VIEW_FORMATS)
            .then(|| {
                let format = format.remove_srgb_suffix();
                egui_wgpu::Renderer::new(&device, format, Default::default())
            });
        let gpu_times = gpu_times::GpuTimes::new(&device, &queue);
        let mut state = Self {
            gpu_times,
            company: false,
            measuring: false,
            audio: None,
            gameplay_audio: gameplay_audio::GameplayAudio::default(),
            frontend_sounds: None,
            window,
            instance,
            surface,
            device,
            queue,
            format,
            size,
            postprocess,
            camera,
            frustum: culling::Frustum::default(),
            reflections: postprocess::Reflections::default(),
            culling_enabled: true,
            camera_group,
            opaque,
            solid,
            undercoat,
            blended,
            corona,
            screen,
            screens: Default::default(),
            web: Default::default(),
            light_pool,
            headlights,
            beams: Vec::new(),
            skids: skids::Skids::default(),
            locomotion: locomotion::Locomotion::default(),
            skid_buffer,
            rain: rain::Rain::default(),
            rain_buffer,
            white,
            tyre_smoke: tyre_smoke::TyreSmoke::default(),
            smoke_buffer,
            puff,
            shadows,
            sky,
            water_pipelines,
            natural: false,
            cloud_time: 0.0,
            indoors: 0.0,
            far_shadow: FarShadow {
                age: shadow::FAR_EVERY,
                ..Default::default()
            },
            daycycle: daycycle::DayCycle::default(),
            zones: zones::Zones::default(),
            lighting: daycycle::DayCycle::default().lighting(12.0),
            wetness: 0.0,
            light_frustum: culling::Frustum::default(),
            near_light: Mat4::IDENTITY,
            batches,
            position: if let Some(ref cut) = animation {
                if cut.camera_keys.is_some() {
                    Vec3::new(
                        cut.camera[0],
                        cut.camera[2] + cut.height_offset,
                        -cut.camera[1],
                    )
                } else {
                    Vec3::new(cut.camera[0], cut.camera[2], -cut.camera[1]).normalize_or_zero()
                        * 3.0
                }
            } else if first_model {
                Vec3::new(0.0, 2.0, -5.0)
            } else {
                Vec3::new(-10.0, 15.5, -5.0)
            },
            yaw: 0.0,
            pitch: 0.0,
            keys: HashSet::new(),
            held: HashSet::new(),
            gamepad: controller::Input::default(),
            captured: false,
            last: Instant::now(),
            next_frame: Instant::now(),
            animation,
            started: Instant::now(),
            collision,
            water,
            player: None,
            walking: false,
            image_layout,
            sampler,
            mipmaps,
            streamer,
            upload_at_once: false,
            uploading: initial_upload.map(|upload| {
                (
                    streaming::Region {
                        center: ORIGIN,
                        interior: 0,
                    },
                    upload,
                )
            }),
            retired: Vec::new(),
            region: ORIGIN,
            interior: 0,
            interior_destination: None,
            pending_interior_id: None,
            room_entry: None,
            portal_exit_guard: None,
            destination: None,
            capture_next: None,
            capture_raw: false,
            captured_frame: None,
            trailer_camera: None,
            gui_context,
            gui_input,
            gui_renderer,
            web_renderer,
            radar_tiles,
            _radar_textures: radar_texture_handles,
            roads: None,
            gps: gps::Gps::default(),
            world_roads: gps::WorldRoads::default(),
            menu,
            applied_settings,
            integrated_gpu,
            persist_settings: true,
            progress_path: None,
            last_progress: None,
            progress_retry: None,
            quit_requested: false,
            build_restart: None,
            pack_restart: None,
            pack_id: None,
            car: None,
            car_uploads: 0,
            car_uploaded_bytes: 0,
            car_render_pose: None,
            car_render_rotation: glam::Quat::IDENTITY,
            driving: false,
            car_catalog: vec![None],
            original_car_models: std::collections::HashMap::new(),
            ped_catalog: vec![None],
            original_ped_models: std::collections::HashMap::new(),
            spawned_peds: Vec::new(),
            npc_seconds: 0.0,
            network_session: None,
            network_host: false,
            network_peer_ids: Vec::new(),
            pending_coords: None,
            health: None,
            dead: false,
            armour: 0.0,
            hit: (0, 0),
            tilt: 0.0,
            presence: discord::Presence::new(),
            map_spawns: Vec::new(),
            pickups: pickups::Pickups::default(),
            car_ids: std::collections::HashMap::new(),
            chat: chat::Chat::with_filter(chat_filter),
            scripts: sa_lua::client::Host::new(),
            script_peers: Vec::new(),
            speech: Default::default(),
            script_local_id: 0,
            script_cursor: false,
            network_car_spawned: false,
            passenger: None,
            passenger_car: None,
            ride_request: None,
            ride_sequence: 0,
            ride_reply: None,
            network_publication: None,
            network_browser: None,
            resource_game_dir: PathBuf::new(),
            resource_local_mods: None,
            resource_cache_dir: session_resources::cache_directory(),
            cache_lease: None,
            metrics: Default::default(),
            auto_enter: false,
            next_autosave: Instant::now() + std::time::Duration::from_secs(60),
            resource_job: None,
            resource_installing: None,
            offline_world: None,
            addon_cars: None,
            remote_actors: Vec::new(),
            server_entities: Default::default(),
            server_entities_seen: 0,
            locals_seen: Vec::new(),
            script_errors: Default::default(),
            traffic: traffic::Traffic::default(),
            police: police::Police::default(),
            arsenal: weapons::Arsenal::default(),
            arsenal_loaded: false,
            weapon_anims: std::collections::HashMap::new(),
            punch_cooldown: 0.0,
            punches: 0,
            entering_car: None,
            door_swing: None,
            blast_flashes: Vec::new(),
            wreck_fire_seconds: 0.0,
            fire_glows,
            fire_glow_count: 0,
            lamps,
            music_lamps: false,
            car_render_look: Default::default(),
            weapon_models: None,
            gun_meshes: std::collections::HashMap::new(),
            gun_drawn: None,
            fire_held: false,
            wheel: client_scripts::Wheel::default(),
            car_look_idle: 0.0,
            aim_held: false,
            crowd: crowd::Crowd::default(),
            crowd_meshes: Vec::new(),
            crowd_models: Vec::new(),
            crowd_models_for: usize::MAX,
            ped_paths: None,
            ped_paths_tried: false,
            traffic_meshes: Vec::new(),
            remote_traffic: Vec::new(),
            traffic_models: Vec::new(),
            traffic_models_for: usize::MAX,
            network_revision: 0,
            network_clock: Default::default(),
            network_corrected: 0,
            network_reconnecting: false,
            script_network: Default::default(),
            script_view: Default::default(),
            marker_buffer,
            marker,
            controlled: Default::default(),
            entity_prompt: None,
            network_last: Instant::now(),
            network_pose_last: Instant::now(),
            active_car: 0,
            active_ped: 0,
            ped: None,
            third_person: true,
            ped_visible: true,
            standalone: false,
            world_name: String::new(),
            placeholder_player: Vec::new(),
            still,
            ped_animator: animation::Animator::default(),
            ped_yaw: 0.0,
            pack: Default::default(),
            build: None,
            play_logic: None,
            world_spawn: None,
            travel_target: None,
        };
        if !first_model && state.animation.is_none() {
            if let Some(world) = &state.collision {
                let player = Player::spawn(world, state.position);
                state.position = player.eye();
                state.player = Some(player);
                state.walking = true;
            }
        }
        state.configure();
        Ok(state)
    }
    fn upload_scene(
        device: &wgpu::Device,
        queue: &wgpu::Queue,
        image_layout: &wgpu::BindGroupLayout,
        sampler: &wgpu::Sampler,
        mipmaps: &mipmaps::Generator,
        scene: Scene,
    ) -> Result<Vec<GpuBatch>> {
        let mut images = Default::default();
        Self::upload_scene_sharing(
            device,
            queue,
            image_layout,
            sampler,
            mipmaps,
            scene,
            &mut images,
        )
    }
    /// [`State::upload_scene`], using the pictures in `images` instead of
    /// uploading ones with the same key again. New ones are added to it.
    fn upload_scene_sharing(
        device: &wgpu::Device,
        queue: &wgpu::Queue,
        image_layout: &wgpu::BindGroupLayout,
        sampler: &wgpu::Sampler,
        mipmaps: &mipmaps::Generator,
        scene: Scene,
        images: &mut std::collections::HashMap<String, Picture>,
    ) -> Result<Vec<GpuBatch>> {
        let upload_started = Instant::now();
        for (key, image) in scene.textures {
            if images.contains_key(&key) {
                continue;
            }
            let texture = mipmaps::texture(device, &key, image.width, image.height);
            Self::write_picture(queue, &texture, &image);
            mipmaps.generate(device, queue, &texture);
            let group = mipmaps.group(
                device,
                &key,
                image_layout,
                sampler,
                &texture.create_view(&Default::default()),
                mipmaps::surface(device, queue, &image).as_ref(),
            );
            let solid = mesh::is_whole(&image);
            images.insert(key, Picture { group, solid });
        }
        let mut batches = Vec::new();
        let pieces = scene.vehicle_pieces;
        for mut batch in scene.batches {
            let indices = match mesh::changes(&batch) {
                true => Vec::new(),
                false => mesh::weld(&mut batch.vertices),
            };
            let index = (!indices.is_empty()).then(|| {
                device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                    label: Some(&batch.key),
                    contents: bytemuck::cast_slice(&indices),
                    usage: wgpu::BufferUsages::INDEX,
                })
            });
            // Opaque and alpha batches may share one picture.
            let picture = images
                .get(&batch.key)
                .with_context(|| format!("batch texture missing: {}", batch.key))?;
            let raw: &[f32] = bytemuck::cast_slice(&batch.vertices);
            let buffer = device.create_buffer_init(&wgpu::util::BufferInitDescriptor {
                label: Some(&batch.key),
                contents: bytemuck::cast_slice(raw),
                usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
            });
            batches.push(GpuBatch {
                bounds: if batch.animated {
                    None
                } else {
                    culling::Bounds::from_vertices(&batch.vertices)
                },
                texture_key: batch.key.clone(),
                buffer,
                count: indices.len().max(batch.vertices.len()) as u32,
                index,
                texture: picture.group.clone(),
                solid: picture.solid && mesh::stays_whole(&batch.vertices),
                alpha: batch.alpha,
                animated: batch.animated,
                uv_animation: batch.uv_animation.clone(),
                base: if mesh::changes(&batch) {
                    raw.to_vec()
                } else {
                    Vec::new()
                },
                place: None,
                piece: pieces.get(&batch.key).copied(),
                level: sa_scene::pack_vehicle::level(&batch.key),
                map_door: batch.map_door.map(Into::into),
                pieces: Vec::new(),
            });
        }
        batches.sort_by_key(|b| b.alpha);
        eprintln!(
            "Synchronous GPU upload: {} batches in {:.2} ms",
            batches.len(),
            upload_started.elapsed().as_secs_f64() * 1000.0
        );
        Ok(batches)
    }
    fn write_picture(queue: &wgpu::Queue, texture: &wgpu::Texture, image: &sa_assets::Texture) {
        queue.write_texture(
            wgpu::TexelCopyTextureInfo {
                texture,
                mip_level: 0,
                origin: wgpu::Origin3d::ZERO,
                aspect: wgpu::TextureAspect::All,
            },
            &image.rgba,
            wgpu::TexelCopyBufferLayout {
                offset: 0,
                bytes_per_row: Some(image.width * 4),
                rows_per_image: Some(image.height),
            },
            texture.size(),
        );
    }
    fn loading(&self) -> bool {
        self.uploading.is_some() || self.streamer.as_ref().is_some_and(|s| s.pending())
    }
    fn stale_region(&self, region: streaming::Region) -> bool {
        let wanted_interior = self.pending_interior_id.unwrap_or(0);
        self.destination.is_some_and(|target| {
            streaming::distance(target, region.center) >= 1.0 || wanted_interior != region.interior
        })
    }
    /// Completes a pending region upload at once, for captures that run without
    /// the streamer that would otherwise advance it frame by frame.
    fn finish_upload_now(&mut self) -> Result<()> {
        let Some((_, mut upload)) = self.uploading.take() else {
            return Ok(());
        };
        while !upload.advance(
            &self.device,
            &self.queue,
            &self.image_layout,
            &self.sampler,
            &self.mipmaps,
        )? {}
        let installs_world = upload.installs_world();
        let (batches, mut scene) = upload.finish();
        self.batches = batches;
        if installs_world {
            self.collision = scene.collision.take();
            self.water = scene.water.take();
            self.lamps = std::mem::take(&mut scene.lamps);
        }
        Ok(())
    }
    fn stream_world(&mut self) {
        let Some(mut streamer) = self.streamer.take() else {
            return;
        };
        let player_world = [
            ORIGIN[0] + self.position.x,
            ORIGIN[1] - self.position.z,
            self.position.y,
        ];
        if let Some((guard, radius)) = self.portal_exit_guard {
            if (0..3).any(|axis| (player_world[axis] - guard[axis]).abs() > radius[axis] + 0.5) {
                self.portal_exit_guard = None;
            }
        }
        if self.destination.is_none() && self.walking && !self.driving && self.menu.page.is_none() {
            if let Some(portal) = streamer.portal_at(player_world, self.interior) {
                let blocked = self.portal_exit_guard.is_some_and(|(guard, _)| {
                    (0..3).all(|axis| (portal.source[axis] - guard[axis]).abs() <= 0.01)
                });
                if !blocked {
                    self.leave_passenger();
                    self.interior_destination = None;
                    self.pending_interior_id = Some(portal.target_interior);
                    self.destination = Some([portal.destination[0], portal.destination[1]]);
                    self.room_entry = Some(Vec3::new(
                        portal.destination[0] - ORIGIN[0],
                        portal.destination[2],
                        ORIGIN[1] - portal.destination[1],
                    ));
                    self.yaw = streaming::camera_yaw_from_sa_heading(portal.exit_angle);
                    self.ped_yaw = self.yaw;
                    self.pitch = 0.0;
                    self.portal_exit_guard = Some((portal.destination, portal.radius));
                    self.menu.message = if portal.name.is_empty() {
                        "Entering interior".into()
                    } else {
                        format!("Entering {}", portal.name)
                    };
                }
            }
        }
        while let Some(retired) = self.retired.pop() {
            if let Some(retired) = streamer.retire(retired) {
                self.retired.push(retired);
                break;
            }
        }
        if let Some((region, result)) = streamer.poll() {
            if !self.stale_region(region) {
                match result {
                    Ok(scene) => {
                        let valid_entry =
                            if self.destination.is_some() && self.room_entry.is_some() {
                                self.room_entry
                                    .and_then(|point| {
                                        scene.scene.collision.as_ref().and_then(|world| {
                                            world.standing_at(point, point.y + 1.0)
                                        })
                                    })
                                    .is_some()
                            } else {
                                true
                            };
                        if valid_entry {
                            // This streamer keeps one immutable resource loader.
                            // Reuse textures only within that loader's world;
                            // session preparation deliberately uses Upload::new.
                            self.uploading =
                                Some((region, upload::Upload::reusing(scene, &self.batches)));
                        } else {
                            self.menu.message =
                                "Portal destination has no safe standing position".into();
                            streamer.retry_later();
                        }
                    }
                    Err(error) => {
                        self.menu.message = format!("Map loading failed: {error}");
                        eprintln!("Keeping previous region: {error:#}");
                    }
                }
            }
        }
        if let Some((region, mut upload)) = self.uploading.take() {
            if self.stale_region(region) {
                self.retired
                    .extend(streamer.retire(streaming::Retired::Upload(Box::new(upload))));
            } else {
                let mut slice = || {
                    upload.advance(
                        &self.device,
                        &self.queue,
                        &self.image_layout,
                        &self.sampler,
                        &self.mipmaps,
                    )
                };
                let mut advanced = slice();
                while self.upload_at_once && matches!(advanced, Ok(false)) {
                    advanced = slice();
                }
                match advanced {
                    Ok(false) => self.uploading = Some((region, upload)),
                    Ok(true) => {
                        let installs_world = upload.installs_world();
                        let (batches, mut scene) = upload.finish();
                        let (collision, water) = if installs_world {
                            self.lamps = std::mem::take(&mut scene.lamps);
                            (
                                std::mem::replace(&mut self.collision, scene.collision.take()),
                                std::mem::replace(&mut self.water, scene.water.take()),
                            )
                        } else {
                            (None, None)
                        };
                        let old = streaming::Retired::Scene {
                            batches: std::mem::replace(&mut self.batches, batches),
                            collision,
                            water,
                        };
                        self.retired.extend(streamer.retire(old));
                        self.region = region.center;
                        self.interior = region.interior;
                        if self
                            .destination
                            .is_some_and(|target| streaming::distance(target, region.center) < 1.0)
                        {
                            self.destination = None;
                            self.interior_destination = None;
                            self.pending_interior_id = None;
                            match self.travel_target.take() {
                                Some(target) => self.land_at(target),
                                // Straight to where the server wants them: at
                                // the spawn point its area would load as well.
                                None if self.pending_coords.is_some() => {
                                    self.apply_pending_coords()
                                }
                                None => self.respawn(),
                            }
                        }
                        self.menu.world_error = None;
                        let text = format!(
                            "Installed neighbourhood at {:.0}, {:.0}: {} GPU batches",
                            region.center[0],
                            region.center[1],
                            self.batches.len()
                        );
                        if self.standalone {
                            runtime_log::line(text);
                        } else {
                            eprintln!("{text}");
                        }
                    }
                    Err(error) => {
                        streamer.retry_later();
                        runtime_log::line(format!("World GPU upload FAILED: {error:#}"));
                        self.menu.message = format!("GPU upload failed: {error}");
                        if self.batches.is_empty() {
                            self.menu.world_error = Some(format!(
                                "The map could not be sent to the graphics card: {error}\nDetails: {}",
                                runtime_log::path().display()
                            ));
                        }
                        self.retired
                            .extend(streamer.retire(streaming::Retired::Upload(Box::new(upload))));
                    }
                }
            }
        }
        if self.standalone
            && self.destination.is_some_and(|target| {
                streaming::outside_world(target, self.travel_target, self.pending_coords)
            })
        {
            // San Andreas map teleports and interiors are not in a standalone
            // world: bring the player back to its centre instead.
            self.destination = Some(ORIGIN);
            self.pending_interior_id = Some(0);
            self.interior_destination = None;
            self.room_entry = None;
            self.menu.message = format!(
                "{} has no other areas yet; back to the centre",
                self.world_name
            );
        }
        if self.uploading.is_none() && self.retired.is_empty() {
            let center = [ORIGIN[0] + self.position.x, ORIGIN[1] - self.position.z];
            let speed = (self.car.as_ref())
                .filter(|_| self.driving)
                .map_or(0.0, |(car, _)| car.speed);
            // Nobody walks into a building from a car at speed.
            let rooms = speed.abs() < 8.0 && streamer.rooms_missing(center, self.region);
            if let Some(destination) = self.destination {
                streamer.request_region(streaming::Region {
                    center: destination,
                    interior: self.pending_interior_id.unwrap_or(0),
                });
            } else if self.interior == 0
                && self.trailer_camera.is_none()
                // Build Mode worlds are loaded whole and edited in place.
                && self.build.is_none()
                && (rooms || streaming::distance(center, self.region) > 140.0)
            {
                // Centre the next region ahead of a moving car. Loading takes a
                // few seconds; at speed the car otherwise reaches the edge of the
                // old region first and reloads again almost immediately.
                let ahead = self
                    .car
                    .as_ref()
                    .filter(|_| self.driving && !rooms)
                    .map_or(Vec3::ZERO, |(car, _)| {
                        car.forward() * (car.speed * 3.0).clamp(-120.0, 120.0)
                    });
                streamer.request([center[0] + ahead.x, center[1] - ahead.z]);
            }
        }
        self.streamer = Some(streamer);
    }
    fn configure(&self) {
        if self.size.width == 0 || self.size.height == 0 {
            return;
        }
        self.surface.configure(
            &self.device,
            &wgpu::SurfaceConfiguration {
                usage: wgpu::TextureUsages::RENDER_ATTACHMENT,
                format: self.format,
                color_space: wgpu::SurfaceColorSpace::Auto,
                width: self.size.width,
                height: self.size.height,
                present_mode: if self.menu.settings.vsync {
                    wgpu::PresentMode::AutoVsync
                } else {
                    wgpu::PresentMode::AutoNoVsync
                },
                alpha_mode: wgpu::CompositeAlphaMode::Auto,
                view_formats: (self.web_renderer.iter())
                    .map(|_| self.format.remove_srgb_suffix())
                    .collect(),
                desired_maximum_frame_latency: 2,
            },
        );
    }
    fn resize(&mut self, size: winit::dpi::PhysicalSize<u32>) {
        self.size = size;
        if size.width > 0 && size.height > 0 {
            self.postprocess.resize(
                &self.device,
                self.draw_settings().render_size(size.width, size.height),
                [size.width.max(1), size.height.max(1)],
            );
            self.configure();
        }
    }
    fn capture(&mut self, on: bool) {
        // A script menu that is still open keeps the mouse.
        let on = on && !self.scripts_want_cursor();
        self.captured = on;
        self.window.set_cursor_visible(!on);
        let mode = if on {
            CursorGrabMode::Locked
        } else {
            CursorGrabMode::None
        };
        if self.window.set_cursor_grab(mode).is_err() && on {
            let _ = self.window.set_cursor_grab(CursorGrabMode::Confined);
        }
    }
    fn interact_map_door(&mut self) -> bool {
        if !self.walking || self.driving || self.menu.page.is_some() {
            return false;
        }
        let nearest = self
            .batches
            .iter()
            .filter_map(|batch| batch.map_door.as_ref())
            .filter_map(|door| {
                let distance = door.pivot.distance_squared(self.position);
                (distance <= 9.0).then_some((door.id.clone(), distance))
            })
            .min_by(|a, b| a.1.total_cmp(&b.1))
            .map(|(id, _)| id);
        let Some(id) = nearest else {
            return false;
        };
        let is_open = self
            .batches
            .iter()
            .filter_map(|batch| batch.map_door.as_ref())
            .find(|door| door.id == id)
            .is_some_and(|door| door.target > 0.5);
        let target = if is_open { 0.0 } else { 1.0 };
        for batch in &mut self.batches {
            if let Some(door) = &mut batch.map_door {
                if door.id == id {
                    door.target = target;
                }
            }
        }
        self.menu.message = if target > 0.5 {
            "Opening door".into()
        } else {
            "Closing door".into()
        };
        true
    }
    fn update_map_doors(&mut self, dt: f32) {
        let queue = &self.queue;
        for batch in &mut self.batches {
            let (base, buffer, map_door) = (&batch.base, &batch.buffer, &mut batch.map_door);
            let Some(door) = map_door else {
                continue;
            };
            let difference = door.target - door.angle;
            if difference.abs() <= 0.0001 {
                continue;
            }
            door.angle += difference.signum() * (dt * 2.5).min(difference.abs());
            let raw = car_damage::pose_map_door(base, door.pivot, door.door, door.angle);
            queue.write_buffer(buffer, 0, bytemuck::cast_slice(&raw));
        }
        // The original COL is static. Once a hinged door is mostly open, ignore
        // only the vertical collision faces under its DFF bounds so the player
        // can pass through; floors and ceilings remain intact.
        let mut open_bounds = Vec::new();
        for batch in &self.batches {
            if let Some(door) = &batch.map_door {
                // A single door can contain several atomics/material batches.
                // Keep every atomic's bounds so all corresponding COL faces
                // are released while the complete door assembly is open.
                if door.angle >= 0.85 {
                    open_bounds.push(door.bounds);
                }
            }
        }
        if let Some(collision) = &mut self.collision {
            collision.set_open_door_bounds(open_bounds);
        }
    }
    fn update(&mut self) {
        self.build_mode_begin_frame();
        let now = Instant::now();
        let dt = if self.menu.page.is_some() {
            0.0
        } else {
            (now - self.last)
                .as_secs_f32()
                .min(if self.driving { 0.25 } else { 0.05 })
        };
        self.last = now;
        if self.menu.settings.fixed_hour.is_none() {
            // One game minute per real second, as in San Andreas.
            self.daycycle.advance(dt);
        } else {
            self.daycycle.advance_weather(dt);
        }
        self.daycycle.fixed_weather = self.menu.settings.fixed_weather.map(usize::from);
        self.play_logic_update();
        self.daycycle
            .set_position(ORIGIN[0] + self.position.x, ORIGIN[1] - self.position.z);
        let right = Vec3::new(self.yaw.cos(), 0.0, -self.yaw.sin());
        let rain = if self.interior == 0 {
            self.lighting.rain
        } else {
            0.0
        };
        self.rain.update(self.position, right, rain, dt);
        self.tyre_smoke.update(right, Vec3::Y, dt);
        let stream_started = Instant::now();
        self.stream_world();
        self.update_screens();
        self.metrics.stream_ms = stream_started.elapsed().as_secs_f64() * 1000.;
        if let Some(ref cut) = self.animation {
            let duration = cut
                .camera_keys
                .as_ref()
                .and_then(|keys| keys.last())
                .map(|key| key.seconds)
                .unwrap_or_else(|| cut.keys.last().unwrap().seconds)
                .max(0.01);
            let time = (now - self.started).as_secs_f32() % duration;
            let after = cut.keys.partition_point(|key| key.seconds < time);
            let a = &cut.keys[after.saturating_sub(1)];
            let b = &cut.keys[after.min(cut.keys.len() - 1)];
            let factor = if b.seconds > a.seconds {
                (time - a.seconds) / (b.seconds - a.seconds)
            } else {
                0.0
            };
            let qa = Quat::from_xyzw(a.rotation[0], a.rotation[1], a.rotation[2], a.rotation[3])
                .normalize();
            let qb = Quat::from_xyzw(b.rotation[0], b.rotation[1], b.rotation[2], b.rotation[3])
                .normalize();
            let rotation = qa.slerp(qb, factor);
            let ta = Vec3::from_array(a.translation);
            let tb = Vec3::from_array(b.translation);
            let translation = ta.lerp(tb, factor);
            for batch in &self.batches {
                if !batch.animated {
                    continue;
                }
                let mut raw = batch.base.clone();
                for vertex in raw.as_chunks_mut::<9>().0.iter_mut() {
                    let original = Vec3::new(vertex[0], -vertex[2], vertex[1]);
                    let placed = rotation * original + translation;
                    vertex[0] = placed.x;
                    vertex[1] = placed.z + cut.height_offset;
                    vertex[2] = -placed.y;
                }
                self.queue
                    .write_buffer(&batch.buffer, 0, bytemuck::cast_slice(&raw));
            }
        }
        // UV tracks only touch their small animated material batches. Positions,
        // static map buffers and collision meshes remain unchanged.
        for batch in &self.batches {
            let Some(track) = &batch.uv_animation else {
                continue;
            };
            let matrix = track.matrix((now - self.started).as_secs_f32());
            let mut raw = batch.base.clone();
            for vertex in raw.as_chunks_mut::<9>().0.iter_mut() {
                let uv = sa_assets::uvanim::UvAnimation::transform(matrix, [vertex[3], vertex[4]]);
                vertex[3..5].copy_from_slice(&uv);
            }
            self.queue
                .write_buffer(&batch.buffer, 0, bytemuck::cast_slice(&raw));
        }
        let previous_position = self.position;
        let forward = Vec3::new(
            self.yaw.sin() * self.pitch.cos(),
            self.pitch.sin(),
            self.yaw.cos() * self.pitch.cos(),
        );
        let right = Vec3::new(-self.yaw.cos(), 0.0, self.yaw.sin());
        let (keys, pad) = self.allowed_input();
        let car_frozen = self.car_frozen();
        let mut motion = Vec3::ZERO;
        let down = self.lying();
        let alive = if down { 0.0 } else { 1.0 };
        let goal = if down {
            -std::f32::consts::FRAC_PI_2
        } else {
            0.0
        };
        self.tilt += (goal - self.tilt).clamp(-4.0 * dt, 4.0 * dt);
        let forward_input = (pad.move_y + f32::from(keys.contains(&KeyCode::KeyW))
            - f32::from(keys.contains(&KeyCode::KeyS)))
        .clamp(-1.0, 1.0)
            * alive;
        let strafe_input = (pad.move_x + f32::from(keys.contains(&KeyCode::KeyD))
            - f32::from(keys.contains(&KeyCode::KeyA)))
        .clamp(-1.0, 1.0)
            * alive;
        motion += (forward * forward_input + right * strafe_input).clamp_length_max(1.0);
        motion.y +=
            f32::from(keys.contains(&KeyCode::KeyE)) - f32::from(keys.contains(&KeyCode::KeyQ));
        motion = motion.clamp_length_max(1.0);
        let speed = if keys.contains(&KeyCode::ShiftLeft) || keys.contains(&KeyCode::ShiftRight) {
            self.menu.settings.fly_speed * 4.0
        } else {
            self.menu.settings.fly_speed
        };
        let speed = if pad.sprint { speed * 4.0 } else { speed };
        if !self.walking || self.driving || self.passenger.is_some() {
            self.locomotion.stop();
        }
        let mut vehicle_changes = Vec::new();
        if self.passenger.is_some() {
            // The host grants the seat; the interpolated remote car drives its camera.
        } else if self.driving && car_frozen {
            if let Some((car, _)) = &mut self.car {
                car.stop();
            }
        } else if self.driving {
            if let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) {
                let previous = car.position;
                let throttle = (f32::from(keys.contains(&KeyCode::KeyW))
                    - f32::from(keys.contains(&KeyCode::KeyS))
                    + pad.throttle)
                    .clamp(-1.0, 1.0);
                let steer = controller::car_steering(
                    keys.contains(&KeyCode::KeyA),
                    keys.contains(&KeyCode::KeyD),
                    pad.move_x,
                );
                let handbrake = keys.contains(&KeyCode::Space) || pad.handbrake;
                // The arrow keys, numpad 8/2 or the left stick tip the nose in
                // mid-air, so holding the gas over a jump doesn't. Both pedals
                // together at a standstill are a burnout.
                let key = |codes: [KeyCode; 2]| codes.iter().any(|code| keys.contains(code));
                let nose = f32::from(key([KeyCode::ArrowUp, KeyCode::Numpad8]))
                    - f32::from(key([KeyCode::ArrowDown, KeyCode::Numpad2]));
                car.set_rigid(self.menu.settings.rigid_cars);
                car.set_stunt_input(
                    nose + pad.move_y,
                    keys.contains(&KeyCode::KeyW) && keys.contains(&KeyCode::KeyS) || pad.burnout,
                );
                car.step(
                    world,
                    throttle,
                    steer,
                    handbrake,
                    self.menu.settings.vehicle_handling,
                    dt,
                );
                if dt > 0.0 {
                    self.skids
                        .update(car, skids::intensity(car, throttle, handbrake));
                    self.tyre_smoke.emit(car, tyre_smoke::intensity(car), dt);
                }
                // Nitro burns on fire or left Ctrl, as in SA.
                let nitro = self.fire_held || keys.contains(&KeyCode::ControlLeft) || pad.fire;
                self.pickups.boost(car, nitro, dt);
                vehicle_changes = self.pickups.update(car, dt);
                let center = [ORIGIN[0] + car.position.x, ORIGIN[1] - car.position.z];
                if streaming::distance(center, self.region) > RADIUS - 60.0 {
                    car.position = previous;
                    car.stop();
                }
                // Ease the chase camera and radar heading behind the car instead
                // of locking them to every small yaw correction of the body.
                // The mouse orbits freely around the car; after a short pause
                // the camera swings back behind it, as in SA.
                self.car_look_idle += dt;
                if self.menu.settings.car_camera_recenter && self.car_look_idle > 1.5 {
                    let turn = car.yaw - self.yaw;
                    let ease = 1.0 - (-5.0 * dt).exp();
                    self.yaw += turn.sin().atan2(turn.cos()) * ease;
                    self.pitch -= self.pitch * ease;
                }
                let elevation = (0.45 - self.pitch).clamp(-0.1, 1.4);
                let behind = Vec3::new(self.yaw.sin(), 0.0, self.yaw.cos());
                let offset = (-behind * elevation.cos() + Vec3::Y * elevation.sin()) * 7.8;
                self.position =
                    world.clip_camera(car.position + Vec3::Y, car.position + Vec3::Y + offset);
            }
        } else if let (true, Some((place, heading)), Some(player)) = (
            self.walking,
            self.script_view.wishes.carried,
            &mut self.player,
        ) {
            // Somebody leads or carries them.
            let [x, y, z] = place;
            let to = Vec3::new(x - ORIGIN[0], z, ORIGIN[1] - y);
            player.feet += (to - player.feet) * (1.0 - (-12.0 * dt).exp());
            player.vertical_speed = 0.0;
            self.ped_yaw = heading.to_radians();
            self.position = player.eye();
        } else if self.walking && self.script_view.wishes.frozen {
            self.locomotion.stop();
        } else if self.walking {
            if let Some(left) = &mut self.entering_car {
                *left -= dt;
                if *left <= 0.0 {
                    self.entering_car = None;
                    self.driving = true;
                    self.network_car_spawned = true;
                    self.keys.clear();
                }
            }
            if let (Some(world), Some(player)) = (&self.collision, &mut self.player) {
                // Stand still while climbing into the car.
                let motion = if self.entering_car.is_some() {
                    Vec3::ZERO
                } else {
                    motion
                };
                let direction = Vec3::new(motion.x, 0.0, motion.z).clamp_length_max(1.0);
                let gait = if pad.sprint
                    || keys.contains(&KeyCode::ShiftLeft)
                    || keys.contains(&KeyCode::ShiftRight)
                {
                    locomotion::Gait::Sprint
                } else if keys.contains(&KeyCode::AltLeft) {
                    locomotion::Gait::Walk
                } else {
                    locomotion::Gait::Run
                };
                let mut velocity = self.locomotion.update(direction, gait, dt);
                if gait != locomotion::Gait::Walk {
                    velocity *= 1.0 + self.script_view.wishes.faster;
                }
                let jump = !down && (keys.contains(&KeyCode::Space) || pad.jump);
                if let Some(water) = &self.water {
                    player.step_in_water(world, water, ORIGIN, velocity, jump, dt);
                } else if self.interior != 0 {
                    player.step_in_room(world, velocity, jump, dt);
                } else {
                    player.step(world, velocity, jump, dt);
                }
                self.position = player.eye();
            }
        } else {
            self.position += motion.normalize_or_zero() * dt * speed;
        }
        for id in vehicle_changes {
            self.change_vehicle(id);
        }
        self.resolve_vehicle_contacts();
        if self.walking && !self.driving && (self.third_person || self.body_shadow()) {
            if let (Some((ped, batches)), Some(player)) = (&self.ped, &self.player) {
                if dt > 0.0 {
                    let delta = self.position - previous_position;
                    let horizontal = Vec3::new(delta.x, 0.0, delta.z);
                    let speed = horizontal.length() / dt;
                    let aiming = self.aim_held
                        && !self.scripts.control_disabled(&[25])
                        && self.arsenal.held().is_some();
                    self.ped_animator.update(
                        animation::Input {
                            speed,
                            grounded: player.grounded,
                            vertical_speed: player.vertical_speed,
                            dead: false,
                            aiming,
                        },
                        dt,
                        |name| ped.clip_duration(name),
                    );
                    if aiming {
                        // Aiming turns CJ to face where the camera looks.
                        self.ped_yaw = locomotion::turn_toward(self.ped_yaw, self.yaw, dt);
                    } else if horizontal.length_squared() > 0.00001 {
                        self.ped_yaw = locomotion::turn_toward(
                            self.ped_yaw,
                            horizontal.x.atan2(horizontal.z),
                            dt,
                        );
                    }
                }
                let posed =
                    ped.blend_with_clothing(&self.ped_animator.plays(), ped.clothing_mask());
                match posed {
                    Ok(posed) => {
                        let rotation = Quat::from_rotation_y(self.ped_yaw + std::f32::consts::PI);
                        for (mesh, batch) in posed.iter().zip(batches) {
                            let mut raw = Vec::with_capacity(mesh.vertices.len() * 9);
                            for vertex in &mesh.vertices {
                                let position =
                                    rotation * Vec3::from_array(vertex.position) + player.feet;
                                raw.extend(position.to_array());
                                raw.extend(vertex.uv);
                                raw.extend(vertex.color);
                            }
                            self.queue
                                .write_buffer(&batch.buffer, 0, bytemuck::cast_slice(&raw));
                        }
                    }
                    Err(error) => {
                        self.menu.message = format!("Player animation failed: {error}");
                    }
                }
            } else if let (Some(player), true) = (&self.player, self.pack.characters.is_some()) {
                // A content pack's own character, dressed as the server says.
                let delta = self.position - previous_position;
                let horizontal = Vec3::new(delta.x, 0.0, delta.z);
                if horizontal.length_squared() > 0.00001 {
                    self.ped_yaw =
                        locomotion::turn_toward(self.ped_yaw, horizontal.x.atan2(horizontal.z), dt);
                }
                let speed = if dt > 0.0 {
                    horizontal.length() / dt
                } else {
                    0.0
                };
                let (feet, airborne) = (player.feet, !player.grounded);
                self.pose_local_character(feet, speed, airborne, dt);
            } else if let (Some(player), false) = (&self.player, self.placeholder_player.is_empty())
            {
                // No ped model (SARE Testbed): turn the stand-in to face
                // where it walks and place it at the player's feet.
                let delta = self.position - previous_position;
                let horizontal = Vec3::new(delta.x, 0.0, delta.z);
                if horizontal.length_squared() > 0.00001 {
                    self.ped_yaw =
                        locomotion::turn_toward(self.ped_yaw, horizontal.x.atan2(horizontal.z), dt);
                }
                let rotation = Quat::from_rotation_y(self.ped_yaw);
                let place = (rotation, player.feet);
                let look = Default::default();
                car_damage::place_car(&self.queue, &self.placeholder_player, &look, place, None);
            }
        }
        self.update_map_doors(dt);
        self.pose_held_gun();
        self.npc_seconds += dt;
        for npc in &self.spawned_peds {
            let source = if npc.model == self.active_ped {
                self.ped.as_ref()
            } else {
                self.ped_catalog.get(npc.model).and_then(|p| p.as_ref())
            };
            if let Some((ped, _)) = source {
                if let Ok(posed) = ped.frame("idle_stance", self.npc_seconds) {
                    let rotation = Quat::from_rotation_y(npc.yaw + std::f32::consts::PI);
                    for (mesh, batch) in posed.iter().zip(&npc.batches) {
                        let mut raw = Vec::with_capacity(mesh.vertices.len() * 9);
                        for vertex in &mesh.vertices {
                            raw.extend(
                                (rotation * Vec3::from_array(vertex.position) + npc.feet)
                                    .to_array(),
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
        let look = self.own_car_look();
        if let (Some((car, batches)), Some(look)) = (&self.car, look) {
            let pose = sa_net::VehiclePose {
                position: car.position.to_array(),
                yaw: car.yaw,
                pitch: car.pitch,
                roll: car.roll,
                ..sa_net::VehiclePose::default()
            };
            let rotation = car.model_orientation();
            if multiplayer::car_changed(self.car_render_pose, pose)
                || look != self.car_render_look
                || rotation != self.car_render_rotation
                || self.pack.paint != self.pack.rendered_paint
            {
                self.car_uploads += 1;
                self.car_render_rotation = rotation;
                self.pack.rendered_paint = self.pack.paint;
                let place = (rotation, car.position);
                self.car_uploaded_bytes +=
                    car_damage::place_car(&self.queue, batches, &look, place, self.pack.paint);
                self.car_render_pose = Some(pose);
                self.car_render_look = look;
            }
        }
        if self.driving && self.third_person && self.pack.characters.is_some() {
            self.pose_seated_character(dt);
        }
        // A content pack or playtest has no map to recover on: falling off
        // its edge puts the player back at the spawn point.
        let in_play = self.build.as_ref().is_none_or(|build| build.playtesting);
        if self.streamer.is_none()
            && self.world_spawn.is_some()
            && in_play
            && (self.walking || self.driving)
            && (self.position.y < -100.0 || !self.position.is_finite())
        {
            runtime_log::line("Fell out of the world: back to the spawn point");
            self.respawn();
        }
        if self.streamer.is_some() {
            let center = [ORIGIN[0] + self.position.x, ORIGIN[1] - self.position.z];
            if streaming::distance(center, self.region) > RADIUS - 50.0 {
                self.position = previous_position;
                if let Some(player) = &mut self.player {
                    player.feet.x = previous_position.x;
                    player.feet.z = previous_position.z;
                }
            }
            if self.position.y < -100.0 {
                self.respawn();
            }
        }
        self.update_network();
        self.sync_attached_objects();
        self.update_traffic(dt);
        self.update_police(dt);
        self.pose_traffic();
        self.update_shared_traffic(dt);
        self.update_crowd(dt);
        self.update_weapons(dt);
        self.update_car_damage(dt);
        let mut glows = [sa_scene::Vertex::default(); car_damage::FIRE_VERTICES];
        self.fire_glow_count = self.fire_glows(&mut glows);
        if self.fire_glow_count > 0 {
            self.queue
                .write_buffer(&self.fire_glows, 0, bytemuck::cast_slice(&glows));
        }
        let camera_time = self.trailer_camera.or_else(|| {
            self.animation.as_ref().and_then(|cut| {
                let keys = cut.camera_keys.as_ref()?;
                let duration = keys.last().unwrap().seconds.max(0.01);
                let seconds = (now - self.started).as_secs_f32() % duration;
                let after = keys.partition_point(|key| key.seconds < seconds);
                let a = &keys[after.saturating_sub(1)];
                let b = &keys[after.min(keys.len() - 1)];
                let factor = if b.seconds > a.seconds {
                    (seconds - a.seconds) / (b.seconds - a.seconds)
                } else {
                    0.0
                };
                let convert = |p: [f32; 3]| Vec3::new(p[0], p[2] + cut.height_offset, -p[1]);
                Some((
                    convert(a.position).lerp(convert(b.position), factor),
                    convert(a.target).lerp(convert(b.target), factor),
                    a.fov + (b.fov - a.fov) * factor,
                ))
            })
        });
        if let Some((position, _, _)) = camera_time {
            self.position = position;
        }
        if let Some(audio) = &mut self.audio {
            let orientation = if let Some((_, target, _)) = camera_time {
                let forward = (target - self.position).normalize_or_zero();
                Quat::from_rotation_arc(Vec3::NEG_Z, forward)
            } else {
                // Ears look along -Z, the camera at yaw 0 along +Z.
                Quat::from_rotation_y(self.yaw + std::f32::consts::PI)
                    * Quat::from_rotation_x(self.pitch)
            };
            if let Err(error) = audio.set_listener(self.position.to_array(), orientation.to_array())
            {
                eprintln!("Audio listener update failed: {error:#}");
            }
        }
        self.update_gameplay_audio(dt);
        let target = camera_time
            .map(|(_, target, _)| target)
            .or_else(|| {
                self.animation.as_ref().map(|cut| {
                    let original = Vec3::new(cut.target[0], cut.target[2], -cut.target[1]);
                    let seconds = (now - self.started).as_secs_f32()
                        % cut.keys.last().unwrap().seconds.max(0.01);
                    let key = &cut.keys[cut
                        .keys
                        .partition_point(|key| key.seconds < seconds)
                        .saturating_sub(1)];
                    original
                        + Vec3::new(key.translation[0], key.translation[2], -key.translation[1])
                })
            })
            .unwrap_or(self.position + forward);
        let target = if let Some(car) = self.passenger_car.filter(|_| self.passenger.is_some()) {
            Vec3::from_array(car.position) + Vec3::Y
        } else if self.driving {
            self.car
                .as_ref()
                .map(|(c, _)| c.position + Vec3::Y)
                .unwrap_or(target)
        } else {
            target
        };
        let target = if self.position.distance_squared(target) < 0.0001 {
            self.position + forward
        } else {
            target
        };
        let (view_position, target) = if self.third_person
            && self.walking
            && !self.driving
            && (self.ped.is_some() || !self.placeholder_player.is_empty())
        {
            let target = self.position - Vec3::Y * 0.5;
            let desired = target - forward * 4.0 + Vec3::Y * 0.7;
            let camera = self
                .collision
                .as_ref()
                .map_or(desired, |world| world.clip_camera(target, desired));
            (
                camera,
                if camera.distance_squared(target) < 0.0001 {
                    camera + forward
                } else {
                    target
                },
            )
        } else {
            (self.position, target)
        };
        let fov = camera_time
            .map(|(_, _, fov)| fov)
            .or_else(|| self.animation.as_ref().map(|cut| cut.fov))
            .unwrap_or(self.menu.settings.fov);
        let (view_position, target, fov) = self.concert_camera(dt, view_position, target, fov);
        let (view_position, target, up, fov) = self.scripted_camera(view_position, target, fov);
        // Not in the way of the player's own view, but a script's camera wants them.
        // At the wheel `position` is the camera, and they sit in the car.
        let body = match &self.car {
            Some((car, _)) if self.driving => car.position,
            _ => self.position - Vec3::Y * 0.5,
        };
        self.ped_visible = self.script_view.wishes.camera.is_some()
            || view_position.distance_squared(body) >= 1.5f32.powi(2);
        let view = Mat4::look_at_rh(view_position, target, up);
        let projection = Mat4::perspective_rh(
            fov.to_radians(),
            self.size.width.max(1) as f32 / self.size.height.max(1) as f32,
            // Reversed floating-point depth retains precision on distant roads.
            3500.0,
            0.1,
        );
        let camera_matrix = projection * view;
        self.follow_view(view_position, target, fov, camera_matrix);
        self.frustum = culling::Frustum::new(camera_matrix);
        let jittered = self.draw_settings().temporal_aa.then(|| {
            temporal::jittered(
                camera_matrix,
                self.postprocess.temporal.jitter(),
                self.postprocess.size,
            )
        });
        self.queue.write_buffer(
            &self.camera,
            0,
            bytemuck::cast_slice(&jittered.unwrap_or(camera_matrix).to_cols_array()),
        );
        let hour = self
            .menu
            .settings
            .fixed_hour
            .map_or(self.daycycle.minutes / 60.0, f32::from);
        let mut lighting = self.daycycle.lighting(hour);
        if let Some(weather) = self.world_weather() {
            daycycle::apply_weather(&mut lighting, weather, hour);
        }
        self.apply_world_environment(&mut lighting);
        if self.interior != 0 {
            // Interiors keep their own baked lighting at every hour.
            lighting.ambient = Vec3::ONE;
            lighting.daylight = 0.0;
            lighting.fog = 1.0;
            lighting.rain = 0.0;
        }
        self.natural = self.standalone && self.interior == 0 && self.draw_settings().natural_light;
        let shadows = self.shadows_active();
        if let Some(world) = self.collision.as_ref().filter(|_| self.natural) {
            let roof = natural::roof_over(world, view_position);
            // Eyes take a moment, but not after a jump to another place.
            let jump = self.reflections.eye.distance(view_position) > 8.0;
            let step = if jump { 1.0 } else { (dt * 2.0).min(1.0) };
            self.indoors += (roof - self.indoors) * step;
        }
        let natural = self
            .natural
            .then(|| natural::light(&mut lighting, hour, shadows, self.indoors));
        self.cloud_time += dt;
        self.lighting = lighting;
        self.wetness = dampen(self.wetness, lighting.rain, dt);
        let enhanced = self.draw_settings().enhanced_lighting;
        self.queue.write_buffer(
            &self.camera,
            64,
            bytemuck::cast_slice(&[
                view_position.x,
                view_position.y,
                view_position.z,
                f32::from(enhanced),
                if self.interior == 0 && self.menu.settings.atmospheric_fog {
                    1.0
                } else {
                    0.0
                },
                if self.interior == 0 {
                    self.menu.settings.sun_lighting
                } else {
                    0.0
                },
                if self.shadows_active() {
                    lighting.shadow
                } else {
                    0.0
                },
                lighting.fog,
            ]),
        );
        self.reflections = postprocess::Reflections {
            view_projection: camera_matrix,
            eye: view_position,
            wetness: if enhanced && self.interior == 0 {
                self.wetness
            } else {
                0.0
            },
            sky: lighting.sky,
            jittered,
            look: self.world_look(),
            sun: natural
                .filter(|_| shadows && self.draw_settings().light_effects)
                .map(|natural| (natural.sky_sun, natural.rays(&lighting))),
        };
        let light = if self.natural {
            // Mostly what lies ahead, where the player looks.
            let ahead = (target - view_position).with_y(0.0).normalize_or_zero();
            let focus = self.position + ahead * shadow::FAR_RADIUS * 0.35;
            let far = &mut self.far_shadow;
            far.age += 1;
            // Without shadows nothing is drawn, so what the map holds is old.
            far.due = !shadows || far.age >= shadow::FAR_EVERY || far.focus.distance(focus) > 40.0;
            if far.due {
                far.age = if shadows { 0 } else { shadow::FAR_EVERY };
                far.focus = focus;
                far.matrix = shadow::light_matrix(focus, lighting.sun, shadow::FAR_RADIUS);
                far.frustum = culling::Frustum::new(far.matrix);
            }
            let focus = self.position + ahead * shadow::NEAR_RADIUS * 0.6;
            shadow::light_matrix(focus, lighting.sun, shadow::NEAR_RADIUS)
        } else {
            self.far_shadow.age = shadow::FAR_EVERY;
            shadow::light_matrix(self.position, lighting.sun, shadow::RADIUS)
        };
        self.light_frustum = culling::Frustum::new(light);
        self.near_light = light;
        self.queue.write_buffer(
            &self.camera,
            96,
            bytemuck::cast_slice(&light.to_cols_array()),
        );
        self.queue.write_buffer(
            &self.camera,
            160,
            bytemuck::cast_slice(&[
                lighting.sun.extend(lighting.daylight).to_array(),
                lighting
                    .sun_color
                    .extend(if enhanced && self.interior == 0 {
                        self.wetness
                    } else {
                        0.0
                    })
                    .to_array(),
                lighting.ambient.extend(0.0).to_array(),
                lighting.sky.extend(0.0).to_array(),
            ]),
        );
        // Object lights light what is near them at night (the Lamp lighting
        // setting; light editor graphics turn it off).
        let night = 1.0 - lighting.daylight.clamp(0.0, 1.0);
        let lamps = self.draw_settings().lamp_lighting;
        let lights = if lamps && self.interior == 0 {
            self.point_lights(view_position, night > 0.02)
        } else {
            (Vec::new(), 0.0)
        };
        let (lights, range) = lights;
        self.music_lamps = lights.iter().any(|lamp| lamp.follows.is_some());
        self.beams = if night > 0.02 && self.interior == 0 {
            self.cars_with_lights(view_position)
        } else {
            Vec::new()
        };
        let mut data = vec![0.0, range, 0.0, 0.0];
        let music = self.screens.music();
        let seen = |position: Vec3, reach: f32| {
            let around = culling::Bounds::around(position, reach);
            !self.culling_enabled || self.frustum.visible(Some(around))
        };
        for lamp in lights.iter().filter(|lamp| seen(lamp.position, lamp.reach)) {
            // One that follows the music shines day and night, and so does a
            // steady one (softer by day, when everything is brighter).
            let strength = match lamp.follows {
                None => night * 1.8,
                Some(sa_scene::lights::MusicBand::Steady) => 0.45 + night * 0.45,
                Some(band) => music[band as usize] * 2.5,
            };
            // The farthest fade out, so that none pops up or goes away.
            let far = lamp.position.distance(view_position) / range.max(0.001);
            let strength = strength * ((1.0 - far) * 4.0).clamp(0.0, 1.0);
            data.extend(lamp.position.extend(lamp.reach).to_array());
            data.extend(Vec3::from_array(lamp.color).extend(strength).to_array());
        }
        // Headlights have a reach below zero, and where they point for colour.
        for beam in self.beams.iter().filter(|_| lamps) {
            let ahead = beam.lamps() + beam.forward * (BEAM_REACH * 0.5);
            if seen(ahead, BEAM_REACH * 0.6) {
                data.extend(beam.lamps().extend(-BEAM_REACH).to_array());
                data.extend(beam.forward.extend(night).to_array());
            }
        }
        data[0] = ((data.len() - 4) / 8) as f32;
        data.resize(4 + (MAX_POINT_LIGHTS + MAX_BEAMS) * 8, 0.0);
        data.extend(music);
        data.extend(natural.map_or([0.0; natural::FLOATS], |natural| {
            natural.uniform(shadows.then_some(self.far_shadow.matrix), self.cloud_time)
        }));
        self.queue
            .write_buffer(&self.camera, 224, bytemuck::cast_slice(&data));
    }
    /// World batches inside `frustum`, followed by every car and ped.
    fn mlo_batch_visible(&self, batch: &GpuBatch) -> bool {
        let Some((_, tag)) = batch.texture_key.split_once("|mlo|") else {
            return true;
        };
        let mut fields = tag.split('|');
        let (Some(mlo_index), Some(entity_index)) = (
            fields.next().and_then(|value| value.parse::<usize>().ok()),
            fields.next().and_then(|value| value.parse::<usize>().ok()),
        ) else {
            return true;
        };
        let world = [
            ORIGIN[0] + self.position.x,
            ORIGIN[1] - self.position.z,
            self.position.y,
        ];
        self.streamer
            .as_ref()
            .is_none_or(|streamer| streamer.mlo_entity_visible(mlo_index, entity_index, world))
    }
    /// The player's own body throws a shadow also while the camera is too
    /// close to show it, or looks out of its eyes.
    fn body_shadow(&self) -> bool {
        self.natural && self.walking && !self.driving && self.shadows_active()
    }
    /// What stands between the sun and the ground: all that is drawn, and
    /// the player's body when only its shadow can be seen.
    fn shadow_casters<'a>(&'a self, eyes: &'a Eyes<'a>) -> impl Iterator<Item = &'a GpuBatch> + 'a {
        let unseen = self.body_shadow() && !(self.third_person && self.ped_visible);
        let body: &[GpuBatch] = match &self.ped {
            _ if !unseen => &[],
            Some((_, batches)) => batches,
            None if self.pack.characters.is_some() => &self.pack.batches,
            None => &self.placeholder_player,
        };
        self.drawn_batches(eyes).chain(body)
    }
    /// The nearest cars that shine ahead of them: those with a driver.
    fn cars_with_lights(&self, eye: Vec3) -> Vec<Beam> {
        let own = self
            .car
            .iter()
            .filter(|_| self.driving && !self.pack.car_stowed && !self.build_mode_editing())
            .map(|(c, _)| Beam::new(c.position, c.yaw, c.pitch, c.size, c.clearance));
        let traffic = self.traffic.cars.iter().filter(|c| c.burnt_for == 0.0);
        let traffic = traffic.map(|c| Beam::new(c.position, c.yaw, c.pitch, c.size, 0.6));
        let theirs = self.remote_traffic.iter().map(|c| c.beam());
        let players = self.remote_actors.iter().filter_map(|a| a.beam());
        let mut cars: Vec<Beam> = own
            .chain(traffic)
            .chain(theirs)
            .chain(players)
            .filter(|c| c.position.distance(eye) < 200.0)
            .collect();
        cars.sort_by(|a, b| {
            let far = |c: &Beam| c.position.distance_squared(eye);
            far(a).total_cmp(&far(b))
        });
        cars.truncate(MAX_BEAMS);
        cars
    }
    fn drawn_batches<'a>(&'a self, eyes: &'a Eyes<'a>) -> impl Iterator<Item = &'a GpuBatch> + 'a {
        let frustum = eyes.frustum;
        // Those who move, by where they are and how far they reach from there.
        let seen = move |at: Vec3, reach: f32| !self.culling_enabled || eyes.see(at, reach);
        self.batches
            .iter()
            .filter(|batch| !is_glow(batch) && !(self.natural && is_painted_sky(batch)))
            .filter(|batch| self.mlo_batch_visible(batch))
            .filter(move |batch| !self.culling_enabled || frustum.visible(batch.bounds))
            .chain(
                self.car
                    .iter()
                    .filter(|_| !self.pack.car_stowed && !self.build_mode_editing())
                    .filter(move |(car, _)| seen(car.position, CAR_REACH))
                    .flat_map(|(_, b)| eyes.car(b, 0)),
            )
            .chain(self.spawned_peds.iter().flat_map(|p| &p.batches))
            .chain(
                self.traffic_meshes
                    .iter()
                    .filter(move |m| seen(m.position, CAR_REACH))
                    .flat_map(|m| eyes.car(&m.batches, m.level)),
            )
            .chain(
                self.remote_traffic
                    .iter()
                    .filter(move |c| seen(c.position, CAR_REACH))
                    .flat_map(|c| eyes.car(&c.batches, c.level)),
            )
            .chain(
                self.crowd_meshes
                    .iter()
                    .filter(move |m| seen(m.feet, PERSON_REACH))
                    .flat_map(|m| &m.batches),
            )
            .chain(
                self.remote_actors
                    .iter()
                    .filter(|a| a.visible)
                    .flat_map(move |a| {
                        let car = a.car_visible && a.car_at().is_some_and(|at| seen(at, CAR_REACH));
                        let car = eyes.car(&a.car, a.car_level).filter(move |_| car);
                        let body =
                            (a.ped_visible || a.seated_visible) && seen(a.body_at(), PERSON_REACH);
                        car.chain(a.ped.iter().filter(move |_| body))
                    }),
            )
            .chain(
                self.ped
                    .iter()
                    .filter(|_| {
                        self.third_person && self.walking && !self.driving && self.ped_visible
                    })
                    .flat_map(|(_, b)| b),
            )
            .chain(self.pack.batches.iter().filter(|_| self.character_drawn()))
            .chain(self.placeholder_player.iter().filter(|_| {
                self.ped.is_none()
                    && self.pack.characters.is_none()
                    && self.third_person
                    && self.walking
                    && !self.driving
                    && self.ped_visible
            }))
            .chain(
                self.gun_drawn
                    .and_then(|id| self.gun_meshes.get(&id))
                    .into_iter()
                    .flatten()
                    .flatten(),
            )
            .chain(self.play_logic.iter().flat_map(|play| play.batches()))
            .chain(self.build.iter().flat_map(|build| {
                build
                    .gpu
                    .objects
                    .iter()
                    .filter(|(id, object)| {
                        if !build.playtesting {
                            return build.doc.layout.effective_visible(**id);
                        }
                        // Playtest: what the gameplay shows; no markers or
                        // stand-ins for missing models.
                        self.play_logic_visible(**id)
                            .unwrap_or_else(|| build.doc.layout.effective_visible(**id))
                            && !object.placeholder
                            && !object.editor_only()
                    })
                    .flat_map(|(_, object)| &object.batches)
                    .chain(build.gpu.ghost.iter().flat_map(|ghost| &ghost.batches))
            }))
    }
    /// What the camera sees: solid batches from near to far, so near walls
    /// hide what is behind them before it is shaded, then the see-through
    /// ones in their usual order. Batches without bounds move with the player
    /// or traffic and come first. What has holes waits for the rest, as it
    /// hides nothing before its picture was looked at.
    fn nearest_first<'a>(&'a self, eye: Vec3, eyes: &'a Eyes<'a>) -> Vec<&'a GpuBatch> {
        let mut drawn: Vec<_> = self
            .drawn_batches(eyes)
            .map(|b| {
                let distance = match b.bounds {
                    Some(bounds) if !b.alpha => bounds.distance(eye),
                    _ => 0.0,
                };
                ((b.alpha, !b.solid && !b.alpha), distance, b)
            })
            .collect();
        drawn.sort_by(|a, b| a.0.cmp(&b.0).then(a.1.total_cmp(&b.1)));
        drawn.into_iter().map(|(_, _, b)| b).collect()
    }
    /// How many batches the shadows near by and the world are drawn with.
    fn draw_counts(&self) -> [usize; 2] {
        let casters = self.shadow_casters(&self.near_shadow_eyes()).count();
        [
            casters,
            self.drawn_batches(&Eyes::camera(&self.frustum)).count(),
        ]
    }
    fn near_shadow_eyes(&self) -> Eyes<'_> {
        Eyes {
            simple: true,
            ..Eyes::camera(&self.light_frustum)
        }
    }
    /// The far shadows leave out those whose shadow is all in the sharp ones.
    fn far_shadow_eyes(&self) -> Eyes<'_> {
        Eyes {
            frustum: &self.far_shadow.frustum,
            simple: true,
            besides: Some(&self.near_light),
        }
    }
    fn draw_shadows(
        &self,
        pass: &mut wgpu::RenderPass<'_>,
        eyes: Eyes,
        holes: &wgpu::RenderPipeline,
        solid: &wgpu::RenderPipeline,
    ) {
        // What has holes needs its picture; for the rest its shape will do.
        let (whole, rest): (Vec<_>, Vec<_>) = self.shadow_casters(&eyes).partition(|b| b.solid);
        pass.set_pipeline(solid);
        pass.set_bind_group(1, &self.white, &[]);
        for b in whole {
            b.draw(pass, &self.still);
        }
        pass.set_pipeline(holes);
        for b in rest {
            pass.set_bind_group(1, &b.texture, &[]);
            b.draw(pass, &self.still);
        }
    }
    fn draw_sky(&self, pass: &mut wgpu::RenderPass<'_>) {
        pass.set_pipeline(&self.sky);
        pass.set_bind_group(1, &self.white, &[]);
        pass.draw(0..3, 0..1);
    }
    fn shadows_active(&self) -> bool {
        self.interior == 0 && self.draw_settings().sun_shadows
    }
    /// Back to the world's own spawn point, on foot, when the world has one
    /// and does not stream the map.
    fn back_to_world_spawn(&mut self) -> bool {
        if self.streamer.is_some() {
            return false;
        }
        let (Some((eye, yaw)), Some(world)) = (self.world_spawn, &self.collision) else {
            return false;
        };
        let player = Player::spawn(world, eye);
        self.position = player.eye();
        self.player = Some(player);
        self.walking = true;
        self.driving = false;
        self.yaw = yaw;
        self.pitch = 0.0;
        true
    }
    /// Put the player on foot on the highest ground at a map point (SA x,
    /// y) of the loaded world: the end of travel on a content pack's map.
    fn land_at(&mut self, target: [f32; 2]) {
        self.leave_passenger();
        self.driving = false;
        let Some(world) = &self.collision else {
            return;
        };
        let eye = Vec3::new(target[0] - ORIGIN[0], 500.0, ORIGIN[1] - target[1]);
        let player = Player::spawn(world, eye);
        self.position = player.eye();
        self.player = Some(player);
        self.walking = true;
    }
    fn respawn(&mut self) {
        self.leave_passenger();
        self.arsenal.refill();
        // A car that fell out of the world is put back on the road with the
        // player still at the wheel, instead of throwing them out on foot.
        if self.driving && self.room_entry.is_none() && self.recover_car() {
            return;
        }
        self.driving = false;
        self.spawned_peds.clear();
        if self.back_to_world_spawn() {
            return;
        }
        // Recover on loaded ground rather than teleporting into an unloaded map.
        let eye = Vec3::new(
            self.region[0] - ORIGIN[0],
            500.0,
            ORIGIN[1] - self.region[1],
        );
        if let Some(world) = &self.collision {
            if let Some(entry) = self.room_entry {
                if let Some(player) = world.standing_at(entry, entry.y + 1.0) {
                    self.position = player.eye();
                    self.player = Some(player);
                    self.walking = true;
                }
                return;
            }
            let player = Player::spawn(world, eye);
            self.position = player.eye();
            self.player = Some(player);
        }
    }
    /// A vehicle-change pickup swaps the player's car for the original model
    /// with that vehicles.ide ID, keeping its place, heading and speed.
    fn change_vehicle(&mut self, id: i32) {
        let index = self.car_ids.get(&id).and_then(|model| {
            self.menu
                .cars
                .iter()
                .position(|name| self.original_car_models.get(name) == Some(model))
        });
        let Some(index) = index else {
            self.chat.log(format!(
                "Vehicle change pickup: vehicle {id} is not a drivable car"
            ));
            return;
        };
        if index == self.active_car {
            return;
        }
        self.ensure_car_loaded(index);
        let Some((old, _)) = &self.car else {
            return;
        };
        let (ground, yaw, speed) = (old.position - Vec3::Y * old.clearance, old.yaw, old.speed);
        let Some(next) = self.car_catalog.get_mut(index).and_then(Option::take) else {
            return;
        };
        self.car_catalog[self.active_car] = self.car.replace(next);
        self.active_car = index;
        if let Some((car, _)) = &mut self.car {
            *car = sa_scene::vehicle::Car::new(ground + Vec3::Y * car.clearance, car.clearance)
                .with_handling(car.handling)
                .with_size(car.size);
            car.yaw = yaw;
            car.speed = speed;
        }
        self.car_render_pose = None;
        self.pickups.nitro = 0.0;
        self.network_car_spawned = true;
    }
    /// Put a car there and leave it, for `--smoke-views`.
    fn park_for_picture(&mut self, index: usize, ground: Vec3, yaw: f32) {
        if index != self.active_car {
            let next = self.car_catalog[index].take();
            self.car_catalog[self.active_car] = self.car.take();
            self.car = next;
            self.active_car = index;
        }
        if let Some((car, _)) = &mut self.car {
            car.position = ground + Vec3::Y * car.clearance;
            car.yaw = yaw;
            self.pack.car_stowed = false;
            self.car_render_pose = None;
        }
    }
    fn recover_car(&mut self) -> bool {
        let (Some(world), Some((car, _))) = (&self.collision, &mut self.car) else {
            return false;
        };
        let around = Vec3::new(
            car.position.x,
            car.position.y.max(0.0) + 200.0,
            car.position.z,
        );
        let Some(placed) =
            sa_scene::vehicle::Car::spawn_near(world, around, car.yaw, car.clearance)
        else {
            return false;
        };
        *car = placed.with_handling(car.handling).with_size(car.size);
        self.car_render_pose = None;
        true
    }
    fn spawn_ped(&mut self, index: usize) -> Result<()> {
        self.ensure_ped_loaded(index);
        anyhow::ensure!(
            self.spawned_peds.len() < 8,
            "At most 8 spawned peds. Remove some first."
        );
        let world = self.collision.as_ref().context("No loaded ground")?;
        let side = Vec3::new(self.yaw.cos(), 0.0, -self.yaw.sin());
        let origin = if self.driving {
            self.car
                .as_ref()
                .map(|(car, _)| car.position + Vec3::Y * (1.6 - car.clearance))
                .unwrap_or(self.position)
        } else {
            self.player
                .as_ref()
                .map(|p| p.eye())
                .unwrap_or(self.position)
        };
        let forward = Vec3::new(self.yaw.sin(), 0.0, self.yaw.cos());
        let distance = 3.0 + self.spawned_peds.len() as f32 * 0.7;
        let player = [side, -side, forward, -forward]
            .into_iter()
            .find_map(|direction| {
                world
                    .standing_at(origin + direction * distance, origin.y + 0.5)
                    .filter(|p| world.clip_camera(origin, p.eye()).distance(p.eye()) < 0.1)
            })
            .context("No safe standing space nearby; move to an open road")?;
        let source = if index == self.active_ped {
            self.ped.as_ref()
        } else {
            self.ped_catalog.get(index).and_then(|p| p.as_ref())
        }
        .context("Ped model unavailable")?;
        let rotation = Quat::from_rotation_y(self.yaw + std::f32::consts::PI);
        let batches = source
            .1
            .iter()
            .map(|batch| {
                let mut raw = batch.base.clone();
                for vertex in raw.as_chunks_mut::<9>().0.iter_mut() {
                    let point = rotation * Vec3::new(vertex[0], vertex[1], vertex[2]) + player.feet;
                    vertex[..3].copy_from_slice(&point.to_array());
                }
                let buffer = self
                    .device
                    .create_buffer_init(&wgpu::util::BufferInitDescriptor {
                        label: Some("spawned ped"),
                        contents: bytemuck::cast_slice(&raw),
                        usage: wgpu::BufferUsages::VERTEX | wgpu::BufferUsages::COPY_DST,
                    });
                GpuBatch {
                    bounds: None,
                    texture_key: batch.texture_key.clone(),
                    buffer,
                    count: batch.count,
                    index: None,
                    solid: batch.solid,
                    texture: batch.texture.clone(),
                    alpha: batch.alpha,
                    animated: true,
                    uv_animation: None,
                    base: Vec::new(),
                    place: None,
                    piece: None,
                    level: 0,
                    map_door: None,
                    pieces: Vec::new(),
                }
            })
            .collect();
        self.spawned_peds.push(SpawnedPed {
            model: index,
            feet: player.feet,
            yaw: self.yaw,
            batches,
        });
        Ok(())
    }
    fn apply_menu_action(&mut self, action: Option<menu::Action>) {
        if action.is_some() {
            self.play_menu_sound(sa_audio::MenuSound::Select);
        }
        match action {
            Some(menu::Action::Host) => self.network_action(true),
            Some(menu::Action::Join) => self.network_action(false),
            Some(menu::Action::Browse) => self.browse_network(),
            Some(menu::Action::Disconnect) => self.disconnect_network(),
            Some(menu::Action::Play) => {
                if self.menu.network_active && !self.menu.network_ready {
                    self.menu.message =
                        "Wait until the session and its resources are ready.".into();
                    return;
                }
                self.menu.has_played = true;
                self.menu.message.clear();
                self.menu.page = None;
                self.keys.clear();
                self.last = Instant::now();
                self.capture(true);
            }
            Some(menu::Action::TravelTo(target)) => {
                // A content pack's map: go to the waypoint. The world
                // around it loads first, then the player lands on the
                // ground there.
                self.leave_passenger();
                self.interior_destination = None;
                self.pending_interior_id = Some(0);
                self.room_entry = None;
                self.portal_exit_guard = None;
                self.travel_target = Some(target);
                self.destination = Some(target);
                self.menu.has_played = true;
                self.menu.page = None;
                self.keys.clear();
                self.capture(true);
            }
            Some(menu::Action::Teleport(index)) => {
                self.leave_passenger();
                self.interior_destination = None;
                self.pending_interior_id = Some(0);
                self.room_entry = None;
                self.portal_exit_guard = None;
                self.destination = Some(streaming::DESTINATIONS[index].1);
                self.menu.has_played = true;
                self.menu.page = None;
                self.keys.clear();
                self.capture(true);
            }
            Some(menu::Action::Interior(index)) => {
                self.leave_passenger();
                let target = streaming::INTERIORS[index];
                self.destination = Some([target.position[0], target.position[1]]);
                self.interior_destination = Some(index);
                self.pending_interior_id = Some(target.id);
                self.room_entry = Some(Vec3::new(
                    target.position[0] - ORIGIN[0],
                    target.position[2],
                    ORIGIN[1] - target.position[1],
                ));
                self.portal_exit_guard = None;
                self.menu.has_played = true;
                self.menu.page = None;
                self.keys.clear();
                self.capture(true);
            }
            Some(menu::Action::Quit) => self.quit_requested = true,
            Some(menu::Action::Clothing(index, enabled)) => {
                if let Some((ped, _)) = &mut self.ped {
                    if let Err(error) = ped.set_clothing(index, enabled) {
                        self.menu.message = error.to_string();
                    }
                    self.menu.clothes = ped.clothing_options();
                }
            }
            Some(menu::Action::Car(index)) => {
                self.leave_passenger();
                if self.interior != 0 {
                    self.menu.message = "Vehicles can be spawned outside.".into();
                    return;
                }
                self.ensure_car_loaded(index);
                if index < self.car_catalog.len() {
                    let selected = if index == self.active_car {
                        self.car.as_ref()
                    } else {
                        self.car_catalog[index].as_ref()
                    };
                    let origin = if self.driving {
                        self.car
                            .as_ref()
                            .map(|(c, _)| c.position + Vec3::Y * (1.6 - c.clearance))
                            .unwrap_or(self.position)
                    } else {
                        self.player
                            .as_ref()
                            .map(|p| p.eye())
                            .unwrap_or(self.position)
                    };
                    let placed = selected.and_then(|(c, _)| {
                        self.collision.as_ref().and_then(|world| {
                            sa_scene::vehicle::Car::spawn_near(world, origin, self.yaw, c.clearance)
                                .map(|car| car.with_handling(c.handling).with_size(c.size))
                        })
                    });
                    let Some(placed) = placed else {
                        self.menu.message =
                            "No clear supported space nearby. Move to an open road.".into();
                        return;
                    };
                    if index != self.active_car {
                        if let Some(next) = self.car_catalog[index].take() {
                            self.car_catalog[self.active_car] = self.car.replace(next);
                            self.active_car = index;
                        }
                    }
                    if let Some((car, _)) = &mut self.car {
                        *car = placed;
                    }
                    self.car_render_pose = None;
                    self.driving = true;
                    self.pack.car_stowed = false;
                    // Same as F9 and F: peers keep seeing this car after its owner exits.
                    self.network_car_spawned = true;
                    self.menu.has_played = true;
                    self.menu.message.clear();
                    self.menu.page = None;
                    self.keys.clear();
                    self.capture(true);
                }
            }
            Some(menu::Action::SpawnPed(index)) => match self.spawn_ped(index) {
                Ok(()) => {
                    self.menu.has_played = true;
                    self.menu.message.clear();
                    self.menu.page = None;
                    self.keys.clear();
                    self.capture(true);
                }
                Err(e) => self.menu.message = e.to_string(),
            },
            Some(menu::Action::ClearPeds) => self.spawned_peds.clear(),
            Some(menu::Action::Ped(index)) => {
                self.ensure_ped_loaded(index);
                if index < self.ped_catalog.len() {
                    if index != self.active_ped {
                        if let Some(next) = self.ped_catalog[index].take() {
                            self.ped_catalog[self.active_ped] = self.ped.replace(next);
                            self.active_ped = index;
                        }
                    }
                    if let Some((ped, _)) = &self.ped {
                        self.menu.clothes = ped.clothing_options();
                    }
                    self.menu.has_played = true;
                    self.menu.message.clear();
                    self.menu.page = None;
                    self.keys.clear();
                    self.capture(true);
                }
            }
            Some(menu::Action::Main) => {
                self.disconnect_network();
                self.menu.open(menu::Page::Main);
                self.capture(false);
                self.keys.clear();
            }
            None => {}
        }
    }
    fn apply_audio_settings(&mut self) {
        if let Some(audio) = &mut self.audio {
            let s = &self.menu.settings;
            if let Err(error) =
                audio.set_mix_levels(s.master_volume, s.music_volume, s.effects_volume)
            {
                self.menu.message = format!("Could not apply audio levels: {error}");
            }
        }
    }
    fn apply_settings(&mut self) {
        self.menu.settings.sanitize();
        if self.menu.settings == self.applied_settings {
            return;
        }
        let needs_restart = self.menu.settings.renderer != self.applied_settings.renderer
            || self.menu.settings.texture_anisotropy != self.applied_settings.texture_anisotropy;
        if self.menu.settings.fullscreen != self.applied_settings.fullscreen {
            self.window
                .set_fullscreen(if self.menu.settings.fullscreen {
                    Some(winit::window::Fullscreen::Borderless(None))
                } else {
                    None
                });
        }
        if self.menu.settings.vsync != self.applied_settings.vsync {
            self.configure();
        }
        self.postprocess.resize(
            &self.device,
            self.draw_settings()
                .render_size(self.size.width, self.size.height),
            [self.size.width.max(1), self.size.height.max(1)],
        );
        if self.persist_settings {
            if let Err(error) = self.menu.settings.save() {
                self.menu.message = format!(
                    "Could not save settings: {error}. Check write access to the settings folder."
                );
            }
        }
        self.apply_audio_settings();
        if needs_restart {
            self.menu.message =
                "Renderer / texture filtering changes apply after restarting the game.".into();
        }
        self.applied_settings = self.menu.settings.clone();
    }
    fn render(&mut self) -> bool {
        if let Some(mut wardrobe) = self.pack.wardrobe.take() {
            wardrobe.tidy(&self.card());
            self.pack.wardrobe = Some(wardrobe);
        }
        if self.size.width == 0 || self.size.height == 0 {
            return false;
        }
        self.metrics.frame();
        let update_started = Instant::now();
        self.update();
        self.metrics.update_ms = update_started.elapsed().as_secs_f64() * 1000.;
        let render_started = Instant::now();
        let frame = match self.surface.get_current_texture() {
            wgpu::CurrentSurfaceTexture::Success(f) => f,
            wgpu::CurrentSurfaceTexture::Suboptimal(f) => {
                drop(f);
                self.configure();
                return false;
            }
            wgpu::CurrentSurfaceTexture::Lost => {
                self.surface = self
                    .instance
                    .create_surface(self.window.clone())
                    .expect("recreate surface");
                self.configure();
                return false;
            }
            wgpu::CurrentSurfaceTexture::Outdated => {
                self.configure();
                return false;
            }
            _ => return false,
        };
        let capture_path = self.capture_next.take();
        let capture_raw = std::mem::take(&mut self.capture_raw);
        if capture_path.is_some() {
            let visible = self
                .batches
                .iter()
                .filter(|b| !self.culling_enabled || self.frustum.visible(b.bounds))
                .count();
            eprintln!(
                "GPU static map visibility: {visible}/{} batches; culling {}",
                self.batches.len(),
                self.culling_enabled
            );
        }
        let capture_texture = (capture_path.is_some() || capture_raw).then(|| {
            self.device.create_texture(&wgpu::TextureDescriptor {
                label: Some("verification capture"),
                size: wgpu::Extent3d {
                    width: self.size.width,
                    height: self.size.height,
                    depth_or_array_layers: 1,
                },
                mip_level_count: 1,
                sample_count: 1,
                dimension: wgpu::TextureDimension::D2,
                format: self.format,
                usage: wgpu::TextureUsages::RENDER_ATTACHMENT | wgpu::TextureUsages::COPY_SRC,
                view_formats: &[self.format.remove_srgb_suffix()],
            })
        });
        let target = capture_texture.as_ref().unwrap_or(&frame.texture);
        let view = target.create_view(&Default::default());
        let mut encoder = self.device.create_command_encoder(&Default::default());
        let raw_input = self.gui_input.take_egui_input(&self.window);
        let coordinates = [
            ORIGIN[0] + self.position.x,
            ORIGIN[1] - self.position.z,
            self.position.y,
        ];
        let loading = self.loading();
        let context = self.gui_context.clone();
        let mut action = None;
        let menu_before = self.menu.sound_position();
        self.menu.graphics_resolution = format!(
            "{} x {} render / {} x {} display",
            self.postprocess.size[0], self.postprocess.size[1], self.size.width, self.size.height
        );
        let debug = self.metrics.visible.then(|| {
            self.metrics.text(
                self.batches.len(),
                loading,
                self.cache_lease.is_some(),
                self.offline_world.is_some(),
                self.gpu_times.as_ref().and_then(|times| times.last),
            )
        });
        let mut script_actions = Vec::new();
        let mut output = context.run_ui(raw_input, |ui| {
            if self.build_mode_ui(ui) {
                // Build Mode draws the whole interface itself.
                return;
            }
            let scale = (ui.ctx().content_rect().height() / 900.0).clamp(0.65, 1.5);
            self.play_logic_ui(ui.ctx(), scale);
            self.web_ui(ui.ctx(), scale);
            self.screens_ui(ui.ctx(), scale);
            if let Some(text) = &debug {
                egui::Area::new("performance".into())
                    .anchor(egui::Align2::RIGHT_TOP, [-12., 12.])
                    .interactable(false)
                    .show(ui.ctx(), |ui| {
                        egui::Frame::popup(ui.style()).show(ui, |ui| {
                            ui.monospace(text);
                        });
                    });
            }
            self.update_map_overlay(coordinates);
            self.menu.zone = if self.standalone {
                Some(self.world_name.clone())
            } else {
                self.zones.name_at(coordinates).map(str::to_owned)
            };
            self.menu.clock = match self.menu.settings.fixed_hour {
                Some(hour) => (u32::from(hour), 0),
                None => self.daycycle.clock(),
            };
            self.menu.pack_travel = self.standalone.then_some(self.network_session.is_none());
            self.menu.script_hides = (
                self.script_view.wishes.hide_hud || self.script_view.wishes.darkness > 0.9,
                self.script_view.wishes.hide_radar,
            );
            self.menu.script_hides_speedometer = self.script_view.wishes.hide_speedometer;
            self.menu.script_hides_status = self.script_view.wishes.hide_status;
            self.menu.script_minimap = self.script_view.wishes.minimap;
            if self.menu.page.is_none() {
                self.draw_script_screen(ui.ctx());
            }
            action = self.menu.draw(
                ui.ctx(),
                coordinates,
                loading,
                self.car
                    .as_ref()
                    .filter(|_| self.driving)
                    .map(|(car, _)| car.speed),
                self.metrics.fps(),
                // The maps take a compass heading (0 = north, clockwise);
                // the camera yaw is 0 facing south and grows towards east.
                std::f32::consts::PI - self.yaw,
                &self.radar_tiles,
            );
            if self.menu.page.is_none() {
                script_actions = script_ui::draw(ui.ctx(), &self.scripts, scale);
            }
            if self.menu.page.is_none() || self.chat.console_open {
                self.chat.draw(ui.ctx(), scale);
            }
        });
        script_ui::apply(&mut self.scripts, script_actions);
        if let Some(viewport) = output.viewport_output.get(&egui::ViewportId::ROOT) {
            self.build_mode_repaint_after(viewport.repaint_delay);
        }
        self.build_mode_end_frame();
        if self.captured && self.menu.page.is_none() {
            output.platform_output.cursor_icon = egui::CursorIcon::None;
        }
        self.gui_input
            .handle_platform_output(&self.window, output.platform_output);
        for (id, deltas) in output.textures_delta.set.drain() {
            for delta in deltas {
                self.gui_renderer
                    .update_texture(&self.device, &self.queue, id, &delta);
            }
        }
        let mut paint_jobs = context.tessellate(output.shapes, output.pixels_per_point);
        let screen = egui_wgpu::ScreenDescriptor {
            size_in_pixels: [self.size.width, self.size.height],
            pixels_per_point: output.pixels_per_point,
        };
        let mut commands = self.gui_renderer.update_buffers(
            &self.device,
            &self.queue,
            &mut encoder,
            &paint_jobs,
            &screen,
        );
        let mut times = self
            .gpu_times
            .take_if(|_| self.metrics.visible || self.measuring);
        if let Some(times) = &mut times {
            times.start(&mut encoder);
        }
        let counter = times.as_ref().and_then(|times| times.counter());
        let shadows = self.shadows_active();
        if shadows {
            // The far half of the map outlives the frame it was drawn in, so
            // the near half is wiped by drawing over it.
            let far = self.natural && self.far_shadow.due;
            let keep = self.natural && !far;
            let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("sun shadow"),
                color_attachments: &[],
                depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                    view: &self.shadows.view,
                    depth_ops: Some(wgpu::Operations {
                        load: if keep {
                            wgpu::LoadOp::Load
                        } else {
                            wgpu::LoadOp::Clear(1.0)
                        },
                        store: wgpu::StoreOp::Store,
                    }),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });
            if let Some(counter) = counter {
                pass.begin_pipeline_statistics_query(counter, 0);
            }
            pass.set_bind_group(0, &self.camera_group, &[]);
            pass.set_vertex_buffer(1, self.still.slice(..));
            let size = shadow::SIZE as f32;
            if far {
                pass.set_viewport(size, 0.0, size, size, 0.0, 1.0);
                let [_, solid] = &self.shadows.solid;
                let holes = &self.shadows.far_pipeline;
                self.draw_shadows(&mut pass, self.far_shadow_eyes(), holes, solid);
            }
            pass.set_viewport(0.0, 0.0, size, size, 0.0, 1.0);
            if keep {
                pass.set_pipeline(&self.shadows.wipe);
                pass.set_bind_group(1, &self.white, &[]);
                pass.draw(0..3, 0..1);
            }
            let [solid, _] = &self.shadows.solid;
            let holes = &self.shadows.pipeline;
            self.draw_shadows(&mut pass, self.near_shadow_eyes(), holes, solid);
            if counter.is_some() {
                pass.end_pipeline_statistics_query();
            }
        }
        if let Some(times) = &times {
            times.mark(&mut encoder, 1);
        }
        {
            let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("SA world"),
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: &self.postprocess.color,
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Clear(wgpu::Color {
                            r: self.lighting.sky.x as f64,
                            g: self.lighting.sky.y as f64,
                            b: self.lighting.sky.z as f64,
                            a: 1.0,
                        }),
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                    view: &self.postprocess.depth,
                    depth_ops: Some(wgpu::Operations {
                        load: wgpu::LoadOp::Clear(0.0),
                        store: wgpu::StoreOp::Store,
                    }),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });
            pass.set_bind_group(0, &self.camera_group, &[]);
            if let Some(counter) = counter {
                pass.begin_pipeline_statistics_query(counter, 1);
            }
            pass.set_bind_group(2, &self.shadows.group, &[]);
            pass.set_vertex_buffer(1, self.still.slice(..));
            // The sky goes behind the solid things and before the see-through.
            let mut sky = self.natural;
            let mut set: Option<&wgpu::RenderPipeline> = None;
            let eyes = Eyes::camera(&self.frustum);
            let eye = self.reflections.eye;
            let is_water = |b: &GpuBatch| {
                self.natural && b.texture_key.starts_with(sa_scene::gltf_model::WATER_KEY)
            };
            let drawn = self.nearest_first(eye, &eyes);
            let indoors = Undercoat::indoors(&drawn, eye);
            let (coated, rest): (Vec<_>, Vec<_>) = drawn.into_iter().partition(|b| {
                indoors
                    && Undercoat::covers(b, eye)
                    && !is_water(b)
                    && self.screens.picture(&b.texture_key).is_none()
            });
            if !coated.is_empty() {
                pass.set_pipeline(&self.undercoat.depth);
                pass.set_bind_group(1, &self.white, &[]);
                for b in &coated {
                    b.draw(&mut pass, &self.still);
                }
            }
            // Where two lie in the same place the first keeps it, as without.
            let coats = coated.len();
            for (at, b) in coated.into_iter().rev().chain(rest).enumerate() {
                if b.alpha && std::mem::take(&mut sky) {
                    self.draw_sky(&mut pass);
                    set = None;
                }
                let picture = self.screens.picture(&b.texture_key);
                let water = is_water(b);
                let pipeline = match b {
                    _ if picture.is_some() => &self.screen,
                    _ if water => &self.water_pipelines[usize::from(b.alpha)],
                    _ if b.alpha => &self.blended,
                    _ if at < coats => &self.undercoat.over,
                    _ if b.solid => &self.solid,
                    _ => &self.opaque,
                };
                if !set.is_some_and(|set| std::ptr::eq(set, pipeline)) {
                    pass.set_pipeline(pipeline);
                    set = Some(pipeline);
                }
                pass.set_bind_group(1, picture.unwrap_or(&b.texture), &[]);
                b.draw(&mut pass, &self.still);
            }
            if sky {
                self.draw_sky(&mut pass);
            }
            if self.interior == 0 {
                if std::mem::take(&mut self.skids.dirty) {
                    self.queue.write_buffer(
                        &self.skid_buffer,
                        0,
                        bytemuck::cast_slice(&self.skids.vertices),
                    );
                }
                pass.set_pipeline(&self.blended);
                pass.set_bind_group(1, &self.white, &[]);
                pass.set_vertex_buffer(0, self.skid_buffer.slice(..));
                pass.draw(0..skids::VERTICES as u32, 0..1);
                if self.rain.count > 0 {
                    let used = self.rain.count as usize;
                    self.queue.write_buffer(
                        &self.rain_buffer,
                        0,
                        bytemuck::cast_slice(&self.rain.vertices[..used]),
                    );
                    pass.set_vertex_buffer(0, self.rain_buffer.slice(..));
                    pass.draw(0..self.rain.count, 0..1);
                }
                if self.tyre_smoke.count > 0 {
                    let used = self.tyre_smoke.count as usize;
                    self.queue.write_buffer(
                        &self.smoke_buffer,
                        0,
                        bytemuck::cast_slice(&self.tyre_smoke.vertices[..used]),
                    );
                    pass.set_bind_group(1, &self.puff, &[]);
                    pass.set_vertex_buffer(0, self.smoke_buffer.slice(..));
                    pass.draw(0..self.tyre_smoke.count, 0..1);
                }
            }
            if !self.script_view.markers.is_empty() {
                let markers = &self.script_view.markers;
                self.queue
                    .write_buffer(&self.marker_buffer, 0, bytemuck::cast_slice(markers));
                pass.set_pipeline(&self.marker);
                pass.set_bind_group(1, &self.white, &[]);
                pass.set_vertex_buffer(0, self.marker_buffer.slice(..));
                pass.draw(0..markers.len() as u32, 0..1);
            }
            if counter.is_some() {
                pass.end_pipeline_statistics_query();
            }
        }
        if let Some(times) = &times {
            times.mark(&mut encoder, 2);
        }
        let night = self.lighting.daylight < 1.0 || self.interior != 0;
        // Lamps that follow the music shine by day too; the shader keeps the
        // others dark.
        let glows = night || self.music_lamps || self.screens.song_on();
        if glows || self.fire_glow_count > 0 {
            // Reuses the scene depth from the world pass.
            let mut pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("night glows"),
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: &self.postprocess.color,
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Load,
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: Some(wgpu::RenderPassDepthStencilAttachment {
                    view: &self.postprocess.depth,
                    depth_ops: Some(wgpu::Operations {
                        load: wgpu::LoadOp::Load,
                        store: wgpu::StoreOp::Store,
                    }),
                    stencil_ops: None,
                }),
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });
            pass.set_bind_group(0, &self.camera_group, &[]);
            pass.set_bind_group(2, &self.shadows.group, &[]);
            pass.set_vertex_buffer(1, self.still.slice(..));
            if !self.beams.is_empty() {
                let vertices: Vec<_> = self.beams.iter().flat_map(headlight_vertices).collect();
                self.queue
                    .write_buffer(&self.headlights, 0, bytemuck::cast_slice(&vertices));
                pass.set_bind_group(1, &self.white, &[]);
                pass.set_vertex_buffer(0, self.headlights.slice(..));
                for car in 0..self.beams.len() as u32 {
                    let first = car * HEADLIGHT_VERTICES as u32;
                    pass.set_pipeline(&self.light_pool);
                    pass.draw(first..first + 6, 0..1);
                    pass.set_pipeline(&self.corona);
                    pass.draw(first + 6..first + HEADLIGHT_VERTICES as u32, 0..1);
                }
            }
            let any_texture = self
                .car
                .as_ref()
                .and_then(|(_, batches)| batches.first())
                .or(self.batches.first())
                .map(|b| &b.texture);
            if let Some(texture) = any_texture.filter(|_| self.fire_glow_count > 0) {
                pass.set_bind_group(1, texture, &[]);
                pass.set_vertex_buffer(0, self.fire_glows.slice(..));
                pass.set_pipeline(&self.corona);
                pass.draw(0..self.fire_glow_count, 0..1);
            }
            let creator_glows = self.creator_glows().filter(|_| glows).map(|(_, b)| b);
            for b in self
                .batches
                .iter()
                .filter(|b| {
                    glows && is_glow(b) && (!self.culling_enabled || self.frustum.visible(b.bounds))
                })
                .chain(creator_glows)
            {
                pass.set_pipeline(if b.texture_key == sa_scene::lights::CORONA_KEY {
                    &self.corona
                } else {
                    &self.light_pool
                });
                pass.set_bind_group(1, &b.texture, &[]);
                b.draw(&mut pass, &self.still);
            }
        }
        if let Some(times) = &times {
            times.mark(&mut encoder, 3);
        }
        let settings = self.draw_settings().into_owned();
        self.postprocess.draw(
            &mut encoder,
            &self.queue,
            &view,
            &settings,
            [self.size.width, self.size.height],
            &self.reflections,
        );
        if let Some(times) = &times {
            times.mark(&mut encoder, 4);
        }
        let web = self.web_layer(&paint_jobs);
        // Under the pages, the pages, and over them. A renderer takes the
        // list from its start, so what it is not to draw gets no room.
        let whole: Vec<egui::Rect> = paint_jobs.iter().map(|job| job.clip_rect).collect();
        for part in 0..if web.is_some() { 3 } else { 1 } {
            if let Some(web) = web {
                for (i, job) in paint_jobs.iter_mut().enumerate() {
                    let drawn = match part {
                        0 => i < web,
                        1 => i == web,
                        _ => i > web,
                    };
                    job.clip_rect = if drawn { whole[i] } else { egui::Rect::ZERO };
                }
            }
            let pages = self.web_renderer.as_mut().filter(|_| part == 1);
            let plain = pages.is_some().then(|| {
                target.create_view(&wgpu::TextureViewDescriptor {
                    format: Some(self.format.remove_srgb_suffix()),
                    ..Default::default()
                })
            });
            let renderer = match pages {
                Some(renderer) => {
                    commands.extend(renderer.update_buffers(
                        &self.device,
                        &self.queue,
                        &mut encoder,
                        &paint_jobs,
                        &screen,
                    ));
                    renderer
                }
                None => &mut self.gui_renderer,
            };
            let pass = encoder.begin_render_pass(&wgpu::RenderPassDescriptor {
                label: Some("freeroam menus"),
                color_attachments: &[Some(wgpu::RenderPassColorAttachment {
                    view: plain.as_ref().unwrap_or(&view),
                    depth_slice: None,
                    resolve_target: None,
                    ops: wgpu::Operations {
                        load: wgpu::LoadOp::Load,
                        store: wgpu::StoreOp::Store,
                    },
                })],
                depth_stencil_attachment: None,
                timestamp_writes: None,
                occlusion_query_set: None,
                multiview_mask: None,
            });
            renderer.render(&mut pass.forget_lifetime(), &paint_jobs, &screen);
        }
        if let Some(times) = &mut times {
            times.mark(&mut encoder, 5);
            times.finish(&mut encoder, shadows);
        }
        commands.push(encoder.finish());
        self.queue.submit(commands);
        if let Some(times) = &mut times {
            times.submitted();
        }
        if times.is_some() {
            self.gpu_times = times;
        }
        for id in output.textures_delta.free.drain() {
            self.gui_renderer.free_texture(&id);
        }
        self.window.pre_present_notify();
        self.queue.present(frame);
        if action.is_none() {
            self.menu_feedback(menu_before, false);
        }
        self.metrics.render_ms = render_started.elapsed().as_secs_f64() * 1000.;
        self.apply_menu_action(action);
        self.apply_settings();
        if let Some(texture) = capture_texture.as_ref().filter(|_| capture_raw) {
            let size = [self.size.width, self.size.height];
            self.captured_frame = Some((
                size,
                capture::read(
                    &self.device,
                    &self.queue,
                    texture,
                    size[0],
                    size[1],
                    self.format,
                )
                .expect("GPU capture"),
            ));
        }
        if let (Some(texture), Some(path)) = (capture_texture, capture_path) {
            capture::save(
                &self.device,
                &self.queue,
                &texture,
                self.size.width,
                self.size.height,
                self.format,
                &path,
            )
            .expect("GPU capture");
        }
        true
    }
}
/// One capture of `--smoke-views`.
struct SmokeView {
    name: String,
    eye: Vec3,
    target: Vec3,
    hour: Option<u8>,
    /// A car of the world's, by its number, where the person would stand.
    car: Option<(usize, Vec3, f32)>,
    /// Somebody standing there: feet, which way (degrees) and their look.
    person: Option<(Vec3, f32, sa_net::appearance::Appearance)>,
    /// The clips they do, such as `walk+carry`, how far into them (seconds),
    /// and what they hold.
    clips: String,
    seconds: f32,
    held: String,
}
/// The views of `--smoke-views FILE`, last first; empty without the option.
fn smoke_views(args: &[String]) -> Vec<SmokeView> {
    let Some(pair) = args.windows(2).find(|pair| pair[0] == "--smoke-views") else {
        return Vec::new();
    };
    let text = std::fs::read_to_string(&pair[1]).expect("--smoke-views needs a readable file");
    let world = |v: &[f32]| Vec3::new(v[0] - ORIGIN[0], v[2], ORIGIN[1] - v[1]);
    text.lines()
        .map(|line| line.split_whitespace().collect::<Vec<_>>())
        .filter(|fields| fields.first().is_some_and(|name| !name.starts_with('#')))
        .map(|mut fields| {
            let words = fields[1..].iter().position(|f| f.parse::<f32>().is_err());
            let words = words.map_or(Vec::new(), |first| fields.split_off(first + 1));
            let v: Vec<f32> = fields[1..]
                .iter()
                .map(|n| {
                    n.parse()
                        .expect("--smoke-views: a view is a name and numbers")
                })
                .collect();
            assert!(
                [6, 7, 12, 14].contains(&v.len()),
                "--smoke-views: name, eye, target, maybe an hour, and maybe a person: \
                 feet, degrees, body, outfit, seconds, clips, a thing to hold (- for \
                 none) and a look as JSON without spaces, or a car: ground, degrees \
                 and its number in the world's list"
            );
            SmokeView {
                name: fields[0].to_owned(),
                eye: world(&v[..3]),
                target: world(&v[3..6]),
                hour: v.get(6).map(|hour| (*hour as u8).min(23)),
                car: (v.len() == 12)
                    .then(|| (v[11] as usize, world(&v[7..10]), v[10].to_radians())),
                person: v.get(7..13).map(|p| {
                    let json = words.get(2).map(|look| serde_json::from_str(look).unwrap());
                    let look = json.and_then(|j| sa_net::appearance::Appearance::from_json(&j));
                    let look = look.unwrap_or(sa_net::appearance::Appearance {
                        body: p[4] as u8,
                        outfit: p[5] as u8,
                        ..Default::default()
                    });
                    (world(&p[..3]), p[3].to_radians(), look)
                }),
                clips: words.first().unwrap_or(&"idle").to_string(),
                seconds: v.get(13).copied().unwrap_or(0.0),
                held: words.get(1).unwrap_or(&"").to_string(),
            }
        })
        .rev()
        .collect()
}

struct App {
    initial_progress: Option<progress::Save>,
    progress_path: Option<PathBuf>,
    smoke_save: bool,
    smoke_audio: bool,
    frontend_sounds: Option<sa_audio::FrontendSounds>,
    car_scene: Option<Scene>,
    initial_models: (String, String),
    offline_car_handling: Option<sa_scene::vehicle::Handling>,
    car_catalog: Vec<(String, Scene)>,
    /// Content-pack characters, seats and model names of pack vehicles.
    pack_characters: Option<sa_scene::character::CharacterModel>,
    pack_seats: std::collections::HashMap<String, Vec3>,
    pack_car_models: std::collections::HashMap<String, String>,
    ped_catalog: Vec<(String, sa_scene::ped::Ped)>,
    ped: Option<sa_scene::ped::Ped>,
    scene: Option<Scene>,
    state: Option<State>,
    first_model: bool,
    streamer: Option<Streamer>,
    /// `--content testbed` or a content pack: no San Andreas installation is used.
    standalone: bool,
    /// The open content pack's id, when the world is a content pack.
    pack_id: Option<String>,
    world_name: String,
    /// Where a content pack asks the player to start, in runtime space.
    spawn_eye: Option<Vec3>,
    /// Where the first world region was loaded (world x, y).
    first_region: [f32; 2],
    /// The pack's Build Mode layout, for its gameplay (not in Build Mode).
    pack_layout: Option<(PathBuf, sa_scene::world_layout::Layout)>,
    /// The pack's own map image (`radar.png`), cut into pieces.
    pack_radar: Vec<sa_scene::RadarTile>,
    /// `--build`: the world folder Build Mode edits.
    build_folder: Option<PathBuf>,
    /// The songs of the pack that is played or built.
    music_folder: Option<PathBuf>,
    smoke: bool,
    smoke_region: usize,
    smoke_frames: usize,
    smoke_started: Instant,
    capture_dir: Option<PathBuf>,
    failure: Option<String>,
    mod_names: Vec<String>,
    map_spawns: Vec<(String, [f32; 3])>,
    map_pickups: Vec<sa_scene::MapPickup>,
    game_dir: PathBuf,
    smoke_menus: bool,
    smoke_spawner: bool,
    smoke_graphics: bool,
    smoke_stream: bool,
    smoke_car: bool,
    smoke_idle_car: bool,
    idle_car_start: Option<(u64, u64)>,
    smoke_signs: bool,
    /// `--smoke-view eyeX,eyeY,eyeZ,targetX,targetY,targetZ` in SA world
    /// coordinates: capture `view.png` from a fixed camera in the start region.
    smoke_view: Option<(Vec3, Vec3)>,
    /// `--smoke-views FILE`: many captures from one world load. Each line is
    /// `name eyeX eyeY eyeZ targetX targetY targetZ [hour]` in the same
    /// coordinates, saved as `<name>.png`. Last view first.
    smoke_views: Vec<SmokeView>,
    measure: measure::Plan,
    tally: measure::Tally,
    smoke_neon: bool,
    smoke_network: bool,
    network_saw_ped: bool,
    network_saw_walk: bool,
    network_saw_car_motion: bool,
    network_saw_car: bool,
    network_captured: bool,
    network_restored: bool,
    network_exited: bool,
    network_saw_parked: bool,
    network_parked_captured: bool,
    network_far_sent: bool,
    network_saw_parked_alone: bool,
    smoke_appearance: bool,
    smoke_passenger: bool,
    passenger_stage: u8,
    passenger_moved: bool,
    passenger_start: Vec3,
    appearance_stage: u8,
    appearance_saw_ped: bool,
    appearance_saw_car: bool,
    appearance_saw_clothes: bool,
    appearance_captured: bool,
    network_players_seen: usize,
    smoke_ped: bool,
    smoke_wardrobe: bool,
    smoke_interiors: bool,
    /// `--smoke-build`: edit, playtest the gameplay and return (Build Mode).
    smoke_build: bool,
    trailer: Option<trailer::Director>,
    trailer_size: Option<[u32; 2]>,
    car_start: Vec3,
    smoke_returning: bool,
    smoke_center: [f32; 2],
    gilrs: Option<gilrs::Gilrs>,
    gamepad_id: Option<gilrs::GamepadId>,
    previous_gamepad: controller::Input,
    last_gamepad_poll: Instant,
    test_tone: Option<sa_audio::SoundEffect>,
}
impl App {
    fn poll_gamepad(&mut self, event_loop: &ActiveEventLoop) {
        if self.smoke {
            return;
        }
        let Some(gilrs) = self.gilrs.as_mut() else {
            return;
        };
        while let Some(event) = gilrs.next_event() {
            match event.event {
                gilrs::EventType::Connected => {
                    self.gamepad_id = Some(event.id);
                    eprintln!("Gamepad connected: {}", gilrs.gamepad(event.id).name());
                }
                gilrs::EventType::Disconnected if self.gamepad_id == Some(event.id) => {
                    self.gamepad_id = None;
                }
                _ => {}
            }
        }
        if self.gamepad_id.is_none() {
            self.gamepad_id = gilrs.gamepads().next().map(|(id, _)| id);
        }
        let input = self
            .gamepad_id
            .map(|id| controller::read(&gilrs.gamepad(id)))
            .unwrap_or_default();
        let previous = self.previous_gamepad;
        self.previous_gamepad = input;
        let look_dt = self.last_gamepad_poll.elapsed().as_secs_f32().min(0.05);
        self.last_gamepad_poll = Instant::now();
        let Some(state) = self.state.as_mut() else {
            return;
        };
        if !state.window.has_focus() || state.chat.active() {
            state.gamepad = controller::Input::default();
            state.fire_held = false;
            state.aim_held = false;
            return;
        }
        state.gamepad = input;
        if input.fire && !previous.fire {
            state.fire_held = true;
        } else if !input.fire && previous.fire {
            state.fire_held = false;
        }
        if input.aim && !previous.aim {
            state.aim_held = true;
        } else if !input.aim && previous.aim {
            state.aim_held = false;
        }
        if input.pause && !previous.pause && state.streamer.is_some() {
            if state.menu.page.is_some() {
                state.menu.back();
            } else {
                state.menu.open(menu::Page::Pause);
            }
            state.capture(state.menu.page.is_none());
            state.keys.clear();
        }
        if input.map && !previous.map && state.streamer.is_some() {
            state.menu.open(menu::Page::Map);
            state.capture(false);
            state.keys.clear();
        }
        if state.menu.page.is_some() {
            let back = input.menu_back && !previous.menu_back;
            let menu_before = state.menu.sound_position();
            if state.menu.page != Some(menu::Page::Main) {
                if input.menu_previous_tab && !previous.menu_previous_tab {
                    state.menu.switch_tab(-1);
                } else if input.menu_next_tab && !previous.menu_next_tab {
                    state.menu.switch_tab(1);
                }
            }
            let action = state.menu.controller_input(
                input.menu_up && !previous.menu_up,
                input.menu_down && !previous.menu_down,
                input.menu_left && !previous.menu_left,
                input.menu_right && !previous.menu_right,
                input.menu_accept && !previous.menu_accept,
                back,
            );
            if action.is_none() {
                state.menu_feedback(menu_before, back);
            }
            if action.is_some() {
                state.apply_menu_action(action);
            } else if back {
                state.capture(state.menu.page.is_none());
                state.keys.clear();
            }
        } else if input.enter_exit && !previous.enter_exit && !state.enter_exit_disabled() {
            state.toggle_car();
        }
        let look_speed = 2.2 * state.menu.settings.sensitivity;
        if state.captured && state.menu.page.is_none() && !state.look_disabled() {
            state.yaw -= input.look_x * look_speed * look_dt;
            state.pitch = (state.pitch
                + input.look_y
                    * look_speed
                    * look_dt
                    * if state.menu.settings.invert_y {
                        -1.0
                    } else {
                        1.0
                    })
            .clamp(-1.5, 1.5);
        }
        if state.quit_requested {
            event_loop.exit();
        }
    }
}
impl ApplicationHandler for App {
    fn exiting(&mut self, _event_loop: &ActiveEventLoop) {
        if let Some(state) = &mut self.state {
            state.checkpoint_progress();
            state.build_mode_exiting();
        }
    }

    fn resumed(&mut self, event_loop: &ActiveEventLoop) {
        if self.state.is_some() {
            return;
        }
        let title = if self.scene.as_ref().is_some_and(|s| {
            s.animation
                .as_ref()
                .is_some_and(|a| a.camera_keys.is_some())
        }) {
            "SA Native Runtime - Prolog1 preview"
        } else if self.scene.as_ref().is_some_and(|s| s.animation.is_some()) {
            "SA Native Runtime - Cuttest preview"
        } else if self.first_model {
            "SA Native Runtime - First model"
        } else {
            "SARE"
        };
        let window = Arc::new(
            event_loop
                .create_window(
                    Window::default_attributes()
                        .with_title(title)
                        .with_window_icon(
                            winit::window::Icon::from_rgba(
                                include_bytes!("../../../assets/icon-128.rgba").to_vec(),
                                128,
                                128,
                            )
                            .ok(),
                        )
                        .with_visible(!self.smoke)
                        .with_inner_size(match self.trailer_size {
                            Some([w, h]) => winit::dpi::PhysicalSize::new(w, h).into(),
                            None => winit::dpi::Size::from(winit::dpi::LogicalSize::new(1440, 900)),
                        }),
                )
                .expect("window"),
        );
        let scene = self.scene.take().expect("loaded scene");
        let first_view = self.smoke_views.last().map(|view| (view.eye, view.target));
        let sign_camera = if let Some((eye, target)) = self.smoke_view.or(first_view) {
            Some((eye, (target - eye).normalize()))
        } else {
            (self.smoke_signs || self.smoke_neon).then(|| {
                let text = scene
                    .batches
                    .iter()
                    .find(|b| {
                        if self.smoke_neon {
                            b.key.contains("|uv|7313:")
                        } else {
                            b.key == "runtime:roadsignfont"
                        }
                    })
                    .expect("original sign text missing");
                let quad = text
                    .vertices
                    .as_chunks::<6>()
                    .0
                    .iter()
                    .min_by(|a, b| {
                        let distance =
                            |v: &sa_scene::Vertex| v.position[0].powi(2) + v.position[2].powi(2);
                        distance(&a[0]).total_cmp(&distance(&b[0]))
                    })
                    .expect("sign glyph missing");
                let a = Vec3::from_array(quad[0].position);
                let right = (Vec3::from_array(quad[1].position) - a).normalize();
                let up = (Vec3::from_array(quad[2].position) - Vec3::from_array(quad[1].position))
                    .normalize();
                let normal = right.cross(up).normalize();
                let target = if self.smoke_neon {
                    text.vertices
                        .iter()
                        .map(|v| Vec3::from_array(v.position))
                        .sum::<Vec3>()
                        / text.vertices.len() as f32
                } else {
                    a + right * 1.0 + up * 0.5
                };
                (target + normal * 5.0, -normal)
            })
        };
        let radar_tiles = match sa_scene::load_radar_tiles(&self.game_dir) {
            _ if self.standalone => Some(std::mem::take(&mut self.pack_radar)),
            Ok(tiles) => Some(tiles),
            Err(error) => {
                eprintln!("Original radar unavailable: {error:#}");
                None
            }
        };
        let radar_tiles = radar_tiles.unwrap_or_default();
        let roads = match sa_scene::roads::RoadGraph::load(&self.game_dir) {
            _ if self.standalone => None,
            Ok(roads) => Some(roads),
            Err(error) => {
                eprintln!("Car paths unavailable, GPS draws straight lines: {error:#}");
                None
            }
        };
        match pollster::block_on(State::new(
            window.clone(),
            scene,
            self.first_model,
            radar_tiles,
            self.streamer.take(),
        )) {
            Ok(mut state) => {
                state.roads = roads;
                state.standalone = self.standalone;
                state.pack_id = self.pack_id.clone();
                state.world_name = self.world_name.clone();
                state.region = self.first_region;
                if let Some((folder, layout)) = &self.pack_layout {
                    state.world_roads = gps::WorldRoads::of(layout);
                    let play = play_logic::PlayLogic::pack(layout, folder);
                    if let Some(pose) = play.logic.spawn() {
                        // A Spawn point object wins over content.json's spawn.
                        self.spawn_eye = Some(play_logic::spawn_eye(&pose));
                        state.yaw = play_logic::yaw_for(pose.heading);
                    }
                    if play.logic.has_gameplay() {
                        runtime_log::line("World gameplay: on");
                    }
                    state.play_logic = Some(play);
                }
                state.world_spawn = self.spawn_eye.map(|eye| (eye, state.yaw));
                if let (Some(eye), Some(world)) = (self.spawn_eye, &state.collision) {
                    let player = Player::spawn(world, eye);
                    state.position = player.eye();
                    state.player = Some(player);
                    state.walking = true;
                }
                if let Some(folder) = &self.build_folder {
                    match build_mode::BuildMode::open(folder) {
                        Ok(build) => {
                            state.build = Some(build);
                            // Straight into the editor, not the front menu.
                            state.menu.page = None;
                            state.capture(false);
                            runtime_log::line(format!("Build Mode: editing {}", folder.display()));
                        }
                        Err(error) => {
                            runtime_log::line(format!("Build Mode FAILED to open: {error:#}"));
                            state.menu.world_error =
                                Some(format!("SARE Studio could not open the world: {error:#}"));
                        }
                    }
                }
                // The game folder does not exist in testbed mode, so these
                // fall back to built-in day colours and no area names.
                state.daycycle = daycycle::DayCycle::load(&self.game_dir);
                state.zones = zones::Zones::load(&self.game_dir);
                state.persist_settings = !self.smoke && self.trailer.is_none();
                if let Some(director) = &self.trailer {
                    state.upload_at_once = director.record.is_some();
                    // Best looks for the camera; recordings are not real time,
                    // so they can afford supersampling.
                    let settings = &mut state.menu.settings;
                    settings.apply_preset(if director.record.is_some() { 3 } else { 2 });
                    settings.temporal_aa = true;
                    settings.enhanced_lighting = true;
                }
                if self.smoke_graphics {
                    state.menu.open_graphics();
                    state.menu.settings.apply_preset(2);
                }
                state.frontend_sounds = self.frontend_sounds.take();
                state.menu.mods = self.mod_names.clone();
                state.map_spawns = self.map_spawns.clone();
                state.pickups = pickups::Pickups::new(&self.map_pickups);
                if let Some(ped) = self.ped.take() {
                    match ped.scene().and_then(|scene| {
                        State::upload_scene(
                            &state.device,
                            &state.queue,
                            &state.image_layout,
                            &state.sampler,
                            &state.mipmaps,
                            scene,
                        )
                    }) {
                        Ok(batches) => {
                            state.menu.clothes = ped.clothing_options();
                            state.ped = Some((ped, batches));
                        }
                        Err(error) => eprintln!("Ped upload failed: {error:#}"),
                    }
                }
                if state.ped.is_none() && self.standalone {
                    match State::upload_scene(
                        &state.device,
                        &state.queue,
                        &state.image_layout,
                        &state.sampler,
                        &state.mipmaps,
                        sa_scene::testbed::placeholder_player(),
                    ) {
                        Ok(mut batches) => {
                            car_damage::movable(&state.device, &mut batches);
                            state.placeholder_player = batches;
                        }
                        Err(error) => eprintln!("Placeholder player upload failed: {error:#}"),
                    }
                }
                if let Some(scene) = self.car_scene.take() {
                    if let Err(error) = state.install_car(scene) {
                        state.menu.message = format!("The car could not be loaded: {error}");
                    }
                }
                state.menu.cars = vec![self.initial_models.0.clone()];
                state.menu.peds = vec![self.initial_models.1.clone()];
                for (name, scene) in std::mem::take(&mut self.car_catalog) {
                    match state.build_car(scene) {
                        Ok(entry) => {
                            state.car_catalog.push(Some(entry));
                            state.menu.cars.push(name);
                        }
                        Err(e) => eprintln!("Catalog upload failed: {e:#}"),
                    }
                }
                state.original_car_models = original_car_names(&self.game_dir);
                state.car_ids = sa_scene::vehicle_list::original_cars(&self.game_dir)
                    .into_iter()
                    .map(|car| (car.id, car.model))
                    .collect();
                append_originals(
                    &mut state.car_catalog,
                    &mut state.menu.cars,
                    &state.original_car_models,
                );
                // Pack vehicles resolve by model name for server scripts.
                state
                    .original_car_models
                    .extend(std::mem::take(&mut self.pack_car_models));
                state.pack.seats = std::mem::take(&mut self.pack_seats);
                if let Some(model) = self.pack_characters.take() {
                    let model = Arc::new(model);
                    state.pack.wardrobe = Some(wardrobe::Wardrobe::new(model.clone()));
                    state.scripts.set_closet(model.closet());
                    state.pack.characters = Some(model);
                }
                for (name, ped) in std::mem::take(&mut self.ped_catalog) {
                    match ped.scene().and_then(|scene| {
                        State::upload_scene(
                            &state.device,
                            &state.queue,
                            &state.image_layout,
                            &state.sampler,
                            &state.mipmaps,
                            scene,
                        )
                    }) {
                        Ok(batches) => {
                            state.ped_catalog.push(Some((ped, batches)));
                            state.menu.peds.push(name);
                        }
                        Err(e) => eprintln!("Catalog ped upload failed: {e:#}"),
                    }
                }
                state.original_ped_models = original_ped_names(&self.game_dir);
                append_originals(
                    &mut state.ped_catalog,
                    &mut state.menu.peds,
                    &state.original_ped_models,
                );
                state.driving = false;
                state.progress_path = self.progress_path.take();
                if let Some(save) = self.initial_progress.take() {
                    let restored = state.restore_progress(&save);
                    if self.smoke_save {
                        assert!(restored, "prevalidated checkpoint lost its support");
                        assert!(
                            state.player.as_ref().unwrap().feet.distance(
                                save.player(state.collision.as_ref().unwrap()).unwrap().feet
                            ) < 0.01
                        );
                        if progress::unique_index(&state.menu.cars, &save.car).is_some() {
                            assert_eq!(state.menu.cars[state.active_car], save.car);
                        }
                        if progress::unique_index(&state.menu.peds, &save.ped).is_some() {
                            assert_eq!(state.menu.peds[state.active_ped], save.ped);
                            for (name, enabled) in &save.clothes {
                                let names: Vec<_> = state
                                    .menu
                                    .clothes
                                    .iter()
                                    .map(|(name, _)| name.clone())
                                    .collect();
                                if let Some(index) = progress::unique_index(&names, name) {
                                    assert_eq!(state.menu.clothes[index].1, *enabled);
                                }
                            }
                        }
                    } else if !restored {
                        state.region = save.center();
                        state.respawn();
                        eprintln!(
                            "Checkpoint support changed during startup; recovered on loaded ground"
                        );
                    }
                }
                self.offline_car_handling = state.car.as_ref().map(|(car, _)| car.handling);
                let launch_args: Vec<_> = std::env::args().collect();
                state.auto_enter = launch_args.iter().any(|a| a == "--play");
                state.culling_enabled = !launch_args.iter().any(|arg| arg == "--no-culling");
                if launch_args
                    .iter()
                    .any(|arg| arg == "--smoke-culling" || arg == "--smoke-view")
                {
                    // Omit egui area fade-in from exact world-image comparisons
                    // and keep view captures (such as world covers) clean.
                    state.menu.settings.show_hud = false;
                }
                state.resource_game_dir = self.game_dir.clone();
                state.resource_local_mods = if launch_args.iter().any(|a| a == "--no-mods") {
                    None
                } else {
                    Some(
                        launch_args
                            .windows(2)
                            .find(|a| a[0] == "--mods-dir")
                            .map(|a| PathBuf::from(&a[1]))
                            .unwrap_or_else(|| PathBuf::from("mods")),
                    )
                };
                if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--cache-dir") {
                    state.resource_cache_dir = PathBuf::from(&pair[1]);
                }
                if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--name") {
                    state.menu.player_name = pair[1].clone();
                }
                if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--relay-address") {
                    state.menu.relay_address = pair[1].clone();
                    state.menu.relay_mode = true;
                }
                state.menu.public_session = launch_args.iter().any(|a| a == "--public-session");
                if launch_args.iter().any(|a| a == "--relay-host") {
                    state.menu.relay_mode = true;
                    state.menu.open(menu::Page::Network);
                    state.network_action(true);
                } else if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--join-code") {
                    state.menu.relay_mode = true;
                    state.menu.join_code = pair[1].clone();
                    state.menu.open(menu::Page::Network);
                    state.network_action(false);
                } else if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--host") {
                    state.menu.relay_mode = false;
                    state.menu.host_address = pair[1].clone();
                    state.menu.open(menu::Page::Network);
                    state.network_action(true);
                } else if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--join") {
                    state.menu.relay_mode = false;
                    state.menu.join_address = pair[1].clone();
                    state.menu.open(menu::Page::Network);
                    state.network_action(false);
                }
                // The launcher always asks to enter play (--play); Build Mode
                // opens in the editor instead, with the mouse free.
                if state.auto_enter
                    && state.build.is_none()
                    && !launch_args.iter().any(|a| {
                        matches!(
                            a.as_str(),
                            "--join" | "--join-code" | "--host" | "--relay-host"
                        )
                    })
                {
                    state.apply_menu_action(Some(menu::Action::Play));
                    state.auto_enter = false;
                }
                state.screens.songs_from(self.music_folder.clone());
                // `--video LINK`: play it on the first screen that loads.
                if let Some(pair) = launch_args.windows(2).find(|a| a[0] == "--video") {
                    state.screens.play_first(&pair[1]);
                }
                if self.smoke && !self.smoke_menus && !self.smoke_graphics {
                    state.menu.page = None;
                    state.menu.has_played = true;
                }
                if self.smoke_network
                    && launch_args
                        .iter()
                        .any(|a| a == "--join" || a == "--join-code")
                {
                    state.position.x += 6.0;
                    if let Some(player) = &mut state.player {
                        player.feet.x += 6.0;
                    }
                }
                if self.smoke_interiors {
                    state.apply_menu_action(Some(menu::Action::Interior(0)));
                }
                if self.smoke_stream {
                    state.walking = false;
                    // Use a fixed travel speed so saved user preferences do not
                    // change how many region transitions the route exercises.
                    state.menu.settings.fly_speed = 6.0;
                    state.position.y = 70.0;
                    state.pitch = 0.0;
                    state.yaw = -std::f32::consts::FRAC_PI_2;
                }
                if let Some((eye, forward)) = sign_camera {
                    // Keep the capture camera on the scene under test. Streaming
                    // transitions are exercised separately by the region tour.
                    if let Err(error) = state.finish_upload_now() {
                        eprintln!("GPU upload failed: {error:#}");
                        event_loop.exit();
                        return;
                    }
                    if self.smoke_views.is_empty() {
                        state.streamer = None;
                    }
                    state.walking = false;
                    state.third_person = false;
                    state.position = eye;
                    state.yaw = forward.x.atan2(forward.z);
                    if launch_args.iter().any(|arg| arg == "--smoke-culling") {
                        if let Some(pair) = launch_args
                            .windows(2)
                            .find(|pair| pair[0] == "--smoke-culling-angle")
                        {
                            state.yaw += pair[1].parse::<u32>().unwrap() as f32
                                * std::f32::consts::FRAC_PI_2;
                        }
                    }
                    state.pitch = forward.y.asin();
                    self.smoke_started = Instant::now();
                }
                match sa_audio::AudioEngine::new() {
                    Ok(audio) => {
                        state.audio = Some(audio);
                        state.apply_audio_settings();
                        eprintln!("Audio output initialized (F10 plays a test tone)");
                        match sa_audio::gameplay::GameplaySounds::load(&state.resource_game_dir) {
                            _ if state.standalone => {}
                            Ok(sounds) => {
                                state.gameplay_audio.sounds = Some(sounds);
                                eprintln!("Original engine loops and footsteps loaded");
                            }
                            Err(error) => eprintln!("Gameplay audio unavailable: {error:#}"),
                        }
                    }
                    Err(error) => {
                        eprintln!("Audio output unavailable; continuing silently: {error:#}")
                    }
                }
                if self.smoke_car {
                    state.place_car();
                    self.car_start = state.car.as_ref().expect("car mesh missing").0.position;
                }
                if !self.smoke && state.menu.settings.fullscreen {
                    state
                        .window
                        .set_fullscreen(Some(winit::window::Fullscreen::Borderless(None)));
                }
                if self.smoke_build {
                    // Test edits must never replace a real autosave.
                    if let Some(build) = &mut state.build {
                        build.autosave_off = true;
                    }
                }
                self.state = Some(state);
                match gilrs::Gilrs::new() {
                    Ok(gilrs) => {
                        self.gamepad_id = gilrs.gamepads().next().map(|(id, gamepad)| {
                            eprintln!("Gamepad connected: {}", gamepad.name());
                            id
                        });
                        self.gilrs = Some(gilrs);
                    }
                    Err(error) => eprintln!("Xbox/gamepad input unavailable: {error}"),
                }
            }
            Err(error) => {
                eprintln!("GPU startup failed: {error:#}");
                self.failure = Some(format!("GPU startup failed: {error:#}"));
                event_loop.exit();
                return;
            }
        }
        window.request_redraw();
    }
    fn window_event(&mut self, event_loop: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {
        let Some(state) = self.state.as_mut() else {
            return;
        };
        // Playing a playtest with the mouse held: keys move the player, and
        // never type into a text box left open over the game.
        let playing = state.captured
            && state.build.as_ref().is_some_and(|b| b.playtesting)
            && matches!(event, WindowEvent::KeyboardInput { .. });
        if !playing {
            let _ = state.gui_input.on_window_event(&state.window, &event);
        }
        // Build Mode draws only when something changes: input wakes it.
        if !self.smoke {
            if let Some(wake) = state.build_mode_event(&event) {
                state.next_frame = state.next_frame.min(wake);
            }
        }
        if let Some(build) = &state.build {
            // F6 switches between Build Mode and playtesting the world.
            if let WindowEvent::KeyboardInput { event, .. } = &event {
                if event.state == ElementState::Pressed
                    && !event.repeat
                    && event.physical_key == PhysicalKey::Code(KeyCode::F6)
                    && state.menu.page.is_none()
                {
                    state.toggle_playtest();
                    return;
                }
            }
            // While playtesting with the mouse free (Esc), the banner
            // and the banner own the clicks and keys they are under or
            // typing in; the game gets the rest.
            if build.playtesting
                && !state.captured
                && match event {
                    WindowEvent::KeyboardInput { .. } => {
                        state.gui_context.egui_wants_keyboard_input()
                    }
                    WindowEvent::MouseInput { .. } | WindowEvent::MouseWheel { .. } => {
                        state.gui_context.is_pointer_over_egui()
                    }
                    _ => false,
                }
            {
                return;
            }
            // While editing, the editor (egui) owns keyboard and mouse.
            if !build.playtesting
                && matches!(
                    event,
                    WindowEvent::KeyboardInput { .. }
                        | WindowEvent::MouseInput { .. }
                        | WindowEvent::MouseWheel { .. }
                        | WindowEvent::Focused(false)
                )
            {
                return;
            }
        }
        let script_key = match &event {
            WindowEvent::KeyboardInput { event, .. } => match event.physical_key {
                PhysicalKey::Code(code) => client_scripts::control_name(code),
                _ => None,
            },
            _ => None,
        };
        if let (WindowEvent::KeyboardInput { event, .. }, Some(name)) = (&event, script_key) {
            // Whatever is open or has the keyboard by now, a script's `+`
            // command ends.
            if event.state == ElementState::Released {
                state.scripts.key_released(name);
            }
        }
        // A server's web page that has the mouse and keyboard.
        let to_page = state.web_input(&event);
        if to_page == web_ui::Heard::ByPage {
            return;
        }
        if state.menu.page == Some(menu::Page::Controls) && state.menu.choosing_key.is_some() {
            if let WindowEvent::KeyboardInput { event, .. } = &event {
                if event.state == ElementState::Pressed && !event.repeat {
                    let cancel = event.physical_key == PhysicalKey::Code(KeyCode::Escape);
                    if cancel || script_key.is_some() {
                        state.menu.choose_key(script_key);
                    }
                }
                return;
            }
        }
        // A key that a script uses is not also a shortcut to SARE's menus.
        let scripted = script_key.is_some_and(|name| state.scripts.key_mapped(name));
        if let WindowEvent::KeyboardInput { event, .. } = &event {
            let shortcuts = to_page == web_ui::Heard::No;
            if event.state == ElementState::Pressed && !event.repeat && shortcuts {
                // F8 console and T chat, as in FiveM. While either is open,
                // keys belong to the text box, not to the game.
                if event.physical_key == PhysicalKey::Code(KeyCode::F8) && state.streamer.is_some()
                {
                    state.chat.toggle_console();
                    state.keys.clear();
                    state.capture(!state.chat.active() && state.menu.page.is_none());
                    return;
                }
                if state.chat.active() {
                    if event.physical_key == PhysicalKey::Code(KeyCode::Escape) {
                        state.chat.close();
                        state.capture(state.menu.page.is_none());
                    }
                    return;
                }
                // So has the dialog that chooses a screen's video.
                if state.screens.dialog_open() {
                    if event.physical_key == PhysicalKey::Code(KeyCode::Escape) {
                        state.screens.close_dialog();
                        state.capture(true);
                    }
                    return;
                }
                // An open script menu or dialog has the mouse and keyboard.
                // Esc opens the game's own menu over one that cannot be closed,
                // so a server never keeps anyone from leaving.
                let stuck = event.physical_key == PhysicalKey::Code(KeyCode::Escape)
                    && (state.scripts.ui().context.as_ref()).is_some_and(|c| !c.can_close);
                if state.scripts.ui().wants_cursor() && state.menu.page.is_none() && !stuck {
                    if event.physical_key == PhysicalKey::Code(KeyCode::Escape) {
                        state.scripts.close_context();
                        state.scripts.submit_dialog(None);
                    }
                    return;
                }
                if event.physical_key == PhysicalKey::Code(KeyCode::KeyT)
                    && state.menu.page.is_none()
                    && state.streamer.is_some()
                {
                    state.chat.open_chat();
                    state.keys.clear();
                    return;
                }
                if state.menu.page.is_none()
                    && matches!(&event.logical_key,winit::keyboard::Key::Character(text) if text.as_str()=="/")
                {
                    state.menu.command = "/".into();
                    state.menu.open(menu::Page::Commands);
                    state.keys.clear();
                    state.capture(false);
                    return;
                }
                if event.physical_key == PhysicalKey::Code(KeyCode::Escape)
                    && state.streamer.is_some()
                {
                    state.play_menu_sound(sa_audio::MenuSound::Back);
                    if state.menu.page.is_some() {
                        state.menu.back();
                    } else {
                        state.menu.open(menu::Page::Pause);
                    }
                    state.capture(state.menu.page.is_none());
                    state.keys.clear();
                    return;
                }
                if event.physical_key == PhysicalKey::Code(KeyCode::KeyI)
                    && !scripted
                    // They are San Andreas' own.
                    && !state.standalone
                    && state.menu.page.is_none()
                    && state.streamer.is_some()
                {
                    state.menu.open(menu::Page::Interiors);
                    state.capture(false);
                    state.keys.clear();
                    return;
                }
                if event.physical_key == PhysicalKey::Code(KeyCode::KeyM)
                    && !scripted
                    && state.menu.page.is_none()
                    && state.streamer.is_some()
                {
                    state.menu.open(menu::Page::Map);
                    state.capture(false);
                    state.keys.clear();
                    return;
                }
            }
        }
        if (state.menu.page.is_some()
            || state.chat.active()
            || state.screens.dialog_open()
            || state.scripts.ui().wants_cursor())
            && matches!(
                event,
                WindowEvent::KeyboardInput { .. } | WindowEvent::MouseInput { .. }
            )
        {
            return;
        }
        match event {
            WindowEvent::CloseRequested => event_loop.exit(),
            WindowEvent::Resized(size) => state.resize(size),
            WindowEvent::RedrawRequested => {
                if !self.smoke && !self.smoke_build && state.build_mode_editing() {
                    // Build Mode paces itself after each frame (see below).
                    if Instant::now() < state.next_frame {
                        event_loop.set_control_flow(ControlFlow::WaitUntil(state.next_frame));
                        return;
                    }
                } else if !self.smoke && state.menu.settings.fps_limit > 0 {
                    let now = Instant::now();
                    if now < state.next_frame {
                        event_loop.set_control_flow(ControlFlow::WaitUntil(state.next_frame));
                        return;
                    }
                    let interval = std::time::Duration::from_secs_f64(
                        1.0 / state.menu.settings.fps_limit as f64,
                    );
                    // Schedule from the previous deadline: wake-up latency must not
                    // accumulate into fewer frames than the selected limit.
                    state.next_frame = if now.duration_since(state.next_frame) > interval {
                        now + interval
                    } else {
                        state.next_frame + interval
                    };
                    event_loop.set_control_flow(ControlFlow::WaitUntil(state.next_frame));
                } else {
                    event_loop.set_control_flow(ControlFlow::Poll);
                }

                if self.smoke_interiors {
                    state.last = Instant::now() - std::time::Duration::from_secs_f32(1.0 / 60.0);
                    state.keys.clear();
                    if state.destination.is_none() {
                        if self.smoke_frames < 60 {
                            state.keys.insert(KeyCode::KeyW);
                        } else if self.smoke_frames < 100 {
                            state.keys.insert(KeyCode::KeyS);
                        }
                        if self.smoke_frames == 25 {
                            state.keys.insert(KeyCode::Space);
                        }
                        if self.smoke_frames == 115 {
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next = Some(
                                    directory.join(format!("interior-{}.png", self.smoke_region)),
                                );
                            }
                        }
                    }
                }
                if self.smoke_ped {
                    if self.smoke_wardrobe {
                        assert!(
                            !state.menu.clothes.is_empty(),
                            "wardrobe requires a clothing resource"
                        );
                        if self.smoke_frames == 185 {
                            state.apply_menu_action(Some(menu::Action::Clothing(0, false)));
                        }
                        if self.smoke_frames == 245 {
                            state.apply_menu_action(Some(menu::Action::Clothing(0, true)));
                        }
                        if [200, 270].contains(&self.smoke_frames) {
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next = Some(directory.join(format!(
                                    "wardrobe-{}.png",
                                    if self.smoke_frames == 200 {
                                        "off"
                                    } else {
                                        "on"
                                    }
                                )));
                            }
                        }
                    }
                    state.last = Instant::now() - std::time::Duration::from_secs_f32(1.0 / 60.0);
                    state.keys.clear();
                    if self.smoke_frames < 180 {
                        state.keys.insert(KeyCode::KeyW);
                    }
                    if (90..180).contains(&self.smoke_frames) {
                        state.keys.insert(KeyCode::ShiftLeft);
                    }
                    state.third_person = !(210..240).contains(&self.smoke_frames);
                }
                if self.smoke_car {
                    // Advance a repeatable amount of simulation time. Leave
                    // room for the current get-out/get-in door animation chains.
                    state.last = Instant::now() - std::time::Duration::from_secs_f32(1.0 / 60.0);
                    state.keys.clear();
                    if self.smoke_frames < 240 {
                        state.keys.insert(KeyCode::KeyW);
                    }
                    if (180..240).contains(&self.smoke_frames) {
                        state.keys.insert(KeyCode::Space);
                    }
                    if self.smoke_frames == 240 {
                        state.keys.clear();
                        state.toggle_car();
                    }
                    if self.smoke_frames == 480 {
                        assert!(
                            state.door_swing.is_none(),
                            "exit door animation did not finish"
                        );
                        self.idle_car_start = Some((state.car_uploads, state.car_uploaded_bytes));
                    }
                    if self.smoke_frames == 510 {
                        if let Some((uploads, bytes)) = self.idle_car_start {
                            let updates = state.car_uploads - uploads;
                            let written = state.car_uploaded_bytes - bytes;
                            println!("GPU parked local car: {updates} mesh updates / {:.2} MiB over 30 frames", written as f64 / 1048576.0);
                            if self.smoke_idle_car {
                                assert_eq!(
                                    (updates, written),
                                    (0, 0),
                                    "parked car meshes were uploaded repeatedly"
                                );
                            }
                        }
                        state.toggle_car();
                    }
                }
                if self.smoke_stream {
                    if self.smoke_returning && state.position.x >= -10.0 {
                        // Finish the last replacement before counting the route's
                        // transitions; the upload now spans multiple frames.
                        state.keys.clear();
                    } else {
                        state.keys.insert(KeyCode::KeyW);
                        state.keys.insert(KeyCode::ShiftLeft);
                    }
                }
                if self.smoke
                    && !self.smoke_stream
                    && !self.smoke_car
                    && !self.smoke_ped
                    && !self.smoke_network
                    && !self.smoke_save
                    && self.smoke_frames == 3
                    && state.destination.is_none()
                    && !state.loading()
                {
                    if let Some(directory) = &self.capture_dir {
                        state.capture_next = Some(directory.join(format!(
                            "{}-{}.png",
                            if self.smoke_menus { "menu" } else { "region" },
                            self.smoke_region + 1
                        )));
                    }
                }
                if self.smoke_network {
                    state.keys.clear();
                    let seconds = self.smoke_started.elapsed().as_secs_f32();
                    if self.smoke_passenger && self.network_players_seen >= 2 {
                        let host = state.menu.player_name == "HostTest";
                        if host {
                            if seconds > 10.0 && seconds < 13.0 || seconds > 15.5 {
                                if let Some((car, _)) = &mut state.car {
                                    car.stop();
                                }
                            }
                            if (13.0..15.0).contains(&seconds) {
                                state.keys.insert(KeyCode::KeyW);
                            }
                            if state.remote_actors.iter().any(|a| a.target.ride.is_some()) {
                                self.passenger_stage = 1;
                                self.passenger_moved |=
                                    state.car.as_ref().is_some_and(|(car, _)| car.speed > 1.0);
                            }
                        } else if seconds > 10.5 && self.passenger_stage == 0 {
                            if state.driving {
                                state.toggle_car();
                            }
                            if let Some(car) =
                                state.remote_actors.iter().find_map(|a| a.target.vehicle)
                            {
                                if let Some(world) = &state.collision {
                                    let mut remote = sa_scene::vehicle::Car::new(
                                        Vec3::from_array(car.position),
                                        0.0,
                                    );
                                    remote.yaw = car.yaw;
                                    if let Some(player) = remote.exit_player(world) {
                                        state.position = player.eye();
                                        state.player = Some(player);
                                        state.walking = true;
                                        assert!(
                                            state.try_passenger(true),
                                            "could not request nearby passenger seat"
                                        );
                                        self.passenger_stage = 1;
                                    }
                                }
                            }
                        }
                        if !host && state.passenger.is_some() {
                            if self.passenger_stage == 1 {
                                self.passenger_start =
                                    Vec3::from_array(state.passenger_car.unwrap().position);
                                self.passenger_stage = 2;
                            }
                            self.passenger_moved |= state.passenger_car.is_some_and(|car| {
                                Vec3::from_array(car.position).distance(self.passenger_start) > 3.0
                            });
                            if seconds > 16.0 {
                                assert!(
                                    self.passenger_moved,
                                    "passenger did not follow the moving car"
                                );
                                state.toggle_car();
                                self.passenger_stage = 3;
                            }
                        }
                    }
                    if self.smoke_appearance && self.network_players_seen >= 2 {
                        let host = state.menu.player_name == "HostTest";
                        if self.appearance_stage == 0 && seconds > 1.5 {
                            assert!(
                                state.menu.clothes.len() >= 2,
                                "appearance smoke needs the native clothing demo"
                            );
                            state.apply_menu_action(Some(menu::Action::Clothing(
                                if host { 0 } else { 1 },
                                false,
                            )));
                            self.appearance_stage = 1;
                        } else if self.appearance_stage == 1 && seconds > 4.5 {
                            let index = state
                                .menu
                                .peds
                                .iter()
                                .rposition(|n| n == if host { "Ballas" } else { "Grove Street 2" })
                                .unwrap();
                            state.apply_menu_action(Some(menu::Action::Ped(index)));
                            self.appearance_stage = 2;
                        } else if self.appearance_stage == 2 && seconds > 6.0 {
                            state.apply_menu_action(Some(menu::Action::Ped(0)));
                            self.appearance_stage = 3;
                        } else if self.appearance_stage == 3 && seconds > 9.0 {
                            let index = state
                                .menu
                                .cars
                                .iter()
                                .rposition(|n| n == if host { "Infernus" } else { "Admiral" })
                                .unwrap();
                            let selected = if index == state.active_car {
                                state.car.as_ref()
                            } else {
                                state.car_catalog[index].as_ref()
                            };
                            let tuning =
                                selected.expect("selected original car missing").0.handling;
                            state.apply_menu_action(Some(menu::Action::Car(index)));
                            assert!(
                                state.driving,
                                "appearance smoke could not place the selected car"
                            );
                            assert_eq!(
                                state.car.as_ref().unwrap().0.handling,
                                tuning,
                                "selecting a car discarded its catalog tuning"
                            );
                            eprintln!(
                                "GPU selected vehicle tuning smoke passed: acceleration={}",
                                tuning.acceleration
                            );
                            self.appearance_stage = 4;
                        }
                    }
                    if self.network_players_seen >= 2
                        && ((3.0..4.0).contains(&seconds) || (8.0..9.0).contains(&seconds))
                    {
                        state.keys.insert(KeyCode::KeyW);
                    }
                }
                if let Some(director) = &mut self.trailer {
                    if let Err(error) = state.direct_trailer(director) {
                        self.failure = Some(format!("Trailer failed: {error:#}"));
                        event_loop.exit();
                        return;
                    }
                }
                let previous_position = state.position;
                let frame_started = Instant::now();
                let rendered = state.render();
                if self.smoke_build && rendered {
                    assert!(
                        self.smoke_started.elapsed().as_secs() < 120,
                        "Build Mode smoke timed out"
                    );
                    if !state.loading() {
                        self.smoke_frames += 1;
                        let captures = self.capture_dir.as_deref();
                        if state.build.is_some() {
                            if state.build_mode_smoke(self.smoke_frames, captures) {
                                println!(
                                    "Build Mode smoke passed: edit, playtest gameplay, return"
                                );
                                event_loop.exit();
                            }
                        } else if state.play_logic_smoke(self.smoke_frames, captures) {
                            println!("Pack gameplay smoke passed");
                            event_loop.exit();
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if !self.smoke && !self.smoke_build {
                    if let Some(next) = state.build_mode_frame_drawn() {
                        state.next_frame = next;
                        event_loop.set_control_flow(ControlFlow::WaitUntil(next));
                    }
                }
                if let Some(director) = self.trailer.as_mut().filter(|_| rendered) {
                    match state.after_trailer_frame(director) {
                        Ok(true) => {}
                        Ok(false) => {
                            println!("Trailer finished");
                            event_loop.exit();
                            return;
                        }
                        Err(error) => {
                            self.failure = Some(format!("Trailer failed: {error:#}"));
                            event_loop.exit();
                            return;
                        }
                    }
                }
                if self.smoke_neon {
                    if rendered {
                        self.smoke_frames += 1;
                    }
                    if !self.smoke_returning && self.smoke_started.elapsed().as_secs_f32() > 1.2 {
                        assert!(state
                            .batches
                            .iter()
                            .any(|b| b.uv_animation.is_some() && !b.base.is_empty()));
                        if let Some(directory) = &self.capture_dir {
                            state.capture_next = Some(directory.join("neon-animated.png"));
                        }
                        self.smoke_returning = true;
                    } else if self.smoke_returning && state.capture_next.is_none() {
                        println!(
                            "GPU original UV animation rendered across two times at {:?}",
                            state.position
                        );
                        event_loop.exit();
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_signs && !self.smoke_views.is_empty() {
                    // Props use the level of detail for the place looked from.
                    let here = [ORIGIN[0] + state.position.x, ORIGIN[1] - state.position.z];
                    let loading = state.screens.starting()
                        || self.smoke_frames == 2
                            && (state.loading()
                                || streaming::distance(here, state.region) > 140.0
                                || (state.streamer.as_ref())
                                    .is_some_and(|s| s.rooms_missing(here, state.region)));
                    if rendered && !loading {
                        self.smoke_frames += 1;
                        let view = self.smoke_views.last().expect("a view is left");
                        // A few frames per view: exposure and shadows settle.
                        match self.smoke_frames {
                            1 => {
                                let forward = (view.target - view.eye).normalize();
                                state.menu.settings.show_hud = false;
                                state.upload_at_once = true;
                                state.position = view.eye;
                                state.yaw = forward.x.atan2(forward.z);
                                state.pitch = forward.y.asin();
                                if view.hour.is_some() {
                                    state.menu.settings.fixed_hour = view.hour;
                                }
                                if let Some((index, ground, yaw)) = view.car {
                                    state.park_for_picture(index, ground, yaw);
                                }
                                state.pack.posed = view.person.is_some();
                                if let Some((feet, yaw, look)) = &view.person {
                                    let worn = sa_scene::character::Worn {
                                        look: *look,
                                        held: &view.held,
                                        detail: sa_scene::character::Worn::detail_at(
                                            feet.distance(view.eye),
                                        ),
                                    };
                                    let doing = (view.clips.as_str(), view.seconds);
                                    state.pose_for_picture(*feet, *yaw, &worn, doing);
                                }
                                state.measuring = self.measure.frames > 0;
                                state.bring_company(self.measure, view.eye, view.target);
                            }
                            4 => {
                                if let Some(directory) = &self.capture_dir {
                                    state.capture_next =
                                        Some(directory.join(format!("{}.png", view.name)));
                                }
                            }
                            // The first ones after a picture are slow.
                            5.. if self.smoke_frames < self.measure.frames + 9 => {
                                if self.smoke_frames >= 9 {
                                    state.measure_frame(&mut self.tally, frame_started);
                                }
                            }
                            5.. if state.capture_next.is_none() => {
                                if state.measuring {
                                    let tally = std::mem::take(&mut self.tally);
                                    println!("{}", tally.line(&view.name, state.draw_counts()));
                                }
                                self.smoke_views.pop();
                                self.smoke_frames = 0;
                                if self.smoke_views.is_empty() {
                                    event_loop.exit();
                                }
                            }
                            _ => {}
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_signs {
                    if rendered {
                        self.smoke_frames += 1;
                        if self.smoke_view.is_some() && self.smoke_frames == 2 {
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next = Some(directory.join("view.png"));
                            }
                        }
                        if self.smoke_frames >= 4 {
                            println!("GPU original sign text rendered at {:?}", state.position);
                            event_loop.exit();
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_save && rendered {
                    self.smoke_frames += 1;
                    if self.smoke_frames == 1 {
                        if !state.menu.has_checkpoint {
                            let ped_index = usize::from(state.menu.clothes.is_empty());
                            state.apply_menu_action(Some(menu::Action::Ped(ped_index)));
                            state.apply_menu_action(Some(menu::Action::Car(1)));
                            assert_eq!(
                                state.active_car, 1,
                                "save test could not select a second car"
                            );
                            state.toggle_car();
                            if !state.menu.clothes.is_empty() {
                                state.apply_menu_action(Some(menu::Action::Clothing(0, false)));
                            }
                            state.yaw = 0.7;
                            state.pitch = 0.1;
                        }
                        state.menu.has_played = true;
                    }
                    if self.smoke_frames == 10 {
                        assert!(sa_client::progress::autosave_due(
                            &mut state.next_autosave,
                            Instant::now() + std::time::Duration::from_secs(61)
                        ));
                        state.checkpoint_progress();
                        let expected = state
                            .last_progress
                            .as_ref()
                            .expect("save test needs supported player");
                        assert_eq!(
                            progress::Save::load(state.progress_path.as_ref().unwrap())
                                .unwrap()
                                .as_ref(),
                            Some(expected)
                        );
                        if let Some(directory) = &self.capture_dir {
                            state.capture_next = Some(directory.join("checkpoint.png"));
                        }
                    }
                    if self.smoke_frames >= 12 {
                        println!(
                            "GPU offline checkpoint smoke passed: {:?}",
                            state.last_progress
                        );
                        event_loop.exit();
                    }
                    state.window.request_redraw();
                    return;
                }
                if state.quit_requested {
                    event_loop.exit();
                }
                if self.smoke_network {
                    if self.network_restored && rendered {
                        if self.smoke_audio {
                            assert!(
                                state.gameplay_audio.engine_starts > 0,
                                "no multiplayer engine emitter started"
                            );
                            assert!(
                                state.gameplay_audio.footsteps > 0,
                                "no multiplayer walking footsteps played"
                            );
                            println!(
                                "Gameplay audio smoke passed: {} engine emitters, {} footsteps",
                                state.gameplay_audio.engine_starts, state.gameplay_audio.footsteps
                            );
                        }
                        println!("GPU multiplayer smoke passed: remote walking ped and moving car rendered, {} players seen; offline resources restored and rendered", self.network_players_seen);
                        event_loop.exit();
                        return;
                    }
                    assert!(
                        self.smoke_started.elapsed().as_secs() < 90,
                        "multiplayer smoke timed out: {}",
                        state.menu.network_status
                    );
                    if rendered {
                        self.smoke_frames += 1;
                        // Start choreography after both clients actually joined;
                        // differing startup/relay delays must not skip walking.
                        if self.network_players_seen < 2 && state.menu.network_players.len() >= 2 {
                            self.smoke_started = Instant::now();
                            eprintln!(
                                "GPU server catalog smoke: cars={:?}, peds={:?}",
                                state.menu.cars, state.menu.peds
                            );
                        }
                        self.network_players_seen = self
                            .network_players_seen
                            .max(state.menu.network_players.len());
                        for actor in state.remote_actors.iter().filter(|a| a.visible) {
                            self.network_saw_parked |= actor.car_visible && !actor.current.driving;
                            self.network_saw_parked_alone |=
                                actor.car_visible && !actor.ped_visible && !actor.current.driving;
                            if self.smoke_appearance {
                                self.appearance_saw_ped |= actor.ped_model != 0;
                                self.appearance_saw_car |=
                                    actor.car_model != 0 && actor.current.driving;
                                self.appearance_saw_clothes |= actor.ped_model == 0
                                    && actor.current.clothes
                                        == if state.menu.player_name == "HostTest" {
                                            1
                                        } else {
                                            2
                                        };
                            }
                            if actor.current.driving {
                                self.network_saw_car = true;
                                self.network_saw_car_motion |= actor.current.speed.abs() > 0.1;
                            } else {
                                self.network_saw_ped = true;
                                self.network_saw_walk |= actor.current.moving;
                            }
                        }
                        let seconds = self.smoke_started.elapsed().as_secs_f32();
                        if self.network_players_seen >= 2
                            && (!self.smoke_appearance
                                || (self.appearance_stage == 1 && self.appearance_saw_clothes))
                            && seconds > 2.5
                            && !self.appearance_captured
                        {
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next =
                                    Some(directory.join(if self.smoke_appearance {
                                        "multiplayer-outfits.png"
                                    } else {
                                        "multiplayer-walking.png"
                                    }));
                            }
                            self.appearance_captured = true;
                        }
                        if (7.0..if self.smoke_passenger { 10.0 } else { 11.0 }).contains(&seconds)
                            && !state.driving
                            && self.network_saw_ped
                        {
                            let tuning =
                                state.car.as_ref().expect("network car missing").0.handling;
                            state.place_car();
                            if state.driving {
                                assert_eq!(
                                    state.car.as_ref().unwrap().0.handling,
                                    tuning,
                                    "respawning discarded server vehicle handling"
                                );
                                eprintln!("GPU vehicle tuning smoke passed: acceleration={} brakes={} grip={}",
                                    tuning.acceleration, tuning.brake_deceleration, tuning.tire_grip);
                            }
                        }
                        if seconds > if self.smoke_passenger { 18.0 } else { 11.0 }
                            && !self.network_exited
                            && state.driving
                        {
                            state.toggle_car();
                            self.network_exited = !state.driving;
                        }
                        if seconds > if self.smoke_passenger { 19.0 } else { 12.0 }
                            && self.network_exited
                            && self.network_saw_parked
                            && !self.network_parked_captured
                        {
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next = Some(directory.join("multiplayer-parked.png"));
                            }
                            self.network_parked_captured = true;
                        }
                        if seconds > if self.smoke_passenger { 20.0 } else { 13.5 }
                            && self.network_exited
                            && !self.network_far_sent
                            && state.menu.player_name == "HostTest"
                        {
                            // Leave the car nearby while its owner crosses the avatar culling range.
                            if let Some(player) = &mut state.player {
                                player.feet.x += 350.0;
                                state.position = player.eye();
                            }
                            self.network_far_sent = true;
                        }
                        if seconds > 10.0
                            && self.network_saw_car
                            && self.network_saw_ped
                            && !self.network_captured
                        {
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next = Some(directory.join("multiplayer-world.png"));
                                self.network_captured = true;
                            }
                        }
                        if self.smoke_passenger && seconds > 14.5 && seconds < 15.0 {
                            if let Some(directory) = &self.capture_dir {
                                if !directory.join("multiplayer-passenger.png").exists() {
                                    state.capture_next =
                                        Some(directory.join("multiplayer-passenger.png"));
                                }
                            }
                        }
                        if self.smoke_passenger
                            && state.menu.player_name == "ClientTest"
                            && self.passenger_stage == 3
                        {
                            self.network_exited = state.passenger.is_none() && state.walking;
                        }
                        if seconds > if self.smoke_passenger { 23.0 } else { 16.0 }
                            && self.network_saw_car
                            && self.network_saw_ped
                            && self.network_saw_walk
                            && self.network_saw_car_motion
                        {
                            assert!(
                                self.network_exited && self.network_saw_parked,
                                "remote car disappeared after exit"
                            );
                            if state.menu.player_name == "ClientTest" {
                                assert!(
                                    self.network_saw_parked_alone,
                                    "parked car visibility still follows its distant owner"
                                );
                            }
                            println!("GPU parked vehicle smoke passed: remote car remains after exit and owner culling is independent");
                            if self.smoke_passenger {
                                assert!(
                                    self.passenger_moved && self.passenger_stage >= 1,
                                    "passenger ride missing"
                                );
                                if state.menu.player_name == "ClientTest" {
                                    assert_eq!(self.passenger_stage, 3);
                                    assert!(
                                        state.passenger.is_none() && state.ride_request.is_none()
                                    );
                                    assert_eq!(
                                        state.ride_reply.unwrap().result,
                                        sa_net::RideResult::Left
                                    );
                                }
                                println!("GPU passenger smoke passed: host reserved seat, passenger followed moving car and exited safely");
                            }
                            if self.smoke_appearance {
                                assert!(
                                    self.appearance_saw_ped
                                        && self.appearance_saw_car
                                        && self.appearance_saw_clothes,
                                    "appearance replication missing: ped={} car={} clothes={}",
                                    self.appearance_saw_ped,
                                    self.appearance_saw_car,
                                    self.appearance_saw_clothes
                                );
                                println!("GPU appearance smoke passed: distinct remote wardrobes, selected ped changes and selected car changes rendered");
                            }
                            state.disconnect_network();
                            assert!(
                                state.offline_world.is_none()
                                    && state.resource_installing.is_none()
                            );
                            assert_eq!(
                                state.menu.mods, self.mod_names,
                                "offline resource list was not restored"
                            );
                            assert_eq!(
                                state.car.as_ref().map(|(car, _)| car.handling),
                                self.offline_car_handling,
                                "server handling leaked into the restored offline car"
                            );
                            self.network_restored = true;
                            if let Some(directory) = &self.capture_dir {
                                state.capture_next = Some(directory.join("offline-restored.png"));
                            }
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_ped && rendered {
                    assert!(state.ped.is_some(), "ped mesh missing");
                    assert!(
                        self.smoke_started.elapsed().as_secs() < 180,
                        "ped smoke timed out"
                    );
                    self.smoke_frames += 1;
                    let label = match self.smoke_frames {
                        70 => Some("walk_player"),
                        150 => Some("run_player"),
                        250 => Some("idle_stance"),
                        _ => None,
                    };
                    if let Some(label) = label {
                        assert_eq!(
                            state.ped_animator.clip(),
                            label,
                            "ped clip selection failed"
                        );
                        if let Some(directory) = &self.capture_dir {
                            state.capture_next = Some(directory.join(format!("ped-{label}.png")));
                        }
                    }
                    if self.smoke_frames >= 302 {
                        let player = state.player.as_ref().expect("player missing");
                        if self.smoke_audio {
                            assert!(
                                state.gameplay_audio.footsteps > 0,
                                "no footsteps played during walking"
                            );
                            println!(
                                "Footstep audio smoke passed: {} steps",
                                state.gameplay_audio.footsteps
                            );
                        }
                        assert!(
                            player.feet.is_finite() && player.grounded && state.third_person,
                            "invalid final ped state"
                        );
                        assert!(
                            player.feet.distance(Vec3::new(-10.0, 12.34, -5.0)) > 10.0,
                            "ped failed to move"
                        );
                        println!("GPU ped smoke passed: walk, run, idle, first/third-person toggle; feet {:?}",player.feet);
                        self.smoke = false;
                        self.smoke_ped = false;
                        event_loop.exit();
                        return;
                    }
                }
                if self.smoke_ped {
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_car && rendered {
                    assert!(
                        self.smoke_started.elapsed().as_secs() < 180,
                        "car smoke timed out"
                    );
                    let (car, _) = state.car.as_ref().expect("car failed to load");
                    assert!(
                        car.position.is_finite() && car.position.y > -90.0,
                        "car fell out of world"
                    );
                    self.smoke_frames += 1;
                    if self.smoke_frames == 810 {
                        assert!(state.driving, "car re-entry failed");
                        assert!(
                            state.entering_car.is_none(),
                            "entry animation did not finish"
                        );
                        if let Some(directory) = &self.capture_dir {
                            state.capture_next = Some(directory.join("car.png"));
                        }
                    }
                    if self.smoke_frames >= 812 {
                        assert!(
                            car.position.distance(self.car_start) > 1.0,
                            "car did not move"
                        );
                        println!("GPU car smoke passed: driving, braking, exit and re-entry; car {:?}, speed {:.1}",car.position,car.speed);
                        if self.smoke_audio {
                            assert!(
                                state.gameplay_audio.engine_starts >= 2,
                                "engine failed to restart after re-entry"
                            );
                            println!(
                                "Engine audio smoke passed: {} starts",
                                state.gameplay_audio.engine_starts
                            );
                        }
                        self.smoke_car = false;
                        self.smoke = false;
                        event_loop.exit();
                        return;
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_stream {
                    assert!(
                        self.smoke_started.elapsed().as_secs() < 180,
                        "continuous streaming timed out"
                    );
                    assert!(state.position.is_finite(), "non-finite streaming position");
                    assert!(
                        state.position.distance(previous_position) <= 13.0,
                        "region swap moved the camera"
                    );
                    if streaming::distance(self.smoke_center, state.region) > 1.0 {
                        self.smoke_center = state.region;
                        self.smoke_region += 1;
                        println!(
                            "Continuous streaming installed region {} at {:?}",
                            self.smoke_region, state.region
                        );
                    }
                    if !self.smoke_returning && state.position.x <= -600.0 {
                        self.smoke_returning = true;
                        state.yaw = std::f32::consts::FRAC_PI_2;
                    }
                    if self.smoke_returning
                        && state.position.x >= -10.0
                        && rendered
                        && !state.loading()
                    {
                        assert!(
                            self.smoke_region >= 6,
                            "route did not exercise enough region swaps"
                        );
                        println!("GPU continuous streaming passed: 1.2 km return route, {} region swaps, no teleport", self.smoke_region);
                        event_loop.exit();
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_interiors {
                    assert!(
                        self.smoke_started.elapsed().as_secs() < 120,
                        "interior smoke timed out"
                    );
                    if rendered && state.destination.is_none() && !state.loading() {
                        self.smoke_frames += 1;
                        let expected = if self.smoke_region < streaming::INTERIORS.len() {
                            streaming::INTERIORS[self.smoke_region].id
                        } else {
                            0
                        };
                        assert_eq!(
                            state.interior, expected,
                            "wrong interior dimension installed"
                        );
                        assert_eq!(
                            state.water.is_none(),
                            expected != 0,
                            "incorrect water dimension"
                        );
                        assert!(state.position.is_finite());
                        if expected != 0 {
                            assert!(
                                state.position.y
                                    > streaming::INTERIORS[self.smoke_region].position[2] - 2.0,
                                "interior floor fall"
                            );
                        }
                        if self.smoke_frames >= 120 {
                            assert!(
                                state.player.as_ref().is_some_and(|p| p.grounded),
                                "room walk did not land"
                            );
                            println!("GPU interior route stage {} passed: dimension {}, eye {:?}, {} batches",self.smoke_region,expected,state.position,state.batches.len());
                            self.smoke_region += 1;
                            self.smoke_frames = 0;
                            if self.smoke_region < streaming::INTERIORS.len() {
                                state.apply_menu_action(Some(menu::Action::Interior(
                                    self.smoke_region,
                                )));
                            } else if self.smoke_region == streaming::INTERIORS.len() {
                                state.apply_menu_action(Some(menu::Action::Teleport(0)));
                            } else {
                                println!("GPU interior smoke passed: three rooms, walking/jump and exterior return");
                                event_loop.exit();
                            }
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_graphics && rendered {
                    self.smoke_frames += 1;
                    if self.smoke_frames >= 4 {
                        assert_eq!(
                            state.postprocess.size,
                            state
                                .menu
                                .settings
                                .render_size(state.size.width, state.size.height)
                        );
                        println!(
                            "GPU graphics mode {} passed: {}%, FSR 1 {}, {:?}",
                            self.smoke_region,
                            state.menu.settings.render_scale,
                            state.menu.settings.fsr1,
                            state.postprocess.size
                        );
                        self.smoke_frames = 0;
                        self.smoke_region += 1;
                        if self.smoke_region >= 7 {
                            println!("GPU graphics smoke passed: 7 modes, live scaling and FSR 1 EASU/RCAS");
                            event_loop.exit();
                            return;
                        }
                        state.menu.settings.apply_preset(2);
                        state.menu.settings.render_scale =
                            [100, 67, 50, 67, 150, 100, 83][self.smoke_region];
                        state.menu.settings.fsr1 = ![3, 5].contains(&self.smoke_region);
                        if self.smoke_region == 5 {
                            state.menu.settings.fxaa = false;
                            state.menu.settings.bloom = 0.0;
                            state.menu.settings.atmospheric_fog = false;
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke_menus && rendered {
                    self.smoke_frames += 1;
                    let mut frame_limit = 4;
                    if self.smoke_spawner {
                        if state.menu.page == Some(menu::Page::Cars) {
                            frame_limit = state.menu.cars.len() + 1;
                            let index = self.smoke_frames - 1;
                            if index < state.menu.cars.len() {
                                state.apply_menu_action(Some(menu::Action::Car(index)));
                                assert!(state.driving, "catalog car spawn failed");
                                assert!(!state.pack.car_stowed, "a car from the menu is invisible");
                                state.menu.open(menu::Page::Cars);
                            }
                        } else if state.menu.page == Some(menu::Page::Peds) {
                            frame_limit = state.menu.peds.len() + 1;
                            let index = self.smoke_frames - 1;
                            if index < state.menu.peds.len() {
                                state.apply_menu_action(Some(menu::Action::Ped(index)));
                                assert_eq!(state.active_ped, index);
                                state.apply_menu_action(Some(menu::Action::SpawnPed(index)));
                                assert_eq!(
                                    state.spawned_peds.len(),
                                    index + 1,
                                    "ped spawn failed: {}",
                                    state.menu.message
                                );
                                state.menu.open(menu::Page::Peds);
                            }
                        }
                    }
                    if self.smoke_frames >= frame_limit {
                        println!("GPU rendered menu {:?}", state.menu.page);
                        self.smoke_frames = 0;
                        self.smoke_region += 1;
                        let pages = [
                            menu::Page::Main,
                            menu::Page::Pause,
                            menu::Page::Map,
                            menu::Page::Settings,
                            menu::Page::Controls,
                            menu::Page::Mods,
                            menu::Page::Wardrobe,
                            menu::Page::Interiors,
                            menu::Page::Cars,
                            menu::Page::Peds,
                            menu::Page::Commands,
                            menu::Page::Network,
                            menu::Page::Quit,
                        ];
                        if self.smoke_region >= pages.len() {
                            println!("GPU menu smoke passed: 13 menus");
                            event_loop.exit();
                        } else {
                            state.menu.open(pages[self.smoke_region]);
                        }
                    }
                    state.window.request_redraw();
                    return;
                }
                if self.smoke {
                    if self.smoke_started.elapsed().as_secs() > 180 {
                        panic!("smoke tour timed out");
                    }
                    if rendered && state.destination.is_none() && !state.loading() {
                        self.smoke_frames += 1;
                        if self.smoke_frames >= 4 {
                            let (name, _) = streaming::DESTINATIONS[self.smoke_region];
                            assert!(
                                state.position.is_finite() && state.position.y > -90.0,
                                "invalid spawn in {name}"
                            );
                            println!(
                                "GPU smoke rendered {name}, eye {:?}, {} batches",
                                state.position,
                                state.batches.len()
                            );
                            self.smoke_region += 1;
                            self.smoke_frames = 0;
                            if self.smoke_region == streaming::DESTINATIONS.len() {
                                println!("GPU smoke tour passed: 9 regions rendered and streamed");
                                event_loop.exit();
                            } else {
                                state.destination =
                                    Some(streaming::DESTINATIONS[self.smoke_region].1);
                            }
                        }
                    }
                }
                state.window.request_redraw();
            }
            WindowEvent::MouseInput {
                button,
                state: pressed,
                ..
            } => {
                let down = pressed == ElementState::Pressed;
                match button {
                    MouseButton::Left => {
                        // The first click only grabs the mouse; later ones shoot.
                        state.fire_held = down && state.captured;
                        if down {
                            state.capture(true);
                        }
                    }
                    MouseButton::Right => state.aim_held = down,
                    _ => {}
                }
            }
            WindowEvent::MouseWheel { delta, .. } if state.captured => {
                let lines = match delta {
                    winit::event::MouseScrollDelta::LineDelta(_, y) => y,
                    winit::event::MouseScrollDelta::PixelDelta(p) => p.y as f32 / 40.0,
                };
                state.wheel.turn(lines);
                if lines.abs() >= 0.5 && state.walking && !state.driving {
                    state.arsenal.cycle(lines < 0.0);
                }
            }
            WindowEvent::Focused(false) => {
                state.capture(false);
                state.fire_held = false;
                state.aim_held = false;
                state.keys.clear();
                if !self.smoke && state.streamer.is_some() && state.menu.page.is_none() {
                    state.menu.open(menu::Page::Pause);
                }
            }
            WindowEvent::KeyboardInput { event, .. } => {
                if let PhysicalKey::Code(code) = event.physical_key {
                    if event.state == ElementState::Released {
                        state.held.remove(&code);
                    } else if !event.repeat {
                        state.held.insert(code);
                        // The game keeps the keys that move the player, and
                        // those to use things and get in cars.
                        let shared = client_scripts::moves(code)
                            || matches!(code, KeyCode::KeyE | KeyCode::KeyF);
                        if script_key.is_some_and(|name| state.scripts.key_pressed(name)) && !shared
                        {
                            return;
                        }
                    }
                    // A page that lets the game play on hears its own keys: "?"
                    // in a message opens no menu, and R moves nobody.
                    let plays = to_page == web_ui::Heard::No
                        || client_scripts::moves(code)
                        || matches!(
                            code,
                            KeyCode::KeyE
                                | KeyCode::KeyF
                                | KeyCode::KeyG
                                | KeyCode::KeyQ
                                | KeyCode::KeyV
                        );
                    if event.state == ElementState::Pressed && plays {
                        match code {
                            KeyCode::Escape => state.capture(false),
                            KeyCode::F3 if !event.repeat => {
                                state.metrics.visible = !state.metrics.visible;
                            }
                            KeyCode::F9 if !event.repeat => {
                                state.place_car();
                            }
                            KeyCode::F5 if !event.repeat => {
                                state.menu.open(menu::Page::Network);
                                state.keys.clear();
                                state.capture(false);
                            }
                            KeyCode::F10 if !event.repeat => {
                                if let (Some(audio), Some(tone)) =
                                    (&mut state.audio, &self.test_tone)
                                {
                                    if let Err(error) = audio.play_effect(tone) {
                                        eprintln!("Audio test tone failed: {error:#}");
                                    }
                                }
                            }
                            KeyCode::Slash if !event.repeat => {
                                state.menu.command = "/".into();
                                state.menu.open(menu::Page::Commands);
                                state.keys.clear();
                                state.capture(false);
                            }
                            KeyCode::F7 if !event.repeat => {
                                state.menu.open(menu::Page::Cars);
                                state.keys.clear();
                                state.capture(false);
                            }
                            KeyCode::F4 if !event.repeat => {
                                state.menu.open(menu::Page::Peds);
                                state.keys.clear();
                                state.capture(false);
                            }
                            KeyCode::F6 if !event.repeat => {
                                state.menu.open(menu::Page::Wardrobe);
                                state.keys.clear();
                                state.capture(false);
                            }
                            KeyCode::KeyV
                                if !event.repeat && !state.scripts.control_disabled(&[0]) =>
                            {
                                state.third_person = !state.third_person;
                            }
                            KeyCode::KeyC if !event.repeat => {
                                state.toggle_concert_view();
                            }
                            // SA's on-foot weapon switch keys, besides the mouse wheel.
                            KeyCode::KeyQ | KeyCode::KeyE
                                if !event.repeat && state.walking && !state.driving =>
                            {
                                if code != KeyCode::KeyE
                                    || !(state.interact_play_logic()
                                        || state.interact_entity()
                                        || state.interact_map_door()
                                        || state.interact_screen())
                                {
                                    state.arsenal.cycle(code == KeyCode::KeyE);
                                }
                            }
                            // At the wheel, E uses interactions that work
                            // from vehicles.
                            KeyCode::KeyE if !event.repeat && state.driving => {
                                state.interact_play_logic();
                            }
                            KeyCode::KeyF if !event.repeat && !state.enter_exit_disabled() => {
                                state.toggle_car();
                            }
                            KeyCode::KeyG if !event.repeat => {
                                state.try_passenger(true);
                            }
                            KeyCode::Digit1
                            | KeyCode::Digit2
                            | KeyCode::Digit3
                            | KeyCode::Digit4
                            | KeyCode::Digit5
                            | KeyCode::Digit6
                            | KeyCode::Digit7
                            | KeyCode::Digit8
                            | KeyCode::Digit9
                                if !event.repeat && state.streamer.is_some() =>
                            {
                                let index = match code {
                                    KeyCode::Digit1 => 0,
                                    KeyCode::Digit2 => 1,
                                    KeyCode::Digit3 => 2,
                                    KeyCode::Digit4 => 3,
                                    KeyCode::Digit5 => 4,
                                    KeyCode::Digit6 => 5,
                                    KeyCode::Digit7 => 6,
                                    KeyCode::Digit8 => 7,
                                    _ => 8,
                                };
                                state.leave_passenger();
                                state.interior_destination = None;
                                state.pending_interior_id = Some(0);
                                state.room_entry = None;
                                state.portal_exit_guard = None;
                                state.destination = Some(streaming::DESTINATIONS[index].1);
                                state.keys.clear();
                            }
                            KeyCode::KeyR if !event.repeat => {
                                state.leave_passenger();
                                if state.streamer.is_some() {
                                    state.interior_destination = None;
                                    state.pending_interior_id = Some(0);
                                    state.room_entry = None;
                                    state.portal_exit_guard = None;
                                    state.destination = Some(ORIGIN);
                                    state.keys.clear();
                                    return;
                                }
                                if state.back_to_world_spawn() {
                                    state.keys.clear();
                                    return;
                                }
                                state.position = if let Some(cut) = &state.animation {
                                    let origin = Vec3::new(
                                        cut.camera[0],
                                        cut.camera[2] + cut.height_offset,
                                        -cut.camera[1],
                                    );
                                    if cut.camera_keys.is_some() {
                                        origin
                                    } else {
                                        origin.normalize_or_zero() * 3.0
                                    }
                                } else if self.first_model {
                                    Vec3::new(0.0, 2.0, -5.0)
                                } else {
                                    Vec3::new(-10.0, 15.5, -5.0)
                                };
                                state.started = Instant::now();
                                state.yaw = 0.0;
                                state.pitch = 0.0;
                                if state.walking {
                                    if let Some(world) = &state.collision {
                                        let player = Player::spawn(world, state.position);
                                        state.position = player.eye();
                                        state.player = Some(player);
                                    }
                                }
                            }
                            KeyCode::KeyP if !event.repeat => {
                                state.leave_passenger();
                                if state.driving {
                                    state.toggle_car();
                                }
                                if state.walking {
                                    state.walking = false;
                                    state.player = None;
                                } else if let Some(world) = &state.collision {
                                    let player = Player::spawn(world, state.position);
                                    state.position = player.eye();
                                    state.player = Some(player);
                                    state.walking = true;
                                }
                            }
                            KeyCode::KeyX
                                if !event.repeat && state.scripts.ui().progress.is_some() =>
                            {
                                state.scripts.cancel_progress();
                            }
                            _ => {
                                state.keys.insert(code);
                            }
                        }
                    } else {
                        state.keys.remove(&code);
                    }
                }
            }
            _ => {}
        }
    }
    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        self.poll_gamepad(event_loop);
        if !self.smoke {
            if let Some(state) = &self.state {
                if Instant::now() >= state.next_frame {
                    state.window.request_redraw();
                } else if state.build_mode_editing() {
                    // Input may have moved the next editor frame earlier.
                    event_loop.set_control_flow(ControlFlow::WaitUntil(state.next_frame));
                }
            }
        }
        if let Some(state) = &mut self.state {
            if state.menu.page.is_some()
                || (!self.smoke
                    && sa_client::progress::autosave_due(&mut state.next_autosave, Instant::now()))
            {
                state.checkpoint_progress();
            }
        }
        if self.smoke {
            if let Some(state) = &self.state {
                let id = state.window.id();
                self.window_event(event_loop, id, WindowEvent::RedrawRequested);
            }
        }
    }
    fn device_event(
        &mut self,
        _event_loop: &ActiveEventLoop,
        _id: winit::event::DeviceId,
        event: DeviceEvent,
    ) {
        if let (Some(state), DeviceEvent::MouseMotion { delta }) = (self.state.as_mut(), event) {
            let settings = &state.menu.settings;
            let turn = 0.0025 * settings.sensitivity;
            let right = delta.0 as f32 * turn;
            let down = delta.1 as f32 * if settings.invert_y { -turn } else { turn };
            if state.captured {
                state.script_view.look[0] += right.to_degrees();
                state.script_view.look[1] += down.to_degrees();
            }
            if state.captured && !state.look_disabled() {
                state.car_look_idle = 0.0;
                state.yaw -= right;
                state.pitch = (state.pitch - down).clamp(-1.5, 1.5);
            }
        }
    }
}
/// Every drivable car in the player's vehicles.ide, by in-game name.
fn original_car_names(game: &std::path::Path) -> std::collections::HashMap<String, String> {
    let gxt = zones::load_gxt(game);
    let mut names = std::collections::HashMap::new();
    for car in sa_scene::vehicle_list::original_cars(game) {
        let mut name = zones::gxt_text(&gxt, &car.name_key)
            .map(str::to_owned)
            .unwrap_or_else(|| title_case(&car.model));
        if names.contains_key(&name) {
            name = format!("{name} ({})", car.model);
        }
        names.insert(name, car.model);
    }
    names
}
/// Every ped in the player's peds.ide, named by group and model. The three
/// story peds the catalog already loads (see `additional_original_ped_models`)
/// are left out.
fn original_ped_names(game: &std::path::Path) -> std::collections::HashMap<String, String> {
    sa_scene::ped_list::original_peds(game)
        .into_iter()
        .filter(|ped| !matches!(ped.model.as_str(), "fam1" | "fam2" | "ballas1"))
        .map(|ped| {
            let label = sa_scene::ped_list::kind_label(&ped.kind);
            (format!("{label} ({})", ped.model), ped.model)
        })
        .collect()
}
fn title_case(model: &str) -> String {
    let mut chars = model.chars();
    chars
        .next()
        .map(|first| first.to_ascii_uppercase().to_string() + chars.as_str())
        .unwrap_or_default()
}
/// Add every original car not already in the menu, sorted by name, as an
/// empty slot that `ensure_car_loaded` fills on first use.
fn append_originals<T>(
    catalog: &mut Vec<Option<T>>,
    menu: &mut Vec<String>,
    originals: &std::collections::HashMap<String, String>,
) {
    let mut extra: Vec<_> = originals
        .keys()
        .filter(|name| !menu.iter().any(|m| m.eq_ignore_ascii_case(name)))
        .cloned()
        .collect();
    extra.sort();
    for name in extra {
        catalog.push(None);
        menu.push(name);
    }
}

#[derive(Clone, Copy)]
struct SurfaceTransition {
    point: Vec3,
    axis: Vec3,
    axis_start: f32,
    axis_end: f32,
    low: f32,
    high: f32,
}

#[derive(Default)]
struct SurfaceProbeResult {
    curb_runs: usize,
    curb_failures: usize,
    curb_skips: usize,
    ramp_runs: usize,
    ramp_failures: usize,
    ramp_skips: usize,
}

enum SurfaceCaseResult {
    Passed,
    Blocked(String),
    Skipped,
}

fn walk_surface_transition(
    world: &CollisionWorld,
    transition: SurfaceTransition,
    direction: Vec3,
    start_offset: f32,
    distance: f32,
    minimum_fraction: f32,
    frames: usize,
) -> SurfaceCaseResult {
    let direction = direction.normalize();
    let start = transition.point - direction * start_offset;
    let expected_start = if direction.dot(transition.axis) > 0.0 {
        transition.axis_start
    } else {
        transition.axis_end
    };
    let max_ground_height = expected_start + 0.25;
    let Some(ground) = world.ground_below(
        Vec3::new(start.x, max_ground_height, start.z),
        max_ground_height,
    ) else {
        return SurfaceCaseResult::Skipped;
    };
    if (ground - expected_start).abs() > 0.5 {
        return SurfaceCaseResult::Skipped;
    }
    let mut player = Player {
        feet: Vec3::new(start.x, ground, start.z),
        vertical_speed: 0.0,
        grounded: true,
    };
    let mut grounded_frames = 0;
    let mut max_vertical_step = 0.0f32;
    let mut previous_y = player.feet.y;
    for _ in 0..frames {
        player.step(world, direction * 4.5, false, 1.0 / 60.0);
        if !player.feet.is_finite() || player.feet.y < -100.0 {
            return SurfaceCaseResult::Blocked("player left valid world coordinates".to_owned());
        }
        grounded_frames += usize::from(player.grounded);
        max_vertical_step = max_vertical_step.max((player.feet.y - previous_y).abs());
        previous_y = player.feet.y;
    }
    let progress = (player.feet - start).dot(direction);
    if progress < distance * minimum_fraction
        || grounded_frames < frames * 9 / 10
        || max_vertical_step > 0.45
    {
        let next = player.feet + direction * (4.5 / 60.0);
        let wall_push = (world.resolve_walls(next) - next).length();
        let blocker = if wall_push > 0.05 {
            format!("wall correction {wall_push:.2}m")
        } else {
            "no wall correction (possible ceiling or ground clearance)".to_owned()
        };
        return SurfaceCaseResult::Blocked(format!(
            "travel {progress:.2}/{distance:.2}m, grounded {grounded_frames}/{frames}, max vertical step {max_vertical_step:.2}m, {blocker}"
        ));
    }
    SurfaceCaseResult::Passed
}

fn probe_curbs_and_ramps(
    world: &CollisionWorld,
    center: [f32; 2],
    name: &str,
) -> Result<SurfaceProbeResult> {
    const HALF_EXTENT: i32 = 25;
    const SIZE: usize = (HALF_EXTENT * 2 + 1) as usize;
    const MAX_CASES: usize = 48;
    const ELEVATION_BAND: f32 = 20.0;
    let mut heights = vec![vec![None; SIZE]; SIZE];
    let mut elevations = Vec::with_capacity(SIZE * SIZE);
    for x in -HALF_EXTENT..=HALF_EXTENT {
        for z in -HALF_EXTENT..=HALF_EXTENT {
            if let Some(height) = world.ground_below(Vec3::new(x as f32, 1000.0, z as f32), 1000.0)
            {
                elevations.push(height);
            }
        }
    }
    if elevations.is_empty() {
        println!("{name} surface scan: no walkable ground samples");
        return Ok(SurfaceProbeResult::default());
    }
    elevations.sort_by(f32::total_cmp);
    let baseline = elevations[elevations.len() / 2];
    let sample_ceiling = baseline + ELEVATION_BAND;
    let mut grounded_samples = 0;
    for x in -HALF_EXTENT..=HALF_EXTENT {
        for z in -HALF_EXTENT..=HALF_EXTENT {
            let height = world
                .ground_below(
                    Vec3::new(x as f32, sample_ceiling, z as f32),
                    sample_ceiling,
                )
                .filter(|height| (height - baseline).abs() <= ELEVATION_BAND);
            grounded_samples += usize::from(height.is_some());
            heights[(x + HALF_EXTENT) as usize][(z + HALF_EXTENT) as usize] = height;
        }
    }

    let mut curbs = Vec::new();
    let mut curb_tiles = HashSet::new();
    for x in 0..SIZE {
        for z in 0..SIZE {
            for (dx, dz, axis) in [(1usize, 0usize, Vec3::X), (0, 1usize, Vec3::Z)] {
                let (nx, nz) = (x + dx, z + dz);
                if nx >= SIZE || nz >= SIZE {
                    continue;
                }
                let (Some(a), Some(b)) = (heights[x][z], heights[nx][nz]) else {
                    continue;
                };
                let rise = b - a;
                if !(0.08..=0.38).contains(&rise.abs()) {
                    continue;
                }
                let (low_x, low_z, high_x, high_z) = if rise > 0.0 {
                    (x, z, nx, nz)
                } else {
                    (nx, nz, x, z)
                };
                let (low_far_x, low_far_z) =
                    (low_x as isize - dx as isize, low_z as isize - dz as isize);
                let (high_far_x, high_far_z) =
                    (high_x as isize + dx as isize, high_z as isize + dz as isize);
                if low_far_x < 0
                    || low_far_z < 0
                    || high_far_x >= SIZE as isize
                    || high_far_z >= SIZE as isize
                {
                    continue;
                }
                let (Some(low_far), Some(high_far)) = (
                    heights[low_far_x as usize][low_far_z as usize],
                    heights[high_far_x as usize][high_far_z as usize],
                ) else {
                    continue;
                };
                if (low_far - a.min(b)).abs() > 0.1 || (high_far - a.max(b)).abs() > 0.1 {
                    continue;
                }
                let point = Vec3::new(
                    x as f32 - HALF_EXTENT as f32 + dx as f32 * 0.5,
                    0.0,
                    z as f32 - HALF_EXTENT as f32 + dz as f32 * 0.5,
                );
                let tile = (
                    (point.x / 6.0).floor() as i32,
                    (point.z / 6.0).floor() as i32,
                    if axis == Vec3::Z { 1 } else { 0 },
                );
                if curb_tiles.insert(tile) {
                    curbs.push(SurfaceTransition {
                        point,
                        axis,
                        axis_start: a,
                        axis_end: b,
                        low: a.min(b),
                        high: a.max(b),
                    });
                }
            }
        }
    }
    let curb_stride = curbs.len().div_ceil(MAX_CASES).max(1);
    let curbs: Vec<_> = curbs
        .into_iter()
        .step_by(curb_stride)
        .take(MAX_CASES)
        .collect();

    let mut ramps = Vec::new();
    let mut ramp_tiles = HashSet::new();
    for x in 0..SIZE {
        for z in 0..SIZE {
            for axis in [Vec3::X, Vec3::Z] {
                let (dx, dz) = if axis == Vec3::X { (1, 0) } else { (0, 1) };
                let (end_x, end_z) = (x + dx * 4, z + dz * 4);
                if end_x >= SIZE || end_z >= SIZE {
                    continue;
                }
                let samples: Option<Vec<f32>> = (0..=4)
                    .map(|step| heights[x + dx * step][z + dz * step])
                    .collect();
                let Some(samples) = samples else {
                    continue;
                };
                let rise = samples[4] - samples[0];
                if !(0.25..=1.5).contains(&rise.abs())
                    || samples.windows(2).any(|pair| {
                        let delta = pair[1] - pair[0];
                        delta.abs() < 0.015 || delta.abs() > 0.38 || delta.signum() != rise.signum()
                    })
                {
                    continue;
                }
                let point = Vec3::new(
                    x as f32 - HALF_EXTENT as f32 + dx as f32 * 2.0,
                    0.0,
                    z as f32 - HALF_EXTENT as f32 + dz as f32 * 2.0,
                );
                let tile = (
                    (point.x / 8.0).floor() as i32,
                    (point.z / 8.0).floor() as i32,
                    if axis == Vec3::Z { 1 } else { 0 },
                );
                if ramp_tiles.insert(tile) {
                    ramps.push(SurfaceTransition {
                        point,
                        axis,
                        axis_start: samples[0],
                        axis_end: samples[4],
                        low: samples[0].min(samples[4]),
                        high: samples[0].max(samples[4]),
                    });
                }
            }
        }
    }
    let ramp_stride = ramps.len().div_ceil(MAX_CASES).max(1);
    let ramps: Vec<_> = ramps
        .into_iter()
        .step_by(ramp_stride)
        .take(MAX_CASES)
        .collect();

    println!(
        "{name} surface scan: {grounded_samples}/{} ground samples around elevation {baseline:.1}; testing {} curb edges and {} ramps",
        SIZE * SIZE,
        curbs.len(),
        ramps.len()
    );
    let mut curb_runs = 0;
    let mut curb_failure_count = 0;
    let mut curb_skips = 0;
    let mut curb_failure_samples = Vec::new();
    for edge in curbs {
        let tangent = Vec3::new(-edge.axis.z, 0.0, edge.axis.x);
        let diagonal = (edge.axis + tangent).normalize();
        let reverse_diagonal = (edge.axis - tangent).normalize();
        let axis_name = if edge.axis == Vec3::X { "X" } else { "Z" };
        for (direction, name) in [
            (edge.axis, "up"),
            (-edge.axis, "down"),
            (diagonal, "diagonal-up"),
            (-diagonal, "diagonal-down"),
            (reverse_diagonal, "diagonal-up"),
            (-reverse_diagonal, "diagonal-down"),
        ] {
            match walk_surface_transition(world, edge, direction, 0.65, 1.5, 0.6, 30) {
                SurfaceCaseResult::Passed => curb_runs += 1,
                SurfaceCaseResult::Skipped => curb_skips += 1,
                SurfaceCaseResult::Blocked(reason) => {
                    curb_runs += 1;
                    curb_failure_count += 1;
                    if curb_failure_samples.len() < 6 {
                        curb_failure_samples.push(format!(
                            "curb {axis_name} {name} at map ({:.1}, {:.1}), height {:.2}->{:.2}: {reason}",
                            center[0] + edge.point.x,
                            center[1] - edge.point.z,
                            edge.low,
                            edge.high
                        ));
                    }
                }
            }
        }
    }

    let mut ramp_runs = 0;
    let mut ramp_failure_count = 0;
    let mut ramp_skips = 0;
    let mut ramp_failure_samples = Vec::new();
    for ramp in ramps {
        let axis_name = if ramp.axis == Vec3::X { "X" } else { "Z" };
        for (direction, name) in [(ramp.axis, "up"), (-ramp.axis, "down")] {
            match walk_surface_transition(world, ramp, direction, 1.5, 5.0, 0.75, 72) {
                SurfaceCaseResult::Passed => ramp_runs += 1,
                SurfaceCaseResult::Skipped => ramp_skips += 1,
                SurfaceCaseResult::Blocked(reason) => {
                    ramp_runs += 1;
                    ramp_failure_count += 1;
                    if ramp_failure_samples.len() < 6 {
                        ramp_failure_samples.push(format!(
                            "ramp {axis_name} {name} at map ({:.1}, {:.1}), height {:.2}->{:.2}: {reason}",
                            center[0] + ramp.point.x,
                            center[1] - ramp.point.z,
                            ramp.low,
                            ramp.high
                        ));
                    }
                }
            }
        }
    }
    println!(
        "Curb crossings: {}/{} passed, {curb_skips} ineligible starts skipped; ramp traversals: {}/{} passed, {ramp_skips} skipped",
        curb_runs - curb_failure_count,
        curb_runs,
        ramp_runs - ramp_failure_count,
        ramp_runs
    );
    for failure in curb_failure_samples.iter().chain(&ramp_failure_samples) {
        eprintln!("{name} surface collision probe failed: {failure}");
    }
    Ok(SurfaceProbeResult {
        curb_runs,
        curb_failures: curb_failure_count,
        curb_skips,
        ramp_runs,
        ramp_failures: ramp_failure_count,
        ramp_skips,
    })
}

/// `--game-dir`, GTA_SA_DIR or a detected San Andreas installation.
fn find_game_dir(args: &[String]) -> Result<PathBuf> {
    Ok(match args
        .windows(2)
        .find(|w| w[0] == "--game-dir")
        .map(|w| PathBuf::from(&w[1]))
    {
        Some(path) => path,
        None => sa_client::install::candidates()
            .into_iter()
            .find(|path| {
                sa_assets::game_path::resolve(path, "models/gta3.img").is_ok_and(|p| p.is_file())
            })
            .context(
                "No San Andreas installation found. Pass --game-dir <folder>, set GTA_SA_DIR, start through sa-launcher, or try --content testbed.",
            )?,
    })
}

/// `--probe-standalone` for a pack's characters and vehicles: every clip
/// poses every body, and every vehicle drives off on the pack's ground.
fn probe_pack_actors(
    folder: &std::path::Path,
    collision: &sa_scene::collision::CollisionWorld,
    feet: Vec3,
) -> Result<()> {
    let assets = pack_actors::PackAssets::load(folder);
    let manifest = sa_scene::content_pack::Manifest::read(folder)?;
    anyhow::ensure!(
        assets.vehicles.len() == manifest.vehicles.len(),
        "{} of {} pack vehicles loaded",
        assets.vehicles.len(),
        manifest.vehicles.len()
    );
    if let Some(model) = &assets.characters {
        let mut posed = sa_scene::character::Posed::default();
        let looks = (0..2u8).flat_map(|body| {
            std::iter::once(0)
                .chain(model.outfits(body))
                .map(move |outfit| (body, outfit))
        });
        for (body, outfit) in looks {
            for clip in sa_scene::character::CLIPS {
                let look = sa_net::appearance::Appearance {
                    body,
                    outfit,
                    ..Default::default()
                };
                let plays = [sa_scene::character::Play {
                    clip,
                    time: 0.3,
                    weight: 1.0,
                    over: Default::default(),
                }];
                let worn = pack_actors::worn(look, None);
                model.pose(&plays, &worn, glam::Affine3A::IDENTITY, &mut posed);
                let mut raw = posed.parts.iter().flat_map(|part| &part.raw);
                anyhow::ensure!(
                    posed.vertices() > 0 && raw.all(|v| v.is_finite()),
                    "character pose {clip} (body {body}, outfit {outfit}) is broken"
                );
            }
        }
        println!("Characters: clips {:?}", model.clip_names());
    } else if manifest.characters.is_some() {
        anyhow::bail!("the pack's characters did not load");
    }
    for (spec, scene) in &assets.vehicles {
        let clearance = -scene
            .batches
            .iter()
            .flat_map(|b| &b.vertices)
            .map(|v| v.position[1])
            .fold(f32::INFINITY, f32::min);
        let size = sa_scene::vehicle::measure(
            scene
                .batches
                .iter()
                .flat_map(|b| &b.vertices)
                .map(|v| v.position),
        );
        // Try the four directions: the spawn may face a wall.
        let mut best: Option<(f32, sa_scene::vehicle::Car, Vec3, f32)> = None;
        for quarter in 0..4 {
            let yaw = quarter as f32 * std::f32::consts::FRAC_PI_2;
            let Some(placed) =
                sa_scene::vehicle::Car::spawn_near(collision, feet + Vec3::Y * 1.6, yaw, clearance)
            else {
                continue;
            };
            let mut car = placed.with_handling(scene.vehicle_handling).with_size(size);
            car.yaw = yaw;
            let start = car.position;
            let mut top = 0.0f32;
            for _ in 0..180 {
                car.step(collision, 1.0, 0.0, false, 1.0, 1.0 / 60.0);
                top = top.max(car.speed);
            }
            let moved = (car.position - start).length();
            if best.as_ref().is_none_or(|b| moved > b.0) {
                best = Some((moved, car, start, top));
            }
        }
        // Town props stop a car eventually; the run that went furthest counts.
        let (moved, car, start, top) =
            best.with_context(|| format!("no room to place the {}", spec.model))?;
        anyhow::ensure!(
            car.position.is_finite() && car.position.y > start.y - 5.0,
            "the {} fell through the ground",
            spec.model
        );
        println!(
            "Vehicle {}: {} wheels, drove {moved:.1} m in 3 s, top {top:.1} m/s",
            spec.model,
            scene.vehicle_pieces.len()
        );
        anyhow::ensure!(
            scene.vehicle_pieces.len() == 4 && moved > 3.0,
            "the {} did not drive",
            spec.model
        );
    }
    Ok(())
}

fn main() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    // Probes and smoke tests run in CI and from scripts; keep the log for play.
    let logged = !args
        .iter()
        .any(|a| a.starts_with("--probe") || a.starts_with("--smoke") || a == "--help");
    if logged {
        runtime_log::start(&args);
    }
    let result = run();
    if let (true, Err(error)) = (logged, &result) {
        runtime_log::line(format!("Stopped with an error: {error:#}"));
    }
    result
}

fn run() -> Result<()> {
    let _session_intent =
        sa_client::launch::Session::from_args(&std::env::args().collect::<Vec<_>>())?;
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args
        .iter()
        .any(|arg| arg == "--probe-mipmaps" || arg == "--probe-shadows")
    {
        let renderer = args
            .windows(2)
            .find(|pair| pair[0] == "--renderer")
            .map(|pair| pair[1].as_str())
            .unwrap_or("vulkan");
        let backends = match renderer {
            "vulkan" => wgpu::Backends::VULKAN,
            "dx12" => wgpu::Backends::DX12,
            "auto" => settings::Renderer::Auto.backends(),
            _ => anyhow::bail!("Unknown renderer"),
        };
        if args.iter().any(|arg| arg == "--probe-shadows") {
            let (shadowed, sunny) = pollster::block_on(shadow::probe(backends))?;
            println!("Sun shadow probe: shadowed {shadowed:.2}, sunny {sunny:.2}");
            anyhow::ensure!(
                sunny > 0.9 && shadowed < sunny * 0.75,
                "shadow probe failed"
            );
            return Ok(());
        }
        return pollster::block_on(mipmaps::probe(backends));
    }
    if let Some(pair) = args
        .windows(2)
        .find(|pair| pair[0] == "--smoke-culling-angle")
    {
        anyhow::ensure!(
            args.iter().any(|arg| arg == "--smoke-culling")
                && pair[1].parse::<u32>().is_ok_and(|angle| angle < 4),
            "--smoke-culling-angle requires --smoke-culling and a quarter-turn index 0..3"
        );
    }
    let _runtime_guard = if args
        .iter()
        .any(|a| a.starts_with("--smoke") || a.starts_with("--probe") || a.starts_with("--inspect"))
    {
        None
    } else {
        Some(sa_client::launch::RuntimeGuard::acquire()?)
    };
    // Standalone check: SARE's own testbed world or a content pack, with no
    // game files at all.
    if args.iter().any(|arg| arg == "--probe-standalone") {
        let source = if args.iter().any(|a| a == "--content") {
            sa_scene::content::ContentSource::from_args(&args, None)?
        } else {
            sa_scene::content::ContentSource::Testbed
        };
        anyhow::ensure!(
            !source.needs_original_game(),
            "--probe-standalone runs without game files; use --content testbed or a content pack"
        );
        let testbed = source == sa_scene::content::ContentSource::Testbed;
        let mut world = source.open()?;
        let started = Instant::now();
        let scene = world.load(ORIGIN, ORIGIN, RADIUS)?;
        let collision = scene
            .collision
            .as_ref()
            .context("world collision missing")?;
        let [x, y, z] = world.spawn().context("world spawn missing")?;
        let point = Vec3::new(x - ORIGIN[0], z, ORIGIN[1] - y);
        let mut player = collision.standing_at(point, z + 2.0).context(
            "the spawn point is not a standing position: is there solid ground under world.spawn?",
        )?;
        let start = player.feet.y;
        // The testbed checks a walk up its ramp; a pack only checks that the
        // player can stand and walk for a few seconds without falling out.
        let walk = if testbed { -Vec3::Z * 4.0 } else { Vec3::ZERO };
        for frame in 0..600 {
            player.step(collision, walk, frame == 300, 1.0 / 60.0);
            anyhow::ensure!(
                player.feet.is_finite() && player.feet.y > start - 50.0,
                "the player fell out of the world"
            );
        }
        anyhow::ensure!(
            !testbed || player.feet.y > z + 3.0,
            "testbed walk did not reach the platform: {:?}",
            player.feet
        );
        println!(
            "{}: {} triangles, {} collision triangles, {} textures; stood at height {start:.1}, ended at {:.1} after 600 steps; {:.3}s, no game files read",
            world.name(),
            scene.triangles,
            collision.triangle_count(),
            scene.textures.len(),
            player.feet.y,
            started.elapsed().as_secs_f32()
        );
        if let sa_scene::content::ContentSource::Pack(folder) = &source {
            probe_pack_actors(folder, collision, player.feet)?;
        }
        return Ok(());
    }
    // Build Mode: `--build <pack id | folder | new:Name>` (no value: a new world).
    let build_folder = match args.iter().position(|a| a == "--build") {
        Some(at) => {
            let value = args
                .get(at + 1)
                .filter(|v| !v.starts_with("--"))
                .cloned()
                .unwrap_or_else(|| "new:My World".into());
            match build_mode::resolve_project(&value) {
                Ok(folder) => Some(folder),
                Err(error) => {
                    runtime_log::line(format!("Build Mode: {error:#}"));
                    return Err(error);
                }
            }
        }
        None => None,
    };
    // SARE Testbed and content packs need no San Andreas installation at all.
    let wants_pack = args
        .windows(2)
        .any(|w| w[0] == "--content" && w[1] != "original");
    let standalone_source = if let Some(folder) = &build_folder {
        Some(sa_scene::content::ContentSource::Pack(folder.clone()))
    } else if wants_pack {
        Some(sa_scene::content::ContentSource::from_args(&args, None)?)
    } else {
        None
    };
    let mut pack_id = None;
    if let Some(sa_scene::content::ContentSource::Pack(folder)) = &standalone_source {
        let absolute = std::fs::canonicalize(folder).unwrap_or_else(|_| folder.clone());
        runtime_log::line(format!("Content pack folder: {}", absolute.display()));
        match sa_scene::content_pack::Manifest::read(folder) {
            Ok(m) => {
                runtime_log::line(format!(
                    "Content pack: {} {} (id {}), world {}",
                    m.name,
                    m.version,
                    m.id,
                    m.world
                        .scene
                        .as_deref()
                        .unwrap_or("none, Build Mode layout only")
                ));
                pack_id = Some(m.id);
            }
            Err(error) => runtime_log::line(format!("Content pack manifest: {error:#}")),
        }
    }
    // Build Mode loads only the pack's own scene; it draws placed objects itself.
    let opened = match (&build_folder, &standalone_source) {
        (Some(folder), _) => sa_scene::content_pack::PackWorld::open_base(folder)
            .map(|w| Some(Box::new(w) as Box<dyn sa_scene::content::WorldSource + Send>)),
        (None, source) => source.as_ref().map(|s| s.open()).transpose(),
    };
    let mut standalone_world = match opened {
        Ok(world) => world,
        Err(error) => {
            runtime_log::line(format!("World FAILED to load: {error:#}"));
            return Err(error);
        }
    };
    let testbed = standalone_world.is_some();
    // A pack's characters and vehicles replace the stand-in runner and kart.
    let mut pack_assets = match &standalone_source {
        Some(sa_scene::content::ContentSource::Pack(folder)) => {
            pack_actors::PackAssets::load(folder)
        }
        // SARE Testbed gets the default character too.
        Some(sa_scene::content::ContentSource::Testbed) => pack_actors::PackAssets::testbed(),
        _ => pack_actors::PackAssets::default(),
    };
    let mut pack_vehicles = std::mem::take(&mut pack_assets.vehicles);
    let pack_seats: std::collections::HashMap<String, Vec3> = pack_vehicles
        .iter()
        .map(|(spec, _)| (spec.name.clone(), spec.seat_model_space()))
        .collect();
    let pack_car_models: std::collections::HashMap<String, String> = pack_vehicles
        .iter()
        .map(|(spec, _)| (spec.name.clone(), spec.model.clone()))
        .collect();
    let (first_pack_name, first_pack_scene) = if pack_vehicles.is_empty() {
        (None, None)
    } else {
        let (spec, scene) = pack_vehicles.remove(0);
        (Some(spec.name), Some(scene))
    };
    if testbed {
        println!(
            "Content pack: {} vehicles, characters {}",
            pack_car_models.len(),
            if pack_assets.characters.is_some() {
                "loaded"
            } else {
                "none"
            }
        );
    }
    if let Some(world) = &standalone_world {
        eprintln!(
            "Starting {}: SARE content, no game files are read",
            world.name()
        );
    }
    // Without an explicit folder, use GTA_SA_DIR or a detected installation
    // instead of one developer's drive layout. The testbed points at a folder
    // that never exists, so optional original-data loaders fall back cleanly.
    let game = if testbed {
        std::env::temp_dir().join("sare-testbed-has-no-game-files")
    } else {
        find_game_dir(&args)?
    };
    if args.iter().any(|arg| arg == "--probe-audio") {
        let archive = sa_audio::archive::SfxArchive::open(&game)?;
        let mut count = 0;
        let mut samples = 0usize;
        for bank in 0..archive.bank_count().min(144) {
            let sounds = archive
                .read_bank(bank)
                .with_context(|| format!("SFX bank {bank}"))?;
            count += sounds.len();
            samples += sounds
                .iter()
                .map(|sound| sound.samples.len())
                .sum::<usize>();
        }
        sa_audio::FrontendSounds::load(&game)?;
        sa_audio::gameplay::GameplaySounds::load(&game)?;
        println!("Original SFX probe passed: {} indexed banks; {count} sounds / {samples} PCM samples checked in banks 0..143; three stereo menu cues loaded", archive.bank_count());
        return Ok(());
    }
    if let Some(pair) = args.windows(2).find(|w| w[0] == "--inspect-cutscene") {
        println!("{:#?}", sa_script::inspect_cutscene(&game, &pair[1])?);
        return Ok(());
    }
    if args.iter().any(|a| a == "--probe-interiors") {
        let mut loader = sa_scene::WorldLoader::open(&game)?;
        println!(
            "Indexed {} exterior and {} interior placements",
            loader.placement_count(),
            loader.interior_placement_count()
        );
        for (name, id, position) in [
            ("CJ house", 3, [2496.05, -1692.93, 1013.75]),
            ("Sweet house", 1, [2526.46, -1679.09, 1014.5]),
            ("Madd Dogg mansion", 5, [1263.08, -785.309, 1090.96]),
        ] {
            let started = Instant::now();
            let scene = loader
                .load_interior([position[0], position[1]], ORIGIN, 50.0, id)
                .with_context(|| name)?;
            anyhow::ensure!(scene.water.is_none(), "exterior water leaked into {name}");
            let world = scene
                .collision
                .as_ref()
                .context("interior collision missing")?;
            let point = Vec3::new(
                position[0] - ORIGIN[0],
                position[2],
                ORIGIN[1] - position[1],
            );
            let mut player = world
                .standing_at(point, position[2] + 1.0)
                .with_context(|| format!("{name} entrance has no safe standing position"))?;
            let start = player.feet;
            for frame in 0..600 {
                let direction = match (frame / 150) % 4 {
                    0 => Vec3::X,
                    1 => Vec3::Z,
                    2 => -Vec3::X,
                    _ => -Vec3::Z,
                };
                player.step_in_room(world, direction * 4.5, frame == 100, 1.0 / 60.0);
                anyhow::ensure!(
                    player.feet.is_finite() && player.feet.y > start.y - 2.0,
                    "{name} movement fell through the floor"
                );
            }
            anyhow::ensure!(player.grounded, "{name} player did not land");
            println!("{name}: {} placements, {} triangles, {} collision triangles; entrance floor {:.3}; 600 walking/jump steps passed in {:.2}s", scene.placements, scene.triangles, world.triangle_count(), start.y, started.elapsed().as_secs_f32());
        }
        return Ok(());
    }
    if args.iter().any(|a| a == "--probe-world") {
        let mut loader = sa_scene::WorldLoader::open(&game)?;
        println!("Indexed {} exterior placements", loader.placement_count());
        for (name, center) in [
            ("Grove Street", ORIGIN),
            ("Los Santos centre", [1480.0, -1730.0]),
            ("Santa Maria beach", [350.0, -1800.0]),
            ("LS airport", [1700.0, -2450.0]),
            ("Countryside", [200.0, -500.0]),
            ("San Fierro", [-2000.0, 300.0]),
            ("Las Venturas", [2000.0, 1500.0]),
            ("Desert", [-500.0, 1900.0]),
            ("Mount Chiliad", [-2300.0, -1600.0]),
        ] {
            let started = Instant::now();
            let mut scene = loader.load(center, ORIGIN, RADIUS).with_context(|| name)?;
            let collision = scene.collision.as_ref().unwrap();
            let mut grounded = 0;
            for x in -4..=4 {
                for z in -4..=4 {
                    let point = Vec3::new(
                        center[0] - ORIGIN[0] + x as f32 * 50.0,
                        1000.0,
                        ORIGIN[1] - center[1] + z as f32 * 50.0,
                    );
                    if collision.ground_below(point, 1000.0).is_some() {
                        grounded += 1;
                    }
                }
            }
            println!("{name}: {} placements, {} triangles, {} textures, {} collision triangles, ground {grounded}/81, {:.2}s", scene.placements, scene.triangles, scene.textures.len(), collision.triangle_count(), started.elapsed().as_secs_f32());
            for batch in &mut scene.batches {
                batch.alpha = false;
            }
            let all = CollisionWorld::from_batches(&scene.batches);
            let mut total = 0;
            for x in -4..=4 {
                for z in -4..=4 {
                    let point = Vec3::new(
                        center[0] - ORIGIN[0] + x as f32 * 50.0,
                        1000.0,
                        ORIGIN[1] - center[1] + z as f32 * 50.0,
                    );
                    if all.ground_below(point, 1000.0).is_some() {
                        total += 1;
                    }
                }
            }
            println!("Including alpha geometry ground {total}/81");
        }
        return Ok(());
    }
    let first_model = args.iter().any(|a| a == "--first-model");
    let cuttest = args.iter().any(|a| a == "--cuttest");
    let prologue = args.iter().any(|a| a == "--prologue");
    let probe = args.iter().any(|a| a == "--probe");
    let smoke_save = args.iter().any(|arg| arg == "--smoke-save");
    let save_override = args.windows(2).find(|pair| pair[0] == "--save-file");
    anyhow::ensure!(
        !smoke_save || save_override.is_some(),
        "--smoke-save requires an isolated --save-file path"
    );
    anyhow::ensure!(
        !smoke_save
            || (!first_model
                && !cuttest
                && !prologue
                && !args.iter().any(|arg| arg == "--no-save"
                    || arg.starts_with("--probe")
                    || arg.starts_with("--inspect")
                    || arg == "--host"
                    || arg == "--join"
                    || arg == "--relay-host"
                    || arg == "--join-code"
                    || (arg.starts_with("--smoke") && arg != "--smoke-save"))),
        "Save smoke must run in isolated offline free roam"
    );
    // The testbed never reads or overwrites the free-roam checkpoint.
    let progress_path = if !first_model
        && !cuttest
        && !prologue
        && !testbed
        && !args.iter().any(|arg| {
            arg == "--no-save" || arg.starts_with("--probe") || arg.starts_with("--inspect")
        })
        && (smoke_save || !args.iter().any(|arg| arg.starts_with("--smoke")))
    {
        Some(if let Some(pair) = save_override {
            std::env::current_dir()?.join(&pair[1])
        } else {
            settings::Settings::path().with_file_name("progress.json")
        })
    } else {
        None
    };
    let mut initial_progress =
        progress_path
            .as_ref()
            .and_then(|path| match progress::Save::load(path) {
                Ok(save) => save,
                Err(error) => {
                    eprintln!("Ignoring invalid free-roam checkpoint: {error:#}");
                    None
                }
            });
    let mut loader = if !first_model && !cuttest && !prologue && !testbed {
        Some(sa_scene::WorldLoader::open(&game)?)
    } else {
        None
    };
    let world_name = standalone_world
        .as_ref()
        .map(|w| w.name().to_owned())
        .unwrap_or_default();
    // The testbed's own start point is its centre; packs choose theirs.
    let spawn_eye = match (&standalone_source, &standalone_world) {
        (Some(sa_scene::content::ContentSource::Pack(_)), Some(world)) => world
            .spawn()
            .map(|[x, y, z]| Vec3::new(x - ORIGIN[0], z + 2.0, ORIGIN[1] - y)),
        _ => None,
    };
    // Big pack worlds stream around the player: load where they start.
    let first_region = spawn_eye.map_or(ORIGIN, |eye| [ORIGIN[0] + eye.x, ORIGIN[1] - eye.z]);
    let mut testbed_world = standalone_world.take();
    if let Some(loader) = &mut loader {
        if !args.iter().any(|a| a == "--no-mods") {
            let directory = args
                .windows(2)
                .find(|w| w[0] == "--mods-dir")
                .map(|w| PathBuf::from(&w[1]))
                .unwrap_or_else(|| PathBuf::from("mods"));
            loader.enable_mods(&directory)?;
        }
    }
    let mut scene = if prologue {
        sa_scene::load_prologue(&game)?
    } else if cuttest {
        sa_scene::load_cuttest(&game)?
    } else if first_model {
        sa_scene::load_first_model(&game)?
    } else if let Some(world) = testbed_world.as_mut() {
        world.load(first_region, ORIGIN, RADIUS)?
    } else {
        loader.as_mut().unwrap().load(
            if args.iter().any(|a| a == "--smoke-neon") {
                [2000.0, 2300.0]
            } else {
                initial_progress
                    .as_ref()
                    .map_or(ORIGIN, progress::Save::center)
            },
            ORIGIN,
            RADIUS,
        )?
    };
    if initial_progress.as_ref().is_some_and(|save| {
        scene
            .collision
            .as_ref()
            .and_then(|world| save.player(world))
            .is_none()
    }) {
        eprintln!(
            "Saved location has no safe support in the current map; starting at Grove Street"
        );
        initial_progress = None;
        scene = loader
            .as_mut()
            .context("checkpoint world missing")?
            .load(ORIGIN, ORIGIN, RADIUS)?;
    }
    let world_summary = format!(
        "{} placements, {} triangles, {} texture batches, {} textures",
        scene.placements,
        scene.triangles,
        scene.batches.len(),
        scene.textures.len()
    );
    if testbed {
        runtime_log::line(format!("World loaded: {world_summary}"));
    } else {
        println!("{world_summary}");
    }
    if args.iter().any(|a| a == "--probe-water") {
        let coast = loader
            .as_mut()
            .context("water probe requires world loader")?
            .load([100.0, -2100.0], ORIGIN, RADIUS)?;
        let world = coast
            .collision
            .as_ref()
            .context("coastal collision missing")?;
        let water = coast.water.as_ref().context("coastal water missing")?;
        let mut player = Player {
            feet: Vec3::new(100.0 - ORIGIN[0], -3.0, ORIGIN[1] + 2100.0),
            vertical_speed: -5.0,
            grounded: false,
        };
        for _ in 0..600 {
            player.step_in_water(world, water, ORIGIN, Vec3::X * 4.5, false, 1.0 / 60.0);
        }
        let level = water
            .level_at([ORIGIN[0] + player.feet.x, ORIGIN[1] - player.feet.z])
            .context("left coastal water")?;
        anyhow::ensure!(
            (player.feet.y - (level - 1.2)).abs() < 0.01 && !player.grounded,
            "coastal float test failed"
        );
        println!(
            "Original coastal water passed: 600 physics steps, level {level}, eye {:?}",
            player.eye()
        );
        return Ok(());
    }
    if args.iter().any(|a| a == "--probe-walk") {
        let world = scene
            .collision
            .as_ref()
            .context("walking probe requires world collision")?;
        for (name, direction) in [
            ("west", -Vec3::X),
            ("east", Vec3::X),
            ("north", -Vec3::Z),
            ("south", Vec3::Z),
        ] {
            let mut player = Player::spawn(world, Vec3::new(-10.0, 15.5, -5.0));
            let start = player.feet;
            let mut grounded = 0;
            for _ in 0..1200 {
                player.step(world, direction * 4.5, false, 1.0 / 60.0);
                anyhow::ensure!(
                    player.feet.is_finite() && player.feet.y > -100.0,
                    "walking probe fell out of world heading {name}"
                );
                grounded += usize::from(player.grounded);
            }
            println!(
                "Walking {name}: {:.1}m displacement, ground {grounded}/1200 frames, feet {:?}",
                (player.feet - start).length(),
                player.feet
            );
        }
        return Ok(());
    }
    if args.iter().any(|a| a == "--probe-curbs-ramps") {
        let mut totals = SurfaceProbeResult::default();
        for (name, center) in DESTINATIONS {
            let region_scene;
            let probe_scene = if center == ORIGIN {
                &scene
            } else {
                region_scene = loader
                    .as_mut()
                    .context("curb and ramp probe requires world loader")?
                    .load(center, center, RADIUS)?;
                &region_scene
            };
            let world = probe_scene
                .collision
                .as_ref()
                .with_context(|| format!("{name} collision missing"))?;
            let result = probe_curbs_and_ramps(world, center, name)?;
            totals.curb_runs += result.curb_runs;
            totals.curb_failures += result.curb_failures;
            totals.curb_skips += result.curb_skips;
            totals.ramp_runs += result.ramp_runs;
            totals.ramp_failures += result.ramp_failures;
            totals.ramp_skips += result.ramp_skips;
        }
        println!(
            "All areas: curb crossings {}/{} passed, {} ineligible starts skipped; ramp traversals {}/{} passed, {} skipped",
            totals.curb_runs - totals.curb_failures,
            totals.curb_runs,
            totals.curb_skips,
            totals.ramp_runs - totals.ramp_failures,
            totals.ramp_runs,
            totals.ramp_skips
        );
        anyhow::ensure!(
            totals.curb_runs > 0 && totals.ramp_runs > 0,
            "surface scan found no curb or ramp samples to test"
        );
        anyhow::ensure!(
            totals.curb_failures == 0 && totals.ramp_failures == 0,
            "surface probe found {} blocked curb and {} blocked ramp traversals",
            totals.curb_failures,
            totals.ramp_failures
        );
        return Ok(());
    }
    if probe {
        if let Some(animation) = &scene.animation {
            println!(
                "{} animated batches; scene height offset {:.2}",
                scene.batches.iter().filter(|batch| batch.animated).count(),
                animation.height_offset
            );
        }
        if let Some(collision) = &scene.collision {
            println!(
                "{} collision triangles; ground at Grove spawn: {:?}",
                collision.triangle_count(),
                collision.ground_below(Vec3::new(-10.0, 15.5, -5.0), 15.4)
            );
        }
        return Ok(());
    }
    let mod_names = loader
        .as_ref()
        .map(|l| l.mod_names().to_vec())
        .unwrap_or_default();
    let map_spawns = loader
        .as_ref()
        .map(|l| l.map_spawns().to_vec())
        .unwrap_or_default();
    let map_pickups = loader
        .as_ref()
        .map(|l| l.map_pickups().to_vec())
        .unwrap_or_default();
    let event_loop = EventLoop::new()?;
    event_loop.set_control_flow(ControlFlow::Poll);
    let mut app = App {
        initial_progress,
        progress_path,
        smoke_save,
        smoke_audio: args.iter().any(|arg| arg == "--smoke-audio"),
        frontend_sounds: match sa_audio::FrontendSounds::load(&game) {
            _ if testbed => None,
            Ok(sounds) => {
                eprintln!("Original San Andreas frontend sounds loaded");
                Some(sounds)
            }
            Err(error) => {
                eprintln!("Original frontend sounds unavailable: {error:#}");
                None
            }
        },
        ped: if let Some(world_loader) = loader.as_mut() {
            match world_loader
                .take_custom_player(&game)
                .and_then(|custom| match custom {
                    Some(ped) => Ok(ped),
                    None => sa_scene::ped::Ped::load(&game),
                }) {
                Ok(ped) => Some(ped),
                Err(error) => {
                    eprintln!("Ped unavailable: {error:#}");
                    None
                }
            }
        } else {
            None
        },
        car_scene: if let Some(world_loader) = loader.as_mut() {
            match world_loader
                .take_custom_car()
                .map(Ok)
                .unwrap_or_else(|| world_loader.load_original_car(&game, "taxi"))
            {
                Ok(scene) => Some(scene),
                Err(error) => {
                    eprintln!("Car mesh unavailable: {error:#}");
                    None
                }
            }
        } else if testbed {
            Some(first_pack_scene.unwrap_or_else(sa_scene::testbed::placeholder_car))
        } else {
            None
        },
        initial_models: if testbed {
            (
                first_pack_name
                    .clone()
                    .unwrap_or_else(|| "SARE Kart".into()),
                "SARE Runner".into(),
            )
        } else {
            loader.as_ref().map(|l| l.model_names()).unwrap_or_default()
        },
        offline_car_handling: None,
        car_catalog: {
            let mut catalog = loader
                .as_mut()
                .map(|l| l.take_car_catalog())
                .unwrap_or_default();
            if let Some(world_loader) = loader.as_ref() {
                for (name, model) in world_loader.additional_original_car_models() {
                    match world_loader.load_original_car(&game, model) {
                        Ok(scene) => catalog.push((name.into(), scene)),
                        Err(e) => eprintln!("Vehicle {model} unavailable: {e:#}"),
                    }
                }
            }
            catalog.extend(
                pack_vehicles
                    .into_iter()
                    .map(|(spec, scene)| (spec.name, scene)),
            );
            if first_pack_name.is_some() {
                catalog.push(("SARE Kart".into(), sa_scene::testbed::placeholder_car()));
            }
            catalog
        },
        pack_characters: pack_assets.characters.take(),
        pack_seats,
        pack_car_models,
        ped_catalog: {
            let mut catalog = loader
                .as_mut()
                .map(|l| l.take_ped_catalog(&game))
                .transpose()?
                .unwrap_or_default();
            if let Some(world_loader) = loader.as_ref() {
                for (name, model) in world_loader.additional_original_ped_models() {
                    match sa_scene::ped::Ped::load_model(&game, model) {
                        Ok(ped) => catalog.push((name.into(), ped)),
                        Err(e) => eprintln!("Ped {model} unavailable: {e:#}"),
                    }
                }
            }
            catalog
        },
        scene: Some(scene),
        state: None,
        first_model,
        streamer: loader
            .map(|loader| Streamer::new(Box::new(loader)))
            .or_else(|| testbed_world.map(Streamer::new)),
        standalone: testbed,
        pack_id,
        world_name,
        spawn_eye: spawn_eye.filter(|_| build_folder.is_none()),
        first_region,
        pack_radar: match &standalone_source {
            Some(sa_scene::content::ContentSource::Pack(folder)) => {
                match sa_scene::content_pack::load_radar(folder) {
                    Ok(tiles) => tiles.unwrap_or_default(),
                    Err(error) => {
                        runtime_log::line(format!("Map image unavailable: {error:#}"));
                        Vec::new()
                    }
                }
            }
            _ => Vec::new(),
        },
        pack_layout: match (&standalone_source, &build_folder) {
            (Some(sa_scene::content::ContentSource::Pack(folder)), None) => {
                play_logic::load_pack(folder).map(|layout| (folder.clone(), layout))
            }
            _ => None,
        },
        build_folder,
        music_folder: match &standalone_source {
            Some(sa_scene::content::ContentSource::Pack(folder)) => Some(folder.join("music")),
            _ => None,
        },
        smoke: args.iter().any(|a| {
            a == "--smoke-save"
                || a == "--smoke-tour"
                || a == "--smoke-menus"
                || a == "--smoke-spawner"
                || a == "--smoke-graphics"
                || a == "--smoke-stream"
                || a == "--smoke-car"
                || a == "--smoke-signs"
                || a == "--smoke-culling"
                || a.starts_with("--smoke-view")
                || a == "--smoke-neon"
                || a == "--smoke-network"
                || a == "--smoke-appearance"
                || a == "--smoke-ped"
                || a == "--smoke-wardrobe"
                || a == "--smoke-interiors"
        }),
        smoke_region: 0,
        smoke_frames: 0,
        smoke_started: Instant::now(),
        capture_dir: args
            .windows(2)
            .find(|w| w[0] == "--capture-dir")
            .map(|w| PathBuf::from(&w[1])),
        failure: None,
        mod_names,
        map_spawns,
        map_pickups,
        game_dir: game,
        test_tone: sa_audio::SoundEffect::tone(660.0, 0.18, 48_000).ok(),
        smoke_spawner: args.iter().any(|a| a == "--smoke-spawner"),
        smoke_menus: args
            .iter()
            .any(|a| a == "--smoke-menus" || a == "--smoke-spawner"),
        smoke_graphics: args.iter().any(|a| a == "--smoke-graphics"),
        smoke_stream: args.iter().any(|a| a == "--smoke-stream"),
        smoke_car: args.iter().any(|a| a == "--smoke-car"),
        smoke_idle_car: args.iter().any(|a| a == "--smoke-idle-car"),
        idle_car_start: None,
        smoke_signs: args.iter().any(|a| {
            a == "--smoke-signs" || a == "--smoke-culling" || a.starts_with("--smoke-view")
        }),
        smoke_views: smoke_views(&args),
        measure: measure::Plan::from_args(&args),
        tally: Default::default(),
        smoke_view: args
            .windows(2)
            .find(|pair| pair[0] == "--smoke-view")
            .map(|pair| {
                let v: Vec<f32> = pair[1]
                    .split(',')
                    .map(|n| n.trim().parse().expect("--smoke-view needs six numbers"))
                    .collect();
                assert_eq!(v.len(), 6, "--smoke-view needs six numbers");
                let world = |x: f32, y: f32, z: f32| Vec3::new(x - ORIGIN[0], z, ORIGIN[1] - y);
                (world(v[0], v[1], v[2]), world(v[3], v[4], v[5]))
            }),
        smoke_neon: args.iter().any(|a| a == "--smoke-neon"),
        smoke_network: args
            .iter()
            .any(|a| a == "--smoke-network" || a == "--smoke-appearance"),
        network_saw_ped: false,
        network_saw_walk: false,
        network_saw_car_motion: false,
        network_saw_car: false,
        network_captured: false,
        network_restored: false,
        network_exited: false,
        network_saw_parked: false,
        network_parked_captured: false,
        network_far_sent: false,
        network_saw_parked_alone: false,
        smoke_appearance: args.iter().any(|a| a == "--smoke-appearance"),
        smoke_passenger: args.iter().any(|a| a == "--smoke-passenger"),
        passenger_stage: 0,
        passenger_moved: false,
        passenger_start: Vec3::ZERO,
        appearance_stage: 0,
        appearance_saw_ped: false,
        appearance_saw_car: false,
        appearance_saw_clothes: false,
        appearance_captured: false,
        network_players_seen: 0,
        smoke_ped: args
            .iter()
            .any(|a| a == "--smoke-ped" || a == "--smoke-wardrobe"),
        smoke_wardrobe: args.iter().any(|a| a == "--smoke-wardrobe"),
        smoke_interiors: args.iter().any(|a| a == "--smoke-interiors"),
        smoke_build: args.iter().any(|a| a == "--smoke-build"),
        trailer: trailer::Director::from_args(&args)?,
        trailer_size: trailer::window_size(&args)?,
        car_start: Vec3::ZERO,
        smoke_returning: false,
        smoke_center: ORIGIN,
        gilrs: None,
        gamepad_id: None,
        previous_gamepad: controller::Input::default(),
        last_gamepad_poll: Instant::now(),
    };
    event_loop.run_app(&mut app)?;
    if let Some(error) = app.failure {
        anyhow::bail!(error);
    }
    if let Some(state) = &app.state {
        // Windows would show the old window beside the new one: it is only
        // destroyed by the event loop, which has ended.
        state.window.set_visible(false);
    }
    let restart = app.state.as_mut().and_then(|s| s.build_restart.take());
    let pack_restart = app.state.as_mut().and_then(|s| s.pack_restart.take());
    if let Some(next) = pack_restart {
        drop(app);
        drop(_runtime_guard);
        run_again(&next)?;
    } else if let Some(folder) = restart {
        drop(app);
        // Let the new SARE take the one-game lock.
        drop(_runtime_guard);
        build_mode::restart_on(&args, &folder)?;
    }
    Ok(())
}

/// Run SARE again with other arguments, in another world, and end the way
/// it ends. This process waits, so SARE Client knows that the game is still
/// running, does not update under it and sees when it crashes.
fn run_again(args: &[String]) -> Result<()> {
    let exe = std::env::current_exe().context("finding SARE to restart it")?;
    let status = std::process::Command::new(exe)
        .args(args)
        .status()
        .context("starting SARE again in the other world")?;
    if !status.success() {
        std::process::exit(status.code().unwrap_or(1));
    }
    Ok(())
}

#[cfg(test)]
mod wetness_tests {
    #[test]
    fn ground_soaks_quickly_and_dries_slowly() {
        let mut wet = 0.0;
        for _ in 0..41 {
            wet = super::dampen(wet, 1.0, 0.1);
        }
        assert_eq!(wet, 1.0, "about four seconds of full rain soak the ground");
        for _ in 0..600 {
            wet = super::dampen(wet, 0.0, 0.1);
        }
        assert!(wet > 0.4, "one dry minute leaves puddles, got {wet}");
        wet = super::dampen(wet, 0.0, 120.0);
        assert_eq!(wet, 0.0);
        assert_eq!(super::dampen(0.2, 0.5, 0.0), 0.2);
    }
}

#[cfg(test)]
mod shader_tests {
    #[test]
    fn scene_shaders_validate() {
        for (name, source) in [
            ("shader.wgsl", include_str!("shader.wgsl")),
            ("postprocess.wgsl", include_str!("postprocess.wgsl")),
            ("temporal.wgsl", include_str!("temporal.wgsl")),
        ] {
            let module = naga::front::wgsl::parse_str(source)
                .unwrap_or_else(|e| panic!("{name}: {}", e.emit_to_string(source)));
            naga::valid::Validator::new(
                naga::valid::ValidationFlags::all(),
                naga::valid::Capabilities::empty(),
            )
            .validate(&module)
            .unwrap_or_else(|e| panic!("{name}: {e:?}"));
        }
    }
}
