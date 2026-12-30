# Content packs: make your own SARE world

A **content pack** is a folder with your own world in it. SARE can run a pack
**without GTA San Andreas installed**: you build the world in Blender (or any
3D tool that exports glTF), drop the folder into `content/`, and press its
button in the launcher.

A pack holds one world (geometry, textures and collision) and, optionally,
customisable [characters](#characters) and drivable [vehicles](#vehicles).
Sounds and traffic come in later versions (see [the plan](STANDALONE.md)).
Without characters the player is SARE's default character (the same
dressable bodies as SARE RP Town, built into SARE); without vehicles F9
spawns SARE Kart. Worlds start empty, as their maker built them: the
player's own car only appears when F9 (or the car menu) brings it.

## Quick start: play the example

1. Find the `content/` folder. It is next to `mods/`: in the release ZIP it
   is beside `sa-launcher`, and in a source checkout it is in the repository
   root. The launcher creates it the first time it starts.
2. Copy [`content/example-town`](../content/example-town) from the
   repository into it (the release ZIP does not ship the example yet).
3. Open the launcher. On **Home** you now see **Content packs: Example Town**.
   Press it. (Press **Refresh** if you added the folder while the launcher
   was open.)

From a terminal you can also run:

```text
sa-runtime --content example-town
sa-runtime --content path/to/my-pack
sa-runtime --content my-pack --content-dir D:/my-packs
```

## Make your own pack in 10 minutes

1. **Copy the example.** Copy `content/example-town` to `content/my-world`.
2. **Edit `content.json`.** Give it your own `id` (lowercase, no spaces),
   `name` and `license`:

   ```json
   {
     "id": "my-world",
     "name": "My World",
     "version": "1.0.0",
     "license": "CC0-1.0",
     "author": "Your name",
     "description": "One sentence about the world.",
     "world": {
       "scene": "world.glb",
       "spawn": [0, 0, 1]
     }
   }
   ```

3. **Build the world in Blender.** Model at real size: 1 Blender unit is
   1 metre. A player is about 1.8 m tall and a car about 4 m long.
4. **Export.** *File → Export → glTF 2.0 (.glb)*. Keep the defaults
   (**Format: glTF Binary**, **+Y Up** ticked). Save it over
   `content/my-world/world.glb`.
5. **Test.** Press **Refresh** and then **My World** in the launcher.

If anything is wrong, the game says why in its log (launcher: **Details**),
for example `world.spawn: the spawn point is not a standing position`.

## `content.json` reference

| Field | Required | Meaning |
| --- | --- | --- |
| `id` | yes | 1–64 characters: `a-z`, `0-9`, `-`, `_`. Used by `--content <id>` and later by servers. |
| `name` | yes | Shown in the launcher and as the area name in game. |
| `version` | yes | Your version, for example `1.0.0`. |
| `license` | yes | Who may share the pack, for example `CC0-1.0`, `CC-BY-4.0` or `MIT`. |
| `author` | no | You. |
| `description` | no | One sentence. |
| `world.scene` | yes | The drawn world: a `.glb` (or `.gltf`) path inside the pack. |
| `world.collision` | no | A separate collision model. When set, **only** this file is solid and `scene` is drawn only. |
| `world.spawn` | yes | Start point `[east, north, up]` in metres, in Blender coordinates. Put it on or just above solid ground. |
| `characters` | no | A `.glb` with customisable player characters, see [Characters](#characters). |
| `vehicles` | no | Up to 64 drivable vehicles, see [Vehicles](#vehicles). |

Unknown fields are refused, so a typo like `"verison"` gives a clear error
instead of being ignored. Paths must stay inside the pack folder.

## Coordinates

Use Blender's own axes: **X = east, Y = north, Z = up**, in metres. The
Blender origin (0, 0, 0) is the centre of your world. The exporter's
**+Y Up** option converts this to glTF for you; leave it on.

The game's map and compass treat Blender +Y as north.

## What gets drawn

- **Meshes** of the default scene, with all object transforms (move, rotate,
  scale, parenting) applied.
- **Colour:** the material's *Base Color*, multiplied by the mesh's colour
  attribute (vertex colours) if it has one.
- **Textures:** the *Base Color* image texture, PNG or JPEG, up to
  4096 × 4096. Pack it into the `.glb` (the default) or keep the file next
  to a `.gltf` file.
- **Gloss, metal and bumps:** a *Roughness* and *Metallic* image and a
  *Normal Map* make a surface shine, look like metal and show small dents.
  Round shapes are then drawn smooth too. Only images count: a material with
  plain numbers for roughness and metal is drawn matt. Connect the images as
  Blender's glTF exporter wants them (roughness in green, metal in blue). They
  are drawn at the size of the base colour image. Vertex colours only make
  such a surface brighter or darker, they do not colour it, unless the mesh is
  exported without normals: then it keeps its vertex colours and is drawn
  with flat faces, bumps and gloss. Worlds that use one picture in many
  colours, as Port Meridian does, want that.
- **Lights at night:** on a mesh exported without normals, an *Emission* image
  (only its red is read) says how much each spot shines from dusk to dawn. A
  smooth spot (roughness under 0.3) is window glass with a warm lamp behind it,
  any other shows its own colours, as a sign does. In a picture that repeats
  (UVs outside 0 to 1), only about a third of the glass is lit: SARE picks
  rooms a quarter of the picture wide and an eighth high.
- **Window glass:** a surface with roughness under about 0.2 mirrors the sky
  and its clouds when Natural light is on.
- **Transparency:** materials with *Blend Mode* Alpha Blend or Alpha Clip are
  drawn see-through and are not solid.
- **Water:** name the material `WATER`, `WATER_…` or `…_water` and it mirrors
  the sky and glitters in the sun when Natural light is on. Only faces that
  look up are drawn that way, so a pool may share a mesh with its walls.
- **Lighting:** SARE bakes soft light from the normals when it loads the
  world. You do not need to bake lighting yourself, but painted vertex
  colours (for dirt or shadow) are kept.

Not read in the world: armatures/skins, animations, shape keys, emission on
meshes with normals (use a `GLOW` material) and other material channels. They
are ignored, not an error.

## Characters

`"characters": "characters.glb"` gives every player in the pack a body they
can dress. One file holds a male and a female rig and every style of hair
and clothing; the player's look picks one style per slot and a colour for
each. Servers store and share the look (`SetPlayerAppearance`, see
[SARE Box](sarebox.md)), so everyone sees the same person.

- **Rig:** bones are nodes. A mesh is either skinned (a glTF skin, up to 4
  weights per vertex) or hangs under the bone it follows, like an action
  figure's parts.
- **Mesh names:** `<body>.<slot>.<style>.<part>`, for example `F.hair.3.0`
  or `M.jbib.2.sleeve_l`. Body is `M` or `F`; style is a number from 0. Slots
  are FiveM's component names: `head`, `berd` (mask), `hair`, `uppr` (hands),
  `lowr` (trousers), `hand` (bag), `feet`, `teef`, `accs`, `task` (vest),
  `decl` and `jbib` (top), and its props `p_head`, `p_eyes`, `p_ears`,
  `p_lwrist` and `p_rwrist`. `top`, `pants` and `shoes` are other names for
  `jbib`, `lowr` and `feet`, and `base` is always shown. A look asking for a
  style the file lacks gets style 0, or nothing for a prop. A part of hair named
  `crown` gives way to a hat.
- **Colours:** materials named `skin`, `hair`, `top`, `pants` and `shoes`
  are tinted when the look has a colour for them (make them white or grey).
  Other materials (eyes, buttons) keep their colour.
- **Pictures:** each garment may have a picture of its own (PNG or JPEG), with
  normal and roughness maps; only what somebody wears is unpacked. Images named
  `<body>.<slot>.<style>.<n>` are more textures for that style, numbered from
  1, in place of the dyes.
- **Animations:** glTF animations named `idle`, `walk`, `run`, `drive`
  (at the wheel; without it `sit`) and `fall` (in Blender, one NLA track
  each). A missing clip shows the rest pose.
- **Facing:** the character looks along glTF +Z (Blender -Y) with its feet
  at height 0.
- **Outfits:** `outfit = n` in a look (see `SetPlayerAppearance`) puts on a
  whole set, with `n` from 1. Either name empty nodes
  `<body>.outfit.<n>.<slot>.<style>.<texture>`, one for each garment of the set,
  or give the outfit meshes of its own, `<body>.outfit.<n>.<part>`: those hide
  all other clothes. [`tools/blender/meshy_outfits.py`](../tools/blender/meshy_outfits.py)
  turns Meshy characters into such outfits.
- **Movements for scripts**: any other animation in the file is a clip that
  `TaskPlayAnim(ped, 'sare', '<name>', …)` plays (letters, digits, `_` and `-`).
  Bones under the one whose name ends in `Spine` play it while the legs walk.
- **Things to hold**: a mesh `<body>.held.<name>.<part>` shows while a script
  has that thing in the hand. SARE's names are box, clipboard, phone, cup, tool,
  bag, cash, food and case.
- **From afar**: a mesh whose name ends in `.lod1` replaces the rest of its style
  from 8 metres away, `.lod2` from 25 metres. Make them for characters with more
  than a few thousand triangles.

[`tools/blender/make_rp_characters.py`](../tools/blender/make_rp_characters.py)
builds a small set of rigid bodies from code, and
[`tools/characters`](../tools/characters/README.md) builds SARE's own people.

A pack without `characters` (and SARE Testbed) uses SARE's own people
(`native/assets/characters/sare-default.glb`, CC0), so every world has proper
players out of the box. If a pack's own file fails to load, they are used too
and the reason is written to `sare-runtime.log`. A copy of SARE's old character
file, which worlds made before 0.94 hold, counts as no file.

## Vehicles

Each entry of `vehicles` is one car:

```json
{ "model": "sedan", "name": "Sedan", "scene": "vehicles/sedan.glb",
  "color": [60, 90, 150], "seat": [-0.4, -0.05, -0.6],
  "handling": { "top_speed": 46.0, "acceleration": 6.0 } }
```

| Field | Required | Meaning |
| --- | --- | --- |
| `model` | yes | Name scripts use, e.g. `CreateVehicle("sedan", ...)`: 1–32 of `a-z`, `0-9`, `-`, `_`, unique in the pack. |
| `name` | yes | Shown in menus. |
| `scene` | yes | The car's `.glb` inside the pack. |
| `color` | no | Default paint, sRGB `[r, g, b]` 0–255. Servers can repaint with `SetVehicleCustomPrimaryColour`. |
| `seat` | no | Where the driver's feet go, `[right, forward, up]` in metres from the car's origin. SARE's own people have their hips 0.6 m above that place and their hands 0.9 m above and 0.45 m ahead of it. |
| `handling` | no | Overrides of the car physics (`top_speed`, `acceleration`, `brake_deceleration`, `tire_grip`, `steering_lock`, …); omitted fields keep the defaults. |

The first vehicle is the car F9 places; all of them are in the car menu and
can be spawned by servers. In the `.glb`:

- The nose points along Blender +Y; the origin is the axle centre, and the
  lowest vertex sets the ground clearance. The collision box comes from the
  model's size.
- Meshes named `wheel_lf`, `wheel_rf`, `wheel_lb`, `wheel_rb` (left is
  Blender -X) are the wheels, with the object origin at the hub. Front
  wheels steer, all of them roll.
- Parts using a material named `paint` take the car's colour (make it
  white or the default colour). Glass with *Alpha Blend* is drawn
  see-through.
- Every material shines as its *Roughness* and *Metallic* say: about 0.1 rough
  for paint and glass, 0.9 for tyres. Pictures on materials are not used, but a
  colour attribute darkens a car's corners, such as beside a gap.
- Objects whose name ends in `.lod1` or `.lod2` (`body.lod1`, `wheel_lf.lod1`)
  are simpler shapes that are drawn instead of the others more than 15 and 45
  metres away. A car up close may then have about 80,000 triangles; give it one
  with under 12,000 and one with under 3,000.

[`tools/blender/make_rp_vehicles.py`](../tools/blender/make_rp_vehicles.py)
builds the RP Town cars and writes their `vehicles` entries;
[`tools/vehicles`](../tools/vehicles/README.md) makes the detailed sedan.

In SARE Studio, Workspace › Vehicles writes these entries for you.
Servers can add more cars to any world without changing it: see
[addon vehicles](native-mods.md#addon-vehicles-gltf-cars-for-sare-servers).

## Map and minimap

Put `radar.png` (up to 4096 × 4096) and `radar.json` in the pack folder to
give the world a map. The radar in the corner and the map in the pause menu
then show it. `radar.json` says which part of the world the image covers,
in the same metres as `world.spawn` (`[east, north]` of the image's
south-west and north-east corners):

```json
{ "min": [-500, -400], "max": [500, 400] }
```

Draw the image from straight above with north up, for example a Blender
render with an orthographic camera looking down. In single player the map
also offers **T: travel to waypoint**: right-click a spot, press T, and the
world around it loads before you land there. On servers only the server
moves players.

## Collision: what is solid

By default **every visible opaque mesh is solid**. Control this with object
names in Blender:

| Name starts with | Drawn | Solid | Use it for |
| --- | --- | --- | --- |
| *(anything else)* | yes | yes | Ground, buildings, ramps |
| `COL_` | no | yes | Invisible walls, simple boxes around detailed models |
| `NOCOL_` | yes | no | Grass, flowers, wires, small decoration |
| `WATER` or `WATER_…` (also `GROUND_Water…`) | yes | no | Sea, lakes and pools: players swim below the surface. Give it a see-through material. |

A prefix on a parent object also applies to its children. For big worlds,
use a separate low-detail collision file instead and set
`world.collision`.

Tips for good collision:

- Keep floors flat and closed. A gap between two floor pieces is a hole.
- Walls should be closed boxes, not single planes, so fast cars cannot pass
  through them.
- Walkable slopes are up to about 45°; the example's ramp is 11°.
- Put `COL_` walls at the edge of the world so nobody falls off.

## Video screens

Call a material `VIDEO_SCREEN` (or `VIDEO_SCREEN_BAR` and so on) and its
surface becomes a screen: players walk up, press E and paste a link to a
YouTube video or a Twitch channel. Make the surface 16:9 with UVs from 0,0 to
1,1. The material's own picture shows while the screen is off. Surfaces with
the same name show the same video.

- In multiplayer everyone sees the same video at the same moment, also players
  who come later; anyone can change or stop it. A server can keep that for
  staff (`sv_videoScreens`, see [server-hosting.md](server-hosting.md)), and
  each instance has its own screens. Adverts differ per player, so after one
  the video jumps to where the others are. Twitch recordings can drift apart.
- C turns on the concert view: the camera moves in front of the screen, which
  fills most of the picture, with the player and the crowd along the bottom.
  Leave open space in front of a big screen; walls there bring the camera
  closer.
- Each game plays the nearest screen only. Scripts cannot start a video yet.
- The picture comes from YouTube's and Twitch's own players, adverts included,
  in a separate program (Electron, about 120 MB) that SARE downloads the first
  time a player uses a screen. It opens nothing else and keeps no cookies.
- Sound fades out up to 60 m away and the video pauses beyond 90 m.
- For testing: `--video LINK` plays a link on the nearest screen at start.

## Music and lights

Put songs (MP3, OGG, FLAC or WAV) in a folder called `music` in the pack. At a
video screen players then pick one of them (a world with songs of its own does
not take YouTube or Twitch links): it plays from the screen, over and over, and
everything in the world that follows music lights up with it. [`music-stage`](../content/music-stage) shows all of it.

- **Your own video on the screen:** put `visuals.mp4` or `visuals.webm` in the
  same folder and it plays there, over and over and without its sound, during
  every song. A video with the name of a song (`My song.mp4` for
  `My song.mp3`) plays during that one instead. Use 16:9, at most 1920 x 1080,
  MP4 with H.264. A loop of 10 to 60 seconds is enough and keeps the download
  small. Players without the video player see the song's spectrum instead.
- **Surfaces:** call a material `MUSIC_BASS`, `MUSIC_LOW` (low mids),
  `MUSIC_HIGH` (high mids) or `MUSIC_TREBLE`, or that and `_ANYTHING`. It
  gives its own light, in the colour of the material (its emission colour, if
  it has one), stronger the stronger that part of the song is.
- **Light beams:** the same names on a see-through (Alpha Blend) material. The
  surface fades in and out with the music. Paint the vertex colours' alpha
  towards 0 where the beam should thin out.
- **Lamps:** in Build Mode choose *Follows music* under an object's *Light*
  (`"music": "bass"`, `"low"`, `"high"` or `"treble"` in `layout.json`). They
  light the ground and the people near them, by day too.
- In multiplayer everyone hears the song and sees the lights at the same
  moment, and `sv_videoScreens` decides who may choose. Players get the songs
  with the world: each file may be 64 MB, the whole world 512 MB.
- While nothing plays, the lights go through a slow show of their own.
- The lights read the song file itself and cannot follow YouTube or Twitch. In
  a world without songs they go dark during a video.
- Flashing lights can trigger seizures in some people. Keep big white areas
  off the beat.
- Only add music you made or may share: everyone who joins gets the file.
- For testing: `--video "music:My song.ogg?t=30"` starts one 30 seconds in.

## Size and performance

Small packs load whole. Tens of thousands of triangles run well on weak PCs,
and the hard limit is 4 million. Big ground planes are fine. Join objects
that share a material (Ctrl+J in Blender): SARE draws one batch per texture,
so fewer textures is faster. SARE also cuts big batches into 250 m map cells,
so it skips whatever the camera does not see.

### Big worlds (wider than 2 km)

Worlds wider than 2 km are **streamed**. Full detail and collision are
loaded only within 700 m of the player, and the world reloads in the
background as the player moves. Name your objects (or their meshes) to say
how far each one reaches:

| Name starts with | Drawn | Solid |
| --- | --- | --- |
| *(anything else)* | within 700 m | within 700 m |
| `GROUND_` or `TERRAIN_` | to the horizon | within 700 m |
| `FAR_` | only where the detail is not drawn | never |

Use `GROUND_` for terrain, water, main roads and landmarks people should
see from far away. Use `FAR_` for cheap stand-ins, for example one plain box
per city block. `COL_` and `NOCOL_` still go first (`NOCOL_GROUND_Lines`).
In a world that has `FAR_` objects, detail is drawn within 450 m instead of
700 m; props and collision still reach 700 m. An object without a stand-in is
not drawn beyond that.
Small worlds leave out `FAR_` objects. `GROUND_` meshes do not count towards
the 2 km, so a wide sea or mountains round a small town do not make it stream.
The names also work inside models placed in a Studio layout (`layout.json`);
SARE Studio itself shows the near detail only.

Models that use the same image file (one `tex/brick.png` beside many `.glb`
files) share one copy of it in memory.

### Props placed many times

Trees, street lamps, benches and other small models that appear thousands
of times go in a **props file** instead of the world model. Set
`world.props` in `content.json`:

```json
"world": { "scene": "world.gltf", "props": "props.json", "spawn": [0, 0, 2] }
```

```json
{
  "lod_distances": [80, 250],
  "models": [
    { "name": "tree_birch",
      "lods": ["props/tree_birch-0.glb", "props/tree_birch-1.glb", "props/tree_birch-2.glb"] }
  ],
  "instances": [[0, 120.5, -40.0, 1.2, 0.7, 1.0]]
}
```

- `models`: each prop's levels of detail, one `.glb` per level, most
  detailed first. Collision comes from the first level: name its detailed
  mesh `NOCOL_…` and add a simple `COL_…` box or cylinder.
- `lights`, on a model that needs it: the lamps on every copy, as in
  `"lights": [{"color": [1, 0.75, 0.45], "size": 1, "radius": 12, "offset": [2.2, 0, 8.5]}]`:
  linear colour, size of the glow, radius of the light on the ground (at most
  12 m) and where the lamp is on the prop, in Blender's axes. They shine from
  dusk to dawn, or always with `"always": true`. The prop's origin must be at
  the ground, where the light falls.
- `instances`: `[model, east, north, up, heading, scale]` in Blender
  coordinates (metres; heading in radians, counter-clockwise from above).
- `lod_distances`: where each next level starts, in metres from the player.

Each prop is loaded once. In a streamed world SARE builds the copies within
700 m of the player only, each at the level for its distance, so a map can
hold tens of thousands of trees. Small worlds draw every copy,
each at the level for its distance too. Limits: 512 props, 4 levels each, a million copies.

A big world can be a `.gltf` with several `.bin` files and PNG textures
beside it instead of one `.glb`. Each file then stays small enough for
servers to send to joining players (at most 64 MB per file, 512 MB per
pack).

## Licences and what you may include

Only put files in a pack that you made or are allowed to share, and say so in
`license`. Never include files from GTA San Andreas or other Rockstar games,
or anything converted from them. Good sources of free assets are CC0
libraries such as Poly Haven and Kenney; keep their licence notes in the pack.

## The example pack

`content/example-town` is generated by
[`tools/make-example-pack.py`](../tools/make-example-pack.py) from code, so it
contains no third-party assets. It shows: a textured ground, roads, coloured
buildings, a jump ramp, stairs, `NOCOL_Flowers` you can walk through and
`COL_EdgeWalls` that stop you at the edge. Open `world.glb` in Blender
(*File → Import → glTF 2.0*) to see how it is built, then change it.

## The RP Town pack

`content/sare-rp-town` is a bigger example made in Blender by
[`tools/blender/make_rp_town.py`](../tools/blender/make_rp_town.py): a
roleplay town with a police station, hospital, bank, shops and garages,
plus customisable characters and nine cars. It is the map of the **SARE RP Town** server template; see
[its README](../server-data/resources/[sare-rp]/README.md).

## Testing without a window

`sa-runtime --probe-standalone --content my-world` loads the pack, checks
that the spawn point stands on solid ground and lets the player stand for ten
seconds, then prints the triangle and texture counts. With characters and vehicles
it also poses each animation and drives every car for a few seconds. It is quick and needs
no graphics card, so it also works in CI.
