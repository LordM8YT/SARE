//! The pause menu's frame: who and where you are, the tabs, and the key
//! hints at the bottom. The Game tab's list is here too.
use super::look::{self, SELECTED};
use super::{Action, Menu, Page, DESTINATIONS, GOLD, MUTED, WHITE};
use crate::ui_theme::{self, semibold, BACKGROUND, BORDER, SURFACE};
use egui::{Color32, FontId, Pos2, Rect, Sense, Vec2};

pub(super) const TABS: [(Page, &str); 10] = [
    (Page::Pause, "Game"),
    (Page::Map, "Map"),
    (Page::Network, "Online"),
    (Page::Cars, "Vehicles"),
    (Page::Peds, "Player"),
    (Page::Wardrobe, "Wardrobe"),
    (Page::Interiors, "Interiors"),
    (Page::Settings, "Settings"),
    (Page::Controls, "Controls"),
    (Page::Mods, "Resources"),
];
pub(super) const PAUSE_ITEMS: [(&str, &str); 6] = [
    ("Resume", "Return to the game"),
    ("Map", "Look around and set a waypoint"),
    ("Settings", "Display, graphics, gameplay and sound"),
    ("Controls", "Keyboard, mouse and controller"),
    ("Multiplayer", "Host a session or join your friends"),
    ("Main menu", "Leave the game"),
];

impl Menu {
    /// The tabs this world has: the interiors belong to the original state.
    pub(super) fn tabs(&self) -> impl Iterator<Item = (Page, &'static str)> {
        let pack = self.pack_travel.is_some();
        TABS.into_iter()
            .filter(move |(page, _)| !(pack && *page == Page::Interiors))
    }
    /// Open the tab `step` places from this one, wrapping around.
    pub fn switch_tab(&mut self, step: isize) {
        let tabs: Vec<Page> = self.tabs().map(|(page, _)| page).collect();
        let current = tabs.iter().position(|page| Some(*page) == self.page);
        let next = current.unwrap_or(0) as isize + step;
        self.open(tabs[next.rem_euclid(tabs.len() as isize) as usize]);
    }
    /// Where the player is: the zone, or the nearest part of the original
    /// state when no zone is known.
    pub(super) fn location(&self, coordinates: [f32; 3]) -> &str {
        let distance =
            |xy: [f32; 2]| (xy[0] - coordinates[0]).powi(2) + (xy[1] - coordinates[1]).powi(2);
        self.zone.as_deref().unwrap_or_else(|| {
            DESTINATIONS
                .iter()
                .filter(|_| self.pack_travel.is_none())
                .min_by(|a, b| distance(a.1).total_cmp(&distance(b.1)))
                .map_or("SARE", |destination| destination.0)
        })
    }
    fn session(&self) -> String {
        match self.network_players.len() {
            _ if !self.network_active => "Free roam".into(),
            1 => "Online, 1 player".into(),
            players => format!("Online, {players} players"),
        }
    }
    /// Draws header, tabs and hints; returns the content rectangle.
    pub(super) fn gta_chrome(
        &mut self,
        ui: &mut egui::Ui,
        screen: Rect,
        scale: f32,
        page: Page,
    ) -> Rect {
        let ctx = ui.ctx().clone();
        let painter = ui.painter().clone();
        painter.rect_filled(screen, 0.0, BACKGROUND.gamma_multiply(0.99));
        let margin = screen.width() * 0.065;
        let left = screen.left() + margin;
        let right = screen.right() - margin;
        let header = screen.top() + screen.height() * 0.05;

        painter.text(
            Pos2::new(left, header + 18.0 * scale),
            egui::Align2::LEFT_CENTER,
            "SARE",
            ui_theme::title(30.0 * scale),
            WHITE,
        );
        painter.text(
            Pos2::new(right, header),
            egui::Align2::RIGHT_TOP,
            &self.player_name,
            semibold(16.0 * scale),
            WHITE,
        );
        painter.text(
            Pos2::new(right, header + 22.0 * scale),
            egui::Align2::RIGHT_TOP,
            self.session(),
            FontId::proportional(13.0 * scale),
            if self.network_active {
                ui_theme::SUCCESS
            } else {
                MUTED
            },
        );

        // Tabs. Q / E switch tabs, LB / RB on a controller.
        if !ctx.text_edit_focused() {
            let (previous, next) =
                ctx.input(|i| (i.key_pressed(egui::Key::Q), i.key_pressed(egui::Key::E)));
            if previous || next {
                self.switch_tab(if next { 1 } else { -1 });
            }
        }
        // Each tab is as wide as its name; a narrow window gets more rows.
        let tab_height = 38.0 * scale;
        let space = (26.0 * scale).min((right - left) * 0.028);
        let mut at = Pos2::new(left, header + 54.0 * scale);
        let tabs: Vec<_> = self.tabs().collect();
        for (index, (tab, label)) in tabs.into_iter().enumerate() {
            let galley =
                painter.layout_no_wrap(label.into(), semibold(15.0 * scale), Color32::PLACEHOLDER);
            let width = galley.size().x;
            if at.x + width > right {
                at = Pos2::new(left, at.y + tab_height);
            }
            let rect = Rect::from_min_size(at, Vec2::new(width, tab_height));
            at.x = rect.right() + space;
            // The space around the name belongs to the tab as well.
            let response = ui.interact(
                rect.expand2(Vec2::new(space / 2.0, 0.0)),
                egui::Id::new(("gta-tab", index)),
                Sense::click(),
            );
            let selected = tab == page;
            if selected {
                let line = Rect::from_min_max(
                    rect.left_bottom() - Vec2::new(0.0, 3.0 * scale),
                    rect.right_bottom(),
                );
                painter.rect_filled(line, 1.5 * scale, GOLD);
            }
            let color = if selected || response.hovered() || response.has_focus() {
                WHITE
            } else {
                MUTED
            };
            let top = rect.center().y - galley.size().y / 2.0;
            painter.galley(Pos2::new(rect.left(), top), galley, color);
            if response.clicked() && !selected {
                self.open(tab);
            }
        }
        let tabs_bottom = at.y + tab_height;
        painter.hline(left..=right, tabs_bottom, egui::Stroke::new(1.0, BORDER));

        let footer = screen.bottom() - 34.0 * scale;
        let mut x = right;
        for (key, label) in [("Esc", "Back"), ("Enter", "Select"), ("E", "Next tab")]
            .into_iter()
            .chain([("Q", "Previous tab")])
        {
            let rect = look::hint_right(&painter, Pos2::new(x, footer), key, label, scale);
            // The way back for someone using only the mouse.
            if key == "Esc"
                && ui
                    .interact(rect, egui::Id::new("gta-back"), Sense::click())
                    .on_hover_cursor(egui::CursorIcon::PointingHand)
                    .clicked()
            {
                self.back();
            }
            x = rect.left() - 20.0 * scale;
        }
        Rect::from_min_max(
            Pos2::new(left, tabs_bottom + 22.0 * scale),
            Pos2::new(right, footer - 26.0 * scale),
        )
    }

    /// What choosing an entry of the Game tab's list does.
    pub(super) fn choose_pause_item(&mut self) -> Option<Action> {
        match self.selected {
            0 => return Some(Action::Play),
            1 => self.open(Page::Map),
            2 => self.open(Page::Settings),
            3 => self.open(Page::Controls),
            4 => self.open(Page::Network),
            _ => return Some(Action::Main),
        }
        None
    }

    /// The Game tab: what you can do, and where you are and with whom.
    pub(super) fn gta_pause(
        &mut self,
        ui: &mut egui::Ui,
        content: Rect,
        scale: f32,
        coordinates: [f32; 3],
    ) -> Option<Action> {
        let ctx = ui.ctx().clone();
        let mut action = None;
        let count = PAUSE_ITEMS.len();
        self.selected %= count;
        if ctx.input(|i| i.key_pressed(egui::Key::ArrowDown)) {
            self.selected = (self.selected + 1) % count;
        }
        if ctx.input(|i| i.key_pressed(egui::Key::ArrowUp)) {
            self.selected = (self.selected + count - 1) % count;
        }
        let keyboard_select =
            !ctx.egui_wants_keyboard_input() && ctx.input(|i| i.key_pressed(egui::Key::Enter));
        let gap = 6.0 * scale;
        let list_width = (content.width() * 0.42).min(480.0 * scale);
        let row_height = ((content.height() + gap) / count as f32 - gap).min(62.0 * scale);
        let mut chosen = None;
        for (index, (title, detail)) in PAUSE_ITEMS.into_iter().enumerate() {
            let rect = Rect::from_min_size(
                content.min + Vec2::new(0.0, index as f32 * (row_height + gap)),
                Vec2::new(list_width, row_height),
            );
            let selected = self.selected == index;
            let id = egui::Id::new(("gta-row", index));
            let response = look::row(ui, rect, id, [title, detail, ""], selected, scale);
            if response.clicked() || (selected && keyboard_select) {
                chosen = Some(index);
            }
        }

        let card = Rect::from_min_max(
            Pos2::new(content.left() + list_width + 16.0 * scale, content.top()),
            Pos2::new(
                content.right(),
                content.top() + count as f32 * (row_height + gap) - gap,
            ),
        );
        let painter = ui.painter_at(card);
        painter.rect_filled(card, 10.0 * scale, SURFACE);
        let inner = card.shrink(22.0 * scale);
        let title = painter.layout(
            self.location(coordinates).into(),
            ui_theme::display(28.0 * scale),
            WHITE,
            inner.width(),
        );
        let mut y = inner.top() + title.size().y + 14.0 * scale;
        painter.galley(inner.min, title, WHITE);
        let mut facts = vec![
            ("Time", format!("{:02}:{:02}", self.clock.0, self.clock.1)),
            ("Session", self.session()),
        ];
        if self.network_active {
            facts.push(("Connection", self.network_status.clone()));
        }
        for (name, value) in facts {
            painter.hline(inner.x_range(), y, egui::Stroke::new(1.0, BORDER));
            y += 18.0 * scale;
            for (at, align, text, color) in [
                (inner.left(), egui::Align2::LEFT_CENTER, name, MUTED),
                (
                    inner.right(),
                    egui::Align2::RIGHT_CENTER,
                    value.as_str(),
                    WHITE,
                ),
            ] {
                let font = FontId::proportional(14.5 * scale);
                painter.text(Pos2::new(at, y), align, text, font, color);
            }
            y += 18.0 * scale;
        }
        // Who else is here, as many as fit.
        if self.network_active {
            y += 10.0 * scale;
            let mut at = Pos2::new(inner.left(), y);
            for name in &self.network_players {
                let galley = painter.layout_no_wrap(
                    name.clone(),
                    FontId::proportional(13.5 * scale),
                    Color32::PLACEHOLDER,
                );
                let size = galley.size() + Vec2::new(20.0, 10.0) * scale;
                if at.x + size.x > inner.right() {
                    at = Pos2::new(inner.left(), at.y + size.y + gap);
                }
                if at.y + size.y > inner.bottom() {
                    break;
                }
                painter.rect_filled(Rect::from_min_size(at, size), size.y / 2.0, SELECTED);
                painter.galley(at + Vec2::new(10.0, 5.0) * scale, galley, WHITE);
                at.x += size.x + gap;
            }
        }
        if let Some(index) = chosen {
            self.selected = index;
            action = self.choose_pause_item();
        }
        action
    }
}
