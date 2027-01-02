# SARE Developer Experience audit

**Reviewed:** 2027-01-02  
**Repository:** `LordM8YT/SARE`, `main` at `0112bd6ad47c9022bf1d06ea34333cde4be5185f`  
**Scope:** creator-facing Studio, world scripting, multiplayer testing, asset workflow, project setup and publishing.

This audit supersedes the earlier Studio snapshot in [STUDIO_AUDIT.md](STUDIO_AUDIT.md) where the two differ. It is a source/documentation review, not a claim that every workflow was manually exercised on a running build. A feature is called **confirmed** when it is described by current documentation and/or has an identifiable implementation in the current source. **Not found** means it was not located in this review; it is not proof that no partial implementation exists anywhere.

## Executive summary

SARE already has a substantial world-creation workflow. Rebuilding the editor basics would duplicate working systems. The highest-value work is to connect the existing tools into a clearer creator workflow, improve script debugging and API discovery, and make more of SARE's existing gameplay capabilities accessible to non-programmers.

The strategic direction should be **one creator platform with focused workspaces**, not a collection of unrelated editors. Keep the current world editor and build on its scene, script, asset, test and publish systems.

## 1. Studio and world creation

### Confirmed today

- Create and open worlds from the launcher and inside Studio; Blank and sample/template worlds are available.
- Toolbox with built-in parts, installed content-pack assets, this world's models, search and category filtering.
- Explorer and Properties, including object hierarchy, visibility, locking, renaming, grouping and batch edits.
- Select, move, rotate and scale tools; world/local axes, snapping, surface placement, pivots and keyboard shortcuts.
- Undo/redo, autosave and recovery.
- GLB import by picker or drag-and-drop, with assets copied into the project.
- My Models saved within a world, including linked copies and update/revert/unlink workflows.
- Terrain sculpting, smoothing, flattening, painting and holes; road paths and loops.
- Lighting and weather controls, object lights, gameplay behaviours, attributes and tags.
- In-place playtesting and a Lua command bar whose edits are recorded as one undo step.

**Conclusion:** do not start a second World Editor, Toolbox, Explorer, Properties panel, transform toolset or basic project wizard. Improve discoverability and workflows around what is already there.

## 2. Scripting and developer tools

### Confirmed today

- World scripts support Lua and JavaScript.
- Scripts can belong to an object or the whole world.
- Studio creates script files and opens them in VS Code or the system's default editor; Studio does not provide a full text editor of its own.
- Studio generates API type definitions/configuration for editor autocomplete.
- Syntax errors are surfaced in Studio; script output and runtime errors include the script name and line.
- File changes are detected and hot-reloaded during playtests.
- The command bar can run one-off Lua against the edited world.
- The `sa-mcp` creator bridge can inspect and edit worlds and server resources through a defined set of tools, with syntax checking for written Lua.
- Server-side monitoring exists: `resmon` reports resource CPU/memory/errors and `profiler record` writes script-call traces that can be opened in Chrome tracing or Perfetto.

### Gaps / verification needed

- A full interactive debugger for world scripts was not found: breakpoints, step over/into, variable watches and a call stack are not documented as Studio features.
- Server-side `resmon` and `profiler` are useful existing tools, but they are not the same as a Studio debugger for a running world script.
- A searchable, interactive API Browser with examples and links to the exact Lua/JavaScript API surface was not found.
- A first-party VS Code extension was not found. The generated type definitions and project configuration already provide a useful base, so an extension should add value rather than duplicate autocomplete.
- Better event tracing and inspection of object/player state during a playtest remain candidates for investigation.

**Recommendation:** improve API discovery first, then scope a debugger around the actual Lua/QuickJS runtimes. Do not promise conventional debugger features until runtime hooks and safe inspection semantics have been proven.

## 3. Multiplayer development

### Confirmed today

- Studio starts a local SARE server and opens one to four player windows.
- Server and player output is separated in Studio's Output panel.
- Test connections can simulate preset or custom ping, jitter, packet loss and bandwidth.
- Live network graphs show ping, data transfer and packet loss.
- The local test server can be restarted without leaving Studio.

### Gaps / verification needed

- More than four simulated players.
- Explicit disconnect/reconnect scenarios.
- A live inspector for replicated state, events and per-player server/client state.
- Easier correlation between a script event, a network update and what each player sees.
- Integrated server/resource profiling in the Studio test workflow.

**Recommendation:** extend the existing local test system. Do not build a second multiplayer test harness. Start with disconnect/reconnect controls and a focused event/state inspector; assess higher player counts against the cost of running multiple full client windows.

## 4. Assets and environment creation

### Confirmed today

- GLB import, per-world My Models, thumbnails/previews and missing/broken asset indicators.
- Asset status information including model triangle and material counts.
- Vehicle import has domain-specific checks and handling settings.
- Blender integration exists for interiors; exported interiors can be brought into Studio with doors and lamps.
- Content packs and server resources provide distinct distribution paths for world assets and server-side content.

### Gaps / verification needed

- A general-purpose creator-facing asset validator with actionable recommendations across models, textures and pack dependencies.
- A visual material/texture authoring workflow.
- A creator-facing audio import/preview and animation import/library workflow for standalone content packs.
- A shared asset library across worlds, beyond the current per-world My Models workflow.
- Foliage painting and more advanced road/terrain authoring tools.

**Recommendation:** begin with a general asset validator and clearer dependency/size warnings. These improve the reliability of existing imports without requiring a large new editor. Treat material, texture, audio and animation editors as separate proposals until the runtime's supported asset formats are established.

## 5. Visual logic and UI authoring

### Visual scripting

Build Mode already has gameplay behaviours and actions such as trigger zones, interactions, checkpoints and spawn points. These are a practical foundation for a visual logic editor.

A first version should connect existing concepts:
- Events: player enters/leaves a zone, uses an interaction, reaches a checkpoint.
- Conditions: simple comparisons, tags and attributes.
- Actions: existing behaviours/actions and supported script operations.
- Variables: world/object attributes where their current semantics are sufficient.

The first implementation should compile to or configure existing SARE behaviour/action structures. Avoid introducing a parallel gameplay runtime.

The current Build Mode guide still lists visual scripting as not implemented.

### UI authoring

SARE has script-driven UI capabilities, but a visual editor for composing HUDs, menus, inventory layouts and dialogs was not confirmed in this review. Before designing one, map the current UI API and determine which elements can be authored declaratively versus controlled by scripts.

**Recommendation:** visual scripting is the clearer first experiment because it can reuse the existing world-logic model. Treat a visual UI editor as a later, separately scoped project.

## 6. Project setup, CLI and collaboration

### Confirmed today

- World projects are created and edited in Studio.
- Server resources have templates and a generator script (`tools/new-resource.py`).
- The repository includes a creator bridge (`sa-mcp`) for world and resource operations.
- Worlds can be exported and published to Discover; server owners can publish a world to a server folder.

### Gaps / verification needed

- A unified project/solution view spanning worlds, server resources, UI and reusable asset packs.
- A dedicated SARE CLI for create, validate, build and run workflows beyond the existing launcher/runtime commands and helper scripts.
- A first-party VS Code extension that adds SARE-aware project navigation, API help, validation and task commands.
- Multi-author collaboration and asset sharing workflows.

**Recommendation:** do not create a new CLI or extension just for branding. First document the current commands and identify the repeated tasks that are awkward today. A small CLI can then wrap stable operations from the existing project and resource formats.

## 7. Publishing and distribution

### Confirmed today

Studio's sharing workflow includes author, version and licence metadata, a viewport cover image, ZIP export, SHA-256 generation, Discover-entry generation, one-click publishing to Discover and unpublishing. Export checks for missing metadata, cover art, gameplay problems, missing models and dependencies on other content packs.

**Conclusion:** publishing is not a blank-slate feature. Future work should focus on version history, rollback, validation quality, private/unlisted distribution and collaboration rather than replacing the current exporter.

## Recommended sequence

This is a proposal for investigation and planning, not an approved implementation commitment.

| Priority | Workstream | Why now | First useful milestone |
| --- | --- | --- | --- |
| P1 | API Browser / API discovery | Scripts already work in two languages, but creators need to find supported APIs quickly | Searchable API reference generated from the same source as autocomplete, with examples |
| P1 | Visual scripting prototype | Reuses existing behaviours/actions and lowers the entry barrier | Small node graph for triggers, conditions and existing actions |
| P1 | Script debugging investigation | Error lines and hot reload exist; interactive debugging remains a gap | Prove breakpoints and safe variable inspection in one runtime before UI work |
| P2 | Advanced multiplayer inspector | Extends the existing local server, player windows and network graphs | Disconnect/reconnect plus event/state view |
| P2 | Asset validation | Builds on existing import warnings and metadata | Pre-publish report with actionable model, texture and dependency checks |
| P2 | Project workflow / CLI | Reduces knowledge of internal folder structure | Document current commands, then prototype create/validate/run wrappers |
| P3 | Visual UI editor | Valuable but needs a clear declarative UI model | API and runtime capability map before a prototype |
| P3 | Collaboration and shared assets | Important for a growing creator community | Define ownership, conflict and licensing model first |

## Audit limitations and next checks

- This is a source and documentation audit at the commit recorded above; no full build or manual end-to-end runtime test was performed as part of this document update.
- GitHub code search is useful for locating features but cannot prove the absence of every partial implementation. Items labelled “not found” should be checked in the relevant runtime before implementation is planned.
- The older [Studio audit](STUDIO_AUDIT.md) is retained as historical context. Its priority list predates the current sharing, recent-world, asset and testing workflows and should not be used as the current backlog.
- Each implementation should be a separately scoped pull request with tests and a Handbook update when user-visible behaviour changes.
