# Make interiors in Blender

**SARE Interiors** is a free add-on for Blender (4.2 or newer). You build
rooms with doors, windows and lamps, and export the whole interior as one
ZIP. SARE Studio imports that ZIP with one drop: the doors open, the lamps
glow and the walls are solid. You need no SARE window open to make one, and
the ZIP is yours to share or sell.

## Install

1. Download `SARE-Interiors-Blender.zip` from the
   [latest release](https://github.com/LordM8YT/SARE/releases/latest). Do not
   unpack it.
2. In Blender: *Edit › Preferences › Add-ons*, the arrow at the top right,
   *Install from Disk…*, and pick the ZIP. (Or drag the ZIP into Blender.)
3. In the 3D view press **N** and open the **SARE** tab.

## Your first interior

1. Click **Example interior** in an empty scene to see a finished one, or
   **Room** to start your own. The box at the bottom left of the view sets
   the size right after you add something.
2. With the room selected, click **Door**, **Window** or **Lamp**. Pick the
   wall in the box at the bottom left. The hole in the wall is made for you.
   Move a door or window with **G** along its wall and the hole follows.
3. Click **Room** with a room selected to put the next one against its wall.
   A door between two rooms opens both walls.
4. Add your own furniture as ordinary Blender models. Under *Collision*
   choose *Box* for furniture (cheapest), *Exact*, or *None* for things
   players walk through.
5. Fill in *Name*, *Made by* and *Licence*, click **Check**, then **Export
   to SARE**.
6. In SARE Studio, drop the ZIP on the window (or *Import*). Click to place
   it. It stays in the Toolbox under **My Models**.

Select a room, door, window or lamp to change its size, text or colour in the
SARE tab. Do not scale them with **S**: change the numbers instead.

## Good to know

- **Everything visible in the scene is exported.** Hide what should stay out.
- **Materials:** SARE shows the Base Color of a material, as a colour or an
  image. Give a room your own by replacing its four materials (wall, floor,
  ceiling, outside). One image tile covers 1 x 1 m. Bake colours made with
  nodes to an image first. JPEG pictures are turned into PNG for you.
- **Doors** open by disappearing and close by coming back; they do not swing
  yet.
- **Lamps** glow from dusk to dawn, like all lamps in SARE worlds.
- **Weight:** stay under 60,000 triangles and 16 lamps so weak PCs keep up.
  *Check* tells you.
- Importing the same ZIP twice changes nothing. A changed interior is added
  beside the old one with a number, so finished worlds are not touched.
- The licence is a text for buyers. The ZIP has no copy protection.

## For scripts and AI assistants

Every button is an operator, so a script (or an AI that can run Python in
Blender) builds the same interiors, also without a window:

```python
import bpy
bpy.ops.sare.add_room(width=8, depth=6, height=3)
bpy.ops.sare.add_door(wall='SOUTH', along=-2)
bpy.ops.sare.add_window(wall='NORTH', width=2.4, height=1.4, bottom=0.9)
bpy.ops.sare.add_lamp(x=2, y=0)
bpy.ops.sare.add_room(width=4, depth=6, side='EAST')
bpy.context.scene.sare.name = 'Corner shop'
bpy.context.scene.sare.author = 'Me'
bpy.ops.sare.check()
bpy.ops.sare.export(filepath='/path/corner-shop.zip')
```

A tool works on the room of the active object. `along` is metres from the
middle of the wall, to the right seen from inside. Set
`object.sare.collision` to `AUTO`, `EXACT`, `BOX` or `NONE` on your own models.

## The ZIP

| File | What it is |
| --- | --- |
| `interior.json` | `format` (`sare-interior`), `version` (1), `id`, `name`, `author`, `licence`, `model` (path of the file below), and `size`, `triangles`, `doors`, `lamps` for shop pages |
| `models/<id>.model.json` | A saved model (see [My Models](build-mode.md#my-models)) with the building, doors and lamps |
| `assets/interiors/<id>/*.glb` | The models it uses |

Another tool may write the same ZIP. Studio checks it before it writes
anything: every model must be in the ZIP, in its own folder, and load.
Scripts are not allowed in an interior. At most 512 files and 256 MiB
unpacked.

The add-on is in
[`tools/blender/sare_interiors`](../tools/blender/sare_interiors);
`python tools/package-blender-addon.py` packs it. Its tests
(`tools/tests/test_blender_interiors.py`) need `pip install bpy` to run the
Blender part.
