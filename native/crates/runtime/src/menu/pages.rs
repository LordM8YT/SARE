//! The pause menu's list and form pages.
use super::*;
use look::{button, field, heading, label, list_row, note, panel};

/// The keys that do something, and what they do.
type Binding = (&'static [&'static str], &'static str);

const KEYBOARD: [(&str, &[Binding]); 3] = [
    (
        "On foot",
        &[
            (&["W", "A", "S", "D"], "Move"),
            (&["Mouse"], "Look around"),
            (&["Shift"], "Run"),
            (&["Space"], "Jump"),
            (&["Left click"], "Shoot"),
            (&["Right click"], "Aim"),
            (&["F"], "Enter the nearest car"),
            (&["G"], "Ride in another player's car"),
        ],
    ),
    (
        "Driving",
        &[
            (&["W", "S"], "Accelerate and brake"),
            (&["A", "D"], "Steer"),
            (&["Space"], "Handbrake"),
            (&["W + S"], "Burnout when standing still"),
            (&["↑", "↓"], "Tip the nose in the air"),
            (&["Space + A", "D"], "Roll in the air"),
            (&["F"], "Leave the car"),
        ],
    ),
    (
        "Menus and camera",
        &[
            (&["Esc"], "Pause or go back"),
            (&["M"], "Map"),
            (&["F6"], "Wardrobe"),
            (&["F9"], "Spawn a car"),
            (&["V"], "First or third person"),
            (&["C"], "Concert view at a video screen"),
            (&["R"], "Return to the start"),
            (&["P"], "Walk or fly freely"),
            (&["Q", "E"], "Fly down and up"),
        ],
    ),
];
const ORIGINAL_STATE: &[Binding] = &[
    (&["I"], "Interiors"),
    (&["1 – 9"], "Travel to a map region"),
];
const CONTROLLER: &[Binding] = &[
    (&["Left stick"], "Move and steer"),
    (&["Right stick"], "Look around"),
    (&["A"], "Jump or select"),
    (&["X"], "Run"),
    (&["Y"], "Enter or leave a car"),
    (&["RT"], "Accelerate or shoot"),
    (&["LT"], "Brake, reverse or aim"),
    (&["RT + LT"], "Burnout when standing still"),
    (&["LB"], "Handbrake"),
    (&["LB + left stick"], "Roll in the air"),
    (&["LB", "RB"], "Switch tab in the menu"),
    (&["Start"], "Pause"),
    (&["Back"], "Map"),
    (&["B"], "Go back in the menu"),
];

/// One group of controls: what each key does, and its key caps.
fn control_group(ui: &mut egui::Ui, name: &str, rows: &[Binding], scale: f32) {
    panel(ui, scale, |ui| {
        ui.spacing_mut().item_spacing.y = 0.0;
        ui.label(RichText::new(name).font(ui_theme::semibold(17.0 * scale)));
        ui.add_space(8.0 * scale);
        for (keys, action) in rows {
            let size = Vec2::new(ui.available_width(), 31.0 * scale);
            let (rect, _) = ui.allocate_exact_size(size, Sense::hover());
            ui.painter().text(
                rect.left_center(),
                egui::Align2::LEFT_CENTER,
                *action,
                FontId::proportional(14.0 * scale),
                MUTED,
            );
            look::keys_right(ui.painter(), rect.right_center(), keys, scale);
        }
    });
}

impl Menu {
    /// Arrow keys move through a list of `count`; returns (moved, Enter).
    fn list_keys(&mut self, ctx: &egui::Context, count: usize) -> (bool, bool) {
        if count == 0 || ctx.egui_wants_keyboard_input() {
            return (false, false);
        }
        let [up, down, enter] = ctx.input(|i| {
            [egui::Key::ArrowUp, egui::Key::ArrowDown, egui::Key::Enter].map(|k| i.key_pressed(k))
        });
        if up || down {
            self.step(down, count);
        }
        (up || down, enter)
    }

    pub(super) fn draw_page(
        &mut self,
        ui: &mut egui::Ui,
        scale: f32,
        page: Page,
    ) -> Option<Action> {
        ui.spacing_mut().item_spacing = Vec2::splat(6.0 * scale);
        for style in [egui::TextStyle::Body, egui::TextStyle::Button] {
            let font = FontId::proportional(14.5 * scale);
            ui.style_mut().text_styles.insert(style, font);
        }
        let action = match page {
            Page::Controls => {
                self.controls_page(ui, scale);
                None
            }
            Page::Interiors => self.interiors_page(ui, scale),
            Page::Wardrobe => self.wardrobe_page(ui, scale),
            Page::Network => self.network_page(ui, scale),
            Page::Commands => {
                self.commands_page(ui, scale);
                None
            }
            Page::Cars | Page::Peds => self.models_page(ui, scale, page),
            Page::Mods => {
                self.resources_page(ui, scale);
                None
            }
            Page::Quit => self.quit_page(ui, scale),
            Page::Main | Page::Pause | Page::Map | Page::Settings => None,
        };
        if !self.message.is_empty() {
            ui.add_space(12.0 * scale);
            ui.label(RichText::new(&self.message).color(GOLD));
        }
        action
    }

    fn controls_page(&mut self, ui: &mut egui::Ui, scale: f32) {
        let gap = 14.0 * scale;
        ui.spacing_mut().item_spacing = Vec2::splat(gap);
        // Two columns of key caps need room; stack everything without it.
        let columns = if ui.available_width() < 820.0 * scale {
            1
        } else {
            3
        };
        self.script_keys_panel(ui, scale);
        ui.columns(columns, |columns| {
            let count = columns.len();
            let [foot, driving, menus] = KEYBOARD;
            control_group(&mut columns[0], foot.0, foot.1, scale);
            control_group(&mut columns[0], driving.0, driving.1, scale);
            let mut keys = menus.1.to_vec();
            if self.pack_travel.is_none() {
                keys.extend(ORIGINAL_STATE);
            }
            control_group(&mut columns[1 % count], menus.0, &keys, scale);
            control_group(&mut columns[2 % count], "Controller", CONTROLLER, scale);
        });
    }

    /// The keys of the server's scripts, which the player can change.
    fn script_keys_panel(&mut self, ui: &mut egui::Ui, scale: f32) {
        if self.script_keys.is_empty() {
            return;
        }
        let (mut choose, mut default) = (None, None);
        panel(ui, scale, |ui| {
            ui.spacing_mut().item_spacing.y = 0.0;
            ui.label(RichText::new("This server's keys").font(ui_theme::semibold(17.0 * scale)));
            ui.add_space(4.0 * scale);
            note(ui, "Click a key to change it. SARE remembers it.", scale);
            ui.add_space(8.0 * scale);
            for (index, mapping) in self.script_keys.iter().enumerate() {
                let choosing = self.choosing_key == Some(index);
                let key = match mapping.key.as_str() {
                    _ if choosing => "Press a key, Esc to cancel",
                    "" => "Not set",
                    key => key,
                };
                ui.horizontal(|ui| {
                    let width = ui.available_width();
                    let (rect, _) = ui
                        .allocate_exact_size(Vec2::new(width * 0.5, 34.0 * scale), Sense::hover());
                    ui.painter().with_clip_rect(rect).text(
                        rect.left_center(),
                        egui::Align2::LEFT_CENTER,
                        &mapping.description,
                        FontId::proportional(14.0 * scale),
                        MUTED,
                    );
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        ui.push_id(index, |ui| {
                            if button(ui, key, choosing, false, scale).clicked() {
                                choose = Some(index);
                            }
                            if mapping.key != mapping.default
                                && button(ui, "Default", false, false, scale).clicked()
                            {
                                default = Some(mapping.id());
                            }
                        });
                    });
                });
            }
        });
        if choose.is_some() {
            self.choosing_key = choose;
        }
        if let Some(id) = default {
            self.settings.script_keys.remove(&id);
        }
    }
    /// The key pressed for the command being changed; `None` cancels.
    pub fn choose_key(&mut self, key: Option<&str>) {
        let index = self.choosing_key.take();
        let mapping = index.and_then(|index| self.script_keys.get(index));
        if let (Some(mapping), Some(key)) = (mapping, key) {
            let keys = &mut self.settings.script_keys;
            if key == mapping.default {
                keys.remove(&mapping.id());
            } else {
                keys.insert(mapping.id(), key.into());
            }
        }
    }

    fn interiors_page(&mut self, ui: &mut egui::Ui, scale: f32) -> Option<Action> {
        heading(
            ui,
            "Interiors",
            "The interior loads before you travel. Press R to go back outside.",
            scale,
        );
        let (_, enter) = self.list_keys(&ui.ctx().clone(), INTERIORS.len());
        let width = ui.available_width().min(560.0 * scale);
        let mut action = None;
        for (index, room) in INTERIORS.iter().enumerate() {
            let selected = self.selected == index;
            let id = ("interior", index);
            let row = list_row(ui, width, id, [room.name, "", "Travel"], selected, scale);
            if row.clicked() || (selected && enter) {
                action = Some(Action::Interior(index));
            }
        }
        action
    }

    fn wardrobe_page(&mut self, ui: &mut egui::Ui, scale: f32) -> Option<Action> {
        let text = if self.clothes.is_empty() {
            "This character has no extra clothes."
        } else {
            "Choose what to wear."
        };
        heading(ui, "Wardrobe", text, scale);
        let (_, enter) = self.list_keys(&ui.ctx().clone(), self.clothes.len());
        let width = ui.available_width().min(560.0 * scale);
        let mut action = None;
        for (index, (name, enabled)) in self.clothes.iter_mut().enumerate() {
            let selected = self.selected == index;
            let row = list_row(
                ui,
                width,
                ("clothes", index),
                [name, "", ""],
                selected,
                scale,
            );
            let area = Rect::from_min_max(
                Pos2::new(row.rect.right() - 62.0 * scale, row.rect.top()),
                row.rect.right_bottom(),
            );
            look::switch(ui.painter(), area, *enabled, scale);
            if row.clicked() || (selected && enter) {
                self.selected = index;
                *enabled = !*enabled;
                action = Some(Action::Clothing(index, *enabled));
            }
        }
        action
    }

    fn network_page(&mut self, ui: &mut egui::Ui, scale: f32) -> Option<Action> {
        let ctx = ui.ctx().clone();
        let mut action = None;
        let (_, enter) = self.list_keys(&ctx, if self.relay_mode { 5 } else { 4 });
        let wide = ui.available_width() >= 760.0 * scale;
        ui.spacing_mut().item_spacing.x = 16.0 * scale;
        ui.columns(if wide { 2 } else { 1 }, |columns| {
            panel(&mut columns[0], scale, |ui| {
                action = self.join_form(ui, enter, scale);
            });
            let side = columns.len() - 1;
            panel(&mut columns[side], scale, |ui| {
                if let Some(chosen) = self.session_panel(ui, enter, scale) {
                    action = Some(chosen);
                }
            });
        });
        action
    }

    /// Your name, how to connect, and the buttons to host or join.
    fn join_form(&mut self, ui: &mut egui::Ui, enter: bool, scale: f32) -> Option<Action> {
        ui.spacing_mut().item_spacing.y = 8.0 * scale;
        heading(
            ui,
            "Play together",
            "Host from here or join a server.",
            scale,
        );
        field(ui, "Your name", &mut self.player_name, 24, scale);
        ui.add_enabled_ui(!self.network_active, |ui| {
            ui.add_space(4.0 * scale);
            ui.horizontal(|ui| {
                for (relay, text) in [(false, "By address"), (true, "By join code")] {
                    let chosen = self.relay_mode == relay;
                    let text = RichText::new(text).font(ui_theme::semibold(14.0 * scale));
                    let tab = egui::Button::new(text.color(WHITE))
                        .fill(if chosen {
                            look::SELECTED
                        } else {
                            ui_theme::SURFACE_HIGH
                        })
                        .stroke(egui::Stroke::NONE);
                    if ui.add(tab).clicked() && !chosen {
                        self.relay_mode = relay;
                        self.selected = 0;
                        self.server_list.clear();
                        self.browser_status.clear();
                    }
                }
            });
            if self.relay_mode {
                field(ui, "Join code", &mut self.join_code, 12, scale);
                if field(ui, "Relay address", &mut self.relay_address, 256, scale).changed() {
                    self.server_list.clear();
                }
                ui.checkbox(
                    &mut self.public_session,
                    "Show my session in the server browser",
                );
            } else {
                field(ui, "Address to join", &mut self.join_address, 256, scale);
                field(ui, "Address to host on", &mut self.host_address, 256, scale);
                note(
                    ui,
                    "Friends on your network join your PC's IP address. Over the internet, \
                     forward TCP and UDP port 7777 or make a playit.gg TCP tunnel to it, and share \
                     the address it shows.",
                    scale,
                );
            }
            ui.checkbox(
                &mut self.settings.auto_mod_downloads,
                "Download the server's resources automatically",
            );
        });
        ui.add_space(6.0 * scale);
        let mut action = None;
        ui.horizontal_wrapped(|ui| {
            ui.spacing_mut().item_spacing.x = 8.0 * scale;
            for (index, text, event, enabled) in [
                (0, "Host", Action::Host, !self.network_active),
                (1, "Join", Action::Join, !self.network_active),
                (3, "Enter game", Action::Play, self.network_ready),
                (2, "Disconnect", Action::Disconnect, self.network_active),
            ] {
                // Only what can be done now: host or join, or play or leave.
                if !enabled && (index == 3 || (index == 2) != self.network_active) {
                    continue;
                }
                let selected = self.selected == index;
                let primary = matches!(event, Action::Join | Action::Play);
                if ui
                    .add_enabled_ui(enabled, |ui| button(ui, text, primary, selected, scale))
                    .inner
                    .clicked()
                    || (enabled && selected && enter)
                {
                    action = Some(event);
                }
            }
        });
        action
    }

    /// The session you are in, or the servers a relay knows.
    fn session_panel(&mut self, ui: &mut egui::Ui, enter: bool, scale: f32) -> Option<Action> {
        ui.spacing_mut().item_spacing.y = 8.0 * scale;
        let mut action = None;
        heading(ui, "Session", &self.network_status, scale);
        if !self.session_code.is_empty() {
            label(ui, "Join code to share", scale);
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(&self.session_code)
                        .font(ui_theme::display(24.0 * scale))
                        .color(GOLD),
                );
                if button(ui, "Copy", false, false, scale).clicked() {
                    ui.ctx().copy_text(self.session_code.clone());
                }
            });
        }
        if self.network_active {
            label(
                ui,
                &format!("Players ({})", self.network_players.len()),
                scale,
            );
            for name in &self.network_players {
                ui.label(name);
            }
        } else if !self.relay_mode {
            note(ui, "Up to 20 players. Cars and outfits are shared.", scale);
        }
        if self.relay_mode && !self.network_active {
            let selected = self.selected == 4;
            if button(ui, "Refresh servers", false, selected, scale).clicked()
                || (selected && enter)
            {
                action = Some(Action::Browse);
            }
            if !self.browser_status.is_empty() {
                note(ui, &self.browser_status, scale);
            }
            if self.server_list.is_empty() {
                note(
                    ui,
                    "Refresh to find public servers. For a private one, use your friend's join code.",
                    scale,
                );
            }
            let width = ui.available_width();
            for (index, server) in self.server_list.iter().enumerate() {
                let same = server.version == sa_net::VERSION;
                let players = format!("{} / {}", server.players, server.capacity);
                let detail = if same {
                    ""
                } else {
                    "Needs another SARE version"
                };
                let text = [server.name.as_str(), detail, players.as_str()];
                let open = same && server.players < server.capacity;
                let row = ui
                    .add_enabled_ui(open, |ui| {
                        list_row(ui, width, ("server", index), text, false, scale)
                    })
                    .inner;
                if row.clicked() {
                    self.join_code = server.code.clone();
                    action = Some(Action::Join);
                }
            }
        }
        action
    }

    fn commands_page(&mut self, ui: &mut egui::Ui, scale: f32) {
        heading(
            ui,
            "Commands",
            "/cars, /peds, /mp or /mods opens that page.",
            scale,
        );
        let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
        ui.set_max_width(ui.available_width().min(560.0 * scale));
        let response = field(ui, "Command", &mut self.command, 256, scale);
        if !response.has_focus() {
            response.request_focus();
        }
        if button(ui, "Open", true, false, scale).clicked() || enter {
            self.submit_command();
        }
    }

    /// The cars or player models to choose from, with a search for long lists.
    fn models_page(&mut self, ui: &mut egui::Ui, scale: f32, page: Page) -> Option<Action> {
        let ctx = ui.ctx().clone();
        let mut action = None;
        let cars = page == Page::Cars;
        let (title, text) = if cars {
            ("Vehicles", "It appears beside you, ready to drive.")
        } else {
            (
                "Player",
                "Choose who you play as, or press S to place someone nearby.",
            )
        };
        heading(ui, title, text, scale);
        let names = if cars { &self.cars } else { &self.peds }.clone();
        let width = ui.available_width().min(620.0 * scale);
        let mut typing = false;
        if names.len() > 12 {
            let search = egui::TextEdit::singleline(&mut self.list_filter)
                .hint_text("Search")
                .margin(egui::Margin::symmetric(12, 9))
                .desired_width(width);
            typing = ui.add(search).has_focus();
            ui.add_space(4.0 * scale);
        }
        if !cars && button(ui, "Remove placed people", false, false, scale).clicked() {
            action = Some(Action::ClearPeds);
        }
        let filter = self.list_filter.to_lowercase();
        let visible: Vec<usize> = (0..names.len())
            .filter(|&i| filter.is_empty() || names[i].to_lowercase().contains(&filter))
            .collect();
        let choose = |index| {
            if cars {
                Action::Car(index)
            } else {
                Action::Ped(index)
            }
        };
        let [up, down, enter, place] = ctx.input(|i| {
            [
                egui::Key::ArrowUp,
                egui::Key::ArrowDown,
                egui::Key::Enter,
                egui::Key::S,
            ]
            .map(|key| i.key_pressed(key))
        });
        if let (true, Some(last)) = (up || down, visible.len().checked_sub(1)) {
            let at = visible.iter().position(|&i| i == self.selected);
            self.selected = visible[match (at, down) {
                (None, true) => 0,
                (None, false) => last,
                (Some(at), true) => (at + 1) % visible.len(),
                (Some(at), false) => (at + last) % visible.len(),
            }];
        }
        if visible.contains(&self.selected) {
            if enter {
                action = Some(choose(self.selected));
            } else if !cars && !typing && place {
                action = Some(Action::SpawnPed(self.selected));
            }
        }
        for &index in &visible {
            let selected = index == self.selected;
            ui.horizontal(|ui| {
                let button_width = if cars { 0.0 } else { 122.0 * scale };
                let note = match (selected, cars) {
                    (false, _) => "",
                    (true, true) => "Spawn",
                    (true, false) => "Play as",
                };
                let text = [names[index].as_str(), "", note];
                let row = list_row(
                    ui,
                    width - button_width,
                    ("model", index),
                    text,
                    selected,
                    scale,
                );
                if selected && (up || down) {
                    row.scroll_to_me(None);
                }
                if row.clicked() {
                    self.selected = index;
                    action = Some(choose(index));
                }
                if !cars && button(ui, "Place nearby", false, false, scale).clicked() {
                    action = Some(Action::SpawnPed(index));
                }
            });
        }
        if names.is_empty() {
            note(ui, "There are none in this world.", scale);
        } else if visible.is_empty() {
            note(ui, "Nothing matches the search.", scale);
        }
        action
    }

    fn resources_page(&self, ui: &mut egui::Ui, scale: f32) {
        let text = if self.network_active {
            "What this server uses. Downloaded files are checked and kept for your next visit."
        } else {
            "What is installed on this PC. Put each resource in its own folder under mods/, and \
             restart after a change."
        };
        heading(ui, "Resources", text, scale);
        if self.mods.is_empty() {
            note(ui, "No resources yet.", scale);
        }
        let width = ui.available_width().min(560.0 * scale);
        for name in &self.mods {
            let (rect, _) = ui.allocate_exact_size(Vec2::new(width, 40.0 * scale), Sense::hover());
            ui.painter().rect_filled(rect, 8.0, ui_theme::SURFACE);
            ui.painter().text(
                rect.left_center() + Vec2::new(16.0 * scale, 0.0),
                egui::Align2::LEFT_CENTER,
                name,
                FontId::proportional(15.0 * scale),
                WHITE,
            );
        }
    }

    fn quit_page(&mut self, ui: &mut egui::Ui, scale: f32) -> Option<Action> {
        heading(
            ui,
            "Quit SARE?",
            "You can start again from SARE Client.",
            scale,
        );
        ui.horizontal(|ui| {
            if button(ui, "Stay here", false, false, scale).clicked() {
                self.back();
            }
            let enter = ui.input(|i| i.key_pressed(egui::Key::Enter));
            (button(ui, "Quit", true, true, scale).clicked() || enter).then_some(Action::Quit)
        })
        .inner
    }
}
