//! Tell the SARE directory that this server is running, about once a minute,
//! so it is counted in the community stats (docs/sare-directory.md#discord-stats).
//! The directory then asks the server itself for its name and players on
//! the address the announcement came from; it never gets anything else.
//!
//! `sv_master1 ""` (a hidden server) turns it off, and `sv_directory` points
//! it at another directory (`""` also turns it off).
use crate::script::{out, Shared};
use std::{
    net::{IpAddr, SocketAddr, UdpSocket},
    sync::{Arc, Mutex},
    time::Duration,
};

/// Where players find this server, for the console and the admin panel.
#[derive(Clone, Default)]
pub struct Reach {
    /// What players in the same network type, when the server listens there.
    pub home: Option<String>,
    /// The server is kept out of the directory, so nobody looks it up.
    pub hidden: bool,
    pub port: u16,
    /// What the directory saw: the address, and whether it got in.
    pub internet: Arc<Mutex<Option<(String, bool)>>>,
}

/// An address the way players type it: SARE Client adds the usual port.
fn typed(address: SocketAddr) -> String {
    match address {
        SocketAddr::V4(a) if a.port() == sa_net::DEFAULT_PORT => a.ip().to_string(),
        a => a.to_string(),
    }
}
/// This computer's address in its own network. Nothing is sent: the system
/// only picks the network card it would use.
fn home_address() -> Option<IpAddr> {
    let socket = UdpSocket::bind("0.0.0.0:0").ok()?;
    socket.connect("192.0.2.1:9").ok()?;
    let ip = socket.local_addr().ok()?.ip();
    (!ip.is_loopback() && !ip.is_unspecified()).then_some(ip)
}

/// Where the announcements go: `None` when the owner turned them off.
pub fn directory(shared: &Shared) -> Option<String> {
    let state = shared.borrow();
    let hidden = state.convar("sv_master1").is_some_and(str::is_empty);
    let url = state
        .convar("sv_directory")
        .unwrap_or(sa_net::directory::OFFICIAL_URL)
        .trim()
        .trim_end_matches('/');
    let allowed = url.starts_with("https://")
        || url.starts_with("http://127.0.0.1")
        || url.starts_with("http://localhost");
    (!hidden && allowed).then(|| url.to_string())
}

/// Say where players find the server, and start announcing its port (the TCP
/// port players join on) in the background.
pub fn start(shared: &Shared, address: SocketAddr) {
    let port = address.port();
    let ip = if address.ip().is_unspecified() {
        home_address()
    } else {
        Some(address.ip()).filter(|ip| !ip.is_loopback())
    };
    let url = directory(shared);
    let reach = Reach {
        home: ip.map(|ip| typed(SocketAddr::new(ip, port))),
        hidden: url.is_none(),
        port,
        internet: Arc::default(),
    };
    let internet = reach.internet.clone();
    out(
        shared,
        match &reach.home {
            Some(home) => format!("Players in your network join at {home}"),
            None => format!("Only players on this computer can join, at {address}"),
        },
    );
    shared.borrow_mut().reach = reach;
    let Some(url) = url else {
        out(
            shared,
            "Not announced to the SARE directory (sv_master1 \"\" or sv_directory is off).",
        );
        return;
    };
    out(
        shared,
        format!(
            "Announcing to the SARE directory every minute ({url}); sv_master1 \"\" turns it off."
        ),
    );
    std::thread::spawn(move || {
        let agent: ureq::Agent = ureq::Agent::config_builder()
            .http_status_as_error(false)
            .timeout_global(Some(Duration::from_secs(20)))
            .build()
            .into();
        let mut last = String::new();
        loop {
            let status = announce(&agent, &url, port, &internet);
            // Only say something when it changes, so the console stays quiet.
            if status != last {
                println!("Directory: {status}");
                last = status;
            }
            std::thread::sleep(sa_net::stats::ANNOUNCE_EVERY);
        }
    });
}

fn announce(
    agent: &ureq::Agent,
    url: &str,
    port: u16,
    internet: &Mutex<Option<(String, bool)>>,
) -> String {
    let body = serde_json::to_string(&sa_net::directory::Announce { port }).unwrap_or_default();
    let response = agent
        .post(format!("{url}/v1/servers/announce"))
        .header("Content-Type", "application/json")
        .header("User-Agent", "sare-server")
        .send(body);
    let mut response = match response {
        Ok(r) => r,
        Err(_) => return "the directory is unreachable; trying again every minute".into(),
    };
    let status = response.status().as_u16();
    let reply: serde_json::Value = response
        .body_mut()
        .with_config()
        .limit(16 * 1024)
        .read_to_string()
        .ok()
        .and_then(|text| serde_json::from_str(&text).ok())
        .unwrap_or_default();
    if status != 200 {
        let error = reply["error"].as_str().unwrap_or("no reason given");
        return format!("the directory refused the announcement ({status}: {error})");
    }
    let reachable = reply["reachable"].as_bool() == Some(true);
    let address = reply["address"].as_str().and_then(|a| a.parse().ok());
    let Some(address) = address.map(typed) else {
        return "the directory did not say which address it saw".into();
    };
    *internet.lock().unwrap() = Some((address.clone(), reachable));
    if reachable {
        format!("checked from the internet: players everywhere can join at {address}")
    } else {
        format!(
            "checked from the internet: nobody gets in at {address} yet. Players outside your \
             network can join when TCP and UDP port {port} is open in your router and firewall \
             and leads to this computer"
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::script::State;
    use std::{cell::RefCell, path::PathBuf, rc::Rc};

    fn shared(convars: &[(&str, &str)]) -> Shared {
        let shared: Shared = Rc::new(RefCell::new(State::new(PathBuf::from("resources"))));
        for (k, v) in convars {
            shared
                .borrow_mut()
                .convars
                .insert(k.to_string(), v.to_string());
        }
        shared
    }

    #[test]
    fn players_get_an_address_they_can_type() {
        let typed = |text: &str| typed(text.parse().unwrap());
        assert_eq!(typed("192.168.1.20:7777"), "192.168.1.20");
        assert_eq!(typed("192.168.1.20:7000"), "192.168.1.20:7000");
        assert_eq!(typed("[2001:db8::1]:7777"), "[2001:db8::1]:7777");
        let shared = shared(&[("sv_master1", "")]);
        start(&shared, "127.0.0.1:7777".parse().unwrap());
        assert_eq!(shared.borrow().reach.home, None, "only this computer");
        start(&shared, "192.168.1.20:7777".parse().unwrap());
        let reach = shared.borrow().reach.clone();
        assert_eq!(reach.home.as_deref(), Some("192.168.1.20"));
        assert!(reach.hidden && reach.internet.lock().unwrap().is_none());
    }

    #[test]
    fn hidden_servers_and_unsafe_directories_are_not_announced() {
        assert_eq!(
            directory(&shared(&[])).as_deref(),
            Some(sa_net::directory::OFFICIAL_URL)
        );
        assert_eq!(directory(&shared(&[("sv_master1", "")])), None);
        assert_eq!(directory(&shared(&[("sv_directory", "")])), None);
        assert_eq!(
            directory(&shared(&[("sv_directory", "http://evil.example")])),
            None
        );
        assert_eq!(
            directory(&shared(&[("sv_directory", "http://127.0.0.1:7780/")])).as_deref(),
            Some("http://127.0.0.1:7780")
        );
    }
}
