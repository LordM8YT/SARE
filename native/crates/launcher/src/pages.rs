//! SARE Client pages built on the experience list: Home, Discover, Library,
//! the experience page, Create, Profile and the social pages. Launching
//! reuses the launcher's existing start paths.
use crate::{
    experience::{self, Experience, Kind},
    local_mods,
    shell::{
        self, glyph,
        palette::{ACCENT, BACKGROUND, MUTED, SURFACE, TEXT},
        RowAction,
    },
    Launcher, Page,
};
use eframe::egui::{self, Color32, RichText};
use sa_client::launch::Session;

impl Launcher {
    /// Everything to play; bundled examples live under Create as templates.
    fn games(&self) -> Vec<Experience> {
        self.experiences
            .iter()
            .filter(|e| !e.template)
            .cloned()
            .collect()
    }
    fn templates(&self) -> Vec<Experience> {
        self.experiences
            .iter()
            .filter(|e| e.template)
            .cloned()
            .collect()
    }
    fn find(&self, id: &str) -> Option<Experience> {
        self.experiences.iter().find(|e| e.id == id).cloned()
    }
    pub(super) fn open_experience(&mut self, id: &str) {
        self.selected = Some(id.to_owned());
        self.page = Page::Details;
    }
    fn needs_setup(&self, experience: &Experience) -> bool {
        experience.kind == Kind::SanAndreas && !self.ready() && self.child.is_none()
    }
    fn can_play(&self, experience: &Experience) -> bool {
        match experience.kind {
            Kind::SanAndreas => self.ready(),
            _ => self.testbed_ready(),
        }
    }
    fn play(&mut self, experience: &Experience) {
        match &experience.kind {
            Kind::SanAndreas => self.start_with(Session::Offline, None, None),
            Kind::Testbed => self.start_testbed(),
            Kind::Pack(folder) => self.start_pack(folder.clone()),
        }
    }
    /// Show a grid of tiles; a click opens the experience page.
    fn grid(&mut self, ui: &mut egui::Ui, list: &[Experience]) {
        let refs: Vec<&Experience> = list.iter().collect();
        if let Some(index) = shell::card_grid(ui, &refs, &mut self.covers, self.hero.as_ref()) {
            let id = list[index].id.clone();
            self.open_experience(&id);
        }
    }
    /// One shelf on Home; "See all" goes to `all`.
    fn shelf(
        &mut self,
        ui: &mut egui::Ui,
        heading: &str,
        list: &[Experience],
        all: Page,
        link: Option<&str>,
    ) {
        if list.is_empty() {
            return;
        }
        let refs: Vec<&Experience> = list.iter().collect();
        match shell::shelf(
            ui,
            heading,
            &refs,
            &mut self.covers,
            self.hero.as_ref(),
            link,
        ) {
            Some(RowAction::Open(index)) => {
                let id = list[index].id.clone();
                self.open_experience(&id);
            }
            Some(RowAction::SeeAll) => self.page = all,
            None => {}
        }
    }
    /// The main button for an experience: Play, or Set up for San Andreas
    /// without an installation.
    fn primary_action(&mut self, ui: &mut egui::Ui, experience: &Experience, label: &str) {
        if self.needs_setup(experience) {
            if ui
                .add(shell::icon_button(glyph::FOLDER_OPEN, "Set up"))
                .on_hover_text("Choose your own San Andreas installation in Settings")
                .clicked()
            {
                self.page = Page::Settings;
            }
        } else if ui
            .add_enabled(self.can_play(experience), shell::play_button(label))
            .on_disabled_hover_text("Close the running game first")
            .clicked()
        {
            self.play(experience);
        }
    }

    pub(super) fn home(&mut self, ui: &mut egui::Ui) {
        if !self.greeting
            && !self.config.welcomed
            && matches!(self.config.player.trim(), "" | "Player")
        {
            self.greeting = true;
            self.config.player.clear();
        }
        if self.greeting && !self.config.welcomed {
            self.welcome(ui);
            return;
        }
        // Featured: worlds with their own cover first, then the rest.
        let mut featured: Vec<Experience> = self.games();
        featured.sort_by_key(|e| {
            let own_cover = e
                .pack_folder()
                .is_some_and(|f| f.join("cover.png").is_file());
            (!own_cover, !e.rich, !matches!(e.kind, Kind::Pack(_)))
        });
        if !featured.is_empty() {
            let index = self.featured % featured.len();
            let experience = featured[index].clone();
            let width = ui.available_width();
            let height = (width * 0.36).clamp(230., 360.);
            let (rect, _) = ui.allocate_exact_size(egui::vec2(width, height), egui::Sense::hover());
            if shell::banner(ui, rect, &experience, &mut self.covers, self.hero.as_ref()).clicked()
            {
                self.open_experience(&experience.id);
            }
            let inner = rect.shrink2(egui::vec2(32., 28.));
            let text_width = (inner.width() * 0.55).max(260.);
            // Children of their own: overlays must not move the page's cursor.
            ui.new_child(
                egui::UiBuilder::new()
                    .max_rect(egui::Rect::from_min_size(
                        egui::pos2(inner.left(), inner.bottom() - 150.),
                        egui::vec2(text_width, 150.),
                    ))
                    .layout(egui::Layout::top_down(egui::Align::Min)),
            )
            .scope(|ui| {
                ui.spacing_mut().item_spacing.y = 4.;
                ui.label(
                    RichText::new(&experience.name)
                        .font(shell::display(if width < 700. { 28. } else { 36. }))
                        .color(Color32::WHITE),
                );
                ui.add(
                    egui::Label::new(
                        RichText::new(&experience.description).color(Color32::from_gray(210)),
                    )
                    .truncate(),
                );
                ui.add_space(10.);
                ui.horizontal(|ui| {
                    self.primary_action(ui, &experience, "Play");
                    if ui.add(shell::icon_button(glyph::INFO, "Details")).clicked() {
                        self.open_experience(&experience.id);
                    }
                });
            });
            if featured.len() > 1 {
                // Dots and arrows to step through the featured worlds.
                let corner = egui::pos2(inner.right(), inner.bottom() - 16.);
                ui.new_child(
                    egui::UiBuilder::new()
                        .max_rect(egui::Rect::from_min_max(
                            egui::pos2(corner.x - 220., corner.y - 18.),
                            egui::pos2(corner.x, corner.y + 18.),
                        ))
                        .layout(egui::Layout::right_to_left(egui::Align::Center)),
                )
                .scope(|ui| {
                    ui.spacing_mut().item_spacing.x = 6.;
                    let arrow = |glyph: &'static str| {
                        egui::Button::new(shell::icon(glyph, Color32::WHITE))
                            .fill(Color32::from_black_alpha(120))
                            .corner_radius(16)
                            .min_size(egui::vec2(32., 32.))
                    };
                    if ui.add(arrow(glyph::CARET_RIGHT)).clicked() {
                        self.featured = (index + 1) % featured.len();
                    }
                    if ui.add(arrow(glyph::CARET_LEFT)).clicked() {
                        self.featured = (index + featured.len() - 1) % featured.len();
                    }
                    ui.add_space(6.);
                    for dot in (0..featured.len()).rev() {
                        let (r, _) =
                            ui.allocate_exact_size(egui::vec2(8., 8.), egui::Sense::hover());
                        ui.painter().circle_filled(
                            r.center(),
                            3.5,
                            if dot == index {
                                Color32::WHITE
                            } else {
                                Color32::from_white_alpha(90)
                            },
                        );
                    }
                });
            }
        }

        if let Some(recent) = self.config.last_session.clone() {
            shell::section(ui, "Jump back in");
            egui::Frame::new()
                .fill(SURFACE)
                .corner_radius(10)
                .inner_margin(egui::Margin::symmetric(16, 12))
                .show(ui, |ui| {
                    ui.set_width(ui.available_width().min(520.));
                    ui.horizontal(|ui| {
                        ui.label(
                            RichText::new(glyph::HARD_DRIVES)
                                .font(shell::icon_font(22., false))
                                .color(MUTED),
                        );
                        ui.vertical(|ui| {
                            ui.spacing_mut().item_spacing.y = 0.;
                            ui.label(RichText::new(&recent.name).font(shell::semibold(14.5)));
                            ui.label(
                                RichText::new("Last server you joined")
                                    .size(12.5)
                                    .color(MUTED),
                            );
                        });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui
                                .add_enabled(
                                    self.testbed_ready(),
                                    egui::Button::new(
                                        RichText::new("Reconnect").font(shell::semibold(14.)),
                                    )
                                    .corner_radius(8),
                                )
                                .clicked()
                            {
                                self.join(recent.clone());
                            }
                        });
                    });
                });
        }

        let (worlds, built_in): (Vec<Experience>, Vec<Experience>) = self
            .games()
            .into_iter()
            .partition(|e| matches!(e.kind, Kind::Pack(_)));
        self.shelf(ui, "Worlds on this PC", &worlds, Page::Library, None);
        self.shelf(ui, "Built in", &built_in, Page::Library, None);
        let templates = self.templates();
        if !templates.is_empty() {
            self.shelf(
                ui,
                "Make your own world",
                &templates,
                Page::Create,
                Some("Open Create"),
            );
            return;
        }

        ui.add_space(22.);
        egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(12)
            .inner_margin(egui::Margin::symmetric(22, 18))
            .show(ui, |ui| {
                ui.set_width(ui.available_width());
                ui.horizontal(|ui| {
                    ui.label(
                        RichText::new(glyph::CUBE)
                            .font(shell::icon_font(30., false))
                            .color(TEXT),
                    );
                    ui.add_space(6.);
                    ui.vertical(|ui| {
                        ui.spacing_mut().item_spacing.y = 2.;
                        ui.label(RichText::new("Make your own").font(shell::semibold(17.)));
                        ui.label(
                            RichText::new("Build a world in SARE Studio and play it here.")
                                .color(MUTED),
                        );
                    });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.add(shell::icon_button(glyph::PLUS, "Create")).clicked() {
                            self.page = Page::Create;
                        }
                    });
                });
            });
    }

    pub(super) fn experience_page(&mut self, ui: &mut egui::Ui) {
        let Some(experience) = self.selected.clone().and_then(|id| self.find(&id)) else {
            self.page = Page::Library;
            return;
        };
        if ui
            .add(
                egui::Button::new((
                    shell::icon(glyph::ARROW_LEFT, MUTED),
                    RichText::new("Back").color(MUTED),
                ))
                .frame(false),
            )
            .clicked()
        {
            self.page = if experience.template {
                Page::Create
            } else {
                Page::Home
            };
        }
        ui.add_space(6.);
        let width = ui.available_width();
        let height = (width * 0.34).clamp(200., 340.);
        let (rect, _) = ui.allocate_exact_size(egui::vec2(width, height), egui::Sense::hover());
        shell::cover(ui, rect, &experience, &mut self.covers, self.hero.as_ref());
        ui.add_space(18.);

        let checkpoint = (experience.kind == Kind::SanAndreas)
            .then(|| {
                sa_client::progress::Save::load(&sa_client::config_dir().join("progress.json"))
                    .ok()
                    .flatten()
            })
            .flatten();
        let wide = width >= 760.;
        let side = if wide { 260. } else { width };
        let info = |ui: &mut egui::Ui| {
            ui.label(
                RichText::new(&experience.name)
                    .font(shell::display(32.))
                    .color(TEXT),
            );
            let byline = match experience.kind {
                Kind::SanAndreas => experience.creator.clone(),
                _ => format!("By {}", experience.creator),
            };
            ui.label(RichText::new(byline).color(MUTED));
            ui.add_space(12.);
            ui.label(&experience.description);
            ui.add_space(18.);
            ui.label(
                RichText::new("About")
                    .font(shell::semibold(16.))
                    .color(TEXT),
            );
            ui.add_space(2.);
            let mut rows: Vec<(&str, String)> = vec![(
                "Type",
                match &experience.kind {
                    Kind::SanAndreas => "Needs your own San Andreas installation".into(),
                    Kind::Testbed => "Built in, no game files needed".into(),
                    Kind::Pack(_) => "Standalone world, no game files needed".into(),
                },
            )];
            if let Some(version) = &experience.version {
                rows.push(("Version", version.clone()));
            }
            if let Some(license) = &experience.license {
                rows.push(("Licence", license.clone()));
            }
            if let Some(folder) = experience.pack_folder() {
                rows.push(("Folder", folder.display().to_string()));
            }
            if experience.editable {
                rows.push(("SARE Studio", "Can be edited".into()));
            }
            egui::Grid::new(("about", &experience.id))
                .num_columns(2)
                .spacing(egui::vec2(24., 8.))
                .show(ui, |ui| {
                    for (key, value) in rows {
                        ui.label(RichText::new(key).color(MUTED));
                        ui.label(value);
                        ui.end_row();
                    }
                });
        };
        let actions = |this: &mut Self, ui: &mut egui::Ui| {
            ui.spacing_mut().item_spacing.y = 8.;
            if let (true, Some(folder)) = (experience.template, experience.pack_folder()) {
                if ui
                    .add_enabled(
                        this.testbed_ready(),
                        egui::Button::new((
                            shell::icon(glyph::PLUS, BACKGROUND),
                            RichText::new("Use this template")
                                .font(shell::semibold(15.))
                                .color(BACKGROUND),
                        ))
                        .fill(ACCENT)
                        .corner_radius(8)
                        .min_size(egui::vec2(132., 42.)),
                    )
                    .on_hover_text("Copy it into a new world and open it in SARE Studio")
                    .on_disabled_hover_text("Close the running game first")
                    .clicked()
                {
                    this.create_from(Some(folder.clone()), &experience.name);
                }
                if ui
                    .add_enabled(
                        this.testbed_ready(),
                        shell::icon_button(glyph::PLAY, "Play"),
                    )
                    .clicked()
                {
                    this.play(&experience);
                }
                return;
            }
            let label = if checkpoint.is_some() {
                "Continue"
            } else {
                "Play"
            };
            this.primary_action(ui, &experience, label);
            if let Some(save) = &checkpoint {
                ui.label(
                    RichText::new(format!(
                        "{} · {}",
                        crate::saved_place(save.position),
                        save.car
                    ))
                    .size(12.5)
                    .color(MUTED),
                );
            }
            if let Some(folder) = experience.pack_folder().cloned() {
                if experience.editable
                    && ui
                        .add_enabled(
                            this.testbed_ready(),
                            shell::icon_button(glyph::PENCIL_SIMPLE, "Edit in Studio"),
                        )
                        .clicked()
                {
                    this.edit_world(folder.clone());
                }
                if ui
                    .add(shell::icon_button(glyph::FOLDER_OPEN, "Open folder"))
                    .clicked()
                {
                    crate::open_folder(folder, &mut this.message);
                }
            }
        };
        if wide {
            ui.horizontal_top(|ui| {
                ui.allocate_ui_with_layout(
                    egui::vec2(width - side - 40., 0.),
                    egui::Layout::top_down(egui::Align::Min),
                    |ui| {
                        ui.set_width(width - side - 40.);
                        info(ui)
                    },
                );
                ui.add_space(24.);
                ui.allocate_ui_with_layout(
                    egui::vec2(side, 0.),
                    egui::Layout::top_down_justified(egui::Align::Center),
                    |ui| actions(self, ui),
                );
            });
        } else {
            ui.vertical(|ui| actions(self, ui));
            ui.add_space(12.);
            info(ui);
        }
    }

    pub(super) fn discover(&mut self, ui: &mut egui::Ui) {
        shell::title(ui, "Discover");
        if let Some(picked) = shell::segmented(
            ui,
            &["All", "Worlds", "Built in"],
            Some(self.discover_filter),
        ) {
            self.discover_filter = picked;
        }
        ui.add_space(8.);
        let filter = self.discover_filter;
        if filter != 2 && self.catalog_search.trim().is_empty() {
            self.featured_worlds(ui);
        }
        // Without a search the worlds to get come first; what is already on
        // this PC is in the Library too.
        let searching = !self.catalog_search.trim().is_empty();
        if filter != 2 && !searching {
            self.community_worlds(ui);
        }
        let found: Vec<Experience> = self
            .games()
            .into_iter()
            .filter(|e| e.matches(&self.catalog_search))
            .filter(|e| match filter {
                1 => matches!(e.kind, Kind::Pack(_)),
                2 => !matches!(e.kind, Kind::Pack(_)),
                _ => true,
            })
            .collect();
        if !self.catalog_search.trim().is_empty() {
            ui.horizontal(|ui| {
                ui.label(
                    RichText::new(format!(
                        "{} result{} for \u{201c}{}\u{201d}",
                        found.len(),
                        if found.len() == 1 { "" } else { "s" },
                        self.catalog_search.trim()
                    ))
                    .color(MUTED),
                );
                if ui.small_button("Clear").clicked() {
                    self.catalog_search.clear();
                }
            });
            ui.add_space(8.);
        }
        if found.is_empty() {
            if shell::empty_state(
                ui,
                glyph::MAGNIFYING_GLASS,
                "Nothing found",
                "Try another name or creator.",
                Some("Clear search"),
            ) {
                self.catalog_search.clear();
                self.discover_filter = 0;
            }
        } else {
            if self.catalog_search.trim().is_empty() {
                shell::section(ui, "On this PC");
            }
            self.grid(ui, &found);
        }
        if filter != 2 && searching {
            self.community_worlds(ui);
        }
    }

    /// Discover's top: worlds picked by hand in the community list's
    /// `featured` (docs/sare-client.md). Hidden while searching.
    fn featured_worlds(&mut self, ui: &mut egui::Ui) {
        if !self.world_list_requested {
            self.browse_worlds();
        }
        let shelf: Vec<_> = crate::world_catalog::featured(&self.world_list)
            .into_iter()
            .cloned()
            .collect();
        // Nothing picked yet: no empty shelf at the top of the page.
        if shelf.is_empty() {
            return;
        }
        ui.add_space(8.);
        ui.horizontal(|ui| {
            ui.label(shell::icon(glyph::STAR, ACCENT));
            ui.label(RichText::new("Featured").font(shell::semibold(18.)));
        });
        ui.add_space(6.);
        let content = crate::local_mods::content_root();
        for world in shelf {
            self.world_row(ui, &world, &content);
        }
    }

    /// Discover's second half: worlds from the community catalog.
    fn community_worlds(&mut self, ui: &mut egui::Ui) {
        if !self.world_list_requested {
            self.browse_worlds();
        }
        ui.add_space(22.);
        ui.horizontal(|ui| {
            ui.label(RichText::new("From the community").font(shell::semibold(18.)));
            if self.world_list_worker.is_some() {
                ui.spinner();
            } else if ui.small_button("Refresh").clicked() {
                self.browse_worlds();
            }
        });
        ui.add_space(6.);
        if let Some(message) = self.world_install_message.clone() {
            ui.label(RichText::new(message).color(ACCENT));
            ui.add_space(6.);
        }
        if let Some(error) = &self.world_list_error {
            ui.label(
                RichText::new(format!("The world list could not be loaded: {error}")).color(MUTED),
            );
            return;
        }
        let content = crate::local_mods::content_root();
        let query = self.catalog_search.trim().to_lowercase();
        // Featured worlds are already on the shelf above, unless searching.
        let worlds: Vec<_> = self
            .world_list
            .iter()
            .filter(|w| {
                if query.is_empty() {
                    w.featured.is_none()
                } else {
                    [&w.name, &w.author, &w.description]
                        .iter()
                        .any(|t| t.to_lowercase().contains(&query))
                }
            })
            .cloned()
            .collect();
        if worlds.is_empty() && self.world_list_worker.is_none() {
            if self.world_list.is_empty() {
                if shell::empty_state(
                    ui,
                    glyph::BUILDINGS,
                    "No shared worlds yet",
                    "Build one in SARE Studio and publish it from Workspace › Sharing. It shows up here for everyone.",
                    Some("Create a world"),
                ) {
                    self.page = Page::Create;
                }
                return;
            }
            let text = if query.is_empty() {
                "Every shared world is featured above."
            } else {
                "No shared worlds match this search."
            };
            ui.label(RichText::new(text).size(12.5).color(MUTED));
            return;
        }
        for world in worlds {
            self.world_row(ui, &world, &content);
        }
    }

    /// One catalog world: Play (downloads and installs it first when
    /// needed, with progress), Install only, or Update.
    fn world_row(
        &mut self,
        ui: &mut egui::Ui,
        world: &crate::world_catalog::Entry,
        content: &std::path::Path,
    ) {
        // (this world's progress, whether any install runs)
        let progress = self
            .world_install
            .as_ref()
            .filter(|i| i.id == world.id)
            .map(|i| (i.progress(), i.total, i.play));
        let busy = self.world_install.is_some();
        let state = crate::world_catalog::state(world, content);
        egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(10)
            .inner_margin(14)
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                // Room for the buttons first: a long description must wrap
                // instead of squeezing them.
                let text = (ui.available_width() - 300.).max(200.);
                ui.horizontal(|ui| {
                    ui.vertical(|ui| {
                        ui.set_width(text);
                        ui.label(RichText::new(&world.name).font(shell::semibold(16.)));
                        ui.horizontal(|ui| {
                            ui.spacing_mut().item_spacing.x = 4.;
                            if let Some(creator) = crate::world_catalog::creator(world) {
                                self.creator_link(ui, &creator);
                                ui.label(RichText::new("·").size(12.5).color(MUTED));
                            }
                            let size = if world.bytes > 0 {
                                format!(" · {}", shell::size(world.bytes))
                            } else {
                                String::new()
                            };
                            ui.label(
                                RichText::new(format!(
                                    "version {} · {}{size}",
                                    world.version, world.license,
                                ))
                                .size(12.5)
                                .color(MUTED),
                            );
                        });
                        if let Some(price) = &world.price {
                            ui.label(
                                RichText::new(price.label())
                                    .font(shell::semibold(14.))
                                    .color(ACCENT),
                            );
                        }
                        if !world.description.is_empty() {
                            ui.label(&world.description);
                        }
                        // Only worlds published through the directory can be
                        // reported there; the community list is a pull request.
                        if !world.owner.is_empty() {
                            self.report_row(ui, world);
                        }
                        if let Some((id, message)) = &self.market_message {
                            if id == &world.id && !message.is_empty() {
                                ui.label(RichText::new(message).size(12.5).color(ACCENT));
                            }
                        }
                    });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if let Some((share, total, play)) = progress {
                            ui.add(egui::ProgressBar::new(share).desired_width(180.).text(
                                format!(
                                    "{} / {}",
                                    shell::size((share as f64 * total as f64) as u64),
                                    shell::size(total)
                                ),
                            ));
                            ui.label(if share >= 1.0 {
                                "Installing..."
                            } else if play {
                                "Starts when ready"
                            } else {
                                "Downloading"
                            });
                            ui.ctx()
                                .request_repaint_after(std::time::Duration::from_millis(100));
                            return;
                        }
                        use crate::world_catalog::State;
                        if world.price.is_some() {
                            self.paid_buttons(ui, world, state, content, busy);
                            return;
                        }
                        match state {
                            State::Installed => {
                                if ui
                                    .add_enabled(self.testbed_ready(), shell::play_button("Play"))
                                    .clicked()
                                {
                                    self.start_pack(content.join(&world.id));
                                }
                            }
                            State::NotInstalled | State::Update => {
                                let label = if state == State::Update {
                                    "Update & play"
                                } else {
                                    "Play"
                                };
                                if ui
                                    .add_enabled(!busy, shell::play_button(label))
                                    .on_hover_text(format!(
                                        "Download {}, install and start it",
                                        shell::size(world.bytes)
                                    ))
                                    .clicked()
                                {
                                    self.install_world(world.clone(), true);
                                }
                                let only = if state == State::Update {
                                    "Update only"
                                } else {
                                    "Install only"
                                };
                                if ui.add_enabled(!busy, egui::Button::new(only)).clicked() {
                                    self.install_world(world.clone(), false);
                                }
                            }
                            State::Conflict => {
                                ui.add_enabled(
                                    false,
                                    egui::Button::new("You have a world with this id"),
                                );
                            }
                        }
                    });
                });
            });
        ui.add_space(6.);
    }

    /// Buy, Install bought and Play for a paid world. A bought copy has
    /// no catalog hash, so any installed copy counts as installed; Install
    /// bought fetches the newest version again.
    fn paid_buttons(
        &mut self,
        ui: &mut egui::Ui,
        world: &crate::world_catalog::Entry,
        state: crate::world_catalog::State,
        content: &std::path::Path,
        busy: bool,
    ) {
        use crate::world_catalog::State;
        let Some(price) = crate::world_catalog::for_sale(world) else {
            ui.add_enabled(false, egui::Button::new("Coming soon"))
                .on_disabled_hover_text("Not for sale in Norwegian kroner yet.");
            return;
        };
        let asking = self.market_worker.is_some();
        if asking {
            // Nothing else repaints while the directory (which may need half
            // a minute to wake up) answers.
            ui.spinner();
            ui.ctx()
                .request_repaint_after(std::time::Duration::from_millis(200));
        }
        if matches!(state, State::Installed | State::Update) {
            if ui
                .add_enabled(self.testbed_ready(), shell::play_button("Play"))
                .clicked()
            {
                self.start_pack(content.join(&world.id));
            }
        } else if state == State::Conflict {
            ui.add_enabled(false, egui::Button::new("You have a world with this id"));
            return;
        } else if ui
            .add_enabled(!asking, shell::play_button(&format!("Buy {price}")))
            .on_hover_text("Pay with Stripe in your browser. The world is tied to your SARE ID.")
            .clicked()
        {
            self.market(world.clone(), false);
        }
        let again = if state == State::NotInstalled {
            "Install bought"
        } else {
            "Download again"
        };
        if ui
            .add_enabled(!asking && !busy, egui::Button::new(again))
            .on_hover_text("Download the copy your SARE ID bought")
            .clicked()
        {
            self.market(world.clone(), true);
        }
    }

    /// The Report link under a published world, its form and the answer.
    fn report_row(&mut self, ui: &mut egui::Ui, world: &crate::world_catalog::Entry) {
        use sa_net::worlds::ReportReason;
        let open = self.report_form.as_ref().is_some_and(|f| f.id == world.id);
        if !open {
            if ui
                .add(egui::Button::new(RichText::new("Report").size(12.).color(MUTED)).frame(false))
                .on_hover_text("Tell the SARE maintainers about stolen content, a license breach, a harmful script or a misleading listing")
                .clicked()
            {
                self.report_form = Some(crate::ReportForm {
                    id: world.id.clone(),
                    category: ReportReason::Stolen,
                    text: String::new(),
                });
                self.report_message = None;
            }
        } else {
            let sending = self.report_worker.is_some();
            let mut send = false;
            let mut cancel = false;
            if let Some(form) = &mut self.report_form {
                ui.add_space(4.);
                ui.label(
                    RichText::new(format!("Report {}", world.name)).font(shell::semibold(13.)),
                );
                egui::ComboBox::from_id_salt(("report-reason", &world.id))
                    .selected_text(form.category.label())
                    .show_ui(ui, |ui| {
                        for reason in ReportReason::ALL {
                            ui.selectable_value(&mut form.category, reason, reason.label());
                        }
                    });
                ui.add(
                    egui::TextEdit::multiline(&mut form.text)
                        .hint_text("What is wrong? Links to the original help with stolen content.")
                        .desired_rows(2)
                        .char_limit(500),
                );
                ui.horizontal(|ui| {
                    send = ui
                        .add_enabled(!sending, egui::Button::new("Send report"))
                        .clicked();
                    cancel = ui
                        .add_enabled(!sending, egui::Button::new("Cancel"))
                        .clicked();
                    if sending {
                        ui.spinner();
                    }
                });
            }
            if send {
                self.send_report();
            }
            if cancel {
                self.report_form = None;
            }
        }
        if let Some((id, message)) = &self.report_message {
            if id == &world.id {
                ui.label(RichText::new(message).size(12.5).color(ACCENT));
            }
        }
    }

    /// "by <name>", opening the creator's page; a seal marks a SARE ID.
    fn creator_link(&mut self, ui: &mut egui::Ui, creator: &crate::world_catalog::Creator) {
        ui.label(RichText::new("by").size(12.5).color(MUTED));
        let link = ui.add(
            egui::Label::new(
                RichText::new(&creator.name)
                    .size(12.5)
                    .color(TEXT)
                    .underline(),
            )
            .sense(egui::Sense::click()),
        );
        if creator.verified {
            ui.label(shell::icon(glyph::SEAL_CHECK, ACCENT).size(13.))
                .on_hover_text("Published from SARE Studio with this creator's SARE ID");
        }
        if link
            .on_hover_cursor(egui::CursorIcon::PointingHand)
            .on_hover_text("See every world by this creator")
            .clicked()
        {
            self.creator = Some(creator.clone());
            self.page = Page::Creator;
        }
    }

    /// Every Discover world by one creator, opened from "by ...".
    pub(super) fn creator_page(&mut self, ui: &mut egui::Ui) {
        if !self.world_list_requested {
            self.browse_worlds();
        }
        if ui
            .add(
                egui::Button::new((
                    shell::icon(glyph::ARROW_LEFT, MUTED),
                    RichText::new("Discover").color(MUTED),
                ))
                .frame(false),
            )
            .clicked()
        {
            self.page = Page::Discover;
        }
        let Some(key) = self.creator.as_ref().map(|c| c.key.clone()) else {
            self.page = Page::Discover;
            return;
        };
        let worlds: Vec<_> = crate::world_catalog::by_creator(&self.world_list, &key)
            .into_iter()
            .cloned()
            .collect();
        // The newest name the creator uses, as long as the list has one.
        if let Some(found) = worlds.last().and_then(crate::world_catalog::creator) {
            self.creator = Some(found);
        }
        let Some(creator) = self.creator.clone() else {
            return;
        };
        ui.add_space(8.);
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(egui::vec2(72., 72.), egui::Sense::hover());
            shell::avatar(ui.painter(), rect.center(), 36., &creator.name);
            ui.add_space(10.);
            ui.vertical(|ui| {
                ui.add_space(10.);
                ui.label(
                    RichText::new(&creator.name)
                        .font(shell::display(28.))
                        .color(TEXT),
                );
                let count = match worlds.len() {
                    1 => "1 world in Discover".to_string(),
                    n => format!("{n} worlds in Discover"),
                };
                ui.horizontal(|ui| {
                    ui.label(RichText::new(count).color(MUTED));
                    ui.label(RichText::new("·").color(MUTED));
                    if creator.verified {
                        ui.label(shell::icon(glyph::SEAL_CHECK, ACCENT));
                        ui.label(
                            RichText::new("Published with a SARE ID: every world here is theirs")
                                .color(MUTED),
                        );
                    } else {
                        ui.label(
                            RichText::new(
                                "Shared by name in the community list, not tied to a SARE ID",
                            )
                            .color(MUTED),
                        );
                    }
                });
            });
        });
        ui.add_space(14.);
        if worlds.is_empty() {
            if self.world_list_worker.is_some() {
                ui.spinner();
            } else {
                ui.label(
                    RichText::new("This creator has no worlds in Discover right now.").color(MUTED),
                );
            }
            return;
        }
        let content = crate::local_mods::content_root();
        for world in worlds {
            self.world_row(ui, &world, &content);
        }
    }

    pub(super) fn library(&mut self, ui: &mut egui::Ui) {
        let (mut open, mut refresh) = (false, false);
        shell::page_header(ui, "Library", "", |ui| {
            open = ui
                .add(shell::icon_button(glyph::FOLDER_OPEN, "Content folder"))
                .on_hover_text("Add or remove worlds by adding or deleting their folders here")
                .clicked();
            refresh = ui
                .add(shell::icon_button(glyph::ARROWS_CLOCKWISE, "Refresh"))
                .on_hover_text("Look for new folders in content/")
                .clicked();
        });
        if open {
            crate::open_folder(local_mods::content_root(), &mut self.message);
        }
        if refresh {
            self.scan_packs();
        }
        let (worlds, built_in): (Vec<Experience>, Vec<Experience>) = self
            .games()
            .into_iter()
            .partition(|e| matches!(e.kind, Kind::Pack(_)));
        shell::section(ui, "Worlds");
        if worlds.is_empty() {
            if shell::empty_state(
                ui,
                glyph::BUILDINGS,
                "No worlds yet",
                "Copy a content pack into the content folder, or make one in Create.",
                Some("Create a world"),
            ) {
                self.page = Page::Create;
            }
        } else {
            self.grid(ui, &worlds);
        }
        shell::section(ui, "Built in");
        self.grid(ui, &built_in);
    }

    pub(super) fn create(&mut self, ui: &mut egui::Ui) {
        shell::title(ui, "Create");
        ui.horizontal(|ui| {
            ui.label(RichText::new("World name").color(MUTED));
            ui.add_space(4.);
            ui.add(
                egui::TextEdit::singleline(&mut self.new_world_name)
                    .hint_text("My World")
                    .desired_width(280.)
                    .margin(egui::vec2(12., 9.))
                    .char_limit(64),
            )
            .on_hover_text("Name for the next world you start");
        });
        shell::section(ui, "Start a new world");
        let templates = self.templates();
        let refs: Vec<&Experience> = templates.iter().collect();
        match shell::template_grid(ui, &refs, &mut self.covers) {
            Some(shell::TemplatePick::Blank) if self.testbed_ready() => {
                self.create_from(None, "My World")
            }
            Some(shell::TemplatePick::Blank) => {
                self.message = "Close the running game first.".into()
            }
            Some(shell::TemplatePick::Open(index)) => {
                let id = templates[index].id.clone();
                self.open_experience(&id);
            }
            None => {}
        }
        let projects: Vec<Experience> = self
            .experiences
            .iter()
            .filter(|e| e.editable && !e.template)
            .cloned()
            .collect();
        shell::section(ui, "Your worlds");
        if projects.is_empty() {
            ui.label(RichText::new("Worlds you make show up here.").color(MUTED));
        } else {
            self.grid(ui, &projects);
        }
    }

    /// Make a new world, blank or copied from a template folder, and open
    /// it in Build Mode. `fallback` names it when the name field is empty.
    pub(super) fn create_from(&mut self, template: Option<std::path::PathBuf>, fallback: &str) {
        let name = match self.new_world_name.trim() {
            "" => fallback.to_owned(),
            name => name.to_owned(),
        };
        let root = local_mods::content_root();
        let id = sa_editor::project::new_id(&name, &root);
        let folder = root.join(&id);
        let made = match &template {
            None => sa_editor::project::Project::create(&folder, &id, &name).map(|_| ()),
            Some(source) => copy_template(source, &folder, &id, &name),
        };
        match made {
            Ok(()) => {
                self.new_world_name.clear();
                self.scan_packs();
                self.edit_world(folder);
            }
            Err(error) => self.message = format!("Could not create the world: {error:#}"),
        }
    }

    pub(super) fn profile(&mut self, ui: &mut egui::Ui) {
        let name = self.player_name().to_owned();
        ui.add_space(8.);
        ui.horizontal(|ui| {
            let (rect, _) = ui.allocate_exact_size(egui::vec2(88., 88.), egui::Sense::hover());
            shell::avatar(ui.painter(), rect.center(), 44., &name);
            ui.add_space(10.);
            ui.vertical(|ui| {
                ui.add_space(16.);
                ui.label(RichText::new(&name).font(shell::display(30.)).color(TEXT));
                if let Ok(code) = &self.friends.code {
                    ui.label(RichText::new(format!("Friend code {code}")).color(MUTED));
                }
                ui.horizontal(|ui| {
                    ui.label(RichText::new("Local player").color(MUTED));
                    ui.label(RichText::new("·").color(MUTED));
                    if ui.link("Change name").clicked() {
                        self.page = Page::Settings;
                    }
                });
            });
        });
        let creations: Vec<Experience> = self
            .experiences
            .iter()
            .filter(|e| e.editable && e.creator == experience::LOCAL_CREATOR)
            .cloned()
            .collect();
        self.published_worlds(ui);
        shell::section(ui, "Creations");
        if creations.is_empty() {
            if shell::empty_state(
                ui,
                glyph::CUBE,
                "No creations yet",
                "Worlds you build in Create show up here.",
                Some("Go to Create"),
            ) {
                self.page = Page::Create;
            }
        } else {
            self.grid(ui, &creations);
        }
    }

    /// Profile: the worlds this SARE ID published to Discover, so
    /// creators see what players see under their name.
    fn published_worlds(&mut self, ui: &mut egui::Ui) {
        let Some(owner) = self.friends.owner.clone() else {
            return;
        };
        if !self.world_list_requested {
            self.browse_worlds();
        }
        let worlds: Vec<_> = crate::world_catalog::by_owner(&self.world_list, &owner)
            .into_iter()
            .cloned()
            .collect();
        shell::section(ui, "Published to Discover");
        if worlds.is_empty() {
            ui.label(
                RichText::new(if self.world_list_worker.is_some() {
                    "Looking in Discover..."
                } else {
                    "Nothing yet. Publish a world from SARE Studio (Publish to Discover in Workspace › Sharing) and it shows up here, with your name on it in Discover."
                })
                .size(12.5)
                .color(MUTED),
            );
            return;
        }
        if let Some(creator) = worlds.first().and_then(crate::world_catalog::creator) {
            if ui.link("See your creator page as players do").clicked() {
                self.creator = Some(creator);
                self.page = Page::Creator;
            }
            ui.add_space(4.);
        }
        let content = crate::local_mods::content_root();
        for world in worlds {
            self.world_row(ui, &world, &content);
        }
    }

    pub(super) fn friends(&mut self, ui: &mut egui::Ui) {
        shell::title(ui, "Friends");
        let url = crate::friends::directory_url(&self.config.directory);
        // Your code.
        egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(10)
            .inner_margin(16)
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.label(RichText::new("Your friend code").color(MUTED).size(12.5));
                match self.friends.code.clone() {
                    Ok(code) => {
                        ui.horizontal(|ui| {
                            ui.label(RichText::new(&code).font(shell::display(26.)).color(TEXT));
                            if ui.button("Copy").clicked() {
                                ui.ctx().copy_text(code.clone());
                                self.friends_message = Some("Friend code copied.".into());
                            }
                        });
                        ui.label(
                            RichText::new("Give it to friends and add theirs. You see each other once you have both added the other. Servers never see this code.")
                                .size(12.5)
                                .color(MUTED),
                        );
                    }
                    Err(error) => {
                        ui.label(format!("No SARE ID: {error}"));
                    }
                }
            });
        ui.add_space(10.);
        // Add a friend.
        ui.horizontal_wrapped(|ui| {
            ui.add(
                egui::TextEdit::singleline(&mut self.friend_code_input)
                    .hint_text("Friend code (XXXX-XXXX-XXXX)")
                    .margin(egui::vec2(10., 8.))
                    .desired_width(220.),
            );
            ui.add(
                egui::TextEdit::singleline(&mut self.friend_name_input)
                    .hint_text("Name (optional)")
                    .margin(egui::vec2(10., 8.))
                    .desired_width(180.),
            );
            if ui.button("Add friend").clicked() {
                self.add_friend();
            }
        });
        if let Some(message) = &self.friends_message {
            ui.label(RichText::new(message).color(ACCENT));
        }
        ui.add_space(6.);
        if url.is_empty() {
            ui.label(
                RichText::new("Online status needs a SARE directory, and none is set up yet. You can already swap codes; set a directory under Settings when one runs.")
                    .size(12.5)
                    .color(MUTED),
            );
        } else if let Some(error) = &self.friends.error {
            ui.label(
                RichText::new("Online status is not available right now. SARE keeps trying.")
                    .size(12.5)
                    .color(MUTED),
            )
            .on_hover_text(error);
        }
        let requests = self.friends.requests(&self.config);
        if !requests.is_empty() {
            shell::section(ui, "Added you");
            for request in &requests {
                self.friend_request(ui, request);
            }
        }
        if self.config.friends.is_empty() {
            if !requests.is_empty() {
                return;
            }
            if shell::empty_state(
                ui,
                glyph::USERS,
                "No friends added yet",
                "Add a friend's code above. Until then you can still play together: host a server or share a join code.",
                Some("Open Servers"),
            ) {
                self.page = Page::Multiplayer;
            }
            return;
        }
        shell::section(ui, "Your friends");
        let mut remove = None;
        let mut join = None;
        for (index, friend) in self.config.friends.clone().iter().enumerate() {
            let online = self
                .friends
                .online
                .iter()
                .find(|f| f.code == friend.code)
                .cloned();
            egui::Frame::new()
                .fill(SURFACE)
                .corner_radius(10)
                .inner_margin(12)
                .show(ui, |ui| {
                    ui.set_min_width(ui.available_width());
                    ui.horizontal(|ui| {
                        let shown = if friend.name.is_empty() {
                            online
                                .as_ref()
                                .map(|o| o.name.clone())
                                .unwrap_or_else(|| friend.code.clone())
                        } else {
                            friend.name.clone()
                        };
                        let (rect, _) =
                            ui.allocate_exact_size(egui::vec2(36., 36.), egui::Sense::hover());
                        shell::avatar(ui.painter(), rect.center(), 18., &shown);
                        ui.vertical(|ui| {
                            ui.label(RichText::new(&shown).font(shell::semibold(15.)));
                            let status = match &online {
                                Some(o) => match &o.playing {
                                    Some(p) => format!("Online · playing {}", p.world),
                                    None => "Online".into(),
                                },
                                None if url.is_empty() => friend.code.clone(),
                                None if self.friends.has_added_me(&friend.code) => {
                                    format!("Offline · {}", friend.code)
                                }
                                None => {
                                    format!("Offline, or has not added you yet · {}", friend.code)
                                }
                            };
                            let color = if online.is_some() {
                                Color32::from_rgb(120, 205, 130)
                            } else {
                                MUTED
                            };
                            ui.label(RichText::new(status).size(12.5).color(color));
                        });
                        ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                            if ui.small_button("Remove").clicked() {
                                remove = Some(index);
                            }
                            if let Some(server) = online
                                .as_ref()
                                .and_then(|o| o.playing.as_ref()?.server.clone())
                            {
                                if ui
                                    .add_enabled(self.testbed_ready(), egui::Button::new("Join"))
                                    .clicked()
                                {
                                    join = Some(server);
                                }
                            }
                        });
                    });
                });
            ui.add_space(4.);
        }
        if let Some(index) = remove {
            let removed = self.config.friends.remove(index);
            // They still have this player: do not turn them into a request.
            if self.friends.has_added_me(&removed.code) {
                self.friends.ignore(&removed.code, &mut self.config);
            }
            self.save_friends();
        }
        if let Some(address) = join {
            self.join(sa_client::Favorite {
                name: address.clone(),
                address,
                relay: false,
                code: String::new(),
            });
        }
    }

    fn add_friend(&mut self) {
        let Some(code) = sa_net::directory::normalize_code(&self.friend_code_input) else {
            self.friends_message =
                Some("That is not a friend code. It looks like XXXX-XXXX-XXXX.".into());
            return;
        };
        if self.friends.code.as_deref() == Ok(code.as_str()) {
            self.friends_message = Some("That is your own code.".into());
            return;
        }
        let name = self.friend_name_input.clone();
        if self.save_friend(code, &name) {
            self.friend_code_input.clear();
            self.friend_name_input.clear();
        }
    }

    /// Put a friend on the list. False, with a message, when that fails.
    fn save_friend(&mut self, code: String, name: &str) -> bool {
        self.friends.notices.retain(|n| n.code != code);
        if self.config.friends.iter().any(|f| f.code == code) {
            self.friends_message = Some("You already added this friend.".into());
            return false;
        }
        if self.config.friends.len() >= sa_net::directory::MAX_FRIENDS {
            self.friends_message = Some("Your friends list is full.".into());
            return false;
        }
        let name: String = name
            .trim()
            .chars()
            .filter(|c| !c.is_control())
            .take(24)
            .collect();
        self.config.ignored_adders.retain(|c| *c != code);
        self.config
            .friends
            .push(sa_client::FriendEntry { code, name });
        self.friends_message = Some("Friend added.".into());
        self.save_friends();
        self.heartbeat(true);
        true
    }

    fn ignore_adder(&mut self, code: &str) {
        self.friends.ignore(code, &mut self.config);
        self.save_friends();
    }

    /// A player who added this one, with Add back and Ignore.
    fn friend_request(&mut self, ui: &mut egui::Ui, request: &sa_net::directory::AddedBy) {
        egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(10)
            .inner_margin(12)
            .show(ui, |ui| {
                ui.set_min_width(ui.available_width());
                ui.horizontal(|ui| {
                    let (rect, _) =
                        ui.allocate_exact_size(egui::vec2(36., 36.), egui::Sense::hover());
                    shell::avatar(ui.painter(), rect.center(), 18., &request.name);
                    ui.vertical(|ui| {
                        ui.label(RichText::new(&request.name).font(shell::semibold(15.)));
                        ui.label(
                            RichText::new(format!("Added you as a friend · {}", request.code))
                                .size(12.5)
                                .color(MUTED),
                        );
                    });
                    ui.with_layout(egui::Layout::right_to_left(egui::Align::Center), |ui| {
                        if ui.button("Ignore").clicked() {
                            self.ignore_adder(&request.code);
                        }
                        if ui.button("Add back").clicked() {
                            self.save_friend(request.code.clone(), &request.name);
                        }
                    });
                });
            });
        ui.add_space(4.);
    }

    /// The notice on every page when someone has just added the player.
    pub(super) fn friend_bar(&mut self, ui: &mut egui::Ui) {
        let Some(first) = self.friends.notices.first().cloned() else {
            return;
        };
        let count = self.friends.notices.len();
        let mutual = self.config.friends.iter().any(|f| f.code == first.code);
        egui::Panel::top("friend-bar")
            .frame(
                egui::Frame::new()
                    .fill(shell::palette::SURFACE_HIGH)
                    .inner_margin(egui::Margin::symmetric(28, 8)),
            )
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(shell::icon(glyph::USERS, ACCENT));
                    if count > 1 {
                        ui.label(format!("{count} players added you as a friend."));
                    } else {
                        ui.label(if mutual {
                            format!("{} added you back.", first.name)
                        } else {
                            format!("{} added you as a friend.", first.name)
                        })
                        .on_hover_text(format!("Friend code {}", first.code));
                    }
                    if count == 1 && !mutual {
                        if ui.button("Add back").clicked() {
                            self.save_friend(first.code.clone(), &first.name);
                        }
                        if ui.button("Ignore").clicked() {
                            self.ignore_adder(&first.code);
                        }
                    } else if ui.button("Open Friends").clicked() {
                        self.page = Page::Friends;
                        self.friends.notices.clear();
                    }
                    if ui.button("Close").clicked() {
                        self.friends.notices.clear();
                    }
                });
            });
    }

    pub(super) fn save_friends(&mut self) {
        if let Err(error) = self.config.save() {
            let error = format!("Could not save friends: {error}");
            crate::log_error(&error);
            self.friends_message = Some(error);
        }
    }

    pub(super) fn messages(&mut self, ui: &mut egui::Ui) {
        shell::title(ui, "Messages");
        if shell::empty_state(
            ui,
            glyph::CHAT_CIRCLE,
            "No messages",
            "Private messages are not built yet. Chat works inside servers, and Friends shows who is online.",
            Some("Open Servers"),
        ) {
            self.page = Page::Multiplayer;
        }
    }

    pub(super) fn player_name(&self) -> &str {
        match self.config.player.trim() {
            "" => "Player",
            _ => self.config.player.as_str(),
        }
    }
}

/// Copy a template pack into `folder` as a new world of the player's own:
/// new id and name, no author (so it counts as made on this PC).
fn copy_template(
    source: &std::path::Path,
    folder: &std::path::Path,
    id: &str,
    name: &str,
) -> anyhow::Result<()> {
    let (project, mut document) = sa_editor::project::Project::open(source)?;
    document.info.name = name.to_owned();
    project.save_as(&document, folder, id)?;
    let manifest_path = folder.join(sa_scene::content_pack::MANIFEST);
    let mut manifest: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(&manifest_path)?)?;
    if let Some(fields) = manifest.as_object_mut() {
        fields.remove("author");
        fields.insert("version".into(), "0.1.0".into());
    }
    std::fs::write(
        &manifest_path,
        serde_json::to_string_pretty(&manifest)? + "\n",
    )?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::copy_template;
    use std::path::Path;

    #[test]
    fn a_template_becomes_a_new_world_and_the_template_is_untouched() {
        let source = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../content/example-town");
        let before = std::fs::read(source.join("content.json")).unwrap();
        let root = std::env::temp_dir().join(format!("sare-template-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let folder = root.join("my-town");
        copy_template(&source, &folder, "my-town", "My Town").unwrap();
        let manifest = sa_scene::content_pack::Manifest::read(&folder).unwrap();
        assert_eq!(manifest.id, "my-town");
        assert_eq!(manifest.name, "My Town");
        assert!(manifest.author.is_none());
        assert!(
            manifest.world.layout.is_some(),
            "the copy opens in SARE Studio"
        );
        assert!(folder.join("world.glb").is_file());
        assert_eq!(std::fs::read(source.join("content.json")).unwrap(), before);
        assert!(!source.join("layout.json").exists());
        std::fs::remove_dir_all(&root).unwrap();
    }
}
