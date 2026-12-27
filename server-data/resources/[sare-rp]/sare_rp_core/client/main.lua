-- SARE RP core (game): map blips, the "[H] Bank" hint near places, the
-- interaction key and temporary dispatch blips. The server checks everything.
local blips, nearLabel = {}, nil

local function addBlip(point, label, colour)
  local blip = AddBlipForCoord(point.x, point.y, point.z)
  SetBlipColour(blip, colour or 0)
  SetBlipAsShortRange(blip, true)
  BeginTextCommandSetBlipName('STRING')
  AddTextComponentString(label)
  EndTextCommandSetBlipName(blip)
  blips[#blips + 1] = blip
end

local function points(value)
  return value.x and { value } or value
end

local function refreshBlips()
  for _, blip in ipairs(blips) do
    if DoesBlipExist(blip) then RemoveBlip(blip) end
  end
  blips = {}
  for key, place in pairs(RPConfig.Places) do
    if place.blip and RPLocations[key] then
      for _, point in ipairs(points(RPLocations[key])) do addBlip(point, place.blip, place.colour) end
    end
  end
end

-- Places other resources added on the server (AddPlace), sent whole each
-- time one is added or removed.
local builtin = { places = {}, locations = {} }
for key, place in pairs(RPConfig.Places) do builtin.places[key] = place end
for key, value in pairs(RPLocations) do builtin.locations[key] = value end
local added = {}
RegisterNetEvent('sare_rp:client:places', function(list)
  if type(list) ~= 'table' then return end
  for key in pairs(added) do
    RPConfig.Places[key], RPLocations[key] = builtin.places[key], builtin.locations[key]
  end
  added = {}
  for _, entry in ipairs(list) do
    local spots = type(entry) == 'table' and type(entry.key) == 'string' and RPPlaces.points(entry.points)
    if spots and type(entry.place) == 'table' and type(entry.place.label) == 'string' then
      local place = entry.place
      RPConfig.Places[entry.key] = {
        label = place.label, blip = type(place.blip) == 'string' and place.blip or nil,
        colour = tonumber(place.colour), radius = tonumber(place.radius),
      }
      RPLocations[entry.key] = #spots == 1 and spots[1] or spots
      added[entry.key] = RPLocations[entry.key]
    end
  end
  refreshBlips()
end)

-- The server says which map it plays on before it sends the added places.
RegisterNetEvent('sare_rp:client:map', function(name)
  if type(name) ~= 'string' or name == RPMapName or not RPUseMap(name) then return end
  builtin.locations = {}
  for key, value in pairs(RPLocations) do builtin.locations[key] = value end
  for key, spots in pairs(added) do RPLocations[key] = spots end
  refreshBlips()
  TriggerEvent('sare_rp:client:mapChanged')
end)

-- The city guide: a menu of what there is to do, and the way to the place
-- picked (a blip that stays on the radar's edge, and the distance).
local way = nil  -- { key, label, blip, point }
local function endWay()
  if way and DoesBlipExist(way.blip) then RemoveBlip(way.blip) end
  way = nil
end
local function nearest(key)
  local here, best, bestDistance = GetEntityCoords(PlayerPedId()), nil, nil
  for _, point in ipairs(RPLocations[key] and points(RPLocations[key]) or {}) do
    local dx, dy = here.x - point.x, here.y - point.y
    local d = math.sqrt(dx * dx + dy * dy)
    if not bestDistance or d < bestDistance then best, bestDistance = point, d end
  end
  return best, bestDistance
end
local function showWay(key)
  endWay()
  local place, point = RPConfig.Places[key], nearest(key)
  if not place or not point then return end
  way = { key = key, label = place.label, point = point, blip = AddBlipForCoord(point.x, point.y, point.z) }
  SetBlipColour(way.blip, 5)
  SetBlipRoute(way.blip, true)
  BeginTextCommandSetBlipName('STRING')
  AddTextComponentString('Guide: ' .. place.label)
  EndTextCommandSetBlipName(way.blip)
end
AddEventHandler('sare_rp:client:showWay', showWay)
-- Picked before the map was known: the place is somewhere else on this map.
AddEventHandler('sare_rp:client:mapChanged', function() if way then showWay(way.key) end end)

local function guide()
  local options = {}
  if way then
    options[1] = { title = 'Stop showing the way', description = 'To ' .. way.label, onSelect = endWay }
  end
  for _, line in ipairs(RPConfig.Guide) do
    local _, distance = nearest(line.place)
    if distance or not line.place then
      options[#options + 1] = {
        title = line.title,
        description = distance and ('%s (%d m)'):format(line.text, math.floor(distance)) or line.text,
        disabled = not line.place,
        onSelect = line.place and function() showWay(line.place) end or nil,
      }
    end
  end
  UI.registerContext({ id = 'sare_rp_guide', title = 'City guide', options = options })
  UI.showContext('sare_rp_guide')
end
RegisterCommand('guide', guide)
RegisterNetEvent('sare_rp:client:guide', guide)
CreateThread(function()
  -- Its client script may still be downloading.
  while GetResourceState('sarebox_core') ~= 'started' do Wait(250) end
  exports.sarebox_core:AddMenuOption({ title = 'City guide', description = 'Where to get a car, a job and more', event = 'sare_rp:client:guide' })
end)

local function wayText()
  if not way then return nil end
  local here = GetEntityCoords(PlayerPedId())
  local dx, dy = here.x - way.point.x, here.y - way.point.y
  local distance = math.sqrt(dx * dx + dy * dy)
  if distance < 5.0 then return endWay() end
  return ('Yellow dot on the map: %s, %d m'):format(way.label, math.floor(distance / 5) * 5)
end

CreateThread(function()
  refreshBlips()
  TriggerServerEvent('sare_rp:server:places')
  while true do
    Wait(250)
    local here = GetEntityCoords(PlayerPedId())
    local label, driving = nil, IsPedInAnyVehicle(PlayerPedId())
    for key, place in pairs(RPConfig.Places) do
      local radius = place.radius or RPConfig.InteractRadius
      local usable = driving or not place.driving
      for _, point in ipairs(usable and RPLocations[key] and points(RPLocations[key]) or {}) do
        local dx, dy = here.x - point.x, here.y - point.y
        if dx * dx + dy * dy <= radius * radius and math.abs(here.z - point.z) < 3.0 then
          label = ('[%s] %s'):format(RPConfig.InteractKey, place.label)
        end
      end
    end
    local text = wayText()  -- also ends the guide on arrival
    label = label or text
    if label ~= nearLabel then
      nearLabel = label
      if label then UI.showTextUI(label) else UI.hideTextUI() end
    end
  end
end)

RegisterCommand('rp_interact', function()
  TriggerServerEvent('sare_rp:server:interact')
end)
RegisterKeyMapping('rp_interact', 'Use what is in front of you', 'keyboard', RPConfig.InteractKey)

-- 911 calls and service calls: a blip at the caller for two minutes.
RegisterNetEvent('sare_rp:client:dispatchBlip', function(data)
  if type(data) ~= 'table' or not tonumber(data.x) then return end
  local blip = AddBlipForCoord(data.x + 0.0, data.y + 0.0, (data.z or 0) + 0.0)
  SetBlipColour(blip, tonumber(data.colour) or 1)
  BeginTextCommandSetBlipName('STRING')
  AddTextComponentString(tostring(data.label or 'Call'))
  EndTextCommandSetBlipName(blip)
  SetTimeout(120000, function()
    if DoesBlipExist(blip) then RemoveBlip(blip) end
  end)
end)
