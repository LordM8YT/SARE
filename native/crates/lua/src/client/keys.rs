//! Keys that scripts give their commands (`RegisterKeyMapping`), and the
//! player's own choice of key for them.
use super::{push, Host, Output, Shared};
use crate::cfxlua::joaat;
use serde_json::json;
use std::collections::BTreeMap;

const MAX_MAPPINGS: usize = 256;

#[derive(Clone, Debug, PartialEq)]
pub struct KeyMapping {
    pub resource: String,
    /// As the script wrote it: `+name` also runs `-name` when the key is let
    /// go.
    pub command: String,
    pub description: String,
    /// FiveM key names; empty for none.
    pub default: String,
    pub key: String,
}
impl KeyMapping {
    /// The name the player's choice is saved under.
    pub fn id(&self) -> String {
        format!("{}:{}", self.resource, self.command)
    }
}
#[derive(Default)]
pub(super) struct Keys {
    mappings: Vec<KeyMapping>,
    /// The player's choices: [`KeyMapping::id`] -> key.
    choices: BTreeMap<String, String>,
    /// `-` commands to run when their key is let go.
    down: Vec<(String, String)>,
}
impl Keys {
    /// The key of the command with this hash and the top bit set.
    pub(super) fn of_command(&self, control: i64) -> Option<String> {
        let hash = |m: &KeyMapping| joaat(&m.command) as u32 | 0x8000_0000;
        let mapped = self.mappings.iter().find(|m| hash(m) == control as u32);
        mapped.map(|m| m.key.clone())
    }
}
impl Shared {
    pub(super) fn map_key(
        &mut self,
        resource: &str,
        command: String,
        description: String,
        key: &str,
    ) {
        let keys = &mut self.keys;
        keys.mappings
            .retain(|m| m.resource != resource || m.command != command);
        if keys.mappings.len() >= MAX_MAPPINGS {
            return;
        }
        let default = key.trim().to_ascii_uppercase();
        let mut mapping = KeyMapping {
            resource: resource.into(),
            command,
            // A `~` at the end keeps FiveM from showing it with other kinds of key.
            description: (description.trim_end_matches('~').chars().take(80)).collect(),
            key: default.clone(),
            default,
        };
        if let Some(choice) = keys.choices.get(&mapping.id()) {
            mapping.key = choice.clone();
        }
        keys.mappings.push(mapping);
    }
    pub(super) fn forget_keys(&mut self, resource: &str) {
        self.keys.mappings.retain(|m| m.resource != resource);
    }
}
impl Host {
    /// What the scripts mapped, by resource and in their order.
    pub fn key_mappings(&self) -> Vec<KeyMapping> {
        let mut all = self.shared.borrow().keys.mappings.clone();
        all.sort_by(|a, b| a.resource.cmp(&b.resource));
        all
    }
    /// The player's choices of key, by [`KeyMapping::id`].
    pub fn choose_keys(&mut self, choices: &BTreeMap<String, String>) {
        let keys = &mut self.shared.borrow_mut().keys;
        if keys.choices == *choices {
            return;
        }
        keys.choices = choices.clone();
        for mapping in &mut keys.mappings {
            let choice = choices.get(&mapping.id());
            mapping.key = choice.unwrap_or(&mapping.default).clone();
        }
    }
    pub fn key_mapped(&self, key: &str) -> bool {
        let state = self.shared.borrow();
        state.keys.mappings.iter().any(|m| m.key == key)
    }
    /// A key press, by FiveM key name (`F5`, `E`, ...): runs the commands
    /// resources mapped to it. False when there are none.
    pub fn key_pressed(&mut self, key: &str) -> bool {
        let commands: Vec<String> = {
            let state = self.shared.borrow();
            let mapped = state.keys.mappings.iter().filter(|m| m.key == key);
            mapped.map(|m| m.command.clone()).collect()
        };
        for command in &commands {
            if let Some(name) = command.strip_prefix('+') {
                let down = &mut self.shared.borrow_mut().keys.down;
                down.push((key.into(), format!("-{name}")));
            }
            self.key_command(command);
        }
        !commands.is_empty()
    }
    /// The key was let go, or its presses go elsewhere now.
    pub fn key_released(&mut self, key: &str) {
        let down = std::mem::take(&mut self.shared.borrow_mut().keys.down);
        let (over, still): (Vec<_>, Vec<_>) = down.into_iter().partition(|(k, _)| k == key);
        self.shared.borrow_mut().keys.down = still;
        for (_, command) in over {
            self.key_command(&command);
        }
    }
    fn key_command(&mut self, command: &str) {
        // A command no client resource has goes to the server, as in FiveM.
        if !self.command(command) && !command.starts_with(['+', '-']) {
            push(
                &self.shared,
                Output::ServerEvent {
                    name: "__cfx_internal:commandFallback".into(),
                    payload: json!([command]).to_string(),
                },
            );
        }
    }
}
