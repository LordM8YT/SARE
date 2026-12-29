-- FiveM's Mumble natives, on the functions of voice.rs. SARE has no Mumble
-- server: the game server passes voices on. Loaded after game.lua, in the
-- same chunk.
do
  local function id_of(player) return whole(GetPlayerServerId(player)) end
  local function id(value) return math.max(0, whole(value)) end

  function MumbleIsConnected() return native.voice_on() end
  MumbleIsActive = MumbleIsConnected
  function MumbleGetTalkerProximity() return native.voice_range() end
  NetworkGetTalkerProximity = MumbleGetTalkerProximity
  function MumbleSetTalkerProximity(metres) native.set_voice_range(real(metres)) end
  NetworkSetTalkerProximity, MumbleSetAudioInputDistance = MumbleSetTalkerProximity, MumbleSetTalkerProximity
  -- 1 or false, as FiveM answers: scripts compare with 1.
  function MumbleIsPlayerTalking(player) return native.voice_talking(id_of(player)) and 1 or false end
  NetworkIsPlayerTalking = MumbleIsPlayerTalking
  function MumbleSetActive(active) native.voice_silent(not on(active)) end
  NetworkSetVoiceActive = MumbleSetActive

  -- Channels, and lists of who hears the player.
  function MumbleGetVoiceChannelFromServerId(player) return native.voice_channel(id(player)) end
  function MumbleSetVoiceChannel(channel) native.set_voice_channel(id(channel)) end
  function MumbleClearVoiceChannel() native.set_voice_channel(0) end
  function MumbleDoesChannelExist() return native.voice_on() end
  function MumbleSetVoiceTarget(list) native.voice_slot(whole(list)) end
  function MumbleAddVoiceTargetChannel(list, channel) native.voice_add(whole(list), id(channel), nil) end
  function MumbleRemoveVoiceTargetChannel(list, channel) native.voice_drop(whole(list), id(channel), nil) end
  function MumbleAddVoiceTargetPlayerByServerId(list, player) native.voice_add(whole(list), nil, id(player)) end
  function MumbleRemoveVoiceTargetPlayerByServerId(list, player) native.voice_drop(whole(list), nil, id(player)) end
  function MumbleAddVoiceTargetPlayer(list, player) native.voice_add(whole(list), nil, id_of(player)) end
  function MumbleRemoveVoiceTargetPlayer(list, player) native.voice_drop(whole(list), nil, id_of(player)) end
  function MumbleClearVoiceTarget(list) native.voice_clear(whole(list), true, true) end
  function MumbleClearVoiceTargetChannels(list) native.voice_clear(whole(list), true, false) end
  function MumbleClearVoiceTargetPlayers(list) native.voice_clear(whole(list), false, true) end

  -- How loud another player is wherever they are; below 0: as near as they are.
  function MumbleSetVolumeOverrideByServerId(player, volume) native.voice_volume(id(player), real(volume)) end
  function MumbleSetVolumeOverride(player, volume) native.voice_volume(id_of(player), real(volume)) end

  -- Submixes: only whether it sounds like a radio makes a difference.
  local mixes = {}
  function CreateAudioSubmix(name)
    for number, mix in ipairs(mixes) do if mix.name == name then return number end end
    mixes[#mixes + 1] = { name = name, radio = false }
    return #mixes
  end
  function SetAudioSubmixEffectRadioFx(mix) if mixes[mix] then mixes[mix].radio = true end end
  function MumbleSetSubmixForServerId(player, mix)
    native.voice_radio(id(player), mixes[mix] ~= nil and mixes[mix].radio)
  end
  for _, name in ipairs({
    'AddAudioSubmixOutput', 'SetAudioSubmixOutputVolumes', 'SetAudioSubmixEffectParamInt',
    'SetAudioSubmixEffectParamFloat', 'MumbleSetAudioInputIntent', 'MumbleSetAudioOutputDistance',
    'NetworkSetVoiceChannel', 'NetworkClearVoiceChannel',
    -- Listening in on a channel one is not in: the server does not allow it.
    'MumbleAddVoiceChannelListen', 'MumbleRemoveVoiceChannelListen',
  }) do _G[name] = function() end end
  function MumbleSetServerAddress(address)
    if (address or '') ~= '' and native.first_use('MumbleSetServerAddress') then
      print('MumbleSetServerAddress does nothing: voices go through the game server')
    end
  end
  function NetworkIsInSpectatorMode() return false end

  -- Scripts hold the key to talk, as for a radio.
  function SetControlNormal(_group, control, amount)
    if control == 249 and real(amount) > 0.5 then native.voice_press() end
  end
end
