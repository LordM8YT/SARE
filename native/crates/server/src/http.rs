//! `PerformHttpRequest` for server scripts. Every request runs on its own
//! thread; its answer goes back to the resource on the next server frame, so
//! a slow web service never holds the server up.
use crate::{
    monitor::{self, Cause},
    script::{self, Shared},
};
use mlua::{Function, Lua, Table};
use std::{
    collections::HashMap,
    sync::mpsc,
    thread,
    time::{Duration, Instant},
};
use ureq::http;

const TIMEOUT: Duration = Duration::from_secs(30);
/// Requests one resource may have under way.
const MAX_WAITING: usize = 32;
/// Largest body, both ways.
const MAX_BODY: usize = 16 * 1024 * 1024;

pub struct Request {
    pub url: String,
    pub method: String,
    pub body: Vec<u8>,
    pub headers: Vec<(String, String)>,
    pub redirects: bool,
}
#[derive(Default)]
struct Answer {
    /// 0 when there was no answer from the other side.
    status: u16,
    body: Vec<u8>,
    headers: Vec<(String, Vec<u8>)>,
    error: Option<String>,
}

pub struct Http {
    next: u64,
    /// Requests under way: who asked.
    waiting: HashMap<u64, String>,
    sender: mpsc::Sender<(u64, Answer)>,
    answers: mpsc::Receiver<(u64, Answer)>,
}
impl Default for Http {
    fn default() -> Self {
        let (sender, answers) = mpsc::channel();
        Self {
            next: 0,
            waiting: HashMap::new(),
            sender,
            answers,
        }
    }
}
impl Http {
    /// Starts a request and returns its number. What is wrong with it comes
    /// back as an answer too, so scripts have one place to look.
    pub fn begin(&mut self, resource: &str, request: Request, allowed: Option<&str>) -> u64 {
        self.next += 1;
        let id = self.next;
        let busy = self.waiting.values().filter(|r| *r == resource).count();
        self.waiting.insert(id, resource.into());
        let refused = if busy >= MAX_WAITING {
            Some(format!("{MAX_WAITING} requests are already under way"))
        } else {
            refusal(&request, allowed)
        };
        let sender = self.sender.clone();
        let started = match refused {
            Some(why) => Err(why),
            None => {
                let sender = sender.clone();
                thread::Builder::new()
                    .name("script-http".into())
                    .spawn(move || {
                        let _ = sender.send((id, perform(request)));
                    })
                    .map(|_| ())
                    .map_err(|e| e.to_string())
            }
        };
        if let Err(why) = started {
            let _ = sender.send((id, failed(why)));
        }
        id
    }
    /// The resource stopped: nobody waits for its answers any more.
    pub fn forget(&mut self, resource: &str) {
        self.waiting.retain(|_, r| r != resource);
    }
}

fn failed(why: String) -> Answer {
    Answer {
        error: Some(why),
        ..Answer::default()
    }
}

/// `sv_httpAllow` lists the hosts scripts may reach, with their subdomains.
/// Not set: every host. `off`: none.
fn refusal(request: &Request, allowed: Option<&str>) -> Option<String> {
    let uri: http::Uri = match request.url.parse() {
        Ok(uri) => uri,
        Err(_) => return Some("The address is not a valid URL".into()),
    };
    if !matches!(uri.scheme_str(), Some("http" | "https")) {
        return Some("The address must start with http:// or https://".into());
    }
    if request.body.len() > MAX_BODY {
        return Some("The body is larger than 16 MiB".into());
    }
    let allowed = allowed.map(str::trim).filter(|a| !a.is_empty())?;
    let host = uri.host().unwrap_or("").to_ascii_lowercase();
    let known = allowed
        .split([' ', ','])
        .filter(|entry| !entry.is_empty())
        .any(|entry| {
            let entry = entry.to_ascii_lowercase();
            host == entry
                || host
                    .strip_suffix(entry.as_str())
                    .is_some_and(|rest| rest.ends_with('.'))
        });
    (!known).then(|| format!("sv_httpAllow does not list {host}"))
}

fn perform(request: Request) -> Answer {
    ask(request).unwrap_or_else(failed)
}
fn ask(request: Request) -> Result<Answer, String> {
    let agent: ureq::Agent = ureq::Agent::config_builder()
        .http_status_as_error(false)
        .allow_non_standard_methods(true)
        .timeout_global(Some(TIMEOUT))
        .max_redirects(if request.redirects { 5 } else { 0 })
        .max_redirects_will_error(false)
        .user_agent(concat!("SARE-Server/", env!("CARGO_PKG_VERSION")))
        .build()
        .into();
    let mut builder = http::Request::builder()
        .method(request.method.as_str())
        .uri(&request.url);
    for (name, value) in &request.headers {
        builder = builder.header(name, value);
    }
    let sends = !request.body.is_empty() || matches!(&*request.method, "POST" | "PUT" | "PATCH");
    let response = if sends {
        let request = builder.body(request.body).map_err(|e| e.to_string())?;
        agent.run(request)
    } else {
        let request = builder.body(()).map_err(|e| e.to_string())?;
        agent.run(request)
    };
    let mut response = response.map_err(|e| e.to_string())?;
    let status = response.status();
    let headers = response
        .headers()
        .iter()
        .map(|(name, value)| (name.to_string(), value.as_bytes().to_vec()))
        .collect();
    let body = response
        .body_mut()
        .with_config()
        .limit(MAX_BODY as u64)
        .read_to_vec()
        .map_err(|e| e.to_string())?;
    let bad = status.is_client_error() || status.is_server_error();
    Ok(Answer {
        status: status.as_u16(),
        body,
        headers,
        error: bad.then(|| format!("HTTP {status}")),
    })
}

/// Hands finished requests to the resources that asked.
pub fn tick(shared: &Shared) {
    let begun = Instant::now();
    // The rest waits for the next frame when many come at once.
    while begun.elapsed() < Duration::from_millis(5) {
        let (resource, lua, id, answer) = {
            let mut state = shared.borrow_mut();
            let Ok((id, answer)) = state.http.answers.try_recv() else {
                return;
            };
            let Some(resource) = state.http.waiting.remove(&id) else {
                continue;
            };
            let Some(lua) = state.resources.get(&resource).and_then(|r| r.lua.clone()) else {
                continue;
            };
            (resource, lua, id, answer)
        };
        let result = monitor::enter(shared, &resource, Cause::Callback, || {
            give(&lua, id, &answer)
        });
        if let Err(error) = result {
            script::report_error(shared, &resource, error);
        }
    }
}
fn give(lua: &Lua, id: u64, answer: &Answer) -> mlua::Result<()> {
    let headers = lua.create_table()?;
    for (name, value) in &answer.headers {
        let value = lua.create_string(value)?;
        match headers.get::<mlua::Value>(name.as_str())? {
            mlua::Value::Nil => headers.set(name.as_str(), value)?,
            // Sent more than once, such as set-cookie: a list.
            mlua::Value::Table(list) => list.push(value)?,
            first => {
                let list: Table = lua.create_sequence_from([first])?;
                list.push(value)?;
                headers.set(name.as_str(), list)?;
            }
        }
    }
    let body = match answer.status {
        0 => None,
        _ => Some(lua.create_string(&answer.body)?),
    };
    lua.globals().get::<Function>("__sare_http")?.call((
        id,
        answer.status,
        body,
        headers,
        answer.error.as_deref(),
    ))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn check(url: &str, allowed: Option<&str>) -> Option<String> {
        let request = Request {
            url: url.into(),
            method: "GET".into(),
            body: Vec::new(),
            headers: Vec::new(),
            redirects: true,
        };
        refusal(&request, allowed)
    }

    #[test]
    fn only_listed_hosts_are_reached() {
        assert_eq!(check("https://example.com/a", None), None);
        assert_eq!(check("https://example.com/a", Some("")), None);
        let list = Some("discord.com, example.com");
        assert_eq!(check("https://Discord.com/api", list), None);
        assert_eq!(check("https://cdn.example.com:8443/x", list), None);
        for bad in [
            "https://notdiscord.com/",
            "https://discord.com.evil.net/",
            "https://discord.com@evil.net/",
        ] {
            assert!(check(bad, list).is_some(), "{bad}");
        }
        assert!(check("https://example.com/", Some("off")).is_some());
        for bad in [
            "file:///etc/passwd",
            "example.com",
            "ftp://example.com/",
            "",
        ] {
            assert!(check(bad, None).is_some(), "{bad}");
        }
    }
}
