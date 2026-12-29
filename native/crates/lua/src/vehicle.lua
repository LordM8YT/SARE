-- FiveM's vehicle natives that the server and the game both have, on the
-- state of vehicle.rs. Loaded in the same chunk as the rest (`native`).
do
  local get, set = native.vehicle_get, native.vehicle_set
  local function reader(field, default)
    return function(vehicle)
      local value = get(vehicle, field)
      if value == nil then return default end
      return value
    end
  end
  local function number(field)
    return function(vehicle, value) set(vehicle, field, (tonumber(value) or 0) + 0.0) end
  end
  GetVehicleNumberPlateText = reader('plate', nil)
  function SetVehicleNumberPlateText(vehicle, text) set(vehicle, 'plate', tostring(text)) end
  GetVehicleDoorLockStatus = reader('lock', 0)
  SetVehicleDoorsLocked = number('lock')
  GetIsVehicleEngineRunning = reader('engine', false)
  function SetVehicleEngineOn(vehicle, on) set(vehicle, 'engine', on == true or on == 1) end
  GetVehicleFuelLevel = reader('fuel', 0.0)
  SetVehicleFuelLevel = number('fuel')
  GetVehicleBodyHealth = reader('bodyHealth', 0.0)
  SetVehicleBodyHealth = number('bodyHealth')
  GetVehicleEngineHealth = reader('engineHealth', 0.0)
  SetVehicleEngineHealth = number('engineHealth')
  GetVehicleDirtLevel = reader('dirt', 0.0)
  SetVehicleDirtLevel = number('dirt')
  -- GTA V's numbered paints (0 black, 27 red, 111 white, ...), three hex
  -- digits each: close to what their names say, without gloss or chrome.
  local palette = '111222223334999bcc999678665444455222112222555112222334889345567223334999cccbbc789b12d11b12a22722' ..
    '822711412b12c41b95f81c22722e72fc2911d11821a44a653221221331343441532676b2234254344454687234235347' ..
    '45867a346dee7ab36719e3352352596ac12522425868924a47d33d22523a2354685687bdfc2fd1963dd49c2987531443' ..
    '221642754a97664433a96422731ba7ddafed322763b97ffeeeeaa943322376567734599a579eedddcea3fa58c6ec44bd' ..
    '564ba8fb5ffefff884fffe29fdcd59ea2ae60ef111111111998617112112627222b11332664765bb9565887add764764' ..
    'fe4'
  local function shade(paint)
    local rgb = {}
    for i = 1, 3 do
      local digit = tonumber(palette:sub(paint * 3 + i, paint * 3 + i), 16)
      if not digit then return end
      rgb[i] = digit * 17
    end
    return rgb
  end
  local function byte(value) return math.floor(math.max(0, math.min(255, tonumber(value) or 0))) end
  -- -1 for a car in its model's own paint. The second colour is kept, not shown.
  function GetVehicleColours(vehicle)
    local paints = get(vehicle, 'paints') or { -1, -1 }
    return paints[1], paints[2]
  end
  function SetVehicleColours(vehicle, first, second)
    first, second = math.floor(tonumber(first) or 0), math.floor(tonumber(second) or 0)
    set(vehicle, 'paints', { first, second })
    set(vehicle, 'color', first >= 0 and shade(first) or nil)
  end
  function SetVehicleCustomPrimaryColour(vehicle, r, g, b) set(vehicle, 'color', { byte(r), byte(g), byte(b) }) end
  function ClearVehicleCustomPrimaryColour(vehicle) set(vehicle, 'color', shade((GetVehicleColours(vehicle)))) end
  function GetVehicleCustomPrimaryColour(vehicle)
    local paint = get(vehicle, 'color') or { 0, 0, 0 }
    return paint[1], paint[2], paint[3]
  end
  function GetIsVehiclePrimaryColourCustom(vehicle)
    local paint, plain = get(vehicle, 'color'), shade((GetVehicleColours(vehicle))) or {}
    return paint ~= nil and not (paint[1] == plain[1] and paint[2] == plain[2] and paint[3] == plain[3])
  end
  -- Upgrades that change how a car drives: levels of engine (11), brakes (12)
  -- and gearbox (13), and the turbo (18). SARE's cars have no other parts.
  local levels = { [11] = 4, [12] = 3, [13] = 3 }
  local function parts(vehicle)
    local mods = {}
    for kind, level in pairs(get(vehicle, 'mods') or {}) do mods[kind] = level end
    return mods
  end
  local function fit(vehicle, kind, level)
    local mods = parts(vehicle)
    mods[tostring(kind)] = level
    set(vehicle, 'mods', mods)
  end
  function GetNumVehicleMods(_vehicle, kind) return levels[kind] or 0 end
  function GetVehicleMod(vehicle, kind) return (parts(vehicle)[tostring(kind)] or 0) - 1 end
  function SetVehicleMod(vehicle, kind, index)
    local most = levels[kind]
    if most then fit(vehicle, kind, math.max(0, math.min(most, math.floor(index) + 1))) end
  end
  function RemoveVehicleMod(vehicle, kind) SetVehicleMod(vehicle, kind, -1) end
  function ToggleVehicleMod(vehicle, kind, on) if kind == 18 then fit(vehicle, 18, (on == true or on == 1) and 1 or 0) end end
  function IsToggleModOn(vehicle, kind) return kind == 18 and parts(vehicle)['18'] == 1 end
  function SetVehicleModKit() end
  function GetVehicleModKit() return 0 end
  function GetModTextLabel() return '' end
  function GetVehiclePetrolTankHealth(vehicle) return get(vehicle, 'model') and 1000.0 or 0.0 end
  function GetPedInVehicleSeat(vehicle, seat)
    if seat == nil or seat == -1 then return get(vehicle, 'driver') or 0 end
    return seat >= 0 and seat <= 2 and native.passenger(tonumber(vehicle) or 0, seat + 1) or 0
  end
  GetLastPedInVehicleSeat = GetPedInVehicleSeat
  function IsVehicleSeatFree(vehicle, seat) return GetPedInVehicleSeat(vehicle, seat) == 0 end
end
