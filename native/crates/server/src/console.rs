//! The server console: `server.cfg`, `+command` arguments, stdin, rcon,
//! `ExecuteCommand` and player commands all run through `Console::execute`.
use crate::{
    cfg,
    script::{self, out, Shared},
};
use std::{fs, net::SocketAddr, path::PathBuf};

pub const HELP: &str = "\
exec <file>                 run a cfg file
set|sets|setr <name> <val>  set a convar (sets = shown as server info)
sv_hostname <name>          server name (1-24 characters)
sv_maxclients <1-128>       player slots
endpoint_add_tcp <ip:port>  game endpoint (also rcon over UDP)
ensure|start|stop|restart <resource>
refresh                     rescan resources/
resmon [resource]           processor time, memory and errors of scripts
profiler record <1-60>      record every script call to profiles/ (profiler stop)
sv_scriptTimeout <0-600>    seconds before a hanging script is stopped (default 10, 0 = never)
set sv_httpAllow \"<hosts>\"   web hosts scripts may reach (default all, off = none)
world_reset [instance]      reset a Build Mode world instance (all: no number)
add_ace|remove_ace <principal> <object> <allow|deny>
add_principal|remove_principal <child> <parent>
test_ace <principal> <object>, list_aces
status, clientkick <id> <reason>, cmdlist, quit [reason]
ban <id|license> [reason], unban <license>, banlist
restart_in <minutes> [reason], restart_cancel
sv_restartTimes \"00:00 12:00\"  restart at these times every day (default none)
sv_timeZone <Europe/Oslo>   zone of those times and the logs (default the computer's)
sv_logDays <0-365>          days to keep files in logs/ (default 14, 0 = no files)
sv_requireIdentity <true|false>  only signed players may join (default true)
sv_movementChecks <off|warn|enforce|kick>  catch speed hacks (default warn)
sv_reconnectGrace <0-300>   seconds to come back after a lost connection (default 30)
sv_voiceRange <0-127>       metres a voice carries in voice chat, 0 = off (default 15)
sv_queueSize <0-64>         players who may wait while full (default 16)
sv_entityLockdown <inactive|strict>  strict: clients share no traffic cars
sv_whitelist <true|false>, whitelist_add <id|license> [name], whitelist_remove <license>, whitelist_list";

/// Every command the server itself knows, for checking a cfg file.
pub const BUILTINS: [&str; 37] = [
    "exec",
    "set",
    "sets",
    "setr",
    "seta",
    "endpoint_add_tcp",
    "endpoint_add_udp",
    "ensure",
    "start",
    "stop",
    "restart",
    "refresh",
    "resmon",
    "profiler",
    "world_reset",
    "add_ace",
    "remove_ace",
    "add_principal",
    "remove_principal",
    "test_ace",
    "list_aces",
    "load_server_icon",
    "status",
    "players",
    "resources",
    "clientkick",
    "ban",
    "unban",
    "banlist",
    "restart_in",
    "restart_cancel",
    "whitelist_add",
    "whitelist_remove",
    "whitelist_list",
    "cmdlist",
    "help",
    "quit",
];
/// Settings that may be written without `set`, besides `sv_...` and `rcon_...`.
pub const BARE_CONVARS: [&str; 3] = ["steam_webapikey", "onesync", "gamename"];

pub struct Console {
    pub shared: Shared,
    pub booting: bool,
    pub boot_resources: Vec<String>,
    pub endpoints: Vec<SocketAddr>,
    pub icon: Option<PathBuf>,
    pub quit: Option<String>,
    /// The cfg files the server started with, without those they `exec`.
    pub files: Vec<PathBuf>,
    exec_depth: usize,
}
impl Console {
    pub fn new(shared: Shared) -> Self {
        Self {
            shared,
            booting: true,
            boot_resources: Vec::new(),
            endpoints: Vec::new(),
            icon: None,
            quit: None,
            files: Vec::new(),
            exec_depth: 0,
        }
    }
    fn say(&self, text: impl AsRef<str>) {
        out(&self.shared, text);
    }
    pub fn execute_line(&mut self, source: u32, line: &str) {
        for words in cfg::parse_line(line) {
            self.execute(source, words, line.trim());
        }
    }
    pub fn execute(&mut self, source: u32, words: Vec<String>, raw: &str) {
        let Some(first) = words.first() else { return };
        let command = first.to_ascii_lowercase();
        let args = &words[1..];
        if source != 0 {
            // Players may run unrestricted script commands; built-ins, convars
            // and restricted commands need `command.<name>` in the ACL.
            let restricted = self
                .shared
                .borrow()
                .commands
                .get(&command)
                .is_none_or(|c| c.restricted);
            let allowed = self.shared.borrow().acl.allowed_any(
                &crate::natives::principals(&self.shared, source),
                &format!("command.{command}"),
            );
            if restricted && !allowed {
                self.say(format!(
                    "Access denied for command {command} (player {source})"
                ));
                return;
            }
        }
        if script::run_command(&self.shared, &command, source, args, raw) {
            return;
        }
        let arg = |i: usize| args.get(i).map(String::as_str).unwrap_or("");
        match command.as_str() {
            "exec" => self.exec(arg(0)),
            "set" | "sets" | "setr" | "seta" if args.len() >= 2 => {
                if command == "sets" {
                    let mut state = self.shared.borrow_mut();
                    state.server_info.insert(args[0].clone());
                }
                script::set_convar(&self.shared, &args[0], args[1].clone(), command == "setr");
                self.convar_changed(&args[0]);
            }
            "endpoint_add_tcp" => match arg(0).parse() {
                Ok(address) if self.booting => self.endpoints.push(address),
                Ok(_) => self.say("Endpoints apply at server start; restart the server."),
                Err(_) => self.say(format!("Invalid endpoint {}", arg(0))),
            },
            // Gameplay is TCP; rcon listens on the TCP endpoint's port over UDP.
            "endpoint_add_udp" => {}
            "ensure" | "start" | "restart" | "stop" if !args.is_empty() => {
                for name in args {
                    self.resource_command(&command, name);
                }
            }
            "world_reset" => {
                let bucket = match arg(0) {
                    "" => Ok(None),
                    text => text.parse::<u32>().map(Some),
                };
                let mut state = self.shared.borrow_mut();
                let message = match (bucket, state.world.as_mut()) {
                    (Err(_), _) => format!(
                        "Usage: world_reset [instance] (an instance is a routing bucket number, {} is not)",
                        arg(0)
                    ),
                    (_, None) => "No Build Mode world is running (sets content_pack <id>).".into(),
                    (Ok(bucket), Some(game)) => match (game.reset(bucket), bucket) {
                        (0, Some(b)) => format!("World instance {b} has no state yet: nothing to reset."),
                        (0, None) => "No world instance has state yet: nothing to reset.".into(),
                        (_, Some(b)) => format!("World instance {b} reset: objects, hour and weather as the world starts."),
                        (n, None) => format!("{n} world instances with state reset: objects, hour and weather as the world starts."),
                    },
                };
                drop(state);
                self.say(message);
            }
            "resmon" => {
                let name = args.first().map(String::as_str);
                for line in crate::monitor::report(&self.shared, name) {
                    self.say(line);
                }
            }
            "profiler" => match (arg(0), arg(1).parse::<u64>()) {
                ("record", Ok(seconds)) => {
                    let message = crate::monitor::record(&self.shared, seconds);
                    self.say(message);
                }
                ("stop", _) => crate::monitor::finish_recording(&self.shared, true),
                _ => self.say(format!(
                    "Usage: profiler record <seconds 1-{}>, profiler stop",
                    crate::monitor::MAX_RECORDING
                )),
            },
            "refresh" => match script::refresh(&self.shared) {
                Ok(added) => self.say(format!("Found {added} new resources.")),
                Err(error) => self.say(format!("Refresh failed: {error:#}")),
            },
            "add_ace" | "remove_ace" if args.len() >= 2 => {
                let mut state = self.shared.borrow_mut();
                if command == "add_ace" {
                    let allow = !arg(2).eq_ignore_ascii_case("deny");
                    state.acl.add_ace(&args[0], &args[1], allow);
                } else {
                    state.acl.remove_ace(&args[0], &args[1]);
                }
            }
            "add_principal" | "remove_principal" if args.len() >= 2 => {
                let mut state = self.shared.borrow_mut();
                if command == "add_principal" {
                    state.acl.add_principal(&args[0], &args[1]);
                } else {
                    state.acl.remove_principal(&args[0], &args[1]);
                }
            }
            "test_ace" if args.len() >= 2 => {
                let allowed = self.shared.borrow().acl.allowed(&args[0], &args[1]);
                self.say(format!(
                    "{} -> {}: {}",
                    args[0],
                    args[1],
                    if allowed { "allowed" } else { "denied" }
                ));
            }
            "list_aces" => {
                let lines = self.shared.borrow().acl.describe();
                for line in lines {
                    self.say(line);
                }
            }
            "load_server_icon" => {
                self.icon = Some(PathBuf::from(arg(0)));
                self.say("Server icon recorded; the SARE browser does not show icons yet.");
            }
            "status" | "players" => self.status(),
            "resources" => {
                let lines: Vec<String> = self
                    .shared
                    .borrow()
                    .resources
                    .iter()
                    .map(|(name, r)| {
                        format!("{:9} {name}", if r.started { "started" } else { "stopped" })
                    })
                    .collect();
                for line in lines {
                    self.say(line);
                }
            }
            "clientkick" if !args.is_empty() => {
                let session = self.shared.borrow().session.clone();
                match (session, arg(0).parse::<u32>()) {
                    (Some(session), Ok(id)) => {
                        let reason = if args.len() > 1 {
                            args[1..].join(" ")
                        } else {
                            "Kicked.".into()
                        };
                        let why = format!("Kicked: {reason}");
                        self.shared.borrow_mut().leaving.insert(id, why);
                        session.drop_player(id, &reason);
                    }
                    _ => self.say("Usage: clientkick <id> <reason>"),
                }
            }
            "ban" if !args.is_empty() => {
                let reason = args[1..].join(" ");
                let message = self.ban(arg(0), "", &reason);
                self.say(message);
            }
            "unban" if args.len() == 1 => {
                let message = self.unban(arg(0));
                self.say(message);
            }
            "restart_in" if !args.is_empty() => {
                match arg(0).parse::<u64>() {
                    Ok(minutes @ 0..=1440) => {
                        let reason = if args.len() > 1 {
                            args[1..].join(" ")
                        } else {
                            "Scheduled restart".into()
                        };
                        self.shared.borrow_mut().restart = Some(script::Restart {
                            at: std::time::Instant::now()
                                + std::time::Duration::from_secs(minutes * 60),
                            reason: reason.clone(),
                            announced: Vec::new(),
                            scheduled: false,
                        });
                        self.say(format!("Server restart in {minutes} min: {reason}. Cancel with restart_cancel."));
                    }
                    _ => self.say("Usage: restart_in <minutes 0-1440> [reason]"),
                }
            }
            "restart_cancel" => {
                let had = self.shared.borrow_mut().restart.take().is_some();
                if had {
                    announce(&self.shared, "The server restart was cancelled.");
                }
                self.say(if had {
                    "Restart cancelled."
                } else {
                    "No restart is planned."
                });
            }
            "whitelist_add" if !args.is_empty() => {
                let session = self.shared.borrow().session.clone();
                let (license, name) = match arg(0).parse::<u32>() {
                    Ok(id) => {
                        let name = self
                            .shared
                            .borrow()
                            .peers
                            .iter()
                            .find(|p| p.id == id)
                            .map(|p| p.name.clone())
                            .unwrap_or_default();
                        (
                            session.and_then(|s| s.identity(id)).unwrap_or_default(),
                            name,
                        )
                    }
                    Err(_) => (arg(0).to_string(), args[1..].join(" ")),
                };
                let added = self.shared.borrow_mut().whitelist.add(&license, &name, "");
                match added {
                    Ok(license) => {
                        crate::apply_whitelist(&self.shared);
                        self.say(format!("Whitelisted license:{license}."));
                    }
                    Err(error) => self.say(format!(
                        "{error} Usage: whitelist_add <player id | license:...> [name]"
                    )),
                }
            }
            "whitelist_remove" if args.len() == 1 => {
                let removed = self.shared.borrow_mut().whitelist.remove(arg(0));
                crate::apply_whitelist(&self.shared);
                self.say(match removed {
                    Ok(true) => "Removed from the whitelist.".to_string(),
                    Ok(false) => "That license is not on the whitelist.".to_string(),
                    Err(error) => error,
                });
            }
            "whitelist_list" => {
                let lines: Vec<String> = self
                    .shared
                    .borrow()
                    .whitelist
                    .entries
                    .iter()
                    .map(|(license, entry)| format!("license:{license}  {}", entry.name))
                    .collect();
                if lines.is_empty() {
                    self.say("The whitelist is empty.");
                }
                for line in lines {
                    self.say(line);
                }
            }
            "banlist" => {
                let lines: Vec<String> = self
                    .shared
                    .borrow()
                    .bans
                    .entries
                    .iter()
                    .map(|(license, ban)| {
                        format!("license:{license}  {}  {}", ban.name, ban.reason)
                    })
                    .collect();
                if lines.is_empty() {
                    self.say("No banned players.");
                }
                for line in lines {
                    self.say(line);
                }
            }
            "cmdlist" | "help" => {
                self.say(HELP);
                let commands: Vec<String> = self.shared.borrow().commands.keys().cloned().collect();
                if !commands.is_empty() {
                    self.say(format!("Script commands: {}", commands.join(", ")));
                }
            }
            "quit" => {
                self.quit = Some(if args.is_empty() {
                    "Server shutting down.".into()
                } else {
                    args.join(" ")
                });
            }
            _ if args.len() == 1 && self.is_convar(&command) => {
                self.shared
                    .borrow_mut()
                    .convars
                    .insert(first.clone(), args[0].clone());
                self.convar_changed(first);
            }
            _ if args.is_empty() && self.shared.borrow().convars.contains_key(first.as_str()) => {
                let value = self.shared.borrow().convars[first.as_str()].clone();
                self.say(if cfg::is_secret(first) {
                    format!("\"{first}\" is set (hidden)")
                } else {
                    format!("\"{first}\" is \"{value}\"")
                });
            }
            _ => self.say(format!("No such command {first}.")),
        }
    }
    fn is_convar(&self, name: &str) -> bool {
        name.starts_with("sv_")
            || name.starts_with("rcon_")
            || BARE_CONVARS.contains(&name)
            || self.shared.borrow().convars.contains_key(name)
    }
    /// `ban <player id | license> [reason]`: saves the ban and drops the
    /// player if they are online.
    pub fn ban(&self, target: &str, name: &str, reason: &str) -> String {
        let session = self.shared.borrow().session.clone();
        let online = target.parse::<u32>().ok();
        let (license, name, id) = match online {
            Some(id) => {
                let license = session.as_ref().and_then(|s| s.identity(id));
                let Some(license) = license else {
                    return format!("Player {id} is not online or has no license.");
                };
                let name = self
                    .shared
                    .borrow()
                    .peers
                    .iter()
                    .find(|p| p.id == id)
                    .map(|p| p.name.clone())
                    .unwrap_or_default();
                (license, name, Some(id))
            }
            None => (target.to_string(), name.to_string(), None),
        };
        let added = self.shared.borrow_mut().bans.add(&license, &name, reason);
        let license = match added {
            Ok(license) => license,
            Err(error) => return format!("{error} Usage: ban <player id | license:...> [reason]"),
        };
        let bans = self.shared.borrow().bans.for_session();
        if let Some(session) = &session {
            session.set_bans(bans);
            // Drop every connection signed with that license.
            let peers: Vec<u32> = self.shared.borrow().peers.iter().map(|p| p.id).collect();
            for peer in peers.into_iter().chain(id) {
                if session.identity(peer).as_deref() == Some(license.as_str()) {
                    let text = if reason.is_empty() {
                        "You are banned from this server.".to_string()
                    } else {
                        format!("You are banned from this server: {reason}")
                    };
                    let why = format!("Banned: {reason}");
                    self.shared.borrow_mut().leaving.insert(peer, why);
                    session.drop_player(peer, &text);
                }
            }
        }
        format!("Banned license:{license}.")
    }
    fn unban(&self, license: &str) -> String {
        let removed = self.shared.borrow_mut().bans.remove(license);
        match removed {
            Ok(true) => {
                let bans = self.shared.borrow().bans.for_session();
                if let Some(session) = &self.shared.borrow().session {
                    session.set_bans(bans);
                }
                "Unbanned.".into()
            }
            Ok(false) => "That license is not banned. Usage: unban <license:...>".into(),
            Err(error) => error,
        }
    }
    fn convar_changed(&self, name: &str) {
        if ["sv_restartTimes", "sv_timeZone"]
            .iter()
            .any(|c| name.eq_ignore_ascii_case(c))
        {
            crate::schedule::changed(&self.shared);
        }
        if name.eq_ignore_ascii_case("sv_whitelist") {
            crate::apply_whitelist(&self.shared);
        }
        if crate::CARD_CONVARS
            .iter()
            .any(|c| name.eq_ignore_ascii_case(c))
        {
            let session = self.shared.borrow().session.clone();
            if let Some(session) = session {
                crate::apply_card(&self.shared, &session);
            }
        }
        if name.eq_ignore_ascii_case("sv_entityLockdown") {
            let on = crate::entity_lockdown(&self.shared);
            if let Some(session) = &self.shared.borrow().session {
                session.set_entity_lockdown(on);
            }
        }
        if name.eq_ignore_ascii_case("sv_queueSize") {
            let size = crate::queue_size(&self.shared);
            if let Some(session) = &self.shared.borrow().session {
                session.set_join_queue(size);
            }
        }
        if name.eq_ignore_ascii_case("sv_movementChecks") {
            let mode = crate::movement_mode(&self.shared);
            if let Some(session) = &self.shared.borrow().session {
                session.set_movement_checks(mode != "off");
                session.set_movement_enforced(mode == "enforce");
            }
        }
        if name.eq_ignore_ascii_case("sv_reconnectGrace") {
            let seconds = crate::reconnect_grace(&self.shared);
            if let Some(session) = &self.shared.borrow().session {
                session.set_reconnect_grace(seconds);
            }
        }
        if name.eq_ignore_ascii_case("sv_voiceRange") {
            let range = crate::voice_range(&self.shared);
            if let Some(session) = &self.shared.borrow().session {
                session.set_voice_range(range);
            }
        }
        if name.eq_ignore_ascii_case("sv_requireIdentity") {
            let required = crate::require_identity(&self.shared);
            if let Some(session) = &self.shared.borrow().session {
                session.set_require_identity(required);
            }
        }
        if name.eq_ignore_ascii_case("sv_maxclients") {
            let state = self.shared.borrow();
            let value = state.convar(name).and_then(|v| v.parse::<usize>().ok());
            match value {
                Some(n @ 1..=sa_net::MAX_PLAYERS) => {
                    if let Some(session) = &state.session {
                        session.set_max_clients(n);
                    }
                }
                _ => {
                    if let Some(session) = &state.session {
                        session.set_max_clients(sa_net::DEFAULT_MAX_CLIENTS);
                    }
                    drop(state);
                    self.say(format!(
                        "sv_maxclients must be 1-{}; using {}",
                        sa_net::MAX_PLAYERS,
                        sa_net::DEFAULT_MAX_CLIENTS
                    ));
                }
            }
        }
    }
    fn exec(&mut self, file: &str) {
        if self.exec_depth >= 8 {
            self.say("exec nesting too deep");
            return;
        }
        let text = match fs::metadata(file) {
            Ok(m) if m.len() > 256 * 1024 => {
                self.say(format!("{file} exceeds 256 KiB"));
                return;
            }
            Ok(_) => fs::read_to_string(file),
            Err(e) => Err(e),
        };
        match text {
            Ok(text) => {
                if self.booting && self.exec_depth == 0 {
                    self.files.push(file.into());
                }
                self.exec_depth += 1;
                for line in cfg::lines(&text) {
                    self.execute_line(0, &line);
                }
                self.exec_depth -= 1;
            }
            Err(error) => self.say(format!("Could not execute {file}: {error}")),
        }
    }
    fn resource_command(&mut self, command: &str, name: &str) {
        if script::is_category(name) && !self.booting {
            for member in script::category_members(&self.shared, name) {
                self.resource_command(command, &member);
            }
            return;
        }
        if self.booting {
            match command {
                "ensure" | "start" | "restart" => {
                    if !self.boot_resources.iter().any(|r| r == name) {
                        self.boot_resources.push(name.into());
                    }
                }
                _ => self.boot_resources.retain(|r| r != name),
            }
            return;
        }
        // `ensure sarebox` finds the resource that provides it.
        let resolved = script::resolve(&self.shared, name);
        let name = resolved.as_deref().unwrap_or(name);
        let started = self
            .shared
            .borrow()
            .resources
            .get(name)
            .is_some_and(|r| r.started);
        let result = match command {
            "stop" => script::stop(&self.shared, name),
            "start" if started => Ok(()),
            "start" => script::start(&self.shared, name),
            "restart" if !started => Err(anyhow::anyhow!("{name} is not started")),
            // Dependents stop with it and start again after it.
            _ if started => script::stop_tree(&self.shared, name).and_then(|dependents| {
                script::start(&self.shared, name)?;
                for dependent in dependents.iter().rev() {
                    if let Err(error) = script::start(&self.shared, dependent) {
                        self.say(format!("Couldn't start {dependent} again: {error:#}"));
                    }
                }
                Ok(())
            }),
            _ => script::start(&self.shared, name),
        };
        if let Err(error) = result {
            self.say(format!("Couldn't {command} resource {name}: {error:#}"));
        }
    }
    fn status(&self) {
        let state = self.shared.borrow();
        let hostname = state.convar("sv_hostname").unwrap_or("").to_string();
        let max = state
            .session
            .as_ref()
            .map_or(sa_net::DEFAULT_MAX_CLIENTS, |s| s.max_clients());
        let mut lines = vec![
            format!("hostname: {hostname}"),
            format!("players:  {}/{max}", state.peers.len()),
            format!(
                "gametype: {}  map: {}",
                state.convar("gametype").unwrap_or("-"),
                state.convar("mapname").unwrap_or("-")
            ),
            "id   name                      bucket  position".into(),
        ];
        for peer in &state.peers {
            let [x, y, z] = crate::natives::world_position(&peer.pose);
            let bucket = state
                .session
                .as_ref()
                .map_or(0, |s| s.routing_bucket(peer.id));
            lines.push(format!(
                "{:<4} {:<25} {bucket:<7} {x:.0}, {y:.0}, {z:.0}",
                peer.id, peer.name
            ));
        }
        drop(state);
        for line in lines {
            self.say(line);
        }
    }
}

/// A red server message in every player's chat.
pub fn announce(shared: &Shared, text: &str) {
    let session = shared.borrow().session.clone();
    if let Some(session) = session {
        let payload = serde_json::json!([{ "color": [255, 80, 80], "multiline": true, "args": ["Server", text] }]);
        let _ = session.trigger(None, "chat:addMessage", &payload.to_string());
    }
}
/// Warns players before a planned restart; returns its reason once due.
/// Scripts hear it too, under the name that FiveM's already listen to: Qbox
/// saves the cars that stand around when 60 seconds are left.
pub fn restart_due(shared: &Shared) -> Option<String> {
    const MARKS: [u64; 8] = [1800, 900, 600, 300, 120, 60, 30, 10];
    let (left, reason, mark) = {
        let mut state = shared.borrow_mut();
        let restart = state.restart.as_mut()?;
        let left = restart
            .at
            .saturating_duration_since(std::time::Instant::now());
        // Rounded up, so that it does not happen a moment too early.
        let left = left.as_secs() + u64::from(left.subsec_nanos() > 0);
        if left == 0 {
            let reason = restart.reason.clone();
            state.restart = None;
            return Some(reason);
        }
        // The closest mark not yet passed, announced once.
        let mark = MARKS
            .iter()
            .rev()
            .copied()
            .find(|m| left <= *m)
            .filter(|m| !restart.announced.contains(m));
        if let Some(mark) = mark {
            // Skip the larger marks already passed too.
            restart
                .announced
                .extend(MARKS.iter().filter(|m| **m >= mark));
        }
        (left, restart.reason.clone(), mark)
    };
    if let Some(mark) = mark {
        let when = match left {
            0..60 => format!("{left} seconds"),
            60 => "1 minute".into(),
            _ => format!("{} minutes", left.div_ceil(60)),
        };
        let text = format!("Server restart in {when}: {reason}");
        announce(shared, &text);
        let event = serde_json::json!({ "secondsRemaining": mark, "translatedMessage": text });
        script::dispatch(
            shared,
            "txAdmin:events:scheduledRestart",
            0,
            &[event],
            false,
        );
        out(shared, format!("Restart in {when}."));
    }
    None
}
