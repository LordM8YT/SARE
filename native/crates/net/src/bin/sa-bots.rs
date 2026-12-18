//! Load test: fake players that join a server and move around.
//!
//! ```text
//! sa-bots <address> [--count 48] [--seconds 60] [--spread 1500] [--drivers 50]
//! sa-bots <address> --check
//! ```
//!
//! `--check` instead tests whether players can reach the server (run it
//! from another PC or network): port, server info, encrypted join, round
//! trip.
//!
//! Each bot joins like a game would, then walks or drives in a circle
//! somewhere within `--spread` metres of the map origin, sending its pose 20
//! times a second. Every 5 seconds it prints how many are connected, how many
//! players a bot sees (the server sends each the nearest ones) and the round
//! trip. Watch the server's CPU and memory while it runs. Bots run no scripts.
use sa_net::{Pose, Session, VehiclePose};
use std::{
    net::{SocketAddr, ToSocketAddrs},
    thread,
    time::{Duration, Instant},
};

struct Bot {
    session: Session,
    centre: [f32; 2],
    radius: f32,
    speed: f32,
    driving: bool,
    phase: f32,
}

/// A small, seedable random generator; the load only needs spread.
struct Rng(u64);
impl Rng {
    fn next(&mut self) -> f32 {
        self.0 ^= self.0 << 13;
        self.0 ^= self.0 >> 7;
        self.0 ^= self.0 << 17;
        (self.0 >> 40) as f32 / (1u64 << 24) as f32
    }
}

fn usage() -> ! {
    eprintln!(
        "usage: sa-bots <address:port> [--count 48] [--seconds 60] [--spread 1500] [--drivers 50]\n       sa-bots <address:port> --check"
    );
    std::process::exit(2);
}

fn main() {
    let mut args = std::env::args().skip(1);
    let Some(address) = args.next() else { usage() };
    let address: SocketAddr = match address.to_socket_addrs().ok().and_then(|mut a| a.next()) {
        Some(address) => address,
        None => usage(),
    };
    let (mut count, mut seconds, mut spread, mut drivers) =
        (48_usize, 60_u64, 1500.0_f32, 50.0_f32);
    while let Some(flag) = args.next() {
        if flag == "--check" {
            sa_net::set_identity_secret(&sa_net::identity::nonce());
            let steps = sa_net::check::check(address);
            for step in &steps {
                println!(
                    "{} {}: {}",
                    if step.ok { "OK  " } else { "FAIL" },
                    step.name,
                    step.detail
                );
            }
            std::process::exit(if steps.iter().all(|s| s.ok) { 0 } else { 1 });
        }
        let value = args.next().unwrap_or_else(|| usage());
        match flag.as_str() {
            "--count" => count = value.parse().unwrap_or_else(|_| usage()),
            "--seconds" => seconds = value.parse().unwrap_or_else(|_| usage()),
            "--spread" => spread = value.parse().unwrap_or_else(|_| usage()),
            "--drivers" => drivers = value.parse().unwrap_or_else(|_| usage()),
            _ => usage(),
        }
    }
    // A throwaway identity, so servers that require signed players
    // (sv_requireIdentity, on by default) admit the bots. All bots of one
    // run share it, which servers allow.
    sa_net::set_identity_secret(&sa_net::identity::nonce());
    let mut rng = Rng(0x5a5e_b075);
    let mut bots = Vec::new();
    for i in 0..count {
        let session = match Session::join(address, &format!("Bot{:02}", i + 1)) {
            Ok(session) => session,
            Err(error) => {
                eprintln!("Bot{:02} could not connect: {error}", i + 1);
                continue;
            }
        };
        let driving = rng.next() * 100.0 < drivers;
        bots.push(Bot {
            session,
            centre: [
                (rng.next() * 2.0 - 1.0) * spread,
                (rng.next() * 2.0 - 1.0) * spread,
            ],
            radius: 20.0 + rng.next() * 80.0,
            speed: if driving {
                12.0 + rng.next() * 15.0
            } else {
                1.5 + rng.next() * 3.0
            },
            driving,
            phase: rng.next() * std::f32::consts::TAU,
        });
        // Join gradually, like players arriving.
        thread::sleep(Duration::from_millis(50));
    }
    println!(
        "{} bots joining {address} for {seconds} s, spread {spread} m, {drivers}% driving",
        bots.len()
    );
    let start = Instant::now();
    let mut next_report = start + Duration::from_secs(5);
    while start.elapsed() < Duration::from_secs(seconds) {
        let t = start.elapsed().as_secs_f32();
        let mut connected = 0;
        let mut seen = Vec::new();
        let mut trips = Vec::new();
        for bot in &bots {
            let angle = bot.phase + t * bot.speed / bot.radius;
            let (x, north) = (
                bot.centre[0] + bot.radius * angle.cos(),
                bot.centre[1] + bot.radius * angle.sin(),
            );
            // Runtime coordinates: x east, y up, z south.
            let position = [x, 1.0, -north];
            let yaw = angle + std::f32::consts::FRAC_PI_2;
            let pose = Pose {
                position,
                yaw,
                speed: bot.speed,
                driving: bot.driving,
                moving: true,
                vehicle: bot.driving.then_some(VehiclePose {
                    position,
                    yaw,
                    speed: bot.speed,
                    ..VehiclePose::default()
                }),
                ..Pose::default()
            };
            if let Some(report) = bot.session.update(pose) {
                if report.connected && report.local_id != 0 {
                    connected += 1;
                    seen.push(report.peers.len());
                    trips.extend(report.round_trip);
                }
            }
        }
        if Instant::now() >= next_report {
            next_report += Duration::from_secs(5);
            let average = |v: &[usize]| v.iter().sum::<usize>() as f32 / v.len().max(1) as f32;
            trips.sort();
            let trip = |q: f32| {
                trips
                    .get(((trips.len() as f32 * q) as usize).min(trips.len().saturating_sub(1)))
                    .map_or("-".to_string(), |d| format!("{} ms", d.as_millis()))
            };
            println!(
                "{:>4.0} s  connected {connected}/{}  sees avg {:.1} max {}  round trip median {} p95 {}",
                t,
                bots.len(),
                average(&seen),
                seen.iter().max().unwrap_or(&0),
                trip(0.5),
                trip(0.95),
            );
        }
        thread::sleep(Duration::from_millis(50));
    }
}
