//! Replication, control, interactions and lost connections with real
//! sessions over loopback, through the whole server.
use super::sarebox_tests::{Player, Sarebox};
use super::tests::{temp_root, words};
use super::*;
use sa_net::entities::{ModelRef, NetEntity, ENTITIES_EVENT};
use sa_net::{EntityMove, NetEvent, Pose, Report};

struct Game {
    session: sa_net::Session,
    pose: Pose,
    report: Report,
    events: Vec<NetEvent>,
}
impl Game {
    fn join(address: SocketAddr, name: &str, at: [f32; 3]) -> Self {
        Self::from(sa_net::Session::join(address, name).unwrap(), at)
    }
    fn from(session: sa_net::Session, at: [f32; 3]) -> Self {
        let pose = Pose {
            position: natives::runtime_position(at),
            ..Pose::default()
        };
        Self {
            session,
            pose,
            report: Report::default(),
            events: Vec::new(),
        }
    }
    fn walk(&mut self, to: [f32; 3]) {
        self.pose.position = natives::runtime_position(to);
    }
    fn entity(&self, handle: u32) -> Option<NetEntity> {
        let list = self.report.entities.as_ref()?;
        let found = list.iter().find(|(e, _)| e.state.handle == handle);
        found.map(|(e, _)| e.clone())
    }
    fn ask(&self, name: &str, handle: u32) {
        let payload = format!("[{handle}]");
        self.session.trigger(None, name, &payload).unwrap();
    }
    fn refused(&mut self) -> Option<String> {
        let at = self
            .events
            .iter()
            .position(|e| e.name == networking::REFUSED)?;
        Some(self.events.remove(at).payload)
    }
}
struct Stage {
    server: Server,
    known: BTreeMap<u32, String>,
    root: PathBuf,
}
impl Stage {
    fn new(extra: &[&str]) -> Self {
        let root = temp_root();
        let mut lines = vec!["endpoint_add_tcp 127.0.0.1:0", "ensure chat"];
        lines.extend(extra);
        let commands = lines.iter().map(|l| words(l)).collect();
        let server = boot(commands, root.join("resources")).unwrap();
        Self {
            server,
            known: BTreeMap::new(),
            root,
        }
    }
    fn address(&self) -> SocketAddr {
        self.server.session.address
    }
    fn lua<T: mlua::FromLuaMulti>(&self, code: &str) -> T {
        let state = self.server.shared.borrow();
        let lua = state.resources["chat"].lua.clone().unwrap();
        drop(state);
        lua.load(code).eval().unwrap()
    }
    fn until(
        &mut self,
        games: &mut [&mut Game],
        what: &str,
        mut done: impl FnMut(&mut [&mut Game], &Stage) -> bool,
    ) {
        let start = Instant::now();
        loop {
            for game in games.iter_mut() {
                if let Some(report) = game.session.update(game.pose) {
                    game.report = report;
                }
                game.events.extend(game.session.events());
            }
            let server = &mut self.server;
            pump(
                &server.shared,
                &mut server.console,
                &server.session,
                &mut self.known,
            )
            .unwrap();
            serve_rcon(
                &server.session,
                &mut server.console,
                &mut Default::default(),
            );
            if done(games, self) {
                return;
            }
            let said: Vec<_> = games
                .iter()
                .map(|g| (g.report.connected, g.report.status.clone()))
                .collect();
            assert!(
                start.elapsed() < Duration::from_secs(20),
                "waiting: {what}: {said:?}"
            );
            thread::sleep(Duration::from_millis(3));
        }
    }
    fn settle(&mut self, games: &mut [&mut Game], time: Duration) {
        let start = Instant::now();
        self.until(games, "time", |_, _| start.elapsed() >= time);
    }
    fn placed(&self, id: u32, x: f32) -> bool {
        let state = self.server.shared.borrow();
        let peer = state.peers.iter().find(|p| p.id == id);
        id != 0 && peer.is_some_and(|p| (natives::world_position(&p.pose)[0] - x).abs() < 0.1)
    }
}
impl Drop for Stage {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.root);
    }
}

#[test]
fn entities_reach_the_players_near_them_and_older_games_by_events() {
    let mut stage = Stage::new(&[]);
    let mut near = Game::join(stage.address(), "Near", [0.0; 3]);
    let mut far = Game::join(stage.address(), "Far", [4000.0, 0.0, 0.0]);
    let older = sa_net::Session::join_as_older_game(stage.address(), "Older").unwrap();
    let mut older = Game::from(older, [4000.0, 0.0, 0.0]);
    let h: u32 = stage.lua(
        "H = CreateObject('crate', 10.0, 0.0, 0.0, true, true, false)
         SetEntityVelocity(H, 2.0, 0.0, 0.0) return H",
    );
    stage.until(&mut [&mut near, &mut far, &mut older], "entity", |g, _| {
        g[0].entity(h).is_some_and(|e| e.state.position[0] > 11.0)
            && g[2].events.iter().any(|e| e.name == ENTITIES_EVENT)
            && g[1].report.entities.is_some()
    });
    assert_eq!(near.entity(h).unwrap().velocity, [2.0, 0.0, 0.0]);
    assert!(far.entity(h).is_none(), "4 km away");
    assert!(near.events.iter().all(|e| e.name != ENTITIES_EVENT));
    // A landmark is seen from far away; a deleted one by nobody.
    stage.lua::<()>("SetEntityDistanceCullingRadius(H, 6000.0)");
    stage.until(&mut [&mut near, &mut far], "landmark", |g, _| {
        g[1].entity(h).is_some()
    });
    stage.lua::<()>("DeleteEntity(H)");
    stage.until(&mut [&mut near, &mut far], "deleted", |g, _| {
        g[0].entity(h).is_none() && g[1].entity(h).is_none()
    });
}

#[test]
fn players_control_only_what_the_server_lets_them() {
    let mut stage = Stage::new(&[]);
    let mut a = Game::join(stage.address(), "A", [0.0; 3]);
    let mut b = Game::join(stage.address(), "B", [5.0, 0.0, 0.0]);
    let h: u32 = stage.lua(
        "Owners = {}
         AddEventHandler('sare:entityOwnerChanged', function(_, new) Owners[#Owners + 1] = new end)
         H = CreateObject('crate', 1.0, 0.0, 0.0, true, true, false) return H",
    );
    stage.until(&mut [&mut a, &mut b], "joined", |g, s| {
        s.placed(g[0].report.local_id, 0.0)
            && s.placed(g[1].report.local_id, 5.0)
            && g[0].entity(h).is_some()
    });
    let (ida, idb) = (a.report.local_id, b.report.local_id);
    // Not without the server's say.
    a.ask(networking::REQUEST_CONTROL, h);
    stage.until(&mut [&mut a, &mut b], "refusal", |g, _| {
        g[0].refused()
            .is_some_and(|p| p.contains("not controllable"))
    });
    stage.lua::<()>("SetEntityControllable(H, true)");
    a.ask(networking::REQUEST_CONTROL, h);
    stage.until(&mut [&mut a, &mut b], "control", |g, _| {
        g.iter()
            .all(|g| g.entity(h).is_some_and(|e| e.owner == ida))
    });
    // First come, first served.
    b.ask(networking::REQUEST_CONTROL, h);
    stage.until(&mut [&mut a, &mut b], "taken", |g, _| {
        g[1].refused().is_some_and(|p| p.contains("taken"))
    });
    let to = |g: &Game, x: f32| EntityMove {
        handle: h,
        epoch: g.entity(h).unwrap().epoch,
        position: [x, 0.0, 0.0],
        heading: 45.0,
        velocity: [0.0; 3],
    };
    // The owner's move counts, the other player's does not.
    a.session.set_entity_moves(&[to(&a, 3.0)]);
    b.session.set_entity_moves(&[to(&b, 9.0)]);
    stage.until(&mut [&mut a, &mut b], "move", |g, _| {
        g[1].entity(h).is_some_and(|e| e.state.position[0] == 3.0)
    });
    stage.settle(&mut [&mut a, &mut b], Duration::from_millis(200));
    assert_eq!(b.entity(h).unwrap().state.position[0], 3.0);
    // A move no player can make is undone, and a script's word is final.
    a.session.set_entity_moves(&[to(&a, 900.0)]);
    stage.settle(&mut [&mut a, &mut b], Duration::from_millis(200));
    assert_eq!(b.entity(h).unwrap().state.position[0], 3.0);
    stage.lua::<()>("SetEntityCoords(H, 2.0, 0.0, 0.0)");
    stage.until(&mut [&mut a, &mut b], "server move", |g, _| {
        g[1].entity(h).is_some_and(|e| e.state.position[0] == 2.0)
    });
    // The owner leaves: the server has it again, and B can have it.
    a.session.set_entity_moves(&[]);
    drop(a);
    stage.until(&mut [&mut b], "owner left", |g, _| {
        g[0].entity(h).is_some_and(|e| e.owner == 0)
    });
    b.ask(networking::REQUEST_CONTROL, h);
    stage.until(&mut [&mut b], "handed on", |g, _| {
        g[0].entity(h).is_some_and(|e| e.owner == idb)
    });
    let owners: Vec<u32> = stage.lua("return Owners");
    assert_eq!(owners, [ida, 0, idb]);
}

#[test]
fn interactions_are_checked_by_the_server_and_the_first_one_wins() {
    let mut stage = Stage::new(&["set sv_respawnTime 0"]);
    let mut a = Game::join(stage.address(), "A", [0.0; 3]);
    let mut b = Game::join(stage.address(), "B", [2.0, 0.0, 0.0]);
    let h: u32 = stage.lua(
        "Uses = {}
         AddEventHandler('sare:entityInteract', function(h) Uses[#Uses + 1] = source end)
         H = CreateObject('chest', 1.0, 0.0, 0.0, true, true, false)
         SetEntityInteraction(H, { label = 'Open', distance = 3.0, cooldown = 600000 })
         return H",
    );
    stage.until(&mut [&mut a, &mut b], "joined", |g, s| {
        s.placed(g[0].report.local_id, 0.0) && s.placed(g[1].report.local_id, 2.0)
    });
    // The prompt reaches the games.
    let bag = |g: &Game| {
        let mut all = g.events.iter();
        all.any(|e| e.name.starts_with("__sare:bag") && e.payload.contains("Open"))
    };
    stage.until(&mut [&mut a, &mut b], "prompt", |g, _| {
        bag(g[0]) && bag(g[1])
    });
    // Both use it at once: one gets it.
    a.ask(networking::INTERACT, h);
    b.ask(networking::INTERACT, h);
    let mut busy = 0;
    stage.until(&mut [&mut a, &mut b], "one winner", |g, _| {
        for g in g {
            busy += usize::from(g.refused().is_some_and(|p| p.contains("busy")));
        }
        busy == 1
    });
    assert_eq!(stage.lua::<usize>("return #Uses"), 1);
    // Free again, but out of reach, then dead, then in another instance.
    stage.lua::<()>("SetEntityInteraction(H, { distance = 3.0, cooldown = 0 })");
    a.walk([20.0, 0.0, 0.0]);
    stage.until(&mut [&mut a, &mut b], "walked", |g, s| {
        s.placed(g[0].report.local_id, 20.0)
    });
    a.ask(networking::INTERACT, h);
    stage.until(&mut [&mut a, &mut b], "too far", |g, _| {
        g[0].refused().is_some_and(|p| p.contains("too far"))
    });
    let idb = b.report.local_id;
    stage.lua::<()>(&format!("SetEntityHealth({idb}, 0.0)"));
    b.ask(networking::INTERACT, h);
    stage.until(&mut [&mut a, &mut b], "dead", |g, _| {
        g[1].refused().is_some_and(|p| p.contains("dead"))
    });
    stage.lua::<()>(&format!(
        "RespawnPlayer({idb}) SetPlayerRoutingBucket({idb}, 4)"
    ));
    b.ask(networking::INTERACT, h);
    stage.until(&mut [&mut a, &mut b], "other instance", |g, _| {
        g[1].refused().is_some_and(|p| p.contains("gone"))
    });
    assert_eq!(stage.lua::<usize>("return #Uses"), 1);
}

#[test]
fn a_player_decides_over_their_life_only_when_the_server_lets_them() {
    let life = |stage: &Stage, id: u32| -> (i64, i64, bool) {
        stage.lua(&format!(
            "return GetEntityHealth({id}), GetPedArmour({id}), IsEntityDead({id})"
        ))
    };
    let tell = |g: &Game, what: &str, value: f32| {
        let payload = serde_json::json!([what, value]).to_string();
        g.session
            .trigger(None, crate::combat::LIFE, &payload)
            .unwrap();
    };
    for allowed in [false, true] {
        let rule = format!("set sv_clientHealth {allowed}");
        let mut stage = Stage::new(&["set sv_respawnTime 0", &rule]);
        let mut a = Game::join(stage.address(), "A", [0.0; 3]);
        stage.until(&mut [&mut a], "joined", |g, s| {
            s.placed(g[0].report.local_id, 0.0)
        });
        let id = a.report.local_id;
        stage.lua::<()>(
            "RegisterNetEvent('heard') AddEventHandler('heard', function() Heard = true end)",
        );
        tell(&a, "armour", 40.0);
        tell(&a, "health", 60.0);
        a.session.trigger(None, "heard", "[]").unwrap();
        stage.until(&mut [&mut a], "heard", |_, s| s.lua("return Heard == true"));
        let expected = if allowed {
            (60, 40, false)
        } else {
            (100, 0, false)
        };
        assert_eq!(life(&stage, id), expected);
        if !allowed {
            continue;
        }
        tell(&a, "health", 0.0);
        stage.until(&mut [&mut a], "dead", |_, s| life(s, id).2);
        tell(&a, "revive", 0.0);
        stage.until(&mut [&mut a], "alive", |_, s| life(s, id).0 == 100);
        // Armour goes first when somebody shoots.
        combat::damage(&stage.server.shared, id, 50.0, Some((id, "PISTOL")));
        assert_eq!(life(&stage, id), (90, 0, false));
    }
}

#[test]
fn an_interrupted_player_keeps_their_place_and_scripts_hear_about_it() {
    let mut stage = Stage::new(&[]);
    let line = sa_net::conditioner::Conditioner::start(
        stage.address(),
        sa_net::conditioner::Link::PERFECT,
    )
    .unwrap();
    let mut a = Game::join(line.address(), "A", [0.0; 3]);
    stage.lua::<()>(
        "Seen = {}
         for _, e in ipairs({ 'sare:playerInterrupted', 'sare:playerResumed', 'playerDropped' }) do
             AddEventHandler(e, function() Seen[#Seen + 1] = e end)
         end",
    );
    stage.until(&mut [&mut a], "joined", |g, s| {
        s.placed(g[0].report.local_id, 0.0) && g[0].report.quality.udp
    });
    let id = a.report.local_id;
    let session = stage.server.session.clone();
    stage.until(&mut [&mut a], "ping", |_, _| {
        session
            .link_quality(id)
            .is_some_and(|l| l.udp && l.connected)
    });
    let ping: u32 = stage.lua(&format!("return GetPlayerPing({id})"));
    assert!(ping < 200, "{ping}");
    line.set_down(true);
    stage.until(&mut [&mut a], "interrupted", |_, s| {
        s.lua::<usize>("return #Seen") == 1
    });
    stage.lua::<()>("TriggerClientEvent('missed', -1, 'hello')");
    line.set_down(false);
    stage.until(&mut [&mut a], "resumed", |g, s| {
        s.lua::<usize>("return #Seen") == 2 && g[0].events.iter().any(|e| e.name == "missed")
    });
    assert_eq!(a.report.local_id, id);
    let seen: Vec<String> = stage.lua("return Seen");
    assert_eq!(seen, ["sare:playerInterrupted", "sare:playerResumed"]);
}

#[test]
fn rcon_works_on_the_games_own_udp_port() {
    let mut stage = Stage::new(&["set rcon_password secret"]);
    let socket = std::net::UdpSocket::bind("127.0.0.1:0").unwrap();
    socket.set_nonblocking(true).unwrap();
    let mut buffer = [0; 2048];
    for (command, reply) in [("wrong status", "Invalid"), ("secret sv_hostname", "SARE")] {
        let mut packet = vec![0xff; 4];
        packet.extend(format!("rcon {command}").as_bytes());
        socket.send_to(&packet, stage.address()).unwrap();
        stage.until(&mut [], "rcon reply", |_, _| {
            socket.recv(&mut buffer).is_ok_and(|size| {
                let text = String::from_utf8_lossy(&buffer[4..size]);
                assert!(text.starts_with("print ") && text.contains(reply), "{text}");
                true
            })
        });
    }
}

#[test]
fn enforced_movement_puts_cheaters_back_and_script_teleports_through() {
    let mut stage = Stage::new(&["set sv_movementChecks enforce"]);
    assert_eq!(movement_mode(&stage.server.shared), "enforce");
    let mut a = Game::join(stage.address(), "A", [0.0; 3]);
    stage.until(&mut [&mut a], "joined", |g, s| {
        s.placed(g[0].report.local_id, 0.0)
    });
    let id = a.report.local_id;
    // Running at 80 m/s for seconds.
    let start = Instant::now();
    let mut x = 0.0;
    while a.report.correction.is_none() {
        assert!(start.elapsed() < Duration::from_secs(15));
        // By the clock: a slow machine takes fewer steps, not a slower run.
        x = 80.0 * start.elapsed().as_secs_f32();
        a.walk([x, 0.0, 0.0]);
        stage.settle(&mut [&mut a], Duration::from_millis(30));
    }
    let correction = a.report.correction.unwrap();
    let back = correction.position[0] + 2500.0;
    assert!(back < x - 100.0, "{back} of {x}");
    // The game goes back and plays on; a script may move it anywhere.
    a.walk([back, 0.0, 0.0]);
    a.session.corrected(correction.number);
    stage.until(&mut [&mut a], "back", |_, s| s.placed(id, back));
    stage.lua::<()>(&format!("SetEntityCoords({id}, 3000.0, 0.0, 0.0)"));
    a.walk([3000.0, 0.0, 0.0]);
    stage.until(&mut [&mut a], "teleport", |_, s| s.placed(id, 3000.0));
}

/// The example resource, with its own client script on two players' machines.
#[test]
fn the_example_resource_moves_opens_and_hands_over() {
    let resources = ["ensure chat", "ensure sare_networking"];
    let mut server = Sarebox::boot_with("freeroam", &resources, &[], |_| {});
    let (mut a, mut b) = (server.connect(), server.connect());
    a.place([100.0, 50.0, 5.0], false);
    b.place([97.0, 50.0, 5.0], false);
    server.until(&mut [&mut a, &mut b], "both joined", |s, p| {
        p.iter().all(|p| s.id(p) != 0)
    });
    server.settle(&mut a);
    server.settle(&mut b);
    let (ida, idb) = (server.id(&a), server.id(&b));
    a.command("/netdemo");
    server.until(&mut [&mut a, &mut b], "the demo", |_, p| {
        p.iter().all(|p| p.entities.len() == 3)
    });
    let find = |p: &Player, name: &str| {
        // A name with a space travels as its hash.
        let hash = ModelRef::Hash(sa_lua::cfxlua::joaat(name).into());
        let is = |e: &&NetEntity| [&ModelRef::Name(name.into()), &hash].contains(&&e.state.model);
        p.entities.iter().find(is).unwrap().clone()
    };
    let position = |p: &Player, name: &str| find(p, name).state.position;
    // The platform turns round at its end.
    server.until(&mut [&mut a, &mut b], "the platform", |_, p| {
        find(p[1], "Lift").velocity[0] < 0.0
    });
    assert!(position(&b, "Lift")[0] > 111.0);
    // The chest opens for one who stands at it.
    let chest = find(&a, "Signal crate").state.handle;
    let use_it = |p: &Player| {
        let payload = format!("[{chest}]");
        let name = networking::INTERACT;
        p.client.trigger(None, name, &payload).unwrap();
    };
    use_it(&b);
    use_it(&a);
    let told = |p: &Player, text: &str| p.chat.iter().any(|c| c.contains(text));
    server.until(&mut [&mut a, &mut b], "the chest", |_, p| {
        told(p[0], "opened 1 times") && p[1].host.ui().notifications.len() == 1
    });
    assert!(!told(&b, "You opened"));
    // B carries the crate; A cannot take it until B puts it down.
    b.command("/carry");
    server.until(&mut [&mut a, &mut b], "carrying", |_, p| {
        p[1].text().contains("Put down") && find(p[0], "Crate").owner == idb
    });
    b.place([95.0, 50.0, 5.0], false);
    server.until(&mut [&mut a, &mut b], "carried", |_, p| {
        (position(p[0], "Crate")[0] - 95.0).abs() < 0.1
    });
    a.place([96.0, 50.0, 5.0], false);
    server.settle(&mut a);
    a.command("/carry");
    server.idle(&mut [&mut a, &mut b], 50);
    assert_eq!(find(&a, "Crate").owner, idb);
    b.command("/carry");
    a.command("/carry");
    server.until(&mut [&mut a, &mut b], "handed over", |_, p| {
        find(p[1], "Crate").owner == ida && p[1].text().is_empty()
    });
}

#[test]
fn large_events_arrive_whole_and_floods_are_reported() {
    let mut stage = Stage::new(&[]);
    let mut a = Game::join(stage.address(), "A", [0.0; 3]);
    let older = sa_net::Session::join_as_older_game(stage.address(), "Older").unwrap();
    let mut older = Game::from(older, [0.0; 3]);
    stage.lua::<()>(
        "RegisterNetEvent('big', function(text, n)
           TriggerClientEvent('big:back', source, text, n + 1)
           TriggerClientEvent('after', source)
         end)
         -- More state than fits in one message, for players who join later.
         for i = 1, 200 do GlobalState['key' .. i] = ('v'):rep(100) end",
    );
    let text = "\"æ\\🚗".repeat(12_000);
    let payload = serde_json::json!([text, 1]).to_string();
    assert!(payload.len() > 100_000);
    stage.until(&mut [&mut a, &mut older], "joined", |g, _| {
        g.iter()
            .all(|g| g.report.connected && g.report.revision > 0)
    });
    for game in [&a, &older] {
        game.session.trigger(None, "big", &payload).unwrap();
    }
    stage.until(&mut [&mut a, &mut older], "back", |g, _| {
        g.iter().all(|g| g.events.iter().any(|e| e.name == "after"))
    });
    for game in [&a, &older] {
        let names: Vec<&str> = game.events.iter().map(|e| e.name.as_str()).collect();
        let at = names.iter().position(|n| *n == "big:back").unwrap();
        assert!(at < names.iter().position(|n| *n == "after").unwrap());
        let back: Vec<Json> = serde_json::from_str(&game.events[at].payload).unwrap();
        assert_eq!(
            (back[0].as_str(), back[1].as_i64()),
            (Some(&*text), Some(2))
        );
    }
    let too_big = format!("[\"{}\"]", "x".repeat(sa_net::MAX_LARGE_PAYLOAD));
    assert!(a.session.trigger(None, "big", &too_big).is_err());

    let mut late = Game::join(stage.address(), "Late", [0.0; 3]);
    stage.until(&mut [&mut a, &mut late], "all state", |g, _| {
        let bags = g[1].events.iter().find(|e| e.name == "__sare:bags");
        bags.is_some_and(|e| e.payload.matches("key").count() == 200)
    });

    stage.server.shared.borrow_mut().capture = Some(String::new());
    for _ in 0..400 {
        a.session.trigger(None, "spam", "[]").unwrap();
    }
    stage.until(&mut [&mut a], "flood", |_, s| {
        let state = s.server.shared.borrow();
        let said = state.capture.as_deref().unwrap_or_default();
        said.contains("sent too many events") && said.contains("spam")
    });
}
