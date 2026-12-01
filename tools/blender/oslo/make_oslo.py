"""Build the SARE RP Oslo content pack in Blender (greybox stage).

Run from the repository root with Blender 4.2+ (or the `bpy` Python module):

    blender -b --factory-startup --python tools/blender/oslo/make_oslo.py
    python3 tools/blender/oslo/make_oslo.py            # with `pip install bpy`

Options after `--` (or plain arguments with `python3`):
    --out DIR        the pack folder to write (default content/sare-rp-oslo)
    --blend PATH     also save the editable .blend file
    --map PATH       write a top-down map PNG of what was built (no Blender render needed)
    --no-export      only build the scene
    --rp DIR         the [sare-rp] resources to write the RP places into
                     (default server-data/resources/[sare-rp]); --no-rp skips it
    --rp-only        only write the RP places (fast; the pack keeps old buildings)

What it builds, from `map-data.png` (made by extract_reference.py) and
`layout.py`:
  - the ground in 515 m tiles, each with its own small texture (water,
    parks, pavement, the streets of the reference painted in), and hills
  - the main roads as real road ribbons, bridges over water
  - a see-through water surface at sea level (`WATER`: swimmable, not solid)
  - one box building per lot, sized and coloured by district, facing the
    nearest street
  - greybox landmarks (Operaen, Oslo S, Rådhuset, Slottet, ...)
  - an invisible wall round the edge
  - the places of the SARE RP server (layout.py SPAWN_SQUARES, CORE_SITES,
    JOB_SITES), kept free of buildings and written to its Lua files

Coordinates are Blender's: X = east, Y = north, Z = up, in metres; the
world origin is the centre of the reference map. Everything is made from
code, so the pack is CC0 like the script.
"""
import math
import os
import random
import shutil
import sys

import bpy
import numpy as np
from PIL import Image
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import layout as L  # noqa: E402

PX = L.PX
W, H = L.SIZE
TILE_PX = 80                 # one ground tile is 80 px = 515 m
GRID_PX = 4                  # ground mesh vertex every 4 px = 26 m on hills and coasts
TEX_SCALE = 2                # ground texture pixels per reference pixel (3.2 m per texel)
SEA = -3.0                   # sea floor
ROAD_WIDTH = {'motorway': 22.0, 'main': 14.0}
rng = random.Random(11)


def args():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    opts = {'out': os.path.join(ROOT, 'content/sare-rp-oslo'), 'blend': None, 'map': None,
            'export': True, 'rp': RP_DIR, 'rp_only': False}
    i = 0
    while i < len(argv):
        key = argv[i]
        if key == '--rp-only':
            opts['rp_only'] = True
            i += 1
            continue
        if key == '--no-rp':
            opts['rp'] = None
            i += 1
            continue
        if key == '--no-export':
            opts['export'] = False
            i += 1
            continue
        opts[key.lstrip('-')] = os.path.abspath(argv[i + 1])
        i += 2
    return opts


# --- Map data ---------------------------------------------------------------

def to_m(px, py):
    return ((px - W / 2) * PX, (H / 2 - py) * PX)


def to_px(x, y):
    return (x / PX + W / 2, H / 2 - y / PX)


data = np.asarray(Image.open(os.path.join(HERE, 'map-data.png')).convert('RGB'))
CLS = np.where(data[..., 0] < 64, 0, np.where(data[..., 0] < 192, 1, 2))   # 0 water, 1 green, 2 built-up
def clean_streets(raw):
    """Keep the long street lines of the reference, thinned to one pixel."""
    from skimage.morphology import remove_small_objects, skeletonize
    return skeletonize(remove_small_objects(raw, max_size=40))


STREET = clean_streets(data[..., 1] > 127)
WATER = CLS == 0


def chaikin(points, rounds=3):
    pts = [np.array(p, float) for p in points]
    for _ in range(rounds):
        out = [pts[0]]
        for a, b in zip(pts[:-1], pts[1:]):
            out += [a * 0.75 + b * 0.25, a * 0.25 + b * 0.75]
        out.append(pts[-1])
        pts = out
    return pts


def resample(points, step):
    """Points every `step` metres along a polyline (in metres)."""
    out = [points[0]]
    carry = 0.0
    for a, b in zip(points[:-1], points[1:]):
        seg = np.linalg.norm(b - a)
        t = step - carry
        while t <= seg:
            out.append(a + (b - a) * (t / seg))
            t += step
        carry = seg - (t - step)
    if np.linalg.norm(out[-1] - points[-1]) > 0.5:
        out.append(points[-1])
    return out


ROAD_LINES = {}
for name, (kind, pts) in L.ROADS.items():
    metres = [np.array(to_m(*p)) for p in chaikin(pts)]
    ROAD_LINES[name] = (kind, resample(metres, 8.0))


def road_mask():
    """Pixels covered by a main road ribbon (plus a 4 m verge)."""
    img = Image.new('L', (W, H), 0)
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for kind, line in ROAD_LINES.values():
        width = (ROAD_WIDTH[kind] + 8) / PX
        d.line([to_px(*p) for p in line], fill=255, width=max(1, int(round(width))), joint='curve')
    return np.asarray(img) > 0


ROAD = road_mask()

# Grid spacing (m) of the side streets added to each kind of district, so
# every city block is walkable and no bigger than this.
GRID_SPACING = {'centre': 85, 'highrise': 75, 'city': 95, 'mixed': 110, 'industry': 140}


def district_index():
    """Which district every pixel belongs to (nearest label)."""
    yy, xx = np.mgrid[0:H, 0:W]
    best = np.full((H, W), np.inf)
    out = np.zeros((H, W), np.int16)
    for i, (name, (cx, cy), _) in enumerate(L.DISTRICTS):
        dist = ((xx - cx) ** 2 + (yy - cy) ** 2) * L.DISTRICT_REACH.get(name, 1.0) ** -2
        closer = dist < best
        best = np.where(closer, dist, best)
        out = np.where(closer, i, out)
    return out


DISTRICT = district_index()


def side_streets():
    """A street grid per district, turned to match the streets of the reference."""
    from PIL import ImageDraw
    sx = nd.sobel(STREET.astype(float), 1)
    sy = nd.sobel(STREET.astype(float), 0)
    grid = np.zeros((H, W), bool)
    for i, (name, (cx, cy), kind) in enumerate(L.DISTRICTS):
        if kind not in GRID_SPACING:
            continue
        inside = DISTRICT == i
        jxx, jyy, jxy = (float((a * inside).sum()) for a in (sx * sx, sy * sy, sx * sy))
        angle = math.radians(L.GRID_ANGLES[name]) if name in L.GRID_ANGLES else 0.5 * math.atan2(2 * jxy, jxx - jyy)
        print(f'  {name}: side streets at {math.degrees(angle) % 90:.0f} degrees')
        step = GRID_SPACING[kind] / PX
        c, s = math.cos(angle), math.sin(angle)
        reach = 400
        img = Image.new('L', (W, H), 0)
        draw = ImageDraw.Draw(img)
        for k in range(-int(reach / step), int(reach / step) + 1):
            off = k * step
            for (ux, uy), (vx, vy) in (((c, s), (-s, c)), ((-s, c), (c, s))):
                ax, ay = cx + ux * off - vx * reach, cy + uy * off - vy * reach
                bx, by = cx + ux * off + vx * reach, cy + uy * off + vy * reach
                draw.line([(ax, ay), (bx, by)], fill=255, width=1)
        grid |= (np.asarray(img) > 0) & inside
    return grid & (CLS == 2)


def street_mask():
    """Side streets: the reference's own streets in the leafy districts, a
    clean grid in the city districts (the reference is too busy there)."""
    in_city = np.array([d[2] in GRID_SPACING for d in L.DISTRICTS])[DISTRICT]
    return (STREET & ~in_city) | side_streets()


STREET = street_mask()


def height_field():
    """Terrain height (m) for every reference pixel."""
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    hills = np.zeros((H, W))
    for _, (cx, cy), radius, height in L.HILLS:
        hills += height * np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * (radius * 0.55) ** 2))
    coast = np.clip(nd.distance_transform_edt(~WATER) / 25.0, 0, 1)
    coast = coast * coast * (3 - 2 * coast)
    land = 0.6 + hills * coast
    # Main roads are levelled across (no side tilt): smooth the ground along them.
    smooth = nd.gaussian_filter(land, 3)
    land = np.where(ROAD, smooth, land)
    hf = np.where(WATER, SEA, land)
    return nd.gaussian_filter(hf, 1.2)


HF = height_field()


def height_at(x, y):
    px, py = to_px(x, y)
    return float(nd.map_coordinates(HF, [[py], [px]], order=1, mode='nearest')[0])


# --- Mesh parts -------------------------------------------------------------

class Part:
    """One mesh: a material and a collision role (``''``, ``NOCOL_``, ``COL_``)."""

    def __init__(self, name, material):
        self.name, self.material = name, material
        self.verts, self.faces, self.uvs, self.colors = [], [], [], []

    def face(self, pts, color, uvs=None, uv_scale=3.0):
        a, b, c = (np.array(p, dtype=float) for p in pts[:3])
        n = np.cross(b - a, c - a)
        n = n / (np.linalg.norm(n) or 1.0)
        base = len(self.verts)
        if uvs is None:
            uvs = []
            for p in pts:
                if abs(n[2]) > 0.7:
                    u, v = p[0], p[1]
                else:
                    t = np.array([-n[1], n[0], 0.0])
                    t /= (np.linalg.norm(t) or 1.0)
                    u, v = float(np.dot(p, t)), p[2]
                uvs.append((u / uv_scale, v / uv_scale))
        self.verts.extend(tuple(float(c) for c in p) for p in pts)
        self.faces.append(tuple(range(base, base + len(pts))))
        self.uvs.append(uvs)
        self.colors.append(color)

    def prism(self, ring, z0, z1, color, top=True, uv_scale=3.0, roof=None):
        """Walls round a counter-clockwise ring of (x, y), plus a flat top
        (on `roof`, another part, when given)."""
        for i in range(len(ring)):
            (ax, ay), (bx, by) = ring[i], ring[(i + 1) % len(ring)]
            self.face([(ax, ay, z0), (bx, by, z0), (bx, by, z1), (ax, ay, z1)], color, uv_scale=uv_scale)
        if top:
            (roof or self).face([(x, y, z1) for x, y in ring], color, uv_scale=uv_scale)


PARTS = {}


def part(name, material, role=''):
    key = (name, role)
    if key not in PARTS:
        PARTS[key] = Part(f'{role}{name}', material)
    return PARTS[key]


def hexcol(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (1.0,)


WHITE = (1, 1, 1, 1)


def rect(cx, cy, w, d, angle):
    """Corners of a w x d rectangle turned by `angle`, counter-clockwise."""
    c, s = math.cos(angle), math.sin(angle)
    out = []
    for ux, uy in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)):
        out.append((cx + ux * c - uy * s, cy + ux * s + uy * c))
    return out


# --- Ground -----------------------------------------------------------------

def ground_texture(x0, y0):
    """RGB texels for the tile whose top-left reference pixel is (x0, y0)."""
    x1, y1 = min(x0 + TILE_PX, W), min(y0 + TILE_PX, H)
    cls = np.full((TILE_PX, TILE_PX), 0)
    street = np.zeros((TILE_PX, TILE_PX), bool)
    depth = np.full((TILE_PX, TILE_PX), SEA)
    cls[:y1 - y0, :x1 - x0] = CLS[y0:y1, x0:x1]
    street[:y1 - y0, :x1 - x0] = STREET[y0:y1, x0:x1]
    depth[:y1 - y0, :x1 - x0] = HF[y0:y1, x0:x1]
    k = TEX_SCALE
    cls, street, depth = (np.kron(a, np.ones((k, k), a.dtype)) for a in (cls, street, depth))
    noise = np.asarray(np.random.default_rng(x0 * 7919 + y0).normal(0, 0.035, cls.shape))
    rgb = np.zeros(cls.shape + (3,))
    rgb[cls == 2] = (0.70, 0.69, 0.66)                       # pavement and yards
    rgb[cls == 1] = (0.30, 0.50, 0.22)                       # grass and forest
    sea = np.clip((0.4 - depth) / 3.5, 0, 1)[..., None]
    rgb = np.where((cls == 0)[..., None], (0.16, 0.36, 0.55) * (1 - 0.35 * sea), rgb)
    rgb = np.where(((cls != 0) & street)[..., None], (0.28, 0.28, 0.30), rgb)
    rgb = np.clip(rgb + noise[..., None], 0, 1)
    return rgb


def build_ground(images):
    for ty in range(0, H, TILE_PX):
        for tx in range(0, W, TILE_PX):
            name = f'Ground_{tx // TILE_PX:02d}_{ty // TILE_PX:02d}'
            images[name] = ground_texture(tx, ty)
            p = part('GROUND_' + name, name)
            hx = min(tx + TILE_PX, W)
            hy = min(ty + TILE_PX, H)
            patch = HF[ty:hy + 1, tx:hx + 1]
            flat = float(patch.max() - patch.min()) < 0.05
            step = TILE_PX if flat else GRID_PX
            xs = list(range(tx, hx, step)) + [hx]
            ys = list(range(ty, hy, step)) + [hy]

            def vert(px, py):
                x, y = to_m(px, py)
                z = HF[min(py, H - 1), min(px, W - 1)]
                return (x, y, float(z)), ((px - tx) / TILE_PX, 1 - (py - ty) / TILE_PX)

            for j in range(len(ys) - 1):
                for i in range(len(xs) - 1):
                    corners = [vert(xs[i], ys[j + 1]), vert(xs[i + 1], ys[j + 1]),
                               vert(xs[i + 1], ys[j]), vert(xs[i], ys[j])]
                    p.face([c[0] for c in corners], WHITE, uvs=[c[1] for c in corners])


# --- Roads ------------------------------------------------------------------

def build_roads():
    # Roads are seen from far away: GROUND_ keeps them drawn to the horizon.
    road = part('GROUND_Roads', 'asphalt')
    lines = part('GROUND_RoadLines', 'paint', 'NOCOL_')
    deck = part('GROUND_Bridges', 'concrete')
    for kind, line in ROAD_LINES.values():
        half = ROAD_WIDTH[kind] / 2
        left, right, zs = [], [], []
        for i, p in enumerate(line):
            a = line[max(i - 1, 0)]
            b = line[min(i + 1, len(line) - 1)]
            d = b - a
            d = d / (np.linalg.norm(d) or 1.0)
            n = np.array([-d[1], d[0]])
            ground = max(height_at(*(p + n * half)), height_at(*p), height_at(*(p - n * half)))
            zs.append(max(ground, 0.0) + 0.3 if ground > SEA + 0.5 else 1.5)
            left.append(p + n * half)
            right.append(p - n * half)
        # Bridges: any stretch over water sits 1.5 m above the sea and gets a deck.
        for i in range(len(line) - 1):
            z0, z1 = zs[i], zs[i + 1]
            quad = [(*right[i], z0), (*right[i + 1], z1), (*left[i + 1], z1), (*left[i], z0)]
            road.face(quad, WHITE, uv_scale=8.0)
            # skirts down into the ground hide gaps on slopes
            over_water = height_at(*line[i]) < -0.5
            target = deck if over_water else road
            for a, b, za, zb in ((left[i], left[i + 1], z0, z1), (right[i + 1], right[i], z1, z0)):
                target.face([(*a, za - 1.2), (*b, zb - 1.2), (*b, zb), (*a, za)], WHITE)
            # centre line, dashed on main roads
            if kind == 'motorway' or i % 2 == 0:
                c0, c1 = (left[i] + right[i]) / 2, (left[i + 1] + right[i + 1]) / 2
                d = c1 - c0
                d = d / (np.linalg.norm(d) or 1.0)
                n = np.array([-d[1], d[0]]) * 0.12
                colour = hexcol('f2c230') if kind == 'motorway' else hexcol('f4f1e6')
                lines.face([(*(c0 - n), z0 + 0.03), (*(c1 - n), z1 + 0.03), (*(c1 + n), z1 + 0.03),
                            (*(c0 + n), z0 + 0.03)], colour)


# --- Buildings --------------------------------------------------------------

PALETTES = {
    'centre': ['e3ddd0', 'd9c39a', 'c9b8a0', 'b7aa98', 'efe8da', 'a65a42'],
    'highrise': ['c9d4e6', 'a8b4c0', 'e0e4e8', '8e9aa6'],
    'city': ['d8b48a', 'c97f5a', 'e3d3b0', 'b5745a', 'd9c39a', 'a9b59a', 'e6c37a'],
    'mixed': ['d0ccc4', 'b8bcc0', 'e3ddd0', 'a6a29a'],
    'villa': ['f2f2ee', 'e8d9b0', 'c8322d', 'f0e0b0', 'b0c8d8', '6b8f5a', 'e3ddd0'],
    'industry': ['9a9a98', 'b8bcc0', '7a8088', 'a6a29a'],
}
ROOFS = ['5a3a30', '3a3c40', '7a4a3a', '4a4e52']


def district_kinds():
    """The district kind of every pixel (index into KIND_NAMES)."""
    lookup = np.array([KIND_NAMES.index(d[2]) for d in L.DISTRICTS], np.int16)
    return lookup[DISTRICT]


KIND_NAMES = list(L.KINDS)
BLOCK_KINDS = ('centre', 'highrise', 'city', 'mixed', 'industry')


def build_blocks(kind_px, blocked):
    """City blocks: every patch of land between streets becomes buildings.

    Each block is outlined (3 m back from the street, which leaves a pavement),
    cut into lots about `spacing` metres wide along the block's own direction,
    and every lot is raised to its own height.
    """
    from shapely.geometry import Polygon, box
    from shapely import affinity
    from skimage.measure import find_contours, label
    walls = part('Buildings', 'facade')
    flat_roofs = part('FlatRoofs', 'concrete')
    # Far away the lots of a block merge into one plain box (FAR_: drawn only
    # where the detailed buildings are not loaded).
    far = part('FAR_Blocks', 'plain')
    city = np.isin(kind_px, [KIND_NAMES.index(k) for k in BLOCK_KINDS]) & ~blocked
    labels = label(city, connectivity=1)
    count = 0
    from scipy.ndimage import find_objects
    for region, sl in enumerate(find_objects(labels), start=1):
        if sl is None:
            continue
        mask = labels[sl] == region
        if mask.sum() < 3:
            continue
        y0, x0 = sl[0].start, sl[1].start
        padded = np.pad(mask.astype(float), 1)
        for contour in find_contours(padded, 0.5):
            pts = [to_m(x0 + c[1] - 1 + 0.5, y0 + c[0] - 1 + 0.5) for c in contour]
            if len(pts) < 4:
                continue
            poly = Polygon(pts).buffer(0)
            if poly.is_empty or poly.area < 120:
                continue
            poly = poly.simplify(2.0)
            cy_, cx_ = int(np.mean(np.nonzero(mask)[0])) + y0, int(np.mean(np.nonzero(mask)[1])) + x0
            k = KIND_NAMES[kind_px[min(cy_, H - 1), min(cx_, W - 1)]]
            spacing, _, (hmin, hmax) = L.KINDS[k]
            # cut along the block's own direction
            mrr = poly.minimum_rotated_rectangle
            c = list(mrr.exterior.coords)
            angle = math.degrees(math.atan2(c[1][1] - c[0][1], c[1][0] - c[0][0]))
            centre = poly.centroid
            local = affinity.rotate(poly, -angle, origin=centre)
            bx0, by0, bx1, by1 = local.bounds
            nx = max(1, round((bx1 - bx0) / spacing))
            ny = max(1, round((by1 - by0) / spacing))
            heights = []
            for i in range(nx):
                for j in range(ny):
                    cell = box(bx0 + (bx1 - bx0) * i / nx, by0 + (by1 - by0) * j / ny,
                               bx0 + (bx1 - bx0) * (i + 1) / nx, by0 + (by1 - by0) * (j + 1) / ny)
                    piece = local.intersection(cell)
                    for g in getattr(piece, 'geoms', [piece]):
                        if g.geom_type != 'Polygon' or g.area < 60:
                            continue
                        g = affinity.rotate(g, angle, origin=centre).simplify(0.5)
                        ring = list(g.exterior.coords)[:-1]
                        if g.exterior.is_ccw is False:
                            ring.reverse()
                        if len(ring) < 3:
                            continue
                        z0 = min(height_at(x, y) for x, y in ring) - 0.5
                        h = rng.uniform(hmin, hmax)
                        if k != 'industry':
                            h = round(h / 3.2) * 3.2 + 1.0
                        colour = hexcol(rng.choice(PALETTES[k]))
                        walls.prism(ring, z0, z0 + 0.5 + h, colour, roof=flat_roofs)
                        heights.append((g.area, h, z0, colour))
                        count += 1
            if heights:
                area = sum(e[0] for e in heights)
                h = sum(e[0] * e[1] for e in heights) / area
                z0 = min(e[2] for e in heights)
                colour = tuple(sum(e[0] * e[3][c] for e in heights) / area * 0.9 for c in range(3)) + (1.0,)
                # smooth the outline: no thin spikes where the block narrows
                shape = poly.buffer(-4).buffer(4).simplify(3.0)
                for g in getattr(shape, 'geoms', [shape]):
                    if g.geom_type != 'Polygon' or g.area < 150:
                        continue
                    ring = list(g.exterior.coords)[:-1]
                    if not g.exterior.is_ccw:
                        ring.reverse()
                    far.prism(ring, z0, z0 + 0.5 + h, colour, roof=far)
    return count


def landmark_mask():
    """Pixels kept free for the landmarks (plus 10 m round them)."""
    from PIL import ImageDraw
    img = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(img)
    for _, kind, (lx, ly), (w, dd), angle in L.LANDMARKS:
        x, y = to_m(lx, ly)
        ring = rect(x, y, w + 20, dd + 20, math.radians(angle))
        d.polygon([to_px(*p) for p in ring], fill=255)
    return np.asarray(img) > 0


# --- Water ---------------------------------------------------------------------

WATER_LEVEL = 0.0
WATER_CELL = 4               # px per water quad side (26 m)


def build_water():
    """A see-through water surface at sea level over the fjord and lakes.

    `WATER` meshes are never solid; the game lets players swim below them.
    Cells touching water are merged into long strips per row, so the whole
    fjord is a few thousand triangles.
    """
    wet = nd.binary_dilation(WATER, iterations=WATER_CELL)
    p = part('GROUND_Water', 'water', 'NOCOL_')
    color = hexcol('#3f7f9a')
    quads = 0
    for py in range(0, H, WATER_CELL):
        row = wet[py:py + WATER_CELL].any(axis=0)
        cells = [row[px:px + WATER_CELL].any() for px in range(0, W, WATER_CELL)]
        i = 0
        while i < len(cells):
            if not cells[i]:
                i += 1
                continue
            j = i
            while j < len(cells) and cells[j]:
                j += 1
            x0, x1 = i * WATER_CELL, min(j * WATER_CELL, W)
            y0, y1 = py, min(py + WATER_CELL, H)
            pts = [to_m(x0, y1), to_m(x1, y1), to_m(x1, y0), to_m(x0, y0)]
            p.face([(x, y, WATER_LEVEL) for x, y in pts], color, uv_scale=40.0)
            quads += 1
            i = j
    print(f'water: {quads} strips')


# --- RP server places ---------------------------------------------------------

ANCHOR = (2500.0, -1670.0)   # game world position of the pack's origin
RP_DIR = os.path.join(ROOT, 'server-data', 'resources', '[sare-rp]')


def open_ground():
    """Pixels a place may stand on: dry, off the main roads and landmarks, not steep."""
    gy, gx = np.gradient(HF, PX)
    flat = np.hypot(gx, gy) < 0.08
    return (CLS != 0) & ~ROAD & ~landmark_mask() & flat


def rp_places():
    """Every RP place in metres: {'spawns': [...], 'core': {...}, 'jobs': {...}}.

    A point is (x, y, z, heading) in pack metres, snapped to open ground.
    Also returns the sites (lists of points) that stay free of buildings.
    """
    _, (iy, ix) = nd.distance_transform_edt(~open_ground(), return_indices=True)

    def snapped(px):
        qx, qy = min(max(int(round(px[0])), 0), W - 1), min(max(int(round(px[1])), 0), H - 1)
        return to_m(ix[qy, qx], iy[qy, qx])

    def at(x, y, heading):
        return (x, y, height_at(x, y) + 0.2, float(heading) % 360)

    def site(centre, places):
        cx, cy = snapped(centre)
        return {k: at(cx + dx, cy + dy, h) for k, ((dx, dy), h) in places.items()}

    sites = []
    spawns = []
    for _, centre in L.SPAWN_SQUARES:
        cx, cy = snapped(centre)
        # Face away from the middle of the square (0 = north).
        ring = [at(cx + 7 * math.sin(a), cy + 7 * math.cos(a), math.degrees(a))
                for a in (i * math.pi / 4 for i in range(8))]
        spawns += ring
        sites.append(ring)
    core = {}
    for centre, places in L.CORE_SITES:
        points = site(centre, places)
        core.update(points)
        sites.append(list(points.values()))
    core['atms'] = [at(*snapped(px), h) for px, h in L.ATMS]
    sites += [[p] for p in core['atms']]
    jobs = {}
    for job, (centre, places) in L.JOB_SITES.items():
        jobs[job] = site(centre, places)
        sites.append(list(jobs[job].values()))
    jobs['courier']['dropoffs'] = [at(*snapped(px), h) for px, h in L.COURIER_DROPOFFS]
    sites += [[p] for p in jobs['courier']['dropoffs']]
    return {'spawns': spawns, 'core': core, 'jobs': jobs}, sites


RP, RP_SITES = rp_places()


# A plain building beside each RP site, so players can find it: footprint
# (width along the site, depth, height) in metres, wall colour and the
# colour of the band round the top (also its colour on the map).
RP_BUILDINGS = {
    'police': ((30, 18, 13), '33507e', 'f2f2f2'),
    'ems': ((36, 22, 16), 'eef0f2', 'c8202a'),
    'mechanic': ((28, 18, 8), '8d9399', 'e07b1a'),
    'courier': ((30, 20, 9), 'b0b4b8', '2b7a3d'),
    'bank': ((22, 16, 12), 'd8c9a8', '1f6b45'),
    'clothes': ((18, 12, 7), 'f0ebe3', '7a3d8c'),
    'shop_247': ((16, 12, 5), 'f4f4f4', 'd9261c'),
    'shop_gas': ((10, 8, 4), 'f4f4f4', 'e8b21c'),
    'dealer': ((26, 16, 7), 'cfd8e0', '2a2c30'),
    'garage': ((24, 18, 10), '9fa4a8', 'f2c230'),
}


def rp_buildings():
    """[(name, ring, z0, z1, wall, band, front)] for RP_BUILDINGS: each stands
    on the side of its site with the most open ground, facing the site."""
    sites = {job: list(points.values()) for job, points in RP['jobs'].items()}
    for key in RP_BUILDINGS:
        if key in RP['core']:
            sites[key] = [RP['core'][key]]
    sites['dealer'] = [RP['core']['dealer'], RP['core']['dealer_delivery']]
    sites['garage'] = [RP['core']['garage'], RP['core']['garage_spawn']]
    sites['courier'] = [p for k, p in RP['jobs']['courier'].items() if k != 'dropoffs']
    free = open_ground()
    out = []
    for name, ((w, d, h), wall, band) in RP_BUILDINGS.items():
        pts = np.array([p[:2] for p in sites[name]])
        cx, cy = pts.mean(axis=0)
        spread = float(np.max(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)))
        best = None
        for i in range(8):
            a = i * math.pi / 4
            reach = spread + 6 + d / 2
            x, y = cx + reach * math.sin(a), cy + reach * math.cos(a)
            ring = rect(x, y, w, d, -a)
            samples = [(x + (u * w / 2) * math.cos(-a) - (v * d / 2) * math.sin(-a),
                        y + (u * w / 2) * math.sin(-a) + (v * d / 2) * math.cos(-a))
                       for u in (-1, -0.5, 0, 0.5, 1) for v in (-1, 0, 1)]
            ok = 0
            for sx, sy in samples:
                px, py = to_px(sx, sy)
                ok += 0 <= px < W and 0 <= py < H and bool(free[int(py), int(px)])
            heights = [height_at(*c) for c in ring]
            score = ok - (max(heights) - min(heights)) * 0.5
            if best is None or score > best[0]:
                best = (score, ring, heights, a)
        _, ring, heights, a = best
        z0 = min(heights) - 0.5
        out.append((name, ring, z0, max(heights) + h, hexcol(wall), hexcol(band), a))
    return out


RP_HOUSES = rp_buildings()


def places_mask():
    """Pixels kept free of buildings round the RP places."""
    yy, xx = np.mgrid[0:H, 0:W]
    mask = np.zeros((H, W), bool)
    for site in RP_SITES:
        pts = np.array([to_px(p[0], p[1]) for p in site])
        cx, cy = pts.mean(axis=0)
        reach = (np.max(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)) * PX + L.CLEAR_M + 10) / PX
        mask |= (xx - cx) ** 2 + (yy - cy) ** 2 <= reach * reach
    for _, ring, *_ in RP_HOUSES:
        pts = np.array([to_px(x, y) for x, y in ring])
        cx, cy = pts.mean(axis=0)
        reach = np.max(np.hypot(pts[:, 0] - cx, pts[:, 1] - cy)) + 8 / PX
        mask |= (xx - cx) ** 2 + (yy - cy) ** 2 <= reach * reach
    return mask


def lua_point(p, vector):
    x, y, z, h = ANCHOR[0] + p[0], ANCHOR[1] + p[1], p[2], p[3]
    if vector:
        return 'vector4(%.2f, %.2f, %.2f, %.1f)' % (x, y, z, h)
    return '{ x = %.2f, y = %.2f, z = %.2f, heading = %.1f }' % (x, y, z, h)


def lua_table(entries, indent, vector):
    lines = []
    pad = '  ' * indent
    for key, value in entries.items():
        if isinstance(value, list):
            lines.append(f'{pad}{key} = {{')
            lines += [f'{pad}  {lua_point(p, vector)},' for p in value]
            lines.append(f'{pad}}},')
        else:
            lines.append(f'{pad}{key} = {lua_point(value, vector)},')
    return lines


JOB_BEGIN = '-- BEGIN sare-rp-oslo: GENERATED by tools/blender/oslo/make_oslo.py (layout.py JOB_SITES)'
JOB_END = '-- END sare-rp-oslo'


def write_rp(rp_dir):
    """Write the Oslo places into the SARE RP resources."""
    def save(path, lines):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
        print('wrote', path)

    head = ['-- GENERATED by tools/blender/oslo/make_oslo.py from layout.py (SPAWN_SQUARES,',
            '-- CORE_SITES, ATMS). San Andreas world coordinates of the SARE RP Oslo content',
            '-- pack (pack metres x, y become 2500 + x, -1670 + y). Edit layout.py and',
            '-- run the script again.']
    save(os.path.join(rp_dir, 'sare_rp_core', 'shared', 'locations-oslo.lua'),
         head + ['RPMaps = RPMaps or {}', "RPMaps['sare-rp-oslo'] = {"]
         + lua_table({'spawns': RP['spawns'], **RP['core']}, 1, False) + ['}'])
    spawns = head[:1] + ['-- New characters start at Oslo S, Majorstuen and Grünerløkka.',
                         "if GetConvar('content_pack', 'sare-rp-town') ~= 'sare-rp-oslo' then return end"]
    spawns += ["spawnpoint 'oslo_spawn%d' %s" % (i + 1, lua_point(p, False)) for i, p in enumerate(RP['spawns'])]
    save(os.path.join(rp_dir, 'sare-rp-map', 'oslo.lua'), spawns)
    for job, places in RP['jobs'].items():
        path = os.path.join(rp_dir, f'sare_job_{job}', 'config.lua')
        with open(path, encoding='utf-8') as f:
            text = f.read()
        block = [JOB_BEGIN, "Config.MapLocations['sare-rp-oslo'] = {"] + lua_table(places, 1, True) + ['}', JOB_END]
        start, end = text.find('-- BEGIN sare-rp-oslo'), text.find(JOB_END)
        if start < 0 or end < 0:
            raise SystemExit(f'{path}: add the {JOB_END} markers first')
        text = text[:start] + '\n'.join(block) + text[end + len(JOB_END):]
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        print('wrote', path)


def build_rp_houses():
    """The RP buildings: walls with windows, a flat roof, a coloured band
    round the top and a dark door facing the site."""
    walls = part('RPBuildings', 'facade')
    roof = part('RPRoofs', 'concrete')
    trim = part('RPTrim', 'plain', 'NOCOL_')
    for name, ring, z0, z1, wall, band, a in RP_HOUSES:
        if name == 'shop_gas':
            # a fuel canopy over the pumps, and a small kiosk behind it
            x, y = np.mean(ring, axis=0)
            cx, cy = x - (8 + 4) * math.sin(a), y - (8 + 4) * math.cos(a)
            for u in (-1, 1):
                for v in (-1, 1):
                    px = cx + u * 7 * math.cos(-a) - v * 4 * math.sin(-a)
                    py = cy + u * 7 * math.sin(-a) + v * 4 * math.cos(-a)
                    walls.prism(rect(px, py, 0.5, 0.5, -a), z0, z0 + 5.5, hexcol('d0d0d0'), top=False)
            canopy = rect(cx, cy, 18, 12, -a)
            trim.prism(canopy, z0 + 5.5, z0 + 6.3, band)
        walls.prism(ring, z0, z1, wall, roof=roof)
        big = rect(*np.mean(ring, axis=0), *(np.hypot(*np.subtract(ring[1], ring[0])) + 0.3,
                                             np.hypot(*np.subtract(ring[2], ring[1])) + 0.3), -a)
        trim.prism(big, z1 - 1.8, z1 - 0.4, band, top=False)
        # the door, on the wall facing the site (ring[0] -> ring[1])
        (ax, ay), (bx, by) = ring[0], ring[1]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        ox, oy = -0.08 * math.sin(a), -0.08 * math.cos(a)
        ux, uy = (bx - ax), (by - ay)
        n = math.hypot(ux, uy) or 1.0
        ux, uy = ux / n * 1.6, uy / n * 1.6
        zg = height_at(mx, my)
        trim.face([(mx - ux + ox, my - uy + oy, zg - 0.3), (mx + ux + ox, my + uy + oy, zg - 0.3),
                   (mx + ux + ox, my + uy + oy, zg + 3.0), (mx - ux + ox, my - uy + oy, zg + 3.0)],
                  hexcol('22262a'))


def build_buildings():
    blocked = (CLS != 2) | STREET | ROAD | landmark_mask() | places_mask()
    kind_px = district_kinds()
    count = build_blocks(kind_px, blocked)
    blocked = blocked | np.isin(kind_px, [KIND_NAMES.index(k) for k in BLOCK_KINDS])
    # distance (px) from every pixel to the nearest street/road/water/green pixel,
    # and which pixel that is, so buildings can face the street.
    dist, (iy, ix) = nd.distance_transform_edt(~blocked, return_indices=True)
    streety = STREET | ROAD
    sdist, (sy, sx) = nd.distance_transform_edt(~streety, return_indices=True)
    centres = np.array([d[1] for d in L.DISTRICTS], float)
    kinds = [d[2] for d in L.DISTRICTS]
    plain = part('Houses', 'plain')
    roofs = part('Roofs', 'plain')
    taken = np.zeros((H, W), bool)
    spacing_min = min(k[0] for k in L.KINDS.values()) / PX
    step = spacing_min * 0.85
    gy = np.arange(4, H - 4, step)
    gx = np.arange(4, W - 4, step)
    for py0 in gy:
        for px0 in gx:
            px = px0 + rng.uniform(-step * 0.3, step * 0.3)
            py = py0 + rng.uniform(-step * 0.3, step * 0.3)
            ix0, iy0 = int(px), int(py)
            if blocked[iy0, ix0] or taken[iy0, ix0]:
                continue
            k = kinds[int(np.argmin(((centres - (px, py)) ** 2).sum(1)))]
            spacing, (fmin, fmax), (hmin, hmax) = L.KINDS[k]
            # sparser kinds skip some candidates so their spacing holds
            if rng.random() > (spacing_min * PX / spacing) ** 2 * 1.4:
                continue
            room = dist[iy0, ix0] * PX - 1.0
            if room < fmin * 0.45:
                continue
            w = min(rng.uniform(fmin, fmax), room * 1.9)
            d = min(rng.uniform(fmin, fmax), room * 1.9)
            # face the nearest street
            vx = (sx[iy0, ix0] - px) * PX
            vy = -(sy[iy0, ix0] - py) * PX
            angle = math.atan2(vy, vx) if (vx or vy) else 0.0
            x, y = to_m(px, py)
            ring = rect(x, y, w, d, angle)
            z0 = min(height_at(cx, cy) for cx, cy in ring) - 0.5
            h = rng.uniform(hmin, hmax)
            colour = hexcol(rng.choice(PALETTES[k]))
            plain.prism(ring, z0, z0 + 0.5 + h, colour, top=False)
            gable(roofs, ring, z0 + 0.5 + h, min(w, d) * 0.35, hexcol(rng.choice(ROOFS)))
            r = int(max(w, d) / PX / 2) + 1
            taken[max(iy0 - r, 0):iy0 + r + 1, max(ix0 - r, 0):ix0 + r + 1] = True
            count += 1
    return count


def gable(p, ring, z, rise, colour):
    a, b, c, d = ring
    m1 = ((a[0] + d[0]) / 2, (a[1] + d[1]) / 2)
    m2 = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
    top = z + rise
    p.face([(*a, z), (*b, z), (*m2, top), (*m1, top)], colour)
    p.face([(*c, z), (*d, z), (*m1, top), (*m2, top)], colour)
    p.face([(*b, z), (*c, z), (*m2, top)], colour)
    p.face([(*d, z), (*a, z), (*m1, top)], colour)


# --- Landmarks --------------------------------------------------------------

def build_landmarks():
    # Landmarks are few triangles and seen from far away.
    p = part('GROUND_Landmarks', 'plain')
    glass = part('GROUND_Glass', 'glass', 'NOCOL_')
    for name, kind, (lx, ly), (w, d), angle in L.LANDMARKS:
        x, y = to_m(lx, ly)
        z = max(height_at(x, y), 0.0)
        a = math.radians(angle)
        if kind == 'opera':
            # a white sloping roof rising from the water to a stage tower
            ring = rect(x, y, w, d, a)
            p.face([(*ring[0], 0.3), (*ring[1], 0.3), (*ring[2], 14), (*ring[3], 14)], hexcol('f2f2ee'))
            p.prism(ring, 0.0, 14, hexcol('e3ddd0'))
            p.prism(rect(x + 15, y + 10, 30, 30, a), 14, 30, hexcol('d9d6d0'))
            glass.prism(rect(x - 10, y + 5, 40, 30, a), 0.2, 13, (0.55, 0.75, 0.85, 1))
        elif kind == 'station':
            p.prism(rect(x, y + d / 2 - 15, w, 30, a), z, z + 16, hexcol('d9c39a'))
            for i in range(-3, 4):  # platforms
                p.prism(rect(x + i * 12, y - 20, 4, d - 30, a), z, z + 1.0, hexcol('b8bcc0'))
            glass.prism(rect(x, y - 20, w, d - 30, a), z + 9, z + 9.3, (0.55, 0.75, 0.85, 1))
        elif kind == 'city_hall':
            brick = hexcol('a65a42')
            p.prism(rect(x, y, w, d, a), z, z + 18, brick)
            p.prism(rect(x - w / 2 + 10, y + 5, 18, 18, a), z, z + 64, brick)
            p.prism(rect(x + w / 2 - 10, y + 5, 18, 18, a), z, z + 64, brick)
        elif kind == 'palace':
            p.prism(rect(x, y, w, d, a), z, z + 20, hexcol('e6c37a'))
            p.prism(rect(x, y - d / 2 - 4, 22, 8, a), z, z + 14, hexcol('efe8da'))
        elif kind == 'monolith':
            p.prism(rect(x, y, 24, 24, a), z, z + 2.5, hexcol('b8bcc0'))
            p.prism(rect(x, y, 3.2, 3.2, a), z + 2.5, z + 17, hexcol('cfcac0'))
        elif kind == 'barcode':
            for i in range(-5, 6):
                h = 45 + (i * 37 % 5) * 8
                p.prism(rect(x + i * 13, y, 9, d, a), z, z + h,
                        hexcol(['e0e4e8', '3a3c40', 'c9d4e6', '8e9aa6'][i % 4]))
        elif kind == 'fortress':
            stone = hexcol('9a948a')
            ring = rect(x, y, w, d, a)
            for i in range(4):
                a0, a1 = ring[i], ring[(i + 1) % 4]
                v = np.array(a1) - np.array(a0)
                n = np.array([-v[1], v[0]]) / np.linalg.norm(v) * 3
                wall = [tuple(a0), tuple(a1), tuple(np.array(a1) + n), tuple(np.array(a0) + n)]
                p.prism(wall, z, z + 10, stone)
            p.prism(rect(x, y, w * 0.4, d * 0.4, a), z, z + 22, hexcol('e3ddd0'))


def build_edges():
    wall = part('EdgeWall', 'plain', 'COL_')
    hw, hh = W * PX / 2, H * PX / 2
    for ring in ([(-hw - 2, -hh), (-hw, -hh), (-hw, hh), (-hw - 2, hh)],
                 [(hw, -hh), (hw + 2, -hh), (hw + 2, hh), (hw, hh)],
                 [(-hw, -hh - 2), (hw, -hh - 2), (hw, -hh), (-hw, -hh)],
                 [(-hw, hh), (hw, hh), (hw, hh + 2), (-hw, hh + 2)]):
        wall.prism(ring, SEA - 5, 200, WHITE)


# --- Blender scene ----------------------------------------------------------

def image(name, rgb):
    h, w = rgb.shape[:2]
    img = bpy.data.images.new(name, w, h, alpha=False)
    data = np.ones((h, w, 4), np.float32)
    data[..., :3] = rgb[::-1]          # Blender images start at the bottom row
    img.pixels.foreach_set(data.ravel())
    img.pack()
    return img


def small_texture(name, size, fn):
    yy, xx = np.mgrid[0:size, 0:size]
    return image(name, fn(xx, yy, np.random.default_rng(len(name))))


def make_textures(ground):
    tex = {name: image(name, rgb) for name, rgb in ground.items()}
    tex['asphalt'] = small_texture('asphalt', 64, lambda x, y, r: np.clip(
        0.27 + r.normal(0, 0.03, x.shape)[..., None] * np.ones(3), 0, 1))
    tex['concrete'] = small_texture('concrete', 64, lambda x, y, r: np.clip(
        np.where(((x % 32 == 0) | (y % 32 == 0))[..., None], 0.55, 0.74) + r.normal(0, 0.02, x.shape)[..., None],
        0, 1) * np.ones(3))

    def facade(x, y, r):
        win = (x >= 10) & (x < 54) & (y >= 14) & (y < 52)
        frame = (x >= 8) & (x < 56) & (y >= 12) & (y < 54) & ~win
        rgb = np.ones(x.shape + (3,)) * 0.93
        rgb[frame] = 0.62
        rgb[win] = (0.20, 0.27, 0.35)
        return rgb
    tex['facade'] = small_texture('facade', 64, facade)
    return tex


def make_material(name, image=None, alpha=None, base=(1, 1, 1, 1)):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes['Principled BSDF']
    bsdf.inputs['Base Color'].default_value = base
    bsdf.inputs['Roughness'].default_value = 0.85
    if image is not None:
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = image
        links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    if alpha is not None:
        bsdf.inputs['Alpha'].default_value = alpha
        mat.blend_method = 'BLEND'
    return mat


def build_objects(textures):
    mats = {}
    for name, img in textures.items():
        mats[name] = make_material(name, img)
    mats['plain'] = make_material('Plain')
    mats['paint'] = make_material('Paint')
    mats['glass'] = make_material('Glass', alpha=0.35, base=(0.55, 0.75, 0.85, 1))
    mats['water'] = make_material('Water', alpha=0.7, base=(0.8, 0.9, 1.0, 1))
    coll = bpy.context.scene.collection
    objects = []
    for p in PARTS.values():
        if not p.faces:
            continue
        mesh = bpy.data.meshes.new(p.name)
        mesh.from_pydata(p.verts, [], p.faces)
        mesh.update()
        uv = mesh.uv_layers.new(name='UVMap')
        uv.data.foreach_set('uv', [c for face in p.uvs for u in face for c in u])
        colors = mesh.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
        colors.data.foreach_set('color', [c for face, col in zip(p.faces, p.colors) for _ in face for c in col])
        mesh.color_attributes.active_color = colors
        mesh.color_attributes.render_color_index = 0
        mesh.materials.append(mats[p.material])
        obj = bpy.data.objects.new(p.name, mesh)
        coll.objects.link(obj)
        objects.append(obj)
    return objects


def write_map(path, ground):
    """A top-down picture of the ground tiles plus building footprints."""
    tiles_x, tiles_y = math.ceil(W / TILE_PX), math.ceil(H / TILE_PX)
    t = TILE_PX * TEX_SCALE
    canvas = np.zeros((tiles_y * t, tiles_x * t, 3))
    for name, rgb in ground.items():
        _, tx, ty = name.split('_')[-3:]
        canvas[int(ty) * t:(int(ty) + 1) * t, int(tx) * t:(int(tx) + 1) * t] = rgb
    img = Image.fromarray((canvas[:H * TEX_SCALE, :W * TEX_SCALE] * 255).astype(np.uint8))
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    s = TEX_SCALE

    def P(x, y):
        px, py = to_px(x, y)
        return (px * s, py * s)
    for key in ('FlatRoofs', 'Houses', 'GROUND_Landmarks'):
        p = PARTS.get((key, ''))
        if not p:
            continue
        for face, col in zip(p.faces, p.colors):
            pts = [p.verts[i] for i in face]
            if len(pts) >= 4 and all(abs(v[2] - pts[0][2]) < 1e-3 for v in pts):  # flat tops only
                d.polygon([P(v[0], v[1]) for v in pts], fill=tuple(int(c * 255) for c in col[:3]),
                          outline=(60, 60, 60))
        if key == 'Houses':
            for face, col in zip(p.faces, p.colors):
                pts = [p.verts[i] for i in face]
                xs = [v[0] for v in pts]
                ys = [v[1] for v in pts]
                d.point(P(sum(xs) / len(xs), sum(ys) / len(ys)), fill=(200, 80, 60))
    roofs = PARTS.get(('Roofs', ''))
    if roofs:
        for face, col in zip(roofs.faces, roofs.colors):
            pts = [roofs.verts[i] for i in face]
            if len(pts) == 4:
                d.polygon([P(v[0], v[1]) for v in pts], fill=tuple(int(c * 255) for c in col[:3]))
    for kind, line in ROAD_LINES.values():
        d.line([P(*p) for p in line], fill=(250, 200, 60) if kind == 'motorway' else (235, 235, 235),
               width=int(ROAD_WIDTH[kind] / PX * s))
    img.save(path)


RADAR_MAX = 2048                 # widest in-game map image, in pixels


def write_radar(out_dir):
    import json
    """The in-game map: radar.png in calm radar colours, and radar.json with
    the corners it covers in pack metres (see docs/content-packs.md)."""
    from PIL import ImageDraw
    s = TEX_SCALE
    cls = np.kron(CLS, np.ones((s, s), CLS.dtype))
    street = np.kron(STREET, np.ones((s, s), bool))
    rgb = np.zeros(cls.shape + (3,), np.uint8)
    rgb[cls == 2] = (84, 90, 96)                 # built-up land
    rgb[cls == 1] = (64, 98, 66)                 # parks and forest
    rgb[cls == 0] = (38, 72, 104)                # sea, lakes and rivers
    rgb[(cls != 0) & street] = (128, 132, 138)   # streets
    img = Image.fromarray(rgb)
    d = ImageDraw.Draw(img)

    def P(x, y):
        px, py = to_px(x, y)
        return (px * s, py * s)
    for key in ('FlatRoofs', 'Houses', 'Roofs', 'GROUND_Landmarks'):
        p = PARTS.get((key, ''))
        for face in (p.faces if p else ()):
            pts = [p.verts[i] for i in face]
            if len(pts) >= 4 and all(abs(v[2] - pts[0][2]) < 1e-3 for v in pts):
                d.polygon([P(v[0], v[1]) for v in pts], fill=(62, 66, 72))
    for kind, line in ROAD_LINES.values():
        d.line([P(*p) for p in line], fill=(222, 186, 92) if kind == 'motorway' else (196, 198, 202),
               width=max(2, int(ROAD_WIDTH[kind] / PX * s)))
    for name, ring, _, _, wall, band, _ in RP_HOUSES:
        colour = wall if name == 'police' else band  # the police band is white
        d.polygon([P(x, y) for x, y in ring], fill=tuple(int(c * 255) for c in colour[:3]),
                  outline=(20, 22, 24))
    if img.width > RADAR_MAX:
        img = img.resize((RADAR_MAX, round(img.height * RADAR_MAX / img.width)), Image.LANCZOS)
    img.save(os.path.join(out_dir, 'radar.png'), optimize=True)
    west, north = to_m(0, 0)
    east, south = to_m(W, H)
    with open(os.path.join(out_dir, 'radar.json'), 'w') as f:
        json.dump({'min': [round(west, 2), round(south, 2)], 'max': [round(east, 2), round(north, 2)]}, f)
        f.write('\n')
    print('wrote radar.png', img.size)


BIN_CHUNK = 24 * 1024 * 1024    # each .bin stays small enough to share and download


def export(out_dir):
    """Write the pack: world.gltf, its geometry in world-N.bin files of at
    most BIN_CHUNK bytes, one PNG per texture, and content.json.

    Normals are left out (SARE uses the face normal, which is the same for
    these flat-shaded boxes), which saves a quarter of the size."""
    import json
    import tempfile
    os.makedirs(out_dir, exist_ok=True)
    for name in os.listdir(out_dir):
        if name.endswith(('.bin', '.gltf', '.glb', '.png')):
            os.remove(os.path.join(out_dir, name))
    tmp = tempfile.mkdtemp()
    bpy.ops.export_scene.gltf(filepath=os.path.join(tmp, 'world.gltf'), export_format='GLTF_SEPARATE',
                              export_yup=True, export_apply=True, export_vertex_color='ACTIVE',
                              export_all_vertex_colors=False, export_normals=False,
                              export_texcoords=True, export_cameras=False, export_lights=False,
                              export_extras=False, export_image_format='AUTO')
    with open(os.path.join(tmp, 'world.gltf'), encoding='utf-8') as f:
        doc = json.load(f)
    with open(os.path.join(tmp, doc['buffers'][0]['uri']), 'rb') as f:
        blob = f.read()
    # Split the one buffer into chunks along buffer-view boundaries.
    chunks, current = [], bytearray()
    for view in doc['bufferViews']:
        data = blob[view.get('byteOffset', 0):view.get('byteOffset', 0) + view['byteLength']]
        if current and len(current) + len(data) > BIN_CHUNK:
            chunks.append(current)
            current = bytearray()
        current += b'\0' * (-len(current) % 4)
        view['buffer'] = len(chunks)
        view['byteOffset'] = len(current)
        current += data
    chunks.append(current)
    doc['buffers'] = []
    for i, chunk in enumerate(chunks):
        name = f'world-{i}.bin'
        with open(os.path.join(out_dir, name), 'wb') as f:
            f.write(chunk)
        doc['buffers'].append({'uri': name, 'byteLength': len(chunk)})
    for image in doc.get('images', []):
        shutil.copy(os.path.join(tmp, image['uri']), os.path.join(out_dir, image['uri']))
    with open(os.path.join(out_dir, 'world.gltf'), 'w', encoding='utf-8') as f:
        json.dump(doc, f, separators=(',', ':'))
    shutil.rmtree(tmp)
    total = sum(os.path.getsize(os.path.join(out_dir, n)) for n in os.listdir(out_dir))
    print(f'wrote {out_dir}: world.gltf, {len(chunks)} .bin files, '
          f'{len(doc.get("images", []))} textures, {total / 1e6:.0f} MB')
    import props
    props_file = props.LIBRARY.export(out_dir) if props.LIBRARY else None
    write_manifest(os.path.join(out_dir, 'content.json'), 'world.gltf', props_file)


# Where new players start: on Karl Johan, by Oslo S (px 760, 525).
SPAWN = (380.0, 232.0, 2.0)


def write_manifest(path, scene, props_file=None):
    import json
    manifest = {
        'id': 'sare-rp-oslo',
        'name': 'SARE RP Oslo',
        'version': '0.1.0',
        'license': 'CC0-1.0',
        'author': 'SARE contributors',
        'description': 'Oslo shrunk down for roleplay: the fjord, Karl Johan, Grünerløkka, Bjørvika, '
                       'Ekeberg and the ring roads, about 9 x 7 km. Greybox stage.',
        'world': {'scene': scene, 'spawn': list(SPAWN)},
    }
    if props_file:
        manifest['world']['props'] = props_file
    # Characters and cars come from SARE RP Town (CC0, same scripts), so the
    # RP jobs, the dealer and the garage find the same models here.
    town = os.path.join(ROOT, 'content', 'sare-rp-town')
    with open(os.path.join(town, 'content.json'), encoding='utf-8') as f:
        town_manifest = json.load(f)
    out_dir = os.path.dirname(path)
    shutil.copy(os.path.join(town, town_manifest['characters']), out_dir)
    manifest['characters'] = os.path.basename(town_manifest['characters'])
    os.makedirs(os.path.join(out_dir, 'vehicles'), exist_ok=True)
    for car in town_manifest['vehicles']:
        shutil.copy(os.path.join(town, car['scene']), os.path.join(out_dir, car['scene']))
    manifest['vehicles'] = town_manifest['vehicles']
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print('wrote', path)


def main():
    opts = args()
    if opts['rp']:
        write_rp(opts['rp'])
    if opts['rp_only']:
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    ground = {}
    build_ground(ground)
    build_roads()
    build_water()
    n = build_buildings()
    build_rp_houses()
    build_landmarks()
    build_edges()
    textures = make_textures(ground)
    objects = build_objects(textures)
    import props
    props.place(sys.modules[__name__])
    tris = sum(sum(len(f) - 2 for f in p.faces) for p in PARTS.values())
    print(f'SARE RP Oslo: {len(objects)} objects, {n} buildings, {tris} triangles, '
          f'{W * PX / 1000:.1f} x {H * PX / 1000:.1f} km')
    for p in PARTS.values():
        if p.faces and not p.name.startswith('GROUND_Ground_'):
            print(f'  {p.name}: {sum(len(f) - 2 for f in p.faces)} triangles')
    if opts['export']:
        export(opts['out'])
        write_radar(opts['out'])
    if opts['blend']:
        bpy.ops.wm.save_as_mainfile(filepath=opts['blend'])
    if opts['map']:
        write_map(opts['map'], ground)
        print('wrote', opts['map'])


if __name__ == '__main__':
    main()
