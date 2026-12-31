"""A car body as one smooth closed surface that lines are drawn on.

A design gives a function `shape(x, y, z)` that is below 0 inside the body and
above 0 outside, made of soft corners (`smax`, `smin`), so that the paint
mirrors cleanly. `Skin` finds the surface by looking outward from a spine
through the car, and cuts it along lines drawn from the side, from above or
around the ends: doors, windows, lamps and wheel arches get exact edges on the
smooth surface, however few triangles there are.

Metres, x to the right, y ahead, z up from the ground. Only the right half is
made; `Mesh.mirrored` adds the left.
"""
import numpy as np
import shapely
from mathutils.geometry import delaunay_2d_cdt
from scipy.spatial import cKDTree
from shapely.geometry import LineString, Polygon

FAN, ROUND = 0.75, 0.8  # metres of surface per radian, about
SCALE = {end: np.array([57.0, 1.0]) for end in ('nose', 'tail')}  # degrees to a metre there


def smax(a, b, k):
    """The larger, with a round corner of about 2.5 k."""
    return np.logaddexp(a / k, b / k) * k


def smin(a, b, k):
    return -smax(-a, -b, k)


def ramp(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * t * (t * (t * 6 - 15) + 10)


def hill(x, width):
    return np.exp(-(x / width) ** 2)


def root(shape, start, way, far=2.2):
    """Where rays from inside leave the body."""
    low, high = np.zeros(len(start)), np.full(len(start), far)
    # Outside for good from the first step outside.
    steps = np.linspace(0, far, 45)
    inside = np.ones(len(start), bool)
    for a, b in zip(steps, steps[1:]):
        out = shape(*(start + way * b).T) > 0
        first = inside & out
        low[first], high[first] = a, b
        inside &= ~out
    for _ in range(32):
        mid = (low + high) / 2
        out = shape(*(start + way * mid[:, None]).T) > 0
        high = np.where(out, mid, high)
        low = np.where(out, low, mid)
    return start + way * high[:, None]


def scaled(shape, view, back=False):
    """A shape with metres for degrees, or back."""
    factor = SCALE.get(view, np.ones(2))
    return shapely.transform(shape, lambda p: p * factor if back else p / factor)


def densify(points, step, closed):
    line = LineString([*points, points[0]] if closed else points)
    corners = np.array(line.segmentize(step).coords)
    return corners[:-1] if closed else corners


class Mesh:
    """Triangles by material: corners, their normals and how lit they are (0 to
    1), three to a triangle."""

    def __init__(self):
        self.parts = {}

    def add(self, material, corners, normals=None, shade=None):
        corners = np.asarray(corners, float).reshape(-1, 3, 3)
        if normals is None:
            normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
            normals = np.repeat(normals[:, None], 3, 1)
        shade = np.ones(corners.shape[:2]) if shade is None else np.array(shade, float)
        normals = np.array(normals, float).reshape(-1, 3, 3)
        face = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        size = np.linalg.norm(normals, axis=2, keepdims=True)
        normals = np.where(size > 1e-6, normals / np.maximum(size, 1e-12),
                           face[:, None] / np.maximum(np.linalg.norm(face, axis=1), 1e-12)[:, None, None])
        good = np.linalg.norm(face, axis=1) > 1e-9
        corners, normals, shade, face = corners[good], normals[good], shade[good], face[good]
        # Triangles turn the way their normals point.
        wrong = (face * normals.sum(1)).sum(1) < 0
        corners[wrong] = corners[wrong][:, [0, 2, 1]]
        normals[wrong] = normals[wrong][:, [0, 2, 1]]
        shade[wrong] = shade[wrong][:, [0, 2, 1]]
        self.parts.setdefault(material, []).append((corners, normals, shade))

    def merge(self, other, move=lambda p: p, turn=lambda n: n):
        for material, pieces in other.parts.items():
            for corners, normals, shade in pieces:
                self.add(material, move(corners), turn(normals), shade)

    def mirrored(self):
        both = Mesh()
        flip = np.array([-1.0, 1, 1])
        both.merge(self)
        both.merge(self, lambda p: p * flip, lambda n: n * flip)
        return both

    def triangles(self):
        return sum(len(c) for pieces in self.parts.values() for c, *_ in pieces)


class Skin:
    def __init__(self, shape, spine, height, step, fine, low=(0.9, 1.0)):
        """`spine`: its back and front end; `step`: metres between points on
        plain panels, `fine`: along drawn lines; `low`: where the windscreen
        and the rear window begin."""
        self.shape, self.back, self.front, self.height = shape, *spine, height
        self.step, self.fine, self.low = step, fine, low
        self.lines, self.areas, self.soft = [], [], 0.0095

    # From the flat sheet to the surface and back.
    def lift(self, flat):
        a, b = flat[:, 0], flat[:, 1] / ROUND
        y = np.clip(a, self.back, self.front)
        turn = (a - y) / FAN
        start = np.stack([0 * a, y, 0 * a + self.height], 1)
        way = np.stack([np.sin(b) * np.cos(turn), np.sin(b) * np.sin(turn), np.cos(b)], 1)
        return root(self.shape, start, way)

    def flat(self, p):
        x, y, z = p.T
        middle = np.clip(y, self.back, self.front)
        turn = np.arctan2(y - middle, np.maximum(x, 0))
        out = np.hypot(x, y - middle)
        return np.stack([middle + turn * FAN, np.arctan2(out, z - self.height) * ROUND], 1)

    def normal(self, p):
        e = 5e-4
        axes = np.eye(3) * e
        n = np.stack([self.shape(*(p + d).T) - self.shape(*(p - d).T) for d in axes], 1)
        return n / np.linalg.norm(n, axis=1, keepdims=True)

    # Ways to look at the car when drawing on it.
    def seen(self, view, points):
        """Surface points of 2D points in a view."""
        u, v = np.asarray(points, float).T
        o = np.zeros_like(u)
        if view == 'side':  # y, z
            return root(self.shape, np.stack([o, u, v], 1), np.array([[1.0, 0, 0]]))
        if view == 'top':  # x, y
            return root(self.shape, np.stack([u, v, o + self.height], 1), np.array([[0, 0, 1.0]]))
        if view in ('ahead', 'behind'):  # x, z of the windscreen and rear window
            sign = 1.0 if view == 'ahead' else -1.0
            # From inside the cabin, and near enough in a long car.
            y = max(-0.35, self.front - 1.9, self.back) if view == 'ahead' else min(-0.35, self.back + 1.3)
            return root(self.shape, np.stack([u, o + y, v], 1), np.array([[0, sign, 0]]))
        # 'nose', 'tail': degrees from straight ahead (or back), z
        end, sign = (self.front, 1.0) if view == 'nose' else (self.back, -1.0)
        r = np.radians(u)
        way = np.stack([np.sin(r), sign * np.cos(r), o], 1)
        return root(self.shape, np.stack([o, o + end, v], 1), way)

    def project(self, view, p, n):
        """Where a view shows surface points, and whether it sees them."""
        x, y, z = p.T
        if view == 'side':
            return np.stack([y, z], 1), n[:, 0] > 0.45
        if view == 'top':
            return np.stack([x, y], 1), n[:, 2] > 0.45
        if view == 'ahead':
            return np.stack([x, z], 1), (n[:, 1] > 0.25) & (z > self.low[0])
        if view == 'behind':
            return np.stack([x, z], 1), (n[:, 1] < -0.25) & (z > self.low[1])
        end, sign = (self.front, 1.0) if view == 'nose' else (self.back, -1.0)
        turn = np.degrees(np.arctan2(x, (y - end) * sign))
        return np.stack([turn, z], 1), (y - end) * sign > -0.02

    def line(self, view, points, closed=False):
        """A line that points of the mesh follow, such as a crease."""
        step = SCALE.get(view, 1)
        dense = densify(np.asarray(points, float) / step, self.fine, closed) * step
        self.lines.append((self.flat(self.seen(view, dense)), closed))

    def frame(self, view, polygon, *steps):
        """Lines round a window a few centimetres out, so that the tight bend
        beside it is even. Not under it, where the body goes on."""
        for step in steps:
            ring = np.array(polygon.buffer(step, 6).exterior.coords)
            low = polygon.bounds[1] + 0.02
            high = LineString(ring).intersection(shapely.box(0.02, low, 9, 9))
            for one in getattr(high, 'geoms', [high]):
                self.line(view, one.coords)

    def area(self, name, view, polygon):
        """A part of the surface: `polygon` is a shapely shape or points. The
        first area that holds a triangle takes it."""
        if not hasattr(polygon, 'geom_type'):
            polygon = Polygon(polygon)
        for one in getattr(polygon, 'geoms', [polygon]):
            for ring in [one.exterior, *one.interiors]:
                self.line(view, list(ring.coords)[:-1], True)
        self.areas.append((name, view, polygon))

    def gap(self, view, line, cut=None):
        """A gap between panels along a line, and the paint darkening to it."""
        line = scaled(line, view)
        cut = scaled(cut, view) if cut else shapely.Polygon()
        self.area('gap', view, scaled(line.buffer(0.0026).difference(cut), view, True))
        edge = scaled(line.buffer(0.0026 + self.soft).difference(cut), view, True)
        for one in getattr(edge, 'geoms', [edge]):
            for ring in [one.exterior, *one.interiors]:
                self.line(view, list(ring.coords)[:-1], True)

    def cut(self, bottom):
        """Triangles by area name, down to the height `bottom`."""
        self.bottom, high = bottom, 2.4 * ROUND
        low_a, high_a = self.back - np.pi / 2 * FAN, self.front + np.pi / 2 * FAN
        n = int((high_a - low_a) / self.step) + 1
        m = int(high / self.step) + 1
        a, b = np.meshgrid(np.linspace(low_a, high_a, n), np.linspace(0, high, m))
        # Fewer where the ends' fans meet in a point.
        grid = np.stack([a.ravel(), b.ravel()], 1)
        inner = grid[(grid[:, 1] > 0) & (grid[:, 0] > low_a) & (grid[:, 0] < high_a)]
        ends = (inner[:, 0] < self.back) | (inner[:, 0] > self.front)
        order = np.round((inner[:, 0] - low_a) / self.step).astype(int)
        tight = np.sin(np.minimum(inner[:, 1] / ROUND, np.pi / 2))
        every = np.where(tight < 0.2, 6, np.where(tight < 0.45, 3, np.where(tight < 0.75, 2, 1)))
        inner = inner[~ends | (order % every == 0)]
        drawn = np.concatenate([line for line, _ in self.lines]) if self.lines else np.zeros((0, 2))
        if len(drawn):
            inner = inner[cKDTree(drawn).query(inner)[0] > self.step * 0.42]
        edge = np.concatenate([
            np.stack([np.linspace(low_a, high_a, n), np.zeros(n)], 1),
            np.stack([np.full(m, high_a), np.linspace(0, high, m)], 1)[1:],
            np.stack([np.linspace(high_a, low_a, n), np.full(n, high)], 1)[1:],
            np.stack([np.full(m, low_a), np.linspace(high, 0, m)], 1)[1:-1],
        ])
        points, edges = [edge, inner], [(i, (i + 1) % len(edge)) for i in range(len(edge))]
        count = len(edge) + len(inner)
        for line, closed in self.lines:
            line = np.clip(line, [low_a, 0], [high_a, high])
            points.append(line)
            k = len(line)
            edges += [(count + i, count + (i + 1) % k) for i in range(k if closed else k - 1)]
            count += k
        points = np.concatenate(points)
        out, _, faces, *_ = delaunay_2d_cdt([tuple(p) for p in points], edges, [], 0, 1e-7)
        flat, faces = np.array([tuple(p) for p in out]), np.array(faces)
        place = self.lift(flat)
        self.place, self.normals, self.faces = place, self.normal(place), faces
        middle = self.lift(flat[faces].mean(1))
        kept = middle[:, 2] > bottom
        names = np.full(len(faces), '', object)
        names[~kept] = None
        facing = self.normal(middle)
        for name, view, polygon in self.areas:
            seen, may = self.project(view, middle, facing)
            inside = shapely.contains_xy(polygon, seen[:, 0], seen[:, 1]) & may
            names[inside & (names == '')] = name
        self.names = names
        # Darker near the ground, which hides half the sky, and beside a gap: a gap by itself is thinner than a pixel from a
        # few steps away, and would be drawn as dots.
        self.shade = 0.55 + 0.45 * ramp(place[:, 2], 0.05, 0.75)
        for name, view, polygon in self.areas:
            if name == 'gap':
                seen, may = self.project(view, place, self.normals)
                away = shapely.distance(shapely.points(seen / SCALE.get(view, 1)), scaled(polygon, view))
                self.shade = np.where(may, np.minimum(self.shade, 0.42 + 0.58 * ramp(away, 0, self.soft)), self.shade)
        return names

    def corners(self, name, sink=0.0):
        faces = self.faces[self.names == name]
        return (self.place - self.normals * sink)[faces], self.normals[faces], self.shade[faces]

    def rim(self, name, sink, start=0.0):
        """Walls down from the edge of an area, for one that lies deeper."""
        faces = self.faces[self.names == name]
        edges = np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]])
        whole = np.sort(edges, axis=1)
        _, index, count = np.unique(whole, axis=0, return_index=True, return_counts=True)
        edges = edges[index[count == 1]]
        # Not along the middle of the car, where the other half goes on.
        p = self.place[edges]
        edges = edges[(p[..., 0] > 1e-6).any(1) & (p[..., 2] > self.bottom + 2e-3).any(1)]
        p, n = self.place[edges], self.normals[edges]
        top, low = p - n * start, p - n * sink
        quads = np.concatenate([
            np.stack([top[:, 0], top[:, 1], low[:, 1]], 1),
            np.stack([top[:, 0], low[:, 1], low[:, 0]], 1),
        ])
        # Facing the inside of the area.
        centre = np.zeros_like(p[:, 0])
        owner = {}
        for f in faces:
            for i in range(3):
                owner[tuple(sorted((f[i], f[(i + 1) % 3])))] = f
        for i, e in enumerate(np.sort(edges, axis=1)):
            centre[i] = self.place[owner[tuple(e)]].mean(0)
        along = p[:, 1] - p[:, 0]
        way = np.cross(along, n[:, 0])
        way *= np.sign(((centre - p[:, 0]) * way).sum(1))[:, None]
        return quads, np.repeat(np.concatenate([way, way])[:, None], 3, 1)
