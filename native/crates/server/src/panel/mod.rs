//! The built-in web admin panel, part of `sa-server`.
//!
//! Listens on `adminpanel_endpoint`, 127.0.0.1:40120 by default; "off" turns
//! it off. Until there is an owner account or `adminpanel_password` (at least
//! 8 characters), a one-time link in the console makes the first owner, and
//! only on this computer. The panel is plain HTTP: open it to other machines only on a
//! trusted network, or put it behind an HTTPS reverse proxy or an SSH tunnel.
//!
//! The HTTP threads serve the page and look after who is signed in: accounts,
//! sessions and the audit log (this file). Every call that reads or changes
//! the server itself runs on the main thread through [`Panel::poll`]
//! (`api.rs`), so it sees the same state as the console and uses the same
//! commands. Both places check the caller's permissions on the server; the
//! page only hides what would be refused.
pub mod accounts;
mod api;
mod audit;
mod config;
pub mod files;
mod history;
#[cfg(test)]
mod tests;

use crate::{
    console::Console,
    logs,
    script::{out, unix_now, Shared},
};
use accounts::{Accounts, OWNER, PERMISSIONS};
use audit::Audit;
use history::History;
use serde_json::{json, Value as Json};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeSet, HashMap},
    io::Read,
    net::{IpAddr, SocketAddr},
    path::{Path, PathBuf},
    sync::{mpsc, Arc, Mutex, MutexGuard},
    thread,
    time::{Duration, Instant},
};

pub const DEFAULT_ENDPOINT: &str = "127.0.0.1:40120";
const PAGE: &str = include_str!("panel.html");
const SCRIPT: &str = include_str!("panel.js");
const STYLE: &str = include_str!("panel.css");
const COOKIE: &str = "sare_panel";
/// A session ends this long after sign-in, or when no page used it for a while.
const SESSION_LIFETIME: Duration = Duration::from_secs(12 * 60 * 60);
const SESSION_IDLE: Duration = Duration::from_secs(60 * 60);
const MAX_SESSIONS: usize = 64;
/// A cfg file of 256 KiB, escaped.
const MAX_BODY: usize = 600 * 1024;
const MAX_LOGIN_BODY: usize = 4 * 1024;
/// Wrong passwords for one name from one address, and for all names from
/// it, before it waits.
const MAX_FAILURES: u32 = 5;
const MAX_ADDRESS_FAILURES: u32 = 25;
const LOCKOUT: Duration = Duration::from_secs(5 * 60);
const WORKERS: usize = 4;
/// Lines of a log file that the page shows at once.
const LOG_LINES: usize = 2000;

type Answer = (u16, Json);
fn refuse(status: u16, text: impl Into<String>) -> Answer {
    (status, json!({ "error": text.into() }))
}
fn done() -> Answer {
    (200, json!({ "ok": true }))
}

/// Who is calling, as checked on the server for this very call.
#[derive(Clone)]
struct Who {
    name: String,
    role: String,
    can: BTreeSet<String>,
    /// Must choose a new password before anything else.
    must_change: bool,
}
impl Who {
    fn can(&self, permission: &str) -> bool {
        self.can.contains(permission)
    }
}

/// One authorised API call, answered by the main thread.
struct Call {
    method: String,
    path: String,
    query: String,
    body: Json,
    who: Who,
    reply: mpsc::Sender<Reply>,
}
struct Reply {
    answer: Answer,
    /// What to write in the audit log.
    audit: Option<String>,
}

pub struct Panel {
    calls: mpsc::Receiver<Call>,
    history: History,
    /// Where the panel listens (tests start it on port 0).
    #[cfg_attr(not(test), allow(dead_code))]
    pub address: SocketAddr,
}

struct Session {
    /// The account's name, or [`OWNER`] for the server password.
    name: String,
    /// Names the session in lists without giving its token away.
    id: String,
    from: IpAddr,
    browser: String,
    began: Instant,
    began_at: u64,
    used: Instant,
}
struct Gate {
    /// SHA-256 of `adminpanel_password`, when it is set.
    password: Option<[u8; 32]>,
    /// SHA-256 of the code in the link that makes the first owner.
    setup: Option<[u8; 32]>,
    accounts: Accounts,
    sessions: HashMap<String, Session>,
    failures: HashMap<(IpAddr, String), (u32, Instant)>,
    /// The server's log files.
    logs: PathBuf,
    audit: Audit,
}

impl Panel {
    /// Starts the panel. Returns `None` when it is not set up, or with a
    /// console line saying why it cannot start.
    pub fn start(shared: &Shared) -> Option<Self> {
        match Self::open(shared) {
            Ok(panel) => panel,
            Err(error) => {
                out(shared, format!("Admin panel off: {error}"));
                None
            }
        }
    }
    fn open(shared: &Shared) -> Result<Option<Self>, String> {
        let (password, endpoint, folder) = {
            let state = shared.borrow();
            let get = |name: &str| state.convar(name).unwrap_or("").to_string();
            let root = state.resources_dir.parent().unwrap_or(Path::new(""));
            (
                get("adminpanel_password"),
                get("adminpanel_endpoint"),
                root.join("panel"),
            )
        };
        if endpoint.eq_ignore_ascii_case("off") {
            return Ok(None);
        }
        let accounts = Accounts::load(folder.join("accounts.json"))?;
        if !password.is_empty() && password.chars().count() < 8 {
            return Err("adminpanel_password must be at least 8 characters.".into());
        }
        let endpoint = if endpoint.is_empty() {
            DEFAULT_ENDPOINT
        } else {
            &endpoint
        };
        let address: SocketAddr = endpoint
            .parse()
            .map_err(|_| format!("adminpanel_endpoint \"{endpoint}\" is not ip:port."))?;
        let new = password.is_empty() && !accounts.has_owner();
        if new && !address.ip().is_loopback() {
            return Err(format!(
                "set adminpanel_password before it opens to other machines on {address}."
            ));
        }
        let setup = new.then(sa_net::identity::nonce);
        let server = tiny_http::Server::http(address)
            .map_err(|e| format!("cannot listen on {address}: {e}"))?;
        let address = server.server_addr().to_ip().unwrap_or(address);
        let gate = Arc::new(Mutex::new(Gate {
            password: (!password.is_empty()).then(|| hash(&password)),
            setup: setup.as_deref().map(hash),
            accounts,
            sessions: HashMap::new(),
            failures: HashMap::new(),
            logs: crate::logs::folder(&shared.borrow().resources_dir),
            audit: Audit::load(folder.join("audit.jsonl")),
        }));
        let (sender, calls) = mpsc::sync_channel::<Call>(64);
        let server = Arc::new(server);
        // Several, so that a slow visitor does not keep the others waiting.
        for _ in 0..WORKERS {
            let (server, gate, sender) = (server.clone(), gate.clone(), sender.clone());
            thread::Builder::new()
                .name("admin-panel".into())
                .spawn(move || {
                    while let Ok(request) = server.recv() {
                        handle(request, &gate, &sender);
                    }
                })
                .map_err(|e| e.to_string())?;
        }
        if let Some(code) = &setup {
            let link = format!("http://{address}/#setup={code}");
            out(
                shared,
                format!("Admin panel: open {link} on this computer to make your account."),
            );
            open_browser(&link);
        } else {
            out(shared, format!("Admin panel on http://{address}/"));
        }
        if !address.ip().is_loopback() {
            out(
                shared,
                "Warning: the admin panel is reachable from other machines over plain HTTP. Use it only on a trusted network or behind HTTPS.",
            );
        }
        let path = folder.join("history.jsonl");
        if !cfg!(test) {
            history::note_panics(&path);
        }
        Ok(Some(Self {
            calls,
            history: History::load(path),
            address,
        }))
    }

    /// Answers waiting API calls. Called from the server's main loop.
    pub fn poll(&mut self, console: &mut Console) {
        for _ in 0..16 {
            let Ok(call) = self.calls.try_recv() else {
                return;
            };
            let _ = call.reply.send(api::answer(console, &self.history, &call));
        }
    }
    /// Every server frame, with the time its work took.
    pub fn frame(&mut self, shared: &Shared, busy: Duration) {
        self.history.frame(shared, busy);
    }
    /// The server stops the normal way.
    pub fn stopping(&mut self, reason: &str) {
        self.history.event("stop", reason);
    }
}

/// Shows the page to somebody who started the server by double-clicking
/// start-server; services and scripts have nobody to show it to.
fn open_browser(link: &str) {
    use std::{io::IsTerminal, process::Command};
    let someone = std::env::var_os(crate::update::SUPERVISED).is_some()
        && std::io::stdin().is_terminal()
        && (cfg!(any(windows, target_os = "macos"))
            || ["DISPLAY", "WAYLAND_DISPLAY"]
                .iter()
                .any(|v| std::env::var_os(v).is_some()));
    if !someone {
        return;
    }
    let mut command = if cfg!(windows) {
        let mut command = Command::new("rundll32");
        command.arg("url.dll,FileProtocolHandler");
        command
    } else if cfg!(target_os = "macos") {
        Command::new("open")
    } else {
        Command::new("xdg-open")
    };
    // The link is in the console too, so a failure needs no words.
    let _ = command
        .arg(link)
        .stdout(std::process::Stdio::null())
        .stderr(std::process::Stdio::null())
        .spawn();
}

fn hash(text: &str) -> [u8; 32] {
    Sha256::digest(text.as_bytes()).into()
}
/// Compares without stopping at the first different byte.
fn same(a: &[u8; 32], b: &[u8; 32]) -> bool {
    a.iter().zip(b).fold(0u8, |acc, (x, y)| acc | (x ^ y)) == 0
}

fn header(name: &str, value: &str) -> tiny_http::Header {
    tiny_http::Header::from_bytes(name.as_bytes(), value.as_bytes()).expect("ASCII header")
}
fn respond(
    request: tiny_http::Request,
    status: u16,
    kind: &str,
    body: &str,
    extra: Option<tiny_http::Header>,
) {
    let mut response = tiny_http::Response::from_string(body)
        .with_status_code(status)
        .with_header(header("Content-Type", kind))
        .with_header(header("Cache-Control", "no-store"))
        .with_header(header("X-Frame-Options", "DENY"))
        .with_header(header("X-Content-Type-Options", "nosniff"))
        .with_header(header("Referrer-Policy", "no-referrer"))
        .with_header(header(
            "Content-Security-Policy",
            "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
        ));
    if let Some(extra) = extra {
        response = response.with_header(extra);
    }
    let _ = request.respond(response);
}

/// The parts of a request the panel looks at.
struct Visit {
    from: IpAddr,
    token: Option<String>,
    browser: String,
    https: bool,
}
impl Visit {
    fn cookie(&self, token: &str, seconds: u64) -> tiny_http::Header {
        let secure = if self.https { "; Secure" } else { "" };
        header(
            "Set-Cookie",
            &format!(
                "{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={seconds}{secure}"
            ),
        )
    }
}

fn handle(mut request: tiny_http::Request, gate: &Mutex<Gate>, calls: &mpsc::SyncSender<Call>) {
    let value = |name: &str| {
        request
            .headers()
            .iter()
            .find(|h| h.field.as_str().as_str().eq_ignore_ascii_case(name))
            .map(|h| h.value.as_str().to_string())
    };
    let visit = Visit {
        from: request
            .remote_addr()
            .map_or(IpAddr::from([0, 0, 0, 0]), |a| a.ip()),
        token: value("Cookie").and_then(|cookies| {
            cookies.split(';').find_map(|c| {
                c.trim()
                    .strip_prefix(COOKIE)
                    .and_then(|r| r.strip_prefix('='))
                    .map(str::to_string)
            })
        }),
        browser: value("User-Agent").unwrap_or_default(),
        https: value("X-Forwarded-Proto").as_deref() == Some("https"),
    };
    // Browsers cannot send this header cross-site without CORS, which the
    // panel never allows: together with SameSite=Strict it stops CSRF.
    let from_page = value("X-SARE-Panel").as_deref() == Some("1");
    let method = request.method().as_str().to_string();
    let url = request.url().to_string();
    let (path, query) = url.split_once('?').unwrap_or((&url, ""));

    if method == "GET" {
        let file = match path {
            "/" => Some(("text/html", PAGE)),
            "/panel.js" => Some(("text/javascript", SCRIPT)),
            "/panel.css" => Some(("text/css", STYLE)),
            _ => None,
        };
        if let Some((kind, body)) = file {
            let kind = format!("{kind}; charset=utf-8");
            return respond(request, 200, &kind, body, None);
        }
    }
    let known = path.starts_with("/api/") || ["/login", "/logout", "/setup"].contains(&path);
    let mut extra = None;
    let (status, value) = if !known || !from_page {
        refuse(404, "Not found.")
    } else {
        let who = visit.token.as_ref().and_then(|t| lock(gate).who(t));
        // Strangers cannot make the server read much.
        let most = if who.is_some() {
            MAX_BODY
        } else {
            MAX_LOGIN_BODY
        };
        let mut body = String::new();
        let read = request
            .as_reader()
            .take(most as u64 + 1)
            .read_to_string(&mut body);
        if read.is_err() || body.len() > most {
            refuse(413, "Request too large.")
        } else {
            let body = serde_json::from_str(&body).unwrap_or(Json::Null);
            match (method.as_str(), path, who) {
                ("POST", "/login", _) => match login(gate, &visit, &body) {
                    Ok(token) => {
                        extra = Some(visit.cookie(&token, SESSION_LIFETIME.as_secs()));
                        done()
                    }
                    Err(answer) => answer,
                },
                ("POST", "/setup", _) => match set_up(gate, &visit, &body) {
                    Ok(token) => {
                        extra = Some(visit.cookie(&token, SESSION_LIFETIME.as_secs()));
                        done()
                    }
                    Err(answer) => answer,
                },
                ("POST", "/logout", _) => {
                    if let Some(token) = &visit.token {
                        lock(gate).sessions.remove(token);
                    }
                    extra = Some(visit.cookie("", 0));
                    done()
                }
                (_, _, None) => refuse(401, "Sign in first."),
                (method, path, Some(who)) => {
                    signed_in(gate, calls, &visit, method, path, query, body, who)
                }
            }
        }
    };
    respond(
        request,
        status,
        "application/json",
        &value.to_string(),
        extra,
    );
}
fn lock(gate: &Mutex<Gate>) -> MutexGuard<'_, Gate> {
    // A panic in one request must not lock everybody out.
    gate.lock().unwrap_or_else(|e| e.into_inner())
}

/// A call by somebody who is signed in.
#[allow(clippy::too_many_arguments)]
fn signed_in(
    gate: &Mutex<Gate>,
    calls: &mpsc::SyncSender<Call>,
    visit: &Visit,
    method: &str,
    path: &str,
    query: &str,
    body: Json,
    who: Who,
) -> Answer {
    if who.must_change && !["/api/me", "/api/password"].contains(&path) {
        return refuse(403, "Choose a new password first.");
    }
    let note = |what: &str, answer: &Answer| {
        let ok = answer.0 == 200;
        let mut what = what.to_string();
        if let Some(error) = answer.1["error"].as_str().filter(|_| !ok) {
            what.push_str(&format!(" (refused: {error})"));
        }
        let from = visit.from.to_string();
        lock(gate).audit.add(&who.name, &from, &what, ok);
    };
    if method == "GET" && ["/api/logs", "/api/log"].contains(&path) {
        let folder = lock(gate).logs.clone();
        return log_files(&folder, path, query, &who);
    }
    if let Some((answer, what)) = account_calls(gate, visit, method, path, &body, &who) {
        if let Some(what) = what {
            note(&what, &answer);
        }
        return answer;
    }
    let (reply, answer) = mpsc::channel();
    let call = Call {
        method: method.into(),
        path: path.into(),
        query: query.into(),
        body,
        who: who.clone(),
        reply,
    };
    if calls.try_send(call).is_err() {
        return refuse(503, "The server is busy.");
    }
    match answer.recv_timeout(Duration::from_secs(20)) {
        Ok(Reply { answer, audit }) => {
            if let Some(what) = audit {
                note(&what, &answer);
            }
            answer
        }
        Err(_) => {
            let answer = refuse(504, "The server did not answer in time.");
            if method == "POST" {
                note(path, &answer);
            }
            answer
        }
    }
}

/// The log files, read here so that a large one does not hold up the game.
fn log_files(folder: &Path, path: &str, query: &str, who: &Who) -> Answer {
    if !who.can("log") {
        return refuse(403, "You may not do that. Ask the owner of the server.");
    }
    if path == "/api/logs" {
        let files = logs::list(folder).into_iter().rev();
        let files = files.map(|(name, size)| json!({ "name": name.file(), "size": size }));
        return (200, json!({ "files": files.collect::<Vec<_>>() }));
    }
    let get = |key: &str| api::query(query, key).unwrap_or_default();
    let text = logs::Name::read(&get("name"))
        .and_then(|name| std::fs::read(folder.join(name.file())).ok())
        .map(|bytes| String::from_utf8_lossy(&bytes).into_owned());
    let Some(text) = text else {
        return refuse(404, "That log file is gone.");
    };
    if get("whole") == "1" {
        return (200, json!({ "text": text }));
    }
    let (lines, more) = logs::search(&text, &get("level"), &get("search"), LOG_LINES);
    (200, json!({ "lines": lines, "more": more }))
}

fn text<'a>(body: &'a Json, key: &str) -> &'a str {
    body[key].as_str().unwrap_or("")
}

/// Makes the first owner for whoever has the link from the console, and signs
/// them in. The link works once.
fn set_up(gate: &Mutex<Gate>, visit: &Visit, body: &Json) -> Result<String, Answer> {
    let name = text(body, "name").trim().to_ascii_lowercase();
    let password = text(body, "password");
    {
        let mut gate = lock(gate);
        let code = hash(text(body, "code"));
        if !gate.setup.is_some_and(|setup| same(&setup, &code)) {
            return Err(refuse(
                403,
                "This link is used or old. Sign in, or restart the server for a new link.",
            ));
        }
        gate.accounts
            .create(&name, password, OWNER)
            .map_err(|e| refuse(400, e))?;
        // They chose it themselves, so there is nothing to change.
        gate.accounts
            .set_password(&name, password, false)
            .map_err(|e| refuse(400, e))?;
        gate.setup = None;
        let from = visit.from.to_string();
        gate.audit.add(&name, &from, "Made the first account", true);
    }
    login(gate, visit, body)
}

/// Checks a sign-in and gives the new session's token.
fn login(gate: &Mutex<Gate>, visit: &Visit, body: &Json) -> Result<String, Answer> {
    let password = text(body, "password");
    let name: String = text(body, "name")
        .trim()
        .to_ascii_lowercase()
        .chars()
        .filter(|c| !c.is_control())
        .take(24)
        .collect();
    let name = if name.is_empty() {
        OWNER.to_string()
    } else {
        name
    };
    // The empty name counts all names from this address.
    let keys = [
        (visit.from, name.clone(), MAX_FAILURES),
        (visit.from, String::new(), MAX_ADDRESS_FAILURES),
    ];
    let from = visit.from.to_string();
    let (server_password, found) = {
        let mut gate = lock(gate);
        gate.failures.retain(|_, (_, at)| at.elapsed() < LOCKOUT);
        for (address, name, most) in &keys {
            let failures = gate.failures.get(&(*address, name.clone()));
            if failures.is_some_and(|(n, _)| n >= most) {
                return Err(refuse(
                    429,
                    "Too many wrong passwords. Try again in 5 minutes.",
                ));
            }
        }
        (gate.password, gate.accounts.hash_for(&name))
    };
    let right = if name == OWNER {
        server_password.is_some_and(|p| same(&p, &hash(password)))
    } else {
        accounts::verify(&found, password)
    };
    let mut gate = lock(gate);
    if !right {
        for (address, name, _) in keys {
            let entry = gate
                .failures
                .entry((address, name))
                .or_insert((0, Instant::now()));
            *entry = (entry.0 + 1, Instant::now());
        }
        if gate.failures.len() > 4096 {
            gate.failures.clear();
        }
        gate.audit
            .add(&name, &from, "Sign in: wrong password", false);
        drop(gate);
        thread::sleep(Duration::from_millis(500));
        return Err(refuse(401, "Wrong name or password."));
    }
    gate.failures.remove(&(visit.from, name.clone()));
    gate.forget_old_sessions();
    if gate.sessions.len() >= MAX_SESSIONS {
        let oldest = gate.sessions.iter().min_by_key(|(_, s)| s.used);
        if let Some(token) = oldest.map(|(t, _)| t.clone()) {
            gate.sessions.remove(&token);
        }
    }
    let token = sa_net::identity::nonce();
    let session = Session {
        name: name.clone(),
        id: config::version(&token)[..12].into(),
        from: visit.from,
        browser: visit
            .browser
            .chars()
            .filter(|c| !c.is_control())
            .take(200)
            .collect(),
        began: Instant::now(),
        began_at: unix_now(),
        used: Instant::now(),
    };
    gate.sessions.insert(token.clone(), session);
    if name != OWNER {
        gate.accounts.signed_in(&name);
    }
    gate.audit.add(&name, &from, "Signed in", true);
    Ok(token)
}

impl Gate {
    fn forget_old_sessions(&mut self) {
        self.sessions
            .retain(|_, s| s.began.elapsed() < SESSION_LIFETIME && s.used.elapsed() < SESSION_IDLE);
    }
    /// Who a session belongs to, with the permissions they have now.
    fn who(&mut self, token: &str) -> Option<Who> {
        self.forget_old_sessions();
        let session = self.sessions.get_mut(token)?;
        session.used = Instant::now();
        let name = session.name.clone();
        let (role, must_change) = if name == OWNER {
            (OWNER.to_string(), false)
        } else {
            let account = self.accounts.get(&name)?;
            (account.role.clone(), account.must_change)
        };
        Some(Who {
            can: self.accounts.permissions(&role),
            name,
            role,
            must_change,
        })
    }
    /// Signs `name` out everywhere, except in the session `keep`.
    fn sign_out(&mut self, name: &str, keep: Option<&str>) {
        self.sessions
            .retain(|token, s| s.name != name || keep == Some(token.as_str()));
    }
}

/// Calls about accounts, sessions and the audit log, which do not need the
/// game server. Returns the answer and the line for the audit log, or `None`
/// for calls of api.rs.
fn account_calls(
    gate: &Mutex<Gate>,
    visit: &Visit,
    method: &str,
    path: &str,
    body: &Json,
    who: &Who,
) -> Option<(Answer, Option<String>)> {
    let owner_only = path.starts_with("/api/accounts")
        || path.starts_with("/api/roles")
        || path.starts_with("/api/sessions");
    if owner_only && who.role != OWNER {
        let answer = refuse(403, "Only an owner can do that.");
        return Some((answer, (method == "POST").then(|| path.into())));
    }
    let name = text(body, "name").to_ascii_lowercase();
    let result = |r: Result<(), String>| r.map_or_else(|e| refuse(400, e), |()| done());
    let answer = match (method, path) {
        ("GET", "/api/me") => {
            let permissions: Vec<Json> = PERMISSIONS
                .iter()
                .map(|(id, name, full)| json!({ "id": id, "name": name, "full": full }))
                .collect();
            let answer = json!({
                "name": who.name,
                "role": who.role,
                "can": who.can,
                "must_change": who.must_change,
                "server_password": who.name == OWNER,
                "accounts": lock(gate).accounts.all().len(),
                "permissions": permissions,
            });
            ((200, answer), None)
        }
        ("POST", "/api/password") => {
            if who.name == OWNER {
                let error = "The server password is adminpanel_password in server.cfg.";
                return Some((refuse(400, error), None));
            }
            let found = lock(gate).accounts.hash_for(&who.name);
            let answer = if !accounts::verify(&found, text(body, "old")) {
                thread::sleep(Duration::from_millis(500));
                refuse(400, "The old password is wrong.")
            } else if text(body, "old") == text(body, "new") {
                refuse(400, "Choose a password you do not have already.")
            } else {
                let mut gate = lock(gate);
                let set = gate
                    .accounts
                    .set_password(&who.name, text(body, "new"), false);
                if set.is_ok() {
                    gate.sign_out(&who.name, visit.token.as_deref());
                }
                result(set)
            };
            (answer, Some("Changed their own password".into()))
        }
        ("GET", "/api/audit") => {
            if !who.can("log") {
                return Some((refuse(403, "You may not do that."), None));
            }
            let gate = lock(gate);
            let entries: Vec<_> = gate.audit.entries.iter().rev().collect();
            ((200, json!({ "entries": entries })), None)
        }
        ("GET", "/api/accounts") => {
            let mut gate = lock(gate);
            gate.forget_old_sessions();
            let accounts: Vec<Json> = gate
                .accounts
                .all()
                .iter()
                .map(|(name, a)| {
                    json!({
                        "name": name,
                        "role": a.role,
                        "must_change": a.must_change,
                        "created": a.created,
                        "last_login": a.last_login,
                    })
                })
                .collect();
            let mut sessions: Vec<Json> = gate
                .sessions
                .iter()
                .map(|(token, s)| {
                    json!({
                        "id": s.id,
                        "name": s.name,
                        "from": s.from.to_string(),
                        "browser": s.browser,
                        "at": s.began_at,
                        "idle": s.used.elapsed().as_secs(),
                        "mine": visit.token.as_ref() == Some(token),
                    })
                })
                .collect();
            sessions.sort_by_key(|s| s["at"].as_u64());
            let answer = json!({
                "accounts": accounts,
                "roles": gate.accounts.roles(),
                "sessions": sessions,
                "server_password": gate.password.is_some(),
                "min_password": accounts::MIN_PASSWORD,
            });
            ((200, answer), None)
        }
        ("POST", "/api/accounts/create") => {
            let role = text(body, "role");
            let made = lock(gate)
                .accounts
                .create(&name, text(body, "password"), role);
            (
                result(made),
                Some(format!("Created the account {name} ({role})")),
            )
        }
        ("POST", "/api/accounts/role") => {
            let role = text(body, "role");
            let answer = if name == who.name {
                refuse(400, "Another owner has to change your role.")
            } else {
                result(lock(gate).accounts.set_role(&name, role))
            };
            (answer, Some(format!("Gave {name} the role {role}")))
        }
        ("POST", "/api/accounts/password") => {
            let answer = if name == who.name {
                refuse(400, "Change your own password under your name.")
            } else {
                let mut gate = lock(gate);
                let set = gate
                    .accounts
                    .set_password(&name, text(body, "password"), true);
                if set.is_ok() {
                    gate.sign_out(&name, None);
                }
                result(set)
            };
            (answer, Some(format!("Set a new password for {name}")))
        }
        ("POST", "/api/accounts/delete") => {
            let answer = if name == who.name {
                refuse(400, "You cannot delete your own account.")
            } else {
                let mut gate = lock(gate);
                let deleted = gate.accounts.delete(&name);
                if deleted.is_ok() {
                    gate.sign_out(&name, None);
                }
                result(deleted)
            };
            (answer, Some(format!("Deleted the account {name}")))
        }
        ("POST", "/api/roles/save") => {
            let permissions: BTreeSet<String> = body["can"]
                .as_array()
                .into_iter()
                .flatten()
                .filter_map(|p| p.as_str().map(str::to_string))
                .collect();
            let list: Vec<&str> = permissions.iter().map(String::as_str).collect();
            let what = format!("Saved the role {name}: {}", list.join(", "));
            let saved = lock(gate).accounts.save_role(&name, permissions);
            (result(saved), Some(what))
        }
        ("POST", "/api/roles/delete") => {
            let deleted = lock(gate).accounts.delete_role(&name);
            (result(deleted), Some(format!("Deleted the role {name}")))
        }
        ("POST", "/api/sessions/end") => {
            let mut gate = lock(gate);
            let id = text(body, "id");
            let found = gate.sessions.iter().find(|(_, s)| s.id == id);
            match found.map(|(token, s)| (token.clone(), s.name.clone())) {
                Some((token, name)) => {
                    gate.sessions.remove(&token);
                    (done(), Some(format!("Signed {name} out")))
                }
                None => (refuse(404, "That session has ended already."), None),
            }
        }
        _ if owner_only => (refuse(404, "Not found."), None),
        _ => return None,
    };
    Some(answer)
}
