# What SARE learned from FiveM: comparison and roadmap

Written 2026-12-26 for SARE 0.63. Compared: SARE `b38783f` (0.62.1) and
[citizenfx/fivem](https://github.com/citizenfx/fivem) `7ed0acb` (2026-12-17).

## Rules for this work

FiveM's source is public, but most of it is **not** open source. Its root
`LICENSE` is Take-Two's Rockstar Creator Platform License Agreement. Only
listed folders (`code/client/shared/`, `code/client/citicore/`, `code/tools/`,
`code/components/citizen-*/` and a few more) are LGPL v2, and third-party parts
have their own licenses. SARE is MIT, so **no FiveM code is in SARE, from any of
its folders**: SARE takes ideas about how a platform can work and writes its own
implementation. Contributors should do the same. Script function names that
creators already know (`TriggerEvent`, `PerformHttpRequest`) are kept so their
own scripts are easy to move.

SARE does not depend on GTA, RAGE or any game's files here.

## Comparison

**Done** marks what came with 0.63.

### Resources

| | SARE | FiveM | Gap |
| --- | --- | --- | --- |
| Lifecycle | One Lua state per resource; start, stop and restart live, dependents included | A component-based resource manager with several script runtimes | None that creators notice |
| Dependencies | Names, `provide`, versions of SARE | Also server build and game build | **Done:** `/sare:0.63` |
| A script that hangs | Froze the server | Watchdog and per-resource monitor | **Done:** `sv_scriptTimeout` |
| Finding what is slow | Nothing | `resmon`, profiler | **Done:** `resmon`, `profiler`, warning on long stops |
| Changing scripts while running | `restart` by hand | `restart` by hand, or tools | Watch files and restart (roadmap 1) |
| Errors in file patterns | A pattern that matches nothing is silent on the client side | Warning | Small fix (roadmap 1) |
| Isolation | Server scripts have all of Lua, `io` and `os` included: they can do what the server's user can | Newer rules limit file access between resources | Roadmap 4. Until then: run only scripts you trust, as a user of their own (the VPS script does) |

### Networking

| | SARE | FiveM | Gap |
| --- | --- | --- | --- |
| Movement and entities | UDP with TCP fallback, only what is near and changed, 128 players | OneSync, many more players | Different scale; measure first |
| Large events | 4 KiB, then refused | Split and put together again | **Done:** 256 KiB |
| Floods | Discarded in silence; a burst could end the connection | Rate limits per kind, set by the owner | **Done:** discarded and reported, bursts fixed. Owner-set limits are not needed yet |
| Slow transfer of big data | Sent at once | Paced to a given speed | Roadmap 5 |
| State bags | Replicated | Replicated, with owner rules | None that creators notice |
| Encryption, signed identity | Yes, checked at join | Through its own accounts | SARE needs no central account |

### Server operation

| | SARE | FiveM | Gap |
| --- | --- | --- | --- |
| Web administration | One password, simple tabs | txAdmin, a separate program | **Done:** [admin panel](server-hosting.md#admin-panel) with accounts, roles, audit log, history, settings and cfg editing, inside the server |
| History and crashes | None | In txAdmin | **Done:** 7 days |
| Scheduled restarts | `restart_in` | Daily schedule in txAdmin | Roadmap 2 |
| Log files | Console only | Files | Roadmap 2 |
| Metrics for other tools | None | Prometheus endpoint | Roadmap 6 |
| Web requests from scripts | None | `PerformHttpRequest` | **Done**, with a host list (`sv_httpAllow`) |
| Database | SQLite built in | Community resources | SARE is ahead |
| Updates | Installs itself while empty | By hand | SARE is ahead |

### Developers

| | SARE | FiveM | Gap |
| --- | --- | --- | --- |
| Autocomplete | World scripts have it; server and client resources do not | Generated from the function documentation | Roadmap 3 |
| Function reference | Written by hand | Generated | Roadmap 3 |
| Languages | Lua (server, client), Lua and JavaScript (worlds) | Lua, JavaScript, C# | No demand seen yet |

### Discovery and community

| | SARE | FiveM | Gap |
| --- | --- | --- | --- |
| Server list | `community/servers.json`, asked directly | Central master list | Fine at today's size |
| Server card | Description, tags, language, rules, Discord | Also icon and banner | Roadmap 5 |
| Worlds and assets | Discover and marketplace in the client | External sites | SARE is ahead |
| Known bad resources | Risky calls are pointed out in the marketplace | Advisories | Roadmap 6 |

## Roadmap

In order of value for the work. Sizes: S is up to a day, M a few days, L more.

### 1. Shorter loop for script authors (S)

Watch the files of started script resources and restart a resource when it
changes, only with `sv_devMode` on. Warn about file patterns that match nothing.

- Depends on: nothing.
- Test: change, add and delete a file; several saves close together give one
  restart; a script with an error starts again after the fix; nothing happens
  with the setting off.

### 2. Servers that look after themselves (M)

Daily restart times in the panel, using `restart_in` and its warnings. Console
output in dated files that are deleted after a set number of days.

- Depends on: the panel and its settings (done).
- Test: times across midnight and daylight saving; no second restart after a
  quick start; files change at midnight; the disk is full.

### 3. Autocomplete and a complete function reference (M)

One description of every server and client function, from which the VS Code
definitions and the documentation are made, as world scripts already have.

- Depends on: nothing. Makes 5 easier.
- Test: a test compares the description with the functions a real Lua state
  has, so that a new function without a description fails.

### 4. Permissions for resources (M)

Let an owner say what a downloaded resource may do: start programs, use files
outside its own folder, make web requests, run console commands. The panel shows
and changes it.

- Depends on: the ACL (exists). `sv_httpAllow` becomes one of the
  rules; alone it does not hold a harmful script back, because `os.execute` can
  reach the internet too.
- Test: each function refused and allowed; `../` and links in paths; calls
  through another resource's exports; existing servers work unchanged.

### 5. Paced transfers and better server cards (M)

`TriggerLatentClientEvent` keeps to the speed it is given, so a large event does
not delay the others. Server icon and banner, small and checked for size.

- Depends on: large events (done); a client release for the pictures.
- Test: a 256 KiB event next to movement on a poor line (`sa_net::conditioner`);
  pictures that are too big or broken.

### 6. When there are more servers (S each)

A metrics endpoint for Prometheus, off by default. A signed list of resources
known to be harmful that the server checks at start.

- Depends on: demand. The list needs someone to look after it.
- Test: the numbers match the panel; the server starts without the list.

### Not planned

- NUI (web pages from resources in the game): SARE's script UI covers the same
  needs without running a browser for every resource.
- A separate administration program: the panel is in the server, so there is
  nothing extra to install. It cannot start a server that is down; the start
  script or systemd does that.
- C# scripts, and more than 128 players, until servers ask for them.
