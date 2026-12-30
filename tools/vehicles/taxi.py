"""The taxi: the sedan with a roof sign and a line of checks."""
import numpy as np
from shapely.geometry import MultiPolygon, box

import parts
import sedan
from sedan import *  # noqa: F403

RIMS = 'steel'
PLATE_TEXT = 'TX4207'
FIN = None
SIGN = -0.25
CHECK = 0.056


def draw(skin, near):
    sedan.draw(skin, near)


def checks(skin, body, near):
    """Two rows of squares under the line along the side, broken at the gaps
    between the panels."""
    columns = np.arange(-0.86, 0.87, CHECK)
    shape = MultiPolygon([box(y, row * CHECK, y + CHECK - 1e-4, (row + 1) * CHECK - 1e-4)
                          for i, y in enumerate(columns) for row in (0, 1) if (i + row) % 2])
    at = (0, 0.665)
    shape = shape.difference(sedan.unary_union(
        [parts.shapely.affinity.translate(p, 0, -at[1]) for name, view, p in skin.areas if name == 'gap' and view == 'side']
        or [Point(9, 9)]))
    parts.sticker(skin, body, 'gloss', 'side', shape, at, (0.0018, 0.006, 0.014)[near], 0.2)


def extras(skin, body, near):
    checks(skin, body, near)
    roof = skin.seen('top', [(0.0, SIGN)])[0][2]
    sides = 3 if near == 0 else 2
    parts.block(body, 'lamp', (0.62, 0.17, 0.15), (0, SIGN, roof + 0.095), 0.045 if near < 2 else 0, n=sides)
    if near == 2:
        return
    parts.block(body, 'black', (0.66, 0.20, 0.025), (0, SIGN, roof + 0.016), 0.01, n=2)
    for end in (-1, 1):
        def place(p):
            flat = np.full(len(p), SIGN + end * 0.0865)
            return np.stack([-end * p[:, 0], flat, p[:, 1] + roof + 0.097], 1), np.tile([0, end * 1.0, 0], (len(p), 1))
        parts.cut_out(body, 'ink', parts.lettering('TAXI', 0.095, wide=1.2), place)
    lift = 0.0018 if near == 0 else 0.006
    parts.sticker(skin, body, 'ink', 'side', parts.lettering('SARE CAB', 0.105), (0.36, 0.52), lift)
    parts.sticker(skin, body, 'ink', 'side', parts.lettering('4207', 0.105), (-0.58, 0.52), lift)
    parts.sticker(skin, body, 'ink', 'top', parts.lettering('TAXI', 0.12, wide=1.2), (0, -2.0), lift)
