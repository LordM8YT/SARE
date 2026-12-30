"""The compact: a small round five-door of our own design, after no real car."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
from sedan import smooth
from skin import hill, ramp, smax, smin

SPINE, HEIGHT = (-1.30, 1.22), 0.60
AXLES, HUB, WHEEL = (1.20, -1.18), 0.305, 0.305
TRACK = 0.725
ORIGIN = 0.5
ARCH = 0.345
BOTTOM = 0.19
LOW, LINING = (0.92, 1.02), (0.98, -1.55, 0.85)
RIMS = 'many'
PLATE_TEXT = 'GO1984'
MIRROR, HANDLES = (0.52, 0.945), [(-0.14, 0.80), (-0.98, 0.815)]
WIPERS = [((-0.56, 0.985), (0.02, 0.972)), ((0.0, 0.985), (0.54, 0.985))]
FIN = (-1.16, 1.415)
PLATE_AT = 0.735
FLOOR = (-1.70, 1.65)
CABIN = dict(driver=(-0.20, -0.03), floor=0.28, back=-1.10, dash=(-0.18, -0.045), half=0.72,
             doors=((-0.30, 0.66), (-1.02, -0.33)), shelf=(-1.40, 0.90), glass=1.33, sill=0.93, tall=1.08)

hood = CubicSpline(
    [-2.1, -1.8, -1.4, -0.6, 0.3, 0.9, 1.25, 1.55, 1.8, 2.05],
    [1.02, 1.025, 1.01, 0.985, 0.97, 0.945, 0.90, 0.825, 0.72, 0.56])
roof = CubicSpline([-1.85, -1.4, -0.8, -0.25, 0.2, 0.7], [1.375, 1.415, 1.455, 1.465, 1.44, 1.35])
crease = PchipInterpolator([-2.0, -1.4, -0.4, 0.5, 1.3, 1.9], [0.90, 0.90, 0.86, 0.82, 0.79, 0.76])


def sides(x, y, z):
    w = 0.835 - 0.05 * np.abs(y / 1.75) ** 4 - 0.15 * np.maximum(z - 0.72, 0) ** 1.3
    w = w - 0.07 * ramp(-z, -0.58, -0.12) ** 1.2
    under = crease(np.clip(y, -2.0, 1.9)) - z
    along = ramp(y, -1.62, -1.2) * (1 - ramp(y, 0.9, 1.45))
    w = w - 0.020 * along * ramp(under, -0.014, 0.05) * hill(np.maximum(under, 0), 0.16)
    # The lower door swells out to the sill.
    door = ramp(y, -0.85, -0.6) * (1 - ramp(y, 0.6, 0.86))
    w = w + 0.022 * door * hill(z - 0.36 - 0.05 * y, 0.075)
    for axle in AXLES:
        r = np.hypot(y - axle, z - HUB)
        w = w + 0.034 * hill(np.maximum(r - ARCH, 0), 0.13)
        w = w + 0.006 * (1 - ramp(r, ARCH + 0.02, ARCH + 0.032))
    return w


def nose(x, z):
    y = 1.905 - 0.19 * (x / 0.82) ** 2 - 0.13 * (x / 0.82) ** 6
    y = y - 0.55 * np.maximum(z - 0.62, 0) ** 1.4 - 0.4 * np.maximum(0.34 - z, 0) ** 1.4
    return y + 0.022 * hill(z - 0.56, 0.05) + 0.02 * hill(z - 0.225, 0.03)


def tail(x, z):
    y = 1.86 - 0.11 * (x / 0.82) ** 2 - 0.12 * (x / 0.82) ** 6
    y = y - 0.5 * np.maximum(0.36 - z, 0) ** 1.4 - 0.10 * np.maximum(z - 0.8, 0)
    return y + 0.028 * hill(z - 0.52, 0.09) - 0.012 * hill(z - 0.74, 0.08)


def shape(x, y, z):
    side = x - sides(x, y, z)
    ends = smax(y - nose(x, z), -y - tail(x, z), 0.045)
    out = x / 0.82
    top = hood(np.clip(y, -2.1, 2.05)) - 0.05 * out ** 2 - 0.035 * out ** 6 * ramp(y, -1.5, -0.5)
    front = ramp(y, 0.75, 1.05) * (1 - ramp(y, 1.6, 1.85))
    top = top + front * 0.016 * (1 - ramp(x, 0.40, 0.49))
    body = smax(smax(side, ends, 0.045), z - top, 0.02)
    high = z - 0.95
    glass = 0.755 - 0.20 * high - 0.24 * high ** 2 - 0.11 * ramp(-y, 0.8, 1.75) - 0.03 * ramp(y, 0.0, 0.9)
    cabin = (x - glass) * 0.95
    screen = ((y - 0.945) + (z - 0.95) * 1.42 + 0.17 * (x / 0.7) ** 2 + 0.15 * high ** 2) * 0.57
    rear = ((-y - 1.75) + (z - 0.98) * 0.62 + 0.12 * (x / 0.65) ** 2 + 0.25 * np.maximum(high, 0) ** 2) * 0.85
    lid = z - roof(np.clip(y, -1.85, 0.7)) + 0.03 * (x / 0.6) ** 2 + 0.02 * (x / 0.6) ** 4
    # A small spoiler over the rear window.
    rear = rear - 0.030 * hill(z - 1.375, 0.045)
    cabin = smax(smax(cabin, smax(screen, lid, 0.035), 0.019), rear, 0.02)
    cabin = np.maximum(cabin, np.maximum(0.80 - z, -y - tail(x, z) + 0.085))
    return smin(body, cabin, 0.011)


# Seen from the side: y, z.
WINDOWS = Polygon(smooth([
    (0.58, 0.985), (0.34, 1.145), (0.10, 1.290), (-0.12, 1.350), (-0.60, 1.368), (-1.05, 1.335), (-1.40, 1.250),
    (-1.36, 1.140), (-1.10, 1.045), (-0.5, 1.000), (0.45, 0.972)]))
PILLAR = Polygon([(-0.275, 0.9), (-0.365, 0.9), (-0.40, 1.42), (-0.32, 1.42)])
QUARTER = Polygon([(-1.03, 0.9), (-1.07, 0.9), (-1.10, 1.42), (-1.06, 1.42)])
FRONT_DOOR = smooth([
    (0.80, 0.93), (0.82, 0.60), (0.76, 0.33), (0.66, 0.295), (-0.24, 0.295), (-0.31, 0.34), (-0.32, 0.9),
    (-0.36, 1.385), (0.02, 1.36), (0.40, 1.15)])
REAR_DOOR = smooth([
    (-0.32, 0.9), (-0.31, 0.34), (-0.37, 0.295), (-0.68, 0.295), (-0.79, 0.34), (-0.88, 0.58), (-1.04, 0.72),
    (-1.13, 0.90), (-1.13, 1.22), (-0.98, 1.375), (-0.55, 1.40), (-0.36, 1.385)])
ARCHES = [Point(axle, HUB).buffer(ARCH, 24) for axle in AXLES]
# Seen from above: x, y.
BONNET = [(0.0, 1.755), (0.30, 1.725), (0.50, 1.63), (0.60, 1.46), (0.66, 1.15), (0.67, 0.86)]
COWL = [(x, 0.945 - 0.17 * (x / 0.7) ** 2) for x in np.linspace(-0.1, 0.66, 12)]
# Seen from ahead or behind: x, z.
SCREEN = Polygon([(-1, 0.93), (0.60, 0.93), (0.69, 0.975), (0.655, 1.10), (0.60, 1.29), (0.55, 1.375),
                  (0.42, 1.405), (0.0, 1.418), (-1, 1.418)])
REAR = Polygon([(-1, 1.045), (0.50, 1.045), (0.60, 1.075), (0.585, 1.18), (0.54, 1.275), (0.42, 1.300),
                (0.0, 1.310), (-1, 1.310)])
# Around the ends: degrees from straight ahead (or back), z.
HEADLAMP = smooth([(36, 0.640), (50, 0.605), (66, 0.635), (76, 0.72), (74, 0.775), (60, 0.785), (46, 0.755), (36, 0.705)])
SLOT = smooth([(-31, 0.700), (31, 0.700), (31, 0.655), (-31, 0.655)])
MOUTH = smooth([(-38, 0.475), (38, 0.475), (46, 0.43), (32, 0.27), (-32, 0.27), (-46, 0.43)])
VENT = smooth([(55, 0.42), (66, 0.44), (67, 0.32), (58, 0.28), (52, 0.30)])
TAILLAMP = smooth([(47, 0.935), (66, 0.945), (78, 0.915), (76, 0.70), (62, 0.615), (52, 0.635), (47, 0.76)])
PLATE = box(-22, 0.675, 22, 0.800)
DIFFUSER = smooth([(-56, 0.41), (56, 0.41), (68, 0.36), (68, 0.1), (-68, 0.1), (-68, 0.36)])


def draw(skin, near):
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    for arch in ARCHES:
        skin.area('hole', 'side', arch)
    if near:
        doors = [LineString([*d, d[0]]).difference(unary_union([box(-3, 0.955, 3, 2), box(0.60, 0.88, 3, 2)])) for d in (FRONT_DOOR, REAR_DOOR)]
        front = LineString([(1.42, 0.575), (1.46, 0.69)])
        back = LineString([(-1.42, 0.55), (-1.50, 0.63)])
        skin.gap('side', unary_union([*doors, front, back]), WINDOWS.buffer(0.012))
        skin.gap('side', Point(-1.40, 0.80).buffer(0.062, 12).exterior)
        skin.gap('top', LineString([(-0.3, BONNET[0][1]), *smooth(BONNET, closed=False)]), box(-3, -3, -0.1, 3))
        hatch = [(-1, 0.565), (36, 0.565), (43, 0.60), (44.5, 0.80), (45, 0.98)]
        skin.gap('tail', LineString(smooth(hatch, closed=False)))
    glass = WINDOWS.buffer(-0.013) if near else WINDOWS
    skin.area('window', 'side', glass.difference(unary_union([PILLAR, QUARTER])))
    skin.area('gloss', 'side', WINDOWS)
    for view, polygon in [('ahead', SCREEN), ('behind', REAR)]:
        skin.area('window', view, polygon.buffer(-0.026) if near else polygon)
        skin.area('gloss', view, polygon)
    if near:
        skin.area('black', 'top', LineString(COWL).buffer(0.045, cap_style='flat'))
    for name, view, polygon in [
            ('headlamp', 'nose', HEADLAMP), ('grille', 'nose', SLOT), ('intake', 'nose', MOUTH), ('vent', 'nose', VENT),
            ('taillamp', 'tail', TAILLAMP), ('plate', 'tail', PLATE), ('black', 'tail', DIFFUSER)]:
        skin.area(name, view, polygon)
    # Black plastic round the wheels and along the sill.
    skin.area('black', 'side', unary_union([*(a.buffer(0.032) for a in ARCHES), box(-1.0, 0.0, 1.0, 0.275)]))
    if near:
        y = np.linspace(-1.6, 1.45, 40)
        for lower in (-0.03, -0.006, 0.015, 0.035, 0.065):
            skin.line('side', np.stack([y, crease(y) - lower], 1))
        skin.frame('ahead', SCREEN, 0.018, 0.036, 0.055, 0.075, 0.10)
        skin.frame('behind', REAR, 0.018, 0.036, 0.055, 0.075, 0.10, 0.13)
        for z in (0.90, 0.94, 0.965, 0.985, 1.005, 1.025):
            skin.line('tail', [(0, z), (55, z)])
        for z in (0.60, 0.545, 0.48):
            skin.line('tail', [(0, z), (80, z)])
        for z in (0.61, 0.56, 0.52):
            skin.line('nose', [(0, z), (75, z)])


def lamps(skin, out):
    """What is behind the lenses, and the bars of the mouth (right half)."""
    # A ring of light round one big lamp.
    ring = np.array([55.5, 0.697]) + (HEADLAMP - [55.5, 0.697]) * [0.84, 0.80]
    parts.strip(skin, out, 'lamp', 'nose', np.concatenate([ring, ring[:1]]), 0.014, 0.0055)
    parts.projector(skin, out, 'nose', (50, 0.690), 12, 0, 1.5, 0.040)
    parts.projector(skin, out, 'nose', (62.5, 0.708), 22, 0, 1.0, 0.036)
    t = np.linspace(-0.5, 1, 12)
    parts.strip(skin, out, 'satin', 'nose', np.stack([30.5 * t, np.full(12, 0.678)], 1), 0.012, 0.0065, 8, 1.6)
    parts.strip(skin, out, 'chrome', 'nose', np.stack([33 * t, np.full(12, 0.7055)], 1), -0.001, 0.0045, 6)
    for z in np.linspace(0.30, 0.45, 7):
        wide = np.interp(z, [0.27, 0.43, 0.475], [33, 44, 40])
        parts.strip(skin, out, 'black', 'nose', np.stack([wide * t, np.full(12, z)], 1), 0.026, 0.007, 5, 1.6)
    parts.strip(skin, out, 'lamp', 'nose', [(60, 0.335), (60.5, 0.40)], 0.018, 0.010, 8)
    # Rear: a hook of light, with the turn signal and the reverse lamp in it.
    s = np.linspace(0, 1, 16)
    hook = np.concatenate([np.stack([51 + 20 * s, np.full(16, 0.915)], 1),
                           np.stack([72.5 + 0 * s, 0.905 - 0.18 * s], 1), np.stack([71 - 14 * s, 0.70 - 0.04 * s], 1)])
    parts.strip(skin, out, 'red', 'tail', hook, 0.014, 0.0065)
    for z, colour in ((0.86, 'red'), (0.81, 'amber'), (0.76, 'lamp')):
        parts.strip(skin, out, colour, 'tail', [(52, z), (58, z), (65, z)], 0.016, 0.012, 8)
    parts.strip(skin, out, 'red', 'tail', np.stack([np.linspace(52, 62, 5), np.full(5, 0.45)], 1), -0.002, 0.008, 6, 0.5)
    out.merge(parts.exhaust((0.45, -1.835, 0.25), 1.0, 0.8))


def extras(skin, body, near):
    pass
