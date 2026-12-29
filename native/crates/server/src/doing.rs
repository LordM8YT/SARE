//! What players do with their hands ([`sa_net::doing`]): each game says it for
//! its own player, and everyone gets it as a state bag.
use crate::script::{self, Shared};
use sa_net::doing::{Doing, EVENT, KEY};
use serde_json::Value as Json;

/// Handle what a game says; false for other events.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    if name != EVENT {
        return false;
    }
    let value = match args {
        [Json::Null] => Json::Null,
        [value] => match serde_json::from_value::<Doing>(value.clone()) {
            Ok(doing) if doing.valid() => serde_json::json!(doing),
            _ => return true,
        },
        _ => return true,
    };
    script::set_bag(shared, &format!("player:{source}"), KEY, value, true);
    true
}
