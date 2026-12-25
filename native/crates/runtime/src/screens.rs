//! Video screens in the world: a surface whose material is called
//! `VIDEO_SCREEN` shows a YouTube video or a Twitch channel.
//!
//! The picture comes from the services' own players, running in a separate
//! hidden program (Electron, see `screens/player.js`) that the game starts
//! when a player picks a video. It is downloaded the first time, so nobody
//! else has to carry a browser. The rest of the game still opens no web pages.
use crate::{mipmaps, ui_theme, State};
use anyhow::{bail, ensure, Context, Result};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::{
    io::{Read, Write},
    net::{Ipv4Addr, TcpListener, TcpStream},
    path::{Path, PathBuf},
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering},
        mpsc, Arc, Mutex,
    },
    time::{Duration, Instant},
};

/// How close a player must be to choose what a screen shows, in metres.
const REACH: f32 = 18.0;
/// The sound is full this close to the screen and gone at `SILENT`.
const LOUD: f32 = 10.0;
const SILENT: f32 = 60.0;
/// Farther away than this the video is paused.
const PAUSE: f32 = 90.0;

const ELECTRON: &str = "45.8.2";
const PLAYER: &str = include_str!("screens/player.js");
/// The download for this computer: name and SHA-256.
const DOWNLOAD: Option<(&str, &str)> = if cfg!(all(
    windows,
    any(target_arch = "x86_64", target_arch = "aarch64")
)) {
    Some((
        "win32-x64",
        "995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3",
    ))
} else if cfg!(all(target_os = "macos", target_arch = "aarch64")) {
    Some((
        "darwin-arm64",
        "4b70082b29acbb746d1a0d4f20290ca7f988f2c07a29a2082b2b3b88bac79b1e",
    ))
} else if cfg!(all(target_os = "macos", target_arch = "x86_64")) {
    Some((
        "darwin-x64",
        "5f24b6b10fdc4c40ca1ff4927cc4f7f29a3743f63230a4970d10c282f5b8ab2f",
    ))
} else if cfg!(all(target_os = "linux", target_arch = "x86_64")) {
    Some((
        "linux-x64",
        "fac4e412c83c71d4fe78c098aba46486db84e76e7511bce28dfe914ee2c737a3",
    ))
} else {
    None
};
/// No Electron download is near this big.
const MAX_DOWNLOAD: u64 = 400 << 20;

/// What a screen shows. Only the parts of a link that name the video are
/// kept; the player builds the address itself.
#[derive(Clone, Debug, PartialEq)]
pub(crate) struct Video {
    service: &'static str,
    id: String,
    /// Seconds into the video.
    start: u32,
}
impl Video {
    /// Reads a link to a YouTube video, a Twitch channel or a Twitch video.
    pub fn from_link(link: &str) -> Option<Self> {
        let link = link.trim();
        let rest = link
            .strip_prefix("https://")
            .or_else(|| link.strip_prefix("http://"))
            .unwrap_or(link);
        let rest = rest.split('#').next()?;
        let (address, query) = rest.split_once('?').unwrap_or((rest, ""));
        let mut parts = address.split('/').filter(|part| !part.is_empty());
        let host = parts.next()?.to_ascii_lowercase();
        let host = host
            .strip_prefix("www.")
            .or_else(|| host.strip_prefix("m."))
            .unwrap_or(&host);
        let first = parts.next().unwrap_or("");
        let second = parts.next().unwrap_or("");
        let value = |name: &str| {
            query
                .split('&')
                .filter_map(|pair| pair.split_once('='))
                .find(|(key, _)| *key == name)
                .map(|(_, value)| value)
        };
        let (service, id) = match host {
            "youtu.be" => ("youtube", first),
            "youtube.com" | "music.youtube.com" | "youtube-nocookie.com" => match first {
                "watch" => ("youtube", value("v")?),
                "live" | "shorts" | "embed" => ("youtube", second),
                _ => return None,
            },
            "twitch.tv" if first == "videos" => ("twitch_video", second),
            "twitch.tv" if second.is_empty() => ("twitch", first),
            _ => return None,
        };
        let word = |c: char| c.is_ascii_alphanumeric() || c == '_';
        let good = match service {
            "youtube" => id.len() == 11 && id.chars().all(|c| word(c) || c == '-'),
            "twitch" => (3..=25).contains(&id.len()) && id.chars().all(word),
            _ => (1..=12).contains(&id.len()) && id.chars().all(|c| c.is_ascii_digit()),
        };
        good.then(|| Self {
            service,
            id: id.to_owned(),
            start: value("t").or(value("start")).map_or(0, seconds),
        })
    }
}
/// `90`, `90s` or `1h2m3s` as seconds.
fn seconds(text: &str) -> u32 {
    let (mut total, mut number) = (0u32, 0u32);
    for c in text.chars() {
        let unit = match c {
            '0'..='9' => {
                number = number.saturating_mul(10).saturating_add(c as u32 - 48);
                continue;
            }
            'h' => 3600,
            'm' => 60,
            's' => 1,
            _ => return 0,
        };
        total = total.saturating_add(number.saturating_mul(unit));
        number = 0;
    }
    total.saturating_add(number)
}

struct Frame {
    width: u32,
    height: u32,
    /// Blue first; the shader swaps it.
    pixels: Vec<u8>,
}

/// The running video player. Dropping it stops it.
struct Player {
    child: Child,
    orders: mpsc::Sender<String>,
    /// The newest picture, until the game takes it.
    frame: Arc<Mutex<Option<Frame>>>,
    closed: Arc<AtomicBool>,
}
impl Player {
    fn start(program: &Path, app: &Path) -> Result<Self> {
        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0))?;
        // Only the player we start knows this, so no other program on the
        // computer can take its place.
        let token = sa_client::random_hex()?;
        let mut child = Command::new(program)
            .arg(app)
            .env(
                "SARE_SCREEN_PORT",
                listener.local_addr()?.port().to_string(),
            )
            .env("SARE_SCREEN_TOKEN", &token)
            .env_remove("ELECTRON_RUN_AS_NODE")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .spawn()
            .with_context(|| format!("starting {}", program.display()))?;
        let (orders, inbox) = mpsc::channel::<String>();
        let frame = Arc::new(Mutex::new(None));
        let closed = Arc::new(AtomicBool::new(false));
        let (latest, ended) = (frame.clone(), closed.clone());
        let thread = std::thread::Builder::new()
            .name("video screen".into())
            .spawn(move || {
                if let Err(error) = receive(&listener, &token, inbox, &latest) {
                    crate::runtime_log::line(format!("Video player stopped: {error:#}"));
                }
                ended.store(true, Ordering::Release);
            });
        if let Err(error) = thread {
            let _ = child.kill();
            let _ = child.wait();
            return Err(error.into());
        }
        Ok(Self {
            child,
            orders,
            frame,
            closed,
        })
    }
    fn order(&self, order: serde_json::Value) {
        let _ = self.orders.send(format!("{order}\n"));
    }
}
impl Drop for Player {
    fn drop(&mut self) {
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// Waits for the player to connect, then passes orders to it and keeps its
/// newest picture until it closes.
fn receive(
    listener: &TcpListener,
    token: &str,
    inbox: mpsc::Receiver<String>,
    latest: &Mutex<Option<Frame>>,
) -> Result<()> {
    let mut stream = connected(listener, token)?;
    let mut writer = stream.try_clone()?;
    std::thread::Builder::new()
        .name("video screen orders".into())
        .spawn(move || {
            for order in inbox {
                if writer.write_all(order.as_bytes()).is_err() {
                    break;
                }
            }
            // The game let go of the player: closing makes it quit.
            let _ = writer.shutdown(std::net::Shutdown::Both);
        })?;
    loop {
        let mut head = [0; 8];
        stream.read_exact(&mut head)?;
        let width = u32::from_le_bytes([head[0], head[1], head[2], head[3]]);
        let height = u32::from_le_bytes([head[4], head[5], head[6], head[7]]);
        ensure!(
            (1..=1920).contains(&width) && (1..=1080).contains(&height),
            "a {width} x {height} picture"
        );
        let mut pixels = vec![0; (width * height * 4) as usize];
        stream.read_exact(&mut pixels)?;
        *latest.lock().unwrap() = Some(Frame {
            width,
            height,
            pixels,
        });
    }
}
fn connected(listener: &TcpListener, token: &str) -> Result<TcpStream> {
    listener.set_nonblocking(true)?;
    let until = Instant::now() + Duration::from_secs(30);
    while Instant::now() < until {
        match listener.accept() {
            Ok((mut stream, _)) => {
                stream.set_nonblocking(false)?;
                stream.set_read_timeout(Some(Duration::from_secs(2)))?;
                let mut said = vec![0; token.len()];
                if stream.read_exact(&mut said).is_ok() && said == token.as_bytes() {
                    stream.set_read_timeout(None)?;
                    return Ok(stream);
                }
            }
            Err(error) if error.kind() == std::io::ErrorKind::WouldBlock => {
                std::thread::sleep(Duration::from_millis(20));
            }
            Err(error) => return Err(error.into()),
        }
    }
    bail!("it did not answer in 30 seconds")
}

/// Where the player's files are kept, one folder per version.
fn folder() -> PathBuf {
    sa_client::config_dir().join(format!("video-player/{ELECTRON}"))
}
/// The player program, when it is installed. `SARE_SCREEN_PLAYER` names
/// another one, for development.
fn installed() -> Option<PathBuf> {
    if let Some(program) = std::env::var_os("SARE_SCREEN_PLAYER") {
        return Some(program.into());
    }
    let program = folder().join(if cfg!(windows) {
        "electron.exe"
    } else if cfg!(target_os = "macos") {
        "Electron.app/Contents/MacOS/Electron"
    } else {
        "electron"
    });
    program.is_file().then_some(program)
}
/// Writes the page's script beside the player and starts it.
fn start() -> Result<Player> {
    let program = installed().context("the video player is not installed")?;
    let app = sa_client::config_dir().join("video-player/app");
    std::fs::create_dir_all(&app)?;
    std::fs::write(app.join("main.js"), PLAYER)?;
    std::fs::write(
        app.join("package.json"),
        r#"{"name":"sare-video-player","version":"1.0.0","main":"main.js"}"#,
    )?;
    Player::start(&program, &app)
}
/// Downloads Electron from its GitHub release, checks it and unpacks it.
fn download(done: &AtomicU64) -> Result<()> {
    let (system, sha256) = DOWNLOAD.context("there is no video player for this computer")?;
    let target = folder();
    let parent = target.parent().context("no folder")?.to_owned();
    std::fs::create_dir_all(&parent)?;
    let url = format!(
        "https://github.com/electron/electron/releases/download/v{ELECTRON}/electron-v{ELECTRON}-{system}.zip"
    );
    let archive = parent.join("download.zip");
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .https_only(true)
        .timeout_connect(Some(Duration::from_secs(20)))
        .timeout_global(Some(Duration::from_secs(1800)))
        .build()
        .into();
    let mut body = agent
        .get(&url)
        .call()?
        .into_body()
        .into_reader()
        .take(MAX_DOWNLOAD);
    let mut file = std::fs::File::create(&archive)?;
    let mut hash = Sha256::new();
    let mut part = vec![0; 256 << 10];
    loop {
        let read = body.read(&mut part)?;
        if read == 0 {
            break;
        }
        hash.update(&part[..read]);
        file.write_all(&part[..read])?;
        done.fetch_add(read as u64, Ordering::Relaxed);
    }
    drop(file);
    let hash: String = hash.finalize().iter().map(|b| format!("{b:02x}")).collect();
    ensure!(hash == sha256, "the file is not the one SARE expects");
    let partial = parent.join("unpacking");
    let _ = std::fs::remove_dir_all(&partial);
    zip::ZipArchive::new(std::fs::File::open(&archive)?)?.extract(&partial)?;
    let _ = std::fs::remove_file(&archive);
    let _ = std::fs::remove_dir_all(&target);
    std::fs::rename(&partial, &target)?;
    Ok(())
}

/// A download that is running: bytes so far, and how it ended.
struct Installing {
    done: Arc<AtomicU64>,
    result: mpsc::Receiver<Result<()>>,
}
struct Live {
    texture: wgpu::Texture,
    group: wgpu::BindGroup,
}
/// A screen near the player.
struct Near {
    key: String,
    distance: f32,
}

#[derive(Default)]
pub(crate) struct Screens {
    player: Option<Player>,
    /// The screen that plays, by its texture key. One at a time.
    playing: Option<String>,
    live: Option<Live>,
    near: Option<Near>,
    /// The link being typed, while the dialog is open.
    dialog: Option<String>,
    focus: bool,
    installing: Option<Installing>,
    error: Option<String>,
    /// What to play on the first screen that loads (`--video`).
    first: Option<Video>,
    sent: Option<(u32, bool)>,
}
impl Screens {
    /// The picture to draw on the surface with this texture key.
    pub fn picture(&self, key: &str) -> Option<&wgpu::BindGroup> {
        (self.playing.as_deref() == Some(key))
            .then_some(self.live.as_ref())
            .flatten()
            .map(|live| &live.group)
    }
    pub fn play_first(&mut self, link: &str) {
        self.first = Video::from_link(link);
        if self.first.is_none() {
            eprintln!("--video: not a YouTube or Twitch link");
        }
    }
    /// A video was asked for but has no picture yet.
    pub fn starting(&self) -> bool {
        self.first.is_some() || self.player.is_some() && self.live.is_none()
    }
    pub fn dialog_open(&self) -> bool {
        self.dialog.is_some()
    }
    pub fn close_dialog(&mut self) {
        self.dialog = None;
    }
    fn stop(&mut self) {
        self.player = None;
        self.playing = None;
        self.live = None;
        self.sent = None;
    }
    fn play(&mut self, key: String, video: &Video) -> Result<()> {
        self.stop();
        let player = start()?;
        player.order(json!({ "play": {
            "service": video.service, "id": video.id, "start": video.start,
        } }));
        self.player = Some(player);
        self.playing = Some(key);
        Ok(())
    }
    /// Where a link or button press in the dialog leads.
    fn submit(&mut self, link: &str) {
        self.error = None;
        let Some(key) = self.near.as_ref().map(|near| near.key.clone()) else {
            return;
        };
        let Some(video) = Video::from_link(link) else {
            self.error = Some("Paste a link to a YouTube video or a Twitch channel.".into());
            return;
        };
        match self.play(key, &video) {
            Ok(()) => self.dialog = None,
            Err(error) => {
                crate::runtime_log::line(format!("Video player FAILED: {error:#}"));
                self.error = Some(format!("The video player did not start: {error}"));
            }
        }
    }
    fn install(&mut self) {
        self.error = None;
        let done = Arc::new(AtomicU64::new(0));
        let (tell, result) = mpsc::channel();
        let count = done.clone();
        std::thread::spawn(move || {
            let _ = tell.send(download(&count));
        });
        self.installing = Some(Installing { done, result });
    }
}

impl State {
    /// Follows the screens round the player: which is near, how loud the
    /// video is, and its newest picture.
    pub(crate) fn update_screens(&mut self) {
        let ear = self.position;
        let mut near: Option<Near> = None;
        // A screen that is not loaded is too far away to see.
        let mut playing = f32::MAX;
        for batch in self.drawn_everywhere() {
            if !batch
                .texture_key
                .starts_with(sa_scene::gltf_model::SCREEN_KEY)
            {
                continue;
            }
            let Some(distance) = batch.bounds.map(|b| b.distance(ear)) else {
                continue;
            };
            if self.screens.playing.as_ref() == Some(&batch.texture_key) {
                playing = playing.min(distance);
            }
            if near.as_ref().is_none_or(|n| distance < n.distance) {
                near = Some(Near {
                    key: batch.texture_key.clone(),
                    distance,
                });
            }
        }
        let volume = self.menu.settings.master_volume * self.menu.settings.effects_volume;
        let screens = &mut self.screens;
        if let Some((near, video)) = near.as_ref().zip(screens.first.take_if(|_| near.is_some())) {
            if let Err(error) = screens.play(near.key.clone(), &video) {
                crate::runtime_log::line(format!("Video player FAILED: {error:#}"));
            }
        }
        screens.near = near.filter(|n| n.distance <= REACH);
        if screens.near.is_none() {
            screens.dialog = None;
        }
        if let Some(installing) = &screens.installing {
            match installing.result.try_recv() {
                Err(mpsc::TryRecvError::Empty) => {}
                Ok(Ok(())) => screens.installing = None,
                Ok(Err(error)) => {
                    crate::runtime_log::line(format!("Video player download FAILED: {error:#}"));
                    screens.error = Some(format!("The download failed: {error}"));
                    screens.installing = None;
                }
                Err(mpsc::TryRecvError::Disconnected) => {
                    screens.error = Some("The download failed.".into());
                    screens.installing = None;
                }
            }
        }
        let Some(player) = &screens.player else {
            return;
        };
        if player.closed.load(Ordering::Acquire) {
            screens.stop();
            return;
        }
        let heard = volume
            * (1.0 - (playing - LOUD) / (SILENT - LOUD))
                .clamp(0.0, 1.0)
                .powi(2);
        let orders = ((heard * 50.0).round() as u32, playing > PAUSE);
        if screens.sent != Some(orders) {
            screens.sent = Some(orders);
            player.order(json!({ "volume": orders.0 as f32 / 50.0, "paused": orders.1 }));
        }
        let Some(frame) = player.frame.lock().unwrap().take() else {
            return;
        };
        let size = wgpu::Extent3d {
            width: frame.width,
            height: frame.height,
            depth_or_array_layers: 1,
        };
        let live = match screens
            .live
            .take()
            .filter(|live| live.texture.size() == size)
        {
            Some(live) => live,
            None => {
                let texture =
                    mipmaps::texture(&self.device, "video screen", frame.width, frame.height);
                let group = self.device.create_bind_group(&wgpu::BindGroupDescriptor {
                    label: Some("video screen"),
                    layout: &self.image_layout,
                    entries: &[
                        wgpu::BindGroupEntry {
                            binding: 0,
                            resource: wgpu::BindingResource::TextureView(
                                &texture.create_view(&Default::default()),
                            ),
                        },
                        wgpu::BindGroupEntry {
                            binding: 1,
                            resource: wgpu::BindingResource::Sampler(&self.sampler),
                        },
                    ],
                });
                Live { texture, group }
            }
        };
        self.queue.write_texture(
            live.texture.as_image_copy(),
            &frame.pixels,
            wgpu::TexelCopyBufferLayout {
                offset: 0,
                bytes_per_row: Some(frame.width * 4),
                rows_per_image: Some(frame.height),
            },
            size,
        );
        self.mipmaps
            .generate(&self.device, &self.queue, &live.texture);
        screens.live = Some(live);
    }

    /// E at a screen: choose what it shows.
    pub(crate) fn interact_screen(&mut self) -> bool {
        if !self.walking || self.driving || self.screens.near.is_none() {
            return false;
        }
        self.screens.dialog = Some(String::new());
        self.screens.focus = true;
        self.screens.error = None;
        self.keys.clear();
        self.capture(false);
        true
    }

    /// The hint by a screen and the dialog to choose a video.
    pub(crate) fn screens_ui(&mut self, ctx: &egui::Context, scale: f32) {
        use crate::menu::look;
        if self.menu.page.is_some() {
            return;
        }
        let ready = self.walking && !self.driving;
        let screens = &mut self.screens;
        let Some(link) = &mut screens.dialog else {
            if screens.near.is_some() && ready {
                egui::Area::new("screen-hint".into())
                    .anchor(egui::Align2::CENTER_BOTTOM, [0.0, -120.0 * scale])
                    .interactable(false)
                    .show(ctx, |ui| {
                        look::glass(scale).show(ui, |ui| {
                            ui.horizontal(|ui| {
                                look::key(ui, "E", scale);
                                ui.label(
                                    egui::RichText::new("Choose a video")
                                        .size(15.0 * scale)
                                        .color(ui_theme::TEXT),
                                );
                            });
                        });
                    });
            }
            return;
        };
        let (mut submit, mut stop, mut cancel, mut install) = (false, false, false, false);
        egui::Area::new("screen-dialog".into())
            .anchor(egui::Align2::CENTER_CENTER, [0.0, 0.0])
            .show(ctx, |ui| {
                look::glass(scale).show(ui, |ui| {
                    ui.set_width(440.0 * scale);
                    let text = |text: String| {
                        egui::RichText::new(text)
                            .size(13.5 * scale)
                            .color(ui_theme::TEXT)
                    };
                    ui.label(
                        egui::RichText::new("Video screen")
                            .font(ui_theme::display(20.0 * scale))
                            .color(ui_theme::TEXT),
                    );
                    ui.add_space(4.0 * scale);
                    if let Some(installing) = &screens.installing {
                        let mb = installing.done.load(Ordering::Relaxed) >> 20;
                        ui.label(text(format!("Downloading the video player: {mb} MB")));
                        ctx.request_repaint_after(Duration::from_millis(200));
                    } else if installed().is_none() {
                        ui.label(text(
                            "Screens need a video player (Electron, about 120 MB). It is \
                             downloaded once from GitHub and only opens YouTube and Twitch."
                                .into(),
                        ));
                        ui.add_space(6.0 * scale);
                        install = look::button(ui, "Download", true, false, scale).clicked();
                    } else {
                        ui.label(text("YouTube or Twitch link".into()));
                        let field = ui.add(
                            egui::TextEdit::singleline(link)
                                .hint_text("https://www.youtube.com/watch?v=…")
                                .char_limit(300)
                                .desired_width(f32::INFINITY),
                        );
                        if std::mem::take(&mut screens.focus) {
                            field.request_focus();
                        }
                        submit = field.lost_focus()
                            && ui.input(|input| input.key_pressed(egui::Key::Enter));
                        ui.add_space(6.0 * scale);
                        ui.horizontal(|ui| {
                            submit |= look::button(ui, "Play", true, false, scale).clicked();
                            if screens.playing.is_some() {
                                stop =
                                    look::button(ui, "Stop video", false, false, scale).clicked();
                            }
                            cancel = look::button(ui, "Cancel", false, false, scale).clicked();
                        });
                    }
                    if let Some(error) = &screens.error {
                        ui.add_space(4.0 * scale);
                        ui.label(text(error.clone()));
                    }
                });
            });
        if submit {
            let link = link.clone();
            screens.submit(&link);
        } else if stop {
            screens.stop();
            screens.dialog = None;
        } else if cancel {
            screens.dialog = None;
        } else if install {
            screens.install();
        }
        if screens.dialog.is_none() {
            self.capture(true);
        }
    }

    /// Every batch a screen can be part of, seen or not.
    fn drawn_everywhere(&self) -> impl Iterator<Item = &crate::GpuBatch> {
        self.batches.iter().chain(
            self.build
                .iter()
                .flat_map(|build| build.gpu.objects.values().flat_map(|o| &o.batches)),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn links_give_the_video_and_nothing_else() {
        let video = |service, id: &str, start| {
            Some(Video {
                service,
                id: id.into(),
                start,
            })
        };
        for (link, expected) in [
            (
                "https://www.youtube.com/watch?v=A32FYuuD7RU&list=x&t=1m5s",
                video("youtube", "A32FYuuD7RU", 65),
            ),
            (
                " youtu.be/A32FYuuD7RU?t=90 ",
                video("youtube", "A32FYuuD7RU", 90),
            ),
            (
                "https://m.youtube.com/shorts/A32FYuuD7RU",
                video("youtube", "A32FYuuD7RU", 0),
            ),
            (
                "https://www.twitch.tv/some_channel",
                video("twitch", "some_channel", 0),
            ),
            (
                "https://twitch.tv/videos/123456",
                video("twitch_video", "123456", 0),
            ),
            ("https://evil.example/watch?v=A32FYuuD7RU", None),
            ("https://youtube.com.evil.example/watch?v=A32FYuuD7RU", None),
            (
                "https://www.youtube.com@evil.example/watch?v=A32FYuuD7RU",
                None,
            ),
            ("https://www.youtube.com/watch?v=A32FYuuD7R%22", None),
            ("https://www.youtube.com/redirect?q=evil", None),
            ("https://www.twitch.tv/a&parent=x", None),
            ("file:///etc/passwd", None),
            ("", None),
        ] {
            assert_eq!(Video::from_link(link), expected, "{link}");
        }
    }

    #[test]
    fn only_the_player_we_started_may_connect() {
        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        let guest = std::thread::spawn(move || {
            let mut wrong = TcpStream::connect((Ipv4Addr::LOCALHOST, port)).unwrap();
            wrong.write_all(b"wrong").unwrap();
            let mut right = TcpStream::connect((Ipv4Addr::LOCALHOST, port)).unwrap();
            right.write_all(b"right").unwrap();
            right.write_all(&[2, 0, 0, 0, 1, 0, 0, 0]).unwrap();
            right.write_all(&[7; 8]).unwrap();
        });
        let latest = Mutex::new(None);
        let (_keep, inbox) = mpsc::channel();
        // Ends with an error when the player closes.
        assert!(receive(&listener, "right", inbox, &latest).is_err());
        guest.join().unwrap();
        let frame = latest.lock().unwrap().take().unwrap();
        assert_eq!((frame.width, frame.height), (2, 1));
        assert_eq!(frame.pixels, [7; 8]);
    }
}
