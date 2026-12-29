-- Server additions to common.lua (same chunk: `native` and helpers are in scope).
function TriggerClientEvent(name, target, ...) native.trigger_client(name, tonumber(target) or -1, pack(...)) end
-- The same with arguments a script has packed itself, once for many players.
function TriggerClientEventInternal(name, target, payload) TriggerClientEvent(name, target, table.unpack(msgpack.unpack(payload))) end
function TriggerLatentClientEventInternal(name, target, payload) TriggerClientEventInternal(name, target, payload) end
function TriggerLatentClientEvent(name, target, _bps, ...) TriggerClientEvent(name, target, ...) end

-- State bags. Values set with replication on (`state.key = v` or
-- `state:set(k, v, true)`) reach every game too.
-- GlobalState.key, Player(src).state.key and Entity(handle).state:set(k, v, r).
local bag_handlers, next_bag_handler = {}, 0
function AddStateBagChangeHandler(key, bag, handler)
  next_bag_handler = next_bag_handler + 1
  bag_handlers[next_bag_handler] = { key = key, bag = bag, fn = handler }
  return next_bag_handler
end
function RemoveStateBagChangeHandler(cookie) bag_handlers[cookie] = nil end
-- Called before the new value is stored, as in FiveM.
function __sare_bag_change(bag, key, value, replicated)
  value = decode(value, 0, true)
  for _, h in pairs(bag_handlers) do
    if (h.key == nil or h.key == '' or h.key == key) and (h.bag == nil or h.bag == '' or h.bag == bag) then
      resume(coroutine.create(function() h.fn(bag, key, value, 0, replicated) end))
    end
  end
end
local function state_bag(name)
  local function set(_, key, value, replicated) native.bag_set(name, key, value, replicated == true) end
  return setmetatable({}, {
    __index = function(_, key)
      if key == 'set' then return set end
      return decode(native.bag_get(name, key), 0, true)
    end,
    __newindex = function(_, key, value) native.bag_set(name, key, value, true) end,
  })
end
GlobalState = state_bag('global')
function Player(id) return { state = state_bag(('player:%s'):format(tonumber(id) or id)) } end
function Entity(handle) return { state = state_bag(('entity:%s'):format(handle)) } end

-- Health.
function GetEntityHealth(entity) return life_shown((native.life(entity))) end
function GetEntityMaxHealth(entity) return life_shown((select(2, native.life(entity)))) end
function SetEntityHealth(entity, health) native.set_life(entity, life_meant(health)) end
function SetEntityMaxHealth(entity, health) native.set_max_life(entity, life_meant(health)) end

-- Web requests (http.rs). The callback gets status, body, headers and, when
-- something went wrong, why. Status 0: no answer at all.
local http_callbacks = {}
function PerformHttpRequest(url, callback, method, data, headers, options)
  local follow = not (type(options) == 'table' and options.followLocation == false)
  local id = native.http(url, tostring(method or 'GET'):upper(), data or '', headers or {}, follow)
  http_callbacks[id] = callback
end
function PerformHttpRequestAwait(url, method, data, headers, options)
  local answer = promise.new()
  PerformHttpRequest(url, function(...) answer:resolve(table.pack(...)) end, method, data, headers, options)
  local values = Citizen.Await(answer)
  return table.unpack(values, 1, values.n)
end
local any_case = { __index = function(headers, name)
  if type(name) == 'string' and name ~= name:lower() then return rawget(headers, name:lower()) end
end }
function __sare_http(id, status, body, headers, err)
  local callback = http_callbacks[id]
  http_callbacks[id] = nil
  if callback then
    resume(coroutine.create(callback), status, body, setmetatable(headers, any_case), err)
  end
end

-- FiveM names for what SARE already does, or never needs: the server owns
-- every entity, and no player can make or keep one.
joaat = GetHashKey
SetPedIntoVehicle = TaskWarpPedIntoVehicle
NetworkGetFirstEntityOwner = NetworkGetEntityOwner
function GetConvarFloat(name, default) return tonumber(GetConvar(name, '')) or default end
function IsPedAPlayer(ped) return DoesPlayerExist(ped) end
for _, name in ipairs({
  'SetEntityOrphanMode', 'SetEntityIgnoreRequestControlFilter', 'SetRoutingBucketEntityLockdownMode',
}) do _G[name] = function() end end
