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

It writes `content/sare-rp-oslo/world.glb` and `content.json` (about 110 MB,
so the folder is in `.gitignore`), a top-down map PNG and an editable
`.blend`. Everything is made from code and is CC0.

The ground comes in 515 m tiles with their own small textures, and the
engine cuts pack worlds into 250 m cells so it only draws what the camera
sees (`sa_scene::content_pack::split_into_cells`).

## Next steps

- Load the world in tiles around the player instead of all at once.
- Replace boxes and landmarks with Meshy models, each cleaned up in Blender
  (fewer polygons, small textures, LODs, `COL_` collision) before import.
- RP locations, jobs and 24+ spawn points for the Oslo server template.
