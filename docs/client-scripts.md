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
and `AddStateBagChangeHandler` sees changes. Games can't set them (only the
server can).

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

`RegisterKeyMapping('cmd', 'Label', 'keyboard', 'F2')` works for keys the game
does not use itself: F1, F2, F11, F12, B, C, H, J, K, L, N, O, U, Y, Z, Tab,
Home, End, Insert, Delete, Page Up and Page Down.

`IsControlPressed(0, 38)`, `IsControlJustPressed`, `IsControlJustReleased` and
`IsControlReleased` take FiveM's
[control numbers](https://docs.fivem.net/docs/game-references/controls/) and
also work for keys the game uses, such as E (38) and G (47). Ask every frame
(`Wait(0)`), as in FiveM. They know the default QWERTY keyboard, not the mouse,
a controller, Esc or the chat key, and nothing counts as pressed while the
player types in the chat or has a menu open. A script cannot turn off what the
game itself does with a key.

## Script UI

There are no web pages (NUI): a FiveM script with its own page needs
[a SARE version of its screens](sarebox-for-fivem-developers.md#scripts-with-their-own-ui).
The only web content is the video on a world's
[video screens](content-packs.md#video-screens). Scripts describe UI with text and choices, and
the game draws it with its own widgets, so a server cannot run HTML or
JavaScript on players' machines. The API follows ox_lib:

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
  -- finished; false when the player pressed X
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
