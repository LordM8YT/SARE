# Building a standalone multiplayer game on SARE

This guide is for teams using SARE as the foundation for their **own game**:
a new world, original assets, custom gameplay and a persistent multiplayer
server. It is not a guide to making a GTA or FiveM server, and it does not
assume that every planned SARE platform feature already exists.

The short version: start with SARE's existing runtime, content packs, dedicated
server and Lua resource system. Build the game as its own project. Extend SARE
Core only when a capability is genuinely missing from the platform.

## 1. What "standalone" means in SARE

There are three separate things. Do not treat them as interchangeable:

| Layer | What it means today |
| --- | --- |
| **Standalone client world** | A content pack can run without a San Andreas installation. It uses an original glTF world and SARE's runtime. |
| **Dedicated multiplayer server** | `sa-server` runs headlessly without GTA files, a GPU or Steam. It hosts Lua resources, player sessions, permissions and persistent server data. |
| **A complete standalone multiplayer game** | A finished game experience with its own world pipeline, characters, vehicles, audio, authoritative simulation, asset delivery and gameplay systems. This is the larger platform goal; not every part is complete today. |

A standalone content pack is already useful for building and testing a world.
It does **not**, by itself, prove that every content-pack feature can already
be selected, distributed and streamed by a dedicated multiplayer server.
Check the current server/map workflow before committing to that architecture.

## 2. Start with the existing creator workflow

You do not need to fork the engine to make your first playable world.

1. Install a current SARE build from the [latest releases](https://github.com/LordM8YT/SARE/releases/latest).
2. Read the [creator handbook](MODDING.md).
3. Create a world in Build Mode, or generate a starter pack:
   ```bash
   python tools/new-resource.py my-game-world --type world
   ```
4. Open the generated `content/my-game-world/` pack and replace or extend
   `world.glb` in Blender or another glTF 2.0 tool.
5. Set the spawn point and pack metadata in `content.json`.
6. Test locally with the launcher, then run the standalone probe:
   ```bash
   cargo run -p sa-runtime -- --probe-standalone --content my-game-world
   ```

The content-pack format, coordinate system, collision naming, supported
materials, characters and vehicles are documented in
[Content packs](content-packs.md). Build Mode controls are in
[Build Mode](build-mode.md).

**Important current boundary:** content packs are loaded as whole worlds.
Do not assume large-world cell streaming, seamless world partitioning or
unlimited map sizes. Keep early test maps small and profile them.

## 3. Use a dedicated server for persistent multiplayer

For a persistent community game, start with the dedicated server rather than
building a new networking stack.

- Follow [Running a SARE server](server-guide.md).
- Use the full [dedicated-server configuration and API reference](server-hosting.md).
- Keep game-specific logic in separate Lua resources under
  `server-data/resources/[local]/` or an appropriately named category.
- Store persistent player and game data in the built-in SQLite database.
  See [Server database](database.md).
- Use ACL permissions, signed player identity, moderation and server backups
  from the existing server implementation.

The server is already independent of GTA installation files. However, the
current world/content distribution path has boundaries: the standalone plan
tracks server-selected content packs and pack delivery as work still to do.
For a multiplayer map, follow the currently supported server map/resource
workflow (the SARE RP Town template is an existing example); do not assume
that a local `content/` pack is automatically a server-managed world.

## 4. Build gameplay as resources, not engine forks

A game-specific system should normally be a resource, not a modification to
SARE Core. Examples:

- player identity extensions, character progression and permissions;
- jobs, factions, missions, shops, economy and inventories;
- vehicles as game entities and vehicle ownership;
- interaction points, doors, lifts, checkpoints and minigames;
- server-side validation, persistence and admin commands;
- client UI and presentation.

Start from the examples shipped under `server-data/resources/[examples]/`.
They demonstrate shared libraries, a framework-style core, jobs, vehicles,
instances and networking. The [framework compatibility guide](framework-compatibility.md)
and [SARE Box guide](sarebox.md) explain the existing framework patterns.

Keep important decisions on the server. Treat client events, client state,
coordinates, inventory requests and money changes as untrusted input. Validate
permissions, distance, ownership, cooldowns and state transitions server-side.
Never let a client decide its own balance, rewards or admin rights.

For UI and client-side features, see [Client scripts](client-scripts.md).
For in-world behaviour, see [World scripts](world-scripts.md).

## 5. Vehicles and physics

SARE has its own vehicle handling model and a documented set of tunable
values. Read [Vehicle dynamics](vehicle-dynamics.md) before designing a
vehicle system around it.

Current boundaries matter:

- The current vehicle simulation is client-simulated, not fully server-authoritative.
- Shared vehicle collision impulses and independent wheel/body simulation are
  not complete.
- The handling model is an original SARE approximation; it is not GTA IV,
  GTA V or another game's physics engine.
- A vehicle model, handling profile and a persistent owned-vehicle system are
  three different pieces of work.

Prototype one vehicle on a small test track first. Measure handling, collision,
network behaviour and performance before building a large vehicle catalogue.
If the game requires server-authoritative driving or shared physical collisions,
treat that as an engine capability gap and scope it separately.

## 6. Multiplayer: design around what is actually synchronized

Read [Multiplayer](multiplayer.md), [Multiplayer 2.0](multiplayer-2.md) and
the [server safety plan](server-safety-plan.md) before choosing a gameplay
architecture.

The exact synchronization set changes as SARE develops. At the time this guide
was written, do not assume that all of the following are shared between
players:

- arbitrary NPCs or ambient traffic;
- every weapon, damage or interaction state;
- vehicle-to-vehicle and player-to-vehicle physical collisions;
- every animation, prop or world effect;
- server ownership and migration for every simulated entity.

Build a small two-player test early. Test join, leave, reconnect, late join,
different latency, resource restart and server restart. A feature that works
in a local single-player test is not automatically networked.

## 7. Security and anti-cheat

SARE already has useful security foundations, including signed per-server
player identity, encrypted connections, bounded packets, event rate limits,
sandboxed client scripts, resource hash checks, ACLs and movement checks.
These are layers, not a guarantee that a game is cheat-proof.

In particular, client-simulated movement and vehicle physics limit what the
server can independently verify. A game's economy, inventory, rewards,
vehicle ownership, permissions and mission outcomes should be server-owned.
Do not trust a client-reported result simply because the connection is signed
or encrypted.

Use the [server safety plan](server-safety-plan.md) as the current status
reference. Report concrete exploit scenarios with a reproducible test rather
than assuming that an anti-cheat feature exists because another platform has it.

## 8. A sensible first playable milestone

Avoid starting with a whole city, dozens of vehicles and a complete RP
framework. Prove one vertical slice:

1. **One small original map** with a clear spawn point and working collision.
2. **One player character** and a reliable movement loop.
3. **One vehicle** with a tested handling profile, if driving is central.
4. **One multiplayer activity** that two or more players can complete together.
5. **One persistent system**, such as player progression or owned property,
   stored through the server database.
6. **One admin/moderation workflow** for operating the test server.
7. **A repeatable test** for reconnects, server restarts and invalid client input.

Only expand the map, content catalogue and player count after this slice is
stable. This makes missing engine capabilities visible while they are still
small enough to isolate.

## 9. When should a feature go into SARE Core?

Use this rule of thumb:

| Put it in the game project | Propose it for SARE Core |
| --- | --- |
| A particular job, faction, economy or mission | A missing general-purpose server API |
| Game-specific UI, maps, models and progression | A reusable world, physics, networking or asset capability |
| Rules unique to one community | A security or stability fix affecting all servers |
| A custom framework built on supported exports | A change needed by multiple independent games |

Keep the game project independently buildable and versioned. If a Core change
is needed, make a focused proposal or pull request with the use case, API
shape, tests and documentation. A game should not need private engine patches
for ordinary gameplay systems.

## 10. Original content and clean-room rules

SARE can be inspired by genres and game design patterns, but a new standalone
game must use content and implementation it has the right to distribute.

- Create original maps, models, sounds, animations, names and UI, or use assets
  with licences that allow the intended distribution.
- Keep source files and licence/attribution information with the assets.
- Do not commit Rockstar game files, extracted assets, converted Rockstar
  content, game executables, decompiled code or memory offsets.
- Do not port cheats, trainers or memory manipulation from SA-MP/GTA projects.
- Treat third-party code according to its actual licence; do not assume that
  open source automatically means unrestricted commercial use.

See [AGENTS.md](../AGENTS.md) and the repository's clean-room documentation
before importing external code or assets.

## 11. Useful reference map

| If you need to… | Start here |
| --- | --- |
| Understand the whole creator workflow | [Creator handbook](MODDING.md) |
| Build a standalone world | [Content packs](content-packs.md) and [Build Mode](build-mode.md) |
| Start a persistent server | [Server guide](server-guide.md) |
| Find server APIs and configuration | [Dedicated server](server-hosting.md) |
| Store player/game data | [Server database](database.md) |
| Create client gameplay and UI | [Client scripts](client-scripts.md) |
| Create world interactions | [World scripts](world-scripts.md) |
| Tune cars | [Vehicle dynamics](vehicle-dynamics.md) |
| Understand multiplayer limits | [Multiplayer 2.0](multiplayer-2.md) |
| Understand security status | [Server safety plan](server-safety-plan.md) |
| Understand the longer standalone goal | [Standalone plan](STANDALONE.md) |

This guide describes the current repository as it is, not a promise that every
feature above is complete. Recheck the linked implementation guides when
planning a release or committing to a technical dependency.
