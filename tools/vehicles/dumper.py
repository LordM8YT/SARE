"""The haul truck: a cab over its front wheels and a steel tipper behind, of our
own design, after no real lorry."""
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
from sedan import smooth
from skin import Mesh, ramp, smax

SPINE, HEIGHT = (1.95, 2.30), 1.55
AXLES, HUB, WHEEL = (2.10, -1.65), 0.50, 0.50
TRACK, TYRES = 1.00, 1.45
ORIGIN = 0.86
ARCH = 0.585
BOTTOM = 0.52
LOW, LINING = (1.55, 9), (1.60, 1.30, 2.70)
RIMS = 'steel'
PLATE_TEXT = 'D1G 1T'
MIRROR, HANDLES = (2.72, 1.70), [(1.52, 1.44)]
WIPERS = [((-0.80, 1.60), (-0.02, 1.58)), ((0.04, 1.60), (0.82, 1.58))]
FIN = None
PLATE_AT = 0.86
FLOOR, WELLS = (1.24, 2.80), AXLES[:1]
CABIN = dict(driver=(1.72, 0.84), floor=1.14, back=None, dash=(1.72, 0.72), half=1.02,
             doors=((1.36, 2.66),), shelf=None, glass=2.36, sill=1.56, tall=1.05)
BACK, TOP = 1.20, 2.66


def sides(x, y, z):
    w = 1.165 - 0.05 * np.maximum((y - 2.2) / 0.8, 0) ** 3 - 0.085 * np.maximum(z - 1.55, 0) ** 1.2
    w = w - 0.018 * ramp(z, 1.18, 1.24) * (1 - ramp(z, 1.34, 1.40))
    r = np.hypot(y - AXLES[0], np.maximum(z - HUB, 0))
    return w + 0.035 * (1 - ramp(r, ARCH + 0.05, ARCH + 0.12))


def nose(x, z):
    y = 3.02 - 0.07 * (x / 1.1) ** 2 - 0.14 * (x / 1.1) ** 10
    y = y - 0.20 * np.maximum(z - 1.52, 0) ** 1.2
    return y + 0.075 * ramp(z, 0.55, 0.59) * (1 - ramp(z, 0.90, 0.98))


def shape(x, y, z):
    ends = smax(y - nose(x, z), BACK - y, 0.022)
    lid = z - TOP + 0.03 * (x / 1.0) ** 2 + 0.03 * (x / 1.05) ** 8 + 0.10 * ramp(y, 2.0, 2.9)
    return smax(smax(x - sides(x, y, z), ends, 0.032), lid, 0.030)


# Seen from the side: y, z.
WINDOW = Polygon(smooth([(2.76, 1.60), (2.72, 1.98), (2.66, 2.28), (2.58, 2.36), (1.52, 2.36), (1.46, 2.30), (1.46, 1.66), (1.52, 1.60)]))
DOOR = smooth([(2.82, 1.55), (2.80, 1.22), (2.62, 1.12), (1.50, 1.12), (1.40, 1.20), (1.40, 2.36), (1.48, 2.44), (2.60, 2.44), (2.72, 2.30)])
WELL = Point(AXLES[0], HUB).buffer(ARCH, 24)
# Seen from ahead: x, z.
SCREEN = Polygon([(-1, 1.54), (0.90, 1.54), (0.985, 1.60), (0.96, 1.95), (0.915, 2.27), (0.80, 2.345), (0.0, 2.36), (-1, 2.36)])
# Around the front: degrees from straight ahead, z.
HEADLAMP = smooth([(41, 0.87), (55, 0.87), (57, 0.80), (55, 0.70), (42, 0.70), (40, 0.78)])
GRILLE = smooth([(-46, 1.40), (46, 1.40), (47, 1.32), (45, 1.06), (-45, 1.06), (-47, 1.32)])
INTAKE = smooth([(-30, 0.84), (30, 0.84), (31, 0.77), (29, 0.68), (-29, 0.68), (-31, 0.77)])


def draw(skin, near):
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    skin.area('hole', 'side', WELL)
    if near:
        door = LineString([*DOOR, DOOR[0]]).difference(WELL.buffer(0.05))
        skin.gap('side', door, WINDOW.buffer(0.012))
    skin.area('window', 'side', WINDOW.buffer(-0.016) if near else WINDOW)
    skin.area('gloss', 'side', WINDOW)
    skin.area('window', 'ahead', SCREEN.buffer(-0.03) if near else SCREEN)
    skin.area('gloss', 'ahead', SCREEN)
    for name, polygon in [('headlamp', HEADLAMP), ('grille', GRILLE), ('intake', INTAKE)]:
        skin.area(name, 'nose', polygon)
    skin.area('black', 'side', unary_union([WELL.buffer(0.05), box(0, 0, 4, 0.62)]))
    skin.area('black', 'nose', box(-90, 0, 90, 1.0))
    if near:
        y = np.linspace(1.24, 2.86, 24)
        for z in (1.18, 1.21, 1.24, 1.34, 1.37, 1.40):
            skin.line('side', np.stack([y, 0 * y + z], 1))
        parts.flare(skin, (AXLES[0], HUB), ARCH, 2, 0.56)
        skin.frame('ahead', SCREEN, 0.02, 0.04, 0.06, 0.09)
        for z in (0.56, 0.575, 0.59, 0.90, 0.93, 0.955, 0.98):
            skin.line('nose', [(0, z), (84, z)])
        for x in (0.92, 0.96, 1.0, 1.03):
            skin.line('top', [(x, 1.24), (x, 2.6)])
        for y in (1.215, 1.235, 1.26, 2.62, 2.70, 2.76):
            skin.line('top', [(0, y), (0.98, y)])


def lamps(skin, out):
    t = np.linspace(-0.4, 1, 14)
    for degrees in (45, 52):
        parts.projector(skin, out, 'nose', (degrees, 0.80), (degrees - 38) * 0.6, 0, 2.2, 0.030)
    parts.strip(skin, out, 'amber', 'nose', [(43, 0.725), (48, 0.725), (54, 0.725)], 0.014, 0.012, 8)
    for z, wide in ((1.345, 46), (1.27, 46.3), (1.195, 45.6), (1.12, 45)):
        parts.strip(skin, out, 'satin', 'nose', np.stack([wide * t, 0 * t + z], 1), 0.010, 0.018, 8, 0.8)
    for z in (0.73, 0.79):
        parts.strip(skin, out, 'satin', 'nose', np.stack([29 * t, 0 * t + z], 1), 0.03, 0.010, 5)


def beacon(near):
    out, axis = Mesh(), np.array([0, 0, 1.0])
    sides = 16 if near == 0 else 7
    parts.lathe(out, 'black', [(0.0, 0.085), (0.035, 0.085), (0.035, 0.0)], sides, axis=axis)
    parts.lathe(out, 'amber dome', [(0.035, 0.068), (0.12, 0.062), (0.15, 0.04), (0.158, 0.0)], sides, axis=axis)
    if near == 0:
        parts.block(out, 'amber', (0.04, 0.04, 0.08), (0, 0, 0.08), 0.01, n=2)
    return out


def extras(skin, body, near):
    top = lambda x, y: skin.seen('top', [(abs(x), y)])[0][2]
    for x in (-0.72, 0.72):
        body.merge(parts.turned(beacon(near), np.eye(3), (x, 2.05, top(x, 2.05) - 0.008)))
    # The wall behind the seats.
    parts.block(body, 'cloth', (2.08, 0.03, 1.36), (0, 1.27, 1.86), 0, n=2)
    if near == 2:
        return
    # A sun visor over the windscreen, and steps up to the doors.
    ys = [(x, skin.seen('ahead', [(abs(x), 2.36)])[0][1]) for x in np.linspace(-0.92, 0.92, 9)]
    parts.sheet(body, 'black', [[(x, y - 0.03, 2.44), (x, y + 0.13, 2.38), (x, y + 0.15, 2.33)] for x, y in ys])
    for side in (-1, 1):
        parts.block(body, 'satin', (0.16, 0.42, 0.035), (side * 1.10, 1.36, 0.60), 0.01, n=2)
        parts.block(body, 'satin', (0.16, 0.42, 0.035), (side * 1.10, 1.36, 0.88), 0.01, n=2)
        parts.tube(body, 'black', [(side * 1.20, 1.33, 1.25), (side * 1.23, 1.33, 1.30), (side * 1.19, 1.33, 2.20), (side * 1.12, 1.33, 2.25)], 0.014, 6)
        # The tall mirrors of a lorry, above the door's own.
        parts.tube(body, 'black', [(side * 1.09, 2.76, 2.30), (side * 1.33, 2.86, 2.30), (side * 1.34, 2.86, 1.90)], 0.015, 6)
        parts.block(body, 'black', (0.20, 0.07, 0.40), (side * 1.34, 2.84, 2.10), 0.03)
        parts.block(body, 'mirror', (0.165, 0.01, 0.35), (side * 1.34, 2.803, 2.10), 0.004, n=2)
    lift = 0.002 if near == 0 else 0.007
    parts.sticker(skin, body, 'black', 'side', parts.lettering('07', 0.17, wide=1.3), (1.78, 1.285), lift)
    # An exhaust stack behind the cab.
    pipe = [(0.98, 1.05, 0.75), (0.98, 1.05, 2.72), (0.98, 0.98, 2.86)]
    parts.tube(body, 'chrome', pipe, 0.055, 14 if near == 0 else 6)
    parts.tube(body, 'black', [(0.98, 1.05, 1.35), (0.98, 1.05, 2.15)], 0.085, 14 if near == 0 else 6)


# The frame under the tipper, with side skirts, wings and lockers.
DECK, FRONT, END = 1.20, 1.16, -3.10
WELL2 = Point(AXLES[1], HUB).buffer(ARCH, 24)
LOCKERS = [box(-0.80, 0.68, -0.05, 1.08), box(0.10, 0.68, 0.92, 1.08)]


def frame(x, y, z):
    side = x - 1.13 + 0.05 * ramp(-z, -0.72, -0.50)
    return smax(smax(side, smax(y - FRONT, END - y, 0.012), 0.016), z - DECK, 0.010)


def frame_draw(skin, near):
    skin.line('side', [(-2.45, BOTTOM), (0.7, BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    skin.area('hole', 'side', WELL2)
    if near:
        for locker in LOCKERS:
            skin.gap('side', locker.buffer(-0.03).buffer(0.03, 4).exterior)
    skin.area('taillamp', 'tail', box(44, 0.80, 57, 0.95))
    skin.area('plate', 'tail', box(-15, 0.80, 15, 0.92))
    for i in range(6):                                      # stripes across the back
        at = i * 10
        skin.area('white', 'tail', Polygon([(at, 0.98), (at + 5, 0.98), (at + 10, 1.12), (at + 5, 1.12)]))
    skin.area('red', 'tail', box(-1, 0.98, 59, 1.12))
    skin.area('satin', 'side', box(-0.84, 0.64, 0.96, 1.12))
    skin.area('black', 'side', box(-4, 0, 3, 1.3))
    skin.area('black', 'tail', box(-1, 0, 90, 1.3))
    skin.area('black', 'nose', box(-1, 0, 90, 1.3))
    skin.area('black', 'top', box(-1, -4, 2, 2))


def frame_lamps(skin, out):
    t = np.linspace(0, 1, 8)
    for z, colour in ((0.915, 'red'), (0.875, 'amber'), (0.835, 'lamp')):
        parts.strip(skin, out, colour, 'tail', np.stack([46 + 9 * t, 0 * t + z], 1), 0.014, 0.015, 8)
    for locker in LOCKERS:
        at = skin.seen('side', [((locker.bounds[0] + locker.bounds[2]) / 2, 1.0)])[0]
        parts.block(out, 'chrome', (0.012, 0.12, 0.040), at, 0.005)


# The tipper: x half width, y back and front, z floor and rail.
HALF, REAR, AHEAD, LOWER, RAIL = 1.15, -3.22, 0.90, 1.36, 2.20


def tipper(near):
    out, soft = Mesh(), 0.014 if near == 0 else 0
    middle, long = (REAR + AHEAD) / 2, AHEAD - REAR
    parts.block(out, 'paint', (2 * HALF, long, 0.12), (0, middle, LOWER - 0.06), soft, n=2)
    parts.block(out, 'rust', (2 * HALF - 0.14, long - 0.1, 0.02), (0, middle, LOWER + 0.012), 0, n=2)
    high = RAIL - LOWER
    for side in (-1, 1):
        parts.block(out, 'paint', (0.06, long, high), (side * (HALF - 0.03), middle, LOWER + high / 2), soft, n=2)
        parts.block(out, 'rust', (0.012, long - 0.12, high - 0.04), (side * (HALF - 0.066), middle, LOWER + high / 2), 0, n=2)
        parts.block(out, 'paint', (0.13, long + 0.02, 0.12), (side * (HALF - 0.005), middle, RAIL), soft, n=2)
        for y in np.linspace(REAR + 0.10, AHEAD - 0.10, 7) if near == 0 else ():
            parts.block(out, 'paint', (0.07, 0.10, high), (side * (HALF + 0.025), y, LOWER + high / 2), soft, n=2)
        # The canopy's cheeks, up from the front wall and out over the cab.
        cheek = np.array([(AHEAD - 0.55, RAIL), (AHEAD, RAIL), (AHEAD + 0.06, 2.80), (AHEAD - 0.02, 2.80)])
        for x, way in ((HALF, side), (HALF - 0.05, -side)):
            p = np.column_stack([np.full(4, side * x), cheek])
            out.add('paint', [p[[0, 1, 2]], p[[0, 2, 3]]], np.broadcast_to([way, 0, 0.0], (2, 3, 3)))
    parts.block(out, 'paint', (2 * HALF - 0.02, 0.07, 2.80 - LOWER), (0, AHEAD, (2.80 + LOWER) / 2), soft, n=2)
    parts.block(out, 'rust', (2 * HALF - 0.14, 0.012, 2.72 - LOWER), (0, AHEAD - 0.04, (2.72 + LOWER) / 2), 0, n=2)
    parts.block(out, 'paint', (2 * HALF, 1.05, 0.06), (0, AHEAD + 0.50, 2.86), soft, parts.about('x', 5), n=2)
    # The tailgate, hung from its top edge.
    parts.block(out, 'paint', (2 * HALF - 0.16, 0.07, high - 0.04), (0, REAR + 0.01, LOWER + high / 2), soft, n=2)
    parts.block(out, 'rust', (2 * HALF - 0.18, 0.012, high - 0.08), (0, REAR + 0.052, LOWER + high / 2), 0, n=2)
    if near == 2:
        return out
    for x in (-0.7, 0, 0.7):
        parts.block(out, 'paint', (0.10, 0.06, high - 0.10), (x, REAR - 0.045, LOWER + high / 2), soft, n=2)
    for side in (-1, 1):
        parts.tube(out, 'steel', [(side * (HALF - 0.12), REAR - 0.02, RAIL + 0.08), (side * (HALF + 0.09), REAR - 0.02, RAIL + 0.08)], 0.045, 10 if near == 0 else 5)
        parts.block(out, 'black', (0.10, long - 0.6, 0.16), (side * 0.42, middle - 0.1, LOWER - 0.18), 0, n=2)
    # Rams that lift it, seen between the frame and the floor.
    parts.tube(out, 'chrome', [(0, 0.55, DECK - 0.1), (0, 0.72, LOWER + 0.02)], 0.09, 10 if near == 0 else 5)
    if near == 0:
        word = parts.lettering('QUARRY', 0.30, wide=1.35)
        for side in (-1, 1):
            parts.block(out, 'black', (0.012, 2.0, 0.44), (side * (HALF + 0.063), middle, 1.78), 0, n=2)
            place = lambda p, s=side: (np.stack([0 * p[:, 0] + s * (HALF + 0.071), middle + s * p[:, 0], 1.78 + p[:, 1]], 1), np.tile([s, 0, 0.0], (len(p), 1)))
            parts.cut_out(out, 'white', word, place, 0.3)
        # Mud guards behind the wheels.
        for side in (-1, 1):
            parts.block(out, 'black', (0.36, 0.015, 0.50), (side * 0.94, AXLES[1] - 0.72, 0.58), 0, n=2)
    return out


def frame_extras(skin, body, near):
    body.merge(tipper(near))
    if near == 2:
        return
    # The inner tyres of the back axle, and a bar that keeps cars from going under.
    for side in (-1, 1):
        twin = Mesh()
        parts.lathe(twin, 'tyre', [(-0.13, 0.30), (-0.13, WHEEL - 0.01), (0.13, WHEEL - 0.01), (0.13, 0.30)], 24 if near == 0 else 9)
        body.merge(parts.turned(twin, np.eye(3), (side * 0.66, AXLES[1], HUB)))
    parts.block(body, 'black', (2.1, 0.10, 0.12), (0, END - 0.02, 0.62), 0.02 if near == 0 else 0, n=2)


MORE = [SimpleNamespace(
    PLAIN=2.5, shape=frame, SPINE=(-2.45, 0.60), HEIGHT=0.86, LOW=(9, 9), LINING=(9, 0, 0), BOTTOM=BOTTOM,
    FLOOR=(END + 0.05, FRONT - 0.01), WELLS=AXLES[1:], draw=frame_draw, lamps=frame_lamps, extras=frame_extras)]
