//! server.cfg as the admin panel edits it: single settings, the startup
//! order, in-game staff, and whole files, checked before they are saved.
//!
//! Comments and everything the panel does not understand stay as they are.
//! The version before each change is kept in `panel/backups/`.
use super::files;
use crate::{cfg, console, schedule, script};
use serde::Serialize;
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeSet,
    fs,
    net::SocketAddr,
    path::{Path, PathBuf},
};

const MAX_FILE: usize = 256 * 1024;
const BACKUPS: usize = 50;

pub enum Kind {
    /// Most characters.
    Text(usize),
    Number(u32, u32),
    Switch,
    Choice(&'static [&'static str]),
}
pub struct Setting {
    pub name: &'static str,
    pub group: &'static str,
    pub label: &'static str,
    pub help: &'static str,
    pub kind: Kind,
    pub default: &'static str,
    /// Read only when the server starts.
    pub restart: bool,
    /// Shown to players: `sets` instead of `set`.
    pub public: bool,
}
const fn setting(
    name: &'static str,
    group: &'static str,
    label: &'static str,
    help: &'static str,
    kind: Kind,
    default: &'static str,
) -> Setting {
    Setting {
        name,
        group,
        label,
        help,
        kind,
        default,
        restart: false,
        public: false,
    }
}
const fn public(mut setting: Setting) -> Setting {
    setting.public = true;
    setting
}
const fn at_start(mut setting: Setting) -> Setting {
    setting.restart = true;
    setting
}
#[rustfmt::skip]
pub const SETTINGS: &[Setting] = &[
    at_start(setting("sv_hostname", "Server", "Server name", "1-24 characters, shown in the server list.", Kind::Text(24), "SARE Server")),
    setting("sv_maxclients", "Server", "Player slots", "1-128.", Kind::Number(1, sa_net::MAX_PLAYERS as u32), "20"),
    setting("sv_queueSize", "Server", "Waiting line", "Players who may wait while the server is full. 0 turns the line off.", Kind::Number(0, 64), "16"),
    setting("sv_voiceRange", "Server", "Voice chat range", "How many metres a player's voice carries. 0 turns voice chat off. Scripts can choose per player.", Kind::Number(0, 127), "15"),
    setting("sv_reconnectGrace", "Server", "Seconds to come back", "How long the place of a player who lost the connection is kept.", Kind::Number(0, 300), "30"),
    at_start(setting("sv_autoUpdate", "Server", "Update by itself", "Installs new SARE releases while nobody is playing.", Kind::Switch, "true")),
    setting("sv_restartTimes", "Restarts and logs", "Restart every day at", "For example 00:00 12:00 18:00. Players are warned from 30 minutes before. Empty: no set restarts.", Kind::Text(150), ""),
    setting("sv_timeZone", "Restarts and logs", "Time zone", "For example Europe/Oslo. Empty: the computer's own.", Kind::Text(40), ""),
    setting("sv_logDays", "Restarts and logs", "Days to keep log files", "0 writes no log files.", Kind::Number(0, 365), "14"),
    public(setting("sv_projectDesc", "Server list", "Description", "", Kind::Text(200), "")),
    public(setting("tags", "Server list", "Tags", "Separated by commas.", Kind::Text(120), "")),
    public(setting("locale", "Server list", "Language", "For example en-US or nb-NO.", Kind::Text(16), "")),
    public(setting("sv_rules", "Server list", "Rules", "Separated by |.", Kind::Text(500), "")),
    public(setting("sv_discord", "Server list", "Discord invite", "A discord.gg link.", Kind::Text(100), "")),
    setting("sv_whitelist", "Safety", "Only the whitelist may join", "", Kind::Switch, "false"),
    setting("sv_requireIdentity", "Safety", "Only verified players", "Without it bans can be dodged.", Kind::Switch, "true"),
    setting("sv_movementChecks", "Safety", "Speed and teleport checks", "warn tells staff, enforce also puts the player back, kick also removes them.", Kind::Choice(&["off", "warn", "enforce", "kick"]), "warn"),
    setting("sv_entityLockdown", "Safety", "Shared traffic", "strict: games share no traffic cars, only the server's entities are seen by others.", Kind::Choice(&["inactive", "strict"]), "inactive"),
    setting("sv_respawnTime", "Game", "Seconds until respawn", "0 leaves it to scripts.", Kind::Number(0, 3600), "5"),
    setting("sv_scriptTimeout", "Game", "Script time limit", "Seconds before a hanging script is stopped. 0 = never.", Kind::Number(0, 600), "10"),
    at_start(public(setting("content_pack", "Game", "World", "The id of the content pack players join in. Empty: San Andreas.", Kind::Text(64), ""))),
];
pub fn find_setting(name: &str) -> Option<&'static Setting> {
    SETTINGS.iter().find(|s| s.name == name)
}
impl Setting {
    /// The value as it goes into the file, or what is wrong with it.
    pub fn check(&self, value: &str) -> Result<String, String> {
        let value = value.trim();
        if value.chars().any(|c| c.is_control() || c == '"') {
            return Err(format!(
                "{} cannot contain quotation marks or line breaks.",
                self.label
            ));
        }
        match self.kind {
            Kind::Text(most) => {
                if value.chars().count() > most {
                    return Err(format!("{} has at most {most} characters.", self.label));
                }
                if value.is_empty() && self.name == "sv_hostname" {
                    return Err("The server needs a name.".into());
                }
                if self.name == "content_pack"
                    && !value.is_empty()
                    && !sa_net::resources::valid_pack_id(value)
                {
                    return Err("A world id has only lowercase letters, digits, - and _.".into());
                }
                if self.name == "sv_restartTimes" {
                    return schedule::parse_times(value).map(|t| schedule::write_times(&t));
                }
                if self.name == "sv_timeZone" {
                    schedule::find_zone(value)?;
                }
                Ok(value.into())
            }
            Kind::Number(low, high) => match value.parse::<u32>() {
                Ok(n) if (low..=high).contains(&n) => Ok(n.to_string()),
                _ => Err(format!(
                    "{} is a whole number from {low} to {high}.",
                    self.label
                )),
            },
            Kind::Switch => match value.to_ascii_lowercase().as_str() {
                "true" | "on" | "yes" | "1" => Ok("true".into()),
                "false" | "off" | "no" | "0" => Ok("false".into()),
                _ => Err(format!("{} is true or false.", self.label)),
            },
            Kind::Choice(options) => {
                let value = value.to_ascii_lowercase();
                if options.contains(&value.as_str()) {
                    Ok(value)
                } else {
                    Err(format!("{} is one of {}.", self.label, options.join(", ")))
                }
            }
        }
    }
}

/// The cfg files of a server and the folder they are in.
pub struct Config {
    root: PathBuf,
    /// Files the server starts with, usually only server.cfg.
    main: Vec<PathBuf>,
}
/// One line of a cfg file, in the order the server runs them.
struct Line {
    file: PathBuf,
    index: usize,
    text: String,
    commands: Vec<Vec<String>>,
}
/// A cfg file split so that joining it again gives the same bytes.
struct Text {
    lines: Vec<String>,
    end: &'static str,
}
impl Text {
    fn new(text: &str) -> Self {
        Self {
            end: if text.contains("\r\n") { "\r\n" } else { "\n" },
            lines: text.lines().map(str::to_string).collect(),
        }
    }
    fn join(&self) -> String {
        let mut text = self.lines.join(self.end);
        text.push_str(self.end);
        text
    }
}
#[derive(Debug, PartialEq, Serialize)]
pub struct Problem {
    /// Counted from 1.
    pub line: usize,
    /// Errors stop the file from being saved.
    pub error: bool,
    pub text: String,
}
#[derive(Serialize)]
pub struct Item {
    /// What the line starts: `chat`, `[system]` or several names.
    pub name: String,
    pub file: String,
}

pub fn version(text: &str) -> String {
    Sha256::digest(text.as_bytes())
        .iter()
        .take(16)
        .map(|b| format!("{b:02x}"))
        .collect()
}
fn quote(value: &str) -> String {
    let plain = !value.is_empty()
        && value
            .chars()
            .all(|c| c.is_alphanumeric() || "_-.:".contains(c));
    if plain {
        value.into()
    } else {
        format!("\"{value}\"")
    }
}
/// The comment at the end of a line, with the space before it.
fn comment(line: &str) -> &str {
    let (mut quote, mut in_word) = (None, false);
    let mut space = 0;
    for (at, c) in line.char_indices() {
        match quote {
            Some(q) => {
                if c == q {
                    quote = None;
                }
            }
            None => match c {
                '"' | '\'' => (quote, in_word) = (Some(c), true),
                '#' if !in_word => return &line[space..],
                '/' if !in_word && line[at..].starts_with("//") => return &line[space..],
                c if c.is_whitespace() || c == ';' => {
                    if in_word {
                        space = at;
                    }
                    in_word = false;
                }
                _ => in_word = true,
            },
        }
    }
    ""
}
/// The name and value a command gives a setting, if it does.
fn assignment(words: &[String]) -> Option<(&str, &str)> {
    match words {
        [set, name, value, ..]
            if ["set", "sets", "setr", "seta"].contains(&set.to_ascii_lowercase().as_str()) =>
        {
            Some((name, value))
        }
        [name, value] if !console::BUILTINS.contains(&name.as_str()) => Some((name, value)),
        _ => None,
    }
}
fn starts(words: &[String]) -> Option<String> {
    let command = words.first()?.to_ascii_lowercase();
    (["ensure", "start", "restart"].contains(&command.as_str()) && words.len() > 1)
        .then(|| words[1..].join(" "))
}

impl Config {
    pub fn new(resources_dir: &Path, main: &[PathBuf]) -> Self {
        let root = resources_dir.parent().unwrap_or(Path::new(""));
        let root = if root.as_os_str().is_empty() {
            PathBuf::from(".")
        } else {
            root.to_path_buf()
        };
        let main = if main.is_empty() {
            vec!["server.cfg".into()]
        } else {
            main.to_vec()
        };
        Self { root, main }
    }
    fn backups(&self) -> PathBuf {
        self.root.join("panel/backups")
    }
    /// Every line in the order the server runs them, following `exec`. A file
    /// that runs twice is here once, so that no line is changed twice.
    fn lines(&self) -> Vec<Line> {
        fn walk(config: &Config, file: &Path, seen: &mut BTreeSet<PathBuf>, lines: &mut Vec<Line>) {
            let Ok(text) = config.read(file) else { return };
            if !config.path(file).is_ok_and(|path| seen.insert(path)) {
                return;
            }
            for (index, text) in text.lines().enumerate() {
                let commands = cfg::parse_line(text);
                let runs: Vec<PathBuf> = commands
                    .iter()
                    .filter(|w| w.len() > 1 && w[0].eq_ignore_ascii_case("exec"))
                    .map(|w| PathBuf::from(&w[1]))
                    .collect();
                lines.push(Line {
                    file: file.into(),
                    index,
                    text: text.into(),
                    commands,
                });
                if seen.len() < 64 {
                    for file in runs {
                        walk(config, &file, seen, lines);
                    }
                }
            }
        }
        let (mut seen, mut lines) = (BTreeSet::new(), Vec::new());
        for file in &self.main {
            walk(self, file, &mut seen, &mut lines);
        }
        lines
    }
    /// Files the panel may edit: the ones the server runs, in its folder.
    pub fn files(&self) -> Vec<String> {
        let mut files: Vec<String> = Vec::new();
        let run = self.lines();
        let all = self.main.iter().chain(run.iter().map(|l| &l.file));
        for file in all {
            let name = file.to_string_lossy().into_owned();
            if !files.contains(&name) && self.path(file).is_ok() {
                files.push(name);
            }
        }
        files
    }
    /// The real place of a cfg file, if it is one and inside the server folder.
    fn path(&self, file: &Path) -> Result<PathBuf, String> {
        let refused = || format!("{} is not a cfg file of this server.", file.display());
        let root = self.root.canonicalize().map_err(|_| refused())?;
        let path = root.join(file).canonicalize().map_err(|_| refused())?;
        let cfg = path.extension().is_some_and(|e| e == "cfg");
        if cfg && path.is_file() && path.starts_with(&root) {
            Ok(path)
        } else {
            Err(refused())
        }
    }
    pub fn read(&self, file: &Path) -> Result<String, String> {
        let path = self.path(file)?;
        let size = fs::metadata(&path).map_or(0, |m| m.len());
        if size > MAX_FILE as u64 {
            return Err(format!("{} is larger than 256 KiB.", file.display()));
        }
        fs::read_to_string(path).map_err(|e| format!("Cannot read {}: {e}", file.display()))
    }
    fn write(&self, file: &Path, text: &str) -> Result<(), String> {
        let path = self.path(file)?;
        let failed = |e: std::io::Error| format!("Cannot save {}: {e}", file.display());
        let old = fs::read(&path).map_err(failed)?;
        let name = path.file_name().unwrap_or_default().to_string_lossy();
        // The number keeps several changes in one second apart.
        let backup = format!("{name}.{}-{}", script::unix_now(), &version(text)[..6]);
        files::write_private(&self.backups().join(backup), &old).map_err(failed)?;
        self.forget_old_backups();
        files::write_private(&path, text.as_bytes()).map_err(failed)
    }
    fn forget_old_backups(&self) {
        let Ok(entries) = fs::read_dir(self.backups()) else {
            return;
        };
        let mut files: Vec<_> = entries
            .flatten()
            .filter_map(|e| Some((e.metadata().ok()?.modified().ok()?, e.path())))
            .collect();
        files.sort();
        let extra = files.len().saturating_sub(BACKUPS);
        for (_, path) in files.into_iter().take(extra) {
            let _ = fs::remove_file(path);
        }
    }
    /// Changes some files: `None` removes a line, `Some` replaces it.
    fn edit(&self, changes: &[(&Line, Option<String>)]) -> Result<(), String> {
        let touched: BTreeSet<&PathBuf> = changes.iter().map(|(line, _)| &line.file).collect();
        for file in touched {
            let mut text = Text::new(&self.read(file)?);
            let mut mine: Vec<_> = changes.iter().filter(|(l, _)| &l.file == file).collect();
            mine.sort_by_key(|(line, _)| std::cmp::Reverse(line.index));
            for (line, new) in mine {
                match new {
                    Some(new) => text.lines[line.index] = new.clone(),
                    None => {
                        text.lines.remove(line.index);
                    }
                }
            }
            self.write(file, &text.join())?;
        }
        Ok(())
    }
    /// Adds a line at the end of the first file, where it has the last word.
    fn add(&self, line: String) -> Result<(), String> {
        let file = &self.main[0];
        let mut text = Text::new(&self.read(file)?);
        text.lines.push(line);
        self.write(file, &text.join())
    }

    /// Saves one checked setting where the server reads it last.
    pub fn save_setting(&self, setting: &Setting, value: &str) -> Result<(), String> {
        let lines = self.lines();
        let sets = |l: &&Line| {
            l.commands
                .iter()
                .any(|w| assignment(w).is_some_and(|(n, _)| n == setting.name))
        };
        let Some(line) = lines.iter().rfind(sets) else {
            let set = if setting.public { "sets" } else { "set" };
            return self.add(format!("{set} {} {}", setting.name, quote(value)));
        };
        let [words] = line.commands.as_slice() else {
            return Err(format!(
                "Line {} of {} sets {} together with other commands. Change it in the file.",
                line.index + 1,
                line.file.display(),
                setting.name
            ));
        };
        let before = if words[0] == setting.name {
            words[0].clone()
        } else {
            format!("{} {}", words[0], words[1])
        };
        let new = format!("{before} {}{}", quote(value), comment(&line.text));
        self.edit(&[(line, Some(new))])
    }

    /// What the server starts, in order. Lines with several commands are
    /// left out: they can only be changed in the file.
    pub fn startup(&self) -> Vec<Item> {
        self.lines()
            .iter()
            .filter(|l| l.commands.len() == 1)
            .filter_map(|l| {
                Some(Item {
                    name: starts(&l.commands[0])?,
                    file: l.file.to_string_lossy().into_owned(),
                })
            })
            .collect()
    }
    /// Puts the startup lines in a new order, adds new ones and removes the
    /// ones left out. A line keeps its comment.
    pub fn save_startup(&self, order: &[String]) -> Result<(), String> {
        let lines = self.lines();
        let slots: Vec<(&Line, String)> = lines
            .iter()
            .filter(|l| l.commands.len() == 1)
            .filter_map(|l| Some((l, starts(&l.commands[0])?)))
            .collect();
        let mut unused: Vec<&(&Line, String)> = slots.iter().collect();
        let mut wanted = Vec::new();
        for name in order {
            let known = unused.iter().position(|(_, n)| n == name);
            wanted.push(match known {
                Some(at) => unused.remove(at).0.text.clone(),
                None => format!("ensure {}", quote_name(name)?),
            });
        }
        if slots.is_empty() {
            return match wanted.is_empty() {
                true => Ok(()),
                false => self.add(wanted.join("\n")),
            };
        }
        let mut wanted = wanted.into_iter();
        let last = slots.len() - 1;
        let mut changes = Vec::new();
        for (at, (line, _)) in slots.iter().enumerate() {
            let mut new = wanted.next();
            if at == last {
                // More lines than before go where the last one was.
                for more in wanted.by_ref() {
                    new = new.map(|n| format!("{n}\n{more}"));
                }
            }
            changes.push((*line, new));
        }
        self.edit(&changes)
    }

    /// Adds or removes `add_principal <child> <parent>`.
    pub fn save_principal(
        &self,
        child: &str,
        parent: &str,
        note: &str,
        add: bool,
    ) -> Result<(), String> {
        let lines = self.lines();
        let same = |w: &Vec<String>| {
            w.len() >= 3
                && w[0].eq_ignore_ascii_case("add_principal")
                && w[1].eq_ignore_ascii_case(child)
                && w[2] == parent
        };
        let found: Vec<&Line> = lines
            .iter()
            .filter(|l| l.commands.iter().any(same))
            .collect();
        if add {
            if !found.is_empty() {
                return Ok(());
            }
            let note = if note.is_empty() {
                String::new()
            } else {
                format!(" # {note}")
            };
            return self.add(format!("add_principal {child} {parent}{note}"));
        }
        if let Some(line) = found.iter().find(|l| l.commands.len() > 1) {
            return Err(format!(
                "Line {} of {} has several commands. Change it in the file.",
                line.index + 1,
                line.file.display()
            ));
        }
        let changes: Vec<(&Line, Option<String>)> = found.into_iter().map(|l| (l, None)).collect();
        self.edit(&changes)
    }

    /// Looks for mistakes. `known` answers whether a resource or category exists.
    pub fn check(&self, text: &str, known: impl Fn(&str) -> bool) -> Vec<Problem> {
        let mut problems = Vec::new();
        for (index, line) in text.lines().enumerate() {
            let mut say = |error: bool, text: String| {
                problems.push(Problem {
                    line: index + 1,
                    error,
                    text,
                });
            };
            if let Some(quote) = open_quote(line) {
                say(true, format!("The {quote} is never closed."));
                continue;
            }
            for words in cfg::parse_line(line) {
                self.check_command(&words, &known, &mut say);
            }
        }
        problems
    }
    fn check_command(
        &self,
        words: &[String],
        known: &impl Fn(&str) -> bool,
        say: &mut impl FnMut(bool, String),
    ) {
        let command = words[0].to_ascii_lowercase();
        let args = &words[1..];
        if let Some((name, value)) = assignment(words) {
            if let Some(setting) = find_setting(name) {
                if let Err(error) = setting.check(value) {
                    say(true, error);
                }
            } else if name == "adminpanel_endpoint"
                && !value.eq_ignore_ascii_case("off")
                && value.parse::<SocketAddr>().is_err()
            {
                say(true, "adminpanel_endpoint is ip:port, or off.".into());
            } else if name == "adminpanel_password"
                && !value.is_empty()
                && value.chars().count() < 8
            {
                say(true, "adminpanel_password needs 8 characters.".into());
            } else if command == name.to_ascii_lowercase()
                && !name.starts_with("sv_")
                && !name.starts_with("rcon_")
                && !console::BARE_CONVARS.contains(&command.as_str())
            {
                say(
                    false,
                    format!(
                        "The server does not know {name}. A setting of your own starts with set."
                    ),
                );
            }
            return;
        }
        match command.as_str() {
            "set" | "sets" | "setr" | "seta" => say(true, format!("{command} <name> <value>")),
            "ensure" | "start" | "stop" | "restart" => {
                if args.is_empty() {
                    say(true, format!("{command} which resource?"));
                }
                for name in args.iter().filter(|n| !known(n)) {
                    say(false, format!("There is no resource {name} in resources/."));
                }
            }
            "endpoint_add_tcp" | "endpoint_add_udp" => {
                if args
                    .first()
                    .is_none_or(|a| a.parse::<SocketAddr>().is_err())
                {
                    say(true, format!("{command} \"0.0.0.0:7777\""));
                }
            }
            "exec" => match args.first() {
                Some(file) if self.path(Path::new(file)).is_err() => {
                    say(
                        false,
                        format!("There is no file {file} in the server folder."),
                    );
                }
                Some(_) => {}
                None => say(true, "exec which file?".into()),
            },
            "add_ace" | "remove_ace" => {
                let access = args.get(2).map(|a| a.to_ascii_lowercase());
                let fine = match access.as_deref() {
                    Some("allow" | "deny") => true,
                    Some(_) => false,
                    None => command == "remove_ace" && args.len() == 2,
                };
                if !fine {
                    say(true, format!("{command} <who> <what> <allow|deny>"));
                }
            }
            "add_principal" | "remove_principal" if args.len() != 2 => {
                say(true, format!("{command} <who> <group>"));
            }
            _ if console::BUILTINS.contains(&command.as_str()) => {}
            _ => say(
                false,
                format!("The server does not know {command}. It works only if a resource adds it."),
            ),
        }
    }
    /// Saves a whole file that has no errors. `base` is the [`version`] it
    /// was edited from: somebody else's change is not overwritten.
    pub fn save_file(
        &self,
        file: &str,
        text: &str,
        base: &str,
        known: impl Fn(&str) -> bool,
    ) -> Result<(), String> {
        if !self.files().iter().any(|f| f == file) {
            return Err(format!("{file} is not a cfg file of this server."));
        }
        if text.len() > MAX_FILE || text.contains('\0') {
            return Err("A cfg file is text of at most 256 KiB.".into());
        }
        if version(&self.read(Path::new(file))?) != base {
            return Err(
                "The file was changed after you opened it. Open it again to see how it is now."
                    .into(),
            );
        }
        let errors = self.check(text, known);
        if let Some(problem) = errors.iter().find(|p| p.error) {
            return Err(format!("Line {}: {}", problem.line, problem.text));
        }
        self.write(Path::new(file), text)
    }
}
fn quote_name(name: &str) -> Result<String, String> {
    let fine = !name.is_empty()
        && name
            .chars()
            .all(|c| c.is_alphanumeric() || "_-.[] ".contains(c));
    if fine {
        Ok(name.into())
    } else {
        Err(format!("{name} is not a resource name."))
    }
}
fn open_quote(line: &str) -> Option<char> {
    let (mut quote, mut in_word) = (None, false);
    let mut chars = line.chars().peekable();
    while let Some(c) = chars.next() {
        match quote {
            Some(q) if c == q => quote = None,
            Some(_) => {}
            None => match c {
                '"' | '\'' => (quote, in_word) = (Some(c), true),
                '#' if !in_word => return None,
                '/' if !in_word && chars.peek() == Some(&'/') => return None,
                c => in_word = !(c.is_whitespace() || c == ';'),
            },
        }
    }
    quote
}

#[cfg(test)]
mod tests {
    use super::*;

    struct Folder(PathBuf);
    impl Folder {
        fn new(cfg: &str) -> Self {
            let root =
                std::env::temp_dir().join(format!("sare-config-{}", sa_net::identity::nonce()));
            fs::create_dir_all(root.join("resources")).unwrap();
            fs::write(root.join("server.cfg"), cfg).unwrap();
            Self(root)
        }
        fn config(&self) -> Config {
            Config::new(&self.0.join("resources"), &[])
        }
        fn cfg(&self) -> String {
            fs::read_to_string(self.0.join("server.cfg")).unwrap()
        }
    }
    impl Drop for Folder {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }
    fn save(config: &Config, name: &str, value: &str) {
        let setting = find_setting(name).unwrap();
        let value = setting.check(value).unwrap();
        config.save_setting(setting, &value).unwrap();
    }

    #[test]
    fn a_setting_changes_only_its_own_line() {
        let folder = Folder::new(
            "# Mine\r\nsv_hostname \"Old # name\"  # shown to all\r\nsets tags \"a\"\r\nexec public.cfg\r\n",
        );
        fs::write(folder.0.join("public.cfg"), "set sv_maxclients 20\n").unwrap();
        let config = folder.config();
        assert_eq!(config.files(), ["server.cfg", "public.cfg"]);
        save(&config, "sv_hostname", "New name");
        save(&config, "tags", "rp, norsk");
        save(&config, "sv_whitelist", "on");
        assert_eq!(
            folder.cfg(),
            "# Mine\r\nsv_hostname \"New name\"  # shown to all\r\nsets tags \"rp, norsk\"\r\nexec public.cfg\r\nset sv_whitelist true\r\n"
        );
        // Changed where the server reads it last.
        save(&config, "sv_maxclients", "32");
        let public = fs::read_to_string(folder.0.join("public.cfg")).unwrap();
        assert_eq!(public, "set sv_maxclients 32\n");
        // The first backup is the file as it was.
        let mut backups: Vec<_> = fs::read_dir(config.backups()).unwrap().flatten().collect();
        assert_eq!(backups.len(), 4);
        backups.retain(|b| fs::read_to_string(b.path()).unwrap().contains("Old # name"));
        assert_eq!(backups.len(), 1);
    }
    #[test]
    fn values_are_checked() {
        let check = |name: &str, value: &str| find_setting(name).unwrap().check(value);
        assert!(check("sv_maxclients", "0").is_err());
        assert!(check("sv_maxclients", "129").is_err());
        assert!(check("sv_maxclients", "20; quit").is_err());
        assert!(check("sv_hostname", "a\" ; quit \"").is_err());
        assert!(check("sv_hostname", "a\nquit").is_err());
        assert!(check("sv_hostname", " ").is_err());
        assert!(check("sv_restartTimes", "25:00").is_err());
        assert_eq!(
            check("sv_restartTimes", "18.00 0:00").unwrap(),
            "00:00 18:00"
        );
        assert!(check("sv_timeZone", "Norway/Oslo").is_err());
        assert!(check("sv_movementChecks", "maybe").is_err());
        assert_eq!(check("sv_movementChecks", "Kick").unwrap(), "kick");
        for setting in SETTINGS {
            setting.check(setting.default).unwrap();
        }
    }
    #[test]
    fn the_startup_order_moves_lines_with_their_comments() {
        let folder = Folder::new(
            "ensure chat # talk\nsv_maxclients 20\nensure [system]\nensure bank\nstart jobs; ensure x\n",
        );
        let config = folder.config();
        let names =
            |c: &Config| -> Vec<String> { c.startup().into_iter().map(|i| i.name).collect() };
        assert_eq!(names(&config), ["chat", "[system]", "bank"]);
        let order = |list: &[&str]| -> Vec<String> { list.iter().map(|s| s.to_string()).collect() };
        config
            .save_startup(&order(&["bank", "chat", "taxi", "[system]", "shop"]))
            .unwrap();
        assert_eq!(
            folder.cfg(),
            "ensure bank\nsv_maxclients 20\nensure chat # talk\nensure taxi\nensure [system]\nensure shop\nstart jobs; ensure x\n"
        );
        config.save_startup(&order(&["chat"])).unwrap();
        assert_eq!(names(&config), ["chat"]);
        assert!(config.save_startup(&order(&["a; quit"])).is_err());
        assert!(config.save_startup(&order(&["a\nquit"])).is_err());
    }
    #[test]
    fn a_file_that_runs_twice_loses_one_line() {
        let folder = Folder::new("exec more.cfg\nexec ./more.cfg\nexec server.cfg\n");
        let more = folder.0.join("more.cfg");
        let staff = "add_principal identifier.license:ab group.admin\n";
        fs::write(&more, format!("{staff}ensure chat\nensure bank\n")).unwrap();
        let config = folder.config();
        let who = "identifier.license:ab";
        config
            .save_principal(who, "group.admin", "", false)
            .unwrap();
        let left = fs::read_to_string(&more).unwrap();
        assert_eq!(left, "ensure chat\nensure bank\n");
        config.save_startup(&["bank".into()]).unwrap();
        assert_eq!(fs::read_to_string(&more).unwrap(), "ensure bank\n");
    }
    #[test]
    fn staff_are_added_and_removed() {
        let folder = Folder::new("add_ace group.admin command allow\n");
        let config = folder.config();
        let who = "identifier.license:ab";
        config
            .save_principal(who, "group.admin", "Mia", true)
            .unwrap();
        config
            .save_principal(who, "group.admin", "Mia", true)
            .unwrap();
        assert_eq!(
            folder.cfg(),
            "add_ace group.admin command allow\nadd_principal identifier.license:ab group.admin # Mia\n"
        );
        config
            .save_principal(who, "group.admin", "", false)
            .unwrap();
        assert_eq!(folder.cfg(), "add_ace group.admin command allow\n");
    }
    #[test]
    fn files_with_errors_or_outside_the_folder_are_refused() {
        let folder = Folder::new("ensure chat\n");
        let config = folder.config();
        let known = |name: &str| name == "chat";
        let base = version(&folder.cfg());
        let save = |file: &str, text: &str, base: &str| config.save_file(file, text, base, known);
        let errors = |text: &str| -> Vec<(usize, bool)> {
            let problems = config.check(text, known);
            problems.iter().map(|p| (p.line, p.error)).collect()
        };
        assert_eq!(
            errors("ensure chat\n# it's fine\nmycommand 1 2"),
            [(3, false)]
        );
        assert_eq!(
            errors("ensure nope\nsv_maxclients 900"),
            [(1, false), (2, true)]
        );
        assert_eq!(errors("sv_hostname Pat's place"), [(1, true)]);
        assert_eq!(
            errors("add_ace group.admin command\nset a"),
            [(1, true), (2, true)]
        );
        assert_eq!(
            errors("endpoint_add_tcp 7777\nexec no.cfg"),
            [(1, true), (2, false)]
        );

        assert!(save("server.cfg", "sv_maxclients 900\n", &base).is_err());
        assert!(save("server.cfg", "ensure chat\n", "old").is_err());
        assert_eq!(folder.cfg(), "ensure chat\n");
        fs::write(folder.0.join("server.key"), "secret").unwrap();
        for file in ["server.key", "../x.cfg", "/etc/passwd", "resources"] {
            assert!(config.read(Path::new(file)).is_err(), "{file}");
            assert!(save(file, "", &base).is_err(), "{file}");
        }
        save("server.cfg", "ensure chat\nsv_maxclients 9\n", &base).unwrap();
        assert_eq!(folder.cfg(), "ensure chat\nsv_maxclients 9\n");
    }
    #[test]
    fn the_templates_have_no_errors() {
        let folder = Folder::new("");
        let templates = Path::new(env!("CARGO_MANIFEST_DIR")).join("../../../server-data");
        let mut files = vec![templates.join("server.cfg")];
        let more = fs::read_dir(templates.join("templates")).unwrap().flatten();
        files.extend(more.map(|f| f.path()));
        for file in files {
            let text = fs::read_to_string(&file).unwrap();
            let problems = folder.config().check(&text, |_| true);
            assert_eq!(problems, [], "{}", file.display());
        }
    }
}
