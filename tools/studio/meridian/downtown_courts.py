"""What stands in the courts and alleys behind Downtown's street walls: parking,
loading bays, a hoop, a taco truck, gardens, sheds and corners to meet in.

`furnish` finds room by itself: every piece knows its size, whether it wants a
wall behind it, and keeps a way free around it. Pieces are drawn in their own
axes (u across, v deep, the front at -v) through a `Spot`.
"""
import math
import random

import numpy as np
import shapely
import shapely.affinity
from shapely.geometry import Point, box

import downtown as dt
import plan
from kit import COL, NOCOL, Mesh

CARS = ['sedan_white', 'sedan_silver', 'sedan_black', 'hatchback_white', 'hatchback_grey', 'suv_black', 'suv_sand', 'pickup_white', 'van_white',
        'hatchback_red', 'coupe_grey', 'lowrider_teal', 'pickup_grey', 'sedan_navy']
RUST, IRON, TIMBER = '#8a5a40', '#4c5254', '#a07a50'


class Spot:
    """A place in a court with its own axes and a mesh to draw in."""

    def __init__(self, world, mesh, x, y, turn):
        self.world, self.m, self.x, self.y, self.turn = world, mesh, x, y, turn
        a = math.radians(turn)
        self.c, self.s = math.cos(a), math.sin(a)

    def xy(self, u, v):
        return self.x + u * self.c - v * self.s, self.y + u * self.s + v * self.c

    def at(self, u, v, up=0.0):
        x, y = self.xy(u, v)
        return x, y, dt.ground(x, y) + 0.04 + up

    def box(self, u, v, up, size, colour, mat='plain', turn=0.0, role=NOCOL, faces='nsewt', grade=None, sink=0.0):
        """sink: how far the box reaches below its foot, on sloping ground."""
        x, y, z = self.at(u, v, up - sink)
        self.m.box(mat, (x, y, z), (*size[:2], size[2] + sink), self.turn + turn, colour, role, faces=faces, grade=grade)

    def solid(self, u, v, w, d, h):
        self.box(u, v, 0, (w, d, h), '#ffffff', role=COL, sink=0.3)

    def patch(self, u0, v0, u1, v1, colour, mat='plain', up=0.03, cell=None):
        """Paint or paving that follows the ground."""
        shape = shapely.geometry.Polygon([self.xy(u0, v0), self.xy(u1, v0), self.xy(u1, v1), self.xy(u0, v1)])
        self.m.poly(mat, shape, lambda x, y: plan.height(x, y) + dt.PAVE + 0.04 + up, colour, NOCOL, cell=cell)

    def face(self, u0, v0, u1, v1):
        return dt.Face(self.m, self.xy(u0, v0), self.xy(u1, v1))

    def prop(self, name, u, v, turn=0.0, scale=1.0, up=0.0):
        x, y, z = self.at(u, v, up)
        self.world.prop(name, x, y, z, self.turn + turn, scale)

    def crate(self, u, v, size, up=0.0, turn=0.0):
        """A timber crate with the crate picture on its sides."""
        r = size / 2
        a = math.radians(turn)
        ring = [(u + p * math.cos(a) - q * math.sin(a), v + p * math.sin(a) + q * math.cos(a)) for p, q in ((-r, -r), (r, -r), (r, r), (-r, r))]
        z = self.at(u, v, up)[2]
        for p, q in zip(ring, ring[1:] + ring[:1]):
            self.m.wall(dt.DOOR, self.xy(*p), self.xy(*q), z, z + size, dt.cell(512, 768, 128, 128), '#ffffff', NOCOL)
        self.m.quad(dt.DOOR, *[(*self.xy(*p), z + size) for p in ring], dt.cell(512, 768, 128, 128), '#e8e0d0', NOCOL)


# --- The pieces: (spot, width, depth, random) ----------------------------------------

def parking(s, w, d, r):
    """Bays along the back, their aisle in front."""
    s.patch(-w / 2, -d / 2, w / 2, d / 2, '#c4c2c4', dt.ROOF, 0.03, 5)
    n = int((w - 0.3) / 2.75)
    x0, v1, v0 = -n * 2.75 / 2, d / 2 - 0.3, d / 2 - 5.4
    for k in range(n + 1):
        u = x0 + k * 2.75
        s.patch(u - 0.06, v0, u + 0.06, v1, '#ece7d6', up=0.055)
    for k in range(n):
        u = x0 + (k + 0.5) * 2.75
        s.box(u, v1 - 0.45, 0, (1.7, 0.2, 0.16), '#cfc6b4', dt.CONCRETE)
        if r.random() < 0.55:
            s.prop(r.choice(CARS), u + r.uniform(-0.1, 0.1), (v0 + v1) / 2 + r.uniform(-0.3, 0.1), r.choice((0, 0, 180)) + r.uniform(-2, 2), up=0.03)


def hoop(s, w, d, r):
    """Half a basketball court with a hoop, and boxes to sit on."""
    s.patch(-w / 2, -d / 2, w / 2, d / 2, '#6f9a92', up=0.03, cell=6)
    s.patch(-2.4, d / 2 - 6.6, 2.4, d / 2 - 0.8, '#c98a68', up=0.055)
    white = '#e4dfd0'
    for a in ((-w / 2 + .5, -d / 2 + .5, w / 2 - .5, -d / 2 + .68), (-w / 2 + .5, -d / 2 + .5, -w / 2 + .68, d / 2 - .7),
              (w / 2 - .68, -d / 2 + .5, w / 2 - .5, d / 2 - .7), (-w / 2 + .5, d / 2 - .88, w / 2 - .5, d / 2 - .7),
              (-2.45, d / 2 - 6.65, 2.45, d / 2 - 6.47)):
        s.patch(*a, white, up=0.08)
    x, y = s.xy(0, d / 2 - 2.0)
    arc = Point(x, y).buffer(6.0, quad_segs=6).difference(Point(x, y).buffer(5.82, quad_segs=6))
    front = shapely.geometry.Polygon([s.xy(-7, d / 2 - 2.0), s.xy(7, d / 2 - 2.0), s.xy(7, -d / 2 + 0.6), s.xy(-7, -d / 2 + 0.6)])
    s.m.poly('plain', arc.intersection(front), lambda px, py: plan.height(px, py) + dt.PAVE + 0.12, white, NOCOL)
    s.box(0, d / 2 - 0.4, 0, (0.18, 0.18, 3.5), IRON, faces='nsew')
    s.box(0, d / 2 - 0.9, 3.2, (0.12, 1.2, 0.12), IRON)
    s.box(0, d / 2 - 1.5, 2.85, (1.8, 0.06, 1.1), '#f4f1e8', faces='nsewtb')
    s.box(0, d / 2 - 1.55, 3.0, (0.6, 0.02, 0.45), '#c8502f', faces='s')
    c = s.at(0, d / 2 - 1.78, 3.05)
    a = np.linspace(0, math.tau, 9)
    s.m.tube('plain', [(c[0] + 0.23 * math.cos(t), c[1] + 0.23 * math.sin(t), c[2]) for t in a], 0.02, 4, '#e0602e', caps=False)
    s.solid(0, d / 2 - 0.4, 0.2, 0.2, 3.5)
    for k in range(3):
        s.box(-w / 2 - 0.4, -d / 2 + 2 + k * 2.2, 0, (0.5, 1.6, 0.42), ('#d9a13a', '#b5442f', '#3f7f78')[k], role='solid')


def loading(s, w, d, r):
    """A container on the ground, pallets with goods and a hatched bay."""
    s.patch(-w / 2, -d / 2, w / 2, d / 2, '#cfccc8', dt.ROOF, 0.03, 5)
    for k in range(6):
        v = -d / 2 + 0.7 + k * 1.1
        s.patch(-w / 2 + 0.3, v, 0.2, v + 0.16, '#e6b63c', up=0.055)
    colour = r.choice(('#3f6f8f', '#b5553a', '#4f7d63', '#c9973a'))
    u, v = w / 2 - 1.5, 0.3
    z = s.at(u, v)[2]
    ring = [(u - 1.22, v - 3.0), (u + 1.22, v - 3.0), (u + 1.22, v + 3.0), (u - 1.22, v + 3.0)]
    for k, (p, q) in enumerate(zip(ring, ring[1:] + ring[:1])):
        n = 1 if k % 2 == 0 else 3
        for j in range(n):
            a = [p[i] + (q[i] - p[i]) * j / n for i in (0, 1)]
            b = [p[i] + (q[i] - p[i]) * (j + 1) / n for i in (0, 1)]
            s.m.wall(dt.DOOR, s.xy(*a), s.xy(*b), z - 0.2, z + 2.6, dt.cell(*dt.DOORS['corrugated']), colour, NOCOL, (0.7, 1.05))
    s.m.quad('plain', *[(*s.xy(*p), z + 2.6) for p in ring], None, dt.tone(colour, 0.9), NOCOL)
    s.solid(u, v, 2.44, 6.0, 2.6)
    for k in range(3):
        a, b = -w / 2 + 1.2 + k * 1.7, d / 2 - 1.0
        s.box(a, b, 0, (1.2, 1.0, 0.14), TIMBER)
        size = r.uniform(0.7, 0.95)
        s.crate(a, b, size, 0.14, r.uniform(-8, 8))
        if k != 1:
            s.crate(a + 0.05, b, size * 0.7, 0.14 + size, r.uniform(-20, 20))
        s.solid(a, b, 1.2, 1.0, 1.0)


def garden(s, w, d, r):
    """Raised beds, trees, benches and lights on strings."""
    s.patch(-w / 2, -d / 2, w / 2, d / 2, '#c9a184', dt.STONE, 0.03, 5)
    trees = r.choice((('olive_tree', 1.0), ('fig_tree', 0.62), ('jacaranda_tree', 0.62)))
    for u in (-w / 2 + 1.5, w / 2 - 1.5):
        s.box(u, 0, 0, (2.2, d - 2.4, 0.5), '#d8c7a8', dt.STONE, role='solid', sink=0.3, grade=(0.7, 1))
        s.box(u, 0, 0.5, (1.8, d - 2.8, 0.05), '#5a4632', faces='t')
        for v in np.arange(-d / 2 + 2.2, d / 2 - 1.8, 1.4):
            s.prop(r.choice(('bush', 'agave', 'flowers_red', 'bush')), u + r.uniform(-0.3, 0.3), v, r.uniform(0, 360), r.uniform(0.7, 0.95), 0.45)
        s.prop(trees[0], u, r.uniform(-1, 1), r.uniform(0, 360), trees[1], 0.4)
        x, y, z = s.at(u - math.copysign(1.75, u), 0)
        dt.bench(s.m, x, y, z, s.turn + 90)
    dt.cafe_table(s.m, *s.at(0, -d * 0.22), '#2f7f7a', r)
    dt.cafe_table(s.m, *s.at(0, d * 0.22), '#d9583b', r)
    string_lights(s, [(-w / 2 + 0.3, -d / 2 + 0.3), (w / 2 - 0.3, d / 2 - 0.3), (w / 2 - 0.3, -d / 2 + 0.3), (-w / 2 + 0.3, d / 2 - 0.3)])


def string_lights(s, posts, high=3.6):
    """Cables with bulbs from post to post."""
    for u, v in posts:
        s.box(u, v, 0, (0.1, 0.1, high), IRON, faces='nsew')
    for (u0, v0), (u1, v1) in zip(posts, posts[1:]):
        path = [s.at(u0 + (u1 - u0) * t, v0 + (v1 - v0) * t, high - 1.4 * t * (1 - t) * 2) for t in np.linspace(0, 1, 7)]
        s.m.tube('plain', path, 0.018, 3, '#2b2b2b', caps=False)
        for x, y, z in path[1:-1]:
            s.m.box('plain', (x, y, z - 0.16), (0.11, 0.11, 0.14), 45, '#ffeeb0', NOCOL, faces='nsewb')


def taco_truck(s, w, d, r):
    """A food truck with its hatch open, a queue rail and tables."""
    s.patch(-w / 2, -d / 2, w / 2, d / 2, '#a59a8c', 'pl_concrete', 0.03, 5)
    body, u, v = '#e8a13c', -0.4, d / 2 - 1.7
    s.box(u, v, 0.45, (6.0, 2.2, 2.35), body, faces='nsewtb', grade=(0.8, 1.05))
    s.box(u, v, 0.45, (6.04, 2.24, 0.55), '#f4e9d0', faces='nsew', grade=(0.7, 1))
    s.box(u + 3.6, v, 0.45, (1.25, 2.1, 1.0), body, faces='nsewt', grade=(0.8, 1.05))
    s.box(u + 3.35, v, 1.45, (0.75, 2.0, 0.95), '#5f7680', faces='nsewt')
    for a in (-1.9, 3.2):
        for b in (-1.02, 1.02):
            x, y, z = s.at(u + a, v + b, 0.42)
            t = (-s.s * 0.14, s.c * 0.14)
            s.m.tube('plain', [(x - t[0], y - t[1], z), (x + t[0], y + t[1], z)], 0.42, 9, '#26282a')
    F = s.face(u - 3.0, v - 1.1, u + 3.0, v - 1.1)
    z = s.at(u, v)[2]
    F.rect(dt.SHOP, 1.5, 4.9, z + 1.25, z + 2.35, 0.03, dt.cell(*(q for q in (2 * 256, 2 * 256 + 10, 256, 130))))
    F.box('plain', 1.4, 5.0, z + 1.12, z + 1.20, 0, 0.45, '#f4efe2', 'fudlr')
    F.m.quad('plain', F.at(1.4, z + 2.65, 1.3), F.at(5.0, z + 2.65, 1.3), F.at(5.0, z + 2.42, 0.02), F.at(1.4, z + 2.42, 0.02), None, '#c8502f', NOCOL)
    F.m.quad('plain', F.at(1.4, z + 2.40, 0.02), F.at(5.0, z + 2.40, 0.02), F.at(5.0, z + 2.63, 1.3), F.at(1.4, z + 2.63, 1.3), None, '#a8452c', NOCOL)
    F.box('plain', 0.5, 5.5, z + 2.80, z + 3.48, -0.2, -0.08, '#d9562f', 'fudlr')
    F.rect(dt.SIGN, 0.55, 5.45, z + 2.84, z + 3.45, -0.05, dt.sign_uv(3))
    s.solid(u + 0.6, v, 7.3, 2.2, 2.8)
    for k, a in enumerate((-2.6, 0.4, 3.0)):
        dt.cafe_table(s.m, *s.at(a, -d / 2 + 1.7), ('#d9583b', '#e0a83a', '#2f7f7a')[k], r)
    string_lights(s, [(-w / 2 + 0.3, -d / 2 + 0.3), (w / 2 - 0.3, -d / 2 + 0.3), (w / 2 - 0.3, d / 2 - 0.3)])


def shed(s, w, d, r):
    """A tin workshop with its door up and a bench inside."""
    tin = dt.cell(*dt.DOORS['corrugated'])
    z = s.at(0, 0)[2]
    x0, x1, y0, y1, h = -w / 2 + 0.4, w / 2 - 0.4, -d / 2 + 1.0, d / 2 - 0.2, 2.9
    colour = r.choice(('#b7c0bc', '#a9bcae', '#c9a884'))
    for a, b, n in (((x1, y0), (x1, y1), 2), ((x1, y1), (x0, y1), 3), ((x0, y1), (x0, y0), 2)):
        for flip in (0, 1):
            for j in range(n):
                p = [a[i] + (b[i] - a[i]) * j / n for i in (0, 1)]
                q = [a[i] + (b[i] - a[i]) * (j + 1) / n for i in (0, 1)]
                if flip:
                    p, q = q, p
                s.m.wall(dt.DOOR, s.xy(*p), s.xy(*q), z - 0.2, z + h, tin, dt.tone(colour, 0.7 if flip else 1), NOCOL, (0.7, 1))
        c = [(a[i] + b[i]) / 2 for i in (0, 1)]
        s.solid(*c, abs(a[0] - b[0]) + 0.12, abs(a[1] - b[1]) + 0.12, h)
    s.box((x0 + x1) / 2, (y0 + y1) / 2 - 0.2, h, (x1 - x0 + 0.5, y1 - y0 + 0.9, 0.12), '#8d9692', faces='nsewtb')
    F = s.face(x0, y0, x1, y0)
    F.rect(dt.DOOR, 0, F.length, z + h - 0.6, z + h, 0.02, dt.cell(*dt.DOORS['shutter']))
    s.box(0, y1 - 0.5, 0, (x1 - x0 - 1.0, 0.7, 0.85), TIMBER, role='solid', grade=(0.6, 1))
    for k in range(5):
        s.box(x0 + 1.0 + k * (x1 - x0 - 2) / 4, y1 - 0.5, 0.85, (0.3, 0.25, r.uniform(0.15, 0.45)), r.choice(('#b5442f', '#d9a13a', '#4a5458', '#3f7f78')))
    drum(s, x0 + 0.6, y0 - 0.5, '#3f6f8f')
    drum(s, x0 + 1.3, y0 - 0.4, RUST)


def drum(s, u, v, colour):
    x, y, z = s.at(u, v)
    s.m.tube('plain', [(x, y, z), (x, y, z + 0.88)], 0.29, 8, colour)
    s.solid(u, v, 0.5, 0.5, 0.88)


def hangout(s, w, d, r):
    """An old sofa, drums and a table of pallets: where people meet unseen."""
    s.patch(-1.9, -1.4, 1.9, 1.3, '#8c4a3c', up=0.03)
    for a, b, size, up in ((0, d / 2 - 0.7, (2.2, 0.9, 0.42), 0.05), (0, d / 2 - 0.35, (2.2, 0.25, 0.5), 0.42),
                           (-1.05, d / 2 - 0.7, (0.24, 0.9, 0.65), 0.05), (1.05, d / 2 - 0.7, (0.24, 0.9, 0.65), 0.05)):
        s.box(a, b, up, size, '#7d6a4a', grade=(0.7, 1.05))
    s.solid(0, d / 2 - 0.65, 2.3, 0.9, 0.5)
    for k in range(3):
        s.box(0, -0.2, 0.14 * k, (1.2, 0.9, 0.11), TIMBER, turn=r.uniform(-4, 4))
    s.solid(0, -0.2, 1.2, 0.9, 0.42)
    for side in (-1, 1):
        s.box(side * 1.7, -0.4, 0, (0.5, 0.5, 0.45), ('#3f6f8f', '#c9973a')[side > 0], turn=20 * side)
    drum(s, -w / 2 + 0.6, d / 2 - 0.6, RUST)
    drum(s, w / 2 - 0.7, d / 2 - 0.5, '#4f7d63')
    s.crate(w / 2 - 0.8, -d / 2 + 0.9, 0.8, turn=12)
    s.crate(w / 2 - 0.75, -d / 2 + 0.9, 0.55, 0.8, 40)


def bins(s, w, d, r):
    """Skips and sacks against a wall."""
    for k, u in enumerate((-1.3, 1.1)):
        s.prop('dumpster', u, d / 2 - 0.9, r.uniform(-5, 5))
    for k in range(5):
        u, v, e = r.uniform(-w / 2 + 0.3, w / 2 - 0.3), r.uniform(-d / 2 + 0.3, -0.2), r.uniform(0.35, 0.6)
        s.box(u, v, 0, (e, e, e * 0.8), r.choice(('#2b2d30', '#2f3a34', '#b59468')), turn=r.uniform(0, 90), grade=(0.7, 1.1))


def plant_room(s, w, d, r):
    """A humming transformer behind mesh."""
    F = [s.face(-w / 2, -d / 2, w / 2, -d / 2), s.face(w / 2, -d / 2, w / 2, d / 2), s.face(-w / 2, d / 2, -w / 2, -d / 2)]
    for f in F:
        g = f.ground(f.length / 2)
        f.both(dt.CUT, 0, f.length, g, g + 2.2, 0, dt.cut_uv('chain', f.length, 16.0))
        x, y = f.xy(f.length / 2)
        s.m.box('plain', (x, y, g), (f.length, 0.1, 2.2), f.turn, role=COL)
    s.box(-0.5, 0.2, 0, (1.6, 1.4, 1.7), '#6f8472', grade=(0.7, 1), sink=0.2)
    x, y, z = s.at(1.0, 0.2)
    dt.ac_unit(s.m, x, y, z, 1.0, 1.0, 1.2, s.turn)
    s.box(-0.5, -0.52, 0.8, (0.5, 0.04, 0.4), '#f0c43c', faces='s')


def bikes(s, w, d, r):
    """Hoops with bicycles, and a bench."""
    for k in range(4):
        u = -w / 2 + 0.8 + k * 0.95
        c = r.choice(('#c8502f', '#3f7f78', '#e0b03c', '#4a5f80'))
        x = [s.at(u, v, up) for v, up in ((-0.5, 0.33), (-0.15, 0.75), (0.35, 0.78), (0.5, 0.33))]
        s.m.tube('plain', x, 0.03, 3, c, caps=False)
        for v in (-0.52, 0.52):
            q = s.at(u, v, 0.33)
            a = np.linspace(0, math.tau, 9)
            s.m.tube('plain', [(q[0] - s.s * 0.31 * math.cos(t), q[1] + s.c * 0.31 * math.cos(t), q[2] + 0.31 * math.sin(t)) for t in a], 0.025, 3, '#2a2c2e', caps=False)
        s.box(u, 0.2, 0.86, (0.12, 0.24, 0.06), '#2a2c2e')
        s.box(u, -0.42, 0.95, (0.5, 0.05, 0.05), '#2a2c2e')


def tree_seat(s, w, d, r):
    """A tree in a square bed with a bench, for narrow strips."""
    s.box(0, 0, 0, (min(w, 2.4), 2.0, 0.45), '#d8c7a8', dt.STONE, role='solid', sink=0.4, grade=(0.7, 1))
    s.box(0, 0, 0.45, (min(w, 2.4) - 0.4, 1.6, 0.05), '#5a4632', faces='t')
    s.prop(r.choice(('olive_tree', 'olive_tree', 'fan_palm')), 0, 0, r.uniform(0, 360), 0.9, 0.35)
    for k in range(3):
        s.prop(('bush', 'flowers_red', 'agave')[k], -0.7 + 0.7 * k, r.uniform(-0.3, 0.3), r.uniform(0, 360), 0.6, 0.45)


# name -> (maker, width, depth, stands with its back to a wall)
PIECES = {
    'parking8': (parking, 22.4, 11.0, True), 'parking5': (parking, 14.2, 11.0, True), 'parking3': (parking, 8.6, 10.6, True),
    'hoop': (hoop, 14.0, 13.0, False), 'loading': (loading, 8.5, 8.0, True), 'garden': (garden, 12.0, 10.0, False),
    'tacos': (taco_truck, 9.4, 8.0, False), 'shed': (shed, 6.6, 5.2, True), 'hangout': (hangout, 5.4, 3.8, True),
    'bins': (bins, 5.0, 2.8, True), 'power': (plant_room, 4.4, 3.2, True), 'bikes': (bikes, 4.6, 1.8, True), 'tree': (tree_seat, 2.4, 2.4, False),
}
SMALL = ['bins', 'hangout', 'bikes', 'power', 'bins', 'shed', 'tree', 'tree', 'bins', 'parking3', 'tree']
THEMES = [['tacos', 'parking8', 'garden', 'loading', 'parking5'], ['hoop', 'parking8', 'loading', 'parking3', 'garden'],
          ['garden', 'parking8', 'parking5', 'hoop', 'loading'], ['loading', 'parking8', 'tacos', 'loading', 'parking3', 'garden']]


def spots(free, w, d, r):
    """Every place on a one metre grid where a w x d piece fits: (x, y, turn)."""
    x0, y0, x1, y1 = free.bounds
    gx, gy = np.meshgrid(np.arange(x0 + 0.5, x1), np.arange(y0 + 0.5, y1))
    gx, gy = gx.ravel(), gy.ravel()
    out = []
    for turn, a, b in ((0, w, d), (90, d, w), (180, w, d), (270, d, w)):
        fits = shapely.contains(free, shapely.box(gx - a / 2, gy - b / 2, gx + a / 2, gy + b / 2))
        out += [(x, y, turn) for x, y in zip(gx[fits], gy[fits])]
    r.shuffle(out)
    return out


def keep_out():
    """In front of the named places people walk, climb and drive in."""
    out = []
    for key in plan.RP_LOTS:
        x, y, w, d, turn = plan.LOTS[key]
        front = box(-w / 2, -d / 2 - 20, w / 2, -d / 2)
        out.append(shapely.affinity.translate(shapely.affinity.rotate(front, turn, origin=(0, 0)), x, y))
    return shapely.union_all(out)


def furnish(world, mesh, free, walls, theme, r):
    """Fill one court. free: open ground; walls: the houses round it."""
    room = free.difference(keep_out()).buffer(-0.35)
    made = 0
    for name in [*theme, *SMALL]:
        make, w, d, back = PIECES[name]
        if room.is_empty:
            break
        shapely.prepare(room)
        found = spots(room, w, d, r)
        if not found:
            continue

        def score(p):
            a = math.radians(p[2])
            rear = Point(p[0] - math.sin(a) * d / 2, p[1] + math.cos(a) * d / 2)
            near = walls.distance(rear)
            return near if back else -walls.distance(Point(p[0], p[1]))
        x, y, turn = min(found[:160], key=score)
        if back and score((x, y, turn)) > 2.5:
            continue
        make(Spot(world, mesh, x, y, turn), w, d, r)
        size = (w, d) if turn % 180 == 0 else (d, w)
        # room to walk between things; big pieces keep a car's width
        gap = 3.2 if w > 8 else 1.5
        room = room.difference(box(x - size[0] / 2 - gap, y - size[1] / 2 - gap, x + size[0] / 2 + gap, y + size[1] / 2 + gap))
        made += 1
    return made
