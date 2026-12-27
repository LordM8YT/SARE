-- Client additions to common.lua (same chunk: `native`, `pack`, `resume` and
-- `encode` are in scope).
function TriggerServerEvent(name, ...) native.trigger_server(name, pack(...)) end
function TriggerLatentServerEvent(name, _bps, ...) TriggerServerEvent(name, ...) end
joaat = GetHashKey
function RegisterKeyMapping(command, _description, _mapper, key)
  native.key_mapping(tostring(command), tostring(key))
end

-- UI drawn by the game with its own widgets: scripts pass text and choices,
-- never markup or code. UI.inputDialog and UI.progressBar wait for the player,
-- so call them from a thread or event handler.
local contexts, replies, next_token = {}, {}, 0
UI = {}
-- Web pages (NUI) are not supported. Say so once per resource, by name, and let
-- the rest of the script go on.
local nui_told = false
for _, name in ipairs({ 'SendNUIMessage', 'SendNuiMessage', 'SetNuiFocus', 'SetNuiFocusKeepInput',
  'RegisterNUICallback', 'RegisterNuiCallback', 'RegisterNuiCallbackType' }) do
  _G[name] = function()
    if nui_told then return end
    nui_told = true
    print(('WARNING: %s does nothing: SARE does not support web UI (NUI). This resource needs a SARE version of its screens, made with UI.registerContext, UI.inputDialog and the like.'):format(name))
  end
end

function UI.notify(data) native.ui_notify(data) end
function UI.registerContext(context)
  if context[1] then
    for _, item in ipairs(context) do UI.registerContext(item) end
    return
  end
  contexts[context.id] = context
end
function UI.showContext(id)
  local context = contexts[id]
  if not context then error(('no context menu %s'):format(id), 2) end
  local options = {}
  for i, option in ipairs(context.options or {}) do
    options[i] = { title = option.title, description = option.description, disabled = option.disabled }
  end
  native.ui_context({ id = id, title = context.title, options = options, canClose = context.canClose })
end
function UI.hideContext() native.ui_hide_context() end
local function await_reply(start)
  next_token = next_token + 1
  local token, p = next_token, promise.new()
  replies[token] = p
  start(token)
  return Citizen.Await(p)
end
function UI.inputDialog(heading, rows)
  return await_reply(function(token) native.ui_dialog(heading, rows, token) end)
end
function UI.progressBar(data)
  return await_reply(function(token) native.ui_progress(data, token) end)
end
function UI.showTextUI(text) native.ui_text(tostring(text)) end
function UI.hideTextUI() native.ui_text(nil) end

function __sare_ui_select(id, index)
  local context = contexts[id]
  local option = context and context.options and context.options[index]
  if not option then return end
  resume(coroutine.create(function()
    if option.onSelect then option.onSelect(option.args) end
    if option.event then TriggerEvent(option.event, option.args) end
    if option.serverEvent then TriggerServerEvent(option.serverEvent, option.args) end
    if option.menu then UI.showContext(option.menu) end
  end))
end
-- The player closed the menu without choosing.
function __sare_ui_close(id)
  local context = contexts[id]
  if context and context.onExit then resume(coroutine.create(context.onExit)) end
end
function __sare_ui_reply(token, value)
  local p = replies[token]
  replies[token] = nil
  if p then p:resolve(value) end
end

-- State bags the server replicates (read-only here, like FiveM for state
-- the client does not own): GlobalState, LocalPlayer.state,
-- Player(id).state and Entity(handle).state, with change handlers.
local bag_handlers, next_bag_handler = {}, 0
function AddStateBagChangeHandler(key, bag, handler)
  next_bag_handler = next_bag_handler + 1
  bag_handlers[next_bag_handler] = { key = key, bag = bag, fn = handler }
  return next_bag_handler
end
function RemoveStateBagChangeHandler(cookie) bag_handlers[cookie] = nil end
function __sare_bag_change(bag, key, value, replicated)
  for _, h in pairs(bag_handlers) do
    if (h.key == nil or h.key == '' or h.key == key) and (h.bag == nil or h.bag == '' or h.bag == bag) then
      resume(coroutine.create(function() h.fn(bag, key, value, 0, replicated) end))
    end
  end
end
local function state_bag(name)
  local function resolve() return type(name) == 'function' and name() or name end
  return setmetatable({}, {
    __index = function(_, key) return native.bag_get(resolve(), key) end,
    __newindex = function() error('state bags are set by the server', 2) end,
  })
end
GlobalState = state_bag('global')
function Player(id) return { state = state_bag(('player:%s'):format(tonumber(id) or id)) } end
function Entity(handle) return { state = state_bag(('entity:%s'):format(handle)) } end
LocalPlayer = { state = state_bag(function() return ('player:%s'):format(GetPlayerServerId(PlayerId())) end) }
