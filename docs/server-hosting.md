# Dedicated server (FiveM-style)

`sa-server` is laid out and configured like a FiveM server (FXServer): a
`server-data` folder with `server.cfg` and `resources/`, resources described by
`fxmanifest.lua`, server-side Lua scripts with FiveM's API, and the same console
commands. It needs no window, GPU, Steam installation or San Andreas files.
20 players by default, up to 128 with `sv_maxclients`. Each player receives what is near them and has changed ([how, and measurements](multiplayer-2.md#measured)). Movement is still simulated by clients and checked by the server.

Load test with fake players: `sa-bots <address:port> --count 48 --seconds 60` (built with `cargo build --release -p sa-net --bin sa-bots`). Measured on a 4-core cloud machine with the SARE RP Oslo template and 64 bots spread over 3 km, half of them driving:

| | 64 players |
| --- | --- |
| Server CPU | about 10 % of one core |
| Server memory | about 106 MB |
| Traffic to each player | about 110 KB/s (0.9 Mbit/s) |
| Server upload | about 7 MB/s (55 Mbit/s) |

Upload is the limit for hosting at home; plan about 1 Mbit/s of upload per player.

## Start

**Download:** every tested main-branch build publishes `SARE-server-windows.zip`
and `SARE-server-linux.zip` on the [latest release](https://github.com/LordM8YT/SARE/releases/latest).
Extract it and run `start-server.cmd` (Linux: `./start-server.sh`). The first
start asks for a template, **Freeroam**, **[SARE Box](sarebox.md)** or
**[SARE RP Town](../server-data/resources/[sare-rp]/README.md)** (roleplay on
its own map), and creates `server-data/server.cfg` (without a console:
`+set sv_template sarebox`, `sare-rp`, `sare-rp-fjordvik` or `sare-rp-meridian`). The package keeps binaries in `server/` and your data in
`server-data/`. Started from those scripts, the server installs new releases by
itself while no players are online; see [server package](server-package.md).

From source:
On Windows, run `start-server.cmd`. It builds `sa-server` when Cargo is available
and runs it inside `server-data/`, like `FXServer.exe +exec server.cfg`.
On Linux, `./start-server.sh` builds and runs the server from the project
directory; its first run creates the server template there.

```
server-data/
  server.cfg
  resources/
    [system]/chat/                 chat messages, /say, command suggestions
    [system]/moderation/           /report, mutes, warnings, moderation log
    [managers]/mapmanager/         game type, map resources and spawn points
    [managers]/spawnmanager/       moves joining players to a spawn point
    [gamemodes]/basic-gamemode/    freeroam game type, join/leave messages, /respawn
    [gamemodes]/[maps]/sare-map-grove/   Grove Street spawn points
    [examples]/                    example framework (sare_lib, sare_core, sare_jobs), not started
    [sarebox]/                     SARE Box framework (sarebox_core, sarebox_admin), started by its template
    [local]/                       your own resources
```

For deployment, copy `sa-server.exe` and your `server-data` folder. Running
`sa-server` in an empty folder asks for a template and creates it. Without
`+exec`, server.cfg runs first. Launch arguments use FiveM syntax:
`sa-server +exec server.cfg +set sv_maxclients 8`.

## server.cfg

| Line | Meaning |
| --- | --- |
| `endpoint_add_tcp "0.0.0.0:7777"` | Game endpoint, TCP and UDP. UDP carries movement; without it the game uses TCP for everything. rcon answers over UDP on the same port. |
| `sv_hostname "Name"` | Server name (1–24 characters) in the browser. |
| `sv_maxclients 20` | Player slots, 1–128 (default 20; games older than 0.62 do not list servers above 64). Can be changed live. Relayed games stay at 20. |
| `set sv_stateBagStrictMode true` | `true` (default): games cannot change state bags on the server. `false`, FiveM's default, which Qbox needs, lets a player's game set values on its own player and the vehicle it drives (at most 128 keys of 16 KB). Scripts must then not trust those values for money or rights. |
| `set sv_movementChecks warn` | Catch speed and teleport hacks: `warn` (default) logs and tells staff, `kick` also kicks after 3 speed strikes in 2 minutes, `enforce` puts the player back where the movement was last possible, `off`. Server `SetEntityCoords` teleports and doors in the world are allowed, also when a slow computer needs up to 3 minutes to load the place. |
| `set sv_voiceRange 15` | How far players hear each other in voice chat, in metres, 0–127 (default 15, 0 = no voice chat). The voice gets weaker with the distance. Scripts such as `pma-voice` can choose other distances, radios and calls. |
| `set sv_reconnectGrace 30` | Seconds a player whose connection broke keeps their ID, place and missed events, 0–300 (default 30, 0 = dropped at once). |
| `sets sv_projectDesc "..."`, `sets tags "rp, english"`, `sets locale en`, `set sv_rules "No RDM\|Be nice"`, `set sv_discord https://discord.gg/...` | The server's card in the server list: description (200 characters), up to 8 tags, language, up to 10 rules split by `\|`, and a Discord invite (only discord.gg/discord.com invites are shown). Players can search by tag. |
| `set sv_respawnTime 5` | Seconds a dead player waits before the server revives them at their spawn (default 5). `0`: scripts decide with `RespawnPlayer(src)` (hospitals, last stand). |
| `set sv_clientHealth true` | Lets a player's own client scripts change their health and armour, as in FiveM. Qbox's `qbx_medical` needs it. A cheater can use it too, so the default is `false`: only server scripts decide. |
| `set sv_entityLockdown strict` | Clients stop sharing their traffic cars; only server entities are networked. Default `inactive`. |
| `set sv_videoScreens everyone` | Who may choose the video on a world's [video screens](content-packs.md#video-screens): `everyone` (default), `staff` (players with the ace `sare.screens`, for example `add_ace group.admin sare.screens allow`) or `off`. The console shows who played what. |
| `set sv_queueSize 16` | Players who may wait in line while the server is full, 0–64 (default 16, 0 = no queue). They join in order when a slot frees. |
| `set sv_whitelist true` | Only licenses in `whitelist.json` may join (add them with `whitelist_add`). Can be changed live. |
| `set sv_requireIdentity true` | Only players who pass the signed identity check can join (default). Can be changed live. |
| `set sv_restartTimes "00:00 12:00 18:00"` | Restart every day at these times (default none), see [Restarts](#restarts). Can be changed live. |
| `set sv_timeZone Europe/Oslo` | The time zone of those times and of the log files. Default: the computer's own; rented servers are often in UTC. |
| `set sv_logDays 14` | Days to keep [log files](#log-files), 0–365 (default 14, 0 = no files). |
| `ensure name` / `ensure [category]` | Start a resource, or every resource in a bracket folder. |
| `set` / `sets` / `setr` | Convars; `sets` marks server information (`sv_projectName`, `tags`, `locale`). |
| `exec file.cfg` | Run another cfg file. |
| `rcon_password "secret"` | Enables Quake-style rcon (FiveM's protocol) over UDP. |
| `add_ace` / `add_principal` | Permissions, e.g. `add_ace group.admin command allow`. |
| `set sv_relay "ip:port"` | Publish through a SARE relay: server browser and join code. |
| `sv_master1 ""` | With a relay: hide from the browser, join code only. |

`endpoint_add_udp`, `load_server_icon`, `sv_licenseKey`-style convars are accepted
so FiveM cfg files keep working. Allow TCP and UDP on the port for internet
hosting; players behind a relay or a TCP-only tunnel use TCP for everything.

## Console

`status`, `resources`, `ensure|start|stop|restart <resource>`, `refresh`,
`world_reset [instance]`,
`clientkick <id> <reason>`, `ban`, `unban`, `banlist`,
`whitelist_add <id|license> [name]`, `whitelist_remove <license>`, `whitelist_list`, `say <text>`, `add_principal player.<id> group.admin`,
`test_ace`, `list_aces`, `cmdlist`, `quit`. Any `RegisterCommand` command can be
run from the console. Players run commands from chat (`/respawn`); built-in and
restricted commands need `command.<name>` in the ACL.

Players have a signed `license:` identifier (see below); grant admin by
license in `server.cfg`, or for one session with
`add_principal player.3 group.admin`.

`stop` and `restart` also stop the started resources that depend on the
resource (by name or through `provide`), with a console line for each;
`restart` and `ensure` start them again afterwards. The names accept provided
names, such as `restart sarebox`. Ctrl+C and SIGTERM stop the server like
`quit`, so resources stop and KVP is written.

## Resources and Lua

A resource is a folder with `fxmanifest.lua`:

```lua
fx_version 'cerulean'
game 'common'
server_script 'server.lua'      -- also server_scripts { 'server/*.lua' }
dependency 'spawnmanager'
```

Server scripts run in one Lua 5.4 state per resource, like FiveM. Supported:
`AddEventHandler`, `RegisterNetEvent`, `TriggerEvent`, `TriggerClientEvent`,
`CancelEvent`/`WasEventCanceled`, `RegisterCommand`, `ExecuteCommand`,
`Citizen.CreateThread`/`Wait`/`SetTimeout`, `exports(...)` and
`exports.resource:fn(...)`, `GetPlayers`, `GetPlayerName`, `GetPlayerPed`,
`GetEntityCoords`, `GetEntityHeading`, `SetEntityCoords`, `SetEntityHeading`,
`DropPlayer`, `IsPlayerAceAllowed`, convars, resource metadata,
player health (`GetEntityHealth`, `SetEntityHealth`, `GetEntityMaxHealth`,
`SetEntityMaxHealth`, `GetPedArmour`, `SetPedArmour`, `ApplyDamageToPed`, `IsPedDeadOrDying`, and SARE's
`RespawnPlayer(src)`),
`LoadResourceFile`/`SaveResourceFile`, `json`, `msgpack`, `vector3` and `promise`.
Events: `playerConnecting` (with deferrals), `playerJoining`, `playerDropped`,
`onResourceStart`/`Stop`, `chatMessage`, `weaponDamageEvent` (cancellable),
`baseevents:onPlayerKilled`/`onPlayerDied`, `sare:playerRespawned`. Coordinates are San Andreas world
coordinates.

For frameworks: `shared_script '@other/file.lua'` includes, `provide`,
functions passed through exports and local events, state bags
(`GlobalState`, `Player(src).state`, `Entity(h).state`,
`AddStateBagChangeHandler`; values set with replication on, the default for
`state.key = v`, reach every game), CfxLua syntax
(`` `hash` ``, `+=`, `a?.b`) and its `table`/`string` additions, and the `debug`
library. ox_lib 3.40.0 starts on the server. See
[framework compatibility](framework-compatibility.md) for what Qbox still needs,
the example framework in `resources/[examples]` and `tools/framework-check.py`.

Client scripts run sandboxed on players' machines, and scripts show menus,
dialogs, notifications and progress bars through the game's own UI; see
[client scripts](client-scripts.md).

Players have a `license:` identifier that stays the same on your server: the
player's own key for this server, checked with a signed challenge on every
join (see [SARE Box: player identity](sarebox.md#player-identity)). It
depends on `server.key` next to server.cfg, created on the first start; back
it up. The ACL can grant rights by license:
`add_principal identifier.license:... group.admin`. Servers from earlier
versions keep `identity.salt`; then games also report their old, unsigned
license as `legacy:...`, which is only a claim and never matches the ACL.

Only verified players can join (`sv_requireIdentity`, on by default). A game
that does not sign the challenge within 5 seconds is refused, and nothing it
sends before signing (movement, events, traffic, script downloads) is
accepted. Set `sv_requireIdentity false` only for trusted tests; then players
without a license can join and bans can be dodged.

Ban players by license with `ban <id|license:...> [reason]` (drops them if
online), `unban <license:...>` and `banlist`. Bans are saved in `bans.json`
next to server.cfg, which you can also edit by hand; a damaged file stops
the server from starting rather than unbanning everyone. In game, admins
need `command.ban` in the ACL, for example
`add_ace group.admin command.ban allow`.

Resource KVP (`SetResourceKvp`, `GetResourceKvpString` ...) saves to
`kvp/<resource>.json` next to server.cfg, at most a second after a change.
Saves are atomic, keep the previous file as `.json.bak`, and a damaged file is
moved aside instead of being overwritten.

For RP data that outgrows KVP (players, money, inventories, owned cars) every
server also has an SQL database: `db/sare.db` next to server.cfg, used with
the oxmysql API (`@oxmysql/lib/MySQL.lua`) and tables from each resource's
`migrations/` folder. See [Server database](database.md).

Routing buckets split the world into instances, as in FiveM.
`SetPlayerRoutingBucket(src, bucket)` and `GetPlayerRoutingBucket(src)` (and
the `Entity` variants, which take player IDs) move players between buckets;
bucket 0 is the default world. Players only see, share traffic with and ride
as passengers with players in their own bucket; a ride ends when the passenger
and driver end up in different buckets. `SetRoutingBucketPopulationEnabled(bucket, false)`
stops traffic sharing in a bucket. Script events, chat and `TriggerClientEvent(-1)`
still reach every player, and a player's bucket resets to 0 when they leave.
`status` shows each player's bucket. The example resource
`[examples]/sare_instances` adds `/instance` (a private instance),
`/instance <number>` and `/instance 0`, and the exports `SetInstance`/`GetInstance`.

### Server entities

Scripts can create vehicles, peds and objects that the server owns:

```lua
local car = CreateVehicle('infernus', 2495.0, -1665.0, 13.3, 90.0, true, true)
SetEntityRoutingBucket(car, GetPlayerRoutingBucket(source))
Entity(car).state:set('owner', source, false)
DeleteEntity(car)
```

Models are names (`'infernus'`), hashes (`` `infernus` ``, `GetHashKey`) or
original model IDs (`411`). `CreateVehicleServerSetter`, `CreatePed`,
`CreateObject`, `CreateObjectNoOffset`, `DeleteEntity`, `DoesEntityExist`,
`GetEntityCoords`, `GetEntityHeading`, `SetEntityCoords`, `SetEntityHeading`,
`FreezeEntityPosition` (vehicles and players), `GetEntityModel`,
`GetEntityType`, `GetAllVehicles`, `GetAllPeds`,
`GetAllObjects` and the network ID natives are supported. Entities start in
bucket 0; players only receive the entities of their own bucket that are
within 500 m (`SetEntityDistanceCullingRadius` changes the distance, for
example for a landmark). An entity
belongs to the resource that created it and is deleted when that resource
stops. At most 2048 entities exist at a time; creation then returns 0.
Players see server vehicles and peds whose models their game has (others are
skipped); objects are drawn in content-pack worlds when the world has an object or a prop (`props.json`) with that name (`CreateObject('Crate', ...)` copies the world's "Crate", size and look included; a name hash works too) and are solid. The example `[examples]/sare_vehicles`
adds `/car [model]` and `/dv`.

Players drive server vehicles with **F** (driver's seat only). The server
decides: the car must be within 7 m and free, and the cancellable event
`sare:enteringVehicle` (`source`, vehicle) runs first, so a script can
call `CancelEvent()` to keep a car for its owner or a job. Then
`sare:vehicleEntered` and, on exit, `sare:vehicleExited` fire. While a car
is driven it follows its driver for everyone; it is freed 3 seconds after
the driver leaves or disconnects. Natives: `GetVehiclePedIsIn(ped)`,
`GetPedInVehicleSeat(vehicle, -1)`, `TaskWarpPedIntoVehicle(ped, vehicle)`
(skips the range check and event), `TaskLeaveVehicle(ped)`, and
`SetVehicleCustomPrimaryColour(vehicle, r, g, b)` /
`GetVehicleCustomPrimaryColour` / `ClearVehicleCustomPrimaryColour` (the
paint of content-pack cars). Deleting a driven car takes the driver out
first.

### Moving, controlling and using entities

The example `[examples]/sare_networking` (`/netdemo`) shows all of this.

**Movement.** `SetEntityVelocity(entity, x, y, z)` makes a server entity move
at that speed (m/s) until told otherwise. Only the change is sent; every game
moves the entity smoothly in between, and players standing on a moving object
are carried along.

**Control.** The server owns every entity and can let one player move it:

| Native | Meaning |
| --- | --- |
| `SetEntityControllable(entity, true)` | Players within 50 m may ask with `NetworkRequestControlOfEntity` ([client scripts](client-scripts.md#entities-and-control)). |
| `NetworkSetEntityOwner(entity, player)` | Give control to a player yourself; `0` takes it back. |
| `NetworkGetEntityOwner(entity)` | The player who controls it, `0` for the server. |

The first to ask gets it. The server limits the speed to 60 m/s, takes control
back when the player leaves, changes instance, loses the connection or is more
than 150 m away, and lets one player control 24 entities at most. A server
`SetEntityCoords` always wins over the player's.

**Interactions.** `SetEntityInteraction(entity, { label = 'Open', distance =
2.5, cooldown = 1000 })` shows "E: Open" to players near the entity (`nil`
turns it off). When someone presses E, the server first checks that the entity
exists in their instance, that they are close enough, alive and on foot, and
that nobody used it within `cooldown` milliseconds. Only then
`sare:entityInteract` runs, so two players can never both open the same chest.
Distance is 0.5–50 m.

| Server event | When |
| --- | --- |
| `sare:entityInteract` (`entity`; `source`) | A player used the entity. |
| `sare:entityControlRequested` (`entity`; `source`) | A player asks for control; `CancelEvent()` refuses. |
| `sare:entityOwnerChanged` (`entity`, `new`, `old`) | Control changed hands, `0` = server. |
| `sare:playerInterrupted` / `sare:playerResumed` (`source`) | A player's connection broke / came back within `sv_reconnectGrace`. `playerDropped` runs only if they do not come back. |

`GetPlayerPing(player)` is the measured round trip, and
`GetPlayerConnection(player)` returns `{ ping, loss, udp, connected }`.

In content packs with [characters](content-packs.md#characters),
`SetPlayerAppearance(source, look)` sets a player's look for everyone and
`GetPlayerAppearance(source)` reads it. `look` is a table: `body` (0 male,
1 female); the styles `face`, `hair`, `top`, `pants`, `shoes` (numbers from 0);
the colours `skin`, `hairColor`, `topColor`, `pantsColor`, `shoesColor`
(`{r, g, b}`, 0–255; without one a garment has its own colour); `components` and
`props` by FiveM's numbers, such as `components = { ['9'] = { 1, 0 } }` for style
1 and texture 0 of the vest; and `outfit`, a whole set of clothes from 1
(0, the default, is the mix-and-match look). The server keeps it until the player leaves; save it
yourself (`sare_rp_identity` keeps it in character metadata).

### Build Mode worlds

With `sets content_pack <id>` and the pack in `content/<id>` next to
server.cfg, the server runs the world's [Build Mode gameplay](build-mode.md#multiplayer)
for everyone: doors, zones, checkpoints, time and weather are the server's
decisions, per routing bucket. The console says `World gameplay: <id> ...
runs on the server`. Without the pack on the server, each player's game runs
the gameplay alone, unsynchronised.

The world's own [scripts](world-scripts.md) run on the server too, once per
instance, in their sandbox: what they change is shared like a door, and
their `print` and errors go to the console (`[Bell/Ring] ...`,
`Script error in Bell/Ring: ...`). An instance's scripts stop 30 seconds
after its last player leaves and start again when someone comes back.

Events (`source` is the player): `sare:zoneEnter` and `sare:zoneLeave`
(`node`, `name`), `sare:objectUsed` (`node`, `name`), `sare:checkpoint`
(`race`, `number`, `total`) and `sare:raceFinished` (`race`, `seconds`).
Natives (objects are layout ids or object names; `bucket` defaults to 0):
`SetWorldObjectVisible(object, visible, bucket)` (false when there is no
such object), `IsWorldObjectVisible(object, bucket)`,
`GetWorldObjectByName(name)`, `SetWorldHour(hour or nil, bucket)`,
`SetWorldWeather('clear'|'cloudy'|'rain'|'fog' or nil, bucket)` and
`ResetWorldInstance(bucket)` (every object as placed, the world's own hour
and weather, "only the first time" triggers usable again and its world
scripts started again; true when the instance had state).

The console command `world_reset [instance]` does the same: `world_reset 0`
puts the main world back as it starts (its world scripts start again),
`world_reset` resets every instance that has state. Players there get the new state at once and can use "only
the first time" triggers again; their course progress and times are kept.

```lua
AddEventHandler('sare:raceFinished', function(race, seconds)
    TriggerClientEvent('chat:addMessage', -1, { args = { 'Race', ('%s finished in %.1f s'):format(GetPlayerName(source), seconds) } })
end)
RegisterCommand('lockdown', function()
    SetWorldObjectVisible('Garden gate', true)  -- shut the gate for everyone
    SetWorldWeather('fog')
end, true)
```

### Web requests

`PerformHttpRequest(url, callback, method, body, headers, options)` calls a web
service, such as a Discord webhook, without holding the server up:

```lua
PerformHttpRequest(webhook, function(status, body, headers, err)
    if err then print('Webhook failed: ' .. err) end
end, 'POST', json.encode({ content = 'Server is up' }), { ['Content-Type'] = 'application/json' })

-- Inside a thread or event handler:
local status, body = PerformHttpRequestAwait('https://example.com/news.json')
```

- `status` is 0 and `body` nil when nothing answered; `err` says why. For
  answers of 400 and up, `err` is set and `body` is still there.
- A header sent several times is a list. `options.followLocation = false`
  turns off redirects.
- Limits: 30 seconds, 16 MiB each way, 32 requests under way per resource.
- `set sv_httpAllow "discord.com example.com"` lets scripts reach only these
  hosts and their subdomains (and follows no redirects); `off` turns web
  requests off. Without it scripts reach every host the server can, also on
  your own network. This is for keeping your own scripts tidy, not a cage:
  server scripts also have Lua's `io` and `os`, so only run resources you trust.
- Keep webhook addresses and keys in `server.cfg` (`set`, never `sets` or
  `setr`) and read them with `GetConvar` in server scripts.

### Large and frequent events

An event holds up to 256 KiB. A game may send 30 events a second for long and
150 at once, where each 4 KiB of a large event counts as one; more are
discarded and the console says who sent them.

### Slow and hanging scripts

- `set sv_scriptTimeout 10`: a script that runs this many seconds without a
  `Wait` is stopped with an error that names the line; the rest of the server
  goes on. 0 turns it off.
- `resmon` shows processor time, memory, longest call and errors for each
  resource; `resmon <resource>` shows which events, commands and exports used
  the time. When a script holds everyone up, the console says which.
- `profiler record <1-60>` writes every script call of that many seconds to
  `profiles/`. Open the file in Chrome (`chrome://tracing`) or
  [Perfetto](https://ui.perfetto.dev). `profiler stop` ends it early.

### Needs a SARE version

`dependency '/sare:0.63'` in `fxmanifest.lua` stops a resource from starting on
an older server, with a message that says so. See
[which versions fit together](versioning.md#compatibility). FiveM's own constraints
(`/server:5181`, `/onesync`) are ignored.

### Not supported yet

JavaScript and C# server scripts (Lua files of the same resource still run),
passenger seats in server vehicles, OneSync population,
MySQL/MariaDB (the built-in database is SQLite, see [Server database](database.md)), and identifiers
other than `license`, `sare` and `legacy`. `playerConnecting` runs after the player has
joined, so a rejection drops them. FiveM resources that use GTA V natives must
be adapted.

## Native assets

Resources with `resource.json`/`mod.json` (cars, peds, clothing, map placements)
are shared with joining players. `ensure name` shares it; `ensure [category]`
includes native resources whose manifest says `"enabled": true`. Assets are fixed
at server start, because clients download them before joining; restart the
server after changing them. Script resources can be restarted live. Only share
mods you may redistribute.

## On a VPS

[A public server on a VPS](vps.md): one script installs the server, world,
service, firewall and backups on Ubuntu 24.04.

## Public server list

To show your server to every SARE Client player, add it to the
[community server list](../community/README.md) with a pull request. The client
asks the server itself for its name (`sv_hostname`), player count
(`sv_maxclients`), world (`sets content_pack`) and version, so keep those set
in `server.cfg`. Servers that do not answer are shown as offline.

## Relay hosting

Run a reachable `sa-relay` on a trusted LAN/VPN, as described in
[multiplayer setup](multiplayer.md), then add `set sv_relay "192.168.1.10:7778"`.
Players enable **Use relay / join code** and refresh the server browser. The
server prints its join code; a restart gets a new code. Relay failure currently
stops hosting. Game traffic is encrypted end to end, so the relay cannot read it.

## In the game

**T** opens chat, **F8** the console (`connect ip:port`, `disconnect`, `quit`,
and `/commands` sent to the server). Chat messages, suggestions and server
teleports come from the resources above. A player-hosted session (F5 → Host)
has no Lua and relays plain chat itself.

## Verification

**Can players reach my server?** The server says so itself, in its
window and under **Invite players** in the [admin panel](#admin-panel). For
more detail, open **Servers → Join a friend → More options** in SARE Client,
type the server's public address and press **Test connection**. It checks the TCP port, the server's answer, an encrypted join
(with a throwaway identity, never your own license) and the ping, and says
what to fix (port forwarding, firewall, versions). Run it from another
network (a friend's PC, or a phone hotspot) to see what players see.
`sa-bots <address> --check` does the same from a terminal.

`cargo test -p sa-server` runs the shipped resources against a real client
socket: spawn, chat, cancelled messages, player commands, ACL, exports, threads,
live restart and kick, plus the example framework (includes, `provide`, function
references, state bags and deferrals), client script download and the script
UI, and CfxLua translation. `tools/test-multiplayer.ps1 -Dedicated [-Relay]` starts a
server from a generated `server-data` plus two Vulkan game instances.

## Hosting through playit.gg

SARE falls back to plain TCP, so a playit.gg tunnel works without port
forwarding:

1. Start the server (or F5 → Host in the game) on port 7777.
2. In the playit.gg agent, add a **TCP** tunnel pointing at local port `7777`.
3. Share the address playit gives you, such as `name.gl.joinmc.link:12345`.
   Players type it in the Join box or in the F8 console with
   `connect name.gl.joinmc.link:12345`. Host names are resolved, so the
   playit address works as is.

Movement then goes over TCP too, which works but suffers more from packet loss.
rcon uses UDP; add a UDP tunnel on the same local port only if you need it.

## Admin panel

A web panel built into `sa-server`, for running the server from a browser on a
PC or phone.

### Turn it on

1. Start the server with `start-server.cmd` or `start-server.sh`. The first
   time, your browser opens a page where you make your account. If it does not,
   open the link in the server window (`http://127.0.0.1:40120/#setup=...`) on
   the server PC. The link works once, and only until there is an owner.
2. After that the panel is at `http://127.0.0.1:40120/`.
3. Make an account for each helper under **Accounts**. They choose their own
   password the first time.

**Invite players** on the dashboard shows the address to share, and says so
when nobody gets in from the internet yet. The SARE directory checks it from
outside once a minute; hidden servers (`sv_master1 ""`) are not checked.

Lost the password, or no browser on the server? Set a password, restart, and
sign in with an empty name and that password. Remove the line again when you
have an account:

```
set adminpanel_password "choose-a-long-password"
```

`set adminpanel_endpoint "off"` turns the panel off.

### Pages

| Page | What it does |
| --- | --- |
| Dashboard | Players, processor, memory, server frame, network and ping now and for up to 7 days; why players left; starts, stops and crashes; announce, restart with chat warnings, stop. |
| Live console | Output as it happens, with filters for resource and errors; run commands. |
| Log files | Earlier console output, also from before a restart or a crash: search it, show only errors, download it. |
| Resources | State, processor time, memory and errors; start, stop, restart; why one did not start and what it needs. |
| Players, Reports, Bans, Whitelist | Details, warn, mute, kick, ban, unban, close reports. |
| Settings | The common settings, checked and saved on the line where they already are. Most apply at once; the page says which need a restart. |
| Startup order, In-game staff | `ensure` lines, and who is staff in the game. |
| server.cfg | Edit whole cfg files. Unknown commands and missing resources are pointed out before saving. |
| Accounts, Audit log | Who may do what, who is signed in, and who did what and when. |

### Roles

| Role | May |
| --- | --- |
| owner | Everything, including accounts. |
| admin | Everything except running console commands, editing files and accounts. |
| moderator | Kick, warn, mute, handle reports, ban, announce. |
| viewer | See the dashboard, players and resources. |

Owners can make more roles from ten permissions. *Run any console command* and
*edit cfg files* amount to full control of the server: give them only to people
you would give the machine to. The server checks every call; the page only
hides what would be refused.

### Files

All in `server-data/panel/`. Do not share the folder, and keep `accounts.json`
in your backups.

| File | Contents |
| --- | --- |
| `accounts.json` | Accounts and roles. Passwords are stored as Argon2id hashes. |
| `audit.jsonl` | The audit log. |
| `history.jsonl` | Measurements and events of the last 7 days. |
| `backups/` | The last 50 versions of cfg files changed in the panel. |

### Safety

- The panel is plain HTTP and listens on 127.0.0.1. From somewhere else, use an
  SSH tunnel (`ssh -L 40120:127.0.0.1:40120 user@server`) or an HTTPS reverse
  proxy that sets `X-Forwarded-Proto: https`. Use `0.0.0.0:40120` only on a
  network you trust.
- Five wrong passwords for a name lock it out from that address for 5 minutes.
  Behind a reverse proxy every visitor has the proxy's address, so limit
  sign-ins there too.
- Sessions end after 12 hours, or an hour without use.
- Passwords and keys in convars are hidden in the console and the audit log.
  Whoever may edit cfg files sees them there.

### Restarts

`restart_in <minutes> [reason]` warns players at 30, 15, 10, 5, 2 and 1 minutes
and 30 and 10 seconds, then restarts. Started with `start-server.cmd`/`.sh` the
server comes back by itself; run by hand it just stops. `restart_cancel`
calls it off.

`set sv_restartTimes "00:00 12:00 18:00"` does the same every day at those
times, also on the days when the clocks change. In the panel it is under
**Settings**, with the time zone. Good to know:

- `restart_cancel`, or *Cancel* on the dashboard, skips only the next one.
- A server that started less than 10 minutes before a time skips it, and so does
  one where staff planned a restart that comes at most an hour after it.
- It needs `start-server.cmd`/`.sh`, or something else that sets
  `SARE_SERVER_SUPERVISED=1` and starts the server again on exit code 42.
  Otherwise the times are ignored, so that the server does not stay down.
- A server update that waits for the server to be empty is installed at the
  next planned restart.

Scripts can save what they need to before a restart. The event has the name that
FiveM scripts already use:

```lua
AddEventHandler('txAdmin:events:scheduledRestart', function(data)
    if data.secondsRemaining == 60 then SaveEverything() end
end)
```

### Log files

Everything the console shows is also in `server-data/logs/`, a file for each day:

```text
2026-12-31 19:04:12 INFO  Player Ola (3) joined, license:0123abcd.
2026-12-31 19:04:40 ERROR [bank] Error in server.lua:12: attempt to index a nil value
```

Find what went wrong under **Log files** in the panel, or search for `ERROR`. A
crash of the server itself is there too, as `CRASH`, with where it happened. A
file larger than 8 MB goes on in `2026-12-31-2.log`, and all of them together
take at most about 512 MB: then the oldest go first.

The files have the licenses of players. Read a file before you share it.

## Moderation

`ensure moderation` (in every template since 0.62; add it after
`ensure chat` in older server.cfg files) gives every server:

- `/report <id> <what happened>` for players, at most one a minute. Staff
  online see it in chat right away; it is also saved.
- `/reports` and `/closereport <number>` for staff.
- `/mute <id> <minutes> [reason]` (0 = until unmuted) and `/unmute <id>`.
  A muted player's chat reaches nobody, also with chat replacements such as
  the RP chat. Mutes follow the license, so rejoining does not clear them.
- `/warn <id> <reason>` and `/warnings <id>`.
- `/modlog`: the last moderation actions (also printed on the console).
- `/staff` (Home key): an in-game menu with open reports and every player,
  to warn, mute, kick or ban. The server checks each action against the ACL
  (`command.staff` plus the action's own command).

Staff are players with `command.reports` and the other commands in the ACL;
`add_ace group.admin command allow` in the templates covers them. Data is in
the resource's KVP (`kvp/moderation.json`). Other resources can call
`exports.moderation:IsMuted(src)` and `exports.moderation:Log(text)`.

Players also have tools on their own game: `/players` lists IDs, `/block
<id>` hides that player's chat for them this session, and `/chatfilter`
hides swear words. Chat messages carry `sender = <player id>` for this; add
it in your own chat resources so blocking works there too.
