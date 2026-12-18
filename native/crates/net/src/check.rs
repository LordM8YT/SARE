//! "Can players reach my server?" A step-by-step connection test that
//! hosts (and players) run from another PC or network: reach the port,
//! read the server's info, join over the encrypted connection, and measure
//! the round trip. Used by the launcher's Test connection button and
//! `sa-bots <address> --check`.
use crate::{query, Session, VERSION};
use std::net::{SocketAddr, TcpStream};
use std::time::{Duration, Instant};

#[derive(Clone, Debug, PartialEq)]
pub struct Step {
    pub name: &'static str,
    pub ok: bool,
    pub detail: String,
}

/// Run every step that can run; a failed step stops the ones after it.
/// The join uses whatever player identity the process has (`sa-bots` and
/// the launcher use a throwaway one), so it joins as a short-lived player
/// named "Connection test".
pub fn check(address: SocketAddr) -> Vec<Step> {
    let mut steps = Vec::new();
    let start = Instant::now();
    match TcpStream::connect_timeout(&address, Duration::from_secs(4)) {
        Ok(_) => steps.push(Step {
            name: "Reach the server",
            ok: true,
            detail: format!(
                "TCP port {} answered in {} ms.",
                address.port(),
                start.elapsed().as_millis()
            ),
        }),
        Err(error) => {
            steps.push(Step {
                name: "Reach the server",
                ok: false,
                detail: format!(
                    "No answer on TCP port {} ({error}). Is the server running, the port forwarded on the router, and TCP {} allowed in the firewall? A relay or a playit.gg tunnel avoids port forwarding.",
                    address.port(),
                    address.port()
                ),
            });
            return steps;
        }
    }
    match query(address) {
        Ok(info) if info.version != VERSION => {
            steps.push(Step {
                name: "Server answers",
                ok: false,
                detail: format!(
                    "{} uses protocol {}, this SARE uses {VERSION}: one side needs an update.",
                    info.name, info.version
                ),
            });
            return steps;
        }
        Ok(info) => steps.push(Step {
            name: "Server answers",
            ok: true,
            detail: format!(
                "{}: {} of {} players.",
                info.name, info.players, info.capacity
            ),
        }),
        Err(error) => {
            steps.push(Step {
                name: "Server answers",
                ok: false,
                detail: format!(
                    "The port is open but it is not a SARE server, or an older one ({error})."
                ),
            });
            return steps;
        }
    }
    let session = match Session::join(address, "Connection test") {
        Ok(session) => session,
        Err(error) => {
            steps.push(Step {
                name: "Join (encrypted)",
                ok: false,
                detail: error.to_string(),
            });
            return steps;
        }
    };
    let deadline = Instant::now() + Duration::from_secs(10);
    let joined = loop {
        let report = session.update(crate::Pose::default());
        let status = report
            .as_ref()
            .map(|r| r.status.clone())
            .unwrap_or_default();
        if report
            .as_ref()
            .is_some_and(|r| r.connected && r.local_id != 0)
        {
            break Ok(());
        }
        // Turned away after the encrypted handshake: the network is fine.
        let refused = ["whitelisted", "banned", "full", "in queue"]
            .iter()
            .any(|word| status.to_ascii_lowercase().contains(word));
        if refused {
            break Err((true, status));
        }
        if Instant::now() > deadline {
            break Err((false, status));
        }
        std::thread::sleep(Duration::from_millis(20));
    };
    match joined {
        Ok(()) => steps.push(Step {
            name: "Join (encrypted)",
            ok: true,
            detail: "Joined over an encrypted connection.".into(),
        }),
        Err((reached, status)) => {
            steps.push(Step {
                name: "Join (encrypted)",
                ok: reached,
                detail: if reached {
                    format!(
                        "The connection works; the server turned the test player away: {status}"
                    )
                } else {
                    format!("Could not join in 10 seconds: {status}")
                },
            });
            return steps;
        }
    }
    let deadline = Instant::now() + Duration::from_secs(6);
    let mut samples = Vec::new();
    while Instant::now() < deadline && samples.len() < 5 {
        if let Some(rtt) = session
            .update(crate::Pose::default())
            .and_then(|r| r.round_trip)
        {
            if samples.last() != Some(&rtt) {
                samples.push(rtt);
            }
        }
        std::thread::sleep(Duration::from_millis(50));
    }
    match samples.iter().min() {
        Some(best) => {
            let ms = best.as_millis();
            steps.push(Step {
                name: "Round trip",
                ok: ms < 250,
                detail: match ms {
                    0..=80 => format!("{ms} ms: great."),
                    81..=150 => format!("{ms} ms: fine for driving and shooting."),
                    151..=249 => format!("{ms} ms: playable, other players may look jumpy."),
                    _ => format!(
                        "{ms} ms: too slow for smooth play. A server closer to the players helps."
                    ),
                },
            })
        }
        None => steps.push(Step {
            name: "Round trip",
            ok: false,
            detail: "Joined, but no ping came back in 6 seconds.".into(),
        }),
    }
    steps
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_local_server_passes_every_step_and_a_closed_port_says_why() {
        let server = Session::dedicated_resources(
            "127.0.0.1:0".parse().unwrap(),
            "Checked",
            crate::resources::Share::default(),
        )
        .unwrap();
        let address = server.address;
        let pump = std::thread::spawn(move || {
            let end = Instant::now() + Duration::from_secs(15);
            while Instant::now() < end {
                server.update(crate::Pose::default());
                std::thread::sleep(Duration::from_millis(10));
            }
        });
        let steps = check(address);
        assert_eq!(steps.len(), 4, "{steps:?}");
        assert!(steps.iter().all(|s| s.ok), "{steps:?}");
        assert!(steps[1].detail.contains("Checked"));
        drop(pump);

        let closed = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let address = closed.local_addr().unwrap();
        drop(closed);
        let steps = check(address);
        assert_eq!(steps.len(), 1);
        assert!(!steps[0].ok && steps[0].detail.contains("port forwarded"));
    }
}
