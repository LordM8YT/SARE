-- FiveM's natives for the player's own game, on the functions of game.rs:
-- the screen, the camera, drawing, controls and small sums about entities.
-- Loaded after client.lua, in the same chunk.
local function whole(value) return math.floor(tonumber(value) or 0) end
local function real(value) return (tonumber(value) or 0) + 0.0 end
local function byte(value) return math.max(0, math.min(255, whole(value))) end
local function rgba(r, g, b, a) return { byte(r), byte(g), byte(b), byte(a or 255) } end
local function on(value) return value == true or (value ~= nil and value ~= false and value ~= 0) end
-- A vector or three numbers, and what comes after them.
local function xyz(a, b, c, ...)
  if type(a) == 'number' or a == nil then return real(a), real(b), real(c), ... end
  return a.x + 0.0, a.y + 0.0, a.z + 0.0, b, c, ...
end

-- The clock, the screen and the player's health.
function GetClockHours() return (native.clock()) end
function GetClockMinutes() return (select(2, native.clock())) end
function GetClockSeconds() return 0 end
-- The date is today's; months count from 0. The sky is always clear.
local function today()
  local left, year = os.time() // 86400, 1970
  local function leap() return year % 4 == 0 and (year % 100 ~= 0 or year % 400 == 0) end
  while left >= (leap() and 366 or 365) do left, year = left - (leap() and 366 or 365), year + 1 end
  for month, days in ipairs({ 31, leap() and 29 or 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31 }) do
    if left < days then return year, month - 1, left + 1 end
    left = left - days
  end
end
function GetClockYear() return (today()) end
function GetClockMonth() return (select(2, today())) end
function GetClockDayOfMonth() return (select(3, today())) end
function GetPrevWeatherTypeHashName() return GetHashKey('CLEAR') end
GetNextWeatherTypeHashName = GetPrevWeatherTypeHashName
function GetRainLevel() return 0.0 end
GetWindSpeed, GetSnowLevel = GetRainLevel, GetRainLevel
function IsPauseMenuActive() return native.paused() end
function GetActiveScreenResolution()
  local size = native.screen()
  return whole(size[1]), whole(size[2])
end
GetScreenResolution = GetActiveScreenResolution
function GetAspectRatio()
  local size = native.screen()
  return size[2] > 0 and size[1] / size[2] or 16 / 9
end
GetScreenAspectRatio = GetAspectRatio
local function me(ped) return ped == PlayerPedId() or ped == -1 end
function GetEntityHealth(entity)
  local health, most = native.life()
  if me(entity) then return life_shown(health) end
  return DoesEntityExist(entity) and life_shown(most) or 0
end
function GetEntityMaxHealth() return life_shown((select(2, native.life()))) end
function IsEntityDead(entity) return me(entity) and (select(3, native.life())) or false end
IsPedDeadOrDying, IsPedFatallyInjured, IsPlayerDead = IsEntityDead, IsEntityDead, IsEntityDead
function GetPedArmour(ped) return me(ped) and whole((select(4, native.life()))) or 0 end
-- The server decides, and says no unless it has `set sv_clientHealth true`.
do
  -- Scripts ask every frame. The server hears it when something changes.
  local asked = {}
  local function ask(what, value, now)
    local last = asked[what]
    if now == value or last and last.value == value and GetGameTimer() < last.at + 1000 then return end
    asked[what] = { value = value, at = GetGameTimer() }
    native.set_life(what, value + 0.0)
  end
  function SetEntityHealth(ped, health)
    if me(ped) then ask('health', life_meant(health), (native.life())) end
  end
  function SetEntityMaxHealth(ped, health)
    if me(ped) then ask('max', life_meant(health), (select(2, native.life()))) end
  end
  SetPedMaxHealth = SetEntityMaxHealth
  function SetPedArmour(ped, armour) if me(ped) then ask('armour', armour, (select(4, native.life()))) end end
  function SetEntityInvincible(ped, yes) if me(ped) then ask('invincible', on(yes) and 1 or 0, asked.invincible and asked.invincible.value) end end
  function SetPlayerInvincible(_player, yes) SetEntityInvincible(-1, yes) end
  function ApplyDamageToPed(ped, amount)
    if me(ped) and amount > 0 then native.set_life('health', math.max(0.0, (native.life()) - amount)) end
  end
  function NetworkResurrectLocalPlayer(x, y, z, heading)
    if #(GetEntityCoords(PlayerPedId()) - vector3(x, y, z)) > 2.0 then
      SetEntityCoords(PlayerPedId(), x, y, z)
      SetEntityHeading(PlayerPedId(), heading or 0.0)
    end
    native.lie(nil)
    asked.health = nil
    native.set_life('revive', 0.0)
  end
end
-- Who hit the player last. SARE does not know where: call it the chest.
function HasPedBeenDamagedByWeapon(ped, weapon)
  local by, with = native.hit()
  return me(ped) and by ~= 0 and with == weapon
end
function HasEntityBeenDamagedByAnyPed(entity) return me(entity) and (native.hit()) ~= 0 end
function GetPedLastDamageBone(ped) return me(ped) and (native.hit()) ~= 0, 10706 end
function GetPedSourceOfDeath(ped) return me(ped) and (native.hit()) or 0 end
function GetPedCauseOfDeath(ped) return me(ped) and (select(2, native.hit())) or 0 end
function ClearEntityLastDamageEntity(entity) if me(entity) then native.forget_hit() end end
ClearPedLastWeaponDamage, ClearEntityLastWeaponDamage = ClearEntityLastDamageEntity, ClearEntityLastDamageEntity
function SetPlayerSprint(_player, may) native.sprint(on(may)) end

-- Vehicles. The rest is in vehicle.lua.
function GetVehiclePedIsIn(ped, last)
  if not me(ped) then return native.vehicle_of(tonumber(ped) or 0) end
  local vehicle = native.vehicle()
  return vehicle == 0 and on(last) and DoesEntityExist(native.last_vehicle()) and native.last_vehicle() or vehicle
end
function GetPlayersLastVehicle() return GetVehiclePedIsIn(-1, true) end
-- Cars use fuel only once a script asks for it.
do
  local uses, rate = false, 1.0
  local function tell() native.thirst(uses and rate or nil) end
  function SetFuelConsumptionState(state) uses = on(state) tell() end
  function GetFuelConsumptionState() return uses end
  function SetFuelConsumptionRateMultiplier(value) rate = real(value) tell() end
  function GetFuelConsumptionRateMultiplier() return rate end
  function DoesVehicleUseFuel(vehicle) return IsEntityAVehicle(vehicle) end
end
function SetVehicleFixed(vehicle)
  SetVehicleBodyHealth(vehicle, 1000.0)
  SetVehicleEngineHealth(vehicle, 1000.0)
end
function TaskLeaveVehicle(ped)
  if not me(ped) then return end
  native.board_vehicle(nil)
  native.leave_vehicle()
end
TaskLeaveAnyVehicle = TaskLeaveVehicle
-- The server decides, as when the player presses F.
function TaskWarpPedIntoVehicle(ped, vehicle, seat)
  if not me(ped) then return end
  if seat == nil or seat == -1 then return native.enter_vehicle(vehicle) end
  -- On the first free seat, as soon as somebody sits at the wheel.
  native.board_vehicle(vehicle)
end
SetPedIntoVehicle = TaskWarpPedIntoVehicle
function TaskEnterVehicle(ped, vehicle, _ms, seat) TaskWarpPedIntoVehicle(ped, vehicle, seat) end
function GetVehiclePedIsTryingToEnter() return 0 end
GetVehiclePedIsEntering = GetVehiclePedIsTryingToEnter
function GetClosestVehicle(...)
  local x, y, z, reach = xyz(...)
  local at, near, best = vector3(x, y, z), 0, tonumber(reach) or 5.0
  for _, vehicle in ipairs(GetGamePool('CVehicle')) do
    local away = #(GetEntityCoords(vehicle) - at)
    if away <= best then near, best = vehicle, away end
  end
  return near
end
function IsAnyVehicleNearPoint(...) return GetClosestVehicle(...) ~= 0 end
-- Half the width and length of a car and its height, whatever the model.
local car_box = { 1.0, 2.4, 1.6 }
function GetModelDimensions()
  local wide, long, top = table.unpack(car_box)
  return vector3(-wide, -long, 0.0), vector3(wide, long, top)
end
function IsVehicleStopped(vehicle) return GetEntitySpeed(vehicle) < 0.1 end
-- Rays from one place to another. They meet vehicles and people, as boxes, and
-- pass through the ignored entity and the car it sits in. Thin ones meet the
-- world too, a frame later.
do
  local results, last = {}, 0
  -- Where the way from `a` by `d` enters a box, 0 to 1, and from which side.
  -- A box reaches a metre into the ground: scripts cast from an entity's
  -- coordinates, which are at its feet here, and streets slope.
  local function enters(a, d, half, top)
    local first, final, normal = 0.0, 1.0, nil
    for axis, range in pairs({ x = { -half[1], half[1] }, y = { -half[2], half[2] }, z = { -1.0, top } }) do
      if math.abs(d[axis]) < 1e-6 then
        if a[axis] < range[1] or a[axis] > range[2] then return end
      else
        local near, far = (range[1] - a[axis]) / d[axis], (range[2] - a[axis]) / d[axis]
        if near > far then near, far = far, near end
        if near > first then first, normal = near, { axis, d[axis] > 0 and -1.0 or 1.0 } end
        final = math.min(final, far)
      end
    end
    -- Without a side it starts inside.
    if first <= final then return first, normal end
  end
  local function cast(from, to, radius, flags, ignored)
    local best, result = 2.0, { 2, false, vector3(0.0, 0.0, 0.0), vector3(0.0, 0.0, 0.0), 0 }
    ignored = tonumber(ignored) or 0
    local ride = ignored ~= 0 and GetEntityType(ignored) == 1 and GetVehiclePedIsIn(ignored, false) or 0
    local function try(pool, wide, long, top)
      for _, entity in ipairs(GetGamePool(pool)) do
        if entity ~= ignored and entity ~= ride then
          local a = GetOffsetFromEntityGivenWorldCoords(entity, from)
          local d = GetOffsetFromEntityGivenWorldCoords(entity, to) - a
          local at, side = enters(a, d, { wide + radius, long + radius }, top + radius)
          -- A thin ray that starts inside something does not hit it; a wide
          -- one touches it there already, and the nearest one counts.
          if at and not side then at = radius > 0 and #(GetEntityCoords(entity) - from) / 1000 - 1 or nil end
          if at and at < best then
            local n = { x = 0.0, y = side and 0.0 or -1.0, z = 0.0 }
            if side then n[side[1]] = side[2] end
            local normal = GetOffsetFromEntityInWorldCoords(entity, n.x, n.y, n.z) - GetEntityCoords(entity)
            best, result = at, { 2, true, from + (to - from) * math.max(at, 0.0), normal, entity }
          end
        end
      end
    end
    flags = whole(flags)
    if flags & 2 ~= 0 then try('CVehicle', table.unpack(car_box)) end
    if flags & 12 ~= 0 then try('CPed', 0.35, 0.35, 1.8) end
    last = last + 1
    results[last] = result
    result.at = best
    return last
  end
  local function ray(...)
    local x, y, z, a, b, c, d, e, f = xyz(...)
    local x2, y2, z2, flags, ignored = xyz(a, b, c, d, e, f)
    return cast(vector3(x, y, z), vector3(x2, y2, z2), 0.0, flags, ignored)
  end
  -- 1 is the world, 16 its objects.
  local function far_ray(...)
    local handle = ray(...)
    local x, y, z, a, b, c, d, e = xyz(...)
    local x2, y2, z2, flags = xyz(a, b, c, d, e)
    if whole(flags) & 17 ~= 0 then
      local result = results[handle]
      result.from, result.to = vector3(x, y, z), vector3(x2, y2, z2)
      result.world = native.cast({ x, y, z }, { x2, y2, z2 })
    end
    return handle
  end
  CastRayPointToPoint, StartShapeTestRay, StartShapeTestLosProbe = far_ray, far_ray, far_ray
  StartExpensiveSynchronousShapeTestLosProbe = ray
  function StartShapeTestCapsule(...)
    local x, y, z, a, b, c, d, e, f = xyz(...)
    local x2, y2, z2, radius, flags, ignored = xyz(a, b, c, d, e, f)
    return cast(vector3(x, y, z), vector3(x2, y2, z2), real(radius), flags, ignored)
  end
  -- 2 (ready), whether it hit, where, the side it hit and what.
  function GetShapeTestResult(handle)
    local result = results[handle]
    if result and result.world then
      local ready, at, side = native.landed(result.world)
      if not ready then return 1, false, vector3(0.0, 0.0, 0.0), vector3(0.0, 0.0, 0.0), 0 end
      if at and at < result.at then
        result = { 2, true, result.from + (result.to - result.from) * at, vector3(side[1], side[2], side[3]), 0 }
      end
    end
    results[handle] = nil
    if not result then return 0, false, vector3(0.0, 0.0, 0.0), vector3(0.0, 0.0, 0.0), 0 end
    return table.unpack(result, 1, 5)
  end
  GetRaycastResult = GetShapeTestResult
  -- The same with what the surface is made of, which SARE does not tell.
  function GetShapeTestResultIncludingMaterial(handle)
    local ready, hit, at, side, entity = GetShapeTestResult(handle)
    return ready, hit, at, side, 0, entity
  end
end
-- As the crow flies: SARE has no road network to measure.
function CalculateTravelDistanceBetweenPoints(x1, y1, z1, x2, y2, z2) return #(vector3(x1, y1, z1) - vector3(x2, y2, z2)) end
-- SARE has no classes or seats per model: a sedan with four seats.
function GetVehicleClass() return 1 end
GetVehicleClassFromName = GetVehicleClass
function GetVehicleMaxNumberOfPassengers() return 3 end
function GetVehicleModelNumberOfSeats() return 4 end
function GetVehiclePedIsUsing(ped) return GetVehiclePedIsIn(ped) end
function GetVehicleType(vehicle) return IsEntityAVehicle(vehicle) and 'automobile' or nil end
function GetVehicleNumberOfPassengers() return 0 end
-- Bones have no names: every one is where the entity is.
function GetEntityBoneIndexByName() return -1 end
function GetPedBoneIndex() return 0 end
function GetWorldPositionOfEntityBone(entity) return GetEntityCoords(entity) end
GetEntityBonePosition_2 = GetWorldPositionOfEntityBone
function HasEntityClearLosToEntity(entity, other) return DoesEntityExist(entity) and DoesEntityExist(other) end
function GetEntityPlayerIsFreeAimingAt() return false, 0 end
function GetEntityScript() end
function GetWaterHeight() return false, 0.0 end
GetWaterHeightNoWaves = GetWaterHeight
function IsThisModelACar() return true end
for _, kind in ipairs({ 'Bike', 'Bicycle', 'Boat', 'Heli', 'Plane', 'Quadbike', 'Train' }) do
  _G['IsThisModelA' .. kind] = function() return false end
end
GetDisplayNameFromVehicleModel = tostring
function GetEntityFromStateBagName(bag)
  local id = tonumber(bag:match('^entity:(%d+)$'))
  return id and DoesEntityExist(id) and id or 0
end
function GetPlayerFromStateBagName(bag)
  local id = tonumber(bag:match('^player:(%d+)$'))
  return id and GetPlayerFromServerId(id) or 0
end
function IsEntityWaitingForWorldCollision() return false end
function IsPedInVehicle(ped, vehicle) return vehicle ~= 0 and GetVehiclePedIsIn(ped) == vehicle end
function IsPedSittingInAnyVehicle(ped) return IsPedInAnyVehicle(ped, false) end
function IsPedSittingInVehicle(ped, vehicle) return IsPedInVehicle(ped, vehicle) end
function IsPedOnFoot(ped) return not IsPedInAnyVehicle(ped, false) end

-- Network IDs are the handles.
function NetToVeh(id) return NetworkGetEntityFromNetworkId(id) end
NetToPed, NetToObj, NetToEnt = NetToVeh, NetToVeh, NetToVeh
function VehToNet(entity) return NetworkGetNetworkIdFromEntity(entity) end
PedToNet, ObjToNet = VehToNet, VehToNet
NetworkDoesEntityExistWithNetworkId = NetworkDoesNetworkIdExist
function NetworkGetEntityIsNetworked(entity) return DoesEntityExist(entity) end
local function is_type(kind) return function(entity) return GetEntityType(entity) == kind end end
IsEntityAPed, IsEntityAVehicle, IsEntityAnObject = is_type(1), is_type(2), is_type(3)

-- Ways and distances. A heading of 0 looks south in SARE.
function GetEntityForwardVector(entity)
  local turn = math.rad(GetEntityHeading(entity))
  return vector3(math.sin(turn), -math.cos(turn), 0.0)
end
function GetEntityForwardX(entity) return GetEntityForwardVector(entity).x end
function GetEntityForwardY(entity) return GetEntityForwardVector(entity).y end
function GetEntityRotation(entity) return vector3(0.0, 0.0, GetEntityHeading(entity)) end
function GetOffsetFromEntityInWorldCoords(entity, ...)
  local right, ahead, up = xyz(...)
  local at, way = GetEntityCoords(entity), GetEntityForwardVector(entity)
  return vector3(at.x + way.x * ahead + way.y * right, at.y + way.y * ahead - way.x * right, at.z + up)
end
function GetOffsetFromEntityGivenWorldCoords(entity, ...)
  local x, y, z = xyz(...)
  local at, way = GetEntityCoords(entity), GetEntityForwardVector(entity)
  x, y = x - at.x, y - at.y
  return vector3(x * way.y - y * way.x, x * way.x + y * way.y, z - at.z)
end
function GetDistanceBetweenCoords(...)
  local x, y, z, a, b, c, d = xyz(...)
  local x2, y2, z2, with_height = xyz(a, b, c, d)
  local up = on(with_height) and z2 - z or 0.0
  return math.sqrt((x2 - x) ^ 2 + (y2 - y) ^ 2 + up ^ 2)
end
Vdist = function(x, y, z, x2, y2, z2) return GetDistanceBetweenCoords(x, y, z, x2, y2, z2, true) end
Vdist2 = function(...) return Vdist(...) ^ 2 end
function GetHeadingFromVector_2d(x, y) return math.deg(math.atan(x, -y)) % 360.0 end

-- Standing still: the player, the car they drive, or an entity they control.
function FreezeEntityPosition(entity, frozen)
  if me(entity) then
    native.freeze(on(frozen))
  elseif entity ~= 0 and entity == native.vehicle() then
    native.freeze_vehicle(entity, on(frozen))
  elseif on(frozen) and entity ~= 0 then
    SetEntityVelocity(entity, 0.0, 0.0, 0.0)
  end
end
-- FiveM: not free to move; the flags are about details SARE does not have.
function SetPlayerControl(_player, control) native.freeze(not on(control)) end

-- Controls a script takes away, for this frame.
local pressed, released = IsControlPressed, IsControlReleased
local just_pressed, just_released = IsControlJustPressed, IsControlJustReleased
IsDisabledControlPressed, IsDisabledControlReleased = pressed, released
IsDisabledControlJustPressed, IsDisabledControlJustReleased = just_pressed, just_released
function IsControlPressed(group, control)
  return not native.control_disabled(control) and pressed(group, control)
end
function IsControlReleased(group, control) return not IsControlPressed(group, control) end
function IsControlJustPressed(group, control)
  return not native.control_disabled(control) and just_pressed(group, control)
end
function IsControlJustReleased(group, control)
  return not native.control_disabled(control) and just_released(group, control)
end
function IsControlEnabled(_group, control) return not native.control_disabled(control) end
function DisableControlAction(_group, control, disable)
  if disable == nil then disable = true end
  native.disable(whole(control), on(disable))
end
function EnableControlAction(_group, control) native.disable(whole(control), false) end
function DisableAllControlActions() native.disable_all() end
function DisablePlayerFiring() native.disable(24, true) end
function IsUsingKeyboard() return true end
IsInputDisabled = IsUsingKeyboard

-- The HUD and a black screen.
function DisplayRadar(show) native.radar(on(show)) end
function DisplayHud(show) native.hud(on(show)) end
-- SARE's own, for a HUD script that has a speedometer.
function DisplaySpeedometer(show) native.speedometer(on(show)) end
-- SARE's own, for a HUD script that shows health and the like: SARE's box in the
-- corner then only shows ammunition and wanted stars, and the key hints go.
function DisplayStatus(show) native.status(on(show)) end
function SetMinimapClipType(kind) native.minimap_round(whole(kind) == 1) end
function SetMinimapComponentPosition(name, _alignX, _alignY, x, y, wide, high)
  -- Its mask and glow follow the map itself.
  if name == 'minimap' then native.minimap_place(x, y, wide, high) end
end
function HideHudAndRadarThisFrame() native.hide_hud() end
function DoScreenFadeOut(ms) native.fade(1.0, whole(ms)) end
function DoScreenFadeIn(ms) native.fade(0.0, whole(ms)) end
function IsScreenFadedOut() return (native.darkness()) >= 1.0 end
function IsScreenFadedIn() return (native.darkness()) <= 0.0 end
function IsScreenFadingOut()
  local dark, to = native.darkness()
  return to == 1.0 and dark < 1.0
end
function IsScreenFadingIn()
  local dark, to = native.darkness()
  return to == 0.0 and dark > 0.0
end

-- Drawing, for this frame: call it from a loop with Wait(0).
local origin
-- Where on the screen, counted from `SetDrawOrigin`; nil behind the camera.
local function from_origin(x, y)
  x, y = real(x), real(y)
  if not origin then return x, y end
  local seen, ox, oy = native.project(origin.x, origin.y, origin.z)
  if seen then return x + ox, y + oy end
end
function DrawRect(x, y, width, height, r, g, b, a)
  x, y = from_origin(x, y)
  if not x then return end
  native.draw_rect({ x, y }, { real(width), real(height) }, rgba(r, g, b, a))
end
function DrawLine(...)
  local x, y, z, a, b, c, d, e, f, g = xyz(...)
  local x2, y2, z2, red, green, blue, alpha = xyz(a, b, c, d, e, f, g)
  native.draw_line({ x, y, z }, { x2, y2, z2 }, rgba(red, green, blue, alpha))
end
function DrawMarker(kind, ...)
  local x, y, z, a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t = xyz(...)
  local _, _, _, a2, b2, c2, d2, e2, f2, g2, h2, i2, j2, k2, l2, m2, n2, o2, p2, q2 =
    xyz(a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t)
  local pitch, roll, yaw, a3, b3, c3, d3, e3, f3, g3, h3, i3, j3, k3 =
    xyz(a2, b2, c2, d2, e2, f2, g2, h2, i2, j2, k2, l2, m2, n2, o2, p2, q2)
  local wide, deep, high, red, green, blue, alpha, bob, face, _, spin = xyz(a3, b3, c3, d3, e3, f3, g3, h3, i3, j3, k3)
  if alpha == nil then return end
  native.draw_marker(whole(kind), { x, y, z }, { pitch, roll, yaw }, { wide, deep, high },
    rgba(red, green, blue, alpha), on(bob), on(face), on(spin))
end
local parts = {}
local style
local function plain() style = { scale = 1.0, color = { 255, 255, 255, 255 }, centred = false, shadow = false } end
plain()
function SetTextScale(_, size) style.scale = real(size) end
function SetTextColour(r, g, b, a) style.color = rgba(r, g, b, a) end
SetTextColor = SetTextColour
function SetTextCentre(centre) style.centred = on(centre) end
function SetTextJustification(side) style.centred = side == 0 end
function SetTextOutline() style.shadow = true end
function SetTextDropShadow() style.shadow = true end
SetTextDropshadow = SetTextDropShadow
-- Texts a script gave a name (`AddTextEntry`), to begin a text with.
local entries = {}
function AddTextEntry(entry, text) entries[tostring(entry)] = tostring(text) end
function DoesTextLabelExist(entry) return entries[tostring(entry)] ~= nil end
function GetLabelText(entry) return entries[tostring(entry)] or tostring(entry) end
-- What such a text says before anything is added to it.
local function begins(entry) return ((entries[tostring(entry)] or ''):gsub('~[a1]~', '')) end
function BeginTextCommandDisplayText(entry) parts = { begins(entry) } end
SetTextEntry = BeginTextCommandDisplayText
function EndTextCommandDisplayText(x, y)
  x, y = from_origin(x, y)
  if x then
    native.draw_text(table.concat(parts), { x, y }, style.scale, style.color, style.centred, style.shadow)
  end
  parts = {}
  plain()
end
DrawText = EndTextCommandDisplayText
-- Names above players' heads. Only the name (0) is drawn.
do
  local tags, drawing = {}, false
  local function draw()
    while next(tags) do
      for ped, tag in pairs(tags) do
        if tag.shown and DoesEntityExist(ped) then
          local at = GetEntityCoords(ped)
          local seen, x, y = native.project(at.x, at.y, at.z + 2.1)
          if seen then native.draw_text(tag.name, { x, y }, 0.35, { 255, 255, 255, 255 }, true, true) end
        end
      end
      Wait(0)
    end
    drawing = false
  end
  function CreateFakeMpGamerTag(ped, name)
    local tag = tags[ped] or {}
    tag.name, tags[ped] = tostring(name), tag
    if not drawing then
      drawing = true
      CreateThread(draw)
    end
    return ped
  end
  function SetMpGamerTagVisibility(id, part, yes) if part == 0 and tags[id] then tags[id].shown = on(yes) end end
  function SetMpGamerTagName(id, name) if tags[id] then tags[id].name = tostring(name) end end
  function IsMpGamerTagActive(id) return tags[id] ~= nil end
  function RemoveMpGamerTag(id) tags[id] = nil end
end
-- Blip names use the same functions for their text (client.rs).
local blip_text = AddTextComponentSubstringPlayerName
local naming = false
local begin_blip, end_blip = BeginTextCommandSetBlipName, EndTextCommandSetBlipName
function BeginTextCommandSetBlipName(entry)
  naming = true
  begin_blip(entry)
  if entries[tostring(entry)] then blip_text(begins(entry)) end
end
function EndTextCommandSetBlipName(blip) naming = false end_blip(blip) end
function AddTextComponentSubstringPlayerName(text)
  if naming then blip_text(tostring(text)) elseif #parts < 32 then parts[#parts + 1] = tostring(text) end
end
AddTextComponentString = AddTextComponentSubstringPlayerName
AddTextComponentSubstringKeyboardDisplay = AddTextComponentSubstringPlayerName
AddTextComponentInteger = AddTextComponentSubstringPlayerName
-- What GTA V says in the corner: help for as long as a script repeats it, or
-- for a while, and notifications. SARE's own text box and notes show them.
do
  local names = {
    CONTEXT = 51, CONTEXT_SECONDARY = 52, PICKUP = 38, TALK = 46, DETONATE = 47, ENTER = 23, VEH_EXIT = 75, JUMP = 22,
    SPRINT = 21, DUCK = 36, COVER = 44, RELOAD = 45, ATTACK = 24, AIM = 25, VEH_HORN = 86, VEH_HEADLIGHT = 74,
    VEH_DUCK = 73, PHONE = 27, INTERACTION_MENU = 244, MP_TEXT_CHAT_TEAM = 246, FRONTEND_ACCEPT = 201,
    FRONTEND_RDOWN = 191, FRONTEND_CANCEL = 202, CELLPHONE_UP = 172, CELLPHONE_DOWN = 173, CELLPHONE_LEFT = 174,
    CELLPHONE_RIGHT = 175, CELLPHONE_SELECT = 176, CELLPHONE_CANCEL = 177,
  }
  local function plain_text(text)
    text = text:gsub('~INPUT_([%w_]+)~', function(name)
      local key = native.control_key(names[name] or #name == 8 and tonumber(name, 16) or -1)
      return '[' .. (key or name) .. ']'
    end)
    return (text:gsub('~n~', '\n'):gsub('~[%w_]+~', ''))
  end
  local function said()
    local text = table.concat(parts)
    parts = {}
    return plain_text(text)
  end
  local shown, till = nil, 0
  local function help(text, ms)
    till = GetGameTimer() + ms
    if text == shown then return end
    local watched = shown ~= nil
    shown = text
    UI.showTextUI(text)
    if watched then return end
    CreateThread(function()
      while GetGameTimer() < till do Wait(0) end
      shown = nil
      UI.hideTextUI()
    end)
  end
  BeginTextCommandDisplayHelp = BeginTextCommandDisplayText
  SetTextComponentFormat = BeginTextCommandDisplayText
  -- Without a time it is for this frame, so a script that repeats it keeps it.
  function EndTextCommandDisplayHelp(_shape, loop, _beep, ms)
    ms = whole(ms)
    help(said(), on(loop) and 3600000 or ms > 0 and ms or 250)
  end
  DisplayHelpTextFromStringLabel = EndTextCommandDisplayHelp
  function DisplayHelpTextThisFrame(entry)
    BeginTextCommandDisplayText(entry)
    help(said(), 250)
  end
  BeginTextCommandThefeedPost = BeginTextCommandDisplayText
  SetNotificationTextEntry = BeginTextCommandDisplayText
  local title
  function EndTextCommandThefeedPostMessagetext(_dict, _name, _flash, _icon, sender, subject)
    title = plain_text(tostring(sender or '') .. (subject and subject ~= '' and ': ' .. tostring(subject) or ''))
    return 0
  end
  SetNotificationMessage = EndTextCommandThefeedPostMessagetext
  function EndTextCommandThefeedPostTicker()
    local text = said()
    UI.notify({ title = title, description = text })
    title = nil
    return 0
  end
  DrawNotification = EndTextCommandThefeedPostTicker
end
function World3dToScreen2d(...)
  local x, y, z = xyz(...)
  return native.project(x, y, z)
end
GetScreenCoordFromWorldCoord = World3dToScreen2d
-- The player's mark on the map is a blip with a handle of its own (GTA's
-- sprite 8). A map has no heights: it is as high as the player.
do
  local mark = -8
  local exists, coords = DoesBlipExist, GetBlipCoords
  function SetNewWaypoint(x, y) native.set_waypoint({ real(x), real(y) }) end
  function SetWaypointOff() native.set_waypoint() end
  DeleteWaypoint = SetWaypointOff
  function IsWaypointActive() return native.waypoint() ~= nil end
  function GetFirstBlipInfoId(sprite) return sprite == 8 and IsWaypointActive() and mark or 0 end
  function GetNextBlipInfoId() return 0 end
  function DoesBlipExist(blip) return blip == mark and IsWaypointActive() or exists(blip) end
  function GetBlipCoords(blip)
    local at = blip == mark and native.waypoint()
    return at and vector3(at[1], at[2], GetEntityCoords(PlayerPedId()).z) or coords(blip)
  end
  GetBlipInfoIdCoord = GetBlipCoords
end
function SetDrawOrigin(...) local x, y, z = xyz(...) origin = vector3(x, y, z) end
function ClearDrawOrigin() origin = nil end
-- GTA V's textures are not here. Its dots are, as the text they look like.
function DrawSprite(_dict, texture, x, y, _width, height, _turn, r, g, b, a)
  if not tostring(texture):find('dot') then return end
  style.scale, style.color, style.centred = real(height) * 30, rgba(r, g, b, a), true
  parts = { '•' }
  EndTextCommandDisplayText(real(x), real(y) - real(height) * 0.75)
end
function SetCursorLocation(x, y) native.cursor({ real(x), real(y) }) end

-- Cameras. Rotations are GTA's: a yaw of 0 looks north and grows to the west.
local cams, next_cam, shown, ease = {}, 0, false, 0
function GetGameplayCamCoord() local x, y, z = native.camera() return vector3(x, y, z) end
function GetGameplayCamRot() local _, _, _, pitch, roll, yaw = native.camera() return vector3(pitch, roll, yaw) end
function GetGameplayCamFov() return (select(7, native.camera())) end
GetFinalRenderedCamCoord, GetFinalRenderedCamRot, GetFinalRenderedCamFov =
  GetGameplayCamCoord, GetGameplayCamRot, GetGameplayCamFov
local function look(from, to)
  local x, y, z = to.x - from.x, to.y - from.y, to.z - from.z
  return vector3(math.deg(math.atan(z, math.sqrt(x * x + y * y))), 0.0, math.deg(math.atan(-x, y)))
end
local function place(cam)
  local at, turn = cam.at, cam.turn
  if cam.on and DoesEntityExist(cam.on) then
    at = cam.relative and GetOffsetFromEntityInWorldCoords(cam.on, cam.offset) or GetEntityCoords(cam.on) + cam.offset
  end
  local target = cam.target
  if cam.follow and DoesEntityExist(cam.follow) then target = GetEntityCoords(cam.follow) + cam.aim end
  if target then turn = look(at, target) end
  return at, turn
end
local function active()
  local newest
  for id, cam in pairs(cams) do
    if cam.active and (not newest or cam.active > newest.active) then newest = cam end
  end
  return newest
end
-- After the scripts of a frame have run.
local tick = __sare_tick
function __sare_tick(time)
  tick(time)
  local cam = shown and active()
  if not cam then
    if shown == 'drawn' then native.leave_camera(ease) shown = true end
    return
  end
  local at, turn = place(cam)
  shown = 'drawn'
  local fov = cam.fov
  if cam.from then
    local part = math.min(1.0, (time - cam.since) / cam.lasts)
    local from_at, from_turn = place(cam.from)
    local smooth = part * part * (3.0 - 2.0 * part)
    local yaw = (turn.z - from_turn.z + 180.0) % 360.0 - 180.0
    at = from_at + (at - from_at) * smooth
    turn = vector3(from_turn.x + (turn.x - from_turn.x) * smooth, from_turn.y + (turn.y - from_turn.y) * smooth, from_turn.z + yaw * smooth)
    fov = cam.from.fov + (fov - cam.from.fov) * smooth
    if part >= 1.0 then cam.from = nil end
  end
  native.show_camera({ at.x, at.y, at.z }, { turn.x, turn.y, turn.z }, fov, ease)
end
local order = 0
function CreateCam(_name, start)
  next_cam = next_cam + 1
  cams[next_cam] = { at = vector3(0.0, 0.0, 0.0), turn = vector3(0.0, 0.0, 0.0), fov = 50.0 }
  if on(start) then SetCamActive(next_cam, true) end
  return next_cam
end
function CreateCamera(_hash, start) return CreateCam('', start) end
function CreateCamWithParams(_name, ...)
  local x, y, z, a, b, c, d, e = xyz(...)
  local pitch, roll, yaw, fov, start = xyz(a, b, c, d, e)
  local id = CreateCam('', start)
  cams[id].at, cams[id].turn, cams[id].fov = vector3(x, y, z), vector3(pitch, roll, yaw), real(fov or 50.0)
  return id
end
function CreateCameraWithParams(_hash, ...) return CreateCamWithParams('', ...) end
function DoesCamExist(id) return cams[id] ~= nil end
function DestroyCam(id) cams[id] = nil end
function DestroyAllCams() cams = {} end
function SetCamActive(id, start)
  local cam = cams[id]
  if not cam then return end
  order = order + 1
  cam.active = on(start) and order or nil
end
function IsCamActive(id) return cams[id] ~= nil and cams[id].active ~= nil end
function IsCamRendering(id) return shown ~= false and cams[id] ~= nil and active() == cams[id] end
function GetRenderingCam()
  local cam = shown and active()
  for id, other in pairs(cams) do if cam and other == cam then return id end end
  return -1
end
function RenderScriptCams(render, easing, ms)
  ease = on(easing) and whole(ms) or 0
  if on(render) then
    shown = shown or true
  elseif shown then
    if shown == 'drawn' then native.leave_camera(ease) end
    shown = false
  end
end
local function with(id, change) if cams[id] then return change(cams[id]) end end
function SetCamCoord(id, ...)
  local x, y, z = xyz(...)
  with(id, function(cam) cam.at, cam.on = vector3(x, y, z), nil end)
end
function SetCamRot(id, ...)
  local x, y, z = xyz(...)
  with(id, function(cam) cam.turn, cam.target, cam.follow = vector3(x, y, z), nil, nil end)
end
function SetCamParams(id, ...)
  local x, y, z, a, b, c, d = xyz(...)
  local pitch, roll, yaw, fov = xyz(a, b, c, d)
  SetCamCoord(id, x, y, z)
  SetCamRot(id, pitch, roll, yaw)
  SetCamFov(id, fov or 50.0)
end
function SetCamFov(id, fov) with(id, function(cam) cam.fov = real(fov) end) end
function GetCamCoord(id) return with(id, function(cam) return (place(cam)) end) or vector3(0.0, 0.0, 0.0) end
function GetCamRot(id) return with(id, function(cam) return (select(2, place(cam))) end) or vector3(0.0, 0.0, 0.0) end
-- To the right, ahead and up, and where it is.
function GetCamMatrix(id)
  local turn = GetCamRot(id)
  local pitch, roll, yaw = math.rad(turn.x), math.rad(turn.y), math.rad(turn.z)
  local sp, cp, sr, cr, sy, cy = math.sin(pitch), math.cos(pitch), math.sin(roll), math.cos(roll), math.sin(yaw), math.cos(yaw)
  return vector3(cy * cr - sy * sp * sr, sy * cr + cy * sp * sr, -cp * sr), vector3(-sy * cp, cy * cp, sp),
    vector3(cy * sr + sy * sp * cr, sy * sr - cy * sp * cr, cp * cr), GetCamCoord(id)
end
function GetCamFov(id) return with(id, function(cam) return cam.fov end) or 0.0 end
function PointCamAtCoord(id, ...)
  local x, y, z = xyz(...)
  with(id, function(cam) cam.target, cam.follow = vector3(x, y, z), nil end)
end
function PointCamAtEntity(id, entity, ...)
  local x, y, z = xyz(...)
  with(id, function(cam) cam.follow, cam.aim, cam.target = entity, vector3(x, y, z), nil end)
end
function StopCamPointing(id) with(id, function(cam) cam.target, cam.follow = nil, nil end) end
function AttachCamToEntity(id, entity, x, y, z, relative)
  with(id, function(cam) cam.on, cam.offset, cam.relative = entity, vector3(real(x), real(y), real(z)), on(relative) end)
end
function AttachCamToPedBone(id, ped, _bone, x, y, z, relative) AttachCamToEntity(id, ped, x, y, z, relative) end
function DetachCam(id) with(id, function(cam) cam.at, cam.turn = place(cam) cam.on = nil end) end
function SetCamActiveWithInterp(id, from, ms)
  if not cams[id] then return end
  cams[id].from, cams[id].since, cams[id].lasts = cams[from], GetGameTimer(), math.max(1, whole(ms))
  SetCamActive(id, true)
end
function IsCamInterpolating(id) return cams[id] ~= nil and cams[id].from ~= nil end

-- Details of GTA V that make no difference here.
local function nothing() end
for _, name in ipairs({
  'SetEntityAsMissionEntity', 'SetEntityAsNoLongerNeeded', 'SetVehicleAsNoLongerNeeded', 'SetPedAsNoLongerNeeded',
  'SetObjectAsNoLongerNeeded', 'SetModelAsNoLongerNeeded', 'SetBlockingOfNonTemporaryEvents',
  'SetPedCanRagdoll', 'SetPedFleeAttributes', 'SetPedCombatAttributes', 'SetNetworkIdCanMigrate',
  'SetNetworkIdExistsOnAllMachines', 'NetworkRegisterEntityAsNetworked', 'SetVehicleHasBeenOwnedByPlayer',
  'SetVehicleNeedsToBeHotwired', 'SetVehicleKeepEngineOnWhenAbandoned', 'SetVehicleOnGroundProperly',
  'SetVehicleDeformationFixed', 'SetVehicleDoorsLockedForAllPlayers', 'SetVehicleIsStolen', 'SetVehRadioStation', 'SetVehicleRadioEnabled', 'RemoveAnimDict', 'RemoveAnimSet',
  'SetTextFont', 'SetTextProportional', 'SetTextEdge', 'SetTextWrap', 'HideHudComponentThisFrame',
  'HideHelpTextThisFrame', 'SetFocusEntity', 'ClearFocus', 'SetFocusPosAndVel', 'ReleaseSoundId',
  'ReleaseNamedScriptAudioBank', 'SetEveryoneIgnorePlayer', 'SetCamUseShallowDofMode', 'SetCamNearDof',
  'ResetPedLastVehicle', 'SetBlipRouteColour', 'PlaceObjectOnGroundProperly', 'TaskVehicleTempAction', 'SetCamFarDof', 'SetCamDofStrength', 'SetUseHiDof', 'ShutdownLoadingScreen', 'ShutdownLoadingScreenNui',
  'SetBlipDisplay', 'SetBlipScale', 'SetBlipCategory', 'DisablePlayerVehicleRewards', 'HudWeaponWheelIgnoreSelection',
  'SetWeaponsNoAutoreload', 'SetWeaponsNoAutoswap', 'SetPedUsingActionMode', 'SetPedPreloadPropData',
  'SetCinematicModeActive', 'SetPlayerMaxArmour', 'TriggerScreenblurFadeIn', 'TriggerScreenblurFadeOut',
  'SetBigmapActive', 'AddReplaceTexture', 'RemoveReplaceTexture',
  'SetPlayerHealthRechargeMultiplier', 'SetPlayerHealthRechargeLimit', 'ClearPedBloodDamage', 'SetFlash',
  'SetPedMovementClipset', 'ResetPedMovementClipset', 'SetPedMoveRateOverride', 'PulseBlip',
  'PushScaleformMovieFunction', 'BeginScaleformMovieMethod', 'PopScaleformMovieFunctionVoid', 'EndScaleformMovieMethod',
  'PushScaleformMovieFunctionParameterInt', 'PushScaleformMovieFunctionParameterFloat',
  'PushScaleformMovieFunctionParameterBool', 'PushScaleformMovieFunctionParameterString',
  'ScaleformMovieMethodAddParamInt', 'ScaleformMovieMethodAddParamFloat', 'ScaleformMovieMethodAddParamBool',
  'ScaleformMovieMethodAddParamPlayerNameString', 'ScaleformMovieMethodAddParamTextureNameString',
  'BeginTextCommandScaleformString', 'EndTextCommandScaleformString', 'AddTextComponentScaleform',
  'SetScaleformMovieAsNoLongerNeeded', 'SetFocusArea', 'SetBlipRotation', 'ShowHeadingIndicatorOnBlip',
  'SetVehicleSearchlight', 'ResetEntityAlpha', 'SetEntityCanBeDamaged', 'SetVehicleIsWanted', 'ShowNumberOnBlip',
  'HideNumberOnBlip', 'SetMpGamerTagAlpha', 'SetMpGamerTagHealthBarColour', 'SetPedRandomComponentVariation',
  'SetBlipAlpha', 'DisableScreenblurFade', 'SetPedCurrentWeaponVisible', 'RemoveAllPedWeapons', 'SetPedInfiniteAmmo',
  'SetMouseCursorActiveThisFrame', 'SetMouseCursorSprite', 'SetCamViewModeForContext',
  'SetFollowPedCamViewMode', 'SetFollowVehicleCamViewMode', 'SetBlipHiddenOnLegend', 'SetPedKeepTask',
  'SetPedCanBeDraggedOut', 'SetPedStayInVehicleWhenJacked', 'SetDriverAbility', 'SetDriverAggressiveness',
  'SetPedCanArmIk', 'SetIkTarget', 'DrawLightWithRange',
}) do _G[name] = nothing end
-- What a player would miss: it does nothing, and F8 says so once.
local function missing(name, answer)
  _G[name] = function()
    if native.first_use(name) then print(('%s does nothing in SARE yet'):format(name)) end
    return answer
  end
end
for _, name in ipairs({
  'PlaySound', 'PlaySoundFrontend', 'PlaySoundFromCoord', 'PlaySoundFromEntity', 'StopSound',
  'AttachEntityToEntity', 'DetachEntity', 'SetEntityCollision',
  'SetEntityVisible', 'SetEntityAlpha', 'TaskStartScenarioInPlace',
  'SetTimecycleModifier', 'SetTimecycleModifierStrength', 'ClearTimecycleModifier',
  'UseParticleFxAsset', 'StopParticleFxLooped', 'SetEntityDrawOutline', 'SetEntityDrawOutlineColor',
  'DrawScaleformMovie', 'DrawScaleformMovieFullscreen', 'DrawScaleformMovie_3d', 'SetNightvision', 'SetSeethrough',
  'PlayEntityAnim', 'TaskRappelFromHeli', 'SetVehicleTyreBurst', 'SmashVehicleWindow',
  'PlayPain', 'SetEntityLocallyInvisible', 'SetVehicleCustomSecondaryColour', 'SetVehicleAlarm', 'SetVehicleAlarmTimeLeft', 'TaskReactAndFleePed', 'TaskSmartFleePed',
  'TaskGoStraightToCoord', 'TaskTurnPedToFaceEntity', 'TaskTurnPedToFaceCoord',
  'ShakeGameplayCam', 'StopGameplayCamShaking', 'AnimpostfxPlay', 'AnimpostfxStop', 'SetPlayerModel',
}) do missing(name) end
for _, name in ipairs({
  'SetVehicleDoorOpen', 'SetVehicleDoorShut', 'SetVehicleDoorBroken', 'SetVehicleUndriveable', 'SetVehicleLivery',
  'SetVehicleHandbrake', 'SetVehicleSteeringScale', 'WashDecalsFromVehicle',
  'SetVehicleExtra', 'SetVehicleLights', 'DeleteEntity', 'DeleteVehicle',
  'SetVehicleExtraColours', 'SetVehicleInteriorColor', 'SetVehicleInteriorColour', 'SetVehicleDashboardColour',
  'SetVehicleNeonLightEnabled', 'SetVehicleNeonLightsColour', 'SetVehicleNumberPlateTextIndex', 'SetVehicleWheelType',
  'SetVehicleTyreSmokeColor', 'SetVehicleWindowTint', 'SetVehicleXenonLightsColor', 'SetVehicleXenonLightsColour',
}) do missing(name) end
function GetVehicleExtraColours() return 0, 0 end
function GetVehicleNeonLightsColour() return 255, 255, 255 end
GetVehicleTyreSmokeColor = GetVehicleNeonLightsColour
function IsVehicleNeonLightEnabled() return false end
function GetVehicleLivery() return -1 end
function GetVehicleWindowTint() return -1 end
function GetNumberOfVehicleDoors() return 6 end
for _, name in ipairs({
  'GetVehicleInteriorColor', 'GetVehicleInteriorColour', 'GetVehicleDashboardColour', 'GetVehicleLiveryCount',
  'GetVehicleModVariation', 'GetVehicleNumberPlateTextIndex', 'GetVehicleWheelType', 'GetVehicleXenonLightsColor',
  'GetVehicleXenonLightsColour',
}) do _G[name] = function() return 0 end end
missing('GetEntityAttachedTo', 0)
-- Scripts can not put a weapon in the player's hands yet: everyone is unarmed.
local unarmed = GetHashKey('WEAPON_UNARMED')
function GetSelectedPedWeapon() return unarmed end
function GetCurrentPedWeapon() return false, unarmed end
function GetCurrentPedVehicleWeapon() return false, 0 end
function HasPedGotWeapon(_ped, weapon) return weapon == unarmed end
function GetAmmoInClip() return false, 0 end
function GetMaxAmmo() return false, 0 end
function IsPedWeaponReadyToShoot() return false end
for _, name in ipairs({
  'GetWeapontypeGroup', 'GetAmmoInPedWeapon', 'GetMaxAmmoInClip', 'GetWeaponDamageType', 'GetWeaponTimeBetweenShots',
  'GetPedDrawableVariation', 'GetPedTextureVariation', 'GetPedPropTextureIndex',
}) do _G[name] = function() return 0 end end
function GetPedPropIndex() return -1 end
function GetPedParachuteState() return -1 end
for _, name in ipairs({
  'GiveWeaponToPed', 'RemoveWeaponFromPed', 'SetCurrentPedWeapon', 'GiveWeaponComponentToPed',
  'RemoveWeaponComponentFromPed', 'SetPedWeaponTintIndex', 'SetPedAmmo', 'AddAmmoToPed', 'SetAmmoInClip',
  'RefillAmmoInstantly', 'TaskSwapWeapon', 'TaskReloadWeapon', 'MakePedReload', 'SetPedGadget',
  'SetPlayerParachuteTintIndex', 'SetPedComponentVariation', 'SetPedPropIndex',
  'ClearPedProp',
}) do missing(name) end
-- What the player's character never does here.
for _, name in ipairs({
  'DoesWeaponTakeWeaponComponent', 'HasPedGotWeaponComponent', 'IsCinematicCamRendering',
  'IsPedInAnyHeli', 'IsPedInAnyPlane', 'IsPedInAnyBoat', 'IsPedInAnyTrain', 'IsPedInFlyingVehicle', 'IsPedOnAnyBike',
  'IsPedComponentVariationValid', 'IsPedCuffed', 'IsPedFalling', 'IsPedPerformingMeleeAction', 'IsPedPlantingBomb',
  'IsPedReloading', 'IsPedShooting', 'IsPedUsingActionMode', 'IsPlayerFreeAiming',
  'IsScreenblurFadeRunning', 'DoesExtraExist', 'IsVehicleExtraTurnedOn', 'IsVehicleTyreBurst',
  'GetPlayerInvincible', 'IsPedClimbing', 'IsPedInParachuteFreeFall', 'IsRadarHidden', 'GetUsingnightvision',
  'GetUsingseethrough', 'IsThisModelABicycle', 'IsThisModelABike', 'IsThisModelABoat', 'IsThisModelAHeli',
  'IsThisModelAPlane',
}) do _G[name] = function() return false end end
-- What SARE's cars do not tell.
for _, name in ipairs({
  'GetVehicleClutch', 'GetVehicleCurrentRpm', 'GetVehicleEngineTemperature', 'GetVehicleEstimatedMaxSpeed',
  'GetVehicleOilLevel', 'GetVehicleSteeringAngle',
}) do _G[name] = function() return 0.0 end end
function GetVehicleCurrentGear() return 1 end
function IsEntityVisible(entity) return DoesEntityExist(entity) end
-- Scaleform is GTA V's: scripts that wait for one go on, and nothing is drawn.
function RequestScaleformMovie() return 1 end
RequestScaleformMovieInstance = RequestScaleformMovie
function HasScaleformMovieLoaded() return true end
-- The mouse (1 to the right, 2 down) turns the view by ten times this in
-- degrees, with the player's own sensitivity already in it.
function GetDisabledControlNormal(group, control)
  if control == 1 or control == 2 then return native.look()[control] / 10.0 end
  return IsDisabledControlPressed(group, control) and 1.0 or 0.0
end
GetControlNormal = GetDisabledControlNormal
function GetEntityHeightAboveGround(entity) return 0.0 end
-- 14 is the mouse sensitivity, 15 says that the view is not turned around.
function GetProfileSetting(id) return id == 14 and 5 or 0 end
local blip_at, blip_to = AddBlipForCoord, SetBlipCoords
function AddBlipForCoord(...) return blip_at(xyz(...)) end
-- A circle on the map.
function AddBlipForRadius(...)
  local x, y, z, radius = xyz(...)
  return blip_at(x, y, z, real(radius))
end
function SetBlipCoords(blip, ...) return blip_to(blip, xyz(...)) end
local sprites, sprite_to = {}, SetBlipSprite
function SetBlipSprite(blip, sprite)
  sprites[blip] = sprite
  sprite_to(blip, sprite)
end
function GetBlipSprite(blip) return sprites[blip] or 1 end
-- A blip that follows somebody or something until it is removed.
local blip_of = {}
function AddBlipForEntity(entity)
  if not DoesEntityExist(entity) then return 0 end
  local blip = AddBlipForCoord(GetEntityCoords(entity))
  blip_of[entity] = blip
  CreateThread(function()
    while blip_of[entity] == blip and DoesBlipExist(blip) and DoesEntityExist(entity) do
      SetBlipCoords(blip, GetEntityCoords(entity))
      Wait(250)
    end
    if blip_of[entity] == blip then blip_of[entity] = nil end
    RemoveBlip(blip)
  end)
  return blip
end
function GetBlipFromEntity(entity)
  local blip = blip_of[entity]
  return blip and DoesBlipExist(blip) and blip or 0
end
function IsModelValid() return true end
function IsModelInCdimage() return true end
function RequestModel() end
function HasModelLoaded() return true end
function IsVehicleDriveable(vehicle) return DoesEntityExist(vehicle) and GetVehicleEngineHealth(vehicle) > 0.0 end
function GetFollowPedCamViewMode() return 1 end
GetFollowVehicleCamViewMode = GetFollowPedCamViewMode
function NetworkGetPlayerIndexFromPed(ped)
  for _, player in ipairs(GetActivePlayers()) do
    if GetPlayerPed(player) == ped then return player end
  end
  return -1
end
-- Water. Nobody runs out of breath or strength.
function IsPedSwimming(ped) return me(ped) and native.swimming() end
IsEntityInWater = IsPedSwimming
function IsPedSwimmingUnderWater() return false end
function GetPlayerUnderwaterTimeRemaining() return 10.0 end
function GetPlayerSprintStaminaRemaining() return 0.0 end
function GetPlayerStamina() return 100.0 end
function RestorePlayerStamina() end
function SetRunSprintMultiplierForPlayer(_player, times) native.run_speed(real(times)) end

-- Street names. A world has none of its own: a script gives them with SARE's
-- SetStreetNames({ { 'Main Street', { x1, y1, x2, y2, ... } }, ... }), the middle of
-- each street corner by corner.
do
  local names = {}
  local function known(name)
    if not name then return 0 end
    local hash = GetHashKey(name)
    names[hash] = name
    return hash
  end
  function SetStreetNames(streets)
    local called, corners = {}, {}
    for i, street in ipairs(streets) do called[i], corners[i] = street[1], street[2] end
    native.set_streets(called, corners)
  end
  function GetStreetNameAtCoord(...)
    local x, y = xyz(...)
    local street, crossing = native.streets_at(x, y)
    return known(street), known(crossing)
  end
  function GetStreetNameFromHashKey(hash) return names[hash] or '' end
end

-- Small values that this resource keeps on the player's computer, for this server.
do
  local function real_or_error(value) return assert(tonumber(value), 'expected a number') + 0.0 end
  function SetResourceKvp(key, value) native.kvp_set(key, tostring(value)) end
  function SetResourceKvpInt(key, value) native.kvp_set(key, nil, real_or_error(whole(value))) end
  function SetResourceKvpFloat(key, value) native.kvp_set(key, nil, real_or_error(value)) end
  function GetResourceKvpString(key) return (native.kvp_get(key)) end
  function GetResourceKvpInt(key) return whole((select(2, native.kvp_get(key)))) end
  function GetResourceKvpFloat(key) return real((select(2, native.kvp_get(key)))) end
  function DeleteResourceKvp(key) native.kvp_delete(key) end
  SetResourceKvpNoSync, SetResourceKvpIntNoSync, SetResourceKvpFloatNoSync, DeleteResourceKvpNoSync =
    SetResourceKvp, SetResourceKvpInt, SetResourceKvpFloat, DeleteResourceKvp
  function FlushResourceKvp() end
  StartFindKvp, FindKvp, EndFindKvp = native.kvp_start, native.kvp_find, native.kvp_end
end
-- As FiveM writes it: `t_E`.
function GetControlInstructionalButton(_group, control) return 't_' .. (native.control_key(whole(control)) or '') end
-- FiveM's names for natives without one: rewards for vehicle weapons.
N_0x762db2d380b48d04, N_0xf92099527db8e2a7 = nothing, nothing
-- Every vehicle has two front doors, two back doors, a bonnet and a boot.
function IsVehicleDoorDamaged() return false end
function GetIsDoorValid(_vehicle, door) return whole(door) >= 0 and whole(door) <= 5 end
-- The doors of SARE's vehicles do not move, so none is ever in the way.
function GetVehicleDoorAngleRatio() return 1.0 end
missing('GetClosestObjectOfType', 0)
function GetSoundId() return 0 end

-- Animations of GTA V are not in SARE. Scripts that wait for one see it play
-- for as long as they asked, or until they stop it.
-- One where the person lies down shows them lying on the ground.
local playing
local lying = {
  ['dead'] = true, ['combat@damage@writhe'] = 'writhe_loop', ['anim@gangops@morgue@table@'] = true,
  ['misslamar1dead_body'] = true, ['missarmenian2'] = true, ['mini@cpr@char_b@cpr_def'] = true,
  ['timetable@tracy@sleep@'] = true, ['amb@world_human_sunbathe@male@back@base'] = true,
}
missing('TaskPlayAnim')
local no_animation = TaskPlayAnim
function RequestAnimDict() end
function RequestStreamedTextureDict() end
function GetNorthRadarBlip() return 0 end
function HasStreamedTextureDictLoaded() return true end
function SetStreamedTextureDictAsNoLongerNeeded() end
function HasAnimDictLoaded() return true end
function DoesAnimDictExist() return true end
function GetAnimDuration() return 1.0 end
function TaskPlayAnim(ped, dict, name, _in, _out, ms, flags)
  local lies = lying[dict] == true or lying[dict] == name
  if not lies then no_animation() end
  if not me(ped) then return end
  local lasts = whole(ms)
  local loops = whole(flags) % 2 == 1
  playing = { dict = dict, name = name, till = lasts > 0 and GetGameTimer() + lasts or not loops and GetGameTimer() + 1000 }
  native.lie(lies and (lasts > 0 and lasts or math.maxinteger) or nil)
end
function TaskPlayAnimAdvanced(ped, dict, name, _x, _y, _z, _rx, _ry, _rz, blend_in, blend_out, ms, flags)
  TaskPlayAnim(ped, dict, name, blend_in, blend_out, ms, flags)
end
function IsEntityPlayingAnim(ped, dict, name)
  if playing and playing.till and GetGameTimer() > playing.till then playing = nil end
  return playing ~= nil and me(ped) and playing.dict == dict and playing.name == name
end
local function stop_playing()
  playing = nil
  native.lie(nil)
end
function StopAnimTask(ped, dict, name) if IsEntityPlayingAnim(ped, dict, name) then stop_playing() end end
StopEntityAnim = function(ped, name, dict) StopAnimTask(ped, dict, name) end
function ClearPedTasks(ped) if me(ped) then stop_playing() end end
ClearPedTasksImmediately, ClearPedSecondaryTask = ClearPedTasks, ClearPedTasks
-- Falling over: on the ground for so long.
do
  local up_at = 0
  function SetPedToRagdoll(ped, ms)
    if not me(ped) or IsPedInAnyVehicle(ped, false) then return false end
    up_at = GetGameTimer() + whole(ms)
    native.lie(whole(ms))
    return true
  end
  SetPedToRagdollWithFall = SetPedToRagdoll
  function IsPedRagdoll(ped) return me(ped) and GetGameTimer() < up_at end
end
-- Without a seat belt a crash throws the player out of the car, once a script
-- has said how fast (m/s) that takes and the server has the convar on.
do
  local least, hurts
  local allowed = true
  local function watch()
    local car, health, fast, fast_at = 0, 0, 0.0, 0
    while true do
      local ped = PlayerPedId()
      local now, vehicle = GetGameTimer(), GetVehiclePedIsIn(ped, false)
      local left = vehicle ~= 0 and GetVehicleEngineHealth(vehicle) or 0
      local speed = vehicle ~= 0 and GetEntitySpeed(vehicle) or 0.0
      if vehicle ~= car then car, health, fast = vehicle, left, 0.0 end
      local crashed = left < health and speed < fast / 2
      health = left
      if crashed and fast >= least and allowed and GetConvar('game_enableFlyThroughWindscreen', 'false') == 'true' then
        TaskLeaveVehicle(ped)
        while GetVehiclePedIsIn(ped, false) == vehicle and GetGameTimer() < now + 3000 do Wait(0) end
        SetPedToRagdoll(ped, 4000)
        ApplyDamageToPed(ped, math.max(hurts, fast * 1.5))
        fast = 0.0
      elseif speed >= fast or now > fast_at + 1000 then
        fast, fast_at = speed, now
      end
      Wait(vehicle == 0 and 500 or 50)
    end
  end
  function SetFlyThroughWindscreenParams(speed, _, _, damage)
    if not least then CreateThread(watch) end
    least, hurts = real(speed), real(damage or 0.0)
  end
  function SetPedConfigFlag(ped, flag, yes)
    if me(ped) and flag == 32 then allowed = on(yes) end
  end
end
-- People run unless they sprint or stand still.
local function moves(ped)
  if not me(ped) or IsPedInAnyVehicle(ped, false) then return false end
  for control = 32, 35 do
    if IsControlPressed(0, control) then return true end
  end
  return false
end
function IsPedSprinting(ped) return moves(ped) and IsControlPressed(0, 21) end
function IsPedRunning(ped) return moves(ped) and not IsControlPressed(0, 21) end
function IsPedWalking() return false end
