# Contributing to SARE

Thank you for helping build SARE. Contributions from people outside the core team are welcome: code, documentation, testing, bug reports, world/content examples and focused improvements all matter.

SARE is a standalone game and creator platform built primarily in Rust. Before changing code, identify which part of the platform owns the behaviour and check the relevant documentation. A small, well-scoped pull request is easier to review and safer to integrate than a broad rewrite.

## Before you start

1. Read the [README](README.md) for the project overview and current status.
2. Read the [developer guide](docs/developer-guide.md) for the repository layout, build entry point and subsystem map.
3. Check [open issues](https://github.com/LordM8YT/SARE/issues) and existing pull requests to avoid duplicating work.
4. For user-facing creator or server changes, read the relevant guide linked from the README.
5. If a change affects an API, file format, network protocol, scripting behaviour or compatibility, describe the intended compatibility impact in the issue or PR before implementation.

If you are unsure where a change belongs, open an issue with the problem and a short proposed approach first. You do not need to ask permission for a small documentation correction or a clearly scoped bug fix.

## Ways to contribute

- **Bug reports:** include the SARE version, operating system, reproduction steps, expected behaviour, actual behaviour and relevant logs.
- **Documentation:** fix outdated instructions, add examples, clarify limitations and document behaviour that is currently only discoverable from source code.
- **Code:** fix a reproducible bug, improve a subsystem, add tests or implement a well-defined feature.
- **Content and examples:** create worlds, resources, scripts and examples that demonstrate supported workflows.
- **Testing:** validate releases and multiplayer behaviour across different machines, operating systems and network conditions. Report what you tested and what you could not test.

## Development setup

SARE's native workspace is in `native/` and uses Cargo.

Prerequisites:
- Git.
- A Rust toolchain compatible with the workspace's `native/Cargo.toml` and the installed Rust components required by the project.
- Platform build dependencies required by the native crates (these can vary by operating system).

Build the native workspace from the repository root:

```sh
cargo build --release --workspace --manifest-path native/Cargo.toml
```

For a faster compile check while iterating:

```sh
cargo check --workspace --manifest-path native/Cargo.toml
```

Run the workspace tests:

```sh
cargo test --workspace --manifest-path native/Cargo.toml
```

Some tests or workflows may require a running client, server, assets, platform libraries or multiple machines. A successful compile is not proof that a multiplayer or graphics change works end-to-end. State clearly which commands and manual checks you ran.

The repository also contains scripts and content outside the Rust workspace. Follow the specific guide for the subsystem you are changing; do not assume every folder is compiled by Cargo.

## Making a change

1. Create a focused branch from the current `main`.
2. Keep the change limited to one logical improvement where practical.
3. Follow the surrounding code's conventions instead of introducing a new style without a reason.
4. Add or update tests when behaviour changes and a test seam exists.
5. Update the relevant documentation when commands, configuration, APIs, formats, limitations or user-visible behaviour change.
6. Run the most relevant checks and inspect your own diff before opening a PR.

Suggested branch names: `fix/<short-description>`, `feat/<short-description>`, `docs/<short-description>`, or `test/<short-description>`.

## Pull request checklist

A good PR should explain:
- **What** changed.
- **Why** the change is needed.
- **How** it was implemented, including important design choices.
- **How it was tested**, with exact commands and manual scenarios.
- **Compatibility impact**, including migration or configuration changes where relevant.
- **Known limitations** and follow-up work that is intentionally not included.

Link the issue the PR addresses when one exists. Include screenshots, logs or short recordings for visual or interactive changes where useful. Keep unrelated formatting or refactors out of the diff.

Do not mark a feature as fully supported based only on a static analysis or a successful build. Distinguish compile-time validation, unit tests, local manual testing and cross-machine testing.

## Design and compatibility expectations

- Prefer explicit, documented interfaces over hidden coupling between crates or resources.
- Avoid breaking existing worlds, content packs, scripts, server configurations and save data without a deliberate migration plan.
- Treat network-facing input, downloaded content, manifests and scripts as untrusted.
- Do not silently change file formats, IDs, defaults or protocol semantics.
- Keep platform-specific code isolated and document platform limitations.
- Avoid adding large dependencies for functionality that can reasonably use existing project facilities.
- Never commit secrets, credentials, private keys, personal data, generated build output or proprietary game assets.

For architectural changes, record the problem, alternatives and consequences in the PR description. A separate architecture decision record may be appropriate for decisions that will shape future work.

## Scope and community contributions

SARE is an open creator platform. Community-made worlds, resources, tools and integrations are encouraged, but a community contribution is not automatically part of the supported core platform.

The GTA-related portion of SARE is not currently an officially maintained development priority. Contributions in that area are made at the contributor's own responsibility and may be considered for inclusion, but should not be represented as receiving official support or guarantees.

Do not bundle unrelated third-party code or assets without checking their licence and compatibility. Include attribution and licence information where required.

## Communication

Use GitHub issues for actionable bugs and proposals, and pull requests for concrete changes. The [SARE Discord](https://discord.gg/F8KwXJqw6D) is useful for discussion, but important technical decisions and reproducible details should be captured in GitHub so future contributors can find them.

Be respectful, assume good intent, and review the work rather than the person. Maintainers may ask for changes, clarification or a narrower scope before merging.
