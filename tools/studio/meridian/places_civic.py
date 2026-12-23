"""Police, hospital, City Hall, bank and fire station."""
import random

import downtown as dt
import places_kit
from places_kit import *
from shapely.geometry import LineString


# --- Shared by the five: brighter rooms, forecourts, wall paintings ------------------

def room(m, x0, y0, x1, y1, high, floor=('pl_tile', '#d9d2c4'), ceiling=('pl_tile', '#aaa498'), lamps=None):
    """A room of the kit under a darker ceiling, so that its lamps shine."""
    places_kit.room(m, x0, y0, x1, y1, high, floor, ceiling, lamps)


def grow(s, name, u, v, scale=1.0, z=YARD, turn=None):
    """A plant or car of the street part on this lot."""
    x, y, h = s.at(u, v, z)
    s.world.prop(name, x, y, h, s.turn + (turn if turn is not None else (u * 37 + v * 11) % 360), scale)


def bed_of(s, u0, v0, u1, v1, trees=(), low=('bush', 'flowers_red', 'agave'), rim='#d8cdb8', high=0.45):
    """A raised bed behind a stone rim: low plants in rows, trees on the middle line."""
    y, c = s.yard, box(u0, v0, u1, v1)
    y.prism('pl_stone', ring(c, 0, 0.3), -0.4, high, 'pl_stone', rim, rim, grade=(0.6, 1))
    y.poly('plain', c.buffer(-0.28, join_style='mitre'), high - 0.1, '#6d7f45')
    y.box('plain', ((u0 + u1) / 2, (v0 + v1) / 2, 0), (u1 - u0, v1 - v0, high), role=COL)
    long = u1 - u0 >= v1 - v0
    n = max(1, round(max(u1 - u0, v1 - v0) / 1.7))
    for k in range(n):
        t = (k + 0.5) / n
        q = (u0 + (u1 - u0) * t, (v0 + v1) / 2 + 0.25 * (-1) ** k) if long else ((u0 + u1) / 2 + 0.25 * (-1) ** k, v0 + (v1 - v0) * t)
        grow(s, low[k % len(low)], *q, 0.85, high - 0.12)
    for k, name in enumerate(trees):
        t = (k + 0.5) / len(trees)
        q = (u0 + (u1 - u0) * t, (v0 + v1) / 2) if long else ((u0 + u1) / 2, v0 + (v1 - v0) * t)
        grow(s, name, *q, 0.95 - 0.08 * (k % 2), high - 0.15)


def wall_painting(m, a, b, z0, z1, design, seed=1):
    """One of Downtown's murals on an inside wall, seen with a on the left, framed."""
    F = dt.Face(m, a, b)
    F.box('plain', -0.08, F.length + 0.08, z0 - 0.08, z1 + 0.08, 0, 0.04, '#4a3a2c', 'fudlr')
    dt.mural(F, 'pl_stucco', 0, F.length, z0, z1, random.Random(seed), 0.07, design)


def panelling(m, x0, x1, y, z1, colour=WOOD, step=0.32):
    """Upright timber slats in front of a wall that looks to -y."""
    m.box('pl_wood', ((x0 + x1) / 2, y, FLOOR), (x1 - x0, 0.06, z1 - FLOOR), colour=rgb(colour) * 0.55, role=NOCOL, faces='nsewt')
    n = int((x1 - x0) / step)
    for k in range(n):
        m.box('pl_wood', (x0 + (k + 0.5) * (x1 - x0) / n, y - 0.06, FLOOR), (step * 0.62, 0.08, z1 - FLOOR), colour=colour, role=NOCOL, faces='sew', grade=(0.85, 1.1))


def lamp_post(m, x, y, colour='#fff3d0', high=3.2, iron='#2b3438'):
    """A post with a globe."""
    m.tube('plain', [(x, y, -0.2), (x, y, 0.3), (x, y, 0.5), (x, y, high)], [0.2, 0.17, 0.07, 0.05], 8, iron)
    m.tube('plain', [(x, y, high - 0.02), (x, y, high + 0.12), (x, y, high + 0.36), (x, y, high + 0.5)], [0.09, 0.24, 0.24, 0.06], 8, colour)
    m.box('plain', (x, y, 0), (0.25, 0.25, high), role=COL)


def steel_name(m, name, x, y, z, wide, back):
    """A sign on legs standing on a roof."""
    for k in range(4):
        u = x - wide / 2 + 0.6 + k * (wide - 1.2) / 3
        m.box('plain', (u, y + 0.16, z), (0.14, 0.14, 1.3 + wide * SIGNS.ratio(name)), colour='#5a6468', role=NOCOL, faces='nsew')
    sign(m, name, x, y, z + 0.9 + wide * SIGNS.ratio(name) / 2, wide, back=back)


def cell_block(m, x0, y0, count, wide, deep, high):
    """Cells behind bars, their gates to the front."""
    for k in range(count):
        x = x0 + k * wide
        bars(m, (x, y0), (x + wide, y0), high, (0.25, 1.75))
        gate = Mesh()                               # the gate stands open, inside
        bars(gate, (0, 0), (1.4, 0), 2.35)
        gate.parts = {q: v for q, v in gate.parts.items() if q[0] != COL}
        m.add(gate, (x + 0.22, y0 + 0.08, 0), 88)
        m.add(bunk(), (x + wide - 0.6, y0 + deep - 1.2, FLOOR))
        m.add(toilet(), (x + 0.75, y0 + deep - 0.45, FLOOR))
        if k:
            partition(m, (x, y0), (x, y0 + deep), high, finish=('pl_stucco', '#dcd8cc'))


def police(world):
    s = Site(world, 'police', 'Police station')
    paint = ('pl_stucco', '#efe9dc', '#8fa0b0')
    inner = functools.partial(partition, s.inside, finish=paint, back=paint)
    H, x0, y0, x1, y1 = 3.4, -46, -30, -2, -6
    wallc, trim = ('pl_stucco', '#f0dfbd'), '#7b4a2e'
    s.pave(box(-50, -42, 50, 42), '#c0bab0')
    s.pave(box(-46, -41, -2, -30), '#d9b48c', 'pl_tile', YARD + 0.02)
    s.approach(-32, -12, colour='#b9ae9c')
    s.approach(12, 24)
    m = s.shell
    # --- shell: long low mission building, its door behind an arcade
    shell(m, x0, y0, x1, y1, H + 0.5, out=wallc, inn=paint, ceiling=H, foot=('pl_stucco', '#a8674a', 0.7),
          front=[*row(1, 15.5, 4, 1.7, 1.0, 2.9), door(24, 2.4, kind='double'), *row(17, 21.5, 1, 2.2, 0.9, 2.9),
                 *row(26.5, 31, 1, 2.2, 0.9, 2.9), *row(33, 43, 2, 1.8, 1.0, 2.9)],
          back=[(2.5, 7.5, FLOOR, 3.3, 'roller'), (9.5, 14.5, FLOOR, 3.3, 'roller'), door(18.7, 1.6),
                *[(a, a + 1.0, 2.5, 3.2, 'window') for a in (23.4, 27.6, 31.8)], *row(35, 43, 2, 1.4, 2.0, 3.1)],
          left=row(2, 22, 5, 1.5, 1.0, 2.9), right=row(1, 13, 2, 1.7, 1.0, 2.9))
    hip_roof(m, x0, y0, x1, y1, H + 0.5, 4.2, 0.9)
    # the upper floor of offices rises through the tiled roof
    shell(m, -34, -26.5, -11, -10, 8.0, z0=4.0, out=wallc, inn=None, front=row(1.5, 21.5, 6, 1.5, 6.0, 7.4, 'blind'), back=row(1.5, 21.5, 6, 1.5, 6.0, 7.4, 'blind'),
          left=row(2, 14.5, 3, 1.5, 6.0, 7.4, 'blind'), right=row(2, 14.5, 3, 1.5, 6.0, 7.4, 'blind'))
    hip_roof(m, -34, -26.5, -11, -10, 8.0, 3.2, 0.8)
    m.tube('plain', [(-15, -14, 9.5), (-15, -14, 15.5)], [0.07, 0.04], 5, '#8d9498')
    for k in range(4):
        m.box('plain', (-15, -14, 12.5 + k * 0.8), (1.5 - 0.25 * k, 0.05, 0.05), 40 * k, '#8d9498', NOCOL)
    arcade(m, (-36, -35), (-8, -35), 3.65, 7, 2.9, 3.15, 0.6, wallc)
    # a mission gable over the way in, with the badge
    line = [(-6.4, 0), (6.4, 0), (6.4, 1.3), (5.0, 1.5), (4.1, 2.9), (2.7, 3.1)]
    crest = [(2.7 * math.cos(t), 3.1 + 1.5 * math.sin(t)) for t in np.linspace(0, math.pi, 9)[1:-1]]
    gable = Polygon(line + crest + [(-u, v) for u, v in line[:1:-1]])
    upright(m, 'pl_stucco', gable, (-22, -35.0, 3.6), 0, 0.6, wallc[1])
    upright(m, 'plain', gable.difference(gable.buffer(-0.24)).difference(box(-9, -1, 9, 0.2)), (-22, -35.7, 3.6), 0, 0.12, '#a8674a', NOCOL)
    poster(m, 'star', -22, -35.74, 6.55, 1.7, atlas=SIGNS)
    for x, turn in ((-36, 0), (-8.6, 0)):
        m.box('pl_stucco', (x + 0.3, -32.4, -0.6), (0.6, 4.8, 4.25), colour=wallc[1], grade=(0.6, 1))
    slope(m, 'pl_rooftile', [(-36.7, -35.8, 3.62), (-7.3, -35.8, 3.62), (-7.3, -28.5, 4.9), (-36.7, -28.5, 4.9)])
    m.poly('pl_wood', box(-36, -35, -8, -30), 3.55, '#8a6a4c', NOCOL)
    sign(m, 'police', -22, -35.76, 4.75, 9.6, back='#142342')
    # --- bell tower at the corner
    tower = box(-2, -31, 5, -24)
    m.prism('pl_stucco', tower, -0.7, 11.5, None, wallc[1], grade=(0.62, 1.0))
    m.prism('pl_stucco', ring(tower, 0.03, 0.05), -0.7, 0.7, None, '#a8674a', role=NOCOL)
    for turn in range(4):
        side = Mesh()
        arcade(side, (-3.5, -3.5), (3.5, -3.5), 3.6, 2, 2.1, 2.8, 0.5, wallc)
        poster(side, 'star', 0, -3.56, -2.6, 2.4, atlas=SIGNS)
        side.parts = {(NOCOL, k[1]): v for k, v in side.parts.items()}
        m.add(side, (1.5, -27.5, 12.0), turn * 90)
    m.prism('pl_stone', ring(tower, 0.3, 0), 11.4, 11.8, 'pl_stone', '#e6d6b8', '#e6d6b8', NOCOL, bottom=True)
    m.poly('pl_concrete', tower, 11.7, '#a08a70')
    m.tube('plain', [(1.5, -27.5, 12.6), (1.5, -27.5, 13.0), (1.5, -27.5, 13.8), (1.5, -27.5, 14.3)], [0.85, 0.7, 0.5, 0.1], 10, '#a47b35')
    hip_roof(m, -2, -31, 5, -24, 15.6, 2.8, 0.7)
    # --- rooms
    i = s.inside
    tile = ('pl_tile', '#c4b8a4')
    a, b = y0 + 0.3, y1 - 0.3
    room(i, -45.7, a, -30, -16, H, ('pl_wood', '#a98f76'), lamps=(3, 3))
    room(i, -30, a, -14, -16, H, tile, lamps=(4, 3))
    room(i, -14, a, -2.3, -23, H, ('pl_wood', '#a98f76'), lamps=(2, 1))
    room(i, -14, -23, -2.3, -16, H, ('pl_tile', '#9aa3a6'), lamps=(1, 1))
    room(i, -45.7, -16, -2.3, -13.4, H, tile, lamps=(8, 1))
    room(i, -45.7, -13.4, -36, b, H, ('pl_concrete', '#a9aba8'), lamps=(2, 1))
    room(i, -36, -13.4, -23.4, b, H, ('pl_concrete', '#b4b2ab'), lamps=(3, 1))
    room(i, -23.4, -13.4, -18, b, H, tile, lamps=(1, 1))
    room(i, -18, -13.4, -2.3, b, H, ('pl_concrete', '#9b9a96'), lamps=(3, 2))
    inner((-30, a), (-30, -16), H, [door(6, 1.6)])
    inner((-14, a), (-14, -16), H, [door(3, 1.6)])
    inner((-14, -23), (-2.3, -23), H, [(6, 9.5, 1.0, 2.3, 'shop')])
    inner((-45.7, -16), (-2.3, -16), H, [door(8, 1.6), door(19, 1.6), door(28, 1.6), door(36, 1.6)])
    inner((-45.7, -13.4), (-36, -13.4), H, [door(5, 1.6)])
    inner((-23.4, -13.4), (-2.3, -13.4), H, [door(2.7, 1.8, kind='open'), door(12, 1.6)])
    for x in (-36, -23.4, -18):
        inner((x, -13.4), (x, b), H)
    cell_block(i, -36, -13.4, 3, 4.2, 7.1, H)
    # reception
    i.add(counter(6.5, '#4a5f80', '#22304a'), (-22, -20.5, FLOOR))
    i.add(desk(), (-24, -18.4, FLOOR), 180)
    panelling(i, -26.0, -18.0, -16.13, H - 0.1, '#5a4a3c')
    poster(i, 'star', -22, -16.3, 2.25, 1.5, atlas=SIGNS)
    sign(i, 'reception', -22, -20.55, 3.08, 2.2)
    i.add(chairs(4, '#3b5a83'), (-16, -28.9, FLOOR), 180)
    i.add(chairs(3, '#3b5a83'), (-28, -28.9, FLOOR), 180)
    i.add(plant(1.7), (-29.3, -17, FLOOR))
    i.add(plant(1.7), (-14.8, -17, FLOOR))
    for x in (-25.4, -18.6):                        # posts and a dark carpet lead to the desk
        i.box('pl_stucco', (x, -24.6, 0), (0.5, 0.5, H), colour='#e6dcc6', grade=(0.7, 1))
        i.box('pl_wood', (x, -24.6, 0), (0.6, 0.6, 1.15), colour='#7a5638', role=NOCOL, grade=(0.7, 1))
        i.box('pl_wood', (x, -24.6, H - 0.5), (0.7, 0.7, 0.24), colour='#7a5638', role=NOCOL, faces='nsewb')
    i.poly('plain', box(-23.6, -29.6, -20.4, -21.4), FLOOR + 0.02, '#3c4c62', NOCOL)
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (-14.6, -19, FLOOR), -90)
    poster(i, 'notices', -29.88, -21, 1.8, 2.0, 90)
    for k in range(5):                              # officers of the year, by the briefing room
        poster(i, f'art{k % 4}', -29.88, -28.9 + k * 0.75, 1.75, 0.5, 90)
    i.add(table(0.9, 0.9, '#5a4a3c'), (-18.6, -28.9, FLOOR))
    for u in (-24.7, -19.3):                        # a queue rail to the desk
        for v in (-27.6, -25.0, -22.4):
            i.tube('plain', [(u, v, FLOOR), (u, v, 1.0)], 0.03, 5, '#c9a64e')
        i.tube('plain', [(u, -27.6, 0.95), (u, -26.3, 0.78), (u, -25.0, 0.95), (u, -23.7, 0.78), (u, -22.4, 0.95)], 0.025, 4, '#22304a')
    poster(i, 'map', -14.12, -22, 1.8, 2.2, -90)
    for v in np.arange(-28.6, -16.5, 2.4):          # beams of an old mission hall under the ceiling
        i.box('pl_wood', (-22, v, H - 0.3), (15.8, 0.24, 0.3), colour='#7a5638', role=NOCOL, faces='nsb')
    hall = box(-29.4, -29.2, -14.5, -21.2)          # a tiled border and a badge in the floor
    i.poly('pl_tile', hall.difference(hall.buffer(-0.5, join_style='mitre')), FLOOR + 0.015, '#8a4a34', NOCOL)
    for x in (-27.0, -17.0):                        # islands of seats, back to back, on dark rugs
        i.poly('plain', box(x - 1.7, -26.6, x + 1.7, -22.6), FLOOR + 0.02, '#7d7468', NOCOL)
        i.add(chairs(4, '#3b5a83'), (x - 0.3, -24.6, FLOOR), 90)
        i.add(chairs(4, '#3b5a83'), (x + 0.3, -24.6, FLOOR), -90)
    wall_painting(i, (-29.86, -19.9), (-29.86, -16.5), 1.3, 2.95, dt.mural_sunset, 3)
    i.add(wall_shelf(2, 'books', 2.1, WOOD), (-14.4, -28.4, FLOOR), -90)
    i.add(plant(1.5), (-14.8, -24.6, FLOOR))
    for x, colour in ((-25.3, '#1d2f52'), (-18.7, '#1d6f7a')):          # flags beside the badge
        i.tube('plain', [(x, -16.5, FLOOR), (x, -16.5, 2.7)], 0.03, 5, '#c9a64e')
        i.box('plain', (x + 0.16, -16.5, 1.2), (0.34, 0.1, 1.35), 12, colour, NOCOL, faces='nsew', grade=(0.7, 1.05))
    for v in (-22.6, -17.4):                        # frames of a walk-through scanner at the inner way
        i.box('plain', (-15.6, v, FLOOR), (0.12, 0.7, 2.2), colour='#c9ccc8', role=NOCOL)
    i.add(cabinet('atm', 0.7, 1.5, 0.4), (-28.9, -21.9, FLOOR), 90)     # take a number
    # offices
    for x in (-42.5, -38.5, -34.5):
        for y in (-26.5, -21.5):
            i.add(desk(), (x, y, FLOOR), 180)
    i.add(wall_shelf(3, 'books', 2.1, WOOD), (-43.6, -16.35, FLOOR))
    i.add(cabinet('lockers', 2.4, 1.9), (-34, -16.45, FLOOR))
    poster(i, 'map', -45.65, -23, 2.0, 2.6, 90)
    for x in (-42.5, -38.5, -34.5):                 # low screens between the desks
        i.box('pl_stucco', (x + 1.6, -24, 0), (0.08, 9, 1.4), colour='#8fa0b0')
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (-31, -28.9, FLOOR), 180)
    i.add(plant(1.6), (-45, -16.8, FLOOR))
    sign(i, 'offices', -29.88, -26.5, 2.85, 1.3, 90)
    # briefing and interview
    for y in (-28.4, -26.8, -25.2):
        i.add(chairs(5, '#3b5a83'), (-7.2, y, FLOOR), 180 + 90)
    i.add(table(1.8, 0.9), (-11.3, -26.6, FLOOR), 90)
    poster(i, 'map', -13.88, -28.7, 2.0, 1.5, 90)
    i.add(table(1.8, 0.9, '#8f969b'), (-8, -19.6, FLOOR))
    i.add(chair(), (-8, -18.7, FLOOR))
    i.add(chair(), (-8.5, -20.5, FLOOR), 180)
    i.add(chair(), (-7.4, -20.5, FLOOR), 180)
    # corridor, armoury, cells, garage
    for name, x, y, turn in (('interview', -9.7, -15.88, 180), ('cells', -29.7, -13.6, 0), ('armoury', -40.7, -13.52, 0),
                             ('exit', -20.7, -13.52, 0), ('reception', -26.7, -15.88, 180)):
        sign(i, name, x, y, 2.85, 1.5, turn)
    poster(i, 'art1', -33, -15.88, 1.8, 1.0, 180)
    poster(i, 'art2', -14.5, -13.52, 1.8, 1.0)
    i.add(bench(), (-14.5, -13.85, FLOOR))
    i.add(cabinet('lockers', 6, 2.0), (-41, b - 0.35, FLOOR))
    i.add(wall_shelf(4, 'tools', 1.8, '#4b545b'), (-45.4, -9.7, FLOOR), 90)
    i.add(counter(2.6, '#4a5f80'), (-38.0, -9.6, FLOOR), 90)
    i.add(workbench(3), (-3.0, -11.5, FLOOR), -90)
    i.add(tyres(4), (-17.3, -12.7, FLOOR))
    i.add(car('police', '#f2f2ee'), (-12.2 + 0.2, -9.4, FLOOR), 0)
    # --- the gated yard
    wallh = [(-49.5, -30), (-49.5, 41.5), (49.5, 41.5), (49.5, -30), (27, -30)]
    for p, q in zip(wallh, wallh[1:]):
        line = Line(p, q)
        c = line.at(line.length / 2, 0, -0.7)
        s.yard.box('pl_stucco', c, (line.length + 0.3, 0.3, 3.3), line.turn, wallc[1], grade=(0.55, 1.0))
        s.yard.box('pl_rooftile', (c[0], c[1], 2.6), (line.length + 0.5, 0.55, 0.12), line.turn, role=NOCOL)
    s.yard.box('pl_stucco', (7.5, -29.5, -0.7), (5, 0.3, 3.3), colour=wallc[1], grade=(0.55, 1))
    for x in (10.2, 26.6):
        s.yard.box('pl_stucco', (x, -29.7, -0.7), (0.9, 0.9, 4.0), colour=wallc[1], grade=(0.55, 1))
        hip_roof(s.yard, x - 0.45, -30.15, x + 0.45, -29.25, 3.3, 0.35, 0.15)
    fence(s.yard, [(26.2, -28.9), (41, -28.9)], 2.4)    # the sliding gate, rolled open behind the wall
    s.yard.box('pl_stucco', (12.4, -33, -0.3), (2.4, 2.4, 3.0), colour=wallc[1], grade=(0.6, 1))
    s.yard.wall('plain_glass', (11.3, -34.23), (13.5, -34.23), 1.2, 2.2, colour=(0.2, 0.3, 0.36, 0.95), role=NOCOL)
    hip_roof(s.yard, 11.2, -34.2, 13.6, -31.8, 2.7, 0.7, 0.35)
    y = s.yard
    y.poly('pl_concrete', box(-48.8, 9.5, 49, 34), YARD + 0.02, '#7e7f82', NOCOL, cell=12)     # the lane is asphalt
    y.poly('pl_concrete', box(9.5, -29, 48.8, 9.5), YARD + 0.02, '#7e7f82', NOCOL, cell=12)
    for u, v, t in ((18, -18, 0), (18, 4, 0), (30, 27, 90), (-10, 27, 90), (24, -18, 180)):
        arrow(y, u, v, t)
    stalls(y, -30, 34.5, 14)
    stalls(y, 48.0, -20, 9, 90)
    stalls(y, -1.0, 2.0, 5)
    bed_of(s, 27.6, -22, 30.4, 3, ('olive_tree', 'fan_palm', 'olive_tree', 'fan_palm'), ('agave', 'bush'))
    for x in (13, 24):                              # edges of the way in
        y.poly('plain', box(x - 0.07, -28, x + 0.07, 8), YARD + 0.05, '#e2b52c', NOCOL)
    for k in range(9):
        y.poly('plain', box(-44 + k * 8, 21.4, -41 + k * 8, 21.55), YARD + 0.05, WHITE, NOCOL)
    # a roof with sun panels over the patrol cars
    y.box('plain', (-13.2, 38.0, 3.0), (34.5, 6.6, 0.18), colour='#d8d4c8', role='solid', faces='nsewtb')
    for k in range(6):
        for v in (35.6, 40.6):
            y.box('plain', (-29.6 + k * 6.56, v, 0), (0.18, 0.18, 3.0), colour='#5a6468')
        y.box('plain', (-29.2 + k * 6.4, 38.0, 3.2), (5.6, 5.4, 0.06), colour='#24364c', role=NOCOL)
    y.add(car('police', '#f2f2ee'), (-28.6, 37, YARD), 180)
    for name, u, v, t in (('suv_black', -20.2, 37, 180), ('suv_white', -14.6, 37, 0), ('sedan_white', -6.2, 37, 180), ('van_white', 2.2, 37, 180),
                          ('sedan_black', 45.2, -12.8, 90), ('suv_black', 45.2, -4.4, 90), ('sedan_navy', 3.2, 4.4, 180)):
        grow(s, name, u, v, 1.0, YARD, t)
    # a landing place for the helicopter
    pad = Point(36, 19)
    y.poly('pl_concrete', pad.buffer(8.5, quad_segs=6), YARD + 0.05, '#5f6468', NOCOL)
    y.poly('plain', pad.buffer(7.6, quad_segs=6).difference(pad.buffer(7.2, quad_segs=6)), YARD + 0.08, '#f2c51d', NOCOL)
    for q in (box(33.9, 16.2, 34.9, 21.8), box(37.1, 16.2, 38.1, 21.8), box(34.9, 18.5, 37.1, 19.5)):
        y.poly('plain', q, YARD + 0.08, WHITE, NOCOL)
    for k in range(8):
        t = k * math.tau / 8
        y.box('plain', (36 + 8.2 * math.cos(t), 19 + 8.2 * math.sin(t), 0), (0.25, 0.25, 0.22), colour='#7fd0a0', role=NOCOL)
    # impounded cars behind mesh, stores and a kennel run along the west wall
    fence(y, [(-49, 6), (-37, 6), (-37, 24), (-49, 24)], 2.4)
    for name, u, v, t in (('lowrider_wine', -45.5, 10, 96), ('pickup_red', -44.5, 14.6, 84), ('hatchback_grey', -45.2, 19.2, 92)):
        grow(s, name, u, v, 1.0, YARD, t)
    for k, c in enumerate(('#5b7a93', '#8f9a90')):
        y.box('pl_metal', (-46.5, 28.6 + k * 3.4, -0.2), (6.0, 2.5, 2.8), colour=c, grade=(0.65, 1))
        y.box('plain', (-43.46, 28.6 + k * 3.4, 0.1), (0.05, 2.1, 2.3), colour=rgb(c) * 0.7, role=NOCOL)
    bed_of(s, -34, 3, -16, 6.5, ('olive_tree', 'olive_tree', 'olive_tree'))
    bed_of(s, 11.5, 12.5, 24, 16, ('olive_tree', 'olive_tree'))
    y.add(table(2.0, 0.9), (-9.5, 5.2, YARD))
    y.add(bench(), (-9.5, 6.4, YARD))
    y.add(bench(), (-9.5, 4.0, YARD), 180)
    y.add(bin_box(), (-40, -4.6, YARD))
    for x, v in ((8.4, 10), (-36, 30), (26, 30), (44, 8)):
        lamp_post(y, x, v, high=5.0)
    # --- forecourt: beds with palms, flags, blue lamps, visitors' cars
    bed_of(s, -45.5, -41, -34.5, -37.6, ('fan_palm', 'fan_palm_young', 'fan_palm'), ('agave', 'flowers_red', 'bush'))
    bed_of(s, -9.5, -41, 6.5, -37.6, ('fan_palm', 'fan_palm_young', 'fan_palm'), ('agave', 'flowers_red', 'bush'))
    y.poly('pl_concrete', box(29, -41.5, 49.5, -30.6), YARD + 0.02, '#8b8b8c', NOCOL)
    stalls(y, 30.5, -36, 6)
    y.add(car('police', '#f2f2ee'), (32.1, -33.4, YARD), 180)
    for name, u in (('sedan_silver', 37.6), ('suv_sand', 43.2)):
        grow(s, name, u, -33.4, 1.0, YARD, 0)
    y.add(flagpole('#1d2f52', 10), (-12.6, -39, YARD))
    y.add(flagpole('#1d6f7a', 10), (-31.4, -39, YARD))
    for x in (-25.6, -18.4):
        lamp_post(y, x, -37.2, '#3f78d8', 2.9)
    for x in (-28.5, -15.5):
        y.add(bench(), (x, -36.4, YARD))
    for x in (-24.5, -22.8, -21.2, -19.5):
        y.add(bollard('#1d2f52'), (x, -41.2, YARD))
    s.mark('duty.police', -22, -21.8)
    s.mark('police.armory', -41, -8.2)
    s.mark('police.garage', 20, -8, 0, YARD)
    s.mark('police.cell', -29.9, -9.6, 180)
    s.mark('police.release', -22, -37.5, 180, YARD)
    for u, v in ((-22, -23), (-29.7, -14.6), (-38, -23), (-10, -9.6)):
        s.lamp(u, v, H)
    s.lamp(20, 10, 6, '#fff0d0', 12)
    s.lamp(-22, -36.5, 3.2, '#a8c4ff', 10)
    s.camera('police_street', (-4, -58, 1.9), (-20, -28, 5.0), 16)
    s.finish([box(x0, y0, x1, y1), tower], '#d9a066')


def hospital(world):
    s = Site(world, 'hospital', 'Hospital')
    paint = ('pl_stucco', '#f3f2ec', '#a9ccc6')
    inner = functools.partial(partition, s.inside, finish=paint, back=paint)
    H, white, teal = 3.6, ('pl_stucco', '#f4f3ee'), '#0f8288'
    x0, y0, x1, y1 = -36, -24, 32, 8
    s.pave(box(-56, -50, 56, 50), '#b9b7b1')
    s.pave(box(-12, -49, 16, -24), '#c4a88c', 'pl_tile', YARD + 0.02)
    s.pave(box(-3.5, -49, 5.5, -24), '#e2d6c0', 'pl_tile', YARD + 0.04)
    for a, b in ((-34, -24), (-14, 18), (28, 38)):
        s.approach(a, b)
    m = s.shell
    shell(m, x0, y0, x1, y1, H + 0.6, out=white, inn=paint, ceiling=H, frame='#e9eeee', foot=('pl_stone', '#b9b3a6', 0.5),
          front=[(3, 6.4, FLOOR, 2.7, 'double'), *row(8, 25, 5, 2.4, 0.7, 3.0, 'shop'), (27, 32.5, 0.4, 3.2, 'shop'),
                 (33, 35.6, FLOOR, 2.7, 'double'), (36, 44.5, 0.4, 3.2, 'shop'), (46.5, 66.5, 0.5, 3.2, 'shop')],
          right=[*row(1, 12, 3, 2.4, 0.7, 3.0, 'shop'), *row(16, 31, 4, 1.8, 1.0, 2.9)],
          back=[*row(2, 18, 4, 1.8, 1.0, 2.9), *row(36, 67, 8, 1.8, 1.0, 2.9)], left=row(16, 31, 3, 1.8, 1.0, 2.9))
    # podium roof with a garden edge, then five floors of rooms
    flat_roof(m, box(x0, y0, x1, y1), H + 0.6, 0.7, white, cornice=teal)
    tx0, ty0, tx1, ty1 = -32, -12, 28, 8
    for k in range(5):
        z = H + 0.6 + k * 3.4
        glass = lambda n, a, b: row(a, b, n, 3.0, z + 0.9, z + 2.7, 'blind')
        shell(m, tx0, ty0, tx1, ty1, z + 3.4, z0=z, out=white, inn=None, eave=0.12, front=glass(15, 0.5, 59.5) if k % 5 < 5 else (),
              back=glass(15, 0.5, 59.5), left=glass(4, 1, 19), right=glass(4, 1, 19))
        m.prism('plain', ring(box(tx0, ty0, tx1, ty1), 0.45, 0), z + 3.12, z + 3.36, 'plain', '#e3e6e2', '#e3e6e2', NOCOL, bottom=True)
        for x in (-32, 12.0, 28):                   # vertical fins break the long front
            m.box('plain', (x, ty0 - 0.35, z), (0.5, 0.7, 3.4), colour=teal, role=NOCOL)
    top = H + 0.6 + 17
    flat_roof(m, box(tx0, ty0, tx1, ty1), top, 0.9, white)
    # stair and lift tower with the big H
    m.box('pl_stucco', (20, -13.5, H + 0.6), (9, 5, 21.5), colour=teal, grade=(0.8, 1))
    m.box('plain', (20, -13.5, top + 4.5), (9.3, 5.3, 0.25), colour=WHITE, role=NOCOL)
    poster(m, 'H', 20, -16.1, top + 1.2, 5.0, atlas=SIGNS)
    steel_name(m, 'hospital', -10, -11.4, top + 0.5, 26, WHITE)
    # helipad
    cylinder(m, 'pl_concrete', -20, -1, top, top + 0.5, 8, '#7f8286', segs=5)
    m.prism('plain', Point(-20, -1).buffer(7).difference(Point(-20, -1).buffer(6.6)), top + 0.5, top + 0.53, 'plain', '#f2c51d', '#f2c51d', NOCOL)
    for q in (box(-22.2, -4, -21.2, 2), box(-18.8, -4, -17.8, 2), box(-21.3, -1.5, -18.7, -0.5)):
        m.poly('plain', q, top + 0.54, WHITE, NOCOL)
    for x in (-4, 3, 10):
        m.add(roof_unit(3), (x, 2, top))
    # ambulance canopy in front of its own door
    for q, c, z0, z1 in ((box(-37, -43, -25, -24.3), '#f3f3ee', 4.3, 4.75), (ring(box(-37, -43, -25, -24.3), 0.05, 0.1), '#c8202a', 4.25, 4.85)):
        m.prism('plain', q, z0, z1, 'plain', c, c, SOLID if z0 > 4.28 else NOCOL, bottom=True)
    for x in (-36.2, -25.8):
        for y in (-42, -34):
            cylinder(m, 'pl_stucco', x, y, -0.5, 4.3, 0.3, WHITE, grade=(0.6, 1))
    sign(m, 'emergency', -31, -43.15, 4.55, 5.4, back='#c8202a')
    sign(m, 'emergency', -31.3, -24.1, 3.3, 3.0, back='#c8202a')
    # sun shades in front of the wards, warm timber round the way in
    for k in range(5):
        for x in np.arange(tx0 + 3.0, 14, 4.0):
            m.box('plain', (x, ty0 - 0.3, H + 1.0 + k * 3.4), (0.12, 0.5, 2.5), colour='#d9a978' if (k + int(x)) % 3 else teal, role=NOCOL, faces='nsew')
    m.box('pl_wood', (1, -24.12, 3.0), (17, 0.12, 1.1), colour='#b98a5e', role=NOCOL)
    # main entrance canopy
    m.prism('plain', box(-6, -31, 8, -24), 3.7, 4.1, 'plain', teal, teal, SOLID, bottom=True)
    for x in (-5, 7):
        cylinder(m, 'plain', x, -30, -0.5, 3.7, 0.2, WHITE)
    # --- rooms
    i, floor = s.inside, ('pl_tile', '#dfe3df')
    a, b = y0 + 0.3, y1 - 0.3
    room(i, x0 + 0.3, a, -12, -11.4, H, floor, lamps=(4, 2))
    room(i, -12, a, 10, -11.4, H, ('pl_tile', '#e6dcc6'), lamps=(4, 2))
    room(i, 10, a, x1 - 0.3, -11.4, H, ('pl_tile', '#cfdcd8'), lamps=(4, 2))
    room(i, x0 + 0.3, -11.4, x1 - 0.3, -8.6, H, floor, lamps=(12, 1))
    room(i, x0 + 0.3, -8.6, -4, b, H, floor, lamps=(5, 3))
    room(i, -4, -8.6, 13, b, H, ('pl_tile', '#a9cfc9'), lamps=(3, 3))
    room(i, 13, -8.6, x1 - 0.3, b, H, ('pl_wood', '#b39d84'), lamps=(3, 2))
    inner((-12, a), (-12, -11.4), H, [door(6, 1.8)])
    inner((10, a), (10, -11.4), H, [(3, 9, FLOOR, 2.9, 'open')])
    inner((x0 + 0.3, -11.4), (x1 - 0.3, -11.4), H,
              [door(5, 2.0, kind='open'), door(27, 2.0, kind='open'), door(42.5, 2.0, kind='open'), door(58, 1.8, kind='open')])
    inner((x0 + 0.3, -8.6), (x1 - 0.3, -8.6), H,
              [door(8, 2.0, kind='double'), (13, 19, 1.0, 2.4, 'shop'), door(24, 2.0, kind='double'), door(40, 2.0, kind='double'), door(58, 1.6)])
    inner((-4, -8.6), (-4, b), H)
    inner((13, -8.6), (13, b), H)
    i.add(counter(7, '#c79a6c', teal), (-1, -16.2, FLOOR))
    panelling(i, -5.4, 3.4, -11.53, H - 0.1, '#b98a5e')
    poster(i, 'H', -1, -11.72, 2.35, 1.5, atlas=SIGNS)
    # lines on the floor lead to the wards, as in every hospital
    for colour, line in (('#c8202a', [(-2.3, -23.4), (-2.3, -18.2), (-9.3, -18.2), (-9.3, -10.4), (-27.4, -10.4), (-27.4, -8.8)]),
                         ('#2f7fc0', [(4.2, -23.4), (4.2, -18.2), (6.8, -18.2), (6.8, -10.3), (4.3, -10.3), (4.3, -8.8)]),
                         ('#e0a92c', [(-2.0, -23.4), (-2.0, -17.9), (-9.0, -17.9), (-9.0, -10.0), (-11.7, -10.0), (-11.7, -8.8)])):
        i.poly('plain', LineString(line).buffer(0.09, cap_style='flat', join_style='mitre'), FLOOR + 0.045, colour, NOCOL)
    wall_painting(i, (9.88, -21.2), (9.88, -23.4), 0.9, 3.0, dt.mural_blooms)
    for x in (-2.8, 1.2):
        i.add(desk('#e9e4d8'), (x, -14.3, FLOOR), 180)
    sign(i, 'reception', -1, -16.2, 3.2, 2.6, back=teal)
    poster(i, 'map', -11.88, -14, 2.0, 2.0, 90)
    i.add(plant(1.9), (-10.8, -22.8, FLOOR))
    i.add(plant(1.9), (8.9, -22.8, FLOOR))
    i.add(cabinet('vending', 0.98, 1.95, 0.8), (9.4, -12.3, FLOOR), -90)
    for x, v in ((-8.4, -12.1), (6.9, -12.1)):      # wheelchairs wait by the wall
        for d in (-0.3, 0.3):
            i.tube('plain', [(x + d - 0.03, v, FLOOR + 0.3), (x + d + 0.03, v, FLOOR + 0.3)], 0.3, 10, '#30363a')
        i.box('plain', (x, v, FLOOR + 0.42), (0.5, 0.48, 0.08), colour='#2f7f86', role=NOCOL)
        i.box('plain', (x, v + 0.24, FLOOR + 0.45), (0.5, 0.06, 0.5), colour='#2f7f86', role=NOCOL)
    # waiting room
    for y, turn in ((-21.8, 180), (-18.2, 0), (-17.2, 180), (-13.4, 0)):
        for x in (16.5, 21, 25.5):
            i.add(chairs(5, '#3a9a92' if x != 21 else '#e58a4e'), (x, y, FLOOR), turn)
    i.add(table(1.2, 0.6), (30.6, -20, FLOOR), 90)
    i.add(plant(1.7), (31, -23, FLOOR))
    wall_painting(i, (27.3, -11.52), (31.3, -11.52), 0.9, 3.1, dt.mural_whale)
    for k, x in enumerate((13.5, 18, 26)):
        poster(i, f'art{k + 1}', x, -11.55, 1.95, 1.3)
    sign(i, 'waiting', 9.88, -18, 3.22, 2.4, -90)
    for x in (-6.5, 4.5):
        i.box('pl_stucco', (x, -18.5, 0), (0.6, 0.6, H), colour='#a9ccc6', grade=(0.7, 1))
        i.add(chairs(4, '#e58a4e'), (x, -19.2, FLOOR), 180)
    i.poly('plain', box(-1.6, -23.2, 3.6, -18.8), FLOOR + 0.02, '#5f8f8e', NOCOL)
    # examination bays by the ambulance door
    for k, x in enumerate((-24.5, -20, -15.5)):
        i.add(bed(), (x, -20.8, FLOOR), 180)
        i.add(curtain(3.4), (x - 2.0, -20.8, FLOOR), 90)
    i.add(wall_shelf(4, 'bottles', 2.0), (-20, -11.75, FLOOR))
    i.add(counter(3, '#e9e4d8', teal), (-26, -13.6, FLOOR))
    sign(i, 'exam', -12.12, -16.4, 2.95, 1.6, -90)
    # ward
    for k in range(6):
        x = -33 + k * 5.2
        i.add(bed(), (x, 6.2, FLOOR))
        if k:
            i.add(curtain(2.6), (x - 2.6, 6.0, FLOOR), 90)
        poster(i, f'art{k % 4}', x + 2.0 if k < 5 else x + 1.8, 7.62, 2.3, 0.6)
    for x in (-25.2, -20, -14.8, -7.2):
        i.add(bed(), (x, -7.2 + 0.1, FLOOR), 180)
        i.add(curtain(2.6), (x - 1.6, -7.0, FLOOR), 90)
    # coloured floor under the beds, linen and trolleys between them
    for v0, v1 in ((3.4, b - 0.1), (-8.4, -5.0)):
        i.poly('pl_tile', box(x0 + 0.4, v0, -4.2, v1), FLOOR + 0.02, '#a9cfc9', NOCOL)
    for x, v, c in ((-24.5, 1.6, '#e58a4e'), (-8.4, 1.0, '#3a9a92'), (-9.0, -3.0, '#e9e4d8'), (-27.0, -2.0, '#3a9a92')):
        i.box('plain', (x, v, FLOOR + 0.12), (0.9, 0.55, 0.75), colour=c, role=NOCOL, grade=(0.75, 1))
        i.box('plain', (x, v, FLOOR + 0.92), (0.95, 0.6, 0.05), colour=STEEL, role=NOCOL)
        i.box('plain', (x, v, FLOOR + 0.97), (0.5, 0.4, 0.2), colour=WHITE, role=NOCOL)
        i.box('plain', (x, v, 0), (0.95, 0.6, 1.0), role=COL)
    i.add(chairs(4, '#e58a4e'), (-4.5, -0.5, FLOOR), -90)
    wall_painting(i, (-4.12, 5.6), (-4.12, 2.2), 1.2, 3.1, dt.mural_blooms, 4)
    wall_painting(i, (x0 + 0.42, -2.9), (x0 + 0.42, 2.6), 1.0, 3.1, dt.mural_sunset, 6)
    # the nurses' island
    i.add(counter(6, '#e9e4d8', teal), (-16, -2.2, FLOOR))
    i.add(counter(6, '#e9e4d8', teal), (-16, 1.2, FLOOR), 180)
    for x in (-17.4, -14.6):
        i.add(desk('#e9e4d8'), (x, -0.8, FLOOR), 180)
    for x in (-19.6, -12.4):
        i.box('pl_stucco', (x, -0.5, 0), (0.5, 0.5, H), colour='#a9ccc6', grade=(0.7, 1))
    i.add(counter(3.4, '#e9e4d8', teal), (-30, -3.2, FLOOR), 90)
    i.add(desk('#e9e4d8'), (-32.5, -3.2, FLOOR), 90)
    sign(i, 'ward', -27.7, -8.72, 2.9, 1.6)
    sign(i, 'ward', -11.7, -8.72, 2.9, 1.6)
    # operating room
    i.add(surgery(), (4, 0.4, FLOOR))
    i.add(cabinet('bottles', 4, 2.0, 0.5), (0.5, b - 0.3, FLOOR))
    i.add(cabinet('screen', 1.2, 0.85, 0.5), (8, 3.5, FLOOR), 0)
    for k in range(3):
        poster(i, 'xray', 12.86, -3 + k * 1.3, 1.9, 0.9, -90)
    i.add(counter(4, '#dfe6e4', STEEL), (-3.4, 1, FLOOR), 90)
    sign(i, 'operating', 4.3, -8.72, 2.9, 2.2)
    for k, x in enumerate((-1.5, 10.5)):            # scrub sinks and gas bottles
        i.add(cabinet('lockers', 1.9, 1.9, 0.5), (x, -8.2, FLOOR), 180)
    i.box('plain', (4, 0.4, FLOOR), (5.6, 5.6, 0.02), colour='#7fb0a8', role=NOCOL)
    for v in (-4.6, -3.9, -3.2):
        i.tube('plain', [(12.5, v, FLOOR), (12.5, v, 1.3), (12.5, v, 1.45)], [0.16, 0.16, 0.05], 8, '#4e8f5e' if v == -3.9 else '#dfe6e6')
    # staff room: duty and lockers
    i.add(cabinet('lockers', 7, 2.0), (18, b - 0.35, FLOOR))
    i.add(table(2.2, 1.0), (26, 1, FLOOR))
    for x, y, t in ((25.4, 0, 180), (26.6, 0, 180), (25.4, 2, 0), (26.6, 2, 0)):
        i.add(chair('#3a9a92'), (x, y, FLOOR), t)
    i.add(sofa('#3a7f86', 2.6), (31.1, -4, FLOOR), -90)
    i.add(counter(3, '#e9e4d8', DARK), (16, -5, FLOOR), 90)
    poster(i, 'notices', 13.12, 2, 1.9, 1.8, 90)
    sign(i, 'staff', 22.3, -8.72, 2.9, 1.6)
    # --- grounds
    y = s.yard
    for q in (box(-55, 13, 39.5, 47.5), box(33.4, -23, 39.5, 13), box(39.5, 9, 55, 47.5)):      # the drive round the back
        y.poly('pl_concrete', q, YARD + 0.02, '#85868a', NOCOL, cell=12)
    for k in range(22):
        y.poly('plain', box(-50 + 4 * k, 30.9, -48 + 4 * k, 31.05), YARD + 0.05, WHITE, NOCOL)
    for u, v, t in ((36.4, -14, 0), (36.4, 4, 0), (20, 34, 90), (-25, 34, 90), (-10, 27.5, -90)):
        arrow(y, u, v, t)
    bed_of(s, -30, 9.4, 28, 12.0, ('olive_tree', 'fan_palm', 'jacaranda_tree', 'olive_tree', 'fan_palm', 'jacaranda_tree', 'olive_tree'), ('bush', 'agave', 'flowers_pink'))
    for u in (-28, 6):                              # islands with shade trees between the rows of the staff car park
        bed_of(s, u, 21.5, u + 20, 24.0, ('plane_tree', 'plane_tree', 'plane_tree'), ('grass', 'agave', 'bush'))
        stalls(y, u + 1, 18.9, 6, deep=5.2)
    # the healing garden: lawn, a ring path, trees and benches beside the wards
    garden = box(41, -21, 54.5, 7)
    y.prism('pl_stone', ring(garden, 0, 0.3), -0.3, 0.4, 'pl_stone', '#d8cdb8', '#d8cdb8')
    y.poly('plain', garden.buffer(-0.28, join_style='mitre'), 0.22, '#74894c')
    walk = Point(47.7, -7).buffer(4.6, quad_segs=5)
    y.poly('pl_tile', unary(walk.difference(Point(47.7, -7).buffer(2.8, quad_segs=5)), box(41, -8, 43.4, -6)), 0.25, '#e2d6c0', NOCOL)
    grow(s, 'fig_tree', 47.7, -7, 0.85, 0.2)
    for u, v, name in ((44, 3.5, 'jacaranda_tree'), (51.5, 3.8, 'olive_tree'), (51.8, -17.6, 'jacaranda_tree'), (44, -17.5, 'olive_tree')):
        grow(s, name, u, v, 0.85, 0.2)
    for k in range(9):
        a = k * math.tau / 9
        grow(s, ('flowers_pink', 'agave', 'flowers_red')[k % 3], 47.7 + 6 * math.cos(a), -7 + 6 * math.sin(a), 0.8, 0.2)
    for u, t in ((47.7, 180), (47.7, 0)):
        y.add(bench(), (u, -7 + (5.3 if t == 0 else -5.3), 0.25), t)
    # ambulances ready at the back door, gas tanks and a generator behind mesh
    for u in (-52, -48.2):
        y.add(car('ambulance', '#f7f7f4'), (u, 17, YARD), 180)
    stalls(y, -53.9, 14.2, 4, wide=3.8, deep=6)
    fence(y, [(41, 11), (54, 11), (54, 19), (41, 19), (41, 14)], 2.2)
    for u in (44, 47):
        y.tube('plain', [(u, 15, 0.2), (u, 15, 0.6), (u, 15, 4.4), (u, 15, 4.9)], [0.7, 1.05, 1.05, 0.4], 12, '#eef0ee')
        y.box('plain', (u, 15, 0), (1.8, 1.8, 4), role=COL)
    y.box('pl_metal', (51, 15, -0.1), (3.4, 2.2, 2.2), colour='#5f8d88', grade=(0.65, 1))
    for name, u, v, t in (('hatchback_white', -20.6, 16.2, 0), ('suv_black', -14.9, 16.2, 180), ('sedan_white', 13.2, 16.2, 0), ('sedan_navy', 18.9, 16.2, 180),
                          ('van_white', -40, 42.7, 0), ('hatchback_red', -23, 42.7, 180), ('pickup_white', 5, 42.7, 0), ('sedan_black', 16.2, 42.7, 180), ('suv_sand', 33, 42.7, 0)):
        grow(s, name, u, v, 1.0, YARD, t)
    for x, v in ((-36, 26), (0, 22.7), (30, 26), (40.3, 24)):
        lamp_post(y, x, v, high=5.0)
    stalls(y, -52, 40, 34, deep=5.4)
    stalls(y, 40, -44, 5)
    for x, kind, paint in ((-46.4 - 1.4, 'sedan', '#8a9299'), (-34.2, 'suv', '#e6e2d6'), (-9, 'compact', '#3f7f86'), (24.6, 'sedan', '#7b2f2f')):
        y.add(car(kind, paint), (x, 42.7, YARD), 180)
    y.add(car('ambulance', '#f7f7f4'), (-45, -30, YARD), 0)
    for u0, u1 in ((-22, -14), (18, 27)):           # green rooms beside the way in
        bed_of(s, u0, -48, u1, -44, ('olive_tree', 'olive_tree'))
        bed_of(s, u0, -30.5, u1, -27.5, ('olive_tree',), ('flowers_pink', 'bush'))
        for x, t in ((u0 + 0.6, -90), (u1 - 0.6, 90)):
            y.add(bench(), (x, -38, YARD), t)
        grow(s, 'jacaranda_tree', (u0 + u1) / 2, -37.5, 0.75)
        y.prism('pl_stone', ring(Point((u0 + u1) / 2, -37.5).buffer(1.2, quad_segs=3), 0, 0.3), -0.2, 0.42, 'pl_stone', '#d8cdb8', '#d8cdb8')
    for x in (-10.2, 14.2):
        for v in (-46, -40, -34):
            grow(s, 'fan_palm', x, v, 0.8)
            lamp_post(y, x, v + 3, '#fff6e0', 3.0, '#5f7f80')
    for x in (-6.5, 8.5):
        y.add(bench(), (x, -38, YARD), 90 if x < 0 else -90)
    for name, u, t in (('taxi_cab', 30.4, 0), ('sedan_silver', 36.0, 180)):
        grow(s, name, u, -40, 1.0, YARD, t)
    for k in range(5):                              # bollards keep the forecourt for walkers
        y.add(bollard('#0f8288'), (-3.2 + k * 2.1, -48.6, YARD))
    y.add(totem('hospital', high=6.0, colour=teal), (-19, -49, 0))
    y.add(bin_box('#3f7f86'), (40, 12, YARD), 90)
    s.mark('ems.reception', -1, -17.6)
    s.mark('duty.ems', 18, 5.6)
    for k in range(8):
        s.mark(f'spawn.hospital_{k + 1}', -6 + 4.5 * (k % 4), -38 - 4 * (k // 4), 180, YARD + 0.02)
    s.mark('ems.garage', -31, -34, 180, YARD)
    for u, v in ((-1, -19), (21, -17), (-20, -17), (-20, -1), (4, 0), (21, 0), (-31, -34)):
        s.lamp(u, v, H, '#f4f3e2' if v > -30 else '#ffd9b0')
    s.camera('hospital_front', (24, -62, 1.8), (-8, -24, 7), 16)
    s.finish(box(x0, y0, x1, y1), '#cfe3e2')


def city_hall(world):
    s = Site(world, 'city_hall', 'City Hall')
    paint = ('pl_stucco', '#f0e6d0', '#a58a70')
    inner = functools.partial(partition, s.inside, finish=paint, back=paint)
    stone, lime = ('pl_stone', '#efe4cc'), '#e9dec6'
    s.pave(box(-48, -42, 48, 42), '#c2b8a4', 'pl_tile')
    y, m, i = s.yard, s.shell, s.inside
    # the forecourt: a banded walk to the portico and a compass in the stone
    for x in (-5.2, 5.2):
        y.poly('pl_tile', box(x - 0.5, -41.4, x + 0.5, -27.0), YARD + 0.03, '#a8674a', NOCOL)
    for v in (-40.4, -28.0):
        y.poly('pl_tile', box(-4.7, v - 0.5, 4.7, v + 0.5), YARD + 0.03, '#a8674a', NOCOL)
    rose = Point(0, -34.2).buffer(4.3, quad_segs=8)
    y.poly('pl_tile', rose, YARD + 0.03, '#5f8d88', NOCOL)
    for turn, long, colour in ((45, 2.9, '#c9925c'), (0, 4.2, '#f4ead0')):
        for k in range(4):
            a = math.radians(turn + 90 * k)
            tip = [(long * math.cos(a), -34.2 + long * math.sin(a)), *((0.8 * math.cos(a + e), -34.2 + 0.8 * math.sin(a + e)) for e in (0.785, -0.785))]
            y.poly('pl_tile', Polygon([tip[0], tip[1], (0, -34.2), tip[2]]), YARD + (0.05 if turn else 0.07), colour, NOCOL)
    # --- the grand stair down to Plaza Street: the lot stands high above it
    street = plan.height(s.x, s.y - 42 - 6.4) + 0.15 - s.z
    n = math.ceil(-street / 0.155)
    for k in range(n):                              # solid steps, each a slab down to the ground
        z = YARD - (k + 1) * (YARD - street) / n
        v = -43.0 - k * 0.29
        y.box('pl_stone', (0, v - 0.145, z - 0.7), (26, 0.29, 0.7), colour=rgb(lime) * (0.93 if k % 2 else 1), faces='st', grade=(0.35, 0.72))
    y.box('pl_stone', (0, -42.5, -0.7), (26, 1.0, 0.7 + YARD), colour=lime, faces='st')
    for x in (-13.6, 13.6):
        y.box('pl_stone', (x, -45.4, street - 0.6), (1.2, 6.0, 0.9 - street), colour=lime, grade=(0.5, 1))
        y.box('plain', (x, -45.4, 0.3), (1.5, 6.3, 0.16), colour='#f4ecd8', role=NOCOL)
        column(y, x, -47.4, 0.45, 3.2, 0.13, 'plain', '#2f3a38')
        m.tube('plain', [(x, -47.4, 3.2), (x, -47.4, 3.4), (x, -47.4, 3.75), (x, -47.4, 3.95)], [0.1, 0.27, 0.27, 0.05], 8, '#fff3d0')
    for x0, x1 in ((-47.6, -14.3), (14.3, 47.6)):   # balustrade along the terrace
        y.box('pl_stone', ((x0 + x1) / 2, -41.7, -0.6), (x1 - x0, 0.4, 0.8), colour=lime, grade=(0.6, 1))
        y.box('plain', ((x0 + x1) / 2, -41.7, 0.85), (x1 - x0, 0.45, 0.14), colour='#f4ecd8', role=NOCOL)
        for k in range(int((x1 - x0) / 0.55)):
            y.tube('plain', [(x0 + 0.3 + k * 0.55, -41.7, 0.2), (x0 + 0.3 + k * 0.55, -41.7, 0.5), (x0 + 0.3 + k * 0.55, -41.7, 0.85)],
                   [0.12, 0.09, 0.06], 5, '#efe6d2', NOCOL, False)
        y.box('plain', ((x0 + x1) / 2, -41.7, 0), (x1 - x0, 0.4, 1.0), role=COL)
    # --- body
    X0, Y0, X1, Y1, H = -30, -20, 30, 12, 6.0
    tall = lambda a, b, n: row(a, b, n, 1.6, 1.0, 4.6)
    shell(m, X0, Y0, X1, Y1, 9.0, t=0.5, out=stone, inn=paint, ceiling=H, foot=('pl_stone', '#b8ab92', 0.9), frame='#4b3a28',
          front=[*tall(1.5, 17, 4), door(24.4, 1.7, 3.2, 'double'), door(30, 2.6, 3.8, 'double'), door(35.6, 1.7, 3.2, 'double'), *tall(43, 58.5, 4)],
          back=tall(2, 58, 11), left=tall(2, 30, 6), right=tall(2, 30, 6))
    for x in np.arange(X0 + 1.4, X1, 3.875):        # pilasters between the windows
        if abs(x) > 12:
            m.box('pl_stone', (x, Y0 - 0.12, -0.5), (0.6, 0.3, 8.7), colour='#f6ecd6', role=NOCOL, grade=(0.6, 1))
    flat_roof(m, box(X0, Y0, X1, Y1), 9.0, 1.1, stone, cornice='#f0e6d0')
    # portico
    y.box('pl_stone', (0, -23.4, -0.5), (25, 7.0, 0.5 + FLOOR), colour=lime)
    for k in range(6):
        column(m, -10.5 + 4.2 * k, -25.4, FLOOR, 8.2, 0.55)
    m.box('pl_stone', (0, -23.3, 8.2), (24.6, 6.4, 1.2), colour=stone[1], grade=(0.8, 1))
    sign(m, 'cityhall', 0, -26.55, 8.8, 9.0, back='#cfc4ad', depth=0.1)
    upright(m, 'pl_stone', Polygon([(-12.8, 0), (12.8, 0), (0, 3.6)]), (0, -26.4, 9.4), 0, 6.4, stone[1])
    upright(m, 'plain', Polygon([(-13.4, 0), (13.4, 0), (13.4, 0.25), (0, 4.05), (-13.4, 0.25)]).difference(Polygon([(-11, 0.35), (11, 0.35), (0, 3.4)])),
            (0, -26.75, 9.4), 0, 0.5, '#f6eeda', NOCOL)
    poster(m, 'clock', 0, -26.5, 10.7, 1.9)
    # dome on a drum with windows
    cylinder(m, 'pl_stone', 0, -4, 9.0, 10.6, 7.4, stone[1], segs=6)
    cylinder(m, 'pl_stone', 0, -4, 10.6, 13.6, 6.7, '#f0e4ca', segs=6)
    cylinder(m, 'pl_stucco', 0, -4, 13.6, 18.4, 6.0, '#f3e8d0', segs=6)
    for k in range(12):
        a = math.tau * (k + 0.5) / 12
        side = Mesh()
        picture(side, GOODS, f'glass{k % 4}', (-0.7, 0), (0.7, 0), 14.6, 17.4)
        side.tube('plain', [(1.55, 0.1, 13.6), (1.55, 0.1, 18.3)], 0.24, 6, '#f6eeda', NOCOL, False)
        m.add(side, (6.02 * math.sin(a), -4 - 6.02 * math.cos(a), 0), math.degrees(a))
    p = [(0, -4, 18.4), (0, -4, 18.9), *[(0, -4, 18.9 + 6.2 * math.sin(t)) for t in np.linspace(0.1, 1.45, 7)]]
    m.tube('plain', p, [6.5, 6.5, *[6.1 * math.cos(t) for t in np.linspace(0.1, 1.45, 7)]], 24, '#5e9a8a', SOLID, True)
    m.tube('plain', [(0, -4, 24.9), (0, -4, 26.6), (0, -4, 26.8), (0, -4, 27.8), (0, -4, 31)], [0.9, 0.8, 1.0, 0.25, 0.03], 8, '#e8d9a8')
    for x, c in ((-8.4, '#1d6f7a'), (-2.8, '#b8863a'), (2.8, '#b8863a'), (8.4, '#1d6f7a')):     # banners behind the pillars
        m.box('plain', (x, -20.42, 4.0), (1.3, 0.05, 3.6), colour=c, role=NOCOL)
        m.box('plain', (x, -20.47, 4.3), (0.9, 0.04, 0.9), colour='#f4ead0', role=NOCOL)
        m.box('plain', (x, -20.47, 6.3), (0.9, 0.04, 0.35), colour='#f4ead0', role=NOCOL)
    # --- rooms: hall in the middle, wings at the sides
    a, b = Y0 + 0.5, Y1 - 0.5
    marble = ('pl_tile', '#e4d6bb')
    room(i, -12, a, 12, b, H, marble)
    room(i, X0 + 0.5, a, -12, b, H, ('pl_wood', '#8f7560'), lamps=(3, 4))
    room(i, 12, a, X1 - 0.5, b, H, ('pl_wood', '#8f7560'), lamps=(3, 4))
    inner((-12, a), (-12, b), H, [(4, 6.4, FLOOR, 3.0, 'double'), (14, 16.4, FLOOR, 3.0, 'open')])
    inner((12, a), (12, b), H, [(4, 6.4, FLOOR, 3.0, 'double'), (14, 16.4, FLOOR, 3.0, 'open')])
    for x in (-8, 8):
        for v in (-13, -5, 3):
            column(i, x, v, FLOOR, H - 0.4, 0.45, 'pl_stucco', '#f1e3c6')
    # dark borders and a compass rose in the marble
    floor = box(-12, a, 12, b)
    i.poly('pl_tile', ring(floor, -1.2, 0.5), FLOOR + 0.02, '#8f6a50', NOCOL)
    rose = Point(0, -9.2)
    i.poly('pl_tile', rose.buffer(3.6, quad_segs=6).difference(rose.buffer(3.2, quad_segs=6)), FLOOR + 0.03, '#8f6a50', NOCOL)
    for k in range(8):
        far, t = (3.1 if k % 2 == 0 else 2.0), k * math.tau / 8
        for side, c in ((-1, '#2f6f74'), (1, '#c99a4a')):
            q = [(0, 0), (far * math.sin(t), far * math.cos(t)), (0.75 * math.sin(t + side * 0.39), 0.75 * math.cos(t + side * 0.39))]
            i.poly('plain', translate(Polygon(q), 0, -9.2), FLOOR + 0.03 + 0.02 * (k % 2 == 0), c, NOCOL)
    # wall pillars, a skirting and a moulding break the long walls
    for side in (-1, 1):
        for v in (-17.6, -9.9, -2.9, 3.6, 9.6):
            i.box('pl_stucco', (side * 11.8, v, 0), (0.28, 0.8, H), colour='#f6ead0', role=NOCOL, grade=(0.75, 1))
            i.box('plain', (side * 11.75, v, H - 0.9), (0.42, 1.0, 0.25), colour='#c9a95e', role=NOCOL)
        i.box('plain', (side * 11.84, (a + b) / 2, H - 0.42), (0.3, b - a, 0.3), colour='#f8eed8', role=NOCOL)
    wall_painting(i, (-11.9, -9.2), (-11.9, -6.0), 1.6, 3.9, dt.mural_arcs)
    wall_painting(i, (11.9, -6.0), (11.9, -9.2), 1.6, 3.9, dt.mural_whale)
    # daylight from the dome falls through a glass ceiling
    i.box('plain', (0, -9.2, H - 0.12), (7.0, 6.4, 0.1), colour='#fffdf0', role=NOCOL, faces='b')
    for k in range(6):
        i.box('plain', (-3.5 + 1.4 * k, -9.2, H - 0.2), (0.09, 6.4, 0.1), colour='#7a6a48', role=NOCOL)
    for k in range(5):
        i.box('plain', (0, -12.4 + 1.6 * k, H - 0.2), (7.0, 0.09, 0.1), colour='#7a6a48', role=NOCOL)
    for v in (-13, -5, 3):                          # beams, and brass lamps on chains
        i.box('pl_stucco', (0, v, H - 0.45), (24, 0.6, 0.46), colour='#e2d3b2', role=NOCOL, faces='nsb', grade=(0.8, 0.7))
    for v in (-1,):
        i.tube('plain', [(0, v, H), (0, v, 4.4)], 0.03, 4, '#8a7440')
        i.tube('plain', [(0, v, 3.95), (0, v, 4.05), (0, v, 4.4)], [0.75, 0.95, 0.3], 12, '#fff2d0')
    i.add(counter(9, WOOD, '#e9dfc8', high=1.1), (0, 2.2, FLOOR))
    for x in (-3, 0, 3):
        i.add(desk(WOOD), (x, 4.6, FLOOR), 180)
    panelling(i, -6.2, 6.2, b - 0.05, H - 0.3, '#7a5a42')
    wall_painting(i, (-4.6, b - 0.2), (4.6, b - 0.2), 1.7, 4.9, dt.mural_sunset, 5)
    for x in (-5.5, 5.5):
        i.add(plant(2.2), (x * 1.9, b - 0.7, FLOOR))
        i.add(plant(2.2), (x * 1.9, a + 0.8, FLOOR))
        i.add(bench(), (x * 1.75, -9, FLOOR), -90 if x > 0 else 90)
        i.add(bench(), (x * 1.75, -1, FLOOR), -90 if x > 0 else 90)
    sign(i, 'reception', 0, 2.2, 3.4, 2.8, back=WOOD)
    sign(i, 'jobs', -11.88, -14.3, 3.4, 2.4, 90, back=WOOD)
    sign(i, 'permits', -11.88, -4.3, 3.4, 2.4, 90, back=WOOD)
    sign(i, 'council', 11.88, -14.3, 3.4, 2.4, -90, back=WOOD)
    # west wing: job centre
    for v in (-12, -7.5, -3, 1.5):
        i.add(desk(WOOD, 1.8), (-19.5, v, FLOOR), -90)
        i.add(chair('#7a4a2e'), (-20.8, v, FLOOR), -90)
    for v in (-10, -1):
        i.add(gondola(5, 'books', 'books', 1.9), (-22.2, v, FLOOR), 90)
    i.poly('plain', box(-29, -16, -14.5, 8), FLOOR + 0.02, '#6f7f78', NOCOL)
    for v in (-14, -9.5, -5, 0, 5):
        i.add(desk(WOOD, 1.8), (-25, v, FLOOR), 90)
        i.add(chair('#7a4a2e'), (-23.7, v, FLOOR), 90)
        i.add(wall_shelf(2.4, 'books', 2.4, WOOD), (X0 + 0.75, v + 2.2, FLOOR), 90)
    i.add(chairs(5, '#7a4a2e'), (-18, a + 0.6, FLOOR), 180)
    poster(i, 'notices', -12.12, -9.5, 1.9, 2.6, -90)
    # east wing: council chamber
    for k in range(3):
        for x in (17.5, 23.5):
            i.add(chairs(7, '#7a2f2a'), (x, -4 - k * 2.4, FLOOR), 180)
    i.add(table(7.0, 1.1, WOOD), (20.5, 5.5, FLOOR))
    for x in np.arange(17.8, 23.5, 1.35):
        i.add(chair('#7a2f2a'), (x, 6.6, FLOOR))
    for k in range(3):
        poster(i, f'art{k + 1}', 15.5 + k * 5, b - 0.04, 3.3, 2.0)
    # --- terrace
    for x in (-20, 20):
        y.add(flagpole('#1d6f7a' if x < 0 else '#b8863a', 11), (x, -36, YARD))
    for x in (-15.4, 15.4):                         # the city's founders in bronze, either side of the steps
        y.box('pl_stone', (x, -33, -0.3), (1.9, 1.9, 2.1), colour=lime, grade=(0.6, 1))
        y.box('plain', (x, -33, 1.8), (2.2, 2.2, 0.16), colour='#f4ecd8', role=NOCOL)
        bronze(y, x, -33, 1.96, -1 if x < 0 else 1)
    for x in (-34, -24, 24, 34):
        y.box('pl_stone', (x, -24, -0.3), (1.5, 1.5, 0.85), colour=lime, grade=(0.6, 1))
        grow(s, 'cypress_tree', x, -24, 0.8, 0.5)
    for x in (-9, 9):
        for v in (-39, -30.5):
            lamp_post(y, x, v)
    for x in (-38, -28, 28, 38):
        y.prism('pl_stone', ring(box(x - 4, -36, x + 4, -26), 0, 0.4), -0.3, 0.5, 'pl_stone', lime, lime, grade=(0.6, 1))
        y.poly('plain', box(x - 3.7, -35.7, x + 3.7, -26.3), 0.35, '#74894c')
        for k in range(4):
            y.add(planter(3.0, 0.8, '#6e5a3c'), (x + (-1.8, 1.8)[k % 2], -33.5 + (k // 2) * 5, 0.05))
        y.add(bench(), (x, -37.0, YARD))
    s.mark('city_hall', 0, 0.9)
    for u, v in ((0, -12), (0, 0), (-21, -4), (21, -4)):
        s.lamp(u, v, H, '#ffe0ac', 12)
    s.lamp(0, -23.5, 8.0, '#ffdca0', 12, 0.6)
    s.camera('city_hall_steps', (15, -66, 1.8), (-1, -20, 7.5), 16)
    s.camera('city_hall_inside', (6, -18, 1.8), (-3, 8, 2.8), 15)
    s.finish(box(X0, Y0, X1, Y1).union(box(-12, -26, 12, -20)), '#e3cf9f')


def bronze(m, x, y, z, side):
    """A standing figure in a long coat, one arm raised, nearly twice life size."""
    c = '#5c6b55'
    m.tube('plain', [(x, y, z), (x, y, z + 0.5), (x, y, z + 1.5), (x, y, z + 2.2), (x, y, z + 2.45), (x, y, z + 2.6)], [0.42, 0.46, 0.30, 0.42, 0.34, 0.12], 8, c)
    m.tube('plain', [(x, y, z + 2.55), (x, y, z + 2.7), (x, y, z + 2.95), (x, y, z + 3.1)], [0.12, 0.2, 0.2, 0.08], 8, c)
    m.tube('plain', [(x - side * 0.38, y, z + 2.35), (x - side * 0.75, y - 0.2, z + 2.6), (x - side * 1.05, y - 0.35, z + 3.05)], [0.14, 0.11, 0.08], 6, c)
    m.tube('plain', [(x + side * 0.38, y, z + 2.35), (x + side * 0.55, y - 0.1, z + 1.85), (x + side * 0.3, y - 0.35, z + 1.6)], [0.14, 0.12, 0.09], 6, c)
    m.box('plain', (x, y, z), (0.8, 0.8, 3.0), role=COL)


def bank(world):
    s = Site(world, 'bank', 'Halyard Bank')
    paint = ('pl_stucco', '#f0e4ca', '#7d9488')
    inner = functools.partial(partition, s.inside, finish=paint, back=paint)
    stone, green, brass = ('pl_stone', '#e3d8c2'), '#1f5a4b', '#c9a64e'
    s.pave(box(-24, -30, 24, 30), '#beb8ad')
    s.pave(box(-20, -29.9, 20, -24), '#d9cdb6', 'pl_tile', YARD + 0.02)
    s.approach(-20, 20, colour='#c4b9a5')
    m, i = s.shell, s.inside
    x0, y0, x1, y1, H = -19, -24, 19, 14, 6.2
    # --- art deco front: a tall framed portal between stone piers
    shell(m, x0, y0, x1, y1, 9.0, t=0.5, out=stone, inn=paint, ceiling=H, frame='#6b5524', foot=('pl_stone', '#2c4a42', 1.0),
          front=[*row(1.5, 13, 3, 2.2, 1.2, 5.4, 'shop'), (17.6, 20.4, FLOOR, 3.0, 'double'), (15.6, 22.4, 3.3, 7.6, 'shop'),
                 *row(25, 36.5, 3, 2.2, 1.2, 5.4, 'shop')],
          left=[*row(3, 11, 2, 1.8, 1.2, 4.6), *row(21, 36, 4, 1.8, 1.2, 4.6)], right=[*row(2, 17, 4, 1.8, 1.2, 4.6), *row(27, 35, 2, 1.8, 1.2, 4.6)],
          back=[door(5, 1.6)])
    for x in (-17.7, -13.85, -10.1, -6, 6, 10.1, 13.85, 17.7):
        m.box('pl_stone', (x, y0 - 0.25, -0.5), (1.1, 0.55, 10.0), colour='#efe5d0', role=NOCOL, grade=(0.6, 1))
        m.box('plain', (x, y0 - 0.25, 9.5), (1.25, 0.7, 0.3), colour=brass, role=NOCOL)
    for x in (-3.9, 3.9):                           # stepped portal
        for k, (w, d, h) in enumerate(((1.0, 1.2, 8.6), (0.7, 0.8, 9.8), (0.6, 0.5, 10.9))):
            m.box('pl_stone', (x + math.copysign(k * 0.75, x), y0 - d / 2, -0.5), (w, d, h), colour='#f3ead6', grade=(0.6, 1), role=NOCOL)
    m.box('pl_stone', (0, y0 - 0.1, 7.7), (8.8, 1.1, 3.3), colour='#f3ead6')
    sign(m, 'bank', 0, y0 - 0.75, 8.6, 7.6, back=green)
    poster(m, 'clock', 0, y0 - 0.72, 10.1, 1.1)
    flat_roof(m, box(x0, y0, x1, y1), 9.0, 0.7, stone, cornice='#e9dcc0')
    for x, v in ((-10, 4), (-6, 4), (9, 6)):
        m.add(roof_unit(3), (x, v, 9.0))
    # --- rooms
    a, b = y0 + 0.5, y1 - 0.5
    room(i, x0 + 0.5, a, x1 - 0.5, -5, H, ('pl_tile', '#d8c7a4'), lamps=(5, 3))
    room(i, x0 + 0.5, -5, -7, b, H, ('pl_wood', '#8f7560'), lamps=(2, 3))
    room(i, -7, -5, 7, 1.5, H, ('pl_tile', '#d8c7a4'), lamps=(3, 1))
    room(i, -7, 1.5, 7, b, H, ('pl_tile', '#8f979a'), ('pl_stucco', '#c9ccc8'), lamps=(3, 2))
    room(i, 7, -5, x1 - 0.5, b, H, ('pl_wood', '#8f7560'), lamps=(2, 3))
    inner((x0 + 0.5, -5), (-7, -5), H, [door(4, 1.6), (6, 10, 1.0, 2.6, 'shop')])
    inner((7, -5), (x1 - 0.5, -5), H, [(1.2, 5.2, 1.0, 2.6, 'shop'), door(8, 1.6)])
    steel = ('pl_metal', '#aeb6ba')
    inner((-7, -5), (-7, b), H, [door(3.2, 1.6)])
    inner((7, -5), (7, b), H)
    inner((-7, 1.5), (7, 1.5), H, [(5.5, 8.5, FLOOR, 3.0, 'open')], t=0.7, back=steel)
    # hall
    i.add(counter(9.5, green, brass, True), (-3.5, -7.4, FLOOR))
    for x in (-7, -3.6, -0.2):
        i.add(desk(WOOD), (x, -5.7 + 0.3, FLOOR), 180)
    sign(i, 'vault', 0, 1.1, 3.6, 2.4, back=brass)
    border = box(x0 + 1.5, a + 1.0, x1 - 1.5, -9.0)     # a dark frame and a brass star in the floor
    i.poly('pl_tile', border.difference(border.buffer(-0.55, join_style='mitre')), FLOOR + 0.02, '#4f7a6b', NOCOL)
    star = lambda r, k, turn: Polygon([(((r if j % 2 == 0 else r * k) * math.cos(j * math.pi / 8 + turn)),
                                        -15.6 + (r if j % 2 == 0 else r * k) * math.sin(j * math.pi / 8 + turn)) for j in range(16)])
    disc = Point(0, -15.6).buffer(3.4, quad_segs=8)
    i.poly('pl_tile', disc.difference(star(3.1, 0.5, 0)), FLOOR + 0.02, '#4f7a6b', NOCOL)
    i.poly('pl_tile', star(3.1, 0.5, 0), FLOOR + 0.02, '#d9b768', NOCOL)
    for x in (x0 + 0.62, x1 - 0.62):                # piers with brass caps along the walls
        for v in (-21.5, -14.6, -9.4, -5.45):
            i.box('pl_stone', (x, v, 0), (0.3, 0.8, H), colour='#efe0bf', role=NOCOL, grade=(0.7, 1))
            i.box('plain', (x, v, H - 0.75), (0.36, 0.95, 0.22), colour=brass, role=NOCOL)
    for v0, v1, x0_, x1_ in ((-5.3, -5.09, x0 + 0.5, -7), (-5.3, -5.09, 7, x1 - 0.5)):
        i.box('plain', ((x0_ + x1_) / 2, (v0 + v1) / 2, 3.0), (x1_ - x0_, 0.12, 0.14), colour=brass, role=NOCOL)
    wall_painting(i, (-17.6, -5.1), (-8.2, -5.1), 3.35, 5.6, dt.mural_sunset, 2)
    wall_painting(i, (8.2, -5.1), (17.6, -5.1), 3.35, 5.6, dt.mural_arcs, 5)
    i.box('pl_stone', (0, 1.02, 4.1), (13.6, 0.12, 1.5), colour='#efe0bf', role=NOCOL)
    sign(i, 'bank', 0, 0.94, 4.4, 5.6, back=green)
    for x in (-6.2, 0, 6.2):                        # ring lamps on rods
        for v in (-17.8, -11.2):
            hoop = [(x + 0.95 * math.cos(t), v + 0.95 * math.sin(t), 4.35) for t in np.linspace(0, math.tau, 13)]
            i.tube('plain', hoop, 0.09, 5, '#fff3cf', NOCOL)
            for k in (0, 4, 8):
                i.tube('plain', [hoop[k], (x, v, H)], 0.02, 3, brass, NOCOL)
    for x in (-10, 10):
        i.add(sofa('#1f5548', 2.4), (x, -20.8, FLOOR), 180)
        i.add(sofa('#1f5548', 2.4), (x, -17.4, FLOOR))
        i.add(table(1.2, 0.7, WOOD), (x, -19.1, FLOOR))
        i.add(plant(2.0, brass), (x * 1.75, -22.6, FLOOR))
        column(i, x * 0.62, -13.5, FLOOR, H, 0.36, 'pl_stucco', '#e9d9b4')
    for v in (-7.2, -8.4):
        i.add(cash_machine(), (18.1, v, FLOOR), -90)
    # a coffered ceiling, rugs under the seats, writing tables, ropes to the counter
    for v in np.arange(-21.4, -6, 3.7):
        i.box('pl_stucco', (0, v, H - 0.42), (37, 0.4, 0.42), colour='#e6d3a8', role=NOCOL, faces='nsb')
    for x in np.arange(-15.5, 16, 6.2):
        i.box('pl_stucco', (x, -14.3, H - 0.38), (0.4, 18.2, 0.38), colour='#d9c492', role=NOCOL, faces='ewb')
    for x in (-10, 10):
        rug = box(x - 3.2, -21.9, x + 3.2, -16.3)
        i.poly('plain', rug, FLOOR + 0.035, '#8a4a3c', NOCOL)
        i.poly('plain', rug.buffer(-0.25, join_style='mitre').difference(rug.buffer(-0.4, join_style='mitre')), FLOOR + 0.05, '#e0c07a', NOCOL)
        for k in (-2.7, 2.7):
            i.add(chair('#8a5a44'), (x + k, -19.1, FLOOR), 90 if k > 0 else -90)
    for x in (-5.2, 5.2):                           # stand here to fill in a form
        i.add(counter(2.2, WOOD, brass), (x, -10.9, FLOOR), 90)
        i.tube('plain', [(x, -10.9, 1.1), (x, -10.9, 1.5), (x, -10.9, 1.52), (x, -10.9, 1.72)], [0.03, 0.03, 0.2, 0.09], 8, green)
    for v in (-9.7, -11.3):
        for x in np.arange(-3.4, 3.6, 1.7):
            i.tube('plain', [(x, v, FLOOR), (x, v, 1.0)], 0.035, 5, brass)
            if x < 3:
                i.tube('plain', [(x, v, 0.95), (x + 0.85, v, 0.72), (x + 1.7, v, 0.95)], 0.03, 4, '#7a2f38')
    for x in (-18.0, 18.0):                         # palms in brass tubs along the walls
        for v in (-17.9, -13.2):
            i.add(plant(2.3, brass), (x, v, FLOOR))
    # the clock everybody meets under, on the star
    i.prism('pl_stone', Point(0, -15.6).buffer(0.75, quad_segs=2), 0, 0.55, 'pl_stone', '#2c4a42', '#2c4a42')
    i.tube('plain', [(0, -15.6, 0.5), (0, -15.6, 0.8), (0, -15.6, 2.5), (0, -15.6, 2.7)], [0.34, 0.14, 0.11, 0.3], 10, brass)
    i.box('plain', (0, -15.6, 2.7), (0.86, 0.86, 0.9), colour=brass, role=NOCOL)
    i.tube('plain', [(0, -15.6, 3.6), (0, -15.6, 3.75), (0, -15.6, 4.05)], [0.5, 0.3, 0.02], 8, green)
    for k in range(4):
        q = rot2(90 * k) @ (0, -0.46)
        poster(i, 'clock', q[0], -15.6 + q[1], 3.15, 0.74, 90 * k)
    # behind the counter: files, a plant, a timber dado
    i.add(wall_shelf(4, 'books', 2.3, WOOD), (-6.65, -1.6, FLOOR), 90)
    i.add(wall_shelf(4, 'books', 2.3, WOOD), (6.65, -1.6, FLOOR), -90)
    for x, turn in ((-6.88, 90), (6.88, -90)):
        poster(i, 'art0' if x < 0 else 'art2', x, -1.7, 3.9, 2.4, turn)
    i.add(plant(2.0, brass), (3.9, 0.7, FLOOR))
    sign(i, 'staff', 3.4, -7.3, 1.35, 1.5)
    i.box('plain', (3.4, -7.4, 0.0), (3.6, 0.08, 1.0), colour=green, role=NOCOL)
    poster(i, 'art1', x0 + 0.54, -12, 2.7, 2.2, 90)
    poster(i, 'art3', x1 - 0.54, -12, 2.7, 2.2, -90)
    for k, v in enumerate((-19, -16, -9)):
        i.add(desk(WOOD), (-16 if k < 2 else 16.4, v if k < 2 else -15, FLOOR), 90 if k < 2 else -90)
    # vault: a round door on its hinge, deposit boxes, cash on trolleys
    lid = Mesh()
    lid.tube('plain', [(0, 0, -0.35), (0, 0, -0.1), (0, 0, 0.1), (0, 0, 0.3)], [1.3, 1.55, 1.55, 1.3], 20, '#b9c0c3', NOCOL)
    lid.tube('plain', [(0, 0, 0.3), (0, 0, 0.42)], 0.5, 12, brass, NOCOL)
    for k in range(4):
        r = np.array([math.cos(k * math.pi / 4), math.sin(k * math.pi / 4)]) * 0.8
        lid.tube('plain', [(*-r, 0.5), (*r, 0.5)], 0.045, 5, brass)
    for k in range(10):
        t = k * math.tau / 10
        lid.tube('plain', [(1.4 * math.cos(t), 1.4 * math.sin(t), 0), (1.72 * math.cos(t), 1.72 * math.sin(t), 0)], 0.08, 6, STEEL)
    for (ro, ma), chunks in lid.parts.items():      # stand it up beside the opening, swung open
        for p, uv, c in chunks:
            i.tris(ma, np.column_stack([-2.0 - p[:, 2], -0.1 + p[:, 0], 1.75 + p[:, 1]]), uv, c, ro)
    i.box('plain', (-2.0, -0.1, 0), (0.7, 2.6, 3.3), role=COL)
    for s0 in (-1.6, 1.6):
        i.box('plain', (s0, 1.5, 0), (0.2, 0.9, 3.1), colour=STEEL, role=NOCOL)
    i.box('plain', (0, 1.5, 3.0), (3.4, 0.9, 0.25), colour=STEEL, role=NOCOL)
    for x, turn in ((-6.6, 90), (6.6, -90)):
        i.add(cabinet('lockers', 9, 2.3, 0.5, '#8d979d'), (x, 8.3, FLOOR), turn)
    i.add(cabinet('lockers', 8, 2.3, 0.5, '#8d979d'), (0, b - 0.3, FLOOR))
    for x in (-2.2, 2.2):
        i.add(table(1.6, 0.9, '#9aa3a8'), (x, 7.5, FLOOR))
        for j in range(4):
            for k in range(2):
                i.box('plain', (x - 0.5 + j * 0.33, 7.35 + k * 0.3, FLOOR + 0.76), (0.28, 0.22, 0.1 + 0.05 * ((j + k) % 3)), colour='#7fa56a' if (j + k) % 3 else brass, role=NOCOL)
    # offices
    for x in (-13, 13):
        for v in (0.5, 8.5):
            i.add(desk(WOOD, 2.0), (x, v, FLOOR), 180)
            i.add(chair('#5a3b28'), (x - 0.5, v + 1.3 - 2.6, FLOOR), 180)
            poster(i, 'art0' if v < 5 else 'art2', math.copysign(18.46, x), v, 2.2, 1.4, -90 if x > 0 else 90)
        i.add(wall_shelf(5, 'books', 2.4, WOOD), (x, b - 0.27, FLOOR))
    # --- outside
    s.yard.add(cash_machine(), (-9.6, y0 - 0.75, YARD))
    for x in (-15, 15):
        s.yard.add(planter(5, 1.0, '#2c4a42'), (x, -26.6, 0))
    for x in (-3, -1, 1, 3):
        s.yard.add(bollard(brass), (x, -29.2, YARD))
    stalls(s.yard, -21, 24, 15, deep=5)
    s.yard.add(car('pickup', '#3c5a50'), (-11.2, 26.6, YARD), 180)
    s.mark('bank', -3.5, -8.7)
    s.mark('atm.bank', -9.6, y0 - 2.1, 0, YARD)
    for u, v in ((-4, -10), (10, -16), (-10, -18), (0, 7)):
        s.lamp(u, v, H, '#ffdfa6', 12)
    s.camera('bank_front', (-13, -43, 1.8), (2, -22, 5.2), 17)
    s.finish(box(x0, y0, x1, y1), '#7fa392')


def fire(world):
    s = Site(world, 'fire', 'Fire station')
    paint = ('pl_stucco', '#f1ead9', '#b98a7c')
    inner = functools.partial(partition, s.inside, finish=paint, back=paint)
    brick, red, cream, brass = ('pl_brick', '#ffffff'), '#a3231d', '#efe3c8', '#c9a64e'
    hose = Mesh()                                   # one rolled hose, its coupling in the middle
    hose.box('plain', (0, 0, -0.38), (0.76, 0.1, 0.76), colour='#d8c48e', role=NOCOL, grade=(0.75, 1))
    hose.box('plain', (0, 0, -0.12), (0.24, 0.16, 0.24), colour=brass, role=NOCOL)
    s.pave(box(-42, -42, 42, 42), '#bcb8b0')
    s.approach(-24, 6)
    m, i = s.shell, s.inside
    # --- three engine bays
    x0, y0, x1, y1, H = -26, -18, 4, 8, 5.6
    gates = [(1.6 + k * 9.6, 9.2 + k * 9.6, FLOOR, 4.6, 'roller') for k in range(3)]
    shell(m, x0, y0, x1, y1, 7.6, t=0.4, out=brick, inn=paint, ceiling=H, front=gates, frame=red,
          back=row(2, 28, 5, 2.4, 2.2, 4.2), left=row(3, 23, 4, 2.0, 2.0, 4.0), right=[door(22.6, 1.6, kind='open')])
    for k in range(3):                              # cream surrounds and bay numbers
        c = x0 + 5.4 + k * 9.6
        for d in (-4.25, 4.25):
            m.box('pl_stone', (c + d, y0 - 0.12, -0.3), (0.7, 0.35, 5.3), colour=cream, role=NOCOL, grade=(0.6, 1))
        m.box('pl_stone', (c, y0 - 0.12, 4.7), (9.2, 0.4, 0.55), colour=cream, role=NOCOL)
        poster(m, '123'[k], c, y0 - 0.36, 4.98, 0.5, atlas=SIGNS)
    sign(m, 'fire', -11, y0 - 0.2, 6.5, 11, back=red)
    flat_roof(m, box(x0, y0, x1, y1), 7.6, 0.8, brick, cornice=cream)
    # --- house on the right: gear room, day room; sleeping floor above
    hx0, hx1, hy0, hy1 = 4, 20, -15, 8
    shell(m, hx0, hy0, hx1, hy1, 3.9, out=brick, inn=paint, ceiling=3.5, foot=('pl_stone', cream, 0.6), frame=WHITE,
          front=[(1.2, 3.8, 0.9, 2.8, 'window'), door(6.2, 1.7), *row(8.5, 15.5, 2, 2.2, 0.9, 2.8)], right=row(2, 21, 5, 1.8, 0.9, 2.8), back=[*row(1, 9, 2, 1.8, 0.9, 2.8), door(13.5, 1.6)],
          left=[door(3.4, 1.6)])                    # straight from the day room to the engines
    blinds = lambda n, a, b: row(a, b, n, 1.6, 4.9, 6.8, 'blind')
    shell(m, hx0, hy0, hx1, hy1, 7.8, z0=3.9, out=brick, inn=None, front=blinds(5, 0.5, 15.5), right=blinds(6, 1, 22), back=blinds(5, 0.5, 15.5))
    m.prism('pl_stone', ring(box(hx0, hy0, hx1, hy1), 0.12, 0), 3.8, 4.15, 'pl_stone', cream, cream, NOCOL)
    hip_roof(m, hx0, hy0, hx1, hy1, 7.8, 3.4, 0.7, colour='#a8b0b0')
    # --- hose tower
    t = box(-1.5, 8, 4, 13.5)
    m.prism('pl_brick', t, -0.7, 16, None, grade=(0.65, 1))
    m.prism('pl_stone', ring(t, 0.15, 0), 12.6, 13.0, 'pl_stone', cream, cream, NOCOL)
    for k in range(4):
        side = Mesh()
        for x in (-1.3, 0, 1.3):
            side.wall('plain', (x - 0.4, -2.77), (x + 0.4, -2.77), 13.3, 15.3, colour='#23282b', role=NOCOL)
        poster(side, '7', 0, -2.79, 11.3, 1.8, atlas=SIGNS)
        m.add(side, (1.25, 10.75, 0), 90 * k)
    hip_roof(m, -1.5, 8, 4, 13.5, 16, 2.4, 0.5, colour='#a8b0b0')
    # --- inside
    room(i, x0 + 0.4, y0 + 0.4, x1 - 0.4, y1 - 0.4, H, ('pl_concrete', '#a7a7a2'), lamps=(6, 4))
    a, b = hy0 + 0.3, hy1 - 0.3
    room(i, hx0 + 0.3, a, hx1 - 0.3, -5, 3.5, ('pl_tile', '#c9b8a0'), lamps=(3, 2))
    room(i, hx0 + 0.3, -5, hx1 - 0.3, b, 3.5, ('pl_wood', '#a98f76'), lamps=(3, 3))
    inner((hx0 + 0.3, -5), (hx1 - 0.3, -5), 3.5, [door(5, 1.8, kind='open')])
    for k in range(3):
        c = x0 + 5.4 + k * 9.6
        for d in (-3.9, 3.9):
            i.poly('plain', box(c + d - 0.06, y0 + 0.5, c + d + 0.06, y1 - 1.8), FLOOR + MARK, '#f2c51d', NOCOL)
    i.add(fire_engine(), (x0 + 5.4, -5, FLOOR), 180)
    i.add(fire_engine(), (x0 + 15.0, -5, FLOOR), 180)
    i.add(cabinet('lockers', 9, 2.1), (x0 + 15, y1 - 0.75, FLOOR))
    sign(i, 'gear', x0 + 15, y1 - 0.5, 3.2, 2.0, back=red)
    i.add(workbench(4), (x0 + 24.6, y1 - 0.85, FLOOR))
    for k in range(7):                              # turnout coats on hooks
        i.box('pl_stucco', (x0 + 0.62, -12 + k * 0.6, 1.0), (0.3, 0.45, 0.95), colour='#c99a3c' if k % 3 else '#3a3a3c', role=NOCOL, grade=(0.7, 1))
        i.box('plain', (x0 + 0.62, -12 + k * 0.6, 2.05), (0.3, 0.3, 0.2), colour=red, role=NOCOL)
    i.box('plain', (x0 + 0.46, -5, 4.45), (0.05, 24.5, 0.45), colour=red, role=NOCOL)
    i.box('plain', (x1 - 0.46, -5, 4.45), (0.05, 24.5, 0.45), colour=red, role=NOCOL)
    for v in (-11.5, -4.5, 2.5):                    # rolled hoses on racks
        for k in range(3):
            i.add(hose, (x1 - 0.62, v + (k - 1) * 0.95, 1.75), 90)
        i.box('plain', (x1 - 0.6, v, 1.0), (0.3, 3.0, 0.08), colour=STEEL, role=NOCOL)
    wall_painting(i, (x1 - 0.42, 0.9), (x1 - 0.42, -2.9), 1.15, 2.75, dt.mural_whale, 3)
    for k in range(3):                              # which engine stands where
        c = x0 + 5.4 + k * 9.6
        i.box('plain', (c, y1 - 0.47, 4.35), (1.3, 0.08, 1.1), colour=red, role=NOCOL)
        poster(i, '123'[k], c, y1 - 0.54, 4.5, 0.75, atlas=SIGNS)
    keep = box(x0 + 21.9, -15.0, x0 + 27.3, y1 - 2.4)   # the empty bay: a red frame and a hatched end
    i.poly('plain', keep.difference(keep.buffer(-0.3, join_style='mitre')), FLOOR + 0.02, red, NOCOL)
    for k in range(6):
        i.poly('plain', box(x0 + 22.4 + k * 0.8, 3.4, x0 + 22.8 + k * 0.8, 5.0), FLOOR + 0.02, red, NOCOL)
    i.tube('plain', [(x1 - 1.6, -15.2, FLOOR), (x1 - 1.6, -15.2, H)], 0.05, 8, brass)
    i.poly('plain', Point(x1 - 1.6, -15.2).buffer(0.8, quad_segs=4), FLOOR + 0.04, '#2f3336', NOCOL)
    i.poly('plain', Point(x1 - 1.6, -15.2).buffer(0.55, quad_segs=4), H - 0.03, '#23282b', NOCOL)
    i.add(counter(3.4, red, cream), (10.5, -9.5, FLOOR))
    i.add(desk(), (10.5, -7.6, FLOOR), 180)
    i.add(chairs(3, '#8e2f2a'), (17.6, -14.2, FLOOR), 180)
    poster(i, 'map', 19.66, -9, 1.9, 2.0, -90)
    i.add(table(3.0, 1.1), (12, 0.5, FLOOR))
    for x in (10.9, 12, 13.1):
        i.add(chair('#8e2f2a'), (x, -0.5, FLOOR), 180)
        i.add(chair('#8e2f2a'), (x, 1.5, FLOOR))
    i.add(sofa('#6b3a30', 2.6), (18.9, 1, FLOOR), -90)
    i.add(counter(5, cream, DARK), (17, 7.2, FLOOR))
    i.add(cabinet('fridge', 1.4, 2.0), (13.2, 7.25, FLOOR))
    poster(i, 'art0', 4.36, 2, 1.9, 1.3, 90)
    poster(i, 'notices', 4.36, -2.5, 1.9, 1.8, 90)
    # --- apron
    for k in range(4):
        s.yard.poly('plain', box(x0 + 0.6 + k * 9.6 - 0.1, -40, x0 + 0.6 + k * 9.6 + 0.1, y0 - 0.3), YARD + MARK, '#e2b52c', NOCOL)
    picture_strip = box(x0, -41.5, x1, -40.9)
    s.yard.poly('plain', picture_strip, YARD + MARK, '#e2b52c', NOCOL)
    stalls(s.yard, 22, -36, 7)
    for x, kind, paint in ((23.4, 'pickup', '#7a2f2a'), (31.8, 'sedan', '#c9c2b0')):
        s.yard.add(car(kind, paint), (x, -33.3, YARD))
    s.yard.add(flagpole(red, 10), (9, -21, YARD))
    s.yard.add(planter(5, 0.9), (15.5, -16.4, 0))
    bed_of(s, 7.5, -40.5, 20.5, -35.5, trees=('fan_palm', 'jacaranda_tree'))
    for x in (x0 - 1.2, x1 + 1.0):
        lamp_post(s.yard, x, -26, high=4.2)
    s.yard.add(bench(), (7.2, -16.2, YARD))
    fence(s.yard, [(20, 7.8), (41.6, 7.8), (41.6, 41.6), (-41.6, 41.6), (-41.6, 7.8), (-26, 7.8)], 2.0)
    s.yard.add(bin_box('#8e2f2a'), (24, 11, YARD))
    for u, v in ((-20, -5), (-11, -5), (-2, -5), (12, 0)):
        s.lamp(u, v, H if u < 4 else 3.5, '#ffe9c4', 12)
    s.camera('fire_station', (10, -50, 1.8), (-8, -16, 5), 10)
    s.finish([box(x0, y0, x1, y1), box(hx0, hy0, hx1, hy1), t], '#c96a55')
