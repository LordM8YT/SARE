-- Client additions to common.lua (same chunk: `native`, `pack`, `resume` and
-- `encode` are in scope).
function TriggerServerEvent(name, ...) native.trigger_server(name, pack(...)) end
function TriggerLatentServerEvent(name, _bps, ...) TriggerServerEvent(name, ...) end
-- The same with arguments a script has packed itself.
function TriggerServerEventInternal(name, payload) TriggerServerEvent(name, table.unpack(msgpack.unpack(payload))) end
TriggerLatentServerEventInternal = TriggerServerEventInternal
joaat = GetHashKey
function RegisterKeyMapping(command, description, mapper, key)
  -- Mouse and controller buttons are left for the player to choose.
  if tostring(mapper):lower() ~= 'keyboard' then key = '' end
  native.key_mapping(tostring(command), tostring(description or command), tostring(key or ''))
end

-- UI drawn by the game with its own widgets: scripts pass text and choices,
-- never markup or code. UI.inputDialog and UI.progressBar wait for the player,
-- so call them from a thread or event handler.
local contexts, replies, next_token = {}, {}, 0
UI = {}

-- Web pages (`ui_page`, FiveM's NUI). The page runs in a browser of its own
-- with no way to the computer's files; it talks to this resource's scripts only.
local web_callbacks, web_events = {}, {}
local function yes(value) return value ~= nil and value ~= false and value ~= 0 end
function SendNuiMessage(text) native.web_message(tostring(text)) end
function SendNUIMessage(data) native.web_message(json.encode(data)) end
function SetNuiFocus(focus, cursor) native.web_focus(yes(focus), yes(cursor)) end
function SetNuiFocusKeepInput(keep) native.web_keep_input(yes(keep)) end
function IsNuiFocused() return (native.web_focused()) end
function IsNuiFocusKeepingInput() return (select(2, native.web_focused())) end
function RegisterNUICallback(name, fn) web_callbacks[tostring(name)] = fn end
RegisterNuiCallback = RegisterNUICallback
function RegisterNuiCallbackType(name) web_events[tostring(name)] = true end
-- The page asked for https://<resource>/<name>.
function __sare_web_call(name, data, id)
  local answered = false
  local function answer(result)
    if answered then return end
    answered = true
    native.web_reply(id, result == nil and 'null' or json.encode(result))
  end
  local fn = web_callbacks[name]
  if fn then
    resume(coroutine.create(function() fn(data, answer) end))
  elseif web_events[name] then
    TriggerEvent('__cfx_nui:' .. name, data, answer)
  else
    return false
  end
  return true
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
-- Ends this resource's bar, whose UI.progressBar answers false.
function UI.cancelProgress() return native.ui_cancel_progress() end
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

-- State bags: GlobalState, LocalPlayer.state, Player(id).state and
-- Entity(handle).state, with change handlers. What a script sets here stays in
-- this game; with replication on, the server gets it too if it wants to
-- (`sv_stateBagStrictMode`) and the player owns it.
local bag_handlers, next_bag_handler = {}, 0
function AddStateBagChangeHandler(key, bag, handler)
  next_bag_handler = next_bag_handler + 1
  bag_handlers[next_bag_handler] = { key = key, bag = bag, fn = handler }
  return next_bag_handler
end
function RemoveStateBagChangeHandler(cookie) bag_handlers[cookie] = nil end
function __sare_bag_change(bag, key, value, replicated)
  value = decode(value, 0, true)
  for _, h in pairs(bag_handlers) do
    if (h.key == nil or h.key == '' or h.key == key) and (h.bag == nil or h.bag == '' or h.bag == bag) then
      resume(coroutine.create(function() h.fn(bag, key, value, 0, replicated) end))
    end
  end
end
local function state_bag(name)
  local function resolve() return type(name) == 'function' and name() or name end
  local function set(_, key, value, replicated)
    if name == 'global' then error('GlobalState is set by the server', 3) end
    native.bag_set(resolve(), tostring(key), value, replicated == true)
  end
  return setmetatable({}, {
    __index = function(_, key)
      if key == 'set' then return set end
      return decode(native.bag_get(resolve(), key), 0, true)
    end,
    __newindex = function(_, key, value) set(nil, key, value, true) end,
  })
end
GlobalState = state_bag('global')
function Player(id) return { state = state_bag(('player:%s'):format(tonumber(id) or id)) } end
function Entity(handle) return { state = state_bag(('entity:%s'):format(handle)) } end
LocalPlayer = { state = state_bag(function() return ('player:%s'):format(GetPlayerServerId(PlayerId())) end) }
