//! Joining a server the easy way: one text box, one button. The player types
//! what the host gave them; SARE works out the port, the world and the game
//! files. Everything that can go wrong before the game starts is shown as a
//! [`Problem`]: what happened, what to do, and a button that does it.
use crate::{
    input, log_error, open_in_browser, primary,
    shell::{self, glyph},
    Launcher, Page, ACCENT, MUTED, SURFACE,
};
use eframe::egui::{self, RichText};
use sa_client::{launch::Session, Favorite};
use std::{io::ErrorKind, net::SocketAddr, sync::mpsc};

/// The port servers use unless the address says otherwise.
const PORT: u16 = 7777;

/// What a [`Problem`]'s button does.
#[derive(Clone, Debug, PartialEq)]
pub enum Fix {
    Retry(Favorite),
    UpdateSare,
    ChooseGame,
    Relay,
    Performance,
    Report,
}
impl Fix {
    fn label(&self) -> &'static str {
        match self {
            Fix::Retry(_) => "Try again",
            Fix::UpdateSare => "Update SARE",
            Fix::ChooseGame => "Choose game folder",
            Fix::Relay => "Enter relay address",
            Fix::Performance => "Use Performance graphics",
            Fix::Report => "Make a report",
        }
    }
}
/// Something stopped the player: shown as a dialog, never as a footer line.
#[derive(Clone, Debug, PartialEq)]
pub struct Problem {
    pub title: String,
    pub help: String,
    pub fix: Option<Fix>,
}
impl Problem {
    fn new(title: impl Into<String>, help: impl Into<String>, fix: Option<Fix>) -> Box<Self> {
        Box::new(Self {
            title: title.into(),
            help: help.into(),
            fix,
        })
    }
}
/// A server being checked before the game starts.
pub struct Joining {
    server: Favorite,
    worker: mpsc::Receiver<Result<Ready, Box<Problem>>>,
}
/// The server answered (or is an older one that cannot say anything).
struct Ready {
    session: Session,
    /// What the server calls itself, when it said so.
    name: Option<String>,
    /// Start in SARE's built-in world; the game moves to the server's own
    /// world by itself. Otherwise the San Andreas installation is opened.
    standalone: bool,
}

/// Turn what a player typed or pasted into a server. Accepts an IP address
/// or host name with or without a port, and a 12-character join code.
pub fn parse(text: &str, relay: &str) -> Result<Favorite, Box<Problem>> {
    let text = text.trim().trim_matches(['"', '\'', '`']).trim();
    let text = text.split_once("://").map_or(text, |(_, rest)| rest);
    let text = text.trim_end_matches('/');
    if text.is_empty() {
        return Err(Problem::new(
            "No address yet",
            "Type the address or join code you got from the person who runs the server.",
            None,
        ));
    }
    if text.len() == 12 && text.bytes().all(|b| b.is_ascii_hexdigit()) {
        if relay.trim().parse::<SocketAddr>().is_err() {
            return Err(Problem::new(
                "The join code needs one more thing",
                "Ask the host for the relay address that goes with the code. You only enter it once.",
                Some(Fix::Relay),
            ));
        }
        return Ok(Favorite {
            name: "Friend's game".into(),
            address: relay.trim().into(),
            relay: true,
            code: text.to_ascii_uppercase(),
        });
    }
    let address = if text.parse::<SocketAddr>().is_ok_and(|a| a.port() != 0) {
        text.to_owned()
    } else if let Ok(ip) = text.parse::<std::net::IpAddr>() {
        SocketAddr::new(ip, PORT).to_string()
    } else {
        let (host, port) = match text.rsplit_once(':') {
            Some((host, port)) => (host, port.parse().ok().filter(|p| *p != 0)),
            None => (text, Some(PORT)),
        };
        let host_ok = !host.is_empty()
            && host.len() <= 253
            && host
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || b".-_".contains(&b));
        match port.filter(|_| host_ok) {
            Some(port) => format!("{host}:{port}"),
            None => {
                return Err(Problem::new(
                    "That does not look like a server address",
                    "An address looks like 203.0.113.5 or play.example.com. A join code has 12 letters and numbers.",
                    None,
                ))
            }
        }
    };
    Ok(Favorite {
        name: address.clone(),
        address,
        relay: false,
        code: String::new(),
    })
}

/// Ask the server about itself and decide how to start, or say why not.
fn check(server: &Favorite, installed: bool) -> Result<Ready, Box<Problem>> {
    if server.relay {
        return Ok(Ready {
            session: Session::Relay {
                address: server.address.clone(),
                code: server.code.clone(),
            },
            name: None,
            standalone: !installed,
        });
    }
    let retry = || Some(Fix::Retry(server.clone()));
    let address = crate::community::resolve(&server.address).map_err(|_| {
        Problem::new(
            "There is no server with that address",
            format!(
                "SARE could not find \"{}\". Check the spelling and your internet connection.",
                server.address
            ),
            retry(),
        )
    })?;
    let ready = |name, standalone| Ready {
        session: Session::Direct(address.to_string()),
        name,
        standalone,
    };
    let info = match sa_net::query(address) {
        Ok(info) => info,
        Err(error) => {
            return match error.kind() {
                // Connected, but it does not answer questions: a server from
                // before 0.62. The game itself finds out if they fit.
                ErrorKind::InvalidData
                | ErrorKind::UnexpectedEof
                | ErrorKind::ConnectionReset
                | ErrorKind::ConnectionAborted
                | ErrorKind::BrokenPipe => Ok(ready(None, !installed)),
                ErrorKind::Other => Err(Problem::new(
                    "The server said no",
                    error.to_string(),
                    retry(),
                )),
                ErrorKind::ConnectionRefused => Err(Problem::new(
                    "The server is not running",
                    "Nothing answers at this address right now. Ask the owner to start the server, then try again.",
                    retry(),
                )),
                _ => Err(Problem::new(
                    "The server does not answer",
                    "It may be off, or closed to the internet. Check the address and your own connection. The owner must let port 7777 (TCP and UDP) through the firewall.",
                    retry(),
                )),
            };
        }
    };
    if info.version > sa_net::VERSION {
        return Err(Problem::new(
            "Your SARE is too old for this server",
            format!("Update SARE, then join {} again.", info.name),
            Some(Fix::UpdateSare),
        ));
    }
    if info.version < sa_net::VERSION {
        return Err(Problem::new(
            "This server is too old for your SARE",
            format!(
                "Only the owner of {} can fix this, by updating the server.",
                info.name
            ),
            None,
        ));
    }
    if info.content_pack.is_none() && !installed {
        return Err(Problem::new(
            "This server plays in San Andreas",
            "You need your own copy of GTA San Andreas for PC to join it. Have it? Show SARE the folder. Servers with their own SARE world need no game.",
            Some(Fix::ChooseGame),
        ));
    }
    Ok(ready(Some(info.name), info.content_pack.is_some()))
}

/// The end of a game that crashed, in plain words.
pub fn crash(log: &str) -> Box<Problem> {
    let log = log.to_ascii_lowercase();
    if ["out of memory", "outofmemory", "not enough memory"]
        .iter()
        .any(|text| log.contains(text))
    {
        Problem::new(
            "Your graphics card ran out of memory",
            "The world was too heavy for this PC. Close other games and programs, use lighter graphics, and start it again.",
            Some(Fix::Performance),
        )
    } else {
        Problem::new(
            "The game stopped unexpectedly",
            "Start it again first. If it happens again, make a report and share it when you ask for help. Your saved worlds are not touched.",
            Some(Fix::Report),
        )
    }
}

impl Launcher {
    /// Join from the address box.
    pub(super) fn join_typed(&mut self) {
        match parse(&self.address, &self.config.relay) {
            Ok(server) => self.join(server),
            Err(problem) => self.problem = Some(problem),
        }
    }
    /// Check a server in the background, then start the game on it.
    pub(super) fn join(&mut self, server: Favorite) {
        if self.joining.is_some() || !self.testbed_ready() {
            return;
        }
        self.problem = None;
        let installed = self.ready();
        let (send, worker) = mpsc::channel();
        let target = server.clone();
        std::thread::spawn(move || {
            let _ = send.send(check(&target, installed));
        });
        self.joining = Some(Joining { server, worker });
    }
    pub(super) fn poll_join(&mut self) {
        let Some(joining) = &self.joining else {
            return;
        };
        let result = match joining.worker.try_recv() {
            Ok(result) => result,
            Err(mpsc::TryRecvError::Empty) => return,
            Err(mpsc::TryRecvError::Disconnected) => Err(Problem::new(
                "The connection check stopped",
                "Try again.",
                Some(Fix::Retry(joining.server.clone())),
            )),
        };
        let mut server = self.joining.take().unwrap().server;
        match result {
            Ok(ready) => {
                // Keep a name the player or the list chose; replace a bare
                // address with what the server calls itself.
                if let Some(name) = ready.name.filter(|n| !n.trim().is_empty()) {
                    if server.name == server.address {
                        server.name = name;
                    }
                }
                let content = ready.standalone.then(|| "testbed".into());
                self.start_with(ready.session, content, Some(server));
            }
            Err(problem) => {
                log_error(&format!(
                    "Join {}: {} {}",
                    server.address, problem.title, problem.help
                ));
                self.problem = Some(problem);
            }
        }
    }
    /// The address box: the whole of joining a friend's server.
    pub(super) fn join_box(&mut self, ui: &mut egui::Ui) {
        shell::card(ui, |ui| {
            ui.label(RichText::new("Join a friend").font(shell::semibold(17.)));
            ui.label(RichText::new("Paste the server address or join code you got.").color(MUTED));
            ui.add_space(6.);
            ui.horizontal(|ui| {
                let width = (ui.available_width() - 120.).clamp(160., 520.);
                let field = ui.add(
                    egui::TextEdit::singleline(&mut self.address)
                        .hint_text("Address or join code")
                        .desired_width(width)
                        .margin(egui::vec2(12., 11.))
                        .char_limit(300),
                );
                let enter = field.lost_focus() && ui.input(|i| i.key_pressed(egui::Key::Enter));
                let clicked = ui
                    .add_enabled(self.testbed_ready(), primary("Join"))
                    .on_disabled_hover_text("Close the running game first")
                    .clicked();
                if enter || clicked {
                    self.join_typed();
                }
            });
            ui.horizontal(|ui| {
                if ui.link("More options").clicked() {
                    self.direct_open = true;
                }
            });
        });
        ui.add_space(12.);
    }
    /// "Connecting..." and problems, over every page.
    pub(super) fn join_dialogs(&mut self, ctx: &egui::Context) {
        let frame = egui::Frame::new()
            .fill(SURFACE)
            .corner_radius(12)
            .inner_margin(26);
        if let Some(joining) = &self.joining {
            let name = joining.server.name.clone();
            let modal = egui::Modal::new(egui::Id::new("joining"))
                .frame(frame)
                .show(ctx, |ui| {
                    ui.set_width(380.);
                    ui.horizontal(|ui| {
                        ui.spinner();
                        ui.label(RichText::new("Connecting...").font(shell::semibold(19.)));
                    });
                    ui.label(RichText::new(name).color(MUTED));
                    ui.add_space(10.);
                    ui.button("Cancel").clicked()
                });
            ctx.request_repaint_after(std::time::Duration::from_millis(100));
            if modal.inner || modal.should_close() {
                self.joining = None;
            }
            return;
        }
        let Some(problem) = self.problem.clone() else {
            return;
        };
        let modal = egui::Modal::new(egui::Id::new("problem"))
            .frame(frame)
            .show(ctx, |ui| {
                ui.set_width(420.);
                ui.label(shell::icon(glyph::WARNING_CIRCLE, ACCENT).size(30.));
                ui.label(RichText::new(&problem.title).font(shell::semibold(19.)));
                ui.add_space(2.);
                ui.label(&problem.help);
                ui.add_space(14.);
                ui.horizontal(|ui| {
                    let fix = problem
                        .fix
                        .as_ref()
                        .is_some_and(|fix| ui.add(primary(fix.label())).clicked());
                    let close = ui
                        .add(egui::Button::new("Close").min_size(egui::vec2(80., 38.)))
                        .clicked();
                    (fix, close)
                })
                .inner
            });
        let (fix, close) = modal.inner;
        if fix || close || modal.should_close() {
            self.problem = None;
        }
        if fix {
            if let Some(fix) = problem.fix {
                self.apply_fix(fix, ctx);
            }
        }
    }
    fn apply_fix(&mut self, fix: Fix, ctx: &egui::Context) {
        match fix {
            Fix::Retry(server) => self.join(server),
            Fix::UpdateSare => {
                self.message =
                    "Looking for a new version of SARE. It installs when it is ready.".into();
                self.update_now(ctx);
            }
            Fix::ChooseGame => self.page = Page::Settings,
            Fix::Relay => {
                self.page = Page::Multiplayer;
                self.direct_open = true;
            }
            Fix::Performance => {
                self.settings.apply_preset(0);
                self.message = match self.settings.save() {
                    Ok(()) => "Graphics set to Performance.".into(),
                    Err(error) => format!("Could not save settings: {error}"),
                };
            }
            Fix::Report => {
                self.update_report();
                self.page = Page::Help;
            }
        }
    }
    /// Update by SARE's own updater, or get the installer when this copy
    /// cannot update itself or the last try failed.
    fn update_now(&mut self, ctx: &egui::Context) {
        if self.updates.available() && !self.updates.failed {
            let postpone = self.child.is_some() || !self.flush_update_settings();
            self.updates.manual_install(postpone, ctx);
        } else {
            self.get_installer();
        }
    }
    fn get_installer(&mut self) {
        let url = if cfg!(windows) {
            "https://github.com/LordM8YT/SARE/releases/latest/download/SARE-Setup.exe"
        } else {
            "https://github.com/LordM8YT/SARE/releases/latest"
        };
        self.message = match open_in_browser(url) {
            Ok(()) => "The download opens in your browser.".into(),
            Err(error) => {
                log_error(&error);
                error
            }
        };
    }
    /// A line across the top while an update needs the player.
    pub(super) fn update_bar(&mut self, ui: &mut egui::Ui) {
        let staged = self.updates.has_staged() && !self.updates.restarting;
        // An automatic update installs by itself as soon as it can.
        let waiting = staged && (self.child.is_some() || self.config.disable_auto_updates);
        let failed = self.updates.failed;
        if !waiting && !failed {
            return;
        }
        egui::Panel::top("update-bar")
            .frame(
                egui::Frame::new()
                    .fill(shell::palette::SURFACE_HIGH)
                    .inner_margin(egui::Margin::symmetric(28, 8)),
            )
            .show(ui, |ui| {
                ui.horizontal_wrapped(|ui| {
                    ui.label(shell::icon(glyph::ARROWS_CLOCKWISE, ACCENT));
                    if failed {
                        ui.label(if cfg!(windows) {
                            "SARE could not update itself. Run the installer instead, then start SARE from the new shortcut."
                        } else {
                            "SARE could not update itself. Download the new version instead."
                        })
                        .on_hover_text(&self.updates.status);
                        if ui.button("Get the new version").clicked() {
                            self.get_installer();
                        }
                        if ui.button("Try again").clicked() {
                            self.updates.failed = false;
                            self.updates.check();
                        }
                    } else if self.child.is_some() {
                        ui.label("A new version of SARE is ready. It installs when you close the game.");
                    } else {
                        ui.label("A new version of SARE is ready.");
                        if ui.button("Update and restart").clicked() {
                            let ctx = ui.ctx().clone();
                            self.update_now(&ctx);
                        }
                    }
                });
            });
    }
    /// First start: a name and three ways to begin.
    pub(super) fn welcome(&mut self, ui: &mut egui::Ui) {
        ui.add_space(8.);
        shell::card(ui, |ui| {
            ui.add_space(6.);
            ui.label(RichText::new("Welcome to SARE").font(shell::display(28.)));
            ui.label(RichText::new("What should other players call you?").color(MUTED));
            ui.add_space(4.);
            ui.add(
                egui::TextEdit::singleline(&mut self.config.player)
                    .hint_text("Your name")
                    .desired_width(300.)
                    .margin(egui::vec2(12., 11.))
                    .char_limit(24),
            );
            ui.add_space(12.);
            ui.label(RichText::new("What do you want to do?").font(shell::semibold(17.)));
            ui.add_space(4.);
            let mut go = None;
            ui.horizontal_wrapped(|ui| {
                for (icon, label, page) in [
                    (glyph::PLAY, "Play a world", Page::Discover),
                    (glyph::USERS, "Join a friend", Page::Multiplayer),
                    (glyph::CUBE, "Build my own", Page::Create),
                ] {
                    if ui
                        .add(shell::icon_button(icon, label).min_size(egui::vec2(170., 56.)))
                        .clicked()
                    {
                        go = Some(page);
                    }
                }
            });
            ui.add_space(2.);
            if ui.link("Just look around").clicked() {
                go = Some(Page::Home);
            }
            if let Some(page) = go {
                self.config.welcomed = true;
                if let Err(error) = self.config.save() {
                    self.message = format!("Could not save your name: {error}");
                }
                self.page = page;
            }
            ui.add_space(4.);
        });
        ui.add_space(12.);
    }
    /// The rarely needed parts of joining: relay, connection test, saving.
    pub(super) fn options_dialog(&mut self, ui: &mut egui::Ui) {
        if !self.direct_open {
            return;
        }
        let ctx = ui.ctx().clone();
        let modal = egui::Modal::new(egui::Id::new("direct-connect"))
            .frame(
                egui::Frame::new()
                    .fill(SURFACE)
                    .corner_radius(10)
                    .inner_margin(24),
            )
            .show(&ctx, |ui| {
                ui.set_width(500.);
                ui.label(RichText::new("Join options").font(shell::semibold(20.)));
                ui.spacing_mut().item_spacing.y = 8.;
                ui.label("Server address or join code");
                input(ui, &mut self.address, "203.0.113.5 or 12-character code");
                ui.label("Relay address (only for join codes)");
                if input(ui, &mut self.config.relay, "From your host, like 203.0.113.5:7778")
                    .changed()
                {
                    self.servers.clear();
                    self.browser_time = None;
                    self.browser_error = None;
                }
                ui.add_space(6.);
                let mut close = false;
                let typed = parse(&self.address, &self.config.relay);
                ui.horizontal_wrapped(|ui| {
                    if ui
                        .add_enabled(self.testbed_ready(), primary("Join"))
                        .clicked()
                    {
                        close = true;
                        self.join_typed();
                    }
                    if ui
                        .add_enabled(typed.is_ok(), egui::Button::new("Save to favorites"))
                        .clicked()
                    {
                        if let Ok(server) = typed.clone() {
                            self.favorite(server);
                        }
                    }
                    let direct = typed.as_ref().ok().filter(|s| !s.relay);
                    if ui
                        .add_enabled(
                            direct.is_some() && self.connection_check.is_none(),
                            egui::Button::new("Test connection"),
                        )
                        .on_hover_text("Checks the port, the server, an encrypted join and the ping. Hosts: run it from another network to see what players see.")
                        .clicked()
                    {
                        self.start_connection_check(direct.unwrap().address.clone());
                    }
                    if ui.button("Close").clicked() {
                        close = true;
                    }
                });
                self.connection_check_results(ui);
                close
            });
        if modal.inner || modal.should_close() {
            self.direct_open = false;
            if let Err(error) = self.config.save() {
                self.message = format!("Could not save the relay address: {error}");
            } else if !self.config.relay.trim().is_empty() {
                self.browse();
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn whatever_a_player_pastes_becomes_an_address() {
        for (typed, address) in [
            ("203.0.113.5", "203.0.113.5:7777"),
            ("  203.0.113.5:7777\n", "203.0.113.5:7777"),
            ("\"203.0.113.5:30120\"", "203.0.113.5:30120"),
            ("play.example.com", "play.example.com:7777"),
            ("https://play.example.com:7000/", "play.example.com:7000"),
            ("localhost", "localhost:7777"),
            ("::1", "[::1]:7777"),
            ("[::1]:7000", "[::1]:7000"),
        ] {
            let server = parse(typed, "").unwrap();
            assert_eq!((server.address.as_str(), server.relay), (address, false));
        }
        for typed in ["", "hello there", "1.2.3.4:port", "1.2.3.4:0", ":7777"] {
            assert!(parse(typed, "").is_err(), "{typed}");
        }
    }
    #[test]
    fn a_join_code_asks_for_its_relay_once() {
        let missing = parse("abcdef123456", "").unwrap_err();
        assert_eq!(missing.fix, Some(Fix::Relay));
        let server = parse("abcdef123456", "203.0.113.5:7778").unwrap();
        assert!(server.relay);
        assert_eq!(server.code, "ABCDEF123456");
        assert_eq!(server.address, "203.0.113.5:7778");
    }
    #[test]
    fn a_closed_server_says_so_and_offers_to_try_again() {
        let port = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let server = parse(&port.local_addr().unwrap().to_string(), "").unwrap();
        drop(port);
        let problem = check(&server, false).err().unwrap();
        assert_eq!(problem.fix, Some(Fix::Retry(server)));
    }
    /// A host that gives one fixed answer to a server browser's question.
    fn answering(info: sa_net::ServerInfo) -> Favorite {
        use std::io::{Read, Write};
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let address = listener.local_addr().unwrap().to_string();
        std::thread::spawn(move || {
            let (mut socket, _) = listener.accept().unwrap();
            let mut size = [0; 4];
            socket.read_exact(&mut size).unwrap();
            let mut question = vec![0; u32::from_le_bytes(size) as usize];
            socket.read_exact(&mut question).unwrap();
            let reply = serde_json::to_vec(&serde_json::json!({ "InfoReply": info })).unwrap();
            socket
                .write_all(&(reply.len() as u32).to_le_bytes())
                .unwrap();
            socket.write_all(&reply).unwrap();
        });
        parse(&address, "").unwrap()
    }
    #[test]
    fn the_server_decides_the_world_and_what_the_player_needs() {
        let info = |version, pack: Option<&str>| sa_net::ServerInfo {
            name: "Night City".into(),
            players: 1,
            capacity: 8,
            version,
            content_pack: pack.map(Into::into),
            card: None,
        };
        let now = sa_net::VERSION;
        // Its own world: nobody needs game files or a world picker.
        for installed in [false, true] {
            let ready = check(&answering(info(now, Some("town"))), installed)
                .ok()
                .unwrap();
            assert!(ready.standalone);
            assert_eq!(ready.name.as_deref(), Some("Night City"));
        }
        // San Andreas: only with the player's own copy.
        assert!(
            !check(&answering(info(now, None)), true)
                .ok()
                .unwrap()
                .standalone
        );
        let fix = |info, installed| check(&answering(info), installed).err().unwrap().fix;
        assert_eq!(fix(info(now, None), false), Some(Fix::ChooseGame));
        assert_eq!(
            fix(info(now + 1, Some("town")), false),
            Some(Fix::UpdateSare)
        );
        assert_eq!(fix(info(now - 1, Some("town")), false), None);
    }
    #[test]
    fn a_full_graphics_card_is_recognised_in_the_log() {
        let memory = crash("wgpu error: Out of Memory");
        assert_eq!(memory.fix, Some(Fix::Performance));
        assert_eq!(crash("anything else").fix, Some(Fix::Report));
    }
}
