-- Which map's places this server uses. locations.lua holds SARE RP Town,
-- locations-fjordvik.lua SARE RP Fjordvik and locations-meridian.lua SARE RP
-- Port Meridian; the server's `content_pack` convar picks
-- one, and the server tells each client which (clients can't read convars).
-- Another map adds RPMaps['<pack id>'] = { ... } in a file loaded before this.
RPMaps = RPMaps or {}
RPMaps['sare-rp-town'] = RPMaps['sare-rp-town'] or RPLocations
RPMapName = 'sare-rp-town'

-- Switch to the places of map `name`. Returns false for an unknown map.
function RPUseMap(name)
  local found = RPMaps[name]
  if not found then return false end
  RPLocations, RPMapName = found, name
  return true
end

if IsDuplicityVersion() then
  local pack = GetConvar('content_pack', 'sare-rp-town')
  if not RPUseMap(pack) then
    print(('sare_rp_core: no places for content pack %s; using sare-rp-town'):format(pack))
  end
end
