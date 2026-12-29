//! SARE Box end to end: the shipped resources, real client sockets, and the
//! client scripts running in the same sandbox the game uses.
use super::*;
use sa_lua::client::{Host, Output, PlayerView, View};

/// Every test here uses this player secret (it is set once per process).
pub const SECRET: &str = "sarebox-test-player";

pub struct Player {
    pub client: sa_net::Session,
    pub host: Host,
    pub pose: sa_net::Pose,
    /// Where client scripts or the server (SetEntityCoords) moved the player.
    pub teleports: Vec<[f32; 3]>,
    /// Payloads of the `chat:addMessage` events this player received.
    pub chat: Vec<String>,
    /// Every event the server sent this player: (name, payload).
    pub events: Vec<(String, String)>,
    /// The server entities this player's game has now.
    pub entities: Vec<sa_net::entities::NetEntity>,
    /// This player's ID. Kept, as the game does: `Session::update` returns
    /// nothing while the network thread is writing the report.
    local_id: u32,
}
impl Player {
    pub fn entity(&self, handle: u32) -> Option<&sa_net::entities::EntityState> {
        let mut states = self.entities.iter().map(|e| &e.state);
        states.find(|s| s.handle == handle)
    }
    /// San Andreas world coordinates, as `GetEntityCoords` reports them.
    /// Moves the player now; see `Sarebox::settle` to wait until the server
    /// has seen it.
    pub fn place(&mut self, [x, y, z]: [f32; 3], driving: bool) {
        self.pose.position = [x - 2500.0, z, -1670.0 - y];
        self.pose.driving = driving;
        self.pose.vehicle = driving.then(|| sa_net::VehiclePose {
            position: self.pose.position,
            ..Default::default()
        });
    }
    pub fn text(&self) -> String {
        self.host.ui().text.clone().unwrap_or_default()
    }
    pub fn command(&mut self, line: &str) {
        // As the game does: client commands first, then the server.
        if !self.host.command(line) {
            let payload = Json::Array(vec![line.into()]).to_string();
            self.client
                .trigger(None, "__cfx_internal:commandFallback", &payload)
                .unwrap();
        }
    }
}

fn entity_view(e: &sa_net::entities::NetEntity) -> sa_lua::client::EntityView {
    sa_lua::client::EntityView {
        handle: e.state.handle,
        kind: e.state.kind.type_id(),
        model: match &e.state.model {
            sa_net::entities::ModelRef::Hash(hash) => *hash,
            sa_net::entities::ModelRef::Name(name) => sa_lua::cfxlua::joaat(name).into(),
        },
        position: e.state.position,
        heading: e.state.heading,
        velocity: e.velocity,
        owner: e.owner,
        epoch: e.epoch,
    }
}

pub struct Sarebox {
    pub root: PathBuf,
    pub shared: Shared,
    pub console: Console,
    pub session: Rc<sa_net::Session>,
    known: BTreeMap<u32, String>,
}
impl Sarebox {
    /// A SARE Box server; `prepare` can add files before it starts.
    pub fn boot(extra: &[&str], prepare: impl FnOnce(&Path)) -> Self {
        Self::boot_with(
            "sarebox",
            &[
                "ensure mapmanager",
                "ensure chat",
                "ensure spawnmanager",
                "ensure sare-map-grove",
                "ensure [sarebox]",
            ],
            extra,
            prepare,
        )
    }
    /// A server from any template, starting `resources` (ensure lines).
    pub fn boot_with(
        template: &str,
        resources: &[&str],
        extra: &[&str],
        prepare: impl FnOnce(&Path),
    ) -> Self {
        sa_net::set_identity_secret(SECRET);
        static NEXT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
        let unique = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
        let root = std::env::temp_dir().join(format!("sare-box-{}-{unique}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        template::create(&root, template).unwrap();
        prepare(&root);
        let mut lines = vec!["endpoint_add_tcp 127.0.0.1:0"];
        lines.extend(resources);
        lines.push("add_ace group.admin command allow");
        lines.extend(extra);
        let commands = lines.iter().map(|l| cfg::parse_line(l).remove(0)).collect();
        let Server {
            shared,
            console,
            session,
            publication: _,
        } = boot(commands, root.join("resources")).unwrap();
        shared.borrow_mut().capture = Some(String::new());
        Self {
            root,
            shared,
            console,
            session,
            known: BTreeMap::new(),
        }
    }
    /// Console output since the last call.
    pub fn output(&self) -> String {
        self.shared
            .borrow_mut()
            .capture
            .replace(String::new())
            .unwrap_or_default()
    }
    pub fn run(&mut self, line: &str) {
        self.console.execute_line(0, line);
    }
    /// One server and client frame for every player.
    pub fn step(&mut self, players: &mut [&mut Player]) {
        self.step_with(players, &mut |line| {
            assert!(!line.contains("ERROR"), "{line}")
        });
    }
    pub fn step_with(&mut self, players: &mut [&mut Player], console: &mut dyn FnMut(&str)) {
        for player in players.iter_mut() {
            if let Some(report) = player.client.update(player.pose) {
                player.local_id = report.local_id;
            }
        }
        let views: Vec<PlayerView> = players
            .iter()
            .map(|p| PlayerView {
                id: p.local_id,
                name: "Tester".into(),
                position: natives::world_position(&p.pose),
                heading: 0.0,
                in_vehicle: p.pose.driving,
                car: None,
                ride: None,
            })
            .collect();
        pump(
            &self.shared,
            &mut self.console,
            &self.session,
            &mut self.known,
        )
        .unwrap();
        for player in players.iter_mut() {
            for event in player.client.events() {
                player
                    .events
                    .push((event.name.clone(), event.payload.clone()));
                if event.name == "chat:addMessage" {
                    player.chat.push(event.payload.clone());
                }
                // Server SetEntityCoords on a player: the game moves itself.
                if event.name == "__sare:setCoords" {
                    if let Ok(Json::Array(v)) = serde_json::from_str::<Json>(&event.payload) {
                        let at = |i: usize| v.get(i).and_then(Json::as_f64).unwrap_or(0.0) as f32;
                        player.teleports.push([at(0), at(1), at(2)]);
                    }
                }
                player.host.handle_event(&event.name, &event.payload);
            }
            for sha in player.host.take_requests() {
                player.client.request_script(&sha);
            }
            for (sha, bytes) in player.client.take_scripts() {
                player.host.load(&sha, &bytes).unwrap();
            }
            let report = player.client.update(player.pose);
            if let Some(report) = &report {
                player.local_id = report.local_id;
            }
            if let Some(list) = report.and_then(|r| r.entities) {
                player.entities = list.iter().map(|(e, _)| e.clone()).collect();
            }
            player.host.tick(View {
                local_id: player.local_id,
                players: views.clone(),
                entities: player.entities.iter().map(entity_view).collect(),
                ..View::default()
            });
            let moves = player.host.controlled();
            let moves = moves.iter().map(|e| sa_net::EntityMove {
                handle: e.handle,
                epoch: e.epoch,
                position: e.position,
                heading: e.heading,
                velocity: e.velocity,
            });
            player.client.set_entity_moves(&moves.collect::<Vec<_>>());
            for output in player.host.take_outputs() {
                match output {
                    Output::ServerEvent { name, payload } => {
                        player.client.trigger(None, &name, &payload).unwrap()
                    }
                    Output::Console(line) => console(&line),
                    Output::Teleport(position) => player.teleports.push(position),
                    Output::Chat { .. }
                    | Output::Heading(_)
                    | Output::Cursor(_)
                    | Output::Waypoint(_)
                    | Output::Web(_)
                    | Output::LeaveVehicle
                    | Output::VehicleHealth(_) => {}
                }
            }
        }
        thread::sleep(Duration::from_millis(5));
    }
    pub fn until(
        &mut self,
        players: &mut [&mut Player],
        what: &str,
        mut done: impl FnMut(&Self, &mut [&mut Player]) -> bool,
    ) {
        let start = Instant::now();
        while !done(self, players) {
            self.step(players);
            assert!(
                start.elapsed() < Duration::from_secs(8),
                "timed out waiting for {what}; texts {:?}",
                players.iter().map(|p| p.text()).collect::<Vec<_>>()
            );
        }
    }
    /// Wait until the console says something. Uses up the output it reads.
    pub fn until_output(&mut self, players: &mut [&mut Player], text: &str) {
        let mut output = String::new();
        self.until(players, &format!("the console to say {text:?}"), |s, _| {
            output += &s.output();
            output.contains(text)
        });
    }
    /// Wait until the server sees the player's current pose.
    pub fn settle(&mut self, player: &mut Player) {
        let id = self.id(player);
        let pose = player.pose;
        self.until(&mut [player], "the server to see the pose", |s, _| {
            s.shared.borrow().peers.iter().any(|p| {
                // Positions travel in steps of 1/256 m.
                let there = p.pose.position.iter().zip(pose.position);
                let there = there.map(|(a, b)| (a - b).abs()).fold(0.0, f32::max) < 0.01;
                p.id == id && there && p.pose.driving == pose.driving
            })
        });
    }
    /// Run frames for a while, for checks that something does not happen.
    pub fn idle(&mut self, players: &mut [&mut Player], frames: usize) {
        for _ in 0..frames {
            self.step(players);
        }
    }
    pub fn join(&mut self) -> Player {
        let mut player = self.connect();
        self.until(&mut [&mut player], "the character to load", |_, p| {
            p[0].host.ui().text.is_some()
        });
        player
    }
    /// A player on any server, without waiting for a character.
    pub fn connect(&self) -> Player {
        Player {
            client: sa_net::Session::join(self.session.address, "Tester").unwrap(),
            host: Host::new(),
            pose: sa_net::Pose::default(),
            teleports: Vec::new(),
            chat: Vec::new(),
            events: Vec::new(),
            entities: Vec::new(),
            local_id: 0,
        }
    }
    pub fn leave(&mut self, player: Player) {
        let id = self.id(&player);
        drop(player);
        self.until(&mut [], "the player to leave", |s, _| {
            !s.shared.borrow().peers.iter().any(|p| p.id == id)
        });
    }
    /// The player's id as the server gave it. `Session::update` only
    /// try-locks the report (it never blocks the game loop), so it is None
    /// while the network thread is writing it: ask again.
    pub fn id(&self, player: &Player) -> u32 {
        let start = Instant::now();
        loop {
            if let Some(report) = player.client.update(player.pose) {
                return report.local_id;
            }
            assert!(
                start.elapsed() < Duration::from_secs(8),
                "the network report stayed locked"
            );
            std::thread::yield_now();
        }
    }
    /// Saved characters, in the shape the KVP file had.
    pub fn saved(&self) -> Json {
        saved_characters(&self.shared)
    }
}
impl Drop for Sarebox {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.root);
    }
}

fn cash(player: &Player) -> String {
    player.text().split("  |").next().unwrap_or("").to_string()
}

/// The `players` table as `{ "player:<citizenid>": "<json>", "license:<license>": citizenid }`,
/// the layout SARE Box used in resource KVP before the database.
pub fn saved_characters(shared: &Shared) -> Json {
    let rows = script::with_db(shared, |conn| {
        crate::db::Db::execute(
            conn,
            crate::db::Mode::Query,
            "SELECT * FROM players",
            &Json::Null,
        )
    })
    .unwrap();
    let mut out = serde_json::Map::new();
    for row in rows.as_array().unwrap() {
        let citizenid = row["citizenid"].as_str().unwrap().to_string();
        let mut data = serde_json::Map::new();
        for (key, value) in row.as_object().unwrap() {
            let value = match (key.as_str(), value.as_str()) {
                ("money" | "job" | "gang" | "charinfo" | "metadata" | "position", Some(text)) => {
                    serde_json::from_str(text).unwrap()
                }
                _ => value.clone(),
            };
            data.insert(key.clone(), value);
        }
        if let Some(license) = row["license"].as_str() {
            out.insert(format!("license:{license}"), Json::from(citizenid.clone()));
        }
        out.insert(
            format!("player:{citizenid}"),
            Json::from(Json::Object(data).to_string()),
        );
    }
    Json::Object(out)
}

#[test]
fn money_is_validated_saved_atomically_and_survives_restarts_and_reconnects() {
    let mut server = Sarebox::boot(&[], |_| {});
    let mut player = server.join();
    let id = server.id(&player);
    let license = server.session.identity(id).unwrap();
    server.run(&format!(
        "add_principal identifier.license:{license} group.admin"
    ));
    // Nonsense amounts change nothing; then one valid change.
    for amount in ["nan", "inf", "1e400", "-5", "1.5", "0", "abc", "2000000000"] {
        player.command(&format!("/givemoney {id} cash {amount}"));
    }
    player.command(&format!("/setmoney {id} bank -1"));
    player.command(&format!("/givemoney {id} cash 25"));
    server.until(&mut [&mut player], "the valid payment", |_, p| {
        cash(p[0]) == "$525"
    });
    server.idle(&mut [&mut player], 40);
    assert_eq!(cash(&player), "$525");
    assert!(player.text().contains("Bank $5000"), "{}", player.text());
    assert!(server.output().contains("[admin]"));

    // The change is in the database at once, without any shutdown: an
    // unexpected end of the process would not lose it.
    assert!(
        server.saved().to_string().contains("\\\"cash\\\":525"),
        "{}",
        server.saved()
    );

    // Restarting the core twice keeps the character and one HUD, closes the
    // menu it had open, and the admin resource that depends on it is
    // restarted with it and keeps working.
    player.command("/playermenu");
    assert!(player.host.ui().context.is_some());
    for _ in 0..2 {
        server.run("restart sarebox_core");
    }
    assert!(server.shared.borrow().resources["sarebox_admin"].started);
    // Times out if the old menu stays open.
    server.until(&mut [&mut player], "restarted UI", |_, p| {
        let ui = p[0].host.ui();
        p[0].host.resources().iter().any(|r| r == "sarebox_core")
            && ui.text.is_some()
            && ui.context.is_none()
    });
    player.command(&format!("/givemoney {id} cash 5"));
    server.until(&mut [&mut player], "money after restarts", |_, p| {
        cash(p[0]) == "$530"
    });
    server.idle(&mut [&mut player], 40);
    assert_eq!(cash(&player), "$530");
    assert!(
        !player.text().contains("\n\n"),
        "one HUD: {}",
        player.text()
    );
    let paid = player
        .host
        .ui()
        .notifications
        .iter()
        .filter(|n| n.description == "+$5")
        .count();
    assert_eq!(paid, 1, "one handler per event after restarts");
    let output = server.output();
    assert!(!output.contains("SCRIPT ERROR"), "{output}");

    // Leaving and coming back: same character, no extra start money.
    server.leave(player);
    let player = server.join();
    assert_eq!(cash(&player), "$530");
    let saved = server.saved();
    let characters = saved
        .as_object()
        .unwrap()
        .keys()
        .filter(|k| k.starts_with("player:"))
        .count();
    assert_eq!(characters, 1, "{saved}");
}

#[test]
fn old_characters_move_to_signed_licenses_only_with_admin_approval() {
    let salt = "old-server-salt";
    let legacy = sa_net::resources::hash(format!("sare-identity\n{SECRET}\n{salt}").as_bytes());
    let mut server = Sarebox::boot(&[], |root| {
        std::fs::write(root.join("identity.salt"), salt).unwrap();
        let old = serde_json::json!({
            // Saves use full identifiers as keys: license:license:<hex>.
            format!("license:license:{legacy}"): "OLDCHAR1",
            "player:OLDCHAR1": serde_json::json!({
                "citizenid": "OLDCHAR1", "license": format!("license:{legacy}"), "name": "Old Me",
                "money": { "cash": 4242, "bank": 10 },
                "job": { "name": "taxi", "grade": { "level": 1 } }, "metadata": {}
            }).to_string(),
        });
        std::fs::create_dir_all(root.join("kvp")).unwrap();
        std::fs::write(root.join("kvp/sarebox_core.json"), old.to_string()).unwrap();
    });
    let mut player = server.join();
    let id = server.id(&player);
    // Not loaded yet: a guest, and the console names the claim. The KVP
    // character was copied into the database on the first start.
    assert_eq!(cash(&player), "$500");
    let output = server.output();
    assert!(
        output.contains("claims the old character OLDCHAR1"),
        "{output}"
    );
    assert!(server.saved()["player:OLDCHAR1"]
        .as_str()
        .is_some_and(|c| c.contains("4242")));
    // The old license grants nothing, even if an admin config still names it.
    server.run(&format!(
        "add_principal identifier.legacy:{legacy} group.admin"
    ));
    server.run(&format!(
        "add_principal identifier.license:{legacy} group.admin"
    ));
    player.command(&format!("/givemoney {id} cash 1"));
    server.until(&mut [&mut player], "access denied", |s, _| {
        s.shared
            .borrow()
            .capture
            .as_ref()
            .is_some_and(|c| c.contains("Access denied"))
    });

    server.run(&format!("sarebox_migrate {id}"));
    server.until(&mut [&mut player], "the old character", |_, p| {
        cash(p[0]) == "$4242"
    });
    assert!(player.text().contains("Taxi - Driver"));
    let license = server.session.identity(id).unwrap();
    let saved = server.saved();
    assert_eq!(saved[format!("license:license:{license}")], "OLDCHAR1");
    assert!(saved.get(format!("license:license:{legacy}")).is_none());

    // Next time it loads directly, and nobody can claim it again.
    server.leave(player);
    let player = server.join();
    assert_eq!(cash(&player), "$4242");
    assert!(!server.output().contains("claims"));
}

#[test]
fn rejected_or_disabled_migration_gives_a_new_character() {
    let salt = "old-server-salt";
    let legacy = sa_net::resources::hash(format!("sare-identity\n{SECRET}\n{salt}").as_bytes());
    let prepare = |root: &Path| {
        std::fs::write(root.join("identity.salt"), salt).unwrap();
        let old = serde_json::json!({
            format!("license:license:{legacy}"): "OLDCHAR1",
            "player:OLDCHAR1": "{\"citizenid\":\"OLDCHAR1\",\"money\":{\"cash\":4242,\"bank\":1}}",
        });
        std::fs::create_dir_all(root.join("kvp")).unwrap();
        std::fs::write(root.join("kvp/sarebox_core.json"), old.to_string()).unwrap();
    };
    let mut server = Sarebox::boot(&[], prepare);
    let mut player = server.join();
    let id = server.id(&player);
    server.run(&format!("sarebox_migrate {id} reject"));
    server.until(&mut [&mut player], "a saved new character", |s, _| {
        let license = s.session.identity(id).unwrap();
        s.saved()
            .get(format!("license:license:{license}"))
            .is_some()
    });
    assert_eq!(cash(&player), "$500");
    // The old character stays untouched for a later decision, and an admin
    // can still give it back over the new one.
    assert_eq!(
        server.saved()[format!("license:license:{legacy}")],
        "OLDCHAR1"
    );
    server.run(&format!("sarebox_migrate {id}"));
    server.until(&mut [&mut player], "the old character", |_, p| {
        cash(p[0]) == "$4242"
    });
    drop(player);
    drop(server);

    let mut server = Sarebox::boot(&["set sarebox_migration off"], prepare);
    let player = server.join();
    assert_eq!(cash(&player), "$500");
    assert!(!server.output().contains("claims"));
}

/// One dispatch point 370 m north of the default position (2500, -1670),
/// with limits that keep the test short.
const TAXI_CONFIG: &str = r#"
TaxiConfig = {
  Job = 'taxi', Account = 'cash',
  Fare = { Base = 40, PerMeter = 0.12, Max = 450 },
  Radius = 12.0, MinDistance = 250.0, MaxDistance = 3000.0,
  MaxSpeed = 100.0, TimeLimit = 600, Cooldown = 2,
  Points = { { label = 'North Point', x = 2500.0, y = -1300.0, z = 0.0 } },
}
"#;
const START: [f32; 3] = [2500.0, -1670.0, 0.0];
const POINT: [f32; 3] = [2500.0, -1300.0, 0.0];

fn taxi_server() -> Sarebox {
    Sarebox::boot(&[], |root| {
        std::fs::write(
            root.join("resources/[sarebox]/sarebox_taxi/config.lua"),
            TAXI_CONFIG,
        )
        .unwrap();
    })
}
fn notified(player: &Player, text: &str) -> bool {
    player
        .host
        .ui()
        .notifications
        .iter()
        .any(|n| n.description.contains(text))
}
/// Pick a taxi menu option by title, as a player clicking it would.
fn taxi_menu(server: &mut Sarebox, player: &mut Player, title: &str) {
    // The script may still be on its way to a player who just joined.
    server.until(&mut [player], "the taxi menu", |_, p| {
        p[0].host.command("/taxi");
        p[0].host.ui().context.is_some()
    });
    let index = {
        let ui = player.host.ui();
        let menu = ui.context.as_ref().expect("taxi menu");
        menu.options
            .iter()
            .position(|o| o.title == title)
            .unwrap_or_else(|| panic!("no option {title}: {menu:?}"))
    };
    player.host.select_context(index);
    server.step(&mut [player]);
}
/// Drive in a straight line at `speed` m/s until `to`.
fn drive(server: &mut Sarebox, player: &mut Player, to: [f32; 3], speed: f32) {
    let mut at = natives::world_position(&player.pose);
    let mut last = Instant::now();
    let start = Instant::now();
    loop {
        let (dx, dy) = (to[0] - at[0], to[1] - at[1]);
        let left = (dx * dx + dy * dy).sqrt();
        if left < 1.0 {
            break;
        }
        // A test machine that stops for a moment must not look like a teleport.
        let step = (speed * last.elapsed().as_secs_f32().min(0.1)).min(left);
        last = Instant::now();
        at = [at[0] + dx / left * step, at[1] + dy / left * step, to[2]];
        player.place(at, true);
        server.step(&mut [player]);
        assert!(start.elapsed() < Duration::from_secs(20), "drive timed out");
    }
    server.settle(player);
}

#[test]
fn taxi_runs_are_started_checked_and_paid_by_the_server_once() {
    let mut server = taxi_server();
    assert!(server.shared.borrow().resources["sarebox_taxi"].started);
    let mut player = server.join();
    player.place(START, true);
    server.settle(&mut player);

    // Only taxi drivers get runs; signing up is checked on the server.
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the refusal", |_, p| {
        notified(p[0], "Only on-duty taxi drivers")
    });
    taxi_menu(&mut server, &mut player, "Sign up as a taxi driver");
    server.until(&mut [&mut player], "the taxi job", |_, p| {
        p[0].text().contains("Taxi - Recruit")
    });
    // Not in a car: no run.
    player.place(START, false);
    server.settle(&mut player);
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the car check", |_, p| {
        notified(p[0], "Get in a car first")
    });

    // A run: the server names the point and the fare (40 + 370 * 0.12).
    player.place(START, true);
    server.settle(&mut player);
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the route", |_, p| {
        p[0].text().contains("Taxi: drive to North Point")
    });
    assert!(
        player.text().contains("370 m north  |  fare $84"),
        "{}",
        player.text()
    );
    // A yellow blip on the dispatch point, with the GPS route to it.
    let blips = player.host.blips();
    assert_eq!(blips.len(), 1);
    assert_eq!(blips[0].label.as_deref(), Some("Taxi: North Point"));
    assert!(blips[0].route && blips[0].colour == 5);
    assert!((blips[0].position[1] - POINT[1]).abs() < 1.0);

    // Made-up events cannot pay, and teleporting there ends the run unpaid.
    for (name, payload) in [
        ("sarebox_taxi:server:finish", "[9999]"),
        ("sarebox_taxi:server:arrived", "[]"),
        ("sarebox:server:moneyChanged", "[1, \"cash\", 9999]"),
    ] {
        player.client.trigger(None, name, payload).unwrap();
    }
    player.place(POINT, true);
    server.until(&mut [&mut player], "the teleport check", |_, p| {
        notified(p[0], "position jumped")
    });
    assert!(!player.text().contains("Taxi:"));
    assert_eq!(cash(&player), "$500");
    assert!(player.host.blips().is_empty());

    // Driving there in time is paid once, and the menu no longer offers a
    // cancel for a finished run.
    player.place(START, true);
    server.settle(&mut player);
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the route", |_, p| {
        p[0].text().contains("Taxi: drive to")
    });
    drive(&mut server, &mut player, POINT, 85.0);
    // Cash and the notification are separate messages, so wait for both.
    server.until(&mut [&mut player], "the fare", |_, p| {
        cash(p[0]) == "$584" && notified(p[0], "Paid $84")
    });
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the cooldown", |_, p| {
        notified(p[0], "nothing for you yet")
    });
    server.idle(&mut [&mut player], 100);
    assert_eq!(cash(&player), "$584");

    // Too fast for the distance: not paid.
    drive(&mut server, &mut player, START, 85.0);
    thread::sleep(Duration::from_secs(2));
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the route", |_, p| {
        p[0].text().contains("Taxi: drive to")
    });
    drive(&mut server, &mut player, POINT, 150.0);
    server.until(&mut [&mut player], "the speed check", |_, p| {
        notified(p[0], "impossibly fast")
    });
    assert_eq!(cash(&player), "$584");

    // Going off duty cancels the run.
    player.place(START, true);
    server.settle(&mut player);
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the route", |_, p| {
        p[0].text().contains("Taxi: drive to")
    });
    player
        .client
        .trigger(None, "sarebox:server:toggleDuty", "[]")
        .unwrap();
    server.until(&mut [&mut player], "the duty check", |_, p| {
        notified(p[0], "no longer an on-duty taxi driver")
    });
    assert!(!player.text().contains("Taxi:"));
    player
        .client
        .trigger(None, "sarebox:server:toggleDuty", "[]")
        .unwrap();

    // Restarting the resource mid-run cancels it and clears the directions.
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the route", |_, p| {
        p[0].text().contains("Taxi: drive to")
    });
    server.run("restart sarebox_taxi");
    server.until(&mut [&mut player], "the restart", |_, p| {
        notified(p[0], "Taxi dispatch restarted") && !p[0].text().contains("Taxi:")
    });
    drive(&mut server, &mut player, POINT, 85.0);
    server.idle(&mut [&mut player], 100);
    assert_eq!(cash(&player), "$584");

    // Leaving mid-run ends it: nothing is paid on return.
    drive(&mut server, &mut player, START, 85.0);
    taxi_menu(&mut server, &mut player, "Take a dispatch");
    server.until(&mut [&mut player], "the route", |_, p| {
        p[0].text().contains("Taxi: drive to")
    });
    server.leave(player);
    let mut player = server.join();
    player.place(POINT, true);
    server.idle(&mut [&mut player], 100);
    assert_eq!(cash(&player), "$584");
    assert!(!player.text().contains("Taxi:"));
    // The fare was saved with the character.
    let saved = server.saved().to_string();
    assert!(saved.contains("\\\"cash\\\":584"), "{saved}");
}

/// A resource written the way a Qbox developer would, with only the resource
/// name changed (docs/sarebox-for-fivem-developers.md).
#[test]
fn a_qbox_style_resource_works_with_the_exports() {
    const SERVER: &str = r#"
      local core = exports.sarebox
      assert(core:CreateJobs({ fisher = { label = 'Fisher', type = 'boat', defaultDuty = false, offDutyPay = false,
        grades = { [0] = { name = 'Deckhand', payment = 40 }, [1] = { name = 'Captain', payment = 90, isboss = true } } } }))
      local function show(...) print('DEV ' .. json.encode({ ... })) end
      AddEventHandler('sarebox:server:setDuty', function(src, onDuty) show('duty', src > 0, onDuty) end)
      AddEventHandler('sarebox:server:playerLoggedOut', function(src, citizenid) show('left', src > 0, #citizenid) end)
      AddEventHandler('playerDropped', function() show('dropped', GetPlayerIdentifierByType(source, 'license') ~= nil) end)
      RegisterNetEvent('dev:start', function()
        local src = source
        local player = core:GetPlayer(src)
        local id = player.PlayerData.citizenid
        assert(core:GetSource(id) == src and core:GetSource('nobody') == 0)
        assert(core:GetPlayer(id).PlayerData.source == src and core:GetPlayer('nobody') == nil)
        assert(core:GetQBPlayers()[src].PlayerData.citizenid == id)
        assert(core:GetPlayersData()[1].citizenid == id)
        -- By server ID or citizen ID; refused changes and strangers give false.
        assert(core:AddMoney(src, 'cash', 100, 'test') and core:RemoveMoney(id, 'cash', 25, 'test'))
        assert(core:GetMoney(src, 'cash') == 575 and player.Functions.GetMoney('cash') == 575)
        assert(not core:RemoveMoney(src, 'cash', 576) and not core:AddMoney('nobody', 'cash', 1))
        core:SetMetadata(src, 'thirst', 80)
        assert(core:GetMetadata(id, 'thirst') == 80)
        -- Jobs and groups.
        assert(core:GetJobs().fisher.grades[1].isboss and core:GetJob('fisher').grades[0].payment == 40)
        assert(core:SetJob(src, 'fisher', 1) and not core:SetJob(src, 'fisher', 9))
        assert(core:GetGroups(src).fisher == 1)
        assert(core:HasGroup(src, 'fisher') and core:HasGroup(src, { 'police', 'fisher' }) and core:HasGroup(src, { fisher = 1 }))
        assert(not core:HasGroup(src, 'police') and not core:HasGroup(src, { fisher = 2 }) and not core:HasGroup('nobody', 'fisher'))
        assert(core:GetDutyCountJob('fisher') == 0)
        -- Character and gang.
        assert(core:GetPlayer(src).PlayerData.gang.name == 'none' and core:GetPlayer(src).PlayerData.charinfo.firstname ~= nil)
        core:SetCharInfo(src, 'lastname', 'Berg')
        assert(core:GetPlayer(src).PlayerData.charinfo.lastname == 'Berg')
        assert(core:CreateGangs({ harbour = { label = 'Harbour Crew', grades = { [0] = { name = 'Recruit' }, [1] = { name = 'Boss', isboss = true } } } }))
        assert(not core:SetGang(src, 'nobody') and core:SetGang(src, 'harbour', 1))
        assert(core:GetPlayer(src).PlayerData.gang.isboss and core:HasGroup(src, { harbour = 1 }) and core:GetGang('harbour').grades[0].name == 'Recruit')
        core:SetJobDuty(src, true)
        local count, list = core:GetDutyCountType('boat')
        assert(count == 1 and list[1] == src)
        core:Notify(src, 'Hello', 'success', 4000)
        show('server ok')
        TriggerClientEvent('dev:client', src)
      end)
      RegisterNetEvent('dev:done', function(...) show('client', ...) end)
    "#;
    const CLIENT: &str = r#"
      RegisterNetEvent('dev:client', function()
        local core = exports.sarebox
        local data = core:GetPlayerData()
        core:Notify('From the game', 'inform', 4000)
        TriggerServerEvent('dev:done', data.job.name, data.job.type, data.job.onduty, core:HasGroup({ fisher = 1 }),
          core:HasGroup('police'), core:GetGroups().fisher, GetResourceState('sarebox'))
      end)
      RegisterCommand('dev', function() TriggerServerEvent('dev:start') end)
    "#;
    let mut server = Sarebox::boot(&["ensure dev"], |root| {
        let folder = root.join("resources/[local]/dev");
        std::fs::create_dir_all(&folder).unwrap();
        for (name, text) in [
            (
                "fxmanifest.lua",
                "fx_version 'cerulean'\ngame 'common'\ndependency 'sarebox'\n\
                 server_script 'server.lua'\nclient_script 'client.lua'\n",
            ),
            ("server.lua", SERVER),
            ("client.lua", CLIENT),
        ] {
            std::fs::write(folder.join(name), text).unwrap();
        }
    });
    let mut player = server.join();
    server.until(&mut [&mut player], "the client script", |_, p| {
        p[0].host.resources().iter().any(|r| r == "dev")
    });
    player.command("/dev");
    let mut output = String::new();
    server.until(&mut [&mut player], "the client's answer", |s, _| {
        output += &s.output();
        assert!(!output.contains("SCRIPT ERROR"), "{output}");
        output.contains(r#"DEV ["client","fisher","boat",true,true,false,1,"started"]"#)
    });
    assert!(output.contains(r#"DEV ["duty",true,true]"#), "{output}");
    assert!(notified(&player, "Hello") && notified(&player, "From the game"));
    server.leave(player);
    let output = server.output();
    assert!(output.contains(r#"DEV ["left",true,8]"#), "{output}");
    assert!(output.contains(r#"DEV ["dropped",true]"#), "{output}");
}

#[test]
fn old_names_move_to_charinfo_and_gangs_wait_for_their_resource() {
    let gang = "exports.sarebox:CreateGang('harbour', { label = 'Harbour Crew', grades = {
        [0] = { name = 'Recruit' }, [1] = { name = 'Boss', isboss = true } } })";
    let mut server = Sarebox::boot(&[], |root| {
        let folder = root.join("resources/[local]/harbour");
        std::fs::create_dir_all(&folder).unwrap();
        let manifest =
            "fx_version 'cerulean'\ngame 'common'\ndependency 'sarebox'\nserver_script 's.lua'\n";
        std::fs::write(folder.join("fxmanifest.lua"), manifest).unwrap();
        std::fs::write(folder.join("s.lua"), gang).unwrap();
    });
    let player = server.join();
    server.leave(player);
    // A character from before `charinfo`, in a gang whose resource is not
    // started yet.
    script::with_db(&server.shared, |conn| {
        crate::db::Db::execute(
            conn,
            crate::db::Mode::Query,
            r#"UPDATE players SET charinfo = NULL, gang = '{"name":"harbour","grade":{"level":1}}',
               metadata = '{"identity":{"firstname":"Anna","lastname":"Berg","dob":"1990-02-03","gender":"f"}}'"#,
            &Json::Null,
        )
    })
    .unwrap();
    let mut player = server.join();
    let character = |server: &Sarebox| {
        let saved = server.saved();
        let saved = saved.as_object().unwrap();
        let (_, text) = saved
            .iter()
            .find(|(k, _)| k.starts_with("player:"))
            .unwrap();
        serde_json::from_str::<Json>(text.as_str().unwrap()).unwrap()
    };
    let data = character(&server);
    let info = serde_json::json!({ "firstname": "Anna", "lastname": "Berg", "birthdate": "1990-02-03", "gender": 1 });
    assert_eq!(data["charinfo"], info);
    assert!(data["metadata"]["identity"].is_null(), "{data}");
    assert_eq!(data["gang"]["name"], "none");
    server.run("ensure harbour");
    server.idle(&mut [&mut player], 5);
    let data = character(&server);
    assert_eq!(data["gang"]["label"], "Harbour Crew");
    assert_eq!(data["gang"]["isboss"], true);
    assert!(data["metadata"]["waitingGang"].is_null(), "{data}");
    let output = server.output();
    assert!(!output.contains("SCRIPT ERROR"), "{output}");
}
