-- FiveM's natives for the peds, cars and props a script makes in this game only, on
-- the functions of locals.rs. Handles below zero are theirs; every other
-- entity goes to the functions there were before. Loaded after game.lua, in
-- the same chunk.
do
  local function point(...)
    local x, y, z = xyz(...)
    return { x, y, z }
  end
  local function hash(model) return type(model) == 'string' and GetHashKey(model) or whole(model) end
  function CreatePed(_type, model, ...)
    local x, y, z, heading = xyz(...)
    return native.local_new(1, hash(model), { x, y, z }, real(heading))
  end
  function CreateObject(model, ...)
    local x, y, z = xyz(...)
    return native.local_new(3, hash(model), { x, y, z }, 0.0)
  end
  CreateObjectNoOffset = CreateObject
  function CreateVehicle(model, ...)
    local x, y, z, heading, network = xyz(...)
    if on(network) then
      if native.first_use('network cars') then print('CreateVehicle in a client script makes cars that only this player sees; the server makes those for everybody') end
      return 0
    end
    return native.local_new(2, hash(model), { x, y, z }, real(heading))
  end

  local function own(entity)
    return type(entity) == 'number' and entity < -1 and native.local_about(entity) or nil
  end
  -- `name` for the entities here, and as before for all others.
  local function extend(name, fn)
    local others = _G[name]
    _G[name] = function(entity, ...)
      local about = own(entity)
      if about then return fn(entity, about, ...) end
      if others then return others(entity, ...) end
    end
  end
  local function answer(value) return function() return value end end
  local function place(about)
    local at, off = about.at, about.offset
    if about.on and DoesEntityExist(about.on) then
      return GetOffsetFromEntityInWorldCoords(about.on, off[1], off[2], off[3])
    end
    return vector3(at[1], at[2], at[3])
  end
  local function free(entity, at) native.local_free(entity, { at.x, at.y, at.z }) end

  extend('DoesEntityExist', answer(true))
  extend('GetEntityType', function(_, about) return about.kind end)
  extend('GetEntityModel', function(_, about) return about.model end)
  extend('GetEntityCoords', function(_, about) return place(about) end)
  extend('GetEntityHeading', function(_, about)
    return about.on and DoesEntityExist(about.on) and GetEntityHeading(about.on) or about.heading
  end)
  extend('GetEntitySpeed', answer(0.0))
  extend('GetEntityVelocity', function() return vector3(0.0, 0.0, 0.0) end)
  local function put(entity, about, ...)
    if about.on then free(entity, place(about)) end
    native.local_put(entity, point(...))
  end
  extend('SetEntityCoords', put)
  extend('SetEntityCoordsNoOffset', put)
  extend('SetEntityHeading', function(entity, _, heading) native.local_turn(entity, real(heading)) end)
  extend('SetEntityVisible', function(entity, _, shown) native.local_show(entity, on(shown)) end)
  extend('SetEntityAlpha', function(entity, _, alpha) native.local_show(entity, whole(alpha) > 0) end)
  for _, name in ipairs({ 'FreezeEntityPosition', 'SetEntityInvincible', 'SetEntityCollision', 'TaskStartScenarioInPlace' }) do
    extend(name, function() end)
  end

  extend('PlaceObjectOnGroundProperly', function(entity) native.local_ground(entity) end)
  extend('SetVehicleCustomPrimaryColour', function(entity, _, r, g, b)
    native.vehicle_set(entity, 'color', { table.unpack(rgba(r, g, b, 255), 1, 3) })
  end)
  extend('ClearVehicleCustomPrimaryColour', function(entity) native.vehicle_set(entity, 'color') end)

  -- Hanging on something, and sitting in a car.
  -- The server's own hang for everyone, if this player drives one of them.
  local cannot_attach, cannot_detach = AttachEntityToEntity, DetachEntity
  local function shared(entity)
    entity = tonumber(entity) or 0
    return entity > 0 and not IsPedAPlayer(entity) and DoesEntityExist(entity)
  end
  function AttachEntityToEntity(entity, to, bone, ...)
    if shared(entity) and shared(to) then
      local x, y, z, _, _, turn = xyz(...)
      return native.attach_entity(entity, to, { x, y, z }, real(turn))
    end
    if me(entity) and IsPedAPlayer(to) and to ~= entity then
      local x, y, z = xyz(...)
      return native.carried(to, real(x), real(y), real(z))
    end
    return cannot_attach(entity, to, bone, ...)
  end
  function DetachEntity(entity)
    if shared(entity) then return native.attach_entity(entity) end
    if me(entity) then return native.carried(nil, 0.0, 0.0, 0.0) end
    return cannot_detach(entity)
  end
  function GetEntityAttachedTo(entity)
    if me(entity) then return native.carrier() end
    local hangs = shared(entity) and Entity(entity).state['sare:attached']
    return hangs and hangs.to or 0
  end
  extend('AttachEntityToEntity', function(entity, _, to, _bone, ...)
    native.local_hang(entity, to, point(...))
  end)
  extend('DetachEntity', function(entity, about) if about.on then free(entity, place(about)) end end)
  extend('GetEntityAttachedTo', function(_, about) return about.on or 0 end)
  function IsEntityAttached(entity) return GetEntityAttachedTo(entity) ~= 0 end
  function IsEntityAttachedToEntity(entity, to) return IsEntityAttached(entity) and GetEntityAttachedTo(entity) == to end
  local function sit(entity, _, vehicle, seat)
    if DoesEntityExist(vehicle) then native.local_hang(entity, vehicle, { 0.0, 0.0, 0.0 }, whole(seat or -1)) end
  end
  -- Nobody can drive a car that the server does not know.
  local board = TaskWarpPedIntoVehicle
  function TaskWarpPedIntoVehicle(ped, vehicle, seat)
    if not own(vehicle) then board(ped, vehicle, seat)
    elseif native.first_use('board local') then print('players can only sit in cars that the server made') end
  end
  SetPedIntoVehicle = TaskWarpPedIntoVehicle
  extend('TaskWarpPedIntoVehicle', sit)
  extend('SetPedIntoVehicle', sit)
  extend('TaskEnterVehicle', function(entity, about, vehicle, _ms, seat) sit(entity, about, vehicle, seat) end)
  -- Out on the right side of the car.
  local function leave(entity, about)
    if about.seat then free(entity, GetOffsetFromEntityInWorldCoords(about.on, 1.8, 0.0, 0.0)) end
  end
  extend('TaskLeaveVehicle', leave)
  extend('TaskLeaveAnyVehicle', leave)
  local function car(_, about) return about.seat and DoesEntityExist(about.on) and about.on or 0 end
  extend('GetVehiclePedIsIn', car)
  extend('IsPedInAnyVehicle', function(_, about) return car(_, about) ~= 0 end)
  local seated = GetPedInVehicleSeat
  function GetPedInVehicleSeat(vehicle, seat)
    local ped = seated(vehicle, seat)
    if ped ~= 0 then return ped end
    for _, entity in ipairs(native.local_all(1)) do
      local about = own(entity)
      if about.on == vehicle and about.seat == whole(seat or -1) then return entity end
    end
    return 0
  end

  extend('TaskGoStraightToCoord', function(entity, about, ...)
    local x, y, z, speed = xyz(...)
    if not about.on then native.local_go(entity, { x, y, z }, real(speed or 1)) end
  end)
  extend('TaskGoToCoordAnyMeans', function(entity, _, ...) TaskGoStraightToCoord(entity, ...) end)
  local function stop(entity) native.local_stop(entity) end
  extend('ClearPedTasks', stop)
  extend('ClearPedTasksImmediately', stop)
  extend('TaskStandStill', stop)

  local pool = GetGamePool
  function GetGamePool(name)
    local all, kind = pool(name), ({ CPed = 1, CVehicle = 2, CObject = 3 })[name]
    for _, entity in ipairs(kind and native.local_all(kind) or {}) do all[#all + 1] = entity end
    return all
  end
  -- The server deletes one of its own if this player drives or controls it.
  function DeleteEntity(entity)
    if own(entity) then native.local_delete(entity)
    elseif tonumber(entity) and entity > 0 then native.delete_entity(entity) end
  end
  DeleteVehicle, DeleteObject, DeletePed = DeleteEntity, DeleteEntity, DeleteEntity
end
