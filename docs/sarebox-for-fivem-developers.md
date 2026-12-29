# SARE Box for FiveM developers

If you have written resources for Qbox or QBCore, you already know most of
SARE Box: a resource with an `fxmanifest.lua`, a player object with
`PlayerData`, exports on the core, jobs with grades, and `oxmysql`. The names
and arguments below follow [Qbox](https://github.com/Qbox-project/qbx_core).
SARE Box is its own code, not a port, so Qbox resources do not run unchanged:
this page shows what is the same and what to change.

Qbox itself runs on SARE too, as a framework of its own in place of SARE Box: see
[qbx_core_sare](https://github.com/LordM8YT/qbx_core_sare/blob/main/sare/README.md).

## A first resource

```lua
-- resources/[local]/tips/fxmanifest.lua
fx_version 'cerulean'
game 'common'
dependency 'sarebox'
server_script 'server.lua'
client_script 'client.lua'
```

```lua
-- server.lua
RegisterCommand('tip', function(source)
  if exports.sarebox:RemoveMoney(source, 'cash', 5, 'tip') then
    exports.sarebox:Notify(source, 'Thanks!', 'success')
  end
end, false)
```

```lua
-- client.lua
RegisterCommand('myjob', function()
  local job = exports.sarebox:GetPlayerData().job
  exports.sarebox:Notify(('%s, %s'):format(job.label, job.grade.name))
end, false)
```

Add `ensure tips` to `server.cfg` after `ensure [sarebox]`, or type it in the
server console.

## Server exports

Write `exports.sarebox` where you wrote `exports.qbx_core`. An *identifier* is
a server ID, or the citizen ID of a player who is online.

| Export | Gives |
| --- | --- |
| `GetPlayer(identifier)`, `GetPlayerByCitizenId(citizenid)` | the player object, or `nil` |
| `GetQBPlayers()` | `{ [source] = player }` |
| `GetPlayersData()` | a list of `PlayerData` |
| `GetSource(citizenid or license)` | the server ID, or `0` |
| `AddMoney`, `RemoveMoney`, `SetMoney` `(identifier, 'cash' or 'bank', amount, reason)` | `true`, or `false` when refused |
| `GetMoney(identifier, account)` | the balance |
| `SetMetadata(identifier, key, value)`, `GetMetadata(identifier, key)` | |
| `SetJob(identifier, name, grade)` | `true` or `false` |
| `SetJobDuty(identifier, onDuty)` | |
| `GetJob(name)`, `GetJobs()` | the job, or all jobs |
| `CreateJob(name, job)`, `CreateJobs(jobs)` | `true`, or `false` and why (also as `AddJob`, `AddJobs`) |
| `SetGang(identifier, name, grade)`, `GetGang(name)`, `GetGangs()` | as for jobs |
| `CreateGang(name, gang)`, `CreateGangs(gangs)` | `true`, or `false` and why |
| `SetCharInfo(identifier, key, value)` | |
| `GetGroups(identifier)` | the job and gang: `{ police = 2, harbour = 0 }` |
| `HasGroup(identifier, filter)` | filter: `'police'`, `{ 'police', 'ambulance' }` or `{ police = 2 }` (lowest grade) |
| `GetDutyCountJob(name)`, `GetDutyCountType(type)` | how many are on duty, and a list of their server IDs |
| `Notify(source, text, type, duration, title)` | |
| `Save(identifier)` | |

`exports.sarebox:GetCoreObject()` works as in QBCore:
`Core.Functions.GetPlayer(source).Functions.AddMoney('cash', 50)`.

On the client: `GetPlayerData()`, `HasGroup(filter)`, `GetGroups()`,
`Notify(text, type, duration, title)`, and SARE Box's own `AddMenuOption` for
a line in the F1 menu.

## PlayerData

| Field | Same as Qbox? |
| --- | --- |
| `source`, `citizenid`, `license`, `name` | yes |
| `money.cash`, `money.bank` | yes; there is no `crypto` |
| `job.name`, `label`, `type`, `onduty`, `isboss`, `payment`, `grade.level`, `grade.name` | yes |
| `metadata` | yes, but it starts empty: no hunger, thirst or stress |
| `position` | `x`, `y`, `z`, `heading` instead of a `vector4` |
| `charinfo.firstname`, `lastname`, `birthdate`, `gender` | yes; `gender` is 0 male, 1 female, 2 other. No `birthdate` until the player has made a character. No `nationality`, `phone` or `account` |
| `gang.name`, `label`, `isboss`, `grade.level`, `grade.name` | yes; `none` when not in one |
| `jobs`, `gangs`, `items` | not yet |

`Player(source).state` has `cash`, `bank`, `job`, `gang` and `citizenid`.

## Jobs

The same table as in Qbox's `shared/jobs.lua`, with grades from 0:

```lua
exports.sarebox:CreateJob('fisher', {
  label = 'Fisher', type = 'boat', defaultDuty = false, offDutyPay = false,
  grades = {
    [0] = { name = 'Deckhand', payment = 40 },
    [1] = { name = 'Captain', payment = 90, isboss = true },
  },
})
```

Keep a job in its own resource and create it when the resource starts: that
is what `sare_job_police` and the other `sare_job_*` resources do, with
places in `Config.Locations`. `tools/new-resource.py <name> --type rp-job`
makes one for you ([guide](MODDING.md#6b-your-own-rp-job)).

## Events

| Qbox / QBCore | SARE Box | Arguments |
| --- | --- | --- |
| `QBCore:Server:OnPlayerLoaded` | `sarebox:server:playerLoaded` | `player` (Qbox: `source`) |
| `qbx_core:server:playerLoggedOut` | `sarebox:server:playerLoggedOut` | `source, citizenid` |
| `QBCore:Server:OnMoneyChange` | `sarebox:server:moneyChanged` | `source, account, change, reason` (the change is negative when money is removed) |
| `QBCore:Server:OnJobUpdate` | `sarebox:server:onJobUpdate` | `source, job` |
| `QBCore:Server:OnGangUpdate` | `sarebox:server:onGangUpdate` | `source, gang` |
| `QBCore:Server:SetDuty` | `sarebox:server:setDuty` | `source, onDuty` |
| `QBCore:Client:OnPlayerLoaded` | `sarebox:client:playerLoaded` | `PlayerData` |
| `QBCore:Player:SetPlayerData` | `sarebox:client:setPlayerData` | `PlayerData` |
| `QBCore:Client:OnJobUpdate` | `sarebox:client:onJobUpdate` | `job` |
| `QBCore:Client:OnGangUpdate` | `sarebox:client:onGangUpdate` | `gang` |
| `QBCore:Client:SetDuty` | `sarebox:client:setDuty` | `onDuty` |

## Where things are

| You look for | In SARE |
| --- | --- |
| `qbx_core` | `[sarebox]/sarebox_core` (`dependency 'sarebox'`) |
| `ox_lib` menus, input, progress and notifications | the built-in [`UI`](client-scripts.md) with the same fields: `UI.registerContext`, `UI.notify`, ... |
| `oxmysql` | the same API (`MySQL.query.await`, ...) on [SQLite](database.md) |
| `ox_inventory` | the same, from version 0.74.0, but for weapons; SARE RP has a smaller one of its own, `[sare-rp]/sare_rp_inventory` |
| `qbx_vehicleshop`, `qbx_garages` | `[sare-rp]/sare_rp_vehicles` |
| `qbx_police`, `qbx_ambulancejob` | `[sare-rp]/sare_job_police`, `sare_job_ems` |
| Scripts with a web page (`ui_page`, NUI) | the same; see [the differences](#scripts-with-their-own-ui) |
| `pma-voice` | the same, from version 0.84.0; without it players hear each other within [`sv_voiceRange`](server-hosting.md#servercfg) |
| `ox_target` | the same, from version 0.80.0; SARE RP uses a [place with a key](../server-data/resources/[sare-rp]/README.md) and the `UI` menus |
| txAdmin | the [admin panel](server-hosting.md#admin-panel) in the server |
| `sets`, `ensure`, `add_ace` in `server.cfg` | the same |

What FiveM natives SARE has, and what a whole framework would still need, is
in [framework compatibility](framework-compatibility.md).

## Scripts with their own UI

Scripts that draw their own web page (`ui_page`, FiveM's NUI) work in SARE from
version 0.70.0, without changes to the page:

- `SendNUIMessage`, `SetNuiFocus`, `SetNuiFocusKeepInput`, `IsNuiFocused`,
  `RegisterNUICallback` and `RegisterNuiCallbackType`.
- In the page: `GetParentResourceName()`, requests to `https://<resource>/<name>`
  and files from `https://cfx-nui-<resource>/` and `nui://<resource>/`.

The rest of the script must run too. A phone or an inventory often uses GTA V
functions that SARE does not have; the F8 console names the first one it misses.
[Framework compatibility](framework-compatibility.md) lists what is there.

What is different from FiveM:

- The first time, the game asks the player to download a browser (Electron,
  about 120 MB, once). Someone who says no still plays, without those screens,
  and `SetNuiFocus` does not take their mouse.
- List every file of the page under `files` in `fxmanifest.lua`. One file can be
  8 MB and all of a resource's files 64 MB. Players keep them until they change.
  They download beside the game at about 1 MB a second, so a large page opens a
  few seconds after the first join.
- With `SetNuiFocusKeepInput(true)` the game hears the keys that move the player
  or their car, and E, F, G, Q and V. SARE's own menu keys stay with the page.
  Turn it off while the player types, as in FiveM.
- A page reaches its resource, other resources' pages and these sites, for fonts
  and libraries: Google Fonts and Hosted Libraries, cdnjs, jsDelivr, unpkg,
  jQuery, Font Awesome and the Bootstrap CDN. Other sites and WebSockets are
  blocked, and the F8 console says which one a page asked for.
- The page may be ready before the resource's scripts. A request waits for its
  `RegisterNUICallback` for up to 10 seconds after the resource has started.
- `ui_page` must be a file in the resource, not an address on the internet.
- Pages have no microphone or camera, and forget what they store when the player
  leaves the server.
- F8 always opens the console, and holding Esc for a second and a half gives the
  player the mouse back, whatever the page does.

A page is a browser running beside the game. For a menu, a question or a
message, the built-in [`UI`](client-scripts.md#script-ui) is lighter and needs
no download.

## Coming next

1. More than one job per player.
2. `GetOfflinePlayer` and changes to players who are offline, hooks
   (`registerHook`) and `CreateUseableItem`.
3. More than one character per player, with a selection screen.
4. An optional bridge that answers to `qb-core` names and events.
