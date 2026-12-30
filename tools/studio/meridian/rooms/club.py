"""The inside of the Tideglass beach club, in the building's own metres (see places_trade.club), its floor at z = 0."""
from roomparts import *

H = 3.8 - SILL
FAR = ('floor', 'rig', 'bar', 'booths', 'stage', 'tank')
HIDDEN = ('store', 'green', 'wc', 'office')
DEEP, SEA, CORAL, SAND, SUNNY, PINK, NIGHT = '#0b3b46', '#0e7f8b', '#e8795a', '#f3e6cb', '#f2c14e', '#ff5fa2', '#14182b'
TEAL, BLACK, STRIP = f'steel:{SEA}:1', 'steel:#1b1f24:1', 'smooth:#20262b:1'
SHELLS, CEIL = [(1.05, f'plaster:{DEEP}'), (H, f'plaster:{SAND}')], 'plaster:#2a6872'
STAGE = [(H, 'plaster:#262a3c')]
SLAT = 'wood:#b98a56'
W, S, E, N = -17.7, -1.7, 17.7, 16.7
IN = 0.08                                            # half an inside wall
BARX, BACK, NOOK, WING, OFF = -14.0, 12.08, 2.08, 5.52, 11.5      # the inside walls, at their middle
TANK = (-17.2, -14.5, 0.8, 2.05)
GAPS = ((-16, -10.5), (-9, -3.5), (-1.8, 1.8), (3.5, 9), (10.5, 16))


# --- Openings ---------------------------------------------------------------------------------------------------------------------

def windows():
    with into('frames'):
        for a, b in GAPS:                                    # the sea side stands open, its glass folded away
            top = 2.9 - SILL
            opening('y', S, a, b, 0, top)
            for x in (a + 0.02, b - 0.02):
                box((x, S - 0.15, top / 2), (0.04, 0.34, top), TEAL, 0.005)
            box(((a + b) / 2, S - 0.15, top - 0.02), (b - a, 0.34, 0.04), TEAL, 0.005)
            slab(a, b, S - 0.3, S, 0.002, 'wood:#a88a66', step=2)
            box(((a + b) / 2, S - 0.15, 0.004), (b - a, 0.05, 0.008), STEEL, 0)
            if b - a < 4:
                continue
            for s, x in ((1, a + 0.08), (-1, b - 0.08)):
                for k in range(3):
                    with at(x + s * 0.075 * k, S - 0.3, 0):
                        for u in (-0.03, -0.75):
                            box((0, u, 1.35), (0.045, 0.06, 2.6), TEAL, 0.004)
                        for z in (0.09, 2.62):
                            box((0, -0.39, z), (0.045, 0.72, 0.08), TEAL, 0.004)
                        box((0, -0.39, 1.35), (0.008, 0.68, 2.5), 'glass:#bfe0e2:.16', 0)
                solid((x + s * 0.075, S - 0.7, 1.35), (0.22, 0.78, 2.7))
        for axis, at_, c, look, blind in (('x', W, 0.2, 1, 0), ('x', W, 7.5, 1, 0.5), ('x', W, 12.5, 1, 0.5), ('x', E, 2.5, -1, 0), ('x', E, 7.5, -1, 0), ('x', E, 14.4, -1, 0.5)):
            opening(axis, at_, c - 0.9, c + 0.9, 1.0 - SILL, 2.7 - SILL)
            window_in(axis, at_, c - 0.9, c + 0.9, 1.0 - SILL, 2.7 - SILL, look, 0.2, blind, TEAL)
        a, b, lo, hi = 14.0, 17.0, 1.25, 2.35                # the owner looks at the floor
        opening('y', BACK, a, b, lo, hi)
        for k in range(4):
            box((min(max(a + k, a + 0.025), b - 0.025), BACK, (lo + hi) / 2), (0.05, 0.2, hi - lo), BLACK, 0.004)
        for z in (lo + 0.025, hi - 0.025):
            box(((a + b) / 2, BACK, z), (b - a, 0.2, 0.05), BLACK, 0.004)
        box(((a + b) / 2, BACK, (lo + hi) / 2), (b - a, 0.01, hi - lo), 'glass:#8fa6ac:.28', 0)
        solid(((a + b) / 2, BACK, (lo + hi) / 2), (b - a, 0.1, hi - lo))


def doorways():
    leaf_wood('wing_wood', 1.0, mat='wood:#7d5a38')
    leaf_wood('wing_shut', 1.0, glass=False, mat='wood:#7d5a38')
    leaf_steel('wing_back', 0.8, colour=SEA)
    doorway('back', 'y', 16.85, -16.0, 1.6, 'wing_back', 88, True, 0.3, BLACK, floor='concrete:#a8a49a', prompt='Open / close the doors')
    doorway('store', 'x', BARX, 11.2, 1.0, 'wing_wood', 92, mat=BLACK)
    doorway('green_store', 'x', BARX, 15.4, 1.0, 'wing_wood', 92, mat=BLACK)
    doorway('green', 'y', BACK, -7.0, 1.0, 'wing_shut', 92, mat=BLACK)
    doorway('wc', 'y', BACK, 10.6, 1.0, 'wing_shut', 92, mat=BLACK)
    doorway('office', 'y', BACK, 12.5, 1.0, 'wing_shut', 92, mat=BLACK)


# --- The hall ----------------------------------------------------------------------------------------------------------------------

def hall():
    a, b, c, d = BARX + IN, BACK - IN, WING - IN, NOOK - IN
    with into('hall_shell'):
        for x0, x1, y0, y1 in ((W, E, S, d), (a, E, d, b), (-c, c, b, N)):
            slab(x0, x1, y0, y1, 0, 'terrazzo:#d9cbb0', 1, step=0.45)
            slab(x0, x1, y0, y1, H, CEIL, -1, step=0.6, col=False)
        for axis, at_, u, v, look, walls in (('y', S, W, E, 1, SHELLS), ('x', W, S, d, 1, SHELLS), ('y', d, W, a, -1, SHELLS), ('x', a, d, b, 1, SHELLS), ('y', b, a, -c, -1, SHELLS),
                                             ('y', b, c, E, -1, SHELLS), ('x', E, S, b, -1, SHELLS), ('x', -c, b, N, 1, STAGE), ('x', c, b, N, -1, STAGE), ('y', N, -c, c, -1, STAGE)):
            bands(axis, at_, u, v, look, walls, BRASS, BLACK)
    with into('rig'):
        for y, m in ((0.4, CORAL), (d + 0.05, SEA), (11.4, PINK)):           # beams with a line of light on them
            box(((a + E) / 2, y, H - 0.14), (E - a - 0.02, 0.24, 0.28), 'wood:#6d4a30', 0.006)
            for s in (-1, 1):
                box(((a + E) / 2, y + s * 0.128, H - 0.2), (E - a - 0.4, 0.014, 0.03), f'glow:{m}', 0)
        # a square of truss over the dance floor, lamps under it
        z = 3.28
        for (x0, y0), (x1, y1) in (((-4.6, 2.7), (4.6, 2.7)), ((4.6, 2.7), (4.6, 10.5)), ((4.6, 10.5), (-4.6, 10.5)), ((-4.6, 10.5), (-4.6, 2.7))):
            L = math.hypot(x1 - x0, y1 - y0)
            with at((x0 + x1) / 2, (y0 + y1) / 2, z, math.degrees(math.atan2(y1 - y0, x1 - x0))):
                for v in (-0.11, 0.11):
                    for h in (-0.11, 0.11):
                        tube([(-L / 2 - 0.11, v, h), (L / 2 + 0.11, v, h)], 0.02, STEEL, 6)
                n = round(L / 0.36)
                for k in range(n):
                    p, q = -L / 2 + L * k / n, -L / 2 + L * (k + 1) / n
                    s = 0.11 if k % 2 else -0.11
                    for v in (-0.11, 0.11):
                        tube([(p, v, s), (q, v, -s)], 0.009, STEEL, 4)
                for k in range(4):
                    mover(-L / 2 + L * (k + 0.5) / 4, 0, -0.13, k * 50 + 20, (PINK, '#58c8ff', SUNNY, '#9a6bff')[k])
        for x in (-4.6, 4.6):
            for y in (2.7, 10.5):
                tube([(x, y, z + 0.1), (x, y, H)], 0.012, STEEL, 5)
        ball(0, 6.6, 2.92, 0.4)
    with into('hall_lights'):
        for x, y, c, p in ((-2.6, 4.6, '#c79bff', 150), (2.6, 4.6, '#ff9fd0', 150), (-2.6, 8.6, '#8fd4ff', 150), (2.6, 8.6, '#c79bff', 150)):
            light((x, y, 3.1), p, (0.5, 0.5), c)
        for x, y in ((-15.8, 0.2), (-8.6, 0.6), (0, 0.6), (8.6, 0.6), (15.4, -0.2), (9.0, 4.0), (9.0, 8.4), (-7.4, 4.0), (-7.4, 8.4)):
            basket(x, y, 2.7)
        for k, (x, y, c, r) in enumerate(((-10.6, 7.0, '#ffd08a', 9), (-2.6, 4.6, '#c08aff', 9), (2.6, 8.6, '#ff86c2', 9), (13.4, 6.6, '#ffb48f', 9), (-11.0, 0.4, '#ffdca8', 9), (8.6, 0.6, '#ffdca8', 9))):
            lamp(f'hall_{k}', (x, y, 2.6), c, r, 0.55, 0)


def basket(x, y, z, r=0.3, power=52):
    """A lamp of woven cane."""
    prof = [(0.05, 0.34), (r * 0.6, 0.3), (r * 0.95, 0.16), (r, 0.02), (r * 0.94, -0.06)]
    for k in range(22):
        a = math.tau * k / 22
        tube([(x + q * math.cos(a), y + q * math.sin(a), z + h) for q, h in prof], 0.0055, 'wood:#d8b07a', 4)
    for q, h in prof[1:]:
        tube([(x + q * math.cos(a), y + q * math.sin(a), z + h) for a in np.linspace(0, math.tau, 25)], 0.008, 'wood:#c49a62', 4)
    lathe([(0, -0.02), (0.07, 0.03), (0.075, 0.09), (0.03, 0.17)], 'glow:#ffe2b0', 14, (x, y, z + 0.04))
    tube([(x, y, z + 0.2), (x, y, H)], 0.007, DARK, 5)
    light((x, y, z - 0.08), power, (0.4, 0.4), '#ffdcae')


def mover(x, y, z, turn, colour):
    """A lamp that can turn, hung upside down, its face down and out."""
    with at(x, y, z, turn):
        box((0, 0, -0.05), (0.22, 0.18, 0.1), BLACK, 0.012)
        for s in (-1, 1):
            box((s * 0.12, 0, -0.17), (0.035, 0.1, 0.2), BLACK, 0.008)
        with at(m=Matrix.Translation((0, 0, -0.22)) @ Matrix.Rotation(math.radians(32), 4, 'X')):
            lathe([(0, 0.11), (0.07, 0.1), (0.09, 0.03), (0.09, -0.1), (0.075, -0.1)], BLACK, 16)
            lathe([(0.0, -0.095), (0.078, -0.095)][::-1], f'glow:{colour}', 16)


def ball(x, y, z, r, seg=30, rows=15):
    """The mirror ball: small flat mirrors, each with its own way to look."""
    P, Q, F = [], [], []
    for j in range(rows):
        p, q = (math.pi * (j + i) / rows - math.pi / 2 for i in (0, 1))
        for k in range(seg):
            a, b = (math.tau * (k + i) / seg for i in (0.04, 0.96))
            c = [Vector((math.cos(h) * math.cos(t), math.cos(h) * math.sin(t), math.sin(h))) for t, h in ((a, p + .01), (b, p + .01), (b, q - .01), (a, q - .01))]
            n = sum(c, Vector()).normalized()
            i = len(P)
            P += [tuple(Vector((x, y, z)) + v * r) for v in c]
            Q += [tuple(n)] * 4
            F.append([i, i + 1, i + 2, i + 3])
    emit(P, Q, F, 'metal:#eef2f6:1')
    lathe([(0, -r * .97), *((r * .97 * math.cos(h), r * .97 * math.sin(h)) for h in np.linspace(-1.4, 1.4, 9)), (0, r * .97)], DARK, 20, (x, y, z))
    cyl((x, y, z + r + 0.03), 0.05, 0.08, STEEL, seg=12)
    tube([(x, y, z + r), (x, y, H)], 0.01, STEEL, 5)


def dance():
    x0, y0 = -4.5, 2.6
    r = random.Random(5)
    with into('floor'):
        frame_on_floor(x0 - 0.12, y0 - 0.12, x0 + 9.12, y0 + 8.12, 0.12, BRASS, 0.006)
        slab(x0, x0 + 9, y0, y0 + 8, 0.005, 'smooth:#14161c:1', 1, step=1.5, col=False)
        for i in range(9):
            for j in range(8):
                u, v, g = x0 + i, y0 + j, 0.03
                c = r.choice(('#2fa3a8', CORAL, SUNNY, '#8e6bb0', '#3c74a8', PINK))
                lit = (i * 3 + j * 5) % 7 < 4
                q = [(u + g, v + g), (u + 1 - g, v + g), (u + 1 - g, v + 1 - g), (u + g, v + 1 - g)]
                flat(q, 0.01, f'glow:{c}' if lit else f'gloss:{c}:1')
                if lit:
                    light((u + 0.5, v + 0.5, 0.05), 5, (0.8, 0.8), c, True)
        slab(-1.25, 1.25, S, y0 - 0.12, 0.006, 'carpet:#9c3f33', 1, step=0.5, col=False)
    with into('hall'):
        for s in (-1, 1):
            rope([(s * 1.55, -0.9), (s * 1.55, 0.5), (s * 1.55, 1.9)], f'cloth:{CORAL}')
        for x in (-5.35, 5.35):                              # four columns, a mosaic of shell and brass round them
            for y in (1.9, 11.35):
                lathe([(0.34, 0), (0.34, 0.14), (0.28, 0.17), (0.28, H - 0.3), (0.36, H - 0.05), (0.36, H)], 'plaster:#f3e6cb', 28, (x, y, 0))
                for z in (0.2, 1.05, 2.9):
                    lathe([(0.281, z), (0.3, z + 0.01), (0.3, z + 0.05), (0.281, z + 0.06)], BRASS, 28, (x, y, 0))
                lathe([(0.284, 0.26), (0.284, 1.05)], f'gloss:{SEA}:1', 28, (x, y, 0))
                solid((x, y, H / 2), (0.56, 0.56, H))
        for k, (x, y) in enumerate(((-7.3, 0.6), (7.3, 0.6), (9.0, 4.0), (9.0, 8.4), (-7.4, 4.0), (-7.4, 8.9))):
            high_table(x, y, k)
        nameplate('s_stage', -7.0, BACK - IN, '-y', 2.7, 0.8)
        nameplate('s_toilets', 10.6, BACK - IN, '-y', 2.7, 0.85)
        nameplate('s_office', 12.5, BACK - IN, '-y', 2.7, 0.7)
        nameplate('s_staff', BARX + IN, 11.2, '+x', 2.7, 0.85)
        nameplate('s_exit', 0, S, '+y', 3.1, 0.55)
        for n, x, y, f, w in (('fullmoon', -9.4, BACK - IN, '-y', 0.95), ('dj', -11.0, BACK - IN, '-y', 0.95), ('dj', 7.0, BACK - IN, '-y', 0.95), ('surf', 8.6, BACK - IN, '-y', 0.95), ('rules', -2.65, S, '+y', 0.8), ('fullmoon', 2.65, S, '+y', 0.8)):
            framed(n, x, y, 1.9, w, f, BRASS, 0.025)
        disc('emblem', (E, 0.2, 2.35), 0.55, '-x', 44, BRASS, 0.03)
        for x in (-9.75, 9.75):                              # boards between the openings, to look at
            surfboard(x, S + 0.09, 180, CORAL if x < 0 else SEA)
        for x, y, s in ((-13.3, 1.3, 1.9), (6.6, 11.3, 1.8), (-10.2, 11.5, 1.2), (13.6, -1.1, 1.4), (-17.1, -1.15, 1.7)):
            pot(x, y, s)
        extinguisher(9.75 - 0.5, BACK - IN, 0.75, '-y')
        extinguisher(-12.35, BACK - IN, 0.75, '-y')
        camera(E - 0.05, 11.6, 3.2, '-x', 40)
        camera(BARX + IN + 0.05, 2.4, 3.2, '+x', -30)
        clam(16.45, -0.55, 300)


def high_table(x, y, k):
    lathe([(0, 0), (0.24, 0), (0.24, 0.015), (0.035, 0.04), (0.03, 1.03), (0.12, 1.05), (0.37, 1.055), (0.38, 1.07), (0.37, 1.085), (0, 1.085)], BLACK, 26, (x, y, 0))
    lathe([(0.365, 1.0855), (0, 1.0855)], f'terrazzo:{SAND}', 26, (x, y, 0))
    solid((x, y, 0.55), (0.6, 0.6, 1.1))
    cyl((x, y, 1.125), 0.035, 0.08, 'glow:#ffcf8a', seg=12)
    glass(x + 0.2, y + 0.08, 1.086, k)
    if k % 2:
        glass(x - 0.14, y - 0.17, 1.086, k + 2)
    for j in range(3):
        a = math.radians(k * 40 + j * 120)
        stool(x + 0.72 * math.cos(a), y + 0.72 * math.sin(a), (CORAL, SEA)[k % 2])


def stool(x, y, c):
    lathe([(0, 0), (0.2, 0), (0.2, 0.012), (0.03, 0.035), (0.024, 0.7), (0.07, 0.715)], BRASS, 18, (x, y, 0))
    lathe([(0, 0.715), (0.18, 0.715), (0.195, 0.74), (0.19, 0.785), (0.13, 0.8), (0, 0.8)], f'cloth:{c}', 20, (x, y, 0))
    tube([(x + 0.14 * math.cos(a), y + 0.14 * math.sin(a), 0.28) for a in np.linspace(0, math.tau, 19)], 0.009, BRASS, 6)
    solid((x, y, 0.4), (0.32, 0.32, 0.8))


DRINK = ('#e8795a', '#58b8d8', '#e8c23a', '#d85a8a', '#8ac86a')


def glass(x, y, z, k=0):
    """Something cold with a straw, or a glass with a stem."""
    c = DRINK[k % 5]
    if k % 2:
        lathe([(0.028, 0.004), (0.033, 0.1)], f'gloss:{c}:1', 12, (x, y, z))
        lathe([(0, 0), (0.031, 0), (0.038, 0.14)], 'glass:#e8f4f4:.25', 12, (x, y, z))
        lathe([(0.033, 0.1), (0, 0.1)], f'gloss:{c}:1', 12, (x, y, z))
        tube([(x, y, z + 0.02), (x + 0.02, y, z + 0.15), (x + 0.045, y, z + 0.18)], 0.0035, f'smooth:{PINK}:1', 5)
    else:
        lathe([(0, 0), (0.034, 0), (0.004, 0.008), (0.004, 0.09), (0.052, 0.15)], 'glass:#e8f4f4:.35', 14, (x, y, z))
        lathe([(0.045, 0.142), (0, 0.142)], f'gloss:{c}:1', 14, (x, y, z))


def surfboard(x, y, turn, colour):
    """Upright on the wall, seen from -y."""
    with at(x, y, 0.3, turn):
        zs = np.linspace(0, 2.1, 17)
        w = lambda z: 0.26 * math.sin(math.pi * min(max((z + 0.05) / 2.2, 0.0), 1.0)) ** 0.55
        left, right = [(-w(z), z) for z in zs], [(w(z), z) for z in zs]
        for s, d in ((-1, -0.03), (1, 0.03)):
            for m, k, e in ((f'gloss:{SAND}:1', 1.0, 0.0), (f'gloss:{colour}:1', 0.34, 0.001)):
                P = [(a * k, d + s * e, z) for a, z in right + left[::-1]]
                n = len(P)
                P.append((0, d + s * e, 1.05))
                emit(P, [(0, s, 0)] * (n + 1), [([n, i, (i + 1) % n] if s < 0 else [n, (i + 1) % n, i]) for i in range(n)], m)
        ring = right + left[::-1]
        for (a, z), (b, q) in zip(ring, ring[1:] + ring[:1]):
            n = Vector((q - z, 0, -(b - a))).normalized()
            emit([(a, -0.03, z), (a, 0.03, z), (b, 0.03, q), (b, -0.03, q)], [tuple(n)] * 4, [[3, 2, 1, 0]], f'gloss:{SAND}:1', round=True)
        for z in (0.5, 1.6):
            box((0, 0.05, z), (0.3, 0.06, 0.04), SLAT, 0.004)


def clam(x, y, turn):
    """A shell as big as a throne; everybody has their picture taken in it. It looks towards -y."""
    with at(x, y, 0, turn):
        n, m = 73, 9
        for side in (-1, 1):
            P, F = [], []
            for i in range(n):
                a = math.pi * (0.03 + 0.94 * i / (n - 1))
                rib = 0.5 + 0.5 * math.cos(a * 22)
                for j in range(m):
                    t = 0.12 + 0.88 * j / (m - 1)
                    q = 1.12 * t * (1 + 0.05 * rib * t)
                    P.append((q * math.cos(a), 0.34 + 0.26 * t * t + side * 0.012 - 0.05 * rib * t, 0.42 + q * 1.04 * math.sin(a)))
            for i in range(n - 1):
                for j in range(m - 1):
                    q = [i * m + j, i * m + j + 1, (i + 1) * m + j + 1, (i + 1) * m + j]
                    F.append(q[::-1] if side < 0 else q)
            nn = [Vector() for _ in P]
            for f in F:
                g = (Vector(P[f[1]]) - Vector(P[f[0]])).cross(Vector(P[f[2]]) - Vector(P[f[0]]))
                for k in f:
                    nn[k] += g
            emit(P, [tuple(v.normalized()) for v in nn], F, 'gloss:#f3c9b4:1' if side < 0 else f'gloss:{CORAL}:1', round=True)
        lathe([(0, 0.0), (0.5, 0.0), (0.62, 0.12), (0.78, 0.36), (0.8, 0.42), (0.74, 0.42), (0, 0.36)], f'gloss:{CORAL}:1', 34)
        lathe([(0.7, 0.4), (0.66, 0.5), (0.5, 0.54), (0, 0.55)], f'cloth:{SAND}', 30)
        lathe([(0, -0.13), (0.09, -0.09), (0.13, 0), (0.09, 0.09), (0, 0.13)], 'metal:#fbf4ea:1', 20, (-0.42, -0.12, 0.66))
        solid((0, 0, 0.27), (1.3, 1.2, 0.54))
        solid((0, 0.5, 0.9), (1.9, 0.2, 1.3))


# --- The bar --------------------------------------------------------------------------------------------------------------------------

BOTTLE = ('#5a1a10', '#2f6f3a', '#c88a2a', '#d8e4e6', '#1c2430', '#58a0c8', '#a84a2a')


def bottle(k, x, y, z, h=0.3):
    lathe([(0, 0), (0.036, 0), (0.037, h * 0.58), (0.014, h * 0.78), (0.013, h * 0.97), (0.016, h * 0.975), (0.016, h), (0, h)], f'gloss:{BOTTLE[k % 7]}:1', 9, (x, y, z))
    pic(f'label{k % 6}', (x, y - 0.0385, z + h * 0.32), 0.052)


def bar():
    """Its own metres: customers on the -y side, the shelves on the wall at y = 2.87."""
    r = random.Random(11)
    with at(-11.05, 6.75, 0, 90):
        L = 7.0
        with into('bar'):
            box((0, 0.04, 0.53), (L, 0.56, 1.06), 'wood:#6d4a30', 0.006)
            for k in range(58):                              # a front of round sticks, lit from under the top
                cyl((-L / 2 + 0.06 + 0.1207 * k, -0.25, 0.57), 0.045, 0.9, f'gloss:{SEA}:1' if k % 8 < 6 else BRASS, seg=8, bevel=0)
            box((0, -0.24, 0.06), (L, 0.08, 0.12), BLACK, 0)
            box((0, 0, 1.085), (L + 0.14, 0.78, 0.05), f'terrazzo:{SAND}', 0.012)
            box((0, -0.3, 1.052), (L - 0.1, 0.02, 0.012), 'glow:#ffcf8a', 0)
            tube([(-L / 2, -0.42, 0.2), (L / 2, -0.42, 0.2)], 0.022, BRASS, 8)
            for k in range(6):
                tube([(-L / 2 + 0.2 + 1.32 * k, -0.28, 0.2), (-L / 2 + 0.2 + 1.32 * k, -0.42, 0.2)], 0.014, BRASS, 6)
            solid((0, 0, 0.56), (L + 0.1, 0.76, 1.12))
            # the wall behind: cupboards, a counter, light behind the bottles
            y = 2.87
            box((0, y - 0.3, 0.44), (L + 0.4, 0.58, 0.88), 'wood:#6d4a30', 0.006)
            for k in range(8):
                u = -3.24 + 0.925 * k
                if k in (2, 3, 4):                           # glass doors with cold bottles
                    box((u, y - 0.6, 0.46), (0.88, 0.02, 0.74), BLACK, 0.004)
                    box((u, y - 0.612, 0.46), (0.78, 0.006, 0.64), 'glow:#bfe0ee', 0)
                    for j in range(8):
                        for z in (0.17, 0.48):
                            lathe([(0.034, 0), (0.034, 0.16), (0.013, 0.22), (0.013, 0.26)], f'gloss:{("#5a3a14", "#2f6f3a", "#d8e4e6")[(k + j // 3) % 3]}:1', 7, (u - 0.335 + 0.096 * j, y - 0.632, z))
                    box((u + 0.36, y - 0.64, 0.5), (0.02, 0.03, 0.4), STEEL, 0.004)
                else:
                    box((u, y - 0.6, 0.46), (0.9, 0.02, 0.76), f'smooth:{SEA}:1', 0.004)
                    box((u + 0.36, y - 0.62, 0.7), (0.016, 0.02, 0.14), BRASS, 0.003)
            box((0, y - 0.31, 0.9), (L + 0.46, 0.64, 0.04), f'terrazzo:{SAND}', 0.008)
            solid((0, y - 0.3, 0.46), (L + 0.4, 0.62, 0.92))
            box((0, y - 0.012, 1.7), (L + 0.2, 0.02, 1.3), 'glow:#f0a878', 0)
            for x in np.linspace(-L / 2 - 0.1, L / 2 + 0.1, 6):
                box((x, y - 0.14, 1.68), (0.05, 0.28, 1.52), 'wood:#6d4a30', 0.004)
            for j, z in enumerate((1.22, 1.62, 2.02, 2.42)):
                box((0, y - 0.14, z), (L + 0.2, 0.28, 0.03), 'wood:#6d4a30', 0.004)
            for j, z in enumerate((0.92, 1.235, 1.635, 2.035)):
                for k in range(56):
                    u = -L / 2 + 0.06 + 0.123 * k
                    if min(abs(u - q) for q in np.linspace(-L / 2 - 0.1, L / 2 + 0.1, 6)) > 0.07 and r.random() < (0.35 if j == 0 else 0.86):
                        bottle((k // 3 + j * 2) % 7 if r.random() < 0.8 else r.randrange(7), u, y - 0.15, z, r.uniform(0.25, 0.32))
            light((0, y - 0.6, 2.3), 60, (6.5, 0.2), '#ffc79a')
            letters('BAR', (0, y - 0.05, 2.98), 0.62, 0.07, f'glow:{CORAL}')
        with into('bar_things'):
            for x in (-2.4, -2.05, -1.7):                    # beer from the tap
                cyl((x, 0.06, 1.14), 0.035, 0.05, BRASS, seg=14)
            lathe([(0.05, 1.1), (0.05, 1.42), (0, 1.45)], BRASS, 16, (-2.4, 0.06, 0))
            lathe([(0.05, 1.1), (0.05, 1.42), (0, 1.45)], BRASS, 16, (-1.7, 0.06, 0))
            cyl((-2.05, 0.06, 1.4), 0.055, 0.86, BRASS, 'x', 16)
            for k, x in enumerate((-2.35, -2.15, -1.95, -1.75)):
                tube([(x, 0.1, 1.4), (x, 0.2, 1.38), (x, 0.21, 1.31)], 0.012, BRASS, 7)
                box((x, 0.12, 1.54), (0.05, 0.03, 0.2), ('gloss:#f3e6cb:1', f'gloss:{CORAL}:1', f'gloss:{SEA}:1', f'gloss:{SUNNY}:1')[k], 0.01)
            box((-2.05, 0.22, 1.117), (0.9, 0.2, 0.014), STEEL, 0.004)
            register(1.2, 0.05, 1.11, 180)
            for k, (x, v) in enumerate(((-3.1, -0.12), (-0.6, -0.16), (0.1, -0.05), (2.4, -0.14), (3.0, -0.1))):
                glass(x, v, 1.11, k)
            for k in range(4):                               # shakers, fruit, a board to cut it on
                lathe([(0, 0), (0.035, 0), (0.045, 0.15), (0.03, 0.18), (0.028, 0.22), (0, 0.23)], CHROME, 14, (-0.1 + 0.13 * k, 0.24, 1.11))
            box((2.1, 0.2, 1.12), (0.36, 0.22, 0.02), SLAT, 0.004)
            for k in range(7):
                c = ('#8ac23a', '#f2c14e', '#e8893a')[k % 3]
                lathe([(0, -0.032), (0.026, -0.02), (0.034, 0), (0.026, 0.02), (0, 0.032)], f'gloss:{c}:1', 12, (1.98 + 0.075 * (k % 4), 0.17 + 0.07 * (k // 4), 1.163))
            with at(2.9, 2.5, 0.92):                         # the coffee machine
                box((0, 0, 0.2), (0.62, 0.42, 0.36), CHROME, 0.02)
                box((0, -0.05, 0.02), (0.62, 0.5, 0.04), BLACK, 0.006)
                for s in (-0.15, 0.15):
                    cyl((s, -0.24, 0.2), 0.035, 0.05, BLACK, seg=14)
                    box((s, -0.33, 0.19), (0.025, 0.14, 0.02), BLACK, 0.004)
            # a rack over the counter, glasses upside down
            for v in (-0.2, 0.2):
                tube([(-3.3, v, 2.42), (3.3, v, 2.42)], 0.016, BRASS, 6)
            for x in np.linspace(-3.2, 3.2, 5):
                tube([(x, -0.2, 2.42), (x, 0.2, 2.42)], 0.012, BRASS, 6)
                tube([(x, 0, 2.42), (x, 0, H)], 0.012, BRASS, 6)
            for k in range(38):
                x = -3.1 + 0.165 * k
                for v in (-0.1, 0.1):
                    lathe([(0.032, 0), (0.004, -0.008), (0.004, -0.08), (0.03, -0.1), (0.036, -0.15), (0.03, -0.19)], 'glass:#eaf6f6:.35', 8, (x, v, 2.4))
            for k in range(4):
                x = -2.6 + 1.73 * k
                lathe([(0.12, 0), (0.1, 0.12), (0.03, 0.17)], BRASS, 20, (x, -0.02, 2.0))
                lathe([(0, 0.02), (0.05, 0.03), (0.055, 0.08)], GLOW, 12, (x, -0.02, 2.0))
                tube([(x, -0.02, 2.16), (x, -0.02, 2.42)], 0.005, DARK, 4)
                light((x, -0.02, 1.99), 26, (0.2, 0.2), '#ffcf96')
            for x in (-3.0, -2.05, -1.1, -0.15, 1.85, 2.8):
                stool(x, -0.85, CORAL)
    with into('bar_things'):
        framed('cocktails', BARX + IN, 2.53, 1.85, 0.72, '+x', BRASS)
        slab(-13.2, -11.5, 3.3, 10.2, 0.006, 'cloth:#2b3034', 1, step=0.8, col=False)


# --- The aquarium ---------------------------------------------------------------------------------------------------------------------

def fish(x, y, z, turn, long, colour, second):
    """Its nose to +x."""
    with at(x, y, z, turn):
        lathe([(0, long * 0.5), (long * 0.12, long * 0.36), (long * 0.2, long * 0.1), (long * 0.15, -long * 0.2), (long * 0.04, -long * 0.36), (0, -long * 0.36)][::-1], f'gloss:{colour}:1', 12, axis='x')
        for s in (-1, 1):
            f = [0, 1, 2, 3]
            emit([(-long * .32, 0, 0), (-long * .58, 0, long * .2), (-long * .5, 0, 0), (-long * .58, 0, -long * .2)], [(0, s, 0)] * 4, [f if s > 0 else f[::-1]], f'gloss:{second}:1')
            f = [0, 1, 2]
            emit([(long * .12, 0, long * .18), (-long * .22, 0, long * .3), (-long * .2, 0, long * .1)], [(0, s, 0)] * 3, [f[::-1] if s > 0 else f], f'gloss:{second}:1')
            cyl((long * .36, s * long * .085, long * .05), long * .025, 0.004, DARK, 'y', 8, 0)


def gary(x, y, z, turn):
    """The shark of the house, a metre long and very calm. His nose is to +x."""
    skin, belly = 'gloss:#8a99a3:1', 'gloss:#e6e6de:1'
    spine = [(0.5, 0.004), (0.47, 0.035), (0.4, 0.062), (0.28, 0.084), (0.12, 0.092), (-0.05, 0.08), (-0.22, 0.055), (-0.36, 0.028), (-0.46, 0.015)]
    n = 16
    with at(x, y, z, turn):
        for part, m in ((lambda a: math.sin(a) > -0.35, skin), (lambda a: math.sin(a) <= -0.35, belly)):
            P, Q, F = [], [], []
            for u, r in spine:
                for k in range(n + 1):
                    a = math.tau * k / n
                    P.append((u, 0.85 * r * math.cos(a), r * math.sin(a) * 1.05 + 0.03 * math.sin(u * 3)))
                    Q.append((0.15, math.cos(a), math.sin(a)))
            for i in range(len(spine) - 1):
                for k in range(n):
                    if part(math.tau * (k + 0.5) / n):
                        F.append([(i + 1) * (n + 1) + k, i * (n + 1) + k, i * (n + 1) + k + 1, (i + 1) * (n + 1) + k + 1])
            emit(P, Q, F, m, round=True)

        def fin(pts):
            f = list(range(len(pts)))
            c = Vector(pts[1]) - Vector(pts[0])
            q = c.cross(Vector(pts[2]) - Vector(pts[0])).normalized()
            emit(pts, [tuple(q)] * len(pts), [f], skin)
            emit(pts, [tuple(-q)] * len(pts), [f[::-1]], skin)
        fin([(0.12, 0, 0.09), (0.0, 0, 0.21), (-0.04, 0, 0.21), (-0.05, 0, 0.075)])
        fin([(-0.24, 0, 0.03), (-0.31, 0, 0.075), (-0.3, 0, 0.02)])
        fin([(-0.43, 0, 0.0), (-0.6, 0, 0.17), (-0.63, 0, 0.16), (-0.5, 0, -0.01), (-0.57, 0, -0.1), (-0.53, 0, -0.09)])
        for s in (-1, 1):
            fin([(0.2, s * 0.06, -0.02), (0.06, s * 0.21, -0.09), (0.03, s * 0.2, -0.09), (0.08, s * 0.06, -0.03)])
            cyl((0.4, s * 0.05, 0.05), 0.008, 0.006, DARK, 'y', 8, 0)
            for k in range(4):
                box((0.27 - 0.022 * k, s * 0.0735, 0.035), (0.003, 0.004, 0.045), 'smooth:#5a666e:1', 0)


def tank():
    a, b, lo, hi = TANK
    opening('y', NOOK, a, b, lo, hi)
    back = 3.0
    r = random.Random(21)
    with into('tank'):
        for x in (a + 0.03, b - 0.03):
            box((x, NOOK - 0.02, (lo + hi) / 2), (0.06, 0.24, hi - lo), BRASS, 0.006)
        for z in (lo + 0.03, hi - 0.03):
            box(((a + b) / 2, NOOK - 0.02, z), (b - a, 0.24, 0.06), BRASS, 0.006)
        box(((a + b) / 2, back, (lo + hi) / 2), (b - a, 0.02, hi - lo), 'glow:#1f86a8', 0)
        for x in (a + 0.01, b - 0.01):
            box((x, (NOOK + back) / 2, (lo + hi) / 2), (0.02, back - NOOK, hi - lo), 'gloss:#1a6a86:1', 0)
        box(((a + b) / 2, (NOOK + back) / 2, hi - 0.01), (b - a, back - NOOK, 0.02), 'glow:#bfeaf2', 0)
        box(((a + b) / 2, (NOOK + back) / 2, lo + 0.05), (b - a, back - NOOK, 0.1), 'plaster:#e8d3a2', 0)
        box(((a + b) / 2, NOOK - 0.06, (lo + hi) / 2), (b - a, 0.02, hi - lo), 'glass:#9fdcea:.13', 0)
        solid(((a + b) / 2, NOOK, (lo + hi) / 2), (b - a, 0.16, hi - lo))
        for k in range(9):                                   # rocks, coral, weed
            x, y = r.uniform(a + 0.2, b - 0.2), r.uniform(NOOK + 0.25, back - 0.15)
            q = r.uniform(0.08, 0.18)
            lathe([(0, 0), (q, 0.01), (q * 0.8, q * 0.7), (q * 0.4, q), (0, q * 1.05)], ('gloss:#8a7a6a:1', 'gloss:#a86a5a:1', 'gloss:#6f7a86:1')[k % 3], 9, (x, y, lo + 0.08))
        for k in range(8):
            x, y = a + 0.3 + 0.31 * k, r.uniform(NOOK + 0.35, back - 0.15)
            c = (CORAL, PINK, SUNNY, '#9a6bff')[k % 4]
            if k % 2:
                for j in range(7):
                    t = r.uniform(-0.5, 0.5)
                    tube([(x, y, lo + 0.1), (x + t * 0.1, y + r.uniform(-.05, .05), lo + 0.2), (x + t * 0.36, y + r.uniform(-.1, .1), lo + r.uniform(0.3, 0.45))], 0.014, f'gloss:{c}:1', 6)
            else:
                for j in range(6):
                    q, w_ = r.uniform(-0.09, 0.09), r.uniform(0.4, 0.95)
                    tube([(x + q, y, lo + 0.1), (x + q + 0.03, y, lo + 0.1 + w_ * 0.35), (x + q - 0.03, y, lo + 0.1 + w_ * 0.7), (x + q + 0.02, y, lo + 0.1 + w_)], 0.011, 'gloss:#3f8a4a:1', 5)
        for k in range(15):
            c, e = ((SUNNY, '#ffffff'), ('#ff8a3a', '#ffffff'), ('#58c8ff', SUNNY), (PINK, NIGHT))[k % 4]
            fish(r.uniform(a + 0.25, b - 0.25), r.uniform(NOOK + 0.15, back - 0.2), r.uniform(lo + 0.35, hi - 0.2), r.choice((0, 180)) + r.uniform(-25, 25), r.uniform(0.1, 0.19), c, e)
        gary(-15.8, NOOK + 0.4, hi - 0.42, 184)
        light(((a + b) / 2, NOOK + 0.4, hi - 0.05), 60, (2.4, 0.5), '#bff0ff')
        light(((a + b) / 2, NOOK - 0.4, 1.5), 14, (2.4, 0.3), '#7fd8ee')
        plate('s_shark', (a + b) / 2, NOOK - IN, hi + 0.22, 1.9)


# --- Sofas by the windows ---------------------------------------------------------------------------------------------------------------

def booths():
    with into('booths'):
        for k, y in enumerate((3.05, 6.7, 10.3)):
            c = (CORAL, SEA, CORAL)[k]
            m = f'cloth:{c}'
            with at(E, y, 0, 270):                           # its open side is -y
                w, d = 3.0, 2.5
                for (u, v), (p, q), t in (((0, -0.42), (w - 0.1, 0.72), None), ((-w / 2 + 0.36, -d / 2 - 0.36), (0.72, d - 0.8), -1), ((w / 2 - 0.36, -d / 2 - 0.36), (0.72, d - 0.8), 1)):
                    box((u, v, 0.09), (p - 0.1, q - 0.1, 0.18), BLACK, 0)
                    box((u, v, 0.32), (p, q, 0.28), m, 0.05)
                    solid((u, v, 0.23), (p, q, 0.46))
                n = 9
                for j in range(n):                           # ribs up the back
                    box((-w / 2 + 0.05 + (w - 0.1) * (j + 0.5) / n, -0.13, 0.72), ((w - 0.1) / n + 0.02, 0.2, 0.62), m, 0.05)
                for s in (-1, 1):
                    for j in range(7):
                        box((s * (w / 2 - 0.1), -0.2 - (d - 0.3) * (j + 0.5) / 7, 0.72), (0.2, (d - 0.3) / 7 + 0.02, 0.62), m, 0.05)
                    solid((s * (w / 2 - 0.1), -d / 2, 0.75), (0.2, d, 0.6))
                solid((0, -0.12, 0.7), (w, 0.24, 0.7))
                for j, (u, v, a) in enumerate(((-0.9, -0.36, 12), (0.95, -0.4, -16), (0.1, -0.33, 4))):
                    box((u, v, 0.62), (0.42, 0.16, 0.4), f'cloth:{(SUNNY, SAND, PINK)[(j + k) % 3]}', 0.06, rot=(-18, 0, a))
                with at(0, -1.45, 0):
                    lathe([(0, 0), (0.3, 0), (0.3, 0.02), (0.05, 0.05), (0.05, 0.62), (0.2, 0.64), (0.5, 0.645), (0.5, 0.67), (0, 0.67)], BRASS, 28)
                    lathe([(0.49, 0.6705), (0, 0.6705)], f'terrazzo:{SAND}', 28)
                    solid((0, 0, 0.33), (0.85, 0.85, 0.66))
                    cyl((0.05, 0.1, 0.71), 0.035, 0.08, 'glow:#ffcf8a', seg=12)
                    for j in range(3):
                        glass(0.28 * math.cos(j * 2 + k), 0.28 * math.sin(j * 2 + k), 0.671, j + k)
                    if k == 1:                               # a bucket with ice
                        lathe([(0, 0), (0.08, 0), (0.11, 0.2), (0.115, 0.2), (0.1, 0.18), (0, 0.17)], CHROME, 20, (-0.22, -0.05, 0.671))
                        bottle(1, -0.2, -0.04, 0.75, 0.32)
        for y in (1.42, 4.875, 8.5):                         # sticks between them
            for j in range(18):
                box((E - 0.12 - 0.145 * j, y, 1.2), (0.05, 0.08, 2.4), SLAT, 0)
            box((E - 1.32, y, 2.42), (2.64, 0.1, 0.06), SLAT, 0.004)
            solid((E - 1.32, y, 1.2), (2.64, 0.1, 2.4))
    with into('booths_lights'):
        for y in (3.05, 6.7, 10.3):
            basket(16.1, y, 2.45, 0.36, 60)


# --- The stage ----------------------------------------------------------------------------------------------------------------------------

def deck(x, y, z):
    box((x, y, z + 0.04), (0.44, 0.36, 0.08), BLACK, 0.008)
    lathe([(0, 0.085), (0.155, 0.085), (0.16, 0.095), (0.155, 0.1), (0.05, 0.102), (0, 0.102)][1:], 'gloss:#0d0f14:1', 32, (x - 0.03, y, z))
    cyl((x - 0.03, y, z + 0.104), 0.05, 0.004, f'gloss:{CORAL}:1', seg=20, bevel=0)
    tube([(x + 0.17, y - 0.12, z + 0.11), (x + 0.16, y + 0.06, z + 0.12), (x + 0.08, y + 0.08, z + 0.115)], 0.006, CHROME, 6)
    cyl((x + 0.17, y - 0.12, z + 0.1), 0.025, 0.04, CHROME, seg=12)


def speaker(x, y, z=0.0):
    """Two metres of it, towards -y."""
    with at(x, y, z):
        box((0, 0, 1.0), (0.9, 0.7, 2.0), STRIP, 0.02, col=True)
        box((0, -0.352, 1.0), (0.84, 0.01, 1.94), 'cloth:#2a2e34', 0)
        for h, q in ((0.42, 0.33), (1.13, 0.33), (1.72, 0.17)):
            with at(m=Matrix.Translation((0, -0.357, h)) @ Matrix.Rotation(math.radians(90), 4, 'X')):
                lathe([(q, 0.0), (q * 1.05, 0.02), (q * 0.96, 0.03), (q * 0.86, 0.005), (q * 0.4, -0.0), (q * 0.3, 0.03), (0, 0.045)][::-1], 'smooth:#4a5058:1', 26)
        disc('emblem', (0.32, -0.36, 1.86), 0.06, '-y', 20, None, 0.004)


def stage():
    x0, x1, y0, top = -WING + IN, WING - IN, 12.95, 0.36
    with into('stage'):
        box((0, (y0 + N) / 2, top / 2), (x1 - x0, N - y0, top), 'wood:#4a3a30', 0.008, col=True)
        for z, c in ((0.31, PINK), (0.06, '#58c8ff')):
            box((0, y0 - 0.004, z), (x1 - x0 - 0.1, 0.012, 0.025), f'glow:{c}', 0)
        for s in (-1, 1):                                    # a step at each side
            box((s * 4.75, y0 - 0.18, 0.09), (1.3, 0.36, 0.18), 'wood:#4a3a30', 0.006, col=True)
        w = 8.6
        h = w / shape('wall')
        box((0, N - 0.05, 0.62 + h / 2), (w + 0.12, 0.1, h + 0.12), BLACK, 0.01)
        pic('wall', (0, N - 0.103, 0.62 + h / 2), w, glow=1)
        light((0, N - 0.6, 2.0), 90, (8, 1.5), '#ff9fc0')
        for s in (-1, 1):                                    # bars of light beside it
            for k in range(3):
                box((s * (w / 2 + 0.25 + 0.24 * k), N - 0.03, 1.9), (0.06, 0.05, 2.7 - 0.5 * k), f'glow:{(PINK, "#58c8ff", SUNNY)[k]}', 0)
            speaker(s * 4.55, 14.2, top)
        # where the DJ stands: a desk like a wave
        with at(0, 14.1, top):
            for k in range(26):
                u = -1.5 + 0.12 * k
                q = 0.12 * math.cos(u * 1.1)
                box((u, -0.36 - q, 0.5), (0.085, 0.05, 1.0), f'gloss:{SEA if k % 4 else CORAL}:1', 0.006)
            box((0, -0.05, 0.5), (3.0, 0.6, 0.98), STRIP, 0.006)
            box((0, -0.12, 1.02), (3.3, 0.86, 0.05), f'terrazzo:{SAND}', 0.012)
            disc('emblem', (0, -0.53, 0.56), 0.32, '-y', 36, BRASS, 0.03)
            deck(-0.62, 0.02, 1.045)
            deck(0.62, 0.02, 1.045)
            box((0, 0.02, 1.09), (0.4, 0.36, 0.09), BLACK, 0.008)
            for i in range(4):
                for j in range(4):
                    cyl((-0.14 + 0.093 * i, 0.12 - 0.06 * j, 1.142), 0.012, 0.018, (f'gloss:{PINK}:1', CHROME)[j % 2], seg=10, bevel=0)
                box((-0.14 + 0.093 * i, -0.11, 1.142), (0.02, 0.035, 0.014), CHROME, 0.002)
            with at(-1.2, 0.0, 1.045, 180):
                screen('mixer', 0, 0, 0, 0.36, stand=0.03, tilt=-14)
            glass(1.15, 0.1, 1.045, 3)
            tube([(1.25, -0.15, 1.05), (1.25, -0.15, 1.4), (1.16, 0.0, 1.5)], 0.01, CHROME, 6)
            cyl((1.14, 0.03, 1.51), 0.026, 0.08, BLACK, 'y', 12)
            solid((0, -0.1, 0.52), (3.2, 0.8, 1.06))
        for k, x in enumerate((-2.6, 2.7)):                  # crates of records
            with at(x, 15.7, top, 8 - 20 * k):
                for s in (-1, 1):
                    box((s * 0.2, 0, 0.17), (0.02, 0.36, 0.34), SLAT, 0.004)
                    box((0, s * 0.17, 0.17), (0.4, 0.02, 0.34), SLAT, 0.004)
                for j in range(18):
                    box((-0.17 + 0.02 * j, 0, 0.19), (0.008, 0.31, 0.31), f'smooth:{(CORAL, SAND, SEA, NIGHT, SUNNY, PINK)[j * 5 % 6]}:1', 0, rot=(0, 5, 0))
                solid((0, 0, 0.18), (0.42, 0.38, 0.36))
    with into('stage_lights'):
        for x in (-2.8, 0, 2.8):
            mover(x, 13.3, H, 180, SUNNY)
            light((x, 13.4, 3.2), 50, (0.4, 0.4), '#ffcfa8')
        lamp('stage_0', (0, 13.4, 2.8), '#ffa8c8', 8, 0.55, 0)


# --- Behind the scenes ------------------------------------------------------------------------------------------------------------------

def crate(x, y, z, turn=0, c=SEA):
    with at(x, y, z, turn):
        m = f'smooth:{c}:1'
        for s in (-1, 1):
            box((s * 0.19, 0, 0.14), (0.02, 0.3, 0.28), m, 0.004)
            box((0, s * 0.14, 0.14), (0.38, 0.02, 0.28), m, 0.004)
            pic('crate', (0, s * 0.1512, 0.15), 0.3, face='-y' if s < 0 else '+y')
        box((0, 0, 0.012), (0.38, 0.28, 0.02), m, 0)
        for i in range(4):
            for j in range(3):
                lathe([(0.03, 0.03), (0.03, 0.2), (0.013, 0.25), (0.013, 0.29), (0, 0.29)], 'gloss:#5a3a14:1', 7, (-0.13 + 0.087 * i, -0.085 + 0.085 * j, 0))


def keg(x, y, z=0):
    lathe([(0, 0.02), (0.17, 0), (0.2, 0.03), (0.2, 0.17), (0.207, 0.19), (0.2, 0.21), (0.2, 0.38), (0.207, 0.4), (0.2, 0.42), (0.2, 0.55), (0.18, 0.58), (0.17, 0.55), (0, 0.53)], STEEL, 22, (x, y, z))
    cyl((x, y, z + 0.56), 0.035, 0.05, BRASS, seg=12)
    solid((x, y, z + 0.29), (0.4, 0.4, 0.58))


def store():
    x0, y0, x1, y1 = W, NOOK + IN, BARX - IN, N
    room('store', x0, y0, x1, y1, H, 'concrete:#a3a19b', [(1.3, 'tile:#dfe6e4'), (H, 'plaster:#efeadc')], rail=None, skirting=BLACK)
    with into('store_lights'):
        for k, y in enumerate((5.0, 9.4, 13.8)):
            tube_lamp(-15.9, y, H - 0.35, H, 90, 1.5, 62, f'store_{k}' if k != 1 else None)
    with into('store'):
        a, b, lo, hi = TANK                                  # the back of the aquarium, its pump
        box(((a + b) / 2, 3.03, 1.42), (b - a + 0.1, 0.04, 1.38), 'smooth:#2b3a44:1', 0.004)
        for x in (a - 0.03, b + 0.03):
            box((x, 2.6, 1.42), (0.04, 0.9, 1.38), 'smooth:#2b3a44:1', 0.004)
        box(((a + b) / 2, 2.6, 2.13), (b - a + 0.1, 0.9, 0.05), 'smooth:#2b3a44:1', 0.004)
        box(((a + b) / 2, 2.6, 0.4), (b - a + 0.1, 0.86, 0.72), SLAT, 0.006)
        solid(((a + b) / 2, 2.6, 1.05), (b - a + 0.1, 0.92, 2.1))
        cyl((-15.0, 3.2, 0.3), 0.12, 0.5, f'gloss:{SEA}:1', seg=18)
        tube([(-15.0, 3.2, 0.55), (-15.0, 3.2, 1.9), (-15.0, 3.0, 2.2), (-15.0, 2.7, 2.2)], 0.02, 'smooth:#9fd0dc:1', 8)
        pic('note1', (-15.9, 3.052, 1.5), 0.2, face='+y')
        for k, y in enumerate((5.0, 8.8 + 1.2)):             # shelves along the sea side
            for j, z in enumerate(shelf(x0 + 0.3, y, 90, 2.0, 0.5, 2.2, 5)):
                if z > 2.0:
                    continue
                for q in range(4):
                    v = y - 0.75 + 0.5 * q
                    if (q + j + k) % 3 == 0:
                        for i in range(3):
                            bottle(q + j + i, x0 + 0.3, v - 0.12 + 0.12 * i, z, 0.3)
                    elif (q + j) % 3 == 1:
                        box((x0 + 0.3, v, z + 0.14), (0.36, 0.4, 0.28), 'card:#c79a63', 0)
                    else:
                        crate(x0 + 0.3, v, z, 90, (SEA, CORAL)[(q + k) % 2])
        for k in range(5):
            keg(-14.4, 4.3 + 0.44 * k)
        for k in range(3):
            keg(-14.4, 4.52 + 0.44 * k, 0.58)
        for k in range(3):
            for j in range(3 - k % 2):
                crate(-14.45, 7.1 + 0.42 * k, 0.29 * j, 90 + 4 * j, (CORAL, SEA, SUNNY)[k])
            solid((-14.45, 7.1 + 0.42 * k, 0.42), (0.36, 0.42, 0.86))
        with at(-14.5, 9.4, 0, 270):                         # the ice machine
            box((0, 0, 0.75), (0.8, 0.66, 1.5), 'metal:#c9d0d4:1', 0.012, col=True)
            box((0, -0.335, 0.5), (0.66, 0.02, 0.5), 'metal:#b2babf:1', 0.01)
            box((0, -0.36, 0.72), (0.3, 0.03, 0.03), BLACK, 0.006)
            pic('note0', (0.12, -0.3325, 1.15), 0.18, tilt=4)
        counter(-16.2 - 1.2, 13.9, 90, 2.0, 0.6, SEA, sink=0.4, top='metal:#c2c9cd:1')
        board(x1, 13.2, 1.7, 1.2, 0.9, '-x')
        pinned(['note2', 'list', 'note0', 'note1'], x1, 13.2, 1.7, 1.05, 0.75, '-x', 0.22, 3)
        thing('mop-bucket', -14.6, 12.6, 0, 40)
        thing('cardboard-box', -17.2, 11.9, 0, 12)
        thing('cardboard-box', -17.2, 11.9, 0.3, -9)
        nameplate('s_exit', -16.0, y1, '-y', 2.62, 0.5)
        nameplate('s_bar', x1, 11.2, '-x', 2.62, 0.5)
        extinguisher(x1, 14.4, 0.75, '-x')
    thing('wall-clock', -14.7, y1 - 0.03, 2.4, 0)


def green():
    x0, y0, x1, y1 = BARX + IN, BACK + IN, -WING - IN, N
    room('green', x0, y0, x1, y1, H, 'wood:#8a6242', [(1.05, 'plaster:#2f6a4a'), (H, 'plaster:#e6dfc6')], rail=BRASS, skirting=BLACK)
    with into('green_lights'):
        for x in (-12.0, -7.6):
            basket(x, 14.2, 2.7, 0.34, 78)
        lamp('green_0', (-9.8, 14.2, 2.7), '#ffe2b8', 8, 0.5, 0)
    with into('green'):
        with at(-8.6, y1, 0):                                # mirrors with bulbs round them
            box((0, -0.26, 0.76), (4.2, 0.5, 0.05), 'wood:#c9a57a', 0.006)
            for x in (-2.05, 0, 2.05):
                box((x, -0.26, 0.37), (0.05, 0.46, 0.74), BLACK, 0.004)
            solid((0, -0.26, 0.4), (4.2, 0.5, 0.8))
            for x in (-1.05, 1.05):
                box((x, -0.02, 1.5), (1.3, 0.04, 1.1), BLACK, 0.006)
                box((x, -0.042, 1.5), (1.06, 0.004, 0.86), 'gloss:#93a9b0:1', 0)
                for j in range(5):
                    for s in (-1, 1):
                        lathe([(0, 0.045), (0.03, 0.025), (0.03, 0)], 'glow:#ffe6bc', 10, (x + s * 0.59, -0.04, 1.06 + 0.22 * j), rot=(90, 0, 0))
                light((x, -0.2, 1.6), 34, (1.0, 0.1), '#ffe2b8')
            for k in range(9):
                cyl((-1.8 + 0.43 * k, -0.2 - 0.05 * (k % 3), 0.83), 0.022, 0.09, f'gloss:{(CORAL, PINK, SAND, NIGHT)[k % 4]}:1', seg=10)
            glass(0.1, -0.35, 0.785, 1)
            stool(-1.05, -0.85, CORAL)
            stool(1.05, -0.85, SEA)
        thing('sofa', -11.4, y0 + 0.5, 0, 180)
        thing('armchair', -13.2, 13.6, 0, 120)
        with at(-11.4, 13.95, 0):
            box((0, 0, 0.38), (1.0, 0.55, 0.05), SLAT, 0.008)
            for a in (-0.44, 0.44):
                box((a, 0, 0.18), (0.05, 0.5, 0.36), BLACK, 0.004)
            forms(-0.2, 0.0, 0.406, 12, 'list', 2)
            glass(0.25, 0.05, 0.406, 2)
            mug(0.35, -0.15, 0.406, CORAL)
            solid((0, 0, 0.2), (1.0, 0.55, 0.4))
        # flight cases, a guitar that nobody can play
        for k, (x, y, z, w, h) in enumerate(((-12.9, 16.15, 0, 1.2, 0.7), (-12.95, 16.2, 0.7, 0.9, 0.5), (-11.6, 16.3, 0, 0.8, 0.5))):
            with at(x, y, z, (2, -5, 8)[k]):
                box((0, 0, h / 2), (w, 0.6, h), 'smooth:#23262c:1', 0.006, col=True)
                for s in (-1, 1):
                    for q in (0.015, h - 0.015):
                        box((0, s * 0.3, q), (w + 0.01, 0.03, 0.03), STEEL, 0)
                    for q in (-1, 1):
                        box((q * w / 2, s * 0.3, h / 2), (0.03, 0.03, h), STEEL, 0)
                pic('crate', (0, -0.3035, h / 2), 0.36)
        guitar(-10.7, 16.45)
        # clothes on a rail
        with at(x1 - 0.35, 13.55, 0, 270):
            for s in (-1, 1):
                tube([(s * 0.7, 0, 0.03), (s * 0.7, 0, 1.65)], 0.014, STEEL, 6)
                tube([(s * 0.7, -0.24, 0.02), (s * 0.7, 0.24, 0.02)], 0.016, STEEL, 6)
            tube([(-0.7, 0, 1.65), (0.7, 0, 1.65)], 0.014, STEEL, 6)
            for k in range(11):
                c = (CORAL, SUNNY, PINK, SEA, SAND, '#9a6bff')[k * 5 % 6]
                box((-0.58 + 0.115 * k, 0, 1.2 - 0.05 * (k % 3)), (0.055, 0.4, 0.72 + 0.1 * (k % 3)), f'cloth:{c}', 0.02)
                tube([(-0.58 + 0.115 * k, 0, 1.56), (-0.58 + 0.115 * k, 0, 1.67)], 0.004, STEEL, 4)
            solid((0, 0, 0.85), (1.45, 0.5, 1.7))
        framed('dj', x0, 13.4, 1.9, 0.8, '+x', BRASS)
        framed('fullmoon', -9.4, y0, 1.9, 0.8, '+y', BRASS)
        framed('surf', x1, 15.2, 1.9, 0.75, '-x', BRASS)
        nameplate('s_floor', -7.0, y0, '+y', 2.62, 0.9)
        nameplate('s_staff', x0, 15.4, '+x', 2.62, 0.8)
        pot(-6.1, 16.2, 1.3)
        bin_(-10.95 + 4.9, 12.5, 0.16, 0.5, BLACK)


def guitar(x, y):
    with at(m=Matrix.Translation((x, y, 0.02)) @ Matrix.Rotation(math.radians(-13), 4, 'X')):
        for z, q in ((0.22, 0.19), (0.46, 0.145)):
            cyl((0, 0, z), q, 0.09, 'gloss:#c8752a:1', 'y', 26, 0.01)
        box((0, 0, 0.35), (0.2, 0.088, 0.2), 'gloss:#c8752a:1', 0.01)
        cyl((0, -0.046, 0.38), 0.05, 0.002, DARK, 'y', 20, 0)
        box((0, -0.05, 0.2), (0.12, 0.012, 0.02), DARK, 0.002)
        box((0, -0.05, 0.78), (0.045, 0.02, 0.62), 'wood:#3a2418', 0.004)
        box((0, -0.04, 1.14), (0.065, 0.018, 0.14), 'gloss:#3a2418:1', 0.004)
        for k in range(4):
            tube([(-0.015 + 0.01 * k, -0.062, 0.2), (-0.015 + 0.01 * k, -0.062, 1.12)], 0.0012, CHROME, 3)
        solid((0, 0, 0.5), (0.36, 0.14, 1.0))


def wc():
    x0, y0, x1, y1 = WING + IN, BACK + IN, OFF - IN, N
    room('wc', x0, y0, x1, y1, H, f'tile:{SEA}', [(1.9, f'tile:{SAND}'), (H, 'plaster:#edbfa8')], rail=BRASS, skirting=None)
    with into('wc_lights'):
        for x in (6.8, 8.6, 10.4):
            for y in (13.3, 15.6):
                spot(x, y, H, 34)
        lamp('wc_0', (8.6, 13.3, 2.9), '#ffe9cc', 7, 0.5, 0)
    with into('wc'):
        door_ = f'smooth:{DEEP}:1'
        n, w, front = 4, (x1 - x0) / 4, 15.1
        for k in range(n):
            u = x0 + w * k
            if k:
                box((u, (front + y1) / 2, 1.1), (0.04, y1 - front, 1.95), door_, 0.004, col=True)
            thing('toilet', u + w / 2, y1 - 0.42, 0, 0)
            cyl((u + 0.1, y1 - 0.6, 0.75), 0.055, 0.1, 'paper:#ffffff', 'x', 12)
            for s, q in ((0, 0.16), (1, 0.16)):
                box((u + (w - q / 2 if s else q / 2), front, 1.1), (q, 0.04, 1.95), door_, 0.004, col=True)
            ajar = (75, 12, 80, 60)[k]                       # the doors stand open: E is for the ones that count
            with at(u + 0.17, front + 0.02, 0, ajar):
                box(((w - 0.34) / 2, 0, 1.1), (w - 0.35, 0.03, 1.85), door_, 0.004)
                cyl((w - 0.42, -0.02, 1.05), 0.02, 0.02, BRASS, 'y', 12)
        box(((x0 + x1) / 2, front, 2.1), (x1 - x0, 0.06, 0.05), BRASS, 0.004)
        with at(7.7, y0, 0, 180):                            # basins cut from one stone
            box((0, -0.27, 0.82), (3.4, 0.52, 0.1), f'terrazzo:{SAND}', 0.012)
            box((0, -0.02, 1.62), (3.2, 0.03, 1.0), 'gloss:#93a9b0:1', 0.006)
            box((0, -0.03, 2.16), (3.2, 0.03, 0.03), 'glow:#ffe2b8', 0)
            light((0, -0.2, 2.1), 40, (3.0, 0.1), '#ffe6c8')
            for x in (-1.1, 0, 1.1):
                lathe([(0.17, 0.004), (0.15, -0.02), (0.05, -0.05), (0, -0.05)][::-1], 'gloss:#ffffff:1', 22, (x, -0.28, 0.885))
                lathe([(0.17, 0), (0.185, 0.012), (0.19, 0)], BRASS, 22, (x, -0.28, 0.87))
                tube([(x, -0.07, 0.87), (x, -0.07, 1.04), (x, -0.15, 1.07), (x, -0.2, 1.03)], 0.012, BRASS, 8)
                box((x + 0.3, -0.14, 0.93), (0.06, 0.06, 0.12), f'gloss:{CORAL}:1', 0.012)
            solid((0, -0.27, 0.7), (3.4, 0.52, 0.36))
        box((x0 + 0.08, 14.2, 1.25), (0.16, 0.28, 0.34), STEEL, 0.012)
        framed('surf', x1, 13.4, 1.75, 0.6, '-x', BRASS)
        thing('wet-floor-sign', 9.5, 14.2, 0, 25)
        bin_(9.75, y0 + 0.25, 0.17, 0.55, BLACK)


def office():
    x0, y0, x1, y1 = OFF + IN, BACK + IN, E, N
    room('office', x0, y0, x1, y1, H, 'wood:#6d4a30', [(1.05, 'wood:#7d5a38'), (H, f'plaster:{DEEP}')], ceiling='plaster:#e8dcc2', rail=BRASS, skirting=BLACK)
    with into('office_lights'):
        for x in (13.0, 16.2):
            basket(x, 14.5, 2.75, 0.3, 74)
        lamp('office_0', (14.6, 14.5, 2.7), '#ffe0b0', 7, 0.5, 0)
    with into('office'):
        slab(12.8, 16.6, 13.4, 15.9, 0.006, f'carpet:{SEA}', 1, step=0.5, col=False)
        workdesk(15.2, 14.55, 180, 4, 'books', 1.8, 'wood:#7d5a38', second='cctv', visitor=True)
        with at(12.2, y1 - 0.38, 0):                         # the safe
            box((0, 0, 0.55), (0.75, 0.68, 1.1), 'steel:#3b4a44:1', 0.02, col=True)
            box((0, -0.345, 0.56), (0.62, 0.02, 0.94), 'steel:#4a5b54:1', 0.012)
            cyl((-0.08, -0.37, 0.66), 0.06, 0.04, CHROME, 'y', 22)
            for a in (0, 60, 120):
                box((0.12, -0.38, 0.6), (0.2, 0.015, 0.015), CHROME, 0.004, rot=(0, a, 0))
            cyl((0.12, -0.375, 0.6), 0.03, 0.04, CHROME, 'y', 14)
            for k in range(4):                               # Saturday's takings, not yet in it
                box((-0.2 + 0.13 * (k % 3), 0.02, 1.113 + 0.025 * (k // 3)), (0.11, 0.2, 0.024), 'paper:#9fc08a', 0.002)
        thing('filing-cabinet', 13.05, y1 - 0.35, 0, 0)
        for k, (x, c) in enumerate(((14.6, 'metal:#f0cc80:1'), (15.5, 'metal:#e4e0d8:1'), (16.4, 'metal:#f0cc80:1'))):      # records on the wall
            box((x, y1 - 0.012, 1.95), (0.62, 0.024, 0.74), BLACK, 0.006)
            box((x, y1 - 0.0255, 1.95), (0.54, 0.003, 0.66), f'cloth:{NIGHT}', 0)
            cyl((x, y1 - 0.034, 2.0), 0.2, 0.01, c, 'y', 36, 0.002)
            cyl((x, y1 - 0.0405, 2.0), 0.065, 0.004, f'gloss:{CORAL}:1', 'y', 24, 0)
            box((x, y1 - 0.029, 1.7), (0.24, 0.004, 0.06), BRASS, 0)
        thing('armchair', 17.1, 16.0, 0, -45)
        pot(17.2, 12.75, 1.2)
        framed('dj', x0, 14.4, 1.9, 0.75, '+x', BRASS)
        nameplate('s_floor', 12.5, y0, '+y', 2.62, 0.9)
        bin_(16.5, 14.6, 0.16, 0.45, BLACK)


def everything():
    sheet('club_signs')
    tank()
    windows()
    doorways()
    for part in (hall, dance, bar, booths, stage, store, green, wc, office):
        part()
