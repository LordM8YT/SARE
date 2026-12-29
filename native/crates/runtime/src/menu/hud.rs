//! What you see while playing: the status card, speed, and the banners.
use super::*;
use ui_theme::semibold;

const HEALTH: Color32 = Color32::from_rgb(226, 88, 82);

impl Menu {
    /// Everything about you and your session in one card at the top right.
    pub(super) fn status_hud(&self, ctx: &egui::Context, scale: f32, fps: f32) {
        // A script shows the rest.
        let little = self.script_hides_status;
        let armed = (self.weapon_hud.as_ref()).filter(|w| !little || w.1 > 0 || w.2 > 0 || w.4);
        if little && armed.is_none() && self.wanted.0 == 0 && self.ride_status.is_empty() {
            return;
        }
        egui::Area::new("sare-status".into())
            .anchor(egui::Align2::RIGHT_TOP, Vec2::new(-28.0, 26.0))
            .interactable(false)
            .show(ctx, |ui| {
                look::glass(scale).show(ui, |ui| {
                    ui.set_width(190.0 * scale);
                    ui.spacing_mut().item_spacing.y = 7.0 * scale;
                    ui.spacing_mut().interact_size.y = 0.0;
                    let small = |text: String| RichText::new(text).size(13.0 * scale);
                    // One line with something at each end.
                    let line = |ui: &mut egui::Ui, left: RichText, right: RichText| {
                        ui.horizontal(|ui| {
                            ui.label(left);
                            ui.with_layout(
                                egui::Layout::right_to_left(egui::Align::Center),
                                |ui| ui.label(right),
                            );
                        });
                    };
                    let session = if self.network_active {
                        small(format!("{} online", self.network_players.len()))
                            .color(ui_theme::SUCCESS)
                    } else if self.settings.show_fps {
                        small(format!("{fps:.0} FPS")).color(MUTED)
                    } else {
                        small(String::new())
                    };
                    if !little {
                        let clock = format!("{:02}:{:02}", self.clock.0, self.clock.1);
                        let clock = RichText::new(clock).font(semibold(20.0 * scale));
                        line(ui, clock.color(WHITE), session);
                    }
                    if self.network_active && !little {
                        let mut status = self.network_status.clone();
                        if self.settings.show_fps {
                            status += &format!(" | {fps:.0} FPS");
                        }
                        ui.label(small(status).color(MUTED));
                    }
                    if self.wanted.0 > 0 {
                        let blink = ctx.input(|input| input.time * 3.0).fract() < 0.5;
                        wanted_stars(ui, self.wanted.0, self.wanted.1 && blink, scale);
                        if self.wanted.1 {
                            ctx.request_repaint();
                        }
                    }
                    match self.health_hud.filter(|_| !little) {
                        Some((_, _, true)) => {
                            ui.label(
                                RichText::new("WASTED")
                                    .font(semibold(22.0 * scale))
                                    .color(HEALTH),
                            );
                            ui.label(small("Respawning…".into()).color(MUTED));
                        }
                        Some((health, max, false)) => {
                            line(
                                ui,
                                small("Health".into()).color(MUTED),
                                small(format!("{health:.0}")).color(WHITE),
                            );
                            let size = Vec2::new(ui.available_width(), 6.0 * scale);
                            let (bar, _) = ui.allocate_exact_size(size, Sense::hover());
                            let mut filled = bar;
                            filled.set_width(bar.width() * (health / max.max(1.0)).clamp(0.0, 1.0));
                            let round = bar.height() / 2.0;
                            ui.painter()
                                .rect_filled(bar, round, Color32::from_white_alpha(38));
                            ui.painter().rect_filled(filled, round, HEALTH);
                        }
                        None => {}
                    }
                    if let Some((name, loaded, spare, _, reloading)) = armed {
                        // Fists and melee weapons have no ammunition to count.
                        let ammo = if *reloading {
                            small("Reloading…".into()).color(GOLD)
                        } else if *loaded > 0 || *spare > 0 {
                            RichText::new(format!("{loaded} / {spare}"))
                                .font(semibold(17.0 * scale))
                                .color(WHITE)
                        } else {
                            small(String::new())
                        };
                        line(ui, small(name.clone()).color(MUTED), ammo);
                    }
                    if self.network_active && !self.ride_status.is_empty() {
                        ui.label(small(self.ride_status.clone()).color(GOLD));
                    }
                });
            });
    }

    /// The speed at the bottom right, in a card that keeps its width.
    /// Who talks right now, down the right side.
    fn voice_lines(&self) -> Vec<(&str, Color32)> {
        let mut lines = Vec::new();
        if let Some(problem) = &self.voice.problem {
            lines.push((problem.as_str(), HEALTH));
        } else if self.voice.talking {
            lines.push(("You", ui_theme::SUCCESS));
        }
        let others = self.voice.others.iter().take(6);
        lines.extend(others.map(|name| (name.as_str(), WHITE)));
        lines
    }
    pub(super) fn voice_hud(&self, ctx: &egui::Context, scale: f32) {
        let lines = self.voice_lines();
        if lines.is_empty() {
            return;
        }
        egui::Area::new("sare-voice".into())
            .anchor(egui::Align2::RIGHT_CENTER, Vec2::new(-28.0, 0.0))
            .interactable(false)
            .show(ctx, |ui| {
                look::glass(scale).show(ui, |ui| {
                    ui.spacing_mut().item_spacing.y = 5.0 * scale;
                    ui.spacing_mut().interact_size.y = 0.0;
                    for (name, color) in lines {
                        ui.horizontal(|ui| {
                            let size = Vec2::splat(13.0 * scale);
                            let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
                            sound_waves(ui.painter(), rect, color);
                            ui.label(RichText::new(name).size(13.0 * scale).color(color));
                        });
                    }
                });
            });
    }

    pub(super) fn speedometer(&self, ctx: &egui::Context, scale: f32, speed: f32) {
        egui::Area::new("freeroam-speedometer".into())
            .anchor(egui::Align2::RIGHT_BOTTOM, Vec2::new(-28.0, -28.0))
            .interactable(false)
            .show(ctx, |ui| {
                look::glass(scale).show(ui, |ui| {
                    let size = Vec2::new(118.0, 42.0) * scale;
                    let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
                    let unit = rect.right() - 40.0 * scale;
                    ui.painter().text(
                        Pos2::new(unit - 8.0 * scale, rect.center().y),
                        egui::Align2::RIGHT_CENTER,
                        format!("{:.0}", speed.abs() * 3.6),
                        ui_theme::display(38.0 * scale),
                        WHITE,
                    );
                    ui.painter().text(
                        Pos2::new(unit, rect.bottom() - 6.0 * scale),
                        egui::Align2::LEFT_BOTTOM,
                        "km/h",
                        FontId::proportional(13.0 * scale),
                        MUTED,
                    );
                    if speed < -0.1 {
                        ui.painter().text(
                            Pos2::new(unit, rect.top() + 4.0 * scale),
                            egui::Align2::LEFT_TOP,
                            "R",
                            semibold(14.0 * scale),
                            GOLD,
                        );
                    }
                });
            });
    }

    /// "BUSTED" across the screen for a few seconds after an arrest, over a
    /// darkening, the way SA cuts away from the arrest.
    /// A red box at the top while the world is missing, so an empty map
    /// never looks like a silent hang. The details are in sare-runtime.log.
    pub(super) fn world_error_banner(&self, ctx: &egui::Context, scale: f32) {
        let Some(error) = &self.world_error else {
            return;
        };
        let screen = ctx.content_rect();
        let white = egui::Color32::WHITE;
        egui::Area::new("world-error".into())
            .anchor(egui::Align2::CENTER_TOP, egui::vec2(0.0, 24.0 * scale))
            .order(egui::Order::Foreground)
            .interactable(false)
            .show(ctx, |ui| {
                egui::Frame::new()
                    .fill(egui::Color32::from_rgba_unmultiplied(120, 20, 20, 230))
                    .corner_radius(6)
                    .inner_margin(12.0 * scale)
                    .show(ui, |ui| {
                        ui.set_max_width((screen.width() * 0.7).max(200.0));
                        ui.label(
                            egui::RichText::new("The map could not be loaded")
                                .size(18.0 * scale)
                                .strong()
                                .color(white),
                        );
                        ui.label(egui::RichText::new(error).size(14.0 * scale).color(white));
                    });
            });
    }
    pub(super) fn busted_banner(&mut self, ctx: &egui::Context, scale: f32) {
        let now = ctx.input(|input| input.time);
        if std::mem::take(&mut self.busted) {
            self.busted_at = Some(now);
        }
        let Some(age) = self.busted_at.map(|at| now - at) else {
            return;
        };
        if age > BUSTED_SECONDS {
            self.busted_at = None;
            return;
        }
        let fade = ((BUSTED_SECONDS - age) / 0.8)
            .min(age / 0.3)
            .clamp(0.0, 1.0) as f32;
        let screen = ctx.content_rect();
        ctx.layer_painter(egui::LayerId::new(
            egui::Order::Background,
            "busted-shade".into(),
        ))
        .rect_filled(screen, 0.0, Color32::from_black_alpha((150.0 * fade) as u8));
        egui::Area::new("busted".into())
            .anchor(egui::Align2::CENTER_CENTER, Vec2::ZERO)
            .interactable(false)
            .show(ctx, |ui| {
                outlined_text(
                    ui,
                    "BUSTED",
                    ui_theme::title(76.0 * scale),
                    GOLD.gamma_multiply(fade),
                );
            });
        ctx.request_repaint();
    }
}

/// Most wanted stars (`wanted::MAX_LEVEL`; the menu is also built without
/// the game around it).
const STARS: u8 = 6;
/// Seconds the busted banner stays up.
const BUSTED_SECONDS: f64 = 4.0;

/// A row of six stars, the first `level` lit. Painted as shapes so they do
/// not depend on the font having a star glyph. `dim` blanks the lit ones,
/// for flashing.
/// A small loudspeaker's sound: a dot and two arcs.
fn sound_waves(painter: &egui::Painter, rect: Rect, color: Color32) {
    let from = rect.left_center() + Vec2::new(rect.width() * 0.15, 0.0);
    painter.circle_filled(from, rect.width() * 0.15, color);
    for radius in [0.45, 0.8] {
        let point = |i: i32| {
            let angle = i as f32 / 4.0 * 0.8;
            from + Vec2::new(angle.cos(), angle.sin()) * rect.width() * radius
        };
        let arc = (-4..=4).map(point).collect();
        let stroke = egui::Stroke::new(rect.width() * 0.12, color);
        painter.add(egui::Shape::line(arc, stroke));
    }
}
fn wanted_stars(ui: &mut egui::Ui, level: u8, dim: bool, scale: f32) {
    let size = 22.0 * scale;
    let (rect, _) =
        ui.allocate_exact_size(Vec2::new(size * f32::from(STARS), size), Sense::hover());
    let mut mesh = egui::Mesh::default();
    for star in 0..STARS {
        let lit = star < level && !dim;
        let color = if lit {
            GOLD
        } else {
            Color32::from_rgba_unmultiplied(255, 255, 255, 40)
        };
        let center = Pos2::new(
            rect.left() + size * (f32::from(star) + 0.5),
            rect.center().y,
        );
        let points: Vec<Pos2> = (0..10)
            .map(|i| {
                let angle = std::f32::consts::PI * (i as f32 / 5.0 - 0.5);
                let radius = if i % 2 == 0 { 0.45 } else { 0.19 } * size;
                center + Vec2::new(angle.cos(), angle.sin()) * radius
            })
            .collect();
        let base = mesh.vertices.len() as u32;
        mesh.colored_vertex(center, color);
        for point in &points {
            mesh.colored_vertex(*point, color);
        }
        for i in 0..10 {
            mesh.add_triangle(base, base + 1 + i, base + 1 + (i + 1) % 10);
        }
    }
    ui.painter().add(mesh);
}
