-- The staff menu (Home or /staff). The server sends it only to staff and
-- checks every action again.
local function action(name, ...)
  TriggerServerEvent('moderation:action', name, { ... })
end

local function ask(title, fields)
  return UI.inputDialog(title, fields)
end

local function playerMenu(p)
  UI.registerContext({
    id = 'moderation_player',
    title = ('%s (%d)'):format(p.name, p.id),
    options = {
      { title = 'Warn', description = ('%d warnings so far'):format(p.warnings), onSelect = function()
          local values = ask('Warn ' .. p.name, { { type = 'input', label = 'Reason', required = true } })
          if values then action('warn', p.id, values[1]) end
        end },
      p.muted and { title = 'Unmute', onSelect = function() action('unmute', p.id) end }
        or { title = 'Mute', onSelect = function()
          local values = ask('Mute ' .. p.name, {
            { type = 'number', label = 'Minutes (0 = until unmuted)', default = 30, required = true },
            { type = 'input', label = 'Reason' },
          })
          if values then action('mute', p.id, values[1], values[2] or '') end
        end },
      { title = 'Kick', onSelect = function()
          local values = ask('Kick ' .. p.name, { { type = 'input', label = 'Reason' } })
          if values then action('kick', p.id, values[1] or '') end
        end },
      { title = 'Ban', description = 'Bans their license from this server', onSelect = function()
          local values = ask('Ban ' .. p.name, { { type = 'input', label = 'Reason', required = true } })
          if values then action('ban', p.id, values[1]) end
        end },
      { title = 'Back', menu = 'moderation_staff' },
    },
  })
  UI.showContext('moderation_player')
end

local function reportMenu(r)
  UI.registerContext({
    id = 'moderation_report',
    title = ('Report #%d'):format(r.n),
    options = {
      { title = ('%s reported %s'):format(r.from, r.target), description = r.reason },
      { title = 'Close report', onSelect = function() action('closereport', r.n) end },
      { title = 'Back', menu = 'moderation_staff' },
    },
  })
  UI.showContext('moderation_report')
end

RegisterNetEvent('moderation:menu', function(players, reports)
  local options = {}
  for _, r in ipairs(reports) do
    options[#options + 1] = {
      title = ('Report #%d: %s'):format(r.n, r.target),
      description = r.reason,
      onSelect = function() reportMenu(r) end,
    }
  end
  for _, p in ipairs(players) do
    local notes = {}
    if p.muted then notes[#notes + 1] = 'muted' end
    if p.warnings > 0 then notes[#notes + 1] = p.warnings .. ' warnings' end
    options[#options + 1] = {
      title = ('%d  %s'):format(p.id, p.name),
      description = table.concat(notes, ', '),
      onSelect = function() playerMenu(p) end,
    }
  end
  UI.registerContext({ id = 'moderation_staff', title = 'Staff', options = options })
  UI.showContext('moderation_staff')
end)

RegisterKeyMapping('staff', 'Staff menu', 'keyboard', 'HOME')
