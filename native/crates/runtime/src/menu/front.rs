//! The title screen: the wordmark and one column of choices over the artwork.
use super::*;

/// Entries of the title screen: three large ones and eight small ones.
pub(super) const ITEMS: usize = 11;
const INTERIORS_ITEM: usize = 6;

impl Menu {
    /// Whether this world has title screen entry `index`: the interiors
    /// belong to the original state.
    pub(super) fn front_has(&self, index: usize) -> bool {
        index != INTERIORS_ITEM || self.pack_travel.is_none()
    }
    /// What choosing the selected title screen entry does.
    pub(super) fn choose_front_item(&mut self) -> Option<Action> {
        self.open(match self.selected {
            0 => return Some(Action::Play),
            1 => Page::Map,
            2 => Page::Settings,
            3 => Page::Controls,
            4 => Page::Mods,
            5 => Page::Wardrobe,
            INTERIORS_ITEM => Page::Interiors,
            7 => Page::Cars,
            8 => Page::Peds,
            9 => Page::Quit,
            _ => Page::Network,
        });
        None
    }

    pub(super) fn front_menu(
        &mut self,
        ui: &mut egui::Ui,
        screen: Rect,
        scale: f32,
        coordinates: [f32; 3],
    ) -> Option<Action> {
        let ctx = ui.ctx().clone();
        let painter = ui.painter().clone();
        ui_theme::horizon(&painter, screen);
        if ctx.input(|i| i.key_pressed(egui::Key::ArrowDown)) {
            self.step(true, ITEMS);
        }
        if ctx.input(|i| i.key_pressed(egui::Key::ArrowUp)) {
            self.step(false, ITEMS);
        }
        let keyboard_select =
            !ctx.egui_wants_keyboard_input() && ctx.input(|i| i.key_pressed(egui::Key::Enter));

        let left = screen.left() + (screen.width() * 0.065).max(36.0 * scale);
        let right = screen.right() - (left - screen.left());
        let width = (right - left).min(440.0 * scale);
        let gap = 8.0 * scale;
        let small = 42.0 * scale;
        let large = 58.0 * scale;
        let column = 118.0 * scale + 3.0 * (large + gap) + 4.0 * (small + gap);
        let footer = screen.bottom() - 34.0 * scale;
        let top = screen.top() + ((footer - 20.0 * scale - screen.top() - column) / 2.0).max(8.0);

        painter.text(
            Pos2::new(left, top),
            egui::Align2::LEFT_TOP,
            "SARE",
            ui_theme::title(64.0 * scale),
            WHITE,
        );
        painter.text(
            Pos2::new(left + 2.0 * scale, top + 74.0 * scale),
            egui::Align2::LEFT_TOP,
            self.location(coordinates),
            ui_theme::semibold(17.0 * scale),
            MUTED,
        );

        let mut chosen = None;
        let mut y = top + 118.0 * scale;
        let play = if self.has_checkpoint {
            ("Continue", "Return to where you left off")
        } else {
            ("Play", "Start exploring")
        };
        for (index, (title, detail)) in [
            (0, play),
            (10, ("Multiplayer", "Host a session or join your friends")),
            (1, ("Map", "See the world and choose where to go")),
        ] {
            let rect = Rect::from_min_size(Pos2::new(left, y), Vec2::new(width, large));
            let selected = self.selected == index;
            let id = egui::Id::new(("front-play", index));
            let response = look::row(ui, rect, id, [title, detail, ""], selected, scale);
            if response.clicked() || (selected && keyboard_select) {
                chosen = Some(index);
            }
            y += large + gap;
        }
        let others = [
            (2, "Settings"),
            (3, "Controls"),
            (7, "Vehicles"),
            (8, "Player"),
            (5, "Wardrobe"),
            (4, "Resources"),
            (INTERIORS_ITEM, "Interiors"),
            (9, "Quit"),
        ];
        let half = (width - gap) / 2.0;
        for (slot, (index, title)) in others
            .into_iter()
            .filter(|(index, _)| self.front_has(*index))
            .enumerate()
        {
            let rect = Rect::from_min_size(
                Pos2::new(
                    left + (slot % 2) as f32 * (half + gap),
                    y + (slot / 2) as f32 * (small + gap),
                ),
                Vec2::new(half, small),
            );
            let selected = self.selected == index;
            let id = egui::Id::new(("nav", index));
            let response = look::row(ui, rect, id, [title, "", ""], selected, scale);
            if response.clicked() || (selected && keyboard_select) {
                chosen = Some(index);
            }
        }

        if !self.message.is_empty() {
            let galley = painter.layout(
                self.message.clone(),
                FontId::proportional(14.0 * scale),
                GOLD,
                (right - left - width - 40.0 * scale).max(160.0 * scale),
            );
            painter.galley(Pos2::new(right - galley.size().x, top), galley, GOLD);
        }
        let hint = look::hint_right(&painter, Pos2::new(right, footer), "Enter", "Select", scale);
        if screen.width() > 950.0 {
            painter.text(
                hint.left_center() - Vec2::new(20.0 * scale, 0.0),
                egui::Align2::RIGHT_CENTER,
                format!("v{}", sa_client::VERSION),
                FontId::proportional(13.0 * scale),
                MUTED,
            );
        }
        chosen.and_then(|index| {
            self.selected = index;
            self.choose_front_item()
        })
    }
}
