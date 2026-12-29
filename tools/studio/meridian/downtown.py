"""Downtown and Midtown: the skyline, the street walls and the alleys.

How it works, top to bottom:

- textures: tiling walls, two curtain walls and five atlases (windows, shops,
  doors, signs, cut-outs), all painted here with numpy and Pillow
- `Face`: one upright side of a building with its own axes (along, up, out)
- `upper`, `street_floor`, `arcade_floor`, `alley_floor`: the facade system.
  Glass lies in one plane, piers and spandrels stand in front of it, so every
  window has a real recess and still costs only a few triangles
- `Building`: footprint, storeys, setbacks and a style. Each side looks at what
  is next to it (street, alley, neighbour) and dresses accordingly
- special buildings: the Meridian Tower, seven more towers, cinema, mall, ...
- `BLOCKS`: the layout. Change a line there to change the city
"""
import functools
import math
import os
import random

import numpy as np
import shapely
import shapely.affinity
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from shapely.geometry import LineString, Point, Polygon, box

import places_tex  # noqa: F401: registers the clay roof tiles
import plan
from kit import COL, NOCOL, PREFIX, Mesh, World, cloud, image, material, noise, rgb

FONTS = '/usr/share/fonts'

# The engine streams big worlds: past 700 m it draws only meshes whose name
# says so (docs/content-packs.md). Towers are drawn to the horizon; every other
# building leaves a plain stand-in, so the city never melts away.
HORIZON, STAND_IN = 'horizon', 'stand_in'
PREFIX.update({HORIZON: 'NOCOL_GROUND_', STAND_IN: 'NOCOL_FAR_'})


# --- Textures: walls -------------------------------------------------------------

def _joints(n, rows, cols, width, shift=0.5):
    """1 on joints of a running bond of rows x cols, plus an id per brick."""
    y, x = np.mgrid[0:n, 0:n]
    row = y * rows // n
    xs = (x + (row % 2) * shift * n / cols) % n
    col = (xs * cols / n).astype(int)
    fy, fx = y * rows / n % 1 * n / rows, xs * cols / n % 1 * n / cols
    return (fy < width) | (fx < width), row * 131 + col * 17


def _streaks(n, seed):
    """Tileable rain streaks: noise smeared downwards."""
    r = np.random.default_rng(seed)
    s = np.repeat(r.random((1, n)), n, 0)
    for _ in range(3):
        s = (s + np.roll(s, 1, 1) + np.roll(s, -1, 1)) / 3
    return s * cloud(n, 3, 4, seed + 1)


def stucco():
    n = 512
    a = 0.90 + 0.10 * cloud(n, 4, 7, 3, 0.62) - 0.13 * np.clip(cloud(n, 3, 4, 8) - 0.5, 0, 1)
    return image(a - 0.10 * _streaks(n, 5))


def brick():
    n = 1024                                    # 4.2 m: 20 stretchers across, 56 courses
    joint, ident = _joints(n, 56, 20, 2.4)
    tone = np.random.default_rng(4).random(8000)[ident % 8000]
    a = 0.70 + 0.22 * tone + 0.12 * (cloud(n, 16, 5, 2) - 0.5) + 0.14 * (cloud(n, 3, 3, 6) - 0.5)
    c = np.stack([a, a * (0.93 + 0.05 * tone), a * (0.90 + 0.06 * tone)], -1)
    c[joint] = c[joint] * 0.35 + np.array([0.80, 0.77, 0.72]) * 0.58
    return c


def concrete():
    n = 1024                                    # 7.2 m: formwork 2.4 x 1.2 m with tie holes
    a = 0.76 + 0.20 * (cloud(n, 5, 7, 12, 0.6) - 0.4) - 0.16 * _streaks(n, 15)
    y, x = np.mgrid[0:n, 0:n]
    px, py = x * 3 / n, y * 6 / n
    ident = px.astype(int) * 7 + py.astype(int) * 3
    a = a + (np.random.default_rng(2).random(64)[ident % 64] - 0.5) * 0.07
    a[(px % 1 < 0.007) | (py % 1 < 0.014)] *= 0.74
    hole = np.hypot((px % 0.5 - 0.25) * 2.4, (py % 1 - 0.5) * 1.2) < 0.03
    a[hole] *= 0.6
    return image(a, '#fbf6ec')


def stone():
    n = 1024                                    # 4.8 m: ashlar 1.2 x 0.6 m
    joint, ident = _joints(n, 8, 4, 4)
    tone = np.random.default_rng(9).random(999)[ident % 999]
    a = 0.80 + 0.11 * tone + 0.14 * (cloud(n, 8, 6, 31) - 0.5) - 0.07 * _streaks(n, 33)
    a[joint] *= 0.86
    return image(a, '#fff8ea')


def roof():
    n = 512                                     # 9 m of tar and gravel with felt seams
    a = 0.70 + 0.30 * (cloud(n, 5, 7, 51, 0.7) - 0.45)
    a[np.arange(n) * 8 // n * n // 8 == np.arange(n)] *= 0.82
    a -= 0.16 * np.clip(cloud(n, 3, 3, 57) - 0.55, 0, 1) * 4
    return image(a)


# --- Textures: curtain walls -------------------------------------------------------

def _sky_glass(h, w, seed, low=(0.24, 0.31, 0.35), high=(0.66, 0.75, 0.80)):
    """A painted reflection of sky and cloud, tileable across and up."""
    n = cloud(1024, 3, 5, seed, 0.5)[:h, :w]
    t = np.clip((n - 0.30) * 2.1, 0, 1)[..., None]
    return np.array(low) * (1 - t) + np.array(high) * t


def curtain():
    """16 panes across, 8 storeys up; blue glass with darker spandrels."""
    n = 1024
    c = _sky_glass(n, n, 71)
    y, x = np.mgrid[0:n, 0:n]
    px, py = x * 16 / n, y * 8 / n
    ident = px.astype(int) + py.astype(int) * 16
    r = np.random.default_rng(5)
    c *= (0.86 + 0.28 * r.random(128))[ident][..., None]
    blind = (r.random(128) < 0.22)[ident] & (py % 1 < (0.15 + 0.45 * r.random(128))[ident])
    c[blind] = c[blind] * 0.45 + np.array([0.80, 0.80, 0.76]) * 0.5
    lit = (r.random(128) < 0.05)[ident] & (py % 1 < 0.7)
    c[lit] = c[lit] * 0.5 + np.array([1.0, 0.88, 0.68]) * 0.38
    spandrel = py % 1 > 0.76
    c[spandrel] = c[spandrel] * 0.55 + 0.05
    c[(px % 1 < 0.07)] = (0.70, 0.73, 0.75)
    c[(np.abs(py % 1 - 0.76) < 0.02) | (py % 1 < 0.02)] = (0.62, 0.66, 0.68)
    return c


def ribbon():
    """8 storeys of ribbon windows between pale bands."""
    n = 1024
    c = _sky_glass(n, n, 83, (0.16, 0.19, 0.21), (0.52, 0.60, 0.65))
    y, x = np.mgrid[0:n, 0:n]
    px, py = x * 12 / n, y * 8 / n
    r = np.random.default_rng(6)
    ident = px.astype(int) + py.astype(int) * 12
    blind = (r.random(96) < 0.35)[ident] & (py % 1 < (0.12 + 0.4 * r.random(96))[ident])
    c[blind] = c[blind] * 0.4 + np.array([0.84, 0.82, 0.76]) * 0.5
    c[px % 1 < 0.05] = (0.30, 0.31, 0.32)
    band = py % 1 > 0.56
    b = 0.86 + 0.12 * (cloud(n, 6, 6, 22) - 0.5) - 0.12 * _streaks(n, 24)
    c[band] = (b[..., None] * np.array([1, 0.985, 0.95]))[band]
    c[(py % 1 > 0.56) & (py % 1 < 0.60)] *= 0.72                   # shade under the sill
    c[py % 1 < 0.05] *= 0.6
    return c


# --- Textures: atlases ---------------------------------------------------------------

@functools.lru_cache(None)
def font(name, size):
    for folder, _, files in os.walk(FONTS):
        if name + '.ttf' in files:
            return ImageFont.truetype(os.path.join(folder, name + '.ttf'), size)
    return ImageFont.load_default(size)


def _array(img):
    return np.asarray(img, float) / 255


def _hex(c, k=1.0):
    h = c.lstrip('#')
    return tuple(min(255, int(int(h[i:i + 2], 16) * k)) for i in (0, 2, 4))


def _pane(w, h, rng, warm=False):
    """One sheet of glass: the sky above, the houses opposite below, a slanting
    gleam. Rooms with a lamp on are warm instead."""
    t = np.linspace(0, 1, h)[:, None, None]
    top, low = np.array([0.66, 0.76, 0.82]), np.array([0.31, 0.40, 0.46])
    if warm:
        top, low = np.array([0.84, 0.77, 0.64]), np.array([0.62, 0.53, 0.42])
    a = np.broadcast_to(top * (1 - t) + low * t, (h, w, 3)).copy()
    if not warm:                                        # roofs of the other side of the street
        edge = h * rng.uniform(0.52, 0.72)
        for k in range(3):
            x0, up = int(w * (k + rng.uniform(-0.2, 0.2)) / 3), int(edge + h * rng.uniform(-0.10, 0.10))
            a[up:, max(0, x0):] = a[up:, max(0, x0):] * 0.45 + np.array([0.52, 0.47, 0.41]) * rng.uniform(0.40, 0.56)
    x = np.arange(w)[None] + np.arange(h)[:, None] * 0.55
    a[((x + rng.random() * w) % (w * 1.3)) < w * 0.32] *= 1.14
    return Image.fromarray((np.clip(a * rng.uniform(0.86, 1.08), 0, 1) * 255).astype(np.uint8))


WINDOWS = {'sash': 0, 'casement': 1, 'steel': 2, 'office': 3, 'blinds': 4, 'deco': 5, 'french': 6, 'bath': 7}


def windows():
    """8 rows of styles, 8 different windows in each. Two rooms in 8 are lit."""
    s = 256                                             # painted at double size
    out = Image.new('RGB', (8 * s, 8 * s))
    frames = ['#efe9dc', '#2f3a3c', '#3b4442', '#22282c', '#c9c6bd', '#2f6a62', '#f3efe6', '#e4ded0']
    cloth = ['#efe6d4', '#d9c7a4', '#b9c4bd', '#c98f6d', '#e6dcc8', '#8fa3a8']
    for row in range(8):
        for col in range(8):
            rng = random.Random(row * 91 + col)
            img = _pane(s, s, rng, warm=col in (3, 6))
            d = ImageDraw.Draw(img)
            if row in (0, 1, 5, 6) and rng.random() < 0.75:     # curtains
                c, reach = rng.choice(cloth), rng.uniform(0.10, 0.36)
                for side in (0, 1):
                    for k in range(5):
                        x0 = k * reach * s / 5
                        x0 = s - x0 - reach * s / 5 if side else x0
                        d.rectangle([x0, 0, x0 + reach * s / 5, s], fill=_hex(c, 0.62 + 0.13 * (k % 3)))
            if row in (3, 4) or (row == 0 and col == 5):        # blinds
                down = rng.choice([0, 0.2, 0.35, 0.6, 0.9]) * s
                for y in range(0, int(down), 9):
                    d.rectangle([0, y, s, y + 6], fill=_hex('#d8d3c4', 0.80))
            if row in (0, 6) and rng.random() < 0.5:            # a plant or a lamp on the sill
                x = rng.uniform(0.3, 0.7) * s
                d.ellipse([x - 26, s - 78, x + 26, s - 26], fill=(58, 84, 46))
                d.rectangle([x - 14, s - 34, x + 14, s], fill=(150, 88, 60))
            f, dark = _hex(frames[row]), _hex(frames[row], 0.62)

            def bar(x0, y0, x1, y1):
                d.rectangle([x0 * s + 5, y0 * s + 5, x1 * s + 5, y1 * s + 5], fill=(24, 30, 34))
                d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], fill=f)
            grid = {0: ([0.5], [0.5]), 1: ([0.5], [0.28]), 2: ([0.25, 0.5, 0.75], [0.2, 0.4, 0.6, 0.8]), 3: ([0.62], []),
                    4: ([0.33, 0.67], []), 5: ([0.33, 0.67], [0.25, 0.5, 0.75]), 6: ([0.5], [0.22]), 7: ([], [0.5])}[row]
            t = {2: 0.012, 3: 0.016, 5: 0.014}.get(row, 0.022)
            for x in grid[0]:
                bar(x - t, 0, x + t, 1)
            for y in grid[1]:
                bar(0, y - t, 1, y + t)
            for box_ in ((0, 0, 1, 0.045), (0, 0.95, 1, 1), (0, 0, 0.045, 1), (0.955, 0, 1, 1)):
                bar(*box_)
            shade = Image.new('L', (s, s), 0)                   # the lintel's shade
            ImageDraw.Draw(shade).rectangle([0, 0, s, 34], fill=105)
            img.paste(dark, mask=shade.filter(ImageFilter.GaussianBlur(10)))
            out.paste(img, (col * s, row * s))
    return _array(out.resize((1024, 1024), Image.LANCZOS))


SHOPS = ['clothes', 'books', 'cafe', 'electronics', 'grocery', 'bar', 'salon', 'lobby', 'gallery', 'flowers', 'diner',
         'empty', 'shutter', 'gym', 'records', 'office']


def shops():
    """The back walls of 16 kinds of shop, lit from above. `shopfront` stands
    them at the end of a real little room behind the glass."""
    s = 512
    out = Image.new('RGB', (4 * s, 4 * s))
    bright = ['#e2603f', '#f0bb40', '#46a09a', '#f6ecd6', '#6a90c8', '#d67c9a', '#8bae5a', '#bd6238', '#f3cfa6']
    paint = {'clothes': '#efe0cb', 'books': '#8f4a34', 'cafe': '#d9a36c', 'electronics': '#5f8296', 'grocery': '#f2ead6', 'bar': '#8a4636',
             'salon': '#e9b9a4', 'lobby': '#e2c79c', 'gallery': '#f4efe4', 'flowers': '#a9c4a0', 'diner': '#5fa39a', 'empty': '#d8c8a8',
             'gym': '#d3d4ce', 'records': '#e0a645', 'office': '#e6ddca', 'shutter': '#9aa09c'}
    for i, kind in enumerate(SHOPS):
        rng = random.Random(400 + i)
        y, x = np.mgrid[0:s, 0:s] / s                               # pools of light under four ceiling spots
        pool = sum(np.exp(-(((x - (k + 0.5) / 4) / 0.10) ** 2 + ((y - 0.10) / 0.42) ** 2)) for k in range(4))
        base = np.array(_hex(paint[kind])) / 255
        a = base * (0.80 + 0.34 * np.clip(pool, 0, 1.2) - 0.14 * y)[..., None] * np.array([1.04, 1.0, 0.94])
        img = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
        d = ImageDraw.Draw(img)

        def shelf(y0, y1, x0=0.06, x1=0.94, kinds=bright, wide=(10, 26), wood='#8a6444'):
            d.rectangle([x0 * s, y0 * s, x1 * s, y1 * s], fill=_hex(wood, 0.80))
            x = x0 * s + 5
            while x < x1 * s - 22:
                w = rng.randint(*wide)
                h = rng.uniform(0.55, 0.90) * (y1 - y0) * s
                c = _hex(rng.choice(kinds), rng.uniform(0.80, 1.08))
                d.rectangle([x, y1 * s - h, x + w - 2, y1 * s - 4], fill=c)
                d.rectangle([x, y1 * s - h, x + w - 2, y1 * s - h + 4], fill=tuple(min(255, int(v * 1.25)) for v in c))
                x += w
            d.rectangle([x0 * s, y1 * s - 5, x1 * s, y1 * s + 3], fill=_hex(wood, 1.35))
        if kind in ('books', 'grocery', 'records', 'electronics'):
            wide = {'books': (6, 14), 'records': (30, 34)}.get(kind, (14, 36))
            for k in range(5):
                shelf(0.16 + 0.155 * k, 0.295 + 0.155 * k, wide=wide)
        elif kind in ('cafe', 'bar', 'diner'):
            d.rectangle([s * 0.05, s * 0.12, s * 0.40, s * 0.46], fill=(38, 44, 42), outline=_hex('#b98d5a'), width=6)   # the menu
            for k in range(7):
                d.line([s * 0.09, s * (0.17 + 0.04 * k), s * rng.uniform(0.22, 0.30), s * (0.17 + 0.04 * k)], fill=(236, 230, 214), width=4)
                d.line([s * 0.33, s * (0.17 + 0.04 * k), s * 0.37, s * (0.17 + 0.04 * k)], fill=(240, 196, 90), width=4)
            shelf(0.14, 0.27, 0.46, 0.95, ['#f4ecdc', '#c99d66', '#8cb08a', '#e8b050'])
            shelf(0.33, 0.46, 0.46, 0.95, ['#8f5a36', '#4d906c', '#dcb450', '#bf4c38', '#f4ecdc'])
            for k in range(14):                                     # tiles behind the counter
                d.rectangle([s * (0.03 + k * 0.068), s * 0.50, s * (0.092 + k * 0.068), s * 0.60], fill=_hex('#eee6d4', rng.uniform(0.86, 1.04)))
            d.rectangle([0, s * 0.62, s, s * 0.90], fill=_hex(('#7c5236', '#5b7f78', '#a85038')[i % 3]))
            d.rectangle([0, s * 0.60, s, s * 0.64], fill=_hex('#f0e4cc'))
            for k in range(3):                                      # who works here
                x = s * (0.16 + 0.32 * k)
                d.ellipse([x + 14, s * 0.42, x + 46, s * 0.42 + 38], fill=_hex(('#d9ab84', '#8a5c3e', '#c08a64')[k]))
                d.rounded_rectangle([x, s * 0.495, x + 60, s * 0.61], 14, fill=_hex(('#f2ead8', '#3d6f6a', '#d9583b')[k]))
        elif kind == 'clothes':
            for y in (0.16, 0.54):
                d.rectangle([s * 0.05, s * y, s * 0.95, s * y + 6], fill=(150, 116, 76))
                for k in range(15):
                    x = s * (0.055 + 0.059 * k)
                    d.polygon([(x + 4, s * y + 8), (x + 22, s * y + 8), (x + 27, s * (y + rng.uniform(0.22, 0.30))), (x, s * (y + 0.26))],
                              fill=_hex(bright[(k // 3 + int(y * 10)) % 9], rng.uniform(0.84, 1.05)))
        elif kind == 'salon':
            for k in range(3):
                x = s * (0.10 + 0.30 * k)
                d.rounded_rectangle([x, s * 0.16, x + 106, s * 0.60], 40, fill=(250, 238, 212))
                d.rounded_rectangle([x + 9, s * 0.18, x + 97, s * 0.58], 34, fill=(172, 200, 206))
                d.rectangle([x - 6, s * 0.66, x + 112, s * 0.71], fill=(250, 246, 236))
                for j in range(5):
                    d.rectangle([x + 6 + 20 * j, s * 0.61, x + 16 + 20 * j, s * 0.66], fill=_hex(bright[(j + k) % 9]))
        elif kind in ('lobby', 'office'):
            for k in range(12):                                     # panelled wall
                d.rectangle([k * s / 12 + 3, s * 0.10, (k + 1) * s / 12 - 3, s * 0.92], fill=_hex('#b98856' if kind == 'lobby' else '#d8d4c6', rng.uniform(0.94, 1.06)))
            d.ellipse([s * 0.41, s * 0.24, s * 0.59, s * 0.42], outline=(250, 236, 200), width=10)
            d.rectangle([s * 0.24, s * 0.60, s * 0.76, s * 0.88], fill=_hex('#f2ead8'))
            d.rectangle([s * 0.22, s * 0.58, s * 0.78, s * 0.62], fill=_hex('#5a4a3a'))
        elif kind == 'gallery':
            for k in range(3):
                x = s * (0.06 + 0.31 * k)
                d.rectangle([x - 5, s * 0.22 - 5, x + s * 0.25 + 5, s * 0.66 + 5], fill=(60, 52, 44))
                d.rectangle([x, s * 0.22, x + s * 0.25, s * 0.66], fill=_hex(bright[k + 1]))
                d.ellipse([x + 16, s * 0.28, x + 88, s * 0.46], fill=_hex(bright[k + 4]))
                d.polygon([(x, s * 0.66), (x + 60, s * 0.45), (x + s * 0.25, s * 0.66)], fill=_hex(bright[(k * 5 + 3) % 9]))
        elif kind == 'flowers':
            for y in (0.40, 0.62, 0.84):
                d.rectangle([0, s * y, s, s * y + 8], fill=(134, 98, 66))
            for k in range(420):
                row = rng.randrange(3)
                x, y = rng.uniform(0, s), s * (0.38 + 0.22 * row - abs(rng.gauss(0, 0.07)))
                e = rng.uniform(6, 15)
                d.ellipse([x - e, y - e, x + e, y + e],
                          fill=_hex(rng.choice(['#5f9048', '#7fb058', '#e8668a', '#f8cf4c', '#fbf2e2', '#f0894a', '#b07ac8']), rng.uniform(0.85, 1.05)))
        elif kind == 'gym':
            d.rectangle([s * 0.04, s * 0.16, s * 0.96, s * 0.56], fill=(176, 198, 204))
            for k in range(1, 5):
                d.rectangle([s * 0.184 * k + 14, s * 0.16, s * 0.184 * k + 18, s * 0.56], fill=(236, 238, 234))
            for y in (0.68, 0.80):
                d.rectangle([s * 0.08, s * y, s * 0.92, s * y + 8], fill=(52, 54, 58))
                for k in range(11):
                    d.ellipse([s * (0.09 + 0.075 * k), s * y - 24, s * (0.09 + 0.075 * k) + 30, s * y + 4], fill=_hex(bright[k % 3], 0.95))
        elif kind == 'empty':
            for k in range(6):
                d.rectangle([k * s / 6 + 2, 0, (k + 1) * s / 6, s], fill=_hex('#d4c4a4', rng.uniform(0.90, 1.05)))
            d.rectangle([s * 0.3, s * 0.36, s * 0.7, s * 0.60], fill=(250, 245, 232))
            d.text((s * 0.5, s * 0.48), 'FOR LEASE', font=font('LiberationSans-Bold', 32), fill=(190, 48, 38), anchor='mm')
        elif kind == 'shutter':
            for y in range(0, s, 20):
                d.rectangle([0, y, s, y + 20], fill=_hex('#9aa09c', 0.92))
                d.rectangle([0, y, s, y + 5], fill=_hex('#5f6563'))
        out.paste(img, (i % 4 * s, i // 4 * s))
    return _array(out.resize((1024, 1024), Image.LANCZOS))


# name -> pixel box (x, y, w, h) in the 1024 atlas
DOORS = {'glass': (0, 0, 128, 256), 'oak': (128, 0, 128, 256), 'panel': (256, 0, 128, 256), 'steel': (384, 0, 128, 256),
         'green': (512, 0, 128, 256), 'red': (640, 0, 128, 256), 'blue': (768, 0, 128, 256), 'brass': (896, 0, 128, 256),
         'shutter': (0, 256, 256, 256), 'garage': (256, 256, 256, 256), 'louvre': (512, 256, 256, 256),
         'fan': (768, 256, 256, 256), 'meters': (0, 512, 256, 256), 'dumpster': (256, 512, 256, 256),
         'tiles': (512, 512, 256, 256), 'planks': (768, 512, 256, 256), 'hoarding': (0, 768, 512, 256),
         'crates': (512, 768, 256, 256), 'corrugated': (768, 768, 256, 256)}


def doors():
    img = Image.new('RGB', (1024, 1024), (120, 120, 116))
    d = ImageDraw.Draw(img)
    rng = random.Random(77)

    def at(name):
        return DOORS[name]
    for name, c in (('glass', '#262c30'), ('oak', '#8a5a34'), ('brass', '#b08a44')):
        x, y, w, h = at(name)
        d.rectangle([x, y, x + w, y + h], fill=_hex(c))
        img.paste(_pane(w - 32, h - 66, rng, warm=True).point(lambda v: int(v * 0.80)), (x + 16, y + 16))
        d.rectangle([x + 16, y + 16, x + w - 16, y + 60], fill=(128, 150, 160))
        d.rectangle([x + w - 30, y + 96, x + w - 24, y + 178], fill=(214, 206, 188))
        d.rectangle([x, y, x + w, y + 5], fill=_hex(c, 0.5))
    for name, c in (('panel', '#4c3527'), ('steel', '#8b918e'), ('green', '#3f6655'), ('red', '#a13f2e'), ('blue', '#3c6284')):
        x, y, w, h = at(name)
        d.rectangle([x, y, x + w, y + h], fill=_hex(c))
        d.rectangle([x + 5, y + 5, x + w - 5, y + h], outline=_hex(c, 0.6), width=3)
        if name in ('panel', 'red', 'blue'):
            for px, py, pw, ph in ((18, 24, 40, 90), (70, 24, 40, 90), (18, 140, 40, 90), (70, 140, 40, 90)):
                d.rectangle([x + px, y + py, x + px + pw, y + py + ph], fill=_hex(c, 0.75), outline=_hex(c, 1.3), width=2)
        else:
            d.rectangle([x + 40, y + 34, x + 88, y + 74], fill=(52, 62, 66), outline=_hex(c, 0.6), width=3)
            for k in range(60):                                     # scuffs and rust
                px, py = rng.randint(6, w - 10), rng.randint(150, h - 4)
                d.line([x + px, y + py, x + px + rng.randint(1, 5), y + py + rng.randint(2, 14)], fill=_hex('#6e5a46'))
        d.ellipse([x + w - 24, y + 130, x + w - 14, y + 140], fill=(216, 200, 150))
    for name, c, step in (('shutter', '#a3a8a4', 11), ('garage', '#c9c2b2', 42), ('louvre', '#a9aeac', 16),
                          ('corrugated', '#b4b8b6', 16)):
        x, y, w, h = at(name)
        for k in range(0, 256, step):
            r = [x, y + k, x + w, y + k + step] if name != 'corrugated' else [x + k, y, x + k + step, y + h]
            d.rectangle(r, fill=_hex(c, rng.uniform(0.94, 1.02)))
            r = [x, y + k, x + w, y + k + step * 0.3] if name != 'corrugated' else [x + k, y, x + k + step * 0.4, y + h]
            d.rectangle(r, fill=_hex(c, 0.60 if name != 'garage' else 0.8))
    x, y, w, h = at('fan')
    d.rectangle([x, y, x + w, y + h], fill=_hex('#b9bdb9'))
    d.rectangle([x + 6, y + 6, x + w - 6, y + h - 6], outline=_hex('#80867f'), width=4)
    d.ellipse([x + 26, y + 26, x + 230, y + 230], fill=(44, 48, 50))
    for k in range(6):
        d.pieslice([x + 36, y + 36, x + 220, y + 220], k * 60, k * 60 + 34, fill=(92, 98, 100))
    for k in range(3):
        d.ellipse([x + 26 + k * 30, y + 26 + k * 30, x + 230 - k * 30, y + 230 - k * 30], outline=(150, 156, 156), width=3)
    x, y, w, h = at('meters')
    d.rectangle([x, y, x + w, y + h], fill=_hex('#8e9490'))
    for k in range(6):
        px, py = x + 12 + k % 3 * 80, y + 12 + k // 3 * 122
        d.rectangle([px, py, px + 70, py + 108], fill=_hex('#a7ada8'), outline=_hex('#5d625f'), width=3)
        d.ellipse([px + 14, py + 14, px + 56, py + 56], fill=(218, 222, 216), outline=(60, 64, 62), width=3)
    x, y, w, h = at('dumpster')
    d.rectangle([x, y, x + w, y + h], fill=_hex('#4f7d63'))
    for k in range(5):
        d.rectangle([x + 8 + k * 50, y + 30, x + 22 + k * 50, y + h], fill=_hex('#3d634e'))
    d.rectangle([x, y, x + w, y + 26], fill=_hex('#33443c'))
    for k in range(90):
        px, py = x + rng.randint(0, 250), y + rng.randint(120, 250)
        d.line([px, py, px + rng.randint(0, 4), py + rng.randint(3, 20)], fill=_hex('#7a5a40', rng.uniform(0.7, 1.1)), width=2)
    x, y, w, h = at('tiles')
    for j in range(16):
        for i in range(-(j % 2), 8):
            px = x + i * 32 + (j % 2) * 16
            d.rectangle([max(px, x), y + j * 16, min(px + 30, x + w - 1), y + j * 16 + 14],
                        fill=_hex('#e9e7de', rng.uniform(0.86, 1.02)))
    for name, c in (('planks', '#b48a5c'), ('hoarding', '#3f7f8c')):
        x, y, w, h = at(name)
        step = 32 if name == 'planks' else 128
        for k in range(0, w, step):
            d.rectangle([x + k, y, x + k + step - 2, y + h], fill=_hex(c, rng.uniform(0.85, 1.05)))
            d.rectangle([x + k + step - 3, y, x + k + step, y + h], fill=_hex(c, 0.5))
        if name == 'hoarding':
            d.rectangle([x, y + 170, x + w, y + 206], fill=(240, 196, 60))
            d.text((x + 256, y + 92), 'KEYSTONE & VALE', font=font('LiberationSans-Bold', 44), fill=(244, 240, 228), anchor='mm')
            d.text((x + 256, y + 188), 'BUILDING UPWARD  /  SITE 9', font=font('LiberationSans-Bold', 24), fill=(40, 44, 46),
                   anchor='mm')
    x, y, w, h = at('crates')
    for j in range(2):
        for i in range(2):
            px, py = x + i * 128, y + j * 128
            d.rectangle([px + 2, py + 2, px + 126, py + 126], fill=_hex('#b98f5e', rng.uniform(0.85, 1.05)), outline=(82, 58, 36),
                        width=5)
            d.line([px + 8, py + 64, px + 120, py + 64], fill=(110, 80, 50), width=4)
            d.rectangle([px + 48, py + 4, px + 78, py + 122], fill=_hex('#cfae7c'))
    a = _array(img)
    return a * (0.88 + 0.2 * cloud(1024, 12, 5, 61))[..., None]


# text, font, letters, board, what the shop sells. Rows of two in the sign atlas.
SIGNS = [
    ('KESTREL COFFEE', 'LiberationSans-Bold', '#f4e9d2', '#2f4a44', 'cafe'),
    ('Tide & Twine', 'LiberationSerif-BoldItalic', '#2f3a48', '#efe4cf', 'clothes'),
    ('MARROW BOOKS', 'LiberationSerif-Bold', '#f0d9a4', '#5a2f2a', 'books'),
    ('PALOMA TACOS', 'DejaVuSans-Bold', '#fff2d8', '#d9562f', 'diner'),
    ('Lantern Noodles', 'Caladea-Bold', '#ffd98a', '#8e2a24', 'diner'),
    ('SALTLINE RECORDS', 'LiberationMono-Bold', '#1d2326', '#f0c14a', 'records'),
    ('Juniper Floral', 'LiberationSerif-Italic', '#fdf6e8', '#5f7f5a', 'flowers'),
    ('FIFTH ST. BARBERS', 'Carlito-Bold', '#c23b2e', '#f4efe2', 'salon'),
    ('VOLT & WIRE', 'JetBrainsMono-ExtraBold', '#8ff0e0', '#20303c', 'electronics'),
    ('ARDENT GYM', 'LiberationSans-BoldItalic', '#ffffff', '#c4442c', 'gym'),
    ('GOLDEN HOUR PAWN', 'DejaVuSerif-Bold', '#2a2320', '#e6b84c', 'electronics'),
    ('Quill, Marsh & Lowe  Law', 'Caladea-Regular', '#e9dcc0', '#33404a', 'office'),
    ('SUNDIAL PHARMACY', 'LiberationSans-Bold', '#ffffff', '#3f8c78', 'grocery'),
    ('Pocket Bakery', 'Caladea-BoldItalic', '#6b3d24', '#f6dfc0', 'cafe'),
    ('CORNER MART', 'DejaVuSans-Bold', '#f8e14c', '#2d5f9a', 'grocery'),
    ('CINDER GRILL', 'LiberationSans-Bold', '#f08a3c', '#262322', 'bar'),
    ("Otto's Shoes", 'LiberationSerif-BoldItalic', '#f3ead6', '#7a4c86', 'clothes'),
    ('NORTHGATE REALTY', 'Carlito-Bold', '#1f3a5f', '#e8ecec', 'office'),
    ('gallery nine', 'JetBrainsMono-Light', '#1c1c1c', '#f7f5ef', 'gallery'),
    ('LUMA OPTICS', 'Carlito-Bold', '#ffffff', '#4a90a8', 'gallery'),
    ('PEARL DIVERS  8:30  LATE SHOW', 'LiberationSans-Bold', '#241c1a', '#f8f2de', 'marquee'),
    ('LINDEN GALLERIA', 'Carlito-Bold', '#fff4dc', '#b0713c', 'mall'),
    ('NIGHTJAR', 'LiberationSans-BoldItalic', '#ff8fb0', '#1f1826', 'bar'),
    ('MERIDIAN TOWER', 'Carlito-Bold', '#ecd394', '#2a3238', 'tower'),
]
BLADES = ['HOTEL ALDER', 'VESPER', 'HALCYON', 'PARKING', 'CAFE', 'BOOKS', 'BAR', 'LOFTS']


def signs():
    img = Image.new('RGB', (1024, 1024), (40, 40, 40))
    d = ImageDraw.Draw(img)
    for i, (text, name, ink, board, _) in enumerate(SIGNS):
        x, y = i % 2 * 512, i // 2 * 64
        d.rectangle([x, y, x + 511, y + 63], fill=_hex(board))
        d.rectangle([x + 4, y + 4, x + 507, y + 59], outline=_hex(ink, 0.8), width=2)
        size = 46
        while font(name, size).getlength(text) > 470:
            size -= 2
        d.text((x + 256, y + 32), text, font=font(name, size), fill=_hex(ink), anchor='mm')
    inks = [('#f6e3b0', '#7d2f2a'), ('#fff0c8', '#24505c'), ('#ffffff', '#c05a3c'), ('#ffffff', '#2f62a8'),
            ('#fff2d6', '#3f6b58'), ('#2f2a26', '#e8c169'), ('#ff9fb4', '#2a2030'), ('#f0ead8', '#2f3436')]
    for i, text in enumerate(BLADES):
        x, y = i * 64, 768
        ink, board = inks[i]
        d.rectangle([x, y, x + 63, 1023], fill=_hex(board))
        d.rectangle([x + 4, y + 4, x + 59, 1019], outline=_hex(ink), width=2)
        letters = text.replace(' ', '')
        step = 236 / len(letters)
        for k, ch in enumerate(letters):
            d.text((x + 32, y + 12 + step * (k + 0.5)), ch, font=font('LiberationSans-Bold', int(min(44, step * 1.12))),
                   fill=_hex(ink), anchor='mm')
    # two painted wall advertisements
    for i in range(2):
        x, y = 512 + 256 * i, 768
        for k in range(256):
            t = k / 255
            a, b = (('#f3a24c', '#c9423a'), ('#2f7f94', '#f0d79a'))[i]
            d.line([x, y + k, x + 255, y + k], fill=tuple(int(p * (1 - t) + q * t) for p, q in zip(_hex(a), _hex(b))))
        if i == 0:
            d.ellipse([x + 70, y + 60, x + 186, y + 176], fill=(255, 226, 150))
            d.polygon([(x, y + 200), (x + 90, y + 130), (x + 160, y + 190), (x + 256, y + 120), (x + 256, y + 256),
                       (x, y + 256)], fill=(92, 40, 58))
            d.text((x + 128, y + 226), 'GOLDEN COLA', font=font('LiberationSans-BoldItalic', 32), fill=(255, 240, 206), anchor='mm')
            d.text((x + 128, y + 30), 'taste the west', font=font('Caladea-BoldItalic', 28), fill=(110, 34, 30), anchor='mm')
        else:
            for k in range(4):
                d.arc([x + 8 + k * 60, y + 120, x + 64 + k * 60, y + 190], 180, 360, fill=(244, 240, 224), width=9)
            d.text((x + 128, y + 66), 'MARISOL', font=font('LiberationSans-Bold', 44), fill=(250, 244, 226), anchor='mm')
            d.text((x + 128, y + 222), 'radio 88.6', font=font('LiberationMono-Bold', 32), fill=(36, 70, 84), anchor='mm')
    a = _array(img)
    return a * (0.93 + 0.1 * cloud(1024, 9, 5, 65))[..., None]


# Cut-outs. The first four run the whole width, so they can repeat sideways.
CUTS = {'rail': (0, 0, 1024, 96), 'lattice': (0, 96, 1024, 96), 'chain': (0, 192, 1024, 128), 'net': (0, 320, 1024, 64),
        'stair': (0, 384, 256, 256), 'ivy': (256, 384, 256, 256), 'tag0': (512, 384, 512, 256), 'tag1': (0, 640, 512, 256),
        'tag2': (512, 640, 512, 256), 'tag3': (0, 896, 512, 128), 'grate': (512, 896, 256, 128)}


def cutouts():
    img = Image.new('RGBA', (1024, 1024), (70, 72, 74, 0))
    d = ImageDraw.Draw(img)
    iron = (66, 68, 70, 255)
    for x in range(0, 1024, 32):
        d.rectangle([x, 0, x + 7, 95], fill=iron)
    d.rectangle([0, 0, 1023, 11], fill=iron)
    d.rectangle([0, 84, 1023, 95], fill=iron)
    white = (255, 255, 255, 255)
    for x in range(0, 1024, 128):
        d.line([x, 188, x + 64, 100], fill=white, width=11)
        d.line([x + 64, 100, x + 128, 188], fill=white, width=11)
    d.rectangle([0, 96, 1023, 110], fill=white)
    d.rectangle([0, 177, 1023, 191], fill=white)
    for x in range(-128, 1024, 16):
        d.line([x, 192, x + 128, 319], fill=(168, 172, 170, 255), width=3)
        d.line([x + 128, 192, x, 319], fill=(168, 172, 170, 255), width=3)
    d.rectangle([0, 192, 1023, 198], fill=(150, 154, 152, 255))
    for x in range(0, 1024, 128):
        d.rectangle([x, 192, x + 9, 319], fill=(140, 144, 142, 255))
    d.rectangle([0, 320, 1023, 383], fill=(92, 150, 120, 255))
    for k in range(9):                                              # stair flight, bottom left to top right
        x, y = k * 28, 384 + 236 - k * 28
        d.rectangle([x, y, x + 34, y + 9], fill=iron)
    for off in (0, -60):
        d.line([0, 384 + 250 + off, 256, 384 + off], fill=iron, width=9)
    rng = random.Random(12)
    for k in range(900):                                            # ivy, thinner towards the bottom
        x, y = rng.uniform(262, 506), 384 + 250 * rng.random() ** 1.6
        e = rng.uniform(4, 9)
        d.ellipse([x - e, y - e, x + e, y + e], fill=(*_hex(rng.choice(['#5d7a3a', '#46642e', '#7b9a4c', '#38522a'])), 255))
    for name, text, c, edge in (('tag0', 'SOLACE', '#f2a03c', '#7a2f6a'), ('tag1', 'KRUX', '#58c4c0', '#1f3550'),
                                ('tag2', 'MOTH', '#e65a7a', '#f6ead0'), ('tag3', 'no maps', '#2c2c34', None)):
        x, y, w, h = CUTS[name]
        t = Image.new('RGBA', (w, h), (0, 0, 0, 0))
        dt = ImageDraw.Draw(t)
        f = font('DejaVuSans-Bold' if edge else 'Caladea-BoldItalic', int(h * (0.62 if len(text) < 5 else 0.44)) if edge else 84)
        px = (w - f.getlength(text) * (0.86 if edge else 1)) / 2
        for k, ch in enumerate(text):
            r = rng.uniform(-0.07, 0.07) * h
            if edge:
                dt.text((px, h * 0.12 + r), ch, font=f, fill=(*_hex(c), 255), stroke_width=12, stroke_fill=(*_hex(edge), 255))
                dt.text((px - 3, h * 0.12 + r - 4), ch, font=f, fill=(*_hex(c, 1.12), 255))
                px += f.getlength(ch) * 0.86
            else:
                dt.text((px, h * 0.02 + r), ch, font=f, fill=(*_hex(c), 255))
                px += f.getlength(ch)
        img.paste(t, (x, y))
    for k in range(0, 256, 16):
        d.rectangle([512 + k, 896, 512 + k + 8, 1023], fill=iron)
    for k in range(0, 128, 32):
        d.rectangle([512, 896 + k, 767, 896 + k + 5], fill=iron)
    return _array(img)


STUCCO = material('dt_stucco', 7.0, stucco)
BRICK = material('dt_brick', 4.2, brick)
CONCRETE = material('dt_concrete', 7.2, concrete)
STONE = material('dt_stone', 4.8, stone)
ROOF = material('dt_roof', 9.0, roof)
CURTAIN = material('dt_curtain', (24.0, 32.0), curtain)
RIBBON = material('dt_ribbon', (18.0, 28.0), ribbon)
WINDOW = material('dt_windows', 1, windows)
SHOP = material('dt_shops', 1, shops)
DOOR = material('dt_doors', 1, doors)
SIGN = material('dt_signs', 1, signs)
CUT = material('dt_cutouts', 1, cutouts, alpha='MASK')
GLASS, PANE = 'plain_glass', (0.55, 0.70, 0.76, 0.16)        # clear shop windows and their tint


def cell(x, y, w, h, n=1024, inset=2.0):
    """Pixel box in an atlas -> (u0, v0, u1, v1) with v up."""
    return (x + inset) / n, 1 - (y + h - inset) / n, (x + w - inset) / n, 1 - (y + inset) / n


def window_uv(style, column):
    return cell(column * 128, WINDOWS[style] * 128, 128, 128, inset=1)


def shop_uv(kind):
    i = SHOPS.index(kind)
    return cell(i % 4 * 256, i // 4 * 256, 256, 256)


def sign_uv(i):
    return cell(i % 2 * 512, i // 2 * 64, 512, 64, inset=1)


def blade_uv(text):
    return cell(BLADES.index(text) * 64, 768, 64, 256, inset=1)


def cut_uv(name, length=None, scale=1.0):
    """length: for the ones that repeat sideways, metres to cover."""
    x, y, w, h = CUTS[name]
    u0, v0, u1, v1 = cell(x, y, w, h, inset=1)
    return (0, v0, length / scale, v1) if length else (u0, v0, u1, v1)


# --- Ground ----------------------------------------------------------------------

GX0, GY0, STEP = -350, -260, 2.0
PAVE = 0.15                     # pavements and blocks stand this much above plan.height


@functools.lru_cache(None)
def _grid():
    x, y = np.arange(GX0, 526, STEP), np.arange(GY0, 340, STEP)
    gx, gy = np.meshgrid(x, y)
    return plan.height(gx, gy) + PAVE


def ground(x, y):
    """Top of the pavement at one spot, from a 2 m grid (plan.height is slow)."""
    g = _grid()
    u, v = (x - GX0) / STEP, (y - GY0) / STEP
    i, j = min(max(int(u), 0), g.shape[1] - 2), min(max(int(v), 0), g.shape[0] - 2)
    u, v = u - i, v - j
    return float((g[j, i] * (1 - u) + g[j, i + 1] * u) * (1 - v) + (g[j + 1, i] * (1 - u) + g[j + 1, i + 1] * u) * v)


# --- One side of a building ---------------------------------------------------------

class Face:
    """An upright side from a to b, seen with a on the left. Its axes: s metres
    along, z up (absolute), o metres out of the wall (negative: a recess)."""

    def __init__(self, mesh, a, b):
        self.m, self.a, self.b = mesh, np.asarray(a, float), np.asarray(b, float)
        self.length = float(np.linalg.norm(self.b - self.a))
        self.d = (self.b - self.a) / self.length
        self.n = np.array([self.d[1], -self.d[0]])
        self.turn = math.degrees(math.atan2(self.d[1], self.d[0]))
        self.run = float(self.a @ self.d)           # texture phase, so neighbouring runs join

    def xy(self, s, o=0.0):
        return self.a + self.d * s + self.n * o

    def at(self, s, z, o=0.0):
        return (*self.xy(s, o), z)

    def ground(self, s, o=0.0):
        return ground(*self.xy(s, o))

    def moved(self, o):
        """The same side pushed out (or in, negative)."""
        return Face(self.m, self.xy(0, o), self.xy(self.length, o))

    def rect(self, mat, s0, s1, z0, z1, o=0.0, uv=None, colour='#ffffff', grade=None):
        if s1 - s0 < 0.01 or z1 - z0 < 0.01:
            return
        if uv is None:
            sx, sy = self.size(mat)
            uv = ((self.run + s0) / sx, z0 / sy, (self.run + s1) / sx, z1 / sy)
        self.m.quad(mat, self.at(s0, z0, o), self.at(s1, z0, o), self.at(s1, z1, o), self.at(s0, z1, o), uv, colour, NOCOL, grade)

    @staticmethod
    def size(mat):
        from kit import MATERIALS
        return MATERIALS[mat].size

    def box(self, mat, s0, s1, z0, z1, o0, o1, colour='#ffffff', faces='fudlr', uv=None, grade=None):
        """A block from depth o0 to o1. faces: front, up, down, left, right."""
        q, role = self.m.quad, NOCOL
        if 'f' in faces:
            self.rect(mat, s0, s1, z0, z1, o1, uv, colour, grade)
        if 'u' in faces:
            q(mat, self.at(s0, z1, o1), self.at(s1, z1, o1), self.at(s1, z1, o0), self.at(s0, z1, o0), None, colour, role)
        if 'd' in faces:
            q(mat, self.at(s0, z0, o0), self.at(s1, z0, o0), self.at(s1, z0, o1), self.at(s0, z0, o1), None, colour, role, (.6, .6))
        if 'l' in faces:
            q(mat, self.at(s0, z0, o0), self.at(s0, z0, o1), self.at(s0, z1, o1), self.at(s0, z1, o0), None, colour, role, grade)
        if 'r' in faces:
            q(mat, self.at(s1, z0, o1), self.at(s1, z0, o0), self.at(s1, z1, o0), self.at(s1, z1, o1), None, colour, role, grade)

    def both(self, mat, s0, s1, z0, z1, o, uv, colour='#ffffff'):
        """A thin sheet seen from either side."""
        self.rect(mat, s0, s1, z0, z1, o, uv, colour)
        u0, v0, u1, v1 = uv
        self.m.quad(mat, self.at(s1, z0, o), self.at(s0, z0, o), self.at(s0, z1, o), self.at(s1, z1, o), (u1, v0, u0, v1), colour, NOCOL)

    def across(self, mat, s, o0, o1, z0, z1, uv, colour='#ffffff'):
        """A thin sheet standing out of the wall, seen from either side."""
        q = self.m.quad
        u0, v0, u1, v1 = uv
        q(mat, self.at(s, z0, o0), self.at(s, z0, o1), self.at(s, z1, o1), self.at(s, z1, o0), (u1, v0, u0, v1) if mat == SIGN else uv,
          colour, NOCOL)
        q(mat, self.at(s, z0, o1), self.at(s, z0, o0), self.at(s, z1, o0), self.at(s, z1, o1), uv, colour, NOCOL)

    def panel(self, mat, shape, o=0.0, colour='#ffffff', back=False):
        """A shapely shape drawn in (s, z) on the wall: arches and gables."""
        sx, sy = self.size(mat)
        flat = Mesh().poly(mat, shape)
        for chunks in flat.parts.values():
            for p, _, _ in chunks:
                if back:
                    p = p.reshape(-1, 3, 3)[:, ::-1].reshape(-1, 3)
                w = np.column_stack([self.a + p[:, :1] * self.d + self.n * o, p[:, 1]])
                self.m.tris(mat, w, np.column_stack([(self.run + p[:, 0]) / sx, -p[:, 1] / sy]), colour, NOCOL)


# --- Facades -------------------------------------------------------------------------

def style(base, **changes):
    """Everything that makes a facade. bay and storey in metres; pier: share of
    the bay that is wall; sill/head: wall below and above the glass; recess: how
    deep the glass lies; lead 'v'/'h': do piers or floor bands stand in front."""
    plain = dict(wall=STUCCO, colour='#ffffff', trim='#ffffff', base=STUCCO, base_colour='#cfc3ae', bay=3.4, storey=3.4, first=4.6,
                 pier=0.42, sill=0.9, head=0.45, recess=0.30, lead='v', step=0.07, win='casement', panes=1, fin=0.0, end=0.9,
                 cornice='plain', bands=0, sills=0, balcony=None, spandrel=None, awning=0.5, roof='#a8a49c', shop_bay=5.0,
                 rear=None, crest=None, lintel=False)
    S = {**plain, **STYLES[base], **changes}
    if S['wall'] == BRICK:                                              # the engine reddens brick: calm it
        S['colour'] = blend(S['colour'], '#c2a78f', 0.42)
        if S['base'] == BRICK:
            S['base_colour'] = blend(S['base_colour'], '#8f7c6c', 0.42)
    if S['wall'] == STONE:                                              # and yellows limestone
        S['colour'], S['base_colour'] = blend(S['colour'], '#dcdad8', 0.55), blend(S['base_colour'], '#bdbab6', 0.5)
    S['trim'] = blend(S['trim'], '#e2d3b8', 0.35)
    return S


def blend(a, b, t):
    """A hex colour between two others."""
    return '#%02x%02x%02x' % tuple(round(p * (1 - t) + q * t) for p, q in zip(_hex(a), _hex(b)))


ROOFS = ['#a8a49c', '#d6d2c8', '#7f7c78', '#b9a48c', '#8f8a80', '#c4bdb0', '#a07860']

STYLES = {
    # rendered walls, tall piers, stepped tops: the 1930s
    'deco': dict(pier=0.36, sill=0.75, head=0.35, recess=0.38, win='deco', fin=0.16, cornice='deco', spandrel=0.86, crest='steps',
                 step=0.14, bay=3.1),
    # brick warehouses turned into offices and flats
    'loft': dict(wall=BRICK, colour='#c07a5c', base=BRICK, base_colour='#8d5542', bay=4.2, storey=3.9, pier=0.24, sill=0.8, head=0.5,
                 recess=0.42, win='steel', cornice='corbel', trim='#d9cbb2', sills=4, step=0.12),
    # brick with separate sash windows
    'walkup': dict(wall=BRICK, colour='#b5654c', bay=2.9, pier=0.56, sill=0.9, head=0.6, recess=0.24, win='sash', cornice='classic',
                   trim='#d9ccb4', sills=6, end=1.1, lintel=True),
    # limestone from before the war, with a heavy cornice
    'stone': dict(wall=STONE, colour='#e8dcc4', base=STONE, base_colour='#cdbfa6', bay=3.3, pier=0.52, sill=0.7, head=0.5, recess=0.34, win='sash', cornice='classic',
                  trim='#f2e8d4', bands=3, sills=3, lintel=True, first=5.0, storey=3.6, step=0.06),
    # deep concrete grid
    'grid': dict(wall=CONCRETE, colour='#e9e4da', base=CONCRETE, base_colour='#c9c4ba', bay=3.6, storey=3.6, pier=0.2, sill=0.35,
                 head=0.35, recess=0.95, win='office', panes=2, cornice='thin', lead='h', step=0.0, end=0.5),
    # ribbon windows between floor bands
    'ribbon': dict(wall=CONCRETE, colour='#cdbfa8', bay=2.6, storey=3.6, pier=0.10, sill=1.25, head=0.3, recess=0.5, win='blinds',
                   lead='h', step=0.36, cornice='plain', end=0.6),
    # flats with balconies
    'flats': dict(bay=3.8, storey=3.1, pier=0.44, sill=0.25, head=0.45, win='french', recess=0.28, cornice='eave', balcony='pairs',
                  step=0.0, lead='h'),
    # plain rendered shops with rooms above
    'shop': dict(bay=3.2, storey=3.3, pier=0.54, sill=0.85, head=0.5, win='casement', cornice='coping', sills=3, step=0.05, first=4.3),
    # dark metal and large glass, this decade
    'modern': dict(wall=STUCCO, colour='#5a6266', base=CONCRETE, base_colour='#7d8284', bay=4.6, storey=3.8, pier=0.12, sill=0.3,
                   head=0.4, recess=0.4, win='office', panes=3, cornice='thin', fin=0.28, step=0.1, end=0.4, spandrel=0.8, first=5.2),
}


# What may stand on top of each style; None: only the cornice and roof clutter.
TOPS = {'shop': ('gable', 'tiles', 'billboard', 'garden', 'tiles'), 'flats': ('tiles', 'penthouse', 'garden'), 'grid': ('penthouse', 'garden', None),
        'modern': ('penthouse', 'garden'), 'ribbon': ('penthouse', None), 'walkup': ('billboard', 'garden', None, 'tiles'),
        'loft': (None, 'billboard', 'garden')}


def bays(length, width, end):
    """Middle lines of equal bays between two end piers -> (list of (s0, s1))."""
    end = min(end, length * 0.16)
    n = max(1, round((length - 2 * end) / width))
    w = (length - 2 * end) / n
    return [(end + i * w, end + (i + 1) * w) for i in range(n)]


def tone(colour, k):
    return np.clip(rgb(colour) * k, 0, 1)


def upper(F, S, z0, count, rng, front=True, z_from=None):
    """`count` storeys above z0. Storeys below z_from hide behind a neighbour."""
    h, wall, colour = S['storey'], S['wall'], S['colour']
    skip = 0 if z_from is None else min(count, max(0, int((z_from - z0) / h)))
    zb, zt = z0 + skip * h, z0 + count * h
    if zt - zb < 0.1:
        return
    L, r = F.length, S['recess']
    grid = bays(L, S['bay'] if front else S['bay'] * 1.35, S['end'] if front else S['end'] * 1.4)
    share = S['pier'] if front else max(S['pier'], 0.5)
    vertical = S['lead'] == 'v'
    o_pier, o_band = (0.0, -S['step']) if vertical else (-S['step'], 0.0)
    band_colour = colour if S['spandrel'] is None else tone(colour, S['spandrel'])
    half = (grid[0][1] - grid[0][0]) * share / 2
    # piers, full height; the ones between bays may stand out as fins
    edges = [0.0] + [g[1] for g in grid[:-1]] + [L]
    for i, s in enumerate(edges):
        if i == 0:
            s0, s1, faces, o = 0.0, grid[0][0] + half, 'fr', o_pier
        elif i == len(edges) - 1:
            s0, s1, faces, o = grid[-1][1] - half, L, 'fl', o_pier
        else:
            s0, s1, faces, o = s - half, s + half, 'flr', o_pier + (S['fin'] if front else 0)
        F.box(wall, s0, s1, zb, zt + (0.7 if o > 0.01 else 0), -r, o, colour, faces + ('u' if o > 0.01 else ''))
    # floor bands with a sill on top and a dark head below
    for k in range(skip, count + 1):
        lo = zb if k == skip else z0 + k * h - S['head']
        hi = zt if k == count else z0 + k * h + S['sill']
        F.box(wall, 0 if not vertical else grid[0][0], L if not vertical else grid[-1][1], lo, hi, -r, o_band, band_colour,
              'f' + ('u' if k < count else '') + ('d' if k > skip else ''))
        if front and S['bands'] and k % S['bands'] == 0 and 0 < k < count:
            F.box(STUCCO, 0, L, z0 + k * h - 0.16, z0 + k * h + 0.16, 0, 0.16, S['trim'], 'fud')
    # glass, sills and balconies
    for k in range(skip, count):
        lo, hi = z0 + k * h + S['sill'], z0 + (k + 1) * h - S['head']
        for i, (s0, s1) in enumerate(grid):
            a, b = s0 + half, s1 - half
            n = S['panes'] if front else 1
            for j in range(n):
                p, q = a + (b - a) * j / n, a + (b - a) * (j + 1) / n
                if S['win'] == 'deck':                                  # open parking floor
                    F.rect('plain', p, q, lo, hi, -r, None, '#5a554e', (0.75, 0.3))
                    continue
                F.rect(WINDOW, p, q, lo, hi, -r, window_uv(S['win'], rng.choice((0, 1, 2, 4, 5, 7, 0, 2, 4, 3, 6))),
                       tone('#ffffff', rng.uniform(0.82, 1.0)))
            if S['sills'] > k and front:
                F.box(STUCCO, a - 0.10, b + 0.10, lo - 0.12, lo, o_band, 0.10, S['trim'], 'fudlr' if k < 1 else 'fud' if k < 2 else 'fd')
                if S['lintel']:
                    F.box(STUCCO, a - 0.12, b + 0.12, hi, hi + 0.24, o_band, 0.05, S['trim'], 'fd' if k < 3 else 'f')
            if front and L > 5 and k < 6 and not S['balcony'] and S['panes'] == 1 and rng.random() < 0.06:
                s = (a + b) / 2                                         # an air conditioner or a flower box
                if rng.random() < 0.5:
                    F.box('plain', s - 0.36, s + 0.36, lo, lo + 0.45, -r, 0.32, '#c9ccc6', 'udlr')
                    F.rect(DOOR, s - 0.36, s + 0.36, lo, lo + 0.45, 0.32, cell(*DOORS['louvre']))
                else:
                    F.box('plain', a, b, lo - 0.05, lo + 0.16, 0.02, 0.32, '#8a5238', 'fudlr')
                    F.box('plain', a + 0.05, b - 0.05, lo + 0.16, lo + 0.42, 0.05, 0.34, rng.choice(('#c85a6a', '#6f8c44', '#e0a83a')), 'fulr', grade=(0.6, 1.1))
            if front and S['balcony'] and L > 5:
                there = {'pairs': i % 3 != 2, 'all': True, 'checker': (i + k) % 2 == 0, 'middle': 0 < i < len(grid) - 1}[S['balcony']]
                if there:
                    balcony(F, a - 0.35, b + 0.35, z0 + k * h + 0.12, S, rng)
    if S['panes'] > 1 and front:
        for s0, s1 in grid:
            a, b = s0 + half, s1 - half
            for j in range(1, S['panes']):
                p = a + (b - a) * j / S['panes']
                F.box('plain', p - 0.05, p + 0.05, zb, zt, -r, -r + 0.14, '#3a4042', 'flr')


def balcony(F, s0, s1, z, S, rng, deep=1.15):
    F.box(S['wall'], s0, s1, z - 0.16, z, 0, deep, S['trim'], 'fud')
    w = s1 - s0
    F.both(CUT, s0, s1, z, z + 1.0, deep - 0.04, cut_uv('rail', w, 5.0))
    for s in (s0 + 0.03, s1 - 0.03) if z - F.ground(0) < 24 else ():     # nobody sees them higher up
        F.across(CUT, s, 0, deep - 0.04, z, z + 1.0, cut_uv('rail', deep, 5.0))
    if rng.random() < 0.25:
        F.box('plain', s0 + 0.2, s0 + 0.75, z, z + 0.42, 0.4, 0.85, '#a5573c', 'fulr')
        F.both(CUT, s0 + 0.05, s0 + 1.0, z + 0.3, z + 1.3, 0.62, cut_uv('ivy'))


AWNINGS = [('#b5442f', '#f2e6cc'), ('#2f6f68', '#eee6d2'), ('#d9a13a', '#d9a13a'), ('#33475c', '#e8e2d4'), ('#7a2f38', '#7a2f38'),
           ('#4d7a4a', '#f0ead8'), ('#e8dcc0', '#c9764a'), ('#2c2f33', '#2c2f33')]


def awning(F, s0, s1, z, colours, out=1.5, drop=0.75):
    """Striped cloth on the shop's front, its underside shaded."""
    n = max(3, round((s1 - s0) / 0.95))
    n += 1 - n % 2
    q = F.m.quad
    for i in range(n):
        a, b = s0 + (s1 - s0) * i / n, s0 + (s1 - s0) * (i + 1) / n
        c = colours[i % 2]
        q('plain', F.at(a, z - drop, out), F.at(b, z - drop, out), F.at(b, z, 0.06), F.at(a, z, 0.06), None, c, NOCOL)
        F.rect('plain', a, b, z - drop - 0.24, z - drop, out, None, tone(c, 0.86))
    q('plain', F.at(s0, z, 0.02), F.at(s1, z, 0.02), F.at(s1, z - drop - 0.05, out), F.at(s0, z - drop - 0.05, out), None,
      tone(colours[0], 0.42), NOCOL)
    for s, flip in ((s0, 0), (s1, 1)):
        tri = [F.at(s, z, 0.06), F.at(s, z - drop, 0.06), F.at(s, z - drop, out)]
        for t in (tri, tri[::-1]):
            F.m.tris('plain', t, np.zeros((3, 2)), tone(colours[0], 0.8), NOCOL)


def door(F, s0, s1, z, kind, o, height=2.35):
    """Door leaves about a metre wide filling s0..s1."""
    n = max(1, round((s1 - s0) / 1.05))
    u0, v0, u1, v1 = cell(*DOORS[kind])
    for i in range(n):
        a, b = s0 + (s1 - s0) * i / n, s0 + (s1 - s0) * (i + 1) / n
        F.rect(DOOR, a, b, z, z + height, o, (u1, v0, u0, v1) if i % 2 else (u0, v0, u1, v1))


# kind -> (floor, side walls) of the little rooms behind the shop windows
ROOMS = {'clothes': ('#c8ab86', '#e9dac4'), 'books': ('#a5714c', '#9c5a42'), 'cafe': ('#b98a62', '#dca877'), 'electronics': ('#aeb4b4', '#7898a8'),
         'grocery': ('#d9d2c2', '#efe6d2'), 'bar': ('#8a5c44', '#94503e'), 'salon': ('#e2d8c8', '#ecc2ae'), 'lobby': ('#dccbb0', '#d9b98c'),
         'gallery': ('#c9b190', '#f2ede2'), 'flowers': ('#c0a88c', '#b4cbaa'), 'diner': ('#d8c4a4', '#74b0a8'), 'gym': ('#8f8f8c', '#d8d8d2'),
         'records': ('#a97c54', '#e4b05a'), 'office': ('#b5a48c', '#e6ddcb')}
GOODS = ['#d9583b', '#e8b23a', '#3f8f8a', '#f0e6d0', '#5b7fb5', '#c66f8d', '#7a9b4e', '#a8542f']


def goods(F, a, b, z, deep, kind, rng):
    """A few real things on the floor of a shop, between the glass and `deep`."""
    w, near, far = b - a, -0.75, -min(deep - 0.25, 1.9)

    def put(s, wide, low, high, o, thick, colour, faces='fulr', mat='plain', uv=None):
        F.box(mat, s - wide / 2, s + wide / 2, z + low, z + high, o - thick, o, colour, faces, uv, (0.80, 1.0))
    if kind == 'clothes':
        for k in range(max(1, int(w / 1.3))):
            s, c = a + (k + 0.5) * w / max(1, int(w / 1.3)), rng.choice(GOODS)
            put(s, 0.20, 0.62, 1.05, near - 0.1, 0.16, '#3a3f48', 'flr')
            put(s, 0.44, 1.02, 1.64, near - 0.06, 0.24, c)
            put(s, 0.17, 1.68, 1.94, near - 0.1, 0.18, '#ecdcc4')
            put(s, 0.6, 0.0, 0.62, near + 0.05, 0.55, '#f2ead8', 'fu')
    elif kind in ('cafe', 'diner', 'bar'):
        for k in range(max(1, int(w / 1.9))):
            s = a + (k + 0.5) * w / max(1, int(w / 1.9))
            put(s, 0.75, 0.72, 0.78, near, 0.7, '#f0e2c6', 'fu')
            put(s, 0.10, 0.0, 0.72, near - 0.3, 0.1, '#4a4038', 'flr')
            c = rng.choice(('#c8502f', '#3f7f78', '#8a5f3a'))
            for side in (-0.62, 0.62):
                put(s + side, 0.42, 0.0, 0.46, near - 0.1, 0.42, c, 'fulr')
            put(s, 0.34, 2.35, 2.56, near - 0.2, 0.34, '#ffeab4', 'fd')
    elif kind in ('grocery', 'flowers'):
        n = max(2, int(w / 0.8))
        for k in range(n):
            s, c = a + (k + 0.5) * w / n, rng.choice(GOODS[:2] + GOODS[5:])
            put(s, w / n - 0.08, 0.0, 0.66, near, 0.5, '#b08a5e', 'f', DOOR, cell(512, 768, 128, 128))
            put(s, w / n - 0.14, 0.62, 0.80 + 0.12 * (k % 2), near - 0.04, 0.42, c if k % 3 else '#6d9a4a', 'fu')
    elif kind in ('books', 'records', 'electronics'):
        put((a + b) / 2, w - 0.5, 0.62, 0.72, near, 0.7, '#9a6e48', 'fu')
        for k in range(int(w / 0.5)):
            put(a + 0.45 + k * 0.5, rng.uniform(0.2, 0.36), 0.72, 0.72 + rng.uniform(0.16, 0.42), near - 0.1, 0.22, rng.choice(GOODS), 'fulr')
    elif kind == 'gallery':
        put((a + b) / 2, 0.5, 0.0, 1.05, near - 0.2, 0.5, '#fbf7ee')
        put((a + b) / 2, 0.30, 1.05, 1.62, near - 0.3, 0.30, rng.choice(GOODS))
        put((a + b) / 2, 0.16, 1.62, 1.95, near - 0.36, 0.16, rng.choice(GOODS))
    elif kind == 'salon':
        for side in (0.28, 0.72):
            put(a + w * side, 0.6, 0.42, 0.60, near - 0.2, 0.6, '#b2382f')
            put(a + w * side, 0.6, 0.60, 1.15, near - 0.7, 0.14, '#b2382f', 'fu')
            put(a + w * side, 0.14, 0.0, 0.42, near - 0.4, 0.14, '#c9ccca', 'flr')
    elif kind == 'gym':
        for side in (0.25, 0.75):
            put(a + w * side, 0.7, 0.0, 0.22, near, 1.3, '#3b3f44', 'fu')
            put(a + w * side, 0.7, 1.05, 1.2, near, 0.14, '#d9583b', 'fu')
            for e in (-0.32, 0.32):
                put(a + w * side + e, 0.06, 0.2, 1.1, near - 0.02, 0.08, '#3b3f44', 'f')
    elif kind in ('lobby', 'office'):
        s = a + w * rng.uniform(0.25, 0.75)
        put(s, 0.42, 0.0, 0.45, near, 0.42, '#f0e8d8')
        F.both(CUT, s - 0.55, s + 0.55, z + 0.4, z + 1.7, near - 0.2, cut_uv('ivy'))


def shopfront(F, s0, s1, top, kind, frame, riser, has_door, rng, deep=0.5, back=2.6):
    """One bay of shop: riser, framed glass, a lit room `back` metres deep and
    maybe a door set back. Returns the pocket (s0, s1, depth) of the door, open
    to walk into."""
    mid = (s0 + s1) / 2
    z = F.ground(mid)
    pocket = None
    parts = [(s0, s1)]
    q = F.m.quad
    lined = kind in ('empty', 'shutter')                                # nothing to see behind the glass
    back = max(back, 1.6) if has_door else back
    floor, side = ROOMS.get(kind, ('#8d877c', '#d8c8a8'))
    ceiling = min(top - 0.03, z + 3.7)
    if not lined:
        g = z + 0.03
        q(STONE, F.at(s0, g, -deep), F.at(s1, g, -deep), F.at(s1, g, -back), F.at(s0, g, -back), None, floor, NOCOL, (1.0, 0.8))
        q('plain', F.at(s0, ceiling, -back), F.at(s1, ceiling, -back), F.at(s1, ceiling, -deep), F.at(s0, ceiling, -deep), None, '#fff2d8', NOCOL)
        F.rect(SHOP, s0, s1, z, ceiling, -back, shop_uv(kind))
        for s, x, y in ((s0, -1.25, -back), (s1, -back, -1.25)) if back > 1.3 else ():
            q('plain', F.at(s, z, x), F.at(s, z, y), F.at(s, ceiling, y), F.at(s, ceiling, x), None, side, NOCOL)
        s = (s0 + s1) / 2                                               # a lamp under the ceiling
        F.box('plain', s - 0.9, s + 0.9, ceiling - 0.14, ceiling - 0.04, -1.2, -0.95, '#fffbe4', 'fd')
    if has_door:
        w = min(2.1, s1 - s0) if s1 - s0 > 3.4 or s1 - s0 < 2.4 else 1.05
        d0 = mid - w / 2
        pocket = (d0, d0 + w, 1.25)
        parts = [(s0, d0), (d0 + w, s1)]
        g = F.ground(mid) + 0.05
        q(STONE, F.at(d0, g, 0.02), F.at(d0 + w, g, 0.02), F.at(d0 + w, g, -1.25), F.at(d0, g, -1.25), None, '#8d877c', NOCOL, (0.9, 0.6))
        door(F, d0, d0 + w, z, 'oak' if frame != '#262c30' and rng.random() < 0.5 else 'glass', -1.25)
        F.box('plain', d0, d0 + w, z + 2.35, z + 2.47, -1.25, -1.15, frame, 'fud')
        if lined:
            F.rect(SHOP, d0, d0 + w, z + 2.47, top, -1.25, shop_uv(kind), '#c0c0c0')
        else:
            F.rect(GLASS, d0, d0 + w, z + 2.47, top, -1.25, None, PANE)
        for s, x, y in ((d0, -deep, -1.25), (d0 + w, -1.25, -deep)):    # glass returns beside the door
            if lined:
                q(SHOP, F.at(s, z, x), F.at(s, z, y), F.at(s, top, y), F.at(s, top, x), shop_uv(kind), '#b0b0b0', NOCOL)
            else:
                q(GLASS, F.at(s, z, x), F.at(s, z, y), F.at(s, top, y), F.at(s, top, x), None, PANE, NOCOL)
            F.box('plain', s - 0.05, s + 0.05, z, top, -1.25, -1.15, frame, 'fr' if s == d0 else 'fl')
        q('plain', F.at(d0, top, -1.25), F.at(d0 + w, top, -1.25), F.at(d0 + w, top, 0), F.at(d0, top, 0), None, '#8f8474', NOCOL)
    transom = min(top - 0.35, max(z + 2.75, top - 1.0))
    for a, b in parts:
        if b - a < 0.3:
            F.rect('plain', a, b, z - 0.3, top, -deep, None, frame)
            continue
        low = 0.0 if kind == 'lobby' else 0.55
        if lined:
            F.rect(SHOP, a, b, z + low, top, -deep, shop_uv(kind))
        else:
            F.rect(GLASS, a, b, z + low, top, -deep, None, PANE)
        if low:
            F.box(riser[0], a, b, z - 0.4, z + low, -deep, -deep + 0.14, riser[1], 'fu', grade=(0.62, 1.0))
        F.box('plain', a, b, transom - 0.06, transom + 0.06, -deep, -deep + 0.10, frame, 'fd')
        n = max(1, round((b - a) / 2.2))
        for i in range(n + 1):
            s = min(max(a + (b - a) * i / n, a + 0.05), b - 0.05)
            F.box('plain', s - 0.05, s + 0.05, z + low, top, -deep, -deep + 0.11, frame, 'fr' if i == 0 else 'fl' if i == n else 'flr')
        g = z + 0.03                                                    # the strip of floor in the recess
        q(STONE, F.at(a, g, 0.02), F.at(b, g, 0.02), F.at(b, g, -deep), F.at(a, g, -deep), None, '#8d877c', NOCOL, (0.95, 0.55))
        if not lined and b - a > 1.0 and rng.random() < 0.62:
            goods(F, a + 0.1, b - 0.1, z + 0.03, back, kind, rng)
    return pocket


class Deck:
    """Deals shop names so that the same one is never near itself."""

    def __init__(self):
        self.i = 0

    def next(self):
        order = [0, 2, 9, 3, 12, 1, 5, 11, 4, 14, 6, 8, 13, 17, 7, 15, 18, 10, 16, 19]
        i = order[self.i % len(order)]
        self.i += 1
        return i


DECK = Deck()
SHOP_LAMPS = []                                                          # (side, metres along it): the piers beside open shops
FRAMES = ['#262c30', '#f0eadc', '#2f5a50', '#6b4a30', '#8c2f28', '#2d4a66', '#b08a44']


def street_floor(F, S, zt, rng, uses=None, entrance=None, terrace=True):
    """The pavement level of a street side: shop units of one to three bays, each
    with its sign, frame and awning, and a front door for the floors above.
    Returns door pockets. entrance: 'lobby' for an all-glass office ground floor.
    terrace: tables and plants may stand on the pavement."""
    grid = bays(F.length, S['shop_bay'], S['end'])
    band = 1.05                                                          # the sign board's height
    top = zt - band
    base, colour = S['base'], S['base_colour']
    half = 0.28 if F.length > 4 else 0.12
    pockets = []
    edges = [0.0] + [g[1] for g in grid[:-1]] + [F.length]
    for i, s in enumerate(edges):
        first, last = i == 0, i == len(edges) - 1
        s0 = 0.0 if first else (grid[-1][1] - half if last else s - half)
        s1 = grid[0][0] + half if first else (F.length if last else s + half)
        z = F.ground(min(max(s, 0), F.length))
        F.box(base, s0, s1, z - 0.7, zt, -1.25, 0, colour, 'f' + ('' if first else 'l') + ('' if last else 'r'), grade=(0.70, 1.0))
        F.box(base, s0 - (0 if first else .06), s1 + (0 if last else .06), z - 0.7, z + 0.42, 0, 0.07, tone(colour, 0.8),
              'f' + ('' if first else 'l') + ('' if last else 'r'), grade=(0.6, 1))
    F.box(S['wall'], grid[0][0] + half, grid[-1][1] - half, top, zt, -1.25, -0.05, S['colour'], 'fd')
    F.box(STUCCO, 0, F.length, zt - 0.14, zt + 0.14, 0, 0.18, S['trim'], 'fud')
    i, unit = 0, 0
    house_door = len(grid) // 2 if len(grid) >= 4 and entrance is None else -1
    while i < len(grid):
        n = min(rng.choice((1, 2, 2, 3)), len(grid) - i)
        if i < house_door < i + n:
            n = house_door - i
        if entrance == 'lobby':
            n = len(grid)
        if i == house_door:                                              # way up to the flats and offices
            n = 1
            a, b = grid[i][0] + half, grid[i][1] - half
            mid = (a + b) / 2
            w = min(1.05, (b - a) / 2 - 0.2)
            z = F.ground(mid)
            for p, q in ((a, mid - w), (mid + w, b)):
                F.box(base, p, q, z - 0.5, top, -0.9, -0.12, colour, 'flr', grade=(0.7, 1))
            door(F, mid - w, mid + w, z, rng.choice(('oak', 'brass', 'panel', 'blue', 'green', 'red')), -0.9)
            F.rect(WINDOW, mid - w, mid + w, z + 2.35, top, -0.9, window_uv('deco', 3))
            F.box('plain', mid - w - 0.3, mid + w + 0.3, z + 2.75, z + 2.93, -0.12, 1.1, S['trim'], 'fudlr')
            pockets.append((mid - w, mid + w, 0.9))
            i += 1
            continue
        if entrance == 'lobby':
            kind, sign, frame, riser = 'lobby', None, '#2b3134', (STONE, '#8f8a80')
        else:
            sign = uses[unit] if uses and unit < len(uses) else DECK.next()
            kind = SIGNS[sign][4]
            frame = rng.choice(FRAMES)
            riser = rng.choice([(STONE, '#6d675e'), ('plain', frame), (BRICK, '#a5705a'), (STUCCO, '#e4dccb')])
            if rng.random() < 0.025:
                kind, sign = 'empty', None
        cloth = rng.choice(AWNINGS)
        eats = kind in ('cafe', 'diner', 'bar')
        cover = None if sign is None else rng.choices(('awning', 'canopy', None), (S['awning'] * (2 if eats else 1), 0.22, 0.6))[0]
        gate = i + n // 2
        for k in range(i, i + n):
            a, b = grid[k][0] + half, grid[k][1] - half
            # the rooms of two streets must not meet inside the corner
            back = min(2.6, 1.2 if k in (0, len(grid) - 1) else 2.6)
            pocket = shopfront(F, a, b, top, kind, frame, riser, k == gate, rng, back=back)
            if pocket:
                pockets.append(pocket)
            if sign is not None:
                SHOP_LAMPS.append((F, max(grid[k][0], 0.3)))
            if cover == 'awning':
                awning(F, a - 0.1, b + 0.1, top - 0.02, cloth)
            if terrace and eats and (k != gate or n == 1) and b - a > 2.6 and rng.random() < 0.8:
                pavement_table(F, (a + b) / 2 if k != gate else a + 0.6, rng)
            elif terrace and k == gate and rng.random() < 0.2:
                for s in (a + 0.3, b - 0.3):
                    door_plant(F, s, rng)
        if sign is not None:
            a, b = grid[i][0], grid[i + n - 1][1]
            w = min(b - a - 0.6, 7.0)
            tall = w / 8
            mid, z = (a + b) / 2, top + band / 2
            board = SIGNS[sign][3]
            if cover == 'canopy':                                        # a flat roof over the pavement, the name on its edge
                F.box('plain', a + 0.1, b - 0.1, top - 0.05, top + 0.13, 0, 1.35, frame, 'fudlr')
                F.box('plain', mid - w / 2 - 0.06, mid + w / 2 + 0.06, top + 0.13, top + tall + 0.25, 1.12, 1.24, board, 'fulr')
                F.rect(SIGN, mid - w / 2, mid + w / 2, top + 0.19, top + 0.19 + tall, 1.27, sign_uv(sign))
                for s in (a + 0.3, b - 0.3):
                    F.m.quad('plain', F.at(s - 0.03, top + 0.1, 1.3), F.at(s + 0.03, top + 0.1, 1.3), F.at(s + 0.03, zt + 0.7, 0.0), F.at(s - 0.03, zt + 0.7, 0.0),
                             None, '#3a3632', NOCOL)
            else:
                full = rng.random() < 0.6                                # the whole fascia in the shop's colour, or only a board
                x0, x1 = (a + half, b - half) if full else (mid - w / 2 - 0.05, mid + w / 2 + 0.05)
                lo, hi = (top + 0.02, zt - 0.16) if full else (z - tall / 2 - 0.05, z + tall / 2 + 0.05)
                F.box('plain', x0, x1, lo, hi, -0.05, 0.10, board, 'fudlr')
                F.rect(SIGN, mid - w / 2, mid + w / 2, z - tall / 2, z + tall / 2, 0.13, sign_uv(sign))
                if rng.random() < 0.3:                                   # lamps over the name
                    for s in (mid - w * 0.3, mid + w * 0.3):
                        F.box('plain', s - 0.13, s + 0.13, zt - 0.20, zt - 0.06, 0.1, 0.60, '#2f3230', 'fdlr')
            word = {'cafe': 'CAFE', 'diner': 'CAFE', 'books': 'BOOKS', 'bar': 'BAR'}.get(kind)
            if word:
                blade(F, a + 0.1, zt + 0.5, word, 2.2)
        i += n
        unit += 1
    return pockets


def pavement_table(F, s, rng):
    """A small round-the-corner table and two chairs by the shop window."""
    g, c = F.ground(s, 0.7), rng.choice(('#c8502f', '#3f7f78', '#d9a13a', '#4a5f80'))
    F.box('plain', s - 0.34, s + 0.34, g + 0.70, g + 0.75, 0.42, 1.10, '#f0e8d8', 'fudlr')
    F.box('plain', s - 0.05, s + 0.05, g, g + 0.70, 0.71, 0.81, '#4a4742', 'flr')
    for side in (-1, 1):
        a = s + side * 0.72
        F.box('plain', a - 0.2, a + 0.2, g + 0.40, g + 0.46, 0.55, 0.97, c, 'fu')
        F.box('plain', a + side * 0.17 - 0.03, a + side * 0.17 + 0.03, g, g + 0.92, 0.55, 0.97, tone(c, 0.85), 'flr')
        F.box('plain', a - side * 0.17 - 0.03, a - side * 0.17 + 0.03, g, g + 0.42, 0.60, 0.92, tone(c, 0.7), 'lr')
    x, y = F.xy(s, 0.76)
    F.m.box('plain', (x, y, g), (0.7, 0.7, 0.75), F.turn, role=COL)


def door_plant(F, s, rng):
    """A clipped bush in a pot beside a shop door."""
    g, r = F.ground(s, 0.35), 0.24
    F.box('plain', s - r, s + r, g, g + 0.48, 0.10, 0.10 + 2 * r, rng.choice(('#a5573c', '#e9e0cc', '#4a5458')), 'fulr', grade=(0.7, 1))
    k = 0.2
    F.box('plain', s - k, s + k, g + 0.48, g + rng.uniform(0.95, 1.5), 0.14, 0.14 + 2 * k, rng.choice(('#5d7a38', '#6f8c44', '#4c6a34')), 'fulr', grade=(0.6, 1.05))


def blade(F, s, z, word, tall, out=0.25):
    """A sign standing out from the wall, bottom at z."""
    w = tall / 4
    F.across(SIGN, s, out, out + w, z, z + tall, blade_uv(word))
    F.box('plain', s - 0.06, s + 0.06, z - 0.04, z, out - 0.02, out + w + 0.02, '#33302c', 'fudlr')
    F.box('plain', s - 0.06, s + 0.06, z + tall, z + tall + 0.05, 0, out + w + 0.02, '#33302c', 'fudlr')
    F.box('plain', s - 0.06, s + 0.06, z, z + tall, out + w, out + w + 0.03, '#33302c', 'f')


def arch(s0, s1, z0, spring, flat=0.55, n=8):
    """The outline of an arched opening in (s, z)."""
    r = (s1 - s0) / 2
    mid = (s0 + s1) / 2
    a = np.linspace(0, math.pi, n + 1)
    return Polygon([(s0, z0), (s1, z0)] + [(mid + r * math.cos(t), spring + r * flat * math.sin(t)) for t in a])


def arcade_floor(F, S, zt, rng, uses, deep=3.4):
    """A covered walk: arches on the street, shops behind. Returns the depth."""
    grid = bays(F.length, 4.6, S['end'])
    base, colour, thick = S['base'], S['base_colour'], 0.55
    z = [F.ground(s) for s in np.linspace(0, F.length, 7)]
    zlow, zhigh = min(z) - 0.6, max(z)
    openings = [arch(a + 0.42, b - 0.42, zlow - 1, zt - 1.75, 0.55) for a, b in grid]
    shape = box(0, zlow, F.length, zt).difference(shapely.union_all(openings))
    F.panel(base, shape, 0, colour)
    F.panel(base, shape, -thick, tone(colour, 0.72), back=True)
    for o in openings:                                                   # the arches' inner sides
        c = list(o.exterior.coords)[1:-1] + [o.exterior.coords[0]]
        for (s0, z0), (s1, z1) in zip(c, c[1:]):
            F.m.quad(base, F.at(s0, z0, 0), F.at(s0, z0, -thick), F.at(s1, z1, -thick), F.at(s1, z1, 0), None, tone(colour, 0.8), NOCOL)
    F.box(STUCCO, 0, F.length, zt - 0.14, zt + 0.14, 0, 0.18, S['trim'], 'fud')
    q = F.m.quad                                                         # ceiling and paving
    q(STUCCO, F.at(0, zt - 0.4, -deep), F.at(F.length, zt - 0.4, -deep), F.at(F.length, zt - 0.4, -thick), F.at(0, zt - 0.4, -thick), None,
      '#a89d8a', NOCOL)
    steps = max(1, round(F.length / 5))
    for i in range(steps):
        a, b = F.length * i / steps, F.length * (i + 1) / steps
        ga, gb = F.ground(a) + 0.035, F.ground(b) + 0.035
        q(STONE, F.at(a, ga, 0.02), F.at(b, gb, 0.02), F.at(b, gb, -deep), F.at(a, ga, -deep), None, '#c9a88a', NOCOL, (0.95, 0.62))
    inner = F.moved(-deep)
    street_floor(inner, {**S, 'awning': 0.0}, zt - 0.4, rng, uses)
    for s, a, b in ((0, -deep, 0), (F.length, 0, -deep)):                # closed ends
        q(base, F.at(s, zlow, a), F.at(s, zlow, b), F.at(s, zt, b), F.at(s, zt, a), None, colour, NOCOL)
        q(base, F.at(s, zlow, b), F.at(s, zlow, a), F.at(s, zt, a), F.at(s, zt, b), None, tone(colour, 0.75), NOCOL)
    for (_, a), (b, _) in zip([(0, 0.0)] + grid, grid + [(F.length, 0)]):   # solid pillars
        s0, s1 = max(0, a - 0.42), min(F.length, b + 0.42)
        x, y = F.xy((s0 + s1) / 2, -thick / 2)
        F.m.box('plain', (x, y, zlow), (s1 - s0, thick, zt - zlow), F.turn, role=COL)
    return deep


def alley_floor(F, S, zt, rng, clutter=True):
    """The back of a building: doors, docks, pipes, bins and paint."""
    L = F.length
    lows = [F.ground(s) for s in np.linspace(0, L, 5)]
    F.rect(S['wall'], 0, L, min(lows) - 0.6, zt, 0, None, tone(S['colour'], 0.94), (0.66, 1.0))
    s, end = rng.uniform(0.8, 2.0), L - 0.8
    placed_door = False
    while s < end - 1.2:
        g = F.ground(s + 0.6)
        pick = 'door' if not placed_door else rng.choice(('door', 'dock', 'tag', 'vent', 'pipe', 'meters', 'tag', 'bin', 'bin', 'crates', 'window', 'window'))
        w = 1.0
        if pick == 'door':
            placed_door = True
            F.box('plain', s, s + 1.3, g - 0.2, g + 2.45, 0, 0.10, '#4a4844', 'fulr')
            door(F, s + 0.12, s + 1.18, g, rng.choice(('steel', 'green', 'red', 'blue')), 0.13, 2.3)
            F.box('plain', s - 0.15, s + 1.45, g + 2.75, g + 2.85, 0, 0.8, '#6a6660', 'fud')
            F.box('plain', s + 0.55, s + 0.75, g + 2.52, g + 2.68, 0.05, 0.3, '#f7e2a8', 'fd')
            w = 1.6
        elif pick == 'dock' and end - s > 4.4:
            F.box('plain', s, s + 4.0, g - 0.2, g + 3.5, 0, 0.14, '#5a5650', 'fulr')
            F.rect(DOOR, s + 0.2, s + 3.8, g + 0.5, g + 3.3, 0.17, cell(*DOORS['shutter']))
            F.box(CONCRETE, s, s + 4.0, g - 0.4, g + 0.5, 0.14, 1.3, '#b5aea2', 'fulr')
            F.box('plain', s, s + 4.0, g + 0.36, g + 0.5, 1.3, 1.36, '#e0b030', 'fud')
            x, y = F.xy(s + 2.0, 0.7)
            F.m.box('plain', (x, y, g - 0.4), (4.0, 1.25, 0.9), F.turn, role=COL)
            w = 4.4
        elif pick == 'tag':
            w = rng.uniform(2.6, 4.0)
            if s + w < end:
                F.rect(CUT, s, s + w, g + 0.4, g + 0.4 + w / 2, 0.03, cut_uv(rng.choice(('tag0', 'tag1', 'tag2'))))
        elif pick == 'vent':
            F.box('plain', s, s + 1.1, g + 2.2, g + 3.0, 0, 0.25, '#8f9490', 'udlr')
            F.rect(DOOR, s, s + 1.1, g + 2.2, g + 3.0, 0.25, cell(*DOORS['louvre']))
            w = 1.3
        elif pick == 'meters':
            F.box('plain', s, s + 1.2, g + 0.8, g + 1.9, 0, 0.22, '#8f9490', 'udlr')
            F.rect(DOOR, s, s + 1.2, g + 0.8, g + 1.9, 0.22, cell(*DOORS['meters']))
            F.box('plain', s + 0.5, s + 0.6, g + 1.9, zt, 0, 0.1, '#8f9490', 'flr')
            w = 1.6
        elif pick == 'pipe':
            F.box('plain', s, s + 0.14, g, zt + 3, 0.02, 0.16, '#7d7a72', 'flr')
            F.box('plain', s - 0.04, s + 0.18, g + 1.2, g + 1.3, 0.0, 0.19, '#5d5a54', 'fudlr')
            w = 0.6
        elif pick == 'window':
            F.box('plain', s, s + 1.3, g + 1.5, g + 2.7, 0, 0.06, '#d8cfbd', 'udlr')
            F.rect(WINDOW, s, s + 1.3, g + 1.5, g + 2.7, 0.06, window_uv('steel', rng.randrange(8)), '#c0c0c0')
            w = 1.7
        elif clutter and pick == 'bin' and s + 2.0 < end:
            dumpster(F, s, g)
            w = 2.4
        elif clutter and pick == 'crates':
            for a, b, c in ((0, 0, 0.8), (0.85, 0, 0.6), (0.1, 0.8, 0.6))[:rng.randint(1, 3)]:
                F.box(DOOR, s + a, s + a + c, g + b, g + b + c, 0.15, 0.15 + c, '#ffffff', 'fulr', cell(512, 768, 128, 128))
            w = 1.8
        s += w + rng.uniform(0.3, 1.5)


def dumpster(F, s, g):
    F.box(DOOR, s, s + 1.9, g + 0.12, g + 1.25, 0.2, 1.25, '#ffffff', 'f', cell(*DOORS['dumpster']))
    F.box('plain', s, s + 1.9, g + 0.12, g + 1.25, 0.2, 1.25, '#456d57', 'lr')
    F.m.quad('plain', F.at(s - .03, g + 1.22, 1.3), F.at(s + 1.93, g + 1.22, 1.3), F.at(s + 1.93, g + 1.45, 0.2), F.at(s - .03, g + 1.45, 0.2), None, '#2f3a36', NOCOL)
    x, y = F.xy(s + 0.95, 0.72)
    F.m.box('plain', (x, y, g), (1.9, 1.05, 1.3), F.turn, role=COL)


# --- Murals ----------------------------------------------------------------------------

def _wave(w, y, high, long, phase):
    """Everything below a wavy line, w wide."""
    x = np.linspace(0, w, 10)
    return Polygon([(0, 0), *zip(x, y + high * np.sin(x / long * math.tau + phase)), (w, 0)])


def _leaf(x, y, long, wide, turn):
    t = np.linspace(0, math.pi, 5)
    side = [(long * (1 - math.cos(a)) / 2, wide * math.sin(a)) for a in t]
    shape = Polygon(side + [(u, -v) for u, v in side[-2:0:-1]])
    return shapely.affinity.translate(shapely.affinity.rotate(shape, turn, origin=(0, 0)), x, y)


def _disc(x, y, r, n=3):
    return Point(x, y).buffer(r, quad_segs=n)


def mural_sunset(w, h, r):
    c = (w * r.uniform(0.35, 0.65), h * 0.50)
    out = [(_disc(*c, h * k), p) for k, p in ((0.62, '#f2a65a'), (0.48, '#f7bf6a'), (0.34, '#fbe09a'))]
    out += [(_wave(w, h * y, h * a, w * b, r.uniform(0, 6)), p) for y, a, b, p in (
        (0.44, 0.07, 0.6, '#c2557a'), (0.33, 0.06, 0.45, '#7d3f78'), (0.20, 0.03, 0.3, '#2f6f8e'), (0.10, 0.02, 0.2, '#1f4660'))]
    for x in (w * 0.12, w * 0.88):                                      # two palms in front
        out.append((LineString([(x, 0), (x + w * 0.02, h * 0.66)]).buffer(h * 0.012, cap_style='flat'), '#2a2338'))
        out += [(_leaf(x + w * 0.02, h * 0.66, h * 0.24, h * 0.028, t), '#2a2338') for t in (-30, 5, 40, 90, 140, 175, 210)]
    return '#e9785a', out


def mural_blooms(w, h, r):
    out, spots = [], [(0.20, 0.64, 0.25), (0.56, 0.42, 0.30), (0.85, 0.74, 0.20), (0.88, 0.22, 0.17), (0.16, 0.18, 0.16)]
    for x, y, size in spots:                                            # stems and leaves first
        out.append((LineString([(x * w, y * h), (x * w + h * 0.06, 0)]).buffer(h * 0.012, cap_style='flat'), '#5f9a5a'))
        out += [(_leaf(x * w, y * h, size * h * 1.55, h * 0.06, t), '#3f8560' if t % 2 else '#7fb56a') for t in (200, 251, 300, 341)]
    for k, (x, y, size) in enumerate(spots):
        c = (('#f0705a', '#f9b08a'), ('#f6c44e', '#fbe6a0'), ('#e889a8', '#f8c9d4'))[k % 3]
        out += [(_leaf(x * w, y * h, size * h, size * h * 0.24, t * 45 + 10 * k), c[t % 2]) for t in range(8)]
        out.append((_disc(x * w, y * h, size * h * 0.26), '#5a2f3a'))
    return '#1f4f5c', out


def mural_whale(w, h, r):
    body = _leaf(w * 0.10, h * 0.50, w * 0.68, h * 0.24, 4)
    tail = _leaf(w * 0.74, h * 0.55, w * 0.20, h * 0.06, 48).union(_leaf(w * 0.74, h * 0.55, w * 0.20, h * 0.06, -20))
    out = [(_disc(w * 0.78, h * 0.80, h * 0.12), '#f7d98a')]
    out += [(_wave(w, h * y, h * 0.03, w * 0.35, k), p) for k, (y, p) in enumerate(((0.62, '#3f8fa8'), (0.36, '#2f7494'), (0.18, '#245a7c')))]
    out += [(body.union(tail), '#16324f'), (body.intersection(_wave(w, h * 0.43, h * 0.03, w * 0.5, 1)), '#e9eee6')]
    out += [(LineString([(w * (0.16 + 0.05 * k), h * 0.44), (w * (0.22 + 0.06 * k), h * 0.33)]).buffer(h * 0.006, cap_style='flat'), '#9fb6bc') for k in range(6)]
    out += [(_disc(w * 0.24, h * 0.52, h * 0.018), '#f4f0e0'), (_leaf(w * 0.38, h * 0.40, w * 0.15, h * 0.04, -62), '#0f2438')]
    out += [(_disc(w * x, h * y, h * e), '#e8f2ee') for x, y, e in ((0.20, 0.78, 0.03), (0.17, 0.85, 0.045), (0.24, 0.87, 0.035))]
    return '#a7d3d2', out


def mural_arcs(w, h, r):
    """Quarter rings in a grid, no two squares alike."""
    ink = ['#e0603e', '#f1b742', '#2f7f86', '#f4e8cf', '#23405a', '#e79bab']
    n = max(2, round(w / h * 3))
    a, out = w / n, []
    for i in range(n):
        for j in range(3):
            b = h / 3
            q = box(i * a, j * b, (i + 1) * a, (j + 1) * b)
            c = r.sample(ink, 4)
            out.append((q, c[0]))
            x, y = (i + r.randrange(2)) * a, (j + r.randrange(2)) * b
            for k, share in enumerate((1.0, 0.66, 0.33)):
                ring = shapely.affinity.scale(_disc(x, y, 1, 4), a * share, b * share, origin=(x, y))
                out.append((ring.intersection(q), c[k + 1]))
    return '#f4e8cf', out


def mural_face(w, h, r):
    """Somebody in sunglasses with the coast in the lenses."""
    x, skin = w * 0.5, r.choice((('#d99a6c', '#b87750'), ('#8f5a3c', '#70422c')))
    out = [(_disc(x, h * 0.55, h * 0.46), '#f6cf5e'), (_disc(x - h * 0.16, h * 0.62, h * 0.25), '#2b2440'), (_disc(x + h * 0.17, h * 0.60, h * 0.26), '#2b2440'),
           (_disc(x, h * 0.74, h * 0.22), '#3b3158'), (box(x - h * 0.09, 0, x + h * 0.09, h * 0.36), skin[1]),
           (Polygon([(x - h * 0.42, 0), (x + h * 0.42, 0), (x + h * 0.24, h * 0.16), (x - h * 0.24, h * 0.16)]), '#2f7f86'),
           (shapely.affinity.scale(_disc(x, h * 0.50, h * 0.2, 5), 0.92, 1.25), skin[0])]
    for s in (-1, 1):
        lens = shapely.affinity.scale(_disc(x + s * h * 0.092, h * 0.53, h * 0.085), 1.0, 0.82)
        out += [(lens.buffer(h * 0.012, quad_segs=1), '#1b1a26'), (lens, '#f08a5a'), (lens.intersection(box(0, 0, w, h * 0.52)), '#4a4f9a')]
    out += [(_leaf(x - h * 0.055, h * 0.37, h * 0.11, h * 0.022, 0), '#c23a4a'), (box(x - h * 0.012, h * 0.42, x + h * 0.014, h * 0.48), skin[1])]
    return '#2f9a98', out


MURALS = [mural_sunset, mural_blooms, mural_arcs, mural_whale, mural_face]


class Turns:
    """Deals the murals in turn, so that the same one is far from itself."""
    count = 0

    @classmethod
    def next(cls):
        cls.count += 1
        return MURALS[(cls.count - 1) % len(MURALS)]


def mural(F, wall, s0, s1, z0, z1, rng, o=0.04, design=None):
    """A painting on a wall: flat shapes that do not overlap, so nothing flickers."""
    w, h = s1 - s0, z1 - z0
    ground_colour, shapes = (design or Turns.next())(w, h, rng)
    over = Polygon()
    for shape, colour in [*shapes[::-1], (box(0, 0, w, h), ground_colour)]:
        shape = shapely.make_valid(shape).intersection(box(0, 0, w, h))
        seen = shape.difference(over.buffer(-0.002)).simplify(max(0.05, 0.0085 * (w + h)))
        over = over.union(shape)
        parts = [g for g in shapely.get_parts(seen) if g.geom_type == 'Polygon' and g.area > max(0.06, 0.0008 * w * h)]
        if parts:
            F.panel(wall, shapely.affinity.translate(shapely.MultiPolygon(parts), s0, z0), o, colour)


def neighbour_side(F, S, z_low, z_top, rng, advert=False):
    """What shows above a lower neighbour: plain wall, small windows, a painted sign."""
    wall = BRICK if S['wall'] == BRICK or rng.random() < 0.35 else S['wall']
    colour = S['colour'] if wall == S['wall'] else rng.choice(('#b5705a', '#a88468', '#c49a7c'))
    F.rect(wall, 0, F.length, z_low - 0.3, z_top, 0, None, tone(colour, 0.92), (0.84, 1.0))
    h = S['storey']
    if advert and F.length > 9 and z_top - z_low > 8:
        if rng.random() < 0.3:
            w = min(F.length - 1.6, 22)
            mural(F, wall, (F.length - w) / 2, (F.length + w) / 2, max(z_low + 0.8, z_top - w * 0.9), z_top - 0.8, rng)
            return
        w = min(F.length - 3, z_top - z_low - 2, 11)
        s = (F.length - w) / 2
        x = 512 + 256 * rng.randrange(2)
        F.rect(SIGN, s, s + w, z_top - w - 1, z_top - 1, 0.04, cell(x, 768, 256, 256), '#e6dfd2')
        return
    z = z_top - h
    while z > z_low + 0.6:
        for s0, s1 in bays(F.length, 5.5, 1.5):
            mid = (s0 + s1) / 2
            F.box('plain', mid - 0.65, mid + 0.65, z + 0.8, z + 0.92, 0, 0.12, S['trim'], 'fud')
            F.rect(WINDOW, mid - 0.55, mid + 0.55, z + 0.92, z + 2.5, 0.04, window_uv('bath', rng.randrange(8)))
        z -= h


def fire_escape(F, z0, storeys, h, middle):
    """Iron landings and flights hung on the wall, a ladder over the pavement."""
    s0, s1, out = middle - 1.9, middle + 1.9, 1.15
    for k in range(storeys):
        z = z0 + k * h + 0.1
        q = F.m.quad
        for flip in (0, 1):
            p = [F.at(s0, z, out), F.at(s1, z, out), F.at(s1, z, 0.05), F.at(s0, z, 0.05)]
            q(CUT, *(p[::-1] if flip else p), cut_uv('grate'), '#ffffff', NOCOL)
        F.both(CUT, s0, s1, z, z + 1.0, out, cut_uv('rail', 3.8, 5.0))
        F.across(CUT, s0, 0.05, out, z, z + 1.0, cut_uv('rail', 1.1, 5.0))
        F.across(CUT, s1, 0.05, out, z, z + 1.0, cut_uv('rail', 1.1, 5.0))
        if k < storeys - 1:
            u0, v0, u1, v1 = cut_uv('stair')
            F.both(CUT, s0 + 0.5, s1 - 0.5, z, z + h, 0.65, (u0, v0, u1, v1) if k % 2 else (u1, v0, u0, v1))
    F.both(CUT, s0 + 0.2, s0 + 0.8, z0 - 2.0, z0 + 0.1, out - 0.1, cut_uv('grate'))


# --- Tops ------------------------------------------------------------------------------

# (inwards, up) from the outer wall's top edge; see Mesh.sweep
CORNICES = {
    'plain': [(0, 0), (0, 0.9), (0.3, 0.9), (0.3, 0)],
    'coping': [(0, 0), (0, 0.8), (-0.10, 0.8), (-0.10, 1.0), (0.36, 1.0), (0.36, 0)],
    'thin': [(0, 0), (-0.25, 0.0), (-0.25, 0.35), (0.3, 0.35), (0.3, 0)],
    'eave': [(0, -0.1), (-0.8, 0.05), (-0.8, 0.3), (0.0, 0.42), (0, 0.9), (0.3, 0.9), (0.3, 0)],
    'deco': [(0, 0), (0, 0.5), (-0.14, 0.5), (-0.14, 0.75), (0, 0.75), (0, 1.0), (-0.1, 1.0), (-0.1, 1.2), (0.3, 1.2), (0.3, 0)],
    'corbel': [(0, -0.7), (-0.12, -0.6), (-0.12, -0.3), (-0.26, -0.2), (-0.26, 0.1), (-0.05, 0.15), (-0.05, 0.9), (0.3, 0.9), (0.3, 0)],
    'classic': [(0, -1.1), (-0.12, -1.0), (-0.12, -0.6), (-0.5, -0.25), (-0.72, -0.2), (-0.78, 0.05), (-0.1, 0.12), (-0.1, 1.0), (0.3, 1.0),
                (0.3, 0)],
}


def crown(m, shape, z, S):
    c = list(shapely.geometry.polygon.orient(shape).exterior.coords)[:-1]
    m.sweep(S['wall'] if S['cornice'] == 'plain' else STUCCO, [(x, y, z) for x, y in c], CORNICES[S['cornice']], S['trim'] if S['cornice'] != 'plain' else S['colour'], NOCOL, True)


def crest(F, z, S):
    """The stepped gable of a deco front, with fins and a flagpole."""
    if F.length < 9:
        return
    mid, w = F.length / 2, min(9.0, F.length * 0.42)
    for k, (share, up) in enumerate(((1, 1.9), (0.62, 2.9), (0.26, 4.2))):
        F.box(S['wall'], mid - w * share / 2, mid + w * share / 2, z, z + up, -0.5, 0.10 + 0.06 * k, S['colour'] if k != 1 else S['trim'], 'fulr')
        F.rect(S['wall'], 0, 0, 0, 0)
        F.m.quad(S['wall'], F.at(mid + w * share / 2, z, -0.5), F.at(mid - w * share / 2, z, -0.5), F.at(mid - w * share / 2, z + up, -0.5),
                 F.at(mid + w * share / 2, z + up, -0.5), None, S['colour'], NOCOL)


def mission_gable(F, z, S):
    """A curved gable in the middle of a rendered front, with a round window."""
    w = min(9.0, F.length * 0.6)
    s, h = F.length / 2, w * 0.34
    r = w / 2
    line = [(-r, 0), (r, 0), (r, h * 0.30), (r * 0.72, h * 0.34), (r * 0.58, h * 0.62), (r * 0.36, h * 0.66)]
    top = [(r * 0.36 * math.cos(t), h * 0.66 + h * 0.36 * math.sin(t)) for t in np.linspace(0, math.pi, 7)[1:-1]]
    shape = shapely.affinity.translate(Polygon(line + top + [(-x, y) for x, y in line[:1:-1]]), s, z + 0.6)
    F.panel(S['wall'], shape, 0.03, S['colour'])
    F.panel(S['wall'], shape, -0.3, tone(S['colour'], 0.8), back=True)
    c = list(shapely.geometry.polygon.orient(shape).exterior.coords)
    for (a, y0), (b, y1) in zip(c, c[1:]):                              # the pale coping
        if min(y0, y1) > z + 0.61:
            F.m.quad('plain', F.at(a, y0, 0.12), F.at(a, y0, -0.36), F.at(b, y1, -0.36), F.at(b, y1, 0.12), None, S['trim'], NOCOL)
    F.panel('plain', _disc(s, z + 0.6 + h * 0.52, w * 0.055, 3), 0.06, '#4a5a60')


def tiled_skirt(m, shape, z, S):
    """A sloping skirt of clay tiles in front of the parapet."""
    c = [(x, y, z) for x, y in outline(shape)]
    m.sweep(STUCCO, c, [(0, -0.45), (-0.85, -0.12), (-0.85, 0.0)], S['trim'], NOCOL, True)
    m.sweep('pl_rooftile', c, [(-0.92, 0.0), (0.25, 1.15)], '#ffffff', NOCOL, True)
    m.sweep(STUCCO, c, [(0.25, 1.15), (0.45, 1.15), (0.45, 0)], S['colour'], NOCOL, True)


def penthouse(m, shape, z, S, rng):
    """A glazed flat set back on the roof under a broad flat eave, with a terrace."""
    p = shape.buffer(-3.4, join_style='mitre')
    if p.is_empty or p.geom_type != 'Polygon' or p.area < 70:
        return False
    for a, b in zip(outline(p), np.roll(outline(p), -1, 0)):
        F = Face(m, a, b)
        n = max(1, round(F.length / 2.6))
        for i in range(n):
            F.rect(WINDOW, F.length * i / n, F.length * (i + 1) / n, z, z + 2.9, 0, window_uv('french', rng.randrange(8)))
    eave = p.buffer(1.5, join_style='mitre')
    m.prism('plain', eave, z + 2.9, z + 3.3, 'plain', '#efe6d4', '#cfc7b8', NOCOL, bottom=True)
    m.prism('plain', p, z, z + 3.3, roof='plain', role=COL)
    x0, y0, x1, y1 = shape.bounds
    for x, y in ((x0 + 1.7, (y0 + y1) / 2), (x1 - 1.7, (y0 + y1) / 2)):
        if shape.buffer(-1).contains(Point(x, y)):
            planter(m, x, y, z, 1.2, 5.0)
    x, y = p.centroid.coords[0]
    ac_unit(m, x + 2, y, z + 3.3, 2.6, 1.8, 1.2)
    return True


def roof_garden(m, shape, z, rng):
    """A pergola with a table, planters and a string of parasols."""
    room = shape.buffer(-2.2)
    if room.is_empty or room.area < 60:
        return
    x, y = room.centroid.coords[0]
    for dx in (-2.4, 2.4):
        for dy in (-1.8, 1.8):
            m.box('plain', (x + dx, y + dy, z), (0.18, 0.18, 2.6), colour='#7a5638', role=NOCOL, faces='nsew')
    for k in range(7):
        m.box('plain', (x - 2.7 + 0.9 * k, y, z + 2.6), (0.12, 4.6, 0.16), colour='#8f6844', role=NOCOL)
    cafe_table(m, x, y, z, '#d9583b', rng, shade=False)
    for dx in (-5.2, 5.2):
        if room.contains(Point(x + dx, y)):
            cafe_table(m, x + dx, y, z, rng.choice(('#d9583b', '#2f7f7a', '#e0a83a')), rng)
            planter(m, x + dx, y + 2.6, z, 3.2, 0.9)


def roof_billboard(F, z, rng):
    """A board on a steel frame over the street, an advert or a painting on it."""
    w = min(F.length - 3, 12.0)
    h, s = w * 0.42, F.length / 2
    for k in range(4):
        a = s - w / 2 + 0.5 + k * (w - 1) / 3
        F.box('plain', a - 0.08, a + 0.08, z, z + 1.6 + h, -1.8, -1.64, '#4c5254', 'fulr')
        F.m.quad('plain', F.at(a - 0.06, z, -3.9), F.at(a + 0.06, z, -3.9), F.at(a + 0.06, z + 1.4 + h, -1.8), F.at(a - 0.06, z + 1.4 + h, -1.8), None, '#4c5254', NOCOL)
        F.m.quad('plain', F.at(a + 0.06, z, -3.9), F.at(a - 0.06, z, -3.9), F.at(a - 0.06, z + 1.4 + h, -1.8), F.at(a + 0.06, z + 1.4 + h, -1.8), None, '#4c5254', NOCOL)
    F.box('plain', s - w / 2 - 0.15, s + w / 2 + 0.15, z + 1.55, z + 1.85 + h, -1.64, -1.40, '#e9e2d2', 'fudlr')
    F.m.quad('plain', F.at(s + w / 2, z + 1.6, -1.65), F.at(s - w / 2, z + 1.6, -1.65), F.at(s - w / 2, z + 1.8 + h, -1.65), F.at(s + w / 2, z + 1.8 + h, -1.65),
             None, '#6c7070', NOCOL)
    mural(F, STUCCO, s - w / 2, s + w / 2, z + 1.7, z + 1.7 + h, rng, -1.36)
    F.box('plain', s - w / 2, s + w / 2, z + 1.2, z + 1.28, -1.6, -0.7, '#4c5254', 'fud')


def roof_letters(F, z, i):
    """A shop's or firm's name in lights on the roof's edge."""
    w = min(F.length - 1.5, 13.0)
    s, h = F.length / 2, w / 8
    for k in range(5):
        a = s - w / 2 + 0.3 + k * (w - 0.6) / 4
        F.box('plain', a - 0.07, a + 0.07, z, z + 1.5 + h, -0.95, -0.81, '#4c5254', 'flr')
    F.box('plain', s - w / 2 - 0.1, s + w / 2 + 0.1, z + 1.4, z + 1.6 + h, -0.81, -0.62, SIGNS[i][3], 'fudlr')
    F.rect(SIGN, s - w / 2, s + w / 2, z + 1.5, z + 1.5 + h, -0.58, sign_uv(i))
    F.m.quad('plain', F.at(s + w / 2, z + 1.4, -0.82), F.at(s - w / 2, z + 1.4, -0.82), F.at(s - w / 2, z + 1.6 + h, -0.82), F.at(s + w / 2, z + 1.6 + h, -0.82),
             None, '#5d6264', NOCOL)


def ac_unit(m, x, y, z, w, d, h, turn=0):
    m.box(DOOR, (x, y, z + 0.2), (w, d, h), turn, faces='', role=NOCOL)
    louvre, fan = cell(*DOORS['louvre']), cell(*DOORS['fan'])
    c = [(-w / 2, -d / 2), (w / 2, -d / 2), (w / 2, d / 2), (-w / 2, d / 2)]
    a = math.radians(turn)
    p = [(x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)) for u, v in c]
    for i in range(4):
        m.wall(DOOR, p[i], p[(i + 1) % 4], z, z + h, louvre, '#e2e4e0', NOCOL, (0.7, 1))
    m.quad(DOOR, *[(*q, z + h) for q in p], fan, '#e8e8e4', NOCOL)


def water_tank(m, x, y, z, r=1.7, h=3.4):
    """A timber tank on iron legs under a cone."""
    for dx in (-1, 1):
        for dy in (-1, 1):
            m.box('plain', (x + dx * r * 0.62, y + dy * r * 0.62, z), (0.16, 0.16, 2.6), colour='#4c4742', role=NOCOL, faces='nsew')
    m.box('plain', (x, y, z + 2.5), (r * 1.9, r * 1.9, 0.18), colour='#5a534a', role=NOCOL)
    a = np.linspace(0, math.tau, 11)
    ring = [(x + r * math.cos(t), y + r * math.sin(t)) for t in a]
    u0, v0, u1, v1 = cell(*DOORS['planks'])
    for i in range(10):
        m.wall(DOOR, ring[i], ring[i + 1], z + 2.7, z + 2.7 + h, (u0 + (u1 - u0) * i % 4 / 4, v0, u0 + (u1 - u0) * (i % 4 + 1) / 4, v1), '#c9a27c', NOCOL,
               (0.7, 1))
        p = [(*ring[i], z + 2.7 + h), (*ring[i + 1], z + 2.7 + h), (x, y, z + 3.9 + h)]
        m.tris('plain', p, np.zeros((3, 2)), tone('#6f6a62', 0.8 + 0.3 * (i % 2)), NOCOL)


def roof_things(m, shape, z, rng, S, big=False):
    """Stair house, air handling, ducts, tanks and masts, seen from the towers."""
    room = shape.buffer(-2.6)
    if room.is_empty or room.area < 12:
        return
    x0, y0, x1, y1 = room.bounds
    used = []

    def spot(w, d):
        for _ in range(12):
            x, y = rng.uniform(x0 + w / 2, max(x0 + w / 2, x1 - w / 2)), rng.uniform(y0 + d / 2, max(y0 + d / 2, y1 - d / 2))
            b = box(x - w / 2, y - d / 2, x + w / 2, y + d / 2)
            if room.contains(b) and not any(b.buffer(0.7).intersects(u) for u in used):
                used.append(b)
                return x, y
        return None
    p = spot(3.4, 4.6)
    if p:                                                               # stair house with its door
        m.box(S['wall'], (*p, z - 0.1), (3.4, 4.6, 2.9), colour=tone(S['colour'], 0.95), role=NOCOL, faces='nsew')
        m.box('plain', (*p, z + 2.8), (3.8, 5.0, 0.2), colour=S['trim'], role=NOCOL)
        F = Face(m, (p[0] - 1.7, p[1] - 2.3), (p[0] + 1.7, p[1] - 2.3))
        door(F, 1.2, 2.25, z, 'steel', 0.04, 2.1)
        m.box('plain', (*p, z - 0.1), (3.4, 4.6, 2.9), role=COL)
    area = room.area
    for _ in range(min(5, 1 + int(area / 130))):
        w, d = rng.uniform(1.6, 3.2), rng.uniform(1.4, 2.4)
        p = spot(w, d)
        if p:
            ac_unit(m, *p, z, w, d, rng.uniform(1.1, 1.7))
    if area > 120 and rng.random() < 0.8:
        w = rng.uniform(5, 9)
        p = spot(w, 0.8)
        if p:
            m.box('plain', (*p, z + 0.4), (w, 0.7, 0.6), colour='#b4b8b4', role=NOCOL, faces='nsewt')
            m.box('plain', (p[0] - w / 2 + 0.35, p[1], z), (0.7, 0.7, 1.7), colour='#a4a8a4', role=NOCOL, faces='nsewt')
    if area > 90 and S['wall'] in (BRICK, STONE) and rng.random() < 0.75:
        p = spot(3.8, 3.8)
        if p:
            water_tank(m, *p, z)
    if area > 160 and rng.random() < 0.6:
        p = spot(4, 2)                                                  # skylight
        if p:
            for s in (-1, 1):
                a, b = (p[0] - 2, p[1] - s), (p[0] + 2, p[1] - s)
                a, b = (a, b) if s > 0 else (b, a)
                m.quad(WINDOW, (*a, z + 0.3), (*b, z + 0.3), (b[0], p[1], z + 1.1), (a[0], p[1], z + 1.1), window_uv('steel', 1), role=NOCOL)
            m.box('plain', (*p, z), (4, 2, 0.3), colour='#c4c0b6', role=NOCOL, faces='nsew')
    p = spot(0.5, 0.5)
    if p:
        h = rng.uniform(2.5, 5)
        m.box('plain', (*p, z), (0.09, 0.09, h), colour='#8b8f8c', role=NOCOL, faces='nsew')
        for k in range(3):
            m.box('plain', (*p, z + h - 0.3 - 0.35 * k), (1.2 - 0.3 * k, 0.05, 0.05), 30, '#8b8f8c', NOCOL, faces='nst')


# --- Buildings -----------------------------------------------------------------------------

CORNERS = {'sw': (0, 0), 'se': (1, 0), 'ne': (1, 1), 'nw': (0, 1)}


def plot(x0, y0, x1, y1, cut='', turned='', size=4.5):
    """A rectangle with some corners cut off or rounded: 'ne sw'."""
    pts = []
    for name, (i, j) in CORNERS.items():
        x, y = (x0, x1)[i], (y0, y1)[j]
        inx, iny = 1 - 2 * i, 1 - 2 * j
        before = {'sw': (0, iny), 'se': (inx, 0), 'ne': (0, iny), 'nw': (inx, 0)}[name]
        after = {'sw': (inx, 0), 'se': (0, iny), 'ne': (inx, 0), 'nw': (0, iny)}[name]
        if name in cut.split():
            pts += [(x + before[0] * size, y + before[1] * size), (x + after[0] * size, y + after[1] * size)]
        elif name in turned.split():
            cx, cy = x + inx * size, y + iny * size
            start = {'sw': 180, 'se': 270, 'ne': 0, 'nw': 90}[name]
            pts += [(cx + size * math.cos(math.radians(start + t)), cy + size * math.sin(math.radians(start + t))) for t in np.linspace(0, 90, 6)]
        else:
            pts.append((x, y))
    return Polygon(pts)


class Building:
    """A footprint with storeys and a style. Options:

    cut, turned, size   corners cut off or rounded ('ne sw'), and how much
    back                [(storeys, inset), ...] upper parts set back
    uses                sign numbers for the shops, in order
    lobby               True: glass ground floor instead of shops
    arcade              sides with a covered walk ('e')
    shops               extra sides that get shops though no street is there
    escape              sides with a fire escape
    blade               (word, height): a tall sign at the first street corner
    turret              True: a little tower on the cut or rounded corner
    top                 what crowns it: see TOPS; dealt by style when not given
    letters             a sign number: that name stands on the roof's edge
    tower               (function, arguments): a tower standing on this base
    extra               function(mesh, building) that adds what is special
    build               function(building) -> Mesh that replaces all of the above
    """

    def __init__(self, name, spot, kind, storeys, **o):
        self.name, self.storeys, self.o = name, storeys, o
        self.shape = plot(*spot, o.pop('cut', ''), o.pop('turned', ''), o.pop('size', 4.5))
        self.spot = spot
        self.back = o.pop('back', [])
        self.special = o.pop('build', None)
        keys = {k: o.pop(k) for k in list(o) if k in style('shop')}
        self.S = style(kind, **keys)
        self.rng = random.Random(name)
        if 'roof' not in keys:
            self.S['roof'] = self.rng.choice(ROOFS)
        c = np.array(self.shape.exterior.segmentize(4).coords)
        g = [ground(x, y) for x, y in c]
        self.low, self.zb = min(g), max(g)
        self.z1 = self.zb + self.S['first']                             # floor of the first storey above ground
        self.roof = self.z1 + storeys * self.S['storey'] - self.S['storey']
        self.height = o.pop('height', None)
        if self.height:
            self.roof = self.zb + self.height
        self.lights = []
        tops = TOPS.get(kind, (None,)) if not (self.back or self.special or o.get('tower') or o.get('extra') or o.get('turret') or self.height) else (None,)
        self.top = o.pop('top', None) or self.rng.choice(tops)

    def side_letter(self, F):
        return 'e' if F.n[0] > 0.8 else 'w' if F.n[0] < -0.8 else 'n' if F.n[1] > 0.8 else 's' if F.n[1] < -0.8 else 'c'

    def runs(self, a, b, others):
        """Cut a side where what lies next to it changes:
        [(s0, s1, 'street' | 'alley' | the neighbour)]."""
        F = Face(None, a, b)
        n = max(2, int(F.length))
        s = (np.arange(n) + 0.5) * F.length / n
        near = F.a + np.outer(s, F.d) + F.n * 0.7
        pts = shapely.points(near)
        kinds = np.full(n, None, object)
        for other in others:
            if other is not self and other.shape.distance(self.shape) < 1.0:
                for i in np.flatnonzero(shapely.contains(other.shape, pts)):
                    kinds[i] = other
        far = shapely.points(near + F.n * 2.8)
        street = shapely.contains(street_zone(), far)
        letter = self.side_letter(F)
        for i in range(n):
            if kinds[i] is None:
                kinds[i] = 'street' if street[i] or letter in self.o.get('shops', '') else 'alley'
        out, start = [], 0
        for i in range(1, n + 1):
            if i == n or kinds[i] is not kinds[start]:
                if (i - start) * F.length / n < 1.6 and out:            # too short to dress: join the last run
                    out[-1] = (out[-1][0], i * F.length / n, out[-1][2])
                else:
                    out.append((start * F.length / n, i * F.length / n, kinds[start]))
                start = i
        return out

    def build(self, others):
        if self.special:
            return self.special(self)
        m, S, o, rng = Mesh(), self.S, self.o, self.rng
        solid = self.shape.buffer(-0.45, join_style='mitre')
        ring = list(shapely.geometry.polygon.orient(self.shape).exterior.coords)
        first_street = first_front = True
        for a, b in zip(ring, ring[1:]):
            whole = Face(m, a, b)
            letter = self.side_letter(whole)
            for s0, s1, kind in self.runs(a, b, others):
                F = Face(m, whole.xy(s0), whole.xy(s1))
                if isinstance(kind, Building):
                    top = max(kind.first_roof(), self.zb)
                    if self.first_roof() - top > 0.5:
                        neighbour_side(F, S, top, self.first_roof(), rng, advert=rng.random() < 0.5)
                    continue
                front = kind == 'street'
                if front:
                    if letter in o.get('arcade', '') and F.length > 9:
                        deep = arcade_floor(F, S, self.z1, rng, o.get('uses'))
                        solid = solid.difference(LineString([F.xy(-1), F.xy(F.length + 1)]).buffer(deep + 0.45))
                    else:
                        for p, q, deep in street_floor(F, S, self.z1, rng, o.get('uses'), 'lobby' if o.get('lobby') else None):
                            pocket = Polygon([F.xy(p, 0.1), F.xy(q, 0.1), F.xy(q, -deep), F.xy(p, -deep)])
                            solid = solid.difference(pocket)
                else:
                    alley_floor(F, S, self.z1, rng)
                    if letter not in o.get('escape', '') and F.length > 9 and self.storeys > 2 and rng.random() < 0.25:
                        self.painted_side(F)
                        continue
                upper(F, S if front or not S['rear'] else {**S, **S['rear']}, self.z1, self.storeys - 1, rng, front)
                if front and S['crest'] == 'steps':
                    crest(F, self.first_roof(), S)
                if front and self.top == 'gable' and F.length > 9:
                    mission_gable(F, self.first_roof(), S)
                if front and first_front and F.length > 12:
                    first_front = False
                    if o.get('letters') is not None:
                        roof_letters(F, self.first_roof() + 0.9, o['letters'])
                    elif self.top == 'billboard':
                        roof_billboard(F, self.first_roof(), rng)
                iron = front and self.S['wall'] == BRICK and F.length > 11 and 3 < self.storeys < 8 and rng.random() < 0.5
                if (letter in o.get('escape', '') or iron) and F.length > 8:
                    fire_escape(F, self.z1, self.storeys - 1, S['storey'], F.length * 0.5)
                if front and first_street and o.get('blade') and F.length > 6:
                    word, tall = o['blade']
                    blade(F, 0.5 if o.get('blade_end', 0) == 0 else F.length - 0.5, self.z1 + 1.0, word, tall, 0.4)
                    first_street = False
        tower, extra = o.get('tower'), o.get('extra')
        self.close(m, self.shape, self.first_roof(), set_back=bool(self.back or tower))
        if tower:
            self.roof = tower[0](m, self, self.first_roof(), **tower[1])
        if extra:
            extra(m, self)
        z, shape = self.first_roof(), self.shape
        for storeys, inset in self.back:
            shape = shape.buffer(-inset, join_style='mitre')
            c = list(shapely.geometry.polygon.orient(shape).exterior.coords)
            for a, b in zip(c, c[1:]):
                if math.dist(a, b) > 0.6:
                    F = Face(m, a, b)
                    upper(F, {**S, 'sills': 0, 'balcony': None}, z, storeys, rng, True)
                    if S['crest'] == 'steps' and storeys > 3:
                        crest(F, z + storeys * S['storey'], S)
            m.prism('plain', shape, z, z + storeys * S['storey'], roof='plain', role=COL)
            z += storeys * S['storey']
            self.close(m, shape, z, set_back=(storeys, inset) != self.back[-1])
        if not tower:
            self.roof = z
        m.prism('plain', solid, self.low - 1, self.z1, role=COL)
        m.prism('plain', self.shape, self.z1, self.first_roof(), roof='plain', bottom=True, role=COL)
        if o.get('turret'):
            self.turret(m, z)
        return m

    def painted_side(self, F):
        """A windowless wall over an alley or a court, with a mural."""
        S, zt = self.S, self.first_roof()
        F.rect(S['wall'], 0, F.length, self.z1, zt, 0, None, tone(S['colour'], 0.95), (0.9, 1.0))
        w, h = min(F.length - 1.0, 26), min(zt - self.z1 - 1.0, 16)
        w = min(w, h * 2.4)
        s = (F.length - w) / 2
        mural(F, S['wall'], s, s + w, self.z1 + 0.5, self.z1 + 0.5 + h, self.rng)

    def first_roof(self):
        return self.zb + self.height if self.height else self.z1 + (self.storeys - 1) * self.S['storey']

    def close(self, m, shape, z, set_back=False):
        m.poly(ROOF, shape, z + 0.02, self.S['roof'], NOCOL)
        if self.top == 'tiles':
            tiled_skirt(m, shape, z, self.S)
        else:
            crown(m, shape, z, self.S)
        if self.top == 'penthouse' and penthouse(m, shape, z + 0.02, self.S, self.rng):
            return
        if self.top == 'garden':
            roof_garden(m, shape, z + 0.02, self.rng)
        elif not set_back:
            roof_things(m, shape, z + 0.02, self.rng, self.S)

    def turret(self, m, z):
        """A drum and a dome over the cut or rounded corner."""
        x0, y0, x1, y1 = self.spot
        gone = box(*self.spot).difference(self.shape)
        c = max(shapely.get_parts(gone), key=lambda g: g.area).centroid
        mid = Point((x0 + x1) / 2, (y0 + y1) / 2)
        t = 4.6 / math.dist((c.x, c.y), (mid.x, mid.y))
        x, y = c.x + (mid.x - c.x) * t, c.y + (mid.y - c.y) * t
        S, r = self.S, 3.1
        a = np.linspace(0, math.tau, 13)
        for i in range(12):
            p, q = ((x + r * math.cos(k), y + r * math.sin(k)) for k in (a[i], a[i + 1]))
            F = Face(m, p, q)
            F.rect(S['wall'], 0, F.length, z, z + 1.2, 0, None, S['colour'])
            F.rect(WINDOW, 0, F.length, z + 1.2, z + 3.4, -0.0, window_uv('deco', i % 8))
            F.box(S['wall'], 0, F.length, z + 3.4, z + 3.9, 0, 0.3, S['trim'], 'fud')
        dome(m, x, y, z + 3.9, r + 0.1, 2.6, S.get('dome', '#4f8a7c'))


def dome(m, x, y, z, r, h, colour, sides=12, rings=4):
    e, a = np.linspace(0, math.pi / 2, rings + 1), np.linspace(0, math.tau, sides + 1)
    for i in range(rings):
        for j in range(sides):
            def p(ii, jj):
                return x + r * math.cos(e[ii]) * math.cos(a[jj]), y + r * math.cos(e[ii]) * math.sin(a[jj]), z + h * math.sin(e[ii])
            m.quad('plain', p(i, j), p(i, j + 1), p(i + 1, j + 1), p(i + 1, j), None, tone(colour, 0.86 + 0.2 * (j % 2)), NOCOL)
    m.box('plain', (x, y, z + h - 0.1), (0.16, 0.16, 2.2), colour='#c9a24c', role=NOCOL, faces='nsew')


@functools.lru_cache(None)
def street_zone():
    zone = plan.pavements().union(plan.carriageways()).buffer(1.5)
    shapely.prepare(zone)
    return zone


# --- Towers ------------------------------------------------------------------------------------

def loft(m, mat, rings, colour='#ffffff', closed=True, role=NOCOL, flip=False):
    """Skin over rings of equally many (x, y, z): curved and leaning walls.
    Texture: metres along the first ring, height upwards, so floors stay level."""
    r = np.asarray(rings, float)
    if closed:
        r = np.concatenate([r, r[:, :1]], 1)
    sx, sy = Face.size(mat)
    u = np.r_[0, np.cumsum(np.linalg.norm(np.diff(r[0][:, :2], axis=0), axis=1))]
    if closed:
        u *= max(1, round(u[-1] / sx)) * sx / u[-1]                     # whole repeats: no seam
    uv = np.stack([np.broadcast_to(u / sx, r.shape[:2]), -r[..., 2] / sy], -1)

    def corners(a):
        p, q, s, t = a[:-1, :-1], a[:-1, 1:], a[1:, 1:], a[1:, :-1]
        order = [p, s, q, p, t, s] if flip else [p, q, s, p, s, t]
        return np.stack(order, 2).reshape(-1, a.shape[-1])
    m.tris(mat, corners(r), corners(uv), colour, role)


def ring_at(points, z):
    return np.column_stack([points, np.full(len(points), float(z))])


def outline(shape):
    return np.array(shapely.geometry.polygon.orient(shape).exterior.coords)[:-1]


def ledge(m, mat, inner, outer, z0, z1, colour='#ffffff'):
    """A band round a tower, from one outline to a wider one."""
    loft(m, mat, [ring_at(inner, z0), ring_at(outer, z0)], tone(colour, 0.6))
    loft(m, mat, [ring_at(outer, z0), ring_at(outer, z1), ring_at(inner, z1)], colour)


def cap(m, points, z, colour='#a8a49c'):
    m.poly(ROOF, Polygon(points), z, colour, NOCOL)


def solid_tower(m, points, z0, z1):
    m.prism('plain', Polygon(points), z0, z1, roof='plain', role=COL)


def fins(m, points, z0, z1, every, deep, wide, colour):
    """Upright mullions on a straight-sided outline, about `every` metres."""
    for a, b in zip(points, np.roll(points, -1, 0)):
        F = Face(m, a, b)
        n = max(1, round(F.length / every))
        for i in range(n + 1):
            s = min(max(F.length * i / n, wide / 2), F.length - wide / 2)
            F.box('plain', s - wide / 2, s + wide / 2, z0, z1, 0, deep, colour, 'flr')


def mast(m, x, y, z, h, colour='#d8d8d2', r=0.5):
    m.tube('plain', [(x, y, z), (x, y, z + h * 0.45), (x, y, z + h * 0.46), (x, y, z + h)], [r, r * 0.8, r * 0.4, r * 0.12], 6, colour)


def plant_floor(m, points, z, h, colour='#8d918e'):
    """Louvred machine floor on top, set back."""
    p = outline(Polygon(points).buffer(-2.2))
    u = cell(*DOORS['louvre'])
    for a, b in zip(p, np.roll(p, -1, 0)):
        n = max(1, round(math.dist(a, b) / 4))
        for i in range(n):
            m.wall(DOOR, a + (b - a) * i / n, a + (b - a) * (i + 1) / n, z, z + h, u, colour, NOCOL)
    cap(m, p, z + h, '#8a8882')
    solid_tower(m, p, z, z + h)
    x, y = p.mean(0)
    rng = random.Random(int(x * 7 + y))
    for _ in range(3):
        ac_unit(m, x + rng.uniform(-5, 5), y + rng.uniform(-4, 4), z + h, 3, 2.4, 1.8)


def banded_tower(m, b, z, h, inset=(2, 2, 2, 2), radius=8, tint='#ffffff', band='#f4efe4', storey=3.9):
    """Rounded corners and a pale ledge at every floor."""
    x0, y0, x1, y1 = b.spot
    core = box(x0 + inset[0], y0 + inset[1], x1 - inset[2], y1 - inset[3])
    p = outline(core.buffer(-radius).buffer(radius, quad_segs=5))
    q = outline(core.buffer(-radius).buffer(radius + 0.75, quad_segs=5))
    n = int(h / storey)
    loft(m, CURTAIN, [ring_at(p, z), ring_at(p, z + n * storey)], tint)
    for k in range(n + 1):
        tall = 0.55 if k % 8 else 1.3
        ledge(m, STUCCO, p, q, z + k * storey - tall / 2, z + k * storey + tall / 2, band)
    top = z + n * storey
    cap(m, p, top + 0.65)
    solid_tower(m, p, z, top + 0.6)
    small = outline(core.buffer(-radius - 3).buffer(radius, quad_segs=5))
    loft(m, CURTAIN, [ring_at(small, top), ring_at(small, top + 7)], tone(tint, 0.8))
    wide = outline(core.buffer(-radius - 3).buffer(radius + 2.4, quad_segs=5))
    ledge(m, STUCCO, small, wide, top + 7, top + 7.9, band)
    cap(m, small, top + 7.9, '#d9d2c4')
    mast(m, *small.mean(0), top + 7.9, 15)
    return top + 8


def stacked_tower(m, b, z, parts):
    """Glass boxes piled up, each pushed aside. parts: (dx, dy, w, d, h, tint)."""
    x0, y0, x1, y1 = b.spot
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for i, (dx, dy, w, d, h, tint) in enumerate(parts):
        r = box(cx + dx - w / 2, cy + dy - d / 2, cx + dx + w / 2, cy + dy + d / 2)
        p, neck = outline(r), outline(r.buffer(-2.6, join_style='mitre'))
        loft(m, CURTAIN, [ring_at(neck, z), ring_at(neck, z + 3.2)], '#6a7276')
        for k in range(5):                                              # legs in the open floor
            for y in (cy + dy - d / 2 + 1, cy + dy + d / 2 - 1):
                m.box('plain', (cx + dx - w / 2 + 1 + k * (w - 2) / 4, y, z), (0.7, 0.7, 3.2), colour='#cfcac0', role=NOCOL, faces='nsew')
        z += 3.2
        ring = outline(r.buffer(0.35, join_style='mitre'))
        m.poly('plain', r, z + h, '#8f8b84', NOCOL)
        Mesh.prism(m, 'plain', r, z - 0.02, z, colour='#77736c', role=NOCOL, bottom=True)
        loft(m, CURTAIN, [ring_at(p, z), ring_at(p, z + h)], tint)
        ledge(m, 'plain', p, ring, z, z + 0.7, '#e8e4da')
        ledge(m, 'plain', p, ring, z + h - 0.5, z + h + 1.1, '#e8e4da')
        fins(m, p, z + 0.7, z + h - 0.5, 4.5 if i % 2 else 6.0, 0.35, 0.22, '#dcd8ce')
        solid_tower(m, p, z - 3.2, z + h)
        z += h
        if i + 1 < len(parts):                                          # a planted terrace on the free edge
            for k in range(4):
                m.box('plain', (cx + dx - w / 2 + 3 + k * (w - 6) / 3, cy + dy - d / 2 + 1.3, z), (2.6, 1.2, 1.1), colour='#6f8a48', role=NOCOL, faces='nsewt')
    plant_floor(m, p, z, 4.5)
    return z + 5


def bronze_tower(m, b, z, h, inset, tint='#c89868'):
    """A strict dark box with close mullions, from the sixties."""
    x0, y0, x1, y1 = b.spot
    r = box(x0 + inset[0], y0 + inset[1], x1 - inset[2], y1 - inset[3])
    p = outline(r)
    loft(m, CURTAIN, [ring_at(p, z), ring_at(p, z + h)], tint)
    fins(m, p, z, z + h, 2.0, 0.42, 0.20, '#5a4634')
    for k in (0.0, 0.34, 0.67, 1.0):                                    # louvred machine floors
        q = outline(r.buffer(0.46, join_style='mitre'))
        ledge(m, 'plain', p, q, z + (h - 4) * k, z + (h - 4) * k + 4, '#3a2f27')
    cap(m, p, z + h)
    solid_tower(m, p, z, z + h)
    plant_floor(m, p, z + h, 4, '#6b5a4a')
    return z + h + 4


def round_hotel(m, b, z, h, radius=16.5):
    """A drum of rooms with a balcony all round every floor and a lit crown."""
    x0, y0, x1, y1 = b.spot
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    a = np.linspace(0, math.tau, 19)[:-1]
    unit = np.column_stack([np.cos(a), np.sin(a)])
    glass, rim = unit * radius + (cx, cy), unit * (radius + 1.5) + (cx, cy)
    n = int(h / 3.3)
    loft(m, RIBBON, [ring_at(glass, z), ring_at(glass, z + n * 3.3)], '#e8d2b4')
    for k in range(n + 1):
        zk = z + k * 3.3
        ledge(m, STUCCO, glass, rim, zk - 0.18, zk + (0.18 if k < n else 1.0), '#f6ead6')
        if k < n:
            loft(m, STUCCO, [ring_at(rim, zk + 0.18), ring_at(rim, zk + 1.0)], '#d98a62' if k % 2 else '#f0dfc4')
            loft(m, STUCCO, [ring_at(rim * 1.0, zk + 0.18), ring_at(rim, zk + 1.0)], '#8d6248', flip=True)
    for i in range(0, 18, 2):                                           # ribs
        c, s = unit[i]
        m.box(STUCCO, (cx + c * (radius + 1.0), cy + s * (radius + 1.0), z), (1.6, 0.35, n * 3.3 + 5), math.degrees(a[i]), '#f6ead6', NOCOL, faces='nset')
    top = z + n * 3.3
    crown_ring, out = unit * (radius - 3) + (cx, cy), unit * (radius + 2.6) + (cx, cy)
    cap(m, glass, top + 0.1)
    loft(m, CURTAIN, [ring_at(crown_ring, top), ring_at(crown_ring, top + 5)], '#ffe2b0')
    ledge(m, STUCCO, crown_ring, out, top + 5, top + 5.8, '#f6ead6')
    cap(m, crown_ring, top + 5.8, '#d9cdb8')
    solid_tower(m, glass, z, top + 5.8)
    for k in range(4):                                                  # the hotel's name, all round
        t = math.radians(45 + 90 * k)
        x, y = cx + (radius + 2.0) * math.cos(t), cy + (radius + 2.0) * math.sin(t)
        F = Face(m, (x - 1.7 * math.sin(-t) * -1, y - 1.7 * math.cos(t)), (x - 1.7 * math.sin(t), y + 1.7 * math.cos(t)))
        F.rect(SIGN, 0, F.length, top - 14, top - 14 + F.length * 4, 0.4, blade_uv('HALCYON'))
    mast(m, cx, cy, top + 5.8, 9)
    return top + 6


def slab_tower(m, b, z, h, inset, colour='#e2d9c8', tint='#a8d8c8'):
    """A thin slab: glass on the long sides between bare concrete end walls."""
    x0, y0, x1, y1 = b.spot
    x0, y0, x1, y1 = x0 + inset[0], y0 + inset[1], x1 - inset[2], y1 - inset[3]
    end = 2.2
    for a, c in (((x0 + end, y0 + 0.8), (x1 - end, y0 + 0.8)), ((x1 - end, y1 - 0.8), (x0 + end, y1 - 0.8))):
        F = Face(m, a, c)
        F.rect(CURTAIN, 0, F.length, z, z + h, 0, None, tint)
        for k in range(int(h / 4) + 1):                                 # sun shades
            F.box('plain', 0, F.length, z + k * 4 - 0.14, z + k * 4 + 0.14, 0, 0.8, '#ece6d8', 'fud')
        for i in range(1, 4):
            s = F.length * i / 4
            F.box(CONCRETE, s - 0.35, s + 0.35, z, z + h, 0, 0.8, colour, 'flr')
    for x in (x0, x1 - end):
        m.box(CONCRETE, (x + end / 2, (y0 + y1) / 2, z), (end, y1 - y0, h + (9 if x == x0 else 4)), colour=colour, role=NOCOL)
    F = Face(m, (x0, y1), (x0, y0))                                     # a slot of windows down each end
    G = Face(m, (x1, y0), (x1, y1))
    for f in (F, G):
        mid = f.length / 2
        f.rect(RIBBON, mid - 1.5, mid + 1.5, z + 4, z + h - 4, 0.05, None, '#9fb4b4')
        for k in range(1, int(h / 12)):
            f.box(CONCRETE, mid - 1.7, mid + 1.7, z + k * 12 - 0.3, z + k * 12 + 0.3, 0, 0.35, colour, 'fud')
    r = box(x0, y0, x1, y1)
    cap(m, outline(r), z + h)
    solid_tower(m, outline(r), z, z + h)
    plant_floor(m, outline(r), z + h, 3.6)
    return z + h + 4


def wedge_tower(m, b, z, h, inset, tint='#b8e0ee'):
    """Glass leaning in as it rises, cut off at a slant."""
    x0, y0, x1, y1 = b.spot
    r = box(x0 + inset[0], y0 + inset[1], x1 - inset[2], y1 - inset[3])
    p = outline(r.buffer(-4, join_style='mitre').buffer(4, join_style='bevel'))
    p = outline(Polygon(p).segmentize(9))
    c = np.array([r.centroid.x, r.centroid.y])
    t = ((p - c) @ np.array([0.6, 0.8])) / 22                           # -1 .. 1 across the slant
    rings = []
    for f in np.linspace(0, 1, 9):
        k = 1 - 0.26 * f ** 1.7
        rings.append(np.column_stack([c + (p - c) * k, z + (h - 15 + 15 * t) * f]))
    loft(m, CURTAIN, rings, tint)
    for i in range(0, len(p), 1):                                       # bright edges
        path = np.array([ring[i] for ring in rings])
        away = (p[i] - c) / np.linalg.norm(p[i] - c) * 0.1
        m.tube('plain', path + np.r_[away, 0], 0.26, 4, '#eef2f0', caps=False)
    top = rings[-1]
    shape = Polygon(top[:, :2])
    m.poly(CURTAIN, shape, lambda x, y: z + h - 15 + 15 * ((np.column_stack([x, y]) - c) / 0.74 @ np.array([0.6, 0.8])) / 22, '#8fb4c4', NOCOL)
    solid_tower(m, p, z, z + h - 30)
    return z + h


def deco_spire(m, b, z):
    """Lantern, copper cap and needle for the setback tower."""
    x0, y0, x1, y1 = b.spot
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    S = {**b.S, 'cornice': 'deco'}
    for k, (w, h) in enumerate(((9.5, 7.0), (6.5, 5.5))):
        shape = box(cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2)
        ring = outline(shape)
        for a, c in zip(ring, np.roll(ring, -1, 0)):
            F = Face(m, a, c)
            upper(F, {**S, 'storey': h, 'bay': 2.2, 'pier': 0.4, 'sill': 0.8, 'head': 0.8, 'end': 0.7}, z, 1, b.rng)
        crown(m, shape, z + h, S)
        m.poly(ROOF, shape, z + h, '#8a8478', NOCOL)
        z += h
    r = 3.0
    a = np.linspace(0, math.tau, 9)[:-1] + math.pi / 8
    unit = np.column_stack([np.cos(a), np.sin(a)])
    rings = [ring_at(unit * r * k + (cx, cy), z + dz) for k, dz in ((1, 0.8), (0.82, 4), (0.5, 7.5), (0.16, 11))]
    loft(m, 'plain', rings, '#5a9484')
    mast(m, cx, cy, z + 10.5, 16, '#d8b660', 0.42)
    return z + 26


def meridian_tower(b):
    """The landmark: two glass sails either side of a dark slot, the city's
    meridian line, and a golden armillary sphere held between their tips."""
    m = Mesh()
    cx, cy, z0 = 300.0, 146.0, b.zb
    gap, wide, deep, lift = 2.4, 24.0, 22.0, 13.0
    t = np.linspace(-math.pi / 2, math.pi / 2, 15)
    curve = np.column_stack([gap + (wide - gap) * np.cos(t) ** 0.85, deep * np.sin(t)])
    gold, pearl = '#dcb45c', '#f2ede0'

    def sail(side, high, drop):
        base = curve * (1, 1) if side > 0 else (curve * (-1, 1))[::-1]
        rings = []
        for f in np.linspace(0, 1, 13):
            k = 1 - 0.24 * f ** 2
            p = np.column_stack([np.sign(base[:, 0]) * (gap + (np.abs(base[:, 0]) - gap) * k), base[:, 1] * k])
            zt = high - drop * (np.abs(p[:, 0]) - gap) / (wide - gap)
            rings.append(np.column_stack([p + (cx, cy), z0 + lift + (zt - lift) * f]))
        loft(m, CURTAIN, rings, '#c4ecf4' if side < 0 else '#a4d4e4')
        r = np.array(rings)
        for i in range(0, 15, 2):                                       # pearl ribs that sharpen the sails' edges
            a = max(0, min(13, i))
            n = np.array([r[0][min(i + 1, 14)][1] - r[0][max(i - 1, 0)][1], r[0][max(i - 1, 0)][0] - r[0][min(i + 1, 14)][0]])
            n /= np.linalg.norm(n)
            w = np.array([-n[1], n[0]]) * (0.28 if i not in (0, 14) else 0.5)
            o = n * (0.75 if i not in (0, 14) else 0.95)
            path = r[:, i]
            for q0, q1 in zip(path[:-1], path[1:]):
                for u, v in ((o - w, o + w), (-w, o - w), (o + w, w)):
                    m.quad('plain', (*(q0[:2] + u), q0[2]), (*(q0[:2] + v), q0[2]), (*(q1[:2] + v), q1[2]), (*(q1[:2] + u), q1[2]), None,
                           pearl, NOCOL)
            foot = path[0][:2] + n * 0.1                                # each rib lands as a column
            m.box(STONE, (*foot, z0 - 1), (1.3, 1.3, lift + 1), math.degrees(math.atan2(n[1], n[0])), '#efe6d2', NOCOL, faces='nsew', grade=(.8, 1))
        shape = Polygon(r[-1][:, :2])
        slope = lambda x, y: z0 + high - drop * (np.abs(x - cx) - gap) / (wide - gap)
        m.poly(CURTAIN, shape, slope, '#86b4c2', NOCOL)
        for k in (0.36, 0.68):                                          # sky gardens: a deep pearl belt
            f = k * 12
            j = int(f)
            ring = r[j]
            out = ring.copy()
            out[:, :2] = (cx, cy) + (ring[:, :2] - (cx, cy)) * 1.045
            up = np.array([0, 0, 2.6])
            loft(m, 'plain', [ring, out], tone(pearl, 0.6), False)
            loft(m, 'plain', [out, out + up, ring + up], pearl, False)
        flat = rings[0][:, :2]
        Mesh.prism(m, 'plain', Polygon(flat), z0 + lift - 0.05, z0 + lift, colour='#b8ac94', role=NOCOL, bottom=True)
        lobby = (cx, cy) + (flat - (cx, cy)) * 0.80
        for a, c in zip(lobby[:-1], lobby[1:]):
            F = Face(m, a, c)
            F.rect(SHOP, 0, F.length, z0, z0 + 5, 0, shop_uv('lobby'))
            F.rect(CURTAIN, 0, F.length, z0 + 5, z0 + lift, 0, None, '#ffe6bc')
            F.box('plain', 0, F.length, z0 + 4.8, z0 + 5.3, 0, 0.3, gold, 'fud')
            F.box('plain', 0, 0.16, z0, z0 + lift, 0, 0.16, '#3a4044', 'flr')
        m.prism('plain', Polygon(lobby), z0 - 1, z0 + lift, role=COL)
        m.prism('plain', Polygon(flat), z0 + lift, z0 + high - drop, roof='plain', bottom=True, role=COL)
        # inner faces of the slot
        for q0, q1 in (((0, -1), (0, 1)),):
            lo, hi = r[0][[0, 14]], r[-1][[0, 14]]
            m.quad('plain', lo[1], lo[0], hi[0], hi[1], None, '#2c3438', NOCOL)

    sail(-1, 192.0, 34.0)
    sail(1, 172.0, 30.0)
    # the dark core in the slot, with golden rungs
    for y, d in ((cy - deep + 5, 1), (cy + deep - 5, -1)):
        F = Face(m, (cx - gap, y), (cx + gap, y)) if d > 0 else Face(m, (cx + gap, y), (cx - gap, y))
        F.rect('plain', 0, F.length, z0, z0 + 178, 0, None, '#2a3034')
        F.box('plain', gap - 0.35, gap + 0.35, z0 + 5, z0 + 178, 0, 0.5, gold, 'flr')
        for k in range(15):
            F.box('plain', 0, F.length, z0 + 13 + k * 11, z0 + 13.6 + k * 11, 0, 1.6, gold, 'fud')
    m.box('plain', (cx, cy, z0 + 170), (gap * 2, 18, 10), colour='#39424a', role=NOCOL)
    # armillary sphere
    top, r = z0 + 197, 11.5
    m.tube('plain', [(cx, cy, z0 + 178), (cx, cy, top + r + 6)], [0.7, 0.12], 6, gold)
    a = np.linspace(0, math.tau, 33)
    for u, v in (((1, 0, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1)), ((1, 0, 0.42), (0, 1, 0))):
        u, v = np.array(u) / np.linalg.norm(u), np.array(v, float)
        m.tube('plain', np.array([cx, cy, top]) + r * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v), 0.62, 5, gold, caps=False)
    ball(m, cx, cy, top, 3.4, '#f0cc78')
    # entrance: doors, canopy and the name
    y = cy - deep * 0.80 + 0.6
    F = Face(m, (cx - 9, y - 1.6), (cx + 9, y - 1.6))
    F.box('plain', 4, 14, z0 - 0.5, z0 + 4.6, -4, 0, '#2f373b', 'flr')
    for k in range(4):
        s = 4.4 + k * 2.35
        F.box('plain', s, s + 2.2, z0, z0 + 2.9, 0, 0.12, '#c9a254', 'fulr')
        door(F, s + 0.1, s + 2.1, z0, 'brass', 0.15, 2.7)
    F.rect(SHOP, 4.3, 13.7, z0 + 3, z0 + 4.5, 0.05, shop_uv('lobby'))
    F.box('plain', 0, 18, z0 + 4.6, z0 + 5.2, -4, 5.0, pearl, 'fudlr')
    F.box('plain', 3.9, 14.1, z0 + 5.2, z0 + 6.6, 4.6, 4.8, '#2a3238', 'fudlr')
    F.rect(SIGN, 4.0, 14.0, z0 + 5.27, z0 + 6.52, 4.84, sign_uv(23))
    for s in (1, 17):
        F.box('plain', s - 0.2, s + 0.2, z0 - 0.5, z0 + 4.6, 4.2, 4.6, gold, 'flr')
    m.box('plain', (cx, y + 0.4, z0 - 1), (10, 4, 5.6), role=COL)
    b.lights = [((cx, y - 4, z0 + 4.2), '#ffdca0', 12)]
    plaza_of_tower(m, cx, z0, gold)
    b.roof = z0 + 214
    return m


def ball(m, x, y, z, r, colour, sides=10):
    e, a = np.linspace(-1.5, 1.5, 7), np.linspace(0, math.tau, sides + 1)[:-1]
    rings = [np.column_stack([x + r * math.cos(t) * np.cos(a), y + r * math.cos(t) * np.sin(a), np.full(sides, z + r * math.sin(t))]) for t in e]
    for i, (p, q) in enumerate(zip(rings, rings[1:])):
        loft(m, 'plain', [p, q], tone(colour, 0.72 + 0.07 * i))


def plaza_of_tower(m, cx, z0, gold):
    """South of the landmark: a pool with a small sphere, planters and benches."""
    for s in (-1, 1):
        x = cx + s * 27
        planter(m, x, 94, z0, 26, 4.0, trees=False)
        planter(m, cx + s * 45, 112, z0, 5, 24, trees=False)
        for k in range(3):
            bench(m, x - 8 + 8 * k, 98.2, z0, 0)
        for k in range(3):                                              # flagpoles
            fx = cx + s * (12 + 3.5 * k)
            m.box('plain', (fx, 90.5, z0), (0.12, 0.12, 9), colour='#e8e8e2', role=NOCOL, faces='nsew')
            Face(m, (fx + 0.06, 90.5), (fx + 2.1, 90.5)).both('plain', 0, 2.0, z0 + 7.4, z0 + 8.8, 0, (0, 0, 1, 1), ('#d9643c', '#f0e6d0', '#2f7f8c')[k])
    m.box(STONE, (cx, 101, z0 - 0.3), (17, 9, 0.85), colour='#cfc4ae', role='solid', faces='nsewt')
    m.box('plain', (cx, 101, z0 + 0.5), (15.6, 7.6, 0.10), colour='#3f93a6', role=NOCOL, faces='t')
    m.box(STONE, (cx, 101, z0 + 0.5), (2.2, 2.2, 0.9), colour='#efe6d2', role=NOCOL, faces='nsewt')
    a = np.linspace(0, math.tau, 21)
    for u, v in (((1, 0, 0), (0, 0, 1)), ((0, 1, 0), (0, 0, 1)), ((1, 0, 0.4), (0, 1, 0))):
        u, v = np.array(u) / np.linalg.norm(u), np.array(v, float)
        m.tube('plain', np.array([cx, 101, z0 + 3.0]) + 1.6 * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v), 0.09, 4, gold, caps=False)
    ball(m, cx, 101, z0 + 3.0, 0.5, gold, 8)


def planter(m, x, y, z, w, d, trees=True, turn=0):
    m.box(CONCRETE, (x, y, z - 0.3), (w, d, 0.85), turn, '#d8cdb8', faces='nsewt')
    rng = random.Random(int(x * 3 + y * 5))
    r = np.array([[math.cos(math.radians(turn)), -math.sin(math.radians(turn))], [math.sin(math.radians(turn)), math.cos(math.radians(turn))]])
    n = max(1, round(max(w, d) / 1.6))
    for k in range(n):                                                  # clipped shrubs of uneven height
        t = (k + 0.5) / n - 0.5
        o = r @ ((t * (w - 0.6), 0) if w > d else (0, t * (d - 0.6)))
        size = ((w - 0.5) / n, d - 0.6) if w > d else (w - 0.6, (d - 0.5) / n)
        h = rng.uniform(0.35, 0.95)
        m.box('plain', (x + o[0], y + o[1], z + 0.5), (size[0] * 0.95, size[1] * 0.95, h), turn, tone(rng.choice(('#5d7a38', '#6f8c44', '#4c6a34', '#8a9a4c')), 1), NOCOL,
              faces='nsewt', grade=(0.55, 1))


def bench(m, x, y, z, turn):
    m.box(DOOR, (x, y, z + 0.38), (2.0, 0.5, 0.1), turn, faces='', role=NOCOL)
    m.box('plain', (x, y, z + 0.40), (2.0, 0.52, 0.09), turn, '#a87848', NOCOL)
    m.box('plain', (x, y, z), (1.6, 0.3, 0.4), turn, '#4c4a46', NOCOL, faces='nsew')
    m.box('plain', (x, y, z), (2.0, 0.5, 0.48), turn, role=COL)


def building_site(b):
    """A tower half built: bare floors, columns, a core, the first glass, a
    crane, a hoist, and a hoarding with a gate towards Harbor Avenue."""
    m = Mesh()
    x0, y0, x1, y1 = b.spot
    z0, storey, n, glazed = b.zb, 3.9, 23, 8
    w0, s0, e0, n0 = x0 + 9, y0 + 8, x1 - 9, y1 - 6
    r = box(w0, s0, e0, n0)
    top = z0 + n * storey
    cols = [(x, y) for x in np.linspace(w0 + 1, e0 - 1, 5) for y in np.linspace(s0 + 1, n0 - 1, 4)]
    for k in range(1, n + 1):
        z = z0 + k * storey
        grown = r if k > glazed else r.buffer(-0.3, join_style='mitre')
        m.prism(CONCRETE, grown, z - 0.35, z, roof=CONCRETE, colour='#d2cabb', roof_colour='#c4bcae', role=NOCOL, bottom=True)
        if k > glazed:
            tall = storey if k < n else 1.6
            for x, y in cols:
                m.box(CONCRETE, (x, y, z), (0.8, 0.8, tall - 0.35), colour='#bdb5a6', role=NOCOL, faces='nsew')
            for a, c in zip(outline(r), np.roll(outline(r), -1, 0)):
                F = Face(m, a, c)
                if k % 5 == 1 and k < n:                                # safety nets on some floors
                    F.both(CUT, 0, F.length, z, z + storey - 0.4, 0.25, cut_uv('net', F.length, 8), '#ffffff')
                else:
                    F.both(CUT, 0, F.length, z, z + 1.0, -0.1, cut_uv('rail', F.length, 9.0), '#e0a040')
    m.box(CONCRETE, ((w0 + e0) / 2, (s0 + n0) / 2, z0), (9, 8, top - z0 + 6), colour='#c9c1b2', role=NOCOL)
    p = outline(r)
    loft(m, CURTAIN, [ring_at(p, z0 + 4.5), ring_at(p, z0 + glazed * storey)], '#bfe6dc')
    fins(m, p, z0 + 4.5, z0 + glazed * storey, 4.0, 0.3, 0.2, '#e8e8e2')
    for x, y in cols:
        m.box(CONCRETE, (x, y, z0 - 0.5), (0.9, 0.9, 5), colour='#bdb5a6')
    solid_tower(m, p, z0 + storey, top)
    # hoist on the west side
    m.box('plain', (w0 - 1.2, y0 + 22, z0), (1.8, 2.4, top - z0 - 6), colour='#e0a23a', role=NOCOL, faces='')
    F = Face(m, (w0 - 1.6, y0 + 24), (w0 - 1.6, y0 + 20))
    for s in (0.3, 3.7):
        F.across(CUT, s, -0.9, 0.5, z0, top - 4, (0, .1, 1, .2), '#e0a23a')
    lattice(m, (w0 - 1.2, y0 + 22), z0, top - 4, 1.6, '#e0a23a')
    m.box(DOOR, (w0 - 2.8, y0 + 22, z0 + 30), (1.5, 2.6, 2.6), colour='#e0a23a', role=NOCOL)
    crane(m, w0 - 3.6, n0 + 1.0, z0, top - z0 + 20, 200)
    # hoarding, 2.4 m high, open at the gate in the east
    ring = outline(box(x0, y0, x1, y1))
    u = cell(*DOORS['hoarding'])
    for i, (a, c) in enumerate(zip(ring, np.roll(ring, -1, 0))):
        F = Face(m, a, c)
        stretches = [(0, F.length)] if i != 1 else [(0, F.length * 0.42), (F.length * 0.42 + 7, F.length)]
        for q0, q1 in stretches:
            k = max(1, round((q1 - q0) / 4.8))
            for j in range(k):
                a0, a1 = q0 + (q1 - q0) * j / k, q0 + (q1 - q0) * (j + 1) / k
                g = min(F.ground(a0), F.ground(a1)) - 0.1
                F.rect(DOOR, a0, a1, g, g + 2.5, -0.05, u)
                F.box('plain', a0, a1, g + 2.5, g + 2.6, -0.2, 0.0, '#d8d2c4', 'fu')
                F.m.quad('plain', F.at(a1, g, -0.2), F.at(a0, g, -0.2), F.at(a0, g + 2.6, -0.2), F.at(a1, g + 2.6, -0.2), None, '#8f7a58', NOCOL)
            x, y = F.xy((q0 + q1) / 2, -0.12)
            m.box('plain', (x, y, b.low - 0.5), (q1 - q0, 0.3, 3.4 + b.zb - b.low), F.turn, role=COL)
    rng = b.rng
    for k in range(3):                                                  # site huts and stacks
        m.box(DOOR, (x0 + 3.2, y0 + 8 + k * 7.0, z0 - 0.1), (2.5, 6.0, 2.6), colour=('#e8e4da', '#9fc0c8', '#e8c06a')[k], faces='')
        m.box('plain', (x0 + 3.2, y0 + 8 + k * 7.0, z0 - 0.3), (2.5, 6.0, 2.8), colour=('#e8e4da', '#6f98a4', '#d9a23c')[k], faces='nsewt', role='solid')
        F = Face(m, (x0 + 4.45, y0 + 5.6 + k * 7), (x0 + 4.45, y0 + 10.4 + k * 7))
        door(F, 0.4, 1.4, z0 - 0.1, 'steel', 0.03, 2.1)
        F.rect(WINDOW, 2.2, 3.8, z0 + 0.9, z0 + 1.9, 0.03, window_uv('blinds', k))
    for k in range(6):
        x, y = rng.uniform(w0, e0), y0 + rng.uniform(2, 5)
        m.box(DOOR, (x, y, z0 - 0.1), (2.4, 1.2, 0.8), rng.uniform(-10, 10), '#e6d4b4', NOCOL, faces='')
        for j in range(4):
            m.box('plain', (x, y, z0 + 0.18 * j), (3.4 - 0.2 * j, 1.1, 0.14), rng.uniform(-4, 4), ('#c49a62', '#9aa0a0')[k % 2], NOCOL, faces='nsewt')
    b.roof = top + 6
    return m


def lattice(m, at, z0, z1, w, colour):
    """An open steel mast, seen from all sides."""
    x, y = at
    r = w / 2
    ring = [(x - r, y - r), (x + r, y - r), (x + r, y + r), (x - r, y + r)]
    _, v0, _, v1 = cut_uv('lattice')
    n = (z1 - z0) / (w * 10.6)
    for i in range(4):
        a, b = ring[i], ring[(i + 1) % 4]
        p = [(*b, z0), (*b, z1), (*a, z1), (*a, z0)]
        m.quad(CUT, *p, (0, v0, n, v1), colour, NOCOL)
        m.quad(CUT, *p[::-1], (0, v1, n, v0), colour, NOCOL)


def crane(m, x, y, z, h, turn):
    """Tower crane: mast, cab, jib with trolley and hook, counterweight."""
    yellow = '#f0b428'
    lattice(m, (x, y), z, z + h, 2.0, yellow)
    m.box('plain', (x, y, z + h), (2.6, 2.6, 1.6), turn, '#d89a20', NOCOL)
    d = rot(turn)

    def at(s, up):
        return (x + d[0] * s, y + d[1] * s, z + h + up)
    _, v0, _, v1 = cut_uv('lattice')
    for s0, s1 in ((1, 46), (-1, -15)):                                 # jib and counter jib, triangular section
        for o in (-0.8, 0.8):
            a, b = np.array(at(s0, 1.4)), np.array(at(s1, 1.4))
            side = np.array([-d[1] * o, d[0] * o, 0])
            up = np.array([0, 0, 1.8])
            p = [a + side, b + side, b + up, a + up]
            uv = (0, v0, abs(s1 - s0) / 19, v1)
            m.quad(CUT, *p, uv, yellow, NOCOL)
            m.quad(CUT, p[1], p[0], p[3], p[2], uv, yellow, NOCOL)
    m.tube('plain', [at(0, 1), at(0, 9)], [0.8, 0.25], 4, yellow)
    for s in (30, -13):
        m.tube('plain', [at(0, 8.8), at(s, 3.0)], 0.09, 3, '#5a564e')
    m.box(CONCRETE, at(-13, -0.6), (3.2, 2.2, 2.6), turn, '#b8b0a0', NOCOL)
    m.box(WINDOW, at(2.2, -0.9), (1.8, 1.6, 2.0), turn, '#ffffff', NOCOL, faces='')
    m.box('plain', at(2.2, -0.9), (1.8, 1.6, 2.0), turn, '#e8e4d8', NOCOL)
    hook = at(27, 1.2)
    m.box('plain', hook, (1.6, 1.2, 0.5), turn, '#5a564e', NOCOL)
    m.box('plain', (hook[0], hook[1], hook[2] - 26), (0.08, 0.08, 26), turn, '#3a3834', NOCOL, faces='nsew')
    m.box('plain', (hook[0], hook[1], hook[2] - 27.2), (0.7, 0.4, 1.3), turn, '#c8432c', NOCOL)


def rot(turn):
    return math.cos(math.radians(turn)), math.sin(math.radians(turn))


# --- Special buildings ---------------------------------------------------------------------------

def cinema(b):
    """The Vesper: a deco picture house with a lit marquee over the pavement
    line's inside, a tall fin and blank walls towards the alley."""
    m, S, rng = Mesh(), b.S, b.rng
    x0, y0, x1, y1 = b.spot
    z0, roof_z = b.low - 0.8, b.zb + 14
    front = x1 - 3.2                                                    # doors stand back under the marquee
    body = box(x0, y0, front, y1)
    ring = outline(body)
    teal, cream, red = '#2f6f74', '#f4e6c8', '#b8402f'
    for a, c in zip(ring, np.roll(ring, -1, 0)):
        F = Face(m, a, c)
        if F.n[0] > 0.8:
            continue
        F.rect(STUCCO, 0, F.length, z0, roof_z, 0, None, '#dcb48c', (0.8, 1.0))
        F.box(STUCCO, 0, F.length, roof_z - 3.4, roof_z - 2.9, 0, 0.18, teal, 'fud')
        for s0, s1 in bays(F.length, 6, 0.6):
            F.box(STUCCO, s0 - 0.35, s0 + 0.35, z0, roof_z - 0.6, 0, 0.32, '#e6c39c', 'fulr', grade=(0.75, 1))
    F = Face(m, (x0 + 4, y0), (front - 4, y0))
    g = F.ground(5)
    for s in (3.0, 14.0):
        F.box('plain', s, s + 2.4, g - 0.2, g + 2.5, 0, 0.12, '#4a4844', 'fulr')
        door(F, s + 0.15, s + 2.25, g, 'red', 0.15, 2.3)
    F.rect(CUT, 6, 12, g + 0.5, g + 3.5, 0.03, cut_uv('tag1'))
    # front above the marquee: ribbed plaster stepping up to the fin
    F = Face(m, (x1, y0), (x1, y1))
    L, mid = F.length, F.length / 2
    z = b.zb
    F.box(STUCCO, 0, L, z + 4.4, roof_z, -3.2, 0, cream, 'fudlr')
    for k in range(13):
        s = 1.4 + k * (L - 2.8) / 12
        up = 1.0 + 3.6 * (1 - abs(s - mid) / mid)
        F.box(STUCCO, s - 0.55, s + 0.55, z + 6.4, roof_z + up, -0.4, 0.34, cream if k % 2 else '#e8a878', 'fulr')
        F.m.quad(STUCCO, F.at(s + .55, roof_z, -.4), F.at(s - .55, roof_z, -.4), F.at(s - .55, roof_z + up, -.4), F.at(s + .55, roof_z + up, -.4), None, cream, NOCOL)
    F.box(STUCCO, mid - 1.5, mid + 1.5, z + 6.0, roof_z + 9, -1.2, 1.3, teal, 'fulr')
    F.m.quad(STUCCO, F.at(mid + 1.5, roof_z, -1.2), F.at(mid - 1.5, roof_z, -1.2), F.at(mid - 1.5, roof_z + 9, -1.2), F.at(mid + 1.5, roof_z + 9, -1.2), None, teal, NOCOL)
    for o in (-1.56, 1.56):                                             # the name down both flanks, and gold edges
        F.box('plain', mid + o - 0.12, mid + o + 0.12, z + 6.0, roof_z + 9.6, 1.0, 1.5, '#e8b850', 'fulr')
    F.across(SIGN, mid - 1.72, -1.2 + 0.1, 1.2, z + 8.0, z + 8.0 + 9.2 + 4, blade_uv('VESPER'))
    F.across(SIGN, mid + 1.72, -1.2 + 0.1, 1.2, z + 8.0, z + 8.0 + 9.2 + 4, blade_uv('VESPER'))
    F.rect(SIGN, mid - 1.25, mid + 1.25, z + 11.6, z + 21.6, 1.34, blade_uv('VESPER'))
    # the marquee, kept inside the plot's edge plus a little
    s0, s1 = 3.0, L - 3.0
    F.box('plain', s0, s1, z + 4.0, z + 6.0, -3.2, 1.9, red, 'fudlr')
    for q0, q1 in ((s0 + 0.4, mid - 0.15), (mid + 0.15, s1 - 0.4)):
        tall = (q1 - q0) / 8
        F.rect(SIGN, q0, q1, z + 5 - tall / 2, z + 5 + tall / 2, 1.95, sign_uv(20))
    for q in np.linspace(s0 + 0.3, s1 - 0.3, 26):                       # bulbs
        F.rect('plain', q - 0.09, q + 0.09, z + 5.76, z + 5.94, 1.94, None, '#fff0b8')
        F.rect('plain', q - 0.09, q + 0.09, z + 4.06, z + 4.24, 1.94, None, '#fff0b8')
    # foyer
    G = F.moved(-3.2)
    G.rect(STONE, 0, L, z0, z + 4.4, 0, None, '#c9b89a')
    for k in range(4):
        s = mid - 6 + k * 3.1
        gz = G.ground(s)
        G.box('plain', s, s + 2.6, gz - 0.1, gz + 2.75, 0, 0.1, '#8a6a34', 'fulr')
        door(G, s + 0.12, s + 2.48, gz, 'brass', 0.13, 2.6)
    for s in (2.2, 4.6, L - 6.4, L - 4.0):                              # poster cases
        gz = G.ground(s)
        G.box('plain', s, s + 1.7, gz + 0.8, gz + 3.0, 0, 0.12, '#e8b850', 'fudlr')
        G.rect(SIGN, s + 0.12, s + 1.58, gz + 0.92, gz + 2.88, 0.15, cell(512 + 256 * (int(s) % 2), 768, 256, 256))
    for s, a, c in ((0, -3.2, 0), (L, 0, -3.2)):
        m.quad(STUCCO, F.at(s, z0, a), F.at(s, z0, c), F.at(s, z + 4.4, c), F.at(s, z + 4.4, a), None, cream, NOCOL)
        m.quad(STUCCO, F.at(s, z0, c), F.at(s, z0, a), F.at(s, z + 4.4, a), F.at(s, z + 4.4, c), None, tone(cream, .8), NOCOL)
    g0, g1 = F.ground(0) + 0.04, F.ground(L) + 0.04
    m.quad(STONE, F.at(0, g0, 0), F.at(L, g1, 0), F.at(L, g1, -3.2), F.at(0, g0, -3.2), None, '#c97a5c', NOCOL)
    m.poly(ROOF, b.shape, roof_z + 0.02, '#a8a49c', NOCOL)
    crown(m, body, roof_z, S)
    roof_things(m, body, roof_z, rng, S)
    m.prism('plain', body, z0, roof_z, roof='plain', role=COL)
    m.prism('plain', box(front, y0, x1, y1), z + 4.2, roof_z, roof='plain', bottom=True, role=COL)
    b.lights = [((x1 - 0.6, (y0 + y1) / 2 - 5, z + 3.6), '#ffcf8a', 12), ((x1 - 0.6, (y0 + y1) / 2 + 5, z + 3.6), '#ffcf8a', 12)]
    b.roof = roof_z + 9
    return m


def mall_roof(m, b):
    """Linden Galleria: a glass vault down the middle and a tall portal."""
    x0, y0, x1, y1 = b.spot
    z, cx, r = b.first_roof(), (x0 + x1) / 2, 8.0
    a = np.linspace(0, math.pi, 9)
    for i in range(8):
        p, q = (cx + r * math.cos(a[i]), z + 0.6 + 5 * math.sin(a[i])), (cx + r * math.cos(a[i + 1]), z + 0.6 + 5 * math.sin(a[i + 1]))
        m.quad(CURTAIN, (p[0], y0 + 4, p[1]), (p[0], y1 - 4, p[1]), (q[0], y1 - 4, q[1]), (q[0], y0 + 4, q[1]), None, '#d0f0ea', NOCOL)
    for y in np.linspace(y0 + 4, y1 - 4, 9):                            # white ribs
        for i in range(8):
            p, q = a[i], a[i + 1]
            m.box('plain', (cx + (r + .1) * (math.cos(p) + math.cos(q)) / 2, y, z + 0.5 + 5 * (math.sin(p) + math.sin(q)) / 2),
                  (abs(math.cos(p) - math.cos(q)) * r + 0.3, 0.3, 0.45 + 4.4 * abs(math.sin(p) - math.sin(q))), colour='#f4efe4', role=NOCOL, faces='nswet')
    ends = Polygon([(r + r * math.cos(t), z + 5 * math.sin(t)) for t in a])
    for F in (Face(m, (cx - r, y0 + 4), (cx + r, y0 + 4)), Face(m, (cx + r, y1 - 4), (cx - r, y1 - 4))):
        F.panel(CURTAIN, ends, 0, '#ffe8c0')
    F = Face(m, (x0, y1), (x0, y0))                                     # portal on Linden Street
    mid = F.length / 2
    zb = F.ground(mid)
    zt = b.first_roof()
    for s in (mid - 7, mid + 7):
        F.box(STONE, s - 0.8, s + 0.8, zb - 0.6, zt + 3.4, -0.5, 0.5, '#d98f5c', 'fulr')
    F.box(STONE, mid - 7.8, mid + 7.8, zt - 0.6, zt + 3.4, -0.6, 0.62, '#d98f5c', 'fudlr')
    m.quad(STONE, F.at(mid + 7.8, zt, -.6), F.at(mid - 7.8, zt, -.6), F.at(mid - 7.8, zt + 3.4, -.6), F.at(mid + 7.8, zt + 3.4, -.6), None, '#d98f5c', NOCOL)
    F.rect(SIGN, mid - 6.4, mid + 6.4, zt + 0.6, zt + 2.2, 0.66, sign_uv(21))
    F.rect(CURTAIN, mid - 6.2, mid + 6.2, b.z1 + 0.2, zt - 0.6, 0.2, None, '#ffe0ac')
    for k in range(5):
        s = mid - 6.2 + k * 3.1
        F.box('plain', s - 0.08, s + 0.08, b.z1, zt - 0.6, 0.2, 0.36, '#f4efe4', 'flr')


def club_front(m, b):
    """Nightjar: forecourt with a red carpet, ropes, a canopy and big letters."""
    x0, y0, x1, y1 = b.spot
    pink, night = '#e8578a', '#2b2336'
    F = Face(m, (x1, y0), (x1, y1))
    mid = F.length / 2
    z = b.zb
    F.box('plain', mid - 3.2, mid + 3.2, b.low - .3, z + 4.4, 0, 0.35, night, 'fulr')
    door(F, mid - 1.05, mid + 1.05, F.ground(mid), 'brass', 0.40, 2.6)
    F.box('plain', mid - 3.4, mid + 3.4, z + 3.0, z + 3.5, 0.3, 5.2, night, 'fudlr')
    F.box('plain', mid - 3.45, mid + 3.45, z + 3.18, z + 3.32, 5.2, 5.26, pink, 'f')
    for s in (mid - 3.1, mid + 3.1):
        F.box('plain', s - 0.08, s + 0.08, b.low - .3, z + 3.0, 4.9, 5.06, '#d8b050', 'flr')
        F.box('plain', s - 0.06, s + 0.06, z + 3.5, b.first_roof() + 1.4, 0.35, 0.5, pink, 'flr')
    F.rect(SIGN, mid - 6, mid + 6, z + 5.4, z + 6.9, 0.42, sign_uv(22))
    F.box('plain', mid - 6.1, mid + 6.1, z + 5.3, z + 7.0, 0.05, 0.39, pink, 'fudlr')
    steps = 4
    for k in range(steps):
        a, c = 0.4 + 5.6 * k / steps, 0.4 + 5.6 * (k + 1) / steps
        ga, gc = F.ground(mid, a) + 0.075, F.ground(mid, c) + 0.075
        m.quad('plain', F.at(mid - 1.2, gc, c), F.at(mid + 1.2, gc, c), F.at(mid + 1.2, ga, a), F.at(mid - 1.2, ga, a), None, '#b3202c', NOCOL)
    for s in (mid - 1.6, mid + 1.6):
        for k in range(4):
            o = 0.9 + 1.55 * k
            g = F.ground(s, o)
            F.box('plain', s - 0.05, s + 0.05, g, g + 1.0, o - 0.05, o + 0.05, '#e0b84c', 'fulr')
            if k < 3:
                m.tube('plain', [F.at(s, g + 0.9, o), F.at(s, g + 0.66, o + 0.77), F.at(s, g + 0.9, o + 1.55)], 0.045, 4, '#a01c30')
    for s in (mid - 6.5, mid + 6.5):
        x, y = F.xy(s, 3.6)
        planter(m, x, y, F.ground(s, 3.6), 1.6, 4.0)
    b.lights = [(F.at(mid, z + 2.8, 3), '#ff7fb0', 12)]


def parking_deck(m, b):
    """A sign for the car park and the barrier at its way in."""
    x0, y0, x1, _ = b.spot
    F = Face(m, (x0, y0), (x1, y0))
    s, g = 8.0, F.ground(8.0)
    F.box('plain', s - 3.4, s + 3.4, g - 0.3, b.z1 - 0.2, 0.0, 0.25, '#2f62a8', 'fulr')
    F.rect('plain', s - 3.0, s + 3.0, g + 0.02, b.z1 - 1.0, 0.29, None, '#25282a', (0.5, 1.2))
    F.rect(DOOR, s - 3.0, s + 3.0, b.z1 - 2.0, b.z1 - 1.0, 0.33, cell(*DOORS['shutter']))
    blade(F, s + 3.6, b.z1 + 0.6, 'PARKING', 9, 0.35)


# --- Open places -------------------------------------------------------------------------------------

def cafe_table(m, x, y, z, colour, rng, shade=True):
    m.box('plain', (x, y, z), (0.1, 0.1, 0.72), colour='#4a4742', role=NOCOL, faces='nsew')
    m.box('plain', (x, y, z + 0.72), (0.85, 0.85, 0.05), 45, '#efe6d4', NOCOL)
    for k in range(rng.randint(2, 4)):
        t = k * 90 + rng.uniform(-15, 15)
        c, s = rot(t)
        m.box('plain', (x + c * 0.85, y + s * 0.85, z), (0.42, 0.42, 0.45), t, '#8a5f3a', NOCOL, faces='nsewt')
        m.box('plain', (x + c * 1.05, y + s * 1.05, z + 0.45), (0.05, 0.42, 0.45), t, '#8a5f3a', NOCOL, faces='nsewt')
    if shade:
        m.box('plain', (x, y, z + 0.75), (0.06, 0.06, 1.75), colour='#efe6d4', role=NOCOL, faces='nsew')
        a = np.linspace(0, math.tau, 9)
        for i in range(8):
            p = [(x + 1.6 * math.cos(a[i]), y + 1.6 * math.sin(a[i]), z + 2.15), (x + 1.6 * math.cos(a[i + 1]), y + 1.6 * math.sin(a[i + 1]), z + 2.15), (x, y, z + 2.7)]
            c = colour if i % 2 else '#f4ecd8'
            m.tris('plain', p, np.zeros((3, 2)), c, NOCOL)
            m.tris('plain', [(u, v, w - 0.05) for u, v, w in p[::-1]], np.zeros((3, 2)), tone(c, 0.6), NOCOL)
    m.box('plain', (x, y, z), (0.8, 0.8, 0.75), role=COL)


def fountain_court(m):
    """Pocket plaza in Midtown: a tiled fountain among cafe tables."""
    rng = random.Random(5)
    area = FOUNTAIN
    m.poly(STONE, area, lambda x, y: plan.height(x, y) + 0.215, '#d9a98a', NOCOL, cell=6)
    cx, cy = -248.0, 13.5
    z = ground(cx, cy)
    a = np.linspace(0, math.tau, 17)[:-1]
    unit = np.column_stack([np.cos(a), np.sin(a)])
    for r0, r1, lo, hi, c in ((4.6, 5.2, -0.4, 0.55, '#e9dcc0'), (1.5, 1.8, 0.4, 1.7, '#e9dcc0')):
        p, q = unit * r1 + (cx, cy), unit * r0 + (cx, cy)
        loft(m, STONE, [ring_at(p, z + lo), ring_at(p, z + hi), ring_at(q, z + hi), ring_at(q, z + hi - 0.35)], c, role='solid')
        m.poly('plain', Polygon(q), z + hi - 0.15, '#3f9fae', NOCOL)
    m.tube(STONE, [(cx, cy, z + 1.4), (cx, cy, z + 2.6), (cx, cy, z + 2.9), (cx, cy, z + 3.3)], [0.35, 0.25, 0.7, 0.1], 8, '#e9dcc0')
    colours = ('#d9583b', '#2f7f7a', '#e0a83a')
    for i in range(12):
        x, y = (-280 + (i % 6) * 4.2, 4.5 + (i // 6) * 17) if i < 12 else (0, 0)
        cafe_table(m, x + rng.uniform(-.6, .6), y + rng.uniform(-.6, .6), ground(x, y), colours[i % 3], rng)
    for x in (-238, -226):
        for y in (2.5, 24.5):
            planter(m, x, y, ground(x, y), 7.5, 2.2)
            bench(m, x, y + (2.0 if y < 10 else -2.0), ground(x, y), 0)


def parking_lot(m, spot, fence, booth):
    """Marked bays on worn asphalt with a low fence and a pay booth."""
    x0, y0, x1, y1 = spot
    surface = lambda up: (lambda x, y: plan.height(x, y) + PAVE + up)
    m.poly(ROOF, box(*spot), surface(0.06), '#77767a', NOCOL, cell=6)
    for x in np.arange(x0 + 2.5, x1 - 1, 2.7):
        for lo, hi in ((y0 + 0.8, y0 + 5.8), (y1 - 5.8, y1 - 0.8)):
            m.poly('plain', box(x, lo, x + 0.12, hi), surface(0.09), '#e8e4d4', NOCOL)
    for x in np.arange(x0 + 3.9, x1 - 2.5, 2.7):                        # wheel stops and oil
        for y in (y0 + 1.3, y1 - 1.3):
            m.box(CONCRETE, (x, y, ground(x, y)), (1.7, 0.2, 0.2), colour='#cfc6b4', role=NOCOL, faces='nsewt')
    corners = {'s': ((x0, y0), (x1, y0)), 'e': ((x1, y0), (x1, y1)), 'n': ((x1, y1), (x0, y1)), 'w': ((x0, y1), (x0, y0))}
    for k in fence:
        F = Face(m, *corners[k])
        n = max(1, round(F.length / 6))
        for i in range(n):
            a, b = F.length * i / n, F.length * (i + 1) / n
            g = (F.ground(a) + F.ground(b)) / 2
            F.both(CUT, a, b, g, g + 2.0, -0.2, cut_uv('chain', b - a, 16.0))
        x, y = F.xy(F.length / 2, -0.2)
        m.box('plain', (x, y, F.ground(F.length / 2) - 1), (F.length, 0.12, 3), F.turn, role=COL)
    x, y = booth
    g = ground(x, y)
    m.box('plain', (x, y, g - 0.1), (2.0, 2.4, 2.6), colour='#e8d9a8', faces='nsew', role='solid')
    m.box('plain', (x, y, g + 2.5), (2.7, 3.1, 0.22), colour='#c8432c', role=NOCOL)
    for a, b in (((x - 1, y - 1.2), (x + 1, y - 1.2)), ((x + 1, y + 1.2), (x - 1, y + 1.2)), ((x + 1, y - 1.2), (x + 1, y + 1.2)), ((x - 1, y + 1.2), (x - 1, y - 1.2))):
        F = Face(m, a, b)
        F.rect(WINDOW, 0.2, F.length - 0.2, g + 1.0, g + 2.2, 0.03, window_uv('office', 0))


# --- The layout ----------------------------------------------------------------------------------------

B = Building
PASTEL = {'sand': '#f0d9b4', 'peach': '#efb48a', 'rose': '#e6a593', 'cream': '#f5ead0', 'mint': '#c4d8c2', 'sky': '#b9d0d6', 'ochre': '#dfae62',
          'clay': '#c97f5e', 'white': '#f6f2e8', 'lilac': '#cdbccc', 'olive': '#b3b184'}
P = PASTEL


def blocks():
    """Group -> buildings: (name, (west, south, east, north), style, storeys, options)."""
    return {
        'Downtown/Square West': [
            B('Solano House', (-41.5, 22, -8, 60), 'modern', 3, lobby=True, turned='nw', size=8, colour='#e9e4d8', spandrel=None,
              tower=(banded_tower, dict(h=94, inset=(1.5, 2, 2, 1.5), radius=8, tint='#c8eef0'))),
            B('Hotel Alder', (-41.5, -50, -6, -13), 'stone', 10, cut='sw', blade=('HOTEL ALDER', 11), colour='#ecdcc0', back=[(2, 3)], uses=[15, 0]),
            B('Alder Annex', (-41.5, -13, -14, 16), 'loft', 4, colour='#b86a4e'),
            B('Boulevard 60', (-8, 32, 18, 60), 'walkup', 6, colour='#a9583f'),
            B('Plaza Row', (18, 34, 46, 60), 'shop', 4, colour=P['mint'], trim='#fbf6ea'),
            B('Marlowe Building', (46, 24, 80, 60), 'deco', 9, cut='ne', colour=P['cream'], back=[(2, 3)], trim='#c98a5a'),
            B('Union Trust', (52, -6, 80, 24), 'stone', 7, colour='#e2d2b2', uses=[11, 18, 17]),
            B('Third & Union', (50, -50, 80, -11.5), 'grid', 8, cut='se', colour='#efe8dc'),
            B('Copper Court', (-1, -50, 24, -20), 'walkup', 5, colour='#8f4a38', escape='n', trim='#d8c09a'),
            B('Studio 24', (24, -50, 50, -22), 'modern', 6, colour='#46565c'),
        ],
        'Downtown/Park East': [
            B('Parkstack', (-41.5, 80, -4, 118), 'modern', 2, lobby=True, colour='#d8d2c6', spandrel=None, tower=(stacked_tower, dict(parts=[
                (0, 0, 32, 33, 34, '#bfe0ea'), (3.5, -2, 28, 29, 30, '#e8d6b8'), (-3, 2, 29, 27, 32, '#a8d0dc'), (1, -1, 22, 22, 22, '#d8ecec')]))),
            B('Union Deck', (1, 80, 50, 120), 'parking', 6, extra=parking_deck),
            B('Crescent House', (50, 80, 80, 118), 'ribbon', 8, turned='se', size=8, colour='#d9c3a2'),
            B('Fig Alley House', (54, 123, 80, 152), 'walkup', 5, colour='#bc7354', escape='s'),
            B('The Meriden', (48, 152, 80, 190), 'deco', 10, cut='ne', colour=P['peach'], trim='#fbeed4', back=[(3, 3)]),
            B('Fifth Street Lofts', (18, 160, 48, 190), 'loft', 5, blade=('LOFTS', 5), colour='#a9634a', escape='s'),
            B('Olive House', (-12, 158, 13, 190), 'shop', 4, colour=P['olive']),
            B('Park Terrace', (-41.5, 148, -12, 190), 'flats', 9, turned='nw', size=7, colour=P['white'], trim='#d98f68'),
            B('Boulevard 140', (-41.5, 123, -16, 148), 'stone', 6, colour='#d8c8aa'),
        ],
        'Downtown/Northgate West': [
            B('Halcyon Hotel', (-41.5, 276, -2, 316.5), 'stone', 2, lobby=True, turned='nw', size=9, colour='#f0e2c8', tower=(round_hotel, dict(h=66))),
            B('Bellflower', (-41.5, 210, -10, 244), 'walkup', 7, cut='sw', turret=True, colour='#b0614a'),
            B('Boulevard 250', (-41.5, 244, -16, 270), 'shop', 4, colour=P['ochre']),
            B('Grid House', (-10, 210, 16, 240), 'grid', 6),
            B('Press Works', (21, 210, 50, 238), 'loft', 4, colour='#94523e', escape='n'),
            B('Northgate Savings', (50, 210, 80, 246), 'stone', 8, cut='se', turret=True, colour='#e8d6b6'),
            B('Union 260', (54, 246, 80, 272), 'deco', 5, colour=P['sky'], trim='#fbf4e4'),
            B('Ward House', (48, 277, 80, 316.5), 'ribbon', 9, turned='ne', size=7, colour='#e4dccc'),
            B('Northgate 20', (3, 286, 26, 316.5), 'walkup', 5, colour='#c98a66'),
            B('Northgate 40', (26, 290, 48, 316.5), 'shop', 3, colour=P['rose']),
        ],
        'Downtown/Bank': [
            B('Kestrel Corner', (240, 33, 268, 60), 'deco', 7, cut='nw', colour=P['sand'], trim='#8fb8a8'),
            B('Assay Lofts', (268, 33, 300, 60), 'loft', 5, colour='#b87455', escape='s'),
            B('Ferrant Tower', (306, 22, 360, 60), 'modern', 2, lobby=True, colour='#7a6450', spandrel=None,
              tower=(bronze_tower, dict(h=128, inset=(8, 3, 6, 3)))),
            B('Quill Building', (240, -50, 270, -24), 'stone', 8, cut='sw', turret=True),
            B('Glasswright', (270, -50, 300, -24), 'modern', 6, colour='#8a8f8c'),
            B('Civic Annex', (306, -50, 360, -8), 'ribbon', 7, cut='se', size=6, colour='#bfae94', shops='n', uses=[11, 17, 0], back=[(5, 6)]),
        ],
        'Downtown/Tower': [B('Meridian Tower', (249, 88, 351, 182), 'modern', 1, build=meridian_tower, height=170)],
        'Downtown/City Hall North': [
            B('Fifth 100', (100, 173, 130, 190), 'shop', 4, cut='nw', colour=P['peach']),
            B('Fifth 130', (130, 173, 156, 190), 'walkup', 5, colour='#a55b44'),
            B('Fifth 165', (162, 173, 190, 190), 'loft', 4, colour='#c08a64'),
            B('Fifth 200', (190, 173, 220, 190), 'deco', 5, cut='ne', colour=P['mint'], trim='#fbf4e4'),
        ],
        'Downtown/Aldine': [
            B('The Aldine', (240, 210, 278, 250), 'deco', 8, cut='sw', wall=STONE, colour='#efdcb8', storey=3.7, back=[(9, 3), (8, 3), (5, 3.2)],
              extra=lambda m, b: setattr(b, 'roof', deco_spire(m, b, b.first_roof() + 22 * 3.7))),
            B('Foundry Walk 1', (278, 210, 304, 240), 'walkup', 5, colour='#b87050', escape='n'),
            B('Foundry Walk 2', (309, 210, 332, 238), 'shop', 3, colour=P['lilac']),
            B('Fernside', (332, 210, 360, 244), 'grid', 7, turned='se', colour='#f0e6d4'),
            B('Cable House', (334, 244, 360, 272), 'loft', 4, colour='#9d5b44'),
            B('Northgate Flats', (328, 277, 360, 316.5), 'flats', 8, cut='ne', colour=P['sand'], trim='#fbf4e4', balcony='checker'),
            B('Northgate 310', (300, 288, 328, 316.5), 'stone', 5),
            B('Northgate 280', (266, 284, 294, 316.5), 'deco', 4, colour=P['clay'], trim='#f4e2c4'),
            B('Clinic House', (240, 280, 266, 316.5), 'ribbon', 6, cut='nw', colour='#e2dacb', uses=[12, 19]),
            B('Kestrel 260', (240, 255, 264, 280), 'walkup', 4, colour='#8e4c3a'),
        ],
        'Downtown/Casa Brisa': [
            B('Casa Brisa', (380, 292, 432, 316.5), 'flats', 20, colour='#f8f2e6', trim='#e0946c', balcony='checker', sills=0),
            B('Foundry 215', (380, 210, 408, 240), 'stone', 6, cut='sw'),
            B('Fifth 420', (408, 210, 434, 238), 'walkup', 4, colour='#c07c5a'),
            B('Cooper Works', (440, 210, 472, 240), 'loft', 3, colour='#a86a50', escape='n'),
            B('Harbor 225', (472, 210, 507, 246), 'shop', 5, turned='se', size=6, colour=P['sky'], trim='#fbf4e4'),
            B('Harbor 260', (480, 246, 507, 272), 'walkup', 3, colour='#b9694c'),
            B('Foundry 255', (380, 240, 404, 268), 'shop', 4, colour=P['ochre']),
            B('Northgate 445', (437, 290, 458, 316.5), 'shop', 2, colour=P['rose']),
        ],
        'Downtown/Foundry Row': [
            B('Foundry 95', (380, 80, 399, 112), 'walkup', 5, cut='sw', colour='#a65a42'),
            B('Foundry 125', (380, 112, 398, 140), 'shop', 3, colour=P['cream']),
            B('Foundry 165', (380, 146, 398, 190), 'deco', 6, cut='nw', colour=P['rose'], trim='#fbeed8'),
        ],
        'Downtown/Harbor Side': [
            B('Kestrel Plaza', (380, 26, 420, 60), 'grid', 2, lobby=True, tower=(slab_tower, dict(h=88, inset=(3, 9, 3, 9)))),
            B('Foundry 5', (380, -6, 408, 20), 'walkup', 5, colour='#bb6f52'),
            B('Sable Building', (380, -50, 410, -6), 'deco', 7, cut='sw', colour=P['ochre'], trim='#fbf0d8', back=[(2, 3)]),
            B('Third Street Lofts', (410, -50, 438, -22), 'loft', 5, colour='#8d4f3e', escape='n'),
            B('Third 460', (444, -50, 474, -20), 'shop', 4, colour=P['mint']),
            B('Harbor Gate', (474, -50, 507, -16), 'grid', 6, cut='se', colour='#e6dccb'),
            B('Harbor 0', (482, -16, 507, 6), 'walkup', 3, colour='#cf9470'),
            B('Plaza 430', (420, 34, 446, 60), 'stone', 6),
            B('Site 9', (453, 12, 507, 59.5), 'modern', 1, build=building_site, height=1),
        ],
        'Downtown/Commerce East': [
            B('Harbor Exchange', (470, -166.5, 507, -132), 'ribbon', 14, cut='se', size=6, colour='#cbb796', uses=[17, 0, 11]),
            B('Cannery Offices', (380, -166.5, 418, -134), 'loft', 4, cut='sw', colour='#a65f46'),
            B('Ropeworks', (418, -166.5, 446, -136), 'loft', 3, colour='#c4886a', cornice='coping'),
            B('Commerce 460', (452, -166.5, 470, -140), 'walkup', 4, colour='#94503c'),
            B('Spice House', (380, -128, 408, -100), 'loft', 5, colour='#8a4c3c', blade=('LOFTS', 5), escape='e'),
            B('Foundry & Third', (380, -100, 412, -70), 'stone', 6, cut='nw', turret=True),
            B('Third 430', (412, -100, 444, -70), 'walkup', 5, colour='#c17a58'),
            B('Tannery', (450, -98, 478, -70), 'loft', 4, colour='#aa684e', escape='s'),
            B('Harbor & Third', (478, -104, 507, -70), 'shop', 5, turned='ne', size=7, colour=P['peach']),
            B('Harbor 115', (480, -126, 507, -104), 'modern', 4, colour='#5f6b66'),
        ],
        'Downtown/Square South': [
            B('Sundial House', (100, -102, 128, -70), 'stone', 8, cut='nw', turret=True, colour='#f0e0c0'),
            B('Third 140', (128, -100, 152, -70), 'deco', 6, colour=P['rose'], trim='#fbeed8'),
            B('Third 170', (158, -100, 184, -70), 'walkup', 5, colour='#a8593f'),
            B('Vane Tower', (184, -112, 220, -70), 'modern', 2, lobby=True, turned='ne', size=6, colour='#dfe4e2', spandrel=None,
              tower=(wedge_tower, dict(h=112, inset=(2, 3, 2, 3)))),
            B('Commerce Mutual', (100, -166.5, 132, -134), 'ribbon', 7, cut='sw', colour='#d2c2a6'),
            B('Commerce 145', (132, -166.5, 158, -138), 'walkup', 4, colour='#be7858', escape='n'),
            B('Commerce Lofts', (164, -166.5, 192, -136), 'loft', 5, colour='#9a563f', escape='n'),
            B('Commerce & Kestrel', (192, -166.5, 220, -130), 'grid', 7, cut='se'),
            B('Union 120', (100, -134, 124, -107), 'shop', 3, colour=P['ochre']),
            B('Kestrel 120', (198, -125, 220, -112), 'shop', 2, colour=P['mint']),
        ],
        'Midtown/Parkside': [
            B('Arcade & Plaza', (-195.5, 30, -168, 60), 'flats', 6, cut='nw', arcade='w', colour=P['peach'], trim='#fbf0dc'),
            B('Parkside 160', (-168, 34, -148, 60), 'walkup', 5, colour='#a9573f'),
            B('Parkside 140', (-148, 32, -126, 60), 'shop', 4, colour=P['sky'], trim='#fbf6ea'),
            B('The Parkline', (-121, 26, -78.5, 60), 'deco', 9, turned='ne', size=9, colour=P['cream'], trim='#e09a6c', back=[(2, 3)]),
            B('Arcade 20', (-195.5, 6, -172, 30), 'shop', 3, arcade='w', colour=P['ochre'], uses=[0, 13, 4]),
            B('Arcade 10', (-195.5, -22, -169, 0), 'walkup', 4, arcade='w', colour='#c27f5f', uses=[2, 5, 18]),
            B('Arcade & Third', (-195.5, -49, -166, -22), 'deco', 5, cut='sw', colour=P['mint'], trim='#fbf4e2'),
            B('Vesper Cinema', (-118, -14, -78.5, 20), 'deco', 3, build=cinema, height=14, cornice='plain', colour='#dcb48c'),
            B('Boulevard & Third', (-114, -49, -78.5, -14), 'stone', 7, cut='se', turret=True),
        ],
        'Midtown/Fountain Court': [
            B('Linden & Plaza', (-340, 30, -308, 60), 'stone', 6, cut='nw', turret=True, colour='#ead8b6'),
            B('Plaza 300', (-308, 32, -284, 60), 'shop', 4, colour=P['rose'], shops='s'),
            B('Plaza 265', (-279, 32, -250, 60), 'walkup', 5, colour='#b4664b', shops='s', escape='e'),
            B('Court House Flats', (-250, 30, -215, 60), 'flats', 7, cut='ne', colour=P['white'], trim='#d9805a', shops='s'),
            B('Linden Galleria', (-340, -49, -292, 22), 'modern', 3, colour='#e6c9a0', spandrel=None, shop_bay=6.0, extra=mall_roof),
            B('Third 265', (-288, -49, -242, -38.5), 'shop', 2, colour=P['clay']),
            B('Arcade 5', (-237, -49, -215, -6), 'deco', 5, cut='se', colour=P['sand'], trim='#7fb0a4', shops='n'),
        ],
        'Midtown/Nightjar': [
            B('Linden 80', (-340, -98, -310, -69), 'walkup', 6, cut='nw', colour='#a5553e'),
            B('Third 295', (-310, -96, -282, -69), 'deco', 5, colour=P['lilac'], trim='#fbf2e2'),
            B('Third 265 North', (-277, -96, -250, -69), 'shop', 4, colour=P['ochre']),
            B('Nightjar', (-246, -100, -222, -76), 'shop', 3, colour='#4a3f5c', trim='#6d5a88', shops='ne', uses=[15, 22], awning=0.0, extra=club_front,
              cornice='deco', base_colour='#3a3444', win='deco'),
            B('Linden 115', (-340, -129, -314, -98), 'loft', 5, colour='#8f5040', escape='e'),
            B('Linden & Market', (-340, -169, -308, -134), 'stone', 7, cut='sw'),
            B('Market 295', (-308, -169, -280, -142), 'shop', 4, colour=P['peach']),
            B('Market 260', (-275, -169, -245, -140), 'grid', 6, colour='#eee4d2'),
            B('Market & Arcade', (-245, -169, -215, -136), 'flats', 7, turned='se', size=7, colour=P['mint'], trim='#fbf4e2'),
            B('Arcade 115', (-239, -131, -215, -104), 'shop', 3, arcade='e', colour=P['cream'], uses=[13, 15, 3]),
        ],
        'Midtown/Arcade South': [
            B('Arcade 85', (-195.5, -98, -164, -69), 'walkup', 5, cut='nw', arcade='w', colour='#bb6d50'),
            B('Arcade 115 East', (-195.5, -130, -168, -98), 'shop', 3, arcade='w', colour=P['rose'], uses=[4, 6, 7]),
            B('Arcade & Market', (-195.5, -169, -164, -135), 'deco', 6, cut='sw', colour=P['sand'], trim='#c97f5e'),
        ],
        'Midtown/Market South': [
            B('Overpass Lofts', (-114, -240, -78.5, -190.2), 'loft', 6, cut='ne', colour='#a05a44'),
            B('Market 125', (-139, -213, -114, -190.2), 'shop', 3, colour=P['ochre']),
            B('Market 160', (-170, -207, -145, -190.2), 'walkup', 4, colour='#b9704f'),
            B('Market 310', (-330, -210, -304, -190.2), 'shop', 3, colour=P['sky']),
            B('Market 285', (-302, -206, -278, -190.2), 'walkup', 2, colour='#c98a66'),
        ],
    }


STYLES['parking'] = dict(wall=CONCRETE, colour='#d8d0c0', base=CONCRETE, base_colour='#b8b0a2', bay=6.4, storey=3.1, pier=0.09, sill=1.05, head=0.25,
                         recess=2.4, lead='h', step=0.3, cornice='plain', win='deck', end=0.5, roof='#8c8a88')
FOUNTAIN, TOWER_PLAZA = box(-289, -2.5, -214.7, 29.5), box(238, 78, 362, 192)
OPEN = {'Downtown': [('Foundry Lot', (463, 281, 506.5, 316), 'ws', (467, 284))],
        'Midtown': [('Third Street Lot', (-162, -49.5, -119, -20), 'ewn', (-157, -46.5))]}


def paving(spot_shapes, block):
    """Concrete in the courts and alleys: the block without lots and houses.
    Returns the mesh and the open ground."""
    free = block.difference(plan.taken(exclude=('tower',)))
    houses = shapely.union_all(spot_shapes)
    m = Mesh()

    def dirt(x, y):
        return 0.62 + 0.36 * plan.fbm(x, y, 14, 5, 3)
    m.poly('pl_concrete', free.difference(houses.buffer(-0.6)), lambda x, y: plan.height(x, y) + PAVE + 0.04, '#a9a49b', NOCOL, cell=6, tint=dirt)
    lots = [box(*spot).buffer(0.5) for q in OPEN.values() for _, spot, *_ in q]
    return m, free.difference(shapely.union_all([houses, FOUNTAIN, TOWER_PLAZA, *lots]))


def shop_lamps(world):
    """Lanterns on the piers between the shops: they light the pavement."""
    iron = '#2b2f31'
    full, far = Mesh(), Mesh()                          # out of the wall is -y
    full.box('plain', (0, -0.03, 2.45), (0.12, 0.06, 0.34), colour=iron, role=NOCOL)
    full.box('plain', (0, -0.17, 2.74), (0.03, 0.28, 0.03), colour=iron, role=NOCOL)
    for m in (full, far):
        m.box('plain', (0, -0.29, 2.40), (0.16, 0.16, 0.28), colour='#ffe9bd', role=NOCOL)
        m.box('plain', (0, -0.29, 2.68), (0.22, 0.22, 0.05), colour=iron, role=NOCOL)
    world.prop_model('dt_shop_lamp', full, far, lights=[World.light('#ffc988', 0.45, 5.5, (0, -0.5, 2.55))])
    hung = []
    for F, s in SHOP_LAMPS:
        x, y = F.xy(s, 0.0)
        if all(math.hypot(x - a, y - b) > 7 for a, b in hung):
            hung.append((x, y))
            world.prop('dt_shop_lamp', x, y, F.ground(s, 0.3), F.turn)


def build(world):
    groups = blocks()
    everyone = [b for houses in groups.values() for b in houses]
    ids = 0
    for group, houses in groups.items():
        for b in houses:
            m = b.build(everyone)
            if b.roof - b.zb > 60:
                m.parts = {(HORIZON if role == NOCOL else role, mat): chunks for (role, mat), chunks in m.parts.items()}
            else:
                m.prism(RIBBON, b.shape, b.low, b.roof, ROOF, b.S['colour'], b.S['roof'], STAND_IN)
            c = b.shape.centroid
            at = (round(c.x, 2), round(c.y, 2), round(b.zb, 2))
            slug = 'dt_' + ''.join(ch if ch.isalnum() else '_' for ch in b.name.lower())
            light = None
            if b.lights:
                p, colour, radius = b.lights[0]
                light = World.light(colour, 1.2, radius, [p[k] - at[k] for k in range(3)])
            world.place(world.model(slug, Mesh().add(m, [-v for v in at])), at, group=group, name=b.name, light=light)
            world.footprints.append((b.shape, '#c9bda8' if b.roof - b.zb < 45 else '#a9b4c0'))
    shop_lamps(world)
    zone = plan.DISTRICTS['Downtown'].union(plan.DISTRICTS['Midtown'])
    shapes = [b.shape for b in everyone]
    houses = shapely.union_all(shapes)
    import downtown_courts as courts                    # it uses this file: only now is everything here
    for block in plan.blocks():
        if block.intersection(zone).area < 3000 or block.area > 45000:
            continue
        ids += 1
        m, free = paving(shapes, block)
        if not m.parts:
            continue
        world.place(world.model(f'dt_paving_{ids}', m), (0, 0, 0), group='Downtown/Courts and alleys', name=f'Court paving {ids}')
        for k, court in enumerate(g for g in shapely.get_parts(free.buffer(-1.0).buffer(1.0)) if g.area > 40):
            m = Mesh()
            rng = random.Random(ids * 10 + k)
            theme = courts.THEMES[ids % len(courts.THEMES)] if court.area > 700 else ['parking5', 'parking3', 'loading', 'tree', 'tree']
            if not courts.furnish(world, m, court, houses, theme, rng):
                continue
            c = court.representative_point()
            at = (round(c.x, 1), round(c.y, 1), ground(c.x, c.y))
            light = World.light('#ffd9a0', 1.0, 12, (0, 0, 4.5)) if court.area > 700 else None
            world.place(world.model(f'dt_court_{ids}_{k}', Mesh().add(m, [-v for v in at])), at, group='Downtown/Courts and alleys',
                        name=f'Court {ids}', light=light)
    m = Mesh()
    fountain_court(m)
    world.place(world.model('dt_fountain_court', m), (0, 0, 0), group='Midtown/Fountain Court', name='Fountain Court')
    for district, lots in OPEN.items():
        for name, spot, fence, booth in lots:
            m = Mesh()
            parking_lot(m, spot, fence, booth)
            world.place(world.model('dt_' + name.lower().replace(' ', '_'), m), (0, 0, 0), group=district + '/Open lots', name=name)
    world.cameras.update(CAMERAS)


CAMERAS = {
    'dt_square': ('165 -42 1.7 296 150 88', 17),
    'dt_jacaranda_street': ('-205 -100 1.7 -205 60 10', 16),
    'dt_mural_court': ('-124 -8 1.7 -160 20 2.5', 10),
    'dt_fountain_court': ('-262 0 1.7 -240 40 5', 16),
}
