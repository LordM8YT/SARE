//! `msgpack`, as FiveM's Lua runtime provides it. Values pass through JSON,
//! so binary strings and integer-keyed maps are not preserved exactly.
use mlua::{serde::ser::Options as SerializeOptions, Lua, LuaSerdeExt, Table, Value};
use serde_json::Value as Json;

/// The global `msgpack` table; `options` say how JSON becomes Lua values.
pub fn table(lua: &Lua, options: SerializeOptions) -> mlua::Result<Table> {
    let msgpack = lua.create_table()?;
    msgpack.set("pack", lua.create_function(pack)?)?;
    msgpack.set(
        "pack_args",
        lua.create_function(|lua, args: mlua::Variadic<Value>| {
            pack(lua, Value::Table(lua.create_sequence_from(args)?))
        })?,
    )?;
    msgpack.set(
        "unpack",
        lua.create_function(move |lua, data: mlua::LuaString| {
            let json: Json =
                rmp_serde::from_slice(&data.as_bytes()).map_err(mlua::Error::external)?;
            lua.to_value_with(&json, options)
        })?,
    )?;
    msgpack.set(
        "setoption",
        lua.create_function(|_, _: mlua::MultiValue| Ok(()))?,
    )?;
    Ok(msgpack)
}

fn pack(lua: &Lua, value: Value) -> mlua::Result<mlua::LuaString> {
    let json = crate::json::to_json(&value)?;
    lua.create_string(rmp_serde::to_vec(&json).map_err(mlua::Error::external)?)
}
