//! Video screens in the world: a surface whose material is called
//! `VIDEO_SCREEN` shows a YouTube video or a Twitch channel.
//!
//! The picture comes from the services' own players, running in a separate
//! hidden program (Electron, see `screens/player.js`) that the game starts
//! when a player picks a video. It is downloaded the first time, so nobody
//! else has to carry a browser. The rest of the game still opens no web pages.
//!
//! A screen can also play a song from the world's own `music` folder, with
//! lights that follow it (`music.rs`) and a video of the world's own.
//!
//! In a session everyone sees the same: the host keeps the list of what is on
//! (`sa_net::screens`) and each game plays the nearest screen on it.
use crate::{
    mipmaps,
    music::{self, Song},
    ui_theme, State,
};
use anyhow::{bail, ensure, Context, Result};
use glam::Vec3;
use sa_net::screens::{self as rules, Answer, Video};
use serde_json::{json, Value as Json};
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
const REACH: f32 = 24.0;
/// The sound is full this close to the screen and gone at `SILENT`.
const LOUD: f32 = 10.0;
const SILENT: f32 = 60.0;
/// Farther away than this the video is paused.
const PAUSE: f32 = 90.0;
/// The concert view ends this far from the screen.
const CONCERT: f32 = 45.0;
/// A player who hosts, on their own board: no guest has this number.
const HOST: u32 = u32::MAX;
/// How long to wait before a player that stopped by itself starts again.
const RETRY: Duration = Duration::from_secs(30);
/// How long the host may take to answer a request.
const ANSWER: Duration = Duration::from_secs(5);

const ELECTRON: &str = "45.8.2";
const PLAYER: &str = include_str!("screens/player.js");
const PRELOAD: &str = include_str!("screens/preload.js");
const VISUALS: &str = include_str!("screens/visuals.html");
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

struct Frame {
    width: u32,
    height: u32,
    /// Blue first; the shader swaps it.
    pixels: Vec<u8>,
}

/// Whether a texture key belongs to a video screen.
pub(crate) fn is_screen(key: &str) -> bool {
    key.starts_with(sa_scene::gltf_model::SCREEN_KEY)
}

/// The flat surface of a screen, as seen by someone in front of it.
#[derive(Clone, Copy, Debug)]
struct Surface {
    centre: Vec3,
    /// Towards the viewer, level with the ground.
    normal: Vec3,
    width: f32,
    height: f32,
}
impl Surface {
    /// The surface nearest `viewer` in a batch's triangles (nine numbers a
    /// vertex, its place first). Screens that lie down have none.
    fn nearest(vertices: &[f32], viewer: Vec3) -> Option<Self> {
        let points: Vec<Vec3> = vertices
            .as_chunks::<9>()
            .0
            .iter()
            .map(|v| Vec3::new(v[0], v[1], v[2]))
            .collect();
        let plane = |t: &[Vec3]| (t[1] - t[0]).cross(t[2] - t[0]).normalize_or_zero();
        let middle = |t: &[Vec3]| (t[0] + t[1] + t[2]) / 3.0;
        let first = points.as_chunks::<3>().0.iter().min_by(|a, b| {
            let far = |t: &[Vec3; 3]| middle(t).distance_squared(viewer);
            far(a).total_cmp(&far(b))
        })?;
        let normal = plane(first);
        let level = Vec3::new(normal.x, 0.0, normal.z);
        if level.length() < 0.5 {
            return None;
        }
        let side = if (viewer - first[0]).dot(level) < 0.0 {
            -1.0
        } else {
            1.0
        };
        let level = level.normalize() * side;
        let right = Vec3::Y.cross(level);
        let (mut low, mut high) = (Vec3::splat(f32::MAX), Vec3::splat(f32::MIN));
        for t in points.as_chunks::<3>().0 {
            if plane(t).dot(normal).abs() < 0.99 || (t[0] - first[0]).dot(normal).abs() > 0.2 {
                continue;
            }
            for p in t {
                let p = Vec3::new(p.dot(right), p.y, p.dot(level));
                low = low.min(p);
                high = high.max(p);
            }
        }
        let (size, at) = (high - low, (low + high) * 0.5);
        (size.x > 0.1 && size.y > 0.1).then(|| Self {
            centre: right * at.x + Vec3::Y * at.y + level * at.z,
            normal: level,
            width: size.x,
            height: size.y,
        })
    }
    /// A camera behind someone standing at `feet`, looking at the screen over
    /// their head: where it is, what it looks at and how many metres it shows
    /// from top to bottom there. The screen fills most of the picture; the
    /// crowd in front of it stands along the bottom.
    fn concert(&self, feet: Vec3, aspect: f32, widest: f32) -> (Vec3, Vec3, f32) {
        const BEHIND: f32 = 6.0;
        const HEAD: f32 = 1.9;
        let shown = (self.height / 0.74).max(self.width / (0.94 * aspect));
        let across = Vec3::Y.cross(self.normal);
        let from = feet - self.centre;
        let least = shown * 0.5 / (widest.to_radians() * 0.5).tan();
        let away = (from.dot(self.normal) + BEHIND).max(least);
        let bottom = self.centre.y - self.height * 0.5;
        // Heads reach the lower edge of the screen, no higher.
        let along = (BEHIND / away).min(0.9);
        let height = (feet.y + HEAD - bottom * along) / (1.0 - along);
        let height = height.clamp(feet.y + 1.2, (feet.y + 1.2).max(self.centre.y));
        let sideways = (from.dot(across) * 0.3).clamp(-self.width * 0.25, self.width * 0.25);
        let flat = Vec3::new(self.centre.x, 0.0, self.centre.z);
        let eye = flat + self.normal * away + across * sideways + Vec3::Y * height;
        let spare = shown - self.height;
        let target = self.centre - Vec3::Y * spare * 0.3;
        (eye, target, shown)
    }
}

/// The running video player. Dropping it stops it.
struct Player {
    child: Child,
    orders: mpsc::Sender<String>,
    /// The newest picture, until the game takes it.
    frame: Arc<Mutex<Option<Frame>>>,
    closed: Arc<AtomicBool>,
    /// The game itself is stopping it, so the log need not say it stopped.
    dropped: Arc<AtomicBool>,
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
        let dropped = Arc::new(AtomicBool::new(false));
        let (latest, ended, expected) = (frame.clone(), closed.clone(), dropped.clone());
        let thread = std::thread::Builder::new()
            .name("video screen".into())
            .spawn(move || {
                if let Err(error) = receive(&listener, &token, inbox, &latest) {
                    if !expected.load(Ordering::Acquire) {
                        crate::runtime_log::line(format!(
                            "Video player stopped by itself: {error:#}"
                        ));
                    }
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
            dropped,
        })
    }
    fn order(&self, order: serde_json::Value) {
        let _ = self.orders.send(format!("{order}\n"));
    }
}
impl Drop for Player {
    fn drop(&mut self) {
        self.dropped.store(true, Ordering::Release);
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
        // No width: a line of text for the log.
        if width == 0 {
            ensure!(height <= 200, "a line of {height} bytes");
            let mut text = vec![0; height as usize];
            stream.read_exact(&mut text)?;
            let text: String = String::from_utf8_lossy(&text)
                .chars()
                .filter(|c| !c.is_control())
                .collect();
            crate::runtime_log::line(format!("Video player: {text}"));
            continue;
        }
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
    std::fs::write(app.join("preload.js"), PRELOAD)?;
    std::fs::write(app.join("visuals.html"), VISUALS)?;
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
    /// The song that plays there instead of a video.
    song: Option<Song>,
    /// The world's own video to show with it, until the player has it.
    visuals: Option<PathBuf>,
    /// The world's folder with songs, and what is in it (while the dialog is
    /// open).
    music_folder: Option<PathBuf>,
    songs: Vec<String>,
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
    /// In a session: what is on for everyone, and which of it plays here.
    online: bool,
    shared: rules::Screens,
    turn: Option<u64>,
    /// When this game asked the host for a video, until it answers.
    asked: Option<Instant>,
    /// Do not start the player before this.
    retry: Option<Instant>,
    /// The concert view: whether it is on, how far the camera has moved
    /// there (0 to 1), and the surface it looks at.
    concert: bool,
    moved: f32,
    surface: Option<Surface>,
    /// Whether the player looked from behind their character before it.
    third_person: bool,
    /// The record itself, when this player hosts.
    board: rules::Board,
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
        self.first.is_some()
            || (self.player.is_some() || self.song.is_some()) && self.live.is_none()
    }
    pub fn songs_from(&mut self, folder: Option<PathBuf>) {
        self.music_folder = folder;
        self.find_songs();
    }
    /// A world with songs of its own plays only those: its lights need them.
    fn find_songs(&mut self) {
        self.songs = match &self.music_folder {
            Some(folder) => music::songs(folder),
            None => Vec::new(),
        };
    }
    pub fn song_on(&self) -> bool {
        self.song.is_some()
    }
    /// What the lights that follow the music do now.
    pub fn music(&self) -> [f32; 4] {
        match &self.song {
            Some(song) => song.levels(Instant::now()),
            // They can't follow a video, so they leave the stage to it.
            None if self.player.is_some() => [0.0; 4],
            None => music::show_now(),
        }
    }
    pub fn dialog_open(&self) -> bool {
        self.dialog.is_some()
    }
    pub fn close_dialog(&mut self) {
        self.dialog = None;
        self.asked = None;
    }
    fn stop(&mut self) {
        self.player = None;
        self.song = None;
        self.visuals = None;
        self.playing = None;
        self.live = None;
        self.sent = None;
        self.turn = None;
    }
    /// Plays `video` from its start, or keeps it at the moment everyone is at.
    fn play(&mut self, key: String, video: &Video, position: Option<f64>) -> Result<()> {
        self.stop();
        if video.service == "music" {
            let folder = self.music_folder.as_ref();
            let path = folder.context("this world has no songs")?.join(&video.id);
            ensure!(path.is_file(), "this world has no song called {}", video.id);
            self.visuals = folder.and_then(|folder| music::visuals(folder, &video.id));
            self.song = Some(Song::start(
                path,
                position.unwrap_or(f64::from(video.start)),
            ));
            self.playing = Some(key);
            return Ok(());
        }
        ensure!(self.songs.is_empty(), "this world plays only its own songs");
        let player = start()?;
        player.order(json!({ "play": {
            "service": video.service, "id": video.id, "start": video.start,
            "position": position,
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
        match self.play(key, &video, None) {
            Ok(()) => self.dialog = None,
            Err(error) => {
                crate::runtime_log::line(format!("Video player FAILED: {error:#}"));
                self.error = Some(format!("It did not start: {error}"));
            }
        }
    }
    /// Starts, changes or stops the player so that it shows the nearest
    /// screen that is on. `loaded` is every screen and how far away it is.
    fn follow(&mut self, loaded: &[Near], now: Instant) {
        if self
            .playing
            .as_ref()
            .is_some_and(|key| !self.shared.contains_key(key))
        {
            self.stop();
        }
        // Between two screens the one that plays wins, so it does not flicker.
        let far = |near: &Near| {
            near.distance
                - if self.playing.as_ref() == Some(&near.key) {
                    5.0
                } else {
                    0.0
                }
        };
        let Some((near, showing)) = loaded
            .iter()
            .filter(|near| near.distance <= PAUSE)
            .filter_map(|near| Some((near, self.shared.get(&near.key)?)))
            .min_by(|a, b| far(a.0).total_cmp(&far(b.0)))
        else {
            return;
        };
        if self.turn == Some(showing.turn) || self.retry.is_some_and(|at| now < at) {
            return;
        }
        self.retry = None;
        if showing.video.service != "music" && installed().is_none() {
            self.retry = Some(now + Duration::from_secs(1));
            return;
        }
        let (key, showing) = (near.key.clone(), showing.clone());
        match self.play(key, &showing.video, Some(showing.position(now))) {
            Ok(()) => self.turn = Some(showing.turn),
            Err(error) => {
                crate::runtime_log::line(format!("Video player FAILED: {error:#}"));
                self.retry = Some(now + RETRY);
            }
        }
    }
    /// Shows the world's own video with the song, once there is a player for
    /// it. Without one the screen shows the song itself.
    fn start_visuals(&mut self, now: Instant) {
        let Some(song) = self.song.as_ref() else {
            return;
        };
        let Some(file) = self.visuals.take_if(|_| installed().is_some()) else {
            return;
        };
        match start() {
            Ok(player) => {
                player.order(json!({ "play": {
                    "service": "visuals", "file": file, "position": song.due(now),
                } }));
                self.player = Some(player);
            }
            Err(error) => crate::runtime_log::line(format!("Video player FAILED: {error:#}")),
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
        let now = Instant::now();
        self.share_screens(now);
        let ear = self.position;
        let mut loaded: Vec<Near> = Vec::new();
        for batch in self.drawn_everywhere() {
            if !is_screen(&batch.texture_key) {
                continue;
            }
            let Some(distance) = batch.bounds.map(|b| b.distance(ear)) else {
                continue;
            };
            match loaded.iter_mut().find(|near| near.key == batch.texture_key) {
                Some(near) => near.distance = near.distance.min(distance),
                None => loaded.push(Near {
                    key: batch.texture_key.clone(),
                    distance,
                }),
            }
        }
        let volume = self.menu.settings.master_volume * self.menu.settings.effects_volume;
        let screens = &mut self.screens;
        if screens.online {
            screens.follow(&loaded, now);
        }
        // A screen that is not loaded is too far away to see.
        let playing = loaded
            .iter()
            .find(|near| screens.playing.as_ref() == Some(&near.key))
            .map_or(f32::MAX, |near| near.distance);
        let near = loaded
            .into_iter()
            .min_by(|a, b| a.distance.total_cmp(&b.distance));
        if let Some((near, video)) = near.as_ref().zip(screens.first.take_if(|_| near.is_some())) {
            if let Err(error) = screens.play(near.key.clone(), &video, None) {
                crate::runtime_log::line(format!("Video player FAILED: {error:#}"));
            }
        }
        screens.near = near.filter(|n| n.distance <= REACH);
        if screens.near.is_none() {
            screens.close_dialog();
        }
        if screens.asked.is_some_and(|at| now - at > ANSWER) {
            screens.asked = None;
            screens.error = Some("The server did not answer. It may need an update.".into());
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
        let heard = (1.0 - (playing - LOUD) / (SILENT - LOUD))
            .clamp(0.0, 1.0)
            .powi(2);
        if let Some(song) = &mut screens.song {
            if !song.update(self.audio.as_mut(), heard, now) {
                screens.error = Some("The song could not be played.".into());
                let turn = screens.turn;
                screens.stop();
                // Not again until someone chooses something else.
                screens.turn = turn;
                return;
            }
            let picture = song.picture(now);
            screens.start_visuals(now);
            let ended = |player: &mut Player| player.closed.load(Ordering::Acquire);
            screens.player.take_if(ended);
            let frame = if let Some(player) = &screens.player {
                // The song is what is heard.
                let orders = (0, playing > PAUSE);
                if screens.sent != Some(orders) {
                    screens.sent = Some(orders);
                    player.order(json!({ "volume": 0, "paused": orders.1 }));
                }
                player.frame.lock().unwrap().take()
            } else {
                picture.map(|(width, height, pixels)| Frame {
                    width,
                    height,
                    pixels,
                })
            };
            if let Some(frame) = frame {
                self.show_picture(frame);
            }
            return;
        }
        let Some(player) = &screens.player else {
            return;
        };
        if player.closed.load(Ordering::Acquire) {
            screens.stop();
            screens.retry = Some(now + RETRY);
            return;
        }
        let orders = ((volume * heard * 50.0).round() as u32, playing > PAUSE);
        if screens.sent != Some(orders) {
            screens.sent = Some(orders);
            player.order(json!({ "volume": orders.0 as f32 / 50.0, "paused": orders.1 }));
        }
        let frame = player.frame.lock().unwrap().take();
        if let Some(frame) = frame {
            self.show_picture(frame);
        }
    }
    /// Puts a new picture on the screen that plays.
    fn show_picture(&mut self, frame: Frame) {
        let screens = &mut self.screens;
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

    /// Keeps the list of what is on up to date with the session: a host sends
    /// it to the guests, and leaving or joining starts over.
    fn share_screens(&mut self, now: Instant) {
        let online = self.network_session.is_some();
        if self.screens.online != online {
            self.screens.stop();
            self.screens.online = online;
            self.screens.shared.clear();
            self.screens.board = Default::default();
            self.screens.retry = None;
            self.screens.asked = None;
        }
        let Some(session) = self.network_session.as_ref().filter(|_| self.network_host) else {
            return;
        };
        let mut players = vec![(HOST, 0)];
        players.extend(self.network_peer_ids.iter().map(|id| (*id, 0)));
        for (id, list) in self.screens.board.updates(&players, now) {
            if id == HOST {
                self.screens.shared = rules::read_list(&list, now);
            } else {
                let _ = session.trigger(Some(id), rules::LIST, &Json::Array(list).to_string());
            }
        }
    }
    /// What the host says about the screens; false for other events.
    pub(crate) fn handle_screen_event(&mut self, name: &str, args: &[Json]) -> bool {
        match name {
            rules::LIST => {
                self.screens.shared = rules::read_list(args, Instant::now());
                self.screens.retry = None;
                if self.screens.asked.is_some() {
                    self.screens.close_dialog();
                    self.capture(true);
                }
            }
            rules::REFUSED => {
                self.screens.asked = None;
                let why = args
                    .first()
                    .and_then(Json::as_str)
                    .unwrap_or("Not allowed.");
                self.screens.error = Some(why.chars().take(200).collect());
            }
            _ => return false,
        }
        true
    }
    /// A guest's request, when this player hosts.
    pub(crate) fn host_screen_request(&mut self, source: u32, args: &[Json]) {
        if let Answer::Refused(why) = self.screens.board.ask(source, 0, args, Instant::now()) {
            if let Some(session) = &self.network_session {
                let _ = session.trigger(Some(source), rules::REFUSED, &json!([why]).to_string());
            }
        }
    }
    /// Play or Stop in the dialog; no link stops the video.
    fn choose_video(&mut self, link: Option<&str>) {
        let screens = &mut self.screens;
        let Some(session) = &self.network_session else {
            match link {
                Some(link) => screens.submit(link),
                None => {
                    screens.stop();
                    screens.close_dialog();
                }
            }
            return;
        };
        let Some(near) = &screens.near else { return };
        screens.error = None;
        let mut args = vec![json!(near.key)];
        args.extend(link.map(|link| json!(link)));
        if self.network_host {
            match screens.board.ask(HOST, 0, &args, Instant::now()) {
                Answer::Refused(why) => screens.error = Some(why.into()),
                _ => screens.close_dialog(),
            }
        } else if session
            .trigger(None, rules::ASK, &Json::Array(args).to_string())
            .is_ok()
        {
            screens.asked = Some(Instant::now());
        }
    }

    /// C at a screen with a picture: watch it from a camera in front of it,
    /// or go back.
    pub(crate) fn toggle_concert_view(&mut self) {
        let screens = &mut self.screens;
        if screens.concert {
            screens.concert = false;
            return;
        }
        let near = screens.near.as_ref().map(|near| &near.key);
        if !self.walking
            || self.driving
            || screens.live.is_none()
            || near != screens.playing.as_ref()
        {
            return;
        }
        let (key, viewer) = (screens.playing.clone(), self.position);
        let surface = self
            .drawn_everywhere()
            .filter(|batch| Some(&batch.texture_key) == key.as_ref())
            .filter_map(|batch| Surface::nearest(&batch.base, viewer))
            .min_by(|a, b| {
                let far = |s: &Surface| s.centre.distance_squared(viewer);
                far(a).total_cmp(&far(b))
            });
        let Some(surface) = surface else { return };
        self.screens.surface = Some(surface);
        self.screens.concert = true;
        self.screens.third_person = self.third_person;
        self.third_person = true;
        self.ped_yaw = (-surface.normal.x).atan2(-surface.normal.z);
    }
    /// Moves the camera (eye, target, field of view) to and from the concert
    /// view. It ends by itself when the video does or the player leaves.
    pub(crate) fn concert_camera(
        &mut self,
        dt: f32,
        eye: Vec3,
        target: Vec3,
        fov: f32,
    ) -> (Vec3, Vec3, f32) {
        let Some(surface) = self.screens.surface else {
            return (eye, target, fov);
        };
        let feet = self
            .player
            .as_ref()
            .map_or(self.position - Vec3::Y * 1.6, |player| player.feet);
        if !self.walking
            || self.driving
            || self.screens.live.is_none()
            || feet.distance(surface.centre) > CONCERT
        {
            self.screens.concert = false;
        }
        self.menu.clear_view = self.screens.concert;
        if self.screens.concert {
            // Forward stays towards the screen, whatever the mouse does.
            self.yaw = (-surface.normal.x).atan2(-surface.normal.z);
            self.pitch = 0.0;
        }
        let step = dt / 0.6 * if self.screens.concert { 1.0 } else { -1.0 };
        self.screens.moved = (self.screens.moved + step).clamp(0.0, 1.0);
        if self.screens.moved == 0.0 {
            self.screens.surface = None;
            self.third_person = self.screens.third_person;
            return (eye, target, fov);
        }
        let aspect = self.size.width.max(1) as f32 / self.size.height.max(1) as f32;
        let (there, screen, shown) = surface.concert(feet, aspect, fov);
        // Not through a wall behind the crowd.
        let head = feet + Vec3::Y * 1.9;
        let there = self
            .collision
            .as_ref()
            .map_or(there, |world| world.clip_camera(head, there));
        let narrow = 2.0 * (shown * 0.5 / there.distance(screen).max(1.0)).atan();
        let narrow = narrow.to_degrees().min(fov);
        let t = self.screens.moved;
        let t = t * t * (3.0 - 2.0 * t);
        (
            eye.lerp(there, t),
            target.lerp(screen, t),
            fov + (narrow - fov) * t,
        )
    }

    /// E at a screen: choose what it shows.
    pub(crate) fn interact_screen(&mut self) -> bool {
        if !self.walking || self.driving || self.screens.near.is_none() {
            return false;
        }
        self.screens.dialog = Some(String::new());
        self.screens.find_songs();
        self.screens.focus = true;
        self.screens.error = None;
        self.screens.asked = None;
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
            let concert = screens.concert;
            let near = screens.near.as_ref().map(|near| &near.key);
            if ready && (near.is_some() || concert) {
                // Others watch something this game has no player for yet.
                let missing = near.is_some_and(|key| screens.shared.contains_key(key))
                    && screens.turn.is_none();
                let hint = if missing && installed().is_none() {
                    "Watch the video"
                } else if !screens.songs.is_empty() {
                    "Choose a song"
                } else {
                    "Choose a video"
                };
                // The way back out sits in the corner, off the picture and the
                // crowd.
                let watch = concert || screens.live.is_some() && screens.playing.as_ref() == near;
                let (corner, offset) = if concert {
                    (egui::Align2::LEFT_BOTTOM, [16.0 * scale, -14.0 * scale])
                } else {
                    (egui::Align2::CENTER_BOTTOM, [0.0, -120.0 * scale])
                };
                egui::Area::new("screen-hint".into())
                    .anchor(corner, offset)
                    .interactable(false)
                    .show(ctx, |ui| {
                        look::glass(scale).show(ui, |ui| {
                            ui.horizontal(|ui| {
                                let mut line = |key: &str, text: &str| {
                                    look::key(ui, key, scale);
                                    let text = egui::RichText::new(text)
                                        .size(15.0 * scale)
                                        .color(ui_theme::TEXT);
                                    ui.add(egui::Label::new(text).extend());
                                };
                                if !concert {
                                    line("E", hint);
                                }
                                if watch {
                                    let view = if concert {
                                        "Leave concert view"
                                    } else {
                                        "Concert view"
                                    };
                                    line("C", view);
                                }
                            });
                        });
                    });
            }
            return;
        };
        let (mut submit, mut stop, mut cancel, mut install) = (false, false, false, false);
        let mut song = None;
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
                    let on = if screens.online {
                        let near = screens.near.as_ref();
                        near.is_some_and(|n| screens.shared.contains_key(&n.key))
                    } else {
                        screens.playing.is_some()
                    };
                    let mut stop_or_cancel = |ui: &mut egui::Ui| {
                        if on {
                            let label = if screens.online {
                                "Stop for everyone"
                            } else {
                                "Stop"
                            };
                            stop = look::button(ui, label, false, false, scale).clicked();
                        }
                        cancel = look::button(ui, "Cancel", false, false, scale).clicked();
                    };
                    if !screens.songs.is_empty() {
                        let label = if screens.asked.is_some() {
                            "Asking the server…"
                        } else if screens.online {
                            "Choose a song, for everyone here"
                        } else {
                            "Choose a song"
                        };
                        ui.label(text(label.into()));
                        ui.add_space(4.0 * scale);
                        egui::ScrollArea::vertical()
                            .max_height(170.0 * scale)
                            .show(ui, |ui| {
                                for name in &screens.songs {
                                    let title = name.rsplit_once('.').map_or(&**name, |n| n.0);
                                    if look::button(ui, title, false, false, scale).clicked() {
                                        song = Some(format!("music:{name}"));
                                    }
                                }
                            });
                        ui.add_space(6.0 * scale);
                        ui.horizontal(|ui| stop_or_cancel(ui));
                        if let Some(installing) = &screens.installing {
                            let mb = installing.done.load(Ordering::Relaxed) >> 20;
                            ui.add_space(8.0 * scale);
                            ui.label(text(format!("Downloading the video player: {mb} MB")));
                            ctx.request_repaint_after(Duration::from_millis(200));
                        } else if screens.visuals.is_some() && installed().is_none() {
                            ui.add_space(8.0 * scale);
                            ui.label(text(
                                "This world has its own video for the screen. To see it, \
                                 download the video player once from GitHub (Electron, about \
                                 120 MB)."
                                    .into(),
                            ));
                            ui.add_space(6.0 * scale);
                            install = look::button(ui, "Download", true, false, scale).clicked();
                        }
                    } else if let Some(installing) = &screens.installing {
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
                        let label = if screens.asked.is_some() {
                            "Asking the server…"
                        } else if screens.online {
                            "YouTube or Twitch link, for everyone here"
                        } else {
                            "YouTube or Twitch link"
                        };
                        ui.label(text(label.into()));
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
                            stop_or_cancel(ui);
                        });
                    }
                    if let Some(error) = &screens.error {
                        ui.add_space(4.0 * scale);
                        ui.label(text(error.clone()));
                    }
                });
            });
        if let Some(song) = song {
            self.choose_video(Some(&song));
        } else if submit {
            let link = link.clone();
            self.choose_video(Some(&link));
        } else if stop {
            self.choose_video(None);
        } else if cancel {
            screens.close_dialog();
        } else if install {
            screens.install();
        }
        if self.screens.dialog.is_none() {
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
    fn the_concert_view_shows_the_whole_screen_over_the_crowd() {
        // 10 x 6 m, its lower edge 1 m up, turned 30 degrees, and a wall far
        // behind it with the same name.
        let turn = glam::Quat::from_rotation_y(0.5);
        let mut vertices = Vec::new();
        for z in [0.0, -30.0] {
            let corners = [(-5.0, 1.0), (5.0, 1.0), (5.0, 7.0), (-5.0, 7.0)];
            for i in [0, 1, 2, 0, 2, 3] {
                let (x, y) = corners[i];
                vertices.extend((turn * Vec3::new(x, y, z)).to_array());
                vertices.extend([0.0; 6]);
            }
        }
        let feet = turn * Vec3::new(2.0, 0.0, 9.0);
        let surface = Surface::nearest(&vertices, feet).unwrap();
        assert!((surface.width - 10.0).abs() < 0.01 && (surface.height - 6.0).abs() < 0.01);
        assert!(surface.centre.distance(Vec3::Y * 4.0) < 0.01);
        assert!(surface.normal.distance(turn * Vec3::Z) < 0.01);
        for aspect in [1.3, 1.6, 21.0 / 9.0] {
            let (eye, target, shown) = surface.concert(feet, aspect, 75.0);
            let fov = 2.0 * (shown * 0.5 / eye.distance(target)).atan();
            assert!(fov.to_degrees() <= 75.1);
            let camera = glam::Mat4::perspective_rh(fov, aspect, 0.1, 100.0)
                * glam::Mat4::look_at_rh(eye, target, Vec3::Y);
            for (x, y) in [(-5.0, 1.0), (5.0, 1.0), (5.0, 7.0), (-5.0, 7.0)] {
                let seen = camera.project_point3(turn * Vec3::new(x, y, 0.0));
                assert!(seen.x.abs() < 1.0 && seen.y.abs() < 1.0, "{aspect} {seen}");
            }
            // The player's head is in the picture, below the middle.
            let head = camera.project_point3(feet + Vec3::Y * 1.7);
            assert!((-1.0..-0.4).contains(&head.y), "{aspect} {head}");
        }
        assert!(Surface::nearest(&[], feet).is_none());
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
            right.write_all(&[0, 0, 0, 0, 2, 0, 0, 0]).unwrap();
            right.write_all(b"hi").unwrap();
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
