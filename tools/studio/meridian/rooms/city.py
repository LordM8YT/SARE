"""The inside of City Hall, in the building's own metres (see places_civic.city_hall), its floor at z = 0."""
from PIL import ImageFont

from roomparts import *

H, LOW, FEAST = 5.87, 4.7, 5.2       # the hall and the council chamber, the offices, the ceremony room
IN = 0.08                            # half an inside wall
FAR = ('hall_big', 'reception', 'dais')
HIDDEN = ('dome', 'mayor', 'meeting', 'records', 'staff', 'office', 'ceremony')
SEA, DEEP, CLAY, IVORY = '#1d6f7a', '#123f47', '#a8583e', '#f4ecda'
RED, TEAL, GOLD, PALE = 'terrazzo:#8f4a36', 'terrazzo:#2f6f74', 'terrazzo:#c99a52', 'terrazzo:#efe5cf'
CREAM_WALL, WHITE_WALL = 'plaster:#f1e7d0', 'plaster:#f3ead6'
HALL = [(1.05, 'terrazzo:#a86a52'), (H, CREAM_WALL)]
OFFICE = [(1.05, 'plaster:#7fa3a2'), (LOW, 'plaster:#f1e9d8')]
STATE = [(1.5, WALNUT), (LOW, 'plaster:#3b6b70')]
CX, CY, R = 0.0, -4.0, 4.9           # the dome: its middle and how wide it is
SIDE = (-15.667, -11.0, -6.333, -1.667, 3.0, 7.667)


# --- Openings ----------------------------------------------------------------------------------------------------------------

def windows():
    for s in (-1, 1):
        for x in (14.9375, 18.8125, 22.6875, 26.5625):
            tall_window('y', -19.5, s * x, 1.6, 1.0, 4.6, 1)
        for y in SIDE:
            tall_window('x', s * 29.5, y, 1.6, 1.0, 4.6, -s, 0.0 if y < -4 else 0.25)
    for k in range(-5, 6):
        tall_window('y', 11.5, 56 / 11 * k, 1.6, 1.0, 4.6, -1, 0.0 if abs(k) < 3 else 0.25)


def doorways():
    leaf_glass('wing_front', 1.3, mat='metal:#c9a64e:1')
    leaf_glass('wing_side', 0.85, mat='metal:#c9a64e:1')
    leaf_wood('wing_hall', 0.9, mat=WALNUT)
    leaf_wood('wing_wood', 1.0, mat=WALNUT)
    leaf_wood('wing_plain', 1.0, glass=False, mat=WALNUT)
    leaf_steel('wing_steel', 1.1, colour='#3f6a6e')
    leaf_low('wing_low', 1.0)
    for name, x, w, model in (('front', 0, 2.6, 'wing_front'), ('front west', -5.6, 1.7, 'wing_side'), ('front east', 5.6, 1.7, 'wing_side')):
        doorway(name, 'y', -19.75, x, w, model, 88, True, 0.5, GILT, floor=TEAL, prompt='Open / close the doors')
        opening('y', -19.5, x - w / 2, x + w / 2, 0, 2.32)      # the outer walls are thicker than a doorway looks for
        opening('y', -19.5, x - w / 2, x + w / 2, 2.62, 3.77)
        with into('frames'):
            for s in (-1, 1):
                box((x + s * (w / 2 + 0.04), -19.48, 3.2), (0.09, 0.05, 1.33), GILT, 0.008)
                box((x, -19.48, 3.2 + s * 0.62), (w + 0.17, 0.05, 0.09), GILT, 0.008)
    doorway('back', 'y', 11.75, -13.4, 1.1, 'wing_steel', 88, thick=0.5, mat='steel:#3f6a6e:1', floor='concrete:#a8a49a')
    opening('y', 11.5, -13.95, -12.85, 0, 2.32)
    doorway('job centre', 'x', -12, -12, 1.8, 'wing_hall', 92, True, mat=WALNUT, prompt='Open / close the doors')
    doorway('licences', 'x', -12, -1, 1.8, 'wing_hall', 92, True, mat=WALNUT, prompt='Open / close the doors')
    doorway('council', 'x', 12, -13.5, 1.8, 'wing_hall', -92, True, mat=WALNUT, prompt='Open / close the doors')
    doorway('ceremony', 'y', 4.5, 8.5, 1.8, 'wing_hall', 92, True, mat=WALNUT, prompt='Open / close the doors')
    doorway('office', 'x', 12, 0.5, 1.0, 'wing_wood', -92, mat=WALNUT)
    doorway('mayor', 'x', 17.8, 0.5, 1.0, 'wing_plain', -92, mat=WALNUT)
    doorway('meeting', 'y', 4.5, 14.9, 1.0, 'wing_wood', 92, mat=WALNUT)
    doorway('council side', 'y', -4, 12.9, 1.0, 'wing_plain', 92, mat=WALNUT)
    doorway('records', 'y', 4.5, -21.5, 1.0, 'wing_plain', 92, mat=WALNUT)
    doorway('staff', 'y', 4.5, -14.4, 1.0, 'wing_plain', 92, mat=WALNUT)
    door('desk gate', 'wing_low', (3.2, 2.7, 0), 90, -92, 'Open / close the gate')
    door('counter gate', 'wing_low', (-16.2, 2.6, 0), 90, 92, 'Open / close the gate')


# --- Things of a city hall -------------------------------------------------------------------------------------------------------

def sconce(axis_x, y, look, z=2.35):
    """A lamp on a flat pier against the wall x = axis_x; look: +1 or -1 into the room."""
    x = axis_x + look * 0.08
    box((x, y, (H - 0.5) / 2), (0.16, 0.56, H - 0.5), WHITE_WALL, 0.02)
    box((x + look * 0.02, y, 0.5), (0.2, 0.64, 1.0), RED, 0.015)
    for h, w in ((H - 0.7, 0.64), (H - 0.56, 0.74)):
        box((x + look * 0.02, y, h), (0.22, w, 0.09), GILT, 0.01)
    x += look * 0.2
    lathe([(0.02, 0), (0.1, 0.12), (0.17, 0.32), (0.155, 0.32), (0.09, 0.14)], 'glow:#ffe9bd', 16, (x, y, z))
    lathe([(0, 0), (0.03, 0.02), (0.05, 0.08), (0, 0.1)], GILT, 12, (x, y, z - 0.07))
    light((x + look * 0.15, y, z + 0.4), 16, (0.3, 0.3), '#ffe2b0')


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


def kiosk(x, y, turn=0):
    """A standing screen that finds a job."""
    with at(x, y, 0, turn):
        box((0, 0, 0.03), (0.62, 0.5, 0.06), IRON, 0.012)
        box((0, 0.06, 0.62), (0.34, 0.12, 1.2), f'smooth:{DEEP}:1', 0.02)
        with at(m=Matrix.Translation((0, 0.0, 1.32)) @ Matrix.Rotation(math.radians(-14), 4, 'X')):
            box((0, 0.03, 0), (0.6, 0.06, 0.88), f'smooth:{SEA}:1', 0.02)
            pic('kiosk', (0, -0.002, 0.0), 0.53, glow=1)
        box((0, -0.1, 0.8), (0.4, 0.2, 0.03), STEEL, 0.006)
        solid((0, 0, 0.85), (0.6, 0.4, 1.7))


def tickets(x, y, turn=0):
    with at(x, y, 0, turn):
        lathe([(0, 0), (0.2, 0), (0.2, 0.02), (0.05, 0.05), (0.04, 0.9), (0, 0.9)], STEEL, 20)
        box((0, 0, 1.08), (0.32, 0.22, 0.4), f'smooth:{SEA}:1', 0.02)
        box((0, -0.112, 1.16), (0.24, 0.004, 0.12), 'glow:#e8f4f0', 0)
        cyl((0, -0.12, 1.03), 0.035, 0.03, 'gloss:#c9602c:1', 'y', 18)
        box((0, -0.13, 0.94), (0.08, 0.04, 0.002), 'paper:#fbf8f0', 0)
        solid((0, 0, 0.65), (0.36, 0.3, 1.3))


def town_model(x, y, turn=0):
    """Port Meridian in wood and card under a glass lid."""
    r = random.Random(11)
    with at(x, y, 0, turn):
        box((0, 0, 0.42), (3.2, 1.9, 0.72), WALNUT, 0.015)
        box((0, 0, 0.05), (3.06, 1.76, 0.1), DARK, 0)
        box((0, 0, 0.8), (3.3, 2.0, 0.06), GILT, 0.01)
        slab(-1.56, 1.56, -0.92, 0.92, 0.832, 'smooth:#d8c9a4:1', step=4, col=False)
        slab(-1.56, 1.56, -0.92, -0.5, 0.836, 'gloss:#3f8f98:1', step=4, col=False)
        for k in range(3):                                   # hills at the back
            lathe([(0.42 - 0.08 * k, 0), (0.3 - 0.06 * k, 0.1 + 0.02 * k), (0.12, 0.17 + 0.03 * k), (0, 0.19 + 0.03 * k)], 'cloth:#7f9a62', 18, (-1.1 + 0.55 * k, 0.5, 0.83))
        for i in range(12):
            for j in range(6):
                u, v = -1.45 + 0.265 * i, -0.38 + 0.215 * j
                if (i, j) in ((6, 2), (7, 2)) or (i < 6 and j > 2) or r.random() < 0.08:
                    continue
                tall = r.uniform(0.04, 0.12) + (0.18 * r.random() if 4 < i < 9 and j < 4 else 0)
                for q in (-1, 1):
                    h = tall * r.uniform(0.7, 1.1)
                    box((u + q * 0.05, v + r.uniform(-0.01, 0.01), 0.833 + h / 2), (0.085, 0.13, h), r.choice(('smooth:#f4ead2:1', 'smooth:#c98468:1', 'smooth:#8fb0ac:1', 'smooth:#e4cfa0:1')), 0)
        box((0.23, 0.05, 0.86), (0.2, 0.12, 0.06), 'smooth:#f6eeda:1', 0.002)      # this very house
        lathe([(0.045, 0), (0.045, 0.05), (0.03, 0.085), (0, 0.1)], 'gloss:#4f8d80:1', 14, (0.23, 0.05, 0.89))
        for k in range(4):
            box((-1.2 + 0.6 * k, -0.62 - 0.05 * (k % 2), 0.84), (0.14, 0.04, 0.02), 'smooth:#f6eeda:1', 0.004, rot=(0, 0, 14 * k))
        lathe([(0.03, 0), (0.02, 0.2), (0.028, 0.2), (0.0, 0.25)], 'gloss:#c9604a:1', 12, (1.38, -0.62, 0.835))
        for s in (-1, 1):
            box((0, s * 0.96, 1.05), (3.16, 0.012, 0.44), 'glass:#cfe0e2:.10', 0)
            box((s * 1.58, 0, 1.05), (0.012, 1.92, 0.44), 'glass:#cfe0e2:.10', 0)
            for t in (-1, 1):
                box((s * 1.58, t * 0.96, 1.05), (0.025, 0.025, 0.46), GILT, 0.004)
        box((0, 0, 1.275), (3.18, 1.94, 0.012), 'glass:#cfe0e2:.08', 0)
        letters('PORT MERIDIAN', (0, -0.955, 0.45), 0.2, 0.012, GILT, 'truetype/freefont/FreeSerifBold.ttf')
        solid((0, 0, 0.64), (3.3, 2.0, 1.28))


def charter_case(x, y, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, 0.45), (1.0, 0.7, 0.9), WALNUT, 0.015)
        box((0, 0, 0.05), (1.06, 0.76, 0.1), GILT, 0.01)
        with at(m=Matrix.Translation((0, 0, 1.0)) @ Matrix.Rotation(math.radians(24), 4, 'X')):
            box((0, 0, 0), (0.96, 0.7, 0.03), f'cloth:{CLAY}', 0.004)
            with at(0, 0, 0.018):
                pic('charter', (0, 0, 0), 0.46, face='up')
        for s in (-1, 1):
            box((0, s * 0.35, 1.2), (0.98, 0.01, 0.6), 'glass:#cfe0e2:.10', 0)
            box((s * 0.49, 0, 1.2), (0.01, 0.7, 0.6), 'glass:#cfe0e2:.10', 0)
            for t in (-1, 1):
                box((s * 0.49, t * 0.35, 1.2), (0.022, 0.022, 0.62), GILT, 0.004)
        box((0, 0, 1.51), (1.02, 0.74, 0.03), GILT, 0.008)
        solid((0, 0, 0.76), (1.04, 0.74, 1.52))


def pew(x, y, turn, wide, mat=WALNUT, cushion=CLAY):
    """A bench with a solid back; people look towards -y."""
    with at(x, y, 0, turn):
        box((0, 0, 0.42), (wide, 0.46, 0.05), mat, 0.01)
        box((0, -0.01, 0.465), (wide - 0.12, 0.42, 0.05), f'cloth:{cushion}', 0.018)
        box((0, 0.25, 0.66), (wide, 0.04, 0.56), mat, 0.008, rot=(-7, 0, 0))
        box((0, 0.29, 0.95), (wide + 0.02, 0.07, 0.05), mat, 0.012)
        n = max(2, round(wide / 1.6) + 1)
        for k in range(n):
            u = -wide / 2 + 0.03 + (wide - 0.06) * k / (n - 1)
            box((u, 0.02, 0.3), (0.05, 0.5, 0.6), mat, 0.01)
        solid((0, 0.02, 0.23), (wide, 0.5, 0.46))
        solid((0, 0.28, 0.5), (wide, 0.08, 1.0))


def flowers(x, y, z=0.0, s=1.0, seed=1, count=26):
    """A round bunch of flowers with its middle at z."""
    r = random.Random(seed)
    for k in range(count):
        t, h = k * 2.39996, 1 - 2 * (k + 0.5) / count
        q = math.sqrt(1 - h * h)
        p = Vector((q * math.cos(t), q * math.sin(t), h)) * 0.16 * s * r.uniform(0.85, 1.15)
        c = r.choice(('#f4e6e0', '#e89a86', '#f7d9a0', '#c9604a', '#f4ecda', '#6f9a62', '#5d8a5a'))
        e = 0.05 * s * r.uniform(0.8, 1.2)
        lathe([(0, -e), (e, 0), (0, e)], f'cloth:{c}', 6, (x + p.x, y + p.y, z + p.z), rot=(r.uniform(0, 60), r.uniform(0, 60), 0))


def vase(x, y, seed, high=1.0):
    lathe([(0.17, 0), (0.17, 0.05), (0.07, 0.1), (0.06, high - 0.1), (0.14, high), (0, high)], WHITE_WALL, 20, (x, y, 0))
    lathe([(0.07, 0), (0.1, 0.12), (0.06, 0.24), (0.08, 0.28), (0, 0.27)], GILT, 18, (x, y, high))
    flowers(x, y, high + 0.42, 1.5, seed, 34)
    solid((x, y, high / 2), (0.34, 0.34, high))


def gold_star(p, n, r):
    """An eight-pointed star at p that looks along n."""
    q = Vector(n).normalized().to_track_quat('Z', 'Y').to_matrix().to_4x4()
    with at(m=Matrix.Translation(p) @ q):
        o = [((r if k % 2 == 0 else r * 0.42) * math.cos(math.tau * k / 16), (r if k % 2 == 0 else r * 0.42) * math.sin(math.tau * k / 16), 0) for k in range(16)]
        emit([(0, 0, 0.012)] + o, [(0, 0, 1)] * 17, [[0, k + 1, (k + 1) % 16 + 1] for k in range(16)], GILT)


# --- The hall and its dome ------------------------------------------------------------------------------------------------------

def dome():
    foot, spring, high = H, 10.7, 4.7                        # the drum's foot, where the dome starts, how high it is
    with into('dome_shell'):
        zs = np.linspace(spring, foot, 9)
        lathe([(R, z) for z in zs], CREAM_WALL, 48, (CX, CY, 0))
        arc = [(R * math.sin(t), spring + high * math.cos(t)) for t in np.linspace(0.17, math.pi / 2, 14)]
        lathe(arc, 'plaster:#2c6a72', 48, (CX, CY, 0))
    with into('dome_things'):
        lathe([(R - 0.02, 7.2), (R - 0.02, 6.3)], 'plaster:#1f5a62', 48, (CX, CY, 0))
        for z, d in ((foot + 0.06, 0.16), (6.24, 0.1), (7.24, 0.1), (spring - 0.02, 0.22)):
            lathe([(R, z + d / 2), (R - d, z + d / 2 - 0.02), (R - d, z - d / 4), (R, z - d / 2)], GILT, 48, (CX, CY, 0))
        # the city's name all the way round, read from below
        words = 'CITY OF PORT MERIDIAN  \u2022  MANY HANDS, ONE HARBOUR  \u2022  SINCE 1868  \u2022  '
        font = ImageFont.truetype('/usr/share/fonts/truetype/freefont/FreeSerifBold.ttf', 100)
        wide = [font.getlength(c) + 9 for c in words]
        step, a = math.tau / sum(wide), math.pi / 2 + 10.5 * 75 * math.tau / sum(wide)
        for c, w in zip(words, wide):
            a -= w * step / 2
            if c != ' ':
                with at(CX + (R - 0.05) * math.cos(a), CY + (R - 0.05) * math.sin(a), 6.74, math.degrees(a) - 90):
                    letters(c, (0, 0, 0), 0.62, 0.03, GILT, 'truetype/freefont/FreeSerifBold.ttf', res=2)
            a -= w * step / 2
        n = 12
        for k in range(n):
            a = math.tau * (k + 0.5) / n
            with at(CX + R * math.cos(a), CY + R * math.sin(a), 0, math.degrees(a) - 90):     # a window with a round top
                w, z0, z1 = 0.62, 7.55, 9.3
                top = [(w * math.cos(t), -0.075, z1 + w * math.sin(t)) for t in np.linspace(0, math.pi, 13)]
                emit([(-w, -0.075, z0), (w, -0.075, z0)] + top, [(0, -1, 0)] * 15, [list(range(15))], 'glow:#d3e6ee')
                tube([(-w, -0.09, z0)] + [(x, -0.09, z) for x, _, z in top[::-1]] + [(w, -0.09, z0)], 0.05, WHITE_WALL, 6)
                box((0, -0.09, z0 - 0.04), (2 * w + 0.24, 0.12, 0.1), WHITE_WALL, 0.012)
                box((0, -0.09, (z0 + z1 + w) / 2), (0.035, 0.03, z1 + w - z0), GILT, 0.003)
                for z in (8.1, 8.7, 9.3):
                    box((0, -0.09, z), (2 * w, 0.03, 0.035), GILT, 0.003)
                light((0, -0.6, 9.4), 60, (1.0, 0.5), '#dcebf2')
            a = math.tau * k / n
            with at(CX + R * math.cos(a), CY + R * math.sin(a), 0, math.degrees(a) - 90):     # a pier between two
                box((0, -0.06, 8.9), (0.42, 0.14, 3.2), WHITE_WALL, 0.02)
                box((0, -0.08, 10.36), (0.54, 0.2, 0.16), GILT, 0.015)
                box((0, -0.08, 7.42), (0.5, 0.18, 0.14), GILT, 0.015)
        for k in range(n):                                  # ribs, and stars between them
            a = math.tau * k / n
            tube([(CX + (R - 0.03) * math.sin(t) * math.cos(a), CY + (R - 0.03) * math.sin(t) * math.sin(a), spring + (high - 0.03) * math.cos(t)) for t in np.linspace(0.2, math.pi / 2, 12)],
                 0.075, WHITE_WALL, 6)
            for j, (t, u, s) in enumerate(((1.42, 0.5, 0.32), (1.18, 0.27, 0.2), (1.18, 0.73, 0.2), (0.96, 0.5, 0.26), (0.7, 0.5, 0.19), (0.46, 0.5, 0.14))):
                b = a + math.tau * u / n
                p = Vector(((R - 0.03) * math.sin(t) * math.cos(b), (R - 0.03) * math.sin(t) * math.sin(b), (high - 0.03) * math.cos(t)))
                gold_star((CX + p.x, CY + p.y, spring + p.z), -p, s)
        for t in (0.84, 0.18):
            q, z = (R - 0.02) * math.sin(t), spring + (high - 0.02) * math.cos(t)
            lathe([(q + 0.09, z), (q, z - 0.09), (q - 0.09, z), (q, z + 0.06)], GILT, 48, (CX, CY, 0))
        z = spring + high * math.cos(0.17)
        lathe([(0, z + 0.02), (R * math.sin(0.17), z + 0.02)], 'glow:#e2f0f6', 40, (CX, CY, 0))
        ring_lamp(CX, CY, spring + 4.6, 1.5, 7.4)
        light((CX, CY, z - 0.1), 900, (1.8, 1.8), '#e6f0f4')
        light((CX, CY, 8.0), 260, (3.2, 3.2), '#ffe9c8', up=True)
        lamp('dome', (CX, CY, 7.2), '#ffe6bc', 12, 0.6, 0)


def hall():
    x0, y0, x1, y1 = -12 + IN, -19.5, 12 - IN, 4.5 - IN
    room('hall', x0, y0, x1, y1, H, 'terrazzo:#dccfb2', HALL, ceiling=None, rail=GILT, skirting=RED)
    ring = lambda r, n=48: [(CX + r * math.cos(math.tau * k / n), CY + r * math.sin(math.tau * k / n)) for k in range(n)]
    with into('hall_ceiling'):
        E, roof = 5.2, 'plaster:#f3e8cd'
        slab(x0, x1, y0, CY - E, H, roof, -1, step=0.8, col=False)
        slab(x0, x1, CY + E, y1, H, roof, -1, step=0.8, col=False)
        for s in (-1, 1):
            slab(*sorted((s * E, s * x1)), CY - E, CY + E, H, roof, -1, step=0.8, col=False)
        P = []
        for k in range(48):                                 # from the square hole to the round dome
            c, s = math.cos(math.tau * k / 48), math.sin(math.tau * k / 48)
            m = E / max(abs(c), abs(s))
            P += [(CX + R * c, CY + R * s, H), (CX + m * c, CY + m * s, H)]
        emit(P, [(0, 0, -1)] * 96, [[2 * k, (2 * k + 2) % 96, (2 * k + 3) % 96, 2 * k + 1] for k in range(48)], roof)
        for y in (-18.0, -14.6, -11.2):
            box((0, y, H - 0.2), (x1 - x0, 0.42, 0.4), 'plaster:#ecdcb6', 0.02)
            box((0, y, H - 0.41), (x1 - x0, 0.2, 0.03), GILT, 0.006)
        for x in (-7.6, 7.6):
            box((x, (y0 - 11.0) / 2, H - 0.16), (0.36, 8.4, 0.32), 'plaster:#ecdcb6', 0.02)
        for x in (x0, x1):
            box((x, (y0 + y1) / 2, H - 0.25), (0.24, y1 - y0, 0.5), 'plaster:#e4d1a4', 0.03)
        for y in (y0, y1):
            box((0, y, H - 0.25), (x1 - x0, 0.24, 0.5), 'plaster:#e4d1a4', 0.03)
        lathe([(6.95, H), (6.95, H - 0.4), (6.85, H - 0.44), (5.95, H - 0.44), (5.85, H - 0.4), (5.85, H)][::-1], 'plaster:#ecdcb6', 48, (CX, CY, 0))
        lathe([(6.6, H - 0.45), (6.2, H - 0.45)][::-1], GILT, 48, (CX, CY, 0))
    with into('hall_shell'):
        frame_on_floor(-11.1, -18.7, 11.1, 3.6, 0.42, RED)
        frame_on_floor(-10.55, -18.15, 10.55, 3.05, 0.07, GOLD)
        for y in (-16.4, -13.4, -10.4):                      # lozenges over the front of the hall
            for x in (-9.0, -6.0, -3.0, 3.0, 6.0, 9.0):
                flat([(x + 0.42, y), (x, y + 0.42), (x - 0.42, y), (x, y - 0.42)], 0.005, TEAL)
                flat([(x + 0.2, y), (x, y + 0.2), (x - 0.2, y), (x, y - 0.2)], 0.007, GOLD)
        for r, m, z in ((5.2, GOLD, 0.004), (5.1, RED, 0.006), (4.55, GOLD, 0.008), (4.47, PALE, 0.010), (3.3, GOLD, 0.012), (3.24, TEAL, 0.014), (2.7, GOLD, 0.016), (2.64, PALE, 0.018)):
            flat(ring(r), z, m)
        for k in range(16):                                  # a compass rose under the dome
            a, L = math.tau * k / 16, (4.3 if k % 4 == 0 else 3.1 if k % 2 == 0 else 2.2)
            tip = (CX + L * math.cos(a), CY + L * math.sin(a))
            for s, m in ((-1, GOLD if k % 4 else 'terrazzo:#d9b46a'), (1, RED if k % 2 == 0 else TEAL)):
                q = (CX + 0.95 * math.cos(a + s * 0.3), CY + 0.95 * math.sin(a + s * 0.3))
                p = [(CX, CY), tip, q] if s > 0 else [(CX, CY), q, tip]
                emit([(*v, 0.02 + 0.002 * ((k % 2 == 0) + (k % 4 == 0))) for v in p], [(0, 0, 1)] * 3, [[0, 1, 2]], m)
    with into('hall_lights'):
        for k, (x, y) in enumerate(((-9.6, -16.3), (0, -16.3), (9.6, -16.3), (-9.3, -7.6), (9.3, -7.6), (-9.3, 0.6), (9.3, 0.6))):
            ring_lamp(x, y, H, 0.8, 4.3, f'hall_{k}' if k < 5 else None)
        for x in (-4.6, 0, 4.6):
            spot(x, 2.4, H, 60)
        for x in (-4.4, 4.4):
            spot(x, -12.9, H, 50)
    with into('hall_big'):
        for a in (35, 55):
            for sx in (-1, 1):
                for sy in (-1, 1):
                    column(CX + sx * 6.4 * math.cos(math.radians(a)), CY + sy * 6.4 * math.sin(math.radians(a)), H - 0.44, RED, 1.12)
        for y in (-18.9, -15.4, -8.6, -4.6, 3.95):
            sconce(x0, y, 1)
        for y in (-18.9, -16.6, -10.4, -7.0, -3.2, 3.95):
            sconce(x1, y, -1)
        for s in (-1, 1):
            for x in (2.6, 8.4, 11.2):
                box((s * x, y0 + 0.06, (H - 0.5) / 2), (0.5, 0.12, H - 0.5), WHITE_WALL, 0.02)
                box((s * x, y0 + 0.07, H - 0.7), (0.6, 0.16, 0.09), GILT, 0.01)
        framed('mural_town', 0, y1, 4.05, 7.9, '-y', GILT, 0.09)
    with into('hall_things'):
        for k, x in enumerate((-10.7, -9.2, -7.7, -6.2)):
            framed(f'head{k}', x, y1, 2.35, 0.95, '-y', GILT, 0.06)
        framed('vows', 6.5, y1, 1.75, 0.8, '-y', GILT, 0.04)
        nameplate('s_ceremony', 8.5, y1, '-y', 2.68, 1.2)
        nameplate('s_jobs', x0, -12, '+x', 2.68, 1.2)
        nameplate('s_permits', x0, -1, '+x', 2.68, 1.3)
        nameplate('s_council', x1, -13.5, '-x', 2.68, 1.3)
        nameplate('s_office', x1, 0.5, '-x', 2.68, 1.0)
        for x in (-5.6, 0, 5.6):
            nameplate('s_exit', x, y0, '+y', 2.505, 0.45)
        town_model(-7.4, -15.9)
        rope([(-9.4, -14.5), (-7.4, -14.5), (-5.4, -14.5)], f'cloth:{CLAY}')
        charter_case(7.6, -16.0)
        for s in (-1, 1):                                    # what is where, on both sides of the way in
            with at(s * 2.9, -14.2, 0):
                box((0, 0, 0.04), (1.05, 0.5, 0.08), RED, 0.012)
                box((0, 0.03, 1.12), (0.92, 0.08, 2.1), WALNUT, 0.012)
                pic('directory', (0, -0.012, 1.3), 0.84)
                with at(0, 0.072, 1.3, 180):
                    pic('mural_bay' if s < 0 else 'vows', (0, 0, 0), 0.84)
                box((0, 0.03, 2.2), (1.0, 0.12, 0.07), GILT, 0.01)
                solid((0, 0.02, 1.1), (1.0, 0.4, 2.2))
        board(x0, -6.6, 1.7, 2.4, 1.25, '+x', frame=GILT)
        pinned([f'notice{k}' for k in range(4)] + ['leaflet2', 'note0', 'leaflet0', 'notice1'], x0, -6.6, 1.7, 2.3, 1.15, '+x', 0.3, 5)
        rack(x1, -5.1, '-x')
        framed('job4', x1, -8.7, 1.85, 0.8, '-x', GILT, 0.04)
        framed('job1', x1, -9.6, 1.85, 0.8, '-x', GILT, 0.04)
        for x, y, t in ((-11.35, 1.5, 90), (11.35, 2.4, -90), (11.35, -8.7, -90), (-11.35, -17.2, 90), (11.35, -17.8, -90)):
            pew(x, y, t, 1.7)
        for x, y in ((-11.2, 3.0), (11.2, -1.5), (-11.2, -9.6), (11.2, -11.6), (-3.6, -18.8), (3.6, -18.8), (-7.6, -18.8), (7.6, -18.8)):
            planter(x, y, 1.35)
        for x in (-10.0, 10.0):
            bin_(x, -18.9, 0.17, 0.6, GILT)
        box((0, -18.4, 0.008), (2.8, 1.8, 0.016), f'cloth:{DEEP}', 0.005)
        for s in (-1, 1):
            box((s * 5.6, -18.5, 0.008), (1.8, 1.6, 0.016), f'cloth:{DEEP}', 0.005)
        camera(x0 + 0.05, 2.6, 3.6, '+x', -40)
        camera(x1 - 0.05, -18.2, 3.6, '-x', -35)
        extinguisher(9.9, y1, 0.75, '-y')
        extinguisher(10.6, y0, 0.75, '+y')


def reception():
    y, y1 = 1.5, 4.5 - IN
    with into('reception'):
        box((0, y, 0.52), (6.4, 0.55, 1.04), WALNUT, 0.012)
        box((0, y - 0.01, 0.06), (6.46, 0.6, 0.12), RED, 0.01)
        box((0, y - 0.04, 1.08), (6.6, 0.74, 0.07), 'gloss:#e9e4d8:1', 0.018)
        for k in range(8):                                   # raised panels, the city's seal in the middle
            u = -2.8 + 0.8 * k
            if abs(u) > 0.5:
                box((u, y - 0.285, 0.57), (0.66, 0.025, 0.74), DARKWOOD, 0.008)
                box((u, y - 0.3, 0.57), (0.5, 0.012, 0.58), WALNUT, 0.006)
        disc('seal', (0, y - 0.275, 0.56), 0.4, seg=40, edge=GILT, thick=0.03)
        solid((0, y, 0.56), (6.5, 0.7, 1.12))
        for x, a, b in ((-3.2, 1.75, y1), (3.2, 1.75, 2.68), (3.2, 3.72, y1)):
            box((x, (a + b) / 2, 0.52), (0.14, b - a, 1.04), WALNUT, 0.01, col=True)
            box((x, (a + b) / 2, 1.075), (0.24, b - a, 0.06), 'gloss:#e9e4d8:1', 0.012)
        for k in range(9):                                   # walnut wall behind the desk, under the painting
            u = -3.6 + 0.9 * k
            box((u, y1 - 0.03, 1.3), (0.87, 0.06, 2.6), WALNUT, 0.012)
        box((0, y1 - 0.04, 2.62), (8.2, 0.1, 0.07), GILT, 0.01)
        letters('ENQUIRIES', (0, y1 - 0.08, 2.05), 0.46, 0.04, 'glow:#ffd98a', 'truetype/freefont/FreeSerifBold.ttf')
        box((0, y1 - 0.22, 0.45), (5.2, 0.36, 0.9), DARKWOOD, 0.01, col=True)
        box((0, y1 - 0.23, 0.92), (5.3, 0.4, 0.04), GILT, 0.008)
    with into('reception_things'):
        for k, x in enumerate((-1.7, 1.7)):
            box((x, y + 0.6, 0.74), (2.6, 0.68, 0.04), WALNUT, 0.008)
            solid((x, y + 0.6, 0.38), (2.6, 0.68, 0.76))
            with at(x - 0.3, y + 0.55, 0.76, 164 + 20 * k):
                screen('records', 0, 0, 0, 0.52, tilt=-4)
            thing('keyboard', x - 0.25, y + 0.8, 0.76, 174)
            thing('telephone', x + 0.55, y + 0.6, 0.76, 160)
            thing('office-chair', x - 0.1, y + 1.4, 0, 12 - 26 * k)
            folders(x + 0.95, y + 0.6, 0.76, 4 + k, 8, 3 + k)
            forms(x - 0.7, y - 0.16, 1.115, 4, 'form', 5)
            forms(x + 0.5, y - 0.18, 1.115, -5, f'leaflet{k}', 6)
            pens(x - 0.35, y - 0.05, 1.115)
        bankers_lamp(-2.75, y, 1.115, 0, SEA)
        bankers_lamp(2.75, y, 1.115, 0, SEA)
        cyl((0.0, y - 0.1, 1.13), 0.05, 0.03, GILT, seg=20)    # a bell to ring
        lathe([(0.055, 0), (0.05, 0.03), (0.03, 0.05), (0.008, 0.055), (0.008, 0.07), (0, 0.07)], STEEL, 20, (0.0, y - 0.1, 1.145))
        flowers(0.85, y + 0.05, 1.42, 1.0, 5)
        lathe([(0.05, 0), (0.07, 0.1), (0.045, 0.2), (0.055, 0.22), (0, 0.21)], f'gloss:{SEA}:1', 16, (0.85, y + 0.05, 1.115))
        folders(-1.9, y1 - 0.24, 0.94, 6, 4, 11)
        for k in range(3):
            mug(1.5 + 0.14 * k, y1 - 0.24, 0.94, ('#f2efe6', SEA, CLAY)[k])
        for s in (-1, 1):
            flag(s * 4.55, 3.95, SEA if s < 0 else '#c98a3a', 0, 2.7)
        bin_(-2.8, 3.4)


# --- West: work and papers -------------------------------------------------------------------------------------------------------

def jobs():
    x0, y0, x1, y1 = -29.5, -19.5, -12 - IN, -4 - IN
    room('jobs', x0, y0, x1, y1, LOW, 'carpet:#6f8784', OFFICE, rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'jobs', (-27, -23.2, -19.4, -15.6), (-17.4, -13.6, -9.8, -6.0), 0, 92, ((-25.1, -13.6), (-17.5, -15.5), (-17.5, -7.9)))
    with into('jobs_things'):
        letters('FIND YOUR NEXT JOB', (-19.6, y1 - 0.03, 3.72), 0.42, 0.04, f'gloss:{CLAY}:1')
        for s in (-1, 1):
            screen('vacancies', -19.6 + s * 1.55, y1 - 0.02, 1.65, 2.7, stand=0)
        framed('mural_work', -26.2, y1, 2.35, 4.4, '-y', GILT, 0.07)
        for k in range(5):
            framed(f'job{k}', x1, -5.0 - 1.12 * k, 1.85, 0.9, '-x', WALNUT, 0.04)
        for k in range(4):
            kiosk(-22.2 + 1.75 * k, -6.4, 0)
        for k, y in enumerate((-17.4, -14.0, -10.6, -7.4)):  # advisers by the windows
            with at(-26.6, y, 0, -90):
                workdesk(0, 0, 0, 61 + k, ('records', 'vacancies')[k % 2], 1.8, WALNUT, visitor=True)
            if k:
                low_screen(-28.6, y - 1.65, -25.4, y - 1.65)
            with at(-26.2, y + 0.55, 0.753, 90):
                box((0, 0, 0.09), (0.24, 0.012, 0.18), f'smooth:{SEA}:1', 0.004, rot=(-12, 0, 0))
        for y, t in ((-11.0, 0), (-13.2, 180)):               # somewhere to wait
            for k in range(5):
                thing('waiting-chair-teal', -21.2 + 0.72 * k, y, 0, t)
        box((-19.8, -12.1, 0.4), (2.6, 0.7, 0.05), WALNUT, 0.012)
        for a in (-1, 1):
            box((-19.8 + a, -12.1, 0.19), (0.08, 0.6, 0.38), IRON, 0.008)
        solid((-19.8, -12.1, 0.21), (2.6, 0.7, 0.42))
        for k in range(5):
            with at(-20.8 + 0.5 * k, -12.1 + 0.08 * (k % 2), 0.426, 14 - 9 * k):
                box((0, 0, 0.004), (0.18, 0.25, 0.007), 'paper:#fbf8f0', 0)
                pic(f'leaflet{k % 3}', (0, 0, 0.0085), 0.175, face='up')
        for x in (-20.7, -16.9):
            thing('sofa', x, -18.9, 0, 180)
        rack(-13.0, y1, '-y')
        board(x1, -16.4, 1.7, 2.6, 1.3, '-x', frame=WALNUT)
        pinned(['job0', 'note0', 'job3', 'form', 'job2', 'notice1', 'job4', 'note2', 'job1'], x1, -16.4, 1.7, 2.5, 1.2, '-x', 0.32, 9)
        pew(-12.45, -16.4, -90, 2.0)
        counter(-15.0, y1 - 0.28, 0, 1.6, 0.5, '#4d8488', None, 0.9, WALNUT)
        with at(-15.3, y1 - 0.28, 0.935):                     # coffee for those who wait
            box((0, 0, 0.18), (0.3, 0.34, 0.36), 'gloss:#22262a:1', 0.02)
            box((0, -0.172, 0.27), (0.2, 0.006, 0.05), 'glow:#ffd27a', 0)
        for k in range(4):
            mug(-14.95 + 0.13 * k, y1 - 0.3, 0.935, ('#f2efe6', SEA, CLAY, '#f2efe6')[k])
        cooler(-29.1, -5.2, 90)
        thing('wall-clock', -23.4, y1 - 0.02, 3.4, 0, 1.3)
        nameplate('s_exit', x1, -12, '-x', 2.68, 0.62)
        for x, y in ((-28.9, -18.9), (-12.7, -18.9), (-12.7, -13.7), (-24.6, -4.6), (-24.8, -18.9)):
            thing('plant', x, y, 0, 40 * x, 1.4)
        bin_(-22.0, -12.1)
        camera(x0 + 0.05, -4.6, 3.6, '+x', -40)
        extinguisher(x1, -10.55, 0.75, '-x')


def permits():
    x0, y0, x1, y1 = -29.5, -4 + IN, -12 - IN, 4.5 - IN
    room('permits', x0, y0, x1, y1, LOW, 'terrazzo:#cfd0c2', OFFICE, rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'permits', (-27.4, -23.8, -20.2, -16.6, -13.6), (-2.0, 3.1), 0, 86, ((-25.6, -2.0), (-16.6, -2.0)))
    y, a, b = 1.6, x0, -16.2
    with into('permits_big'):
        box(((a + b) / 2, y, 0.52), (b - a, 0.5, 1.04), 'wood:#8a5a38', 0.01)
        box(((a + b) / 2, y - 0.01, 0.06), (b - a, 0.54, 0.12), RED, 0.008)
        box(((a + b) / 2, y - 0.03, 1.07), (b - a + 0.1, 0.68, 0.06), 'gloss:#e9e4d8:1', 0.015)
        solid(((a + b) / 2, y, 0.55), (b - a, 0.64, 1.1))
        n = 4
        for k in range(n * 5 + 1):
            u = a + (b - a) * k / (n * 5)
            box((min(max(u, a + 0.05), b - 0.05), y - 0.265, 0.57), (0.06, 0.035, 0.86), GILT if k % 5 == 0 else WALNUT, 0.008)
        for k in range(n + 1):
            u = min(max(a + (b - a) * k / n, a + 0.06), b - 0.06)
            box((u, y + 0.06, 1.8), (0.09, 0.09, 1.42), WALNUT, 0.008)
            if 0 < k < n:
                box((u, y - 0.14, 1.42), (0.035, 0.46, 0.66), WALNUT, 0.008)
        box(((a + b) / 2, y + 0.06, 2.72), (b - a, 0.16, 0.5), WALNUT, 0.012)       # numbers over the windows
        for z in (2.46, 2.98):
            box(((a + b) / 2, y + 0.06, z), (b - a, 0.2, 0.05), GILT, 0.008)
        for k in range(n):
            u = a + (b - a) * (k + 0.5) / n
            w = (b - a) / n
            for s in (-1, 1):
                box((u + s * (w / 4 + 0.22), y + 0.06, 1.77), (w / 2 - 0.5, 0.01, 1.34), 'glass:#b8cdd2:.10', 0)
            box((u, y + 0.06, 1.95), (0.92, 0.01, 0.98), 'glass:#b8cdd2:.10', 0)
            tube([(u - 0.46, y + 0.06, 1.1), (u - 0.46, y + 0.06, 1.46), (u + 0.46, y + 0.06, 1.46), (u + 0.46, y + 0.06, 1.1)], 0.014, GILT, 8)
            disc(f't{k}', (u, y - 0.022, 2.72), 0.19, seg=28, edge=GILT, thick=0.012)
            solid((u, y + 0.06, 1.8), (w, 0.06, 1.4))
        for q0, q1 in ((1.8, 2.58), (3.62, y1)):
            box((b, (q0 + q1) / 2, 0.52), (0.14, q1 - q0, 1.04), WALNUT, 0.01, col=True)
            box((b, (q0 + q1) / 2, 1.07), (0.24, q1 - q0, 0.06), 'gloss:#e9e4d8:1', 0.012)
    with into('permits_things'):
        for k in range(n):
            u = a + (b - a) * (k + 0.5) / n
            box((u, y + 0.6, 0.74), (2.6, 0.66, 0.04), WALNUT, 0.008)
            solid((u, y + 0.6, 0.38), (2.6, 0.66, 0.76))
            with at(u - 0.6, y + 0.52, 0.76, 158):
                screen('records', 0, 0, 0, 0.5, tilt=-4)
            thing('keyboard', u - 0.5, y + 0.78, 0.76, 172)
            thing('office-chair', u - 0.2, y + 1.38, 0, 14 * (k % 3) - 12)
            forms(u + 0.15, y + 0.7, 0.76, 178, count=3 + k)
            folders(u + 0.95, y + 0.62, 0.76, 3 + k % 3, 6, 20 + k)
            pens(u + 0.45, y + 0.42, 0.76)
            forms(u - 0.75, y - 0.18, 1.1, 5, 'form', 4)
            if k in (0, 3):                                  # machines that print cards
                with at(u + 0.5, y + 0.6, 0.76, 180):
                    box((0, 0, 0.13), (0.34, 0.4, 0.26), 'smooth:#dfe3e0:1', 0.02)
                    box((0, -0.21, 0.08), (0.2, 0.06, 0.02), DARK, 0.004)
                    box((0.1, -0.202, 0.2), (0.08, 0.004, 0.04), 'glow:#8fe0b0', 0)
        for k, x in enumerate((-28.6, -26.9, -25.2)):
            counter(x, y1 - 0.22, 0, 1.6, 0.42, '#4d8488', None, 0.9, WALNUT)
            folders(x - 0.3, y1 - 0.24, 0.935, 5 - k, 8, 31 + k)
        framed('idcard', -28.2, y1, 1.95, 1.2, '-y', WALNUT, 0.04)
        framed('rota', -26.2, y1, 1.95, 1.1, '-y', WALNUT, 0.04)
        framed('plan', -18.7, y1, 2.0, 1.9, '-y', WALNUT, 0.04)
        for x in (-24.0, -23.4):
            thing('filing-cabinet', x + 0.1, y1 - 0.36, 0, 0)
        nameplate('s_records', -21.5, y1, '-y', 2.62, 0.8)
        nameplate('s_staff', -14.4, y1, '-y', 2.62, 0.8)
        nameplate('s_exit', x1, -1, '-x', 2.68, 0.62)
        # the public side
        for x in (-23.6, -19.4):
            for k in range(4):
                thing('waiting-chair-teal', x + 0.72 * k, -2.3, 0, 180)
        tickets(-13.4, 1.2, 180)
        screen('fees', x1 - 0.02, 2.55, 1.55, 1.9, '-x', 0)
        with at(-17.2, 1.3, 3.25):
            screen('queue', 0, 0, 0, 1.0, stand=0)
            tube([(0, 0.02, 0.6), (0, 0.02, LOW - 3.25)], 0.012, IRON, 6)
        framed('eyes', x0, 0.6, 1.8, 0.62, '+x', WALNUT, 0.03)
        framed('leaflet1', -16.1, y0, 1.85, 0.8, '+y', WALNUT, 0.04)
        framed('leaflet0', -15.0, y0, 1.85, 0.8, '+y', WALNUT, 0.04)
        framed('mural_bay', -19.6, y0, 2.6, 2.7, '+y', GILT, 0.05)
        with at(-26.4, -3.05, 0, 180):                        # a box to have one's picture taken in
            m = f'smooth:{SEA}:1'
            box((0, 0, 0.05), (2.0, 1.3, 0.1), IRON, 0.01)
            box((-0.55, 0, 1.05), (0.9, 1.3, 2.0), m, 0.02)
            box((0.97, 0, 1.05), (0.06, 1.3, 2.0), m, 0.012)
            box((0.42, 0.62, 1.05), (1.08, 0.05, 2.0), 'smooth:#e8eef0:1', 0.004)
            box((0, 0, 2.1), (2.06, 1.36, 0.12), m, 0.02)
            box((0, -0.69, 2.1), (1.5, 0.01, 0.09), 'glow:#ffe9bd', 0)
            for k in range(9):
                cyl((0.0 + 0.055 * k, -0.6, 1.3), 0.032, 1.4, f'cloth:{CLAY}', seg=8, bevel=0)
            cyl((0.45, 0.1, 0.32), 0.17, 0.05, DARK, seg=20)
            cyl((0.45, 0.1, 0.2), 0.03, 0.24, STEEL, seg=10)
            box((-0.09, 0.05, 1.35), (0.02, 0.4, 0.5), DARK, 0.004)
            cyl((-0.075, 0.05, 1.42), 0.05, 0.02, 'glass:#22343c:.9', 'x', 18)
            pic('idcard', (-0.55, -0.6525, 1.5), 0.6)
            box((-0.55, -0.655, 1.0), (0.2, 0.01, 0.1), DARK, 0.003)
            light((0.45, 0, 2.0), 12, (0.4, 0.4))
            solid((0, 0, 1.05), (2.0, 1.3, 2.1))
        for x, y_ in ((-29.0, -3.4), (-12.7, 0.6), (-12.7, 3.9)):
            thing('plant', x, y_, 0, 40 * x, 1.4)
        bin_(-16.0, 0.9)
        camera(x1 - 0.05, -3.5, 3.6, '-x', 35)
        extinguisher(-13.1, y0, 0.75, '+y')


def records():
    x0, y0, x1, y1 = -29.5, 4.5 + IN, -17.8 - IN, 11.5
    room('records', x0, y0, x1, y1, LOW, 'wood:#a88a66', [(LOW, 'plaster:#e6dfcc')], rail=None, skirting=DARKWOOD)
    panels(LOW, 'records', (-26.4, -22.6, -19.2), (6.2, 9.6), 0, 70, ((-24.5, 6.2), (-19.2, 9.6)))
    with into('records_things'):
        for k, x in enumerate((-27.6, -25.5, -23.4)):         # cases of boxes and books, back to back
            for s in (-1, 1):
                for j, y in enumerate((7.45, 9.45)):
                    r = random.Random(k * 7 + j + s)
                    turn = 90 * -s
                    X = x + s * 0.22
                    zs = shelf(X, y, turn, 1.95, 0.4, 2.7, 7, WALNUT)
                    with at(X, y, 0, turn):
                        for i, z in enumerate(zs[:-1]):
                            u = -0.9
                            books_here = (i + j + k) % 3 == 0
                            while u < (0.86 if books_here else 0.7):
                                if books_here:
                                    w, h = r.uniform(0.04, 0.08), r.uniform(0.28, 0.35)
                                    box((u + w / 2, 0, z + h / 2), (w - 0.004, 0.26, h), f"card:{r.choice(('#7a3a2c', '#1f4a50', '#6a5030', '#3a3448'))}", 0)
                                    u += w
                                else:
                                    if r.random() < 0.9:
                                        box((u + 0.13, 0, z + 0.14), (0.25, 0.32, 0.28), f"card:{('#c9a57a', '#b8c4b4', '#d9c9a4')[(i + k) % 3]}", 0.003)
                                        box((u + 0.13, -0.162, z + 0.17), (0.12, 0.002, 0.08), 'paper:#fbf8f0', 0)
                                    u += 0.28
            letters('ABC'[k], (x, 6.44, 2.45), 0.26, 0.02, GILT)
        with at(-21.75, 9.6, 0, 90):                          # a ladder leaning on the last case
            for s in (-1, 1):
                tube([(s * 0.24, -0.2, 0.02), (s * 0.2, 0.72, 2.6)], 0.022, WALNUT, 6)
            for k in range(8):
                t = (k + 1) / 9
                cyl((0, -0.2 + 0.92 * t, 2.6 * t), 0.015, 0.46, WALNUT, 'x', 8)
        with at(-19.4, 8.6, 0):                                # drawers for big drawings, a plan unrolled on top
            box((0, 0, 0.48), (1.5, 1.05, 0.9), WALNUT, 0.01, col=True)
            for j in range(6):
                box((0, -0.53, 0.14 + 0.14 * j), (1.42, 0.02, 0.125), DARKWOOD, 0.004)
                for s in (-1, 1):
                    box((s * 0.4, -0.545, 0.15 + 0.14 * j), (0.14, 0.016, 0.02), GILT, 0.003)
            box((0, 0, 0.95), (1.58, 1.12, 0.04), WALNUT, 0.008)
            with at(0, 0, 0.973, 4):
                pic('plan', (0, 0, 0), 1.2, face='up')
            for k in range(3):
                cyl((-0.2 + 0.1 * k, 0.46, 1.0), 0.035, 0.8, 'paper:#f1ece0', 'x', 12, 0)
        for k in range(4):
            thing('filing-cabinet', x1 - 0.36, 5.1 + 0.5 * k, 0, -90)
        framed('charter', -26.2, y0, 1.9, 0.7, '+y', GILT)
        framed('head1', -24.6, y0, 1.9, 0.7, '+y', GILT)
        thing('cardboard-box', -28.9, 5.1, 0, 8)
        thing('cardboard-box', -28.9, 5.1, 0.31, -6, 0.9)
        thing('cardboard-box', -28.3, 5.05, 0, 4)
        thing('wall-clock', x1 + 0.02, 10.4, 2.6, -90, 1.2)
        thing('plant', -18.4, 11.0, 0, 0, 1.3)
        extinguisher(-22.9, y0, 0.75, '+y')


def staff():
    x0, y0, x1, y1 = -17.8 + IN, 4.5 + IN, -12 - IN, 11.5
    room('staff', x0, y0, x1, y1, LOW, 'tile:#d8cdb4', OFFICE, rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'staff', (-16.2, -13.6), (6.0, 9.8), 0, 80, ((-14.9, 6.0), (-14.9, 9.8)))
    with into('staff_things'):
        counter(x0 + 0.31, 7.0, 90, 2.8, 0.6, '#4d8488', 0.5, uppers=True)
        with at(x0 + 0.3, 6.1, 0.894, 90):
            box((0, 0, 0.17), (0.3, 0.36, 0.34), 'gloss:#22262a:1', 0.02)
            box((0, -0.185, 0.25), (0.2, 0.006, 0.05), 'glow:#ffd27a', 0)
        for k in range(4):
            mug(x0 + 0.35, 6.45 + 0.13 * k, 0.894, ('#f2efe6', SEA, CLAY, '#d9b36a')[k])
        thing('table', -15.9, 9.9, 0, 0)
        for s in (-1, 1):
            for t in (-1, 1):
                thing('waiting-chair-teal', -15.9 + 0.36 * t, 9.9 + 0.78 * s, 0, 0 if s > 0 else 180)
        mug(-16.1, 9.8, 0.75, SEA)
        thing('croissant', -15.6, 10.0, 0.76, 40)
        lockers(x1 - 0.26, 6.7, 5, -90, 0.38, 1.9, 0.48, '#3f7278')
        thing('vending-machine', x1 - 0.44, 8.6, 0, -90)
        board(x1, 10.2, 1.75, 1.2, 0.9, '-x')
        pinned(['note0', 'rota', 'note1', 'note2'], x1, 10.2, 1.75, 1.1, 0.8, '-x', 0.27, 4)
        nameplate('s_exit', -13.4, y1, '-y', 2.62, 0.6)
        thing('plant', -17.2, 5.1, 0, 0, 1.2)
        thing('wall-clock', -16.4, y0 + 0.02, 2.7, 180, 1.2)
        bin_(-17.4, 8.75)
        extinguisher(-12.45, y1, 0.75, '-y')


# --- The middle of the back: weddings and awards ---------------------------------------------------------------------------------

def ceremony():
    x0, y0, x1, y1 = -12 + IN, 4.5 + IN, 12 - IN, 11.5
    mid = 8.05
    room('ceremony', x0, y0, x1, y1, FEAST, 'wood:#c49a6c', [(1.05, 'plaster:#c98f78'), (FEAST, 'plaster:#f4ead8')], ceiling='plaster:#f6eedb', rail=GILT, skirting='wood:#8a5a38')
    with into('ceremony_ceiling'):
        for x in (-8.0, -2.7, 2.7, 8.0):
            box((x, mid, FEAST - 0.14), (0.34, y1 - y0, 0.28), 'plaster:#ecdcb6', 0.02)
            box((x, mid, FEAST - 0.285), (0.16, y1 - y0, 0.02), GILT, 0.004)
    with into('ceremony_lights'):
        for k, x in enumerate((-10.0, -5.35, 0, 5.35, 10.0)):
            ring_lamp(x, mid, FEAST, 0.72, 3.75, f'ceremony_{k // 2}' if k % 2 == 0 else None)
        for y in (6.6, 9.5):
            spot(-10.7, y, FEAST, 60)
    with into('ceremony_things'):
        box((-1.4, mid, 0.008), (15.6, 1.5, 0.016), f'cloth:{CLAY}', 0.004)
        for s in (-1, 1):
            box((-1.4, mid + s * 0.66, 0.0175), (15.6, 0.05, 0.003), 'cloth:#d9b36a', 0)
        for k in range(8):                                   # rows on both sides of the aisle
            x = -5.6 + 1.32 * k
            for s in (-1, 1):
                if s < 0 and x > 3.0:                         # room by the door
                    continue
                pew(x, mid + s * 2.0, -90, 2.1, 'wood:#e6d8bc', CLAY)
                flowers(x - 0.05, mid + s * 0.93, 0.9, 0.62, 40 + k + s, 16)
        box((-10.0, mid, 0.06), (3.6, 4.6, 0.12), 'wood:#b98a5c', 0.012, col=True)     # a low stage
        box((-10.0, mid, 0.125), (3.2, 4.2, 0.012), 'cloth:#efe2c4', 0.004)
        r = random.Random(9)                                  # an arch of flowers
        path = [(-10.6, mid + 1.25 * math.cos(t), 1.55 + 1.15 * math.sin(t)) for t in np.linspace(0, math.pi, 25)]
        path = [(-10.6, mid + 1.25, z) for z in np.linspace(0.13, 1.45, 9)] + path + [(-10.6, mid - 1.25, z) for z in np.linspace(1.45, 0.13, 9)]
        tube(path, 0.035, 'smooth:#f4ecda:1', 8)
        for k, p in enumerate(path):
            if k % 2 == 0:
                flowers(p[0] + r.uniform(-0.05, 0.05), p[1], p[2] + 0.1, 0.95, 60 + k, 22)
        for s in (-1, 1):
            solid((-10.6, mid + s * 1.25, 1.0), (0.3, 0.3, 2.0))
            vase(-8.7, mid + s * 1.75, 80 + s)
        framed('mural_bay', x0, mid, 3.05, 5.0, '+x', GILT, 0.09)
        with at(-9.9, 5.7, 0.12):                       # where one signs
            box((0, 0, 0.74), (1.5, 0.65, 0.04), WALNUT, 0.012)
            for s in (-1, 1):
                for t in (-1, 1):
                    cyl((s * 0.66, t * 0.25, 0.37), 0.022, 0.72, GILT, seg=10)
            box((0.1, 0, 0.785), (0.5, 0.34, 0.05), 'card:#7a3a2c', 0.006)
            box((0.1, 0, 0.812), (0.47, 0.31, 0.008), 'paper:#fbf8f0', 0)
            pens(-0.4, 0.1, 0.76)
            solid((0, 0, 0.38), (1.5, 0.65, 0.76))
        with at(10.6, 10.6, 0, -35):                           # a piano
            m = 'gloss:#1a1c20:1'
            box((0, 0.12, 0.62), (1.5, 0.42, 1.24), m, 0.015)
            box((0, 0.1, 1.255), (1.56, 0.5, 0.035), m, 0.01)
            box((0, -0.22, 0.66), (1.5, 0.34, 0.1), m, 0.01)
            box((0, -0.27, 0.722), (1.24, 0.2, 0.02), 'gloss:#f4f1e6:1', 0.002)
            for k in range(25):
                if k % 7 not in (2, 6):
                    box((-0.58 + 0.047 * k, -0.235, 0.738), (0.022, 0.12, 0.016), DARK, 0.002)
            for s in (-1, 1):
                box((s * 0.7, -0.3, 0.32), (0.07, 0.08, 0.6), m, 0.01)
                cyl((s * 0.1, -0.12, 0.08), 0.02, 0.12, GILT, 'y', 10)
            with at(0, -0.06, 0.95, 0):
                pic('form', (0, -0.05, 0), 0.2)
            box((0, -0.85, 0.46), (0.75, 0.34, 0.07), f'cloth:{CLAY}', 0.015)
            for s in (-1, 1):
                box((s * 0.3, -0.85, 0.21), (0.05, 0.28, 0.42), m, 0.008)
            solid((0, 0, 0.62), (1.54, 0.7, 1.24))
            solid((0, -0.85, 0.25), (0.75, 0.34, 0.5))
        for x, y in ((11.3, 5.3), (-11.4, 5.2), (-11.4, 10.9)):
            thing('plant', x, y, 0, 30 * x, 1.5)
        nameplate('s_exit', 8.5, y0, '+y', 2.68, 0.62)
        framed('head2', 4.4, y0, 2.2, 0.9, '+y', GILT, 0.05)
        framed('vows', 2.2, y0, 2.2, 0.9, '+y', GILT, 0.05)
        framed('head0', -4.4, y0, 2.2, 0.9, '+y', GILT, 0.05)
        framed('mural_town', x1, 8.6, 2.9, 4.2, '-x', GILT, 0.07)
        thing('wall-clock', 6.2, y0 + 0.02, 2.8, 180, 1.2)


# --- East: those who decide --------------------------------------------------------------------------------------------------------

def council():
    x0, y0, x1, y1 = 12 + IN, -19.5, 29.5, -4 - IN
    cx, up = 20.8, 0.32
    room('council', x0, y0, x1, y1, H, 'carpet:#7a4a3c', [(1.5, WALNUT), (H, 'plaster:#3b6b70')], ceiling='plaster:#f3e8cd', rail=GILT, skirting=DARKWOOD)
    with into('council_ceiling'):
        for y in (-16.9, -13.0, -9.1):
            box(((x0 + x1) / 2, y, H - 0.2), (x1 - x0, 0.4, 0.4), WALNUT, 0.02)
        for x in (16.4, cx, 25.2):
            box((x, (y0 + y1) / 2, H - 0.16), (0.34, y1 - y0, 0.32), WALNUT, 0.02)
    with into('council_lights'):
        for k, (x, y) in enumerate(((16.6, -15.0), (25.0, -15.0), (16.6, -10.4), (25.0, -10.4))):
            ring_lamp(x, y, H, 1.0, 4.25, f'council_{k}')
        for x in (16.4, 18.6, cx, 23.0, 25.2):
            spot(x, -7.4, H, 90)
            spot(x, -5.0, H, 60)
    with into('dais'):
        box((cx, (-9.9 + y1) / 2, up / 2), (13.6, y1 + 9.9, up), WALNUT, 0.012, col=True)
        box((cx, (-9.7 + y1) / 2, up + 0.004), (13.2, y1 + 9.7, 0.008), f'cloth:{DEEP}', 0)
        box((cx, -10.07, up / 4), (14.4, 0.36, up / 2), WALNUT, 0.012, col=True)
        for s in (-1, 1):
            box((cx + s * 6.98, (-9.9 + y1) / 2, up / 4), (0.36, y1 + 9.9, up / 2), WALNUT, 0.012, col=True)
        for k in range(9):                                   # nine seats behind one long bowed desk
            a = math.radians(130 - 10 * k)
            q = 6.6
            with at(cx + q * math.cos(a), -13.6 + q * math.sin(a), up, math.degrees(a) - 90):
                box((0, -0.3, 0.5), (1.14, 0.05, 1.0), WALNUT, 0.01)
                box((0, -0.335, 0.5), (0.9, 0.025, 0.7), DARKWOOD, 0.008)
                box((0, -0.24, 1.02), (1.2, 0.26, 0.045), 'gloss:#e9e4d8:1', 0.012)
                box((0, 0.06, 0.76), (1.24, 0.72, 0.045), WALNUT, 0.01)
                box((0, -0.36, 0.05), (1.14, 0.04, 0.1), GILT, 0.006)
                pic(f'seat{k}', (0, -0.352, 0.72), 0.56)
                solid((0, 0, 0.5), (1.2, 0.76, 1.0))
                tube([(0.3, 0.0, 0.78), (0.3, -0.02, 1.0), (0.26, 0.1, 1.16)], 0.007, DARK, 6)
                lathe([(0, -0.03), (0.016, -0.025), (0.018, 0.02), (0, 0.03)], DARK, 10, (0.258, 0.115, 1.175))
                box((0.3, 0.0, 0.79), (0.1, 0.1, 0.02), DARK, 0.004)
                if k != 6:
                    lathe([(0, 0.004), (0.03, 0.004), (0.036, 0.1), (0.033, 0.1), (0.028, 0.01), (0, 0.01)], 'glass:#dce8ea:.35', 12, (0.45, 0.05, 0.783))
                with at(-0.15, 0.1, 0.785, 180 + 6 * (k % 3) - 6):
                    box((0, 0, 0.006), (0.22, 0.3, 0.012), 'paper:#fbf8f0', 0)
                    with at(0, 0, 0.013):
                        pic('form', (0, 0, 0), 0.2, face='up')
        disc('seal', (cx, y1, 3.55), 1.05, seg=48, edge=GILT, thick=0.06)
        for s in (-1, 1):
            for k in range(3):
                box((cx + s * (1.75 + 0.3 * k), y1 - 0.02, 3.55), (0.09, 0.04, 2.4 - 0.5 * k), GILT, 0.006)
            screen(('agenda', 'vote')[s > 0], cx + s * 4.9, y1 - 0.03, 2.35, 2.9, stand=0)
        for u in np.linspace(cx - 6.4, cx + 6.4, 15):         # tall panels behind the seats
            box((u, y1 - 0.015, 0.95), (0.76, 0.03, 1.0), DARKWOOD, 0.008)
    with into('council_things'):
        for k in range(9):
            a = math.radians(130 - 10 * k)
            q = 7.42
            thing('office-chair', cx + q * math.cos(a), -13.6 + q * math.sin(a), up, math.degrees(a) - 90, 1.18 if k == 4 else 1.0)
        with at(cx, -6.95, up + 0.785, 0):                      # the mayor's hammer
            cyl((0.38, 0.12, 0.018), 0.06, 0.03, DARKWOOD, seg=20)
            cyl((0.38, 0.12, 0.062), 0.03, 0.12, WALNUT, 'x', 16, 0.006)
            cyl((0.38, 0.24, 0.062), 0.01, 0.24, WALNUT, 'y', 10)
        for s in (-1, 1):
            flag(cx + s * 2.9, -4.55, SEA if s < 0 else '#c98a3a', 0, 2.8)
            thing('plant', cx + s * 6.2, -4.7, up, 0, 1.5)
        with at(cx, -11.7, 0, 180):                            # where the public speaks
            box((0, 0, 0.03), (0.7, 0.55, 0.06), DARKWOOD, 0.01)
            box((0, 0.05, 0.55), (0.52, 0.36, 1.04), WALNUT, 0.012)
            box((0, -0.02, 1.12), (0.66, 0.5, 0.04), WALNUT, 0.01, rot=(12, 0, 0))
            with at(0, 0.236, 0.62, 180):
                disc('seal', (0, 0, 0), 0.2, seg=28, edge=GILT, thick=0.012)
            tube([(0.0, 0.16, 1.16), (0.0, 0.14, 1.36), (0.0, 0.04, 1.42)], 0.007, DARK, 6)
            lathe([(0, -0.03), (0.016, -0.025), (0.018, 0.02), (0, 0.03)], DARK, 10, (0, 0.03, 1.43))
            solid((0, 0, 0.6), (0.66, 0.5, 1.2))
        for a, b in ((14.7, 19.7), (21.9, 26.9)):              # a rail between them and the rows
            box(((a + b) / 2, -12.8, 0.94), (b - a + 0.1, 0.12, 0.07), WALNUT, 0.015)
            box(((a + b) / 2, -12.8, 0.1), (b - a, 0.08, 0.07), WALNUT, 0.01)
            for k in range(26):
                lathe([(0.012, 0.12), (0.026, 0.3), (0.014, 0.42), (0.014, 0.6), (0.024, 0.75), (0.012, 0.92)], GILT if k % 5 == 0 else WALNUT, 8, (a + 0.05 + (b - a - 0.1) * k / 25, -12.8, 0))
            solid(((a + b) / 2, -12.8, 0.5), (b - a, 0.12, 1.0))
        for j in range(4):
            for x in (17.2, 24.4):
                pew(x, -13.95 - 1.25 * j, 180, 5.0, WALNUT, CLAY)
        workdesk(27.6, -11.6, 90, 77, 'agenda', 1.6, WALNUT)      # the clerk
        with at(13.5, -18.6, 0, 150):                            # the local news
            for k in range(3):
                a = math.tau * k / 3
                tube([(0, 0, 1.3), (0.42 * math.cos(a), 0.42 * math.sin(a), 0.02)], 0.014, IRON, 6)
            box((0, -0.04, 1.44), (0.16, 0.42, 0.22), DARK, 0.015)
            cyl((0, -0.32, 1.46), 0.06, 0.16, DARK, 'y', 20, 0.008)
            cyl((0, -0.402, 1.46), 0.05, 0.004, 'glass:#22343c:.9', 'y', 20, 0)
            box((0.09, 0.1, 1.47), (0.012, 0.12, 0.09), 'glow:#8fc0c8', 0)
            solid((0, 0, 0.8), (0.6, 0.6, 1.6))
        framed('mural_town', x0, -8.6, 3.3, 4.6, '+x', GILT, 0.08)
        for k, y in enumerate((-17.6, -16.2)):
            framed(f'head{k + 2}', x0, y, 2.6, 0.95, '+x', GILT, 0.06)
        nameplate('s_exit', x0, -13.5, '+x', 2.68, 0.62)
        nameplate('s_office', 12.9, y1, '-y', 2.62, 0.95)
        for x, y in ((28.8, -18.8), (28.8, -5.0), (20.8, -18.9)):
            thing('plant', x, y, 0, 30 * x, 1.5)
        thing('wall-clock', cx, y0 + 0.02, 3.4, 180, 1.8)
        camera(x1 - 0.05, -18.6, 3.8, '-x', -35)
        extinguisher(x0, -11.4, 0.75, '+x')


def office():
    x0, y0, x1, y1 = 12 + IN, -4 + IN, 17.8 - IN, 4.5 - IN
    room('office', x0, y0, x1, y1, LOW, 'wood:#b98a5c', OFFICE, ceiling='plaster:#f3e8cd', rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'office', (14.9,), (-2.0, 2.4), 90, 90, ((14.9, 0.2),))
    with into('office_things'):
        box((14.9, 1.6, 0.009), (3.4, 2.6, 0.018), f'cloth:{CLAY}', 0.004)
        slab(13.4, 16.4, 0.5, 2.7, 0.0195, 'cloth:#d9b36a', 1, holes=[(13.46, 16.34, 0.56, 2.64)], step=2, col=False)
        workdesk(15.6, -2.2, 0, 91, 'agenda', 1.8, WALNUT)
        bankers_lamp(16.1, -2.0, 0.753, 0, SEA)
        for k in range(2):
            thing('filing-cabinet', x1 - 0.36, -3.4 + 0.5 * k, 0, -90)
        thing('sofa', x1 - 0.55, 2.9, 0, -90)
        framed('mural_bay', x1, 2.9, 2.2, 1.9, '-x', GILT, 0.05)
        framed('head3', 15.6, y0, 2.2, 0.85, '+y', GILT, 0.05)
        framed('plan', x0, 2.8, 2.0, 1.9, '+x', GILT, 0.05)
        board(x0, -1.9, 1.7, 1.3, 0.95, '+x', frame=WALNUT)
        pinned(['note0', 'note2', 'rota', 'form', 'note1'], x0, -1.9, 1.7, 1.2, 0.85, '+x', 0.27, 6)
        nameplate('s_mayor', x1, 0.5, '-x', 2.62, 0.85)
        nameplate('s_meeting', 14.9, y1, '-y', 2.62, 0.95)
        nameplate('s_council', 12.9, y0, '+y', 2.62, 0.95)
        thing('plant', 12.65, 3.85, 0, 0, 1.4)
        thing('plant', 17.2, 1.5, 0, 0, 1.2)
        thing('wall-clock', 16.6, y1 - 0.02, 2.7, 0, 1.2)
        bin_(16.75, -2.6)
        cooler(12.5, 1.55, 90)


def meeting():
    x0, y0, x1, y1 = 12 + IN, 4.5 + IN, 17.8 - IN, 11.5
    room('meeting', x0, y0, x1, y1, LOW, 'carpet:#6f8784', OFFICE, rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'meeting', (13.8, 16.2), (6.2, 9.6), 0, 74, ((14.9, 8.1),))
    with into('meeting_things'):
        with at(14.9, 8.2, 0, 90):
            oval_table()
            for k in range(3):
                for s in (-1, 1):
                    thing('office-chair', -1.15 + 1.15 * k, s * 1.12, 0, (0 if s > 0 else 180) + 8 * (k - 1))
                    forms(-1.15 + 1.15 * k, s * 0.42, 0.766, 0 if s < 0 else 180, ('form', 'note1', 'form')[k], 2)
            with at(0, 0, 0.768, 6):
                pic('plan', (0, 0, 0), 0.8, face='up')
            for k in range(3):
                mug(-1.5 + 1.4 * k, 0.12 * (-1) ** k, 0.766, ('#f2efe6', SEA, CLAY)[k])
        screen('agenda', x1 - 0.03, 8.2, 1.45, 2.2, '-x', 0)
        framed('mural_work', x0, 8.2, 2.2, 2.6, '+x', GILT, 0.05)
        counter(16.6, y0 + 0.25, 180, 1.8, 0.45, '#4d8488', None, 0.9, WALNUT)
        for k in range(4):
            mug(16.1 + 0.13 * k, y0 + 0.27, 0.935, ('#f2efe6', SEA)[k % 2])
        thing('plant', 12.6, 11.0, 0, 0, 1.3)
        thing('plant', 17.2, 11.0, 0, 0, 1.3)


def mayor():
    x0, y0, x1, y1 = 17.8 + IN, -4 + IN, 29.5, 11.5
    room('mayor', x0, y0, x1, y1, LOW, 'wood:#a8764a', STATE, ceiling='plaster:#f3e8cd', rail=GILT, skirting=DARKWOOD)
    with into('mayor_ceiling'):
        for x in (x0, x1):
            box((x, (y0 + y1) / 2, LOW - 0.16), (0.24, y1 - y0, 0.32), 'plaster:#e4d1a4', 0.03)
        for y in (y0, y1):
            box(((x0 + x1) / 2, y, LOW - 0.16), (x1 - x0, 0.24, 0.32), 'plaster:#e4d1a4', 0.03)
    with into('mayor_lights'):
        for k, y in enumerate((-0.2, 7.0)):
            ring_lamp(23.7, y, LOW, 0.8, 3.35, f'mayor_{k}')
        for x in (19.4, 28.0):
            for y in (-2.0, 1.4, 4.8, 8.2, 10.4):
                spot(x, y, LOW, 46)
    with into('mayor_things'):
        for k in range(12):                                  # raised panels in the wood
            u = x0 + (x1 - x0) * (k + 0.5) / 12
            if not 21.8 < u < 25.6:
                box((u, y0 + 0.012, 0.82), (0.84, 0.024, 1.0), DARKWOOD, 0.008)
        box((23.0, 7.6, 0.009), (6.4, 4.8, 0.018), f'cloth:{DEEP}', 0.004)
        slab(20.0, 26.0, 5.4, 9.8, 0.0195, 'cloth:#d9b36a', 1, holes=[(20.08, 25.92, 5.48, 9.72)], step=2, col=False)
        grand_desk(23.0, 8.3, 180, 'seal', CLAY, 'agenda')
        for s in (-1, 1):
            thing('armchair', 23.0 + s * 0.9, 6.2, 0.018, 180 - s * 14)
            flag(23.0 + s * 1.35, 11.0, SEA if s < 0 else '#c98a3a', 0, 2.6)
        disc('seal', (22.9, y1, 3.0), 0.62, seg=40, edge=GILT, thick=0.05)
        for y in (3.4, 8.9):
            with at(x0, y, 0, 90):
                books(0, 0, 2.8, 3.0)
        framed('mural_town', x0, 6.15, 2.6, 2.1, '+x', GILT, 0.05)
        # a fire, and two sofas in front of it
        with at(23.7, y0, 0, 180):
            stone = 'gloss:#d8cbb4:1'
            for s in (-1, 1):
                box((s * 0.95, -0.2, 0.6), (0.42, 0.4, 1.2), stone, 0.015)
                box((s * 0.95, -0.42, 0.62), (0.26, 0.04, 0.9), GILT, 0.01)
            box((0, -0.2, 1.3), (2.4, 0.44, 0.28), stone, 0.015)
            box((0, -0.24, 1.47), (2.7, 0.56, 0.07), stone, 0.02)
            box((0, -0.03, 0.6), (1.5, 0.04, 1.2), 'block:#3a3432', 0)
            box((0, -0.45, 0.02), (2.8, 0.9, 0.04), stone, 0.01)
            for k in range(4):
                cyl((0, -0.22 - 0.05 * (k % 2), 0.12 + 0.07 * (k // 2) + 0.02 * k), 0.05, 0.85 - 0.12 * k, 'card:#4a3222', 'x', 10, 0.01, rot=(0, 0, 8 * k - 12))
            for k in range(9):
                h = 0.2 + 0.13 * ((k * 5) % 4)
                lathe([(0, 0), (0.05, 0.04), (0.035, h * 0.6), (0, h)], ('glow:#ff9a3a', 'glow:#ffc860', 'glow:#ff7a2a')[k % 3], 6, (-0.36 + 0.09 * k, -0.2 + 0.03 * (k % 3), 0.2))
            for s in (-1, 1):
                tube([(s * 0.62, -0.42, 0.05), (s * 0.62, -0.42, 0.75), (s * 0.58, -0.42, 0.8)], 0.014, GILT, 8)
            box((0, -0.42, 0.4), (1.24, 0.008, 0.7), 'glass:#3a3a3a:.25', 0)
            light((0, -0.5, 0.9), 14, (0.8, 0.3), '#ffb060')
            solid((0, -0.2, 0.75), (2.5, 0.5, 1.5))
            framed('mural_bay', 0, 0, 2.6, 2.6, '-y', GILT, 0.07)
            for s in (-1, 1):
                lathe([(0.05, 0), (0.08, 0.1), (0.04, 0.22), (0.055, 0.25), (0, 0.24)], f'gloss:{SEA}:1', 16, (s * 0.95, -0.22, 1.505))
                flowers(s * 0.95, -0.22, 1.865, 0.9, 90 + s, 20)
        box((23.7, -1.2, 0.009), (4.4, 2.9, 0.018), f'cloth:{CLAY}', 0.004)
        thing('sofa', 22.0, -1.0, 0.018, 90)
        thing('sofa', 25.4, -1.0, 0.018, -90)
        box((23.7, -1.0, 0.42), (0.75, 1.3, 0.04), 'gloss:#e9e4d8:1', 0.012)
        for a in (-1, 1):
            for b in (-1, 1):
                cyl((23.7 + a * 0.3, -1.0 + b * 0.56, 0.21), 0.018, 0.4, GILT, seg=10)
        solid((23.7, -1.0, 0.22), (0.75, 1.3, 0.44))
        for k in range(2):
            mug(23.55 + 0.3 * k, -1.3 + 0.5 * k, 0.44, ('#f2efe6', SEA)[k])
        globe(28.5, 10.4)
        with at(28.3, 5.4, 0, 62):                             # a telescope for the harbour
            for k in range(3):
                a = math.tau * k / 3
                tube([(0, 0, 1.15), (0.4 * math.cos(a), 0.4 * math.sin(a), 0.02)], 0.018, WALNUT, 8)
            with at(m=Matrix.Translation((0, 0, 1.25)) @ Matrix.Rotation(math.radians(8), 4, 'X')):
                cyl((0, 0.1, 0), 0.045, 0.7, GILT, 'y', 20, 0.006)
                cyl((0, 0.5, 0), 0.058, 0.3, WALNUT, 'y', 20, 0.006)
                cyl((0, -0.32, 0), 0.028, 0.2, GILT, 'y', 16, 0.005)
            solid((0, 0, 0.7), (0.5, 0.5, 1.4))
        with at(28.4, 1.0, 0, -90):                             # a round table with the ship the town came from
            lathe([(0, 0.7), (0.45, 0.7), (0.46, 0.73), (0, 0.74)], WALNUT, 28)
            lathe([(0.22, 0), (0.2, 0.03), (0.04, 0.08), (0.05, 0.7)], WALNUT, 20)
            lathe([(0, -0.3), (0.075, -0.2), (0.09, 0), (0.07, 0.22), (0, 0.34)], WALNUT, 12, (0, 0, 0.86), 'x')
            for k, u in enumerate((-0.14, 0.03, 0.19)):
                cyl((u, 0, 1.12), 0.006, 0.46 - 0.05 * abs(k - 1), DARKWOOD, seg=6, bevel=0)
                for j in range(2):
                    box((u, 0, 1.06 + 0.15 * j), (0.012, 0.22 - 0.05 * j, 0.12), 'cloth:#f4ecda', 0.003)
            solid((0, 0, 0.4), (0.8, 0.8, 0.8))
        for x, y in ((18.5, 10.9), (28.9, -3.3), (18.5, -3.3), (28.9, 3.4)):
            thing('plant', x, y, 0, 30 * x, 1.4)
        nameplate('s_exit', x0, 0.5, '+x', 2.62, 0.5)


def everything():
    sheet('city_signs')
    windows()
    doorways()
    for part in (hall, dome, reception, jobs, permits, records, staff, ceremony, council, office, meeting, mayor):
        part()
