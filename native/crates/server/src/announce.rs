//! Tell the SARE directory that this server is running, about once a minute,
//! so it is counted in the community stats (docs/sare-directory.md#discord-stats).
//! The directory then asks the server itself for its name and players on
//! the address the announcement came from; it never gets anything else.
//!
//! `sv_master1 ""` (a hidden server) turns it off, and `sv_directory` points
//! it at another directory (`""` also turns it off).
use crate::script::{out, Shared};
use std::time::Duration;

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

/// Start announcing `port` (the TCP port players join on) in the background.
pub fn start(shared: &Shared, port: u16) {
    let Some(url) = directory(shared) else {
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
            let status = announce(&agent, &url, port);
            // Only say something when it changes, so the console stays quiet.
            if status != last {
                println!("Directory: {status}");
                last = status;
            }
            std::thread::sleep(sa_net::stats::ANNOUNCE_EVERY);
        }
    });
}

fn announce(agent: &ureq::Agent, url: &str, port: u16) -> String {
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
    let address = reply["address"].as_str().unwrap_or("this server");
    if reply["reachable"].as_bool() == Some(true) {
        format!("listed; players on the internet can reach {address}")
    } else {
        format!(
            "counted, but the directory could not reach {address}: players outside your \
             network cannot join until TCP port {port} is forwarded to this PC"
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
