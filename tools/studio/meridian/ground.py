"""Everything underfoot in Port Meridian: streets with kerbs and markings,
block interiors, hills, beach, quays, the park, Meridian Square and the
elevated freeway.

How it fits together: the playable square is cut into regions (road, gutter,
kerb, pavement, blocks, land, sand, sea bed) that share their borders, all cut
by the same 10 m grid, so they meet without cracks. `top` is the ground height
with this file's small local changes; `lift` is how far pavements and land
stand above it. Markings and wear are thin see-through decals: `Surface.drape`
cuts them along the triangles below, so they follow any slope.
"""
import math
import os

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from scipy.spatial import cKDTree
from shapely.geometry import LineString, MultiLineString, Point, Polygon, box
from shapely.ops import linemerge, unary_union

import plan as P
import quarry
from kit import COL, NOCOL, SOLID, Mesh, cloud, image, material, noise, rgb

CELL = 10.0
KERB = 0.15
KERB_WIDTH, GUTTER_WIDTH = 0.3, 0.5
TILE = 320.0                    # one Studio object per square this big
WEST_QUAY = -10.0               # the beach ends and the quay walls begin at this x
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'


def smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def mix(a, b, t):
    """Colours (hex or rows) mixed by t (n,) -> (n, 3), linear."""
    a, b = (rgb(c) if isinstance(c, str) else c for c in (a, b))
    t = np.asarray(t, float)[:, None]
    return a * (1 - t) + b * t


def parts(shape):
    """The polygons of any shapely result."""
    return [g for g in shapely.get_parts(shapely.make_valid(shape)) if g.geom_type == 'Polygon' and g.area > 1e-4]


# --- Textures --------------------------------------------------------------------

def scratches(n, count, seed, length=(60, 300), width=(1, 3), wander=0.5):
    """Tileable wandering lines (cracks), 0-1."""
    r = np.random.default_rng(seed)
    img = Image.new('L', (n, n))
    d = ImageDraw.Draw(img)
    for _ in range(count):
        p, a = r.random(2) * n, r.random() * math.tau
        line = [p]
        for _ in range(int(r.uniform(*length) / 8)):
            a += r.normal(0, wander)
            p = p + 8 * np.array([math.cos(a), math.sin(a)])
            line.append(p)
        w = int(r.integers(*width))
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                d.line([(x + ox, y + oy) for x, y in line], fill=int(r.uniform(140, 255)), width=w)
    return np.asarray(img) / 255


def speckle(n, seed, soften=0):
    a = np.random.default_rng(seed).random((n, n))
    for _ in range(soften):
        a = (a + np.roll(a, 1, 0) + np.roll(a, 1, 1) + np.roll(a, (1, 1), (0, 1))) / 4
    return a


def asphalt():
    n = 1024
    a = 0.40 + 0.10 * (cloud(n, 4, 6, 1) - 0.5) + 0.11 * (speckle(n, 2, 1) - 0.5)
    a += 0.10 * (speckle(n, 3) > 0.985)                     # pale stones
    a -= 0.10 * scratches(n, 9, 4, (150, 500), (2, 4), 0.35)
    a -= 0.05 * scratches(n, 60, 5, (20, 120), (1, 2), 0.7)
    return image(a[..., None] * np.array([1.0, 0.99, 0.97]))


def slabs():
    """Poured pavement: 4 x 4 slabs of 1.5 m, each its own tone."""
    n, k = 1024, 4
    s = n // k
    r = np.random.default_rng(8)
    a = 0.70 + 0.10 * (cloud(n, 5, 6, 8) - 0.5) + 0.05 * (speckle(n, 9, 1) - 0.5)
    a += np.kron(r.uniform(-0.035, 0.035, (k, k)), np.ones((s, s)))
    i = np.arange(n) % s
    edge = np.minimum(np.minimum(i[:, None], s - 1 - i[:, None]), np.minimum(i[None], s - 1 - i[None]))
    a *= 0.62 + 0.38 * np.clip((edge - 1) / 2.5, 0, 1)      # the joint
    a *= 0.95 + 0.05 * np.clip(edge / 26, 0, 1)             # dirt beside it
    a -= 0.16 * scratches(n, 5, 10, (100, 330), (1, 3), 0.4)
    gum = Image.new('L', (n, n))
    d = ImageDraw.Draw(gum)
    for _ in range(70):
        x, y, q = *(r.random(2) * (n - 12) + 6), r.uniform(1.5, 4)
        d.ellipse((x - q, y - q, x + q, y + q), fill=255)
    a -= 0.10 * np.asarray(gum) / 255
    return image(a[..., None] * np.array([1.0, 0.975, 0.93]))


def concrete():
    """Worn yard concrete in 5 m bays with stains."""
    n = 1024
    stain = np.clip((cloud(n, 3, 6, 21) - 0.52) * 3.2, 0, 1)
    a = 0.66 + 0.12 * (cloud(n, 6, 6, 20) - 0.5) + 0.05 * (speckle(n, 22, 1) - 0.5) - 0.10 * stain
    i = np.arange(n) % 512
    edge = np.minimum(np.minimum(i[:, None], 511 - i[:, None]), np.minimum(i[None], 511 - i[None]))
    a -= 0.22 * (edge < 2)
    a -= 0.13 * scratches(n, 12, 23, (120, 460), (1, 3), 0.45)
    return image(a[..., None] * np.array([1.0, 0.98, 0.94]))


def lawn():
    n = 1024
    blades = speckle(n, 31)
    for _ in range(5):                                      # short upright strokes
        blades = (blades + np.roll(blades, 1, 0)) / 2
    a = 0.62 + 0.75 * (blades - 0.5) + 0.20 * (cloud(n, 8, 5, 32) - 0.5)
    dry = np.clip((cloud(n, 5, 6, 33) - 0.55) * 3, 0, 1)[..., None]
    return a[..., None] * (np.array([0.64, 0.66, 0.49]) * (1 - dry) + np.array([0.73, 0.70, 0.55]) * dry) * 1.1


def land():
    """Dry open land, nearly grey: the vertex colours say what grows there."""
    n = 1024
    blades = speckle(n, 41)
    for _ in range(4):
        blades = (blades + np.roll(blades, (1, 1), (0, 1))) / 2
    tuft = np.clip((cloud(n, 22, 4, 42) - 0.47) * 5, 0, 1)
    soil = 0.80 + 0.14 * (cloud(n, 8, 6, 43) - 0.5) + 0.10 * (speckle(n, 44, 1) - 0.5)
    grass = 0.66 + 1.0 * (blades - 0.5)
    a = soil * (1 - tuft) + grass * tuft
    a -= 0.18 * (np.roll(tuft, 5, 0) - tuft).clip(0, 1)     # shadow of the tufts
    a += 0.12 * (speckle(n, 45, 2) > 0.80)
    return image(a[..., None] * (np.array([1, 0.97, 0.92]) * (1 - tuft[..., None]) + np.array([0.96, 1, 0.86]) * tuft[..., None]))


def sand():
    n = 512
    y, x = np.mgrid[0:n, 0:n] * math.tau / n
    ripple = np.sin(9 * y + 2.2 * np.sin(2 * x) + 5 * cloud(n, 4, 4, 51))
    a = 0.86 + 0.028 * ripple + 0.09 * (cloud(n, 6, 6, 52) - 0.5) + 0.07 * (speckle(n, 53) - 0.5)
    dimple = np.clip((cloud(n, 34, 2, 54) - 0.68) * 4, 0, 1)
    return image((a - 0.10 * dimple)[..., None] * np.array([1.0, 0.945, 0.84]))


def rock():
    n = 1024
    y = np.arange(n)[:, None] / n
    bend = cloud(n, 3, 5, 61)
    strata = np.abs(((y * 9 + 1.8 * bend) % 1) * 2 - 1)
    ridges = 1 - np.abs(2 * cloud(n, 7, 6, 62, 0.62) - 1)
    a = 0.52 + 0.16 * (strata - 0.5) + 0.55 * (ridges - 0.78) + 0.12 * (cloud(n, 16, 5, 63) - 0.5)
    a += 0.10 * (speckle(n, 66, 1) - 0.5) + 0.12 * (cloud(n, 64, 3, 67) - 0.5)
    a -= 0.22 * scratches(n, 34, 64, (60, 260), (2, 4), 0.22)
    warm = cloud(n, 4, 4, 65)[..., None]
    return image(a[..., None] * (np.array([1.0, 0.90, 0.79]) * warm + np.array([0.97, 0.95, 0.91]) * (1 - warm)) * 1.15)


def gravel():
    n = 512
    r = np.random.default_rng(71)
    pts = r.random((9000, 2)) * n
    wrap = np.vstack([pts + (ox, oy) for ox in (-n, 0, n) for oy in (-n, 0, n)])
    tree = cKDTree(wrap)
    g = np.stack(np.meshgrid(np.arange(n), np.arange(n), indexing='ij'), -1).reshape(-1, 2)
    d, i = tree.query(g, k=2)
    tone = np.tile(r.uniform(0.66, 0.84, len(pts)), 9)[i[:, 0]]
    a = (tone * (0.74 + 0.26 * np.clip((d[:, 1] - d[:, 0]) / 2.0, 0, 1))).reshape(n, n)
    return image((a * (0.92 + 0.16 * cloud(n, 4, 5, 72)))[..., None] * np.array([1.0, 0.95, 0.86]))


def pavers():
    """Plaza stone: 60 x 40 cm slabs in running bond."""
    n = 1024                                                # 4.8 m across
    r = np.random.default_rng(81)
    a = np.zeros((n, n))
    rows, cols = 12, 8
    h, w = n / rows, n / cols
    y, x = np.mgrid[0:n, 0:n].astype(float)
    row = (y / h).astype(int)
    xx = (x + (row % 2) * w / 2) % n
    col = (xx / w).astype(int)
    tone = r.uniform(0.70, 0.84, (rows, cols))
    a = tone[row, col]
    ex, ey = np.minimum(xx % w, w - xx % w), np.minimum(y % h, h - y % h)
    a *= 0.66 + 0.34 * np.clip((np.minimum(ex, ey) - 0.8) / 1.8, 0, 1)
    a += 0.08 * (cloud(n, 6, 6, 82) - 0.5) + 0.05 * (speckle(n, 83, 1) - 0.5)
    return image(a[..., None] * np.array([1.0, 0.975, 0.94]))


# Rows of the strip texture: name -> (height in px, colour). u runs 12 m along.
STRIP = {'white': (32, '#e9e7de'), 'yellow': (32, '#e3b23c'), 'dash': (32, '#e9e7de'), 'double': (64, '#e3b23c'),
         'zebra': (128, '#e9e7de'), 'box': (32, '#e3b23c'), 'wear': (128, '#17171a'), 'grime': (64, '#1c1a17'),
         'track': (128, '#9a7c55'), 'foam': (160, '#ffffff'),
         'fall': (96, '#f2fbff')}
STRIP_SIZE, STRIP_LENGTH = 1024, 12.0


def strip_rows():
    y, out = 8, {}
    for name, (h, _) in STRIP.items():
        out[name] = (y / STRIP_SIZE, (y + h) / STRIP_SIZE)
        y += h + 8
    assert y <= STRIP_SIZE
    return out


ROW = strip_rows()


def strips():
    n = STRIP_SIZE
    out = np.zeros((n, n, 4))
    worn = np.clip((0.7 * cloud(n, 24, 5, 91) + 0.3 * speckle(n, 90) - 0.36) * 9, 0, 1) * (0.80 + 0.2 * speckle(n, 92, 1))
    worn *= 1 - 0.8 * scratches(n, 30, 93, (30, 200), (1, 3), 0.6)
    u = np.arange(n) / n * STRIP_LENGTH
    soft = cloud(n, 8, 6, 94)
    for name, (h, colour) in STRIP.items():
        y0 = round(ROW[name][0] * n)
        v = (np.arange(h) + 0.5)[:, None] / h
        c = np.array([int(colour[i:i + 2], 16) / 255 for i in (1, 3, 5)])
        out[y0 - 4:y0 + h + 4, :, :3] = c
        paint = worn[y0:y0 + h]
        fuzz = soft[y0:y0 + h]
        if name in ('white', 'yellow'):
            a = paint
        elif name == 'dash':
            a = paint * (u[None] < 3)
        elif name == 'box':
            a = paint * (u[None] % 1.5 < 0.95)
        elif name == 'double':
            a = paint * ((v < 0.36) | (v > 0.64))
        elif name == 'zebra':
            a = paint * (u[None] % 1.0 < 0.5)
        elif name == 'wear':                                # two tyre bands and the oil drip between them
            band = np.exp(-((v - 0.27) / 0.10) ** 2) + np.exp(-((v - 0.73) / 0.10) ** 2)
            a = 0.34 * band * (0.5 + fuzz) + 0.26 * np.exp(-((v - 0.5) / 0.06) ** 2) * fuzz
        elif name == 'grime':                               # strongest at v = 0
            a = 0.62 * (1 - v) ** 1.8 * (0.55 + 0.9 * fuzz)
        elif name == 'track':                               # a dirt road with a grassy middle
            edge = smooth(np.minimum(v, 1 - v) / 0.22 + 0.9 * (fuzz - 0.55))
            ruts = np.exp(-((v - 0.30) / 0.09) ** 2) + np.exp(-((v - 0.70) / 0.09) ** 2)
            a = edge * (0.55 + 0.45 * ruts)
            out[y0:y0 + h, :, :3] = c * (1.05 - 0.22 * ruts + 0.5 * (fuzz - 0.5))[..., None]
        elif name == 'foam':                                # the sea is at v = 0
            wave = 0.55 + 0.10 * np.sin(u * math.tau / 6) + 0.07 * np.sin(u * math.tau / 2.4 + 1) + 0.25 * (fuzz - 0.5)
            lace = np.clip(1 - np.abs(cloud(n, 40, 3, 95)[y0:y0 + h] - 0.5) * 9, 0, 1)
            crest = np.exp(-((v - wave) / 0.05) ** 2)
            a = np.clip(0.95 * crest + 0.75 * lace * (v < wave) * v / 0.6, 0, 1)
        elif name == 'fall':                                # falling water, in strands that tear lower down
            strand = noise(n, 128, 96)[y0:y0 + 1] * 0.6 + noise(n, 256, 97)[y0:y0 + 1] * 0.4
            a = np.clip((strand - 0.30 - 0.12 * v) * 3.2, 0, 1) * (0.75 + 0.5 * fuzz)
        out[y0:y0 + h, :, 3] = a
    return out


# Single decals: a 4 x 4 atlas. Letters and arrows are drawn pointing up.
DECALS = ['straight', 'left', 'right', 'bus', 'stop', 'bike', 'manhole', 'grate', 'crack', 'web', 'patch', 'oil',
          'leaves', 'skid', 'tactile', 'slow']


def decal_atlas():
    n, s = 1024, 256
    out = np.zeros((n, n, 4))
    worn = np.clip((cloud(s, 12, 5, 101) - 0.30) * 5, 0, 1) * (0.85 + 0.15 * speckle(s, 102))
    y, x = np.mgrid[0:s, 0:s] / (s - 1) * 2 - 1
    rad = np.hypot(x, y)
    window = np.clip((1 - np.maximum(np.abs(x), np.abs(y))) * 12, 0, 1)

    def drawn(paint):
        img = Image.new('L', (s, s))
        paint(ImageDraw.Draw(img))
        return np.asarray(img) / 255

    def words(text):
        def paint(d):
            f = ImageFont.truetype(FONT, 250)
            tile = Image.new('L', (900, 300))
            ImageDraw.Draw(tile).text((10, 10), text, font=f, fill=255)
            d._image.paste(tile.crop(tile.getbbox()).resize((s - 12, s - 12)), (6, 6))
        return drawn(paint)

    def arrow(kind):
        def paint(d):
            if kind == 'straight':
                d.rectangle((112, 90, 144, 250), fill=255)
                d.polygon([(128, 4), (62, 104), (194, 104)], fill=255)
            else:
                d.rectangle((112, 84, 144, 250), fill=255)
                d.rectangle((60, 84, 144, 116), fill=255)
                d.polygon([(4, 100), (84, 40), (84, 160)], fill=255)
        a = drawn(paint)
        return a[:, ::-1] if kind == 'right' else a

    def bike(d):
        for cx in (66, 190):
            d.ellipse((cx - 50, 120, cx + 50, 220), outline=255, width=13)
        d.line([(66, 170), (104, 90), (170, 90), (190, 170)], fill=255, width=13)
        d.line([(104, 90), (128, 170), (170, 90)], fill=255, width=13)
        d.line([(66, 170), (128, 170)], fill=255, width=13)
        d.line([(160, 56), (192, 56)], fill=255, width=13)
        d.line([(170, 90), (163, 56)], fill=255, width=11)
        d.line([(86, 76), (118, 76)], fill=255, width=14)

    white = np.array([0.91, 0.905, 0.87])
    fuzz = cloud(s, 6, 6, 103)
    for k, name in enumerate(DECALS):
        c, a = np.broadcast_to(white, (s, s, 3)).copy(), None
        if name in ('straight', 'left', 'right'):
            a = arrow(name) * worn
        elif name in ('bus', 'stop', 'slow'):
            a = words(name.upper()) * worn
        elif name == 'bike':
            a = drawn(bike) * worn
        elif name == 'manhole':
            grid = ((np.floor(x * 9) + np.floor(y * 9)) % 2) * 0.10
            c = image(np.where(rad > 0.82, 0.20, 0.33 + grid) * (0.8 + 0.4 * fuzz))
            a = (rad < 0.95) * 0.96
        elif name == 'grate':
            c = image(np.where((np.abs(x) > 0.86) | (np.abs(y) > 0.86), 0.36, np.where((x * 7) % 1 < 0.5, 0.05, 0.30)))
            a = np.ones((s, s)) * 0.97
        elif name in ('crack', 'web'):
            c[:] = 0.10
            lines = scratches(s, 3 if name == 'crack' else 22, 104 + k, (200, 500) if name == 'crack' else (60, 200), (2, 4), 0.5)
            a = 0.8 * lines * window * np.clip((1 - rad) * 4, 0, 1)
        elif name == 'patch':
            c = image(0.26 + 0.05 * speckle(s, 105) + 0.05 * fuzz)
            seam = np.maximum(np.abs(x), np.abs(y)) > 0.93
            c[seam] = 0.12
            a = np.where(np.maximum(np.abs(x), np.abs(y)) < 0.985, 0.80, 0)
        elif name == 'oil':
            c[:] = 0.07
            a = 0.75 * smooth((0.75 - rad + 0.9 * (fuzz - 0.5)) / 0.7)
        elif name == 'leaves':
            pick = speckle(s, 106, 1)
            c = np.array([0.52, 0.42, 0.24]) * (0.6 + 0.8 * speckle(s, 107, 2))[..., None]
            a = 0.9 * (pick > 0.62 + 0.35 * rad) * window
        elif name == 'skid':
            c[:] = 0.07
            sway = 0.10 * np.sin(y * 2.2)
            a = 0.62 * (np.exp(-((x - sway - 0.52) / 0.12) ** 4) + np.exp(-((x - sway + 0.52) / 0.12) ** 4))
            a = a * window * (0.5 + fuzz) * (0.6 + 0.4 * np.sin(y * 3))
        elif name == 'tactile':
            dot = np.hypot((x * 6) % 1 - 0.5, (y * 6) % 1 - 0.5) < 0.30
            c = np.array([0.86, 0.66, 0.20]) * (0.82 + 0.22 * dot + 0.25 * (fuzz - 0.5))[..., None]
            a = np.ones((s, s)) * 0.97
        j, i = divmod(k, 4)
        out[j * s:(j + 1) * s, i * s:(i + 1) * s, :3] = c
        out[j * s:(j + 1) * s, i * s:(i + 1) * s, 3] = a
    return np.clip(out, 0, 1)


material('gr_asphalt', 16, asphalt)
material('gr_slabs', 6, slabs)
material('gr_concrete', 10, concrete)
material('gr_lawn', 5, lawn)
material('gr_land', 11, land)
material('gr_sand', 7, sand)
material('gr_rock', 13, rock)
material('gr_rock_fade', 13, rock, alpha='BLEND')
material('gr_gravel', 3.5, gravel)
material('gr_pavers', 4.8, pavers)
material('gr_strips', 1, strips, alpha='BLEND')
material('gr_decals', 1, decal_atlas, alpha='BLEND')


# --- Roads as lines ----------------------------------------------------------------

class Road:
    """A centreline measured in metres along it (s) and to its left (lat)."""

    def __init__(self, road):
        self.name, self.kind = road['name'], road['kind']
        width, self.pave, _ = P.CLASSES[self.kind]
        self.half = width / 2
        full = P.curve(road['points'], 3.0)[:, :2]
        self.strip = LineString(full).buffer(self.half, cap_style='round')
        self.line = np.array(LineString(full).simplify(0.02).coords)
        self.setup()

    def setup(self):
        step = np.diff(self.line, axis=0)
        long = np.linalg.norm(step, axis=1)
        self.s = np.r_[0, np.cumsum(long)]
        self.length = self.s[-1]
        d = step / long[:, None]
        d = np.vstack([d[:1], d[:-1] + d[1:], d[-1:]])
        d /= np.linalg.norm(d, axis=1)[:, None]
        self.left = np.column_stack([-d[:, 1], d[:, 0]])

    def at(self, s, lat):
        """World x, y of points at s, lat (arrays)."""
        s, lat = np.broadcast_arrays(np.asarray(s, float), np.asarray(lat, float))
        p = np.column_stack([np.interp(s, self.s, self.line[:, k]) for k in (0, 1)])
        n = np.column_stack([np.interp(s, self.s, self.left[:, k]) for k in (0, 1)])
        return p + n / np.linalg.norm(n, axis=1)[:, None] * lat[:, None]

    def heading(self, s):
        """Direction of travel (unit x, y) at s."""
        n = [np.interp(s, self.s, self.left[:, k]) for k in (0, 1)]
        return np.array([n[1], -n[0]]) / math.hypot(*n)

    def stations(self, s0, s1, step=None):
        s = np.r_[s0, self.s[(self.s > s0 + 0.05) & (self.s < s1 - 0.05)], s1]
        if step:
            s = np.unique(np.round(np.r_[s, np.arange(s0, s1, step)], 3))
        return s

    def straightened(self, s, longest=60.0):
        """Only the stations where the road bends: a straight stretch is one
        piece (Surface.lie cuts it again where the ground under it is not flat)."""
        p = self.at(s, 0)
        keep = [0]
        for k in range(1, len(s) - 1):
            a, b = p[keep[-1]], p[k + 1]
            u = (b - a) / max(np.linalg.norm(b - a), 1e-9)
            off = (p[keep[-1] + 1:k + 1] - a) @ np.array([-u[1], u[0]])
            if np.abs(off).max() > 0.012 or s[k + 1] - s[keep[-1]] > longest:
                keep.append(k)
        return s[[*keep, len(s) - 1]]

    def band(self, s0, s1, lat0, lat1, step=None):
        s = self.stations(s0, s1, step)
        return Polygon(np.vstack([self.at(s, lat0), self.at(s, lat1)[::-1]]))


class Net:
    """The roads, and the shapes of the street surface."""

    def __init__(self):
        self.roads = [Road(q) for q in P.ROADS]
        tarred = [q for q in self.roads if q.kind != 'dirt']
        rounded = unary_union([q.strip for q in tarred]).buffer(5).buffer(-5)
        self.free = [self.runs(q) for q in self.roads]
        self.medians = []
        for road, runs in zip(self.roads, self.free):
            if road.kind == 'boulevard':
                for run in runs:
                    a, b = run['mark']
                    if b - a > 20:
                        self.medians.append(LineString(road.at([a + 1.5, b - 1.5], 0)).buffer(1.5, quad_segs=6))
        self.median = unary_union(self.medians)
        self.paved = rounded.simplify(0.07).difference(self.median)
        self.dirt = unary_union([q.strip for q in self.roads if q.kind == 'dirt']).difference(rounded.simplify(0.07))
        beside = [LineString(q.line).buffer(q.half + q.pave) for q in self.roads if q.pave]
        self.walks = unary_union(beside).buffer(2).buffer(-2).simplify(0.07).difference(rounded.simplify(0.07))
        # distance to roads without a kerb, where the land runs down to the tar
        bare = [(q.at(np.arange(0, q.length, 1.0), 0), q.half) for q in self.roads if not q.pave]
        self.bare = cKDTree(np.vstack([b[0] for b in bare]))
        self.bare_half = np.concatenate([np.full(len(b[0]), b[1]) for b in bare])

    def runs(self, road):
        """The stretches of a road between junctions: where they start and end,
        what is there, and `mark`, the part that gets lines."""
        s = np.arange(0, road.length + 0.25, 0.5)
        s[-1] = road.length
        others = [q for q in self.roads if q is not road and q.strip.intersects(road.strip)]
        hit = np.zeros(len(s), bool)
        for lat in np.linspace(-road.half, road.half, 5):
            pts = shapely.points(road.at(s, lat))
            for q in others:
                hit |= shapely.intersects(q.strip, pts)
        edge = np.flatnonzero(np.diff(np.r_[1, hit, 1].astype(int)))
        out = []
        for i, j in zip(edge[::2], edge[1::2]):
            a, b = s[i], s[j - 1]
            if b - a < 8:
                continue
            run = {'span': (a, b), 'mark': [a, b], 'cross': [], 'stop': []}
            for end, at in enumerate((a, b)):
                inward = 1 if end == 0 else -1
                open_end = (a < 0.6) if end == 0 else (b > road.length - 0.6)
                near = [q for q in others if q.strip.distance(Point(road.at([at], 0)[0])) < road.half + 2]
                city = road.pave > 2 and any(q.pave > 2 for q in near)
                if open_end or not near:
                    run['mark'][end] = at + inward * 6
                elif city and self.arms(road, end, at) > 2 and b - a > 34:
                    run['cross'].append(at + inward * 5.7)
                    run['stop'].append((at + inward * 8.6, inward))
                    run['mark'][end] = at + inward * 8.4
                else:
                    run['mark'][end] = at + inward * 3
            if run['mark'][1] - run['mark'][0] > 3:
                out.append(run)
        return out

    def arms(self, road, end, at):
        """How many ways lead out of the junction at this end of a run: two
        roads that only meet at a corner are one road that turns."""
        tip = 0.0 if end == 0 else road.length
        if abs(at - tip) > road.half + 16:
            return 4
        p = road.at([tip], 0)[0]
        n = 1
        for q in self.roads:
            if q is not road and q.strip.distance(Point(p)) < 1:
                ends = min(np.linalg.norm(q.line[0] - p), np.linalg.norm(q.line[-1] - p))
                n += 1 if ends < q.half + 2 else 2
        return n


# --- Heights -----------------------------------------------------------------------

class Heights:
    """plan.height with the small changes this file makes to the land."""

    def __init__(self, net):
        self.net = net
        self.patches = []           # functions (x, y, z) -> z
        self.dips = np.zeros((0, 6))    # x, y, along x, along y, half width, depth of dropped kerbs
        self.dip_tree = None
        self.inner = P.LAND.buffer(-0.12)

    def top(self, x, y, beach=False):
        """Ground at x, y. At the quays' edges, where the plan drops to the sea
        bed, this is the height of the land side (beach=True: the sand's)."""
        x, y = np.array(x, float), np.array(y, float)
        ex, ey = x.copy(), y.copy()
        if beach:
            ex = np.minimum(ex, WEST_QUAY - 0.01)
        else:
            south = y < -540
            ex = np.where(south & (ex >= WEST_QUAY - 0.05), np.maximum(ex, WEST_QUAY + 0.01), ex)
            edge = np.flatnonzero(south & (x > WEST_QUAY - 0.05))
            if len(edge):
                pts = shapely.points(ex[edge], ey[edge])
                edge, pts = (q[shapely.distance(P.LAND.exterior, pts) < 0.1] for q in (edge, pts))
                if len(edge):
                    near = shapely.get_point(shapely.shortest_line(pts, self.inner), 1)
                    ex[edge], ey[edge] = shapely.get_x(near), shapely.get_y(near)
        z = P.height(ex, ey)
        for change in self.patches:
            z = change(x, y, z)
        return z

    def lift(self, x, y):
        """Height of pavements, blocks and land above `top`: 0.15, less at
        dropped kerbs, none where land meets a road without a kerb."""
        out = np.full(len(x), KERB)
        d, i = self.net.bare.query(np.column_stack([x, y]))
        bare = d - self.net.bare_half[i]
        soft = np.flatnonzero(bare < 1.7)
        if len(soft):
            walk = shapely.distance(self.net.walks, shapely.points(x[soft], y[soft])) < 0.03
            out[soft] = np.where(walk, KERB, KERB * np.clip(bare[soft] / 1.6, 0, 1))
        if self.dip_tree is not None:
            d, i = self.dip_tree.query(np.column_stack([x, y]))
            near = np.flatnonzero(d < 14)
            cx, cy, tx, ty, half, deep = self.dips[i[near]].T
            u = np.abs((x[near] - cx) * tx + (y[near] - cy) * ty)
            v = (x[near] - cx) * -ty + (y[near] - cy) * tx
            f = np.clip((half + 0.7 - u) / 0.7, 0, 1) * np.clip(1 - v / deep, 0, 1) * (v > -0.6)
            out[near] -= (KERB - 0.02) * f
        return out

    def land(self, x, y):
        return self.top(x, y) + self.lift(x, y)

    def add_dips(self, rows):
        self.dips = np.vstack([self.dips, rows])
        self.dip_tree = cKDTree(self.dips[:, :2])


# --- Laying things down ---------------------------------------------------------------

class Surface:
    """Triangles that decals can be draped over."""

    def __init__(self, mesh, materials):
        chunks = [p for (role, mat), ch in mesh.parts.items() if role == SOLID and mat in materials for p, _, _ in ch]
        self.t = np.vstack(chunks).reshape(-1, 3, 3)
        self.shape = shapely.polygons(self.t[:, :, :2])
        self.tree = shapely.STRtree(self.shape)
        a, b, c = self.t[:, 0], self.t[:, 1], self.t[:, 2]
        n = np.cross(b - a, c - a)
        n[np.abs(n[:, 2]) < 1e-9, 2] = 1e-9
        self.plane = np.column_stack([-n[:, 0] / n[:, 2], -n[:, 1] / n[:, 2], a[:, 2]])

    def z(self, i, x, y):
        a = self.t[i, 0]
        return self.plane[i, 2] + self.plane[i, 0] * (x - a[:, 0]) + self.plane[i, 1] * (y - a[:, 1])

    def lie(self, mesh, mat, xy, uv, col, up=0.025):
        """Lay quads xy (n, 4, 2) with uv (n, 4, 2) and colours (n, 4, 4): as
        they are where the ground under them is flat, else halved, and at last
        cut along the ground's triangles."""
        k = np.linspace(0, 1, 5)
        while len(xy):
            long = np.maximum(np.linalg.norm(xy[:, 1] - xy[:, 0], axis=1), np.linalg.norm(xy[:, 3] - xy[:, 0], axis=1))
            turned = np.linalg.norm(xy[:, 1] - xy[:, 0], axis=1) < np.linalg.norm(xy[:, 3] - xy[:, 0], axis=1)
            for q in (xy, uv, col):                         # the long side first
                q[turned] = np.roll(q[turned], -1, 1)
            fine = max(5, min(17, int(long.max() / 3) + 2))
            s, t = (g.ravel() for g in np.meshgrid(np.linspace(0, 1, fine), k[::2]))
            w = np.column_stack([(1 - s) * (1 - t), s * (1 - t), s * t, (1 - s) * t])
            pts = np.einsum('kc,ncd->nkd', w, xy)
            flat = pts.reshape(-1, 2)
            i, j = self.tree.query(shapely.points(flat), predicate='intersects')
            z = np.full(len(flat), np.nan)
            z[i] = self.z(j, *flat[i].T)
            z = z.reshape(len(xy), -1)
            corner = z[:, [0, fine - 1, 3 * fine - 1, 2 * fine]]
            # the two triangles a b c, a c d the quad is drawn with
            e = np.where((s >= t)[None], corner[:, :1] * (1 - s) + corner[:, 1:2] * (s - t) + corner[:, 2:3] * t,
                         corner[:, :1] * (1 - t) + corner[:, 3:4] * (t - s) + corner[:, 2:3] * s)
            ok = np.abs(z - e).max(1) < 0.015               # False where a point missed the surface
            tri = [0, 1, 2, 0, 2, 3]
            p = np.concatenate([xy[ok], corner[ok][:, :, None] + up], 2)[:, tri].reshape(-1, 3)
            mesh.tris(mat, p, uv[ok][:, tri].reshape(-1, 2), col[ok][:, tri].reshape(-1, 4), NOCOL)
            short = ~ok & (long < 9)
            self.drape(mesh, mat, *(q[short][:, tri].reshape(-1, 3, q.shape[2]) for q in (xy, uv, col)), up)
            rest = ~ok & ~short

            def halves(q):
                q = q[rest]
                m, n = (q[:, 0] + q[:, 1]) / 2, (q[:, 3] + q[:, 2]) / 2
                return np.concatenate([np.stack([q[:, 0], m, n, q[:, 3]], 1), np.stack([m, q[:, 1], q[:, 2], n], 1)])
            xy, uv, col = halves(xy), halves(uv), halves(col)

    def drape(self, mesh, mat, xy, uv, colour, up=0.025):
        """Flat triangles xy (n, 3, 2) with uv (n, 3, 2) and colours (n, 3, 4),
        cut along this surface's triangles and laid `up` metres above them."""
        xy, uv = np.asarray(xy, float).reshape(-1, 3, 2), np.asarray(uv, float).reshape(-1, 3, 2)
        if not len(xy):
            return
        colour = np.asarray(colour, float).reshape(len(xy), 3, -1)
        flat = shapely.polygons(xy)
        i, j = self.tree.query(flat, predicate='intersects')
        cut = shapely.intersection(flat[i], self.shape[j])
        good = (shapely.get_type_id(cut) == 3) & (shapely.area(cut) > 2e-4)
        i, j, cut = i[good], j[good], cut[good]
        if not len(cut):
            return
        count = shapely.get_num_coordinates(cut) - 1        # convex, so a fan fills it
        c = shapely.get_coordinates(cut)
        start = np.r_[0, np.cumsum(count + 1)[:-1]]
        which = np.repeat(np.arange(len(cut)), count - 2)
        k = np.concatenate([np.arange(1, n - 1) for n in count])
        p = np.stack([c[start[which]], c[start[which] + k], c[start[which] + k + 1]], 1)
        e, f = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
        area = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
        p[area < 0] = p[area < 0][:, ::-1]
        keep = np.abs(area) > 1e-5
        p, which = p[keep], which[keep]
        src, dst = i[which], j[which]
        q = p.reshape(-1, 2)
        src3, dst3 = np.repeat(src, 3), np.repeat(dst, 3)
        a, b, d = xy[src3, 0], xy[src3, 1], xy[src3, 2]
        det = (b[:, 0] - a[:, 0]) * (d[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (d[:, 0] - a[:, 0])
        s = ((q[:, 0] - a[:, 0]) * (d[:, 1] - a[:, 1]) - (q[:, 1] - a[:, 1]) * (d[:, 0] - a[:, 0])) / det
        t = ((b[:, 0] - a[:, 0]) * (q[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (q[:, 0] - a[:, 0])) / det
        w = np.column_stack([1 - s - t, s, t])[:, :, None]
        mesh.tris(mat, np.column_stack([q, self.z(dst3, q[:, 0], q[:, 1]) + up]), (uv[src3] * w).sum(1),
                  (colour[src3] * w).sum(1), NOCOL)


class Ink:
    """Collects flat decals (four corners, uv, colour) before they are laid."""

    def __init__(self):
        self.jobs = {}

    def quad(self, corners, uv, mat='gr_strips', alpha=1.0, colour='#ffffff', level=0):
        """corners a b c d counter-clockwise with their uv. level: higher ones
        lie on top of lower ones."""
        a, b, c, d = corners
        ua, ub, uc, ud = uv
        xy, tex, col = self.jobs.setdefault((level, mat), ([], [], []))
        xy.append((a, b, c, d))
        tex.append((ua, ub, uc, ud))
        al = np.broadcast_to(np.asarray(alpha, float), 4)
        k = rgb(colour)
        col.append([np.r_[k, q] for q in al])

    def ribbon(self, road, s0, s1, lat0, lat1, row, level=1, alpha=1.0, colour='#ffffff', repeat=1, start=None, step=None):
        """A strip along a road; row's v = 0 lies at lat1 (its left side).
        repeat: how many times the row fits across (as separate strips)."""
        s = road.stations(s0, s1, step)
        if step is None:
            s = road.straightened(s)
        v0, v1 = ROW[row]
        u = (s - (s0 if start is None else start)) / STRIP_LENGTH
        lats = np.linspace(lat0, lat1, repeat + 1)
        for la, lb in zip(lats, lats[1:]):
            right, left = road.at(s, la), road.at(s, lb)
            for i in range(len(s) - 1):
                self.quad((right[i], right[i + 1], left[i + 1], left[i]),
                          ((u[i], v1), (u[i + 1], v1), (u[i + 1], v0), (u[i], v0)), 'gr_strips', alpha, colour, level)

    def across(self, road, s0, s1, lat0, lat1, row, level=1, alpha=1.0):
        """A strip that runs across a road (stop lines, zebras, bay lines)."""
        v0, v1 = ROW[row]
        w = (lat1 - lat0) / STRIP_LENGTH
        c = road.at([s0, s1, s1, s0], [lat0, lat0, lat1, lat1])
        self.quad(c, ((0, v0), (0, v1), (w, v1), (w, v0)), 'gr_strips', alpha, '#ffffff', level)

    def stamp(self, name, x, y, w, h, up=(0, 1), level=2, alpha=1.0, colour='#ffffff', flip=False):
        """One picture of the decal atlas, w x h metres, its top towards `up`."""
        j, i = divmod(DECALS.index(name), 4)
        e = 0.004
        u0, u1, v0, v1 = i / 4 + e, (i + 1) / 4 - e, j / 4 + e, (j + 1) / 4 - e
        if flip:
            u0, u1 = u1, u0
        up = np.asarray(up, float) / math.hypot(*up)
        side = np.array([up[1], -up[0]]) * w / 2
        up = up * h / 2
        c = np.array([x, y])
        self.quad((c - side - up, c + side - up, c + side + up, c - side + up),
                  ((u0, v1), (u1, v1), (u1, v0), (u0, v0)), 'gr_decals', alpha, colour, level)

    def lay(self, mesh, surface, base=0.026, gap=0.008):
        for (level, mat), (xy, uv, col) in sorted(self.jobs.items()):
            surface.lie(mesh, mat, *(np.array(q, float) for q in (xy, uv, col)), base + gap * level)


# --- Kerbs --------------------------------------------------------------------------

def rings(shape):
    """Border rings, open, with the shape on their left."""
    for g in parts(shape):
        g = shapely.geometry.polygon.orient(g)
        for ring in (g.exterior, *g.interiors):
            yield np.array(ring.coords)[:-1]


def cut_ring(c, extra=None):
    """A ring with points added where it crosses the grid and at `extra`."""
    closed = np.vstack([c, c[:1]])
    long = np.linalg.norm(np.diff(closed, axis=0), axis=1)
    s = np.r_[0, np.cumsum(long)]
    more = [s[:-1]]
    for k in (0, 1):
        a, b = closed[:-1, k], closed[1:, k]
        for i in np.flatnonzero(np.abs(b - a) > 1e-6):
            lo, hi = sorted((a[i], b[i]))
            g = np.arange(math.ceil(lo / CELL), math.floor(hi / CELL) + 1) * CELL
            more.append(s[i] + (g - a[i]) / (b[i] - a[i]) * long[i])
    if extra is not None and len(extra):
        line = LineString(closed)
        pts = shapely.points(extra)
        near = pts[shapely.distance(line, pts) < 0.12]
        more.append(shapely.line_locate_point(line, near))
    q = np.sort(np.concatenate(more))
    q = q[(q >= 0) & (q < s[-1] - 0.02)]
    keep = np.r_[True, np.diff(q) > 0.02]
    q = q[keep]
    return np.column_stack([np.interp(q, s, closed[:, k]) for k in (0, 1)]), q


def offset_ring(c, by):
    """The ring moved `by` metres to its right, corners mitred."""
    d = np.roll(c, -1, 0) - c
    d /= np.linalg.norm(d, axis=1)[:, None]
    n = np.column_stack([d[:, 1], -d[:, 0]])
    m = n + np.roll(n, 1, 0)
    m /= np.maximum((m * n).sum(1), 0.5)[:, None]
    return c + m * by


KERB_PAINT = {'red': '#b5382c', 'yellow': '#d9a92e'}


def kerbs(mesh, net, heights):
    """Kerb stones and gutters along every raised edge. Returns the areas they
    fill inside and outside the tar, so the surfaces beside them leave room."""
    raised = net.walks.union(net.median)
    shapely.prepare(raised)
    dips = heights.dips
    ends = np.vstack([dips[:, :2] + dips[:, 2:4] * (k * dips[:, 4:5] + e) for k in (-1, 1) for e in (0, k * 0.7)])
    inner, outer = [], []
    rng = np.random.default_rng(5)
    for c in rings(net.paved):
        c, run = cut_ring(c, ends)
        n = len(c)
        out, back = offset_ring(c, KERB_WIDTH), offset_ring(c, -GUTTER_WIDTH)
        mid = (c + np.roll(c, -1, 0)) / 2
        d = np.roll(c, -1, 0) - c
        side = np.column_stack([d[:, 1], -d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None]
        on = shapely.contains(raised, shapely.points(mid + side * 0.1))
        if not on.any():
            continue
        island = shapely.contains(net.median, shapely.points(mid + side * 0.1))
        road, top, inside = heights.top(*c.T), heights.top(*out.T) + heights.lift(*out.T), heights.top(*back.T)
        lip = heights.top(*c.T) + heights.lift(*c.T)
        dip = np.full(n, 99.0)
        if heights.dip_tree is not None:
            dip = heights.dip_tree.query(mid)[0]
        paint = None
        for i in np.flatnonzero(on):
            k = (i + 1) % n
            if run[i] % 40 < 10 or paint is None:           # a new mood for the kerb now and then
                paint = rng.choice(['', '', '', '', 'red', 'yellow'])
            near = 3.2 < dip[i] < 12 and not island[i]
            stone = rgb(KERB_PAINT['red' if rng.random() < 0.6 else paint or 'red']) * 1.2 if near and paint else rgb('#d9d5ca')
            u0, u1 = run[i] / 10, (run[i] + np.linalg.norm(d[i])) / 10
            a, b, a2, b2, a3, b3 = c[i], c[k], out[i], out[k], back[i], back[k]
            dark = np.r_[[stone * 0.42] * 2, [stone * 0.85], [stone * 0.42], [stone * 0.85] * 2]
            t = [(u0, 0.03), (u1, 0.03), (u1, 0), (u0, 0.03), (u1, 0), (u0, 0)]
            A, B, C, D = (*b, road[k] - 0.05), (*a, road[i] - 0.05), (*a, lip[i]), (*b, lip[k])
            mesh.tris('gr_concrete', [A, B, C, A, C, D], t, dark)
            q = [(*a, lip[i]), (*a2, top[i]), (*b2, top[k]), (*b, lip[k])]
            q = [q[3], q[0], q[1], q[3], q[1], q[2]]
            mesh.tris('gr_concrete', q, [(u1, 0), (u0, 0), (u0, .03), (u1, 0), (u0, .03), (u1, .03)], stone)
            q = [(*a3, inside[i]), (*a, road[i]), (*b, road[k]), (*b3, inside[k])]
            g0, g1 = rgb('#b3aea2'), rgb('#6f6a60')
            mesh.tris('gr_concrete', [q[0], q[1], q[2], q[0], q[2], q[3]],
                      [(u0, .2), (u0, .25), (u1, .25), (u0, .2), (u1, .25), (u1, .2)],
                      np.array([g0, g1, g1, g0, g1, g0]))
            inner.append(Polygon([a3, b3, b, a]))
            outer.append(Polygon([a, b, b2, a2]))
    return tuple(unary_union([g for q in side for g in parts(q)]) for side in (inner, outer))


def dropped_kerbs(net):
    """A dip at both ends of every zebra crossing."""
    rows = []
    for road, runs in zip(net.roads, net.free):
        for run in runs:
            for s in run['cross']:
                for side in (-1, 1):
                    p = road.at([s], side * road.half)[0]
                    if net.walks.distance(Point(p)) < 0.2:
                        t = road.heading(s) * -side         # the kerb's left side is the pavement
                        t = -t if (-t[1], t[0]) @ (road.at([s], side * (road.half + 1))[0] - p) < 0 else t
                        rows.append((*p, *t, 1.5, 1.5))
    return np.array(rows)


# --- Street markings ------------------------------------------------------------------

def markings(ink, net):
    rng = np.random.default_rng(17)
    for road, runs in zip(net.roads, net.free):
        kind, h = road.kind, road.half
        for run in runs:
            a, b = run['mark']
            if kind == 'dirt':
                continue
            wear(ink, road, run, rng)
            if kind in ('street', 'coast'):
                ink.ribbon(road, a, b, -0.18, 0.18, 'double')
            elif kind == 'avenue':
                ink.ribbon(road, a, b, -0.18, 0.18, 'double')
                for side in (-1, 1):
                    ink.ribbon(road, a, b, side * 3.35 - 0.06, side * 3.35 + 0.06, 'dash')
                    ink.ribbon(road, a + 6, b - 6, side * 6.5 - 0.06, side * 6.5 + 0.06, 'white')
            elif kind == 'boulevard':
                for side in (-1, 1):
                    ink.ribbon(road, a, b, side * 1.95 - 0.06, side * 1.95 + 0.06, 'yellow')
                    ink.ribbon(road, a, b, side * 5.55 - 0.06, side * 5.55 + 0.06, 'dash')
            elif kind == 'hill':
                ink.ribbon(road, a, b, -0.18, 0.18, 'double')
                for side in (-1, 1):
                    ink.ribbon(road, a, b, side * 3.75 - 0.06, side * 3.75 + 0.06, 'white')
            if kind == 'coast':                             # a bike lane by the sea, parking by the houses
                ink.ribbon(road, a, b, 3.9, 4.02, 'white')
                for s in np.arange(a + 14, b - 8, 45):
                    ink.stamp('bike', *road.at([s], 5.0)[0], 1.0, 1.7, road.heading(s))
                bays(ink, road, a + 5, b - 5, -1, 3.75)
            if kind == 'street':
                for side in (-1, 1):
                    bays(ink, road, a + 5, b - 5, side, 3.5)
            if kind == 'boulevard':
                for side in (-1, 1):
                    stop = bus_stop(ink, road, a, b, side, 9.4) if b - a > 80 else None
                    bays(ink, road, a + 5, b - 5, side, 9.4, stop)
            if kind == 'avenue' and b - a > 90:
                bus_stop(ink, road, a, b, 1, 6.5)
                bus_stop(ink, road, a, b, -1, 6.5)
            for s in run['cross']:
                w = h - 0.75
                w = math.floor(w * 2) / 2 + 0.25
                ink.across(road, s - 1.5, s + 1.5, -w, w, 'zebra')
                for side in (-1, 1):
                    p, q = road.at([s, s], [side * h, side * (h + 1)])
                    if net.walks.distance(Point(p)) < 0.2:
                        ink.stamp('tactile', *(p + (q - p) * 0.85), 2.8, 0.8, q - p, 0)
            for s, inward in run['stop']:
                # traffic keeps right: its lanes lie on the side that is right when driving out
                right = inward
                low = 1.95 if kind == 'boulevard' else 0.18
                high = {'boulevard': 9.2, 'avenue': 6.5, 'street': 3.5, 'coast': 3.85}.get(kind, h - 0.5)
                lo, hi = sorted((right * low, right * high))
                ink.across(road, s - 0.22, s + 0.22, lo, hi, 'white')
                out = road.heading(s) * -inward
                lanes = [(low + high) / 2] if kind in ('street', 'coast') else [low + (high - low) * f for f in (0.26, 0.76)]
                if b - a < 45 or kind == 'lane':
                    continue
                for n, lat in enumerate(lanes):
                    name = 'straight' if len(lanes) == 1 else ('left', 'right')[n] if rng.random() < 0.5 else 'straight'
                    if len(lanes) == 1 and rng.random() < 0.55:
                        continue
                    for back in (6.5, 24) if kind != 'street' else (6.5,):
                        ink.stamp(name, *road.at([s + inward * back], right * lat)[0], 1.25, 3.6, out)
                if kind == 'street' and rng.random() < 0.3:
                    ink.stamp('stop', *road.at([s + inward * 3.4], right * lanes[0])[0], 2.2, 2.0, out)


def bays(ink, road, a, b, side, lat, skip=None):
    """Kerbside parking: a tick between cars and a T at its end."""
    count = int((b - a) // 5.8)
    if count < 2:
        return
    first = (a + b - count * 5.8) / 2
    end = road.half - GUTTER_WIDTH - 0.05
    for k in range(count + 1):
        s = first + k * 5.8
        if skip and skip[0] - 1 < s < skip[1] + 1:
            continue
        lo, hi = sorted((side * lat, side * end))
        ink.across(road, s - 0.05, s + 0.05, lo, hi, 'white')
        x, y = road.at([s], 0)[0]
        if -360 < x < 520 and y > -300:                     # only the centre gets its Ts repainted
            ink.ribbon(road, s - 0.5, s + 0.5, side * lat - 0.05, side * lat + 0.05, 'white')


def bus_stop(ink, road, a, b, side, lat):
    """A marked box where the bus pulls in, past the junction it has crossed."""
    s0 = a + 12 if side < 0 else b - 12 - 17
    s1 = s0 + 17
    edge = road.half - GUTTER_WIDTH - 0.12
    ink.ribbon(road, s0, s1, side * lat + side * 0.15 - 0.07, side * lat + side * 0.15 + 0.07, 'box')
    ink.ribbon(road, s0, s1, side * edge - 0.07, side * edge + 0.07, 'box')
    for s in (s0, s1):
        lo, hi = sorted((side * lat, side * edge))
        ink.across(road, s - 0.07, s + 0.07, lo, hi, 'box')
    mid = side * (lat + edge) / 2
    ink.stamp('bus', *road.at([s0 + 8.5], mid)[0], 1.6, 4.5, road.heading(s0 + 8) * -side)
    return s0, s1


LANES = {'boulevard': (3.75, 7.35), 'avenue': (1.75, 5.0), 'street': (1.8,), 'coast': (1.95,), 'hill': (1.95,), 'lane': (1.8,)}


def wear(ink, road, run, rng):
    """What years of traffic leave: dark wheel tracks, oil, cracks, patches."""
    a, b = run['span']
    end = road.half - (GUTTER_WIDTH if road.pave else 0.2)
    for lat in LANES[road.kind]:
        for side in (-1, 1):
            k = float(rng.uniform(0.65, 1.0))
            ink.ribbon(road, a - 2.0, b + 2.0, side * lat - 1.6, side * lat + 1.6, 'wear', 0, k, start=float(rng.random() * 12))
    for s, inward in run['stop']:                           # engines drip while they wait
        for lat in LANES[road.kind]:
            for back in (2.5, 8.5):
                p = road.at([s + inward * (back + rng.uniform(-1, 1))], inward * lat)[0]
                ink.stamp('oil', *p, rng.uniform(1.0, 1.7), rng.uniform(2, 3.8), road.heading(s), 1, rng.uniform(0.35, 0.7))
        if rng.random() < 0.35:
            p = road.at([s + inward * 9], inward * LANES[road.kind][0])[0]
            ink.stamp('skid', *p, 2.0, rng.uniform(9, 15), road.heading(s), 1, 0.6)
        for side in (-1, 1):                                # a storm drain before the crossing
            p = road.at([s + inward * 1.5], side * (road.half - 0.27))[0]
            if road.pave > 2:
                ink.stamp('grate', *p, 0.42, 0.95, road.heading(s), 2)
    for s in np.arange(a + rng.uniform(3, 14), b - 3, 19):
        lat = rng.uniform(-end + 1.6, end - 1.6)
        t = road.heading(s)
        what = rng.random()
        if what < 0.34:
            w, h = rng.uniform(1.4, 3.0), rng.uniform(2.0, 7.0)
            ink.stamp('patch', *road.at([s], np.clip(lat, -end + w / 2, end - w / 2))[0], w, h, t, 0, rng.uniform(0.35, 0.8),
                      '#ffffff', bool(rng.random() < 0.5))
        elif what < 0.62:
            q = rng.normal(0, 1, 2)
            ink.stamp(('crack', 'web')[int(rng.random() < 0.4)], *road.at([s], lat)[0], 3.0, rng.uniform(3, 5), q, 1, rng.uniform(0.6, 1))
        elif what < 0.76 and road.pave > 2:
            ink.stamp('manhole', *road.at([s], lat * 0.5)[0], 0.8, 0.8, t, 2)
        elif road.kind in ('street', 'coast') or what < 0.85:
            ink.stamp('oil', *road.at([s], (end - 1.1) * (-1 if road.kind == 'coast' else rng.choice([-1, 1])))[0],
                      rng.uniform(0.9, 1.5), rng.uniform(1, 2.2), t, 1, rng.uniform(0.3, 0.65))


# --- Blocks and land -------------------------------------------------------------------

def land_colour(x, y, z):
    """What grows on open land: golden grass, olive scrub in the damp folds,
    red and chalky soil where nothing grows."""
    a, b = P.fbm(x, y, 130, 71, 4), P.fbm(x, y, 34, 72, 3)
    wet, soil = P.fbm(x, y, 210, 74, 3), P.fbm(x, y, 75, 75, 4)
    dry = smooth((x - 450) / 160) * smooth((y - 120) / 160)

    def over(c, colour, t):
        t = np.clip(t, 0, 1)[:, None]
        return c * (1 - t) + rgb(colour) * t
    c = mix('#cdb989', '#8d8c66', smooth((a - 0.40) * 5 + (b - 0.5) * 2.4) * (1 - 0.65 * dry))
    c = over(c, '#7b8262', 0.70 * smooth((wet - 0.50) * 6 + (b - 0.5) * 2) * (1 - 0.9 * dry))
    c = over(c, '#b3906f', 0.65 * smooth((soil - 0.57) * 8 + (b - 0.5) * 2))
    c = over(c, '#dccfb4', 0.55 * smooth((0.36 - soil) * 9 + (b - 0.5) * 2))
    c = over(c, '#b99e7c', 0.45 * smooth((b - 0.58) * 6))
    c = over(c, '#ddc79c', smooth((3.6 - z) / 2.2) * (x < WEST_QUAY))
    return c * (0.80 + 0.40 * P.fbm(x, y, 60, 73, 3))[:, None]


def dirtied(x, y, seed=81, deep=0.22):
    """Brightness that wanders over tens of metres: old stains and repairs."""
    return 1 - deep + 2 * deep * P.fbm(x, y, 26, seed, 3)


# surface -> (material, colour)
FLOORS = {'concrete': ('gr_concrete', '#d6d1c5'), 'pale': ('gr_concrete', '#eee3cf'), 'dark': ('gr_asphalt', '#e8e4dc'),
          'slabs': ('gr_slabs', '#e6e0d4'), 'pavers': ('gr_pavers', '#dccfba'), 'warm': ('gr_pavers', '#d6bfa8'),
          'lawn': ('gr_lawn', '#d4d6b6'), 'scrub': ('gr_land', '#a59c7c'), 'dirt': ('gr_land', '#b8a284'),
          'gravel': ('gr_gravel', '#e0d5bf'), 'yellow': ('gr_land', '#c3b595')}
# district -> (front, what the rest of a block is made of, with weights)
MIX = {'Downtown': ('slabs', {'concrete': 4, 'dark': 3, 'pavers': 2}),
       'Midtown': ('slabs', {'concrete': 3, 'warm': 3, 'dark': 2, 'lawn': 2}),
       'Palm Shore': ('pale', {'lawn': 5, 'pale': 3, 'warm': 2, 'gravel': 1}),
       'Southside': ('concrete', {'concrete': 4, 'scrub': 3, 'dirt': 2, 'dark': 2, 'lawn': 1}),
       'Eastworks': ('concrete', {'concrete': 5, 'dark': 3, 'gravel': 3, 'dirt': 1}),
       'Port': ('concrete', {'concrete': 6, 'dark': 3, 'gravel': 1}),
       'Under': ('concrete', {'dark': 6, 'dirt': 1}),
       'Vista Heights': ('lawn', {'lawn': 5, 'scrub': 2}),
       'Dry Flats': ('dirt', {'yellow': 1})}


def between(x0, y0, x1, y1):
    return box(min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


# Open places with a plan of their own: (name, surface, shape). Later ones lie
# over earlier ones; street.py furnishes them and keeps weeds off them.
QUAY_LANE = unary_union([between(235, -646, 512, -637), between(361, -637, 369, -545)])
MEET = between(300, -694, 428, -604)                        # the car-meet lot on South Quay
TRUCKS = between(255, -694, 293, -604)                      # food trucks
YARD = between(436, -694, 502, -652)                        # boats on the hard
QUAY_GREENS = [between(246, -598, 355, -553), between(375, -598, 503, -580), between(436, -630, 502, -604)]
QUAY_WALK = unary_union([between(230, -712, 520, -698), between(230, -712, 251, -650)])
MARKET_HALL = between(384, -576, 494, -553)                 # the old customs shed, now a market
UNDERDECK = between(100.5, -284, 219.5, -196)               # skate park below the freeway
PARKING = between(-40, -250, 78, -198)
GARDEN = between(242, -250, 358, -198)
DEPOT = between(382, -250, 505, -198)
PILLAR_ROW = between(242, -273.5, 358, -250.2)              # the night market below the freeway
ROW_GREEN = between(242, -285.5, 358, -273.5)
PARKING_SOUTH = between(-42, -286, 78, -250.2)
PARK_AND_RIDE = between(382, -286, 505, -250.2)


def _corner(x0, x1, ramp):
    """The green between a road's pavement and the ramp beside it."""
    lane = LineString(P.curve([tuple(map(float, q)) for q in ramp], 4.0)).buffer(4.4)
    return between(x0, -250, x1, -193).difference(lane)


# Harbor Junction, where the freeway meets the city: the gateway sign and the hoop
GATE_EAST = _corner(533.6, 571.5, [(700, -245), (640, -238), (572, -224), (529, -204.5)])
GATE_WEST = _corner(474, 506.4, [(340, -245), (400, -238), (468, -224), (511, -204.5)]).difference(between(470, -251, 491.5, -222))
OVERPASS = unary_union([between(-338, -296, -84, -243), between(-338, -243, -119, -216)])      # the green strip in Midtown
OVERPASS_WALK = [(-339, -226), (-300, -240), (-262, -268), (-222, -271), (-180, -282), (-130, -274), (-84, -286)]
COURT = between(-236, -291, -208, -276)
SWAP = between(572, -247, 696, -198)                        # the swap meet beside the impound yard
SITES = [
    ('overpass', 'lawn', OVERPASS), ('swap', 'gravel', SWAP),
    ('overpass_walk', 'gravel', LineString(P.curve([tuple(map(float, q)) for q in OVERPASS_WALK], 4.0)).buffer(1.7).simplify(0.05)),
    ('overpass_shade', 'gravel', OVERPASS.intersection(P.freeway().buffer(-1.5))),        # no grass grows under the deck
    ('court', 'pale', COURT),
    ('plate', 'warm', between(186, -712, 520, -549)),
    ('walk', 'pavers', QUAY_WALK), ('trucks', 'gravel', TRUCKS), ('yard', 'concrete', YARD),
    ('hall', 'slabs', MARKET_HALL.buffer(4, join_style='mitre')),
    *((f'green_{k}', 'lawn', q) for k, q in enumerate(QUAY_GREENS)),
    ('meet_edge', 'pale', unary_union([MEET, QUAY_LANE]).buffer(0.45, join_style='mitre')), ('meet', 'dark', MEET), ('lane', 'dark', QUAY_LANE),
    ('skate', 'pale', UNDERDECK), ('parking', 'dark', PARKING), ('garden', 'lawn', GARDEN),
    ('garden_path', 'gravel', unary_union([between(242, -226, 358, -222), between(298, -250, 302, -198)])),
    ('depot', 'concrete', DEPOT), ('row', 'pavers', PILLAR_ROW), ('row_green', 'lawn', ROW_GREEN),
    ('parking_south', 'dark', PARKING_SOUTH), ('park_and_ride', 'dark', PARK_AND_RIDE),
    ('gate_east', 'lawn', GATE_EAST), ('gate_west', 'lawn', GATE_WEST),
]


def sites_area():
    return unary_union([q for _, _, q in SITES])


def lay_sites(mesh, heights, land):
    """The floors of all SITES, each cut out of those below it."""
    left = land
    for name, surface, shape in reversed(SITES):
        floor(mesh, heights, surface, shape.intersection(left), deep=0.16)
        left = left.difference(shape)
    for shape in (*QUAY_GREENS, GARDEN, ROW_GREEN, GATE_EAST, GATE_WEST, OVERPASS.difference(COURT)):
        edging(mesh, heights, shape.intersection(land))


def edging(mesh, heights, shape, colour='#d9d0be'):
    """A low kerb round a lawn."""
    for c in rings(shape.buffer(-0.12, join_style='mitre')):
        c, _ = cut_ring(c)
        path = np.column_stack([c, heights.land(c[:, 0], c[:, 1])])
        mesh.sweep('gr_concrete', path, [(0.12, -0.1), (0.12, 0.13), (-0.12, 0.13), (-0.12, -0.1)], colour, closed=True)


def stroke(ink, a, b, width=0.1, row='white', level=1, alpha=0.9):
    """A painted line from a to b."""
    a, b = np.array(a, float), np.array(b, float)
    long = np.linalg.norm(b - a)
    n = np.array([-(b - a)[1], (b - a)[0]]) / long * width / 2
    v0, v1 = ROW[row]
    u = long / STRIP_LENGTH
    ink.quad((a - n, b - n, b + n, a + n), ((0, v1), (u, v1), (u, v0), (0, v0)), 'gr_strips', alpha, level=level)


def bay_row(x0, x1, y, deep, wide=2.75):
    """Parking bays along x, open at y and `deep` metres deep (minus: south):
    the middle of every bay."""
    n = int((x1 - x0) // wide)
    first = (x0 + x1 - n * wide) / 2
    return [(first + (k + 0.5) * wide, y + deep / 2) for k in range(n)]


# Rows of bays: (x0, x1, open edge y, depth). street.py parks cars in them.
MEET_ROWS = [(304, 359, -609.5, 5.2), (371, 424, -609.5, 5.2), (308, 420, -636.5, 5.2), (308, 420, -626.1, -5.2), (308, 420, -646.5, -5.2)]
PARKING_ROWS = [(-36, 74, -245, -5.0), (-30, 14, -224.5, 5.0), (-30, 14, -214.5, -5.0), (28, 70, -224.5, 5.0), (28, 70, -214.5, -5.0),
                (-38, 74, -274.6, 5.0), (-38, 74, -280.8, -5.0)]
RIDE_ROWS = [(384, 503, -274.6, 5.0), (384, 503, -280.8, -5.0)]


def paint_sites(ink):
    """Bays, arrows and tyre marks on the lots that SITES lays."""
    rng = np.random.default_rng(31)
    for x0, x1, y, deep in MEET_ROWS + PARKING_ROWS + RIDE_ROWS:
        spots = bay_row(x0, x1, y, deep)
        for x in [q[0] - 1.375 for q in spots] + [spots[-1][0] + 1.375]:
            stroke(ink, (x, y), (x, y + deep), 0.1)
        for x, mid in spots:
            if rng.random() < 0.45:
                ink.stamp('oil', x, mid, 1.2, rng.uniform(1.2, 2.4), (0, 1), 1, rng.uniform(0.3, 0.7))
    # the show floor: a ring for burnouts, slanted bays round it, a chequered line
    cx, cy = 364, -674
    ring = [(cx + 13 * math.cos(a), cy + 13 * math.sin(a)) for a in np.linspace(0, math.tau, 33)]
    for a, b in zip(ring, ring[1:]):
        stroke(ink, a, b, 0.22, 'yellow', 2)
    for a in np.arange(16) * math.tau / 16:              # a sun in the middle of the ring
        c, q = np.array([cx, cy]), np.array([math.cos(a), math.sin(a)])
        stroke(ink, c + q * 8.2, c + q * (10.6 if round(a * 16 / math.tau) % 2 else 11.6), 0.5, 'white', 2)
    for k in range(9):
        a = rng.uniform(0, math.tau)
        r = rng.uniform(5, 10.5)
        ink.stamp('skid', cx + r * math.cos(a), cy + r * math.sin(a), 1.9, rng.uniform(7, 12), (-math.sin(a), math.cos(a)), 1, 0.9)
    for side in (-1, 1):
        for k in range(12):
            x = cx + side * (19 + 3.4 * k)
            for y0, y1 in ((-690, -684.4), (-664, -658.4)):
                stroke(ink, (x, y0), (x + side * 1.6, y1), 0.1)
    for k in range(16):
        for j in (0, 1):
            if (k + j) % 2:
                stroke(ink, (432 - 0.5 - j, -646 + k * 0.56), (432 - 0.5 - j, -645.44 + k * 0.56), 1.0, 'white', 2)
    for x, up in ((262, (1, 0)), (470, (-1, 0))):
        ink.stamp('straight', x, -643.7 if up[0] > 0 else -639.3, 1.3, 4, up)
    for x0, x1 in ((240, 356), (374, 508)):
        stroke(ink, (x0, -641.5), (x1, -641.5), 0.12, 'dash')
    x0, y0, x1, y1 = COURT.buffer(-0.6).bounds              # the ball court
    mid = (x0 + x1) / 2
    lines = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0)), ((mid, y0), (mid, y1))]
    for x, d in ((x0, 1), (x1, -1)):
        y = (y0 + y1) / 2
        lines += [((x, y - 2.45), (x + d * 5.8, y - 2.45)), ((x + d * 5.8, y - 2.45), (x + d * 5.8, y + 2.45)), ((x + d * 5.8, y + 2.45), (x, y + 2.45))]
        arc = [(x + d * (1.6 + 6.6 * math.cos(a)), y + 6.6 * math.sin(a)) for a in np.linspace(-1.5, 1.5, 13)]
        lines += zip(arc, arc[1:])
    ring = [(mid + 1.8 * math.cos(a), (y0 + y1) / 2 + 1.8 * math.sin(a)) for a in np.linspace(0, math.tau, 13)]
    for a, b in (*lines, *zip(ring, ring[1:])):
        stroke(ink, a, b, 0.09, 'yellow')
    ink.stamp('slow', 363, -570, 2.0, 3.6, (0, -1))
    for x, y, up in ((400, -277.7, (1, 0)), (470, -277.7, (1, 0)), (-20, -277.7, (1, 0)), (50, -277.7, (1, 0)), (21, -205, (0, -1)), (-34, -232, (0, 1)), (74, -232, (0, 1)), (21, -232, (0, -1))):
        ink.stamp('straight', x, y, 1.2, 3.4, up)
    for area, n in ((MEET, 40), (PARKING, 26), (DEPOT, 26), (PARK_AND_RIDE, 22), (PARKING_SOUTH, 22), (UNDERDECK, 16), (YARD, 10)):
        x0, y0, x1, y1 = area.bounds
        for _ in range(n):
            x, y = rng.uniform(x0 + 3, x1 - 3), rng.uniform(y0 + 3, y1 - 3)
            name = ('patch', 'crack', 'web', 'oil', 'manhole')[rng.choice(5, p=(0.3, 0.3, 0.15, 0.2, 0.05))]
            w = 0.8 if name == 'manhole' else rng.uniform(1.6, 4)
            ink.stamp(name, x, y, w, w, rng.normal(0, 1, 2) if name in ('crack', 'web') else (0, 1), 0, rng.uniform(0.4, 0.8))


def block_style(block):
    x, y = block.representative_point().coords[0]
    if block.area > 60000 and y > 200 and not block.contains(Point(-205, 200)):
        return 'Hills'
    if P.freeway().intersection(block).area > 0.12 * block.area and y < -150 and x > -60:
        return 'Under'
    name = P.district_at(x, y)
    if name == 'The Crest':
        return 'Hills'
    if name:
        return name
    return 'Midtown' if x > -370 and y < 330 else 'Palm Shore' if y < 250 else 'Vista Heights'


def parcels(block, rng):
    """The block's yards: lots of 18-32 m along its long side, two deep."""
    box_ = block.minimum_rotated_rectangle
    c = np.array(box_.exterior.coords)[:4]
    u, v = c[1] - c[0], c[3] - c[0]
    if np.linalg.norm(v) > np.linalg.norm(u):
        c, u, v = np.roll(c, -1, 0), v, -u
        c = np.vstack([c, c])
    o, lu, lv = c[0], np.linalg.norm(u), np.linalg.norm(v)
    u, v = u / lu, v / lv
    mid = rng.uniform(0.47, 0.53)
    for half in (0, 1):
        t = 0.0
        while t < lu:
            w = rng.uniform(18, 32)
            if lu - t - w < 14:
                w = lu - t
            q = [o + u * a + v * lv * b for a, b in ((t, half * mid), (t + w, half * mid), (t + w, mid + half * (1 - mid)),
                                                     (t, mid + half * (1 - mid)))]
            yield Polygon(q).intersection(block)
            t += w


def floor(mesh, heights, name, shape, cell=CELL, z=None, deep=0.2, turn=0.0):
    mat, colour = FLOORS[name]
    if name == 'lawn':
        def tint(x, y):
            return mix('#ffffff', '#e6cf9a', smooth((P.fbm(x, y, 34, 85, 3) - 0.42) * 4)) * dirtied(x, y, 86, 0.14)[:, None]
    else:
        def tint(x, y):
            return dirtied(x, y, 81, deep)
    mesh.poly(mat, shape, z or heights.land, colour, cell=cell, tint=tint, turn=turn)


def blocks(mesh, heights, shapes, keep_out):
    """City blocks. Returns the open land that `hills` lays."""
    wild = []
    rng = np.random.default_rng(23)
    lay_sites(mesh, heights, unary_union(shapes).difference(keep_out))
    sites = sites_area()
    for block in shapes:
        style = block_style(block)
        if style == 'Hills' or block.area > 300000:
            port, marina = box(520, -900, 913.5, -500), box(WEST_QUAY, -900, 520, -500)
            floor(mesh, heights, 'concrete', block.intersection(port))
            floor(mesh, heights, 'warm', block.intersection(marina).difference(sites))
            wild.append(block.difference(unary_union([port, marina])))
            continue
        if block.contains(Point(P.LOTS['park'][:2])) or block.contains(Point(P.LOTS['square'][:2])):
            continue                                        # these have their own builders
        front, rest = MIX[style]
        x0, y0, x1, y1 = block.bounds
        gx, gy = (q.ravel() for q in np.meshgrid(np.linspace(x0, x1, 9), np.linspace(y0, y1, 9)))
        cell = 2 * CELL if np.ptp(P.height(gx, gy)) < 0.04 else CELL       # level ground needs fewer pieces
        ground = block.difference(keep_out).difference(sites)
        if style == 'Under':                                # old tar below the freeway
            deck = P.freeway().buffer(2.5)
            floor(mesh, heights, 'dark', ground.intersection(deck), cell, deep=0.3)
            block, ground = block.difference(deck), ground.difference(deck)
        core = block.buffer(-5.0 if style in ('Downtown', 'Midtown', 'Palm Shore') else -2.5, join_style='mitre')
        floor(mesh, heights, front, ground.difference(core), cell)
        if style == 'Dry Flats':
            wild.append(core.intersection(ground))
            continue
        names, weight = list(rest), np.array(list(rest.values()), float)
        by = {}
        for yard in parcels(core, rng) if core.area < 45000 and not core.is_empty else [core]:
            by.setdefault(rng.choice(names, p=weight / weight.sum()), []).append(yard)
        for name, yards in by.items():
            floor(mesh, heights, name, unary_union(yards).intersection(ground), cell)
    return unary_union(wild)


# --- Hills ----------------------------------------------------------------------------

# Viewpoints: road, a point on it, side (1 = left), length and depth of the lay-by
PULLOUTS = [('Canyon Road', (250, 500), 1, 40, 8.5), ('Crest Drive', (32, 512), -1, 36, 8.0)]


class Pullout:
    """A lay-by beside a hill road, level with it; the slope below is filled."""

    def __init__(self, net, name, at, side, length, depth):
        self.road = next(q for q in net.roads if q.name == name)
        self.side = side
        line = LineString(self.road.line)
        self.s = line.project(Point(at))
        a, b, h = self.s - length / 2, self.s + length / 2, self.road.half
        s = np.array([a - 9, *self.road.stations(a, b, 6), b + 9])
        lat = np.full(len(s), h + depth)
        lat[[0, -1]] = h - 0.4
        self.outer = self.road.at(s, side * lat)
        self.shape = Polygon(np.vstack([self.outer, self.road.at(s, side * (h - 0.4))[::-1]])).buffer(0)
        self.span, self.depth = (a, b), depth

    def level(self, x, y, z):
        d = shapely.distance(self.shape, shapely.points(x, y))
        near = np.flatnonzero(d < 13)
        if len(near):
            line = LineString(self.road.line)
            s = shapely.line_locate_point(line, shapely.points(x[near], y[near]))
            c = self.road.at(s, 0)
            w = 1 - smooth(d[near] / 13)
            z = z.copy()
            z[near] = z[near] * (1 - w) + P.height(c[:, 0], c[:, 1]) * w
        return z


def side_profile(heights, road, s, side, lats):
    """Ground beside a road relative to the road, (stations, lats)."""
    n = len(lats)
    p = road.at(np.repeat(s, n), side * np.tile(lats, len(s)))
    c = road.at(s, 0)
    return heights.top(p[:, 0], p[:, 1]).reshape(len(s), n) - heights.top(c[:, 0], c[:, 1])[:, None]


def spans(flags, least):
    """Runs of True at least `least` long, as slices."""
    e = np.flatnonzero(np.diff(np.r_[0, np.asarray(flags, int), 0]))
    return [slice(a, b) for a, b in zip(e[::2], e[1::2]) if b - a >= least]


def rock_cuts(mesh, heights, road, clear):
    """Blasted rock where a hill road is cut into the slope."""
    s = np.arange(6, road.length - 6, 5.0)
    lats = np.array([14.0, 9, 11, 13, 15, 17, 19, 21, 24])
    rng = np.random.default_rng(int(road.length))
    for side in (-1, 1):
        rise = side_profile(heights, road, s, side, lats)
        toe = road.at(s, side * 6.2)
        free = shapely.distance(clear, shapely.points(toe)) > 3
        for run in spans((rise[:, 0] > 1.5) & free, 4):
            q, up = s[run], rise[run]
            n = len(q)
            ends = np.minimum(np.arange(n), np.arange(n)[::-1])
            tall = np.clip(up[:, 4] * rng.uniform(0.8, 1.05, n), 0.6, 6.5) * np.clip((ends + 0.4) / 2, 0.15, 1)
            reach = np.array([np.interp(t, np.maximum.accumulate(u[1:]), lats[1:]) for t, u in zip(tall, up)])
            base = heights.top(*road.at(q, 0).T)
            rows = []
            for lat, k in ((5.75, None), (6.2, 0.32), (6.9, 0.62), (7.5, 1.0), (None, 1.0)):
                if lat is None:
                    la, z = np.maximum(reach + 0.6, 8.6), base + tall - 0.35
                else:
                    la = lat + rng.uniform(-0.45, 0.55, n) * (k is not None)
                    z = base + (tall * k * rng.uniform(0.85, 1.12, n) if k else -0.4)
                rows.append(np.column_stack([road.at(q + rng.uniform(-1.2, 1.2, n) * (k is not None), side * la), z]))
            v = np.cumsum([0, *(np.linalg.norm(b - a, axis=1).mean() / 13 for a, b in zip(rows, rows[1:]))])
            for j in range(4):
                lo, hi = rows[j], rows[j + 1]
                shade = rng.uniform(0.72, 1.08, n)
                for i in range(n - 1):
                    a, b, c, d = lo[i], lo[i + 1], hi[i + 1], hi[i]
                    t = [(q[i] / 13, -v[j]), (q[i + 1] / 13, -v[j]), (q[i + 1] / 13, -v[j + 1]), (q[i] / 13, -v[j + 1])]
                    k = rgb('#d3c8b8') * np.array([shade[i], shade[i + 1], shade[i + 1] * 1.08, shade[i] * 1.08])[:, None]
                    k = k * (0.7 if j == 0 else 1)
                    order = (0, 1, 2, 0, 2, 3) if side < 0 else (1, 0, 3, 1, 3, 2)
                    corner = (a, b, c, d)
                    mat = 'gr_rock' if j < 3 else 'gr_land'     # grass grows on the ledge above
                    if j == 3:
                        k = land_colour(*np.array(corner).T)
                    mesh.tris(mat, [corner[o] for o in order], [t[o] for o in order], k[list(order)])


def hill_lots():
    """The ground that houses along the hill roads need: no rock wall or guard
    rail may cross their gates. Homes decide it as they build, so ask them."""
    import homes
    return homes.hill_lots() + [P.lot_polygon(k) for k in P.LOTS]


def guard_rail(mesh, line, z):
    """A steel barrier along ground points: rail, posts and a wall that stops cars."""
    p = np.column_stack([line, z])
    beam = [(0.03, 0.45), (0.10, 0.52), (0.03, 0.60), (0.10, 0.68), (0.03, 0.76)]
    steel = '#c3c6c6'
    mesh.sweep('gr_concrete', p, [(a, u) for a, u in beam], steel, NOCOL)
    mesh.sweep('gr_concrete', p, [(a - 0.015, u) for a, u in beam[::2][::-1]], '#8d8f8e', NOCOL)
    for q in (p, p[::-1]):
        for a, b in zip(q, q[1:]):
            mesh.quad('plain', a - (0, 0, .2), b - (0, 0, .2), b + (0, 0, .85), a + (0, 0, .85), role=COL)
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
    for s in np.arange(0.3, run[-1], 4.0):
        x, y, h = (np.interp(s, run, p[:, k]) for k in range(3))
        mesh.box('gr_concrete', (x, y, h - 0.3), (0.12, 0.12, 1.0), colour='#7c7468', role=NOCOL, faces='nsew')


def rails(mesh, heights, net, clear):
    for road in net.roads:
        if road.kind not in ('hill', 'coast'):          # lanes have driveways all along
            continue
        s = np.arange(4, road.length - 4, 6.0)
        for side in (-1, 1):
            edge = road.half + road.pave
            drop = side_profile(heights, road, s, side, np.array([edge + 9.0, edge + 14]))
            at = road.at(s, side * (edge + (0.9 if not road.pave else -0.35)))
            free = shapely.distance(clear, shapely.points(at)) > 2.0
            steep = (drop[:, 0] < -1.0) & (drop[:, 1] < -2.2) & free
            if road.kind == 'coast':
                steep &= at[:, 1] > 315
            for run in spans(steep, 4):
                line = at[run]
                line = line[::-1] if side > 0 else line     # the rail's face looks at the road
                guard_rail(mesh, line, heights.land(line[:, 0], line[:, 1]))


def rock_on_slopes(mesh, tris):
    """Bare rock fading in where the land is too steep for grass."""
    t = tris.reshape(-1, 3, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    p = tris.reshape(-1, 3)
    _, same = np.unique(np.round(p[:, :2], 2), axis=0, return_inverse=True)
    same = same.ravel()
    total = np.zeros((same.max() + 1, 3))
    np.add.at(total, same, np.repeat(n, 3, 0))
    total /= np.linalg.norm(total, axis=1)[:, None]
    slope = np.hypot(total[:, 0], total[:, 1]) / np.maximum(total[:, 2], 0.05)
    rough = P.fbm(p[:, 0], p[:, 1], 28, 77, 3)
    a = smooth((slope[same] + 0.7 * (rough - 0.5) - 0.42) / 0.30)
    keep = np.repeat(a.reshape(-1, 3).max(1) > 0.04, 3)
    q, a = p[keep], a[keep]
    k = rgb('#d0c4b2') * (0.75 + 0.5 * rough[keep])[:, None]
    uv = np.column_stack([q[:, 0], q[:, 1] + q[:, 2]]) / 13 * (1, -1)
    mesh.tris('gr_rock_fade', q + total[same][keep] * 0.06, uv, np.column_stack([k, a]), NOCOL)


def boulders(mesh, heights, land, clear, count=170):
    """Rocks lying about on the hills, more where it is steep."""
    rng = np.random.default_rng(41)
    x0, y0, x1, y1 = land.bounds
    done = 0
    for _ in range(count * 30):
        x, y = rng.uniform(x0, x1), rng.uniform(max(y0, 340), y1)
        if done >= count or not land.contains(Point(x, y)) or clear.distance(Point(x, y)) < 5:
            continue
        z = float(heights.top(np.array([x]), np.array([y]))[0])
        if P.fbm(np.array([x]), np.array([y]), 60, 78, 2)[0] < 0.55 or z < 4:
            continue
        size = rng.uniform(0.5, 1.4) ** 2 * 1.5
        boulder(mesh, (x, y, z + size * 0.12), size, rng)
        done += 1


# Footpaths up the hills, each a line of points.
TRAILS = [
    [(-392, 696), (-378, 726), (-392, 752), (-352, 772), (-300, 781), (-236, 778), (-188, 752), (-168, 712), (-181, 646)],
    [(56, 700), (40, 690), (28, 665), (22, 650)], [(56, 700), (62, 728), (58, 752)],
    [(243, 505), (262, 540), (300, 566), (318, 610), (302, 660), (306, 688)],
    [(388, 402), (420, 440), (404, 490), (440, 540), (470, 610), (452, 680)],
    [(-592, 672), (-610, 720), (-560, 770), (-480, 790), (-404, 800)],
    [(-34, 474), (-70, 520), (-52, 580), (-84, 630), (-82, 662)],
]


def trails():
    return [Line(P.curve([(float(x), float(y)) for x, y in q], 6.0)) for q in TRAILS]


def outcrops(mesh, heights, land, clear, count=58):
    """Ribs of bare rock breaking through the hills: a few big slabs leaning
    the same way with rubble at their feet."""
    rng = np.random.default_rng(43)
    x0, y0, x1, y1 = land.bounds
    keep = clear.union(unary_union([LineString(q.line).buffer(1.5) for q in trails()]))
    done = []
    for _ in range(count * 60):
        x, y = rng.uniform(x0, x1), rng.uniform(max(y0, 350), y1)
        if len(done) >= count:
            break
        if not land.contains(Point(x, y)) or keep.distance(Point(x, y)) < 9 or any(math.dist(q, (x, y)) < 30 for q in done):
            continue
        if P.fbm(np.array([x]), np.array([y]), 90, 79, 2)[0] < 0.50:
            continue
        done.append((x, y))
        way = 0.6 + 0.5 * math.sin(x / 200)                 # the strata run one way across a hill
        tone = ('#efe0c8', '#d9d2c4', '#f0d6b4')[int(rng.integers(3))]
        for k in range(int(rng.integers(3, 7))):
            along, off = rng.normal(0, 4.5), rng.normal(0, 1.4)
            px, py = x + along * math.cos(way) - off * math.sin(way), y + along * math.sin(way) + off * math.cos(way)
            size = rng.uniform(1.3, 3.4) * (1 - 0.05 * abs(along))
            z = float(heights.top(np.array([px]), np.array([py]))[0])
            boulder(mesh, (px, py, z + size * 0.05), size, rng, tone)


def boulder(mesh, at, size, rng, colour='#cfc6b6', mat='gr_rock'):
    """A squashed, dented octahedron-like stone, 16 triangles."""
    n = 5
    a = np.arange(n) * math.tau / n + rng.uniform(0, 6)
    ring = [np.column_stack([np.cos(a + o) * r, np.sin(a + o) * r, np.full(n, h)]) * rng.uniform(0.78, 1.2, (n, 1))
            for o, r, h in ((0, 1.0, -0.35), (0.5, 0.72, 0.42))]
    top = np.array([rng.uniform(-.15, .15), rng.uniform(-.15, .15), 0.62])
    s = size * np.array([1, rng.uniform(0.7, 1), rng.uniform(0.7, 1.05)]) / 1.0
    r2 = rng.uniform(0, math.tau)
    turn = np.array([[math.cos(r2), -math.sin(r2), 0], [math.sin(r2), math.cos(r2), 0], [0, 0, 1]])
    lo, hi, top = ((q * s) @ turn.T + at for q in (*ring, top))
    t = []
    for i in range(n):
        k = (i + 1) % n
        t += [lo[i], lo[k], hi[i], lo[k], hi[k], hi[i], hi[i], hi[k], top]
    t = np.array(t)
    f = t.reshape(-1, 3, 3)
    normal = np.cross(f[:, 1] - f[:, 0], f[:, 2] - f[:, 0])
    normal /= np.linalg.norm(normal, axis=1)[:, None]
    shade = np.repeat(0.78 + 0.32 * normal[:, 2], 3) * np.where(t[:, 2] < at[2], 0.6, 1)
    uv = np.column_stack([t[:, 0] + 0.4 * t[:, 2], t[:, 1] + t[:, 2]]) / 6
    mesh.tris(mat, t, uv, rgb(colour) * shade[:, None])


# --- Coast -----------------------------------------------------------------------------

class Coast:
    """The beach west of the marina: where it lies and the promenade's edge."""

    def __init__(self, net, land):
        self.ocean = next(q for q in net.roads if q.name == 'Ocean Drive')
        o = self.ocean
        s = o.stations(20, o.length, 6)
        line = o.at(s, o.half + o.pave - 0.5)
        line = line[line[:, 1] < 335]
        zone = Polygon([(WEST_QUAY, -543), (-60, -575), *line, (-1100, 335), (-1100, -1100), (WEST_QUAY, -1100)])
        self.sand = max(parts(land.intersection(zone.buffer(0))), key=lambda g: g.area)
        edge = self.sand.boundary.intersection(net.walks.buffer(0.02))
        lines = linemerge(MultiLineString([g for g in shapely.get_parts(edge) if g.geom_type == 'LineString']))
        self.edge = max(shapely.get_parts(lines), key=lambda g: g.length).simplify(0.02)
        c = np.array(self.edge.coords)
        if c[0][0] < c[-1][0]:                              # from the marina to the north-west: sea on the left
            self.edge = LineString(c[::-1])
        self.wall = Line(np.array(self.edge.coords))
        self.tree = cKDTree(self.wall.at(np.arange(0, self.wall.length, 0.5), 0))

    def dug(self, x, y):
        """The wind has scoured the sand at the foot of the wall."""
        d, _ = self.tree.query(np.column_stack([x, y]))
        return 0.45 * (1 - smooth((d - 1.0) / 13))


class Line(Road):
    """Any line, measured like a road."""

    def __init__(self, points):
        self.line = np.asarray(points, float)
        self.half = self.pave = 0.0
        self.setup()


def beach(mesh, ink_later, heights, coast):
    def z(x, y):
        return heights.top(x, y, beach=True) - coast.dug(x, y)

    def tint(x, y):
        h = z(x, y)
        wet = smooth((0.95 - h) / 0.6)
        k = mix('#ece4d4', '#a89c88', wet) * dirtied(x, y, 87, 0.09)[:, None]
        return k * (1 - 0.35 * smooth((-h - 0.6) / 4))[:, None]
    mesh.poly('gr_sand', coast.sand, z, cell=5, tint=tint)
    # sea bed: fine by the shore, coarse further out
    sea = box(-1070, -970, P.HALF, P.HALF).difference(P.LAND)
    near = sea.intersection(P.LAND.buffer(110))

    def bed(x, y):
        return np.where(x >= WEST_QUAY, -8.0, P.height(np.minimum(x, WEST_QUAY - .01), y))

    def deep(x, y):
        h = bed(x, y)
        wet = smooth((0.95 - h) / 0.6)
        return mix('#ece4d4', '#a89c88', wet) * (1 - 0.6 * smooth((-h - 0.5) / 5))[:, None]
    mesh.poly('gr_sand', near.intersection(box(-1070, -970, WEST_QUAY, P.HALF)), bed, cell=20, tint=deep)
    mesh.poly('gr_sand', near.intersection(box(WEST_QUAY, -970, P.HALF, P.HALF)), -8.0, '#6b604e', cell=80)
    mesh.poly('gr_sand', sea.difference(near), -9.0, '#5c5344', cell=160)
    # surf: one line on the water, one running up the sand
    shore = np.array(P.LAND.exterior.coords)
    shore = shore[(shore[:, 0] <= 0) & (shore[:, 1] < 900)]
    shore = shore[np.argsort(np.arctan2(shore[:, 1] - 200, shore[:, 0] - 300) % math.tau)][::-1]
    shore = shore[shore[:, 0] < -5]
    swash = Line(P.curve([*shore[::-1], (WEST_QUAY, -665)], 8.0))       # north to south-east: the sea on the right
    s = swash.stations(0, swash.length)
    v0, v1 = ROW['foam']
    for lat0, lat1, k, shift in ((-9.5, -2.4, 0.95, 0), (-17, -11, 0.45, 5)):
        a, b = swash.at(s, lat0), swash.at(s, lat1)
        u = (s + shift) / STRIP_LENGTH
        for i in range(len(s) - 1):
            q = [(*a[i], .06), (*a[i + 1], .06), (*b[i + 1], .06), (*b[i], .06)]
            t = [(u[i], v0), (u[i + 1], v0), (u[i + 1], v1), (u[i], v1)]
            pick = (0, 1, 2, 0, 2, 3)
            mesh.tris('gr_strips', [q[j] for j in pick], [t[j] for j in pick], (1, 1, 1, k), NOCOL)
    ink_later.ribbon(swash, 2, swash.length - 2, 1.4, -4.4, 'foam', 0, 0.8, start=7)


STAIR_EVERY, STAIR_WIDTH = 62.0, 4.0


def promenade(mesh, heights, coast):
    """The low wall between Ocean Drive and the sand, with stairs."""
    w = coast.wall
    pier = np.array(P.PIER[0])
    root = LineString(w.line).project(Point(pier))
    gaps = [(s - STAIR_WIDTH / 2, s + STAIR_WIDTH / 2) for s in np.arange(38, w.length - 12, STAIR_EVERY)
            if abs(s - root) > 16]
    openings = sorted([*gaps, (root - P.PIER[2] / 2 - 0.5, root + P.PIER[2] / 2 + 0.5)])
    stone, cap = '#e2d2b4', '#efe6d4'

    def path(a, b):
        s = w.stations(a, b, 10)
        c = w.at(s, 0.0)
        return np.column_stack([c, heights.land(c[:, 0], c[:, 1])])
    at = 0.0
    for a, b in [*openings, (w.length, w.length)]:
        if a - at > 0.5:                                    # parapet: sit on it, look at the sea
            p = path(at, a)
            mesh.sweep('gr_concrete', p, [(0.0, 0.0), (0.0, 0.42)][::-1][::-1], stone)
            mesh.sweep('gr_concrete', p, [(-0.06, 0.42), (-0.06, 0.52), (0.48, 0.52), (0.48, 0.42), (0.42, 0.42)], cap)
            mesh.sweep('gr_concrete', p, [(0.42, 0.42), (0.42, -0.25)], stone)
            mesh.sweep('gr_concrete', p, [(0.42, -0.25), (0.42, -1.6)], '#b39f80')
            for s, turn in ((at, -1), (a, 1)):
                c, t = w.at([s], 0.21)[0], w.heading(s)
                z = float(heights.land(*c[:, None])[0])
                n = np.array([-t[1], t[0]])
                q0, q1 = c - n * 0.21 * turn, c + n * 0.21 * turn
                mesh.wall('gr_concrete', q0, q1, z - 1.6, z + 0.5, colour=stone)
        if b > a:
            p = path(a, b)
            if (a, b) not in gaps:                          # the pier starts here
                mesh.sweep('gr_concrete', p, [(0.0, 0.0), (0.3, 0.0), (0.3, -1.6)], stone)
            else:
                steps = [(0.0, 0.0)]
                for k in range(4):
                    steps += [(0.05 + 0.36 * (k + 1), -0.16 * k), (0.05 + 0.36 * (k + 1), -0.16 * (k + 1))]
                for (a0, u0), (a1, u1) in zip(steps, steps[1:]):
                    mesh.sweep('gr_concrete', p, [(a0, u0), (a1, u1)], '#e9ddc6' if u0 == u1 else '#b9aa90')
                for s, out in ((a, -1), (b, 1)):            # cheeks beside the steps
                    t = w.heading(s) * out * 0.18
                    c = w.at([s], 0.85)[0] + t
                    z = float(heights.land(*w.at([s], 0)[0][:, None])[0])
                    turn = math.degrees(math.atan2(*w.heading(s)[::-1]))
                    mesh.box('gr_concrete', (*c, z - 1.6), (0.36, 1.75, 1.75), turn, stone, faces='nsewt')
        at = b


def quays(mesh, heights):
    """Harbour walls down to the sea bed, with coping, fenders and ladders."""
    c = np.array(P.LAND.exterior.coords)[:-1]
    i = int(np.flatnonzero((c == (0, -665)).all(1))[0])
    w = [(WEST_QUAY, -665)]
    k = i
    while w[-1][0] < P.HALF:
        w.append(tuple(c[k]))
        k += 1
    a, b = np.array(w[-2]), np.array(w[-1])
    w[-1] = tuple(a + (b - a) * (P.HALF - a[0]) / (b[0] - a[0]))
    w = [p for n, p in enumerate(w) if n == 0 or math.dist(p, w[n - 1]) > 0.1]
    runs = [((WEST_QUAY, -549.5), w[0]), *zip(w, w[1:])]
    for n, (a, b) in enumerate(runs):
        a, b = np.array(a, float), np.array(b, float)
        long = np.linalg.norm(b - a)
        t = (b - a) / long
        out = np.array([t[1], -t[0]])
        s = np.linspace(0, long, max(2, int(long / 10) + 1))
        p = a + t * s[:, None]
        z = heights.land(p[:, 0], p[:, 1])
        beachside = n == 0
        foot = heights.top(p[:, 0], p[:, 1], beach=True) - 0.6 if beachside else np.full(len(p), -8.1)
        for j in range(len(s) - 1):
            u0, u1 = s[j] / 10, s[j + 1] / 10
            bands = [(foot, np.minimum(z - 0.3, 1.1 if not beachside else 99), '#5f6150', '#8a8772')]
            if not beachside:
                bands.append((np.full(len(p), 1.1), z - 0.3, '#a39d8d', '#cdc6b6'))
            for lo, hi, dark, light in bands:
                q = [(*p[j], lo[j]), (*p[j + 1], lo[j + 1]), (*p[j + 1], hi[j + 1]), (*p[j], hi[j])]
                d, e = rgb(dark), rgb(light)
                uv = [(u0, -lo[j] / 10), (u1, -lo[j + 1] / 10), (u1, -hi[j + 1] / 10), (u0, -hi[j] / 10)]
                mesh.tris('gr_concrete', [q[m] for m in (0, 1, 2, 0, 2, 3)], [uv[m] for m in (0, 1, 2, 0, 2, 3)],
                          np.array([d, d, e, d, e, e]))
        # coping stone, a hand's breadth proud of the wall
        path = np.column_stack([p, z])
        mesh.sweep('gr_concrete', path, [(0.9, 0.0), (0.9, 0.12), (-0.12, 0.12), (-0.12, -0.32), (0.05, -0.32)][::-1][::-1], '#ded7c8')
        if beachside:
            continue
        for d in np.arange(9, long - 5, 14):
            q = a + t * d + out * 0.14
            top = float(np.interp(d, s, z))
            turn = math.degrees(math.atan2(t[1], t[0]))
            mesh.box('gr_concrete', (*q, 0.2), (0.7, 0.3, top - 0.8), turn, '#2b2927', NOCOL, faces='sewt')
        for d in np.arange(16, long - 8, 56):
            q, top = a + t * d + out * 0.22, float(np.interp(d, s, z))
            for side in (-0.25, 0.25):
                mesh.wall('gr_concrete', q + t * side - t * .03, q + t * side + t * .03, -1.0, top + 0.1, colour='#c79a35', role=NOCOL)
            for h in np.arange(-0.6, top, 0.4):
                mesh.wall('gr_concrete', q - t * 0.25, q + t * 0.25, h, h + 0.05, colour='#c79a35', role=NOCOL)


BREAKWATER = [(2, -664), (4, -700), (22, -738), (62, -762), (112, -772), (150, -768)]


def breakwater(mesh):
    """A rubble mole that shelters the marina, with a walkway to its beacon."""
    w = Line(P.curve([(float(x), float(y)) for x, y in BREAKWATER], 7.0))
    s = w.stations(0, w.length)
    p = np.column_stack([w.at(s, 0), np.interp(s, [0, 14, w.length], [6.1, 2.6, 2.4])])
    rng = np.random.default_rng(61)
    mesh.sweep('gr_concrete', p, [(-1.7, -0.9), (-1.7, 0.0), (1.7, 0.0), (1.7, -0.9)][::-1], '#d5cebf')
    core = [(3.2, -0.9), (8.5, -10.5)]
    mesh.sweep('gr_rock', p, [(1.6, -0.5), *core][::-1], '#8f8778')
    mesh.sweep('gr_rock', p, [(-a, u) for a, u in ((1.6, -0.5), *core)], '#8f8778')
    for d in np.arange(3, w.length + 5, 3.0):
        for side in (-1, 1):
            for lat, h, size in ((2.8, -0.9, 1.25), (4.9, -2.3, 1.5)):
                if d > w.length:
                    lat *= rng.uniform(0, 1)
                z = float(np.interp(min(d, w.length), s, p[:, 2]))
                q = w.at([min(d, w.length)], side * (lat + rng.uniform(-.5, .5)))[0] + w.heading(min(d, w.length)) * max(0, d - w.length + rng.uniform(-.6, .6))
                boulder(mesh, (*q, z + h), size * rng.uniform(0.95, 1.4), rng, '#b9b0a0')
    end = p[-1]
    tower = [(1.5, 0.0), (1.5, 0.5), (0.85, 0.5), (0.65, 4.6), (1.0, 4.6), (1.0, 4.8), (0.45, 4.8), (0.45, 5.7), (0.0, 6.2)]
    lathe(mesh, 'gr_concrete', end + (-1.2, 0, 0), tower, 10, ['#cfc8ba', '#cfc8ba', '#b5402f', '#e8e2d4', '#e8e2d4', '#e8e2d4', '#3c5a4a', '#b5402f'])


def lathe(mesh, mat, at, profile, sides=12, colour='#ffffff', role=SOLID, turn=0.0):
    """A shape turned on a wheel: profile (radius, height) from the bottom up."""
    a = np.arange(sides + 1) * math.tau / sides + math.radians(turn)
    ring = np.column_stack([np.cos(a), np.sin(a)])
    at = np.asarray(at, float)
    size = 10.0
    run = 0.0
    for k, ((r0, z0), (r1, z1)) in enumerate(zip(profile, profile[1:])):
        c = colour if isinstance(colour, str) else colour[k]
        h = math.hypot(r1 - r0, z1 - z0)
        for i in range(sides):
            q = [at + (*(ring[m] * r), z) for m, r, z in ((i, r0, z0), (i + 1, r0, z0), (i + 1, r1, z1), (i, r1, z1))]
            w = math.tau * max(r0, r1) / sides / size
            t = [(i * w, -run / size), ((i + 1) * w, -run / size), ((i + 1) * w, -(run + h) / size), (i * w, -(run + h) / size)]
            for tri in ((0, 1, 2), (0, 2, 3)):
                if (r0 > 1e-6 or tri != (0, 1, 2)) and (r1 > 1e-6 or tri != (0, 2, 3)):
                    mesh.tris(mat, [q[m] for m in tri], [t[m] for m in tri], c, role)
        run += h


def under_ground(p, margin=0.8):
    """Lowers the corners of big triangles (n * 3, 3) until no point of them is above
    the real ground: a road in a notch of the hill would disappear under them."""
    corners, where = np.unique(p[:, :2].round(3), axis=0, return_inverse=True)
    where = where.reshape(-1, 3)
    z = np.zeros(len(corners))
    z[where.ravel()] = p[:, 2]
    n = 8
    w = np.array([(a, b, n - a - b) for a in range(n + 1) for b in range(n + 1 - a)]) / n
    xy = np.einsum('kc,tcd->tkd', w, corners[where])
    real = P.height(xy[..., 0], xy[..., 1]) - margin
    for _ in range(12):
        over = np.maximum(z[where] @ w.T - real, 0)         # at every sample; its corners share it by weight
        k = over.argmax(1)
        near = w[k]
        push = over.max(1)[:, None] * near / (near ** 2).sum(1)[:, None]
        down = np.zeros(len(z))
        np.maximum.at(down, where.ravel(), push.ravel())
        z -= down
    p[:, 2] = z[where.ravel()]


def far_land(world, holes):
    """The city's ground as seen from far away, joined to the backdrop: the
    engine stops drawing placed models past a distance. It lies just below the
    real ground, so it also shows through no gap between two pieces."""
    m = Mesh()
    area = box(-P.HALF, -P.HALF, P.HALF, P.HALF).intersection(P.LAND.buffer(-3))
    streets, mine = P.carriageways(), quarry.mine_plan()
    tone = {'Palm Shore': '#a49f84', 'Midtown': '#a59c8b', 'Vista Heights': '#94906c'}

    def tint(x, y):
        c = land_colour(x, y, P.height(x, y)) * 0.8
        for name, shape in P.DISTRICTS.items():
            if name not in ('The Crest', 'Dry Flats'):
                c[shapely.contains(shape, shapely.points(x, y))] = rgb(tone.get(name, '#9c978c'))
        road = shapely.distance(streets, shapely.points(x, y)) < 4
        c[road] = c[road] * 0.55 + rgb('#6a6863') * 0.45
        return c
    for part, cell, down in ((area.intersection(box(-P.HALF, -P.HALF, P.HALF, 330)), 38, 0.8),
                             (area.intersection(box(-P.HALF, 330, P.HALF, P.HALF)), 30, 4.0)):
        def z(x, y, down=down):                             # deep where the real ground has a hollow
            p = shapely.points(x, y)
            hollow = shapely.distance(holes, p) < 1.45 * cell
            mined = shapely.distance(mine, p) < 1.45 * cell
            return np.where(mined, P.QUARRY_Z - 2, P.height(x, y) - down - 13 * hollow)
        m.poly('gr_land', part, z, cell=cell, tint=tint, role=NOCOL)
    for p, _, _ in m.parts[NOCOL, 'gr_land']:
        under_ground(p)
    world.place(world.model('ground_far', m, horizon=True), (0, 0, 0), group='Ground', name='Ground far away')


# --- The elevated freeway ------------------------------------------------------------------

DECK = P.FREEWAY_WIDTH / 2
INNER = DECK - 0.6              # where the barrier's foot starts
RAMP_HALF = 3.3
TUNNEL_EAST, TUNNEL_WEST = 97.0, 2216.0     # portals, metres along P.FREEWAY
CUTTING = 2150.0                            # where the western hill rises past the deck
DEPTH = 34.0                                # how far one can look into a tunnel

# name, side of the freeway (1 = left of its line), the way traffic leaves it
# along the line, where the ramp has parted from it, last points on the ground
RAMPS = [('Harbor off-ramp', -1, 1, (700, -245), [(640, -238), (572, -224), (529, -204.5)]),
         ('Harbor on-ramp', -1, -1, (340, -245), [(400, -238), (468, -224), (511, -204.5)]),
         ('Midtown off-ramp', -1, 1, (-120, -245), [(-160, -231), (-214, -207), (-262, -186)]),
         ('Shore off-ramp', 1, -1, (-556, 218), [(-572, 164), (-590, 124), (-609, 98)])]


class Raised(Line):
    """A line in the air: stations with a height each."""

    def __init__(self, xyz):
        super().__init__(np.asarray(xyz, float)[:, :2])
        self.zs = np.asarray(xyz, float)[:, 2]

    def z(self, s):
        return np.interp(s, self.s, self.zs)

    def point(self, s, lat, up=0.0):
        s = np.atleast_1d(np.asarray(s, float))
        return np.column_stack([self.at(s, lat), self.z(s) + up])


def freeway_line():
    full = P.curve(P.FREEWAY, 3.0)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(full[:, :2], axis=0).T))]
    s = np.unique(np.r_[np.arange(0, 1050, 35.0), np.arange(1050, run[-1], 11.0), TUNNEL_EAST, TUNNEL_WEST,
                        TUNNEL_WEST + DEPTH, TUNNEL_EAST - DEPTH + 4])
    return Raised(np.column_stack([np.interp(s, run, full[:, k]) for k in range(3)]))


def strip(mesh, mat, a, b, colour, role=SOLID, size=None, v=0.0, shade=None):
    """Quads between two rows of points; a is on the right when looking along
    them from above, for a face that looks up."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff((a + b) / 2, axis=0), axis=1))]
    size = size or {'gr_asphalt': 16.0, 'gr_rock': 13.0}.get(mat, 10.0)
    n = len(a) - 1
    i = np.arange(n)
    p = np.stack([a[i], a[i + 1], b[i + 1], a[i], b[i + 1], b[i]], 1).reshape(-1, 3)
    u = run / size
    wide = np.linalg.norm(b - a, axis=1) / size
    zero = np.full(n, v)
    t = np.stack([np.column_stack(q) for q in ((u[i], zero), (u[i + 1], zero), (u[i + 1], v - wide[i + 1]), (u[i], zero),
                                               (u[i + 1], v - wide[i + 1]), (u[i], v - wide[i]))], 1).reshape(-1, 2)
    c = np.broadcast_to(rgb(colour) if isinstance(colour, str) else colour, (6 * n, 3))
    if shade is not None:                                   # (at a, at b)
        c = c * np.tile([shade[0], shade[0], shade[1], shade[0], shade[1], shade[1]], n)[:, None]
    mesh.tris(mat, p, t, c, role)


def extrude(mesh, line, s, profile, colours, side=1, mat='gr_concrete', role=SOLID):
    """A cross-section (lat, up) pulled along a Raised line, one colour or
    (colour, shade a, shade b) per face. side = -1 mirrors it."""
    for k, ((l0, u0), (l1, u1)) in enumerate(zip(profile, profile[1:])):
        c = colours if isinstance(colours, str) else colours[k % len(colours)]
        c, *shade = c if isinstance(c, tuple) else (c,)
        a, b = line.point(s, side * l0, u0), line.point(s, side * l1, u1)
        if side < 0:
            a, b, shade = b, a, shade[::-1]
        strip(mesh, mat, a, b, c, role, shade=shade or None, v=k * 0.13)


CLEAN, SOOT = '#cfc8b9', '#8a8478'
# from the deck's edge over the barrier, down the fascia
BARRIER = [(INNER, 0.0), (INNER + 0.17, 0.32), (INNER + 0.24, 0.95), (DECK, 0.95), (DECK, -0.55)]
BARRIER_COLOURS = [(CLEAN, 0.75, 0.95), CLEAN, CLEAN, (CLEAN, 1.0, 0.72)]
BELOW = [(DECK, -0.55), (7.6, -0.95), (6.4, -2.1), (-6.4, -2.1), (-7.6, -0.95), (-DECK, -0.55)]


class Ramp:
    def __init__(self, freeway, net, heights, spec):
        self.name, side, way, start, ends = spec
        self.side, self.way = side, way
        f = freeway
        self.s0 = float(LineString(f.line).project(Point(start)))
        grid = f.s[(f.s > self.s0 - 75) & (f.s < self.s0 + 75)]
        lane = np.unique(np.r_[grid, self.s0 - way * 66, self.s0 - way * 38, self.s0])
        lane = lane[(lane - self.s0) * way <= 0.01][::way]
        self.lane = lane[(lane - (self.s0 - way * 66.1)) * way >= 0]
        width = 2 * RAMP_HALF * smooth(np.abs(self.lane - self.lane[0]) / 28)
        lat = INNER + RAMP_HALF
        flat = [f.at([self.s0 - way * 14], side * lat)[0], f.at([self.s0], side * lat)[0], *map(np.array, ends)]
        last = flat[-1] - flat[-2]
        flat.append(flat[-1] + last / np.linalg.norm(last) * 7)
        path = P.curve(flat, 4.0)
        cut = np.argmin(np.linalg.norm(path - flat[1], axis=1))
        path = path[cut:]
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))]
        self.end = run[-1] - 7
        self.net, self.heights = net, heights
        low = float(heights.top(*path[np.argmin(np.abs(run - self.end))][:, None])[0]) + 0.10
        # deck height while it parts from the freeway, then one steady slope with soft ends
        gore = 20.0
        away = f.z(self.s0 + way * run)
        t = np.clip((run - gore) / (self.end - 4 - gore), 0, 1)
        e = 0.22
        soft = np.where(t < e, t * t / (2 * e), np.where(t > 1 - e, 1 - e - (1 - t) ** 2 / (2 * e), t - e / 2)) / (1 - e)
        self.line = Raised(np.column_stack([path, away * (1 - soft) + low * soft]))
        edge = self.line.at(self.line.s, self.inward() * RAMP_HALF)
        flat_line = LineString(f.line)
        self.gap = shapely.distance(flat_line, shapely.points(edge)) - INNER
        self.closed = float(run[np.argmax((self.gap > 1.6) & (run > 3))])
        self.width = width
        self.f = f

    def inward(self):
        """Which side of the ramp's own line faces the freeway: 1 = left."""
        return -self.side * self.way

    def open_span(self):
        """The part of the freeway without a barrier on this side."""
        a, b = self.lane[0], self.s0 + self.way * self.closed
        return min(a, b), max(a, b)

    def mouth(self):
        """Where the ramp is so low that it replaces the ground."""
        g = self.heights.top(*self.line.line.T) + KERB
        s = self.line.s
        low = s[(self.line.zs - g < 0.30) & (s > 30)][0]
        return low, self.line.band(low, self.line.length, -RAMP_HALF - 0.25, RAMP_HALF + 0.25, 3).difference(self.net.paved)

    def dip(self):
        """The kerb drops where the ramp runs into the street."""
        edge = self.net.paved.boundary.intersection(self.mouth()[1].buffer(0.05))
        c = shapely.get_coordinates(edge)
        along = LineString(self.line.line)
        c = c[shapely.distance(along, shapely.points(c)) < RAMP_HALF + 1]
        mid, t = (c.min(0) + c.max(0)) / 2, c[np.argmax(np.linalg.norm(c - c[0], axis=1))] - c[0]
        half = np.linalg.norm(t) / 2
        t = t / np.linalg.norm(t)
        if np.array([-t[1], t[0]]) @ self.line.heading(self.end) > 0:   # the pavement lies to its left
            t = -t
        return (*mid, *t, half, 3.0)

    def surface(self, x, y):
        """Height of the lowest part: it runs out onto the street."""
        s = shapely.line_locate_point(LineString(self.line.line), shapely.points(x, y))
        near = shapely.distance(self.net.paved, shapely.points(x, y))
        return np.minimum(self.line.z(s), self.heights.top(x, y) + 0.03 + 0.10 * near)

    def build(self, mesh):
        f, way, side = self.f, self.way, self.side
        # the lane that widens beside the freeway
        s, w = self.lane, self.width
        a, b = f.point(s, side * INNER), np.column_stack([f.at(s, side * (INNER + w)), f.z(s)])
        turn = (way * side) < 0                             # order the rows so that the face looks up

        def face(p, q, *rest, **more):
            strip(mesh, *((rest[0], q, p) if turn else (rest[0], p, q)), *rest[1:], **more)
        # going `way`, the freeway is on the left when side * way < 0
        face(a, b, 'gr_asphalt', '#e6e2d8')
        out = np.column_stack([f.at(s, side * (INNER + w + 0.3)), f.z(s)])
        self.edge(mesh, b, out, not turn)
        under = 1.0
        mesh_a, mesh_b = a - (0, 0, under + 0.1), out - (0, 0, under)
        face(mesh_b, mesh_a, 'gr_concrete', SOOT)
        # the ramp itself
        line = self.line
        low, mouth = self.mouth()
        s = line.s[line.s <= low + 0.01]
        inn = self.inward()
        left = line.point(s, RAMP_HALF)
        right = line.point(s, -RAMP_HALF)
        near = left if inn > 0 else right
        joined = s <= self.closed + 0.01                    # fill the gore between ramp and freeway
        base = f.point(self.s0 + way * s[joined], side * INNER)
        near[joined, :2] = base[:, :2]
        strip(mesh, 'gr_asphalt', right, left, '#e6e2d8')
        lo = line.point(s, 0)
        far = s >= self.closed - 0.01
        ground = self.heights.top(lo[:, 0], lo[:, 1])
        for sign, row in ((1, left), (-1, right)):
            use = far if sign == inn else np.ones(len(s), bool)
            outer = line.point(s, sign * (RAMP_HALF + 0.3))
            self.edge(mesh, row[use], outer[use], sign > 0)
            # below the slab: down to the ground where the ramp has landed
            high = lo[:, 2] - ground
            wall = (high < 3.2) & use
            if wall.sum() > 1:
                foot = outer[wall].copy()
                foot[:, 2] = ground[wall] - 0.6
                rows = (foot, outer[wall] - (0, 0, 0.55))
                shade = (0.6, 1.0)
                if sign > 0:
                    rows, shade = rows[::-1], shade[::-1]
                strip(mesh, 'gr_concrete', *rows, '#bdb5a5', shade=shade)
        a, b = line.point(s, -RAMP_HALF - 0.3, -1.0), line.point(s, RAMP_HALF + 0.3, -1.0)
        strip(mesh, 'gr_concrete', b, a, SOOT)
        # one face closes the freeway's side of the gore
        k = int(np.argmax(far))
        p, q = f.point(self.s0 + way * s[k], side * INNER)[0], near[k] if not joined[k] else line.point(s[k], inn * RAMP_HALF)[0]
        for u, v in ((p, q), (q, p)):
            mesh.quad('gr_concrete', u - (0, 0, 1.0), v - (0, 0, 1.0), v + (0, 0, 1.0), u + (0, 0, 1.0), colour='#d9b23a')
        mesh.poly('gr_asphalt', mouth, self.surface, '#e6e2d8', cell=3)
        for sign in (-1, 1):                                # low kerbs beside the mouth
            q = line.stations(low, self.end + 5, 3)
            p = line.at(q, sign * (RAMP_HALF + 0.12))
            keep = shapely.distance(self.net.paved, shapely.points(p)) > 0.8
            p = p[keep]
            if len(p) > 1:
                z = self.surface(p[:, 0], p[:, 1])
                fade = np.linspace(0.45, 0.16, len(p))
                for d0, d1, u0, u1 in ((-0.16, -0.16, -0.5, 1), (-0.16, 0.16, 1, 1), (0.16, 0.16, 1, -0.5)):
                    n = line.at(q[keep], sign * (RAMP_HALF + 0.12) + 1) - p
                    a = np.column_stack([p + n * d0, z + (fade if u0 == 1 else u0)])
                    b = np.column_stack([p + n * d1, z + (fade if u1 == 1 else u1)])
                    strip(mesh, 'gr_concrete', a, b, CLEAN)
        self.piers(mesh)

    @staticmethod
    def edge(mesh, inside, outside, left):
        """A parapet standing on the slab's edge; left: it is on the left side."""
        h = np.array([0, 0, 0.9])
        rows = [inside, inside + h, outside + h, outside - (0, 0, 1.0)]
        for a, b in zip(rows, rows[1:]):
            strip(mesh, 'gr_concrete', *((a, b) if left else (b, a)), CLEAN)

    def piers(self, mesh):
        line = self.line
        roads = self.net.paved.union(self.net.walks)
        for d in np.arange(16, self.end, 19.0):
            for shift in (0, 4, -4, 7, -7):
                q = line.at([d + shift], 0)[0]
                if roads.distance(Point(q)) > 1.2:
                    break
            else:
                continue
            g, z = float(self.heights.top(*q[:, None])[0]), float(line.z(d + shift))
            if z - g < 3.4:
                continue
            t = line.heading(d + shift)
            turn = math.degrees(math.atan2(t[1], t[0]))
            mesh.box('gr_concrete', (*q, g - 0.5), (1.3, 1.6, z - 1.0 - g), turn, '#c4bcac', faces='nsew', grade=(0.62, 0.95))
            mesh.box('gr_concrete', (*q, z - 1.75), (1.5, 5.4, 0.8), turn, '#c4bcac', faces='nsewb', grade=(0.7, 0.9))


RELAID = (0, 330, 505, 760, 965, 1180, 1420, 1600, 1905, 2400)
# (side, from, to): walls that keep the noise from the homes below
QUIET = [(1, 430, 700), (1, 890, 1010), (1, 1330, 1540), (-1, 1500, 1690), (1, 1760, 1900)]


def parapet(mesh, f, a, b, side):
    """What stands on the barrier from a to b: painted noise walls beside homes,
    a steel hand rail where the view is worth it."""
    walls = [(max(a, p), min(b, q)) for k, p, q in QUIET if k == side and min(b, q) - max(a, p) > 12]
    l0, l1 = DECK - 0.42, DECK - 0.20
    for p, q in walls:
        for (u0, u1), colour in (((0.95, 1.55), '#b98468'), ((1.55, 2.9), '#e3d5b8'), ((2.9, 3.3), '#6f9a96')):
            for lat, turned in ((l0, False), (l1, True)):       # the drivers' side, the town's side
                row = [(lat, u0), (lat, u1)]
                extrude(mesh, f, f.stations(p, q), row[::-1] if turned else row, [(colour, 0.82, 1.0) if not turned else (colour, 1.0, 0.82)], side)
        extrude(mesh, f, f.stations(p, q), [(l0, 3.3), (l1, 3.3)], '#6f9a96', side)
        for n, s in enumerate(np.linspace(p + 0.3, q - 0.3, int((q - p) / 6) + 1)):
            t, c = f.heading(s), f.at([s], side * (DECK - 0.31))[0]
            z, turn = float(f.z(s)), math.degrees(math.atan2(t[1], t[0]))
            mesh.box('gr_concrete', (*c, z + 0.9), (0.42, 0.44, 2.65), turn, '#c9a88c', NOCOL, faces='nsewt')
            if n % 4 == 1:                                      # a stepped sun on every fourth panel
                for r, colour in ((1.5, '#d39a72'), (1.05, '#e6c98c'), (0.6, '#b98468')):
                    m = f.at([s + 3.0], side * (l0 - 0.02 - (1.5 - r) * 0.02))[0]
                    fan = [m + t * r * math.cos(w) for w in np.linspace(0, math.pi, 7)]
                    up = [z + 1.56 + 0.85 * r * math.sin(w) for w in np.linspace(0, math.pi, 7)]
                    for i in range(6):
                        tri = [(*m, z + 1.56), (*fan[i], up[i]), (*fan[i + 1], up[i + 1])]
                        mesh.tris('gr_concrete', tri if side < 0 else tri[::-1], np.zeros((3, 2)), colour, NOCOL)
    edges = [a, *(v for w in walls for v in w), b]
    for p, q in zip(edges[::2], edges[1::2]):
        if q - p < 6:
            continue
        lat = DECK - 0.18
        extrude(mesh, f, f.stations(p, q), [(lat - 0.05, 1.32), (lat - 0.05, 1.42), (lat + 0.05, 1.42), (lat + 0.05, 1.32), (lat - 0.05, 1.32)], '#8fa3a3', side, role=NOCOL)
        for s in np.linspace(p + 0.2, q - 0.2, int((q - p) / 9) + 2):
            t, c = f.heading(s), f.at([s], side * lat)[0]
            mesh.box('gr_concrete', (*c, float(f.z(s)) + 0.93), (0.14, 0.07, 0.42), math.degrees(math.atan2(t[1], t[0])), '#7d9090', NOCOL, faces='ns')


def median(mesh, f, a, b):
    """Slats on the middle barrier that keep headlights out of drivers' eyes,
    and reflectors along the lanes' edges."""
    for s in np.arange(a, b, 3.0):
        if int(s / 190) % 3 == 2:                               # some stretches lost theirs
            continue
        t, c = f.heading(s), f.at([s], 0)[0]
        turn = math.degrees(math.atan2(t[1], t[0])) + 35
        mesh.box('gr_concrete', (*c, float(f.z(s)) + 0.88), (0.42, 0.05, 0.72), turn, '#3f7f7a' if int(s / 3.0) % 5 else '#e0a63c', NOCOL, faces='ns')


def noses(mesh, f, ramps):
    """Yellow drums and a striped board where a ramp parts from the deck."""
    for r in ramps:
        if 'off-ramp' not in r.name:
            continue
        s = r.s0 + r.way * r.closed
        for k, (back, across) in enumerate(((1.3, 0.3), (2.5, 0.3), (2.4, -0.65), (3.7, 0.3), (3.6, -0.6))):
            c = f.at([s - r.way * back], r.side * (INNER + across))[0]
            z = float(f.z(s - r.way * back))
            lathe(mesh, 'gr_concrete', (*c, z), [(0.42, 0), (0.45, 0.45), (0.40, 0.95), (0.0, 1.0)], 8, ['#e8b62c', '#f3efe2' if k % 2 else '#e8b62c', '#4a4a48'])


def freeway(mesh, f, ramps, net, heights):
    end = TUNNEL_WEST + DEPTH
    s = f.s[(f.s >= TUNNEL_EAST - DEPTH + 4 - .01) & (f.s <= end + .01)]
    for side in (-1, 1):
        for k, (a, b) in enumerate(zip(RELAID, RELAID[1:])):        # stretches laid in different years
            q = f.stations(max(a, s[0]), min(b, s[-1]))
            extrude(mesh, f, q, [(0.3, 0.0), (INNER, 0.0)], ('#e9e5dc', '#bdb9b2', '#ffffff')[(k + (side > 0)) % 3], side, 'gr_asphalt')
        gaps = sorted(r.open_span() for r in ramps if r.side == side)
        at = s[0]
        for a, b in [*gaps, (s[-1], s[-1])]:
            q = np.unique(np.r_[at, f.s[(f.s > at) & (f.s < a)], a])
            if a - at > 1:
                extrude(mesh, f, q, BARRIER, BARRIER_COLOURS, side)
                parapet(mesh, f, a=at, b=a, side=side)
            at = b
    extrude(mesh, f, s, [(0.3, 0), (0.12, 0.32), (0.07, 0.9), (-0.07, 0.9), (-0.12, 0.32), (-0.3, 0)][::-1],
            [(CLEAN, 0.7, 0.95), CLEAN, CLEAN, CLEAN, (CLEAN, 0.95, 0.7)])
    extrude(mesh, f, s, BELOW, [('#9a9486', 1, .8), ('#8d8779', .8, .7), ('#87816f', .75, .75), ('#8d8779', .7, .8), ('#9a9486', .8, 1)])
    for r in ramps:
        r.build(mesh)
    piers(mesh, f, net, heights)
    tunnels(mesh, f, heights)
    cutting(mesh, f, heights)
    paint(mesh, f, ramps)
    gantries(mesh, f)
    median(mesh, f, TUNNEL_EAST + 30, TUNNEL_WEST - 30)
    noses(mesh, f, ramps)
    graffiti(mesh, f, heights, net)


def piers(mesh, f, net, heights):
    """Two columns under a headstock every 36 m, clear of every road."""
    roads = net.paved.buffer(0.9)
    walks = net.walks
    d = TUNNEL_EAST + 22
    while d < 2150:
        best = None
        for shift in (0, 3, -3, 6, -6, 9, -9, 12, -12):
            for reach in (6.0, 7.4, 4.4, 9.0):
                q = [Point(p) for p in f.at([d + shift] * 2, [-reach, reach])]
                if any(roads.contains(p) for p in q):
                    continue
                cost = abs(shift) + abs(reach - 6) * 2 + 7 * sum(walks.distance(p) < 0.6 for p in q)
                if best is None or cost < best[0]:
                    best = (cost, d + shift, reach)
        if best:
            _, at, reach = best
            t = f.heading(at)
            turn = math.degrees(math.atan2(t[1], t[0]))
            top = float(f.z(at)) - 2.1
            c = f.at([at], 0)[0]
            low = [float(heights.top(*p[:, None])[0]) for p in f.at([at] * 2, [-reach, reach])]
            if top - max(low) > 1.5:
                wide = 2 * max(reach + 1.3, 7.6)
                mesh.box('gr_concrete', (*c, top - 1.3), (1.9, wide, 1.32), turn, '#bdb5a5', faces='nsewb', grade=(0.68, 0.9))
                for lat, g in zip((-reach, reach), low):
                    p = f.at([at], lat)[0]
                    column = [(0.85, 0), (0.85, 0.35), (0.72, 0.5), (0.72, top - 1.3 - g + 0.6)]
                    coat = ['#7d766a', '#a59d8e', '#c4bcac']
                    if PILLAR_ROW.buffer(4).contains(Point(p)):     # a market of tiled pillars
                        column[2:3] = [(0.74, 0.4), (0.74, 2.7), (0.72, 2.72)]
                        coat = ['#2b3a44', '#2b3a44', ('#2f7f7c', '#d9803f', '#a93f3a', '#e0ab3c')[int(p[0] / 36 + (lat > 0)) % 4], '#f3e6c8', '#cfc6b4']
                    if UNDERDECK.buffer(4).contains(Point(p)):      # the skaters have painted theirs
                        coat = ['#3b3f4a', '#f6ead0', ('#e4704e', '#4f9a9c', '#f0c25a', '#7a5a8c')[int(p[0] + 2 * p[1]) % 4]]
                    lathe(mesh, 'gr_concrete', (*p, g - 0.6), column, 8, coat, turn=turn + 22.5)
        d += 36


def wall_quad(mesh, a, b, lo, hi, colour, mat='gr_concrete', grade=None):
    a, b = np.asarray(a, float), np.asarray(b, float)
    mesh.quad(mat, (*a, lo[0]), (*b, lo[1]), (*b, hi[1]), (*a, hi[0]), colour=colour, grade=grade)


def tunnels(mesh, f, heights):
    """Portals at both ends. The way in is barred by a dark wall."""
    for at, way in ((TUNNEL_EAST, -1), (TUNNEL_WEST, 1)):
        z = float(f.z(at))
        half, high = DECK + 0.9, 6.4
        s = np.linspace(0, DEPTH, 6)
        dark = np.array([0.55, 0.30, 0.15, 0.07, 0.03, 0.012])
        rows = [f.point(at + way * s, side * half, up) for side, up in ((-1, -0.6), (-1, high), (1, high), (1, -0.6))]
        for a, b in zip(rows, rows[1:]):                    # walls and roof, seen from inside
            for i in range(5):
                q = (a[i], b[i], b[i + 1], a[i + 1]) if way > 0 else (b[i], a[i], a[i + 1], b[i + 1])
                k = rgb('#cfc6b4') * np.array([dark[j] for j in (i, i, i + 1, i, i + 1, i + 1)])[:, None]
                p = [q[j] for j in (0, 1, 2, 0, 2, 3)]
                mesh.tris('gr_concrete', p, np.array([(v[0] + v[1], v[2]) for v in p]) / 10, k)
        for lat in (-5.6, 5.6):                             # a row of lamps under the roof
            for d in (5, 13, 21):
                c = f.point(at + way * d, lat, high - 0.12)[0]
                turn = math.degrees(math.atan2(*f.heading(at)[::-1]))
                mesh.box('plain', c - (0, 0, 0.1), (2.4, 0.5, 0.18), turn, '#ffe9b8', NOCOL, faces='bnsew')
        back = [f.point(at + way * DEPTH, side * half * way)[0] for side in (1, -1)]
        wall_quad(mesh, back[0][:2], back[1][:2], [z - 1] * 2, [z + high] * 2, '#0b0b0b')
        # a sign and a boom across both carriageways say it is shut
        for lat in (-5.7, 5.7):
            c = f.point(at + way * 12, lat)[0]
            turn = math.degrees(math.atan2(*f.heading(at)[::-1]))
            mesh.box('gr_concrete', (*c[:2], c[2]), (0.5, 9.8, 0.95), turn, '#c98a2c', faces='nsewt')
        # the headwall
        top = z + high
        outer = half + (15 if way < 0 else 9)
        n = 1 if way < 0 else -1                            # it faces back along the freeway
        p = [f.at([at], lat)[0] for lat in np.array([-outer, -half, half, outer]) * n]
        foot = [float(heights.top(*q[:, None])[0]) - 2 for q in p]
        crown = top + 2.4
        lower = z + (2.0 if way < 0 else 5.0)
        out = -f.heading(at) * way
        front = [q + out * 0.05 for q in p]
        wall_quad(mesh, front[0], front[1], foot[:2], [lower, crown], '#d8cdb8', grade=(0.6, 1))
        wall_quad(mesh, front[2], front[3], foot[2:], [crown, lower], '#d8cdb8', grade=(0.6, 1))
        wall_quad(mesh, front[1], front[2], [top] * 2, [crown] * 2, '#e4dac6')
        turn = math.degrees(math.atan2(*f.heading(at)[::-1]))
        mid = f.at([at], 0)[0]
        mesh.box('gr_concrete', (*(mid + out * 0.2), crown), (1.1, 2 * half + 1.6, 0.55), turn, '#efe6d4', faces='nsewtb')
        for side in (-1, 1):
            q = f.at([at], side * (half + 0.5))[0] + out * 0.25
            mesh.box('gr_concrete', (*q, z - 1), (0.9, 1.3, high + 3.4), turn, '#efe6d4', faces='nsew', grade=(0.7, 1))
    # the eastern ridge the tunnel runs into
    px, py = f.at([TUNNEL_EAST], 0)[0]
    gx = px + np.array([0, 3, 8, 15, 24, 40, 62, 90, 130])
    gy = py + np.array([-78, -56, -40, -28, -14, 0, 14, 28, 40, 56, 78])
    X, Y = np.meshgrid(gx, gy, indexing='ij')
    side = 1 - smooth((np.abs(Y - py) - 10) / 66)
    deep = smooth((X - px + 9) / 26)
    fall = 1 - smooth((X - px - 60) / 70)
    base = P.height(np.minimum(X.ravel(), P.HALF), Y.ravel()).reshape(X.shape)
    Z = base - 1.5 + side * fall * 20.5 * deep * (0.85 + 0.35 * P.fbm(X, Y, 22, 97, 3))
    roof = (np.abs(Y - py) < 15) & (X < px + 45)
    Z = np.where(roof, np.maximum(Z, 16 + 7.4), Z)
    Z[0] = np.where(np.abs(Y[0] - py) < 15, 16 + 8.6, np.minimum(Z[0], base[0] + 1))
    Z[1:3] = np.where((np.abs(Y[1:3] - py) > 15) & (np.abs(Y[1:3] - py) < 30), np.maximum(Z[1:3], 13), Z[1:3])
    G = np.stack([X, Y, Z], -1)
    t = []
    for i in range(len(gx) - 1):
        for j in range(len(gy) - 1):
            a, b, c, d = G[i, j], G[i + 1, j], G[i + 1, j + 1], G[i, j + 1]
            t += [a, b, c, a, c, d]
    t = np.array(t)
    mesh.tris('gr_land', t, np.column_stack([t[:, 0] + 0.6 * t[:, 2], t[:, 1]]) / 11, land_colour(t[:, 0], t[:, 1], t[:, 2] + 9))
    rock_on_slopes(mesh, t)


def corridor(f):
    return f.band(CUTTING, TUNNEL_WEST, -DECK - 0.9, DECK + 0.9)


def cutting(mesh, f, heights):
    """Where the western hill rises past the deck: walls from deck to land.
    The land leaves `corridor` free."""
    a = CUTTING
    s = np.unique(np.r_[f.s[(f.s > a) & (f.s < TUNNEL_WEST)], a, TUNNEL_WEST])
    half = DECK + 0.9
    for side in (-1, 1):
        p = f.at(s, side * half)
        z = f.z(s)
        g = heights.top(p[:, 0], p[:, 1]) + KERB
        lo, hi = np.column_stack([p, np.minimum(z, g) - 3]), np.column_stack([p, np.maximum(g + 0.5, z - 0.6)])
        out = np.column_stack([f.at(s, side * (half + 0.5)), hi[:, 2]])
        inner, foot = f.point(s, side * (DECK - 0.1), -0.05), f.point(s, side * half, -0.05)
        # wall, its cap, the cap's back and the floor beside the deck
        for a_, b_, colour in ((lo, hi, '#a89d88'), (hi, out, '#e2d8c4'), (out, out - (0, 0, 2), '#cbbfa8'), (inner, foot, SOOT)):
            strip(mesh, 'gr_concrete', *((a_, b_) if side > 0 else (b_, a_)), colour)
    left, right = f.at([a, a], [half, -half])
    z = float(f.z(a))
    wall_quad(mesh, left, right, [z - 9] * 2, [z - 0.6] * 2, '#a89d88', grade=(0.6, 1))


def over_tunnel(f):
    """The hill keeps a roof's thickness above the western tunnel."""
    line = LineString(f.line)

    def change(x, y, z):
        near = np.flatnonzero((x < -600) & (y > 450) & (y < 720))
        if not len(near):
            return z
        pts = shapely.points(x[near], y[near])
        s, d = shapely.line_locate_point(line, pts), shapely.distance(line, pts)
        on = smooth((s - TUNNEL_WEST + 2.5) / 1.2) * (1 - smooth((s - TUNNEL_WEST - DEPTH - 4) / 25))
        roof = f.z(s) + 7.6 - np.maximum(d - DECK - 2, 0) * 0.8
        z = z.copy()
        z[near] = np.where(on > 0, np.maximum(z[near], roof * on + z[near] * (1 - on)), z[near])
        return z
    return change


SIGNS = [('DOWNTOWN\nHarbor Ave', '^', '1'), ('Harbor Ave\nPort Terminals', '/', '4'), ('Midtown\nMarket St', '/', '3'),
         ('Palm Shore\nPlaza St', '/', '2'), ('Coast Hwy\nNorth', '^', ''), ('Dry Flats\nEast', '^', ''),
         ('Port Meridian\nCity Limit', '', ''), ('TUNNEL\nCLOSED', '', '')]
TAGS = ['NOVA', 'kelp', 'SOL 9', 'RIPTIDE', 'mira', 'DUSTY K', 'LOWTIDE', 'ZED']


def sign_atlas():
    """8 road signs (left half, 2 x 4) and 8 graffiti pieces (right half)."""
    n = 1024
    img = Image.new('RGBA', (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for k, (text, arrow, exit_) in enumerate(SIGNS):
        x, y = k % 2 * 256, k // 2 * 256
        board = (150, 74, 30) if 'TUNNEL' in text else (28, 98, 66)
        d.rectangle((x, y, x + 255, y + 255), fill=(*board, 255))
        d.rounded_rectangle((x + 7, y + 7, x + 248, y + 248), 16, outline=(236, 238, 230, 255), width=6)
        if exit_:
            d.text((x + 128, y + 34), 'EXIT ' + exit_, font=ImageFont.truetype(FONT, 32), fill=(240, 240, 232, 255), anchor='mm')
            d.line((x + 10, y + 58, x + 246, y + 58), fill=(236, 238, 230, 255), width=4)
        for i, line in enumerate(text.split('\n')):
            size = 46
            while ImageFont.truetype(FONT, size).getlength(line) > 216:
                size -= 1
            d.text((x + 128, y + 96 + 50 * i), line, font=ImageFont.truetype(FONT, size), fill=(240, 240, 232, 255), anchor='mm')
        cx, cy = x + 128, y + 208
        if arrow == '^':
            d.polygon([(cx, cy + 28), (cx - 26, cy), (cx + 26, cy)], fill=(240, 240, 232, 255))
            d.rectangle((cx - 9, cy - 26, cx + 9, cy + 2), fill=(240, 240, 232, 255))
        elif arrow == '/':
            d.line((cx - 24, cy + 26, cx + 16, cy - 14), fill=(240, 240, 232, 255), width=16)
            d.polygon([(cx + 30, cy - 28), (cx - 12, cy - 22), (cx + 24, cy + 14)], fill=(240, 240, 232, 255))
    r = np.random.default_rng(99)
    inks = [((232, 74, 95), (250, 214, 92)), ((40, 164, 190), (240, 240, 235)), ((246, 150, 50), (70, 40, 120)),
            ((120, 200, 90), (20, 40, 60)), ((220, 90, 180), (250, 240, 240)), ((70, 90, 210), (150, 230, 240)),
            ((240, 220, 80), (200, 50, 50)), ((235, 235, 230), (30, 30, 34))]
    for k, text in enumerate(TAGS):
        big = Image.new('RGBA', (512, 256), (0, 0, 0, 0))
        e = ImageDraw.Draw(big)
        fill, rim = inks[k]
        size = 150
        face = '/usr/share/fonts/truetype/freefont/FreeSansBoldOblique.ttf' if k % 2 else FONT
        while ImageFont.truetype(face, size).getlength(text) > 420:
            size -= 4
        font = ImageFont.truetype(face, size)
        for _ in range(26):                                 # a cloud of spray behind the letters
            x, y, q = r.uniform(60, 450), r.uniform(80, 180), r.uniform(18, 46)
            e.ellipse((x - q, y - q, x + q, y + q), fill=(*rim, 150))
        e.text((262, 134), text, font=font, fill=(18, 18, 22, 255), anchor='mm', stroke_width=16, stroke_fill=(18, 18, 22, 255))
        e.text((256, 126), text, font=font, fill=(*fill, 255), anchor='mm', stroke_width=7, stroke_fill=(*rim, 255))
        for _ in range(9):                                  # runs of paint
            x, y = r.uniform(90, 420), r.uniform(130, 170)
            e.line((x, y, x, y + r.uniform(20, 70)), fill=(*fill, 220), width=4)
        big = big.rotate(r.uniform(-5, 5)).resize((512, 128))
        img.paste(big, (512, k * 128))
    a = np.asarray(img) / 255
    fade = np.clip((cloud(n, 14, 5, 98) - 0.22) * 6, 0.35, 1)
    a = a.copy()
    a[:, 512:, 3] *= fade[:, 512:]
    a[:, :512, :3] *= (0.86 + 0.2 * cloud(n, 6, 5, 97))[:, :512, None]
    return a


material('gr_signs', 1, sign_atlas, alpha='BLEND')


def sign_uv(k):
    x, y = k % 2 * 0.25, k // 2 * 0.25
    return x + .001, 1 - y - .249, x + .249, 1 - y - .001


def tag_uv(k):
    return 0.502, 1 - (k + 1) / 8 + .002, 0.998, 1 - k / 8 - .002


def paint(mesh, f, ramps):
    """Lane lines, joints and worn tracks on the deck, all measured along it."""
    ink = Ink()
    a, b = TUNNEL_EAST - 20, TUNNEL_WEST + 20
    for side in (-1, 1):
        for lat, row, w in ((0.75, 'yellow', .07), (4.6, 'dash', .07), (8.4, 'white', .07)):
            ink.ribbon(f, a, b, side * lat - w, side * lat + w, row, 1)
        for lat in (2.7, 6.5):
            ink.ribbon(f, a, b, side * lat - 1.6, side * lat + 1.6, 'wear', 0, 0.8)
        for s in np.arange(TUNNEL_EAST + 22, b - 25, 36.0):  # expansion joints
            lo, hi = sorted((side * 0.3, side * INNER))
            ink.across(f, s - 0.12, s + 0.12, lo, hi, 'grime', 2)
            ink.across(f, s - 0.03, s + 0.03, lo, hi, 'white', 3, 0.35)
        way = -side                                         # traffic keeps right
        rng = np.random.default_rng(300 + side)
        for s in np.arange(a + 40, b - 40, 23.0):           # a repaired deck: patches, tar, rubber, oil
            what = rng.random()
            lane, t = side * (2.7, 6.5)[int(rng.integers(2))], f.heading(s) * way
            if what < 0.30:
                ink.stamp('patch', *f.at([s], lane)[0], 3.4, rng.uniform(5, 16), t, 1, rng.uniform(0.5, 0.95), '#ffffff', bool(rng.random() < 0.5))
            elif what < 0.45:
                ink.stamp('skid', *f.at([s], lane)[0], 2.0, rng.uniform(12, 22), t + rng.normal(0, 0.06, 2), 2, 0.8)
            elif what < 0.62:
                ink.stamp('oil', *f.at([s], side * 9.6)[0], 1.4, rng.uniform(1.5, 3), t, 2, 0.7)
            elif what < 0.75:
                ink.stamp('leaves', *f.at([s], side * 10.2)[0], 1.3, 5.0, t, 2, 0.9)
        for s in np.arange(a + 90, b - 60, 170.0):
            for lane in (2.7, 6.5):
                ink.stamp('straight', *f.at([s], side * lane)[0], 1.5, 5.0, f.heading(s) * way, 3)
    for r in ramps:                                         # hatching where the lanes part
        for k in range(9):
            s = r.s0 + r.way * (r.closed - 7 - 2.6 * k)
            wide = float(np.interp(r.closed - 7 - 2.6 * k, r.line.s, r.gap)) if k < 5 else 0
            if wide > 0.5:
                ink.across(f, s - 0.22, s + 0.22, *sorted((r.side * (INNER - 1.6), r.side * (INNER + wide))), 'white', 2)
    for r in ramps:
        end = r.line.length - 9
        for lat in (-RAMP_HALF + 0.35, RAMP_HALF - 0.35):
            first = r.closed if (lat > 0) == (r.inward() > 0) else 0
            ink.ribbon(r.line, first, end, lat - 0.06, lat + 0.06, 'yellow' if lat > 0 else 'white', 1)
        ink.ribbon(r.line, 0, end, -1.6, 1.6, 'wear', 0, 0.8)
        up = -1 if 'on-ramp' in r.name else 1
        for s in (end - 14, end - 50):
            ink.stamp('straight', *r.line.at([s], 0)[0], 1.3, 4, r.line.heading(s) * up)
    ink.lay(mesh, Surface(mesh, {'gr_asphalt'}))


def gantries(mesh, f):
    """Sign bridges over the deck. Traffic keeps right."""
    steel = '#9a9c98'
    # where, then the signs for traffic along the line (its right side) and against it
    for s, ahead, back in ((268, (1, 0), (6, 5)), (640, (0, 4), (5,)), (1075, (2, 4), (0, 5)), (1690, (4,), (3, 0)), (2010, (7, 4), (3,))):
        t = f.heading(s)
        turn = math.degrees(math.atan2(t[1], t[0]))
        z = float(f.z(s))
        for side in (-1, 1):
            p = f.at([s], side * (DECK - 0.18))[0]
            mesh.box('gr_concrete', (*p, z + 0.9), (0.34, 0.34, 6.6), turn, steel, faces='nsew')
        c = f.at([s], 0)[0]
        for h, d in ((5.9, .22), (7.3, .22)):
            mesh.box('gr_concrete', (*c, z + h), (d, 2 * DECK, d), turn, steel, NOCOL, faces='ewtb')
        lat = np.linspace(-DECK, DECK, 13)
        for i in range(12):
            a, b = f.at([s], lat[i])[0], f.at([s], lat[i + 1])[0]
            lo, hi = (5.95, 7.4) if i % 2 else (7.4, 5.95)
            for u, v, m, n in ((a, b, lo, hi), (b, a, hi, lo)):
                mesh.quad('gr_concrete', (*u, z + m), (*v, z + n), (*v, z + n + .14), (*u, z + m + .14), colour=steel, role=NOCOL)
        for signs, way in ((ahead, 1), (back, -1)):
            for n, k in enumerate(signs):
                right = -way
                mid = right * (3.1 + 4.3 * n)
                p = f.at([s], mid)[0] - t * way * 0.24
                r = np.array([t[1], -t[0]]) * way * 1.9      # to the driver's right
                q0, q1 = p - r, p + r
                mesh.quad('gr_signs', (*q0, z + 5.6), (*q1, z + 5.6), (*q1, z + 9.0), (*q0, z + 9.0), sign_uv(k), role=NOCOL)
                back_ = t * way * 0.06
                mesh.quad('gr_concrete', (*(q1 + back_), z + 5.6), (*(q0 + back_), z + 5.6), (*(q0 + back_), z + 9.0),
                          (*(q1 + back_), z + 9.0), colour='#6e7170', role=NOCOL)


def lamp_props(world, f):
    """Twin-armed lamps on the median."""
    grey = '#8f928f'
    full, mid, far = Mesh(), Mesh(), Mesh()
    full.tube('plain', [(0, 0, 0.8), (0, 0, 9.6)], [0.11, 0.07], 6, grey)
    for side in (-1, 1):
        full.tube('plain', [(0, 0, 9.3), (0, side * 1.2, 9.85), (0, side * 2.6, 9.95)], 0.05, 4, grey, caps=False)
        full.box('plain', (0, side * 2.8, 9.86), (0.34, 0.9, 0.14), colour='#6d706e', role=NOCOL)
        full.box('plain', (0, side * 2.8, 9.84), (0.26, 0.7, 0.02), colour='#fff1cf', role=NOCOL, faces='b')
        for m in (mid, far):
            m.quad('plain', (0, 0, 9.4), (0, side * 3.2, 9.85), (0, side * 3.2, 10.0), (0, 0, 9.6), colour=grey, role=NOCOL)
            m.quad('plain', (0, side * 3.2, 9.85), (0, 0, 9.4), (0, 0, 9.6), (0, side * 3.2, 10.0), colour=grey, role=NOCOL)
    mid.box('plain', (0, 0, 0.8), (0.17, 0.17, 8.8), colour=grey, role=NOCOL, faces='nsew')
    far.box('plain', (0, 0, 0.8), (0.17, 0.17, 8.8), colour=grey, role=NOCOL, faces='ns')
    world.prop_model('gr_freeway_lamp', full, mid, far, lights=[world.light('#ffd8a0', 1.1, 12.0, (0, side * 2.8, 9.7)) for side in (-1, 1)])
    for s in np.arange(TUNNEL_EAST + 40, TUNNEL_WEST - 10, 48):
        t = f.heading(s)
        world.prop('gr_freeway_lamp', *f.point(s, 0)[0], math.degrees(math.atan2(t[1], t[0])))


def beneath(ink, f, lots):
    """The space below the deck: bay lines on old tar, graffiti on the piers."""
    under = lots.buffer(-3)
    for side in (-1, 1):
        for s in np.arange(TUNNEL_EAST + 20, 1120, 2.7):
            p, q = f.at([s, s], [side * 3.4, side * 8.6])
            if under.contains(LineString([p, q])):
                ink.across(f, s - .05, s + .05, *sorted((side * 3.4, side * 8.6)), 'white', 1, 0.75)
                if int(s * 7) % 5 == 0:
                    ink.stamp('oil', *f.at([s + 1.35], side * 6.4)[0], 1.3, 2.0, (0, 1), 1, 0.7)
        for s in np.arange(TUNNEL_EAST + 26, 1120, 31.0):
            p = f.at([s], side * 1.0)[0]
            if under.contains(Point(p)):
                ink.stamp(('web', 'patch', 'leaves', 'crack')[int(s) % 4], *p, 4.0, 4.0, (s % 3 - 1, 1), 1, 0.9)


def graffiti(mesh, f, heights, net):
    """Painted screens between some of the columns, where people hang out."""
    rng = np.random.default_rng(12)
    lots = net.paved.union(net.walks).buffer(4)
    n = 0
    for s in np.arange(TUNNEL_EAST + 60, 1420, 72.0):
        for side in (-1, 1):
            c = f.at([s, s + 13], side * 10.4)
            if lots.intersects(LineString(c)):
                continue
            g = heights.land(c[:, 0], c[:, 1])
            t = (c[1] - c[0]) / np.linalg.norm(c[1] - c[0])
            turn = math.degrees(math.atan2(t[1], t[0]))
            mid = c.mean(0)
            mesh.box('gr_concrete', (*mid, g.min() - 0.4), (13, 0.3, 3.3), turn, '#c2b9a8', faces='nsewt', grade=(0.6, 1))
            out = np.array([t[1], -t[0]])
            for face in (-1, 1):
                for k in range(2):
                    m = mid + t * (k * 6 - 3 + rng.uniform(-.6, .6)) * face + out * face * 0.175
                    w = rng.uniform(4.4, 5.6)
                    a, b = m - t * w / 2 * face, m + t * w / 2 * face
                    h = g.min() + rng.uniform(0.35, 0.8)
                    mesh.quad('gr_signs', (*a, h), (*b, h), (*b, h + w * 0.38), (*a, h + w * 0.38), tag_uv(n % 8), role=NOCOL)
                    n += 1


# --- The park ------------------------------------------------------------------------------

POND = Polygon(P.curve([(-268, 222), (-256, 203), (-232, 197), (-212, 205), (-198, 216), (-182, 208), (-160, 206), (-144, 220),
                        (-150, 240), (-172, 249), (-192, 240), (-204, 234), (-222, 248), (-250, 250), (-268, 222)], 4.0)).buffer(0)
PLAZA = (-222, 168)                                         # the round garden by the water
BRIDGE = ((-200, 209), (-198, 243))                         # over the pond's narrow waist
WALKS = [
    # the loop, then what leads into it
    [(-300, 110), (-205, 101), (-112, 110), (-97, 150), (-99, 200), (-103, 262), (-128, 291), (-205, 297), (-282, 291),
     (-311, 262), (-313, 200), (-311, 150), (-300, 110)],
    [(-205, 78), (-206, 101), (-216, 140), PLAZA], [PLAZA, (-258, 160), (-290, 178), (-313, 200), (-342, 201)],
    [PLAZA, (-206, 188), BRIDGE[0]], [BRIDGE[1], (-200, 262), (-206, 297), (-205, 319)],
    [PLAZA, (-180, 178), (-140, 184), (-99, 196), (-76, 197)],
    [(-341, 78), (-318, 96), (-300, 110)], [(-77, 78), (-98, 95), (-112, 110)],
    [(-341, 318), (-300, 303), (-282, 291)], [(-77, 318), (-108, 304), (-128, 291)],
    [(-140, 184), (-132, 240), (-128, 291)],
    # to the band shell and the playground
    [(-216, 140), (-190, 128), (-168, 137), (-150, 136), (-126, 128), (-112, 110)], [(-150, 136), (-146, 160), (-140, 184)],
    [(-216, 140), (-240, 126), (-262, 122), (-290, 118), (-300, 110)], [(-262, 134), (-262, 160)]]
SHELL = (-168, 160)                                         # the band shell, open to the south-west
PLAYGROUND = (-262, 134)
MEADOW = ((-232, 268), (-172, 268), (-120, 150), (-150, 116), (-285, 210), (-262, 180), (-240, 112))    # picnic tables


def shell_floor():
    """Gravel in front of the band shell, where people sit."""
    return wedge(0, 19, 175, 275, SHELL).union(Point(SHELL).buffer(6.5))


def park_paths():
    lines = [LineString(P.curve([tuple(map(float, p)) for p in w], 4.0)).buffer(1.7) for w in WALKS]
    return unary_union([*lines, Point(PLAZA).buffer(15), shell_floor()]).buffer(1.2).buffer(-1.2).difference(POND.buffer(0.6)).simplify(0.05)


def park_keep_clear():
    """Where nobody should plant a tree in the park: water, paths, garden."""
    return unary_union([park_paths(), POND, LineString(BRIDGE).buffer(3), Point(PLAYGROUND).buffer(12.5),
                        *(Point(q).buffer(3) for q in MEADOW)]).buffer(1.0)


class Pond:
    def __init__(self):
        c = np.array(POND.exterior.coords)
        self.level = float(np.median(P.height(c[:, 0], c[:, 1]))) - 0.35
        shapely.prepare(POND)

    def dig(self, x, y, z):
        near = np.flatnonzero((np.abs(x + 205) < 100) & (np.abs(y - 224) < 60))
        if len(near):
            pts = shapely.points(x[near], y[near])
            d = shapely.distance(POND, pts)
            deep = np.where(shapely.contains(POND, pts), shapely.distance(POND.exterior, pts), 0)
            w = 1 - smooth(d / 20)
            z = z.copy()
            bank = z[near] * (1 - w) + (self.level + 0.12) * w
            z[near] = np.where(deep > 0, self.level - 0.1 - 0.9 * smooth(deep / 5), bank)
        return z


def calm_water():
    """Still water under trees and sky, seen from the shore."""
    n = 512
    long = 0.6 * cloud(n, 3, 5, 121) + 0.4 * noise(n, 24, 122)
    ripple = np.sin(np.arange(n)[:, None] * math.tau * 18 / n + 7 * cloud(n, 4, 4, 123))
    a = np.clip(0.38 + 0.45 * (long - 0.5) + 0.05 * ripple, 0, 1)[..., None]
    c = np.array([0.17, 0.23, 0.20]) * (1 - a) + np.array([0.50, 0.58, 0.61]) * a
    glint = (np.clip(ripple - 0.80, 0, 1) * 5 * (cloud(n, 9, 4, 124) > 0.56))[..., None]
    return np.concatenate([np.clip(c + 0.10 * glint, 0, 1), np.full((n, n, 1), 0.86)], 2)


# Cut-out plants, a 4 x 1 atlas: name -> place
PLANTS = ['reeds', 'lavender', 'roses', 'daisies']


def plant_atlas():
    s = 256
    out = np.zeros((s, 4 * s, 4))
    r = np.random.default_rng(131)
    for k, name in enumerate(PLANTS):
        img = Image.new('RGBA', (s, s), (74, 92, 50, 0))
        d = ImageDraw.Draw(img)
        for i in range({'reeds': 46, 'lavender': 60, 'roses': 70, 'daisies': 70}[name]):
            x = r.uniform(14, s - 14)
            h = r.uniform(0.35, 0.97) ** 0.8 * s * (1 if name in ('reeds', 'lavender') else 0.9)
            lean = r.uniform(-26, 26)
            g = r.uniform(0.7, 1.25)
            green = tuple(int(v * g) for v in ((118, 128, 66) if name == 'reeds' else (86, 108, 62)))
            tip = (x + lean, s - h)
            d.line([(x, s), (x + lean * 0.3, s - h * 0.55), tip], fill=(*green, 255), width=5 if name != 'reeds' else 6)
            if name == 'reeds' and i % 3 == 0:
                d.rounded_rectangle((tip[0] - 5, tip[1], tip[0] + 5, tip[1] + 34), 5, fill=(112, 78, 46, 255))
            elif name == 'lavender':
                c = (int(132 * g), int(104 * g), int(168 * g))
                d.rounded_rectangle((tip[0] - 6, tip[1], tip[0] + 6, tip[1] + 60), 6, fill=(*np.clip(c, 0, 255), 255))
            elif name in ('roses', 'daisies'):
                for _ in range(3):
                    lx, ly = x + r.uniform(-20, 20), s - h * r.uniform(0.1, 0.8)
                    d.ellipse((lx - 13, ly - 8, lx + 13, ly + 8), fill=(*green, 255))
                pick = [(206, 64, 72), (224, 120, 124), (238, 196, 186)] if name == 'roses' else [(244, 238, 220), (240, 190, 70), (232, 130, 60)]
                q = r.uniform(6, 11)
                c = pick[r.integers(3)]
                d.ellipse((tip[0] - q, tip[1] - q, tip[0] + q, tip[1] + q), fill=(*c, 255))
                d.ellipse((tip[0] - q / 3, tip[1] - q / 3, tip[0] + q / 3, tip[1] + q / 3), fill=(*(int(v * .7) for v in c), 255))
        a = np.asarray(img) / 255
        out[:, k * s:(k + 1) * s] = a
        out[:, k * s:(k + 1) * s, :3] *= np.linspace(1.08, 0.62, s)[:, None, None]
    return np.clip(out, 0, 1)


material('gr_water', 9, calm_water, alpha='BLEND')
material('gr_plants', 1, plant_atlas, alpha='MASK')


def plant(mesh, name, x, y, z, w, h, turn, tone=1.0):
    """Two crossed cut-outs, seen from both sides."""
    k = PLANTS.index(name)
    u0, u1 = k / 4 + 0.004, (k + 1) / 4 - 0.004
    for a in (turn, turn + 90):
        d = np.array([math.cos(math.radians(a)), math.sin(math.radians(a))]) * w / 2
        p, q = (x - d[0], y - d[1]), (x + d[0], y + d[1])
        for s, t in ((p, q), (q, p)):
            mesh.quad('gr_plants', (*s, z), (*t, z), (*t, z + h), (*s, z + h), (u0, 0.01, u1, 0.99),
                      np.full(3, tone), NOCOL)


def bed(mesh, rng, shape, z, names, gap=0.75, h=(0.5, 0.8)):
    """A flower bed: clumps in drifts of one kind each. z: number or function."""
    x0, y0, x1, y1 = shape.bounds
    gx, gy = np.meshgrid(np.arange(x0, x1, gap), np.arange(y0, y1, gap))
    p = np.column_stack([gx.ravel(), gy.ravel()]) + rng.uniform(-gap * 0.35, gap * 0.35, (gx.size, 2))
    p = p[shapely.contains(shape.buffer(-0.25), shapely.points(p))]
    if not len(p):
        return
    zz = z(p[:, 0], p[:, 1]) if callable(z) else np.full(len(p), z)
    drift = np.clip(P.fbm(p[:, 0], p[:, 1], 7, 141, 2) * 1.6 - 0.3, 0, 0.999) * len(names)
    for (x, y), h0, k in zip(p, zz, drift.astype(int)):
        tall = rng.uniform(*h)
        plant(mesh, names[k], x, y, h0 - 0.03, gap * 1.5, tall, rng.uniform(0, 90), rng.uniform(0.85, 1.1))


def park(mesh, heights, block, pond):
    """Lawns, winding paths, a round garden, a pond with a bridge."""
    paths = park_paths().intersection(block)
    edging = paths.buffer(0.22).intersection(block).difference(paths).difference(POND)
    margin = POND.buffer(0.9)                               # stones along the water
    soft = Point(PLAYGROUND).buffer(11.5, quad_segs=8).difference(paths.union(edging))       # rubber ground to play on
    lawn = block.difference(unary_union([paths, edging, margin, soft]))
    rng = np.random.default_rng(151)
    ring = [Point(PLAZA).buffer(q, quad_segs=10) for q in (15, 11.2, 7.6, 6.9, 3.4)]
    beds = ring[1].difference(ring[2])
    gaps = unary_union([LineString([(PLAZA[0] - 16 * math.cos(a), PLAZA[1] - 16 * math.sin(a)),
                                    (PLAZA[0] + 16 * math.cos(a), PLAZA[1] + 16 * math.sin(a))]).buffer(1.5)
                        for a in np.radians([22.5, 67.5, 112.5, 157.5])])
    beds = beds.difference(gaps)

    def grass(x, y):
        k = mix('#bccb9c', '#dccb94', smooth((P.fbm(x, y, 42, 152, 3) - 0.45) * 5))
        d = shapely.distance(paths, shapely.points(x, y))
        return k * (0.80 + 0.20 * smooth(d / 5))[:, None] * dirtied(x, y, 153, 0.12)[:, None]
    mesh.poly('gr_lawn', lawn, heights.land, cell=7, tint=grass)
    mesh.poly('gr_gravel', paths.difference(ring[0]), heights.land, '#e2d8c6', cell=10, tint=lambda x, y: dirtied(x, y, 154, 0.12))
    mesh.poly('gr_concrete', edging, heights.land, '#e6dcc8', cell=10)
    drop = Point(PLAYGROUND[0] - 3, PLAYGROUND[1] - 2).buffer(5.5, quad_segs=7)
    for shape, colour in ((soft.intersection(drop), '#e0a95c'), (soft.difference(drop), '#5f9aa0')):
        mesh.poly('gr_asphalt', shape, heights.land, colour, cell=10)
    edging_ring = soft.boundary.buffer(0.14).difference(paths)
    mesh.poly('gr_concrete', edging_ring, lambda u, v: heights.land(u, v) + 0.03, '#efe5d2', role=NOCOL)
    circle = ring[0].intersection(paths)
    mesh.poly('gr_pavers', circle.difference(unary_union([beds, ring[2]])), heights.land, '#dcc8ac')
    mesh.poly('gr_pavers', ring[2].difference(ring[3]), heights.land, '#8f8578')
    mesh.poly('gr_pavers', ring[3].difference(ring[4]), heights.land, '#e6cfae', turn=45)
    for q in parts(beds):
        zz = float(heights.land(*np.array(q.centroid.coords[0])[:, None])[0])
        mesh.prism('gr_concrete', q, zz - 0.4, zz + 0.32, None, '#e2d6c0', grade=(0.6, 1))
        mesh.prism('gr_concrete', q.difference(q.buffer(-0.25)), zz + 0.2, zz + 0.40, 'gr_concrete', '#efe6d4', '#efe6d4')
        mesh.poly('gr_land', q.buffer(-0.24), zz + 0.3, '#6f5b46')
        bed(mesh, rng, q.buffer(-0.2), zz + 0.3, ['lavender', 'roses', 'daisies'], 0.95)
    # a stone sundial in the middle
    zz = float(heights.land(*np.array(PLAZA, float)[:, None])[0])
    lathe(mesh, 'gr_concrete', (*PLAZA, zz - 0.1), [(3.4, 0), (3.4, 0.25), (2.7, 0.25), (2.7, 0.42), (0.7, 0.42), (0.42, 0.7), (0.38, 1.1), (1.0, 1.3), (1.0, 1.42), (0, 1.44)],
          16, ['#b9ae9c', '#e2d6c0', '#b9ae9c', '#d6c9b2', '#cfc2ab', '#cfc2ab', '#cfc2ab', '#e2d6c0', '#e8ddc8'])
    mesh.quad('plain', (PLAZA[0], PLAZA[1] - .7, zz + 1.3), (PLAZA[0], PLAZA[1] + .6, zz + 1.3), (PLAZA[0], PLAZA[1] + .6, zz + 2.0), (PLAZA[0], PLAZA[1] + .5, zz + 2.0), colour='#5d8a7a', role=NOCOL)
    mesh.quad('plain', (PLAZA[0], PLAZA[1] + .6, zz + 1.3), (PLAZA[0], PLAZA[1] - .7, zz + 1.3), (PLAZA[0], PLAZA[1] + .5, zz + 2.0), (PLAZA[0], PLAZA[1] + .6, zz + 2.0), colour='#5d8a7a', role=NOCOL)
    # the pond: bed, water, stones and reeds
    mesh.poly('gr_land', margin.difference(POND), heights.land, '#8d7b5e', cell=5)
    mesh.poly('gr_land', POND, heights.top, '#5d5a42', cell=4)
    mesh.poly('gr_water', POND.buffer(0.35), pond.level, role=NOCOL)
    for c in rings(margin.difference(POND)):                # close the step between bank and bed
        z = heights.land(c[:, 0], c[:, 1])
        for i in range(len(c)):
            k = (i + 1) % len(c)
            if POND.exterior.distance(Point((c[i] + c[k]) / 2)) < 0.05:
                mesh.quad('gr_land', (*c[k], pond.level - .6), (*c[i], pond.level - .6), (*c[i], z[i]), (*c[k], z[k]), colour='#6b5d47')
    rim = Line(np.array(POND.exterior.coords))
    way = 1 if POND.exterior.is_ccw else -1
    s = 0.0
    bridge = LineString(BRIDGE)
    while s < rim.length:
        size = rng.uniform(0.35, 0.75)
        p = rim.at([s], -way * rng.uniform(0.1, 0.55))[0]
        if bridge.distance(Point(p)) > 2.0:
            boulder(mesh, (*p, pond.level + 0.10), size, rng, '#c9c0ae')
        s += size * rng.uniform(1.7, 2.6)
    for s in np.arange(0, rim.length, 1.1):
        if P.fbm(np.array([s]), np.array([3.0]), 16, 155, 2)[0] > 0.52:
            p = rim.at([s], way * rng.uniform(0.5, 1.7))[0]
            if bridge.distance(Point(p)) > 2.4:
                plant(mesh, 'reeds', *p, pond.level - 0.25, 1.5, rng.uniform(1.3, 2.0), rng.uniform(0, 90), rng.uniform(0.85, 1.1))
    for _ in range(26):                                     # lily pads
        a, b = rng.choice([(-240, 232), (-170, 222), (-232, 214)]) + rng.normal(0, 4.5, 2)
        if POND.buffer(-2).contains(Point(a, b)):
            lily = Point(a, b).buffer(rng.uniform(0.35, 0.7), quad_segs=2)
            mesh.poly('plain', lily, pond.level + 0.03, '#5f7d43', NOCOL)
    timber_bridge(mesh, heights)
    # beds of flowers where paths meet
    for x, y, q in ((-205, 118, 4.5), (-306, 134, 3.4), (-104, 128, 3.4), (-292, 250, 4.5), (-222, 283, 4.5), (-176, 283, 4), (-120, 212, 3.6)):
        shape = Point(x, y).buffer(q, quad_segs=5).difference(paths.buffer(0.8))
        for piece in parts(shape):
            mesh.poly('gr_land', piece, lambda u, v: heights.land(u, v) + 0.05, '#7d6850', role=NOCOL, cell=4)
            bed(mesh, rng, piece, heights.land, ['roses', 'daisies', 'lavender'], 0.95)


def timber_bridge(mesh, heights):
    a, b = (np.array(p, float) for p in BRIDGE)
    long = np.linalg.norm(b - a)
    t = (b - a) / long
    n = np.array([-t[1], t[0]])
    za, zb = (float(heights.land(*p[:, None])[0]) for p in (a, b))
    rng = np.random.default_rng(161)
    s = np.linspace(0, long, 45)

    def z(q):
        return za + (zb - za) * q / long + 1.15 * np.sin(np.pi * q / long) ** 1.5 + 0.03
    def at(q, lat, up):
        return (*(a + t * q + n * lat), z(q) + up)
    for q0, q1 in zip(s, s[1:]):                            # planks
        k = np.array([0.62, 0.45, 0.30]) * rng.uniform(0.62, 0.95)
        mesh.quad('gr_concrete', at(q0, -1.5, 0), at(q1 - 0.02, -1.5, 0), at(q1 - 0.02, 1.5, 0), at(q0, 1.5, 0), colour=k)
    c = s[::4]
    for q0, q1 in zip(c, c[1:]):
        for lat in (-1.5, 1.5):
            for lo, hi, colour in ((-0.45, 0.03, '#6b4a33'), (0.98, 1.10, '#8a5f3f'), (0.52, 0.60, '#7d5638')):
                for u, v in (((q0, lat), (q1, lat)), ((q1, lat), (q0, lat))):
                    mesh.quad('gr_concrete', at(*u, lo), at(*v, lo), at(*v, hi), at(*u, hi), colour=colour, role=NOCOL)
            for u, v in ((q0, q1), (q1, q0)):
                mesh.quad('plain', at(u, lat, -0.3), at(v, lat, -0.3), at(v, lat, 1.1), at(u, lat, 1.1), role=COL)
        mesh.quad('gr_concrete', at(q0, 1.5, -0.4), at(q1, 1.5, -0.4), at(q1, -1.5, -0.4), at(q0, -1.5, -0.4), colour='#4a3526', role=NOCOL)
    turn = math.degrees(math.atan2(t[1], t[0]))
    for q in c:
        for lat in (-1.5, 1.5):
            x, y, h = at(q, lat, 0)
            deep = 1.9 if 4 < q < long - 4 else 0.5
            mesh.box('gr_concrete', (x, y, h - deep), (0.16, 0.16, deep + 1.18), turn, '#6b4a33', NOCOL, faces='nsewt')


# --- Meridian Square -------------------------------------------------------------------------

def wedge(r0, r1, a0, a1, at, step=7.5):
    """A piece of a ring between two angles (degrees)."""
    a = np.radians(np.linspace(a0, a1, max(2, int(abs(a1 - a0) / step) + 1)))
    u = np.column_stack([np.cos(a), np.sin(a)])
    return Polygon(np.vstack([u * r1, u[::-1] * r0]) + at)


def meridian_square(mesh, heights):
    """Paving round a compass star, a tiered fountain, raised gardens and a
    stepped terrace. A mosaic path runs due north through it: the meridian.
    street.py adds the trees, tables, stalls and lights."""
    x, y, w, d, _ = P.LOTS['square']
    ground = float(P.height(x, y)) + KERB
    centre = np.array([x, y], float)
    lot = P.lot_polygon('square')
    lot = lot.union(next(b for b in P.blocks() if b.contains(Point(x, y))))
    rng = np.random.default_rng(171)

    def disc(q):
        return Point(x, y).buffer(q, quad_segs=16)
    stone = {'cream': '#e9dcc4', 'sand': '#c9bcaa', 'clay': '#b98a76', 'dark': '#77706a', 'pale': '#d9cfbf'}

    def pave(shape, colour, turn=0.0):
        mesh.poly('gr_pavers', shape, ground, stone[colour], turn=turn, cell=20, tint=lambda u, v: dirtied(u, v, 172, 0.10))
    left = lot

    def lay(shape, colour, turn=0.0):
        nonlocal left
        piece = shape.intersection(left)
        pave(piece, colour, turn)
        left = left.difference(shape)
    lay(disc(7.6), 'dark')
    # the star: four long points on the compass, four short between them
    spin = np.radians(np.arange(0, 360, 22.5))
    long = np.where(np.arange(16) % 4 == 0, 19.6, np.where(np.arange(16) % 4 == 2, 15.5, 10.4))
    tips = centre + np.column_stack([np.cos(spin), np.sin(spin)]) * long[:, None]
    for k in range(16):                                     # each point has a light and a dark half
        if k % 2 == 0:
            for j, colour in ((k - 1, 'clay' if k % 4 == 0 else 'sand'), (k + 1, 'dark' if k % 4 == 0 else 'clay')):
                lay(Polygon([centre, tips[k], tips[j % 16]]).buffer(0), colour, k * 22.5)
    lay(disc(20), 'cream', 45)
    lay(disc(21), 'dark')
    lay(disc(22), 'sand')
    beds = [wedge(24.0, 31.5, a + 13, a + 77, centre) for a in (0, 90, 180, 270)]
    left = left.difference(unary_union(beds))
    lay(disc(33.5).difference(disc(32.7)), 'dark')
    # the meridian: a path of diamonds from the southern edge to the terrace
    for y0, y1 in ((y - 54, y - 22), (y + 22, y + 40)):
        path = box(x - 2.3, y0, x + 2.3, y1)
        for k, q in enumerate(np.arange(y0 + 2, y1 - 1.9, 4.0)):
            for r, colour in ((0.75, 'cream'), (1.45, 'dark'), (2.0, 'clay')):
                lay(Polygon([(x - r, q), (x, q - r), (x + r, q), (x, q + r)]).intersection(path), colour, 45)
        lay(box(x - 2.0, y0, x + 2.0, y1), 'cream', 90)
        lay(path, 'dark')
    # the arms to east and west, and the shady rooms where the trees stand
    for side in (-1, 1):
        lay(between(x + side * 22, y - 1.5, x + side * 60, y + 1.5), 'sand', 90)
        for shape in (between(x + side * 7.4, y - 49, x + side * 17, y - 30), between(x + side * 44, y - 13, x + side * 56, y + 21)):
            lay(shape.difference(shape.buffer(-0.35, join_style='mitre')).difference(disc(33.5)), 'dark')
            lay(shape.difference(disc(33.5)), 'clay', 45)
    # the field: a grid of dark bands
    lines = [LineString([(x + q, y - 80), (x + q, y + 80)]) for q in range(-48, 49, 12)] + \
            [LineString([(x - 80, y + q), (x + 80, y + q)]) for q in range(-48, 49, 12)]
    bands = unary_union([q.buffer(0.3, cap_style='flat') for q in lines]).difference(disc(33.5))
    rim = lot.difference(lot.buffer(-1.6, join_style='mitre'))
    lay(rim, 'dark')
    lay(bands, 'sand')
    checks = [box(x + 12 * i, y + 12 * j, x + 12 * i + 12, y + 12 * j + 12) for i in range(-5, 5) for j in range(-5, 5) if (i + j) % 2]
    lay(unary_union(checks), 'cream', 90)
    lay(lot, 'sand')
    # raised gardens
    for q in beds:
        body = q.buffer(-0.05)
        mesh.prism('gr_concrete', body, ground - 0.3, ground + 0.45, None, '#d9ccb4', grade=(0.55, 1))
        mesh.prism('gr_concrete', q.buffer(0.06).difference(q.buffer(-0.45)), ground + 0.42, ground + 0.54, 'gr_concrete', '#cfc2a9', '#efe5d2')
        soil = q.buffer(-0.44)
        core = q.buffer(-2.1)
        mesh.poly('gr_land', soil.difference(core), ground + 0.44, '#7a6650')
        mesh.poly('gr_lawn', core, ground + 0.50, '#c6cca8')
        mesh.prism('gr_lawn', core.difference(core.buffer(-0.45)), ground + 0.44, ground + 0.95, 'gr_lawn', '#7f8f60', '#93a56e', grade=(0.55, 1))
        bed(mesh, rng, soil.difference(core.buffer(0.1)), ground + 0.44, ['lavender', 'roses', 'daisies', 'lavender'], 0.85, (0.45, 0.75))
    # the terrace before City Hall
    for k in range(3):
        step = box(x - 21 + 0.4 * k, y + 40 + 0.4 * k, x + 21 - 0.4 * k, y + 51.5)
        mesh.prism('gr_concrete', step, ground - 0.1, ground + 0.15 * (k + 1), None, '#c9bca4', grade=(0.72, 1))
        inside = box(x - 20.6 + 0.4 * k, y + 40.4 + 0.4 * k, x + 20.6 - 0.4 * k, y + 51.5)
        mesh.poly('gr_concrete', step.difference(inside) if k < 2 else step.difference(inside.buffer(-0.5)), ground + 0.15 * (k + 1), '#efe5d2')
    mesh.poly('gr_pavers', inside.buffer(-0.5), ground + 0.45, '#e2cdb0', turn=45)
    fountain(mesh, (x, y, ground))


def fountain(mesh, at):
    """Two steps, a wide basin and three bowls the water falls between."""
    x, y, z = at
    pale, shade = '#efe5d2', '#cdbfa6'
    lathe(mesh, 'gr_concrete', at, [(7.6, 0), (7.6, 0.15), (7.0, 0.15), (7.0, 0.30), (6.4, 0.30), (6.4, 0.78), (6.5, 0.80), (6.5, 0.92), (5.9, 0.92), (5.9, 0.2)], 32,
          [shade, pale, shade, pale, '#d9ccb4', pale, pale, pale, '#8fa39b'])
    lathe(mesh, 'gr_concrete', at, [(1.7, 0.2), (1.5, 0.9), (0.62, 1.15), (0.5, 1.9), (0.7, 2.15), (2.9, 2.5), (3.05, 2.72), (2.8, 2.72), (2.6, 2.6)], 20,
          [shade, pale, pale, shade, '#a89c86', pale, pale, pale])
    lathe(mesh, 'gr_concrete', at, [(0.45, 2.5), (0.34, 3.5), (0.5, 3.75), (1.55, 4.0), (1.65, 4.18), (1.45, 4.18)], 16, [shade, shade, '#a89c86', pale, pale])
    lathe(mesh, 'gr_concrete', at, [(0.24, 4.0), (0.18, 4.6), (0.42, 4.85), (0.2, 5.1), (0.0, 5.5)], 10, [shade, pale, pale, '#d2a548'])
    for q, h in ((5.92, 0.68), (2.82, 2.66), (1.47, 4.12)):
        mesh.poly('gr_water', Point(x, y).buffer(q, quad_segs=8), z + h, '#d6f0f2', NOCOL)
    v0, v1 = ROW['fall']
    # falling sheets, broken into strands by the texture
    for r0, h0, r1, h1, sides in ((3.0, 2.70, 3.55, 0.70, 20), (1.62, 4.16, 2.05, 2.68, 14)):
        a = np.linspace(0, math.tau, sides + 1)
        for i in range(sides):
            top = [(x + math.cos(q) * r0, y + math.sin(q) * r0, z + h0) for q in a[i:i + 2]]
            mid = [(x + math.cos(q) * (r0 * 0.25 + r1 * 0.75), y + math.sin(q) * (r0 * 0.25 + r1 * 0.75), z + h0 * 0.62 + h1 * 0.38) for q in a[i:i + 2]]
            low = [(x + math.cos(q) * r1, y + math.sin(q) * r1, z + h1) for q in a[i:i + 2]]
            u = i * 0.09, (i + 1) * 0.09
            vm = v0 + (v1 - v0) * 0.4
            for (p, q), (s, t), va, vb in ((mid, top, vm, v0), (low, mid, v1, vm)):
                f, g = [p, q, t, s], [(u[0], va), (u[1], va), (u[1], vb), (u[0], vb)]
                for pick in ((0, 1, 2, 0, 2, 3), (1, 0, 3, 1, 3, 2)):
                    mesh.tris('gr_strips', [f[k] for k in pick], [g[k] for k in pick], (1, 1, 1, 0.8), NOCOL)
    # jets from the rim towards the middle
    for k in range(12):
        a = k * math.tau / 12 + 0.26
        u = np.array([math.cos(a), math.sin(a)])
        side = np.array([-u[1], u[0]])
        q = np.linspace(0, 1, 7)
        rad, up = 5.6 - 2.5 * q, 0.7 + 6.2 * q * (1 - q)
        c = np.column_stack([x + u[0] * rad, y + u[1] * rad, z + up])
        for i in range(6):
            wide = 0.05 + 0.05 * q[i]
            for off in (np.array([*side, 0]) * wide, np.array([0, 0, wide])):
                f = [c[i] - off, c[i + 1] - off, c[i + 1] + off, c[i] + off]
                g = [(0.02 + .03 * i, v0 + .01), (0.02 + .03 * i, v0 + .03), (0.05 + .03 * i, v0 + .03), (0.05 + .03 * i, v0 + .01)]
                for pick in ((0, 1, 2, 0, 2, 3), (1, 0, 3, 1, 3, 2)):
                    mesh.tris('gr_strips', [f[j] for j in pick], [g[j] for j in pick], (1, 1, 1, 0.9), NOCOL)


def lay_by_walls(mesh, heights, lay_bys, ink):
    """A low stone wall round every viewpoint, bays, and rock below it."""
    for q in lay_bys:
        wall = Line(q.outer)
        s = wall.stations(5, wall.length - 5, 5)
        c = wall.at(s, 0)
        p = np.column_stack([c, heights.top(c[:, 0], c[:, 1])])
        side = [(-0.25, -1.4), (-0.25, 0.62), (0.25, 0.62), (0.25, -1.4)]
        mesh.sweep('gr_rock', p, side[:2], '#cbbda6')
        mesh.sweep('gr_concrete', p, [(-0.31, 0.60), (-0.31, 0.70), (0.31, 0.70), (0.31, 0.60)], '#e3d8c4')
        mesh.sweep('gr_rock', p, side[2:], '#cbbda6')
        a, b = q.span
        lo, hi = q.road.half + 2.6, q.road.half + q.depth - 0.8
        for s in np.arange(a + 3, b - 2, 2.9):
            ink.across(q.road, s - .05, s + .05, *sorted((q.side * lo, q.side * hi)), 'white', 1, 0.9)


# --- All together ---------------------------------------------------------------------

def tiles(world, mesh):
    """Hand the ground out as one model per 320 m square, named by district."""
    chunks = {}
    for (role, mat), items in mesh.parts.items():
        p, uv, c = (np.vstack([q[k] for q in items]) for k in range(3))
        mid = p.reshape(-1, 3, 3).mean(1)
        key = np.floor(mid[:, :2] / TILE).astype(int)
        for i, j in np.unique(key, axis=0):
            pick = np.repeat((key == (i, j)).all(1), 3)
            chunks.setdefault((i, j), Mesh()).tris(mat, p[pick], uv[pick], c[pick], role)
    for (i, j), m in sorted(chunks.items()):
        x, y = (i + 0.5) * TILE, (j + 0.5) * TILE
        where = P.district_at(x, y) or ('Sea' if not P.LAND.contains(Point(x, y)) else 'Hills' if y > 340 else 'Outskirts')
        name = f"ground_{where.lower().replace(' ', '_')}_{i + 4}{j + 4}"
        world.place(world.model(name, m), (0, 0, 0), group=f'Ground/{where}', name=f'Ground {where} {i + 4}{j + 4}')


def sections(world, mesh):
    """The freeway in stretches of 300 m."""
    chunks = {}
    for (role, mat), items in mesh.parts.items():
        p, uv, c = (np.vstack([q[k] for q in items]) for k in range(3))
        key = np.floor(p.reshape(-1, 3, 3).mean(1)[:, :2] / 300).astype(int)
        for i, j in np.unique(key, axis=0):
            pick = np.repeat((key == (i, j)).all(1), 3)
            chunks.setdefault((i, j), Mesh()).tris(mat, p[pick], uv[pick], c[pick], role)
    for n, (_, m) in enumerate(sorted(chunks.items()), 1):
        world.place(world.model(f'freeway_{n}', m), (0, 0, 0), group='Ground/Freeway', name=f'Freeway {n}')


def meet_backdrop():
    """The backdrop's land starts at the playable square's edge with a corner
    every 62 m; ours bends to the same line over the last 45 m."""
    s = np.unique(np.r_[np.arange(-16, 17) * 62.0, -P.HALF, P.HALF])
    s = s[np.abs(s) <= P.HALF]

    def line(x, y):
        shore = np.clip(shapely.distance(shapely.points(x, y), P.LAND.exterior) / 90, 0, 1)
        return np.maximum(P.height(x, y), 3) * shore - 1.5 * (1 - shore)
    edge = np.full(len(s), P.HALF)
    north, east = line(s, edge), line(edge, s)

    def change(x, y, z):
        for far, along, row in ((y, x, north), (x, y, east)):
            w = smooth(1 - (P.HALF - far) / 45) * (y > -700)
            z = np.where(w > 0, z * (1 - w) + (np.interp(along, s, row) - KERB) * w, z)
        return z
    return change


def skirts(mesh, heights, shape, near, deep=0.5):
    """Short walls under the land's edge where it runs along `near`."""
    for c in rings(shape):
        c, _ = cut_ring(c)
        d = np.roll(c, -1, 0)
        on = shapely.distance(near, shapely.points((c + d) / 2)) < 0.05
        z = heights.land(c[:, 0], c[:, 1])
        e = np.roll(z, -1)
        for i in np.flatnonzero(on):
            mesh.quad('gr_land', (*c[i], z[i] - deep), (*d[i], e[i] - deep), (*d[i], e[i]), (*c[i], z[i]), colour='#8f7c5e', role=NOCOL)


def build(world):
    net = Net()
    heights = Heights(net)
    lay_bys = [Pullout(net, *q) for q in PULLOUTS]
    heights.patches += [q.level for q in lay_bys]
    f = freeway_line()
    pond = Pond()
    heights.patches += [over_tunnel(f), pond.dig, meet_backdrop()]
    ramps = [Ramp(f, net, heights, q) for q in RAMPS]
    heights.add_dips(dropped_kerbs(net))
    heights.add_dips([r.dip() for r in ramps])
    mouths = unary_union([r.mouth()[1] for r in ramps])
    m = Mesh()
    inner, outer = kerbs(m, net, heights)
    m.poly('gr_asphalt', net.paved.difference(inner), heights.top, '#f2efe8', cell=CELL,
           tint=lambda x, y: dirtied(x, y, 80, 0.12))
    walk = net.walks.difference(outer.union(mouths))
    m.poly('gr_slabs', walk, heights.land, '#ddd8cc', cell=CELL, tint=lambda x, y: dirtied(x, y, 82, 0.16))
    m.poly('gr_lawn', net.median.difference(outer), heights.land, '#d8c79a', cell=CELL)
    square = box(-P.HALF, -P.HALF, P.HALF, P.HALF)
    streets = unary_union([net.paved, net.walks, net.median])
    rest = square.intersection(P.LAND).difference(streets)
    coast = Coast(net, rest)
    view = unary_union([q.shape for q in lay_bys]).difference(streets)
    wild = blocks(m, heights, parts(rest.difference(coast.sand)), mouths).difference(unary_union([view, corridor(f)]))
    for q in parts(view):
        m.poly('gr_asphalt', q, heights.top, '#eae6dc', cell=CELL)
    # the land beside hill roads: a gravel shoulder that runs into grass
    hill = unary_union([q.strip.buffer(1.6) for q in net.roads if q.kind == 'hill'])

    def colour(x, y):
        c = land_colour(x, y, heights.top(x, y))
        d, i = net.bare.query(np.column_stack([x, y]))
        k = 1 - smooth((d - net.bare_half[i] - 0.4) / 2.2)
        return mix(c, '#b0a28c', 0.85 * k)
    pit = quarry.region().difference(streets)
    wild = wild.difference(pit)
    before = len(m.parts[SOLID, 'gr_land'])
    m.poly('gr_land', wild.intersection(hill), heights.land, cell=CELL, tint=colour)
    m.poly('gr_land', wild.difference(hill), heights.land, cell=CELL, tint=colour)
    open_land = np.vstack([q[0] for q in m.parts[SOLID, 'gr_land'][before:]])
    rock_on_slopes(m, open_land)
    quarry.land(m, heights, pit, colour, boulder)
    skirts(m, heights, wild, net.paved.union(view))
    skirts(m, heights, wild, quarry.region().boundary)
    rim = LineString([(-P.HALF, P.HALF), (P.HALF, P.HALF), (P.HALF, -P.HALF)])
    skirts(m, heights, wild, rim, 5.0)
    clear = unary_union([streets, net.dirt, P.freeway(), P.ramps(), *(P.lot_polygon(k) for k in P.LOTS)])
    roads = unary_union([q.strip for q in net.roads])
    homes = hill_lots()
    for road in net.roads:
        if road.kind == 'hill':
            others = unary_union([q.strip for q in net.roads if q is not road] + [q.shape for q in lay_bys] + homes)
            rock_cuts(m, heights, road, others)
    rails(m, heights, net, unary_union([q.shape for q in lay_bys] + homes + [
        a.strip.intersection(b.strip) for n, a in enumerate(net.roads) for b in net.roads[n + 1:] if a.strip.intersects(b.strip)]).buffer(6))
    boulders(m, heights, wild, clear)
    outcrops(m, heights, wild, clear)
    surf = Ink()
    beach(m, surf, heights, coast)
    surf.lay(m, Surface(m, {'gr_sand'}), 0.03)
    promenade(m, heights, coast)
    quays(m, heights)
    ink = Ink()
    markings(ink, net)
    lay_by_walls(m, heights, lay_bys, ink)
    lots = [q for q in parts(rest) if block_style(q) == 'Under']
    beneath(ink, f, unary_union(lots).difference(unary_union([UNDERDECK, PILLAR_ROW, PARKING_SOUTH, PARK_AND_RIDE])))
    paint_sites(ink)
    ink.lay(m, Surface(m, {'gr_asphalt', 'gr_concrete', 'gr_slabs', 'gr_gravel', 'gr_pavers'}))
    worn = Ink()
    for road in net.roads:
        if road.kind == 'dirt':
            worn.ribbon(road, 0, road.length, -road.half - 0.8, road.half + 0.8, 'track', 0, 1.0, '#f0e0c8', step=12)
    for path in trails():
        worn.ribbon(path, 0, path.length, -1.1, 1.1, 'track', 0, 0.80, '#fff4e2', step=9)
    worn.lay(m, Surface(m, {'gr_land', 'gr_gravel'}))
    tiles(world, m)
    far_land(world, unary_union([POND.buffer(4), f.band(CUTTING - 40, f.length - 10, -DECK - 4, DECK + 4)]))
    road = Mesh()
    freeway(road, f, ramps, net, heights)
    sections(world, road)
    lamp_props(world, f)
    green, plaza = Mesh(), Mesh()
    park(green, heights, next(q for q in parts(rest) if q.contains(Point(P.LOTS['park'][:2]))), pond)
    world.place(world.model('ground_park', green), (0, 0, 0), group='Ground/Midtown', name='Meridian Park')
    meridian_square(plaza, heights)
    world.place(world.model('ground_square', plaza), (0, 0, 0), group='Ground/Downtown', name='Meridian Square')
    mole = Mesh()
    breakwater(mole)
    world.place(world.model('ground_breakwater', mole), (0, 0, 0), group='Ground/Coast', name='Breakwater')
