"""The inside of the Pit Stop, the shop in both fuel stations, in the building's own metres (see places_trade.fuel), its floor at z = 0.

Shelves, coolers and packs come from the Quickmoon (shop.py) and its sheet, in the colours of the Pit Stop."""
from functools import partial

import shop
from shop import bakery, baskets, cases, coffee_machine, cups, freezer, fridge, gondola, gumballs, hot_dogs, magazines, price_strip, slush, stool
from roomparts import *

H = shop.H
IN = 0.08                            # half an inside wall
X0, Y0, X1, Y1 = -12.7, 9.3, 8.7, 21.7
BACK = 17.6                          # the wall between the shop and the rooms behind it
FAR = ('gondolas', 'fridges', 'till')
HIDDEN = ('office', 'toilet', 'stock')
COAL, AMBER, BRICK, SEA = '#262b31', '#f2b632', '#c8452f', '#1f8f93'
INK, YELLOW, RED, PALE = f'smooth:{COAL}:1', f'smooth:{AMBER}:1', f'smooth:{BRICK}:1', 'smooth:#e9e7df:1'
shop.INK, shop.YELLOW = INK, YELLOW
WALLS = [(1.05, 'tile:#e9e2d2'), (1.17, f'tile:{AMBER}'), (H, 'plaster:#f4ecd9')]
PLAIN = [(1.1, 'plaster:#a9b0b2'), (H, 'plaster:#f1eee4')]
ASH = 'wood:#c79a66'
f = 0.13                             # the shell counts its heights from below the floor
lights = partial(panels, H)
goods_sheet, own_sheet = partial(sheet, 'shop_signs'), partial(sheet, 'fuel_signs')


def windows():
    for a, b in ((-12.2, -4.4), (0.4, 8.2)):
        opening('y', Y0, a, b, 0.7 - f, 2.7 - f)
        with into('frames'):
            window_in('y', Y0, a, b, 0.7 - f, 2.7 - f, 1, blind=0, frame=INK)
    for a, b, z0, z1 in ((18.7, 20.5, 1.0, 2.6),):
        opening('x', X1, a, b, z0 - f, z1 - f)
        with into('frames'):
            window_in('x', X1, a, b, z0 - f, z1 - f, -1, blind=0.35, frame=PALE)


def doorways():
    leaf_glass('wing_glass', 1.0, mat=f'steel:{COAL}:1')
    leaf_wood('wing_wood', 0.95, glass=False, mat=ASH)
    leaf_steel('wing_steel', 0.8, colour='#8d98a0')
    doorway('front', 'y', Y0 - 0.15, -2, 2.0, 'wing_glass', 88, True, 0.3, f'steel:{COAL}:1', floor='terrazzo:#4a4f5a', prompt='Open / close the doors')
    doorway('restroom', 'y', BACK, -11.2, 0.95, 'wing_wood', 92, mat=ASH)
    doorway('stock', 'y', BACK, 2.0, 0.95, 'wing_wood', 92, mat=ASH)
    doorway('office', 'y', BACK, 6.6, 0.95, 'wing_wood', 92, mat=ASH)
    doorway('back', 'y', Y1 + 0.15, 0, 1.6, 'wing_steel', 88, True, 0.3, 'steel:#8d98a0:1', floor='concrete:#a8a49a', prompt='Open / close the doors')


# --- For the car ------------------------------------------------------------------------------------------------------------------

def jug(name, c, x, y, z, w=0.13, h=0.26, d=0.075, cap=AMBER):
    """A flat can of oil or a bottle of screen wash with a grip, its front on y."""
    box((x, y + d / 2, z + h * 0.42), (w, d, h * 0.84), f'gloss:{c}:1', 0.012)
    box((x + w * 0.2, y + d / 2, z + h * 0.88), (w * 0.5, d * 0.8, h * 0.12), f'gloss:{c}:1', 0.008)
    cyl((x - w * 0.26, y + d / 2, z + h * 0.92), 0.018, h * 0.16, f'gloss:{cap}:1', seg=10)
    pic(name, (x, y - 0.001, z + h * 0.42), w * 0.86, h * 0.66)


def row(paint, x0, x1, step, gap=0.06, seed=1):
    r = random.Random(seed)
    for k in range(int((x1 - x0) / step)):
        if r.random() > gap:
            paint(x0 + (k + 0.5) * step, r)


OILS, WASHES = ('#1d4a86', '#a81e22', COAL), ('#2f86e0', '#2fa36a')


def road_kit(x, y, turn, long=4.8):
    """The wall for the car: cans on four boards, and hooks with fish, leads and belts over them."""
    with at(x, y, 0, turn):
        with into('gondolas'):
            box((0, -0.02, 1.2), (long, 0.04, 2.4), 'smooth:#4a5058:1', 0.004)
            box((0, -0.25, 0.07), (long, 0.48, 0.14), INK, 0.004)
            for s in (-1, 0, 1):
                box((s * (long / 2 - 0.015), -0.25, 0.72), (0.03, 0.46, 1.3), INK, 0.004)
            for z in (0.14, 0.52, 0.9):
                box((0, -0.25, z - 0.012), (long, 0.46, 0.024), PALE, 0)
            solid((0, -0.25, 1.2), (long, 0.5, 2.4))
            for k in range(int(long / 0.1)):                                # holes of the board
                for j in range(9):
                    box((-long / 2 + 0.05 + 0.1 * k, -0.0405, 1.42 + 0.11 * j), (0.012, 0.002, 0.012), DARK, 0)
        goods_sheet()
        with into('goods'):
            for z in (0.14, 0.52, 0.9):
                price_strip(long - 0.06, -0.487, z - 0.004)
        own_sheet()
        with into('goods'):
            half = long / 2
            for s, a in ((0, -half + 0.05), (1, 0.05)):
                b = a + half - 0.1
                row(lambda u, r: jug(f'wash{s}', WASHES[s], u, -0.46, 0.14, 0.21, 0.33, 0.13), a, b, 0.235, 0.05, s)
                row(lambda u, r: jug(f'oil{(int(u * 1.5 + 9)) % 3}', OILS[int(u * 1.5 + 9) % 3], u, -0.46, 0.52, 0.17, 0.31, 0.1), a, b, 0.19, 0.06, 5 + s)
                row(lambda u, r: carton(f'kit{int(u * 1.7 + 9) % 4}', u, 0.9, 0.2, 0.17, 0.16, -0.46), a, b, 0.222, 0.08, 9 + s)
                row(lambda u, r: carton(f'kit{int(u * 1.7 + 9) % 4}', u, 1.073, 0.2, 0.17, 0.16, -0.45), a, b, 0.222, 0.3, 19 + s)
            for j, z in enumerate((2.2, 1.86, 1.52)):                            # fish on hooks
                row(lambda u, r: [pic(f'air{int(u * 2 + 9 + j) % 3}', (u, -0.09 - 0.03 * q, z), 0.12) for q in range(3)] and tube([(u, -0.04, z + 0.09), (u, -0.19, z + 0.095)], 0.004, STEEL, 5),
                    -half + 0.1, -half + 1.9, 0.18, 0.08, 30 + j)
            for k in range(4):                                              # leads and belts in loops
                u, r_ = 0.0 + 0.34 * k, (0.12, 0.13, 0.11, 0.13)[k]
                for q in range(3):
                    tube([(u + (r_ - 0.012 * q) * math.sin(t), -0.07 - 0.02 * q, 1.75 + (r_ + 0.04) * math.cos(t)) for t in np.linspace(0, math.tau, 19)], 0.009,
                         (RUBBER, f'gloss:{BRICK}:1', f'gloss:{AMBER}:1', RUBBER)[k], 6)
                tube([(u, -0.04, 1.75 + r_), (u, -0.16, 1.755 + r_)], 0.005, STEEL, 5)
            for k in range(5):                                              # wipers
                u = 1.4 + 0.11 * k
                box((u, -0.07, 1.78), (0.022, 0.02, 0.62 - 0.03 * k), RUBBER, 0.004)
                box((u, -0.09, 1.78), (0.03, 0.02, 0.16), INK, 0.004)
            for k in range(3):                                              # funnels
                lathe([(0.012, -0.12), (0.016, 0), (0.09, 0.1), (0.094, 0.1), (0.02, 0)], f'gloss:{(BRICK, AMBER, SEA)[k]}:1', 14, (2.1, -0.15, 1.52 + 0.19 * k))


def jerrycan(x, y, c=BRICK, turn=0, z=0.0):
    with at(x, y, z, turn):
        box((0, 0, 0.19), (0.32, 0.16, 0.38), f'gloss:{c}:1', 0.025)
        for s in (-1, 1):
            for t in (-1, 1):
                box((0, t * 0.0815, 0.19), (0.34, 0.006, 0.03), f'gloss:{c}:1', 0.002, rot=(0, s * 45, 0))
        tube([(-0.1, 0, 0.37), (-0.1, 0, 0.44), (0.05, 0, 0.44), (0.05, 0, 0.37)], 0.013, f'gloss:{c}:1', 8)
        cyl((0.12, 0, 0.4), 0.026, 0.06, INK, seg=12)


# --- Things to look at --------------------------------------------------------------------------------------------------------------

def old_pump(x, y, turn=0):
    """A pump from 1954, done up, with its globe lit."""
    red, white = f'gloss:{BRICK}:1', 'gloss:#f4efe2:1'
    with at(x, y, 0, turn):
        box((0, 0, 0.05), (0.62, 0.5, 0.1), INK, 0.012)
        box((0, 0, 0.62), (0.52, 0.4, 1.04), red, 0.05)
        box((0, 0, 1.38), (0.48, 0.37, 0.5), white, 0.05)
        lathe([(0.24, 0), (0.2, 0.05), (0.1, 0.08), (0.08, 0.12)], red, 24, (0, 0, 1.62))
        lathe([(0.08, 0), (0.17, 0.06), (0.2, 0.18), (0.17, 0.3), (0.06, 0.36), (0, 0.365)], 'glow:#ffe9b0', 24, (0, 0, 1.73))
        for t in (0, 180):
            with at(0, 0, 0, t):
                cyl((0, -0.19, 1.4), 0.165, 0.02, STEEL, 'y', 30)
                cyl((0, -0.202, 1.4), 0.15, 0.006, 'smooth:#fdfaf0:1', 'y', 30, 0)
                for k in range(12):
                    a = math.tau * k / 12
                    box((0.125 * math.sin(a), -0.2065, 1.4 + 0.125 * math.cos(a)), (0.008, 0.003, 0.03), DARK, 0, rot=(0, math.degrees(a), 0))
                box((0.03, -0.209, 1.44), (0.01, 0.003, 0.12), red, 0, rot=(0, 40, 0))
                for z in (0.25, 0.32, 0.39):
                    box((0, -0.2, z), (0.44, 0.012, 0.022), STEEL, 0.004)
                pic('logo', (0, -0.2035, 0.85), 0.4)
        box((0.275, 0, 1.0), (0.05, 0.1, 0.16), STEEL, 0.01)
        tube([(0.27, 0.06, 0.55), (0.36, 0.05, 0.3), (0.4, 0.02, 0.3), (0.4, 0, 0.75), (0.34, 0, 1.12)], 0.018, RUBBER, 8)
        tube([(0.34, 0, 1.1), (0.33, 0, 1.2), (0.33, -0.08, 1.24), (0.33, -0.18, 1.18)], 0.016, BRASS, 8)
        solid((0, 0, 1.0), (0.66, 0.52, 2.0))


def crab(x, y, z, turn, c, s=1.0):
    """A soft crab."""
    m = f'cloth:{c}'
    with at(x, y, z, turn):
        lathe([(0, 0), (0.07 * s, 0.01 * s), (0.09 * s, 0.045 * s), (0.06 * s, 0.08 * s), (0, 0.09 * s)], m, 10)
        for q in (-1, 1):
            tube([(q * 0.07 * s, -0.03 * s, 0.04 * s), (q * 0.12 * s, -0.07 * s, 0.06 * s)], 0.014 * s, m, 6)
            lathe([(0, -0.035 * s), (0.034 * s, 0), (0, 0.04 * s)], m, 8, (q * 0.125 * s, -0.09 * s, 0.07 * s))
            lathe([(0, -0.014 * s), (0.014 * s, 0), (0, 0.014 * s)], 'gloss:#ffffff:1', 8, (q * 0.03 * s, -0.05 * s, 0.1 * s))
            lathe([(0, -0.007 * s), (0.007 * s, 0), (0, 0.007 * s)], DARK, 6, (q * 0.03 * s, -0.062 * s, 0.102 * s))


def claw(x, y, turn=0):
    """A machine full of crabs, and a claw that never quite holds."""
    pink = 'gloss:#d85a8a:1'
    r = random.Random(8)
    with at(x, y, 0, turn):
        box((0, 0, 0.42), (0.84, 0.8, 0.84), pink, 0.02)
        box((0, 0, 2.0), (0.84, 0.8, 0.24), pink, 0.02)
        for s in (-1, 1):
            for t in (-1, 1):
                box((s * 0.4, t * 0.38, 1.36), (0.04, 0.04, 1.06), STEEL, 0.006)
            box((s * 0.405, 0, 1.36), (0.008, 0.72, 1.04), 'glass:#dcecf2:.1', 0)
        box((0, -0.385, 1.36), (0.76, 0.008, 1.04), 'glass:#dcecf2:.1', 0)
        box((0, 0.385, 1.36), (0.78, 0.01, 1.04), 'smooth:#7de0d8:1', 0)
        pic('claw', (0, -0.402, 2.0), 0.7, glow=1)
        box((0, -0.45, 0.8), (0.5, 0.14, 0.05), INK, 0.01)
        tube([(-0.12, -0.45, 0.82), (-0.12, -0.45, 0.92)], 0.008, STEEL, 6)
        lathe([(0, -0.024), (0.024, 0), (0, 0.024)], f'gloss:{BRICK}:1', 12, (-0.12, -0.45, 0.93))
        cyl((0.1, -0.45, 0.835), 0.03, 0.02, 'glow:#ffd83d', seg=16)
        box((-0.2, -0.402, 0.32), (0.3, 0.01, 0.26), DARK, 0.004)
        for k in range(26):
            crab(r.uniform(-0.3, 0.3), r.uniform(-0.28, 0.3), 0.85 + 0.07 * (k // 13) + r.uniform(0, 0.03), r.uniform(-60, 60), (BRICK, '#e8a04a', '#4fb3a9', '#e58a9a', '#8a6bb0')[k % 5], 1.05)
        box((0.05, 0.05, 1.84), (0.7, 0.03, 0.03), STEEL, 0.004)
        tube([(0.05, 0.05, 1.84), (0.05, 0.05, 1.5)], 0.006, STEEL, 5)
        cyl((0.05, 0.05, 1.47), 0.04, 0.08, STEEL, seg=12)
        for k in range(3):
            a = math.tau * k / 3
            tube([(0.05 + q * math.cos(a), 0.05 + q * math.sin(a), 1.45 - z) for q, z in ((0.03, 0), (0.11, 0.06), (0.1, 0.14), (0.04, 0.18))], 0.008, STEEL, 6)
        crab(0.05, 0.05, 1.23, 20, BRICK, 1.0)
        light((0, 0, 1.86), 16, (0.6, 0.5), '#fff2ec')
        solid((0, 0, 1.06), (0.84, 0.82, 2.12))


def rounds(x, y, seats=2, turn=0):
    """A little round table with stools."""
    with at(x, y, 0, turn):
        lathe([(0, 0), (0.24, 0), (0.24, 0.02), (0.04, 0.05), (0.035, 0.98), (0.09, 1.01), (0, 1.01)], IRON, 20)
        lathe([(0, 1.01), (0.33, 1.01), (0.345, 1.03), (0.33, 1.05), (0, 1.05)], ASH, 28)
        solid((0, 0, 0.52), (0.5, 0.5, 1.04))
        for k in range(seats):
            a = math.tau * k / seats
            stool(0.62 * math.cos(a), 0.62 * math.sin(a), (AMBER, BRICK)[k % 2])


# --- Rooms --------------------------------------------------------------------------------------------------------------------------

def hall():
    y1 = BACK - IN
    room('shop', X0, Y0, X1, y1, H, 'terrazzo:#ddd6c8', WALLS, rail=None, skirting='wood:#3b3a38')
    lights('shop', (-11, -8.1, -5.2, -2, 1.2, 4.0, 6.9), (10.7, 13.4, 16.0), 90, 60,
           ((-11, 11.4), (-8.1, 15.2), (-5.2, 11.4), (-2, 14.6), (1.2, 11.4), (4.0, 15.6), (6.9, 11.8)))
    with into('floor_shell'):
        slab(-3.2, -0.8, Y0, 10.9, 0.006, 'carpet:#4a4f5a', step=0.6, col=False)
        for i in range(27):                                                 # a chequered line along the till
            for j in range(2):
                a, b = 3.42 + 0.2 * j, 9.5 + 0.2 * i
                slab(a, a + 0.2, b, b + 0.2, 0.004, f'terrazzo:{(COAL, "#f4efe2")[(i + j) % 2]}', step=0.8, col=False)
    goods_sheet()
    gondola(-8.3, 13.4, 3.6, (('bag', 'pack', 'bag', 'bar'), ('home', 'home', 'pack', 'tin')), ('can', 4, 5))
    gondola(-5.3, 13.4, 3.6, (('pack', 'bag', 'bag', 'bar'), ('tin', 'pack', 'pack', 'tin')), ('pack', 1, 4))
    gondola(1.0, 13.4, 3.6, (('bag', 'bag', 'bar', 'bar'), ('bag', 'pack', 'bag', 'bar')), ('bag', 1, 3))
    fridge(-4.5, y1, 11)
    freezer(1.9, Y0 + 0.56, 2.1, 0)
    magazines(-6.0, Y0 + 0.28, 2.8, 180)
    with into('till_things'):
        baskets(-3.9, Y0 + 0.35)
        for x, c in ((3.2, BRICK), (3.6, AMBER)):
            gumballs(x, Y0 + 0.3, c)
    own_sheet()
    with into('fridges'):
        for u in (-7.65, -1.35):
            pic('s_drinks', (u, y1 - 0.776, 2.62), 1.9, glow=1)
        pic('mural', (-4.5, y1 - 0.776, 2.62), 3.75, 0.98)
    road_kit(X0, 14.7, 90)
    with into('till'):
        nameplate('s_road', X0, 14.7, '+x', 2.72, 1.9)
        for name, u in (('s_snacks', -6.8), ('s_pantry', -0.3)):
            shop.hanging(name, u, 12.4, 1.3)
    with into('till_things'):
        for k in range(3):
            jerrycan(-8.66 + 0.36 * k, 15.36, (BRICK, '#3f6f4a', BRICK)[k], 8 * k - 6)
        solid((-8.3, 15.36, 0.2), (1.1, 0.2, 0.4))
        lathe([(0, 0), (0.16, 0), (0.16, 0.015), (0.02, 0.03), (0.02, 1.3)], IRON, 14, (-9.75, Y0 + 0.5, 0))        # a turning rack of maps
        for k in range(4):
            with at(-9.75, Y0 + 0.5, 0, 90 * k + 20):
                for z in (0.55, 0.9, 1.25):
                    box((0, -0.13, z - 0.14), (0.24, 0.05, 0.015), IRON, 0.002)
                    pic('map', (0, -0.135, z), 0.15)
        solid((-9.75, Y0 + 0.5, 0.65), (0.4, 0.4, 1.3))
    cafe()
    till()
    with into('till_things'):
        old_pump(3.55, y1 - 0.4)
        claw(0.7, y1 - 0.45)
        nameplate('s_staff', 2.0, y1, '-y', 2.5, 0.7)
        nameplate('s_wc', -11.2, y1, '-y', 2.5, 0.7)
        framed('p_pumps', 4.75, y1, 1.65, 0.7, '-y', INK)
        framed('p_wash', -10.2, y1, 1.65, 0.62, '-y', INK)
        extinguisher(5.6, y1, 0.75, '-y')
        thing('wall-clock', 2.0, y1 - 0.02, 2.9, 0, 1.0)
        thing('wet-floor-sign', -9.9, 16.7, 0, 30)
        bin_(-0.35, Y0 + 0.35, 0.19, 0.6)
        for x, y, face, t in ((X0 + 0.02, 12.2, '+x', -35), (X1 - 0.02, 16.6, '-x', 35), (0.1, Y0 + 0.02, '+y', 0)):
            camera(x, y, 2.85, face, t)


def cafe():
    """Coffee and something warm along the west wall, and a place to stand with it."""
    with into('till'):
        own_sheet()
        nameplate('s_coffee', X0, 10.75, '+x', 2.5, 1.9)
    with into('till_things'):
        framed('menu', X0, 10.75, 1.82, 1.05, '+x', INK)
        goods_sheet()
        counter(X0 + 0.31, 10.7, 90, 2.5, 0.62, COAL, None, top=ASH)
        z = 0.895
        coffee_machine(X0 + 0.3, 9.75, z, 90)
        bakery(X0 + 0.32, 10.65, z, 90)
        hot_dogs(X0 + 0.32, 11.5, z, 90)
        for k in range(3):
            cups(X0 + 0.2 + 0.13 * (k % 2), 10.08 + 0.11 * (k // 2), z, 7 - k, (COAL, '#f3efe6')[k % 2])
        rounds(-10.75, 10.3, 2, 60)
        cups(-10.68, 10.36, 1.05, 1)
        with at(-10.86, 10.2, 1.051, 25):
            pic('daily', (0, 0, 0.002), 0.26, face='up')
        own_sheet()


def till():
    """The counter with a view of the pumps, and everything small behind it."""
    y0, y1, c = Y0 + 0.02, 14.9, 4.4
    m, n = (y0 + y1) / 2, y1 - y0
    with into('till'):
        box((c, m, 0.48), (0.62, n, 0.94), INK, 0.004)
        box((c, m, 0.05), (0.56, n - 0.05, 0.1), DARK, 0)
        box((c, m, 0.985), (0.74, n + 0.02, 0.04), 'terrazzo:#efe8d8', 0.008)
        box((c - 0.318, m, 0.88), (0.02, n, 0.05), YELLOW, 0.004)
        solid((c, m, 0.5), (0.7, n, 1.0))
        with at(c - 0.312, m, 0.47, -90):
            for i in range(26):                                             # the chequered band
                for j in range(2):
                    box((-n / 2 + (i + 0.5) * n / 26, 0, -0.05 + 0.1 * j), (n / 26, 0.012, 0.1), 'gloss:#f4efe2:1' if (i + j) % 2 else 'gloss:#1a1d21:1', 0)
        shop.hanging('s_pay', c, 12.2, 1.9, '-x', 2.5)
        with at(X1, 12.0, 2.62, -90):
            box((0, -0.02, 0), (1.98, 0.04, 0.58), INK, 0.006)
            pic('logo', (0, -0.0415, 0), 1.94, glow=1)
    with into('till_things'):
        z = 1.006
        goods_sheet()
        for y in (11.2, 13.2):
            register(c + 0.02, y, z, 90)
        for k in range(3):                                                  # sweets by the tills
            with at(c - 0.24, 11.95 + 0.29 * k, z, -90):
                box((0, 0.12, 0.02), (0.27, 0.26, 0.04), PALE, 0.004)
                box((0, 0.24, 0.16), (0.27, 0.012, 0.3), PALE, 0.003)
                for j in range(3):
                    for i in range(2):
                        carton(f'bar{(k * 3 + j + 1) % 8}', -0.065 + 0.13 * i, 0.045 + 0.085 * j, 0.12, 0.045, 0.1, 0.07 * j)
        slush(c + 0.05, 14.45, z, -90)
        counter(X1 - 0.31, 12.0, -90, 5.0, 0.6, COAL, None, top='terrazzo:#efe8d8')
        with at(X1 - 0.02, 12.0, 0, -90):
            for k, zz in enumerate((1.2, 1.5, 1.8)):
                box((0, -0.14, zz), (4.6, 0.28, 0.022), PALE, 0)
                price_strip(4.6, -0.285, zz)
                with at(0, -0.27, 0):
                    shop.goods(('tin', 'pack', 'home')[k], 4.5, zz + 0.012, 0.27, None)
            for s in (-1, 0, 1):
                box((s * 2.29, -0.14, 1.62), (0.024, 0.28, 0.9), PALE, 0)
        with at(X1 - 0.4, 13.9, 0.896, -90):
            screen('cctv', 0, 0.05, 0, 0.44, tilt=-4)
        thing('telephone', X1 - 0.4, 10.2, 0.896, -80)
        own_sheet()
        with at(c + 0.1, 12.2, z, 90):                                      # what the pumps are doing
            screen('pumps', 0, 0, 0, 0.46, tilt=-10)
        with at(X1 - 0.35, 12.6, 0.896, -90):                               # the box of lost things
            box((0, 0, 0.12), (0.44, 0.3, 0.24), 'card:#c9a070', 0.004)
            pic('found', (0, -0.152, 0.12), 0.38)
            for k in range(5):
                cyl((-0.14 + 0.07 * k, 0.02 * (k % 2), 0.25), 0.032, 0.03, (INK, RED, STEEL)[k % 3], seg=14)
        with at(X1, 15.6, 1.55, -90):                                       # the key hangs on a hubcap
            rim((0, -0.04, 0), 0.2, 1, '-y', tyre=False)
            pic('restkey', (0, -0.03, 0.3), 0.28)
            tube([(0.05, -0.06, -0.19), (0.06, -0.07, -0.3)], 0.006, BRASS, 6)
            box((0.06, -0.07, -0.33), (0.03, 0.006, 0.07), BRASS, 0.002)
        framed('p_tyre', X1, 16.5, 1.65, 0.66, '-x', INK)
        box((5.35, 12.2, 0.008), (0.9, 4.4, 0.016), RUBBER, 0.004)
        thing('office-chair', 5.6, 14.3, 0, -70)
        nameplate('s_staff', 6.6, BACK - IN, '-y', 2.5, 0.7)


def restroom():
    x0, y0, x1 = X0, BACK + IN, -9.2 - IN
    room('toilet', x0, y0, x1, Y1, H, 'tile:#5f6d73', [(1.8, 'tile:#e9e2d2'), (1.92, f'tile:{AMBER}'), (H, 'plaster:#f4ecd9')], rail=None, skirting=None)
    lights('toilet', (-11,), (18.8, 20.6), 0, 44, ((-11, 19.7),))
    with into('toilet_things'):
        thing('toilet', -11.9, Y1 - 0.42, 0, 0)
        box((-11.15, 21.0, 1.0), (0.04, 1.4, 1.9), INK, 0.006, col=True)
        cyl((-12.55, 20.9, 0.75), 0.055, 0.1, 'paper:#ffffff', 'x', 12)
        with at(x1, 19.4, 0, 270):
            box((0, -0.24, 0.8), (1.3, 0.46, 0.06), 'terrazzo:#efe8d8', 0.01)
            lathe([(0.17, 0.0), (0.15, -0.02), (0.05, -0.06), (0, -0.06)][::-1], 'gloss:#ffffff:1', 20, (0, -0.24, 0.8335))
            lathe([(0.17, 0), (0.185, 0.014), (0.19, 0)], 'gloss:#ffffff:1', 20, (0, -0.24, 0.8305))
            tube([(0, -0.05, 0.83), (0, -0.05, 1.0), (0, -0.13, 1.03), (0, -0.18, 0.99)], 0.012, STEEL, 8)
            box((0, -0.01, 1.55), (1.0, 0.02, 0.9), 'gloss:#93a9b0:1', 0.005)
            box((0, -0.02, 2.05), (0.9, 0.05, 0.05), 'glow:#fff2d8', 0.01)
            solid((0, -0.24, 0.68), (1.3, 0.46, 0.3))
            box((0.85, -0.07, 1.25), (0.24, 0.14, 0.34), PALE, 0.012)
        framed('p_wash', x0, 19.4, 1.6, 0.62, '+x', INK)
        goods_sheet()
        framed('wash', x1, 20.6, 1.6, 0.4, '-x', PALE)
        own_sheet()
        bin_(-9.6, 20.4)
        nameplate('s_exit', -11.2, y0, '+y', 2.45, 0.4)


def stock():
    x0, y0, x1 = -9.2 + IN, BACK + IN, 4.0 - IN
    room('stock', x0, y0, x1, Y1, H, 'concrete:#aaa69c', [(1.2, 'block:#8f9aa0'), (H, 'block:#e9e6dc')], ceiling='concrete:#d8d5cc', rail=None, skirting=None)
    with into('stock_lights'):
        for k, x in enumerate((-7.4, -4.2, -1.0, 2.2)):
            tube_lamp(x, 19.6, H - 0.4, H, 0, 1.5, 62, f'stock_{k}' if k in (0, 2) else None)
    goods_sheet()
    with into('stock_things'):
        for k in range(4):
            x, y = -8.1 + 1.86 * k, Y1 - 0.27
            for j, z in enumerate(shelf(x, y, 0, 1.8, 0.5, 2.4, 5)[:-1]):
                r = random.Random(k * 9 + j)
                for q in range(3):
                    if r.random() < 0.5 and j:
                        thing('cardboard-box', x - 0.58 + 0.56 * q, y, z, r.uniform(-6, 6), r.uniform(0.85, 1.0))
                    else:
                        cases(x - 0.58 + 0.56 * q, y, r.randint(1, 3), k * 31 + j * 7 + q, 0, z)
        for k in range(9):                                                  # drinks along the back of the coolers
            cases(-8.8 + k * 0.46, y0 + 0.2, 5 + (k * 3) % 4, k)
        for s, c in ((0, BRICK), (1, '#2458a0'), (2, '#3f6f4a')):           # drums of oil
            lathe([(0, 0), (0.285, 0), (0.295, 0.02), (0.285, 0.04), (0.285, 0.28), (0.298, 0.3), (0.285, 0.32), (0.285, 0.57), (0.298, 0.59), (0.285, 0.61), (0.285, 0.85), (0.295, 0.87), (0.28, 0.88), (0.27, 0.86), (0, 0.86)],
                  f'gloss:{c}:1', 24, (-4.0 + 0.62 * s, y0 + 0.34, 0))
        solid((-3.38, y0 + 0.34, 0.44), (1.84, 0.6, 0.88))
        for k in range(4):
            jerrycan(-2.0 + 0.36 * k, y0 + 0.16, (BRICK, '#3f6f4a')[k % 2], 0)
        solid((-1.46, y0 + 0.16, 0.2), (1.44, 0.2, 0.4))
        with at(x1, 19.4, 0, 270):                                          # sink
            box((0, -0.27, 0.6), (0.7, 0.5, 0.36), STEEL, 0.014)
            box((0, -0.27, 0.782), (0.58, 0.38, 0.004), 'smooth:#59626b:1', 0)
            for s in (-1, 1):
                for t in (-1, 1):
                    box((s * 0.31, -0.27 + t * 0.21, 0.22), (0.04, 0.04, 0.44), STEEL, 0.003)
            tube([(0, -0.01, 1.1), (0, -0.16, 1.12), (0, -0.24, 1.02)], 0.013, STEEL, 8)
            solid((0, -0.27, 0.4), (0.7, 0.5, 0.8))
        thing('mop-bucket', 3.5, 20.4, 0, 100)
        framed('rota', 0.6, y0, 1.6, 0.8, '+y', PALE)
        extinguisher(1.3, Y1, 0.75, '-y')
        switch(1.25, y0, '+y')
        tyre_pile(2.6, 21.2, 4)
        own_sheet()
        nameplate('s_exit', 0, Y1, '-y', 2.5, 0.6)


def office():
    x0, y0, x1 = 4.0 + IN, BACK + IN, X1
    room('office', x0, y0, x1, Y1, H, 'carpet:#66727c', PLAIN, rail=ASH)
    lights('office', (5.3, 7.4), (19.6,), 90, 56, ((6.4, 19.6),))
    goods_sheet()
    with into('office_things'):
        workdesk(5.6, 20.9, 0, 14, 'cctv', wide=1.8, top=ASH, second='records')
        board(5.6, Y1, 1.75, 1.6, 0.9, '-y')
        pinned(['note0', 'note1', 'note2', 'rota'], 5.6, Y1, 1.75, 1.5, 0.8, '-y', 0.24, 3)
        with at(8.35, 21.3):                                                # the safe
            box((0, 0, 0.42), (0.6, 0.56, 0.84), 'steel:#4a525a:1', 0.014, col=True)
            box((0, -0.285, 0.44), (0.5, 0.02, 0.7), 'steel:#59626b:1', 0.008)
            cyl((-0.08, -0.31, 0.5), 0.055, 0.03, STEEL, 'y', 20)
            box((0.12, -0.31, 0.5), (0.16, 0.02, 0.025), STEEL, 0.004)
        thing('filing-cabinet', 7.55, 21.35, 0, 0)
        lockers(x0 + 0.26, 18.9, 4, 90, 0.38, 1.9, 0.48, '#8d98a0')
        thing('waiting-chair-blue', 8.25, 18.3, 0, -90)
        own_sheet()
        framed('p_pumps', X1, 21.0, 1.75, 0.5, '-x', INK)
        nameplate('s_exit', 6.6, y0, '+y', 2.45, 0.4)
        bin_(4.45, 20.2)


def everything():
    windows()
    doorways()
    own_sheet()
    for part in (hall, restroom, stock, office):
        part()
