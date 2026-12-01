# Map props (Meshy + Blender)

Small models placed many times in SARE maps such as SARE RP Fjordvik: trees,
street lamps, benches, bus shelters, fuel pumps and more. Each was generated with [Meshy](https://www.meshy.ai)
from a text prompt (original designs, no brands or text), then cleaned in
Blender by `clean_props.py` before it goes into the map.

| File | What it is |
| --- | --- |
| `clean_props.py` | Raw Meshy GLB → game-ready prop. Edit `PROPS` for sizes and polygon targets. |
| `models/<name>.glb` | The cleaned props: `NOCOL_<name>_LOD0/1/2` and `COL_<name>`, one 512 px texture. |
| `models/props.json` | Size and triangle count of every level. |
| `library.py` | `Library`: a map script places copies with `place()` and writes them into its pack with `export()`. |

## The clean-up pass

1. Join the Meshy model into one mesh, merge loose vertices, triangulate.
2. Scale to real height (`PROPS`), origin at the bottom centre.
3. LOD0: at most 5 000 triangles.
4. Texture: base colour only, 512 × 512 PNG (Meshy's normal, roughness and
   metal maps are dropped; SARE uses the base colour).
5. LOD1 and LOD2: decimated copies. Trees use their own ways, because
   decimating leaf cards tears them apart: birch keeps a share of its leaf
   clusters, and the far LOD of every tree and bush is a simple crown and
   trunk coloured from the texture. Where decimating stalls (many loose
   pieces), the level is the model's convex hull, coloured like the model.
6. Collision: a `COL_` box, or a thin cylinder for trunks and poles. Bushes
   have none. The detailed meshes are `NOCOL_`.

## Rebuild

```text
pip install bpy==5.1.2
meshy download ... --output-dir RAW/<name>      # one folder per prop
python3 tools/blender/props/clean_props.py RAW [--only NAME ...]
python3 tools/studio/fjordvik/make_fjordvik.py  # places them and writes the pack
```

The map does not copy props into `world.gltf`. `library.py` writes
`props.json` (every copy: model, position, heading, scale) and one small
`.glb` per prop and level into the pack, and SARE builds the copies near
the player only (see *Props placed many times* in `docs/content-packs.md`).

## Licence

Made with Meshy (https://www.meshy.ai) on the project owner's paid Meshy plan
(confirmed 2026-12-01). Under Meshy's terms the account owner owns output made
on a paid plan, so the models need no CC BY credit and ship under the SARE
project's terms. A thank-you line is still welcome in pack descriptions:
"Props made with Meshy (meshy.ai), cleaned in Blender by SARE contributors."
The clean-up scripts are CC0 like the rest of the generator.
