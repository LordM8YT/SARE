-- FiveM's natives for what peds wear, on the functions of clothes.rs. The
-- places and numbers are those of docs/content-packs.md. Loaded after
-- local_entities.lua, in the same chunk.
do
  local function who(ped) return (ped == nil or me(ped)) and 0 or whole(ped) end
  local function get(prop, which)
    return function(ped, place) return (select(which, native.worn(who(ped), prop, whole(place)))) end
  end
  GetPedDrawableVariation, GetPedTextureVariation = get(false, 1), get(false, 2)
  GetPedPropIndex, GetPedPropTextureIndex = get(true, 1), get(true, 2)
  function GetPedPaletteVariation() return 0 end
  function SetPedComponentVariation(ped, place, drawable, texture)
    native.wear(who(ped), false, math.max(0, whole(place)), whole(drawable), whole(texture))
  end
  function SetPedPropIndex(ped, place, drawable, texture)
    native.wear(who(ped), true, math.max(0, whole(place)), whole(drawable), whole(texture))
  end
  function ClearPedProp(ped, place) native.wear(who(ped), true, math.max(0, whole(place)), -1, 0) end
  function ClearAllPedProps(ped) for place = 0, 7 do ClearPedProp(ped, place) end end
  function SetPedDefaultComponentVariation(ped)
    for place = 0, 11 do SetPedComponentVariation(ped, place, 0, 0) end
  end
  function GetNumberOfPedDrawableVariations(ped, place) return native.closet(who(ped), false, whole(place)) end
  function GetNumberOfPedPropDrawableVariations(ped, place) return native.closet(who(ped), true, whole(place)) end
  function GetNumberOfPedTextureVariations(ped, place, drawable)
    return native.closet(who(ped), false, whole(place), math.max(0, whole(drawable)))
  end
  function GetNumberOfPedPropTextureVariations(ped, place, drawable)
    return native.closet(who(ped), true, whole(place), math.max(0, whole(drawable)))
  end
  function IsPedComponentVariationValid(ped, place, drawable, texture)
    return whole(texture) >= 0 and whole(texture) < GetNumberOfPedTextureVariations(ped, place, drawable)
  end
  function SetPedRandomComponentVariation(ped)
    for _, place in ipairs({ 4, 6, 11 }) do
      local drawable = math.random(0, math.max(1, GetNumberOfPedDrawableVariations(ped, place)) - 1)
      local textures = GetNumberOfPedTextureVariations(ped, place, drawable)
      SetPedComponentVariation(ped, place, drawable, math.random(0, math.max(1, textures) - 1))
    end
  end
  function SetPlayerModel(_player, model) native.become(0, type(model) == 'string' and GetHashKey(model) or whole(model)) end

  -- Hair and face.
  function SetPedHairColor(ped, color) native.hair_color(who(ped), whole(color)) end
  SetPedHairTint = SetPedHairColor
  function GetPedHairColor(ped) return (select(2, native.hair_colors(who(ped)))) end
  GetPedHairHighlightColor = GetPedHairColor
  function GetNumHairColors() return #native.hair_colors(0) end
  GetNumPedHairTints = GetNumHairColors
  function GetPedHairRgbColor(color)
    local rgb = native.hair_colors(0)[whole(color) + 1] or { 0, 0, 0 }
    return rgb[1], rgb[2], rgb[3]
  end
  GetPedHairTintColor = GetPedHairRgbColor
  -- Two parents make a face there; here the first one picks it.
  function SetPedHeadBlendData(ped, parent)
    local faces = math.max(1, GetNumberOfPedDrawableVariations(ped, 0))
    SetPedComponentVariation(ped, 0, whole(parent) % faces, 0)
  end
  UpdatePedHeadBlendData = SetPedHeadBlendData
  for _, name in ipairs({
    'SetPedFaceFeature', 'SetPedHeadOverlay', 'SetPedHeadOverlayColor', 'SetPedHeadOverlayTint', 'SetPedEyeColor',
    'SetPedDecoration', 'AddPedDecorationFromHashes', 'ClearPedDecorations', 'ClearPedFacialDecorations',
  }) do missing(name) end
  for _, name in ipairs({ 'GetPedFaceFeature', 'GetPedEyeColor', 'GetNumMakeupColors', 'GetNumHeadOverlayValues' }) do
    _G[name] = function() return 0 end
  end
  function GetPedHeadOverlayValue() return 255 end
end
