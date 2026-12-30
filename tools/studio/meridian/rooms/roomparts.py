"""What detailed rooms are put together from: walls with openings, doors, lamps, and small things for offices."""

from roomkit import *

NAVY, OAK, CREAM, WHITE = '#1b3150', 'wood:#c9955c', '#efe8d8', '#f1efe8'
BRASS, STEEL, IRON, DARK = 'metal:#d9b36a:.8', 'metal:#cfd3d6:1', 'steel:#3b4046:1', 'smooth:#17191c:.8'
GLOW = 'glow:#fff4e0'
WALNUT, DARKWOOD, GILT, JADE = 'wood:#9a6238', 'wood:#6d4326', 'metal:#f0cc80:1', 'terrazzo:#2f5a4b'
SILL = 0.13  # a shell counts its heights from this far below the floor
SHELL, RUBBER, CHROME = 'smooth:#eef0ec:1', 'smooth:#2b3034:1', 'metal:#e4e0d8:1'
OPEN = []  # every hole in a wall: axis, where, from, to, bottom, top


def opening(axis, at_, u0, u1, z0, z1):
    OPEN.append((axis, at_, u0, u1, z0, z1))


def holes(axis, at_, a, b):
    return [o[2:] for o in OPEN if o[0] == axis and abs(o[1] - at_) < 0.24 and o[2] < b and o[3] > a]


def bands(axis, at_, a, b, look, walls, rail=OAK, skirting='wood:#7d5a38'):
    """One side of a room. walls: [(top, surface), ...] from the floor up; rails go where the surface changes."""
    gaps, low = holes(axis, at_, a, b), 0.0
    for top, mat in walls:
        cut = [(h[0], h[1], h[2], h[3]) for h in gaps]
        wall(axis, at_, a, b, low, top, mat, look, cut, step=0.42, col=False)
        low = top
    for a0, b0, c0, d0 in _solid_parts(gaps, a, b, walls[-1][0]):
        mid = at_ - look * 0.07
        solid(
            (mid, (a0 + b0) / 2, (c0 + d0) / 2) if axis == 'x' else ((a0 + b0) / 2, mid, (c0 + d0) / 2),
            (0.14, b0 - a0, d0 - c0) if axis == 'x' else (b0 - a0, 0.14, d0 - c0),
        )

    def strip(z, high, deep, mat):
        s = a
        for h in sorted(g for g in gaps if g[2] < z + high / 2 and g[3] > z - high / 2) + [(b, b)]:
            if h[0] - s > 0.02:
                m, w = (s + h[0]) / 2, h[0] - s
                c, q = at_ + look * deep / 2, ((deep, w, high) if axis == 'x' else (w, deep, high))
                box((c, m, z) if axis == 'x' else (m, c, z), q, mat, 0.006)
            s = max(s, h[1])

    if skirting:
        strip(0.06, 0.12, 0.02, skirting)
    if rail:
        for top, _ in walls[:-1]:
            strip(top, 0.07, 0.03, rail)


def _solid_parts(gaps, a, b, top):
    us = sorted({a, b, *(min(max(v, a), b) for g in gaps for v in g[:2])})
    for u, v in zip(us, us[1:]):
        low = 0
        for g in sorted((g for g in gaps if g[0] < (u + v) / 2 < g[1]), key=lambda g: g[2]):    # a window may sit over a door
            if g[2] > low + 0.05:
                yield u, v, low, g[2]
            low = max(low, g[3])
        if low < top - 0.05:
            yield u, v, low, top


def room(name, x0, y0, x1, y1, high, floor, walls, ceiling='ceiling:#f4f2ea', rail=OAK, skirting='wood:#7d5a38', sides='nsew'):
    walls = [(min(t, high), m) for t, m in walls] if isinstance(walls, list) else [(high, walls)]
    with into(name + '_shell'):
        slab(x0, x1, y0, y1, 0, floor, 1, step=0.42)
        if ceiling:
            slab(x0, x1, y0, y1, high, ceiling, -1, step=0.6, col=False)
        for side, (axis, at_, a, b, look) in dict(w=('x', x0, y0, y1, 1), e=('x', x1, y0, y1, -1), s=('y', y0, x0, x1, 1), n=('y', y1, x0, x1, -1)).items():
            if side in sides:
                bands(axis, at_, a, b, look, walls, rail, skirting)


def casing(axis, at_, u0, u1, high, thick=0.16, mat=OAK, wide=0.09, floor=None):
    """The lining of a doorway, and the frame round it on both sides."""

    def b(u, d, z, w, t, h):
        box((at_ + d, u, z) if axis == 'x' else (u, at_ + d, z), (t, w, h) if axis == 'x' else (w, t, h), mat, 0.006)

    for u in (u0 + 0.015, u1 - 0.015):
        b(u, 0, high / 2, 0.03, thick + 0.02, high)
    b((u0 + u1) / 2, 0, high - 0.015, u1 - u0, thick + 0.02, 0.03)
    for s in (-1, 1):
        d = s * (thick / 2 + 0.015)
        for u in (u0 - wide / 2 + 0.02, u1 + wide / 2 - 0.02):
            b(u, d, (high + wide) / 2, wide, 0.03, high + wide)
        b((u0 + u1) / 2, d, high + wide / 2 - 0.01, u1 - u0, 0.03, wide)
    w = u1 - u0
    if floor:
        slab(*((at_ - thick / 2, at_ + thick / 2, u0, u1) if axis == 'x' else (u0, u1, at_ - thick / 2, at_ + thick / 2)), 0.002, floor, step=2)
    else:
        box((at_, (u0 + u1) / 2, 0) if axis == 'x' else ((u0 + u1) / 2, at_, 0), (thick, w, 0.012) if axis == 'x' else (w, thick, 0.012), STEEL, 0.003)
    solid((at_, (u0 + u1) / 2, -0.06) if axis == 'x' else ((u0 + u1) / 2, at_, -0.06), (thick + 0.02, w, 0.12) if axis == 'x' else (w, thick + 0.02, 0.12))


def doorway(name, axis, at_, c, w, model, swing=90, double=False, thick=0.16, mat=OAK, trim=True, prompt='Open / close the door', floor=None):
    opening(axis, at_, c - w / 2, c + w / 2, 0, 2.32)
    if trim:
        with into('frames'):
            casing(axis, at_, c - w / 2, c + w / 2, 2.32, thick, mat, floor=floor)
    if not model:
        return
    p = lambda u: (at_, u, 0) if axis == 'x' else (u, at_, 0)
    turn = 90 if axis == 'x' else 0
    if double:
        door(name + '_a', model, p(c - w / 2), turn, swing, prompt=prompt, pair=name + '_b')
        door(name + '_b', model, p(c + w / 2), turn + 180, -swing, prompt=prompt)
    else:
        door(name, model, p(c - w / 2), turn, swing, prompt=prompt)


def window_in(axis, at_, u0, u1, z0, z1, look, deep=0.165, blind=0.4, frame='wood:#b98a56', bars=False):
    """The inside of a window of the shell: lining, sill, and blinds let down `blind` of the way. at_: the wall's inner face."""
    turn = {('y', 1): 180, ('y', -1): 0, ('x', 1): 90, ('x', -1): -90}[axis, look]  # -y is into the room
    c = ((u0 + u1) / 2, at_) if axis == 'y' else (at_, (u0 + u1) / 2)
    w, h = u1 - u0, z1 - z0
    with at(*c, z0, turn):
        for s in (-1, 1):
            box((s * (w / 2 - 0.012), deep / 2, h / 2), (0.024, deep, h), frame, 0.003)
            box((s * (w / 2 + 0.035), -0.012, h / 2), (0.09, 0.024, h + 0.16), frame, 0.006)
        box((0, deep / 2, h - 0.012), (w, deep, 0.024), frame, 0.003)
        box((0, -0.012, h + 0.035), (w + 0.16, 0.024, 0.09), frame, 0.006)
        box((0, deep / 2 - 0.05, 0.012), (w + 0.2, deep + 0.12, 0.035), frame, 0.008)
        if blind:
            box((0, 0.05, h - 0.05), (w - 0.06, 0.05, 0.05), 'smooth:#e6e0d2:1', 0.006)
            n = int(h * blind / 0.05)
            for k in range(n):
                box((0, 0.05, h - 0.1 - k * 0.05), (w - 0.07, 0.044, 0.003), 'smooth:#e6e0d2:1', 0, rot=(28, 0, 0))
            for s in (-0.3, 0.3):
                tube([(s * w, 0.05, h - 0.06), (s * w, 0.05, h - 0.1 - n * 0.05)], 0.003, 'smooth:#cfc8b8:1', 4)
        if bars:
            for k in range(int(w / 0.12)):
                x = -w / 2 + (k + 0.5) * w / int(w / 0.12)
                cyl((x, 0.11, h / 2), 0.011, h, IRON, seg=8)


# --- Doors: each is made once, at the origin with its hinge on the z axis, and reaches along +x --------------------


def leaf_wood(name, wide, high=2.28, glass=True, mat='wood:#b9854f'):
    with into(name):
        t, a, b = 0.045, 0.012, wide - 0.012
        if glass:
            for x0, x1, z0, z1 in ((a, b, 0.01, 1.05), (a, b, 1.95, high), (a, a + 0.16, 1.05, 1.95), (b - 0.16, b, 1.05, 1.95)):
                box(((x0 + x1) / 2, 0, (z0 + z1) / 2), (x1 - x0, t, z1 - z0), mat, 0.002)
            box(((a + b) / 2, 0, 1.5), (b - a - 0.3, 0.008, 0.92), 'glass:#b8cdd2:.10', 0)
            for s in (-1, 1):
                for x0, x1, z0, z1 in (
                    (a + 0.15, b - 0.15, 1.04, 1.07),
                    (a + 0.15, b - 0.15, 1.93, 1.96),
                    (a + 0.15, a + 0.18, 1.04, 1.96),
                    (b - 0.18, b - 0.15, 1.04, 1.96),
                ):
                    box(((x0 + x1) / 2, s * 0.024, (z0 + z1) / 2), (x1 - x0, 0.012, z1 - z0), 'wood:#7d5a38', 0.003)
        else:
            box(((a + b) / 2, 0, high / 2 + 0.005), (b - a, t, high - 0.01), mat, 0.003)
        for s in (-1, 1):
            box(((a + b) / 2, s * 0.024, 0.14), (b - a - 0.04, 0.003, 0.24), STEEL, 0)
            handle(b - 0.07, s)


def handle(x, s, z=1.02):
    box((x, s * 0.027, z), (0.045, 0.008, 0.2), STEEL, 0.003)
    tube([(x, s * 0.03, z + 0.03), (x, s * 0.075, z + 0.03), (x - 0.12, s * 0.075, z + 0.03)], 0.010, STEEL, 8)
    cyl((x, s * 0.034, z - 0.055), 0.012, 0.012, BRASS, 'y', 10)


def leaf_steel(name, wide, high=2.28, colour='#41566e'):
    m = f'steel:{colour}:1'
    with into(name):
        box((wide / 2, 0, high / 2 + 0.005), (wide - 0.024, 0.055, high - 0.01), m, 0.004)
        for s in (-1, 1):
            for z0, z1 in ((0.2, 1.0), (1.15, 2.1)):
                box((wide / 2, s * 0.029, (z0 + z1) / 2), (wide - 0.24, 0.008, z1 - z0), m, 0.004)
            box((wide / 2, s * 0.036, 1.62), (0.36, 0.012, 0.2), 'steel:#2b3a4b:1', 0.004)
            box((wide / 2, s * 0.040, 1.62), (0.28, 0.008, 0.12), 'gloss:#0f1418:1', 0)
            for k in range(6):
                for x in (0.05, wide - 0.05):
                    cyl((x, s * 0.03, 0.2 + k * 0.38), 0.011, 0.008, STEEL, 'y', 8)
            handle(wide - 0.09, s)
        box((wide - 0.14, -0.045, 1.25), (0.14, 0.03, 0.2), DARK, 0.006)
        box((wide - 0.14, -0.062, 1.30), (0.09, 0.004, 0.05), 'glow:#5fe08a', 0)


def leaf_glass(name, wide, high=2.28, mat='steel:#1d3557:1'):
    with into(name):
        a, b = 0.012, wide - 0.006
        for x0, x1, z0, z1 in (
            (a, b, 0.01, 0.24),
            (a, b, high - 0.1, high),
            (a, a + 0.08, 0.24, high - 0.1),
            (b - 0.08, b, 0.24, high - 0.1),
            (a, b, 0.98, 1.05),
        ):
            box(((x0 + x1) / 2, 0, (z0 + z1) / 2), (x1 - x0, 0.045, z1 - z0), mat, 0.004)
        box(((a + b) / 2, 0, 1.2), (b - a - 0.14, 0.010, high - 0.32), 'glass:#b8cdd2:.09', 0)
        for s in (-1, 1):
            tube([(b - 0.12, s * 0.022, 0.75), (b - 0.12, s * 0.075, 0.75), (b - 0.12, s * 0.075, 1.5), (b - 0.12, s * 0.022, 1.5)], 0.013, BRASS, 10)


def leaf_bars(name, wide, high=2.3):
    m = 'steel:#59626b:1'
    with into(name):
        for x in (0.03, wide - 0.03):
            box((x, 0, high / 2 + 0.02), (0.05, 0.05, high - 0.02), m, 0.005)
        for z in (0.06, 1.05, high - 0.02):
            box((wide / 2, 0, z), (wide - 0.06, 0.04, 0.055), m, 0.005)
        n = round((wide - 0.1) / 0.11)
        for k in range(1, n):
            cyl((0.03 + (wide - 0.06) * k / n, 0, high / 2 + 0.02), 0.012, high - 0.06, m, seg=8, bevel=0)
        box((wide - 0.12, 0, 1.05), (0.16, 0.075, 0.24), m, 0.008)
        for s in (-1, 1):
            cyl((wide - 0.12, s * 0.04, 1.07), 0.014, 0.008, BRASS, 'y', 10)


# --- Lamps --------------------------------------------------------------------------------------------------------


def panel(x, y, z, turn=0, wide=1.2, deep=0.6, power=60, name=None, strength=0.55, radius=5, bevel=0.004):
    """A light panel set in a ceiling at z. name: also a lamp in the game."""
    with at(x, y, z, turn):
        for s in (-1, 1):
            box((s * (wide / 2 - 0.015), 0, -0.012), (0.03, deep, 0.03), WHITE_, bevel)
            box((0, s * (deep / 2 - 0.015), -0.012), (wide, 0.03, 0.03), WHITE_, bevel)
        box((0, 0, -0.004), (wide - 0.05, deep - 0.05, 0.008), GLOW, 0)
        light((0, 0, -0.03), power, (wide - 0.1, deep - 0.1))
        if name:
            lamp(name, (0, 0, -0.25), radius=radius, strength=strength, power=0)


WHITE_ = 'smooth:#eceae2:1'


def tube_lamp(x, y, z, top, turn=0, length=1.5, power=60, name=None, strength=0.55, radius=5):
    """A tube on wires under a high ceiling."""
    with at(x, y, z, turn):
        box((0, 0, 0.035), (length, 0.12, 0.05), WHITE_, 0.008)
        for s in (-1, 1):
            cyl((0, s * 0.03, 0.0), 0.013, length - 0.08, GLOW, 'x', 8, 0)
            tube([(s * (length / 2 - 0.2), 0, 0.06), (s * (length / 2 - 0.2), 0, top - z)], 0.004, DARK, 5)
        light((0, 0, -0.03), power, (length, 0.1))
        if name:
            lamp(name, (0, 0, -0.2), radius=radius, strength=strength, power=0)


def spot(x, y, z, power=12):
    lathe([(0.055, -0.004), (0.06, -0.012), (0.05, -0.014), (0.045, 0.0)], WHITE_, 14, (x, y, z))
    lathe([(0, -0.003), (0.046, -0.003)][::-1], GLOW, 14, (x, y, z))
    if power:
        light((x, y, z - 0.03), power, (0.1, 0.1))


# --- Things ---------------------------------------------------------------------------------------------------------


def disc(name, c, r, face='-y', seg=40, edge=BRASS, thick=0.03):
    """The round picture inside a square one."""
    u0, v0, u1, v1 = rect(name)
    R = Matrix.Rotation(math.radians(-90), 4, 'X') if face == 'up' else Matrix.Rotation(math.radians(FACE[face]), 4, 'Z')
    with at(m=Matrix.Translation(c) @ R):
        p, uv = [(0, -thick, 0)], [((u0 + u1) / 2, (v0 + v1) / 2)]
        for k in range(seg):
            a = 2 * math.pi * k / seg
            x, z = math.cos(a), math.sin(a)
            p.append((r * x, -thick, r * z))
            uv.append(((u0 + u1) / 2 + (u1 - u0) * 0.485 * x, (v0 + v1) / 2 + (v1 - v0) * 0.485 * z))
        f = [[0, k + 1, (k + 1) % seg + 1] for k in range(seg)]
        emit(p, [(0, -1, 0)] * len(p), f, 'sign:' + SHEET['name'], uvs=[[uv[i] for i in q] for q in f])
        if edge:
            lathe([(r * 1.04, 0), (r * 1.04, thick + 0.008), (r * 0.995, thick + 0.008), (r * 0.995, thick)], edge, seg, axis='y', rot=(180, 0, 0))


def framed(name, x, y, z, w, face='-y', mat='wood:#5d4128', border=0.03):
    h = w / shape(name)
    with at(x, y, z, FACE[face]):
        for s in (-1, 1):
            box((s * (w / 2 + border / 2 - 0.004), -0.012, 0), (border, 0.024, h + 2 * border - 0.008), mat, 0.004)
            box((0, -0.012, s * (h / 2 + border / 2 - 0.004)), (w, 0.024, border), mat, 0.004)
        pic(name, (0, -0.008, 0), w, h)


def plate(name, x, y, z, w, face='-y'):
    with at(x, y, z, FACE[face]):
        box((0, -0.006, 0), (w + 0.02, 0.012, w / shape(name) + 0.02), STEEL, 0.003)
        pic(name, (0, -0.0135, 0), w)


def board(x, y, z, w, h, face='-y', mat='card:#c9a070', frame='wood:#8b633c'):
    with at(x, y, z, FACE[face]):
        box((0, -0.008, 0), (w, 0.016, h), mat, 0)
        for s in (-1, 1):
            box((s * w / 2, -0.014, 0), (0.035, 0.028, h + 0.035), frame, 0.004)
            box((0, -0.014, s * h / 2), (w, 0.028, 0.035), frame, 0.004)


def pinned(names, x, y, z, w, h, face='-y', each=0.21, seed=1):
    """Papers pinned on a board, not quite straight."""
    r = random.Random(seed)
    cols = max(1, int(w / (each * 1.25)))
    rows = max(1, int(h / (each * 1.62)))
    with at(x, y, z, FACE[face]):
        for k in range(cols * rows):
            n = names[(k * 5 + seed) % len(names)] if len(names) > 1 else names[0]
            u, v = (k % cols + 0.5) * w / cols - w / 2 + r.uniform(-0.02, 0.02), h / 2 - (k // cols + 0.5) * h / rows + r.uniform(-0.02, 0.02)
            s = min(each, h / rows * 0.92 * shape(n))
            pic(n, (u, -0.018 - 0.001 * (k % 3), v), s, tilt=r.uniform(-4, 4))
            cyl((u, -0.024, v + s / shape(n) / 2 - 0.02), 0.008, 0.012, ('gloss:#c22f28:1', 'gloss:#2c62b8:1', 'gloss:#e0b526:1')[k % 3], 'y', 8, 0)


def lockers(x, y, count, turn=0, wide=0.38, high=1.9, deep=0.48, colour='#5d7890', z=0, tag=True):
    m = f'steel:{colour}:1'
    with at(x, y, z, turn):
        w = count * wide
        box((0, 0, high / 2 + 0.05), (w, deep, high - 0.1), m, 0.004, col=True)
        box((0, 0.02, 0.05), (w - 0.04, deep - 0.06, 0.1), DARK, 0)
        for k in range(count):
            u = -w / 2 + (k + 0.5) * wide
            box((u, -deep / 2 - 0.006, high / 2 + 0.05), (wide - 0.016, 0.014, high - 0.14), m, 0.005)
            for j in range(5):
                box((u, -deep / 2 - 0.014, high - 0.16 - j * 0.035), (wide * 0.5, 0.004, 0.012), DARK, 0)
            box((u + wide * 0.34, -deep / 2 - 0.022, high * 0.52), (0.022, 0.02, 0.1), STEEL, 0.004)
            if tag:
                box((u - 0.02, -deep / 2 - 0.0145, high * 0.72), (0.09, 0.003, 0.035), 'smooth:#f3efe2:1', 0)


def bench(x, y, turn=0, wide=1.8, mat=OAK, back=True):
    """A slatted bench on cast iron legs."""
    with at(x, y, 0, turn):
        for k in range(4):
            box((0, -0.2 + k * 0.125, 0.45), (wide, 0.105, 0.035), mat, 0.008)
        if back:
            for k in range(3):
                box((0, 0.245 + k * 0.012, 0.6 + k * 0.125), (wide, 0.03, 0.105), mat, 0.008, rot=(-6, 0, 0))
        for s in (-1, 1):
            u = s * (wide / 2 - 0.18)
            tube([(u, -0.19, 0), (u, -0.17, 0.42), (u, 0.17, 0.42), (u, 0.21, 0)], 0.02, IRON, 8)
            if back:
                tube([(u, 0.19, 0.4), (u, 0.262, 0.6), (u, 0.29, 0.9)], 0.018, IRON, 8)
        solid((0, 0, 0.23), (wide, 0.5, 0.46))


def bin_(x, y, r=0.16, h=0.4, mat='steel:#3b4046:1'):
    lathe([(0, 0), (r * 0.85, 0), (r, h), (r + 0.01, h + 0.006), (r - 0.012, h), (r * 0.8, 0.03), (0, 0.03)], mat, 18, (x, y, 0))
    solid((x, y, h / 2), (2 * r, 2 * r, h))
    for k in range(6):
        a = k * 2.4
        q = r * 0.5 * (k % 3) / 2
        lathe(
            [(0, -0.045), (0.04, -0.02), (0.05, 0.01), (0.03, 0.04), (0, 0.045)],
            'paper:#f3efe6',
            6,
            (x + q * math.cos(a), y + q * math.sin(a), h - 0.08 + 0.015 * k),
            rot=(k * 40, k * 25, 0),
        )


def extinguisher(x, y, z, face):
    """On a wall, with its red sign."""
    with at(x, y, z, FACE[face]):
        box((0, -0.01, 0.3), (0.06, 0.02, 0.2), IRON, 0.003)
        with at(0, -0.1, 0):
            lathe([(0, 0), (0.07, 0), (0.078, 0.02), (0.078, 0.40), (0.05, 0.47), (0.024, 0.49), (0, 0.49)], 'gloss:#c1201c:1', 20)
            cyl((0, 0, 0.51), 0.018, 0.05, STEEL, seg=10)
            box((0, -0.03, 0.545), (0.02, 0.1, 0.014), DARK, 0.003)
            tube([(0.02, 0, 0.51), (0.085, 0, 0.47), (0.095, 0, 0.25), (0.088, -0.01, 0.12)], 0.009, DARK, 6)
            box((0, -0.0785, 0.25), (0.08, 0.002, 0.14), 'smooth:#f3f0e6:1', 0)
        box((0, -0.004, 0.86), (0.2, 0.006, 0.2), 'smooth:#c1201c:1', 0.002)
        box((0, -0.009, 0.86), (0.035, 0.004, 0.12), 'smooth:#f6f4ee:1', 0)


def camera(x, y, z, face, turn=0):
    with at(x, y, z, FACE[face] + turn):
        tube([(0, 0, 0.08), (0, -0.1, 0.08), (0, -0.12, 0.02)], 0.012, WHITE_, 8)
        with at(m=Matrix.Translation((0, -0.14, 0)) @ Matrix.Rotation(math.radians(18), 4, 'X')):
            box((0, -0.04, 0), (0.08, 0.22, 0.075), WHITE_, 0.012)
            cyl((0, -0.152, 0), 0.028, 0.012, 'gloss:#0c0e10:1', 'y', 14)
            box((0.028, -0.153, 0.025), (0.008, 0.004, 0.008), 'glow:#ff4030', 0)


def mug(x, y, z, c='#f2efe6'):
    m = f'gloss:{c}:1'
    lathe([(0, 0), (0.034, 0), (0.04, 0.01), (0.04, 0.092), (0.035, 0.092), (0.034, 0.075), (0, 0.075)], m, 14, (x, y, z))
    lathe([(0.033, 0.077), (0, 0.077)], 'gloss:#2a1a10:1', 12, (x, y, z))
    tube([(x + 0.038, y, z + 0.075), (x + 0.066, y, z + 0.066), (x + 0.066, y, z + 0.034), (x + 0.038, y, z + 0.022)], 0.006, m, 6)


def folders(x, y, z, count, turn=0, seed=1):
    r = random.Random(seed)
    with at(x, y, z, turn):
        h = 0
        for k in range(count):
            t = r.uniform(0.012, 0.03)
            box(
                (r.uniform(-0.012, 0.012), r.uniform(-0.01, 0.01), h + t / 2),
                (0.24, 0.32, t),
                ('card:#e3c592', 'paper:#f1ece0', 'card:#c7d0c0', 'card:#dcb7a0')[r.randrange(4)],
                0.002,
                rot=(0, 0, r.uniform(-6, 6)),
            )
            h += t


def screen(name, x, y, z, w, face='-y', stand=0.12, tilt=0):
    """A flat screen that is on. stand: height of its foot, 0 on a wall."""
    h = w / shape(name)
    with at(x, y, z, FACE[face]):
        with at(m=Matrix.Translation((0, 0, stand + h / 2)) @ Matrix.Rotation(math.radians(tilt), 4, 'X')):
            box((0, 0.014, 0), (w + 0.03, 0.03, h + 0.03), DARK, 0.006)
            pic(name, (0, -0.0025, 0), w, glow=1)
        if stand:
            box((0, 0.05, stand / 2 + 0.05), (0.05, 0.02, stand + 0.1), DARK, 0.004)
            box((0, 0.03, 0.008), (0.24, 0.18, 0.016), DARK, 0.005)


def flag(x, y, colour, turn=0, high=2.4):
    """An indoor flag on a pole, hanging in folds."""
    with at(x, y, 0, turn):
        lathe([(0, 0), (0.16, 0), (0.165, 0.02), (0.05, 0.05), (0.03, 0.09)], BRASS, 20)
        cyl((0, 0, high / 2), 0.014, high, 'wood:#7d5a38', seg=10)
        lathe([(0, 0), (0.022, 0.01), (0.03, 0.04), (0.012, 0.075), (0, 0.13)], BRASS, 12, (0, 0, high))
        n, rows, p, nn, f = 18, 8, [], [], []
        for j in range(rows + 1):
            v = j / rows
            for k in range(n + 1):
                u = k / n
                d = 0.05 * math.sin(u * 19 + v * 0.8) * (0.35 + 0.65 * v)
                p.append((0.015 + u * (0.20 + 0.16 * v), d, high - 0.08 - v * 1.25 - u * 0.22 * (1 - v * 0.4)))
                g = 0.05 * 19 * math.cos(u * 19 + v * 0.8) / 0.3
                q = Vector((g, -1, 0)).normalized()
                nn.append(tuple(q))
        for j in range(rows):
            for k in range(n):
                o = j * (n + 1) + k
                f += [[o + n + 1, o + n + 2, o + 1, o], [o, o + 1, o + n + 2, o + n + 1]]
        # Two sides of one cloth, the back a hair behind.
        front = [q for i, q in enumerate(f) if i % 2 == 0]
        back = [q for i, q in enumerate(f) if i % 2 == 1]
        emit(p, nn, front, f'cloth:{colour}', round=True)
        emit([(a, b + 0.004, c) for a, b, c in p], [tuple(-Vector(q)) for q in nn], back, f'cloth:{colour}', round=True)


def cooler(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.5), (0.31, 0.32, 1.0), WHITE_, 0.02, col=True)
        box((0, -0.162, 0.72), (0.24, 0.01, 0.26), DARK, 0.004)
        for s, c in ((-1, '#2f6fd0'), (1, '#c1201c')):
            box((s * 0.06, -0.18, 0.76), (0.03, 0.04, 0.03), f'gloss:{c}:1', 0.005)
        box((0, -0.18, 0.61), (0.2, 0.06, 0.012), STEEL, 0.003)
        lathe(
            [(0.05, 0), (0.06, 0.04), (0.135, 0.10), (0.137, 0.2), (0.13, 0.22), (0.137, 0.24), (0.137, 0.38), (0.12, 0.42), (0, 0.425)],
            'glass:#5aa0d8:.45',
            20,
            (0, 0, 1.0),
        )


def radiator(x, y, face, wide=1.3, z=0.12):
    with at(x, y, z, FACE[face]):
        n = int(wide / 0.075)
        for k in range(n):
            box((-wide / 2 + (k + 0.5) * wide / n, -0.09, 0.28), (wide / n - 0.014, 0.09, 0.54), WHITE_, 0.02)
        for zz in (0.05, 0.5):
            cyl((0, -0.09, zz), 0.018, wide, WHITE_, 'x', 8, 0)
        tube([(-wide / 2 - 0.05, -0.09, -z), (-wide / 2 - 0.05, -0.09, 0.05), (-wide / 2, -0.09, 0.05)], 0.012, STEEL, 6)
        solid((0, -0.08, 0.28), (wide, 0.14, 0.56))


def switch(x, y, face, z=1.12):
    with at(x, y, z, FACE[face]):
        box((0, -0.006, 0), (0.08, 0.012, 0.08), WHITE_, 0.003)
        box((0, -0.014, 0), (0.035, 0.008, 0.045), WHITE_, 0.002, rot=(6, 0, 0))


def shelf(x, y, turn=0, wide=1.0, deep=0.4, high=2.0, levels=5, mat='steel:#6d7780:1'):
    """Open steel shelving; gives the height of each board."""
    with at(x, y, 0, turn):
        for sx in (-1, 1):
            for sy in (-1, 1):
                box((sx * (wide / 2 - 0.018), sy * (deep / 2 - 0.018), high / 2), (0.036, 0.036, high), mat, 0.003)
        zs = [0.1 + (high - 0.13) * k / (levels - 1) for k in range(levels)]
        for z in zs:
            box((0, 0, z), (wide, deep, 0.03), mat, 0.004)
        solid((0, 0, high / 2), (wide, deep, high))
    return [z + 0.015 for z in zs]


def workdesk(x, y, turn=0, seed=1, look='records', wide=1.6, top=OAK, chair=True, second=None, visitor=False):
    """A desk in use. Whoever works here sits on the -y side."""
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, 0, 0.735), (wide, 0.78, 0.035), top, 0.006)
        for s in (-1, 1):
            tube([(s * (wide / 2 - 0.06), -0.33, 0), (s * (wide / 2 - 0.06), -0.33, 0.7), (s * (wide / 2 - 0.06), 0.33, 0.7), (s * (wide / 2 - 0.06), 0.33, 0)], 0.02, IRON, 6)
        box((0, 0.3, 0.48), (wide - 0.16, 0.02, 0.4), 'steel:#9aa4ab:1', 0.003)
        with at(wide / 2 - 0.32, 0.0, 0):
            box((0, 0, 0.36), (0.4, 0.6, 0.62), 'steel:#c4cacd:1', 0.006)
            for k in range(3):
                box((0, -0.306, 0.17 + k * 0.2), (0.37, 0.015, 0.185), 'steel:#c4cacd:1', 0.004)
                box((0, -0.32, 0.22 + k * 0.2), (0.13, 0.018, 0.014), STEEL, 0.003)
        solid((0, 0, 0.38), (wide, 0.78, 0.76))
        z = 0.7525
        a = r.uniform(-0.12, 0.05)
        with at(a, 0.12, z, r.uniform(-6, 6)):
            screen(look, 0, 0, 0, 0.56, tilt=-4)
        if second:
            with at(a - 0.6, 0.1, z, 18):
                screen(second, 0, 0, 0, 0.5, tilt=-4)
        thing('keyboard', a, -0.2, z, r.uniform(-4, 4))
        box((a + 0.32, -0.2, z + 0.012), (0.06, 0.1, 0.024), DARK, 0.01)
        thing('telephone', wide / 2 - 0.2, 0.12, z, -15)
        folders(-wide / 2 + 0.24 if not second else wide / 2 - 0.45, -0.12, z, r.randint(2, 6), r.uniform(-15, 15), seed)
        with at(wide / 2 - 0.3 if not second else -wide / 2 + 0.2, -0.2, z + 0.001, r.uniform(-20, 20)):
            pic(r.choice(('note0', 'note1', 'note2')), (0, 0, 0.002), 0.2, face='up')
        mug(-wide / 2 + 0.16, 0.24, z, r.choice(('#f2efe6', '#2c4766', '#8e2f28', '#d9b36a')))
        if r.random() < 0.6:
            with at(-wide / 2 + 0.4, 0.26, z):
                box((0, 0, 0.09), (0.15, 0.012, 0.18), 'wood:#5d4128', 0.004, rot=(-12, 0, 0))
        if chair:
            thing('office-chair', a + r.uniform(-0.1, 0.1), -0.78, 0, 180 + r.uniform(-35, 35))
        if visitor:
            for s in (-0.42, 0.42):
                thing('waiting-chair-blue', s, 0.92, 0, r.uniform(-8, 8))


def low_screen(x0, y0, x1, y1, high=1.35):
    """A cloth screen between desks."""
    L = math.hypot(x1 - x0, y1 - y0)
    with at((x0 + x1) / 2, (y0 + y1) / 2, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))):
        n = max(1, round(L / 1.6))
        for k in range(n):
            u = -L / 2 + (k + 0.5) * L / n
            box((u, 0, high / 2 + 0.05), (L / n - 0.05, 0.045, high - 0.14), 'cloth:#5d7590', 0.008)
            box((u, 0, high - 0.005), (L / n, 0.06, 0.03), 'steel:#c4cacd:1', 0.004)
            box((u, 0, 0.09), (L / n, 0.06, 0.03), 'steel:#c4cacd:1', 0.004)
        for k in range(n + 1):
            box((-L / 2 + k * L / n, 0, high / 2), (0.05, 0.06, high), 'steel:#c4cacd:1', 0.005)
        solid((0, 0, high / 2), (L, 0.08, high))


def glazed(axis, at_, a, b, high=2.5, gap=None, top=3.27, over='plaster:#e4ddcc', step=0.5):
    """A partition of glass in oak posts. gap: (from, to) left open."""
    def bar(u, z, w, h, mat=OAK, t=0.07):
        box((at_, u, z) if axis == 'x' else (u, at_, z), (t, w, h) if axis == 'x' else (w, t, h), mat, 0.005)
    runs = [(a, b)] if not gap else [(a, gap[0]), (gap[1], b)]
    bar((a + b) / 2, high + 0.03, b - a, 0.09)
    wall(axis, at_ - 0.03, a, b, high + 0.07, top, over, -1, step=step, col=False)
    wall(axis, at_ + 0.03, a, b, high + 0.07, top, over, 1, step=step, col=False)
    solid((at_, (a + b) / 2, (high + top) / 2) if axis == 'x' else ((a + b) / 2, at_, (high + top) / 2), (0.1, b - a, top - high) if axis == 'x' else (b - a, 0.1, top - high))
    for p, q in runs:
        if q - p < 0.05:
            continue
        n = max(1, round((q - p) / 1.2))
        for k in range(n + 1):
            bar(min(max(p + (q - p) * k / n, p + 0.035), q - 0.035), high / 2, 0.07, high)
        bar((p + q) / 2, 0.45, q - p - 0.05, 0.8, 'wood:#b9854f', 0.045)
        bar((p + q) / 2, 0.88, q - p, 0.06)
        bar((p + q) / 2, 0.04, q - p, 0.08)
        bar((p + q) / 2, (0.91 + high) / 2, q - p - 0.05, high - 0.93, 'glass:#b8cdd2:.16', 0.01)
        bar((p + q) / 2, 1.5, q - p - 0.05, 0.12, 'glass:#f0f4f4:.5', 0.014)
        solid((at_, (p + q) / 2, high / 2) if axis == 'x' else ((p + q) / 2, at_, high / 2), (0.1, q - p, high) if axis == 'x' else (q - p, 0.1, high))


def nameplate(name, x, y, face, z=2.62, w=0.92):
    """The sign over a door, on two brackets."""
    with at(x, y, z, FACE[face]):
        box((0, -0.02, 0), (w + 0.04, 0.04, w / shape(name) + 0.04), 'smooth:#142342:1', 0.006)
        pic(name, (0, -0.0415, 0), w, glow=1)


def counter(x, y, turn=0, wide=2.4, deep=0.6, colour='#2f8387', sink=None, high=0.86, top='smooth:#e9ebe6:1', uppers=False):
    """Low cupboards under a worktop, their back towards +y."""
    with at(x, y, 0, turn):
        box((0, 0.02, high / 2 + 0.04), (wide, deep - 0.05, high - 0.08), SHELL, 0.004)
        box((0, 0.05, 0.05), (wide - 0.02, deep - 0.1, 0.1), RUBBER, 0)
        n = max(1, round(wide / 0.55))
        for k in range(n):
            u, w = -wide / 2 + (k + 0.5) * wide / n, wide / n - 0.012
            if k % 3 == 1:
                for j in range(3):
                    h = (high - 0.16) / 3
                    box((u, -deep / 2 + 0.036, 0.125 + (j + 0.5) * h), (w, 0.018, h - 0.012), f'smooth:{colour}:1', 0.004)
                    box((u, -deep / 2 + 0.018, 0.125 + (j + 0.82) * h), (w * 0.4, 0.018, 0.012), STEEL, 0.003)
            else:
                box((u, -deep / 2 + 0.036, high / 2 + 0.045), (w, 0.018, high - 0.17), f'smooth:{colour}:1', 0.004)
                box((u + w * 0.36, -deep / 2 + 0.018, high - 0.2), (0.014, 0.018, 0.16), STEEL, 0.003)
        box((0, 0, high + 0.015), (wide + 0.02, deep, 0.035), top, 0.006)
        box((0, deep / 2 - 0.008, high + 0.12), (wide, 0.016, 0.18), top, 0.003)
        solid((0, 0, (high + 0.03) / 2), (wide, deep, high + 0.03))
        if sink is not None:
            z = high + 0.034
            box((sink, -0.02, z), (0.5, 0.38, 0.006), STEEL, 0.002)
            box((sink, -0.02, z + 0.0035), (0.42, 0.3, 0.003), 'steel:#7f898d:1', 0.001)
            cyl((sink, -0.02, z + 0.006), 0.03, 0.003, DARK, seg=12, bevel=0)
            tube([(sink, 0.2, z), (sink, 0.2, z + 0.24), (sink, 0.12, z + 0.29), (sink, 0.02, z + 0.26), (sink, 0.02, z + 0.22)], 0.011, STEEL, 8)
            box((sink + 0.08, 0.2, z + 0.05), (0.08, 0.016, 0.014), STEEL, 0.004)
        if uppers:
            box((0, deep / 2 - 0.17, 1.85), (wide, 0.33, 0.66), SHELL, 0.004)
            for k in range(n):
                u, w = -wide / 2 + (k + 0.5) * wide / n, wide / n - 0.012
                box((u, deep / 2 - 0.344, 1.85), (w, 0.018, 0.64), f'smooth:{colour}:1', 0.004)
                box((u + w * 0.36, deep / 2 - 0.36, 1.62), (0.014, 0.018, 0.12), STEEL, 0.003)
            box((0, deep / 2 - 0.2, 1.512), (wide - 0.1, 0.05, 0.012), GLOW, 0)
            light((0, deep / 2 - 0.25, 1.49), 10, (wide - 0.2, 0.05))


def panels(high, name, xs, ys, turn=0, power=62, lamps=()):
    """Light panels in a grid in the ceiling. lamps: the few that are lamps in the game too."""
    with into(name + '_lights'):
        for x in xs:
            for y in ys:
                panel(x, y, high, turn, power=power, bevel=0)
        for k, (x, y) in enumerate(lamps):
            lamp(f'{name}_{k}', (x, y, high - 0.3), '#fff2dc', 7, 0.5, 0)


def carton(name, x, z, w, h, d, y=0.0):
    """A pack with its picture in front and the colour of the pack on the sides."""
    u0, v0, u1, v1 = rect(name)
    plain = (u0 + (u1 - u0) * 0.03, v0 + (v1 - v0) * (0.04 if name.startswith('meal') else 0.55))
    a, b, y1 = x - w / 2, x + w / 2, y + d
    p, n, fs, uv = [], [], [], []
    for q, m, t in (([(a, y, z), (b, y, z), (b, y, z + h), (a, y, z + h)], (0, -1, 0), [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]),
                    ([(a, y1, z), (a, y, z), (a, y, z + h), (a, y1, z + h)], (-1, 0, 0), None),
                    ([(b, y, z), (b, y1, z), (b, y1, z + h), (b, y, z + h)], (1, 0, 0), None),
                    ([(a, y, z + h), (b, y, z + h), (b, y1, z + h), (a, y1, z + h)], (0, 0, 1), None)):
        fs.append([len(p) + k for k in range(4)])
        p += q
        n += [m] * 4
        uv.append(t or [plain] * 4)
    emit(p, n, fs, 'sign:' + SHEET['name'], uvs=uv)


def register(x, y, z, turn=0):
    """A till. The cashier stands on the -y side, the customer on +y."""
    with at(x, y, z, turn):
        box((0, 0.02, 0.05), (0.42, 0.42, 0.1), DARK, 0.008)
        box((0, -0.195, 0.05), (0.38, 0.012, 0.07), 'smooth:#3a3f45:1', 0.003)
        with at(0, 0.02, 0.1):
            screen('till', 0, 0, 0, 0.36, stand=0.1, tilt=-14)
        with at(0, 0.09, 0.1, 180):
            box((0, -0.02, 0.36), (0.24, 0.03, 0.09), DARK, 0.006)
            box((0, -0.037, 0.36), (0.2, 0.004, 0.05), 'glow:#58c8a8', 0)
        with at(0.42, 0.18, 0, 170):                                       # card reader
            box((0, 0, 0.06), (0.09, 0.17, 0.03), DARK, 0.008, rot=(28, 0, 0))
            box((0, 0.03, 0.095), (0.07, 0.06, 0.004), 'glow:#bfe4ff', 0, rot=(28, 0, 0))
            cyl((0, 0.02, 0.025), 0.03, 0.05, DARK, seg=12)
        box((-0.4, 0.06, 0.004), (0.3, 0.3, 0.008), 'gloss:#101214:1', 0.002)
        box((-0.4, 0.06, 0.009), (0.2, 0.012, 0.002), 'glow:#ff4a3a', 0)


def drape(high, colour, x0, y0, x1, y1, shut=0.6, end=0):
    """A curtain on a rail from the ceiling. shut: how much of the rail it covers, counted from the first end."""
    L = math.hypot(x1 - x0, y1 - y0)
    with at(x0, y0, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))):
        box((L / 2, 0, 2.5), (L, 0.03, 0.025), WHITE_, 0.004)
        for k in range(max(2, round(L / 1.2) + 1)):
            cyl((0.05 + (L - 0.1) * k / max(1, round(L / 1.2)), 0, (2.5 + high) / 2), 0.008, high - 2.5, WHITE_, seg=6, bevel=0)
        a, w = 0.03 + end * (1 - shut) * L, L * shut - 0.06
        n = max(12, int(w / 0.045))
        rows = ((2.47, 0.6), (2.2, 0.9), (1.2, 1.0), (0.32, 1.25))
        p, nn = [], []
        for z, k in rows:
            for i in range(n + 1):
                t = i * math.tau / 5.2
                p.append((a + w * i / n, 0.045 * k * math.sin(t), z))
                nn.append(tuple(Vector((0.045 * k * math.cos(t) * math.tau / 5.2 * n / w, -1, 0)).normalized()))
        front = [[j * (n + 1) + i + q for q in (n + 1, n + 2, 1, 0)] for j in range(len(rows) - 1) for i in range(n)]
        emit(p, nn, front, colour, round=True)
        emit([(u, v + 0.004, z) for u, v, z in p], [tuple(-Vector(q)) for q in nn], [q[::-1] for q in front], colour, round=True)


def cash_machine(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.46), (0.62, 0.62, 0.92), 'smooth:#14503c:1', 0.016)
        box((0, 0.1, 1.2), (0.62, 0.42, 0.62), 'smooth:#14503c:1', 0.016)
        box((0, 0.06, 1.62), (0.66, 0.5, 0.24), 'smooth:#1c6f4a:1', 0.02)
        pic('s_cash', (0, -0.192, 1.62), 0.5, glow=1)
        with at(m=Matrix.Translation((0, -0.12, 1.24)) @ Matrix.Rotation(math.radians(-8), 4, 'X')):
            box((0, 0.01, 0), (0.42, 0.03, 0.32), DARK, 0.006)
            pic('atm', (0, -0.0065, 0), 0.38, glow=1)
        box((0, -0.2, 0.935), (0.56, 0.24, 0.03), STEEL, 0.006, rot=(8, 0, 0))
        for k in range(12):
            box((-0.06 + 0.045 * (k % 3), -0.27 + 0.042 * (k // 3), 0.946 + 0.006 * (k // 3)), (0.036, 0.034, 0.014), 'smooth:#d8dcde:1', 0.003)
        box((0, -0.315, 0.74), (0.3, 0.01, 0.05), DARK, 0.003)
        box((0.22, -0.115, 1.05), (0.1, 0.012, 0.03), 'glow:#5fe08a', 0)
        solid((0, 0, 0.87), (0.64, 0.62, 1.74))


def copier(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.42), (0.62, 0.6, 0.76), SHELL, 0.012)
        for k in range(3):
            box((0, -0.306, 0.16 + 0.17 * k), (0.56, 0.012, 0.15), 'smooth:#d8dbd8:1', 0.004)
            box((0, -0.316, 0.2 + 0.17 * k), (0.2, 0.012, 0.02), DARK, 0.003)
        box((0, 0.02, 0.9), (0.6, 0.54, 0.16), 'smooth:#3a4048:1', 0.012)
        box((0, 0.03, 1.02), (0.58, 0.5, 0.07), SHELL, 0.012)
        box((0.16, -0.3, 0.98), (0.22, 0.12, 0.02), DARK, 0.004, rot=(24, 0, 0))
        box((0.16, -0.304, 0.993), (0.17, 0.08, 0.003), 'glow:#9ad0ff', 0, rot=(24, 0, 0))
        box((-0.38, 0.05, 0.74), (0.2, 0.3, 0.012), SHELL, 0.003, rot=(0, 16, 0))
        solid((0, 0, 0.52), (0.64, 0.62, 1.05))


# --- Stately rooms --------------------------------------------------------------------------------------------------
def flat(points, z, mat):
    """A flat shape in the floor, corners counter-clockwise round a point it can be seen from."""
    x, y = sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)
    n = len(points)
    emit([(x, y, z)] + [(*p, z) for p in points], [(0, 0, 1)] * (n + 1), [[0, k + 1, (k + 1) % n + 1] for k in range(n)], mat)


def frame_on_floor(x0, y0, x1, y1, w, mat, z=0.004):
    slab(x0, x1, y0, y1, z, mat, 1, holes=[(x0 + w, x1 - w, y0 + w, y1 - w)], step=0.6, col=False)


def bankers_lamp(x, y, z, turn=0, shade='#1f5a4b'):
    """A desk lamp with a coloured glass shade."""
    with at(x, y, z, turn):
        lathe([(0, 0), (0.085, 0), (0.085, 0.014), (0.02, 0.03), (0.012, 0.05), (0.012, 0.29), (0, 0.29)], GILT, 18)
        P, N, F = [], [], []
        for i in range(2):
            for k in range(9):
                a = math.pi * k / 8
                P.append((-0.15 + 0.3 * i, 0.08 * math.cos(a), 0.27 + 0.075 * math.sin(a)))
                N.append((0, math.cos(a), math.sin(a)))
        for k in range(8):
            F.append([k, k + 1, k + 10, k + 9])
        emit(P, N, F, f'gloss:{shade}:1', round=True)
        for s in (-1, 1):
            emit([(s * 0.15, 0.08 * math.cos(math.pi * k / 8), 0.27 + 0.075 * math.sin(math.pi * k / 8)) for k in range(9)], [(s, 0, 0)] * 9, [list(range(9))[::s]], f'gloss:{shade}:1')
        box((0, 0, 0.268), (0.28, 0.13, 0.006), 'glow:#ffeebf', 0)
        light((0, 0, 0.255), 3, (0.24, 0.1), '#ffe9b8')


def forms(x, y, z, turn=0, name='form', count=3):
    with at(x, y, z, turn):
        for k in range(count):
            box((0, 0, 0.004 + 0.006 * k), (0.17, 0.235, 0.006), 'paper:#fbf8f0', 0, rot=(0, 0, 3 * (k % 3) - 3))
        with at(0, 0, 0.006 * count + 0.003):
            pic(name, (0, 0, 0), 0.165, face='up')


def pens(x, y, z):
    lathe([(0, 0), (0.035, 0), (0.035, 0.1), (0.031, 0.1), (0.031, 0.01), (0, 0.01)], GILT, 12, (x, y, z))
    for k in range(4):
        cyl((x + 0.01 * math.cos(k * 1.7), y + 0.01 * math.sin(k * 1.7), z + 0.1), 0.004, 0.14, ('gloss:#1f5a4b:1', DARK, 'gloss:#2c62b8:1', 'gloss:#c22f28:1')[k], seg=6, rot=(10 * math.cos(k * 2), 10 * math.sin(k * 2), 0))


def rope(points, c='cloth:#7a2f38'):
    for x, y in points:
        lathe([(0, 0), (0.15, 0), (0.155, 0.015), (0.03, 0.035), (0.021, 0.06), (0.021, 0.92), (0.034, 0.94), (0.034, 0.97), (0.018, 0.985), (0, 1.0)], GILT, 16, (x, y, 0))
        solid((x, y, 0.5), (0.1, 0.1, 1.0))
    for (a, b), (c_, d) in zip(points, points[1:]):
        tube([(a + (c_ - a) * t, b + (d - b) * t, 0.9 - 0.22 * (1 - (2 * t - 1) ** 2)) for t in np.linspace(0, 1, 9)], 0.017, c, 8)


def column(x, y, high, foot=JADE, thick=1.0):
    """A fluted column; thick: times the usual 0.75 m."""
    t = thick
    for r, a, b, m in ((0.52 * t, 0, 0.16, foot), (0.46 * t, 0.16, 0.24, GILT)):
        lathe([(r, a), (r, b), (0, b)], m, 28, (x, y, 0))
    n = 20                                                  # a fluted shaft
    pts, nn = [], []
    zs = np.linspace(0.24, high - 0.5, 12)
    for z in zs:
        for k in range(n * 2):
            a = math.tau * k / (2 * n)
            r = (0.37 if k % 2 == 0 else 0.34) * t
            pts.append((x + r * math.cos(a), y + r * math.sin(a), z))
            nn.append((math.cos(a), math.sin(a), 0))
    m = 2 * n
    emit(pts, nn, [[j * m + k, j * m + (k + 1) % m, (j + 1) * m + (k + 1) % m, (j + 1) * m + k] for j in range(len(zs) - 1) for k in range(m)], 'plaster:#f3ead6')
    lathe([(q * t, high - h) for q, h in ((0.38, 0.52), (0.42, 0.5), (0.42, 0.46), (0.38, 0.44))], GILT, 28, (x, y, 0))
    lathe([(q * t, high - h) for q, h in ((0.38, 0.44), (0.5, 0.2), (0.62, 0.06), (0.62, 0))], 'plaster:#e9dab6', 28, (x, y, 0))
    for k in range(12):
        a = math.tau * (k + 0.5) / 12
        with at(x + 0.47 * t * math.cos(a), y + 0.47 * t * math.sin(a), high - 0.24, math.degrees(a)):
            box((0, 0, 0), (0.02, 0.05, 0.26), GILT, 0.004, rot=(0, 34, 0))
    solid((x, y, high / 2), (0.76 * t, 0.76 * t, high))


def ring_lamp(x, y, high, r=0.85, z=4.35, name=None):
    """Two shining rings on a rod from a ceiling at `high`."""
    for q, h, t in ((r, z, 0.035), (r * 0.55, z + 0.34, 0.028)):
        tube([(x + q * math.cos(math.tau * k / 32), y + q * math.sin(math.tau * k / 32), h) for k in range(33)], t, 'glow:#ffe9bd', 8)
        lathe([(q - 0.02, h + t), (q + 0.045, h + t), (q + 0.045, h + t + 0.05), (q - 0.02, h + t + 0.05)], GILT, 40, (x, y, 0))
    for k in range(3):
        a = math.tau * k / 3
        for q, h in ((r, z), (r * 0.55, z + 0.34)):
            tube([(x + q * math.cos(a), y + q * math.sin(a), h + 0.06), (x, y, high - 0.75)], 0.006, GILT, 5)
    cyl((x, y, high - 0.4), 0.012, 0.75, GILT, seg=8, bevel=0)
    lathe([(0, 0), (0.12, 0), (0.12, 0.03), (0, 0.05)][::-1], GILT, 20, (x, y, high - 0.05), rot=(180, 0, 0))
    light((x, y, z - 0.06), 190, (r * 1.4, r * 1.4), '#ffe6bc')
    light((x, y, z + 0.5), 1, (0.3, 0.3))
    if name:
        lamp(name, (x, y, z - 0.2), '#ffe2ae', 9, 0.55, 0)


def books(x, y, wide, high):
    """A bookcase with its back on the wall at y, looking to -y."""
    r = random.Random(int(x * 10))
    with at(x, y - 0.18, 0):
        box((0, 0.165, high / 2), (wide, 0.02, high), DARKWOOD, 0)
        for s in (-1, 1):
            box((s * wide / 2, 0, high / 2), (0.05, 0.36, high), WALNUT, 0.008)
        box((0, 0, high), (wide + 0.12, 0.42, 0.07), WALNUT, 0.012)
        box((0, 0, 0.05), (wide, 0.36, 0.1), WALNUT, 0.006)
        rows = 7
        for j in range(rows):
            z = 0.1 + (high - 0.15) * j / rows
            box((0, 0, z), (wide, 0.34, 0.025), WALNUT, 0.004)
            u = -wide / 2 + 0.05
            while u < wide / 2 - 0.09:
                t, h = r.uniform(0.025, 0.06), r.uniform(0.24, 0.34)
                if r.random() < 0.06:
                    u += 0.16
                    continue
                c = r.choice(('#6b2a26', '#1f4a3e', '#2a3a5a', '#8a5a2a', '#4a3040', '#b08a4a', '#35343c'))
                box((u + t / 2, -0.02 + r.uniform(-0.01, 0.01), z + 0.013 + h / 2), (t - 0.002, 0.22, h), f'card:{c}', 0)
                if r.random() < 0.4:
                    box((u + t / 2, -0.133, z + 0.013 + h * 0.8), (t - 0.002, 0.004, 0.012), GILT, 0)
                u += t
        solid((0, 0, high / 2), (wide, 0.38, high))


def tall_window(axis, at_, c, w, lo, hi, look, blind=0.0):
    opening(axis, at_, c - w / 2, c + w / 2, lo - SILL, hi - SILL)
    with into('frames'):
        window_in(axis, at_, c - w / 2, c + w / 2, lo - SILL, hi - SILL, look, 0.2, blind, WALNUT)


def pane(x0, x1, z0, z1, at_, thick=0.16):
    for z in (z0 + 0.02, z1 - 0.02):
        box(((x0 + x1) / 2, at_, z), (x1 - x0, thick + 0.06, 0.05), WALNUT, 0.006)
    n = round((x1 - x0) / 1.5)
    for k in range(n + 1):
        box((min(max(x0 + (x1 - x0) * k / n, x0 + 0.03), x1 - 0.03), at_, (z0 + z1) / 2), (0.06, thick + 0.04, z1 - z0), WALNUT, 0.006)
    box(((x0 + x1) / 2, at_, (z0 + z1) / 2), (x1 - x0, 0.01, z1 - z0), 'glass:#b8cdd2:.10', 0)
    box(((x0 + x1) / 2, at_, z0 + 0.62), (x1 - x0, 0.013, 0.1), 'glass:#f0f4f0:.5', 0)
    solid(((x0 + x1) / 2, at_, (z0 + z1) / 2), (x1 - x0, 0.1, z1 - z0))


def leaf_low(name, wide, high=1.05):
    with into(name):
        box((wide / 2, 0, high / 2 + 0.06), (wide - 0.03, 0.045, high - 0.12), WALNUT, 0.006)
        for s in (-1, 1):
            box((wide / 2, s * 0.026, high / 2 + 0.06), (wide - 0.24, 0.01, high - 0.36), DARKWOOD, 0.004)
        box((wide / 2, 0, high + 0.01), (wide - 0.02, 0.09, 0.035), GILT, 0.01)


def grand_desk(x, y, turn, emblem, leather='#1f5a4b', look='records'):
    """The desk of whoever decides here; they sit on the -y side."""
    with at(x, y, 0, turn):
        box((0, 0, 0.76), (2.6, 1.15, 0.05), WALNUT, 0.012)
        box((0, 0, 0.787), (1.9, 0.8, 0.004), f'cloth:{leather}', 0)
        for s in (-1, 1):
            box((s * 0.95, 0, 0.37), (0.6, 1.0, 0.74), WALNUT, 0.012)
            for j in range(3):
                box((s * 0.95, -0.506, 0.15 + 0.23 * j), (0.52, 0.018, 0.2), DARKWOOD, 0.005)
                cyl((s * 0.95, -0.525, 0.15 + 0.23 * j), 0.016, 0.025, GILT, 'y', 10)
        box((0, 0.42, 0.45), (1.4, 0.04, 0.6), WALNUT, 0.006)
        with at(0, 0.445, 0.45):
            with at(0, 0, 0, 180):
                disc(emblem, (0, -0.004, 0), 0.2, seg=30, edge=GILT, thick=0.006)
        solid((0, 0, 0.4), (2.6, 1.15, 0.8))
        with at(-0.55, 0.15, 0.789, 14):
            screen(look, 0, 0, 0, 0.56, tilt=-4)
        thing('keyboard', -0.45, -0.25, 0.789, 6)
        thing('telephone', 0.75, 0.2, 0.789, -10)
        bankers_lamp(0.35, 0.3, 0.789)
        folders(0.95, -0.2, 0.789, 5, 8, 9)
        pens(0.1, 0.3, 0.789)
        mug(-1.1, -0.1, 0.789, leather)
        forms(0.25, -0.25, 0.789, 4, 'note0', 2)
        thing('office-chair', 0, -1.05, 0, 172, 1.08)


def globe(x, y):
    with at(x, y, 0):
        lathe([(0.26, 0), (0.24, 0.03), (0.04, 0.08), (0.035, 0.5), (0.06, 0.55), (0, 0.56)], WALNUT, 20)
        lathe([(0.3 * math.cos(t), 0.88 + 0.3 * math.sin(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, 15)], 'gloss:#3f7f8c:1', 28)
        tube([(0.34 * math.cos(t), 0, 0.88 + 0.34 * math.sin(t)) for t in np.linspace(-1.5, 1.5, 15)], 0.012, GILT, 6)
        for a, h, w in ((0.3, 0.3, 0.5), (1.6, 0.1, 0.4), (2.7, 0.5, 0.6), (3.9, -0.2, 0.5), (5.2, 0.3, 0.45)):
            P = [(0.303 * math.cos(h + dh) * math.cos(a + da), 0.303 * math.cos(h + dh) * math.sin(a + da), 0.88 + 0.303 * math.sin(h + dh)) for da, dh in ((-w / 2, -0.18), (0, -0.34), (w / 2, -0.12), (w / 2.4, 0.2), (0, 0.32), (-w / 2.2, 0.16))]
            emit(P, [tuple((Vector(p) - Vector((0, 0, 0.88))).normalized()) for p in P], [[0, 1, 2, 3, 4, 5]], 'gloss:#c9a86a:1', round=True)
        solid((0, 0, 0.6), (0.6, 0.6, 1.2))


def oval_table():
    """4.2 m long and 1.5 m deep, for six or eight."""
    n, L, B = 40, 2.1, 0.75
    out = [(L * math.copysign(abs(math.cos(t)) ** 0.55, math.cos(t)), B * math.copysign(abs(math.sin(t)) ** 0.7, math.sin(t))) for t in np.linspace(0, math.tau, n, endpoint=False)]
    flat(out, 0.765, WALNUT)
    emit([(a, b, z) for z in (0.715, 0.765) for a, b in out], [(a / L, b / B, 0) for a, b in out] * 2, [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)], GILT, round=True)
    for s in (-1, 1):
        box((s * 1.1, 0, 0.36), (0.14, 0.7, 0.72), WALNUT, 0.012)
    solid((0, 0, 0.38), (3.9, 1.3, 0.77))


def planter(x, y, s=1.4):
    """A plant in a brass pot of its own."""
    lathe([(0.26, 0), (0.33, 0.4), (0.35, 0.42), (0.33, 0.44), (0.29, 0.42), (0, 0.38)], GILT, 24, (x, y, 0))
    thing('plant', x, y, 0.3, 50 * x + 20 * y, s)
    solid((x, y, 0.5), (0.6, 0.6, 1.0))


def rack(x, y, face):
    """Leaflets to take home, on the wall."""
    with at(x, y, 0, FACE[face]):
        box((0, -0.06, 0.95), (1.1, 0.08, 1.8), WALNUT, 0.012)
        box((0, -0.16, 0.05), (1.14, 0.32, 0.1), WALNUT, 0.012)
        for j in range(3):
            box((0, -0.17, 0.42 + 0.42 * j), (1.02, 0.12, 0.03), GILT, 0.004)
            for k in range(4):
                with at(m=Matrix.Translation((-0.375 + 0.25 * k, -0.17, 0.6 + 0.42 * j)) @ Matrix.Rotation(math.radians(-10), 4, 'X')):
                    box((0, 0.012, 0), (0.2, 0.022, 0.29), 'paper:#fbf8f0', 0)
                    pic(f'leaflet{(k + j) % 3}', (0, 0, 0), 0.2)
        solid((0, -0.12, 0.9), (1.14, 0.3, 1.8))


def pot(x, y, s=1.5):
    lathe([(0.2, 0), (0.31, 0.45), (0.33, 0.47), (0.3, 0.48), (0.27, 0.45), (0, 0.42)], 'smooth:#e9e6de:1', 24, (x, y, 0))
    thing('plant', x, y, 0.34, 50 * x + 20 * y, s)
    solid((x, y, 0.5), (0.55, 0.55, 1.0))


def rim(c, r, style, face='-y', tyre=True, cap='gloss:#c8452f:1'):
    """A wheel hanging on a wall."""
    with at(m=Matrix.Translation(c) @ Matrix.Rotation(math.radians(FACE[face]), 4, 'Z')):
        mat = (CHROME, 'metal:#8a9096:1', 'steel:#17191d:1', 'metal:#d9b36a:1')[style % 4]
        if tyre:
            lathe([(r * 0.78, 0.02), (r * 0.8, -0.2), (r * 0.97, -0.21), (r, -0.17), (r, -0.02), (r * 0.95, 0.0)][::-1], RUBBER, 36, axis='y')
        lathe([(r * 0.8, -0.2), (r * 0.76, -0.215), (r * 0.72, -0.19), (r * 0.7, -0.03)][::-1], mat, 36, axis='y')
        lathe([(r * 0.7, -0.03), (0, -0.03)][::-1], DARK, 24, axis='y')
        n = (5, 10, 7, 6)[style % 4]
        for k in range(n):
            with at(m=Matrix.Rotation(math.tau * k / n, 4, 'Y')):
                wide = (0.09, 0.03, 0.055, 0.075)[style % 4] * r / 0.33
                box((0, -0.17, r * 0.41), (wide, 0.035, r * 0.66), mat, 0.008)
        cyl((0, -0.18, 0), r * 0.17, 0.06, mat, 'y', 20, 0.01)
        cyl((0, -0.213, 0), r * 0.09, 0.012, cap, 'y', 16)


def tyre_pile(x, y, count):
    for k in range(count):
        lathe([(0.2, 0.01), (0.31, 0.0), (0.335, 0.03), (0.335, 0.19), (0.31, 0.22), (0.2, 0.21), (0.19, 0.11), (0.2, 0.01)], RUBBER, 28, (x + 0.02 * (k % 2), y + 0.015 * (k % 3), 0.222 * k))
    solid((x, y, 0.111 * count), (0.62, 0.62, 0.222 * count))


def engine_block(red='gloss:#c8452f:1'):
    """An engine with eight pipes, its feet at z 0.52; it reaches along x."""
    grey, dark = 'metal:#aab0b5:1', 'steel:#33383d:1'
    for s in (-1, 1):
        box((s * 0.36, 0, 0.6), (0.06, 0.4, 0.16), dark, 0.006)
    box((0, 0, 0.86), (0.82, 0.34, 0.4), grey, 0.03)
    box((0, 0, 0.7), (0.76, 0.42, 0.1), dark, 0.02)
    for s in (-1, 1):                                    # two banks, leaning out
        with at(m=Matrix.Translation((0, 0, 0.9)) @ Matrix.Rotation(math.radians(s * 42), 4, 'X')):
            box((0, 0, 0.27), (0.78, 0.22, 0.26), grey, 0.02)
            box((0, 0, 0.43), (0.76, 0.2, 0.1), red, 0.03)
            for k in range(5):
                box((0, -0.08 + 0.04 * k, 0.484), (0.62, 0.012, 0.014), grey, 0.003)
            for k in range(4):
                cyl((-0.28 + 0.187 * k, 0, 0.5), 0.02, 0.05, DARK, seg=10)
        for k in range(4):                               # exhaust pipes to one collector
            u = -0.28 + 0.187 * k
            tube([(u, s * 0.3, 1.02), (u, s * 0.44, 0.98), (u + 0.02, s * 0.46, 0.84), (0.2 + 0.05 * k, s * 0.4, 0.74), (0.5, s * 0.36, 0.7)], 0.026, 'metal:#c9a06a:1', 8)
    for k in range(4):                                   # intake trumpets
        for s in (-1, 1):
            u = -0.28 + 0.187 * k
            lathe([(0.03, 0), (0.032, 0.1), (0.052, 0.17), (0.044, 0.17), (0.026, 0.1), (0.024, 0)], CHROME, 14, (u, s * 0.055, 1.12))
    for u, z, r in ((0, 0.76, 0.1), (0.13, 1.02, 0.06), (-0.14, 1.0, 0.07)):
        cyl((-0.46, u, z), r, 0.04, dark, 'x', 24)
        cyl((-0.485, u, z), r * 0.6, 0.012, CHROME, 'x', 20)
    ring = [(-0.462, r * math.cos(a) + cy, r * math.sin(a) + cz) for cy, cz, r, a0, a1 in ((0, 0.76, 0.104, 200, 340), (0.13, 1.02, 0.064, -20, 80), (-0.14, 1.0, 0.074, 100, 200)) for a in np.radians(np.linspace(a0, a1, 7))]
    tube(ring + ring[:1], 0.009, DARK, 6)
    cyl((0.52, 0, 0.82), 0.19, 0.12, grey, 'x', 28, 0.02)


def side_shape(profile, half, mat):
    """A body as wide as 2 * half, its outline (y, z) seen from the side, its edges softened."""
    q = np.array(profile, float)
    mid = (q.min(0) + q.max(0)) / 2
    inner = mid + (q - mid) * (1 - 0.09 / (q.max(0) - q.min(0)))
    n = len(q)
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(q, np.roll(q, -1, 0)))
    for s in (-1, 1):
        f = list(range(n))
        emit([(s * half, y, z) for y, z in inner], [(s, 0, 0)] * n, [f if (area > 0) == (s > 0) else f[::-1]], mat)
    for k in range(n):
        a, b = q[k], q[(k + 1) % n]
        c, d = inner[k], inner[(k + 1) % n]
        nv = np.array([b[1] - a[1], a[0] - b[0]]) * (1 if area > 0 else -1)
        nv /= np.linalg.norm(nv)
        e = half - 0.045
        for (p0, p1, w0), (r0, r1, w1), m in (((a, b, -e), (a, b, e), (0, nv[0], nv[1])),
                                              ((c, d, -half), (a, b, -e), (-0.7, nv[0] * 0.7, nv[1] * 0.7)),
                                              ((a, b, e), (c, d, half), (0.7, nv[0] * 0.7, nv[1] * 0.7))):
            P = [(w0, *p0), (w0, *p1), (w1, *r1), (w1, *r0)]
            m3 = Vector(m)
            g = (Vector(P[1]) - Vector(P[0])).cross(Vector(P[2]) - Vector(P[0]))
            emit(P, [m] * 4, [[0, 1, 2, 3] if g.dot(m3) > 0 else [3, 2, 1, 0]], mat)


WINDOW = 'gloss:#141b21:1'


def pane_side(s, pts, x=1.262):
    """A dark window on the side s of a cab, its corners (y, z) counter-clockwise from the right-hand side."""
    f = list(range(len(pts)))
    emit([(s * x, y, z) for y, z in pts], [(s, 0, 0)] * len(pts), [f if s > 0 else f[::-1]], WINDOW)


def table_football(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.78), (1.4, 0.76, 0.26), WALNUT, 0.012)
        box((0, 0, 0.915), (1.28, 0.64, 0.01), 'smooth:#3f8a4a:1', 0)
        for s in (-1, 1):
            box((0, s * 0.35, 0.94), (1.4, 0.06, 0.08), WALNUT, 0.008)
            box((s * 0.67, 0, 0.94), (0.06, 0.76, 0.08), WALNUT, 0.008)
            for v in (-0.3, 0.3):
                box((s * 0.6, v, 0.33), (0.09, 0.09, 0.66), WALNUT, 0.01)
        for k in range(6):
            u = -0.5 + 0.2 * k
            s = 1 if k % 2 else -1
            cyl((u, s * 0.1, 0.99), 0.008, 1.12, CHROME, 'y', 8)
            cyl((u, s * 0.7, 0.99), 0.018, 0.12, RUBBER, 'y', 10)
            for j in range(3):
                box((u, -0.2 + 0.2 * j, 0.965), (0.025, 0.03, 0.09), ('gloss:#a3231d:1', 'gloss:#f1ede2:1')[k % 2], 0.008)
        solid((0, 0, 0.5), (1.4, 0.8, 1.0))
