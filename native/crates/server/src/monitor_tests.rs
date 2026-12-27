//! Hanging scripts are stopped, everything else goes on, and `resmon` and
//! the profiler say who used the time.
use crate::{
    console::Console,
    monitor,
    script::{self, Shared, State},
};
use std::{
    cell::RefCell,
    path::PathBuf,
    rc::Rc,
    time::{Duration, Instant},
};

struct Bench {
    root: PathBuf,
    shared: Shared,
    console: Console,
}
impl Bench {
    /// A server without a network, with these resources started in order.
    fn new(name: &str, resources: &[(&str, &str, &str)]) -> Self {
        let root = std::env::temp_dir().join(format!("sare-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        for (resource, manifest, script) in resources {
            let folder = root.join("resources").join(resource);
            std::fs::create_dir_all(&folder).unwrap();
            std::fs::write(
                folder.join("fxmanifest.lua"),
                format!("server_script 'server.lua'\n{manifest}"),
            )
            .unwrap();
            std::fs::write(folder.join("server.lua"), script).unwrap();
        }
        let shared: Shared = Rc::new(RefCell::new(State::new(root.join("resources"))));
        shared.borrow_mut().capture = Some(String::new());
        shared
            .borrow_mut()
            .convars
            .insert("sv_scriptTimeout".into(), "1".into());
        script::refresh(&shared).unwrap();
        for (resource, ..) in resources {
            if let Err(error) = script::start(&shared, resource) {
                script::out(&shared, format!("{resource}: {error:#}"));
            }
        }
        Self {
            root,
            console: Console::new(shared.clone()),
            shared,
        }
    }
    fn run(&mut self, line: &str) -> String {
        self.shared.borrow_mut().capture = Some(String::new());
        self.console.execute_line(0, line);
        self.output()
    }
    fn output(&self) -> String {
        self.shared
            .borrow_mut()
            .capture
            .replace(String::new())
            .unwrap()
    }
    fn convar(&self, name: &str) -> Option<String> {
        self.shared.borrow().convar(name).map(str::to_string)
    }
}
impl Drop for Bench {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.root);
    }
}

/// Runs `line` and checks that the server came back in good time.
fn stopped(bench: &mut Bench, line: &str) -> String {
    let begun = Instant::now();
    let output = bench.run(line);
    assert!(begun.elapsed() >= Duration::from_millis(900), "{line}");
    assert!(begun.elapsed() < Duration::from_secs(5), "{line}");
    assert!(output.contains("ran too long"), "{line}: {output}");
    output
}

#[test]
fn hanging_scripts_are_stopped_and_the_rest_goes_on() {
    let mut bench = Bench::new(
        "hang",
        &[
            (
                "hang",
                "",
                "RegisterCommand('loop', function() while true do end end)
                 RegisterCommand('caught', function() while true do pcall(function() while true do end end) end end)
                 RegisterCommand('wrapped', function() while true do pcall(coroutine.wrap(function() while true do end end)) end end)
                 exports('forever', function() while true do end end)
                 AddEventHandler('both', function() while true do end end)
                 RegisterCommand('threads', function()
                   CreateThread(function() Wait(0) while true do end end)
                   CreateThread(function()
                     Wait(0)
                     local n = 0
                     for i = 1, 3000000 do n = n + i end
                     SetConvar('innocent', 'done')
                   end)
                 end)
                 RegisterCommand('fine', function() SetConvar('fine', 'yes') end)",
            ),
            (
                "caller",
                "",
                "RegisterCommand('export', function() while true do pcall(function() exports.hang:forever() end) end end)
                 RegisterCommand('events', function() while true do TriggerEvent('both') end end)",
            ),
        ],
    );
    let output = stopped(&mut bench, "loop");
    assert!(output.contains("server.lua:1"), "says where: {output}");
    stopped(&mut bench, "caught");
    stopped(&mut bench, "wrapped");
    stopped(&mut bench, "export");
    stopped(&mut bench, "events");
    // Two threads are due in the same tick: only the hanging one ends.
    bench.run("threads");
    script::tick(&bench.shared);
    assert!(bench.output().contains("ran too long"));
    assert_eq!(bench.convar("innocent").as_deref(), Some("done"));
    bench.run("fine");
    assert_eq!(bench.convar("fine").as_deref(), Some("yes"));
}

#[test]
fn a_hanging_file_does_not_stop_the_server_from_starting() {
    // Loading gets a minute, so this checks the brake itself.
    let lua = mlua::Lua::new();
    monitor::install(&lua).unwrap();
    let bench = Bench::new("quiet", &[]);
    let begun = Instant::now();
    let result = monitor::enter(&bench.shared, "x", monitor::Cause::Command("x"), || {
        lua.load("while true do pcall(function() while true do end end) end")
            .exec()
    });
    assert!(result.unwrap_err().to_string().contains("ran too long"));
    assert!(begun.elapsed() < Duration::from_secs(3));
    // The same state works again afterwards.
    let sum: i64 = monitor::enter(&bench.shared, "x", monitor::Cause::Command("x"), || {
        lua.load("local n = 0 for i = 1, 100000 do n = n + 1 end return n")
            .eval()
    })
    .unwrap();
    assert_eq!(sum, 100_000);
}

#[test]
fn resmon_blames_the_resource_that_did_the_work() {
    let mut bench = Bench::new(
        "resmon",
        &[
            (
                "worker",
                "",
                "exports('work', function() local n = 0 for i = 1, 4000000 do n = n + i end return n end)
                 AddEventHandler('nobody:else', function() end)",
            ),
            (
                "asker",
                "",
                "RegisterCommand('ask', function() exports.worker:work() end)
                 RegisterCommand('oops', function() error('broken') end)",
            ),
        ],
    );
    bench.run("ask");
    bench.run("oops");
    let usage = monitor::usage(&bench.shared);
    assert_eq!(usage[0].resource, "worker");
    assert_eq!(usage[0].longest_cause, "export work");
    let asker = usage.iter().find(|u| u.resource == "asker").unwrap();
    assert!(
        usage[0].cpu > asker.cpu * 5.0,
        "{} {}",
        usage[0].cpu,
        asker.cpu
    );
    assert_eq!((usage[0].errors, asker.errors), (0, 1));
    assert!(usage[0].memory > 0);
    let all = bench.run("resmon");
    assert!(
        all.contains("worker") && all.contains("of one core"),
        "{all}"
    );
    let one = bench.run("resmon asker");
    assert!(one.contains("command ask"), "{one}");
    assert!(bench.run("resmon missing").contains("not running"));
    // A resource without a handler is not called at all.
    script::dispatch(&bench.shared, "nobody:else", 0, &[], false);
    assert!(bench.run("resmon worker").contains("event nobody:else"));
    assert!(!bench.run("resmon asker").contains("event nobody:else"));
}

#[test]
fn the_profiler_writes_a_trace_with_nested_calls() {
    let mut bench = Bench::new(
        "profiler",
        &[
            ("inner", "", "exports('get', function() return 1 end)"),
            (
                "outer",
                "",
                "RegisterCommand('go', function() exports.inner:get() end)",
            ),
        ],
    );
    assert!(bench.run("profiler").contains("Usage"));
    assert!(bench.run("profiler record 60").contains("60 s"));
    assert!(bench.run("profiler record 5").contains("already"));
    bench.run("go");
    assert!(bench.run("profiler stop").contains("Recorded 2 calls"));
    let file = std::fs::read_dir(bench.root.join("profiles"))
        .unwrap()
        .next()
        .unwrap()
        .unwrap()
        .path();
    let trace: serde_json::Value =
        serde_json::from_str(&std::fs::read_to_string(file).unwrap()).unwrap();
    let events = trace["traceEvents"].as_array().unwrap();
    let at = |name: &str| {
        let e = events.iter().find(|e| e["name"] == name).unwrap();
        let begun = e["ts"].as_u64().unwrap();
        (begun, begun + e["dur"].as_u64().unwrap())
    };
    let (outer, inner) = (at("outer: command go"), at("inner: export get"));
    assert!(outer.0 <= inner.0 && inner.1 <= outer.1 + 1);
}

#[test]
fn version_constraints_and_missing_files_are_explained() {
    let bench = Bench::new(
        "constraints",
        &[
            (
                "old",
                "dependency '/sare:0.1'\nserver_script 'more/*.lua'",
                "",
            ),
            ("future", "dependency '/sare:99.0'", ""),
            ("typo", "dependency '/sare:new'", ""),
            ("cfx", "dependencies { '/server:5181', '/onesync' }", ""),
        ],
    );
    let output = bench.output();
    let started = |name: &str| bench.shared.borrow().resources[name].started;
    assert!(started("old") && started("cfx"), "{output}");
    assert!(!started("future") && !started("typo"));
    assert!(
        output.contains("future needs SARE 99.0 or newer"),
        "{output}"
    );
    assert!(
        output.contains("typo: '/sare:new' is not a version"),
        "{output}"
    );
    assert!(
        output.contains("old: no file matches more/*.lua"),
        "{output}"
    );
}

/// A small web service: says what it was sent.
fn echo_service() -> (String, std::sync::Arc<tiny_http::Server>) {
    let server = std::sync::Arc::new(tiny_http::Server::http("127.0.0.1:0").unwrap());
    let url = format!("http://{}", server.server_addr());
    let listening = server.clone();
    std::thread::spawn(move || {
        while let Ok(mut request) = listening.recv() {
            let mut body = String::new();
            let _ = request.as_reader().read_to_string(&mut body);
            let token = request
                .headers()
                .iter()
                .find(|h| h.field.equiv("X-Token"))
                .map_or(String::new(), |h| h.value.to_string());
            let missing = request.url() == "/missing";
            let text = format!("{} {} {token} {body}", request.method(), request.url());
            let mut answer = tiny_http::Response::from_string(text);
            if missing {
                answer = answer.with_status_code(404);
            }
            for header in ["X-Service: echo", "X-Many: a", "X-Many: b"] {
                answer.add_header(header.parse::<tiny_http::Header>().unwrap());
            }
            let _ = request.respond(answer);
        }
    });
    (url, server)
}

#[test]
fn scripts_make_web_requests() {
    let (url, service) = echo_service();
    let script = format!(
        r#"
        local url = '{url}'
        RegisterCommand('ask', function()
            PerformHttpRequest(url .. '/hook', function(status, body, headers, err)
                print('posted', status, body, headers['X-Service'], #(headers['x-many'] or ''), tostring(err))
                error('after the answer')
            end, 'POST', json.encode({{ content = 'hi' }}), {{ ['X-Token'] = 'secret' }})
            CreateThread(function()
                local status, body, _, err = PerformHttpRequestAwait(url .. '/missing')
                print('awaited', status, body, err)
            end)
            PerformHttpRequest('file:///etc/passwd', function(status, body, _, err)
                print('refused', status, tostring(body), err)
            end)
        end)
        "#
    );
    let mut bench = Bench::new("http", &[("web", "", &script)]);
    let mut said = bench.run("ask");
    assert!(!said.contains("posted"), "the answer comes later: {said}");
    let wait = |bench: &Bench, said: &mut String, until: &[&str]| {
        let begun = Instant::now();
        while !until.iter().all(|text| said.contains(text)) {
            assert!(begun.elapsed() < Duration::from_secs(10), "{said}");
            crate::http::tick(&bench.shared);
            script::tick(&bench.shared);
            said.push_str(&bench.output());
            std::thread::sleep(Duration::from_millis(5));
        }
    };
    wait(&bench, &mut said, &["posted", "awaited", "refused"]);
    assert!(
        said.contains("posted\t200\tPOST /hook secret {\"content\":\"hi\"}\techo\t2\tnil"),
        "{said}"
    );
    assert!(said.contains("awaited\t404\tGET /missing"), "{said}");
    assert!(said.contains("HTTP 404"), "{said}");
    assert!(said.contains("refused\t0\tnil\tThe address"), "{said}");
    assert!(said.contains("after the answer"), "{said}");

    bench.run("set sv_httpAllow example.com");
    said = bench.run("ask");
    wait(&bench, &mut said, &["posted", "awaited"]);
    assert!(
        said.contains("sv_httpAllow does not list 127.0.0.1"),
        "{said}"
    );

    // A restarted resource does not get the answers of its earlier self.
    bench.run("set sv_httpAllow \"\"");
    bench.run("ask");
    script::stop(&bench.shared, "web").unwrap();
    script::start(&bench.shared, "web").unwrap();
    std::thread::sleep(Duration::from_millis(300));
    crate::http::tick(&bench.shared);
    script::tick(&bench.shared);
    let after = bench.output();
    assert!(
        !after.contains("posted") && !after.contains("ERROR"),
        "{after}"
    );
    service.unblock();
}

#[test]
fn a_resource_with_a_web_page_starts_with_a_clear_warning() {
    let bench = Bench::new(
        "nui",
        &[
            ("phone", "ui_page 'html/index.html'", "print('running')"),
            ("plain", "", ""),
        ],
    );
    let output = bench.output();
    assert_eq!(output.matches("SARE does not support").count(), 1);
    assert!(output.contains("phone: WARNING"), "{output}");
    assert!(output.contains("running"), "{output}");
}
