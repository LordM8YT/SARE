//! What client scripts do to the player's own game (`sa_lua::client::Wishes`):
//! keys they take away, their camera, markers in the world, and text,
//! rectangles and the black screen over it.
use super::{controller, State, ORIGIN};
use egui::{Color32, Pos2, Rect, Vec2};
use glam::{Mat4, Quat, Vec3, Vec4};
use sa_lua::client::{Camera, Draw, GameView, RayHit, Wishes};
use sa_scene::Vertex;
use std::{collections::HashSet, f32::consts::TAU};
use winit::keyboard::KeyCode;

/// Room for the markers of one frame.
pub(super) const MARKER_VERTICES: usize = 24_576;
/// Markers further away are not drawn.
const MARKER_RANGE: f32 = 250.0;
const SIDES: usize = 32;

/// What scripts want this frame and what they may know of the view.
#[derive(Default)]
pub(super) struct ScriptView {
    pub wishes: Wishes,
    pub markers: Vec<Vertex>,
    /// How far the mouse turned the view since scripts last ran, in degrees
    /// to the right and down.
    pub look: [f32; 2],
    /// Answers to scripts' rays.
    pub rays: Vec<(u32, Option<RayHit>)>,
    camera: Camera,
    projection: Mat4,
}

/// San Andreas world coordinates to the game's own, for points.
fn place([x, y, z]: [f32; 3]) -> Vec3 {
    Vec3::new(x - ORIGIN[0], z, ORIGIN[1] - y)
}
/// The same for directions.
fn direction([x, y, z]: [f32; 3]) -> Vec3 {
    Vec3::new(x, z, -y)
}
fn world_to_game() -> Mat4 {
    Mat4::from_cols(
        Vec4::X,
        Vec4::new(0.0, 0.0, -1.0, 0.0),
        Vec4::Y,
        Vec4::new(-ORIGIN[0], 0.0, ORIGIN[1], 1.0),
    )
}
/// GTA's rotation of a view that looks along `forward`.
fn rotation(forward: Vec3) -> [f32; 3] {
    let yaw = (-forward.x).atan2(-forward.z);
    [
        forward.y.clamp(-1.0, 1.0).asin().to_degrees(),
        0.0,
        yaw.to_degrees(),
    ]
}

impl State {
    /// The keys and pads that still reach the game: without the controls
    /// scripts disabled for this frame.
    pub(super) fn allowed_input(&self) -> (HashSet<KeyCode>, controller::Input) {
        let off = |controls: &[i64]| self.scripts.control_disabled(controls);
        let mut keys = self.keys.clone();
        let mut pad = self.gamepad;
        let mut take = |code: &[KeyCode], controls: &[i64]| {
            let off = off(controls);
            if off {
                keys.retain(|key| !code.contains(key));
            }
            off
        };
        use KeyCode::*;
        if self.driving {
            let gas = take(&[KeyW], &[71]);
            let brake = take(&[KeyS], &[72]);
            if gas && brake {
                pad.throttle = 0.0;
            }

            if take(&[KeyA], &[59, 63]) & take(&[KeyD], &[59, 64]) {
                pad.move_x = 0.0;
            }
            if take(&[Space], &[76]) {
                pad.handbrake = false;
            }
        } else {
            if take(&[KeyW], &[31, 32]) & take(&[KeyS], &[31, 33]) {
                pad.move_y = 0.0;
            }
            if take(&[KeyA], &[30, 34]) & take(&[KeyD], &[30, 35]) {
                pad.move_x = 0.0;
            }
            if take(&[Space], &[22]) {
                pad.jump = false;
            }
            if take(&[ShiftLeft, ShiftRight], &[21]) {
                pad.sprint = false;
            }
        }
        let car = self.pack.server_vehicle.filter(|_| self.driving);
        if car.is_some_and(|car| !self.scripts.vehicle_runs(car)) {
            // A script turned the engine off: it rolls and steers.
            keys.retain(|key| !matches!(key, KeyW | KeyS));
            pad.throttle = 0.0;
            pad.burnout = false;
        }
        (keys, pad)
    }
    pub(super) fn enter_exit_disabled(&self) -> bool {
        let control = if self.driving || self.passenger.is_some() {
            75
        } else {
            23
        };
        self.scripts.control_disabled(&[control])
    }
    pub(super) fn look_disabled(&self) -> bool {
        self.scripts.control_disabled(&[1])
    }
    /// Turn the player and their view, in degrees.
    pub(super) fn face(&mut self, heading: f32) {
        self.yaw = heading.to_radians();
        self.ped_yaw = self.yaw;
    }
    /// On the ground: dead, or a script says so.
    pub(super) fn lying(&self) -> bool {
        !self.driving && (self.dead || self.script_view.wishes.lying)
    }
    /// The car this player drives stands still for a script.
    pub(super) fn car_frozen(&self) -> bool {
        self.script_view.wishes.frozen
            || self.script_view.wishes.frozen_vehicle.is_some()
                && self.script_view.wishes.frozen_vehicle == self.pack.server_vehicle
            || (self.pack.server_vehicle).is_some_and(|car| self.scripts.vehicle_frozen(car))
    }
    pub(super) fn script_game(&self) -> GameView {
        let (health, max_health) = self.health.unwrap_or((100.0, 100.0));
        GameView {
            clock: match self.menu.settings.fixed_hour {
                Some(hour) => (hour.into(), 0),
                None => self.daycycle.clock(),
            },
            health,
            max_health,
            dead: self.dead,
            armour: self.armour,
            hit: self.hit,
            paused: self.menu.page.is_some(),
            look: self.script_view.look,
            screen: [self.size.width as f32, self.size.height as f32],
            camera: self.script_view.camera,
            projection: self.script_view.projection.to_cols_array(),
            vehicle: self
                .pack
                .server_vehicle
                .filter(|_| self.driving)
                .unwrap_or(0),
            waypoint: self.menu.waypoint,
            vehicle_health: self.car.as_ref().map_or(0.0, |(car, _)| car.damage.health),
            swimming: !self.driving
                && (self.player.as_ref().zip(self.water.as_ref()))
                    .is_some_and(|(player, water)| player.swimming(water, ORIGIN)),
        }
    }
    /// Follow scripts' rays through the world.
    pub(super) fn cast_script_rays(&mut self) {
        let world = self.collision.as_ref();
        let rays = self.script_view.wishes.rays.iter();
        let rays = rays.map(|(id, from, to)| {
            let from = place(*from);
            let hit = world.and_then(|world| world.ray(from, place(*to) - from));
            (*id, hit.map(|(at, n)| (at, [n.x, -n.z, n.y])))
        });
        self.script_view.rays = rays.collect();
    }
    /// Move the view to a script's camera. Returns the eye, what it looks
    /// at, which way is up and the field of view.
    pub(super) fn scripted_camera(
        &self,
        eye: Vec3,
        target: Vec3,
        fov: f32,
    ) -> (Vec3, Vec3, Vec3, f32) {
        let Some((camera, share)) = self.script_view.wishes.camera else {
            return (eye, target, Vec3::Y, fov);
        };
        let mut camera = camera;
        // Straight up or down has no way that is up.
        camera.rotation[0] = camera.rotation[0].clamp(-89.5, 89.5);
        let ahead = direction(camera.forward());
        let share = share * share * (3.0 - 2.0 * share);
        let from = (target - eye).normalize_or(ahead);
        let ahead = from.lerp(ahead, share).normalize_or(ahead);
        let eye = eye.lerp(place(camera.position), share);
        let roll = (camera.rotation[1] * share).to_radians();
        let up = Quat::from_axis_angle(ahead, roll) * Vec3::Y;
        (eye, eye + ahead, up, fov + (camera.fov - fov) * share)
    }
    /// Remember the view for scripts, and shape the markers for it.
    pub(super) fn follow_view(&mut self, eye: Vec3, target: Vec3, fov: f32, projection: Mat4) {
        let forward = (target - eye).normalize_or(Vec3::NEG_Z);
        self.script_view.camera = Camera {
            position: [ORIGIN[0] + eye.x, ORIGIN[1] - eye.z, eye.y],
            rotation: rotation(forward),
            fov,
        };
        self.script_view.projection = projection * world_to_game();
        let seconds = self.started.elapsed().as_secs_f32();
        self.script_view.markers = shapes(&self.script_view.wishes.draws, eye, seconds);
    }
    /// Text, rectangles and the black screen, under the HUD and the chat.
    pub(super) fn draw_script_screen(&self, ctx: &egui::Context) {
        let wishes = &self.script_view.wishes;
        if wishes.draws.is_empty() && wishes.darkness <= 0.0 {
            return;
        }
        let screen = ctx.content_rect();
        let layer = egui::LayerId::new(egui::Order::Background, "script-screen".into());
        let painter = ctx.layer_painter(layer);
        let at = |[x, y]: [f32; 2]| screen.min + Vec2::new(x, y) * screen.size();
        for draw in &wishes.draws {
            match draw {
                Draw::Rect {
                    at: middle,
                    size,
                    color,
                } => {
                    let size = Vec2::from(*size) * screen.size();
                    let rect = Rect::from_center_size(at(*middle), size);
                    painter.rect_filled(rect, 0.0, paint(*color));
                }
                Draw::Text {
                    text,
                    at: place,
                    scale,
                    color,
                    centred,
                    shadow,
                } => {
                    let size = (scale * 0.05 * screen.height()).max(1.0);
                    write(
                        &painter,
                        at(*place),
                        text,
                        size,
                        paint(*color),
                        *centred,
                        *shadow,
                    );
                }
                Draw::Line { .. } | Draw::Marker { .. } => {}
            }
        }
        if wishes.darkness > 0.0 {
            let black = Color32::from_black_alpha((wishes.darkness * 255.0) as u8);
            painter.rect_filled(screen, 0.0, black);
        }
    }
}

fn paint([r, g, b, a]: [u8; 4]) -> Color32 {
    Color32::from_rgba_unmultiplied(r, g, b, a)
}
/// GTA's colour codes: `~r~` and friends, `~s~` back to the text's own
/// colour and `~n~` for a new line. Unknown ones are left out.
fn colored(text: &str, own: Color32) -> Vec<(String, Color32)> {
    let mut pieces = vec![(String::new(), own)];
    for (i, part) in text.split('~').enumerate() {
        let last = pieces.last_mut().unwrap();
        // Between two marks, and short: a code. Anything else is text.
        if i % 2 == 0 || part.len() > 24 || part.contains(' ') {
            last.0.push_str(part);
            continue;
        }
        let alpha = own.a();
        let tint = |r, g, b| Color32::from_rgba_unmultiplied(r, g, b, alpha);
        let color = match part {
            "n" => {
                last.0.push('\n');
                continue;
            }
            "r" => tint(224, 50, 50),
            "g" => tint(114, 204, 114),
            "b" => tint(93, 182, 229),
            "y" => tint(240, 200, 80),
            "p" => tint(132, 102, 226),
            "o" => tint(255, 133, 85),
            "c" => tint(140, 140, 140),
            "m" => tint(100, 100, 100),
            "u" => tint(0, 0, 0),
            "w" => tint(240, 240, 240),
            "s" => own,
            _ => continue,
        };
        pieces.push((String::new(), color));
    }
    pieces.retain(|(text, _)| !text.is_empty());
    pieces
}
fn write(
    painter: &egui::Painter,
    at: Pos2,
    text: &str,
    size: f32,
    color: Color32,
    centred: bool,
    shadow: bool,
) {
    let mut job = egui::text::LayoutJob::default();
    if centred {
        job.halign = egui::Align::Center;
    }
    for (piece, color) in colored(text, color) {
        let font = crate::ui_theme::semibold(size);
        job.append(&piece, 0.0, egui::TextFormat::simple(font, color));
    }
    let galley = painter.layout_job(job);
    if shadow {
        let dark = Color32::from_black_alpha(color.a());
        let down = Vec2::splat((size / 14.0).max(1.0));
        painter.galley_with_override_text_color(at + down, galley.clone(), dark);
    }
    painter.galley(at, galley, color);
}

/// Triangles for the markers and lines near the eye.
fn shapes(draws: &[Draw], eye: Vec3, seconds: f32) -> Vec<Vertex> {
    let mut out = Vec::new();
    for draw in draws {
        match draw {
            Draw::Line { from, to, color } => {
                let (from, to) = (place(*from), place(*to));
                let side = (to - from).cross(eye - from).normalize_or(Vec3::Y);
                // About as thin far away as close by.
                let wide = |at: Vec3| side * (0.002 * at.distance(eye)).clamp(0.004, 0.1);
                let corners = [
                    from - wide(from),
                    from + wide(from),
                    to + wide(to),
                    to - wide(to),
                ];
                quad(&mut out, corners, [light(*color); 4]);
            }
            Draw::Marker { at, .. } if place(*at).distance(eye) < MARKER_RANGE => {
                marker(&mut out, draw, eye, seconds);
            }
            _ => {}
        }
    }
    out.truncate(MARKER_VERTICES);
    out
}
/// The scene is drawn in linear light.
fn light(color: [u8; 4]) -> [f32; 4] {
    let [r, g, b, a] = color.map(|c| f32::from(c) / 255.0);
    [r.powf(2.2), g.powf(2.2), b.powf(2.2), a]
}
fn quad(out: &mut Vec<Vertex>, corners: [Vec3; 4], colors: [[f32; 4]; 4]) {
    for i in [0, 1, 2, 0, 2, 3] {
        out.push(Vertex {
            position: corners[i].to_array(),
            uv: [0.0; 2],
            color: colors[i],
        });
    }
}
/// One marker. FiveM has 44 types; those that show a place look as there,
/// and the symbols become an arrow that points down.
fn marker(out: &mut Vec<Vertex>, draw: &Draw, eye: Vec3, seconds: f32) {
    let Draw::Marker {
        kind,
        at,
        rotation,
        scale,
        color,
        bob,
        face_camera,
        spin,
    } = draw
    else {
        return;
    };
    let mut at = place(*at);
    if *bob {
        at.y += (seconds * 3.0).sin() * 0.15;
    }
    let [pitch, roll, mut yaw] = rotation.map(f32::to_radians);
    if *face_camera {
        yaw = (-(eye.x - at.x)).atan2(-(eye.z - at.z));
    }
    if *spin {
        yaw += seconds * 2.0;
    }
    // World axes: x east, y north, z up, turned the way GTA does.
    let turn =
        Quat::from_rotation_z(yaw) * Quat::from_rotation_x(pitch) * Quat::from_rotation_y(roll);
    let size = Vec3::from_array(*scale);
    let spot =
        |x: f32, y: f32, z: f32| at + direction((turn * (Vec3::new(x, y, z) * size)).to_array());
    let full = light(*color);
    let faint = [full[0], full[1], full[2], full[3] * 0.1];
    let round = |i: usize| {
        let (sin, cos) = (i as f32 / SIDES as f32 * TAU).sin_cos();
        (cos * 0.5, sin * 0.5)
    };
    for i in 0..SIDES {
        let ((x, y), (x2, y2)) = (round(i), round(i + 1));
        match kind {
            // A pillar of light that stands on its place.
            1 => quad(
                out,
                [
                    spot(x, y, 0.0),
                    spot(x2, y2, 0.0),
                    spot(x2, y2, 1.0),
                    spot(x, y, 1.0),
                ],
                [full, full, faint, faint],
            ),
            // Rings and discs on the ground.
            23 | 25 | 26 | 27 => {
                let inner = if *kind == 23 { 0.0 } else { 0.86 };
                quad(
                    out,
                    [
                        spot(x * inner, y * inner, 0.0),
                        spot(x, y, 0.0),
                        spot(x2, y2, 0.0),
                        spot(x2 * inner, y2 * inner, 0.0),
                    ],
                    [full; 4],
                );
            }
            // An upright ring.
            6 | 24 => quad(
                out,
                [
                    spot(x * 0.86, 0.0, y * 0.86),
                    spot(x, 0.0, y),
                    spot(x2, 0.0, y2),
                    spot(x2 * 0.86, 0.0, y2 * 0.86),
                ],
                [full; 4],
            ),
            28 => {
                const ROWS: usize = 12;
                for row in 0..ROWS {
                    let ring = |r: usize| {
                        let (sin, cos) = (r as f32 / ROWS as f32 * TAU / 2.0).sin_cos();
                        (sin * 2.0, cos)
                    };
                    let ((w, z), (w2, z2)) = (ring(row), ring(row + 1));
                    quad(
                        out,
                        [
                            spot(x * w, y * w, z),
                            spot(x2 * w, y2 * w, z),
                            spot(x2 * w2, y2 * w2, z2),
                            spot(x * w2, y * w2, z2),
                        ],
                        [full; 4],
                    );
                }
            }
            _ => quad(
                out,
                [
                    spot(0.0, 0.0, -0.5),
                    spot(x, y, 0.5),
                    spot(x2, y2, 0.5),
                    spot(0.0, 0.0, 0.5),
                ],
                [full; 4],
            ),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_camera_looks_the_same_way_in_both_worlds() {
        for turn in [[0.0, 0.0, 0.0], [10.0, 0.0, 90.0], [-40.0, 0.0, -135.0]] {
            let camera = Camera {
                rotation: turn,
                ..Camera::default()
            };
            let back = rotation(direction(camera.forward()));
            for (a, b) in turn.iter().zip(back) {
                assert!((a - b).abs() < 0.01, "{turn:?} {back:?}");
            }
        }
        let at = [2500.0, -1700.0, 12.0];
        let same = world_to_game().transform_point3(Vec3::from_array(at));
        assert!(same.distance(place(at)) < 0.001);
    }
    #[test]
    fn markers_stand_on_their_place() {
        let marker = |kind| Draw::Marker {
            kind,
            at: [2500.0, -1700.0, 10.0],
            rotation: [0.0; 3],
            scale: [2.0, 2.0, 3.0],
            color: [255, 0, 0, 100],
            bob: false,
            face_camera: false,
            spin: false,
        };
        let eye = place([2500.0, -1710.0, 11.0]);
        let height = |kind| {
            let out = shapes(&[marker(kind)], eye, 0.0);
            assert!(!out.is_empty() && out.len().is_multiple_of(3));
            let up = |v: &Vertex| v.position[1];
            let low = out.iter().map(up).fold(f32::MAX, f32::min);
            let high = out.iter().map(up).fold(f32::MIN, f32::max);
            (low, high)
        };
        assert_eq!(height(1), (10.0, 13.0));
        assert_eq!(height(25), (10.0, 10.0));
        let far = place([2500.0, -2700.0, 11.0]);
        assert!(shapes(&[marker(1)], far, 0.0).is_empty());
        let many = vec![marker(28); 512];
        assert!(shapes(&many, eye, 0.0).len() <= MARKER_VERTICES);
    }
    #[test]
    fn color_codes_do_not_show() {
        let own = Color32::WHITE;
        let read = |text: &str| -> Vec<String> {
            colored(text, own).into_iter().map(|(t, _)| t).collect()
        };
        assert_eq!(read("[~g~E~w~] Open~n~now"), ["[", "E", "] Open\nnow"]);
        assert_eq!(read("5 ~ 6"), ["5  6"]);
        assert_eq!(colored("~r~a~s~b", own)[1].1, own);
    }
}
