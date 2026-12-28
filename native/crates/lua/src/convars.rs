//! Settings (convars) as scripts read them, on the server and in the game.

/// State bag of what every game knows: set with `setr` or
/// `SetConvarReplicated`.
pub const BAG: &str = "sare:convars";

/// As a whole number, where `true` counts as 1 and `false` as 0.
pub fn int(value: &str) -> Option<i64> {
    match value.trim() {
        "true" => Some(1),
        "false" => Some(0),
        number => number.parse().ok(),
    }
}
pub fn flag(value: &str) -> bool {
    ["true", "1", "yes", "on"].contains(&value.trim().to_ascii_lowercase().as_str())
}
