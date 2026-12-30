"""The inside of Swiftgull Courier, in the building's own metres (see places_trade.courier), its floor at z = 0."""
from roomparts import *

H, RIDGE = 7.34, 9.8                 # under the roof at the walls, and in the middle
LOW, DESK = 3.0, 3.3 - SILL          # the break room built into the hall, the parcel desk
IN = 0.08                            # half an inside wall
FAR = ('roof', 'vans', 'racks', 'belt', 'marks', 'cabin')
HIDDEN = ('staff', 'desk')
POST, CHALK, COAL, SEA, SAND, CARD = '#c4302b', '#f0f1ee', '#1e2226', '#2f6a7a', '#e2b52c', '#c79a63'
BLACK, RED, YELLOW, BLUE, GREY = f'steel:{COAL}:1', f'steel:{POST}:1', f'steel:{SAND}:1', f'steel:{SEA}:1', 'steel:#aab0b4:1'
ORANGE, PALLET, WHITE = 'steel:#d9702a:1', 'wood:#c8a676', f'gloss:{CHALK}:1'
TIN = 'smooth:#dfded6:1'
HALL = [(1.2, f'plaster:{SEA}'), (H, TIN)]
ROOM = [(LOW, 'plaster:#efeadc')]
W, S, E, N = -29.7, -3.7, 25.7, 23.7                 # the hall
W2, S2, E2, N2 = 26.3, -5.7, 37.7, 7.7               # the parcel desk
RX, RY = 15.0, 14.4                                  # the break room starts here
DOCKS = (-24.8, -17.2, -9.6, -2.0, 5.6)
BELT = 6.2


def under(y):
    return RIDGE - (RIDGE - H) * abs(y - 10) / (N - 10)


# --- Openings ----------------------------------------------------------------------------------------------------------------

def windows():
    def high(axis, at_, c, look):
        opening(axis, at_, c - 1.5, c + 1.5, 4.8 - SILL, 6.2 - SILL)
        with into('frames'):
            window_in(axis, at_, c - 1.5, c + 1.5, 4.8 - SILL, 6.2 - SILL, look, 0.2, 0, BLACK)
    for k in range(9):
        high('y', N, 24 - 5.7778 * (k + 0.5), -1)
    for k in range(4):
        high('x', W, 22 - 6 * (k + 0.5), 1)
    for y in (11.5, 18.5):
        high('x', E, y, -1)
    with into('frames'):
        for k, x in enumerate(DOCKS):                        # the gates stand open, their rolls above
            opening('y', S, x - 2.2, x + 2.2, 0, 4.0 - SILL)
            for s in (-1, 1):
                box((x + s * 2.24, S + 0.02, 1.95), (0.14, 0.3, 3.9), YELLOW, 0.01)
                box((x + s * 2.5, S + 0.35, 0.45), (0.12, 0.5, 0.9), YELLOW, 0.02)
                solid((x + s * 2.5, S + 0.35, 0.45), (0.14, 0.5, 0.9))
            box((x, S + 0.32, 4.12), (4.8, 0.62, 0.6), BLACK, 0.03)
            box((x, S + 0.05, 3.8), (4.4, 0.05, 0.2), GREY, 0.01)
            slab(x - 2.2, x + 2.2, S - 0.3, S, 0.002, 'concrete:#8a8780', step=2)
            plate(f'dock{k + 1}', x, S, 5.05, 0.9, '+y')
        for a, b, axis, at_, look in ((26.6, 33.0, 'y', S2, 1), (36.3, 37.6, 'y', S2, 1), (-5.0, 3.0, 'x', E2, -1)):
            opening(axis, at_, a, b, 0.5 - SILL, 2.9 - SILL)
            window_in(axis, at_, a, b, 0.5 - SILL, 2.9 - SILL, look, 0.2, 0.0, BLACK)
        a, b, lo, hi = 15.6, 20.6, 1.0, 2.4                  # from the break room one keeps an eye on the belt
        opening('y', RY, a, b, lo, hi)
        for k in range(5):
            box((min(max(a + (b - a) * k / 4, a + 0.03), b - 0.03), RY, (lo + hi) / 2), (0.05, 0.2, hi - lo), BLACK, 0.005)
        for z in (lo + 0.025, hi - 0.025):
            box(((a + b) / 2, RY, z), (b - a, 0.2, 0.05), BLACK, 0.005)
        box(((a + b) / 2, RY, (lo + hi) / 2), (b - a, 0.01, hi - lo), 'glass:#b8cdd2:.10', 0)
        solid(((a + b) / 2, RY, (lo + hi) / 2), (b - a, 0.1, hi - lo))


def doorways():
    leaf_glass('wing_glass', 0.8, mat=RED)
    leaf_wood('wing_wood', 1.0, mat='wood:#c9a57a')
    leaf_steel('wing_steel', 1.0, colour=SEA)
    leaf_steel('wing_back', 0.8, colour=POST)
    doorway('front', 'y', -5.85, 35.0, 1.6, 'wing_glass', 88, True, 0.3, BLACK, floor='terrazzo:#8b8a84', prompt='Open / close the doors')
    for face in (E, W2):                                     # the wall is thick: a hole in each side of it
        opening('x', face, 3.5, 4.5, 0, 2.32)
    doorway('hall', 'x', 26.0, 4.0, 1.0, 'wing_steel', 92, thick=W2 - E, mat=BLACK, floor='concrete:#7d7b75')
    doorway('staff', 'y', RY, 22.0, 1.0, 'wing_wood', 92, mat=BLACK, floor='concrete:#7d7b75')
    doorway('back', 'y', 23.85, 22.0, 1.6, 'wing_back', 88, True, 0.3, BLACK, floor='concrete:#a8a49a', prompt='Open / close the doors')


# --- The hall --------------------------------------------------------------------------------------------------------------------

def hall():
    x0, y0 = RX - IN, RY - IN                                # all but the corner the break room stands in
    with into('hall_shell'):
        slab(W, x0, S, N, 0, 'concrete:#a3a19b', 1, step=0.5)
        slab(x0, E, S, y0, 0, 'concrete:#a3a19b', 1, step=0.5)
        for axis, at_, a, b, look in (('x', W, S, N, 1), ('y', S, W, E, 1), ('y', N, W, x0, -1), ('x', E, S, y0, -1)):
            bands(axis, at_, a, b, look, HALL, YELLOW, BLACK)
        wall('y', N, x0, E, LOW + 0.3, H, TIN, -1, holes('y', N, x0, E), step=0.5)
        wall('x', E, y0, N, LOW + 0.3, H, TIN, -1, holes('x', E, y0, N), step=0.5)
        nx = 56
        xs = np.linspace(W, E, nx + 1)
        for y0, y1 in ((S, 10.0), (10.0, N)):                # the two sides of the roof
            ys = np.linspace(y0, y1, 15)
            n = Vector((0, (RIDGE - H) * (-1 if y0 > 0 else 1), -13.7)).normalized()
            P = [(x, y, under(y)) for x in xs for y in ys]
            emit(P, [tuple(n)] * len(P), [[i * 15 + j, i * 15 + j + 1, (i + 1) * 15 + j + 1, (i + 1) * 15 + j] for i in range(nx) for j in range(14)], 'smooth:#d3d2ca:1')
        ys = np.linspace(S, N, 31)
        for x, look in ((W, 1), (E, -1)):                    # and the gables
            P = [(x, y, H + (under(y) - H) * k / 3) for y in ys for k in range(4)]
            F = []
            for i in range(30):
                for k in range(3):
                    q = [i * 4 + k, (i + 1) * 4 + k, (i + 1) * 4 + k + 1, i * 4 + k + 1]
                    F.append(q if look > 0 else q[::-1])
            emit(P, [(look, 0, 0)] * len(P), F, TIN)
    with into('roof'):
        for k in range(7):                                   # between the docks
            truss(-21.0 + 7.6 * (k - 1) if k else -28.6)
        for y in (-0.6, 3.0, 6.6, 13.4, 17.0, 20.6):
            box(((W + E) / 2, y, under(y) - 0.07), (E - W, 0.08, 0.12), GREY, 0)
        tube([(W + 0.1, 21.6, 6.3), (E - 0.2, 21.6, 6.3)], 0.32, 'metal:#b9bfc4:1', 20)       # fresh air
        for k in range(9):
            x = W + 3 + 6 * k
            cyl((x, 21.6, 6.3), 0.335, 0.06, 'metal:#b9bfc4:1', 'x', 20)
            box((x + 2, 21.3, 6.2), (0.8, 0.16, 0.2), BLACK, 0.004)
        for x in DOCKS:                                      # a red pipe for sprinklers over each dock
            tube([(x + 3.1, S + 0.3, 6.5), (x + 3.1, N - 0.3, 6.5)], 0.03, RED, 6)
    with into('roof_lights'):
        for x in np.linspace(-26, 22, 7):
            for y in (0.4, 8.6, 15.2, 20.0):
                if x > 13 and y > 13:
                    continue
                bay_lamp(x, y, 6.0)
        for k, (x, y) in enumerate(((-21, 1.5), (-9, 1.5), (3, 1.5), (18, 4), (-15, 11), (3, 11))):
            lamp(f'hall_{k}', (x, y, 5.4), '#fff4e4', 11, 0.55, 0)


def truss(x):
    low = 6.72
    box((x, 10, low), (0.12, N - S, 0.12), GREY, 0)
    ys = np.linspace(S + 0.1, N - 0.1, 17)
    for k in range(16):
        a, b = ys[k], ys[k + 1]
        for (p, q), w in (((under(a) - 0.12, under(b) - 0.12), 0.12), ((low, under(b) - 0.15) if k % 2 == 0 else (under(a) - 0.15, low), 0.06)):
            with at(m=Matrix.Translation((x, (a + b) / 2, (p + q) / 2)) @ Matrix.Rotation(math.atan2(q - p, b - a), 4, 'X')):
                box((0, 0, 0), (w, math.hypot(b - a, q - p), w), GREY, 0)
    for y in (S + 0.16, N - 0.16):
        foot = LOW + 0.3 if x > RX and y > RY else 0         # over the break room it stands on that
        box((x, y, (foot + low) / 2), (0.24, 0.3, low - foot), GREY, 0.004)
        solid((x, y, (foot + low) / 2), (0.24, 0.3, low - foot))


def bay_lamp(x, y, z):
    """A big bell of a lamp, high up."""
    tube([(x, y, z + 0.4), (x, y, under(y) - 0.1)], 0.008, DARK, 5)
    lathe([(0.06, 0.42), (0.1, 0.4), (0.12, 0.24), (0.3, 0.02), (0.29, 0.02), (0.1, 0.24)], BLACK, 22, (x, y, z))
    lathe([(0.0, 0.05), (0.27, 0.05)], GLOW, 22, (x, y, z))
    light((x, y, z), 260, (0.5, 0.5))


def marks():
    y = f'smooth:{SAND}:1'
    with into('marks'):
        for k, x in enumerate(DOCKS):
            for s in (-1, 1):
                flat([(x + s * 2.0 - 0.06, S + 0.3), (x + s * 2.0 + 0.06, S + 0.3), (x + s * 2.0 + 0.06, 3.6), (x + s * 2.0 - 0.06, 3.6)], 0.004, y)
            pic(f'dock{k + 1}', (x, 3.0, 0.004), 1.0, face='up')
        for v in (8.0, 9.4):                                 # where people walk
            flat([(W + 0.5, v - 0.05), (14.6, v - 0.05), (14.6, v + 0.05), (W + 0.5, v + 0.05)], 0.004, 'smooth:#f0f1ee:1')
        for k in range(12):
            u = 16.4 + 0.75 * k
            flat([(u, 7.4), (u + 0.42, 7.4), (u + 0.42, 9.4), (u, 9.4)], 0.004, 'smooth:#f0f1ee:1')
        pic('mural', (W + 0.02, 10.0, 3.0), 7.2, face='+x')
        framed('board', 20.6, S, 3.6, 3.6, '+y', BLACK, 0.06)


# --- Parcels ---------------------------------------------------------------------------------------------------------------------

BROWN = ('card:#cbb08a', 'card:#bfa27a', 'card:#d8c09c', 'card:#c6aa82')


def parcel(x, y, z, w, d, h, turn=0, seed=0, face='-y'):
    """A box with tape over it, and its label on the side one sees."""
    r = random.Random(seed)
    white = r.random() < 0.14
    with at(x, y, z, turn):
        box((0, 0, h / 2), (w, d, h), 'card:#ecebe4' if white else r.choice(BROWN), 0)
        with into('bits'):                                   # seen up close only
            box((0, 0, h / 2), (min(0.06, w * 0.2), d + 0.004, h + 0.004), f'smooth:{POST}:1' if white else 'smooth:#dcc394:1', 0)
        if min(w, h) > 0.16:
            s = 1 if face == '+y' else -1
            with into('bits'):
                pic(f'label{r.randrange(4)}', (r.uniform(-0.2, 0.2) * w, s * (d / 2 + 0.004), h * 0.55), min(w * 0.5, 0.2), face=face)


def load(x0, x1, y, z, deep, room_, r, face='-y'):
    """Parcels side by side from x0 to x1, no higher than room_."""
    u = x0
    while u < x1 - 0.2:
        w = min(r.uniform(0.26, 0.62), x1 - u - 0.02)
        h = r.uniform(0.35, 0.92) * room_
        if r.random() < 0.9:
            parcel(u + w / 2, y, z, w - 0.02, min(deep, r.uniform(0.7, 1.0) * deep), h, r.uniform(-3, 3), r.random(), face)
            if h < room_ * 0.5 and w > 0.36:
                parcel(u + w / 2, y, z + h, w * 0.7, deep * 0.6, room_ * 0.35, r.uniform(-12, 12), r.random(), face)
        u += w + r.uniform(0.0, 0.05)


def pallet(x, y, turn=0, z=0):
    with at(x, y, z, turn):
        for v in (-0.36, 0, 0.36):
            box((0, v, 0.055), (1.2, 0.09, 0.09), PALLET, 0)
        for k in range(6):
            box((-0.54 + 0.216 * k, 0, 0.112), (0.14, 0.82, 0.024), PALLET, 0)


def stack(x, y, turn, seed, high=3):
    """A pallet of parcels under film."""
    r = random.Random(seed)
    pallet(x, y, turn)
    with at(x, y, 0.125, turn):
        z = 0
        for k in range(high):
            h = r.uniform(0.3, 0.42)
            for i in range(3):
                for s, f in ((-1, '-y'), (1, '+y')):
                    parcel(-0.38 + 0.38 * i, s * 0.2, z, 0.37, 0.39, h, 0, r.random(), f)
            z += h
        box((0, 0, z / 2), (1.17, 0.81, z + 0.01), 'glass:#dfe8ea:.13', 0)
        solid((0, 0, z / 2), (1.2, 0.82, z + 0.2))


def racks():
    levels = (0.12, 1.5, 2.95, 4.35)
    with into('racks'):
        r = random.Random(12)
        for row_, y in enumerate((11.2, 15.6, 20.0)):
            for part, (x0, n) in enumerate(((-27.6, 7), (-6.4, 7))):
                for k in range(n + 1):
                    x = x0 + 2.7 * k
                    for v in (-0.5, 0.5):
                        box((x, y + v, 2.6), (0.09, 0.07, 5.2), BLUE, 0)
                        box((x, y + v, 0.012), (0.16, 0.14, 0.024), BLUE, 0)
                    for j in range(5):
                        a, b = 0.3 + 0.95 * j, 1.25 + 0.95 * j
                        with at(m=Matrix.Translation((x, y, (a + b) / 2)) @ Matrix.Rotation(math.atan2(b - a, 1.0 if j % 2 else -1.0), 4, 'X')):
                            box((0, 0, 0), (0.03, 1.38, 0.03), BLUE, 0)
                    if k in (0, n):
                        box((x, y, 0.2), (0.2, 1.2, 0.4), YELLOW, 0.02)
                L = 2.7 * n
                for z in levels[1:]:
                    for v in (-0.5, 0.5):
                        box((x0 + L / 2, y + v, z), (L, 0.05, 0.13), ORANGE, 0)
                    box((x0 + L / 2, y, z + 0.055), (L, 0.96, 0.02), GREY, 0)
                for j, z in enumerate(levels):
                    for k in range(n):
                        if r.random() < 0.1:
                            continue
                        a = x0 + 2.7 * k + 0.12
                        top = 1.1 if j < 3 else 0.75
                        z0 = z + (0.07 if j else -0.11)
                        if j == 0 or r.random() < 0.4:
                            for u in (a + 0.62, a + 1.86):
                                pallet(u, y, 0, z0)
                            z0 += 0.125
                            top -= 0.12
                        for v, f in ((-0.23, '-y'), (0.23, '+y')):
                            load(a, a + 2.46, y + v, z0, 0.44, top, r, f)
                solid((x0 + L / 2, y, 2.6), (L + 0.1, 1.1, 5.2))
                for k, u in enumerate((x0 - 0.06, x0 + L + 0.06)):
                    f = ('-x', '+x')[k]
                    pic(f'lane{(row_ * 2 + part) % 5}', (u - 0.1 + 0.2 * k, y, 2.2), 0.9, face=f)


# --- The belt --------------------------------------------------------------------------------------------------------------------

def belt():
    x0, x1, z = -23.5, 13.5, 0.86
    r = random.Random(5)
    with into('belt'):
        box(((x0 + x1) / 2, BELT, z - 0.02), (x1 - x0, 0.84, 0.05), RUBBER, 0.01)
        for s in (-1, 1):
            box(((x0 + x1) / 2, BELT + s * 0.47, z - 0.03), (x1 - x0, 0.08, 0.2), RED, 0.01)
            box(((x0 + x1) / 2, BELT + s * 0.47, z + 0.12), (x1 - x0, 0.03, 0.03), GREY, 0)
        for x in (x0, x1):
            cyl((x, BELT, z - 0.045), 0.05, 0.84, GREY, 'y', 14)
        n = 19
        for k in range(n):
            x = x0 + 0.6 + (x1 - x0 - 1.2) * k / (n - 1)
            for s in (-1, 1):
                box((x, BELT + s * 0.42, (z - 0.12) / 2), (0.07, 0.07, z - 0.12), GREY, 0)
            box((x, BELT, 0.3), (0.05, 0.8, 0.05), GREY, 0)
        solid(((x0 + x1) / 2, BELT, 0.5), (x1 - x0, 1.02, 1.0))
        for k in range(24):
            x = x0 + 0.8 + 1.5 * k
            if abs(x - 8.4) > 1.4 and r.random() < 0.8:
                parcel(x, BELT, z + 0.005, r.uniform(0.3, 0.7), r.uniform(0.3, 0.55), r.uniform(0.16, 0.5), r.uniform(-30, 30), r.random())
        # the scanner: a tunnel with a red line over what passes
        for s in (-1, 1):
            box((8.4, BELT + s * 0.72, 1.05), (1.8, 0.34, 2.1), WHITE, 0.03)
            pic('badge', (8.4, BELT + s * 0.8915, 1.55), 0.55, face='+y' if s > 0 else '-y')
        box((8.4, BELT, 1.95), (1.8, 1.78, 0.3), WHITE, 0.03)
        box((8.4, BELT, 2.13), (1.7, 1.6, 0.08), BLACK, 0.02)
        for u in (7.49, 9.31):
            for j in range(10):
                box((u, BELT - 0.48 + 0.107 * j, 1.5), (0.008, 0.098, 0.6), RUBBER, 0)
        box((7.485, BELT, 1.83), (0.012, 1.0, 0.03), 'glow:#ff3a28', 0)
        solid((8.4, BELT, 1.05), (1.8, 1.8, 2.1))
        with at(8.4, BELT - 0.9, 1.0):
            box((0.62, -0.02, 0.0), (0.3, 0.04, 0.4), BLACK, 0.008)
            for k, c in enumerate(('glow:#58c8a8', RED, YELLOW)):
                cyl((0.62, -0.05, 0.12 - 0.12 * k), 0.028, 0.03, c, 'y', 14)
        screen('sorter', 6.6, BELT - 0.95, 1.62, 0.8, stand=0)
        tube([(6.6, BELT - 0.9, 0), (6.6, BELT - 0.9, 1.7)], 0.03, BLACK, 8)
        for k, c in enumerate(('glow:#58e08a', YELLOW, RED)):
            cyl((9.1, BELT + 0.6, 2.24 + 0.1 * k), 0.05, 0.09, c, seg=14)
        # a chute down to each dock, a rolling cage at its foot
        for k, x in enumerate(DOCKS):
            u = x + (3.4 if k < 4 else -0.4)
            chute(u, k)
        # where the belt begins: a slope of rollers, and a table to put things on
        for j in range(18):
            cyl((x1 + 0.2 + 0.13 * j, BELT, z - 0.06 - 0.004 * j), 0.035, 0.8, GREY, 'y', 10)
        for s in (-1, 1):
            box((x1 + 1.25, BELT + s * 0.44, z - 0.09), (2.4, 0.05, 0.12), RED, 0.005)
            for u in (0.3, 2.2):
                box((x1 + u, BELT + s * 0.42, 0.37), (0.06, 0.06, 0.74), GREY, 0)
        solid((x1 + 1.25, BELT, 0.45), (2.5, 0.96, 0.9))
        parcel(x1 + 1.1, BELT, z - 0.03, 0.6, 0.5, 0.4, 8, 3)
        parcel(x1 + 1.9, BELT + 0.05, z - 0.04, 0.4, 0.4, 0.3, -14, 9)


def chute(x, k):
    """A steel slide from the belt towards the docks, with rails, and its letter over it."""
    y0, y1, z0, z1 = BELT - 0.5, 3.4, 0.82, 0.5
    L, a = math.hypot(y0 - y1, z0 - z1), math.atan2(z0 - z1, y0 - y1)
    with at(m=Matrix.Translation((x, (y0 + y1) / 2, (z0 + z1) / 2)) @ Matrix.Rotation(a, 4, 'X')):
        box((0, 0, 0), (0.9, L, 0.03), 'metal:#c6cbd0:1', 0)
        for s in (-1, 1):
            box((s * 0.46, 0, 0.09), (0.03, L, 0.2), RED, 0.004)
        parcel(-0.1, 0.4, 0.017, 0.42, 0.34, 0.3, 12, k * 7 + 1)
        parcel(0.08, -0.6, 0.017, 0.5, 0.4, 0.22, -8, k * 7 + 2)
    for s in (-1, 1):
        box((x + s * 0.44, y1 + 0.1, z1 / 2), (0.05, 0.05, z1), GREY, 0)
        box((x + s * 0.47, BELT - 0.5, 1.5), (0.05, 0.05, 3.0), BLACK, 0)
    solid((x, (y0 + y1) / 2, 0.45), (0.96, y0 - y1, 0.9))
    box((x, BELT - 0.5, 2.8), (1.0, 0.06, 0.32), BLACK, 0.004)
    pic(f'lane{k}', (x, BELT - 0.5315, 2.8), 0.94)
    pic(f'lane{k}', (x, BELT - 0.4685, 2.8), 0.94, face='+y')
    cage(x, 2.75, 0, k)


def cage(x, y, turn=0, seed=0, full=True):
    """A cage on wheels, open towards -y."""
    with at(x, y, 0, turn):
        box((0, 0, 0.19), (0.8, 0.68, 0.04), GREY, 0)
        for a in (-1, 1):
            for b in (-1, 1):
                cyl((a * 0.33, b * 0.27, 0.07), 0.07, 0.035, RUBBER, 'x', 12, 0)
                box((a * 0.33, b * 0.27, 0.13), (0.05, 0.06, 0.08), GREY, 0)
                box((a * 0.385, b * 0.325, 0.95), (0.03, 0.03, 1.5), GREY, 0)
        for z in (0.5, 0.86, 1.22, 1.68):
            for a in (-1, 1):
                box((a * 0.385, 0, z), (0.014, 0.65, 0.014), GREY, 0)
            box((0, 0.325, z), (0.77, 0.014, 0.014), GREY, 0)
        for j in range(5):
            for a in (-1, 1):
                box((a * 0.385, -0.22 + 0.11 * j, 0.95), (0.01, 0.01, 1.48), GREY, 0)
            box((-0.26 + 0.13 * j, 0.325, 0.95), (0.01, 0.01, 1.48), GREY, 0)
        box((0, 0.335, 1.4), (0.5, 0.012, 0.2), RED, 0)
        if full:
            r = random.Random(seed)
            z = 0.21
            for h in (0.36, 0.3, 0.3):
                load(-0.36, 0.37, 0, z, 0.56, h, r)
                z += h
        solid((0, 0, 0.85), (0.8, 0.68, 1.7))


# --- Vans ------------------------------------------------------------------------------------------------------------------------------

def van(x, y, turn, open_=False):
    """A delivery van, nose to +y: 5.6 m long, 2 m wide."""
    with into('vans'), at(x, y, 0, turn):
        half = 0.98
        box((0, 0, 0.36), (1.6, 5.1, 0.22), BLACK, 0.01)
        # the nose and the cab
        side_shape([(2.76, 0.32), (2.8, 0.72), (2.62, 1.04), (1.98, 1.26), (1.2, 2.18), (0.9, 2.3), (0.7, 2.3), (0.7, 0.32)], half, WHITE)
        up = Vector((0, -0.78, 0.92)).normalized()
        out = Vector((0, 0.92, 0.78)).normalized()
        c = Vector((0, 1.59, 1.72)) + out * 0.008
        emit([tuple(c + Vector((a, 0, 0)) + up * b) for a, b in ((0.86, -0.5), (-0.86, -0.5), (-0.8, 0.5), (0.8, 0.5))], [tuple(out)] * 4, [[0, 1, 2, 3]], WINDOW)
        for a in (-0.7, 0.05):
            tube([tuple(c + out * 0.015 + Vector((a, 0, 0)) + up * -0.48), tuple(c + out * 0.015 + Vector((a + 0.6, 0, 0)) + up * -0.3)], 0.009, DARK, 5)
        # the body behind it: a floor, a roof, two sides
        y0, y1, z0, z1 = -2.72, 0.7, 0.34, 2.34
        for s in (-1, 1):
            box((s * (half - 0.03), (y0 + y1) / 2, (z0 + z1) / 2), (0.06, y1 - y0, z1 - z0), WHITE, 0.02)
            box((s * (half - 0.065), (y0 + y1) / 2, (z0 + z1) / 2 + 0.08), (0.01, y1 - y0 - 0.1, z1 - z0 - 0.3), 'wood:#c8a676', 0)
            box((s * (half + 0.008), -0.05, 0.62), (0.02, 5.0, 0.14), BLACK, 0.006)
            box((s * (half + 0.002), 0.0, 1.0), (0.006, 5.2, 0.1), f'gloss:{POST}:1', 0)
            pic('livery', (s * (half + 0.0035), -1.15, 1.62), 2.5, face='+x' if s > 0 else '-x')
            for v in (0.68, -0.5):                           # the joint of the sliding door
                box((s * (half + 0.0015), v, 1.35), (0.004, 0.012, 1.7), DARK, 0)
            pane_side(s, [(1.86, 1.28), (1.2, 2.06), (0.86, 2.1), (0.86, 1.28)], half + 0.003)
            box((s * (half + 0.0015), 0.8, 0.95), (0.004, 0.01, 1.1), DARK, 0)
            box((s * (half + 0.012), 0.98, 1.16), (0.024, 0.17, 0.03), BLACK, 0.006)
            box((s * (half + 0.14), 1.76, 1.42), (0.2, 0.1, 0.26), BLACK, 0.03)
            for v in (1.78, -1.72):
                arch = [(v + 0.45 * math.cos(a), 0.35 + 0.45 * math.sin(a)) for a in np.linspace(-0.1, math.pi + 0.1, 15)]
                f = list(range(15))
                emit([(s * (half + 0.005), a, b) for a, b in arch], [(s, 0, 0)] * 15, [f if s > 0 else f[::-1]], DARK)
                rim((s * (half + 0.012), v, 0.35), 0.35, 1, '+x' if s > 0 else '-x', cap=f'gloss:{POST}:1')
            box((s * 0.72, 2.735, 0.86), (0.4, 0.1, 0.22), 'gloss:#d9e4e8:1', 0.03, rot=(-14, 0, 0))      # lights
            box((s * 0.72, 2.795, 0.85), (0.24, 0.01, 0.1), GLOW, 0, rot=(-14, 0, 0))
            box((s * (half - 0.05), y0 - 0.015, 1.25), (0.1, 0.03, 0.5), 'gloss:#c8261d:1', 0.01)
        box((0, (y0 + y1) / 2, z1), (1.96, y1 - y0, 0.06), WHITE, 0.02)
        box((0, (y0 + y1) / 2, 0.5), (1.84, y1 - y0, 0.04), 'steel:#6d7780:1', 0)
        box((0, y1 - 0.02, 1.4), (1.84, 0.04, 1.8), TIN, 0)
        box((0, 2.8, 0.44), (1.9, 0.14, 0.26), BLACK, 0.04)
        box((0, 2.8, 0.7), (0.9, 0.05, 0.14), BLACK, 0.01)
        disc('badge', (0, 2.75, 0.94), 0.09, '+y', 24, CHROME, 0.02)
        pic('s_plate', (0, 2.8715, 0.44), 0.46, face='+y')
        box((0, y0 - 0.06, 0.42), (1.9, 0.14, 0.16), BLACK, 0.03)
        for s in (-1, 1):                                    # the back doors
            with at(s * half, y0, 0, (s * -100) if open_ else 0):
                q = -s * half / 2
                box((q, -0.02, 1.36), (half - 0.012, 0.05, 1.82), WHITE, 0.015)
                box((q, -0.047, 1.78), (half - 0.3, 0.008, 0.6), WINDOW, 0.004)
                box((-s * (half - 0.12), -0.055, 1.2), (0.05, 0.03, 0.2), BLACK, 0.006)
        if open_:
            r = random.Random(31)
            for v, top in ((0.3, 1.5), (-0.4, 1.2), (-1.1, 0.7)):
                z = 0.525
                while z < top:
                    h = r.uniform(0.28, 0.42)
                    load(-0.88, 0.88, v, z, 0.62, h, r)
                    z += h
            box((0, -1.2, 2.3), (0.3, 1.0, 0.02), GLOW, 0)
            light((0, -1.2, 2.26), 26, (0.3, 1.0))
        solid((0, 0, 1.2), (2.0, 5.6, 2.4))


# --- Other things in the hall ---------------------------------------------------------------------------------------------------

def bicycle(x, y, turn=0, colour=POST):
    """A bicycle with a big box in front, nose to +x."""
    m = f'gloss:{colour}:1'
    with at(x, y, 0, turn):
        for u, r in ((-0.72, 0.33), (1.18, 0.25)):
            tube([(u + r * math.cos(a), 0, r + r * math.sin(a)) for a in np.linspace(0, math.tau, 29)], 0.022, RUBBER, 8)
            tube([(u + (r - 0.03) * math.cos(a), 0, r + (r - 0.03) * math.sin(a)) for a in np.linspace(0, math.tau, 25)], 0.01, CHROME, 5)
            for k in range(12):
                a = math.tau * k / 12
                box((u + (r - 0.03) / 2 * math.cos(a), 0, r + (r - 0.03) / 2 * math.sin(a)), (r - 0.03, 0.004, 0.004), CHROME, 0, rot=(0, -math.degrees(a), 0))
            cyl((u, 0, r), 0.03, 0.1, CHROME, 'y', 12)
        for p in ([(-0.72, 0, 0.33), (-0.28, 0, 0.3), (-0.42, 0, 0.82), (-0.72, 0, 0.33)], [(-0.28, 0, 0.3), (0.14, 0, 0.72), (-0.4, 0, 0.74)],
                  [(0.1, 0, 1.02), (0.2, 0, 0.5), (0.3, 0, 0.3), (0.95, 0, 0.3), (1.18, 0, 0.25)], [(-0.42, 0, 0.82), (-0.44, 0, 0.94)]):
            tube(p, 0.02, m, 8)
        tube([(0.0, -0.3, 1.06), (0.08, -0.12, 1.08), (0.08, 0.12, 1.08), (0.0, 0.3, 1.06)], 0.014, BLACK, 8)
        box((-0.46, 0, 0.97), (0.27, 0.15, 0.06), BLACK, 0.025)
        cyl((-0.28, 0, 0.3), 0.09, 0.02, CHROME, 'y', 20)
        for s in (-1, 1):
            box((-0.28 + s * 0.12, s * 0.12, 0.3 - s * 0.1), (0.1, 0.09, 0.02), BLACK, 0.004)
        box((0.6, 0, 0.62), (0.72, 0.56, 0.52), m, 0.03)
        box((0.6, 0, 0.9), (0.76, 0.6, 0.05), BLACK, 0.02)
        for s, f in ((-1, '-y'), (1, '+y')):
            pic('badge', (0.6, s * 0.2815, 0.62), 0.4, face=f)
        tube([(-0.2, 0, 0.3), (-0.15, 0.2, 0.0)], 0.012, BLACK, 6)
        solid((0.2, 0, 0.5), (2.3, 0.6, 1.0))


def pallet_jack(x, y, turn=0):
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * 0.18, -0.5, 0.1), (0.15, 1.1, 0.05), YELLOW, 0.01)
            cyl((s * 0.18, -0.95, 0.045), 0.04, 0.08, RUBBER, 'x', 12, 0)
            cyl((s * 0.08, 0.2, 0.09), 0.09, 0.05, RUBBER, 'x', 16, 0)
        box((0, 0.12, 0.26), (0.5, 0.2, 0.34), YELLOW, 0.03)
        cyl((0, 0.2, 0.4), 0.05, 0.4, CHROME, seg=14)
        tube([(0, 0.22, 0.5), (0, 0.42, 1.12)], 0.022, BLACK, 8)
        tube([(0, 0.42, 1.12), (-0.13, 0.45, 1.2), (-0.13, 0.49, 1.3), (0.13, 0.49, 1.3), (0.13, 0.45, 1.2), (0, 0.42, 1.12)], 0.016, RED, 8)
        solid((0, -0.2, 0.3), (0.55, 1.6, 0.6))


def forklift(x, y, turn=0):
    """Its forks towards -y."""
    with at(x, y, 0, turn):
        box((0, 0.45, 0.55), (1.06, 1.5, 0.6), YELLOW, 0.06)
        box((0, 1.12, 0.8), (1.0, 0.42, 0.9), BLACK, 0.08)
        for s in (-1, 1):
            for v, r_ in ((-0.12, 0.3), (0.98, 0.24)):
                cyl((s * 0.5, v, r_), r_, 0.2, RUBBER, 'x', 26, 0.03)
                cyl((s * 0.605, v, r_), r_ * 0.55, 0.01, GREY, 'x', 18, 0)
            for v in (-0.2, 1.1):
                box((s * 0.46, v, 1.5), (0.06, 0.06, 1.3), BLACK, 0.008)
            box((s * 0.3, -0.5, 1.15), (0.08, 0.12, 2.2), BLACK, 0.006)
            box((s * 0.24, -1.15, 0.12), (0.12, 1.15, 0.045), GREY, 0.008)
            box((s * 0.24, -0.6, 0.42), (0.12, 0.045, 0.6), GREY, 0.006)
            lathe([(0, 0.03), (0.07, 0.03), (0.08, 0)][::-1], GLOW, 14, (s * 0.4, -0.27, 1.95), rot=(90, 0, 0))
        for k in range(6):
            box((0, -0.2 + 0.26 * k, 2.16), (0.98, 0.07, 0.04), BLACK, 0.004)
        for z in (0.3, 0.62):
            box((0, -0.58, z), (0.9, 0.05, 0.1), BLACK, 0.005)
        for z in (0.4, 1.4, 2.22):
            box((0, -0.48, z), (0.6, 0.08, 0.08), BLACK, 0.004)
        box((0, 0.6, 0.93), (0.5, 0.5, 0.14), 'cloth:#26292d', 0.05)
        box((0, 0.84, 1.25), (0.48, 0.12, 0.56), 'cloth:#26292d', 0.05, rot=(-8, 0, 0))
        tube([(0, -0.08, 0.85), (0, 0.16, 1.16)], 0.02, BLACK, 8)
        with at(m=Matrix.Translation((0, 0.18, 1.18)) @ Matrix.Rotation(math.radians(-52), 4, 'X')):
            tube([(0.17 * math.cos(a), 0.17 * math.sin(a), 0) for a in np.linspace(0, math.tau, 21)], 0.013, BLACK, 6)
        pic('badge', (0, 1.3315, 0.85), 0.5, face='+y')
        cyl((0.4, 1.1, 2.24), 0.05, 0.1, 'glow:#ffa02a', seg=14)
        solid((0, 0.4, 1.1), (1.2, 1.9, 2.2))
        solid((0, -1.1, 0.12), (0.7, 1.2, 0.24))


def packing_table(x, y, turn=0, seed=1):
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, 0, 0.88), (2.4, 0.9, 0.05), 'wood:#c9a57a', 0.008)
        for a in (-1, 1):
            for b in (-1, 1):
                box((a * 1.14, b * 0.4, 0.43), (0.06, 0.06, 0.86), BLACK, 0.004)
            box((a * 1.14, 0.42, 1.5), (0.05, 0.05, 1.2), BLACK, 0.004)
        box((0, 0, 0.3), (2.3, 0.8, 0.03), GREY, 0)
        for z in (1.5, 2.05):
            box((0, 0.36, z), (2.34, 0.34, 0.03), GREY, 0.004)
        for k in range(16):                                  # flat cartons between the shelves
            box((-1.0 + 0.06 * k, 0.36, 1.76), (0.02, 0.3, 0.46), r.choice(BROWN), 0, rot=(0, 4, 0))
        for k, (c, q) in enumerate((('smooth:#dcc394:1', 0.06), (f'smooth:{POST}:1', 0.06), ('smooth:#dcc394:1', 0.05))):
            cyl((0.35 + 0.17 * k, 0.32, 1.545), q, 0.05, c, seg=18)
        cyl((0.1, 0.36, 2.25), 0.19, 2.0, 'cloth:#dfe6ea', 'x', 22)      # bubble wrap
        box((0, 0.36, 2.02), (2.2, 0.05, 0.012), GLOW, 0)
        light((0, 0.3, 2.0), 40, (2.0, 0.1))
        parcel(-0.55, -0.05, 0.905, 0.5, 0.4, 0.32, 8, seed + 2)
        box((0.45, -0.1, 0.94), (0.46, 0.4, 0.06), GREY, 0.01)    # the scales
        box((0.45, 0.2, 1.1), (0.24, 0.04, 0.12), BLACK, 0.008)
        pic('weight', (0.45, 0.179, 1.1), 0.2, glow=1)
        parcel(0.45, -0.1, 0.97, 0.3, 0.26, 0.2, -6, seed + 3)
        for k in range(3):
            parcel(-0.75 + 0.7 * k, 0.05, 0.315, 0.5, 0.5, 0.35, r.uniform(-9, 9), seed + 5 + k)
        solid((0, 0, 0.46), (2.4, 0.9, 0.92))
        solid((0, 0.36, 1.8), (2.4, 0.36, 0.9))


def hall_things():
    van(DOCKS[4], -1.6, 180, True)
    van(DOCKS[1], -1.4, 180)
    with into('hall_things'):
        for k, x in enumerate((-26.4, -24.6)):
            stack(x, 1.4 + 0.3 * k, 90, k + 3, 3 + k)
        stack(-10.6, 0.4, 90, 8, 4)
        stack(-9.0, 0.2, 86, 9, 2)
        cage(-2.8, -0.4, 90, 21)
        cage(-1.6, -0.6, 84, 22)
        cage(9.2, 0.4, 0, 23)
        cage(10.4, 0.5, 4, 24, False)
        pallet_jack(-13.4, 1.2, 160)
        forklift(-12.6, 13.5, 90)
        for k in range(3):
            bicycle(17.2, 2.0 + 1.0 * k, 0, (POST, SEA, POST)[k])
        packing_table(13.2, -2.2, 180, 40)
        thing('wet-floor-sign', -19.6, 8.8, 0, 20)
        # the wall by the parcel desk: scanners on charge, notices
        with at(E, 0.4, 1.35, -90):
            box((0, -0.03, 0), (1.5, 0.06, 0.6), BLACK, 0.01)
            for k in range(8):
                u, z = -0.56 + 0.37 * (k % 4), 0.14 - 0.28 * (k // 4)
                if k != 5:
                    box((u, -0.1, z), (0.1, 0.09, 0.2), YELLOW, 0.02)
                    box((u, -0.147, z + 0.03), (0.07, 0.004, 0.09), 'glow:#bfe4ff', 0)
                box((u + 0.09, -0.063, z), (0.015, 0.006, 0.015), 'glow:#ff4a3a' if k == 5 else 'glow:#58e08a', 0)
        framed('routes', E, -2.2, 1.9, 1.5, '-x', BLACK, 0.03)
        framed('safe', E, 6.6, 2.0, 1.7, '-x', BLACK, 0.04)
        framed('lift', E, 9.4, 1.9, 0.8, '-x', BLACK, 0.03)
        framed('wanted', E, 10.6, 1.9, 0.7, '-x', 'wood:#5d4128', 0.03)
        nameplate('s_desk', E, 4.0, '-x', 2.62, 1.1)
        nameplate('s_staff', 22.0, RY - IN, '-y', 2.62, 1.0)
        extinguisher(E, 12.6, 0.75, '-x')
        extinguisher(-12.6, S, 0.75, '+y')
        extinguisher(W, 0.4, 0.75, '+x')
        camera(W + 0.05, S + 0.3, 5.2, '+x', 40)
        camera(E - 0.05, 8.0, 5.2, '-x', 40)
        for x in (-14.3, 0.9):
            framed('lift', x, S, 2.2, 0.7, '+y', BLACK, 0.03)
        # lost and found
        for z in shelf(24.3, 13.9, 0, 2.2, 0.5, 2.0, 4):
            if z < 1.9:
                load(23.3, 25.3, 13.9, z, 0.42, 0.5, random.Random(z))
        plate('s_lost', 24.3, 13.66, 2.12, 1.3)
        bin_(14.6, 13.9, 0.25, 0.8, RED)
        bin_(15.3, 13.9, 0.25, 0.8, BLUE)
        # a gull did get in
        gull_bird(10.4, 0.5, 1.7, 200)
        gull_bird(-9.0, 0.2, 0.86, 30)


def gull_bird(x, y, z, turn=0, s=1.0):
    """Kevin, standing."""
    with at(x, y, z, turn):
        body = Matrix.Rotation(math.radians(76), 4, 'Y')
        with at(m=Matrix.Translation((0, 0, 0.2 * s)) @ body):
            lathe([(0, -0.24 * s), (0.03 * s, -0.22 * s), (0.075 * s, -0.08 * s), (0.085 * s, 0.03 * s), (0.055 * s, 0.13 * s), (0, 0.17 * s)], 'cloth:#f4f3ee', 18)
        lathe([(0, 0), (0.04 * s, 0.01 * s), (0.047 * s, 0.05 * s), (0.036 * s, 0.09 * s), (0, 0.105 * s)], 'cloth:#f4f3ee', 16, (0.14 * s, 0, 0.27 * s))
        lathe([(0.05 * s, 0), (0.036 * s, 0.1 * s)], 'cloth:#f4f3ee', 14, (0.12 * s, 0, 0.2 * s))
        box((0.2 * s, 0, 0.315 * s), (0.07 * s, 0.018 * s, 0.022 * s), 'gloss:#e2b52c:1', 0.006 * s)
        for q in (-1, 1):
            with at(m=Matrix.Translation((-0.06 * s, q * 0.07 * s, 0.22 * s)) @ Matrix.Rotation(math.radians(12), 4, 'Y')):
                box((0, 0, 0), (0.3 * s, 0.03 * s, 0.1 * s), 'cloth:#a9b2b6', 0.014 * s)
                box((-0.17 * s, 0, -0.01 * s), (0.1 * s, 0.02 * s, 0.05 * s), 'cloth:#26292d', 0.008 * s)
            box((0.158 * s, q * 0.04 * s, 0.332 * s), (0.012 * s, 0.008 * s, 0.012 * s), DARK, 0)
            tube([(0, q * 0.035 * s, 0.13 * s), (0.005 * s, q * 0.035 * s, 0.0)], 0.007 * s, 'gloss:#e2b52c:1', 6)
            box((0.025 * s, q * 0.035 * s, 0.006 * s), (0.07 * s, 0.045 * s, 0.01 * s), 'gloss:#e2b52c:1', 0.002)


# --- The break room --------------------------------------------------------------------------------------------------------------------

def staff():
    x0, y0, x1, y1 = RX + IN, RY + IN, E, N
    room('staff', x0, y0, x1, y1, LOW, 'wood:#b98a5c', ROOM, rail=None, skirting='wood:#8a5a38')
    panels(LOW, 'staff', (17.2, 20.4, 23.6), (16.6, 21.2), lamps=((18.2, 18.8), (23.0, 18.8)))
    with into('cabin'):                                      # its outside, and what lies on its roof
        wall('y', RY - IN, RX - IN, E, 0, LOW + 0.3, f'plaster:{SEA}', -1, holes('y', RY, RX, E), step=0.5, col=False)
        wall('x', RX - IN, RY - IN, N, 0, LOW + 0.3, f'plaster:{SEA}', -1, step=0.5, col=False)
        slab(RX - IN, E, RY - IN, N, LOW + 0.3, PALLET, 1, step=0.8, col=False)
        solid(((RX + E) / 2, (RY + N) / 2, LOW + 0.15), (E - RX, N - RY, 0.2))
        for z in (0.5, 1.05):
            box(((RX + E) / 2, RY, LOW + 0.3 + z), (E - RX, 0.05, 0.05), YELLOW, 0)
            box((RX, (RY + N) / 2, LOW + 0.3 + z), (0.05, N - RY, 0.05), YELLOW, 0)
        for k in range(9):
            box((RX + (E - RX) * k / 8 - 0.02 * (k == 8), RY, LOW + 0.83), (0.05, 0.05, 1.1), YELLOW, 0)
            box((RX, RY + (N - RY) * k / 8 - 0.02 * (k == 8), LOW + 0.83), (0.05, 0.05, 1.1), YELLOW, 0)
        r = random.Random(77)
        for k in range(4):
            load(16.0, 24.8, 16.2 + 1.7 * k, LOW + 0.31, 0.6, 0.9, r)
    with into('staff'):
        lockers(x0 + 0.25, 17.4, 9, 90, colour=POST)
        counter(18.4, y1 - 0.32, 0, 4.4, 0.62, SEA, sink=0.8, top='wood:#c9a57a', uppers=True)
        with at(15.7, y1 - 0.36, 0, 0):                      # the fridge
            box((0, 0, 0.95), (0.7, 0.66, 1.88), WHITE, 0.03, col=True)
            box((0, -0.334, 1.3), (0.68, 0.012, 0.006), DARK, 0)
            for z in (1.0, 1.55):
                box((0.27, -0.35, z), (0.025, 0.04, 0.3), GREY, 0.006)
            pic('note0', (-0.08, -0.3365, 1.6), 0.16, tilt=3)
            pic('note2', (0.02, -0.3365, 1.1), 0.16, tilt=-4)
        box((16.9, y1 - 0.4, 1.06), (0.5, 0.36, 0.3), 'steel:#c9cdd0:1', 0.02)       # microwave
        box((16.86, y1 - 0.583, 1.06), (0.34, 0.008, 0.2), WINDOW, 0)
        for x in (18.2, 19.6):
            thing('table', x, 18.9, 0, 0)
        for k in range(3):
            thing('waiting-chair', 17.9 + 0.95 * k, 18.1, 0, 180)
            thing('waiting-chair', 17.9 + 0.95 * k, 19.7, 0, 0)
        mug(18.0, 18.8, 0.752, POST)
        mug(19.2, 19.05, 0.752, SEA)
        forms(19.8, 18.8, 0.752, 14, 'list', 3)
        with at(18.7, 18.95, 0.752):                          # what Kevin left of the cake
            lathe([(0, 0.0), (0.17, 0.0), (0.175, 0.008), (0, 0.008)][::-1], WHITE, 24)
            box((0.04, 0.02, 0.05), (0.13, 0.1, 0.08), 'cloth:#f1e2c8', 0.01, rot=(0, 0, 20))
            box((0.04, 0.02, 0.097), (0.13, 0.1, 0.014), f'smooth:{POST}:1', 0.004, rot=(0, 0, 20))
        thing('sofa', 24.95, 19.2, 0, -90)
        workdesk(17.6, RY + 0.62, 0, 5, 'sorter', chair=False)       # whoever runs the belt sits by the window
        thing('office-chair', 17.6, RY + 1.6, 0, 10)
        board(E, 16.6, 1.75, 1.6, 1.0, '-x')
        pinned(['note0', 'note1', 'note2', 'list', 'wanted'], E, 16.6, 1.75, 1.4, 0.8, '-x', 0.24, 4)
        framed('routes', x0, 21.6, 1.8, 1.3, '+x', BLACK, 0.03)
        nameplate('s_hall', 22.0, y0, '+y', 2.62, 0.95)
        nameplate('s_exit', 22.0, y1, '-y', 2.62, 0.45)
        planter(25.1, 22.9)
        bin_(20.9, y1 - 0.3, 0.17, 0.6, RED)
        cooler(24.9, 21.6, -90)
        table_football(22.3, 19.0, 90)
    thing('wall-clock', 23.9, y1 - 0.03, 2.3, 0)


# --- The parcel desk ----------------------------------------------------------------------------------------------------------------

def desk():
    x0, y0, x1, y1 = W2, S2, E2, N2
    room('desk', x0, y0, x1, y1, DESK, 'terrazzo:#c9c5ba', [(DESK, 'plaster:#efeadc')], ceiling='plaster:#f4f1e8', rail=None, skirting=BLACK)
    with into('desk_lights'):
        for x in (29.0, 31.0, 33.0):                         # red shades over the counter
            lathe([(0.04, 0.28), (0.2, 0.0), (0.195, 0.0), (0.035, 0.27)], RED, 24, (x, 1.2, 2.1))
            lathe([(0.06, 0.08), (0, 0.08)], GLOW, 14, (x, 1.2, 2.1))
            tube([(x, 1.2, 2.38), (x, 1.2, DESK)], 0.006, BLACK, 5)
            light((x, 1.2, 2.08), 36, (0.3, 0.3), '#ffdcae')
        for x in (28.0, 30.7, 33.4, 36.1):
            for y in (-4.0, -1.4, 3.6, 6.2):
                spot(x, y, DESK, 42)
        lamp('desk_0', (31.0, 0.6, 2.6), '#ffe9cc', 7, 0.55, 0)
        lamp('desk_1', (34.5, -3.0, 2.6), '#ffe9cc', 7, 0.5, 0)
    with into('desk'):
        # the counter: planks, a red band, a white top
        a, b, y = 28.0, 34.0, 1.2
        box(((a + b) / 2, y, 0.52), (b - a, 0.7, 1.04), 'wood:#c9a57a', 0.01)
        for k in range(30):
            box((a + 0.1 + 0.2 * k, y - 0.356, 0.52), (0.185, 0.02, 0.9), 'wood:#d8b88c' if k % 3 else 'wood:#c49c6a', 0.004)
        box(((a + b) / 2, y - 0.372, 0.93), (b - a, 0.012, 0.12), RED, 0)
        box(((a + b) / 2, y, 1.06), (b - a + 0.1, 0.82, 0.05), WHITE, 0.012)
        solid(((a + b) / 2, y, 0.55), (b - a, 0.78, 1.1))
        pic('livery', (31.0, y - 0.38, 0.5), 1.3)
        register(29.2, y, 1.085, 180)
        box((32.4, y, 1.12), (0.5, 0.44, 0.06), GREY, 0.01)       # the scales
        box((32.4, y + 0.26, 1.26), (0.26, 0.04, 0.13), BLACK, 0.01)
        pic('weight', (32.4, y + 0.281, 1.26), 0.22, face='+y', glow=1)
        pic('weight', (32.4, y + 0.239, 1.26), 0.22, glow=1)
        parcel(32.4, y, 1.15, 0.36, 0.3, 0.24, 10, 61)
        pens(30.6, y, 1.085)
        forms(31.0, y - 0.05, 1.085, -8, 'list', 2)
        thing('office-chair', 30.2, 2.5, 0, 170)
        # behind it: parcels that wait for somebody
        for k in range(3):
            for z in shelf(28.0 + 2.05 * k, y1 - 0.3, 0, 2.0, 0.5, 2.2, 5, RED if k == 1 else BLACK):
                if z < 2.0:
                    load(27.06 + 2.05 * k, 28.94 + 2.05 * k, y1 - 0.3, z, 0.42, 0.42, random.Random(z + k))
        workdesk(35.6, y1 - 0.5, 180, 7, 'till')
        # lockers one opens with a code, by the way in
        with at(x0, -1.6, 0, 90):
            box((0, -0.3, 1.05), (3.6, 0.58, 2.1), BLACK, 0.01, col=True)
            box((0, -0.31, 2.16), (3.64, 0.62, 0.14), RED, 0.01)
            for k in range(6):
                u = -1.5 + 0.6 * k
                if k == 3:
                    box((u, -0.592, 1.05), (0.57, 0.012, 2.06), GREY, 0.004)
                    pic('locker', (u, -0.5995, 1.4), 0.44, glow=1)
                    box((u, -0.6, 1.0), (0.3, 0.02, 0.06), DARK, 0.004)
                    continue
                n = (4, 6, 3, 0, 6, 4)[k]
                for j in range(n):
                    h = 2.04 / n
                    z = 0.03 + h * (j + 0.5)
                    ajar = k == 1 and j == 3
                    with at(u - 0.28, -0.592, z, -70 if ajar else 0):
                        box((0.28, 0, 0), (0.56, 0.014, h - 0.02), WHITE if (k + j) % 4 else RED, 0.004)
                        box((0.5, -0.01, 0), (0.03, 0.012, 0.05), DARK, 0.002)
        bench(33.2, y0 + 0.5, 180, 2.2, 'wood:#c9a57a')
        framed('prices', x0, 2.4, 1.75, 1.0, '+x', BLACK, 0.03)
        framed('wanted', x1, 4.0, 1.75, 0.62, '-x', 'wood:#5d4128', 0.03)
        framed('routes', 34.9, y1, 1.95, 1.2, '-y', BLACK, 0.03)
        nameplate('s_only', x0, 4.0, '+x', 2.62, 0.95)
        nameplate('s_exit', 35.0, y0, '+y', 2.62, 0.45)
        # the gull of the firm, taller than most customers
        lathe([(0, 0), (0.42, 0), (0.42, 0.16), (0.36, 0.2), (0, 0.2)][::-1], RED, 34, (36.8, -0.6, 0))
        gull_bird(36.8, -0.6, 0.2, 200, 4.4)
        solid((36.8, -0.6, 0.9), (0.84, 0.84, 1.8))
        planter(37.1, 2.6)
        planter(26.9, -4.95)
        bin_(27.0, 0.75, 0.16, 0.6, BLACK)
        camera(x1 - 0.05, y1 - 0.3, 2.9, '-x', 40)
        parcel(34.75, 1.15, 0, 0.7, 0.55, 0.5, 4, 70)           # somebody sends a lot
        parcel(34.7, 1.1, 0.5, 0.5, 0.42, 0.34, -12, 71)
        parcel(35.4, 0.95, 0, 0.42, 0.4, 0.36, 24, 72)
        solid((35.0, 1.1, 0.4), (1.2, 0.6, 0.8))
    thing('wall-clock', 33.9, y1 - 0.03, 2.5, 0)


def everything():
    sheet('courier_signs')
    windows()
    doorways()
    for part in (hall, marks, racks, belt, hall_things, staff, desk):
        part()
