//! The built-in web admin panel, like txAdmin but part of `sa-server`.
//!
//! Off until `adminpanel_password` is set (at least 8 characters). Listens on
//! `adminpanel_endpoint`, 127.0.0.1:40120 by default. The panel is plain
//! HTTP: open it to other machines only on a trusted network, or put it
//! behind an HTTPS reverse proxy or an SSH tunnel.
//!
//! The HTTP thread serves the page and checks logins; every API call that
//! reads or changes the server runs on the main thread through [`Panel::poll`],
//! so it sees the same state as the console. Changes go through console
//! lines (`ban`, `mute`, `ensure` ...), which keeps one set of rules and puts
//! every panel action in the console log.
use crate::{
    console::Console,
    script::{out, Shared},
};
use serde_json::{json, Value as Json};
use sha2::{Digest, Sha256};
use std::{
    collections::HashMap,
    io::Read,
    net::{IpAddr, SocketAddr},
    sync::{mpsc, Arc, Mutex},
    thread,
    time::{Duration, Instant},
};

pub const DEFAULT_ENDPOINT: &str = "127.0.0.1:40120";
const PAGE: &str = include_str!("panel.html");
const COOKIE: &str = "sare_panel";
const SESSION_LIFETIME: Duration = Duration::from_secs(12 * 60 * 60);
const MAX_SESSIONS: usize = 32;
const MAX_BODY: usize = 16 * 1024;
/// Wrong passwords per address before it waits.
const MAX_FAILURES: u32 = 5;
const LOCKOUT: Duration = Duration::from_secs(5 * 60);

/// One authorised API call, answered by the main thread.
struct Call {
    method: String,
    path: String,
    query: String,
    body: String,
    from: IpAddr,
    reply: mpsc::Sender<(u16, Json)>,
}

pub struct Panel {
    calls: mpsc::Receiver<Call>,
    /// Where the panel listens (tests start it on port 0).
    #[cfg_attr(not(test), allow(dead_code))]
    pub address: SocketAddr,
}

#[derive(Default)]
struct Auth {
    sessions: HashMap<String, Instant>,
    failures: HashMap<IpAddr, (u32, Instant)>,
}

impl Panel {
    /// Starts the panel when `adminpanel_password` is set. Returns `None`
    /// (with a console line saying why) otherwise.
    pub fn start(shared: &Shared) -> Option<Self> {
        let (password, endpoint) = {
            let state = shared.borrow();
            (
                state
                    .convar("adminpanel_password")
                    .unwrap_or("")
                    .to_string(),
                state
                    .convar("adminpanel_endpoint")
                    .unwrap_or(DEFAULT_ENDPOINT)
                    .to_string(),
            )
        };
        if password.is_empty() {
            return None;
        }
        if password.chars().count() < 8 {
            out(
                shared,
                "Admin panel off: adminpanel_password must be at least 8 characters.",
            );
            return None;
        }
        let address: SocketAddr = match endpoint.parse() {
            Ok(address) => address,
            Err(_) => {
                out(
                    shared,
                    format!("Admin panel off: adminpanel_endpoint \"{endpoint}\" is not ip:port."),
                );
                return None;
            }
        };
        let server = match tiny_http::Server::http(address) {
            Ok(server) => server,
            Err(error) => {
                out(
                    shared,
                    format!("Admin panel off: cannot listen on {address}: {error}"),
                );
                return None;
            }
        };
        let address = server.server_addr().to_ip().unwrap_or(address);
        let (sender, calls) = mpsc::sync_channel::<Call>(64);
        let digest = hash(&password);
        let auth = Arc::new(Mutex::new(Auth::default()));
        let spawned = thread::Builder::new()
            .name("admin-panel".into())
            .spawn(move || {
                for request in server.incoming_requests() {
                    handle(request, &digest, &auth, &sender);
                }
            });
        if let Err(error) = spawned {
            out(shared, format!("Admin panel off: {error}"));
            return None;
        }
        out(shared, format!("Admin panel on http://{address}/"));
        if !address.ip().is_loopback() {
            out(
                shared,
                "The admin panel is reachable from other machines over plain HTTP. Use it only on a trusted network or behind HTTPS.",
            );
        }
        Some(Self { calls, address })
    }

    /// Answers waiting API calls. Called from the server's main loop.
    pub fn poll(&self, console: &mut Console) {
        for _ in 0..16 {
            let Ok(call) = self.calls.try_recv() else {
                return;
            };
            let answer = api(console, &call);
            let _ = call.reply.send(answer);
        }
    }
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
    body: String,
    extra: &[tiny_http::Header],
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
            "default-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; frame-ancestors 'none'",
        ));
    for h in extra {
        response = response.with_header(h.clone());
    }
    let _ = request.respond(response);
}
fn json_reply(request: tiny_http::Request, status: u16, value: &Json) {
    respond(request, status, "application/json", value.to_string(), &[]);
}

fn handle(
    mut request: tiny_http::Request,
    digest: &[u8; 32],
    auth: &Mutex<Auth>,
    calls: &mpsc::SyncSender<Call>,
) {
    let from = request
        .remote_addr()
        .map_or(IpAddr::from([0, 0, 0, 0]), |a| a.ip());
    let method = request.method().as_str().to_string();
    let url = request.url().to_string();
    let (path, query) = url.split_once('?').unwrap_or((&url, ""));
    let (path, query) = (path.to_string(), query.to_string());
    let mut body = String::new();
    if request
        .as_reader()
        .take(MAX_BODY as u64 + 1)
        .read_to_string(&mut body)
        .is_err()
        || body.len() > MAX_BODY
    {
        return json_reply(request, 413, &json!({ "error": "Request too large." }));
    }
    let header_value = |name: &str| {
        request
            .headers()
            .iter()
            .find(|h| h.field.as_str().as_str().eq_ignore_ascii_case(name))
            .map(|h| h.value.as_str().to_string())
    };
    let token = header_value("Cookie").and_then(|cookies| {
        cookies.split(';').find_map(|c| {
            c.trim()
                .strip_prefix(COOKIE)
                .and_then(|r| r.strip_prefix('='))
                .map(str::to_string)
        })
    });
    // Browsers cannot send this header cross-site without CORS, which the
    // panel never allows: together with SameSite=Strict it stops CSRF.
    let from_page = header_value("X-SARE-Panel").as_deref() == Some("1");
    let signed_in = {
        let mut auth = auth.lock().unwrap();
        auth.sessions
            .retain(|_, at| at.elapsed() < SESSION_LIFETIME);
        token
            .as_ref()
            .is_some_and(|t| auth.sessions.contains_key(t))
    };

    match (method.as_str(), path.as_str()) {
        ("GET", "/") => respond(
            request,
            200,
            "text/html; charset=utf-8",
            PAGE.to_string(),
            &[],
        ),
        ("POST", "/login") if from_page => {
            let password = serde_json::from_str::<Json>(&body)
                .ok()
                .and_then(|v| v["password"].as_str().map(str::to_string))
                .unwrap_or_default();
            let mut state = auth.lock().unwrap();
            let failures = state.failures.get(&from).copied();
            if failures.is_some_and(|(n, at)| n >= MAX_FAILURES && at.elapsed() < LOCKOUT) {
                drop(state);
                return json_reply(
                    request,
                    429,
                    &json!({ "error": "Too many wrong passwords. Try again in 5 minutes." }),
                );
            }
            if !same(&hash(&password), digest) {
                let entry = state.failures.entry(from).or_insert((0, Instant::now()));
                if entry.1.elapsed() >= LOCKOUT {
                    *entry = (0, Instant::now());
                }
                entry.0 += 1;
                entry.1 = Instant::now();
                if state.failures.len() > 4096 {
                    state.failures.clear();
                }
                drop(state);
                println!("Admin panel: wrong password from {from}");
                thread::sleep(Duration::from_millis(500));
                return json_reply(request, 401, &json!({ "error": "Wrong password." }));
            }
            state.failures.remove(&from);
            if state.sessions.len() >= MAX_SESSIONS {
                let oldest = state
                    .sessions
                    .iter()
                    .min_by_key(|(_, at)| **at)
                    .map(|(t, _)| t.clone());
                if let Some(oldest) = oldest {
                    state.sessions.remove(&oldest);
                }
            }
            let token = sa_net::identity::nonce();
            state.sessions.insert(token.clone(), Instant::now());
            drop(state);
            println!("Admin panel: signed in from {from}");
            let cookie = format!(
                "{COOKIE}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={}",
                SESSION_LIFETIME.as_secs()
            );
            respond(
                request,
                200,
                "application/json",
                json!({ "ok": true }).to_string(),
                &[header("Set-Cookie", &cookie)],
            );
        }
        ("POST", "/logout") if from_page => {
            if let Some(token) = token {
                auth.lock().unwrap().sessions.remove(&token);
            }
            let cookie = format!("{COOKIE}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0");
            respond(
                request,
                200,
                "application/json",
                json!({ "ok": true }).to_string(),
                &[header("Set-Cookie", &cookie)],
            );
        }
        (_, p) if p.starts_with("/api/") => {
            if !signed_in || !from_page {
                return json_reply(request, 401, &json!({ "error": "Sign in first." }));
            }
            let (reply, answer) = mpsc::channel();
            let call = Call {
                method,
                path,
                query,
                body,
                from,
                reply,
            };
            if calls.try_send(call).is_err() {
                return json_reply(request, 503, &json!({ "error": "The server is busy." }));
            }
            match answer.recv_timeout(Duration::from_secs(10)) {
                Ok((status, value)) => json_reply(request, status, &value),
                Err(_) => json_reply(
                    request,
                    504,
                    &json!({ "error": "The server did not answer." }),
                ),
            }
        }
        _ => json_reply(request, 404, &json!({ "error": "Not found." })),
    }
}

/// One API call on the main thread.
fn api(console: &mut Console, call: &Call) -> (u16, Json) {
    let shared = console.shared.clone();
    match (call.method.as_str(), call.path.as_str()) {
        ("GET", "/api/overview") => (200, overview(&shared)),
        ("GET", "/api/console") => {
            let after: u64 = call
                .query
                .split('&')
                .find_map(|kv| kv.strip_prefix("after="))
                .and_then(|v| v.parse().ok())
                .unwrap_or(0);
            let state = shared.borrow();
            let lines: Vec<Json> = state
                .console_log
                .iter()
                .filter(|(seq, _)| *seq > after)
                .map(|(seq, text)| json!([seq, text]))
                .collect();
            (200, json!({ "lines": lines, "next": state.console_seq }))
        }
        ("POST", "/api/command") => {
            let line = serde_json::from_str::<Json>(&call.body)
                .ok()
                .and_then(|v| v["line"].as_str().map(str::to_string))
                .unwrap_or_default();
            let line: String = line
                .chars()
                .filter(|c| !c.is_control())
                .take(1024)
                .collect();
            if line.trim().is_empty() {
                return (400, json!({ "error": "Type a command." }));
            }
            out(&shared, format!("Admin panel ({}): {line}", call.from));
            shared.borrow_mut().capture = Some(String::new());
            console.execute_line(0, &line);
            let output = shared.borrow_mut().capture.take().unwrap_or_default();
            (200, json!({ "output": output }))
        }
        ("GET", "/api/moderation") => {
            let mut state = shared.borrow_mut();
            let mut read = |key: &str| {
                state
                    .kvp
                    .get("moderation", key)
                    .and_then(|v| {
                        v.as_str()
                            .and_then(|s| serde_json::from_str::<Json>(s).ok())
                    })
                    .unwrap_or_else(|| json!([]))
            };
            let (reports, log) = (read("reports"), read("log"));
            let bans: Vec<Json> = state
                .bans
                .entries
                .iter()
                .map(|(license, ban)| json!({ "license": license, "name": ban.name, "reason": ban.reason, "at": ban.at }))
                .collect();
            (200, json!({ "reports": reports, "log": log, "bans": bans }))
        }
        _ => (404, json!({ "error": "Not found." })),
    }
}

fn overview(shared: &Shared) -> Json {
    let usage: HashMap<String, crate::monitor::Usage> = crate::monitor::usage(shared)
        .into_iter()
        .map(|u| (u.resource.clone(), u))
        .collect();
    let state = shared.borrow();
    let session = state.session.clone();
    let players: Vec<Json> = state
        .peers
        .iter()
        .map(|p| {
            let license = session.as_ref().and_then(|s| s.identity(p.id));
            json!({
                "id": p.id,
                "name": p.name,
                "license": license,
                "bucket": session.as_ref().map_or(0, |s| s.routing_bucket(p.id)),
            })
        })
        .collect();
    let resources: Vec<Json> = state
        .resources
        .iter()
        .map(|(name, r)| {
            let mut entry = json!({ "name": name, "started": r.started });
            if let Some(u) = usage.get(name) {
                entry["cpu"] = json!(u.cpu);
                entry["memory"] = json!(u.memory);
                entry["longest_ms"] = json!(u.longest_ms);
                entry["longest_cause"] = json!(u.longest_cause);
                entry["errors"] = json!(u.errors);
            }
            entry
        })
        .collect();
    json!({
        "hostname": state.convar("sv_hostname").unwrap_or("SARE server"),
        "max_players": session.as_ref().map_or(0, |s| s.max_clients()),
        "uptime": state.started.elapsed().as_secs(),
        "players": players,
        "resources": resources,
        "restart": state.restart.as_ref().map(|r| json!({
            "seconds": r.at.saturating_duration_since(Instant::now()).as_secs(),
            "reason": r.reason,
        })),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn passwords_compare_by_hash() {
        assert!(same(&hash("correct horse"), &hash("correct horse")));
        assert!(!same(&hash("correct horse"), &hash("correct horsf")));
    }
}

#[cfg(test)]
mod http_tests {
    use super::*;
    use std::io::Write;

    /// One HTTP/1.1 request; returns (status, headers, body).
    fn request(
        address: SocketAddr,
        method: &str,
        path: &str,
        headers: &[&str],
        body: &str,
    ) -> (u16, String, String) {
        let mut stream = std::net::TcpStream::connect(address).unwrap();
        let mut text = format!("{method} {path} HTTP/1.1\r\nHost: panel\r\nConnection: close\r\nContent-Length: {}\r\n", body.len());
        for h in headers {
            text.push_str(h);
            text.push_str("\r\n");
        }
        text.push_str("\r\n");
        text.push_str(body);
        stream.write_all(text.as_bytes()).unwrap();
        let mut answer = String::new();
        stream.read_to_string(&mut answer).unwrap();
        let (head, body) = answer.split_once("\r\n\r\n").unwrap_or((&answer, ""));
        let status = head
            .split(' ')
            .nth(1)
            .and_then(|s| s.parse().ok())
            .unwrap_or(0);
        (status, head.to_string(), body.to_string())
    }

    #[test]
    fn panel_needs_the_password_and_runs_console_commands() {
        let root = std::env::temp_dir().join(format!("sare-panel-{}", sa_net::identity::nonce()));
        std::fs::create_dir_all(root.join("resources")).unwrap();
        let shared: Shared = std::rc::Rc::new(std::cell::RefCell::new(crate::script::State::new(
            root.join("resources"),
        )));
        let mut console = Console::new(shared.clone());
        console.execute_line(0, "set adminpanel_endpoint 127.0.0.1:0");
        console.execute_line(0, "set adminpanel_password short");
        assert!(
            Panel::start(&shared).is_none(),
            "short passwords are refused"
        );
        console.execute_line(0, "set adminpanel_password \"correct horse\"");
        console.execute_line(0, "sv_hostname \"Panel Test\"");
        let panel = Panel::start(&shared).expect("panel starts");
        let address = panel.address;
        let client = thread::spawn(move || {
            let page = request(address, "GET", "/", &[], "");
            assert_eq!(page.0, 200);
            assert!(page.2.contains("SARE Server Panel"));
            assert!(page.1.contains("Content-Security-Policy"));
            // Not signed in, or a cross-site form without the header: refused.
            assert_eq!(
                request(address, "GET", "/api/overview", &["X-SARE-Panel: 1"], "").0,
                401
            );
            assert_eq!(
                request(
                    address,
                    "POST",
                    "/login",
                    &[],
                    r#"{"password":"correct horse"}"#
                )
                .0,
                404
            );
            let wrong = request(
                address,
                "POST",
                "/login",
                &["X-SARE-Panel: 1"],
                r#"{"password":"wrong"}"#,
            );
            assert_eq!(wrong.0, 401);
            let login = request(
                address,
                "POST",
                "/login",
                &["X-SARE-Panel: 1"],
                r#"{"password":"correct horse"}"#,
            );
            assert_eq!(login.0, 200);
            let cookie = login
                .1
                .lines()
                .find_map(|l| l.strip_prefix("Set-Cookie: "))
                .and_then(|c| c.split(';').next())
                .unwrap()
                .to_string();
            assert!(login.1.contains("HttpOnly") && login.1.contains("SameSite=Strict"));
            let cookie_header = format!("Cookie: {cookie}");
            // The cookie alone is not enough (CSRF): the page's header is needed too.
            assert_eq!(
                request(address, "GET", "/api/overview", &[&cookie_header], "").0,
                401
            );
            let auth = [cookie_header.as_str(), "X-SARE-Panel: 1"];
            let overview = request(address, "GET", "/api/overview", &auth, "");
            assert_eq!(overview.0, 200, "{overview:?}");
            let overview: Json = serde_json::from_str(&overview.2).unwrap();
            assert_eq!(overview["hostname"], "Panel Test");
            let run = request(
                address,
                "POST",
                "/api/command",
                &auth,
                r#"{"line":"restart_in 10 Maintenance"}"#,
            );
            assert_eq!(run.0, 200);
            let run: Json = serde_json::from_str(&run.2).unwrap();
            assert!(run["output"]
                .as_str()
                .unwrap()
                .contains("Server restart in 10 min"));
            let log = request(address, "GET", "/api/console?after=0", &auth, "");
            assert!(log
                .2
                .contains("Admin panel (127.0.0.1): restart_in 10 Maintenance"));
            assert_eq!(request(address, "GET", "/api/moderation", &auth, "").0, 200);
            // Five more wrong passwords lock the address out.
            for _ in 0..5 {
                request(
                    address,
                    "POST",
                    "/login",
                    &["X-SARE-Panel: 1"],
                    r#"{"password":"nope"}"#,
                );
            }
            let locked = request(
                address,
                "POST",
                "/login",
                &["X-SARE-Panel: 1"],
                r#"{"password":"correct horse"}"#,
            );
            assert_eq!(locked.0, 429);
            request(
                address,
                "POST",
                "/logout",
                &[&cookie_header, "X-SARE-Panel: 1"],
                "",
            );
            assert_eq!(request(address, "GET", "/api/overview", &auth, "").0, 401);
        });
        while !client.is_finished() {
            panel.poll(&mut console);
            thread::sleep(Duration::from_millis(5));
        }
        client.join().unwrap();
        assert_eq!(
            shared.borrow().restart.as_ref().map(|r| r.reason.clone()),
            Some("Maintenance".into())
        );
        // Ten minutes out, the first warning mark is 10 minutes; nothing is due yet.
        assert_eq!(crate::console::restart_due(&shared), None);
        assert_eq!(
            shared.borrow().restart.as_ref().unwrap().announced,
            vec![900, 600]
        );
        console.execute_line(0, "restart_in 0 Now");
        assert_eq!(crate::console::restart_due(&shared), Some("Now".into()));
        assert!(shared.borrow().restart.is_none());
        let _ = std::fs::remove_dir_all(root);
    }
}
