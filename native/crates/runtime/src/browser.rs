//! The browser that shows web content in the game: Electron, a separate hidden
//! program. It is downloaded the first time a player needs it, so nobody else
//! has to carry one. Video screens (`screens.rs`) and the pages of a server's
//! resources (`web_ui.rs`) each start their own, with an app from this folder.
use anyhow::{bail, ensure, Context, Result};
use sha2::{Digest, Sha256};
use std::{
    io::{Read, Write},
    net::{Ipv4Addr, TcpListener, TcpStream},
    path::PathBuf,
    process::{Child, Command, Stdio},
    sync::{
        atomic::{AtomicBool, AtomicU64, Ordering},
        mpsc, Arc,
    },
    time::{Duration, Instant},
};

const ELECTRON: &str = "45.8.2";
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

/// A running app. Dropping it stops it.
pub(crate) struct Browser {
    child: Child,
    orders: mpsc::Sender<String>,
    closed: Arc<AtomicBool>,
    /// The game itself is stopping it, so the log need not say it stopped.
    dropped: Arc<AtomicBool>,
}
impl Browser {
    /// Writes an app's files and starts it. `read` reads one message from it
    /// at a time, on a thread of its own. `settings` reach it as
    /// `SARE_WEB_VIEW`.
    pub fn start(
        name: &'static str,
        folder: &str,
        files: &[(&str, &str)],
        settings: Option<&serde_json::Value>,
        mut read: impl FnMut(&mut TcpStream) -> Result<()> + Send + 'static,
    ) -> Result<Self> {
        let program = installed().context("the browser is not installed")?;
        let app = sa_client::config_dir().join("video-player").join(folder);
        std::fs::create_dir_all(&app)?;
        for (file, text) in files {
            std::fs::write(app.join(file), text)?;
        }
        std::fs::write(
            app.join("package.json"),
            format!(r#"{{"name":"sare-{folder}","version":"1.0.0","main":"main.js"}}"#),
        )?;
        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0))?;
        // Only the program we start knows this, so no other one on the
        // computer can take its place.
        let token = sa_client::random_hex()?;
        let mut command = Command::new(&program);
        command
            .arg(app)
            .env(
                "SARE_SCREEN_PORT",
                listener.local_addr()?.port().to_string(),
            )
            .env("SARE_SCREEN_TOKEN", &token)
            .env_remove("ELECTRON_RUN_AS_NODE")
            .stdin(Stdio::null())
            .stdout(Stdio::null())
            .stderr(Stdio::null());
        if let Some(settings) = settings {
            command.env("SARE_WEB_VIEW", settings.to_string());
        }
        let mut child = command
            .spawn()
            .with_context(|| format!("starting {}", program.display()))?;
        let (orders, inbox) = mpsc::channel::<String>();
        let closed = Arc::new(AtomicBool::new(false));
        let dropped = Arc::new(AtomicBool::new(false));
        let (ended, expected) = (closed.clone(), dropped.clone());
        let thread = std::thread::Builder::new()
            .name(name.into())
            .spawn(move || {
                let result = talk(&listener, &token, inbox).and_then(|mut stream| loop {
                    read(&mut stream)?;
                });
                let result: Result<()> = result;
                if let (Err(error), false) = (result, expected.load(Ordering::Acquire)) {
                    crate::runtime_log::line(format!("{name} stopped by itself: {error:#}"));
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
            closed,
            dropped,
        })
    }
    pub fn order(&self, order: serde_json::Value) {
        let _ = self.orders.send(format!("{order}\n"));
    }
    pub fn closed(&self) -> bool {
        self.closed.load(Ordering::Acquire)
    }
}
impl Drop for Browser {
    fn drop(&mut self) {
        self.dropped.store(true, Ordering::Release);
        let _ = self.child.kill();
        let _ = self.child.wait();
    }
}

/// Waits for the app to connect and passes orders to it from then on.
fn talk(listener: &TcpListener, token: &str, inbox: mpsc::Receiver<String>) -> Result<TcpStream> {
    let stream = connected(listener, token)?;
    let mut writer = stream.try_clone()?;
    std::thread::Builder::new()
        .name("browser orders".into())
        .spawn(move || {
            for order in inbox {
                if writer.write_all(order.as_bytes()).is_err() {
                    break;
                }
            }
            // The game let go of the app: closing makes it quit.
            let _ = writer.shutdown(std::net::Shutdown::Both);
        })?;
    Ok(stream)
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

/// Whether there is a browser for this kind of computer.
pub(crate) fn available() -> bool {
    DOWNLOAD.is_some() || installed().is_some()
}
/// Where the player's files are kept, one folder per version.
fn folder() -> PathBuf {
    sa_client::config_dir().join(format!("video-player/{ELECTRON}"))
}
/// The player program, when it is installed. `SARE_SCREEN_PLAYER` names
/// another one, for development.
pub(crate) fn installed() -> Option<PathBuf> {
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
/// Downloads Electron from its GitHub release, checks it and unpacks it.
fn download(done: &AtomicU64) -> Result<()> {
    let (system, sha256) = DOWNLOAD.context("there is no browser for this computer")?;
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

/// A download that is running.
pub(crate) struct Installing {
    done: Arc<AtomicU64>,
    result: mpsc::Receiver<Result<()>>,
}
impl Installing {
    pub fn start() -> Self {
        let done = Arc::new(AtomicU64::new(0));
        let (tell, result) = mpsc::channel();
        let count = done.clone();
        std::thread::spawn(move || {
            let _ = tell.send(download(&count));
        });
        Self { done, result }
    }
    pub fn megabytes(&self) -> u64 {
        self.done.load(Ordering::Relaxed) >> 20
    }
    /// How it ended, once it has, with an error for the player to read.
    pub fn finished(&self) -> Option<Result<(), String>> {
        match self.result.try_recv() {
            Err(mpsc::TryRecvError::Empty) => None,
            Ok(Ok(())) => Some(Ok(())),
            Ok(Err(error)) => {
                crate::runtime_log::line(format!("Browser download FAILED: {error:#}"));
                Some(Err(format!("The download failed: {error}")))
            }
            Err(mpsc::TryRecvError::Disconnected) => Some(Err("The download failed.".into())),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_the_app_we_started_may_connect() {
        let listener = TcpListener::bind((Ipv4Addr::LOCALHOST, 0)).unwrap();
        let port = listener.local_addr().unwrap().port();
        let guest = std::thread::spawn(move || {
            let mut wrong = TcpStream::connect((Ipv4Addr::LOCALHOST, port)).unwrap();
            wrong.write_all(b"wrong").unwrap();
            let mut right = TcpStream::connect((Ipv4Addr::LOCALHOST, port)).unwrap();
            right.write_all(b"right").unwrap();
            right.write_all(b"hi").unwrap();
            let mut order = [0; 5];
            right.read_exact(&mut order).unwrap();
            order
        });
        let (orders, inbox) = mpsc::channel();
        let mut stream = talk(&listener, "right", inbox).unwrap();
        let mut said = [0; 2];
        stream.read_exact(&mut said).unwrap();
        assert_eq!(&said, b"hi");
        orders.send("play\n".into()).unwrap();
        assert_eq!(&guest.join().unwrap(), b"play\n");
    }
}
