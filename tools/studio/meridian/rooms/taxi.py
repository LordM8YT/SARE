"""The inside of Sunline Cabs, in the building's own metres (see places_trade.taxi), its floor at z = 0."""
from roomparts import *

H = 3.3 - SILL
FAR = ('marks', 'cab', 'hatch')
HIDDEN = ('lounge',)
SUN, INKY, CHALK, BURNT, TEAL = '#ffc81f', '#1c1c1e', '#f7f0dc', '#d3642a', '#2b7a78'
YELLOW, BLACK, WHITE = f'gloss:{SUN}:1', f'gloss:{INKY}:1', f'gloss:{CHALK}:1'
FRAME, RED, GREY = f'steel:{INKY}:1', 'gloss:#b8402f:1', 'steel:#aab0b4:1'
W, S, E, N = -10.7, -9.7, 8.7, 5.7
MID, CUT = -2.0, -2.5                                # the wall behind the waiting room, and the one between the two rooms there
IN = 0.08                                            # half an inside wall
HATCH = (-8.6, -4.2)


# --- Openings ---------------------------------------------------------------------------------------------------------------------

def windows():
    with into('frames'):
        for axis, at_, a, b, lo, hi, look, blind in (
                ('y', S, -9.3, -3.4, 0.8, 2.8, 1, 0), ('y', S, 1.4, 8.0, 0.8, 2.8, 1, 0),
                ('x', W, 2.7, 4.5, 1.0, 2.7, 1, 0.45), ('x', W, -7.5, -5.7, 1.0, 2.7, 1, 0),
                ('x', E, -4.7, -2.9, 1.0, 2.7, -1, 0), ('x', E, 1.85, 3.65, 1.0, 2.7, -1, 0.3),
                *(('y', N, 9 - c - 0.8, 9 - c + 0.8, 1.4, 2.7, -1, 0.3) for c in (4.6667, 10, 15.3333))):
            opening(axis, at_, a, b, lo - SILL, hi - SILL)
            window_in(axis, at_, a, b, lo - SILL, hi - SILL, look, 0.2, blind, FRAME)


def doorways():
    leaf_glass('wing_glass', 0.8, mat=YELLOW)
    leaf_wood('wing_wood', 1.0, mat='wood:#8a5a38')
    doorway('front', 'y', -9.85, -1.0, 1.6, 'wing_glass', 88, True, 0.3, FRAME, floor='terrazzo:#8b8a84', prompt='Open / close the doors')
    doorway('rank', 'x', 8.85, -7.0, 1.6, 'wing_glass', 88, True, 0.3, FRAME, floor='terrazzo:#8b8a84', prompt='Open / close the doors')
    doorway('drivers', 'y', MID, 2.2, 1.0, 'wing_wood', 92, mat=FRAME)
    doorway('dispatch', 'x', CUT, 3.0, 1.0, 'wing_wood', 92, mat=FRAME)


# --- Things the firm has several of --------------------------------------------------------------------------------------------

def pendant(x, y, z, power=60, colour=SUN):
    """Half a ball on a wire, white inside."""
    r = 0.24
    arc = [(r * math.cos(a), r * math.sin(a)) for a in np.linspace(0, math.pi / 2 - 0.12, 7)]
    lathe(arc, f'gloss:{colour}:1', 24, (x, y, z))
    lathe([(q * 0.96, h * 0.96) for q, h in arc][::-1], WHITE, 24, (x, y, z))
    lathe([(0, 0.0), (0.05, 0.02), (0.065, 0.07), (0.03, 0.14)], GLOW, 14, (x, y, z + 0.02))
    tube([(x, y, z + r - 0.01), (x, y, H)], 0.006, DARK, 5)
    cyl((x, y, H - 0.012), 0.05, 0.024, FRAME, seg=14)
    light((x, y, z - 0.01), power, (0.36, 0.36), '#ffe2b4')


def chequer(x0, y0, x1, y1, side, z=0.004):
    """Squares of yellow and black over a floor."""
    nx, ny = round((x1 - x0) / side), round((y1 - y0) / side)
    a, b = (x1 - x0) / nx, (y1 - y0) / ny
    for i in range(nx):
        for j in range(ny):
            u, v = x0 + a * i, y0 + b * j
            flat([(u, v), (u + a, v), (u + a, v + b), (u, v + b)], z, YELLOW if (i + j) % 2 else BLACK)


def roof_light(x, y, z, turn=0, lit=True):
    """The sign that sits on the roof of a cab."""
    with at(x, y, z, turn):
        box((0, 0, 0.012), (0.46, 0.17, 0.024), BLACK, 0.008)
        box((0, 0, 0.1), (0.42, 0.13, 0.155), YELLOW, 0.025)
        for f, s in (('-y', -1), ('+y', 1)):
            pic('taxi', (0, s * 0.0665, 0.1), 0.34, face=f, glow=1 if lit else 0)


def meter(x, y, z, turn=0):
    with at(x, y, z, turn):
        box((0, 0, 0.07), (0.2, 0.13, 0.14), FRAME, 0.015)
        pic('meter', (0, -0.0665, 0.095), 0.15, glow=1)
        for k in range(4):
            cyl((-0.06 + 0.04 * k, -0.068, 0.035), 0.012, 0.012, (RED, YELLOW, WHITE, GREY)[k], 'y', 10, 0)


# --- The waiting room ---------------------------------------------------------------------------------------------------------

def lobby():
    top = MID - IN
    room('lobby', W, S, E, top, H, 'terrazzo:#ded6c4', [(1.0, f'plaster:{SUN}'), (H, f'plaster:{CHALK}')], ceiling=f'plaster:{CHALK}', rail=FRAME, skirting=FRAME)
    with into('marks'):
        for a, b, c, d in ((W + 0.45, S + 0.45, E - 0.45, S + 1.05), (W + 0.45, top - 1.05, E - 0.45, top - 0.45),
                           (W + 0.45, S + 1.05, W + 1.05, top - 1.05), (E - 1.05, S + 1.05, E - 0.45, top - 1.05)):
            chequer(a, b, c, d, 0.3)
    with into('lobby_lights'):
        for x in (-8.9, -6.4, -3.9, -1.0, 1.9, 4.4, 6.9):
            for y in (-7.4, -4.2):
                pendant(x, y, 2.45, 58)
        for k, (x, y) in enumerate(((-7.2, -4.6), (-1.0, -6.4), (5.2, -5.6))):
            lamp(f'lobby_{k}', (x, y, 2.3), '#ffe2b0', 8, 0.5, 0)
    with into('cab'):                                        # the first cab of the firm, on show
        x, y = -7.2, -7.0
        box((x, y, 0.06), (5.5, 2.5, 0.12), 'smooth:#f1ead8:1', 0.01, col=True)
        for v, f in ((-1.2525, '-y'), (1.2525, '+y')):
            for k in range(7):
                pic('chequer', (x - 2.358 + 0.786 * k, y + v, 0.06), 0.786, 0.118, face=f)
        for v, f in ((-2.7525, '-x'), (2.7525, '+x')):
            for k in range(3):
                pic('chequer', (x + v, y - 0.833 + 0.833 * k, 0.06), 0.833, 0.118, face=f)
    thing('taxi#ffc81f', x, y, 0.12, -90)
    with into('marks'):
        disc('emblem', (0.6, -5.85, -0.025), 1.25, 'up', 56, None)
    with into('lobby'):
        rope([(x + dx, y + 1.5) for dx in (-2.6, -0.9, 0.9, 2.6)], 'cloth:#1c1c1e')
        with at(-4.05, -5.1, 0, 28):                         # what it is
            tube([(0, 0, 0), (0, 0, 1.0)], 0.02, FRAME, 8)
            lathe([(0, 0), (0.16, 0), (0.16, 0.02), (0, 0.03)][::-1], FRAME, 20)
            box((0, -0.01, 1.08), (0.5, 0.03, 0.25), FRAME, 0.006)
            pic('cab1', (0, -0.0265, 1.08), 0.46)
            solid((0, 0, 0.6), (0.3, 0.3, 1.2))
        disc('emblem', (W, -3.85, 1.95), 0.72, '+x', 48, FRAME, 0.04)
        framed('beach', W, -8.6, 1.85, 0.85, '+x', FRAME)
        # the wall with the hatch
        framed('board', -9.68, top, 1.95, 1.5, '-y', FRAME, 0.04)
        nameplate('s_dispatch', -6.4, top, '-y', 2.72, 1.5)
        thing('vending-machine', -3.45, top - 0.42, 0, 0)
        framed('fares', -2.2, top, 1.75, 0.95, '-y', FRAME)
        framed('zones', -0.45, top, 1.75, 1.9, '-y', FRAME)
        framed('driver', 1.1, top, 1.75, 0.62, '-y', FRAME)
        nameplate('s_drivers', 2.2, top, '-y', 2.68, 0.95)
        framed('mural', 5.85, top, 1.98, 4.7, '-y', FRAME, 0.05)
        cooler(3.05, top - 0.22)
        for k in range(7):
            thing('waiting-chair', 3.95 + 0.63 * k, top - 0.42, 0, 0)
        # by the window: a bench, magazines
        for u in (3.0, 6.2):
            bench(u, S + 0.5, 180, 2.4, 'wood:#8a5a38')
        with at(4.6, -7.4, 0):
            lathe([(0.24, 0), (0.24, 0.02), (0.03, 0.04), (0.03, 0.42), (0.5, 0.43), (0.5, 0.46), (0, 0.46)], FRAME, 30)
            lathe([(0.49, 0.461), (0, 0.461)], YELLOW, 30)
            solid((0, 0, 0.23), (0.9, 0.9, 0.46))
            forms(-0.18, 0.05, 0.464, 20, 'fares', 2)
            forms(0.2, -0.08, 0.464, -34, 'beach', 3)
            mug(0.05, 0.28, 0.464, SUN)
        # a telephone straight to the radio, on the wall
        with at(E, -5.45, 1.4, -90):
            box((0, -0.05, 0), (0.42, 0.1, 0.62), YELLOW, 0.02)
            box((-0.1, -0.13, 0.02), (0.07, 0.07, 0.24), BLACK, 0.02)
            for q in (-0.1, 0.14):
                box((-0.1, -0.13, q), (0.08, 0.09, 0.07), BLACK, 0.02)
            for k in range(12):
                box((0.05 + 0.05 * (k % 3), -0.104, 0.1 - 0.055 * (k // 3)), (0.036, 0.012, 0.036), WHITE, 0.004)
            tube([(-0.1, -0.13, -0.13), (-0.12, -0.14, -0.4), (0.0, -0.12, -0.5), (0.05, -0.07, -0.31)], 0.008, DARK, 6)
            pic('taxi', (0.04, -0.1015, 0.22), 0.26)
        nameplate('s_rank', E, -7.0, '-x', 2.68, 1.25)
        nameplate('s_exit', -1.0, S, '+y', 2.68, 0.55)
        planter(8.15, -9.1)
        planter(-10.2, -2.65)
        bin_(0.9, S + 0.3, 0.17, 0.6, FRAME)
        extinguisher(0.75, S, 0.95, '+y')
        framed('fares', -2.65, S, 1.75, 0.75, '+y', FRAME)
        camera(E - 0.05, top - 0.25, 2.85, '-x', 40)
        with at(-1.0, -8.2, 0):                              # a mat
            slab(-1.0, 1.0, -0.55, 0.55, 0.006, 'carpet:#3a3a3c', 1, step=2, col=False)
        # somebody's suitcases
        for u, v, a, w, h, c in ((7.7, -4.9, 12, 0.5, 0.68, TEAL), (7.25, -5.25, -20, 0.42, 0.5, BURNT)):
            with at(u, v, 0, a):
                box((0, 0, h / 2 + 0.04), (w, 0.24, h), f'smooth:{c}:1', 0.04)
                for q in (-1, 1):
                    box((q * w * 0.3, 0, h / 2 + 0.04), (0.03, 0.25, h + 0.01), DARK, 0.004)
                    cyl((q * w * 0.36, 0, 0.03), 0.03, 0.04, RUBBER, 'x', 10, 0)
                tube([(-0.09, 0, h + 0.03), (-0.09, 0, h + 0.14), (0.09, 0, h + 0.14), (0.09, 0, h + 0.03)], 0.012, DARK, 6)
                solid((0, 0, h / 2), (w, 0.25, h))


def hatch():
    a, b = HATCH
    lo, hi = 1.05, 2.35
    opening('y', MID, a, b, lo, hi)
    with into('hatch'):
        n = 4
        for k in range(n + 1):
            box((min(max(a + (b - a) * k / n, a + 0.025), b - 0.025), MID, (lo + hi) / 2), (0.05, 0.18, hi - lo), FRAME, 0.005)
        box(((a + b) / 2, MID, hi - 0.025), (b - a, 0.18, 0.05), FRAME, 0.005)
        for k in range(n):                                   # glass with a gap below to pass the money
            u = a + (b - a) * (k + 0.5) / n
            box((u, MID, 1.83), ((b - a) / n - 0.05, 0.01, 1.0), 'glass:#c6d6d8:.10', 0)
            box((u, MID, 1.325), ((b - a) / n - 0.05, 0.03, 0.025), GREY, 0.004)
        box(((a + b) / 2, MID - 0.14, lo + 0.0), (b - a + 0.3, 0.72, 0.05), BLACK, 0.012)
        front = MID - 0.36
        box(((a + b) / 2, (front + MID - IN) / 2, 0.51), (b - a + 0.1, MID - IN - front, 1.02), YELLOW, 0.01)
        w = (b - a + 0.1) / 9
        for k in range(9):
            for z in (0.2, 0.83):
                pic('chequer', (a - 0.05 + w * (k + 0.5), front - 0.002, z), w, 0.13)
        box(((a + b) / 2, front - 0.02, 0.06), (b - a + 0.1, 0.02, 0.12), FRAME, 0)
        solid(((a + b) / 2, MID, 1.6), (b - a, 0.1, 1.5))
        solid(((a + b) / 2, MID - 0.22, 0.53), (b - a + 0.1, 0.54, 1.06))
        z = lo + 0.026
        cyl((-6.95, MID - 0.36, z + 0.02), 0.05, 0.04, 'metal:#d9b36a:.8', seg=18)        # the bell
        lathe([(0.05, 0.04), (0.045, 0.065), (0.02, 0.085), (0, 0.09)], CHROME, 18, (-6.95, MID - 0.36, z))
        pens(-5.3, MID - 0.36, z)
        forms(-5.9, MID - 0.36, z, 8, 'fares', 2)
        roof_light(-8.2, MID - 0.32, z)


# --- Dispatch -------------------------------------------------------------------------------------------------------------------------

def radio(x, y, turn=0):
    """The radio that talks to all the cabs, with its back to +y."""
    with at(x, y, 0, turn):
        box((0, 0, 0.37), (2.2, 0.7, 0.74), 'steel:#5b665f:1', 0.01)
        box((0, -0.12, 0.755), (2.3, 0.94, 0.035), 'wood:#8a5a38', 0.006)
        box((0, 0.2, 1.01), (2.2, 0.32, 0.47), 'steel:#5b665f:1', 0.012)
        f = 0.036
        for k, u in enumerate((-0.82, -0.27, 0.28, 0.83)):
            box((u, f, 1.01), (0.52, 0.012, 0.43), 'steel:#39423d:1', 0.004)
            for q in range(4):                               # knobs
                cyl((u - 0.18 + 0.12 * q, f - 0.018, 0.87), 0.022, 0.026, BLACK, 'y', 14)
                box((u - 0.18 + 0.12 * q, f - 0.033, 0.88), (0.004, 0.004, 0.018), WHITE, 0)
            if k in (0, 2):                                  # needles that move with the voice
                for q in (-0.11, 0.11):
                    box((u + q, f - 0.01, 1.1), (0.18, 0.012, 0.13), 'glow:#ffe7a8', 0.002)
                    box((u + q + 0.01, f - 0.018, 1.1), (0.004, 0.003, 0.09), DARK, 0, rot=(0, 24 if k else -30, 0))
            elif k == 1:
                for q in range(8):
                    box((u, f - 0.008, 1.0 + 0.026 * q), (0.4, 0.008, 0.01), DARK, 0)
            else:
                for q in range(15):                          # a light for each cab
                    c = ('glow:#58e08a', 'glow:#ffb52a', 'glow:#ff4a3a')[(q * 7 + q // 4) % 3]
                    cyl((u - 0.16 + 0.08 * (q % 5), f - 0.012, 1.16 - 0.08 * (q // 5)), 0.016, 0.012, c, 'y', 10, 0)
        tube([(0.25, -0.2, 0.78), (0.25, -0.2, 0.95), (0.2, -0.3, 1.06), (0.12, -0.38, 1.07)], 0.009, CHROME, 8)
        lathe([(0, 0), (0.05, 0), (0.05, 0.02), (0, 0.03)][::-1], BLACK, 16, (0.25, -0.2, 0.773))
        cyl((0.1, -0.395, 1.07), 0.024, 0.07, BLACK, 'y', 14)
        folders(-0.85, -0.3, 0.773, 3, 10, 4)
        mug(0.85, -0.3, 0.773, SUN)
        with at(-0.15, -0.36, 0.774, 6):
            pic('list', (0, 0, 0.002), 0.21, face='up')
        solid((0, 0, 0.6), (2.2, 0.75, 1.24))
    thing('office-chair', x - 0.1, y - 0.95, 0, 190)


def small_town(x, y, turn=0):
    """Port Meridian on a table, with every cab where it was last heard."""
    r = random.Random(17)
    with at(x, y, 0, turn):
        for a in (-1, 1):
            for b in (-1, 1):
                box((a * 1.02, b * 0.62, 0.38), (0.08, 0.08, 0.76), 'wood:#8a5a38', 0.004)
        box((0, 0, 0.78), (2.3, 1.5, 0.06), 'wood:#8a5a38', 0.008)
        slab(-1.1, 0.72, -0.7, 0.7, 0.813, 'smooth:#4a4d52:1', 1, step=0.3, col=False)
        slab(0.72, 1.1, -0.7, 0.7, 0.813, 'gloss:#4f93a6:1', 1, step=0.3, col=False)
        for i in range(6):
            for j in range(5):
                u, v = -0.94 + 0.3 * i, -0.56 + 0.28 * j
                park = (i, j) in ((1, 1), (4, 3))
                box((u, v, 0.818), (0.24, 0.22, 0.012), 'smooth:#6f9a5a:1' if park else 'smooth:#b9b4a6:1', 0)
                if park:
                    for q in range(5):
                        lathe([(0.026, 0), (0, 0.075)], 'smooth:#3f6f3c:1', 8, (u + r.uniform(-0.09, 0.09), v + r.uniform(-0.08, 0.08), 0.824))
                    continue
                tall = 0.3 * math.exp(-((i - 3) ** 2 + (j - 2) ** 2) / 3) + 0.05
                for a in (-0.06, 0.06):
                    for b in (-0.052, 0.052):
                        h = tall * r.uniform(0.5, 1.2)
                        box((u + a, v + b, 0.824 + h / 2), (0.1, 0.088, h), 'smooth:' + r.choice(('#e8dcc0', '#c9774f', '#d8c48c', '#9fb4b0', '#f1ece0')) + ':1', 0)
        box((0.86, -0.2, 0.822), (0.3, 0.07, 0.014), 'wood:#c9a57a', 0)      # the pier
        for k, (i, j, along) in enumerate(((0, 1, 1), (2, 3, 0), (3, 0, 1), (4, 2, 0), (1, 4, 1))):
            u, v = (-0.94 + 0.3 * i, -0.42 + 0.28 * j - 0.28 * (j > 3)) if along else (-0.79 + 0.3 * i, -0.56 + 0.28 * j)
            with at(u, v, 0.813, 0 if along else 90):
                box((0, 0, 0.012), (0.07, 0.03, 0.016), YELLOW, 0.003)
                box((-0.004, 0, 0.025), (0.036, 0.026, 0.012), BLACK, 0.003)
                tube([(0, 0, 0.02), (0, 0, 0.36)], 0.0025, CHROME, 5)
                box((0.032, 0, 0.34), (0.06, 0.002, 0.035), YELLOW if k else RED, 0)
        solid((0, 0, 0.42), (2.3, 1.5, 0.84))


def dispatch():
    x0, y0, x1, y1 = W, MID + IN, CUT - IN, N
    room('dispatch', x0, y0, x1, y1, H, 'carpet:#6d5f4c', [(1.0, 'plaster:#8a5f3c'), (H, 'plaster:#efe2c2')], rail=FRAME, skirting=FRAME)
    panels(H, 'dispatch', (-8.6, -6.4, -4.2), (0.6, 3.6), power=46, lamps=((-6.4, 0.6), (-5.4, 3.8)))
    with into('dispatch'):
        workdesk(-7.6, y0 + 0.62, 180, 3, 'board', second='calls')
        workdesk(-5.2, y0 + 0.62, 180, 8, 'calls', second='board')
        for u in (-8.15, -4.65):
            bankers_lamp(u, y0 + 0.4, 0.755, 0, SUN)
        radio(-6.33, y1 - 0.42)
        small_town(-6.9, 1.75)
        slab(-9.0, -4.6, 0.5, 3.0, 0.006, 'carpet:#7a3f2c', 1, step=0.5, col=False)
        framed('zones', x0, 0.35, 2.06, 2.7, '+x', FRAME, 0.05)
        r = random.Random(9)
        for k in range(11):                                  # where the cabs are
            v, z = 0.35 + r.uniform(-1.1, 1.1), 1.95 + r.uniform(-0.75, 0.65)
            cyl((x0 + 0.03, v, z), 0.022, 0.03, (YELLOW, RED, 'gloss:#2b7a78:1')[k % 3], 'x', 12, 0)
        for k, u in enumerate((-4.95, -4.15, -3.35)):        # what time it is, and what Eddie thinks
            plate(f'city{k}', u, y1, 2.08, 0.62)
        thing('filing-cabinet', -4.75, y1 - 0.35, 0, 0)
        thing('filing-cabinet', -4.27, y1 - 0.35, 0, 0)
        for k, z in enumerate(shelf(-9.0, y1 - 0.28, 0, 1.5, 0.45, 2.1, 4, FRAME)):     # what was left in the cabs
            if z > 1.9:
                continue
            for q in range(4):
                u, c = -9.55 + 0.36 * q, (TEAL, BURNT, '#c9b48a', '#6d4a5a', '#3a4a6a')[(k * 3 + q) % 5]
                if (k + q) % 4 == 0:
                    box((u, y1 - 0.28, z + 0.1), (0.3, 0.3, 0.2), 'card:#c79a63', 0)
                elif (k + q) % 4 == 1:                       # a hat
                    lathe([(0, 0.12), (0.085, 0.115), (0.09, 0.02), (0.165, 0.01), (0.165, 0), (0, 0)][::-1], f'cloth:{c}', 20, (u, y1 - 0.3, z))
                elif (k + q) % 4 == 2:
                    box((u, y1 - 0.28, z + 0.12), (0.3, 0.16, 0.22), f'cloth:{c}', 0.04)
                else:                                        # umbrellas
                    for j in range(3):
                        cyl((u, y1 - 0.36 + 0.09 * j, z + 0.035), 0.03, 0.34, f'cloth:{(c, INKY, SUN)[j]}', 'x', 10, 0.01)
        # the bench where meters and roof lights are mended
        with at(x1 - 0.34, 0.35, 0, -90):
            box((0, 0, 0.86), (2.6, 0.66, 0.05), 'wood:#c9a57a', 0.006)
            for q in (-1.2, 1.2):
                box((q, 0, 0.42), (0.06, 0.6, 0.84), FRAME, 0.004)
            box((0, 0, 0.25), (2.4, 0.6, 0.03), FRAME, 0)
            solid((0, 0, 0.45), (2.6, 0.66, 0.9))
            for k in range(3):
                meter(-1.05 + 0.27 * k, 0.12, 0.885, 6 * k - 6)
            roof_light(0.15, 0.1, 0.885, -8)
            roof_light(0.85, 0.12, 0.885, 12, False)
            roof_light(-0.6, 0.05, 0.265, 4, False)
            roof_light(0.2, 0.05, 0.265, -10, False)
            box((0.7, 0, 0.4), (0.5, 0.4, 0.27), 'card:#c79a63', 0)
            for k, c in enumerate(('#b8402f', SUN, '#2b7a78')):       # screwdrivers
                cyl((-0.3 + 0.07 * k, -0.2, 0.897), 0.012, 0.1, f'gloss:{c}:1', 'x', 8, 0, rot=(0, 0, 60 + 14 * k))
            board(0, 0.33, 1.75, 2.0, 0.9)
            pinned(['note0', 'note1', 'note2', 'list'], 0, 0.33, 1.75, 1.8, 0.75, '-y', 0.22, 2)
        # a key for each cab
        with at(x1, 4.65, 1.6, -90):
            box((0, -0.012, 0), (1.0, 0.024, 0.8), 'wood:#8a5a38', 0.006)
            for k in range(15):
                u, z = -0.38 + 0.19 * (k % 5), 0.3 - 0.25 * (k // 5)
                box((u, -0.027, z + 0.045), (0.1, 0.006, 0.05), YELLOW, 0)
                tube([(u, -0.02, z), (u, -0.05, z), (u, -0.055, z + 0.012)], 0.005, CHROME, 5)
                if k not in (2, 6, 7, 13):
                    lathe([(0.012, -0.002), (0.018, -0.002), (0.018, 0.002), (0.012, 0.002)], CHROME, 12, (u, -0.045, z - 0.015), 'y')
                    box((u, -0.045, z - 0.075), (0.03, 0.006, 0.055), (BLACK, YELLOW, RED)[k % 3], 0.002)
        nameplate('s_drivers', x1, 3.0, '-x', 2.68, 0.8)
        nameplate('s_lobby', -6.4, y0, '+y', 2.72, 1.2)
        planter(-3.1, -1.4)
        bin_(-6.4, y0 + 0.3, 0.16, 0.5, FRAME)
    for k, u in enumerate((-4.95, -4.15, -3.35)):
        thing('wall-clock', u, y1 - 0.03, 2.4, 0)


# --- The drivers' room -----------------------------------------------------------------------------------------------------------------

def pinball(x, y, turn=0):
    """Its player stands on the -y side."""
    with at(x, y, 0, turn):
        side = 'gloss:#3a1f4a:1'
        for a in (-0.25, 0.25):
            for b in (-0.55, 0.55):
                tube([(a, b, 0), (a, b, 0.75)], 0.022, CHROME, 8)
        with at(m=Matrix.Translation((0, 0, 0.86)) @ Matrix.Rotation(math.radians(5), 4, 'X')):
            box((0, 0, 0), (0.62, 1.3, 0.24), side, 0.01)
            pic('field', (0, 0, 0.1215), 0.54, 1.14, face='up', glow=1)
            for k, (u, v) in enumerate(((-0.12, 0.35), (0.12, 0.35), (0, 0.17), (-0.14, -0.06), (0.14, -0.06))):
                cyl((u, v, 0.14), 0.035, 0.035, (RED, YELLOW, WHITE)[k % 3], seg=14)
            for s in (-1, 1):
                box((s * 0.09, -0.42, 0.135), (0.13, 0.025, 0.02), RED, 0.006, rot=(0, 0, s * 28))
                box((s * 0.3, 0, 0.13), (0.03, 1.28, 0.03), CHROME, 0.004)
                cyl((s * 0.32, -0.5, 0.03), 0.018, 0.03, RED, 'x', 12, 0)
            box((0, 0, 0.17), (0.57, 1.24, 0.006), 'glass:#dfe8ea:.10', 0)
            box((0, -0.645, 0.13), (0.62, 0.04, 0.05), CHROME, 0.008)
        box((0, 0.6, 1.4), (0.7, 0.24, 0.72), side, 0.012)
        pic('pinball', (0, 0.4785, 1.44), 0.62, glow=1)
        solid((0, 0, 0.6), (0.66, 1.35, 1.2))
        solid((0, 0.6, 1.4), (0.7, 0.26, 0.75))


def jukebox(x, y, turn=0):
    """An arch of light, its front towards -y."""
    with at(x, y, 0, turn):
        half, high, d = 0.42, 1.05, 0.5
        arch = lambda q: [(-q, 0.06), *((q * math.cos(a), high + q * math.sin(a)) for a in np.linspace(math.pi, 0, 15)), (q, 0.06)]
        P = arch(half)
        n = len(P)
        emit([(a, -d / 2, z) for a, z in P], [(0, -1, 0)] * n, [list(range(n))[::-1]], 'wood:#6d4326')
        for (a, z), (b, w) in zip(P, P[1:]):
            q = Vector((-(w - z), 0, b - a)).normalized()
            emit([(a, -d / 2, z), (b, -d / 2, w), (b, d / 2, w), (a, d / 2, z)], [tuple(q)] * 4, [[0, 1, 2, 3]], 'wood:#6d4326', round=True)
        for q, c, t in ((0.375, 'glow:#ffb52a', 0.026), (0.315, CHROME, 0.012), (0.27, 'glow:#ff6a4c', 0.018)):
            tube([(a, -d / 2 - 0.01, max(z, 0.62 if q < 0.3 else 0.12)) for a, z in arch(q)], t, c, 8)
        pic('juke', (0, -d / 2 - 0.006, 1.1), 0.46, glow=1)
        box((0, -d / 2 - 0.02, 0.8), (0.56, 0.05, 0.12), CHROME, 0.01)
        for k in range(10):
            box((-0.22 + 0.049 * k, -d / 2 - 0.05, 0.8), (0.034, 0.02, 0.05), (WHITE, RED)[k % 2], 0.003)
        box((0, -d / 2 - 0.006, 0.38), (0.54, 0.02, 0.5), 'cloth:#b98a3a', 0.004)
        for k in range(5):
            box((-0.2 + 0.1 * k, -d / 2 - 0.02, 0.38), (0.012, 0.014, 0.5), CHROME, 0)
        box((0, 0, 0.04), (0.88, 0.52, 0.08), DARK, 0.006)
        light((0, -d / 2 - 0.1, 1.1), 10, (0.4, 0.4), '#ffb86a')
        solid((0, 0, 0.75), (0.84, 0.52, 1.5))


def lounge():
    x0, y0, x1, y1 = CUT + IN, MID + IN, E, N
    room('lounge', x0, y0, x1, y1, H, 'wood:#a87a4c', [(1.0, f'plaster:{TEAL}'), (H, 'plaster:#efe2c2')], rail=FRAME, skirting=FRAME)
    with into('lounge_lights'):
        for x in (-0.9, 1.5, 4.0, 6.6):
            for y in (0.4, 3.6):
                pendant(x, y, 2.45, 60, SUN if y < 2 else TEAL)
        for k, (x, y) in enumerate(((0.4, 2.0), (5.6, 2.2))):
            lamp(f'lounge_{k}', (x, y, 2.3), '#ffe2b0', 8, 0.5, 0)
    with into('lounge'):
        lockers(-0.45, y0 + 0.25, 9, 180, colour=SUN)
        counter(4.35, y1 - 0.32, 0, 3.4, 0.62, SUN, sink=0.7, top='wood:#8a5a38')
        with at(2.2, y1 - 0.36, 0):                          # the fridge
            box((0, 0, 0.88), (0.7, 0.66, 1.76), f'gloss:{TEAL}:1', 0.06, col=True)
            box((0, -0.334, 1.22), (0.66, 0.012, 0.008), DARK, 0)
            for z in (0.95, 1.42):
                box((0.26, -0.35, z), (0.03, 0.04, 0.26), CHROME, 0.008)
            pic('note1', (-0.06, -0.3385, 1.5), 0.16, tilt=-5)
            pic('note0', (-0.12, -0.3385, 1.05), 0.16, tilt=4)
        with at(3.2, y1 - 0.34, 0.893):                      # coffee, always on
            box((0, 0.05, 0.2), (0.3, 0.3, 0.4), BLACK, 0.02)
            box((0, -0.1, 0.02), (0.3, 0.26, 0.04), BLACK, 0.01)
            lathe([(0, 0.0), (0.075, 0.0), (0.085, 0.07), (0.055, 0.15), (0.06, 0.17)], 'glass:#3a2214:.75', 18, (0, -0.13, 0.045))
            cyl((0.1, -0.103, 0.34), 0.012, 0.01, 'glow:#ff5a3a', 'y', 10, 0)
        for k in range(4):
            mug(3.62 + 0.11 * k, y1 - 0.3 - 0.05 * (k % 2), 0.893, (SUN, CHALK, BURNT, TEAL)[k])
        board(0.65, y1, 1.75, 1.3, 1.0)
        pinned(['list', 'note2', 'list', 'note0', 'note1'], 0.65, y1, 1.75, 1.15, 0.85, '-y', 0.24, 6)
        for x in (0.2, 1.6):
            thing('table', x, 2.3, 0, 0)
        for k in range(3):
            thing('waiting-chair', 0.0 + 0.9 * k, 1.5, 0, 180)
            thing('waiting-chair', 0.0 + 0.9 * k, 3.1, 0, 0)
        r = random.Random(4)
        for k in range(9):                                   # a game of cards, left when the radio called
            with at(0.9 + r.uniform(-0.5, 0.5), 2.3 + r.uniform(-0.25, 0.25), 0.754 + 0.0008 * k, r.uniform(0, 180)):
                box((0, 0, 0), (0.062, 0.09, 0.0008), WHITE if k % 3 else RED, 0)
        mug(0.0, 2.1, 0.752, SUN)
        mug(1.9, 2.5, 0.752, BURNT)
        with at(1.75, 2.1, 0.752, 20):                       # the driver's cap
            lathe([(0, 0.1), (0.13, 0.095), (0.14, 0.075), (0.1, 0.045), (0.1, 0), (0, 0)][::-1], f'cloth:{INKY}', 22)
            box((0, -0.12, 0.012), (0.17, 0.09, 0.012), BLACK, 0.004, rot=(12, 0, 0))
            box((0, -0.102, 0.045), (0.05, 0.01, 0.035), YELLOW, 0.002)
        thing('sofa', x1 - 0.55, 2.75, 0, -90)
        thing('armchair', 7.7, 0.55, 0, -120)
        with at(7.0, 2.75, 0):
            box((0, 0, 0.36), (0.55, 1.0, 0.04), 'wood:#8a5a38', 0.008)
            for a in (-0.22, 0.22):
                for b in (-0.42, 0.42):
                    tube([(a, b, 0), (a * 0.85, b * 0.9, 0.35)], 0.016, FRAME, 6)
            forms(0.02, 0.2, 0.382, 14, 'driver', 2)
            mug(-0.08, -0.25, 0.382, TEAL)
            solid((0, 0, 0.2), (0.55, 1.0, 0.4))
        pinball(4.0, y0 + 0.78, 180)
        jukebox(5.4, y0 + 0.3, 180)
        with at(7.3, y0, 0, 180):                            # darts, on the wall
            cyl((0, -0.03, 1.73), 0.32, 0.05, 'cloth:#2a2a2c', 'y', 36)
        disc('darts', (7.3, y0 + 0.05, 1.73), 0.225, '+y', 40, None, 0.012)
        for k, (u, z) in enumerate(((0.05, 0.07), (-0.02, 0.1), (0.3, 0.32))):     # one of them is Eddie's
            tube([(7.3 + u, y0 + 0.06, 1.73 + z), (7.3 + u, y0 + 0.17, 1.735 + z)], 0.004, STEEL, 5)
            for a in (0, 90):
                box((7.3 + u, y0 + 0.19, 1.736 + z), (0.034, 0.05, 0.002), RED, 0, rot=(0, a, 0))
        framed('beach', x0, 1.2, 1.85, 0.8, '+x', FRAME)
        framed('fares', x0, 4.5, 1.85, 0.85, '+x', FRAME)
        framed('mural', x1, -0.1, 2.35, 1.9, '-x', FRAME)
        nameplate('s_dispatch', x0, 3.0, '+x', 2.68, 0.8)
        nameplate('s_exit', 2.2, y0, '+y', 2.68, 0.45)
        planter(8.2, 5.2)
        cooler(6.45, y1 - 0.2)
        bin_(7.05, y1 - 0.28, 0.17, 0.6, FRAME)
        extinguisher(3.05, y0, 0.95, '+y')
    thing('wall-clock', 2.2, y1 - 0.03, 2.35, 0)


def everything():
    sheet('taxi_signs')
    hatch()
    windows()
    doorways()
    for part in (lobby, dispatch, lounge):
        part()
