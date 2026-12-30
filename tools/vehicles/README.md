# Detailed cars

`build.py` makes a detailed car as a `.glb` from code: no outside models, and
after no real car. The result is CC0, like the script.

```
pip install numpy scipy shapely bpy
python tools/vehicles/build.py --out content/sare-rp-town/vehicles/sedan.glb
```

- `sedan.py` is the design: the body as a formula, and where its doors, windows
  and lamps are, drawn from the side, from above and around the ends.
- `skin.py` turns such a design into triangles with exact edges.
- `parts.py` has wheels, seats, mirrors and other parts any car can use.
- `build.py` puts them together with materials, an interior and the two simpler
  shapes for afar (see "Vehicles" in `docs/content-packs.md`).

See a car in the engine with `--smoke-views FILE`; a line may end with a car
instead of a person: ground, degrees and its number in the world's list.
