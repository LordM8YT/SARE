//! FiveM console syntax shared by `server.cfg`, `+command` arguments, rcon
//! and the live console: whitespace-separated words, quotes, `;` separators.

/// Split one line into commands, each a list of words. `#` and `//` start a
/// comment outside quotes.
pub fn parse_line(line: &str) -> Vec<Vec<String>> {
    let mut commands = Vec::new();
    let mut words: Vec<String> = Vec::new();
    let mut word = String::new();
    let mut quote: Option<char> = None;
    let mut has_word = false;
    let mut chars = line.chars().peekable();
    while let Some(c) = chars.next() {
        match quote {
            Some(q) if c == q => quote = None,
            Some(_) => word.push(c),
            // A list or an object is one value with its quotes, as in
            // `setr inventory:keys ["TAB", "K"]`.
            None if !has_word && words.len() == 2 && sets(&words[0]) && "[{".contains(c) => {
                let rest: String = std::iter::once(c).chain(chars.by_ref()).collect();
                let end = list_end(&rest).unwrap_or(rest.len());
                words.push(rest[..end].to_string());
                commands.push(std::mem::take(&mut words));
                commands.extend(parse_line(&rest[end..]));
                return commands;
            }
            None => match c {
                '"' | '\'' => {
                    quote = Some(c);
                    has_word = true;
                }
                '#' if !has_word => break,
                '/' if !has_word && chars.peek() == Some(&'/') => break,
                ';' => {
                    if has_word {
                        words.push(std::mem::take(&mut word));
                        has_word = false;
                    }
                    if !words.is_empty() {
                        commands.push(std::mem::take(&mut words));
                    }
                }
                c if c.is_whitespace() => {
                    if has_word {
                        words.push(std::mem::take(&mut word));
                        has_word = false;
                    }
                }
                c => {
                    word.push(c);
                    has_word = true;
                }
            },
        }
    }
    if has_word {
        words.push(word);
    }
    if !words.is_empty() {
        commands.push(words);
    }
    commands
}

fn sets(command: &str) -> bool {
    ["set", "sets", "setr", "seta"].contains(&command.to_ascii_lowercase().as_str())
}
/// Where the list or object that `text` starts with ends; `None` when it goes
/// on after the text.
fn list_end(text: &str) -> Option<usize> {
    let (mut depth, mut quoted, mut escaped) = (0, false, false);
    for (at, c) in text.char_indices() {
        match c {
            _ if escaped => escaped = false,
            '\\' if quoted => escaped = true,
            '"' => quoted = !quoted,
            '[' | '{' if !quoted => depth += 1,
            ']' | '}' if !quoted => {
                depth -= 1;
                if depth == 0 {
                    return Some(at + c.len_utf8());
                }
            }
            _ => {}
        }
    }
    None
}
/// The lines of a cfg file, with a list that goes over several as one.
pub fn lines(text: &str) -> Vec<String> {
    let mut lines: Vec<String> = Vec::new();
    let mut all = text.lines();
    while let Some(line) = all.next() {
        let mut line = line.to_string();
        let mut words = line.split_whitespace();
        let starts = words.next().is_some_and(sets)
            && words.nth(1).is_some_and(|w| w.starts_with(['[', '{']));
        if starts {
            let mut joined = line.clone();
            let mut ahead = all.clone();
            let open = |text: &str| list_end(&text[text.find(['[', '{']).unwrap_or(0)..]).is_none();
            while open(&joined) {
                let Some(next) = ahead.next() else { break };
                joined.push(' ');
                joined.push_str(next.trim());
            }
            if !open(&joined) {
                (line, all) = (joined, ahead);
            }
        }
        lines.push(line);
    }
    lines
}

/// Whether a setting holds something that must not be shown.
pub fn is_secret(name: &str) -> bool {
    let name = name.to_ascii_lowercase();
    [
        "password",
        "secret",
        "token",
        "apikey",
        "api_key",
        "webhook",
        "connection_string",
        "licensekey",
    ]
    .iter()
    .any(|word| name.contains(word))
}
/// The line with the values of secret settings left out, for logs.
pub fn redact(line: &str) -> String {
    let mut commands = parse_line(line);
    let mut found = false;
    for words in &mut commands {
        if let Some(at) = words.iter().take(2).position(|w| is_secret(w)) {
            if words.len() > at + 1 {
                words.truncate(at + 1);
                words.push("***".into());
                found = true;
            }
        }
    }
    if !found {
        return line.into();
    }
    let commands: Vec<String> = commands.iter().map(|words| words.join(" ")).collect();
    commands.join("; ")
}

/// FiveM launch arguments: `+exec server.cfg +set sv_maxclients 8`.
pub fn parse_arguments(args: &[String]) -> Vec<Vec<String>> {
    let mut commands: Vec<Vec<String>> = Vec::new();
    for arg in args {
        if let Some(command) = arg.strip_prefix('+') {
            commands.push(vec![command.to_string()]);
        } else if let Some(last) = commands.last_mut() {
            last.push(arg.clone());
        }
    }
    commands.retain(|c| !c[0].is_empty());
    commands
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn secrets_stay_out_of_logs() {
        assert_eq!(redact("status"), "status");
        assert_eq!(redact("rcon_password \"a b\""), "rcon_password ***");
        assert_eq!(
            redact("say hi; set adminpanel_password abc"),
            "say hi; set adminpanel_password ***"
        );
    }
    #[test]
    fn lists_keep_their_quotes_and_may_take_several_lines() {
        let text = "setr keys [\"TAB\", \"K]\"]; ensure a\nset loot [\n  [\"cola\", 1],\n  [\"water\", 1]\n]\nensure [qbx]\nset x [1\nensure b";
        let all: Vec<_> = lines(text).iter().flat_map(|l| parse_line(l)).collect();
        assert_eq!(all[0], ["setr", "keys", r#"["TAB", "K]"]"#]);
        assert_eq!(all[1], ["ensure", "a"]);
        assert_eq!(all[2], ["set", "loot", r#"[ ["cola", 1], ["water", 1] ]"#]);
        assert_eq!(all[3], ["ensure", "[qbx]"]);
        // Never closed: only its own line is lost.
        assert_eq!(all[4], ["set", "x", "[1"]);
        assert_eq!(all[5], ["ensure", "b"]);
    }
    #[test]
    fn quotes_comments_and_separators() {
        assert_eq!(
            parse_line(r#"sv_hostname "My  Server" # comment"#),
            vec![vec!["sv_hostname".to_string(), "My  Server".into()]]
        );
        assert!(parse_line("# ensure chat").is_empty());
        assert!(parse_line("   // ensure chat").is_empty());
        assert_eq!(parse_line("ensure chat; ensure spawnmanager").len(), 2);
        assert_eq!(parse_line(r#"set a "x;y""#)[0][2], "x;y");
        assert_eq!(parse_line(r#"set empty """#)[0], vec!["set", "empty", ""]);
        assert_eq!(
            parse_arguments(&[
                "+exec".into(),
                "server.cfg".into(),
                "+set".into(),
                "a".into(),
                "b".into()
            ]),
            vec![
                vec!["exec".to_string(), "server.cfg".into()],
                vec!["set".into(), "a".into(), "b".into()]
            ]
        );
    }
}
