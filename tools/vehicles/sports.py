"""The sports car: a low two-seater of our own design, after no real car."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
from sedan import smooth
from skin import hill, ramp, smax, smin

SPINE, HEIGHT = (-1.65, 1.5), 0.50
AXLES, HUB, WHEEL = (1.35, -1.30), 0.345, 0.345
TRACK = 0.80
ORIGIN = 0.5
ARCH = 0.385
BOTTOM = 0.15
LOW, LINING = (0.79, 0.88), (0.84, -1.5, 0.6)
RIMS = 'thin'
PLATE_TEXT = 'V8 SARE'
MIRROR, HANDLES = (0.30, 0.815), [(-0.46, 0.70)]
WIPERS = [((-0.62, 0.855), (-0.02, 0.835)), ((-0.04, 0.85), (0.55, 0.85))]
FIN = None
PLATE_AT = 0.50
FLOOR = (-1.86, 1.9)
CABIN = dict(driver=(-0.35, -0.20), floor=0.18, back=None, dash=(-0.28, -0.13), half=0.72,
             doors=((-0.62, 0.62),), shelf=(-1.28, 0.80), glass=1.13, sill=0.755, tall=0.95)

hood = CubicSpline(
    [-2.4, -2.1, -1.8, -1.3, -0.6, 0.4, 0.9, 1.4, 1.8, 2.1, 2.4],
    [0.90, 0.905, 0.885, 0.855, 0.815, 0.80, 0.795, 0.755, 0.665, 0.56, 0.42])
roof = CubicSpline([-1.7, -1.2, -0.7, -0.25, 0.15, 0.6], [1.03, 1.145, 1.232, 1.262, 1.242, 1.14])
crease = PchipInterpolator([-2.4, -1.9, -0.9, 0.0, 0.9, 1.6, 2.3], [0.80, 0.80, 0.735, 0.665, 0.60, 0.60, 0.56])


def sides(x, y, z):
    w = 0.895 - 0.045 * np.abs(y / 2.1) ** 4 - 0.18 * np.maximum(z - 0.64, 0) ** 1.3
    w = w - 0.055 * ramp(-z, -0.50, -0.12) ** 1.2
    # Wide hips over the wheels and a waist between them.
    w = w + 0.075 * hill(y + 1.30, 0.62) * hill(z - 0.60, 0.30)
    w = w + 0.055 * hill(y - 1.33, 0.52) * hill(z - 0.52, 0.27)
    w = w - 0.018 * hill(y + 0.05, 0.5)
    # A fold that climbs to the rear, deep below it.
    under = crease(np.clip(y, -2.4, 2.3)) - z
    along = ramp(y, -1.75, -0.9) * (1 - ramp(y, 0.75, 1.15))
    w = w - 0.034 * along * ramp(under, -0.012, 0.06) * hill(np.maximum(under, 0), 0.17)
    # The sill stands out again.
    w = w + 0.022 * ramp(y, -0.95, -0.7) * (1 - ramp(y, 0.7, 0.95)) * hill(z - 0.215, 0.05)
    for axle in AXLES:
        r = np.hypot(y - axle, z - HUB)
        w = w + 0.012 * hill(np.maximum(r - ARCH, 0), 0.08)
        w = w + 0.005 * (1 - ramp(r, ARCH + 0.018, ARCH + 0.030))
    return w


def nose(x, z):
    y = 2.225 - 0.20 * (x / 0.9) ** 2 - 0.14 * (x / 0.9) ** 6
    # A sharp edge over the intake, and a splitter at the bottom.
    y = y - 0.9 * np.maximum(z - 0.46, 0) ** 1.35 - 0.05 * hill(z - 0.33, 0.085)
    return y + 0.035 * hill(z - 0.165, 0.03)


def tail(x, z):
    y = 2.17 - 0.10 * (x / 0.9) ** 2 - 0.10 * (x / 0.9) ** 6
    y = y - 0.5 * np.maximum(0.34 - z, 0) ** 1.3
    # The ducktail, a hollow with the lamps, the bumper.
    return y + 0.055 * hill(z - 0.905, 0.05) - 0.045 * hill(z - 0.70, 0.09) + 0.03 * hill(z - 0.50, 0.07)


def shape(x, y, z):
    side = x - sides(x, y, z)
    ends = smax(y - nose(x, z), -y - tail(x, z), 0.035)
    out = x / 0.9
    top = hood(np.clip(y, -2.4, 2.4)) - 0.05 * out ** 2 - 0.05 * out ** 8
    # Wings that stand over the bonnet and over the rear wheels.
    top = top + 0.062 * hill(y - 1.28, 0.62) * hill(out - 0.80, 0.17)
    top = top + 0.050 * hill(y + 1.28, 0.55) * hill(out - 0.88, 0.17)
    # A raised middle with sharp shoulders.
    front = ramp(y, 0.6, 1.0) * (1 - ramp(y, 1.95, 2.2))
    fold = 0.24 + 0.16 * ramp(y, 2.1, 0.8)
    top = top + front * 0.022 * (1 - ramp(x, fold - 0.015, fold + 0.05))
    body = smax(smax(side, ends, 0.035), z - top, 0.016)
    high = z - 0.80
    glass = 0.765 - 0.36 * high - 0.32 * high ** 2 - 0.16 * ramp(-y, 0.45, 1.75) - 0.03 * ramp(y, 0.0, 0.7)
    cabin = (x - glass) * 0.92
    screen = ((y - 0.745) + (z - 0.80) * 1.80 + 0.17 * (x / 0.7) ** 2 + 0.2 * high ** 2) * 0.47
    rear = ((-y - 1.86) + (z - 0.86) * 3.25 + 0.10 * (x / 0.6) ** 2 + 0.6 * np.maximum(high, 0) ** 2) * 0.29
    lid = z - roof(np.clip(y, -1.7, 0.6)) + 0.03 * (x / 0.6) ** 2 + 0.02 * (x / 0.6) ** 4
    cabin = smax(smax(cabin, smax(screen, lid, 0.03), 0.017), rear, 0.022)
    cabin = np.maximum(cabin, np.maximum(0.66 - z, -y - 1.95))
    return smin(body, cabin, 0.008)


# Seen from the side: y, z.
WINDOWS = Polygon(smooth([
    (0.46, 0.825), (0.19, 0.985), (-0.06, 1.110), (-0.27, 1.160), (-0.58, 1.148), (-0.92, 1.075), (-1.24, 0.955),
    (-1.17, 0.910), (-0.80, 0.865), (0.0, 0.832), (0.38, 0.818)]))
PILLAR = Polygon([(-0.60, 0.7), (-0.67, 0.7), (-0.80, 1.2), (-0.70, 1.2)])
DOOR = smooth([
    (0.74, 0.80), (0.76, 0.55), (0.68, 0.27), (0.58, 0.235), (-0.45, 0.235), (-0.56, 0.28), (-0.66, 0.50),
    (-0.69, 0.80), (-0.745, 1.14), (-0.27, 1.19), (-0.06, 1.14), (0.36, 0.95)])
ARCHES = [Point(axle, HUB).buffer(ARCH, 24) for axle in AXLES]
SCOOP = smooth([(-0.725, 0.665), (-0.70, 0.44), (-0.76, 0.40), (-0.835, 0.52), (-0.86, 0.665)])
GILL = smooth([(0.90, 0.60), (0.865, 0.60), (0.835, 0.42), (0.87, 0.36)])
# Seen from above: x, y.
BONNET = [(0.0, 1.98), (0.28, 1.955), (0.44, 1.86), (0.53, 1.65), (0.60, 1.3), (0.655, 0.95), (0.69, 0.72)]
BOOT = [(0.60, -1.72), (0.62, -1.85), (0.61, -2.02), (0.605, -2.08)]
HEADLAMP = smooth([(0.47, 2.005), (0.62, 1.965), (0.765, 1.80), (0.825, 1.56), (0.800, 1.485), (0.745, 1.58), (0.645, 1.76),
                   (0.50, 1.90)])
SLOT = smooth([(0.30, 1.46), (0.375, 1.44), (0.45, 1.12), (0.385, 1.12)])
COWL = [(x, 0.745 - 0.17 * (x / 0.7) ** 2) for x in np.linspace(-0.1, 0.63, 12)]
# Seen from ahead or behind: x, z.
SCREEN = Polygon([(-1, 0.80), (0.60, 0.80), (0.70, 0.835), (0.66, 0.93), (0.575, 1.08), (0.52, 1.148),
                  (0.38, 1.172), (0.0, 1.182), (-1, 1.182)])
REAR = Polygon([(-1, 0.915), (0.42, 0.915), (0.50, 0.94), (0.50, 1.02), (0.475, 1.125), (0.40, 1.15), (0.0, 1.162),
                (-1, 1.162)])
# Around the ends: degrees from straight ahead (or back), z.
MOUTH = smooth([(-33, 0.415), (33, 0.415), (38, 0.385), (30, 0.215), (-30, 0.215), (-38, 0.385)])
VENT = smooth([(47, 0.40), (66, 0.435), (69, 0.40), (62, 0.25), (45, 0.225), (43.5, 0.26)])
TAILLAMP = smooth([(-68, 0.775), (68, 0.775), (80, 0.765), (72, 0.728), (30, 0.712), (-30, 0.712), (-80, 0.728)])
PLATE = box(-20, 0.44, 20, 0.565)
DIFFUSER = smooth([(-50, 0.375), (50, 0.375), (60, 0.30), (62, 0.10), (-62, 0.10), (-60, 0.30)])


def draw(skin, near):
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    for arch in ARCHES:
        skin.area('hole', 'side', arch)
    if near:
        door = LineString([*DOOR, DOOR[0]]).difference(box(-3, 0.85, 3, 2))
        front = LineString([(1.63, 0.62), (1.68, 0.665)])
        back = LineString([(-1.63, 0.56), (-1.80, 0.70)])
        skin.gap('side', unary_union([door, front, back]), WINDOWS.buffer(0.012))
        bonnet = LineString([(-0.3, BONNET[0][1]), *smooth(BONNET, closed=False)])
        skin.gap('top', unary_union([bonnet, LineString(smooth(BOOT, closed=False))]), box(-3, -3, -0.1, 3))
        skin.area('vent', 'top', SLOT)
    skin.area('vent', 'side', SCOOP)
    if near:
        skin.area('vent', 'side', GILL)
    glass = WINDOWS.buffer(-0.013) if near else WINDOWS
    skin.area('window', 'side', glass.difference(PILLAR))
    skin.area('gloss', 'side', WINDOWS)
    for view, polygon in [('ahead', SCREEN), ('behind', REAR)]:
        skin.area('window', view, polygon.buffer(-0.026) if near else polygon)
        skin.area('gloss', view, polygon)
    if near:
        skin.area('black', 'top', LineString(COWL).buffer(0.042))
    for name, view, polygon in [
            ('headlamp', 'top', HEADLAMP), ('grille', 'nose', MOUTH), ('vent', 'nose', VENT),
            ('taillamp', 'tail', TAILLAMP), ('plate', 'tail', PLATE), ('black', 'tail', DIFFUSER)]:
        skin.area(name, view, polygon)
    skin.area('black', 'nose', box(-90, 0, 90, 0.18))
    skin.area('black', 'side', box(-0.95, 0.0, 1.0, 0.215))
    if near:
        y = np.linspace(-2.0, 1.6, 50)
        for lower in (-0.03, -0.006, 0.015, 0.035, 0.065):
            skin.line('side', np.stack([y, crease(y) - lower], 1))
        skin.frame('ahead', SCREEN, 0.018, 0.036, 0.055, 0.075)
        skin.frame('behind', REAR, 0.018, 0.036, 0.055, 0.075)
        for z in (0.93, 0.905, 0.875, 0.84, 0.81):
            skin.line('tail', [(0, z), (72, z - 0.02)])
        for z in (0.745, 0.69, 0.66, 0.63, 0.59, 0.52):
            skin.line('tail', [(0, z), (80, z)])
        fold = np.linspace(0.75, 1.95, 20)
        for out in (-0.015, 0.0, 0.018, 0.035, 0.05):
            skin.line('top', np.stack([out + 0.24 + 0.16 * ramp(fold, 2.1, 0.8), fold], 1))


def lamps(skin, out):
    """What is behind the lenses, and the bars in the mouth (right half)."""
    t = np.linspace(0, 1, 24)
    edge = np.stack([0.50 + 0.300 * np.sin(t * np.pi / 2) ** 0.9, 1.965 - 0.415 * (1 - np.cos(t * np.pi / 2)) ** 0.85], 1)
    parts.strip(skin, out, 'lamp', 'top', edge, 0.014, 0.0055)
    for at, yaw in (((0.585, 1.885), 4), ((0.675, 1.785), 14)):
        parts.projector(skin, out, 'top', at, yaw, 28)
    parts.strip(skin, out, 'amber', 'top', [(0.755, 1.66), (0.78, 1.58)], 0.014, 0.0045)
    # The mouth: a fine net behind one wing-shaped bar.
    for z in np.linspace(0.235, 0.40, 10):
        wide = np.interp(z, [0.21, 0.385, 0.415], [29, 36.5, 32])
        parts.strip(skin, out, 'black', 'nose', np.stack([np.linspace(-0.5, wide, 10), np.full(10, z)], 1), 0.034, 0.003, 4)
    for degrees in np.arange(0, 36, 2.6):
        parts.strip(skin, out, 'black', 'nose', [(degrees, 0.225), (degrees, 0.40)], 0.034, 0.003, 4)
    parts.strip(skin, out, 'satin', 'nose', np.stack([36 * t - 0.5, 0.318 + 0.028 * t ** 2], 1), 0.012, 0.0075, 8, 1.7)
    # One line of light right across the back, broken bars under it.
    parts.strip(skin, out, 'red', 'tail', np.stack([-0.5 + 74 * t, np.full(24, 0.757)], 1), 0.012, 0.0055)
    for a in np.arange(26, 70, 5.5):
        parts.strip(skin, out, 'red', 'tail', [(a, 0.733), (a + 3.8, 0.734)], 0.014, 0.005)
    parts.strip(skin, out, 'red', 'tail', np.stack([np.linspace(56, 66, 6), np.full(6, 0.43)], 1), -0.002, 0.007, 6, 0.5)
    for x in (0.34, 0.47):
        out.merge(parts.exhaust((x, -2.17, 0.285), 1.0, 1.35))
    # Fins of the diffuser.
    for x in (0.08, 0.21):
        parts.block(out, 'black', (0.012, 0.22, 0.13), (x, -2.02, 0.225), 0, n=2)


def extras(skin, body, near):
    pass
