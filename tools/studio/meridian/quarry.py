"""Ember Ridge Quarry in the north-east: a pit cut into the hill in steps, a
mine with three chambers, a smelter, a crusher and the props for a mining job.

plan.py holds the outline (QUARRY) and the heights (`dig`). ground.py calls
`land` for the pit's floor, ledges and rock walls; `build` makes the rest."""
import math

import numpy as np
import shapely
from PIL import Image, ImageDraw
from shapely.geometry import LineString, Point, Polygon, box

import plan as P
import works as W
from kit import COL, NOCOL, SOLID, Mesh, World, cloud, image, material, rgb

FLOOR = P.QUARRY_Z + 0.15               # where feet stand: the ground lies a kerb above the plan
MX, MY = P.MINE
PORTAL = MX + 3.4                       # the timbered front stands clear of the rough wall
STONE = '#c9b59a'
STEEL, RUST, YELLOW = '#8f9290', '#a9775a', '#dcae4c'

material('qu_ore', 2.0, lambda: image(0.62 + 0.5 * cloud(256, 6, 5, 733)))
material('GLOW')                        # shines day and night

# Its signs: (across, down, wide, high in pixels, board, ink, words, face).
SIGNS = {'quarry': (0, 0, 512, 88, '#3b2a20', '#ffb65c', ['EMBER RIDGE QUARRY'], W.SERIF),
         'shaft': (0, 88, 256, 40, '#d9b45c', '#241d18', ['EMBER RIDGE  SHAFT 1'], W.SANS),
         'smelter': (256, 88, 256, 40, '#4a2a20', '#ffd08a', ['EMBER RIDGE SMELTER'], W.SERIF),
         'hardhat': (0, 128, 128, 88, '#1f5c9a', '#ffffff', ['HARD HATS', 'BEYOND HERE'], W.SANS)}


def signs_picture():
    img = Image.new('RGB', (512, 256), '#777777')
    d = ImageDraw.Draw(img)
    for x, y, w, h, back, ink, lines, face in SIGNS.values():
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=back)
        d.rectangle((x + 3, y + 3, x + w - 4, y + h - 4), outline=ink, width=2)
        for k, text in enumerate(lines):
            part = (h - 16) / len(lines)
            W.fitted(d, (x + 12, y + 8 + part * k, w - 24, part * 0.9), text, ink, face)
    return np.asarray(img) / 255 * (0.88 + 0.14 * cloud(512, 5, 5, 92))[:256, :, None]


material('qu_signs', 1, signs_picture)


def sign(m, key, a, b, z0, out=0.12):
    """A board from a to b (seen with a on the left), its foot at z0."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    x, y, w, h = SIGNS[key][:4]
    d = (b - a) / math.dist(a, b)
    o = np.array([d[1], -d[0]])
    high = math.dist(a, b) * h / w
    m.box('plain', (*((a + b) / 2 + o * out / 2), z0), (math.dist(a, b) + 0.06, out, high), math.degrees(math.atan2(*d[::-1])), '#3b3a38', NOCOL)
    p, q = a + o * (out + 0.02), b + o * (out + 0.02)
    m.quad('qu_signs', (*p, z0 + 0.03), (*q, z0 + 0.03), (*q, z0 + high - 0.03), (*p, z0 + high - 0.03),
           ((x + 1) / 512, 1 - (y + h - 1) / 256, (x + w - 1) / 512, 1 - (y + 1) / 256), role=NOCOL)


ORES = {'coal': ('#33302f', '#15151a'), 'copper': ('#8d7f74', '#d9793f'), 'iron': ('#8a7a70', '#a8452c'),
        'silver': ('#7f8187', '#e4e8f0'), 'gold': ('#8a7d6c', '#f2b92e'), 'ruby': ('#6f6670', '#d3183f')}

# The mine from above: (line, width) for the drifts, (x, y, radius) for the chambers.
DRIFTS = [([(PORTAL, MY), (432, 800), (398, 806)], 6.0), ([(434, 800), (428, 826), (416, 842)], 5.0),
          ([(442, 800), (437, 778), (424, 764)], 5.0)]
CHAMBERS = {'main': (392, 807, 10.5), 'north': (412, 846, 8.5), 'south': (420, 759, 8.5)}

# Where ore can be broken loose: (ore, x, y). The mining job reads them as markers.
VEINS = [('copper', 497, 744.5), ('copper', 484, 754), ('copper', 474, 767), ('copper', 466, 780),
         ('coal', 467, 826), ('coal', 475, 838), ('coal', 486, 847), ('coal', 499, 853),
         ('iron', 530, 863), ('iron', 545, 864.5), ('iron', 561, 866), ('iron', 577, 867),
         ('silver', 386, 814), ('silver', 384, 805), ('silver', 389, 799), ('silver', 397, 814.5),
         ('gold', 405, 843), ('gold', 408, 851.5), ('gold', 416, 852),
         ('ruby', 413.5, 756), ('ruby', 419, 752.5), ('ruby', 426, 754)]


# --- The pit ----------------------------------------------------------------------------

def ring(k):
    """The outline a wall's foot follows: k ledges out from the floor."""
    return P.QUARRY.buffer(k * P.LEDGE, quad_segs=8 + 2 * k) if k else P.QUARRY


def region():
    return ring(P.BENCHES)


def stone(x, y, z):
    """Brightness and colour of bare rock: beds of rock lying almost level."""
    bed = z + 3 * P.fbm(x, y, 70, 501, 2)
    k = 0.80 + 0.34 * P.fbm(x + 3 * z, y - 2 * z, 9, 502, 3) + 0.10 * np.sin(bed * 1.9) + 0.07 * np.sin(bed * 5.3)
    warm = np.clip(np.sin(bed * 0.8) * 0.5 + 0.5, 0, 1)[:, None]
    return k[:, None] * (warm * (1.0, 0.86, 0.70) + (1 - warm) * (0.90, 0.88, 0.86))


def land(mesh, heights, pit, colour, boulder):
    """The floor, the ledges, the walls between them and the untouched land round it."""
    def on(area):
        """Heights just inside `area`, so a wall's foot and top are not mixed up."""
        inner = area.buffer(-0.12)

        def z(x, y):
            p, h = shapely.points(x, y), heights.land(x, y)
            out = np.flatnonzero(~shapely.contains(inner, p))
            if len(out):
                q = shapely.get_point(shapely.shortest_line(p[out], inner), 1)
                inside = heights.land(shapely.get_x(q), shapely.get_y(q))
                h[out] = np.where(np.abs(inside - h[out]) > 0.15, inside, h[out])       # no wall here: keep to the neighbour's height
            return h
        return z
    for k in range(P.BENCHES + 1):
        area = ring(k) if k == 0 else ring(k).difference(ring(k - 1))
        level, z = P.QUARRY_Z + P.BENCH * k, on(area)
        part = Mesh().poly('gr_land', area.intersection(pit), z, cell=6 if k == 0 else 4.5)
        for p, uv, _ in part.parts.get((SOLID, 'gr_land'), []):
            t = p.reshape(-1, 3, 3)
            dug = np.repeat((np.abs(t[..., 2] - level - 0.15) < 0.2).all(1), 3)
            tone = 0.50 + 0.85 * P.fbm(p[:, 0], p[:, 1], 30, 503, 4)
            mesh.tris('gr_gravel', p[dug], p[dug, :2] / 2.5 * (1, -1), rgb('#bfae98' if k == 0 else '#dccbb0') * tone[dug, None])
            mesh.tris('gr_land', p[~dug], uv[~dug], colour(p[~dug, 0], p[~dug, 1]))
    rim = ring(0).buffer(8).difference(ring(0))             # grit strewn into the grass round the floor
    part = Mesh().poly('wo_dirt', rim.intersection(pit), lambda x, y: on(rim)(x, y) + 0.05, '#b8a68c', NOCOL, cell=3)
    for p, _, c in part.parts[NOCOL, 'wo_dirt']:
        d = shapely.distance(P.QUARRY, shapely.points(p[:, 0], p[:, 1]))
        c[:, 3] = np.clip(1.15 - d / 7.9 - 0.9 * P.fbm(p[:, 0], p[:, 1], 7, 505, 2) * np.minimum(d, 1), 0, 1)
    mesh.add(part)
    rng = np.random.default_rng(71)
    for k in range(P.BENCHES):
        face(mesh, heights, k, pit, rng, boulder)


def face(mesh, heights, k, pit, rng, boulder):
    """One wall of blasted rock along ring k."""
    line = shapely.geometry.polygon.orient(ring(k)).exterior
    if k == 0:                                              # corners where the mine's front goes through
        c = list(line.coords)
        for y in (MY - 4.4, MY + 4.4):
            i = next(i for i, (a, b) in enumerate(zip(c, c[1:])) if a[0] == b[0] == MX and min(a[1], b[1]) < y < max(a[1], b[1]))
            c.insert(i + 1, (MX, y))
        line = LineString(c)
    c = shapely.get_coordinates(shapely.segmentize(line, 2.4))[:-1]
    d = np.roll(c, -1, 0) - np.roll(c, 1, 0)
    out = np.column_stack([d[:, 1], -d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None]
    low = heights.land(*(c - out * 0.12).T)
    high = heights.land(*(c + out * 0.12).T)
    mine = (np.abs(c[:, 1] - MY) < 4.5) & (np.abs(c[:, 0] - MX) < 0.1) & (k == 0)
    foot = np.where(mine, FLOOR + 6.2, low - 0.4)
    rows, share = [], np.array([0, 0.16, 0.36, 0.58, 0.8, 1.0])
    for s in share:
        z = high * (1 - s) + foot * s
        rough = P.fbm(c[:, 0] * 2 + z * 1.3, c[:, 1] * 2 - z, 9, 504 + k, 3)
        lean = np.minimum(1, (high - low) / 6) * np.where(mine, 0.3, 1)
        push = (2.3 * s ** 0.7 + 2.6 * (rough - 0.42) * math.sin(math.pi * min(s, 0.75))) * lean
        rows.append(np.column_stack([c - out * push[:, None], z]))
    show = shapely.contains(pit.buffer(0.3), shapely.points(c))
    run = np.r_[0, np.cumsum(np.linalg.norm(np.roll(c, -1, 0) - c, axis=1))]
    pts, along = [], []
    for i in range(len(c)):
        j = (i + 1) % len(c)
        if not (show[i] and show[j]) or max(high[i] - low[i], high[j] - low[j]) < 0.06:
            continue
        for a, b in zip(rows, rows[1:]):                    # seen from the pit the next corner is on the left
            q = (b[j], b[i], a[i], a[j])
            order = (0, 1, 2, 0, 2, 3) if (i + int(a[i][2])) % 2 else (0, 1, 3, 1, 2, 3)
            pts += [q[o] for o in order]
            along += [run[i + 1] if o in (0, 3) else run[i] for o in order]
        if rng.random() < 0.20 and not mine[i] and high[i] - low[i] > 3:
            size = rng.uniform(0.35, 1.25)
            boulder(mesh, (*(c[i] - out[i] * rng.uniform(2.6, 4.2)), low[i] + size * 0.15), size, rng, '#d2bc9e')
    p = np.array(pts)
    n = np.cross(p[1::3] - p[::3], p[2::3] - p[::3])
    up = np.repeat(n[:, 2] / np.linalg.norm(n, axis=1), 3)
    mesh.tris('gr_rock', p, np.column_stack([along, -p[:, 2]]) / 7,
              rgb(STONE) * stone(*p.T) * (0.92 + 0.3 * np.clip(up, 0, 1))[:, None])


# --- The mine ---------------------------------------------------------------------------

def vault(d):
    """How high the roof is, d metres in from the side."""
    return 2.4 + 2.2 * np.sqrt(1 - (1 - np.minimum(d, 3) / 3) ** 2) + 0.3 * np.clip(d - 3, 0, 5)


def mine_plan():
    shape = shapely.union_all([LineString(q).buffer(w / 2, cap_style='flat', join_style='round') for q, w in DRIFTS]
                              + [Point(x, y).buffer(r) for x, y, r in CHAMBERS.values()])
    shape = shape.buffer(-1.2).buffer(2.4).buffer(-1.2)     # rounded where drifts meet
    shape = shape.union(box(MX - 6, MY - 3, PORTAL, MY + 3))
    c = shapely.get_coordinates(shapely.segmentize(shape.exterior, 1.5))
    k = np.clip((MX - 8 - c[:, 0]) / 6, 0, 1)
    move = np.column_stack([P.fbm(c[:, 0], c[:, 1], 5, s, 2) - 0.5 for s in (511, 512)]) * 1.5 * k[:, None]
    move[-1] = move[0]
    return shapely.make_valid(Polygon(c + move))


def mine():
    m, shape = Mesh(), mine_plan()

    def dim(p):
        """Daylight dies out a little way in; lamps do the rest."""
        return 0.55 + 0.45 * np.clip((p[:, 0] - MX + 14) / 16, 0, 1)

    sides = shape.union(box(PORTAL - 0.1, MY - 3, PORTAL + 9, MY + 3)).exterior      # the mouth is no side

    def roof(x, y):
        d = shapely.distance(sides, shapely.points(x, y))
        rough = (P.fbm(x, y, 3.2, 513, 2) - 0.5) * np.clip(d / 1.5, 0, 1) * np.clip((MX - x) / 5, 0, 1)
        return FLOOR + vault(d) + 0.9 * rough
    floor = Mesh().poly('gr_gravel', shape, FLOOR + 0.02, cell=3)
    top = Mesh().poly('gr_rock', shape, roof, cell=1.5)
    for p, uv, _ in floor.parts[SOLID, 'gr_gravel']:
        m.tris('gr_gravel', p, uv, rgb('#a8947c') * (dim(p) * (0.7 + 0.5 * P.fbm(p[:, 0], p[:, 1], 9, 514, 3)))[:, None])
    for p, uv, _ in top.parts[SOLID, 'gr_rock']:
        p, uv = (v.reshape(-1, 3, v.shape[1])[:, ::-1].reshape(-1, v.shape[1]) for v in (p, uv))
        m.tris('gr_rock', p, uv, rgb(STONE) * stone(*p.T) * (dim(p) * 0.85)[:, None])
    c = shapely.get_coordinates(shapely.segmentize(shapely.geometry.polygon.orient(shape).exterior, 1.6))[:-1]
    d = np.roll(c, -1, 0) - np.roll(c, 1, 0)
    out = np.column_stack([d[:, 1], -d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None]
    deep = np.clip((MX - c[:, 0]) / 5, 0, 1)
    rows = []
    for s, z in ((0, -0.1), (0.7, 0.8), (1, 1.6), (0, 2.4)):
        push = s * deep * 1.3 * (P.fbm(c[:, 0], c[:, 1] + 4 * z, 3, 515, 2) - 0.25)
        rows.append(np.column_stack([c + out * push[:, None], np.full(len(c), FLOOR + z)]))
    pts = []
    for i in range(len(c)):
        j = (i + 1) % len(c)
        if min(c[i][0], c[j][0]) > PORTAL - 0.05:           # the way in
            continue
        for a, b in zip(rows, rows[1:]):
            pts += [a[j], a[i], b[i], a[j], b[i], b[j]]
    p = np.array(pts)
    m.tris('gr_rock', p, np.column_stack([p[:, 0] + p[:, 1], -p[:, 2]]) / 7, rgb(STONE) * stone(*p.T) * dim(p)[:, None])
    return m


def portal():
    """The front of the mine: a concrete collar with heavy timber round the way in. Faces +x, foot at 0."""
    m = Mesh()
    hole = [(y, float(vault(3 - abs(y)))) for y in np.linspace(-3, 3, 13)]
    front = Polygon([(-5.6, -0.5), (5.6, -0.5), (5.6, 7.0), (-5.6, 7.0)]).difference(Polygon([(-3, -0.6), *hole, (3, -0.6)]))
    flat = Mesh().poly('wo_concrete', front)
    for p, uv, _ in flat.parts[SOLID, 'wo_concrete']:
        q = np.column_stack([np.zeros(len(p)), p[:, 0], p[:, 1]])
        m.tris('wo_concrete', q, uv, rgb('#b9ab97') * (0.62 + 0.4 * np.clip(q[:, 2] / 3, 0, 1))[:, None])
    for s in (-1, 1):
        a, b = ((-3.6, -5.6), (0, -5.6)) if s < 0 else ((0, 5.6), (-3.6, 5.6))
        m.wall('wo_concrete', a, b, -0.5, 7.0, colour='#a89a87', grade=(0.6, 1))
    m.quad('wo_concrete', (-3.6, -5.6, 7), (0, -5.6, 7), (0, 5.6, 7), (-3.6, 5.6, 7), colour='#c4b7a3')
    for y in (-3.35, 3.35):
        m.box('wo_wood', (0.25, y, -0.4), (0.5, 0.5, 5.4), colour='#a88862', grade=(0.6, 1))
    m.box('wo_wood', (0.27, 0, 5.0), (0.56, 8.2, 0.55), colour='#b08f68')
    for s in (-1, 1):
        W.bar(m, (0.27, s * 3.2, 3.9), (0.27, s * 2.1, 5.05), 0.24, '#97774f', 'wo_wood')
    sign(m, 'shaft', (0.0, -2.9), (0.0, 2.9), 5.75, out=0.14)
    sign(m, 'hardhat', (0.0, 3.85), (0.0, 5.25), 1.5)
    return m


def frame(detail=0):
    """Two props and a beam that hold the roof, across x."""
    m = Mesh()
    for s in (-1, 1):
        m.box('wo_wood', (s * 2.45, 0, 0), (0.3, 0.3, 3.35), colour='#9a7c58', grade=(0.6, 1), faces='nsew')
        if detail == 0:
            W.bar(m, (s * 2.4, 0, 2.5), (s * 1.7, 0, 3.4), 0.2, '#86694a', 'wo_wood')
    m.box('wo_wood', (0, 0, 3.35), (5.7, 0.34, 0.34), colour='#a5865f', faces='nsewtb' if detail == 0 else 'nsb')
    return m


def track(m, line, z):
    """Narrow rails on sleepers along points."""
    line = LineString(line)
    n = int(line.length / 0.9)
    for k in range(n):
        a, b = (np.array(line.interpolate(k * 0.9 + e).coords[0]) for e in (0.3, 0.5))
        m.box('wo_wood', (*a, z - 0.04), (0.2, 1.5, 0.1), math.degrees(math.atan2(*(b - a)[::-1])), '#7d6448', NOCOL, faces='nsewt')
    p = shapely.get_coordinates(line)
    for s in (-0.42, 0.42):
        d = np.gradient(p, axis=0)
        q = p + np.column_stack([-d[:, 1], d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None] * s
        m.tube('wo_steel', np.column_stack([q, np.full(len(q), z + 0.12)]), 0.06, 4, '#8b8078', NOCOL, caps=False)
    return m


# --- Props --------------------------------------------------------------------------------

def lump(seed, size, colour, mat='qu_ore', sides=7, rows=3, role=SOLID):
    """A broken stone standing on the ground."""
    m, r = Mesh(), np.random.default_rng(seed)
    a = np.arange(sides) * math.tau / sides + r.uniform(0, 1)
    rings = []
    for k in range(rows):
        s = k / rows
        rad = size * math.cos(s * 1.25) * r.uniform(0.78, 1.16, sides)
        rings.append(np.column_stack([np.cos(a + 0.3 * k) * rad, np.sin(a + 0.3 * k) * rad * 0.85, size * (1.15 * s - 0.12) + r.uniform(-.08, .08, sides) * size]))
    top = np.array([r.uniform(-.2, .2) * size, r.uniform(-.2, .2) * size, size * 1.05])
    t = []
    for lo, hi in zip(rings, rings[1:]):
        for i in range(sides):
            j = (i + 1) % sides
            t += [lo[i], lo[j], hi[i], lo[j], hi[j], hi[i]]
    for i in range(sides):
        t += [rings[-1][i], rings[-1][(i + 1) % sides], top]
    t = np.array(t)
    n = np.cross(t[1::3] - t[::3], t[2::3] - t[::3])
    n /= np.linalg.norm(n, axis=1)[:, None]
    tone = np.repeat((0.72 + 0.34 * n[:, 2]) * r.uniform(0.85, 1.12, len(n)), 3)
    uv = np.column_stack([t[:, 0] + 0.5 * t[:, 2], t[:, 1] + t[:, 2]]) / 2
    return m.tris(mat, t, uv, rgb(colour) * tone[:, None], role)


def gem(m, at, way, size, colour):
    """A crystal or nugget that sticks out of a stone."""
    way = np.asarray(way, float) / np.linalg.norm(way)
    at = np.asarray(at, float)
    u = np.cross(way, (0.3, 0.2, 1))
    u /= np.linalg.norm(u)
    v = np.cross(way, u)
    ring = [at + size * (math.cos(q) * u + math.sin(q) * v) for q in np.arange(5) * math.tau / 5]
    mid = [q + way * size * 1.3 for q in ring]
    tip = at + way * size * 2.3
    for i in range(5):
        j, k = (i + 1) % 5, 0.75 + 0.12 * ((i * 2) % 5)
        c = np.clip(rgb(colour) * k, 0, 1)
        m.tris('plain', [ring[i], ring[j], mid[i], ring[j], mid[j], mid[i], mid[i], mid[j], tip], np.zeros((9, 2)), c, NOCOL)


def ore(kind, detail=0):
    """A boulder with its metal showing."""
    base, shine = ORES[kind]
    seed = list(ORES).index(kind)
    m = lump(seed + 20, 0.85, base, sides=8 if detail == 0 else 5, rows=4 if detail == 0 else 2)
    m.add(lump(seed + 40, 0.5, base, sides=6 if detail == 0 else 4, rows=2), (0.75, -0.35, 0), 40)
    r = np.random.default_rng(seed + 60)
    for _ in range(13 if detail == 0 else 5):
        a, h = r.uniform(0, math.tau), r.uniform(0.1, 1.15)
        way = np.array([math.cos(a) * math.cos(h), math.sin(a) * math.cos(h) * 0.85, math.sin(h)])
        gem(m, way * 0.68 + (0, 0, 0.02), way + r.uniform(-.3, .3, 3), r.uniform(0.07, 0.15) * (1.2 if detail else 1), shine)
    return m


def cart(detail=0):
    """A mine cart on four wheels, along x, heaped with ore."""
    m = Mesh()
    W.frustum(m, 'wo_steel', (-0.62, 0.62, -0.42, 0.42), (-0.95, 0.95, -0.62, 0.62), 0.42, 1.25, RUST, faces='nsew')
    m.box('wo_steel', (0, 0, 0.3), (1.6, 0.7, 0.13), colour='#5d5650', role=NOCOL)
    m.add(lump(5, 0.62, '#8a7f76', rows=2, sides=6), (-0.3, 0, 0.95), 0, (1, 0.85, 0.75), role=NOCOL)
    m.add(lump(6, 0.55, '#97705a', rows=2, sides=6), (0.4, 0.02, 0.95), 80, (0.85, 1, 0.7), role=NOCOL)
    if detail == 0:
        for x in (-0.95, 0.95):
            W.bar(m, (x, -0.64, 1.25), (x, 0.64, 1.25), 0.08, '#6b4a38')
        for y in (-0.62, 0.62):
            W.bar(m, (-0.95, y, 1.25), (0.95, y, 1.25), 0.08, '#6b4a38')
        for x in (-0.5, 0.5):
            for y in (-0.42, 0.42):
                m.tube('plain', [(x, y - 0.05, 0.3), (x, y + 0.05, 0.3)], 0.19, 9, '#4a4643')
    m.box('plain', (0, 0, 0), (1.9, 1.24, 1.5), role=COL)
    return m


def mine_lamp(detail=0):
    """A caged lamp that hangs from z 0."""
    m = Mesh()
    W.bar(m, (0, 0, 0), (0, 0, -0.22), 0.03, '#222222', 'plain', sides=3)
    W.drum(m, 'plain', 0, 0, -0.3, -0.2, 0.17, 8 if detail == 0 else 4, '#3f4a45', NOCOL, roof='#3f4a45', r1=0.06, dirt=False)
    m.box('GLOW', (0, 0, -0.42), (0.13, 0.13, 0.13), 20, '#ffdf9e', NOCOL)
    return m


def pickaxe(detail=0):
    """The miner's tool: handle along +z from the grip, head on top along x."""
    m = Mesh()
    m.tube('wo_wood', [(0, 0, -0.12), (0, 0, 0.35), (0, 0, 0.78)], [0.019, 0.016, 0.021], 6 if detail == 0 else 3, '#c79a63')
    m.tube('wo_steel', [(-0.34, 0, 0.62), (-0.2, 0, 0.71), (0, 0, 0.75), (0.2, 0, 0.71), (0.34, 0, 0.62)], [0.004, 0.018, 0.028, 0.018, 0.004],
           6 if detail == 0 else 3, '#a4abb0')
    return m


def load(detail=0):
    """What a haul truck carries: fills the bed of tools/vehicles/dumper.py, from its floor up."""
    m, nx, ny = Mesh(), (6, 3)[detail], (10, 5)[detail]
    u, v = np.meshgrid(np.linspace(-1, 1, nx + 1), np.linspace(-1, 1, ny + 1), indexing='ij')
    x, y = u * 1.06, v * 2.0
    z = 0.52 + 0.55 * (1 - u ** 2) * (1 - v ** 4) + 0.16 * (P.fbm(x * 3 + 9, y * 3, 2, 91, 2) - 0.5)
    p = np.stack([x, y, z], -1)
    a, b, c, d = p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]
    t = np.stack([a, b, c, a, c, d], 2).reshape(-1, 3)
    tone = 0.75 + 0.5 * P.fbm(t[:, 0] * 4, t[:, 1] * 4, 2, 92, 2)
    m.tris('gr_gravel', t, t[:, :2] / 1.4, rgb('#a58a74') * tone[:, None], role=NOCOL)
    for x, y, size, colour in ((-0.4, 0.9, 0.30, '#8b8078'), (0.5, -0.4, 0.34, '#a08a70'), (-0.3, -1.1, 0.26, '#77706c'), (0.3, 1.3, 0.22, '#b3a088')):
        m.add(lump(int(size * 100), size, colour, sides=6 - 2 * detail, rows=2, role=NOCOL), (x, y, 0.85))
    return m


def ingots(detail=0):
    """Bars of metal stacked crosswise on a pallet."""
    m = Mesh()
    m.box('wo_wood', (0, 0, 0), (1.2, 0.9, 0.14), colour='#b08f66', faces='nsewt')
    for layer, colour in enumerate(('#c98a5a', '#c98a5a', '#d8dce0', '#e9b843')):
        for k in range(4 if layer < 3 else 2):
            u, z, turn = (k - 1.5) * 0.21 + (0.1 if layer == 3 else 0), 0.14 + layer * 0.12, 90 * (layer % 2)
            bit = Mesh()
            W.frustum(bit, 'plain', (-0.32, 0.32, -0.085, 0.085), (-0.28, 0.28, -0.055, 0.055), 0, 0.115, colour, sides_colour=tuple(rgb(colour) * 0.75))
            r = math.radians(turn)
            m.add(bit, (-math.sin(r) * u, math.cos(r) * u, z), turn)
    m.box('plain', (0, 0, 0), (1.2, 0.9, 0.6), role=COL)
    return m


def make_props(world):
    def add(name, make, *args, lights=()):
        world.prop_model('qu_' + name, make(*args, 0), make(*args, 1), lights=lights)
    for kind in ORES:
        add('ore_' + kind, ore, kind)
    add('frame', frame)
    add('cart', cart)
    add('lamp', mine_lamp, lights=[world.light('#ffcf87', 0.16, 11.5, (0, 0, -0.5), always=True)])
    add('pickaxe', pickaxe)
    add('ingots', ingots)
    add('load', load)


# --- The works ------------------------------------------------------------------------------

def pile(r, h, colour, seed=0):
    """A heap of crushed stone."""
    m, g = Mesh(), np.random.default_rng(seed)
    n = 16
    a = np.arange(n) * math.tau / n
    rings = [np.column_stack([np.cos(a) * r * s * q, np.sin(a) * r * s * q, np.full(n, h * z)])
             for s, z, q in ((1, -0.05, g.uniform(.9, 1.1, n)), (0.62, 0.40, g.uniform(.93, 1.07, n)), (0.25, 0.80, g.uniform(.9, 1.1, n)))]
    t = []
    for lo, hi in zip(rings, rings[1:]):
        for i in range(n):
            j = (i + 1) % n
            t += [lo[i], lo[j], hi[j], lo[i], hi[j], hi[i]]
    for i in range(n):
        t += [rings[-1][i], rings[-1][(i + 1) % n], (0, 0, h)]
    t = np.array(t)
    tone = 0.72 + 0.4 * P.fbm(t[:, 0], t[:, 1], 4, 520 + seed, 2) + 0.12 * t[:, 2] / h
    return m.tris('gr_gravel', t, t[:, :2] / 2.5, rgb(colour) * tone[:, None])


def conveyor(m, a, b, legs=2):
    """A belt on a lattice from a up to b, with a walkway's rail on one side."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a)[:2] / np.linalg.norm((b - a)[:2])
    side = np.array([-d[1], d[0], 0])
    for s in (-0.55, 0.55):
        W.beam_lattice(m, a + side * s - (0, 0, 0.35), b + side * s - (0, 0, 0.35), 0.4, YELLOW, 1.6)
    p = [a - side * 0.5, a + side * 0.5, b + side * 0.5, b - side * 0.5]
    m.quad('plain', p[1], p[0], p[3], p[2], colour='#2c2a29', role=NOCOL)
    m.quad('plain', *(q - (0, 0, 0.12) for q in (p[0], p[1], p[2], p[3])), colour='#1c1b1b', role=NOCOL)
    n = int(np.linalg.norm(b - a) / 1.7)
    for k in range(1, n):                                       # stone on its way up
        q = a + (b - a) * k / n
        m.add(lump(k, 0.26, '#a89a86', rows=2, sides=5), q + side * 0.12 * (-1) ** k, k * 50, role=NOCOL)
    W.strip(m, 'rail', a + side * 0.95, b + side * 0.95, 1.0)
    for k in range(1, legs + 1):
        q = a + (b - a) * k / (legs + 0.35)
        for s in (-0.8, 0.8):
            W.bar(m, (*(q + side * s * 1.5)[:2], -0.3), q + side * s * 0.7 - (0, 0, 0.5), 0.2, STEEL)
        W.bar(m, q + side * 1.1 - (0, 0, q[2] * 0.5), q - side * 1.1 - (0, 0, q[2] * 0.5), 0.12, STEEL)
    m.quad('plain', *(q - (0, 0, 0.5) for q in (p[1], p[0], p[3], p[2])), role=COL)


def crusher():
    """Stone is tipped in from the south, broken, and leaves on three belts."""
    m = Mesh()
    m.box('wo_concrete', (0, 0, -0.5), (9, 7, 3.0), colour='#c2b8a8', grade=(0.6, 1))
    m.quad('gr_gravel', (-3.4, -15, -0.05), (3.4, -15, -0.05), (3.4, -3.5, 2.5), (-3.4, -3.5, 2.5), colour='#c6b294')     # the tipping ramp
    for s in (-1, 1):
        t = [(s * 3.4, -15, -0.05), (s * 3.4, -3.5, -0.05), (s * 3.4, -3.5, 2.5)]
        m.tris('wo_concrete', t if s > 0 else t[::-1], [(0, 0), (1, 0), (1, .3)], '#a99f90')
        m.box('plain', (s * 3.2, -5.2, 2.0), (0.3, 3.4, 0.9), colour=YELLOW, role=SOLID)
    m.box('wo_steel', (0, 1.4, 2.5), (5.4, 4.2, 3.4), colour='#c99a5c', grade=(0.7, 1))
    W.frustum(m, 'wo_steel', (-2.0, 2.0, -0.6, 2.8), (-3.4, 3.4, -2.4, 4.2), 5.9, 8.0, YELLOW, faces='nsew', role=SOLID)
    W.frustum(m, 'wo_steel', (-3.3, 3.3, -2.3, 4.1), (-2.0, 2.0, -0.6, 2.8), 7.9, 6.0, '#6d5a3c', faces='nsew')
    m.add(pile(2.3, 0.9, '#b09f88', 7), (0, 0.9, 6.9), role=NOCOL)
    for s in (-1, 1):                                           # flywheels
        x = s * 2.95
        m.tube('wo_steel', [(x - 0.2, 1.6, 4.3), (x + 0.2, 1.6, 4.3)], 1.25, 16, '#54585a')
        m.tube('plain', [(x + s * 0.21, 1.6, 4.3), (x + s * 0.3, 1.6, 4.3)], 0.3, 8, YELLOW)
    for x, y in ((-4.2, -3.2), (4.2, -3.2), (4.2, 3.2), (-4.2, 3.2)):
        W.bar(m, (x, y, 2.5), (x, y, 3.6), 0.08, YELLOW)
    W.strip(m, 'rail', (-4.4, 3.4, 2.5), (4.4, 3.4, 2.5), 1.05, solid=True)
    W.strip(m, 'rail', (-4.4, -3.4, 2.5), (-4.4, 3.4, 2.5), 1.05, solid=True)
    W.stairs(m, (4.9, 6.4, 0), 180, 1.2, 2.5, 4.2, STEEL)
    m.box('wo_steel', (-3.4, 2.4, 2.5), (1.5, 1.6, 2.3), colour='#d9d5c8')    # the operator's box
    m.wall('wo_openings', (-4.17, 3.0), (-4.17, 1.8), 3.4, 4.5, W.cut_uv(W.OPEN, 'office_lit'), role=NOCOL)
    W.sign(m, 'hazard', (-4.4, -3.52), (-3.5, -3.52), 1.9, height=0.3)
    sign(m, 'hardhat', (3.5, -3.5), (4.4, -3.5), 0.9)
    conveyor(m, (0.0, 4.2, 1.6), (-3.5, 19, 7.2))
    conveyor(m, (4.0, 2.4, 1.6), (18.5, 7.5, 7.0))
    conveyor(m, (-4.0, 2.0, 1.6), (-17, 9.0, 6.2))
    return m


SMELT_W, SMELT_D = 24.0, 15.0


def smelter():
    """An open hall with a furnace: local -y is the front. Players walk in and out."""
    m, w, d, h = Mesh(), SMELT_W, SMELT_D, 6.8
    front = [(1.5, 10.5, 0, 5.2, None), (13.5, 22.5, 0, 5.2, None)]
    side = W.even(d, 3, 2.6, 3.6, 5.6, ['sash_dirty', 'sash'])
    back = [(2, 5, 3.6, 5.6, 'sash_dirty'), (18.5, 22, 0, 4.2, None)]
    W.shed(m, w, d, h, 3.0, '#b98a6c', '#a98c78', {'s': front, 'e': side, 'w': side, 'n': back}, plinth=1.1, enter=True, vents=3)
    y = d / 2
    m.quad('wo_concrete', (-w / 2, -y, 0.02), (w / 2, -y, 0.02), (w / 2, y, 0.02), (-w / 2, y, 0.02), colour='#968c80')
    dark = '#6b5a4e'                                            # the inside of walls and roof
    x = w / 2 - 0.32
    for a, b, holes in (((x, -y + .32), (-x, -y + .32), [(w - q[1], w - q[0]) for q in front]), ((-x, y - .32), (x, y - .32), [(2, 5.5)]),
                        ((-x, -y + .32), (-x, y - .32), []), ((x, y - .32), (x, -y + .32), [])):
        a, b = np.array(a), np.array(b)
        n = math.dist(a, b)
        cuts = [0, *sorted(min(max(u - 0.32, 0), n) for q in holes for u in q), n]
        for k, (u0, u1) in enumerate(zip(cuts, cuts[1:])):
            p, q = (a + (b - a) * u / n for u in (u0, u1))
            low = 0.0 if k % 2 == 0 else (5.2 if len(holes) == 2 else 4.2)
            m.wall('wo_sheet', p, q, low, h, colour=dark, role=NOCOL, grade=(0.6, 0.85))
    for s in (-1, 1):
        q = [(-s * 12.4, s * y, h - 0.1), (s * 12.4, s * y, h - 0.1), (s * 12.4, 0, h + 2.9), (-s * 12.4, 0, h + 2.9)]
        m.quad('wo_sheet', *q, colour=dark, role=NOCOL)
    for x in (-w / 2 + 0.6, -4, 4, w / 2 - 0.6):
        for s in (-1, 1):
            m.box('wo_steel', (x, s * (y - 0.5), 0), (0.28, 0.4, h), colour='#7d8788', grade=(0.6, 0.9), faces='nsew')
            W.bar(m, (x, s * (y - 0.4), h - 0.2), (x, 0, h + 2.7), 0.3, '#7d8788')
        W.bar(m, (x, -y + 0.4, h - 0.3), (x, y - 0.4, h - 0.3), 0.2, '#7d8788')
    # the furnace against the back wall
    fy = y - 3.0
    m.box('wo_brick', (0, fy, 0), (6.2, 4.4, 3.6), colour='#cfae9c', grade=(0.55, 1))
    W.frustum(m, 'wo_brick', (-3.1, 3.1, fy - 2.2, fy + 2.2), (-1.1, 1.1, fy - 0.9, fy + 1.1), 3.6, 5.6, '#c4a08c', role=SOLID)
    m.tube('wo_steel', [(0, fy + 0.1, 5.4), (0, fy + 0.1, 16.5)], [0.95, 0.75], 14, '#8d8078', SOLID)
    m.tube('wo_steel', [(0, fy + 0.1, 16.3), (0, fy + 0.1, 16.9)], 0.9, 14, '#6b5f58')
    f = fy - 2.2
    m.box('plain', (0, f - 0.06, 0.75), (2.5, 0.16, 1.75), colour='#3b322d', role=NOCOL)
    m.box('GLOW', (0, f - 0.10, 0.95), (2.0, 0.16, 1.25), colour='#ff8a2a', role=NOCOL, faces='s')
    for z in (0.7, 2.6):
        W.bar(m, (-3.2, f - 0.05, z), (3.2, f - 0.05, z), 0.16, '#5b5450')
    for x in (-2.1, 2.1):
        m.box('GLOW', (x, f - 0.03, 1.5), (0.5, 0.06, 0.18), colour='#ff6a1c', role=NOCOL, faces='s')
    # the runner of molten metal, moulds and the ladle on its beam
    m.box('wo_concrete', (0, f - 2.2, 0), (0.9, 3.6, 0.55), colour='#8c8076', grade=(0.6, 1))
    m.box('GLOW', (0, f - 2.1, 0.53), (0.3, 3.3, 0.05), colour='#ff9a30', role=NOCOL, faces='t')
    m.box('wo_steel', (0, f - 5.0, 0), (4.6, 1.6, 0.75), colour='#6d6965', grade=(0.6, 1))
    for k in range(8):
        hot = ('#ff9a30', '#ff7a22', '#d6451a', '#7a4a38')[k // 2]
        m.box('GLOW' if k < 6 else 'plain', (-1.9 + 0.54 * k, f - 5.0, 0.74), (0.3, 1.1, 0.05), colour=hot, role=NOCOL, faces='t')
    m.box('wo_steel', (0, 0, h - 0.7), (w - 1, 0.35, 0.5), colour=YELLOW, role=NOCOL)
    W.bar(m, (-6, 0, h - 0.7), (-6, 0, 3.6), 0.05, '#333333', sides=3)
    W.drum(m, 'wo_steel', -6, 0, 2.4, 3.6, 0.55, 12, '#6b615b', SOLID, roof='#3b2a22', r1=0.75)
    # coal bay, workbench, lockers
    m.box('wo_concrete', (-9.6, y - 2.9, 0), (0.3, 4.8, 1.5), colour='#a39a8e')
    m.add(pile(1.9, 1.6, '#3a3634', 3), (-7.6, y - 2.6, 0))
    m.box('wo_wood', (-11.0, -1.0, 0), (1.1, 4.0, 0.92), colour='#b08f66', faces='nsewt', grade=(0.5, 1))
    for k, c in enumerate(('#a8432f', '#3c6f8a', '#d9a63c')):
        m.box('plain', (-11.0, -2.3 + k * 1.3, 0.92), (0.45, 0.5, 0.35), colour=c, role=NOCOL)
    sign(m, 'smelter', (-2.4, -y), (2.4, -y), 5.75)
    sign(m, 'hardhat', (-0.5, -y), (0.5, -y), 1.6)
    return m


def truck_shed():
    """Three open bays for the haul trucks, front to -y."""
    m, w, d, h = Mesh(), 21.0, 10.0, 5.6
    x, y = w / 2, d / 2
    W.roof_sheet(m, (-x - 0.4, -y - 0.9, h - 0.6), (x + 0.4, -y - 0.9, h - 0.6), (x + 0.4, y, h + 0.4), (-x - 0.4, y, h + 0.4), '#b7a596')
    m.quad('wo_sheet', (-x - .4, y, h + 0.22), (x + .4, y, h + 0.22), (x + .4, -y - .9, h - 0.8), (-x - .4, -y - .9, h - 0.8), colour='#6a5e55', role=NOCOL)
    m.quad('wo_concrete', (-x, -y, 0.03), (x, -y, 0.03), (x, y, 0.03), (-x, y, 0.03), colour='#a89e90')
    for u in np.linspace(-x, x, 4):
        for v in (-y, y - 0.2):
            m.box('wo_steel', (u, v, -0.5), (0.3, 0.3, h + 0.1 + (0.8 if v > 0 else 0)), colour='#8a8f8c', faces='nsew', grade=(0.6, 1))
    m.box('wo_sheet', (0, y, -0.5), (w, 0.14, h + 0.8), colour='#b98a6c', faces='nsew', grade=(0.6, 1))
    for u in (-x, x):
        m.box('wo_sheet', (u, 0.2, -0.5), (0.14, d - 0.4, h - 0.1), colour='#a97c60', faces='nsew', grade=(0.6, 1))
    for u in (-3.5, 3.5):
        for v in (-1, 1):
            m.box('plain', (u + v * 0.16, -y + 0.5, 0.03), (0.12, 7.5, 0.02), colour=YELLOW, role=NOCOL, faces='t')
    for k, u in enumerate((-7, 0, 7)):
        W.sign(m, f'n{k + 1}', (u - 0.45, -y - 0.9), (u + 0.45, -y - 0.9), h - 1.6 + 0.1)
    return m


def weighbridge():
    """A lorry scale along y with ramps, and its lights."""
    m = Mesh()
    m.box('wo_steel', (0, 0, 0), (3.6, 13, 0.24), colour='#9da19c')
    for s in (-1, 1):
        a, b = s * 6.5, s * 8.6
        q = [(-1.8, a, 0.24), (1.8, a, 0.24), (1.8, b, -0.03), (-1.8, b, -0.03)]
        m.quad('wo_concrete', *(q if s > 0 else q[::-1]), colour='#bdb3a4')
        m.box('plain', (s * 1.72, 0, 0.24), (0.14, 13, 0.16), colour=YELLOW)
    W.bar(m, (2.6, -6.4, 0), (2.6, -6.4, 3.0), 0.12, STEEL)
    m.box('plain', (2.6, -6.45, 2.4), (0.36, 0.26, 0.8), colour='#23262a', role=NOCOL)
    m.box('GLOW', (2.6, -6.6, 2.5), (0.2, 0.03, 0.2), colour='#3bff6a', role=NOCOL, faces='s')
    return m


def gate_sign():
    """The board beside the road in."""
    m = Mesh()
    for x in (-3.3, 3.3):
        m.box('wo_wood', (x, 0, -0.8), (0.4, 0.4, 5.0), colour='#a5865f', grade=(0.6, 1))
    m.box('wo_wood', (0, 0, 3.85), (7.6, 0.45, 0.35), colour='#b08f68')
    sign(m, 'quarry', (-3.0, -0.05), (3.0, -0.05), 2.1)
    return m


def build(world):
    import ground                                           # its rock and gravel (it imports this file)
    assert ground
    make_props(world)
    s = W.Site(world, 'Ember Ridge Quarry')
    z = FLOOR
    world.place(world.model('qu_mine', mine()), (0, 0, 0), group='Ember Ridge Quarry')
    s.put('qu_portal', portal(), PORTAL, MY, z=z, light=W.lamp('#ffcf87', 1.0, 11, (0.9, 0, 4.7)))
    m = track(Mesh(), [(396, 806), (432, 800)], z)
    track(m, [(432, 800), (538, 800)], z)
    world.place(world.model('qu_track', m), (0, 0, 0), group='Ember Ridge Quarry')
    for x, y, t in ((400, 805.4, -10), (447, 800, 0), (480, 800, 0), (482.4, 800, 0), (484.8, 800, 0), (533, 800, 0)):
        world.prop('qu_cart', x, y, z + 0.1, t)
    for line, wide in DRIFTS:                               # timber and lamps along the drifts
        line = LineString(line)
        first = 8 if wide > 5 else 6
        for k, at in enumerate(np.arange(first, line.length - 6, 5.5)):
            a, b = (np.array(line.interpolate(at + e).coords[0]) for e in (-0.2, 0.2))
            t = math.degrees(math.atan2(*(b - a)[::-1]))
            world.prop('qu_frame', *a, z, t + 90, 1.0 if wide > 5 else 0.86)
            if k % 2 == 0:
                world.prop('qu_lamp', *a, z + (3.35 if wide > 5 else 2.88), t)
    for x, y, r in CHAMBERS.values():
        world.prop('qu_lamp', x, y, z + float(vault(r)) - 0.35)
        world.prop('qu_lamp', x - r * 0.45, y + r * 0.3, z + float(vault(r * 0.45)) - 0.3)
    for kind, x, y in VEINS:
        world.prop('qu_ore_' + kind, x, y, z, (x * 37 + y * 11) % 360, 0.85 + (x * 7 % 3) * 0.12)
    # the crusher with its heaps, and silos for what is loaded
    s.put('qu_crusher', crusher(), 548, 806, z=z, foot=(9, 7), light=W.lamp('#fff0cc', 1.4, 12, (0, -4.5, 5.5)))
    s.put('qu_heap0', pile(8.5, 6.2, '#cdb796', 1), 544, 826.5, z=z, foot=Point(0, 0).buffer(8, 4), colour='#b9a68a')
    s.put('qu_heap1', pile(7.5, 5.4, '#a58a74', 2), 568, 814, z=z, foot=Point(0, 0).buffer(7, 4), colour='#a08c78')
    s.put('qu_heap2', pile(7.0, 4.8, '#8d8378', 4), 529, 816.5, z=z, foot=Point(0, 0).buffer(6.5, 4), colour='#8f867a')
    s.put('qu_heap3', pile(5.0, 3.2, '#4a4542', 5), 598, 836, z=z, foot=Point(0, 0).buffer(5, 4), colour='#5f5853')
    s.put('qu_silos', W.silos(3, 2.6, 7.5, ['#d8d2c0', '#c9b48c', '#d8d2c0']), 612, 802, 270, z=z, foot=(17, 5.5), colour='#a8a49a')
    s.put('qu_smelter', smelter(), 620, 752, 270, z=z, foot=(SMELT_W, SMELT_D), colour='#a3806a', light=World.light('#ff8a35', 0.3, 12, (0, 1.0, 1.7), always=True))
    for u, v in ((-7.5, -3), (7.5, -3), (0, -4)):           # hang under the roof, by day too
        world.prop('qu_lamp', 620 + v, 752 - u, z + 6.5)
    for x, y, t in ((618, 743.5, 0), (621, 743.5, 0), (626, 743, 90)):
        world.prop('qu_ingots', x, y, z + 0.02, t)
    world.prop('qu_load', 588, 826, z - 0.45, 30)           # on the ground too, or the world has no such prop
    for x, y, t in ((468.5, 804.2, 20), (600.8, 685.5, 80)):  # planted in the gravel
        world.prop('qu_pickaxe', x, y, z + 0.05, t)
    s.put('qu_truck_shed', truck_shed(), 545, 716, 0, z=z, foot=(21, 10), colour='#a08672', light=W.lamp('#fff0cc', 1.2, 12, (0, -5.6, 4.4)))
    s.put('qu_scale', weighbridge(), 584, 704, z=z, foot=(3.6, 13), colour='#a9aaa4')
    world.prop('wo_cabin_white', 591.5, 704, z, 270)
    # the office yard by the road in
    for x, y, t, n in ((603, 681, 270, 'white'), (603, 690, 270, 'blue')):
        world.prop('wo_cabin_' + n, x, y, z, t)
    s.put('qu_gate_sign', gate_sign(), 573, 671, 8, z=float(P.height(573, 671)) + 0.1, light=W.lamp('#ffe0b0', 1.0, 9, (0, -1.6, 3.2)))
    s.put('qu_fuel', W.flat_tank(6.5, 1.25, '#d9d4c6', 0.8), 638, 706, 90, z=z, foot=(2.6, 6.5), colour='#bdb9ae')
    m = Mesh()
    W.sign(m, 'danger', (-0.7, 0), (0.7, 0), 1.2, posts=True)
    s.put('qu_danger', m, 634.8, 700.5, 270, z=z)
    for x, y in ((606, 697), (596, 742), (566, 788), (520, 835), (505, 772), (606, 822)):
        world.prop('wo_mast', x, y, z - 0.05, (x * 13) % 360)
    W.floods(world, 'Ember Ridge Quarry', [(599, 697.5, 5.2), (597, 741, 5.2), (566, 790, 5.2), (521, 834, 5.2), (506, 771, 5.2), (607, 821, 5.2), (478, 792, 5.2)], '#ffe8c4')
    for n, x, y, t in (('wo_skip_yellow', 602, 768, 12), ('wo_skip_yellow', 566, 733, 95), ('wo_timber', 505, 790, 5), ('wo_timber', 507, 793.5, 8),
                       ('wo_cable_drum', 628, 692, 0), ('wo_drum_rust', 634, 712, 0), ('wo_drum_blue', 635.2, 712.5, 0), ('wo_crates', 604, 695.5, 20),
                       ('wo_pallets', 601, 760, 0), ('wo_tyres', 557, 722, 0), ('wo_tyres', 559, 723.5, 40), ('wo_crates', 493, 806, 70),
                       ('wo_drum_rust', 490, 794, 0), ('wo_cable_drum', 497, 806.5, 30), ('wo_hauler_red', 590, 776, 200), ('wo_crates', 446, 803, 0)):
        world.prop(n, x, y, z, t)
    ground_marks = Mesh()
    for q in ([(584, 676), (584, 725), (575, 760), (552, 782)], [(584, 725), (592, 770), (600, 800), (598, 825)], [(545, 706), (560, 698), (584, 690)],
              [(552, 782), (520, 780), (490, 785)], [(600, 800), (570, 845), (520, 845), (500, 820)]):
        W.streaks_on(ground_marks, q, 0.18, '#6b5a48', 0.5, 2.0, 0.8, ground=lambda x, y: np.full(len(x), P.QUARRY_Z))
    s.ground('qu_tracks', ground_marks)
    r = np.random.default_rng(83)
    rim = LineString([(640, 676), (645, 692), (644.5, 729), (629.5, 785), (624, 844), (589, 870)])
    m = Mesh()                                              # a bank of spoil along the open side
    for k in range(int(rim.length // 6.5)):
        x, y = rim.interpolate(6.5 * k + 3).coords[0]
        m.add(pile(r.uniform(4.0, 5.6), r.uniform(1.3, 2.4), ('#a3937e', '#b3a088', '#97877a')[k % 3], 10 + k), (x, y, z - 0.1), r.uniform(0, 360))
    for x, y, wide, high, c in ((586, 850, 7.5, 5.0, '#a89a88'), (571, 846, 6.0, 3.8, '#b8a58a'), (520, 748, 6.5, 4.2, '#9c8d7c'), (531, 751, 5.0, 3.0, '#ab9a84'),
                                (640, 680, 4.0, 2.4, '#8f8275')):
        m.add(pile(wide, high, c, 40 + x), (x, y, z - 0.1))
    world.place(world.model('qu_spoil', m), (0, 0, 0), group='Ember Ridge Quarry')
    c = P.QUARRY.buffer(-6).exterior                        # stones that fell from the walls
    for k in range(38):
        x, y = c.interpolate(r.uniform(0, c.length)).coords[0]
        if x < 600 and y > 735 and abs(y - MY) > 7 and min(math.dist((x, y), v[1:]) for v in VEINS) > 3:
            world.prop(f'wo_rock{k % 3}', x, y, z - 0.05, r.uniform(0, 360), r.uniform(0.4, 1.3))
    world.markers.update({
        'mine.shop': (599.5, 681, z, 90), 'mine.smelter': (621.3, 750.4, z, 90), 'mine.sale': (599.5, 690, z, 90),
        'mine.trucks': (545, 704, z, 180), 'mine.loading': (601, 802, z, 90), 'mine.mouth': (PORTAL + 6, MY, z, 270)})
    for kind in ORES:
        for k, (_, x, y) in enumerate((v for v in VEINS if v[0] == kind), 1):
            world.markers[f'mine.{kind}.{k}'] = (x, y, z, 0)
    world.cameras.update({
        'quarry': ('640 690 +38 520 800 +2', 16), 'quarry_floor': ('590 730 +1.8 480 800 +12', 16), 'mine_front': ('482 794 +1.7 459 800 +3', 11),
        'mine_drift': ('440 800 =36 400 805 =36', 12), 'mine_chamber': ('399 806 =36 386 808 =35.5', 12), 'smelter': ('603 740 +2.2 622 754 +3', 14)})

