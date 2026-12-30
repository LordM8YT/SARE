"""The tow truck: the pickup's cab with a longer working body, a boom and a
lifting fork. All in the pickup's places; `MIDDLE` is its own."""
from types import SimpleNamespace

import numpy as np
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

import parts
import pickup
from pickup import (ARCH, BED, BOTTOM, CABIN, FIN, FLOOR, HANDLES, HEIGHT, HUB, LINING, LOW, MIRROR, SPINE, TRACK, WELLS,  # noqa: F401
                    WIPERS, draw, lamps, shape)
from skin import Mesh, ramp, smax

MIDDLE, ORIGIN = -0.20, 0.66
AXLES, WHEEL = (1.70, -1.90), 0.40
RIMS = 'steel'
PLATE_TEXT = 'T0W 1NG'
PLATE_AT = 0.62
DECK, END = 1.12, -3.02
WELL = Point(AXLES[1], HUB).buffer(ARCH, 24)
LOCKERS = [box(-1.385, 0.60, -0.985, 1.015), box(-2.93, 0.60, -2.415, 1.015)]


def body(x, y, z):
    """A plain box with a rounded lower edge."""
    side = x - 0.965 + 0.03 * ramp(-z, -0.72, -0.40)
    return smax(smax(side, smax(y - BED, END - y, 0.012), 0.016), z - DECK, 0.010)


def body_draw(skin, near):
    skin.line('side', [(-2.45, BOTTOM), (-1.45, BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    skin.area('hole', 'side', WELL)
    for z in (1.085, 1.105):
        skin.line('side', [(END + 0.05, z), (BED - 0.05, z)])
        skin.line('tail', [(0, z), (88, z)])
    skin.line('top', [(0.945, END + 0.05), (0.945, BED - 0.05)])
    skin.line('top', [(0, END + 0.018), (0.92, END + 0.018)])
    if near:
        for locker in LOCKERS:
            skin.gap('side', locker.buffer(-0.03).buffer(0.03, 4).exterior)
    skin.area('taillamp', 'tail', box(47, 0.845, 57, 0.985))
    skin.area('plate', 'tail', box(-15, 0.562, 15, 0.678))
    skin.area('satin', 'top', box(0, END + 0.03, 0.93, BED - 0.03))
    # Black and white warning stripes across the back.
    for i in range(5):
        at = i * 12
        stripe = Polygon([(at, 0.72), (at + 6, 0.72), (at + 11, 0.82), (at + 5, 0.82)])
        skin.area('white', 'tail', stripe.intersection(box(0, 0.72, 57, 0.82)))
    skin.area('black', 'tail', box(-1, 0.71, 58, 0.83))
    skin.area('black', 'side', unary_union([WELL.buffer(0.045), box(-4, 0, 3, 0.505), box(-4, 1.06, 3, 1.3)]))
    skin.area('black', 'tail', unary_union([box(-1, 0, 90, 0.505), box(-1, 1.06, 90, DECK - 0.002)]))


def body_lamps(skin, out):
    t = np.linspace(0, 1, 8)
    for z, colour in ((0.945, 'red'), (0.905, 'amber'), (0.870, 'lamp')):
        parts.strip(skin, out, colour, 'tail', np.stack([48.5 + 7 * t, 0 * t + z], 1), 0.014, 0.014, 8)
    for locker in LOCKERS:
        y = (locker.bounds[0] + locker.bounds[2]) / 2
        at = skin.seen('side', [(y, 0.955)])[0]
        parts.block(out, 'chrome', (0.012, 0.12, 0.040), at, 0.005)
        parts.block(out, 'black', (0.014, 0.07, 0.018), at + [0.002, 0, 0], 0.004, n=2)


def beam(out, material, a, b, wide, high, round_=0.012, n=2):
    """A square bar between two points in the plane x = a[0]."""
    a, b = np.array(a, float), np.array(b, float)
    way = b - a
    tilt = np.degrees(np.arctan2(way[2], way[1]))
    parts.block(out, material, (wide, np.linalg.norm(way), high), (a + b) / 2, round_, parts.about('x', tilt), n=n)


def crane(near):
    """The boom with its winch, cable and hook."""
    out, sides = Mesh(), 10 if near == 0 else 5
    foot, top = np.array([0, -1.50, DECK + 0.42]), np.array([0, -3.16, DECK + 1.06])
    for x in (-0.16, 0.16):
        parts.block(out, 'black', (0.03, 0.42, 0.50), (x, -1.52, DECK + 0.25), 0.01, n=2)
        beam(out, 'black', (x, -1.60, DECK + 0.02), (x, -2.02, DECK + 0.56), 0.03, 0.07)
    beam(out, 'paint', foot, foot + (top - foot) * 0.72, 0.20, 0.21, 0.02)
    beam(out, 'white', foot + (top - foot) * 0.60, top, 0.145, 0.155, 0.015)
    # A ram that lifts it.
    parts.tube(out, 'black', [(0, -1.78, DECK + 0.03), (0, -2.02, DECK + 0.34)], 0.050, sides)
    parts.tube(out, 'chrome', [(0, -2.00, DECK + 0.314), (0, -2.22, DECK + 0.60)], 0.030, sides)
    # Drum, wheel at the tip, cable and hook.
    drum = Mesh()
    parts.lathe(drum, 'steel', [(-0.13, 0.0), (-0.13, 0.11), (-0.115, 0.11), (-0.115, 0.07), (0.115, 0.07), (0.115, 0.11),
                                (0.13, 0.11), (0.13, 0.0)], sides * 2)
    out.merge(parts.turned(drum, np.eye(3), (0, -1.40, DECK + 0.20)))
    wheel = Mesh()
    parts.lathe(wheel, 'steel', [(-0.03, 0.0), (-0.03, 0.095), (-0.012, 0.075), (0.012, 0.075), (0.03, 0.095), (0.03, 0.0)], sides * 2)
    out.merge(parts.turned(wheel, np.eye(3), top + [0, -0.02, 0.0]))
    hang = top + [0, -0.10, 0]
    parts.tube(out, 'black', [(0, -1.40, DECK + 0.30), top + [0, 0.05, 0.13], top + [0, -0.06, 0.08], hang], 0.008, 4)
    parts.tube(out, 'black', [hang, hang + [0, 0, -0.62]], 0.008, 4)
    low = hang + [0, 0, -0.66]
    parts.block(out, 'red', (0.055, 0.07, 0.14), low, 0.02)
    a = np.linspace(np.radians(90), np.radians(-200), 14)
    parts.tube(out, 'chrome', low + np.stack([0 * a, 0.055 * np.cos(a), -0.13 + 0.055 * np.sin(a)], 1), 0.014, 6)
    return out


def fork(near):
    """The folded arms that lift a car by its wheels."""
    out = Mesh()
    beam(out, 'black', (0, -2.80, 0.42), (0, -3.20, 0.42), 0.16, 0.12)
    parts.block(out, 'black', (0.12, 0.10, 0.62), (0, -3.19, 0.66), 0.015, n=2)
    parts.block(out, 'black', (1.30, 0.09, 0.09), (0, -3.20, 0.48), 0.015, n=2)
    for side in (-1, 1):
        parts.block(out, 'paint', (0.08, 0.08, 0.46), (side * 0.56, -3.20, 0.68), 0.015, n=2)
        parts.block(out, 'amber', (0.082, 0.082, 0.05), (side * 0.56, -3.20, 0.84), 0.012, n=2)
    return out


def beacon(near):
    """The amber bar on the roof."""
    out = Mesh()
    parts.block(out, 'black', (1.16, 0.26, 0.035), (0, 0, 0.018), 0.012)
    parts.block(out, 'amber dome', (1.12, 0.23, 0.085), (0, 0, 0.075), 0.035, n=3 if near == 0 else 2)
    for x in np.linspace(-0.44, 0.44, 7) if near == 0 else ():
        parts.block(out, 'lamp' if abs(x) < 0.1 else 'amber', (0.10, 0.13, 0.045), (x, 0, 0.065), 0.01, n=2)
    return out


def extras(skin, out, near):
    pickup.extras(skin, out, near)
    roof = skin.seen('top', [(0.0, 0.15)])[0][2]
    out.merge(parts.turned(beacon(near), np.eye(3), (0, 0.15, roof + 0.012)))
    if near == 0:
        for x in (-0.45, 0.45):
            foot = skin.seen('top', [(abs(x), 0.15)])[0][2]
            parts.block(out, 'black', (0.05, 0.16, roof - foot + 0.03), (x, 0.15, (roof + foot + 0.012) / 2), 0.005, n=2)
    if near < 2:
        lift = 0.0018 if near == 0 else 0.006
        parts.sticker(skin, out, 'white', 'side', parts.lettering('TOW', 0.21, wide=1.3), (0.72, 0.86), lift)
        parts.sticker(skin, out, 'white', 'side', parts.lettering('24 H', 0.10, wide=1.2), (-0.30, 0.80), lift)


def body_extras(skin, out, near):
    out.merge(crane(near))
    out.merge(fork(near))
    if near == 2:
        return
    # A frame behind the cab with a net and lamps that light the work.
    sides = 10 if near == 0 else 5
    y = BED - 0.09
    for side in (-1, 1):
        parts.tube(out, 'black', [(side * 0.86, y, DECK), (side * 0.86, y, 1.80), (side * 0.80, y, 1.86), (0, y, 1.86)], 0.028, sides)
        lamp = Mesh()
        parts.block(lamp, 'black', (0.15, 0.06, 0.09), (0, 0, 0), 0.012, n=2)
        parts.block(lamp, 'lamp', (0.13, 0.01, 0.07), (0, -0.029, 0), 0.004, n=2)
        out.merge(parts.turned(lamp, parts.about('x', 14), (side * 0.62, y - 0.03, 1.93)))
        # Rails along the deck.
        parts.tube(out, 'black', [(side * 0.92, BED - 0.10, DECK + 0.10), (side * 0.92, END + 0.10, DECK + 0.10)], 0.02, sides)
        for at in np.linspace(BED - 0.12, END + 0.12, 5):
            parts.tube(out, 'black', [(side * 0.92, at, DECK), (side * 0.92, at, DECK + 0.10)], 0.014, 5)
    if near:
        return
    for x in np.linspace(-0.78, 0.78, 14):
        parts.tube(out, 'black', [(x, y, 1.30), (x, y, 1.85)], 0.005, 4)
    for z in np.linspace(1.30, 1.80, 6):
        parts.tube(out, 'black', [(-0.85, y, z), (0.85, y, z)], 0.006 if z > 1.3 else 0.018, 4)
    # A spare wheel, and cones in a stack.
    spare = parts.wheel(WHEEL, 1, RIMS)
    out.merge(parts.turned(spare, parts.about('y', -90), (-0.52, -1.42, DECK + 0.12)))
    for i in range(3):
        cone = Mesh()
        parts.lathe(cone, 'amber', [(0.0, 0.13), (0.02, 0.125), (0.30, 0.025), (0.30, 0.0)], 14, axis=np.array([0, 0, 1.0]))
        parts.lathe(cone, 'white', [(0.12, 0.092), (0.20, 0.064)], 14, axis=np.array([0, 0, 1.0]))
        out.merge(parts.turned(cone, np.eye(3), (0.66, -1.25, DECK + 0.05 * i)))


MORE = [SimpleNamespace(
    shape=body, SPINE=(-2.45, -1.45), HEIGHT=0.80, LOW=(9, 9), LINING=(9, 0, 0), BOTTOM=BOTTOM,
    FLOOR=(-2.95, BED - 0.01), WELLS=AXLES[1:], draw=body_draw, lamps=body_lamps, extras=body_extras)]
