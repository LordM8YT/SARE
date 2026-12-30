"""The ambulance: a tall van of our own design, after no real car. No red
cross, which the law keeps for others: a heartbeat line instead."""
import numpy as np
from scipy.interpolate import CubicSpline, PchipInterpolator
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import parts
import police
from sedan import smooth
from skin import hill, ramp, smax, smin

SPINE, HEIGHT = (-2.05, 2.05), 1.00
AXLES, HUB, WHEEL = (1.95, -1.60), 0.40, 0.40
TRACK = 0.88
ORIGIN = 0.70
ARCH = 0.455
BOTTOM = 0.36
LOW, LINING = (1.30, 1.40), (1.36, 0.80, 2.25)
RIMS = 'steel'
PLATE_TEXT = 'M3D 1C'
MIRROR, HANDLES = (2.06, 1.325), [(1.12, 1.13), (0.50, 1.13)]
WIPERS = [((-0.66, 1.385), (0.02, 1.365)), ((0.0, 1.385), (0.64, 1.385))]
FIN = None
PLATE_AT = 0.76
FLOOR = (-2.75, 2.70)
CABIN = dict(driver=(1.35, 0.50), floor=0.80, back=None, dash=(1.41, 0.41), half=0.86,
             doors=((0.98, 2.02),), shelf=None, glass=1.98, sill=1.29, tall=1.10)

hood = CubicSpline([1.6, 2.1, 2.4, 2.65, 2.85, 3.05], [1.40, 1.375, 1.335, 1.275, 1.20, 1.09])
roof = PchipInterpolator([-3.1, -2.9, -2.5, 0.2, 0.75, 1.20, 1.60, 2.0], [2.50, 2.53, 2.55, 2.55, 2.50, 2.36, 2.22, 2.08])


def sides(x, y, z):
    w = 1.005 - 0.075 * np.maximum((y - 1.5) / 1.4, 0) ** 3 - 0.02 * np.maximum((-y - 2.0) / 0.9, 0) ** 3
    w = w - 0.055 * np.maximum(z - 1.25, 0) ** 1.5 - 0.035 * ramp(-z, -0.70, -0.38)
    # Two long grooves.
    w = w - 0.012 * hill(z - 1.215, 0.018) - 0.012 * hill(z - 0.80, 0.03)
    for axle in AXLES:
        r = (np.abs(y - axle) ** 3 + np.abs(np.maximum(z - HUB, 0)) ** 3) ** (1 / 3)
        w = w + 0.030 * (1 - ramp(r, ARCH + 0.04, ARCH + 0.12))
    return w


def nose(x, z):
    y = 2.90 - 0.13 * (x / 0.95) ** 2 - 0.20 * (x / 0.95) ** 8
    y = y - 0.35 * np.maximum(z - 0.95, 0) ** 1.4 - 0.5 * np.maximum(0.60 - z, 0) ** 1.25
    return y + 0.045 * ramp(z, 0.47, 0.51) * (1 - ramp(z, 0.735, 0.775))


def tail(x, z):
    y = 2.87 - 0.03 * (x / 0.95) ** 2 - 0.05 * (x / 0.95) ** 10 - 0.03 * np.maximum(z - 1.2, 0)
    return y + 0.06 * (1 - ramp(z, 0.55, 0.64))


def shape(x, y, z):
    side = x - sides(x, y, z)
    ends = smax(y - nose(x, z), -y - tail(x, z), 0.022)
    top = hood(np.clip(y, 1.6, 3.05)) - 0.03 * (x / 0.95) ** 2 - 0.04 * (x / 0.95) ** 8
    top = top + 0.020 * ramp(y, 2.1, 2.4) * (1 - ramp(x, 0.50, 0.58))
    body = smax(smax(side, ends, 0.030), z - top, 0.020)
    high = z - 1.33
    glass = sides(x, y, z) - 0.015 - 0.10 * high * ramp(y, 0.7, 1.7) - 0.05 * ramp(y, 1.4, 2.2)
    screen = ((y - 2.34) + high * 0.86 + 0.17 * (x / 0.85) ** 2 + 0.10 * high ** 2) * 0.72
    lid = (z - roof(np.clip(y, -3.1, 2.0)) + 0.025 * (x / 0.8) ** 2 + 0.03 * (x / 0.85) ** 8) * 0.95
    tall = smax(smax(x - glass, smax(screen, lid, 0.035), 0.030), -y - tail(x, z), 0.022)
    return smin(body, np.maximum(tall, 1.15 - z), 0.008)


# Seen from the side: y, z.
WINDOW = Polygon(smooth([
    (2.10, 1.375), (1.92, 1.575), (1.70, 1.80), (1.50, 1.955), (1.36, 2.00), (1.10, 2.00), (1.03, 1.95), (1.02, 1.42),
    (1.07, 1.36), (1.9, 1.355)]))
SIDE_WINDOW = Polygon(smooth([
    (0.42, 1.55), (0.42, 1.98), (0.36, 2.03), (-0.32, 2.03), (-0.38, 1.98), (-0.38, 1.55), (-0.32, 1.50), (0.36, 1.50)]))
DOOR = smooth([
    (2.085, 1.33), (2.09, 1.1), (1.99, 0.93), (1.60, 0.90), (1.44, 0.75), (1.39, 0.56), (1.33, 0.51), (1.02, 0.51),
    (0.955, 0.56), (0.955, 1.4), (0.955, 1.98), (1.03, 2.055), (1.38, 2.05), (1.58, 1.96), (1.80, 1.74)])
SLIDING = smooth([
    (0.955, 0.56), (0.89, 0.51), (-0.40, 0.51), (-0.47, 0.56), (-0.47, 1.4), (-0.47, 2.06), (-0.40, 2.13), (0.84, 2.13),
    (0.955, 2.06), (0.955, 1.4)])
ARCHES = [Point(axle, HUB).buffer(ARCH, 24) for axle in AXLES]
BONNET = [(0.0, 2.80), (0.44, 2.78), (0.60, 2.70), (0.70, 2.52), (0.76, 2.27)]
COWL = [(x, 2.345 - 0.17 * (x / 0.85) ** 2) for x in np.linspace(-0.1, 0.80, 12)]
# Seen from ahead or behind: x, z.
SCREEN = Polygon([(-1, 1.32), (0.72, 1.32), (0.835, 1.37), (0.825, 1.55), (0.79, 1.80), (0.735, 1.99), (0.60, 2.045),
                  (0.0, 2.06), (-1, 2.06)])
REAR = Polygon(smooth([(0.10, 1.56), (0.10, 2.06), (0.15, 2.11), (0.61, 2.11), (0.66, 2.06), (0.67, 1.56), (0.62, 1.51), (0.15, 1.51)]))
# Around the ends: degrees, z.
HEADLAMP = smooth([(38, 1.035), (56, 1.095), (68, 1.115), (70, 0.99), (64, 0.875), (50, 0.865), (39, 0.905)])
GRILLE = smooth([(-32, 1.025), (32, 1.025), (33, 0.97), (31, 0.905), (-31, 0.905), (-33, 0.97)])
INTAKE = smooth([(-28, 0.70), (28, 0.70), (31, 0.62), (27, 0.54), (-27, 0.54), (-31, 0.62)])
VENT = smooth([(39, 0.70), (52, 0.70), (55, 0.63), (51, 0.565), (40, 0.565)])
TAILLAMP = smooth([(43.5, 0.95), (43.5, 1.42), (45, 1.45), (51, 1.45), (53, 1.42), (53, 0.95), (51, 0.92), (45, 0.92)])
BAR = 1.30  # where the lights stand


def cladding():
    return unary_union([*(a.buffer(0.045) for a in ARCHES), box(-3, 0, 3, 0.475)])


def draw(skin, near):
    skin.line('side', [(SPINE[0], BOTTOM), (SPINE[1], BOTTOM)])
    for end in ('nose', 'tail'):
        skin.line(end, [(0, BOTTOM), (90, BOTTOM)])
    for arch in ARCHES:
        skin.area('hole', 'side', arch)
    # The edges of the roof at the back.
    for y in (-2.80, -2.835):
        skin.line('top', [(0, y), (0.80, y)])
    for z in (2.42, 2.47):
        skin.line('tail', [(0, z), (43, z)])
    for z in (0.68, 1.30, 1.80, 2.25, 2.40):
        skin.line('side', [(-2.72, z), (0.7, z)])
    skin.line('side', [(-2.72, 0.68), (-2.72, 2.40)])
    if near:
        both = [LineString([*d, d[0]]) for d in (DOOR, SLIDING)]
        rail = LineString([(-0.50, 1.30), (-2.0, 1.30)])
        skin.gap('side', unary_union([*both, rail]).difference(box(1.45, 1.30, 3, 2.3)), WINDOW.buffer(0.012))
        skin.gap('side', box(-2.35, 0.95, -2.20, 1.09).buffer(0.012, 4).exterior)
        skin.gap('top', LineString([(-0.3, BONNET[0][1]), *smooth(BONNET, closed=False)]), box(-3, -3, -0.1, 3))
        door = [(-1, 0.68), (40, 0.68), (41.5, 0.70), (41.5, 2.28), (40, 2.30), (-1, 2.30)]
        skin.gap('tail', unary_union([LineString(door), LineString([(0, 0.68), (0, 2.30)])]))
    for polygon in (WINDOW, SIDE_WINDOW):
        skin.area('window' if polygon is WINDOW else 'gloss', 'side', polygon.buffer(-0.014) if near else polygon)
        skin.area('gloss' if polygon is WINDOW else 'black', 'side', polygon)
    skin.area('window', 'ahead', SCREEN.buffer(-0.028) if near else SCREEN)
    skin.area('gloss', 'ahead', SCREEN)
    skin.area('gloss', 'behind', REAR.buffer(-0.014) if near else REAR)
    skin.area('black', 'behind', REAR)
    if near:
        skin.area('black', 'top', LineString(COWL).buffer(0.05, cap_style='flat'))
    for name, view, polygon in [
            ('headlamp', 'nose', HEADLAMP), ('grille', 'nose', GRILLE), ('intake', 'nose', INTAKE), ('vent', 'nose', VENT),
            ('taillamp', 'tail', TAILLAMP), ('plate', 'tail', box(-12, 0.70, 12, 0.82))]:
        skin.area(name, view, polygon)
    skin.area('black', 'side', cladding())
    skin.area('black', 'nose', box(-90, 0, 90, 0.52))
    skin.area('satin', 'tail', box(-1, 0.43, 38, 0.545))
    skin.area('black', 'tail', box(-90, 0, 90, 0.60))
    # A red band that climbs behind the front wheel, a blue line under it, and
    # slanting stripes across the back doors.
    band = Polygon([(-2.05, 0.86), (0.75, 0.86), (1.30, 1.00), (2.05, 1.00), (2.05, 1.18), (1.20, 1.18), (0.62, 1.03), (-2.05, 1.03)])
    skin.area('red', 'side', band)
    skin.area('blue', 'side', Polygon([(-2.05, 0.815), (0.78, 0.815), (1.02, 0.875), (1.02, 0.905), (0.76, 0.84), (-2.05, 0.84)]))
    for i in range(7):
        at = i * 12 - 24
        stripe = Polygon([(at, 0.86), (at + 6, 0.86), (at + 28, 1.42), (at + 22, 1.42)]).intersection(box(0, 0.86, 41, 1.42))
        if stripe.area:
            skin.area('red', 'tail', stripe)
    skin.area('amber', 'tail', box(-1, 0.86, 41, 1.42))
    if near:
        y = np.linspace(-2.75, 2.3, 60)
        for z in (0.77, 0.80, 0.83, 1.20, 1.215, 1.23, 1.25):
            skin.line('side', np.stack([y, 0 * y + z], 1))
        skin.frame('ahead', SCREEN, 0.018, 0.036, 0.055, 0.075, 0.10)
        for z in (0.555, 0.575, 0.595, 0.615, 0.64):
            skin.line('tail', [(0, z), (88, z)])
        skin.frame('behind', REAR, 0.018, 0.04)
        for z in (2.38, 2.44, 2.455, 2.485, 2.50):
            skin.line('tail', [(0, z), (43, z)])
        for y in (-2.76, -2.82, -2.85):
            skin.line('top', [(0, y), (0.80, y)])
        for z in (0.47, 0.49, 0.51, 0.735, 0.755, 0.775):
            skin.line('nose', [(0, z), (80, z)])
        ys = np.linspace(2.36, 2.78, 10)
        for x in (0.50, 0.54, 0.58):
            skin.line('top', np.stack([0 * ys + x, ys], 1))
        t = np.linspace(-2.7, 1.3, 40)
        for x in (0.74, 0.78, 0.81, 0.84):
            skin.line('top', np.stack([0 * t + x, t], 1))


def lamps(skin, out):
    t = np.linspace(0, 1, 14)
    parts.strip(skin, out, 'lamp', 'nose', np.stack([41 + 26 * t, 1.018 + 0.075 * t - 0.02 * t * t], 1), 0.012, 0.0075)
    for degrees, z in ((46.5, 0.965), (57, 0.985)):
        parts.projector(skin, out, 'nose', (degrees, z), (degrees - 34) * 0.6, 0, 1.6, 0.030)
    parts.strip(skin, out, 'amber', 'nose', np.stack([44 + 19 * t, 0.892 + 0.006 * t], 1), 0.014, 0.009, 8)
    wide = np.linspace(-0.5, 1, 14)
    for z, w in ((0.99, 32), (0.945, 31.5)):
        parts.strip(skin, out, 'satin', 'nose', np.stack([w * wide, np.full(14, z)], 1), 0.010, 0.0095, 8, 1.6)
    for z in (0.585, 0.655):
        parts.strip(skin, out, 'black', 'nose', np.stack([29 * wide, np.full(14, z)], 1), 0.03, 0.008, 5)
    parts.projector(skin, out, 'nose', (46, 0.635), 10, 0, 1.3, 0.03)
    for low, high, colour in ((1.22, 1.41, 'red'), (1.09, 1.19, 'amber'), (0.96, 1.06, 'lamp')):
        for degrees in (46.5, 50):
            parts.strip(skin, out, colour, 'tail', [(degrees, low), (degrees, (low + high) / 2), (degrees, high)], 0.012, 0.016, 8)


def pulse(high):
    """A heartbeat line, about seven times as long as it is high."""
    line = [(-3.4, 0), (-1.5, 0), (-1.2, 0.35), (-0.9, 0), (-0.55, -0.25), (0, 1.3), (0.45, -0.7), (0.75, 0), (1.3, 0.3), (1.7, 0), (3.4, 0)]
    return LineString(np.array(line) * high / 2).buffer(high * 0.055, cap_style='square', join_style='mitre')


def flasher(near, colour):
    out = parts.Mesh()
    parts.block(out, 'black', (0.24, 0.16, 0.03), (0, 0, 0.012), 0.01, n=2)
    parts.block(out, f'{colour} dome', (0.21, 0.13, 0.085), (0, 0, 0.065), 0.03, n=3 if near == 0 else 2)
    if near == 0:
        parts.block(out, colour, (0.13, 0.05, 0.045), (0, 0, 0.055), 0.01, n=2)
    return out


def extras(skin, body, near):
    foot = lambda x, y: skin.seen('top', [(abs(x), y)])[0][2]
    roof = foot(0.0, BAR)
    body.merge(parts.turned(police.lights(near), np.eye(3), (0, BAR, roof + 0.022)))
    for side, colour in ((-1, 'red'), (1, 'blue')):
        body.merge(parts.turned(flasher(near, colour), np.eye(3), (side * 0.66, -2.62, foot(0.66, -2.62) - 0.006)))
    # The wall behind the front seats, and what it hides.
    parts.block(body, 'cloth', (1.84, 0.03, 1.55), (0, 0.80, 1.45), 0, n=2)
    if near == 2:
        return
    lift = 0.0018 if near == 0 else 0.006
    parts.sticker(skin, body, 'red', 'side', parts.lettering('AMBULANCE', 0.22, wide=1.15), (-1.42, 1.72), lift)
    parts.sticker(skin, body, 'blue', 'side', pulse(0.22), (-1.42, 1.42), lift)
    parts.sticker(skin, body, 'red', 'top', parts.lettering('7', 0.62), (0, -0.9), lift)
    for side in (-1, 1):
        parts.block(body, 'black', (0.18, 1.35, 0.045), (side * 0.98, 0.35, 0.37), 0.02)
    if near:
        return
    for x in (-0.42, 0.42):
        parts.block(body, 'black', (0.05, 0.14, roof - foot(x, BAR) + 0.05), (x, BAR, (roof + foot(x, BAR) + 0.02) / 2), 0.005, n=2)
    # Handles on the back doors, a hatch and a fan on the roof, lamps on the sides.
    at = skin.seen('tail', [(0, 1.30)])[0][1]
    for x, z in ((0.10, 1.35), (-0.10, 1.35)):
        parts.block(body, 'black', (0.045, 0.03, 0.20), (x, at - 0.012, z), 0.01)
    parts.block(body, 'white', (0.70, 0.70, 0.05), (0, 0.10, foot(0, 0.1) + 0.012), 0.02)
    parts.block(body, 'black', (0.42, 0.62, 0.12), (0, -1.95, foot(0, -1.95) + 0.05), 0.035)
    for side in (-1, 1):
        for y, colour in ((-0.75, 'blue'), (-2.35, 'red')):
            p = skin.seen('side', [(y, 2.24)])[0] * [side, 1, 1]
            parts.block(body, 'black', (0.02, 0.20, 0.09), p, 0.008)
            parts.block(body, f'{colour} dome', (0.03, 0.17, 0.065), p + [side * 0.008, 0, 0], 0.012)
