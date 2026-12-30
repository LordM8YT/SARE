//! What a character does with its hands, for everyone to see: the clip of its
//! character file and what it holds. Scripts say it with FiveM's
//! `TaskPlayAnim`; the server passes it on in the state bag [`KEY`].
use serde::{Deserialize, Serialize};

/// Client -> server: one [`Doing`], or `null` to stop.
pub const EVENT: &str = "__sare:doing";
/// State bag key of players.
pub const KEY: &str = "sare:doing";
const LONGEST_NAME: usize = 32;

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct Doing {
    /// Clip of the character file; empty for only holding something.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub clip: String,
    /// Another number starts the same clip again.
    #[serde(default)]
    pub turn: u32,
    /// Goes round until it ends; otherwise it stays at its last moment.
    #[serde(default)]
    pub repeat: bool,
    /// Only from the waist up, so the legs can walk.
    #[serde(default)]
    pub upper: bool,
    /// Thing of the character file (`<body>.held.<name>.*`); empty for none.
    #[serde(default, skip_serializing_if = "String::is_empty")]
    pub held: String,
}
impl Doing {
    /// Names that a character file may have.
    pub fn valid(&self) -> bool {
        [&self.clip, &self.held].iter().all(|name| {
            name.len() <= LONGEST_NAME
                && name
                    .bytes()
                    .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
        })
    }
}
