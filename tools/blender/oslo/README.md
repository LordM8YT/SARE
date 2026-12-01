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
| `make_oslo.py` | Builds the world in Blender, writes the pack and the RP server places. |

## Build

```text
pip install bpy==5.1.2 numpy scipy shapely scikit-image Pillow
python3 tools/blender/oslo/make_oslo.py --map oslo-map.png --blend oslo.blend
sa-runtime --content content/sare-rp-oslo
```

It writes the pack to `content/sare-rp-oslo/`: `world.gltf`, its geometry
in `world-N.bin` files of at most 24 MB, one PNG per texture and
`content.json`, plus the in-game map `radar.png` and `radar.json` (2048 px
wide, about 4.4 m per pixel). That is about 90 MB, so the folder is in
`.gitignore`.
Optionally it also writes a top-down map PNG and an editable `.blend`.
Everything is made from code and is CC0.

The world is streamed (see *Big worlds* in `docs/content-packs.md`):
- **Within 700 m:** the detailed buildings and collision.
- **To the horizon:** the `GROUND_` tiles, roads and landmarks.
- **Beyond 700 m:** one plain `FAR_` box per city block.

About 30 % of the triangles are loaded at a time.

## RP server places

The end of `layout.py` holds where the SARE RP scripts put things on this
map: `SPAWN_SQUARES` (8 spawn points round each), `CORE_SITES` and `ATMS`
(bank, shops, City Hall, dealer, garage, clothes shop), `JOB_SITES` (police
at Grønland, EMS at Ullevål, mechanics at Alna, taxi at Oslo S, courier
depot at Alna) and `COURIER_DROPOFFS`. A site is a centre in pixels and its
points in metres from the centre. The script moves each centre to the nearest
dry, flat ground off the main roads, keeps buildings away from every site and
writes, with the ground height:

| File in `server-data/resources/[sare-rp]/` | What |
| --- | --- |
| `sare-rp-map/oslo.lua` | the spawn points |
| `sare_rp_core/shared/locations-oslo.lua` | the core places |
| `sare_job_*/config.lua` | each job's block between `-- BEGIN sare-rp-oslo` and `-- END sare-rp-oslo` |

`--rp-only` writes just these files (seconds instead of minutes), but the
pack still has the old buildings in place until it is built again. The pack
also gets SARE RP Town's characters and cars, so the jobs, the dealer and the
garage find the same models. The `sare-rp-oslo` server template plays it.

## RP buildings

`RP_BUILDINGS` in `make_oslo.py` puts a plain building beside each RP site
(police, hospital, mechanic, courier depot, bank, clothes shop, 24/7, petrol
station canopy, car dealer, parking garage). Each stands on the side of its
site with the most open ground and faces it, with a door and a coloured
band round the top in the same colour as on the map. They are stand-ins
until real models replace them.

## Next steps

- Replace boxes and landmarks with Meshy models, each cleaned up in Blender
  (fewer polygons, small textures, LODs, `COL_` collision) before import.
- Buildings for the RP places (police station, hospital, bank, ...).
