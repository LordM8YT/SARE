"""The world map players see: radar.png, and radar.json that says where it lies.

Drawn from the plan and from every building's outline, so it always matches the
built world.
"""
import json
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from shapely.geometry import LineString, box
from shapely.ops import unary_union

import kit
import plan as P

HALF = 1000                     # m: the map covers -HALF..HALF both ways
SIZE = 2048                     # px
SHARP = 2                       # drawn this much bigger, then scaled down

SEA, SHALLOW, SAND = '#3f86ad', '#6fb0c9', '#ecdcae'
EARTH, TOWN, PARK = '#cdbf93', '#d9d4c6', '#93b078'
PAVEMENT, ROAD, FREEWAY, EDGE = '#efece4', '#8b8f98', '#e3a24c', '#a86f24'


def write(world):
    n = SIZE * SHARP
    scale = n / (2 * HALF)
    image = Image.new('RGB', (n, n), SEA)

    def fill(shape, colour):
        # One mask for the whole shape, so holes stay open.
        mask = Image.new('1', (n, n))
        d = ImageDraw.Draw(mask)
        for g in getattr(shape, 'geoms', [shape]):
            if g.geom_type == 'Polygon' and not g.is_empty:
                for ring, value in ((g.exterior, 1), *((hole, 0) for hole in g.interiors)):
                    d.polygon([((x + HALF) * scale, (HALF - y) * scale) for x, y, *_ in ring.coords], fill=value)
        image.paste(colour, mask=mask)

    here = box(-HALF, -HALF, HALF, HALF)
    land = P.LAND.intersection(here)
    fill(land, EARTH)
    wild = P.DISTRICTS['The Crest'].union(P.DISTRICTS['Dry Flats'])
    town = unary_union([b for b in P.blocks() if b.area < 80000 and not b.representative_point().within(wild)])
    shore = P.blocks()[0].intersection(box(-HALF, -HALF, 40, 300)).difference(P.DISTRICTS['Vista Heights'])
    fill(shore, SAND)
    fill(town, TOWN)
    fill(P.lot_polygon('park'), PARK)
    relief(image)
    fill(here.difference(land), SEA)
    fill(land.buffer(28).difference(land).intersection(here), SHALLOW)
    fill(P.pavements(), PAVEMENT)
    fill(P.carriageways(), ROAD)
    a, b, width = P.PIER
    fill(LineString([a, b]).buffer(width / 2, cap_style='flat'), '#a07a55')
    for shape, colour in world.footprints:
        fill(shape.buffer(0.6), '#6d675c')
        fill(shape, colour)
    for road in (P.ramps(), P.freeway()):       # above everything else
        fill(road.buffer(1.5), EDGE)
        fill(road, FREEWAY)
    image.resize((SIZE, SIZE), Image.LANCZOS).save(os.path.join(kit.OUT, 'radar.png'))
    with open(os.path.join(kit.OUT, 'radar.json'), 'w', encoding='utf-8') as f:
        json.dump({'min': [-HALF, -HALF], 'max': [HALF, HALF]}, f)


def relief(image):
    """Light from the north-west over the hills."""
    m = 500
    c = (np.arange(m) + 0.5) * 2 * HALF / m - HALF
    x, y = np.meshgrid(c, -c)
    down, right = np.gradient(P.height(x, y), 2 * HALF / m)
    light = Image.fromarray(np.uint8(np.clip(128 + 260 * (right + down), 40, 215))).resize(image.size, Image.BICUBIC)
    light = light.filter(ImageFilter.GaussianBlur(3 * SHARP))
    dark = Image.new('RGB', image.size, '#4b4636')
    pale = Image.new('RGB', image.size, '#fffbe9')
    image.paste(dark, mask=light.point(lambda v: max(0, 128 - v)))
    image.paste(pale, mask=light.point(lambda v: max(0, v - 128)))
