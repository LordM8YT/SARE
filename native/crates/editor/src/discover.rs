//! Publish to Discover: send a world exported with [`crate::share::export`]
//! to the SARE directory, which lists it for every SARE Client (see
//! docs/sare-directory.md). The request is signed with the creator's SARE
//! ID, the same key as Friends, so no account is needed: the ID that
//! publishes a world first is the only one that can update or unpublish it.
//!
//! Discover tags are kept beside the world in `.sare-discover.json`, which
//! the export leaves out like every hidden file.
use crate::share::Exported;
use sa_net::directory::{sare_id, Signed};
use sa_net::identity::hex;
use sa_net::worlds::{Action, ActionKind, Entry, Publish};
use std::io::Write;
use std::path::Path;
use std::time::Duration;

/// Where the world's Discover settings are kept, inside its folder.
pub const SETTINGS: &str = ".sare-discover.json";

/// What a world remembers about Discover.
#[derive(Clone, Debug, Default, PartialEq, serde::Serialize, serde::Deserialize)]
pub struct Settings {
    #[serde(default)]
    pub tags: Vec<String>,
    /// The version last published from this PC, if any.
    #[serde(default)]
    pub published_version: Option<String>,
}
impl Settings {
    pub fn load(folder: &Path) -> Self {
        std::fs::read(folder.join(SETTINGS))
            .ok()
            .and_then(|data| serde_json::from_slice(&data).ok())
            .unwrap_or_default()
    }
    pub fn save(&self, folder: &Path) -> std::io::Result<()> {
        let text = serde_json::to_string_pretty(self).expect("settings serialize");
        std::fs::write(folder.join(SETTINGS), text + "\n")
    }
}

/// Tags typed as one line, split at commas, as Discover keeps them.
pub fn parse_tags(text: &str) -> Vec<String> {
    let tags: Vec<String> = text.split(',').map(str::to_string).collect();
    sa_net::worlds::clean_tags(&tags)
}

/// The directory in use: `SARE_DIRECTORY`, or the official one.
pub fn directory_url() -> String {
    std::env::var("SARE_DIRECTORY")
        .ok()
        .map(|s| s.trim().trim_end_matches('/').to_string())
        .filter(|s| !s.is_empty())
        .unwrap_or_else(|| sa_net::directory::OFFICIAL_URL.into())
}

fn unix_now() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

fn agent(url: &str) -> ureq::Agent {
    let local = url.starts_with("http://127.0.0.1") || url.starts_with("http://localhost");
    ureq::Agent::config_builder()
        .https_only(!local)
        // A free host (Render) takes about half a minute to wake up, and a
        // big world takes a while to upload on a slow line.
        .timeout_connect(Some(Duration::from_secs(60)))
        .timeout_global(Some(Duration::from_secs(60 * 60)))
        .http_status_as_error(false)
        .build()
        .into()
}

/// Send a request and read the directory's answer: its JSON, or its error.
fn answer(
    result: Result<ureq::http::Response<ureq::Body>, ureq::Error>,
) -> Result<serde_json::Value, String> {
    let mut response =
        result.map_err(|e| format!("The SARE directory could not be reached: {e}"))?;
    let status = response.status();
    let body = response
        .body_mut()
        .with_config()
        .limit(256 * 1024)
        .read_to_vec()
        .map_err(|e| format!("The SARE directory's answer broke off: {e}"))?;
    let value: serde_json::Value = serde_json::from_slice(&body).unwrap_or_default();
    if !status.is_success() {
        let reason = value
            .get("error")
            .and_then(|e| e.as_str())
            .map(str::to_owned)
            .unwrap_or_else(|| format!("HTTP {status}"));
        return Err(reason);
    }
    Ok(value)
}

/// Publish (or update) the exported world in Discover through the
/// directory at `url`, signed with the SARE ID of `secret`.
pub fn publish(
    exported: &Exported,
    folder: &Path,
    tags: &[String],
    secret: &str,
    url: &str,
) -> Result<Entry, String> {
    let manifest = sa_scene::content_pack::Manifest::read(folder)
        .map_err(|e| format!("The world's content.json does not open: {e:#}"))?;
    let key = sare_id(secret);
    let short = |text: &str, max: usize| text.trim().chars().take(max).collect::<String>();
    let request = Publish {
        key: hex(key.verifying_key().as_bytes()),
        time: unix_now(),
        id: manifest.id.clone(),
        name: short(&manifest.name, 48),
        author: short(manifest.author.as_deref().unwrap_or(""), 48),
        description: short(manifest.description.as_deref().unwrap_or(""), 300),
        version: short(&manifest.version, 24),
        license: short(&manifest.license, 64),
        tags: sa_net::worlds::clean_tags(tags),
        sha256: exported.sha256.clone(),
        bytes: exported.bytes,
    };
    let signed = sa_net::worlds::sign_publish(&key, &request);
    // The body is the signed line and the ZIP. It goes through a file next
    // to the ZIP so a big world is never held in memory.
    let body_path = exported.zip.with_extension("upload");
    let result = (|| {
        let mut body = std::fs::File::create(&body_path)
            .map_err(|e| format!("Could not prepare the upload: {e}"))?;
        serde_json::to_writer(&mut body, &signed).map_err(|e| e.to_string())?;
        body.write_all(b"\n").map_err(|e| e.to_string())?;
        let mut zip = std::fs::File::open(&exported.zip)
            .map_err(|e| format!("Could not read the ZIP: {e}"))?;
        std::io::copy(&mut zip, &mut body).map_err(|e| e.to_string())?;
        body.flush().map_err(|e| e.to_string())?;
        drop(body);
        let body = std::fs::File::open(&body_path).map_err(|e| e.to_string())?;
        let value = answer(
            agent(url)
                .post(format!("{url}/v1/worlds/publish"))
                .header("Content-Type", "application/octet-stream")
                .send(body),
        )?;
        serde_json::from_value(value["world"].clone())
            .map_err(|_| "The SARE directory sent an invalid answer".to_string())
    })();
    let _ = std::fs::remove_file(&body_path);
    result
}

/// Take a world of this SARE ID out of Discover.
pub fn unpublish(id: &str, secret: &str, url: &str) -> Result<String, String> {
    let key = sare_id(secret);
    let signed: Signed = sa_net::worlds::sign_action(
        &key,
        &Action {
            key: hex(key.verifying_key().as_bytes()),
            time: unix_now(),
            action: ActionKind::Unpublish,
            id: id.to_string(),
            reason: String::new(),
            category: None,
        },
    );
    let value = answer(
        agent(url)
            .post(format!("{url}/v1/worlds/action"))
            .header("Content-Type", "application/json")
            .send(serde_json::to_vec(&signed).map_err(|e| e.to_string())?),
    )?;
    Ok(value["message"]
        .as_str()
        .unwrap_or("The world is no longer in Discover")
        .to_string())
}

/// Report a Discover world to the SARE maintainers.
pub fn report(
    id: &str,
    category: sa_net::worlds::ReportReason,
    reason: &str,
    secret: &str,
    url: &str,
) -> Result<String, String> {
    let key = sare_id(secret);
    let signed: Signed = sa_net::worlds::sign_action(
        &key,
        &Action {
            key: hex(key.verifying_key().as_bytes()),
            time: unix_now(),
            action: ActionKind::Report,
            id: id.to_string(),
            reason: reason.chars().take(500).collect(),
            category: Some(category),
        },
    );
    let value = answer(
        agent(url)
            .post(format!("{url}/v1/worlds/action"))
            .header("Content-Type", "application/json")
            .send(serde_json::to_vec(&signed).map_err(|e| e.to_string())?),
    )?;
    Ok(value["message"]
        .as_str()
        .unwrap_or("Thanks; the report was sent")
        .to_string())
}

/// Ask the directory for a Stripe Checkout page to buy `product` with
/// this SARE ID. The buyer pays in the browser; the purchase is granted to
/// the SARE ID when Stripe tells the directory it was paid.
pub fn checkout(product: &str, secret: &str, url: &str) -> Result<String, String> {
    let link: sa_net::market::CheckoutLink = market_post(product, secret, url, "checkout")?;
    // Only ever open Stripe's own page from what the directory sent.
    if !link.url.starts_with("https://checkout.stripe.com/") {
        return Err("The SARE directory sent an unexpected payment link".into());
    }
    Ok(link.url)
}

/// A short-lived link to the ZIP of a product this SARE ID bought.
pub fn bought(
    product: &str,
    secret: &str,
    url: &str,
) -> Result<sa_net::market::DownloadLink, String> {
    let link: sa_net::market::DownloadLink = market_post(product, secret, url, "download")?;
    if !link.url.starts_with("https://") {
        return Err("The SARE directory sent an unexpected download link".into());
    }
    Ok(link)
}

/// Connect this SARE ID to a Stripe account so sales of its products are
/// paid out. The answer carries Stripe's onboarding page, which the
/// creator opens in the browser; `ready` is true once Stripe can pay them.
pub fn get_paid(
    email: &str,
    country: &str,
    secret: &str,
    url: &str,
) -> Result<sa_net::market::OnboardLink, String> {
    let key = sare_id(secret);
    let signed = sa_net::market::sign_onboard(
        &key,
        &sa_net::market::Onboard {
            key: hex(key.verifying_key().as_bytes()),
            time: unix_now(),
            email: email.trim().to_string(),
            country: country.trim().to_ascii_uppercase(),
        },
    );
    let value = answer(
        agent(url)
            .post(format!("{url}/v1/market/payouts"))
            .header("Content-Type", "application/json")
            .send(serde_json::to_vec(&signed).map_err(|e| e.to_string())?),
    )?;
    let link: sa_net::market::OnboardLink = serde_json::from_value(value)
        .map_err(|_| String::from("The SARE directory sent an invalid answer"))?;
    // Only ever open Stripe's own onboarding page.
    if !stripe_page(&link.url) {
        return Err("The SARE directory sent an unexpected Stripe link".into());
    }
    Ok(link)
}

/// Open an https link in the default browser. On Windows `rundll32
/// url.dll,FileProtocolHandler` keeps the `#fragment` that Stripe's pages
/// need (`explorer.exe` drops it) and, unlike `cmd /c start`, never reads
/// `&` as a command separator.
pub fn open_in_browser(url: &str) -> Result<(), String> {
    if !url.starts_with("https://") {
        return Err("Refused to open a link that is not https://".into());
    }
    let result = if cfg!(windows) {
        std::process::Command::new("rundll32.exe")
            .arg("url.dll,FileProtocolHandler")
            .arg(url)
            .spawn()
    } else if cfg!(target_os = "macos") {
        std::process::Command::new("open").arg(url).spawn()
    } else {
        std::process::Command::new("xdg-open").arg(url).spawn()
    };
    result
        .map(drop)
        .map_err(|e| format!("Could not open your browser: {e}. Open this link yourself: {url}"))
}

/// Whether `url` is an https page on Stripe's own domain.
fn stripe_page(url: &str) -> bool {
    let Some(rest) = url.strip_prefix("https://") else {
        return false;
    };
    let host = rest.split(['/', '?', '#']).next().unwrap_or("");
    host == "stripe.com" || host.ends_with(".stripe.com")
}

/// POST a signed [`sa_net::market::Download`] to `/v1/market/<path>`.
fn market_post<T: serde::de::DeserializeOwned>(
    product: &str,
    secret: &str,
    url: &str,
    path: &str,
) -> Result<T, String> {
    let key = sare_id(secret);
    let signed = sa_net::market::sign_download(
        &key,
        &sa_net::market::Download {
            key: hex(key.verifying_key().as_bytes()),
            time: unix_now(),
            product: product.to_string(),
        },
    );
    let value = answer(
        agent(url)
            .post(format!("{url}/v1/market/{path}"))
            .header("Content-Type", "application/json")
            .send(serde_json::to_vec(&signed).map_err(|e| e.to_string())?),
    )?;
    serde_json::from_value(value).map_err(|_| "The SARE directory sent an invalid answer".into())
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::{Arc, Mutex};

    /// An in-memory store for a real directory on 127.0.0.1.
    #[derive(Default)]
    struct Memory {
        catalog: Mutex<sa_net::worlds::Catalog>,
    }
    struct Shared(Arc<Memory>);
    impl sa_net::worlds::Store for Shared {
        fn catalog(&self) -> Result<(sa_net::worlds::Catalog, Option<String>), String> {
            Ok((self.0.catalog.lock().unwrap().clone(), None))
        }
        fn save_catalog(
            &self,
            catalog: &sa_net::worlds::Catalog,
            _: Option<&str>,
            _: &str,
        ) -> Result<(), String> {
            *self.0.catalog.lock().unwrap() = catalog.clone();
            Ok(())
        }
        fn upload(&self, id: &str, name: &str, _: &Path, _: &str) -> Result<String, String> {
            Ok(format!("https://files.test/{id}/{name}"))
        }
        fn prune(&self, _: &str, _: &[String]) -> Result<(), String> {
            Ok(())
        }
        fn report(&self, _: &str, _: &str) -> Result<(), String> {
            Ok(())
        }
    }

    #[test]
    fn studio_publishes_and_unpublishes_through_a_directory() {
        let root = std::env::temp_dir().join(format!("sare-discover-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&root);
        let content = root.join("content");
        let (project, _) =
            crate::project::Project::create(&content.join("hill-race"), "hill-race", "Hill Race")
                .expect("a new world");
        // The settings file stays out of the shared ZIP.
        let settings = Settings {
            tags: parse_tags("Racing, big jumps,,racing"),
            published_version: None,
        };
        assert_eq!(settings.tags, ["racing", "big-jumps"]);
        settings.save(&project.folder).unwrap();
        assert_eq!(Settings::load(&project.folder), settings);
        let exported =
            crate::share::export(&project.folder, &crate::share::exports_dir(&content)).unwrap();

        let memory = Arc::new(Memory::default());
        let worlds = sa_net::worlds::Worlds::new(Box::new(Shared(memory.clone())), []);
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        std::thread::spawn(move || sa_net::directory::serve_with_worlds(listener, worlds));

        let entry = publish(&exported, &project.folder, &settings.tags, "alice", &url).unwrap();
        assert_eq!(entry.id, project.id);
        assert_eq!(entry.tags, ["racing", "big-jumps"]);
        assert_eq!(memory.catalog.lock().unwrap().worlds.len(), 1);
        assert!(!exported.zip.with_extension("upload").exists());
        // Someone else cannot take it down.
        assert!(unpublish(&project.id, "mallory", &url).is_err());
        // Publishing the same version again is refused with a reason.
        std::thread::sleep(Duration::from_millis(10));
        let again = publish(&exported, &project.folder, &[], "bob", &url).unwrap_err();
        assert!(again.contains("Another creator"), "{again}");
        std::fs::remove_dir_all(root).unwrap();
    }

    /// Private storage for the market test.
    #[derive(Clone, Default)]
    struct Blobs(Arc<Mutex<std::collections::HashMap<String, Vec<u8>>>>);
    impl sa_net::market::Blobs for Blobs {
        fn get(&self, key: &str) -> Result<Option<Vec<u8>>, String> {
            Ok(self.0.lock().unwrap().get(key).cloned())
        }
        fn put(&self, key: &str, data: &[u8]) -> Result<(), String> {
            self.0.lock().unwrap().insert(key.into(), data.to_vec());
            Ok(())
        }
        fn link(&self, key: &str, now: u64, ttl: u64) -> String {
            format!("https://bucket.example/{key}?expires={}", now + ttl)
        }
    }
    struct Stripe;
    impl sa_net::market::Payments for Stripe {
        fn create_checkout(&self, _: &[(String, String)]) -> Result<String, String> {
            Ok("https://checkout.stripe.com/c/pay/cs_test_1".into())
        }
        fn create_recipient(&self, _: &str, _: &str) -> Result<String, String> {
            Ok("acct_test_creator".into())
        }
        fn onboarding_link(&self, account: &str, _: &str) -> Result<String, String> {
            Ok(format!("https://connect.stripe.com/setup/e/{account}/abc"))
        }
    }

    #[test]
    fn client_buys_then_downloads_through_a_directory() {
        let blobs = Blobs::default();
        let file = sa_net::market::ProductFile {
            zip: "products/harbour-rp/abc.zip".into(),
            sha256: "ab".repeat(32),
            bytes: 1234,
            version: "1.0.0".into(),
            name: "Harbour RP".into(),
            price: sa_net::market::Price {
                nok: Some(4900),
                eur: None,
                usd: None,
            },
            creator_account: String::new(),
            creator: String::new(),
        };
        sa_net::market::Blobs::put(
            &blobs,
            "products/harbour-rp.json",
            &serde_json::to_vec(&file).unwrap(),
        )
        .unwrap();
        let market = sa_net::market::Market::new(Box::new(blobs.clone()), [])
            .with_payments(Box::new(Stripe), "https://sare.example/".into());
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        std::thread::spawn(move || sa_net::directory::serve_with(listener, None, Some(market)));

        let page = checkout("harbour-rp", "buyer", &url).unwrap();
        assert_eq!(page, "https://checkout.stripe.com/c/pay/cs_test_1");
        let unpaid = bought("harbour-rp", "buyer", &url).unwrap_err();
        assert!(!unpaid.is_empty());
        // Stripe's webhook would record this; here it is written by hand.
        let owner = sa_net::worlds::owner_of(&sare_id("buyer").verifying_key());
        let market = sa_net::market::Market::new(Box::new(blobs.clone()), []);
        market
            .set_purchase(&owner, "harbour-rp", "pi_test_1", true, 0)
            .unwrap();
        let link = bought("harbour-rp", "buyer", &url).unwrap();
        assert_eq!((link.bytes, link.version.as_str()), (1234, "1.0.0"));
        assert!(link
            .url
            .starts_with("https://bucket.example/products/harbour-rp/abc.zip"));
        // Owners are not sold the same product twice.
        assert!(checkout("harbour-rp", "buyer", &url).is_err());
    }

    #[test]
    fn creators_connect_stripe_from_studio() {
        let blobs = Blobs::default();
        let market = sa_net::market::Market::new(Box::new(blobs.clone()), [])
            .with_payments(Box::new(Stripe), "https://sare.example/".into());
        let listener = std::net::TcpListener::bind("127.0.0.1:0").unwrap();
        let url = format!("http://{}", listener.local_addr().unwrap());
        std::thread::spawn(move || sa_net::directory::serve_with(listener, None, Some(market)));

        assert!(get_paid("not-an-email", "NO", "creator", &url).is_err());
        let link = get_paid("me@example.com", "no", "creator", &url).unwrap();
        assert_eq!(link.account, "acct_test_creator");
        assert!(!link.ready);
        assert!(link.url.starts_with("https://connect.stripe.com/"));
        // Asking again reuses the same account.
        let again = get_paid("me@example.com", "NO", "creator", &url).unwrap();
        assert_eq!(again.account, link.account);
    }

    #[test]
    fn only_stripe_pages_are_opened() {
        assert!(stripe_page("https://connect.stripe.com/setup/x"));
        assert!(!stripe_page("https://stripe.com.evil.example/"));
        assert!(!stripe_page("http://connect.stripe.com/"));
        assert!(!stripe_page("https://evilstripe.com/"));
    }
}
