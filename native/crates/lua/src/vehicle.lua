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
  function GetVehicleCustomPrimaryColour(vehicle)
    local paint = get(vehicle, 'color') or { 0, 0, 0 }
    return paint[1], paint[2], paint[3]
  end
  function GetIsVehiclePrimaryColourCustom(vehicle) return get(vehicle, 'color') ~= nil end
  function GetVehiclePetrolTankHealth(vehicle) return get(vehicle, 'model') and 1000.0 or 0.0 end
  function GetPedInVehicleSeat(vehicle, seat)
    if seat == nil or seat == -1 then return get(vehicle, 'driver') or 0 end
    return seat >= 0 and seat <= 2 and native.passenger(tonumber(vehicle) or 0, seat + 1) or 0
  end
  GetLastPedInVehicleSeat = GetPedInVehicleSeat
  function IsVehicleSeatFree(vehicle, seat) return GetPedInVehicleSeat(vehicle, seat) == 0 end
end
