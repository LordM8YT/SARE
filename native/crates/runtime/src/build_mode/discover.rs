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
    /// Stripe's onboarding page for Get paid.
    Paid(sa_net::market::OnboardLink),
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
    /// Get paid: where Stripe reaches the creator, and their country.
    email: String,
    country: String,
    /// The creator's Stripe account can receive payouts.
    paid_ready: Option<bool>,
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
            email: String::new(),
            country: "NO".into(),
            paid_ready: None,
        });
    }

    /// `--smoke-build`: close the window again.
    pub fn close_discover(&mut self) {
        self.discover = None;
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

    /// Get paid: connect this SARE ID to a Stripe account in the browser.
    fn connect_stripe(&mut self) {
        if self.discover_busy() {
            return;
        }
        let Some((email, country)) = self
            .discover
            .as_ref()
            .map(|d| (d.email.trim().to_string(), d.country.trim().to_string()))
        else {
            return;
        };
        if !sa_net::market::valid_email(&email) {
            self.set_discover_result(Err("Enter the e-mail address Stripe should use".into()));
            return;
        }
        let secret = match sa_client::identity_secret() {
            Ok(secret) => secret,
            Err(error) => {
                self.set_discover_result(Err(format!("Your SARE ID is not readable: {error:#}")));
                return;
            }
        };
        let url = discover::directory_url();
        let (tx, rx) = channel();
        std::thread::spawn(move || {
            let _ = tx.send(discover::get_paid(&email, &country, &secret, &url).map(Done::Paid));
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
            Ok(Done::Paid(link)) => {
                dialog.paid_ready = Some(link.ready);
                let opened = discover::open_in_browser(&link.url);
                self.set_discover_result(match opened {
                    Err(error) => Err(error),
                    Ok(()) if link.ready => Ok(
                        "Your Stripe account can receive payouts. Stripe opened in your browser if you want to change your details.".into(),
                    ),
                    Ok(()) => Ok(
                        "Finish the Stripe form in your browser. Payouts start once Stripe has checked your details.".into(),
                    ),
                });
                return;
            }
            Err(error) => Err(error),
        };
        if message.is_ok() {
            let _ = settings.save(&folder);
        }
        self.set_discover_result(message);
    }
}

/// Width of the label column: egui breaks longer labels in the middle.
const LABELS: f32 = 64.0;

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
    let dismissed = super::panels::dialog(ctx, "Publish to Discover", 460.0, |ui| {
        ui.label(
                RichText::new(
                    "Everyone with SARE Client can find and play your world under Discover. Your SARE ID (the same as for Friends) owns it: only this PC can update or unpublish it.",
                )
                .small()
                .color(MUTED),
            );
        ui.add_space(4.0);
        egui::Grid::new("discover-info")
            .num_columns(2)
            .min_col_width(LABELS)
            .show(ui, |ui| {
                ui.label("Name");
                ui.label(RichText::new(&info.name).strong());
                ui.end_row();
                ui.label("Version");
                ui.label(&info.version);
                ui.end_row();
                ui.label("Author");
                ui.label(if info.author.is_empty() {
                    "(not set)"
                } else {
                    &info.author
                });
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
                    "Name, description, author, version and licence come from World settings and Workspace › Sharing. The cover comes from Use this view as cover.",
                )
                .small()
                .color(MUTED),
            );
        if let Some(version) = &dialog.published {
            let text = if *version == info.version {
                format!("Version {version} is in Discover. Raise the version in Sharing to publish an update.")
            } else {
                format!(
                    "Version {version} is in Discover; publishing sends {} as an update.",
                    info.version
                )
            };
            ui.label(RichText::new(text).color(SUCCESS));
        }
        egui::CollapsingHeader::new("Get paid")
                .default_open(false)
                .show(ui, |ui| {
                    ui.label(
                        RichText::new(
                            "Sell worlds, assets and scripts in Discover: buyers pay SARE through Stripe, and Stripe pays your share to your bank 48 hours after each sale (SARE keeps 5%). Connect a Stripe account once for this SARE ID.",
                        )
                        .small()
                        .color(MUTED),
                    );
                    egui::Grid::new("discover-paid").num_columns(2).min_col_width(LABELS).show(ui, |ui| {
                        ui.label("E-mail");
                        ui.add_enabled(
                            !busy,
                            egui::TextEdit::singleline(&mut dialog.email)
                                .hint_text("you@example.com")
                                .char_limit(200),
                        );
                        ui.end_row();
                        ui.label("Country");
                        ui.add_enabled(
                            !busy,
                            egui::TextEdit::singleline(&mut dialog.country)
                                .desired_width(40.0)
                                .char_limit(2),
                        )
                        .on_hover_text("Two letters, for example NO for Norway");
                        ui.end_row();
                    });
                    match dialog.paid_ready {
                        Some(true) => {
                            ui.label(RichText::new("Ready for payouts").color(SUCCESS));
                        }
                        Some(false) => {
                            ui.label(
                                RichText::new("Stripe still needs your details before it can pay you.")
                                    .color(WARNING),
                            );
                        }
                        None => {}
                    }
                    if ui
                        .add_enabled(!busy, egui::Button::new("Connect Stripe"))
                        .on_hover_text("Opens Stripe in your browser to add your bank account and ID")
                        .clicked()
                    {
                        action = Some(Action::GetPaid);
                    }
                });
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
                .add_enabled(!busy, egui::Button::new("Publish"))
                .on_hover_text("Save, pack and send the world to Discover")
                .clicked()
            {
                action = Some(Action::Publish);
            }
            if dialog.published.is_some()
                && ui
                    .add_enabled(!busy, egui::Button::new("Unpublish"))
                    .on_hover_text(
                        "Take the world out of Discover; players who installed it keep their copy",
                    )
                    .clicked()
            {
                action = Some(Action::Unpublish);
            }
            if ui.add_enabled(!busy, egui::Button::new("Close")).clicked() {
                action = Some(Action::Close);
            }
        });
    });
    if dismissed && !busy {
        action = action.or(Some(Action::Close));
    }
    match action {
        Some(Action::Publish) => build.publish_to_discover(),
        Some(Action::Unpublish) => build.unpublish_from_discover(),
        Some(Action::GetPaid) => build.connect_stripe(),
        Some(Action::Close) => build.discover = None,
        None => {}
    }
}

enum Action {
    Publish,
    Unpublish,
    GetPaid,
    Close,
}
