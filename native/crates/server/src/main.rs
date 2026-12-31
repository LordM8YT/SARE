//! Headless SARE server laid out like a FiveM server: `server.cfg`,
//! `resources/[category]/<resource>/fxmanifest.lua` and server-side Lua.
//! No window, GPU, Steam or game installation is needed.
mod acl;
mod announce;
mod attach;
mod bans;
mod cfg;
mod combat;
mod console;
mod db;
mod doing;
mod entities;
mod http;
mod logs;
mod manifest;
mod monitor;
mod mysql;
mod natives;
mod networking;
mod panel;
mod schedule;
mod screens;
mod script;
mod template;
mod update;
mod vehicles;
mod world;

use anyhow::{Context, Result};
use console::Console;
use script::{out, Shared, State};
use serde_json::Value as Json;
use std::{
    cell::RefCell,
    collections::BTreeMap,
    io::{self, BufRead},
    net::SocketAddr,
    path::{Path, PathBuf},
    rc::Rc,
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};

const USAGE: &str = "sa-server [+exec server.cfg] [+set name value] [+ensure resource] ...
Run in a server-data folder containing server.cfg and resources/.
Without +exec, server.cfg runs first. When server.cfg is missing, the server
asks which template to create (or uses +set sv_template freeroam|sarebox|sare-rp|sare-rp-fjordvik|sare-rp-meridian).";

/// Which SARE this is, down to the commit it was built from.
fn about() -> String {
    format!(
        "SARE server {}, build {}, network protocol {}",
        env!("CARGO_PKG_VERSION"),
        env!("SARE_BUILD_ID"),
        sa_net::VERSION
    )
}

fn main() -> Result<()> {
    // Why a server did not start or stopped working is in its log too.
    run().inspect_err(|error| {
        let text = format!("The server ended: {error:#}");
        logs::note(Path::new("logs"), &text);
    })
}
fn run() -> Result<()> {
    let args: Vec<String> = std::env::args().skip(1).collect();
    if args.iter().any(|a| a == "--version" || a == "-V") {
        println!("{}", about());
        return Ok(());
    }
    if args.iter().any(|a| a == "--help" || a == "-h") {
        println!("{USAGE}\n\nConsole commands:\n{}", console::HELP);
        return Ok(());
    }
    anyhow::ensure!(
        args.is_empty() || args[0].starts_with('+'),
        "Arguments use FiveM syntax, e.g. +exec server.cfg. See --help."
    );
    let mut commands = cfg::parse_arguments(&args);
    // First start: create server.cfg and resources/ from a template when the
    // server would run server.cfg and it is missing.
    let execs: Vec<&str> = commands
        .iter()
        .filter(|c| c.first().is_some_and(|w| w == "exec"))
        .filter_map(|c| c.get(1).map(String::as_str))
        .collect();
    let needs_cfg = execs.is_empty() || execs.contains(&"server.cfg");
    if needs_cfg && !Path::new("server.cfg").exists() {
        let requested = commands
            .iter()
            .find(|c| {
                c.len() >= 3
                    && matches!(c[0].as_str(), "set" | "setr" | "sets")
                    && c[1] == "sv_template"
            })
            .map(|c| c[2].clone());
        template::create(Path::new("."), template::choose(requested.as_deref())?)?;
    }
    if execs.is_empty() {
        commands.insert(0, vec!["exec".into(), "server.cfg".into()]);
    }

    let Server {
        shared,
        mut console,
        session,
        publication,
    } = boot(commands, PathBuf::from("resources"))?;
    logs::note_panics(&shared);
    if publication.is_none() && !session.has_udp() {
        out(
            &shared,
            format!(
                "UDP {} is taken: players use TCP only and rcon is off.",
                session.address
            ),
        );
    }
    let mut rcon_failures: BTreeMap<std::net::IpAddr, Instant> = BTreeMap::new();
    // Relayed servers are reached through the relay, not their own port.
    if publication.is_none() {
        announce::start(&shared, session.address);
    }

    let (lines, input) = mpsc::sync_channel::<String>(16);
    thread::spawn(move || {
        for line in io::stdin().lock().lines() {
            let Ok(line) = line else { break };
            if line.len() <= 1024 && lines.send(line).is_err() {
                break;
            }
        }
        // EOF is normal under systemd/hosting panels; it must not stop a server.
    });
    let mut panel = panel::Panel::start(&shared);
    out(&shared, about());
    out(&shared, "Server started. Type help for commands.");
    let mut updater = update::install_root()
        .filter(|_| {
            shared
                .borrow()
                .convar("sv_autoUpdate")
                .is_none_or(|v| !matches!(v, "0" | "false"))
        })
        .map(update::Updater::new);
    if updater.is_some() {
        out(
            &shared,
            "Automatic server updates are on (set sv_autoUpdate false to disable).",
        );
    }
    let mut restart = false;
    // Ctrl+C and SIGTERM (systemd, hosting panels) stop the server like
    // `quit`: resources stop, players are saved and KVP is written.
    let signalled = std::sync::Arc::new(std::sync::atomic::AtomicBool::new(false));
    {
        let signalled = signalled.clone();
        if let Err(error) =
            ctrlc::set_handler(move || signalled.store(true, std::sync::atomic::Ordering::Relaxed))
        {
            out(&shared, format!("Cannot catch Ctrl+C: {error}"));
        }
    }

    let mut known: BTreeMap<u32, String> = BTreeMap::new();
    let mut published = String::new();
    loop {
        let begun = Instant::now();
        if let Some(publication) = &publication {
            let report = publication.report();
            if !report.code.is_empty() && report.code != published {
                out(
                    &shared,
                    format!("Dedicated server join code: {}", report.code),
                );
                published = report.code;
            }
        }
        pump(&shared, &mut console, &session, &mut known)?;
        while let Ok(line) = input.try_recv() {
            console.execute_line(0, &line);
        }
        serve_rcon(&session, &mut console, &mut rcon_failures);
        if let Some(panel) = &mut panel {
            panel.poll(&mut console);
        }
        let supervised = std::env::var_os(update::SUPERVISED).is_some();
        schedule::tick(&shared, supervised);
        if let Some(reason) = console::restart_due(&shared) {
            // The packaged start scripts start the server again on this
            // exit code; run by hand, the server just stops.
            restart = supervised;
            if !restart {
                out(&shared, "Not started by start-server.cmd/.sh, so the server stops instead of restarting.");
            }
            // A busy server is never empty, so an update that waits goes in now.
            if let Some(updater) = updater.as_mut().filter(|u| restart && u.waiting()) {
                match updater.install() {
                    Ok(()) => out(&shared, "Installed the server update that was waiting."),
                    Err(error) => out(
                        &shared,
                        format!("Server update failed: {error:#}. The old version starts again."),
                    ),
                }
            }
            console.quit = Some(reason);
        }
        if let Some(updater) = &mut updater {
            let mut log = Vec::new();
            let players = shared.borrow().peers.len();
            let ready = updater.poll(players, &mut log);
            for line in log {
                out(&shared, line);
            }
            if let Some(commit) = ready {
                match updater.install() {
                    Ok(()) => {
                        restart = true;
                        console.quit = Some(format!("installing server update {}", &commit[..12]));
                    }
                    Err(error) => out(
                        &shared,
                        format!(
                            "Server update failed: {error:#}. The current server keeps running."
                        ),
                    ),
                }
            }
        }
        if signalled.swap(false, std::sync::atomic::Ordering::Relaxed) && console.quit.is_none() {
            console.quit = Some("Server stopped by the host.".into());
        }
        if let Some(reason) = console.quit.take() {
            out(&shared, format!("Stopping server: {reason}"));
            if let Some(panel) = &mut panel {
                panel.stopping(&reason);
            }
            for peer in shared.borrow().peers.clone() {
                session.drop_player(peer.id, &reason);
            }
            let names: Vec<String> = shared
                .borrow()
                .resources
                .iter()
                .filter(|(_, r)| r.started)
                .map(|(n, _)| n.clone())
                .collect();
            for name in names.iter().rev() {
                let _ = script::stop(&shared, name);
            }
            script::flush_kvp(&shared, true);
            thread::sleep(Duration::from_millis(300));
            drop(publication);
            if restart {
                std::process::exit(update::RESTART_CODE);
            }
            return Ok(());
        }
        if let Some(panel) = &mut panel {
            panel.frame(&shared, begun.elapsed());
        }
        thread::sleep(Duration::from_millis(10));
    }
}

struct Server {
    shared: Shared,
    console: Console,
    session: Rc<sa_net::Session>,
    publication: Option<sa_net::relay::Publication>,
}
/// Execute the startup commands, share boot-time native assets, open the
/// endpoint and start the ensured resources, in FiveM's order.
fn boot(commands: Vec<Vec<String>>, resources_dir: PathBuf) -> Result<Server> {
    let shared: Shared = Rc::new(RefCell::new(State::new(resources_dir.clone())));
    {
        let mut state = shared.borrow_mut();
        state
            .convars
            .insert("sv_hostname".into(), "SARE Server".into());
        state.convars.insert(
            "version".into(),
            format!(
                "sare-server {} protocol {}",
                env!("CARGO_PKG_VERSION"),
                sa_net::VERSION
            ),
        );
    }
    let slots = sa_net::DEFAULT_MAX_CLIENTS.to_string();
    script::set_convar(&shared, "sv_maxclients", slots, true);
    let mut console = Console::new(shared.clone());
    for words in commands {
        let raw = words.join(" ");
        console.execute(0, words, &raw);
    }
    console.booting = false;
    logs::begin(&shared);
    let found = script::refresh(&shared).context("Cannot scan resources/")?;
    out(&shared, format!("Found {found} resources."));

    // Native assets are fixed for the server's lifetime: clients download
    // them before joining, so only boot-time ensures can contribute.
    let mut asset_folders = Vec::new();
    for name in boot_order(&shared, &console.boot_resources) {
        let folder = shared.borrow().resources.get(&name).map(|r| r.path.clone());
        match folder {
            Some(folder) if manifest::read(&folder).is_ok_and(|m| m.native_assets) => {
                asset_folders.push(folder)
            }
            Some(_) => {}
            None => out(&shared, format!("Couldn't find resource {name}.")),
        }
    }
    let mut share = sa_scene::share_resource_folders(asset_folders, true)
        .context("Cannot export native resource assets")?;
    // `sets content_pack <id>`: players join in that content pack's world.
    share.manifest.content_pack = content_pack(&shared.borrow().convars);
    if let Some(pack) = share.manifest.content_pack.clone() {
        let pack = pack.as_str();
        out(&shared, format!("World: content pack {pack}"));
        let server_root = resources_dir.parent().unwrap_or(Path::new("."));
        world::load(&shared, server_root, pack);
        // Players who lack this world download it when they join.
        if let Some(folder) = world::find_pack(server_root, pack) {
            match share.add_world(pack, &folder) {
                Ok(()) => out(
                    &shared,
                    format!("Sharing world {pack} with joining players"),
                ),
                Err(e) => out(
                    &shared,
                    format!("Cannot share world {pack} with players: {e}"),
                ),
            }
        }
    }
    out(
        &shared,
        format!(
            "Native assets: {} resources, {} bytes",
            share.manifest.resources.len(),
            share.manifest.total_bytes()
        ),
    );

    let hostname = shared
        .borrow()
        .convar("sv_hostname")
        .unwrap_or("SARE Server")
        .to_string();
    let hostname: String = hostname
        .chars()
        .filter(|c| !c.is_control())
        .take(24)
        .collect();
    let relay = shared
        .borrow()
        .convar("sv_relay")
        .filter(|v| !v.is_empty())
        .map(str::to_string);
    let listed = shared
        .borrow()
        .convar("sv_master1")
        .is_none_or(|v| !v.is_empty());
    let endpoint = console
        .endpoints
        .first()
        .copied()
        .unwrap_or_else(|| SocketAddr::from(([0, 0, 0, 0], sa_net::DEFAULT_PORT)));
    let (session, publication) = if let Some(relay) = relay {
        let address: SocketAddr = relay.parse().context("sv_relay must be ip:port")?;
        let (s, p) = sa_net::Session::dedicated_relay_resources(address, &hostname, listed, share)?;
        out(
            &shared,
            format!(
                "Publishing {hostname} via relay {address} ({})",
                if listed { "listed" } else { "join code only" }
            ),
        );
        (s, Some(p))
    } else {
        let s = sa_net::Session::dedicated_resources(endpoint, &hostname, share)
            .with_context(|| format!("Cannot listen on {endpoint}"))?;
        out(
            &shared,
            format!("Server {hostname} listening on {}", s.address),
        );
        (s, None)
    };
    let session = Rc::new(session);
    let max: usize = shared
        .borrow()
        .convar("sv_maxclients")
        .and_then(|v| v.parse().ok())
        .filter(|n| (1..=sa_net::MAX_PLAYERS).contains(n))
        .unwrap_or(sa_net::DEFAULT_MAX_CLIENTS);
    session.set_max_clients(max);
    session.set_join_queue(queue_size(&shared));
    session.set_entity_lockdown(entity_lockdown(&shared));
    apply_card(&shared, &session);
    let spawns = shared.borrow().spawns.clone();
    session.set_safe_places(spawns.into_iter().map(natives::runtime_position).collect());
    let key = server_key(&resources_dir)?;
    out(
        &shared,
        format!("Server identity key: {}", key.public_hex()),
    );
    session.set_server_key(key);
    // Only signed players may join, unless the owner turns it off (for
    // example for sa-bots load tests from old builds).
    let required = require_identity(&shared);
    session.set_require_identity(required);
    if !required {
        out(
            &shared,
            "sv_requireIdentity is off: unverified players can join without a license, and bans can be dodged.",
        );
    }
    let bans_path = resources_dir
        .parent()
        .unwrap_or(Path::new("."))
        .join("bans.json");
    let bans = bans::BanList::load(bans_path).map_err(anyhow::Error::msg)?;
    if !bans.entries.is_empty() {
        out(
            &shared,
            format!(
                "{} banned players loaded from bans.json.",
                bans.entries.len()
            ),
        );
    }
    session.set_bans(bans.for_session());
    session.set_movement_checks(movement_mode(&shared) != "off");
    session.set_movement_enforced(movement_mode(&shared) == "enforce");
    session.set_reconnect_grace(reconnect_grace(&shared));
    session.set_voice_range(voice_range(&shared));
    shared.borrow_mut().bans = bans;
    let whitelist_path = resources_dir
        .parent()
        .unwrap_or(Path::new("."))
        .join("whitelist.json");
    shared.borrow_mut().whitelist =
        bans::BanList::load(whitelist_path).map_err(anyhow::Error::msg)?;
    let salt = legacy_salt(&shared, &resources_dir);
    if !salt.is_empty() {
        out(
            &shared,
            "identity.salt found: players' games also report their old (unsigned) license for character migration.",
        );
        session.set_identity_salt(&salt);
    }
    shared.borrow_mut().session = Some(session.clone());
    apply_whitelist(&shared);

    for name in boot_order(&shared, &console.boot_resources) {
        if let Err(error) = script::start(&shared, &name) {
            out(
                &shared,
                format!("Couldn't start resource {name}: {error:#}"),
            );
        }
    }
    shared.borrow_mut().assets_locked = true;

    Ok(Server {
        shared,
        console,
        session,
        publication,
    })
}

/// Notes that a player is gone, and returns why.
fn departed(shared: &Shared, id: u32, name: &str) -> String {
    let mut state = shared.borrow_mut();
    let reason = state.leaving.remove(&id);
    let reason = reason.unwrap_or_else(|| "Exiting".into());
    let license = state.joined.get(&id).and_then(|(l, _)| l.clone());
    state.departures.push_back(script::Departure {
        name: name.into(),
        license,
        reason: reason.clone(),
    });
    if state.departures.len() > 256 {
        state.departures.pop_front();
    }
    reason
}

/// One server frame: membership changes, network events, Lua timers and
/// queued `ExecuteCommand` lines.
fn pump(
    shared: &Shared,
    console: &mut Console,
    session: &sa_net::Session,
    known: &mut BTreeMap<u32, String>,
) -> Result<()> {
    if let Some(report) = session.update(sa_net::Pose::default()) {
        anyhow::ensure!(
            report.connected || report.revision == 0,
            "{}",
            report.status
        );
        let current: BTreeMap<u32, String> = report
            .peers
            .iter()
            .map(|p| (p.id, p.name.clone()))
            .collect();
        // Departed peers stay resolvable (GetPlayerName, GetPlayerIdentifiers)
        // during playerDropped.
        for (id, name) in known.iter() {
            if !current.contains_key(id) {
                let reason = departed(shared, *id, name);
                out(shared, format!("Player {name} ({id}) left ({reason})."));
                script::dispatch(shared, "playerDropped", *id, &[Json::from(reason)], false);
                crate::vehicles::release(shared, *id);
                let forgot = shared.borrow_mut().appearances.remove(id).is_some();
                if forgot {
                    natives::broadcast_appearance(shared, *id, None);
                }
                let bag = format!("player:{id}");
                let keys: Vec<String> = shared
                    .borrow()
                    .bags
                    .get(&bag)
                    .map(|b| b.keys().cloned().collect())
                    .unwrap_or_default();
                for key in keys {
                    script::set_bag(shared, &bag, &key, Json::Null, false);
                }
                let mut state = shared.borrow_mut();
                state.peers.retain(|p| p.id != *id);
                state.joined.remove(id);
                state.forget_bag(&bag);
            }
        }
        shared.borrow_mut().peers = report.peers.clone();
        for (id, name) in &current {
            if !known.contains_key(id) {
                let license = session
                    .identity(*id)
                    .map_or("no license".into(), |l| format!("license:{l}"));
                out(shared, format!("Player {name} ({id}) joined, {license}."));
                let license = session.identity(*id);
                let mut state = shared.borrow_mut();
                state.leaving.remove(id);
                state.joined.insert(*id, (license, Instant::now()));
                drop(state);
                // First what its scripts read as they start.
                script::send_bags(shared, *id);
                script::announce_client_bundles(shared, *id);
                natives::send_appearances(shared, *id);
                // Already connected: a rejecting handler drops the player.
                let rejected = script::dispatch(
                    shared,
                    "playerConnecting",
                    *id,
                    &[Json::from(name.as_str())],
                    false,
                );
                if !rejected {
                    script::dispatch(shared, "playerJoining", *id, &[Json::from(*id)], false);
                }
            }
        }
        *known = current;
    }
    movement_strikes(shared, session);
    for (id, (count, last)) in session.take_discarded_events() {
        out(
            shared,
            format!("Player {id} sent too many events: {count} were discarded, the last was {last}. A script may be sending in a loop."),
        );
    }
    for event in session.events() {
        let Ok(args) = serde_json::from_str::<Vec<Json>>(&event.payload) else {
            continue;
        };
        if event.name == "__cfx_internal:commandFallback" {
            if let Some(line) = args.first().and_then(Json::as_str) {
                console.execute_line(event.source, line.trim_start_matches('/'));
            }
            continue;
        }
        if combat::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        if event.name == sa_lua::client::SET_BAG {
            script::client_bag(shared, event.source, &args);
            continue;
        }
        if vehicles::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        if attach::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        if doing::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        if networking::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        if world::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        if screens::handle_event(shared, event.source, &event.name, &args) {
            continue;
        }
        script::dispatch(shared, &event.name, event.source, &args, true);
    }
    script::tick(shared);
    http::tick(shared);
    combat::tick(shared);
    world::tick(shared);
    screens::tick(shared);
    vehicles::track(shared);
    attach::track(shared);
    networking::tick(shared, session);
    script::replicate_entities(shared);
    monitor::finish_recording(shared, false);
    for _ in 0..64 {
        let pending = std::mem::take(&mut shared.borrow_mut().pending);
        if pending.is_empty() {
            break;
        }
        for (source, line) in pending {
            console.execute_line(source, &line);
        }
    }
    Ok(())
}

/// `sv_reconnectGrace`: seconds a player whose connection broke may come
/// back to the same place (0-300, default 30; 0 = they leave at once).
pub fn reconnect_grace(shared: &Shared) -> u32 {
    shared
        .borrow()
        .convar("sv_reconnectGrace")
        .and_then(|v| v.trim().parse::<u32>().ok())
        .map_or(sa_net::DEFAULT_GRACE, |n| n.min(300))
}
/// `sv_voiceRange`: how many metres a player's voice carries (0-127, default
/// 15; 0 = no voice chat). Scripts may choose per player.
pub fn voice_range(shared: &Shared) -> f32 {
    let shared = shared.borrow();
    (shared.convar("sv_voiceRange"))
        .and_then(|v| v.trim().parse::<f32>().ok())
        .filter(|v| v.is_finite())
        .map_or(sa_net::voice::DEFAULT_RANGE, |v| {
            v.clamp(0.0, sa_net::voice::MAX_RANGE)
        })
}
/// `sv_movementChecks`: `off`, `warn` (default: log and tell scripts),
/// `enforce` (also put the player back where the server last accepted them)
/// or `kick` (also drop a player after 3 strikes in 2 minutes).
pub fn movement_mode(shared: &Shared) -> &'static str {
    match shared
        .borrow()
        .convar("sv_movementChecks")
        .map(|v| v.trim().to_ascii_lowercase())
    {
        Some(v) if ["off", "false", "0", "no"].contains(&v.as_str()) => "off",
        Some(v) if v == "kick" => "kick",
        Some(v) if v == "enforce" => "enforce",
        _ => "warn",
    }
}
/// Reports players the network layer caught moving too fast: a console
/// line, the `sareMovementStrike` server event (the moderation resource logs
/// it and tells staff), and in `kick` mode a kick after repeated strikes.
fn movement_strikes(shared: &Shared, session: &sa_net::Session) {
    let strikes = session.take_movement_strikes();
    if strikes.is_empty() {
        return;
    }
    let kick = movement_mode(shared) == "kick";
    for (id, strike) in strikes {
        let name = shared
            .borrow()
            .peers
            .iter()
            .find(|p| p.id == id)
            .map_or_else(|| format!("player {id}"), |p| p.name.clone());
        let line = if strike.teleport {
            format!(
                "Movement check: {name} ({id}) jumped {:.0} m without a server teleport.",
                strike.speed
            )
        } else {
            format!(
                "Movement check: {name} ({id}) moved at {:.0} m/s for seconds (limit {:.0}).",
                strike.speed, strike.limit
            )
        };
        out(shared, line);
        script::dispatch(
            shared,
            "sareMovementStrike",
            id,
            &[
                Json::from(id),
                Json::from(strike.speed.round()),
                Json::from(strike.limit.round()),
                Json::from(if strike.teleport { "teleport" } else { "speed" }),
            ],
            false,
        );
        // Respawns after death also move the player without the server
        // (until health is synced), so teleports are reported, not kicked.
        if strike.teleport {
            continue;
        }
        let recent = {
            let mut state = shared.borrow_mut();
            let list = state.movement_strikes.entry(id).or_default();
            list.retain(|at| at.elapsed() < Duration::from_secs(120));
            list.push(Instant::now());
            list.len()
        };
        if kick && recent >= 3 {
            out(
                shared,
                format!("Movement check: kicked {name} ({id}) after {recent} strikes."),
            );
            const WHY: &str = "Kicked: moving faster than the game allows.";
            session.drop_player(id, WHY);
            let mut state = shared.borrow_mut();
            state.leaving.insert(id, WHY.into());
            state.movement_strikes.remove(&id);
        }
    }
}
/// `sv_entityLockdown strict`: clients stop sharing ambient traffic cars,
/// so only server entities are networked. `inactive` (default) or
/// `relaxed` keep client traffic.
pub fn entity_lockdown(shared: &Shared) -> bool {
    shared
        .borrow()
        .convar("sv_entityLockdown")
        .is_some_and(|v| v.trim().eq_ignore_ascii_case("strict"))
}

/// Convars that make up the server list card.
pub const CARD_CONVARS: [&str; 5] = ["sv_projectDesc", "tags", "locale", "sv_rules", "sv_discord"];
/// The server list card from `sv_projectDesc`, `tags`, `locale`,
/// `sv_rules` (rules split by `|`) and `sv_discord` (an invite link).
pub fn apply_card(shared: &Shared, session: &sa_net::Session) {
    let card = {
        let state = shared.borrow();
        let get = |name: &str| state.convar(name).unwrap_or_default();
        sa_net::ServerCard::new(
            get("sv_projectDesc"),
            get("tags"),
            get("locale"),
            get("sv_rules"),
            get("sv_discord"),
        )
    };
    session.set_card(Some(card));
}

/// Players who may wait in line while the server is full
/// (`sv_queueSize`, 0-64, default 16; 0 turns the queue off).
pub fn queue_size(shared: &Shared) -> usize {
    shared
        .borrow()
        .convar("sv_queueSize")
        .and_then(|v| v.parse::<usize>().ok())
        .map_or(16, |n| n.min(64))
}

/// Gives the network layer the whitelist when `sv_whitelist` is on.
pub fn apply_whitelist(shared: &Shared) {
    let state = shared.borrow();
    let on = state.convar("sv_whitelist").is_some_and(|v| {
        ["true", "on", "yes", "1"].contains(&v.trim().to_ascii_lowercase().as_str())
    });
    let list = on.then(|| state.whitelist.entries.keys().cloned().collect());
    if let Some(session) = &state.session {
        session.set_whitelist(list);
    }
}
/// `sv_requireIdentity`: on unless set to false, off, no or 0.
pub fn require_identity(shared: &Shared) -> bool {
    on_unless_off(shared, "sv_requireIdentity")
}
pub fn on_unless_off(shared: &Shared, name: &str) -> bool {
    !shared.borrow().convar(name).is_some_and(|v| {
        ["false", "off", "no", "0"].contains(&v.trim().to_ascii_lowercase().as_str())
    })
}
/// The server's identity key in `server.key` next to server.cfg, created on
/// first start. Players' `license:` identifiers are their keys for this
/// server key: back it up, because a new key gives every player a new
/// license.
fn server_key(resources_dir: &Path) -> Result<sa_net::identity::ServerKey> {
    let path = resources_dir
        .parent()
        .unwrap_or(Path::new("."))
        .join("server.key");
    if let Ok(text) = std::fs::read_to_string(&path) {
        return sa_net::identity::ServerKey::from_hex(&text).with_context(|| {
            format!(
                "{} is damaged. Restore it from a backup; deleting it gives every player a new license.",
                path.display()
            )
        });
    }
    let key = sa_net::identity::ServerKey::generate();
    write_private(&path, &key.secret_hex())
        .with_context(|| format!("Cannot write {}", path.display()))?;
    Ok(key)
}
fn write_private(path: &Path, text: &str) -> std::io::Result<()> {
    use std::io::Write;
    let mut options = std::fs::OpenOptions::new();
    options.write(true).create_new(true);
    #[cfg(unix)]
    std::os::unix::fs::OpenOptionsExt::mode(&mut options, 0o600);
    let mut file = options.open(path)?;
    file.write_all(text.as_bytes())?;
    file.sync_all()
}
/// The salt of the unsigned identities of earlier versions (`identity.salt`
/// or `sv_identitySalt`), kept only so players can claim old characters.
/// New servers have none.
fn legacy_salt(shared: &Shared, resources_dir: &Path) -> String {
    if let Some(salt) = shared
        .borrow()
        .convar("sv_identitySalt")
        .filter(|s| !s.is_empty())
    {
        return salt.to_string();
    }
    let path = resources_dir
        .parent()
        .unwrap_or(Path::new("."))
        .join("identity.salt");
    std::fs::read_to_string(path)
        .map(|text| text.trim().to_string())
        .unwrap_or_default()
}
/// `ensure` order, with dependencies first, without duplicates.
/// The content pack named by the `content_pack` convar, if it is a valid id.
fn content_pack(convars: &BTreeMap<String, String>) -> Option<String> {
    let id = convars.get("content_pack")?.trim();
    if id.is_empty() {
        return None;
    }
    if !sa_net::resources::valid_pack_id(id) {
        eprintln!(
            "Ignoring content_pack {id:?}: use the pack's id (lowercase letters, digits, - and _)"
        );
        return None;
    }
    Some(id.to_owned())
}
fn boot_order(shared: &Shared, requested: &[String]) -> Vec<String> {
    let requested: Vec<String> = requested
        .iter()
        .flat_map(|name| {
            if script::is_category(name) {
                script::category_members(shared, name)
            } else {
                vec![name.clone()]
            }
        })
        .collect();
    fn visit(shared: &Shared, name: &str, order: &mut Vec<String>, depth: usize) {
        if depth > 16 || order.iter().any(|n| n == name) {
            return;
        }
        let folder = shared.borrow().resources.get(name).map(|r| r.path.clone());
        if let Some(manifest) = folder.and_then(|f| manifest::read(&f).ok()) {
            for dependency in manifest
                .values("dependency")
                .filter(|d| !d.starts_with('/'))
            {
                let dependency =
                    script::resolve(shared, dependency).unwrap_or_else(|| dependency.to_string());
                visit(shared, &dependency, order, depth + 1);
            }
        }
        order.push(name.to_string());
    }
    let mut order = Vec::new();
    for name in &requested {
        visit(shared, name, &mut order, 0);
    }
    order
}

/// Quake-style rcon as used by FiveM: `\xff\xff\xff\xffrcon <password> <command>`.
fn serve_rcon(
    session: &sa_net::Session,
    console: &mut Console,
    failures: &mut BTreeMap<std::net::IpAddr, Instant>,
) {
    for (from, data) in session.take_stray_packets() {
        let Some(text) = data
            .strip_prefix(&[0xff; 4])
            .and_then(|rest| std::str::from_utf8(rest).ok())
            .and_then(|rest| rest.strip_prefix("rcon "))
        else {
            continue;
        };
        if failures
            .get(&from.ip())
            .is_some_and(|t| t.elapsed() < Duration::from_secs(1))
        {
            continue;
        }
        let password = console
            .shared
            .borrow()
            .convar("rcon_password")
            .unwrap_or("")
            .to_string();
        let mut words = cfg::parse_line(text).into_iter().next().unwrap_or_default();
        if words.is_empty() {
            continue;
        }
        let given = words.remove(0);
        let reply = if password.is_empty() {
            "The server must set rcon_password to be able to use this command.\n".to_string()
        } else if given != password {
            failures.insert(from.ip(), Instant::now());
            if failures.len() > 1024 {
                failures.clear();
            }
            println!("Invalid rcon password from {from}");
            "Invalid password.\n".to_string()
        } else {
            let command = words.join(" ");
            println!("rcon from {from}: {command}");
            console.shared.borrow_mut().capture = Some(String::new());
            console.execute_line(0, &command);
            console
                .shared
                .borrow_mut()
                .capture
                .take()
                .unwrap_or_default()
        };
        let mut packet = vec![0xff; 4];
        packet.extend(b"print ");
        packet.extend(reply.as_bytes().iter().take(1200));
        session.send_packet(from, &packet);
    }
}

#[cfg(test)]
mod monitor_tests;
#[cfg(test)]
mod networking_tests;
#[cfg(test)]
mod rp_tests;
#[cfg(test)]
mod sarebox_tests;
#[cfg(test)]
mod tests;
#[cfg(test)]
mod world_tests;
#[cfg(test)]
mod content_pack_tests {
    #[test]
    fn content_pack_convar_names_the_world() {
        let mut convars = std::collections::BTreeMap::new();
        assert_eq!(super::content_pack(&convars), None);
        convars.insert("content_pack".to_owned(), " sare-rp-town ".to_owned());
        assert_eq!(
            super::content_pack(&convars).as_deref(),
            Some("sare-rp-town")
        );
        convars.insert("content_pack".to_owned(), "C:/packs/town".to_owned());
        assert_eq!(super::content_pack(&convars), None);
    }
}
