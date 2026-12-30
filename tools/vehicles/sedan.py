"""The SARE sedan: a mid-size four-door of our own design, after no real car.

`shape` is the body as a formula; the lines below it say where doors, windows
and lamps are. Metres, y ahead, z up from the ground.
"""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
from skin import hill, ramp, smax, smin

SPINE, HEIGHT = (-1.8, 1.6), 0.62
AXLES, HUB, WHEEL = (1.38, -1.32), 0.342, 0.342
TRACK = 0.795  # middle of the tyre from the middle of the car
ORIGIN = 0.55  # the model's origin above the ground
ARCH = 0.385
BOTTOM = 0.2
LOW = (0.9, 1.0)  # where windscreen and rear window begin, at the least
LINING = (0.95, -1.7, 0.95)  # the roof from inside: above, behind, ahead of
RIMS = 'pairs'
PLATE_TEXT = 'SE4207'
# Where the parts go. From the side: y, z.
MIRROR, HANDLES = (0.66, 0.935), [(-0.02, 0.795), (-1.0, 0.815)]
WIPERS = [((-0.60, 0.985), (0.02, 0.972)), ((0.0, 0.985), (0.58, 0.985))]
FIN = (-0.80, 1.408)
PLATE_AT = 0.717
FLOOR = (-2.18, 2.05)
# Inside: heights and places along the car, and half its width. `driver` is
# where the driver's feet are if they hung from the seat (`SEATS` in
# tools/blender/make_rp_vehicles.py).
CABIN = dict(driver=(-0.05, -0.05), floor=0.28, back=-1.22, dash=(0.0, 0.0), half=0.80,
             doors=((-0.19, 0.66), (-1.25, -0.22)), shelf=(-1.56, 1.005), glass=1.31, sill=0.93, tall=1.08)

hood = CubicSpline(
    [-2.6, -2.3, -1.9, -1.5, -0.5, 0.5, 1.0, 1.5, 1.9, 2.2, 2.5],
    [1.0, 1.045, 1.06, 1.05, 1.0, 0.985, 0.965, 0.9, 0.82, 0.735, 0.63])
roof = CubicSpline([-1.7, -1.0, -0.4, 0.2, 0.9], [1.285, 1.405, 1.445, 1.425, 1.31])
crease = PchipInterpolator([-2.6, -2.2, -1.3, 0.0, 1.4, 2.0, 2.6],
                           [0.93, 0.925, 0.885, 0.845, 0.8, 0.765, 0.74])


def sides(x, y, z):
    """Half the width of the lower body."""
    w = 0.915 - 0.055 * np.abs((y + 0.1) / 2.2) ** 3
    w = w - 0.10 * ramp(-z, -0.62, -0.1) ** 1.2 * 0.6 - 0.16 * np.maximum(z - 0.72, 0) ** 1.35
    # The line along the side: a soft fold, hollow below it.
    under = crease(np.clip(y, -2.6, 2.6)) - z
    along = ramp(y, -2.25, -1.7) * (1 - 0.75 * ramp(y, 1.0, 1.9))
    w = w - 0.020 * along * ramp(under, -0.012, 0.045) * hill(np.maximum(under, 0), 0.17)
    # The lower door bends in and out again to the sill.
    rise = 0.40 + 0.05 * (y - 1.0) * -0.35
    door = ramp(y, -1.0, -0.7) * (1 - ramp(y, 0.65, 0.98))
    w = w - 0.022 * door * hill(z - rise - 0.06, 0.09) + 0.012 * door * hill(z - rise + 0.09, 0.06)
    # Muscles over the wheels.
    for axle in AXLES:
        r = np.hypot(y - axle, z - HUB)
        w = w + 0.020 * hill(np.maximum(r - ARCH, 0), 0.10)
    return w


def nose(x, z):
    """How far ahead the front goes."""
    y = 2.28 - 0.17 * (x / 0.9) ** 2 - 0.10 * (x / 0.9) ** 6
    y = y - 0.35 * np.maximum(z - 0.60, 0) ** 1.4 - 0.45 * np.maximum(0.33 - z, 0) ** 1.4
    # The bumper stands out under the grille, with a chin below.
    y = y + 0.022 * hill(z - 0.42, 0.06) + 0.02 * hill(z - 0.235, 0.03)
    return y


def tail(x, z):
    """How far back the rear goes."""
    y = 2.35 - 0.13 * (x / 0.9) ** 2 - 0.10 * (x / 0.9) ** 6
    y = y - 0.55 * np.maximum(0.36 - z, 0) ** 1.4
    # A lip on the boot, a hollow for the lamps and a shelf over the bumper.
    y = y + 0.035 * hill(z - 1.045, 0.055) - 0.035 * hill(z - 0.72, 0.09)
    return y + 0.025 * hill(z - 0.545, 0.05)


def shape(x, y, z):
    side = x - sides(x, y, z)
    ends = smax(y - nose(x, z), -y - tail(x, z), 0.05)
    # The bonnet: arched, with two folds running to the lamps.
    out = x / 0.9
    fold = 0.34 + 0.13 * ramp(y, 2.2, 0.9)
    top = hood(np.clip(y, -2.6, 2.5)) - 0.055 * out ** 2 - 0.03 * out ** 6
    front = ramp(y, 0.7, 1.1)
    top = top + front * (0.013 * (1 - ramp(x, fold - 0.02, fold + 0.06)))
    top = top + front * 0.016 * hill(out - 0.86, 0.2)
    body = smax(smax(side, ends, 0.05), z - top, 0.018)
    # The cabin.
    high = z - 0.95
    glass = 0.815 - 0.30 * high - 0.34 * high ** 2 - 0.045 * ramp(-y, 0.5, 1.9) * 2 - 0.03 * ramp(y, 0.0, 1.0)
    cabin = (x - glass) * 0.92
    screen = ((y - 1.03) + (z - 0.95) * 1.93 + 0.17 * (x / 0.75) ** 2 + 0.12 * high ** 2) * 0.46
    rear = ((-y - 1.80) + (z - 1.02) * 2.05 + 0.13 * (x / 0.7) ** 2 + 0.35 * np.maximum(high, 0) ** 2) * 0.44
    lid = z - roof(np.clip(y, -1.7, 0.9)) + 0.03 * (x / 0.6) ** 2 + 0.02 * (x / 0.6) ** 4
    cabin = smax(smax(cabin, smax(screen, lid, 0.035), 0.017), rear, 0.03)
    # Its sloping screens end inside the body.
    cabin = np.maximum(cabin, 0.80 - z)
    return smin(body, cabin, 0.007)


def smooth(points, n=8, closed=True):
    """A soft curve through corner points (Chaikin, corners cut thrice)."""
    p = np.array(points, float)
    for _ in range(3):
        q = np.roll(p, -1, 0) if closed else p[1:]
        a = p if closed else p[:-1]
        cut = np.stack([a * 0.8 + q * 0.2, a * 0.2 + q * 0.8], 1).reshape(-1, p.shape[1])
        p = cut if closed else np.concatenate([p[:1], cut, p[-1:]])
    return p


# Seen from the side: y, z.
WINDOWS = Polygon(smooth([
    (0.80, 0.957), (0.47, 1.13), (0.12, 1.28), (-0.12, 1.332), (-0.45, 1.352), (-0.85, 1.325),
    (-1.12, 1.245), (-1.42, 1.075), (-1.36, 1.035), (-1.0, 1.005), (0.0, 0.972), (0.68, 0.948)]))
PILLAR = Polygon([(-0.145, 0.9), (-0.235, 0.9), (-0.29, 1.4), (-0.21, 1.4)])
QUARTER = Polygon([(-1.02, 0.9), (-1.065, 0.9), (-1.115, 1.4), (-1.075, 1.4)])
FRONT_DOOR = smooth([
    (0.93, 0.93), (0.945, 0.6), (0.90, 0.32), (0.80, 0.285), (-0.12, 0.285), (-0.19, 0.33),
    (-0.195, 0.9), (-0.255, 1.377), (0.12, 1.34), (0.55, 1.155)])
REAR_DOOR = smooth([
    (-0.195, 0.9), (-0.19, 0.33), (-0.25, 0.285), (-0.80, 0.285), (-0.90, 0.33), (-0.99, 0.60),
    (-1.15, 0.76), (-1.20, 0.97), (-1.12, 1.22), (-0.88, 1.345), (-0.45, 1.383), (-0.255, 1.377)])
ARCHES = [Point(axle, HUB).buffer(ARCH, 24) for axle in AXLES]
# Seen from above: x, y.
BONNET = [(0.0, 2.115), (0.30, 2.085), (0.52, 2.0), (0.655, 1.86), (0.735, 1.6), (0.765, 1.2), (0.765, 0.93)]
BOOT = [(0.63, -1.66), (0.70, -1.80), (0.695, -2.0), (0.67, -2.2)]
# Seen from ahead or behind: x, z.
SCREEN = Polygon([(-1, 0.90), (0.66, 0.90), (0.755, 0.945), (0.70, 1.10), (0.605, 1.28), (0.55, 1.365),
                  (0.40, 1.392), (0.0, 1.402), (-1, 1.402)])
REAR = Polygon([(-1, 1.075), (0.50, 1.07), (0.625, 1.10), (0.60, 1.19), (0.545, 1.315), (0.40, 1.345),
                (0.0, 1.358), (-1, 1.358)])
# Around the ends: degrees from straight ahead (or back), z.
HEADLAMP = smooth([(29.5, 0.652), (42, 0.645), (60, 0.668), (82, 0.752), (84, 0.77), (62, 0.752),
                   (42, 0.727), (28.5, 0.703)])
GRILLE = smooth([(-27, 0.695), (27, 0.695), (27.5, 0.62), (20, 0.455), (17, 0.44), (-17, 0.44), (-20, 0.455),
                 (-27.5, 0.62)])
INTAKE = smooth([(-24, 0.345), (24, 0.345), (30, 0.268), (-30, 0.268)])
VENT = smooth([(38, 0.262), (58, 0.275), (62, 0.31), (57, 0.50), (54.5, 0.50), (54, 0.35), (50, 0.315), (39, 0.30)])
TAILLAMP = smooth([(22, 0.905), (45, 0.918), (62, 0.925), (80, 0.905), (78, 0.86), (60, 0.80), (44, 0.785),
                   (24, 0.845)])
LIGHTBAR = box(-24, 0.862, 24, 0.888)
PLATE = box(-20, 0.655, 20, 0.785)
DIFFUSER = smooth([(-52, 0.375), (52, 0.375), (62, 0.15), (-62, 0.15)])
COWL = [(x, 1.03 - 0.17 * (x / 0.75) ** 2) for x in np.linspace(-0.1, 0.735, 12)]


def draw(skin, near):
    """Cut the skin into parts; the first that claims a place gets it."""
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    for arch in ARCHES:
        skin.area('hole', 'side', arch)
    if near:
        doors = [LineString([*d, d[0]]).difference(box(-3, 0.99, 3, 2)) for d in (FRONT_DOOR, REAR_DOOR)]
        # Bumpers part from the wings at the wheel arches.
        front = LineString([(1.60, 0.60), (1.635, 0.78)])
        back = LineString(smooth([(-1.62, 0.56), (-1.74, 0.70), (-1.90, 0.80), (-1.99, 0.875)], closed=False))
        skin.gap('side', unary_union([*doors, front, back]), WINDOWS.buffer(0.012))
        skin.gap('side', Point(-1.60, 0.835).buffer(0.066, 12).exterior)
        bonnet = LineString([(-0.3, BONNET[0][1]), *smooth(BONNET, closed=False)])
        skin.gap('top', unary_union([bonnet, LineString(smooth(BOOT, closed=False))]), box(-3, -3, -0.1, 3))
        skin.gap('tail', LineString(smooth([(-1, 0.612), (26, 0.612), (34, 0.65), (37, 0.82)], closed=False)))
    glass = WINDOWS.buffer(-0.014) if near else WINDOWS
    glass = glass.difference(unary_union([PILLAR, QUARTER]))
    skin.area('window', 'side', glass)
    skin.area('gloss', 'side', WINDOWS)
    if near:
        skin.area('chrome', 'side', WINDOWS.buffer(0.011))
    for view, polygon in [('ahead', SCREEN), ('behind', REAR)]:
        skin.area('window', view, polygon.buffer(-0.028) if near else polygon)
        skin.area('gloss', view, polygon)
    if near:
        skin.area('black', 'top', LineString(COWL).buffer(0.05, cap_style='flat'))
    for name, view, polygon in [
            ('headlamp', 'nose', HEADLAMP), ('grille', 'nose', GRILLE), ('intake', 'nose', INTAKE),
            ('vent', 'nose', VENT), ('taillamp', 'tail', TAILLAMP), ('lightbar', 'tail', LIGHTBAR),
            ('plate', 'tail', PLATE), ('black', 'tail', DIFFUSER)]:
        skin.area(name, view, polygon)
    skin.area('black', 'side', box(-0.98, 0.0, 0.98, 0.245))
    if near:
        y = np.linspace(-2.2, 1.95, 60)
        for lower in (-0.03, -0.005, 0.015, 0.035, 0.065):
            skin.line('side', np.stack([y, crease(y) - lower], 1))
        # Even lines on the wings, where the paint mirrors both sky and ground.
        below = Polygon([*zip(y, crease(y) - 0.07), (y[-1], 0.30), (y[0], 0.30)])
        for arch in ARCHES:
            for out in (0.02, 0.05, 0.08, 0.11, 0.145):
                ring = LineString(arch.buffer(out, 24).exterior.coords).intersection(below)
                for one in getattr(ring, 'geoms', [ring]):
                    skin.line('side', one.coords)
        skin.frame('ahead', SCREEN, 0.018, 0.036, 0.055, 0.075)
        skin.frame('behind', REAR, 0.018, 0.036, 0.055, 0.075)
        for z in (1.045, 1.02, 0.985):
            skin.line('tail', [(0, z), (75, z - 0.03)])
        for z in (0.60, 0.545, 0.50):
            skin.line('tail', [(0, z), (80, z)])
        for z in (0.42, 0.72):
            skin.line('nose', [(0, z), (24, z)])
        fold = np.linspace(1.0, 2.0, 20)
        for out in (-0.02, 0.0, 0.02, 0.04, 0.06):
            skin.line('top', np.stack([out + 0.34 + 0.13 * ramp(fold, 2.2, 0.9), fold], 1))


def lamps(skin, out):
    """What is behind the lenses, and the bars of the grille (right half)."""
    # Running light: a bright line under the lamp that turns up at its end.
    t = np.linspace(0, 1, 24)
    parts.strip(skin, out, 'lamp', 'nose', np.stack([32 + 43 * t, 0.664 + 0.002 * t + 0.072 * t ** 2.4], 1), 0.016, 0.0055)
    for degrees, z in ((38, 0.693), (48, 0.701), (57.5, 0.713)):
        parts.projector(skin, out, 'nose', (degrees, z), (degrees - 34) * 0.7)
    parts.strip(skin, out, 'amber', 'nose', [(66, 0.722), (76, 0.744)], 0.014, 0.005)
    # Grille: thin bars, each a little deeper than the frame.
    for z in np.linspace(0.462, 0.675, 11):
        wide = np.interp(z, [0.45, 0.62, 0.69], [18.5, 26.8, 26.5])
        parts.strip(skin, out, 'satin', 'nose',
              np.stack([np.linspace(-0.5, wide, 8), np.full(8, z)], 1), 0.018, 0.0036, 6, 1.8)
    ring = GRILLE[GRILLE[:, 0] > 1]
    first = np.argmin(np.where(ring[:, 1] > 0.6, ring[:, 0], 99))
    ring = np.roll(ring, -first, 0)
    ring = np.concatenate([[(-0.5, ring[0, 1])], ring, [(-0.5, ring[-1, 1])]])
    parts.strip(skin, out, 'chrome', 'nose', ring, -0.001, 0.0055, 8)
    for z in (0.288, 0.306, 0.324):
        parts.strip(skin, out, 'black', 'nose', np.stack([np.linspace(-0.5, 25, 8), np.full(8, z)], 1), 0.03, 0.005, 5)
    # Rear: a light line around each lamp and two bars in it.
    t = np.linspace(0, 1, 20)
    parts.strip(skin, out, 'red', 'tail', np.stack([27 + 48 * t, 0.892 + 0.012 * np.sin(t * 3)], 1), 0.014, 0.0055)
    parts.strip(skin, out, 'red', 'tail', np.stack([30 + 44 * t, 0.835 - 0.020 * np.sin(t * 2.6) + 0.035 * t ** 3], 1), 0.014, 0.0055)
    parts.strip(skin, out, 'lamp', 'tail', [(36, 0.862), (46, 0.864)], 0.016, 0.006)
    parts.strip(skin, out, 'amber', 'tail', [(50, 0.864), (64, 0.868)], 0.016, 0.006)
    # Reflectors low in the bumper, and the exhaust.
    parts.strip(skin, out, 'red', 'tail', [(46, 0.42), (56, 0.425)], -0.001, 0.007, 6, 0.5)
    out.merge(parts.exhaust((0.52, -2.305, 0.262)))


def extras(skin, body, near):
    pass
