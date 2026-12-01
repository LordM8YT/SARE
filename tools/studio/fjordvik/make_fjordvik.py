"""SARE RP Fjordvik: a roleplay town for about 20 players, made as a SARE
Studio world (content/sare-rp-fjordvik), so it opens and edits in Studio.

A fictional Norwegian harbour town, about 1.3 x 1.1 km: a downtown grid of
apartment blocks with shops, an office quarter, a town square, a hospital,
flats in the east, an industrial area in the north-east, wooden houses on
the hills in the north-west, and a harbour on the fjord in the south. Every
building is a Studio part with a building material, so it can be moved,
resized or deleted in Studio. Trees, lamps, benches and other small props
are Meshy models (tools/blender/props) placed through `props.json`
with levels of detail, so they stay cheap on weak PCs.

    python3 tools/studio/fjordvik/make_fjordvik.py      (needs: pip install bpy==5.1.2)

Coordinates are Blender axes (x east, y north, z up, metres) round the
pack's origin; rotation is degrees. Everything is CC0 (the Meshy props are
the project's own, made on a paid plan).
"""
import json
import math
import os
import random
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
OUT = os.path.join(ROOT, 'content', 'sare-rp-fjordvik')
PACK_ID = 'sare-rp-fjordvik'
ANCHOR = (2500.0, -1670.0)          # game position of the pack's origin

rng = random.Random(7)


def hexcol(h):
    h = h.lstrip('#')
    # linear-ish: the engine takes 0-1 colours as they are
    return [round(int(h[i:i + 2], 16) / 255, 3) for i in (0, 2, 4)]


# --- Layout -------------------------------------------------------------------

class Layout:
    """layout.json nodes. Groups keep the Studio tree tidy."""

    def __init__(self):
        self.nodes = []
        self.groups = {}

    def _id(self):
        return len(self.nodes) + 1

    def group(self, name, parent=None):
        key = (name, parent)
        if key not in self.groups:
            node = {'id': self._id(), 'name': name}
            if parent:
                node['parent'] = parent
            self.nodes.append(node)
            self.groups[key] = node['id']
        return self.groups[key]

    def node(self, name, asset, at, turn=0.0, parent=None, **extra):
        node = {'id': self._id(), 'name': name, 'asset': asset,
                'transform': {'position': [round(v, 3) for v in at],
                              'rotation': [0, 0, round(turn, 2)], 'scale': [1, 1, 1]}}
        if parent:
            node['parent'] = parent
        node.update(extra)
        self.nodes.append(node)
        return node['id']

    def part(self, name, at, size, color, material='plastic', turn=0.0, shape='block',
             parent=None, collision=True, transparency=0.0):
        part = {'shape': shape, 'size': [round(max(s, 0.05), 3) for s in size],
                'color': color, 'material': material}
        if transparency:
            part['transparency'] = transparency
        extra = {'part': part}
        if not collision:
            extra['collision'] = False
        asset = 'builtin:part-block' if shape == 'block' else f'builtin:part-{shape.replace("_", "-")}'
        return self.node(name, asset, at, turn, parent, **extra)

    def road(self, name, points, width, closed=False, parent=None):
        return self.node(name, 'builtin:spline-road', (0, 0, 0.02), parent=parent,
                         road={'points': [[round(p[0], 2), round(p[1], 2), round(p[2] if len(p) > 2 else 0.0, 2)]
                                          for p in points],
                               'width': width, 'closed': closed})

    def write(self, path, settings):
        doc = {'format': 'sare-world-layout', 'version': 2, 'next_id': len(self.nodes) + 1,
               'settings': settings, 'nodes': self.nodes}
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(doc, f, separators=(',', ':'))


L = Layout()


def rot(x, y, deg):
    a = math.radians(deg)
    return x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)


# --- Terrain ------------------------------------------------------------------

TERRAIN_SIZE = 1600.0
TERRAIN_CELLS = 128


def shore_y(x):
    """The fjord's edge: land north of it."""
    return -470.0 + 18 * math.sin(x / 130.0) - (0.00012 * x * x if abs(x) > 300 else 0.0)


HARBOUR = (-300.0, 300.0)          # x span of the straight concrete quay
QUAY_Y = -462.0


def hill(x, y):
    """Hills in the north-west (houses) and a ridge along the north."""
    h = 0.0
    d = math.hypot((x + 560) / 1.2, y - 520)
    h += 26 * max(0.0, 1 - d / 420) ** 1.6
    h += 10 * max(0.0, (y - 560) / 240)
    return h


def flat(x, y):
    """Where the town is flat (downtown, harbour, east, industry)."""
    return -340 <= x <= 680 and -470 <= y <= 140 or 180 <= x <= 680 and y <= 620


def height(x, y):
    sy = shore_y(x)
    in_quay = HARBOUR[0] <= x <= HARBOUR[1]
    if y < sy:
        if in_quay and y > QUAY_Y - 3:
            return 0.0
        return max(-7.0, -1.5 - (sy - y) * 0.12)
    land = 0.0 if flat(x, y) else hill(x, y)
    if not in_quay and y < sy + 40:                         # beach
        t = (y - sy) / 40
        land = land * t + (-1.2) * (1 - t)
    return land


def build_terrain():
    side = TERRAIN_CELLS + 1
    step = TERRAIN_SIZE / TERRAIN_CELLS
    heights, paint = [], []
    for row in range(side):
        y = -TERRAIN_SIZE / 2 + row * step
        for col in range(side):
            x = -TERRAIN_SIZE / 2 + col * step
            heights.append(round(height(x, y), 2))
    for row in range(TERRAIN_CELLS):
        y = -TERRAIN_SIZE / 2 + (row + 0.5) * step
        for col in range(TERRAIN_CELLS):
            x = -TERRAIN_SIZE / 2 + (col + 0.5) * step
            h = height(x, y)
            sy = shore_y(x)
            if y < sy + 40 and not (HARBOUR[0] <= x <= HARBOUR[1]):
                paint.append(3)                              # sand
            elif h > 22:
                paint.append(4)                              # rock
            elif flat(x, y):
                paint.append(0)
            else:
                paint.append(1)                              # grass
    g = L.group('Ground')
    L.node('Terrain', 'builtin:terrain', (0, 0, 0), parent=g,
           terrain={'size': TERRAIN_SIZE, 'cells': TERRAIN_CELLS, 'heights': heights,
                    'color': [0.36, 0.5, 0.27], 'paint': paint})
    # the fjord: one water block, its top the water line
    L.part('Fjord', (0, -500 - 300 + 30, -9), (TERRAIN_SIZE, 600, 8.6), hexcol('2f6f8f'), 'water', parent=g,
           collision=False)
    # the quay: a concrete wall along the harbour
    w = HARBOUR[1] - HARBOUR[0]
    L.part('Quay', ((HARBOUR[0] + HARBOUR[1]) / 2, QUAY_Y - 4, -7), (w, 8, 7.25), hexcol('9a9a96'), 'concrete',
           parent=g)
    for i in range(int(w // 24)):                               # bollards
        x = HARBOUR[0] + 12 + i * 24
        L.part('Bollard', (x, QUAY_Y - 6.8, 0.25), (0.5, 0.5, 0.7), hexcol('2b2d30'), 'metal',
               shape='cylinder', parent=g)


# --- Streets ------------------------------------------------------------------

GRID_X = [-325, -195, -65, 65, 195, 325]
GRID_Y = [-440, -320, -200, -80, 40]
STREET = 14.0
AVENUE = 18.0                       # x = 65 and y = -200: the main streets
RING = 16.0
PAVE = 4.0


def street_width(axis, value):
    if (axis == 'x' and value == -65) or (axis == 'y' and value == -200):
        return AVENUE
    if axis == 'y' and value == -440:
        return 16.0
    return STREET


def rounded(points, radius=40.0, steps=4):
    """A closed polygon with rounded corners, as road points."""
    out = []
    n = len(points)
    for i in range(n):
        p0, p1, p2 = points[i - 1], points[i], points[(i + 1) % n]
        a = (p0[0] - p1[0], p0[1] - p1[1])
        b = (p2[0] - p1[0], p2[1] - p1[1])
        la, lb = math.hypot(*a), math.hypot(*b)
        r = min(radius, la / 2, lb / 2)
        s = (p1[0] + a[0] / la * r, p1[1] + a[1] / la * r)
        e = (p1[0] + b[0] / lb * r, p1[1] + b[1] / lb * r)
        for k in range(steps + 1):
            t = k / steps
            # quadratic Bezier s -> p1 -> e
            x = (1 - t) ** 2 * s[0] + 2 * (1 - t) * t * p1[0] + t * t * e[0]
            y = (1 - t) ** 2 * s[1] + 2 * (1 - t) * t * p1[1] + t * t * e[1]
            out.append((x, y))
    return out


def on_ground(points):
    return [(x, y, height(x, y)) for x, y in points]


def line(a, b, step=40.0):
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) // step))
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


RING_POINTS = [(-640, -440), (680, -440), (680, 620), (-640, 620)]
ROADS = []          # (points, width) for lamps and the map


def build_streets():
    g = L.group('Streets')
    ring = rounded(RING_POINTS, 60)
    L.road('Ring road', on_ground(ring), RING, closed=True, parent=g)
    ROADS.append((ring + ring[:1], RING))
    for x in GRID_X:
        pts = line((x, -440), (x, 620 if x in (-65, 195) else 40))
        L.road(f'Street x{x}', on_ground(pts), street_width('x', x), parent=g)
        ROADS.append((pts, street_width('x', x)))
    for y in GRID_Y[1:]:
        pts = line((-640, y), (680, y)) if y in (-200, 40) else line((-325, y), (325, y))
        L.road(f'Street y{y}', on_ground(pts), street_width('y', y), parent=g)
        ROADS.append((pts, street_width('y', y)))
    # industry and hospital streets
    for pts, w in ([line((325, 300), (680, 300)), STREET], [line((450, 40), (450, -440)), STREET],
                   [line((195, 160), (680, 160)), STREET]):
        L.road('Street', on_ground(pts), w, parent=g)
        ROADS.append((pts, w))
    # the hills: winding lanes between the houses
    for k, (a, b, c) in enumerate([((-325, 40), (-470, 170), (-640, 230)),
                                   ((-325, 40), (-380, 300), (-520, 430)),
                                   ((-195, 40), (-230, 330), (-300, 620)),
                                   ((-640, 420), (-470, 470), (-300, 620))]):
        pts = [(a[0] + (b[0] - a[0]) * t * 2, a[1] + (b[1] - a[1]) * t * 2) if t <= 0.5 else
               (b[0] + (c[0] - b[0]) * (t - 0.5) * 2, b[1] + (c[1] - b[1]) * (t - 0.5) * 2)
               for t in [i / 12 for i in range(13)]]
        L.road(f'Lane {k + 1}', on_ground(pts), 9.0, parent=g)
        ROADS.append((pts, 9.0))


# --- Buildings ----------------------------------------------------------------

PLASTER = ['efe6d2', 'e8d3a9', 'd9b48a', 'c97f5a', 'e3d3b0', 'b8c7b0', 'f0e2c0', 'd8c2c8', 'c9d4dc']
BRICK = ['ffffff', 'f2e6e0', 'e8dcd4']
WOOD = ['b83a2e', 'e6c35a', 'f2f0ea', '8fa4ae', '6b8f5a', 'c96b3c', 'efe0c0']
ROOF = ['3a3c40', '5a3a30', '4a4e52', '7a4a3a']

# Blocks of the grid (by their south-west corner) that hold something else.
SPECIAL = {
    (-65, -200): 'square',
    (65, -200): 'offices',
    (65, -80): 'offices',
}
RP_LOTS = {}        # name -> (x, y, w, d, turn): ground kept free for the RP buildings
BUILDINGS = []      # (x, y, w, d, turn, colour) footprints for the map


def building(name, x, y, w, d, floors, material, colour, turn=0.0, parent=None, floor=3.2, shops=False):
    h = floors * floor + (4.2 if shops else 0.0) + 0.6
    z = min(height(*p) for p in corners(x, y, w, d, turn)) - 0.5
    L.part(name, (x, y, z), (w, d, h + 0.5), colour, material, turn, parent=parent)
    BUILDINGS.append((x, y, w, d, turn, colour))
    if material in ('office', 'warehouse', 'flats') and w > 8 and d > 8:
        # air conditioning boxes on flat roofs
        for _ in range(rng.randint(1, 3)):
            ax, ay = rot(rng.uniform(-w / 2 + 2, w / 2 - 2), rng.uniform(-d / 2 + 2, d / 2 - 2), turn)
            PROPS.append(('ac_unit_roof', x + ax, y + ay, z + h + 0.5, math.radians(turn), 1.0))
    return z + h + 0.5


def corners(x, y, w, d, turn):
    out = []
    for u, v in ((-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)):
        dx, dy = rot(u, v, turn)
        out.append((x + dx, y + dy))
    return out


def roof_gable(name, x, y, z, w, d, turn, colour, parent):
    """Two wedges back to back: the ridge runs along the building's width."""
    rise = min(d * 0.35, 4.0)
    for side in (0, 180):
        ox, oy = rot(0, -d / 4 if side == 0 else d / 4, turn)
        L.part(name, (x + ox, y + oy, z), (w + 0.4, d / 2 + 0.2, rise), colour, 'tiles',
               turn + side, shape='wedge', parent=parent)


def perimeter_block(x0, y0, x1, y1, parent, style):
    """Buildings round the edge of a city block, a courtyard inside."""
    depth = 16.0
    sides = [  # (start, end, inward turn) along each edge
        ((x0, y0), (x1, y0), 0), ((x1, y0), (x1, y1), 90),
        ((x1, y1), (x0, y1), 180), ((x0, y1), (x0, y0), 270)]
    for (a, b, turn) in sides:
        length = math.hypot(b[0] - a[0], b[1] - a[1])
        # leave the corners to the north and south rows
        start, end = (0.0, length) if turn in (0, 180) else (depth, length - depth)
        s = start
        while s < end - 6:
            f = min(rng.uniform(13, 22), end - s)
            if end - (s + f) < 9:
                f = end - s
            t = (s + f / 2) / length
            cx = a[0] + (b[0] - a[0]) * t
            cy = a[1] + (b[1] - a[1]) * t
            ix, iy = rot(0, depth / 2, turn)
            bx, by = cx + ix, cy + iy
            if not any(inside_lot(bx, by, lot, f / 2 + 2) for lot in RP_LOTS.values()):
                material, colour, floors, shops = style()
                building('Apartment block', bx, by, f - 0.2, depth, floors, material, colour, turn,
                         parent, shops=shops)
            s += f
    # the courtyard: grass and a few trees (not where an RP place took the block)
    if any(inside_lot((x0 + x1) / 2, (y0 + y1) / 2, lot) for lot in RP_LOTS.values()):
        return
    L.part('Courtyard', ((x0 + x1) / 2, (y0 + y1) / 2, 0.0), (x1 - x0 - 2 * depth, y1 - y0 - 2 * depth, 0.12),
           hexcol('5c8a3e'), 'smooth', parent=parent)
    for _ in range(3):
        tree('tree_linden', rng.uniform(x0 + depth + 6, x1 - depth - 6), rng.uniform(y0 + depth + 6, y1 - depth - 6))


def inside_lot(x, y, lot, reach=6.0):
    """Whether a building at x, y reaching `reach` metres round would touch `lot`."""
    lx, ly, w, d, turn = lot
    u, v = rot(x - lx, y - ly, -turn)
    return abs(u) < w / 2 + reach and abs(v) < d / 2 + reach


def downtown_style():
    r = rng.random()
    floors = rng.choice([4, 4, 5, 5, 6])
    if r < 0.6:
        return 'apartment_shops', hexcol(rng.choice(PLASTER)), floors, True
    if r < 0.85:
        return 'brick_shops', hexcol(rng.choice(BRICK)), floors, True
    return 'apartment', hexcol(rng.choice(PLASTER)), floors + 1, False


def build_downtown():
    g = L.group('Downtown')
    for i in range(len(GRID_X) - 1):
        for j in range(len(GRID_Y) - 1):
            xa, xb, ya, yb = GRID_X[i], GRID_X[i + 1], GRID_Y[j], GRID_Y[j + 1]
            x0 = xa + street_width('x', xa) / 2
            x1 = xb - street_width('x', xb) / 2
            y0 = ya + street_width('y', ya) / 2
            y1 = yb - street_width('y', yb) / 2
            block = L.group(f'Block {i + 1}-{j + 1}', g)
            # pavement: a kerb-high concrete slab under the whole block
            L.part('Pavement', ((x0 + x1) / 2, (y0 + y1) / 2, -0.1), (x1 - x0, y1 - y0, 0.3),
                   hexcol('b9b6ae'), 'concrete', parent=block)
            kind = SPECIAL.get((xa, ya))
            inner = (x0 + PAVE, y0 + PAVE, x1 - PAVE, y1 - PAVE)
            if kind == 'square':
                town_square(*inner, block)
            elif kind == 'offices':
                office_block(*inner, block)
            else:
                perimeter_block(*inner, block, downtown_style)
            street_lamps_round(x0, y0, x1, y1)


def town_square(x0, y0, x1, y1, parent):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    L.part('Square paving', (cx, cy, 0.0), (x1 - x0, y1 - y0, 0.2), hexcol('c9c2b2'), 'tiles', parent=parent)
    L.part('Lawn', (cx - 22, cy, 0.0), (40, 60, 0.25), hexcol('5c8a3e'), 'smooth', parent=parent)
    L.part('Lawn', (cx + 22, cy, 0.0), (40, 60, 0.25), hexcol('5c8a3e'), 'smooth', parent=parent)
    L.part('Fountain basin', (cx, cy, 0.0), (12, 12, 0.7), hexcol('d8d4cc'), 'concrete', shape='cylinder',
           parent=parent)
    L.part('Fountain water', (cx, cy, 0.2), (11, 11, 0.4), hexcol('4f9fc0'), 'water', parent=parent,
           collision=False)
    L.part('Fountain', (cx, cy, 0.5), (1.4, 1.4, 3.0), hexcol('d8d4cc'), 'concrete', shape='cylinder',
           parent=parent)
    for k in range(10):
        a = k / 10 * math.tau
        tree('tree_linden', cx + math.cos(a) * 44, cy + math.sin(a) * 36)
    for k in range(8):
        a = (k + 0.5) / 8 * math.tau
        prop('bench_park', cx + math.cos(a) * 12, cy + math.sin(a) * 12, math.degrees(a) + 90)
    for dx, dy in ((-30, -30), (30, 30), (-30, 30), (30, -30)):
        prop('trash_bin', cx + dx, cy + dy, 0)
    prop('kiosk', cx + 40, cy - 32, 180)


def office_block(x0, y0, x1, y1, parent):
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    L.part('Plaza', (cx, cy, 0.0), (x1 - x0, y1 - y0, 0.2), hexcol('c9ccd0'), 'tiles', parent=parent)
    for dx in (-24, 24):
        floors = rng.randint(9, 15)
        building('Office tower', cx + dx, cy, 32, 30, floors, 'office', hexcol(rng.choice(BRICK)), 0, parent,
                 floor=3.6)
    for dx in (-48, 48):
        for dy in (-34, 34):
            tree('tree_birch', cx + dx, cy + dy)


def build_east():
    """Flats east of downtown, the hospital comes in a later step."""
    g = L.group('East')
    for x in (360, 395, 510, 545, 600):
        for y in (-400, -330, -260, -40, 10):
            if 420 <= x <= 480:
                continue
            if any(inside_lot(x, y, lot) for lot in RP_LOTS.values()):
                continue
            building('Flats', x, y, 14, 46, rng.randint(4, 8), 'flats', hexcol(rng.choice(PLASTER[:6] + BRICK)),
                     90 if y > -100 else 0, g, floor=3.0)
    for _ in range(40):
        tree('tree_birch', rng.uniform(340, 660), rng.uniform(-420, 30))


def build_industry():
    g = L.group('Industry')
    for x in range(230, 680, 70):
        for y in (200, 250, 350, 420, 500, 570):
            if rng.random() < 0.3:
                continue
            if any(inside_lot(x, y, lot) for lot in RP_LOTS.values()):
                continue
            w, d = rng.uniform(36, 56), rng.uniform(22, 34)
            if y in (200, 250):
                d = 26
            building('Warehouse', x, y, w, d, 1, 'warehouse', hexcol(rng.choice(['c8ccd0', 'a8b4bc', 'b8a898', 'd0d0c8', '8c9aa0'])),
                     0, g, floor=rng.uniform(8, 11))
            L.part('Yard', (x, y, 0.0), (w + 12, d + 12, 0.15), hexcol('8a8a86'), 'concrete', parent=g)


def build_houses():
    """Wooden houses along the hill lanes and the west."""
    g = L.group('Houses')
    taken = []
    for pts, width in ROADS:
        if width != 9.0:
            continue
        for k in range(len(pts) - 1):
            a, b = pts[k], pts[k + 1]
            seg = math.hypot(b[0] - a[0], b[1] - a[1])
            heading = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
            for s in range(8, int(seg), 22):
                t = s / seg
                px, py = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
                for side in (1, -1):
                    nx, ny = rot(0, side * 17, heading)
                    hx, hy = px + nx, py + ny
                    if flat(hx, hy) or hy > 640 or hx < -760 or any(math.hypot(hx - tx, hy - ty) < 20 for tx, ty in taken):
                        continue
                    if any(near_road(hx, hy, 12)):
                        continue
                    taken.append((hx, hy))
                    house(hx, hy, heading + (0 if side < 0 else 180), g)
    # the west, beside downtown
    for x in range(-600, -350, 34):
        for y in range(-400, 20, 30):
            if y < shore_y(x) + 45 or any(near_road(x, y, 12)):
                continue
            turn = rng.choice([0, 90, 180, 270])
            house(x + rng.uniform(-3, 3), y + rng.uniform(-3, 3), turn, g, terrace=turn in (0, 180) and rng.random() < 0.35)


def near_road(x, y, margin):
    for pts, width in ROADS:
        for k in range(len(pts) - 1):
            a, b = pts[k], pts[k + 1]
            vx, vy = b[0] - a[0], b[1] - a[1]
            ll = vx * vx + vy * vy or 1.0
            t = max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / ll))
            if math.hypot(x - a[0] - vx * t, y - a[1] - vy * t) < width / 2 + margin:
                yield True
                return


HOUSES = []         # (x, y, d, turn) of every house, for courier drop-offs
# Meshy houses (tools/blender/props/models): name -> (width, depth). Their
# front door faces the model's -y, like the house lots here.
HOUSE_MODELS = {
    'house_red_farm': (11.4, 11.0),
    'house_sveitser_white': (11.0, 12.0),
    'house_yellow': (9.0, 8.0),
    'house_bluegrey': (11.0, 11.0),
    'house_funkis_white': (11.0, 9.0),
}
TERRACE = ('house_terrace_row', 21.0, 8.5)
FREE = []           # (x, y, r): ground kept for landmarks, no houses


def model(name, x, y, w, d, turn, parent, scale=1.0):
    """A Meshy building on a plinth: the plinth fills the slope under it, so
    the model stands level at the highest corner of its lot."""
    tops = [height(*p) for p in corners(x, y, w * scale, d * scale, turn)]
    low, high = min(tops), max(tops)
    if high - low > 0.15:
        L.part('Plinth', (x, y, low - 0.5), (w * scale + 0.6, d * scale + 0.6, high - low + 0.6),
               hexcol('9a958c'), 'concrete', turn, parent=parent)
    PROPS.append((name, x, y, high + 0.1, math.radians(turn), scale))
    BUILDINGS.append((x, y, w * scale, d * scale, turn, hexcol('c8b8a0')))


def house(x, y, turn, parent, terrace=False):
    if any(math.hypot(x - fx, y - fy) < r for fx, fy, r in FREE):
        return
    if terrace:
        name, w, d = TERRACE
    else:
        name = rng.choice(sorted(HOUSE_MODELS))
        w, d = HOUSE_MODELS[name]
    HOUSES.append((x, y, d, turn))
    model(name, x, y, w, d, turn, parent, rng.uniform(0.95, 1.05))
    if rng.random() < 0.7:
        tree(rng.choice(['tree_birch', 'tree_spruce']), *offset(x, y, rng.uniform(-10, 10), d / 2 + rng.uniform(3, 6), turn))
    if rng.random() < 0.5:
        # a garden fence along the front, either side of the path
        for u in (-w / 2 + 0.9, -w / 2 + 2.7, w / 2 - 2.7, w / 2 - 0.9):
            prop('fence_garden_wood', *offset(x, y, u, -d / 2 - 3.0, turn), turn)


def offset(x, y, u, v, turn):
    dx, dy = rot(u, v, turn)
    return x + dx, y + dy


HOTEL_X = -210.0


def build_landmarks():
    """The Meshy church, lighthouse and playground, before the houses so
    they keep their ground."""
    g = L.group('Landmarks')
    church = (-470.0, -130.0)
    FREE.append((*church, 30.0))
    model('church_wood_white', *church, 16.1, 26.0, 180, g)
    play = (-470.0, -80.0)
    FREE.append((*play, 12.0))
    L.part('Playground sand', (play[0], play[1], height(*play) - 0.4), (14, 10, 0.5), hexcol('d8c79a'), 'sand', 0, parent=g)
    prop('playground_set', *play, 0)
    for u in (-5, 5):
        prop('bench_park', play[0] + u, play[1] - 6, 0)
    lx = 330.0
    model('lighthouse_harbour', lx, shore_y(lx) + 1.0, 5.8, 5.8, 0, g)
    for (x, y), r in ((church, 30.0), (play, 12.0)):
        if any(near_road(x, y, r * 0.4)):
            print(f'  warning: landmark at {x:.0f},{y:.0f} is close to a road')


def build_harbour():
    g = L.group('Harbour')
    # the hotel faces the fjord from the quay
    model('hotel_brick_corner', HOTEL_X, QUAY_Y + 30, 33.1, 13.9, 0, g, 1.15)
    for i, x in enumerate(range(-280, 290, 70)):
        if abs(x) < 40 or x == HOTEL_X:
            continue
        building('Harbour warehouse', x, QUAY_Y + 30, 44, 22, 1, 'brick_apartment' if i % 2 else 'warehouse',
                 hexcol(rng.choice(BRICK + ['c8ccd0'])), 0, g, floor=8.0)
    for x in range(-560, -330, 28):
        y = shore_y(x) - 2
        prop('boathouse_red', x, y, 180)
    for x in range(340, 640, 30):
        prop('boathouse_red', x, shore_y(x) - 2, 180)



# --- RP buildings with interiors -----------------------------------------------

def inner_block(i, j):
    """Inside edges (after the pavement) of downtown block i, j."""
    xa, xb, ya, yb = GRID_X[i], GRID_X[i + 1], GRID_Y[j], GRID_Y[j + 1]
    return (xa + street_width('x', xa) / 2 + PAVE, ya + street_width('y', ya) / 2 + PAVE,
            xb - street_width('x', xb) / 2 - PAVE, yb - street_width('y', yb) / 2 - PAVE)


def edge_lot(i, j, side, t, w, d=16.0):
    """A lot on one edge of block i, j facing its street: (x, y, turn). The
    building's front (local -y) faces the street."""
    x0, y0, x1, y1 = inner_block(i, j)
    if side == 'south':
        return x0 + (x1 - x0) * t, y0 + d / 2, 0
    if side == 'north':
        return x0 + (x1 - x0) * t, y1 - d / 2, 180
    if side == 'east':
        return x1 - d / 2, y0 + (y1 - y0) * t, 90
    return x0 + d / 2, y0 + (y1 - y0) * t, 270


class Room:
    """Places parts in a building's own frame: u across (local x), v deep
    (local y, the front is -d/2), z up from the floor."""

    def __init__(self, x, y, turn, parent):
        self.x, self.y, self.turn, self.parent = x, y, turn, parent

    def world(self, u, v):
        dx, dy = rot(u, v, self.turn)
        return self.x + dx, self.y + dy

    def part(self, name, u, v, z, size, color, material='smooth', shape='block', turn=0.0, **kw):
        x, y = self.world(u, v)
        return L.part(name, (x, y, z), size, color, material, self.turn + turn, shape, self.parent, **kw)

    def point(self, u, v, facing=0.0, z=0.3):
        """An RP place: (x, y, z, compass heading). `facing` turns from
        looking into the building (local +y)."""
        x, y = self.world(u, v)
        fx, fy = rot(*rot(0, 1, facing), self.turn)
        return (x, y, z, round(math.degrees(math.atan2(fx, fy)) % 360, 1))


WALL = 0.4
GROUND = 4.4          # ceiling of the ground floor inside


def rp_building(name, x, y, w, d, turn, material, colour, band, upper=1, door=3.0, floor='tiles',
                floor_colour='e4e1da', door_height=3.0):
    """An RP building you can walk into: facade walls, a doorway in the front
    wall (local -y) under a sign band, a floor, a ceiling and a roof. The
    outside has `upper` more floors of windows above the ground floor."""
    g = L.group(name, L.group('RP buildings'))
    RP_LOTS[name] = (x, y, w, d, turn)
    room = Room(x, y, turn, g)
    h = GROUND + upper * 3.2 + 0.6
    z0 = -0.3
    c = hexcol(colour)
    # back and sides
    room.part('Wall', 0, d / 2 - WALL / 2, z0, (w, WALL, h - z0), c, material)
    room.part('Wall', -w / 2 + WALL / 2, 0, z0, (d - 2 * WALL, WALL, h - z0), c, material, turn=90)
    room.part('Wall', w / 2 - WALL / 2, 0, z0, (d - 2 * WALL, WALL, h - z0), c, material, turn=90)
    # front, with the doorway in the middle
    side = (w - door) / 2
    for s in (-1, 1):
        room.part('Front wall', s * (door / 2 + side / 2), -d / 2 + WALL / 2, z0, (side, WALL, h - z0), c, material)
    room.part('Sign', 0, -d / 2 + WALL / 2 - 0.1, door_height, (door + 1.2, WALL + 0.25, h - door_height - 0.3),
              hexcol(band), 'smooth')
    room.part('Band', 0, -d / 2 - 0.05, GROUND - 0.2, (w + 0.3, 0.5, 0.7), hexcol(band), 'smooth')
    room.part('Floor', 0, 0, z0, (w - 2 * WALL, d - 2 * WALL, 0.55), hexcol(floor_colour), floor)
    # plaster inside, so the ground floor does not show the outside walls
    lining = hexcol('ece9e2')
    room.part('Lining', 0, d / 2 - WALL - 0.03, 0.25, (w - 2 * WALL, 0.06, GROUND - 0.25), lining, 'smooth')
    for s in (-1, 1):
        room.part('Lining', s * (w / 2 - WALL - 0.03), 0, 0.25, (d - 2 * WALL, 0.06, GROUND - 0.25), lining, 'smooth',
                  turn=90)
        room.part('Lining', s * (door / 2 + side / 2), -d / 2 + WALL + 0.03, 0.25, (side - WALL, 0.06, GROUND - 0.25),
                  lining, 'smooth')
    room.part('Ceiling', 0, 0, GROUND, (w - 2 * WALL, d - 2 * WALL, 0.3), hexcol('f4f2ee'), 'smooth')
    room.part('Roof', 0, 0, h, (w + 0.4, d + 0.4, 0.4), hexcol('6f6f6c'), 'concrete')
    room.part('Step', 0, -d / 2 - 0.9, -0.3, (door + 1.0, 1.8, 0.5), hexcol('b9b6ae'), 'concrete')
    BUILDINGS.append((x, y, w, d, turn, hexcol(band)))
    return room


def counter(room, u, v, length, colour='7a5a3c', turn=0.0, glass=False):
    room.part('Counter', u, v, 0.25, (length, 0.8, 1.05), hexcol(colour), 'wood', turn=turn)
    room.part('Counter top', u, v, 1.3, (length + 0.1, 0.9, 0.06), hexcol('2c2e30'), 'smooth', turn=turn)
    if glass:
        room.part('Screen', u, v + 0.3, 1.36, (length, 0.06, 1.0), hexcol('cfe6f0'), 'glass', turn=turn)


def chairs(room, u, v, count, colour='3c5a7a', gap=0.8, turn=0.0):
    for k in range(count):
        cu = u + (k - (count - 1) / 2) * gap
        room.part('Chair', cu, v, 0.25, (0.6, 0.6, 0.45), hexcol(colour), 'plastic', turn=turn)
        room.part('Chair back', cu, v + 0.27, 0.7, (0.6, 0.08, 0.5), hexcol(colour), 'plastic', turn=turn)


def shelf(room, u, v, length, turn=0.0, colours=('d94f3c', 'f2c230', '3c8ad9', '5cb85c')):
    room.part('Shelf', u, v, 0.25, (length, 0.7, 1.9), hexcol('c8ccd0'), 'metal', turn=turn)
    for k, col in enumerate(colours):
        for side in (-0.36, 0.36):
            room.part('Goods', u + (k - 1.5) * length / 4, v + side, 0.55 + 0.45 * (k % 3),
                      (length / 4 - 0.2, 0.08, 0.3), hexcol(col), 'plastic', turn=turn, collision=False)


SITES = {}          # RP place key -> (x, y, z, heading)
JOBS = {}           # job -> {key: point}


def build_rp():
    # Bank: on the avenue facing the square
    x, y, t = edge_lot(1, 1, 'north', 0.5, 22)
    r = rp_building('Fjordvik Sparebank', x, y, 22, 16, t, 'brick_apartment', 'ffffff', '1f6b45', upper=3)
    counter(r, 0, 2.5, 14, glass=True)
    chairs(r, -7, -4, 4)
    r.part('Vault door', 0, 7.5, 0.25, (2.6, 0.5, 2.8), hexcol('8d9399'), 'metal')
    r.part('Vault wheel', 0, 7.2, 1.2, (1.2, 0.2, 1.2), hexcol('c0c4c8'), 'metal', shape='cylinder')
    SITES['bank'] = r.point(0, 1.6)
    # Clothes shop and 24/7 shop: shop fronts downtown
    x, y, t = edge_lot(4, 2, 'west', 0.5, 18)
    r = rp_building('Klesbutikken', x, y, 18, 14, t, 'apartment_shops', 'efe6d2', '7a3d8c', upper=3)
    counter(r, 5, 4, 4)
    for k in range(3):
        r.part('Rack', -5 + k * 3, 0, 1.6, (2.2, 0.06, 0.06), hexcol('2c2e30'), 'metal')
        for m in range(5):
            r.part('Clothes', -5.8 + k * 3 + m * 0.4, 0, 0.6, (0.3, 0.5, 1.0),
                   hexcol(rng.choice(['3c5a7a', 'c8322d', 'f2f0ea', '2c2e30', '6b8f5a'])), 'plastic', collision=False)
    r.part('Mirror', -8.4, 4, 0.3, (0.1, 1.2, 2.0), hexcol('dfe8ee'), 'glass', turn=0)
    SITES['clothes'] = r.point(5, 2.6)
    x, y, t = edge_lot(0, 2, 'east', 0.5, 16)
    r = rp_building('Fjordvik 24/7', x, y, 16, 14, t, 'apartment_shops', 'e3d3b0', 'd9261c', upper=3)
    counter(r, -5, -3, 3.5, turn=90)
    for k in range(3):
        shelf(r, 1.5, -2 + k * 2.6, 6)
    r.part('Fridges', 0, 6.1, 0.25, (12, 0.9, 2.1), hexcol('e8eef2'), 'glass')
    SITES['shop_247'] = r.point(-3.8, -3, facing=-90)
    # City hall: north of the square
    x, y, t = edge_lot(2, 3, 'south', 0.5, 40, 20)
    r = rp_building('Fjordvik Rådhus', x, y, 40, 20, t, 'brick_apartment', 'ffffff', 'a65a42', upper=4, door=5)
    for k in range(6):
        r.part('Column', -12.5 + k * 5, -11.5, 0.2, (1.2, 1.2, 9.0), hexcol('efe8da'), 'concrete', shape='cylinder')
    r.part('Portico', 0, -11.5, 9.2, (30, 4, 0.8), hexcol('efe8da'), 'concrete')
    counter(r, 0, 3, 10)
    chairs(r, -10, -4, 5)
    chairs(r, 10, -4, 5)
    SITES['city_hall'] = r.point(0, 1.8)

    # Police: its own block west of the square, cars in the yard behind
    x0, y0, x1, y1 = inner_block(1, 3)
    cx = (x0 + x1) / 2
    r = rp_building('Fjordvik politistasjon', cx, y0 + 13, 36, 22, 0, 'apartment', 'd8dde2', '33507e', upper=2,
                    door=4)
    counter(r, 0, -4, 9, colour='3a4a5e')
    chairs(r, -12, -8, 4)
    r.part('Inner wall', -6, 2, 0.25, (23, 0.25, 4.15), hexcol('e8e8e4'), 'smooth')
    r.part('Inner wall', 14, 2, 0.25, (7, 0.25, 4.15), hexcol('e8e8e4'), 'smooth')
    for k in range(6):
        r.part('Locker', -16 + k * 1.0, 9.6, 0.25, (0.9, 0.6, 2.0), hexcol('5a6a7a'), 'metal')
    for k in range(2):  # two cells with bars
        cu = 9 + k * 5
        r.part('Cell wall', cu + 2.4, 6.5, 0.25, (0.2, 8.5, 4.15), hexcol('c8ccd0'), 'concrete')
        for b in range(9):
            r.part('Bar', cu - 2 + b * 0.5, 2.4, 0.25, (0.08, 0.08, 4.0), hexcol('3a3c40'), 'metal', shape='cylinder')
        r.part('Bunk', cu, 9.4, 0.25, (2.0, 0.9, 0.5), hexcol('8d9399'), 'metal')
    L.part('Police yard', (cx, y1 - 18, 0.0), (x1 - x0, 36, 0.22), hexcol('7a7c7e'), 'concrete', parent=r.parent)
    for k in range(6):
        L.part('Parking line', (cx - 25 + k * 5, y1 - 14, 0.23), (0.15, 6, 0.02), hexcol('f2f2f2'), 'smooth',
               parent=r.parent, collision=False)
    RP_LOTS['police yard'] = (cx, y1 - 18, x1 - x0, 36, 0)
    JOBS['police'] = {'duty': r.point(0, -5.6), 'armory': r.point(-13, 8.2, facing=0),
                      'garage': (cx, y1 - 22, 0.3, 90.0), 'cell': r.point(9, 6, facing=180),
                      'release': r.point(0, -13, facing=180)}

    # Hospital (EMS): east, ambulances under a canopy at the front
    r = rp_building('Fjordvik sykehus', 545, -150, 56, 26, 0, 'flats', 'f4f4f2', 'c8202a', upper=4, door=5)
    counter(r, 0, -6, 8, colour='e8e8e4')
    chairs(r, -16, -8, 6, colour='6b8f5a')
    for k in range(5):
        bu = -20 + k * 6
        r.part('Bed', bu, 8, 0.25, (2.0, 1.0, 0.7), hexcol('f2f2f2'), 'smooth')
        r.part('Pillow', bu - 0.7, 8, 0.95, (0.4, 0.8, 0.15), hexcol('dfe8ee'), 'smooth', collision=False)
        r.part('Curtain', bu + 2.8, 8, 0.25, (0.05, 2.4, 2.4), hexcol('9fc6d0'), 'smooth', collision=False)
    r.part('Inner wall', 0, 4, 0.25, (40, 0.25, 4.15), hexcol('e8e8e4'), 'smooth')
    r.part('Canopy', 20, -18, 4.0, (12, 8, 0.4), hexcol('c8202a'), 'smooth')
    for su in (14.5, 25.5):
        r.part('Pillar', su, -21.5, 0.0, (0.5, 0.5, 4.0), hexcol('d8d8d4'), 'concrete', shape='cylinder')
    JOBS['ems'] = {'reception': r.point(0, -8), 'duty': r.point(-10, 6, facing=180), 'garage': r.point(20, -18, facing=180)}

    # Mechanic: a workshop hall in the industry, wide door for cars
    r = rp_building('Fjordvik Bilverksted', 280, 205, 30, 20, 0, 'warehouse', 'c8ccd0', 'e07b1a', upper=1, door=10,
                    floor='concrete', floor_colour='9a9a98', door_height=4.0)
    for k in range(2):
        lu = -6 + k * 12
        for s in (-1.3, 1.3):
            r.part('Lift post', lu + s, 3, 0.25, (0.3, 0.3, 2.6), hexcol('c8322d'), 'metal')
        r.part('Lift', lu, 3, 1.0, (2.2, 4.6, 0.15), hexcol('3a3c40'), 'metal')
    r.part('Workbench', 0, 9.2, 0.25, (8, 0.8, 0.95), hexcol('6a5a4a'), 'wood')
    for k in range(4):
        r.part('Tyres', 12.5, 6 - k * 1.2, 0.25, (0.9, 0.9, 1.2), hexcol('1e1f20'), 'plastic', shape='cylinder')
    JOBS['mechanic'] = {'workshop': r.point(0, 2), 'duty': r.point(-12, 8, facing=-90), 'vehicle': r.point(0, -16)}

    # Courier depot: shelves of parcels and a loading door
    r = rp_building('Fjordvik Pakkesentral', 440, 420, 34, 22, 0, 'warehouse', 'b8a898', '2b7a3d', upper=1, door=8,
                    floor='concrete', floor_colour='a6a29a', door_height=4.0)
    for k in range(3):
        r.part('Shelf', -10 + k * 10, 6, 0.25, (8, 1.2, 3.0), hexcol('3c6e9c'), 'metal')
        for m in range(6):
            r.part('Parcel', -13 + k * 10 + m * 1.2, 6, 3.25 if m % 2 else 1.4, (1.0, 1.0, 0.8),
                   hexcol('b98b5a'), 'wood', collision=False)
    counter(r, 10, -4, 4)
    JOBS['courier'] = {'duty': r.point(10, -6), 'pickup': r.point(-6, -16, facing=180)}

    # Car dealer: a glass showroom on the industry street
    r = rp_building('Fjordvik Bil', 560, 185, 32, 18, 0, 'office', 'ffffff', '2a2c30', upper=0, door=6,
                    floor_colour='f4f4f2')
    for k in range(2):
        r.part('Podium', -7 + k * 14, 1, 0.25, (7, 7, 0.3), hexcol('d8d8d4'), 'smooth', shape='cylinder')
    counter(r, 12, 6, 4, colour='2a2c30')
    SITES['dealer'] = r.point(12, 4.5)
    SITES['dealer_delivery'] = r.point(-8, -16, facing=180)

    # Taxi office and rank by the harbour
    x0, y0, x1, y1 = inner_block(4, 0)
    r = rp_building('Fjordvik Taxi', (x0 + x1) / 2, y0 + 7, 16, 12, 0, 'apartment', 'f2c230', '2c2e30', upper=1)
    counter(r, 0, 2, 5)
    L.part('Taxi rank', ((x0 + x1) / 2, (y0 + y1) / 2 + 12, 0.0), (x1 - x0, y1 - y0 - 26, 0.22), hexcol('7a7c7e'),
           'concrete', parent=r.parent)
    RP_LOTS['taxi rank'] = ((x0 + x1) / 2, (y0 + y1) / 2 + 6, x1 - x0, y1 - y0, 0)
    JOBS['taxi'] = {'depot': r.point(0, 0)}

    # Public garage (take out your cars): a car park west of the harbour
    x0, y0, x1, y1 = inner_block(0, 0)
    g = L.group('Fjordvik parkering', L.group('RP buildings'))
    L.part('Car park', ((x0 + x1) / 2, (y0 + y1) / 2, 0.0), (x1 - x0, y1 - y0, 0.22), hexcol('6f7072'), 'concrete',
           parent=g)
    for row in range(3):
        for k in range(14):
            L.part('Parking line', (x0 + 6 + k * 7, y0 + 18 + row * 28, 0.23), (0.15, 6, 0.02), hexcol('f2f2f2'),
                   'smooth', parent=g, collision=False)
    L.part('Booth', (x0 + 6, y0 + 4, 0.0), (3, 3, 2.8), hexcol('f2c230'), 'apartment', parent=g)
    RP_LOTS['garage'] = ((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, 0)
    SITES['garage'] = (x0 + 9.5, y0 + 4, 0.3, 90.0)
    SITES['garage_spawn'] = (x0 + 20, y0 + 18, 0.3, 0.0)

    # Fuel station on the ring road in the west
    g = L.group('Fjordvik Bensin', L.group('RP buildings'))
    gx, gy = -600, -250
    L.part('Forecourt', (gx, gy, 0.0), (36, 30, 0.22), hexcol('8a8a86'), 'concrete', parent=g)
    L.part('Canopy', (gx, gy - 2, 5.0), (20, 12, 0.6), hexcol('f4f4f4'), 'smooth', parent=g)
    L.part('Canopy band', (gx, gy - 2, 5.0), (20.3, 12.3, 0.35), hexcol('e8b21c'), 'smooth', parent=g, collision=False)
    for dx in (-8, 8):
        for dy in (-6, 2):
            L.part('Pillar', (gx + dx, gy + dy, 0.0), (0.45, 0.45, 5.0), hexcol('d0d0d0'), 'metal', parent=g)
    for dx in (-4, 4):
        prop('fuel_pump', gx + dx, gy - 2, 0)
    r = rp_building('Fjordvik Bensin kiosk', gx, gy + 11, 14, 8, 180, 'apartment_shops', 'f4f4f4', 'e8b21c', upper=0)
    counter(r, 3, 1.5, 3)
    shelf(r, -3, 1.0, 4)
    RP_LOTS['fuel'] = (gx, gy, 36, 34, 0)
    SITES['shop_gas'] = r.point(3, 0)

    # Spawn points: round the town square, on the quay and by the hospital
    SITES['spawns'] = []
    for cx, cy, radius in ((0, -140, 20), (0, -452, 4), (545, -178, 5)):
        for k in range(8):
            a = k * math.pi / 4
            SITES['spawns'].append((cx + radius * math.sin(a), cy + radius * math.cos(a), 0.4,
                                    math.degrees(a)))
    SITES['atms'] = [(-108, -207, 0.4, 0.0), (0, -88, 0.4, 0.0), (130, -333, 0.4, 0.0),
                     (452, -150, 0.4, 90.0), (300, 180, 0.4, 0.0), (-560, -240, 0.4, 90.0)]
    for x, y, _, h in SITES['atms']:
        L.part('ATM', (x, y, 0.2), (0.8, 0.6, 1.8), hexcol('1f6b45'), 'metal', turn=-h, parent=L.group('RP buildings'))


# --- RP places in Lua -----------------------------------------------------------

RP_DIR = os.path.join(ROOT, 'server-data', 'resources', '[sare-rp]')
JOB_BEGIN = '-- BEGIN sare-rp-fjordvik: GENERATED by tools/studio/fjordvik/make_fjordvik.py'
JOB_END = '-- END sare-rp-fjordvik'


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


def write_rp():
    def save(path, lines):
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
        print('wrote', os.path.relpath(path, ROOT))

    head = ['-- GENERATED by tools/studio/fjordvik/make_fjordvik.py. San Andreas world coordinates',
            '-- of the SARE RP Fjordvik content pack (pack metres x, y become 2500 + x, -1670 + y).',
            '-- Moved something in Studio? Edit the numbers here, or the script, and run it again.']
    core = {k: v for k, v in SITES.items() if k != 'spawns'}
    save(os.path.join(RP_DIR, 'sare_rp_core', 'shared', 'locations-fjordvik.lua'),
         head + ['RPMaps = RPMaps or {}', "RPMaps['sare-rp-fjordvik'] = {"]
         + lua_table({'spawns': SITES['spawns'], **core}, 1, False) + ['}'])
    spawns = head[:1] + ['-- New characters start on the town square, the quay and by the hospital.',
                         "if GetConvar('content_pack', 'sare-rp-town') ~= 'sare-rp-fjordvik' then return end"]
    spawns += ["spawnpoint 'fjordvik_spawn%d' %s" % (i + 1, lua_point(p, False)) for i, p in enumerate(SITES['spawns'])]
    save(os.path.join(RP_DIR, 'sare-rp-map', 'fjordvik.lua'), spawns)
    for job, places in JOBS.items():
        path = os.path.join(RP_DIR, f'sare_job_{job}', 'config.lua')
        with open(path, encoding='utf-8') as f:
            text = f.read()
        block = [JOB_BEGIN, "Config.MapLocations['sare-rp-fjordvik'] = {"] + lua_table(places, 1, True) + ['}', JOB_END]
        start, end = text.find('-- BEGIN sare-rp-fjordvik'), text.find(JOB_END)
        if start < 0 or end < 0:
            raise SystemExit(f'{path}: add the {JOB_END} markers first')
        text = text[:start] + '\n'.join(block) + text[end + len(JOB_END):]
        with open(path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        print('wrote', os.path.relpath(path, ROOT))


# --- Props (Meshy, through props.json) ----------------------------------------

PROPS = []          # (name, x, y, z, heading radians, scale)


def prop(name, x, y, heading_deg, scale=1.0):
    PROPS.append((name, x, y, height(x, y) + (0.2 if flat(x, y) else 0.0), math.radians(heading_deg), scale))


def tree(name, x, y):
    if y < shore_y(x) + 2:
        return
    prop(name, x, y, rng.uniform(0, 360), rng.uniform(0.85, 1.2))


def street_lamps_round(x0, y0, x1, y1):
    for x in range(int(x0) + 8, int(x1) - 4, 30):
        prop('lamp_classic', x, y0 + 1.2, 90)
        prop('lamp_classic', x + 15, y1 - 1.2, 270)
    for y in range(int(y0) + 22, int(y1) - 4, 30):
        prop('lamp_classic', x0 + 1.2, y, 0)
        prop('lamp_classic', x1 - 1.2, y + 15, 180)


def ring_lamps():
    pts, width = ROADS[0]
    for k in range(len(pts) - 1):
        a, b = pts[k], pts[k + 1]
        seg = math.hypot(b[0] - a[0], b[1] - a[1])
        heading = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        for s in range(0, int(seg), 45):
            t = s / seg
            nx, ny = rot(0, width / 2 + 1.5, heading)
            prop('lamp_modern', a[0] + (b[0] - a[0]) * t + nx, a[1] + (b[1] - a[1]) * t + ny, heading - 90)


def write_props(out):
    sys.path.insert(0, os.path.join(ROOT, 'tools', 'blender', 'props'))
    import library as P                   # Blender: exports the prop levels
    lib = P.Library()
    for name, x, y, z, h, s in PROPS:
        lib.place(None, name, x, y, z, h, s)
    return lib.export(out)


# --- Pack ---------------------------------------------------------------------

SPAWN = (0.0, -150.0, 0.3)


def write_manifest(props_file):
    town = os.path.join(ROOT, 'content', 'sare-rp-town')
    with open(os.path.join(town, 'content.json'), encoding='utf-8') as f:
        town_manifest = json.load(f)
    shutil.copy(os.path.join(town, town_manifest['characters']), OUT)
    shutil.copytree(os.path.join(town, 'vehicles'), os.path.join(OUT, 'vehicles'), dirs_exist_ok=True)
    manifest = {
        'id': PACK_ID,
        'name': 'SARE RP Fjordvik',
        'version': '0.1.0',
        'license': 'CC0-1.0',
        'author': 'SARE contributors',
        'description': 'A Norwegian harbour town for roleplay with about 20 players: downtown shops, '
                       'offices, a hospital, industry, wooden houses on the hills and a fjord. '
                       'Made in SARE Studio; open it in Studio to change anything.',
        'world': {'layout': 'layout.json', 'spawn': list(SPAWN)},
        'characters': os.path.basename(town_manifest['characters']),
        'vehicles': town_manifest['vehicles'],
    }
    if props_file:
        manifest['world']['props'] = props_file
    with open(os.path.join(OUT, 'content.json'), 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    build_terrain()
    build_streets()
    build_rp()
    build_downtown()
    build_east()
    build_industry()
    build_landmarks()
    build_houses()
    build_harbour()
    ring_lamps()
    # courier parcels go to five houses round town (in front of the door)
    picks = random.Random(3).sample(HOUSES, 5)
    JOBS['courier']['dropoffs'] = []
    for x, y, d, turn in picks:
        fx, fy = rot(0, -(d / 2 + 2.5), turn)
        JOBS['courier']['dropoffs'].append((x + fx, y + fy, height(x + fx, y + fy) + 0.3,
                                            round(math.degrees(math.atan2(-fx, -fy)) % 360, 1)))
    L.write(os.path.join(OUT, 'layout.json'), {'hour': 14, 'weather': 'clear'})
    props_file = None if '--no-props' in sys.argv else write_props(OUT)
    if '--no-rp' not in sys.argv:
        write_rp()
    write_manifest(props_file)
    print(f'{PACK_ID}: {len(L.nodes)} Studio objects, {len(BUILDINGS)} buildings, {len(PROPS)} props')


if __name__ == '__main__':
    main()
