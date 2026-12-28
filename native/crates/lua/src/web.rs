//! Web pages a resource draws over the game (`ui_page`, FiveM's NUI): the
//! files of a page packed into parts that travel and are cached by SHA-256.
//!
//! A part is a line of JSON, `[["html/index.html", 512], …]`, and then the
//! files' bytes in that order. Nobody unpacks a part to files of its own, so a
//! path in it can never lead out of anywhere.
use serde_json::{json, Value as Json};

/// As large as `sa_net` lets one download be.
pub const MAX_PART: usize = 8 * 1024 * 1024;
/// The parts of one page: 64 MB.
pub const MAX_PARTS: usize = 8;
const MAX_FILES: usize = 4096;

/// Packs files into as few parts as they fit in. The second list names the
/// files that were left out because they are too large.
pub fn pack(files: Vec<(String, Vec<u8>)>) -> (Vec<Vec<u8>>, Vec<String>) {
    let (mut parts, mut left_out) = (Vec::new(), Vec::new());
    let mut open: Vec<(String, Vec<u8>)> = Vec::new();
    let mut size = 2;
    for (path, bytes) in files {
        // The JSON around a path and its size, with every byte escaped.
        let needs = path.len() * 6 + bytes.len() + 32;
        if needs + 2 > MAX_PART {
            left_out.push(path);
            continue;
        }
        if size + needs > MAX_PART || open.len() == MAX_FILES {
            parts.push(part(&open));
            open.clear();
            size = 2;
        }
        if parts.len() == MAX_PARTS {
            left_out.push(path);
            continue;
        }
        size += needs;
        open.push((path, bytes));
    }
    if !open.is_empty() {
        parts.push(part(&open));
    }
    (parts, left_out)
}
fn part(files: &[(String, Vec<u8>)]) -> Vec<u8> {
    let list: Vec<Json> = files.iter().map(|(p, b)| json!([p, b.len()])).collect();
    let mut out = Json::Array(list).to_string().into_bytes();
    out.push(b'\n');
    for (_, bytes) in files {
        out.extend_from_slice(bytes);
    }
    out
}

/// A page the server announced: its address in the resource and its parts.
#[derive(Clone, Debug, PartialEq)]
pub struct Page {
    pub resource: String,
    pub page: String,
    pub parts: Vec<String>,
}
impl Page {
    /// Reads the server's announcement, `[resource, page, [sha256, …]]`.
    pub fn parse(args: &[Json]) -> Option<Self> {
        let resource = args.first()?.as_str()?;
        let page = args.get(1)?.as_str()?;
        let parts: Vec<String> = args
            .get(2)?
            .as_array()?
            .iter()
            .filter_map(|sha| Some(sha.as_str()?.to_string()))
            .collect();
        let sha =
            |s: &String| s.len() == 64 && s.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'));
        (crate::bundle::valid_resource_name(resource)
            && page.len() <= 256
            && (1..=MAX_PARTS).contains(&parts.len())
            && parts.iter().all(sha))
        .then(|| Self {
            resource: resource.into(),
            page: page.into(),
            parts,
        })
    }
}

/// What the game's own web view has to do.
#[derive(Clone, Debug, PartialEq)]
pub enum Order {
    Open(Page),
    Close(String),
    /// `SendNUIMessage`: JSON for the resource's page.
    Message {
        resource: String,
        json: String,
    },
    /// The answer to a request the page made.
    Reply {
        id: u64,
        json: String,
    },
}

/// Which pages want the mouse and keyboard (`SetNuiFocus`).
#[derive(Clone, Debug, Default)]
pub struct Focus {
    /// Resource and whether it wants the cursor, the newest last.
    pages: Vec<(String, bool)>,
    /// `SetNuiFocusKeepInput`: the game hears the keys as well.
    pub keep_input: bool,
}
impl Focus {
    pub fn set(&mut self, resource: &str, focus: bool, cursor: bool) {
        self.pages.retain(|(r, _)| r != resource);
        if focus || cursor {
            self.pages.push((resource.into(), cursor));
        } else if self.pages.is_empty() {
            self.keep_input = false;
        }
    }
    /// The page that hears the keyboard.
    pub fn page(&self) -> Option<&str> {
        self.pages.last().map(|(r, _)| r.as_str())
    }
    pub fn cursor(&self) -> bool {
        self.pages.iter().any(|(_, cursor)| *cursor)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn files_are_packed_in_parts_that_can_be_sent() {
        let big = MAX_PART / 2;
        let (parts, left_out) = pack(vec![
            ("web/index.html".into(), b"<html>".to_vec()),
            ("web/a.png".into(), vec![1; big]),
            ("web/b.png".into(), vec![2; big]),
            ("web/film.webm".into(), vec![3; MAX_PART]),
        ]);
        assert_eq!(left_out, ["web/film.webm"]);
        assert_eq!(parts.len(), 2);
        assert!(parts.iter().all(|p| p.len() <= MAX_PART));
        assert!(parts[0].starts_with(b"[[\"web/index.html\",6],[\"web/a.png\","));
        assert!(parts[0].windows(7).any(|w| w == b"\n<html>"));
    }
    #[test]
    fn announcements_are_checked() {
        let sha = "a".repeat(64);
        let page = Page::parse(&[json!("phone"), json!("web/index.html"), json!([sha])]).unwrap();
        assert_eq!(page.parts[0], sha);
        assert!(Page::parse(&[json!("../x"), json!("a.html"), json!([sha])]).is_none());
        assert!(Page::parse(&[json!("phone"), json!("a.html"), json!(["../../x"])]).is_none());
        assert!(Page::parse(&[json!("phone"), json!("a.html"), json!([])]).is_none());
    }
    #[test]
    fn the_newest_page_has_the_keyboard() {
        let mut focus = Focus::default();
        focus.set("phone", true, true);
        focus.set("shop", true, false);
        focus.keep_input = true;
        assert_eq!((focus.page(), focus.cursor()), (Some("shop"), true));
        focus.set("shop", false, false);
        assert_eq!((focus.page(), focus.keep_input), (Some("phone"), true));
        focus.set("phone", false, false);
        assert_eq!(
            (focus.page(), focus.cursor(), focus.keep_input),
            (None, false, false)
        );
    }
}
