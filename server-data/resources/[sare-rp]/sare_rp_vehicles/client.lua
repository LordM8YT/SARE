-- Finding your car (game): a blip where it is parked, and the "[F] Drive"
-- hint when you stand next to it. The server decides who may drive what.
local blip = nil

RegisterNetEvent('sare_rp_vehicles:client:car', function(car)
  if blip then RemoveBlip(blip) end
  blip = nil
  if type(car) ~= 'table' or not tonumber(car.x) then return end
  blip = AddBlipForCoord(car.x + 0.0, car.y + 0.0, car.z + 0.0)
  SetBlipColour(blip, 3)
  BeginTextCommandSetBlipName('STRING')
  AddTextComponentString(('Your %s [%s]'):format(tostring(car.label), tostring(car.plate)))
  EndTextCommandSetBlipName(blip)
end)

-- The label of this player's car within reach of F, or nil.
local function carInReach()
  local ped = PlayerPedId()
  if IsPedInAnyVehicle(ped) then return nil end
  local here, me = GetEntityCoords(ped), GetPlayerServerId(PlayerId())
  for _, car in ipairs(GetGamePool('CVehicle')) do
    local at = GetEntityCoords(car)
    local dx, dy, dz = here.x - at.x, here.y - at.y, here.z - at.z
    if dx * dx + dy * dy + dz * dz < 4.5 * 4.5 then
      local state = Entity(car).state
      if state.owner == me and state.label then return state.label end
    end
  end
end

CreateThread(function()
  TriggerServerEvent('sare_rp_vehicles:server:car')
  local shown = nil
  while true do
    Wait(250)
    local label = carInReach()
    if label ~= shown then
      shown = label
      if label then UI.showTextUI(('[F] Drive your %s'):format(label)) else UI.hideTextUI() end
    end
  end
end)
