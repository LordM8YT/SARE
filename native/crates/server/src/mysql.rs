//! MySQL statements that need more than another word for the same thing, in
//! SQLite's form: changes across joined tables, `ORDER BY … LIMIT` on a change,
//! `ALTER TABLE` and functions SQLite does not have. See `db.rs` for the rest.
use crate::db::{arguments, column, items, starts_with, words};
use anyhow::{Context, Result};
use rusqlite::{functions::FunctionFlags, types::Value as Sql, Connection};
use sha2::Digest;

/// Adds the functions that scripts call and SQLite lacks.
pub fn add_functions(conn: &Connection) -> Result<()> {
    let fixed = FunctionFlags::SQLITE_UTF8 | FunctionFlags::SQLITE_DETERMINISTIC;
    let add = || -> rusqlite::Result<()> {
        conn.create_scalar_function("uuid", 0, FunctionFlags::SQLITE_UTF8, |_| {
            let mut bytes = [0u8; 16];
            getrandom::fill(&mut bytes)
                .map_err(|e| rusqlite::Error::UserFunctionError(e.to_string().into()))?;
            // Version 4, the random kind.
            bytes[6] = bytes[6] & 0x0f | 0x40;
            bytes[8] = bytes[8] & 0x3f | 0x80;
            let hex = hex(&bytes);
            Ok([
                &hex[..8],
                &hex[8..12],
                &hex[12..16],
                &hex[16..20],
                &hex[20..],
            ]
            .join("-"))
        })?;
        conn.create_scalar_function("sha2", 2, fixed, |ctx| {
            let bytes = match ctx.get::<Sql>(0)? {
                Sql::Null => return Ok(None),
                Sql::Integer(number) => number.to_string().into_bytes(),
                Sql::Real(number) => number.to_string().into_bytes(),
                Sql::Text(text) => text.into_bytes(),
                Sql::Blob(bytes) => bytes,
            };
            Ok(match ctx.get::<i64>(1)? {
                0 | 256 => Some(hex(&sha2::Sha256::digest(&bytes))),
                224 => Some(hex(&sha2::Sha224::digest(&bytes))),
                384 => Some(hex(&sha2::Sha384::digest(&bytes))),
                512 => Some(hex(&sha2::Sha512::digest(&bytes))),
                _ => None,
            })
        })?;
        for (name, round) in [
            ("floor", f64::floor as fn(f64) -> f64),
            ("ceil", f64::ceil),
            ("ceiling", f64::ceil),
        ] {
            conn.create_scalar_function(name, 1, fixed, move |ctx| {
                Ok(match ctx.get::<Sql>(0)? {
                    Sql::Real(number) => Sql::Integer(round(number) as i64),
                    other => other,
                })
            })?;
        }
        // The place of the first value among the ones after it, from 1.
        conn.create_scalar_function("field", -1, fixed, |ctx| {
            let first = ctx.get::<Sql>(0)?;
            for at in 1..ctx.len() {
                if first != Sql::Null && ctx.get::<Sql>(at)? == first {
                    return Ok(at as i64);
                }
            }
            Ok(0)
        })?;
        conn.create_scalar_function("substring_index", 3, fixed, |ctx| {
            let (Some(text), Some(mark)) =
                (ctx.get::<Option<String>>(0)?, ctx.get::<Option<String>>(1)?)
            else {
                return Ok(None);
            };
            let count = ctx.get::<i64>(2)?;
            let parts: Vec<&str> = text.split(mark.as_str()).collect();
            let keep = (count.unsigned_abs() as usize).min(parts.len());
            Ok(Some(if mark.is_empty() {
                String::new()
            } else if count < 0 {
                parts[parts.len() - keep..].join(&mark)
            } else {
                parts[..keep].join(&mark)
            }))
        })
    };
    add().context("Cannot set up the database")
}

fn hex(bytes: &[u8]) -> String {
    bytes.iter().map(|b| format!("{b:02x}")).collect()
}

/// `sql` rewritten when it is one of the statements this module knows.
pub fn statement(sql: &str) -> Option<String> {
    let sql = sql.trim().trim_end_matches(';');
    if starts_with(sql, "ALTER TABLE") {
        alter_table(sql)
    } else if starts_with(sql, "UPDATE") || starts_with(sql, "DELETE") {
        change(sql)
    } else {
        None
    }
}

fn alter_table(sql: &str) -> Option<String> {
    let parts = words(sql);
    let is = |at: usize, name: &str| parts.get(at).is_some_and(|w| w.eq_ignore_ascii_case(name));
    let table = parts.get(2)?;
    if is(3, "MODIFY") {
        // Columns take any value here, so there is nothing to change.
        return Some("SELECT 1 WHERE 0".into());
    }
    if !is(3, "ADD") {
        return None;
    }
    let unique = is(4, "UNIQUE");
    if unique || is(4, "KEY") || is(4, "INDEX") {
        let list = &sql[sql.find('(')?..];
        // `ADD UNIQUE KEY name (a, b(50))`, where KEY and the space may be left out.
        let at = 4 + unique as usize;
        let at = at + (unique && (is(at, "KEY") || is(at, "INDEX")) || !unique) as usize;
        let name = parts.get(at)?.split('(').next()?;
        let columns: Vec<&str> = items(arguments(list)?)
            .iter()
            .map(|c| c.split(['(', ' ']).next().unwrap_or_default())
            .collect();
        return Some(format!(
            "CREATE {}INDEX IF NOT EXISTS {} ON {table} ({})",
            if unique { "UNIQUE " } else { "" },
            index_name(table, name),
            columns.join(", ")
        ));
    }
    let at = 4 + is(4, "COLUMN") as usize;
    let mut definition = &parts[at..];
    // `AFTER x` and `FIRST` only say where the column is shown.
    if let [rest @ .., after, _] = definition {
        if after.eq_ignore_ascii_case("AFTER") {
            definition = rest;
        }
    }
    if let [rest @ .., first] = definition {
        if first.eq_ignore_ascii_case("FIRST") {
            definition = rest;
        }
    }
    // More than one change in a statement is left for SQLite to refuse.
    if definition.iter().any(|w| w.ends_with(',')) {
        return None;
    }
    let (line, _) = column(definition)?;
    Some(format!("ALTER TABLE {table} ADD COLUMN {line}"))
}

/// Index names belong to the whole file in SQLite and to one table in MySQL.
fn index_name(table: &str, name: &str) -> String {
    format!("`{}.{}`", table.trim_matches('`'), name.trim_matches('`'))
}

/// An UPDATE or DELETE with other tables, another name for its table, or a
/// LIMIT.
fn change(sql: &str) -> Option<String> {
    // SQLite's own way to say UPDATE IGNORE.
    if starts_with(sql, "UPDATE OR ") {
        return None;
    }
    let delete = starts_with(sql, "DELETE");
    let limit = find(sql, "ORDER").or_else(|| find(sql, "LIMIT"));
    let end = find(sql, "WHERE").or(limit).unwrap_or(sql.len());
    // The tables, up to SET or WHERE.
    let (tables, set) = if delete {
        (find(sql, "FROM")? + 4..end, "")
    } else {
        let at = find(sql, "SET")?;
        (6..at, &sql[at + 3..end])
    };
    let target = if delete {
        sql[6..tables.start - 4].trim()
    } else {
        ""
    };
    let start = tables.start;
    let (or, tables) = match sql[tables.clone()].trim_start().get(..7) {
        // UPDATE IGNORE.
        Some(word) if word.eq_ignore_ascii_case("IGNORE ") => {
            let skipped = sql[tables.clone()].find(['I', 'i']).unwrap_or(0) + 7;
            ("OR IGNORE ", tables.start + skipped..tables.end)
        }
        _ => ("", tables),
    };
    let joined = ["JOIN", "STRAIGHT_JOIN"]
        .iter()
        .any(|w| find(&sql[tables.clone()], w).is_some());
    let tables = sql[tables].trim();
    let names = words(tables);
    let (table, alias) = named(&names)?;
    if !joined && target.is_empty() && limit.is_none() && alias == table {
        return None;
    }
    // The clauses change places below, so every `?` gets its number first.
    let numbered = number(sql);
    let sql = numbered.as_deref().unwrap_or(sql);
    if numbered.is_some() {
        // Positions moved; the text is the same otherwise.
        return change(sql);
    }
    if delete {
        let target = if target.is_empty() { alias } else { target };
        let table = table_of(&names, target)?;
        return Some(format!(
            "DELETE FROM {table} WHERE rowid IN (SELECT {target}.rowid FROM {})",
            &sql[start..]
        ));
    }
    let mut columns = Vec::new();
    let mut target = None;
    for item in items(set) {
        let (name, value) = item.split_once('=')?;
        let (owner, name) = match name.trim().rsplit_once('.') {
            Some((owner, name)) => (owner.trim(), name),
            None => (alias, name.trim()),
        };
        // SQLite changes one table at a time.
        if *target.get_or_insert(owner) != owner {
            return None;
        }
        columns.push(format!("{name} = {}", value.trim()));
    }
    let (target, columns) = (target?, columns.join(", "));
    if !joined {
        let rows = &sql[end..];
        return Some(format!(
            "UPDATE {or}{table} AS {target} SET {columns} WHERE {target}.rowid IN \
             (SELECT {target}.rowid FROM {tables} {rows})"
        ));
    }
    let table = table_of(&names, target)?;
    let rows = match find(sql, "WHERE") {
        Some(at) => format!("AND ({})", &sql[at + 5..]),
        None => String::new(),
    };
    Some(format!(
        "UPDATE {or}{table} AS sare_changed SET {columns} FROM {tables} \
         WHERE sare_changed.rowid = {target}.rowid {rows}"
    ))
}

/// The first table in `names` and what the statement calls it.
fn named<'a>(names: &[&'a str]) -> Option<(&'a str, &'a str)> {
    let table = names.first()?;
    let at = 1 + names.get(1).is_some_and(|w| w.eq_ignore_ascii_case("AS")) as usize;
    let alias = names.get(at).filter(|w| {
        let joins = [
            "INNER",
            "LEFT",
            "RIGHT",
            "CROSS",
            "JOIN",
            "ON",
            "STRAIGHT_JOIN",
        ];
        !joins.iter().any(|j| j.eq_ignore_ascii_case(w))
    });
    Some((table, alias.unwrap_or(table)))
}

/// The table that is called `alias` in a list of joined tables.
fn table_of<'a>(names: &[&'a str], alias: &str) -> Option<&'a str> {
    let bare = |name: &str| name.trim_matches('`').to_ascii_lowercase();
    let starts = names
        .iter()
        .enumerate()
        .filter(|(_, w)| w.eq_ignore_ascii_case("JOIN"))
        .map(|(at, _)| at + 1);
    std::iter::once(0)
        .chain(starts)
        .filter_map(|at| named(&names[at..]))
        .find(|(_, name)| bare(name) == bare(alias))
        .map(|(table, _)| table)
}

/// Where `word` stands outside quotes and brackets.
fn find(sql: &str, word: &str) -> Option<usize> {
    let start = sql.as_ptr() as usize;
    words(sql)
        .into_iter()
        .find(|w| w.eq_ignore_ascii_case(word))
        .map(|w| w.as_ptr() as usize - start)
}

/// Every `?` as `?1`, `?2` and so on, or `None` without any.
fn number(sql: &str) -> Option<String> {
    let mut out = String::with_capacity(sql.len() + 16);
    let (mut quote, mut count) = (None, 0);
    let mut chars = sql.chars().peekable();
    while let Some(c) = chars.next() {
        out.push(c);
        match (quote, c) {
            (Some(q), _) if q == c => quote = None,
            (Some(_), _) => {}
            (None, '\'' | '"' | '`') => quote = Some(c),
            (None, '?') if !chars.peek().is_some_and(char::is_ascii_digit) => {
                count += 1;
                out.push_str(&count.to_string());
            }
            _ => {}
        }
    }
    (count > 0).then_some(out)
}

#[cfg(test)]
mod tests {
    use crate::db::{memory, Db, Mode};
    use serde_json::{json, Value as Json};

    #[test]
    fn changes_across_tables_and_with_a_limit() {
        assert_eq!(
            super::statement("UPDATE OR IGNORE t SET a = ? WHERE b = ?"),
            None
        );
        assert!(super::statement("UPDATE orders SET a = 1 LIMIT 1").is_some());
        let conn = memory();
        let run = |sql: &str, params: Json| Db::execute(&conn, Mode::Update, sql, &params).unwrap();
        let all = |sql: &str| Db::execute(&conn, Mode::Query, sql, &Json::Null).unwrap();
        run(
            "CREATE TABLE phones (id INTEGER PRIMARY KEY, sim INT, label TEXT)",
            json!([]),
        );
        run(
            "CREATE TABLE sims (id INTEGER PRIMARY KEY, number TEXT)",
            json!([]),
        );
        run(
            "INSERT INTO phones VALUES (1, 10, 'a'), (2, 20, 'b'), (3, 30, 'c')",
            json!([]),
        );
        run(
            "INSERT INTO sims VALUES (10, '555'), (20, '666')",
            json!([]),
        );

        // The first `?` is in the join, which SQLite wants after SET.
        let sql = "UPDATE `phones` p INNER JOIN `sims` s ON s.`id` = p.`sim` AND s.`number` = ? \
                   SET p.`label` = CONCAT(s.`number`, ?), p.`sim` = NULL WHERE p.`id` < ?";
        assert_eq!(run(sql, json!(["555", "!", 9])), json!(1));
        assert_eq!(
            all("SELECT id, sim, label FROM phones WHERE id < 3"),
            json!([{"id": 1, "label": "555!"}, {"id": 2, "sim": 20, "label": "b"}])
        );
        let sql = "UPDATE phones p LEFT JOIN sims s ON s.id = p.sim SET p.label = 'none' \
                   WHERE s.id IS NULL AND p.sim IS NOT NULL";
        assert_eq!(run(sql, json!([])), json!(1));
        assert_eq!(
            all("SELECT label FROM phones WHERE id = 3"),
            json!([{"label": "none"}])
        );
        assert_eq!(
            run(
                "UPDATE IGNORE phones p SET p.id = 1 WHERE p.id = 2",
                json!([])
            ),
            json!(0)
        );
        assert_eq!(
            run(
                "UPDATE phones p SET p.label = ? WHERE p.id = ?",
                json!(["x", 2])
            ),
            json!(1)
        );

        let sql = "DELETE p FROM phones p LEFT JOIN sims s ON s.id = p.sim \
                   WHERE p.id > ? AND s.id IS NULL";
        assert_eq!(run(sql, json!([1])), json!(1));
        let sql = "DELETE FROM phones WHERE id < ? ORDER BY id DESC LIMIT ?";
        assert_eq!(run(sql, json!([9, 1])), json!(1));
        assert_eq!(all("SELECT id FROM phones"), json!([{"id": 1}]));
    }

    #[test]
    fn tables_can_be_changed() {
        let conn = memory();
        let run = |sql: &str| Db::execute(&conn, Mode::Query, sql, &Json::Null);
        for table in ["a", "b"] {
            run(&format!("CREATE TABLE {table} (id INTEGER PRIMARY KEY)")).unwrap();
            for sql in [
                "ADD COLUMN `name` VARCHAR(20) CHARACTER SET ascii COLLATE ascii_bin NOT NULL DEFAULT 'x' AFTER `id`",
                "MODIFY COLUMN `name` VARCHAR(40) NOT NULL",
                "ADD UNIQUE KEY `by_name` (`name`(10))",
                "ADD INDEX by_id(id, name)",
            ] {
                run(&format!("ALTER TABLE `{table}` {sql}")).unwrap();
            }
            run(&format!("INSERT INTO {table} (name) VALUES ('y')")).unwrap();
            run(&format!("INSERT INTO {table} (name) VALUES ('y')")).unwrap_err();
        }
        let rows = run("SHOW INDEX FROM `a`").unwrap();
        let names: Vec<_> = rows
            .as_array()
            .unwrap()
            .iter()
            .map(|r| &r["Key_name"])
            .collect();
        assert_eq!(names, ["by_id", "by_id", "by_name"]);
        let sql = "SELECT COUNT(*) AS n FROM `INFORMATION_SCHEMA`.`STATISTICS` \
                   WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'b' AND INDEX_NAME = 'by_name'";
        assert_eq!(run(sql).unwrap(), json!([{"n": 1}]));
    }

    #[test]
    fn functions_sqlite_lacks() {
        let conn = memory();
        let get = |sql: &str| Db::execute(&conn, Mode::Scalar, sql, &Json::Null).unwrap();
        assert_eq!(get("SELECT LENGTH(UUID())"), json!(36));
        assert_ne!(get("SELECT UUID()"), get("SELECT UUID()"));
        assert_eq!(
            get("SELECT SHA2('abc', 256)"),
            json!("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")
        );
        assert_eq!(get("SELECT FLOOR(-1.5)"), json!(-2));
        assert_eq!(get("SELECT FIELD('b', 'a', 'b')"), json!(2));
        assert_eq!(get("SELECT SUBSTRING_INDEX('a@b@c', '@', 1)"), json!("a"));
        assert_eq!(
            get("SELECT SUBSTRING_INDEX('a@b@c', '@', -2)"),
            json!("b@c")
        );
        assert_eq!(
            get("SELECT UNIX_TIMESTAMP(FROM_UNIXTIME(1700000000))"),
            json!(1700000000)
        );
        assert_eq!(
            get("SELECT DATE_FORMAT('2026-12-29 08:05:09', '%d.%m.%Y %H:%i:%s')"),
            json!("29.12.2026 08:05:09")
        );
        assert_eq!(
            get("SELECT TIMESTAMPDIFF(MINUTE, '2026-01-01 00:00:00', '2026-01-01 02:00:30')"),
            json!(120)
        );
        assert_eq!(
            get("SELECT TIMESTAMPADD(HOUR, 2, '2026-01-01 00:00:00')"),
            json!("2026-01-01 02:00:00")
        );
        // A date stays a date.
        assert_eq!(
            get("SELECT LENGTH(DATE_SUB(CURDATE(), INTERVAL 1 DAY))"),
            json!(10)
        );
        assert_eq!(
            get("SELECT CURRENT_TIMESTAMP(6) >= CURRENT_TIMESTAMP"),
            json!(1)
        );
        assert_eq!(
            get("SELECT ABS(TIMESTAMPDIFF(SECOND, NOW(3), CURRENT_TIMESTAMP)) < 2"),
            json!(1)
        );
    }
}
