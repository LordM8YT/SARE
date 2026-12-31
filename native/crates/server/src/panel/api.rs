//! The panel's calls that need the game server, on the main thread.
//!
//! Changes go through the console's own commands wherever there is one,
//! which keeps one set of rules for the console, rcon and the panel. The
//! words of a command are passed on separately, never as a line, so nothing
//! a visitor types can become a second command.
use super::{
    config::{self, Config, Kind, SETTINGS},
    done,
    history::History,
    refuse, text, Answer, Call, Reply, Who,
};
use crate::{
    cfg,
    console::Console,
    manifest, monitor,
    script::{self, out, Level, Shared},
};
use serde_json::{json, Value as Json};
use std::{collections::HashMap, path::Path, time::Instant};

/// The permission a call needs, `Some(None)` for every signed-in visitor,
/// `None` when there is no such call.
fn needs(method: &str, path: &str, body: &Json) -> Option<Option<&'static str>> {
    Some(match (method, path) {
        ("GET", "/api/status" | "/api/history" | "/api/resources" | "/api/resource") => None,
        ("GET", "/api/player" | "/api/moderation") => Some("players"),
        ("GET", "/api/console") => Some("log"),
        ("GET", "/api/settings") => Some("settings"),
        ("GET", "/api/bans") => Some("bans"),
        ("GET", "/api/whitelist") => Some("whitelist"),
        ("GET", "/api/startup" | "/api/staff" | "/api/files" | "/api/file") => Some("files"),
        ("POST", "/api/player") if text(body, "action") == "ban" => Some("bans"),
        ("POST", "/api/player" | "/api/report") => Some("players"),
        ("POST", "/api/bans") => Some("bans"),
        ("POST", "/api/whitelist") => Some("whitelist"),
        ("POST", "/api/announce") => Some("announce"),
        ("POST", "/api/power") => Some("power"),
        ("POST", "/api/resource") => Some("resources"),
        ("POST", "/api/command") => Some("console"),
        ("POST", "/api/settings") => Some("settings"),
        ("POST", "/api/startup" | "/api/staff" | "/api/file" | "/api/check") => Some("files"),
        _ => return None,
    })
}

pub(super) fn answer(console: &mut Console, history: &History, call: &Call) -> Reply {
    let mut audit = None;
    let answer = match needs(&call.method, &call.path, &call.body) {
        None => refuse(404, "Not found."),
        Some(Some(permission)) if !call.who.can(permission) => {
            if call.method == "POST" {
                audit = Some(call.path.clone());
            }
            refuse(403, "You may not do that. Ask the owner of the server.")
        }
        Some(_) => {
            let mut api = Api {
                shared: console.shared.clone(),
                console,
                who: &call.who,
                body: &call.body,
                audit: None,
            };
            let answer = if call.method == "GET" {
                api.look(history, &call.path, &call.query)
            } else {
                api.act(&call.path)
            };
            audit = api.audit;
            answer
        }
    };
    Reply { answer, audit }
}

struct Api<'a> {
    shared: Shared,
    console: &'a mut Console,
    who: &'a Who,
    body: &'a Json,
    audit: Option<String>,
}
/// One value of a query string. Values are resource and file names.
pub(super) fn query<'a>(query: &'a str, key: &str) -> Option<std::borrow::Cow<'a, str>> {
    let value = query
        .split('&')
        .find_map(|kv| kv.strip_prefix(key)?.strip_prefix('='))?;
    if !value.contains('%') {
        return Some(value.into());
    }
    let mut bytes = Vec::new();
    let mut rest = value.as_bytes();
    while let Some((&byte, tail)) = rest.split_first() {
        let hex = tail.get(..2).and_then(|h| std::str::from_utf8(h).ok());
        match hex.and_then(|h| u8::from_str_radix(h, 16).ok()) {
            Some(decoded) if byte == b'%' => {
                bytes.push(decoded);
                rest = &tail[2..];
            }
            _ => {
                bytes.push(byte);
                rest = tail;
            }
        }
    }
    String::from_utf8(bytes).ok().map(Into::into)
}
/// One line of plain text for a command or a file.
fn clean(value: &str, most: usize) -> String {
    let line: String = value
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .take(most)
        .collect();
    line.trim().into()
}
fn level(level: Level) -> &'static str {
    match level {
        Level::Info => "info",
        Level::Warning => "warning",
        Level::Error => "error",
    }
}
fn entries(list: &crate::bans::BanList) -> Vec<Json> {
    list.entries
        .iter()
        .map(|(license, e)| json!({ "license": license, "name": e.name, "reason": e.reason, "at": e.at }))
        .collect()
}

impl Api<'_> {
    fn field(&self, key: &str, most: usize) -> String {
        clean(text(self.body, key), most)
    }
    /// Runs one command as the console and returns what it printed.
    fn run(&mut self, words: &[&str]) -> String {
        self.captured(|console| {
            let words: Vec<String> = words.iter().map(|w| w.to_string()).collect();
            let raw = words.join(" ");
            console.execute(0, words, &raw);
        })
    }
    fn captured(&mut self, run: impl FnOnce(&mut Console)) -> String {
        {
            let mut state = self.shared.borrow_mut();
            state.capture = Some(String::new());
            // For the moderation resource's own log.
            state
                .convars
                .insert("sare_actor".into(), format!("{} (panel)", self.who.name));
        }
        run(self.console);
        let mut state = self.shared.borrow_mut();
        state.convars.remove("sare_actor");
        state.capture.take().unwrap_or_default().trim().to_string()
    }
    fn config(&self) -> Config {
        Config::new(&self.shared.borrow().resources_dir, &self.console.files)
    }
    /// Whether a cfg file may start this.
    fn known(&self) -> impl Fn(&str) -> bool {
        let shared = self.shared.clone();
        move |name| {
            if script::is_category(name) {
                !script::category_members(&shared, name).is_empty()
            } else {
                script::resolve(&shared, name).is_some()
            }
        }
    }
    fn player_name(&self, id: u32) -> Option<String> {
        let state = self.shared.borrow();
        let peer = state.peers.iter().find(|p| p.id == id)?;
        Some(peer.name.clone())
    }

    // ---- Looking ---------------------------------------------------------

    fn look(&mut self, history: &History, path: &str, q: &str) -> Answer {
        let answer = match path {
            "/api/status" => self.status(history),
            "/api/history" => {
                let hours = query(q, "hours").and_then(|v| v.parse().ok());
                let mut report = history.report(hours.unwrap_or(24));
                if !self.sees_licenses() {
                    for event in report["events"].as_array_mut().into_iter().flatten() {
                        event.as_object_mut().map(|e| e.remove("license"));
                    }
                }
                report
            }
            "/api/console" => {
                let after = query(q, "after").and_then(|v| v.parse().ok()).unwrap_or(0);
                self.lines(|line| line.seq > after)
            }
            "/api/player" => {
                let id = query(q, "id").and_then(|v| v.parse().ok()).unwrap_or(0);
                match self.player(id) {
                    Some(player) => player,
                    None => return refuse(404, "That player has left."),
                }
            }
            "/api/moderation" => self.moderation(),
            "/api/bans" => json!({ "entries": entries(&self.shared.borrow().bans) }),
            "/api/whitelist" => {
                let state = self.shared.borrow();
                let on = state
                    .convar("sv_whitelist")
                    .is_some_and(|v| ["true", "on", "yes", "1"].contains(&v));
                json!({ "on": on, "entries": entries(&state.whitelist) })
            }
            "/api/resources" => self.resources(),
            "/api/resource" => match self.resource(&query(q, "name").unwrap_or_default()) {
                Some(resource) => resource,
                None => return refuse(404, "There is no such resource."),
            },
            "/api/settings" => self.settings(),
            "/api/startup" => {
                let items = self.config().startup();
                let known = self.known();
                let items: Vec<Json> = items
                    .iter()
                    .map(|i| {
                        let found = i.name.split(' ').all(&known);
                        json!({ "name": i.name, "file": i.file, "found": found })
                    })
                    .collect();
                json!({ "items": items })
            }
            "/api/staff" => self.staff(),
            "/api/files" => json!({ "files": self.config().files() }),
            "/api/file" => {
                let name = query(q, "name").unwrap_or_default();
                match self.config().read(Path::new(&*name)) {
                    Ok(text) => {
                        // Saving compares with what is on disk now.
                        let version = config::version(&text);
                        json!({ "name": name, "text": text, "version": version })
                    }
                    Err(error) => return refuse(404, error),
                }
            }
            _ => return refuse(404, "Not found."),
        };
        (200, answer)
    }
    fn sees_licenses(&self) -> bool {
        ["players", "bans", "whitelist"]
            .iter()
            .any(|p| self.who.can(p))
    }
    fn lines(&self, wanted: impl Fn(&script::Line) -> bool) -> Json {
        let state = self.shared.borrow();
        let lines: Vec<Json> = state
            .console_log
            .iter()
            .filter(|l| wanted(l))
            .map(|l| json!([l.seq, l.at, level(l.level), l.resource, l.text]))
            .collect();
        json!({ "lines": lines, "next": state.console_seq })
    }
    /// What every page shows and the dashboard needs, asked for every few
    /// seconds.
    fn status(&self, history: &History) -> Json {
        let usage = monitor::usage(&self.shared);
        let supervised = std::env::var_os(crate::update::SUPERVISED).is_some();
        let state = self.shared.borrow();
        let session = state.session.as_ref();
        let licenses = self.sees_licenses();
        let players: Vec<Json> = state
            .peers
            .iter()
            .map(|p| {
                let joined = state.joined.get(&p.id);
                let link = session.and_then(|s| s.link_quality(p.id));
                json!({
                    "id": p.id,
                    "name": p.name,
                    "license": joined.and_then(|(l, _)| l.clone()).filter(|_| licenses),
                    "seconds": joined.map_or(0, |(_, at)| at.elapsed().as_secs()),
                    "ping": link.map(|l| l.ping),
                    "loss": link.map(|l| l.loss),
                    "connected": link.is_none_or(|l| l.connected),
                })
            })
            .collect();
        let count = |wanted: Level| {
            let lines = state.console_log.iter();
            lines.filter(|l| l.level == wanted).count()
        };
        let started = state.resources.values().filter(|r| r.started).count();
        let costly: Vec<Json> = usage
            .iter()
            .take(5)
            .map(|u| json!({ "name": u.resource, "cpu": u.cpu, "memory": u.memory }))
            .collect();
        json!({
            "hostname": state.convar("sv_hostname").unwrap_or("SARE server"),
            "version": env!("CARGO_PKG_VERSION"),
            "build": env!("SARE_BUILD_ID"),
            "address": session.map(|s| s.address.to_string()),
            "invite": {
                "home": state.reach.home,
                "hidden": state.reach.hidden,
                "port": state.reach.port,
                "internet": state.reach.internet.lock().unwrap().as_ref()
                    .map(|(address, open)| json!({ "address": address, "open": open })),
            },
            "udp": session.is_some_and(|s| s.has_udp()),
            "max_players": session.map_or(0, |s| s.max_clients()),
            "uptime": state.started.elapsed().as_secs(),
            "supervised": supervised,
            "players": players,
            "live": history.live,
            "resources": {
                "all": state.resources.len(),
                "started": started,
                "failed": self.failures(&state).len(),
                "script_errors": usage.iter().map(|u| u.errors).sum::<u64>(),
                "costly": costly,
            },
            "log": { "errors": count(Level::Error), "warnings": count(Level::Warning) },
            "next_restart": supervised
                .then(|| crate::schedule::upcoming(&state))
                .flatten()
                .map(|at| at.as_second()),
            "restart": state.restart.as_ref().map(|r| json!({
                "seconds": r.at.saturating_duration_since(Instant::now()).as_secs(),
                "reason": r.reason,
            })),
        })
    }
    /// Resources that did not start as they should. Names that do not exist
    /// count when server.cfg asks for them.
    fn failures(&self, state: &script::State) -> HashMap<String, String> {
        state
            .start_errors
            .iter()
            .filter(|(name, _)| {
                state.resources.contains_key(*name) || self.console.boot_resources.contains(name)
            })
            .map(|(name, error)| (name.clone(), error.clone()))
            .collect()
    }
    fn player(&self, id: u32) -> Option<Json> {
        let state = self.shared.borrow();
        let peer = state.peers.iter().find(|p| p.id == id)?;
        let session = state.session.as_ref();
        let link = session.and_then(|s| s.link_quality(id));
        let joined = state.joined.get(&id);
        let license = joined.and_then(|(l, _)| l.clone());
        let position = crate::natives::world_position(&peer.pose);
        let mut json = json!({
            "id": id,
            "name": peer.name,
            "license": license,
            "seconds": joined.map_or(0, |(_, at)| at.elapsed().as_secs()),
            "position": position.map(|v| v.round()),
            "instance": session.map_or(0, |s| s.routing_bucket(id)),
            "link": link.map(|l| json!({
                "ping": l.ping, "loss": l.loss, "udp": l.udp, "connected": l.connected,
            })),
        });
        drop(state);
        // The moderation resource and the ACL use the full identifiers.
        let identifiers = crate::natives::identifiers(&self.shared, id);
        let key = license.map_or(format!("sare:{id}"), |l| format!("license:{l}"));
        json["warnings"] = self.kept(&format!("warns:{key}"));
        json["mute"] = self.kept(&format!("mute:{key}"));
        let principals = crate::natives::principals(&self.shared, id);
        let state = self.shared.borrow();
        let groups: Vec<&str> = principals
            .iter()
            .flat_map(|p| state.acl.parents(p))
            .collect();
        json["groups"] = json!(groups);
        json["identifiers"] = json!(identifiers);
        Some(json)
    }
    /// A value of the moderation resource's storage.
    fn kept(&self, key: &str) -> Json {
        let mut state = self.shared.borrow_mut();
        let value = state.kvp.get("moderation", key);
        value
            .and_then(|v| serde_json::from_str(v.as_str()?).ok())
            .unwrap_or(Json::Null)
    }
    fn moderation(&self) -> Json {
        let running = self.shared.borrow().commands.contains_key("warn");
        json!({ "running": running, "reports": self.kept("reports"), "log": self.kept("log") })
    }
    fn resources(&self) -> Json {
        let usage: HashMap<String, monitor::Usage> = monitor::usage(&self.shared)
            .into_iter()
            .map(|u| (u.resource.clone(), u))
            .collect();
        let state = self.shared.borrow();
        let failures = self.failures(&state);
        let mut list: Vec<Json> = state
            .resources
            .iter()
            .map(|(name, r)| {
                let folder = r.path.strip_prefix(&state.resources_dir).ok();
                let category = folder
                    .and_then(Path::parent)
                    .map(|p| p.to_string_lossy().replace('\\', "/"));
                let u = usage.get(name);
                json!({
                    "name": name,
                    "category": category.unwrap_or_default(),
                    "started": r.started,
                    "problem": failures.get(name),
                    "cpu": u.map(|u| u.cpu),
                    "calls": u.map(|u| u.calls_per_second),
                    "memory": u.map(|u| u.memory),
                    "longest_ms": u.map(|u| u.longest_ms),
                    "longest_cause": u.map(|u| u.longest_cause.as_str()),
                    "errors": u.map(|u| u.errors),
                })
            })
            .collect();
        let missing = failures
            .iter()
            .filter(|(name, _)| !state.resources.contains_key(*name));
        list.extend(missing.map(|(name, error)| {
            json!({ "name": name, "category": "", "missing": true, "started": false, "problem": error })
        }));
        json!({ "resources": list })
    }
    fn resource(&self, name: &str) -> Option<Json> {
        let (path, started, problem) = {
            let state = self.shared.borrow();
            let resource = state.resources.get(name)?;
            (
                resource.path.clone(),
                resource.started,
                state.start_errors.get(name).cloned(),
            )
        };
        let mut problems: Vec<String> = problem.into_iter().collect();
        let manifest = manifest::read(&path).unwrap_or_else(|error| {
            problems.push(format!("Its manifest cannot be read: {error:#}"));
            Default::default()
        });
        let mut dependencies = Vec::new();
        for dependency in manifest.values("dependency") {
            let state = match dependency.strip_prefix('/') {
                Some(constraint) => match script::check_constraint(name, constraint) {
                    Ok(()) => "fine",
                    Err(error) => {
                        problems.push(error.to_string());
                        "incompatible"
                    }
                },
                None => match script::resolve(&self.shared, dependency) {
                    None => {
                        // The failed start says so already.
                        if problems.is_empty() {
                            problems
                                .push(format!("It needs {dependency}, which is not installed."));
                        }
                        "missing"
                    }
                    Some(found) => {
                        let state = self.shared.borrow();
                        if state.resources[&found].started {
                            "started"
                        } else {
                            "stopped"
                        }
                    }
                },
            };
            dependencies.push(json!({ "name": dependency, "state": state }));
        }
        problems.dedup();
        let first = |key: &str| manifest.values(key).next().map(str::to_string);
        let causes = if started {
            monitor::report(&self.shared, Some(name))
        } else {
            Vec::new()
        };
        let kinds = ["shared_script", "server_script", "client_script"];
        let scripts = kinds.map(|kind| manifest.values(kind).count());
        let mut json = json!({
            "name": name,
            "started": started,
            "version": first("version"),
            "author": first("author"),
            "description": first("description"),
            "native_assets": manifest.native_assets,
            "scripts": scripts,
            "dependencies": dependencies,
            "dependents": script::dependents(&self.shared, name),
            "problems": problems,
            "usage": causes,
        });
        // Its lines are part of the live console.
        if self.who.can("log") {
            json["lines"] =
                self.lines(|line| line.resource.as_deref() == Some(name))["lines"].take();
        }
        Some(json)
    }
    fn settings(&self) -> Json {
        let state = self.shared.borrow();
        let list: Vec<Json> = SETTINGS
            .iter()
            .map(|s| {
                let kind = match s.kind {
                    Kind::Text(most) => json!({ "text": most }),
                    Kind::Number(low, high) => json!({ "number": [low, high] }),
                    Kind::Switch => json!("switch"),
                    Kind::Choice(options) => json!({ "choice": options }),
                };
                let value = state.convar(s.name).unwrap_or(s.default);
                // Shown the way it is saved: `1` and `on` are `true`.
                let value = s.check(value).unwrap_or_else(|_| value.into());
                json!({
                    "name": s.name, "group": s.group, "label": s.label, "help": s.help,
                    "kind": kind, "value": value, "default": s.default, "restart": s.restart,
                })
            })
            .collect();
        json!({ "settings": list })
    }
    fn staff(&self) -> Json {
        let state = self.shared.borrow();
        let members: Vec<Json> = state
            .acl
            .members()
            .map(|(child, parent)| {
                // Known names: online now, or in the whitelist.
                let license = child.strip_prefix("identifier.license:");
                let online = license.and_then(|l| {
                    let mut joined = state.joined.iter();
                    let (id, _) = joined.find(|(_, (have, _))| have.as_deref() == Some(l))?;
                    state.peers.iter().find(|p| p.id == *id)
                });
                json!({ "who": child, "group": parent, "online": online.map(|p| &p.name) })
            })
            .collect();
        let rules: Vec<Json> = state
            .acl
            .rules()
            .map(|(who, what, allow)| json!({ "who": who, "what": what, "allow": allow }))
            .collect();
        json!({ "members": members, "rules": rules })
    }

    // ---- Doing -----------------------------------------------------------

    fn act(&mut self, path: &str) -> Answer {
        match path {
            "/api/player" => self.act_on_player(),
            "/api/report" => {
                let number = self.body["number"].as_u64().unwrap_or(0).to_string();
                self.audit = Some(format!("Closed report #{number}"));
                self.moderate(&["closereport", &number])
            }
            "/api/bans" => {
                let license = self.field("license", 80);
                if text(self.body, "action") == "remove" {
                    self.audit = Some(format!("Unbanned license:{license}"));
                    let output = self.run(&["unban", &license]);
                    return said(output == "Unbanned.", output);
                }
                let (name, reason) = (self.field("name", 24), self.field("reason", 120));
                self.audit = Some(format!("Banned {name} license:{license}: {reason}"));
                let Some(license) = crate::bans::normalize(&license) else {
                    return refuse(400, "A license is 64 hex digits.");
                };
                let output = self.console.ban(&license, &name, &reason);
                out(&self.shared, format!("{output} ({})", self.who.name));
                said(output.starts_with("Banned"), output)
            }
            "/api/whitelist" => {
                let license = self.field("license", 80);
                let name = self.field("name", 24);
                let remove = text(self.body, "action") == "remove";
                let doing = if remove { "Removed" } else { "Added" };
                self.audit = Some(format!("{doing} {name} license:{license} (whitelist)"));
                let Some(license) = crate::bans::normalize(&license) else {
                    return refuse(400, "A license is 64 hex digits.");
                };
                let output = if remove {
                    self.run(&["whitelist_remove", &license])
                } else {
                    self.run(&["whitelist_add", &license, &name])
                };
                let listed = self
                    .shared
                    .borrow()
                    .whitelist
                    .entries
                    .contains_key(&license);
                said(listed != remove, output)
            }
            "/api/announce" => {
                let message = self.field("text", 300);
                if message.is_empty() {
                    return refuse(400, "Write a message.");
                }
                self.audit = Some(format!("Announced: {message}"));
                crate::console::announce(&self.shared, &message);
                out(&self.shared, format!("Announcement: {message}"));
                done()
            }
            "/api/power" => self.power(),
            "/api/resource" => self.act_on_resource(),
            "/api/command" => {
                let line = self.field("line", 1024);
                if line.is_empty() {
                    return refuse(400, "Type a command.");
                }
                let shown = cfg::redact(&line);
                self.audit = Some(format!("Ran: {shown}"));
                out(
                    &self.shared,
                    format!("Admin panel ({}): {shown}", self.who.name),
                );
                let output = self.captured(|console| console.execute_line(0, &line));
                (200, json!({ "output": output }))
            }
            "/api/settings" => self.save_settings(),
            "/api/startup" => {
                let order: Vec<String> = self.body["items"]
                    .as_array()
                    .into_iter()
                    .flatten()
                    .filter_map(|i| i.as_str().map(str::to_string))
                    .collect();
                self.audit = Some(format!("Changed what starts: {}", order.join(", ")));
                saved(self.config().save_startup(&order))
            }
            "/api/staff" => self.save_staff(),
            "/api/check" => {
                let problems = self.config().check(text(self.body, "text"), self.known());
                (200, json!({ "problems": problems }))
            }
            "/api/file" => {
                let name = self.field("name", 200);
                self.audit = Some(format!("Changed the file {name}"));
                let new = text(self.body, "text");
                let base = text(self.body, "version");
                saved(self.config().save_file(&name, new, base, self.known()))
            }
            _ => refuse(404, "Not found."),
        }
    }
    /// A command of the moderation resource.
    fn moderate(&mut self, words: &[&str]) -> Answer {
        if !self.shared.borrow().commands.contains_key(words[0]) {
            return refuse(409, "Start the resource moderation first.");
        }
        let output = self.run(words);
        said(!output.contains("Usage:"), output)
    }
    fn act_on_player(&mut self) -> Answer {
        let id = self.body["id"].as_u64().unwrap_or(0) as u32;
        let action = self.field("action", 10);
        let reason = self.field("reason", 120);
        let Some(name) = self.player_name(id) else {
            return refuse(404, "That player has left.");
        };
        let license = {
            let state = self.shared.borrow();
            let joined = state.joined.get(&id).and_then(|(l, _)| l.clone());
            joined.map_or("no license".into(), |l| format!("license:{l}"))
        };
        // Player numbers are not used again, but a page may be old.
        let expected = text(self.body, "name");
        if !expected.is_empty() && expected != name {
            return refuse(409, "That is another player now. Load the page again.");
        }
        let id = id.to_string();
        self.audit = Some(format!("{action} {name} ({license}): {reason}"));
        match action.as_str() {
            "kick" => {
                let reason = if reason.is_empty() {
                    "Kicked by staff."
                } else {
                    &reason
                };
                out(
                    &self.shared,
                    format!("{} kicked {name} ({id}): {reason}", self.who.name),
                );
                self.run(&["clientkick", &id, reason]);
                done()
            }
            "ban" => {
                let output = self.run(&["ban", &id, &reason]);
                said(output.contains("Banned"), output)
            }
            "warn" if reason.is_empty() => refuse(400, "Write what the warning is for."),
            "warn" => self.moderate(&["warn", &id, &reason]),
            "mute" => {
                let minutes = self.body["minutes"].as_u64().unwrap_or(0).to_string();
                self.moderate(&["mute", &id, &minutes, &reason])
            }
            "unmute" => self.moderate(&["unmute", &id]),
            _ => refuse(400, "Unknown action."),
        }
    }
    fn power(&mut self) -> Answer {
        let reason = self.field("reason", 120);
        match text(self.body, "action") {
            "restart" => {
                let minutes = self.body["minutes"].as_u64().unwrap_or(0).min(1440);
                let reason = if reason.is_empty() {
                    "Server restart".into()
                } else {
                    reason
                };
                self.audit = Some(format!("Restart in {minutes} min: {reason}"));
                let output = self.run(&["restart_in", &minutes.to_string(), &reason]);
                (200, json!({ "ok": true, "output": output }))
            }
            "cancel" => {
                self.audit = Some("Cancelled the restart".into());
                let output = self.run(&["restart_cancel"]);
                (200, json!({ "ok": true, "output": output }))
            }
            "stop" => {
                self.audit = Some(format!("Stopped the server: {reason}"));
                let reason = if reason.is_empty() {
                    "Server stopped."
                } else {
                    &reason
                };
                self.run(&["quit", reason]);
                done()
            }
            _ => refuse(400, "Unknown action."),
        }
    }
    fn act_on_resource(&mut self) -> Answer {
        let action = self.field("action", 10);
        if action == "refresh" {
            self.audit = Some("Looked for new resources".into());
            let output = self.run(&["refresh"]);
            return said(!output.contains("failed"), output);
        }
        if !["start", "stop", "restart"].contains(&action.as_str()) {
            return refuse(400, "Unknown action.");
        }
        let name = self.field("name", 100);
        if !self.shared.borrow().resources.contains_key(&name) {
            return refuse(404, "There is no such resource.");
        }
        self.audit = Some(format!("{action} {name}"));
        let output = self.run(&[&action, &name]);
        let state = self.shared.borrow();
        let runs = state.resources.get(&name).is_some_and(|r| r.started);
        if runs == (action != "stop") && !output.contains(&format!("Couldn't {action}")) {
            return (200, json!({ "ok": true, "output": output }));
        }
        said(false, output)
    }
    fn save_settings(&mut self) -> Answer {
        let Some(values) = self.body["values"].as_object() else {
            return refuse(400, "Nothing to save.");
        };
        // All of them have to be right before any of them is saved.
        let mut changes = Vec::new();
        for (name, value) in values {
            let Some(setting) = config::find_setting(name) else {
                return refuse(400, format!("There is no setting {name}."));
            };
            match setting.check(value.as_str().unwrap_or("")) {
                Ok(value) => changes.push((setting, value)),
                Err(error) => return refuse(400, error),
            }
        }
        let list: Vec<String> = changes
            .iter()
            .map(|(s, v)| format!("{} = {v}", s.name))
            .collect();
        self.audit = Some(format!("Changed settings: {}", list.join(", ")));
        let config = self.config();
        let mut restart = Vec::new();
        for (setting, value) in changes {
            if let Err(error) = config.save_setting(setting, &value) {
                return refuse(400, error);
            }
            if setting.restart {
                restart.push(setting.label);
            } else {
                let set = if setting.public { "sets" } else { "set" };
                self.run(&[set, setting.name, &value]);
            }
        }
        (200, json!({ "ok": true, "restart": restart }))
    }
    fn save_staff(&mut self) -> Answer {
        let add = text(self.body, "action") == "add";
        let group = self.field("group", 60);
        let who = self.field("who", 120);
        let (doing, link) = if add {
            ("Added", "to")
        } else {
            ("Removed", "from")
        };
        self.audit = Some(format!("{doing} {who} {link} {group}"));
        let plain = |text: &str| {
            !text.is_empty()
                && text
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || "_-.:".contains(c))
        };
        if !plain(&group) || !plain(&who) {
            return refuse(400, "Write a license and a group such as group.admin.");
        }
        let who = if add {
            let license = who.strip_prefix("identifier.").unwrap_or(&who);
            match crate::bans::normalize(license) {
                Some(license) => format!("identifier.license:{license}"),
                None => return refuse(400, "A license is 64 hex digits."),
            }
        } else {
            who
        };
        // `#` would begin the comment again; quotes could stay open.
        let note: String = self
            .field("name", 24)
            .chars()
            .filter(|c| c.is_alphanumeric() || "_- .".contains(*c))
            .collect();
        if let Err(error) = self.config().save_principal(&who, &group, note.trim(), add) {
            return refuse(400, error);
        }
        let command = if add {
            "add_principal"
        } else {
            "remove_principal"
        };
        self.run(&[command, &who, &group]);
        done()
    }
}
fn said(worked: bool, output: String) -> Answer {
    if worked {
        (200, json!({ "ok": true, "output": output }))
    } else {
        refuse(400, output)
    }
}
fn saved(result: Result<(), String>) -> Answer {
    result.map_or_else(|error| refuse(400, error), |()| done())
}
