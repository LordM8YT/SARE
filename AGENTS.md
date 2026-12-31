# Project communication

- Write all changelogs and release notes in English.
- Keep all built-in player-facing UI labels, hints and error messages in English.
- Keep Discord changelogs short and focused on the most important player-facing changes.
- Distinguish verified changes from builds or hardware testing that are still pending.
- Before pushing changes, use Ponytail Review and resolve any must-fix findings.

# Versioning

Full rules: `docs/versioning.md`.

- PATCH for fixes (`0.99.0` → `0.99.1`), MINOR for new functionality (`0.99.0` → `0.100.0`), MAJOR for breaking changes. Before 1.0, MAJOR stays 0 and breaking changes raise MINOR.
- Versions belong to releases, not to commits or pull requests. A normal pull request leaves the version alone and adds a line under `Unreleased:` in `docs/client-release-notes.md` if users or creators will notice the change. Start it with `- **Breaking:**` if it breaks something.
- Merging to `main` does not ship. To release, run `python tools/release.py prepare patch|minor|major --title "..."` in a pull request of its own.
- Never change the `client-<commit>` tag of releases, add fields to `sare-build.json` or put new kinds of files in the packages without checking `updater.rs` and `update.rs`: installed copies would stop updating.
- Do not rewrite the notes of released versions, and do not delete or move tags.

# Clean-room rules

- Never commit Rockstar files or converted, extracted or upscaled copies of them. Read everything from the player's own installation at runtime.
- Never translate, port or copy code from the game executable or from decompiled or disassembled sources (re3, reVC, gta-reversed, Ghidra/IDA output). Do not use them as references or link to them.
- Use only observed game behaviour, the player's own data files and community file-format documentation.
- Keep SARE itself free and open source: the client, SARE Studio, the server and the platform cost nothing to use.
- Paid items are allowed later (for example from creators), but always with a clear price in real money (for example 49 kr). Never add a virtual currency ("SARE bucks", coin packs or bundles that hide what something costs).
- Do not use Rockstar or GTA logos, or artwork that imitates them.

