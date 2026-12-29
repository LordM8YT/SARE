-- Moderation tools every SARE server gets, whatever framework it runs.
--
-- Players:  /report <id> <what happened>
-- Staff:    /staff (Home) menu, /reports, /closereport <number>,
--           /mute <id> <minutes> [reason] (chat and voice chat), /unmute <id>,
--           /warn <id> <reason>,
--           /warnings <id>, /modlog
--
-- Staff commands are restricted: a player needs `command.<name>` in the ACL
-- (server.cfg gives group.admin every command). Staff online get each new
-- report in chat. Mutes and warnings follow the player's license, so leaving
-- and joining again does not clear them. Everything is kept in this
-- resource's KVP (kvp/moderation.json next to server.cfg).
--
-- Other resources: exports.moderation:IsMuted(src) and
-- exports.moderation:Log(text).

local REPORT_COOLDOWN = 60 -- seconds between reports from one player
local MAX_REPORTS = 100
local MAX_LOG = 200
local MAX_MUTE_MINUTES = 60 * 24 * 30

local LastReport = {}
-- Staff actions, as commands and from the /staff menu.
local Actions = {}

local function load(key, default)
  local text = GetResourceKvpString(key)
  if not text then return default end
  local ok, value = pcall(json.decode, text)
  if ok and value ~= nil then return value end
  return default
end
local function save(key, value)
  SetResourceKvp(key, json.encode(value))
end

local function say(src, text, color)
  if src == 0 then
    print(text)
  else
    TriggerClientEvent('chat:addMessage', src, { color = color or { 255, 200, 80 }, multiline = true, args = { 'Moderation', text } })
  end
end

local function clean(text, limit)
  text = tostring(text or ''):gsub('%c', ' '):gsub('^%s+', ''):gsub('%s+$', '')
  return text:sub(1, limit or 200)
end

-- The player's license on this server, or their session ID when the server
-- lets unverified players in (sv_requireIdentity false).
local function license(src)
  return GetPlayerIdentifierByType(src, 'license') or ('sare:' .. tostring(src))
end

local function name(src)
  -- The admin panel says who is signed in.
  if src == 0 then return GetConvar('sare_actor', 'console') end
  return GetPlayerName(src) or ('player ' .. tostring(src))
end

local function online(value)
  local id = tonumber(value)
  if id and GetPlayerName(id) then return id end
  return nil
end

local function log(text)
  local entries = load('log', {})
  entries[#entries + 1] = os.date('!%Y-%m-%d %H:%M UTC ') .. clean(text, 300)
  while #entries > MAX_LOG do table.remove(entries, 1) end
  save('log', entries)
  print('[moderation] ' .. text)
end

local function staff()
  local list = {}
  for _, id in ipairs(GetPlayers()) do
    id = tonumber(id)
    if IsPlayerAceAllowed(id, 'command.reports') then list[#list + 1] = id end
  end
  return list
end

-- Mutes -----------------------------------------------------------------

local function muteOf(src)
  local key = 'mute:' .. license(src)
  local mute = load(key, nil)
  if not mute then return nil end
  if mute['until'] ~= 0 and os.time() >= mute['until'] then
    DeleteResourceKvp(key)
    return nil
  end
  return mute
end

local function IsMuted(src)
  return muteOf(tonumber(src) or -1) ~= nil
end
exports('IsMuted', IsMuted)
exports('Log', function(text) log(clean(text, 300)) end)

local function muteText(mute)
  local text = 'You are muted'
  if mute['until'] ~= 0 then
    text = text .. (' for %d more minutes'):format(math.max(1, math.ceil((mute['until'] - os.time()) / 60)))
  end
  if mute.reason ~= '' then text = text .. ': ' .. mute.reason end
  return text .. '.'
end

-- The chat resource asks IsMuted before it raises chatMessage, so chat
-- replacements (local RP chat) are covered; their own commands such as
-- /ooc should ask too.

-- Muted players are silent in voice chat too. Only what this resource muted is
-- taken back, so another script's mute stays.
local Silent = {}
local function silence(id)
  local muted = muteOf(id) ~= nil
  if muted ~= (Silent[id] or false) then
    Silent[id] = muted or nil
    MumbleSetPlayerMuted(id, muted)
  end
end
CreateThread(function()
  while true do
    for _, id in ipairs(GetPlayers()) do silence(tonumber(id)) end
    Wait(5000)
  end
end)
AddEventHandler('playerDropped', function() Silent[source] = nil end)

function Actions.mute(src, args)
  local id = online(args[1])
  local minutes = tonumber(args[2])
  if not id or not minutes or minutes < 0 then
    return say(src, 'Usage: /mute <id> <minutes, 0 = until unmuted> [reason]')
  end
  minutes = math.min(math.floor(minutes), MAX_MUTE_MINUTES)
  local reason = clean(table.concat(args, ' ', 3), 120)
  save('mute:' .. license(id), {
    name = name(id), reason = reason, by = name(src),
    ['until'] = minutes == 0 and 0 or os.time() + minutes * 60,
  })
  silence(id)
  log(('%s muted %s (%s) for %s: %s'):format(name(src), name(id), license(id),
    minutes == 0 and 'ever' or (minutes .. ' min'), reason))
  say(id, muteText(muteOf(id)), { 255, 80, 80 })
  say(src, ('Muted %s.'):format(name(id)))
end

function Actions.unmute(src, args)
  local id = online(args[1])
  if not id then return say(src, 'Usage: /unmute <id>') end
  DeleteResourceKvp('mute:' .. license(id))
  silence(id)
  log(('%s unmuted %s (%s)'):format(name(src), name(id), license(id)))
  say(id, 'You can chat and talk again.')
  say(src, ('Unmuted %s.'):format(name(id)))
end

-- Warnings --------------------------------------------------------------

function Actions.warn(src, args)
  local id = online(args[1])
  local reason = clean(table.concat(args, ' ', 2), 120)
  if not id or reason == '' then return say(src, 'Usage: /warn <id> <reason>') end
  local key = 'warns:' .. license(id)
  local warns = load(key, {})
  warns[#warns + 1] = { reason = reason, by = name(src), at = os.time() }
  save(key, warns)
  log(('%s warned %s (%s): %s'):format(name(src), name(id), license(id), reason))
  say(id, ('Warning from staff: %s (warning %d)'):format(reason, #warns), { 255, 80, 80 })
  say(src, ('Warned %s (%d warnings).'):format(name(id), #warns))
end

RegisterCommand('warnings', function(src, args)
  local id = online(args[1])
  if not id then return say(src, 'Usage: /warnings <id>') end
  local warns = load('warns:' .. license(id), {})
  say(src, ('%s has %d warnings.'):format(name(id), #warns))
  for i = math.max(1, #warns - 4), #warns do
    local w = warns[i]
    say(src, ('%d. %s (by %s, %s)'):format(i, w.reason, w.by, os.date('!%Y-%m-%d', w.at)))
  end
end, true)

-- Reports ---------------------------------------------------------------

RegisterCommand('report', function(src, args)
  if src == 0 then return say(src, 'Players use /report in game.') end
  local id = online(args[1])
  local reason = clean(table.concat(args, ' ', 2), 200)
  if not id or #reason < 3 then
    return say(src, 'Usage: /report <player id> <what happened>. Staff will see it.')
  end
  local now = os.time()
  if LastReport[src] and now - LastReport[src] < REPORT_COOLDOWN then
    return say(src, 'You just sent a report. Wait a minute before the next one.')
  end
  LastReport[src] = now
  local reports = load('reports', {})
  local number = (load('report_count', 0) or 0) + 1
  save('report_count', number)
  reports[#reports + 1] = {
    n = number, at = now, open = true, reason = reason,
    from = name(src), from_license = license(src),
    target = name(id), target_license = license(id),
  }
  while #reports > MAX_REPORTS do table.remove(reports, 1) end
  save('reports', reports)
  log(('Report #%d: %s (%s) reported %s (%s): %s'):format(number, name(src), license(src), name(id), license(id), reason))
  local list = staff()
  for _, admin in ipairs(list) do
    say(admin, ('Report #%d: %s reported %s (id %d): %s'):format(number, name(src), name(id), id, reason), { 255, 80, 80 })
  end
  if #list == 0 then
    say(src, ('Thanks. Report #%d is saved; no staff are online right now.'):format(number))
  else
    say(src, ('Thanks. Report #%d was sent to staff.'):format(number))
  end
end, false)

RegisterCommand('reports', function(src)
  local open = {}
  for _, r in ipairs(load('reports', {})) do
    if r.open then open[#open + 1] = r end
  end
  if #open == 0 then return say(src, 'No open reports.') end
  for i = math.max(1, #open - 9), #open do
    local r = open[i]
    say(src, ('#%d %s: %s reported %s: %s'):format(r.n, os.date('!%m-%d %H:%M', r.at), r.from, r.target, r.reason))
  end
  say(src, ('%d open. Close one with /closereport <number>.'):format(#open))
end, true)

function Actions.closereport(src, args)
  local number = tonumber(args[1])
  local reports = load('reports', {})
  for _, r in ipairs(reports) do
    if r.n == number and r.open then
      r.open = false
      r.closed_by = name(src)
      save('reports', reports)
      log(('%s closed report #%d'):format(name(src), number))
      return say(src, ('Closed report #%d.'):format(number))
    end
  end
  say(src, 'Usage: /closereport <number of an open report>')
end

RegisterCommand('modlog', function(src)
  local entries = load('log', {})
  if #entries == 0 then return say(src, 'The moderation log is empty.') end
  for i = math.max(1, #entries - 14), #entries do say(src, entries[i]) end
end, true)

-- Kick and ban use the server's own commands, so the same ACL applies.
function Actions.kick(src, args)
  local id = online(args[1])
  if not id then return say(src, 'Usage: kick <id> [reason]') end
  local reason = clean(table.concat(args, ' ', 2), 120)
  if reason == '' then reason = 'Kicked by staff.' end
  log(('%s kicked %s (%s): %s'):format(name(src), name(id), license(id), reason))
  DropPlayer(id, reason)
end
function Actions.ban(src, args)
  local id = online(args[1])
  if not id then return say(src, 'Usage: ban <id> [reason]') end
  local reason = clean(table.concat(args, ' ', 2), 120):gsub('[;"]', ' ')
  log(('%s banned %s (%s): %s'):format(name(src), name(id), license(id), reason))
  ExecuteCommand(('ban %d %s'):format(id, reason))
end

for command in pairs({ mute = true, unmute = true, warn = true, closereport = true }) do
  RegisterCommand(command, Actions[command], true)
end

-- The ACL entry each menu action needs.
local Needs = { kick = 'command.clientkick', ban = 'command.ban', mute = 'command.mute',
  unmute = 'command.unmute', warn = 'command.warn', closereport = 'command.closereport' }

-- /staff (Home): a menu with players and open reports. The client only
-- shows it; every action is checked again here.
RegisterCommand('staff', function(src)
  if src == 0 then return say(src, 'Use the admin panel or the commands on the console.') end
  local players = {}
  for _, id in ipairs(GetPlayers()) do
    id = tonumber(id)
    players[#players + 1] = {
      id = id, name = name(id),
      warnings = #load('warns:' .. license(id), {}),
      muted = muteOf(id) ~= nil,
    }
  end
  local open = {}
  for _, r in ipairs(load('reports', {})) do
    if r.open then open[#open + 1] = { n = r.n, from = r.from, target = r.target, reason = r.reason } end
  end
  TriggerClientEvent('moderation:menu', src, players, open)
end, true)

RegisterNetEvent('moderation:action')
AddEventHandler('moderation:action', function(action, args)
  local src = source
  local need = Needs[action]
  if not need or not IsPlayerAceAllowed(src, need) or not IsPlayerAceAllowed(src, 'command.staff') then
    return say(src, 'Access denied.', { 255, 80, 80 })
  end
  if type(args) ~= 'table' then args = {} end
  local list = {}
  for i = 1, math.min(#args, 8) do list[i] = clean(args[i], 200) end
  Actions[action](src, list)
end)

-- The server's movement check caught someone moving faster than the game
-- allows (sv_movementChecks). Log it and tell staff, at most once a minute
-- per player.
local LastStrike = {}
AddEventHandler('sareMovementStrike', function(id, speed, limit, kind)
  id = tonumber(id)
  if not id then return end
  local teleport = kind == 'teleport'
  if teleport then
    log(('Movement check: %s (%s) jumped %d m without a server teleport'):format(name(id), license(id), speed or 0))
  else
    log(('Movement check: %s (%s) moved at %d m/s (limit %d)'):format(name(id), license(id), speed or 0, limit or 0))
  end
  local now = os.time()
  if LastStrike[id] and now - LastStrike[id] < 60 then return end
  LastStrike[id] = now
  local text = teleport
    and ('Possible teleport hack: %s (id %d) jumped %d m.'):format(name(id), id, speed or 0)
    or ('Possible speed hack: %s (id %d) moved at %d m/s.'):format(name(id), id, speed or 0)
  for _, admin in ipairs(staff()) do
    say(admin, text, { 255, 80, 80 })
  end
end)

AddEventHandler('playerDropped', function() LastReport[source] = nil; LastStrike[source] = nil end)

AddEventHandler('playerJoining', function()
  local src = source
  local mute = muteOf(src)
  if mute then say(src, muteText(mute), { 255, 80, 80 }) end
end)
