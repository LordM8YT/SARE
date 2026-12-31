//! The panel over real HTTP: signing in, permissions on every call, and the
//! actions that change the server, its files and its players.
use super::*;
use crate::{boot, pump, tests::temp_root, Server};
use std::{collections::BTreeMap, io::Write, net::TcpStream, path::PathBuf};

struct Response {
    status: u16,
    head: String,
    body: String,
}
impl Response {
    fn json(&self) -> Json {
        serde_json::from_str(&self.body).unwrap()
    }
}
/// A browser tab, or something that pretends to be one.
#[derive(Clone)]
struct Web {
    address: SocketAddr,
    cookie: String,
}
impl Web {
    fn new(address: SocketAddr) -> Self {
        let cookie = String::new();
        Self { address, cookie }
    }
    fn raw(&self, method: &str, path: &str, headers: &[&str], body: &str) -> Response {
        let mut stream = TcpStream::connect(self.address).unwrap();
        let mut text = format!(
            "{method} {path} HTTP/1.1\r\nHost: panel\r\nConnection: close\r\nContent-Length: {}\r\n",
            body.len()
        );
        for header in headers {
            text.push_str(header);
            text.push_str("\r\n");
        }
        text.push_str("\r\n");
        text.push_str(body);
        stream.write_all(text.as_bytes()).unwrap();
        let mut answer = String::new();
        stream.read_to_string(&mut answer).unwrap();
        let (head, body) = answer.split_once("\r\n\r\n").unwrap();
        Response {
            status: head.split(' ').nth(1).unwrap().parse().unwrap(),
            head: head.into(),
            body: body.into(),
        }
    }
    fn send(&self, method: &str, path: &str, body: &str) -> Response {
        let cookie = format!("Cookie: {}", self.cookie);
        self.raw(method, path, &[&cookie, "X-SARE-Panel: 1"], body)
    }
    fn get(&self, path: &str) -> Json {
        let response = self.send("GET", path, "");
        assert_eq!(response.status, 200, "{path}: {}", response.body);
        response.json()
    }
    /// The status and, when it was refused, why.
    fn post(&self, path: &str, body: Json) -> (u16, String) {
        let response = self.send("POST", path, &body.to_string());
        let error = response.json()["error"].as_str().unwrap_or("").to_string();
        (response.status, error)
    }
    fn ok(&self, path: &str, body: Json) {
        assert_eq!(self.post(path, body), (200, String::new()), "{path}");
    }
    fn sign_in(&mut self, name: &str, password: &str) -> u16 {
        let body = json!({ "name": name, "password": password }).to_string();
        let answer = self.send("POST", "/login", &body);
        if answer.status == 200 {
            let set = answer.head.lines();
            let set = set.filter_map(|l| l.strip_prefix("Set-Cookie: ")).next();
            let set = set.unwrap();
            assert!(set.contains("HttpOnly") && set.contains("SameSite=Strict"));
            self.cookie = set.split(';').next().unwrap().into();
        }
        answer.status
    }
}

struct Bench {
    root: PathBuf,
    server: Server,
    panel: Panel,
    games: Vec<sa_net::Session>,
}
const PASSWORD: &str = "correct horse";
impl Bench {
    fn new(more: &str) -> Self {
        let root = temp_root();
        let cfg = root.join("server.cfg");
        std::fs::write(
            &cfg,
            format!(
                "endpoint_add_tcp 127.0.0.1:0\nsv_hostname \"Panel Test\"\nset adminpanel_endpoint 127.0.0.1:0\nset adminpanel_password \"{PASSWORD}\"\nensure chat\nensure moderation\n{more}"
            ),
        )
        .unwrap();
        let exec = vec!["exec".into(), cfg.to_string_lossy().into_owned()];
        let server = boot(vec![exec], root.join("resources")).unwrap();
        let panel = Panel::start(&server.shared).expect("the panel starts");
        Self {
            root,
            server,
            panel,
            games: Vec::new(),
        }
    }
    /// Runs the server while `visit` uses the panel.
    fn serve<T: Send>(&mut self, visit: impl FnOnce(Web) -> T + Send) -> T {
        let web = Web::new(self.panel.address);
        let mut known: BTreeMap<u32, String> = {
            let state = self.server.shared.borrow();
            let peers = state.peers.iter();
            peers.map(|p| (p.id, p.name.clone())).collect()
        };
        thread::scope(|scope| {
            let visit = scope.spawn(move || visit(web));
            while !visit.is_finished() {
                let begun = Instant::now();
                for game in &self.games {
                    game.update(sa_net::Pose::default());
                }
                let server = &mut self.server;
                pump(
                    &server.shared,
                    &mut server.console,
                    &server.session,
                    &mut known,
                )
                .unwrap();
                self.panel.poll(&mut server.console);
                self.panel.frame(&server.shared, begun.elapsed());
                thread::sleep(Duration::from_millis(2));
            }
            visit.join().unwrap()
        })
    }
    fn cfg(&self) -> String {
        std::fs::read_to_string(self.root.join("server.cfg")).unwrap()
    }
    fn convar(&self, name: &str) -> Option<String> {
        self.server.shared.borrow().convar(name).map(str::to_string)
    }
}
impl Drop for Bench {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.root);
    }
}
fn owner(web: &Web) -> Web {
    let mut owner = web.clone();
    assert_eq!(owner.sign_in("", PASSWORD), 200);
    owner
}
/// Makes an account, signs in and chooses its own password.
fn member(owner: &Web, name: &str, role: &str) -> Web {
    owner.ok(
        "/api/accounts/create",
        json!({ "name": name, "password": "first password", "role": role }),
    );
    let mut web = Web::new(owner.address);
    assert_eq!(web.sign_in(name, "first password"), 200);
    web.ok(
        "/api/password",
        json!({ "old": "first password", "new": format!("{name} own password") }),
    );
    web
}

#[test]
fn the_panel_is_off_when_told_so_or_unsafe() {
    let root = temp_root();
    let shared: Shared = std::rc::Rc::new(std::cell::RefCell::new(crate::script::State::new(
        root.join("resources"),
    )));
    let mut console = Console::new(shared.clone());
    console.execute_line(0, "set adminpanel_endpoint off");
    assert!(Panel::start(&shared).is_none());
    console.execute_line(0, "set adminpanel_endpoint 0.0.0.0:0");
    assert!(
        Panel::start(&shared).is_none(),
        "open to others: password first"
    );
    console.execute_line(0, "set adminpanel_endpoint 127.0.0.1:0");
    assert!(!root.join("panel").exists(), "nothing is written");
    console.execute_line(0, "set adminpanel_password short");
    assert!(Panel::start(&shared).is_none());
    console.execute_line(0, "set adminpanel_password \"correct horse\"");
    assert!(Panel::start(&shared).is_some());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn the_link_in_the_console_makes_the_first_owner_once() {
    let mut bench = Bench::new("set adminpanel_password \"\"\n");
    let link = {
        let state = bench.server.shared.borrow();
        let mut lines = state.console_log.iter().map(|l| l.text.clone());
        lines.find(|l| l.contains("#setup=")).expect("the link")
    };
    let code = link.split("#setup=").nth(1).unwrap();
    let code = code.split(' ').next().unwrap().to_string();
    bench.serve(|mut web| {
        let set_up = |web: &Web, code: &str, name: &str, password: &str| {
            web.post(
                "/setup",
                json!({ "code": code, "name": name, "password": password }),
            )
        };
        let good = "a long password";
        assert_eq!(set_up(&web, "", "patrick", good).0, 403);
        assert_eq!(set_up(&web, "guess", "patrick", good).0, 403);
        assert_eq!(web.sign_in("", ""), 401, "no server password");
        // A mistake does not use the link up.
        assert_eq!(set_up(&web, &code, "patrick", "short").0, 400);
        assert_eq!(set_up(&web, &code, "Patrick", good).0, 200);
        assert_eq!(set_up(&web, &code, "mallory", good).0, 403, "used");
        assert_eq!(web.sign_in("patrick", good), 200);
        let me = web.get("/api/me");
        assert_eq!(
            (&me["role"], &me["must_change"]),
            (&json!("owner"), &json!(false))
        );
        assert!(web.get("/api/status")["invite"]["hidden"].is_boolean());
    });
    // With an owner there is no link the next time.
    bench.panel = Panel::start(&bench.server.shared).unwrap();
    let state = bench.server.shared.borrow();
    let last = state.console_log.back().unwrap().text.clone();
    assert!(!last.contains("setup"), "{last}");
    drop(state);
}

#[test]
fn signing_in_is_needed_and_guessing_is_slowed_down() {
    let mut bench = Bench::new("");
    bench.serve(|mut web| {
        let page = web.raw("GET", "/", &[], "");
        assert!(page.status == 200 && page.body.contains("SARE Server Panel"));
        assert!(page.head.contains("script-src 'self'"));
        assert_eq!(web.raw("GET", "/panel.js", &[], "").status, 200);

        assert_eq!(web.send("GET", "/api/status", "").status, 401);
        assert_eq!(web.send("GET", "/api/accounts", "").status, 401);
        // A form on another site cannot send the header.
        let body = json!({ "password": PASSWORD }).to_string();
        assert_eq!(web.raw("POST", "/login", &[], &body).status, 404);
        // Strangers cannot send much.
        let long = "x".repeat(MAX_LOGIN_BODY + 1);
        assert_eq!(web.send("POST", "/login", &long).status, 413);

        assert_eq!(web.sign_in("", "wrong"), 401);
        assert_eq!(web.sign_in("nobody", PASSWORD), 401);
        assert_eq!(web.sign_in("", PASSWORD), 200);
        assert_eq!(web.get("/api/status")["hostname"], "Panel Test");
        let cookie = format!("Cookie: {}", web.cookie);
        assert_eq!(web.raw("GET", "/api/status", &[&cookie], "").status, 404);

        let mut thief = Web::new(web.address);
        thief.cookie = "sare_panel=0123456789".into();
        assert_eq!(thief.send("GET", "/api/status", "").status, 401);
        for _ in 0..MAX_FAILURES {
            assert_eq!(thief.sign_in("owner", "guess"), 401);
        }
        assert_eq!(thief.sign_in("owner", PASSWORD), 429);
        // Whoever is signed in stays so, until they sign out.
        web.get("/api/status");
        web.send("POST", "/logout", "");
        assert_eq!(web.send("GET", "/api/status", "").status, 401);
    });
}

#[test]
fn roles_decide_what_an_account_may_do() {
    let mut bench = Bench::new("");
    bench.serve(|web| {
        let owner = owner(&web);
        owner.ok(
            "/api/accounts/create",
            json!({ "name": "Vera", "password": "first password", "role": "viewer" }),
        );
        let mut vera = Web::new(web.address);
        assert_eq!(vera.sign_in("vera", "first password"), 200);
        // Somebody else knows that password.
        assert_eq!(vera.send("GET", "/api/status", "").status, 403);
        let change = |old: &str, new: &str| json!({ "old": old, "new": new });
        assert_eq!(
            vera.post("/api/password", change("nope", "a new password"))
                .0,
            400
        );
        assert_eq!(
            vera.post("/api/password", change("first password", "short"))
                .0,
            400
        );
        vera.ok("/api/password", change("first password", "a new password"));

        // A viewer looks at the server and changes nothing.
        vera.get("/api/status");
        vera.get("/api/resources");
        assert!(vera.get("/api/resource?name=chat")["lines"].is_null());
        for path in [
            "/api/console",
            "/api/player?id=1",
            "/api/moderation",
            "/api/bans",
            "/api/whitelist",
            "/api/settings",
            "/api/startup",
            "/api/staff",
            "/api/files",
            "/api/file?name=server.cfg",
            "/api/accounts",
            "/api/audit",
        ] {
            assert_eq!(vera.send("GET", path, "").status, 403, "{path}");
        }
        for (path, body) in [
            ("/api/command", json!({ "line": "set hacked yes" })),
            ("/api/player", json!({ "id": 1, "action": "kick" })),
            ("/api/player", json!({ "id": 1, "action": "ban" })),
            ("/api/report", json!({ "number": 1 })),
            ("/api/bans", json!({ "license": "ab".repeat(32) })),
            ("/api/whitelist", json!({ "license": "ab".repeat(32) })),
            ("/api/announce", json!({ "text": "hi" })),
            ("/api/power", json!({ "action": "stop" })),
            ("/api/resource", json!({ "action": "stop", "name": "chat" })),
            (
                "/api/settings",
                json!({ "values": { "sv_whitelist": "true" } }),
            ),
            ("/api/startup", json!({ "items": [] })),
            ("/api/staff", json!({ "action": "add" })),
            ("/api/file", json!({ "name": "server.cfg" })),
            ("/api/check", json!({ "text": "" })),
            ("/api/accounts/create", json!({ "name": "evil" })),
            (
                "/api/accounts/role",
                json!({ "name": "vera", "role": "owner" }),
            ),
            (
                "/api/roles/save",
                json!({ "name": "viewer", "can": ["console"] }),
            ),
            ("/api/sessions/end", json!({ "id": "x" })),
        ] {
            assert_eq!(vera.post(path, body).0, 403, "{path}");
        }
        assert_eq!(vera.post("/api/nothing", json!({})).0, 404);

        // Kicking is not banning.
        let max = member(&owner, "max", "admin");
        owner.ok(
            "/api/roles/save",
            json!({ "name": "helper", "can": ["players"] }),
        );
        owner.ok(
            "/api/accounts/role",
            json!({ "name": "max", "role": "helper" }),
        );
        let act = |action: &str| {
            max.post("/api/player", json!({ "id": 9, "action": action }))
                .0
        };
        assert_eq!((act("kick"), act("ban")), (404, 403));
        // A changed role counts at once, and so does a deleted account.
        owner.ok(
            "/api/roles/save",
            json!({ "name": "helper", "can": ["log"] }),
        );
        assert_eq!(act("kick"), 403);
        max.get("/api/console");
        owner.ok("/api/accounts/delete", json!({ "name": "max" }));
        assert_eq!(max.send("GET", "/api/status", "").status, 401);

        // An owner can end anybody's session.
        let sessions = owner.get("/api/accounts")["sessions"].clone();
        let mut sessions = sessions.as_array().unwrap().iter();
        let id = sessions.find(|s| s["name"] == "vera").unwrap()["id"].clone();
        owner.ok("/api/sessions/end", json!({ "id": id }));
        assert_eq!(vera.send("GET", "/api/status", "").status, 401);

        let log = owner.get("/api/audit").to_string();
        assert!(log.contains("Created the account vera (viewer)"));
        assert!(log.contains("/api/command (refused"));
        assert!(!log.contains("first password") && !log.contains("a new password"));
    });
    assert_eq!(bench.convar("hacked"), None);
    assert_eq!(bench.convar("sv_whitelist"), None);
    let saved = std::fs::read_to_string(bench.root.join("panel/audit.jsonl")).unwrap();
    assert!(saved.lines().count() > 20);
    assert!(!saved.contains("first password") && !saved.contains(PASSWORD));
}

#[test]
fn players_are_warned_muted_kicked_and_banned() {
    let mut bench = Bench::new("");
    let address = bench.server.session.address;
    let join = |name: &str| sa_net::Session::join(address, name).unwrap();
    bench.games = vec![join("Rolf")];
    let license = bench.serve(|web| {
        let owner = owner(&web);
        let status = loop {
            let status = owner.get("/api/status");
            if !status["players"][0]["license"].is_null() {
                break status;
            }
            thread::sleep(Duration::from_millis(20));
        };
        let id = status["players"][0]["id"].clone();
        let act = |action: &str, reason: &str, name: &str| {
            let body =
                json!({ "id": id, "action": action, "reason": reason, "name": name, "minutes": 5 });
            owner.post("/api/player", body).0
        };
        assert_eq!(act("warn", "", "Rolf"), 400, "a warning says why");
        assert_eq!(act("warn", "Be nice; quit", "Rolf"), 200);
        assert_eq!(act("mute", "Spam", "Rolf"), 200);
        let rolf = owner.get(&format!("/api/player?id={id}"));
        assert_eq!(rolf["warnings"][0]["reason"], "Be nice; quit");
        assert_eq!(rolf["warnings"][0]["by"], "owner (panel)");
        assert_eq!(rolf["mute"]["reason"], "Spam");
        assert_eq!(act("unmute", "", "Rolf"), 200);
        assert!(owner.get(&format!("/api/player?id={id}"))["mute"].is_null());
        // The number belongs to somebody else by now.
        assert_eq!(act("kick", "", "Kari"), 409);
        assert_eq!(act("ban", "Cheating", "Rolf"), 200);
        while !owner.get("/api/status")["players"]
            .as_array()
            .unwrap()
            .is_empty()
        {
            thread::sleep(Duration::from_millis(20));
        }
        let ban = owner.get("/api/bans")["entries"][0].clone();
        assert_eq!(
            (&ban["name"], &ban["reason"]),
            (&json!("Rolf"), &json!("Cheating"))
        );
        let events = owner.get("/api/history?hours=1")["events"].clone();
        let left = events
            .as_array()
            .unwrap()
            .iter()
            .find(|e| e["kind"] == "left");
        assert_eq!(left.unwrap()["text"], "Banned: Cheating");
        ban["license"].as_str().unwrap().to_string()
    });
    assert!(bench.server.console.quit.is_none());
    let saved = std::fs::read_to_string(bench.root.join("bans.json")).unwrap();
    assert!(saved.contains(&license));

    bench.serve(|web| {
        let owner = owner(&web);
        let change = |path: &str, action: &str, license: &str| {
            let body = json!({ "action": action, "license": license, "name": "Rolf" });
            owner.post(path, body).0
        };
        assert_eq!(change("/api/bans", "remove", &license), 200);
        assert_eq!(change("/api/bans", "remove", &license), 400);
        assert_eq!(change("/api/bans", "add", "not a license"), 400);
        assert_eq!(change("/api/whitelist", "add", &license), 200);
        assert_eq!(owner.get("/api/whitelist")["entries"][0]["name"], "Rolf");
        assert_eq!(change("/api/whitelist", "remove", &license), 200);
    });
    assert!(bench.server.shared.borrow().bans.entries.is_empty());
}

#[test]
fn resources_say_why_they_do_not_run() {
    let mut bench = Bench::new("ensure broken\nensure nowhere\nensure future\n");
    let add = |name: &str, manifest: &str, script: &str| {
        let folder = bench.root.join("resources").join(name);
        std::fs::create_dir_all(&folder).unwrap();
        std::fs::write(folder.join("fxmanifest.lua"), manifest).unwrap();
        std::fs::write(folder.join("server.lua"), script).unwrap();
    };
    add(
        "lonely",
        "server_script 'server.lua' dependency 'friend'",
        "",
    );
    add(
        "future",
        "server_script 'server.lua' dependency '/sare:99.0'",
        "",
    );
    add(
        "typo",
        "server_script 'server.lua'",
        "print('hi') this is not Lua",
    );
    add(
        "noisy",
        "server_script 'server.lua' version '1.2'",
        "print('hello from noisy')",
    );
    bench.serve(|web| {
        let owner = owner(&web);
        let act = |action: &str, name: &str| {
            owner.post("/api/resource", json!({ "action": action, "name": name }))
        };
        assert_eq!(act("start", "lonely").0, 404, "not found yet");
        assert_eq!(act("refresh", "").0, 200);
        let (status, why) = act("start", "lonely");
        assert!(
            status == 400 && why.contains("needs the resource friend"),
            "{why}"
        );
        assert!(act("start", "future").1.contains("needs SARE 99.0"));
        assert_eq!(act("start", "typo").0, 200, "it runs, without that script");
        assert_eq!(act("start", "noisy").0, 200);
        assert_eq!(act("explode", "noisy").0, 400);

        let list = owner.get("/api/resources")["resources"].clone();
        let find = |name: &str| {
            let mut all = list.as_array().unwrap().iter();
            all.find(|r| r["name"] == name).unwrap().clone()
        };
        assert!(find("lonely")["problem"]
            .as_str()
            .unwrap()
            .contains("friend"));
        assert!(find("typo")["problem"]
            .as_str()
            .unwrap()
            .contains("failed to load"));
        assert_eq!(find("nowhere")["missing"], true);
        assert_eq!(find("chat")["started"], true);
        assert!(find("chat")["problem"].is_null());
        assert_eq!(find("chat")["category"], "[system]");

        let lonely = owner.get("/api/resource?name=lonely");
        assert_eq!(lonely["dependencies"][0]["state"], "missing");
        let future = owner.get("/api/resource?name=future");
        assert_eq!(future["dependencies"][0]["state"], "incompatible");
        let noisy = owner.get("/api/resource?name=noisy");
        assert_eq!(noisy["version"], "1.2");
        assert!(noisy["lines"].to_string().contains("hello from noisy"));
        assert!(!noisy["lines"].to_string().contains("chat"));
        assert_eq!(act("stop", "noisy").0, 200);
        assert_eq!(owner.get("/api/resource?name=noisy")["started"], false);

        // Errors stand out in the console.
        let lines = owner.get("/api/console?after=0")["lines"].clone();
        let mut lines = lines.as_array().unwrap().iter();
        assert!(lines.any(|l| l[2] == "error" && l[3] == "typo"));
    });
}

#[test]
fn settings_and_files_are_checked_applied_and_saved() {
    let mut bench = Bench::new("sv_maxclients 20 # slots\nadd_ace group.admin command allow\n");
    let license = "ab".repeat(32);
    bench.serve(|web| {
        let owner = owner(&web);
        let set = |values: Json| owner.post("/api/settings", json!({ "values": values }));
        assert_eq!(set(json!({ "sv_maxclients": "900" })).0, 400);
        assert_eq!(set(json!({ "adminpanel_password": "x" })).0, 400);
        // One mistake, and nothing is saved.
        let mixed = json!({ "sv_queueSize": "5", "sv_reconnectGrace": "soon" });
        assert_eq!(set(mixed).0, 400);
        let good = json!({ "sv_maxclients": "12", "sv_projectDesc": "Fast cars; quit" });
        assert_eq!(set(good).0, 200);
        assert_eq!(owner.get("/api/status")["max_players"], 12);

        let staff = |action: &str, who: &str| {
            let body =
                json!({ "action": action, "who": who, "group": "group.admin", "name": "Mia # x" });
            owner.post("/api/staff", body).0
        };
        assert_eq!(staff("add", "builtin.everyone"), 400);
        assert_eq!(staff("add", &license), 200);
        let who = format!("identifier.license:{license}");
        assert_eq!(owner.get("/api/staff")["members"][0]["who"], who);

        let mut order: Vec<Json> = owner.get("/api/startup")["items"]
            .as_array()
            .unwrap()
            .iter()
            .map(|i| i["name"].clone())
            .collect();
        order.reverse();
        owner.ok("/api/startup", json!({ "items": order }));
        assert_eq!(
            owner
                .post("/api/startup", json!({ "items": ["a; quit"] }))
                .0,
            400
        );
        assert_eq!(staff("remove", &who), 200);
        assert_eq!(owner.get("/api/staff")["members"], json!([]));
    });
    let cfg = bench.cfg();
    assert!(cfg.contains("sv_maxclients 12 # slots\n"), "{cfg}");
    assert!(
        cfg.contains("sets sv_projectDesc \"Fast cars; quit\"\n"),
        "{cfg}"
    );
    assert!(cfg.contains("ensure moderation\nensure chat\n"), "{cfg}");
    assert!(
        !cfg.contains("sv_queueSize") && !cfg.contains("add_principal"),
        "{cfg}"
    );
    assert_eq!(bench.convar("sv_queueSize"), None);
    assert_eq!(bench.convar("sv_projectDesc").unwrap(), "Fast cars; quit");
    assert!(bench.server.console.quit.is_none());

    let name = bench.root.join("server.cfg").to_string_lossy().into_owned();
    let before = bench.cfg();
    bench.serve(|web| {
        let owner = owner(&web);
        assert_eq!(owner.get("/api/files")["files"], json!([name]));
        let path = format!("/api/file?name={}", name.replace(' ', "%20"));
        let file = owner.get(&path);
        assert_eq!(file["text"], before.as_str());
        let save = |text: &str| {
            let body = json!({ "name": name, "text": text, "version": file["version"] });
            owner.post("/api/file", body)
        };
        assert!(save("ensure chat\nsv_maxclients 0\n")
            .1
            .starts_with("Line 2:"));
        assert_eq!(save(&format!("{before}# mine\n")).0, 200);
        assert_eq!(save("# yours\n").0, 400, "it changed in between");
        let stolen = owner.send("GET", "/api/file?name=server.key", "");
        assert_eq!(stolen.status, 404);
    });
    assert_eq!(bench.cfg(), format!("{before}# mine\n"));
}

#[test]
fn the_console_and_the_power_switch_work_and_are_logged() {
    let mut bench = Bench::new("");
    bench.serve(|web| {
        let owner = owner(&web);
        let run = |line: &str| {
            let body = json!({ "line": line }).to_string();
            let answer = owner.send("POST", "/api/command", &body).json();
            answer["output"].as_str().unwrap_or("").to_string()
        };
        assert!(run("status").contains("hostname: Panel Test"));
        run("set rcon_password topsecret");
        assert!(run("rcon_password").contains("hidden"));
        owner.ok("/api/announce", json!({ "text": "Hello" }));
        assert_eq!(owner.post("/api/announce", json!({ "text": " " })).0, 400);
        let power = |action: &str| {
            let body = json!({ "action": action, "minutes": 10, "reason": "Maintenance" });
            owner.ok("/api/power", body);
        };
        power("restart");
        assert_eq!(owner.get("/api/status")["restart"]["reason"], "Maintenance");
        power("cancel");
        assert!(owner.get("/api/status")["restart"].is_null());
        for path in ["/api/console?after=0", "/api/audit"] {
            assert!(!owner.get(path).to_string().contains("topsecret"), "{path}");
        }
        power("stop");
    });
    assert_eq!(bench.server.console.quit.take().unwrap(), "Maintenance");
    // Restarts are announced ahead of time, and come when they are due.
    let shared = bench.server.shared.clone();
    bench.server.console.execute_line(0, "restart_in 10 Soon");
    assert_eq!(crate::console::restart_due(&shared), None);
    let announced = shared.borrow().restart.as_ref().unwrap().announced.clone();
    assert_eq!(announced, [1800, 900, 600]);
    bench.server.console.execute_line(0, "restart_in 0 Now");
    assert_eq!(crate::console::restart_due(&shared), Some("Now".into()));
}

#[test]
fn log_files_are_read_by_those_who_may() {
    let mut bench = Bench::new("");
    crate::script::out(&bench.server.shared, "error: the bank is broken");
    crate::script::out(&bench.server.shared, "All is well");
    let folder = bench.root.join("logs");
    bench.serve(|mut owner| {
        assert_eq!(owner.sign_in("", PASSWORD), 200);
        let files = owner.get("/api/logs");
        let name = files["files"][0]["name"].as_str().unwrap().to_string();
        let read = |more: &str| owner.get(&format!("/api/log?name={name}{more}"));
        // Also what was said before server.cfg had run.
        let whole = read("&whole=1")["text"].as_str().unwrap().to_string();
        assert!(whole.contains("==== sare-server"), "{whole}");
        assert!(whole.contains("Found ") && whole.contains("All is well"));
        assert_eq!(whole, std::fs::read_to_string(folder.join(&name)).unwrap());
        let found = read("&level=error&search=the%20BANK")["lines"].clone();
        assert_eq!(found.as_array().unwrap().len(), 1, "{found}");
        assert!(found[0]
            .as_str()
            .unwrap()
            .contains(" ERROR error: the bank"));
        for name in ["..%2Fserver.cfg", "server.cfg", "2020-01-01.log"] {
            let answer = owner.send("GET", &format!("/api/log?name={name}"), "");
            assert_eq!(answer.status, 404, "{name}");
        }
        let account = json!({ "name": "eva", "password": "a long password", "role": "viewer" });
        owner.ok("/api/accounts/create", account);
        let mut viewer = Web::new(owner.address);
        assert_eq!(viewer.sign_in("eva", "a long password"), 200);
        let body = json!({ "old": "a long password", "new": "another password" });
        viewer.ok("/api/password", body);
        for path in ["/api/logs", &format!("/api/log?name={name}")] {
            assert_eq!(viewer.send("GET", path, "").status, 403, "{path}");
            assert_eq!(Web::new(owner.address).send("GET", path, "").status, 401);
        }
    });
}
