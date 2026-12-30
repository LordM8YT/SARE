"""The police cruiser: the sedan with white doors, a light bar and a push bar."""
import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union

import parts
import sedan
from sedan import *  # noqa: F403
from skin import Mesh

ORIGIN = 0.56
RIMS = 'steel'
PLATE_TEXT = 'PD0911'
FIN = None
BAR = -0.17  # where the light bar is along the car


def draw(skin, near):
    sedan.draw(skin, near)
    # The doors up to the fold along the side.
    y = np.linspace(-1.5, 1.5, 40)
    below = Polygon([*zip(y, crease(y)), (1.5, 0), (-1.5, 0)])
    skin.area('white', 'side', unary_union([Polygon(FRONT_DOOR), Polygon(REAR_DOOR)]).intersection(below))


def lights(near):
    """The light bar: a black tray with LEDs under red and blue domes. Red is on
    the left, like the engine's flashes."""
    out = Mesh()
    if near == 2:
        for side, colour in ((-1, 'red'), (1, 'blue')):
            parts.block(out, colour, (0.56, 0.24, 0.08), (side * 0.30, 0, 0.045), 0, n=2)
        return out
    parts.block(out, 'black', (1.16, 0.27, 0.035), (0, 0, 0.0175), 0.012)
    parts.block(out, 'black', (0.13, 0.25, 0.075), (0, 0, 0.055), 0.015)
    for side, colour in ((-1, 'red'), (1, 'blue')):
        parts.block(out, f'{colour} dome', (0.505, 0.255, 0.066), (side * 0.32, 0, 0.066), 0.03, n=3)
        if near:
            parts.block(out, colour, (0.46, 0.20, 0.035), (side * 0.32, 0, 0.052), 0, n=2)
            continue
        for front in (-1, 1):
            for i in range(4):
                at = (side * (0.13 + i * 0.125), front * 0.085, 0.060)
                parts.block(out, 'gloss', (0.112, 0.03, 0.042), at, 0.005, n=2)
                for led in range(4):
                    parts.block(out, colour if led % 3 else 'lamp', (0.018, 0.006, 0.026),
                                (at[0] + (led - 1.5) * 0.024, at[1] + front * 0.016, 0.060), 0, n=2)
            parts.block(out, 'gloss', (0.03, 0.10, 0.042), (side * 0.545, 0, 0.060), 0.005, n=2)
    if near == 0:
        for front in (-1, 1):
            parts.block(out, 'lamp', (0.09, 0.006, 0.03), (0, front * 0.126, 0.055), 0.002, n=2)
    return out


def push_bar(skin, near):
    out = Mesh()
    front = skin.seen('nose', [(0, 0.45)])[0][1]
    sides = 10 if near == 0 else 5
    for x in (-0.23, 0.23):
        parts.block(out, 'black', (0.035, 0.05, 0.47), (x, front + 0.065, 0.485), 0.014)
        for z in (0.36, 0.56):
            parts.block(out, 'black', (0.03, 0.16, 0.04), (x, front - 0.01, z), 0.008, n=2)
    for z in (0.30, 0.50, 0.69):
        parts.tube(out, 'black', [(x, front + 0.062, z) for x in (-0.31, -0.1, 0.1, 0.31)], 0.019, sides)
    # Hoops that go round the lamps.
    for side in (-1, 1):
        path = smooth([(0.23, 0.062, 0.69), (0.50, 0.03, 0.705), (0.70, -0.13, 0.62), (0.66, -0.07, 0.42),
                       (0.40, 0.045, 0.36), (0.23, 0.062, 0.36)], closed=False)
        parts.tube(out, 'black', path * [side, 1, 1] + [0, front, 0], 0.016, sides)
    return out


def extras(skin, body, near):
    roof = skin.seen('top', [(0.0, BAR)])[0][2]
    body.merge(parts.turned(lights(near), np.eye(3), (0, BAR, roof + 0.022)))
    if near == 2:
        return
    body.merge(push_bar(skin, near))
    lift = 0.0018 if near == 0 else 0.006
    parts.sticker(skin, body, 'ink', 'side', parts.lettering('POLICE', 0.17, wide=1.15), (-0.13, 0.60), lift)
    parts.sticker(skin, body, 'white', 'top', parts.lettering('POLICE', 0.12, wide=1.15), (0, -2.0), lift)
    parts.sticker(skin, body, 'white', 'top', parts.lettering('27', 0.38), (0, -0.85), lift)
    if near:
        return
    for x in (-0.42, 0.42):
        foot = skin.seen('top', [(abs(x), BAR)])[0][2]
        parts.block(body, 'black', (0.05, 0.14, roof - foot + 0.03), (x, BAR, (roof + foot + 0.02) / 2), 0.005, n=2)
    # Spotlights at the windscreen, and aerials on the boot.
    for side in (-1, 1):
        at = skin.seen('side', [(0.90, 0.985)])[0] * [side, 1, 1] + [side * 0.035, 0.03, 0.055]
        lamp = Mesh()
        parts.lathe(lamp, 'black', [(-0.075, 0.0), (-0.07, 0.03), (-0.04, 0.055), (0.0, 0.066), (0.012, 0.066)], 20)
        parts.lathe(lamp, 'chrome', [(0.012, 0.066), (0.014, 0.060), (0.002, 0.055)], 20)
        parts.lathe(lamp, 'lamp', [(0.002, 0.055), (0.008, 0.03), (0.010, 0.0)], 20)
        body.merge(parts.turned(lamp, parts.about('z', -side * 8) @ parts.ahead(), at))
        parts.tube(body, 'black', [at + [0, -0.03, -0.04], at + [-side * 0.06, -0.06, -0.10]], 0.011, 6)
    for x, y in ((-0.35, -1.98), (0.42, -1.90)):
        foot = skin.seen('top', [(abs(x), y)])[0][2]
        parts.tube(body, 'black', [(x, y, foot), (x, y - 0.005, foot + 0.03)], 0.012, 6)
        parts.tube(body, 'black', [(x, y, foot), (x, y - 0.05, foot + 0.42)], 0.0028, 4)
    # The cage behind the front seats.
    for z in (0.62, 1.31):
        parts.tube(body, 'black', [(-0.62 + 0.1 * (z > 1), -0.66, z), (0.62 - 0.1 * (z > 1), -0.66, z)], 0.012, 6)
    for x in np.linspace(-0.52, 0.52, 14):
        parts.tube(body, 'black', [(x, -0.66, 0.62), (x, -0.66, 1.31)], 0.004, 4)
