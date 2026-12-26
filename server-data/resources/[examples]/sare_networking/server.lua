-- /netdemo puts three things around you:
--   a platform that drives back and forth (the server sends its velocity, so
--   every game moves it smoothly from a few updates),
--   a chest that one player at a time can open with E, and
--   a crate that players can pick up and carry (/carry or K).
local demo -- { platform, chest, crate, from, to }
local opened = 0

local function say(src, message)
  TriggerClientEvent('chat:addMessage', src, { color = { 120, 200, 255 }, args = { 'Demo', message } })
end

local function clear()
  if not demo then return end
  for _, name in ipairs({ 'platform', 'chest', 'crate' }) do
    if DoesEntityExist(demo[name]) then DeleteEntity(demo[name]) end
  end
  demo = nil
end

local function place(model, at, x, y, bucket)
  local object = CreateObject(model, at.x + x, at.y + y, at.z, true, true, false)
  SetEntityRoutingBucket(object, bucket)
  return object
end

RegisterCommand('netdemo', function(src)
  if src == 0 then return end
  clear()
  local at = GetEntityCoords(GetPlayerPed(src))
  local bucket = GetPlayerRoutingBucket(src)
  demo = {
    platform = place(Config.Platform, at, 0.0, 6.0, bucket),
    chest = place(Config.Chest, at, 2.0, 0.0, bucket),
    crate = place(Config.Crate, at, -2.0, 0.0, bucket),
    from = at.x,
    to = at.x + Config.Distance,
  }
  -- The server checks the distance, that the player is alive and on foot, and
  -- that nobody used it in the last second, before the event below runs.
  SetEntityInteraction(demo.chest, { label = 'Open chest', distance = 2.5, cooldown = 1000 })
  -- Players may ask for control of the crate; the first one gets it.
  SetEntityControllable(demo.crate, true)
  SetEntityVelocity(demo.platform, Config.Speed, 0.0, 0.0)
  say(src, 'Ride the platform, open the chest (E), carry the crate (K).')
end, false)

-- Turn the platform round at its ends. Between the turns nothing is sent.
CreateThread(function()
  while true do
    if demo and DoesEntityExist(demo.platform) then
      local x = GetEntityCoords(demo.platform).x
      if x >= demo.to then
        SetEntityVelocity(demo.platform, -Config.Speed, 0.0, 0.0)
      elseif x <= demo.from then
        SetEntityVelocity(demo.platform, Config.Speed, 0.0, 0.0)
      end
    end
    Wait(50)
  end
end)

AddEventHandler('sare:entityInteract', function(entity)
  if not demo or entity ~= demo.chest then return end
  opened = opened + 1
  Entity(entity).state:set('opened', opened, true)
  say(source, ('You opened the chest (opened %d times).'):format(opened))
end)

-- CancelEvent() here says no, for example to players without the right job.
AddEventHandler('sare:entityControlRequested', function(entity)
  if demo and entity == demo.crate then
    print(('%s picks up the crate.'):format(GetPlayerName(source)))
  end
end)

AddEventHandler('sare:entityOwnerChanged', function(entity, owner)
  if demo and entity == demo.crate then
    Entity(entity).state:set('carrier', owner, true)
  end
end)

-- A lost connection: the player keeps their place for sv_reconnectGrace
-- seconds. playerDropped only runs if they do not come back.
AddEventHandler('sare:playerInterrupted', function()
  say(-1, ('%s lost the connection.'):format(GetPlayerName(source)))
end)
AddEventHandler('sare:playerResumed', function()
  say(-1, ('%s is back.'):format(GetPlayerName(source)))
end)

-- /net: how good is everyone's connection?
RegisterCommand('net', function(src)
  for _, player in ipairs(GetPlayers()) do
    local link = GetPlayerConnection(player)
    if link then
      local line = ('%s: %d ms, %.0f %% lost, %s'):format(
        GetPlayerName(player), link.ping, link.loss * 100, link.udp and 'UDP' or 'TCP')
      if src == 0 then print(line) else say(src, line) end
    end
  end
end, false)
