//! The world's video screens, the same for everyone on the server
//! (`sa_net::screens` has the rules).
//!
//! `sv_videoScreens` says who may choose a video: `everyone` (default),
//! `staff` (players with the ace `sare.screens`) or `off`.
use crate::script::{out, Shared};
use sa_net::screens::{Answer, ASK, LIST, REFUSED};
use serde_json::Value as Json;
use std::time::Instant;

/// Who may not choose a video, and why.
fn refusal(shared: &Shared, player: u32) -> Option<&'static str> {
    let principals = crate::natives::principals(shared, player);
    let state = shared.borrow();
    let mode = state.convar("sv_videoScreens").unwrap_or("everyone").trim();
    if mode.eq_ignore_ascii_case("everyone") {
        None
    } else if mode.eq_ignore_ascii_case("staff") {
        (!state.acl.allowed_any(&principals, "sare.screens"))
            .then_some("Only staff can change the screens on this server.")
    } else {
        Some("Video screens are off on this server.")
    }
}

/// Handles a player's request; false when the event is something else.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    if name != ASK {
        return false;
    }
    let answer = refusal(shared, source).map_or_else(
        || {
            let mut state = shared.borrow_mut();
            let bucket = state
                .session
                .as_ref()
                .map_or(0, |s| s.routing_bucket(source));
            state.screens.ask(source, bucket, args, Instant::now())
        },
        Answer::Refused,
    );
    let player = || {
        let state = shared.borrow();
        let peer = state.peers.iter().find(|p| p.id == source);
        peer.map_or_else(
            || format!("player {source}"),
            |p| format!("{} ({source})", p.name),
        )
    };
    match answer {
        Answer::Started(video) => out(
            shared,
            format!(
                "Video screen: {} plays {} {}.",
                player(),
                video.service,
                video.id
            ),
        ),
        Answer::Stopped => out(
            shared,
            format!("Video screen: {} stopped the video.", player()),
        ),
        Answer::Refused(why) => {
            crate::natives::send_client(shared, Some(source), REFUSED, &[Json::from(why)]);
        }
    }
    true
}

/// Tells players what is on when that changed or they are new.
pub fn tick(shared: &Shared) {
    let lists = {
        let mut state = shared.borrow_mut();
        let Some(session) = state.session.clone() else {
            return;
        };
        let players: Vec<(u32, u32)> = state
            .peers
            .iter()
            .map(|p| (p.id, session.routing_bucket(p.id)))
            .collect();
        state.screens.updates(&players, Instant::now())
    };
    for (id, list) in lists {
        crate::natives::send_client(shared, Some(id), LIST, &list);
    }
}
