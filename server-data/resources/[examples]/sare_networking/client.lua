-- Carrying: ask the server for control of the crate, then move it here. The
-- move shows at once on this machine; the server checks it and passes it on.
local carrying

local function nearest()
  local at = GetEntityCoords(PlayerPedId())
  local best, bestGap = nil, 3.0
  for _, object in ipairs(GetGamePool('CObject')) do
    local gap = #(GetEntityCoords(object) - at)
    if GetEntityModel(object) == GetHashKey(Config.Crate) and gap < bestGap then
      best, bestGap = object, gap
    end
  end
  return best
end

local function letGo()
  NetworkReleaseControlOfEntity(carrying)
  carrying = nil
  UI.hideTextUI()
end

local function carry()
  if carrying then return letGo() end
  local crate = nearest()
  if not crate then return end
  local deadline = GetGameTimer() + 2000
  while not NetworkRequestControlOfEntity(crate) do
    if GetGameTimer() > deadline then return end
    Wait(50)
  end
  carrying = crate
  UI.showTextUI('[K] Put down')
  while carrying and NetworkHasControlOfEntity(carrying) do
    local ped = PlayerPedId()
    local at, heading = GetEntityCoords(ped), GetEntityHeading(ped)
    local rad = math.rad(heading)
    SetEntityCoords(carrying, at.x - math.sin(rad) * 1.5, at.y + math.cos(rad) * 1.5, at.z)
    SetEntityHeading(carrying, heading)
    Wait(0)
  end
  -- The server took it back, or it is gone.
  if carrying then letGo() end
end

RegisterCommand('carry', function() CreateThread(carry) end)
RegisterKeyMapping('carry', 'Pick up or put down the crate', 'keyboard', 'K')

-- Why the server said no: 'taken', 'too far away', 'busy', ...
AddEventHandler('sare:entityRefused', function(_, reason)
  UI.notify({ title = 'Not possible', description = reason, type = 'error' })
end)
