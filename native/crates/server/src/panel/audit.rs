//! What was done in the admin panel, by whom: one JSON object per line in
//! `panel/audit.jsonl`. Lines are only ever added.
use super::files;
use crate::script::unix_now;
use serde::{Deserialize, Serialize};
use std::{
    collections::VecDeque,
    io::Write,
    path::{Path, PathBuf},
};

/// Entries the panel can show.
const KEPT: usize = 1000;
/// A larger file is set aside as `audit.old.jsonl` at start.
const MAX_FILE: u64 = 8 * 1024 * 1024;

#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Entry {
    pub at: u64,
    pub who: String,
    pub from: String,
    pub what: String,
    pub ok: bool,
}
pub struct Audit {
    path: PathBuf,
    pub entries: VecDeque<Entry>,
}
impl Audit {
    pub fn load(path: PathBuf) -> Self {
        if std::fs::metadata(&path).is_ok_and(|m| m.len() > MAX_FILE) {
            let _ = std::fs::rename(&path, path.with_file_name("audit.old.jsonl"));
        }
        let mut entries = VecDeque::new();
        for entry in lines(&path) {
            if entries.len() == KEPT {
                entries.pop_front();
            }
            entries.push_back(entry);
        }
        Self { path, entries }
    }
    pub fn add(&mut self, who: &str, from: &str, what: &str, ok: bool) {
        let entry = Entry {
            at: unix_now(),
            who: who.into(),
            from: from.into(),
            what: what.chars().take(500).collect(),
            ok,
        };
        let mut line = serde_json::to_string(&entry).expect("plain data");
        line.push('\n');
        let saved = files::append(&self.path).and_then(|mut f| f.write_all(line.as_bytes()));
        if let Err(error) = saved {
            eprintln!("Admin panel: cannot write the audit log: {error}");
        }
        if self.entries.len() == KEPT {
            self.entries.pop_front();
        }
        self.entries.push_back(entry);
    }
}
/// The readable lines of a JSONL file; a half-written last line is skipped.
pub fn lines<T: serde::de::DeserializeOwned>(path: &Path) -> Vec<T> {
    std::fs::read_to_string(path)
        .unwrap_or_default()
        .lines()
        .filter_map(|line| serde_json::from_str(line).ok())
        .collect()
}
