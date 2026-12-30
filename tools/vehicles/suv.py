"""The SUV: a tall upright five-door of our own design, after no real car."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
from sedan import smooth
from skin import hill, ramp, smax, smin

SPINE, HEIGHT = (-1.80, 1.66), 0.80
AXLES, HUB, WHEEL = (1.45, -1.42), 0.385, 0.385
TRACK = 0.835
ORIGIN = 0.66
ARCH = 0.435
BOTTOM = 0.33
LOW, LINING = (1.10, 1.17), (1.18, -2.05, 1.05)
RIMS = 'broad'
PLATE_TEXT = 'TR4IL5'
MIRROR, HANDLES = (0.74, 1.135), [(0.06, 0.985), (-0.98, 0.995)]
WIPERS = [((-0.62, 1.185), (0.02, 1.172)), ((0.0, 1.185), (0.60, 1.185))]
FIN = (-1.60, 1.755)
PLATE_AT = 0.90
FLOOR = (-2.20, 2.10)
CABIN = dict(driver=(0.0, 0.29), floor=0.60, back=-1.22, dash=(0.06, 0.20), half=0.81,
             doors=((-0.13, 0.90), (-1.22, -0.17)), shelf=(-1.68, 1.10), glass=1.60, sill=1.115, tall=1.08)

hood = CubicSpline(
    [-2.6, -2.2, -1.5, -0.5, 0.5, 1.1, 1.5, 1.9, 2.2, 2.5],
    [1.18, 1.185, 1.185, 1.17, 1.16, 1.15, 1.125, 1.075, 1.005, 0.90])
roof = CubicSpline([-2.4, -1.7, -0.9, -0.2, 0.3, 0.9], [1.735, 1.772, 1.795, 1.795, 1.765, 1.67])
crease = PchipInterpolator([-2.6, -1.4, 0.0, 1.4, 2.4], [1.06, 1.055, 1.04, 1.025, 1.0])


def sides(x, y, z):
    w = 0.945 - 0.05 * np.abs(y / 2.25) ** 5 - 0.13 * np.maximum(z - 0.95, 0) ** 1.3
    w = w - 0.045 * ramp(-z, -0.70, -0.30)
    # A sharp shoulder, flat doors, and a sill that stands out.
    under = crease(np.clip(y, -2.6, 2.4)) - z
    w = w - 0.022 * ramp(under, -0.012, 0.03) * hill(np.maximum(under, 0), 0.24)
    door = ramp(y, -0.99, -0.8) * (1 - ramp(y, 0.8, 0.99))
    w = w - 0.016 * door * hill(z - 0.70, 0.05) + 0.014 * door * hill(z - 0.57, 0.06)
    for axle in AXLES:
        # Square wings over round wheels.
        r = (np.abs(y - axle) ** 3 + np.abs(np.maximum(z - HUB, 0)) ** 3) ** (1 / 3)
        w = w + 0.030 * (1 - ramp(r, ARCH + 0.05, ARCH + 0.13))
    return w


def nose(x, z):
    y = 2.375 - 0.13 * (x / 0.92) ** 2 - 0.15 * (x / 0.92) ** 8
    y = y - 0.30 * np.maximum(z - 0.92, 0) ** 1.3 - 0.45 * np.maximum(0.55 - z, 0) ** 1.25
    return y + 0.035 * hill(z - 0.62, 0.075)


def tail(x, z):
    y = 2.33 - 0.07 * (x / 0.92) ** 2 - 0.13 * (x / 0.92) ** 8
    y = y - 0.45 * np.maximum(0.55 - z, 0) ** 1.25 - 0.12 * np.maximum(z - 0.95, 0)
    return y + 0.04 * hill(z - 0.64, 0.075) - 0.012 * hill(z - 0.90, 0.09)


def shape(x, y, z):
    side = x - sides(x, y, z)
    ends = smax(y - nose(x, z), -y - tail(x, z), 0.035)
    out = x / 0.92
    top = hood(np.clip(y, -2.6, 2.5)) - 0.035 * out ** 2 - 0.03 * out ** 8
    # Two broad ribs along the bonnet.
    front = ramp(y, 0.95, 1.25) * (1 - ramp(y, 2.0, 2.25))
    top = top + front * 0.022 * ramp(x, 0.34, 0.40) * (1 - ramp(x, 0.62, 0.72))
    body = smax(smax(side, ends, 0.04), z - top, 0.018)
    high = z - 1.15
    glass = 0.860 - 0.17 * high - 0.12 * high ** 2 - 0.035 * ramp(-y, 0.8, 2.2) - 0.02 * ramp(y, 0.0, 1.0)
    cabin = (x - glass) * 0.97
    screen = ((y - 1.155) + (z - 1.15) * 1.22 + 0.15 * (x / 0.8) ** 2 + 0.10 * high ** 2) * 0.63
    rear = ((-y - 2.285) + (z - 1.15) * 0.36 + 0.07 * (x / 0.75) ** 2 + 0.15 * np.maximum(high, 0) ** 2) * 0.94
    rear = rear - 0.035 * hill(z - 1.72, 0.045)
    lid = z - roof(np.clip(y, -2.4, 0.9)) + 0.025 * (x / 0.7) ** 2 + 0.018 * (x / 0.7) ** 6
    cabin = smax(smax(cabin, smax(screen, lid, 0.03), 0.018), rear, 0.018)
    cabin = np.maximum(cabin, np.maximum(1.0 - z, -y - 2.36))
    return smin(body, cabin, 0.007)


# Seen from the side: y, z.
WINDOWS = Polygon(smooth([
    (0.83, 1.185), (0.58, 1.36), (0.34, 1.535), (0.12, 1.635), (-0.30, 1.668), (-1.20, 1.665), (-1.85, 1.640),
    (-2.04, 1.590), (-2.07, 1.27), (-1.95, 1.200), (-1.2, 1.180), (0.70, 1.170)]))
PILLAR = Polygon([(-0.10, 1.1), (-0.20, 1.1), (-0.23, 1.72), (-0.14, 1.72)])
QUARTER = Polygon([(-1.19, 1.1), (-1.31, 1.1), (-1.31, 1.72), (-1.20, 1.72)])
FRONT_DOOR = smooth([
    (1.00, 1.12), (0.985, 0.70), (0.93, 0.535), (0.83, 0.505), (-0.08, 0.505), (-0.15, 0.545), (-0.15, 1.1),
    (-0.185, 1.70), (0.20, 1.66), (0.62, 1.36)])
REAR_DOOR = smooth([
    (-0.15, 1.1), (-0.15, 0.545), (-0.21, 0.505), (-0.86, 0.505), (-0.94, 0.56), (-1.00, 0.76), (-1.16, 0.91),
    (-1.25, 1.10), (-1.25, 1.62), (-1.15, 1.71), (-0.6, 1.71), (-0.185, 1.70)])
ARCHES = [Point(axle, HUB).buffer(ARCH, 24) for axle in AXLES]
# Seen from above: x, y.
BONNET = [(0.0, 2.17), (0.40, 2.155), (0.63, 2.08), (0.735, 1.92), (0.78, 1.5), (0.79, 1.06)]
COWL = [(x, 1.155 - 0.15 * (x / 0.8) ** 2) for x in np.linspace(-0.1, 0.76, 12)]
# Seen from ahead or behind: x, z.
SCREEN = Polygon([(-1, 1.12), (0.68, 1.12), (0.785, 1.17), (0.76, 1.32), (0.715, 1.55), (0.66, 1.675),
                  (0.52, 1.712), (0.0, 1.725), (-1, 1.725)])
REAR = Polygon([(-1, 1.225), (0.60, 1.225), (0.70, 1.255), (0.695, 1.40), (0.665, 1.60), (0.57, 1.640),
                (0.0, 1.650), (-1, 1.650)])
# Around the ends: degrees from straight ahead (or back), z.
HEADLAMP = smooth([(37, 0.865), (56, 0.865), (76, 0.880), (79, 0.945), (74, 0.968), (54, 0.965), (37, 0.955)])
GRILLE = smooth([(-32, 0.965), (32, 0.965), (34, 0.90), (30, 0.74), (24, 0.725), (-24, 0.725), (-30, 0.74), (-34, 0.90)])
INTAKE = smooth([(-32, 0.605), (32, 0.605), (37, 0.52), (-37, 0.52)])
VENT = smooth([(45, 0.735), (62, 0.745), (66, 0.70), (62, 0.60), (47, 0.59), (43, 0.65)])
TAILLAMP = smooth([(48, 1.105), (66, 1.110), (78, 1.095), (77, 0.80), (66, 0.775), (58, 0.80), (55, 0.95), (48, 0.985)])
PLATE = box(-17, 0.838, 17, 0.962)
SKID = smooth([(-32, 0.47), (32, 0.47), (38, 0.2), (-38, 0.2)])


def cladding():
    """Black plastic round the wheels, along the sills and under the ends."""
    return unary_union([*(a.buffer(0.052) for a in ARCHES), box(-3, 0, 3, 0.475)])


def draw(skin, near):
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    for arch in ARCHES:
        skin.area('hole', 'side', arch)
    if near:
        doors = [LineString([*d, d[0]]).difference(unary_union([box(-3, 1.155, 3, 2), box(0.80, 1.06, 3, 2)])) for d in (FRONT_DOOR, REAR_DOOR)]
        front = LineString([(1.73, 0.75), (1.78, 0.90)])
        back = LineString([(-1.72, 0.76), (-1.80, 0.80), (-2.0, 0.80)])
        skin.gap('side', unary_union([*doors, front, back]), WINDOWS.buffer(0.012))
        skin.gap('side', box(-1.80, 0.93, -1.67, 1.05).buffer(0.012, 4).exterior)
        skin.gap('top', LineString([(-0.3, BONNET[0][1]), *smooth(BONNET, closed=False)]), box(-3, -3, -0.1, 3))
        hatch = [(-1, 0.73), (40, 0.73), (46, 0.76), (46.5, 0.95), (46.5, 1.14)]
        skin.gap('tail', LineString(smooth(hatch, closed=False)))
    glass = WINDOWS.buffer(-0.014) if near else WINDOWS
    skin.area('window', 'side', glass.difference(unary_union([PILLAR, QUARTER])))
    skin.area('gloss', 'side', WINDOWS)
    if near:
        skin.area('chrome', 'side', WINDOWS.buffer(0.010).intersection(box(-3, 0, 3, 1.21)))
    for view, polygon in [('ahead', SCREEN), ('behind', REAR)]:
        skin.area('window', view, polygon.buffer(-0.028) if near else polygon)
        skin.area('gloss', view, polygon)
    if near:
        skin.area('black', 'top', LineString(COWL).buffer(0.05, cap_style='flat'))
    skin.area('satin', 'nose', SKID)
    for name, view, polygon in [
            ('headlamp', 'nose', HEADLAMP), ('grille', 'nose', GRILLE), ('intake', 'nose', INTAKE), ('vent', 'nose', VENT),
            ('taillamp', 'tail', TAILLAMP), ('plate', 'tail', PLATE)]:
        skin.area(name, view, polygon)
    skin.area('black', 'side', cladding())
    skin.area('black', 'nose', box(-90, 0, 90, 0.50))
    skin.area('black', 'tail', box(-90, 0, 90, 0.60))
    if near:
        y = np.linspace(-2.1, 2.0, 50)
        for lower in (-0.03, -0.006, 0.012, 0.03, 0.06):
            skin.line('side', np.stack([y, crease(y) - lower], 1))
        for axle in AXLES:
            parts.flare(skin, (axle, HUB), ARCH, 3, 0.49)
        skin.frame('ahead', SCREEN, 0.018, 0.036, 0.055, 0.075, 0.10)
        skin.frame('behind', REAR, 0.018, 0.036, 0.055, 0.075, 0.10, 0.13)
        for z in (1.02, 1.06, 1.10, 1.14, 1.18, 1.21):
            skin.line('tail', [(0, z), (46, z)])
        ys = np.linspace(0.98, 2.2, 20)
        for x in (0.34, 0.37, 0.40, 0.62, 0.67, 0.72):
            skin.line('top', np.stack([0 * ys + x, ys], 1))
        for end in ('nose', 'tail'):
            for z in (0.77, 0.69, 0.64, 0.56):
                skin.line(end, [(0, z), (80, z)])


def lamps(skin, out):
    """What is behind the lenses, and the grille (right half)."""
    t = np.linspace(0, 1, 16)
    # A flat C of light round three square lamps.
    frame = np.concatenate([np.stack([72 - 32 * t, 0.950 - 0.004 * t], 1), np.stack([40 + 32 * t, 0.879 + 0.006 * t], 1)])
    parts.strip(skin, out, 'lamp', 'nose', frame, 0.014, 0.006)
    for degrees in (45, 53, 61):
        parts.projector(skin, out, 'nose', (degrees, 0.915), (degrees - 34) * 0.6, 0, 0.95)
    parts.strip(skin, out, 'amber', 'nose', [(68, 0.915), (74, 0.918)], 0.014, 0.009, 8)
    # Upright bars in the grille between two wide ones.
    for degrees in np.arange(1.6, 33, 3.2):
        low = np.interp(degrees, [24, 30, 34], [0.735, 0.75, 0.89])
        parts.strip(skin, out, 'gloss', 'nose', [(degrees, low), (degrees, 0.85), (degrees, 0.955)], 0.020, 0.0085, 6)
    wide = np.linspace(-0.5, 1, 14)
    for z, w in ((0.888, 33.2), (0.812, 31.6)):
        parts.strip(skin, out, 'satin', 'nose', np.stack([w * wide, np.full(14, z)], 1), 0.010, 0.0085, 8, 1.6)
    for z in (0.545, 0.575):
        parts.strip(skin, out, 'black', 'nose', np.stack([33 * wide, np.full(14, z)], 1), 0.03, 0.007, 5)
    parts.projector(skin, out, 'nose', (54, 0.665), 14, 0, 1.25, 0.03)
    # Tow eyes.
    for degrees in (40,):
        eye = skin.seen('nose', [(degrees, 0.47)])[0]
        a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
        parts.tube(out, 'red', eye + np.stack([0 * a, 0.004 + 0.035 * np.cos(a), 0.026 * np.sin(a)], 1), 0.009, 6, True)
    # Rear: upright lamps with a bright edge and three blocks.
    edge = np.concatenate([np.stack([50 + 23 * t, np.full(16, 1.088)], 1), np.stack([np.full(16, 73.5), 1.075 - 0.26 * t], 1)])
    parts.strip(skin, out, 'red', 'tail', edge, 0.014, 0.0065)
    for z, colour in ((1.02, 'red'), (0.95, 'amber'), (0.88, 'lamp')):
        parts.strip(skin, out, colour, 'tail', [(60, z), (64, z), (68.5, z)], 0.016, 0.018, 8)
    parts.strip(skin, out, 'satin', 'tail', np.stack([44 * wide, np.full(14, 0.995)], 1), 0.0, 0.009, 8, 1.4)
    parts.strip(skin, out, 'red', 'tail', np.stack([np.linspace(50, 62, 5), np.full(5, 0.64)], 1), -0.002, 0.009, 6, 0.5)
    out.merge(parts.exhaust((0.60, -2.31, 0.43), 1.3))


def extras(skin, body, near):
    """Roof rails and steps."""
    sides = 8 if near == 0 else 4
    if near == 2:
        return
    y = np.linspace(-1.75, 0.10, 12 if near == 0 else 5)
    for side in (-1, 1):
        rail = skin.seen('top', np.stack([0 * y + 0.655, y], 1)) * [side, 1, 1]
        lift = 0.045 * (1 - np.abs(np.linspace(-1, 1, len(y))) ** 8)
        parts.tube(body, 'satin', rail + np.stack([0 * y, 0 * y, lift], 1), 0.015, sides, flat=1.2)
        for i in (len(y) // 2,):
            parts.tube(body, 'satin', [rail[i], rail[i] + [0, 0, 0.045]], 0.014, 5)
        parts.block(body, 'black', (0.17, 1.72, 0.045), (side * 0.93, 0.01, 0.335), 0.02)
        for at in (-0.6, 0.6):
            parts.block(body, 'black', (0.2, 0.05, 0.03), (side * 0.80, at, 0.33), 0, n=2)
