---@meta
-- SARE world script API, for autocomplete in VS Code (Lua extension by
-- sumneko / LuaLS). Written by SARE Studio; changes here are replaced.
-- Full guide: docs/world-scripts.md in the SARE repository.

---@class Vector
---@field x number
---@field y number
---@field z number
---@operator add(Vector): Vector
---@operator sub(Vector): Vector
---@operator mul(number): Vector
local Vector = {}
---@return number
function Vector:length() end
---@param other Vector
---@return number
function Vector:distance(other) end

---@class Color

---@class Connection
local Connection = {}
function Connection:disconnect() end

---@class Timer
local Timer = {}
function Timer:stop() end

---@alias AttributeValue boolean|number|string|Vector|nil
---@alias EventName "enter"|"leave"|"use"|"checkpoint"|"finish"|"join"|"quit"|string

---@class Object
---@field id integer
---@field name string
---@field visible boolean Set to show or hide the object.
---@field position Vector Set to move it at once.
---@field heading number Degrees, 0 faces north.
---@field color Color|nil `rgb(r, g, b)`, or nil for its own colours.
---@field tags string[]
---@field original Object|nil The object a copy was made from.
---@field exists boolean False once a copy is destroyed.
local Object = {}
function Object:show() end
function Object:hide() end
function Object:toggle() end
---@param to Vector
---@param seconds number
---@param heading? number
function Object:moveTo(to, seconds, heading) end
---@param heading number
---@param seconds number
function Object:turnTo(heading, seconds) end
---@param event EventName
---@param fn fun(player: Player, object: Object, ...)
---@return Connection
function Object:on(event, fn) end
---@param at? Vector
---@param heading? number
---@return Object
function Object:clone(at, heading) end
function Object:destroy() end
---@param name string
---@return AttributeValue
function Object:get(name) end
---@param name string
---@param value AttributeValue
function Object:set(name, value) end
---@param tag string
---@return boolean
function Object:hasTag(tag) end
---@param tag string
function Object:addTag(tag) end
---@param tag string
function Object:removeTag(tag) end

---@class Player
---@field id integer
---@field name string
---@field position Vector|nil nil until the player has spawned.
---@field driving boolean
local Player = {}
---@param text string
---@param seconds? number
function Player:message(text, seconds) end
---@param to Object|Vector
---@param heading? number
function Player:teleport(to, heading) end
---@param name string
---@param text string|nil
function Player:hud(name, text) end

---@class Script
---@field name string
---@field object Object|nil The object this script is on (nil for world scripts).
script = {}

---@class World
world = {}
---@param name string
---@return Object|nil
function world.find(name) end
---@return Object[]
function world.objects() end
---@return Player[]
function world.players() end
---@param tag string
---@return Object[]
function world.tagged(tag) end
---@param text string
---@param seconds? number
function world.message(text, seconds) end
---@param name string
---@param text string|nil
function world.hud(name, text) end
---@return integer
function world.hour() end
---@param hour integer 0-23
function world.setHour(hour) end
---@return "clear"|"cloudy"|"rain"|"fog"
function world.weather() end
---@param name "clear"|"cloudy"|"rain"|"fog"
function world.setWeather(name) end
---@return number
function world.time() end
---@overload fun(event: "join"|"quit", fn: fun(player: Player)): Connection
---@overload fun(event: "enter"|"leave"|"use", fn: fun(player: Player, object: Object)): Connection
---@overload fun(event: "checkpoint", fn: fun(player: Player, race: string, number: integer, total: integer)): Connection
---@overload fun(event: "finish", fn: fun(player: Player, race: string, seconds: number)): Connection
---@overload fun(event: "enter"|"leave"|"use", target: Object|string, fn: fun(player: Player, object: Object)): Connection
---@param event EventName
---@param target_or_fn Object|string|fun(...)
---@param fn? fun(...)
---@return Connection
function world.on(event, target_or_fn, fn) end
---@param name string
function world.emit(name, ...) end

---@param x number
---@param y number
---@param z number
---@return Vector
function vector(x, y, z) end
---@param r number
---@param g number
---@param b number
---@return Color
function rgb(r, g, b) end
---@param seconds number
function wait(seconds) end
---@param fn fun()
function spawn(fn) end
---@param seconds number
---@param fn fun()
function delay(seconds, fn) end
---@param seconds number
---@param fn fun()
---@return Timer
function every(seconds, fn) end
