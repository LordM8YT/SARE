"""The inside of Torque & Sons, in the building's own metres (see places_trade.mechanic), its floor at z = 0."""
from roomparts import *

H, LOW, RIDGE = 5.8, 3.2, 8.2        # the workshop's walls, the rooms beside it, the high edge of a roof tooth
IN = 0.08                            # half an inside wall
FAR = ('lifts', 'booth', 'roof', 'store')
HIDDEN = ('parts', 'staff', 'reception')
RUST, COAL, CHALK, PETROL, MUSTARD, STONE = '#c8481f', '#1b1d20', '#f2ecdc', '#245a66', '#e0b035', '#3d444b'
BLACK, ORANGE, YELLOW, BLUE = f'steel:{COAL}:1', f'steel:{RUST}:1', f'steel:{MUSTARD}:1', f'steel:{PETROL}:1'
ASH = 'wood:#c9a57a'
WORKS = [(1.4, f'plaster:{STONE}'), (H, 'block:#e4dfd2')]
ROOM = [(1.0, f'plaster:{PETROL}'), (LOW, 'plaster:#ece6d8')]
W, S, E, N = -31.7, -5.7, 3.7, 13.7
DIV, MID, SPLIT = -5.0, 4.0, -0.3    # workshop | reception, reception | behind it, parts | staff
TEETH = ((-32.0, -23.0), (-23.0, -14.0), (-14.0, DIV))
GATES = (-27.6, -18.6, -9.6)


def under(x):
    """How high the roof is over x."""
    a, b = next((t for t in TEETH if x <= t[1]), TEETH[-1])
    return H + (RIDGE - H) * (x - a) / (b - a)


# --- Openings ----------------------------------------------------------------------------------------------------------------

def windows():
    def high(axis, at_, c, w, look):
        opening(axis, at_, c - w / 2, c + w / 2, 3.0 - SILL, 4.6 - SILL)
        with into('frames'):
            window_in(axis, at_, c - w / 2, c + w / 2, 3.0 - SILL, 4.6 - SILL, look, 0.2, 0, BLACK)
    for x in (-8.5, -13.5, -18.5, -23.5, -28.5):
        high('y', N, x, 3.0, -1)
    for y in (8.667, 4.0, -0.667):
        high('x', W, y, 2.6, 1)
    for a, b in ((-3.0, 0.4), (7.0, 8.8)):
        opening('x', E, a, b, 1.0 - SILL, 2.6 - SILL)
        with into('frames'):
            window_in('x', E, a, b, 1.0 - SILL, 2.6 - SILL, -1, 0.2, 0.25, BLACK)
    opening('y', S, 1.0, 3.2, 1.0 - SILL, 2.6 - SILL)
    with into('frames'):
        window_in('y', S, 1.0, 3.2, 1.0 - SILL, 2.6 - SILL, 1, 0.2, 0, BLACK)
        for x in GATES:                                      # the gates stand open, their rolls above
            opening('y', S, x - 3, x + 3, 0, 4.2 - SILL)
            for s in (-1, 1):
                box((x + s * 3.02, S + 0.02, 2.05), (0.16, 0.3, 4.1), YELLOW, 0.01)
                pic('stripes', (x + s * 3.02, S + 0.1705, 1.2), 1.5, 0.12, face='+y', tilt=90)
            box((x, S + 0.32, 4.3), (6.4, 0.62, 0.62), BLACK, 0.03)
            box((x, S + 0.05, 3.98), (6.0, 0.05, 0.22), 'steel:#aab0b4:1', 0.01)
            slab(x - 3, x + 3, S - 0.3, S, 0.002, 'concrete:#8a8780', step=2)
        a, b, lo, hi = -4.4, 1.2, 0.95, 2.6                  # from the reception one sees the cars
        opening('x', DIV, a, b, lo, hi)
        for k in range(5):
            box((DIV, min(max(a + (b - a) * k / 4, a + 0.03), b - 0.03), (lo + hi) / 2), (0.2, 0.05, hi - lo), BLACK, 0.005)
        for z in (lo + 0.025, hi - 0.025):
            box((DIV, (a + b) / 2, z), (0.2, b - a, 0.05), BLACK, 0.005)
        box((DIV, (a + b) / 2, (lo + hi) / 2), (0.01, b - a, hi - lo), 'glass:#b8cdd2:.10', 0)
        solid((DIV, (a + b) / 2, (lo + hi) / 2), (0.1, b - a, hi - lo))
        a, b, lo, hi = 6.2, 9.4, 1.05, 2.5                   # the hatch of the parts store
        opening('x', DIV, a, b, lo, hi)
        for y in (a + 0.02, b - 0.02):
            box((DIV, y, (lo + hi) / 2), (0.22, 0.04, hi - lo), ASH, 0.004)
        box((DIV, (a + b) / 2, hi - 0.02), (0.22, b - a, 0.04), ASH, 0.004)
        box((DIV, (a + b) / 2, lo - 0.02), (0.62, b - a + 0.1, 0.05), ASH, 0.01)
        solid((DIV, (a + b) / 2, (lo + hi) / 2), (0.1, b - a, hi - lo))      # one hands things through, nobody climbs


def doorways():
    leaf_glass('wing_glass', 0.8, mat=BLACK)
    leaf_glass('wing_side', 1.0, mat=ORANGE)
    leaf_wood('wing_wood', 1.0, glass=False, mat=ASH)
    leaf_steel('wing_steel', 1.0, colour=PETROL)
    leaf_steel('wing_back', 0.8, colour='#4a5158')
    doorway('front', 'y', -5.85, -0.5, 1.6, 'wing_glass', 88, True, 0.3, BLACK, floor='terrazzo:#4a4d52', prompt='Open / close the doors')
    doorway('workshop', 'x', DIV, 2.4, 1.0, 'wing_side', -92, mat=BLACK, floor='concrete:#7d7b75')
    doorway('staff', 'y', MID, 2.0, 1.0, 'wing_wood', 92, mat=BLACK, floor='terrazzo:#4a4d52')
    doorway('parts', 'x', DIV, 12.4, 1.0, 'wing_steel', -92, mat=BLACK, floor='concrete:#7d7b75')
    doorway('back', 'y', 13.85, 2.0, 1.6, 'wing_back', 88, True, 0.3, 'steel:#4a5158:1', floor='concrete:#a8a49a', prompt='Open / close the doors')


# --- The hall --------------------------------------------------------------------------------------------------------------------

def hall():
    x1 = DIV - IN
    room('hall', W, S, x1, N, H, 'concrete:#8f8d87', WORKS, ceiling=None, rail=ORANGE, skirting=BLACK)
    with into('hall_shell'):
        for a, b in TEETH:
            nx, ny = 15, 40
            lo, hi = max(a, W), min(b, x1)
            xs, ys = np.linspace(lo, hi, nx + 1), np.linspace(S, N, ny + 1)
            over = lambda x: H + (RIDGE - H) * (x - a) / (b - a)
            P = [(x, y, over(x) - 0.02) for x in xs for y in ys]
            n = Vector((RIDGE - H, 0, -(b - a))).normalized()
            emit(P, [tuple(n)] * len(P), [[i * (ny + 1) + j, i * (ny + 1) + j + 1, (i + 1) * (ny + 1) + j + 1, (i + 1) * (ny + 1) + j] for i in range(nx) for j in range(ny)], 'smooth:#dcd8cc:1')
            for y, look in ((S, 1), (N, -1)):                # the end walls follow the teeth
                P, F = [], []
                for x in xs:
                    P += [(x, y, H + (over(x) - H) * k / 4) for k in range(5)]
                for i in range(nx):
                    for k in range(4):
                        q = [i * 5 + k, (i + 1) * 5 + k, (i + 1) * 5 + k + 1, i * 5 + k + 1]
                        F.append(q if look < 0 else q[::-1])
                emit(P, [(0, look, 0)] * len(P), F, 'block:#e4dfd2')
    with into('roof'):
        for a, b in TEETH:
            for y in np.linspace(S + 1.6, N - 1.6, 6):       # rafters, and the lattice that carries them
                L = math.hypot(b - a, RIDGE - H)
                with at(m=Matrix.Translation(((a + b) / 2, y, (H + RIDGE) / 2 - 0.12)) @ Matrix.Rotation(-math.atan2(RIDGE - H, b - a), 4, 'Y')):
                    box((0, 0, 0), (L - 0.3, 0.1, 0.18), ORANGE, 0)
                    box((0, 0, -0.09), (L - 0.3, 0.18, 0.02), ORANGE, 0)
            for x in np.linspace(a + 1.2, b - 0.8, 6):       # purlins
                box((x, (S + N) / 2, under(x) - 0.06), (0.06, N - S, 0.08), 'steel:#b9b5a9:1', 0)
            if b < DIV - 1:
                truss(b)
            for z in (H + 0.32, RIDGE - 0.08):               # the frame of the north light
                box((b, (S + N) / 2, z), (0.12, N - S, 0.1), BLACK, 0)
        for x in GATES[1:]:                                  # air, from the compressor to every bay
            tube([(x + 4.5 - 0.35, N - 0.12, 2.0), (x + 4.5 - 0.35, N - 0.12, 4.9), (x + 4.5 - 0.35, S + 1.0, 4.9)], 0.03, f'steel:{PETROL}:1', 8)
        tube([(W + 0.12, N - 1.0, 1.9), (W + 0.12, N - 1.0, 4.85), (W + 0.12, N - 0.14, 4.85), (x1 - 0.2, N - 0.14, 4.85)], 0.035, f'steel:{PETROL}:1', 8)
        duct(-20.0, 11.2)
    with into('roof_lights'):
        for x in GATES:
            for y in (-2.9, 0.9, 5.3, 9.7):
                for s in (-1.9, 1.9):
                    tube_lamp(x + s, y, 5.0, under(x + s) - 0.1, 90, 2.4, 105)
            lamp(f'bay_{x}', (x, 3.0, 4.6), '#fff4e4', 11, 0.6, 0)


def truss(x):
    """A lattice girder across the hall, on two columns."""
    top, low = H - 0.06, H - 0.75
    for z in (top, low):
        box((x, (S + N) / 2, z), (0.16, N - S, 0.1), ORANGE, 0)
    n = 14
    for k in range(n):
        a, b = S + 0.1 + (N - S - 0.2) * k / n, S + 0.1 + (N - S - 0.2) * (k + 1) / n
        z0, z1 = (low, top) if k % 2 else (top, low)
        L = math.hypot(b - a, z1 - z0)
        with at(m=Matrix.Translation((x, (a + b) / 2, (z0 + z1) / 2)) @ Matrix.Rotation(math.atan2(z1 - z0, b - a), 4, 'X')):
            box((0, 0, 0), (0.06, L, 0.06), ORANGE, 0)
    for y in (S + 0.16, N - 0.16):
        box((x, y, low / 2), (0.05, 0.28, low), ORANGE, 0)
        for s in (-1, 1):
            box((x + s * 0.12, y, low / 2), (0.03, 0.3, low), ORANGE, 0.004)
        box((x, y, 0.02), (0.42, 0.42, 0.04), BLACK, 0.005)
        solid((x, y, low / 2), (0.28, 0.3, low))


def duct(x, y):
    """The big round pipe that takes the fumes out."""
    m = 'metal:#b9bfc4:1'
    tube([(W + 0.1, y, 4.45), (-6.0, y, 4.45)], 0.2, m, 18)
    for k in range(10):
        cyl((W + 1.6 + 2.6 * k, y, 4.45), 0.215, 0.05, m, 'x', 20)
        if k % 2:
            tube([(W + 1.6 + 2.6 * k, y, 4.6), (W + 1.6 + 2.6 * k, y, under(W + 1.6 + 2.6 * k))], 0.006, DARK, 5)
    for x in GATES[1:]:                                      # a hose for the exhaust at each bay
        tube([(x + 2.6, y, 4.3), (x + 2.6, y, 3.4), (x + 2.6, y - 0.05, 2.4), (x + 2.62, y - 0.25, 1.7), (x + 2.6, y - 0.12, 1.25)], 0.055, RUBBER, 12)
        lathe([(0.05, 0), (0.09, -0.16), (0.08, -0.16), (0.04, 0)], ORANGE, 14, (x + 2.6, y - 0.12, 1.28))


def markings():
    with into('lines'):
        y = f'smooth:{MUSTARD}:1'
        for x in GATES:
            for s in (-1, 1):
                flat([(x + s * 3.6 - 0.05, S + 0.1), (x + s * 3.6 + 0.05, S + 0.1), (x + s * 3.6 + 0.05, 9.4), (x + s * 3.6 - 0.05, 9.4)], 0.004, y)
        for k, x in enumerate(GATES):
            pic(f'bay{k + 1}', (x, -4.5, 0.004), 1.1, face='up')
        flat([(W + 0.6, 9.4), (DIV - 0.5, 9.4), (DIV - 0.5, 9.5), (W + 0.6, 9.5)], 0.004, y)
        r = random.Random(4)
        for x, v, s in ((-17.6, 2.2, 0.5), (-19.6, 6.8, 0.35), (-10.9, 8.6, 0.42), (-12.4, -2.8, 0.3), (-26.4, -3.2, 0.36), (-21.8, 0.6, 0.28)):    # years of oil
            q = [(x + s * r.uniform(0.75, 1.1) * math.cos(math.tau * k / 14), v + s * r.uniform(0.6, 0.9) * math.sin(math.tau * k / 14)) for k in range(14)]
            flat(q, 0.003, 'smooth:#6f6c66:1')


# --- Bays ------------------------------------------------------------------------------------------------------------------------

def paint_booth(x):
    """A bright box to spray cars in, open towards its gate."""
    x0, x1, y0, y1, h = x - 3.35, x + 3.35, 0.2, 8.6, 3.1
    white = 'smooth:#eceeed:1'
    with into('booth'):
        for a, s in ((x0, 1), (x1, -1)):
            wall('x', a, y0, y1, 0, h, white, s, step=0.42, thick=0.1)
            wall('x', a - s * 0.1, y0, y1, 0, h, f'smooth:{RUST}:1', -s, step=0.6, col=False)
            box((a - s * 0.05, y0, h / 2), (0.16, 0.1, h), BLACK, 0.006)
            for k in range(3):                               # lights in the walls
                y = y0 + 1.5 + 2.7 * k
                box((a + s * 0.02, y, 1.75), (0.05, 1.9, 0.5), BLACK, 0.006)
                box((a + s * 0.047, y, 1.75), (0.006, 1.8, 0.4), GLOW, 0)
        wall('y', y1, x0, x1, 0, h, white, -1, step=0.42, thick=0.1)
        wall('y', y1 + 0.1, x0, x1, 0, h, f'smooth:{RUST}:1', 1, step=0.6, col=False)
        slab(x0, x1, y0, y1, h, white, -1, step=0.6)
        slab(x0 - 0.1, x1 + 0.1, y0, y1 + 0.1, h + 0.06, 'steel:#8b9296:1', 1, step=0.8)
        slab(x0, x1, y0, y1, 0.006, 'smooth:#c9cdcc:1', 1, step=0.6, col=False)
        box((x, y0, h - 0.02), (x1 - x0 + 0.2, 0.14, 0.24), BLACK, 0.008)
        for k in range(9):                                   # strips of soft plastic, drawn aside
            for s in (-1, 1):
                box((x + s * (3.2 - 0.09 * k), y0 + 0.03 * (k % 2), 1.5), (0.16, 0.008, 2.86), 'glass:#e8d9a0:.32', 0, rot=(0, 0, 24 * s))
        for s in (-1, 1):                                    # grates that draw the mist away
            for k in range(30):
                box((x + s * 2.1, y0 + 0.5 + 0.25 * k, 0.014), (0.6, 0.03, 0.02), 'steel:#6d7478:1', 0)
            flat([(x + s * 2.1 - 0.32, y0 + 0.36), (x + s * 2.1 + 0.32, y0 + 0.36), (x + s * 2.1 + 0.32, y1 - 0.4), (x + s * 2.1 - 0.32, y1 - 0.4)], 0.008, DARK)
        nameplate('s_paint', x, y0 - 0.07, '-y', h + 0.32, 1.5)
        cyl((x - 1.4, 6.6, h + 0.75), 0.5, 1.4, 'metal:#b9bfc4:1', seg=24)      # its own fan, up on the roof
        box((x + 1.2, 6.4, h + 0.5), (1.5, 1.2, 0.86), 'steel:#8b9296:1', 0.02)
        tube([(x - 1.4, 6.6, h + 1.3), (x - 1.4, 6.6, 5.4), (W + 0.05, 6.6, 5.4)], 0.24, 'metal:#b9bfc4:1', 18)
    with into('booth_lights'):
        for s in (-1.9, 1.9):
            for y in (2.0, 4.6, 7.2):
                panel(x + s, y, h - 0.001, 90, 1.8, 0.5, 80)
        lamp('booth', (x, 4.4, h - 0.4), '#f4f8ff', 6, 0.7, 0)
    thing('compact#9fa3a5', x, 4.6, 0.01, 0)
    with into('booth_things'):
        with at(x - 2.55, 7.7, 0, 35):                         # the gun on its stand, with the paint
            box((0, 0, 0.45), (0.5, 0.4, 0.9), ORANGE, 0.01, col=True)
            for k, c in enumerate((RUST, MUSTARD, PETROL)):
                lathe([(0, 0), (0.07, 0), (0.07, 0.17), (0.06, 0.18), (0, 0.18)], f'gloss:{c}:1', 16, (-0.15 + 0.15 * k, 0.05, 0.9))
            cyl((0, -0.12, 0.96), 0.018, 0.16, CHROME, 'x', 10)
            lathe([(0, 0), (0.05, 0.02), (0.055, 0.12), (0.03, 0.13), (0, 0.13)], CHROME, 14, (0.03, -0.12, 0.98))
            tube([(-0.08, -0.12, 0.95), (-0.1, -0.16, 0.85), (-0.3, -0.25, 0.3), (-0.5, -0.1, 0.03), (-0.9, 0.2, 0.03)], 0.01, f'cloth:{RUST}', 6)
        thing('wet-floor-sign', x + 2.6, -0.3, 0, 20)


def lift(x, y, high):
    """Two posts that hold a car up by its sills."""
    with into('lifts'):
        for s in (-1, 1):
            u = x + s * 1.72
            box((u, y, 0.012), (0.62, 0.9, 0.024), BLACK, 0.004)
            box((u + s * 0.13, y, 2.1), (0.05, 0.42, 4.2), ORANGE, 0.008)
            for q in (-1, 1):
                box((u, y + q * 0.19, 2.1), (0.26, 0.045, 4.2), ORANGE, 0.008)
            box((u - s * 0.02, y, high - 0.05), (0.24, 0.3, 0.8), YELLOW, 0.01)
            cyl((u + s * 0.06, y, 2.1), 0.03, 4.0, CHROME, seg=12)
            pic('stripes', (u, y - 0.2135, 1.0), 1.4, 0.14, face='-y', tilt=90)
            pic('stripes', (u, y + 0.2135, 1.0), 1.4, 0.14, face='+y', tilt=90)
            for q in (-1, 1):                                # arms under the car
                a = math.atan2(q * 0.95, -s * 0.72)
                with at(u - s * 0.1, y + q * 0.1, high - 0.4, math.degrees(a)):
                    box((0.55, 0, 0.0), (1.1, 0.1, 0.09), YELLOW, 0.006)
                    cyl((1.06, 0, 0.08), 0.06, 0.1, RUBBER, seg=16)
            solid((u, y, 2.1), (0.34, 0.5, 4.2))
        box((x, y, 4.22), (3.9, 0.3, 0.14), ORANGE, 0.008)
        with at(x - 1.72, y - 0.24, 1.9):                      # the box one runs it from
            box((0, 0, 0), (0.18, 0.09, 0.3), DARK, 0.008)
            for k, c in enumerate(('glow:#58c86a', 'glow:#e0b035', 'glow:#e0452c')):
                cyl((0, -0.05, 0.08 - 0.08 * k), 0.022, 0.02, c, 'y', 14, 0)
    thing('suv#b08a5c', x, y + 0.1, high - 0.42, 180)


def pit(x):
    """A pit under a grating, lit from below, and the car that stands over it."""
    y0, y1 = -0.6, 8.0
    with into('lifts'):
        flat([(x - 0.62, y0), (x + 0.62, y0), (x + 0.62, y1), (x - 0.62, y1)], 0.003, 'smooth:#141618:1')
        for s in (-1, 1):
            box((x + s * 0.7, (y0 + y1) / 2, 0.012), (0.16, y1 - y0 + 0.3, 0.024), YELLOW, 0.004)
            box((x + s * 0.5, (y0 + y1) / 2, 0.006), (0.05, y1 - y0 - 0.4, 0.008), 'glow:#ffe2a8', 0)
        for y in (y0 - 0.07, y1 + 0.07):
            box((x, y, 0.012), (1.24, 0.16, 0.024), YELLOW, 0.004)
        for k in range(44):
            box((x, y0 + 0.1 + (y1 - y0 - 0.2) * k / 43, 0.016), (1.24, 0.025, 0.016), 'steel:#7b8387:1', 0)
        for u in (-0.3, 0.0, 0.3):
            box((x + u, (y0 + y1) / 2, 0.017), (0.02, y1 - y0, 0.014), 'steel:#7b8387:1', 0)
    thing('sports#e0a93a', x, 3.6, 0.03, 0)
    with into('works'):
        for s in (-1, 1):                                    # stops before its wheels
            box((x + s * 0.8, 6.95, 0.07), (0.34, 0.14, 0.13), YELLOW, 0.02)
        jack(x - 2.2, 0.3, -50)


# --- Things of a workshop ----------------------------------------------------------------------------------------------------------

def jack(x, y, turn=0):
    """A trolley jack."""
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * 0.14, 0, 0.1), (0.025, 0.62, 0.11), ORANGE, 0.008)
            for v in (-0.27, 0.27):
                cyl((s * 0.17, v, 0.05), 0.05, 0.04, DARK, 'x', 16)
        box((0, -0.05, 0.16), (0.1, 0.5, 0.05), DARK, 0.006, rot=(10, 0, 0))
        cyl((0, 0.18, 0.24), 0.06, 0.03, CHROME, seg=18)
        tube([(0, -0.28, 0.14), (0, -0.62, 0.6), (0, -0.86, 0.94)], 0.016, CHROME, 8)
        cyl((0, -0.9, 0.99), 0.024, 0.16, RUBBER, 'x', 12)


def tool_chest(x, y, turn=0, colour=RUST, seed=1, wide=0.9):
    """A tool trolley with many drawers, one left open."""
    r = random.Random(seed)
    m = f'gloss:{colour}:1'
    with at(x, y, 0, turn):
        for s in (-1, 1):
            for v in (-0.17, 0.17):
                cyl((s * (wide / 2 - 0.08), v, 0.06), 0.06, 0.04, DARK, 'x', 16)
        box((0, 0, 0.53), (wide, 0.5, 0.8), m, 0.012)
        box((0, 0, 0.945), (wide + 0.03, 0.53, 0.03), RUBBER, 0.008)
        z, wide_open = 0.17, r.randrange(1, 4)
        for k, h in enumerate((0.2, 0.15, 0.13, 0.1, 0.09, 0.07)):
            out = 0.26 if k == wide_open else 0.0
            box((0, -0.256 - out / 2, z + h / 2), (wide - 0.07, 0.014 + out, h - 0.012), m, 0.004)
            box((0, -0.27 - out, z + h - 0.025), (wide - 0.12, 0.016, 0.014), CHROME, 0.003)
            if out:
                box((0, -0.256 - out / 2, z + h - 0.004), (wide - 0.1, out - 0.03, 0.004), DARK, 0)
                for j in range(8):
                    spanner(-wide / 2 + 0.1 + (wide - 0.2) * j / 7, -0.38, z + h + 0.002, 0.13 + 0.012 * j, 90)
            z += h
        tube([(wide / 2 + 0.01, -0.2, 0.86), (wide / 2 + 0.07, -0.2, 0.88), (wide / 2 + 0.07, 0.2, 0.88), (wide / 2 + 0.01, 0.2, 0.86)], 0.012, CHROME, 8)
        for k in range(r.randint(3, 5)):                     # left lying on top
            spanner(r.uniform(-wide / 3, wide / 3), r.uniform(-0.16, 0.16), 0.962, r.uniform(0.16, 0.3), r.uniform(0, 180))
        solid((0, 0, 0.48), (wide, 0.52, 0.96))


def spanner(x, y, z, long, turn=0, flat_=True):
    """A ring spanner lying on z, or with flat_=False hanging by its ring on a wall at y (long is down)."""
    m = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, 'Z')
    if not flat_:
        m = Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(90), 4, 'X') @ Matrix.Rotation(math.radians(-90), 4, 'Z')
    with at(m=m):
        r = 0.018 + long * 0.045
        box((long * 0.02, 0, 0.004), (long * 0.82, r * 0.8, 0.007), CHROME, 0.002)
        lathe([(r * 0.55, 0), (r * 1.1, 0), (r * 1.1, 0.012), (r * 0.55, 0.012)], CHROME, 12, (-long * 0.45, 0, 0))
        for s in (-1, 1):
            box((long * 0.46, s * r * 0.62, 0.005), (r * 1.7, r * 0.5, 0.009), CHROME, 0.002, rot=(0, 0, 10 * s))


def tool_wall(x, y, z, w, h, face='-y'):
    """A board with every tool on its hook."""
    with at(x, y, z, FACE[face]):
        box((0, -0.012, 0), (w, 0.024, h), f'smooth:{PETROL}:1', 0.004)
        for s in (-1, 1):
            box((s * w / 2, -0.016, 0), (0.03, 0.034, h + 0.03), BLACK, 0.004)
            box((0, -0.016, s * h / 2), (w, 0.034, 0.03), BLACK, 0.004)
        n = int(w * 0.42 / 0.085)
        for k in range(n):                                   # spanners by size
            spanner(-w / 2 + 0.1 + 0.085 * k, -0.026, h / 2 - 0.26, 0.14 + 0.021 * k, flat_=False)
        for k in range(7):                                   # screwdrivers
            u = -w / 2 + 0.1 + 0.1 * k
            cyl((u, -0.05, -h / 2 + 0.42), 0.018, 0.12, f'gloss:{(RUST, MUSTARD, "#2458a0")[k % 3]}:1', seg=10)
            cyl((u, -0.05, -h / 2 + 0.27), 0.005, 0.18, CHROME, seg=8)
            box((u, -0.035, -h / 2 + 0.37), (0.05, 0.05, 0.008), BLACK, 0)
        for k, (long, head) in enumerate(((0.32, 0.12), (0.36, 0.14), (0.4, 0.17))):      # hammers
            u = w * 0.03 + 0.2 * k
            cyl((u, -0.045, h / 2 - 0.12 - long / 2), 0.014, long, ASH, seg=10)
            box((u, -0.045, h / 2 - 0.13), (head, 0.04, 0.045), IRON, 0.008)
        for k in range(3):                                   # pliers
            u = w * 0.03 + 0.17 * k
            for s in (-1, 1):
                tube([(u - s * 0.012, -0.04, -h / 2 + 0.47), (u + s * 0.01, -0.04, -h / 2 + 0.4), (u + s * 0.045, -0.04, -h / 2 + 0.3), (u + s * 0.03, -0.04, -h / 2 + 0.2)], 0.011, (f'gloss:{RUST}:1', f'gloss:{MUSTARD}:1')[k % 2], 6)
        u = w / 2 - 0.42                                     # a saw, and pulleys for belts
        box((u, -0.04, h / 2 - 0.2), (0.5, 0.006, 0.09), CHROME, 0.001, rot=(0, 5, 0))
        box((u + 0.28, -0.045, h / 2 - 0.22), (0.1, 0.03, 0.14), ASH, 0.012)
        for k in range(4):
            r = 0.09 + 0.012 * k
            tube([(u - 0.16 + 0.13 * k + 0.5 * r * math.cos(a), -0.04 - 0.004 * k, -0.12 + 1.5 * r * math.sin(a)) for a in np.linspace(0, math.tau, 21)], 0.008, RUBBER, 6)


def workbench(x, y, turn=0, wide=3.2, vise=True, seed=1):
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, 0, 0.9), (wide, 0.72, 0.07), 'wood:#a87c4f', 0.01)
        for s in (-1, 1):
            box((s * (wide / 2 - 0.06), 0, 0.43), (0.08, 0.64, 0.86), IRON, 0.006)
        box((0, 0.02, 0.22), (wide - 0.2, 0.56, 0.03), 'steel:#6d7780:1', 0.004)
        for k in range(3):                                   # a block of drawers under it
            box((-wide / 2 + 0.42, -0.02, 0.32 + 0.18 * k), (0.56, 0.6, 0.17), ORANGE, 0.006)
            box((-wide / 2 + 0.42, -0.33, 0.36 + 0.18 * k), (0.3, 0.02, 0.016), CHROME, 0.003)
        solid((0, 0, 0.47), (wide, 0.72, 0.94))
        if vise:
            with at(wide / 2 - 0.35, -0.2, 0.935):
                cyl((0, 0, 0.03), 0.09, 0.06, BLUE, seg=20)
                box((0, 0.03, 0.12), (0.15, 0.14, 0.13), BLUE, 0.012)
                box((0, -0.13, 0.12), (0.15, 0.07, 0.13), BLUE, 0.012)
                cyl((0, -0.12, 0.09), 0.016, 0.34, CHROME, 'y', 12)
                cyl((0, -0.29, 0.09), 0.009, 0.24, CHROME, 'x', 8)
        for k in range(4):                                   # small boxes for screws
            u = -0.35 + 0.17 * k
            box((u, 0.22, 0.99), (0.15, 0.2, 0.1), f'smooth:{(MUSTARD, RUST, "#2458a0")[k % 3]}:1', 0.012)
            box((u, 0.22, 1.042), (0.12, 0.17, 0.004), 'metal:#8a9096:1', 0)
        for k in range(3):
            spanner(r.uniform(-wide / 2 + 0.3, 0.5), r.uniform(-0.25, 0.0), 0.937, r.uniform(0.18, 0.3), r.uniform(0, 180))
        for k in range(3):
            lathe([(0, 0), (0.035, 0), (0.035, 0.17), (0.014, 0.2), (0.014, 0.23), (0, 0.23)], f'gloss:{("#2458a0", MUSTARD, RUST)[k]}:1', 14, (-wide / 2 + 0.2 + 0.1 * k, 0.22, 0.935))
        box((wide / 2 - 0.85, 0.05, 0.955), (0.3, 0.22, 0.04), 'cloth:#8a4a3a', 0.015, rot=(0, 0, 14))


def crane(x, y, turn=0):
    """An engine hanging in a workshop crane."""
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * 0.34, -0.5, 0.12), (0.08, 1.7, 0.09), BLUE, 0.008, rot=(0, 0, s * -4))
            for v in (-1.28, 0.3):
                cyl((s * (0.34 + 0.05 * (v < 0)), v, 0.06), 0.06, 0.05, DARK, 'x', 16)
        box((0, 0.3, 0.12), (0.76, 0.1, 0.09), BLUE, 0.008)
        box((0, 0.3, 0.9), (0.1, 0.12, 1.5), BLUE, 0.008)
        box((0, -0.34, 1.86), (0.09, 1.5, 0.1), BLUE, 0.008, rot=(-9, 0, 0))
        tube([(0, 0.24, 0.8), (0, -0.05, 1.3)], 0.045, DARK, 14)
        tube([(0, -0.05, 1.3), (0, -0.26, 1.78)], 0.024, CHROME, 12)
        tube([(0, -1.02, 1.93), (0, -1.02, 1.7)], 0.012, CHROME, 8)
        for s in (-1, 1):
            tube([(0, -1.02, 1.72), (s * 0.34, -1.02, 1.32)], 0.01, CHROME, 6)
        with at(0, -1.02, 0.16):
            engine_block(f'gloss:{PETROL}:1')
        solid((0, 0.1, 0.5), (0.8, 0.6, 1.0))
        solid((0, -1.02, 0.95), (1.1, 0.8, 0.9))


def tyre_machine(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.3), (0.75, 0.75, 0.6), ORANGE, 0.02, col=True)
        cyl((0, -0.02, 0.64), 0.3, 0.08, CHROME, seg=28)
        for k in range(4):
            with at(0, -0.02, 0.69, 90 * k + 20):
                box((0.2, 0, 0.0), (0.12, 0.07, 0.05), DARK, 0.008)
        box((0, 0.42, 0.85), (0.16, 0.16, 1.7), ORANGE, 0.01)
        box((0, 0.2, 1.6), (0.1, 0.56, 0.1), ORANGE, 0.01)
        cyl((0, -0.03, 1.35), 0.022, 0.6, CHROME, seg=12)
        for k in range(3):
            box((-0.24 + 0.24 * k, -0.42, 0.1), (0.14, 0.14, 0.03), DARK, 0.006, rot=(12, 0, 0))
        with at(m=Matrix.Translation((0, -0.02, 0.72))):       # a tyre half on
            lathe([(0.2, 0.01), (0.31, 0.0), (0.335, 0.03), (0.335, 0.19), (0.31, 0.22), (0.2, 0.21), (0.19, 0.11), (0.2, 0.01)], RUBBER, 28)
        solid((0, 0.3, 1.0), (0.4, 0.5, 2.0))


def balancer(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0.1, 0.42), (0.9, 0.5, 0.84), 'gloss:#d8dcdf:1', 0.03, col=True)
        with at(0, 0.24, 0.84, 0):
            screen('scan', 0, 0, 0, 0.5, stand=0.1, tilt=-12)
        cyl((0.56, 0.05, 0.62), 0.03, 0.4, CHROME, 'x', 14)
        rim((0.62, 0.05, 0.62), 0.33, 1, '+x', cap=f'gloss:{RUST}:1')
        tube([(0.42, 0.34, 0.8), (0.62, 0.42, 1.02), (0.85, 0.1, 1.06), (0.85, -0.25, 0.9)], 0.02, DARK, 8)


def tyre_rack(x, y, turn=0, wide=2.6):
    """Tyres standing on two bars, on three floors."""
    r = random.Random(8)
    with at(x, y, 0, turn):
        for s in (-1, 1):
            for v in (-0.24, 0.24):
                box((s * wide / 2, v, 1.25), (0.05, 0.05, 2.5), BLUE, 0.004)
        for z in (0.2, 1.0, 1.8):
            for v in (-0.17, 0.17):
                cyl((0, v, z), 0.02, wide, BLUE, 'x', 10)
            u = -wide / 2 + 0.17
            while u < wide / 2 - 0.12:
                q = r.uniform(0.31, 0.345)
                with at(m=Matrix.Translation((u, 0, z + q - 0.035)) @ Matrix.Rotation(math.radians(90), 4, 'Y')):
                    lathe([(q * 0.6, -0.1), (q * 0.93, -0.105), (q, -0.075), (q, 0.075), (q * 0.93, 0.105), (q * 0.6, 0.1), (q * 0.57, 0), (q * 0.6, -0.1)], RUBBER, 24)
                u += 0.235
        solid((0, 0, 1.25), (wide, 0.7, 2.5))


def compressor(x, y, turn=0):
    with at(x, y, 0, turn):
        for v in (-0.55, 0.55):
            box((v, 0, 0.1), (0.05, 0.4, 0.2), DARK, 0.004)
        lathe([(0, -0.8), (0.14, -0.78), (0.25, -0.68), (0.27, -0.58), (0.27, 0.58), (0.25, 0.68), (0.14, 0.78), (0, 0.8)], ORANGE, 26, (0, 0, 0.45), axis='x')
        box((-0.05, 0, 0.75), (0.9, 0.36, 0.03), DARK, 0.004)
        cyl((-0.3, 0, 0.92), 0.13, 0.36, BLUE, 'x', 20)
        for s in (-1, 1):
            cyl((0.2, s * 0.09, 0.98), 0.075, 0.26, 'metal:#aab0b5:1', seg=16, rot=(s * -24, 0, 0))
        cyl((0.2, 0, 0.84), 0.12, 0.2, IRON, 'x', 18)
        disc('gauge', (0.52, -0.2, 0.82), 0.06, thick=0.03, edge=BRASS, seg=20)
        solid((0, 0, 0.6), (1.7, 0.6, 1.2))


def drums(x, y, turn=0):
    """Barrels on a tray, one with a pump."""
    with at(x, y, 0, turn):
        box((0, 0, 0.07), (1.3, 0.75, 0.14), YELLOW, 0.01)
        for s, c in ((-1, RUST), (1, PETROL)):
            lathe([(0, 0), (0.285, 0), (0.295, 0.02), (0.285, 0.04), (0.285, 0.28), (0.298, 0.3), (0.285, 0.32), (0.285, 0.57), (0.298, 0.59), (0.285, 0.61), (0.285, 0.85), (0.295, 0.87), (0.28, 0.88), (0.27, 0.86), (0, 0.86)],
                  f'gloss:{c}:1', 28, (s * 0.31, 0, 0.14))
        pic('drum', (-0.31, -0.297, 0.6), 0.36, bend=0)
        cyl((0.36, 0.05, 1.2), 0.03, 0.5, CHROME, seg=12)
        tube([(0.36, 0.05, 1.42), (0.36, -0.2, 1.46), (0.36, -0.36, 1.3)], 0.018, CHROME, 8)
        solid((0, 0, 0.5), (1.3, 0.75, 1.0))


def welder(x, y, turn=0):
    """Two bottles of gas on a trolley, and the mask over one of them."""
    with at(x, y, 0, turn):
        box((0, 0, 0.09), (0.6, 0.36, 0.03), DARK, 0.004)
        for s, c, h in ((-1, '#2f5a8a', 1.3), (1, '#8a2f28', 1.1)):
            lathe([(0, 0), (0.11, 0), (0.115, 0.02), (0.115, h - 0.14), (0.08, h - 0.04), (0.035, h), (0.035, h + 0.05), (0, h + 0.05)], f'gloss:{c}:1', 20, (s * 0.14, 0, 0.11))
            cyl((s * 0.14, 0, h + 0.2), 0.03, 0.08, BRASS, seg=12)
            cyl((s * 0.14, -0.06, h + 0.2), 0.032, 0.03, CHROME, 'y', 16)
            tube([(s * 0.14, -0.05, h + 0.16), (s * 0.3, -0.2, h - 0.2), (s * 0.24, -0.25, 0.7), (0.0, -0.28, 0.45), (0.1, -0.28, 0.9)], 0.009, f'cloth:{c}', 6)
            cyl((s * 0.32, 0.1, 0.1), 0.1, 0.05, DARK, 'x', 18)
        tube([(-0.24, 0.16, 0.1), (-0.24, 0.2, 1.1), (0.24, 0.2, 1.1), (0.24, 0.16, 0.1)], 0.014, CHROME, 8)
        solid((0, 0, 0.7), (0.65, 0.45, 1.4))


def reel(x, y, z, face, colour=RUST):
    """A hose on a drum on the wall."""
    with at(x, y, z, FACE[face]):
        box((0, -0.05, 0), (0.12, 0.1, 0.3), DARK, 0.006)
        cyl((0, -0.2, 0), 0.24, 0.02, ORANGE, 'y', 28)
        cyl((0, -0.06, 0), 0.24, 0.02, ORANGE, 'y', 28)
        for k in range(4):
            tube([(0.17 * math.cos(a), -0.085 - 0.03 * k, 0.17 * math.sin(a)) for a in np.linspace(0, math.tau, 21)], 0.018, f'cloth:{colour}', 6)
        tube([(0.17, -0.13, 0), (0.18, -0.14, -0.5), (0.1, -0.16, -0.9), (0.02, -0.14, -0.6)], 0.014, f'cloth:{colour}', 6)


def works():
    """What stands along the walls of the hall."""
    x1 = DIV - IN
    with into('works'):
        workbench(-28.4, N - 0.42, 0, 3.4, seed=1)
        tool_wall(-28.4, N, 1.85, 3.0, 1.3)
        workbench(-18.4, N - 0.42, 0, 4.0, seed=2)
        tool_wall(-18.4, N, 1.85, 3.4, 1.3)
        with at(-19.3, N - 0.35, 0.935, 0):
            screen('scan', 0, 0, 0, 0.5, tilt=-6)
        tool_chest(-25.4, N - 0.3, 0, RUST, 1)
        tool_chest(-15.1, 1.2, -90, RUST, 2)
        tool_chest(-13.0, N - 0.3, 0, PETROL, 3, 1.1)
        tool_chest(-6.0, -1.6, -90, MUSTARD, 5)
        crane(-21.7, 12.6, 0)
        tyre_machine(-11.3, N - 0.75, 0)
        balancer(-9.4, N - 0.5, 0)
        tyre_rack(-6.6, N - 0.4, 0, 2.4)
        compressor(W + 0.42, 11.6, 90)
        drums(-23.0, 1.0, 90)
        welder(-15.1, 11.0, -160)
        for k in range(3):
            tyre_pile(-14.8 + 0.76 * k, -5.0, (4, 5, 2)[k])
        tyre_pile(-23.1, -4.6, 4)
        for k in range(4):                                   # wheels for sale, over the hatch and beside it
            rim((x1, 4.1, 0.6 + 0.78 * k), 0.36, k, '-x', k % 2 == 0, f'gloss:{RUST}:1')
        reel(x1, 10.6, 2.0, '-x')
        reel(-23.0 + 0.02, S + 0.33, 2.2, '+y')
        reel(-14.0, N - 0.33, 2.6, '-y', PETROL)
        framed('ad_tyres', -10.4, N, 2.05, 0.95, '-y', BLACK, 0.03)
        framed('safety', -24.0, N, 1.95, 0.75, '-y', BLACK, 0.03)
        framed('ad_oil', x1, -5.05, 1.9, 0.85, '-x', BLACK, 0.03)
        framed('calendar', -25.4, N, 1.75, 0.5, '-y', ASH, 0.02)
        nameplate('s_office', x1, 2.4, '-x', 2.62, 1.1)
        nameplate('s_parts', x1, 7.8, '-x', 2.75, 1.4)
        nameplate('s_parts', x1, 12.4, '-x', 2.62, 0.9)
        extinguisher(x1, 1.55, 0.75, '-x')
        extinguisher(-23.0 + 0.5, S, 0.75, '+y')
        camera(W + 0.05, S + 0.3, 4.6, '+x', 40)
        bin_(-16.0, N - 0.3, 0.2, 0.7, ORANGE)
        for k in range(3):                                   # exhaust pipes hung up on the wall
            z = 3.05 + 0.24 * k
            tube([(x1 - 0.12, 4.9, z), (x1 - 0.12, 8.6 - 0.4 * k, z), (x1 - 0.12, 9.6, z + 0.08), (x1 - 0.12, 11.4 - 0.3 * k, z + 0.08)], 0.035, 'metal:#b98f62:1', 10)
            cyl((x1 - 0.12, 7.0 + 0.5 * k, z), 0.09, 0.7, 'metal:#aab0b5:1', 'y', 18)
        for y in (5.4, 9.0):
            box((x1 - 0.08, y, 3.3), (0.16, 0.04, 0.8), BLACK, 0.004)
        with at(-11.9, -1.9, 0, 30):                           # a creeper to lie on
            box((0, 0, 0.09), (0.42, 1.0, 0.03), f'cloth:{PETROL}', 0.01)
            box((0, 0.42, 0.13), (0.34, 0.16, 0.05), f'cloth:{RUST}', 0.02)
            for s in (-1, 1):
                for v in (-0.42, 0, 0.42):
                    cyl((s * 0.18, v, 0.035), 0.035, 0.025, DARK, 'x', 12)
        tyre_pile(-20.9, 0.4, 2)                              # wheels off the car on the lift
    for k in range(2):
        thing('cardboard-box', -30.9 + 0.55 * k, 10.0 - 0.1 * k, 0, 12 - 30 * k)
    thing('cardboard-box', -30.7, 10.0, 0.3, -8)
    thing('mop-bucket', -16.6, N - 0.35, 0, 30)
    thing('office-chair', -17.6, 12.2, 0, 150)
    thing('wall-clock', x1 - 0.03, -0.6, 3.4, -90)
    with into('works'):
        solid((-30.7, 9.95, 0.3), (1.1, 0.5, 0.6))


# --- Beside the hall -------------------------------------------------------------------------------------------------------------------

def reception():
    x0, y0, x1, y1 = DIV + IN, S, E, MID - IN
    room('reception', x0, y0, x1, y1, LOW, 'terrazzo:#b8b1a2', ROOM, rail=ORANGE, skirting=BLACK)
    panels(LOW, 'reception', (-2.8, 1.6), (-3.6, -0.6, 2.4), lamps=((-0.6, -3.0), (-0.6, 1.6)))
    with into('reception'):
        L, y = 4.4, 0.6                                      # the counter, x -2.9 to 1.5
        with at(-0.7, y, 0):
            box((0, 0, 0.55), (L, 0.5, 1.02), f'gloss:{RUST}:1', 0.01)
            for k in range(11):
                box((-L / 2 + 0.2 + 0.4 * k, -0.256, 0.55), (0.02, 0.014, 0.94), f'gloss:#8f3212:1', 0)
            box((0, -0.262, 0.05), (L, 0.02, 0.1), BLACK, 0)
            box((0, -0.03, 1.09), (L + 0.1, 0.62, 0.06), 'metal:#b9bfc4:1', 0.012)
            box((0, 0.5, 0.74), (L, 0.6, 0.04), ASH, 0.006)
            for s in (-1, 1):
                box((s * (L / 2 - 0.03), 0.3, 0.37), (0.06, 1.0, 0.74), BLACK, 0.004)
            solid((0, 0.25, 0.55), (L, 1.1, 1.1))
            disc('emblem', (0, -0.262, 0.58), 0.3, seg=40, edge=CHROME, thick=0.02)
            for s, n in ((-1.2, 'records'), (0.9, 'stock')):
                with at(s, 0.42, 0.76, 180):
                    screen(n, 0, 0, 0, 0.5, tilt=-4)
                thing('keyboard', s, 0.7, 0.76, 178)
                thing('office-chair', s, 1.45, 0, 20 if s > 0 else -25)
            thing('telephone', -0.2, 0.5, 0.76, 175)
            forms(0.3, 0.55, 0.76, 170, 'jobcard', 6)
            forms(1.7, -0.05, 1.122, 12, 'jobcard', 3)
            pens(1.4, 0.0, 1.122)
            lathe([(0.05, 0), (0.03, 0.02), (0.02, 0.04), (0.05, 0.05), (0.035, 0.08), (0, 0.085)], BRASS, 18, (0.75, -0.1, 1.122))
            with at(-1.7, -0.02, 1.122, 25):                   # a piston holds down the bills
                cyl((0, 0, 0.06), 0.055, 0.11, CHROME, seg=22)
                for k in range(3):
                    lathe([(0.0555, 0.075 + 0.012 * k), (0.0565, 0.077 + 0.012 * k), (0.0555, 0.079 + 0.012 * k)], DARK, 22)
        # behind the counter: the board of the day, the family, old plates
        screen('jobs', -1.35, y1 - 0.02, 1.5, 1.75, '-y', 0)
        framed('founders', -3.6, y1, 1.85, 1.15, '-y', ASH, 0.04)
        framed('services', x0, -5.05, 1.85, 0.95, '+x', BLACK, 0.03)
        for k in range(6):
            plate(f'tag{k}', x1, 1.0 + 0.62 * (k % 3) + 0.1 * (k // 3), 2.25 - 0.42 * (k // 3), 0.52, '-x')
        nameplate('s_staff', 2.0, y1, '-y', 2.62, 0.9)
        nameplate('s_exit', -0.5, S, '+y', 2.62, 0.45)
        # where customers wait
        for k in range(3):
            thing('waiting-chair', x1 - 0.42, -2.7 + 0.68 * k, 0, -90)
        framed('team', x1, -4.35, 1.75, 1.2, '-x', BLACK, 0.03)
        framed('hours', -2.3, S, 1.65, 0.6, '+y', BLACK, 0.03)
        framed('ad_oil', -3.6, S, 1.7, 0.85, '+y', BLACK, 0.03)
        with at(2.1, -3.0, 0):                                 # a table made of a wheel
            tyre_pile(0, 0, 2)
            cyl((0, 0, 0.462), 0.36, 0.016, 'glass:#b8cdd2:.35', seg=30, bevel=0)
            forms(-0.05, 0.05, 0.471, 30, 'calendar', 2)
        box((0.9, -3.0, 0.006), (4.4, 2.6, 0.012), f'cloth:{STONE}', 0.004)
        thing('vending-machine', x0 + 0.5, -3.7, 0, 90)
        counter(x0 + 0.32, -1.7, 90, 1.7, 0.6, PETROL, top='wood:#c9a57a')
        with at(x0 + 0.3, -1.9, 0.895, 90):
            box((0, 0.02, 0.2), (0.34, 0.32, 0.4), BLACK, 0.02)
            box((0, -0.12, 0.33), (0.3, 0.06, 0.12), CHROME, 0.01)
            lathe([(0, 0.02), (0.07, 0.02), (0.085, 0.1), (0.07, 0.17), (0.06, 0.18)], 'glass:#5a3a22:.75', 18, (0, -0.24, 0))
            box((0, -0.24, 0.01), (0.2, 0.2, 0.02), BLACK, 0.004)
        for k in range(4):
            mug(x0 + 0.25 + 0.13 * (k % 2), -1.4 + 0.14 * (k // 2), 0.895, (RUST, '#f2efe6')[k % 2])
        pot(x1 - 0.45, -5.25)
        pot(x0 + 0.45, 3.45, 1.2)
        thing('filing-cabinet', 0.45, y1 - 0.36, 0, 0)
        folders(0.45, y1 - 0.36, 1.325, 5, 10, 4)
        bin_(x0 + 0.3, -0.55, 0.16, 0.5)


CARTONS = ('b_filter', 'b_pads', 'b_plugs', 'b_bulbs', 'b_belt', 'b_wiper')


def parts():
    x0, y0, x1, y1 = DIV + IN, MID + IN, SPLIT - IN, N
    room('parts', x0, y0, x1, y1, LOW, 'concrete:#a29f97', [(LOW, 'plaster:#e4dfd2')], rail=None, skirting=BLACK)
    panels(LOW, 'parts', (-2.7,), (5.6, 8.6, 11.8), 90, lamps=((-2.7, 6.4), (-2.7, 11.0)))
    r = random.Random(3)
    with into('store'):
        for n, (x, y, turn, wide) in enumerate(((x1 - 0.27, 5.6, -90, 2.6), (x1 - 0.27, 8.4, -90, 2.6), (x1 - 0.27, 11.2, -90, 2.6), (-2.7, y0 + 0.27, 180, 3.0))):
            with at(x, y, 0, turn):
                zs = shelf(0, 0, 0, wide, 0.5, 2.3, 6, BLUE)
                for j, z in enumerate(zs[:-1]):
                    u = -wide / 2 + 0.1
                    kind = CARTONS[(j + 2 * n) % 6]
                    while u < wide / 2 - 0.34:
                        if r.random() < 0.88:
                            w = 0.3
                            for q in range(1 if j == 0 else r.choice((1, 1, 2)) if z < 1.7 else 1):
                                carton(kind, u + w / 2 + r.uniform(-0.01, 0.01), z + 0.185 * q, w - 0.02, 0.18, 0.32, -0.2 + r.uniform(-0.02, 0.03))
                        else:
                            kind = CARTONS[(CARTONS.index(kind) + 1) % 6]
                        u += 0.31
    with into('parts'):
        with at(x0 + 0.38, 7.8, 0, 90):                        # the desk at the hatch
            box((0, 0, 0.74), (2.2, 0.6, 0.04), ASH, 0.006)
            for s in (-1, 1):
                box((s * 1.05, 0, 0.36), (0.05, 0.56, 0.72), BLACK, 0.004)
            solid((0, 0, 0.38), (2.2, 0.6, 0.76))
        with at(x0 + 0.42, 7.2, 0.76, -100):
            screen('stock', 0, 0, 0, 0.5, tilt=-4)
        thing('keyboard', x0 + 0.5, 7.75, 0.76, 84)
        forms(x0 + 0.4, 8.4, 0.76, 90, 'jobcard', 5)
        thing('office-chair', x0 + 1.25, 7.7, 0, -70)
        for k in range(2):
            tyre_pile(x0 + 0.45, 4.95 + 0.72 * k, 5 - 2 * k)
        for k in range(5):                                   # batteries on the floor
            box((x0 + 0.3, 10.0 + 0.3 * k, 0.13), (0.34, 0.24, 0.24), DARK, 0.01)
            for s in (-1, 1):
                cyl((x0 + 0.3 + s * 0.1, 10.0 + 0.3 * k, 0.27), 0.018, 0.04, ('gloss:#c22f28:1', CHROME)[s > 0], seg=10)
        solid((x0 + 0.3, 10.6, 0.15), (0.36, 1.5, 0.3))
        extinguisher(-3.6, y1, 0.75, '-y')
        board(-1.7, y1, 1.75, 1.6, 0.9, '-y')
        pinned(['note0', 'note1', 'jobcard', 'note2', 'jobcard'], -1.7, y1, 1.75, 1.45, 0.8, '-y', 0.24, 5)
    thing('cardboard-box', -1.9, 12.9, 0, 6)
    thing('cardboard-box', -1.3, 13.0, 0, -10)
    thing('cardboard-box', -1.6, 12.95, 0.3, 20)
    with into('parts'):
        solid((-1.6, 12.95, 0.3), (1.1, 0.5, 0.6))


def staff():
    x0, y0, x1, y1 = SPLIT + IN, MID + IN, E, N
    room('staff', x0, y0, x1, y1, LOW, 'tile:#c4beb0', ROOM, rail=ORANGE, skirting=BLACK)
    panels(LOW, 'staff', (1.75,), (6.0, 9.0, 12.0), lamps=((1.75, 7.6), (1.75, 11.6)))
    with into('staff'):
        lockers(x0 + 0.26, 6.4, 6, 90, colour=PETROL)
        bench(x0 + 0.95, 6.4, 90, 1.8, ASH, False)
        for k in range(4):                                   # overalls on their hooks
            with at(x0, 8.35 + 0.42 * k, 1.75, 90):
                cyl((0, -0.03, 0.12), 0.012, 0.06, CHROME, 'y', 10)
                m = f'cloth:{(RUST, PETROL, RUST, STONE)[k]}'
                box((0, -0.07, -0.18), (0.36, 0.09, 0.56), m, 0.03)
                for s in (-1, 1):
                    box((s * 0.2, -0.07, -0.16), (0.1, 0.08, 0.5), m, 0.03, rot=(0, s * -8, 0))
                    box((s * 0.09, -0.07, -0.78), (0.16, 0.09, 0.7), m, 0.03)
                box((0.08, -0.118, -0.05), (0.09, 0.004, 0.04), 'smooth:#f2ecdc:1', 0)
        box((x0 + 0.02, 8.98, 1.87), (0.03, 1.9, 0.1), ASH, 0.006)
        counter(x1 - 0.32, 5.6, -90, 2.6, 0.62, RUST, sink=0.6, uppers=False)
        with at(x1 - 0.3, 6.45, 0.895, -90):
            box((0, 0.03, 0.15), (0.48, 0.34, 0.29), BLACK, 0.012)
            box((-0.05, -0.143, 0.15), (0.32, 0.006, 0.21), 'gloss:#0c0e10:1', 0)
            box((0.18, -0.144, 0.22), (0.07, 0.004, 0.03), 'glow:#58c8a8', 0)
        for k in range(3):
            mug(x1 - 0.2, 5.6 + 0.14 * k, 0.895, (RUST, '#f2efe6', PETROL)[k])
        thing('table', x1 - 0.95, 10.4, 0, 90)
        for v, t in ((9.4, 0), (11.4, 180)):
            thing('waiting-chair', x1 - 0.95, v, 0, 180 - t)
        mug(x1 - 1.1, 10.7, 0.752, RUST)
        with at(x1 - 0.85, 10.2, 0.752, 70):
            forms(0, 0, 0, 0, 'calendar', 1)
        framed('safety', x1, 10.4, 1.75, 0.8, '-x', BLACK, 0.03)
        framed('team', x0, 11.6, 1.75, 1.2, '+x', BLACK, 0.03)
        nameplate('s_exit', 2.0, N, '-y', 2.62, 0.45)
        nameplate('s_exit', 2.0, y0, '+y', 2.62, 0.45)
        bin_(x0 + 0.3, 12.6, 0.18, 0.6, ORANGE)
        cooler(x0 + 0.35, 13.2, 90)
    thing('wall-clock', x1 - 0.03, 12.3, 2.2, -90)


def everything():
    sheet('mechanic_signs')
    windows()
    doorways()
    hall()
    markings()
    paint_booth(GATES[0])
    lift(GATES[1], 3.8, 2.35)
    pit(GATES[2])
    for part in (works, reception, parts, staff):
        part()
