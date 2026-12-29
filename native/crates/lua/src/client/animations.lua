-- FiveM's natives for animations, and for props in somebody's hand. SARE has
-- its own movements in the character file (tools/characters), so a script's
-- animation becomes the one that looks most like it by its name. The dict
-- `sare` plays a clip of the character file by its own name.
-- Loaded after game.lua, in the same chunk.
do
  -- Parts of names, in lower case, and the clip for them: the first that fits.
  local looks_like = {
    { 'cpr', 'cpr' },
    { 'handsup', 'handsup', 'hands_up', 'hands up', 'surrender' },
    { 'cuffed', 'mp_arresting/idle', 'cuffed', 'arrested', 'prisoner' },
    { 'pickup', 'pickup', 'pick_up', 'putdown', 'put_down', 'throw_garbage' },
    { 'carry', 'box_carry', 'carry_box', 'box@', 'hold_box' },
    { 'give', 'givetake', 'give_', '_give', 'mugging_response', 'handover' },
    { 'call', 'cellphone_call', 'phone_call', 'listen_base', 'radio_' },
    { 'phone', 'cellphone', 'mobile', 'phone', 'texting', 'tablet' },
    { 'write', 'clipboard', 'notepad', 'write_', 'writing', 'paper' },
    { 'type', 'keyboard', 'typing', 'type_', 'hack', 'computer', 'laptop' },
    { 'hammer', 'hammer' },
    { 'knock', 'knock' },
    { 'salute', 'salute' },
    { 'clap', 'clap', 'cheer', 'applau' },
    { 'drink', 'drink', 'coffee', 'bottle', 'smok', 'inteat', '_eat', 'eat_', '@eat', 'burger', 'sandwich' },
    { 'armscrossed', 'crossed', 'cross_arms', 'guard', 'cop_idles' },
    { 'kneel', 'kneel', 'gardener', 'medic', 'vehicle_mechanic', 'plant_', 'weld', 'crouch' },
    { 'operate', 'hotwire', 'keypad', 'lever', 'machin', 'switch', '@atm', 'atm_', '_atm', 'parking_meter', 'terminal', 'panel',
      'register', 'gas_station', 'servers@' },
    { 'work', 'repair', 'mechanic', 'bum_bin', 'search', 'wash', 'clean', 'cook', 'bbq', 'chop', 'packing', 'fold', 'sort', 'craft',
      'printing', 'cutting', 'counting', 'lock', 'loot', 'work', '@table', 'counter', 'bench', 'break_in', 'uncuff', 'arrest', 'bandage' },
    { 'wave', 'wave', 'hello', 'greet' },
    { 'point', 'point' },
  }
  -- Clips that are over by themselves, in milliseconds.
  local once = { pickup = 1600, give = 1600, knock = 1600, salute = 2000, wave = 2000 }
  -- What GTA V puts in people's hands along with a scenario.
  local comes_with = { write = 'clipboard', phone = 'phone', call = 'phone', drink = 'cup', hammer = 'tool' }
  local function clip_for(dict, name)
    dict, name = tostring(dict), tostring(name)
    if dict == 'sare' then return name end
    local both = (dict .. '/' .. name):lower()
    for _, kind in ipairs(looks_like) do
      for i = 2, #kind do
        if both:find(kind[i], 1, true) then return kind[1] end
      end
    end
  end

  -- One where the person lies down shows them lying on the ground.
  local lying = {
    ['dead'] = true, ['combat@damage@writhe'] = 'writhe_loop', ['anim@gangops@morgue@table@'] = true,
    ['misslamar1dead_body'] = true, ['missarmenian2'] = true, ['mini@cpr@char_b@cpr_def'] = true,
    ['timetable@tracy@sleep@'] = true, ['amb@world_human_sunbathe@male@back@base'] = true,
  }
  -- What this resource plays, by ped: for as long as it asked, or until it stops.
  local playing = {}
  function RequestAnimDict() end
  function HasAnimDictLoaded() return true end
  function DoesAnimDictExist() return true end
  function GetAnimDuration(dict, name) return (once[clip_for(dict, name)] or 1000) / 1000 end
  local function play(ped, dict, name, ms, flags, thing)
    local lies = lying[dict] == true or lying[dict] == name
    local clip = not lies and clip_for(dict, name)
    if not lies and not clip and native.first_use('animation ' .. tostring(dict)) then
      print(('SARE has no animation like %s %s yet'):format(dict, name))
    end
    local mine = me(ped)
    if not mine and not native.local_about(ped) then return end
    -- 1 goes round, 2 stays at its end, 16 is for the upper body.
    local stays = flags & 3 ~= 0
    local lasts = ms > 0 and ms or not stays and (once[clip] or 1000) or -1
    playing[mine and 0 or ped] = { dict = dict, name = name, till = lasts > 0 and GetGameTimer() + lasts }
    if mine then native.lie(lies and (lasts > 0 and lasts or math.maxinteger) or nil) end
    native.act(mine and 0 or ped, clip or '', lasts, flags & 1 ~= 0 or not once[clip], flags & 16 ~= 0, thing or '')
  end
  function TaskPlayAnim(ped, dict, name, _in, _out, ms, flags) play(ped, dict, name, whole(ms), whole(flags)) end
  function TaskPlayAnimAdvanced(ped, dict, name, _x, _y, _z, _rx, _ry, _rz, _in, _out, ms, flags)
    play(ped, dict, name, whole(ms), whole(flags))
  end
  function TaskStartScenarioInPlace(ped, scenario)
    play(ped, 'scenario', scenario, -1, 1, comes_with[clip_for('scenario', scenario)])
  end
  function TaskStartScenarioAtPosition(ped, scenario) TaskStartScenarioInPlace(ped, scenario) end
  local function now_playing(ped)
    ped = me(ped) and 0 or ped
    local it = playing[ped]
    if it and it.till and GetGameTimer() > it.till then playing[ped], it = nil, nil end
    return it
  end
  function IsEntityPlayingAnim(ped, dict, name)
    local it = now_playing(ped)
    return it ~= nil and it.dict == dict and it.name == name
  end
  function IsPedUsingScenario(ped, scenario) return IsEntityPlayingAnim(ped, 'scenario', scenario) end
  function IsPedUsingAnyScenario(ped)
    local it = now_playing(ped)
    return it ~= nil and it.dict == 'scenario'
  end
  IsPedActiveInScenario = IsPedUsingAnyScenario
  function ClearPedTasks(ped)
    local mine = me(ped)
    if mine then native.lie(nil) end
    playing[mine and 0 or ped] = nil
    if mine or native.local_about(ped) then native.act(mine and 0 or ped) end
  end
  ClearPedTasksImmediately, ClearPedSecondaryTask = ClearPedTasks, ClearPedTasks
  function StopAnimTask(ped, dict, name) if IsEntityPlayingAnim(ped, dict, name) then ClearPedTasks(ped) end end
  function StopEntityAnim(ped, name, dict) StopAnimTask(ped, dict, name) end

  -- Bones go by their number everywhere.
  function GetPedBoneIndex(_ped, bone) return whole(bone) end
  -- The hands' own bones, and those that hold props.
  local hands = { [28422] = true, [57005] = true, [6286] = true, [60309] = true, [18905] = true, [36029] = true }
  local things = {
    box = { 'prop_cs_cardbox_01', 'prop_cardbordbox_02a', 'prop_cardbordbox_03a', 'prop_cardbordbox_04a', 'prop_cardbordbox_05a',
      'hei_prop_heist_box', 'prop_box_ammo03a', 'prop_paper_box_01', 'prop_paper_box_02', 'prop_paper_box_03', 'prop_paper_box_05',
      'prop_boxpile_06a', 'v_ind_cf_chckbox2', 'v_serv_abox_02', 'prop_tool_box_01', 'prop_tool_box_04', 'xm3_prop_xm3_box_wood01a',
      'prop_apple_box_01', 'prop_drug_package_02', 'prop_champ_box_01', 'prop_crate_11e', 'prop_pizza_box_01', 'prop_pizza_box_02' },
    clipboard = { 'p_amb_clipboard_01', 'prop_notepad_01', 'prop_cd_paper_pile1', 'p_cs_clipboard', 'prop_fib_clipboard' },
    phone = { 'prop_npc_phone_02', 'prop_npc_phone', 'prop_amb_phone', 'prop_player_phone_01', 'prop_phone_ing', 'prop_cs_tablet',
      'prop_cs_hand_radio', 'prop_police_phone', 'p_amb_phone_01' },
    cup = { 'p_amb_coffeecup_01', 'prop_ld_flow_bottle', 'prop_ecola_can', 'prop_plastic_cup_02', 'prop_cs_bs_cup', 'p_ing_coffeecup_01',
      'p_ing_coffeecup_02', 'prop_ld_can_01', 'prop_orang_can_01', 'prop_food_cb_juice01', 'vw_prop_casino_water_bottle_01a', 'prop_wheat_grass_glass' },
    tool = { 'prop_cs_wrench', 'prop_tool_wrench', 'prop_wrench_01', 'prop_tool_spanner01', 'prop_tool_spanner02', 'prop_tool_spanner03',
      'prop_tool_adjspanner', 'prop_tool_screwdvr01', 'prop_tool_screwdvr02', 'prop_tool_hammer', 'prop_tool_mallet', 'prop_weld_torch', 'prop_tool_pliers' },
    bag = { 'prop_cs_rub_binbag_01', 'prop_cs_street_binbag_01', 'prop_rub_binbag_01', 'hei_prop_heist_binbag', 'prop_ld_rub_binbag_01',
      'prop_rub_binbag_sd_01', 'prop_food_bs_bag_01', 'prop_food_cb_bag_01', 'prop_paper_bag_small', 'prop_poly_bag_01', 'prop_shopping_bags01' },
    cash = { 'prop_anim_cash_note', 'prop_anim_cash_pile_01', 'prop_anim_cash_pile_02', 'prop_cash_pile_01', 'prop_cash_pile_02', 'bkr_prop_money_wrapped_01',
      'hei_prop_heist_cash_pile', 'prop_cash_envelope_01', 'p_banknote_onedollar_s', 'bkr_prop_bkr_cashpile_01' },
    food = { 'prop_cs_burger_01', 'prop_sandwich_01', 'prop_cs_hotdog_01', 'prop_cs_hotdog_02', 'prop_donut_01', 'prop_donut_02', 'prop_amb_donut',
      'prop_choc_ego', 'prop_taco_01', 'prop_food_bs_burger2', 'prop_food_chips' },
    case = { 'prop_ld_case_01', 'prop_security_case_01', 'prop_cash_case_01', 'prop_cs_briefcase', 'bkr_prop_biker_case_shut', 'prop_ld_suitcase_01',
      'prop_ld_suitcase_02', 'prop_ld_case_s', 'hei_p_attache_case_shut', 'hei_p_attache_case_shut_s', 'p_ld_heist_bag_s_1', 'prop_big_bag_01', 'prop_med_bag_01', 'prop_med_bag_01b' },
  }
  local thing_of
  -- The thing that shows for this model on this bone, if there is one.
  function __sare_thing(model, bone)
    if not hands[whole(bone)] then return end
    if not thing_of then
      thing_of = {}
      for thing, models in pairs(things) do
        for _, name in ipairs(models) do thing_of[GetHashKey(name) & 0xffffffff] = thing end
      end
    end
    return thing_of[model & 0xffffffff]
  end
end
