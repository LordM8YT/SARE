//! Scripting in VS Code (or any editor). Each world script is its own file
//! under the world's `scripts/` folder (`Script::file`). Studio opens the
//! folder in VS Code and watches the files: when one is saved there, the
//! world takes the new text, and a running playtest restarts its scripts
//! with it (hot reload) without leaving the game.
use super::{BuildMode, Request};
use std::collections::HashMap;
use std::path::PathBuf;
use std::time::{Duration, Instant, SystemTime};

/// How often the script files are looked at.
pub const EVERY: Duration = Duration::from_secs(1);

/// When each script file was last seen changed.
#[derive(Default)]
pub struct Watch {
    next: Option<Instant>,
    stamps: HashMap<String, SystemTime>,
}

/// The folder the script paths are relative to: the layout's.
pub fn folder(build: &BuildMode) -> PathBuf {
    let layout = build.project.layout_path();
    layout
        .parent()
        .map_or_else(|| build.project.folder.clone(), |p| p.to_path_buf())
}

/// Take script files changed on disk into the world; `now` skips the wait.
/// Returns how many scripts changed. A playtest reloads its scripts.
pub fn poll(build: &mut BuildMode, now: bool) -> usize {
    let at = Instant::now();
    if !now && build.script_watch.next.is_some_and(|next| at < next) {
        return 0;
    }
    build.script_watch.next = Some(at + EVERY);
    let folder = folder(build);
    let mut changed = Vec::new();
    let mut problems = Vec::new();
    let stamps = &mut build.script_watch.stamps;
    for script in build.doc.layout.scripts_mut() {
        let Some(file) = script.file.clone() else {
            continue;
        };
        let Ok(path) = sa_scene::world_layout::script_path(&folder, &file) else {
            continue;
        };
        let Ok(modified) = std::fs::metadata(&path).and_then(|m| m.modified()) else {
            continue;
        };
        // The first look only notes the time: the world was read from it.
        match stamps.insert(file.clone(), modified) {
            Some(before) if before != modified => {}
            _ => continue,
        }
        match std::fs::read(&path) {
            Ok(bytes) if bytes.len() > sa_scene::world_layout::Script::MAX_SOURCE => {
                problems.push(format!(
                    "{file} is bigger than {} KiB; the old version stays",
                    sa_scene::world_layout::Script::MAX_SOURCE / 1024
                ))
            }
            Ok(bytes) => match String::from_utf8(bytes) {
                Ok(text) if text != script.source => {
                    script.source = text;
                    changed.push(file);
                }
                Ok(_) => {}
                Err(_) => problems.push(format!("{file} is not UTF-8 text; the old version stays")),
            },
            // Half-saved: the next look tries again.
            Err(_) => {
                stamps.remove(&file);
            }
        }
    }
    for problem in problems {
        build.warn(problem);
    }
    if !changed.is_empty() {
        build.info(format!("Updated from file: {}", changed.join(", ")));
        if build.playtesting && !build.requests.contains(&Request::ReloadScripts) {
            build.requests.push(Request::ReloadScripts);
        }
    }
    changed.len()
}

/// Open the world folder in VS Code (`code`), or in the file manager when
/// VS Code is not installed. Scripts without a file get one first (Save).
pub fn open_in_vscode(build: &mut BuildMode) {
    if build
        .doc
        .layout
        .all_scripts()
        .iter()
        .any(|(_, s)| s.file.is_none())
    {
        build.save();
    }
    let folder = build.project.folder.clone();
    let started = if cfg!(windows) {
        // `code` is a .cmd script on Windows, which only cmd can run.
        let mut command = std::process::Command::new("cmd");
        command.arg("/C").arg("code").arg(&folder);
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        command.status().is_ok_and(|s| s.success())
    } else {
        std::process::Command::new("code")
            .arg(&folder)
            .spawn()
            .is_ok()
    };
    if started {
        build.info("Opened the world in VS Code. Save a script there and it plays at once.");
    } else {
        super::panels::open_folder(&folder);
        build.warn(
            "VS Code was not found (the `code` command). Install it from code.visualstudio.com; the world folder is open instead, and any editor works.",
        );
    }
}
