"""The shapes of rooms, doors, windows and lamps, without Blender, so they
can be tested anywhere.

Everything is in metres in Blender's axes. A shape is a list of
`Quad(points, uvs, material)`; the points go counter-clockwise seen from
outside. UVs are in metres too, so a tiling texture keeps its real size.
"""
import math
from collections import namedtuple

Quad = namedtuple('Quad', 'points uvs material')
# A hole in a wall: middle along the wall, bottom, width, height.
Hole = namedtuple('Hole', 'along bottom width height')

# Material slots of a room.
WALL, FLOOR, CEILING, OUTSIDE = range(4)
# Thickness of the floor and the ceiling.
SLAB = 0.1
EPSILON = 1e-4


def _dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def quad(points, normal, material, uvs=None):
    """A quad facing `normal`, whichever way round `points` go."""
    a, b, c = points[:3]
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - a[i] for i in range(3)]
    cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    if uvs is None:
        axis = max(range(3), key=lambda i: abs(normal[i]))
        across, up = [(1, 2), (0, 2), (0, 1)][axis]
        uvs = [(p[across], p[up]) for p in points]
    if _dot(cross, normal) < 0:
        points, uvs = points[::-1], uvs[::-1]
    return Quad([tuple(p) for p in points], [tuple(t) for t in uvs], material)


def box(low, high, material=0, skip=()):
    """The six sides of a box; `skip` names sides to leave out, e.g. '-z'."""
    quads = []
    for axis, name in enumerate('xyz'):
        i, j = [a for a in range(3) if a != axis]
        for sign, value in ((-1, low[axis]), (1, high[axis])):
            if ('-' if sign < 0 else '+') + name in skip:
                continue
            points = []
            for s, t in ((0, 0), (1, 0), (1, 1), (0, 1)):
                p = [0.0] * 3
                p[axis] = value
                p[i] = (low, high)[s][i]
                p[j] = (low, high)[t][j]
                points.append(p)
            normal = [0.0] * 3
            normal[axis] = sign
            quads.append(quad(points, normal, material))
    return quads


def _cuts(low, high, values):
    out = [low]
    for value in sorted(v for v in values if low < v < high):
        if value - out[-1] > EPSILON:
            out.append(value)
    if high - out[-1] <= EPSILON and len(out) > 1:
        out.pop()
    out.append(high)
    return out


def wall(length, height, thickness, holes, ends):
    """A wall along X, its middle at the origin, standing on z = 0. Its
    inside faces -Y. The holes are real openings with their sides closed.
    `ends`: also close the two short ends (they are seen from outside)."""
    half, t = length / 2, thickness / 2
    spans = [(h.along - h.width / 2, h.along + h.width / 2, h.bottom, h.bottom + h.height)
             for h in holes]
    xs = _cuts(-half, half, [v for s in spans for v in s[:2]])
    zs = _cuts(0.0, height, [v for s in spans for v in s[2:]])
    columns, rows = len(xs) - 1, len(zs) - 1

    def solid(i, k):
        x, z = (xs[i] + xs[i + 1]) / 2, (zs[k] + zs[k + 1]) / 2
        return not any(a < x < b and c < z < d for a, b, c, d in spans)

    quads = []
    for i in range(columns):
        for k in range(rows):
            if not solid(i, k):
                continue
            x0, x1, z0, z1 = xs[i], xs[i + 1], zs[k], zs[k + 1]
            for y, normal, material in ((-t, -1, WALL), (t, 1, OUTSIDE)):
                quads.append(quad([(x0, y, z0), (x1, y, z0), (x1, y, z1), (x0, y, z1)],
                                  (0, normal, 0), material))
            for x, step in ((x0, -1), (x1, 1)):
                edge = not 0 <= i + step < columns
                if ends if edge else not solid(i + step, k):
                    quads.append(quad([(x, -t, z0), (x, t, z0), (x, t, z1), (x, -t, z1)],
                                      (step, 0, 0), OUTSIDE if edge else WALL))
            for z, step in ((z0, -1), (z1, 1)):
                # The floor and the ceiling cover the wall's own edges.
                if 0 <= k + step < rows and not solid(i, k + step):
                    quads.append(quad([(x0, -t, z), (x1, -t, z), (x1, t, z), (x0, t, z)],
                                      (0, 0, step), WALL))
    return quads


def walls_of(width, depth, thickness):
    """name -> (middle x, middle y, turn in degrees, length, ends) of a
    room's walls. A turn of 0 has the wall's outside facing +Y (north)."""
    x, y = (width + thickness) / 2, (depth + thickness) / 2
    full = width + 2 * thickness
    return {
        'NORTH': (0.0, y, 0, full, True),
        'SOUTH': (0.0, -y, 180, full, True),
        'EAST': (x, 0.0, -90, depth, False),
        'WEST': (-x, 0.0, 90, depth, False),
    }


def turned(point, degrees):
    """`point` turned about Z by a multiple of 90 degrees, exactly."""
    x, y, *rest = point
    for _ in range(round(degrees / 90) % 4):
        x, y = -y, x
    return (x, y, *rest)


def find_wall(width, depth, thickness, position, direction, opening_depth):
    """The (wall name, place along it) an opening at `position` (x, y in the
    room) cuts, or None. `direction` is the opening's own X axis there. An
    opening in the wall of a room that stands against this one cuts here
    too, so a door between two rooms needs to be placed only once."""
    for name, (x, y, turn, length, _) in walls_of(width, depth, thickness).items():
        dx, dy = turned((position[0] - x, position[1] - y), -turn)
        ax, _ = turned(direction, -turn)
        if abs(ax) > 0.99 and abs(dy) <= (thickness + opening_depth) / 2 + 0.02 \
                and abs(dx) < length / 2:
            return name, dx
    return None


def room(width, depth, height, thickness, holes):
    """A room with its floor's middle at the origin. `holes`: wall name ->
    list of `Hole`."""
    x, y = width / 2 + thickness, depth / 2 + thickness
    quads = []
    for z, inner, outer, material in ((0.0, 1, -1, FLOOR), (height, -1, 1, CEILING)):
        far = z + outer * SLAB
        slab = box((-x, -y, min(z, far)), (x, y, max(z, far)), OUTSIDE)
        for q in slab:
            normal_z = {p[2] for p in q.points}
            quads.append(q._replace(material=material) if normal_z == {z} else q)
    for name, (cx, cy, turn, length, ends) in walls_of(width, depth, thickness).items():
        for q in wall(length, height, thickness, holes.get(name, ()), ends):
            points = [turned(p, turn) for p in q.points]
            quads.append(q._replace(points=[(p[0] + cx, p[1] + cy, p[2]) for p in points]))
    return quads


def door(width, height, depth):
    """A door leaf standing on the origin; slot 1 is the handles."""
    t = 0.025
    gap = 0.005
    quads = box((-width / 2 + gap, -t, gap), (width / 2 - gap, t, height - gap))
    x = width / 2 - 0.12
    for side in (-1, 1):
        low, high = sorted((side * t, side * (t + 0.05)))
        quads += box((x - 0.12, low, 1.0), (x + 0.02, high, 1.03), 1)
    return quads


def window(width, height, depth):
    """A frame around the origin's opening; slot 1 is the glass."""
    x, t, f = width / 2, min(depth, 0.1) / 2, 0.05
    quads = box((-x, -t, 0), (x, t, f)) + box((-x, -t, height - f), (x, t, height))
    for low, high in ((-x, -x + f), (x - f, x)):
        quads += box((low, -t, f), (high, t, height - f), 0, ('-z', '+z'))
    pane = [(-x + f, 0, f), (x - f, 0, f), (x - f, 0, height - f), (-x + f, 0, height - f)]
    # One face: SARE and Blender draw both sides of it.
    return quads + [quad(pane, (0, -1, 0), 1)]


def lamp(radius=0.2, height=0.06, sides=12):
    """A flat round ceiling lamp hanging down from the origin."""
    ring = [(radius * math.cos(2 * math.pi * i / sides), radius * math.sin(2 * math.pi * i / sides))
            for i in range(sides)]
    quads = []
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        quads.append(quad([(x0, y0, -height), (x1, y1, -height), (x1, y1, 0), (x0, y0, 0)],
                          (x0 + x1, y0 + y1, 0), 0))
    for i in range(1, sides - 1, 2):
        points = [(*ring[0], -height)] + [(*ring[j], -height) for j in range(i, i + 3)]
        quads.append(quad(points, (0, 0, -1), 0))
    return quads
