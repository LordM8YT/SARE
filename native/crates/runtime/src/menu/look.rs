//! The pieces every in-game menu and HUD card is built from.
use super::*;
use ui_theme::{semibold, BACKGROUND, BORDER, HOVER, SURFACE, SURFACE_HIGH};

/// The selected row: clearly lighter than the panels around it.
pub(super) const SELECTED: Color32 = Color32::from_rgb(58, 65, 78);

/// A row at rest, a little above the page behind it.
const ROW: Color32 = Color32::from_rgb(29, 33, 40);

/// The see-through card HUD information sits on, readable over any world.
pub(crate) fn glass(scale: f32) -> egui::Frame {
    egui::Frame::new()
        .fill(ui_theme::glass())
        .corner_radius(10.0 * scale)
        .inner_margin(egui::Margin::symmetric(
            (14.0 * scale) as i8,
            (10.0 * scale) as i8,
        ))
}

fn text_width(painter: &egui::Painter, text: &str, font: &FontId) -> f32 {
    painter
        .layout_no_wrap(text.into(), font.clone(), WHITE)
        .size()
        .x
}

/// The width of one key cap.
fn key_width(painter: &egui::Painter, key: &str, scale: f32) -> f32 {
    (text_width(painter, key, &semibold(12.0 * scale)) + 14.0 * scale).max(24.0 * scale)
}

/// A key cap whose left edge is at `at`; returns its right edge.
fn key_cap(painter: &egui::Painter, at: Pos2, key: &str, scale: f32) -> f32 {
    let size = Vec2::new(key_width(painter, key, scale), 22.0 * scale);
    let rect = Rect::from_min_size(at - Vec2::new(0.0, size.y / 2.0), size);
    painter.rect(
        rect,
        5.0 * scale,
        SURFACE_HIGH,
        egui::Stroke::new(1.0, Color32::from_white_alpha(40)),
        egui::StrokeKind::Inside,
    );
    painter.text(
        rect.center(),
        egui::Align2::CENTER_CENTER,
        key,
        semibold(12.0 * scale),
        WHITE,
    );
    rect.right()
}

/// A key cap as the next item of a layout.
pub(crate) fn key(ui: &mut egui::Ui, key: &str, scale: f32) {
    let size = Vec2::new(key_width(ui.painter(), key, scale), 22.0 * scale);
    let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
    key_cap(ui.painter(), rect.left_center(), key, scale);
}

/// Key caps ending at `right`.
pub(super) fn keys_right(painter: &egui::Painter, right: Pos2, keys: &[&str], scale: f32) {
    let gap = 4.0 * scale;
    let width: f32 = keys
        .iter()
        .map(|key| key_width(painter, key, scale) + gap)
        .sum();
    let mut x = right.x - width + gap;
    for key in keys {
        x = key_cap(painter, Pos2::new(x, right.y), key, scale) + gap;
    }
}

/// A key cap and what it does, laid out from `at`.
fn hint(painter: &egui::Painter, at: Pos2, key: &str, label: &str, scale: f32) {
    let right = key_cap(painter, at, key, scale);
    painter.text(
        Pos2::new(right + 7.0 * scale, at.y),
        egui::Align2::LEFT_CENTER,
        label,
        FontId::proportional(13.0 * scale),
        WHITE,
    );
}

fn hint_width(painter: &egui::Painter, key: &str, label: &str, scale: f32) -> f32 {
    key_width(painter, key, scale)
        + 7.0 * scale
        + text_width(painter, label, &FontId::proportional(13.0 * scale))
}

/// Key hints in one row inside a layout.
pub(super) fn hints(ui: &mut egui::Ui, hints: &[(&str, &str)], scale: f32) {
    ui.spacing_mut().interact_size.y = 0.0;
    ui.horizontal(|ui| {
        ui.spacing_mut().item_spacing.x = 14.0 * scale;
        for (key, label) in hints {
            let width = hint_width(ui.painter(), key, label, scale);
            let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 22.0 * scale), Sense::hover());
            hint(ui.painter(), rect.left_center(), key, label, scale);
        }
    });
}

/// A key hint ending at `right`, as wide as it needs; returns its rectangle.
pub(super) fn hint_right(
    painter: &egui::Painter,
    right: Pos2,
    key: &str,
    label: &str,
    scale: f32,
) -> Rect {
    let size = Vec2::new(hint_width(painter, key, label, scale), 22.0 * scale);
    let rect = Rect::from_min_size(right - Vec2::new(size.x, size.y / 2.0), size);
    hint(painter, rect.left_center(), key, label, scale);
    rect
}

/// The background of something you can select.
pub(super) fn row_fill(ui: &egui::Ui, rect: Rect, response: &egui::Response, selected: bool) {
    ui.painter().rect_filled(
        rect,
        8.0,
        if selected {
            SELECTED
        } else if response.hovered() || response.has_focus() {
            HOVER
        } else {
            ROW
        },
    );
}

/// A list row: a title, an optional second line, and a note on the right.
pub(super) fn row(
    ui: &mut egui::Ui,
    rect: Rect,
    id: egui::Id,
    [title, detail, note]: [&str; 3],
    selected: bool,
    scale: f32,
) -> egui::Response {
    let response = ui.interact(rect, id, Sense::click());
    row_fill(ui, rect, &response, selected);
    let painter = ui.painter().with_clip_rect(rect.intersect(ui.clip_rect()));
    let left = rect.left_center() + Vec2::new(16.0 * scale, 0.0);
    let two_lines = !detail.is_empty() && rect.height() >= 44.0 * scale;
    let up = if two_lines { 9.5 * scale } else { 0.0 };
    painter.text(
        left - Vec2::new(0.0, up),
        egui::Align2::LEFT_CENTER,
        title,
        semibold(15.5 * scale),
        WHITE,
    );
    if two_lines {
        painter.text(
            left + Vec2::new(0.0, 11.0 * scale),
            egui::Align2::LEFT_CENTER,
            detail,
            FontId::proportional(12.5 * scale),
            if selected { WHITE } else { MUTED },
        );
    }
    painter.text(
        rect.right_center() - Vec2::new(16.0 * scale, 0.0),
        egui::Align2::RIGHT_CENTER,
        note,
        FontId::proportional(13.0 * scale),
        if selected { WHITE } else { MUTED },
    );
    response
}

/// [`row`] as the next item of a list, `width` wide.
pub(super) fn list_row(
    ui: &mut egui::Ui,
    width: f32,
    (list, index): (&str, usize),
    text: [&str; 3],
    selected: bool,
    scale: f32,
) -> egui::Response {
    let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 44.0 * scale), Sense::hover());
    let id = ui.id().with((list, index));
    row(ui, rect, id, text, selected, scale)
}

/// An on/off switch centred in `rect`.
pub(crate) fn switch(painter: &egui::Painter, rect: Rect, on: bool, scale: f32) {
    let track = Rect::from_center_size(rect.center(), Vec2::new(38.0, 20.0) * scale);
    let radius = track.height() / 2.0;
    painter.rect_filled(track, radius, if on { GOLD } else { BORDER });
    let x = if on {
        track.right() - radius
    } else {
        track.left() + radius
    };
    painter.circle_filled(
        Pos2::new(x, track.center().y),
        radius - 3.0 * scale,
        if on { BACKGROUND } else { MUTED },
    );
}

/// A small arrow button; `left` points it left.
pub(super) fn arrow(ui: &mut egui::Ui, rect: Rect, id: egui::Id, left: bool) -> egui::Response {
    let response = ui.interact(rect, id, Sense::click());
    if response.hovered() {
        ui.painter()
            .rect_filled(rect, 6.0, Color32::from_white_alpha(28));
    }
    let size = rect.height() * 0.15;
    let x = if left { -size } else { size } * 0.5;
    ui.painter().line(
        [(-x, -size), (x, 0.0), (-x, size)]
            .map(|(x, y)| rect.center() + Vec2::new(x, y))
            .to_vec(),
        egui::Stroke::new(
            1.8,
            if response.hovered() || response.has_focus() {
                WHITE
            } else {
                MUTED
            },
        ),
    );
    response
}

/// A heading and an optional line of explanation above a page's content.
pub(super) fn heading(ui: &mut egui::Ui, title: &str, text: &str, scale: f32) {
    ui.label(
        RichText::new(title)
            .font(ui_theme::display(24.0 * scale))
            .color(WHITE),
    );
    if !text.is_empty() {
        note(ui, text, scale);
    }
    ui.add_space(8.0 * scale);
}

/// Quiet explanatory text, kept to a readable width.
pub(super) fn note(ui: &mut egui::Ui, text: &str, scale: f32) {
    ui.scope(|ui| {
        ui.set_max_width(ui.available_width().min(620.0 * scale));
        ui.label(RichText::new(text).size(14.0 * scale).color(MUTED));
    });
}

/// A panel holding a group of related things.
pub(super) fn panel(ui: &mut egui::Ui, scale: f32, add: impl FnOnce(&mut egui::Ui)) {
    egui::Frame::new()
        .fill(SURFACE)
        .corner_radius(10.0 * scale)
        .inner_margin(egui::Margin::same((18.0 * scale) as i8))
        .show(ui, |ui| {
            // Columns justify their text; a panel does not.
            ui.with_layout(egui::Layout::top_down(egui::Align::Min), |ui| {
                ui.set_width(ui.available_width());
                add(ui);
            });
        });
}

pub(super) fn label(ui: &mut egui::Ui, text: &str, scale: f32) {
    ui.label(RichText::new(text).font(semibold(14.0 * scale)));
}

/// A labelled text field.
pub(super) fn field(
    ui: &mut egui::Ui,
    name: &str,
    value: &mut String,
    limit: usize,
    scale: f32,
) -> egui::Response {
    label(ui, name, scale);
    ui.add(
        egui::TextEdit::singleline(value)
            .char_limit(limit)
            .margin(egui::Margin::symmetric(10, 8))
            .desired_width(f32::INFINITY),
    )
}

/// A button; `primary` marks the page's main action.
pub(crate) fn button(
    ui: &mut egui::Ui,
    text: &str,
    primary: bool,
    selected: bool,
    scale: f32,
) -> egui::Response {
    let (fill, color) = if primary {
        (GOLD, BACKGROUND)
    } else {
        (SURFACE_HIGH, WHITE)
    };
    ui.add(
        egui::Button::new(
            RichText::new(text)
                .font(semibold(14.0 * scale))
                .color(color),
        )
        .fill(fill)
        .stroke(if selected {
            egui::Stroke::new(2.0, WHITE)
        } else {
            egui::Stroke::NONE
        })
        .min_size(Vec2::new(0.0, 38.0 * scale)),
    )
}
