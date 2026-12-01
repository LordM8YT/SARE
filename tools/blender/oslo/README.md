# SARE RP Oslo map generator

Builds the **SARE RP Oslo** content pack: Oslo shrunk down to about
9 × 7 km for roleplay servers with 20+ players. This is the greybox stage:
the fjord, islands, hills, the main roads (E6, E18, Ring 2/3, Karl Johan,
Trondheimsveien, ...), a street grid in every district and about 60 000 box
buildings sized by district, plus simple landmarks (Operaen, Oslo S,
Rådhuset, Slottet, Vigelandsparken, Barcode, Akershus festning).

| File | What it is |
| --- | --- |
| `layout.py` | Hand-placed layout in reference-map pixels: main roads, districts, hills, landmarks. Edit this. |
| `map-data.png` | Water, park/forest, built-up and streets, one pixel per 6.44 m. |
| `extract_reference.py` | Makes `map-data.png` from the reference overview map. |
| `make_oslo.py` | Builds the world in Blender and writes the pack. |

## Build

```text
pip install bpy==5.1.2 numpy scipy shapely scikit-image Pillow
python3 tools/blender/oslo/make_oslo.py --map oslo-map.png --blend oslo.blend
sa-runtime --content content/sare-rp-oslo
```

It writes the pack to `content/sare-rp-oslo/`: `world.gltf`, its geometry
in `world-N.bin` files of at most 24 MB, one PNG per texture and
`content.json`. That is about 90 MB, so the folder is in `.gitignore`.
Optionally it also writes a top-down map PNG and an editable `.blend`.
Everything is made from code and is CC0.

The world is streamed (see *Big worlds* in `docs/content-packs.md`):
- **Within 700 m:** the detailed buildings and collision.
- **To the horizon:** the `GROUND_` tiles, roads and landmarks.
- **Beyond 700 m:** one plain `FAR_` box per city block.

About 30 % of the triangles are loaded at a time.

## Next steps

- Replace boxes and landmarks with Meshy models, each cleaned up in Blender
  (fewer polygons, small textures, LODs, `COL_` collision) before import.
- RP locations, jobs and 24+ spawn points for the Oslo server template.
