//! Measures the network layer: a host and real sessions over loopback.
//!
//! ```text
//! cargo run --release -p sa-net --example netbench -- players
//! cargo run --release -p sa-net --example netbench -- entities
//! cargo run --release -p sa-net --example netbench -- lines
//! cargo run --release -p sa-net --example netbench -- soak [minutes]
//! ```
//!
//! `players`: bytes to each player, bytes out of the host and the host
//! thread's CPU time (Linux) as players join, spread over a town or in one
//! crowd; games as they were before replication next to current ones.
//! `entities`: the same with server entities, a tenth of them moving.
//! `lines`: how old another player's position is when it arrives, over bad
//! connections. `soak`: players come, go and lose their connection for a
//! long time; memory, threads and lost events are watched.
use sa_net::{
    conditioner::{Conditioner, Link},
    entities::{EntityKind, EntityState, ModelRef, NetEntity, FIRST_HANDLE},
    replication::Placement,
    resources::Share,
    Pose, Session, VehiclePose,
};
use std::{
    thread,
    time::{Duration, Instant},
};

/// A small, repeatable random generator: every run is the same.
struct Rng(u64);
impl Rng {
    /// 0 to 1.
    fn next(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 40) as f32 / (1_u64 << 24) as f32
    }
    fn around(&mut self, spread: f32) -> f32 {
        (self.next() * 2.0 - 1.0) * spread
    }
}
/// Someone walking or driving in circles.
struct Walker {
    centre: [f32; 2],
    radius: f32,
    speed: f32,
    driving: bool,
}
impl Walker {
    fn new(rng: &mut Rng, spread: f32) -> Self {
        let driving = spread > 100.0 && rng.next() < 0.5;
        Self {
            centre: [rng.around(spread), rng.around(spread)],
            radius: 10.0 + rng.next() * if driving { 80.0 } else { 10.0 },
            speed: if driving {
                12.0 + rng.next() * 15.0
            } else {
                2.0 + rng.next() * 4.0
            },
            driving,
        }
    }
    fn pose(&self, seconds: f32) -> Pose {
        let angle = seconds * self.speed / self.radius;
        let position = [
            self.centre[0] + self.radius * angle.cos(),
            1.0,
            self.centre[1] + self.radius * angle.sin(),
        ];
        let yaw = -angle;
        Pose {
            position,
            yaw,
            speed: self.speed,
            moving: true,
            driving: self.driving,
            vehicle: self.driving.then_some(VehiclePose {
                position,
                yaw,
                speed: self.speed,
                ..VehiclePose::default()
            }),
            ..Pose::default()
        }
    }
}
fn host(players: usize) -> Session {
    let any = "127.0.0.1:0".parse().unwrap();
    let host = Session::dedicated_resources(any, "Bench", Share::default()).unwrap();
    host.set_max_clients(players);
    host
}
fn join(host: &Session, older: bool, name: &str) -> Session {
    if older {
        Session::join_as_older_game(host.address, name).unwrap()
    } else {
        Session::join(host.address, name).unwrap()
    }
}
/// CPU time of the host's network thread so far, seconds.
fn host_cpu() -> Option<f64> {
    for task in std::fs::read_dir("/proc/self/task").ok()?.flatten() {
        let name = std::fs::read_to_string(task.path().join("comm")).unwrap_or_default();
        // Linux keeps 15 characters.
        if name.trim() == "multiplayer-hos" {
            let stat = std::fs::read_to_string(task.path().join("schedstat")).ok()?;
            return Some(stat.split(' ').next()?.parse::<f64>().ok()? / 1e9);
        }
    }
    None
}
struct Load {
    /// KiB a second to each player: middle and most.
    middle: f32,
    most: f32,
    total: f32,
    /// Share of one core.
    cpu: Option<f64>,
    seen: usize,
}
/// Everyone moves for `seconds`; the first few are not counted.
fn run(host: &Session, games: &[Session], walkers: &[Walker], move_entities: impl Fn(f32)) -> Load {
    let start = Instant::now();
    let (warm, long) = (Duration::from_secs(5), Duration::from_secs(12));
    let mut cpu = None;
    let mut warmed = None;
    while start.elapsed() < long {
        let t = start.elapsed().as_secs_f32();
        for (game, walker) in games.iter().zip(walkers) {
            game.update(walker.pose(t));
            game.events();
        }
        move_entities(t);
        host.update(Pose::default());
        host.events();
        if warmed.is_none() && start.elapsed() > warm {
            warmed = Some(Instant::now());
            cpu = host_cpu();
        }
        thread::sleep(Duration::from_millis(50));
    }
    let passed = warmed.unwrap().elapsed().as_secs_f64();
    let cpu = host_cpu().zip(cpu).map(|(b, a)| (b - a) / passed);
    let mut down = Vec::new();
    let mut seen = 0;
    for game in games {
        let report = report(game);
        assert!(report.connected, "{}", report.status);
        down.push(report.quality.down as f32 / 1024.0);
        seen += report.peers.len() + report.entities.map_or(0, |e| e.len());
    }
    down.sort_by(f32::total_cmp);
    Load {
        middle: down[down.len() / 2],
        most: *down.last().unwrap(),
        total: down.iter().sum(),
        cpu,
        seen: seen / games.len(),
    }
}
fn report(game: &Session) -> sa_net::Report {
    loop {
        if let Some(report) = game.update(Pose {
            position: [f32::NAN; 3],
            ..Pose::default()
        }) {
            return report;
        }
    }
}
fn show(what: &str, load: &Load) {
    println!(
        "| {what} | {:.1} | {:.1} | {:.0} | {} | {} |",
        load.middle,
        load.most,
        load.total,
        load.cpu
            .map_or("-".into(), |c| format!("{:.1} %", c * 100.0)),
        load.seen,
    );
}
const HEADER: &str = "KiB/s per player (median) | most | KiB/s from the host | host thread, one core | known things |\n|---|---|---|---|---|---|";

fn players(counts: &[usize]) {
    println!("| players | {HEADER}");
    for (place, spread) in [("town, 3 x 3 km", 1500.0), ("one crowd", 40.0)] {
        for &count in counts {
            for older in [true, false] {
                let host = host(count);
                let mut rng = Rng(0x5a5e_b075);
                let walkers: Vec<_> = (0..count).map(|_| Walker::new(&mut rng, spread)).collect();
                let games: Vec<_> = (0..count)
                    .map(|i| join(&host, older, &format!("Bot{i}")))
                    .collect();
                let load = run(&host, &games, &walkers, |_| {});
                let kind = if older { "before" } else { "now" };
                show(&format!("{count}, {place}, {kind}"), &load);
            }
        }
    }
}
fn entities(counts: &[usize]) {
    const PLAYERS: usize = 32;
    println!("| entities, {PLAYERS} players | {HEADER}");
    for &count in counts {
        let host = host(PLAYERS);
        let mut rng = Rng(0x5a5e_b075);
        let walkers: Vec<_> = (0..PLAYERS)
            .map(|_| Walker::new(&mut rng, 1500.0))
            .collect();
        let places: Vec<_> = (0..count)
            .map(|_| [rng.around(1500.0), rng.around(1500.0)])
            .collect();
        let put = |i: usize, t: f32| {
            let [x, y] = places[i];
            let x = x + 20.0 * (t * 0.5).sin();
            let state = EntityState {
                handle: FIRST_HANDLE + i as u32,
                kind: EntityKind::Vehicle,
                model: ModelRef::Name("sedan".into()),
                position: [x, y, 1.0],
                heading: 90.0,
                color: None,
            };
            let entity = NetEntity {
                state,
                velocity: [10.0 * (t * 0.5).cos(), 0.0, 0.0],
                owner: 0,
                epoch: 0,
            };
            let place = Placement {
                bucket: 0,
                position: [x, 1.0, -y],
                range: 500.0,
                everywhere: false,
            };
            host.put_entity(entity, place);
        };
        (0..count).for_each(|i| put(i, 0.0));
        let games: Vec<_> = (0..PLAYERS)
            .map(|i| join(&host, false, &format!("Bot{i}")))
            .collect();
        let load = run(&host, &games, &walkers, |t| {
            (0..count).step_by(10).for_each(|i| put(i, t))
        });
        show(&count.to_string(), &load);
    }
}
/// Another player drives at 20 m/s; how far behind is what arrives?
fn lines() {
    println!("| connection | game | position is behind, median | 95 % | worst | new positions a second |\n|---|---|---|---|---|---|");
    thread::scope(|scope| {
        let runs: Vec<_> = Link::PRESETS
            .iter()
            .flat_map(|(name, link)| [true, false].map(|older| (*name, *link, older)))
            .map(|(name, link, older)| scope.spawn(move || line(name, link, older)))
            .collect();
        for run in runs {
            println!("{}", run.join().unwrap());
        }
    });
}
fn line(name: &str, link: Link, older: bool) -> String {
    const SPEED: f32 = 20.0;
    let host = host(8);
    let conditioner = Conditioner::start(host.address, link).unwrap();
    let mover = join(&host, older, "Mover");
    let watcher = if older {
        Session::join_as_older_game(conditioner.address(), "Watcher").unwrap()
    } else {
        Session::join(conditioner.address(), "Watcher").unwrap()
    };
    let start = Instant::now();
    let (mut ages, mut last, mut fresh) = (Vec::new(), 0.0, 0);
    let warm = 6.0;
    while start.elapsed() < Duration::from_secs(36) {
        let t = start.elapsed().as_secs_f32();
        mover.update(Pose {
            position: [t * SPEED, 0.0, 0.0],
            speed: SPEED,
            moving: true,
            ..Pose::default()
        });
        host.update(Pose::default());
        if let Some(report) = watcher.update(Pose {
            position: [t * SPEED, 0.0, 5.0],
            ..Pose::default()
        }) {
            let seen = report.peers.iter().find(|p| p.name == "Mover");
            if let Some(peer) = seen.filter(|_| t > warm) {
                let x = peer.pose.position[0];
                ages.push((t - x / SPEED) * 1000.0);
                fresh += u32::from(x != last);
                last = x;
            }
        }
        thread::sleep(Duration::from_millis(4));
    }
    ages.sort_by(f32::total_cmp);
    let at = |q: f32| ages[((ages.len() - 1) as f32 * q) as usize];
    format!(
        "| {name} | {} | {:.0} ms | {:.0} ms | {:.0} ms | {:.1} |",
        if older { "before" } else { "now" },
        at(0.5),
        at(0.95),
        at(1.0),
        fresh as f32 / (36.0 - warm),
    )
}
fn memory_and_threads() -> (u64, u64) {
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let read = |key: &str| {
        let line = status.lines().find(|l| l.starts_with(key));
        let number = line.and_then(|l| l.split_whitespace().nth(1));
        number.and_then(|n| n.parse().ok()).unwrap_or(0)
    };
    (read("VmRSS:") / 1024, read("Threads:"))
}
fn soak(minutes: f32) {
    const PLAYERS: usize = 24;
    struct Player {
        game: Session,
        line: Conditioner,
        walker: Walker,
        /// Events received, in order, and the number the first one had.
        next: Option<u64>,
        down_until: Option<f32>,
    }
    let host = host(PLAYERS + 4);
    let mut rng = Rng(0x5a5e_b075);
    let mut count = 0;
    let mut arrive = |rng: &mut Rng| {
        count += 1;
        let (_, link) = Link::PRESETS[count % 4];
        let line = Conditioner::start(host.address, link).unwrap();
        Player {
            game: Session::join(line.address(), &format!("Bot{count}")).unwrap(),
            line,
            walker: Walker::new(rng, 800.0),
            next: None,
            down_until: None,
        }
    };
    let mut players: Vec<_> = (0..PLAYERS).map(|_| arrive(&mut rng)).collect();
    let start = Instant::now();
    let (mut sent, mut received, mut breaks, mut left) = (0_u64, 0_u64, 0, 0);
    let mut told = 0.0;
    println!("| minute | memory MiB | threads | connected | events sent | received in order | connections broken | players replaced |\n|---|---|---|---|---|---|---|---|");
    while start.elapsed().as_secs_f32() < minutes * 60.0 {
        let t = start.elapsed().as_secs_f32();
        // Ten numbered events a second to everyone.
        if sent < (t * 10.0) as u64 {
            sent += 1;
            host.trigger(None, "count", &format!("[{sent}]")).unwrap();
        }
        host.update(Pose::default());
        let mut connected = 0;
        for player in &mut players {
            if let Some(report) = player.game.update(player.walker.pose(t)) {
                connected += usize::from(report.connected && !report.reconnecting);
                let over = !report.connected && report.revision > 0 && report.local_id != 0;
                assert!(!over, "a player was lost: {}", report.status);
            }
            for event in player.game.events() {
                let number: u64 = event.payload.trim_matches(['[', ']']).parse().unwrap();
                let expected = player.next.unwrap_or(number);
                assert_eq!(number, expected, "an event was lost or repeated");
                player.next = Some(number + 1);
                received += 1;
            }
            match player.down_until {
                Some(until) if t >= until => {
                    player.line.set_down(false);
                    player.down_until = None;
                }
                None if rng.next() < 0.000_2 => {
                    player.line.set_down(true);
                    player.down_until = Some(t + 1.0 + rng.next() * 8.0);
                    breaks += 1;
                }
                _ => {}
            }
        }
        if rng.next() < 0.002 {
            let index = (rng.next() * players.len() as f32) as usize;
            players[index] = arrive(&mut rng);
            left += 1;
        }
        if t >= told {
            told += (minutes * 6.0).max(5.0);
            let (memory, threads) = memory_and_threads();
            println!(
                "| {:.1} | {memory} | {threads} | {connected} | {sent} | {received} | {breaks} | {left} |",
                t / 60.0
            );
        }
        thread::sleep(Duration::from_millis(20));
    }
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let number = |i: usize| args.get(i).and_then(|v| v.parse::<f32>().ok());
    let counts = |all: &[usize]| match number(1) {
        Some(one) => vec![one as usize],
        None => all.to_vec(),
    };
    match args.first().map(String::as_str) {
        Some("players") => players(&counts(&[16, 32, 64, 128])),
        Some("entities") => entities(&counts(&[0, 500, 2000])),
        Some("lines") => lines(),
        Some("soak") => soak(number(1).unwrap_or(10.0)),
        _ => eprintln!("netbench players|entities [count], lines, soak [minutes]"),
    }
}
