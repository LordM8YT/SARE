"""The inside of Fire Station 7, in the building's own metres (see places_civic.fire), its floor at z = 0."""
from roomparts import *

H, LOW = 5.6 - SILL, 3.5 - SILL      # the hall of the engines, the rooms of the house beside it
IN = 0.08                            # half an inside wall
FAR = ('engines', 'hall_marks')
HIDDEN = ('lobby', 'watch', 'gear', 'day')
FLAME, COAL, CHALK, SMOKE, SAND = '#a3231d', '#1c1e22', '#f4ead2', '#48525c', '#c9a03c'
BLACK, RED, PAINT, SILVER = f'steel:{COAL}:1', f'gloss:{FLAME}:1', 'gloss:#b81f18:1', 'metal:#c6cbd0:1'
WINDOW, LINE = 'gloss:#141b21:1', 'smooth:#e8d23c:1'
HALL = [(1.5, f'tile:{FLAME}'), (1.75, 'tile:#f1ead6'), (H, 'block:#efe6d2')]
ROOM = [(1.05, 'wood:#8a5a38'), (LOW, 'plaster:#efe8d6')]
W, S, E, N = -25.6, -17.6, 3.6, 7.6                  # the hall
W2, S2, E2, N2 = 4.3, -14.7, 19.7, 7.7               # the house
MID, X1, X2 = -5.0, 13.0, 9.0        # front | back of the house, lobby | watch room, turnout | day room
WALL = (E + W2) / 2                  # the thick wall between hall and house
BAYS = (-20.6, -11.0, -1.4)


# --- Openings ----------------------------------------------------------------------------------------------------------------

def windows():
    def win(axis, at_, c, w, lo, hi, look, blind=0.0, deep=0.2):
        opening(axis, at_, c - w / 2, c + w / 2, lo - SILL, hi - SILL)
        with into('frames'):
            window_in(axis, at_, c - w / 2, c + w / 2, lo - SILL, hi - SILL, look, deep, blind, 'wood:#7d5a38')
    for y in (2.5, -2.5, -7.5, -12.5):
        win('x', W, y, 2.0, 2.0, 4.0, 1, deep=0.28)
    for x in (-0.6, -5.8, -11.0, -16.2, -21.4):
        win('y', N, x, 2.4, 2.2, 4.2, -1, deep=0.28)
    for x, w in ((6.5, 2.6), (14.75, 2.2), (18.25, 2.2)):
        win('y', S2, x, w, 0.9, 2.8, 1, 0.25)
    for y in (-11.1, -7.3, -3.5, 0.3, 4.1):
        win('x', E2, y, 1.8, 0.9, 2.8, -1, 0.25)
    for x in (17.0, 13.0):
        win('y', N2, x, 1.8, 0.9, 2.8, -1, 0.25)
    with into('frames'):
        for x in BAYS:                                       # the gates stand open, their rolls above
            opening('y', S, x - 3.8, x + 3.8, 0, 4.6 - SILL)
            for s in (-1, 1):
                box((x + s * 3.82, S - 0.04, 2.25), (0.14, 0.34, 4.5), RED, 0.01)
            box((x, S + 0.36, 4.72), (8.0, 0.7, 0.62), RED, 0.04)
            box((x, S + 0.05, 4.36), (7.6, 0.05, 0.3), SILVER, 0.01)
            slab(x - 3.8, x + 3.8, S - 0.4, S, 0.002, 'concrete:#97958f', step=2)


def doorways():
    leaf_glass('wing_glass', 0.8, mat=RED)
    leaf_wood('wing_wood', 1.0, mat='wood:#9a6238')
    leaf_steel('wing_steel', 0.8, colour=FLAME)
    doorway('front', 'y', -14.85, 10.2, 1.6, 'wing_glass', 88, True, 0.3, 'wood:#7d5a38', floor='terrazzo:#8a7f70', prompt='Open / close the doors')
    doorway('watch', 'x', X1, -7.0, 1.0, 'wing_wood', -92, floor='terrazzo:#8a7f70')
    doorway('day', 'y', MID, 11.0, 1.0, 'wing_wood', 92, floor='terrazzo:#8a7f70')
    doorway('gear', 'x', X2, 2.0, 1.0, 'wing_wood', -92, floor='terrazzo:#8a7f70')
    for face in (E, W2):                                     # the wall is thick: a hole in each side of it
        opening('x', face, 3.8, 5.4, 0, 2.32)
    doorway('engines', 'x', WALL, 4.6, 1.6, 'wing_steel', -88, True, W2 - E, RED, floor='concrete:#7d7b75', prompt='Open / close the doors')
    doorway('back', 'y', 7.85, 6.5, 1.6, 'wing_steel', 88, True, 0.3, RED, floor='concrete:#a8a49a', prompt='Open / close the doors')


# --- The engines --------------------------------------------------------------------------------------------------------------------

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


def pane_side(s, pts, x=1.262):
    """A dark window on the side s of a cab, its corners (y, z) counter-clockwise from the right-hand side."""
    f = list(range(len(pts)))
    emit([(s * x, y, z) for y, z in pts], [(s, 0, 0)] * len(pts), [f if s > 0 else f[::-1]], WINDOW)


def shutter(s, y, wide, z0, z1):
    """A rolled shutter of bright slats."""
    n = 14
    for k in range(n):
        box((s * 1.236, y, z0 + (z1 - z0) * (k + 0.5) / n), (0.03, wide, (z1 - z0) / n - 0.012), SILVER, 0.006)
    box((s * 1.225, y, (z0 + z1) / 2), (0.02, wide, z1 - z0), BLACK, 0)
    box((s * 1.262, y, z0 + 0.08), (0.03, wide * 0.5, 0.035), BLACK, 0.006)


def fire_engine(x, y, turn, number, open_=False):
    """A pumper, nose to +y: 8.3 m long, 2.5 m wide."""
    with into('engines'), at(x, y, 0, turn):
        # the chassis, and the wheels
        box((0, 0, 0.5), (1.9, 8.0, 0.3), BLACK, 0.01)
        for v in (2.62, -2.15):
            for s in (-1, 1):
                arch = [(v + 0.68 * math.cos(a), 0.52 + 0.68 * math.sin(a)) for a in np.linspace(-0.25, math.pi + 0.25, 15)]
                pts = [(s * 1.2645, a, b) for a, b in arch]
                f = list(range(15))
                emit(pts, [(s, 0, 0)] * 15, [f if s > 0 else f[::-1]], DARK)
                tube([(s * 1.27, a, b) for a, b in arch], 0.022, CHROME, 6)
                rim((s * 1.235, v, 0.52), 0.52, 1, '+x' if s > 0 else '-x', cap=RED)
                box((s * 1.0, v, 0.52), (0.3, 0.9, 0.9), DARK, 0.1)
        # the cab
        side_shape([(4.02, 0.55), (4.08, 1.25), (3.98, 1.5), (3.74, 2.62), (3.52, 2.84), (1.42, 2.84), (1.42, 0.55)], 1.25, PAINT)
        slope_ = Vector((0, 1.12, 0.24)).normalized()
        c = Vector((0, 3.86, 2.06)) + slope_ * 0.006
        up = Vector((0, -0.24, 1.12)).normalized()
        emit([tuple(c + Vector((a, 0, 0)) + up * b) for a, b in ((1.12, -0.5), (-1.12, -0.5), (-1.06, 0.48), (1.06, 0.48))], [tuple(slope_)] * 4, [[0, 1, 2, 3]], WINDOW)
        for a in (-0.02, 0.02):
            tube([tuple(c + slope_ * 0.02 + Vector((a * 20, 0, 0)) + up * -0.48), tuple(c + slope_ * 0.02 + Vector((a * 20 + 0.42, 0, 0)) + up * -0.1)], 0.01, DARK, 5)
        for s in (-1, 1):
            pane_side(s, [(3.86, 1.55), (3.64, 2.52), (2.84, 2.52), (2.84, 1.55)], 1.253)
            pane_side(s, [(2.62, 1.55), (2.62, 2.52), (1.62, 2.52), (1.62, 1.55)], 1.253)
            for v0, v1 in ((2.74, 3.9), (1.54, 2.7)):       # doors: thin dark joints, and a handle each
                for v in (v0, v1 if v1 < 3.8 else None):
                    if v:
                        box((s * 1.2515, v, 1.75), (0.004, 0.014, 1.75), DARK, 0)
                box((s * 1.265, v0 + 0.16, 1.38), (0.03, 0.2, 0.035), CHROME, 0.008)
            box((s * 1.253, 2.6, 1.2), (0.01, 2.66, 0.18), 'smooth:#f4ead2:1', 0)
            box((s * 1.0, 1.45 + 0.9, 0.42), (0.5, 0.5, 0.05), SILVER, 0.008)
            tube([(s * 1.2, 3.84, 2.3), (s * 1.46, 4.0, 2.34), (s * 1.46, 4.0, 2.0)], 0.016, BLACK, 6)      # mirrors
            box((s * 1.47, 3.98, 2.0), (0.2, 0.07, 0.4), BLACK, 0.02)
            box((s * 1.47, 3.941, 2.0), (0.16, 0.004, 0.35), CHROME, 0)
            tube([(s * 1.29, 1.5, 1.0), (s * 1.31, 1.5, 1.2), (s * 1.31, 1.5, 2.1), (s * 1.29, 1.5, 2.3)], 0.018, CHROME, 8)
        # the face: grille, lights, bumper
        box((0, 4.08, 1.12), (1.3, 0.05, 0.6), BLACK, 0.01)
        for k in range(6):
            box((0, 4.11, 0.88 + 0.095 * k), (1.22, 0.025, 0.035), CHROME, 0.006)
        disc('emblem', (0, 4.115, 1.42), 0.17, '+y', 32, CHROME, 0.02)
        for s in (-1, 1):
            box((s * 0.93, 4.07, 1.1), (0.46, 0.06, 0.32), CHROME, 0.02)
            for k in (-1, 1):
                lathe([(0.0, -0.02), (0.085, -0.02), (0.1, 0.01)][::-1], GLOW, 20, (s * 0.93 + k * 0.11, 4.112, 1.1), axis='y')
            box((s * 0.93, 4.1, 1.32), (0.4, 0.03, 0.07), 'gloss:#d8a020:1', 0.01)
        box((0, 4.22, 0.56), (2.5, 0.36, 0.3), CHROME, 0.05)
        pic('chevrons', (0, 4.4015, 0.56), 1.5, 0.24, face='+y')
        lathe([(0, 0.0), (0.09, 0.0), (0.13, 0.12), (0.12, 0.12), (0.08, 0.02)], CHROME, 22, (0.95, 4.4, 0.62), axis='y')
        # the lights on its roof
        box((0, 3.1, 2.9), (1.9, 0.4, 0.08), BLACK, 0.01)
        for k in range(8):
            u = -0.83 + 0.237 * k
            box((u, 3.1, 3.0), (0.22, 0.36, 0.14), 'gloss:#1f4fd0:1' if k % 7 < 3 or k == 7 else 'gloss:#c8261d:1', 0.03)
        for s in (-1, 1):
            tube([(s * 0.55, 2.2, 2.9), (s * 0.55, 2.75, 2.93)], 0.035, CHROME, 12)
            lathe([(0.035, 0), (0.05, 0.1), (0.1, 0.2), (0.09, 0.2)], CHROME, 18, (s * 0.55, 2.75, 2.93), axis='y')
        # the pump behind the cab
        box((0, 1.16, 1.6), (2.34, 0.5, 2.0), SILVER, 0.02)
        for s in (-1, 1):
            f = '+x' if s > 0 else '-x'
            for k in range(4):
                disc('gauge', (s * 1.17, 1.04 + 0.24 * (k % 2), 2.35 - 0.26 * (k // 2)), 0.09, f, 20, CHROME, 0.02)
            for k in range(3):
                cyl((s * 1.2, 1.16, 1.68 - 0.25 * k), 0.05, 0.1, (RED, BLACK, RED)[k], 'x', 14)
                cyl((s * 1.26, 1.16, 1.68 - 0.25 * k), 0.012, 0.1, CHROME, 'x', 8)
            cyl((s * 1.24, 1.16, 0.88), 0.13, 0.18, CHROME, 'x', 22, 0.015)
            for k in range(3):
                with at(m=Matrix.Translation((s * 1.31, 1.16, 0.88)) @ Matrix.Rotation(math.tau * k / 3, 4, 'X')):
                    box((0, 0, 0.13), (0.05, 0.04, 0.05), CHROME, 0.008)
        # the body: posts, roof and floor round three lockers on each side
        y0, y1, z0, z1 = -4.02, 0.88, 0.62, 2.72
        box((0, (y0 + y1) / 2, z1 - 0.06), (2.46, y1 - y0, 0.26), PAINT, 0.03)
        box((0, (y0 + y1) / 2, z0 + 0.1), (2.44, y1 - y0, 0.2), PAINT, 0.02)
        box((0, (y0 + y1) / 2, 1.6), (1.3, y1 - y0 - 0.04, 2.0), PAINT, 0.01)
        lockers_ = ((y0 + 0.08, -3.0), (-1.22, -0.2), (-0.1, y1 - 0.06))
        for s in (-1, 1):
            box((s * 0.93, -2.13, 1.6), (0.62, 1.66, 2.0), PAINT, 0.02)              # over the wheel
            box((s * 1.24, -2.13, 1.95), (0.025, 1.3, 0.95), SILVER, 0.01)
            pic('livery', (s * 1.2325, -2.13, 2.65), 1.36, face='+x' if s > 0 else '-x')
            for a, b in lockers_:
                for v in (a - 0.03, b + 0.03):
                    box((s * 1.18, v, 1.65), (0.1, 0.07, 1.9), PAINT, 0.01)
                if open_ and s < 0 and b < 0 and a > -2:
                    locker(s, (a + b) / 2, b - a, 0.84, 2.44)
                else:
                    shutter(s, (a + b) / 2, b - a, 0.84, 2.46)
            box((s * 1.25, (y0 + y1) / 2, 0.7), (0.012, y1 - y0, 0.12), LINE, 0)
            for v in (-3.4, 0.5):
                box((s * 1.258, v, 0.7), (0.012, 0.12, 0.05), 'gloss:#e08a20:1', 0.004)
        # the back: chevrons, steps, a ladder up
        box((0, y0 - 0.02, 1.6), (2.4, 0.04, 2.1), PAINT, 0.01)
        pic('chevrons', (0, y0 - 0.0415, 1.75), 2.2, 1.5)
        box((0, y0 - 0.2, 0.55), (2.4, 0.42, 0.09), SILVER, 0.01)
        for s in (-1, 1):
            for z, c in ((0.86, 'gloss:#c8261d:1'), (0.86 + 0.13, 'gloss:#e08a20:1')):
                box((s * 1.02, y0 - 0.055, z), (0.26, 0.03, 0.1), c, 0.01)
            box((s * 1.0, y0 - 0.06, 2.62), (0.3, 0.05, 0.14), 'gloss:#1f4fd0:1', 0.02)
            tube([(s * 0.2 + 0.72, y0 - 0.1, 0.65), (s * 0.2 + 0.72, y0 - 0.1, 2.95), (s * 0.2 + 0.72, y0 + 0.2, 3.05)], 0.018, CHROME, 8)
        for k in range(7):
            cyl((0.72, y0 - 0.1, 0.8 + 0.3 * k), 0.014, 0.4, CHROME, 'x', 8)
        pic(f'bay{number}', (-0.95, y0 - 0.0418, 2.28), 0.34)
        # on the roof: two ladders, and a reel of hose
        for q, (u, z) in enumerate(((-0.55, 2.98), (-0.55, 3.09))):
            w = 0.5 - 0.06 * q
            for s in (-1, 1):
                box((u + s * w / 2, -1.5, z), (0.05, 4.7, 0.08), SILVER, 0.01)
            for k in range(15):
                cyl((u, -3.7 + 0.31 * k, z), 0.014, w, SILVER, 'x', 8)
        for v in (-3.2, 0.2):
            box((-0.55, v, 2.9), (0.8, 0.06, 0.1), BLACK, 0.006)
        for s in (-1, 1):
            cyl((0.6 + s * 0.27, -0.2, 3.02), 0.28, 0.02, CHROME, 'x', 24)
        for k in range(8):
            tube([(0.6 - 0.2 + 0.057 * k, -0.2 + 0.2 * math.cos(a), 3.02 + 0.2 * math.sin(a)) for a in np.linspace(0, math.tau, 19)], 0.028, 'cloth:#8a1f1a', 6)
        for k in range(3):
            box((0.6, -2.5 + 0.02 * k, 2.89 + 0.05 * k), (0.7 - 0.06 * k, 2.2, 0.05), f'cloth:{SAND}', 0.015)
        solid((0, 0, 1.6), (2.5, 8.1, 2.9))


def locker(s, y, wide, z0, z1):
    """A locker with its shutter up: hoses rolled, tools and a lamp."""
    box((s * 0.66, y, (z0 + z1) / 2), (0.02, wide, z1 - z0), 'smooth:#c9cdd0:1', 0)
    box((s * 0.95, y, 1.62), (0.56, wide, 0.025), SILVER, 0.004)
    box((s * 1.2, y, z1 - 0.02), (0.05, wide, 0.03), GLOW, 0)
    for k in range(3):
        roll(s * 1.0, y - wide / 2 + 0.2 + 0.3 * k, 1.63, 0.16, 'x')
    for k in range(2):
        cyl((s * 0.95, y - 0.2 + 0.36 * k, 1.05), 0.12, 0.42, ('gloss:#e8c33c:1', RED)[k], seg=18, bevel=0.03)
        cyl((s * 0.95, y - 0.2 + 0.36 * k, 1.3), 0.03, 0.08, CHROME, seg=10)


def roll(x, y, z, r=0.2, axis='y', mat=f'cloth:{SAND}'):
    """A rolled hose standing on z, its coupling in the middle."""
    prof = []
    n = 6
    for k in range(n):
        q = r * (0.35 + 0.65 * k / (n - 1))
        prof += [(q - 0.004, 0.028), (q, 0.035)]
    prof = [(0.0, 0.02)] + prof + [(r + 0.005, 0.03), (r + 0.005, -0.03)] + [(a, -b) for a, b in prof[::-1]] + [(0.0, -0.02)]
    lathe(prof, mat, 26, (x, y, z + r), axis=axis)
    cyl((x, y, z + r), r * 0.24, 0.1, BRASS, axis, 14)


# --- The hall --------------------------------------------------------------------------------------------------------------------------

def hall():
    room('hall', W, S, E, N, H, 'concrete:#a9a7a1', HALL, ceiling='plaster:#e8e2d2', rail=None, skirting=BLACK)
    with into('hall_shell'):
        for x in (-15.8, -6.2):                              # beams from front to back
            box((x, (S + N) / 2, H - 0.18), (0.32, N - S, 0.36), 'plaster:#e2dbc9', 0.01)
        for y in (-11.4, -5.0, 1.4):
            box(((W + E) / 2, y, H - 0.1), (E - W, 0.2, 0.2), 'plaster:#e2dbc9', 0.01)
    with into('hall_lights'):
        for x in (*BAYS, -15.8, -6.2):
            for y in (-14.3, -8.2, -1.8, 4.6):
                tube_lamp(x, y, 4.85, H, 90, 2.4, 130)
        for k, x in enumerate(BAYS):
            lamp(f'bay_{k}', (x, -5, 4.7), '#fff2dc', 12, 0.6, 0)
    with into('hall_marks'):
        for k, x in enumerate(BAYS):                         # a red frame round where each engine stands
            for s in (-1, 1):
                flat([(x + s * 1.9 - 0.08, S + 1.2), (x + s * 1.9 + 0.08, S + 1.2), (x + s * 1.9 + 0.08, 1.6), (x + s * 1.9 - 0.08, 1.6)], 0.004, f'smooth:{FLAME}:1')
                flat([(x + s * 3.9 - 0.05, S + 0.2), (x + s * 3.9 + 0.05, S + 0.2), (x + s * 3.9 + 0.05, 5.0), (x + s * 3.9 - 0.05, 5.0)], 0.004, LINE)
            flat([(x - 1.98, 1.6), (x + 1.98, 1.6), (x + 1.98, 1.76), (x - 1.98, 1.76)], 0.004, f'smooth:{FLAME}:1')
            pic(f'bay{k + 1}', (x, S + 1.7, 0.004), 1.3, face='up')
            plate(f'bay{k + 1}', x, N, 4.78, 0.6, '-y')
            top = [(5.4, H - 0.3), (0.4, H - 0.3), (-0.6, H - 0.36), (-1.3, H - 0.62), (-1.7, H - 1.05), (-1.9, H - 1.6), (-2.0, 2.4)]
            down = [(2.22, -2.05, 1.7), (2.05, -2.15, 1.15), (1.8, -2.3, 0.78), (1.5, -2.5, 0.58), (1.2, -2.7, 0.52)]
            tube([(x + 2.3, y, z) for y, z in top] + [(x + u, y, z) for u, y, z in down if k < 2], 0.07, 'cloth:#2b3034', 12)       # takes the fumes away
        cyl(((W + E) / 2, 5.4, H - 0.3), 0.2, E - W - 0.4, SILVER, 'x', 22)
    fire_engine(BAYS[0], -6.2, 180, 1)
    fire_engine(BAYS[1], -6.2, 180, 2, True)
    thing('suv#a3231d', BAYS[2], -7.0, 0, 180)


def turnout(x, y, z, turn, name, helmet=SAND, coat=SAND):
    """One fire fighter's things in an open locker 0.7 m wide: coat, helmet, boots in the trousers."""
    with at(x, y, z, turn):
        for s in (-1, 1):
            box((s * 0.35, -0.25, 1.05), (0.025, 0.5, 2.1), RED, 0.004)
        box((0, -0.01, 1.05), (0.7, 0.02, 2.1), RED, 0)
        for q in (0.3, 1.72, 2.08):
            box((0, -0.25, q), (0.7, 0.5, 0.025), RED, 0.004)
        pic(name, (0, -0.503, 2.02), 0.36)
        lathe([(0, 0.17), (0.06, 0.165), (0.12, 0.12), (0.145, 0.04), (0.15, 0.0), (0.2, -0.015), (0.195, -0.025), (0, -0.02)][::-1], f'gloss:{helmet}:1', 22, (0, -0.25, 1.77))      # helmet
        box((0, -0.25, 1.86), (0.03, 0.3, 0.16), f'gloss:{helmet}:1', 0.012)
        box((0, -0.4, 1.83), (0.1, 0.014, 0.12), BRASS, 0.01)
        cyl((0, -0.12, 1.6), 0.012, 0.2, CHROME, 'y', 8)
        m = f'cloth:{coat}'
        box((0, -0.2, 1.2), (0.42, 0.14, 0.76), m, 0.05)
        for s in (-1, 1):
            box((s * 0.25, -0.2, 1.24), (0.12, 0.13, 0.68), m, 0.045, rot=(0, s * -7, 0))
            box((s * 0.262, -0.2, 1.02), (0.13, 0.142, 0.05), LINE, 0.01, rot=(0, s * -7, 0))
            lathe([(0, 0), (0.07, 0), (0.075, 0.03), (0.06, 0.1), (0.065, 0.3), (0.05, 0.3), (0, 0.28)], RUBBER, 14, (s * 0.12, -0.28, 0.32))      # boots
            box((s * 0.12, -0.36, 0.355), (0.12, 0.16, 0.07), RUBBER, 0.03)
            box((s * 0.12, -0.27, 0.7), (0.17, 0.17, 0.2), m, 0.05)
        for q in (0.92, 1.2):
            box((0, -0.2, q), (0.424, 0.146, 0.05), LINE, 0.01)
        box((0, -0.274, 1.2), (0.02, 0.006, 0.7), DARK, 0)


def hall_things():
    names = [f'name{k}' for k in range(6)]
    with into('hall_things'):
        # west wall: turnout gear for the crew of engine 1
        for k in range(6):
            turnout(W + 0.01, -5.5 + 0.72 * k, 0, 90, names[k], (SAND, SAND, '#b81f18', SAND, SAND, '#e8e4d8')[k], (SAND, '#b88f34', SAND)[k % 3])
        solid((W + 0.26, -3.7, 1.05), (0.52, 4.4, 2.1))
        for k in range(2):                                   # ladders on hooks
            for s in (-1, 1):
                cyl((W + 0.1 + 0.08 * k, -14.0, 1.0 + 0.45 * k + s * 0.17), 0.022, 5.6, SILVER, 'y', 8)
            for j in range(17):
                cyl((W + 0.1 + 0.08 * k, -16.6 + 0.325 * j, 1.0 + 0.45 * k), 0.013, 0.32, SILVER, seg=6)
        for y in (-15.6, -12.4):
            box((W + 0.12, y, 1.25), (0.24, 0.05, 1.1), BLACK, 0.004)
        # north wall, from the left: bottles of air, a workbench, a rack of hose, foam
        with at(-23.4, N, 0, 0):
            box((0, -0.25, 0.08), (2.2, 0.5, 0.16), BLACK, 0.006)
            for z in (0.5, 0.95):
                box((0, -0.06, z), (2.2, 0.04, 0.06), BLACK, 0.004)
            for k in range(9):
                lathe([(0, 0), (0.08, 0.01), (0.088, 0.05), (0.088, 0.72), (0.06, 0.82), (0.025, 0.85), (0.025, 0.9), (0, 0.9)], 'gloss:#e8c33c:1', 18, (-0.96 + 0.24 * k, -0.24, 0.16))
                cyl((-0.96 + 0.24 * k, -0.24, 1.09), 0.03, 0.06, CHROME, seg=12)
            solid((0, -0.25, 0.55), (2.2, 0.5, 1.1))
        with at(-18.6, N - 0.4, 0, 0):
            box((0, 0, 0.9), (2.8, 0.7, 0.06), 'wood:#a87c4f', 0.01)
            box((0, 0.02, 0.46), (2.7, 0.62, 0.82), RED, 0.01, col=True)
            for k in range(5):
                for j in range(3):
                    box((-1.08 + 0.54 * k, -0.3, 0.2 + 0.26 * j), (0.5, 0.02, 0.24), RED, 0.006)
                    box((-1.08 + 0.54 * k, -0.32, 0.28 + 0.26 * j), (0.2, 0.02, 0.018), CHROME, 0.003)
            for k in range(3):                               # breathing masks laid out
                lathe([(0, 0.09), (0.07, 0.08), (0.1, 0.03), (0.105, 0)], DARK, 16, (-0.9 + 0.42 * k, 0.0, 0.93))
                cyl((-0.9 + 0.42 * k, -0.08, 0.97), 0.035, 0.05, CHROME, 'y', 12)
            for k in range(3):
                cyl((0.7 + 0.2 * k, 0.1, 1.03), 0.05, 0.2, ('gloss:#e8c33c:1', RED, 'gloss:#2458a0:1')[k], seg=14)
            solid((0, 0, 0.47), (2.8, 0.7, 0.94))
        with at(-14.9, N, 0, 0):                               # hose on shelves
            for s in (-1, 0, 1):
                box((s * 1.3, -0.25, 1.0), (0.05, 0.5, 2.0), BLACK, 0.004)
            for z in (0.12, 0.76, 1.4):
                box((0, -0.25, z), (2.6, 0.5, 0.03), SILVER, 0.004)
                for k in range(12):
                    if k != 5 or z > 1:
                        roll(-1.18 + 0.107 * 2 * k, -0.25, z + 0.015, 0.24, 'x', f'cloth:{(SAND, "#b98a3a", "#a3392c")[(k // 4 + int(z * 2)) % 3]}')
            solid((0, -0.25, 1.0), (2.65, 0.5, 2.0))
        for k in range(8):                                   # cans of foam
            with at(-12.4 + 0.34 * (k % 4), N - 0.24, 0.36 * (k // 4), 4 * (k % 3) - 4):
                box((0, 0, 0.17), (0.3, 0.24, 0.33), ('gloss:#2458a0:1', 'gloss:#e8c33c:1')[k // 4], 0.03)
                cyl((0.08, 0, 0.35), 0.03, 0.03, BLACK, seg=10)
        solid((-11.9, N - 0.24, 0.35), (1.4, 0.3, 0.7))
        framed('map', -8.4, N, 1.65, 2.2, '-y', BLACK, 0.04)
        framed('crew', -3.4, N, 1.7, 2.2, '-y', BLACK, 0.04)
        thing('filing-cabinet', -5.4, N - 0.36, 0, 0)
        # east wall: hooks and axes, the bell, brass
        for k in range(4):
            y = -13.6 + 0.5 * k
            with at(E, y, 1.7, -90):
                box((0, -0.03, 0.35), (0.12, 0.06, 0.05), BLACK, 0.006)
                cyl((0, -0.06, 0.0), 0.018, 0.86, 'wood:#c9a57a', seg=10)
                box((0.05, -0.06, 0.36), (0.26, 0.03, 0.11), RED, 0.008)
                box((0.2, -0.06, 0.36), (0.05, 0.012, 0.17), CHROME, 0.004)
        with at(E, -10.4, 2.3, -90):                           # the bell
            box((0, -0.08, 0.25), (0.08, 0.16, 0.06), BRASS, 0.01)
            box((0, -0.17, 0.25), (0.06, 0.08, 0.05), BRASS, 0.01)
            lathe([(0.03, 0.2), (0.07, 0.18), (0.1, 0.08), (0.13, -0.02), (0.18, -0.08), (0.175, -0.09), (0.0, 0.1)][::-1], BRASS, 26, (0, -0.2, 0))
            tube([(0, -0.2, -0.04), (0.01, -0.2, -0.2), (0, -0.21, -0.4)], 0.012, f'cloth:{FLAME}', 6)
        framed('old', E, -7.6, 2.55, 1.9, '-x', 'wood:#5d4128', 0.05)
        bench(E - 0.34, -7.6, -90, 2.2, 'wood:#9a6238')
        for k in range(3):
            framed(f'child{k}', E, -4.9 + 0.95 * k, 2.35, 0.78, '-x', OAK, 0.025)
        for k in range(5):                                   # cones, and a pump on wheels
            lathe([(0.17, 0.0), (0.17, 0.03), (0.12, 0.035), (0.02, 0.5), (0, 0.5)], 'smooth:#e0602a:1', 16, (E - 0.4, -3.4, 0.05 * k))
            lathe([(0.088, 0.2), (0.06, 0.33)], 'smooth:#f1efe8:1', 16, (E - 0.397, -3.4, 0.05 * k + 0.003))
        solid((E - 0.4, -3.4, 0.35), (0.36, 0.36, 0.7))
        with at(E - 0.75, -1.2, 0, 90):
            for s in (-1, 1):
                tube([(-0.5, s * 0.25, 0.12), (0.5, s * 0.25, 0.12), (0.62, s * 0.25, 0.6), (-0.62, s * 0.25, 0.6), (-0.5, s * 0.25, 0.12)], 0.018, RED, 8)
            box((-0.1, 0, 0.36), (0.5, 0.36, 0.36), RED, 0.02)
            cyl((0.34, 0, 0.34), 0.15, 0.2, SILVER, 'x', 20)
            cyl((0.5, 0, 0.34), 0.07, 0.14, BRASS, 'x', 16)
            disc('gauge', (-0.1, -0.2, 0.45), 0.07, thick=0.02, edge=CHROME, seg=20)
            solid((0, 0, 0.33), (1.3, 0.6, 0.66))
        nameplate('s_gear', E, 4.6, '-x', 2.62, 1.3)
        extinguisher(E, 3.2, 0.75, '-x')
        extinguisher(W, 6.6, 0.75, '+x')
        camera(W + 0.05, S + 0.3, 4.9, '+x', 40)
        camera(E - 0.05, N - 0.3, 4.9, '-x', 40)
        hydrant(1.9, N - 0.7)
        roll(2.5, N - 0.4, 0, 0.26, 'y')
        for k, x in enumerate((-15.8, -6.2)):                # what the crew left between the engines
            thing('wet-floor-sign', x + 0.6, -12.6 + 9 * k, 0, 30 + 60 * k)
        with at(-15.8, -3.4, 0, 8):
            for k in range(2):
                roll(-0.3 + 0.6 * k, 0, 0, 0.26, 'x')
        thing('mop-bucket', -9.9, N - 0.4, 0, -20)
    thing('wall-clock', E - 0.03, 1.6, 3.5, -90)


def hydrant(x, y):
    lathe([(0, 0), (0.2, 0), (0.2, 0.05), (0.13, 0.07), (0.13, 0.5), (0.17, 0.52), (0.17, 0.57), (0.13, 0.6), (0.11, 0.7), (0.04, 0.76), (0.04, 0.8), (0, 0.8)], PAINT, 24, (x, y, 0))
    for a, r in ((0, 0.055), (180, 0.055), (-90, 0.08)):
        with at(x, y, 0.42, a):
            cyl((0.16, 0, 0), r, 0.1, PAINT, 'x', 16)
            cyl((0.22, 0, 0), r * 1.15, 0.04, BRASS, 'x', 6, 0)
    solid((x, y, 0.4), (0.4, 0.4, 0.8))


# --- The house -------------------------------------------------------------------------------------------------------------------------

def lobby():
    x0, y0, x1, y1 = W2, S2, X1 - IN, MID - IN
    room('lobby', x0, y0, x1, y1, LOW, 'terrazzo:#b9a68c', ROOM, ceiling='plaster:#f0ebdf', rail='wood:#6d4326', skirting='wood:#6d4326')
    with into('lobby_lights'):
        for k, (x, y) in enumerate(((6.6, -11.6), (10.4, -11.6), (6.6, -7.6), (10.4, -7.6))):
            lathe([(0.0, 0.1), (0.05, 0.1), (0.2, 0.0), (0.2, -0.12), (0.12, -0.2), (0, -0.22)][::-1], GLOW, 26, (x, y, LOW - 0.35))
            tube([(x, y, LOW - 0.25), (x, y, LOW)], 0.012, BRASS, 8)
            lathe([(0, 0), (0.09, 0), (0.07, -0.03), (0, -0.03)][::-1], BRASS, 20, (x, y, LOW))
            light((x, y, LOW - 0.6), 95, (0.4, 0.4))
        lamp('lobby', (8.5, -9.6, 2.7), '#ffe9cc', 8, 0.6, 0)
    with into('lobby'):
        pic('emblem', (8.5, -9.9, 0.004), 2.1, face='up')
        # an old hand pump, polished for a hundred years
        with at(5.9, -9.6, 0, 90):
            box((0, 0, 0.5), (1.5, 0.66, 0.42), RED, 0.03)
            box((0, 0, 0.73), (1.56, 0.72, 0.05), BRASS, 0.012)
            for u in (-0.62, 0.62):
                for s in (-1, 1):
                    r = 0.34
                    tube([(u + r * math.cos(a), s * 0.43, 0.36 + r * math.sin(a)) for a in np.linspace(0, math.tau, 25)], 0.026, 'wood:#7a2a1c', 8)
                    for k in range(8):
                        a = math.tau * k / 8
                        tube([(u, s * 0.43, 0.36), (u + r * math.cos(a), s * 0.43, 0.36 + r * math.sin(a))], 0.014, 'wood:#7a2a1c', 6)
                    cyl((u, s * 0.45, 0.36), 0.05, 0.1, BRASS, 'y', 16)
            for u in (-0.2, 0.2):
                cyl((u, 0, 0.95), 0.12, 0.42, BRASS, seg=24)
                cyl((u, 0, 1.22), 0.02, 0.2, CHROME, seg=10)
            lathe([(0, 0), (0.1, 0.0), (0.14, 0.14), (0.1, 0.3), (0.03, 0.36), (0, 0.36)], BRASS, 24, (0, 0, 1.36))
            box((0, 0, 1.32), (1.9, 0.05, 0.05), 'wood:#7a2a1c', 0.01, rot=(0, 6, 0))
            for s, z in ((-1, 1.42), (1, 1.22)):
                cyl((s * 0.94, 0, z), 0.022, 0.9, 'wood:#7a2a1c', 'y', 10)
            solid((0, 0, 0.6), (1.9, 1.0, 1.2))
        rope([(7.05, -11.0), (7.05, -9.6), (7.05, -8.2)], f'cloth:{FLAME}')
        framed('old', x0, -9.6, 1.95, 1.6, '+x', 'wood:#5d4128', 0.05)
        framed('smoke', x0, -7.0, 1.85, 0.8, '+x', BLACK, 0.03)
        framed('crew', 7.4, y1, 1.9, 1.7, '-y', BLACK, 0.04)
        framed('chili', 9.6, y1, 1.75, 0.68, '-y', BLACK, 0.03)
        for k in range(3):
            framed(f'child{k}', x1, -13.7 + 0.8 * k, 1.75 + 0.12 * (k % 2), 0.62, '-x', OAK, 0.025)
        # cups and helmets in a cabinet
        with at(x1 - 0.24, -10.2, 0, -90):
            box((0, 0, 0.25), (1.6, 0.44, 0.5), WALNUT, 0.01)
            box((0, 0, 2.0), (1.6, 0.44, 0.08), WALNUT, 0.01)
            box((0, 0.21, 1.25), (1.6, 0.02, 1.5), f'cloth:{FLAME}', 0)
            for s in (-1, 1):
                box((s * 0.79, 0, 1.25), (0.02, 0.44, 1.5), WALNUT, 0.003)
            box((0, -0.215, 1.25), (1.56, 0.008, 1.5), 'glass:#c4d6da:.08', 0)
            box((0, 0.1, 1.95), (1.4, 0.03, 0.012), GLOW, 0)
            light((0, -0.02, 1.94), 22, (1.2, 0.2))
            for j, z in enumerate((0.5, 1.0, 1.48)):
                if j:
                    box((0, 0, z - 0.008), (1.56, 0.4, 0.012), 'glass:#d4e4e6:.35', 0)
                for k in range(4):
                    u = -0.57 + 0.38 * k
                    if (k + j) % 2:
                        q = 1.1 + 0.25 * (k % 3)
                        lathe([(0, 0), (0.05, 0), (0.05, 0.03), (0.014, 0.05), (0.014, 0.1 * q), (0.06, 0.15 * q), (0.07, 0.24 * q), (0.062, 0.24 * q), (0, 0.16 * q)], (GILT, CHROME)[k % 2], 20, (u, 0, z))
                    else:
                        lathe([(0, 0.17), (0.06, 0.165), (0.11, 0.12), (0.13, 0.04), (0.135, 0.0), (0.18, -0.01), (0, -0.01)][::-1], ('gloss:#2a2522:1', RED, f'gloss:{SAND}:1')[(j + k) % 3], 22, (u, 0, z + 0.012))
                        box((u, -0.12, z + 0.08), (0.08, 0.02, 0.11), BRASS, 0.01, rot=(-10, 0, 0))
            solid((0, 0, 1.02), (1.6, 0.44, 2.04))
        bench(5.3, -12.9, 90, 2.0, 'wood:#9a6238')
        nameplate('s_day', 11.0, y1, '-y', 2.62, 0.9)
        nameplate('s_watch', x1, -7.0, '-x', 2.62, 0.95)
        nameplate('s_exit', 10.2, y0, '+y', 2.62, 0.45)
        planter(12.4, -14.1)
        planter(4.95, -5.7)
        bin_(8.8, -14.4, 0.16, 0.55, BRASS)


def watch():
    x0, y0, x1, y1 = X1 + IN, S2, E2, MID - IN
    room('watch', x0, y0, x1, y1, LOW, 'carpet:#4a525a', ROOM, rail='wood:#6d4326', skirting='wood:#6d4326')
    panels(LOW, 'watch', (14.8, 18.0), (-12.2, -9.9, -7.4), lamps=((16.4, -9.9),))
    with into('watch'):
        # the desk: three sides round whoever answers
        for x, y, w, d in ((16.6, -10.9, 3.6, 0.8), (15.15, -10.05, 0.7, 1.7), (18.05, -10.05, 0.7, 1.7)):
            box((x, y, 0.74), (w, d, 0.05), 'wood:#9a6238', 0.01)
            box((x, y, 0.36), (w - 0.16, d - 0.16, 0.7), BLACK, 0.01)
            solid((x, y, 0.38), (w, d, 0.76))
        for u, n, t in ((-1.05, 'calls', 24), (0, 'dispatch', 0), (1.05, 'dispatch', -24)):
            with at(16.6 + u, -11.0 + 0.12 * abs(u), 0.765, 180 + t):
                screen(n, 0, 0, 0, 0.72 if n == 'dispatch' else 0.56, tilt=-4)
        thing('keyboard', 16.6, -10.65, 0.765, 180)
        thing('telephone', 15.1, -9.9, 0.765, 90)
        thing('telephone', 15.1, -10.25, 0.765, 90)
        with at(18.05, -10.0, 0.765, -90):                     # the radio, and its microphone
            box((0, 0.05, 0.14), (0.6, 0.34, 0.28), 'steel:#5a6268:1', 0.01)
            for k in range(3):
                cyl((-0.2 + 0.12 * k, -0.13, 0.08), 0.022, 0.03, BLACK, 'y', 14)
            box((0.16, -0.122, 0.17), (0.2, 0.006, 0.12), 'glow:#ffb84a', 0)
            for k in range(6):
                box((-0.1, -0.122, 0.15 + 0.018 * k), (0.24, 0.004, 0.007), DARK, 0)
            tube([(0.42, -0.05, 0.0), (0.42, -0.05, 0.12), (0.38, -0.12, 0.24)], 0.01, CHROME, 8)
            cyl((0.375, -0.135, 0.26), 0.025, 0.07, DARK, seg=14)
        thing('office-chair', 16.6, -9.75, 0, 12)
        mug(17.75, -10.75, 0.765, FLAME)
        forms(15.15, -9.5, 0.765, 80, 'report', 5)
        framed('map', 16.4, y1, 1.85, 3.2, '-y', BLACK, 0.05)
        screen('dispatch', x0 + 0.02, -11.6, 1.45, 1.7, '+x', 0)
        with at(x1 - 0.3, -9.2, 0, -90):                       # keys of the town in a steel cupboard
            box((0, 0, 0.55), (1.1, 0.5, 1.1), 'steel:#6d7780:1', 0.01, col=True)
            for s in (-1, 1):
                box((s * 0.27, -0.256, 0.55), (0.52, 0.014, 1.02), 'steel:#7d8790:1', 0.004)
                box((s * 0.06, -0.27, 0.6), (0.02, 0.02, 0.16), CHROME, 0.004)
            folders(-0.3, 0, 1.1, 6, 8, 3)
            thing('plant', 0.25, 0, 1.1, 40, 0.7)
        framed('gauge', x1, -5.75, 1.9, 0.5, '-x', BRASS, 0.03)
        thing('wall-clock', x0 + 0.03, -8.9, 2.3, 90)
        for k in range(3):
            thing('filing-cabinet', x0 + 0.4, -14.2 + 0.52 * k, 0, 90)
        board(x0, -13.65, 1.85, 1.2, 0.8, '+x')
        pinned(['report', 'note0', 'note1', 'note2'], x0, -13.65, 1.85, 1.05, 0.7, '+x', 0.22, 4)
        bin_(14.0, -5.5, 0.16, 0.5)


def gear():
    x0, y0, x1, y1 = W2, MID + IN, X2 - IN, N2
    hole = (4.75, 6.05, -4.2, -2.9)
    room('gear', x0, y0, x1, y1, LOW, 'tile:#8d8a84', [(1.5, f'tile:{FLAME}'), (LOW, 'tile:#f1ead6')], ceiling=None, rail=None, skirting=BLACK)
    with into('gear_shell'):
        slab(x0, x1, y0, y1, LOW, 'plaster:#efe9dc', -1, (hole,), step=0.6, col=False)
    panels(LOW, 'gear', (7.4,), (-3.2, 0.2, 3.4, 6.2), lamps=((7.4, 0.2), (7.4, 5.6)))
    with into('pole'):
        a, b, c, d = hole                                    # up to where the crew sleeps
        for axis, at_, u0, u1, look in (('x', a, c, d, 1), ('x', b, c, d, -1), ('y', c, a, b, 1), ('y', d, a, b, -1)):
            wall(axis, at_, u0, u1, LOW, LOW + 1.7, 'wood:#8a5a38', look, step=0.5, col=False)
        slab(a, b, c, d, LOW + 1.7, 'plaster:#d8c8a8', -1, col=False)
        light(((a + b) / 2, (c + d) / 2, LOW + 1.65), 40, (0.8, 0.8), '#ffdca8')
        for u, v, w, l in ((a, (c + d) / 2, 0.1, d - c + 0.1), (b, (c + d) / 2, 0.1, d - c + 0.1), ((a + b) / 2, c, b - a + 0.1, 0.1), ((a + b) / 2, d, b - a + 0.1, 0.1)):
            box((u, v, LOW - 0.01), (w, l, 0.05), BRASS, 0.01)
        x, y = (a + b) / 2, (c + d) / 2
        cyl((x, y, (LOW + 1.7) / 2), 0.045, LOW + 1.7, 'metal:#f0cc80:1', seg=24)
        lathe([(0.045, 0.1), (0.1, 0.09), (0.11, 0.0)], BRASS, 24, (x, y, 0))
        lathe([(0, 0.09), (0.5, 0.08), (0.58, 0.05), (0.6, 0.0)][::-1], RUBBER, 36, (x, y, 0))
        solid((x, y, 1.6), (0.12, 0.12, 3.2))
    with into('gear'):
        for k in range(6):                                   # open lockers along the wall of the day room
            turnout(x1 - 0.01, -4.4 + 0.72 * k, 0, -90, f'name{k}', (SAND, '#b81f18', SAND, SAND, '#e8e4d8', SAND)[k], (SAND, SAND, '#b88f34')[k % 3])
        solid((x1 - 0.26, -2.6, 1.05), (0.52, 4.4, 2.1))
        for k in range(3):
            turnout(x1 - 0.01, 3.4 + 0.72 * k, 0, -90, f'name{(k + 2) % 6}', SAND, ('#b88f34', SAND, SAND)[k])
        solid((x1 - 0.26, 4.1, 1.05), (0.52, 2.2, 2.1))
        bench(7.1, -2.6, 90, 2.4, 'wood:#9a6238', False)
        lockers(x0 + 0.26, 0.4, 6, 90, colour=SMOKE)
        framed('duties', x0, -1.95, 1.75, 1.0, '+x', BLACK, 0.03)
        with at(x0 + 0.02, 6.5, 0, 90):                        # boots are washed here
            box((0, -0.3, 0.2), (1.0, 0.6, 0.4), SILVER, 0.02, col=True)
            box((0, -0.3, 0.405), (0.88, 0.48, 0.01), 'steel:#7f898d:1', 0)
            tube([(0, -0.02, 1.1), (0, -0.2, 1.15), (0, -0.28, 1.0)], 0.016, CHROME, 8)
            for s in (-1, 1):
                cyl((s * 0.12, -0.04, 1.1), 0.03, 0.05, CHROME, 'y', 10)
        nameplate('s_engines', x0, 4.6, '+x', 2.62, 0.95)
        nameplate('s_day', x1, 2.0, '-x', 2.62, 0.95)
        nameplate('s_exit', 6.5, y1, '-y', 2.62, 0.45)
        extinguisher(8.4, y1, 0.75, '-y')


def day():
    x0, y0, x1, y1 = X2 + IN, MID + IN, E2, N2
    room('day', x0, y0, x1, y1, LOW, 'wood:#b98a5c', [(LOW, 'plaster:#e9e0cc')], ceiling='plaster:#f0ebdf', rail=None, skirting='wood:#6d4326')
    with into('day_lights'):
        for x in (12.6, 14.4, 16.2):                         # shades over the long table
            lathe([(0.05, 0.26), (0.24, 0.0), (0.235, 0.0), (0.045, 0.25)], RED, 26, (x, 4.3, 2.0))
            lathe([(0.07, 0.07), (0, 0.07)], GLOW, 14, (x, 4.3, 2.0))
            tube([(x, 4.3, 2.26), (x, 4.3, LOW)], 0.006, BLACK, 5)
            light((x, 4.3, 1.98), 40, (0.3, 0.3), '#ffdcae')
        for x in (10.6, 13.4, 16.2, 18.6):
            for y in (-3.6, -0.6, 2.2, 6.4):
                spot(x, y, LOW, 34)
        lamp('day_table', (14.4, 4.3, 2.1), '#ffe2b8', 7, 0.6, 0)
        lamp('day_sofa', (15.6, -2.2, 2.9), '#ffe9cc', 7, 0.5, 0)
    with into('day'):
        for x in (13.0, 14.4, 15.8):
            thing('table', x, 4.3, 0, 0)
        for k in range(4):
            x = 12.75 + 1.1 * k
            thing('waiting-chair', x, 3.5, 0, 180)
            thing('waiting-chair', x, 5.1, 0, 0)
        for k in range(5):                                   # laid for lunch, more or less
            x, y = 12.8 + 0.75 * k, 4.3 + 0.22 * (-1) ** k
            lathe([(0, 0.004), (0.07, 0.004), (0.12, 0.02), (0.125, 0.022), (0.07, 0.0), (0, 0)][::-1], 'gloss:#f1ede2:1', 22, (x, y, 0.752))
            mug(x + 0.2, y + 0.02, 0.752, (FLAME, '#f2efe6', SAND)[k % 3])
        lathe([(0, 0.0), (0.17, 0.0), (0.18, 0.02), (0.18, 0.16), (0.17, 0.16), (0.165, 0.1), (0, 0.1)], RED, 26, (14.5, 4.3, 0.76))      # the chili
        lathe([(0, 0.115), (0.166, 0.115)][::-1], 'smooth:#7a2a16:1', 22, (14.5, 4.3, 0.76))
        # the kitchen, along the wall of the turnout room
        counter(x0 + 0.32, 5.4, 90, 3.6, 0.62, FLAME, sink=-0.9, top='wood:#c9a57a', uppers=False)
        with at(x0 + 0.33, 6.1, 0.9, 90):                      # a stove set in, and its hood
            box((0, 0, 0.006), (0.7, 0.54, 0.012), 'gloss:#0f1012:1', 0.003)
            for k in range(4):
                lathe([(0.1, 0.013), (0.075, 0.0135)][::-1], 'glow:#c8361a' if k == 1 else SILVER, 20, (-0.18 + 0.36 * (k % 2), -0.12 + 0.24 * (k // 2), 0))
            box((0, 0.1, 0.95), (0.7, 0.4, 0.1), SILVER, 0.01)
            box((0, 0.16, 1.65), (0.3, 0.28, 1.4), SILVER, 0.01)
            lathe([(0, 0), (0.11, 0), (0.115, 0.14), (0.105, 0.14), (0.1, 0.02), (0, 0.02)], SILVER, 22, (0.18, -0.12, 0.014))
        for z in (1.5, 1.85):
            box((x0 + 0.13, 4.6, z), (0.26, 1.6, 0.03), 'wood:#c9a57a', 0.005)
            for k in range(8):
                if z < 1.6:
                    mug(x0 + 0.13, 3.95 + 0.18 * k, z + 0.015, (FLAME, '#f2efe6', SAND, SMOKE)[k % 4])
                else:
                    lathe([(0, 0), (0.05, 0), (0.05, 0.16), (0.035, 0.18), (0.035, 0.2), (0, 0.2)], ('gloss:#7a4a26:1', RED, 'gloss:#c9a64e:1')[k % 3], 14, (x0 + 0.13, 3.95 + 0.18 * k, z + 0.015))
        with at(x0 + 0.36, 3.15, 0, 90):                       # the fridge
            box((0, 0, 0.98), (0.74, 0.66, 1.94), SILVER, 0.02, col=True)
            box((0, -0.334, 0.62), (0.7, 0.012, 0.004), DARK, 0)
            for z in (0.4, 1.3):
                box((-0.28, -0.355, z), (0.025, 0.04, 0.4), BLACK, 0.006)
            for k, (n, u, z) in enumerate((('child1', 0.1, 1.55), ('note0', 0.12, 1.2), ('duties', 0.05, 0.92))):
                pic(n, (u, -0.3315, z), 0.24 if n != 'duties' else 0.34, tilt=3 - 3 * k)
        # sofas before the match
        box((16.0, -2.4, 0.008), (4.6, 3.6, 0.016), f'cloth:{SMOKE}', 0.004)
        box((16.0, -2.4, 0.0175), (4.3, 3.3, 0.004), 'cloth:#8a3a30', 0)
        thing('sofa', 14.35, -2.4, 0.018, 90)
        thing('sofa', 16.1, -0.85, 0.018, 0)
        thing('armchair', 16.3, -3.95, 0.018, 165)
        screen('film', x1 - 0.02, -1.6, 1.3, 1.7, '-x', 0)
        with at(x1 - 0.26, -1.6, 0, -90):
            box((0, 0, 0.24), (1.7, 0.42, 0.44), WALNUT, 0.01, col=True)
        box((16.2, -2.4, 0.36), (1.1, 0.6, 0.05), WALNUT, 0.01)
        for a in (-1, 1):
            for b in (-1, 1):
                cyl((16.2 + a * 0.48, -2.4 + b * 0.24, 0.17), 0.018, 0.34, BLACK, seg=8)
        solid((16.2, -2.4, 0.2), (1.1, 0.6, 0.4))
        mug(16.0, -2.3, 0.385, SAND)
        forms(16.45, -2.45, 0.385, 30, 'chili', 1)
        table_football(11.6, -2.2, 90)
        framed('crew', 13.4, y0, 1.8, 1.8, '+y', BLACK, 0.04)
        framed('chili', 9.7, y0, 1.7, 0.66, '+y', BLACK, 0.03)
        framed('old', x0, -0.9, 1.85, 1.3, '+x', 'wood:#5d4128', 0.05)
        framed('map', 15.0, y1, 1.8, 1.4, '-y', BLACK, 0.03)
        nameplate('s_exit', 11.0, y0, '+y', 2.62, 0.45)
        nameplate('s_gear', x0, 2.0, '+x', 2.62, 1.0)
        with at(18.3, 1.6, 0, 90):                             # a bench, a bar and its weights
            box((0, 0, 0.008), (2.2, 2.0, 0.016), RUBBER, 0.004)
            box((0, 0.1, 0.44), (1.2, 0.3, 0.09), RED, 0.03)
            for u in (-0.5, 0.5):
                box((u, 0.1, 0.2), (0.06, 0.4, 0.4), BLACK, 0.008)
            for v in (-0.45, 0.65):
                box((-0.5, v, 0.5), (0.06, 0.06, 1.0), BLACK, 0.008)
                box((-0.5, v, 0.03), (0.5, 0.06, 0.05), BLACK, 0.008)
            cyl((-0.46, 0.1, 1.04), 0.014, 1.9, CHROME, 'y', 10)
            for v in (-0.7, 0.9):
                for q, r_ in enumerate((0.21, 0.17, 0.13)):
                    cyl((-0.46, v + math.copysign(0.045 * q, v), 1.04), r_, 0.04, (RUBBER, RED, RUBBER)[q], 'y', 26, 0.008)
            solid((0, 0.1, 0.55), (1.2, 1.9, 1.1))
        planter(19.2, 7.2)
        planter(19.2, -4.4)
        bin_(x0 + 0.3, 7.45, 0.17, 0.6, RED)
        with at(12.7, 6.95, 0, 20):                            # Bruno's bed, and Bruno
            lathe([(0, 0.03), (0.2, 0.03), (0.24, 0.12), (0.3, 0.12), (0.32, 0.0), (0, 0)][::-1], 'cloth:#8a3a30', 24)
            lathe([(0, 0), (0.12, 0.01), (0.16, 0.06), (0.13, 0.12), (0, 0.15)], 'cloth:#c8843c', 18, (0, 0, 0.05))
            lathe([(0, 0), (0.05, 0.01), (0.065, 0.05), (0.045, 0.095), (0, 0.105)], 'cloth:#c8843c', 14, (0.13, -0.08, 0.1))
            for s in (-1, 1):
                lathe([(0.022, 0), (0, 0.045)], 'cloth:#c8843c', 6, (0.13 + s * 0.03, -0.08 + s * 0.012, 0.19))
            tube([(-0.1, 0.1, 0.1), (-0.17, 0.0, 0.1), (-0.12, -0.12, 0.1), (0.0, -0.17, 0.1)], 0.022, 'cloth:#b87432', 8)
    thing('wall-clock', x0 + 0.03, 0.6, 2.2, 90)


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
            cyl((u, s * 0.7, 0.99), 0.018, 0.12, BLACK, 'y', 10)
            for j in range(3):
                box((u, -0.2 + 0.2 * j, 0.965), (0.025, 0.03, 0.09), (RED, 'gloss:#f1ede2:1')[k % 2], 0.008)
        solid((0, 0, 0.5), (1.4, 0.8, 1.0))


def everything():
    sheet('fire_signs')
    windows()
    doorways()
    for part in (hall, hall_things, lobby, watch, gear, day):
        part()
