//! Workspace › Sharing › Publish to Discover: save, export and send the
//! world to the SARE directory in the background, so every SARE Client lists
//! it under Discover. Signed with the player's SARE ID (the Friends key);
//! the ID that publishes a world first is the only one that can update or
//! unpublish it. See `sa_editor::discover` and docs/sare-directory.md.
use super::panels::{section, ERROR, WARNING};
use super::BuildMode;
use crate::ui_theme::{MUTED, SUCCESS};
use egui::RichText;
use sa_editor::discover::{self, Settings};
use std::sync::mpsc::{channel, Receiver};

/// What a background publish or unpublish ends with.
enum Done {
    Published(Box<sa_net::worlds::Entry>),
    Unpublished(String),
}

/// The Publish to Discover window, while it is open.
pub struct DiscoverDialog {
    /// Tags as typed, separated by commas.
    tags: String,
    warnings: Vec<String>,
    job: Option<Receiver<Result<Done, String>>>,
    /// The last result, shown in the window.
    result: Option<Result<String, String>>,
    /// The world is in Discover (published from this PC).
    published: Option<String>,
}

impl BuildMode {
    pub fn open_discover(&mut self) {
        let settings = Settings::load(&self.project.folder);
        self.discover = Some(DiscoverDialog {
            tags: settings.tags.join(", "),
            warnings: self.world_warnings(),
            job: None,
            result: None,
            published: settings.published_version,
        });
    }

    fn discover_busy(&self) -> bool {
        self.discover.as_ref().is_some_and(|d| d.job.is_some())
    }

    /// Save, then export and publish the world in the background.
    fn publish_to_discover(&mut self) {
        if self.discover_busy() {
            return;
        }
        let tags = self
            .discover
            .as_ref()
            .map(|d| discover::parse_tags(&d.tags))
            .unwrap_or_default();
        let folder = self.project.folder.clone();
        let mut settings = Settings::load(&folder);
        settings.tags = tags.clone();
        if let Err(error) = settings.save(&folder) {
            self.warn(format!("Could not keep the Discover tags: {error}"));
        }
        self.save();
        if self.history.dirty() {
            self.set_discover_result(Err(
                "The world could not be saved, so nothing was published".into(),
            ));
            return;
        }
        let secret = match sa_client::identity_secret() {
            Ok(secret) => secret,
            Err(error) => {
                self.set_discover_result(Err(format!("Your SARE ID is not readable: {error:#}")));
                return;
            }
        };
        let content = folder.parent().map(|p| p.to_path_buf()).unwrap_or_default();
        let url = discover::directory_url();
        let (tx, rx) = channel();
        std::thread::spawn(move || {
            let result =
                sa_editor::share::export(&folder, &sa_editor::share::exports_dir(&content))
                    .map_err(|e| format!("Export failed: {e:#}"))
                    .and_then(|exported| {
                        discover::publish(&exported, &folder, &tags, &secret, &url)
                    })
                    .map(|entry| Done::Published(Box::new(entry)));
            let _ = tx.send(result);
        });
        self.info("Publishing to Discover…");
        if let Some(dialog) = &mut self.discover {
            dialog.job = Some(rx);
            dialog.result = None;
        }
    }

    fn unpublish_from_discover(&mut self) {
        if self.discover_busy() {
            return;
        }
        let secret = match sa_client::identity_secret() {
            Ok(secret) => secret,
            Err(error) => {
                self.set_discover_result(Err(format!("Your SARE ID is not readable: {error:#}")));
                return;
            }
        };
        let (id, url) = (self.project.id.clone(), discover::directory_url());
        let (tx, rx) = channel();
        std::thread::spawn(move || {
            let _ = tx.send(discover::unpublish(&id, &secret, &url).map(Done::Unpublished));
        });
        if let Some(dialog) = &mut self.discover {
            dialog.job = Some(rx);
            dialog.result = None;
        }
    }

    fn set_discover_result(&mut self, result: Result<String, String>) {
        match &result {
            Ok(text) => self.info(text.clone()),
            Err(error) => self.error(format!("Discover: {error}")),
        }
        if let Some(dialog) = &mut self.discover {
            dialog.result = Some(result);
        }
    }

    /// Pick up a finished publish or unpublish.
    fn poll_discover(&mut self) {
        let Some(dialog) = &mut self.discover else {
            return;
        };
        let Some(job) = &dialog.job else { return };
        let result = match job.try_recv() {
            Ok(result) => result,
            Err(std::sync::mpsc::TryRecvError::Empty) => return,
            Err(std::sync::mpsc::TryRecvError::Disconnected) => {
                Err("Publishing stopped unexpectedly".into())
            }
        };
        dialog.job = None;
        let folder = self.project.folder.clone();
        let mut settings = Settings::load(&folder);
        let message = match result {
            Ok(Done::Published(entry)) => {
                settings.published_version = Some(entry.version.clone());
                dialog.published = Some(entry.version.clone());
                Ok(format!(
                    "{} {} is in Discover. Players see it within a few minutes.",
                    entry.name, entry.version
                ))
            }
            Ok(Done::Unpublished(text)) => {
                settings.published_version = None;
                dialog.published = None;
                Ok(text)
            }
            Err(error) => Err(error),
        };
        if message.is_ok() {
            let _ = settings.save(&folder);
        }
        self.set_discover_result(message);
    }
}

/// The Publish to Discover window.
pub(super) fn dialog(build: &mut BuildMode, ctx: &egui::Context) {
    build.poll_discover();
    let Some(dialog) = &mut build.discover else {
        return;
    };
    let busy = dialog.job.is_some();
    if busy {
        ctx.request_repaint_after(std::time::Duration::from_millis(200));
    }
    let info = build.doc.info.clone();
    let mut action = None;
    egui::Window::new("Publish to Discover")
        .collapsible(false)
        .resizable(false)
        .default_width(460.0)
        .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
        .show(ctx, |ui| {
            ui.label(
                RichText::new(
                    "Everyone with SARE Client can find and play your world under Discover. Your SARE ID (the same as for Friends) owns it: only this PC can update or unpublish it.",
                )
                .small()
                .color(MUTED),
            );
            ui.add_space(4.0);
            egui::Grid::new("discover-info").num_columns(2).show(ui, |ui| {
                ui.label("Name");
                ui.label(RichText::new(&info.name).strong());
                ui.end_row();
                ui.label("Version");
                ui.label(&info.version);
                ui.end_row();
                ui.label("Author");
                ui.label(if info.author.is_empty() { "(not set)" } else { &info.author });
                ui.end_row();
                ui.label("Licence");
                ui.label(&info.license);
                ui.end_row();
            });
            ui.label("Tags");
            ui.add_enabled(
                !busy,
                egui::TextEdit::singleline(&mut dialog.tags)
                    .hint_text("racing, roleplay, parkour")
                    .char_limit(120),
            )
            .on_hover_text("Up to five words players can search for, separated by commas");
            ui.label(
                RichText::new(
                    "Name, description, author, version and licence come from World settings and Workspace › Sharing. The cover comes from 📷 Use this view as cover.",
                )
                .small()
                .color(MUTED),
            );
            if let Some(version) = &dialog.published {
                let text = if *version == info.version {
                    format!("Version {version} is in Discover. Raise the version in Sharing to publish an update.")
                } else {
                    format!("Version {version} is in Discover; publishing sends {} as an update.", info.version)
                };
                ui.label(RichText::new(text).color(SUCCESS));
            }
            if !dialog.warnings.is_empty() {
                section(ui, "Before you publish");
                for warning in &dialog.warnings {
                    ui.label(RichText::new(format!("• {warning}")).color(WARNING));
                }
            }
            match &dialog.result {
                Some(Ok(text)) => {
                    ui.label(RichText::new(text).color(SUCCESS));
                }
                Some(Err(error)) => {
                    ui.label(RichText::new(error).color(ERROR));
                }
                None => {}
            }
            if busy {
                ui.horizontal(|ui| {
                    ui.spinner();
                    ui.label("Working… The directory can take half a minute to wake up.");
                });
            }
            ui.add_space(4.0);
            ui.horizontal(|ui| {
                if ui
                    .add_enabled(!busy, egui::Button::new("🌍 Publish"))
                    .on_hover_text("Save, pack and send the world to Discover")
                    .clicked()
                {
                    action = Some(Action::Publish);
                }
                if dialog.published.is_some()
                    && ui
                        .add_enabled(!busy, egui::Button::new("Unpublish"))
                        .on_hover_text("Take the world out of Discover; players who installed it keep their copy")
                        .clicked()
                {
                    action = Some(Action::Unpublish);
                }
                if ui.add_enabled(!busy, egui::Button::new("Close")).clicked() {
                    action = Some(Action::Close);
                }
            });
        });
    match action {
        Some(Action::Publish) => build.publish_to_discover(),
        Some(Action::Unpublish) => build.unpublish_from_discover(),
        Some(Action::Close) => build.discover = None,
        None => {}
    }
}

enum Action {
    Publish,
    Unpublish,
    Close,
}
