# SARE RP Port Meridian

A made-up sunny coast city for roleplay servers (20 to 48 players), written as
Python. The scripts make the town, its signs and most of its textures themselves;
streets, names and brands are invented. The furniture comes from
`tools/furniture/models`, and `photos/` holds the surfaces that are photographs
(Poly Haven, CC0). Building downloads nothing.

```
pip install numpy scipy shapely pillow
python3 tools/studio/meridian/build.py                  # the whole world, 1-2 minutes
python3 tools/studio/meridian/build.py --update street  # one part again, the rest kept
```

The result is the content pack `content/sare-rp-meridian`: open it in SARE
Studio to move and change things, or host it with the server template
`sare-rp-meridian`. Building again overwrites it, so copy the folder first if
you want to keep your own changes.

| File | What it makes |
| --- | --- |
| `plan.py` | The town plan everything follows: coast, heights, roads, districts, lots |
| `kit.py` | The building kit: materials, meshes, and the world file |
| `photos.py` | Which materials use a photograph, and their bumps and gloss; run it to fetch them again |
| `ground.py`, `backdrop.py` | Streets, square, park, beach, freeway; sky, sea and mountains |
| `downtown.py`, `downtown_courts.py` | Towers, shop streets and the courtyards behind them |
| `shore.py`, `homes.py` | Beach town, pier, marina; houses, suburb and villas |
| `works.py` | Port, industry and the dry flats |
| `street.py` | Trees, lamps, parked cars and street furniture |
| `places*.py` | Roleplay places with interiors: police, hospital, bank, garage, shops |
| `rooms/` | Detailed rooms with swinging doors, made in Blender: `police.py`, `hospital.py`, `shop.py`, `clothes.py`, `bank.py`, `city.py`, `dealer.py`, `mechanic.py`, `fire.py`, `courier.py`, `taxi.py`, `club.py` and `fuel.py` (both stations) are the plans, `*_signs.py` draw their signs (`signkit.py`), `bake.py` works out the light and writes a folder for each, which the build copies |
| `inside.py` | Homes that no building holds: `rooms/flat.py`, `rooms/family.py` and `rooms/villa.py` (furniture in `rooms/homeparts.py`) lie under Southside, and scripts lead players there from doors all over town, each party in a routing bucket of its own. The markers `flat.exit`, `flat.tv`, `flat.loot_*` and so on say where things are |
| `showcars.py` | A vehicle of the town as a prop in any paint, for showrooms and forecourts: `kind#paint` among the things of a room, or `World.show_car` |
| `radar.py`, `server.py` | The map players see, and the places in the SARE RP scripts |
| `settle.py` | Moves plants and small things onto the ground that was really built |
| `check_roads.py` | Finds anything that lies on a road, and holes in it |
| `look.py` | Pictures from the real engine, to check your work |

To make your own city, start with `plan.py`: change the roads and lots, build
the `ground` part and look at it before anything else.
