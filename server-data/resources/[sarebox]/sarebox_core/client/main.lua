-- The player's own data, a small HUD and the F1 player menu.
local PlayerData = nil
local hud = true

local function money(n) return ('$%d'):format(math.floor(n or 0)) end

local function drawHud()
  if not hud or not PlayerData then
    UI.hideTextUI()
    return
  end
  local job = PlayerData.job
  UI.showTextUI(('%s  |  Bank %s\n%s - %s%s'):format(
    money(PlayerData.money.cash), money(PlayerData.money.bank),
    job.label, job.grade.name, job.onduty and '' or ' (off duty)'))
end

RegisterNetEvent('sarebox:client:playerLoaded', function(data)
  PlayerData = data
  drawHud()
  UI.notify({ title = 'SARE Box', description = ('Welcome, %s. Press F1 for the player menu.'):format(data.name), type = 'success' })
end)

RegisterNetEvent('sarebox:client:setPlayerData', function(data)
  PlayerData = data
  drawHud()
end)

RegisterNetEvent('sarebox:client:moneyChanged', function(account, amount)
  UI.notify({
    title = account == 'bank' and 'Bank' or 'Cash',
    description = (amount >= 0 and '+' or '-') .. money(math.abs(amount)),
    type = amount >= 0 and 'success' or 'warning',
    duration = 2500,
  })
end)

exports('GetPlayerData', function() return PlayerData end)
exports('GetGroups', function() return GroupsOf(PlayerData) end)
exports('HasGroup', function(filter) return MatchesGroup(GroupsOf(PlayerData), filter) end)
exports('Notify', function(text, kind, duration, title)
  UI.notify({ title = title or 'SARE Box', description = text, type = kind or 'inform', duration = duration })
end)

RegisterCommand('hud', function()
  hud = not hud
  drawHud()
end)

-- Lines other resources add to the player menu, on the client:
--   exports.sarebox:AddMenuOption({ title = 'City guide', event = 'my:event' })
-- Adding the same title again replaces it; it goes when its resource stops.
local extra = {}
exports('AddMenuOption', function(option)
  if type(option) ~= 'table' or type(option.title) ~= 'string' then return false end
  local owner = GetInvokingResource()
  for i = #extra, 1, -1 do
    if extra[i].option.title == option.title then table.remove(extra, i) end
  end
  extra[#extra + 1] = { owner = owner, option = option }
  return true
end)

RegisterCommand('playermenu', function()
  if not PlayerData then return end
  local job = PlayerData.job
  local options = {
    { title = 'Cash ' .. money(PlayerData.money.cash), description = 'Bank ' .. money(PlayerData.money.bank), disabled = true },
    { title = ('%s - %s'):format(job.label, job.grade.name), description = ('Citizen ID %s'):format(PlayerData.citizenid), disabled = true },
    { title = job.onduty and 'Go off duty' or 'Go on duty', serverEvent = 'sarebox:server:toggleDuty' },
    { title = hud and 'Hide HUD' or 'Show HUD', onSelect = function() ExecuteCommand('hud') end },
  }
  for _, line in ipairs(extra) do
    if not line.owner or GetResourceState(line.owner) == 'started' then options[#options + 1] = line.option end
  end
  UI.registerContext({ id = 'sarebox_player', title = PlayerData.name, options = options })
  UI.showContext('sarebox_player')
end)
RegisterKeyMapping('playermenu', 'Player menu', 'keyboard', 'F1')

AddEventHandler('onClientResourceStart', function(resource)
  if resource == GetCurrentResourceName() then TriggerServerEvent('sarebox:server:requestPlayerData') end
end)
