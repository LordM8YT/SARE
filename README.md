<p align="center">
  <img src="native/assets/icon.png" alt="SARE logo" width="128">
</p>

<h1 align="center">SARE</h1>

<p align="center"><strong>An open-source creator platform for multiplayer worlds, built from scratch in Rust.</strong></p>

<p align="center">
  <a href="https://github.com/LordM8YT/SARE/releases/latest"><img src="https://img.shields.io/github/v/release/LordM8YT/SARE?display_name=release&label=latest%20release" alt="Latest release"></a>
  <a href="https://github.com/LordM8YT/SARE/actions/workflows/native.yml"><img src="https://img.shields.io/github/actions/workflow/status/LordM8YT/SARE/native.yml?branch=main&style=flat&label=build" alt="Build status"></a>
  <a href="https://discord.gg/F8KwXJqw6D"><img src="https://img.shields.io/badge/Discord-Join%20the%20community-5865F2?logo=discord&logoColor=white" alt="Discord"></a>
  <a href="https://github.com/LordM8YT/SARE/releases/latest"><img src="https://img.shields.io/badge/Download-SARE-2ea44f" alt="Download SARE"></a>
</p>

SARE is a standalone game and creator platform. Players can discover and play community-made worlds, join multiplayer servers, and build their own experiences in **SARE Studio**. Creators can script gameplay, publish worlds, and run dedicated servers using the same platform.

SARE includes its own Rust runtime, client, server infrastructure, world editor, scripting environment, and content distribution workflow. It is designed to be an extensible platform where communities can create very different kinds of experiences—not just one game mode.

## Get started

**[Download the latest release](https://github.com/LordM8YT/SARE/releases/latest)**

1. Download and install **SARE**. The Windows installer installs per user and does not require administrator access.
2. Open SARE.
3. Select **SARE Testbed** from Home and press **Play**, or open **Create** to start building a world from a template.

You can try SARE's standalone worlds without installing or supplying files from another game.

Windows may display a SmartScreen warning because the installer is not currently code-signed. The Linux package is in the [latest release](https://github.com/LordM8YT/SARE/releases/latest). Mac packages come a little later than the others: take the newest [release](https://github.com/LordM8YT/SARE/releases) that has one.

## What you can do with SARE

### Play and discover worlds

- Browse worlds in **Discover**, **Home**, and **Library**.
- Install and launch community worlds directly from Discover.
- See creator attribution and visit a creator's page to find their other worlds.
- Browse featured worlds selected by the community.
- Downloaded server worlds are cached separately from your own projects and can be managed from Mods.

### Create with SARE Studio

- Build and edit 3D worlds inside SARE—no external editor is required for basic world creation.
- Use building materials for apartments, offices, warehouses, houses, shops, and other structures.
- Add water, import your own GLB vehicles, and configure their handling.
- Playtest changes immediately, with support for restarting scripts without leaving the game.
- Export worlds with creator details, version, licence, cover image, and the files needed to share them.

### Script your worlds

SARE supports both **Lua** and **JavaScript** world scripts.

- Edit scripts in Visual Studio Code with SARE API autocomplete.
- Use hot reload during Studio playtests.
- Keep scripts as normal .lua and .js files inside your world.
- Mix Lua and JavaScript scripts in the same world.

### Host multiplayer experiences

- Host or join player-run sessions.
- Connect directly over IP or use the experimental relay-based server browser and join-code flow.
- Run a separate headless dedicated server for persistent community worlds.
- Use server resources, permissions, player identities, moderation tools, queues, and whitelists.
- Store roleplay data in the built-in SQLite database using an oxmysql-compatible API.

The current player-hosted session limit is 20 players. Dedicated servers default to 20 slots and can be configured for up to 64; actual capacity depends on the server, world, scripts, and network conditions.

**Multiplayer is still evolving.** The relay and public hosting workflow are experimental, and broader testing across separate PCs and internet connections remains important. See the [multiplayer guide](docs/multiplayer.md) for the current architecture and limitations.

## Example world: SARE RP Fjordvik

SARE includes **SARE RP Fjordvik**, an original Norwegian harbour-town world built with SARE Studio. It features a town centre, harbour, shops, offices, homes, industrial areas, and locations connected to the roleplay jobs and server resources.

It is supplied as an editable world, so creators can use it as a starting point rather than treating it as a closed demo.

A second, larger world, **SARE RP Port Meridian**, is a sunny coast city of about 1.9 × 1.9 km: downtown towers round a central square, a beach with a pier, a port, villas in the hills and a dry edge of town. It is generated by the scripts in [tools/studio/meridian](tools/studio/meridian) and has its own server template, `sare-rp-meridian`.

## For server owners

A dedicated SARE server runs separately from the game client and does not need a graphics card. Server packages for Windows and Linux are published with the [latest release](https://github.com/LordM8YT/SARE/releases/latest).

- [Server setup guide](docs/server-guide.md)
- [Dedicated server configuration and API](docs/server-hosting.md)
- [Database and migrations](docs/database.md)
- [What SARE learned from FiveM, and the server roadmap](docs/fivem-comparison.md)
- [Multiplayer modes and current limitations](docs/multiplayer.md)
- [SARE Box roleplay framework](docs/sarebox.md)
- [SARE Box for FiveM developers](docs/sarebox-for-fivem-developers.md)

## For creators and developers

- [Creator handbook](docs/MODDING.md)
- [Technical developer guide](docs/developer-guide.md)
- [Build Mode / SARE Studio guide](docs/build-mode.md)
- [World scripting](docs/world-scripts.md)
- [Creating server resources](docs/creating-resources.md)
- [Content packs](docs/content-packs.md)
- [Framework compatibility](docs/framework-compatibility.md)
- [Platform roadmap](docs/PLATFORM.md)

## Development

SARE is primarily written in Rust. The native workspace contains the runtime, client, rendering, networking, server, and supporting crates.

Build the native workspace:

    cargo build --release --workspace --manifest-path native/Cargo.toml

Run the local Windows development launcher with **start-sare.cmd**, or launch the built binary from **native/target/release/**. Packaged users do not need Cargo or a Rust toolchain.

Contributions, bug reports, and technical discussions are welcome. Start with the [contribution guide](CONTRIBUTING.md) and [technical developer guide](docs/developer-guide.md). Security-sensitive reports should follow [SECURITY.md](SECURITY.md).

- [Open issues](https://github.com/LordM8YT/SARE/issues)
- [Pull requests](https://github.com/LordM8YT/SARE/pulls)
- [Discord community](https://discord.gg/F8KwXJqw6D)

## Project status

SARE is actively developed. The client, Studio, scripting, world discovery, server runtime, and multiplayer systems are functional and continue to evolve. Some services and multiplayer workflows are still experimental, and not every planned platform feature is complete.

For the latest changes, see [GitHub Releases](https://github.com/LordM8YT/SARE/releases), [what the version numbers mean](docs/versioning.md) and the [project roadmap](docs/PLATFORM.md).
