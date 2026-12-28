//! Lua scripting shared by the server and the game client: CfxLua translation,
//! the common FiveM-style prelude, client script bundles, the sandboxed client
//! script host and the UI model it drives, and the host of Build Mode's
//! world scripts.
pub mod bundle;
pub mod cfxlua;
pub mod client;
mod controls;
pub mod convars;
pub mod js;
pub mod json;
pub mod kvp;
pub mod msgpack;
pub mod ui;
pub mod vehicle;
pub mod web;
pub mod world;

/// Runs a script file's code as a thread, so that it can `Wait` outside a
/// function, as in FiveM.
pub fn run_script(lua: &mlua::Lua, chunk: mlua::Function) -> mlua::Result<()> {
    lua.globals()
        .get::<mlua::Function>("__sare_run")?
        .call(chunk)
}

/// CfxLua's `os.nanotime` and `os.microtime`: time since the script started, for
/// measuring how long something takes.
pub fn add_clocks(lua: &mlua::Lua, os: &mlua::Table) -> mlua::Result<()> {
    let started = std::time::Instant::now();
    os.set(
        "nanotime",
        lua.create_function(move |_, ()| Ok(started.elapsed().as_nanos() as i64))?,
    )?;
    os.set(
        "microtime",
        lua.create_function(move |_, ()| Ok(started.elapsed().as_micros() as i64))?,
    )
}

/// Which resource and export answer a call to `asked`'s `export`. `resource` is
/// the one that has or `provide`s that name. If it has no such export, a script
/// may still answer FiveM's event for it, which common.lua keeps as an export.
pub fn find_export(
    exports: &std::collections::BTreeSet<(String, String)>,
    asked: &str,
    resource: String,
    export: String,
) -> mlua::Result<(String, String)> {
    let wanted = (resource, export);
    if exports.contains(&wanted) {
        return Ok(wanted);
    }
    let (resource, export) = wanted;
    let event = format!("__cfx_export_{asked}_{export}");
    exports
        .iter()
        .find(|(_, name)| *name == event)
        .cloned()
        .ok_or_else(|| {
            mlua::Error::runtime(format!("No such export {export} in resource {resource}"))
        })
}

/// Scheduler, events, exports, function references, vectors, json and the
/// CfxLua library. Each side appends its own prelude to this chunk.
pub const COMMON_PRELUDE: &str = include_str!("common.lua");
