#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
use eframe::egui::{self, RichText};
use sa_client::{
    launch::{Launch, Session},
    settings::{Renderer, Settings},
    Favorite, LauncherConfig,
};
use std::{
    path::PathBuf,
    process::{Child, Stdio},
    sync::mpsc,
    time::{Duration, Instant},
};
mod artwork;
mod community;
mod experience;
mod friends;
mod local_mods;
mod pages;
mod servers;
mod shell;
#[allow(dead_code)]
#[path = "../../../ui/theme.rs"]
mod ui_theme;
mod updater;
mod world_catalog;

/// The Report form open under a Discover world.
struct ReportForm {
    id: String,
    category: sa_net::worlds::ReportReason,
    text: String,
}

/// What the directory answered for a paid world.
enum Bought {
    /// The Stripe Checkout page to open in the browser.
    Checkout(String),
    /// The buyer owns it: a short-lived link to its ZIP.
    Download(sa_net::market::DownloadLink),
}

/// A catalog world being downloaded and installed in the background.
struct WorldInstall {
    id: String,
    name: String,
    /// Bytes downloaded so far, and the whole ZIP.
    received: std::sync::Arc<std::sync::atomic::AtomicU64>,
    total: u64,
    /// Start the world as soon as it is installed (one-click Play).
    play: bool,
    worker: mpsc::Receiver<Result<PathBuf, String>>,
}
impl WorldInstall {
    /// Downloaded share, 0 to 1.
    fn progress(&self) -> f32 {
        let got = self.received.load(std::sync::atomic::Ordering::Relaxed);
        (got as f64 / self.total.max(1) as f64).min(1.0) as f32
    }
}
use shell::palette::{ACCENT, BACKGROUND, MUTED, SURFACE, SURFACE_HIGH, TEXT};
#[derive(Clone, Copy, PartialEq)]
enum Page {
    Home,
    Discover,
    Library,
    /// The server browser, shown as "Servers".
    Multiplayer,
    Friends,
    Messages,
    Profile,
    Create,
    /// One experience's own page (opened from a tile, not in the sidebar).
    Details,
    /// A creator's worlds in Discover (opened from "by ...").
    Creator,
    /// Mods and the resource cache, shown as "Mods".
    Resources,
    Settings,
    Help,
}
enum Work {
    Validation(PathBuf, sa_client::install::Validation),
    Cache(
        sa_net::resources::CachePlan,
        Vec<sa_net::resources::CachedWorld>,
    ),
    Mods(Vec<local_mods::Entry>),
    Cleared(u64),
    Artwork(PathBuf, egui::ColorImage),
}
type BrowserReply = (
    String,
    Result<Vec<sa_net::relay::Listing>, String>,
    Duration,
);
struct Launcher {
    config: LauncherConfig,
    hero: Option<egui::TextureHandle>,
    pending_artwork: Option<egui::ColorImage>,
    updates: updater::Updates,
    settings: Settings,
    page: Page,
    message: String,
    validation: Option<(PathBuf, sa_client::install::Validation)>,
    worker: Option<mpsc::Receiver<Result<Work, String>>>,
    servers: Vec<sa_net::relay::Listing>,
    browser_time: Option<Duration>,
    browser_worker: Option<mpsc::Receiver<BrowserReply>>,
    browser_error: Option<String>,
    /// The community server list with each server's live status, the
    /// download in progress, its last error, and where it comes from
    /// (`None` in tests, so they never touch the network).
    community: Vec<community::Server>,
    community_worker: Option<mpsc::Receiver<Result<Vec<community::Server>, String>>>,
    community_error: Option<String>,
    community_source: Option<String>,
    /// The community world catalog shown in Discover, like the server list.
    world_list: Vec<world_catalog::Entry>,
    world_list_worker: Option<mpsc::Receiver<Result<Vec<world_catalog::Entry>, String>>>,
    world_list_error: Option<String>,
    world_list_source: Option<String>,
    world_list_requested: bool,
    /// A world being installed from the catalog, and the last outcome.
    world_install: Option<WorldInstall>,
    world_install_message: Option<String>,
    /// Report button: the open form, the report being sent and, per world id,
    /// the last answer.
    report_form: Option<ReportForm>,
    report_worker: Option<(String, mpsc::Receiver<Result<String, String>>)>,
    report_message: Option<(String, String)>,
    /// Buy / Install bought: the world asked about, and per world id the
    /// last answer.
    market_worker: Option<(world_catalog::Entry, mpsc::Receiver<Result<Bought, String>>)>,
    market_message: Option<(String, String)>,
    /// A Checkout page to open in the browser on the next frame.
    open_link: Option<String>,
    /// Whose worlds [`Page::Creator`] shows.
    creator: Option<world_catalog::Creator>,
    /// SARE ID, friend list status and the Add friend form.
    friends: friends::Friends,
    friend_code_input: String,
    friend_name_input: String,
    friends_message: Option<String>,
    connection_error: Option<String>,
    browser_initialized: bool,
    search: String,
    favorites_only: bool,
    server_tab: servers::ServerTab,
    selected_server: Option<String>,
    direct_open: bool,
    /// Test connection: the address being tested and its result once done.
    connection_check: Option<(String, std::sync::mpsc::Receiver<Vec<sa_net::check::Step>>)>,
    check_result: Option<(String, Vec<sa_net::check::Step>)>,
    resource_tab: usize,
    mods_inspected: bool,
    resource_error: Option<String>,
    work_scope: Page,
    details: String,
    settings_message: Option<String>,
    code: String,
    direct: String,
    relay_mode: bool,
    child: Option<Child>,
    log: Option<PathBuf>,
    report: String,
    cache: Option<sa_net::resources::CachePlan>,
    /// Worlds downloaded from servers, listed with the cache.
    server_worlds: Vec<sa_net::resources::CachedWorld>,
    mods: Vec<local_mods::Entry>,
    /// Content packs found in `content/`: folder and display name.
    packs: Vec<(PathBuf, String)>,
    /// Everything the client can show and start (see `experience`).
    experiences: Vec<experience::Experience>,
    /// Header search text; Discover filters by it.
    catalog_search: String,
    /// Card cover textures, loaded when first shown.
    covers: shell::Covers,
    /// The experience shown on its own page.
    selected: Option<String>,
    /// Which featured world the Home banner shows.
    featured: usize,
    /// Discover filter chip: 0 all, 1 worlds, 2 built in.
    discover_filter: usize,
    /// Build Mode: the name typed for a new world, and the world the next
    /// launch opens in the editor.
    new_world_name: String,
    build_target: Option<PathBuf>,
    /// World used to join servers: a content pack folder, or `None` for the
    /// San Andreas installation.
    join_pack: Option<PathBuf>,
    /// The last relay directory error written to the log.
    logged_browser_error: Option<String>,
    gilrs: Option<gilrs::Gilrs>,
    refresh: Instant,
    preview_frames: u32,
    preview_requested: bool,
}
impl Launcher {
    fn new(ctx: &egui::Context) -> Self {
        let mut app = Self::configured(ctx, LauncherConfig::load(), Settings::load(), true);
        app.community_source = Some(community::source());
        app.world_list_source = Some(world_catalog::source());
        app.friends =
            friends::Friends::new(sa_client::identity_secret().map_err(|e| e.to_string()));
        app.scan_packs();
        app
    }
    fn configured(
        ctx: &egui::Context,
        mut config: LauncherConfig,
        settings: Settings,
        detect: bool,
    ) -> Self {
        shell::install_fonts(ctx);
        ui_theme::apply(ctx);
        shell::apply_style(ctx);
        ctx.send_viewport_cmd(egui::ViewportCommand::SetTheme(egui::SystemTheme::Dark));

        if config.player.is_empty() {
            config.player = "Player".into();
        }
        if detect && config.game_dir.as_os_str().is_empty() {
            config.game_dir = sa_client::install::candidates()
                .into_iter()
                .find(|p| p.join("models").is_dir())
                .unwrap_or_default();
        }
        let hero = config
            .hero_image
            .as_ref()
            .and_then(|path| artwork::load(path).ok())
            .map(|image| ctx.load_texture("hero", image, egui::TextureOptions::LINEAR));
        let mut app = Self {
            config,
            hero,
            pending_artwork: None,
            updates: updater::Updates::new(
                detect && std::env::var_os("SARE_SCREENSHOT_TO").is_none(),
            ),
            settings,
            page: Page::Home,
            message: String::new(),
            validation: None,
            worker: None,
            servers: Vec::new(),
            browser_time: None,
            browser_worker: None,
            browser_error: None,
            community: Vec::new(),
            community_worker: None,
            community_error: None,
            community_source: None,
            world_list: Vec::new(),
            world_list_worker: None,
            world_list_error: None,
            world_list_source: None,
            world_list_requested: false,
            world_install: None,
            world_install_message: None,
            report_form: None,
            report_worker: None,
            report_message: None,
            market_worker: None,
            market_message: None,
            open_link: None,
            creator: None,
            friends: friends::Friends::new(Err("Not loaded".into())),
            friend_code_input: String::new(),
            friend_name_input: String::new(),
            friends_message: None,
            connection_error: None,
            browser_initialized: false,
            search: String::new(),
            favorites_only: false,
            server_tab: servers::ServerTab::All,
            selected_server: None,
            direct_open: false,
            connection_check: None,
            check_result: None,
            resource_tab: 0,
            mods_inspected: false,
            resource_error: None,
            work_scope: Page::Home,
            details: String::new(),
            settings_message: None,
            code: String::new(),
            direct: "127.0.0.1:7777".into(),
            relay_mode: true,
            child: None,
            log: None,
            report: String::new(),
            cache: None,
            server_worlds: Vec::new(),
            mods: Vec::new(),
            packs: Vec::new(),
            experiences: experience::local(&[]),
            catalog_search: String::new(),
            covers: shell::Covers::default(),
            selected: None,
            featured: 0,
            discover_filter: 0,
            new_world_name: String::new(),
            build_target: None,
            join_pack: None,
            logged_browser_error: None,
            gilrs: if detect {
                gilrs::Gilrs::new().ok()
            } else {
                None
            },
            refresh: Instant::now(),
            preview_frames: 0,
            preview_requested: false,
        };
        if std::env::var_os("SARE_SCREENSHOT_TO").is_some() {
            app.page = match std::env::var("SARE_PREVIEW_PAGE")
                .unwrap_or_default()
                .as_str()
            {
                "settings" => Page::Settings,
                "resources" => Page::Resources,
                "multiplayer" => Page::Multiplayer,
                "help" => Page::Help,
                "discover" => Page::Discover,
                "library" => Page::Library,
                "friends" => Page::Friends,
                "messages" => Page::Messages,
                "profile" => Page::Profile,
                "create" => Page::Create,
                "details" => Page::Details,
                "creator" => Page::Creator,
                _ => Page::Home,
            };
            app.resource_tab = std::env::var("SARE_PREVIEW_RESOURCE_TAB")
                .ok()
                .and_then(|v| v.parse().ok())
                .unwrap_or(0)
                .min(2);
            app.direct_open = std::env::var_os("SARE_PREVIEW_DIRECT").is_some();
            app.selected = std::env::var("SARE_PREVIEW_EXPERIENCE").ok();
            app.creator =
                std::env::var("SARE_PREVIEW_CREATOR")
                    .ok()
                    .map(|key| world_catalog::Creator {
                        verified: key.starts_with("id:"),
                        name: String::new(),
                        key,
                    });
            app.favorites_only = std::env::var_os("SARE_PREVIEW_FAVORITES").is_some();
            if let Ok(scale) = std::env::var("SARE_PREVIEW_SCALE")
                .unwrap_or_default()
                .parse::<f32>()
            {
                ctx.set_pixels_per_point(scale.clamp(1., 3.));
                ctx.send_viewport_cmd(egui::ViewportCommand::InnerSize(preview_size()));
            }
        }
        if !app.config.game_dir.as_os_str().is_empty() {
            app.validate();
        }
        app
    }
    fn work(&mut self, job: impl FnOnce() -> anyhow::Result<Work> + Send + 'static) {
        if self.worker.is_some() {
            return;
        }
        let (tx, rx) = mpsc::channel();
        self.worker = Some(rx);
        self.work_scope = self.page;
        self.resource_error = None;
        std::thread::spawn(move || {
            let result = job().map_err(|e| format!("{e:#}"));
            let _ = tx.send(result);
        });
    }
    fn validate(&mut self) {
        let path = self.config.game_dir.clone();
        self.validation = None;
        self.message = "Checking original installation (read only)...".into();
        self.work(move || {
            Ok(Work::Validation(
                path.clone(),
                sa_client::install::validate(&path),
            ))
        });
    }
    fn ready(&self) -> bool {
        self.validation
            .as_ref()
            .is_some_and(|(p, v)| p == &self.config.game_dir && v.ready())
            && self.testbed_ready()
    }
    /// SARE Testbed needs no installation, only a free runtime slot.
    fn testbed_ready(&self) -> bool {
        self.child.is_none()
            && self.worker.is_none()
            && !self.updates.restarting
            && !self.updates.recovery_blocked
    }
    /// Codes of the friends the player added, for the directory.
    fn friend_codes(&self) -> Vec<String> {
        self.config.friends.iter().map(|f| f.code.clone()).collect()
    }
    fn heartbeat(&mut self, now: bool) {
        let url = friends::directory_url(&self.config.directory);
        let name = self.config.player.clone();
        let codes = self.friend_codes();
        if self.child.is_none() {
            self.friends.playing = None;
        }
        self.friends.tick(&url, &name, codes, now);
    }
    fn poll(&mut self) {
        self.friends.poll();
        self.heartbeat(false);
        if let Some(worker) = &self.world_list_worker {
            match worker.try_recv() {
                Ok(Ok(list)) => {
                    self.world_list_worker = None;
                    self.world_list = list;
                    self.world_list_error = None;
                }
                Ok(Err(error)) => {
                    self.world_list_worker = None;
                    log_error(&error);
                    self.world_list_error = Some(error);
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.world_list_worker = None;
                    self.world_list_error = Some("World list task stopped.".into());
                }
                Err(mpsc::TryRecvError::Empty) => {}
            }
        }
        if let Some((id, worker)) = &self.report_worker {
            let outcome = match worker.try_recv() {
                Ok(result) => Some(result),
                Err(mpsc::TryRecvError::Disconnected) => Some(Err("Report task stopped.".into())),
                Err(mpsc::TryRecvError::Empty) => None,
            };
            if let Some(outcome) = outcome {
                let id = id.clone();
                self.report_worker = None;
                let text = match outcome {
                    Ok(message) => {
                        self.report_form = None;
                        message
                    }
                    Err(error) => {
                        log_error(&error);
                        format!("The report could not be sent: {error}")
                    }
                };
                self.report_message = Some((id, text));
            }
        }
        if let Some((entry, worker)) = &self.market_worker {
            let outcome = match worker.try_recv() {
                Ok(result) => Some(result),
                Err(mpsc::TryRecvError::Disconnected) => Some(Err("Market task stopped.".into())),
                Err(mpsc::TryRecvError::Empty) => None,
            };
            if let Some(outcome) = outcome {
                let entry = entry.clone();
                self.market_worker = None;
                let text = match outcome {
                    Ok(Bought::Checkout(url)) => {
                        self.open_link = Some(url);
                        "Finish paying in your browser, then press Install bought.".to_string()
                    }
                    Ok(Bought::Download(link)) => {
                        self.install_world(world_catalog::bought(&entry, &link), true);
                        String::new()
                    }
                    Err(error) => {
                        log_error(&error);
                        error
                    }
                };
                self.market_message = Some((entry.id, text));
            }
        }
        if let Some(install) = &self.world_install {
            let outcome = match install.worker.try_recv() {
                Ok(result) => Some(result),
                Err(mpsc::TryRecvError::Disconnected) => Some(Err("Install task stopped.".into())),
                Err(mpsc::TryRecvError::Empty) => None,
            };
            if let Some(outcome) = outcome {
                let install = self.world_install.take().unwrap();
                let name = &install.name;
                let mut play = None;
                self.world_install_message = Some(match outcome {
                    Ok(folder) if install.play => {
                        play = Some(folder);
                        format!("{name} is installed. Starting it...")
                    }
                    Ok(_) => format!("{name} is installed. Find it in your Library."),
                    Err(error) => {
                        log_error(&error);
                        format!("Could not install {name}: {error}")
                    }
                });
                self.scan_packs();
                if let Some(folder) = play.filter(|_| self.testbed_ready()) {
                    self.start_pack(folder);
                }
            }
        }
        if let Some(worker) = &self.community_worker {
            match worker.try_recv() {
                Ok(result) => {
                    self.community_worker = None;
                    match result {
                        Ok(servers) => {
                            self.community = servers;
                            self.community_error = None;
                        }
                        Err(error) => {
                            log_error(&error);
                            self.community_error = Some(error);
                        }
                    }
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.community_worker = None;
                    self.community_error =
                        Some("Server list task stopped. Retry the request.".into());
                }
                Err(mpsc::TryRecvError::Empty) => {}
            }
        }
        if let Some(worker) = &self.browser_worker {
            match worker.try_recv() {
                Ok((address, result, elapsed)) => {
                    self.browser_worker = None;
                    if address == self.config.relay {
                        match result {
                            Ok(servers) => {
                                self.logged_browser_error = None;
                                self.servers = servers;
                                self.browser_time = Some(elapsed);
                                self.browser_error = None;
                            }
                            Err(error) => {
                                // Log a relay problem once, not on every retry.
                                if self.logged_browser_error.as_deref() != Some(error.as_str())
                                    && !error.starts_with("Enter a relay")
                                {
                                    log_error(&error);
                                    self.logged_browser_error = Some(error.clone());
                                }
                                self.servers.clear();
                                self.browser_time = None;
                                self.browser_error = Some(error);
                            }
                        }
                    }
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.browser_worker = None;
                    self.browser_error =
                        Some("Directory background task stopped. Retry the request.".into());
                }
                Err(mpsc::TryRecvError::Empty) => {}
            }
        }
        if let Some(worker) = &self.worker {
            match worker.try_recv() {
                Ok(result) => {
                    self.worker = None;
                    match result {
                        Ok(Work::Validation(path, _)) if path != self.config.game_dir => {
                            self.validation = None;
                            self.message="Installation changed. Validate the selected folder before playing.".into();
                        }
                        Ok(Work::Validation(path, result)) => {
                            self.message = if result.ready() {
                                "Ready to play.".into()
                            } else {
                                "Installation needs attention. Open Settings to review the missing files.".into()
                            };
                            if result.ready() && path == self.config.game_dir {
                                if let Err(error) = self.config.save() {
                                    self.message = format!(
                                        "Installation valid, but cannot save selection: {error}"
                                    );
                                }
                            }
                            self.validation = Some((path, result));
                        }
                        Ok(Work::Cache(plan, worlds)) => {
                            self.cache = Some(plan);
                            self.server_worlds = worlds;
                            self.message =
                                "Cache preview ready. Review the list before deleting.".into();
                        }
                        Ok(Work::Mods(entries)) => {
                            self.mods = entries;
                            self.mods_inspected = true;
                            self.message = "Local resources inspected.".into();
                        }
                        Ok(Work::Cleared(bytes)) => {
                            self.cache = None;
                            self.message = format!(
                                "Removed {:.1} MiB of unused cached downloads.",
                                bytes as f64 / 1048576.
                            );
                        }
                        Ok(Work::Artwork(path, image)) => {
                            self.pending_artwork = Some(image);
                            self.config.hero_image = Some(path);
                            self.message = match self.config.save() {
                                Ok(()) => "Cover art saved.".into(),
                                Err(e) => format!("Could not save artwork setting: {e}"),
                            };
                        }
                        Err(error) => {
                            log_error(&error);
                            self.details = error.clone();
                            if self.work_scope == Page::Resources {
                                self.resource_error = Some(error);
                            }
                            self.message = "Background check failed. See Details in Help.".into();
                        }
                    }
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    self.worker = None;
                    self.message = "The background check stopped. Try again.".into();
                }
                Err(mpsc::TryRecvError::Empty) => {}
            }
        }
        if self.refresh.elapsed() > Duration::from_millis(250) {
            self.refresh = Instant::now();
            if let Some(child) = &mut self.child {
                match child.try_wait() {
                    Ok(Some(status)) => {
                        self.child = None;
                        self.settings = Settings::load();
                        self.message = if status.success() {
                            "Game closed. Any saved offline checkpoint is available on the home page.".into()
                        } else {
                            "The game stopped with an error. Open Help to preview the diagnostic report.".into()
                        };
                        self.update_report();
                    }
                    Ok(None) => {}
                    Err(error) => self.message = format!("Cannot check game process: {error}"),
                }
            }
        }
    }
    fn update_report(&mut self) {
        let log = self
            .log
            .as_ref()
            .and_then(|p| sa_client::diagnostics::tail(p).ok())
            .unwrap_or_default();
        self.report = sa_client::diagnostics::report(
            &log,
            if self.child.is_some() {
                "Runtime process running"
            } else {
                "Runtime closed or not launched"
            },
        );
    }
    fn start(&mut self, session: Session) {
        let content = self.join_content(&session);
        self.start_with(session, content);
    }
    /// Servers are joined in the world picked on the Servers page; offline
    /// free roam always uses the installation.
    fn join_content(&self, session: &Session) -> Option<std::ffi::OsString> {
        match session {
            Session::Offline => None,
            _ => self.join_pack.clone().map(PathBuf::into_os_string),
        }
    }
    /// Joining needs the installation, unless a content pack is the world.
    fn join_ready(&self) -> bool {
        if self.join_pack.is_some() {
            self.testbed_ready()
        } else {
            self.ready()
        }
    }
    /// Offline SARE Testbed on built-in content, without game files.
    fn start_testbed(&mut self) {
        self.start_with(Session::Offline, Some("testbed".into()));
    }
    /// Offline play in a content pack, without game files.
    /// Build Mode: make a new world or edit a pack. No game files needed.
    fn edit_world(&mut self, folder: PathBuf) {
        self.build_target = Some(folder.clone());
        self.message = "SARE Studio is starting.".into();
        self.start_with(Session::Offline, Some(folder.into_os_string()));
        if self.child.is_none() {
            self.build_target = None;
        }
    }
    fn start_pack(&mut self, folder: PathBuf) {
        self.start_with(Session::Offline, Some(folder.into_os_string()));
    }
    /// Find content packs again (on start and from the Home page).
    fn scan_packs(&mut self) {
        let found = sa_scene::content_pack::list(&local_mods::content_root());
        self.experiences = experience::local(&found);
        self.covers.clear();
        self.packs = found
            .into_iter()
            .map(|(folder, manifest)| (folder, manifest.name))
            .collect();
        if self
            .join_pack
            .as_ref()
            .is_some_and(|pack| !self.packs.iter().any(|(folder, _)| folder == pack))
        {
            self.join_pack = None;
        }
    }
    fn start_with(&mut self, session: Session, content: Option<std::ffi::OsString>) {
        let testbed = content.is_some();
        let network = !matches!(session, Session::Offline);
        if testbed && !self.testbed_ready() {
            self.message = "Close the running game first.".into();
            return;
        }
        if !testbed && !self.ready() {
            self.message =
                "Choose and validate the installation, and close any running game first.".into();
            return;
        }
        let playing_world = match &content {
            Some(path) if path == "testbed" => "SARE Testbed".to_owned(),
            Some(path) => self
                .packs
                .iter()
                .find(|(folder, _)| folder.as_os_str() == path.as_os_str())
                .map(|(_, name)| name.clone())
                .unwrap_or_else(|| "A SARE world".into()),
            None => "San Andreas".into(),
        };
        let playing_server = match &session {
            Session::Direct(address) => Some(address.clone()),
            _ => None,
        };
        let recent = match &session {
            Session::Offline => None,
            Session::Direct(address) => Some(Favorite {
                name: "Direct session".into(),
                address: address.clone(),
                relay: false,
                code: String::new(),
            }),
            Session::Relay { address, code } => Some(Favorite {
                name: "Relay session".into(),
                address: address.clone(),
                relay: true,
                code: code.clone(),
            }),
        };
        let result = (|| -> anyhow::Result<(Child, PathBuf)> {
            let exe = std::env::current_exe()?
                .parent()
                .unwrap()
                .join(if cfg!(windows) {
                    "sa-runtime.exe"
                } else {
                    "sa-runtime"
                });
            let _guard = sa_client::launch::RuntimeGuard::acquire()?;
            self.config.save()?;
            self.settings.sanitize();
            self.settings.save()?;
            let mods = exe.parent().unwrap().join("mods");
            // Development builds use the repository mods folder; packaged builds use their sibling folder.
            let repo_mods = exe
                .parent()
                .and_then(|p| p.parent())
                .and_then(|p| p.parent())
                .and_then(|p| p.parent())
                .map(|p| p.join("mods"));
            let mods = if mods.is_dir() {
                mods
            } else {
                repo_mods.filter(|p| p.is_dir()).unwrap_or(mods)
            };
            let launch = Launch {
                game: self.config.game_dir.clone(),
                mods,
                cache: sa_client::cache_dir(),
                player: self.config.player.clone(),
                session,
                content,
            };
            let mut command = launch.command(&exe)?;
            if let Some(world) = self.build_target.take() {
                command.arg("--build").arg(world);
            }
            let logs = sa_client::config_dir().join("logs");
            std::fs::create_dir_all(&logs)?;
            let stamp = std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)?
                .as_nanos();
            let log = logs.join(format!("runtime-{stamp}.log"));
            let file = std::fs::File::create(&log)?;
            command
                .stdout(Stdio::from(file.try_clone()?))
                .stderr(Stdio::from(file));
            drop(_guard);
            Ok((command.spawn()?, log))
        })();
        match result {
            Ok((child, log)) => {
                if network {
                    self.connection_error = None;
                }
                self.child = Some(child);
                self.log = Some(log);
                self.friends.playing = Some(sa_net::directory::Playing {
                    world: playing_world,
                    server: playing_server,
                });
                self.heartbeat(true);
                if recent.is_some() {
                    self.config.last_session = recent;
                    if let Err(error) = self.config.save() {
                        eprintln!("Could not save recent session: {error}");
                    }
                }
                self.message = if self.message.starts_with("SARE Studio") {
                    self.message.clone()
                } else if testbed {
                    "Starting SARE content: no game files needed.".into()
                } else {
                    "Starting the native game. Map loading continues in the game window.".into()
                };
            }
            Err(error) => {
                let error = format!("Could not start SARE: {error:#}");
                log_error(&error);
                if network {
                    self.connection_error = Some(error);
                } else {
                    self.details = error;
                    self.message = "Could not start SARE. See Details in Help.".into();
                }
            }
        }
    }
    fn favorite(&mut self, name: String) {
        if self.config.favorites.len() >= 32 {
            self.message = "The favorite list is full (32). Remove one first.".into();
            return;
        }
        let address = if self.relay_mode {
            self.config.relay.clone()
        } else {
            self.direct.clone()
        };
        let item = Favorite {
            name,
            address,
            relay: self.relay_mode,
            code: if self.relay_mode {
                self.code.clone()
            } else {
                String::new()
            },
        };
        if !self.config.favorites.contains(&item) {
            self.config.favorites.push(item);
        }
        self.connection_error = None;
        if let Err(error) = self.config.save() {
            let error = format!("Could not save favorites: {error}");
            log_error(&error);
            self.connection_error = Some(error);
        }
    }
    /// Download the community world catalog.
    fn browse_worlds(&mut self) {
        self.world_list_requested = true;
        let Some(source) = self.world_list_source.clone() else {
            return;
        };
        if self.world_list_worker.is_some() {
            return;
        }
        self.world_list_error = None;
        let (tx, rx) = mpsc::channel();
        self.world_list_worker = Some(rx);
        std::thread::spawn(move || {
            let _ = tx.send(world_catalog::load(&source));
        });
    }
    /// Send the open Report form to the directory in the background.
    fn send_report(&mut self) {
        let Some(form) = &self.report_form else {
            return;
        };
        if self.report_worker.is_some() {
            return;
        }
        let secret = match sa_client::identity_secret() {
            Ok(secret) => secret,
            Err(error) => {
                self.report_message = Some((form.id.clone(), format!("No SARE ID: {error}")));
                return;
            }
        };
        let url = friends::directory_url(&self.config.directory);
        let (id, category, text) = (form.id.clone(), form.category, form.text.clone());
        let (tx, rx) = mpsc::channel();
        self.report_worker = Some((id.clone(), rx));
        self.report_message = None;
        std::thread::spawn(move || {
            let _ = tx.send(sa_editor::discover::report(
                &id, category, &text, &secret, &url,
            ));
        });
    }
    /// Buy a paid world (open Stripe Checkout) or, with `install`, fetch the
    /// copy this SARE ID bought, in the background.
    fn market(&mut self, entry: world_catalog::Entry, install: bool) {
        if self.market_worker.is_some() {
            return;
        }
        let secret = match sa_client::identity_secret() {
            Ok(secret) => secret,
            Err(error) => {
                self.market_message = Some((entry.id, format!("No SARE ID: {error}")));
                return;
            }
        };
        let url = friends::directory_url(&self.config.directory);
        let id = entry.id.clone();
        let (tx, rx) = mpsc::channel();
        self.market_worker = Some((entry, rx));
        self.market_message = None;
        std::thread::spawn(move || {
            let result = if install {
                sa_editor::discover::bought(&id, &secret, &url).map(Bought::Download)
            } else {
                sa_editor::discover::checkout(&id, &secret, &url).map(Bought::Checkout)
            };
            let _ = tx.send(result);
        });
    }
    /// Install a catalog world into `content/` in the background.
    fn install_world(&mut self, entry: world_catalog::Entry, play: bool) {
        if self.world_install.is_some() {
            return;
        }
        self.world_install_message = None;
        let (tx, rx) = mpsc::channel();
        let received = std::sync::Arc::new(std::sync::atomic::AtomicU64::new(0));
        self.world_install = Some(WorldInstall {
            id: entry.id.clone(),
            name: entry.name.clone(),
            received: received.clone(),
            total: entry.bytes,
            play,
            worker: rx,
        });
        std::thread::spawn(move || {
            let _ = tx.send(world_catalog::install_counted(
                &entry,
                &local_mods::content_root(),
                &received,
            ));
        });
    }
    /// Download the community server list and ask each server for its status.
    fn browse_community(&mut self) {
        let Some(source) = self.community_source.clone() else {
            return;
        };
        if self.community_worker.is_some() {
            return;
        }
        self.community_error = None;
        let (tx, rx) = mpsc::channel();
        self.community_worker = Some(rx);
        std::thread::spawn(move || {
            let _ = tx.send(community::load(&source));
        });
    }
    fn browse(&mut self) {
        self.browser_initialized = true;
        if self.browser_worker.is_some() {
            return;
        }
        self.browser_error = None;
        self.servers.clear();
        self.browser_time = None;
        if self.config.relay.trim().is_empty() {
            return;
        }
        let address = self.config.relay.clone();
        let (tx, rx) = mpsc::channel();
        self.browser_worker = Some(rx);
        std::thread::spawn(move || {
            let start = Instant::now();
            let result = address
                .parse()
                .map_err(|_| "Enter a relay IP and port in Direct connect.".to_owned())
                .and_then(|parsed| {
                    sa_net::relay::browse(parsed).map_err(|e| relay_error(&address, &e))
                });
            let _ = tx.send((address, result, start.elapsed()));
        });
    }
    fn connection_valid(&self) -> bool {
        let address = if self.relay_mode {
            &self.config.relay
        } else {
            &self.direct
        };
        address
            .parse::<std::net::SocketAddr>()
            .is_ok_and(|a| a.port() != 0)
            && (!self.relay_mode
                || (self.code.trim().len() == 12
                    && self.code.trim().bytes().all(|b| b.is_ascii_hexdigit())))
    }
    fn controller_events(&mut self, raw: &mut egui::RawInput) {
        if let Some(gilrs) = &mut self.gilrs {
            while let Some(event) = gilrs.next_event() {
                // Drain background events so a later focus change cannot replay
                // controller presses intended for another application.
                if !raw.focused {
                    continue;
                }
                let (button, pressed) = match event.event {
                    gilrs::EventType::ButtonPressed(b, _) => (b, true),
                    gilrs::EventType::ButtonReleased(b, _) => (b, false),
                    _ => continue,
                };
                if let Some(event) = controller_event(button, pressed) {
                    raw.events.push(event);
                }
            }
        }
    }
    fn resources(&mut self, ui: &mut egui::Ui) {
        let (mut inspect, mut open) = (false, false);
        shell::page_header(
            ui,
            "Mods",
            "Mods on this PC and what SARE downloaded from servers.",
            |ui| {
                open = ui
                    .add(shell::icon_button(
                        shell::glyph::FOLDER_OPEN,
                        "Open mods folder",
                    ))
                    .on_hover_text("Add a mod by putting its folder here, then Refresh")
                    .clicked();
                inspect = ui
                    .add_enabled(
                        self.worker.is_none() && self.resource_tab != 1,
                        shell::icon_button(shell::glyph::ARROWS_CLOCKWISE, "Refresh"),
                    )
                    .clicked();
            },
        );
        if open {
            open_folder(local_mods::root(), &mut self.message);
        }
        if let Some(tab) = shell::segmented(
            ui,
            &["Local mods", "Server resources", "Download cache"],
            Some(self.resource_tab),
        ) {
            self.resource_tab = tab;
        }
        ui.add_space(8.);
        if let Some(error) = &self.resource_error {
            ui.colored_label(
                ACCENT,
                "Resource inspection failed. Retry after reviewing Details.",
            );
            ui.collapsing("Details", |ui| {
                ui.label(error);
            });
        }
        if self.worker.is_none()
            && (inspect
                || (self.resource_error.is_none()
                    && ((self.resource_tab == 0 && !self.mods_inspected)
                        || (self.resource_tab == 2 && self.cache.is_none()))))
        {
            match self.resource_tab {
                0 => {
                    let root = local_mods::root();
                    self.work(move || Ok(Work::Mods(local_mods::inspect(&root)?)));
                }
                2 => {
                    self.work(move || {
                        let cache = sa_client::cache_dir();
                        Ok(Work::Cache(
                            sa_net::resources::inspect_cache(&cache)?,
                            sa_net::resources::cached_worlds(&cache),
                        ))
                    });
                }
                _ => {}
            }
        }
        if self.worker.is_some() {
            ui.horizontal(|ui| {
                ui.spinner();
                ui.label("Inspecting resources...");
            });
        }
        match self.resource_tab {
            0 => {
                if self.mods_inspected
                    && self.mods.is_empty()
                    && shell::empty_state(
                        ui,
                        shell::glyph::PUZZLE_PIECE,
                        "No mods yet",
                        "Put a mod's folder in SARE's mods folder, then press Refresh.",
                        Some("Open mods folder"),
                    )
                {
                    open_folder(local_mods::root(), &mut self.message);
                }
                for entry in &self.mods {
                    shell::card(ui, |ui| {
                        let bytes = entry
                            .bytes
                            .map_or_else(|| "size unknown".into(), shell::size);
                        shell::setting(
                            ui,
                            &entry.name,
                            &format!("{} · {bytes}", entry.kind),
                            |ui| {
                                let color = if entry.error.is_some() {
                                    shell::palette::DANGER
                                } else {
                                    MUTED
                                };
                                shell::badge(ui, &entry.status, color);
                            },
                        );
                        if let Some(error) = &entry.error {
                            ui.collapsing("What went wrong", |ui| {
                                ui.colored_label(shell::palette::DANGER, error);
                            });
                        }
                    });
                }
                if !self.mods.is_empty() {
                    shell::note(
                        ui,
                        "SARE checks that a mod really works when the game loads it.",
                    );
                }
            }
            1 => {
                let (heading, body) = if self.child.is_some() {
                    (
                        "A game is running",
                        "Type /mods in the game to see the server's resources, their downloads and any errors.",
                    )
                } else {
                    (
                        "Not on a server",
                        "Join a server and type /mods in the game to see its resources, their downloads and any errors.",
                    )
                };
                shell::empty_state(ui, shell::glyph::HARD_DRIVES, heading, body, None);
            }
            _ => {
                if let Some(plan) = self.cache.clone() {
                    self.download_cache(ui, plan);
                }
            }
        }
    }
    fn download_cache(&mut self, ui: &mut egui::Ui, plan: sa_net::resources::CachePlan) {
        let idle = self.worker.is_none() && self.child.is_none();
        let (mut clear_cache, mut clear_worlds) = (false, false);
        shell::group(ui, "Server mods", |ui| {
            shell::setting(
                ui,
                &format!("{} used", shell::size(plan.bytes)),
                "Deleting frees the space. Mods a server needs download again next time. Your own mods and game files are kept.",
                |ui| {
                    clear_cache = ui
                        .add_enabled(
                            !plan.busy && idle && plan.bytes > 0,
                            egui::Button::new("Delete cached downloads"),
                        )
                        .clicked();
                },
            );
            if plan.busy || self.child.is_some() {
                ui.colored_label(ACCENT, "Close all game sessions before deleting.");
            }
            for pack in &plan.packs {
                shell::row_line(ui);
                let name = if pack.names.is_empty() {
                    pack.fingerprint.chars().take(12).collect()
                } else {
                    pack.names.join(", ")
                };
                shell::setting(ui, &name, &shell::size(pack.bytes), |ui| {
                    if !pack.complete {
                        shell::badge(ui, "Incomplete", ACCENT);
                    }
                });
                ui.push_id(&pack.fingerprint, |ui| {
                    ui.collapsing("Version details", |ui| ui.label(&pack.fingerprint));
                });
            }
        });
        let total: u64 = self.server_worlds.iter().map(|w| w.bytes).sum();
        shell::group(ui, "Server worlds", |ui| {
            shell::setting(
                ui,
                &format!("{} used", shell::size(total)),
                "SARE keeps the 8 most recent. They download again when you join that server.",
                |ui| {
                    clear_worlds = ui
                        .add_enabled(
                            idle && total > 0,
                            egui::Button::new("Delete downloaded server worlds"),
                        )
                        .clicked();
                },
            );
            for world in &self.server_worlds {
                // `<world id>-<hash>`: show the id.
                let id = world
                    .folder
                    .rsplit_once('-')
                    .map_or(world.folder.as_str(), |(id, _)| id);
                shell::row_line(ui);
                shell::setting(ui, id, &shell::size(world.bytes), |_| {});
            }
        });
        if clear_cache {
            self.work(move || {
                Ok(Work::Cleared(sa_net::resources::cleanup_cache(
                    &sa_client::cache_dir(),
                    &plan,
                )?))
            });
        } else if clear_worlds {
            self.work(move || {
                Ok(Work::Cleared(sa_net::resources::clear_worlds(
                    &sa_client::cache_dir(),
                )?))
            });
        }
    }
    fn settings_ui(&mut self, ui: &mut egui::Ui) {
        let before = serde_json::to_value((&self.settings, &self.config)).ok();
        ui.set_max_width(ui.available_width().min(shell::READING_WIDTH));
        let idle = self.child.is_none();
        let mut save = false;
        shell::page_header(
            ui,
            "Settings",
            if idle {
                "Game settings apply the next time you start a game."
            } else {
                "Close the running game to change game settings."
            },
            |ui| {
                save = ui.add_enabled(idle, primary("Save changes")).clicked();
                if let Some(message) = &self.settings_message {
                    ui.label(RichText::new(message).color(MUTED));
                }
            },
        );
        if save {
            let result = (|| -> anyhow::Result<()> {
                let _guard = sa_client::launch::RuntimeGuard::acquire()?;
                self.config.save()?;
                self.settings.sanitize();
                self.settings.save()
            })();
            self.message = match result {
                Ok(()) => "Settings saved.".into(),
                Err(e) => format!("Could not save settings: {e}"),
            };
            self.settings_message = Some(self.message.clone());
        }
        shell::group(ui, "Player", |ui| {
            shell::setting(
                ui,
                "Name",
                "What friends and other players on servers see.",
                |ui| {
                    ui.add(
                        egui::TextEdit::singleline(&mut self.config.player)
                            .hint_text("Player")
                            .desired_width(240.)
                            .margin(egui::vec2(12., 9.))
                            .char_limit(24),
                    );
                },
            );
        });
        shell::group(ui, "Display", |ui| {
            ui.add_enabled_ui(idle, |ui| self.display_settings(ui));
        });
        shell::group(ui, "San Andreas", |ui| self.installation_settings(ui));
        shell::group(ui, "Downloads and updates", |ui| {
            ui.add_enabled_ui(idle, |ui| {
                shell::setting(
                    ui,
                    "Download server mods",
                    "Get the mods a server needs automatically when you join.",
                    |ui| {
                        shell::toggle(
                            ui,
                            &mut self.settings.auto_mod_downloads,
                            "Download server mods",
                        );
                    },
                );
            });
            shell::row_line(ui);
            let mut automatic = !self.config.disable_auto_updates;
            let mut changed = false;
            shell::setting(
                ui,
                "Keep SARE up to date",
                "New versions come from GitHub and install after the game closes.",
                |ui| {
                    changed = shell::toggle(ui, &mut automatic, "Keep SARE up to date").changed();
                },
            );
            if changed {
                self.config.disable_auto_updates = !automatic;
                if let Err(error) = self.config.save() {
                    self.message = format!("Could not save update preference: {error}");
                }
            }
            shell::row_line(ui);
            self.updates_ui(ui);
        });
        shell::group(ui, "Appearance", |ui| self.artwork_settings(ui));
        shell::group(ui, "Friends", |ui| {
            shell::field(
                ui,
                "SARE directory",
                "The service that shows which friends are online. Leave it empty to use the official one.",
                |ui| {
                    ui.add(
                        egui::TextEdit::singleline(&mut self.config.directory)
                            .hint_text(if friends::DEFAULT_DIRECTORY.is_empty() {
                                "https://... (none is set up yet)"
                            } else {
                                friends::DEFAULT_DIRECTORY
                            })
                            .desired_width(f32::INFINITY)
                            .margin(egui::vec2(12., 11.)),
                    );
                },
            );
        });
        if before != serde_json::to_value((&self.settings, &self.config)).ok() {
            self.settings_message = None;
        }
    }
    fn display_settings(&mut self, ui: &mut egui::Ui) {
        const PRESETS: [&str; 4] = ["Performance", "Balanced", "Quality", "Ultra"];
        shell::setting(ui, "Graphics", "Performance suits weaker PCs.", |ui| {
            let current = PRESETS.iter().position(|p| *p == self.settings.preset());
            if let Some(index) = shell::segmented(ui, &PRESETS, current) {
                self.settings.apply_preset(index);
            }
        });
        shell::row_line(ui);
        shell::setting(ui, "Fullscreen", "", |ui| {
            shell::toggle(ui, &mut self.settings.fullscreen, "Fullscreen");
        });
        shell::row_line(ui);
        shell::setting(
            ui,
            "VSync",
            "Stops tearing by matching your screen's refresh rate.",
            |ui| {
                shell::toggle(ui, &mut self.settings.vsync, "VSync");
            },
        );
        shell::row_line(ui);
        shell::setting(
            ui,
            "Renderer",
            "Leave this on Automatic unless the game will not start.",
            |ui| {
                egui::ComboBox::from_id_salt("renderer")
                    .selected_text(self.settings.renderer.name())
                    .show_ui(ui, |ui| {
                        for value in [Renderer::Auto, Renderer::Vulkan, Renderer::DirectX12] {
                            if cfg!(windows) || value != Renderer::DirectX12 {
                                ui.selectable_value(
                                    &mut self.settings.renderer,
                                    value,
                                    value.name(),
                                );
                            }
                        }
                    });
            },
        );
    }
    fn installation_settings(&mut self, ui: &mut egui::Ui) {
        let mut text = self.config.game_dir.to_string_lossy().into_owned();
        shell::field(
            ui,
            "Game folder",
            "Only needed for San Andreas free roam. Point it at your own PC copy; SARE never changes it.",
            |ui| {
                if ui
                    .add(
                        egui::TextEdit::singleline(&mut text)
                            .hint_text("No folder chosen")
                            .desired_width(f32::INFINITY)
                            .margin(egui::vec2(12., 11.)),
                    )
                    .changed()
                {
                    self.config.game_dir = text.into();
                    self.validation = None;
                }
            },
        );
        ui.horizontal_wrapped(|ui| {
            if ui
                .add_enabled(self.worker.is_none(), egui::Button::new("Choose folder..."))
                .clicked()
            {
                if let Some(path) = rfd::FileDialog::new()
                    .set_title("Choose original San Andreas installation")
                    .pick_folder()
                {
                    self.config.game_dir = path;
                    self.validate();
                }
            }
            if ui
                .add_enabled(
                    self.worker.is_none() && !self.config.game_dir.as_os_str().is_empty(),
                    egui::Button::new("Check folder"),
                )
                .clicked()
            {
                self.validate();
            }
        });
        if let Some((path, report)) = &self.validation {
            if path == &self.config.game_dir && report.ready() {
                ui.colored_label(shell::palette::SUCCESS, "Found the game. Ready to play.");
            }
            for error in &report.errors {
                ui.colored_label(shell::palette::DANGER, error);
            }
            for warning in &report.warnings {
                ui.colored_label(ACCENT, warning);
            }
        }
    }
    fn artwork_settings(&mut self, ui: &mut egui::Ui) {
        let (mut choose, mut reset) = (false, false);
        shell::setting(
            ui,
            "San Andreas cover",
            "Use your own screenshot (PNG). It stays on this PC.",
            |ui| {
                choose = ui
                    .add_enabled(self.worker.is_none(), egui::Button::new("Choose image..."))
                    .clicked();
                reset = self.config.hero_image.is_some() && ui.button("Use default").clicked();
            },
        );
        if choose {
            if let Some(path) = rfd::FileDialog::new()
                .add_filter("PNG image", &["png"])
                .pick_file()
            {
                self.work(move || Ok(Work::Artwork(path.clone(), artwork::load(&path)?)));
            }
        }
        if reset {
            self.config.hero_image = None;
            self.hero = None;
            self.message = match self.config.save() {
                Ok(()) => "Default cover restored.".into(),
                Err(e) => format!("Could not save artwork setting: {e}"),
            };
        }
        if self.config.hero_image.is_some() && self.hero.is_none() {
            ui.colored_label(
                ACCENT,
                "That image could not be opened, so the default is shown. Choose it again to restore it.",
            );
        }
    }
    fn flush_update_settings(&mut self) -> bool {
        if !self.updates.has_staged() {
            return true;
        }
        let result = (|| -> anyhow::Result<()> {
            let _guard = sa_client::launch::RuntimeGuard::acquire()?;
            self.config.save()?;
            self.settings.sanitize();
            self.settings.save()
        })();
        match result {
            Ok(()) => true,
            Err(e) => {
                self.message = format!("Update waiting: could not save client settings: {e}");
                false
            }
        }
    }
    fn updates_ui(&mut self, ui: &mut egui::Ui) {
        let mut install = false;
        shell::setting(
            ui,
            &format!("SARE {}", sa_client::VERSION),
            &self.updates.status,
            |ui| {
                install = ui
                    .add_enabled(
                        self.updates.available()
                            && !self.updates.busy()
                            && !self.updates.restarting,
                        egui::Button::new(if self.updates.has_staged() {
                            "Install update and restart"
                        } else {
                            "Check for updates"
                        }),
                    )
                    .clicked();
            },
        );
        if install {
            let postpone = self.child.is_some() || !self.flush_update_settings();
            self.updates.manual_install(postpone, ui.ctx());
        }
        if !self.updates.last_result.is_empty() {
            shell::note(ui, &self.updates.last_result);
        }
    }
    fn help(&mut self, ui: &mut egui::Ui) {
        ui.set_max_width(ui.available_width().min(shell::READING_WIDTH));
        shell::title(ui, "Help");
        shell::group(ui, "Keys in the game", |ui| {
            for (index, (what, keys)) in [
                ("Your car", &["F9"][..]),
                ("Car menu", &["F7"]),
                ("Character menu", &["F8"]),
                ("Wardrobe", &["F6"]),
                ("Pause, with all other controls", &["Esc"]),
            ]
            .into_iter()
            .enumerate()
            {
                if index > 0 {
                    shell::row_line(ui);
                }
                key_row(ui, what, keys);
            }
        });
        shell::group(ui, "Keys in SARE Client", |ui| {
            key_row(ui, "Move between buttons", &["Tab", "D-pad"]);
            shell::row_line(ui);
            key_row(ui, "Choose", &["Enter", "A"]);
            shell::row_line(ui);
            key_row(ui, "Back to Home", &["Esc", "B"]);
        });
        shell::group(ui, "Something not working?", |ui| self.diagnostics(ui));
        shell::group(ui, "About SARE", |ui| {
            self.updates_ui(ui);
            shell::row_line(ui);
            shell::setting(
                ui,
                "Open source",
                &format!(
                    "Build {} · network protocol {}",
                    sa_client::BUILD_ID,
                    sa_net::VERSION
                ),
                |ui| {
                    ui.hyperlink_to("SARE on GitHub", "https://github.com/LordM8YT/SARE");
                },
            );
            shell::row_line(ui);
            shell::note(ui, "Unofficial fan project, not affiliated with or endorsed by Rockstar Games or Take-Two Interactive. San Andreas free roam requires your own copy of the PC game; no game files are included.");
        });
    }
    fn diagnostics(&mut self, ui: &mut egui::Ui) {
        shell::note(ui, "Make a report and share it when you ask for help. Join codes, passwords and personal paths are removed, and nothing is sent unless you send it.");
        ui.add_space(4.);
        ui.horizontal_wrapped(|ui| {
            if ui.button("Make a report").clicked() {
                self.update_report();
            }
            if ui.button("Open logs folder").clicked() {
                open_folder(sa_client::config_dir().join("logs"), &mut self.message);
            }
            if !self.report.is_empty() && ui.button("Save report...").clicked() {
                if let Some(path) = rfd::FileDialog::new()
                    .set_file_name("SARE-report.txt")
                    .save_file()
                {
                    let protected = path.symlink_metadata().is_ok_and(|m| m.is_symlink())
                        || path
                            .canonicalize()
                            .ok()
                            .zip(self.config.game_dir.canonicalize().ok())
                            .is_some_and(|(p, game)| p.starts_with(game))
                        || path
                            .parent()
                            .and_then(|p| p.canonicalize().ok())
                            .zip(self.config.game_dir.canonicalize().ok())
                            .is_some_and(|(p, game)| p.starts_with(game));
                    self.message = if protected {
                        "Choose a report location outside the original installation.".into()
                    } else {
                        match std::fs::write(path, &self.report) {
                            Ok(()) => "Report saved. Nothing was sent automatically.".into(),
                            Err(e) => format!("Could not save report: {e}"),
                        }
                    };
                }
            }
        });
        if !self.report.is_empty() {
            ui.add(
                egui::TextEdit::multiline(&mut self.report)
                    .desired_rows(14)
                    .desired_width(f32::INFINITY)
                    .code_editor(),
            );
        }
        if !self.details.is_empty() {
            ui.collapsing("Errors this session", |ui| ui.label(&self.details));
        }
    }
}
/// A Help row: what it does, and the keys for it.
fn key_row(ui: &mut egui::Ui, what: &str, keys: &[&str]) {
    shell::setting(ui, what, "", |ui| {
        for key in keys.iter().rev() {
            shell::keycap(ui, key);
        }
    });
}
fn input(ui: &mut egui::Ui, value: &mut String, hint: &str) -> egui::Response {
    input_limit(ui, value, hint, 1024)
}
fn input_limit(ui: &mut egui::Ui, value: &mut String, hint: &str, limit: usize) -> egui::Response {
    ui.add(
        egui::TextEdit::singleline(value)
            .hint_text(hint)
            .desired_width(ui.available_width().min(720.))
            .margin(egui::vec2(12., 11.))
            .char_limit(limit),
    )
}
fn primary(label: &str) -> egui::Button<'_> {
    egui::Button::new(
        RichText::new(label)
            .font(shell::semibold(14.5))
            .color(BACKGROUND),
    )
    .fill(ACCENT)
    .min_size(egui::vec2(100., 38.))
}
fn surface(ui: &mut egui::Ui, content: impl FnOnce(&mut egui::Ui)) {
    shell::card(ui, content);
}
fn log_error(error: &str) {
    if cfg!(test) {
        return;
    } // Unit tests must not append to the user profile.
    sa_client::diagnostics::append_line(
        &sa_client::config_dir().join("logs").join("launcher.log"),
        error,
    );
}
/// A relay directory failure in plain words. Refused and reset connections
/// mean nothing is listening at that address, which is normal when the
/// relay is not running; it does not affect direct connect or offline play.
fn relay_error(address: &str, error: &std::io::Error) -> String {
    use std::io::ErrorKind;
    match error.kind() {
        ErrorKind::ConnectionRefused
        | ErrorKind::ConnectionReset
        | ErrorKind::ConnectionAborted => {
            format!("No relay is running at {address}, so there is no server list. Direct connect and offline play still work.")
        }
        ErrorKind::TimedOut | ErrorKind::WouldBlock => {
            format!("The relay at {address} did not answer in time (firewall or wrong address?).")
        }
        _ => format!("Cannot reach the relay directory at {address}: {error}"),
    }
}
/// Open an `https://` link in the default browser. eframe is built without
/// its link opener, so `ctx.open_url` would do nothing.
fn open_in_browser(url: &str) -> Result<(), String> {
    if !url.starts_with("https://") {
        return Err("Refused to open a link that is not https://".into());
    }
    let result = if cfg!(windows) {
        // The URL handler keeps the whole link. `explorer <url>` drops the
        // `#…` part, which Stripe Checkout needs, and `cmd /c start` would
        // treat `&` in it as a command separator.
        std::process::Command::new("rundll32.exe")
            .args(["url.dll,FileProtocolHandler", url])
            .spawn()
    } else if cfg!(target_os = "macos") {
        std::process::Command::new("open").arg(url).spawn()
    } else {
        std::process::Command::new("xdg-open").arg(url).spawn()
    };
    result
        .map(drop)
        .map_err(|e| format!("Could not open your browser: {e}. Open this link yourself: {url}"))
}
fn open_folder(path: PathBuf, message: &mut String) {
    if let Err(error) = std::fs::create_dir_all(&path) {
        *message = error.to_string();
        return;
    }
    let program = if cfg!(windows) {
        "explorer.exe"
    } else if cfg!(target_os = "macos") {
        "open"
    } else {
        "xdg-open"
    };
    if let Err(error) = std::process::Command::new(program).arg(path).spawn() {
        *message = format!("Could not open the folder: {error}");
    }
}
impl Launcher {
    fn content(&mut self, ui: &mut egui::Ui) {
        let ctx = ui.ctx().clone();
        if let Some(path) = std::env::var_os("SARE_SCREENSHOT_TO") {
            let image = ctx.input(|input| {
                input.events.iter().find_map(|event| {
                    if let egui::Event::Screenshot { image, .. } = event {
                        Some(image.clone())
                    } else {
                        None
                    }
                })
            });
            if let Some(image) = image {
                let result = save_preview(std::path::Path::new(&path), &image);
                if let Err(error) = result {
                    eprintln!("Preview failed: {error}");
                }
                ctx.send_viewport_cmd(egui::ViewportCommand::Close);
            }
            self.preview_frames = self.preview_frames.saturating_add(1);
            if self.preview_frames >= 6
                && self.worker.is_none()
                && self.browser_worker.is_none()
                && self.community_worker.is_none()
                && self.world_list_worker.is_none()
                && (self.page != Page::Resources
                    || (self.resource_tab == 0 && self.mods_inspected)
                    || self.resource_tab == 1
                    || (self.resource_tab == 2 && self.cache.is_some())
                    || self.resource_error.is_some())
                && !self.preview_requested
            {
                self.preview_requested = true;
                ctx.send_viewport_cmd(egui::ViewportCommand::Screenshot(Default::default()));
            }
            ctx.request_repaint();
        }
        self.poll();
        if let Some(url) = self.open_link.take() {
            if let Err(error) = open_in_browser(&url) {
                log_error(&error);
                if let Some((_, message)) = &mut self.market_message {
                    *message = error;
                }
            }
        }
        if let Some(image) = self.pending_artwork.take() {
            self.hero = Some(ctx.load_texture("hero", image, egui::TextureOptions::LINEAR));
        }
        let postpone_update = self.child.is_some() || !self.flush_update_settings();
        self.updates
            .poll(!self.config.disable_auto_updates, postpone_update, &ctx);
        if ctx.input(|i| i.key_pressed(egui::Key::Escape)) {
            self.page = Page::Home;
        }
        egui::Panel::bottom("footer")
            .frame(
                egui::Frame::new()
                    .fill(BACKGROUND)
                    .inner_margin(egui::Margin::symmetric(24, 4)),
            )
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(
                        RichText::new(format!("SARE {}", sa_client::VERSION))
                            .size(12.5)
                            .color(MUTED),
                    )
                    .on_hover_text(format!(
                        "Build {}. Include it when you report a problem.",
                        sa_client::BUILD_ID
                    ));
                    if self.worker.is_some() {
                        ui.separator();
                        ui.spinner();
                    }
                    if !self.message.is_empty() {
                        ui.separator();
                        let compact: String = self.message.chars().take(100).collect();
                        ui.label(RichText::new(compact).size(12.5))
                            .on_hover_text(&self.message);
                    }
                    if self.updates.busy() || self.updates.has_staged() {
                        ui.separator();
                        ui.label(RichText::new(&self.updates.status).small().color(ACCENT));
                    }
                });
            });
        // SARE Client shell: a persistent sidebar and a compact header. The
        // sidebar comes first so keyboard/controller focus starts in it.
        egui::Panel::left("sidebar")
            .exact_size(if ui.available_width() < 760. {
                176.
            } else {
                220.
            })
            .resizable(false)
            .frame(
                egui::Frame::new()
                    .fill(shell::palette::SIDEBAR)
                    .inner_margin(egui::Margin::symmetric(12, 14)),
            )
            .show(ui, |ui| {
                egui::ScrollArea::vertical()
                    .id_salt("sidebar")
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        if let Some(page) = shell::sidebar(ui, self.page) {
                            self.page = page;
                        }
                    });
            });
        egui::Panel::top("header")
            .frame(
                egui::Frame::new()
                    .fill(BACKGROUND)
                    .inner_margin(egui::Margin {
                        left: 28,
                        right: 20,
                        top: 12,
                        bottom: 8,
                    }),
            )
            .show(ui, |ui| {
                let player = self.player_name().to_owned();
                match shell::header(ui, &mut self.catalog_search, &player) {
                    Some(shell::HeaderAction::Search) => self.page = Page::Discover,
                    Some(shell::HeaderAction::Profile) => self.page = Page::Profile,
                    Some(shell::HeaderAction::Settings) => self.page = Page::Settings,
                    None => {}
                }
            });
        egui::CentralPanel::default()
            .frame(
                egui::Frame::new()
                    .fill(BACKGROUND)
                    .inner_margin(egui::Margin {
                        left: 28,
                        right: 28,
                        top: 10,
                        bottom: 0,
                    }),
            )
            .show(ui, |ui| {
                egui::ScrollArea::vertical()
                    .id_salt(("launcher-body", self.page as u8))
                    .auto_shrink([false, false])
                    .show(ui, |ui| {
                        match self.page {
                            Page::Home => self.home(ui),
                            Page::Multiplayer => self.multiplayer(ui),
                            Page::Resources => self.resources(ui),
                            Page::Settings => self.settings_ui(ui),
                            Page::Help => self.help(ui),
                            Page::Discover => self.discover(ui),
                            Page::Library => self.library(ui),
                            Page::Friends => self.friends(ui),
                            Page::Messages => self.messages(ui),
                            Page::Profile => self.profile(ui),
                            Page::Create => self.create(ui),
                            Page::Details => self.experience_page(ui),
                            Page::Creator => self.creator_page(ui),
                        }
                        ui.add_space(28.);
                    });
            });
        if self.worker.is_some()
            || self.browser_worker.is_some()
            || self.community_worker.is_some()
            || self.world_list_worker.is_some()
            || self.world_install.is_some()
            || self.friends.busy()
            || self.child.is_some()
            || self.gilrs.is_some()
            || self.updates.available()
        {
            ctx.request_repaint_after(Duration::from_millis(100));
        }
        // Wake now and then for the friends heartbeat.
        ctx.request_repaint_after(Duration::from_secs(15));
    }
}
impl eframe::App for Launcher {
    fn raw_input_hook(&mut self, _ctx: &egui::Context, raw: &mut egui::RawInput) {
        self.controller_events(raw);
    }
    fn ui(&mut self, ui: &mut egui::Ui, _frame: &mut eframe::Frame) {
        egui::Frame::new()
            .fill(BACKGROUND)
            .inner_margin(0)
            .show(ui, |ui| self.content(ui));
    }
}
fn controller_event(button: gilrs::Button, pressed: bool) -> Option<egui::Event> {
    let (key, shift) = match button {
        gilrs::Button::DPadDown | gilrs::Button::DPadRight => (egui::Key::Tab, false),
        gilrs::Button::DPadUp | gilrs::Button::DPadLeft => (egui::Key::Tab, true),
        gilrs::Button::South => (egui::Key::Enter, false),
        gilrs::Button::East => (egui::Key::Escape, false),
        _ => return None,
    };
    Some(egui::Event::Key {
        key,
        physical_key: None,
        pressed,
        repeat: false,
        modifiers: egui::Modifiers {
            shift,
            ..Default::default()
        },
    })
}
fn save_preview(path: &std::path::Path, image: &egui::ColorImage) -> anyhow::Result<()> {
    let root = std::env::var_os("SARE_CONFIG_DIR")
        .ok_or_else(|| anyhow::anyhow!("Preview requires an isolated SARE_CONFIG_DIR"))?;
    let root = PathBuf::from(root).canonicalize()?;
    anyhow::ensure!(
        path.parent()
            .and_then(|p| p.canonicalize().ok())
            .is_some_and(|p| p.starts_with(&root)),
        "Preview must stay inside the isolated profile"
    );
    let file = std::fs::OpenOptions::new()
        .write(true)
        .create_new(true)
        .open(path)?;
    let mut encoder = png::Encoder::new(file, image.size[0] as u32, image.size[1] as u32);
    encoder.set_color(png::ColorType::Rgba);
    encoder.set_depth(png::BitDepth::Eight);
    encoder.write_header()?.write_image_data(
        &image
            .pixels
            .iter()
            .flat_map(|pixel| pixel.to_array())
            .collect::<Vec<_>>(),
    )?;
    Ok(())
}
fn preview_size() -> egui::Vec2 {
    if std::env::var_os("SARE_SCREENSHOT_TO").is_some() {
        if let Ok(size) = std::env::var("SARE_PREVIEW_SIZE") {
            if let Some((w, h)) = size.split_once('x') {
                if let (Ok(w), Ok(h)) = (w.parse::<f32>(), h.parse::<f32>()) {
                    return egui::vec2(w.clamp(640., 4000.), h.clamp(480., 2200.));
                }
            }
        }
        if std::env::var_os("SARE_PREVIEW_COMPACT").is_some() {
            return egui::vec2(640., 480.);
        }
    }
    egui::vec2(1280., 720.)
}
fn saved_place(position: [f32; 3]) -> &'static str {
    let [x, y, _] = position;
    if (x - 2500.).hypot(y + 1670.) < 350. {
        "Near Grove Street"
    } else if x < -1000. && y > -1000. && y < 1600. {
        "San Fierro"
    } else if x > 800. && y > 500. {
        "Las Venturas area"
    } else if y < -500. {
        "Los Santos area"
    } else {
        "San Andreas"
    }
}
fn main() -> eframe::Result {
    if updater::helper_mode() {
        return Ok(());
    }
    local_mods::ensure_root();
    let options = eframe::NativeOptions {
        viewport: egui::ViewportBuilder::default()
            .with_inner_size(preview_size())
            .with_min_inner_size([640., 480.])
            .with_icon(egui::IconData {
                rgba: include_bytes!("../../../assets/icon-128.rgba").to_vec(),
                width: 128,
                height: 128,
            }),
        ..Default::default()
    };
    eframe::run_native(
        &format!("SARE v{} - San Andreas Rust Edition", sa_client::VERSION),
        options,
        Box::new(|cc| Ok(Box::new(Launcher::new(&cc.egui_ctx)))),
    )
}

#[cfg(test)]
mod tests {
    use super::*;
    fn wait_browser(app: &mut Launcher) {
        let start = Instant::now();
        while app.browser_worker.is_some() {
            app.poll();
            assert!(start.elapsed() < Duration::from_secs(8));
            std::thread::sleep(Duration::from_millis(10));
        }
    }
    #[test]
    fn browser_setup_errors_empty_directory_and_real_join_are_independent() {
        let context = egui::Context::default();
        let mut app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        assert!(app.config.relay.is_empty());
        assert!(!app.connection_valid());
        app.config.relay = "127.0.0.1:7778".into();
        app.code = "ABCDEF123456".into();
        assert!(app.connection_valid());
        app.code = "invalid".into();
        assert!(!app.connection_valid());
        app.code.clear();
        app.config.relay.clear();
        app.browse();
        assert!(app.browser_worker.is_none());
        assert!(app.browser_error.is_none());
        app.config.relay = "not an IP address".into();
        let previous_message = app.message.clone();
        app.browse();
        wait_browser(&mut app);
        assert!(app.browser_error.is_some());
        assert_eq!(
            app.message, previous_message,
            "Browser failure must not become a global status error"
        );
        let unavailable = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let address = unavailable.local_addr().unwrap();
        drop(unavailable);
        app.config.relay = address.to_string();
        app.browse();
        wait_browser(&mut app);
        let error = app.browser_error.clone().unwrap();
        assert!(
            error.contains(&format!("No relay is running at {address}"))
                || error.contains("Cannot reach the relay directory"),
            "{error}"
        );
        assert_eq!(app.logged_browser_error.as_deref(), Some(error.as_str()));
        let relay = sa_net::relay::Relay::start("127.0.0.1:0".parse().unwrap()).unwrap();
        app.config.relay = relay.address.to_string();
        app.browse();
        assert!(
            app.browser_error.is_none(),
            "Retry clears old errors immediately"
        );
        wait_browser(&mut app);
        assert!(app.browser_error.is_none());
        assert!(app.servers.is_empty());
        assert!(app.browser_time.is_some());
        let (_host, publication) =
            sa_net::Session::host_relay(relay.address, "Launcher test host", true).unwrap();
        let start = Instant::now();
        while publication.report().code.is_empty() {
            assert!(start.elapsed() < Duration::from_secs(8));
            std::thread::sleep(Duration::from_millis(10));
        }
        app.browse();
        wait_browser(&mut app);
        assert_eq!(app.servers.len(), 1);
        assert_eq!(app.servers[0].name, "Launcher test host");
        let guest =
            sa_net::Session::join_relay(relay.address, &app.servers[0].code, "Launcher test guest")
                .unwrap();
        let start = Instant::now();
        while !guest
            .update(sa_net::Pose::default())
            .is_some_and(|r| r.connected)
        {
            assert!(start.elapsed() < Duration::from_secs(8));
            std::thread::sleep(Duration::from_millis(10));
        }
        assert!(app.browser_error.is_none());
    }
    #[test]
    fn slow_directory_does_not_block_native_rendering_or_offline_readiness() {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let address = listener.local_addr().unwrap();
        let (accepted_tx, accepted_rx) = mpsc::channel();
        let (release_tx, release_rx) = mpsc::channel();
        let service = std::thread::spawn(move || {
            let (_socket, _) = listener.accept().unwrap();
            accepted_tx.send(()).unwrap();
            let _ = release_rx.recv_timeout(Duration::from_secs(5));
        });
        let context = egui::Context::default();
        let mut app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        app.config.relay = address.to_string();
        app.validation = Some((app.config.game_dir.clone(), Default::default()));
        let start = Instant::now();
        app.browse();
        accepted_rx.recv_timeout(Duration::from_secs(2)).unwrap();
        assert!(app.ready(), "Directory work must not disable offline play");
        app.page = Page::Multiplayer;
        let mut output = context.run_ui(
            egui::RawInput {
                screen_rect: Some(egui::Rect::from_min_size(
                    egui::Pos2::ZERO,
                    egui::vec2(1280., 720.),
                )),
                ..Default::default()
            },
            |ui| app.content(ui),
        );
        output.textures_delta.clear();
        assert!(app.browser_worker.is_some());
        assert!(
            start.elapsed() < Duration::from_secs(1),
            "UI waited for an unresponsive relay"
        );
        release_tx.send(()).unwrap();
        service.join().unwrap();
        wait_browser(&mut app);
        assert!(app.browser_error.is_some());
        assert!(app.ready());
    }
    #[test]
    fn settings_fields_have_desktop_height_and_keyboard_focus() {
        let context = egui::Context::default();
        let _app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        let mut value = "Installation path".to_owned();
        let mut output = context.run_ui(
            egui::RawInput {
                screen_rect: Some(egui::Rect::from_min_size(
                    egui::Pos2::ZERO,
                    egui::vec2(1280., 720.),
                )),
                ..Default::default()
            },
            |ui| {
                let response = input(ui, &mut value, "Path");
                assert!(
                    (40. ..=44.).contains(&response.rect.height()),
                    "Field height: {}",
                    response.rect.height()
                );
                response.request_focus();
                assert!(response.has_focus());
            },
        );
        output.textures_delta.clear();
    }
    #[test]
    fn top_navigation_is_reachable_by_keyboard_and_controller() {
        let context = egui::Context::default();
        let mut app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        let mut frame = |events| {
            let mut output = context.run_ui(
                egui::RawInput {
                    screen_rect: Some(egui::Rect::from_min_size(
                        egui::Pos2::ZERO,
                        egui::vec2(1280., 720.),
                    )),
                    events,
                    ..Default::default()
                },
                |ui| app.content(ui),
            );
            output.textures_delta.clear();
        };
        frame(vec![]);
        frame(vec![]);
        for _ in 0..2 {
            frame(vec![
                controller_event(gilrs::Button::DPadDown, true).unwrap()
            ]);
            frame(vec![
                controller_event(gilrs::Button::DPadDown, false).unwrap()
            ]);
        }
        frame(vec![controller_event(gilrs::Button::South, true).unwrap()]);
        frame(vec![controller_event(gilrs::Button::South, false).unwrap()]);
        assert!(app.page == Page::Discover);
        let mut output = context.run_ui(
            egui::RawInput {
                events: vec![controller_event(gilrs::Button::East, true).unwrap()],
                ..Default::default()
            },
            |ui| app.content(ui),
        );
        output.textures_delta.clear();
        assert!(app.page == Page::Home);
    }
    #[test]
    fn stale_installation_and_browser_results_cannot_enable_the_wrong_session() {
        let context = egui::Context::default();
        let mut app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        app.config.game_dir = "new folder".into();
        let (tx, rx) = mpsc::channel();
        app.worker = Some(rx);
        tx.send(Ok(Work::Validation(
            "old folder".into(),
            Default::default(),
        )))
        .unwrap();
        app.poll();
        assert!(app.validation.is_none());
        assert!(!app.ready());
        assert!(app.message.contains("changed"));
        let (tx, rx) = mpsc::channel();
        app.browser_worker = Some(rx);
        tx.send((
            "different relay".into(),
            Ok(vec![sa_net::relay::Listing {
                name: "Stale server".into(),
                code: "ABCDEF123456".into(),
                players: 1,
                capacity: 20,
                version: sa_net::VERSION,
            }]),
            Duration::from_millis(2),
        ))
        .unwrap();
        app.poll();
        assert!(app.servers.is_empty());
        assert!(app.browser_time.is_none());
    }
    #[test]
    fn controller_events_move_egui_focus_and_activate_once() {
        let context = egui::Context::default();
        let mut clicked = 0;
        let mut frame = |events: Vec<egui::Event>| {
            let mut output = context.run_ui(
                egui::RawInput {
                    screen_rect: Some(egui::Rect::from_min_size(
                        egui::Pos2::ZERO,
                        egui::vec2(640., 480.),
                    )),
                    events,
                    ..Default::default()
                },
                |ui| {
                    if ui.button("First").clicked() {
                        clicked += 1;
                    }
                    let _ = ui.button("Second");
                },
            );
            output.textures_delta.clear();
        };
        frame(vec![]);
        frame(vec![
            controller_event(gilrs::Button::DPadDown, true).unwrap()
        ]);
        let first = context.memory(|memory| memory.focused());
        assert!(first.is_some());
        frame(vec![controller_event(gilrs::Button::South, true).unwrap()]);
        frame(vec![controller_event(gilrs::Button::South, false).unwrap()]);
        frame(vec![
            controller_event(gilrs::Button::DPadDown, true).unwrap()
        ]);
        assert_ne!(first, context.memory(|memory| memory.focused()));
        assert_eq!(clicked, 1);
    }
    #[test]
    fn servers_can_be_joined_in_a_content_pack_without_an_installation() {
        let context = egui::Context::default();
        let mut app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        let direct = Session::Direct("127.0.0.1:7777".into());
        assert!(!app.join_ready(), "no installation, no pack");
        assert_eq!(app.join_content(&direct), None);
        let pack = PathBuf::from("content").join("sare-rp-town");
        app.packs = vec![(pack.clone(), "SARE RP Town".into())];
        app.join_pack = Some(pack.clone());
        assert!(app.join_ready());
        assert_eq!(
            app.join_content(&direct),
            Some(pack.clone().into_os_string())
        );
        assert_eq!(app.join_content(&Session::Offline), None);
        let args = sa_client::launch::Launch {
            game: PathBuf::new(),
            mods: PathBuf::from("mods"),
            cache: PathBuf::from("cache"),
            player: "Player".into(),
            session: direct.clone(),
            content: app.join_content(&direct),
        }
        .args()
        .unwrap();
        let args: Vec<String> = args
            .iter()
            .map(|a| a.to_string_lossy().into_owned())
            .collect();
        let at = |flag: &str| args.iter().position(|a| a == flag).unwrap();
        assert_eq!(args[at("--content") + 1], pack.to_string_lossy());
        assert_eq!(args[at("--join") + 1], "127.0.0.1:7777");
        assert!(!args.iter().any(|a| a == "--game-dir"));
    }
    #[test]
    fn back_returns_to_home_and_disabled_launch_cannot_spawn() {
        let context = egui::Context::default();
        let mut app = Launcher::configured(
            &context,
            LauncherConfig::default(),
            Settings::default(),
            false,
        );
        app.page = Page::Settings;
        let mut output = context.run_ui(
            egui::RawInput {
                events: vec![controller_event(gilrs::Button::East, true).unwrap()],
                ..Default::default()
            },
            |ui| app.content(ui),
        );
        output.textures_delta.clear();
        assert!(app.page == Page::Home);
        assert!(!app.ready());
        app.start(Session::Offline);
        assert!(app.child.is_none());
        // The testbed needs no installation, only a free runtime slot.
        assert!(app.testbed_ready());
        app.child = Some(
            std::process::Command::new(std::env::current_exe().unwrap())
                .arg("--list")
                .stdout(std::process::Stdio::null())
                .spawn()
                .unwrap(),
        );
        assert!(!app.testbed_ready());
        app.start_testbed();
        assert!(app.message.contains("Close the running game"));
        let _ = app.child.take().unwrap().wait();
    }
}
