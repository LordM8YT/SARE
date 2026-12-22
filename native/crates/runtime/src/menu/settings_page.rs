//! The settings page: categories, their settings, and what the chosen one does.
use super::*;
use ui_theme::{semibold, SURFACE};

impl Menu {
    pub(super) fn draw_settings(&mut self, ui: &mut egui::Ui, scale: f32) {
        #[cfg(test)]
        self.settings_controls.clear();
        let rows = self.setting_rows();
        let reveal = std::mem::take(&mut self.settings_scroll_to_selection);
        let content = ui.max_rect();
        let gap = 16.0 * scale;
        let sidebar = (170.0 * scale).min(content.width() * 0.2);
        // Without room for a third column the explanation goes below the list.
        let compact = content.width() < 800.0;
        let list_width = if compact {
            content.width() - sidebar - gap
        } else {
            (content.width() - sidebar - 2.0 * gap) * 0.62
        };
        for (index, tab) in SETTINGS_TABS.into_iter().enumerate() {
            let rect = Rect::from_min_size(
                content.min + Vec2::new(0.0, index as f32 * 46.0 * scale),
                Vec2::new(sidebar, 40.0 * scale),
            );
            let active = self.settings_tab == tab;
            let id = ui.id().with(("settings-tab", index));
            if look::row(ui, rect, id, [tab.name(), "", ""], active, scale).clicked() {
                self.settings_tab = tab;
                self.selected = 1;
                self.settings_scroll_to_selection = true;
            }
            // Selected with the arrow keys: left and right change category.
            if active && self.selected == 0 {
                ui.painter().rect_stroke(
                    rect,
                    8.0,
                    egui::Stroke::new(2.0, GOLD),
                    egui::StrokeKind::Inside,
                );
            }
        }

        let list = Rect::from_min_size(
            content.min + Vec2::new(sidebar + gap, 0.0),
            Vec2::new(list_width, content.height()),
        );
        ui.scope_builder(egui::UiBuilder::new().max_rect(list), |ui| {
            let mut scroll = egui::ScrollArea::vertical()
                .id_salt("settings-list")
                .max_height(list.height())
                .auto_shrink([false, false]);
            if reveal && self.selected == 0 {
                scroll = scroll.vertical_scroll_offset(0.0);
            }
            let output = scroll.show(ui, |ui| {
                ui.spacing_mut().item_spacing.y = 6.0 * scale;
                for (index, (name, value, _)) in rows.iter().enumerate().skip(1) {
                    let last = index == rows.len() - 1;
                    self.setting_row(ui, index, name, value, last, reveal, scale);
                }
                if compact {
                    ui.add_space(10.0 * scale);
                    self.setting_detail(ui, scale, &rows);
                }
            });
            #[cfg(test)]
            {
                self.settings_scroll_offset = output.state.offset.y;
            }
            #[cfg(not(test))]
            let _ = output;
        });
        if !compact {
            let detail = Rect::from_min_max(
                Pos2::new(list.right() + gap, content.top()),
                content.right_bottom(),
            );
            ui.scope_builder(egui::UiBuilder::new().max_rect(detail), |ui| {
                self.setting_detail(ui, scale, &rows);
            });
        }
    }

    #[allow(clippy::too_many_arguments)]
    fn setting_row(
        &mut self,
        ui: &mut egui::Ui,
        index: usize,
        name: &str,
        value: &str,
        last: bool,
        reveal: bool,
        scale: f32,
    ) {
        let selected = index == self.selected;
        let size = Vec2::new(ui.available_width(), 44.0 * scale);
        let (rect, response) = ui.allocate_exact_size(size, Sense::click());
        if selected && reveal {
            response.scroll_to_me(Some(egui::Align::Center));
        }
        look::row_fill(ui, rect, &response, selected);
        ui.painter().text(
            rect.left_center() + Vec2::new(16.0 * scale, 0.0),
            egui::Align2::LEFT_CENTER,
            name,
            FontId::proportional(15.0 * scale),
            WHITE,
        );
        let clicked = response.clicked();
        if clicked {
            self.selected = index;
        }
        let end = rect.right() - 8.0 * scale;
        if last {
            let button = Rect::from_min_max(
                Pos2::new(end - 96.0 * scale, rect.top() + 6.0 * scale),
                Pos2::new(end, rect.bottom() - 6.0 * scale),
            );
            let label = RichText::new("Restore").font(semibold(13.0 * scale));
            ui.spacing_mut().interact_size.y = 0.0;
            ui.spacing_mut().button_padding.y = 0.0;
            if ui.put(button, egui::Button::new(label)).clicked() {
                self.selected = index;
                self.adjust_setting(false);
            }
            return;
        }
        if matches!(value, "On" | "Off") {
            let area = Rect::from_min_max(
                Pos2::new(end - 48.0 * scale, rect.top()),
                Pos2::new(end, rect.bottom()),
            );
            look::switch(ui.painter(), area, value == "On", scale);
            if clicked {
                self.adjust_setting(false);
            }
            return;
        }
        let width = (rect.width() * 0.52).min(260.0 * scale);
        let button = Vec2::splat(30.0 * scale);
        let y = rect.center().y;
        let left = Rect::from_center_size(Pos2::new(end - width + button.x / 2.0, y), button);
        let right = Rect::from_center_size(Pos2::new(end - button.x / 2.0, y), button);
        #[cfg(test)]
        self.settings_controls.push((index, left, right));
        ui.painter().text(
            Pos2::new((left.right() + right.left()) * 0.5, y),
            egui::Align2::CENTER_CENTER,
            value,
            semibold(14.0 * scale),
            WHITE,
        );
        for (rect, back) in [(left, true), (right, false)] {
            let id = ui.id().with(("setting-arrow", index, back));
            if look::arrow(ui, rect, id, back).clicked() {
                self.selected = index;
                self.adjust_setting(back);
            }
        }
    }

    fn setting_detail(
        &self,
        ui: &mut egui::Ui,
        scale: f32,
        rows: &[(&'static str, String, &'static str)],
    ) {
        let (mut title, _, description) = rows[self.selected.min(rows.len() - 1)];
        if self.selected == 0 {
            title = self.settings_tab.name();
        }
        egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(10.0 * scale)
            .inner_margin(egui::Margin::same((18.0 * scale) as i8))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                look::heading(ui, title, description, scale);
                ui.separator();
                for text in [&self.graphics_device, &self.graphics_resolution] {
                    look::note(ui, text, scale);
                }
                if !self.message.is_empty() {
                    ui.label(RichText::new(&self.message).color(GOLD));
                }
            });
    }
}
