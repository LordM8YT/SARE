"""Shops, workshops, the garage, fuel stations, and what stands on the square."""
from places_kit import *
from works import coast_mural, lighten, painted, streaks_on

TURNS = {'clothes': 0}          # its street is at the back of the lot in the plan


def green_edge(s, x0, x1, v, seed=0, tree='fan_palm', plants=('agave', 'flowers_red', 'scrub_green', 'agave', 'scrub_olive')):
    """A kerbed strip of planting along a forecourt, with a tree at its end."""
    s.yard.box('pl_concrete', ((x0 + x1) / 2, v, -0.4), (x1 - x0, 1.5, 0.4 + YARD + 0.24), colour='#d8d2c4')
    s.yard.box('pl_concrete', ((x0 + x1) / 2, v, YARD), (x1 - x0 - 0.3, 1.2, 0.262), colour='#8a7152', role=NOCOL, faces='t')
    for k, u in enumerate(np.arange(x0 + 0.9, x1 - 0.5, 1.7)):
        s.world.prop(plants[(k + seed) % len(plants)], *s.at(u, v + 0.15 * (-1) ** k, YARD + 0.24), (k * 73 + seed * 31) % 360, 0.75 + 0.1 * (k % 3))
    if tree:
        s.world.prop(tree, *s.at(x0 + 1.2 if seed % 2 else x1 - 1.2, v, YARD + 0.2), seed * 50, 0.85)


def wear(s, *lines, alpha=0.42):
    """Where wheels have been going for years: dark tracks over a forecourt."""
    for line in lines:
        streaks_on(s.yard, line, YARD + 0.028, '#3a3733', alpha, 1.75, 0.95, 6.0, lambda x, y: np.zeros(len(x)))


def garage(world):
    s = Site(world, 'garage', 'Harborlight Parking')
    m, i = s.shell, s.inside
    X, Y0, Y1, UP, SLAB = 44.0, -40.0, 40.0, 3.3, 0.28
    grey, blue = '#c3bfb6', '#1b4f8f'
    s.pave(box(-52, -46, 52, 46), '#b0aea9')
    s.approach(-9, 9)
    hole = box(-4.2, -16, 4.2, 14)                  # one ramp above the other
    stair = box(X - 7.2, Y1 - 10, X, Y1)
    plate = box(-X, Y0, X, Y1)
    for k in range(4):
        z = YARD + 0.03 + k * UP
        if k:
            cut = plate.difference(unary(hole, stair))
            m.poly('pl_concrete', cut, z, '#c6c4bd', cell=8)
            m.poly('pl_concrete', cut, z - SLAB, rgb('#c6c4bd') * 0.42, cell=16)     # dark underside
            for ring_ in (plate, hole, stair):
                m.prism('pl_concrete', ring(ring_, 0.02, 0.02), z - SLAB, z, None, '#a8a59d')
            for x in range(-40, 41, 8):
                if abs(x) > 4.5 and not (x > 36):
                    m.box('pl_concrete', (x, 0, z - SLAB - 0.3), (0.4, 79, 0.3), colour=rgb('#c6c4bd') * 0.5, role=NOCOL, faces='ewb')
        else:
            s.yard.poly('pl_concrete', plate, z, '#b6b4ae', cell=8)
        if k < 3:                                   # ramp up to the next deck
            ramp(m, 'pl_concrete', -4.2, 4.2, -16, 14, z, z + UP, '#a19e96')
            if k:
                ramp(m, 'pl_concrete', -4.2, 4.2, -16, 14, z - 0.25, z + UP - 0.25, rgb('#a19e96') * 0.45, NOCOL)
            for e in (-4.3, 4.3):                   # its side walls grow with the slope
                f, lo, hi = e * 1.04, z + 0.95, z + UP + 0.95
                for x, tone in ((e, '#c7c3b9'), (f, '#b5b1a8')):
                    m.quad('pl_concrete', (x, -16, z), (x, 14, z), (x, 14, hi), (x, -16, lo), colour=tone)
                m.quad('plain', (e, -16, lo), (f, -16, lo), (f, 14, hi), (e, 14, hi), colour='#e2b52c')
        if k == 3:                                  # low walls round the open ramp on the roof
            for x in (-4.4, 4.4):
                m.box('pl_concrete', (x, -1, z), (0.2, 30, 1.0), colour=grey, grade=(0.7, 1))
            m.box('pl_concrete', (0, -16.1, z), (9, 0.2, 1.0), colour=grey, grade=(0.7, 1))
        else:
            if k:
                m.box('pl_concrete', (0, -16.0 - 0.1, z - 0.02), (8.4, 0.1, 0.02), colour='#e2b52c', role=NOCOL)
        # painted bays: along the edges and in the middle islands
        for x0, count in ((-42, 13), (9.0, 9)):
            stalls(i, x0, 34.6, count, wide=2.75, deep=5.2, z=z)
        for x0, count in ((-42, 11), (13, 10)) if not k else ((-42, 30),):
            stalls(i, x0 + count * 2.75, -34.6, count, 180, 2.75, 5.2, z)
        for x in (-24, 24):
            for v, turn in ((-19.5, 0), (-8.9, 180), (12.5, 0), (23.1, 180)):
                n = 9
                stalls(i, x - n * 1.375 if turn == 0 else x + n * 1.375, v, n, turn, 2.75, 5.2, z)
        for x, v, t in ((-9, -26, 90), (9, -26, 90), (-9, 27, 90), (12, 27, 90), (-39.5, 4, 180), (39.5, 4, 0), (0, -20.5, 0)):
            arrow(i, x, v, t, z)
    top = YARD + 0.03 + 3 * UP
    for x in range(-40, 41, 8):                     # columns with yellow feet
        for v in (-38.6, -14.2, 6.9 + 10.9, 38.6):
            if abs(x) > 4.5 or abs(v) > 30:
                if x == 0 and v < 0 or (x > 36 and v > 30):
                    continue
                m.box('pl_concrete', (x, v, -0.5), (0.55, 0.55, top + 0.45), colour='#c9c5bb', faces='nsew')
                for k in range(3):
                    m.box('plain', (x, v, YARD + 0.03 + k * UP), (0.6, 0.6, 1.0), colour='#e2b52c', role=NOCOL, faces='nsew', grade=(0.6, 1))
    # each deck has its colour: a band and a number on the columns by the ramp, tubes of light under the slabs
    for k, tone in enumerate(('#d95f4a', '#3f8fa8', '#f2c14e')):
        z = YARD + 0.03 + k * UP
        for x in (-8, 8):
            for v in (-14.2, 17.8):
                m.box('plain', (x, v, z + 1.5), (0.6, 0.6, 0.9), colour=tone, role=NOCOL, faces='nsew')
                for turn, d in ((0, -0.32), (180, 0.32)):
                    poster(m, '123'[k], x, v + d, z + 1.95, 0.62, turn, SIGNS)
        for x in range(-36, 37, 12):
            for v in (-28, -14, 1, 16, 30):
                if abs(x) > 8 and not (x > 30 and v > 24):
                    m.box('plain', (x, v, z + UP - SLAB - 0.12), (1.7, 0.22, 0.08), colour='#fffff0', role=NOCOL, faces='nsewb')
        for v in (-24.0, 9.6):                      # a fire main along the ceiling
            m.tube('plain', [(-X + 0.4, v, z + UP - SLAB - 0.42), (X - 8, v, z + UP - SLAB - 0.42)], 0.07, 5, '#a8342a')
    # parapets; the front has the way in
    for k in range(4):
        z = YARD + 0.03 + k * UP
        for a, b, gap in (((-X, Y0), (X, Y0), k == 0), ((X, Y0), (X, Y1), False), ((X, Y1), (-X, Y1), False), ((-X, Y1), (-X, Y0), False)):
            line = Line(a, b)
            for s0, s1 in ((0, X - 8.2), (X + 8.2, line.length)) if gap else ((0, line.length),):
                m.box('pl_stucco', line.at((s0 + s1) / 2, 0.02, z - SLAB if k else -0.6), (s1 - s0, 0.22, 1.05 + (SLAB if k else 0.6)), line.turn, '#f1eee4', grade=(0.8, 1))
                m.box('plain', line.at((s0 + s1) / 2, 0.02, z + 1.05), (s1 - s0 + 0.1, 0.32, 0.08), line.turn, blue, NOCOL)
    # slanted fins, thicker towards one corner: the garage's face
    r = np.random.default_rng(12)
    shade = ('#f2c14e', '#e8894a', '#d95f4a', '#3f8fa8', '#2b6f94', '#1b4f8f')
    for a, b in (((-X, Y0 - 0.35), (X, Y0 - 0.35)), ((X + 0.35, Y0), (X + 0.35, Y1)), ((-X - 0.35, Y1), (-X - 0.35, Y0))):
        line = Line(a, b)
        for q in np.arange(1.0, line.length - 0.5, 1.6):
            at = line.at(q, 0, 0)
            way_in = abs(at[0]) < 9.4 and at[1] < -39
            low = 5.0 if way_in else 3.2
            if r.random() < 0.8:
                colour = shade[min(5, int(q / line.length * 6 + r.uniform(-0.6, 0.6)) % 6)]
                m.box('plain', (at[0], at[1], low), (0.09, 0.55, top + 0.9 + r.uniform(0, 1.3) - low), line.turn + 24, colour, NOCOL, faces='nsew', grade=(0.8, 1))
    # way in: portal, booth, barriers, pay machines
    m.box('pl_stucco', (0, Y0 - 0.5, 3.1), (18, 1.5, 2.6), colour=blue)
    sign(m, 'garage', 0, Y0 - 1.35, 4.65, 16, back=blue)
    for x, name in ((-6.2, 'enter'), (6.2, 'exit')):
        sign(m, name, x, Y0 - 1.3, 3.4, 2.4)
    sign(m, 'clearance', 0, Y0 - 1.3, 3.4, 2.6, back='#1c1c1e')
    s.yard.box('pl_stucco', (0, -38.2, 0), (1.9, 3.4, 2.5), colour='#f1eee4', grade=(0.7, 1))
    for x in (-0.97, 0.97):
        s.yard.wall('plain', (x, -39.4), (x, -37.2), 1.1, 2.1, colour='#2c3f4c', role=NOCOL)
    s.yard.box('plain', (0, -38.2, 2.5), (2.3, 3.8, 0.15), colour=blue, role=NOCOL)
    s.yard.box('pl_concrete', (0, -38.2, 0), (2.5, 6.0, YARD + 0.16), colour='#e2b52c')
    for x in (-1.25, 1.25):
        s.yard.box('plain', (x, -40.6, 0.1), (0.3, 0.3, 1.0), colour='#d95f4a', role=NOCOL)
        d = math.copysign(1, x)
        s.yard.tube('plain', [(x, -40.6, 1.0), (x + d * 1.4, -40.6, 3.1)], 0.05, 4, '#f4f1e6')
    # lift and stair tower with a big P
    tx, ty = X - 3.6, Y1 - 5
    for k in range(3):                              # straight flights, one over the other
        z = YARD + 0.03 + k * UP
        n = 22
        for j in range(n):
            m.box('pl_concrete', (tx - 1.5, ty - 2.9 + j * 0.30, z + j * UP / n), (2.6, 0.30, UP / n), colour='#c9c5bb', faces='stnb', grade=(0.7, 0.95))
        for x in (tx - 2.85, tx - 0.15):
            m.quad('plain', (x, ty - 3, z + 1.0), (x, ty + 3.6, z + UP + 1.0), (x, ty + 3.6, z + UP + 1.06), (x, ty - 3, z + 1.06), colour=DARK, role=NOCOL)
        zz = z + UP                                 # landings beside and in front of the flight
        for q in (box(tx - 0.2, Y1 - 10, X, Y1), box(X - 7.2, Y1 - 10, tx - 0.2, Y1 - 7.95), box(X - 7.2, Y1 - 1.3, tx - 0.2, Y1)):
            m.poly('pl_concrete', q, zz, '#c6c4bd')
            m.poly('pl_concrete', q, zz - 0.2, rgb('#c6c4bd') * 0.45)
        m.box('plain', (tx - 0.2, ty + 0.0, zz), (0.08, 5.8, 1.0), colour='#e2b52c')
    m.prism('pl_stucco', Polygon([(X - 7.4, Y1), (X, Y1), (X, Y1 - 10), (X + 0.3, Y1 - 10), (X + 0.3, Y1 + 0.3), (X - 7.4, Y1 + 0.3)]), -0.6, top + 5.5,
            'pl_stucco', blue, blue, grade=(0.8, 1))
    m.box('pl_stucco', (X - 3.6, Y1 - 5, top + 3.1), (7.8, 10.6, 0.4), colour=blue)
    m.box('pl_concrete', (X - 7.2, Y1 - 9.8, -0.5), (0.35, 0.35, top + 3.7), colour='#c9c5bb')
    for turn, x, v in ((90, X + 0.36, Y1 - 5), (180, X - 3.6, Y1 + 0.36)):
        poster(m, 'P', x, v, top + 2.6, 5.0, turn, SIGNS)
    m.box('pl_stucco', (-X + 4, Y0 - 0.5, 0), (5.5, 0.6, top + 5), colour=blue, grade=(0.8, 1))
    poster(m, 'P', -X + 4, Y0 - 0.86, top + 1.6, 5.0, atlas=SIGNS)
    # parked cars, and lamps on the roof
    # (the city's own parked cars: they thin out with distance)
    kinds = ('sedan_white', 'suv_black', 'hatchback_white', 'pickup_white', 'sedan_silver', 'sedan_navy', 'hatchback_grey', 'suv_white', 'sedan_black', 'suv_sand')
    spots = [(-42 + (c + 0.5) * 2.75, 37.1 if v else -37.1, k, 180 if v else 0) for k, c, v in (
        (0, 3, 1), (0, 8, 1), (0, 11, 1), (0, 24, 0), (0, 1, 0), (1, 6, 1), (1, 9, 0), (2, 10, 1), (3, 4, 1))]
    spots += [(x + (c - 4) * 2.75, v, k, t) for k, x, v, t, c in (          # in the middle islands
        (0, -24, -16.9, 180, 1), (0, -24, -16.9, 180, 6), (0, -24, -11.5, 0, 3), (0, -24, -11.5, 0, 7), (0, -24, 15.1, 180, 4),
        (0, -24, 20.5, 0, 5), (0, 24, -16.9, 180, 2), (0, 24, -11.5, 0, 4), (0, 24, 15.1, 180, 3), (0, 24, 20.5, 0, 1),
        (1, -24, -16.9, 180, 4), (1, -24, -11.5, 0, 2), (1, 24, 15.1, 180, 5), (2, -24, 15.1, 180, 3), (3, -24, -16.9, 180, 6), (3, 24, 15.1, 180, 2))]
    for n, (u, v, k, t) in enumerate(spots):
        world.prop(kinds[(n * 7 + k) % 10], *s.at(u, v, YARD + 0.05 + k * UP), s.turn + t)
    for x in (-24, 24):                             # kerbed ends to the islands, striped, with a post
        for v in (-14.2, 17.8):
            for e in (-13.3, 13.3):
                i.box('pl_concrete', (x + e, v, YARD), (1.4, 10.0, 0.19), colour='#d8d4c8', faces='nsewt')
                i.box('plain', (x + e, v, YARD + 0.2), (1.0, 9.6, 0.02), colour='#e2b52c', role=NOCOL, faces='t')
    for x in (-24, 24):
        m.tube('plain', [(x, 5, top), (x, 5, top + 5.5)], 0.09, 5, '#d8d6ce')
        m.box('plain', (x, 5, top + 5.5), (2.4, 0.4, 0.14), colour='#fbf8ea', role=NOCOL)
    s.yard.add(cash_machine(), (-10.6, Y0 + 1.6, YARD), 0)
    sign(i, 'pay', 10.4, Y0 + 1.3, 2.35, 1.4, back=blue)
    i.add(cabinet('pump', 0.8, 1.7, 0.5, '#1b4f8f'), (10.4, Y0 + 1.5, YARD), 0)
    s.mark('garage', 3.0, -33.2, 90, YARD + MARK)
    s.mark('garage.spawn', 12, -26, 270, YARD + MARK)
    s.mark('atm.garage', -10.6, Y0 + 0.5, 0, YARD + MARK)
    for u, v in ((-24, -26), (24, -26), (-24, 26), (24, 26), (0, -36)):
        s.lamp(u, v, UP - 0.3, '#e8f0ff', 12)
    s.camera('garage_front', (-34, -62, 1.8), (4, -38, 6), 17)
    lighten(s.yard), lighten(s.inside)
    s.finish(plate, '#9fb2c4')


def dealer(world):
    s = Site(world, 'dealer', 'Vanterra Motors')
    m, i = s.shell, s.inside
    paint = ('pl_stucco', '#f2f0ea')
    inner = functools.partial(partition, i, finish=paint, back=paint)
    white = ('pl_stucco', '#f3f1ea')
    s.pave(box(-33, -32, 33, 32), '#bcb9b3')
    s.approach(-14, 14)
    x0, y0, x1, y1, H = -26, -16, 26, 8, 5.0
    s.yard.poly('pl_tile', box(x0 - 2, y0 - 5, x1 + 2, y0), YARD + 0.02, '#d5cfc3')
    wide = [(1.0, 21.5, 0.25, 4.6, 'shop'), (24.3, 27.7, FLOOR, 3.0, 'double'), (22.5, 29.5, 3.2, 4.6, 'shop'), (30.5, 51, 0.25, 4.6, 'shop')]
    shell(m, x0, y0, x1, y1, 5.6, out=white, inn=paint, ceiling=H, frame='#1d2024', front=wide,
          right=[(1, 13, 0.25, 4.6, 'shop'), *row(15, 23, 2, 2.0, 1.0, 2.8)], left=[*row(1, 9, 2, 2.0, 1.0, 2.8), (11, 23, 0.25, 4.6, 'shop')],
          back=[door(8, 1.6), (30, 35, FLOOR, 3.6, 'roller')])
    # a thin white wing of a roof, lifted at the front, on slim posts
    wing = Polygon([(-21, 5.6), (12, 5.6), (12, 6.1), (-21, 7.4)])
    side = Mesh()
    side.prism('pl_stucco', wing, 0, 59, 'pl_stucco', '#f5f3ec', '#f5f3ec', bottom=True)
    for (ro, ma), chunks in side.parts.items():
        for p, uv, c in chunks:
            m.tris(ma, np.column_stack([p[:, 2] - 29.5, p[:, 0], p[:, 1]]), uv, c, ro)
    m.box('plain', (0, -21.05, 5.62), (59.1, 0.1, 0.22), colour='#c8452f', role=NOCOL)
    for x in (-27, -14, 14, 27):
        m.tube('plain', [(x, -20.2, 0), (x, -20.2, 5.7)], 0.11, 8, '#26292d')
        m.box('plain', (x, -20.2, 0), (0.25, 0.25, 5.6), role=COL)
    sign(m, 'dealer', 0, -21.2, 6.6, 12, back='#17191d')
    for x in (-15, 0, 15):
        m.add(roof_unit(3), (x, 9.3 - 5, 6.35))
    # --- showroom, offices behind
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, 0, H, ('pl_tile', '#e4e2da'), lamps=(7, 3))
    room(i, x0 + 0.3, 0, -6, b, 3.4, ('pl_wood', '#a39282'), lamps=(3, 1))
    room(i, -6, 0, 12, b, H, ('pl_concrete', '#a9a7a1'), lamps=(3, 2))
    room(i, 12, 0, x1 - 0.3, b, 3.4, ('pl_wood', '#a39282'), lamps=(2, 1))
    grey = ('pl_stucco', '#5a6066')
    inner((x0 + 0.3, 0), (x1 - 0.3, 0), H, [(1.5, 8, 0.6, 2.8, 'shop'), door(10, 1.6), (11.5, 17.5, 0.6, 2.8, 'shop'), (24, 28, FLOOR, 3.4, 'open'),
          (39, 44, 0.6, 2.8, 'shop'), door(47, 1.6)], finish=grey)
    inner((-6, 0), (-6, b), H)
    inner((12, 0), (12, b), H)
    for x, v, kind, colour, turn in ((-19, -9, 'sports', '#b8322b', 35), (-9, -7.5, 'suv', '#e6e3da', -30), (9.5, -7.5, 'sedan', '#2e5f7d', 30), (19, -9, 'sports', '#e0a93a', -35)):
        cylinder(i, 'plain', x, v, FLOOR, FLOOR + 0.22, 3.4, '#f4f3ee', segs=6, grade=(0.5, 1))
        i.prism('plain', ring(Point(x, v).buffer(3.4, quad_segs=6), 0.03, 0.05), FLOOR + 0.12, FLOOR + 0.19, None, '#c8452f', role=NOCOL)
        i.add(car(kind, colour), (x, v, FLOOR + 0.22), turn)
        i.prism('plain', ring(Point(x, v).buffer(2.6, quad_segs=5), 0.1, 0.1), H - 0.5, H - 0.36, 'plain', '#fffef4', '#fffef4', NOCOL, bottom=True)
    i.add(counter(5, '#3a3f45', '#f2f0ea'), (0, -4.6, FLOOR))
    i.add(desk('#e8e4da'), (0.6, -2.7, FLOOR), 180)
    sign(i, 'sales', 0, -4.6, 3.2, 1.8)
    i.add(sofa('#4a4f55', 2.6), (-3, -13.6, FLOOR), 180)
    i.add(sofa('#4a4f55', 2.6), (3.4, -13.6, FLOOR), 180)
    for x in (-3, 3.4):                             # a low table and a rug before each sofa
        i.poly('plain', box(x - 1.9, -13.2, x + 1.9, -10.6), FLOOR + 0.025, '#a9b0b2', NOCOL)
        i.poly('plain', box(x - 1.7, -13.0, x + 1.7, -10.8), FLOOR + 0.045, '#7f8a8f', NOCOL)
        i.add(round_table('#f2f0ea', 0.45, 0), (x, -11.9, FLOOR))
    for x, v in ((-15.6, -12.2), (-12.6, -11), (13, -11), (22.4, -12.2)):    # price boards by the cars
        i.box('plain', (x, v, FLOOR), (0.08, 0.08, 1.15), colour='#26292d', role=NOCOL)
        i.box('plain', (x, v - 0.02, FLOOR + 1.1), (0.7, 0.06, 0.5), colour='#f4f3ee', role=NOCOL)
        i.box('plain', (x, v - 0.06, FLOOR + 1.42), (0.7, 0.04, 0.18), colour='#c8452f', role=NOCOL)
    for x in (-5.5, 5.8, -25, 25):
        i.add(plant(2.0, '#e9e6de'), (x, -14.6 if abs(x) < 9 else -1, FLOOR))
    for x in (-22, -15, 15.5, 22):
        i.add(desk('#e8e4da', 1.8), (x, 4.2, FLOOR), 180)
        i.add(chair('#4a4f55'), (x, 2.8, FLOOR), 180)
    for k, x in enumerate((-20, -10, 20)):
        poster(i, f'art{k}', x, b - 0.03, 2.1, 1.4)
    i.add(car('compact', '#7e9a8a'), (4.5, 4.2, FLOOR), 90)
    i.add(workbench(3), (-3.4, b - 0.5, FLOOR))
    i.add(tyres(4), (-5.4, 1.2, FLOOR))
    # --- forecourt: cars for sale under strings of pennants
    y = s.yard
    for k, (kind, colour) in enumerate((('sedan', '#d9d6cc'), ('compact', '#c8452f'), ('suv', '#2f3a40'), ('pickup', '#8a6b48'), ('sedan', '#4d7f8f'), ('sports', '#e9e6dc'))):
        x = -27 + k * 4.4 if k < 3 else 10 + (k - 3) * 4.6
        y.add(car(kind, colour), (x, -26.6, YARD + 0.0), 158)
        if k in (0, 3):
            for t in range(24):
                p, q = x - 1 + t * 0.5, x - 1 + t * 0.5 + 0.4
                sag = lambda w: 3.6 - 0.9 * math.sin((w - x + 1) / 12 * math.pi)
                y.tris('plain', [(p, -30.2, sag(p)), (q, -30.2, sag(q)), ((p + q) / 2, -30.2, sag(q) - 0.42)], np.zeros((3, 2)), ('#c8452f', '#f4f1e6', '#2e5f7d')[t % 3], NOCOL)
            for e in (x - 1, x + 11):
                y.tube('plain', [(e, -30.2, 0), (e, -30.2, 3.7)], 0.05, 5, '#f4f1e6')
    y.add(totem('dealer', high=8.5, colour='#17191d'), (30.4, -29, 0), 90)
    fence(y, [(26, 7.8), (32.6, 7.8), (32.6, 31.6), (-32.6, 31.6), (-32.6, 7.8), (-26, 7.8)], 2.0)
    stalls(y, -28, 25.5, 12)
    stalls(y, 8, 25.5, 8)
    y.add(car('towtruck', '#d9822b'), (11.8 + 0.2, 28, YARD), 180)
    y.add(bin_box('#4a5a60'), (-22, 10.6, YARD))
    green_edge(s, -32.4, -15.4, -31.2, 3, None)
    green_edge(s, 15.4, 28.6, -31.2, 4)
    s.mark('dealer', 0, -5.9)
    s.mark('dealer.delivery', 0, -27, 180, YARD)
    for u, v in ((-14, -8), (14, -8), (0, -8)):
        s.lamp(u, v, H, '#fff6e0', 12)
    s.camera('dealer_front', (-30, -48, 1.8), (-4, -16, 3.6), 17)
    lighten(s.yard), lighten(s.inside)
    s.finish(box(x0, y0, x1, y1), '#dcdad2')


def awning(m, x0, x1, y, z, deep, colour, other='#fbf3e4', drop=0.8):
    """A striped cloth awning on the front."""
    n = max(2, round((x1 - x0) / 0.5))
    for k in range(n):
        a, b = x0 + (x1 - x0) * k / n, x0 + (x1 - x0) * (k + 1) / n
        c = colour if k % 2 else other
        m.quad('plain', (a, y - deep, z - drop), (b, y - deep, z - drop), (b, y, z), (a, y, z), colour=c, role=NOCOL, grade=(0.9, 1))
        m.quad('plain', (a, y - deep, z - drop - 0.25), (b, y - deep, z - drop - 0.25), (b, y - deep, z - drop), (a, y - deep, z - drop), colour=c, role=NOCOL)
    for x in (x0, x1):
        m.tris('plain', [(x, y - deep, z - drop), (x, y, z - drop), (x, y, z)], np.zeros((3, 2)), other, NOCOL)


def limb(m, rings, colour, sides=10, cap=True):
    """A body part from oval rings (x, y, z, half width, half depth), bottom first."""
    a = np.arange(sides) * math.tau / sides
    loops = [np.column_stack([x + rx * np.cos(a), y + ry * np.sin(a), np.full(sides, z)]) for x, y, z, rx, ry in rings]
    for low, high in zip(loops, loops[1:]):
        for j in range(sides):
            k = (j + 1) % sides
            m.quad('plain', low[j], low[k], high[k], high[j], colour=colour, role=NOCOL)
    if cap:
        for j in range(1, sides - 1):
            m.tris('plain', [loops[-1][0], loops[-1][j], loops[-1][j + 1]], np.zeros((3, 2)), colour, NOCOL)


@piece
def dummy(look, top, legs, extra):
    """A shop-window mannequin, 1.86 m, in one of four outfits: jacket, dress, coat, shirt."""
    m = Mesh().box('plain', (0, 0, 0), (0.5, 0.4, 1.8), role=COL)
    skin, shoe = '#e6dccd', '#2b2624'
    cylinder(m, 'plain', 0, 0, 0, 0.03, 0.26, '#8f9594', NOCOL, 4)
    step = {'jacket': 0.05, 'dress': 0.02, 'coat': 0.07, 'shirt': 0.04}[look]
    for s in (-1, 1):                               # one foot a little ahead of the other
        y = s * step
        c = skin if look == 'dress' else legs
        limb(m, [(s * 0.09, y, 0.09, 0.042, 0.05), (s * 0.10, y + 0.01, 0.30, 0.056, 0.066), (s * 0.098, y, 0.50, 0.052, 0.058), (s * 0.092, y * 0.5, 0.74, 0.074, 0.082), (s * 0.08, 0, 0.93, 0.076, 0.088)], c, 7, False)
        m.box('plain', (s * 0.09, y - 0.05, 0.03), (0.085, 0.25, 0.07), s * 6, shoe if look != 'dress' else extra, NOCOL, faces='nsewt')
    if look == 'dress':
        limb(m, [(0, 0, 0.46, 0.27, 0.23), (0, 0, 0.70, 0.215, 0.17), (0, 0, 0.92, 0.165, 0.125), (0, 0, 1.08, 0.115, 0.09), (0, 0, 1.24, 0.15, 0.115), (0, 0, 1.36, 0.15, 0.10)], top, 14)
        limb(m, [(0, 0, 1.05, 0.124, 0.10), (0, 0, 1.11, 0.124, 0.10)], extra, 14, False)
        limb(m, [(0, 0, 1.36, 0.15, 0.09), (0, 0, 1.43, 0.12, 0.07), (0, 0, 1.47, 0.05, 0.05)], skin, 10)
    else:
        hem = {'jacket': 0.84, 'coat': 0.52, 'shirt': 0.86}[look]
        flare, deep = (0.215, 0.175) if look == 'coat' else (0.176, 0.135)
        limb(m, [(0, 0, hem, flare, deep), (0, 0, 0.96, 0.166, 0.126), (0, 0, 1.10, 0.138, 0.105), (0, 0, 1.28, 0.178, 0.125), (0, 0, 1.40, 0.188, 0.10), (0, 0, 1.46, 0.10, 0.07)], top, 12)
        if look != 'shirt':                         # open at the front: shirt, lapels, buttons
            for q, c, y in ((((-0.055, 0.90), (0.055, 0.90), (0.075, 1.40), (-0.075, 1.40)), extra, -0.138),):
                m.tris('plain', [(u, y - (0.012 if v > 1 else 0), v) for u, v in (q[0], q[1], q[2], q[0], q[2], q[3])], np.zeros((6, 2)), c, NOCOL)
            for s in (-1, 1):
                tri = [(s * 0.05, -0.145, 1.08), (s * 0.12, -0.135, 1.36), (s * 0.06, -0.12, 1.45)]
                m.tris('plain', tri if s > 0 else tri[::-1], np.zeros((3, 2)), rgb(top) * 0.72, NOCOL)
        else:
            limb(m, [(0, 0, 0.85, 0.172, 0.128), (0, 0, 0.90, 0.166, 0.124)], extra, 12, False)
    limb(m, [(0, 0, 1.43, 0.052, 0.052), (0, -0.01, 1.54, 0.046, 0.05)], skin, 8, False)
    limb(m, [(0, -0.02, 1.52, 0.03, 0.035), (0, -0.018, 1.57, 0.058, 0.072), (0, -0.012, 1.64, 0.074, 0.092), (0, 0, 1.71, 0.076, 0.094), (0, 0.008, 1.77, 0.058, 0.074), (0, 0.01, 1.80, 0.02, 0.03)], skin, 8)
    sleeve = skin if look == 'dress' else top
    for s in (-1, 1):                               # left arm hangs, right hand rests on the hip
        if s > 0 and look in ('dress', 'jacket'):
            path, hand = [(0.17, 0, 1.40), (0.24, 0.02, 1.31), (0.35, 0.05, 1.12), (0.21, -0.05, 0.98)], (0.18, -0.06, 0.95)
        else:
            path, hand = [(s * 0.17, 0, 1.40), (s * 0.235, 0.01, 1.31), (s * 0.275, 0.02, 1.10), (s * 0.27, -0.07, 0.88)], (s * 0.268, -0.09, 0.79)
        m.tube('plain', path, [0.05, 0.054, 0.046, 0.036 if look == 'dress' else 0.05], 6, sleeve, caps=False)
        m.tube('plain', [path[-1], hand], [0.03, 0.036], 5, skin)
    if look == 'coat':                              # a hat and a scarf
        limb(m, [(0, 0, 1.735, 0.16, 0.17), (0, 0, 1.75, 0.16, 0.17), (0, 0, 1.752, 0.088, 0.105), (0, 0, 1.86, 0.075, 0.09)], legs, 12)
        limb(m, [(0, -0.005, 1.42, 0.10, 0.095), (0, -0.01, 1.49, 0.085, 0.085)], extra, 10)
    if look == 'dress':                             # a bag from the hanging hand
        m.box('plain', (-0.29, -0.09, 0.48), (0.08, 0.26, 0.2), 0, extra, NOCOL)
        m.tube('plain', [(-0.29, -0.19, 0.68), (-0.27, -0.09, 0.80), (-0.29, 0.01, 0.68)], 0.01, 3, extra, caps=False)
    return m


def clothes(world):
    s = Site(world, 'clothes', 'Salt & Thread', TURNS['clothes'])
    m, i = s.shell, s.inside
    pink, rose = ('pl_stucco', '#efc9b4'), '#a13b55'
    paint = ('pl_stucco', '#f6efe6', '#d9b7ab')
    inner = functools.partial(partition, i, finish=paint, back=paint)
    s.pave(box(-18, -15, 18, 15), '#c4beb2')
    s.pave(box(-18, -15, 18, -10), '#d9b79c', 'pl_tile', YARD + 0.02)
    s.approach(-9, 9, colour='#c4b9a8')
    x0, y0, x1, y1, H = -13, -10, 13, 9, 3.4
    shell(m, x0, y0, x1, y1, 7.6, out=pink, inn=paint, ceiling=H, frame='#3a2a2c', foot=('pl_stone', '#d8c2ae', 0.5),
          front=[(1, 9.4, 0.5, 2.9, 'shop'), (11.7, 14.3, FLOOR, 2.7, 'double'), (16.6, 25, 0.5, 2.9, 'shop'), *row(1.5, 24.5, 6, 1.5, 4.5, 6.5, 'window')],
          right=[*row(2, 17, 3, 1.6, 1.2, 2.7)], back=[door(4, 1.6)])
    # upstairs gets floor and curtain colour so the windows are not see-through
    m.box('plain', (0, y0 + 0.75, 3.9), (25, 0.06, 3.2), colour='#8b7a70')
    for x in np.linspace(-10, 10, 6):
        for d in (-0.55, 0.55):
            m.box('plain', (x + d, y0 + 0.5, 4.5), (0.42, 0.06, 2.0), colour='#f6e6d8', role=NOCOL)
        m.box('plain', (x, y0 - 0.3, 4.15), (2.0, 0.55, 0.12), colour='#3a2a2c', role=NOCOL)
        for k in range(9):
            m.box('plain', (x - 0.96 + k * 0.24, y0 - 0.55, 4.25), (0.03, 0.03, 0.6), colour='#3a2a2c', role=NOCOL, faces='nsew')
        m.box('plain', (x, y0 - 0.55, 4.85), (2.0, 0.05, 0.05), colour='#3a2a2c', role=NOCOL)
    flat_roof(m, box(x0, y0, x1, y1), 7.6, 0.9, pink, cornice='#fbf0e2')
    m.box('plain', (0, y0 - 0.06, 3.05), (25.4, 0.25, 0.95), colour=rose, role=NOCOL)
    sign(m, 'clothes', 0, y0 - 0.3, 3.55, 6.4, back=rose)
    for a, b in ((-12.2, -3.4), (3.4, 12.2)):
        awning(m, a, b, y0 - 0.2, 3.35, 1.5, rose)
    m.add(roof_unit(2), (5, 3, 7.6))
    painted(m, (x1 - 4.6, y1), (x0 + 0.8, y1), 1.2, coast_mural(20.6, 5.4, 2))       # the wall over the court behind
    # --- shop floor, fitting rooms behind
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, 4.6, H, ('pl_wood', '#c4b49e'), lamps=(5, 3))
    room(i, x0 + 0.3, 4.6, x1 - 0.3, b, H, ('pl_wood', '#a59583'), lamps=(5, 1))
    inner((x0 + 0.3, 4.6), (x1 - 0.3, 4.6), H, [(3, 5, FLOOR, 2.6, 'open'), (19, 21, FLOOR, 2.6, 'open')])
    sign(i, 'fitting', -8.7, 4.48, 2.95, 2.0, back=rose)
    sign(i, 'staff', 7.3, 4.48, 2.95, 1.6)
    for k in range(4):                              # cubicles with curtains half drawn
        x = -12.7 + 1.6 * k + 1.6
        i.box('pl_stucco', (x, 7.8, 0), (0.08, 1.8, 2.3), colour='#e6cfc2')
        i.add(curtain(0.8, '#b9566c'), (x - 1.15, 6.9, FLOOR - 0.1))
    i.box('plain', (-9.7, b - 0.04, 0.4), (5.5, 0.04, 1.8), colour='#c9d9de', role=NOCOL)
    i.box('pl_stucco', (2, 6.6, 0), (0.12, 4.1, H), colour='#f1e4d6')
    i.add(wall_shelf(6, 'shelf_a', 2.2, OAK), (8, b - 0.27, FLOOR))
    for k, (x, v) in enumerate(((-9.6, -4.4), (-6.2, -4.4), (-9.6, -1.2), (-6.2, -1.2), (6.2, -4.4), (9.6, -4.4))):
        i.add(clothes_rack(k, 2.4), (x, v, FLOOR))
    for k, v in enumerate((-6.5, -3.4, -0.3, 2.6)):
        i.add(clothes_rack(20 + k, 2.6), (x0 + 0.75, v, FLOOR), 90)
    figures = ((-11, 'jacket', '#b8402c', '#2f3a4c', '#f3ead8'), (-9, 'dress', '#e9c46a', '#5a4636', '#a13b55'), (-6.8, 'coat', '#2f6f78', '#3a3436', '#e0a93a'), (-4.8, 'shirt', '#f1e4cf', '#2f4a6b', '#7d4f33'),
               (4.8, 'dress', '#c95f7d', '#efe3cc', '#35343c'), (7, 'jacket', '#35343c', '#8d7660', '#d9dde0'), (9, 'shirt', '#e0a93a', '#7d6450', '#35343c'), (11, 'coat', '#8a4a3a', '#35343c', '#efe3cc'))
    for k, (x, look, top, legs, extra) in enumerate(figures):
        i.box('plain', (x, -9.0, FLOOR), (1.4, 0.9, 0.3), colour='#f4ead9' if k % 2 else '#d9b7ab', role=NOCOL)
        i.add(dummy(look, top, legs, extra), (x, -9.0, FLOOR + 0.3), (k % 3 - 1) * 14)
    # the group that greets you: a round stage under its own ring of light
    cylinder(i, 'plain', 0, 3.25, FLOOR, FLOOR + 0.22, 1.25, '#f4ead9', segs=6)
    cylinder(i, 'plain', 0, 3.25, FLOOR + 0.04, FLOOR + 0.12, 1.28, '#a13b55', NOCOL, segs=6, top=False)
    i.prism('plain', ring(Point(0, 3.25).buffer(1.1, quad_segs=6), 0.05, 0.05), H - 0.55, H - 0.45, 'plain', '#fff2d0', '#fff2d0', NOCOL, bottom=True)
    for x, v, look, top, legs, extra, t in ((-0.55, 3.35, 'coat', '#c9b28c', '#2f3a4c', '#a13b55', -16), (0.05, 2.75, 'dress', '#2f6f78', '#efe3cc', '#e0a93a', 4), (0.62, 3.4, 'jacket', '#efe3cc', '#35343c', '#5b7fb0', 20)):
        i.add(dummy(look, top, legs, extra), (x, v, FLOOR + 0.22), t)
    for x in (-4.2, 4.2):                           # shoes on low steps between the racks
        for k in range(3):
            i.box('pl_wood', (x, -4.0 + k * 0.42, FLOOR), (1.5, 0.42, 0.25 + 0.27 * k), colour='#b98f63', role=NOCOL, faces='nsewt')
            for j in range(4):
                for e in (-0.055, 0.055):
                    i.box('plain', (x - 0.54 + j * 0.36 + e, -4.0 + k * 0.42, FLOOR + 0.25 + 0.27 * k), (0.085, 0.27, 0.09), colour=('#2b2624', '#c8452f', '#e9e3d4', '#7d4f33', '#2f6f78')[(j + k * 2) % 5], role=NOCOL, faces='nsewt')
        i.box('plain', (x, -3.58, 0), (1.5, 1.3, 0.8), role=COL)
    for k, (x, c) in enumerate(((-3.4, '#e0a93a'), (-2.6, '#a13b55'), (4.6, '#2f6f78'), (5.4, '#efe3cc'))):       # hats and bags on pegs
        i.box('pl_wood', (x, 4.42, 1.95), (0.6, 0.1, 0.05), colour='#b98f63', role=NOCOL)
        if x > 0:
            i.box('plain', (x, 4.38, 1.5), (0.4, 0.12, 0.3), colour=c, role=NOCOL)
            i.tube('plain', [(x - 0.13, 4.38, 1.8), (x, 4.38, 1.96), (x + 0.13, 4.38, 1.8)], 0.012, 3, c, caps=False)
        else:
            limb(i, [(x, 4.36, 2.0, 0.19, 0.19), (x, 4.36, 2.02, 0.19, 0.19), (x, 4.36, 2.025, 0.1, 0.11), (x, 4.36, 2.14, 0.085, 0.095)], c, 9)
    for x, v in ((0, -4.4), (0, -0.6)):             # tables of folded knits
        i.add(table(2.2, 1.1), (x, v, FLOOR))
        for k in range(8):
            for j in range(3):
                i.box('plain', (x - 0.8 + (k % 4) * 0.53, v - 0.26 + (k // 4) * 0.5, FLOOR + 0.76 + j * 0.07), (0.4, 0.34, 0.06),
                      colour=('#c8452f', '#efe3cc', '#2f6f78', '#e0a93a', '#d98aa0')[(k + j) % 5], role=NOCOL)
    for k in range(26):                             # oak slats behind the till side and round the picture
        i.box('pl_wood', (-4.4 + k * 0.24, 4.44, FLOOR), (0.09, 0.06, H - 0.35), colour='#b98f63', role=NOCOL, faces='swe')
    for x0_, v0, x1_, v1, c in ((-1.9, -6.0, 1.9, 1.4, '#d9b7ab'), (-1.6, -5.7, 1.6, 1.1, '#f1e4d6')):
        i.poly('plain', box(x0_, v0, x1_, v1), FLOOR + (0.02 if c == '#d9b7ab' else 0.04), c, NOCOL)
    for x in (-0.7, 0.7):                           # lamps on cords over the tables, a rail of light over each window
        for v in (-4.4, -0.6):
            i.tube('plain', [(x, v, H), (x, v, 2.5)], 0.015, 3, DARK)
            i.tube('plain', [(x, v, 2.14), (x, v, 2.36), (x, v, 2.5)], [0.3, 0.2, 0.05], 9, rose)
            i.poly('plain', Point(x, v).buffer(0.26, quad_segs=2), 2.15, '#fff2d0', NOCOL)
    for x in (-7.8, 7.8):
        i.box('plain', (x, a + 1.6, H - 0.2), (7.4, 0.08, 0.08), colour=DARK, role=NOCOL)
        for k in range(6):
            i.box('plain', (x - 3.2 + k * 1.28, a + 1.5, H - 0.42), (0.13, 0.13, 0.24), 0, '#fff2d0', NOCOL)
    for v, k in ((-7.6, 2), (0.8, 3)):
        poster(i, f'art{k}', x1 - 0.33, v, 2.1, 1.3, -90)
    i.add(counter(3.6, OAK, '#fbf3e6'), (8.4, 1.0, FLOOR), -90)
    i.add(cabinet('screen', 0.5, 0.4, 0.1, DARK), (8.4, 0.4, FLOOR + 1.06), -90)
    i.add(wall_shelf(4, 'shelf_a', 2.2, OAK), (x1 - 0.55, 1.0, FLOOR), -90)
    i.box('plain', (3.4, 4.46, 0.35), (1.6, 0.05, 2.1), colour='#c9d9de', role=NOCOL)
    poster(i, 'art1', -1.4, 4.5, 2.0, 1.5)
    i.add(sofa('#b9808a', 1.9), (-3.0, 3.9, FLOOR))
    i.add(plant(1.8), (-5.0, 4.0, FLOOR))
    for x in (-15.4, 15.4):
        s.yard.add(planter(3.0, 0.9), (x, -11.5, 0))
    s.yard.add(bench(), (-6.5, -12.4, YARD))
    s.yard.add(cash_machine(), (14.6, y0 + 0.7, YARD))
    stalls(s.yard, -15, 9.6, 1)
    s.mark('clothes', 7.2, 1.0, 90)
    s.mark('atm.clothes', 14.6, y0 - 0.5, 0, YARD)
    s.lamp(-6, -3, H, '#ffe9cc')
    s.lamp(6, -3, H, '#ffe9cc')
    s.camera('clothes_front', (-9, -27, 1.7), (1, -9, 3), 15)
    lighten(s.yard), lighten(s.inside)
    s.finish(box(x0, y0, x1, y1), '#e3a58f')


def shop(world):
    s = Site(world, 'shop_247', 'Quickmoon 24/7')
    m, i = s.shell, s.inside
    navy, yellow = '#28206a', '#ffe14d'
    paint = ('pl_stucco', '#f5f3ea', '#c9c4dc')
    s.pave(box(-20, -17, 20, 17), '#b5b3ae')
    s.approach(-6, 6)
    x0, y0, x1, y1, H = -13, -2, 13, 14, 3.3
    s.yard.box('pl_concrete', (0, y0 - 1.0, -0.4), (27, 2.0, 0.4 + YARD + 0.05), colour='#bdb8ac')
    shell(m, x0, y0, x1, y1, 4.6, out=('pl_stucco', '#f0ead9'), inn=paint, ceiling=H, frame='#2a2733', foot=('pl_brick', '#ffffff', 0.7),
          front=[(0.8, 11.2, 0.7, 2.8, 'shop'), (11.7, 14.3, FLOOR, 2.6, 'double'), (14.8, 25.2, 0.7, 2.8, 'shop')], back=[door(4, 1.6)])
    flat_roof(m, box(x0, y0, x1, y1), 4.6, 0.5, ('pl_stucco', '#f0ead9'))
    m.box('plain', (0, y0 - 0.5, 3.05), (26.6, 1.3, 1.5), colour=navy, role=NOCOL)
    m.box('plain', (0, y0 - 1.17, 2.95), (26.8, 0.06, 0.16), colour=yellow, role=NOCOL)
    m.box('plain', (0, y0 - 1.17, 4.5), (26.8, 0.06, 0.12), colour=yellow, role=NOCOL)
    sign(m, 'shop', 0, y0 - 1.25, 3.75, 11, back=navy)
    moon = Point(0, 0).buffer(1.5, quad_segs=8).difference(Point(0.75, 0.45).buffer(1.25, quad_segs=8))
    upright(m, 'plain', moon, (-8.2, y0 - 1.1, 5.4), 0, 0.25, yellow, NOCOL)
    for k in range(2):
        m.box('plain', (-8.2 + (k - 0.5) * 0.9, y0 - 0.95, 4.5), (0.08, 0.08, 1.2), colour=DARK, role=NOCOL)
    m.add(roof_unit(3), (4, 8, 4.6))
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, b, H, ('pl_tile', '#dcd9d2'), lamps=(5, 4))
    for k, x in enumerate((-4.2, -0.9, 2.4, 5.7)):
        i.add(gondola(7.2, 'shelf_a' if k % 2 else 'shelf_b', 'shelf_b' if k % 2 else 'shelf_a'), (x, 6.0, FLOOR), 90)
    for k, x in enumerate((-2.55, 0.75, 4.05)):     # numbered boards over the aisles
        c = (navy, '#c8452f', '#1f7a5a')[k]
        i.box('plain', (x, 4.2, 2.55), (1.7, 0.08, 0.5), colour=c, role=NOCOL)
        for d in (-0.7, 0.7):
            i.box('plain', (x + d, 4.2, 3.05), (0.02, 0.02, 0.25), colour=DARK, role=NOCOL)
        poster(i, '123'[k], x - 0.55, 4.15, 2.8, 0.42, 0, SIGNS)
        i.box('plain', (x + 0.25, 4.15, 2.74), (0.8, 0.02, 0.1), colour='#f4f1e6', role=NOCOL)
    for k, x in enumerate((-4.2, -0.9, 2.4, 5.7)):  # stacked offers at the ends of the shelves
        i.box('plain', (x, 1.9, FLOOR), (0.95, 0.75, 0.12), colour=DARK, role=NOCOL)
        for j in range(4):
            i.box('plain', (x, 1.9, FLOOR + 0.12 + j * 0.25), (0.9 - 0.13 * j, 0.7 - 0.1 * j, 0.24), 6 * (j % 2), (yellow, '#c8452f', '#2f8f96', '#e8894a')[(k + j) % 4], NOCOL)
    for line_ in (((x1 - 0.31, a), (x1 - 0.31, b)), ((x0 + 0.31, b), (x0 + 0.31, a)), ((x1 - 0.3, b - 0.01), (x0 + 0.3, b - 0.01))):
        i.wall('plain', *line_, 2.72, 3.0, colour=navy, role=NOCOL)
        i.wall('plain', *line_, 2.62, 2.70, colour=yellow, role=NOCOL)
    for x in (-10, 9.5):                            # mats inside the doors, an island of baskets
        i.box('plain', (x, 0.4, FLOOR), (0.6, 0.45, 0.55), colour='#c8452f', role=NOCOL)
    i.poly('plain', box(-1.4, a, 1.4, a + 1.6), FLOOR + 0.03, '#3a3f45', NOCOL)
    i.add(cabinet('fridge', 16, 2.2, 0.8, '#3a4048'), (1.5, b - 0.45, FLOOR))
    i.box('plain', (1.5, b - 0.5, 2.36), (16, 0.75, 0.4), colour=navy, role=NOCOL)
    i.add(wall_shelf(11, 'shelf_a', 2.0), (x1 - 0.58, 6.2, FLOOR), -90)
    i.add(counter(4.6, navy, yellow), (-9.2, 2.6, FLOOR), 90)
    i.add(cabinet('screen', 0.5, 0.4, 0.12, DARK), (-9.2, 2.0, FLOOR + 1.06), 90)
    i.add(cabinet('screen', 0.5, 0.4, 0.12, DARK), (-9.2, 3.6, FLOOR + 1.06), 90)
    i.add(wall_shelf(4.4, 'bottles', 2.1), (x0 + 0.58, 2.6, FLOOR), 90)
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (-11.8, 8.2, FLOOR), 90)
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (-11.8, 9.4, FLOOR), 90)
    i.add(cash_machine(), (-12.0, 11.4, FLOOR), 90)
    i.add(counter(2.6, '#d9d5cb', DARK), (-8.8, 12.6, FLOOR))
    i.add(cabinet('bottles', 1.2, 0.6, 0.4), (-8.8, 12.7, FLOOR + 1.05))
    poster(i, 'menu', x0 + 0.35, 10.6 - 4.3, 1.9, 0.9, 90)
    poster(i, 'notices', 9, a + 0.03, 1.9, 0.1, 180)
    # outside: parking, ice, trolleys, the pole sign
    y = s.yard
    stalls(y, -12.6, -9.6, 9)
    for k in range(9):
        y.box('pl_concrete', (-11.2 + k * 2.8, -4.9, 0), (1.7, 0.16, 0.17), colour='#e2b52c')
    y.add(car('compact', '#4d7f8f'), (-8.4, -7.2, YARD))
    y.add(car('pickup', '#a8563c'), (8.4, -7.2, YARD))
    y.add(cabinet('fridge', 2.4, 1.8, 0.8, '#d6e4ea'), (11.2, y0 - 0.45, YARD + 0.05))
    y.add(cash_machine(), (-11.8, y0 - 0.42, YARD + 0.05))
    y.add(totem('shop', high=8, colour=navy), (-17.5, -14.5, 0), 20)
    y.add(bin_box(), (16.5, 9, YARD), 90)
    green_edge(s, -15.6, -7.4, -16.0, 1)
    green_edge(s, 7.4, 19.4, -16.0, 2)
    for u, v, turn, name in ((5.2, y0 - 0.5, 0, 'news_box_red'), (5.9, y0 - 0.5, 0, 'news_box_blue'), (-5.5, y0 - 0.6, 0, 'bin'), (-17.6, 2.0, 90, 'bikes'), (17.2, 1.4, 90, 'sedan_silver')):
        world.prop(name, *s.at(u, v, YARD + (0.05 if v < 0 and v > -4 else 0)), s.turn + turn)
    y.add(planter(4, 0.9), (17, -4, 0), 90)
    s.mark('shop_247', -7.9, 2.6, 270)
    s.mark('atm.shop', -11.8, y0 - 1.6, 0, YARD + 0.05)
    s.lamp(-5, 5, H, '#f2f4ff')
    s.lamp(6, 5, H, '#f2f4ff')
    s.camera('shop_night', (10, -20, 1.7), (-2, 0, 2.8), 20)
    lighten(s.yard), lighten(s.inside)
    s.finish(box(x0, y0, x1, y1), '#8f86c9')


def club(world):
    s = Site(world, 'club', 'Tideglass beach club')
    m, i = s.shell, s.inside
    teal, coral, white = '#0e7f8b', '#e8795a', ('pl_stucco', '#f6f1e6')
    paint = ('pl_stucco', '#f4ecdd', '#7fb5b5')
    s.pave(box(-24, -20, 24, 20), '#c9bda6')
    s.approach(-7, 7, colour='#cdbf9f')
    x0, y0, x1, y1, H = -18, -2, 18, 17, 3.8
    # --- streamlined white house: rounded corners, teal bands, a mast
    gaps = [(2, 7.5, FLOOR, 2.9, 'open'), (9, 14.5, FLOOR, 2.9, 'open'), (16.2, 19.8, FLOOR, 2.9, 'open'), (21.5, 27, FLOOR, 2.9, 'open'), (28.5, 34, FLOOR, 2.9, 'open')]
    shell(m, x0, y0, x1, y1, 5.0, out=white, inn=paint, ceiling=H, frame=teal, front=gaps, back=[door(5, 1.6)],
          left=row(2, 17, 3, 1.8, 1.0, 2.7), right=row(2, 17, 3, 1.8, 1.0, 2.7))
    flat_roof(m, box(x0, y0, x1, y1), 5.0, 0.8, white)
    rounded = box(x0 + 3, y0 - 0.6, x1 - 3, y1 - 3).buffer(3.4, quad_segs=5)
    for z0, z1, c in ((3.25, 3.6, '#fbf7ec'), (4.45, 4.6, teal), (4.75, 4.9, teal), (5.05, 5.2, teal)):
        lip = rounded if z0 < 4 else box(x0, y0, x1, y1).buffer(0.08, join_style='mitre')
        m.prism('plain', lip.difference(box(x0 + 0.1, y0 + 0.1, x1 - 0.1, y1 - 0.1)), z0, z1, 'plain', c, c, NOCOL, bottom=True)
    tower = Point(0, 0.8).buffer(2.4, quad_segs=5).union(box(-2.4, 0.8, 2.4, 3))
    m.prism('pl_stucco', tower, 5.0, 9.4, 'pl_stucco', '#f6f1e6', '#f6f1e6', grade=(0.85, 1))
    for z in (6.0, 6.5, 8.9):
        m.prism('plain', tower.buffer(0.12).difference(tower.buffer(-0.1)), z, z + 0.16, 'plain', teal, teal, NOCOL)
    m.tube('plain', [(0, 1, 9.4), (0, 1, 14)], [0.12, 0.03], 6, '#f6f1e6')
    sign(m, 'club', 0, -1.9, 7.7, 6.6, back=teal)
    # --- bar on the left, floor in the middle, sofas on the right
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, b, H, ('pl_wood', '#a9977f'), ('pl_wood', '#8d8172'), lamps=None)
    for v in (2.5, 7.5, 12.5):
        i.box('pl_wood', (0, v, H - 0.35), (35.2, 0.3, 0.36), colour='#7f7262', role=NOCOL, faces='nsb', grade=(0.8, 0.6))
    i.add(counter(9, teal, '#f3e6cb', high=1.1), (-11, 8, FLOOR), -90 + 180)
    i.add(wall_shelf(9, 'bottles', 2.3, '#5a4a3c'), (x0 + 0.58, 8, FLOOR), 90)
    sign(i, 'bar', -11, 8, 3.2, 2.2, 90, back=teal)
    for k in range(7):
        i.add(stool(coral), (-9.9, 4.6 + k * 1.15, FLOOR))
        i.tube('plain', [(-11, 4.6 + k * 1.15, H), (-11, 4.6 + k * 1.15, 2.6)], 0.015, 3, DARK)
        i.tube('plain', [(-11, 4.6 + k * 1.15, 2.3), (-11, 4.6 + k * 1.15, 2.4), (-11, 4.6 + k * 1.15, 2.6)], [0.17, 0.2, 0.05], 7, '#ffe6b0')
    poster(i, 'menu', x0 + 0.34, 14.2, 2.0, 1.0, 90)
    glow = ('#2fa3a8', '#e8795a', '#f2c14e', '#8e6bb0', '#3c74a8', '#e7dfcf')
    r = np.random.default_rng(5)
    for u in range(9):                              # the lit dance floor
        for v in range(8):
            i.poly('plain', box(-4.5 + u + 0.03, 5 + v + 0.03, -3.5 + u - 0.03, 6 + v - 0.03), FLOOR + 0.03, glow[r.integers(6)], NOCOL)
    i.box('pl_stucco', (0, 15.0, 0), (7, 3.2, FLOOR + 0.3), colour='#3a4148', grade=(0.6, 1))
    i.add(counter(3.2, '#20262b', teal), (0, 14.4, FLOOR + 0.3))
    for x in (-0.8, 0.8):
        cylinder(i, 'plain', x, 14.4, FLOOR + 1.36, FLOOR + 1.42, 0.3, '#cfd3d5', NOCOL)
    for x in (-3.0, 3.0):
        i.box('plain', (x, 15.2, FLOOR + 0.3), (0.9, 0.8, 2.0), colour='#1b1e21')
        for z in (0.8, 1.6):
            part = Mesh().prism('plain', Point(0, 0).buffer(0.32, quad_segs=3), 0, 0.03, 'plain', '#565c60', '#6b7378', NOCOL)
            for (ro, ma), chunks in part.parts.items():
                for p, uv, c in chunks:
                    i.tris(ma, np.column_stack([p[:, 0] + x, 14.78 - p[:, 2], p[:, 1] + FLOOR + 0.3 + z - 0.1]), uv, c, ro)
    i.box('plain', (0, b - 0.06, 0.9), (9.4, 0.1, 2.5), colour='#20262b', role=NOCOL)
    sign(i, 'club', 0, b - 0.14, 2.75, 5.2, back=teal)
    for k in range(9):                              # slim lit bars round the stage and along the beams
        i.box('plain', (-4.4 + k * 1.1, b - 0.14, 0.5), (0.07, 0.05, 1.7), colour=glow[k % 5], role=NOCOL)
    for v, c in ((2.5, '#ff9f8a'), (7.5, '#c79bff'), (12.5, '#7fd9d9')):
        i.box('plain', (0, v - 0.17, H - 0.4), (30, 0.05, 0.07), colour=c, role=NOCOL)
    for x in (-6.4, 6.4):                           # round columns at the corners of the floor
        for v in (4.4, 13.4):
            cylinder(i, 'pl_stucco', x, v, FLOOR, H, 0.32, '#f4ecdd')
            cylinder(i, 'plain', x, v, FLOOR + 1.1, FLOOR + 1.35, 0.35, teal, NOCOL)
    for k, (x, v) in enumerate(((-5.6, 1.3), (5.6, 1.3), (9.2, 3.2), (-6.6, 9), (8.9, 9.2), (9.2, 14.2))):     # high tables to lean on
        i.add(round_table('#f3e6cb', 1.05, 3, (coral, teal)[k % 2]), (x, v, FLOOR), k * 40)
        cylinder(i, 'plain', x, v, FLOOR + 1.06, FLOOR + 1.2, 0.07, '#ffe6b0', NOCOL)
    i.poly('plain', box(-1.7, -1.5, 1.7, 4.4), FLOOR + 0.025, '#8f4a4a', NOCOL)          # a runner from the door to the floor
    for x in (-1.95, 1.95):
        for v in (0.6, 2.4, 4.2):
            cylinder(i, 'plain', x, v, FLOOR, FLOOR + 1.0, 0.05, '#d9b45a', NOCOL)
        i.tube('plain', [(x, 0.6 + 1.8 * q, FLOOR + 0.92 - 0.22 * abs(math.sin(math.pi * q))) for q in np.linspace(0, 2, 9)], 0.03, 4, '#8f2f3a')
    ball = [(0, 9, H - 0.55 + 0.42 * math.cos(t)) for t in np.linspace(0.15, 3.0, 7)]
    i.tube('plain', ball, [0.42 * math.sin(t) for t in np.linspace(0.15, 3.0, 7)], 10, '#dfe9ec')
    for v in (3.2, 7.4, 11.6):
        i.add(sofa(coral if v != 7.4 else '#2f8f96', 2.6), (x1 - 0.8, v + 1, FLOOR), -90)
        i.add(round_table('#f3e6cb', 0.7, 0), (14.8, v + 1, FLOOR))
        i.add(sofa('#2f8f96' if v != 7.4 else coral, 1.9), (12.6, v + 1, FLOOR), 90)
        poster(i, f'art{int(v) % 4}', x1 - 0.33, v + 3.1, 2.1, 1.1, -90)
    for x, v in ((x1 - 0.9, 0), (-13.5, 15.8), (6, 15.8), (x0 + 1, 0)):
        i.add(plant(2.1, '#e8795a'), (x, v, FLOOR))
    # --- terrace on boards towards the sea
    y = s.yard
    deck = box(-22, -18.5, 22, y0)
    sheet(y, deck, FLOOR, ('pl_wood', '#bba98e'))
    y.prism('pl_wood', deck, -0.3, FLOOR, None, '#8d7d68')
    for a_, b_ in ((-21.9, -4.2), (4.2, 21.9)):     # low glass balustrade, open in the middle
        y.box('plain', ((a_ + b_) / 2, -18.4, FLOOR), (b_ - a_, 0.1, 1.0), role=COL)
        y.wall('plain_glass', (a_, -18.4), (b_, -18.4), FLOOR + 0.1, FLOOR + 1.0, colour=(0.55, 0.8, 0.82, 0.25), role=NOCOL)
        y.box('plain', ((a_ + b_) / 2, -18.4, FLOOR + 1.0), (b_ - a_, 0.09, 0.06), colour='#f6f1e6', role=NOCOL)
        for x in np.linspace(a_, b_, 9):
            y.box('plain', (x, -18.4, FLOOR), (0.06, 0.08, 1.0), colour='#f6f1e6', role=NOCOL)
    for k, x in enumerate((-18, -12.5, -7, 7, 12.5, 18)):
        y.add(umbrella((coral, teal, '#e6b23e')[k % 3]), (x, -13.8, FLOOR))
        y.add(lounger(), (x - 0.95, -14.6, FLOOR), 180)
        y.add(lounger(), (x + 0.95, -14.6, FLOOR), 180)
    for k, x in enumerate((-16, -9.5, 9.5, 16)):
        y.add(round_table('#f3e6cb', 0.75, 4, (coral, teal)[k % 2]), (x, -7.6, FLOOR))
        y.add(umbrella((teal, coral)[k % 2]), (x, -7.6, FLOOR))
    for x in (-20, -10, 0, 10, 20):                 # bulbs on strings from the house to poles
        y.tube('plain', [(x, -17.8, 0), (x, -17.8, 3.8)], 0.05, 5, '#f6f1e6')
        y.tube('plain', [(x, -17.8 + t * 15.2, 3.75 - 0.7 * math.sin(math.pi * t)) for t in np.linspace(0, 1, 7)], 0.012, 3, DARK)
        for t in np.linspace(0.06, 0.94, 11):
            c = (x, -17.8 + t * 15.2, 3.62 - 0.7 * math.sin(math.pi * t))
            y.box('plain', c, (0.1, 0.1, 0.13), 45, '#ffe9b0', NOCOL)
    for x in (-23, 23):
        y.add(planter(8, 1.0), (x, 4, 0), 90)
    s.world.markers['bar.club'] = (*s.at(-9.2, 8, FLOOR), (270 - s.turn) % 360)
    for u, v, c in ((-10, 8, '#ffd08a'), (0, 9, '#c79bff'), (13, 8, '#ff9f8a'), (-10, -9, '#ffd9a0'), (10, -9, '#ffd9a0')):
        s.lamp(u, v, H if v > 0 else 3.4, c, 12)
    s.camera('club_terrace', (-19, -24, 2.0), (4, -2, 3.6), 18)
    lighten(s.yard), lighten(s.inside)
    s.finish(box(x0, y0, x1, y1), '#8fc7c6')


def mechanic(world):
    s = Site(world, 'mechanic', 'Torque & Sons')
    m, i = s.shell, s.inside
    orange, tin = '#c8481f', ('pl_metal', '#c9c2b2')
    paint = ('pl_stucco', '#ece6d8', '#a7a49b')
    inner = functools.partial(partition, i, finish=paint, back=paint)
    s.pave(box(-42, -35, 42, 35), '#95928b')
    s.approach(-26, -2, colour='#95928b')
    x0, y0, x1, y1, H = -32, -6, 4, 14, 5.2
    gates = [(1.4 + k * 9, 7.4 + k * 9, FLOOR, 4.2, 'roller') for k in range(3)]
    shell(m, x0, y0, x1, y1, 6.0, out=tin, inn=paint, ceiling=None, frame=orange, foot=('pl_brick', '#ffffff', 1.2),
          front=[*gates, door(31.5, 1.6), (33, 35.2, 1.0, 2.6, 'window')], back=row(2, 34, 6, 3.0, 3.0, 4.6), left=row(3, 17, 3, 2.6, 3.0, 4.6))
    # saw-tooth roof with north lights
    for k in range(4):
        a, b = x0 + k * 9, x0 + (k + 1) * 9
        slope(m, 'pl_metal', [(a, y0 - 0.5, 5.95), (a, y1 + 0.5, 5.95), (b, y1 + 0.5, 8.4), (b, y0 - 0.5, 8.4)], '#a9aca6')
        picture(m, GOODS, 'glass0', (b, y0), (b, y1), 6.3, 8.2)
        m.box('plain', (b, (y0 + y1) / 2, 8.3), (0.3, y1 - y0 + 1, 0.2), colour=orange, role=NOCOL)
        m.box('plain', (b, (y0 + y1) / 2, 5.9), (0.3, y1 - y0 + 1, 0.42), colour=orange, role=NOCOL)
        for v in (y0, y1):
            m.tris('pl_metal', [(a, v, 5.95), (b, v, 5.95), (b, v, 8.4)], [(0, 0), (4.5, 0), (4.5, -1.2)], '#c9c2b2')
    m.box('plain', (-14, y0 - 0.25, 4.45), (36.2, 0.35, 1.35), colour=orange, role=NOCOL)
    sign(m, 'mechanic', -14, y0 - 0.5, 5.3, 13, back=orange)
    for k in (0, 1, 2):                             # bay numbers between the gates
        poster(m, '123'[k], x0 + 8.4 + k * 9, y0 - 0.06, 3.2, 0.9, atlas=SIGNS)
    # --- workshop: two lifts, a pit, benches; the office at the right end
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, -5, b, 5.7, ('pl_concrete', '#a09d95'), None)
    room(i, -5, a, x1 - 0.3, 4, 3.2, ('pl_tile', '#bcb5a6'), lamps=(1, 2))
    room(i, -5, 4, x1 - 0.3, b, 3.2, ('pl_tile', '#bcb5a6'), lamps=(1, 2))
    inner((-5, a), (-5, b), 6.0, [(1.5, 6, 1.0, 2.6, 'shop'), door(8, 1.6), door(14.5, 1.6)])
    inner((-5, 4), (x1 - 0.3, 4), 3.2)
    for k in range(9):
        i.box('plain', (-18.4, y0 + 2 + k * 2.1, 5.5), (26, 0.14, 0.35), colour='#8b8f90', role=NOCOL, faces='nsb')
    for x in (-27.6, -18.6, -9.6):
        i.box('plain', (x, 2, 5.0), (0.35, 8, 0.1), colour='#fffff4', role=NOCOL)
        for d in (-3.6, 3.6):
            i.poly('plain', box(x + d - 0.06, a, x + d + 0.06, 10), FLOOR + MARK, '#e2b52c', NOCOL)
    i.add(car_lift(1.75), (-27.6, 4, FLOOR))
    i.add(car_lift(0.25), (-18.6, 4, FLOOR))
    # the pit is boarded over with grating, dark below, so nobody falls into the ground
    i.poly('plain', box(-10.4, -1, -8.8, 7.5), FLOOR + 0.02, '#17191b', NOCOL)
    i.prism('plain', ring(box(-10.4, -1, -8.8, 7.5), 0.14, 0), FLOOR, FLOOR + 0.05, 'plain', '#e2b52c', '#e2b52c', NOCOL)
    for k in range(27):
        i.box('plain', (-9.6, -0.8 + k * 0.32, FLOOR + 0.02), (1.6, 0.05, 0.03), colour='#6d7478', role=NOCOL, faces='nst')
    i.add(car('pickup', '#8c4a34'), (-9.6, 3.2, FLOOR + 0.04), 0)
    for x in (-28, -19, -9.5):
        i.add(workbench(4.5), (x, b - 0.5, FLOOR))
    for k in range(3):
        i.add(tyres(5), (x0 + 0.8, -4.5 + k * 0.8, FLOOR))
        i.add(tyres(3 + k), (-23.1, 11.8 - k * 0.8, FLOOR))
    for x, c in ((-14.1, '#3c6f8a'), (-13.4, '#a8432f'), (-14.1 + 0.3, '#3c6f8a')):
        i.tube('plain', [(x, 11.6 if x < -13.9 else 12.2, FLOOR), (x, 11.6 if x < -13.9 else 12.2, FLOOR + 0.9)], 0.29, 10, c)
    i.add(cabinet('lockers', 3.2, 2.0), (0.5, b - 0.35, FLOOR))
    i.add(table(1.6, 0.9), (-0.6, 8.8, FLOOR))
    for v, t in ((8.0, 180), (9.7, 0)):
        i.add(chair('#a8432f'), (-0.6, v, FLOOR), t)
    i.add(counter(3.2, orange, DARK), (-0.6, 0.4, FLOOR))
    i.add(desk(), (-0.8, 2.3, FLOOR), 180)
    i.add(chairs(3, '#a8432f'), (3.2, -2.6, FLOOR), -90)
    poster(i, 'notices', 3.66, 1.6, 1.9, 1.5, -90)
    poster(i, 'art0', -0.6, 3.9, 2.1, 1.0)
    poster(i, 'tools', x0 + 0.33, 6, 2.4, 3.0, 90)
    # --- yard
    y = s.yard
    fence(y, [(4.2, 13.8), (41.6, 13.8), (41.6, 34.6), (-41.6, 34.6), (-41.6, 13.8), (-32, 13.8)], 2.2)
    stalls(y, 12, -6, 9)
    for x, kind, paint_, t in ((13.4, 'sedan', '#7c8a90', 0), (19.0, 'suv', '#8c6a4a', 0), (30.2, 'compact', '#5c7f6a', 4)):
        y.add(car(kind, paint_), (x, -3.6, YARD), t)
    for x, v, name, t in ((-34, 26, 'wo_wreck_hood', 70), (-27, 28, 'hatchback_grey', 100), (-20, 27, 'pickup_white', 85)):
        world.prop(name, *s.at(x, v, YARD), s.turn + t)
    for k in range(12):
        y.add(tyres(3 + k * 5 % 4), (6 + (k % 6) * 0.8, 31.5 + (k // 6) * 0.85, YARD))
    y.add(totem('mechanic', high=7.5, colour=orange), (8.5, -31, 0))
    y.poly('pl_concrete', box(-32, -29, 5, -8.4), YARD + 0.02, '#85827b', NOCOL, cell=8)      # oily tarmac with a lane to each bay
    for k in range(3):
        for e in (-3, 3):
            y.poly('plain', box(-27.6 + 9 * k + e - 0.06, -19, -27.6 + 9 * k + e + 0.06, -8.6), YARD + 0.045, '#e2b52c', NOCOL)
    green_edge(s, -41, -27.6, -33.8, 5)
    green_edge(s, 13, 27, -33.8, 6)
    green_edge(s, 28.5, 41, -33.8, 7, None)
    stalls(y, -41.6 + 5.2, -26, 6, 90)
    for name, u, v, turn in (('pickup_grey', -39, -24.4, 90), ('sedan_navy', -39, -13.4, 90), ('hatchback_red', 0.6, -12.5, 170), ('suv_sand', 27.4, -3.4, 180), ('van_silver', 36.0, -3.4, 0),
                             ('wo_wreck_hood', -9.6, -13.6, 95), ('wo_tyres', -33.6, -7.4, 0), ('wo_tyres', -34.5, -7.6, 0), ('wo_tyres', -34.0, -8.4, 30), ('wo_drum_blue', 5.2, -7, 0), ('wo_drum_rust', 5.9, -7.3, 0)):
        world.prop(name, *s.at(u, v, YARD), s.turn + turn)
    y.add(bin_box('#5b6a4a'), (8, 11, YARD))
    for k in range(4):
        y.add(bollard(), (-31.6 + k * 9, -7.0, YARD))
    wear(s, [(-14, -34), (-15, -24), (-20, -16), (-27, -9)], [(-13, -34), (-13.5, -22), (-18, -8.8)], [(-12, -34), (-10, -20), (-9.6, -8.8)], [(-8, -33), (0, -20), (14, -14), (36, -14)], [(39, -10), (26, -17), (8, -18), (-2, -33)])
    s.mark('duty.mechanic', -0.6, -1.0)
    s.mark('mechanic.workshop', -14.2, -2.5)
    s.mark('mechanic.vehicle', 26, -16, 90, YARD)
    for u, v, h in ((-27, 2, 5.4), (-18, 2, 5.4), (-9.6, 2, 5.4), (-0.6, -2, 3.2), (24, -8, 5)):
        s.lamp(u, v, h, '#fff0d4', 12)
    s.camera('mechanic_bays', (-2, -27, 1.8), (-18, -2, 3.2), 16)
    lighten(s.yard), lighten(s.inside)
    s.finish(box(x0, y0, x1, y1), '#d08a63')


def courier(world):
    s = Site(world, 'courier', 'Swiftgull depot')
    m, i = s.shell, s.inside
    red, tin = '#c4302b', ('pl_metal', '#e3e2dc')
    paint = ('pl_stucco', '#eeebe2', '#b9b6ad')
    inner = functools.partial(partition, i, finish=paint, back=paint)
    s.pave(box(-48, -38, 48, 38), '#9c9a96')
    s.approach(-8, 8, colour='#9c9a96')
    s.approach(4, 16, 'left', '#9c9a96')
    x0, y0, x1, y1, H = -30, -4, 26, 24, 7.0
    docks = [(3 + k * 7.6, 7.4 + k * 7.6, FLOOR, 4.0, 'roller') for k in range(5)]
    shell(m, x0, y0, x1, y1, 7.6, out=tin, inn=paint, ceiling=None, frame=red, foot=('pl_concrete', '#b5b0a6', 1.0),
          front=docks, back=[*row(2, 54, 9, 3.0, 4.8, 6.2), door(4, 1.6)], left=row(2, 26, 4, 3.0, 4.8, 6.2), right=row(12, 26, 2, 3.0, 4.8, 6.2))
    hip_roof(m, x0, y0, x1, y1, 7.6, 2.6, 0.5, 'pl_metal', '#b9bdb9', True, '#8b9092')
    for x in (x0, x1):
        m.tris('pl_metal', [(x, y0, 7.6), (x, y1, 7.6), (x, (y0 + y1) / 2, 10.1)], [(0, 0), (14, 0), (7, -1.2)], '#e3e2dc')
    m.box('plain', (-2, y0 - 0.1, 5.4), (56.3, 0.2, 2.0), colour=red, role=NOCOL)
    sign(m, 'courier', -2, y0 - 0.32, 6.4, 14, back='#f0f1ee')
    for k in range(5):                              # dock canopies, bumpers, hazard strips
        c = x0 + 5.2 + k * 7.6
        m.box('plain', (c, y0 - 1.0, 4.35), (5.4, 2.0, 0.16), colour='#d8dcda', role=NOCOL)
        for d in (-2.5, 2.5):
            m.box('plain', (c + d, y0 - 0.15, 0), (0.3, 0.3, 1.1), colour='#e2b52c')
        s.yard.quad(SIGNS.name, (c - 2.2, y0 - 0.6, YARD + MARK), (c + 2.2, y0 - 0.6, YARD + MARK), (c + 2.2, y0 - 0.1, YARD + MARK), (c - 2.2, y0 - 0.1, YARD + MARK),
                    SIGNS.uv('stripes'), role=NOCOL)
        for d in (-3.0, 3.0):
            s.yard.poly('plain', box(c + d - 0.06, -18, c + d + 0.06, y0 - 0.7), YARD + MARK, '#f0ece0', NOCOL)
    # --- customer office, a glass box on the corner
    ox0, ox1, oy0, oy1 = 26, 38, -6, 8
    shell(m, ox0, oy0, ox1, oy1, 4.0, out=('pl_stucco', '#f3f1ea'), inn=paint, ceiling=3.3, frame=red,
          front=[(0.6, 7.0, 0.5, 2.9, 'shop'), door(9, 1.8, 2.6, 'double'), (10.3, 11.6, 0.5, 2.9, 'shop')], right=[(1, 9, 0.5, 2.9, 'shop')])
    flat_roof(m, box(ox0, oy0, ox1, oy1), 4.0, 0.5, ('pl_stucco', '#c4302b'))
    sign(m, 'parcels', 32, oy0 - 0.1, 3.5, 4.2, back=red)
    # --- halls
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, b, 7.5, ('pl_concrete', '#aaa79f'), None)
    room(i, ox0 + 0.3, oy0 + 0.3, ox1 - 0.3, oy1 - 0.3, 3.3, ('pl_tile', '#d3cec2'), lamps=(2, 3))
    for k in range(7):                              # roof trusses and lights
        x = x0 + 4 + k * 8
        i.box('plain', (x, (y0 + y1) / 2, 7.0), (0.2, y1 - y0 - 0.8, 0.35), colour='#8b9092', role=NOCOL, faces='ewb')
        i.box('plain', (x + 3.4, 8, 6.7), (0.4, 9, 0.1), colour='#fffff4', role=NOCOL)
    for k in range(4):
        i.add(rack(16, 40 + k, 4, 4.6), (-18.6, 10.4 + k * 3.7, FLOOR))
        i.add(rack(14, 60 + k, 4, 4.6), (1.8, 10.4 + k * 3.7, FLOOR))
    # sorting belt from the docks to the racks
    i.box('plain', (-4, 5.2, FLOOR), (34, 1.1, 0.8), role=COL)
    i.box('plain', (-4, 5.2, FLOOR + 0.62), (34, 1.0, 0.12), colour='#2a2d30', role=NOCOL)
    for s_ in (-0.55, 0.55):
        i.box('plain', (-4, 5.2 + s_, FLOOR + 0.58), (34, 0.08, 0.28), colour=red, role=NOCOL)
    r = np.random.default_rng(3)
    for k in range(12):
        i.box('plain', (-20 + k * 2.9, 5.2, FLOOR), (0.12, 0.9, 0.62), colour='#7b8286', role=NOCOL)
        if r.random() < 0.8:
            parcel(i, -19.4 + k * 2.9, 5.2, FLOOR + 0.74, r.uniform(0.4, 0.8), r.uniform(0.4, 0.7), r.uniform(0.25, 0.5), r.uniform(-25, 25))
    for k in range(5):
        i.add(pallet(k, 1.0 + 0.2 * (k % 3)), (-28.6 + k * 7.6, 1.6, FLOOR), 5 * k)
    i.add(counter(5, '#e9e5da', red), (31.0, 1.4, FLOOR))
    i.add(desk(), (30, 3.4, FLOOR), 180)
    i.add(desk(), (33, 3.4, FLOOR), 180)
    i.add(wall_shelf(6, 'shelf_b', 2.2), (31.5, oy1 - 0.55, FLOOR))
    i.add(chairs(3, red), (27.0, -3.5, FLOOR), 90)
    i.add(plant(1.8), (37.2, -5, FLOOR))
    poster(i, 'map', 26.34, 0.6, 1.9, 2.2, 90)
    # --- yard: stalls for vans, containers
    y = s.yard
    stalls(y, -42, -36.4, 12, 0, 3.2, 6)
    stalls(y, 14, -36.4, 9, 0, 3.2, 6)
    for x, paint_ in ((-40.4, '#ecebe4'), (-34, '#ecebe4'), (15.6, '#c4302b')):
        y.add(car('suv' if paint_ != '#c4302b' else 'pickup', paint_), (x, -33.6, YARD))
    for k, (x, v, c) in enumerate(((-41, 18, '#a8512f'), (-41, 25.5, '#2f6a7a'), (-37.6, 31, '#8a8f3f'))):
        y.box('pl_metal', (x, v, 0), (2.4, 6.1, 2.6) if k < 2 else (12, 2.4, 2.6), colour=c, grade=(0.6, 1))
    for k, name in ((3, 'van_white'), (4, 'van_white'), (7, 'van_silver'), (10, 'van_white')):
        world.prop(name, *s.at(-40.4 + 3.2 * k, -33.4, YARD), s.turn + 180 * (k % 2))
    for u in (-44.8, -3.9, 13.4, 45):
        world.prop('fan_palm', *s.at(u, -35.6, YARD), u * 9, 0.85)
    y.add(pallet(9), (29.2, 10.5, YARD))
    y.add(pallet(10, 0.9), (31, 10.7, YARD), 12)
    y.add(totem('courier', high=8, colour=red), (17.2, -36.8, 0))
    y.add(bin_box('#5b6a4a'), (36, 12, YARD))
    fence(y, [(47.6, -37.6), (47.6, 37.6), (-47.6, 37.6), (-47.6, 17)], 2.2)
    wear(s, [(-2, -37), (-3, -24), (-14, -14), (-22, -4)], [(2, -37), (0, -22), (-8, -12), (-12, -4)], [(4, -37), (4, -22), (18, -18), (42, -18)], [(-44, -20), (-24, -21), (-6, -24), (1, -36)])
    s.mark('duty.courier', 31, 0.2)
    s.mark('courier.pickup', x0 + 5.2 + 7.6, y0 - 3.4, 0, YARD)
    for u, v, h in ((-20, 2, 6.5), (4, 2, 6.5), (32, 0, 3.3), (-10, -10, 6)):
        s.lamp(u, v, h, '#fff2dc', 12)
    s.camera('courier_docks', (24, -28, 1.8), (-8, -2, 4), 10)
    lighten(s.yard), lighten(s.inside)
    s.finish([box(x0, y0, x1, y1), box(ox0, oy0, ox1, oy1)], '#cfcac0')


def taxi(world):
    s = Site(world, 'taxi', 'Sunline Cabs')
    m, i = s.shell, s.inside
    yellow, black = '#ffc81f', '#1c1c1e'
    paint = ('pl_stucco', '#f3eddc', '#d8b55c')
    inner = functools.partial(partition, i, finish=paint, back=paint)
    s.pave(box(-35, -30, 35, 30), '#a09c94')
    s.approach(-31, -19, colour='#a09c94')
    s.approach(12, 24, colour='#a09c94')
    x0, y0, x1, y1, H = -11, -10, 9, 6, 3.3
    s.yard.box('pl_concrete', (-1, y0 - 1.2, -0.4), (22, 2.4, 0.4 + YARD + 0.06), colour='#bdb8ac')
    shell(m, x0, y0, x1, y1, 5.0, out=('pl_stucco', '#f4e3b0'), inn=paint, ceiling=H, frame=black, foot=('pl_brick', '#ffffff', 0.8),
          front=[(1, 7.6, 0.8, 2.8, 'shop'), door(10, 1.8, 2.6, 'double'), (12.4, 19, 0.8, 2.8, 'shop')],
          left=row(1, 15, 3, 1.8, 1.0, 2.7), right=[door(3, 1.6), *row(6, 15, 2, 1.8, 1.0, 2.7)], back=row(2, 18, 3, 1.6, 1.4, 2.7))
    flat_roof(m, box(x0, y0, x1, y1), 5.0, 0.6, ('pl_stucco', '#f4e3b0'))
    # chequered band all round, and a fin sign on the roof corner
    band = box(x0, y0, x1, y1).buffer(0.07, join_style='mitre').exterior.coords
    for p, q in zip(band, list(band)[1:]):
        line = Line(p, q) if Polygon(band).exterior.is_ccw else Line(q, p)
        n = round(line.length / 4)
        for k in range(n):
            picture(m, SIGNS, 'checker', line.at(line.length * k / n, 0, 0)[:2], line.at(line.length * (k + 1) / n, 0, 0)[:2], 3.2, 3.72)
    sign(m, 'taxi', -1, y0 - 0.15, 4.42, 8.6, back=black)
    m.box('plain', (7.6, y0 + 0.5, 5.0), (0.5, 2.4, 6.2), colour=yellow, role=NOCOL, grade=(0.8, 1))
    for turn, x in ((90, 7.88), (-90, 7.32)):
        for k in range(4):
            poster(m, 'checker', x, y0 + 0.5, 10.4 - k * 1.5, 2.2, turn, SIGNS)
    m.box('plain', (7.6, y0 + 0.5, 11.2), (0.9, 2.8, 0.2), colour=black, role=NOCOL)
    m.add(roof_unit(2), (-5, 1, 5.0))
    # --- office: dispatch desk, waiting bench, drivers' room
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, -1.5, H, ('pl_tile', '#cfc6b2'), lamps=(4, 2))
    room(i, x0 + 0.3, -1.5, x1 - 0.3, b, H, ('pl_wood', '#a39282'), lamps=(4, 2))
    inner((x0 + 0.3, -1.5), (x1 - 0.3, -1.5), H, [(1.5, 7, 1.05, 2.5, 'shop'), door(16, 1.6)])
    i.add(counter(5.4, yellow, black), (-6.4, -4.2, FLOOR))
    for x in (-7.8, -5.0):
        i.add(desk(), (x, -2.55, FLOOR), 180)
    poster(i, 'map', x0 + 0.33, -5, 2.0, 2.4, 90)
    i.add(chairs(4, '#3a3a3c'), (4.8, -9.1, FLOOR), 180)
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (1.6, -2.1, FLOOR))
    i.add(plant(1.7, yellow), (8.1, -8.9, FLOOR))
    poster(i, 'notices', 3.4, -1.6, 1.9, 1.3)
    i.add(cabinet('lockers', 5, 2.0), (-7.8, b - 0.35, FLOOR))
    i.add(table(2.4, 1.0), (-1.2, 2.2, FLOOR))
    for x in (-1.9, -0.6):
        i.add(chair('#3a3a3c'), (x, 1.3, FLOOR), 180)
        i.add(chair('#3a3a3c'), (x, 3.1, FLOOR))
    i.add(sofa('#7a6a52', 2.4), (8.1, 2.6, FLOOR), -90)
    i.add(counter(3, OAK, DARK), (4, b - 0.45, FLOOR))
    poster(i, 'art0', 5.6, b - 0.03, 2.1, 1.0)
    for k in range(18):                             # the cabs' chequer runs across the floor and along the desk
        for j in range(2):
            i.poly('plain', box(x0 + 0.5 + k, -7.4 + j, x0 + 1.5 + k, -6.4 + j), FLOOR + 0.02, yellow if (k + j) % 2 else black, NOCOL)
    for x in (-8.4, -6.4, -4.4):
        i.tube('plain', [(x, -4.2, H), (x, -4.2, 2.55)], 0.015, 3, DARK)
        i.tube('plain', [(x, -4.2, 2.2), (x, -4.2, 2.32), (x, -4.2, 2.55)], [0.22, 0.24, 0.05], 8, yellow)
    i.box('plain', (-4.6, -1.66, 2.62), (5.4, 0.06, 0.55), colour=black, role=NOCOL)     # board of cabs out on the road
    for k in range(8):
        i.box('plain', (-6.9 + k * 0.66, -1.71, 2.7), (0.5, 0.03, 0.38), colour=('#f4f1e6', yellow, '#7fb58a')[k * 5 % 3], role=NOCOL)
    poster(i, 'art1', x1 - 0.33, -4.6, 2.0, 1.4, -90)
    i.add(round_table('#f3eddc', 0.45, 0), (4.8, -7.7, FLOOR))
    # --- the rank: a long shelter over the cabs, wash bay behind
    y = s.yard
    y.prism('plain', box(12, -20, 31, -13.4), 3.3, 3.6, 'plain', yellow, yellow, SOLID, bottom=True)
    y.prism('plain', ring(box(12, -20, 31, -13.4), 0.04, 0.05), 3.24, 3.42, None, black, role=NOCOL)
    for x in (13, 21.5, 30):
        y.box('plain', (x, -13.8, -0.4), (0.22, 0.22, 3.7), colour=black)
    sign(y, 'taxi', 21.5, -20.1, 3.75, 5.0, back=black)
    y.box('pl_concrete', (21.5, -13.2, -0.3), (19, 2.0, 0.3 + YARD + 0.1), colour='#bdb8ac')
    for x in (16.8, 26):
        y.add(bench(), (x, -13.2, YARD + 0.1))
    for k in range(4):
        y.poly('plain', box(12 + k * 6.3 - 0.06, -19.6, 12 + k * 6.3 + 0.06, -14.6), YARD + MARK, '#e2b52c', NOCOL)
    y.add(car('taxi', '#f0b81e'), (28, -17.1, YARD), 90)
    y.add(car('taxi', '#f0b81e'), (-24, -13, YARD), 180)
    stalls(y, -33, 23.6, 10)
    stalls(y, 12, 23.6, 8)
    for x, v in ((-31.6, 26.2), (-26, 26.2), (13.4, 26.2)):
        y.add(car('taxi', '#f0b81e'), (x, v, YARD), 180)
    for x in (-33, -14):
        y.add(planter(3.4, 0.9), (x, -28.6, 0))
    y.add(planter(6, 0.9), (4, -28.6, 0))
    for u, v in ((-33, -24), (-33, 4), (33.4, -26), (33.4, 6)):
        world.prop('fan_palm', *s.at(u, v, YARD), u * 7, 0.9)
    y.add(totem('taxi', high=7, colour=black), (-14.5, -26, 0))
    y.add(cash_machine(), (-10.0, y0 - 0.45, YARD + 0.06))
    y.add(bin_box('#8a7a3a'), (0, 8, YARD))
    wear(s, [(-25, -29), (-24, -16), (-10, -13), (14, -13), (18, -29)], [(18, -29), (16, -8), (16, 14)], [(-26, -29), (-27, -10), (-26, 12)])
    s.mark('duty.taxi', 15.2, -17.1, 90, YARD)      # cabs appear on this very spot, so it is on the rank
    for k in range(4):
        s.mark(f'spawn.taxi_{k + 1}', -6.5 + 2.4 * k, -14.5, 180, YARD)
    s.mark('atm.taxi', -10.0, y0 - 1.6, 0, YARD + 0.06)
    for u, v, h in ((-1, -5, H), (0, 2, H), (21, -17, 3.2)):
        s.lamp(u, v, h, '#ffe2a8')
    s.camera('taxi_rank', (28, -36, 1.8), (2, -12, 3.6), 17)
    lighten(s.yard), lighten(s.inside)
    s.finish(box(x0, y0, x1, y1), '#f0c94f')


def fuel(world, key, title, brand, colour, second, prices, pitched):
    """A fuel station: canopy, four pumps on two islands, and a shop."""
    s = Site(world, key, title)
    m, i = s.shell, s.inside
    paint = ('pl_stucco', '#f4f0e4', second)
    W, D = s.w / 2, s.d / 2
    s.pave(box(-W, -D, W, D), '#b7b5b0')
    s.approach(-W + 4, -W + 16)
    s.approach(W - 16, W - 4)
    # --- shop at the back
    x0, y0, x1, y1, H = -13, 9, 9, 22, 3.2
    s.yard.box('pl_concrete', (-2, y0 - 1.0, -0.4), (23, 2.0, 0.4 + YARD + 0.05), colour='#c2bcae')
    out = ('pl_stucco', '#f1ead8') if pitched else ('pl_brick', '#ffffff')
    shell(m, x0, y0, x1, y1, 4.2, out=out, inn=paint, ceiling=H, frame='#2e3236', foot=('pl_stone', '#c9bda8', 0.6),
          front=[(0.8, 8.6, 0.7, 2.7, 'shop'), door(11, 2.0, 2.6, 'double'), (13.4, 21.2, 0.7, 2.7, 'shop')], back=[door(4, 1.6)],
          right=row(2, 11, 2, 1.8, 1.0, 2.6))
    if pitched:
        hip_roof(m, x0, y0, x1, y1, 4.2, 2.8, 0.8)
    else:
        flat_roof(m, box(x0, y0, x1, y1), 4.2, 0.7, out, cornice='#efe3c8')
        m.add(roof_unit(2), (3, 16, 4.2))
    m.box('plain', (-2, y0 - 0.25, 2.95), (22.3, 0.5, 0.95), colour=colour, role=NOCOL)
    sign(m, 'shop_word', -2, y0 - 0.55, 3.42, 3.4, back=colour)
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, x1 - 0.3, b, H, ('pl_tile', '#d6d2c8'), lamps=(4, 3))
    i.add(counter(4, colour, '#f4f0e4'), (4.8, 12.2, FLOOR), -90)
    i.add(cabinet('screen', 0.5, 0.4, 0.12, DARK), (4.8, 11.6, FLOOR + 1.06), -90)
    i.add(wall_shelf(4.6, 'bottles', 2.1), (x1 - 0.58, 12.4, FLOOR), -90)
    for k, v in enumerate((13.2, 16.2)):
        i.add(gondola(6.4, 'shelf_a' if k else 'shelf_b', 'shelf_b' if k else 'shelf_a'), (-6.6, v, FLOOR))
    i.add(cabinet('fridge', 10, 2.1, 0.8, '#3a4048'), (-7.4, b - 0.45, FLOOR))
    i.add(wall_shelf(6, 'shelf_a', 2.0), (x0 + 0.58, 14.6, FLOOR), 90)
    i.add(counter(2.0, '#d9d5cb', DARK), (7.7, b - 0.45, FLOOR))
    i.add(cabinet('bottles', 1.2, 0.6, 0.4), (7.7, b - 0.4, FLOOR + 1.05))
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (1.6, b - 0.5, FLOOR))
    # --- canopy over two islands
    y, high = s.yard, 5.2
    cx0, cx1, cy0, cy1 = -16, 14, -16, 0
    if pitched:                                     # a swept roadside canopy from the fifties
        side = Mesh()
        side.prism('pl_stucco', Polygon([(cy0, 6.6), (cy0, 6.2), (-7, high), (cy1, 5.5), (cy1, 5.9), (-7, high + 0.45)]), 0, cx1 - cx0, 'pl_stucco',
                   '#f6f1e4', '#f6f1e4', bottom=True)
        for (ro, ma), chunks in side.parts.items():
            for p, uv, c in chunks:
                m.tris(ma, np.column_stack([p[:, 2] + cx0, p[:, 0], p[:, 1]]), uv, c, ro)
        m.box('plain', ((cx0 + cx1) / 2, cy0 - 0.05, 6.15), (cx1 - cx0 + 0.1, 0.12, 0.5), colour=colour, role=NOCOL)
        sign(m, brand, (cx0 + cx1) / 2, cy0 - 0.1, 7.3, 12.5, back=colour)
    else:
        top = box(cx0, cy0, cx1, cy1)
        m.prism('plain', top, high, high + 0.8, 'pl_concrete', colour, '#b9b2a4', bottom=True)
        m.prism('plain', ring(top, 0.05, 0), high + 0.08, high + 0.24, 'plain', '#ffe9a8', '#ffe9a8', NOCOL)
        m.poly('plain', top.buffer(-0.1), high - 0.03, '#efece2', NOCOL)
        sign(m, brand, (cx0 + cx1) / 2, cy0 - 0.12, high + 0.9, 11, back=colour)
    for x in (-8, 6):
        y.box('pl_concrete', (x, -8, -0.3), (1.3, 11, 0.3 + YARD + 0.15), colour='#cfc9bb')
        for v in (-13.8, -2.2):
            m.box('plain', (x, v, -0.4), (0.42, 0.42, high + 0.45 + (0.4 if pitched and v < -10 else 0)), colour='#f1ede2', grade=(0.6, 1))
            m.box('plain', (x, v, YARD + 0.15), (0.5, 0.5, 1.1), colour=colour, role=NOCOL)
        for v in (-10.6, -5.4):
            y.add(pump(), (x, v, YARD + 0.15), 90)
            m.box('plain', (x - 2.6, v, high - 0.1), (0.8, 0.8, 0.07), colour='#fffff2', role=NOCOL)
        y.box('plain', (x, -8, YARD + 0.15), (0.45, 0.45, 0.95), colour='#4b5358', grade=(0.6, 1))
        for v in (-13.2, -2.8):
            y.add(bollard(), (x, v + math.copysign(1.4, v + 8) * 0.9, YARD))
    world.prop('sedan_silver' if pitched else 'pickup_white', *s.at(3.2, -8.2, YARD), s.turn + 180)
    # --- edges: price pole, air and water, parking, planting
    y.add(totem(brand, prices, 8.5, colour), (-W + 19.6, -D + 1.6, 0))
    garden = s.approach(-W + 17.2, W - 17.2, colour='#b98f66')       # gravel and planting out to the pavement
    u0, v0, u1, v1 = garden.bounds
    for k, u in enumerate(np.arange(u0 + 1.4, u1 - 1, 2.1)):
        for j, v in enumerate(np.arange(v0 + 1.2, v1 - 0.8, 2.6)):
            if (k * 3 + j * 5) % 7 < 5:
                x, yy = s.at(u + 0.4 * math.sin(k * 2 + j), v + 0.3 * math.cos(k + j * 3))[:2]
                world.prop(('agave', 'flowers_red', 'wo_scrub0', 'agave', 'wo_weeds1')[(k + 2 * j) % 5], x, yy, plan.height(x, yy) + 0.15 + YARD, k * 71 + j * 40, 0.85 + 0.12 * (k % 4))
    for u in (u0 + 4, 0.5 * (u0 + u1) + 1, u1 - 3):
        x, yy = s.at(u, 0.5 * (v0 + v1))[:2]
        world.prop('fan_palm', x, yy, plan.height(x, yy) + 0.15, u * 31, 0.9)
    stalls(y, W - 11.6, 20, 4)
    y.add(cabinet('pump', 0.7, 1.4, 0.5, colour), (W - 1.2, 2, YARD), -90)
    y.add(cash_machine(), (x1 - 0.9, y0 - 0.42, YARD + 0.05))
    y.add(cabinet('fridge', 2.4, 1.7, 0.8, '#d6e4ea'), (x0 + 1.6, y0 - 0.45, YARD + 0.05))
    y.add(bin_box('#4a5a50'), (-W + 3, 16, YARD), 90)
    for u in (-W + 24, W - 24):
        y.add(planter(6, 1.0), (u, -D + 1.6, 0))
    y.add(planter(9, 1.0), (-W + 1.0, 2, 0), 90)
    wear(s, [(-W + 10, -D + 1), (-W + 12, -D + 9), (-12, -8), (-11, 0), (0, 6), (14, 5), (W - 9, -D + 12), (W - 10, -D + 1)], [(-W + 9, -D + 1), (-6, -17), (3, -12), (3, -2)], [(W - 9, -D + 1), (12, -14), (9.6, -8), (10, 2)])
    s.mark('shop_gas' if key == 'fuel_south' else 'shop_gas.east', 3.5, 12.2, 90)
    s.mark(f'atm.{key}', x1 - 0.9, y0 - 1.6, 0, YARD + 0.05)
    for u, v, h in ((-2, -12, high), (-2, -4, high), (-2, 15, H)):
        s.lamp(u, v, h, '#fff2d6', 12)
    s.camera(key, (-W + 6, -D - 12, 1.8), (2, 0, 4.2), 17 if pitched else 19)
    lighten(s.yard), lighten(s.inside)
    s.finish([box(x0, y0, x1, y1), box(cx0, cy0, cx1, cy1)], colour)


def square(world):
    """The bandstand, two kiosks and the founder's statue. The ground part paves."""
    s = Site(world, 'square', 'Meridian Square')
    m, y = s.shell, s.yard
    # --- bandstand: an open octagon under a copper roof
    cx, cy = -34, 27
    disc = lambda q: rotate(Point(cx, cy).buffer(q, quad_segs=2), 22.5)
    m.prism('pl_stone', disc(6.0), -0.4, 0.3, 'pl_stone', '#e6d9bf', '#e6d9bf', grade=(0.6, 1))
    m.prism('pl_stone', disc(5.4), 0.3, 0.6, 'pl_wood', '#e6d9bf', '#b7a68c')
    pts = list(disc(4.9).exterior.coords)[:8]
    for k, (px, py) in enumerate(pts):
        m.tube('plain', [(px, py, 0.6), (px, py, 1.5), (px, py, 4.0)], [0.14, 0.09, 0.08], 8, '#f4efe2')
        m.box('plain', (px, py, 0.6), (0.25, 0.25, 3.4), role=COL)
        q = pts[(k + 1) % 8]
        line = Line(q, (px, py))
        if k % 2 == 0:                              # railings on every second side
            fence_ = Mesh()
            fence(fence_, [(0, 0), (line.length, 0)], 0.95, '#f4efe2')
            m.add(fence_, (*q, 0.6), line.turn)
        arch = box(0, 3.2, line.length, 4.0).difference(Point(line.length / 2, 2.2).buffer(1.65, quad_segs=6))
        upright(m, 'plain', arch, (*q, 0), line.turn, 0.07, '#f4efe2', NOCOL)
    m.tube('plain', [(cx, cy, 3.95), (cx, cy, 4.1), (cx, cy, 5.2), (cx, cy, 6.1), (cx, cy, 6.6), (cx, cy, 7.5)], [6.0, 5.9, 3.6, 1.5, 0.35, 0.03], 8, '#6f9f8f')
    for k in range(5):
        m.add(chair('#a5432f'), (cx + 2.6 * math.sin(k * 0.6 - 1.2), cy + 2.6 * math.cos(k * 0.6 - 1.2), 0.6), -math.degrees(k * 0.6 - 1.2))
    # --- kiosks
    for n, (kx, ky, turn, c) in enumerate(((38, -30, 90, '#3f6f60'), (-40, -30, -90, '#a5523f'))):
        k = Mesh()
        shell(k, -2.2, -1.6, 2.2, 1.6, 2.9, 0.12, front=[(0.5, 3.9, 1.05, 2.3, 'open')], back=[door(3.3, 1.4, 2.3)], out=('pl_wood', c), inn=PLASTER, z0=-0.2)
        sheet(k, box(-2.1, -1.5, 2.1, 1.5), FLOOR, ('pl_tile', '#d6d2c8'))
        k.box('pl_wood', (0, -1.75, 0.98), (3.8, 0.5, 0.07), colour=OAK, role=NOCOL)
        k.add(wall_shelf(1.9, 'bottles', 2.0), (-1.0, 1.2, FLOOR))
        k.add(cabinet('screen', 0.4, 0.3, 0.1, DARK), (1.3, -1.35, 1.05), 180)
        hip_roof(k, -2.2, -1.6, 2.2, 1.6, 2.9, 1.1, 0.55, 'pl_metal', c)
        awning(k, -2.0, 2.0, -1.65, 2.75, 1.3, c, drop=0.35)
        sign(k, 'kiosk', 0, -2.2, 3.05, 3.6, back=c)
        m.add(k, (kx, ky, 0), turn)
        d = rot2(turn) @ np.array([[-2.2, 0, 2.2], [-4.6, -5.4, -4.6]])
        for q, (u, v) in enumerate(d.T):
            y.add(round_table('#f3e6cb', 0.75, 4, c), (kx + u, ky + v, 0.02), 30 * q)
            y.add(umbrella(c), (kx + u, ky + v, 0.02))
    # --- the founder: a sailor-surveyor with a spyglass, on a stepped plinth
    fx, fy, bronze = 35, 30, '#6d8a78'
    for q, z0, z1 in ((3.0, -0.3, 0.3), (2.2, 0.3, 0.6)):
        m.prism('pl_stone', box(fx - q, fy - q, fx + q, fy + q), z0, z1, 'pl_stone', '#d9ccb2', '#d9ccb2', grade=(0.6, 1))
    m.box('pl_stone', (fx, fy, 0.6), (1.7, 1.7, 2.6), colour='#e6d9bf', grade=(0.7, 1))
    m.box('plain', (fx, fy, 3.2), (2.0, 2.0, 0.2), colour='#efe4cc', role=NOCOL)
    st = Mesh()
    for e in (-1, 1):
        st.tube('plain', [(e * 0.16, 0.05 * e, 0), (e * 0.15, 0, 0.55), (e * 0.12, 0, 1.15)], [0.12, 0.11, 0.15], 7, bronze)
    st.tube('plain', [(0, 0, 0.75), (0, 0, 1.15), (0, 0, 1.55), (0, 0, 1.85), (0, 0, 1.95)], [0.38, 0.24, 0.27, 0.25, 0.09], 10, bronze)
    st.tube('plain', [(0, 0, 1.9), (0, -0.02, 2.05), (0, -0.02, 2.2), (0, 0, 2.28)], [0.08, 0.13, 0.13, 0.08], 8, bronze)
    st.tube('plain', [(0, 0, 2.2), (0, 0, 2.23), (0, 0, 2.26), (0, 0, 2.4)], [0.28, 0.28, 0.16, 0.12], 10, bronze)
    st.tube('plain', [(0.25, 0, 1.75), (0.42, -0.25, 1.8), (0.15, -0.45, 2.05)], [0.09, 0.075, 0.06], 6, bronze)
    st.tube('plain', [(0.08, -0.15, 2.1), (0.1, -0.5, 2.14), (0.12, -0.85, 2.18)], [0.04, 0.05, 0.065], 7, '#8aa38f')
    st.tube('plain', [(-0.25, 0, 1.75), (-0.42, 0.02, 1.4), (-0.36, -0.12, 1.1)], [0.09, 0.07, 0.06], 6, bronze)
    st.tube('plain', [(-0.36, -0.12, 0.5), (-0.36, -0.12, 1.15)], 0.07, 6, '#8aa38f')
    m.add(st, (fx, fy, 3.4), 20, 1.35)
    # --- the video screen, 16:9, on the terrace before City Hall: it faces the fountain
    wide, low, high, back = 5.34, 3.0, 9.0, 47.6
    m.box('plain', (0, back + 0.22, low - 0.18), (2 * wide + 0.36, 0.4, high - low + 0.36), colour='#22262b')
    m.wall('VIDEO_SCREEN_SQUARE', (-wide, back), (wide, back), low, high, uv=(0, 0, 1, 1), role=NOCOL)
    for e in (-1, 1):
        m.box('pl_stone', (e * 4.6, back + 0.3, 0), (1.1, 1.1, 0.9), colour='#e6d9bf', grade=(0.6, 1))
        m.box('plain', (e * 4.6, back + 0.3, 0.9), (0.4, 0.4, low - 1.0), colour='#22262b')
    y.add(cash_machine(), (-52, 2, 0.02), 90)
    y.add(cash_machine(), (-52, 3.2, 0.02), 90)
    s.mark('atm.square', -50.8, 2.6, 270, 0.0)
    for k in range(8):                              # new players: round the fountain, looking at the city
        a = k * math.tau / 8
        s.mark(f'spawn.square_{k + 1}', 14 * math.sin(a), 14 * math.cos(a), k * 45, 0.0)
    s.lamp(cx, cy, 4.0, '#ffdca4')
    s.camera('square_bandstand', (-14, 8, 1.7), (-34, 27, 3.4), 18)
    lighten(s.yard), lighten(s.inside)
    s.finish([disc(5.4)], '#9fb8a6')
