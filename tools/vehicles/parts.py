"""Wheels, lamps, seats and other things that go on a car body."""
import numpy as np
import shapely
import shapely.affinity
from mathutils.geometry import delaunay_2d_cdt
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from skin import Mesh

X = np.array([1.0, 0, 0])


def turned(mesh, matrix, move=(0, 0, 0)):
    """A copy that is turned by a 3x3 matrix, then moved."""
    out, matrix = Mesh(), np.asarray(matrix, float)
    normal = np.linalg.inv(matrix).T
    out.merge(mesh, lambda p: p @ matrix.T + np.asarray(move), lambda n: n @ normal.T)
    return out


def about(axis, degrees):
    c, s = np.cos(np.radians(degrees)), np.sin(np.radians(degrees))
    return np.array({
        'x': [[1, 0, 0], [0, c, -s], [0, s, c]],
        'y': [[c, 0, s], [0, 1, 0], [-s, 0, c]],
        'z': [[c, -s, 0], [s, c, 0], [0, 0, 1]],
    }[axis])


def sheet(mesh, material, points, closed=(False, False), sharp=40):
    """A net of points (rows, columns, 3), smooth but for folds over `sharp`
    degrees. Turned outward by its caller's order of points."""
    p = np.asarray(points, float)
    if closed[0]:
        p = np.concatenate([p, p[:1]])
    if closed[1]:
        p = np.concatenate([p, p[:, :1]], 1)
    a, b, c, d = p[:-1, :-1], p[:-1, 1:], p[1:, 1:], p[1:, :-1]
    face = np.cross(c - a, d - b)
    size = np.linalg.norm(face, axis=2, keepdims=True)
    unit = face / np.maximum(size, 1e-12)
    rows, columns = face.shape[:2]

    def corner(di, dj):
        total = np.zeros_like(face)
        for i in (0, di):
            for j in (0, dj):
                r, k = np.arange(rows) + i, np.arange(columns) + j
                r = r % rows if closed[0] else np.clip(r, 0, rows - 1)
                k = k % columns if closed[1] else np.clip(k, 0, columns - 1)
                other, weight = unit[r][:, k], face[r][:, k]
                near = (other * unit).sum(2, keepdims=True) > np.cos(np.radians(sharp))
                total += weight * near
        return np.where(np.linalg.norm(total, axis=2, keepdims=True) > 1e-12, total, face)

    na, nb, nc, nd = corner(-1, -1), corner(-1, 1), corner(1, 1), corner(1, -1)
    mesh.add(material, np.stack([a, b, c], 2), np.stack([na, nb, nc], 2))
    mesh.add(material, np.stack([a, c, d], 2), np.stack([na, nc, nd], 2))


def lathe(mesh, material, profile, sides, sharp=40, axis=X):
    """Turn (along, radius) points around an axis through 0."""
    t = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    along, r = np.asarray(profile, float).T
    u, v = np.cross(axis, [0, 0, 1.0]) if abs(axis[2]) < 0.9 else np.array([1.0, 0, 0]), None
    v = np.cross(axis, u)
    ring = np.cos(t)[:, None] * u + np.sin(t)[:, None] * v
    net = along[:, None, None] * axis + r[:, None, None] * ring
    sheet(mesh, material, net, (False, True), sharp)


def tube(mesh, material, path, radius, sides=8, closed=False, flat=1.0):
    path = np.asarray(path, float)
    along = np.gradient(path, axis=0)
    if closed:
        along = np.roll(path, -1, 0) - np.roll(path, 1, 0)
    along /= np.linalg.norm(along, axis=1, keepdims=True)
    side = np.cross(along, [0, 0, 1.0])
    side = np.where(np.linalg.norm(side, axis=1, keepdims=True) < 1e-6, X, side)
    side /= np.linalg.norm(side, axis=1, keepdims=True)
    up = np.cross(side, along)
    t = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    radius = np.broadcast_to(radius, len(path))[:, None, None]
    net = path[:, None] + radius * (np.cos(t)[:, None] * side[:, None] * flat + np.sin(t)[:, None] * up[:, None])
    sheet(mesh, material, net, (closed, True))
    if not closed:
        for end in (0, -1):
            ring = net[end]
            fan = np.stack([np.repeat(path[end][None], sides, 0), ring, np.roll(ring, -1, 0)], 1)
            way = along[end] * (1 if end else -1)
            mesh.add(material, fan, np.broadcast_to(way, fan.shape))


def block(mesh, material, size, at=(0, 0, 0), round_=0.02, turn=None, bulge=0.0, n=2):
    """A box with round edges, a little swollen like upholstery."""
    size, one = np.asarray(size, float) / 2, Mesh()
    r = min(round_, size.min() * 0.98)
    inner = size - r
    grid = np.concatenate([-1 + np.linspace(0, 1, n) * 0.5, 0.5 + np.linspace(0, 1, n) * 0.5]) if r else np.array([-1, 1.0])
    # Points of a cube, its rim pushed onto quarter circles.
    for axis in range(3):
        for sign in (-1, 1):
            a, b = np.meshgrid(grid, grid, indexing='ij')
            cube = np.zeros(a.shape + (3,))
            cube[..., axis] = sign
            cube[..., (axis + 1) % 3], cube[..., (axis + 2) % 3] = a, b * sign
            edge = np.clip((np.abs(cube) - 0.5) / 0.5, 0, 1) * np.sign(cube)
            way = np.where(np.abs(cube) >= 0.5, np.tan(edge * np.pi / 4), 0)
            way[..., axis] = sign
            unit = way / np.linalg.norm(way, axis=2, keepdims=True)
            place = np.sign(cube) * inner + unit * r
            if bulge:
                swell = np.prod(1 - (np.delete(place, axis, 2) / np.delete(size, axis)) ** 2, axis=2)
                place[..., axis] += sign * bulge * swell
            a, b, c, d = place[:-1, :-1], place[1:, :-1], place[1:, 1:], place[:-1, 1:]
            na, nb, nc, nd = unit[:-1, :-1], unit[1:, :-1], unit[1:, 1:], unit[:-1, 1:]
            one.add(material, np.stack([a, b, c], 2), np.stack([na, nb, nc], 2))
            one.add(material, np.stack([a, c, d], 2), np.stack([na, nc, nd], 2))
    mesh.merge(turned(one, np.eye(3) if turn is None else turn, at))


def spokes(mesh, rim, near, pairs, spread, wide):
    """Pairs of spokes (or single ones, with no spread) from the hub to the
    lip."""
    steps = np.linspace(0, 1, 9 if near == 0 else 4)
    for spoke in range(pairs):
        for half in (-1, 1) if spread else (0,):
            rows = []
            for t in steps:
                r = 0.045 + (rim - 0.020 - 0.045) * t
                middle = np.radians(spoke * 360 / pairs + half * (spread * t ** 0.8 + 2.0))
                w = (0.017 - 0.006 * t + 0.010 * (1 - t) ** 3 + 0.007 * t ** 6) * wide
                face = 0.082 + 0.014 * t ** 2 - 0.020 * (1 - t) ** 2 + 0.004
                u = np.array([0, np.cos(middle), np.sin(middle)])
                v = np.array([0, -np.sin(middle), np.cos(middle)])
                # From the back edge over the face to the other back edge.
                edge = [(-1.15, -0.034), (-1.0, -0.006), (-0.72, 0.0), (0.72, 0.0), (1.0, -0.006), (1.15, -0.034)]
                if near:
                    edge = [(-1.1, -0.03), (-0.9, 0), (0.9, 0), (1.1, -0.03)]
                rows.append([u * r + v * w * s + X * (face + d) for s, d in edge])
            rows = np.array(rows)
            if near:
                sheet(mesh, 'rim', rows)
            else:
                sheet(mesh, 'barrel', rows[:, :2])
                sheet(mesh, 'rim', rows[:, 1:5])
                sheet(mesh, 'barrel', rows[:, 4:])


def steel(mesh, rim, near):
    """A pressed steel wheel: a dish with round holes."""
    dish = lambda r: np.interp(r, [0, 0.10, 0.135, rim - 0.05, rim - 0.02], [0.03, 0.03, 0.062, 0.050, 0.07])
    holes = [Point(np.cos(a) * rim * 0.72, np.sin(a) * rim * 0.72).buffer(rim * 0.115, 5)
             for a in np.linspace(0, 2 * np.pi, 10, endpoint=False)]
    shape = Point(0, 0).buffer(rim - 0.018, 10).difference(unary_union(holes))

    def place(p):
        r = np.hypot(*p.T)
        slope = (dish(r + 2e-3) - dish(r - 2e-3)) / 4e-3
        way = p / np.maximum(r, 1e-6)[:, None] * -slope[:, None]
        n = np.stack([np.ones(len(p)), *way.T], 1)
        return np.stack([dish(r), *p.T], 1), n / np.linalg.norm(n, axis=1, keepdims=True)
    cut_out(mesh, 'steel', shape, place, 0.03 if near == 0 else 0.07)
    if near == 0:
        for hole in holes:
            ring = np.array(hole.exterior.coords)[:-1]
            top = place(ring)[0]
            sheet(mesh, 'steel', np.stack([top, top - X * 0.012]), (False, True))


def wheel(radius, near, style='pairs'):
    """A right-hand wheel around its hub, its face towards +x."""
    out = Mesh()
    if near == 2:
        lathe(out, 'tyre', [(-0.10, 0.2), (-0.10, radius), (0.10, radius), (0.10, 0.235)], 14)
        lathe(out, 'steel' if style == 'steel' else 'rim', [(0.10, 0.235), (0.075, 0.0)], 14)
        return out
    sides = 48 if near == 0 else 24
    rim = radius * 0.75
    # The tyre, with four grooves.
    shoulder = [(0.098, rim - 0.004), (0.110, rim + 0.012), (0.1155, rim + 0.040), (0.112, radius - 0.030),
                (0.103, radius - 0.010), (0.090, radius - 0.002)]
    tread = [(x + dx, radius - d) for x in (0.055, 0.018, -0.018, -0.055)
             for dx, d in ((0.005, 0), (0.004, 0.008), (-0.004, 0.008), (-0.005, 0))] if near == 0 else []
    back = [(-x, r) for x, r in reversed(shoulder)]
    lathe(out, 'tyre', shoulder + tread + back, sides, 50)
    # The barrel and its lip.
    lathe(out, 'rim', [(0.098, rim - 0.004), (0.104, rim - 0.006), (0.102, rim - 0.016), (0.088, rim - 0.022)], sides)
    lathe(out, 'barrel', [(0.088, rim - 0.022), (0.03, rim - 0.040), (-0.098, rim - 0.022)], sides)
    lathe(out, 'dark', [(-0.05, rim - 0.03), (-0.05, 0.02)], sides)
    # Brake disc.
    disc = radius * 0.50
    lathe(out, 'disc', [(-0.02, 0.085), (0.0, 0.085), (0.0, disc), (-0.024, disc)], sides)
    lathe(out, 'dark', [(0.0, 0.085), (0.035, 0.078), (0.035, 0.0)], sides // 2)
    if style == 'steel':
        steel(out, rim, near)
    else:
        spokes(out, rim, near, *{'pairs': (5, 15.0, 1.0), 'broad': (6, 0, 2.1), 'thin': (10, 5.0, 0.62),
                                 'many': (9, 0, 1.25)}[style])
    lathe(out, 'rim', [(0.03, 0.062), (0.066, 0.060), (0.071, 0.054), (0.071, 0.034), (0.074, 0.031)], sides // 2)
    lathe(out, 'gloss', [(0.074, 0.031), (0.076, 0.027), (0.077, 0.0)], sides // 2)
    if near == 0:
        for bolt in range(5):
            a = np.radians(bolt * 72 + 36)
            nut = Mesh()
            lathe(nut, 'chrome', [(0.0, 0.0075), (0.008, 0.007), (0.009, 0.0)], 6, 20)
            out.merge(turned(nut, np.eye(3), (0.069, np.cos(a) * 0.0445, np.sin(a) * 0.0445)))
    return out


def caliper(size=1.0):
    out, t = Mesh(), np.radians(np.linspace(-32, 32, 9))
    rows = []
    for a in t:
        u = np.array([0, -np.cos(a), np.sin(a)])
        rows.append([u * r * size + X * x for x, r in
                     [(-0.03, 0.175), (-0.03, 0.105), (0.022, 0.105), (0.028, 0.115), (0.028, 0.168), (0.020, 0.178)]])
    sheet(out, 'caliper', np.array(rows), (False, True))
    return out


def seat(back=24):
    """A front seat; 0 is the middle of the cushion's lower back edge."""
    out, lean = Mesh(), about('x', back)
    block(out, 'leather', (0.42, 0.50, 0.13), (0, 0.24, 0.065), 0.05, about('x', 6), 0.012)
    for side in (-1, 1):
        block(out, 'leather', (0.075, 0.46, 0.17), (side * 0.215, 0.22, 0.085), 0.035, about('x', 6))
    whole = Mesh()
    block(whole, 'leather', (0.40, 0.11, 0.60), (0, 0, 0.30), 0.05, None, 0.014)
    for side in (-1, 1):
        block(whole, 'leather', (0.08, 0.16, 0.50), (side * 0.205, 0.025, 0.29), 0.035, about('z', side * 14))
    block(whole, 'leather', (0.26, 0.09, 0.17), (0, 0.01, 0.715), 0.04, None, 0.008)
    for side in (-1, 1):
        tube(whole, 'chrome', [(side * 0.05, 0, 0.58), (side * 0.05, 0, 0.66)], 0.006, 6)
    out.merge(turned(whole, lean, (0, 0.0, 0.10)))
    return out


def bench():
    out = Mesh()
    block(out, 'leather', (1.22, 0.50, 0.15), (0, 0.24, 0.075), 0.05, about('x', 6), 0.012)
    whole = Mesh()
    for side in (-1, 1):
        block(whole, 'leather', (0.60, 0.13, 0.58), (side * 0.31, 0, 0.29), 0.05, None, 0.014)
        block(whole, 'leather', (0.26, 0.09, 0.13), (side * 0.33, 0, 0.62), 0.04)
    out.merge(turned(whole, about('x', 26), (0, 0, 0.10)))
    return out


def steering_wheel():
    """Around 0, its face towards -y before it is tilted."""
    out, t = Mesh(), np.linspace(0, 2 * np.pi, 36, endpoint=False)
    ring = np.stack([np.cos(t) * 0.18, 0 * t, np.sin(t) * 0.175], 1)
    tube(out, 'leather', ring, 0.0145, 8, True)
    block(out, 'leather', (0.15, 0.05, 0.11), (0, 0.02, 0), 0.03)
    for a in (0, 180, 270):
        way = np.array([np.cos(np.radians(a)), 0, np.sin(np.radians(a))])
        tube(out, 'satin', [way * 0.05 + [0, 0.015, 0], way * 0.17], 0.012, 6, flat=1.3)
    tube(out, 'black', [(0, 0.03, 0), (0, 0.3, 0)], 0.03, 8)
    return out


def mirror(near):
    """The right door mirror; 0 is where its foot meets the door."""
    out = Mesh()
    t = np.linspace(0, np.pi, 12 if near == 0 else 7)
    u = np.linspace(0, 2 * np.pi, 24 if near == 0 else 10, endpoint=False)
    # A squarish egg, cut open at the back.
    power = lambda v: np.sign(v) * np.abs(v) ** 0.6
    rows = [[(0.165 + 0.118 * power(np.cos(b)) * power(np.sin(a)) ** 0.8,
              0.0 + 0.085 * np.cos(a) if np.cos(a) > 0 else 0.03 * np.cos(a),
              0.075 + 0.072 * power(np.sin(b)) * power(np.sin(a)) ** 0.8 + 0.006 * np.cos(b)) for b in u]
            for a in t[t < np.pi * 0.62]]
    sheet(out, 'paint', np.array(rows), (False, True))
    edge = np.array(rows[-1])
    middle = edge.mean(0)
    inner = middle + (edge - middle) * 0.94
    sheet(out, 'black', np.array([edge, edge + [0, -0.012, 0], inner + [0, -0.012, 0], inner]), (False, True), 30)
    fan = np.stack([np.repeat(middle[None], len(u), 0), inner, np.roll(inner, -1, 0)], 1)
    out.add('mirror', fan, np.broadcast_to([0, -1.0, 0], fan.shape))
    tube(out, 'gloss', [(-0.03, 0.0, -0.005), (0.04, 0.0, 0.0), (0.10, 0.005, 0.02)], [0.028, 0.024, 0.022], 8, flat=1.5)
    return out


def handle():
    """A door handle along y, its middle at 0, out towards +x."""
    out = Mesh()
    t = np.linspace(-1, 1, 11)
    path = np.stack([0.024 - 0.030 * np.abs(t) ** 5, t * 0.095, 0 * t], 1)
    tube(out, 'paint', path, 0.0095 - 0.002 * np.abs(t) ** 4, 8, flat=0.9)
    return out


def strip(skin, mesh, material, view, line, sink, radius, sides=6, flat=1.0):
    """A bar along a line on the surface, `sink` metres in."""
    p = skin.seen(view, line)
    tube(mesh, material, p - skin.normal(p) * sink, radius, sides, flat=flat)


def flare(skin, hub, arch, power, low):
    """Even lines where a square wing rises round a wheel arch."""
    t = np.linspace(0, np.pi, 40)
    ring = np.stack([np.cos(t), np.sin(t)], 1)
    ring /= (np.abs(ring) ** power).sum(1)[:, None] ** (1 / power)
    for out in (0.055, 0.07, 0.085, 0.105, 0.125):
        line = ring * (arch + out) + hub
        skin.line('side', line[line[:, 1] > low])


def ahead(end=1):
    """Turns what faces +x to face forward (or back)."""
    return np.array([[0.0, -end, 0], [end, 0, 0], [0, 0, 1]])


def projector(skin, out, view, at, yaw=0.0, tilt=0.0, size=1.0, sink=0.036):
    """A round lamp behind the lens of the headlamp, turned outward by `yaw` and
    up by `tilt` degrees."""
    p, one = skin.seen(view, [at]), Mesh()
    lathe(one, 'chrome', [(-0.02, 0.012), (0.0, 0.024), (0.003, 0.0255), (0.0, 0.027), (-0.02, 0.027)], 20)
    lathe(one, 'screen', [(-0.02, 0.022), (-0.008, 0.021), (0.0, 0.015), (0.004, 0.0)], 20)
    way = about('z', -yaw) @ about('x', tilt) @ ahead() * size
    out.merge(turned(one, way, (p - skin.normal(p) * sink)[0]))


def exhaust(at, wide=1.4, size=1.0):
    pipe = Mesh()
    lathe(pipe, 'chrome', [(-0.12, 0.034), (0.0, 0.036), (0.002, 0.034), (0.0, 0.031), (-0.03, 0.030)], 20)
    lathe(pipe, 'dark', [(-0.03, 0.030), (-0.03, 0.0)], 20)
    return turned(pipe, np.array([[0, wide, 0], [-1, 0, 0], [0, 0, 1]]) * size, at)


def cut_out(mesh, material, shape, place, step=1.0):
    """A flat shapely shape as triangles; `place` gives the corners and normals
    of its 2D points."""
    for one in getattr(shape, 'geoms', [shape]):
        if one.is_empty or one.geom_type != 'Polygon':
            continue
        points, edges = [], []
        for ring in (one.exterior, *one.interiors):
            ring = np.array(ring.segmentize(step).coords)[:-1]
            first = len(points)
            points += [tuple(q) for q in ring]
            edges += [(first + i, first + (i + 1) % len(ring)) for i in range(len(ring))]
        a, b, c, d = one.bounds
        x, y = np.meshgrid(np.arange(a + step / 2, c, step), np.arange(b + step / 2, d, step))
        inside = shapely.contains_xy(one.buffer(-step * 0.3), x, y)
        points += list(zip(x[inside], y[inside]))
        flat, _, faces, *_ = delaunay_2d_cdt(points, edges, [], 0, 1e-7)
        flat, faces = np.array([tuple(q) for q in flat]), np.array(faces)
        middle = flat[faces].mean(1)
        faces = faces[shapely.contains_xy(one, middle[:, 0], middle[:, 1])]
        corners, normals = place(flat)
        mesh.add(material, corners[faces], normals[faces])


# Our own letters as pen strokes, 6 high.
STROKES = {
    'A': '00 04 16 36 44 40|02 42', 'B': '00 06 36 45 44 33 03|33 42 41 30 00', 'C': '45 36 16 05 01 10 30 41',
    'D': '00 06 26 44 42 20 00', 'E': '46 06 00 40|03 33', 'I': '00 06', 'L': '06 00 40',
    'M': '00 06 23 46 40', 'N': '00 06 40 46', 'O': '16 36 45 41 30 10 01 05 16', 'P': '00 06 36 45 44 33 03',
    'R': '00 06 36 45 44 33 03|23 40', 'S': '45 36 16 05 04 13 33 42 41 30 10 01', 'T': '06 46|26 20',
    'U': '06 01 10 30 41 46', 'W': '06 10 24 30 46', 'G': '45 36 16 05 01 10 30 41 43 23', 'H': '00 06|40 46|03 43',
    'K': '00 06|46 03 40', 'V': '06 20 46', 'X': '00 46|06 40', 'Y': '06 23 46|23 20', ' ': '', '-': '13 33', '.': '00 00.5',
    '0': '16 36 45 41 30 10 01 05 16', '1': '05 16 10', '2': '05 16 36 45 44 00 40', '3': '06 46 24 34 43 41 30 10 01',
    '4': '30 36 02 42', '5': '46 06 03 33 42 41 30 00', '6': '36 16 05 01 10 30 41 42 33 03', '7': '06 46 10',
    'Q': '16 36 45 41 30 10 01 05 16|23 40', '8': '13 33 44 45 36 16 05 04 13 02 01 10 30 41 42 33', '9': '10 30 41 45 36 16 05 04 13 43',
}


def lettering(text, height, pen=1.5, wide=1.0):
    """A text as a shapely shape with its middle at 0."""
    out, x = [], 0.0
    for letter in text:
        strokes = [[(float(q[0]) * wide, float(q[1:])) for q in line.split()] for line in STROKES[letter].split('|') if line]
        out += [shapely.affinity.translate(LineString(s).buffer(pen / 2, cap_style='square', join_style='mitre', mitre_limit=2), x)
                for s in strokes]
        x += max([q[0] for s in strokes for q in s], default=1.0) + pen + 0.8
    shape = unary_union(out)
    a, b, c, d = shape.bounds
    shape = shapely.affinity.translate(shape, -(a + c) / 2, -(b + d) / 2)
    return shapely.affinity.scale(shape, height / (d - b), height / (d - b), origin=(0, 0))


def sticker(skin, mesh, material, view, shape, at, lift=0.002, step=0.06):
    """A text or drawing in metres on the skin, its middle at `at`. From the
    side it goes on both sides, and reads right on each."""
    along, height = at
    reach = 1.0
    if view in ('nose', 'tail'):
        end = skin.front if view == 'nose' else skin.back
        reach = abs(skin.seen(view, [(0, height)])[0][1] - end) / 57.3
    for side in (1, -1) if view == 'side' else (1,):
        def place(p):
            # The skin has a right half only; from ahead, right is left.
            u = along + p[:, 0] * (-side if view == 'nose' else side)
            sign = np.full(len(p), side) if view == 'side' else np.where(u < 0, -1, 1)
            corners = skin.seen(view, np.stack([u if view == 'side' else np.abs(u) / reach, height + p[:, 1]], 1))
            normals, flip = skin.normal(corners), np.stack([sign, 0 * sign + 1, 0 * sign + 1], 1)
            return (corners + normals * lift) * flip, normals * flip
        cut_out(mesh, material, shape, place, step)
