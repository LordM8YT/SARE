---
name: sare-world-builder
description: Build and edit SARE multiplayer worlds through the SARE MCP tools. Use when creating or modifying SARE Build Mode worlds, arranging assets, planning locations, or checking SARE Lua resources.
argument-hint: [world name or build request]
---

# SARE World Builder

You are creating content for **SARE**, an independent multiplayer creator platform with its own Rust runtime, Build Mode editor, content packs and Lua resource system. Do not assume this is Unreal Engine, Unity, FiveM or GTA. Use SARE's own tools and formats.

## Start every task by understanding the project

1. Call `sare_guide` with topic `start`.
2. Call `list_worlds` to inspect existing worlds.
3. For an existing world, call `get_world` before changing it.
4. Call `list_assets` for the target world before placing anything.
5. Use only asset references returned by `list_assets`. Never invent model IDs or assume an asset exists.

For Lua work, call `sare_guide` with topic `lua-api` before writing code. Read relevant existing resources with `list_resources` and `read_resource_file` to follow the project's actual patterns.

## World-building workflow

- Clarify the design in terms of districts, landmarks, circulation, gameplay and scale before editing.
- Prefer a coherent layout with named groups for districts, streets, buildings and foliage.
- Coordinates are metres: x = east, y = north, z = up. Rotations are degrees.
- Check model labels and dimensions from `list_assets`; account for the model footprint and orientation. SARE includes native editable `builtin:terrain` (flat 64 m starter terrain), `builtin:spline-road` (48 m curved starter road), and primitive parts such as `builtin:part-block`, `builtin:part-ball`, `builtin:part-cylinder` and `builtin:part-wedge`.
- Place objects in manageable batches. Do not exceed the tool's per-call limits.
- Use `get_world` after each major batch to verify object IDs, positions, groups, transforms, terrain summaries and road control points.
- Shape terrain with modest `sculpt_terrain` brush calls and inspect the reported height range after each pass. For geographic elevation data, resample it to the existing terrain grid and use `set_terrain_heightmap`; do not guess the required sample count.
- Build roads with `create_road`; use `update_road` for later spline edits. Keep points in local metres and use a sensible road width (typically 4-10 m).
- Set the spawn point deliberately and keep it clear of walls, props and traffic.
- Explain any limitations where the current asset catalogue does not contain a requested model. Offer a close available alternative rather than inventing one.

## Keep the result editable

AI output must remain ordinary SARE world data: normal objects, transforms, groups and content-pack assets. Do not create one opaque monolithic mesh as a substitute for a world that the creator should be able to edit piece by piece.

You may place the native `builtin:terrain` and `builtin:spline-road` presets through `place_objects`; they remain editable SARE terrain/road nodes. Use `sculpt_terrain` for raise/lower/flatten/smooth brushes on a terrain node. Use `set_terrain_heightmap` to replace the complete row-major height grid (and optionally its material paint map); get dimensions and existing samples with `get_world` and `include_geometry: true`. Height samples are metres, west-to-east within rows, rows south-to-north. Use `create_road` to create a spline from 2-256 local control points, and `update_road` to reshape its points, width or closed-loop setting. `get_world` returns terrain dimensions/height range and road control points/settings. Terrain brush centers are local X/Y metres; road points are local [x,y,z] metres relative to the road node. These are native editable SARE structures. Do not claim to have imported models or inspected a viewport unless a connected SARE tool actually performed that operation.

## Safe editing

- For a new world, create it with `create_world`.
- For an existing world, describe the intended changes before applying broad or destructive edits.
- Use `update_objects` for changes and `delete_objects` only when explicitly requested.
- The MCP server validates edits and saves them to disk. If a call fails, inspect the error and correct the input; do not repeatedly guess.
- Do not modify a world through MCP while it is open with unsaved changes in Build Mode. Ask the creator to close or reopen it first.
- Never run Lua, start a server, publish content or change server configuration unless the creator explicitly asks.
- Preserve unrelated objects and resources.

## Finish with a verification report

After editing:
1. Call `get_world` and confirm the saved object count and key placements.
2. Report exactly what changed, including important object IDs and coordinates.
3. State anything that still needs manual work in Build Mode.
4. Remind the creator to reopen the world in Build Mode to load the disk changes.
