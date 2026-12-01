//! Script UI drawn with the game's own egui widgets: notifications, text UI,
//! progress bar, context menu and input dialog. Scripts only supply text and
//! choices (see `sa_lua::ui`), never markup or code.
use egui::{Color32, RichText, Sense};
use sa_lua::{
    client::Host,
    ui::{Kind, RowKind, Ui},
};
use serde_json::Value as Json;

pub enum Action {
    Select(usize),
    CloseContext,
    /// Confirmed values, or `None` when cancelled.
    Submit(Option<Vec<Json>>),
}

pub fn apply(host: &mut Host, actions: Vec<Action>) {
    for action in actions {
        match action {
            Action::Select(index) => host.select_context(index),
            Action::CloseContext => host.close_context(),
            Action::Submit(values) => host.submit_dialog(values),
        }
    }
}

use crate::ui_theme::{ACCENT, MUTED, SURFACE, SURFACE_HIGH, TEXT};
use egui::{Pos2, Rect, Stroke, Vec2};

/// The card every script UI sits on: a dark, slightly see-through surface.
fn card(scale: f32) -> egui::Frame {
    egui::Frame::new()
        .fill(Color32::from_rgba_unmultiplied(
            SURFACE.r(),
            SURFACE.g(),
            SURFACE.b(),
            236,
        ))
        .stroke(Stroke::new(1.0, SURFACE_HIGH))
        .inner_margin(egui::Margin {
            left: (16.0 * scale) as i8,
            right: (14.0 * scale) as i8,
            top: (11.0 * scale) as i8,
            bottom: (11.0 * scale) as i8,
        })
        .corner_radius(8)
        .shadow(egui::Shadow {
            offset: [0, 4],
            blur: 14,
            spread: 0,
            color: Color32::from_black_alpha(110),
        })
}
/// The coloured strip down a card's left edge.
fn strip(ui: &egui::Ui, rect: Rect, colour: Color32, scale: f32) {
    let bar = Rect::from_min_max(
        rect.left_top() + Vec2::new(0.0, 6.0 * scale),
        Pos2::new(rect.left() + 3.5 * scale, rect.bottom() - 6.0 * scale),
    );
    ui.painter().rect_filled(bar, 2.0, colour);
}
fn accent(kind: Kind) -> Color32 {
    match kind {
        Kind::Inform => Color32::from_rgb(110, 170, 255),
        Kind::Success => Color32::from_rgb(110, 210, 120),
        Kind::Warning => Color32::from_rgb(240, 190, 80),
        Kind::Error => Color32::from_rgb(235, 90, 80),
    }
}
/// A round badge with the kind's symbol, drawn with lines so it needs no
/// icon font.
fn badge(ui: &mut egui::Ui, kind: Kind, scale: f32) {
    let size = 26.0 * scale;
    let (rect, _) = ui.allocate_exact_size(Vec2::splat(size), Sense::hover());
    let c = rect.center();
    let colour = accent(kind);
    let p = ui.painter();
    p.circle_filled(c, size / 2.0, colour.gamma_multiply(0.22));
    p.circle_stroke(c, size / 2.0 - 0.5, Stroke::new(1.5 * scale, colour));
    let line = Stroke::new(2.2 * scale, colour);
    let u = size / 26.0;
    match kind {
        Kind::Inform => {
            p.circle_filled(c + Vec2::new(0.0, -5.5 * u), 1.6 * u, colour);
            p.line_segment(
                [c + Vec2::new(0.0, -1.5 * u), c + Vec2::new(0.0, 6.0 * u)],
                line,
            );
        }
        Kind::Success => {
            p.line(
                vec![
                    c + Vec2::new(-5.5, 0.5) * u,
                    c + Vec2::new(-1.5, 4.5) * u,
                    c + Vec2::new(6.0, -4.0) * u,
                ],
                line,
            );
        }
        Kind::Warning => {
            p.line_segment(
                [c + Vec2::new(0.0, -6.0 * u), c + Vec2::new(0.0, 2.0 * u)],
                line,
            );
            p.circle_filled(c + Vec2::new(0.0, 6.0 * u), 1.6 * u, colour);
        }
        Kind::Error => {
            p.line_segment(
                [c + Vec2::new(-4.5, -4.5) * u, c + Vec2::new(4.5, 4.5) * u],
                line,
            );
            p.line_segment(
                [c + Vec2::new(4.5, -4.5) * u, c + Vec2::new(-4.5, 4.5) * u],
                line,
            );
        }
    }
}
/// A key cap, like the pause menu's control hints.
fn key_cap(ui: &mut egui::Ui, key: &str, scale: f32) -> egui::Response {
    egui::Frame::new()
        .fill(ACCENT)
        .corner_radius(4)
        .inner_margin(egui::Margin::symmetric(
            (7.0 * scale) as i8,
            (2.0 * scale) as i8,
        ))
        .show(ui, |ui| {
            ui.label(
                RichText::new(key)
                    .font(egui::FontId::proportional(13.0 * scale))
                    .strong()
                    .color(Color32::from_rgb(20, 22, 26)),
            )
        })
        .response
}
/// A hint line such as `[E] Open the bank`: its key and the rest, or no
/// key when the line does not start with one.
pub(crate) fn split_key(line: &str) -> (Option<&str>, &str) {
    let trimmed = line.trim_start();
    if let Some(rest) = trimmed.strip_prefix('[') {
        if let Some(end) = rest.find(']') {
            let key = rest[..end].trim();
            if !key.is_empty() && key.chars().count() <= 12 {
                return (
                    Some(key),
                    rest[end + 1..].trim_start_matches([' ', '-', ':']),
                );
            }
        }
    }
    (None, line)
}
/// Eases 0 -> 1 over `ms` milliseconds from `since`.
fn ease_in(now: i64, since: i64, ms: f32) -> f32 {
    let t = ((now - since) as f32 / ms).clamp(0.0, 1.0);
    1.0 - (1.0 - t).powi(3)
}

/// Number rows are edited as text and returned as numbers.
fn number(value: &Json) -> Json {
    match value {
        Json::String(text) => match text.trim().parse::<f64>() {
            Ok(n) if n.fract() == 0.0 && n.abs() < 9e15 => Json::from(n as i64),
            Ok(n) if n.is_finite() => Json::from(n),
            _ => Json::Null,
        },
        other => other.clone(),
    }
}

pub fn draw(ctx: &egui::Context, host: &Host, scale: f32) -> Vec<Action> {
    let now = host.now_ms();
    let mut actions = Vec::new();
    let mut ui_state = host.ui_mut();
    let ui_state: &mut Ui = &mut ui_state;
    let font = |size: f32| egui::FontId::proportional(size * scale);
    let mut animating = false;

    // Notifications: top left (the clock and weapon sit top right), newest
    // at the bottom; each slides in, shows the time it has left as a thin
    // line, and fades out.
    if !ui_state.notifications.is_empty() {
        egui::Area::new("script-notifications".into())
            .anchor(egui::Align2::LEFT_TOP, [18.0 * scale, 18.0 * scale])
            .interactable(false)
            .show(ctx, |ui| {
                ui.set_width(330.0 * scale);
                for note in &ui_state.notifications {
                    let enter = ease_in(now, note.shown_ms, 260.0);
                    let leave = ((note.expires_ms - now) as f32 / 300.0).clamp(0.0, 1.0);
                    animating |= enter < 1.0 || leave < 1.0;
                    let colour = accent(note.kind);
                    ui.scope(|ui| {
                        ui.set_opacity(enter.min(leave));
                        ui.add_space(0.0);
                        let shift = (1.0 - enter) * 60.0 * scale;
                        let inner = egui::Frame::new()
                            .outer_margin(egui::Margin {
                                right: shift as i8,
                                ..Default::default()
                            })
                            .show(ui, |ui| {
                                card(scale)
                                    .show(ui, |ui| {
                                        ui.set_width(300.0 * scale - shift);
                                        ui.horizontal_top(|ui| {
                                            badge(ui, note.kind, scale);
                                            ui.vertical(|ui| {
                                                ui.spacing_mut().item_spacing.y = 2.0 * scale;
                                                if !note.title.is_empty() {
                                                    ui.label(
                                                        RichText::new(&note.title)
                                                            .font(font(15.5))
                                                            .strong()
                                                            .color(colour),
                                                    );
                                                }
                                                if !note.description.is_empty() {
                                                    ui.label(
                                                        RichText::new(&note.description)
                                                            .font(font(14.0))
                                                            .color(TEXT),
                                                    );
                                                }
                                            });
                                        });
                                    })
                                    .response
                            })
                            .inner;
                        let rect = inner.rect;
                        strip(ui, rect, colour, scale);
                        let total = (note.expires_ms - note.shown_ms).max(1) as f32;
                        let left = ((note.expires_ms - now) as f32 / total).clamp(0.0, 1.0);
                        let y = rect.bottom() - 2.0 * scale;
                        let x0 = rect.left() + 8.0 * scale;
                        let x1 = rect.right() - 8.0 * scale;
                        ui.painter().line_segment(
                            [Pos2::new(x0, y), Pos2::new(x0 + (x1 - x0) * left, y)],
                            Stroke::new(2.0 * scale, colour.gamma_multiply(0.7)),
                        );
                    });
                    ui.add_space(6.0 * scale);
                }
            });
        // The time-left lines move every frame.
        animating = true;
    }

    // Text UI (interaction hints): left of centre, one card per owner, a
    // key cap for lines that start with one, like `[E] Open the bank`.
    if let Some(text) = &ui_state.text {
        egui::Area::new("script-text".into())
            .anchor(egui::Align2::LEFT_CENTER, [22.0 * scale, 0.0])
            .interactable(false)
            .show(ctx, |ui| {
                for block in text.split("\n\n") {
                    let inner = card(scale).show(ui, |ui| {
                        ui.set_max_width(340.0 * scale);
                        for line in block.lines() {
                            let (key, rest) = split_key(line);
                            ui.horizontal_wrapped(|ui| {
                                ui.spacing_mut().item_spacing.x = 8.0 * scale;
                                if let Some(key) = key {
                                    key_cap(ui, key, scale);
                                }
                                ui.label(RichText::new(rest).font(font(15.0)).color(TEXT));
                            });
                        }
                    });
                    strip(ui, inner.response.rect, ACCENT, scale);
                    ui.add_space(6.0 * scale);
                }
            });
    }

    // Progress: bottom centre, label and percent above a slim gold bar.
    if let Some(progress) = &ui_state.progress {
        animating = true;
        egui::Area::new("script-progress".into())
            .anchor(egui::Align2::CENTER_BOTTOM, [0.0, -96.0 * scale])
            .interactable(false)
            .show(ctx, |ui| {
                let fraction = progress.fraction(now);
                let inner = card(scale).show(ui, |ui| {
                    ui.set_width(340.0 * scale);
                    ui.horizontal(|ui| {
                        ui.label(
                            RichText::new(&progress.label)
                                .font(font(15.0))
                                .strong()
                                .color(TEXT),
                        );
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            ui.label(
                                RichText::new(format!("{:.0}%", fraction * 100.0))
                                    .font(font(13.0))
                                    .color(MUTED),
                            );
                        });
                    });
                    let (bar, _) = ui
                        .allocate_exact_size(Vec2::new(340.0 * scale, 7.0 * scale), Sense::hover());
                    ui.painter().rect_filled(bar, 4.0, SURFACE_HIGH);
                    let mut done = bar;
                    done.set_width(bar.width() * fraction);
                    ui.painter().rect_filled(done, 4.0, ACCENT);
                    ui.horizontal(|ui| {
                        ui.spacing_mut().item_spacing.x = 6.0 * scale;
                        key_cap(ui, "X", scale);
                        ui.label(RichText::new("Cancel").font(font(12.5)).color(MUTED));
                    });
                });
                strip(ui, inner.response.rect, ACCENT, scale);
            });
    }

    // Context menu: right of centre, a heading and one row per option.
    if let Some(context) = &ui_state.context {
        egui::Area::new("script-context".into())
            .anchor(egui::Align2::RIGHT_CENTER, [-40.0 * scale, 0.0])
            .show(ctx, |ui| {
                let inner = card(scale).show(ui, |ui| {
                    ui.set_width(310.0 * scale);
                    ui.label(
                        RichText::new(&context.title)
                            .font(font(19.0))
                            .strong()
                            .color(TEXT),
                    );
                    let (line, _) =
                        ui.allocate_exact_size(Vec2::new(310.0 * scale, 2.0), Sense::hover());
                    ui.painter().rect_filled(
                        Rect::from_min_size(line.min, Vec2::new(46.0 * scale, 2.0)),
                        1.0,
                        ACCENT,
                    );
                    ui.add_space(2.0 * scale);
                    for (index, option) in context.options.iter().enumerate() {
                        if option_row(
                            ui,
                            index,
                            &option.title,
                            &option.description,
                            option.disabled,
                            scale,
                        ) {
                            actions.push(Action::Select(index));
                        }
                    }
                    ui.add_space(4.0 * scale);
                    ui.horizontal(|ui| {
                        ui.spacing_mut().item_spacing.x = 6.0 * scale;
                        let esc = key_cap(ui, "Esc", scale).interact(Sense::click());
                        let close = ui.add(
                            egui::Label::new(RichText::new("Close").font(font(12.5)).color(MUTED))
                                .sense(Sense::click()),
                        );
                        if esc.clicked() || close.clicked() {
                            actions.push(Action::CloseContext);
                        }
                    });
                });
                strip(ui, inner.response.rect, ACCENT, scale);
            });
    }

    if let Some(dialog) = &mut ui_state.dialog {
        // Numbers are edited as text; parse_dialog stores them as numbers.
        for row in &mut dialog.rows {
            if row.kind == RowKind::Number && !row.value.is_string() {
                row.value = Json::String(
                    row.value
                        .as_f64()
                        .map(|n| n.to_string())
                        .unwrap_or_default(),
                );
            }
        }
        egui::Area::new("script-dialog".into())
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .show(ctx, |ui| {
                let inner = card(scale).show(ui, |ui| {
                    ui.set_width(380.0 * scale);
                    ui.label(
                        RichText::new(&dialog.heading)
                            .font(font(19.0))
                            .strong()
                            .color(TEXT),
                    );
                    let (line, _) =
                        ui.allocate_exact_size(Vec2::new(380.0 * scale, 2.0), Sense::hover());
                    ui.painter().rect_filled(
                        Rect::from_min_size(line.min, Vec2::new(46.0 * scale, 2.0)),
                        1.0,
                        ACCENT,
                    );
                    ui.add_space(4.0 * scale);
                    for (index, row) in dialog.rows.iter_mut().enumerate() {
                        let label = if row.required {
                            format!("{} *", row.label)
                        } else {
                            row.label.clone()
                        };
                        ui.label(RichText::new(label).font(font(13.5)).color(MUTED));
                        match &row.kind {
                            RowKind::Input | RowKind::Number => {
                                let mut text = row.value.as_str().unwrap_or_default().to_string();
                                let edit = egui::TextEdit::singleline(&mut text)
                                    .font(font(15.0))
                                    .char_limit(256)
                                    .margin(egui::Margin::symmetric(8, 6))
                                    .desired_width(380.0 * scale);
                                if ui.add(edit).changed() {
                                    row.value = Json::String(text);
                                }
                            }
                            RowKind::Checkbox => {
                                let mut on = row.value.as_bool().unwrap_or(false);
                                if ui.checkbox(&mut on, "").changed() {
                                    row.value = Json::Bool(on);
                                }
                            }
                            RowKind::Select(options) => {
                                let current = row.value.as_str().unwrap_or_default().to_string();
                                let shown = options
                                    .iter()
                                    .find(|(value, _)| *value == current)
                                    .map_or("Choose...", |(_, label)| label.as_str());
                                egui::ComboBox::from_id_salt(("script-dialog-select", index))
                                    .selected_text(shown)
                                    .width(380.0 * scale)
                                    .show_ui(ui, |ui| {
                                        for (value, label) in options {
                                            if ui
                                                .selectable_label(*value == current, label)
                                                .clicked()
                                            {
                                                row.value = Json::String(value.clone());
                                            }
                                        }
                                    });
                            }
                        }
                        ui.add_space(2.0 * scale);
                    }
                    let mut values = dialog.clone();
                    for row in &mut values.rows {
                        if row.kind == RowKind::Number {
                            row.value = number(&row.value);
                        }
                    }
                    let values = Ui::dialog_values(&values);
                    ui.add_space(4.0 * scale);
                    ui.horizontal(|ui| {
                        let confirm = egui::Button::new(
                            RichText::new("Confirm")
                                .font(font(14.5))
                                .strong()
                                .color(Color32::from_rgb(20, 22, 26)),
                        )
                        .fill(ACCENT)
                        .min_size(Vec2::new(120.0 * scale, 32.0 * scale));
                        if ui.add_enabled(values.is_some(), confirm).clicked() {
                            actions.push(Action::Submit(values.clone()));
                        }
                        if ui
                            .add(
                                egui::Button::new(RichText::new("Cancel").font(font(14.5)))
                                    .min_size(Vec2::new(100.0 * scale, 32.0 * scale)),
                            )
                            .clicked()
                        {
                            actions.push(Action::Submit(None));
                        }
                    });
                });
                strip(ui, inner.response.rect, ACCENT, scale);
            });
    }
    if animating {
        ctx.request_repaint();
    }
    actions
}

/// One option of a context menu: a number, its title and description; a
/// gold edge and lighter surface under the mouse. True when clicked.
fn option_row(
    ui: &mut egui::Ui,
    index: usize,
    title: &str,
    description: &str,
    disabled: bool,
    scale: f32,
) -> bool {
    let font = |size: f32| egui::FontId::proportional(size * scale);
    let width = 310.0 * scale;
    let title_colour = if disabled { MUTED } else { TEXT };
    let title_galley = ui.painter().layout(
        title.to_string(),
        font(15.0),
        title_colour,
        width - 44.0 * scale,
    );
    let description_galley = (!description.is_empty()).then(|| {
        ui.painter().layout(
            description.to_string(),
            font(12.5),
            MUTED,
            width - 44.0 * scale,
        )
    });
    let height = 10.0 * scale
        + title_galley.size().y
        + description_galley
            .as_ref()
            .map_or(0.0, |g| g.size().y + 2.0 * scale)
        + 10.0 * scale;
    let sense = if disabled {
        Sense::hover()
    } else {
        Sense::click()
    };
    let (rect, response) = ui.allocate_exact_size(Vec2::new(width, height), sense);
    let hovered = response.hovered() && !disabled;
    let p = ui.painter();
    if hovered {
        p.rect_filled(rect, 5.0, SURFACE_HIGH);
        p.rect_filled(
            Rect::from_min_size(
                rect.min + Vec2::new(0.0, 6.0 * scale),
                Vec2::new(3.0 * scale, rect.height() - 12.0 * scale),
            ),
            2.0,
            ACCENT,
        );
    }
    let number = Rect::from_center_size(
        Pos2::new(
            rect.left() + 18.0 * scale,
            rect.top() + 10.0 * scale + title_galley.size().y / 2.0,
        ),
        Vec2::splat(20.0 * scale),
    );
    p.rect_filled(number, 4.0, if hovered { ACCENT } else { SURFACE_HIGH });
    p.text(
        number.center(),
        egui::Align2::CENTER_CENTER,
        (index + 1).to_string(),
        font(12.0),
        if hovered {
            Color32::from_rgb(20, 22, 26)
        } else {
            MUTED
        },
    );
    let text_x = rect.left() + 36.0 * scale;
    let title_height = title_galley.size().y;
    p.galley(
        Pos2::new(text_x, rect.top() + 10.0 * scale),
        title_galley,
        title_colour,
    );
    if let Some(galley) = description_galley {
        p.galley(
            Pos2::new(text_x, rect.top() + 12.0 * scale + title_height),
            galley,
            MUTED,
        );
    }
    response.clicked()
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn hint_lines_show_their_key_as_a_key_cap() {
        assert_eq!(split_key("[E] Open the bank"), (Some("E"), "Open the bank"));
        assert_eq!(split_key("[H] - Bank"), (Some("H"), "Bank"));
        assert_eq!(split_key("No key here"), (None, "No key here"));
        assert_eq!(split_key("[] empty"), (None, "[] empty"));
    }

    #[test]
    fn number_rows_parse_to_numbers() {
        assert_eq!(number(&Json::from("250")), Json::from(250));
        assert_eq!(number(&Json::from(" 2.5 ")), Json::from(2.5));
        assert_eq!(number(&Json::from("abc")), Json::Null);
        assert_eq!(number(&Json::from("")), Json::Null);
    }
}
