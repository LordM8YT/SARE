//! Banned players, by their signed `license:` for this server.
//!
//! Saved as `bans.json` next to server.cfg, so bans survive restarts and
//! can be edited by hand. A license is the player's per-server public key
//! (see `sa_net::identity`), so a ban only works together with
//! `sv_requireIdentity` (on by default): otherwise a banned player could
//! join without signing.
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, HashMap},
    path::PathBuf,
};

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct Ban {
    /// The player's name when banned, for the ban list only.
    #[serde(default)]
    pub name: String,
    #[serde(default)]
    pub reason: String,
    /// Unix seconds.
    #[serde(default)]
    pub at: u64,
}

pub struct BanList {
    path: PathBuf,
    pub entries: BTreeMap<String, Ban>,
}
impl BanList {
    /// Reads `path`; a missing file is an empty list. A damaged file is an
    /// error, so a typo never silently unbans everyone.
    pub fn load(path: PathBuf) -> Result<Self, String> {
        let entries = match std::fs::read_to_string(&path) {
            Ok(text) => serde_json::from_str::<BTreeMap<String, Ban>>(&text)
                .map_err(|e| format!("{} is damaged: {e}", path.display()))?
                .into_iter()
                .filter_map(|(license, ban)| normalize(&license).map(|l| (l, ban)))
                .collect(),
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => BTreeMap::new(),
            Err(e) => return Err(format!("Cannot read {}: {e}", path.display())),
        };
        Ok(Self { path, entries })
    }
    pub fn empty(path: PathBuf) -> Self {
        Self {
            path,
            entries: BTreeMap::new(),
        }
    }
    fn save(&self) -> Result<(), String> {
        let text = serde_json::to_string_pretty(&self.entries).expect("plain data");
        let temp = self.path.with_extension("json.tmp");
        std::fs::write(&temp, text)
            .and_then(|()| std::fs::rename(&temp, &self.path))
            .map_err(|e| format!("Cannot save {}: {e}", self.path.display()))
    }
    /// Adds or replaces a ban and saves the list.
    pub fn add(&mut self, license: &str, name: &str, reason: &str) -> Result<String, String> {
        let license = normalize(license).ok_or("A license is 64 hex digits.")?;
        let at = std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map_or(0, |d| d.as_secs());
        self.entries.insert(
            license.clone(),
            Ban {
                name: name.chars().filter(|c| !c.is_control()).take(24).collect(),
                reason: reason
                    .chars()
                    .filter(|c| !c.is_control())
                    .take(120)
                    .collect(),
                at,
            },
        );
        self.save()?;
        Ok(license)
    }
    /// Removes a ban; `Ok(false)` when the license was not banned.
    pub fn remove(&mut self, license: &str) -> Result<bool, String> {
        let Some(license) = normalize(license) else {
            return Ok(false);
        };
        if self.entries.remove(&license).is_none() {
            return Ok(false);
        }
        self.save()?;
        Ok(true)
    }
    /// What the network layer checks at join: license -> reason.
    pub fn for_session(&self) -> HashMap<String, String> {
        self.entries
            .iter()
            .map(|(license, ban)| (license.clone(), ban.reason.clone()))
            .collect()
    }
}
/// `license:<hex>` or `<hex>`, any case, to 64 lowercase hex digits.
pub fn normalize(text: &str) -> Option<String> {
    let hex = text.trim();
    let hex = hex.strip_prefix("license:").unwrap_or(hex);
    sa_net::identity::valid_hex32(hex).then(|| hex.to_ascii_lowercase())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bans_save_reload_and_refuse_damaged_files() {
        let dir = std::env::temp_dir().join(format!("sare-bans-{}", sa_net::identity::nonce()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("bans.json");
        let mut list = BanList::load(path.clone()).unwrap();
        assert!(list.entries.is_empty());
        let key = "AB".repeat(32);
        assert!(list.add("nope", "x", "y").is_err());
        let license = list
            .add(&format!("license:{key}"), "Cheater\n", "Speed hacks")
            .unwrap();
        assert_eq!(license, "ab".repeat(32));
        let again = BanList::load(path.clone()).unwrap();
        assert_eq!(again.entries[&license].name, "Cheater");
        assert_eq!(again.for_session()[&license], "Speed hacks");
        let mut again = again;
        assert!(again.remove(&key).unwrap());
        assert!(!again.remove(&key).unwrap());
        assert!(BanList::load(path.clone()).unwrap().entries.is_empty());
        std::fs::write(&path, "{ not json").unwrap();
        assert!(BanList::load(path).is_err());
        let _ = std::fs::remove_dir_all(dir);
    }
}
