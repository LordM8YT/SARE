"""The inside of the Quickmoon 24/7, in the building's own metres (see places_trade.shop), its floor at z = 0."""
from functools import partial

from roomparts import *

H = 3.17
IN = 0.08                            # half an inside wall
FAR = ('gondolas', 'fridges', 'till')
HIDDEN = ('office', 'toilet', 'stock')
NIGHT, MOON, CORAL, SEA = '#28206a', '#ffd83d', '#e2553c', '#1f8f93'
INK, YELLOW, RED, PALE = f'smooth:{NIGHT}:1', f'smooth:{MOON}:1', f'smooth:{CORAL}:1', 'smooth:#e9e7df:1'
BRAND = [(2.5, 'plaster:#f3f0e6'), (2.62, 'plaster:#f0c22c'), (H, 'plaster:#3b3390')]
PLAIN = [(1.1, 'plaster:#a9b4bd'), (H, 'plaster:#f1eee4')]
BIRCH = 'wood:#d9b98a'
f = 0.13                             # the shell counts its heights from below the floor
lights = partial(panels, H)


def windows():
    for c in (-7, 7):
        opening('y', -1.7, c - 5.2, c + 5.2, 0.7 - f, 2.8 - f)
        with into('frames'):
            window_in('y', -1.7, c - 5.2, c + 5.2, 0.7 - f, 2.8 - f, 1, blind=0, frame=PALE)


def doorways():
    leaf_glass('wing_glass', 1.2, mat=f'steel:{NIGHT}:1')
    leaf_wood('wing_wood', 0.95, glass=False, mat='wood:#d9b98a')
    leaf_steel('wing_steel', 0.8, colour='#8d98a0')
    doorway('front', 'y', -1.85, 0, 2.4, 'wing_glass', 88, True, 0.3, f'steel:{NIGHT}:1', floor='terrazzo:#4a4f5a', prompt='Open / close the doors')
    doorway('office', 'y', 9.5, -9.3, 0.95, 'wing_wood', 92, mat=BIRCH)
    doorway('toilet', 'y', 9.5, -6.85, 0.95, 'wing_wood', 92, mat=BIRCH)
    doorway('stock', 'y', 9.5, 7.9, 1.6, 'wing_steel', 88, True, mat='steel:#8d98a0:1', prompt='Open / close the doors')
    doorway('back', 'y', 13.85, 9, 1.6, 'wing_steel', 88, True, 0.3, 'steel:#8d98a0:1', floor='concrete:#a8a49a', prompt='Open / close the doors')


# --- Goods: they stand with their front on y = 0 and reach towards +y ------------------------------------------------------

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


def label(name, x, y, z, r, h, seg=10, turn=0.0):
    """A picture wrapped round a can or a bottle."""
    u0, v0, u1, v1 = rect(name)
    p, n, fs, uv = [], [], [], []
    for k in range(seg + 1):
        a = 2 * math.pi * k / seg + turn
        for s in (0, 1):
            p.append((x + r * math.cos(a), y + r * math.sin(a), z + h * s))
            n.append((math.cos(a), math.sin(a), 0))
        if k:
            o = 2 * k - 2
            fs.append([o, o + 2, o + 3, o + 1])
            a, b = u0 + (u1 - u0) * (k - 1) / seg, u0 + (u1 - u0) * k / seg
            uv.append([(a, v0), (b, v0), (b, v1), (a, v1)])
    emit(p, n, fs, 'sign:' + SHEET['name'], uvs=uv, round=True)


def can(name, x, y, z, r=0.033, h=0.12):
    label(name, x, y, z, r, h, 8, r_.uniform(-0.5, 0.5) - 3 * math.pi / 4)
    lathe([(r, h), (r * 0.86, h + 0.004), (0, h + 0.002)], STEEL, 8, (x, y, z))


TINTS = ('#5a1a10', '#e88a1e', '#dfe06a', '#1c1e24', '#58a0dc', '#a8642c', '#8ccc74', '#e4ecef')


def bottle(k, x, y, z, h=0.24):
    r = 0.034
    lathe([(r, 0), (r, h * 0.62), (0.014, h * 0.86), (0.014, h * 0.9)], f'gloss:{TINTS[k]}:1', 8, (x, y, z))
    lathe([(0.018, h * 0.9), (0.018, h), (0, h)], f'gloss:{("#ffffff", "#c02c2a", "#2f6f2a")[k % 3]}:1', 8, (x, y, z))
    label(f'can{k}', x, y, z + h * 0.2, r + 0.0015, h * 0.34, 8, r_.uniform(-0.5, 0.5) - 3 * math.pi / 4)


r_ = random.Random(24)
SIZES_ = {'bag': (0.2, 0.27, 0.12, 8), 'pack': (0.175, 0.245, 0.2, 8), 'home': (0.15, 0.18, 0.2, 8), 'bar': (0.115, 0.04, 0.2, 8), 'tin': (0.08, 0.1, 0, 5), 'can': (0.07, 0.12, 0, 8),
          'sandwich': (0.16, 0.13, 0.1, 3), 'meal': (0.19, 0.137, 0.12, 3)}


def goods(kind, wide, z, room_, some=None):
    """Fill one shelf board from left to right, the same kind a few times in a row, now and then a gap."""
    w, h, d, count = SIZES_[kind]
    x, last = -wide / 2 + 0.02, None
    high = max(1, int((room_ - 0.02) / (h + 0.005))) if kind in ('tin', 'can', 'bar', 'meal', 'sandwich') else 1
    while x + w < wide / 2 - 0.01:
        k = r_.choice([q for q in (some or range(count)) if q != last])
        last = k
        for _ in range(r_.randint(2, 5) if kind != 'meal' else 2):
            if x + w > wide / 2 - 0.01:
                break
            if r_.random() > 0.05:
                y = 0.015 + r_.uniform(0, 0.02)
                for j in range(high if r_.random() < 0.8 else max(1, high - 1)):
                    if kind in ('tin', 'can'):
                        can(f'{kind}{k}', x + w / 2, y + w / 2, z + j * (h + 0.005), w * 0.47, h)
                    else:
                        s = r_.uniform(0.94, 1.0) if kind in ('bag', 'pack', 'home') else 1
                        carton(f'{kind}{k}', x + w / 2, z + j * (h + 0.003), w * 0.96, h * s, d, y)
            x += w + 0.004
        x += 0.012


def price_strip(wide, y, z):
    n = max(1, round(wide / 1.2))
    for k in range(n):
        pic('prices', (-wide / 2 + (k + 0.5) * wide / n, y, z), wide / n, 0.034)


# --- Fittings ----------------------------------------------------------------------------------------------------------------

LEVELS = (0.14, 0.52, 0.88, 1.22)


def gondola(x, y, long, sides, end=None):
    """Shelves back to back; sides: what lies on each board, one list per side. They run along y."""
    with at(x, y, 0, 90):
        with into('gondolas'):
            box((0, 0, 0.07), (long, 0.9, 0.14), 'smooth:#3a3f48:1', 0)
            box((0, 0, 0.8), (long, 0.04, 1.5), PALE, 0)
            box((0, 0, 1.57), (long + 0.03, 0.09, 0.05), INK, 0.006)
            for s in (-1, 1):
                box((s * long / 2, 0, 0.78), (0.03, 0.5, 1.56), PALE, 0.004)
                with at(s * (long / 2 + 0.0165), 0, 1.0, 90 * s):
                    pic(f'poster{(round(abs(x)) + (s > 0)) % 3}', (0, 0, 0), 0.46)
                with at(0, 0, 0, 0 if s < 0 else 180):
                    for z in LEVELS:
                        box((0, -0.235, z - 0.012), (long - 0.04, 0.43, 0.024), PALE, 0)
                        box((0, -0.455, z - 0.004), (long - 0.04, 0.012, 0.045), 'smooth:#c9cdd2:1', 0)
        solid((0, 0, 0.8), (long + 0.04, 0.92, 1.6))
        with into('goods'):
            for turn, kinds in zip((0, 180), sides):
                with at(0, 0, 0, turn):
                    for k, (z, kind) in enumerate(zip(LEVELS, kinds)):
                        with at(0, -0.44, 0):
                            goods(kind, long - 0.08, z, (LEVELS[k + 1] if k < 3 else 1.56) - z - 0.03)
                        price_strip(long - 0.06, -0.462, z - 0.004)
    if end:
        offer(x, y - long / 2 - 0.27, 0, *end)


def offer(x, y, turn, kind, k, tall=4):
    """A stack of the same goods on a low plinth at the end of an aisle, with its poster on top."""
    w, h, d, _ = SIZES_[kind]
    with into('goods'), at(x, y, 0, turn):
        box((0, 0, 0.08), (0.86, 0.46, 0.16), INK, 0.008)
        box((0, 0, 0.165), (0.84, 0.44, 0.012), YELLOW, 0.003)
        for j in range(tall):
            n = int((0.8 - 0.08 * j) / (w + 0.006))
            for i in range(n):
                u, z = (i - (n - 1) / 2) * (w + 0.006), 0.172 + j * (h + 0.004)
                if kind == 'can':
                    for v in (-0.15, -0.075, 0, 0.075, 0.15):
                        can(f'can{k}', u, v, z)
                else:
                    carton(f'{kind}{k}', u, z, w, h, 0.18, -0.19 + 0.01 * j)
                    with at(0, 0, 0, 180):
                        carton(f'{kind}{k}', u, z, w, h, 0.18, -0.19 + 0.01 * j)
        solid((0, 0, 0.6), (0.86, 0.46, 1.2))


def fridge(x, y, doors, wide=0.8, high=2.06, deep=0.78, first=0):
    """Tall coolers with glass doors in a row, their backs on y."""
    long = doors * wide
    with into('fridges'), at(x, y - deep / 2, 0):
        dark = 'smooth:#2b2f38:1'
        box((0, 0, 0.09), (long, deep - 0.06, 0.18), dark, 0)
        box((0, deep / 2 - 0.02, high / 2), (long, 0.04, high), 'smooth:#dfe6ea:1', 0)
        box((0, 0, high - 0.02), (long, deep, 0.05), dark, 0.004)
        box((0, -0.01, (high + H) / 2), (long, deep - 0.04, H - high), 'smooth:#1f5f9f:1', 0)
        box((0, -deep / 2 + 0.005, high + 0.06), (long, 0.02, 0.05), YELLOW, 0.004)
        for k in range(doors + 1):
            box((-long / 2 + k * wide, 0, high / 2), (0.035, deep - 0.04, high - 0.04), 'smooth:#dfe6ea:1' if 0 < k < doors else dark, 0)
        for k in range(doors):
            u = -long / 2 + (k + 0.5) * wide
            for j in range(5):
                box((u, 0.06, 0.24 + j * 0.355), (wide - 0.04, deep - 0.24, 0.018), 'smooth:#f3f6f7:1', 0)
            for s in (-1, 1):
                box((u + s * (wide / 2 - 0.03), -deep / 2 + 0.07, high / 2 + 0.06), (0.016, 0.02, high - 0.34), 'glow:#eaf6ff', 0)
            light((u, -deep / 2 + 0.16, high - 0.08), 16, (wide - 0.2, 0.1), '#eaf4ff')
            # the door
            for s in (-1, 1):
                box((u + s * (wide / 2 - 0.028), -deep / 2, high / 2 + 0.08), (0.045, 0.035, high - 0.2), dark, 0.004)
                box((u, -deep / 2, high / 2 + 0.08 + s * (high / 2 - 0.12)), (wide - 0.02, 0.035, 0.05), dark, 0.004)
            box((u, -deep / 2, high / 2 + 0.08), (wide - 0.08, 0.01, high - 0.26), 'glass:#dcecf2:.10', 0)
            tube([(u + 0.33, -deep / 2 - 0.015, 0.85), (u + 0.33, -deep / 2 - 0.055, 0.88), (u + 0.33, -deep / 2 - 0.055, 1.32), (u + 0.33, -deep / 2 - 0.015, 1.35)], 0.010, STEEL, 6)
        solid((0, 0, H / 2), (long, deep, H))
    with into('goods'), at(x, y - deep / 2, 0):
        for k in range(doors):
            for j in range(5):
                z = 0.25 + j * 0.355
                with at(-long / 2 + (k + 0.5) * wide, -deep / 2 + 0.13, 0):
                    if (k // 2 + first) % 2 == 0 and j < 3 or j == 0:
                        goods('can', wide - 0.08, z, 0.3, ((k + j) % 8, (k + j + 3) % 8))
                    else:
                        for i in range(9):
                            q = ((k + first) * 3 + j + i // 3 * 2) % 8
                            if r_.random() > 0.06:
                                bottle(q, (i - 4) * 0.078, 0.05, z, 0.24 if j % 2 else 0.27)
                    price_strip(wide - 0.08, -0.012, z - 0.012)


def chilled(x, y, long, face):
    """An open cooler with steps of sandwiches and ready meals."""
    with at(x, y, 0, FACE[face]):
        with into('fridges'):
            for s in (-1, 1):
                box((s * (long / 2 - 0.02), -0.4, 1.0), (0.04, 0.8, 2.0), INK, 0.008)
            box((0, -0.03, 1.0), (long, 0.05, 2.0), 'smooth:#eef2f3:1', 0)
            box((0, -0.41, 0.2), (long - 0.06, 0.78, 0.4), INK, 0.01)
            box((0, -0.805, 0.3), (long - 0.06, 0.01, 0.05), YELLOW, 0)
            box((0, -0.36, 1.95), (long - 0.04, 0.62, 0.1), INK, 0.008)
            box((0, -0.6, 1.893), (long - 0.2, 0.05, 0.012), 'glow:#f4faff', 0)
            for k in range(round(long / 1.2)):
                light((-long / 2 + (k + 0.5) * long / round(long / 1.2), -0.5, 1.88), 22, (1.0, 0.1), '#f2f8ff')
            for z, d in ((0.44, 0.74), (0.82, 0.56), (1.17, 0.5), (1.5, 0.44)):
                box((0, -0.05 - d / 2, z - 0.012), (long - 0.08, d, 0.02), 'smooth:#eef2f3:1', 0)
                box((0, -0.05 - d, z), (long - 0.08, 0.012, 0.045), 'smooth:#c9cdd2:1', 0)
            solid((0, -0.4, 1.0), (long, 0.8, 2.0))
        with into('goods'):
            for (z, d, kind) in ((0.44, 0.74, 'meal'), (0.82, 0.56, 'sandwich'), (1.17, 0.5, 'sandwich'), (1.5, 0.44, 'can')):
                for back in ((0, 0.22) if z < 1 else (0,)):
                    with at(0, -0.05 - d + 0.01 + back, 0):
                        goods(kind, long - 0.12, z + (0.05 if back else 0), 0.17 if kind != 'sandwich' else 0.29)
                price_strip(long - 0.1, -0.058 - d, z)


def freezer(x, y, long=2.1, turn=0):
    """A chest of ice cream with sliding glass lids."""
    with at(x, y, 0, turn):
        with into('fridges'):
            box((0, 0, 0.06), (long - 0.06, 0.84, 0.12), 'smooth:#2b2f38:1', 0)
            for s in (-1, 1):
                box((0, s * 0.42, 0.46), (long, 0.06, 0.7), 'smooth:#4a9fc9:1', 0.012)
                box((s * (long / 2 - 0.03), 0, 0.46), (0.06, 0.8, 0.7), 'smooth:#4a9fc9:1', 0.012)
                box((0, s * 0.42, 0.83), (long + 0.02, 0.08, 0.05), PALE, 0.012)
                box((s * (long / 2 - 0.03), 0, 0.83), (0.08, 0.8, 0.05), PALE, 0.012)
                box((s * long / 4, 0, 0.845 + 0.008 * s), (long / 2 + 0.02, 0.78, 0.008), 'glass:#dcecf2:.16', 0)
                box((s * 0.05, 0, 0.85 + 0.008 * s), (0.03, 0.78, 0.018), STEEL, 0.004)
                with at(0, s * 0.452, 0.47, 0 if s < 0 else 180):
                    pic('s_ice', (0, 0, 0), 1.3)
            box((0, 0, 0.5), (long - 0.1, 0.8, 0.02), 'smooth:#f4f8fa:1', 0)
            for k in range(3):
                box((-long / 2 + (k + 1) * long / 4, 0, 0.62), (0.012, 0.78, 0.24), STEEL, 0)
            light((0, 0, 0.8), 14, (long - 0.3, 0.6), '#eef6ff')
            solid((0, 0, 0.43), (long, 0.9, 0.86))
        with into('goods'):
            for b in range(4):
                u0 = -long / 2 + (b + 0.5) * long / 4
                for i in range(3):
                    for j in range(6):
                        with at(u0 + (i - 1) * 0.145, -0.31 + j * 0.122, 0.56 + r_.uniform(0, 0.08), r_.uniform(-14, 14)):
                            pic(f'bar{(b * 3 + (j > 2)) % 8}', (0, 0, 0.03), 0.138, 0.1, face='up')
                            box((0, 0, 0.012), (0.136, 0.096, 0.03), ('smooth:#dfe6ea:1', YELLOW, RED, 'smooth:#8fc4d0:1')[(b + j // 3) % 4], 0)


def magazines(x, y, long, turn=0):
    with into('till_things'), at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * long / 2, 0.02, 0.56), (0.03, 0.44, 1.12), PALE, 0.004)
        for j in range(3):
            yy, z = -0.16 + 0.13 * j, 0.2 + 0.31 * j
            box((0, yy - 0.05, z - 0.01), (long, 0.12, 0.02), PALE, 0)
            box((0, yy - 0.105, z + 0.025), (long, 0.01, 0.07), INK, 0)
            box((0, yy + 0.03, z + 0.13), (long, 0.012, 0.28), PALE, 0, rot=(-14, 0, 0))
            n = int(long / 0.235)
            for k in range(n):
                name = f'mag{(k + 3 * j) % 8}' if j else 'daily'
                with at(m=Matrix.Translation((-long / 2 + (k + 0.5) * long / n, yy - 0.055, z)) @ Matrix.Rotation(math.radians(-14), 4, 'X')):
                    box((0, 0.012, 0.142), (0.205, 0.018, 0.278), 'paper:#f3efe6', 0)
                    pic(name, (0, 0.001, 0.142), 0.208, 0.282)
        solid((0, 0.02, 0.56), (long, 0.44, 1.12))


def cups(x, y, z, count, c='#f3efe6', r=0.04):
    for k in range(count):
        lathe([(r * 0.7, k * 0.014), (r, 0.1 + k * 0.014), (r * 1.05, 0.105 + k * 0.014), (r * 0.94, 0.105 + k * 0.014)] + ([(0, 0.02)] if k == 0 and count == 1 else []), f'smooth:{c}:1', 12, (x, y, z))


def coffee_machine(x, y, z, turn=0):
    with at(x, y, z, turn):
        box((0, 0.04, 0.34), (0.42, 0.4, 0.68), DARK, 0.016)
        box((0, -0.12, 0.02), (0.4, 0.24, 0.04), STEEL, 0.006)
        for k in range(9):
            box((-0.16 + k * 0.04, -0.12, 0.042), (0.012, 0.2, 0.004), DARK, 0)
        box((0, -0.15, 0.5), (0.42, 0.08, 0.34), 'gloss:#2a2d33:1', 0.012)
        box((0.0, -0.192, 0.56), (0.26, 0.006, 0.17), 'gloss:#0c0e10:1', 0)
        for i in range(3):
            for j in range(2):
                box((-0.08 + i * 0.08, -0.196, 0.525 + j * 0.07), (0.06, 0.004, 0.05), ('glow:#ffcf8a', 'glow:#c98a5a', 'glow:#fff2dc')[(i + j) % 3], 0)
        for s in (-1, 1):
            cyl((s * 0.03, -0.14, 0.31), 0.012, 0.05, STEEL, seg=8)
            lathe([(0.075, 0), (0.09, 0.22), (0.08, 0.22)], 'glass:#cfd6d8:.3', 14, (s * 0.1, 0.06, 0.68))
            lathe([(0.0, 0.13), (0.078, 0.13)][::-1], 'smooth:#3a2114:1', 14, (s * 0.1, 0.06, 0.68))


def slush(x, y, z, turn=0):
    with at(x, y, z, turn):
        box((0, 0.02, 0.17), (0.52, 0.42, 0.34), PALE, 0.014)
        box((0, -0.24, 0.02), (0.5, 0.14, 0.04), DARK, 0.006)
        for s, c in ((-1, '#e2354a'), (1, '#2f86e0')):
            u = s * 0.125
            box((u, 0.02, 0.6), (0.2, 0.38, 0.5), f'glass:{c}:.85', 0.03)
            box((u, 0.02, 0.87), (0.215, 0.4, 0.05), DARK, 0.012)
            box((u, -0.2, 0.42), (0.05, 0.05, 0.09), DARK, 0.008)
            box((u, -0.24, 0.46), (0.03, 0.06, 0.02), f'gloss:{c}:1', 0.005)
        pic('poster1', (0, -0.1915, 0.17), 0.18, 0.25)


def hot_dogs(x, y, z, turn=0):
    with at(x, y, z, turn):
        box((0, 0, 0.07), (0.72, 0.46, 0.14), STEEL, 0.012)
        for k in range(7):
            cyl((0, -0.18 + 0.06 * k, 0.155), 0.021, 0.66, STEEL, 'x', 10, 0)
        for k in range(6):
            for i in range(3):
                if (k * 3 + i) % 7 != 5:
                    lathe([(0, -0.085), (0.013, -0.078), (0.017, -0.06), (0.017, 0.06), (0.013, 0.078), (0, 0.085)], f"gloss:{('#a8431f', '#8f3518', '#b8552a')[(k + i) % 3]}:1", 8, (-0.21 + 0.21 * i, -0.15 + 0.06 * k, 0.186), 'x')
        for s in (-1, 1):
            box((s * 0.355, 0, 0.3), (0.012, 0.44, 0.3), 'glass:#dcecf2:.14', 0)
        box((0, -0.225, 0.33), (0.71, 0.01, 0.24), 'glass:#dcecf2:.12', 0, rot=(-14, 0, 0))
        box((0, 0.03, 0.46), (0.74, 0.4, 0.025), STEEL, 0.006)
        box((0, 0.03, 0.444), (0.6, 0.06, 0.008), 'glow:#ffb45a', 0)


def bakery(x, y, z, turn=0):
    with at(x, y, z, turn):
        for zz in (0.012, 0.24, 0.49):
            box((0, 0, zz), (0.78, 0.44, 0.022), BIRCH if zz < 0.4 else STEEL, 0.004)
        for s in (-1, 1):
            box((s * 0.384, 0, 0.25), (0.01, 0.44, 0.48), 'glass:#dcecf2:.14', 0)
        box((0, 0.215, 0.25), (0.77, 0.01, 0.48), 'glass:#dcecf2:.14', 0)
        box((0, -0.215, 0.25), (0.77, 0.01, 0.48), 'glass:#dcecf2:.12', 0)
        box((0, 0, 0.476), (0.6, 0.04, 0.008), 'glow:#ffe0a8', 0)
        for k in range(8):
            thing('croissant', -0.27 + 0.18 * (k % 4), -0.09 + 0.18 * (k // 4), 0.024, 20 + 7 * k, 0.9)
        for k in range(10):
            lathe([(0.02, 0), (0.048, 0.012), (0.05, 0.026), (0.03, 0.04), (0.016, 0.03)], f"gloss:{('#e58aa8', '#5a2f1c', '#f0d8a0')[k % 3]}:1", 12, (-0.28 + 0.14 * (k % 5), -0.09 + 0.17 * (k // 5), 0.252))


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


def gumballs(x, y, c, turn=0):
    r = random.Random(c)
    with at(x, y, 0, turn):
        lathe([(0, 0), (0.17, 0), (0.17, 0.02), (0.03, 0.05), (0.03, 0.62), (0.12, 0.66), (0.13, 0.9), (0.1, 0.93)], f'gloss:{c}:1', 16)
        lathe([(0.1, 0.93), (0.17, 1.0), (0.19, 1.1), (0.17, 1.2), (0.1, 1.27)], 'glass:#e8f2f4:.2', 16)
        lathe([(0.11, 1.26), (0.12, 1.3), (0.04, 1.35), (0, 1.36)], f'gloss:{c}:1', 16)
        cyl((0, -0.13, 0.8), 0.035, 0.03, STEEL, 'y', 12)
        box((0, -0.15, 0.8), (0.07, 0.02, 0.014), STEEL, 0.004)
        for k in range(46):
            a, q, z = r.uniform(0, 6.3), r.uniform(0.3, 1) ** 0.5, 0.955 + 0.0042 * k
            q *= 0.075 + 0.075 * min(1, (z - 0.94) / 0.08)
            lathe([(0, -0.022), (0.019, -0.01), (0.019, 0.01), (0, 0.022)], f"gloss:{r.choice((CORAL, MOON, '#4a9fc9', '#5aa84a', '#e58aa8', '#ffffff'))}:1", 6, (q * math.cos(a), q * math.sin(a), z))
        solid((0, 0, 0.66), (0.34, 0.34, 1.32))


def baskets(x, y, turn=0):
    with at(x, y, 0, turn):
        for s in (-1, 1):
            box((s * 0.2, 0, 0.05), (0.03, 0.34, 0.1), IRON, 0.004)
        for k in range(7):
            z = 0.1 + k * 0.05
            for s in (-1, 1):
                box((0, s * 0.15, z + 0.1), (0.46, 0.012, 0.2), RED, 0.003, rot=(s * -8, 0, 0))
                box((s * 0.215, 0, z + 0.1), (0.012, 0.3, 0.2), RED, 0.003, rot=(0, s * 8, 0))
            box((0, 0, z + 0.205), (0.48, 0.34, 0.008), RED, 0) if k < 6 else box((0, 0, z + 0.02), (0.42, 0.28, 0.01), RED, 0)
        tube([(-0.22, 0, 0.6), (-0.2, 0.1, 0.62), (0.2, 0.1, 0.62), (0.22, 0, 0.6)], 0.008, STEEL, 6)
        solid((0, 0, 0.32), (0.5, 0.36, 0.64))


def stool(x, y, c=MOON):
    lathe([(0, 0), (0.19, 0), (0.19, 0.015), (0.03, 0.04), (0.025, 0.68), (0.06, 0.7)], STEEL, 18, (x, y, 0))
    lathe([(0.0, 0.7), (0.165, 0.7), (0.175, 0.72), (0.17, 0.75), (0.1, 0.765), (0, 0.76)], f'smooth:{c}:1', 18, (x, y, 0))
    lathe([(0.13, 0.28), (0.14, 0.29), (0.13, 0.3), (0.12, 0.29), (0.13, 0.28)], STEEL, 18, (x, y, 0))
    solid((x, y, 0.38), (0.3, 0.3, 0.76))


def hanging(name, x, y, w, face='-y', z=2.62):
    h = w / shape(name)
    with at(x, y, z, FACE[face]):
        box((0, 0, 0), (w + 0.03, 0.04, h + 0.03), INK, 0.006)
        for t in (0, 180):
            with at(0, 0, 0, t):
                pic(name, (0, -0.0215, 0), w, glow=1)
        for s in (-1, 1):
            tube([(s * w * 0.42, 0, h / 2), (s * w * 0.42, 0, H - z)], 0.004, STEEL, 5)


def cases(x, y, count, seed, turn=0, z=0.0):
    """Trays of cans wrapped in film, stacked."""
    r = random.Random(seed)
    with at(x, y, z, turn):
        for k in range(count):
            a = r.randrange(8)
            with at(0, 0, 0.14 * k, r.uniform(-3, 3)):
                box((0, 0, 0.066), (0.4, 0.27, 0.126), 'gloss:' + ('#a81e22', '#e88a1e', '#e6c81e', '#15171c', '#2470b8', '#b8763a', '#4a9a3c', '#dfe6ea')[a] + ':1', 0.012)
                for t in (0, 180):
                    with at(0, 0, 0.066, t):
                        pic(f'can{a}', (0, -0.1365, 0), 0.24, 0.1)
                box((0, 0, 0.012), (0.41, 0.28, 0.024), 'card:#c9a070', 0.002)
        solid((0, 0, 0.07 * count), (0.42, 0.29, 0.14 * count))


# --- Rooms ------------------------------------------------------------------------------------------------------------------

def shop():
    x0, y0, x1, y1 = -12.7, -1.7, 12.7, 9.5 - IN
    room('shop', x0, y0, x1, y1, H, 'terrazzo:#e0dbd0', BRAND, rail=None, skirting='wood:#4b4438')
    lights('shop', (-11, -7.5, -3.9, -0.5, 2.9, 6.4, 10.2), (-0.4, 2.4, 5.2, 7.9), 90, 60, ((-10.6, 2.4), (-7.4, 6.6), (-3.9, 2.0), (-0.5, 6.4), (2.9, 2.0), (6.4, 6.4), (10.2, 1.4), (10.2, 6.4)))
    with into('floor_shell'):                                              # a dark way in, and a line towards the till
        slab(-1.5, 1.5, y0, 0.1, 0.006, 'carpet:#4a4f5a', step=0.6, col=False)
        slab(-7.9, -7.8, -0.9, 6.2, 0.004, 'terrazzo:#e8b92c', step=0.8, col=False)
    snack, pantry, home = ('pack', 'bag', 'bag', 'bar'), ('tin', 'pack', 'pack', 'tin'), ('home', 'home', 'home', 'home')
    gondola(-5.6, 4.6, 4.8, (('home', 'pack', 'home', 'tin'), snack), ('can', 0, 5))
    gondola(-2.2, 4.6, 4.8, (snack, ('bag', 'bag', 'bar', 'bar')), ('pack', 2, 4))
    gondola(1.2, 4.6, 4.8, (('bag', 'pack', 'bag', 'bar'), pantry), ('bag', 0, 3))
    gondola(4.6, 4.6, 4.8, (pantry, home), ('can', 4, 5))
    offer(6.5, 0.7, 0, 'can', 2, 5)
    offer(10.2, 1.9, 0, 'home', 6, 5)
    offer(6.3, 7.2, 0, 'pack', 5, 4)
    fridge(0.6, y1, 14)
    with into('fridges'):
        for u in (-3.2, 4.4):
            pic('s_drinks', (u, y1 - 0.776, 2.64), 2.4, glow=1)
        with at(0.6, y1 - 0.776, 2.64):
            pic('logo', (0, 0, 0), 2.6, glow=1)
    freezer(7.9, 3.3, 2.1, 90)
    freezer(7.9, 5.5, 2.1, 90)
    chilled(x1, 4.5, 5.0, '-x')
    with into('till'):
        nameplate('s_fresh', x1, 4.5, '-x', 2.3, 2.0)
        for name, u in (('s_home', -3.9), ('s_snacks', -0.5), ('s_pantry', 2.9)):
            hanging(name, u, 3.0, 1.3)
    # --- the till
    with into('till'):
        for a, b in ((y0 + 0.01, 4.3),):
            m, n = (a + b) / 2, b - a
            box((-9.2, m, 0.48), (0.62, n, 0.94), INK, 0.004)
            box((-9.2, m, 0.05), (0.56, n - 0.05, 0.1), DARK, 0)
            box((-9.2, m, 0.985), (0.74, n + 0.02, 0.04), 'terrazzo:#efece4', 0.008)
            box((-8.882, m, 0.88), (0.02, n, 0.05), YELLOW, 0.004)
            solid((-9.2, m, 0.5), (0.7, n, 1.0))
            for k in range(14):                                            # ribs down the front
                box((-8.88, a + 0.2 + k * (n - 0.4) / 13, 0.46), (0.02, 0.05, 0.72), 'smooth:#3b3390:1', 0.006)
        box((-10.78, 5.55, 0.48), (3.82, 0.56, 0.94), INK, 0.004)
        box((-10.78, 5.55, 0.985), (3.84, 0.7, 0.04), 'terrazzo:#efece4', 0.008)
        box((-10.78, 5.852, 0.88), (3.82, 0.02, 0.05), YELLOW, 0.004)
        solid((-10.78, 5.55, 0.5), (3.84, 0.68, 1.0))
        hanging('s_pay', -9.2, 2.4, 1.7, '+x', 2.5)
        letters('QUICKMOON', (x0 + 0.05, 2.2, 2.22), 0.36, 0.05, 'glow:#ffc81e', face='+x')
        with at(x0 + 0.05, 0.55, 2.2, 90):                                 # the moon beside the name
            for k in range(24):
                a0, a1 = (math.radians(50 + 260 * j / 24) for j in (k, k + 1))
                tube([(0.17 * math.cos(a0), -0.01, 0.17 * math.sin(a0)), (0.17 * math.cos(a1), -0.01, 0.17 * math.sin(a1))], 0.012 + 0.03 * math.sin(math.pi * (k + 0.5) / 24), 'glow:#ffc81e', 6)
    with into('till_things'):
        z = 1.006
        for y in (1.1, 3.2):
            register(-9.22, y, z, -90)
        for k in range(3):                                                 # sweets beside the tills
            with at(-8.95, -0.7 + 0.3 * k, z, 90):
                box((0, 0.12, 0.02), (0.27, 0.26, 0.04), PALE, 0.004)
                box((0, 0.24, 0.16), (0.27, 0.012, 0.3), PALE, 0.003)
                for j in range(3):
                    for i in range(2):
                        carton(f'bar{(k * 3 + j) % 8}', -0.065 + 0.13 * i, 0.045 + 0.085 * j, 0.12, 0.045, 0.1, 0.0 + 0.07 * j)
        lathe([(0, 0), (0.07, 0), (0.08, 0.14), (0.06, 0.18), (0.06, 0.2)], 'glass:#e8f2f4:.25', 16, (-9.0, 2.2, z))
        for k in range(14):
            cyl((-9.0 + 0.045 * math.cos(k * 2.4), 2.2 + 0.045 * math.sin(k * 2.4), z + 0.01 + 0.006 * k), 0.013, 0.004, BRASS, seg=8, bevel=0)
        box((-9.0, 1.95, z + 0.09), (0.012, 0.16, 0.18), 'smooth:#ffffff:1', 0.003)
        # goods behind the till
        counter(x0 + 0.31, 1.2, 90, 5.4, 0.6, NIGHT, None, top='terrazzo:#efece4')
        with at(x0 + 0.02, 1.3, 0, 90):
            for k, zz in enumerate((1.18, 1.46, 1.74)):
                box((0, -0.14, zz), (5.0, 0.28, 0.022), PALE, 0)
                price_strip(5.0, -0.285, zz)
                with at(0, -0.27, 0):
                    goods(('home', 'tin', 'bar')[k], 4.9, zz + 0.012, 0.2, (4, 7, 3, 6) if k == 0 else None)
            for s in (-1, 0, 1):
                box((s * 2.49, -0.14, 1.45), (0.024, 0.28, 0.62), PALE, 0)
        with at(x0 + 0.4, 3.6, 0.896, 90):
            screen('cctv', 0, 0.05, 0, 0.44, tilt=-4)
        thing('telephone', x0 + 0.4, -0.9, 0.896, 80)
        pic_ = lambda n, y, zz: framed(n, x0, y, zz, 0.62, '+x', PALE)
        pic_('poster3', 4.6, 1.8)
        thing('office-chair', -10.9, 0.0, 0, 70)
        box((-10.6, 2.2, 0.008), (0.9, 3.2, 0.016), RUBBER, 0.004)
        # hot food on the short counter, towards the customers
        hot_dogs(-9.7, 5.55, z, 180)
        bakery(-10.75, 5.55, z, 180)
        slush(-11.65, 5.55, z, 180)
        cups(-12.25, 5.65, z, 6)
        cups(-12.4, 5.45, z, 9, '#e2553c', 0.045)
        hanging('hotfood', -10.75, 5.3, 1.15, '+y', 2.35)
        # coffee
        counter(x0 + 0.31, 7.75, 90, 2.9, 0.6, '#5a3322', None, top=BIRCH)
        for y in (7.0, 7.62):
            coffee_machine(x0 + 0.3, y, 0.895, 90)
        for k in range(4):
            cups(x0 + 0.22 + 0.13 * (k % 2), 8.15 + 0.13 * (k // 2), 0.895, 7 - k, ('#5a3322', '#f3efe6')[k % 2])
        for k in range(3):
            box((x0 + 0.3, 8.5 + 0.13 * k, 0.945), (0.2, 0.11, 0.1), 'smooth:#3a4048:1', 0.005)
            box((x0 + 0.3, 8.5 + 0.13 * k, 0.998), (0.16, 0.08, 0.02), ('paper:#f7f3ea', 'paper:#e0c08a', 'paper:#e8a0a0')[k], 0.004)
        nameplate('s_coffee', x0, 7.75, '+x', 2.3, 1.7)
        framed('coffee', x0, 7.75, 1.86, 0.86, '+x', DARK)
        framed('poster0', -11.3, y1, 1.6, 0.62, '-y', PALE)
        nameplate('s_staff', -9.3, y1, '-y', 2.4 + 0.05, 0.7)
        nameplate('s_wc', -6.85, y1, '-y', 2.45, 0.5)
        nameplate('s_staff', 7.9, y1, '-y', 2.45, 0.9)
        # far corner
        cash_machine(9.6, y1 - 0.33)
        copier(10.75, y1 - 0.33)
        framed('poster2', 11.9, y1, 1.65, 0.72, '-y', PALE)
        bin_(12.35, y1 - 0.3, 0.19, 0.6)
        # by the windows
        magazines(-5.2, y0 + 0.28, 4.4, 180)
        baskets(2.0, y0 + 0.35)
        baskets(2.6, y0 + 0.35)
        box((8.9, y0 + 0.26, 0.98), (6.4, 0.44, 0.04), BIRCH, 0.01)
        for k in range(4):
            tube([(5.9 + 2 * k, y0 + 0.06, 0.96), (5.9 + 2 * k, y0 + 0.3, 0.96), (5.9 + 2 * k, y0 + 0.06, 0.6)], 0.014, IRON, 6)
        solid((8.9, y0 + 0.26, 0.98), (6.4, 0.44, 0.06))
        for k in range(6):
            stool(6.3 + 1.0 * k, y0 + 0.78, (MOON, CORAL, SEA)[k % 3])
        cups(7.1, y0 + 0.24, 1.0, 1)
        carton('home0', 9.4, 1.0, 0.11, 0.1, 0.11, y0 + 0.2)
        with at(8.5, y0 + 0.25, 1.001, 12):
            pic('daily', (0, 0, 0.002), 0.3, face='up')
        for k, (c, y) in enumerate((('#c02c2a', 0.35), ('#2470b8', 0.8), ('#e8b021', 1.25))):
            gumballs(x1 - 0.24, y, c, -90)
        framed('poster1', x1, -0.7, 1.65, 0.7, '-x', PALE)
        framed('poster0', x1, 8.2, 1.65, 0.72, '-x', PALE)
        with at(4.2, 0.0, 0, 25):
            thing('wet-floor-sign', 0, 0, 0, 0)
        extinguisher(6.72, y1, 0.75, '-y')
        thing('wall-clock', -8.05, y1 - 0.02, 2.85, 0, 1.1)
        for x, y, face, t in ((x0 + 0.02, 5.0, '+x', -35), (x1 - 0.02, 8.9, '-x', 35), (1.6, y0 + 0.02, '+y', 0)):
            camera(x, y, 2.85, face, t)


def office():
    x0, y0, x1, y1 = -12.7, 9.5 + IN, -8.3 - IN, 13.7
    room('office', x0, y0, x1, y1, H, 'carpet:#66727c', PLAIN, rail=BIRCH)
    lights('office', (-11.4, -9.5), (11.6,), 90, 56, ((-10.5, 11.6),))
    with into('office_things'):
        workdesk(-11.2, 12.8, 0, 14, 'cctv', wide=1.8, top=BIRCH, second='records')
        board(-11.2, y1, 1.75, 1.6, 0.9, '-y')
        pinned(['note0', 'note1', 'note2', 'rota'], -11.2, y1, 1.75, 1.5, 0.8, '-y', 0.24, 3)
        framed('rota', x0, 11.2, 1.7, 0.9, '+x', PALE)
        with at(-8.8, 13.3):                                               # the safe
            box((0, 0, 0.42), (0.6, 0.56, 0.84), 'steel:#4a525a:1', 0.014, col=True)
            box((0, -0.285, 0.44), (0.5, 0.02, 0.7), 'steel:#59626b:1', 0.008)
            cyl((-0.08, -0.31, 0.5), 0.055, 0.03, STEEL, 'y', 20)
            for k in range(3):
                a = math.radians(30 + 120 * k)
                tube([(0.12, -0.32, 0.5), (0.12 + 0.07 * math.cos(a), -0.32, 0.5 + 0.07 * math.sin(a))], 0.008, STEEL, 6)
            box((0.0, 0, 0.92), (0.3, 0.2, 0.15), 'card:#c9a070', 0.003)
        thing('filing-cabinet', -9.5, 13.35, 0, 0)
        lockers(x0 + 0.26, 10.35, 4, 90, 0.38, 1.9, 0.48, '#8d98a0')
        thing('waiting-chair-blue', -8.75, 11.5, 0, -90)
        framed('poster3', x1, 12.2, 1.7, 0.6, '-x', PALE)
        bin_(-9.9, 12.3)


def toilet():
    x0, y0, x1, y1 = -8.3 + IN, 9.5 + IN, -5.4 - IN, 13.7
    room('toilet', x0, y0, x1, y1, H, 'tile:#8f9aa6', [(1.8, 'tile:#e6ebee'), (H, 'plaster:#f1eee4')], rail=INK, skirting=None)
    lights('toilet', (-6.85,), (10.8, 12.7), 0, 44, ((-6.85, 11.6),))
    with into('toilet_things'):
        thing('toilet', -7.5, y1 - 0.42, 0, 0)
        box((-6.75, 13.0, 1.0), (0.04, 1.4, 1.9), 'smooth:#3b3390:1', 0.006, col=True)
        with at(x1, 11.6, 0, 270):
            box((0, -0.24, 0.8), (1.2, 0.46, 0.06), 'terrazzo:#efece4', 0.01)
            lathe([(0.17, 0.0), (0.15, -0.02), (0.05, -0.06), (0, -0.06)][::-1], 'gloss:#ffffff:1', 20, (0, -0.24, 0.8335))
            lathe([(0.17, 0), (0.185, 0.014), (0.19, 0)], 'gloss:#ffffff:1', 20, (0, -0.24, 0.8305))
            tube([(0, -0.05, 0.83), (0, -0.05, 1.0), (0, -0.13, 1.03), (0, -0.18, 0.99)], 0.012, STEEL, 8)
            box((0, -0.01, 1.55), (1.0, 0.02, 0.9), 'metal:#dfe4e6:1', 0.005)
            solid((0, -0.24, 0.68), (1.2, 0.46, 0.3))
            box((0.8, -0.07, 1.25), (0.24, 0.14, 0.34), PALE, 0.012)
            carton('home6', -0.45, 0.832, 0.12, 0.12, 0.1, -0.2)
        framed('wash', x1, 12.6, 1.6, 0.4, '-x', PALE)
        bin_(-5.75, 12.4)
        cyl((-8.1, 12.9, 0.75), 0.055, 0.1, 'paper:#ffffff', 'y', 12)
        nameplate('s_exit', -6.85, y0, '+y', 2.45, 0.4)


def stock():
    x0, y0, x1, y1 = -5.4 + IN, 9.5 + IN, 12.7, 13.7
    room('stock', x0, y0, x1, y1, H, 'concrete:#aaa69c', [(1.2, 'block:#8fa0ad'), (H, 'block:#e9e6dc')], ceiling='concrete:#d8d5cc', rail=None, skirting=None)
    with into('stock_lights'):
        for k, x in enumerate((-3.2, 0.2, 3.6, 7.2, 10.8)):
            tube_lamp(x, 11.6, H - 0.4, H, 0, 1.5, 62, f'stock_{k}' if k in (0, 2, 3) else None)
    with into('stock_things'):
        for k in range(7):
            x, y = (-4.3 + 1.86 * k, y1 - 0.27) if k < 5 else (0.6 + 1.86 * (k - 5), y0 + 0.27)
            levels = shelf(x, y, 0, 1.8, 0.5, 2.4, 5)
            for j, z in enumerate(levels[:-1]):
                r = random.Random(k * 9 + j)
                u = -0.62
                while u < 0.7:
                    if r.random() < 0.55 and j:
                        thing('cardboard-box', x + u, y, z, r.uniform(-6, 6), r.uniform(0.85, 1.0))
                        u += 0.52
                    else:
                        cases(x + u, y, r.randint(1, 3), k * 31 + j * 7 + int(u * 10), 0, z)
                        u += 0.46
        for k in range(4):                                                 # drinks along the back of the fridges
            for j in range(2):
                cases(-4.9 + k * 0.46 + j * 2.0, y0 + 0.2, 5 + (k * 3 + j) % 4, k + 10 * j)
        with at(4.9, 10.75, 0, 6):                                         # a pallet just in
            for s in (-0.5, 0, 0.5):
                box((s, 0, 0.05), (0.1, 0.8, 0.1), 'wood:#b98a56', 0.004)
            for k in range(7):
                box((0, -0.34 + k * 0.113, 0.11), (1.2, 0.09, 0.02), 'wood:#c79a66', 0.003)
            for z in range(3):
                for i in range(2):
                    for j in range(2):
                        if z < 2 or i + j:
                            cases(-0.29 + 0.58 * i, -0.2 + 0.4 * j, 2, z * 4 + i * 2 + j + 60, 0, 0.122 + 0.28 * z)
            solid((0, 0, 0.5), (1.2, 0.8, 1.0))
        with at(11.6, y0 + 0.36, 0, 0):                                     # sink and mop
            box((0, 0, 0.6), (0.7, 0.5, 0.36), STEEL, 0.014)
            box((0, 0, 0.782), (0.58, 0.38, 0.004), 'smooth:#59626b:1', 0)
            for s in (-1, 1):
                for t in (-1, 1):
                    box((s * 0.31, t * 0.21, 0.22), (0.04, 0.04, 0.44), STEEL, 0.003)
            tube([(0, -0.24, 1.1), (0, -0.1, 1.12), (0, -0.02, 1.02)], 0.013, STEEL, 8)
            solid((0, 0, 0.4), (0.7, 0.5, 0.8))
        thing('mop-bucket', 12.2, 11.0, 0, 200)
        with at(10.35, y0 + 0.3, 0, 0):                                     # a sack truck against the wall
            for s in (-1, 1):
                tube([(s * 0.17, -0.02, 0.14), (s * 0.17, -0.2, 1.1), (s * 0.12, -0.24, 1.22)], 0.014, RED, 8)
                cyl((s * 0.22, -0.06, 0.12), 0.12, 0.05, RUBBER, 'x', 18)
            tube([(-0.12, -0.24, 1.22), (0.12, -0.24, 1.22)], 0.014, RED, 8)
            for k in range(4):
                tube([(-0.17, -0.06 - 0.045 * k, 0.34 + 0.22 * k), (0.17, -0.06 - 0.045 * k, 0.34 + 0.22 * k)], 0.010, RED, 6)
            box((0, 0.12, 0.02), (0.4, 0.26, 0.012), STEEL, 0.003)
            solid((0, 0, 0.6), (0.5, 0.4, 1.2))
        for k in range(3):                                                 # flattened boxes
            box((x1 - 0.08 - 0.025 * k, 12.6, 0.55), (0.018, 1.0 - 0.1 * k, 1.1 - 0.08 * k), 'card:#c9a070', 0.002, rot=(0, -4, 0))
        solid((x1 - 0.1, 12.6, 0.55), (0.2, 1.0, 1.1))
        nameplate('s_exit', 9, y1, '-y', 2.5, 0.6)
        framed('rota', 6.6, y0, 1.6, 0.8, '+y', PALE)
        extinguisher(10.4, y1, 0.75, '-y')
        switch(6.85, y0, '+y')


def everything():
    sheet('shop_signs')
    windows()
    doorways()
    for part in (shop, office, toilet, stock):
        part()
