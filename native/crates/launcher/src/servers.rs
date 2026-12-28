//! Server browser laid out like the FiveM client's: tabs, a searchable
//! table of servers, a details panel with one Connect button, and direct
//! connect as a dialog.
use super::{
    log_error, primary,
    shell::{self, glyph, palette::HOVER},
    surface, Favorite, Launcher, ACCENT, MUTED, SURFACE, SURFACE_HIGH, TEXT,
};
use eframe::egui::{self, Color32, RichText};

#[derive(Clone, Copy, PartialEq, Default)]
pub enum ServerTab {
    #[default]
    All,
    Favorites,
    History,
}
/// One row in the table, whether live from the relay or saved locally.
#[derive(Clone)]
struct Row {
    key: String,
    name: String,
    detail: String,
    players: Option<(usize, usize)>,
    compatible: bool,
    /// Listed in the community list but did not answer, and why.
    offline: Option<String>,
    /// The content pack the server plays on, when it said so.
    world: Option<String>,
    /// Description, tags, language, rules and Discord the server shares.
    card: Option<sa_net::ServerCard>,
    server: Favorite,
    saved: Option<usize>,
}

/// A community list entry as something to join or save.
fn direct(entry: &crate::community::Entry) -> Favorite {
    Favorite {
        name: entry.name.clone(),
        address: entry.address.clone(),
        relay: false,
        code: String::new(),
    }
}
fn initial(name: &str) -> String {
    name.chars()
        .find(|c| c.is_alphanumeric())
        .map(|c| c.to_uppercase().to_string())
        .unwrap_or_else(|| "?".into())
}

/// A table row: square icon, name and detail, players and status columns.
fn server_row(ui: &mut egui::Ui, row: &Row, selected: bool) -> egui::Response {
    let width = ui.available_width();
    let (rect, response) = ui.allocate_exact_size(egui::vec2(width, 58.), egui::Sense::click());
    let fill = if selected {
        HOVER
    } else if response.hovered() {
        SURFACE_HIGH
    } else {
        SURFACE
    };
    let painter = ui.painter_at(rect);
    painter.rect_filled(rect, 10, fill);
    if selected || response.has_focus() {
        painter.rect_stroke(
            rect,
            10,
            egui::Stroke::new(1.5, ACCENT),
            egui::StrokeKind::Inside,
        );
    }
    let icon = egui::Rect::from_center_size(
        rect.left_center() + egui::vec2(32., 0.),
        egui::vec2(36., 36.),
    );
    painter.rect_filled(icon, 8, shell::tint(&row.name, 0.42, 0.45));
    painter.text(
        icon.center(),
        egui::Align2::CENTER_CENTER,
        initial(&row.name),
        shell::semibold(17.),
        Color32::WHITE,
    );
    let text_left = icon.right() + 14.;
    let columns = width > 560.;
    let name_width = if columns { width - 340. } else { width - 80. };
    let name =
        egui::text::LayoutJob::simple_singleline(row.name.clone(), shell::semibold(15.), TEXT);
    let galley = ui.fonts_mut(|f| f.layout_job(name));
    painter
        .with_clip_rect(egui::Rect::from_min_size(
            egui::pos2(text_left, rect.top()),
            egui::vec2(name_width.max(40.), rect.height()),
        ))
        .galley(egui::pos2(text_left, rect.top() + 9.), galley, TEXT);
    let text_clip = egui::Rect::from_min_size(
        egui::pos2(text_left, rect.top()),
        egui::vec2(name_width.max(40.), rect.height()),
    );
    painter.with_clip_rect(text_clip).text(
        egui::pos2(text_left, rect.top() + 34.),
        egui::Align2::LEFT_TOP,
        &row.detail,
        egui::FontId::proportional(13.),
        MUTED,
    );
    if columns {
        let players = row
            .players
            .map(|(n, max)| format!("{n} / {max}"))
            .unwrap_or_else(|| "—".into());
        painter.text(
            egui::pos2(rect.right() - 230., rect.center().y),
            egui::Align2::LEFT_CENTER,
            players,
            egui::FontId::proportional(15.),
            TEXT,
        );
        let (status, color) = if row.offline.is_some() {
            ("Offline", Color32::from_rgb(170, 110, 100))
        } else if !row.compatible {
            ("Update needed", Color32::from_rgb(230, 120, 90))
        } else if row.players.is_some_and(|(n, max)| n >= max) {
            ("Full", Color32::from_rgb(230, 170, 90))
        } else if row.players.is_some() {
            ("Online", Color32::from_rgb(120, 205, 130))
        } else {
            ("Saved", MUTED)
        };
        painter.circle_filled(egui::pos2(rect.right() - 118., rect.center().y), 4., color);
        painter.text(
            egui::pos2(rect.right() - 108., rect.center().y),
            egui::Align2::LEFT_CENTER,
            status,
            egui::FontId::proportional(14.),
            color,
        );
    }
    response.widget_info(|| {
        egui::WidgetInfo::selected(egui::WidgetType::Button, true, selected, &row.name)
    });
    response
}

impl Launcher {
    /// A community list entry with the status its server gave.
    fn community_row(&self, server: &crate::community::Server) -> Row {
        let entry = &server.entry;
        let about = if entry.description.is_empty() {
            entry.address.clone()
        } else {
            format!("{} · {}", entry.description, entry.address)
        };
        match &server.status {
            crate::community::Status::Online {
                address,
                info,
                ping,
            } => {
                let world = info.content_pack.clone();
                let card = info.card.clone();
                let detail = format!(
                    "{about} · {} · {} ms",
                    world.as_deref().unwrap_or("San Andreas"),
                    ping.as_millis()
                );
                let address = address.to_string();
                Row {
                    key: format!("community:{}", entry.address),
                    name: entry.name.clone(),
                    detail,
                    players: Some((info.players, info.capacity)),
                    compatible: info.version == sa_net::VERSION,
                    offline: None,
                    world,
                    card,
                    saved: self.config.favorites.iter().position(|f| {
                        !f.relay && (f.address == address || f.address == entry.address)
                    }),
                    server: direct(entry),
                }
            }
            crate::community::Status::Offline(reason) => Row {
                key: format!("community:{}", entry.address),
                name: entry.name.clone(),
                detail: format!("{about} · {reason}"),
                players: None,
                compatible: true,
                offline: Some(reason.clone()),
                world: None,
                card: None,
                saved: None,
                server: direct(entry),
            },
        }
    }
    fn rows(&self) -> Vec<Row> {
        let search = self.search.to_lowercase();
        let mut rows: Vec<Row> = match self.server_tab {
            ServerTab::All => self
                .community
                .iter()
                .map(|server| self.community_row(server))
                .chain(self.servers.iter().map(|server| Row {
                    key: format!("live:{}", server.code),
                    name: server.name.clone(),
                    detail: format!("Join code {} · relay {}", server.code, self.config.relay),
                    players: Some((server.players, server.capacity)),
                    compatible: server.version == sa_net::VERSION,
                    offline: None,
                    world: None,
                    card: None,
                    server: Favorite {
                        name: server.name.clone(),
                        address: self.config.relay.clone(),
                        relay: true,
                        code: server.code.clone(),
                    },
                    saved: self.config.favorites.iter().position(|f| {
                        f.relay && f.address == self.config.relay && f.code == server.code
                    }),
                }))
                .collect(),
            ServerTab::Favorites => self
                .config
                .favorites
                .iter()
                .enumerate()
                .map(|(index, f)| saved_row(f, Some(index)))
                .collect(),
            ServerTab::History => self
                .config
                .last_session
                .iter()
                .map(|f| saved_row(f, None))
                .collect(),
        };
        rows.retain(|r| {
            r.name.to_lowercase().contains(&search)
                || r.card.as_ref().is_some_and(|c| {
                    c.tags.iter().any(|t| t.to_lowercase().contains(&search))
                        || c.description.to_lowercase().contains(&search)
                })
        });
        rows
    }

    pub(super) fn multiplayer(&mut self, ui: &mut egui::Ui) {
        if !self.browser_initialized {
            self.browser_initialized = true;
            self.browse_community();
            if !self.config.relay.trim().is_empty() {
                self.browse();
            }
        }
        if self.favorites_only {
            self.server_tab = ServerTab::Favorites;
            self.favorites_only = false;
        }
        let relay = !self.config.relay.trim().is_empty();
        let mut refresh = false;
        shell::page_header(
            ui,
            "Servers",
            "Play together: join a friend, or pick a public server.",
            |ui| {
                refresh = ui
                    .add_enabled(
                        self.browser_worker.is_none()
                            && self.community_worker.is_none()
                            && (relay || self.community_source.is_some()),
                        shell::icon_button(glyph::ARROWS_CLOCKWISE, "Refresh"),
                    )
                    .clicked();
            },
        );
        if refresh {
            self.browse_community();
            if relay {
                self.browse();
            }
        }
        self.join_box(ui);
        ui.horizontal_wrapped(|ui| {
            const TABS: [ServerTab; 3] = [ServerTab::All, ServerTab::Favorites, ServerTab::History];
            let current = TABS.iter().position(|tab| *tab == self.server_tab);
            if let Some(picked) =
                shell::segmented(ui, &["All servers", "Favorites", "History"], current)
            {
                self.server_tab = TABS[picked];
                self.selected_server = None;
            }
            ui.add_space(8.);
            ui.add(
                egui::TextEdit::singleline(&mut self.search)
                    .hint_text("Search servers")
                    .desired_width(240.)
                    .margin(egui::vec2(12., 9.)),
            );
        });
        ui.add_space(12.);
        self.browser_notices(ui);

        let rows = self.rows();
        let wide = ui.available_width() >= 980.;
        let list_width = if wide {
            ui.available_width() - 380.
        } else {
            ui.available_width()
        };
        ui.horizontal_top(|ui| {
            ui.allocate_ui(egui::vec2(list_width, 0.), |ui| {
                ui.vertical(|ui| {
                    if !rows.is_empty() && list_width > 560. {
                        ui.horizontal(|ui| {
                            ui.add_space(64.);
                            ui.label(RichText::new("SERVER").small().color(MUTED));
                            ui.add_space((list_width - 64. - 300.).max(10.));
                            ui.label(RichText::new("PLAYERS").small().color(MUTED));
                            ui.add_space(46.);
                            ui.label(RichText::new("STATUS").small().color(MUTED));
                        });
                    }
                    ui.spacing_mut().item_spacing.y = 4.;
                    for row in &rows {
                        let selected = self.selected_server.as_deref() == Some(row.key.as_str());
                        let response = server_row(ui, row, selected);
                        if response.clicked() {
                            self.selected_server = Some(row.key.clone());
                        }
                        if response.double_clicked() && row.offline.is_none() {
                            self.join(row.server.clone());
                        }
                    }
                    if rows.is_empty() {
                        self.empty_tab(ui);
                    }
                });
            });
            if wide {
                ui.add_space(16.);
                ui.vertical(|ui| {
                    ui.set_width(364.);
                    self.details(ui, &rows);
                });
            }
        });
        if !wide {
            ui.add_space(12.);
            self.details(ui, &rows);
        }
        self.options_dialog(ui);
    }

    fn browser_notices(&mut self, ui: &mut egui::Ui) {
        if self.server_tab != ServerTab::All {
            return;
        }
        if self.community_worker.is_some() {
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label("Loading the community server list...");
            });
        } else if let Some(error) = self.community_error.clone() {
            surface(ui, |ui| {
                ui.colored_label(ACCENT, "The community server list could not be loaded.");
                ui.horizontal_wrapped(|ui| {
                    if ui.button("Retry").clicked() {
                        self.browse_community();
                    }
                });
                ui.collapsing("Details", |ui| {
                    ui.label(error);
                });
            });
        }
        if self.browser_worker.is_some() {
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label("Loading server directory...");
            });
        } else if let Some(error) = self.browser_error.clone() {
            surface(ui, |ui| {
                ui.colored_label(
                    ACCENT,
                    "Server directory unavailable. Offline free roam is still available.",
                );
                ui.horizontal_wrapped(|ui| {
                    if ui.button("Retry").clicked() {
                        self.browse();
                    }
                    if ui.button("Join options").clicked() {
                        self.direct_open = true;
                    }
                });
                ui.collapsing("Details", |ui| {
                    ui.label(error);
                    ui.small("Check the relay address and ask the host whether the relay is running. Technical errors are recorded in the launcher log.");
                });
            });
        } else if self.config.relay.trim().is_empty() {
        } else if self.browser_time.is_none() {
            ui.label("Refresh to load servers from your configured relay.");
        } else if self
            .config
            .relay
            .parse::<std::net::SocketAddr>()
            .is_ok_and(|a| a.ip().is_loopback())
        {
            ui.small("Local relay: this address connects only to a service on this PC.");
        }
        if let Some(error) = self.connection_error.clone() {
            surface(ui, |ui| {
                ui.colored_label(ACCENT, error);
            });
        }
        ui.add_space(4.);
    }

    fn empty_tab(&mut self, ui: &mut egui::Ui) {
        let (icon, heading, body) = match self.server_tab {
            ServerTab::All
                if !self.search.is_empty()
                    && !(self.servers.is_empty() && self.community.is_empty()) =>
            {
                (
                    glyph::MAGNIFYING_GLASS,
                    "Nothing found",
                    "No servers match this search.",
                )
            }
            ServerTab::All if self.community_worker.is_some() || self.browser_worker.is_some() => {
                return
            }
            ServerTab::All => (
                glyph::HARD_DRIVES,
                "No public servers yet",
                "Got an address from a friend? Paste it in the box above. Running a server? Add it to the community list on GitHub.",
            ),
            ServerTab::Favorites => (
                glyph::STAR,
                "No favorites yet",
                "Pick a server and add it to favorites to find it here.",
            ),
            ServerTab::History => (
                glyph::CLOCK_COUNTER_CLOCKWISE,
                "No history yet",
                "Servers you join show up here.",
            ),
        };
        shell::empty_state(ui, icon, heading, body, None);
    }

    fn details(&mut self, ui: &mut egui::Ui, rows: &[Row]) {
        let row = rows
            .iter()
            .find(|r| self.selected_server.as_deref() == Some(r.key.as_str()))
            .or(rows.first())
            .cloned();
        let Some(row) = row else { return };
        egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(10)
            .inner_margin(20)
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.label(RichText::new(&row.name).font(shell::semibold(20.)));
                ui.label(RichText::new(&row.detail).small().color(MUTED));
                ui.add_space(10.);
                if let Some((players, capacity)) = row.players {
                    ui.label(format!("{players} of {capacity} players"));
                    ui.add(
                        egui::ProgressBar::new(players as f32 / capacity.max(1) as f32)
                            .fill(ACCENT)
                            .desired_height(6.),
                    );
                }
                if let Some(card) = &row.card {
                    server_card(ui, card);
                }
                if let Some(reason) = &row.offline {
                    ui.colored_label(
                        Color32::from_rgb(230, 120, 90),
                        format!("This server did not answer: {reason}."),
                    );
                }
                if row.world.is_some() {
                    ui.label(
                        RichText::new("Has its own world. SARE gets it for you when you join.")
                            .size(12.5)
                            .color(MUTED),
                    );
                }
                ui.add_space(10.);
                let full = row.players.is_some_and(|(n, max)| n >= max);
                let can_join = row.offline.is_none() && self.testbed_ready();
                let connect = ui
                    .add_enabled_ui(can_join, |ui| {
                        ui.add_sized(
                            [ui.available_width(), 44.],
                            primary(if full { "Join the queue" } else { "Join" }),
                        )
                    })
                    .inner
                    .on_disabled_hover_text(if row.offline.is_some() {
                        "The server is offline"
                    } else {
                        "Close the running game first"
                    });
                if connect.clicked() {
                    self.join(row.server.clone());
                }
                ui.add_space(4.);
                ui.horizontal_wrapped(|ui| match (row.saved, self.server_tab) {
                    (None, _) if row.offline.is_some() => {}
                    (None, _) => {
                        if ui.button("Add to favorites").clicked() {
                            self.favorite(row.server.clone());
                        }
                    }
                    (Some(index), _) => {
                        ui.label(RichText::new("Favorite").color(ACCENT));
                        if ui.button("Remove").clicked() {
                            self.config.favorites.remove(index);
                            self.selected_server = None;
                            if let Err(e) = self.config.save() {
                                let error = format!("Could not save favorites: {e}");
                                log_error(&error);
                                self.connection_error = Some(error);
                            }
                        }
                        if ui.button("Edit").clicked() {
                            self.edit_server(&row.server);
                        }
                    }
                });
            });
    }

    fn edit_server(&mut self, server: &Favorite) {
        if server.relay {
            self.config.relay = server.address.clone();
            self.address = server.code.clone();
            self.servers.clear();
            self.browser_time = None;
            self.browser_error = None;
        } else {
            self.address = server.address.clone();
        }
        self.direct_open = true;
    }
}

impl Launcher {
    pub(super) fn start_connection_check(&mut self, address: String) {
        let (send, receive) = std::sync::mpsc::channel();
        let target = address.clone();
        std::thread::spawn(move || {
            let steps = match crate::community::resolve(&target) {
                Ok(socket) => {
                    // A throwaway identity: the test never uses the player's
                    // own license, so it can't get them banned or kicked.
                    sa_net::set_identity_secret(&sa_net::identity::nonce());
                    sa_net::check::check(socket)
                }
                Err(error) => vec![sa_net::check::Step {
                    name: "Find the server",
                    ok: false,
                    detail: error,
                }],
            };
            let _ = send.send(steps);
        });
        self.check_result = None;
        self.connection_check = Some((address, receive));
    }
    pub(super) fn connection_check_results(&mut self, ui: &mut egui::Ui) {
        if let Some((address, receive)) = &self.connection_check {
            match receive.try_recv() {
                Ok(steps) => {
                    self.check_result = Some((address.clone(), steps));
                    self.connection_check = None;
                }
                Err(std::sync::mpsc::TryRecvError::Empty) => {
                    ui.horizontal(|ui| {
                        ui.spinner();
                        ui.label(format!("Testing {address}…"));
                    });
                    ui.ctx()
                        .request_repaint_after(std::time::Duration::from_millis(100));
                    return;
                }
                Err(_) => self.connection_check = None,
            }
        }
        let Some((address, steps)) = &self.check_result else {
            return;
        };
        ui.add_space(6.);
        ui.label(RichText::new(format!("Connection test: {address}")).strong());
        for step in steps {
            let (mark, colour) = if step.ok {
                ("✔", crate::ui_theme::SUCCESS)
            } else {
                ("✖", Color32::from_rgb(230, 120, 90))
            };
            ui.horizontal_wrapped(|ui| {
                ui.colored_label(colour, mark);
                ui.label(RichText::new(step.name).strong());
                ui.label(RichText::new(&step.detail).small());
            });
        }
    }
}

/// What a server says about itself: description, tags, language, rules
/// and its Discord invite.
fn server_card(ui: &mut egui::Ui, card: &sa_net::ServerCard) {
    ui.add_space(8.);
    if !card.description.is_empty() {
        ui.label(&card.description);
    }
    if !card.tags.is_empty() || !card.locale.is_empty() {
        ui.horizontal_wrapped(|ui| {
            if !card.locale.is_empty() {
                ui.label(
                    RichText::new(format!("🌐 {}", card.locale))
                        .small()
                        .color(MUTED),
                );
            }
            for tag in &card.tags {
                egui::Frame::new()
                    .fill(Color32::from_white_alpha(18))
                    .corner_radius(4)
                    .inner_margin(egui::Margin::symmetric(6, 2))
                    .show(ui, |ui| ui.label(RichText::new(tag).small()));
            }
        });
    }
    if !card.rules.is_empty() {
        ui.label(RichText::new("Rules").strong());
        for (n, rule) in card.rules.iter().enumerate() {
            ui.label(RichText::new(format!("{}. {rule}", n + 1)).small());
        }
    }
    if !card.discord.is_empty() {
        ui.hyperlink_to("Join the server's Discord", &card.discord);
    }
}

fn saved_row(f: &Favorite, saved: Option<usize>) -> Row {
    Row {
        key: format!("saved:{}:{}:{}", f.relay, f.address, f.code),
        name: f.name.clone(),
        detail: if f.relay {
            format!("Join code {} · relay {}", f.code, f.address)
        } else {
            f.address.clone()
        },
        players: None,
        compatible: true,
        offline: None,
        world: None,
        card: None,
        server: f.clone(),
        saved,
    }
}
