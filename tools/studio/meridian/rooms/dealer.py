"""The inside of Vanterra Motors, in the building's own metres (see places_trade.dealer), its floor at z = 0."""
from roomparts import *

H, LOW = 4.87, 3.2                   # the showroom and the delivery bay, the rooms behind
IN = 0.08                            # half an inside wall
FAR = ('stands', 'desk', 'islands', 'bay')
HIDDEN = ('finance', 'keys', 'staff', 'studio', 'lounge')
COAL, SIGNAL, SNOW, SEA, SAND, SLATE = '#17191d', '#c8452f', '#f4f3ee', '#2e5f7d', '#e0a93a', '#5a6066'
BLACK, RED, WHITE_GLOSS, CHROME = f'steel:{COAL}:1', f'gloss:{SIGNAL}:1', 'gloss:#f1efe9:1', 'metal:#e4e0d8:1'
ASH = 'wood:#c9a57a'
SHOW = [(H, 'plaster:#efece4')]
ROOM = [(1.0, f'plaster:{SLATE}'), (LOW, 'plaster:#eeebe3')]
PAINTS = ('#c8452f', '#e0a93a', '#2e5f7d', '#4d7f58', '#d9c7a0', '#eceae2', '#17191d')
STANDS = ((-19, -9, 35, 'sports#b8322b', 'price_sports'), (-9, -7.5, -30, 'suv#e6e3da', 'price_suv'),
          (9.5, -7.5, 30, 'sedan#2e5f7d', 'price_sedan'), (19, -9, -35, 'compact#e0a93a', 'price_compact'))
W, S, E, N = -25.7, -15.7, 25.7, 7.7
A, B, C, D, F_ = -17.0, -8.5, 5.5, 13.5, 20.0       # the walls between the rooms behind: finance, lounge, delivery, studio, staff, keys


# --- Openings ----------------------------------------------------------------------------------------------------------------

def windows():
    def show(axis, at_, a, b, lo, hi, look):
        """A shop window in thin black posts."""
        opening(axis, at_, a, b, lo, hi)
        with into('frames'):
            n = round((b - a) / 3)
            for k in range(n + 1):
                u = min(max(a + (b - a) * k / n, a + 0.04), b - 0.04)
                box((at_ - look * 0.1, u, (lo + hi) / 2) if axis == 'x' else (u, at_ - look * 0.1, (lo + hi) / 2), (0.22, 0.07, hi - lo) if axis == 'x' else (0.07, 0.22, hi - lo), BLACK, 0.006)
            for z in (lo + 0.02, hi - 0.03):
                box((at_ - look * 0.08, (a + b) / 2, z) if axis == 'x' else ((a + b) / 2, at_ - look * 0.08, z), (0.3, b - a, 0.06) if axis == 'x' else (b - a, 0.3, 0.06), BLACK, 0.006)
    lo, hi = 0.25 - SILL, 4.6 - SILL
    show('y', S, -25, -3, lo, hi, 1)
    show('y', S, 3, 25, lo, hi, 1)
    show('y', S, -1.5, 1.5, 2.75 - SILL, hi, 1)
    show('x', E, -15, -3, lo, hi, -1)
    show('x', W, -15, -3, lo, hi, 1)
    for s in (-1, 1):
        for y in (1, 5):
            opening('x', s * E, y - 1, y + 1, 1.0 - SILL, 2.8 - SILL)
            with into('frames'):
                window_in('x', s * E, y - 1, y + 1, 1.0 - SILL, 2.8 - SILL, -s, 0.2, 0.3, BLACK)
    with into('frames'):                                     # inside glass: finance, and past the big wall into the delivery bay
        for a, b, lo, hi in ((-25.0, -19.4, 0.5, 2.7), (-8.1, -4.1, 0.0, 3.0)):
            opening('y', 0, a, b, lo, hi)
            glass_wall(a, b, lo, hi)


def glass_wall(a, b, lo, hi):
    n = round((b - a) / 1.4)
    for k in range(n + 1):
        box((min(max(a + (b - a) * k / n, a + 0.03), b - 0.03), 0, (lo + hi) / 2), (0.05, 0.2, hi - lo), BLACK, 0.005)
    for z in (lo + 0.025, hi - 0.025):
        box(((a + b) / 2, 0, z), (b - a, 0.2, 0.05), BLACK, 0.005)
    box(((a + b) / 2, 0, (lo + hi) / 2), (b - a, 0.01, hi - lo), 'glass:#b8cdd2:.10', 0)
    box(((a + b) / 2, 0, 1.3), (b - a, 0.013, 0.12), 'glass:#f0f4f0:.5', 0)
    solid(((a + b) / 2, 0, (lo + hi) / 2), (b - a, 0.1, hi - lo))
    if lo < 0.1:
        slab(a, b, -IN, IN, 0.002, 'terrazzo:#4a4d52', step=2)


def doorways():
    leaf_glass('wing_glass', 1.5, mat=BLACK)
    leaf_glass('wing_side', 1.0, mat=BLACK)
    leaf_wood('wing_wood', 1.0, glass=False, mat=ASH)
    leaf_steel('wing_steel', 0.8, colour='#4a5158')
    doorway('front', 'y', -15.85, 0, 3.0, 'wing_glass', 88, True, 0.3, BLACK, floor='terrazzo:#4a4d52', prompt='Open / close the doors')
    doorway('finance', 'y', 0, -18.2, 1.0, 'wing_wood', 92, mat=BLACK, floor='terrazzo:#4a4d52')
    doorway('delivery', 'y', 0, 4.6, 1.0, 'wing_side', 92, mat=BLACK, floor='terrazzo:#4a4d52')
    doorway('staff', 'y', 0, 18, 1.0, 'wing_wood', 92, mat=BLACK, floor='terrazzo:#4a4d52')
    doorway('keys', 'x', F_, 3, 1.0, 'wing_wood', -92, mat=BLACK)
    doorway('back', 'y', 7.85, 18, 1.6, 'wing_steel', 88, True, 0.3, 'steel:#4a5158:1', floor='concrete:#a8a49a', prompt='Open / close the doors')
    for a, b in ((-15.2, -10.3), (7.4, 11.6)):               # wide ways into the lounge and the studio
        opening('y', 0, a, b, 0, 2.8)
        with into('frames'):
            casing('y', 0, a, b, 2.8, 0.16, BLACK, floor='terrazzo:#4a4d52')


# --- Things of a car dealer ----------------------------------------------------------------------------------------------------

def turntable(x, y, turn, car, price):
    """A round stand with a car on it, light under its edge and over its roof."""
    r = 3.3
    with into('stands'):
        lathe([(r - 0.12, 0), (r - 0.12, 0.07)], 'glow:#ffd9c4', 64, (x, y, 0))
        lathe([(r - 0.1, 0.07), (r, 0.08), (r, 0.19), (r - 0.03, 0.22), (r - 0.16, 0.22)], WHITE_GLOSS, 64, (x, y, 0))
        lathe([(r - 0.16, 0.22), (r - 0.22, 0.222)], RED, 64, (x, y, 0))
        lathe([(r - 0.22, 0.222), (1.7, 0.223)], 'smooth:#dfdcd4:1', 64, (x, y, 0))
        lathe([(1.7, 0.223), (0.9, 0.224), (0, 0.224)], 'smooth:#d6d3ca:1', 64, (x, y, 0))
        for k in range(4):
            with at(x, y, 0, 22.5 * k):
                solid((0, 0, 0.11), (2 * r * 0.96, 2 * r * 0.4, 0.22))
        thing(car, x, y, 0.224, turn)
        side = 1 if x > 0 else -1
        a = math.radians(-90 - side * 38)                    # the price stands where people come from
        with at(x + 3.75 * math.cos(a), y + 3.75 * math.sin(a), 0, math.degrees(a) + 90):
            lathe([(0, 0), (0.2, 0), (0.2, 0.012), (0.03, 0.03), (0, 0.03)], CHROME, 24)
            cyl((0, 0.01, 0.6), 0.02, 1.2, CHROME, seg=12)
            with at(m=Matrix.Translation((0, 0, 1.42)) @ Matrix.Rotation(math.radians(-8), 4, 'X')):
                box((0, 0.016, 0), (0.5, 0.03, 0.62), BLACK, 0.008)
                pic(price, (0, -0.001, 0), 0.46)
            solid((0, 0, 0.8), (0.4, 0.2, 1.6))
    with into('show_lights'):
        R, z = 2.5, 4.25
        lathe([(R, z), (R + 0.12, z), (R + 0.12, z + 0.1), (R, z + 0.1), (R, z)], BLACK, 48, (x, y, 0))
        lathe([(R + 0.11, z - 0.004), (R + 0.01, z - 0.004)], GLOW, 48, (x, y, 0))
        for k in range(3):
            a = math.tau * k / 3 + 0.4
            tube([(x + (R + 0.06) * math.cos(a), y + (R + 0.06) * math.sin(a), z + 0.1), (x + (R + 0.06) * math.cos(a), y + (R + 0.06) * math.sin(a), H)], 0.006, BLACK, 5)
        light((x, y, z), 420, (3.4, 3.4))
        lamp(f'stand_{x}', (x, y, z - 0.3), '#fff4e4', 9, 0.7, 0)


def track(x0, y0, x1, y1, count, z=H - 0.12, power=26):
    """Spotlights on a rail in the ceiling."""
    turn = math.degrees(math.atan2(y1 - y0, x1 - x0))
    L = math.hypot(x1 - x0, y1 - y0)
    with at((x0 + x1) / 2, (y0 + y1) / 2, z, turn):
        box((0, 0, 0.06), (L, 0.05, 0.05), BLACK, 0)
        for k in range(count):
            u = -L / 2 + (k + 0.5) * L / count
            s = 1 if k % 2 else -1
            with at(m=Matrix.Translation((u, 0, -0.05)) @ Matrix.Rotation(math.radians(24 * s), 4, 'X')):
                cyl((0, 0, -0.02), 0.045, 0.18, BLACK, seg=14)
                lathe([(0.038, -0.112), (0, -0.112)], GLOW, 14)
            tube([(u, 0, 0.04), (u, 0, -0.01)], 0.012, BLACK, 6)
            light((u, 0, -0.2), power, (0.15, 0.15))


def engine(x, y, turn=0):
    """An engine on a stand, polished for show."""
    grey, dark = 'metal:#aab0b5:1', 'steel:#33383d:1'
    with at(x, y, 0, turn):
        box((0, 0, 0.25), (1.5, 1.0, 0.5), WHITE_GLOSS, 0.02, col=True)
        box((0, 0, 0.51), (1.54, 1.04, 0.03), RED, 0.008)
        for s in (-1, 1):
            box((s * 0.36, 0, 0.6), (0.06, 0.4, 0.16), dark, 0.006)
        box((0, 0, 0.86), (0.82, 0.34, 0.4), grey, 0.03)
        box((0, 0, 0.7), (0.76, 0.42, 0.1), dark, 0.02)
        for s in (-1, 1):                                    # two banks, leaning out
            with at(m=Matrix.Translation((0, 0, 0.9)) @ Matrix.Rotation(math.radians(s * 42), 4, 'X')):
                box((0, 0, 0.27), (0.78, 0.22, 0.26), grey, 0.02)
                box((0, 0, 0.43), (0.76, 0.2, 0.1), RED, 0.03)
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
        solid((0, 0, 0.9), (1.1, 0.8, 0.8))


def rim(c, r, style, face='-y', tyre=True):
    """A wheel hanging on a wall."""
    with at(m=Matrix.Translation(c) @ Matrix.Rotation(math.radians(FACE[face]), 4, 'Z')):
        mat = (CHROME, 'metal:#8a9096:1', BLACK, 'metal:#d9b36a:1')[style % 4]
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
        cyl((0, -0.213, 0), r * 0.09, 0.012, RED, 'y', 16)


def little_car(x, y, z, turn, colour, s=1.0):
    """A model of a car, 24 cm long, nose to +x."""
    with at(m=Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Scale(s, 4)):
        body = f'gloss:{colour}:1'
        side = [(-0.12, 0.018), (-0.12, 0.042), (-0.075, 0.048), (-0.045, 0.07), (0.015, 0.07), (0.05, 0.046), (0.11, 0.038), (0.12, 0.028), (0.12, 0.018)]
        n = len(side)
        for w in (-1, 1):
            q = [(u, w * 0.05, v) for u, v in side]
            emit(q, [(0, w, 0)] * n, [[0, 1, 2, 5, 6, 7, 8][::w], [2, 3, 4, 5][::w]], body)
        for (a, b), (c, d) in zip(side, side[1:] + side[:1]):
            k = math.hypot(c - a, d - b)
            m = 'gloss:#1b2228:1' if (a, b) in ((-0.075, 0.048), (0.015, 0.07)) else body
            emit([(a, -0.05, b), (a, 0.05, b), (c, 0.05, d), (c, -0.05, d)], [(-(d - b) / k, 0, (c - a) / k)] * 4, [[3, 2, 1, 0]], m)
        for u in (-0.072, 0.075):
            for w in (-1, 1):
                cyl((u, w * 0.045, 0.02), 0.02, 0.014, DARK, 'y', 14, 0.002)
                cyl((u, w * 0.053, 0.02), 0.011, 0.002, CHROME, 'y', 10, 0)


def cabinet(x, y, turn=0, seed=1, cups=False):
    """A lit glass cabinet with model cars or cups."""
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, 0, 0.2), (1.2, 0.42, 0.4), BLACK, 0.008)
        box((0, 0, 2.06), (1.2, 0.42, 0.08), BLACK, 0.008)
        box((0, 0.2, 1.2), (1.2, 0.02, 1.64), 'smooth:#e6e3da:1', 0)
        for s in (-1, 1):
            box((s * 0.585, 0.19, 1.2), (0.03, 0.03, 1.64), BLACK, 0)
            box((s * 0.595, 0, 1.2), (0.008, 0.4, 1.64), 'glass:#c4d6da:.10', 0)
        box((0, -0.205, 1.2), (1.18, 0.008, 1.64), 'glass:#c4d6da:.07', 0)
        box((0, 0.17, 2.015), (1.1, 0.03, 0.012), GLOW, 0)
        light((0, -0.02, 2.0), 20, (1.0, 0.2))
        for j in range(4):
            z = 0.41 + 0.4 * j
            if j:
                box((0, 0, z - 0.008), (1.14, 0.38, 0.012), 'glass:#d4e4e6:.35', 0)
            if cups and j % 2 == 0:
                for k in range(4):
                    q = r.uniform(0.8, 1.4)
                    lathe([(0, 0), (0.045, 0), (0.045, 0.03), (0.012, 0.045), (0.012, 0.09 * q), (0.05, 0.13 * q), (0.06, 0.21 * q), (0.054, 0.21 * q), (0, 0.14 * q)], (GILT, CHROME)[k % 2], 18, (-0.4 + 0.27 * k, 0.02, z), 'z')
            else:
                for k in range(3):
                    little_car(-0.36 + 0.36 * k, 0.0, z, r.uniform(-28, 8), r.choice(PAINTS), 1.15)
        solid((0, 0, 1.05), (1.2, 0.42, 2.1))


def sofa_island(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.008), (3.6, 2.7, 0.016), 'cloth:#7f8a8f', 0.004)
        box((0, 0, 0.0175), (3.3, 2.4, 0.004), 'cloth:#a9b0b2', 0)
        thing('sofa', 0, 0.85, 0.018, 0)
        for s in (-1, 1):
            thing('armchair', s * 1.15, -0.62, 0.018, 180 - s * 28)
        lathe([(0, 0.4), (0.44, 0.4), (0.46, 0.415), (0.44, 0.43), (0, 0.43)], WHITE_GLOSS, 32, (0, -0.02, 0))
        lathe([(0.26, 0.018), (0.25, 0.03), (0.03, 0.05), (0.03, 0.4)], CHROME, 24, (0, -0.02, 0))
        solid((0, -0.02, 0.22), (0.8, 0.8, 0.44))
        for k in range(3):
            with at(-0.14 + 0.15 * k, -0.06 + 0.06 * (k % 2), 0.43 + 0.002, 20 - 22 * k):
                box((0, 0, 0.003), (0.15, 0.21, 0.006), 'paper:#fbf8f0', 0)
                pic(f'leaflet{k}', (0, 0, 0.0065), 0.148, face='up')


# --- Rooms --------------------------------------------------------------------------------------------------------------------

def showroom():
    room('show', W, S, E, -IN, H, 'terrazzo:#bfbab0', SHOW, ceiling='plaster:#ebe8e0', rail=None, skirting=BLACK)
    with into('show_shell'):                                 # dark lanes in the floor, and a red line to the desk
        for s in (-1, 1):
            flat([(s * 1.75, S + 0.02), (s * 1.55, S + 0.02), (s * 1.55, -6.6), (s * 1.75, -6.6)][::s], 0.004, 'terrazzo:#4a4d52')
            flat([(s * 1.5, S + 0.02), (s * 1.45, S + 0.02), (s * 1.45, -6.6), (s * 1.5, -6.6)][::s], 0.005, 'terrazzo:#b8492f')
        for x0, x1 in ((W + 0.3, -1.75), (1.75, E - 0.3)):
            flat([(x0, -4.3), (x1, -4.3), (x1, -4.1), (x0, -4.1)], 0.004, 'terrazzo:#4a4d52')
    with into('show_lights'):
        for x in (-24, -14, -4.6, 4.6, 14, 24):              # long lights across the ceiling
            box((x, -8.4, H - 0.03), (0.16, 12.6, 0.06), BLACK, 0)
            box((x, -8.4, H - 0.064), (0.1, 12.4, 0.008), GLOW, 0)
            light((x, -8.4, H - 0.09), 190, (0.12, 12))
        track(-24, -1.9, -5, -1.9, 9)
        track(5, -1.9, 24, -1.9, 9)
        track(-2.4, -14.2, 2.4, -14.2, 4)
        lamp('entry', (0, -11.5, 4.3), '#fff4e4', 9, 0.6, 0)
        lamp('west', (-22, -2.2, 4.3), '#fff4e4', 7, 0.5, 0)
        lamp('east', (22, -2.2, 4.3), '#fff4e4', 7, 0.5, 0)
    for s in STANDS:
        turntable(*s)
    with into('islands'):
        sofa_island(-6.0, -13.3, 180)
        sofa_island(6.0, -13.3, 180)
    with into('show_things'):
        engine(-14.0, -13.6, 14)
        rope([(-15.4, -12.4), (-14.0, -12.2), (-12.6, -12.4)], f'cloth:{SIGNAL}')
        cabinet(14.0, -14.0, 180, 3)
        cabinet(-24.0, -0.4 - IN, 0, 5, cups=True)
        cabinet(16.0, -0.4 - IN, 0, 8)
        for x, k, t in ((-21.5, 1, 'records'), (14.9, 2, 'records'), (22.4, 4, 'loan')):
            workdesk(x, -2.2, 180, k, t, 1.8, WHITE_GLOSS, visitor=True)
        framed('ad_sports', -22.2, -IN, 3.75, 2.6, '-y', BLACK, 0.05)
        framed('ad_suv', -12.75, -IN, 3.85, 2.6, '-y', BLACK, 0.05)
        framed('ad_sedan', 9.5, -IN, 3.85, 2.6, '-y', BLACK, 0.05)
        framed('ad_compact', 22.3, -IN, 3.0, 3.2, '-y', BLACK, 0.05)
        for x, name, w in ((-18.2, 's_finance', 1.0), (-12.75, 's_lounge', 1.0), (4.6, 's_delivery', 1.0), (9.5, 's_studio', 1.2), (18, 's_staff', 1.0)):
            nameplate(name, x, -IN, '-y', 2.62 if name not in ('s_lounge', 's_studio') else 3.02, w)
        nameplate('s_exit', 0, S, '+y', 2.505, 0.5)
        framed('hours', -2.25, S, 1.6, 0.7, '+y', BLACK, 0.03)
        framed('offer1', 2.25, S, 1.65, 0.75, '+y', BLACK, 0.03)
        for k in range(3):                                   # the wall of memories, between the windows and the corner
            framed(f'photo{k}', E, -2.35 + 0.85 * k, 1.9, 0.72, '-x', ASH, 0.04)
        for k in range(2):
            framed(f'offer{2 * k}', W, -2.2 + 1.2 * k, 1.8, 0.85, '+x', BLACK, 0.03)
        for x, y in ((-3.3, -14.8), (3.3, -14.8), (-24.8, -14.8), (24.8, -14.8), (-16.3, -0.6), (12.6, -0.6), (-9.6, -0.6), (24.9, -3.6)):
            pot(x, y)
        extinguisher(6.4, -IN, 0.75, '-y')
        camera(W + 0.05, S + 0.3, 4.2, '+x', 40)
        camera(E - 0.05, S + 0.3, 4.2, '-x', -40)
        bin_(-2.6, -15.2, 0.17, 0.6, CHROME)


def pot(x, y, s=1.5):
    lathe([(0.2, 0), (0.31, 0.45), (0.33, 0.47), (0.3, 0.48), (0.27, 0.45), (0, 0.42)], 'smooth:#e9e6de:1', 24, (x, y, 0))
    thing('plant', x, y, 0.34, 50 * x + 20 * y, s)
    solid((x, y, 0.5), (0.55, 0.55, 1.0))


def desk():
    """The wall with the name, and the counter before it."""
    with into('desk'):
        box((0, -IN - 0.05, 2.35), (7.4, 0.1, 4.7), 'wood:#4a3a30', 0.004)
        n = 62
        for k in range(n):
            u = -3.62 + 7.24 * k / (n - 1)
            box((u, -IN - 0.125, 2.35), (0.055, 0.05, 4.66), 'wood:#7a5a44', 0.003)
        for s in (-1, 1):
            box((s * 3.74, -IN - 0.08, 2.35), (0.06, 0.18, 4.7), 'glow:#ffe2c8', 0)
            light((s * 3.95, -0.45, 2.4), 26, (0.1, 3.8), '#ffdfc0')
        box((0, -IN - 0.17, 3.15), (5.0, 0.04, 1.25), BLACK, 0.01)
        letters('VANTERRA', (0.62, -IN - 0.2, 3.2), 0.62, 0.06, 'glow:#fff6ea')
        letters('MOTORS', (0.62, -IN - 0.2, 2.76), 0.24, 0.04, 'glow:#ff7a58')
        disc('emblem', (-1.92, -IN - 0.19, 3.15), 0.46, seg=48, edge=CHROME, thick=0.05)
        # the counter: a long low curve, white over red light
        y, L = -4.6, 5.2
        P = lambda t, o: (L / 2 * t, y - 0.55 + 0.55 * t * t + o)
        N = 20
        for k in range(N):
            a, b = -1 + 2 * k / N, -1 + 2 * (k + 1) / N
            (x0, y0), (x1, y1) = P(a, 0), P(b, 0)
            turn = math.degrees(math.atan2(y1 - y0, x1 - x0))
            w = math.hypot(x1 - x0, y1 - y0)
            with at((x0 + x1) / 2, (y0 + y1) / 2, 0, turn):
                box((0, 0.08, 0.03), (w + 0.004, 0.04, 0.06), 'glow:#ff6a48', 0)
                box((0, 0.03, 0.55), (w + 0.006, 0.06, 0.94), WHITE_GLOSS, 0)
                box((0, 0.0, 0.8), (w + 0.006, 0.02, 0.05), RED, 0)
                box((0, 0.17, 1.05), (w + 0.03, 0.44, 0.05), 'gloss:#25282d:1', 0)
                box((0, 0.5, 0.74), (w + 0.05, 0.62, 0.04), ASH, 0)
                if k % 4 == 1:
                    solid((0, 0.4, 0.52), (w * 4, 0.85, 1.08))
        for s in (-1, 1):
            box((s * L / 2, y + 0.42, 0.53), (0.06, 0.9, 1.06), WHITE_GLOSS, 0.01)
        disc('emblem', (0, y - 0.55, 0.42), 0.27, seg=40, edge=CHROME, thick=0.02)
    with into('desk_things'):
        for k, x in enumerate((-1.3, 1.3)):
            with at(x, y + 0.02, 0.76, 172 + 16 * k):
                screen(('records', 'loan')[k], 0, 0, 0, 0.54, tilt=-4)
            thing('keyboard', x, y + 0.28, 0.76, 178)
            thing('telephone', x + 0.62, y + 0.12, 0.76, 170)
            thing('office-chair', x, y + 1.05, 0, 14 - 28 * k)
            forms(x + 0.35, y - 0.3, 1.077, 8 - 14 * k, f'leaflet{k}', 5)
        pens(-0.5, y - 0.3, 1.077)
        little_car(0.05, y - 0.35, 1.077, 168, SIGNAL, 1.7)
        with at(0.55, y + 0.15, 0.76, 4):
            pic('note0', (0, 0, 0.002), 0.09, face='up')
        lathe([(0.05, 0), (0.09, 0.12), (0.05, 0.26), (0.06, 0.3), (0, 0.29)], WHITE_GLOSS, 20, (-2.25, y - 0.05, 1.077))
        for k in range(7):
            a = k * 0.9
            tube([(-2.25, y - 0.05, 1.34), (-2.25 + 0.1 * math.cos(a), y - 0.05 + 0.1 * math.sin(a), 1.6), (-2.25 + 0.2 * math.cos(a), y - 0.05 + 0.2 * math.sin(a), 1.78 + 0.05 * (k % 3))], 0.005, 'cloth:#5d8a5a', 5)
            lathe([(0, -0.05), (0.05, 0), (0.03, 0.05), (0, 0.03)], ('cloth:#f1efe8', f'cloth:{SIGNAL}')[k % 2], 8, (-2.25 + 0.2 * math.cos(a), y - 0.05 + 0.2 * math.sin(a), 1.8 + 0.05 * (k % 3)))


def finance():
    x0, y0, x1, y1 = W, IN, A - IN, N
    room('finance', x0, y0, x1, y1, LOW, 'carpet:#565e66', ROOM, rail=BLACK, skirting=BLACK)
    panels(LOW, 'finance', (-23.5, -19.4), (2.2, 5.6), lamps=((-21.4, 4.0),))
    with into('finance'):
        box((-21.6, 4.4, 0.009), (4.6, 4.0, 0.018), f'cloth:{SEA}', 0.004)
        workdesk(-21.6, 4.9, 180, 21, 'loan', 2.0, ASH, second='records', visitor=True)
        framed('team', x0, 3.0, 1.75, 1.3, '+x', BLACK, 0.04)
        framed('offer0', -23.9, y1, 1.75, 0.8, '-y', BLACK, 0.03)
        framed('photo1', -22.8, y1, 1.8, 0.7, '-y', ASH, 0.04)
        framed('offer2', -19.9, y1, 1.75, 0.8, '-y', BLACK, 0.03)
        for k in range(3):
            thing('filing-cabinet', x1 - 0.42, 6.9 - 0.62 * k, 0, 90)
        with at(x1 - 0.35, 1.9, 0, 90):
            box((0, 0, 0.4), (1.5, 0.45, 0.8), ASH, 0.01, col=True)
            for k in range(3):
                little_car(-0.45 + 0.42 * k, -0.02, 0.8, 200 - 15 * k, PAINTS[k], 1.4)
        pot(-24.9, 6.9)
        pot(-24.9, 0.8, 1.2)
        nameplate('s_exit', -18.2, y0, '+y', 2.62, 0.45)
        with at(-21.4, 4.95, 0.7525, 0):
            with at(-0.35, -0.24, 0.0, 186):
                forms(0, 0, 0, 0, 'contract', 4)
        switch(-19.05, y0, '+y')


def lounge():
    x0, y0, x1, y1 = A + IN, IN, B - IN, N
    room('lounge', x0, y0, x1, y1, H - 0.9, ASH, [(H - 0.9, 'plaster:#e9e2d4')], ceiling='plaster:#ebe8e0', rail=None, skirting=BLACK)
    with into('lounge_lights'):
        for x in (-15.2, -12.75, -10.3):
            for y in (2.0, 5.4):
                spot(x, y, H - 0.9, 46)
        for k, x in enumerate((-15.9, -15.0, -14.1)):         # shades over the coffee bar
            lathe([(0.05, 0.22), (0.17, 0.0), (0.165, 0.0), (0.045, 0.21)], f'gloss:{SIGNAL}:1', 24, (x, 6.5, 2.1))
            lathe([(0.06, 0.05), (0, 0.05)], GLOW, 14, (x, 6.5, 2.1))
            tube([(x, 6.5, 2.32), (x, 6.5, H - 0.9)], 0.005, BLACK, 5)
            light((x, 6.5, 2.08), 16, (0.2, 0.2), '#ffdcae')
        lamp('lounge', (-12.75, 3.7, 3.4), '#ffe9cc', 7, 0.55, 0)
    with into('lounge'):
        counter(-15.1, y1 - 0.32, 0, 3.2, 0.62, '#c8452f', sink=1.1, top='gloss:#25282d:1')
        with at(-15.6, y1 - 0.3, 0.9):                        # the coffee machine
            box((0, 0, 0.24), (0.62, 0.42, 0.46), CHROME, 0.02)
            box((0, -0.2, 0.33), (0.56, 0.03, 0.18), BLACK, 0.008)
            box((0, -0.2, 0.03), (0.56, 0.16, 0.04), BLACK, 0.006)
            for s in (-0.14, 0.14):
                cyl((s, -0.23, 0.19), 0.03, 0.06, CHROME, seg=14)
                tube([(s, -0.24, 0.2), (s, -0.36, 0.18)], 0.012, DARK, 8)
                mug(s, -0.23, 0.05, '#f2efe6')
            for k in range(5):
                cyl((-0.2 + 0.1 * k, -0.02, 0.5), 0.035, 0.06, 'smooth:#f2efe6:1', seg=14)
        for k in range(4):
            mug(-14.9 + 0.12 * k, y1 - 0.2, 0.9, ('#f2efe6', SIGNAL)[k % 2])
        for j, z in enumerate((1.6, 2.0)):
            box((-15.1, y1 - 0.12, z), (2.8, 0.22, 0.03), ASH, 0.004)
            for k in range(9):
                lathe([(0, 0), (0.045, 0), (0.045, 0.13), (0.03, 0.15), (0.03, 0.18), (0, 0.18)], (f'gloss:{SEA}:1', f'gloss:{SAND}:1', 'gloss:#6d4326:1')[(k + j) % 3], 12, (-16.3 + 0.3 * k, y1 - 0.12, z + 0.015))
        thing('vending-machine', -12.6, y1 - 0.45, 0, 0)
        screen('film', x1 - 0.02, 4.2, 1.35, 1.9, '-x', 0)
        thing('sofa', -11.8, 4.2, 0.016, 90)
        thing('sofa', -12.2, 2.2, 0.016, 160)
        box((-10.45, 4.2, 0.36), (0.6, 1.1, 0.05), ASH, 0.01)
        solid((-10.45, 4.2, 0.2), (0.6, 1.1, 0.4))
        for a in (-1, 1):
            for b in (-1, 1):
                cyl((-10.45 + a * 0.25, 4.2 + b * 0.48, 0.17), 0.016, 0.34, BLACK, seg=8)
        for k in range(2):
            with at(-10.45, 4.0 + 0.35 * k, 0.387, 80 + 30 * k):
                box((0, 0, 0.003), (0.15, 0.21, 0.006), 'paper:#fbf8f0', 0)
                pic(f'leaflet{k + 1}', (0, 0, 0.0065), 0.148, face='up')
        with at(-15.6, 3.3, 0, 90):                            # the children's corner
            box((0, 0, 0.006), (2.5, 1.7, 0.012), f'cloth:{SLATE}', 0)
            pic('roadmat', (0, 0, 0.0135), 2.4, face='up')
            for k, (u, v, t) in enumerate(((-0.9, 0.55, 0), (0.1, -0.3, 90), (0.8, 0.52, 180), (0.95, -0.4, 60), (-0.3, -0.56, 4))):
                little_car(u, v, 0.014, t, PAINTS[k], 0.9)
        for k, (x, y, c) in enumerate(((-16.4, 1.5, SIGNAL), (-15.7, 1.2, SAND))):
            lathe([(0, 0.32), (0.19, 0.32), (0.2, 0.3), (0.17, 0), (0, 0)][::-1], f'cloth:{c}', 20, (x, y, 0))
            solid((x, y, 0.16), (0.34, 0.34, 0.32))
        framed('ad_sedan', x0, 5.6, 2.2, 1.5, '+x', BLACK, 0.04)
        framed('ad_sports', x0, 2.6, 2.2, 2.0, '+x', BLACK, 0.04)
        pot(-9.2, 7.0)
        framed('ad_compact', -10.6, y1, 2.2, 1.9, '-y', BLACK, 0.04)
        box((-11.8, 3.5, 0.008), (3.4, 4.2, 0.016), 'cloth:#a9b0b2', 0.004)
        bin_(-13.2, y1 - 0.25, 0.17, 0.6, CHROME)


def covered_car(x, y, turn=0):
    """A car nobody may see yet."""
    with at(x, y, 0, turn):
        side = [(-2.3, 0.08), (-2.28, 0.75), (-2.1, 0.86), (-1.55, 0.95), (-0.85, 1.36), (-0.2, 1.46), (0.45, 1.38), (1.15, 0.98), (1.8, 0.84), (2.2, 0.68), (2.34, 0.45), (2.36, 0.08)]
        n, P = 25, []
        us = np.interp(np.linspace(0, len(side) - 1, 45), range(len(side)), [s[0] for s in side])
        zs = np.interp(np.linspace(0, len(side) - 1, 45), range(len(side)), [s[1] for s in side])
        for u, z in zip(us, zs):
            for k in range(n):
                t = -1 + 2 * k / (n - 1)
                w = 0.98 * (1 - 0.1 * (abs(u) / 2.36) ** 4)
                a = abs(t)
                if a < 0.62:                                  # over the roof
                    v, h = t / 0.62 * w * 0.86, z * (1 - 0.04 * (a / 0.62) ** 2)
                else:                                         # and down the side, in folds
                    q = (a - 0.62) / 0.38
                    v = math.copysign(w * (0.86 + 0.14 * min(1, q * 2)) + 0.035 * q * math.sin(u * 9 + 2 * math.sin(u * 2)), t)
                    h = z * 0.96 * (1 - q) + 0.05 * q
                P.append((v, u, h))
        P = np.array(P).reshape(45, n, 3)
        dv = np.gradient(P, axis=0)
        du = np.gradient(P, axis=1)
        Q = np.cross(du, dv)
        Q /= np.maximum(np.linalg.norm(Q, axis=2, keepdims=True), 1e-9)
        faces = [[j * n + k, j * n + k + 1, (j + 1) * n + k + 1, (j + 1) * n + k] for j in range(44) for k in range(n - 1)]
        emit([tuple(p) for p in P.reshape(-1, 3)], [tuple(q) for q in Q.reshape(-1, 3)], faces, f'cloth:{SIGNAL}', round=True)
        disc('emblem', (0, 1.55, 0.92), 0.24, 'up', 32, None, -0.0)
        solid((0, 0, 0.5), (1.96, 4.7, 1.0))
        solid((0, -0.15, 1.1), (1.6, 2.2, 0.7))


def bow(x, y, z, s=1.0):
    """A red ribbon over a roof, tied in a bow."""
    m = f'cloth:{SIGNAL}'

    def ribbon(path, wide, across):
        """A band along the points; across: the way its width goes."""
        q, w = [Vector(p) for p in path], Vector(across).normalized() * wide / 2
        P, Nn = [], []
        for k, p in enumerate(q):
            n = (q[min(k + 1, len(q) - 1)] - q[max(k - 1, 0)]).cross(w).normalized()
            P += [tuple((p - w) * s), tuple((p + w) * s)]
            Nn += [tuple(n)] * 2
        F = [[2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2] for k in range(len(q) - 1)]
        emit(P, [tuple(-Vector(n)) for n in Nn], F, m, round=True)
        emit(P, Nn, [f[::-1] for f in F], m, round=True)
    with at(x, y, z):
        for turn, size in ((0, 1.0), (62, 0.86), (-62, 0.86)):
            with at(0, 0, 0, turn):
                for side in (-1, 1):                         # a loop, flat like a leaf
                    ribbon([(side * size * 0.44 * math.sin(math.pi * t) ** 0.8, 0, 0.05 + 0.24 * size * (t if t < 0.5 else 0.5 + (1 - math.cos(math.tau * (t - 0.5))) * 0.12) - 0.24 * size * max(t - 0.5, 0) ** 2 * 2) for t in np.linspace(0, 1, 15)], 0.15, (0, 1, 0))
        for side in (-1, 1):                                 # and the ends
            ribbon([(0.05 * side, -0.05, 0.1), (0.2 * side, -0.25, 0.05), (0.3 * side, -0.45, 0.0), (0.34 * side, -0.62, -0.05)], 0.14, (1, side * 0.5, 0))
        lathe([(0, -0.02), (0.075, 0.03), (0.09, 0.09), (0.06, 0.15), (0, 0.17)], m, 16, (0, 0, 0.02))


def delivery():
    x0, y0, x1, y1 = B + IN, IN, C - IN, N
    room('bay', x0, y0, x1, y1, H, 'concrete:#9a9a96', [(1.2, f'plaster:{SLATE}'), (H, 'plaster:#e9e6de')], ceiling='plaster:#dedbd2', rail=f'steel:{SIGNAL}:1', skirting=BLACK)
    with into('bay_lights'):
        for x in (-6.6, -3.0, 0.6, 3.6):
            tube_lamp(x, 3.9, 4.2, H, 90, 3.6, 170)
        lamp('bay_a', (-4.6, 3.9, 4.0), '#fff4e4', 9, 0.6, 0)
        lamp('bay_b', (2.0, 3.9, 4.0), '#fff4e4', 9, 0.6, 0)
    with into('bay'):
        for a in np.linspace(0.13, 3.35, 24):                 # the roller door, x -3.75 to 0.75
            box((-1.5, y1 - 0.03, a + 0.07), (4.6, 0.05, 0.13), 'steel:#aab0b4:1', 0.012)
        for s in (-1, 1):
            box((-1.5 + s * 2.35, y1 - 0.05, 1.8), (0.12, 0.12, 3.6), BLACK, 0.008)
        box((-1.5, y1 - 0.2, 3.75), (4.9, 0.42, 0.46), BLACK, 0.02)
        box((-1.5, y1 - 0.06, 0.05), (4.6, 0.09, 0.1), RUBBER, 0.01)
        for s in (-1, 1):                                    # yellow lines for the way out
            flat([(-1.5 + s * 1.9 - 0.06, 0.6), (-1.5 + s * 1.9 + 0.06, 0.6), (-1.5 + s * 1.9 + 0.06, y1 - 0.2), (-1.5 + s * 1.9 - 0.06, y1 - 0.2)], 0.004, 'smooth:#e0b526:1')
        thing('sedan#2e5f7d', -1.5, 3.7, 0, 0)
        bow(-1.5, 3.4, 1.42, 1.5)
        covered_car(-6.3, 3.9, 180)
        framed('congrats', -6.2, y1, 3.0, 3.4, '-y', BLACK, 0.05)
        with at(3.4, y1 - 0.4, 0):                             # washing and polishing
            box((0, 0, 0.88), (2.8, 0.7, 0.05), ASH, 0.008)
            box((0, 0, 0.3), (2.7, 0.62, 0.03), 'steel:#6d7780:1', 0.004)
            for a in (-1, 1):
                for b in (-1, 1):
                    box((a * 1.3, b * 0.28, 0.44), (0.06, 0.06, 0.86), IRON, 0.006)
            solid((0, 0, 0.45), (2.8, 0.7, 0.9))
            for k in range(8):
                lathe([(0, 0), (0.045, 0), (0.045, 0.16), (0.02, 0.2), (0.02, 0.24), (0, 0.24)], f'gloss:{PAINTS[k % 6]}:1', 14, (-1.1 + 0.16 * k, 0.12, 0.905))
            for k in range(3):
                box((0.55 + 0.02 * k, 0.05, 0.92 + 0.03 * k), (0.34, 0.26, 0.03), ('cloth:#e9e6de', f'cloth:{SEA}', f'cloth:{SAND}')[k], 0.01)
            cyl((1.05, 0.0, 0.96), 0.09, 0.06, f'cloth:{SAND}', seg=20)
            cyl((1.05, 0.0, 1.04), 0.06, 0.1, BLACK, seg=16)
            tube([(1.05, 0.02, 1.06), (0.9, -0.14, 1.1), (0.82, -0.2, 1.08)], 0.028, RED, 8)
            for k in range(3):
                lathe([(0, 0), (0.13, 0), (0.15, 0.26), (0.14, 0.26), (0.12, 0.02)], (f'smooth:{SIGNAL}:1', f'smooth:{SEA}:1', 'smooth:#e0b526:1')[k], 18, (-0.9 + 0.5 * k, 0, 0.32))
        board(3.4, y1, 1.95, 2.6, 0.9, '-y', 'smooth:#3a4148:1', BLACK)
        pinned(['checklist', 'note1', 'checklist', 'contract'], 3.4, y1, 1.95, 2.4, 0.8, '-y', 0.3, 3)
        for k in range(4):
            tyre_pile(x1 - 0.45, 2.9 + 0.75 * k, 4 if k % 2 == 0 else 3)
        for k in range(3):
            rim((x1, 3.0 + 1.0 * k, 2.4), 0.36, k, '-x', True)
        with at(x0 + 0.3, 6.9, 0, 90):
            thing('mop-bucket', 0, 0)
        extinguisher(x0, 0.7, 0.75, '+x')
        nameplate('s_exit', 4.6, y0, '+y', 2.62, 0.45)
        pic('number', (-1.5, 6.03, 0.42), 0.4, face='+y')


def tyre_pile(x, y, count):
    for k in range(count):
        lathe([(0.2, 0.01), (0.31, 0.0), (0.335, 0.03), (0.335, 0.19), (0.31, 0.22), (0.2, 0.21), (0.19, 0.11), (0.2, 0.01)], RUBBER, 28, (x + 0.02 * (k % 2), y + 0.015 * (k % 3), 0.222 * k))
    solid((x, y, 0.111 * count), (0.62, 0.62, 0.222 * count))


def studio():
    x0, y0, x1, y1 = C + IN, IN, D - IN, N
    room('studio', x0, y0, x1, y1, H - 0.9, 'wood:#b58e66', [(H - 0.9, 'plaster:#e3dfd4')], ceiling='plaster:#ebe8e0', rail=None, skirting=BLACK)
    with into('studio_lights'):
        track(6.2, y1 - 1.3, 12.8, y1 - 1.3, 7, H - 1.02, 42)
        track(x1 - 1.3, 1.0, x1 - 1.3, 6.2, 5, H - 1.02, 30)
        track(x0 + 1.3, 1.0, x0 + 1.3, 6.2, 5, H - 1.02, 30)
        lamp('studio', (9.5, 4.0, 3.4), '#fff4e4', 8, 0.6, 0)
    with into('studio'):
        for k, c in enumerate(PAINTS):                         # a bent panel in each paint
            with at(6.5 + 1.0 * k, y1, 0):
                n = 10
                P = [(-0.4 + 0.8 * i, -0.06 - 0.2 * math.sin(math.pi * j / n), 0.75 + 1.75 * j / n) for j in range(n + 1) for i in range(2)]
                Nn = [(0, -1, 0.35 * math.cos(math.pi * j / n)) for j in range(n + 1) for i in range(2)]
                emit(P, [tuple(Vector(q).normalized()) for q in Nn], [[2 * j, 2 * j + 1, 2 * j + 3, 2 * j + 2] for j in range(n)], f'gloss:{c}:1', round=True)
                box((0, -0.03, 1.62), (0.86, 0.06, 1.84), BLACK, 0.008)
        pic('paints', (9.5, y1 - 0.012, 0.56), 7.0, 0.3)
        with at(9.5, 4.1, 0):                                  # a table with a screen in it: make your own car
            box((0, 0, 0.44), (1.5, 0.7, 0.84), WHITE_GLOSS, 0.02)
            box((0, 0, 0.88), (2.2, 1.2, 0.06), BLACK, 0.012)
            pic('config', (0, 0, 0.913), 1.8, face='up', glow=1)
            solid((0, 0, 0.45), (2.2, 1.2, 0.9))
        for k in range(8):                                     # wheels on the east wall
            rim((x1, 1.3 + 1.05 * (k % 4) + 0.5 * (k // 4), 1.15 + 1.0 * (k // 4)), 0.37, k + k // 4, '-x', k % 2 == 0)
        box((x0 + 0.02, 3.6, 1.75), (0.04, 4.2, 1.7), ASH, 0.006)
        for k in range(18):                                    # leather and cloth on hooks
            c = ('#2a2522', '#7a4a2e', '#b98a5a', '#d9ccb4', '#8a2f28', '#3f5a6a')[k % 6]
            y, z = 1.8 + 0.72 * (k % 6), 2.3 - 0.52 * (k // 6)
            box((x0 + 0.055, y, z), (0.02, 0.5, 0.38), f'cloth:{c}', 0.008)
            cyl((x0 + 0.06, y, z + 0.17), 0.012, 0.04, CHROME, 'x', 10)
        seat(7.0, 1.7, -130)
        seat(11.9, 1.7, 130, '#7a4a2e')
        framed('config', x0, 6.75, 1.9, 1.3, '+x', BLACK, 0.03)
        pot(6.2, 0.7, 1.2)


def seat(x, y, turn, colour='#26282c'):
    """A car seat on a foot, to try."""
    m = f'cloth:{colour}'
    with at(x, y, 0, turn):
        lathe([(0, 0), (0.3, 0), (0.3, 0.02), (0.05, 0.05), (0.05, 0.28), (0, 0.28)], CHROME, 24)
        box((0, 0, 0.36), (0.5, 0.52, 0.14), m, 0.05)
        for s in (-1, 1):
            box((s * 0.24, 0, 0.4), (0.09, 0.52, 0.18), m, 0.04)
        with at(m=Matrix.Translation((0, 0.25, 0.42)) @ Matrix.Rotation(math.radians(-14), 4, 'X')):
            box((0, 0, 0.32), (0.44, 0.13, 0.64), m, 0.05)
            for s in (-1, 1):
                box((s * 0.23, -0.03, 0.27), (0.09, 0.17, 0.5), m, 0.04)
            box((0, 0.0, 0.75), (0.26, 0.1, 0.17), m, 0.04)
            for k in range(4):
                box((0, -0.067, 0.12 + 0.12 * k), (0.32, 0.006, 0.008), f'cloth:{SIGNAL}', 0)
            for s in (-0.06, 0.06):
                cyl((s, 0, 0.65), 0.008, 0.1, CHROME, seg=8)
        solid((0, 0.05, 0.5), (0.56, 0.62, 1.0))


def staff():
    x0, y0, x1, y1 = D + IN, IN, F_ - IN, N
    room('staff', x0, y0, x1, y1, LOW, 'tile:#c9c6bd', ROOM, rail=BLACK, skirting=BLACK)
    panels(LOW, 'staff', (15.2, 18.4), (2.0, 5.6), lamps=((16.8, 4.0),))
    with into('staff'):
        counter(x0 + 0.32, 5.6, 90, 3.4, 0.62, '#2e5f7d', sink=0.6, uppers=True)
        for k in range(4):
            mug(x0 + 0.3, 4.6 + 0.13 * k, 0.9, PAINTS[k])
        thing('table', 16.0, 2.3, 0, 90)
        for s, t in ((-1, 90), (1, -90)):
            thing('waiting-chair-blue', 16.0 + s * 0.78, 2.3 - 0.3 * s, 0, t)
        mug(15.9, 2.5, 0.752, SIGNAL)
        with at(16.05, 2.0, 0.752, 20):
            forms(0, 0, 0, 0, 'checklist', 2)
        lockers(x1 - 0.26, 6.2, 5, -90, colour='#2e5f7d')
        cooler(15.0, 0.4, 180)
        board(16.0, y0, 1.7, 1.5, 0.9, '+y')
        pinned(['note0', 'note1', 'note2', 'checklist', 'leaflet0'], 16.0, y0, 1.7, 1.35, 0.8, '+y', 0.22, 2)
        nameplate('s_keys', x1, 3, '-x', 2.62, 0.7)
        nameplate('s_exit', 18, y1, '-y', 2.505, 0.45)
        nameplate('s_exit', 18, y0, '+y', 2.62, 0.45)
        thing('wall-clock', x0 + 0.03, 2.4, 2.1, 90)
        bin_(14.9, 7.2, 0.17, 0.5)


def keys():
    x0, y0, x1, y1 = F_ + IN, IN, E, N
    room('keys', x0, y0, x1, y1, LOW, 'carpet:#4a5a66', ROOM, rail=BLACK, skirting=BLACK)
    panels(LOW, 'keys', (22.8,), (2.0, 5.6), lamps=((22.8, 4.0),))
    with into('keys'):
        workdesk(23.6, 3.4, 90, 33, 'records', 1.8, ASH, second='loan')
        with at(22.6, y1, 0):                                  # every car's keys on its own hook
            box((0, -0.05, 1.6), (2.4, 0.1, 1.3), 'steel:#3b4046:1', 0.01)
            box((0, -0.102, 1.6), (2.28, 0.006, 1.18), 'smooth:#e6e3da:1', 0)
            r = random.Random(6)
            for j in range(4):
                for k in range(12):
                    u, z = -1.03 + 0.187 * k, 2.08 - 0.29 * j
                    cyl((u, -0.115, z), 0.006, 0.03, CHROME, 'y', 8, 0)
                    if r.random() < 0.78:
                        box((u, -0.122, z - 0.06), (0.035, 0.01, 0.075), DARK, 0.005)
                        box((u + 0.01, -0.124, z - 0.14), (0.045, 0.006, 0.07), f'smooth:{r.choice(PAINTS)}:1', 0.003)
        with at(x0 + 0.45, 6.9, 0, 90):                         # the safe
            box((0, 0, 0.5), (0.8, 0.7, 1.0), 'steel:#3d5247:1', 0.02, col=True)
            box((0, -0.36, 0.5), (0.68, 0.03, 0.86), 'steel:#4a6355:1', 0.01)
            cyl((-0.1, -0.39, 0.56), 0.07, 0.04, CHROME, 'y', 24)
            for k in range(3):
                with at(m=Matrix.Translation((0.14, -0.4, 0.5)) @ Matrix.Rotation(math.tau * k / 3, 4, 'Y')):
                    cyl((0, 0, 0.06), 0.01, 0.12, CHROME, seg=8)
        for k in range(3):
            thing('filing-cabinet', x0 + 0.42, 0.55 + 0.62 * k, 0, 90)
        thing('shelves', 24.9, 0.5, 0, 180)
        for j in range(4):
            folders(24.6 + 0.1 * j, 0.5, 0.35 + 0.42 * j, 5, 180, j)
        framed('team', 22.9, y0, 1.8, 1.2, '+y', BLACK, 0.04)
        pot(25.1, 7.1, 1.2)


def everything():
    sheet('dealer_signs')
    windows()
    doorways()
    for part in (showroom, desk, finance, lounge, delivery, studio, staff, keys):
        part()
