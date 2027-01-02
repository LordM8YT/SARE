//! The community world catalog: `community/worlds.json` in the SARE
//! repository lists worlds people share, and the published catalog lists
//! worlds creators published from SARE Studio (docs/sare-directory.md),
//! each a ZIP download with its SHA-256. Discover shows them and installs one into `content/` with a click.
//! The client checks the hash before it opens the archive and the world's
//! `content.json` before it moves it in place; a world the player made or
//! copied in themselves is never replaced.
use serde::Deserialize;
use sha2::{Digest, Sha256};
use std::{
    io::Read,
    path::{Path, PathBuf},
    sync::atomic::{AtomicU64, Ordering},
    time::Duration,
};

/// `SARE_WORLD_LIST` overrides it with another `https://` URL or a file.
pub const LIST_URL: &str =
    "https://raw.githubusercontent.com/LordM8YT/SARE/main/community/worlds.json";
/// Worlds published from SARE Studio: the `worlds` branch, which the
/// official directory keeps.
pub const PUBLISHED_URL: &str =
    "https://raw.githubusercontent.com/LordM8YT/SARE/worlds/worlds.json";
const MAX_WORLDS: usize = 1000;
const MAX_LIST_BYTES: u64 = 512 * 1024;
const MAX_ZIP_BYTES: u64 = 256 * 1024 * 1024;
const MAX_UNPACKED_BYTES: u64 = sa_net::resources::MAX_WORLD_BYTES as u64;
const MAX_ENTRIES: usize = sa_net::resources::MAX_WORLD_FILES;
/// Written into a world installed from the catalog, so an update may replace
/// it. Folders without it belong to the player and are left alone.
pub const MARKER: &str = ".sare-catalog";

#[derive(Clone, Debug, Deserialize, PartialEq)]
pub struct Entry {
    pub id: String,
    pub name: String,
    #[serde(default)]
    pub author: String,
    #[serde(default)]
    pub description: String,
    pub version: String,
    pub license: String,
    /// `https://` link to a ZIP with the world folder. Empty for a priced
    /// product, which is never downloaded from the catalog.
    #[serde(default)]
    pub download: String,
    #[serde(default)]
    pub sha256: String,
    #[serde(default)]
    pub bytes: u64,
    /// `https://` link to its 16:9 cover (published worlds).
    #[serde(default)]
    pub cover: Option<String>,
    #[serde(default)]
    pub tags: Vec<String>,
    /// Creator-declared SARE age band aligned with PEGI (not an official PEGI rating).
    #[serde(default)]
    pub age_rating: Option<u8>,
    /// Content descriptors explaining the declared age band.
    #[serde(default)]
    pub content_descriptors: Vec<String>,
    /// The SARE ID that published it ([`sa_net::worlds::owner_of`]), only
    /// for worlds from the published catalog, where the directory checked
    /// the signature. Empty for the community list, which cannot prove it.
    #[serde(default)]
    pub owner: String,
    /// Marketplace price in real money (docs/MARKETPLACE.md). Discover sells
    /// it through the directory when it has a price in a currency Checkout
    /// offers, and shows "Coming soon" otherwise.
    #[serde(default)]
    pub price: Option<sa_net::market::Price>,
    /// Only worlds are listed; other kinds are for later marketplace steps.
    #[serde(default)]
    pub kind: sa_net::market::Kind,
    #[serde(default)]
    pub previews: Vec<String>,
    /// Place on Discover's Featured shelf (0 first) when its id is in the
    /// community list's `featured`. Never read from an entry itself.
    #[serde(skip)]
    pub featured: Option<usize>,
    /// A later version of the world, for clients that are new enough to run
    /// it. Clients from before this field ignore it and offer the entry's own.
    #[serde(default)]
    pub newer: Option<Newer>,
}
#[derive(Clone, Debug, Deserialize, PartialEq)]
pub struct Newer {
    /// The lowest SARE version that may have it, such as `0.94.0`.
    pub sare: String,
    pub version: String,
    pub download: String,
    pub sha256: String,
    pub bytes: u64,
}
impl Entry {
    /// The entry as SARE version `sare` should see it.
    fn for_sare(mut self, sare: &str) -> Self {
        let number = |version: &str| -> Option<Vec<u32>> {
            version.split('.').map(|part| part.parse().ok()).collect()
        };
        if let Some(newer) = self.newer.take() {
            if number(&newer.sare).is_some_and(|least| Some(least) <= number(sare)) {
                self.version = newer.version;
                self.download = newer.download;
                self.sha256 = newer.sha256;
                self.bytes = newer.bytes;
            }
        }
        self
    }
}
#[derive(Deserialize)]
struct List {
    version: u32,
    worlds: Vec<Entry>,
    /// Ids of hand-picked worlds, in shelf order. Clients from before this
    /// field ignore it (`List` accepts unknown fields).
    #[serde(default)]
    featured: Vec<String>,
}
/// The most worlds on the Featured shelf.
pub const MAX_FEATURED: usize = 12;

fn valid(e: &Entry) -> bool {
    let short =
        |text: &str, max: usize| text.chars().count() <= max && !text.chars().any(char::is_control);
    sa_net::resources::valid_pack_id(&e.id)
        && !e.name.trim().is_empty()
        && short(&e.name, 48)
        && short(&e.author, 48)
        && short(&e.description, 300)
        && !e.version.trim().is_empty()
        && short(&e.version, 24)
        && !e.license.trim().is_empty()
        && short(&e.license, 64)
        && e.kind == sa_net::market::Kind::World
        && match &e.price {
            Some(price) => price.valid(),
            None => {
                e.download.starts_with("https://")
                    && e.download.len() <= 300
                    && e.sha256.len() == 64
                    && e.sha256.bytes().all(|b| b.is_ascii_hexdigit())
                    && e.bytes > 0
                    && e.bytes <= MAX_ZIP_BYTES
            }
        }
        && sa_net::market::valid_previews(&e.previews)
        && e.cover
            .as_ref()
            .is_none_or(|c| c.starts_with("https://") && c.len() <= 300)
        && e.tags.len() <= 5
        && e.tags.iter().all(|t| short(t, 20))
        && e.age_rating.is_none_or(|rating| matches!(rating, 3 | 7 | 12 | 16 | 18))
        && e.content_descriptors.len() <= 9
        && e.content_descriptors.iter().all(|d| {
            matches!(d.as_str(), "violence" | "fear" | "bad-language" | "sex-nudity" | "drugs" | "gambling" | "discrimination" | "user-interaction" | "in-game-purchases")
        })
}

/// The worlds in a list, with its own `featured` picks marked.
#[cfg(test)]
fn parse(data: &[u8]) -> Result<Vec<Entry>, String> {
    let (worlds, featured) = parse_list(data)?;
    Ok(mark_featured(worlds, &featured))
}
fn parse_list(data: &[u8]) -> Result<(Vec<Entry>, Vec<String>), String> {
    let list: List =
        serde_json::from_slice(data).map_err(|e| format!("The world list is not valid: {e}"))?;
    if list.version != 1 {
        return Err("The world list needs a newer SARE Client.".into());
    }
    let mut seen = std::collections::HashSet::new();
    let worlds = list
        .worlds
        .into_iter()
        .map(|e| e.for_sare(env!("CARGO_PKG_VERSION")))
        .filter(valid)
        .filter(|e| seen.insert(e.id.clone()))
        .take(MAX_WORLDS)
        .collect();
    Ok((worlds, list.featured))
}
/// Rank the worlds whose ids are in `featured`, in that order, up to
/// [`MAX_FEATURED`]. Ids with no world in the list are skipped.
fn mark_featured(mut worlds: Vec<Entry>, featured: &[String]) -> Vec<Entry> {
    for world in &mut worlds {
        world.featured = None;
    }
    let mut rank = 0;
    for id in featured {
        if rank == MAX_FEATURED {
            break;
        }
        if let Some(world) = worlds
            .iter_mut()
            .find(|w| &w.id == id && w.featured.is_none())
        {
            world.featured = Some(rank);
            rank += 1;
        }
    }
    worlds
}
/// The Featured shelf: the ranked worlds, first pick first.
pub fn featured(worlds: &[Entry]) -> Vec<&Entry> {
    let mut shelf: Vec<&Entry> = worlds.iter().filter(|w| w.featured.is_some()).collect();
    shelf.sort_by_key(|w| w.featured);
    shelf
}

fn agent(timeout: u64) -> ureq::Agent {
    ureq::Agent::config_builder()
        .https_only(true)
        .timeout_global(Some(Duration::from_secs(timeout)))
        .max_redirects(5)
        .build()
        .into()
}
fn download(source: &str, limit: u64, timeout: u64) -> Result<Vec<u8>, String> {
    download_counted(source, limit, timeout, &AtomicU64::new(0))
}
/// [`download`], adding each received byte to `received` as it arrives so
/// the client can show progress.
fn download_counted(
    source: &str,
    limit: u64,
    timeout: u64,
    received: &AtomicU64,
) -> Result<Vec<u8>, String> {
    if !source.starts_with("https://") {
        let data = std::fs::read(source).map_err(|e| format!("Could not read {source}: {e}"))?;
        received.store(data.len() as u64, Ordering::Relaxed);
        return Ok(data);
    }
    let mut response = agent(timeout)
        .get(source)
        .call()
        .map_err(|e| format!("Download failed: {e}"))?;
    let mut reader = response.body_mut().with_config().limit(limit).reader();
    let mut data = Vec::new();
    let mut chunk = vec![0u8; 64 * 1024];
    loop {
        let n = reader
            .read(&mut chunk)
            .map_err(|e| format!("Download failed: {e}"))?;
        if n == 0 {
            return Ok(data);
        }
        data.extend_from_slice(&chunk[..n]);
        received.fetch_add(n as u64, Ordering::Relaxed);
    }
}

pub fn source() -> String {
    std::env::var("SARE_WORLD_LIST")
        .ok()
        .filter(|s| !s.trim().is_empty())
        .unwrap_or_else(|| LIST_URL.into())
}
/// The list at `source`; for the default list, the published catalog too,
/// after it. A published world never hides a community one with its id,
/// and a published catalog that does not load yet is left out.
/// Only the list at `source` picks Featured worlds; its picks may be
/// published worlds too. The published catalog's own picks are ignored, so
/// the shelf is always chosen by people in the community list.
pub fn load(source: &str) -> Result<Vec<Entry>, String> {
    let (mut worlds, featured) = parse_list(&download(source, MAX_LIST_BYTES, 15)?)?;
    if source == LIST_URL {
        if let Ok((published, _)) =
            download(PUBLISHED_URL, MAX_LIST_BYTES, 15).and_then(|d| parse_list(&d))
        {
            worlds = merge(without_owners(worlds), published);
            return Ok(mark_featured(worlds, &featured));
        }
    }
    Ok(mark_featured(without_owners(worlds), &featured))
}
/// Only the published catalog can say which SARE ID made a world, so an
/// owner in the community list (or any other list) is dropped.
fn without_owners(mut worlds: Vec<Entry>) -> Vec<Entry> {
    for world in &mut worlds {
        world.owner.clear();
    }
    worlds
}

/// Who made a world, as Discover credits them.
#[derive(Clone, Debug, PartialEq)]
pub struct Creator {
    /// Groups a creator's worlds: `id:<owner>` for worlds published with a
    /// SARE ID, `name:<author, lowercase>` for the community list's.
    pub key: String,
    pub name: String,
    /// Published from SARE Studio, so every world under this key really
    /// comes from the same SARE ID (two people can share a name).
    pub verified: bool,
}
pub fn creator(world: &Entry) -> Option<Creator> {
    let name = world.author.trim();
    if valid_owner(&world.owner) {
        let name = if name.is_empty() {
            "Unnamed creator"
        } else {
            name
        };
        return Some(Creator {
            key: format!("id:{}", world.owner),
            name: name.to_string(),
            verified: true,
        });
    }
    (!name.is_empty()).then(|| Creator {
        key: format!("name:{}", name.to_lowercase()),
        name: name.to_string(),
        verified: false,
    })
}
fn valid_owner(owner: &str) -> bool {
    owner.len() == 32
        && owner
            .bytes()
            .all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
}
/// Every world credited to `key`, in list order.
pub fn by_creator<'a>(worlds: &'a [Entry], key: &str) -> Vec<&'a Entry> {
    worlds
        .iter()
        .filter(|w| creator(w).is_some_and(|c| c.key == key))
        .collect()
}
/// The published worlds of the SARE ID with this owner tag.
pub fn by_owner<'a>(worlds: &'a [Entry], owner: &str) -> Vec<&'a Entry> {
    by_creator(worlds, &format!("id:{owner}"))
}
fn merge(mut worlds: Vec<Entry>, published: Vec<Entry>) -> Vec<Entry> {
    for entry in published {
        if worlds.len() < MAX_WORLDS && !worlds.iter().any(|w| w.id == entry.id) {
            worlds.push(entry);
        }
    }
    worlds
}

/// How a catalog world relates to what is in `content/`.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum State {
    NotInstalled,
    Installed,
    /// Installed from the catalog, and the catalog has another version.
    Update,
    /// A world of the player's own uses this id; the catalog leaves it alone.
    Conflict,
}
pub fn state(entry: &Entry, content: &Path) -> State {
    let folder = content.join(&entry.id);
    if !folder.join(sa_scene::content_pack::MANIFEST).is_file() {
        return State::NotInstalled;
    }
    match std::fs::read_to_string(folder.join(MARKER)) {
        Ok(hash) if hash.trim() == entry.sha256 => State::Installed,
        Ok(_) => State::Update,
        Err(_) => State::Conflict,
    }
}

/// A world past this client's limits. The catalog only lists worlds that fit
/// the newest SARE, so the client is the old one.
const NEWER: &str =
    "This world needs a newer version of SARE. Update SARE under Settings, then try again.";

/// Unpack `zip` into `target`. The world may sit at the archive's root or
/// in one top folder; anything outside that folder is ignored.
fn unpack(zip: &[u8], target: &Path) -> Result<(), String> {
    let mut archive = zip::ZipArchive::new(std::io::Cursor::new(zip))
        .map_err(|e| format!("The download is not a ZIP: {e}"))?;
    if archive.len() > MAX_ENTRIES {
        return Err(NEWER.into());
    }
    let mut names = Vec::new();
    for i in 0..archive.len() {
        let file = archive.by_index(i).map_err(|e| e.to_string())?;
        let Some(path) = file.enclosed_name() else {
            return Err("The ZIP has a file outside its folder.".into());
        };
        names.push((path, file.is_dir()));
    }
    let manifest = Path::new(sa_scene::content_pack::MANIFEST);
    let root = if names.iter().any(|(p, _)| p == manifest) {
        PathBuf::new()
    } else {
        // Exactly one top folder may hold the world's content.json.
        let mut tops: Vec<PathBuf> = names
            .iter()
            .filter(|(p, _)| p.components().count() == 2 && p.ends_with(manifest))
            .filter_map(|(p, _)| p.parent().map(Path::to_path_buf))
            .collect();
        tops.dedup();
        match tops.as_slice() {
            [top] => top.clone(),
            [] => return Err("The ZIP has no content.json.".into()),
            _ => return Err("The ZIP holds more than one world.".into()),
        }
    };
    let mut total = 0_u64;
    for (i, (path, is_dir)) in names.into_iter().enumerate() {
        let Ok(relative) = path.strip_prefix(&root) else {
            continue;
        };
        if relative.as_os_str().is_empty() {
            continue;
        }
        let out = target.join(relative);
        if is_dir {
            std::fs::create_dir_all(&out).map_err(|e| e.to_string())?;
            continue;
        }
        if let Some(parent) = out.parent() {
            std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
        }
        let file = archive.by_index(i).map_err(|e| e.to_string())?;
        let mut data = Vec::new();
        // Count what is really unpacked, not what the archive claims.
        file.take(MAX_UNPACKED_BYTES - total + 1)
            .read_to_end(&mut data)
            .map_err(|e| e.to_string())?;
        total += data.len() as u64;
        if total > MAX_UNPACKED_BYTES {
            return Err(NEWER.into());
        }
        std::fs::write(&out, data).map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// The price Discover sells `entry` at today, such as `49 kr`, or `None`
/// when it has none in a currency Checkout offers (decision 6: NOK only).
pub fn for_sale(entry: &Entry) -> Option<String> {
    let price = entry.price.as_ref()?;
    sa_net::market::SELLING_CURRENCIES
        .iter()
        .find_map(|&currency| price.get(currency).map(|a| currency.format(a)))
}
/// The bought copy of a paid `entry`, installed like a free world from the
/// directory's short-lived `link`.
pub fn bought(entry: &Entry, link: &sa_net::market::DownloadLink) -> Entry {
    Entry {
        price: None,
        download: link.url.clone(),
        sha256: link.sha256.clone(),
        bytes: link.bytes,
        version: link.version.clone(),
        ..entry.clone()
    }
}

/// Download, check and install `entry` into `content/<id>`.
#[cfg(test)]
pub fn install(entry: &Entry, content: &Path) -> Result<PathBuf, String> {
    install_counted(entry, content, &AtomicU64::new(0))
}
/// [`install`], counting downloaded bytes into `received` for a progress bar.
pub fn install_counted(
    entry: &Entry,
    content: &Path,
    received: &AtomicU64,
) -> Result<PathBuf, String> {
    if entry.price.is_some() {
        return Err(format!("Buy {} first.", entry.name));
    }
    if state(entry, content) == State::Conflict {
        return Err(format!(
            "You already have a world with the id \"{}\". Rename or remove that folder first.",
            entry.id
        ));
    }
    let zip = download_counted(&entry.download, entry.bytes + 1, 600, received)?;
    if zip.len() as u64 != entry.bytes || format!("{:x}", Sha256::digest(&zip)) != entry.sha256 {
        return Err("The download does not match the catalog (size or SHA-256).".into());
    }
    std::fs::create_dir_all(content).map_err(|e| e.to_string())?;
    let staging = content.join(format!(".{}-installing", entry.id));
    let _ = std::fs::remove_dir_all(&staging);
    std::fs::create_dir(&staging).map_err(|e| e.to_string())?;
    let result = (|| {
        unpack(&zip, &staging)?;
        let manifest = sa_scene::content_pack::Manifest::read(&staging)
            .map_err(|e| format!("The world does not open: {e:#}"))?;
        if manifest.id != entry.id {
            return Err(format!(
                "The world's content.json says \"{}\", not \"{}\".",
                manifest.id, entry.id
            ));
        }
        std::fs::write(staging.join(MARKER), &entry.sha256).map_err(|e| e.to_string())?;
        let folder = content.join(&entry.id);
        if folder.exists() {
            // Only a catalog install gets here (`Conflict` was refused).
            std::fs::remove_dir_all(&folder).map_err(|e| e.to_string())?;
        }
        std::fs::rename(&staging, &folder).map_err(|e| e.to_string())?;
        Ok(folder)
    })();
    if result.is_err() {
        let _ = std::fs::remove_dir_all(&staging);
    }
    result
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Write;

    struct Temp(PathBuf);
    impl Temp {
        fn new(name: &str) -> Self {
            let path = std::env::temp_dir().join(format!(
                "sare-world-catalog-{name}-{}-{}",
                std::process::id(),
                std::time::SystemTime::now()
                    .duration_since(std::time::UNIX_EPOCH)
                    .unwrap()
                    .as_nanos()
            ));
            std::fs::create_dir_all(&path).unwrap();
            Self(path)
        }
    }
    impl Drop for Temp {
        fn drop(&mut self) {
            let _ = std::fs::remove_dir_all(&self.0);
        }
    }

    fn zip(files: &[(&str, &[u8])]) -> Vec<u8> {
        let mut out = zip::ZipWriter::new(std::io::Cursor::new(Vec::new()));
        for (name, data) in files {
            out.start_file(*name, zip::write::SimpleFileOptions::default())
                .unwrap();
            out.write_all(data).unwrap();
        }
        out.finish().unwrap().into_inner()
    }
    const MANIFEST: &[u8] = br#"{"id":"hill-race","name":"Hill Race","version":"1.0.0","license":"CC0-1.0","world":{"scene":"world.glb","spawn":[0,0,1]}}"#;
    fn entry(zip_path: &Path, data: &[u8]) -> Entry {
        Entry {
            id: "hill-race".into(),
            name: "Hill Race".into(),
            author: "Sam".into(),
            description: String::new(),
            version: "1.0.0".into(),
            license: "CC0-1.0".into(),
            download: zip_path.to_string_lossy().into(),
            sha256: format!("{:x}", Sha256::digest(data)),
            bytes: data.len() as u64,
            cover: None,
            tags: Vec::new(),
            owner: String::new(),
            price: None,
            kind: Default::default(),
            previews: Vec::new(),
            featured: None,
            newer: None,
        }
    }

    #[test]
    fn priced_worlds_are_listed_but_never_downloaded() {
        let list = r#"{"version":1,"worlds":[
            {"id":"paid","name":"Paid","version":"1","license":"SARE Standard","price":{"nok":4900,"eur":449},"previews":["https://x/1.png"]},
            {"id":"cheap","name":"Too cheap","version":"1","license":"MIT","price":{"nok":500}},
            {"id":"script","name":"A script","version":"1","license":"MIT","kind":"script","price":{"usd":499}},
            {"id":"nolink","name":"Free, no link","version":"1","license":"MIT"}
        ]}"#;
        let worlds = parse(list.as_bytes()).unwrap();
        let ids: Vec<_> = worlds.iter().map(|w| w.id.as_str()).collect();
        // Out-of-range prices, other kinds and free worlds without a
        // download are dropped.
        assert_eq!(ids, ["paid"]);
        assert_eq!(worlds[0].price.unwrap().label(), "49 kr · €4.49");
        let temp = Temp::new("priced");
        let err = install(&worlds[0], &temp.0).unwrap_err();
        assert!(err.contains("Buy Paid first"), "{err}");
        assert!(!temp.0.join("paid").exists());
        // Sold in NOK only for now; a euro-only price is not for sale yet.
        assert_eq!(for_sale(&worlds[0]).unwrap(), "49 kr");
        let mut euro = worlds[0].clone();
        euro.price = Some(sa_net::market::Price {
            nok: None,
            eur: Some(449),
            usd: None,
        });
        assert_eq!(for_sale(&euro), None);
        // The bought copy installs like a free world from the private link.
        let link = sa_net::market::DownloadLink {
            url: "https://bucket.example/paid.zip".into(),
            sha256: "c".repeat(64),
            bytes: 99,
            version: "2".into(),
            expires: 1,
        };
        let copy = bought(&worlds[0], &link);
        assert_eq!(copy.price, None);
        assert_eq!(
            (copy.download.as_str(), copy.bytes),
            (link.url.as_str(), 99)
        );
        assert_eq!((copy.version.as_str(), copy.name.as_str()), ("2", "Paid"));
    }

    #[test]
    fn the_community_list_picks_featured_worlds_in_its_order() {
        let temp = Temp::new("featured");
        let world = |id: &str| {
            format!(
                r#"{{"id":"{id}","name":"{id}","version":"1","license":"CC0-1.0","download":"https://x/{id}.zip","sha256":"{}","bytes":1,"featured":true}}"#,
                "a".repeat(64)
            )
        };
        let list = format!(
            r#"{{"version":1,"featured":["c","missing","a","c"],"worlds":[{},{},{}]}}"#,
            world("a"),
            world("b"),
            world("c")
        );
        let path = temp.0.join("worlds.json");
        std::fs::write(&path, &list).unwrap();
        let worlds = load(&path.to_string_lossy()).unwrap();
        let shelf: Vec<&str> = featured(&worlds).iter().map(|w| w.id.as_str()).collect();
        // Unknown and repeated ids are skipped; an entry cannot feature itself.
        assert_eq!(shelf, ["c", "a"]);
        assert_eq!(worlds.iter().find(|w| w.id == "b").unwrap().featured, None);
        // A published catalog's picks never count.
        let published = merge(Vec::new(), parse_list(list.as_bytes()).unwrap().0);
        assert!(featured(&published).is_empty());
        // At most MAX_FEATURED picks.
        let many: Vec<String> = (0..20).map(|i| format!("w{i}")).collect();
        let entries = many
            .iter()
            .map(|id| Entry {
                id: id.clone(),
                ..entry(Path::new("https://x/a.zip"), b"zip")
            })
            .collect();
        assert_eq!(featured(&mark_featured(entries, &many)).len(), MAX_FEATURED);
    }

    #[test]
    fn published_worlds_follow_and_never_hide_community_ones() {
        let world = |id: &str, name: &str| Entry {
            id: id.into(),
            name: name.into(),
            ..entry(Path::new("https://x/a.zip"), b"zip")
        };
        let merged = merge(
            vec![world("a", "Community A")],
            vec![world("a", "Published A"), world("b", "Published B")],
        );
        let names: Vec<_> = merged.iter().map(|w| w.name.as_str()).collect();
        assert_eq!(names, ["Community A", "Published B"]);
        // The published catalog's own fields; a bad cover drops the entry.
        let good = r#"{"id":"a","name":"A","version":"1","license":"MIT","download":"https://x/a.zip","sha256":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA","bytes":10,"cover":"https://x/a.png","tags":["racing"],"owner":"ff","published":1}"#;
        let list = format!(
            r#"{{"version":1,"worlds":[{good},{}]}}"#,
            good.replace("\"a\"", "\"b\"")
                .replace("https://x/a.png", "http://x/a.png")
        );
        let entries = parse(list.as_bytes()).unwrap();
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].cover.as_deref(), Some("https://x/a.png"));
        assert_eq!(entries[0].tags, ["racing"]);
    }

    #[test]
    fn creators_group_by_sare_id_and_names_cannot_borrow_one() {
        let alice = "a".repeat(32);
        let world = |id: &str, author: &str, owner: &str| Entry {
            id: id.into(),
            author: author.into(),
            owner: owner.into(),
            ..entry(Path::new("https://x/a.zip"), b"zip")
        };
        let worlds = vec![
            world("a", "Alice", &alice),
            world("b", "Alice (new name)", &alice),
            // Same name, other SARE ID: not Alice's.
            world("c", "Alice", &"b".repeat(32)),
            // Community list: grouped by name, not verified.
            world("d", "Bob", ""),
            world("e", " bob ", ""),
            world("f", "", ""),
            world("g", "Bad owner", "zz"),
        ];
        let c = creator(&worlds[0]).unwrap();
        assert!(c.verified);
        let ids = |list: Vec<&Entry>| list.iter().map(|w| w.id.clone()).collect::<Vec<_>>();
        assert_eq!(ids(by_creator(&worlds, &c.key)), ["a", "b"]);
        assert_eq!(ids(by_owner(&worlds, &alice)), ["a", "b"]);
        let bob = creator(&worlds[3]).unwrap();
        assert!(!bob.verified);
        assert_eq!(ids(by_creator(&worlds, &bob.key)), ["d", "e"]);
        assert_eq!(creator(&worlds[5]), None);
        assert!(!creator(&worlds[6]).unwrap().verified);
        // Only the published catalog may name an owner.
        let dir = Temp::new("owners");
        let list = dir.0.join("worlds.json");
        let good = r#"{"id":"a","name":"A","version":"1","license":"MIT","download":"https://x/a.zip","sha256":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA","bytes":10,"owner":"OWNER"}"#;
        std::fs::write(
            &list,
            format!(
                r#"{{"version":1,"worlds":[{}]}}"#,
                good.replace("OWNER", &alice)
            ),
        )
        .unwrap();
        let loaded = load(list.to_str().unwrap()).unwrap();
        assert_eq!(loaded[0].owner, "");
    }

    #[test]
    fn lists_keep_only_complete_https_entries() {
        let good = r#"{"id":"a","name":"A","version":"1","license":"MIT","download":"https://x/a.zip","sha256":"AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA","bytes":10}"#;
        let list = format!(
            r#"{{"version":1,"worlds":[{good},{},{}, {}]}}"#,
            good.replace("https://", "http://")
                .replace("\"a\"", "\"b\""),
            good.replace("\"bytes\":10", "\"bytes\":0")
                .replace("\"a\"", "\"c\""),
            good,
        );
        let entries = parse(list.as_bytes()).unwrap();
        assert_eq!(entries.len(), 1);
        assert_eq!(entries[0].id, "a");
    }

    #[test]
    fn a_newer_version_waits_for_a_sare_that_can_run_it() {
        let world = Entry {
            newer: Some(Newer {
                sare: "0.94.0".into(),
                version: "2".into(),
                download: "https://x/2.zip".into(),
                sha256: "b".repeat(64),
                bytes: 20,
            }),
            ..entry(std::path::Path::new("a.zip"), b"old")
        };
        let seen = |sare| world.clone().for_sare(sare);
        assert_eq!(seen("0.93.9").version, world.version);
        assert_eq!(seen("0.9.0").version, world.version);
        for sare in ["0.94.0", "0.100.0", "1.0.0"] {
            let seen = seen(sare);
            assert_eq!((seen.version.as_str(), seen.bytes), ("2", 20));
            assert_eq!(seen.download, "https://x/2.zip");
        }
    }

    #[test]
    fn worlds_install_update_and_never_replace_the_players_own() {
        let (temp, content) = (Temp::new("files"), Temp::new("content"));
        // Packed inside a top folder, with a stray file outside it.
        let data = zip(&[
            ("Hill Race/content.json", MANIFEST),
            ("Hill Race/world.glb", b"glb"),
            ("readme.txt", b"outside"),
        ]);
        let path = temp.0.join("hill.zip");
        std::fs::write(&path, &data).unwrap();
        let world = entry(&path, &data);
        assert_eq!(state(&world, &content.0), State::NotInstalled);
        let received = AtomicU64::new(0);
        let folder = install_counted(&world, &content.0, &received).unwrap();
        assert_eq!(
            received.load(Ordering::Relaxed),
            world.bytes,
            "progress reaches the size"
        );
        assert_eq!(std::fs::read(folder.join("world.glb")).unwrap(), b"glb");
        assert!(!folder.join("readme.txt").exists());
        assert_eq!(state(&world, &content.0), State::Installed);

        // A new catalog version replaces the catalog install.
        let data2 = zip(&[("content.json", MANIFEST), ("world.glb", b"glb2")]);
        let path2 = temp.0.join("hill2.zip");
        std::fs::write(&path2, &data2).unwrap();
        let world2 = entry(&path2, &data2);
        assert_eq!(state(&world2, &content.0), State::Update);
        install(&world2, &content.0).unwrap();
        assert_eq!(std::fs::read(folder.join("world.glb")).unwrap(), b"glb2");

        // The player's own world with that id is never touched.
        std::fs::remove_file(folder.join(MARKER)).unwrap();
        assert_eq!(state(&world, &content.0), State::Conflict);
        assert!(install(&world, &content.0).is_err());
        assert_eq!(std::fs::read(folder.join("world.glb")).unwrap(), b"glb2");
    }

    #[test]
    fn bad_downloads_leave_nothing_behind() {
        let (temp, content) = (Temp::new("bad"), Temp::new("bad-content"));
        let data = zip(&[("content.json", MANIFEST)]);
        let path = temp.0.join("w.zip");
        std::fs::write(&path, &data).unwrap();
        let mut wrong_hash = entry(&path, &data);
        wrong_hash.sha256 = "0".repeat(64);
        assert!(install(&wrong_hash, &content.0).is_err());
        let other = zip(&[(
            "content.json",
            &br#"{"id":"other","name":"O","version":"1","license":"MIT","world":{"scene":"w.glb","spawn":[0,0,1]}}"#[..],
        )]);
        std::fs::write(&path, &other).unwrap();
        assert!(install(&entry(&path, &other), &content.0).is_err());
        assert_eq!(std::fs::read_dir(&content.0).unwrap().count(), 0);
    }

    #[test]
    fn the_bundled_list_parses() {
        parse(include_bytes!("../../../../community/worlds.json")).unwrap();
    }
}
