//! The server database: one embedded SQLite file shared by all resources.
//! Lua reaches it through the `oxmysql` resource (`@oxmysql/lib/MySQL.lua`),
//! which calls `SareDbExecute` and `SareDbTransaction` (natives.rs).
//!
//! Queries run on the server thread. SQLite in WAL mode answers small RP
//! queries in microseconds, so this stays cheap on weak PCs.
use crate::mysql;
use anyhow::{bail, Context, Result};
use rusqlite::{types::Value as Sql, Connection, Statement};
use serde_json::{json, Map, Value as Json};
use std::{
    borrow::Cow,
    path::{Path, PathBuf},
};

/// What a query call returns, after oxmysql's methods of the same name.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    /// Rows for a SELECT, otherwise `{ affectedRows, insertId, changedRows }`.
    Query,
    /// The first row, or nothing.
    Single,
    /// The first column of the first row, or nothing.
    Scalar,
    /// The new row's id.
    Insert,
    /// The number of changed rows.
    Update,
    /// One value, one row or rows, by what the query returned. A list of
    /// parameter lists runs the query once per list.
    Prepare,
}
impl Mode {
    pub fn parse(name: &str) -> Option<Self> {
        Some(match name {
            "query" | "execute" | "rawExecute" => Self::Query,
            "single" => Self::Single,
            "scalar" => Self::Scalar,
            "insert" => Self::Insert,
            "update" => Self::Update,
            "prepare" => Self::Prepare,
            _ => return None,
        })
    }
}

/// One statement's result: rows (columns in order) or a change count.
enum Outcome {
    Rows(Vec<Vec<(String, Json)>>),
    Changes { affected: u64, insert_id: i64 },
}

pub struct Db {
    /// The server folder (next to server.cfg); relative paths start here.
    root: PathBuf,
    conn: Option<Connection>,
    /// Warnings for the console, such as an ignored MySQL connection string.
    warnings: Vec<String>,
}

impl Db {
    pub fn new(root: PathBuf) -> Self {
        Self {
            root,
            conn: None,
            warnings: Vec::new(),
        }
    }

    pub fn take_warnings(&mut self) -> Vec<String> {
        std::mem::take(&mut self.warnings)
    }

    /// Opens the database on first use. `sare_db_file` (a convar) picks the
    /// file; the default is `db/sare.db` next to server.cfg.
    pub fn open(&mut self, file: Option<&str>, mysql: Option<&str>) -> Result<&Connection> {
        if self.conn.is_none() {
            if mysql.is_some_and(|s| !s.trim().is_empty()) {
                self.warnings.push(
                    "mysql_connection_string is set, but SARE does not support MySQL yet; using the built-in SQLite database.".into(),
                );
            }
            let path = self.path(file);
            if let Some(parent) = path.parent() {
                std::fs::create_dir_all(parent)
                    .with_context(|| format!("Cannot create {}", parent.display()))?;
            }
            let conn = Connection::open(&path)
                .with_context(|| format!("Cannot open the database {}", path.display()))?;
            conn.execute_batch(
                "PRAGMA journal_mode = WAL;
                 PRAGMA synchronous = NORMAL;
                 PRAGMA foreign_keys = ON;
                 PRAGMA busy_timeout = 2000;
                 CREATE TABLE IF NOT EXISTS sare_migrations (
                     resource TEXT NOT NULL,
                     name TEXT NOT NULL,
                     applied_at INTEGER NOT NULL DEFAULT (unixepoch()),
                     PRIMARY KEY (resource, name)
                 );",
            )
            .context("Cannot set up the database")?;
            schema_views(&conn)?;
            mysql::add_functions(&conn)?;
            self.conn = Some(conn);
        }
        Ok(self.conn.as_ref().unwrap())
    }

    pub fn path(&self, file: Option<&str>) -> PathBuf {
        let file = file
            .filter(|f| !f.trim().is_empty())
            .unwrap_or("db/sare.db");
        let file = Path::new(file);
        if file.is_absolute() {
            file.to_path_buf()
        } else {
            self.root.join(file)
        }
    }

    /// Runs one query; `params` is a list (`?`) or a table (`@name`, `:name`).
    pub fn execute(conn: &Connection, mode: Mode, sql: &str, params: &Json) -> Result<Json> {
        if mode == Mode::Prepare {
            if let Json::Array(lists) = params {
                if lists.first().is_some_and(|p| p.is_array() || p.is_object()) {
                    let mut results = lists
                        .iter()
                        .map(|p| run(conn, sql, p).map(|outcome| prepared(sql, outcome)))
                        .collect::<Result<Vec<_>>>()?;
                    // One list gives its result alone, as in the original.
                    return Ok(match results.len() {
                        1 => results.remove(0),
                        _ => Json::Array(results),
                    });
                }
            }
        }
        let outcome = run(conn, sql, params)?;
        Ok(match (mode, outcome) {
            (Mode::Query, Outcome::Rows(rows)) => {
                Json::Array(rows.into_iter().map(object).collect())
            }
            (Mode::Single, Outcome::Rows(rows)) => {
                rows.into_iter().next().map(object).unwrap_or(Json::Null)
            }
            (Mode::Scalar, Outcome::Rows(rows)) => rows
                .into_iter()
                .next()
                .and_then(|row| row.into_iter().next())
                .map(|(_, value)| value)
                .unwrap_or(Json::Null),
            (Mode::Insert, _) => json!(conn.last_insert_rowid()),
            (Mode::Update, Outcome::Changes { affected, .. }) => json!(affected),
            (Mode::Update, Outcome::Rows(_)) => json!(conn.changes()),
            (Mode::Prepare, outcome) => prepared(sql, outcome),
            (
                _,
                Outcome::Changes {
                    affected,
                    insert_id,
                },
            ) => changes(affected, insert_id),
        })
    }

    /// Runs all queries or none.
    pub fn transaction(conn: &Connection, queries: &[(String, Json)]) -> Result<()> {
        conn.execute_batch("BEGIN")?;
        for (sql, params) in queries {
            if let Err(error) = run(conn, sql, params) {
                let _ = conn.execute_batch("ROLLBACK");
                return Err(error);
            }
        }
        conn.execute_batch("COMMIT")?;
        Ok(())
    }

    /// Applies the `.sql` files in a resource's `migrations/` folder that this
    /// database has not seen, in file name order, each in its own transaction.
    /// Returns the names it applied.
    pub fn migrate(conn: &Connection, resource: &str, folder: &Path) -> Result<Vec<String>> {
        let dir = folder.join("migrations");
        if !dir.is_dir() {
            return Ok(Vec::new());
        }
        let mut files: Vec<PathBuf> = std::fs::read_dir(&dir)
            .with_context(|| format!("Cannot read {}", dir.display()))?
            .filter_map(|e| e.ok().map(|e| e.path()))
            .filter(|p| p.extension().is_some_and(|e| e.eq_ignore_ascii_case("sql")))
            .collect();
        files.sort();
        let mut applied = Vec::new();
        for file in files {
            let name = file.file_name().unwrap().to_string_lossy().into_owned();
            let seen: bool = conn.query_row(
                "SELECT EXISTS(SELECT 1 FROM sare_migrations WHERE resource = ?1 AND name = ?2)",
                (resource, &name),
                |row| row.get(0),
            )?;
            if seen {
                continue;
            }
            let sql = std::fs::read_to_string(&file)
                .with_context(|| format!("Cannot read {}", file.display()))?;
            conn.execute_batch("BEGIN")?;
            let result = conn.execute_batch(&sql).and_then(|_| {
                conn.execute(
                    "INSERT INTO sare_migrations (resource, name) VALUES (?1, ?2)",
                    (resource, &name),
                )
            });
            if let Err(error) = result {
                let _ = conn.execute_batch("ROLLBACK");
                bail!("migration {name} failed: {error}");
            }
            conn.execute_batch("COMMIT")?;
            applied.push(name);
        }
        Ok(applied)
    }
}

/// What MySQL's `information_schema` says about tables, for scripts that look
/// before they change one. `translate` points them here.
fn schema_views(conn: &Connection) -> Result<()> {
    conn.execute_batch(
        "CREATE TEMP VIEW information_schema_tables AS
             SELECT 'sare' AS TABLE_SCHEMA, name AS TABLE_NAME, 'BASE TABLE' AS TABLE_TYPE
             FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%';
         CREATE TEMP VIEW information_schema_columns AS
             SELECT 'sare' AS TABLE_SCHEMA, t.TABLE_NAME, c.name AS COLUMN_NAME,
                 c.cid + 1 AS ORDINAL_POSITION, c.dflt_value AS COLUMN_DEFAULT,
                 iif(c.\"notnull\" OR c.pk, 'NO', 'YES') AS IS_NULLABLE,
                 lower(c.type) AS DATA_TYPE, lower(c.type) AS COLUMN_TYPE,
                 NULL AS CHARACTER_MAXIMUM_LENGTH, NULL AS CHARACTER_SET_NAME,
                 NULL AS COLLATION_NAME, iif(c.pk, 'PRI', '') AS COLUMN_KEY
             FROM information_schema_tables t, pragma_table_info(t.TABLE_NAME) c;
         CREATE TEMP VIEW information_schema_key_column_usage AS
             SELECT 'sare' AS TABLE_SCHEMA, t.TABLE_NAME, k.\"from\" AS COLUMN_NAME,
                 'fk_' || t.TABLE_NAME || '_' || k.id AS CONSTRAINT_NAME,
                 k.seq + 1 AS ORDINAL_POSITION, 'sare' AS REFERENCED_TABLE_SCHEMA,
                 k.\"table\" AS REFERENCED_TABLE_NAME, k.\"to\" AS REFERENCED_COLUMN_NAME
             FROM information_schema_tables t, pragma_foreign_key_list(t.TABLE_NAME) k;
         CREATE TEMP VIEW information_schema_referential_constraints AS
             SELECT 'sare' AS CONSTRAINT_SCHEMA, 'sare' AS UNIQUE_CONSTRAINT_SCHEMA,
                 'fk_' || t.TABLE_NAME || '_' || k.id AS CONSTRAINT_NAME, t.TABLE_NAME,
                 k.\"table\" AS REFERENCED_TABLE_NAME, k.on_update AS UPDATE_RULE,
                 k.on_delete AS DELETE_RULE
             FROM information_schema_tables t, pragma_foreign_key_list(t.TABLE_NAME) k
             WHERE k.seq = 0;
         CREATE TEMP VIEW information_schema_statistics AS
             SELECT 'sare' AS TABLE_SCHEMA, t.TABLE_NAME, 1 - i.\"unique\" AS NON_UNIQUE,
                 iif(i.origin = 'pk', 'PRIMARY', replace(i.name, t.TABLE_NAME || '.', ''))
                     AS INDEX_NAME,
                 c.seqno + 1 AS SEQ_IN_INDEX, c.name AS COLUMN_NAME
             FROM information_schema_tables t, pragma_index_list(t.TABLE_NAME) i,
                 pragma_index_info(i.name) c;",
    )
    .context("Cannot set up the database")
}

fn run(conn: &Connection, sql: &str, params: &Json) -> Result<Outcome> {
    let sql = show(sql)
        .or_else(|| create_table(sql))
        .or_else(|| Some(translate(&mysql::statement(sql)?).into_owned()))
        .map_or_else(|| translate(sql), Cow::Owned);
    let mut stmt = conn.prepare_cached(&sql)?;
    bind(&mut stmt, params)?;
    let columns = stmt.column_count();
    if columns == 0 {
        stmt.raw_execute()?;
        return Ok(Outcome::Changes {
            affected: conn.changes(),
            insert_id: conn.last_insert_rowid(),
        });
    }
    let names: Vec<String> = stmt.column_names().map(str::to_string).collect();
    let mut rows = stmt.raw_query();
    let mut out = Vec::new();
    while let Some(row) = rows.next()? {
        let mut values = Vec::with_capacity(columns);
        for (i, name) in names.iter().enumerate() {
            values.push((name.clone(), from_sql(row.get::<_, Sql>(i)?)));
        }
        out.push(values);
    }
    Ok(Outcome::Rows(out))
}

/// Rewrites the few MySQL forms that FiveM scripts use often and SQLite spells
/// differently (docs/database.md lists them). Quoted text is left alone.
fn translate(sql: &str) -> Cow<'_, str> {
    const UPSERT: &str = "ON DUPLICATE KEY UPDATE";
    let mut out = String::new();
    // `sql[..done]` is already in `out`.
    let (mut done, mut at, mut upsert) = (0, 0, false);
    while at < sql.len() {
        let rest = &sql[at..];
        let first = rest.as_bytes()[0];
        // `information_schema`.`tables`, in quotes.
        if starts_with(rest, "`information_schema`.") {
            let table = rest["`information_schema`.".len()..]
                .trim_start_matches('`')
                .split(|c: char| !c.is_alphanumeric() && c != '_')
                .next()
                .unwrap_or_default();
            let quotes = 2 * rest["`information_schema`.".len()..].starts_with('`') as usize;
            out.push_str(&sql[done..at]);
            out.push_str("information_schema_");
            out.push_str(&table.to_ascii_lowercase());
            at += "`information_schema`.".len() + table.len() + quotes;
            done = at;
            continue;
        }
        if matches!(first, b'\'' | b'"' | b'`') {
            at += rest[1..]
                .find(first as char)
                .map_or(rest.len(), |end| end + 2);
            continue;
        }
        let word = rest
            .find(|c: char| !c.is_alphanumeric() && c != '_')
            .unwrap_or(rest.len());
        if word == 0 {
            at += rest.chars().next().map_or(1, char::len_utf8);
            continue;
        }
        let args = arguments(&rest[word..]);
        let call = word + args.map_or(0, |a| a.len() + 2);
        let is = |name: &str| rest[..word].eq_ignore_ascii_case(name);
        let (len, new) = match args {
            _ if is("ON") && starts_with(rest, UPSERT) => {
                upsert = true;
                (UPSERT.len(), "ON CONFLICT DO UPDATE SET".to_string())
            }
            Some(column) if upsert && is("VALUES") => (call, format!("excluded.{column}")),
            Some(digits) if is("NOW") || is("CURRENT_TIMESTAMP") => {
                (call, time_now(digits).to_string())
            }
            None if is("CURRENT_TIMESTAMP") => (word, time_now("").to_string()),
            Some("") if is("UNIX_TIMESTAMP") => (call, "unixepoch()".into()),
            Some(time) if is("UNIX_TIMESTAMP") => {
                (call, format!("unixepoch({}, 'utc')", translate(time)))
            }
            Some(args) if (is("DATE_SUB") || is("DATE_ADD")) && interval(args).is_some() => {
                let (time, count, unit) = interval(args).unwrap_or_default();
                let sign = if is("DATE_SUB") { "-" } else { "" };
                let (time, count) = (translate(time), translate(count));
                // A date and whole days give a date.
                let days = ["DAY", "MONTH", "YEAR"];
                let whole = days.iter().any(|d| d.eq_ignore_ascii_case(unit));
                let kind = if whole && time.starts_with("date(") {
                    "date"
                } else {
                    "datetime"
                };
                let new = format!("{kind}({time}, ({sign}({count})) || ' {unit}')");
                (call, new)
            }
            Some(args) if is("TIMESTAMPADD") && items(args).len() == 3 => {
                let list = items(args);
                let (count, time) = (translate(list[1]), translate(list[2]));
                let new = format!("datetime({time}, ({count}) || ' {}')", list[0]);
                (call, new)
            }
            Some(args) if is("TIMESTAMPDIFF") && seconds(items(args)[0]).is_some() => {
                let list = items(args);
                let size = seconds(list[0]).unwrap_or(1);
                let [from, to] = [1, 2].map(|at| translate(list.get(at).copied().unwrap_or("")));
                let new = format!("((unixepoch({to}) - unixepoch({from})) / {size})");
                (call, new)
            }
            Some(args) if is("DATE_FORMAT") && items(args).len() == 2 => {
                let list = items(args);
                let format = list[1].replace("%s", "%S").replace("%i", "%M");
                let new = format!("strftime({format}, {})", translate(list[0]));
                (call, new)
            }
            Some(time) if is("FROM_UNIXTIME") && items(time).len() == 1 => {
                let new = format!("datetime({}, 'unixepoch', 'localtime')", translate(time));
                (call, new)
            }
            Some("") if is("UTC_TIMESTAMP") => (call, "datetime('now')".into()),
            Some("") if is("UTC_DATE") => (call, "date('now')".into()),
            Some("") if is("LAST_INSERT_ID") => (call, "last_insert_rowid()".into()),
            Some(args) if is("LEFT") && items(args).len() == 2 => {
                let (text, length) = (translate(items(args)[0]), translate(items(args)[1]));
                (call, format!("substr({text}, 1, {length})"))
            }
            Some("") if is("DATABASE") => (call, "'sare'".into()),
            _ if is("information_schema") && rest[word..].starts_with('.') => {
                let table = rest[word + 1..]
                    .split(|c: char| !c.is_alphanumeric() && c != '_')
                    .next();
                let table = table.unwrap_or_default();
                let view = format!("information_schema_{}", table.to_ascii_lowercase());
                (word + 1 + table.len(), view)
            }
            // INSERT IGNORE and UPDATE IGNORE.
            _ if is("IGNORE") && matches!(before(&sql[..at]).as_str(), "INSERT" | "UPDATE") => {
                (word, "OR IGNORE".into())
            }
            // json_extract gives plain text already.
            _ if is("JSON_VALUE") => (word, "json_extract".into()),
            _ if is("JSON_UNQUOTE") => (word, String::new()),
            // The same function under another name.
            Some(_) if is("CHAR_LENGTH") => (word, "length".into()),
            Some(_) if is("GREATEST") => (word, "max".into()),
            Some(_) if is("LEAST") => (word, "min".into()),
            Some(_) if is("IF") => (word, "iif".into()),
            Some("") if is("RAND") => (call, "(random() / 18446744073709551616.0 + 0.5)".into()),
            Some("") if is("CURDATE") => (call, "date('now', 'localtime')".into()),
            _ => {
                at += word;
                continue;
            }
        };
        out.push_str(&sql[done..at]);
        out.push_str(&new);
        at += len;
        done = at;
    }
    if done == 0 {
        return Cow::Borrowed(sql);
    }
    out.push_str(&sql[done..]);
    Cow::Owned(out)
}

/// The server's own time now, with parts of a second when `digits` asks.
fn time_now(digits: &str) -> &'static str {
    if matches!(digits, "" | "0") {
        "datetime('now', 'localtime')"
    } else {
        "strftime('%Y-%m-%d %H:%M:%f', 'now', 'localtime')"
    }
}

/// How many seconds a unit of time that is always as long has.
fn seconds(unit: &str) -> Option<i64> {
    let units = [
        ("SECOND", 1),
        ("MINUTE", 60),
        ("HOUR", 3600),
        ("DAY", 86400),
        ("WEEK", 604800),
    ];
    let found = units.iter().find(|(u, _)| u.eq_ignore_ascii_case(unit));
    found.map(|(_, size)| *size)
}

/// `time, INTERVAL 31 DAY` in its three parts.
fn interval(args: &str) -> Option<(&str, &str, &str)> {
    let [time, span] = items(args)[..] else {
        return None;
    };
    let (word, rest) = span.split_once(char::is_whitespace)?;
    let (count, unit) = rest.trim().rsplit_once(char::is_whitespace)?;
    let known = ["SECOND", "MINUTE", "HOUR", "DAY", "MONTH", "YEAR"];
    let fits = known.iter().any(|name| name.eq_ignore_ascii_case(unit));
    (fits && word.eq_ignore_ascii_case("INTERVAL")).then_some((time, count.trim(), unit))
}

/// The last word of `text`, in capitals.
fn before(text: &str) -> String {
    let word = text.split_whitespace().next_back();
    word.unwrap_or_default().to_ascii_uppercase()
}

/// `SHOW TABLES` and `SHOW COLUMNS FROM t`, with or without `LIKE 'name'`.
fn show(sql: &str) -> Option<String> {
    let words: Vec<&str> = sql
        .trim()
        .trim_end_matches(';')
        .split_whitespace()
        .collect();
    let is = |at: usize, name: &str| words.get(at).is_some_and(|w| w.eq_ignore_ascii_case(name));
    if !is(0, "SHOW") {
        return None;
    }
    let (query, name, next) = if is(1, "TABLES") {
        let query = "SELECT TABLE_NAME FROM information_schema_tables WHERE TRUE".to_string();
        (query, "TABLE_NAME", 2)
    } else if is(1, "COLUMNS") && is(2, "FROM") {
        let table = words.get(3)?.trim_matches('`').replace('\'', "''");
        let query = format!(
            "SELECT COLUMN_NAME AS Field, COLUMN_TYPE AS Type, IS_NULLABLE AS \"Null\", \
             COLUMN_KEY AS \"Key\", COLUMN_DEFAULT AS \"Default\", '' AS Extra \
             FROM information_schema_columns WHERE TABLE_NAME = '{table}'"
        );
        (query, "COLUMN_NAME", 4)
    } else if (is(1, "INDEX") || is(1, "INDEXES") || is(1, "KEYS")) && is(2, "FROM") {
        let table = words.get(3)?.trim_matches('`').replace('\'', "''");
        let query = format!(
            "SELECT TABLE_NAME AS \"Table\", NON_UNIQUE AS Non_unique, INDEX_NAME AS Key_name, \
             SEQ_IN_INDEX AS Seq_in_index, COLUMN_NAME AS Column_name \
             FROM information_schema_statistics WHERE TABLE_NAME = '{table}'"
        );
        (query, "INDEX_NAME", 4)
    } else {
        return None;
    };
    match words.len() - next {
        0 => Some(query),
        2 if is(next, "LIKE") => Some(format!("{query} AND {name} LIKE {}", words[next + 1])),
        _ => None,
    }
}

/// `text` cut at every comma outside quotes and brackets.
pub(crate) fn items(text: &str) -> Vec<&str> {
    let (mut depth, mut quote, mut start) = (0, None, 0);
    let mut out = Vec::new();
    for (at, c) in text.char_indices() {
        match (quote, c) {
            (Some(q), _) if q == c => quote = None,
            (Some(_), _) => {}
            (None, '\'' | '"' | '`') => quote = Some(c),
            (None, '(') => depth += 1,
            (None, ')') => depth -= 1,
            (None, ',') if depth == 0 => {
                out.push(text[start..at].trim());
                start = at + 1;
            }
            _ => {}
        }
    }
    out.push(text[start..].trim());
    out
}

/// `text` cut at spaces outside quotes and brackets; brackets stay with the
/// word before them.
pub(crate) fn words(text: &str) -> Vec<&str> {
    let (mut depth, mut quote, mut start) = (0, None, None);
    let mut out = Vec::new();
    for (at, c) in text.char_indices() {
        match (quote, c) {
            (Some(q), _) if q == c => quote = None,
            (Some(_), _) => {}
            (None, '\'' | '"' | '`') => quote = Some(c),
            (None, '(') => depth += 1,
            (None, ')') => depth -= 1,
            _ => {}
        }
        if c.is_whitespace() && depth == 0 && quote.is_none() {
            out.extend(start.take().map(|start: usize| &text[start..at]));
        } else {
            start.get_or_insert(at);
        }
    }
    out.extend(start.map(|start| &text[start..]));
    out
}

/// A `CREATE TABLE` in MySQL's words, as FiveM scripts ship them, in SQLite's:
/// without engine, character sets, comments and plain indexes. `None` when it
/// is not one, or already is SQLite's.
fn create_table(sql: &str) -> Option<String> {
    let sql = sql.trim();
    if !starts_with(sql, "CREATE TABLE") {
        return None;
    }
    let open = sql.find('(')?;
    let body = arguments(&sql[open..])?;
    let upper = sql.to_ascii_uppercase();
    let mysql = [
        "AUTO_INCREMENT",
        "ENGINE",
        "CHARSET",
        " KEY `",
        "INDEX ",
        "UNSIGNED",
        "ENUM",
    ];
    if !mysql.iter().any(|word| upper.contains(word)) || upper.contains("AUTOINCREMENT") {
        return None;
    }
    let mut lines = Vec::new();
    // The column that counts up is the primary key by itself in SQLite.
    let mut counter = false;
    let mut keys = Vec::new();
    for item in items(body) {
        let parts = words(item);
        let is = |at: usize, name: &str| {
            let word = parts.get(at).map(|w| w.split('(').next().unwrap_or(w));
            word.is_some_and(|w| w.eq_ignore_ascii_case(name))
        };
        // The columns in the brackets, without lengths such as `name`(50).
        let columns = || {
            let list = item.find('(').and_then(|at| arguments(&item[at..]))?;
            let name = |c: &&str| c.split(['(', ' ']).next().unwrap_or_default().to_string();
            Some(items(list).iter().map(name).collect::<Vec<_>>().join(", "))
        };
        if is(0, "PRIMARY") {
            keys.push(format!("PRIMARY KEY ({})", columns()?));
        } else if is(0, "UNIQUE") {
            lines.push(format!("UNIQUE ({})", columns()?));
        } else if ["KEY", "INDEX", "FULLTEXT", "SPATIAL"]
            .iter()
            .any(|w| is(0, w))
        {
            // It only makes reading faster.
        } else if is(0, "FOREIGN") || is(0, "CONSTRAINT") && is(2, "FOREIGN") {
            let from = items(item).join(", ");
            let to = from.to_ascii_uppercase().find("REFERENCES")?;
            lines.push(format!("FOREIGN KEY ({}) {}", columns()?, &from[to..]));
        } else if is(0, "CONSTRAINT") || is(0, "CHECK") {
            lines.push(item.to_string());
        } else {
            let (line, counts) = column(&parts)?;
            counter |= counts;
            lines.push(line);
        }
    }
    if !counter {
        lines.append(&mut keys);
    }
    Some(format!("{}({})", &sql[..open], lines.join(", ")))
}

/// One column of `create_table`, and whether it counts up by itself.
pub(crate) fn column(parts: &[&str]) -> Option<(String, bool)> {
    let (name, kind) = (parts.first()?, parts.get(1)?);
    let rest = &parts[2..];
    if rest
        .iter()
        .any(|w| w.eq_ignore_ascii_case("AUTO_INCREMENT"))
    {
        return Some((format!("{name} INTEGER PRIMARY KEY AUTOINCREMENT"), true));
    }
    let kind = if starts_with(kind, "ENUM") {
        "TEXT"
    } else {
        kind
    };
    let mut out = format!("{name} {kind}");
    let mut at = 0;
    while let Some(word) = rest.get(at) {
        let next = rest.get(at + 1).copied().unwrap_or_default();
        let upper = word.to_ascii_uppercase();
        at += match upper.as_str() {
            "UNSIGNED" | "ZEROFILL" => 1,
            "COLLATE" | "COMMENT" | "CHARSET" => 2,
            "CHARACTER" => 3,
            "ON" if next.eq_ignore_ascii_case("UPDATE") => 3,
            _ if upper.starts_with("CURRENT_TIMESTAMP") || upper.starts_with("NOW(") => {
                let digits = word.split_once('(').map_or("", |(_, d)| d);
                out.push_str(&format!(" ({})", time_now(digits.trim_end_matches(')'))));
                1
            }
            _ => {
                out.push(' ');
                out.push_str(word);
                1
            }
        };
    }
    Some((out, false))
}

/// The text between `(` at the start of `text` and its closing `)`.
pub(crate) fn arguments(text: &str) -> Option<&str> {
    let mut depth = 0;
    let mut quote = None;
    for (at, c) in text.char_indices() {
        match (quote, c) {
            (Some(q), _) if q == c => quote = None,
            (Some(_), _) => {}
            (None, '\'' | '"' | '`') => quote = Some(c),
            (None, '(') => depth += 1,
            (None, ')') => {
                depth -= 1;
                if depth == 0 {
                    return Some(&text[1..at]);
                }
            }
            _ if depth == 0 => return None,
            _ => {}
        }
    }
    None
}

pub(crate) fn starts_with(text: &str, start: &str) -> bool {
    text.get(..start.len())
        .is_some_and(|t| t.eq_ignore_ascii_case(start))
}

/// Binds a list to `?`/`?NNN` and a table to `@name`/`:name`/`$name` (the
/// key may be written with or without its prefix). Missing values are NULL,
/// as Lua lists stop at the first nil.
fn bind(stmt: &mut Statement, params: &Json) -> Result<()> {
    let mut next = 0;
    for index in 1..=stmt.parameter_count() {
        let name = stmt.parameter_name(index).map(str::to_string);
        let value = match (params, name.as_deref()) {
            (Json::Array(list), None) => {
                next += 1;
                list.get(next - 1)
            }
            (Json::Array(list), Some(n)) if n.starts_with('?') => {
                let at = n[1..].parse::<usize>().unwrap_or(next + 1);
                next = at;
                list.get(at.wrapping_sub(1))
            }
            (Json::Object(map), Some(n)) => {
                let bare = &n[1..];
                [
                    n.to_string(),
                    bare.to_string(),
                    format!("@{bare}"),
                    format!(":{bare}"),
                ]
                .iter()
                .find_map(|key| map.get(key))
            }
            (Json::Object(map), None) => {
                next += 1;
                map.get(&next.to_string())
            }
            _ => None,
        };
        stmt.raw_bind_parameter(index, to_sql(value.unwrap_or(&Json::Null)))?;
    }
    Ok(())
}

fn to_sql(value: &Json) -> Sql {
    match value {
        Json::Null => Sql::Null,
        Json::Bool(b) => Sql::Integer(*b as i64),
        Json::Number(n) => match n.as_i64() {
            Some(i) => Sql::Integer(i),
            None => Sql::Real(n.as_f64().unwrap_or(0.0)),
        },
        Json::String(s) => Sql::Text(s.clone()),
        // Tables are stored as JSON text, for columns such as `money` or `metadata`.
        other => Sql::Text(other.to_string()),
    }
}

fn from_sql(value: Sql) -> Json {
    match value {
        Sql::Null => Json::Null,
        Sql::Integer(i) => json!(i),
        Sql::Real(f) => serde_json::Number::from_f64(f).map_or(Json::Null, Json::Number),
        Sql::Text(s) => Json::String(s),
        Sql::Blob(b) => Json::String(String::from_utf8_lossy(&b).into_owned()),
    }
}

/// A row as a table; NULL columns are left out, so they read as nil in Lua.
fn object(row: Vec<(String, Json)>) -> Json {
    Json::Object(
        row.into_iter()
            .filter(|(_, v)| !v.is_null())
            .collect::<Map<_, _>>(),
    )
}

fn changes(affected: u64, insert_id: i64) -> Json {
    // SQLite counts an updated row once, so there are no duplicates to take off.
    json!({ "affectedRows": affected, "insertId": insert_id, "changedRows": affected,
        "info": format!("Records: {affected}  Duplicates: 0  Warnings: 0") })
}

/// A single value, a row or rows; the new id of an INSERT, otherwise the number
/// of changed rows.
fn prepared(sql: &str, outcome: Outcome) -> Json {
    let insert = sql
        .trim_start()
        .get(..6)
        .is_some_and(|w| w.eq_ignore_ascii_case("INSERT"));
    match outcome {
        Outcome::Rows(mut rows) if rows.len() == 1 => {
            let row = rows.remove(0);
            if row.len() == 1 {
                row.into_iter().next().unwrap().1
            } else {
                object(row)
            }
        }
        Outcome::Rows(rows) if rows.is_empty() => Json::Null,
        Outcome::Rows(rows) => Json::Array(rows.into_iter().map(object).collect()),
        Outcome::Changes {
            affected,
            insert_id,
        } => json!(if insert { insert_id } else { affected as i64 }),
    }
}

/// An empty database in memory, set up as the real one.
#[cfg(test)]
pub(crate) fn memory() -> Connection {
    let conn = Connection::open_in_memory().unwrap();
    schema_views(&conn).unwrap();
    mysql::add_functions(&conn).unwrap();
    conn
}

#[cfg(test)]
mod tests {
    use super::*;

    fn db() -> Connection {
        let conn = Connection::open_in_memory().unwrap();
        conn.execute_batch(
            "CREATE TABLE players (id INTEGER PRIMARY KEY AUTOINCREMENT, license TEXT UNIQUE, cash INTEGER, job TEXT);
             CREATE TABLE sare_migrations (resource TEXT, name TEXT, applied_at INTEGER DEFAULT 0, PRIMARY KEY (resource, name));",
        )
        .unwrap();
        conn
    }

    #[test]
    fn queries_return_oxmysql_shapes() {
        let conn = db();
        let insert = "INSERT INTO players (license, cash) VALUES (?, ?)";
        assert_eq!(
            Db::execute(&conn, Mode::Insert, insert, &json!(["a", 10])).unwrap(),
            json!(1)
        );
        let named = "INSERT INTO players (license, cash) VALUES (@license, :cash)";
        let result = Db::execute(
            &conn,
            Mode::Query,
            named,
            &json!({"license": "b", "@cash": 20}),
        )
        .unwrap();
        assert_eq!(
            result,
            json!({"affectedRows": 1, "insertId": 2, "changedRows": 1,
                "info": "Records: 1  Duplicates: 0  Warnings: 0"})
        );

        let rows = Db::execute(
            &conn,
            Mode::Query,
            "SELECT * FROM players ORDER BY id",
            &Json::Null,
        )
        .unwrap();
        // NULL `job` is left out of each row.
        assert_eq!(
            rows,
            json!([{"id": 1, "license": "a", "cash": 10}, {"id": 2, "license": "b", "cash": 20}])
        );
        let single = "SELECT cash FROM players WHERE license = ?";
        assert_eq!(
            Db::execute(&conn, Mode::Single, single, &json!(["b"])).unwrap(),
            json!({"cash": 20})
        );
        assert_eq!(
            Db::execute(&conn, Mode::Scalar, single, &json!(["a"])).unwrap(),
            json!(10)
        );
        assert_eq!(
            Db::execute(&conn, Mode::Scalar, single, &json!(["zz"])).unwrap(),
            Json::Null
        );
        let update = "UPDATE players SET cash = cash + ?";
        assert_eq!(
            Db::execute(&conn, Mode::Update, update, &json!([5])).unwrap(),
            json!(2)
        );

        assert_eq!(
            Db::execute(&conn, Mode::Prepare, single, &json!(["a"])).unwrap(),
            json!(15)
        );
        assert_eq!(
            Db::execute(&conn, Mode::Prepare, single, &json!([["a"], ["b"]])).unwrap(),
            json!([15, 25])
        );
        let raise = "UPDATE players SET cash = cash + 0 WHERE license = ?";
        for (lists, result) in [
            (json!([["a"]]), json!(1)),
            (json!([["a"], ["zz"]]), json!([1, 0])),
        ] {
            assert_eq!(
                Db::execute(&conn, Mode::Prepare, raise, &lists).unwrap(),
                result
            );
        }
        // Tables are stored as JSON text.
        let job = "UPDATE players SET job = ? WHERE id = 1";
        Db::execute(&conn, Mode::Update, job, &json!([{"name": "police"}])).unwrap();
        let stored = Db::execute(
            &conn,
            Mode::Scalar,
            "SELECT job FROM players WHERE id = 1",
            &Json::Null,
        );
        assert_eq!(stored.unwrap(), json!(r#"{"name":"police"}"#));

        assert!(Db::execute(&conn, Mode::Query, "SELEC nope", &Json::Null).is_err());
    }

    #[test]
    fn common_mysql_forms_work() {
        let conn = db();
        let upsert = "INSERT INTO players (license, cash) VALUES (:license, :cash) \
                      ON DUPLICATE KEY UPDATE cash = cash + VALUES(cash)";
        for _ in 0..2 {
            let params = json!({"license": "NOW()", "cash": 10});
            Db::execute(&conn, Mode::Update, upsert, &params).unwrap();
        }
        let scalar = |sql: &str| Db::execute(&conn, Mode::Scalar, sql, &Json::Null).unwrap();
        assert_eq!(
            scalar("SELECT cash FROM players WHERE license = 'NOW()'"),
            json!(20)
        );
        assert_eq!(
            scalar("SELECT LEFT('Hello, you', 5) FROM (SELECT 1) a LEFT JOIN (SELECT 2) b"),
            json!("Hello")
        );
        assert_eq!(
            scalar("SELECT JSON_VALUE('{\"a\":{\"b\":\"x\"}}', '$.a.b')"),
            json!("x")
        );
        assert_eq!(
            scalar("SELECT json_unquote(JSON_EXTRACT('{\"a\":\"x\"}', '$.a'))"),
            json!("x")
        );
        assert_eq!(
            scalar(
                "SELECT IF(CHAR_LENGTH('blå') = 3, GREATEST(1, LEAST(5, 9)), 0) ORDER BY RAND()"
            ),
            json!(5)
        );
        assert_eq!(scalar("SELECT CURDATE() = date(NOW())"), json!(1));
        // Times are written and read in the server's own time zone.
        assert_eq!(
            scalar("SELECT abs(UNIX_TIMESTAMP(NOW()) - UNIX_TIMESTAMP()) < 2"),
            json!(1)
        );
        // Unknown words, unclosed quotes and other alphabets pass through.
        for same in ["SELECT `NOW()`, 'å' æ", "SELECT 'NOW()", ""] {
            assert_eq!(translate(same), same);
        }
    }

    #[test]
    fn mysql_tables_can_be_made_and_looked_up() {
        let conn = db();
        schema_views(&conn).unwrap();
        let run = |mode, sql: &str| Db::execute(&conn, mode, sql, &Json::Null).unwrap();
        run(
            Mode::Query,
            "CREATE TABLE IF NOT EXISTS `cars` (
                `id` int(11) UNSIGNED NOT NULL AUTO_INCREMENT,
                `license` varchar(50) COLLATE utf8mb4_unicode_ci DEFAULT NULL,
                `mods` longtext CHARACTER SET utf8mb4 COLLATE utf8mb4_bin DEFAULT NULL,
                `kind` enum('car','boat, big') NOT NULL DEFAULT 'car' COMMENT 'what, it is',
                `made` timestamp NOT NULL DEFAULT current_timestamp() ON UPDATE current_timestamp(),
                `plate` varchar(15) NOT NULL,
                PRIMARY KEY (`id`) USING BTREE,
                UNIQUE KEY `plate` (`plate`(10)),
                KEY `kind` (`kind`, `id` DESC),
                CONSTRAINT `owner` FOREIGN KEY (`license`) REFERENCES `players` (`license`) ON DELETE CASCADE
            ) ENGINE=InnoDB AUTO_INCREMENT=1 DEFAULT CHARSET=utf8mb4;",
        );
        for _ in 0..2 {
            run(
                Mode::Update,
                "INSERT IGNORE INTO cars (plate) VALUES ('A1')",
            );
        }
        let car = run(Mode::Single, "SELECT * FROM cars");
        assert_eq!((&car["id"], &car["kind"]), (&json!(1), &json!("car")));
        assert!(car["made"].as_str().unwrap().starts_with("20"));
        assert_eq!(run(Mode::Scalar, "SELECT COUNT(*) FROM cars"), json!(1));
        let column = "SHOW COLUMNS FROM `cars` LIKE 'plate'";
        assert_eq!(run(Mode::Single, column)["Field"], "plate");
        assert_eq!(
            run(Mode::Query, "SHOW COLUMNS FROM `cars`")
                .as_array()
                .unwrap()
                .len(),
            6
        );
        assert_eq!(run(Mode::Single, "SHOW TABLES LIKE 'boats'"), Json::Null);
        assert_eq!(
            run(Mode::Single, "SHOW TABLES LIKE 'cars'")["TABLE_NAME"],
            "cars"
        );
        let key = "SELECT COLUMN_NAME FROM information_schema.KEY_COLUMN_USAGE
                   WHERE TABLE_SCHEMA = DATABASE() AND REFERENCED_TABLE_NAME = 'players'";
        assert_eq!(run(Mode::Scalar, key), "license");
        let minutes = "SELECT (UNIX_TIMESTAMP(NOW()) - UNIX_TIMESTAMP(DATE_SUB(NOW(), INTERVAL 2 HOUR))) / 60";
        assert_eq!(run(Mode::Scalar, minutes), json!(120));
        // SQLite's own words stay as they are.
        assert!(create_table("CREATE TABLE a (id INTEGER PRIMARY KEY, b TEXT)").is_none());
    }

    #[test]
    fn transactions_are_all_or_nothing() {
        let conn = db();
        let ok = [
            (
                "INSERT INTO players (license) VALUES (?)".to_string(),
                json!(["a"]),
            ),
            ("UPDATE players SET cash = 1".to_string(), Json::Null),
        ];
        Db::transaction(&conn, &ok).unwrap();
        let bad = [
            ("UPDATE players SET cash = 2".to_string(), Json::Null),
            (
                "INSERT INTO players (license) VALUES (?)".to_string(),
                json!(["a"]),
            ),
        ];
        assert!(Db::transaction(&conn, &bad).is_err());
        let cash = Db::execute(&conn, Mode::Scalar, "SELECT cash FROM players", &Json::Null);
        assert_eq!(cash.unwrap(), json!(1));
    }

    #[test]
    fn migrations_run_once_in_name_order() {
        let conn = db();
        let folder = std::env::temp_dir().join(format!("sare-db-migrate-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&folder);
        std::fs::create_dir_all(folder.join("migrations")).unwrap();
        std::fs::write(
            folder.join("migrations/002_cars.sql"),
            "ALTER TABLE cars ADD plate TEXT;",
        )
        .unwrap();
        std::fs::write(
            folder.join("migrations/001_cars.sql"),
            "CREATE TABLE cars (id INTEGER);",
        )
        .unwrap();
        std::fs::write(folder.join("migrations/notes.txt"), "not sql").unwrap();
        assert_eq!(
            Db::migrate(&conn, "res", &folder).unwrap(),
            ["001_cars.sql", "002_cars.sql"]
        );
        assert!(Db::migrate(&conn, "res", &folder).unwrap().is_empty());
        // A failing migration is rolled back and stays pending.
        std::fs::write(
            folder.join("migrations/003_bad.sql"),
            "CREATE TABLE x (a); SELEC;",
        )
        .unwrap();
        assert!(Db::migrate(&conn, "res", &folder).is_err());
        let x = conn.query_row(
            "SELECT count(*) FROM sqlite_master WHERE name = 'x'",
            [],
            |r| r.get::<_, i64>(0),
        );
        assert_eq!(x.unwrap(), 0);
        let _ = std::fs::remove_dir_all(&folder);
    }
}
