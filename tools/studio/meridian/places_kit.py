"""Walls with real doorways, rooms and furniture for the named places.

A place is built in its lot's own axes: x across, y deep, the front at -y, z = 0
on the block (0.15 above the road). Furniture faces -y and stands on z = 0.
Colours at corners, ceilings and wall feet are darkened here, because the
engine has one flat sky light indoors.
"""
import functools
import json
import os
import shutil
import struct

from shapely.affinity import rotate, translate
from shapely.geometry import Point

import kit
import plan
from kit import *
from places_tex import GOODS, SIGNS

YARD, FLOOR = 0.05, 0.13        # paving and indoor floors above the block
MARK = 0.045                    # painted lines above the paving
CREAM, WHITE, DARK, STEEL = '#efe7d6', '#f5f2ea', '#2b3036', '#9aa3aa'
WOOD, OAK = '#7f634c', '#bfa078'
PLASTER = ('pl_stucco', CREAM)


def calm(m, keep=0.74):
    """Pull the vertex colours towards grey: the engine shows them stronger."""
    for (role, _), chunks in m.parts.items():
        if role != COL:
            for n, (p, uv, c) in enumerate(chunks):
                grey = c[:, :3] @ (0.30, 0.59, 0.11)
                chunks[n] = (p, uv, np.column_stack([grey[:, None] + (c[:, :3] - grey[:, None]) * keep, c[:, 3]]))
    return m


# --- Faces with shaded corners ----------------------------------------------------

def face(m, mat, points, uv, k, colour='#ffffff', role=SOLID):
    """A quad (counter-clockwise) with its own uv and brightness at each corner."""
    i = [0, 1, 2, 0, 2, 3]
    c = np.r_[rgb(colour), 1.0] if isinstance(colour, str) else np.asarray(colour, float)
    c = np.tile(c, (6, 1))
    c[:, :3] *= np.asarray(k, float)[i][:, None]
    return m.tris(mat, np.asarray(points, float)[i], np.asarray(uv, float)[i], c, role)


def picture(m, atlas, name, a, b, z0, z1, part=(0, 0, 1, 1), role=NOCOL, k=1.0):
    """A cell of an atlas on an upright face from a to b (seen a on the left)."""
    return m.wall(atlas.name, a, b, z0, z1, atlas.uv(name, part), role=role, grade=(k, k))


class Line:
    """A wall's own axes: s along it from a to b, `inward` from its outer face."""

    def __init__(self, a, b):
        self.a = np.asarray(a, float)
        d = np.asarray(b, float) - self.a
        self.length = float(np.hypot(*d))
        self.u = d / self.length
        self.n = np.array([-self.u[1], self.u[0]])

    def at(self, s, inward, z):
        return (*(self.a + self.u * s + self.n * inward), z)

    @property
    def turn(self):
        return math.degrees(math.atan2(self.u[1], self.u[0]))


DADO = 1.12                     # height of the darker paint along inside walls


def _skin(m, line, inward, s0, s1, z0, z1, holes, finish, shade_s, shade_z, bands_s, bands_z):
    """One side of a wall as a grid of faces that leaves the holes open.
    finish: (material, colour) or (material, colour, colour below DADO)."""
    mat, colour, *low = finish
    if low:
        bands_z = (*bands_z, DADO)
    ss = sorted({s0, s1, *(s for s in bands_s if s0 < s < s1), *(v for h in holes for v in h[:2])})
    zz = sorted({z0, z1, *(z for z in bands_z if z0 < z < z1), *(v for h in holes for v in h[2:4])})
    ss = [s for s in ss if s0 - 1e-6 <= s <= s1 + 1e-6]
    zz = [z for z in zz if z0 - 1e-6 <= z <= z1 + 1e-6]
    sx, sy = MATERIALS[mat].size
    for a, b in zip(ss, ss[1:]):
        for c, d in zip(zz, zz[1:]):
            s, z = (a + b) / 2, (c + d) / 2
            if b - a < 1e-4 or d - c < 1e-4 or any(h[0] < s < h[1] and h[2] < z < h[3] for h in holes):
                continue
            corner = ((a, c), (b, c), (b, d), (a, d))
            face(m, mat, [line.at(p, inward, q) for p, q in corner], [(p / sx, -q / sy) for p, q in corner],
                 [shade_s(p) * shade_z(q) for p, q in corner], low[0] if low and d <= DADO + 1e-6 else colour)


def near(distance, depth, reach):
    """Brightness that falls by `depth` over the last `reach` metres."""
    return 1 - depth * max(0.0, 1 - distance / reach) ** 1.5


def wall(m, a, b, z0, z1, t=0.3, openings=(), out=PLASTER, inn=PLASTER, ceiling=None, frame=DARK, eave=0.3, foot=None):
    """A wall from a to b, its outer face on the right of that way (walk round a
    building counter-clockwise). openings: (from, to, bottom, top, kind) with
    bottom and top above z0's floor line, kinds:

    open    a plain passage           door / double   open door leaves
    window  clear glass, a sill       shop            large panes, thin bars
    blind   painted glass, for floors nobody walks on
    roller  a rolled-up gate above the opening

    inn=None makes only the outer skin. ceiling: height where the inside ends.
    foot: (material, colour, height) of a plinth on the outside."""
    line = Line(a, b)
    L = line.length
    top = ceiling if ceiling is not None else z1
    holes = [o[:4] for o in openings]
    base = max(z0, 0.0)
    _skin(m, line, 0, 0, L, z0, z1, holes, out, lambda s: 1.0,
          lambda z: near(max(0, z - base), 0.38, 1.1) * near(z1 - z, eave, 0.9), (), (base, base + 0.35, base + 1.1, z1 - 0.9))
    if inn:
        _skin(m, line, t, t, L - t, base, top, holes, inn, lambda s: near(min(s, L - s) - t, 0.30, 0.9),
              lambda z: near(z - base - FLOOR, 0.30, 0.7) * near(top - z, 0.32, 0.9),
              (t + 0.35, t + 0.9, L - t - 0.35, L - t - 0.9), (base + 0.5, top - 0.35, top - 0.9))
    if foot:
        mat, colour, high = foot
        spans, s = [], 0.0
        for o in sorted(o for o in openings if o[2] < base + high):
            spans.append((s, o[0]))
            s = o[1]
        for s0, s1 in spans + [(s, L)]:
            if s1 - s0 > 0.05:
                c = line.at((s0 + s1) / 2, -0.03, z0)
                m.box(mat, c, (s1 - s0, 0.1, base + high - z0), line.turn, colour, NOCOL, faces='nsewt', grade=(0.6, 0.95))
    for s0, s1, lo, hi, kind in openings:
        depth = 0.16 if inn is None else t
        rim = ((s0, lo, s0, hi), (s1, hi, s1, lo), (s0, hi, s1, hi), (s1, lo, s0, lo))
        for p, q, r, w in rim:
            m.quad(out[0], line.at(p, 0, q), line.at(p, depth, q), line.at(r, depth, w), line.at(r, 0, w),
                   colour=rgb(out[1]) * (0.62 if q == hi == w else 0.8))
        fill = {'window': _pane, 'shop': _pane, 'blind': _blind, 'door': _leaves, 'double': _leaves, 'roller': _roller}
        if kind in fill:
            fill[kind](m, line, s0, s1, lo, hi, kind, t, frame)
    return m


def _bar(m, line, s0, s1, z0, z1, inward, thick, colour):
    c = line.at((s0 + s1) / 2, inward, z0)
    m.box('plain', c, (s1 - s0, thick, z1 - z0), line.turn, colour, NOCOL)


def _pane(m, line, s0, s1, lo, hi, kind, t, frame):
    mid, w = t * 0.45, 0.05 if kind == 'shop' else 0.07
    tint = (0.50, 0.68, 0.74, 0.20 if kind == 'shop' else 0.26)
    m.quad('plain_glass', line.at(s0, mid, lo), line.at(s1, mid, lo), line.at(s1, mid, hi), line.at(s0, mid, hi), colour=tint)
    for a, b, c, d in ((s0, s1, lo, lo + w), (s0, s1, hi - w, hi), (s0, s0 + w, lo + w, hi - w), (s1 - w, s1, lo + w, hi - w)):
        _bar(m, line, a, b, c, d, mid, 0.09, frame)
    n = max(1, round((s1 - s0) / (2.4 if kind == 'shop' else 1.2)))
    for k in range(1, n):
        s = s0 + (s1 - s0) * k / n
        _bar(m, line, s - w / 2, s + w / 2, lo + w, hi - w, mid, 0.07, frame)
    if kind == 'window':
        _bar(m, line, s0 - 0.1, s1 + 0.1, lo - 0.1, lo, -0.03, 0.18, '#d9d1c0')


def _blind(m, line, s0, s1, lo, hi, kind, t, frame):
    n = max(1, round((s1 - s0) / 1.5))
    for k in range(n):
        a, b = s0 + (s1 - s0) * k / n, s0 + (s1 - s0) * (k + 1) / n
        r = (int(line.a[0] * 7 + line.a[1] * 3 + a * 11 + lo * 5) + k) % 11
        name = 'glass_lit' if r == 7 else f'glass{r % 4}'
        picture(m, GOODS, name, line.at(a, 0.16, 0)[:2], line.at(b, 0.16, 0)[:2], lo, hi)
    m.box('plain', line.at((s0 + s1) / 2, -0.04, lo - 0.1), (s1 - s0 + 0.16, 0.16, 0.1), line.turn, '#d9d1c0', NOCOL, faces='stb')


def _leaves(m, line, s0, s1, lo, hi, kind, t, frame):
    """A frame, and leaves standing open into the room, out of the way."""
    w = 0.05
    for a, b, c, d in ((s0, s0 + w, lo, hi), (s1 - w, s1, lo, hi), (s0, s1, hi - w, hi)):
        _bar(m, line, a, b, c, d, t / 2, t + 0.06, frame)
    size = min(1.0, (s1 - s0) / 2)
    for s in ((s0, s1) if kind == 'double' else (s0,)):
        side = 1 if s == s1 else -1
        c = line.at(s + side * 0.03, t + size / 2 + 0.03, lo + 0.03)
        if kind == 'double':                        # glass doors
            for d, w_, z0, z1 in ((0, 0.09, lo + 0.03, hi - 0.07), (size - 0.09, 0.09, lo + 0.03, hi - 0.07), (0, size, lo + 0.03, lo + 0.2),
                                  (0, size, hi - 0.16, hi - 0.07)):
                m.box('plain', line.at(s + side * 0.03, t + 0.03 + d + w_ / 2, z0), (w_, 0.05, z1 - z0), line.turn + 90, frame, NOCOL)
            p, q = line.at(s + side * 0.03, t + 0.12, 0), line.at(s + side * 0.03, t + size - 0.06, 0)
            m.wall('plain_glass', p[:2], q[:2], lo + 0.2, hi - 0.16, colour=(0.5, 0.68, 0.74, 0.22), role=NOCOL)
        else:
            m.box('pl_wood', c, (size, 0.05, hi - lo - 0.1), line.turn + 90, '#a08468', NOCOL)
        c = line.at(s - side * 0.03, t + size - 0.08, lo + 1.0)
        m.box('plain', c, (0.14, 0.05, 0.04), line.turn + 90, STEEL, NOCOL)


def _roller(m, line, s0, s1, lo, hi, kind, t, frame):
    m.box('plain', line.at((s0 + s1) / 2, t + 0.25, hi - 0.05), (s1 - s0 + 0.3, 0.5, 0.5), line.turn, STEEL, NOCOL)
    drop = 0.35
    picture(m, GOODS, 'shutter', line.at(s0, t * 0.6, 0)[:2], line.at(s1, t * 0.6, 0)[:2], hi - drop, hi, (0, 0, 1, 0.5))
    for s in (s0 + 0.06, s1 - 0.06):
        _bar(m, line, s - 0.06, s + 0.06, lo, hi, t / 2, t + 0.05, frame)


def shell(m, x0, y0, x1, y1, z1, t=0.3, front=(), right=(), back=(), left=(), z0=-0.7, **more):
    """Four walls round a rectangle. Openings count from the left end of each
    wall seen from OUTSIDE."""
    wall(m, (x0, y0), (x1, y0), z0, z1, t, front, **more)
    wall(m, (x1, y0), (x1, y1), z0, z1, t, right, **more)
    wall(m, (x1, y1), (x0, y1), z0, z1, t, back, **more)
    wall(m, (x0, y1), (x0, y0), z0, z1, t, left, **more)


def partition(m, a, b, z1, openings=(), finish=PLASTER, t=0.16, back=None):
    """An inside wall, plaster on both sides. `back`: the other side's finish."""
    line = Line(a, b)
    L, base = line.length, 0.0
    holes = [o[:4] for o in openings]
    sides = lambda s: near(min(s, L - s), 0.28, 0.9)
    up = lambda z: near(z - FLOOR, 0.30, 0.7) * near(z1 - z, 0.32, 0.9)
    for inward, f in ((-t / 2, finish), (t / 2, back or finish)):
        _skin(m, line, inward, 0, L, base, z1, holes, f, sides, up,
              (0.35, 0.9, L - 0.35, L - 0.9), (0.6, z1 - 0.7))
    for s0, s1, lo, hi, kind in openings:
        for p, q, r, w in ((s0, lo, s0, hi), (s1, hi, s1, lo), (s0, hi, s1, hi), (s1, lo, s0, lo)):
            m.quad(finish[0], line.at(p, -t / 2, q), line.at(p, t / 2, q), line.at(r, t / 2, w), line.at(r, -t / 2, w),
                   colour=rgb(finish[1]) * 0.75)
        shifted = Line(line.at(0, -t / 2, 0)[:2], line.at(L, -t / 2, 0)[:2])
        if kind in ('door', 'double'):
            _leaves(m, shifted, s0, s1, lo, hi, kind, t, WHITE)
        elif kind in ('window', 'shop'):
            _pane(m, shifted, s0, s1, lo, hi, 'shop', t, DARK)


def door(at, wide=1.5, high=2.45, kind='door'):
    """An opening `wide` across centred `at` metres along a wall."""
    return at - wide / 2, at + wide / 2, FLOOR, high, kind


def row(start, stop, count, wide, lo, hi, kind='window'):
    """`count` equal openings spread between two points along a wall."""
    step = (stop - start) / count
    return [(start + step * (k + 0.5) - wide / 2, start + step * (k + 0.5) + wide / 2, lo, hi, kind) for k in range(count)]


# --- Floors, ceilings, roofs --------------------------------------------------------

def sheet(m, shape, z, finish, dark=0.0, reach=0.8, role=SOLID):
    """A level face, darker along its edge."""
    mat, colour = finish
    if not dark:
        return m.poly(mat, shape, z, colour, role)
    inner = shape.buffer(-reach, join_style='mitre')
    edge = shape.exterior

    def tint(x, y):
        return 1 - dark * np.clip(1 - shapely.distance(edge, shapely.points(x, y)) / reach, 0, 1)
    m.poly(mat, shape.difference(inner), z, colour, role, tint=tint)
    return m.poly(mat, inner, z, colour, role)


def room(m, x0, y0, x1, y1, high, floor=('pl_tile', '#d9d2c4'), ceiling=('pl_tile', '#d6d2c6'), lamps=None):
    """A floor and a ceiling between walls. lamps: (across, deep) light panels."""
    shape = box(x0, y0, x1, y1)
    sheet(m, shape, FLOOR, floor, 0.38, 0.7)
    if ceiling:
        sheet(m, shape, high, ceiling, 0.45, 1.0)
    if lamps:
        for i in range(lamps[0]):
            for j in range(lamps[1]):
                m.box('plain', (x0 + (x1 - x0) * (i + 0.5) / lamps[0], y0 + (y1 - y0) * (j + 0.5) / lamps[1], high - 0.05),
                      (1.74, 0.86, 0.04), colour='#7d8184', role=NOCOL, faces='b')      # a grey frame, or white is lost on white
                m.box('plain', (x0 + (x1 - x0) * (i + 0.5) / lamps[0], y0 + (y1 - y0) * (j + 0.5) / lamps[1], high - 0.07),
                      (1.5, 0.62, 0.05), colour='#fffffa', role=NOCOL, faces='nsewb', grade=(1, 0.5))


def ring(shape, out, back):
    return shape.buffer(out, join_style='mitre').difference(shape.buffer(-back, join_style='mitre'))


def flat_roof(m, shape, z, parapet=0.6, finish=PLASTER, cover=('pl_concrete', '#b9b2a4'), cornice=None):
    """A roof deck behind a parapet, with an optional projecting cornice colour."""
    sheet(m, shape.buffer(-0.2, join_style='mitre'), z, cover, 0.35, 1.2)
    m.prism(finish[0], ring(shape, 0, 0.25), z - 0.05, z + parapet, finish[0], finish[1], finish[1])
    m.prism('plain', ring(shape, 0.06, 0.31), z + parapet, z + parapet + 0.08, 'plain', '#d8cfbd', '#d8cfbd', NOCOL)
    if cornice:
        m.prism('plain', ring(shape, 0.28, 0.0), z - 0.30, z - 0.02, 'plain', cornice, cornice, NOCOL, bottom=True)
        m.prism('plain', ring(shape, 0.14, 0.0), z - 0.48, z - 0.30, 'plain', cornice, cornice, NOCOL, (0.6, 0.75), bottom=True)


def slope(m, mat, points, colour='#ffffff', role=SOLID):
    """A sloping roof face: eave from points[0] to points[1], then the ridge."""
    p = np.asarray(points, float)
    along = (p[1] - p[0]) / np.linalg.norm(p[1] - p[0])
    n = np.cross(along, p[-1] - p[0])
    up = np.cross(n / np.linalg.norm(n), along)
    uv = np.column_stack([(p - p[0]) @ along, -(p - p[0]) @ up]) / MATERIALS[mat].size
    for k in range(1, len(p) - 1):
        i = [0, k, k + 1]
        m.tris(mat, p[i], uv[i], colour, role)


def hip_roof(m, x0, y0, x1, y1, z, rise, over=0.7, mat='pl_rooftile', colour='#ffffff', gable=False, soffit='#8a6a4c'):
    """A hipped (or gabled) roof with its ridge along the longer side."""
    if y1 - y0 > x1 - x0:
        part = Mesh()
        hip_roof(part, y0, -x1, y1, -x0, 0, rise, over, mat, colour, gable, soffit)
        m.add(part, (0, 0, z), 90)
        return
    base = box(x0, y0, x1, y1)
    x0, y0, x1, y1 = x0 - over, y0 - over, x1 + over, y1 + over
    c, e = (y0 + y1) / 2, 0.02 if gable else (y1 - y0) / 2
    a, b = (x0 + e, c, z + rise), (x1 - e, c, z + rise)
    q = [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)]
    slope(m, mat, [q[0], q[1], b, a], colour)
    slope(m, mat, [q[2], q[3], a, b], colour)
    if not gable:
        slope(m, mat, [q[1], q[2], b], colour)
        slope(m, mat, [q[3], q[0], a], colour)
        for f, g in ((a, b), (q[0], a), (q[3], a), (q[1], b), (q[2], b)):
            if math.dist(f, g) > 0.01:              # a square roof has no ridge
                m.tube('plain', [f, g], 0.11, 5, '#b5694a', NOCOL, False)
    m.prism('plain', ring(box(x0, y0, x1, y1), 0.03, 0.12), z - 0.16, z + 0.03, 'plain', soffit, soffit, NOCOL)
    sheet(m, base.buffer(over, join_style='mitre').difference(base.buffer(-0.1)), z - 0.14, ('pl_wood', soffit), role=NOCOL)


def upright(m, mat, shape, a, turn, t, colour='#ffffff', role=SOLID, grade=None):
    """A shapely shape drawn on a wall's face (metres along, metres up),
    standing at a (x, y, z) and `t` thick: arches, gables, cut-out letters."""
    flat = Mesh().prism(mat, shape, 0, t, mat, colour, colour, role, bottom=True)
    r = rot2(turn)
    for (ro, ma), chunks in flat.parts.items():
        for p, uv, c in chunks:
            xy = np.column_stack([p[:, 0], p[:, 2]]) @ r.T + np.asarray(a[:2])
            if grade:
                c = c.copy()
                c[:, :3] *= np.interp(p[:, 1], (0, 1.2, grade[1]), (grade[0], 1, 0.85))[:, None]
            m.tris(ma, np.column_stack([xy, p[:, 1] + a[2]]), uv, c, ro)
    return m


def arcade(m, a, b, high, count, wide, rise, t=0.5, finish=PLASTER):
    """A wall of round arches from a to b, `rise` high to the top of the arch."""
    line = Line(a, b)
    shape = box(0, -0.6, line.length, high)
    for s0, s1, *_ in row(0, line.length, count, wide, 0, 1):
        r = (s1 - s0) / 2
        shape = shape.difference(box(s0, -1, s1, rise - r)).difference(Point((s0 + s1) / 2, rise - r).buffer(r, quad_segs=5))
    upright(m, finish[0], shape, (*a, 0), line.turn, t, finish[1], grade=(0.65, high))


def cylinder(m, mat, x, y, z0, z1, radius, colour='#ffffff', role=SOLID, segs=3, top=True, grade=None):
    shape = Point(x, y).buffer(radius, quad_segs=segs)
    return m.prism(mat, shape, z0, z1, mat if top else None, colour, colour, role, grade)


def column(m, x, y, z0, z1, radius=0.45, mat='pl_stone', colour='#efe6d2'):
    """A classical column: plinth, tapering shaft, capital."""
    m.box('plain', (x, y, z0), (radius * 2.6, radius * 2.6, 0.3), colour=colour, grade=(0.6, 0.9))
    p = [(x, y, z0 + 0.3), (x, y, z0 + 0.5), (x, y, z1 - 0.7), (x, y, z1 - 0.5), (x, y, z1 - 0.35)]
    m.tube(mat, p, [radius * 1.2, radius, radius * 0.84, radius * 0.9, radius * 1.15], 12, colour, NOCOL, False)
    m.box('plain', (x, y, z1 - 0.35), (radius * 2.7, radius * 2.7, 0.35), colour=colour)
    m.box('plain', (x, y, z0), (radius * 1.7, radius * 1.7, z1 - z0), role=COL)


def ramp(m, mat, x0, x1, y0, y1, z0, z1, colour='#ffffff', role=SOLID):
    """A slope as wide as x0..x1 that climbs from y0 to y1, with its sides."""
    slope(m, mat, [(x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1)], colour, role)


# --- Signs and pictures ---------------------------------------------------------------

def sign(m, name, x, y, z, wide, turn=0.0, back=DARK, depth=0.14):
    """A sign board whose middle is at x, y, z, its face to the front (-y)."""
    high = wide * SIGNS.ratio(name)
    part = Mesh()
    part.box('plain', (0, 0, z - high / 2 - 0.06), (wide + 0.12, depth, high + 0.12), colour=back, role=NOCOL)
    picture(part, SIGNS, name, (-wide / 2, -depth / 2 - 0.02), (wide / 2, -depth / 2 - 0.02), z - high / 2, z + high / 2)
    return m.add(part, (x, y, 0), turn)


def poster(m, name, x, y, z, wide, turn=0.0, atlas=GOODS):
    """A framed picture on a wall, looking to -y before the turn."""
    high = wide * atlas.ratio(name)
    part = Mesh()
    part.box('plain', (0, 0, z - high / 2 - 0.03), (wide + 0.06, 0.05, high + 0.06), colour=DARK, role=NOCOL, faces='nsewtb')
    picture(part, atlas, name, (-wide / 2, -0.045), (wide / 2, -0.045), z - high / 2, z + high / 2)
    return m.add(part, (x, y, 0), turn)


def totem(name, prices=None, high=7.0, colour=DARK):
    """A pole sign by the road, the same on both sides."""
    m = Mesh()
    w = 3.6
    for s in (-1, 1):
        m.box('plain', (s * (w / 2 - 0.15), 0, -0.5), (0.24, 0.3, high + 0.5), colour=colour)
    h = w * SIGNS.ratio(name) * 1.6
    m.box('plain', (0, 0, high - h - 0.2), (w + 0.2, 0.4, h + 0.3), colour=colour, role=NOCOL)
    for turn in (0, 180):
        side = Mesh()
        picture(side, SIGNS, name, (-w / 2, -0.23), (w / 2, -0.23), high - h - 0.05, high - 0.05)
        if prices:
            picture(side, SIGNS, prices, (-1.3, -0.17), (1.3, -0.17), high - h - 3.0, high - h - 0.4)
        m.add(side, turn=turn)
    if prices:
        m.box('plain', (0, 0, high - h - 3.05), (2.7, 0.3, 2.7), colour=colour, role=NOCOL)
    return m


# --- Furniture: every piece faces -y, stands on z = 0 and has one simple collider -------

def piece(function):
    """Furniture is made once per set of arguments."""
    return functools.lru_cache(None)(function)


def _solid(m, w, d, h, y=0.0):
    m.box('plain', (0, y, 0), (w, d, h), role=COL)
    return m


def _b(m, x, y, z, w, d, h, colour, mat='plain', turn=0.0, k=(0.72, 1.0)):
    m.box(mat, (x, y, z), (w, d, h), turn, colour, NOCOL, faces='nsewt' if z < 0.3 else 'nsewtb', grade=k)


def real(*things):
    """Pieces from tools/furniture: (name, x, y, z, turn, scale). `SIMPLE` has what stands there farther off."""
    m = Mesh()
    m.things = [(name, (x, y, z), turn, scale) for name, x, y, z, turn, scale in things]
    return m


@piece
def counter(length, colour=WOOD, top=DARK, glass=False, high=1.05):
    m = _solid(Mesh(), length, 0.75, high + (1.0 if glass else 0))
    _b(m, 0, 0.03, 0, length - 0.1, 0.62, 0.1, DARK)
    _b(m, 0, 0, 0.1, length, 0.7, high - 0.15, colour, 'pl_wood')
    n = max(1, round(length / 1.3))
    for k in range(n):                              # panels: a counter seen from the front is not one flat board
        _b(m, (k + 0.5) * length / n - length / 2, -0.36, 0.2, length / n - 0.18, 0.03, high - 0.38, colour, 'pl_wood', k=(0.85, 1.15))
    _b(m, 0, 0, high - 0.05, length + 0.12, 0.86, 0.06, top)
    if glass:
        m.wall('plain_glass', (-length / 2, 0), (length / 2, 0), high + 0.16, high + 1.0, colour=(0.6, 0.78, 0.8, 0.22), role=NOCOL)
        for k in range(n + 1):
            _b(m, k * length / n - length / 2, 0, high, 0.05, 0.06, 1.05, STEEL)
        _b(m, 0, 0, high + 1.0, length, 0.08, 0.07, STEEL)
    return m


@piece
def chair(colour='#33475c'):
    return real(('office-chair', 0, 0, 0, 0, 0.94))


def simple_chair(colour='#33475c'):
    m = Mesh()
    for x in (-0.2, 0.2):
        for y in (-0.2, 0.2):
            _b(m, x, y, 0, 0.04, 0.04, 0.44, DARK)
    _b(m, 0, 0, 0.42, 0.48, 0.48, 0.07, colour)
    _b(m, 0, 0.22, 0.5, 0.46, 0.06, 0.45, colour)
    return m


@piece
def chairs(count, colour='#2f7f86'):
    """Waiting room chairs side by side, in the nearest colour there is."""
    red, green, blue = rgb(colour)
    kind = 'waiting-chair' if red > blue else 'waiting-chair-teal' if green > blue * 0.9 else 'waiting-chair-blue'
    return real(*((kind, (k - (count - 1) / 2) * 0.62, 0, 0, 0, 1) for k in range(count)))


@piece
def desk(colour=OAK, wide=1.6):
    """A desk with a screen, keyboard, telephone, papers and its chair (at the back)."""
    m = real(('desk', 0, 0, 0, 180, wide / 1.55), ('office-chair', 0.05, 0.75, 0, 0, 0.94))
    top = 0.75 * wide / 1.55
    m.things += [(name, (x, y, top), turn, 1) for name, x, y, turn in (
        ('monitor', 0.1, -0.14, 180), ('keyboard', 0.1, 0.14, 180), ('telephone', -0.42, 0.05, 170), ('papers', 0.55, 0.08, 195))]
    return m


def simple_desk():
    m = Mesh()
    _b(m, 0, 0, 0.72, 1.5, 0.75, 0.03, WOOD, 'pl_wood')
    for x in (-0.53, 0.53):
        _b(m, x, -0.02, 0, 0.4, 0.66, 0.72, '#4b5054')
    return m


def block(wide, deep, high, colour):
    return lambda: Mesh().box('plain', (0, 0, 0), (wide, deep, high), colour=colour, role=NOCOL)


@piece
def gondola(length, goods='shelf_a', other='shelf_b', high=1.6):
    """A shop shelf with goods on both sides."""
    m = _solid(Mesh(), length, 0.9, high)
    _b(m, 0, 0, 0, length, 0.9, 0.14, '#5a6066')
    _b(m, 0, 0, high, length, 0.36, 0.05, '#d9dcdc')
    for s in (-1, 1):
        _b(m, s * length / 2, 0, 0.14, 0.05, 0.86, high - 0.1, '#d9dcdc')
    n = max(1, round(length / 1.9))
    for turn, name in ((0, goods), (180, other)):
        side = Mesh()
        for k in range(n):
            a, b = -length / 2 + length * k / n, -length / 2 + length * (k + 1) / n
            picture(side, GOODS, name, (a, -0.27), (b, -0.27), 0.14, high)
        for j in range(4):                          # shelf boards stand out in front of the goods
            _b(side, 0, -0.33, 0.13 + j * (high - 0.14) / 4, length, 0.2, 0.035, '#e4e6e4', k=(0.7, 1))
        m.add(side, turn=turn)
    return m


@piece
def wall_shelf(length, goods='shelf_b', high=2.1, colour='#d9dcdc', depth=0.45):
    """Shelving with its back to a wall."""
    m = _solid(Mesh(), length, depth, high)
    _b(m, 0, 0, high, length, depth, 0.05, colour)
    for s in (-1, 1):
        _b(m, s * length / 2, 0, 0, 0.05, depth, high, colour)
    n = max(1, round(length / (high * 1.1 if goods != 'books' else high * 0.7)))
    for k in range(n):
        a, b = -length / 2 + length * k / n, -length / 2 + length * (k + 1) / n
        picture(m, GOODS, goods, (a, -depth / 2 + 0.16), (b, -depth / 2 + 0.16), 0.05, high)
    rows = 5 if goods == 'books' else 4
    for j in range(rows):
        _b(m, 0, -depth / 2 + 0.08, 0.02 + j * (high - 0.05) / rows, length, 0.16, 0.035, colour, k=(0.7, 1))
    return m


@piece
def cabinet(name, wide, high, depth=0.6, colour='#d9dcdc'):
    """A box with a picture for a front: fridges, lockers, machines."""
    if name == 'vending':
        return real(('vending-machine', 0, 0, 0, 0, high / 1.86))
    m = _solid(Mesh(), wide, depth, high)
    _b(m, 0, 0, 0, wide, depth, high, colour)
    n = max(1, round(wide / (high / GOODS.ratio(name))))
    for k in range(n):
        picture(m, GOODS, name, (-wide / 2 + wide * k / n, -depth / 2 - 0.02), (-wide / 2 + wide * (k + 1) / n, -depth / 2 - 0.02),
                0.04, high - 0.04)
    return m


@piece
def clothes_rack(seed, length=2.0):
    m = _solid(Mesh(), length, 0.6, 1.4)
    r = np.random.default_rng(seed)
    m.tube('plain', [(-length / 2, 0, 0), (-length / 2, 0, 1.5), (length / 2, 0, 1.5), (length / 2, 0, 0)], 0.025, 5, STEEL)
    tone = ('#c8452f', '#f1e4cf', '#2f5d73', '#e5a93b', '#7fa38a', '#35343c', '#d98aa0', '#5b7fb0')
    n = int(length / 0.16)
    base = r.integers(8)
    for k in range(n):
        h = r.uniform(0.75, 1.05)
        _b(m, -length / 2 + 0.12 + k * (length - 0.2) / n, 0, 1.42 - h, 0.07, 0.46, h, tone[(base + k // 4) % 8], 'pl_stucco')
    return m


@piece
def table(wide=1.6, deep=0.9, colour=OAK):
    if 1.4 <= wide <= 1.8:
        return real(('table', 0, 0, 0, 0, 1.02))
    m = _solid(Mesh(), wide, deep, 0.75)
    _b(m, 0, 0, 0.7, wide, deep, 0.06, colour, 'pl_wood')
    for x in (-1, 1):
        for y in (-1, 1):
            _b(m, x * (wide / 2 - 0.08), y * (deep / 2 - 0.08), 0, 0.07, 0.07, 0.7, DARK)
    return m


@piece
def round_table(colour=WHITE, high=0.75, stools=0, seat='#c8452f'):
    m = Mesh()
    cylinder(m, 'plain', 0, 0, 0, 0.04, 0.28, DARK, NOCOL)
    m.tube('plain', [(0, 0, 0), (0, 0, high)], 0.04, 6, DARK, NOCOL, False)
    cylinder(m, 'plain', 0, 0, high - 0.04, high, 0.45, colour, NOCOL, 4)
    m.box('plain', (0, 0, 0), (0.6, 0.6, high), role=COL)
    for k in range(stools):
        a = math.tau * k / stools + 0.4
        m.add(chair(seat), (0.8 * math.sin(a), -0.8 * math.cos(a), 0), math.degrees(a) + 180)
    return m


@piece
def stool(colour='#c8452f', high=0.75):
    m = Mesh()
    m.tube('plain', [(0, 0, 0), (0, 0, high)], [0.05, 0.03], 5, STEEL, NOCOL, False)
    cylinder(m, 'plain', 0, 0, 0, 0.03, 0.2, STEEL, NOCOL, 2)
    cylinder(m, 'plain', 0, 0, high, high + 0.08, 0.19, colour, NOCOL, 2)
    return m


@piece
def sofa(colour='#8a5a44', wide=1.9):
    return real(('sofa', 0, 0, 0, 0, wide / 1.81 if wide < 2.2 else 1.15))


def simple_sofa(colour='#25211f', wide=1.8):
    m = _solid(Mesh(), wide, 0.85, 0.5)
    _b(m, 0, 0, 0.08, wide, 0.85, 0.3, colour)
    n = round(wide / 0.8)
    for k in range(n):
        _b(m, (k + 0.5) * (wide - 0.3) / n - (wide - 0.3) / 2, -0.05, 0.38, (wide - 0.3) / n - 0.03, 0.65, 0.12, colour, k=(0.8, 1.15))
    _b(m, 0, 0.35, 0.38, wide, 0.2, 0.45, colour)
    for s in (-1, 1):
        _b(m, s * (wide / 2 - 0.08), 0, 0.08, 0.17, 0.85, 0.52, colour)
    return m


@piece
def plant(high=1.5, pot='#c9683f'):
    return real(('plant', 0, 0, 0, high * 137 % 360, high * 0.85))


def simple_plant(high=1.0, pot='#93502f'):
    """A pot with arching leaves."""
    m = _solid(Mesh(), 0.45, 0.45, 0.6)
    m.tube('plain', [(0, 0, 0), (0, 0, 0.42)], [0.17, 0.25], 8, pot)
    m.poly('plain', Point(0, 0).buffer(0.22, quad_segs=2), 0.38, '#3a2a1c', NOCOL)
    for k in range(9):
        a, h = k * 2.4, high * (0.7 + 0.3 * (k % 3) / 2)
        d = np.array([math.cos(a), math.sin(a)])
        side = np.array([-d[1], d[0]]) * 0.09
        low, mid, tip = (0, 0, 0.4), (*(d * 0.28), h * 0.85), (*(d * 0.62), h * 0.72)
        g = ('#4f7d3a', '#3f6b32', '#6a944a')[k % 3]
        m.tris('plain', [low, (mid[0] + side[0], mid[1] + side[1], mid[2]), (mid[0] - side[0], mid[1] - side[1], mid[2]),
                         (mid[0] - side[0], mid[1] - side[1], mid[2]), (mid[0] + side[0], mid[1] + side[1], mid[2]), tip],
               np.zeros((6, 2)), g, NOCOL)
    return m


@piece
def bed():
    """A hospital bed with a curtain rail, monitor and side table."""
    m = _solid(Mesh(), 1.0, 2.1, 0.8)
    _b(m, 0, 0, 0.35, 0.95, 2.05, 0.12, STEEL)
    _b(m, 0, 0, 0.47, 0.9, 1.95, 0.18, WHITE)
    _b(m, 0, -0.35, 0.6, 0.94, 1.25, 0.09, '#7fb9bd')
    _b(m, 0, 0.75, 0.65, 0.6, 0.35, 0.12, '#fbfbf7')
    for y in (-1.02, 1.02):
        _b(m, 0, y, 0.2, 0.95, 0.05, 0.75, '#d6dcdc')
        for x in (-0.4, 0.4):
            _b(m, x, y * 0.9, 0, 0.06, 0.06, 0.35, DARK)
    _b(m, 0.95, 0.8, 0, 0.45, 0.45, 0.75, '#e4ddcd')
    m.tube('plain', [(-0.8, 0.9, 0), (-0.8, 0.9, 1.75)], 0.02, 4, STEEL)
    _b(m, -0.8, 0.85, 1.25, 0.36, 0.08, 0.28, DARK)
    picture(m, GOODS, 'screen', (-0.96, 0.79), (-0.64, 0.79), 1.27, 1.5)
    return m


@piece
def curtain(wide=2.2, colour='#8fc3c5'):
    m = Mesh()
    n = 10
    for k in range(n):
        a, b = -wide / 2 + wide * k / n, -wide / 2 + wide * (k + 1) / n
        s = 0.06 if k % 2 else -0.06
        m.wall('plain', (a, -s), (b, s), 0.25, 2.2, colour=rgb(colour) * (0.85 if k % 2 else 1.05), role=NOCOL)
    m.tube('plain', [(-wide / 2, 0, 2.22), (wide / 2, 0, 2.22)], 0.02, 4, STEEL)
    return m


@piece
def surgery():
    """An operating table under its lamp, with a trolley."""
    m = _solid(Mesh(), 0.8, 2.1, 0.95)
    _b(m, 0, 0, 0, 0.45, 0.7, 0.75, STEEL)
    _b(m, 0, 0, 0.75, 0.7, 2.0, 0.12, '#2f7f86')
    _b(m, 0, 0.8, 0.87, 0.45, 0.3, 0.08, WHITE)
    m.tube('plain', [(0.9, 0.2, 3.2), (0.9, 0.2, 2.6), (0.2, 0, 2.45)], 0.04, 5, '#d8dcdc')
    cylinder(m, 'plain', 0.1, 0, 2.25, 2.4, 0.42, '#e8ecec', NOCOL, 3)
    m.poly('plain', Point(0.1, 0).buffer(0.34, quad_segs=3), 2.24, '#fffef0', NOCOL)
    _b(m, -1.15, 0.2, 0.2, 0.5, 0.9, 0.04, STEEL)
    _b(m, -1.15, 0.2, 0.85, 0.5, 0.9, 0.04, '#dfe8e8')
    for x, y in ((-1.36, -0.2), (-0.94, -0.2), (-1.36, 0.6), (-0.94, 0.6)):
        _b(m, x, y, 0, 0.03, 0.03, 0.88, STEEL)
    for k in range(5):
        _b(m, -1.15, -0.1 + k * 0.14, 0.89, 0.22, 0.03, 0.02, WHITE)
    return m


def bars(m, a, b, z1, gap=None, colour='#3b4148'):
    """Cell bars from a to b; gap = (from, to) metres left open for the gate."""
    line = Line(a, b)
    n = int(line.length / 0.16)
    for k in range(n + 1):
        s = line.length * k / n
        if not (gap and gap[0] < s < gap[1]):
            c = line.at(s, 0, FLOOR)
            m.box('plain', c, (0.035, 0.035, z1 - FLOOR), line.turn + 45, colour, NOCOL, faces='nsew')
    for z in (FLOOR + 0.02, 1.15, 2.3):
        for s0, s1 in ([(0, gap[0]), (gap[1], line.length)] if gap and z < 2.2 else [(0, line.length)]):
            _bar(m, line, s0, s1, z, z + 0.06, 0, 0.07, colour)
    for s0, s1 in ([(0, gap[0]), (gap[1], line.length)] if gap else [(0, line.length)]):
        m.box('plain', line.at((s0 + s1) / 2, 0, 0), (s1 - s0, 0.1, z1), line.turn, role=COL)


@piece
def bunk():
    m = _solid(Mesh(), 0.8, 1.95, 0.5)
    _b(m, 0, 0, 0.3, 0.8, 1.95, 0.08, '#6b747c')
    _b(m, 0, 0, 0.38, 0.74, 1.85, 0.12, '#5b7a93')
    _b(m, 0, 0.75, 0.5, 0.5, 0.3, 0.1, WHITE)
    for y in (-0.85, 0.85):
        _b(m, 0, y, 0, 0.7, 0.06, 0.3, '#6b747c')
    return m


@piece
def toilet():
    return real(('toilet', 0, 0, 0, 0, 1))


def simple_toilet():
    m = _solid(Mesh(), 0.4, 0.65, 0.42)
    m.tube('plain', [(0, -0.08, 0), (0, -0.08, 0.25), (0, -0.08, 0.42)], [0.13, 0.15, 0.21], 8, WHITE)
    _b(m, 0, 0.22, 0.35, 0.42, 0.18, 0.45, WHITE)
    return m


@piece
def pallet(seed, high=1.3):
    """Parcels stacked on a pallet."""
    r = np.random.default_rng(seed)
    m = _solid(Mesh(), 1.2, 1.2, high)
    _b(m, 0, 0, 0, 1.2, 1.2, 0.14, '#a88458', 'pl_wood')
    z = 0.14
    while z < high - 0.25:
        h = r.uniform(0.3, 0.45)
        for i in (-0.3, 0.3):
            for j in (-0.3, 0.3):
                parcel(m, i + r.uniform(-0.02, 0.02), j, z, r.uniform(0.5, 0.58), r.uniform(0.5, 0.58), h * r.uniform(0.85, 1), r.uniform(-4, 4))
        z += h
    return m


def parcel(m, x, y, z, w, d, h, turn=0.0):
    part = Mesh()
    for a, b in (((-1, -1), (1, -1)), ((1, -1), (1, 1)), ((1, 1), (-1, 1)), ((-1, 1), (-1, -1))):
        picture(part, GOODS, 'parcel', (a[0] * w / 2, a[1] * d / 2), (b[0] * w / 2, b[1] * d / 2), 0, h, k=0.88)
    part.quad(GOODS.name, (-w / 2, -d / 2, h), (w / 2, -d / 2, h), (w / 2, d / 2, h), (-w / 2, d / 2, h), GOODS.uv('parcel'), role=NOCOL)
    m.add(part, (x, y, z), turn)


@piece
def rack(length, seed, levels=3, high=3.6, depth=1.1):
    """Pallet racking with parcels."""
    r = np.random.default_rng(seed)
    m = _solid(Mesh(), length, depth, high)
    bays = max(1, round(length / 2.7))
    for k in range(bays + 1):
        x = -length / 2 + length * k / bays
        for y in (-depth / 2, depth / 2):
            _b(m, x, y, 0, 0.09, 0.07, high, '#2d5f94', k=(0.8, 1))
    for j in range(levels):
        z = 0.12 + j * high / levels
        for y in (-depth / 2, depth / 2):
            _b(m, 0, y, z, length, 0.05, 0.12, '#e0702a')
        _b(m, 0, 0, z + 0.08, length, depth - 0.1, 0.03, '#a88458', 'pl_wood')
        x = -length / 2 + 0.15
        while x < length / 2 - 0.9:
            w = r.uniform(0.5, 1.0)
            if r.random() < 0.82:
                parcel(m, x + w / 2, r.uniform(-0.05, 0.05), z + 0.11, w, depth * 0.75, r.uniform(0.4, high / levels - 0.4))
            x += w + 0.08
    return m


@piece
def car_lift(raised=1.7):
    m = Mesh()
    for s in (-1, 1):
        _b(m, s * 1.55, 0, 0, 0.35, 0.45, 2.9, '#c8481f')
        m.box('plain', (s * 1.55, 0, 0), (0.4, 0.5, 2.9), role=COL)
        _b(m, s * 1.55, 0, 0, 0.7, 0.8, 0.05, DARK)
        for y in (-0.8, 0.8):
            _b(m, s * 1.05, y, raised - 0.12, 0.9, 0.14, 0.1, '#f2c51d', turn=s * y * 35)
    _b(m, 0, 0, 2.86, 3.3, 0.3, 0.14, '#c8481f')
    m.add(car('compact', '#4d86a8', False), (0, 0, raised))
    return m


@piece
def tyres(count=4):
    m = _solid(Mesh(), 0.66, 0.66, count * 0.21)
    for k in range(count):
        x, z = 0.02 * (k % 2), k * 0.21
        m.tube('plain', [(x, 0, z + 0.01), (x, 0, z + 0.05), (x, 0, z + 0.16), (x, 0, z + 0.2)], [0.28, 0.33, 0.33, 0.28], 10, '#26282b', NOCOL, False)
    m.poly('plain', Point(0, 0).buffer(0.28, quad_segs=3), count * 0.21 - 0.03, '#101112', NOCOL)
    return m


@piece
def workbench(length=3.0):
    m = _solid(Mesh(), length, 0.75, 0.95)
    _b(m, 0, 0, 0.86, length, 0.75, 0.07, '#9a7048', 'pl_wood')
    _b(m, 0, 0.05, 0.05, length - 0.1, 0.6, 0.81, '#b03a22')
    for k in range(int(length / 0.75)):
        for j in range(3):
            _b(m, -length / 2 + 0.45 + k * 0.75, -0.27, 0.12 + j * 0.25, 0.62, 0.03, 0.2, '#d2583a')
            _b(m, -length / 2 + 0.45 + k * 0.75, -0.3, 0.23 + j * 0.25, 0.3, 0.03, 0.025, STEEL)
    _b(m, -length / 4, 0, 0.93, 0.35, 0.25, 0.22, '#4b5a63')
    _b(m, length / 4, 0.1, 0.93, 0.5, 0.3, 0.16, '#c8481f')
    picture(m, GOODS, 'tools', (-length / 2, 0.36), (length / 2, 0.36), 1.25, 1.25 + length * 0.4)
    return m


@piece
def umbrella(colour='#e06a4a', other='#fff3dc'):
    m = Mesh()
    m.tube('plain', [(0, 0, 0), (0, 0, 2.7)], 0.03, 5, WHITE)
    m.box('plain', (0, 0, 0), (0.4, 0.4, 0.1), colour=STEEL, role=NOCOL)
    for k in range(8):
        a, b = k * math.tau / 8, (k + 1) * math.tau / 8
        p = [(1.5 * math.cos(a), 1.5 * math.sin(a), 2.2), (1.5 * math.cos(b), 1.5 * math.sin(b), 2.2), (0, 0, 2.72)]
        m.tris('plain', p, np.zeros((3, 2)), colour if k % 2 else other, NOCOL)
        low = [(q[0], q[1], 2.02) for q in p[:2]]
        m.quad('plain', low[0], low[1], p[1], p[0], colour=rgb(colour if k % 2 else other) * 0.85, role=NOCOL)
    return m


@piece
def lounger(colour='#f7efe0'):
    m = _solid(Mesh(), 0.7, 1.9, 0.38)
    _b(m, 0, -0.3, 0.28, 0.68, 1.3, 0.1, colour)
    m.quad('plain', (-0.34, 0.35, 0.38), (0.34, 0.35, 0.38), (0.34, 0.95, 0.85), (-0.34, 0.95, 0.85), colour=colour, role=NOCOL)
    for x in (-0.3, 0.3):
        for y in (-0.8, 0.3):
            _b(m, x, y, 0, 0.05, 0.05, 0.3, WOOD)
    return m


@piece
def planter(length=2.4, depth=0.8, wall_colour='#d8cbb2'):
    """A low box of agaves and flowers."""
    m = Mesh()
    m.box('pl_stucco', (0, 0, -0.3), (length, depth, 0.85), colour=wall_colour, grade=(0.5, 1))
    m.box('plain', (0, 0, 0.5), (length - 0.2, depth - 0.2, 0.08), colour='#5a4630', role=NOCOL, faces='t')
    n = max(2, round(length / 0.7))
    for k in range(n):
        x = (k + 0.5) * length / n - length / 2
        for j in range(8):
            a = j * math.tau / 8 + k
            tip = (x + 0.42 * math.cos(a), 0.34 * math.sin(a), 0.98 + 0.12 * (j % 2))
            side = (0.07 * math.sin(a), -0.07 * math.cos(a))
            m.tris('plain', [(x - side[0], -side[1], 0.56), (x + side[0], side[1], 0.56), tip], np.zeros((3, 2)),
                   ('#7f9d6b', '#5f8757', '#d9688a')[j % 3 if k % 2 else j % 2], NOCOL)
    return m


@piece
def bench():
    m = _solid(Mesh(), 1.8, 0.5, 0.45)
    for k in range(3):
        _b(m, 0, -0.17 + k * 0.17, 0.41, 1.8, 0.13, 0.05, OAK, 'pl_wood')
    for z in (0.6, 0.78):
        _b(m, 0, 0.26, z, 1.8, 0.05, 0.13, OAK, 'pl_wood')
    for s in (-0.75, 0.75):
        _b(m, s, 0, 0, 0.07, 0.5, 0.41, DARK)
        _b(m, s, 0.29, 0.41, 0.07, 0.05, 0.5, DARK)
    return m


@piece
def flagpole(colour='#1d6f7a', high=9.0):
    m = Mesh()
    m.box('plain', (0, 0, 0), (0.3, 0.3, 2.2), role=COL)
    m.tube('plain', [(0, 0, 0), (0, 0, high)], [0.08, 0.045], 6, '#e6e6e2')
    cylinder(m, 'pl_stone', 0, 0, 0, 0.3, 0.45, '#d8cbb2', NOCOL, 2)
    for k in range(6):                              # a flag in a light wind
        a, b = k * 0.42, (k + 1) * 0.42
        ya, yb = 0.16 * math.sin(k * 1.3), 0.16 * math.sin((k + 1) * 1.3)
        for z, c in ((high - 0.55, colour), (high - 1.05, '#fbf1d8'), (high - 1.55, colour)):
            m.quad('plain', (0.05 + a, ya, z - 0.06 * k), (0.05 + b, yb, z - 0.06 * k - 0.06), (0.05 + b, yb, z + 0.44 - 0.06 * k),
                   (0.05 + a, ya, z + 0.5 - 0.06 * k), colour=rgb(c) * (0.85 + 0.15 * (k % 2)), role=NOCOL)
    return m


@piece
def roof_unit(wide=2.0):
    m = _solid(Mesh(), wide, 1.3, 1.1)
    _b(m, 0, 0, 0.12, wide, 1.3, 1.0, '#c3c6c2', 'pl_metal')
    _b(m, 0, 0, 0, wide - 0.2, 1.1, 0.14, DARK)
    for k in range(round(wide)):
        cylinder(m, 'plain', (k + 0.5) - wide / 2, 0, 1.12, 1.18, 0.4, '#565d61', NOCOL, 3)
    return m


@piece
def bin_box(colour='#2f6b52'):
    m = _solid(Mesh(), 1.9, 1.1, 1.3)
    _b(m, 0, 0, 0.12, 1.8, 1.0, 1.0, colour, 'pl_metal', k=(0.5, 0.95))
    m.quad('plain', (-0.95, -0.55, 1.12), (0.95, -0.55, 1.12), (0.95, 0.52, 1.35), (-0.95, 0.52, 1.35), colour='#26302c', role=NOCOL)
    return m


@piece
def bollard(colour='#e8b423'):
    m = _solid(Mesh(), 0.22, 0.22, 0.9)
    m.tube('plain', [(0, 0, 0), (0, 0, 0.9)], 0.1, 7, colour)
    return m


@piece
def pump():
    """A fuel pump on its island."""
    m = Mesh()
    _b(m, 0, 0, 0, 1.0, 0.6, 1.9, '#e9e6da')
    m.box('plain', (0, 0, 0), (1.0, 0.65, 1.9), role=COL)
    for turn in (0, 180):
        side = Mesh()
        picture(side, GOODS, 'pump', (-0.46, -0.325), (0.46, -0.325), 0.05, 1.86)
        side.tube('plain', [(0.55, -0.1, 1.5), (0.7, -0.15, 0.9), (0.6, -0.2, 0.45), (0.56, -0.12, 1.1)], 0.025, 4, '#1b1c1e', NOCOL, False)
        _b(side, 0.55, -0.1, 1.05, 0.08, 0.14, 0.3, '#c4302b')
        m.add(side, turn=turn)
    _b(m, 0, 0, 1.9, 1.1, 0.7, 0.18, '#c4302b')
    return m


@piece
def cash_machine():
    """A free-standing cash machine; its face looks to -y."""
    m = _solid(Mesh(), 0.9, 0.7, 2.1)
    _b(m, 0, 0.05, 0, 0.9, 0.6, 2.1, '#12382f', k=(0.6, 1))
    picture(m, GOODS, 'atm', (-0.38, -0.27), (0.38, -0.27), 0.3, 1.95)
    _b(m, 0, -0.1, 2.02, 1.0, 0.85, 0.12, '#e8cf8e')
    for s in (-1, 1):
        _b(m, s * 0.44, -0.12, 0.25, 0.05, 0.4, 1.78, '#0c2821')
    m.box('plain', (0, -0.05, 0), (1.05, 0.95, 0.06), colour='#8d9296', role=NOCOL)
    return m


def fence(m, points, high=2.2, colour='#33393e', base=None):
    """Upright bars between posts; solid for players and cars."""
    for a, b in zip(points, points[1:]):
        line = Line(a, b)
        n = max(1, round(line.length / 2.6))
        low = 0.0
        if base:
            low = 0.6
            m.box(base[0], line.at(line.length / 2, 0, -0.6), (line.length, 0.28, 1.2), line.turn, base[1], grade=(0.5, 1))
        for k in range(n + 1):
            _b(m, *line.at(line.length * k / n, 0, low), 0.09, 0.09, high + 0.1 - low, colour, turn=line.turn)
        for z in (low + 0.12, high - 0.15):
            _bar(m, line, 0, line.length, z, z + 0.05, 0, 0.04, colour)
        k = int(line.length / 0.17)
        for i in range(1, k):                       # one flat blade per bar: hundreds of them
            s = line.length * i / k
            p, q = line.at(s - 0.018, 0, 0)[:2], line.at(s + 0.018, 0, 0)[:2]
            m.wall('plain', p, q, low + 0.05, high, colour=colour, role=NOCOL)
        m.box('plain', line.at(line.length / 2, 0, 0), (line.length, 0.12, high), line.turn, role=COL)


# --- Cars ----------------------------------------------------------------------------

@functools.lru_cache(None)
def _car_file(kind):
    """A vehicle of the SARE RP Town pack as (material, points) in our axes."""
    with open(os.path.join(ROOT, 'content', 'sare-rp-town', 'vehicles', kind + '.glb'), 'rb') as f:
        data = f.read()
    n = struct.unpack('<I', data[12:16])[0]
    doc, blob = json.loads(data[20:20 + n]), data[28 + n:]

    def read(i):
        a = doc['accessors'][i]
        v = doc['bufferViews'][a['bufferView']]
        kind_, wide = {5126: ('<f4', 4), 5123: ('<u2', 2), 5125: ('<u4', 4)}[a['componentType']]
        parts = {'SCALAR': 1, 'VEC3': 3}[a['type']]
        start = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        raw = np.frombuffer(blob, np.uint8, offset=start)
        step = v.get('byteStride') or wide * parts
        rows = np.lib.stride_tricks.as_strided(raw, (a['count'], wide * parts), (step, 1))
        return np.frombuffer(rows.tobytes(), kind_).reshape(-1, parts)
    out = []
    # The shape for some way off, where there is one: a yard is always drawn whole
    simple = any(n.get('name', '').endswith('.lod1') for n in doc['nodes'])
    for node in doc['nodes']:
        if 'mesh' not in node or 'rotation' in node or simple != node.get('name', '').endswith('.lod1'):
            continue
        for prim in doc['meshes'][node['mesh']]['primitives']:
            p = read(prim['attributes']['POSITION'])[read(prim['indices']).ravel()]
            p = p * np.asarray(node.get('scale', (1, 1, 1))) + np.asarray(node.get('translation', (0, 0, 0)))
            paint = doc['materials'][prim['material']]
            base = paint.get('pbrMetallicRoughness', {}).get('baseColorFactor', [1, 1, 1, 1])
            out.append((paint['name'], base[:3], np.column_stack([p[:, 0], -p[:, 2], p[:, 1]])))
    foot = min(p[:, 2].min() for _, _, p in out)
    return [(name, base, p - (0, 0, foot)) for name, base, p in out]


@piece
def car(kind, colour, solid=True):
    """A parked car for showrooms and yards, nose to +y, standing on z = 0."""
    m = Mesh()
    for name, base, p in _car_file(kind):
        c = rgb(colour) if name == 'paint' else np.asarray(base)
        m.tris('plain', p, np.zeros((len(p), 2)), c, NOCOL)
    if solid:
        low, high = m.bounds()
        m.box('plain', ((low[0] + high[0]) / 2, (low[1] + high[1]) / 2, 0), tuple(high[:2] - low[:2]) + (high[2] * 0.9,), role=COL)
    return m


@piece
def fire_engine():
    """Nose to +y."""
    m = _solid(Mesh(), 2.5, 8.2, 3.0)
    red = '#c4221c'
    _b(m, 0, 2.95, 0.5, 2.4, 2.2, 2.3, red)
    _b(m, 0, -1.2, 0.5, 2.45, 5.9, 2.2, red)
    _b(m, 0, 0, 0.35, 2.35, 8.0, 0.25, DARK)
    _b(m, 0, 4.0, 0.45, 2.45, 0.35, 0.45, '#d8dcdf')
    _b(m, 0, 3.98, 1.55, 2.1, 0.2, 0.95, '#27343c')
    for s in (-1, 1):
        _b(m, s * 1.19, 3.1, 1.6, 0.06, 1.3, 0.9, '#27343c')
        _b(m, s * 1.22, -1.2, 1.05, 0.06, 5.9, 0.22, '#fbf2d8')
        for k in range(3):
            c = (s * 1.25, -3.2 + k * 1.75)
            picture(m, GOODS, 'shutter', *(((c[0], c[1] + 0.75 * -s), (c[0], c[1] + 0.75 * s))), 1.35, 2.5)
        for y in (2.9, -0.9, -2.5):
            tyre = Mesh().tube('plain', [(0, 0, -0.17), (0, 0, 0.17)], 0.52, 12, '#222427')
            tyre.tube('plain', [(0, 0, -0.18), (0, 0, 0.18)], 0.27, 8, '#cfd3d5')
            for (ro, ma), chunks in tyre.parts.items():
                for p, uv, col in chunks:
                    m.tris(ma, np.column_stack([p[:, 2] + s * 1.08, p[:, 1] + y, p[:, 0] + 0.52]), uv, col, ro)
        _b(m, s * 0.95, 4.2, 0.95, 0.35, 0.06, 0.25, '#fff3c4')
        m.tube('plain', [(s * 0.3, -4.0, 2.95), (s * 0.3, 2.4, 3.05)], 0.05, 5, '#d8dcdf')
    for k in range(14):
        _b(m, 0, -3.8 + k * 0.45, 2.94, 0.6, 0.05, 0.05, '#d8dcdf')
    _b(m, 0, 2.9, 2.8, 1.7, 0.4, 0.2, '#2f6fd0')
    return m


# --- Yards ------------------------------------------------------------------------------

def stalls(m, x, y, count, turn=0.0, wide=2.8, deep=5.2, z=YARD, colour='#f0ece0'):
    """Painted parking bays in a row to the right of x, y, open to -y."""
    part = Mesh()
    for k in range(count + 1):
        part.poly('plain', box(k * wide - 0.05, 0, k * wide + 0.05, deep), z + MARK, colour, NOCOL)
    part.poly('plain', box(0, deep - 0.1, count * wide, deep), z + MARK, colour, NOCOL)
    m.add(part, (x, y, 0), turn)


def arrow(m, x, y, turn=0.0, z=YARD, colour='#f0ece0'):
    shape = Polygon([(-0.12, -1.4), (0.12, -1.4), (0.12, 0.3), (0.45, 0.3), (0, 1.4), (-0.45, 0.3), (-0.12, 0.3)])
    m.poly('plain', translate(rotate(shape, turn, origin=(0, 0)), x, y), z + MARK, colour, NOCOL)


# What each modelled piece looks like more than 60 m away.
SIMPLE = {
    'office-chair': lambda: simple_chair('#1d1f21'), 'desk': simple_desk, 'sofa': simple_sofa, 'plant': simple_plant,
    'toilet': simple_toilet, 'waiting-chair': lambda: simple_chair('#5a1f1d'),
    'waiting-chair-blue': lambda: simple_chair('#24405f'), 'waiting-chair-teal': lambda: simple_chair('#1f6b66'),
    'table': block(1.4, 0.8, 0.75, '#8d6b45'), 'vending-machine': block(0.98, 0.8, 1.86, '#a32420'),
    'monitor': block(0.54, 0.05, 0.45, '#1d1f21'), 'keyboard': block(0.44, 0.16, 0.02, '#1d1f21'),
    'telephone': block(0.18, 0.2, 0.08, '#1d1f21'), 'papers': block(0.22, 0.3, 0.02, '#e8e4d8'),
    'filing-cabinet': block(0.46, 0.65, 1.32, '#8d9498'), 'shelves': block(1.2, 0.42, 1.9, '#8d9498'),
    'cardboard-box': block(0.46, 0.36, 0.3, '#b08a5c'), 'wall-clock': block(0.32, 0.04, 0.32, '#e8e4d8'),
}


class Site:
    """One lot being built: its meshes, its markers and its lamps."""

    def __init__(self, world, key, title, turn=None):
        self.world, self.key, self.title = world, key, title
        self.x, self.y, self.w, self.d, lot_turn = plan.LOTS[key]
        self.turn = lot_turn if turn is None else turn
        self.z = plan.height(self.x, self.y) + 0.15
        self.group = f'{plan.district_at(self.x, self.y)}/{title}'
        self.yard, self.shell, self.inside = Mesh(), Mesh(), Mesh()

    def at(self, u, v, z=0.0):
        x, y = rot2(self.turn) @ (u, v)
        return self.x + x, self.y + y, self.z + z

    def local(self, x, y):
        return tuple(rot2(-self.turn) @ (x - self.x, y - self.y))

    def mark(self, key, u, v, look=0.0, z=FLOOR):
        """A roleplay point. look: clockwise from facing into the lot (+y)."""
        self.world.markers[key] = (*self.at(u, v, z + 0.03), (look - self.turn) % 360)

    def camera(self, name, eye, target, hour):
        """eye, target: (u, v, height above the block)."""
        p = [self.at(*q) for q in (eye, target)]
        self.world.cameras[name] = (' '.join(f'{v:.1f}' if i < 2 else f'={v:.1f}' for q in p for i, v in enumerate(q)), hour)

    def lamp(self, u, v, z, colour='#ffe2b8', radius=11.0, size=0.35):
        # The engine lays a pool of light at the lit object's foot: the object
        # stands on the floor with its lamp up under the ceiling.
        up = round(z - 0.1 - FLOOR, 2)
        name = f'pl_lamp{round(up * 100)}'
        if name not in self.world.models:
            self.world.model(name, Mesh().box('plain', (0, 0, up), (0.5, 0.5, 0.08), colour='#fffbe8', role=NOCOL))
        self.world.place(name, self.at(u, v, FLOOR), self.turn, self.group, 'Lamp',
                         World.light(colour, size, radius, (0, 0, up - 0.25)))

    def pave(self, shape, colour='#b3b1ac', mat='pl_concrete', z=YARD, dark=0.0):
        sheet(self.yard, shape, z, (mat, colour), dark, 1.5)

    def approach(self, u0, u1, side='front', colour='#b3b1ac'):
        """Paving from the lot's edge to the nearest pavement, on the ground's
        own slope. u0, u1: from where to where along that side."""
        half = {'front': (self.d, 0), 'back': (self.d, 180), 'left': (self.w, -90), 'right': (self.w, 90)}[side]
        part = box(u0, -half[0] / 2 - 70, u1, -half[0] / 2 + 0.1)
        shape = rotate(part, half[1], origin=(0, 0))
        outdoors = translate(rotate(shape, self.turn, origin=(0, 0)), self.x, self.y)
        strip = outdoors.difference(unary(plan.pavements(), plan.carriageways()))
        edge = Point(self.at(*rotate(Point((u0 + u1) / 2, -half[0] / 2), half[1], origin=(0, 0)).coords[0])[:2])
        strip = min(shapely.get_parts(strip), key=lambda g: g.distance(edge))
        local = rotate(translate(strip, -self.x, -self.y), -self.turn, origin=(0, 0))
        r = rot2(self.turn)

        def z(u, v):
            q = np.column_stack([u, v]) @ r.T
            return plan.height(q[:, 0] + self.x, q[:, 1] + self.y) + 0.15 + YARD - self.z
        self.yard.poly('pl_concrete', local, z, colour, cell=2.0)
        return local

    def rooms(self, key):
        """Put in the detailed rooms of rooms/<key>.py: one prop with its lamps, doors that swing, and furniture."""
        folder = os.path.join(kit.HERE, 'rooms', key)
        with open(os.path.join(folder, 'nodes.json'), encoding='utf-8') as f:
            made = json.load(f)
        models = os.path.join(kit.OUT, 'models')
        os.makedirs(os.path.join(models, 'tex'), exist_ok=True)
        for file in made['pictures']:
            shutil.copy(os.path.join(kit.HERE, 'rooms', 'tex', file), os.path.join(models, 'tex'))
        world, name = self.world, f'rooms_{key}'
        for file in os.listdir(folder):
            if file.endswith('.glb'):
                shutil.copy(os.path.join(folder, file), os.path.join(models, f'{name}_{file}'))
        world.prop_models[name] = (len(world.prop_models), [f'models/{name}_inside-{k}.glb' for k in range(3)], made['triangles'])
        world.prop_lights[name] = made['lamps']
        u, v, _ = made['at']
        world.prop(name, *self.at(u, v, FLOOR), self.turn)
        for thing, x, y, z, turn, scale in made['things']:
            world.prop(world.furniture(thing, calm(SIMPLE[thing]())), *self.at(x, y, z + FLOOR), self.turn + turn, scale)
        for wing, count in made['wings'].items():
            world.models[f'{name}_{wing}'], world.far[f'{name}_{wing}'] = count, 0
        wings = {}
        for d in made['doors']:
            x, y, z = d['hinge']
            wings[d['name']] = [
                world._node(f"{self.title} {d['name']}{label}", self.group, asset=f"self:models/{name}_{d['model']}.glb", **shown, transform={
                    'position': [round(float(q), 3) for q in self.at(x, y, z + FLOOR)], 'rotation': [0, 0, round(self.turn + d['turn'] + swing, 2)], 'scale': [1, 1, 1]})
                for label, swing, shown in (('', 0, {}), (' open', d['swing'], {'visible': False}))]
        seconds = {d['pair'] for d in made['doors']}
        for d in made['doors']:                         # one place to press E for each door, both wings together
            if d['name'] in seconds:
                continue
            both = [d['name']] + ([d['pair']] if d['pair'] else [])
            wide = d['wide'] * len(both)
            turn = math.radians(d['turn'])
            x, y, z = d['hinge']
            low, high = d['reach']
            across = (low + high) / 2
            at = self.at(x + math.cos(turn) * wide / 2 - math.sin(turn) * across, y + math.sin(turn) * wide / 2 + math.cos(turn) * across, z + FLOOR + 0.1)
            world._node(f"{self.title} {d['name']} (press E)", self.group, transform={
                'position': [round(float(q), 3) for q in at], 'rotation': [0, 0, round(self.turn + d['turn'], 2)], 'scale': [1, 1, 1]},
                gameplay={'kind': 'interact', 'size': [round(wide + 0.3, 2), round(high - low, 2), 2.6], 'prompt': d['prompt'],
                          'actions': [{'do': 'toggle', 'node': n} for w in both for n in wings[w]]})

    def finish(self, footprint, colour):
        """Save and place the meshes, and draw the buildings on the radar."""
        for name, mesh in (('yard', self.yard), ('building', self.shell), ('interior', self.inside)):
            if mesh.parts:
                model = self.world.model(f'pl_{self.key}_{name}', calm(mesh))
                self.world.place(model, (self.x, self.y, self.z), self.turn, self.group, f'{self.title} {name}')
            for thing, at, turn, scale in mesh.things:
                self.world.prop(self.world.furniture(thing, calm(SIMPLE[thing]())), *self.at(*at), self.turn + turn, scale)
        for shape in footprint if isinstance(footprint, (list, tuple)) else [footprint]:
            self.world.footprints.append((translate(rotate(shape, self.turn, origin=(0, 0)), self.x, self.y), colour))


def unary(*shapes):
    return shapely.union_all(shapes)
