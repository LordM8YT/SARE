//! FiveM-style chat (T) and F8 console. Server scripts drive the chat with
//! the standard chat resource events; typed text goes back as
//! `_chat:messageEntered` and `/commands` as `__cfx_internal:commandFallback`.
use crate::ui_theme;
use egui::{Color32, RichText};
use serde_json::Value as Json;
use std::{collections::VecDeque, time::Instant};

const MAX_MESSAGES: usize = 100;
const MAX_LOG: usize = 400;
const FADE_AFTER: f32 = 12.0;

struct Message {
    color: Color32,
    author: String,
    text: String,
    at: Instant,
}
/// Something the runtime must do for text typed by the player.
#[derive(Debug, PartialEq)]
pub enum Submitted {
    Say(String),
    /// Without the leading slash.
    Command(String),
}
#[derive(Default)]
pub struct Chat {
    pub open: bool,
    pub console_open: bool,
    input: String,
    console_input: String,
    focus: bool,
    messages: VecDeque<Message>,
    log: VecDeque<String>,
    suggestions: Vec<(String, String)>,
    history: Vec<String>,
    history_index: Option<usize>,
    pub submitted: Vec<Submitted>,
    /// Players whose chat this player hides, by session ID (/block).
    pub blocked: std::collections::HashSet<u32>,
    /// Hide swear words in messages (Settings::chat_filter).
    pub filter: bool,
}

/// Swear words hidden by the chat filter, matched at the start of a word
/// (so "fucking" is hidden too) without regard to case.
const SWEAR_WORDS: &[&str] = &[
    "fuck", "shit", "cunt", "bitch", "bastard", "asshole", "pussy", "whore", "slut", "faen",
    "helvete", "jævl", "javl", "fitte", "kuk",
];
/// Replaces swear words with asterisks of the same length.
pub fn filter_words(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut word = String::new();
    let flush = |word: &mut String, out: &mut String| {
        let lower = word.to_lowercase();
        if SWEAR_WORDS.iter().any(|w| lower.starts_with(w)) {
            out.extend(std::iter::repeat_n('*', word.chars().count()));
        } else {
            out.push_str(word);
        }
        word.clear();
    };
    for c in text.chars() {
        if c.is_alphanumeric() {
            word.push(c);
        } else {
            flush(&mut word, &mut out);
            out.push(c);
        }
    }
    flush(&mut word, &mut out);
    out
}

fn color(value: &Json) -> Color32 {
    let channel = |i: usize| value.get(i).and_then(Json::as_u64).unwrap_or(255).min(255) as u8;
    if value.is_array() {
        Color32::from_rgb(channel(0), channel(1), channel(2))
    } else {
        Color32::WHITE
    }
}
fn text(value: &Json) -> String {
    let text = match value {
        Json::String(s) => s.clone(),
        Json::Null => String::new(),
        other => other.to_string(),
    };
    // FiveM colour codes (^0-^9) are not rendered; strip them.
    let mut out = String::with_capacity(text.len());
    let mut chars = text.chars().peekable();
    while let Some(c) = chars.next() {
        if c == '^'
            && chars
                .peek()
                .is_some_and(|n| n.is_ascii_digit() || *n == '*' || *n == '_' || *n == 'r')
        {
            chars.next();
        } else if !c.is_control() || c == '\n' {
            out.push(c);
        }
    }
    out.chars().take(512).collect()
}

impl Chat {
    pub fn with_filter(filter: bool) -> Self {
        Self {
            filter,
            ..Self::default()
        }
    }
    pub fn active(&self) -> bool {
        self.open || self.console_open
    }
    pub fn open_chat(&mut self) {
        self.open = true;
        self.focus = true;
        self.input.clear();
        self.history_index = None;
    }
    pub fn toggle_console(&mut self) {
        self.console_open = !self.console_open;
        self.focus = self.console_open;
    }
    pub fn close(&mut self) {
        self.open = false;
        self.console_open = false;
    }
    pub fn log(&mut self, line: impl Into<String>) {
        if self.log.len() >= MAX_LOG {
            self.log.pop_front();
        }
        self.log.push_back(line.into());
    }
    pub fn add_message(&mut self, author: &str, body: &str, color: Color32) {
        let filtered;
        let body = if self.filter {
            filtered = filter_words(body);
            filtered.as_str()
        } else {
            body
        };
        if self.messages.len() >= MAX_MESSAGES {
            self.messages.pop_front();
        }
        self.log(if author.is_empty() {
            body.to_string()
        } else {
            format!("{author}: {body}")
        });
        self.messages.push_back(Message {
            color,
            author: author.into(),
            text: body.into(),
            at: Instant::now(),
        });
    }
    pub fn clear(&mut self) {
        self.messages.clear();
    }

    /// Handle a server event for the chat resource; false if unrelated.
    pub fn handle_event(&mut self, name: &str, args: &[Json]) -> bool {
        let first = args.first().unwrap_or(&Json::Null);
        match name {
            "chat:addMessage" => {
                // The chat resources name the sending player; a blocked
                // player's messages never show.
                let sender = first["sender"].as_u64().and_then(|s| u32::try_from(s).ok());
                if sender.is_some_and(|s| self.blocked.contains(&s)) {
                    return true;
                }
                let (colour, parts) = if first.is_object() {
                    let parts: Vec<String> = first["args"]
                        .as_array()
                        .map(|a| a.iter().map(text).collect())
                        .unwrap_or_default();
                    (color(&first["color"]), parts)
                } else {
                    (Color32::WHITE, vec![text(first)])
                };
                if let Some(template) = first["template"].as_str() {
                    self.add_message("", &from_template(template, &parts), colour);
                    return true;
                }
                match parts.as_slice() {
                    [] => {}
                    [only] => self.add_message("", only, colour),
                    [author, rest @ ..] => self.add_message(author, &rest.join(" "), colour),
                }
            }
            // Legacy: TriggerClientEvent('chatMessage', id, author, {r,g,b}, text)
            "chatMessage" => {
                let body = args.get(2).map(text).unwrap_or_default();
                self.add_message(
                    &text(first),
                    &body,
                    color(args.get(1).unwrap_or(&Json::Null)),
                );
            }
            "chat:clear" => self.clear(),
            "chat:addSuggestion" => {
                let help = args.get(1).map(text).unwrap_or_default();
                self.add_suggestion(text(first), help);
            }
            "chat:addSuggestions" => {
                for entry in first.as_array().into_iter().flatten() {
                    self.add_suggestion(text(&entry["name"]), text(&entry["help"]));
                }
            }
            "chat:removeSuggestion" => {
                let name = text(first);
                self.suggestions.retain(|(n, _)| *n != name);
            }
            _ => return false,
        }
        true
    }
    fn add_suggestion(&mut self, name: String, help: String) {
        let name = if name.starts_with('/') {
            name
        } else {
            format!("/{name}")
        };
        if self.suggestions.len() < 256 {
            self.suggestions.retain(|(n, _)| *n != name);
            self.suggestions.push((name, help));
            self.suggestions.sort();
        }
    }
    pub fn reset_server_state(&mut self) {
        self.suggestions.clear();
    }

    fn submit(&mut self, line: String) {
        let line = line.trim().to_string();
        if line.is_empty() {
            return;
        }
        if self.history.last() != Some(&line) {
            self.history.push(line.clone());
            if self.history.len() > 50 {
                self.history.remove(0);
            }
        }
        self.submitted.push(match line.strip_prefix('/') {
            Some(command) => Submitted::Command(command.to_string()),
            None => Submitted::Say(line),
        });
    }
    fn recall(&mut self, ctx: &egui::Context, console: bool) {
        let (up, down) = ctx.input(|i| {
            (
                i.key_pressed(egui::Key::ArrowUp),
                i.key_pressed(egui::Key::ArrowDown),
            )
        });
        if self.history.is_empty() || !(up || down) {
            return;
        }
        let last = self.history.len() - 1;
        self.history_index = Some(match (self.history_index, up) {
            (None, true) => last,
            (Some(i), true) => i.saturating_sub(1),
            (Some(i), false) => (i + 1).min(last),
            (None, false) => return,
        });
        let entry = self.history[self.history_index.unwrap()].clone();
        if console {
            self.console_input = entry;
        } else {
            self.input = entry;
        }
    }

    pub fn draw(&mut self, ctx: &egui::Context, scale: f32) {
        let now = Instant::now();
        let screen = ctx.content_rect();
        let font = egui::FontId::proportional(15.0 * scale);
        egui::Area::new("chat".into())
            .anchor(egui::Align2::LEFT_TOP, [28.0, 60.0 * scale])
            .interactable(self.open)
            .show(ctx, |ui| {
                let width = (520.0 * scale).min(screen.width() * 0.48);
                ui.set_max_width(width);
                ui.spacing_mut().item_spacing.y = 4.0;
                let visible: Vec<&Message> = self
                    .messages
                    .iter()
                    .rev()
                    .take(10)
                    .filter(|m| {
                        self.open || now.duration_since(m.at).as_secs_f32() < FADE_AFTER + 1.0
                    })
                    .collect();
                for message in visible.into_iter().rev() {
                    let age = now.duration_since(message.at).as_secs_f32();
                    let alpha = if self.open {
                        1.0
                    } else {
                        (FADE_AFTER + 1.0 - age).clamp(0.0, 1.0)
                    };
                    let fade = |c: Color32| c.gamma_multiply(alpha);
                    egui::Frame::new()
                        .fill(ui_theme::glass().gamma_multiply(alpha))
                        .inner_margin(egui::Margin::symmetric(10, 4))
                        .corner_radius(8)
                        .show(ui, |ui| {
                            ui.horizontal_wrapped(|ui| {
                                ui.spacing_mut().item_spacing.x = 5.0;
                                ui.spacing_mut().interact_size.y = 0.0;
                                if !message.author.is_empty() {
                                    ui.label(
                                        RichText::new(&message.author)
                                            .font(ui_theme::semibold(15.0 * scale))
                                            .color(fade(message.color)),
                                    );
                                }
                                ui.label(
                                    RichText::new(&message.text)
                                        .font(font.clone())
                                        .color(fade(ui_theme::TEXT)),
                                );
                            });
                        });
                }
                if self.open {
                    ui.add_space(4.0);
                    let enter = ctx.input(|i| i.key_pressed(egui::Key::Enter));
                    let response = ui.add(
                        egui::TextEdit::singleline(&mut self.input)
                            .font(font.clone())
                            .desired_width(width)
                            .margin(egui::Margin::symmetric(12, 9))
                            .background_color(ui_theme::glass())
                            .char_limit(256)
                            .hint_text(
                                RichText::new("Say something, or /command").font(font.clone()),
                            ),
                    );
                    if self.focus || !response.has_focus() {
                        response.request_focus();
                        self.focus = false;
                    }
                    self.recall(ctx, false);
                    if self.input.starts_with('/') {
                        let typed = self
                            .input
                            .split_whitespace()
                            .next()
                            .unwrap_or("")
                            .to_ascii_lowercase();
                        for (name, help) in self
                            .suggestions
                            .iter()
                            .filter(|(n, _)| n.starts_with(&typed))
                            .take(6)
                        {
                            egui::Frame::new()
                                .fill(ui_theme::glass())
                                .inner_margin(egui::Margin::symmetric(10, 4))
                                .corner_radius(8)
                                .show(ui, |ui| {
                                    ui.horizontal(|ui| {
                                        ui.spacing_mut().interact_size.y = 0.0;
                                        let name = RichText::new(name);
                                        ui.label(name.font(ui_theme::semibold(14.0 * scale)));
                                        let help = RichText::new(help).size(14.0 * scale);
                                        ui.label(help.color(ui_theme::MUTED));
                                    });
                                });
                        }
                    }
                    if enter {
                        let line = std::mem::take(&mut self.input);
                        self.submit(line);
                        self.open = false;
                    }
                }
            });
        if self.console_open {
            let height = screen.height() * 0.42;
            egui::Area::new("f8-console".into())
                .anchor(egui::Align2::LEFT_TOP, [0.0, 0.0])
                .order(egui::Order::Foreground)
                .show(ctx, |ui| {
                  egui::Frame::new().fill(ui_theme::glass()).inner_margin(10).show(ui, |ui| {
                    ui.set_width(screen.width() - 20.0);
                    ui.set_height(height);
                    ui.label(RichText::new("Console (F8): connect <ip:port>, disconnect, quit, clear or a server command").color(ui_theme::MUTED));
                    let height = ui.available_height() - 34.0;
                    egui::ScrollArea::vertical()
                        .max_height(height)
                        .stick_to_bottom(true)
                        .auto_shrink(false)
                        .show(ui, |ui| {
                            for line in &self.log {
                                ui.monospace(line);
                            }
                        });
                    let enter = ctx.input(|i| i.key_pressed(egui::Key::Enter));
                    let response = ui.add(
                        egui::TextEdit::singleline(&mut self.console_input)
                            .font(egui::TextStyle::Monospace)
                            .desired_width(f32::INFINITY),
                    );
                    if self.focus || !response.has_focus() {
                        response.request_focus();
                        self.focus = false;
                    }
                    self.recall(ctx, true);
                    if enter {
                        let line = std::mem::take(&mut self.console_input);
                        self.log(format!("> {line}"));
                        // The console runs commands without a slash, like FiveM.
                        let line = line.trim().trim_start_matches('/').to_string();
                        if line == "clear" {
                            self.log.clear();
                        } else if !line.is_empty() {
                            self.submit(format!("/{line}"));
                        }
                    }
                  });
                });
        }
    }
}

/// The words of a chat `template`: its HTML left out, `<br>` a new line and
/// `{0}`, `{1}`, ... the message's args.
fn from_template(template: &str, args: &[String]) -> String {
    let mut out = String::new();
    let mut rest = template;
    while let Some(at) = rest.find(['<', '{']) {
        out.push_str(&rest[..at]);
        let close = if rest[at..].starts_with('<') {
            '>'
        } else {
            '}'
        };
        let Some(len) = rest[at..].find(close) else {
            rest = &rest[at..];
            break;
        };
        let inner = &rest[at + 1..at + len];
        if close == '}' {
            match inner.parse::<usize>() {
                Ok(i) => out.push_str(args.get(i).map_or("", String::as_str)),
                Err(_) => out.push_str(&rest[at..=at + len]),
            }
        } else if inner
            .trim_end_matches(['/', ' '])
            .eq_ignore_ascii_case("br")
        {
            out.push('\n');
        }
        rest = &rest[at + len + 1..];
    }
    out.push_str(rest);
    let lines = out.lines().map(str::trim).filter(|l| !l.is_empty());
    lines.collect::<Vec<_>>().join("\n")
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn chat_resource_events_and_submissions() {
        let mut chat = Chat::default();
        assert!(chat.handle_event(
            "chat:addMessage",
            &[serde_json::json!({"color":[255,0,0],"args":["^1Bob","hi ^2there"]})]
        ));
        assert_eq!(chat.messages[0].author, "Bob");
        assert_eq!(chat.messages[0].text, "hi there");
        assert_eq!(chat.messages[0].color, Color32::from_rgb(255, 0, 0));
        assert!(chat.handle_event(
            "chatMessage",
            &[
                "SYSTEM".into(),
                serde_json::json!([0, 255, 0]),
                "restart".into()
            ]
        ));
        assert_eq!(chat.messages[1].text, "restart");
        chat.handle_event(
            "chat:addSuggestions",
            &[serde_json::json!([{"name":"/respawn","help":""},{"name":"ping","help":"pong"}])],
        );
        assert_eq!(chat.suggestions.len(), 2);
        assert!(chat.suggestions.iter().any(|(n, _)| n == "/ping"));
        chat.handle_event("chat:clear", &[]);
        assert!(chat.messages.is_empty());
        assert!(!chat.handle_event("other:event", &[]));
        let template = "<div class=\"m\"><b>{0}:</b><br><br> Engine: {1} <br/>{name} {9}</div>";
        chat.handle_event(
            "chat:addMessage",
            &[serde_json::json!({"template":template,"args":["Status","<5> {0}"]})],
        );
        assert_eq!(chat.messages[0].text, "Status:\nEngine: <5> {0}\n{name}");
        // A blocked player's messages are dropped; others still show.
        chat.blocked.insert(7);
        let before = chat.messages.len();
        chat.handle_event(
            "chat:addMessage",
            &[serde_json::json!({"sender":7,"args":["Troll","spam"]})],
        );
        assert_eq!(chat.messages.len(), before);
        chat.handle_event(
            "chat:addMessage",
            &[serde_json::json!({"sender":8,"args":["Friend","hei"]})],
        );
        assert_eq!(chat.messages.len(), before + 1);
        chat.filter = true;
        chat.handle_event(
            "chat:addMessage",
            &[serde_json::json!({"args":["Bob","What the FUCKING hell, Scunthorpe"]})],
        );
        assert_eq!(
            chat.messages.back().unwrap().text,
            "What the ******* hell, Scunthorpe"
        );
        assert_eq!(
            filter_words("faen, dette er jævlig bra"),
            "****, dette er ****** bra"
        );
        chat.submit("hello".into());
        chat.submit("/respawn now".into());
        assert_eq!(
            chat.submitted,
            [
                Submitted::Say("hello".into()),
                Submitted::Command("respawn now".into())
            ]
        );
    }
}
