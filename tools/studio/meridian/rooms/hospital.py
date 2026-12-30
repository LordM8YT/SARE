"""The inside of the hospital, in the building's own metres (see places_civic.hospital), its floor at z = 0."""
from roomparts import *

H = 3.47
FAR = ('front_desk', 'desk_wall')   # still drawn when seen from across the street
HIDDEN = ('scrub', 'theatre', 'lab')   # no window shows these from outside
IN = 0.08                            # half an inside wall
CREAMY, TEAL, CORAL, SEA = 'plaster:#f3efe4', '#0c5a60', '#e0704c', '#1f8f93'
PAINT = [(1.05, 'plaster:#86b9b4'), (H, CREAMY)]
WARM = [(1.05, 'plaster:#d9b99a'), (H, CREAMY)]
BLUE = [(1.05, 'plaster:#8fb2c9'), (H, CREAMY)]
TILED = [(2.2, 'tile:#a9d0ca'), (H, 'plaster:#e6eeea')]
STONE, VINYL = 'terrazzo:#ddd8cc', 'terrazzo:#c9d3d0'
MAPLE, SHELL, RUBBER = 'wood:#d8ad78', 'smooth:#eef0ec:1', 'smooth:#2b3034:1'
CLOTHS = ('cloth:#8fc0bd', 'cloth:#a9c4dc', 'cloth:#e3b79a', 'cloth:#c7d6b4')
f = 0.13                             # the shell counts its heights from below the floor

FRONT = [(-26.5, 2.4, 0.7, 3.0, 0.45), (-23.0, 2.4, 0.7, 3.0, 0.3), (-16.0, 2.4, 0.7, 3.0, 0.95), (-6.25, 5.5, 0.4, 3.2, 0), (4.25, 8.5, 0.4, 3.2, 0),
         *[(12.5 + 4 * k, 2.4, 0.5, 3.2, 0.25) for k in range(5)]]
RIGHT = [(-21.17, 2.4, 0.7, 3.0, 0.2), (-17.5, 2.4, 0.7, 3.0, 0.2), (-13.83, 2.4, 0.7, 3.0, 0.6), (-5.6, 1.8, 1.0, 2.9, 0.4), (-0.1, 1.8, 1.0, 2.9, 0.3), (4.6, 1.8, 1.0, 2.9, 0.3)]
BACK = [*[(-5.94 - 3.875 * k, 1.8, 1.0, 2.9, (0.55, 0.4, 0.7, 0.3, 0.45, 0.3, 0.6, 0.35)[k]) for k in range(8)], (16, 1.8, 2.3, 3.0, 0), (20, 1.8, 2.3, 3.0, 0), (24, 1.8, 1.0, 2.9, 0.3), (28, 1.8, 1.0, 2.9, 0.4)]
LEFT = [(-10, 1.8, 1.0, 2.9, 0.2), (-15.5, 1.8, 1.0, 2.9, 0.5), (-20.5, 1.8, 1.0, 2.9, 0.5)]


def windows():
    for axis, at_, look, some in (('y', -23.7, 1, FRONT), ('x', 31.7, -1, RIGHT), ('y', 7.7, -1, BACK), ('x', -35.7, 1, LEFT)):
        for c, w, lo, hi, blind in some:
            opening(axis, at_, c - w / 2, c + w / 2, lo - f, hi - f)
            with into('frames'):
                window_in(axis, at_, c - w / 2, c + w / 2, lo - f, hi - f, look, blind=blind, frame=MAPLE)


def pane(axis, at_, a, b, z0, z1, mat=MAPLE):
    """A window in an inside wall."""
    opening(axis, at_, a, b, z0, z1)
    with into('frames'), at(*((at_, 0, 0, 90) if axis == 'x' else (0, at_, 0, 0))):
        n = max(1, round((b - a) / 1.3))
        for k in range(n + 1):
            box((a + (b - a) * k / n, 0, (z0 + z1) / 2), (0.05 if 0 < k < n else 0.09, 0.2, z1 - z0 + 0.09), mat, 0.005)
        for z in (z0, z1):
            box(((a + b) / 2, 0, z), (b - a + 0.09, 0.2 + 0.05 * (z == z0), 0.06), mat, 0.005)
        box(((a + b) / 2, 0, (z0 + z1) / 2), (b - a, 0.012, z1 - z0), 'glass:#b8cdd2:.14', 0)
        solid(((a + b) / 2, 0, (z0 + z1) / 2), (b - a, 0.12, z1 - z0))


def doorways():
    leaf_glass('wing_glass', 1.2, mat='steel:#0c5a60:1')
    leaf_wood('wing_ward', 0.9, mat='wood:#d8ad78')
    leaf_wood('wing_wood', 1.1, mat='wood:#d8ad78')
    leaf_steel('wing_steel', 1.1, colour='#c9d2d2')
    two = dict(model='wing_ward', double=True, mat=MAPLE, prompt='Open / close the doors')
    doorway('front', 'y', -23.85, -1.7, 2.4, 'wing_glass', 88, True, 0.3, 'steel:#0c5a60:1', floor='terrazzo:#4f6f70', prompt='Open / close the doors')
    doorway('ambulance', 'y', -23.85, -31.3, 2.4, 'wing_glass', 88, True, 0.3, 'steel:#0c5a60:1', floor='terrazzo:#4f6f70', prompt='Open / close the doors')
    doorway('lob_er', 'x', -12, -17.5, 1.8, swing=-88, **two)
    doorway('er_cor', 'y', -11.4, -30.7, 1.8, swing=-88, **two)
    doorway('ward', 'y', -8.6, -27.7, 1.8, swing=88, **two)
    doorway('icu', 'y', -8.6, -9.7, 1.8, swing=88, **two)
    doorway('surgery', 'y', -8.6, 4.3, 1.8, swing=88, **two)
    doorway('theatre', 'y', -4.4, 1.5, 1.8, swing=88, **two)
    doorway('lab', 'y', -4.4, 10, 1.1, 'wing_wood', 92, mat=MAPLE)
    doorway('staff', 'y', -8.6, 22.3, 1.1, 'wing_wood', 92, mat=MAPLE)
    doorway('doctor', 'x', 25.4, -3.6, 1.1, 'wing_wood', -92, mat=MAPLE)
    doorway('rays', 'y', -19.4, -13.6, 1.1, 'wing_steel', -92, mat='steel:#9fadb0:1')
    doorway('pharmacy', 'x', 24, -12.7, 1.1, 'wing_wood', -92, mat=MAPLE)
    for x in (-8.7, 6.8, 22.3):
        doorway('', 'y', -11.4, x, 1.8, None, mat=MAPLE, floor=STONE)
    opening('x', 10, -20.7, -14.7, 0, 2.8)
    with into('frames'):
        casing('x', 10, -20.7, -14.7, 2.8, 0.16, MAPLE, floor=STONE)
    opening('y', -16.4, 25.2, 31.0, 1.02, 2.5)                      # the counter of the pharmacy
    pane('y', -19.4, -18.4, -16.0, 1.0, 2.2, 'steel:#9fadb0:1')
    pane('y', -8.6, -18.9, -16.1, 1.0, 2.3)
    pane('y', -8.6, -14.2, -11.6, 1.0, 2.3)
    pane('y', -4.4, 3.9, 6.5, 1.35, 2.3)


# --- Things only a hospital has ---------------------------------------------------------------------------------------------

def castors(w, d, r=0.045):
    for s in (-1, 1):
        for t in (-1, 1):
            cyl((s * w, t * d, r), r, 0.03, RUBBER, 'x', 12, 0.004)
            tube([(s * w, t * d, r * 1.9), (s * w, t * d, r * 3)], 0.012, STEEL, 6)


def bed(x, y, turn=0, seed=0, used=True, up=22, number=None):
    """A hospital bed, its head towards +y."""
    r = random.Random(seed)
    cloth = CLOTHS[seed % 4]
    with at(x, y, 0, turn):
        for s in (-1, 1):
            for t in (-1, 1):
                cyl((s * 0.36, t * 0.86, 0.07), 0.07, 0.045, RUBBER, 'x', 14, 0.006)
                box((s * 0.36, t * 0.86, 0.17), (0.05, 0.07, 0.1), STEEL, 0.008)
        box((0, 0, 0.24), (0.74, 1.86, 0.06), 'smooth:#c4cccc:1', 0.012)
        for t in (-0.5, 0.5):
            box((0, t, 0.35), (0.3, 0.2, 0.18), 'smooth:#dfe4e2:1', 0.012)
        box((0, 0, 0.46), (0.88, 2.02, 0.05), 'smooth:#c4cccc:1', 0.012)
        box((0, -0.36, 0.56), (0.86, 1.28, 0.14), 'cloth:#eef1ee', 0.04)
        a = math.radians(up)
        with at(m=Matrix.Translation((0, 0.28, 0.49)) @ Matrix.Rotation(a, 4, 'X')):
            box((0, 0.36, 0.07), (0.86, 0.74, 0.14), 'cloth:#eef1ee', 0.04)
            box((r.uniform(-0.03, 0.03), 0.46, 0.18), (0.62, 0.4, 0.12), 'cloth:#fafaf6', 0.05, rot=(4, 0, r.uniform(-5, 5)))
        if used:
            box((0, -0.45, 0.645), (0.93, 1.06, 0.035), cloth, 0.016)
            for s in (-1, 1):
                box((s * 0.455, -0.45, 0.55), (0.025, 1.04, 0.2), cloth, 0.01)
            box((0, 0.05, 0.665), (0.94, 0.2, 0.035), 'cloth:#fafaf6', 0.016)
            box((0.02, -0.8, 0.675), (0.7, 0.3, 0.05), CLOTHS[(seed + 2) % 4], 0.02)
        for t, z, high in ((1.04, 0.78, 0.56), (-1.04, 0.68, 0.42)):
            box((0, t, z), (0.9, 0.04, high), SHELL, 0.018)
            box((0, t - 0.022 if t < 0 else t - 0.022, z), (0.7, 0.008, high - 0.16), MAPLE, 0.003)
        for s in (-1, 1):                           # rails
            for y0, y1 in ((0.12, 0.78), (-0.72, -0.02)):
                tube([(s * 0.48, y0, 0.5), (s * 0.48, y0, 0.84), (s * 0.48, y1, 0.84), (s * 0.48, y1, 0.5)], 0.014, SHELL, 8)
                box((s * 0.48, (y0 + y1) / 2, 0.69), (0.014, y1 - y0, 0.1), SHELL, 0.005)
        with at(0.2, -1.065, 0.72):
            box((0, -0.004, 0), (0.2, 0.012, 0.28), 'smooth:#4c6a70:1', 0.003)
            pic('note0', (0, -0.012, -0.01), 0.17)
        if number:
            with at(-0.24, -1.065, 0.74):
                pic(f'bed{number}', (0, -0.002, 0), 0.13)
        solid((0, 0, 0.45), (0.98, 2.1, 0.9))


def headwall(x, y, face, lamp_on=True):
    """The panel over a bed: sockets, gas and a reading lamp."""
    with at(x, y, 0, FACE[face]):
        box((0, -0.035, 1.45), (1.7, 0.07, 0.24), SHELL, 0.012)
        box((0, -0.072, 1.45), (1.66, 0.006, 0.05), MAPLE, 0.002)
        for k, c in enumerate(('#e8e6da', '#2c62b8', '#e0b526', '#2b3034')):
            cyl((0.38 + k * 0.1, -0.08, 1.51), 0.022, 0.03, f'gloss:{c}:1', 'y', 8, 0)
        for k in range(4):
            box((-0.72 + k * 0.1, -0.073, 1.51), (0.075, 0.008, 0.075), 'smooth:#ffffff:1', 0.003)
        box((0, -0.06, 1.585), (1.5, 0.07, 0.02), GLOW if lamp_on else WHITE_, 0)
        if lamp_on:
            light((0, -0.14, 1.72), 7, (1.4, 0.05))


def drip(x, y, bags=2, turn=0):
    with at(x, y, 0, turn):
        for k in range(5):
            t = math.radians(72 * k)
            tube([(0, 0, 0.12), (0.26 * math.cos(t), 0.26 * math.sin(t), 0.075)], 0.012, STEEL, 6)
            cyl((0.26 * math.cos(t), 0.26 * math.sin(t), 0.035), 0.033, 0.02, RUBBER, 'x', 10, 0)
        cyl((0, 0, 1.05), 0.011, 1.9, STEEL, seg=8)
        box((0, 0, 1.98), (0.34, 0.012, 0.012), STEEL, 0.003)
        for k in range(bags):
            u = (-0.13, 0.13)[k]
            box((u, 0, 1.8), (0.1, 0.03, 0.2), 'glass:#e9f2f2:.55', 0.012)
            box((u, -0.017, 1.8), (0.07, 0.002, 0.09), 'smooth:#ffffff:1', 0)
            box((u, 0, 1.94), (0.02, 0.008, 0.08), STEEL, 0)
            tube([(u, 0, 1.7), (u * 0.8, -0.02, 1.4), (u * 0.3, -0.06, 1.22)], 0.003, 'smooth:#eef4f4:1', 4)
        box((0, -0.06, 1.13), (0.13, 0.12, 0.2), SHELL, 0.012)
        box((0, -0.122, 1.17), (0.09, 0.004, 0.05), 'glow:#5fc8e0', 0)
        solid((0, 0, 0.6), (0.2, 0.2, 1.2))


def monitor(x, y, turn=0, which=0, stand=True):
    """Heart rate and oxygen on a wheeled stand."""
    with at(x, y, 0, turn):
        if stand:
            for k in range(5):
                t = math.radians(72 * k + 18)
                tube([(0, 0, 0.1), (0.24 * math.cos(t), 0.24 * math.sin(t), 0.07)], 0.013, SHELL, 6)
                cyl((0.24 * math.cos(t), 0.24 * math.sin(t), 0.033), 0.033, 0.02, RUBBER, 'x', 10, 0)
            cyl((0, 0, 0.68), 0.018, 1.2, STEEL, seg=8)
            box((0, -0.06, 0.92), (0.3, 0.2, 0.12), 'steel:#c9d2d2:1', 0.008)
            solid((0, 0, 0.7), (0.3, 0.3, 1.4))
        with at(m=Matrix.Translation((0, 0, 1.42)) @ Matrix.Rotation(math.radians(-6), 4, 'X')):
            box((0, 0.03, 0), (0.44, 0.1, 0.33), SHELL, 0.018)
            pic(f'vitals{which}', (0, -0.0225, 0.012), 0.385, 0.265, glow=1)


def bedside(x, y, turn=0, seed=0):
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, 0, 0.44), (0.46, 0.44, 0.7), SHELL, 0.012, col=True)
        for k in range(3):
            box((0, -0.226, 0.25 + k * 0.2), (0.42, 0.014, 0.18), MAPLE, 0.004)
            box((0, -0.24, 0.29 + k * 0.2), (0.14, 0.016, 0.014), STEEL, 0.003)
        box((0, 0, 0.8), (0.5, 0.48, 0.025), MAPLE, 0.006)
        castors(0.18, 0.16, 0.035)
        lathe([(0, 0), (0.032, 0), (0.037, 0.11), (0.033, 0.11), (0.028, 0.01), (0, 0.01)], 'glass:#cfe6ec:.5', 12, (0.12, 0.05, 0.8125))
        if seed % 2:                                # flowers
            lathe([(0, 0), (0.04, 0), (0.055, 0.08), (0.035, 0.15), (0.045, 0.18), (0.04, 0.18), (0.03, 0.15), (0, 0.02)], f'gloss:{SEA}:1', 14, (-0.12, 0.08, 0.8125))
            for k in range(8):
                a, q = k * 2.4, 0.03 + 0.012 * k
                p = (-0.12 + q * math.cos(a), 0.08 + q * math.sin(a), 1.12 + r.uniform(-0.04, 0.06))
                tube([(-0.12, 0.08, 0.96), p], 0.003, 'smooth:#5f8a4c:1', 4)
                lathe([(0, -0.02), (0.03, 0.0), (0.026, 0.02), (0, 0.012)], ('gloss:#e0704c:1', 'gloss:#f2c14e:1', 'gloss:#d94f7a:1')[k % 3], 8, p)
        else:
            folders(-0.1, 0.02, 0.8125, 2, 12, seed)


def overbed(x, y, turn=0):
    """The table that reaches in over a bed, with lunch on it."""
    with at(x, y, 0, turn):
        box((0, 0, 0.055), (0.7, 0.05, 0.04), STEEL, 0.008)
        for t in (-0.33, 0.33):
            cyl((t, 0, 0.03), 0.03, 0.03, RUBBER, 'y', 10, 0)
        box((-0.33, 0, 0.5), (0.06, 0.05, 0.86), STEEL, 0.008)
        box((0.04, 0, 0.945), (0.82, 0.4, 0.025), MAPLE, 0.008)
        box((0.05, 0, 0.965), (0.42, 0.3, 0.012), 'smooth:#7fb0ac:1', 0.005)
        lathe([(0, 0.004), (0.07, 0.004), (0.095, 0.018), (0.09, 0.02), (0.065, 0.008), (0, 0.008)], 'gloss:#f7f5ee:1', 20, (0.0, 0, 0.971))
        thing('croissant', 0.0, 0, 0.98, 30, 0.8)
        lathe([(0, 0), (0.03, 0), (0.036, 0.09), (0.032, 0.09), (0.027, 0.01), (0, 0.01)], 'gloss:#f2902e:1', 12, (0.18, 0.06, 0.971))


def curtain(x0, y0, x1, y1, seed=0, shut=0.6, end=0):
    """A curtain on a rail from the ceiling. shut: how much of the rail it covers, counted from the first end."""
    L = math.hypot(x1 - x0, y1 - y0)
    colour = CLOTHS[seed % 4]
    with at(x0, y0, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))):
        box((L / 2, 0, 2.5), (L, 0.03, 0.025), WHITE_, 0.004)
        for k in range(max(2, round(L / 1.2) + 1)):
            cyl((0.05 + (L - 0.1) * k / max(1, round(L / 1.2)), 0, (2.5 + H) / 2), 0.008, H - 2.5, WHITE_, seg=6, bevel=0)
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


def wheelchair(x, y, turn=0):
    with at(x, y, 0, turn):
        for s in (-1, 1):
            tube([(s * 0.3, 0.12 + 0.3 * math.cos(t), 0.31 + 0.3 * math.sin(t)) for t in np.linspace(0, math.tau, 25)], 0.014, RUBBER, 6)
            tube([(s * 0.335, 0.12 + 0.26 * math.cos(t), 0.31 + 0.26 * math.sin(t)) for t in np.linspace(0, math.tau, 21)], 0.007, STEEL, 5)
            for k in range(6):
                t = k * math.pi / 6
                tube([(s * 0.3, 0.12 - 0.29 * math.cos(t), 0.31 - 0.29 * math.sin(t)), (s * 0.3, 0.12 + 0.29 * math.cos(t), 0.31 + 0.29 * math.sin(t))], 0.0025, STEEL, 4)
            cyl((s * 0.24, -0.34, 0.08), 0.08, 0.03, RUBBER, 'x', 14, 0.005)
            tube([(s * 0.24, -0.34, 0.14), (s * 0.24, -0.3, 0.45), (s * 0.24, 0.24, 0.47), (s * 0.24, 0.3, 0.94), (s * 0.24, 0.42, 0.95)], 0.012, STEEL, 7)
            tube([(s * 0.24, -0.28, 0.46), (s * 0.24, -0.24, 0.68), (s * 0.24, 0.27, 0.7)], 0.011, STEEL, 6)
            box((s * 0.24, -0.02, 0.715), (0.05, 0.32, 0.03), RUBBER, 0.01)
            box((s * 0.14, -0.5, 0.12), (0.16, 0.16, 0.015), RUBBER, 0.004, rot=(-14, 0, 0))
            tube([(s * 0.24, -0.3, 0.45), (s * 0.2, -0.46, 0.13)], 0.011, STEEL, 6)
        box((0, -0.02, 0.48), (0.46, 0.46, 0.045), 'cloth:#1f5f66', 0.014)
        box((0, 0.27, 0.74), (0.46, 0.035, 0.4), 'cloth:#1f5f66', 0.014, rot=(-7, 0, 0))
        solid((0, 0, 0.45), (0.64, 0.9, 0.9))


def gurney(x, y, turn=0, seed=1):
    """A stretcher on wheels."""
    with at(x, y, 0, turn):
        for s in (-1, 1):
            for t in (-1, 1):
                cyl((s * 0.26, t * 0.75, 0.08), 0.08, 0.035, RUBBER, 'x', 14, 0.005)
            tube([(s * 0.26, -0.75, 0.16), (s * 0.24, 0.6, 0.72)], 0.016, STEEL, 7)
            tube([(s * 0.26, 0.75, 0.16), (s * 0.24, -0.6, 0.72)], 0.016, STEEL, 7)
            tube([(s * 0.33, -0.55, 0.8), (s * 0.33, -0.5, 0.98), (s * 0.33, 0.5, 0.98), (s * 0.33, 0.55, 0.8)], 0.012, STEEL, 7)
        box((0, 0, 0.75), (0.62, 1.94, 0.04), STEEL, 0.01)
        box((0, -0.3, 0.83), (0.6, 1.3, 0.11), 'cloth:#2c4f7a', 0.035)
        box((0, 0.63, 0.92), (0.6, 0.62, 0.11), 'cloth:#2c4f7a', 0.035, rot=(20, 0, 0))
        box((0, 0.7, 1.04), (0.42, 0.28, 0.09), 'cloth:#fafaf6', 0.04, rot=(20, 0, 0))
        for t, c in ((-0.55, '#e0b526'), (0.1, '#e0b526')):
            box((0, t, 0.89), (0.62, 0.05, 0.012), f'cloth:{c}', 0.003)
        box((0.02, -0.75, 0.92), (0.5, 0.3, 0.07), CLOTHS[seed % 4], 0.025)
        solid((0, 0, 0.5), (0.7, 2.0, 1.0))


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


def sanitizer(x, y, face):
    with at(x, y, 1.15, FACE[face]):
        box((0, -0.05, 0.1), (0.12, 0.1, 0.24), SHELL, 0.014)
        box((0, -0.101, 0.13), (0.07, 0.004, 0.1), f'smooth:{SEA}:1', 0)
        box((0, -0.07, -0.045), (0.1, 0.12, 0.016), 'smooth:#9fadb0:1', 0.006)


def bottles(x, y, z, count, turn=0, seed=0, step=0.09):
    r = random.Random(seed)
    with at(x, y, z, turn):
        for k in range(count):
            u, h, c = (k - (count - 1) / 2) * step, r.uniform(0.09, 0.17), r.choice(('#8a4b1f', '#e9ede8', '#2c62b8', '#e9ede8', '#1f8f93', '#e0704c'))
            lathe([(0, 0), (0.028, 0), (0.028, h * 0.7), (0.014, h * 0.82), (0.014, h * 0.86), (0.018, h * 0.86), (0.018, h), (0, h)], f'gloss:{c}:1', 10, (u, r.uniform(-0.02, 0.02), 0))
            cyl((u, 0, h * 0.36), 0.0288, h * 0.32, 'paper:#ffffff', seg=10, bevel=0)


def boxes(wide, z, seed, deep=0.3, tall=0.24):
    """A row of medicine on a shelf."""
    r, u = random.Random(seed), -wide / 2 + 0.02
    while True:
        w, h, c = r.uniform(0.05, 0.12), r.uniform(0.07, 0.15), r.choice(('#f4f6f3', '#2f8387', '#e0704c', '#2f7fc0', '#f2c14e', '#f4f6f3', '#8fbf7a', '#d94f7a'))
        n = r.randint(1, 4)
        if u + n * (w + 0.004) > wide / 2 - 0.02:
            return
        for k in range(n):
            for j in range(1 if h > tall / 2 else r.randint(1, 2)):
                p = (u + w / 2 + k * (w + 0.004), 0.02, z + h * (j + 0.5))
                box(p, (w, deep * 0.7, h - 0.002), f'smooth:{c}:1', 0, skip=((1, 1), (2, -1)))
                box((p[0], -deep * 0.35 + 0.0185, p[2]), (w * 0.8, 0.002, h * 0.3), 'smooth:#ffffff:1' if c != '#f4f6f3' else f'smooth:{SEA}:1', 0, skip=((0, -1), (0, 1), (1, 1), (2, -1), (2, 1)))
        u += n * (w + 0.004) + r.choice((0.004, 0.004, 0.06))


def cabinet(x, y, turn=0, wide=1.2, high=2.05, seed=0, rows=5):
    """Shelves of medicine behind glass doors, their back towards +y."""
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * (wide / 2 - 0.012), 0, high / 2), (0.024, 0.4, high), SHELL, 0.004)
        box((0, 0.19, high / 2), (wide, 0.016, high), 'smooth:#dfe6e4:1', 0)
        for z in (0.05, high - 0.02):
            box((0, 0, z), (wide, 0.4, 0.1 if z < 1 else 0.04), SHELL, 0.004)
        for k in range(rows):
            z = 0.12 + k * (high - 0.2) / rows
            if k:
                box((0, 0.01, z - 0.008), (wide - 0.05, 0.36, 0.014), 'glass:#b8cdd2:.45', 0)
            boxes(wide - 0.06, z, seed * 10 + k)
        for s in (-1, 1):
            box((s * wide / 4, -0.205, high / 2 + 0.03), (wide / 2 - 0.01, 0.008, high - 0.12), 'glass:#cfe0e2:.12', 0)
            box((s * 0.04, -0.215, high / 2), (0.014, 0.018, 0.3), STEEL, 0.003)
        solid((0, 0, high / 2), (wide, 0.42, high))


def cart(x, y, turn=0, colour='#c22f28', seed=0):
    """A chest of drawers on wheels."""
    with at(x, y, 0, turn):
        castors(0.26, 0.18, 0.05)
        box((0, 0, 0.53), (0.66, 0.48, 0.74), 'steel:#d5dbd9:1', 0.01)
        for k in range(5):
            box((0, -0.246, 0.24 + k * 0.145), (0.6, 0.014, 0.132), f'smooth:{colour}:1', 0.004)
            box((0, -0.262, 0.275 + k * 0.145), (0.3, 0.018, 0.014), STEEL, 0.003)
        box((0, 0, 0.915), (0.72, 0.54, 0.03), SHELL, 0.01)
        tube([(0.36, -0.2, 0.86), (0.43, -0.2, 0.9), (0.43, 0.2, 0.9), (0.36, 0.2, 0.86)], 0.012, STEEL, 7)
        bottles(-0.12, 0.13, 0.93, 4, 0, seed)
        with at(0.16, -0.05, 0.93, 10):
            box((0, 0, 0.03), (0.24, 0.17, 0.06), 'smooth:#7fb0ac:1', 0.012)
        solid((0, 0, 0.47), (0.76, 0.54, 0.94))


def tray(x, y, turn=0, seed=0, high=0.92, wide=0.9):
    """A steel table with instruments laid out on green cloth."""
    r = random.Random(seed)
    with at(x, y, 0, turn):
        castors(wide / 2 - 0.05, 0.2, 0.04)
        for s in (-1, 1):
            for t in (-1, 1):
                cyl((s * (wide / 2 - 0.05), t * 0.2, high / 2 + 0.05), 0.011, high - 0.12, STEEL, seg=6, bevel=0)
        for z in (0.3, high):
            box((0, 0, z), (wide, 0.48, 0.02), STEEL, 0.005)
        box((0, 0, high + 0.014), (wide - 0.06, 0.44, 0.012), 'cloth:#3f8f7c', 0.004)
        for k in range(int(wide / 0.07) - 2):
            u, L = -wide / 2 + 0.12 + k * 0.07, r.uniform(0.12, 0.2)
            for s in ((-1, 1) if k % 2 else (0,)):
                box((u, 0.06, high + 0.024), (0.006, L, 0.005), STEEL, 0, rot=(0, 0, s * 3))
            if k % 2:
                for s in (-1, 1):
                    lathe([(0.009, 0), (0.014, 0), (0.014, 0.004), (0.009, 0.004), (0.009, 0)], STEEL, 10, (u + s * 0.012, 0.06 - L / 2 - 0.012, high + 0.021))
        lathe([(0, 0.004), (0.05, 0.004), (0.085, 0.05), (0.08, 0.05), (0.045, 0.01), (0, 0.01)], STEEL, 18, (wide / 2 - 0.16, -0.12, high + 0.02))
        solid((0, 0, high / 2), (wide, 0.48, high))


def lightbox(x, y, face, names=('chest', 'hand'), z=1.72, w=0.42):
    """X-rays on a glowing board."""
    with at(x, y, z, FACE[face]):
        W, h = len(names) * (w + 0.04) + 0.04, w / shape(names[0])
        box((0, -0.03, 0), (W + 0.06, 0.06, h + 0.12), 'smooth:#d5dbd9:1', 0.01)
        box((0, -0.0615, 0), (W, 0.003, h + 0.06), 'glow:#e6f1f5', 0)
        for k, n in enumerate(names):
            pic(n, (-W / 2 + 0.04 + w / 2 + k * (w + 0.04), -0.065, 0), w, glow=1)
        light((0, -0.2, 0), 5, (W, h), '#dcebf5')


def big_lamp(x, y, z=2.15, turn=0, r=0.34):
    """An operating lamp on its jointed arm."""
    with at(x, y, 0, turn):
        cyl((-0.9, 0, H - 0.05), 0.13, 0.1, WHITE_, seg=20)
        cyl((-0.9, 0, (H + 2.75) / 2), 0.04, H - 2.75, WHITE_, seg=12)
        tube([(-0.9, 0, 2.78), (-0.1, 0.25, 2.82), (0, 0.25, 2.6), (0, 0.1, z + 0.12)], 0.03, WHITE_, 9)
        with at(m=Matrix.Translation((0, 0, z)) @ Matrix.Rotation(math.radians(-10), 4, 'X')):
            lathe([(0, 0.13), (0.1, 0.13), (r * 0.8, 0.08), (r, 0.02), (r, -0.01), (r * 0.94, -0.015), (0, -0.015)], SHELL, 32)
            for k in range(9):
                a, q = k * math.tau / 8, r * 0.64 if k < 8 else 0
                lathe([(0, -0.018), (r * 0.17, -0.018)], 'glow:#fbfdff', 12, (q * math.cos(a), q * math.sin(a), 0))
            tube([(0, 0, -0.02), (0, 0, -0.14)], 0.014, SHELL, 8)
        light((0, 0, z - 0.1), 34, (0.5, 0.5), '#f6fbff')


def console(x, y, turn=0, which=1):
    """Breathing machine and monitor for the patient who sleeps."""
    with at(x, y, 0, turn):
        castors(0.28, 0.24, 0.06)
        box((0, 0, 0.5), (0.7, 0.6, 0.72), SHELL, 0.02)
        for k in range(3):
            box((0.0, -0.306, 0.28 + k * 0.17), (0.5, 0.014, 0.15), 'smooth:#c7d2d2:1', 0.005)
            box((0.0, -0.32, 0.32 + k * 0.17), (0.2, 0.016, 0.014), STEEL, 0.003)
        box((0, -0.05, 0.88), (0.74, 0.66, 0.035), 'smooth:#c7d2d2:1', 0.01)
        box((0, 0.2, 1.2), (0.62, 0.16, 0.6), SHELL, 0.02)
        for k, c in enumerate(('#e8e6da', '#2c62b8', '#e0b526')):
            cyl((-0.2 + k * 0.2, 0.1, 1.02), 0.045, 0.05, f'gloss:{c}:1', 'y', 16)
            cyl((-0.2 + k * 0.2, 0.115, 1.2), 0.012, 0.16, 'glass:#cfe6ec:.5', seg=8)
        lathe([(0, 0), (0.07, 0), (0.07, 0.03), (0.062, 0.03), (0.062, 0.22), (0.07, 0.22), (0.07, 0.25), (0, 0.25)], 'glass:#bfe0dc:.4', 18, (-0.24, -0.14, 0.9))
        for k in range(5):
            cyl((-0.24, -0.14, 0.96 + k * 0.025), 0.05, 0.018, RUBBER, seg=16)
        for s in (-1, 1):
            tube([(0.18 + s * 0.05, -0.2, 0.95), (0.3 + s * 0.05, -0.45, 1.05), (0.34 + s * 0.04, -0.75, 1.02), (0.25 + s * 0.02, -1.0, 1.0)], 0.014, ('smooth:#8fb8d8:1', 'smooth:#e6ecec:1')[s > 0], 8)
        with at(0, 0.12, 0.26):
            monitor(0, 0, 0, which, False)
        solid((0, 0, 0.8), (0.74, 0.66, 1.6))


def c_arm(x, y, turn=0):
    """An X-ray camera on a bow, wheeled in when it is needed."""
    with at(x, y, 0, turn):
        castors(0.3, 0.42, 0.06)
        box((0, 0, 0.22), (0.62, 1.0, 0.14), SHELL, 0.03)
        box((0, 0.2, 0.75), (0.46, 0.5, 0.96), SHELL, 0.03)
        box((0, 0.2, 1.24), (0.4, 0.42, 0.03), 'smooth:#5f8fa8:1', 0.01)
        box((0, -0.16, 1.12), (0.12, 0.34, 0.12), STEEL, 0.02)
        arc = [(0, -1.02 + 0.74 * math.sin(t), 1.12 + 0.74 * math.cos(t)) for t in np.linspace(math.radians(-8), math.radians(188), 25)]
        tube(arc, 0.05, SHELL, 10)
        cyl((0, -1.05, 1.74), 0.17, 0.24, SHELL, seg=24)
        cyl((0, -1.05, 0.46), 0.1, 0.22, SHELL, seg=20)
        cyl((0, -1.05, 1.615), 0.15, 0.012, 'smooth:#5f8fa8:1', seg=24)
        solid((0, 0.05, 0.62), (0.6, 1.0, 1.24))
        solid((0, -1.0, 1.0), (0.36, 0.5, 2.0))


def table_tennis(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.745), (2.74, 1.525, 0.03), 'smooth:#1f5f8f:1', 0.004)
        for s in (-1, 1):
            box((0, s * 0.75, 0.7615), (2.74, 0.02, 0.002), 'smooth:#ffffff:1', 0)
            box((s * 1.36, 0, 0.7615), (0.02, 1.525, 0.002), 'smooth:#ffffff:1', 0)
            box((s * 0.8, 0, 0.7), (0.05, 1.3, 0.06), IRON, 0.005)
            for t in (-1, 1):
                box((s * 0.8, t * 0.6, 0.35), (0.05, 0.05, 0.7), IRON, 0.005)
            box((0, s * 0.85, 0.83), (0.03, 0.03, 0.17), IRON, 0.004)
            with at(s * 0.95, 0.3 * s, 0.772, 40 * s):                    # bats
                cyl((0, 0, 0), 0.08, 0.014, ('gloss:#c22f28:1', DARK)[s > 0], seg=20)
                box((0, -0.12, 0), (0.028, 0.1, 0.022), MAPLE, 0.006)
        box((0, 0, 0.7615), (2.74, 0.006, 0.002), 'smooth:#ffffff:1', 0)
        box((0, 0, 0.84), (0.006, 1.68, 0.14), 'glass:#e6eef0:.45', 0)
        box((0, 0, 0.912), (0.012, 1.68, 0.014), 'smooth:#ffffff:1', 0)
        lathe([(0.02 * math.sin(t), -0.02 * math.cos(t)) for t in np.linspace(0, math.pi, 7)], 'smooth:#f2902e:1', 10, (0.4, -0.3, 0.782))
        solid((0, 0, 0.4), (2.74, 1.52, 0.78))


def portal(x, y0, y1):
    """A frame across a corridor, where the fire doors are folded into the wall."""
    m = 'smooth:#2f8387:1'
    box((x, (y0 + y1) / 2, (2.62 + H) / 2), (0.24, y1 - y0, H - 2.62), 'plaster:#f3efe4', 0)
    box((x, (y0 + y1) / 2, 2.6), (0.28, y1 - y0, 0.07), m, 0.006)
    for s, y in ((1, y0), (-1, y1)):
        box((x, y + s * 0.09, 1.3), (0.28, 0.18, 2.6), m, 0.01)
        with at(x + 0.62, y + s * 0.035, 0):
            box((0, 0, 1.15), (0.92, 0.05, 2.3), MAPLE, 0.004)
            box((0, s * 0.027, 1.55), (0.3, 0.006, 0.8), 'gloss:#34474c:1', 0)
            box((0, s * 0.04, 1.0), (0.7, 0.03, 0.04), STEEL, 0.006)
        solid((x, y + s * 0.09, 1.3), (0.28, 0.18, 2.6))


def microscope(x, y, z, turn=0):
    with at(x, y, z, turn):
        box((0, 0, 0.02), (0.16, 0.22, 0.04), DARK, 0.01)
        box((0, 0.08, 0.18), (0.05, 0.05, 0.3), SHELL, 0.012)
        box((0, -0.01, 0.13), (0.14, 0.14, 0.014), DARK, 0.003)
        box((0, 0.02, 0.32), (0.06, 0.16, 0.05), SHELL, 0.012)
        cyl((0, -0.03, 0.24), 0.016, 0.12, STEEL, seg=10)
        for s in (-1, 1):
            tube([(s * 0.03, 0.0, 0.34), (s * 0.03, -0.08, 0.42)], 0.014, DARK, 8)
            cyl((s * 0.045, 0.08, 0.1), 0.022, 0.03, DARK, 'x', 12)
        lathe([(0, 0.008), (0.02, 0.008)], GLOW, 10, (0, -0.02, 0.034))


def tubes(x, y, z, turn=0, seed=0):
    """Test tubes in a rack."""
    with at(x, y, z, turn):
        for h in (0.02, 0.07):
            box((0, 0, h), (0.26, 0.08, 0.008), 'smooth:#e0704c:1', 0.002)
        for s in (-1, 1):
            box((s * 0.128, 0, 0.045), (0.006, 0.08, 0.09), 'smooth:#e0704c:1', 0.002)
        for k in range(12):
            u, v = -0.105 + (k % 6) * 0.042, (-0.02, 0.02)[k // 6]
            cyl((u, v, 0.07), 0.008, 0.11, ('glass:#8e2430:.85', 'glass:#e9c66a:.7', 'glass:#cfe6ec:.45')[(k * 5 + seed) % 3], seg=8, bevel=0)
            cyl((u, v, 0.13), 0.0095, 0.018, ('gloss:#c22f28:1', 'gloss:#2c62b8:1', 'gloss:#8a5fc0:1')[(k + seed) % 3], seg=8, bevel=0)


def handrail(axis, at_, a, b, look):
    """Timber rail along a corridor, broken at the doors."""
    s = a
    for h in sorted(q for q in holes(axis, at_, a, b) if q[2] < 0.8) + [(b, b, 0, 0)]:
        e = h[0] - (0.12 if h[0] < b else 0)
        if e - s > 0.6:
            box(((s + e) / 2, at_ + look * 0.075, 0.9), (e - s, 0.045, 0.12), MAPLE, 0.018)
            for k in range(max(2, round((e - s) / 1.6) + 1)):
                u = s + 0.15 + (e - s - 0.3) * k / max(1, round((e - s) / 1.6))
                box((u, at_ + look * 0.03, 0.88), (0.05, 0.06, 0.05), STEEL, 0.006)
            box(((s + e) / 2, at_ + look * 0.012, 0.32), (e - s, 0.024, 0.2), 'smooth:#6fa39f:1', 0.008)
        s = h[1] + 0.12


def seats(x, y, count, turn=0, kind='waiting-chair-teal', both=True):
    """Chairs in a row, back to back."""
    with at(x, y, 0, turn):
        for k in range(count):
            u = (k - (count - 1) / 2) * 0.57
            thing(kind, u, -0.3 if both else 0, 0, 0)
            if both:
                thing(kind, u, 0.3, 0, 180)
        solid((0, 0, 0.4), (count * 0.57 + 0.05, 1.12 if both else 0.55, 0.8))


def planter(x, y, r=1.15):
    """A round seat of timber slats about a green island."""
    cyl((x, y, 0.21), r - 0.12, 0.42, 'smooth:#e6e2d6:1', seg=36)
    lathe([(r - 0.42, 0.42), (r, 0.42), (r, 0.47), (r - 0.42, 0.47), (r - 0.42, 0.42)], MAPLE, 40, (x, y, 0))
    lathe([(r - 0.46, 0.42), (r - 0.42, 0.42), (r - 0.42, 0.62), (r - 0.46, 0.62), (r - 0.46, 0.42)], 'smooth:#0c5a60:1', 40, (x, y, 0))
    cyl((x, y, 0.55), r - 0.46, 0.02, 'cloth:#4a3626', seg=30, bevel=0)
    for k in range(4):
        a = k * 1.9
        thing('plant', x + 0.3 * math.cos(a), y + 0.3 * math.sin(a), 0.42, 80 * k, (1.35, 0.95, 1.05, 0.85)[k])
    for k in range(4):
        with at(x, y, 0, 45 * k / 2):
            solid((0, 0, 0.24), (2 * r * 0.93, 2 * r * 0.4, 0.48))
            with at(turn=90):
                solid((0, 0, 0.24), (2 * r * 0.93, 2 * r * 0.4, 0.48))
    solid((x, y, 1.0), (0.9, 0.9, 2.0))


def line_on_floor(points, colour, w=0.09):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        slab(min(x0, x1) - w / 2, max(x0, x1) + w / 2, min(y0, y1) - w / 2, max(y0, y1) + w / 2, 0.004, f'terrazzo:{colour}', step=0.8, col=False)


def lights(name, xs, ys, turn=0, power=62, lamps=()):
    with into(name + '_lights'):
        for x in xs:
            for y in ys:
                panel(x, y, H, turn, power=power, bevel=0)
        for k, (x, y) in enumerate(lamps):
            lamp(f'{name}_{k}', (x, y, H - 0.3), '#fff2dc', 7, 0.5, 0)


# --- Rooms ------------------------------------------------------------------------------------------------------------------

def lobby():
    x0, x1, y0, y1 = -12 + IN, 10 - IN, -23.7, -11.4 - IN
    room('lobby', x0, y0, x1, y1, H, STONE, WARM, rail=MAPLE)
    lights('lobby', (-9.6, -6.0, 4.0, 7.6), (-22, -18.9, -15.2, -12.6), power=62, lamps=((-7.8, -18), (6, -18)))
    lights('lobby2', (-2.6, 0.6), (-22.2, -19.4), power=62, lamps=((-1, -20.8),))
    with into('lobby_shell'):
        line_on_floor([(-2.0, -23.6), (-2.0, -17.9), (-12, -17.9)], CORAL)
        line_on_floor([(-1.7, -23.6), (-1.7, -17.5), (-8.7, -17.5), (-8.7, -10), (-27.7, -10), (-27.7, -8.6)], '#2f7fc0')
        line_on_floor([(-1.4, -23.6), (-1.4, -17.5), (6.8, -17.5), (6.8, -10), (4.3, -10), (4.3, -8.6)], '#e0a92c')
        slab(-3.6, 0.2, -23.5, -21.6, 0.006, 'carpet:#3f5f62', step=0.8, col=False)
    with into('front_desk'):
        y = -16.05
        for u, v, t, w in ((-1, y, 0, 4.2), (-3.72, y + 0.42, -32, 1.75), (1.72, y + 0.42, 32, 1.75)):
            with at(u, v, 0, t):
                box((0, 0, 0.52), (w, 0.5, 1.04), 'smooth:#e8e4d8:1', 0.01)
                n = round(w / 0.085)
                for k in range(n):
                    box((-w / 2 + (k + 0.5) * w / n, -0.262, 0.56), (0.055, 0.03, 0.9), MAPLE, 0.006)
                box((0, -0.06, 1.075), (w + 0.06, 0.52, 0.05), 'terrazzo:#e6e6e0', 0.012)
                box((0, -0.262, 0.05), (w, 0.03, 0.05), 'glow:#ffe2b0', 0)
                box((0, 0.42, 0.74), (w, 0.6, 0.035), MAPLE, 0.006)
                solid((0, 0.1, 0.55), (w, 0.72, 1.1))
        for k, u in enumerate((-2.2, 0.2)):
            with at(u, y + 0.42, 0.757, 180):
                screen(('records', 'queue')[k], 0, 0.06, 0, 0.54, tilt=-4)
            thing('keyboard', u, y + 0.62, 0.757, 180)
            thing('telephone', u + 0.62, y + 0.45, 0.757, 170)
            thing('office-chair', u + 0.05, y + 1.25, 0, 15 - 30 * k)
            folders(u - 0.6, y + 0.45, 0.757, 4, 5, k)
        with at(-1, y - 0.12, 1.1):
            box((0, 0.02, 0.06), (0.95, 0.03, 0.2), f'smooth:{TEAL}:1', 0.005, rot=(-12, 0, 0))
            with at(m=Matrix.Rotation(math.radians(-12), 4, 'X')):
                pic('s_reception', (0, 0.0035, 0.064), 0.82)
        with at(0.55, y - 0.1, 1.1):
            lathe([(0, 0), (0.05, 0), (0.05, 0.012), (0.042, 0.03), (0.02, 0.045), (0.006, 0.05), (0.006, 0.062), (0, 0.062)], BRASS, 16)
        with at(-2.5, y - 0.1, 1.1, 6):
            pic('note1', (0, 0, 0.003), 0.21, face='up')
    with into('desk_wall'):
        a, b, y = -4.9, 2.9, -13.15
        box(((a + b) / 2, y, 1.6), (b - a, 0.2, 3.2), f'smooth:{TEAL}:1', 0.008, col=True)
        n = 66
        for s in (-1, 1):
            for k in range(n):
                box((a + (k + 0.5) * (b - a) / n, y + s * 0.12, 1.62), (0.07, 0.042, 3.1), MAPLE, 0.007)
        for s in (-1, 1):
            box((a if s < 0 else b, y, 1.6), (0.05, 0.3, 3.22), MAPLE, 0.006)
        box(((a + b) / 2, y, 3.23), (b - a + 0.05, 0.3, 0.05), MAPLE, 0.006)
        with at(-1, y - 0.15, 0):
            cyl((0, -0.015, 2.42), 0.56, 0.04, f'smooth:{TEAL}:1', 'y', 44)
            disc('mark', (0, -0.03, 2.42), 0.52, seg=48, thick=0.03)
            letters('MERIDIAN GENERAL', (0, -0.03, 1.62), 0.30, 0.04, 'glow:#fff1d8')
            letters('CARE BY THE SEA', (0, -0.03, 1.40), 0.13, 0.03, 'glow:#ffd9a0')
        for x in (-3.6, -1.9, -0.1, 1.6):
            spot(x, y - 0.8, H, 16)
    with into('lobby_things'):
        planter(-7.3, -20.9)
        planter(5.6, -20.6)
        with at(1.75, -20.2):                           # where to go
            box((0, 0, 1.0), (1.0, 0.14, 2.0), f'smooth:{TEAL}:1', 0.02, col=True)
            pic('directory', (0, -0.0715, 1.08), 0.9, glow=1)
            pic('mark', (0, 0.0715, 1.3), 0.7, face='+y')
            box((0, 0, 0.02), (1.1, 0.4, 0.04), STEEL, 0.008)
        for k in range(3):
            wheelchair(-11.35, -13.1 - 0.85 * k, 90)
        framed('blood', x0, -20.5, 1.75, 0.75, '+x', MAPLE)
        framed('heart', x0, -21.6, 1.75, 0.75, '+x', MAPLE)
        nameplate('s_emergency', x0, -17.5, '+x', 2.68, 1.5)
        nameplate('s_waiting', x1, -17.7, '-x', 3.12, 1.5)
        for x, n in ((-8.7, 's_ward'), (6.8, 's_surgery')):
            nameplate(n, x, y1, '-y', 2.68, 1.3)
        framed('coast', -11 + 0.9, y1, 1.8, 1.0, '-y', MAPLE)
        thing('vending-machine', x1 - 0.46, -13.6, 0, -90)
        cooler(x1 - 0.2, -12.4, -90)
        thing('plant', 9.4, -23.1, 0, 0, 1.45)
        thing('plant', -11.4, -23.1, 0, 90, 1.4)
        thing('plant', 3.9, -13.3, 0, 60, 1.3)
        bin_(9.6, -21.4)
        sanitizer(x0, -15.9, '+x')
        sanitizer(-3.5, y0, '+y')
        thing('wall-clock', 3.6, y1 - 0.02, 2.5, 0, 1.4)
        extinguisher(9.0, y1, 0.5, '-y')
        camera(-11.7, -12.0, 2.95, '+x', -40)
        for y in (-22.6, -14.0):
            tube([(x1 - 0.06, y - 0.4, 0.9), (x1 - 0.06, y + 0.4, 0.9)], 0.018, STEEL, 8)


def waiting():
    x0, x1, y0, y1 = 10 + IN, 31.7, -23.7, -11.4 - IN
    px, py = 24, -16.4
    room('waiting', x0, y0, x1, y1, H, STONE, WARM, rail=MAPLE, sides='sw')
    with into('waiting_shell'):
        bands('y', y1, x0, px - IN, -1, WARM, MAPLE)
        bands('y', y1, px + IN, x1, -1, [(H, 'plaster:#eef1ec')], None)
        bands('x', x1, y0, py - IN, -1, WARM, MAPLE)
        bands('x', x1, py + IN, y1, -1, [(H, 'plaster:#eef1ec')], None)
        bands('x', px - IN, py - IN, y1, -1, WARM, MAPLE)
        bands('x', px + IN, py + IN, y1, 1, [(H, 'plaster:#eef1ec')], None)
        bands('y', py - IN, px - IN, x1, -1, WARM, None)
        bands('y', py + IN, px + IN, x1, 1, [(H, 'plaster:#eef1ec')], None)
        slab(27.0, 31.2, -23.3, -19.2, 0.006, 'carpet:#e3b65e', step=0.6, col=False)
        slab(27.5, 30.7, -22.8, -19.7, 0.010, 'carpet:#5fa8a4', step=0.6, col=False)
    lights('waiting', (12.6, 16.2, 19.8), (-22, -18.4, -13.4), power=64, lamps=((13.6, -18), (19.5, -18)))
    lights('waiting2', (23.6, 27.2, 30.2), (-21.8, -18.4), power=60, lamps=((27, -20),))
    lights('pharmacy', (26, 29.6), (-13.9,), power=66, lamps=((27.8, -13.9),))
    with into('waiting_things'):
        for x, y in ((14.0, -20.6), (19.6, -20.6), (14.0, -16.6), (19.6, -16.6)):
            seats(x, y, 5)
        for x in (16.8, ):
            for y in (-20.6, -16.6):
                box((x, y, 0.4), (0.6, 0.6, 0.035), MAPLE, 0.01)
                cyl((x, y, 0.2), 0.03, 0.4, STEEL, seg=10)
                cyl((x, y, 0.012), 0.2, 0.024, STEEL, seg=20)
                solid((x, y, 0.2), (0.6, 0.6, 0.42))
                for k in range(3):
                    with at(x - 0.12 + k * 0.1, y - 0.05 + 0.08 * k, 0.4185 + 0.001 * k, 20 - 25 * k):
                        pic(('heart', 'sun', 'wash')[k], (0, 0, 0.002), 0.2, face='up')
        box((13.0, y1 - 0.02, 2.2), (0.5, 0.04, 0.4), DARK, 0.004)
        with at(13.0, y1 - 0.07, 1.8):
            screen('reef', 0, 0, 0, 1.6, stand=0)
        framed('coast', 17.7, y1, 1.95, 3.0, '-y', MAPLE, 0.06)
        for x in (16.9, 18.5):
            spot(x, y1 - 0.7, H, 12)
        nameplate('s_staff', 22.3, y1, '-y', 2.68, 1.2)
        board(x0, -13.1, 1.6, 2.2, 1.2, '+x')
        pinned(['child0', 'child1', 'child2', 'child3', 'note2', 'note1'], x0, -13.1, 1.6, 2.1, 1.1, '+x', 0.34, 4)
        framed('sun', x0, -22.3, 1.75, 0.75, '+x', MAPLE)
        with at(23.2, -17.0):                           # take a number
            box((0, 0, 0.6), (0.34, 0.3, 1.2), f'smooth:{SEA}:1', 0.02, col=True)
            pic('s_queue', (0, -0.151, 1.05), 0.3)
            box((0, -0.16, 0.86), (0.14, 0.03, 0.02), DARK, 0.002)
            box((0, -0.18, 0.83), (0.08, 0.002, 0.09), 'paper:#ffffff', 0)
        # the children's corner
        cyl((29.1, -21.3, 0.44), 0.5, 0.035, 'smooth:#f2c14e:1', seg=32)
        cyl((29.1, -21.3, 0.22), 0.05, 0.42, WHITE_, seg=12)
        cyl((29.1, -21.3, 0.015), 0.28, 0.03, WHITE_, seg=24)
        solid((29.1, -21.3, 0.23), (0.85, 0.85, 0.46))
        for k, c in enumerate((CORAL, '#2f7fc0', '#5fae6b', '#8a5fc0')):
            t = math.radians(40 + 90 * k)
            lathe([(0, 0), (0.15, 0), (0.12, 0.13), (0.15, 0.27), (0.14, 0.29), (0, 0.29)], f'smooth:{c}:1', 18, (29.1 + 0.82 * math.cos(t), -21.3 + 0.82 * math.sin(t), 0))
        r = random.Random(3)
        for k in range(14):
            c = (CORAL, '#2f7fc0', '#5fae6b', '#f2c14e')[k % 4]
            u, v, z = (28.0 + r.uniform(0, 0.8), -20.0 + r.uniform(-0.3, 0.2), 0.05) if k < 8 else (29.1 + r.uniform(-0.3, 0.3), -21.3 + r.uniform(-0.3, 0.3), 0.495)
            box((u, v, z), (0.08, 0.08, 0.08), f'smooth:{c}:1', 0.008, rot=(0, 0, r.uniform(0, 90)))
        box((31.4, -19.35, 0.3), (0.5, 0.9, 0.6), MAPLE, 0.012, col=True)       # toy chest and a bear
        with at(31.35, -19.4, 0.6, -90):
            for c, q in (((0, 0, 0.13), 0.13), ((0, -0.02, 0.33), 0.1), ((-0.08, 0, 0.42), 0.035), ((0.08, 0, 0.42), 0.035), ((-0.1, -0.12, 0.05), 0.05), ((0.1, -0.12, 0.05), 0.05), ((0, -0.11, 0.31), 0.04)):
                lathe([(q * math.sin(t), -q * math.cos(t)) for t in np.linspace(0, math.pi, 9)], 'cloth:#a5764a', 14, c)
            for s in (-1, 1):
                lathe([(0, -0.012), (0.012, 0), (0, 0.012)], DARK, 8, (s * 0.04, -0.11, 0.35))
        thing('plant', 31.1, -22.95, 0, 0, 1.4)
        thing('plant', 23.4, -23.1, 0, 0, 1.4)
        thing('plant', 10.7, -23.1, 0, 200, 1.3)
        bin_(22.1, -15.6)
        thing('wall-clock', 20.55, y1 - 0.02, 2.5, 0, 1.2)
    with into('pharmacy_things'):
        c, w = 28.1, 5.8
        box((c, py, 1.04), (w + 0.1, 0.62, 0.045), 'terrazzo:#e6e6e0', 0.012)
        for u in (25.2, 28.1, 31.0):
            box((u, py, 1.76), (0.07, 0.18, 1.45), MAPLE, 0.006)
        box((c, py, 2.5), (w + 0.07, 0.2, 0.07), MAPLE, 0.006)
        for u in (26.65, 29.55):
            box((u, py, 1.98), (2.82, 0.012, 0.98), 'glass:#b8cdd2:.10', 0)
        solid((c, py, 1.0), (w, 0.62, 0.12))
        solid((c, py, 1.98), (w, 0.08, 1.0))
        n = 58
        for k in range(n):
            box((25.0 + (k + 0.5) * 6.2 / n, py - IN - 0.02, 0.5), (0.055, 0.035, 0.96), MAPLE, 0.006)
        nameplate('s_pharmacy', c, py - IN, '-y', 2.9, 2.2)
        with at(25.0 - 0.45, py - IN - 0.05, 2.2):
            screen('queue', 0, 0, 0, 0.8, stand=0)
        for u in (26.4, 29.8):
            with at(u, py + 0.62, 0, 180):
                box((0, 0, 0.735), (1.9, 0.7, 0.035), MAPLE, 0.006)
                for s in (-1, 1):
                    box((s * 0.9, 0, 0.36), (0.04, 0.62, 0.72), SHELL, 0.004)
                solid((0, 0, 0.38), (1.9, 0.7, 0.76))
                screen('records', -0.3, 0.08, 0.7525, 0.5)
                thing('keyboard', -0.3, -0.2, 0.7525)
                box((0.5, 0.05, 0.84), (0.26, 0.3, 0.17), DARK, 0.012)
                box((0.5, -0.102, 0.88), (0.16, 0.004, 0.05), 'glow:#5fe08a', 0)
        for k in range(4):
            cabinet(26.1 + 1.45 * k if k < 3 else 24.35, (y1 - 0.22) if k < 3 else -14.9, 0 if k < 3 else 90, 1.4, 2.3, k + 1, 7)
        bottles(27.0, py - 0.08, 1.063, 3, 0, 5, 0.1)
        thing('office-chair', 27.0, -14.9, 0, 200)
        sanitizer(24.6, py - IN, '-y')


def emergency():
    x0, x1, y0, y1, mx, my = -35.7, -12 - IN, -23.7, -11.4 - IN, -20.2, -19.4
    look = PAINT
    with into('emergency_shell'):
        slab(x0, mx - IN, y0, my + IN, 0, VINYL, step=0.42)
        slab(x0, x1, my + IN, y1, 0, VINYL, step=0.42)
        slab(x0, mx - IN, y0, my + IN, H, 'ceiling:#f4f2ea', -1, step=0.6, col=False)
        slab(x0, x1, my + IN, y1, H, 'ceiling:#f4f2ea', -1, step=0.6, col=False)
        bands('y', y0, x0, mx - IN, 1, look, MAPLE)
        bands('x', x0, y0, y1, 1, look, MAPLE)
        bands('y', y1, x0, x1, -1, look, MAPLE)
        bands('x', mx - IN, y0, my + IN, -1, look, MAPLE)
        bands('y', my + IN, mx - IN, x1, 1, look, MAPLE)
        bands('x', x1, my + IN, y1, -1, look, MAPLE)
        line_on_floor([(-12, -17.9), (-15.0, -17.9), (-15.0, -16.6), (-31.3, -16.6), (-31.3, -23.6)], CORAL)
        for k in range(4):
            slab(-28.5 + 3.2 * k, -25.5 + 3.2 * k, -14.0, y1 - 0.02, 0.005, 'terrazzo:#9cc9c4', step=0.6, col=False)
        slab(-35.6, -32.7, -19.7, -16.3, 0.005, 'terrazzo:#e3b9a2', step=0.6, col=False)
    lights('emergency', (-33.6, -30.2, -26.8, -23.4), (-22.4, -20.0), power=62, lamps=((-31.8, -20.6), (-24.6, -20.6)))
    lights('emergency2', (-33.6, -30.4, -27, -23.8, -20.6, -17.4, -14.0), (-16.4, -13.0), power=60, lamps=((-31, -14.6), (-24, -14.6), (-16.6, -15.6)))
    with into('emergency_things'):
        for k in range(4):
            x = -27.0 + 3.2 * k
            bed(x, -12.62, 0, k, k != 2, 24 + 8 * (k % 2), None)
            headwall(x, y1, '-y')
            curtain(x - 1.6, y1 - 0.05, x - 1.6, -14.1, k, (0.95, 0.45, 0.8, 0.4)[k])
            curtain(x - 1.55, -14.1, x + 1.55, -14.1, k, (0.22, 0.3, 0.62, 0.25)[k], k % 2)
            monitor(x + 1.0, -11.95, -18, k % 3)
            if k % 2 == 0:
                drip(x - 0.85, -11.95)
            thing('waiting-chair-blue', x + 1.05, -13.3, 0, -50)
        curtain(-14.2, y1 - 0.05, -14.2, -14.1, 3, 0.35)
        # the bay for those who come by ambulance
        bed(-34.5, -18, 90, 6, False, 10)
        headwall(x0, -18, '+x')
        big_lamp(-34.3, -18, 2.12, 90)
        monitor(-35.2, -19.2, 90, 1)
        drip(-35.2, -16.95)
        cart(-34.9, -14.3, 90, '#c22f28', 2)
        tray(-33.0 - 0.3, -19.6, 0, 3, 0.92, 0.8)
        gurney(-35.2, -12.6 - 0.1, 0, 1)
        # the nurses' island
        for u, v, t, w in ((-25.4, -19.3, 0, 4.6), (-25.4, -17.5 + 0.15, 180, 4.6), (-27.85, -18.33, -90, 1.4)):
            with at(u, v, 0, t):
                box((0, -0.18, 0.52), (w + (0.5 if w < 2 else 0), 0.12, 1.04), 'smooth:#e8e4d8:1', 0.008)
                box((0, -0.25, 0.56), (w, 0.02, 0.8), 'smooth:#2f8387:1', 0.006)
                box((0, -0.14, 1.065), (w + 0.3, 0.32, 0.04), MAPLE, 0.01)
                solid((0, -0.14, 0.53), (w + 0.2, 0.3, 1.08))
                if w > 2:
                    box((0, 0.18, 0.74), (w, 0.6, 0.035), 'smooth:#e9ebe6:1', 0.006)
                    solid((0, 0.18, 0.38), (w, 0.6, 0.76))
                    for k, n in enumerate(('vitals0', 'records', 'vitals1')):
                        with at(-1.5 + 1.5 * k, 0.12, 0.757, 180):
                            screen(n, 0, 0, 0, 0.46)
        thing('keyboard', -25.4, -18.9, 0.757, 180)
        thing('telephone', -24.0, -19.0, 0.757, 170)
        thing('office-chair', -25.3, -18.35, 0, 160)
        thing('office-chair', -26.4, -18.3, 0, 20)
        folders(-23.5, -17.55, 0.757, 5, 8, 4)
        mug(-26.3, -17.6, 0.757, SEA)
        # worktops under the windows
        counter(-24.7, y0 + 0.32, 180, 7.4, 0.6, '#2f8387', 2.2, 0.55)
        bottles(-25.0, y0 + 0.3, 0.585, 7, 0, 4)
        bottles(-22.2, y0 + 0.3, 0.585, 5, 0, 9)
        thing('cardboard-box', -23.2, y0 + 0.3, 0.585, 10, 0.7)
        cabinet(mx - IN - 0.22, -21.4, -90, 1.6, 2.1, 8)
        # the desk that runs the scanner
        workdesk(-17.2, my + IN + 0.42, 180, 22, 'slices', wide=2.2, top=MAPLE, second='chest')
        plate('s_rays', -15.2, my + IN, 2.0, 0.55, '+y')
        nameplate('s_imaging', -13.6, my + IN, '+y', 2.66, 1.0)
        nameplate('s_reception', x1, -17.5, '-x', 2.68, 1.3)
        nameplate('s_ward', -30.7, y1, '-y', 2.68, 1.2)
        lightbox(x1, -14.6, '-x', ('chest', 'hand', 'chest'))
        counter(x1 - 0.31, -13.0, -90, 2.2, 0.6, '#2f8387', 0.4)
        sanitizer(x1, -15.9, '-x')
        sanitizer(-29.2, y1, '-y')
        framed('wash', -33.4, y1, 1.75, 0.6, '-y', MAPLE)
        thing('wall-clock', x0 + 0.02, -18, 2.6, 90, 1.3)
        extinguisher(-29.6, y0, 0.5, '+y')
        camera(-35.5, -23.4, 2.95, '+x', 40)
        bin_(-28.75, -22.9, mat='steel:#e0b526:1')
        with at(-31.3, y0 + 0.03, 2.75, 180):
            box((0, -0.03, 0), (0.5, 0.06, 0.24), 'smooth:#0f5a36:1', 0.008)
            pic('s_exit', (0, -0.062, 0), 0.46, glow=1)


def imaging():
    x0, x1, y0, y1 = -20.2 + IN, -12 - IN, -23.7, -19.4 - IN
    room('imaging', x0, y0, x1, y1, H, 'terrazzo:#b9c6cc', [(1.05, 'plaster:#6f97a6'), (H, 'plaster:#e3eaec')], rail='steel:#c9d2d2:1', skirting='smooth:#5f7f8a:1')
    lights('imaging', (-18.6, -15.8, -13.2), (-21.6,), 90, 58, ((-15.4, -21.6),))
    with into('imaging_things'), at(-18.35, -21.55, 0, 90):   # the scanner looks along +x, its bed comes out at -y
        r, q, d = 0.98, 0.38, 0.42
        p = [(q, -d + 0.12), (q + 0.06, -d + 0.03), (q + 0.16, -d), (r - 0.12, -d), (r - 0.03, -d + 0.04), (r, -d + 0.13), (r, d - 0.13), (r - 0.03, d - 0.04), (r - 0.12, d), (q + 0.16, d), (q + 0.06, d - 0.03), (q, d - 0.12), (q, -d + 0.12)]
        lathe([(a, -b) for a, b in p][::-1], SHELL, 56, (0, 0, 1.08), 'y')
        lathe([(q + 0.17, 0.0), (q + 0.2, 0.0), (q + 0.2, 0.006), (q + 0.17, 0.006)][::-1], 'glow:#7fe0e6', 48, (0, -d - 0.001, 1.08), 'y', (180, 0, 0))
        box((0, 0, 0.12), (1.7, 0.7, 0.24), SHELL, 0.03)
        for s in (-1, 1):
            box((s * 0.74, -d - 0.004, 1.28), (0.16, 0.012, 0.2), 'gloss:#10181c:1', 0.004)
            box((s * 0.74, -d - 0.012, 1.3), (0.11, 0.003, 0.09), 'glow:#5fc8e0', 0)
        box((0, -1.55, 0.36), (0.5, 1.7, 0.7), SHELL, 0.03)
        box((0, -1.25, 0.76), (0.46, 2.6, 0.06), 'smooth:#c7d2d2:1', 0.02)
        box((0, -1.3, 0.815), (0.42, 2.3, 0.06), 'cloth:#2f6f8a', 0.025)
        box((0, -0.35, 0.88), (0.3, 0.26, 0.08), 'cloth:#fafaf6', 0.035)
        solid((0, 0, 1.03), (2.0, 0.9, 2.06))
        solid((0, -1.6, 0.42), (0.52, 1.8, 0.84))
    with into('imaging_things'):
        lightbox(x1, -21.6, '-x', ('chest', 'hand'))
        with at(-19.4 + 0.3, y1, 0):                      # lead aprons
            tube([(-0.6, -0.02, 1.7), (-0.6, -0.14, 1.7), (0.6, -0.14, 1.7), (0.6, -0.02, 1.7)], 0.014, STEEL, 7)
            for k in range(3):
                box((-0.38 + k * 0.38, -0.14, 1.12), (0.34, 0.05, 1.1), ('cloth:#2c4f7a', 'cloth:#8a5fa8', 'cloth:#1f6f73')[k], 0.02)
        counter(x1 - 0.31, -23.0 + 0.1, -90, 1.2, 0.6, '#6f97a6')
        framed('note0', -15.3, y1, 1.6, 0.3, '-y', STEEL)
        nameplate('s_exit', -13.6, y1, '-y', 2.6, 0.5)


def corridor():
    y0, y1 = -11.4 + IN, -8.6 - IN
    room('corridor', -35.7, y0, 31.7, y1, H, STONE, PAINT, rail=MAPLE)
    with into('corridor_lights'):
        for k in range(17):
            panel(-33.7 + k * 3.98, -10, H, power=54, bevel=0)
        for k in range(7):
            lamp(f'corridor_{k}', (-31 + 9.7 * k, -10, H - 0.3), '#fff2dc', 6.5, 0.45, 0)
    with into('corridor_things'):
        for a, b in ((-35.6, -13.9), (-12.4, 11.9), (13.4, 31.6)):
            handrail('y', y0, a, b, 1)
            handrail('y', y1, a, b, -1)
        for n, x, face in (('s_emergency', -30.7, '+y'), ('s_entrance', -8.7, '+y'), ('s_entrance', 6.8, '+y'), ('s_waiting', 22.3, '+y'),
                           ('s_ward', -27.7, '-y'), ('s_icu', -9.7, '-y'), ('s_surgery', 4.3, '-y'), ('s_staff', 22.3, '-y')):
            nameplate(n, x, y0 if face == '+y' else y1, face, 2.68, 1.25)
        for n, x, face, w in (('heart', -25.4, '+y', 0.7), ('wash', -21.8, '+y', 0.7), ('coast', -16, '+y', 2.0), ('blood', 0.6, '+y', 0.7), ('coast', 15.4, '+y', 2.4), ('sun', 27.8, '+y', 0.7),
                              ('eyes', -33.6, '-y', 0.5), ('directory', -5.2, '-y', 0.95), ('coast', 15.4, '-y', 2.0), ('heart', 17.6, '-y', 0.7)):
            framed(n, x, y0 if face == '+y' else y1, 1.85, w, face, MAPLE)
        for k in range(4):
            framed(f'staff{k}', -1.6 + k * 0.62, y1, 1.8, 0.46, '-y', MAPLE)
        for x in (-19.2, 9.6, 17.4):
            bench(x, y0 + 0.42, 180, 1.8, MAPLE)
        for x in (-13.6, 12.2):
            portal(x, y0, y1)
        gurney(-23.2, y1 - 0.5, 90, 2)
        wheelchair(1.9, y0 + 0.62, 180)
        cart(28.2, y1 - 0.42, 0, '#2f7fc0', 6)
        for x, y, face in ((-14.6, y0, '+y'), (9.6, y1, '-y'), (26.0, y0, '+y')):
            extinguisher(x, y, 0.5, face)
        for x in (-26.2, -8.1, 5.8):
            sanitizer(x + 0.1, y1, '-y')
        thing('plant', -35.1, -10.95, 0, 0, 1.2)
        thing('plant', 31.1, -10.0, 0, 0, 1.45)
        thing('wet-floor-sign', 15.3, -9.4, 0, 60)
        thing('mop-bucket', 14.5, y1 - 0.4, 0, 30)
        thing('wall-clock', 7.9, y1 - 0.02, 2.55, 0, 1.3)
        camera(31.5, -9.2, 2.95, '-x', 0)


def ward():
    x0, x1, y0, y1 = -35.7, -15 - IN, -8.6 + IN, 7.7
    room('ward', x0, y0, x1, y1, H, 'terrazzo:#cfd8da', BLUE, rail=MAPLE)
    lights('ward', (-33.6, -30.4, -27.2, -24.0, -20.8, -17.4), (-6.9, -3.4, 0.0, 3.0, 6.2), power=50,
           lamps=((-32.6, -5.6), (-24, -5.6), (-32.6, 4.2), (-25.4, 4.2), (-18.4, 3.6), (-18, -4)))
    with into('ward_shell'):
        for v0, v1 in ((4.7, y1 - 0.02), (y0 + 0.02, -5.5)):
            slab(x0 + 0.02, x1 - 0.02, v0, v1, 0.004, 'terrazzo:#a5c3d0', step=0.8, col=False)
    with into('ward_things'):
        for k in range(4):
            x = -31.12 + 3.875 * k
            bed(x, y1 - 1.13, 0, k, k != 3, 20 + 12 * (k % 2), k + 1)
            headwall(x, y1, '-y')
            bedside(x + 0.85, y1 - 0.32, 0, k)
            curtain(x - 1.93, y1 - 0.25, x - 1.93, 4.9, k + 1, (0.35, 0.9, 0.35, 0.5)[k])
            thing('waiting-chair-teal', x - 1.05, 6.2, 0, 60)
            if k in (0, 2):
                monitor(x - 0.95, y1 - 0.5, 14, k)
            else:
                drip(x - 0.8, y1 - 0.4)
            if k == 1:
                overbed(x + 0.0, 6.1, 0)
        for k, x in enumerate((-34.0, -31.0, -24.2, -21.0)):
            bed(x, y0 + 1.13, 180, k + 1, k != 1, 18 + 10 * (k % 2), k + 5)
            headwall(x, y0, '+y')
            bedside(x - 0.85 if k != 0 else x + 0.85, y0 + 0.32, 180, k + 5)
            if k:
                monitor(x + 0.9, y0 + 0.5, 190, k % 3) if k % 2 else drip(x + 0.8, y0 + 0.4)
        for x, k in ((-32.5, 2), (-29.3, 0), (-26.2, 1), (-22.5, 3), (-19.4, 2)):
            curtain(x, y0 + 0.1, x, -5.6, k, (0.4, 0.85, 0.5, 0.4)[k])
        overbed(-24.2, -7.0, 180)
    with into('ward_station'):                          # the nurses sit in the middle and see every bed
        a, b, c, d = -28.6, -22.4, -2.0, 1.6
        glazed('y', c, a, b, 2.4, None, H, CREAMY, 0.22)
        glazed('x', a, c, d, 2.4, (-0.8, 0.4), H, CREAMY, 0.22)
        glazed('x', b, c, d, 2.4, (-0.8, 0.4), H, CREAMY, 0.22)
        glazed('y', d, a, b, 2.4, None, H, CREAMY, 0.22)
        workdesk(-26.8, c + 0.48, 180, 71, 'records', wide=2.0, top=MAPLE, second='vitals0')
        workdesk(-24.2, c + 0.48, 180, 72, 'vitals1', wide=2.0, top=MAPLE, second='vitals2')
        cabinet(-26.9, d - 0.26, 0, 1.6, 2.1, 12)
        counter(-24.7, d - 0.34, 0, 2.2, 0.6, '#5f8fa8', 0.5)
        bottles(-24.9, d - 0.3, 0.895, 4, 0, 3)
    with into('ward_things'):
        # by the west wall one learns to walk again
        for s in (-0.32, 0.32):
            tube([(-35.0, 0.6 + s, 0), (-35.0, 0.6 + s, 0.92), (-31.9, 0.6 + s, 0.92), (-31.9, 0.6 + s, 0)], 0.02, STEEL, 9)
            cyl((-33.45, 0.6 + s, 0.46), 0.016, 0.92, STEEL, seg=8)
            solid((-33.45, 0.6 + s, 0.46), (3.2, 0.06, 0.94))
        slab(-35.2, -31.7, 0.1, 1.1, 0.012, 'cloth:#3f6f8f', step=0.8, col=False)
        for u, v, q, c in ((-35.1, -2.2, 0.34, SEA), (-34.4, -2.75, 0.24, CORAL)):
            lathe([(q * math.sin(t), q - q * math.cos(t)) for t in np.linspace(0, math.pi, 17)], f'smooth:{c}:1', 28, (u, v, 0))
            solid((u, v, q), (q * 1.4, q * 1.4, 2 * q))
        framed('eyes', x0, -3.6, 1.7, 0.55, '+x', MAPLE)
        framed('coast', x0, 0.6, 1.95, 2.6, '+x', MAPLE, 0.06)
        # a corner to sit in with visitors
        slab(-19.9, -15.6, -2.4, 2.4, 0.006, 'carpet:#c98f6a', step=0.6, col=False)
        thing('sofa', -15.75, 0.9, 0, -90)
        thing('sofa', -15.75, -1.3, 0, -90)
        thing('armchair', -19.0, 0.9, 0, 80)
        thing('armchair', -19.0, -0.9, 0, 105)
        box((-17.4, -0.1, 0.4), (0.7, 1.2, 0.04), MAPLE, 0.012)
        for s in (-1, 1):
            for t in (-1, 1):
                cyl((-17.4 + s * 0.28, -0.1 + t * 0.52, 0.19), 0.018, 0.38, IRON, seg=8)
        solid((-17.4, -0.1, 0.2), (0.7, 1.2, 0.42))
        with at(-17.4, 0.1, 0.421, 20):
            pic('heart', (0, 0, 0.002), 0.2, face='up')
        mug(-17.3, -0.4, 0.42, CORAL)
        with at(x1 - 0.06, -0.2, 1.65, 270):
            screen('reef', 0, 0, 0, 1.5, stand=0)
        framed('rota', x1, 4.2, 1.75, 1.6, '-x', STEEL)
        thing('plant', -15.6, 2.7, 0, 0, 1.4)
        thing('plant', -15.7, -3.1, 0, 90, 1.3)
        nameplate('s_exit', -27.7, y0, '+y', 2.66, 0.6)
        sanitizer(-26.5 + 0.0, y0, '+y')
        cart(-17.5, y0 + 0.36, 180, '#2f7fc0', 4)
        for x in (-33.06, -17.56):
            radiator(x, y1, '-y', 1.3)


def icu():
    x0, x1, y0, y1, gy = -15 + IN, -4 - IN, -8.6 + IN, 7.7, 2.1
    room('icu', x0, y0, x1, y1, H, 'terrazzo:#c3cfd4', BLUE, rail=MAPLE)
    lights('icu', (-13.3, -9.7, -6.1), (-7, -4, -0.8, 3.4, 6.2), power=48, lamps=((-12, -4.4), (-7, -4.4), (-12.6, 4.6), (-6.6, 4.6)))
    cuts_ = (x0, -11.75, -7.87, x1)
    with into('icu_glass'):
        for k, (a, b) in enumerate(zip(cuts_, cuts_[1:])):
            glazed('y', gy, a, b, 2.4, (b - 1.5, b - 0.15), H, CREAMY, 0.22)
        for x in cuts_[1:3]:
            glazed('x', x, gy, y1, 2.4, None, H, CREAMY, 0.22)
    with into('icu_things'):
        for k, x in enumerate((-13.5, -9.81, -5.94)):
            bed(x, y1 - 1.35, 0, k + 1, True, 30, None)
            with at(x - 1.05, y1 - 0.45):                 # pendant with sockets, monitor and pumps
                cyl((0, 0, H - 0.04), 0.14, 0.08, WHITE_, seg=20)
                box((0, 0, (H + 0.9) / 2), (0.2, 0.2, H - 0.9), SHELL, 0.02)
                for j in range(3):
                    box((0, -0.16, 0.98 + j * 0.17), (0.17, 0.13, 0.14), 'smooth:#c7d2d2:1', 0.012)
                    box((0, -0.227, 1.0 + j * 0.17), (0.1, 0.004, 0.04), 'glow:#5fc8e0', 0)
                with at(0.18, -0.12, 0.28, 18):
                    monitor(0, 0, 0, k, False)
                solid((0, 0, 1.3), (0.24, 0.3, 1.6))
            console(x + 1.05, y1 - 0.7, 0, (k + 1) % 3) if k != 1 else drip(x + 0.85, y1 - 0.6)
            curtain(cuts_[k] + 0.1, gy + 0.18, cuts_[k + 1] - 0.1, gy + 0.18, k, (0.3, 0.42, 0.25)[k])
            bedside(cuts_[k + 1] - 0.4, 3.9, -90, k * 2 + 1)
            thing('waiting-chair-teal', cuts_[k] + 0.5, 3.6, 0, 120)
        # the watch in front of the glass
        with at(-9.8, -2.6):
            box((0, 0.3, 0.52), (5.0, 0.12, 1.04), 'smooth:#e8e4d8:1', 0.008)
            box((0, 0.37, 0.56), (4.8, 0.02, 0.8), 'smooth:#5f8fa8:1', 0.006)
            box((0, 0.27, 1.065), (5.2, 0.32, 0.04), MAPLE, 0.01)
            box((0, -0.06, 0.74), (5.0, 0.6, 0.035), 'smooth:#e9ebe6:1', 0.006)
            solid((0, 0.05, 0.53), (5.1, 0.85, 1.08))
            for k in range(5):
                screen(('vitals0', 'records', 'vitals1', 'slices', 'vitals2')[k], -1.9 + 0.95 * k, 0.02, 0.757, 0.5)
            for u in (-1.2, 1.1):
                thing('keyboard', u, -0.24, 0.757)
                thing('office-chair', u, -0.95, 0, 180 + 20 * u)
            thing('telephone', 2.2, -0.15, 0.757, -10)
            mug(-2.2, -0.2, 0.757)
        for k in range(2):
            cabinet(x0 + 0.22, -5.6 + 1.45 * k, 90, 1.4, 2.1, 20 + k)
        counter(x1 - 0.31, -4.6, -90, 3.2, 0.6, '#5f8fa8', 0.8, uppers=True)
        bottles(x1 - 0.3, -5.3, 0.895, 5, 90, 8)
        cart(-13.6, y0 + 0.36, 180, '#c22f28', 1)
        thing('wall-clock', -9.81, gy - 0.06, 2.85, 0, 1.2)
        gurney(-5.2, 0.6, 90, 1)
        cart(-13.9, 0.9, 90, '#5f8fa8', 5)
        for k in range(2):
            tray(-11.0 + 1.0 * k, 1.5, 0, 8 + k, 0.9, 0.8)
        slab(-13.0, -6.6, -4.9, -1.7, 0.004, 'terrazzo:#a5c3d0', step=0.8, col=False)
        thing('plant', -4.6, -8.0, 0, 0, 1.2)
        nameplate('s_exit', -9.7, y0, '+y', 2.66, 0.6)
        lightbox(x1, -1.2, '-x', ('chest', 'chest'))


def scrub():
    x0, x1, y0, y1 = -4 + IN, 13 - IN, -8.6 + IN, -4.4 - IN
    room('scrub', x0, y0, x1, y1, H, 'terrazzo:#b9cfca', TILED, rail=None, skirting='smooth:#4f8f8a:1')
    lights('scrub', (-2.2, 1.4, 5.0, 8.6, 11.6), (-6.5,), power=58, lamps=((0.5, -6.5), (8, -6.5)))
    with into('scrub_things'):
        with at(5.2, y1, 0):                              # the long trough where surgeons wash
            box((0, -0.28, 0.82), (3.0, 0.54, 0.34), STEEL, 0.02)
            box((0, -0.29, 0.992), (2.86, 0.42, 0.004), 'steel:#6f7a7f:1', 0)
            box((0, -0.02, 1.14), (3.0, 0.03, 0.34), STEEL, 0.006)
            for u in (-1.0, 0, 1.0):
                tube([(u, -0.03, 1.16), (u, -0.16, 1.24), (u, -0.27, 1.2), (u, -0.28, 1.13)], 0.013, STEEL, 8)
                box((u + 0.16, -0.05, 1.16), (0.03, 0.05, 0.14), STEEL, 0.006)
                cyl((u, -0.29, 0.996), 0.03, 0.004, DARK, seg=12, bevel=0)
            for s in (-1, 1):
                box((s * 1.3, -0.28, 0.33), (0.08, 0.4, 0.66), STEEL, 0.008)
            solid((0, -0.28, 0.6), (3.0, 0.54, 1.2))
        zs = shelf(-3.6, -6.5, 90, 2.6, 0.45, 2.0, 5, 'steel:#c9d2d2:1')
        with at(-3.6, -6.5, 0, 90):
            for j, z in enumerate(zs[:-1]):
                for k in range(6):
                    for q in range(3):
                        box((-1.05 + k * 0.42, 0, z + 0.03 + q * 0.055), (0.34, 0.36, 0.05), ('cloth:#3f8f7c', 'cloth:#4f86a8', 'cloth:#eef1ee')[(j + k // 2) % 3], 0.016)
        bench(-1.0, y1 - 0.32, 0, 1.6, MAPLE, back=False)
        lockers(8.6, y0 + 0.26, 8, 180, 0.42, 1.9, 0.48, '#9fc4bf')
        plate('s_sterile', 1.5, y1, 2.52, 0.8)
        box((1.5, y1 - 0.03, 2.85), (0.92, 0.06, 0.32), DARK, 0.008)
        pic('s_theatre', (1.5, y1 - 0.0615, 2.85), 0.84, glow=1)
        nameplate('s_lab', 10, y1, '-y', 2.66, 1.0)
        nameplate('s_exit', 4.3, y0, '+y', 2.66, 0.6)
        framed('wash', 7.45, y1, 1.75, 0.6, '-y', STEEL)
        bin_(8.4, y1 - 0.25, mat='steel:#e0b526:1')
        sanitizer(2.85, y1, '-y')
        gurney(11.9, -7.2, 0, 3)


def theatre():
    x0, x1, y0, y1 = -4 + IN, 7 - IN, -4.4 + IN, 7.7
    room('theatre', x0, y0, x1, y1, H, 'terrazzo:#a8c8c2', TILED, rail=None, skirting='smooth:#4f8f8a:1')
    lights('theatre', (-2.4, 1.4, 5.2), (-2.6, 1.4, 5.8), power=56, lamps=((-1.4, 1.4), (4.4, 1.4)))
    with into('theatre_things'):
        cx, cy = 1.5, 1.7
        slab(cx - 2.6, cx + 2.6, cy - 2.4, cy + 2.8, 0.004, 'terrazzo:#7fb0a8', step=0.8, col=False)
        with at(cx, cy):                                  # the table
            box((0, 0.1, 0.05), (0.62, 1.1, 0.1), STEEL, 0.02)
            box((0, 0.1, 0.42), (0.34, 0.42, 0.66), STEEL, 0.02)
            box((0, 0, 0.8), (0.52, 2.0, 0.08), STEEL, 0.014)
            for v, L in ((-0.72, 0.58), (-0.08, 0.66), (0.56, 0.56)):
                box((0, v, 0.89), (0.5, L, 0.09), RUBBER, 0.03)
            box((0, 1.0, 0.89), (0.28, 0.26, 0.09), RUBBER, 0.03)
            box((0, -0.35, 0.95), (0.86, 1.3, 0.03), 'cloth:#3f8f7c', 0.012)
            for s in (-1, 1):
                box((s * 0.43, -0.35, 0.72), (0.025, 1.28, 0.48), 'cloth:#3f8f7c', 0.01)
                box((s * 0.55, 0.42, 0.88), (0.62, 0.14, 0.05), RUBBER, 0.018, rot=(0, 0, s * 12))
            box((0.0, -0.1, 0.968), (0.3, 0.34, 0.006), 'cloth:#eef1ee', 0)
            solid((0, 0, 0.5), (0.9, 2.2, 1.0))
        big_lamp(cx - 0.35, cy - 0.35, 2.12, 20, 0.40)
        big_lamp(cx + 0.7, cy + 0.45, 2.25, 160, 0.30)
        console(cx - 1.15, cy + 1.75, 25, 0)
        tray(cx + 1.25, cy - 0.7, 90, 5, 0.94, 1.5)
        tray(cx - 0.2, cy - 1.75, 0, 6, 0.98, 0.9)
        drip(cx + 0.8, cy + 1.5)
        for u, v, n in ((cx + 1.9, cy + 1.3, 'vitals2'), (cx + 2.65, cy + 1.05, 'slices')):    # screens hang from the ceiling
            with at(u, v, 1.7, -55):
                screen(n, 0, 0, 0, 0.7, stand=0)
                box((0, 0.05, 0.75), (0.05, 0.05, 1.05), WHITE_, 0.008)
        cyl((cx + 2.3, cy + 1.25, H - 0.05), 0.16, 0.1, WHITE_, seg=20)
        box((cx + 2.28, cy + 1.2, 2.98), (0.95, 0.07, 0.07), WHITE_, 0.012, rot=(0, 0, -19))
        cyl((cx + 2.3, cy + 1.25, 3.2), 0.04, 0.5, WHITE_, seg=12)
        for k in range(4):
            cabinet(-3.0 + 1.55 * k, y1 - 0.22, 0, 1.5, 2.05, 30 + k)
        lightbox(x0, 2.4, '+x', ('chest', 'hand', 'chest'), 1.75, 0.5)
        counter(x0 + 0.31, 2.4, 90, 3.0, 0.6, '#4f8f8a')
        bottles(x0 + 0.3, 1.6, 0.895, 5, 90, 13)
        for k in range(3):                                # gas
            lathe([(0, 0), (0.11, 0), (0.115, 0.02), (0.115, 1.05), (0.07, 1.2), (0.035, 1.24), (0.035, 1.3), (0, 1.3)], ('smooth:#e9ede8:1', 'smooth:#2c62b8:1', 'smooth:#4e8f5e:1')[k], 20, (x1 - 0.22, 4.4 + 0.3 * k, 0))
            cyl((x1 - 0.22, 4.4 + 0.3 * k, 1.34), 0.03, 0.08, BRASS, seg=10)
        solid((x1 - 0.2, 4.7, 0.6), (0.3, 0.95, 1.2))
        cart(x1 - 0.4, 2.0, -90, '#4f8f8a', 7)
        c_arm(4.6, -1.9, 60)
        for v in (-1.6, ):
            lathe([(0, 0.5), (0.17, 0.5), (0.18, 0.52), (0.17, 0.56), (0, 0.565)], RUBBER, 24, (-0.6, v + 0.6, 0))
            cyl((-0.6, v + 0.6, 0.28), 0.02, 0.46, STEEL, seg=8)
            for k in range(5):
                t = math.radians(72 * k)
                tube([(-0.6, v + 0.6, 0.1), (-0.6 + 0.24 * math.cos(t), v + 0.6 + 0.24 * math.sin(t), 0.05)], 0.012, STEEL, 6)
        thing('wall-clock', 5.2, y0 + 0.02, 2.75, 180, 1.5)
        bin_(-3.4, -3.8, mat='steel:#c22f28:1')
        nameplate('s_exit', 1.5, y0, '+y', 2.66, 0.6)


def laboratory():
    x0, x1, y0, y1 = 7 + IN, 13 - IN, -4.4 + IN, 7.7
    room('lab', x0, y0, x1, y1, H, 'terrazzo:#d5d3c8', [(H, 'plaster:#eef1ec')], rail=None, skirting='smooth:#8a9499:1')
    lights('lab', (8.6, 11.4), (-2.6, 0.8, 4.2, 6.8), 90, 54, ((10, -0.6), (10, 4.4)))
    with into('lab_things'):
        for x, t, s in ((x0 + 0.36, 90, 1), (x1 - 0.36, -90, -1)):
            counter(x, 2.2, t, 7.4, 0.7, '#c58a1c' if s > 0 else '#59656b', 2.6 if s > 0 else -2.6, uppers=s < 0)
            for k in range(3):
                thing('office-chair', x + s * 0.85, 0.2 + 2.2 * k, 0, 90 * s + 12 * k)
        z = 0.895
        for v in (-0.2, 0.9):
            microscope(x0 + 0.34, v, z, 90)
        for k, v in enumerate((1.6, 1.95, 3.6)):
            tubes(x0 + 0.38, v, z, 90, k)
        with at(x0 + 0.36, 2.75, z, 90):                  # centrifuge
            lathe([(0, 0), (0.2, 0), (0.22, 0.03), (0.22, 0.2), (0.19, 0.27), (0.1, 0.29), (0, 0.29)], SHELL, 28)
            box((0, -0.215, 0.1), (0.2, 0.02, 0.08), DARK, 0.006)
            box((0, -0.226, 0.105), (0.12, 0.003, 0.04), 'glow:#e0b526', 0)
        with at(x1 - 0.4, 0.4, z, -90):
            screen('slices', 0, 0.05, 0, 0.55)
            thing('keyboard', 0, -0.2, 0)
        for k in range(3):
            tubes(x1 - 0.36, 1.6 + 0.4 * k, z, 90, k + 1)
        microscope(x1 - 0.34, 3.3, z, -90)
        for k in range(5):                                # flasks
            q = 0.05 + 0.012 * (k % 3)
            lathe([(0, 0), (q, 0), (q, 0.012), (0.014, q * 2.2), (0.014, q * 2.2 + 0.05), (0.018, q * 2.2 + 0.055)], 'glass:#cfe6ec:.35', 16, (x1 - 0.34, 4.4 + 0.18 * k, z))
            lathe([(0, 0.006), (q * 0.94, 0.006), (q * 0.6, q * 0.9), (0, q * 0.9)], ('glass:#2f8fd0:.7', 'glass:#e0704c:.7', 'glass:#8fc05a:.7')[k % 3], 14, (x1 - 0.34, 4.4 + 0.18 * k, z))
        with at(10, y1 - 0.38, 0, 0):                     # fridge for blood
            box((0, 0.02, 1.0), (1.3, 0.68, 2.0), SHELL, 0.02)
            box((0, -0.325, 1.05), (1.14, 0.012, 1.66), DARK, 0.004)
            for j in range(4):
                box((0, -0.34, 0.42 + j * 0.42), (1.08, 0.02, 0.015), STEEL, 0.002)
                for k in range(8):
                    box((-0.46 + k * 0.13, -0.345, 0.53 + j * 0.42), (0.1, 0.02, 0.17), ('gloss:#8e1f28:1', 'gloss:#d9b45c:1')[(j == 2)], 0.008)
                    box((-0.46 + k * 0.13, -0.357, 0.55 + j * 0.42), (0.07, 0.002, 0.06), 'smooth:#ffffff:1', 0)
            box((0, -0.372, 1.05), (1.14, 0.008, 1.66), 'glass:#cfe6ec:.14', 0)
            box((0, -0.35, 1.93), (0.2, 0.012, 0.06), 'glow:#5fc8e0', 0)
            box((0.52, -0.39, 1.05), (0.02, 0.03, 0.5), STEEL, 0.006)
            solid((0, 0, 1.0), (1.3, 0.75, 2.0))
        framed('heart', x0, -3.0, 1.75, 0.6, '+x', STEEL)
        nameplate('s_exit', 10, y0, '+y', 2.6, 0.5)
        bin_(12.5, -3.3, mat='steel:#e0b526:1')
        thing('plant', 7.6, 7.2, 0, 0, 1.0)


def staff():
    x0, x1, y0, y1, dx, dy = 13 + IN, 31.7, -8.6 + IN, 7.7, 25.4, -2.2
    with into('staff_shell'):
        for a, b, c, d in ((x0, dx - IN, y0, dy + IN), (x0, x1, dy + IN, y1)):
            slab(a, b, c, d, 0, 'terrazzo:#d9c4a2', step=0.42)
            slab(a, b, c, d, H, 'ceiling:#f4f2ea', -1, step=0.6, col=False)
        bands('y', y0, x0, dx - IN, 1, WARM, MAPLE)
        bands('x', x0, y0, y1, 1, WARM, MAPLE)
        bands('y', y1, x0, x1, -1, WARM, MAPLE)
        bands('x', x1, dy + IN, y1, -1, WARM, MAPLE)
        bands('x', dx - IN, y0, dy + IN, -1, WARM, MAPLE)
        bands('y', dy + IN, dx - IN, x1, 1, WARM, MAPLE)
        slab(25.6, 30.9, 1.2, 6.6, 0.008, 'carpet:#5f8f93', step=0.6, col=False)
    room('doctor', dx + IN, y0, x1, dy - IN, H, 'carpet:#6f8f93', PAINT, rail=MAPLE)
    lights('staff', (15, 18.6, 22.2), (-6.6, -3.0, 1.2, 5.0), power=54, lamps=((16.6, -4.6), (22, -4.6), (17.4, 3.6), (22.6, 3)))
    lights('staff2', (26.2, 29.6), (0.6, 4.6), power=54, lamps=((28.4, 3),))
    lights('doctor', (27, 30.0), (-6.8, -4), power=54, lamps=((28.5, -5.4),))
    with into('staff_things'):
        lockers(18.0, y1 - 0.26, 18, 0, 0.42, 1.95, 0.5, '#6fa39f')
        bench(15.2, 5.2, 0, 1.8, MAPLE, back=False)
        bench(20.6, 5.2, 0, 1.8, MAPLE, back=False)
        # kitchen
        counter(x0 + 0.31, -4.4, 90, 4.4, 0.6, '#d9784f', -0.9, top=MAPLE, uppers=True)
        z = 0.895
        box((x0 + 0.3, -3.0, z + 0.14), (0.36, 0.5, 0.28), SHELL, 0.012)
        box((x0 + 0.484, -3.05, z + 0.14), (0.006, 0.34, 0.2), 'gloss:#0f1418:1', 0)
        with at(x0 + 0.3, -4.2, z, 90):
            box((0, 0.05, 0.19), (0.26, 0.22, 0.38), DARK, 0.015)
            box((0, -0.09, 0.34), (0.26, 0.14, 0.09), DARK, 0.012)
            box((0, -0.09, 0.015), (0.24, 0.16, 0.03), DARK, 0.006)
            lathe([(0, 0), (0.07, 0), (0.078, 0.06), (0.055, 0.14), (0.05, 0.14), (0.07, 0.06), (0, 0.01)], 'glass:#3a2010:.8', 16, (0, -0.09, 0.03))
        for k in range(5):
            mug(x0 + 0.3 + 0.1 * (k % 2), -3.7 - 0.1 * (k // 2), z, (WHITE, SEA, CORAL, '#f2c14e', WHITE)[k])
        with at(x0 + 0.36, -7.3, 0, 90):
            box((0, 0, 0.95), (0.72, 0.68, 1.9), SHELL, 0.02, col=True)
            box((0, -0.345, 1.28), (0.7, 0.012, 1.16), SHELL, 0.008)
            box((0, -0.345, 0.4), (0.7, 0.012, 0.54), SHELL, 0.008)
            for zz in (0.95, 0.55):
                box((0.27, -0.37, zz), (0.02, 0.03, 0.26), STEEL, 0.005)
            for k, n in enumerate(('child1', 'note2', 'child3')):
                pic(n, (-0.16 + 0.2 * (k % 2), -0.353 - 0.001 * k, 1.5 - 0.22 * k), 0.17, tilt=6 - 5 * k)
        # table
        with at(19.2, -3.6):
            box((0, 0, 0.74), (2.6, 1.05, 0.04), MAPLE, 0.014)
            for s in (-1, 1):
                tube([(s * 1.1, -0.42, 0), (s * 1.1, -0.38, 0.72), (s * 1.1, 0.38, 0.72), (s * 1.1, 0.42, 0)], 0.022, IRON, 8)
            solid((0, 0, 0.38), (2.6, 1.05, 0.76))
            for k in range(3):
                for s in (-1, 1):
                    thing('waiting-chair', -0.85 + 0.85 * k, s * 0.75, 0, 0 if s < 0 else 180)
            mug(-0.7, 0.2, 0.76, CORAL)
            mug(0.5, -0.25, 0.76)
            lathe([(0, 0.004), (0.12, 0.004), (0.17, 0.04), (0.165, 0.042), (0.115, 0.01), (0, 0.01)], 'gloss:#f7f5ee:1', 24, (0, 0, 0.76))
            for k in range(3):
                thing('croissant', -0.06 + 0.06 * k, 0.03 * (k % 2), 0.775, 50 * k, 0.8)
        table_tennis(18.6, 1.9)
        # sofas by the window
        thing('sofa', 31.15, 2.6, 0, -90)
        thing('sofa', 28.2, 6.6 - 0.5, 0, 0)
        thing('armchair', 26.1, 3.2, 0, 70)
        box((28.4, 3.4, 0.38), (1.2, 0.7, 0.04), MAPLE, 0.012)
        for s in (-1, 1):
            box((28.4 + s * 0.5, 3.4, 0.18), (0.04, 0.6, 0.36), IRON, 0.006)
        solid((28.4, 3.4, 0.2), (1.2, 0.7, 0.4))
        with at(28.2, 3.4, 0.401, 15):
            pic('sun', (0, 0, 0.002), 0.2, face='up')
        mug(28.8, 3.5, 0.4, SEA)
        with at(28.4, dy + IN + 0.06, 1.3, 180):
            screen('reef', 0, 0, 0, 1.5, stand=0)
        board(dx - IN, -7.1, 1.7, 1.9, 1.2, '-x')
        pinned(['note0', 'note2', 'child0', 'note1', 'heart', 'child2'], dx - IN, -7.1, 1.7, 1.8, 1.1, '-x', 0.3, 5)
        framed('rota', 17.2, y0, 1.75, 1.6, '+y', STEEL)
        nameplate('s_doctor', dx - IN, -3.6, '-x', 2.66, 1.0)
        nameplate('s_exit', 22.3, y0, '+y', 2.62, 0.5)
        framed('coast', x0, 2.4, 1.9, 2.4, '+x', MAPLE)
        thing('plant', 13.7, 0.2, 0, 0, 1.4)
        thing('plant', 31.1, 7.1, 0, 0, 1.4)
        thing('plant', 24.8, -7.9 - 0.1, 0, 0, 1.2)
        cooler(13.35, -1.4, 90)
        bin_(13.4, -2.0)
        thing('wall-clock', 20.0, y0 + 0.02, 2.5, 180, 1.2)
        radiator(24, y1, '-y', 1.3)
    with into('doctor_things'):
        workdesk(29.0, -4.4, 0, 91, 'chest', wide=1.9, top=MAPLE, second='records', visitor=False)
        for s in (-0.5, 0.5):
            thing('waiting-chair-teal', 29.0 + s, -3.0 - 0.3, 0, 180 + 12 * s)
        lightbox(28.4, dy - IN, '-y', ('chest', 'hand'))
        framed('eyes', dx + IN, -7.7, 1.7, 0.55, '+x', MAPLE)
        framed('staff0', 26.4, y0, 1.75, 0.45, '+y', MAPLE)
        with at(28.6, y0 + 0.24, 0, 180):
            for s in (-1, 0, 1):
                box((s * 0.98, 0, 1.05), (0.04, 0.36, 2.1), MAPLE, 0.005)
            for k in range(6):
                box((0, 0, 0.05 + k * 0.405), (1.98, 0.36, 0.035), MAPLE, 0.005)
            box((0, 0.17, 1.05), (1.98, 0.012, 2.1), 'wood:#b98a56', 0)
            r = random.Random(8)
            for j in range(5):
                u = -0.94
                while u < 0.86:
                    w, h = r.uniform(0.025, 0.06), r.uniform(0.2, 0.31)
                    if abs(u + w / 2) > 0.05 and r.random() < 0.88:
                        box((u + w / 2, -0.02, 0.07 + j * 0.405 + h / 2), (w - 0.002, 0.22, h), r.choice(('card:#c7d0c0', 'card:#c98a6a', 'card:#7fa6b0', 'card:#e3c592', 'card:#8c6f86')), 0.002)
                    u += w
            solid((0, 0, 1.05), (2.0, 0.38, 2.1))
        thing('plant', 31.2, -8.0, 0, 0, 1.2)
        bin_(30.6, -4.2)


def everything():
    sheet('hospital_signs')
    windows()
    doorways()
    for part in (lobby, waiting, emergency, imaging, corridor, ward, icu, scrub, theatre, laboratory, staff):
        part()
