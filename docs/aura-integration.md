# Use Aura with SARE

Aura can connect to SARE through SARE's existing `sa-mcp` server. This gives Aura's agent access to real SARE creator operations instead of asking it to imitate Unreal Engine APIs.

This is an **MCP integration**, not a native Aura plugin. Aura's built-in Unreal/Unity scene agents, viewport tools and playtest verification do not automatically become SARE-aware. The SARE tools below operate on SARE's own content-pack files, which remain editable in Build Mode.

## What works today

Through `sa-mcp`, Aura can:

- list, create and inspect SARE Build Mode worlds;
- discover available built-in, pack and world-local models;
- place, move, rename, group and delete world objects;
- set a world's spawn point;
- read SARE's creator guides and the Lua API from the current engine source;
- create and edit server Lua resources, with syntax checking before writes.

The MCP can create native editable terrain and spline-road nodes, sculpt terrain with raise/lower/flatten/smooth brushes, import a complete terrain heightmap (and optional per-cell material map), and create or update roads using 2-256 spline control points plus width/closed-loop settings. `get_world` returns terrain dimensions and height range, plus road control points and settings; set `include_geometry: true` to read the full height and paint arrays. Heightmap samples are row-major, west-to-east within each row, south-to-north by row, in metres. Terrain brushes use terrain-local X/Y metres; road points are local to the road node. The MCP still cannot generate/import arbitrary GLB models or capture a live Studio viewport. The new tools operate on the same SARE terrain and road data structures used by Build Mode.

## 1. Build the SARE MCP server

From the SARE repository:

```bash
cd native
cargo build --release -p sa-mcp
```

The executable is:

- Windows: `native/target/release/sa-mcp.exe`
- macOS/Linux: `native/target/release/sa-mcp`

Use the absolute path to the executable in the MCP configuration.

## 2. Register SARE in Aura

Aura supports custom MCP servers. In Aura, open **Settings → MCP Configuration** and add a local stdio MCP server named `sare`.

Use the command/arguments form supported by the installed Aura version. The equivalent MCP client configuration is:

```json
{
  "mcpServers": {
    "sare": {
      "command": "C:\\SARE\\native\\target\\release\\sa-mcp.exe",
      "args": [
        "--content-dir",
        "C:\\SARE\\content",
        "--resources-dir",
        "C:\\SARE-Server\\server-data\\resources"
      ]
    }
  }
}
```

Replace every example path with the real absolute path on the machine running Aura. On macOS/Linux, use the `sa-mcp` executable and POSIX paths instead.

If the installed Aura build only offers a remote URL field and no local command/stdio option, it cannot launch this local server through that field. Do not expose the local MCP server to the public internet as a workaround; use an MCP client that supports local stdio or add a properly authenticated remote transport in a future SARE release.

Restart Aura or refresh its MCP connections. Confirm that the `sare` server is connected and that its tools are listed before asking it to modify a world.

## 3. Give Aura SARE-specific instructions

A reusable skill is provided at [`integrations/aura/SKILL.md`](../integrations/aura/SKILL.md).

Aura's documented project skill location is:

```text
<active Aura project>/Saved/.Aura/Skills/sare-world-builder/SKILL.md
```

Copy the supplied skill there, then refresh Aura's skill list. The skill is plain Markdown and does not execute code. It teaches the agent to use SARE's MCP tools, verify its changes and preserve the creator's control.

Aura documents Skills as Claude Code-compatible Markdown files. Skill discovery is tied to Aura's active project; if you are not working in an Aura-supported project, use the instructions in the skill as chat context instead.

## 4. First connection test

Ask Aura:

> Use the SARE MCP server. First call sare_guide with topic "start", then list_worlds and list_assets. Do not change any files yet. Explain which SARE worlds and assets are available.

Then test a small edit in a disposable world:

> Create a SARE world named Aura Test. Inspect available assets, then place one `builtin:terrain` and one `builtin:spline-road` in clearly named groups, plus three available buildings and a few trees. Add a few primitive parts if useful. Set the spawn near the road entrance, read the world back and report object IDs and positions. Use only exact asset IDs returned by list_assets. Use `sculpt_terrain` to shape the terrain and `create_road`/`update_road` to create and edit actual spline control points. Verify the saved geometry with `get_world`.

Open the result in SARE Build Mode and inspect it manually.

## Safety and editing rules

- Work only in the configured SARE content and server resource folders.
- Use `sare_guide` before building, and use `lua-api` before writing Lua.
- Use `list_assets` before placing models. Never invent asset references.
- Make small, coherent batches and call `get_world` after edits to verify the saved result.
- Preserve normal SARE objects and content-pack data. Never replace a world with one opaque generated mesh when editable objects are possible.
- Do not edit a world in MCP while the same world is open and unsaved in Build Mode. The current bridge edits files on disk; reopen the world after the AI finishes. Saving an older in-memory editor state can overwrite external changes.
- Ask before destructive edits to an existing world or server resource.
- Do not run scripts or start servers as part of world generation.

## What still needs native SARE work

The MCP connection is the first step, not the finished AI World Builder. For a richer experience, SARE should add:

1. **Terrain improvements:** add heightmap export helpers, geospatial coordinate transforms, and richer material painting workflows on top of the new heightmap import and brush tools.
2. **Road improvements:** add terrain-following, junctions, lane/sidewalk settings and road-surface/material controls, building on the new control-point editing tools.
3. **Asset pipeline:** import and validate generated GLB models as normal SARE assets.
4. **Visual feedback:** capture a Build Mode preview and return it to the agent so it can inspect and iterate.
5. **Live Studio bridge:** route AI edits through the active editor document and its undo/redo history, rather than writing files behind an open editor.

Each feature should use SARE's native data structures and validation. This keeps AI-created worlds fully editable by people and compatible with multiplayer and content packs.
