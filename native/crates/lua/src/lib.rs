//! Lua scripting shared by the server and the game client: CfxLua translation,
//! the common FiveM-style prelude, client script bundles, the sandboxed client
//! script host and the UI model it drives, and the host of Build Mode's
//! world scripts.
pub mod bundle;
pub mod cfxlua;
pub mod client;
mod controls;
pub mod js;
pub mod json;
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

/// Scheduler, events, exports, function references, vectors, json and the
/// CfxLua library. Each side appends its own prelude to this chunk.
pub const COMMON_PRELUDE: &str = include_str!("common.lua");
