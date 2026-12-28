-- Peds and props a script makes in this game only. SARE cannot draw them yet:
-- they have a place, a model and what they hang on, so that the script around
-- them (menus, carrying a box) goes on, but nobody sees them. Their handles
-- are negative. Loaded after game.lua, in the same chunk.
do
  local made, last = {}, -1
  local function make(kind)
    return function(model, x, y, z, heading)
      if native.first_use('local entities') then
        print('peds and props made by a client script are not shown in SARE yet')
      end
      last = last - 1
      if type(model) == 'string' then model = GetHashKey(model) end
      made[last] = { kind = kind, model = model, at = vector3(x, y, z), heading = real(heading) }
      return last
    end
  end
  local ped, object = make(1), make(3)
  local function point(...)
    local x, y, z = xyz(...)
    return vector3(x, y, z)
  end
  function CreatePed(_type, model, ...) return ped(model, xyz(...)) end
  function CreateObject(model, ...)
    local x, y, z = xyz(...)
    return object(model, x, y, z)
  end
  CreateObjectNoOffset = CreateObject

  -- `name` for the entities here, and as before for all others.
  local function extend(name, fn)
    local others = _G[name]
    _G[name] = function(entity, ...)
      local own = made[entity]
      if own then return fn(own, ...) end
      if others then return others(entity, ...) end
    end
  end
  extend('DoesEntityExist', function() return true end)
  extend('GetEntityType', function(own) return own.kind end)
  extend('GetEntityModel', function(own) return own.model end)
  extend('GetEntityCoords', function(own)
    return own.on and GetOffsetFromEntityInWorldCoords(own.on, own.offset) or own.at
  end)
  extend('GetEntityHeading', function(own) return own.heading end)
  extend('GetEntitySpeed', function() return 0.0 end)
  extend('GetEntityVelocity', function() return vector3(0.0, 0.0, 0.0) end)
  local function put(own, ...) own.at = point(...) end
  extend('SetEntityCoords', put)
  extend('SetEntityCoordsNoOffset', put)
  extend('SetEntityHeading', function(own, heading) own.heading = real(heading) end)
  extend('FreezeEntityPosition', function() end)
  extend('SetEntityInvincible', function() end)
  extend('TaskStartScenarioInPlace', function() end)
  extend('AttachEntityToEntity', function(own, to, _bone, ...)
    own.on, own.offset = to, point(...)
  end)
  extend('DetachEntity', function(own)
    if own.on then own.at, own.on = GetEntityCoords(own.on), nil end
  end)
  extend('GetEntityAttachedTo', function(own) return own.on or 0 end)
  function IsEntityAttached(entity) return GetEntityAttachedTo(entity) ~= 0 end
  function IsEntityAttachedToEntity(entity, to) return IsEntityAttached(entity) and GetEntityAttachedTo(entity) == to end
  local delete = DeleteEntity
  function DeleteEntity(entity)
    if made[entity] then made[entity] = nil else delete(entity) end
  end
  DeleteObject, DeletePed = DeleteEntity, DeleteEntity
end
