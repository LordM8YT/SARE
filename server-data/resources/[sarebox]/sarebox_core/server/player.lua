-- Player objects and their storage. Characters are saved in the server
-- database (the `players` table, see migrations/), linked to the player's
-- license. Servers from before the database had them in resource KVP
-- (kvp/sarebox_core.json); they are copied over once, on the first start.

local Players = {}
-- Players on their way to where they log in: [src] = { point or nil, until }.
-- Until they are there, the game still reports the place it started at,
-- which must not become the character's saved position.
local Arriving = {}
local Core = { Functions = {}, Config = Config }
SareBox = Core

-- Storage: one row per character; everything but the ids and name as JSON.
local Store = {}
function Store.exists(citizenid)
  return MySQL.scalar.await('SELECT 1 FROM players WHERE citizenid = ?', { citizenid }) ~= nil
end
function Store.citizenid(license)
  return license and MySQL.scalar.await('SELECT citizenid FROM players WHERE license = ?', { license })
end
local function decoded(text)
  local ok, value = pcall(json.decode, text or 'null')
  if ok then return value end
end
function Store.load(citizenid)
  local row = citizenid and MySQL.single.await('SELECT * FROM players WHERE citizenid = ?', { citizenid })
  if not row then return nil end
  return {
    citizenid = row.citizenid,
    license = row.license,
    name = row.name,
    money = decoded(row.money),
    job = decoded(row.job),
    gang = decoded(row.gang),
    charinfo = decoded(row.charinfo),
    metadata = decoded(row.metadata),
    position = decoded(row.position),
  }
end
-- Saves everything but the license, which only changes through Store.insert
-- and MigrateCharacter. A missing row is created without a license.
function Store.save(data)
  MySQL.query.await([[
    INSERT INTO players (citizenid, name, money, job, gang, charinfo, metadata, position) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ON CONFLICT (citizenid) DO UPDATE SET name = excluded.name, money = excluded.money, job = excluded.job,
      gang = excluded.gang, charinfo = excluded.charinfo, metadata = excluded.metadata, position = excluded.position, last_updated = unixepoch()
  ]], { data.citizenid, data.name, json.encode(data.money), json.encode(data.job),
    json.encode(data.gang), json.encode(data.charinfo), json.encode(data.metadata),
    data.position and json.encode(data.position) or nil })
end
function Store.insert(data)
  MySQL.insert.await([[INSERT INTO players (citizenid, license, name, money, job, gang, charinfo, metadata)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)]], { data.citizenid, data.license, data.name, json.encode(data.money),
    json.encode(data.job), json.encode(data.gang), json.encode(data.charinfo), json.encode(data.metadata) })
end

-- Copies the characters of a server from before the database. The KVP file
-- is left as it was, as a backup; `db:imported` marks that it was copied.
local function importKvp()
  if GetResourceKvpString('db:imported') then return end
  local queries, characters = {}, 0
  local handle = StartFindKvp('player:')
  for key in function() return FindKvp(handle) end do
    local data = decoded(GetResourceKvpString(key))
    if type(data) == 'table' then
      characters = characters + 1
      queries[#queries + 1] = { query = [[INSERT OR IGNORE INTO players (citizenid, name, money, job, metadata, position)
        VALUES (?, ?, ?, ?, ?, ?)]], values = { key:sub(8), data.name, json.encode(data.money or {}), json.encode(data.job),
        json.encode(data.metadata or {}), data.position and json.encode(data.position) or nil } }
    end
  end
  EndFindKvp(handle)
  handle = StartFindKvp('license:')
  for key in function() return FindKvp(handle) end do
    queries[#queries + 1] = { query = 'UPDATE OR IGNORE players SET license = ? WHERE citizenid = ?',
      values = { key:sub(9), GetResourceKvpString(key) } }
  end
  EndFindKvp(handle)
  if #queries > 0 and not MySQL.transaction.await(queries) then
    print('^1[sarebox] Could not copy the characters from kvp/sarebox_core.json to the database; trying again next start.^7')
    return
  end
  SetResourceKvp('db:imported', tostring(characters))
  if characters > 0 then
    print(('[sarebox] Copied %d character(s) from kvp/sarebox_core.json to the database. The KVP file is kept as a backup.'):format(characters))
  end
end
importKvp()

-- Money amounts are whole dollars. Anything else (fractions, NaN, infinity,
-- strings that are not numbers, huge values) is refused, whoever asks.
local function wholeAmount(value, allowZero)
  local n = tonumber(value)
  if not n or n ~= n or n == math.huge or n == -math.huge then return nil end
  if n ~= math.floor(n) or n > Config.MaxMoney then return nil end
  if n < 0 or (n == 0 and not allowZero) then return nil end
  return math.tointeger(n)
end
local function validAccount(data, account) return type(account) == 'string' and type(data.money[account]) == 'number' end

local function newCitizenId()
  local chars = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789'
  while true do
    local id = {}
    for i = 1, 8 do
      local n = math.random(#chars)
      id[i] = chars:sub(n, n)
    end
    local citizenid = table.concat(id)
    if not Store.exists(citizenid) then return citizenid end
  end
end

local function jobData(name, grade)
  local job = Config.Jobs[name]
  if not job then return nil end
  grade = tonumber(grade) or 0
  local info = job.grades[grade]
  if not info then return nil end
  return {
    name = name,
    label = job.label,
    type = job.type,
    payment = info.payment,
    onduty = job.defaultDuty == true,
    isboss = info.isboss == true,
    grade = { level = grade, name = info.name },
  }
end

local function gangData(name, grade)
  local gang = Config.Gangs[name]
  grade = tonumber(grade) or 0
  local info = gang and gang.grades[grade]
  if not info then return nil end
  return { name = name, label = gang.label, isboss = info.isboss == true, grade = { level = grade, name = info.name } }
end

-- Who the character is, with Qbox's field names. Until a script asks (SARE
-- RP's identity form), there is no birthdate and the first name is the
-- player's name, so that scripts always have a name to show.
local Genders = { m = 0, f = 1, x = 2 }
local function charinfo(src, saved, metadata)
  if type(saved) == 'table' and saved.birthdate then return saved end
  local old = metadata.identity
  if type(old) == 'table' and old.firstname then
    metadata.identity = nil
    return { firstname = old.firstname, lastname = old.lastname or '', birthdate = old.dob, gender = Genders[old.gender] or 2 }
  end
  return { firstname = GetPlayerName(src), lastname = '', gender = 2 }
end

local function defaults(src, license, citizenid)
  return {
    citizenid = citizenid,
    license = license,
    name = GetPlayerName(src),
    money = { cash = Config.StartMoney.cash, bank = Config.StartMoney.bank },
    job = jobData('unemployed', 0),
    gang = gangData('none', 0),
    charinfo = charinfo(src, nil, {}),
    metadata = {},
    position = nil,
  }
end

local function createPlayer(src, data)
  local self = { PlayerData = data, Functions = {}, Offline = false }
  self.PlayerData.source = src
  local state = Player(src).state

  local function sync()
    state:set('cash', data.money.cash, true)
    state:set('bank', data.money.bank, true)
    state:set('job', data.job.name, true)
    state:set('gang', data.gang.name, true)
    state:set('citizenid', data.citizenid, true)
    TriggerClientEvent('sarebox:client:setPlayerData', src, data)
  end

  local function arrived(coords)
    local trip = Arriving[src]
    if not trip then return true end
    local point = trip.point
    local dx, dy = point and coords.x - point.x, point and coords.y - point.y
    if GetGameTimer() < trip.till and not (point and dx * dx + dy * dy < 20.0 * 20.0) then return false end
    Arriving[src] = nil
    return true
  end

  -- Saves into the database at once (see docs/sarebox.md, "When data is saved").
  function self.Functions.Save()
    if not data.license then return false end
    if DoesPlayerExist(src) then
      local coords = GetEntityCoords(GetPlayerPed(src))
      if coords and (coords.x ~= 0 or coords.y ~= 0) and arrived(coords) then
        data.position = { x = coords.x, y = coords.y, z = coords.z, heading = GetEntityHeading(GetPlayerPed(src)) }
      end
    end
    local ok, err = pcall(Store.save, data)
    if not ok then
      print(('^1Could not save character %s: %s^7'):format(data.citizenid, err))
      return false
    end
    return true
  end

  function self.Functions.GetMoney(account) return data.money[account] end

  local function changeMoney(account, value, reason, sign)
    local amount = wholeAmount(value, false)
    if not amount or not validAccount(data, account) then return false end
    local new = data.money[account] + sign * amount
    if new < 0 or new > Config.MaxMoney then return false end
    data.money[account] = new
    sync()
    self.Functions.Save()
    TriggerEvent('sarebox:server:moneyChanged', src, account, sign * amount, reason or 'unknown')
    TriggerClientEvent('sarebox:client:moneyChanged', src, account, sign * amount)
    return true
  end
  function self.Functions.AddMoney(account, amount, reason) return changeMoney(account, amount, reason, 1) end
  function self.Functions.RemoveMoney(account, amount, reason) return changeMoney(account, amount, reason, -1) end
  function self.Functions.SetMoney(account, value, reason)
    local amount = wholeAmount(value, true)
    if not amount or not validAccount(data, account) then return false end
    local delta = amount - data.money[account]
    data.money[account] = amount
    sync()
    self.Functions.Save()
    TriggerEvent('sarebox:server:moneyChanged', src, account, delta, reason or 'set')
    return true
  end

  function self.Functions.SetJob(name, grade)
    local job = jobData(name, grade)
    if not job then return false end
    data.job = job
    sync()
    self.Functions.Save()
    TriggerEvent('sarebox:server:onJobUpdate', src, job)
    TriggerClientEvent('sarebox:client:onJobUpdate', src, job)
    return true
  end
  function self.Functions.SetJobDuty(onDuty)
    data.job.onduty = onDuty == true
    sync()
    TriggerEvent('sarebox:server:setDuty', src, data.job.onduty)
    TriggerClientEvent('sarebox:client:setDuty', src, data.job.onduty)
  end

  function self.Functions.SetGang(name, grade)
    local gang = gangData(name, grade)
    if not gang then return false end
    data.gang = gang
    data.metadata.waitingGang = nil
    sync()
    self.Functions.Save()
    TriggerEvent('sarebox:server:onGangUpdate', src, gang)
    TriggerClientEvent('sarebox:client:onGangUpdate', src, gang)
    return true
  end

  -- SetCharInfo('firstname', 'Anna'), or several at once:
  -- SetCharInfo({ firstname = 'Anna', lastname = 'Berg' }).
  function self.Functions.SetCharInfo(key, value)
    for k, v in pairs(type(key) == 'table' and key or { [key] = value }) do data.charinfo[k] = v end
    sync()
    self.Functions.Save()
  end

  function self.Functions.SetMetaData(key, value)
    data.metadata[key] = value
    sync()
    self.Functions.Save()
  end
  function self.Functions.GetMetaData(key) return data.metadata[key] end

  sync()
  return self
end

function Core.Functions.GetPlayer(src) return Players[tonumber(src)] end
function Core.Functions.GetPlayerByCitizenId(citizenid)
  for _, player in pairs(Players) do
    if player.PlayerData.citizenid == citizenid then return player end
  end
end
function Core.Functions.GetPlayers()
  local list = {}
  for src in pairs(Players) do list[#list + 1] = src end
  table.sort(list)
  return list
end
function Core.Functions.GetJob(name) return Config.Jobs[name] end
function Core.Functions.GetGang(name) return Config.Gangs[name] end

-- Jobs from other resources, like QBCore's exports['qb-core']:AddJob: a
-- custom job lives in its own resource and adds itself when it starts.
--   exports.sarebox:AddJob('fisher', { label = 'Fisher', defaultDuty = true,
--     grades = { [0] = { name = 'Deckhand', payment = 40 } } })
-- Returns true, or false and the reason. Adding a job again replaces it.
local function cleanGroup(name, job, kind)
  if type(name) ~= 'string' or #name > 32 or not name:match('^[%w_%-]+$') then
    return nil, kind .. ' names are 1-32 letters, numbers, _ or -'
  end
  if type(job) ~= 'table' or type(job.label) ~= 'string' or job.label == '' then return nil, ('the %s needs a label'):format(kind) end
  if type(job.grades) ~= 'table' then return nil, ('the %s needs grades'):format(kind) end
  local grades = {}
  for level, grade in pairs(job.grades) do
    -- Exports and JSON may hand grade numbers over as strings.
    local n = tonumber(level)
    if not n or n < 0 or n > 100 or n ~= math.floor(n) then return nil, ('grade %s is not a whole number'):format(tostring(level)) end
    if type(grade) ~= 'table' or type(grade.name) ~= 'string' then return nil, ('grade %d needs a name'):format(n) end
    local payment = tonumber(grade.payment) or 0
    if payment < 0 or payment > Config.MaxMoney or payment ~= math.floor(payment) then
      return nil, ('grade %d has an invalid payment'):format(n)
    end
    grades[math.tointeger(n)] = { name = grade.name, payment = math.tointeger(payment), isboss = grade.isboss == true }
  end
  if not grades[0] then return nil, ('the %s needs grade 0, where new members start'):format(kind) end
  return { label = job.label, type = type(job.type) == 'string' and job.type or nil,
    defaultDuty = job.defaultDuty == true, offDutyPay = job.offDutyPay == true, grades = grades }
end
function Core.Functions.AddJob(name, job)
  local clean, err = cleanGroup(name, job, 'job')
  if not clean then
    print(('^3[sarebox] AddJob(%s) refused: %s^7'):format(tostring(name), err))
    return false, err
  end
  Config.Jobs[name] = clean
  -- Players who logged in before the job existed get it back now.
  for _, player in pairs(Players) do
    local waiting = player.PlayerData.metadata.waitingJob
    if type(waiting) == 'table' and waiting.name == name then
      player.PlayerData.metadata.waitingJob = nil
      if not player.Functions.SetJob(name, waiting.grade) then player.Functions.SetJob(name, 0) end
    end
  end
  TriggerEvent('sarebox:server:jobAdded', name, clean)
  return true
end
-- Gangs work like jobs, without duty and pay:
--   exports.sarebox:CreateGang('harbour', { label = 'Harbour Crew',
--     grades = { [0] = { name = 'Recruit' }, [1] = { name = 'Boss', isboss = true } } })
function Core.Functions.CreateGang(name, gang)
  local clean, err = cleanGroup(name, gang, 'gang')
  if not clean or name == 'none' then
    err = err or 'none means no gang'
    print(('^3[sarebox] CreateGang(%s) refused: %s^7'):format(tostring(name), err))
    return false, err
  end
  for _, grade in pairs(clean.grades) do grade.payment = nil end
  Config.Gangs[name] = { label = clean.label, grades = clean.grades }
  for _, player in pairs(Players) do
    local waiting = player.PlayerData.metadata.waitingGang
    if type(waiting) == 'table' and waiting.name == name and not player.Functions.SetGang(name, waiting.grade) then
      player.Functions.SetGang(name, 0)
    end
  end
  return true
end
local function addAll(groups, add)
  if type(groups) ~= 'table' then return false, 'expected a table of { name = group }' end
  local failed = {}
  for name, group in pairs(groups) do
    local ok, err = add(name, group)
    if not ok then failed[#failed + 1] = ('%s: %s'):format(tostring(name), err) end
  end
  if #failed > 0 then return false, table.concat(failed, '; ') end
  return true
end
function Core.Functions.AddJobs(jobs) return addAll(jobs, Core.Functions.AddJob) end
function Core.Functions.CreateGangs(gangs) return addAll(gangs, Core.Functions.CreateGang) end
-- Notify(src, text, type, duration in ms, title); the duration can be left out:
-- Notify(src, text, type, title).
function Core.Functions.Notify(src, text, kind, duration, title)
  if type(duration) == 'string' then duration, title = nil, duration end
  TriggerClientEvent('sare:ui:notify', src, { title = title or 'SARE Box', description = text, type = kind or 'inform', duration = duration })
end

local function loadSaved(src, citizenid)
  local data = Store.load(citizenid)
  if not data then return nil end
  data.name = GetPlayerName(src)
  data.metadata = type(data.metadata) == 'table' and data.metadata or {}
  local savedJob = type(data.job) == 'table' and data.job or {}
  local savedGrade = type(savedJob.grade) == 'table' and savedJob.grade.level or 0
  data.job = jobData(savedJob.name, savedGrade)
  if data.job then
    data.metadata.waitingJob = nil
  else
    -- A job from a resource that has not started (yet): work as unemployed
    -- and get the job back when its resource calls AddJob.
    if type(savedJob.name) == 'string' and savedJob.name ~= 'unemployed' then
      data.metadata.waitingJob = { name = savedJob.name, grade = tonumber(savedGrade) or 0 }
    end
    data.job = jobData('unemployed', 0)
  end
  -- The same for gangs.
  local savedGang = type(data.gang) == 'table' and data.gang or {}
  local gangGrade = type(savedGang.grade) == 'table' and savedGang.grade.level or 0
  data.gang = gangData(savedGang.name, gangGrade)
  if not data.gang then
    if type(savedGang.name) == 'string' then data.metadata.waitingGang = { name = savedGang.name, grade = tonumber(gangGrade) or 0 } end
    data.gang = gangData('none', 0)
  end
  data.charinfo = charinfo(src, data.charinfo, data.metadata)
  data.money = type(data.money) == 'table' and data.money or {}
  for name, start in pairs(Config.StartMoney) do
    if type(data.money[name]) ~= 'number' then data.money[name] = start end
  end
  return data
end

-- Characters from before signed identities are saved under the old,
-- unsigned license. A game reports that old license as its `legacy:`
-- identifier, but anyone who has seen a license (in server.cfg, the console
-- or /id) could report it too, so it is only a claim. `sarebox_migration`:
--   admin (default): an admin approves each claim with /sarebox_migrate.
--   auto: the first signed player to claim an old character gets it.
--   off:  old characters are not offered.
Core.Pending = {}
local function migrationMode()
  local mode = GetConvar('sarebox_migration', 'admin')
  if mode == 'auto' or mode == 'off' then return mode end
  return 'admin'
end
-- Licenses are stored as full identifiers (`license:<hex>`), as before.
-- A game's `legacy:<hex>` is the old `license:<hex>` it had here.
function Core.Functions.LegacyClaim(src)
  local legacy = GetPlayerIdentifierByType(src, 'legacy')
  local old = legacy and ('license:' .. legacy:gsub('^legacy:', ''))
  local citizenid = Store.citizenid(old)
  if citizenid then return old, citizenid end
end
-- Move an old character to the player's signed license. The old license is
-- removed, so the same character cannot be claimed again. With `replace`, a
-- character the player already has here is unlinked (kept, with no license).
function Core.Functions.MigrateCharacter(license, old, citizenid, replace)
  if Store.citizenid(old) ~= citizenid then return false end
  local current = Store.citizenid(license)
  if current and not replace then return false end
  local moved = MySQL.transaction.await({
    { query = 'UPDATE players SET license = NULL WHERE license = ?', values = { license } },
    { query = 'UPDATE players SET license = ? WHERE citizenid = ?', values = { license, citizenid } },
  })
  if not moved then return false end
  print(('[sarebox] Character %s moved from %s to %s%s'):format(citizenid, old, license,
    current and (' (unlinked character %s)'):format(current) or ''))
  return true
end

function Core.Functions.NewCharacter(src, license)
  local citizenid = newCitizenId()
  local data = defaults(src, license, citizenid)
  Store.insert(data)
  return data
end

-- The player is being put at `point` (nil: somewhere new): keep the saved
-- position until they are there. Big maps can take a while to load.
function Core.Functions.SetArriving(src, point)
  Arriving[src] = { point = point, till = GetGameTimer() + (point and 60000 or 10000) }
end

-- Load the character saved for this license, or create one. Players without
-- a license (an old game build) get a character that is not saved.
function Core.Functions.Login(src)
  -- Repeated joins or a restart racing a join keep the loaded character.
  if Players[src] then return Players[src] end
  local license = GetPlayerIdentifierByType(src, 'license')
  local data
  if license then
    local citizenid = Store.citizenid(license)
    data = loadSaved(src, citizenid)
    if not data and not citizenid then
      local legacy, old = Core.Functions.LegacyClaim(src)
      local mode = migrationMode()
      if legacy and mode == 'auto' and Core.Functions.MigrateCharacter(license, legacy, old) then
        citizenid = old
        data = loadSaved(src, citizenid)
      elseif legacy and mode == 'admin' then
        -- Play as an unsaved guest until an admin decides.
        Core.Pending[src] = { license = license, legacy = legacy, citizenid = old }
        local saved = Store.load(old)
        local oldName = saved and saved.name or '?'
        print(('[sarebox] %s (%d) claims the old character %s (last saved as %s). Check that it is really them, then: sarebox_migrate %d (or sarebox_migrate %d reject)')
          :format(GetPlayerName(src), src, old, oldName, src, src))
        data = defaults(src, nil, 'GUEST' .. src)
        data.pendingMigration = old
      end
    end
    if data and not data.pendingMigration then
      data.license = license
    elseif not data then
      data = Core.Functions.NewCharacter(src, license)
    end
  else
    data = defaults(src, nil, 'GUEST' .. src)
  end
  local player = createPlayer(src, data)
  Players[src] = player
  player.Functions.Save()
  return player
end

function Core.Functions.Logout(src)
  Core.Pending[src] = nil
  local player = Players[src]
  if not player then return end
  player.Functions.Save()
  Players[src], Arriving[src] = nil, nil
  TriggerEvent('sarebox:server:playerLoggedOut', src, player.PlayerData.citizenid)
end
