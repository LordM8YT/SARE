"""The pickup: a square double cab with an open bed, of our own design, after
no real car. The bed is a body of its own behind the cab."""
from types import SimpleNamespace

import numpy as np
from scipy.interpolate import CubicSpline
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
from sedan import smooth
from skin import hill, ramp, smax, smin

SPINE, HEIGHT = (-0.45, 1.92), 0.88
AXLES, HUB, WHEEL = (1.70, -1.55), 0.38, 0.38
TRACK = 0.835
ORIGIN = 0.66
ARCH = 0.45
BOTTOM = 0.42
LOW, LINING = (1.22, 1.24), (1.30, -0.80, 1.40)
RIMS = 'many'
PLATE_TEXT = 'B3D 5ID'
MIRROR, HANDLES = (1.08, 1.245), [(0.40, 1.075), (-0.48, 1.075)]
WIPERS = [((-0.62, 1.295), (0.02, 1.282)), ((0.0, 1.295), (0.60, 1.295))]
FIN = None
PLATE_AT = 0.60
FLOOR, WELLS = (-0.86, 2.36), AXLES[:1]
CABIN = dict(driver=(0.35, 0.40), floor=0.71, back=-0.50, dash=(0.39, 0.28), half=0.82,
             doors=((0.22, 1.15), (-0.62, 0.18)), shelf=None, glass=1.71, sill=1.225, tall=1.08)
END, BED = -0.90, -0.93  # the back of the cab, the front of the bed

hood = CubicSpline([0.0, 0.9, 1.4, 1.9, 2.3, 2.55, 2.8], [1.27, 1.265, 1.262, 1.245, 1.205, 1.165, 1.10])
roof = CubicSpline([-1.1, -0.7, -0.2, 0.4, 0.75, 1.3], [1.845, 1.870, 1.888, 1.885, 1.855, 1.76])


def sides(x, y, z):
    """One flank from the lamps to the tailgate."""
    w = 0.945 - 0.045 * np.maximum((y - 1.2) / 1.45, 0) ** 4 - 0.12 * np.maximum(z - 1.10, 0) ** 1.3
    w = w - 0.035 * ramp(-z, -0.72, -0.40)
    # A long flat hollow under the shoulder.
    w = w - 0.020 * ramp(z, 0.60, 0.72) * (1 - ramp(z, 1.085, 1.135))
    for axle in AXLES:
        # Square wings over round wheels.
        r = (np.abs(y - axle) ** 4 + np.abs(np.maximum(z - HUB, 0)) ** 4) ** 0.25
        w = w + 0.034 * (1 - ramp(r, ARCH + 0.04, ARCH + 0.12))
    return w


def nose(x, z):
    y = 2.60 - 0.09 * (x / 0.93) ** 2 - 0.14 * (x / 0.93) ** 8
    y = y - 0.16 * np.maximum(z - 1.0, 0) - 0.55 * np.maximum(0.60 - z, 0) ** 1.2
    # The bumper is a beam of its own.
    return y + 0.050 * ramp(z, 0.50, 0.53) * (1 - ramp(z, 0.735, 0.765))


def shape(x, y, z):
    side = x - sides(x, y, z)
    ends = smax(y - nose(x, z), END + 0.012 * (x / 0.9) ** 4 - y, 0.022)
    out = x / 0.92
    top = hood(np.clip(y, 0.0, 2.8)) - 0.02 * out ** 2 - 0.03 * out ** 8
    # The bonnet stands up between the wings, with a hollow along the middle.
    front = ramp(y, 1.52, 1.80)
    top = top + front * (0.035 * (1 - ramp(x, 0.60, 0.68)) - 0.022 * (1 - ramp(x, 0.26, 0.34)))
    body = smax(smax(side, ends, 0.03), z - top, 0.016)
    high = z - 1.25
    glass = 0.868 - 0.16 * high - 0.10 * high ** 2 - 0.02 * ramp(y, 0.35, 1.35)
    screen = ((y - 1.475) + (z - 1.25) * 1.18 + 0.15 * (x / 0.8) ** 2 + 0.10 * high ** 2) * 0.64
    rear = (END - y) + 0.10 * high + 0.03 * (x / 0.75) ** 2
    lid = z - roof(np.clip(y, -1.1, 1.3)) + 0.022 * (x / 0.7) ** 2 + 0.016 * (x / 0.7) ** 6
    cabin = smax(smax((x - glass) * 0.97, smax(screen, lid, 0.03), 0.016), rear, 0.016)
    return smin(body, np.maximum(cabin, 1.1 - z), 0.007)


# Seen from the side: y, z.
WINDOWS = Polygon(smooth([
    (1.13, 1.290), (0.90, 1.465), (0.68, 1.635), (0.48, 1.735), (0.10, 1.762), (-0.40, 1.760), (-0.66, 1.745),
    (-0.725, 1.70), (-0.735, 1.36), (-0.70, 1.295), (0.0, 1.280), (1.02, 1.272)]))
PILLAR = Polygon([(0.25, 1.2), (0.13, 1.2), (0.13, 1.82), (0.24, 1.82)])
FRONT_DOOR = smooth([
    (1.225, 1.22), (1.215, 0.93), (1.12, 0.66), (1.02, 0.575), (0.27, 0.575), (0.19, 0.615), (0.19, 1.2),
    (0.185, 1.795), (0.55, 1.76), (0.92, 1.47)])
REAR_DOOR = smooth([
    (0.19, 1.2), (0.19, 0.615), (0.12, 0.575), (-0.66, 0.575), (-0.755, 0.63), (-0.78, 1.0), (-0.78, 1.68),
    (-0.70, 1.79), (-0.2, 1.80), (0.185, 1.795)])
ARCHES = [Point(axle, HUB).buffer(ARCH, 24) for axle in AXLES]
# Seen from above: x, y.
BONNET = [(0.0, 2.53), (0.46, 2.51), (0.60, 2.44), (0.665, 2.28), (0.695, 1.8), (0.71, 1.40)]
COWL = [(x, 1.485 - 0.15 * (x / 0.8) ** 2) for x in np.linspace(-0.1, 0.76, 12)]
# Seen from ahead or behind: x, z.
SCREEN = Polygon([(-1, 1.23), (0.68, 1.23), (0.79, 1.275), (0.765, 1.42), (0.725, 1.63), (0.675, 1.75),
                  (0.54, 1.785), (0.0, 1.797), (-1, 1.797)])
REAR = Polygon([(-1, 1.33), (0.62, 1.33), (0.70, 1.36), (0.685, 1.52), (0.655, 1.70), (0.58, 1.745), (0.0, 1.755), (-1, 1.755)])
# Around the front: degrees from straight ahead, z.
HEADLAMP = smooth([(41, 1.075), (60, 1.070), (76, 1.050), (77, 0.93), (70, 0.845), (52, 0.835), (43, 0.86)])
GRILLE = smooth([(-37, 1.085), (37, 1.085), (39, 0.98), (37, 0.86), (30, 0.815), (-30, 0.815), (-37, 0.86), (-39, 0.98)])
INTAKE = smooth([(-31, 0.690), (31, 0.690), (34, 0.60), (30, 0.565), (-30, 0.565), (-34, 0.60)])
VENT = smooth([(43, 0.700), (58, 0.700), (62, 0.63), (57, 0.575), (44, 0.575)])


def cladding(arch):
    return arch.buffer(0.045).union(box(-3, 0, 3, 0.505))


def draw(skin, near):
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    skin.area('hole', 'side', ARCHES[0])
    if near:
        doors = [LineString([*d, d[0]]).difference(unary_union([box(-3, 1.225, 3, 2), box(1.10, 1.17, 3, 2)]))
                 for d in (FRONT_DOOR, REAR_DOOR)]
        skin.gap('side', unary_union(doors), WINDOWS.buffer(0.012))
        skin.gap('top', LineString([(-0.3, BONNET[0][1]), *smooth(BONNET, closed=False)]), box(-3, -3, -0.1, 3))
    glass = WINDOWS.buffer(-0.014) if near else WINDOWS
    skin.area('window', 'side', glass.difference(PILLAR))
    skin.area('gloss', 'side', WINDOWS)
    for view, polygon in [('ahead', SCREEN), ('behind', REAR)]:
        skin.area('window', view, polygon.buffer(-0.028) if near else polygon)
        skin.area('gloss', view, polygon)
    if near:
        skin.area('black', 'top', LineString(COWL).buffer(0.05, cap_style='flat'))
    for name, polygon in [('headlamp', HEADLAMP), ('grille', GRILLE), ('intake', INTAKE), ('vent', VENT)]:
        skin.area(name, 'nose', polygon)
    skin.area('black', 'side', cladding(ARCHES[0]))
    skin.area('satin', 'nose', box(-42, 0.535, 42, 0.735))
    skin.area('black', 'nose', box(-90, 0, 90, 0.745))
    if near:
        y = np.linspace(-0.7, 2.2, 40)
        for z in (0.60, 0.66, 0.72, 1.085, 1.11, 1.135, 1.20, 1.235, 1.255):
            skin.line('side', np.stack([y, 0 * y + z], 1))
        parts.flare(skin, (AXLES[0], HUB), ARCH, 4, 0.52)
        skin.frame('ahead', SCREEN, 0.018, 0.036, 0.055, 0.075)
        skin.frame('behind', REAR, 0.018, 0.036, 0.055)
        y = np.linspace(1.55, 2.5, 20)
        for x in (0.26, 0.30, 0.34, 0.60, 0.64, 0.68):
            skin.line('top', np.stack([0 * y + x, y], 1))
        # The front edge of the bonnet, and the back edge of the roof.
        x = np.linspace(0, 0.80, 24)
        for back in (0.10, 0.07, 0.045, 0.025, 0.012):
            skin.line('top', np.stack([x, nose(x, 1.15) - back], 1))
        for z in (1.105, 1.125, 1.145, 1.16, 1.175):
            skin.line('nose', [(0, z), (70, z)])
        for y in (0.012, 0.022, 0.036, 0.055, 0.08):
            skin.line('top', [(0, END + y), (0.66, END + y)])
            skin.line('side', [(END + y - 0.006, 0.50), (END + y - 0.006, 1.24)])
            skin.line('side', [(END + y + 0.016, 1.30), (END + y + 0.05, 1.79)])
        for z in (1.785, 1.80, 1.815, 1.83, 1.843):
            skin.line('behind', [(0.0, z), (0.60, z - 0.012)])
        for z in (0.50, 0.515, 0.53, 0.75, 0.765, 0.79):
            skin.line('nose', [(0, z), (80, z)])


def lamps(skin, out):
    """Two stacked lamps in a hook of light, and a grille of thick bars."""
    t = np.linspace(0, 1, 14)
    hook = np.concatenate([np.stack([46 + 25 * t, 1.055 - 0.012 * t], 1), np.stack([72.5 - 2 * t, 1.030 - 0.15 * t], 1)])
    parts.strip(skin, out, 'lamp', 'nose', hook, 0.012, 0.0075)
    for degrees, size in ((50.5, 1.9), (62.5, 1.9)):
        parts.projector(skin, out, 'nose', (degrees, 0.985), (degrees - 36) * 0.6, 0, size, 0.030)
    parts.strip(skin, out, 'amber', 'nose', np.stack([47 + 21 * t, 0.880 + 0.012 * t ** 2], 1), 0.014, 0.010, 8)
    for z, w in ((1.030, 38.2), (0.95, 38.6), (0.870, 36.5)):
        parts.strip(skin, out, 'satin', 'nose', np.stack([w * np.linspace(-0.4, 1, 16), np.full(16, z)], 1), 0.012, 0.016, 8, 0.7)
    for degrees in np.arange(2.5, 38, 5):
        parts.strip(skin, out, 'gloss', 'nose', [(degrees, 0.835), (degrees, 0.95), (degrees, 1.07)], 0.032, 0.008, 5)
    for z in (0.60, 0.65):
        parts.strip(skin, out, 'black', 'nose', np.stack([32 * np.linspace(-0.4, 1, 12), np.full(12, z)], 1), 0.03, 0.008, 5)
    parts.projector(skin, out, 'nose', (51, 0.638), 10, 0, 1.35, 0.03)
    a = np.linspace(0, 2 * np.pi, 12, endpoint=False)
    eye = skin.seen('nose', [(26, 0.50)])[0]
    parts.tube(out, 'red', eye + np.stack([0 * a, 0.01 + 0.04 * np.cos(a), 0.028 * np.sin(a)], 1), 0.010, 6, True)


def extras(skin, body, near):
    """Side steps."""
    for side in (-1, 1) if near < 2 else ():
        parts.block(body, 'black', (0.17, 1.72, 0.045), (side * 0.93, 0.20, 0.415), 0.02)
        for y in (-0.4, 0.8):
            parts.block(body, 'black', (0.2, 0.05, 0.03), (side * 0.80, y, 0.41), 0, n=2)


# The bed. Its rail is level, and the tailgate stands over a step.
RAIL, DEEP = 1.275, 0.80
INSIDE = box(0, -2.515, 0.795, BED - 0.055)
TAILLAMP = smooth([(62, 1.205), (75, 1.205), (84, 1.19), (85, 0.86), (76, 0.835), (63, 0.835)])


def bed_tail(x, z):
    y = 2.585 - 0.03 * (x / 0.93) ** 2 - 0.10 * (x / 0.93) ** 10
    y = y + 0.065 * (1 - ramp(z, 0.700, 0.730)) - 0.55 * np.maximum(0.55 - z, 0) ** 1.2
    return y - 0.012 * ramp(z, 0.84, 0.87) * (1 - ramp(z, 1.10, 1.13)) * (1 - ramp(x, 0.62, 0.66))


def bed_shape(x, y, z):
    ends = smax(y - BED, -y - bed_tail(x, z), 0.014)
    return smax(smax(x - sides(x, y, z), ends, 0.022), z - RAIL - 0.01 * hill(y + 2.56, 0.05), 0.012)


def bed_draw(skin, near):
    skin.line('side', [(-1.95, BOTTOM), (-1.50, BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    skin.area('hole', 'side', ARCHES[1])
    # The top edge, which is seen from afar too.
    for z in (0.715, 0.74, 1.245, 1.268):
        skin.line('tail', [(0, z), (88, z)])
    skin.line('top', [(0, -2.56), (0.84, -2.56)])
    skin.line('top', [(0.884, -2.45), (0.884, BED - 0.03)])
    skin.area('hole', 'top', INSIDE)
    skin.area('black', 'top', box(0, -2.538, 0.855, BED - 0.02))
    if near:
        gate = [(-1, 0.765), (57, 0.765), (58.5, 0.78), (58.5, 1.262)]
        skin.gap('tail', LineString(gate))
        skin.gap('side', box(-1.98, 1.00, -1.84, 1.12).buffer(0.012, 4).exterior)
    skin.area('taillamp', 'tail', TAILLAMP)
    skin.area('plate', 'tail', box(-15, 0.542, 15, 0.658))
    skin.area('black', 'side', cladding(ARCHES[1]))
    skin.area('satin', 'tail', box(-52, 0.50, 52, 0.70))
    skin.area('black', 'tail', box(-90, 0, 90, 0.74))
    if near:
        y = np.linspace(-2.45, BED - 0.03, 24)
        for z in (0.60, 0.66, 0.72, 1.085, 1.11, 1.135, 1.24):
            skin.line('side', np.stack([y, 0 * y + z], 1))
        for z in (0.69, 0.70, 0.73, 0.84, 0.855, 0.87, 1.10, 1.115, 1.13):
            skin.line('tail', [(0, z), (60, z)])
        parts.flare(skin, (AXLES[1], HUB), ARCH, 4, 0.52)
        # Round the rail and the top of the tailgate.
        for z in (1.17, 1.20, 1.225, 1.258, 1.274):
            skin.line('tail', [(0, z), (88, z)])
        for z in (1.255, 1.266):
            skin.line('side', [(-2.45, z), (BED - 0.03, z)])
        for y in (-2.535, -2.55, -2.57):
            skin.line('top', [(0, y), (0.84, y)])
        for x in (0.872, 0.895):
            skin.line('top', [(x, -2.45), (x, BED - 0.03)])
        for x in (51, 53, 55):
            skin.line('tail', [(x, 0.80), (x, 1.16)])


def bed_lamps(skin, out):
    t = np.linspace(0, 1, 12)
    for z in (1.185, 0.855):
        parts.strip(skin, out, 'red', 'tail', np.stack([65 + 17 * t, 0 * t + z], 1), 0.014, 0.007)
    parts.strip(skin, out, 'red', 'tail', np.stack([0 * t + 65, 1.185 - 0.33 * t], 1), 0.014, 0.007)
    for z, colour in ((1.10, 'red'), (1.02, 'amber'), (0.94, 'lamp')):
        parts.strip(skin, out, colour, 'tail', [(69, z), (74, z), (80, z)], 0.016, 0.022, 8)


def bed_extras(skin, body, near):
    """The inside of the bed, and a hoop behind the cab."""
    low, back, half, front = -1, INSIDE.bounds[1], INSIDE.bounds[2], INSIDE.bounds[3]
    drop = RAIL - 0.016
    ring = [(-half, back), (half, back), (half, front), (-half, front)]
    for (ax, ay), (bx, by) in zip(ring, ring[1:] + ring[:1]):
        q = np.array([(ax, ay, drop), (bx, by, drop), (bx, by, DEEP), (ax, ay, DEEP)])
        way = np.array([ay - by, bx - ax, 0.0])
        body.add('black', [[q[0], q[1], q[2]], [q[0], q[2], q[3]]], np.broadcast_to(way, (2, 3, 3)))
    x = np.linspace(-half, half, 60 if near == 0 else 2)
    rib = 0.010 * (np.sin(x * 2 * np.pi / 0.16) > 0) if near == 0 else 0 * x
    parts.sheet(body, 'black', np.stack([np.stack([x, 0 * x + y, DEEP + rib], 1) for y in (front, back)]), sharp=20)
    if near == 2:
        return
    for side in (-1, 1):
        parts.block(body, 'black', (0.20, 0.86, 0.20), (side * (half - 0.09), AXLES[1], DEEP + 0.07), 0.05)
        foot = [(side * 0.825, BED - 0.10, RAIL), (side * 0.80, BED - 0.13, 1.55), (side * 0.72, BED - 0.13, 1.78)]
        parts.tube(body, 'black', smooth([*foot, (side * 0.45, BED - 0.13, 1.83), (0, BED - 0.13, 1.835)], closed=False),
                   0.032, 10 if near == 0 else 5)
        parts.tube(body, 'black', [(side * 0.79, BED - 0.12, 1.58), (side * 0.825, BED - 0.62, RAIL)], 0.026, 8 if near == 0 else 4)
        parts.block(body, 'black', (0.09, 0.16, 0.02), (side * 0.825, BED - 0.10, RAIL + 0.004), 0.006, n=2)
    if near:
        return
    parts.sticker(skin, body, 'gloss', 'tail', parts.lettering('SARE', 0.115, wide=1.7), (0, 0.985))
    parts.block(body, 'black', (0.24, 0.02, 0.035), (0, -2.583, 1.165), 0.008)


MORE = [SimpleNamespace(
    shape=bed_shape, SPINE=(-1.95, -1.50), HEIGHT=0.88, LOW=(9, 9), LINING=(9, 0, 0), BOTTOM=BOTTOM,
    FLOOR=(-2.45, BED - 0.01), WELLS=AXLES[1:], draw=bed_draw, lamps=bed_lamps, extras=bed_extras)]
