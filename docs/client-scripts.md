# Client scripts and script UI

`client_script` and `shared_script` entries run on players' machines, like
FiveM. The server packs each resource's client Lua (with `@other/file.lua`
includes and the text files listed under `files`) into one bundle, sends its
SHA-256 when the resource starts and when a player joins, and the game
downloads the bundle and checks the hash before running it. Restarting a
resource restarts it on every client; stopping it stops it there.

```lua
fx_version 'cerulean'
game 'common'
shared_script '@sare_lib/init.lua'
server_script 'server.lua'
client_script 'client.lua'
files { 'data/*.json' }   -- readable with LoadResourceFile on the client
```

## Sandbox

Client scripts come from whichever server the player joins, so they run in a
sandbox:

- Only `table`, `string`, `math`, `utf8`, `coroutine` and `os.clock`/`os.time`.
  No `io`, `os.execute`, `require`, `package`, `dofile` or `loadfile`. `debug`
  only has `getinfo(level)`, which gives the file and line and no functions.
- `load` accepts text only; binary chunks are rejected.
- 64 MiB of memory per resource, at most 64 client resources.
- Any single call into Lua (a frame, an event, a command) is stopped after
  250 ms, so an endless loop cannot freeze the game.
- `LoadResourceFile` reads only files in the downloaded bundles.
- An event holds up to 256 KiB. A game may send 30 events a second for long and 150 at once; each 4 KiB of a large event counts as one. More are discarded, and the server console says so.
- `SetEntityCoords`/`SetEntityHeading` only move the local player and entities
  the server let this player control ([below](#entities-and-control)). Teleport
  players from the server instead (server `SetEntityCoords`): a jump the
  server did not order is reported to staff as a possible teleport hack.

## Client API

State bags the server replicates are readable here: `GlobalState.key`,
`LocalPlayer.state.key`, `Player(id).state.key`, `Entity(handle).state.key`,
and `AddStateBagChangeHandler` sees changes. A script can also set them, except
`GlobalState`: `LocalPlayer.state:set(key, value, false)` keeps the value in this
game. `state:set(key, value, true)` and `state.key = value` also send it to the
server, which ignores it unless the server owner has turned
[`sv_stateBagStrictMode`](server-hosting.md) off.

Vectors stay vectors in events, exports and state bags. `v.xy`, `v.r`, `v[1]` and
`5 - v` work, and `vec3(v2, z)` too. In a resource with `game 'gta5'` in its
manifest, `type(v)` is `'vector3'` as in FiveM; in others it is `'table'`.

Same as the server where it applies: `AddEventHandler`, `RegisterNetEvent`,
`TriggerEvent`, `TriggerServerEvent`, `RegisterCommand`, `ExecuteCommand`,
`RegisterKeyMapping`, `CreateThread`/`Wait`/`SetTimeout`, exports between client
resources, function references, `json`, `msgpack`, `vector3`, `promise`,
CfxLua syntax. As in FiveM, a script file may call `Wait` at its top level,
exports and function references may `Wait` before they return, and a promise
has `next` and a `state`. In an event from the server, `source` is 65535.
Natives: `PlayerId`, `PlayerPedId`, `GetPlayerServerId`, `GetPlayerFromServerId`,
`GetPlayerPed`, `GetPlayerName`, `GetActivePlayers`, `NetworkIsPlayerActive`,
`DoesEntityExist`, `IsPedAPlayer`, `GetEntityCoords`, `GetEntityHeading`,
`IsPedInAnyVehicle`, `SetEntityCoords`, `SetEntityHeading`, `GetGameTimer`,
`GetResourceState`, `GetCurrentResourceName`, `LoadResourceFile`,
`GetResourceMetadata`, `GetNumResourceMetadata`, `joaat` (`GetHashKey`). A name
that a resource `provide`s works too when you ask for a file or metadata.
Coordinates are San Andreas world coordinates. Only events registered with
`RegisterNetEvent` can be triggered by the server.

### Entities and control

The server's entities near the player: `GetGamePool('CObject')` (`'CVehicle'`,
`'CPed'`), `DoesEntityExist`, `GetEntityType`, `GetEntityModel`,
`GetEntityCoords`, `GetEntityHeading`, `GetEntityVelocity`, `GetEntitySpeed`,
`GetHashKey`, `NetworkGetEntityOwner`, and the network ID natives (an entity's
network ID is its handle).

A script can move an entity when the server allows it
(`SetEntityControllable`) and the player has control:

```lua
while not NetworkRequestControlOfEntity(crate) do Wait(50) end   -- add a time limit
SetEntityCoords(crate, x, y, z)       -- also SetEntityHeading, SetEntityVelocity
NetworkReleaseControlOfEntity(crate)
```

The move shows at once on this machine; the server checks it, passes it on and
can overrule it. `NetworkHasControlOfEntity` turns false when the server takes
control back. `InteractWithEntity(entity)` does the same as pressing E at an
entity with `SetEntityInteraction`. When the server refuses a request, the
local event `sare:entityRefused` (`entity`, `reason`) runs.

`GetNetworkStatus()` returns `{ ping, loss, udp, connected }` for the player's
own connection.

### Blips and GPS

Blips are map markers on the radar and the pause map, as in FiveM:
`AddBlipForCoord(x, y, z)`, `RemoveBlip`, `DoesBlipExist`, `SetBlipCoords`,
`GetBlipCoords`, `SetBlipColour`, `SetBlipSprite`, `SetBlipRoute`,
`SetBlipAsShortRange`, and a name with `BeginTextCommandSetBlipName('STRING')`,
`AddTextComponentString(name)`, `EndTextCommandSetBlipName(blip)`.

```lua
local blip = AddBlipForCoord(2495.0, -1300.0, 13.0)
SetBlipColour(blip, 5)      -- yellow
SetBlipRoute(blip, true)    -- GPS line along the roads
BeginTextCommandSetBlipName('STRING')
AddTextComponentString('Pick-up')
EndTextCommandSetBlipName(blip)
```

- `AddBlipForRadius(x, y, z, metres)` draws a see-through circle, for an area
  instead of a place.
- A blip out of range sits on the edge of the radar, pointing the way, unless
  it is short-range.
- `SetBlipRoute` draws a GPS line in the blip's colour along the game's car
  paths (`nodes*.dat` in your `gta3.img`), found again after a wrong turn.
  The newest route blip wins over the player's own waypoint.
- Colours are FiveM's indices; the common ones (white 0, red 1, green 2,
  blue 3, yellow 5, purple 27, orange 47) have their own colour, others are
  white. Sprites are stored but every blip is drawn as a dot for now.
- A resource can change and remove only its own blips. Its blips disappear
  when it stops, and all blips when the player leaves the server. At most 256.

### Keys

`RegisterKeyMapping('cmd', 'Label', 'keyboard', 'F2')` runs a command when the
player presses a key, and `+cmd` runs `-cmd` when they let go. Players see the
label under Controls in the menu and can choose another key there; SARE
remembers it. A script's key wins over what the game does with it, except for
the keys that move the player, E and F, where both happen. A mapping for a
mouse or a controller has no key until the player chooses one.

`IsControlPressed(0, 38)`, `IsControlJustPressed`, `IsControlJustReleased` and
`IsControlReleased` take FiveM's
[control numbers](https://docs.fivem.net/docs/game-references/controls/) and
also work for keys the game uses, such as E (38) and G (47). Ask every frame
(`Wait(0)`), as in FiveM. They know the default QWERTY keyboard and the left and
right mouse buttons, not a controller, Esc or the chat key, and nothing counts
as pressed while the player types in the chat or has a menu open.

`DisableControlAction(0, control, true)` takes a control away for one frame, so
call it from a loop. The game follows it for walking (30-35), sprint (21), jump
(22), shooting (24), aiming (25), looking around (1), the camera key (0),
getting in (23) and out (75), and driving (59, 63, 64, 71, 72, 76).
`IsDisabledControlPressed` and its friends still see the key.
`DisableAllControlActions`, `EnableControlAction` and `DisablePlayerFiring`
work too.

`GetControlInstructionalButton(0, control, true)` gives the key of a control, or of
a mapped command by its hash, as `t_E`.

### Voice chat

Players hear each other within `sv_voiceRange` metres without any script.
Scripts can change that with FiveM's names, so `pma-voice` runs unchanged:

- `MumbleSetTalkerProximity(metres)`, `MumbleGetTalkerProximity()`.
- Who hears the player: `MumbleSetVoiceTarget`, `MumbleSetVoiceChannel`,
  `MumbleAddVoiceTargetChannel`, `MumbleAddVoiceTargetPlayerByServerId`,
  `MumbleClearVoiceTargetChannels`, `MumbleClearVoiceTargetPlayers`. How
  loud they hear it depends on the distance, up to the range.
- `MumbleSetVolumeOverrideByServerId(id, 0.0-1.0)` plays a voice equally loud
  in both ears wherever the speaker is, as on a radio; -1.0 goes back to the distance.
  `MumbleSetSubmixForServerId` with an `AddAudioSubmix...RadioFx` submix makes
  it sound like a radio. Other submix effects do nothing.
- `NetworkIsPlayerTalking(player)`, `MumbleIsPlayerTalking(player)` and
  `MumbleIsConnected()`. The event `mumbleConnected` comes when voice is ready.
- `SetControlNormal(0, 249, 1.0)` each frame talks without the key.
- On the server, `MumbleSetPlayerMuted(src, true)` silences a player for all.

Listening to a channel from afar (`MumbleAddVoiceChannelListen`) does nothing.
When a script chooses who hears whom, the game no longer shows the names of
those who talk.

### Settings from server.cfg

`setr name value` in `server.cfg` (or `SetConvarReplicated` in a server script) is
sent to every player, and client scripts read it with `GetConvar`, `GetConvarInt`
and `GetConvarBool`. `set` and `sets` stay on the server: keep passwords there.

### Small values on the player's computer

`SetResourceKvp`, `SetResourceKvpInt`, `SetResourceKvpFloat`, `GetResourceKvpString`,
`GetResourceKvpInt`, `GetResourceKvpFloat`, `DeleteResourceKvp` and `StartFindKvp`
keep settings from one visit to the next, apart for each server and resource. The
player can change the file, so keep money and rights on the server.

### Street names

A SARE world has no street names of its own. Give them once in a client script,
each street with the middle of the road from corner to corner:

```lua
SetStreetNames({
  { 'Harbor Avenue', { 3020, -2310, 3020, -1340 } },
  { 'Commerce Avenue', { 2440, -1850, 3400, -1850 } },
})
```

After that `GetStreetNameAtCoord` gives the nearest street, and the one it crosses
within 30 metres, to every script. `GetStreetNameFromHashKey` gives the name.

The GPS line to a waypoint or a route blip follows the same streets. They meet
where they cross, and where one ends within 15 metres of the middle of another.
The line runs straight from point to point, so give a bend several. Streets have
no heights, so leave out a bridge or a freeway that passes over others. In a
world without street names the GPS follows the roads drawn in SARE Studio.

### The player's own game

These have FiveM's names and arguments:

- **Standing still**: `FreezeEntityPosition` for the player and the server
  vehicle they drive, `SetPlayerControl`.
- **Chat**: `TriggerEvent('chat:addMessage', ...)`, `chat:addSuggestion`,
  `chat:removeSuggestion` and `chat:clear`. A `template` shows as its words: the
  HTML around them is left out.
- **Black screen**: `DoScreenFadeOut`, `DoScreenFadeIn`, `IsScreenFadedOut`,
  `IsScreenFadedIn`, `IsScreenFadingOut`, `IsScreenFadingIn`. It covers the world
  and the HUD, not the chat, menus and web pages.
- **HUD**: `DisplayRadar`, `DisplayHud`, `HideHudAndRadarThisFrame`, and SARE's
  `DisplaySpeedometer(false)` for a HUD that has a speedometer of its own,
  `DisplayStatus(false)` for one that shows health (ammunition and wanted stars stay).
  `SetMinimapComponentPosition('minimap', ...)` and `SetMinimapClipType` (0 square,
  1 round) place the minimap, until the resource stops.
- **Drawing**, each frame: `DrawMarker`, `DrawLine`, `DrawRect`, and text with
  `SetTextScale`, `SetTextColour`, `SetTextCentre`, `SetTextOutline`,
  `BeginTextCommandDisplayText('STRING')`,
  `AddTextComponentSubstringPlayerName(text)`, `EndTextCommandDisplayText(x, y)`,
  `SetDrawOrigin` and `World3dToScreen2d`. Colour codes such as `~g~` work, fonts
  do not. Markers 1 (pillar), 23, 25-27 (circles), 6 (upright ring) and 28 (ball)
  look as in FiveM; the others are an arrow that points down.
- **Help and notifications**: `BeginTextCommandDisplayHelp` and
  `BeginTextCommandThefeedPost` with their relatives, and the older
  `SetNotificationTextEntry`. `~INPUT_CONTEXT~` is written as the player's own key.
- **Camera**: `CreateCam`, `CreateCamWithParams`, `SetCamCoord`, `SetCamRot`,
  `SetCamFov`, `PointCamAtCoord`, `PointCamAtEntity`, `AttachCamToEntity`,
  `SetCamActive`, `SetCamActiveWithInterp`, `RenderScriptCams`, `DestroyCam`,
  `GetGameplayCamCoord`, `GetGameplayCamRot` and `GetCamMatrix`.
  `GetDisabledControlNormal(0, 1)` and `(0, 2)` say how the mouse moved, times ten
  in degrees to the right and down.
- **Reading**: `GetClockHours`, `GetClockMinutes`, `GetEntityHealth`,
  `IsEntityDead`, `IsPauseMenuActive`, `GetActiveScreenResolution`,
  `GetVehiclePedIsIn`, `GetEntityForwardVector`,
  `GetOffsetFromEntityInWorldCoords`, `GetDistanceBetweenCoords`.

### Vehicles

Every server vehicle (`CreateVehicle` on the server) has a plate, a lock, an
engine, fuel and damage that all scripts see, on the server and in the game:

- `GetVehicleNumberPlateText`, `GetVehicleDoorLockStatus`,
  `GetIsVehicleEngineRunning`, `GetVehicleFuelLevel`, `GetVehicleEngineHealth`,
  `GetVehicleBodyHealth`, `GetVehicleDirtLevel`, `GetPedInVehicleSeat`,
  `IsVehicleSeatFree`, and the `Set` versions of the first seven
  (`SetVehicleDoorsLocked`, `SetVehicleEngineOn`, ...).
- In the game also `GetVehiclePedIsIn`, `GetClosestVehicle`, `SetVehicleFixed`,
  `TaskLeaveVehicle` and `TaskWarpPedIntoVehicle`.

What the game sets counts for everyone when the player drives that vehicle, or
drove it last and nobody drives it now, and only on their own machine otherwise. The server alone sets plates. Nobody gets
into a vehicle with a lock status of 2 or more, unless a server script puts them
there. The engine starts when a driver gets in and stops when they leave; a car
with its engine off only rolls. Fuel is a number for scripts: driving does not
use it, so a fuel script has to.

Good to know:

- When a resource stops, what it held ends with it: the player can move, the
  screen is clear and the camera is their own again.
- An entity heading of 0 looks south in SARE, not north. Use
  `GetEntityForwardVector` or `GetOffsetFromEntityInWorldCoords` instead of your
  own `math.sin` and `math.cos`. Camera rotations are FiveM's: 0 looks north.
- Health and armour are the server's. Client scripts read them, and may change
  their own player's (`SetEntityHealth`, `SetPedArmour`, `SetEntityInvincible`,
  `ApplyDamageToPed`, `NetworkResurrectLocalPlayer`) when the server has
  `set sv_clientHealth true`. Health goes from 0 to 100.
  Resources with `game 'gta5'` see FiveM's numbers instead, on the server too: 200
  is full, 100 is empty and 0 is dead.
- `gameEventTriggered` runs with `CEventNetworkEntityDamage` when the player is
  hurt: who did it, whether it killed, and the weapon. SARE does not know where a
  shot landed, so `GetPedLastDamageBone` always says the chest.
- A dead player lies on the ground, also for others. So does one whose script
  plays an animation of somebody lying down (`dead`, a hospital bed).
- Peds a client script makes (`CreatePed`) are only in that player's game. They
  stand, walk (`TaskGoStraightToCoord`) and take a seat (`TaskEnterVehicle`); a
  seated one is not drawn. A model SARE does not have becomes a person in
  ordinary clothes, always the same for the same model.
- Vehicles (`CreateVehicle` with `isNetwork` false) and props (`CreateObject`) of a
  client script are only in that player's game too. Nobody can drive such a
  vehicle, but it has a plate, a lock and paint, and stands on the ground. A
  prop needs the name of one of the map's own props; a vehicle the name of one
  of the map's vehicles. All go when the resource stops.
- The player's own mark on the map is there as `GetFirstBlipInfoId(8)` with
  `GetBlipInfoIdCoord`, `IsWaypointActive`, `SetNewWaypoint` and
  `SetWaypointOff`. The map knows no heights: z is the player's own.
- `DeleteVehicle` in a client script asks the server, which deletes the vehicle
  if this player drives it, drove it last or controls it.
- `AttachEntityToEntity(car, truck, bone, x, y, z, rx, ry, rz)` hangs one server
  vehicle on another for everyone, at most 20 m away, when this player drives or
  drove last the one that carries. The bone and the first two rotations are not
  used. A hanging vehicle follows, and nobody gets into it until `DetachEntity`.
  Server scripts have both functions too, for any two entities.
  A script may also hang its own player on another player: they are led along
  at that offset until `DetachEntity`.
- `TaskWarpPedIntoVehicle` and `SetPedIntoVehicle` with seat 0 or higher put the
  player in the car as a passenger. While nobody is at the wheel they stand
  still beside it, for up to a minute, and `TaskLeaveVehicle` lets them go.
- `SetFlyThroughWindscreenParams(speed, _, _, damage)`: a crash faster than
  `speed` (m/s) throws the player out of the car, if the server has the convar
  `game_enableFlyThroughWindscreen` on. `SetPedConfigFlag(ped, 32, false)` keeps
  them in. The damage needs `sv_clientHealth`.
- Rays (`StartShapeTestRay`, `StartShapeTestCapsule`, `CastRayPointToPoint`,
  then `GetShapeTestResult`) meet vehicles (flag 2) and people (4, 8), and pass
  through the world. The answer is ready at once.
- `StartShapeTestLosProbe` meets the ground and buildings (flag 1) too. Its answer
  comes a frame or two later: `GetShapeTestResult` says 1 until then, 2 after.
- `SetFuelConsumptionState(true)` lets cars use fuel as they drive. Without it the
  tank only changes when a script calls `SetVehicleFuelLevel`. A car with an empty
  tank does not start.
- A wide ray (`StartShapeTestCapsule`) that starts against a vehicle or a person
  hits the nearest one.
- Scripts can not give a player a weapon yet: `GetSelectedPedWeapon` is always
  `WEAPON_UNARMED`, and `GiveWeaponToPed` does nothing.
- Clothes work as in FiveM, one by one, on the player and on the server's
  pedestrians, and everyone sees them: `SetPedComponentVariation`,
  `SetPedPropIndex`, `ClearPedProp`, the `Get…` and `GetNumberOf…` natives,
  `SetPedHairColor` and `SetPlayerModel` with `mp_m_freemode_01` or
  `mp_f_freemode_01`. Components are 0 face, 1 mask, 2 hair, 3 hands, 4 trousers,
  5 bag, 6 shoes, 9 vest and 11 top; props are 0 hat, 1 glasses and 6 watch.
  Texture 0 is the garment's own colour and 1 to 16 are dyes. The numbers mean
  SARE's clothes, not GTA's, so a wardrobe script needs a list of its own:
  `RPConfig.Looks` in `sare_rp_core` names them all.
- `TaskPlayAnim` and `TaskStartScenarioInPlace` play the movement of SARE's own
  that looks most like the one asked for, by its name: `mp_common`/`givetake1_a`
  hands something over, `WORLD_HUMAN_CLIPBOARD` writes on a clipboard. Everyone
  sees it. Flag 1 goes round, 2 stays at its end, 16 leaves the legs free to walk.
  The dict `sare` plays a clip by its own name:
  `TaskPlayAnim(PlayerPedId(), 'sare', 'work', 8.0, 8.0, -1, 1, 0.0, false, false, false)`.
  The clips are work, type, operate, carry, haul, pickup, give, kneel, cpr, write,
  phone, call, drink, handsup, cuffed, wave, point, hammer, armscrossed, knock,
  salute and clap, for character files that have them (see
  [content packs](content-packs.md)). An unknown animation is named in F8.
- A prop on a hand (`AttachEntityToEntity` with `GetPedBoneIndex(ped, 28422)`, 57005,
  60309 or 18905) shows there for everyone, when it is one of the usual boxes,
  clipboards, phones, cups, tools, bags, bank notes, snacks or cases. Its offset does
  not matter: SARE's own thing sits right in the hand. Other props are not drawn.
- Sounds, particles, opening doors, wheels, neon and screen effects are
  not there yet. Calling them does no harm: the F8 console says once which one does nothing.

## Script UI

Scripts describe UI with text and choices, and the game draws it with its own
widgets. A resource can also bring a web page of its own, as in FiveM: see
[scripts with their own UI](sarebox-for-fivem-developers.md#scripts-with-their-own-ui).
The API follows ox_lib:

```lua
UI.notify({ title = 'Bank', description = 'Deposited $250', type = 'success' })

UI.registerContext({
  id = 'shop',
  title = 'Shop',
  options = {
    { title = 'Bread', description = '$5', serverEvent = 'shop:buy', args = { item = 'bread' } },
    { title = 'Deposit', onSelect = function()
        local values = UI.inputDialog('Deposit', {
          { type = 'number', label = 'Amount', required = true },
          { type = 'select', label = 'Account', options = { { value = 'cash' }, { value = 'bank', label = 'Bank' } } },
          { type = 'checkbox', label = 'Receipt' },
        })
        if values then TriggerServerEvent('bank:deposit', values[1], values[2]) end
      end },
    { title = 'Closed', disabled = true },
  },
})
UI.showContext('shop')

if UI.progressBar({ label = 'Repairing', duration = 5000 }) then
  -- finished; false when the player pressed X or the script called
  -- UI.cancelProgress()
end
UI.showTextUI('[E] Open door')
UI.hideTextUI()
```

`UI.inputDialog` and `UI.progressBar` wait for the player, so call them from a
thread, a command or a menu option. Text UI belongs to the resource that shows
it: several resources can show text at once (one block each), and
`UI.hideTextUI` and `UI.hideContext` only affect the calling resource's own
text and menu. When a resource stops or restarts, its menu, dialog, progress
bar and text disappear with it. Options can use `onSelect`, `event`,
`serverEvent`, `args` and `menu` (opens another registered menu). Menus and
dialogs free the mouse while open; Esc closes them. A menu's `onExit` runs when
the player closes it, and with `canClose = false` they have to pick an option
(Esc then opens the game's own menu, so nobody is locked in).

Server scripts can show the same UI without client Lua:

```lua
TriggerClientEvent('sare:ui:notify', src, { title = 'Jobs', description = 'Hired', type = 'success' })
TriggerClientEvent('sare:ui:context', src, { title = 'Garage', options = {
  { title = 'Infernus', serverEvent = 'garage:spawn', args = 'infernus' },
} })
TriggerClientEvent('sare:ui:text', src, '[E] Garage')   -- nil hides it
TriggerClientEvent('sare:ui:dialog', src, 7, 'Name', { 'First name', 'Last name' })
TriggerClientEvent('sare:ui:progress', src, 8, { label = 'Loading', duration = 2000 })
```

Dialogs and progress bars answer with `sare:ui:dialogResult` and
`sare:ui:progressResult` (`token, value`); register them with `RegisterNetEvent`.
Text is plain, without markup, and limited to 256 characters per field.

## Example

`resources/[examples]/sare_jobs/client.lua` opens a job menu with **F2** or
`/jobs`. Its options run `/job` on the server, and "Work a shift" shows a
progress bar before `/work`. Start it with `ensure sare_jobs`.
`cargo test -p sa-server` downloads and runs these client scripts through a real
connection.
