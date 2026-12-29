//! Who may sign in to the admin panel, and what they may do there.
//!
//! Accounts live in `panel/accounts.json` next to server.cfg, with Argon2id
//! password hashes. A role is a set of permissions; `owner` has all of them
//! and is the only one that manages accounts. The server's own password
//! (`adminpanel_password`) signs in as the owner too, which is how the first
//! account gets made and how a locked-out owner gets back in.
use super::files;
use crate::script::unix_now;
use argon2::{
    password_hash::{PasswordHash, PasswordHasher, PasswordVerifier, SaltString},
    Argon2,
};
use serde::{Deserialize, Serialize};
use std::{
    collections::{BTreeMap, BTreeSet},
    path::PathBuf,
};

/// The role with every permission, and the name the server password signs in as.
pub const OWNER: &str = "owner";
pub const MIN_PASSWORD: usize = 10;
const MAX_PASSWORD: usize = 256;
const MAX_ACCOUNTS: usize = 64;
const MAX_ROLES: usize = 16;

/// What a role can hold: id, name, and whether it amounts to full control of
/// the server (the console can change the server's permissions and settings).
pub const PERMISSIONS: [(&str, &str, bool); 10] = [
    (
        "players",
        "Kick, warn and mute players, handle reports",
        false,
    ),
    ("bans", "Ban and unban players", false),
    ("whitelist", "Change the whitelist", false),
    ("announce", "Send messages to every player", false),
    ("power", "Restart and stop the server", false),
    ("resources", "Start, stop and restart resources", false),
    ("log", "Read the live console and the audit log", false),
    ("settings", "Change server settings", false),
    ("console", "Run any console command", true),
    (
        "files",
        "Edit cfg files, the startup order and in-game staff",
        true,
    ),
];

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Account {
    hash: String,
    pub role: String,
    /// The password was chosen by somebody else: change it first.
    #[serde(default)]
    pub must_change: bool,
    #[serde(default)]
    pub created: u64,
    #[serde(default)]
    pub last_login: u64,
}
#[derive(Default, Serialize, Deserialize)]
struct Saved {
    accounts: BTreeMap<String, Account>,
    roles: BTreeMap<String, BTreeSet<String>>,
}
pub struct Accounts {
    path: PathBuf,
    saved: Saved,
    /// Checked for unknown names, so that they take as long as known ones.
    decoy: String,
}

fn default_roles() -> BTreeMap<String, BTreeSet<String>> {
    let set = |list: &[&str]| list.iter().map(|p| p.to_string()).collect();
    BTreeMap::from([
        (
            "admin".into(),
            PERMISSIONS
                .iter()
                .filter(|(.., full)| !full)
                .map(|(id, ..)| id.to_string())
                .collect(),
        ),
        ("moderator".into(), set(&["players", "bans", "announce"])),
        ("viewer".into(), set(&[])),
    ])
}
pub fn hash(password: &str) -> Result<String, String> {
    let mut salt = [0; 16];
    getrandom::fill(&mut salt).map_err(|e| format!("No random numbers: {e}"))?;
    let salt = SaltString::encode_b64(&salt).map_err(|e| e.to_string())?;
    let hash = Argon2::default().hash_password(password.as_bytes(), &salt);
    Ok(hash.map_err(|e| e.to_string())?.to_string())
}
pub fn matches(hash: &str, password: &str) -> bool {
    PasswordHash::new(hash).is_ok_and(|hash| {
        Argon2::default()
            .verify_password(password.as_bytes(), &hash)
            .is_ok()
    })
}
fn valid_name(name: &str) -> bool {
    (2..=24).contains(&name.len())
        && name
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"_-.".contains(&b))
}
pub fn check_password(password: &str) -> Result<(), String> {
    if password.chars().count() < MIN_PASSWORD {
        return Err(format!(
            "A password needs at least {MIN_PASSWORD} characters."
        ));
    }
    if password.len() > MAX_PASSWORD {
        return Err("That password is too long.".into());
    }
    Ok(())
}

impl Accounts {
    pub fn load(path: PathBuf) -> Result<Self, String> {
        let mut saved: Saved = match std::fs::read_to_string(&path) {
            Ok(text) => serde_json::from_str(&text)
                .map_err(|e| format!("{} is damaged: {e}", path.display()))?,
            Err(e) if e.kind() == std::io::ErrorKind::NotFound => Saved::default(),
            Err(e) => return Err(format!("Cannot read {}: {e}", path.display())),
        };
        if saved.roles.is_empty() {
            saved.roles = default_roles();
        }
        Ok(Self {
            path,
            saved,
            decoy: hash("nobody has this password")?,
        })
    }
    /// Applies `change` and saves; a failed save changes nothing.
    fn change(&mut self, change: impl FnOnce(&mut Saved)) -> Result<(), String> {
        let mut next = Saved {
            accounts: self.saved.accounts.clone(),
            roles: self.saved.roles.clone(),
        };
        change(&mut next);
        let text = serde_json::to_string_pretty(&next).expect("plain data");
        files::write_private(&self.path, text.as_bytes())
            .map_err(|e| format!("Cannot save {}: {e}", self.path.display()))?;
        self.saved = next;
        Ok(())
    }
    pub fn get(&self, name: &str) -> Option<&Account> {
        self.saved.accounts.get(name)
    }
    pub fn all(&self) -> &BTreeMap<String, Account> {
        &self.saved.accounts
    }
    pub fn roles(&self) -> &BTreeMap<String, BTreeSet<String>> {
        &self.saved.roles
    }
    pub fn has_owner(&self) -> bool {
        self.saved.accounts.values().any(|a| a.role == OWNER)
    }
    /// The hash to check a sign-in against. The check itself is slow on
    /// purpose, so it runs without holding the accounts.
    pub fn hash_for(&self, name: &str) -> (String, bool) {
        match self.get(name) {
            Some(account) => (account.hash.clone(), true),
            None => (self.decoy.clone(), false),
        }
    }
    pub fn signed_in(&mut self, name: &str) {
        let _ = self.change(|s| {
            if let Some(account) = s.accounts.get_mut(name) {
                account.last_login = unix_now();
            }
        });
    }
    /// What a role may do now. Unknown roles may do nothing.
    pub fn permissions(&self, role: &str) -> BTreeSet<String> {
        if role == OWNER {
            return PERMISSIONS.iter().map(|(id, ..)| id.to_string()).collect();
        }
        self.saved.roles.get(role).cloned().unwrap_or_default()
    }
    fn check_role(&self, role: &str) -> Result<(), String> {
        if role == OWNER || self.saved.roles.contains_key(role) {
            Ok(())
        } else {
            Err(format!("There is no role {role}."))
        }
    }
    pub fn create(&mut self, name: &str, password: &str, role: &str) -> Result<(), String> {
        if !valid_name(name) {
            return Err("A name has 2-24 characters: a-z, 0-9, _ - and .".into());
        }
        if name == OWNER || self.get(name).is_some() {
            return Err(format!("The name {name} is taken."));
        }
        if self.saved.accounts.len() >= MAX_ACCOUNTS {
            return Err(format!("A server has at most {MAX_ACCOUNTS} accounts."));
        }
        self.check_role(role)?;
        check_password(password)?;
        let account = Account {
            hash: hash(password)?,
            role: role.into(),
            must_change: true,
            created: unix_now(),
            last_login: 0,
        };
        self.change(|s| {
            s.accounts.insert(name.into(), account);
        })
    }
    /// `by_owner`: somebody else chose the password.
    pub fn set_password(
        &mut self,
        name: &str,
        password: &str,
        by_owner: bool,
    ) -> Result<(), String> {
        check_password(password)?;
        if self.get(name).is_none() {
            return Err(format!("There is no account {name}."));
        }
        let hash = hash(password)?;
        self.change(|s| {
            if let Some(account) = s.accounts.get_mut(name) {
                account.hash = hash;
                account.must_change = by_owner;
            }
        })
    }
    pub fn set_role(&mut self, name: &str, role: &str) -> Result<(), String> {
        self.check_role(role)?;
        if self.get(name).is_none() {
            return Err(format!("There is no account {name}."));
        }
        self.change(|s| {
            if let Some(account) = s.accounts.get_mut(name) {
                account.role = role.into();
            }
        })
    }
    pub fn delete(&mut self, name: &str) -> Result<(), String> {
        if self.get(name).is_none() {
            return Err(format!("There is no account {name}."));
        }
        self.change(|s| {
            s.accounts.remove(name);
        })
    }
    pub fn save_role(&mut self, role: &str, permissions: BTreeSet<String>) -> Result<(), String> {
        if !valid_name(role) || role == OWNER {
            return Err(
                "A role name has 2-24 characters: a-z, 0-9, _ - and . (owner is fixed).".into(),
            );
        }
        if let Some(unknown) = permissions
            .iter()
            .find(|p| !PERMISSIONS.iter().any(|(id, ..)| id == p))
        {
            return Err(format!("There is no permission {unknown}."));
        }
        if !self.saved.roles.contains_key(role) && self.saved.roles.len() >= MAX_ROLES {
            return Err(format!("A server has at most {MAX_ROLES} roles."));
        }
        self.change(|s| {
            s.roles.insert(role.into(), permissions);
        })
    }
    pub fn delete_role(&mut self, role: &str) -> Result<(), String> {
        if !self.saved.roles.contains_key(role) {
            return Err(format!("There is no role {role}."));
        }
        if self.saved.roles.len() == 1 {
            return Err("Keep at least one role besides owner.".into());
        }
        if let Some((name, _)) = self.saved.accounts.iter().find(|(_, a)| a.role == role) {
            return Err(format!("{name} has the role {role}. Change that first."));
        }
        self.change(|s| {
            s.roles.remove(role);
        })
    }
}
/// Whether `password` belongs to the hash from [`Accounts::hash_for`].
pub fn verify(found: &(String, bool), password: &str) -> bool {
    password.len() <= MAX_PASSWORD && matches(&found.0, password) && found.1
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn accounts_are_saved_hashed_and_roles_limit_them() {
        let dir = std::env::temp_dir().join(format!("sare-acc-{}", sa_net::identity::nonce()));
        let path = dir.join("panel/accounts.json");
        let mut accounts = Accounts::load(path.clone()).unwrap();
        assert!(accounts
            .create("Bad Name", "long enough 1", "admin")
            .is_err());
        assert!(accounts.create(OWNER, "long enough 1", "admin").is_err());
        assert!(accounts.create("mia", "short", "admin").is_err());
        assert!(accounts.create("mia", "long enough 1", "king").is_err());
        accounts
            .create("mia", "long enough 1", "moderator")
            .unwrap();
        assert!(accounts.create("mia", "long enough 1", "admin").is_err());

        let text = std::fs::read_to_string(&path).unwrap();
        assert!(text.contains("$argon2id$") && !text.contains("long enough"));
        #[cfg(unix)]
        {
            use std::os::unix::fs::PermissionsExt;
            let mode = std::fs::metadata(&path).unwrap().permissions().mode();
            assert_eq!(mode & 0o777, 0o600);
        }

        let mut accounts = Accounts::load(path.clone()).unwrap();
        assert!(accounts.get("mia").unwrap().must_change);
        assert!(verify(&accounts.hash_for("mia"), "long enough 1"));
        assert!(!verify(&accounts.hash_for("mia"), "long enough 2"));
        assert!(!verify(
            &accounts.hash_for("nobody"),
            "nobody has this password"
        ));
        accounts
            .set_password("mia", "something else", false)
            .unwrap();
        assert!(!verify(&accounts.hash_for("mia"), "long enough 1"));
        assert!(!accounts.get("mia").unwrap().must_change);

        assert!(accounts.permissions("moderator").contains("bans"));
        assert!(!accounts.permissions("admin").contains("console"));
        assert!(accounts.permissions(OWNER).contains("console"));
        assert!(accounts.permissions("gone").is_empty());
        let only = |p: &str| BTreeSet::from([p.to_string()]);
        assert!(accounts.save_role("helper", only("fly")).is_err());
        assert!(accounts.save_role(OWNER, only("log")).is_err());
        accounts.save_role("helper", only("log")).unwrap();
        accounts.set_role("mia", "helper").unwrap();
        assert!(accounts.delete_role("helper").is_err(), "in use");
        accounts.delete("mia").unwrap();
        accounts.delete_role("helper").unwrap();

        std::fs::write(&path, "{ not json").unwrap();
        assert!(Accounts::load(path).is_err());
        let _ = std::fs::remove_dir_all(dir);
    }
}
