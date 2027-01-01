//! End-to-end: the shipped server-data resources with a real client socket.
use super::*;
use serde_json::json;

const TESTER: &str = r#"
exports('double', function(x) return x * 2 end)
RegisterCommand('ping', function(src, args)
  TriggerClientEvent('test:pong', src, args[1], exports.tester:double(21), GetPlayerName(src))
end, false)
RegisterCommand('secret', function(src) SetConvar('secret_ran', tostring(src)) end, true)
AddEventHandler('chatMessage', function(src, name, message)
  if message == 'cancel me' then CancelEvent() end
end)
CreateThread(function()
  Wait(50)
  SetConvar('tester_thread', 'done')
end)
local v = vector3(1, 2, 3) + vector3(1, 1, 1)
SetConvar('tester_vector', ('%s %d %d %d %.1f'):format(type(v), v.x, v.y, v.z, #(vector3(3, 4, 0) - vector3(0, 0, 0))))
SetConvar('tester_json', json.encode({ a = 1 }))
-- ox_lib sets state bags with msgpack-packed values.
local packed = msgpack.pack({ a = 1, b = { 'x' } })
SetStateBagValue('global', 'packed', packed, #packed, true)
SetConvar('tester_bag', json.encode(GlobalState.packed) .. ' ' .. json.encode(msgpack.unpack(packed)))
SetConvar('tester_bool', tostring(GetConvarBool('missing_bool', true)))
-- CfxLua syntax and library, also in chunks compiled with load().
local n, none = 1, nil
n += 2
local loaded = load('local t = { a = 1 } t.a *= 5 return t?.a')()
SetConvar('tester_cfx', ('%d %d %s %d %s %s %s'):format(n, `adder`, tostring(none?.x), loaded,
  table.type({ 1, 2 }), table.type({ a = 1 }), (select(2, string.strsplit('%:', 'a:b:c', 2)))))
local nano, micro = os.nanotime(), os.microtime()
assert(math.type(nano) == 'integer' and micro <= os.microtime())
"#;

pub fn temp_root() -> PathBuf {
    // Servers only admit signed players (sv_requireIdentity), and the
    // identity is per process: every test signs with the same secret.
    sa_net::set_identity_secret(crate::sarebox_tests::SECRET);
    static NEXT: std::sync::atomic::AtomicUsize = std::sync::atomic::AtomicUsize::new(0);
    let unique = NEXT.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    let root = std::env::temp_dir().join(format!("sare-server-{}-{unique}", std::process::id()));
    let _ = std::fs::remove_dir_all(&root);
    template::create(&root, "freeroam").unwrap();
    let tester = root.join("resources/[local]/tester");
    std::fs::create_dir_all(&tester).unwrap();
    std::fs::write(
        tester.join("fxmanifest.lua"),
        "fx_version 'cerulean'\ngame 'gta5'\nserver_script 'server.lua'\nclient_script 'client.lua'",
    )
    .unwrap();
    std::fs::write(tester.join("server.lua"), TESTER).unwrap();
    std::fs::write(
        tester.join("client.lua"),
        "RegisterCommand('hi', function() print('hi') end)",
    )
    .unwrap();
    root
}

pub fn words(line: &str) -> Vec<String> {
    cfg::parse_line(line).remove(0)
}

#[test]
fn template_cfg_uses_only_known_commands() {
    let root = temp_root();
    let shared: Shared = Rc::new(RefCell::new(State::new(root.join("resources"))));
    shared.borrow_mut().capture = Some(String::new());
    let mut console = Console::new(shared.clone());
    console.execute_line(
        0,
        &format!("exec \"{}\"", root.join("server.cfg").display()),
    );
    let output = shared.borrow_mut().capture.take().unwrap();
    assert!(!output.contains("No such command"), "{output}");
    assert_eq!(
        console.boot_resources,
        [
            "mapmanager",
            "chat",
            "moderation",
            "spawnmanager",
            "basic-gamemode",
            "sare-map-grove"
        ]
    );
    assert_eq!(console.endpoints[0].port(), 7777);
    assert_eq!(shared.borrow().convar("sv_hostname"), Some("SARE Freeroam"));
    assert!(shared.borrow().server_info.contains("sv_projectName"));
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn every_template_cfg_runs_and_sarebox_starts_its_resources() {
    for (name, ..) in template::TEMPLATES {
        let root =
            std::env::temp_dir().join(format!("sare-template-{}-{name}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        template::create(&root, name).unwrap();
        let shared: Shared = Rc::new(RefCell::new(State::new(root.join("resources"))));
        shared.borrow_mut().capture = Some(String::new());
        let mut console = Console::new(shared.clone());
        console.execute_line(
            0,
            &format!("exec \"{}\"", root.join("server.cfg").display()),
        );
        let output = shared.borrow_mut().capture.take().unwrap();
        assert!(!output.contains("No such command"), "{name}: {output}");
        if name == "sarebox" {
            assert!(console.boot_resources.contains(&"[sarebox]".to_string()));
        }
        std::fs::remove_dir_all(root).unwrap();
    }
    assert!(template::choose(Some("SAREBOX")).is_ok_and(|t| t == "sarebox"));
    assert!(template::choose(Some("qbox")).is_err());
}

#[test]
fn default_resources_spawn_chat_commands_acl_and_exports() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "sv_hostname \"Test Server\"",
        "sv_maxclients 4",
        "ensure basic-gamemode",
        "ensure chat",
        "ensure sare-map-grove",
        "ensure tester",
        "add_ace group.admin command allow",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    assert_eq!(session.max_clients(), 4);
    for name in [
        "mapmanager",
        "spawnmanager",
        "basic-gamemode",
        "chat",
        "sare-map-grove",
        "tester",
    ] {
        assert!(
            shared.borrow().resources[name].started,
            "{name} not started"
        );
    }
    assert_eq!(shared.borrow().convar("gametype"), Some("Freeroam"));
    assert_eq!(shared.borrow().convar("mapname"), Some("sare-map-grove"));
    assert_eq!(
        shared.borrow().convar("tester_vector"),
        Some("vector3 2 3 4 5.0")
    );
    assert_eq!(shared.borrow().convar("tester_json"), Some(r#"{"a":1}"#));
    assert_eq!(
        shared.borrow().convar("tester_bag"),
        Some(r#"{"a":1,"b":["x"]} {"a":1,"b":["x"]}"#)
    );
    assert_eq!(shared.borrow().convar("tester_bool"), Some("true"));
    assert_eq!(
        shared.borrow().convar("tester_cfx"),
        Some("3 -1216765807 nil 5 array hash b:c")
    );

    let client = sa_net::Session::join(session.address, "Guest").unwrap();
    let mut known = BTreeMap::new();
    let received: RefCell<Vec<sa_net::NetEvent>> = RefCell::new(Vec::new());
    let mut run = |console: &mut Console, until: &mut dyn FnMut(&[sa_net::NetEvent]) -> bool| {
        let start = Instant::now();
        loop {
            client.update(sa_net::Pose::default());
            pump(&shared, console, &session, &mut known).unwrap();
            received.borrow_mut().extend(client.events());
            if until(&received.borrow()) {
                return;
            }
            assert!(
                start.elapsed() < Duration::from_secs(30),
                "timed out; got {:?}",
                received.borrow()
            );
            thread::sleep(Duration::from_millis(5));
        }
    };
    let named = |events: &[sa_net::NetEvent], name: &str| -> Vec<Vec<Json>> {
        events
            .iter()
            .filter(|e| e.name == name)
            .map(|e| serde_json::from_str(&e.payload).unwrap())
            .collect()
    };

    // spawnmanager moves the joining player to a Grove Street spawn point.
    run(&mut console, &mut |e| {
        !named(e, "__sare:setCoords").is_empty()
    });
    let coords = &named(&received.borrow(), "__sare:setCoords")[0];
    let x = coords[0].as_f64().unwrap();
    assert!((2200.0..2520.0).contains(&x), "{coords:?}");
    run(&mut console, &mut |e| {
        !named(e, "chat:addSuggestions").is_empty()
    });
    assert!(named(&received.borrow(), "chat:addSuggestions")[0][0]
        .to_string()
        .contains("/respawn"));
    // The thread waits 50 ms from its first tick, which a fast join can beat.
    run(&mut console, &mut |_| {
        shared.borrow().convar("tester_thread") == Some("done")
    });

    // Unrestricted script command from a player, through an export.
    client
        .trigger(None, "__cfx_internal:commandFallback", r#"["/ping hello"]"#)
        .unwrap();
    run(&mut console, &mut |e| !named(e, "test:pong").is_empty());
    assert_eq!(
        named(&received.borrow(), "test:pong")[0],
        vec![Json::from("hello"), Json::from(42), Json::from("Guest")]
    );

    // Restricted command needs the ACL.
    let id = shared.borrow().peers[0].id;
    client
        .trigger(None, "__cfx_internal:commandFallback", r#"["secret"]"#)
        .unwrap();
    client
        .trigger(
            None,
            "__cfx_internal:commandFallback",
            r#"["ping denied-check"]"#,
        )
        .unwrap();
    run(&mut console, &mut |e| named(e, "test:pong").len() == 2);
    assert_eq!(shared.borrow().convar("secret_ran"), None);
    console.execute_line(0, &format!("add_principal player.{id} group.admin"));
    client
        .trigger(None, "__cfx_internal:commandFallback", r#"["secret"]"#)
        .unwrap();
    let shared_check = shared.clone();
    run(&mut console, &mut |_| {
        shared_check.borrow().convar("secret_ran").is_some()
    });
    assert_eq!(
        shared.borrow().convar("secret_ran").map(str::to_string),
        Some(id.to_string())
    );

    // Chat: a cancelled message is not broadcast; a normal one is.
    client
        .trigger(
            None,
            "_chat:messageEntered",
            r#"["Guest",[255,255,255],"cancel me"]"#,
        )
        .unwrap();
    client
        .trigger(
            None,
            "_chat:messageEntered",
            r#"["Spoofed",[255,255,255],"hello all"]"#,
        )
        .unwrap();
    let chat = |e: &[sa_net::NetEvent]| {
        named(e, "chat:addMessage")
            .into_iter()
            .filter(|m| m[0]["args"][0] == "Guest")
            .collect::<Vec<_>>()
    };
    run(&mut console, &mut |e| !chat(e).is_empty());
    let messages = chat(&received.borrow());
    assert_eq!(messages.len(), 1);
    assert_eq!(messages[0][0]["args"][1], "hello all");

    // Events not registered with RegisterNetEvent are ignored from clients.
    client
        .trigger(None, "chatMessage", r#"[1,"x","y"]"#)
        .unwrap();

    // Live resource control.
    console.execute_line(0, "restart tester");
    assert!(shared.borrow().resources["tester"].started);
    console.execute_line(0, "stop tester");
    assert!(!shared.borrow().commands.contains_key("ping"));
    console.execute_line(0, "clientkick 999 nobody");
    console.execute_line(0, &format!("clientkick {id} Bye"));
    let start = Instant::now();
    while !client
        .update(sa_net::Pose::default())
        .is_some_and(|r| r.status.contains("Bye"))
    {
        assert!(start.elapsed() < Duration::from_secs(30));
        thread::sleep(Duration::from_millis(5));
    }
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn category_ensure_starts_scripts_and_enabled_native_resources_only() {
    let root = temp_root();
    for (name, enabled) in [("native-on", true), ("native-off", false)] {
        let folder = root.join("resources/[local]").join(name);
        std::fs::create_dir_all(&folder).unwrap();
        std::fs::write(
            folder.join("mod.json"),
            format!(r#"{{"schema_version":2,"enabled":{enabled},"name":"{name}"}}"#),
        )
        .unwrap();
    }
    let commands = ["endpoint_add_tcp 127.0.0.1:0", "ensure [local]"]
        .iter()
        .map(|l| words(l))
        .collect();
    let Server {
        shared,
        mut console,
        ..
    } = boot(commands, root.join("resources")).unwrap();
    let started = |name: &str| shared.borrow().resources[name].started;
    assert!(started("tester") && started("native-on") && !started("native-off"));
    assert!(!started("chat"));
    // Native assets are fixed after boot; script resources stay live.
    console.execute_line(0, "stop native-on");
    assert!(started("native-on"));
    console.execute_line(0, "ensure [system]");
    assert!(started("chat"));
    drop(console);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn resources_started_later_hear_about_the_earlier_ones() {
    let root = temp_root();
    for (name, script) in [
        ("first", ""),
        (
            "second",
            "AddEventHandler('onServerResourceStart', function(name) print('heard ' .. name) end)",
        ),
    ] {
        let folder = root.join("resources").join(name);
        std::fs::create_dir_all(&folder).unwrap();
        std::fs::write(folder.join("fxmanifest.lua"), "server_script 's.lua'").unwrap();
        std::fs::write(folder.join("s.lua"), script).unwrap();
    }
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure first",
        "ensure second",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server { shared, .. } = boot(commands, root.join("resources")).unwrap();
    shared.borrow_mut().capture = Some(String::new());
    script::tick(&shared);
    script::tick(&shared);
    let output = shared.borrow_mut().capture.take().unwrap();
    for name in ["first", "second"] {
        assert_eq!(
            output.matches(&format!("heard {name}")).count(),
            1,
            "{output}"
        );
    }
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn a_player_joining_during_a_start_gets_client_scripts_in_order() {
    let root = temp_root();
    template::create(&root, "freeroam").unwrap();
    let commands = ["endpoint_add_tcp 127.0.0.1:0", "ensure sare_lib"]
        .iter()
        .map(|l| words(l))
        .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let client = sa_net::Session::join(session.address, "Early").unwrap();
    let begun = Instant::now();
    let wait = |until: &mut dyn FnMut() -> bool| {
        while !until() {
            assert!(begun.elapsed() < Duration::from_secs(30), "timed out");
            client.update(sa_net::Pose::default());
            thread::sleep(Duration::from_millis(5));
        }
    };
    // Connected, but the server's main loop has not greeted them yet.
    wait(&mut || {
        let report = session.update(sa_net::Pose::default());
        report.is_some_and(|r| !r.peers.is_empty())
    });
    script::start(&shared, "sare_core").unwrap();
    script::start(&shared, "sare_jobs").unwrap();
    let mut known = BTreeMap::new();
    let mut announced: Vec<String> = Vec::new();
    wait(&mut || {
        pump(&shared, &mut console, &session, &mut known).unwrap();
        for event in client.events() {
            if event.name == "__sare:resource" {
                let args: Vec<String> = serde_json::from_str(&event.payload).unwrap();
                announced.push(args[0].clone());
            }
        }
        announced.len() >= 2
    });
    assert_eq!(announced, ["sare_lib", "sare_jobs"]);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn a_resources_web_page_is_announced_before_its_scripts_and_can_be_fetched() {
    let root = temp_root();
    let folder = root.join("resources/phone");
    std::fs::create_dir_all(folder.join("html/img")).unwrap();
    for (file, text) in [
        ("fxmanifest.lua", "ui_page 'html/index.html'\nclient_script 'c.lua'\nserver_script 's.lua'\nfiles { 'html/img/*.png' }"),
        ("c.lua", ""),
        ("s.lua", ""),
        ("html/index.html", "<p>phone</p>"),
        ("html/img/a.png", "picture"),
        ("html/secret.txt", "not listed"),
    ] {
        std::fs::write(folder.join(file), text).unwrap();
    }
    let commands = ["endpoint_add_tcp 127.0.0.1:0", "ensure phone"]
        .iter()
        .map(|l| words(l))
        .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let client = sa_net::Session::join(session.address, "Guest").unwrap();
    let (begun, mut known) = (Instant::now(), BTreeMap::new());
    let (mut announced, mut parts) = (Vec::new(), Vec::new());
    let mut page = None;
    while parts.is_empty() || announced.len() < 2 {
        assert!(begun.elapsed() < Duration::from_secs(30), "timed out");
        client.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        for event in client.events() {
            if event.name == "__sare:web" {
                let args: Vec<serde_json::Value> = serde_json::from_str(&event.payload).unwrap();
                page = sa_lua::web::Page::parse(&args);
                client.request_script(&page.as_ref().unwrap().parts[0]);
            }
            if event.name.starts_with("__sare:") {
                announced.push(event.name);
            }
        }
        parts.extend(client.take_scripts());
        thread::sleep(Duration::from_millis(5));
    }
    announced.retain(|name| name == "__sare:web" || name == "__sare:resource");
    assert_eq!(announced, ["__sare:web", "__sare:resource"]);
    assert_eq!(page.unwrap().page, "html/index.html");
    let text = String::from_utf8(parts.remove(0).1).unwrap();
    assert_eq!(
        text,
        "[[\"html/index.html\",12],[\"html/img/a.png\",7]]\n<p>phone</p>picture"
    );
    script::stop(&shared, "phone").unwrap();
    assert!(shared.borrow().web_pages.is_empty());
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn framework_examples_use_includes_provide_function_refs_and_state_bags() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "set sare_core_bannedNames \"Banned, Other\"",
        "ensure chat",
        "ensure sare_jobs",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    // sare_jobs depends on `sare-core`, which sare_core provides.
    for name in ["sare_lib", "sare_core", "sare_jobs"] {
        assert!(
            shared.borrow().resources[name].started,
            "{name} not started"
        );
    }
    assert_eq!(
        script::resolve(&shared, "sare-core").as_deref(),
        Some("sare_core")
    );
    let lua = shared.borrow().resources["sare_jobs"].lua.clone().unwrap();
    let same: bool = lua
        .load("return LoadResourceFile('sare-core', 'fxmanifest.lua'):find(\"provide 'sare-core'\", 1, true) ~= nil")
        .eval()
        .unwrap();
    assert!(same);

    let client = sa_net::Session::join(session.address, "Guest").unwrap();
    let mut known = BTreeMap::new();
    let mut received: Vec<sa_net::NetEvent> = Vec::new();
    let run = |console: &mut Console,
               known: &mut BTreeMap<u32, String>,
               received: &mut Vec<sa_net::NetEvent>,
               until: &dyn Fn(&[sa_net::NetEvent]) -> bool| {
        let start = Instant::now();
        loop {
            client.update(sa_net::Pose::default());
            pump(&shared, console, &session, known).unwrap();
            received.extend(client.events());
            if until(received) {
                return;
            }
            assert!(
                start.elapsed() < Duration::from_secs(30),
                "timed out; got {received:?}"
            );
            thread::sleep(Duration::from_millis(5));
        }
    };
    let messages = |events: &[sa_net::NetEvent]| -> Vec<String> {
        events
            .iter()
            .filter(|e| e.name == "chat:addMessage")
            .map(|e| {
                serde_json::from_str::<Vec<Json>>(&e.payload).unwrap()[0]["args"][1].to_string()
            })
            .collect()
    };
    let check = shared.clone();
    run(&mut console, &mut known, &mut received, &|_| {
        check
            .borrow()
            .bags
            .get("global")
            .and_then(|b| b.get("players"))
            == Some(&Json::from(1))
    });
    let id = shared.borrow().peers[0].id;
    let bag = format!("player:{id}");
    assert_eq!(shared.borrow().bags[&bag]["cash"], Json::from(500));

    // /job runs SetJob in sare_core through a function reference; the
    // state bag change handler in sare_jobs notifies the player.
    let send = |line: &str| {
        client
            .trigger(
                None,
                "__cfx_internal:commandFallback",
                &Json::Array(vec![line.into()]).to_string(),
            )
            .unwrap()
    };
    // Client scripts: sare_lib and sare_jobs reach the player and run in the
    // sandbox; the job menu sends `/job taxi` back through the server.
    let mut host = sa_lua::client::Host::new();
    let mut fed = 0;
    let start = Instant::now();
    while host.resources().len() < 2 {
        client.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        received.extend(client.events());
        for event in &received[fed..] {
            host.handle_event(&event.name, &event.payload);
        }
        fed = received.len();
        for sha in host.take_requests() {
            client.request_script(&sha);
        }
        for (sha, bytes) in client.take_scripts() {
            host.load(&sha, &bytes).unwrap();
        }
        host.tick(sa_lua::client::View::default());
        assert!(
            start.elapsed() < Duration::from_secs(30),
            "{:?}",
            host.take_outputs()
        );
        thread::sleep(Duration::from_millis(5));
    }
    assert_eq!(host.resources(), ["sare_jobs", "sare_lib"]);
    let errors: Vec<_> = host
        .take_outputs()
        .into_iter()
        .filter(|o| format!("{o:?}").contains("ERROR"))
        .collect();
    assert!(errors.is_empty(), "{errors:?}");
    assert!(host.key_pressed("F2"));
    let menu = host.ui().context.clone();
    let menu = menu.unwrap_or_else(|| panic!("no menu: {:?}", host.take_outputs()));
    assert_eq!(menu.options[0].description, "$120 per shift");
    host.select_context(0);
    for output in host.take_outputs() {
        if let sa_lua::client::Output::ServerEvent { name, payload } = output {
            assert_eq!(
                (name.as_str(), payload.as_str()),
                ("__cfx_internal:commandFallback", r#"["job taxi"]"#)
            );
            client.trigger(None, &name, &payload).unwrap();
        }
    }
    run(&mut console, &mut known, &mut received, &|e| {
        messages(e)
            .iter()
            .any(|m| m.contains("You now work as taxi"))
            && e.iter().any(|e| e.name == "sare:ui:notify")
    });
    for event in &received[fed..] {
        host.handle_event(&event.name, &event.payload);
    }
    assert_eq!(
        host.ui().notifications[0].description,
        "You now work as taxi"
    );
    assert_eq!(shared.borrow().bags[&bag]["job"], Json::from("taxi"));

    // /work: AddMoney through the player object, then a callback that
    // sare_lib stores and calls back into sare_core.
    send("/work");
    run(&mut console, &mut known, &mut received, &|e| {
        messages(e).iter().any(|m| m.contains("Cash: $620"))
    });
    assert_eq!(shared.borrow().bags[&bag]["cash"], Json::from(620));

    // Per-call callback references are freed; long-lived ones stay bounded.
    for _ in 0..3 {
        pump(&shared, &mut console, &session, &mut known).unwrap();
    }
    let held = shared.borrow().refs.len();
    send("/work");
    send("/work");
    run(&mut console, &mut known, &mut received, &|e| {
        messages(e).iter().any(|m| m.contains("Cash: $860"))
    });
    for _ in 0..3 {
        // Proxies are collected by Lua's GC; force it so the count is stable.
        for resource in ["sare_lib", "sare_core", "sare_jobs"] {
            let lua = shared.borrow().resources[resource].lua.clone().unwrap();
            lua.gc_collect().unwrap();
            lua.gc_collect().unwrap();
        }
        pump(&shared, &mut console, &session, &mut known).unwrap();
    }
    assert!(
        shared.borrow().refs.len() <= held,
        "{} > {held}",
        shared.borrow().refs.len()
    );

    // playerConnecting deferrals reject a banned name.
    let banned = sa_net::Session::join(session.address, "Banned").unwrap();
    let start = Instant::now();
    loop {
        pump(&shared, &mut console, &session, &mut known).unwrap();
        if banned
            .update(sa_net::Pose::default())
            .is_some_and(|r| r.status.contains("not allowed"))
        {
            break;
        }
        assert!(start.elapsed() < Duration::from_secs(30));
        thread::sleep(Duration::from_millis(5));
    }

    // Stopping the core stops sare_jobs, which depends on it, so nothing
    // keeps its stale references; ensuring sare_jobs brings both back.
    shared.borrow_mut().capture = Some(String::new());
    console.execute_line(0, "stop sare_core");
    assert!(!shared.borrow().resources["sare_jobs"].started);
    assert!(shared
        .borrow()
        .capture
        .as_ref()
        .unwrap()
        .contains("sare_jobs depends on sare_core; stopping it too."));
    assert!(shared
        .borrow()
        .refs
        .keys()
        .all(|k| !k.starts_with("sare_core:") && !k.starts_with("sare_jobs:")));
    console.execute_line(0, "ensure sare_jobs");
    assert!(shared.borrow().resources["sare_core"].started);
    // A restart of the core restarts its dependents after it.
    console.execute_line(0, "restart sare-core");
    for name in ["sare_core", "sare_jobs"] {
        assert!(shared.borrow().resources[name].started, "{name}");
    }
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn sarebox_saves_characters_by_license_and_admin_needs_the_acl() {
    sa_net::set_identity_secret("sarebox-test-player");
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure mapmanager",
        "ensure chat",
        "ensure spawnmanager",
        "ensure sare-map-grove",
        "ensure [sarebox]",
        "add_ace group.admin command allow",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    for name in ["sarebox_core", "sarebox_admin"] {
        assert!(
            shared.borrow().resources[name].started,
            "{name} not started"
        );
    }
    let mut known = BTreeMap::new();

    // Joins a player, runs their client scripts, and returns them once the
    // character is loaded on both sides.
    let join = |console: &mut Console, known: &mut BTreeMap<u32, String>| {
        let client = sa_net::Session::join(session.address, "Tester").unwrap();
        let mut host = sa_lua::client::Host::new();
        let start = Instant::now();
        loop {
            client.update(sa_net::Pose::default());
            pump(&shared, console, &session, known).unwrap();
            for event in client.events() {
                host.handle_event(&event.name, &event.payload);
            }
            for sha in host.take_requests() {
                client.request_script(&sha);
            }
            for (sha, bytes) in client.take_scripts() {
                host.load(&sha, &bytes).unwrap();
            }
            host.tick(sa_lua::client::View::default());
            for output in host.take_outputs() {
                match output {
                    sa_lua::client::Output::ServerEvent { name, payload } => {
                        client.trigger(None, &name, &payload).unwrap()
                    }
                    sa_lua::client::Output::Console(line) => {
                        assert!(!line.contains("ERROR"), "{line}")
                    }
                    _ => {}
                }
            }
            if host.ui().text.is_some() {
                return (client, host);
            }
            assert!(
                start.elapsed() < Duration::from_secs(30),
                "player did not load"
            );
            thread::sleep(Duration::from_millis(5));
        }
    };
    let drive = |console: &mut Console,
                 known: &mut BTreeMap<u32, String>,
                 client: &sa_net::Session,
                 host: &mut sa_lua::client::Host,
                 until: &dyn Fn(&sa_lua::client::Host) -> bool| {
        let start = Instant::now();
        while !until(host) {
            client.update(sa_net::Pose::default());
            pump(&shared, console, &session, known).unwrap();
            for event in client.events() {
                host.handle_event(&event.name, &event.payload);
            }
            host.tick(sa_lua::client::View::default());
            host.take_outputs();
            assert!(
                start.elapsed() < Duration::from_secs(30),
                "timed out: {:?}",
                host.ui()
            );
            thread::sleep(Duration::from_millis(5));
        }
    };
    let command = |client: &sa_net::Session, line: &str| {
        let payload = Json::Array(vec![line.into()]).to_string();
        client
            .trigger(None, "__cfx_internal:commandFallback", &payload)
            .unwrap();
    };

    let (client, mut host) = join(&mut console, &mut known);
    assert!(host
        .ui()
        .text
        .as_ref()
        .unwrap()
        .contains("$500  |  Bank $5000"));
    let id = shared.borrow().peers[0].id;
    let license = session.identity(id).expect("game sent an identity");
    assert_eq!(
        shared.borrow().bags[&format!("player:{id}")]["cash"],
        Json::from(500)
    );

    // Not an admin yet: the restricted command is refused.
    shared.borrow_mut().capture = Some(String::new());
    command(&client, &format!("/givemoney {id} cash 250"));
    let check = shared.clone();
    drive(&mut console, &mut known, &client, &mut host, &|_| {
        check
            .borrow()
            .capture
            .as_ref()
            .is_some_and(|c| c.contains("Access denied"))
    });
    // Admin by license, as server.cfg would grant it.
    console.execute_line(
        0,
        &format!("add_principal identifier.license:{license} group.admin"),
    );
    command(&client, &format!("/givemoney {id} cash 250"));
    drive(&mut console, &mut known, &client, &mut host, &|h| {
        h.ui().text.as_ref().is_some_and(|t| t.contains("$750"))
    });
    command(&client, &format!("/setjob {id} taxi 1"));
    drive(&mut console, &mut known, &client, &mut host, &|h| {
        h.ui()
            .text
            .as_ref()
            .is_some_and(|t| t.contains("Taxi - Driver"))
    });

    // Leaving saves the character; the same player comes back with it.
    drop(client);
    host.stop_all();
    let start = Instant::now();
    while !shared.borrow().peers.is_empty() {
        pump(&shared, &mut console, &session, &mut known).unwrap();
        assert!(start.elapsed() < Duration::from_secs(30));
        thread::sleep(Duration::from_millis(5));
    }
    let saved = crate::sarebox_tests::saved_characters(&shared).to_string();
    assert!(
        saved.contains(&license) && saved.contains("\\\"cash\\\":750"),
        "{saved}"
    );
    let (client, host) = join(&mut console, &mut known);
    let text = host.ui().text.clone().unwrap();
    assert!(
        text.contains("$750") && text.contains("Taxi - Driver"),
        "{text}"
    );
    drop(client);
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn routing_buckets_hide_players_in_other_instances() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure chat",
        "ensure sare_instances",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    assert!(shared.borrow().resources["sare_instances"].started);
    let a = sa_net::Session::join(session.address, "Alice").unwrap();
    let b = sa_net::Session::join(session.address, "Bob").unwrap();
    let mut known = BTreeMap::new();
    let names = |s: &sa_net::Session| -> Vec<String> {
        let mut names: Vec<String> = s
            .update(sa_net::Pose::default())
            .map(|r| r.peers.into_iter().map(|p| p.name).collect())
            .unwrap_or_default();
        names.sort();
        names
    };
    let mut run = |console: &mut Console, until: &mut dyn FnMut() -> bool| {
        let start = Instant::now();
        loop {
            pump(&shared, console, &session, &mut known).unwrap();
            if until() {
                return;
            }
            assert!(start.elapsed() < Duration::from_secs(30), "timed out");
            thread::sleep(Duration::from_millis(5));
        }
    };
    run(&mut console, &mut || {
        names(&a) == ["Alice", "Bob"] && names(&b) == ["Alice", "Bob"]
    });
    let alice = a.update(sa_net::Pose::default()).unwrap().local_id;
    let command = |client: &sa_net::Session, line: &str| {
        client
            .trigger(
                None,
                "__cfx_internal:commandFallback",
                &Json::Array(vec![line.into()]).to_string(),
            )
            .unwrap()
    };

    // /instance moves Alice into her own bucket: neither sees the other.
    command(&a, "/instance");
    run(&mut console, &mut || {
        names(&a) == ["Alice"] && names(&b) == ["Bob"]
    });
    assert_eq!(session.routing_bucket(alice), 1000 + alice);
    assert_eq!(
        shared.borrow().bags[&format!("player:{alice}")]["instance"],
        Json::from(1000 + alice)
    );
    // The native and the example's export agree; negative buckets fail.
    let lua = shared.borrow().resources["chat"].lua.clone().unwrap();
    let (native, export): (u32, u32) = lua
        .load(format!(
            "return GetPlayerRoutingBucket({alice}), exports.sare_instances:GetInstance({alice})"
        ))
        .eval()
        .unwrap();
    assert_eq!((native, export), (1000 + alice, 1000 + alice));
    assert!(lua
        .load(format!("SetPlayerRoutingBucket({alice}, -1)"))
        .exec()
        .is_err());

    // Bob joins the same instance by number, then both return.
    command(&b, &format!("/instance {}", 1000 + alice));
    run(&mut console, &mut || {
        names(&a) == ["Alice", "Bob"] && names(&b) == ["Alice", "Bob"]
    });
    command(&a, "/instance 0");
    run(&mut console, &mut || {
        names(&a) == ["Alice"] && names(&b) == ["Bob"]
    });
    command(&b, "/instance 0");
    run(&mut console, &mut || {
        names(&a) == ["Alice", "Bob"] && names(&b) == ["Alice", "Bob"]
    });
    assert_eq!(session.routing_bucket(alice), 0);
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn server_vehicles_reach_players_in_their_bucket_and_leave_with_their_resource() {
    use sa_net::entities::{parse_deletes, parse_entities, ENTITIES_EVENT, ENTITY_DELETE_EVENT};
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure chat",
        "ensure sare_instances",
        "ensure sare_vehicles",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let a = sa_net::Session::join_as_older_game(session.address, "Alice").unwrap();
    let b = sa_net::Session::join_as_older_game(session.address, "Bob").unwrap();
    let mut known = BTreeMap::new();
    // Each client's view: entity handle -> model, from replication events.
    type Views = [RefCell<BTreeMap<u32, String>>; 2];
    let views: Views = Default::default();
    let told: RefCell<Vec<(String, Json)>> = Default::default();
    let mut run = |console: &mut Console, until: &mut dyn FnMut(&Views) -> bool| {
        let start = Instant::now();
        loop {
            for (client, view) in [&a, &b].into_iter().zip(&views) {
                client.update(sa_net::Pose::default());
                for event in client.events() {
                    let mut view = view.borrow_mut();
                    let args = serde_json::from_str(&event.payload).unwrap_or_default();
                    told.borrow_mut().push((event.name.clone(), args));
                    if event.name == ENTITIES_EVENT {
                        for e in parse_entities(&event.payload) {
                            view.insert(e.handle, format!("{:?}", e.model));
                        }
                    } else if event.name == ENTITY_DELETE_EVENT {
                        for h in parse_deletes(&event.payload) {
                            view.remove(&h);
                        }
                    }
                }
            }
            pump(&shared, console, &session, &mut known).unwrap();
            if until(&views) {
                return;
            }
            assert!(
                start.elapsed() < Duration::from_secs(30),
                "timed out: {views:?}"
            );
            thread::sleep(Duration::from_millis(5));
        }
    };
    run(&mut console, &mut |_| shared.borrow().peers.len() == 2);
    let command = |client: &sa_net::Session, line: &str| {
        client
            .trigger(
                None,
                "__cfx_internal:commandFallback",
                &Json::Array(vec![line.into()]).to_string(),
            )
            .unwrap()
    };
    // Alice spawns a car: both players in bucket 0 get it.
    command(&a, "/car infernus");
    run(&mut console, &mut |v| {
        v[0].borrow().len() == 1 && v[1].borrow().len() == 1
    });
    let car = *views[0].borrow().keys().next().unwrap();
    assert!(views[1].borrow()[&car].contains("infernus"));
    let lua = shared.borrow().resources["chat"].lua.clone().unwrap();
    let (kind, model, all, exists): (u8, i64, usize, bool) = lua
        .load(format!(
            "return GetEntityType({car}), GetEntityModel({car}), #GetAllVehicles(), DoesEntityExist({car})"
        ))
        .eval()
        .unwrap();
    assert_eq!(
        (kind, model, all, exists),
        (2, i64::from(sa_lua::cfxlua::joaat("infernus")), 1, true)
    );
    // Its plate, lock and engine: scripts set all of it, and the driver's
    // game what a driver may.
    let (plate, kind): (String, String) = lua
        .load(format!(
            "SetVehicleNumberPlateText({car}, 'sare 1') SetVehicleDoorsLocked({car}, 2)
             return GetVehicleNumberPlateText({car}), GetVehicleType({car})"
        ))
        .eval()
        .unwrap();
    assert_eq!((&*plate, &*kind), ("SARE 1", "automobile"));
    let alice = shared.borrow().peers[0].id;
    let player_at = crate::natives::world_position(
        &shared
            .borrow()
            .peers
            .iter()
            .find(|peer| peer.id == alice)
            .unwrap()
            .pose,
    );
    let enter = |checked| crate::vehicles::enter(&shared, alice, car, checked);
    assert_eq!(enter(true), Err("It is locked."));
    lua.load(format!(
        "SetVehicleDoorsLocked({car}, 0)
         SetEntityCoords({car}, {}, {}, {})",
        player_at[0] + 6.0,
        player_at[1],
        player_at[2]
    ))
    .exec()
    .unwrap();
    assert_eq!(enter(true), Err("Too far away."));
    lua.load(format!(
        "SetEntityCoords({car}, {}, {}, {})",
        player_at[0], player_at[1], player_at[2]
    ))
    .exec()
    .unwrap();
    assert_eq!(enter(true), Ok(()));
    assert_eq!(enter(false), Ok(()));
    let say = |player: u32, change: Json| {
        let args = [car.into(), change];
        crate::vehicles::handle_event(&shared, player, sa_lua::vehicle::CHANGE, &args);
        crate::vehicles::state(&shared, car).unwrap()
    };
    let state = say(alice, json!({ "fuel": 12.5, "plate": "MINE", "driver": 0 }));
    assert_eq!(state["fuel"], 12.5);
    assert_eq!(state["plate"], "SARE 1");
    assert_eq!(
        (&state["driver"], &state["engine"]),
        (&json!(alice), &json!(true))
    );
    assert_eq!(say(alice + 1, json!({ "fuel": 99.0 }))["fuel"], 12.5);
    // The server moves it and holds it: the driver's car goes along.
    lua.load(format!(
        "SetEntityCoords({car}, 2400.0, -1650.0, 13.0) SetEntityHeading({car}, 90.0)
         FreezeEntityPosition({car}, true) FreezeEntityPosition({alice}, 1)"
    ))
    .exec()
    .unwrap();
    assert_eq!(say(alice, json!({ "frozen": false }))["frozen"], true);
    let granted = json!([car, "infernus", 2400.0, -1650.0, 13.0, 90.0]);
    run(&mut console, &mut |_| {
        let told = told.borrow();
        let got = |name: &str| told.iter().rev().find(|t| t.0 == name).map(|t| &t.1);
        let there = |args: &Json| args.as_array().unwrap()[..6] == granted.as_array().unwrap()[..];
        got(crate::vehicles::GRANTED).is_some_and(there)
            && got("__sare:freeze") == Some(&json!([true]))
    });
    // A game's own state values: only when the server allows them, and only
    // for the player and the car they drive.
    let set = |bag: String, key: &str| {
        let args = [
            bag.clone().into(),
            key.into(),
            json!({ "x": 1, "y": 2, "__sare_vector": true }),
        ];
        crate::script::client_bag(&shared, alice, &args);
        shared
            .borrow()
            .bags
            .get(&bag)
            .is_some_and(|b| b.contains_key(key))
    };
    assert!(!set(format!("player:{alice}"), "spot"));
    let off = ("sv_stateBagStrictMode".to_string(), "false".to_string());
    shared.borrow_mut().convars.extend([off]);
    assert!(set(format!("player:{alice}"), "spot"));
    assert!(set(format!("entity:{car}"), "spot"));
    assert!(!set("global".into(), "spot"));
    assert!(!set(format!("player:{}", alice + 1), "spot"));
    let kind: String = lua
        .load(format!("return tostring(Player({alice}).state.spot)"))
        .eval()
        .unwrap();
    assert_eq!(kind, "vector2(1.0, 2.0)");
    // What a player's hands do is theirs to say, in names a file may have.
    let hands = |value: Json| {
        assert!(crate::doing::handle_event(
            &shared,
            alice,
            "__sare:doing",
            &[value]
        ));
        let state = shared.borrow();
        let bag = state.bags.get(&format!("player:{alice}"));
        bag.and_then(|b| b.get("sare:doing").cloned())
    };
    let works = json!({ "clip": "work", "turn": 1, "repeat": true, "upper": false });
    assert_eq!(hands(works.clone()), Some(works.clone()));
    assert_eq!(hands(json!({ "clip": "../work" })), Some(works.clone()));
    assert_eq!(hands(json!("work")), Some(works));
    assert_eq!(hands(Json::Null), None);
    // So are their clothes, and the server's scripts change those too.
    let look = json!({ "body": 1, "outfit": 2, "pants": 3 });
    assert!(crate::doing::handle_event(
        &shared,
        alice,
        "__sare:wear",
        &[look]
    ));
    lua.load(format!(
        "SetPedComponentVariation({alice}, 11, 5, 2, 0) SetPedPropIndex({alice}, 1, 4, 0, true)
         local look = GetPlayerAppearance({alice})
         assert(look.body == 1 and look.outfit == 0 and look.pants == 3 and look.top == 5)
         assert(look.components['11'][2] == 2 and look.props['1'][1] == 4)
         ClearPedProp({alice}, 1)
         assert(not GetPlayerAppearance({alice}).props)"
    ))
    .exec()
    .unwrap();
    // Scripts for GTA V count health from 100 to 200.
    let health: Vec<i64> = lua
        .load(format!(
            "GetNumResourceMetadata = function() return 1 end GetResourceMetadata = function() return 'gta5' end
             SetEntityMaxHealth({alice}, 200) SetEntityHealth({alice}, 150)
             return {{ GetEntityHealth({alice}), GetEntityMaxHealth({alice}) }}"
        ))
        .eval()
        .unwrap();
    assert_eq!(health, [150, 200]);
    assert_eq!(shared.borrow().lives[&alice].health, 50.0);
    crate::vehicles::release(&shared, alice);
    // The last driver speaks for the empty car, nobody else does.
    let state = say(alice, json!({ "fuel": 99.0 }));
    assert_eq!(
        (&state["driver"], &state["fuel"]),
        (&json!(0), &json!(99.0))
    );
    assert_eq!(say(alice + 1, json!({ "fuel": 1.0 }))["fuel"], 99.0);
    // Moving it is replicated; Bob changing instance removes it for him only.
    lua.load(format!("SetEntityCoords({car}, 2401.0, -1652.0, 3.0)"))
        .exec()
        .unwrap();
    assert_eq!(
        shared.borrow().entities.get(car).unwrap().state.position,
        [2401.0, -1652.0, 3.0]
    );
    command(&b, "/instance 5");
    run(&mut console, &mut |v| {
        v[1].borrow().is_empty() && v[0].borrow().len() == 1
    });
    // Alice follows into instance 5 and her car follows her.
    command(&a, "/instance 5");
    run(&mut console, &mut |v| {
        let moved = shared.borrow().entities.get(car).unwrap().bucket == 5;
        moved && v[1].borrow().len() == 1 && v[0].borrow().len() == 1
    });
    // /dv deletes it for both.
    command(&a, "/dv");
    run(&mut console, &mut |v| {
        v[0].borrow().is_empty() && v[1].borrow().is_empty()
    });
    // Script entities leave with their resource; other resources' stay.
    command(&a, "/car taxi");
    let ped: u32 = lua
        .load("local p = CreatePed(4, GetHashKey('wmybar'), 0.0, 0.0, 3.0, 90.0, true, true) SetEntityRoutingBucket(p, 5) return p")
        .eval()
        .unwrap();
    run(&mut console, &mut |v| v[0].borrow().len() == 2);
    console.execute_line(0, "stop sare_vehicles");
    run(&mut console, &mut |v| {
        v[0].borrow().keys().copied().collect::<Vec<_>>() == [ped]
    });
    assert_eq!(
        lua.load("return #GetAllVehicles(), #GetAllPeds()")
            .eval::<(usize, usize)>()
            .unwrap(),
        (0, 3)
    );
    lua.load(format!("DeleteEntity({ped})")).exec().unwrap();
    run(&mut console, &mut |v| {
        v[0].borrow().is_empty() && v[1].borrow().is_empty()
    });
    std::fs::remove_dir_all(root).unwrap();
}

#[test]
fn oxmysql_api_saves_to_sqlite_and_migrations_run_once() {
    let root = temp_root();
    let bank = root.join("resources/[local]/bank_db");
    std::fs::create_dir_all(bank.join("migrations")).unwrap();
    std::fs::write(
        bank.join("fxmanifest.lua"),
        "fx_version 'cerulean'\ngame 'common'\ndependency 'oxmysql'\nserver_scripts { '@oxmysql/lib/MySQL.lua', 'server.lua' }",
    )
    .unwrap();
    std::fs::write(
        bank.join("migrations/001_accounts.sql"),
        "CREATE TABLE accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT UNIQUE NOT NULL, cash INTEGER NOT NULL DEFAULT 0, meta TEXT);",
    )
    .unwrap();
    std::fs::write(
        bank.join("server.lua"),
        r#"
local count = MySQL.scalar.await('SELECT count(*) FROM accounts')
if count == 0 then
  local id = MySQL.insert.await('INSERT INTO accounts (owner, cash, meta) VALUES (?, ?, ?)', { 'license:a', 100, { vip = true } })
  MySQL.insert.await('INSERT INTO accounts (owner) VALUES (@owner)', { owner = 'license:b' })
  local changed = MySQL.update.await('UPDATE accounts SET cash = cash + ? WHERE id = ?', { 50, id })
  local ok = MySQL.transaction.await({
    { query = 'UPDATE accounts SET cash = cash - 30 WHERE owner = ?', values = { 'license:a' } },
    { 'UPDATE accounts SET cash = cash + 30 WHERE owner = ?', { 'license:b' } },
  })
  local failed = MySQL.transaction.await({
    'UPDATE accounts SET cash = 0',
    'INSERT INTO accounts (owner) VALUES (\'license:a\')',
  })
  SetConvar('db_first', ('%d %d %s %s'):format(id, changed, tostring(ok), tostring(failed)))
end
local row = MySQL.single.await('SELECT * FROM accounts WHERE owner = ?', { 'license:b' })
local thrown = pcall(MySQL.query.await, 'SELEC broken')
SetConvar('db_row', ('%s %d %s %s %s'):format(row.owner, row.cash, tostring(row.meta), tostring(thrown),
  json.decode(MySQL.scalar.await('SELECT meta FROM accounts WHERE id = 1')).vip))
MySQL.query('SELECT owner FROM accounts ORDER BY id', function(rows)
  SetConvar('db_callback', #rows .. ' ' .. rows[2].owner)
end)
exports.oxmysql:scalar('SELECT cash FROM accounts WHERE id = ?', { 1 }, function(cash)
  SetConvar('db_export', tostring(cash))
end)
SetConvar('db_sync', tostring(GetConvar('db_callback', 'later')))
"#,
    )
    .unwrap();
    let start = |root: &Path| {
        let commands = ["endpoint_add_tcp 127.0.0.1:0", "ensure bank_db"]
            .iter()
            .map(|l| words(l))
            .collect();
        let server = boot(commands, root.join("resources")).unwrap();
        for _ in 0..5 {
            script::tick(&server.shared);
        }
        server
    };
    let server = start(&root);
    let convar = |name: &str| server.shared.borrow().convar(name).map(str::to_string);
    assert!(server.shared.borrow().resources["oxmysql"].started);
    assert_eq!(convar("db_first").as_deref(), Some("1 1 true false"));
    assert_eq!(
        convar("db_row").as_deref(),
        Some("license:b 30 nil false true")
    );
    assert_eq!(convar("db_sync").as_deref(), Some("later"));
    assert_eq!(convar("db_callback").as_deref(), Some("2 license:b"));
    assert_eq!(convar("db_export").as_deref(), Some("120"));
    drop(server);
    assert!(root.join("db/sare.db").is_file());

    // A restart keeps the data and does not run the migration again.
    let server = start(&root);
    let convar = |name: &str| server.shared.borrow().convar(name).map(str::to_string);
    assert_eq!(convar("db_first"), None);
    assert_eq!(
        convar("db_row").as_deref(),
        Some("license:b 30 nil false true")
    );
    drop(server);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn moderation_reports_reach_staff_and_mutes_silence_chat() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure chat",
        "ensure moderation",
        "add_ace group.admin command allow",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    assert!(shared.borrow().resources["moderation"].started);
    let a = sa_net::Session::join(session.address, "Alice").unwrap();
    let b = sa_net::Session::join(session.address, "Bob").unwrap();
    let mut known = BTreeMap::new();
    let inbox: RefCell<(Vec<sa_net::NetEvent>, Vec<sa_net::NetEvent>)> = RefCell::default();
    let mut run =
        |console: &mut Console,
         until: &mut dyn FnMut(&[sa_net::NetEvent], &[sa_net::NetEvent]) -> bool| {
            let start = Instant::now();
            loop {
                a.update(sa_net::Pose::default());
                b.update(sa_net::Pose::default());
                pump(&shared, console, &session, &mut known).unwrap();
                {
                    let mut inbox = inbox.borrow_mut();
                    inbox.0.extend(a.events());
                    inbox.1.extend(b.events());
                }
                let inbox = inbox.borrow();
                if until(&inbox.0, &inbox.1) {
                    return;
                }
                assert!(
                    start.elapsed() < Duration::from_secs(30),
                    "timed out: {inbox:?}"
                );
                thread::sleep(Duration::from_millis(5));
            }
        };
    // Chat lines a client received, as "author: text".
    let lines = |events: &[sa_net::NetEvent]| -> Vec<String> {
        events
            .iter()
            .filter(|e| e.name == "chat:addMessage")
            .map(|e| {
                let m: Json = serde_json::from_str(&e.payload).unwrap();
                format!(
                    "{}: {}",
                    m[0]["args"][0].as_str().unwrap_or(""),
                    m[0]["args"][1].as_str().unwrap_or("")
                )
            })
            .collect()
    };
    let has =
        |events: &[sa_net::NetEvent], text: &str| lines(events).iter().any(|l| l.contains(text));
    let id = |client: &sa_net::Session| {
        client
            .update(sa_net::Pose::default())
            .map_or(0, |r| r.local_id)
    };
    run(&mut console, &mut |_, _| {
        shared.borrow().peers.len() == 2 && id(&a) != 0 && id(&b) != 0
    });
    let (alice, bob) = (id(&a), id(&b));
    let command = |client: &sa_net::Session, line: &str| {
        client
            .trigger(
                None,
                "__cfx_internal:commandFallback",
                &Json::Array(vec![line.into()]).to_string(),
            )
            .unwrap()
    };
    let chat = |client: &sa_net::Session, text: &str| {
        client
            .trigger(
                None,
                "_chat:messageEntered",
                &serde_json::json!(["x", [255, 255, 255], text]).to_string(),
            )
            .unwrap()
    };

    let peers: Vec<u32> = shared.borrow().peers.iter().map(|p| p.id).collect();
    assert!(
        peers.contains(&alice) && peers.contains(&bob),
        "{peers:?} {alice} {bob}"
    );
    // Staff commands need the ACL: Bob's /mute does nothing.
    command(&b, &format!("/mute {alice} 5"));
    chat(&a, "hello bob");
    run(&mut console, &mut |_, b| has(b, "Alice: hello bob"));
    console.execute_line(0, &format!("add_principal player.{alice} group.admin"));

    // Bob reports Alice's griefing; Alice is staff and sees it at once.
    command(&b, &format!("/report {alice} rammed my car five times"));
    run(&mut console, &mut |a, b| {
        has(a, "Report #1: Bob reported Alice") && has(b, "Report #1 was sent to staff")
    });
    command(&b, &format!("/report {alice} again"));
    run(&mut console, &mut |_, b| has(b, "Wait a minute"));
    command(&a, "/reports");
    run(&mut console, &mut |a, _| has(a, "1 open."));

    // Muted, Bob's chat reaches nobody; unmuted, it does again. (Test
    // players share one identity, so the mute follows the license of both;
    // staff commands still work.)
    command(&a, &format!("/mute {bob} 10 spam"));
    run(&mut console, &mut |_, b| {
        has(b, "You are muted for 10 more minutes: spam.")
    });
    chat(&b, "buy gold now");
    run(&mut console, &mut |_, b| {
        has(b, "Moderation: You are muted.")
    });
    assert!(session.voice_muted(bob), "in voice chat too");
    command(&a, &format!("/unmute {bob}"));
    run(&mut console, &mut |_, b| {
        has(b, "You can chat and talk again.")
    });
    assert!(!session.voice_muted(bob));
    chat(&b, "sorry everyone");
    run(&mut console, &mut |a, _| has(a, "Bob: sorry everyone"));
    assert!(!has(&inbox.borrow().0, "buy gold now"));

    // Warnings are counted and the log keeps every action.
    command(&a, &format!("/warn {bob} no spawn killing"));
    run(&mut console, &mut |_, b| {
        has(b, "Warning from staff: no spawn killing (warning 1)")
    });
    let lua = shared.borrow().resources["moderation"].lua.clone().unwrap();
    let log: String = lua
        .load("return GetResourceKvpString('log')")
        .eval()
        .unwrap();
    for action in ["Report #1", "muted Bob", "unmuted Bob", "warned Bob"] {
        assert!(log.contains(action), "{action} missing from {log}");
    }

    // The staff menu: only staff get it, and the server checks every action.
    command(&a, "/staff");
    run(&mut console, &mut |a, _| {
        a.iter().any(|e| e.name == "moderation:menu")
    });
    let menu: Json = inbox
        .borrow()
        .0
        .iter()
        .find(|e| e.name == "moderation:menu")
        .map(|e| serde_json::from_str(&e.payload).unwrap())
        .unwrap();
    assert_eq!(menu[0].as_array().unwrap().len(), 2, "{menu}");
    assert_eq!(menu[1][0]["n"], 1, "the open report is listed");
    let act = |client: &sa_net::Session, payload: Json| {
        client
            .trigger(None, "moderation:action", &payload.to_string())
            .unwrap()
    };
    act(
        &b,
        serde_json::json!(["warn", [alice.to_string(), "revenge"]]),
    );
    run(&mut console, &mut |_, b| has(b, "Access denied."));
    act(&a, serde_json::json!(["closereport", ["1"]]));
    let check = shared.clone();
    run(&mut console, &mut |_, _| {
        check
            .borrow_mut()
            .kvp
            .get("moderation", "log")
            .is_some_and(|l| l.as_str().unwrap_or("").contains("closed report #1"))
    });
    assert!(!lua
        .load("return GetResourceKvpString('log')")
        .eval::<String>()
        .unwrap()
        .contains("revenge"));
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn moderation_client_script_compiles() {
    let source = template::FILES
        .iter()
        .find(|(path, _)| path.ends_with("moderation/client.lua"))
        .unwrap()
        .1;
    mlua::Lua::new().load(source).into_function().unwrap();
}

#[test]
fn speed_hacks_are_reported_to_staff_and_kicked_in_kick_mode() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure chat",
        "ensure moderation",
        "add_ace group.admin command allow",
        "set sv_movementChecks kick",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let staff = sa_net::Session::join(session.address, "Staff").unwrap();
    let cheat = sa_net::Session::join(session.address, "Cheater").unwrap();
    let mut known = BTreeMap::new();
    let start = Instant::now();
    let mut heard = Vec::new();
    let mut staff_id = 0;
    let mut admin = false;
    let mut kicked = false;
    while !kicked {
        assert!(
            start.elapsed() < Duration::from_secs(30),
            "timed out: {heard:?}"
        );
        // The cheater runs at 60 m/s on foot (render space: X and Z are ground).
        let t = start.elapsed().as_secs_f32();
        let pose = sa_net::Pose {
            position: [60.0 * t % 15000.0, 0.0, 0.0],
            ..sa_net::Pose::default()
        };
        let report = cheat.update(pose);
        kicked = report.is_some_and(|r| r.status.contains("moving faster"));
        if let Some(r) = staff.update(sa_net::Pose::default()) {
            staff_id = r.local_id;
        }
        if staff_id != 0 && !admin && shared.borrow().peers.len() == 2 {
            console.execute_line(0, &format!("add_principal player.{staff_id} group.admin"));
            admin = true;
        }
        pump(&shared, &mut console, &session, &mut known).unwrap();
        heard.extend(
            staff
                .events()
                .into_iter()
                .filter(|e| e.name == "chat:addMessage")
                .map(|e| e.payload),
        );
        thread::sleep(Duration::from_millis(20));
    }
    assert!(
        heard
            .iter()
            .any(|m| m.contains("Possible speed hack: Cheater")),
        "{heard:?}"
    );
    let lua = shared.borrow().resources["moderation"].lua.clone().unwrap();
    let log: String = lua
        .load("return GetResourceKvpString('log')")
        .eval()
        .unwrap();
    assert!(log.contains("Movement check: Cheater"), "{log}");
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn whitelist_commands_save_and_reach_the_session() {
    let root = temp_root();
    let commands = ["endpoint_add_tcp 127.0.0.1:0", "set sv_whitelist true"]
        .iter()
        .map(|l| words(l))
        .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    // Whitelisted but empty: this player (the test identity) is refused.
    let refused = sa_net::Session::join(session.address, "Guest").unwrap();
    let mut known = BTreeMap::new();
    let start = Instant::now();
    let license = loop {
        pump(&shared, &mut console, &session, &mut known).unwrap();
        let status = refused
            .update(sa_net::Pose::default())
            .map(|r| r.status)
            .unwrap_or_default();
        if let Some(license) = status.split("license:").nth(1) {
            break license.trim().to_string();
        }
        assert!(start.elapsed() < Duration::from_secs(30), "{status}");
        thread::sleep(Duration::from_millis(5));
    };
    console.execute_line(0, &format!("whitelist_add license:{license} Friend"));
    assert!(std::fs::read_to_string(root.join("whitelist.json"))
        .unwrap()
        .contains("Friend"));
    let admitted = sa_net::Session::join(session.address, "Guest").unwrap();
    let start = Instant::now();
    while shared.borrow().peers.is_empty() {
        admitted.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        assert!(start.elapsed() < Duration::from_secs(30));
        thread::sleep(Duration::from_millis(5));
    }
    console.execute_line(0, &format!("whitelist_remove {license}"));
    assert!(shared.borrow().whitelist.entries.is_empty());
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn server_owns_health_checks_hits_and_respawns_the_dead() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "ensure chat",
        "set sv_respawnTime 1",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let lua = shared.borrow().resources["chat"].lua.clone().unwrap();
    lua.load(
        "Killed = nil; Blocked = false
         AddEventHandler('weaponDamageEvent', function(sender, data)
           if Blocked then CancelEvent() end
         end)
         AddEventHandler('baseevents:onPlayerKilled', function(killer, data)
           Killed = { source, killer, data.weaponhash }
         end)",
    )
    .exec()
    .unwrap();
    let shooter = sa_net::Session::join(session.address, "Shooter").unwrap();
    let target = sa_net::Session::join(session.address, "Target").unwrap();
    let mut known = BTreeMap::new();
    let mut events: Vec<sa_net::NetEvent> = Vec::new();
    let mut target_x = 100.0;
    let mut step = |target_x: f32, events: &mut Vec<sa_net::NetEvent>| {
        let s = shooter.update(sa_net::Pose::default());
        let t = target.update(sa_net::Pose {
            position: [target_x, 0.0, 0.0],
            ..sa_net::Pose::default()
        });
        pump(&shared, &mut console, &session, &mut known).unwrap();
        events.extend(target.events());
        thread::sleep(Duration::from_millis(10));
        (s.map_or(0, |r| r.local_id), t.map_or(0, |r| r.local_id))
    };
    let start = Instant::now();
    let (shooter_id, target_id) = loop {
        assert!(start.elapsed() < Duration::from_secs(30));
        let ids = step(target_x, &mut events);
        let placed = shared
            .borrow()
            .peers
            .iter()
            .any(|p| p.id == ids.1 && p.pose.position[0] == target_x);
        if ids.0 != 0 && ids.1 != 0 && placed {
            break ids;
        }
    };
    let health = |shared: &Shared| -> i64 {
        let lua = shared.borrow().resources["chat"].lua.clone().unwrap();
        lua.load(format!("return GetEntityHealth(GetPlayerPed({target_id}))"))
            .eval()
            .unwrap()
    };
    let hit = |weapon: &str| {
        shooter
            .trigger(None, "__sare:hit", &format!("[{target_id},\"{weapon}\"]"))
            .unwrap();
    };
    // 100 m away: a pistol can't reach.
    hit("PISTOL");
    for _ in 0..20 {
        step(target_x, &mut events);
    }
    assert_eq!(health(&shared), 100);

    target_x = 3.0;
    let start = Instant::now();
    while shared
        .borrow()
        .peers
        .iter()
        .all(|p| p.id != target_id || p.pose.position[0] != target_x)
    {
        assert!(start.elapsed() < Duration::from_secs(10));
        step(target_x, &mut events);
    }
    // In range: a pistol hit takes 25; a second one at once is too fast.
    hit("PISTOL");
    hit("PISTOL");
    for _ in 0..20 {
        step(target_x, &mut events);
    }
    assert_eq!(health(&shared), 75);
    // Resources can cancel damage.
    lua.load("Blocked = true").exec().unwrap();
    thread::sleep(Duration::from_millis(300));
    hit("PISTOL");
    for _ in 0..20 {
        step(target_x, &mut events);
    }
    assert_eq!(health(&shared), 75);
    lua.load("Blocked = false").exec().unwrap();
    for _ in 0..3 {
        thread::sleep(Duration::from_millis(300));
        hit("PISTOL");
        for _ in 0..10 {
            step(target_x, &mut events);
        }
    }
    assert_eq!(health(&shared), 0);
    let killed: String = lua
        .load("return ('%s %s %s'):format(Killed[1], Killed[2], Killed[3])")
        .eval()
        .unwrap();
    assert_eq!(killed, format!("{target_id} {shooter_id} PISTOL"));
    assert!(events
        .iter()
        .any(|e| e.name == "__sare:health" && e.payload.starts_with("[0")));
    // Dead players take no more hits, and come back after sv_respawnTime.
    let start = Instant::now();
    while !events.iter().any(|e| e.name == "__sare:respawn") {
        assert!(start.elapsed() < Duration::from_secs(10));
        step(target_x, &mut events);
    }
    assert_eq!(health(&shared), 100);
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn replicated_state_bags_reach_games_and_late_joiners() {
    let root = temp_root();
    let commands = ["endpoint_add_tcp 127.0.0.1:0", "ensure chat"]
        .iter()
        .map(|l| words(l))
        .collect();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let lua = shared.borrow().resources["chat"].lua.clone().unwrap();
    let first = sa_net::Session::join(session.address, "First").unwrap();
    let mut known = BTreeMap::new();
    let mut heard: Vec<sa_net::NetEvent> = Vec::new();
    let start = Instant::now();
    while shared.borrow().peers.is_empty() {
        assert!(start.elapsed() < Duration::from_secs(30));
        first.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        thread::sleep(Duration::from_millis(10));
    }
    lua.load(
        "GlobalState.weather = 'rain'
         GlobalState:set('secret', 'server only', false)
         Player(1).state:set('job', 'police', true)",
    )
    .exec()
    .unwrap();
    let start = Instant::now();
    while !heard.iter().any(|e| e.payload.contains("police")) {
        assert!(start.elapsed() < Duration::from_secs(10));
        first.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        heard.extend(
            first
                .events()
                .into_iter()
                .filter(|e| e.name.starts_with("__sare:bag")),
        );
        thread::sleep(Duration::from_millis(10));
    }
    assert!(
        heard
            .iter()
            .any(|e| e.payload == r#"["global","weather","rain"]"#),
        "{heard:?}"
    );
    assert!(!heard.iter().any(|e| e.payload.contains("server only")));
    // A player joining later gets everything replicated so far at once.
    let late = sa_net::Session::join(session.address, "Late").unwrap();
    let mut snapshot = None;
    let start = Instant::now();
    while snapshot.is_none() {
        assert!(start.elapsed() < Duration::from_secs(30));
        first.update(sa_net::Pose::default());
        late.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        snapshot = late.events().into_iter().find(|e| e.name == "__sare:bags");
        thread::sleep(Duration::from_millis(10));
    }
    let snapshot = snapshot.unwrap().payload;
    assert!(
        snapshot.contains("rain") && snapshot.contains("police"),
        "{snapshot}"
    );
    assert!(!snapshot.contains("server only"), "{snapshot}");
    drop(session);
    drop(shared);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn a_video_reaches_everyone_and_late_joiners_and_staff_can_keep_it() {
    use sa_net::screens::{read_list, ASK, LIST, REFUSED};
    let root = temp_root();
    let commands = [words("endpoint_add_tcp 127.0.0.1:0")].into();
    let Server {
        shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let join = |name| sa_net::Session::join(session.address, name).unwrap();
    let (first, second) = (join("First"), join("Second"));
    let mut known = BTreeMap::new();
    let start = Instant::now();
    while shared.borrow().peers.len() < 2 {
        assert!(start.elapsed() < Duration::from_secs(30));
        first.update(sa_net::Pose::default());
        second.update(sa_net::Pose::default());
        pump(&shared, &mut console, &session, &mut known).unwrap();
        thread::sleep(Duration::from_millis(10));
    }
    // Runs the server until each of these games has heard `name`.
    let mut hear = |games: &[&sa_net::Session], name: &str| -> Vec<Vec<Json>> {
        let mut heard = vec![None; games.len()];
        let start = Instant::now();
        while heard.iter().any(Option::is_none) {
            assert!(start.elapsed() < Duration::from_secs(30), "no {name}");
            pump(&shared, &mut console, &session, &mut known).unwrap();
            for (game, heard) in games.iter().zip(&mut heard) {
                game.update(sa_net::Pose::default());
                for event in game.events().iter().filter(|e| e.name == name) {
                    *heard = serde_json::from_str(&event.payload).unwrap();
                }
            }
            thread::sleep(Duration::from_millis(10));
        }
        heard.into_iter().flatten().collect()
    };
    let ask = r#"["screen:square","https://youtu.be/A32FYuuD7RU"]"#;
    first.trigger(None, ASK, ask).unwrap();
    for list in hear(&[&first, &second], LIST) {
        let on = read_list(&list, Instant::now());
        assert_eq!(on["screen:square"].video.id, "A32FYuuD7RU");
    }
    let late = join("Late");
    assert_eq!(hear(&[&late], LIST)[0].len(), 1);
    let convars = |mode: &str| {
        let mut state = shared.borrow_mut();
        state.convars.insert("sv_videoScreens".into(), mode.into());
    };
    convars("staff");
    second.trigger(None, ASK, r#"["screen:square"]"#).unwrap();
    let why = hear(&[&second], REFUSED);
    assert!(why[0][0].as_str().unwrap().contains("staff"), "{why:?}");
    shared
        .borrow_mut()
        .acl
        .add_ace("builtin.everyone", "sare.screens", true);
    second.trigger(None, ASK, r#"["screen:square"]"#).unwrap();
    assert!(hear(&[&first, &second, &late], LIST)
        .iter()
        .all(Vec::is_empty));
    drop(session);
    let _ = std::fs::remove_dir_all(root);
}

#[test]
fn server_card_convars_reach_the_server_list() {
    let root = temp_root();
    let commands = [
        "endpoint_add_tcp 127.0.0.1:0",
        "sets sv_projectDesc \"Friendly city RP\"",
        "sets tags \"rp, norsk\"",
        "sets locale nb-NO",
    ]
    .iter()
    .map(|l| words(l))
    .collect();
    let Server {
        shared: _shared,
        mut console,
        session,
        publication: _,
    } = boot(commands, root.join("resources")).unwrap();
    let card = sa_net::query(session.address).unwrap().card.unwrap();
    assert_eq!(card.description, "Friendly city RP");
    assert_eq!(card.tags, ["rp", "norsk"]);
    assert_eq!(card.locale, "nb-NO");
    // Changed live from the console.
    console.execute_line(0, "set sv_rules \"Be nice|No cheating\"");
    console.execute_line(0, "set sv_discord https://discord.gg/sare");
    let card = sa_net::query(session.address).unwrap().card.unwrap();
    assert_eq!(card.rules, ["Be nice", "No cheating"]);
    assert_eq!(card.discord, "https://discord.gg/sare");
    drop(session);
    let _ = std::fs::remove_dir_all(root);
}
