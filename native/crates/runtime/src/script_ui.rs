//! Script UI drawn with the game's own egui widgets: notifications, text UI,
//! progress bar, context menu and input dialog. Scripts only supply text and
//! choices (see `sa_lua::ui`), never markup or code.
use egui::{Color32, RichText, Sense};
use sa_lua::{
    client::Host,
    ui::{ContextOption, Kind, RowKind, Ui},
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

use crate::{
    menu::look,
    ui_theme::{self, semibold, ACCENT, HOVER, MUTED, SURFACE_HIGH, TEXT},
};
use egui::{Pos2, Stroke, Vec2};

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

    // Notifications: top right under the status card, away from the chat,
    // newest at the bottom; each slides in, shows the time it has left as a
    // thin line, and fades out.
    if !ui_state.notifications.is_empty() {
        let status = egui::Id::new("sare-status");
        let top = ctx.memory(|memory| {
            let layer = egui::LayerId::new(egui::Order::Middle, status);
            let shown = memory.areas().visible_last_frame(&layer);
            memory.area_rect(status).filter(|_| shown)
        });
        let top = top.map_or(26.0, |card| card.bottom() + 10.0 * scale);
        egui::Area::new("script-notifications".into())
            .anchor(egui::Align2::RIGHT_TOP, [-28.0, top])
            .interactable(false)
            .show(ctx, |ui| {
                ui.set_width(318.0 * scale);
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
                                left: shift as i8,
                                ..Default::default()
                            })
                            .show(ui, |ui| {
                                look::glass(scale)
                                    .show(ui, |ui| {
                                        ui.set_width(290.0 * scale - shift);
                                        ui.horizontal_top(|ui| {
                                            badge(ui, note.kind, scale);
                                            ui.vertical(|ui| {
                                                ui.spacing_mut().item_spacing.y = 2.0 * scale;
                                                if !note.title.is_empty() {
                                                    ui.label(
                                                        RichText::new(&note.title)
                                                            .font(semibold(15.0 * scale))
                                                            .color(TEXT),
                                                    );
                                                }
                                                if !note.description.is_empty() {
                                                    ui.label(
                                                        RichText::new(&note.description)
                                                            .font(font(14.0))
                                                            .color(if note.title.is_empty() {
                                                                TEXT
                                                            } else {
                                                                MUTED
                                                            }),
                                                    );
                                                }
                                            });
                                        });
                                    })
                                    .response
                            })
                            .inner;
                        let rect = inner.rect;
                        let total = (note.expires_ms - note.shown_ms).max(1) as f32;
                        let left = ((note.expires_ms - now) as f32 / total).clamp(0.0, 1.0);
                        let y = rect.bottom() - 2.0 * scale;
                        let x0 = rect.left() + 12.0 * scale;
                        let x1 = rect.right() - 12.0 * scale;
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

    // Text UI (interaction hints): above the speed at the bottom right,
    // one card per owner, a key cap for lines that start with one, like
    // `[E] Open the bank`. An open menu takes its place.
    if let (Some(text), None) = (&ui_state.text, &ui_state.context) {
        egui::Area::new("script-text".into())
            .anchor(egui::Align2::RIGHT_BOTTOM, [-28.0, -112.0 * scale])
            .interactable(false)
            .show(ctx, |ui| {
                for block in text.split("\n\n") {
                    look::glass(scale).show(ui, |ui| {
                        ui.set_max_width(340.0 * scale);
                        for line in block.lines() {
                            let (key, rest) = split_key(line);
                            ui.horizontal_wrapped(|ui| {
                                ui.spacing_mut().item_spacing.x = 8.0 * scale;
                                if let Some(key) = key {
                                    look::key(ui, key, scale);
                                }
                                ui.label(RichText::new(rest).font(font(15.0)).color(TEXT));
                            });
                        }
                    });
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
                look::glass(scale).show(ui, |ui| {
                    ui.set_width(340.0 * scale);
                    ui.horizontal(|ui| {
                        ui.label(
                            RichText::new(&progress.label)
                                .font(semibold(15.0 * scale))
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
                        look::key(ui, "X", scale);
                        ui.label(RichText::new("Cancel").font(font(13.0)).color(MUTED));
                    });
                });
            });
    }

    // Context menu: right of centre, a heading and one row per option.
    if let Some(context) = &ui_state.context {
        egui::Area::new("script-context".into())
            .anchor(egui::Align2::RIGHT_CENTER, [-40.0 * scale, 0.0])
            .show(ctx, |ui| {
                look::glass(scale).show(ui, |ui| {
                    ui.set_width(310.0 * scale);
                    ui.label(
                        RichText::new(&context.title)
                            .font(ui_theme::display(20.0 * scale))
                            .color(TEXT),
                    );
                    ui.add_space(2.0 * scale);
                    // A long menu scrolls instead of leaving the screen.
                    egui::ScrollArea::vertical()
                        .max_height(ctx.content_rect().height() * 0.6)
                        .show(ui, |ui| {
                            ui.spacing_mut().item_spacing.y = 4.0 * scale;
                            for (index, option) in context.options.iter().enumerate() {
                                if option_row(ui, option, scale) {
                                    actions.push(Action::Select(index));
                                }
                            }
                        });
                    if !context.can_close {
                        return;
                    }
                    ui.add_space(4.0 * scale);
                    let close = ui.horizontal(|ui| {
                        ui.spacing_mut().item_spacing.x = 7.0 * scale;
                        look::key(ui, "Esc", scale);
                        ui.label(RichText::new("Close").font(font(13.0)));
                    });
                    let close = close.response.interact(Sense::click());
                    if close
                        .on_hover_cursor(egui::CursorIcon::PointingHand)
                        .clicked()
                    {
                        actions.push(Action::CloseContext);
                    }
                });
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
                look::glass(scale).show(ui, |ui| {
                    ui.set_width(380.0 * scale);
                    ui.label(
                        RichText::new(&dialog.heading)
                            .font(ui_theme::display(20.0 * scale))
                            .color(TEXT),
                    );
                    ui.add_space(4.0 * scale);
                    for (index, row) in dialog.rows.iter_mut().enumerate() {
                        let label = if row.required {
                            format!("{} *", row.label)
                        } else {
                            row.label.clone()
                        };
                        if row.kind == RowKind::Checkbox {
                            let mut on = row.value.as_bool().unwrap_or(false);
                            if switch_row(ui, &label, &mut on, scale) {
                                row.value = Json::Bool(on);
                            }
                            continue;
                        }
                        ui.label(RichText::new(label).font(semibold(13.5 * scale)));
                        match &row.kind {
                            RowKind::Input | RowKind::Number => {
                                let mut text = row.value.as_str().unwrap_or_default().to_string();
                                let edit = egui::TextEdit::singleline(&mut text)
                                    .font(font(15.0))
                                    .char_limit(256)
                                    .margin(egui::Margin::symmetric(10, 8))
                                    .desired_width(380.0 * scale);
                                let edit = ui.add(edit);
                                if edit.changed() {
                                    row.value = Json::String(text);
                                }
                                // Ready to type in the first field at once.
                                if index == 0 && ui.memory(|m| m.focused().is_none()) {
                                    edit.request_focus();
                                }
                            }
                            RowKind::Checkbox => {}
                            RowKind::Select(options) => {
                                let current = row.value.as_str().unwrap_or_default().to_string();
                                let shown = options
                                    .iter()
                                    .find(|(value, _)| *value == current)
                                    .map_or("Choose...", |(_, label)| label.as_str());
                                egui::ComboBox::from_id_salt(("script-dialog-select", index))
                                    .selected_text(RichText::new(shown).font(font(15.0)))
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
                        let ready = values.is_some();
                        let confirm = ui.add_enabled_ui(ready, |ui| {
                            look::button(ui, "Confirm", true, false, scale)
                        });
                        if confirm.inner.clicked() {
                            actions.push(Action::Submit(values.clone()));
                        }
                        if look::button(ui, "Cancel", false, false, scale).clicked() {
                            actions.push(Action::Submit(None));
                        }
                    });
                });
            });
    }
    if animating {
        ctx.request_repaint();
    }
    actions
}

/// A dialog's yes-or-no question with a switch. True when it changed.
fn switch_row(ui: &mut egui::Ui, label: &str, on: &mut bool, scale: f32) -> bool {
    let size = Vec2::new(ui.available_width(), 32.0 * scale);
    let (rect, response) = ui.allocate_exact_size(size, Sense::click());
    if response.clicked() {
        *on = !*on;
    }
    ui.painter().text(
        rect.left_center(),
        egui::Align2::LEFT_CENTER,
        label,
        semibold(13.5 * scale),
        TEXT,
    );
    let area = egui::Rect::from_min_max(
        Pos2::new(rect.right() - 38.0 * scale, rect.top()),
        rect.right_bottom(),
    );
    look::switch(ui.painter(), area, *on, scale);
    response.clicked()
}

/// One option of a context menu: its title and description, lighter under
/// the mouse. True when clicked.
fn option_row(ui: &mut egui::Ui, option: &ContextOption, scale: f32) -> bool {
    let width = ui.available_width();
    let pad = Vec2::new(12.0, 10.0) * scale;
    let layout = |text: &str, font, colour| {
        ui.painter()
            .layout(text.to_string(), font, colour, width - 2.0 * pad.x)
    };
    let colour = if option.disabled { MUTED } else { TEXT };
    let title = layout(&option.title, semibold(15.0 * scale), colour);
    let description = (!option.description.is_empty()).then(|| {
        let font = egui::FontId::proportional(13.0 * scale);
        layout(&option.description, font, MUTED)
    });
    let below = title.size().y + 2.0 * scale;
    let height = match &description {
        Some(text) => below + text.size().y,
        None => title.size().y,
    } + 2.0 * pad.y;
    let sense = if option.disabled {
        Sense::hover()
    } else {
        Sense::click()
    };
    let (rect, response) = ui.allocate_exact_size(Vec2::new(width, height), sense);
    let fill = match (option.disabled, response.hovered()) {
        (true, _) => Color32::TRANSPARENT,
        (false, true) => HOVER,
        (false, false) => SURFACE_HIGH,
    };
    ui.painter().rect_filled(rect, 8.0, fill);
    ui.painter().galley(rect.min + pad, title, colour);
    if let Some(text) = description {
        let at = rect.min + pad + Vec2::new(0.0, below);
        ui.painter().galley(at, text, MUTED);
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
