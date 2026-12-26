//! FiveM console syntax shared by `server.cfg`, `+command` arguments, rcon
//! and the live console: whitespace-separated words, quotes, `;` separators.

/// Split one line into commands, each a list of words. `#` and `//` start a
/// comment outside quotes.
pub fn parse_line(line: &str) -> Vec<Vec<String>> {
    let mut commands = Vec::new();
    let mut words = Vec::new();
    let mut word = String::new();
    let mut quote: Option<char> = None;
    let mut has_word = false;
    let mut chars = line.chars().peekable();
    while let Some(c) = chars.next() {
        match quote {
            Some(q) if c == q => quote = None,
            Some(_) => word.push(c),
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
