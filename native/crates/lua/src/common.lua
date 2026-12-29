-- FiveM-compatible scheduler, events, vectors and exports for one resource,
-- shared by the server and the client. Rust provides the __sare natives;
-- the server or client prelude is appended to this chunk.
local native = __sare
__sare = nil
local type = type -- scripts get one that knows vectors, below
local vector_meta = { __vector = true }

-- A resource that starts late starts with the clock everyone has: its first
-- timers are set before its first tick.
local threads, now = {}, GetGameTimer and GetGameTimer() or 0
local handlers, net_safe, next_handler = {}, {}, 0
local cancelled = false
local resource_name = GetCurrentResourceName()
local function sleep(co, ms)
  if coroutine.status(co) == 'dead' then return end
  threads[#threads + 1] = { co = co, wake = now + math.max(0, tonumber(ms) or 0) }
end

-- Function references. A function crossing a resource boundary (export
-- arguments and results, local event arguments) becomes
-- { __cfx_functionReference = 'resource:id' }; the receiver gets a callable
-- proxy. The server frees references that no proxy holds.
local refs, released = {}, {}
local ref_meta = {}
local function encode(value, depth)
  local kind = type(value)
  if kind == 'function' then
    local key, id = native.ref_new()
    refs[id] = value
    return { __cfx_functionReference = key }
  end
  if kind ~= 'table' or depth > 32 then return value end
  local ref = rawget(value, '__cfx_functionReference')
  if ref then return { __cfx_functionReference = ref } end
  local copy
  for key, item in pairs(value) do
    local encoded = encode(item, depth + 1)
    if not rawequal(encoded, item) then
      if not copy then
        copy = {}
        for k, v in pairs(value) do copy[k] = v end
      end
      copy[key] = encoded
    end
  end
  return copy or value
end
-- Decodes in place: values from the server are always fresh copies.
-- Clients cannot send function references (`from_net`).
local function decode(value, depth, from_net)
  if type(value) ~= 'table' or depth > 32 then return value end
  if rawget(value, '__sare_vector') then
    local vector = {}
    for _, axis in ipairs({ 'x', 'y', 'z', 'w' }) do
      local n = tonumber(value[axis])
      vector[axis] = n and n + 0.0
    end
    return vector.x and vector.y and setmetatable(vector, vector_meta) or nil
  end
  local ref = not from_net and rawget(value, '__cfx_functionReference')
  if type(ref) == 'string' then
    local owner, id = ref:match('^(.*):(%d+)$')
    if owner == resource_name then
      return refs[tonumber(id)] or function() error(('function reference %s no longer exists'):format(ref), 2) end
    end
    native.ref_retain(ref)
    return setmetatable({ __cfx_functionReference = ref }, ref_meta)
  end
  if rawget(value, '__sare_numbered') then
    local plain = {}
    for key, item in pairs(value) do
      if key ~= '__sare_numbered' then
        plain[type(key) == 'string' and key:match('^%-?%d+$') and math.tointeger(tonumber(key)) or key] = item
      end
    end
    value = plain
  end
  for key, item in pairs(value) do value[key] = decode(item, depth + 1, from_net) end
  return value
end
local function pack(...) return { n = select('#', ...), ... } end
-- Another resource's function may `Wait`, which cannot reach through the call
-- between the two Lua states. Then `serve` returns { __sare_later = subscribe }
-- at once and the function goes on as a thread of its own resource, while
-- `results` waits for its return values in the calling thread.
local function serve(fn, args)
  local finished, listener
  local co = coroutine.create(function()
    finished = pack(pcall(fn, table.unpack(args, 1, args.n or #args)))
    if listener then listener(table.unpack(finished, 1, finished.n)) end
  end)
  local ok, ms = coroutine.resume(co)
  -- The time limit can stop the thread outside the pcall above.
  if not ok then error(ms, 0) end
  if finished then
    if not finished[1] then error(finished[2], 0) end
    return encode(pack(table.unpack(finished, 2, finished.n)), 0)
  end
  sleep(co, ms)
  return encode(pack({ __sare_later = function(fn)
    if finished then fn(table.unpack(finished, 1, finished.n)) else listener = fn end
  end }), 0)
end
local function results(answer)
  answer = decode(answer, 0)
  local later = answer[1]
  if type(later) ~= 'table' or not rawget(later, '__sare_later') then
    return table.unpack(answer, 1, answer.n or #answer)
  end
  local wait = promise.new()
  later.__sare_later(function(...) wait:resolve(pack(...)) end)
  answer = Citizen.Await(wait)
  if not answer[1] then error(answer[2], 0) end
  return table.unpack(answer, 2, answer.n)
end
ref_meta.__call = function(self, ...)
  return results(native.call_ref(rawget(self, '__cfx_functionReference'), encode(pack(...), 0)))
end
-- Finalizers only queue: the release reaches the server at the next tick.
ref_meta.__gc = function(self) released[#released + 1] = rawget(self, '__cfx_functionReference') end
function __sare_ref_call(id, args)
  local fn = refs[tonumber(id)]
  if not fn then error(('function reference %s:%s no longer exists'):format(resource_name, id)) end
  return serve(fn, decode(args, 0))
end
function __sare_ref_free(id) refs[id] = nil end

-- The safe standard library has no `debug`; errors keep their file:line.
local traceback = debug and debug.traceback or function(_, message) return message end
local function resume(co, ...)
  local ok, value = coroutine.resume(co, ...)
  if ok then sleep(co, value) else native.error(traceback(co, tostring(value))) end
end
-- A script file; its error goes to the caller, which counts failed files.
function __sare_run(chunk)
  local co = coroutine.create(chunk)
  local ok, value = coroutine.resume(co)
  if not ok then error(traceback(co, tostring(value)), 0) end
  sleep(co, value)
end

-- CfxLua syntax in chunks loaded at runtime (ox_lib loads its modules with
-- LoadResourceFile + load); `a?.b` compiles to __cfx_safe(a, 'b').
local raw_load = load
function load(chunk, ...)
  if type(chunk) == 'string' then chunk = native.cfxlua(chunk) end
  return raw_load(chunk, ...)
end
function __cfx_safe(value, key)
  if not value then return nil end
  return value[key]
end

-- `local _ <close> = defer(fn)` runs fn when the block ends, also by an error.
function defer(fn) return setmetatable({}, { __close = function(_, err) fn(err) end }) end
-- CfxLua library additions used by ox_lib and Qbox.
function table.clone(t)
  local copy = {}
  for k, v in pairs(t) do copy[k] = v end
  return setmetatable(copy, getmetatable(t))
end
function table.wipe(t)
  for k in pairs(t) do t[k] = nil end
  return t
end
function table.create() return {} end
-- 'empty', 'array' (keys 1..n), 'hash' (no array keys) or 'mixed'.
function table.type(t)
  if type(t) ~= 'table' then return nil end
  if next(t) == nil then return 'empty' end
  local n, array, other = #t, 0, 0
  for k in pairs(t) do
    if math.type(k) == 'integer' and k >= 1 and k <= n then array = array + 1 else other = other + 1 end
  end
  if other == 0 then return 'array' end
  return array == 0 and 'hash' or 'mixed'
end
-- string.strsplit(delimiter, text[, pieces]) returns the parts. Every character
-- of `delimiter` splits, as in FiveM.
function string.strsplit(delimiter, text, pieces)
  local parts, at = {}, 1
  local set = '[' .. delimiter:gsub('%W', '%%%0') .. ']'
  while not pieces or #parts < pieces - 1 do
    local from, to = text:find(set, at)
    if not from then break end
    parts[#parts + 1] = text:sub(at, from - 1)
    at = to + 1
  end
  parts[#parts + 1] = text:sub(at)
  return table.unpack(parts)
end
function string.strjoin(delimiter, ...) return table.concat({ ... }, delimiter) end
function string.strtrim(text, chars)
  chars = chars and ('[' .. chars:gsub('[%]%^%-]', '%%%0') .. ']') or '%s'
  return (text:gsub('^' .. chars .. '+', ''):gsub(chars .. '+$', ''))
end
if io then
  function io.readdir(path)
    local names = native.readdir(path)
    if not names then return nil end
    local i = 0
    return {
      lines = function() return function() i = i + 1 return names[i] end end,
      close = function() end,
    }
  end
end

Citizen = {}
local thread_ids = 0
local thread_of = setmetatable({}, { __mode = 'v' })
local function new_thread(fn)
  thread_ids = thread_ids + 1
  local co = coroutine.create(fn)
  thread_of[thread_ids] = co
  return co, thread_ids
end
-- The thread's number is returned and given to `fn`, for TerminateThread. It
-- starts at the next tick, so what stands below it in the file runs first.
function Citizen.CreateThread(fn)
  local co, id = new_thread(fn)
  threads[#threads + 1] = { co = co, wake = now, id = id }
  return id
end
function Citizen.CreateThreadNow(fn)
  local co, id = new_thread(fn)
  resume(co, id)
  return id
end
function TerminateThread(id)
  local co = thread_of[id]
  thread_of[id] = nil
  for i = #threads, 1, -1 do
    if threads[i].co == co then table.remove(threads, i) end
  end
end
function IsThreadActive(id)
  local co = thread_of[id]
  return co ~= nil and coroutine.status(co) ~= 'dead'
end
function Citizen.Wait(ms)
  local _, main = coroutine.running()
  if main then error('Wait can only be called inside a thread or event handler', 2) end
  coroutine.yield(ms or 0)
end
function Citizen.SetTimeout(ms, fn)
  return Citizen.CreateThreadNow(function() Citizen.Wait(ms) fn() end)
end
function print(...)
  local parts = {}
  for i = 1, select('#', ...) do parts[i] = tostring((select(i, ...))) end
  native.print(table.concat(parts, '	'))
end
Citizen.Trace = print
-- Natives have names here, not numbers. ox_lib's callbacks ask for this one
-- when they report an error.
function Citizen.ResultAsString() end
function Citizen.InvokeNative(hash)
  if hash == 0xD70C3BCA then return debug.traceback and debug.traceback() or '' end
  error('Citizen.InvokeNative does not work in SARE: call the native by its name', 2)
end
CreateThread, Wait, SetTimeout = Citizen.CreateThread, Citizen.Wait, Citizen.SetTimeout
CreateThreadNow = Citizen.CreateThreadNow

function __sare_tick(time)
  now = time
  if #released > 0 then
    local list = released
    released = {}
    native.ref_release(list)
  end
  local ready, waiting = {}, {}
  for _, thread in ipairs(threads) do
    if thread.wake <= now then ready[#ready + 1] = thread else waiting[#waiting + 1] = thread end
  end
  threads = waiting
  for _, thread in ipairs(ready) do resume(thread.co, thread.id) end
end

function AddEventHandler(name, fn)
  -- FiveM asks for an export with this event, and scripts answer it to have
  -- exports in another resource's name: exports['qb-core']:GetCoreObject().
  if type(name) == 'string' and name:find('^__cfx_export_') then
    exports(name, function(...)
      local export
      fn(function(answer) export = answer end)
      return export(...)
    end)
  end
  next_handler = next_handler + 1
  -- The server only calls resources that listen for an event.
  if native.listen and not handlers[name] then native.listen(name) end
  local list = handlers[name] or {}
  handlers[name] = list
  list[#list + 1] = { id = next_handler, fn = fn }
  return { key = next_handler, name = name }
end
function RemoveEventHandler(handle)
  local list = handle and handlers[handle.name]
  if not list then return end
  for i, entry in ipairs(list) do
    if entry.id == handle.key then table.remove(list, i) return end
  end
end
function RegisterNetEvent(name, fn)
  net_safe[name] = true
  if fn then return AddEventHandler(name, fn) end
end
RegisterServerEvent = RegisterNetEvent
function CancelEvent() cancelled = true end
function WasEventCanceled() return native.was_cancelled() end

-- Returns true when a handler cancelled the event.
function __sare_event(name, src, args, from_net)
  if from_net and not net_safe[name] then
    if handlers[name] then
      native.print(('event %s was not safe for net, use RegisterNetEvent'):format(name))
    end
    return false
  end
  local list = handlers[name]
  if not list then return false end
  args = decode(args, 0, from_net)
  local kick_reason
  if name == 'playerConnecting' and not from_net and DropPlayer then
    -- The player is already in the session: a rejection drops them.
    args = pack(args[1], function(reason) kick_reason = tostring(reason) end, {
      defer = function() end,
      update = function() end,
      presentCard = function() end,
      handover = function() end,
      done = function(reason)
        if reason then DropPlayer(src, tostring(reason)) end
      end,
    })
  end
  cancelled = false
  local snapshot = { table.unpack(list) }
  for _, entry in ipairs(snapshot) do
    resume(coroutine.create(function()
      source = src
      entry.fn(table.unpack(args, 1, args.n or #args))
    end))
  end
  local result = cancelled
  cancelled = false
  if result and name == 'playerConnecting' and not from_net and DropPlayer then
    DropPlayer(src, kick_reason or 'Connection rejected by the server.')
  end
  return result
end

function TriggerEvent(name, ...) native.trigger(name, encode(pack(...), 0)) end

local commands = {}
function RegisterCommand(name, fn, restricted)
  commands[name:lower()] = fn
  native.register_command(name, restricted == true)
end
function __sare_command(name, src, args, raw)
  local fn = commands[name]
  if fn then resume(coroutine.create(function() fn(src, args, raw) end)) end
end

-- Exports: exports('name', fn) and exports.resource:name(...)
local own_exports = {}
function __sare_export_call(name, args)
  local fn = own_exports[name]
  if not fn then error(('No such export %s in resource %s'):format(name, resource_name)) end
  return serve(fn, decode(args, 0))
end
exports = setmetatable({}, {
  __call = function(_, name, fn)
    own_exports[name] = fn
    native.export(name)
  end,
  __index = function(_, resource)
    local proxy = {}
    return setmetatable(proxy, {
      __index = function(_, name)
        -- As in FiveM the first argument is always dropped: call
        -- exports.res:name(...) (ox_lib calls exports.res.name(nil, ...)).
        return function(_, ...)
          return results(native.call_export(resource, name, encode(pack(...), 0)))
        end
      end,
    })
  end,
})

-- vector2/3/4 with arithmetic and #(a - b) distance, like the FiveM runtime.
local function make(x, y, z, w)
  return setmetatable({ x = x, y = y, z = z, w = w }, vector_meta)
end
local function parts(v) return v.x or 0, v.y or 0, v.z, v.w end
local function combine(a, b, op)
  if type(a) == 'number' then a = make(a, a, b.z and a, b.w and a) end
  if type(b) == 'number' then
    return make(op(a.x, b), op(a.y, b), a.z and op(a.z, b), a.w and op(a.w, b))
  end
  local ax, ay, az, aw = parts(a)
  local bx, by, bz, bw = parts(b)
  return make(op(ax, bx), op(ay, by), az and op(az, bz or 0), aw and op(aw, bw or 0))
end
vector_meta.__add = function(a, b) return combine(a, b, function(x, y) return x + y end) end
vector_meta.__sub = function(a, b) return combine(a, b, function(x, y) return x - y end) end
vector_meta.__mul = function(a, b) return combine(a, b, function(x, y) return x * y end) end
vector_meta.__div = function(a, b) return combine(a, b, function(x, y) return x / y end) end
vector_meta.__unm = function(a) return make(-a.x, -a.y, a.z and -a.z, a.w and -a.w) end
vector_meta.__len = function(a) return math.sqrt(a.x * a.x + a.y * a.y + (a.z or 0) ^ 2 + (a.w or 0) ^ 2) end
vector_meta.__eq = function(a, b) return a.x == b.x and a.y == b.y and a.z == b.z and a.w == b.w end
vector_meta.__tostring = function(a)
  local values = { a.x, a.y, a.z, a.w }
  return ('vector%d(%s)'):format(#values, table.concat(values, ', '))
end
local axes = { 'x', 'y', 'z', 'w', r = 'x', g = 'y', b = 'z', a = 'w' }
-- v[1], v.r, v.xy, v.zyx, v.rgb
vector_meta.__index = function(v, key)
  if axes[key] then return rawget(v, axes[key]) end
  if type(key) ~= 'string' or #key < 2 or #key > 4 then return nil end
  local values = {}
  for i = 1, #key do
    local axis = key:sub(i, i)
    values[i] = rawget(v, axes[axis] or axis)
    if not values[i] then return nil end
  end
  return make(table.unpack(values))
end
-- vec3(1, 2, 3), vec3(2.0), vec3(vec2(1, 2), 3) and vec3(vec4(...))
local function sized(size)
  return function(...)
    local x, y, z, w = ...
    if select('#', ...) == size and type(x) == 'number' and type(y) == 'number' then
      return make(x + 0.0, y + 0.0, z and z + 0.0, w and w + 0.0)
    end
    local values = {}
    for i = 1, select('#', ...) do
      local value = select(i, ...)
      if getmetatable(value) == vector_meta then
        for axis = 1, 4 do values[#values + 1] = value[axis] end
      else
        values[#values + 1] = value + 0.0
      end
    end
    if #values == 1 then values = { values[1], values[1], values[1], values[1] } end
    if #values < size then error(('vector%d needs %d numbers'):format(size, size), 2) end
    return make(table.unpack(values, 1, size))
  end
end
vector2, vector3, vector4 = sized(2), sized(3), sized(4)
vec2, vec3, vec4 = vector2, vector3, vector4
-- As long as what it is made of.
function vector(...)
  local size = 0
  for i = 1, select('#', ...) do
    local value = select(i, ...)
    size = size + (getmetatable(value) == vector_meta and #{ value.x, value.y, value.z, value.w } or 1)
  end
  if size == 1 then return (...) + 0.0 end
  return (size == 2 and vector2 or size == 3 and vector3 or vector4)(...)
end
vec = vector
-- What scripts take from the `glm` library FiveM's Lua comes with: numbers and
-- vectors alike, each part by itself.
glm = { pi = math.pi, huge = math.huge }
do
  local function each(fn)
    return function(v, ...)
      if getmetatable(v) ~= vector_meta then return fn(v, ...) end
      return make(fn(v.x, ...), fn(v.y, ...), v.z and fn(v.z, ...), v.w and fn(v.w, ...))
    end
  end
  for _, name in ipairs({ 'rad', 'deg', 'sin', 'cos', 'tan', 'asin', 'acos', 'sqrt', 'abs', 'floor', 'ceil' }) do
    glm[name] = each(math[name])
  end
  function glm.sincos(v) return glm.sin(v), glm.cos(v) end
  glm.clamp = each(function(v, low, high) return math.max(low or 0.0, math.min(high or 1.0, v)) end)
  function glm.lerp(a, b, share) return a + (b - a) * share end
  function glm.length(v) return #v end
  function glm.distance(a, b) return #(a - b) end
  function glm.normalize(v) return v / #v end
  function glm.dot(a, b) return a.x * b.x + a.y * b.y + (a.z or 0) * (b.z or 0) + (a.w or 0) * (b.w or 0) end
  function glm.cross(a, b) return make(a.y * b.z - a.z * b.y, a.z * b.x - a.x * b.z, a.x * b.y - a.y * b.x) end
end
if package then
  package.loaded.glm = glm
else
  function require(name)
    if name == 'glm' then return glm end
    error(("module '%s' not found"):format(tostring(name)), 2)
  end
end
-- FiveM's `type` says 'vector3'. SARE's always said 'table', so only resources
-- written for GTA V (`game 'gta5'` in fxmanifest.lua) get FiveM's answer.
local for_gta, for_any
local function written_for_gta()
  if for_gta ~= nil then return for_gta end
  for_gta, for_any = false, false
  for _, key in ipairs({ 'game', 'games' }) do
    for i = 0, (GetNumResourceMetadata(resource_name, key) or 0) - 1 do
      local game = GetResourceMetadata(resource_name, key, i)
      for_gta = for_gta or game == 'gta5'
      for_any = for_any or game == 'common'
    end
  end
  return for_gta
end
-- `game 'common'` runs on GTA V and RDR 2: such a script asks which one it is.
GetGameName = function() return (written_for_gta() or for_any) and 'fivem' or 'sare' end
_G.type = function(...)
  local kind = type(...)
  if kind == 'table' and getmetatable((...)) == vector_meta then
    if not written_for_gta() then return kind end
    local v = ...
    return v.w and 'vector4' or v.z and 'vector3' or 'vector2'
  end
  return kind
end

-- The same resources count health as GTA V does: 100 on top, and 0 when dead.
-- SARE's own go from 0 to 100.
local function life_shown(life) return life > 0 and written_for_gta() and life + 100 or life end
local function life_meant(shown) return written_for_gta() and math.max(0, shown - 100) or shown end

json = {
  encode = function(value) return native.json_encode(value) end,
  decode = function(text) if text ~= nil then return native.json_decode(text) end end,
}

-- Promises as in FiveM: `state` is 0 while waiting, 3 when resolved and 4 when
-- rejected. `p:next(on_resolve, on_reject)` gives a promise of what the called
-- function returns; an error in it rejects that promise.
promise = {}
promise.__index = promise
function promise.new() return setmetatable({ state = 0, waiting = {} }, promise) end
local function settle(self, state, value)
  if self.state ~= 0 then return end
  self.state, self.value = state, value
  local waiting = self.waiting
  self.waiting = {}
  for _, fn in ipairs(waiting) do fn() end
end
function promise:resolve(value)
  if type(value) == 'table' and getmetatable(value) == promise then
    value:next(function(v) self:resolve(v) end, function(err) self:reject(err) end)
  else
    settle(self, 3, value)
  end
  return self
end
function promise:reject(err) settle(self, 4, err) return self end
function promise:next(on_resolve, on_reject)
  local after = promise.new()
  local function run()
    local ok = self.state == 3
    local fn = ok and on_resolve or not ok and on_reject
    if not fn then return ok and after:resolve(self.value) or after:reject(self.value) end
    Citizen.CreateThreadNow(function()
      local worked, value = pcall(fn, self.value)
      if worked then after:resolve(value) else after:reject(value) end
    end)
  end
  if self.state == 0 then self.waiting[#self.waiting + 1] = run else run() end
  return after
end
function Citizen.Await(p)
  while p.state == 0 do Citizen.Wait(0) end
  if p.state == 4 then error(p.value, 2) end
  return p.value
end
