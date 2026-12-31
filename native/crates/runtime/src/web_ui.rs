//! The pages (`ui_page`, FiveM's NUI) of a server's resources, drawn over the
//! game. A browser of its own (`browser.rs`, `web_ui/web.js`) runs them and
//! sends pictures of what changed; the game sends it the mouse, the keyboard
//! and the scripts' messages. The first time, the player is asked whether to
//! download the browser. Without it everything else on the server still works.
use crate::{
    browser::{available, installed, Browser, Installing},
    ui_theme, State,
};
use anyhow::{ensure, Result};
use sa_lua::web::{Focus, Order, Page};
use serde_json::{json, Value as Json};
use std::{
    collections::VecDeque,
    io::Read,
    net::TcpStream,
    path::PathBuf,
    sync::mpsc,
    time::{Duration, Instant},
};
use winit::{
    event::{ElementState, MouseButton, MouseScrollDelta, WindowEvent},
    keyboard::{Key, KeyCode, ModifiersState, NamedKey, PhysicalKey},
};

const WEB: &str = include_str!("web_ui/web.js");
const PRELOAD: &str = include_str!("web_ui/preload.js");
/// The largest picture of the pages, in pixels; larger windows stretch it.
const LARGEST: [f32; 2] = [2560.0, 1440.0];
const FPS: u32 = 60;
/// Messages kept for a page that has not opened yet.
const MAX_WAITING: usize = 1000;
/// Files no server has asked for in this long are deleted.
const KEEP: Duration = Duration::from_secs(30 * 24 * 3600);
/// Holding Esc this long takes the mouse back from any page.
const LET_GO: Duration = Duration::from_millis(1500);

/// What the browser sends.
enum Said {
    Picture(Patch),
    Call {
        id: u64,
        resource: String,
        name: String,
        body: String,
    },
    Log(String),
}
/// A part of the picture that changed.
struct Patch {
    /// The whole picture.
    size: [u32; 2],
    at: [u32; 2],
    area: [u32; 2],
    /// Blue first, colours already multiplied by how solid they are.
    pixels: Vec<u8>,
}
fn read(stream: &mut TcpStream) -> Result<Option<Said>> {
    let (mut kind, mut head) = ([0], [0; 6]);
    stream.read_exact(&mut kind)?;
    let mut number = || -> Result<u32> {
        let mut bytes = [0; 4];
        stream.read_exact(&mut bytes)?;
        Ok(u32::from_le_bytes(bytes))
    };
    if kind == [1] {
        for n in &mut head {
            *n = number()?;
        }
        let [width, height, x, y, across, down] = head;
        ensure!(
            (1..=4096).contains(&width)
                && (1..=4096).contains(&height)
                && across > 0
                && down > 0
                && x.checked_add(across).is_some_and(|right| right <= width)
                && y.checked_add(down).is_some_and(|bottom| bottom <= height),
            "a picture of {head:?}"
        );
        let mut pixels = vec![0; (across * down * 4) as usize];
        stream.read_exact(&mut pixels)?;
        return Ok(Some(Said::Picture(Patch {
            size: [width, height],
            at: [x, y],
            area: [across, down],
            pixels,
        })));
    }
    let length = number()?;
    // A page's request is at most 1 MB; JSON can make it six times longer.
    ensure!(length <= 8 << 20, "a message of {length} bytes");
    let mut text = vec![0; length as usize];
    stream.read_exact(&mut text)?;
    let message: Json = serde_json::from_slice(&text)?;
    if let Some(line) = message["log"].as_str() {
        return Ok(Some(Said::Log(line.chars().take(500).collect())));
    }
    let call = &message["call"];
    let text = |key: &str| call[key].as_str().map(str::to_owned);
    Ok(call["id"].as_u64().and_then(|id| {
        Some(Said::Call {
            id,
            resource: text("resource")?,
            name: text("name")?,
            body: text("body")?,
        })
    }))
}

/// A page the server announced.
struct Shown {
    page: Page,
    /// Messages until the browser has it; `None` from then on.
    waiting: Option<Vec<Json>>,
}
struct Picture {
    texture: wgpu::Texture,
    id: egui::TextureId,
}

/// Whether a page took a key or click.
#[derive(Clone, Copy, PartialEq)]
pub(crate) enum Heard {
    No,
    ByPage,
    /// `SetNuiFocusKeepInput`: the game plays on, without its menu keys.
    ByBoth,
}

#[derive(Default)]
pub(crate) struct WebUi {
    pages: Vec<Shown>,
    browser: Option<(Browser, mpsc::Receiver<Said>)>,
    picture: Option<Picture>,
    /// Orders that wait for the browser's next turn.
    replies: VecDeque<Json>,
    /// The part being downloaded from the server.
    fetching: Option<String>,
    installing: Option<Installing>,
    /// The player said no, or it did not work: not again on this server.
    refused: bool,
    asking: bool,
    error: Option<String>,
    focus: Option<String>,
    size: [u32; 2],
    muted: Option<bool>,
    pointer: [f32; 2],
    /// Where a script wants the cursor, 0-1, once there is one.
    pub cursor_to: Option<[f32; 2]>,
    modifiers: ModifiersState,
    escape: Option<Instant>,
}

fn cached(sha256: &str) -> PathBuf {
    sa_client::config_dir().join("web-cache").join(sha256)
}
fn hash(bytes: &[u8]) -> String {
    use sha2::{Digest, Sha256};
    let hash = Sha256::digest(bytes);
    hash.iter().map(|b| format!("{b:02x}")).collect()
}
/// Whether the part is on this computer, unchanged. Marks it as used.
fn have(sha256: &str) -> bool {
    let path = cached(sha256);
    let good = std::fs::read(&path).is_ok_and(|bytes| hash(&bytes) == sha256);
    if good {
        if let Ok(file) = std::fs::File::options().append(true).open(&path) {
            let _ = file.set_modified(std::time::SystemTime::now());
        }
    }
    good
}
fn store(sha256: &str, bytes: &[u8]) -> std::io::Result<()> {
    let path = cached(sha256);
    let folder = path.parent().expect("a folder");
    std::fs::create_dir_all(folder)?;
    for entry in std::fs::read_dir(folder)?.flatten() {
        let age = entry.metadata().and_then(|m| m.modified());
        if age.is_ok_and(|at| at.elapsed().is_ok_and(|age| age > KEEP)) {
            let _ = std::fs::remove_file(entry.path());
        }
    }
    let partial = path.with_extension("partial");
    std::fs::write(&partial, bytes)?;
    std::fs::rename(partial, path)
}

impl WebUi {
    /// What a script or the server asked of the pages.
    pub fn order(&mut self, order: Order) {
        match order {
            Order::Open(page) => {
                self.close(&page.resource);
                self.pages.push(Shown {
                    page,
                    waiting: Some(Vec::new()),
                });
            }
            Order::Close(resource) => self.close(&resource),
            Order::Message { resource, json } => {
                let Some(shown) = self.pages.iter_mut().find(|p| p.page.resource == resource)
                else {
                    return;
                };
                let Ok(data) = serde_json::from_str::<Json>(&json) else {
                    return;
                };
                match &mut shown.waiting {
                    Some(waiting) if waiting.len() < MAX_WAITING => waiting.push(data),
                    Some(_) => {}
                    None => self.replies.push_back(message(&resource, data)),
                }
            }
            Order::Reply { id, json } => {
                self.replies
                    .push_back(json!({ "reply": { "id": id, "json": json } }));
            }
        }
    }
    fn close(&mut self, resource: &str) {
        let before = self.pages.len();
        self.pages.retain(|p| p.page.resource != resource);
        if self.pages.len() != before {
            self.replies.push_back(json!({ "close": resource }));
            // The server may no longer have a file of a page that is gone.
            let parts = |p: &Shown| {
                p.page
                    .parts
                    .iter()
                    .any(|x| Some(x) == self.fetching.as_ref())
            };
            if !self.pages.iter().any(parts) {
                self.fetching = None;
            }
        }
    }
    /// The next file to ask the server for, one at a time so that scripts do
    /// not have to wait for all of them.
    pub fn wanted_part(&mut self) -> Option<String> {
        if self.fetching.is_some() || self.refused || installed().is_none() {
            return None;
        }
        let waiting = self.pages.iter().filter(|p| p.waiting.is_some());
        let part = waiting
            .flat_map(|p| &p.page.parts)
            .find(|part| !cached(part).is_file())?;
        self.fetching = Some(part.clone());
        self.fetching.clone()
    }
    /// A download from the server; false when it is not one of a page's.
    pub fn received(&mut self, sha256: &str, bytes: &[u8]) -> bool {
        if self.fetching.as_deref() != Some(sha256) {
            return false;
        }
        self.fetching = None;
        if let Err(error) = store(sha256, bytes) {
            self.fail(&format!("Web pages could not be saved: {error}"));
        }
        true
    }
    fn fail(&mut self, why: &str) {
        crate::runtime_log::line(why);
        self.error = Some(why.into());
        self.refused = true;
        self.browser = None;
    }
    /// The page that has the keyboard, when it is really there to use it.
    fn focused<'a>(&self, focus: &'a Focus) -> Option<&'a str> {
        let resource = focus.page()?;
        let open = |p: &Shown| p.page.resource == resource && p.waiting.is_none();
        (self.browser.is_some() && self.picture.is_some() && self.pages.iter().any(open))
            .then_some(resource)
    }
    pub fn wants_cursor(&self, focus: &Focus) -> bool {
        self.asking || self.focused(focus).is_some() && focus.cursor()
    }
    fn start(&mut self, size: [u32; 2], scale: f32) -> Result<()> {
        let (tell, inbox) = mpsc::sync_channel(8);
        let settings = json!({ "width": size[0], "height": size[1], "scale": scale, "fps": FPS });
        let files = [("main.js", WEB), ("preload.js", PRELOAD)];
        let browser = Browser::start("Web pages", "web", &files, Some(&settings), move |stream| {
            if let Some(said) = read(stream)? {
                tell.send(said)?;
            }
            Ok(())
        })?;
        self.browser = Some((browser, inbox));
        self.size = size;
        Ok(())
    }
}
fn message(resource: &str, data: Json) -> Json {
    json!({ "message": { "resource": resource, "data": data } })
}

/// Electron's name for a key, by what is printed on it.
fn key_code(physical: PhysicalKey, key: &Key) -> Option<String> {
    if let PhysicalKey::Code(code) = physical {
        let digits = [
            KeyCode::Digit0,
            KeyCode::Digit1,
            KeyCode::Digit2,
            KeyCode::Digit3,
            KeyCode::Digit4,
            KeyCode::Digit5,
            KeyCode::Digit6,
            KeyCode::Digit7,
            KeyCode::Digit8,
            KeyCode::Digit9,
        ];
        if let Some(digit) = digits.iter().position(|d| *d == code) {
            return Some(digit.to_string());
        }
    }
    let name = match key {
        Key::Character(text) => {
            let mut letters = text.chars();
            let letter = letters.next().filter(char::is_ascii_graphic)?;
            return letters
                .next()
                .is_none()
                .then(|| letter.to_uppercase().to_string());
        }
        Key::Named(named) => match named {
            NamedKey::Escape => "Escape",
            NamedKey::Enter => "Enter",
            NamedKey::Backspace => "Backspace",
            NamedKey::Delete => "Delete",
            NamedKey::Insert => "Insert",
            NamedKey::Tab => "Tab",
            NamedKey::Space => "Space",
            NamedKey::ArrowUp => "Up",
            NamedKey::ArrowDown => "Down",
            NamedKey::ArrowLeft => "Left",
            NamedKey::ArrowRight => "Right",
            NamedKey::Home => "Home",
            NamedKey::End => "End",
            NamedKey::PageUp => "PageUp",
            NamedKey::PageDown => "PageDown",
            NamedKey::Shift => "Shift",
            NamedKey::Control => "Control",
            NamedKey::Alt => "Alt",
            NamedKey::F1 => "F1",
            NamedKey::F2 => "F2",
            NamedKey::F3 => "F3",
            NamedKey::F4 => "F4",
            NamedKey::F5 => "F5",
            NamedKey::F6 => "F6",
            NamedKey::F7 => "F7",
            NamedKey::F9 => "F9",
            NamedKey::F10 => "F10",
            NamedKey::F11 => "F11",
            NamedKey::F12 => "F12",
            _ => return None,
        },
        _ => return None,
    };
    Some(name.into())
}
/// What the key types. Ctrl with Alt is AltGr, which types; Ctrl alone is a
/// shortcut.
fn typed(text: &str, modifiers: ModifiersState) -> Option<String> {
    if modifiers.control_key() && !modifiers.alt_key() || modifiers.super_key() {
        return None;
    }
    let text: String = text
        .chars()
        .filter(|c| *c == '\r' || !c.is_control())
        .collect();
    (!text.is_empty()).then_some(text)
}

impl State {
    /// How many points wide and high the pages are, and how many pixels the
    /// browser draws for each point.
    fn web_size(&self) -> ([u32; 2], f32) {
        let scale = self.window.scale_factor() as f32;
        let window = [self.size.width.max(1), self.size.height.max(1)].map(|n| n as f32);
        // From the whole display, so that it does not change with the window.
        let display = self.window.current_monitor().map(|m| m.size());
        let display = display.map_or(window, |s| [s.width as f32, s.height as f32]);
        let fits = |i: usize| LARGEST[i] / display[i].max(window[i]);
        let points = window.map(|n| (n / scale).round().max(1.0) as u32);
        (points, scale * fits(0).min(fits(1)).min(1.0))
    }
    /// Keeps the browser and the server's pages in step.
    pub(crate) fn update_web_ui(&mut self) {
        if let Some(result) = (self.web.installing.as_ref()).and_then(Installing::finished) {
            self.web.installing = None;
            if let Err(error) = result {
                self.web.error = Some(error);
                self.web.asking = true;
            }
        }
        if self.web.pages.is_empty() && self.web.browser.is_none() {
            self.web.asking = false;
            self.web.replies.clear();
            return;
        }
        if installed().is_none() {
            if !self.web.refused && self.web.installing.is_none() && !self.web.asking {
                self.web.asking = available();
                self.web.refused = !available();
            }
            return;
        }
        if self.web.refused {
            return;
        }
        let (size, scale) = self.web_size();
        // Pages whose files are all here can open.
        for i in 0..self.web.pages.len() {
            let shown = &self.web.pages[i];
            let parts = &shown.page.parts;
            if shown.waiting.is_none() || !parts.iter().all(|p| cached(p).is_file()) {
                continue;
            }
            if let Some(bad) = parts.iter().find(|part| !have(part)) {
                // Changed on disk: get it again.
                if let Err(error) = std::fs::remove_file(cached(bad)) {
                    let why = format!("A web page's file is damaged: {error}");
                    return self.web.fail(&why);
                }
                continue;
            }
            if self.web.browser.is_none() {
                if let Err(error) = self.web.start(size, scale) {
                    return self
                        .web
                        .fail(&format!("The browser did not start: {error:#}"));
                }
            }
            let shown = &mut self.web.pages[i];
            let paths: Vec<PathBuf> = shown.page.parts.iter().map(|p| cached(p)).collect();
            let resource = shown.page.resource.clone();
            let open = json!({ "open": {
                "resource": resource, "page": shown.page.page, "parts": paths,
            } });
            let waiting = shown.waiting.take().unwrap_or_default();
            self.web.replies.push_back(open);
            let waiting = waiting.into_iter().map(|data| message(&resource, data));
            self.web.replies.extend(waiting);
        }
        let Some((browser, inbox)) = &self.web.browser else {
            return;
        };
        if browser.closed() {
            // Its pages have lost what they knew, so starting it again would
            // only show them empty.
            self.web.picture = None;
            self.chat
                .log("The browser for this server's screens stopped. Reconnect to get them back.");
            return self.web.fail("The browser for web pages stopped");
        }
        let (mut patches, mut calls) = (Vec::new(), Vec::new());
        while let Ok(said) = inbox.try_recv() {
            match said {
                Said::Picture(patch) => patches.push(patch),
                Said::Log(line) => self.chat.log(line),
                call => calls.push(call),
            }
        }
        if !patches.is_empty() {
            // The browser waits with the next picture until this one is shown.
            browser.order(json!({ "shown": true }));
        }
        for order in std::mem::take(&mut self.web.replies) {
            browser.order(order);
        }
        if self.web.size != size {
            self.web.size = size;
            browser.order(json!({ "size": { "width": size[0], "height": size[1] } }));
        }
        let settings = &self.menu.settings;
        let muted = settings.master_volume * settings.effects_volume <= 0.0;
        if self.web.muted != Some(muted) {
            self.web.muted = Some(muted);
            browser.order(json!({ "muted": muted }));
        }
        let focus = self.scripts.web_focus();
        let focused = self.web.focused(&focus).map(str::to_owned);
        if self.web.focus != focused {
            browser.order(json!({ "focus": focused }));
            self.web.focus = focused;
        }
        for call in calls {
            if let Said::Call {
                id,
                resource,
                name,
                body,
            } = call
            {
                // An empty body is nil to scripts, as in FiveM: ox_lib's Cancel.
                let data = serde_json::from_str(&body).unwrap_or_default();
                self.scripts.web_call(&resource, &name, &data, id);
            }
        }
        for patch in patches {
            self.show_web_patch(&patch);
        }
        if self.web.escape.is_some_and(|at| at.elapsed() > LET_GO) {
            self.web.escape = None;
            self.scripts.drop_web_focus();
            self.menu.open(crate::menu::Page::Pause);
            self.keys.clear();
            self.capture(false);
        }
    }
    fn show_web_patch(&mut self, patch: &Patch) {
        let [width, height] = patch.size;
        let fits = |p: &Picture| (p.texture.width(), p.texture.height()) == (width, height);
        if !self.web.picture.as_ref().is_some_and(fits) {
            self.forget_web_picture();
            let texture = self.device.create_texture(&wgpu::TextureDescriptor {
                label: Some("web pages"),
                size: wgpu::Extent3d {
                    width,
                    height,
                    depth_or_array_layers: 1,
                },
                mip_level_count: 1,
                sample_count: 1,
                dimension: wgpu::TextureDimension::D2,
                // Colours as they are: egui blends them like its own.
                format: wgpu::TextureFormat::Bgra8Unorm,
                usage: wgpu::TextureUsages::TEXTURE_BINDING | wgpu::TextureUsages::COPY_DST,
                view_formats: &[],
            });
            let view = texture.create_view(&Default::default());
            let renderer = self.web_renderer.as_mut().unwrap_or(&mut self.gui_renderer);
            let id =
                renderer.register_native_texture(&self.device, &view, wgpu::FilterMode::Linear);
            self.web.picture = Some(Picture { texture, id });
        }
        let Some(picture) = &self.web.picture else {
            return;
        };
        self.queue.write_texture(
            wgpu::TexelCopyTextureInfo {
                texture: &picture.texture,
                mip_level: 0,
                origin: wgpu::Origin3d {
                    x: patch.at[0],
                    y: patch.at[1],
                    z: 0,
                },
                aspect: wgpu::TextureAspect::All,
            },
            &patch.pixels,
            wgpu::TexelCopyBufferLayout {
                offset: 0,
                bytes_per_row: Some(patch.area[0] * 4),
                rows_per_image: Some(patch.area[1]),
            },
            wgpu::Extent3d {
                width: patch.area[0],
                height: patch.area[1],
                depth_or_array_layers: 1,
            },
        );
    }
    /// Which of the shapes is the pages' picture, when it has a renderer of
    /// its own.
    pub(crate) fn web_layer(&self, jobs: &[egui::ClippedPrimitive]) -> Option<usize> {
        let id = self
            .web
            .picture
            .as_ref()
            .filter(|_| self.web_renderer.is_some())?
            .id;
        jobs.iter().position(|job| {
            matches!(&job.primitive, egui::epaint::Primitive::Mesh(mesh) if mesh.texture_id == id)
        })
    }
    fn forget_web_picture(&mut self) {
        if let Some(old) = self.web.picture.take() {
            let renderer = self.web_renderer.as_mut().unwrap_or(&mut self.gui_renderer);
            renderer.free_texture(&old.id);
        }
    }
    /// The player left the server.
    pub(crate) fn stop_web_ui(&mut self) {
        self.forget_web_picture();
        // A download that is under way is of use on the next server too.
        let installing = self.web.installing.take();
        self.web = WebUi {
            installing,
            ..Default::default()
        };
    }

    /// Sends the mouse and keyboard to the page that has them.
    pub(crate) fn web_input(&mut self, event: &WindowEvent) -> Heard {
        match event {
            WindowEvent::ModifiersChanged(now) => self.web.modifiers = now.state(),
            WindowEvent::CursorMoved { position, .. } => {
                let scale = self.window.scale_factor();
                self.web.pointer = [(position.x / scale) as f32, (position.y / scale) as f32];
            }
            WindowEvent::KeyboardInput { event, .. }
                if event.state == ElementState::Released
                    && event.physical_key == PhysicalKey::Code(KeyCode::Escape) =>
            {
                self.web.escape = None;
            }
            _ => {}
        }
        let focus = self.scripts.web_focus();
        if self.web.focused(&focus).is_none()
            || self.menu.page.is_some()
            || self.chat.active()
            || self.screens.dialog_open()
            || self.scripts.ui().wants_cursor()
        {
            return Heard::No;
        }
        let Some((browser, _)) = &self.web.browser else {
            return Heard::No;
        };
        let [x, y] = self.web.pointer;
        match event {
            WindowEvent::CursorMoved { .. } if focus.cursor() => {
                browser.order(json!({ "mouse": { "type": "move", "x": x, "y": y } }));
                Heard::ByPage
            }
            WindowEvent::MouseInput { button, state, .. } if focus.cursor() => {
                let button = match button {
                    MouseButton::Left => "left",
                    MouseButton::Right => "right",
                    MouseButton::Middle => "middle",
                    _ => return Heard::ByPage,
                };
                let kind = if state.is_pressed() { "down" } else { "up" };
                browser.order(json!({ "mouse": {
                    "type": kind, "x": x, "y": y, "button": button,
                } }));
                Heard::ByPage
            }
            WindowEvent::MouseWheel { delta, .. } if focus.cursor() => {
                let wheel = match delta {
                    // As far as a browser scrolls for one notch.
                    MouseScrollDelta::LineDelta(x, y) => [x * 100.0, y * 100.0],
                    MouseScrollDelta::PixelDelta(p) => [p.x as f32, p.y as f32],
                };
                browser.order(json!({ "mouse": {
                    "type": "wheel", "x": x, "y": y, "wheel": wheel,
                } }));
                Heard::ByPage
            }
            // F8 stays the game's own console.
            WindowEvent::KeyboardInput { event, .. }
                if event.physical_key != PhysicalKey::Code(KeyCode::F8) =>
            {
                let down = event.state.is_pressed();
                if down && !event.repeat && event.physical_key == PhysicalKey::Code(KeyCode::Escape)
                {
                    self.web.escape = Some(Instant::now());
                }
                let modifiers = self.web.modifiers;
                let held = [
                    (modifiers.shift_key(), "shift"),
                    (modifiers.control_key(), "control"),
                    (modifiers.alt_key(), "alt"),
                    (modifiers.super_key(), "meta"),
                    (event.repeat, "isAutoRepeat"),
                ];
                let held: Vec<&str> = held.iter().filter(|h| h.0).map(|h| h.1).collect();
                let text = event.text.as_ref().and_then(|t| typed(t, modifiers));
                browser.order(json!({ "key": {
                    "down": down,
                    "code": key_code(event.physical_key, &event.logical_key),
                    "text": text,
                    "modifiers": held,
                } }));
                if focus.keep_input {
                    Heard::ByBoth
                } else {
                    Heard::ByPage
                }
            }
            _ => Heard::No,
        }
    }

    /// The pages' picture, under SARE's own menus, and the question about the
    /// browser.
    pub(crate) fn web_ui(&mut self, ctx: &egui::Context, scale: f32) {
        use crate::menu::look;
        if self.menu.page.is_some() {
            return;
        }
        let screen = ctx.content_rect();
        let web = &mut self.web;
        if let Some(picture) = web.picture.as_ref().filter(|_| !web.pages.is_empty()) {
            egui::Area::new("web-pages".into())
                .fixed_pos(screen.min)
                .interactable(false)
                .show(ctx, |ui| {
                    let whole = egui::Rect::from_min_max(egui::Pos2::ZERO, egui::pos2(1.0, 1.0));
                    ui.painter().with_clip_rect(screen).image(
                        picture.id,
                        screen,
                        whole,
                        egui::Color32::WHITE,
                    );
                });
        }
        let text = |text: &str| {
            egui::RichText::new(text)
                .size(13.5 * scale)
                .color(ui_theme::TEXT)
        };
        let status = if let Some(installing) = &web.installing {
            Some(format!(
                "Getting the browser for this server's screens: {} MB",
                installing.megabytes()
            ))
        } else if web.escape.is_some_and(|at| at.elapsed() > LET_GO / 4) {
            Some("Keep holding Esc to leave this screen".to_string())
        } else {
            let getting = web.fetching.is_some();
            getting.then(|| "Getting this server's screens...".to_string())
        };
        if let Some(status) = status {
            egui::Area::new("web-status".into())
                .order(egui::Order::Foreground)
                .anchor(egui::Align2::CENTER_TOP, [0.0, 24.0 * scale])
                .interactable(false)
                .show(ctx, |ui| {
                    look::glass(scale).show(ui, |ui| ui.label(text(&status)));
                });
        }
        if !web.asking || self.chat.active() {
            return;
        }
        let (mut yes, mut no) = (false, false);
        egui::Area::new("web-dialog".into())
            .order(egui::Order::Foreground)
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .show(ctx, |ui| {
                look::glass(scale).show(ui, |ui| {
                    ui.set_width(440.0 * scale);
                    ui.label(
                        egui::RichText::new("This server has its own screens")
                            .font(ui_theme::display(20.0 * scale))
                            .color(ui_theme::TEXT),
                    );
                    ui.add_space(4.0 * scale);
                    ui.label(text(
                        "Its menus, phone or inventory are web pages. To see them, SARE needs a \
                         small browser (Electron, about 120 MB). It is downloaded once from \
                         GitHub. The pages cannot reach your files.",
                    ));
                    if let Some(error) = &web.error {
                        ui.add_space(4.0 * scale);
                        ui.label(text(error));
                    }
                    ui.add_space(8.0 * scale);
                    ui.horizontal(|ui| {
                        yes = look::button(ui, "Download", true, false, scale).clicked();
                        no = look::button(ui, "Not now", false, false, scale).clicked();
                    });
                });
            });
        if yes {
            web.installing = Some(Installing::start());
            web.error = None;
        }
        web.refused |= no;
        web.asking = !(yes || no);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    #[test]
    fn the_browser_sends_pictures_and_requests() {
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let mut browser = TcpStream::connect(listener.local_addr().unwrap()).unwrap();
        let mut stream = listener.accept().unwrap().0;
        let picture = |numbers: [u32; 6]| {
            let mut bytes = vec![1];
            bytes.extend(numbers.iter().flat_map(|n| n.to_le_bytes()));
            bytes
        };
        browser.write_all(&picture([8, 4, 6, 3, 2, 1])).unwrap();
        browser.write_all(&[9; 8]).unwrap();
        let call = r#"{"call":{"id":3,"resource":"phone","name":"close","body":"{}"}}"#;
        browser.write_all(&[2, call.len() as u8, 0, 0, 0]).unwrap();
        browser.write_all(call.as_bytes()).unwrap();
        // Outside the picture.
        browser.write_all(&picture([8, 4, 7, 3, 2, 1])).unwrap();
        let Ok(Some(Said::Picture(patch))) = read(&mut stream) else {
            panic!("no picture");
        };
        assert_eq!((patch.at, patch.area), ([6, 3], [2, 1]));
        assert_eq!(patch.pixels, [9; 8]);
        assert!(matches!(
            read(&mut stream),
            Ok(Some(Said::Call { id: 3, name, .. })) if name == "close"
        ));
        assert!(read(&mut stream).is_err());
    }

    #[test]
    fn keys_are_named_for_the_browser() {
        let letter = |c: &str| Key::Character(c.into());
        let code = |key, k: &Key| key_code(PhysicalKey::Code(key), k);
        assert_eq!(code(KeyCode::KeyA, &letter("a")).as_deref(), Some("A"));
        assert_eq!(code(KeyCode::Digit2, &letter("\"")).as_deref(), Some("2"));
        assert_eq!(code(KeyCode::Semicolon, &letter("ø")), None);
        let escape = Key::Named(NamedKey::Escape);
        assert_eq!(code(KeyCode::Escape, &escape).as_deref(), Some("Escape"));
        let (ctrl, alt) = (ModifiersState::CONTROL, ModifiersState::ALT);
        assert_eq!(typed("v", ctrl), None);
        assert_eq!(typed("@", ctrl | alt).as_deref(), Some("@"));
        assert_eq!(typed("ø", ModifiersState::empty()).as_deref(), Some("ø"));
        assert_eq!(typed("\u{8}", ModifiersState::empty()), None);
    }

    #[test]
    fn messages_wait_for_their_page() {
        let mut web = WebUi::default();
        let say = |json: &str| Order::Message {
            resource: "phone".into(),
            json: json.into(),
        };
        web.order(say("1"));
        web.order(Order::Open(Page {
            resource: "phone".into(),
            page: "index.html".into(),
            parts: vec!["a".repeat(64)],
        }));
        web.order(say("2"));
        assert_eq!(web.pages[0].waiting, Some(vec![json!(2)]));
        assert!(web.replies.is_empty());
        web.pages[0].waiting = None;
        web.order(say("3"));
        assert_eq!(web.replies, [message("phone", json!(3))]);
        web.fetching = Some("a".repeat(64));
        web.order(Order::Close("phone".into()));
        assert_eq!(web.fetching, None);
        assert_eq!(web.replies[1], json!({ "close": "phone" }));
    }
}
