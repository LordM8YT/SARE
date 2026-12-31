"""What people have at home: beds, sofas, kitchens, bathrooms, lamps and curtains. A piece stands with its back towards +y."""
from roomparts import *

PALE, OAKY, DARKY = 'wood:#d9b98a', 'wood:#b98a56', 'wood:#5b3a22'
PORCELAIN, BLACK, GLASSY, MIRROR = 'gloss:#f4f3ee:1', 'gloss:#16181b:1', 'gloss:#1b2734:1', 'gloss:#a9b9bf:1'
CLOTHES = ('#2b3a55', '#7a2f38', '#d9cdb4', '#3f5a4a', '#1d1f22', '#8a6a4a', '#5f7f94', '#c9a04a', '#e9e6de')


# --- Soft things ------------------------------------------------------------------------------------------------------------------
WALNUT_ = 'wood:#5a3622'
CHROME = 'gloss:#aeb6ba:1'       # darker metals mirror the dark of the room


def soft(rows, mat):
    """A smooth surface through a grid of points; one looks at it from the side where the rows run anticlockwise."""
    P = np.array(rows, float)
    n, m = P.shape[:2]
    du, dv = np.gradient(P, axis=1), np.gradient(P, axis=0)
    N = np.cross(du, dv)
    N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-9)
    s = SIZE.get(mat.split(':')[0], 1)
    U = np.concatenate([np.zeros((n, 1)), np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2), 1)], 1) / s
    V = np.concatenate([np.zeros((1, m)), np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2), 0)], 0) / s
    F = [[j * m + i, j * m + i + 1, (j + 1) * m + i + 1, (j + 1) * m + i] for j in range(n - 1) for i in range(m - 1)]
    uv = [[(float(U.flat[k]), float(V.flat[k])) for k in f] for f in F]
    emit([tuple(p) for p in P.reshape(-1, 3)], [tuple(q) for q in N.reshape(-1, 3)], F, mat, uvs=uv, round=True)


def pillow(c, size, mat, rot=(0, 0, 0), square=4, cells=10):
    """Stuffed cloth: thick in the middle, thin at the seams. square: how far out it stays thick."""
    t = np.sin(np.linspace(-math.pi / 2, math.pi / 2, cells + 1))
    x, y = np.meshgrid(t, t)
    z = ((1 - np.abs(x) ** square) * (1 - np.abs(y) ** square)) ** 0.42
    pull = 1 - 0.05 * (1 - z)                                # the seams are drawn in between the corners
    x, y = x * (pull + 0.05 * y * y), y * (pull + 0.05 * x * x)
    with at(m=Matrix.Translation(c) @ Euler([math.radians(a) for a in rot]).to_matrix().to_4x4()):
        top = np.stack([x * size[0] / 2, y * size[1] / 2, z * size[2] / 2], 2)
        soft(top, mat)
        soft((top * (1, 1, -1))[:, ::-1], mat)


def cover(x0, x1, y0, y1, z, fall, mat, seed=1, foot=True, thick=0.05):
    """A blanket over a bed: it hangs `fall` down at the sides and at the foot (-y)."""
    r = random.Random(seed)
    waves = [(r.uniform(2, 7), r.uniform(2, 7), r.uniform(0, 6), r.uniform(0.001, 0.003)) for _ in range(6)]
    rows = []
    half, mid, bend = (x1 - x0) / 2, (x0 + x1) / 2, 0.06

    def over(s, edge):
        """How far out, and how far down, the cloth is after s metres from the middle."""
        flat = edge - bend
        if s <= flat:
            return s, 0.0
        a = (s - flat) / bend
        if a < math.pi / 2:
            return flat + bend * math.sin(a), bend * (1 - math.cos(a))
        return edge, bend + (s - flat - bend * math.pi / 2)
    across = np.linspace(-(half + fall), half + fall, 30)
    along = np.linspace(y0 - (fall if foot else 0), y1, 26)
    for t in along:
        row = []
        for s in across:
            u, d = over(abs(s), half)
            v, e = over(y1 - t, y1 - y0) if foot else (y1 - t, 0)
            down = max(d, e)
            hang = min(1, down / 0.15)
            ripple = sum(q * math.sin(a * s * 2 + b * t * 2 + c) for a, b, c, q in waves)
            out = 0.012 * hang * math.sin(9 * (t if d > e else s) * 2 + seed)
            row.append((mid + math.copysign(u + (out if d >= e else 0), s), y1 - v - (out if e > d else 0), z + thick * 0.5 + ripple * (1 - hang) - down))
        rows.append(row)
    soft(rows, mat)
    box((mid, y1, z + 0.005), (x1 - x0, 0.02, thick * 0.7), mat, 0.008)


def rug(name, x, y, w, turn=0):
    with at(x, y, 0, turn):
        pic(name, (0, 0, 0.012), w, face='up')
        h = w / shape(name)
        for s in (-1, 1):
            box((0, s * h / 2, 0.006), (w, 0.012, 0.012), 'cloth:#d9cdb4', 0)
            box((s * w / 2, 0, 0.006), (0.012, h, 0.012), 'cloth:#d9cdb4', 0)


def curtains(x0, y0, x1, y1, high, colour, sides=((0, 0.24), (0.76, 1)), folds=0.13):
    """Curtains on a rail under the ceiling, each hanging between two shares of its length."""
    L, top = math.hypot(x1 - x0, y1 - y0), high - 0.1
    with at(x0, y0, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))):
        box((L / 2, 0, high - 0.05), (L, 0.05, 0.03), WHITE_, 0.004)
        for a, b in sides:
            a, b = a * L + 0.02, b * L - 0.02
            n = 8 * max(2, round((b - a) / folds))
            rows = []
            for z, k in ((0.05, 1.15), (0.7, 1.1), (1.5, 1.0), (top - 0.15, 0.85), (top + 0.03, 0.75)):
                rows.append([(a + (b - a) * i / n, 0.038 * k * math.sin(math.tau * i / 8 + 0.35 * math.sin(i / 5 + z)), z) for i in range(n + 1)])
            soft(rows, colour)
            P = np.array(rows)
            du, dv = np.gradient(P, axis=1), np.gradient(P, axis=0)
            N = np.cross(du, dv)
            back = P - 0.012 * N / np.linalg.norm(N, axis=2, keepdims=True)
            soft([list(map(tuple, r)) for r in back[:, ::-1]], colour)


def window(axis, at_, a, b, lo, hi, look, high, colour, frame='smooth:#f1efe8:1', blind=0.55):
    """A window with the night behind it, blinds and curtains."""
    opening(axis, at_, a, b, lo, hi)
    with into('frames'):
        window_in(axis, at_, a, b, lo, hi, look, 0.12, blind, frame)
        q, m, z = at_ - look * 0.11, (a + b) / 2, (lo + hi) / 2
        box((q, m, z) if axis == 'x' else (m, q, z), (0.012, b - a, hi - lo) if axis == 'x' else (b - a, 0.012, hi - lo), GLASSY, 0)
        solid((q, m, z) if axis == 'x' else (m, q, z), (0.05, b - a, hi - lo) if axis == 'x' else (b - a, 0.05, hi - lo))
        box((q + look * 0.02, m, z) if axis == 'x' else (m, q + look * 0.02, z), (0.03, 0.05, hi - lo) if axis == 'x' else (0.05, 0.03, hi - lo), frame, 0.004)
        if colour:
            c, p, r = at_ + look * 0.18, a - 0.3, b + 0.3
            curtains(*((c, p, c, r) if axis == 'x' else (p, c, r, c)), high, f'cloth:{colour}')


def front_door(x, y, turn, colour='#3f5a4a', frame='smooth:#f1efe8:1'):
    """The way out, shut: whoever goes through it is moved to the street."""
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * 0.53, -0.02, 1.08), (0.09, 0.05, 2.25), frame, 0.006)
        box((0, -0.02, 2.17), (1.15, 0.05, 0.09), frame, 0.006)
        box((0, -0.012, 1.06), (0.97, 0.024, 2.12), f'smooth:{colour}:1', 0.004)
        for a in (-0.23, 0.23):
            for z, h in ((0.5, 0.62), (1.32, 0.78)):
                for s in (-1, 1):
                    box((a + s * 0.165, -0.03, z), (0.02, 0.014, h), f'smooth:{colour}:1', 0.004)
                    box((a, -0.03, z + s * h / 2), (0.35, 0.014, 0.02), f'smooth:{colour}:1', 0.004)
        cyl((0, -0.03, 1.55), 0.014, 0.012, BRASS, 'y', 12, 0)
        cyl((0.41, -0.035, 1.0), 0.028, 0.02, BRASS, 'y', 16)
        cyl((0.41, -0.06, 1.0), 0.012, 0.05, BRASS, 'y', 10)
        tube([(0.41, -0.085, 1.0), (0.3, -0.085, 1.0)], 0.011, BRASS, 8)
        cyl((0.41, -0.035, 1.2), 0.025, 0.02, BRASS, 'y', 16)
        tube([(0.41, -0.05, 0.99), (0.41, -0.05, 0.99)][:1] + [(0.41, -0.05, 0.95)], 0.003, STEEL, 5)
        slab(-0.55, 0.55, -0.85, -0.15, 0.012, 'cloth:#6b5a45', 1, step=0.4, col=False)


# --- Lamps ---------------------------------------------------------------------------------------------------------------------------

def shade(r0, r1, h, colour, z=0.0):
    """A cloth lampshade with the bulb's light in it."""
    lathe([(r0, z), (r1, z + h)], f'cloth:{colour}', 24)
    lathe([(r1 - 0.004, z + h), (r0 - 0.004, z)], 'glow:#ffe9c4', 24)
    lathe([(0.0, z + h * 0.35), (0.035, z + h * 0.4), (0.03, z + h * 0.62), (0, z + h * 0.68)], GLOW, 12)


def table_lamp(x, y, z, foot='gloss:#2f6f74:1', colour='#efe3c8', power=14):
    with at(x, y, z):
        lathe([(0, 0), (0.07, 0), (0.075, 0.015), (0.03, 0.035), (0.055, 0.1), (0.06, 0.15), (0.03, 0.22), (0.01, 0.24), (0.01, 0.3)], foot, 22)
        shade(0.15, 0.1, 0.2, colour, 0.25)
        light((0, 0, 0.24), power, (0.2, 0.2), '#ffd9a4')
        light((0, 0, 0.47), power * 0.6, (0.15, 0.15), '#ffd9a4', up=True)


def floor_lamp(x, y, colour='#efe3c8', metal=BRASS):
    with at(x, y, 0):
        lathe([(0, 0), (0.15, 0), (0.15, 0.015), (0.02, 0.03), (0.011, 0.05), (0.011, 1.5)], metal, 22)
        shade(0.23, 0.17, 0.28, colour, 1.42)
        light((0, 0, 1.41), 26, (0.35, 0.35), '#ffd9a4')
        light((0, 0, 1.72), 22, (0.25, 0.25), '#ffd9a4', up=True)
        solid((0, 0, 0.8), (0.2, 0.2, 1.6))


def plafond(x, y, high, name=None, r=0.19, power=105, colour='#ffe6c0'):
    """A round lamp flat on the ceiling, and with a name one in the game too."""
    cyl((x, y, high - 0.012), r + 0.02, 0.024, BRASS, seg=28)
    lathe([(0, -0.085), (r * 0.6, -0.075), (r * 0.92, -0.045), (r, -0.02)], 'glow:#fff0d4', 28, (x, y, high))
    light((x, y, high - 0.1), power, (r * 1.6, r * 1.6), colour)
    if name:
        GLIM[-1]['at'] = (*GLIM[-1]['at'][:2], T[-1].translation.z + high - 0.05)
        lamp(name, (x, y, high - 0.3), colour, 7, 0.5, 0)


def pendant(x, y, z, high, colour='#1c1e20', r=0.2, power=36):
    arc = [(r * math.cos(a), r * 0.85 * math.sin(a)) for a in np.linspace(0, math.pi / 2 - 0.12, 8)]
    lathe(arc, f'gloss:{colour}:1', 26, (x, y, z))
    lathe([(q * 0.97, h * 0.97) for q, h in arc][::-1], 'gloss:#f4ead2:1', 26, (x, y, z))
    lathe([(0, -0.01), (0.04, 0.01), (0.05, 0.06), (0.02, 0.1)], GLOW, 12, (x, y, z + 0.02))
    tube([(x, y, z + r * 0.8), (x, y, high)], 0.005, DARK, 5)
    cyl((x, y, high - 0.012), 0.05, 0.024, f'gloss:{colour}:1', seg=16)
    light((x, y, z - 0.02), power, (0.3, 0.3), '#ffdfae')


# --- Seats and tables ------------------------------------------------------------------------------------------------------------------

def couch(x, y, turn=0, wide=2.1, colour='#6f7f7a', extra=('#c9774f', '#e4d6b4'), legs=PALE, deep=0.92, seed=1):
    """A sofa; with wide 0.95 it is an armchair."""
    m, r = f'cloth:{colour}', random.Random(seed)
    with at(x, y, 0, turn):
        for a in (-1, 1):
            for b in (-1, 1):
                lathe([(0.018, 0), (0.028, 0.13)], legs, 12, (a * (wide / 2 - 0.09), b * (deep / 2 - 0.09), 0))
            box((a * (wide / 2 - 0.085), 0, 0.38), (0.17, deep, 0.5), m, 0.05)
        box((0, 0, 0.22), (wide - 0.3, deep - 0.04, 0.18), m, 0.02)
        box((0, deep / 2 - 0.09, 0.48), (wide - 0.3, 0.18, 0.62), m, 0.05)
        n = max(1, round((wide - 0.34) / 0.72))
        w = (wide - 0.34) / n
        for k in range(n):
            u = -(wide - 0.34) / 2 + w * (k + 0.5)
            pillow((u, -0.08, 0.38), (w * 1.02, deep - 0.18, 0.21), m, square=10)
            pillow((u, deep / 2 - 0.25, 0.64), (w * 0.98, 0.5, 0.23), m, rot=(76, 0, r.uniform(-2, 2)), square=7)
        for k, c in enumerate(extra):
            u = (-1, 1)[k % 2] * (wide / 2 - 0.36) if n > 1 else 0
            pillow((u, 0.02, 0.61), (0.42, 0.42, 0.15), f'cloth:{c}', rot=(64, 0, (-1, 1)[k % 2] * -16 + r.uniform(-6, 6)))
        solid((0, 0, 0.24), (wide, deep, 0.48))
        solid((0, deep / 2 - 0.1, 0.45), (wide, 0.2, 0.9))


def coffee_table(x, y, turn=0, wide=1.1, deep=0.6, top=OAKY, legs=IRON):
    with at(x, y, 0, turn):
        box((0, 0, 0.4), (wide, deep, 0.035), top, 0.008)
        box((0, 0, 0.17), (wide - 0.12, deep - 0.1, 0.02), top, 0.005)
        for a in (-1, 1):
            for b in (-1, 1):
                box((a * (wide / 2 - 0.05), b * (deep / 2 - 0.05), 0.19), (0.03, 0.03, 0.38), legs, 0.004)
        solid((0, 0, 0.21), (wide, deep, 0.42))


def chair(x, y, turn=0, wood=OAKY, seat='#c9b48a'):
    """One sits looking to -y."""
    with at(x, y, 0, turn):
        for a in (-1, 1):
            tube([(a * 0.18, -0.19, 0), (a * 0.17, -0.17, 0.44)], 0.017, wood, 8)
            tube([(a * 0.18, 0.22, 0), (a * 0.17, 0.18, 0.44), (a * 0.165, 0.25, 0.88)], 0.017, wood, 8)
            tube([(a * 0.176, -0.18, 0.22), (a * 0.176, 0.2, 0.22)], 0.01, wood, 6)
        box((0, 0, 0.44), (0.42, 0.42, 0.03), wood, 0.01)
        pillow((0, -0.01, 0.468), (0.4, 0.4, 0.05), f'cloth:{seat}', square=8, cells=8)
        for z, h in ((0.82, 0.09), (0.64, 0.05)):
            box((0, 0.235 if z > 0.7 else 0.213, z), (0.34, 0.018, h), wood, 0.006, rot=(-9, 0, 0))
        solid((0, 0, 0.23), (0.42, 0.42, 0.46))
        solid((0, 0.21, 0.6), (0.4, 0.06, 0.55))


def dining(x, y, turn=0, wide=1.5, deep=0.85, wood=OAKY, seats=2, seat='#c9b48a', ends=False):
    """A table with chairs along both long sides."""
    with at(x, y, 0, turn):
        box((0, 0, 0.735), (wide, deep, 0.035), wood, 0.008)
        box((0, 0, 0.68), (wide - 0.2, deep - 0.18, 0.07), wood, 0.004)
        for a in (-1, 1):
            for b in (-1, 1):
                lathe([(0.02, 0), (0.034, 0.7)], wood, 14, (a * (wide / 2 - 0.1), b * (deep / 2 - 0.1), 0))
        solid((0, 0, 0.375), (wide, deep, 0.75))
        r = random.Random(int(x * 7 + y * 3))
        for k in range(seats):
            u = -wide / 2 + wide * (k + 0.5) / seats
            chair(u, -deep / 2 - 0.12, 180 + r.uniform(-7, 7), wood, seat)
            chair(u, deep / 2 + 0.12, r.uniform(-7, 7), wood, seat)
        if ends:
            chair(-wide / 2 - 0.14, 0, 90 + r.uniform(-7, 7), wood, seat)
            chair(wide / 2 + 0.14, 0, -90 + r.uniform(-7, 7), wood, seat)


def stool(x, y, seat='#7a3f2c', high=0.68, metal=IRON):
    with at(x, y, 0):
        cyl((0, 0, high), 0.17, 0.06, f'cloth:{seat}', seg=22, bevel=0.02)
        for k in range(4):
            a = math.radians(45 + 90 * k)
            tube([(0.11 * math.cos(a), 0.11 * math.sin(a), high - 0.03), (0.2 * math.cos(a), 0.2 * math.sin(a), 0)], 0.012, metal, 8)
        lathe([(0.158, 0.21), (0.17, 0.21), (0.17, 0.225), (0.158, 0.225), (0.158, 0.21)], metal, 24)
        solid((0, 0, high / 2), (0.34, 0.34, high))


# --- Cupboards --------------------------------------------------------------------------------------------------------------------------

def drawers(x, y, turn=0, wide=1.0, high=0.8, deep=0.45, rows=3, columns=2, wood=PALE, knob=BRASS, legs=0.1, ajar=None):
    """A chest of drawers. ajar: (row, column) of one that nobody shut."""
    with at(x, y, 0, turn):
        box((0, 0.01, (high + legs) / 2), (wide, deep - 0.02, high - legs), wood, 0.006)
        box((0, 0, high + 0.0), (wide + 0.03, deep + 0.02, 0.025), wood, 0.006)
        for a in (-1, 1):
            for b in (-1, 1):
                lathe([(0.014, 0), (0.022, legs)], wood, 10, (a * (wide / 2 - 0.06), b * (deep / 2 - 0.06), 0))
        w, h = (wide - 0.04) / columns, (high - legs - 0.04) / rows
        for i in range(columns):
            for j in range(rows):
                u, z = -wide / 2 + 0.02 + w * (i + 0.5), legs + 0.02 + h * (j + 0.5)
                out = 0.13 if ajar == (j, i) else 0
                box((u, -deep / 2 - out, z), (w - 0.012, 0.02, h - 0.012), wood, 0.004)
                if out:
                    box((u, -deep / 2 - out / 2 + 0.01, z - 0.03), (w - 0.04, out, h - 0.09), DARK, 0)
                    box((u, -deep / 2 - out / 2 + 0.01, z + h * 0.24), (w - 0.07, out - 0.02, 0.05), 'cloth:#d9cdb4', 0.015)
                for s in ((-0.25, 0.25) if w > 0.6 else (0,)):
                    lathe([(0, 0), (0.008, 0), (0.008, 0.012), (0.016, 0.018), (0.012, 0.028), (0, 0.03)], knob, 12, (u + s * w, -deep / 2 - out - 0.01, z), 'y', (0, 0, 180))
        solid((0, 0, high / 2), (wide, deep, high))


def nightstand(x, y, turn=0, wood=PALE, lit=True, book=True):
    drawers(x, y, turn, 0.46, 0.52, 0.4, 2, 1, wood)
    with at(x, y, 0.513, turn):
        if lit:
            table_lamp(-0.08, 0.06, 0)
        if book:
            box((0.12, -0.07, 0.015), (0.13, 0.19, 0.028), 'card:#7a2f38', 0.002, rot=(0, 0, 14))
            box((0.12, -0.07, 0.04), (0.12, 0.17, 0.02), 'card:#1f4a5e', 0.002, rot=(0, 0, -8))


def wardrobe(x, y, turn=0, wide=1.6, high=2.15, deep=0.6, wood=PALE, doors=3, mirror=1):
    with at(x, y, 0, turn):
        box((0, 0.01, high / 2), (wide, deep - 0.03, high), wood, 0.006)
        box((0, 0, high), (wide + 0.04, deep + 0.03, 0.035), wood, 0.008)
        w = (wide - 0.03) / doors
        for k in range(doors):
            u = -wide / 2 + 0.015 + w * (k + 0.5)
            box((u, -deep / 2 + 0.005, high / 2 + 0.03), (w - 0.01, 0.022, high - 0.12), wood, 0.004)
            if k == mirror:
                box((u, -deep / 2 - 0.008, high / 2 + 0.03), (w - 0.09, 0.006, high - 0.24), MIRROR, 0.002)
            else:
                for s in (-1, 1):
                    box((u + s * (w / 2 - 0.06), -deep / 2 - 0.01, high / 2 + 0.03), (0.02, 0.012, high - 0.26), wood, 0.004)
            box((u + (1 if k % 2 == 0 else -1) * (w / 2 - 0.035), -deep / 2 - 0.02, high / 2), (0.014, 0.022, 0.2), BRASS, 0.004)
        solid((0, 0, high / 2), (wide, deep, high))


def clothes_rail(x0, y0, x1, y1, z=1.65, seed=1, gap=0.075):
    """A rail full of clothes on hangers."""
    r, L = random.Random(seed), math.hypot(x1 - x0, y1 - y0)
    with at(x0, y0, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))):
        tube([(0, 0, z), (L, 0, z)], 0.013, CHROME, 10)
        u = 0.08
        while u < L - 0.06:
            c, long, w = r.choice(CLOTHES), r.uniform(0.62, 1.05), r.uniform(0.38, 0.46)
            with at(u, 0, z, 90 + r.uniform(-5, 5)):
                tube([(0, 0, 0.012), (0.0, 0, -0.06)], 0.003, CHROME, 5)
                rows = []
                for h, half, t in ((-0.06, 0.05, 0.008), (-0.12, w / 2, 0.018), (-0.2, w / 2 + 0.01, 0.026), (-0.12 - long * 0.6, w / 2 - 0.01, 0.022), (-0.12 - long, w / 2, 0.026)):
                    ring = []
                    for q in range(13):
                        a = math.tau * q / 12
                        ring.append((half * math.cos(a), t * math.sin(a) * (1 + 0.4 * math.sin(3 * a)), h))
                    rows.append(ring)
                soft(rows[::-1], f'cloth:{c}')
            u += gap * r.uniform(0.8, 1.35)


def shelf_books(x, y, z, wide, seed=1, high=0.26):
    """A row of books, their backs towards -y."""
    r, u = random.Random(seed), x - wide / 2
    while u < x + wide / 2 - 0.05:
        t, h = r.uniform(0.018, 0.045), high * r.uniform(0.7, 1.0)
        c = r.choice(('#6b2a26', '#1f4a3e', '#2a3a5a', '#c98a3a', '#e4d6b4', '#4a3040', '#7f9aa0', '#d8d2c4', '#35343c'))
        box((u + t / 2, y + r.uniform(-0.01, 0.01), z + h / 2), (t - 0.002, 0.17, h), f'card:{c}', 0)
        u += t


def bookcase(x, y, turn=0, wide=0.9, high=1.9, deep=0.3, rows=5, wood=PALE, seed=1):
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, deep / 2 - 0.008, high / 2), (wide, 0.014, high), wood, 0)
        for s in (-1, 1):
            box((s * (wide / 2 - 0.012), 0, high / 2), (0.024, deep, high), wood, 0.003)
        for j in range(rows + 1):
            box((0, 0, 0.04 + (high - 0.052) * j / rows), (wide - 0.04, deep - 0.01, 0.022), wood, 0.003)
        for j in range(rows):
            z = 0.051 + (high - 0.052) * j / rows
            half = r.uniform(0.45, 0.85) * (wide - 0.08)
            shelf_books(-(wide - 0.08 - half) / 2, 0.02, z, half, seed * 10 + j, (high / rows) * 0.8)
            left = wide / 2 - 0.04 - (-(wide - 0.08) / 2 + half)
            if left > 0.14:
                vase(wide / 2 - 0.05 - left / 2, 0, z, r.choice(('#2f6f74', '#c9774f', '#e4d6b4', '#3b4046')), min(0.8, left * 3))
        solid((0, 0, high / 2), (wide, deep, high))


def vase(x, y, z, colour='#2f6f74', s=1.0):
    lathe([(0, 0), (0.04 * s, 0), (0.075 * s, 0.07 * s), (0.07 * s, 0.13 * s), (0.028 * s, 0.2 * s), (0.036 * s, 0.24 * s), (0.026 * s, 0.24 * s), (0.02 * s, 0.2 * s)], f'gloss:{colour}:1', 20, (x, y, z))


def twigs(x, y, z, high=0.5, colour='wood:#a88a5a', seed=1):
    r = random.Random(seed)
    for _ in range(7):
        a, lean = r.uniform(0, math.tau), r.uniform(0.05, 0.2)
        top = (x + lean * math.cos(a), y + lean * math.sin(a), z + high * r.uniform(0.7, 1))
        tube([(x, y, z), (x + lean * 0.3 * math.cos(a), y + lean * 0.3 * math.sin(a), z + high * 0.5), top], 0.0035, colour, 5)
        pillow(top, (0.03, 0.03, 0.09), 'cloth:#e4d6b4', square=2, cells=4)


# --- Beds --------------------------------------------------------------------------------------------------------------------------------

def bed(x, y, turn=0, wide=1.6, wood=PALE, quilt='#5f7f94', sheet_='#efeae0', throw=None, seed=1, high_head=1.05, soft_head=None):
    """Its head stands towards +y; the whole of it is 2.1 m long."""
    with at(x, y, 0, turn):
        half, n = wide / 2, 2 if wide > 1.3 else 1
        box((0, 0, 0.23), (wide + 0.06, 2.08, 0.14), wood, 0.01)
        for a in (-1, 1):
            box((a * (half - 0.04), -0.98, 0.09), (0.07, 0.07, 0.18), wood, 0.006)
        if soft_head:
            k = max(2, round(wide / 0.4))
            for q in range(k):
                pillow((-half + wide * (q + 0.5) / k, 1.05, high_head - 0.32), (wide / k * 1.02, 0.7, 0.14), f'cloth:{soft_head}', rot=(90, 0, 0), square=9)
            box((0, 1.075, high_head / 2), (wide + 0.06, 0.05, high_head), f'cloth:{soft_head}', 0.02)
        else:
            box((0, 1.06, high_head / 2), (wide + 0.06, 0.05, high_head), wood, 0.012)
            box((0, 1.05, high_head + 0.01), (wide + 0.1, 0.09, 0.04), wood, 0.012)
        box((0, 0, 0.42), (wide - 0.02, 2.0, 0.25), f'cloth:{sheet_}', 0.07)
        cover(-half - 0.02, half + 0.02, -1.03, 0.45, 0.555, 0.27, f'cloth:{quilt}', seed)
        box((0, 0.5, 0.572), (wide + 0.03, 0.22, 0.045), f'cloth:{sheet_}', 0.02)       # the sheet, turned back
        for k in range(n):
            u = (k - (n - 1) / 2) * wide / n
            pillow((u, 0.8, 0.62), (wide / n * 0.88, 0.46, 0.2), f'cloth:{sheet_}', rot=(16, 0, 3 - 7 * k))
            pillow((u * 0.96, 0.68, 0.68), (wide / n * 0.8, 0.42, 0.17), f'cloth:{quilt}', rot=(34, 0, -4 + 6 * k))
        if throw:
            cover(-half - 0.035, half + 0.035, -0.98, -0.5, 0.575, 0.3, f'cloth:{throw}', seed + 3, foot=False, thick=0.05)
        solid((0, 0, 0.3), (wide + 0.06, 2.1, 0.6))
        solid((0, 1.06, high_head / 2), (wide + 0.06, 0.08, high_head))


# --- The kitchen -----------------------------------------------------------------------------------------------------------------------

def fridge(x, y, turn=0, colour='steel:#c9cdd0:1', notes=()):
    with at(x, y, 0, turn):
        box((0, 0.02, 0.93), (0.7, 0.64, 1.82), colour, 0.02, col=True)
        for z, h in ((0.42, 0.72), (1.31, 1.02)):
            box((0, -0.315, z), (0.69, 0.05, h), colour, 0.015)
        for z, h in ((0.68, 0.16), (1.1, 0.4)):
            box((-0.28, -0.365, z), (0.02, 0.02, h), CHROME, 0.006)
            for s in (-1, 1):
                box((-0.28, -0.35, z + s * (h / 2 - 0.02)), (0.02, 0.03, 0.02), CHROME, 0.004)
        r = random.Random(3)
        for k, n in enumerate(notes):
            pic(n, (-0.08 + 0.19 * (k % 2) + r.uniform(-0.02, 0.02), -0.3425, 1.58 - 0.27 * (k // 2)), 0.15, tilt=r.uniform(-7, 7))
            cyl((-0.08 + 0.19 * (k % 2), -0.345, 1.64 - 0.27 * (k // 2)), 0.012, 0.01, ('gloss:#c8452f:1', 'gloss:#2f6f74:1')[k % 2], 'y', 10, 0)


def cooker(x, y, turn=0, high=0.9, body='steel:#c4c8cb:1', hood=True):
    """An oven with a glass top, 0.6 wide, and a hood over it."""
    with at(x, y, 0, turn):
        box((0, 0.01, high / 2), (0.6, 0.58, high), body, 0.005, col=True)
        box((0, 0, high + 0.004), (0.59, 0.56, 0.012), BLACK, 0.003)
        for u, v, r in ((-0.14, -0.13, 0.09), (0.15, -0.13, 0.075), (-0.14, 0.13, 0.075), (0.15, 0.13, 0.1)):
            lathe([(r, high + 0.011), (r - 0.006, high + 0.011)], 'steel:#7f868a:1', 26, (u, v, 0))
        box((0, -0.285, 0.44), (0.56, 0.03, 0.5), BLACK, 0.006)
        box((0, -0.302, 0.44), (0.42, 0.006, 0.3), 'gloss:#2a2320:1', 0.002)
        box((0, -0.33, 0.66), (0.46, 0.022, 0.022), CHROME, 0.006)
        for s in (-1, 1):
            box((s * 0.21, -0.313, 0.66), (0.02, 0.035, 0.02), CHROME, 0.003)
        for k in range(5):
            cyl((-0.22 + 0.11 * k, -0.295, 0.79), 0.021, 0.03, BLACK, 'y', 16)
        box((0, -0.29, 0.13), (0.56, 0.02, 0.1), body, 0.004)
        if hood:
            box((0, 0.05, 1.6), (0.6, 0.48, 0.05), body, 0.006)
            box((0, 0.17, 1.98), (0.28, 0.24, 0.74), body, 0.006)
            box((0, -0.02, 1.573), (0.3, 0.05, 0.008), GLOW, 0)
            light((0, 0, 1.56), 9, (0.35, 0.1))


def pan(x, y, z, colour=BLACK, r=0.12, turn=30, lid=False):
    with at(x, y, z, turn):
        h = 0.11 if lid else 0.045
        lathe([(0, 0), (r * 0.9, 0), (r, h), (r - 0.006, h), (r * 0.88, 0.006), (0, 0.006)], colour, 26)
        tube([(r, 0, h * 0.8), (r + 0.18, 0, h * 0.8 + 0.03)], 0.01, DARK, 8)
        if lid:
            lathe([(r + 0.002, h), (r * 0.6, h + 0.025), (0, h + 0.032)], 'steel:#c4c8cb:1', 26)
            lathe([(0.012, h + 0.03), (0.02, h + 0.055), (0, h + 0.06)], DARK, 12)


def kettle(x, y, z):
    lathe([(0, 0), (0.075, 0), (0.08, 0.02), (0.07, 0.17), (0.05, 0.2), (0, 0.205)], CHROME, 24, (x, y, z))
    lathe([(0.012, 0.2), (0.012, 0.22), (0, 0.225)], DARK, 10, (x, y, z))
    tube([(x + 0.065, y, z + 0.18), (x + 0.12, y, z + 0.17), (x + 0.125, y, z + 0.08), (x + 0.078, y, z + 0.04)], 0.009, DARK, 8)
    tube([(x - 0.065, y, z + 0.13), (x - 0.1, y, z + 0.175)], 0.013, CHROME, 8)


def knives(x, y, z):
    box((x, y, z + 0.1), (0.1, 0.13, 0.2), OAKY, 0.008, rot=(-14, 0, 0))
    for k in range(4):
        box((x - 0.03 + 0.02 * k, y + 0.03 - 0.02 * (k % 2), z + 0.235), (0.012, 0.02, 0.08), DARK, 0.003, rot=(-14, 0, 0))


def fruit(x, y, z, seed=2):
    r = random.Random(seed)
    lathe([(0, 0), (0.06, 0), (0.13, 0.06), (0.125, 0.06), (0.055, 0.008), (0, 0.008)], 'gloss:#e4d6b4:1', 26, (x, y, z))
    for k in range(6):
        a = k * 1.05
        c = r.choice(('#d9762f', '#c8452f', '#d9b43a', '#7f9a3a'))
        q = 0.036
        lathe([(q * math.sin(t), -q * math.cos(t)) for t in np.linspace(0, math.pi, 8)], f'gloss:{c}:1', 14, (x + 0.06 * math.cos(a) * (k > 0), y + 0.06 * math.sin(a) * (k > 0), z + (0.05 if k else 0.09)))


def plates(x, y, z, n=4, colour='gloss:#efeae0:1', r=0.12):
    for k in range(n):
        lathe([(0, 0), (r * 0.6, 0), (r, 0.016), (r - 0.004, 0.019), (r * 0.58, 0.006), (0, 0.006)], colour, 24, (x, y, z + 0.009 * k))


# --- The bathroom ---------------------------------------------------------------------------------------------------------------------

def basin(x, y, turn=0, wide=0.8, wood=OAKY, mirror=True, bowls=1):
    """A cupboard with a wash basin on it, and a mirror with a lamp."""
    with at(x, y, 0, turn):
        box((0, 0.02, 0.5), (wide, 0.44, 0.6), wood, 0.006)
        n = max(2, round(wide / 0.45))
        for k in range(n):
            box((-wide / 2 + wide * (k + 0.5) / n, -0.205, 0.5), (wide / n - 0.012, 0.018, 0.57), wood, 0.004)
            box((-wide / 2 + wide * (k + 0.5) / n, -0.222, 0.74), (0.16, 0.016, 0.012), CHROME, 0.003)
        box((0, 0, 0.815), (wide + 0.02, 0.5, 0.03), PORCELAIN, 0.006)
        for b in range(bowls):
            u = (b - (bowls - 1) / 2) * wide / bowls
            lathe([(0.03, 0.03), (0.15, 0.05), (0.2, 0.13), (0.21, 0.13), (0.17, 0.03), (0.12, 0)][::-1], PORCELAIN, 30, (u, -0.01, 0.83))
            lathe([(0, 0.032), (0.15, 0.052)][::-1], PORCELAIN, 30, (u, -0.01, 0.83))
            tube([(u, 0.215, 0.83), (u, 0.215, 1.1), (u, 0.17, 1.14), (u, 0.08, 1.13), (u, 0.06, 1.09)], 0.012, CHROME, 10)
            box((u + 0.05, 0.215, 0.9), (0.06, 0.016, 0.014), CHROME, 0.004)
            if mirror:
                box((u, 0.235, 1.6), (min(0.75, wide / bowls - 0.05), 0.02, 0.85), MIRROR, 0.004)
                box((u, 0.225, 2.07), (0.5, 0.05, 0.035), GLOW, 0.004)
                light((u, 0.15, 2.05), 16, (0.5, 0.05))
        with at(wide / 2 - 0.1, 0.1, 0.83):                  # toothbrushes
            lathe([(0, 0), (0.032, 0), (0.036, 0.1), (0.032, 0.1), (0.028, 0.006)], 'gloss:#2f6f74:1', 16)
            for k, c in enumerate(('#c8452f', '#f1efe8')):
                tube([(0, 0.01 * k, 0.02), (0.03 - 0.055 * k, 0.012, 0.19)], 0.004, f'gloss:{c}:1', 6)
        solid((0, 0, 0.42), (wide, 0.5, 0.84))


def bath(x, y, turn=0, wide=1.7, curtain='#7fa3a0', high=2.6):
    """A tub along the wall at +y, with a shower over its left end."""
    with at(x, y, 0, turn):
        deep, z = 0.75, 0.56
        rows = []
        for k, h in ((1.0, z), (0.93, z - 0.02), (0.86, 0.3), (0.72, 0.15), (0.0, 0.13)):
            ring = []
            for q in range(33):
                a = math.tau * q / 32
                c, s = math.cos(a), math.sin(a)
                ring.append(((wide / 2 - 0.05) * k * math.copysign(abs(c) ** 0.45, c), (deep / 2 - 0.05) * k * math.copysign(abs(s) ** 0.6, s), h))
            rows.append(ring)
        soft(rows, PORCELAIN)
        for s in (-1, 1):
            box((0, s * (deep / 2 - 0.03), z - 0.01), (wide, 0.06, 0.04), PORCELAIN, 0.012)
            box((s * (wide / 2 - 0.04), 0, z - 0.01), (0.08, deep, 0.04), PORCELAIN, 0.012)
            for t in (-1, 1):                                # the corners outside the oval
                box((s * (wide / 2 - 0.1), t * (deep / 2 - 0.06), z - 0.012), (0.2, 0.12, 0.034), PORCELAIN, 0.004)
        for s in (-1, 1):
            box((0, s * (deep / 2 - 0.01), z / 2 - 0.01), (wide, 0.02, z - 0.02), PORCELAIN, 0.004)
            box((s * (wide / 2 - 0.01), 0, z / 2 - 0.01), (0.02, deep, z - 0.02), PORCELAIN, 0.004)
        u = -wide / 2 + 0.02
        tube([(u, 0, 0.75), (u + 0.13, 0, 0.75), (u + 0.14, 0, 0.71)], 0.017, CHROME, 10)
        for s in (-1, 1):
            cyl((u + 0.02, s * 0.1, 0.77), 0.024, 0.05, CHROME, 'x', 14)
        tube([(u + 0.01, 0, 0.8), (u + 0.01, 0, 2.05), (u + 0.25, 0, 2.1), (u + 0.27, 0, 2.05)], 0.011, CHROME, 10)
        lathe([(0.02, 0.03), (0.09, 0.0), (0, -0.002)][::-1], CHROME, 22, (u + 0.27, 0, 2.02))
        if curtain:
            curtains(-wide / 2, -deep / 2 - 0.06, wide / 2, -deep / 2 - 0.06, high, f'cloth:{curtain}', ((0.62, 1),))
        for k, (c, h) in enumerate((('#d9762f', 0.2), ('#2f6f74', 0.17), ('#f1efe8', 0.22))):
            lathe([(0, 0), (0.028, 0), (0.028, h * 0.75), (0.01, h * 0.82), (0.01, h)], f'gloss:{c}:1', 14, (wide / 2 - 0.05, 0.12 + 0.07 * k, z + 0.012))
        solid((0, 0, z / 2), (wide, deep, z))


def shower(x, y, turn=0, wide=1.0, deep=1.0, tile_='tile:#dfe5e2'):
    """A corner behind glass: walls stand at -x and +y."""
    with at(x, y, 0, turn):
        slab(-wide / 2, wide / 2, -deep / 2, deep / 2, 0.03, 'smooth:#4a5054:1', 1, step=1, col=False)
        cyl((0, 0, 0.034), 0.05, 0.006, CHROME, seg=20)
        box((0, -deep / 2, 1.05), (wide, 0.012, 2.04), 'glass:#bcd3d6:.16', 0)
        box((0, -deep / 2, 2.08), (wide, 0.03, 0.03), CHROME, 0.004)
        for u in (-wide / 2 + 0.01, wide / 2 - 0.01):
            box((u, -deep / 2, 1.05), (0.02, 0.03, 2.04), CHROME, 0.004)
        tube([(0, deep / 2 - 0.02, 1.0), (0, deep / 2 - 0.02, 2.15), (0, deep / 2 - 0.3, 2.2), (0, deep / 2 - 0.32, 2.15)], 0.012, CHROME, 10)
        cyl((0, deep / 2 - 0.32, 2.13), 0.13, 0.015, CHROME, seg=28)
        box((0, deep / 2 - 0.04, 1.05), (0.26, 0.05, 0.05), CHROME, 0.01)
        solid((0, -deep / 2, 1.05), (wide, 0.04, 2.1))


def towels(x, y, face, colours=('#2f6f74', '#efeae0'), z=1.25, wide=0.6):
    with at(x, y, z, FACE[face]):
        tube([(-wide / 2, 0, 0), (-wide / 2, -0.07, 0), (wide / 2, -0.07, 0), (wide / 2, 0, 0)], 0.008, CHROME, 8)
        w = wide / len(colours)
        for k, c in enumerate(colours):
            u, long = -wide / 2 + w * (k + 0.5), 0.5 - 0.09 * (k % 2)
            rows = [[(u + (i / 8 - 0.5) * w * 0.88, -0.07 + dy * (1 + 0.25 * math.sin(i * 1.7 + k)), h) for i in range(9)]
                    for dy, h in ((-0.022, -long), (-0.022, -0.25), (-0.02, -0.02), (-0.012, 0.013), (0.012, 0.013), (0.02, -0.02), (0.022, -long + 0.06))]
            soft(rows, f'cloth:{c}')
            soft([q[::-1] for q in rows], f'cloth:{c}')


def paper_holder(x, y, face, z=0.75):
    with at(x, y, z, FACE[face]):
        box((0, -0.01, 0.05), (0.13, 0.02, 0.03), CHROME, 0.004)
        cyl((0, -0.07, 0), 0.052, 0.1, 'paper:#f4f1ea', 'x', 20)
        tube([(0.07, -0.01, 0.05), (0.07, -0.07, 0.0), (-0.06, -0.07, 0.0)], 0.005, CHROME, 6)


# --- Screens -------------------------------------------------------------------------------------------------------------------------------

def tv_bench(x, y, turn=0, wide=1.6, wood=PALE):
    drawers(x, y, turn, wide, 0.46, 0.4, 1, 3, wood, legs=0.12)


def flat_tv(name, w=1.1, picture='tv_off'):
    """A thing one can carry off; it stands on z = 0 and looks to -y."""
    with into(name):
        h = w * 0.57
        box((0, 0, h / 2 + 0.07), (w, 0.035, h), BLACK, 0.006)
        box((0, -0.0185, h / 2 + 0.075), (w - 0.025, 0.002, h - 0.03), 'gloss:#0c1016:1', 0)
        box((0, 0.03, h / 2 + 0.03), (w * 0.6, 0.04, h * 0.55), DARK, 0.01)
        box((0, 0.01, 0.05), (0.1, 0.03, 0.1), BLACK, 0.004)
        box((0, 0, 0.006), (w * 0.42, 0.22, 0.012), BLACK, 0.004)
        cyl((w / 2 - 0.05, -0.02, 0.083), 0.004, 0.004, 'glow:#ff4a3a', 'y', 8, 0)


def microwave(name):
    with into(name):
        box((0, 0, 0.15), (0.48, 0.34, 0.28), 'steel:#c4c8cb:1', 0.008)
        box((-0.06, -0.173, 0.15), (0.34, 0.012, 0.25), BLACK, 0.006)
        box((0.17, -0.173, 0.15), (0.12, 0.01, 0.25), DARK, 0.004)
        box((0.17, -0.18, 0.24), (0.09, 0.004, 0.03), 'glow:#58c8a8', 0)
        for k in range(9):
            box((0.14 + 0.03 * (k % 3), -0.18, 0.19 - 0.03 * (k // 3)), (0.02, 0.005, 0.018), 'smooth:#8a9094:1', 0.001)
        cyl((0.17, -0.185, 0.06), 0.022, 0.02, CHROME, 'y', 18)
        box((0.095, -0.193, 0.15), (0.014, 0.02, 0.2), CHROME, 0.004)
        for a in (-0.2, 0.2):
            for b in (-0.13, 0.13):
                cyl((a, b, 0.005), 0.012, 0.01, RUBBER, seg=10, bevel=0)


def toaster(name, colour='#b8402f'):
    with into(name):
        box((0, 0, 0.1), (0.3, 0.17, 0.17), f'gloss:{colour}:1', 0.03)
        box((0, 0, 0.186), (0.25, 0.11, 0.006), CHROME, 0.002)
        for s in (-1, 1):
            box((0, s * 0.028, 0.19), (0.2, 0.02, 0.004), DARK, 0)
        box((0, 0.028, 0.2), (0.12, 0.012, 0.05), 'card:#c98a4a', 0.004)
        box((0.158, 0, 0.13), (0.02, 0.04, 0.014), DARK, 0.003)
        cyl((0.152, 0, 0.06), 0.014, 0.012, CHROME, 'x', 14)
        for a in (-0.12, 0.12):
            box((a, 0, 0.007), (0.02, 0.14, 0.014), RUBBER, 0)


def laptop(x, y, z, turn=0, picture='desktop'):
    with at(x, y, z, turn):
        box((0, 0, 0.009), (0.34, 0.24, 0.016), 'steel:#a9aeb2:1', 0.004)
        box((0, 0.02, 0.0175), (0.29, 0.1, 0.002), DARK, 0)
        with at(m=Matrix.Translation((0, 0.12, 0.016)) @ Matrix.Rotation(math.radians(-16), 4, 'X')):
            box((0, 0, 0.115), (0.34, 0.008, 0.23), 'steel:#a9aeb2:1', 0.003)
            pic(picture, (0, -0.0048, 0.118), 0.32, 0.2, glow=1)


# --- For families ------------------------------------------------------------------------------------------------------------------------

def bricks(x, y, z=0.0, seed=1, count=14):
    """Toys on the floor."""
    r = random.Random(seed)
    for _ in range(count):
        c = r.choice(('#c8452f', '#3a62b0', '#e8c13a', '#3a8a4a', '#e88a2a'))
        s = r.uniform(0.03, 0.05)
        box((x + r.gauss(0, 0.22), y + r.gauss(0, 0.2), z + s / 2 + 0.001), (s * r.choice((1, 2)), s, s), f'gloss:{c}:1', 0.004, rot=(0, 0, r.uniform(0, 90)))


def teddy(x, y, z, turn=0, colour='#a8744a', s=1.0):
    m = f'cloth:{colour}'

    def ball(u, v, w, a, b, c):
        n = 10
        soft([[(u + a * math.cos(t) * math.cos(p), v + b * math.cos(t) * math.sin(p), w + c * math.sin(t)) for p in np.linspace(0, math.tau, 15)] for t in np.linspace(-math.pi / 2, math.pi / 2, n)], m)
    with at(m=Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Scale(s, 4)):
        ball(0, 0, 0.11, 0.09, 0.08, 0.11)
        ball(0, -0.02, 0.27, 0.075, 0.07, 0.07)
        for q in (-1, 1):
            ball(q * 0.06, -0.01, 0.335, 0.028, 0.015, 0.028)
            ball(q * 0.1, -0.05, 0.15, 0.03, 0.07, 0.03)
            ball(q * 0.06, -0.12, 0.035, 0.035, 0.09, 0.035)
            cyl((q * 0.027, -0.087, 0.285), 0.007, 0.008, DARK, 'y', 8, 0)
        ball(0, -0.085, 0.255, 0.025, 0.02, 0.018)


def bunk(x, y, turn=0, wood=PALE, quilts=('#c8452f', '#3a62b0')):
    """Two beds over each other, 0.95 wide and 2.0 long, the ladder at the foot on -x."""
    with at(x, y, 0, turn):
        for a in (-1, 1):
            for b in (-1, 1):
                box((a * 0.475, b * 1.0, 0.85), (0.07, 0.07, 1.7), wood, 0.008)
        for j, z in enumerate((0.34, 1.24)):
            for a in (-1, 1):
                box((a * 0.475, 0, z), (0.035, 1.95, 0.15), wood, 0.005)
            for b in (-1, 1):
                box((0, b * 1.0, z), (0.92, 0.035, 0.15), wood, 0.005)
                box((0, b * 1.0, z + 0.28), (0.92, 0.025, 0.12), wood, 0.005)
            box((0, 0, z + 0.06), (0.9, 1.92, 0.16), 'cloth:#efeae0', 0.05)
            cover(-0.44, 0.44, -0.93, 0.5, z + 0.15, 0.07, f'cloth:{quilts[j]}', 4 + j)
            pillow((0, 0.72, z + 0.19), (0.62, 0.4, 0.15), 'cloth:#efeae0', rot=(8, 0, 4))
        box((0.475, 0, 1.52), (0.03, 1.95, 0.1), wood, 0.005)
        box((-0.475, 0.35, 1.52), (0.03, 1.25, 0.1), wood, 0.005)
        for v in (-0.88, -0.5):
            box((-0.53, v, 0.8), (0.035, 0.05, 1.6), wood, 0.005)
        for k in range(5):
            box((-0.53, -0.69, 0.25 + 0.27 * k), (0.03, 0.36, 0.045), wood, 0.004)
        solid((0, 0, 0.85), (1.0, 2.05, 1.7))


def desk_home(x, y, turn=0, wide=1.3, wood=PALE, legs=IRON, picture='desktop', lit=True):
    """A writing table with a computer; whoever works there sits on the -y side."""
    with at(x, y, 0, turn):
        box((0, 0, 0.735), (wide, 0.6, 0.03), wood, 0.006)
        for s in (-1, 1):
            tube([(s * (wide / 2 - 0.06), -0.24, 0.72), (s * (wide / 2 - 0.06), -0.24, 0.015), (s * (wide / 2 - 0.06), 0.24, 0.015), (s * (wide / 2 - 0.06), 0.24, 0.72)], 0.014, legs, 8)
        box((wide / 2 - 0.3, 0.02, 0.63), (0.4, 0.5, 0.16), wood, 0.005)
        box((wide / 2 - 0.3, -0.24, 0.63), (0.38, 0.02, 0.13), wood, 0.004)
        cyl((wide / 2 - 0.3, -0.26, 0.63), 0.012, 0.025, BRASS, 'y', 10)
        laptop(-0.12, 0.02, 0.75, 4, picture)
        pens(0.32, 0.18, 0.75)
        if lit:
            table_lamp(-wide / 2 + 0.17, 0.14, 0.75, IRON, power=12)
        solid((0, 0, 0.375), (wide, 0.6, 0.75))


# --- For those with money -----------------------------------------------------------------------------------------------------------------

def pool_table(x, y, turn=0):
    """Seven feet of green cloth, a game left halfway, and two cues."""
    wide, deep, z = 2.2, 1.2, 0.8
    with at(x, y, 0, turn):
        for a in (-1, 1):
            for b in (-1, 1):
                lathe([(0.04, 0), (0.055, 0.1), (0.05, 0.3), (0.08, 0.6)], WALNUT_, 16, (a * (wide / 2 - 0.16), b * (deep / 2 - 0.16), 0))
        box((0, 0, 0.67), (wide - 0.06, deep - 0.06, 0.2), WALNUT_, 0.02)
        box((0, 0, z - 0.03), (wide - 0.16, deep - 0.16, 0.02), 'cloth:#1f6b4a', 0)
        for s in (-1, 1):
            box((0, s * (deep / 2 - 0.05), z), (wide, 0.1, 0.06), WALNUT_, 0.012)
            box((s * (wide / 2 - 0.05), 0, z), (0.1, deep - 0.2, 0.06), WALNUT_, 0.012)
            for t in (-1, 1):
                box((t * wide / 4, s * (deep / 2 - 0.12), z - 0.005), (wide / 2 - 0.22, 0.05, 0.04), 'cloth:#1a5c3f', 0.01)
            box((s * (wide / 2 - 0.12), 0, z - 0.005), (0.05, deep - 0.38, 0.04), 'cloth:#1a5c3f', 0.01)
            for t in (-1, 0, 1):                             # pockets
                cyl((t * (wide / 2 - 0.1), s * (deep / 2 - (0.09 if t else 0.075)), z + 0.026), 0.055, 0.012, BLACK, seg=18)
        r = random.Random(8)
        for k, c in enumerate(('#f4efe2', '#e8b923', '#1f3f9a', '#c0281f', '#4a2a6a', '#e07a1f', '#1f6a3a', '#1a1a1c')):
            ball = [(0.0286 * math.cos(q), 0.0286 * math.sin(q)) for q in np.linspace(-math.pi / 2, math.pi / 2, 9)]
            lathe(ball, f'gloss:{c}:1', 14, (r.uniform(-0.8, 0.8), r.uniform(-0.36, 0.36), z - 0.02 + 0.0286))
        tube([(-0.95, -0.2, z + 0.045), (0.45, -0.52, z + 0.045)], 0.009, 'wood:#c99a5a', 8)
        solid((0, 0, 0.415), (wide, deep, 0.83))


def fireplace(x, y, turn=0, wide=2.2, high=3.2, stone='terrazzo:#4a4e50'):
    """A chimney breast with a long fire behind glass."""
    with at(x, y, 0, turn):
        fire, lo, hi, front = wide - 0.6, 0.45, 0.95, -0.25
        for (u, z), (w, h) in (((0, lo / 2), (wide, lo)), ((0, (hi + high) / 2), (wide, high - hi)),
                               ((-(wide + fire) / 4, (lo + hi) / 2), ((wide - fire) / 2, hi - lo)), (((wide + fire) / 4, (lo + hi) / 2), ((wide - fire) / 2, hi - lo))):
            box((u, 0, z), (w, 0.5, h), stone, 0.002)
        box((0, 0.22, (lo + hi) / 2), (fire, 0.02, hi - lo), DARK, 0)
        box((0, 0, lo + 0.01), (fire, 0.46, 0.02), DARK, 0)
        r = random.Random(4)
        for k in range(46):
            cyl((r.uniform(-fire / 2 + 0.05, fire / 2 - 0.05), r.uniform(-0.14, 0.14), lo + 0.035), r.uniform(0.02, 0.035), 0.03, 'gloss:#d8d4c8:1', seg=8, bevel=0.008)
        for k in range(26):                                  # flames
            u, h, c = -fire / 2 + 0.08 + (fire - 0.16) * k / 25, r.uniform(0.09, 0.27), ('glow:#ffb03a', 'glow:#ff7a2a', 'glow:#ffd87a')[k % 3]
            v = r.uniform(-0.05, 0.06)
            lathe([(0.004, 0.0), (0.022, h * 0.25), (0.016, h * 0.55), (0, h)], c, 7, (u, v, lo + 0.04))
        box((0, front + 0.006, (lo + hi) / 2), (fire, 0.006, hi - lo), 'glass:#dfe8ea:.08', 0)
        box((0, -0.32, lo - 0.05), (wide + 0.02, 0.2, 0.06), 'terrazzo:#d8d4c8', 0.006)
        light((0, -0.3, 0.75), 40, (fire, 0.2), '#ff9a4a')
        solid((0, 0, high / 2), (wide, 0.5, high))


def island(x, y, turn=0, wide=2.8, deep=1.0, colour='#23282c', top='terrazzo:#efece4'):
    """A kitchen island; people cook at +y and sit at -y."""
    with at(x, y, 0, turn):
        box((0, 0.14, 0.46), (wide - 0.06, deep - 0.34, 0.84), f'smooth:{colour}:1', 0.004)
        for s in (-1, 1):
            box((s * (wide / 2 - 0.025), 0, 0.46), (0.05, deep, 0.92), top, 0.004)
        box((0, 0, 0.935), (wide, deep, 0.05), top, 0.005)
        n = round(wide / 0.55)
        for k in range(n):
            box((-wide / 2 + 0.05 + (wide - 0.1) * (k + 0.5) / n, 0.475, 0.48), ((wide - 0.1) / n - 0.012, 0.016, 0.8), f'smooth:{colour}:1', 0.004)
        solid((0, 0.05, 0.48), (wide, deep - 0.1, 0.96))


def tall_units(x, y, turn=0, wide=2.4, high=2.35, colour='#23282c', oven=True):
    """Cupboards to the top, with an oven at eye height in the second."""
    with at(x, y, 0, turn):
        n = round(wide / 0.6)
        box((0, 0.01, high / 2), (wide, 0.58, high), f'smooth:{colour}:1', 0.003, col=True)
        for k in range(n):
            u = -wide / 2 + wide * (k + 0.5) / n
            if oven and k == 1:
                box((u, -0.29, 0.42), (wide / n - 0.01, 0.02, 0.74), f'smooth:{colour}:1', 0.004)
                for z in (1.05, 1.55):
                    box((u, -0.295, z), (wide / n - 0.02, 0.03, 0.46), BLACK, 0.006)
                    box((u, -0.33, z + 0.16), (0.44, 0.02, 0.02), CHROME, 0.005)
                    box((u, -0.312, z + 0.2), (0.1, 0.004, 0.025), 'glow:#bfe4ff', 0)
                box((u, -0.29, 2.07), (wide / n - 0.01, 0.02, 0.52), f'smooth:{colour}:1', 0.004)
            else:
                box((u, -0.29, high / 2 + 0.03), (wide / n - 0.01, 0.02, high - 0.1), f'smooth:{colour}:1', 0.004)
                box((u + (1 if k % 2 else -1) * (wide / n / 2 - 0.04), -0.31, 1.15), (0.014, 0.022, 0.9), BRASS, 0.004)


def safe(x, y, turn=0, s=1.0):
    with at(x, y, 0, turn):
        box((0, 0, 0.36), (0.55, 0.5, 0.72), 'steel:#3b4046:1', 0.012, col=True)
        box((0, -0.255, 0.36), (0.47, 0.02, 0.64), 'steel:#4a5157:1', 0.008)
        cyl((0.1, -0.275, 0.42), 0.055, 0.03, CHROME, 'y', 28)
        for k in range(12):
            a = math.tau * k / 12
            box((0.1 + 0.045 * math.cos(a), -0.292, 0.42 + 0.045 * math.sin(a)), (0.004, 0.003, 0.004), DARK, 0)
        cyl((-0.1, -0.275, 0.42), 0.02, 0.05, BRASS, 'y', 16)
        for k in range(3):
            a = math.tau * k / 3 + 0.5
            tube([(-0.1, -0.295, 0.42), (-0.1 + 0.085 * math.cos(a), -0.295, 0.42 + 0.085 * math.sin(a))], 0.008, BRASS, 8)


def statue(x, y, z=0.0, high=1.05, colour='gloss:#efece4:1'):
    """Something bent and expensive on a block."""
    with at(x, y, z):
        box((0, 0, high / 2), (0.36, 0.36, high), 'smooth:#f4f2ec:1', 0.004, col=True)
        pts = [(0.13 * math.sin(t), 0.05 * math.sin(2 * t), high + 0.09 + 0.22 * (1 - math.cos(t))) for t in np.linspace(0, math.tau, 26)]
        tube(pts, 0.035, colour, 12)
        lathe([(0, 0), (0.08, 0), (0.08, 0.02), (0.03, 0.05)], BRASS, 20, (0, 0, high))


def spots(high, name, xs, ys, power=36, colour='#ffe8c8', lamps=()):
    """Small lamps sunk into the ceiling."""
    for x in xs:
        for y in ys:
            lathe([(0.06, 0), (0.045, 0.0), (0.04, 0.012), (0, 0.012)][::-1], 'smooth:#f4f2ec:1', 18, (x, y, high - 0.012))
            lathe([(0.038, -0.001), (0, -0.001)][::-1], GLOW, 16, (x, y, high - 0.004))
            light((x, y, high - 0.03), power, (0.14, 0.14), colour)
    for k, (x, y) in enumerate(lamps):
        lamp(f'{name}_{k}', (x, y, high - 0.3), colour, 9, 0.5, 0)


def bottle(x, y, z, colour='#1f3a2a', turn=None):
    lathe([(0, 0), (0.036, 0), (0.038, 0.01), (0.038, 0.18), (0.014, 0.23), (0.013, 0.3), (0, 0.3)], f'gloss:{colour}:1', 14, (x, y, z), *(('y', (0, 0, turn)) if turn is not None else ()))


def wine_rack(x, y, turn=0, wide=1.2, high=2.2):
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * wide / 2, 0, high / 2), (0.03, 0.32, high), DARKY, 0.004)
        box((0, 0.15, high / 2), (wide, 0.015, high), DARKY, 0)
        r = random.Random(6)
        rows, n = 9, int(wide / 0.13)
        for j in range(rows + 1):
            z = 0.06 + (high - 0.08) * j / rows
            box((0, 0, z), (wide - 0.02, 0.3, 0.018), DARKY, 0.003)
            if j < rows:
                for k in range(n):
                    if r.random() < 0.72:
                        u = -wide / 2 + 0.09 + (wide - 0.18) * k / (n - 1)
                        lathe([(0, -0.14), (0.036, -0.14), (0.038, 0.03), (0.014, 0.08), (0.014, 0.15), (0, 0.15)], f'gloss:{r.choice(("#1f3a2a", "#2a1a1c", "#3a4a2a"))}:1', 12, (u, 0, z + 0.048), 'y', (0, 0, 180))
        solid((0, 0, high / 2), (wide, 0.32, high))
