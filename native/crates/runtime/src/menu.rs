//! Native menus over the live world. Artwork is geometry; the title font is OFL.
use crate::{
    settings::{Settings, VoiceChat},
    streaming::{DESTINATIONS, INTERIORS},
};
use egui::{Color32, FontId, Pos2, Rect, RichText, Sense, Vec2};

use crate::ui_theme::{self, ACCENT as GOLD, MUTED, TEXT as WHITE};
#[path = "menu/front.rs"]
mod front;
#[path = "menu/hud.rs"]
mod hud;
#[path = "menu/look.rs"]
pub(crate) mod look;
#[path = "menu/map.rs"]
mod map;
#[path = "menu/pages.rs"]
mod pages;
#[path = "menu/pause_tabs.rs"]
mod pause_tabs;
#[path = "menu/settings_page.rs"]
mod settings_page;

/// A piece of the map image and the world rectangle it covers (SA x, y).
#[derive(Clone, Copy)]
pub struct RadarTile {
    pub min: [f32; 2],
    pub max: [f32; 2],
    pub texture: egui::TextureId,
}

/// A script blip as the radar and map draw it (SA world x, y).
#[derive(Clone, Debug, PartialEq)]
pub struct MapBlip {
    pub position: [f32; 2],
    pub color: Color32,
    pub label: Option<String>,
    pub route: bool,
    pub short_range: bool,
    /// Metres; above 0 it is an area, drawn as a circle under the dots.
    pub radius: f32,
}
/// Script blips and the GPS line, set each frame before `Menu::draw`.
#[derive(Default)]
pub struct MapOverlay {
    pub blips: Vec<MapBlip>,
    /// From the player to the route blip; empty without one.
    pub route: Vec<[f32; 2]>,
    pub route_color: Color32,
}
/// FiveM blip colour indices (`SetBlipColour`); unknown ones are white.
pub fn blip_color(index: i64) -> Color32 {
    match index {
        1 | 6 | 59 => Color32::from_rgb(224, 50, 50),
        2 | 25 | 69 => Color32::from_rgb(114, 204, 114),
        3 | 26 | 38 => Color32::from_rgb(93, 182, 229),
        5 | 46 | 66 => Color32::from_rgb(240, 200, 80),
        7 | 27 | 83 => Color32::from_rgb(171, 104, 220),
        8 | 48 => Color32::from_rgb(240, 120, 190),
        17 | 47 | 81 => Color32::from_rgb(240, 145, 60),
        _ => Color32::from_rgb(240, 240, 240),
    }
}
/// Radar view radius in metres: wider the faster the car goes.
fn radar_range(car_speed: Option<f32>, zoom: f32) -> f32 {
    let metres = match car_speed {
        Some(speed) => 260.0 + speed.abs().min(45.0) * 9.0,
        None => 180.0,
    };
    metres / zoom.max(0.1)
}
/// The parts of a polyline (screen points) inside `area`, cut into short
/// pieces so a line leaving the map stops at its edge.
fn clip_line(points: &[Pos2], area: Rect) -> Vec<[Pos2; 2]> {
    let mut pieces = Vec::new();
    for pair in points.windows(2) {
        let (a, b) = (pair[0], pair[1]);
        let steps = ((b - a).length() / 6.0).ceil().clamp(1.0, 400.0) as usize;
        for step in 0..steps {
            let from = a + (b - a) * (step as f32 / steps as f32);
            let to = a + (b - a) * ((step + 1) as f32 / steps as f32);
            if area.contains(from) && area.contains(to) {
                pieces.push([from, to]);
            }
        }
    }
    pieces
}
/// HUD text with a black outline, readable without a panel behind it.
fn outlined_text(ui: &mut egui::Ui, text: &str, font: FontId, color: Color32) {
    let galley = ui
        .painter()
        .layout_no_wrap(text.into(), font, Color32::PLACEHOLDER);
    let (rect, _) = ui.allocate_exact_size(galley.size() + Vec2::splat(4.0), Sense::hover());
    let at = rect.min + Vec2::splat(2.0);
    let outline = Color32::from_black_alpha(color.a());
    for offset in [
        [-2.0, 0.0],
        [2.0, 0.0],
        [0.0, -2.0],
        [0.0, 2.0],
        [-1.5, -1.5],
        [1.5, 1.5],
        [-1.5, 1.5],
        [1.5, -1.5],
    ] {
        ui.painter().galley_with_override_text_color(
            at + Vec2::from(offset),
            galley.clone(),
            outline,
        );
    }
    ui.painter()
        .galley_with_override_text_color(at, galley, color);
}
/// Keeps the parts of a polyline inside a circle.
fn clip_line_circle(points: &[Pos2], centre: Pos2, radius: f32) -> Vec<[Pos2; 2]> {
    let mut pieces = Vec::new();
    for pair in points.windows(2) {
        let (a, d) = (pair[0] - centre, pair[1] - pair[0]);
        // Solve |a + t d| = radius for the entry and exit parameters.
        let (qa, qb, qc) = (d.dot(d), 2.0 * a.dot(d), a.dot(a) - radius * radius);
        if qa < 1e-6 {
            continue;
        }
        let disc = qb * qb - 4.0 * qa * qc;
        if disc <= 0.0 {
            continue;
        }
        let root = disc.sqrt();
        let t0 = ((-qb - root) / (2.0 * qa)).max(0.0);
        let t1 = ((-qb + root) / (2.0 * qa)).min(1.0);
        if t0 < t1 {
            pieces.push([pair[0] + d * t0, pair[0] + d * t1]);
        }
    }
    pieces
}
/// The classic circular radar's size in the bottom-left corner.
fn minimap_size(screen: Rect) -> Vec2 {
    Vec2::splat((screen.height() * 0.22).clamp(140.0, 230.0))
}
/// Where the minimap is, and whether it is round.
fn minimap_place(screen: Rect, script: Option<sa_lua::client::Minimap>) -> (Rect, bool) {
    let Some([x, y, wide, high]) = script.and_then(|s| s.place) else {
        let at = screen.left_bottom() + Vec2::new(28.0, -64.0);
        let size = minimap_size(screen);
        let rect = Rect::from_min_size(at - Vec2::new(0.0, size.y), size);
        return (rect, script.is_none_or(|s| s.round));
    };
    // A wider screen has room at both sides of the 16:9 that is measured in,
    // and a margin all around.
    let width = screen.width().min(screen.height() * 16.0 / 9.0);
    let left = screen.center().x - width / 2.0 + (x + 0.013) * width;
    let bottom = screen.bottom() + (y - 0.016) * screen.height();
    let size = Vec2::new(wide * width, high * screen.height()).min(screen.size());
    let mut rect = Rect::from_min_size(Pos2::new(left, bottom - size.y), size);
    let round = script.is_some_and(|s| s.round);
    if round {
        rect = Rect::from_center_size(rect.center(), Vec2::splat(size.min_elem() * 0.89));
    }
    let low = rect.min.min(screen.max - rect.size()).max(screen.min);
    (Rect::from_min_size(low, rect.size()), round)
}
/// An outlined line: a dark outline under the colour.
fn route_line(painter: &egui::Painter, pieces: &[[Pos2; 2]], color: Color32, width: f32) {
    // Pieces that touch are one line, so that no seams show between them.
    let mut lines: Vec<Vec<Pos2>> = Vec::new();
    for &[from, to] in pieces {
        match lines.last_mut() {
            Some(line) if line.last().is_some_and(|end| end.distance(from) < 0.01) => {
                if from.distance(to) > 0.01 {
                    line.push(to);
                }
            }
            _ => lines.push(vec![from, to]),
        }
    }
    for (width, color) in [
        (width + 2.5, Color32::from_black_alpha(200)),
        (width, color),
    ] {
        for line in &lines {
            painter.add(egui::Shape::line(
                line.clone(),
                egui::Stroke::new(width, color),
            ));
        }
    }
}
/// An area on the map: a see-through circle, inside `clip` (convex).
fn blip_area(painter: &egui::Painter, at: Pos2, size: f32, color: Color32, clip: &[Pos2]) {
    let circle = (0..48).map(|i| {
        let turn = Vec2::angled(i as f32 * std::f32::consts::TAU / 48.0);
        (at + turn * size, Pos2::ZERO)
    });
    let shape = clip_radar_polygon(circle.collect(), clip);
    if shape.len() > 2 {
        painter.add(egui::Shape::convex_polygon(
            shape.into_iter().map(|(at, _)| at).collect(),
            color.gamma_multiply(0.35),
            egui::Stroke::NONE,
        ));
    }
}
/// A blip: a coloured dot with a dark ring.
fn blip_dot(painter: &egui::Painter, at: Pos2, size: f32, color: Color32) {
    painter.circle_filled(at, size + 1.5, Color32::from_black_alpha(230));
    painter.circle_filled(at, size, color);
}
/// The waypoint: a purple pin.
pub const WAYPOINT: Color32 = Color32::from_rgb(164, 76, 242);
fn waypoint_pin(painter: &egui::Painter, at: Pos2, size: f32) {
    painter.add(egui::Shape::convex_polygon(
        vec![
            at + Vec2::new(0.0, size * 0.2),
            at + Vec2::new(-size * 0.7, -size),
            at + Vec2::new(size * 0.7, -size),
        ],
        WAYPOINT,
        egui::Stroke::new(1.0, Color32::BLACK),
    ));
    blip_dot(
        painter,
        at + Vec2::new(0.0, -size * 1.15),
        size * 0.75,
        WAYPOINT,
    );
}
/// The player's arrow pointing along `direction` (screen space, unit).
fn player_arrow(painter: &egui::Painter, at: Pos2, direction: Vec2, size: f32) {
    let side = Vec2::new(-direction.y, direction.x);
    painter.add(egui::Shape::convex_polygon(
        vec![
            at + direction * size,
            at - direction * size * 0.7 + side * size * 0.75,
            at - direction * size * 0.35,
            at - direction * size * 0.7 - side * size * 0.75,
        ],
        WHITE,
        egui::Stroke::new(1.5, Color32::BLACK),
    ));
}

fn radar_offset(dx: f32, dy: f32, yaw: f32, scale: f32) -> Vec2 {
    let (sin_yaw, cos_yaw) = yaw.sin_cos();
    Vec2::new(
        (dx * cos_yaw - dy * sin_yaw) * scale,
        -(dx * sin_yaw + dy * cos_yaw) * scale,
    )
}

fn clip_radar_polygon(subject: Vec<(Pos2, Pos2)>, clip: &[Pos2]) -> Vec<(Pos2, Pos2)> {
    let mut output = subject;
    for edge_index in 0..clip.len() {
        let a = clip[edge_index];
        let b = clip[(edge_index + 1) % clip.len()];
        let edge = b - a;
        let input = std::mem::take(&mut output);
        if input.is_empty() {
            break;
        }
        let mut previous = *input.last().unwrap();
        let mut previous_distance = edge.x * (previous.0.y - a.y) - edge.y * (previous.0.x - a.x);
        for current in input {
            let current_distance = edge.x * (current.0.y - a.y) - edge.y * (current.0.x - a.x);
            if (current_distance >= 0.0) != (previous_distance >= 0.0) {
                let t = previous_distance / (previous_distance - current_distance);
                output.push((
                    previous.0 + (current.0 - previous.0) * t,
                    previous.1 + (current.1 - previous.1) * t,
                ));
            }
            if current_distance >= 0.0 {
                output.push(current);
            }
            previous = current;
            previous_distance = current_distance;
        }
    }
    output
}

fn add_radar_tile(
    painter: &egui::Painter,
    tile: RadarTile,
    rect: Rect,
    center: [f32; 2],
    yaw: f32,
    scale: f32,
    circle: &[Pos2],
) {
    let ([west, south], [east, north]) = (tile.min, tile.max);
    let world_corners = [(west, north), (east, north), (east, south), (west, south)];
    let uvs = [
        Pos2::new(0.0, 0.0),
        Pos2::new(1.0, 0.0),
        Pos2::new(1.0, 1.0),
        Pos2::new(0.0, 1.0),
    ];
    let subject = world_corners
        .into_iter()
        .zip(uvs)
        .map(|((x, y), uv)| {
            let offset = radar_offset(x - center[0], y - center[1], yaw, scale);
            (rect.center() + offset, uv)
        })
        .collect();
    let polygon = clip_radar_polygon(subject, circle);
    if polygon.len() < 3 {
        return;
    }
    let mut mesh = egui::Mesh::with_texture(tile.texture);
    for (position, uv) in polygon {
        mesh.vertices.push(egui::epaint::Vertex {
            pos: position,
            uv,
            color: Color32::WHITE,
        });
    }
    for index in 1..mesh.vertices.len() - 1 {
        mesh.indices.extend([0, index as u32, index as u32 + 1]);
    }
    painter.add(egui::Shape::mesh(mesh));
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Page {
    Main,
    Pause,
    Connecting,
    Map,
    Settings,
    Controls,
    Mods,
    Wardrobe,
    Interiors,
    Cars,
    Peds,
    Commands,
    Quit,
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Action {
    Play,
    Teleport(usize),
    /// Travel to a map point (SA x, y) in a content pack's world.
    TravelTo([f32; 2]),
    Interior(usize),
    Quit,
    Main,
    Clothing(usize, bool),
    Car(usize),
    Ped(usize),
    SpawnPed(usize),
    ClearPeds,
    Join,
}
#[derive(Clone, Copy, Debug, PartialEq, Default)]
enum SettingsTab {
    #[default]
    Display,
    Graphics,
    Gameplay,
    Interface,
    Audio,
}
impl SettingsTab {
    fn name(self) -> &'static str {
        match self {
            Self::Display => "Display",
            Self::Graphics => "Graphics",
            Self::Gameplay => "Gameplay",
            Self::Interface => "Interface",
            Self::Audio => "Audio",
        }
    }
    fn index(self) -> usize {
        match self {
            Self::Display => 0,
            Self::Graphics => 1,
            Self::Gameplay => 2,
            Self::Interface => 3,
            Self::Audio => 4,
        }
    }
}
/// What the screen says about voice chat.
#[derive(Clone, Debug, Default, PartialEq)]
pub(crate) struct VoiceHud {
    pub talking: bool,
    /// Names of the others who can be heard.
    pub others: Vec<String>,
    /// The microphone's loudness, 0-1.
    pub level: f32,
    pub problem: Option<String>,
}
const SETTINGS_TABS: [SettingsTab; 5] = [
    SettingsTab::Display,
    SettingsTab::Graphics,
    SettingsTab::Gameplay,
    SettingsTab::Interface,
    SettingsTab::Audio,
];
pub struct Menu {
    pub page: Option<Page>,
    pub settings: Settings,
    pub mods: Vec<String>,
    pub clothes: Vec<(String, bool)>,
    pub cars: Vec<String>,
    pub peds: Vec<String>,
    pub command: String,
    /// Hides the HUD without changing its setting: the concert view is on.
    pub clear_view: bool,
    /// Whether a script hides the HUD, and the minimap.
    pub script_hides: (bool, bool),
    pub script_hides_speedometer: bool,
    pub script_hides_status: bool,
    pub script_minimap: Option<sa_lua::client::Minimap>,
    pub player_name: String,
    pub host_address: String,
    pub join_address: String,
    pub relay_mode: bool,
    pub relay_address: String,
    pub public_session: bool,
    pub join_code: String,
    pub session_code: String,
    pub network_status: String,
    /// Game clock shown in the HUD, hours and minutes.
    pub clock: (u32, u32),
    /// Area name at the player, from the original zone data.
    pub zone: Option<String>,
    /// Area last announced, and when (egui time) it changed.
    zone_announced: (Option<String>, f64),
    /// Held weapon: name, rounds loaded, spare rounds, whether a gun is held, reloading.
    pub weapon_hud: Option<(String, u32, u32, bool, bool)>,
    /// Health, max health and dead, when a server owns the player's health.
    pub health_hud: Option<(f32, f32, bool)>,
    /// Wanted stars, and whether they flash because no cop can see the player.
    pub wanted: (u8, bool),
    /// When (egui time) the player was last busted, for the banner.
    pub busted_at: Option<f64>,
    /// Set by the game when the player is busted; the banner starts on the
    /// next frame drawn.
    pub busted: bool,
    pub ride_status: String,
    pub network_players: Vec<String>,
    pub network_active: bool,
    pub network_ready: bool,
    pub has_played: bool,
    pub has_checkpoint: bool,
    selected: usize,
    list_filter: String,
    pub message: String,
    /// The keys the server's scripts use, and the one being changed.
    pub script_keys: Vec<sa_lua::client::KeyMapping>,
    pub choosing_key: Option<usize>,
    pub(crate) voice: VoiceHud,
    /// The player listens to their own microphone.
    pub hear_myself: bool,
    /// The world could not be loaded or drawn: shown on screen until it is.
    pub world_error: Option<String>,
    settings_tab: SettingsTab,
    settings_scroll_to_selection: bool,
    #[cfg(test)]
    settings_scroll_offset: f32,
    #[cfg(test)]
    settings_controls: Vec<(usize, Rect, Rect)>,
    pub graphics_device: String,
    pub graphics_resolution: String,
    pub overlay: MapOverlay,
    /// Eased radar radius in metres.
    radar_range: f32,
    /// The player's map marker; the GPS follows it when no script route is set.
    pub waypoint: Option<[f32; 2]>,
    /// Pause map centre and pixels per metre; None re-centres on the player.
    map_view: Option<([f32; 2], f32)>,
    /// A content pack's world: the map offers travel to the waypoint
    /// instead of the original state's destinations. `Some(false)` on a
    /// server, where only the server moves players.
    pub pack_travel: Option<bool>,
}

impl Menu {
    fn setting_rows(&self) -> Vec<(&'static str, String, &'static str)> {
        let on = |value: bool| {
            if value {
                "On".to_string()
            } else {
                "Off".to_string()
            }
        };
        let s = &self.settings;
        let mut rows = vec![(
            "Category",
            self.settings_tab.name().into(),
            "Choose a settings category with left / right.",
        )];
        rows.extend(match self.settings_tab {
            SettingsTab::Display => vec![
                ("Field of view", format!("{:.0} degrees", s.fov), "Wider views show more of the world. Applies to the gameplay camera."),
                ("Window mode", if s.fullscreen { "Borderless fullscreen".into() } else { "Windowed".into() }, "Borderless fullscreen uses your desktop resolution."),
                ("VSync", on(s.vsync), "Synchronize presentation with your display to reduce tearing. No frame generation is used."),
                ("Renderer", s.renderer.name().into(), "Automatic uses Metal on a Mac. Vulkan works on Windows and Linux. DirectX 12 is Windows-only. Requires restart. OpenGL is not supported in this build."),
                ("Frame rate limit", if s.fps_limit == 0 { "Unlimited".into() } else { format!("{} FPS", s.fps_limit) }, "Caps rendered frames to reduce power usage. VSync can impose a lower limit. Frame generation is not used."),
            ],
            SettingsTab::Graphics => vec![
                ("Quality preset", s.preset().into(), "Performance: 67% resolution. Balanced: 83%. Quality: 100%. Ultra: 150% supersampling. Controls are preserved."),
                ("Upscaler", if s.fsr1 { "AMD FSR 1".into() } else { "Linear".into() }, "AMD FSR 1 uses edge-adaptive EASU scaling and RCAS sharpening. At native resolution only RCAS is applied. This is spatial FSR, without frame generation."),
                ("Render resolution", format!("{}%", s.render_scale), "Below 100% uses the selected upscaler. Above 100% supersamples for a cleaner image. HUD and menus stay at display resolution."),
                ("Anti-aliasing", if s.fxaa { "FXAA".into() } else { "Off".into() }, "Smooths high-contrast edges in the current frame. Does not use temporal reconstruction."),
                ("Sharpness", format!("{:.0}%", s.sharpness * 100.0), "Restores fine detail after scaling. Local color bounds reduce bright halos."),
                ("Bloom", format!("{:.0}%", s.bloom * 100.0), "Soft glow around bright areas. Lower values preserve the original lighting."),
                ("Exposure", format!("{:.2}", s.exposure), "Adjusts scene brightness before filmic color mapping. Menus are unaffected."),
                ("Color saturation", format!("{:.0}%", s.saturation * 100.0), "Adjusts world color intensity. 100% preserves the source saturation."),
                ("Vignette", format!("{:.0}%", s.vignette * 100.0), "Subtle shading at the edges of the image. Set to zero for a uniform frame."),
                ("Atmospheric haze", on(s.atmospheric_fog), "Distant outdoor scenery fades into the horizon. Interiors stay clear."),
                ("Sun lighting", format!("{:.0}%", s.sun_lighting * 100.0), "Shades outdoor surfaces by how they face the sun, on top of the original baked lighting. Zero keeps the original look. Natural light uses its own sun instead."),
                ("Sun shadows", on(s.sun_shadows), "Buildings, trees, cars and people cast shadows near you outdoors. Renders the nearby scene a second time; off in the Performance preset."),
                ("Time of day", s.fixed_hour.map_or("Day/night cycle".into(), |hour| format!("{hour:02}:00")), "The cycle runs one game minute per real second. A fixed hour stops the clock."),
                ("Texture filtering", if s.texture_anisotropy == 1 { "Trilinear".into() } else { format!("{}x anisotropic", s.texture_anisotropy) }, "Keeps road and building textures clearer at shallow angles. Mipmaps reduce distant texture shimmer. Requires restart."),
                ("Weather", s.fixed_weather.map_or("Changes by area".into(), |w| crate::settings::WEATHER_NAMES[usize::from(w)].into()), "Weather follows the part of the map you are in and changes every few game hours, using your timecyc.dat. Pick one to keep it."),
                ("Enhanced lighting", on(s.enhanced_lighting), "Rain leaves roads wet, with puddles that reflect cars, lights and buildings. Sun shadows get softer edges. Needs a strong graphics card; off by default."),
                ("Temporal anti-aliasing", on(s.temporal_aa), "Blends several slightly shifted frames for smoother edges and less shimmer on fences, wires and distant buildings. Fast-moving objects can look softer. Off by default."),
                ("Lamp lighting", on(s.lamp_lighting), "Lamps in worlds made in SARE Studio light the walls, ground and people near them at night. Off paints a simple pool of light on the ground instead, for slower graphics cards."),
                ("Natural light", on(s.natural_light), "A sky with a sun, clouds, moon and stars, warm sunlight against cool shade, and shadows far down the street. For SARE worlds. Off gives the plain light of older versions."),
                ("Rays and contact shadows", on(s.light_effects), "Sun rays between trees and buildings, and soft shade in corners and under cars, benches and people. Needs Natural light and Sun shadows."),
            ],
            SettingsTab::Gameplay => vec![
                ("Look sensitivity", format!("{:.1}", s.sensitivity), "Adjusts mouse and right-stick camera movement."),
                ("Invert vertical look", on(s.invert_y), "Reverses the vertical camera direction."),
                ("Free-fly speed", format!("{:.0} m/s", s.fly_speed), "Base movement speed for the free-fly camera."),
                ("Tire grip", format!("{:.1}", s.vehicle_handling), "Higher values give stronger cornering grip. Engine power stays the same."),
                ("Traffic", if s.traffic_cars == 0 { "Off".into() } else { format!("{} cars", s.traffic_cars) }, "Cars driving the city's roads around you. Fewer cars run faster on weak PCs."),
                ("Pedestrians", if s.pedestrians == 0 { "Off".into() } else { format!("{} people", s.pedestrians) }, "People walking the pavements around you. Fewer run faster on weak PCs."),
                ("Car camera recenter", on(s.car_camera_recenter), "Swings the driving camera back behind the car after you stop moving the mouse. Off keeps it where you left it."),
                ("Car physics", if s.rigid_cars { "3D (experimental)".into() } else { "Classic".into() }, "3D drives your car as a full body on four springs: it rolls down hills, slides along walls, tips over and can land on its roof. Classic is the flat model from earlier versions."),
                ("Police", on(s.police), "Police cars patrol the streets. Crimes they see give you wanted stars, and the more stars, the more cops chase you. Lose them to lose the stars, or get busted. Off turns the police off."),
            ],
            SettingsTab::Interface => vec![
                ("HUD", on(s.show_hud), "Shows gameplay information over the world."),
                ("Radar / minimap", on(s.show_minimap), "Shows the map around you: the original radar tiles, or a content pack's own map image. Requires HUD to be enabled."),
                ("Speedometer", on(s.show_speedometer), "Shows vehicle speed in km/h while driving. Requires HUD to be enabled."),
                ("Radar zoom", format!("{:.1}x", s.minimap_zoom), "Adjusts the area visible around the player."),
                ("FPS counter", on(s.show_fps), "Shows the current smoothed frame rate in the gameplay HUD."),
                ("Discord status", on(s.discord_presence), "Shows \"Playing on <server>\" and the player count in your Discord profile while Discord runs on this PC. Off hides it."),
            ],
            SettingsTab::Audio => vec![
                ("Master volume", format!("{:.0}%", s.master_volume * 100.0), "Overall output level. Zero mutes all audio."),
                ("Music volume", format!("{:.0}%", s.music_volume * 100.0), "Level for the music bus. Original radio playback is not yet integrated."),
                ("Effects volume", format!("{:.0}%", s.effects_volume * 100.0), "Level for effects and original frontend menu sounds."),
                ("Voice chat", match s.voice_chat {
                    VoiceChat::Off => "Off",
                    VoiceChat::PushToTalk => "Push to talk",
                    VoiceChat::Open => "Open microphone",
                }.into(), "Talk with players near you on a server. Push to talk: hold N, or the key you choose in Controls while you play. Open microphone: heard whenever you speak. Off: neither heard nor hearing."),
                ("Voice volume", format!("{:.0}%", s.voice_volume * 100.0), "How loud other players' voices are."),
                ("Microphone", if s.microphone.is_empty() { "System default".into() } else { s.microphone.clone() }, "The microphone for voice chat."),
                ("Microphone volume", format!("{:.0}%", s.microphone_volume * 100.0), "How loud others hear you."),
                ("Hear yourself", match (&self.voice.problem, self.hear_myself) {
                    (_, false) => "Off".into(),
                    (Some(problem), _) => problem.clone(),
                    _ => format!("On, level {:.0}%", self.voice.level * 100.0),
                }, "Try your microphone: speak, and you hear what others would. Use headphones. It ends when you leave this page."),
            ],
        });
        rows.push((
            "Restore defaults",
            "Select".into(),
            "Resets all display, graphics, gameplay and interface preferences.",
        ));
        rows
    }
    fn adjust_setting(&mut self, left: bool) {
        let delta = if left { -1.0 } else { 1.0 };
        if self.selected == 0 {
            self.settings_tab = SETTINGS_TABS[(self.settings_tab.index()
                + if left { SETTINGS_TABS.len() - 1 } else { 1 })
                % SETTINGS_TABS.len()];
            self.settings_scroll_to_selection = true;
            return;
        }
        if self.selected == self.setting_rows().len() - 1 {
            self.settings = Settings::default();
            return;
        }
        let s = &mut self.settings;
        match (self.settings_tab, self.selected) {
            (SettingsTab::Display, 1) => s.fov += delta,
            (SettingsTab::Display, 2) => s.fullscreen = !s.fullscreen,
            (SettingsTab::Display, 3) => s.vsync = !s.vsync,
            (SettingsTab::Display, 4) => {
                let renderers = crate::settings::Renderer::AVAILABLE;
                let index = renderers.iter().position(|r| *r == s.renderer).unwrap_or(0);
                s.renderer = renderers
                    [(index + if left { renderers.len() - 1 } else { 1 }) % renderers.len()];
            }
            (SettingsTab::Graphics, 1) => {
                let index = match s.preset() {
                    "Performance" => 0,
                    "Balanced" => 1,
                    "Quality" => 2,
                    "Ultra" => 3,
                    _ => 2,
                };
                s.apply_preset((index + if left { 3 } else { 1 }) % 4);
            }
            (SettingsTab::Graphics, 3) => {
                s.render_scale =
                    (s.render_scale as i32 + if left { -5 } else { 5 }).clamp(50, 150) as u32
            }
            (SettingsTab::Graphics, 4) => s.fxaa = !s.fxaa,
            (SettingsTab::Graphics, 5) => s.sharpness += delta * 0.05,
            (SettingsTab::Graphics, 6) => s.bloom += delta * 0.02,
            (SettingsTab::Graphics, 7) => s.exposure += delta * 0.05,
            (SettingsTab::Graphics, 8) => s.saturation += delta * 0.05,
            (SettingsTab::Graphics, 9) => s.vignette += delta * 0.02,
            (SettingsTab::Graphics, 10) => s.atmospheric_fog = !s.atmospheric_fog,
            (SettingsTab::Graphics, 11) => s.sun_lighting += delta * 0.05,
            (SettingsTab::Graphics, 12) => s.sun_shadows = !s.sun_shadows,
            (SettingsTab::Graphics, 13) => {
                // Cycle, then each hour; None sits between 23:00 and 00:00.
                s.fixed_hour = match (s.fixed_hour, left) {
                    (None, false) => Some(0),
                    (None, true) => Some(23),
                    (Some(23), false) | (Some(0), true) => None,
                    (Some(hour), false) => Some(hour + 1),
                    (Some(hour), true) => Some(hour - 1),
                };
            }
            (SettingsTab::Graphics, 15) => {
                let count = crate::settings::WEATHER_NAMES.len() as u8;
                s.fixed_weather = match (s.fixed_weather, left) {
                    (None, false) => Some(0),
                    (None, true) => Some(count - 1),
                    (Some(w), false) if w + 1 == count => None,
                    (Some(0), true) => None,
                    (Some(w), false) => Some(w + 1),
                    (Some(w), true) => Some(w - 1),
                };
            }
            (SettingsTab::Graphics, 14) => {
                let values = [1, 2, 4, 8, 16];
                let index = values
                    .iter()
                    .position(|v| *v == s.texture_anisotropy)
                    .unwrap_or(3);
                s.texture_anisotropy =
                    values[(index + if left { values.len() - 1 } else { 1 }) % values.len()];
            }
            (SettingsTab::Graphics, 2) => s.fsr1 = !s.fsr1,
            (SettingsTab::Graphics, 16) => s.enhanced_lighting = !s.enhanced_lighting,
            (SettingsTab::Graphics, 17) => s.temporal_aa = !s.temporal_aa,
            (SettingsTab::Graphics, 18) => s.lamp_lighting = !s.lamp_lighting,
            (SettingsTab::Graphics, 19) => s.natural_light = !s.natural_light,
            (SettingsTab::Graphics, 20) => s.light_effects = !s.light_effects,
            (SettingsTab::Display, 5) => {
                let limits = [0, 30, 60, 90, 120, 144, 165, 240];
                let index = limits.iter().position(|v| *v == s.fps_limit).unwrap_or(0);
                s.fps_limit =
                    limits[(index + if left { limits.len() - 1 } else { 1 }) % limits.len()];
            }
            (SettingsTab::Audio, 1) => s.master_volume += delta * 0.05,
            (SettingsTab::Audio, 2) => s.music_volume += delta * 0.05,
            (SettingsTab::Audio, 3) => s.effects_volume += delta * 0.05,
            (SettingsTab::Audio, 4) => {
                use VoiceChat::*;
                s.voice_chat = match (s.voice_chat, left) {
                    (PushToTalk, false) | (Off, true) => Open,
                    (Open, false) | (PushToTalk, true) => Off,
                    (Off, false) | (Open, true) => PushToTalk,
                };
            }
            (SettingsTab::Audio, 5) => s.voice_volume += delta * 0.1,
            (SettingsTab::Audio, 6) => {
                let mut names = vec![String::new()];
                names.extend(sa_audio::voice::microphones());
                let at = names.iter().position(|n| *n == s.microphone).unwrap_or(0);
                let next = at + if left { names.len() - 1 } else { 1 };
                s.microphone = names.swap_remove(next % names.len());
            }
            (SettingsTab::Audio, 7) => s.microphone_volume += delta * 0.1,
            (SettingsTab::Audio, 8) => self.hear_myself = !self.hear_myself,
            (SettingsTab::Gameplay, 1) => s.sensitivity += delta * 0.1,
            (SettingsTab::Gameplay, 2) => s.invert_y = !s.invert_y,
            (SettingsTab::Gameplay, 3) => s.fly_speed += delta,
            (SettingsTab::Gameplay, 4) => s.vehicle_handling += delta * 0.1,
            (SettingsTab::Gameplay, 5) => {
                s.traffic_cars = if left {
                    s.traffic_cars.saturating_sub(4)
                } else {
                    s.traffic_cars + 4
                }
            }
            (SettingsTab::Gameplay, 6) => {
                s.pedestrians = if left {
                    s.pedestrians.saturating_sub(4)
                } else {
                    s.pedestrians + 4
                }
            }
            (SettingsTab::Gameplay, 7) => s.car_camera_recenter = !s.car_camera_recenter,
            (SettingsTab::Gameplay, 8) => s.rigid_cars = !s.rigid_cars,
            (SettingsTab::Gameplay, 9) => s.police = !s.police,
            (SettingsTab::Interface, 1) => s.show_hud = !s.show_hud,
            (SettingsTab::Interface, 2) => s.show_minimap = !s.show_minimap,
            (SettingsTab::Interface, 3) => s.show_speedometer = !s.show_speedometer,
            (SettingsTab::Interface, 4) => s.minimap_zoom += delta * 0.1,
            (SettingsTab::Interface, 5) => s.show_fps = !s.show_fps,
            (SettingsTab::Interface, 6) => s.discord_presence = !s.discord_presence,
            _ => {}
        }
        self.settings.sanitize();
    }
    pub fn open_graphics(&mut self) {
        self.open(Page::Settings);
        self.settings_tab = SettingsTab::Graphics;
        self.selected = 1;
    }
    pub fn sound_position(&self) -> (Option<Page>, usize) {
        (self.page, self.selected)
    }
    pub fn new(ctx: &egui::Context, mods: Vec<String>) -> Self {
        ctx.set_fonts(ui_theme::fonts());
        ui_theme::apply(ctx);
        Self {
            page: Some(Page::Main),
            settings: {
                #[cfg(test)]
                {
                    Settings::default()
                }
                #[cfg(not(test))]
                {
                    Settings::load()
                }
            },
            mods,
            clothes: Vec::new(),
            cars: Vec::new(),
            peds: Vec::new(),
            command: String::new(),
            clear_view: false,
            script_hides: (false, false),
            script_hides_speedometer: false,
            script_hides_status: false,
            script_minimap: None,
            player_name: "Player".into(),
            host_address: "0.0.0.0:7777".into(),
            join_address: "127.0.0.1:7777".into(),
            relay_mode: false,
            relay_address: std::env::var("SA_RELAY_ADDRESS")
                .unwrap_or_else(|_| "127.0.0.1:7778".into()),
            public_session: false,
            join_code: String::new(),
            session_code: String::new(),
            network_status: "Offline".into(),
            clock: (12, 0),
            zone: None,
            zone_announced: (None, f64::NEG_INFINITY),
            weapon_hud: None,
            health_hud: None,
            wanted: (0, false),
            busted_at: None,
            busted: false,
            ride_status: String::new(),
            network_players: Vec::new(),
            network_active: false,
            network_ready: false,
            has_played: false,
            has_checkpoint: false,
            selected: 0,
            list_filter: String::new(),
            message: String::new(),
            script_keys: Vec::new(),
            choosing_key: None,
            voice: Default::default(),
            hear_myself: false,
            world_error: None,
            settings_tab: SettingsTab::Display,
            settings_scroll_to_selection: true,
            #[cfg(test)]
            settings_scroll_offset: 0.0,
            #[cfg(test)]
            settings_controls: Vec::new(),
            graphics_device: String::new(),
            graphics_resolution: String::new(),
            overlay: MapOverlay::default(),
            radar_range: 0.0,
            waypoint: None,
            map_view: None,
            pack_travel: None,
        }
    }
    pub fn submit_command(&mut self) {
        match self.command.trim().to_ascii_lowercase().as_str() {
            "/cars" => self.open(Page::Cars),
            "/peds" => self.open(Page::Peds),
            "/mp" => self.message = "Find and join servers in the SARE Launcher.".into(),
            "/mods" => self.open(Page::Mods),
            _ => self.message = "Unknown command. Use /cars, /peds, /mp or /mods.".into(),
        }
    }
    pub fn open(&mut self, page: Page) {
        if self.page == Some(Page::Connecting) && page != Page::Connecting {
            return;
        }
        // There is no game to pause before you have entered it.
        let page = if page == Page::Pause && !self.has_played {
            Page::Main
        } else {
            page
        };
        if page == Page::Map {
            self.map_view = None;
        }
        self.page = Some(page);
        self.choosing_key = None;
        self.selected = 0;
        self.list_filter.clear();
        self.settings_scroll_to_selection = true;
    }
    pub fn controller_input(
        &mut self,
        up: bool,
        down: bool,
        left: bool,
        right: bool,
        accept: bool,
        back: bool,
    ) -> Option<Action> {
        let item_count = match self.page {
            Some(Page::Main) => front::ITEMS,
            Some(Page::Pause) => pause_tabs::PAUSE_ITEMS.len(),
            Some(Page::Cars) => self.cars.len().max(1),
            Some(Page::Peds) => self.peds.len().max(1),
            Some(Page::Map) => DESTINATIONS.len(),
            Some(Page::Interiors) => INTERIORS.len(),
            Some(Page::Wardrobe) => self.clothes.len().max(1),
            Some(Page::Settings) => self.setting_rows().len(),
            _ => 1,
        };
        if (up || down) && self.page == Some(Page::Settings) {
            self.settings_scroll_to_selection = true;
        }
        if up || down {
            self.step(down, item_count);
        }
        if left || right {
            match self.page {
                Some(Page::Settings) => self.adjust_setting(left),
                Some(Page::Peds) if right && self.selected < self.peds.len() => {
                    return Some(Action::SpawnPed(self.selected))
                }
                Some(Page::Map) if self.pack_travel.is_none() => {
                    if left {
                        self.selected =
                            (self.selected + DESTINATIONS.len() - 1) % DESTINATIONS.len();
                    } else {
                        self.selected = (self.selected + 1) % DESTINATIONS.len();
                    }
                }
                _ => {}
            }
            self.settings.sanitize();
        }
        if back {
            self.back();
            return None;
        }
        if accept {
            if self.page == Some(Page::Settings) {
                self.adjust_setting(false);
                return None;
            }
            if let Some(index) = self.clothes.get(self.selected).map(|(_, enabled)| !enabled) {
                if self.page == Some(Page::Wardrobe) {
                    return Some(Action::Clothing(self.selected, index));
                }
            }
            match self.page {
                Some(Page::Main) => return self.choose_front_item(),
                Some(Page::Pause) => return self.choose_pause_item(),
                Some(Page::Map) if self.pack_travel.is_some() => {
                    return self
                        .waypoint
                        .filter(|_| self.pack_travel == Some(true))
                        .map(Action::TravelTo);
                }
                Some(Page::Map) if self.selected < DESTINATIONS.len() => {
                    return Some(Action::Teleport(self.selected));
                }
                Some(Page::Interiors) if self.selected < INTERIORS.len() => {
                    return Some(Action::Interior(self.selected));
                }
                Some(Page::Cars) if self.selected < self.cars.len() => {
                    return Some(Action::Car(self.selected))
                }
                Some(Page::Peds) if self.selected < self.peds.len() => {
                    return Some(Action::Ped(self.selected))
                }
                Some(Page::Quit) => return Some(Action::Quit),
                _ => {}
            }
        }
        None
    }
    /// Move the selection one step in a list of `count`, wrapping around and
    /// passing over the title screen's entries this world does not have.
    fn step(&mut self, down: bool, count: usize) {
        let by = if down { 1 } else { count - 1 };
        self.selected = (self.selected + by) % count;
        if self.page == Some(Page::Main) && !self.front_has(self.selected) {
            self.selected = (self.selected + by) % count;
        }
    }
    pub fn back(&mut self) {
        match self.page {
            Some(Page::Connecting) => {}
            Some(Page::Main) => {}
            Some(Page::Pause) => self.page = None,
            _ => self.open(if self.has_played {
                Page::Pause
            } else {
                Page::Main
            }),
        }
    }
    /// The radar: rotates with the camera, keeps the player low so more of
    /// the road ahead shows, zooms out with speed, and shows blips (on the
    /// edge when out of range), the waypoint and the GPS line.
    #[allow(clippy::too_many_arguments)]
    fn draw_minimap(
        &mut self,
        ui: &mut egui::Ui,
        size: Vec2,
        round: bool,
        coordinates: [f32; 3],
        car_speed: Option<f32>,
        yaw: f32,
        radar_tiles: &[RadarTile],
        dt: f32,
    ) {
        let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
        let painter = ui.painter_at(rect.expand(2.0));
        // Centred on the player.
        let origin = rect.center();
        let radius = rect.width().min(rect.height()) * 0.5 - 3.0;
        let range = radar_range(car_speed, self.settings.minimap_zoom);
        self.radar_range = if self.radar_range > 0.0 {
            self.radar_range + (range - self.radar_range) * (1.0 - (-2.5 * dt).exp())
        } else {
            range
        };
        let map_scale = radius / self.radar_range;
        let center = [coordinates[0], coordinates[1]];
        let to_radar = |xy: [f32; 2]| {
            origin + radar_offset(xy[0] - center[0], xy[1] - center[1], yaw, map_scale)
        };
        let outline: Vec<Pos2> = if round {
            (0..64)
                .map(|index| {
                    origin + Vec2::angled(index as f32 * std::f32::consts::TAU / 64.0) * radius
                })
                .collect()
        } else {
            let [a, b] = [rect.right_top(), rect.left_bottom()];
            vec![rect.min, a, rect.max, b]
        };
        let sea = Color32::from_rgb(52, 76, 94);
        painter.add(egui::Shape::convex_polygon(
            outline.clone(),
            sea,
            egui::Stroke::NONE,
        ));
        for tile in radar_tiles {
            add_radar_tile(&painter, *tile, rect, center, yaw, map_scale, &outline);
        }
        let route: Vec<Pos2> = self.overlay.route.iter().map(|xy| to_radar(*xy)).collect();
        route_line(
            &painter,
            // The painter itself stops at the sides of a square one.
            &clip_line_circle(
                &route,
                origin,
                if round { radius - 1.0 } else { size.length() },
            ),
            self.overlay.route_color,
            3.5,
        );
        let edge = radius - 7.0;
        let place = |point: Pos2| {
            let offset = point - origin;
            let inside = if round {
                offset.normalized() * offset.length().min(edge)
            } else {
                let most = size / 2.0 - Vec2::splat(7.0);
                offset.clamp(-most, most)
            };
            (origin + inside, (offset - inside).length() > 0.01)
        };
        for area in self.overlay.blips.iter().filter(|b| b.radius > 0.0) {
            let size = area.radius * map_scale;
            blip_area(
                &painter,
                to_radar(area.position),
                size,
                area.color,
                &outline,
            );
        }
        for blip in self.overlay.blips.iter().filter(|b| b.radius == 0.0) {
            let (at, outside) = place(to_radar(blip.position));
            if outside && blip.short_range {
                continue;
            }
            let size = if blip.route { 6.0 } else { 4.5 };
            blip_dot(
                &painter,
                at,
                if outside { size * 0.8 } else { size },
                blip.color,
            );
        }
        if let Some(waypoint) = self.waypoint {
            let (at, _) = place(to_radar(waypoint));
            waypoint_pin(&painter, at, 8.0);
        }
        player_arrow(&painter, origin, Vec2::new(0.0, -1.0), 8.0);
        if !round {
            let edge = egui::Stroke::new(3.0, ui_theme::BACKGROUND);
            painter.rect_stroke(rect, 3.0, edge, egui::StrokeKind::Inside);
            return;
        }
        painter.circle_stroke(
            origin,
            radius + 0.5,
            egui::Stroke::new(6.0, ui_theme::BACKGROUND),
        );
        let north = origin + radar_offset(0.0, 1.0, yaw, 1.0).normalized() * (radius + 1.5);
        painter.circle_filled(north, 9.0, ui_theme::BACKGROUND);
        painter.text(
            north,
            egui::Align2::CENTER_CENTER,
            "N",
            ui_theme::semibold(11.0),
            WHITE,
        );
    }
    fn draw_connecting(&self, ctx: &egui::Context) {
        let screen = ctx.content_rect();
        let painter = ctx.layer_painter(egui::LayerId::new(
            egui::Order::Foreground,
            egui::Id::new("server-loading-screen"),
        ));
        ui_theme::horizon(&painter, screen);
        painter.rect_filled(screen, 0.0, Color32::from_black_alpha(170));

        let scale = (screen.height() / 900.0).clamp(0.8, 1.5);
        painter.text(
            Pos2::new(screen.left() + 44.0 * scale, screen.top() + 36.0 * scale),
            egui::Align2::LEFT_TOP,
            "SARE",
            ui_theme::title(30.0 * scale),
            WHITE,
        );
        painter.text(
            screen.center() - Vec2::new(0.0, 25.0 * scale),
            egui::Align2::CENTER_CENTER,
            "Connecting to server",
            ui_theme::semibold(24.0 * scale),
            WHITE,
        );
        let status = if self.network_status.is_empty() || self.network_status == "Offline" {
            "Preparing the connection..."
        } else {
            &self.network_status
        };
        let galley = painter.layout(
            status.to_owned(),
            ui_theme::semibold(15.0 * scale),
            ui_theme::MUTED,
            (screen.width() * 0.78).min(720.0 * scale),
        );
        painter.galley(
            screen.center() + Vec2::new(-galley.size().x / 2.0, 20.0 * scale),
            galley,
            ui_theme::MUTED,
        );
    }
    // This frame-level UI entry point intentionally accepts the complete set of live game inputs.
    #[allow(clippy::too_many_arguments)]
    pub fn draw(
        &mut self,
        ctx: &egui::Context,
        coordinates: [f32; 3],
        loading: bool,
        car_speed: Option<f32>,
        fps: f32,
        yaw: f32,
        radar_tiles: &[RadarTile],
    ) -> Option<Action> {
        if self.page == Some(Page::Connecting) {
            self.draw_connecting(ctx);
            return None;
        }
        let mut action = None;
        let screen = ctx.content_rect();
        let scale = (screen.height() / 900.0).clamp(0.8, 1.5);
        if self.page.is_none() {
            let hud = self.settings.show_hud && !self.clear_view && !self.script_hides.0;
            let minimap = self.settings.show_minimap && !self.script_hides.1;
            let speedometer = self.settings.show_speedometer && !self.script_hides_speedometer;
            if hud {
                self.status_hud(ctx, scale, fps);
                self.voice_hud(ctx, scale);
            }
            let (place, round) = minimap_place(screen, self.script_minimap);
            let hints_wanted = !self.script_hides_status;
            if hud && (hints_wanted || loading) {
                let map = if minimap {
                    screen.bottom() - place.top() + 10.0
                } else {
                    28.0
                };
                egui::Area::new("freeroam-hud".into())
                    .anchor(egui::Align2::LEFT_BOTTOM, Vec2::new(28.0, -map))
                    .interactable(false)
                    .show(ctx, |ui| {
                        look::glass(scale)
                            .inner_margin(egui::Margin::same((8.0 * scale) as i8))
                            .show(ui, |ui| {
                                if loading {
                                    let text =
                                        RichText::new("Loading the area…").size(13.0 * scale);
                                    ui.add(egui::Label::new(text).extend());
                                }
                                let mut hints = vec![("Esc", "Menu"), ("M", "Map")];
                                if car_speed.is_some() {
                                    hints.push(("F", "Leave"));
                                }
                                if hints_wanted {
                                    look::hints(ui, &hints, scale);
                                }
                            });
                    });
            }
            if hud && minimap {
                egui::Area::new("freeroam-minimap".into())
                    .fixed_pos(place.min)
                    .interactable(false)
                    .show(ctx, |ui| {
                        let dt = ui.input(|input| input.stable_dt).min(0.1);
                        self.draw_minimap(
                            ui,
                            place.size(),
                            round,
                            coordinates,
                            car_speed,
                            yaw,
                            radar_tiles,
                            dt,
                        );
                    });
            }
            // A script that places the minimap has its own text around it.
            if hud && self.script_minimap.is_none_or(|map| map.place.is_none()) {
                let now = ctx.input(|input| input.time);
                if self.zone != self.zone_announced.0 {
                    self.zone_announced = (self.zone.clone(), now);
                }
                let map = minimap;
                let age = now - self.zone_announced.1;
                if let (Some(zone), true) = (&self.zone, map) {
                    // The area's name has its place under the minimap.
                    egui::Area::new("freeroam-zone-label".into())
                        .anchor(egui::Align2::LEFT_BOTTOM, Vec2::new(28.0, -28.0))
                        .interactable(false)
                        .show(ctx, |ui| {
                            let width = minimap_size(screen).x;
                            let (rect, _) =
                                ui.allocate_exact_size(Vec2::new(width, 26.0), Sense::hover());
                            ui.painter().rect_filled(rect, 8.0, ui_theme::glass());
                            let mut job = egui::text::LayoutJob::simple_singleline(
                                zone.clone(),
                                ui_theme::semibold(13.0),
                                WHITE,
                            );
                            job.wrap = egui::text::TextWrapping::truncate_at_width(width - 16.0);
                            let galley = ui.painter().layout_job(job);
                            let at = rect.center() - galley.size() / 2.0;
                            ui.painter().galley(at, galley, WHITE);
                        });
                } else if let (Some(zone), true) = (&self.zone, age < 5.0) {
                    // Without the minimap a new area is announced, then fades.
                    let fade = ((5.0 - age) / 0.8).min(1.0) as f32;
                    let driving = speedometer && car_speed.is_some();
                    let up = if driving { 112.0 } else { 28.0 } * scale;
                    egui::Area::new("freeroam-zone".into())
                        .anchor(egui::Align2::RIGHT_BOTTOM, Vec2::new(-28.0, -up))
                        .interactable(false)
                        .show(ctx, |ui| {
                            outlined_text(
                                ui,
                                zone,
                                ui_theme::display(30.0 * scale),
                                WHITE.gamma_multiply(fade),
                            );
                        });
                    ctx.request_repaint();
                }
            }
            self.busted_banner(ctx, scale);
            self.world_error_banner(ctx, scale);
            if let (true, Some((_, _, _, aiming, _))) = (hud, &self.weapon_hud) {
                if *aiming {
                    let center = screen.center();
                    let painter = ctx.layer_painter(egui::LayerId::new(
                        egui::Order::Foreground,
                        "freeroam-crosshair".into(),
                    ));
                    // A dark edge keeps it visible against bright walls and sky.
                    for (width, edge, color) in [
                        (4.0, 1.0, Color32::from_black_alpha(150)),
                        (2.0, 0.0, Color32::WHITE),
                    ] {
                        let stroke = egui::Stroke::new(width * scale, color);
                        for (dx, dy) in [(1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)] {
                            let near = center + Vec2::new(dx, dy) * (5.0 - edge) * scale;
                            let far = center + Vec2::new(dx, dy) * (14.0 + edge) * scale;
                            painter.line_segment([near, far], stroke);
                        }
                    }
                }
            }
            if hud && speedometer {
                if let Some(speed) = car_speed {
                    self.speedometer(ctx, scale, speed);
                }
            }
            return None;
        }
        if self.page == Some(Page::Settings) {
            let [up, down, left, right, enter] = ctx.input_mut(|input| {
                [
                    egui::Key::ArrowUp,
                    egui::Key::ArrowDown,
                    egui::Key::ArrowLeft,
                    egui::Key::ArrowRight,
                    egui::Key::Enter,
                ]
                .map(|key| input.consume_key(egui::Modifiers::NONE, key))
            });
            self.controller_input(up, down, left, right, enter, false);
        }
        let page = self.page.unwrap();
        egui::Area::new("freeroam-menu".into())
            .fixed_pos(screen.min)
            .fade_in(false)
            .show(ctx, |ui| {
                ui.set_min_size(screen.size());
                if page == Page::Main {
                    action = self.front_menu(ui, screen, scale, coordinates);
                    return;
                }
                let content = self.gta_chrome(ui, screen, scale, page);
                let mut child = ui.new_child(
                    egui::UiBuilder::new()
                        .max_rect(content)
                        .layout(egui::Layout::top_down(egui::Align::Min)),
                );
                match page {
                    Page::Pause => action = self.gta_pause(ui, content, scale, coordinates),
                    Page::Map => {
                        action = self.gta_map(ui, content, scale, coordinates, yaw, radar_tiles)
                    }
                    Page::Settings => self.draw_settings(&mut child, scale),
                    _ => {
                        egui::ScrollArea::vertical()
                            .max_height(content.height())
                            .auto_shrink([false, true])
                            .show(&mut child, |ui| action = self.draw_page(ui, scale, page));
                    }
                }
            });
        action
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn online_menu_is_removed_in_favor_of_launcher_server_list() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        assert!(pause_tabs::TABS.iter().all(|(_, label)| *label != "Online"));
        assert!(pause_tabs::PAUSE_ITEMS
            .iter()
            .all(|(label, _)| *label != "Multiplayer"));
        menu.command = "/mp".into();
        menu.submit_command();
        assert_eq!(menu.message, "Find and join servers in the SARE Launcher.");
    }
    #[test]
    fn connecting_screen_cannot_be_closed_or_navigated_away() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.open(Page::Connecting);
        menu.switch_tab(1);
        menu.controller_input(false, false, false, false, false, true);
        assert_eq!(menu.page, Some(Page::Connecting));
    }

    #[test]
    fn radar_coordinates_follow_heading_with_north_up() {
        let north = radar_offset(0.0, 100.0, 0.0, 1.0);
        assert!(north.x.abs() < 0.001);
        assert!((north.y + 100.0).abs() < 0.001);

        let east = radar_offset(100.0, 0.0, 0.0, 1.0);
        assert!((east.x - 100.0).abs() < 0.001);
        assert!(east.y.abs() < 0.001);

        let facing_east = radar_offset(100.0, 0.0, std::f32::consts::FRAC_PI_2, 1.0);
        assert!(facing_east.x.abs() < 0.001);
        assert!((facing_east.y + 100.0).abs() < 0.001);
    }

    #[test]
    fn radar_tile_indices_cover_the_expected_world_grid() {
        assert_eq!(
            sa_scene::radar_grid_rect(0),
            ([-3000.0, 2500.0], [-2500.0, 3000.0])
        );
        assert_eq!(
            sa_scene::radar_grid_rect(143),
            ([2500.0, -3000.0], [3000.0, -2500.0])
        );
        assert_eq!(
            sa_scene::radar_grid_rect(13),
            ([-2500.0, 2000.0], [-2000.0, 2500.0])
        );
    }

    #[test]
    fn radar_circle_clipping_keeps_map_uvs_inside_the_circle() {
        let circle = (0..64)
            .map(|index| {
                let angle = index as f32 * std::f32::consts::TAU / 64.0;
                Pos2::new(100.0, 100.0) + Vec2::angled(angle) * 50.0
            })
            .collect::<Vec<_>>();
        let square = vec![
            (Pos2::new(40.0, 40.0), Pos2::new(0.0, 0.0)),
            (Pos2::new(160.0, 40.0), Pos2::new(1.0, 0.0)),
            (Pos2::new(160.0, 160.0), Pos2::new(1.0, 1.0)),
            (Pos2::new(40.0, 160.0), Pos2::new(0.0, 1.0)),
        ];
        let clipped = clip_radar_polygon(square, &circle);
        assert!(clipped.len() >= 8);
        for (position, uv) in clipped {
            assert!((position - Pos2::new(100.0, 100.0)).length() <= 50.1);
            assert!((0.0..=1.0).contains(&uv.x));
            assert!((0.0..=1.0).contains(&uv.y));
        }
    }

    fn frame(ctx: &egui::Context, menu: &mut Menu, keys: &[egui::Key]) -> Option<Action> {
        let mut input = egui::RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, Vec2::new(1440.0, 900.0))),
            focused: true,
            ..Default::default()
        };
        for key in keys {
            input.events.push(egui::Event::Key {
                key: *key,
                physical_key: None,
                pressed: true,
                repeat: false,
                modifiers: egui::Modifiers::NONE,
            });
        }
        let mut action = None;
        let mut output = ctx.run_ui(input, |ui| {
            action = menu.draw(
                ui.ctx(),
                [2500.0, -1670.0, 14.0],
                false,
                None,
                0.0,
                0.0,
                &[],
            );
        });
        output.textures_delta.clear();
        action
    }
    #[test]
    fn commands_open_catalogs_and_controller_selects_models() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.cars = vec!["Taxi".into(), "Infernus".into()];
        menu.peds = vec!["Grove".into()];
        menu.command = " /CARS ".into();
        menu.submit_command();
        assert_eq!(menu.page, Some(Page::Cars));
        menu.controller_input(false, true, false, false, false, false);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Car(1))
        );
        menu.command = "/peds".into();
        menu.submit_command();
        assert_eq!(menu.page, Some(Page::Peds));
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Ped(0))
        );
        assert_eq!(
            menu.controller_input(false, false, false, true, false, false),
            Some(Action::SpawnPed(0))
        );
        menu.command = "/nope".into();
        menu.submit_command();
        assert_eq!(menu.page, Some(Page::Peds));
        assert!(menu.message.contains("Unknown"));
    }
    #[test]
    fn command_enter_and_keyboard_catalog_selection_work() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.cars = vec!["Taxi".into(), "Infernus".into()];
        menu.command = "/cars".into();
        menu.open(Page::Commands);
        frame(&ctx, &mut menu, &[]);
        frame(&ctx, &mut menu, &[egui::Key::Enter]);
        assert_eq!(menu.page, Some(Page::Cars));
        frame(&ctx, &mut menu, &[]);
        frame(&ctx, &mut menu, &[egui::Key::ArrowDown]);
        frame(&ctx, &mut menu, &[]);
        assert_eq!(
            frame(&ctx, &mut menu, &[egui::Key::Enter]),
            Some(Action::Car(1))
        );
    }
    #[test]
    fn keyboard_navigation_and_back_preserve_game_state() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        frame(&ctx, &mut menu, &[]);
        frame(&ctx, &mut menu, &[egui::Key::ArrowDown]);
        frame(&ctx, &mut menu, &[]);
        frame(&ctx, &mut menu, &[egui::Key::Enter]);
        assert_eq!(menu.page, Some(Page::Map));
        menu.back();
        assert_eq!(menu.page, Some(Page::Main));
        frame(&ctx, &mut menu, &[]);
        assert_eq!(
            frame(&ctx, &mut menu, &[egui::Key::Enter]),
            Some(Action::Play)
        );
        menu.has_played = true;
        menu.open(Page::Pause);
        menu.back();
        assert_eq!(menu.page, None);
        menu.open(Page::Settings);
        menu.back();
        assert_eq!(menu.page, Some(Page::Pause));
    }
    #[test]
    fn pack_maps_travel_to_the_waypoint_only_off_servers() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        let accept =
            |menu: &mut Menu| menu.controller_input(false, false, false, false, true, false);
        menu.has_played = true;
        menu.pack_travel = Some(true);
        menu.open(Page::Map);
        assert_eq!(accept(&mut menu), None, "no waypoint yet");
        menu.waypoint = Some([3100.0, -1200.0]);
        assert_eq!(accept(&mut menu), Some(Action::TravelTo([3100.0, -1200.0])));
        menu.pack_travel = Some(false);
        assert_eq!(accept(&mut menu), None, "servers move players themselves");
    }

    #[test]
    fn controller_navigation_wraps_and_selects_menu_actions() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        assert_eq!(menu.selected, 0);
        menu.controller_input(true, false, false, false, false, false);
        assert_eq!(menu.selected, 9);
        menu.controller_input(false, true, false, false, false, false);
        assert_eq!(menu.selected, 0);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Play)
        );
        menu.has_played = true;
        menu.open(Page::Pause);
        menu.controller_input(false, true, false, false, false, false);
        assert_eq!(menu.selected, 1);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            None
        );
        assert_eq!(menu.page, Some(Page::Map));
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Teleport(0))
        );
        menu.controller_input(false, false, false, false, false, true);
        assert_eq!(menu.page, Some(Page::Pause));
        menu.open(Page::Settings);
        menu.controller_input(false, true, false, false, false, false);
        assert_eq!(menu.selected, 1);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            None
        );
        assert_eq!(menu.page, Some(Page::Settings));
        menu.selected = 3;
        let old_vsync = menu.settings.vsync;
        menu.controller_input(false, false, false, true, false, false);
        assert_ne!(menu.settings.vsync, old_vsync);
        menu.selected = 1;
        let old_fov = menu.settings.fov;
        menu.controller_input(false, false, false, true, false, false);
        assert_eq!(menu.settings.fov, old_fov + 1.0);
    }
    #[test]
    fn the_controller_chooses_the_highlighted_pause_entry() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.has_played = true;
        menu.open(Page::Pause);
        menu.selected = 3;
        menu.controller_input(false, false, false, false, true, false);
        assert_eq!(menu.page, Some(Page::Controls));
        menu.open(Page::Pause);
        menu.selected = 4;
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Main)
        );
        menu.open(Page::Pause);
        menu.controller_input(true, false, false, false, false, false);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Main)
        );
    }
    #[test]
    fn a_script_key_can_be_changed_and_put_back() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.script_keys = vec![sa_lua::client::KeyMapping {
            resource: "inventory".into(),
            command: "inv".into(),
            description: "Open inventory".into(),
            default: "F2".into(),
            key: "F2".into(),
        }];
        menu.choosing_key = Some(0);
        menu.choose_key(None);
        assert!(menu.settings.script_keys.is_empty() && menu.choosing_key.is_none());
        menu.choosing_key = Some(0);
        menu.choose_key(Some("TAB"));
        assert_eq!(menu.settings.script_keys["inventory:inv"], "TAB");
        menu.choosing_key = Some(0);
        menu.choose_key(Some("F2"));
        assert!(menu.settings.script_keys.is_empty());
    }
    #[test]
    fn only_the_original_state_has_interiors() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.has_played = true;
        assert!(menu.tabs().any(|tab| tab.0 == Page::Interiors));
        menu.pack_travel = Some(true);
        menu.open(Page::Wardrobe);
        menu.switch_tab(1);
        assert_eq!(menu.page, Some(Page::Settings));
        menu.open(Page::Main);
        menu.selected = 5;
        menu.controller_input(false, true, false, false, false, false);
        assert_eq!(menu.selected, 7);
    }
    #[test]
    fn title_actions_and_pause_tabs_stay_inside_small_and_wide_windows() {
        for size in [
            Vec2::new(640.0, 480.0),
            Vec2::new(1280.0, 720.0),
            Vec2::new(2560.0, 1080.0),
        ] {
            let ctx = egui::Context::default();
            let mut menu = Menu::new(&ctx, Vec::new());
            let screen = Rect::from_min_size(Pos2::ZERO, size);
            let draw = |menu: &mut Menu, events: Vec<egui::Event>| {
                let input = egui::RawInput {
                    screen_rect: Some(screen),
                    focused: true,
                    events,
                    ..Default::default()
                };
                let mut output = ctx.run_ui(input, |ui| {
                    menu.draw(ui.ctx(), [0.0; 3], false, None, 0.0, 0.0, &[]);
                });
                output.textures_delta.clear();
            };
            for _ in 0..3 {
                draw(&mut menu, Vec::new());
            }
            for (id, indices) in [("front-play", vec![0usize, 1]), ("nav", (2..10).collect())] {
                for index in indices {
                    let rect = ctx
                        .read_response(egui::Id::new((id, index)))
                        .expect("missing title action")
                        .rect;
                    assert!(
                        screen.contains_rect(rect),
                        "{id}/{index} is clipped at {size:?}: {rect:?}"
                    );
                }
            }
            // The quit entry was below the bottom edge in the old 480p title layout.
            let quit = ctx
                .read_response(egui::Id::new(("nav", 9usize)))
                .unwrap()
                .rect
                .center();
            for pressed in [true, false] {
                draw(
                    &mut menu,
                    vec![
                        egui::Event::PointerMoved(quit),
                        egui::Event::PointerButton {
                            pos: quit,
                            button: egui::PointerButton::Primary,
                            pressed,
                            modifiers: egui::Modifiers::NONE,
                        },
                    ],
                );
            }
            assert_eq!(menu.page, Some(Page::Quit));
            menu.has_played = true;
            menu.open(Page::Pause);
            for _ in 0..3 {
                draw(&mut menu, Vec::new());
            }
            for index in 0..pause_tabs::TABS.len() {
                let rect = ctx
                    .read_response(egui::Id::new(("gta-tab", index)))
                    .unwrap()
                    .rect;
                assert!(screen.contains_rect(rect));
                let scale = (size.y / 900.0).clamp(0.8, 1.5);
                let width = ctx.fonts_mut(|fonts| {
                    fonts
                        .layout_no_wrap(
                            pause_tabs::TABS[index].1.into(),
                            ui_theme::semibold(15.0 * scale),
                            WHITE,
                        )
                        .size()
                        .x
                });
                assert!(width < rect.width(), "tab label is clipped at {size:?}");
            }
            for index in 0..pause_tabs::PAUSE_ITEMS.len() {
                assert!(screen.contains_rect(
                    ctx.read_response(egui::Id::new(("gta-row", index)))
                        .unwrap()
                        .rect
                ));
            }
            menu.open(Page::Settings);
            for _ in 0..3 {
                draw(&mut menu, Vec::new());
            }
            let rows = menu.setting_rows();
            for (index, left, right) in &menu.settings_controls {
                let value = &rows[*index].1;
                assert!(screen.contains_rect(*left) && screen.contains_rect(*right));
                let scale = (size.y / 900.0).clamp(0.8, 1.5);
                let width = ctx.fonts_mut(|fonts| {
                    fonts
                        .layout_no_wrap(value.clone(), ui_theme::semibold(14.0 * scale), WHITE)
                        .size()
                        .x
                });
                assert!(
                    width < right.left() - left.right(),
                    "setting value is hidden by arrow buttons at {size:?}: {value}"
                );
            }
        }
    }
    #[test]
    fn focused_title_action_does_not_also_start_free_roam() {
        for (page, row_id) in [(Page::Main, "nav"), (Page::Pause, "gta-row")] {
            let ctx = egui::Context::default();
            let mut menu = Menu::new(&ctx, Vec::new());
            menu.has_played = page == Page::Pause;
            menu.open(page);
            for _ in 0..3 {
                frame(&ctx, &mut menu, &[]);
            }
            ctx.memory_mut(|m| m.request_focus(egui::Id::new((row_id, 2usize))));
            assert_eq!(frame(&ctx, &mut menu, &[egui::Key::Enter]), None);
            assert_eq!(menu.page, Some(Page::Settings));
            if page == Page::Pause {
                menu.open(Page::Pause);
                frame(&ctx, &mut menu, &[]);
                ctx.memory_mut(|m| m.request_focus(egui::Id::new(("gta-tab", 0usize))));
                frame(&ctx, &mut menu, &[egui::Key::E]);
                assert_eq!(
                    menu.page,
                    Some(Page::Map),
                    "focused tabs must still allow Q/E"
                );
            }
        }
    }
    #[test]
    fn gameplay_status_zone_and_speedometer_do_not_overlap() {
        for size in [Vec2::new(640.0, 480.0), Vec2::new(1280.0, 720.0)] {
            let ctx = egui::Context::default();
            let mut menu = Menu::new(&ctx, Vec::new());
            menu.page = None;
            menu.settings.show_hud = true;
            menu.settings.show_speedometer = true;
            menu.settings.show_minimap = false;
            menu.zone = Some("Grove Street".into());
            menu.network_active = true;
            menu.network_players = vec!["Player".into()];
            menu.weapon_hud = Some(("Micro SMG".into(), 32, 180, false, false));
            let screen = Rect::from_min_size(Pos2::ZERO, size);
            for frame in 0..4 {
                let mut output = ctx.run_ui(
                    egui::RawInput {
                        screen_rect: Some(screen),
                        time: Some(frame as f64 / 60.0),
                        ..Default::default()
                    },
                    |ui| {
                        menu.draw(ui.ctx(), [0.0; 3], false, Some(20.0), 0.0, 0.0, &[]);
                    },
                );
                output.textures_delta.clear();
            }
            let area = |id: &str| {
                ctx.memory(|m| m.area_rect(egui::Id::new(id)))
                    .expect("missing HUD area")
            };
            let zone = area("freeroam-zone");
            let speed = area("freeroam-speedometer");
            let status = area("sare-status");
            assert!(
                !zone.intersects(speed),
                "zone and speed overlap at {size:?}"
            );
            assert!(!status.intersects(zone) && !status.intersects(speed));
            for rect in [zone, speed, status] {
                assert!(
                    screen.contains_rect(rect),
                    "HUD clipped at {size:?}: {rect:?}"
                );
            }
        }
    }
    #[test]
    fn a_script_places_the_minimap() {
        let map = |round, place| Some(sa_lua::client::Minimap { round, place });
        let full = Rect::from_min_size(Pos2::ZERO, Vec2::new(1920.0, 1080.0));
        // Qbox's square one: 1.3% from the left, 6.3% from the bottom.
        let place = Some([0.0, -0.047, 0.1638, 0.183]);
        let (rect, round) = minimap_place(full, map(false, place));
        assert!(!round && (rect.left() - 0.013 * 1920.0).abs() < 1.0);
        assert!((full.bottom() - rect.bottom() - 0.063 * 1080.0).abs() < 1.0);
        assert!((rect.width() - 314.5).abs() < 1.0);
        let (rect, round) = minimap_place(full, map(true, place));
        assert!(round && (rect.width() - rect.height()).abs() < 0.01);
        // Measured in the middle 16:9 of a wide screen, and never outside it.
        let wide = Rect::from_min_size(Pos2::ZERO, Vec2::new(2560.0, 1080.0));
        let (rect, _) = minimap_place(wide, map(false, Some([-0.1654, -0.047, 0.1638, 0.183])));
        assert!(rect.left() >= 0.0 && rect.left() < 60.0, "{rect:?}");
        let (rect, _) = minimap_place(full, map(false, Some([3.0, 3.0, 0.2, 0.2])));
        assert!(full.expand(0.01).contains_rect(rect));
        // Without a place it is SARE's own.
        let own = minimap_place(full, None);
        assert!(own.1 && own.0 == minimap_place(full, map(true, None)).0);
    }
    #[test]
    fn controller_navigation_toggles_selected_clothing() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.clothes = vec![("Jacket".into(), true), ("Hat".into(), true)];
        menu.open(Page::Wardrobe);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Clothing(0, false))
        );
        menu.controller_input(false, true, false, false, false, false);
        assert_eq!(menu.selected, 1);
        assert_eq!(
            menu.controller_input(false, false, false, false, true, false),
            Some(Action::Clothing(1, false))
        );
    }
    #[test]
    fn graphics_and_audio_settings_are_reachable_with_controller_and_keyboard() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.settings = Settings::default();
        menu.open_graphics();
        menu.selected = 2;
        menu.controller_input(false, false, false, true, false, false);
        assert!(!menu.settings.fsr1);
        menu.selected = 3;
        let before = menu.settings.render_scale;
        frame(&ctx, &mut menu, &[]);
        frame(&ctx, &mut menu, &[egui::Key::ArrowLeft]);
        assert_eq!(menu.settings.render_scale, before - 5);
        menu.selected = 0;
        for _ in 0..3 {
            menu.controller_input(false, false, false, true, false, false);
        }
        assert_eq!(menu.settings_tab, SettingsTab::Audio);
        menu.selected = 1;
        menu.controller_input(false, false, true, false, false, false);
        assert_eq!(menu.settings.master_volume, 0.95);
        menu.selected = menu.setting_rows().len() - 1;
        menu.controller_input(false, false, false, false, true, false);
        assert_eq!(menu.settings, Settings::default());
    }
    #[test]
    fn mouse_arrows_adjust_both_directions_and_enter_changes_value_once() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.open_graphics();
        for _ in 0..4 {
            frame(&ctx, &mut menu, &[]);
        }
        for (left, expected) in [(true, 95), (false, 105)] {
            let resolution = menu.settings_controls.iter().find(|row| row.0 == 3);
            let (_, minus, plus) = *resolution.unwrap();
            let pos = if left { minus } else { plus }.center();
            for pressed in [None, Some(true), Some(false)] {
                let mut input = egui::RawInput {
                    screen_rect: Some(Rect::from_min_size(Pos2::ZERO, Vec2::new(1440.0, 900.0))),
                    focused: true,
                    ..Default::default()
                };
                input.events.push(egui::Event::PointerMoved(pos));
                if let Some(pressed) = pressed {
                    input.events.push(egui::Event::PointerButton {
                        pos,
                        button: egui::PointerButton::Primary,
                        pressed,
                        modifiers: egui::Modifiers::NONE,
                    });
                }
                let mut output = ctx.run_ui(input, |ui| {
                    menu.draw(ui.ctx(), [0.0; 3], false, None, 0.0, 0.0, &[]);
                });
                output.textures_delta.clear();
            }
            assert_eq!(menu.settings.render_scale, expected);
            assert_eq!(menu.selected, 3);
            if left {
                frame(&ctx, &mut menu, &[egui::Key::Enter]);
                assert_eq!(menu.settings.render_scale, 100, "Enter adjusted twice");
                frame(&ctx, &mut menu, &[]);
            }
        }
    }
    #[test]
    fn mouse_wheel_scroll_does_not_snap_back_to_selected_setting() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.open_graphics();
        let mut scroll_after_wheel = 0.0;
        for frame_index in 0..40 {
            let mut input = egui::RawInput {
                screen_rect: Some(Rect::from_min_size(Pos2::ZERO, Vec2::new(800.0, 600.0))),
                time: Some(frame_index as f64 / 60.0),
                focused: true,
                ..Default::default()
            };
            input
                .events
                .push(egui::Event::PointerMoved(Pos2::new(300.0, 340.0)));
            if frame_index == 3 {
                input.events.push(egui::Event::MouseWheel {
                    unit: egui::MouseWheelUnit::Point,
                    phase: egui::TouchPhase::Move,
                    delta: Vec2::new(0.0, -160.0),
                    modifiers: egui::Modifiers::NONE,
                });
            }
            let mut output = ctx.run_ui(input, |ui| {
                menu.draw(ui.ctx(), [0.0; 3], false, None, 0.0, 0.0, &[]);
            });
            output.textures_delta.clear();
            if frame_index == 20 {
                scroll_after_wheel = menu.settings_scroll_offset;
            }
        }
        assert!(
            scroll_after_wheel > 30.0,
            "wheel did not scroll the list: {scroll_after_wheel}"
        );
        assert!(
            menu.settings_scroll_offset >= scroll_after_wheel - 1.0,
            "scroll snapped back"
        );
        assert_eq!(menu.selected, 1, "mouse wheel must not change selection");
    }
    #[test]
    fn wardrobe_keyboard_toggles_selected_clothing() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.clothes = vec![("Jacket".into(), true), ("Hat".into(), true)];
        menu.open(Page::Wardrobe);
        frame(&ctx, &mut menu, &[]);
        assert_eq!(
            frame(&ctx, &mut menu, &[egui::Key::Enter]),
            Some(Action::Clothing(0, false))
        );
        frame(&ctx, &mut menu, &[]);
        frame(&ctx, &mut menu, &[egui::Key::ArrowDown]);
        frame(&ctx, &mut menu, &[]);
        assert_eq!(
            frame(&ctx, &mut menu, &[egui::Key::Enter]),
            Some(Action::Clothing(1, false))
        );
    }
    fn frame_events(
        ctx: &egui::Context,
        menu: &mut Menu,
        events: Vec<egui::Event>,
    ) -> Option<Action> {
        let input = egui::RawInput {
            screen_rect: Some(Rect::from_min_size(Pos2::ZERO, Vec2::new(1440.0, 900.0))),
            focused: true,
            events,
            ..Default::default()
        };
        let mut action = None;
        let mut output = ctx.run_ui(input, |ui| {
            action = menu.draw(
                ui.ctx(),
                [2500.0, -1670.0, 14.0],
                false,
                Some(20.0),
                0.0,
                0.0,
                &[],
            );
        });
        output.textures_delta.clear();
        action
    }
    #[test]
    fn pause_map_places_and_removes_a_waypoint_and_travels() {
        let ctx = egui::Context::default();
        let mut menu = Menu::new(&ctx, Vec::new());
        menu.has_played = true;
        menu.open(Page::Map);
        frame(&ctx, &mut menu, &[]);
        let (center, zoom) = menu.map_view.unwrap();
        assert_eq!(center, [2500.0, -1670.0]);
        let click = Pos2::new(900.0, 500.0);
        let button = |pressed| egui::Event::PointerButton {
            pos: click,
            button: egui::PointerButton::Secondary,
            pressed,
            modifiers: egui::Modifiers::NONE,
        };
        frame_events(&ctx, &mut menu, vec![egui::Event::PointerMoved(click)]);
        frame_events(&ctx, &mut menu, vec![button(true)]);
        frame_events(&ctx, &mut menu, vec![button(false)]);
        let waypoint = menu.waypoint.expect("right-click places a waypoint");
        assert!(waypoint[0].is_finite() && waypoint[1].is_finite());
        // The same spot again removes it; Backspace removes it too.
        frame_events(&ctx, &mut menu, vec![button(true)]);
        frame_events(&ctx, &mut menu, vec![button(false)]);
        assert_eq!(menu.waypoint, None);
        menu.waypoint = Some([0.0, 0.0]);
        frame(&ctx, &mut menu, &[egui::Key::Backspace]);
        assert_eq!(menu.waypoint, None);
        assert_eq!(
            frame(&ctx, &mut menu, &[egui::Key::Num3]),
            Some(Action::Teleport(2))
        );
        // PageUp zooms in around the centre.
        frame(&ctx, &mut menu, &[egui::Key::PageUp]);
        assert!(menu.map_view.unwrap().1 >= zoom);
        // Back in the game: the radar draws blips, the waypoint and a route.
        menu.waypoint = Some([2600.0, -1600.0]);
        menu.overlay = MapOverlay {
            blips: vec![MapBlip {
                position: [5000.0, 0.0],
                color: blip_color(5),
                label: Some("Far away".into()),
                route: true,
                short_range: false,
                radius: 0.0,
            }],
            route: vec![[2500.0, -1670.0], [2600.0, -1670.0], [2600.0, -1600.0]],
            route_color: WAYPOINT,
        };
        frame_events(&ctx, &mut menu, Vec::new());
        menu.page = None;
        frame_events(&ctx, &mut menu, Vec::new());
        assert!(menu.radar_range > 260.0);
    }
    #[test]
    fn radar_helpers_clip_lines_and_pull_blips_to_the_edge() {
        let area = Rect::from_min_max(Pos2::new(0.0, 0.0), Pos2::new(100.0, 50.0));
        let centre = Pos2::new(50.0, 50.0);
        let pieces = clip_line_circle(
            &[Pos2::new(-100.0, 50.0), Pos2::new(200.0, 50.0)],
            centre,
            20.0,
        );
        assert_eq!(pieces.len(), 1);
        assert!((pieces[0][0].x - 30.0).abs() < 1e-3 && (pieces[0][1].x - 70.0).abs() < 1e-3);
        assert!(
            clip_line_circle(&[Pos2::new(0.0, 0.0), Pos2::new(10.0, 0.0)], centre, 20.0).is_empty()
        );
        let pieces = clip_line(&[Pos2::new(10.0, 10.0), Pos2::new(300.0, 10.0)], area);
        assert!(!pieces.is_empty());
        assert!(pieces.iter().flatten().all(|p| area.contains(*p)));
        assert!(radar_range(None, 1.0) < radar_range(Some(5.0), 1.0));
        assert!(radar_range(Some(30.0), 1.0) < radar_range(Some(-45.0), 1.0));
        assert_eq!(radar_range(Some(90.0), 2.0), radar_range(Some(45.0), 2.0));
        assert_eq!(blip_color(5), blip_color(46));
        assert_eq!(blip_color(999), blip_color(0));
    }
}
