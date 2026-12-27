-- The exports other resources use: exports.sarebox:AddMoney(source, 'bank', 100).
-- Names and arguments follow Qbox, see docs/sarebox-for-fivem-developers.md.
-- `identifier` is a server ID or the citizen ID of a player who is online.
local Core = SareBox

local function find(identifier)
  local player = type(identifier) == 'string' and Core.Functions.GetPlayerByCitizenId(identifier)
  return player or Core.Functions.GetPlayer(identifier)
end

exports('GetCoreObject', function() return Core end)
exports('Notify', Core.Functions.Notify)

-- Players
exports('GetPlayer', find)
exports('GetPlayerByCitizenId', Core.Functions.GetPlayerByCitizenId)
exports('GetPlayers', Core.Functions.GetPlayers)
exports('GetQBPlayers', function()
  local list = {}
  for _, src in ipairs(Core.Functions.GetPlayers()) do list[src] = Core.Functions.GetPlayer(src) end
  return list
end)
exports('GetPlayersData', function()
  local list = {}
  for _, src in ipairs(Core.Functions.GetPlayers()) do list[#list + 1] = Core.Functions.GetPlayer(src).PlayerData end
  return list
end)
-- The server ID of a citizen ID or license, 0 when they are not online.
exports('GetSource', function(identifier)
  for _, src in ipairs(Core.Functions.GetPlayers()) do
    local data = Core.Functions.GetPlayer(src).PlayerData
    if identifier and (data.citizenid == identifier or data.license == identifier) then return src end
  end
  return 0
end)

-- exports.sarebox:AddMoney(identifier, ...) is player.Functions.AddMoney(...);
-- false when the player is not online.
for export, method in pairs({
  AddMoney = 'AddMoney', RemoveMoney = 'RemoveMoney', SetMoney = 'SetMoney', GetMoney = 'GetMoney',
  SetMetadata = 'SetMetaData', GetMetadata = 'GetMetaData',
  SetCharInfo = 'SetCharInfo', SetGang = 'SetGang', SetJob = 'SetJob', SetJobDuty = 'SetJobDuty', Save = 'Save',
}) do
  exports(export, function(identifier, ...)
    local player = find(identifier)
    if not player then return false end
    return player.Functions[method](...)
  end)
end

-- Jobs
exports('GetJob', Core.Functions.GetJob)
exports('GetJobs', function() return Config.Jobs end)
for _, name in ipairs({ 'AddJob', 'CreateJob' }) do exports(name, Core.Functions.AddJob) end
for _, name in ipairs({ 'AddJobs', 'CreateJobs' }) do exports(name, Core.Functions.AddJobs) end

-- Gangs
exports('GetGang', Core.Functions.GetGang)
exports('GetGangs', function() return Config.Gangs end)
exports('CreateGang', Core.Functions.CreateGang)
exports('CreateGangs', Core.Functions.CreateGangs)

local function groups(identifier)
  local player = find(identifier)
  return GroupsOf(player and player.PlayerData)
end
exports('GetGroups', groups)
exports('HasGroup', function(identifier, filter) return MatchesGroup(groups(identifier), filter) end)

-- How many are on duty, and their server IDs.
local function onDuty(field, value)
  local list = {}
  for _, src in ipairs(Core.Functions.GetPlayers()) do
    local job = Core.Functions.GetPlayer(src).PlayerData.job
    if job.onduty and job[field] == value then list[#list + 1] = src end
  end
  return #list, list
end
exports('GetDutyCountJob', function(name) return onDuty('name', name) end)
exports('GetDutyCountType', function(kind) return onDuty('type', kind) end)
