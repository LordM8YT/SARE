//! What players do with their hands ([`sa_net::doing`]) and put on
//! ([`sa_net::appearance`]): each game says it for its own player, and everyone
//! gets to know.
use crate::script::{self, Shared};
use sa_net::appearance::{Appearance, WEAR_EVENT};
use sa_net::doing::{Doing, EVENT, KEY};
use serde_json::Value as Json;

/// Handle what a game says; false for other events.
pub fn handle_event(shared: &Shared, source: u32, name: &str, args: &[Json]) -> bool {
    if name == WEAR_EVENT {
        if let Some(look) = args.first().and_then(Appearance::from_json) {
            crate::natives::set_appearance(shared, source, look);
        }
        return true;
    }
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
