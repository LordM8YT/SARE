# Detailed cars

`build.py` makes detailed cars, each as a `.glb` from code: no outside models, and
after no real car. The result is CC0, like the script.

```
pip install numpy scipy shapely bpy
python tools/vehicles/build.py sedan police --to content/sare-rp-town/vehicles
```

- `sedan.py` is a design: the body as a formula, and where its doors, windows
  and lamps are, drawn from the side, from above and around the ends. `compact.py`, `suv.py`,
  `sports.py`, `pickup.py` and `ambulance.py` have bodies of their own;
  `police.py` and `taxi.py` are the sedan, and `towtruck.py` is the pickup's
  cab, with their own parts. `MORE` names further bodies, such as the
  pickup's bed. `dumper.py` is the quarry's haul truck, with an open tipper that
  scripts can put a load in.
- `skin.py` turns such a design into triangles with exact edges.
- `parts.py` has wheels, seats, mirrors, lettering and other parts any car can use.
- `build.py` puts them together with materials, an interior and the two simpler
  shapes for afar (see "Vehicles" in `docs/content-packs.md`).

See a car in the engine with `--smoke-views FILE`; a line may end with a car
instead of a person: ground, degrees and its number in the world's list.
