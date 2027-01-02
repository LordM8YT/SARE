# SARE developer guide

This guide is for people who want to work on SARE itself: the Rust runtime, client, server, launcher, editor, scripting systems, networking or supporting tools.

If you want to create a world, mod or server resource rather than change the platform, start with the [creator handbook](MODDING.md).

## 1. Understand the project

SARE is a standalone game and creator platform built primarily in Rust. The native workspace contains multiple crates rather than one monolithic application. The workspace manifest is [`native/Cargo.toml`](../native/Cargo.toml).

The current workspace members are:

| Crate | Responsibility (high-level) |
| --- | --- |
| `assets` | Asset and content loading support |
| `audio` | Audio systems |
| `scene` | Scene and world representation |
| `script` | World scripting support |
| `runtime` | Shared runtime functionality |
| `net` | Networking primitives and transport |
| `server` | Server runtime and server-side behaviour |
| `client` | Player/client application |
| `launcher` | Launcher application |
| `lua` | Lua integration and runtime support |
| `editor` | SARE Studio / Build Mode |
| `mcp` | Creator bridge / MCP integration |

This table is an orientation aid, not a complete dependency map. Check each crate's source and `Cargo.toml` before deciding where a change belongs. Some features cross crate boundaries.

Other important repository areas include:
- `docs/`: user, creator, server and platform documentation.
- `tools/`: development and content helper scripts.
- `content/`: example and bundled content packs.
- `server-data/`: example server data and resources.
- `native/`: Rust workspace and native application code.

## 2. Set up and build

Install Git and a Rust toolchain suitable for the workspace. Check the root and native manifests, CI workflow and platform-specific notes for the current toolchain and system dependencies.

From the repository root:

```sh
cargo check --workspace --manifest-path native/Cargo.toml
cargo build --release --workspace --manifest-path native/Cargo.toml
```

Run tests with:

```sh
cargo test --workspace --manifest-path native/Cargo.toml
```

For local iteration, use the development launcher documented in the root README when working on the Windows client. Do not assume that a launcher script, packaged binary or platform-specific dependency exists on every operating system.

Build artifacts are written under Cargo's target directory. Do not commit generated build output.

## 3. Find the right documentation

| If you are changing… | Read first |
| --- | --- |
| World creation and editor behaviour | [SARE Studio / Build Mode](build-mode.md) |
| Lua or JavaScript world scripts | [World scripts](world-scripts.md) |
| Server-side resources and APIs | [Creating resources](creating-resources.md), [server hosting](server-hosting.md) |
| Multiplayer and transport | [Multiplayer guide](multiplayer.md) |
| Database behaviour | [Database guide](database.md) |
| Dedicated server configuration | [Server guide](server-guide.md), [server hosting](server-hosting.md) |
| Native assets and mod formats | [Native mods](native-mods.md), [content packs](content-packs.md) |
| Framework compatibility | [Framework compatibility](framework-compatibility.md) |
| Product direction and planned work | [Platform roadmap](PLATFORM.md) |

The documentation is distributed by topic. If you discover a mismatch between docs and implementation, please report it or submit a correction as part of your change.

## 4. Choose a change boundary

Before editing, trace the behaviour from its entry point through the relevant crate(s). Search for:
- the user-facing command, UI action or configuration key;
- the type or API that represents the data;
- the code that loads, validates or serializes it;
- the runtime or server path that consumes it;
- tests and examples that exercise it.

Prefer a small change at the narrowest correct layer. If a change needs coordinated updates across crates, explain the dependency in the PR.

Do not infer that a feature is implemented just because a type, configuration field or UI control exists. Follow the path to the actual runtime behaviour.

## 5. Testing expectations

Choose checks based on the risk of the change:

| Change | Minimum useful validation |
| --- | --- |
| Documentation only | Check links, commands, names and examples against current files |
| Rust logic | Relevant crate tests, then workspace check where practical |
| Serialization or content format | Valid and invalid input tests; compatibility with existing examples |
| Networking or multiplayer | Local test plus separate client/server or multi-machine test when possible |
| Rendering, input or editor UI | Build plus manual test in the affected application |
| Scripting/runtime API | Script/resource example that exercises the public behaviour |
| Server persistence/database | Migration and restart tests, including existing data where applicable |

Record the exact checks in the PR. If a test cannot be run, say why. Do not claim cross-platform or multiplayer compatibility without testing it.

## 6. Public interfaces and compatibility

Changes to these areas deserve extra care:
- world and content-pack formats;
- resource manifests and resource lifecycle;
- Lua and JavaScript APIs;
- server configuration and database schema;
- network messages, protocol assumptions and identity;
- save data, caches and user settings.

For a potentially breaking change, document:
1. what existing behaviour or data is affected;
2. whether old content/configuration continues to work;
3. whether migration or fallback handling is required;
4. how mixed client/server versions behave, if relevant;
5. how the change can be rolled back.

Update the corresponding guide and examples. Avoid documenting an aspirational API as available until the implementation and validation support that claim.

## 7. Security and trust boundaries

Treat downloaded content, user-created worlds, resource manifests, scripts, network messages and server configuration as untrusted inputs. Validate lengths, paths, identifiers and types at boundaries. Avoid path traversal, unsafe deserialization assumptions, accidental privilege escalation and leaking secrets into logs.

Do not commit credentials, private keys, access tokens, user data or proprietary game files. Report security-sensitive issues privately using the process in [SECURITY.md](../SECURITY.md), rather than publishing exploit details in a public issue.

## 8. Pull request quality

Before opening a PR:
- run formatting and relevant checks;
- inspect `git diff` for accidental files and unrelated changes;
- add/update tests where practical;
- update docs and examples;
- describe validation honestly;
- call out limitations and compatibility concerns.

See [CONTRIBUTING.md](../CONTRIBUTING.md) for the contribution workflow and review checklist.

## 9. Current status is not a promise

SARE is actively developed. Individual subsystems have different levels of completeness, and some multiplayer and hosting workflows remain experimental. Use the current implementation, tests and specific subsystem docs as the source of truth. The [platform roadmap](PLATFORM.md) describes direction, not a guarantee that every item is implemented or scheduled.
