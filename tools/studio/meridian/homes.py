"""Where people live, and the hills: Southside, Vista Heights, The Crest, the
observatory, the hillside letters, the radio mast and the viewpoints.

Everything is built in the frame of a `Site`: x along the street, y into the
lot (the street is at -y), z 0 at the lot's reference height. A site knows the
ground under every local point, so foundations, fences, lawns and driveways
follow the hill.
"""
import math
import random

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import LineString, Point, Polygon, box

import plan as P
from ground import PULLOUTS     # also brings the lawn texture, the grass of every garden
from kit import COL, MATERIALS, NOCOL, PREFIX, SOLID, WATER, Mesh, World, cloud, image, material, noise, rgb, rot2

# Detail is loaded 700 m round the player (docs/content-packs.md). Landmarks are
# drawn to the horizon; every other house has a plain stand-in for far away.
HORIZON, LANDMARK, STAND_IN = 'horizon', 'landmark', 'stand_in'
PREFIX.update({HORIZON: 'NOCOL_GROUND_', LANDMARK: 'GROUND_', STAND_IN: 'NOCOL_FAR_'})

# --- Textures ----------------------------------------------------------------------


def stucco():
    n = 512
    grain = np.random.default_rng(1).random((n, n))
    streak = noise(n, 24, 5).mean(0)[None, :] * 0.5 + noise(n, 32, 6) * 0.5
    return image(0.90 + 0.07 * (cloud(n, 4, 5, 2) - 0.5) + 0.07 * (cloud(n, 48, 3, 3) - 0.5) + 0.04 * (grain - 0.5)
                 + 0.03 * (streak - 0.5))


def boards():
    """Lapped boards, 8 to a tile: house siding, fences, decks and doors."""
    n, rows = 512, 8
    r = np.random.default_rng(3)
    y = np.arange(n) / n * rows
    k, f = y.astype(int) % rows, y % 1
    lap = np.interp(f, [0, 0.05, 0.12, 0.85, 0.93, 1], [0.62, 0.93, 1.0, 0.93, 0.80, 0.50])[:, None]
    stretched = np.repeat(noise(n, 128, 4)[:, ::8], 8, 1)[:, :n]
    grain = 0.6 * stretched + 0.4 * noise(n, 64, 8)
    tone = (0.93 + 0.07 * r.random(rows))[k][:, None]
    a = lap * tone * (0.93 + 0.10 * (grain - 0.5))
    for row in range(rows):                                     # butt joints
        a[k == row, int(r.integers(0, n)):][:, :2] *= 0.7
    return image(a * 0.97)


def shingle():
    n, rows, tabs = 512, 12, 10
    r = np.random.default_rng(5)
    y, x = np.mgrid[0:n, 0:n] / n
    k = (y * rows).astype(int)
    u = x * tabs + (k % 2) * 0.5
    t = u.astype(int) % tabs
    f, g = y * rows % 1, u % 1
    a = (0.72 + 0.2 * r.random((rows, tabs)))[k, t]
    a = a * np.interp(f, [0, 0.12, 0.9, 1], [0.72, 1, 1.02, 0.6]) * np.where((g < 0.05) | (g > 0.97), 0.7, 1)
    return image(a * (0.86 + 0.28 * cloud(n, 64, 3, 6)))


def barrel_tile():
    n, rows, cols = 512, 6, 10
    r = np.random.default_rng(7)
    y, x = np.mgrid[0:n, 0:n] / n
    k, c = (y * rows).astype(int), (x * cols).astype(int)
    f, g = y * rows % 1, x * cols % 1
    round_ = 0.42 + 0.62 * np.sin(np.clip(g * 1.25, 0, 1) * math.pi) ** 0.6
    a = round_ * np.interp(f, [0, 0.08, 0.92, 1], [0.6, 1, 1, 0.75])
    tone = r.random((rows, cols))[k, c][..., None]
    colour = np.array([0.86, 0.62, 0.48]) * (1 - tone) + np.array([0.72, 0.47, 0.36]) * tone
    return np.clip(a[..., None] * colour * (0.9 + 0.25 * cloud(n, 8, 5, 8))[..., None] * 1.12, 0, 1)


def paving():
    """Poured concrete in 2 m bays: driveways, courts, alleys, retaining walls."""
    n = 512
    y, x = np.mgrid[0:n, 0:n] / n * 2
    edge = np.minimum(np.minimum(x % 1, 1 - x % 1), np.minimum(y % 1, 1 - y % 1))
    joint = np.interp(edge, [0, 0.005, 0.011, 0.05], [0.70, 0.74, 0.96, 1])
    stain = np.clip((cloud(n, 5, 6, 12) - 0.56) * 2.2, 0, 1)
    a = (0.86 + 0.12 * (cloud(n, 6, 6, 9) - 0.5) + 0.08 * (cloud(n, 90, 2, 10) - 0.5)) * joint * (1 - 0.22 * stain)
    return image(a * (0.96 + 0.08 * cloud(n, 2, 3, 15)), '#fbf7ef')


def leaf():
    """Dense foliage from above or the side; scaled up it is a lawn."""
    n = 512
    r = np.random.default_rng(11)
    img = Image.new('RGB', (n, n), (70, 84, 46))
    d = ImageDraw.Draw(img)
    for i in range(5200):
        depth = i / 5200
        x, y, a, s = r.random() * n, r.random() * n, r.random() * math.tau, 5 + 6 * r.random()
        g = 0.42 + 0.5 * depth + 0.16 * r.random()
        c = tuple(int(255 * min(1, v * g)) for v in (0.84 + 0.12 * r.random(), 0.96, 0.62))
        ux, uy = math.cos(a) * s, math.sin(a) * s
        shape = [(x - ux, y - uy), (x - uy * 0.4, y + ux * 0.4), (x + ux, y + uy), (x + uy * 0.4, y - ux * 0.4)]
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                if -20 < x + ox < n + 20 and -20 < y + oy < n + 20:
                    d.polygon([(px + ox, py + oy) for px, py in shape], fill=c)
    return np.asarray(img, float) / 255


FONTS = '/usr/share/fonts/truetype/'
BOLD, SERIF, SCRIPT, FAT = ('freefont/FreeSansBold.ttf', 'crosextra/Caladea-Bold.ttf',
                            'crosextra/Caladea-BoldItalic.ttf', 'dejavu/DejaVuSans-Bold.ttf')
S = 2                                                           # atlases are painted at twice the size


class Atlas:
    """A 1024 px picture with named cells; `cells` are pixels, top left first."""

    def __init__(self, name, cells, paint, alpha=None):
        self.cells = cells
        self.paint = paint
        self.name = material(name, 1, self.make, alpha)

    def uv(self, cell, part=(0, 0, 1, 1), inset=1.5):
        """(u0, v0, u1, v1) for Mesh.quad; part cuts inside the cell (v up)."""
        x0, y0, x1, y1 = self.cells[cell]
        x0, y0, x1, y1 = x0 + inset, y0 + inset, x1 - inset, y1 - inset
        w, h = x1 - x0, y1 - y0
        return ((x0 + w * part[0]) / 1024, 1 - (y1 - h * part[1]) / 1024,
                (x0 + w * part[2]) / 1024, 1 - (y1 - h * part[3]) / 1024)

    def make(self):
        return self.paint(self)


class Painter:
    """Draws one atlas cell with 0-1 coordinates, y down."""

    def __init__(self, cell, mode='RGB', ground='#cfcac0'):
        self.w, self.h = (cell[2] - cell[0]) * S, (cell[3] - cell[1]) * S
        self.img = Image.new(mode, (self.w, self.h), ground)
        self.d = ImageDraw.Draw(self.img)

    def p(self, x, y):
        return x * self.w, y * self.h

    def rect(self, x0, y0, x1, y1, colour):
        self.d.rectangle([*self.p(x0, y0), *self.p(x1, y1)], fill=colour)

    def poly(self, pts, colour):
        self.d.polygon([self.p(*q) for q in pts], fill=colour)

    def disc(self, x, y, r, colour):
        """r as a share of the cell's height."""
        cx, cy = self.p(x, y)
        r *= self.h
        self.d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=colour)

    def line(self, pts, colour, width):
        self.d.line([self.p(*q) for q in pts], fill=colour, width=max(1, int(width * self.h)), joint='curve')

    def fade(self, x0, y0, x1, y1, top, bottom):
        a, b = np.array(rgb8(top)), np.array(rgb8(bottom))
        steps = 40
        for i in range(steps):
            c = tuple(int(v) for v in a + (b - a) * i / (steps - 1))
            self.rect(x0, y0 + (y1 - y0) * i / steps, x1, y0 + (y1 - y0) * (i + 1) / steps, c)

    def text(self, x, y, words, height, colour, font=BOLD, outline=None, stroke=0.0, width=0.94):
        """Centred on x, y; height as a share of the cell, squeezed into width."""
        size = max(4, int(height * self.h))
        f = ImageFont.truetype(FONTS + font, size)
        while f.getlength(words) > width * self.w and size > 6:
            size -= 2
            f = ImageFont.truetype(FONTS + font, size)
        self.d.text(self.p(x, y), words, font=f, fill=colour, anchor='mm', stroke_width=int(stroke * self.h),
                    stroke_fill=outline)

    def glass(self, x0, y0, x1, y1, seed=0, lit=False, deep=False):
        """A pane: room behind, sky in front."""
        if lit:
            self.fade(x0, y0, x1, y1, '#ffd58a', '#c98a4c')
        else:
            self.fade(x0, y0, x1, y1, '#7f9fb4' if not deep else '#8fb2c8', '#2d3b47')
        r = random.Random(seed)
        w = x1 - x0
        for _ in range(3):                                      # slanted reflections
            a = x0 + w * r.uniform(-0.1, 0.8)
            b = a + w * r.uniform(0.05, 0.2)
            s = w * 0.25
            pts = [(min(max(q, x0), x1), y) for q, y in ((a + s, y0), (b + s, y0), (b, y1), (a, y1))]
            self.poly(pts, '#a9c3d2' if not lit else '#ffe2a8')
        self.fade(x0, y1 - (y1 - y0) * 0.35, x1, y1, '#3d4d59' if not lit else '#d79a58', '#28333c' if not lit else '#a8703e')


def rgb8(h):
    if not isinstance(h, str):
        return h
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def compose(atlas, painters, img):
    """Put the painted cells into the atlas picture and bring it to size."""
    for name, q in painters.items():
        img.paste(q.img, (atlas.cells[name][0] * S, atlas.cells[name][1] * S))
    return np.asarray(img.resize((1024, 1024), Image.LANCZOS), float) / 255


OPEN_CELLS = {
    'sash': (0, 0, 128, 192), 'blinds': (128, 0, 256, 192), 'slider': (256, 0, 512, 192), 'lit': (512, 0, 640, 192),
    'glass_a': (640, 0, 896, 256), 'door': (896, 0, 1024, 256), 'glass_b': (0, 192, 256, 448),
    'door_glass': (256, 192, 384, 448), 'security': (384, 192, 512, 448), 'garage': (512, 256, 832, 448),
    'slats': (832, 256, 1024, 448), 'laundry': (0, 448, 384, 672), 'barber': (384, 448, 768, 672),
    'store': (768, 448, 1024, 672), 'stained': (0, 672, 96, 896), 'pool': (96, 672, 352, 928),
    'patio_door': (352, 672, 608, 880), 'vent': (608, 672, 672, 736), 'grille': (672, 672, 800, 768),
    'shutter': (608, 768, 800, 928), 'kitchen': (800, 672, 1024, 832), 'court': (800, 832, 1024, 1024),
}


def paint_openings(atlas):
    c = {k: Painter(v) for k, v in atlas.cells.items()}
    frame, dark = '#f1eee6', '#2a2c2e'
    for name in ('sash', 'lit', 'blinds'):
        q = c[name]
        q.rect(0, 0, 1, 1, frame)
        for i, (y0, y1) in enumerate(((0.05, 0.49), (0.53, 0.95))):
            q.glass(0.09, y0, 0.91, y1, i + len(name), lit=name == 'lit')
        if name == 'sash':
            for s in (0, 1):
                q.poly([(0.09 + 0.82 * s, 0.05), (0.42 + 0.16 * s, 0.05), (0.26 + 0.48 * s, 0.94), (0.09 + 0.82 * s, 0.94)],
                       '#cdc6b6')
                for k in range(3):
                    x = 0.13 + 0.05 * k if not s else 0.87 - 0.05 * k
                    q.line([(x, 0.05), (x, 0.94)], '#b0a898', 0.006)
        if name == 'blinds':
            for k in range(17):
                q.rect(0.09, 0.05 + k * 0.034, 0.91, 0.072 + k * 0.034, '#d9d4c6')
        if name == 'lit':
            q.poly([(0.09, 0.05), (0.3, 0.05), (0.2, 0.94), (0.09, 0.94)], '#e8b878')
            q.disc(0.62, 0.62, 0.07, '#fff3c8')
        q.rect(0.05, 0.485, 0.95, 0.535, frame)
        q.rect(0.05, 0.53, 0.95, 0.54, '#8d8a84')
        q.rect(0.0, 0.965, 1, 1, '#b8b4aa')
    q = c['slider']
    q.rect(0, 0, 1, 1, '#d9dadb')
    q.glass(0.04, 0.05, 0.49, 0.94, 5)
    q.glass(0.52, 0.05, 0.96, 0.94, 8)
    q.rect(0.04, 0.05, 0.2, 0.94, '#c9b99e')
    for k in range(4):
        q.line([(0.06 + 0.037 * k, 0.05), (0.06 + 0.037 * k, 0.94)], '#a3947b', 0.008)
    for name, lit in (('glass_a', False), ('glass_b', True)):
        q = c[name]
        q.glass(0, 0, 1, 1, 21 + lit, deep=True)
        # a room behind: ceiling line, lamp, sofa, a picture
        warm = '#e9b878' if lit else '#5d6f7a'
        q.rect(0, 0.12, 1, 0.15, warm)
        q.rect(0.1, 0.70, 0.62, 0.86, '#39424a' if not lit else '#8c5f3c')
        q.rect(0.1, 0.62, 0.2, 0.86, '#434d55' if not lit else '#9b6b45')
        q.rect(0.66, 0.32, 0.88, 0.52, '#6f8490' if not lit else '#dba868')
        q.rect(0.8, 0.52, 0.815, 0.86, '#3a444c')
        q.disc(0.35, 0.2, 0.035, '#fff0c4')
        q.fade(0, 0.86, 1, 1, '#4a4038' if not lit else '#9c6a3e', '#2d2824' if not lit else '#6e4a2c')
        if lit:
            q.fade(0, 0, 1, 0.1, '#b9cdd8', '#d9b888')
    q = c['door']
    q.rect(0, 0, 1, 1, '#f4f1ea')
    for x in (0.12, 0.54):
        for y0, y1 in ((0.05, 0.26), (0.31, 0.60), (0.66, 0.93)):
            q.rect(x, y0, x + 0.34, y1, '#b9b5ac')
            q.rect(x + 0.03, y0 + 0.012, x + 0.34, y1, '#fbf9f4')
            q.rect(x + 0.05, y0 + 0.024, x + 0.31, y1 - 0.016, '#e6e2d9')
    q.disc(0.9, 0.52, 0.016, '#c8a24a')
    q = c['door_glass']
    q.rect(0, 0, 1, 1, '#ece8de')
    q.glass(0.14, 0.05, 0.86, 0.62, 3)
    for x in (0.38, 0.62):
        q.rect(x - 0.015, 0.05, x + 0.015, 0.62, '#ece8de')
    for y in (0.24, 0.43):
        q.rect(0.14, y - 0.008, 0.86, y + 0.008, '#ece8de')
    q.rect(0.14, 0.68, 0.86, 0.94, '#c4c0b6')
    q.rect(0.18, 0.70, 0.86, 0.94, '#dedacf')
    q.disc(0.93, 0.55, 0.014, '#c8a24a')
    q = c['security']
    q.rect(0, 0, 1, 1, '#e4e1da')
    q.rect(0.08, 0.04, 0.92, 0.96, '#3a3c3d')
    for k in range(9):
        q.line([(0.12 + 0.095 * k, 0.04), (0.12 + 0.095 * k, 0.96)], '#c9c6bf', 0.007)
    for y in (0.33, 0.66):
        q.rect(0.08, y - 0.015, 0.92, y + 0.015, '#d8d5ce')
    q.disc(0.5, 0.5, 0.09, '#d8d5ce')
    q.disc(0.5, 0.5, 0.06, '#3a3c3d')
    q = c['garage']
    q.rect(0, 0, 1, 1, '#f2efe8')
    for r_ in range(4):
        q.rect(0, r_ / 4, 1, r_ / 4 + 0.012, '#96928a')
        for k in range(4):
            x = 0.03 + k * 0.245
            q.rect(x, r_ / 4 + 0.05, x + 0.205, r_ / 4 + 0.21, '#bcb8af')
            q.rect(x + 0.006, r_ / 4 + 0.062, x + 0.205, r_ / 4 + 0.21, '#f8f5ee')
            if r_ == 0:
                q.glass(x + 0.012, 0.075, x + 0.193, 0.195, k)
    q = c['slats']
    for k in range(20):
        q.fade(0, k / 20, 1, k / 20 + 0.045, ('#a8784e', '#9d6f47', '#b08258')[k % 3], '#8a5f3b')
        q.rect(0, k / 20 + 0.043, 1, k / 20 + 0.05, '#3d2a1b')

    def front(q, frame_colour, panes, seed):
        q.rect(0, 0, 1, 1, frame_colour)
        for i in range(panes):
            q.glass(0.012 + i / panes, 0.03, (i + 1) / panes - 0.012, 0.86, seed + i)
        q.fade(0, 0.88, 1, 1, '#8d8a84', '#5d5a55')
    q = c['laundry']
    front(q, '#e6e9ea', 4, 1)
    for i in range(12):
        x = 0.03 + i * 0.08
        if 5 <= i <= 6:
            continue
        q.rect(x, 0.52, x + 0.07, 0.84, '#dfe4e6')
        q.disc(x + 0.035, 0.70, 0.075, '#7d8b94')
        q.disc(x + 0.035, 0.70, 0.052, ('#36424a', '#5f7d94', '#8d5a5a')[i % 3])
        q.rect(x + 0.006, 0.54, x + 0.064, 0.58, '#5b93b5')
    q.rect(0.0, 0.14, 1, 0.17, '#f4f7da')
    q.text(0.25, 0.36, 'WASH  $2', 0.12, '#ffe36b')
    q.text(0.76, 0.36, 'DRY  $1', 0.12, '#ffe36b')
    q = c['barber']
    front(q, '#1f2326', 3, 9)
    for x in (0.12, 0.28, 0.46, 0.78):
        q.rect(x - 0.03, 0.55, x + 0.03, 0.72, '#8c2f2a')
        q.rect(x - 0.035, 0.7, x + 0.045, 0.76, '#a33a32')
        q.rect(x - 0.006, 0.76, x + 0.006, 0.86, '#c9c9c9')
        q.rect(x - 0.04, 0.22, x + 0.04, 0.47, '#b9cdd6')
    q.text(0.5, 0.13, "CUTS - FADES - SHAVES", 0.1, '#f1d9a0', SERIF)
    q = c['store']
    front(q, '#c8453a', 2, 14)
    for row in range(3):
        for i in range(16):
            q.rect(0.03 + i * 0.06, 0.36 + row * 0.165, 0.075 + i * 0.06, 0.49 + row * 0.165,
                   ('#d9a441', '#c85a3c', '#4d8f6a', '#e7e0c8', '#3d77a8', '#b9467c')[(i * 5 + row * 3) % 6])
        q.rect(0.02, 0.49 + row * 0.165, 0.98, 0.51 + row * 0.165, '#e8e4da')
    q.rect(0.06, 0.08, 0.42, 0.28, '#f7e04a')
    q.text(0.24, 0.18, 'COLD DRINKS', 0.09, '#b8261c', width=0.34)
    q.rect(0.6, 0.08, 0.94, 0.28, '#ffffff')
    q.text(0.77, 0.18, 'FRESH FRUIT', 0.09, '#2e7d43', width=0.32)
    q = c['stained']
    q.rect(0, 0, 1, 1, '#3b332c')
    colours = ['#3f6fae', '#c4473c', '#e2ad42', '#4b9468', '#7d5aa0', '#d98a4a']
    r = random.Random(4)
    for i in range(5):
        for k in range(12):
            x, y = 0.08 + i * 0.17, 0.03 + k * 0.079
            q.poly([(x, y), (x + 0.15, y + 0.01), (x + 0.15, y + 0.07), (x, y + 0.068)], r.choice(colours))
    q.disc(0.5, 0.28, 0.13, '#3b332c')
    q.disc(0.5, 0.28, 0.115, '#f0cf6a')
    q.rect(0.45, 0.2, 0.55, 0.38, '#b8453a')
    q.rect(0.3, 0.25, 0.7, 0.29, '#b8453a')
    # pool water: bright net of light on turquoise, tiles without a seam
    n = 256 * S
    web = np.abs(cloud(n, 5, 3, 31, 0.5) - 0.5)
    light = np.clip(1 - web / 0.05, 0, 1)[..., None]
    base = np.array([0.22, 0.66, 0.74]) * (0.9 + 0.2 * cloud(n, 3, 3, 33))[..., None]
    c['pool'].img = Image.fromarray((np.clip(base + light * 0.22, 0, 1) * 255).astype(np.uint8))
    q = c['patio_door']
    q.rect(0, 0, 1, 1, '#e4e4e2')
    q.glass(0.03, 0.03, 0.485, 0.96, 31)
    q.glass(0.515, 0.03, 0.97, 0.96, 36)
    q.poly([(0.515, 0.03), (0.68, 0.03), (0.6, 0.96), (0.515, 0.96)], '#d8d0c0')
    q.rect(0.45, 0.45, 0.465, 0.58, dark)
    q = c['vent']
    q.rect(0, 0, 1, 1, '#d6d2c8')
    for k in range(7):
        q.rect(0.1, 0.1 + k * 0.12, 0.9, 0.16 + k * 0.12, '#6b6861')
    q = c['grille']
    q.rect(0, 0, 1, 1, '#c9c9c4')
    q.disc(0.5, 0.5, 0.42, '#4a4d4e')
    for k in range(5):
        q.d.ellipse([*q.p(0.5 - 0.06 * k - 0.03, 0.5 - 0.08 * k - 0.04), *q.p(0.5 + 0.06 * k + 0.03, 0.5 + 0.08 * k + 0.04)],
                    outline='#b4b6b3', width=3)
    q = c['shutter']
    for k in range(16):
        q.fade(0, k / 16, 1, k / 16 + 0.062, '#c9cbca', '#8b8e8e')
    q = c['kitchen']
    q.fade(0, 0, 1, 1, '#f3d9a2', '#a9865a')
    q.rect(0, 0.0, 1, 0.16, '#c9362c')
    for i in range(4):
        q.rect(0.03 + i * 0.245, 0.03, 0.235 + i * 0.245, 0.13, '#fff4cf')
        q.text(0.133 + i * 0.245, 0.08, ('BURGER 5', 'FRIES 2', 'SHAKE 3', 'DOG 4')[i], 0.07, '#8c2018', width=0.19)
    q.rect(0, 0.62, 1, 0.72, '#c6c9c8')
    q.rect(0.06, 0.4, 0.3, 0.62, '#8d9294')
    q.rect(0.66, 0.36, 0.9, 0.62, '#9ba0a1')
    q.disc(0.48, 0.36, 0.08, '#8a5a3c')
    q.rect(0.42, 0.42, 0.54, 0.62, '#f4f4f0')
    q.rect(0.43, 0.27, 0.53, 0.31, '#c9362c')
    q.rect(0, 0.72, 1, 1, '#c9362c')
    q.rect(0, 0.82, 1, 0.86, '#fff4cf')
    q = c['court']                                              # the painted crest in the middle of the ball court
    q.rect(0, 0, 1, 1, '#2d6f8f')
    q.disc(0.5, 0.5, 0.46, '#f2ead6')
    q.disc(0.5, 0.5, 0.42, '#e07b3c')
    q.disc(0.5, 0.44, 0.2, '#f6c453')
    for k in range(3):
        y = 0.60 + k * 0.08
        q.line([(0.5 + (t - 10) * 0.032, y + 0.02 * math.sin(t * 0.9 + k)) for t in range(21)], '#f2ead6', 0.022)
    q.text(0.5, 0.42, 'SS', 0.26, '#2d3b52', FAT)
    return compose(atlas, c, Image.new('RGB', (1024 * S, 1024 * S), '#cfcac0'))


OPEN = Atlas('ho_openings', OPEN_CELLS, paint_openings)

SIGN_CELLS = {
    'mural_sunset': (0, 0, 512, 256), 'mural_bloom': (512, 0, 1024, 256), 'graffiti': (0, 256, 640, 416),
    'menu': (640, 256, 768, 416), 'poster': (768, 256, 864, 416), 'pole': (864, 256, 896, 416),
    'notice': (896, 256, 1024, 416),
    'market': (0, 416, 512, 512), 'laundry': (512, 416, 1024, 512), 'barber': (0, 512, 512, 608),
    'burger': (512, 512, 1024, 672), 'church': (0, 608, 512, 672), 'palmetto': (0, 672, 512, 752),
    'cypress': (512, 672, 1024, 752), 'observatory': (0, 752, 640, 816), 'vista': (640, 752, 1024, 816),
    'plate': (0, 816, 256, 1024), 'burger_round': (256, 816, 464, 1024), 'dinghy': (464, 816, 720, 1024),
    'tattoo': (720, 816, 1024, 912), 'pawn': (720, 912, 1024, 1024),
}


def paint_signs(atlas):
    c = {k: Painter(v) for k, v in atlas.cells.items()}

    def palm(q, x, y, h, colour):
        q.line([(x, y), (x + 0.008, y - h * 0.5), (x + 0.02, y - h)], colour, 0.022)
        for a in range(0, 360, 40):
            t = math.radians(a + 10)
            dx, dy = math.cos(t) * 0.07, math.sin(t) * 0.09
            q.line([(x + 0.02, y - h), (x + 0.02 + dx * 0.6, y - h + dy * 0.6 - 0.03), (x + 0.02 + dx, y - h + dy + 0.03)],
                   colour, 0.022)
    q = c['mural_sunset']
    q.fade(0, 0, 1, 0.72, '#4a2a6a', '#ff9a4e')
    q.disc(0.5, 0.62, 0.34, '#ffd45e')
    for k in range(5):
        q.rect(0.3, 0.52 + k * 0.045, 0.7, 0.53 + k * 0.045 + k * 0.004, '#f9874d')
    q.poly([(0, 0.72), (0.12, 0.5), (0.22, 0.6), (0.34, 0.44), (0.48, 0.66), (0.62, 0.5), (0.78, 0.63), (0.9, 0.48), (1, 0.6),
            (1, 0.75), (0, 0.75)], '#5b2f6e')
    for i, h in enumerate((0.12, 0.2, 0.28, 0.17, 0.24, 0.1)):
        q.rect(0.40 + i * 0.035, 0.73 - h, 0.43 + i * 0.035, 0.73, '#2e1b45')
    q.fade(0, 0.72, 1, 1, '#1d6f86', '#123c5a')
    for k in range(7):
        q.line([(t / 30, 0.76 + k * 0.035 + 0.012 * math.sin(t * 0.8 + k * 1.7)) for t in range(31)],
               ('#ffb765', '#4fb0b8')[k % 2], 0.010)
    for x, h in ((0.07, 0.62), (0.15, 0.48), (0.86, 0.66), (0.94, 0.5)):
        palm(q, x, 0.99, h, '#1c1230')
    q.text(0.5, 0.25, 'SOUTHSIDE', 0.34, '#fff3d6', FAT, '#c4303f', 0.022, 0.62)
    q.text(0.5, 0.88, 'home of the tide', 0.15, '#fff3d6', SCRIPT, '#123c5a', 0.008)
    q = c['mural_bloom']
    q.rect(0, 0, 1, 1, '#1f5f6b')
    r = random.Random(8)
    for k in range(9):
        q.disc(0.82, 0.95, 0.95 - k * 0.1, ('#f2b84b', '#e8663f', '#2b8a86', '#f4e6c8')[k % 4])
    for k in range(34):
        x, y = r.uniform(0, 0.6), r.uniform(0.35, 1.05)
        a = r.uniform(0, 6.3)
        q.poly([(x, y), (x + 0.04 * math.cos(a), y + 0.09 * math.sin(a)), (x + 0.085 * math.cos(a + 0.3), y + 0.17 * math.sin(a + 0.3)),
                (x + 0.04 * math.cos(a + 0.7), y + 0.09 * math.sin(a + 0.7))], r.choice(['#3f9a5e', '#6bb868', '#2f7a58']))
    for x, y, s, colour in ((0.1, 0.62, 0.17, '#e84a6a'), (0.29, 0.78, 0.2, '#f4a13c'), (0.47, 0.6, 0.15, '#e25fa8'),
                            (0.61, 0.85, 0.15, '#f0e3c0'), (0.2, 0.42, 0.1, '#f7d34f')):
        for k in range(8):
            t = k * math.tau / 8
            q.disc(x + math.cos(t) * s * 0.26, y + math.sin(t) * s * 0.55, s * 0.36, colour)
        q.disc(x, y, s * 0.32, '#5a2b3c')
    q.text(0.42, 0.18, 'WE GROW HERE', 0.24, '#fff6dd', FAT, '#123c44', 0.02, 0.7)
    q = c['graffiti']
    q.fade(0, 0, 1, 1, '#b9b2a4', '#948d80')
    r = random.Random(12)
    for k in range(26):
        q.disc(r.random(), r.random(), r.uniform(0.05, 0.2), r.choice(['#8fb8c4', '#d9a0a8', '#c9c07a', '#a7a0c0', '#9fb39a']))
    for x, y, w, words, fill, edge in ((0.17, 0.5, 0.32, 'TIDE', '#4fd0e0', '#1b2350'), (0.5, 0.52, 0.32, 'KRUZR', '#ffb02e', '#7a1230'),
                                       (0.84, 0.48, 0.3, 'S.S.K', '#8fe05a', '#1d3a2a')):
        q.text(x + 0.008, y + 0.06, words, 0.62, '#1a1a1e', FAT, '#1a1a1e', 0.05, w)
        q.text(x, y, words, 0.62, edge, FAT, '#f8f4ea', 0.055, w)
        q.text(x, y, words, 0.62, fill, FAT, edge, 0.03, w)
    for x, y, words, colour in ((0.33, 0.13, 'zeph', '#b01f2e'), (0.67, 0.88, 'nite owls', '#1f1f28'), (0.05, 0.9, 'MIRA', '#23407a')):
        q.text(x, y, words, 0.17, colour, SCRIPT)
    q = c['menu']
    q.rect(0, 0, 1, 1, '#b3261e')
    q.rect(0.06, 0.05, 0.94, 0.95, '#fff6dc')
    q.text(0.5, 0.14, "TONI'S", 0.12, '#b3261e', SCRIPT)
    for k, t in enumerate(('Big Swell 6', 'Double 8', 'Chili Dog 4', 'Fries 2', 'Shakes 3', 'Cola 1')):
        q.text(0.5, 0.29 + k * 0.11, t, 0.075, '#3a2a20', BOLD)
    q = c['poster']
    q.fade(0, 0, 1, 1, '#f3c14b', '#d9513c')
    q.text(0.5, 0.2, 'STREET', 0.13, '#2a1c3a', FAT)
    q.text(0.5, 0.36, 'MEET', 0.17, '#fff6dc', FAT)
    q.disc(0.5, 0.62, 0.13, '#2a1c3a')
    q.disc(0.5, 0.62, 0.07, '#f3c14b')
    q.text(0.5, 0.88, 'FRI 10 PM', 0.09, '#2a1c3a', BOLD)
    q = c['pole']
    q.rect(0, 0, 1, 1, '#f6f3ec')
    for k in range(-2, 8):
        for off, colour in ((0, '#c4302b'), (0.09, '#2a4f9a')):
            y = k * 0.18 + off
            q.poly([(0, y), (1, y + 0.13), (1, y + 0.175), (0, y + 0.045)], colour)
    q = c['notice']
    q.rect(0, 0, 1, 1, '#f3f0e6')
    q.rect(0.04, 0.03, 0.96, 0.97, '#2f6b4a')
    q.text(0.5, 0.2, 'NO', 0.2, '#ffffff', BOLD)
    q.text(0.5, 0.4, 'DUMPING', 0.13, '#ffffff', BOLD)
    q.text(0.5, 0.66, 'City of Port Meridian', 0.07, '#d8e6da', BOLD)
    q.text(0.5, 0.8, 'fines from $500', 0.07, '#d8e6da', BOLD)

    def sign(name, words, back, colour, font=BOLD, height=0.62, border=None, sub=None):
        q = c[name]
        q.rect(0, 0, 1, 1, border or back)
        if border:
            b = 0.06
            q.rect(b * q.h / q.w, b, 1 - b * q.h / q.w, 1 - b, back)
        q.text(0.5, 0.40 if sub else 0.5, words, height, colour, font)
        if sub:
            q.text(0.5, 0.80, sub, 0.22, colour, BOLD)
    sign('market', 'SOLANA MARKET', '#f2c230', '#b3261e', FAT, 0.5, '#b3261e', 'GROCERIES - ICE - PHONE CARDS')
    sign('laundry', 'Spin Cycle', '#2f7fa6', '#ffffff', SCRIPT, 0.6, '#e9f3f6', 'COIN LAUNDRY - OPEN 24 HOURS')
    sign('barber', 'THE SHARP HOUSE', '#1f2326', '#e9c777', SERIF, 0.5, '#e9c777', 'BARBERS SINCE 1974')
    sign('burger', "Toni's", '#c9281f', '#fff4d0', SCRIPT, 0.72, '#ffc93c', 'BURGERS - SHAKES - DRIVE-IN')
    sign('church', 'GRACE ON WILLOW', '#f6f1e4', '#4a3a2c', SERIF, 0.66)
    sign('palmetto', 'Palmetto Court', '#1f7f7a', '#fbe9c4', SCRIPT, 0.8)
    sign('cypress', 'CYPRESS ARMS', '#d9663f', '#fff3dc', BOLD, 0.66)
    sign('observatory', 'MERIDIAN  OBSERVATORY', '#efe9da', '#7a5a2c', SERIF, 0.68)
    sign('vista', 'VISTA HEIGHTS', '#dcd2bc', '#3f5a3a', SERIF, 0.68)
    sign('tattoo', 'BLACK TIDE INK', '#191a1f', '#e65a4a', SERIF, 0.55, '#e65a4a')
    sign('pawn', 'LUCKY 9 PAWN', '#f2efe2', '#1f7a3f', FAT, 0.5, '#1f7a3f', 'GOLD - GUITARS - TOOLS')
    q = c['plate']                                              # the plaque at the viewpoints
    q.fade(0, 0, 1, 1, '#8fb7cf', '#dfe6dc')
    q.poly([(0, 0.6), (0.15, 0.5), (0.3, 0.58), (0.5, 0.42), (0.7, 0.55), (1, 0.45), (1, 0.8), (0, 0.8)], '#6f8a76')
    for i in range(16):
        h = 0.08 + 0.2 * abs(math.sin(i * 2.3))
        q.rect(0.2 + i * 0.038, 0.74 - h, 0.232 + i * 0.038, 0.76, '#4b5663')
    q.rect(0, 0.76, 1, 1, '#4c6f86')
    q.text(0.5, 0.13, 'PORT MERIDIAN', 0.13, '#23313d', SERIF)
    q.text(0.5, 0.88, 'marina - downtown - pier', 0.08, '#eef3f2', BOLD)
    q = c['burger_round']
    q.rect(0, 0, 1, 1, '#c9281f')
    q.disc(0.5, 0.5, 0.47, '#ffc93c')
    q.disc(0.5, 0.5, 0.42, '#c9281f')
    q.d.pieslice([*q.p(0.2, 0.22), *q.p(0.8, 0.7)], 180, 360, fill='#e79a45')
    q.rect(0.18, 0.47, 0.82, 0.52, '#6fb04a')
    q.rect(0.2, 0.52, 0.8, 0.6, '#5f3420')
    q.rect(0.18, 0.60, 0.82, 0.63, '#ffd75a')
    q.rect(0.22, 0.63, 0.78, 0.72, '#e79a45')
    q = c['dinghy']
    q.fade(0, 0, 1, 1, '#4fa8c4', '#f2d7a0')
    q.text(0.5, 0.3, 'PIER NIGHTS', 0.16, '#ffffff', FAT)
    q.disc(0.5, 0.64, 0.2, '#f7f2e4')
    q.disc(0.5, 0.64, 0.17, '#e8663f')
    for k in range(4):
        t = k * math.pi / 4
        q.line([(0.5 - 0.17 * math.cos(t) * q.h / q.w, 0.64 - 0.17 * math.sin(t)), (0.5 + 0.17 * math.cos(t) * q.h / q.w, 0.64 + 0.17 * math.sin(t))],
               '#f7f2e4', 0.014)
    q.text(0.5, 0.93, 'every weekend', 0.09, '#5a3a2a', BOLD)
    return compose(atlas, c, Image.new('RGB', (1024 * S, 1024 * S), '#cfcac0'))


SIGN = Atlas('ho_signs', SIGN_CELLS, paint_signs)

CUT_CELLS = {
    'leaves': (0, 0, 384, 384), 'frond': (384, 0, 1024, 192), 'agave': (384, 192, 640, 448), 'bloom': (640, 192, 1024, 448),
    'flowers': (0, 448, 192, 640), 'washing': (192, 448, 640, 640), 'net': (640, 448, 768, 640), 'bars': (768, 448, 1024, 640),
}
CHAIN, IRON = (0.0, 0.25), (0.25, 0.375)                        # v bands that repeat every 4 m


def paint_cutouts(atlas):
    img = Image.new('RGBA', (1024 * S, 1024 * S), (120, 124, 116, 0))
    c = {k: Painter(v, 'RGBA', (236, 233, 224, 0)) for k, v in atlas.cells.items()}
    d = ImageDraw.Draw(img)
    r = random.Random(2)

    def leaves(q, n, rx, ry, tones, size):
        q.img.paste((*rgb8(tones[0]), 0), (0, 0, q.w, q.h))
        for i in range(n):
            a, k = r.uniform(0, math.tau), math.sqrt(r.random())
            x, y = 0.5 + rx * k * math.cos(a), 0.5 + ry * k * math.sin(a)
            t, s = r.uniform(0, math.tau), size * r.uniform(0.7, 1.3)
            ax, ay = math.cos(t) * s, math.sin(t) * s * q.w / q.h
            shade = 0.62 + 0.45 * i / n
            colour = tuple(int(min(255, v * shade)) for v in rgb8(r.choice(tones)))
            q.poly([(x - ax, y - ay), (x - ay * 0.4, y + ax * 0.4), (x + ax, y + ay), (x + ay * 0.4, y - ax * 0.4)], (*colour, 255))
    leaves(c['leaves'], 900, 0.43, 0.43, ['#a3b46a', '#8fa35c', '#b5c47c'], 0.04)
    leaves(c['bloom'], 620, 0.44, 0.42, ['#d9488a', '#e05fa0', '#c23a78', '#8fa35c'], 0.032)
    leaves(c['flowers'], 160, 0.42, 0.36, ['#8fa35c', '#7c9150', '#f0c84a', '#e8664a', '#f4efe0'], 0.07)
    q = c['frond']
    q.img.paste((130, 146, 84, 0), (0, 0, q.w, q.h))
    for i in range(70):                                         # a palm leaf, its stem at the left edge
        t = i / 69
        x, y = t * 0.9, 0.5 - 0.22 * math.sin(t * math.pi) * 0.5
        length = 0.42 * math.sin(min(1, 0.18 + t * 1.1) * math.pi * 0.85)
        for side in (-1, 1):
            shade = 0.75 + 0.35 * r.random()
            colour = tuple(int(v * shade) for v in (150, 168, 92))
            q.poly([(x, y - 0.02), (x + 0.014, y + 0.02), (x + 0.09, y + side * length)], (*colour, 255))
    q.line([(0, 0.5), (0.45, 0.39), (0.9, 0.5)], (170, 168, 100, 255), 0.03)
    q = c['agave']
    q.img.paste((128, 150, 122, 0), (0, 0, q.w, q.h))
    for i in range(26):
        a = math.pi * (0.04 + 0.92 * r.random())
        s = r.uniform(0.6, 0.95)
        x, y = 0.5 + 0.5 * s * math.cos(a), 1 - s * math.sin(a) * 0.95
        shade = 0.7 + 0.4 * i / 26
        q.poly([(0.5 - 0.035 * math.sin(a), 1), (0.5 + (x - 0.5) * 0.5 - 0.035 * math.sin(a), 1 + (y - 1) * 0.5), (x, y),
                (0.5 + (x - 0.5) * 0.5 + 0.035 * math.sin(a), 1 + (y - 1) * 0.5), (0.5 + 0.035 * math.sin(a), 1)],
               (int(140 * shade), int(168 * shade), int(136 * shade), 255))
    q = c['washing']                                            # shirts, trousers and towels under the line
    q.img.paste((230, 226, 214, 0), (0, 0, q.w, q.h))

    def shirt(x, colour):
        q.poly([(x, 0.04), (x + 0.13, 0.04), (x + 0.175, 0.2), (x + 0.14, 0.26), (x + 0.13, 0.2), (x + 0.13, 0.62), (x, 0.62), (x, 0.2),
                (x - 0.01, 0.26), (x - 0.045, 0.2)], colour)
    shirt(0.06, '#f2efe6')
    shirt(0.27, '#d2553f')
    q.poly([(0.47, 0.03), (0.57, 0.03), (0.58, 0.85), (0.53, 0.85), (0.52, 0.3), (0.51, 0.85), (0.46, 0.85)], '#4a6a94')
    q.rect(0.62, 0.03, 0.74, 0.72, '#e9b84a')
    q.rect(0.62, 0.55, 0.74, 0.6, '#ffffff')
    shirt(0.80, '#5d9a8a')
    q = c['net']
    for k in range(7):
        x = 0.04 + k * 0.153
        q.line([(x, 0.0), (0.5 + (x - 0.35) * 0.62, 1.0)], '#f2f0ea', 0.035)
        q.line([(x, 0.0), (0.5 + (x - 0.65) * 0.62, 1.0)], '#f2f0ea', 0.035)
    q = c['bars']                                               # window grille
    for k in range(8):
        q.line([(0.04 + k * 0.131, 0), (0.04 + k * 0.131, 1)], '#ebe8e0', 0.035)
    for y in (0.06, 0.5, 0.94):
        q.line([(0, y), (1, y)], '#ebe8e0', 0.045)
    # chain-link, bottom 256 px, and iron railing above it; both run on sideways
    y0, y1, p = 768 * S, 1024 * S, 16 * S
    for k in range(-20, 90):
        for s in (1, -1):
            a = (k * p, y0) if s > 0 else (k * p, y1)
            d.line([a, (a[0] + (y1 - y0), y1 if s > 0 else y0)], fill=(176, 180, 178, 255), width=5)
    y0, y1 = 640 * S, 768 * S
    for k in range(33):
        d.rectangle([k * 32 * S - 5, y0, k * 32 * S + 5, y1], fill=(255, 255, 255, 255))
    d.rectangle([0, y0 + 4 * S, 1024 * S, y0 + 13 * S], fill=(255, 255, 255, 255))
    d.rectangle([0, y1 - 14 * S, 1024 * S, y1 - 6 * S], fill=(255, 255, 255, 255))
    return compose(atlas, c, img)


CUT = Atlas('ho_cutouts', CUT_CELLS, paint_cutouts, 'MASK')
STUCCO = material('ho_stucco', 4, stucco)
BOARDS = material('ho_boards', (2.4, 1.44), boards)
SHINGLE = material('ho_shingle', 2.4, shingle)
TILE = material('ho_tile', 2.2, barrel_tile)
PAVING = material('ho_paving', 4, paving)
LEAF = material('ho_leaf', 1.8, leaf)

# --- Sites and building blocks ---------------------------------------------------------

WHITE, CONCRETE, STEEL, DARK = '#f4f0e6', '#b9b2a6', '#a9adad', '#34373a'
LAWN, DRY_LAWN, HEDGE = '#ccd6ac', '#e2cc94', '#6f9150'
GRASS = 'gr_lawn'


def soften(mesh):
    """The engine's grading makes flat paint shout: calm the vertex colours."""
    for chunks in mesh.parts.values():
        for i, (p, uv, c) in enumerate(chunks):
            grey = c[:, :3] @ (0.3, 0.55, 0.15)
            chunks[i] = (p, uv, np.column_stack([(grey[:, None] + (c[:, :3] - grey[:, None]) * 0.72) ** 0.92, c[:, 3]]))
    return mesh


def reach(mesh, role, of):
    """Give the parts with role `of` another reach (HORIZON, LANDMARK)."""
    for (r, mat) in [k for k in mesh.parts if k[0] == of]:
        mesh.parts.setdefault((role, mat), []).extend(mesh.parts.pop((r, mat)))


class Site:
    """A lot's own frame: x along the street, y into the lot, z from its
    reference height (the ground at the origin)."""
    far = Mesh()                                                # every stand-in, in world metres

    def __init__(self, x, y, turn):
        self.x, self.y, self.turn = float(x), float(y), float(turn)
        self.r = rot2(turn)
        self.z = P.height(self.x, self.y) + 0.15
        self.grid = None
        self.pads = []                                          # paved local rectangles nothing may grow on

    def out(self, u, v):
        """Local -> world x, y."""
        return (self.x + self.r[0, 0] * u + self.r[0, 1] * v, self.y + self.r[1, 0] * u + self.r[1, 1] * v)

    def h(self, u, v):
        """The ground at local points: from a 1 m grid round the lot, which is
        far quicker than asking the plan ten thousand times."""
        u, v = np.broadcast_arrays(np.asarray(u, float), np.asarray(v, float))
        if not u.size or u.min() < -34 or u.max() >= 34 or v.min() < -16 or v.max() >= 64:
            return np.asarray(P.height(*self.out(u, v))) + 0.15 - self.z
        if self.grid is None:
            gu, gv = np.meshgrid(np.arange(-34, 35.0), np.arange(-16, 65.0))
            self.grid = P.height(*self.out(gu, gv)) + 0.15 - self.z
        i, j = np.floor(v).astype(int), np.floor(u).astype(int)
        b, a, i, j, g = v - i, u - j, i + 16, j + 34, self.grid
        return (g[i, j] * (1 - a) + g[i, j + 1] * a) * (1 - b) + (g[i + 1, j] * (1 - a) + g[i + 1, j + 1] * a) * b

    def span(self, x0, x1, y0, y1):
        """Lowest and highest ground in a local rectangle."""
        gx, gy = np.meshgrid(np.linspace(x0, x1, max(2, int((x1 - x0) / 2.5) + 1)),
                             np.linspace(y0, y1, max(2, int((y1 - y0) / 2.5) + 1)))
        z = self.h(gx, gy)
        return float(z.min()), float(z.max())

    def area(self, x0, x1, y0, y1):
        return Polygon([self.out(*c) for c in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))])

    def kerb(self, u, back=14.0):
        """How far before y = 0 the carriageway starts at u."""
        for v in np.arange(0, back, 0.25):
            if P.carriageways().contains(Point(self.out(u, -v))):
                return float(v)
        return 0.0

    def place(self, world, name, mesh, group, light=None):
        soften(mesh)
        world.place(world.model(name, mesh), (self.x, self.y, self.z), self.turn, group=group, light=light)
        for q in self.pads:
            world.footprints.append((self.area(*q), '#cfc6b4'))

    def prop(self, world, name, u, v, z=None, turn=0.0, scale=1.0):
        x, y = self.out(u, v)
        world.prop(name, x, y, self.z + (self.h(u, v) if z is None else z), self.turn + turn, scale)

    def mark(self, world, key, u, v, z, facing=-90.0):
        """A roleplay point; facing is the local angle, -90 = to the street."""
        x, y = self.out(u, v)
        world.markers[key] = (round(x, 2), round(y, 2), round(self.z + z, 2), round((90 - self.turn - facing) % 360, 1))

    def register(self, world, colour, *rects, wall=None, roof='#b5aea2', z=(0.0, 3.0, 4.6)):
        """Buildings on the map. With a wall colour they also get a stand-in for
        far away: walls from z[0] to z[1] and a roof up to z[2]."""
        for x0, x1, y0, y1 in rects:
            world.footprints.append((self.area(x0, x1, y0, y1), colour))
            if wall:
                g = Mesh()
                g.box('plain', ((x0 + x1) / 2, (y0 + y1) / 2, z[0]), (x1 - x0, y1 - y0, z[1] - z[0]), colour=wall, faces='nsew', role=STAND_IN)
                a, b, c, d = (x0, y0, z[1]), (x1, y0, z[1]), (x1, y1, z[1]), (x0, y1, z[1])
                if z[2] - z[1] < 0.3:
                    g.quad('plain', a, b, c, d, colour=roof, role=STAND_IN)
                else:
                    top = ((x0 + x1) / 2, (y0 + y1) / 2, z[2])
                    for p, q in ((a, b), (b, c), (c, d), (d, a)):
                        g.tris('plain', [p, q, top], np.zeros((3, 2)), roof, STAND_IN)
                Site.far.add(soften(g), (self.x, self.y, self.z), self.turn)


def facade(m, mat, a, b, z0, z1, holes=(), colour=WHITE, trim=WHITE, deep=0.14, base=0.84, seed=0,
           flat=None):
    """A wall from a to b (a on your left) with recessed openings. holes:
    (middle along the wall, sill above z0, width, height, atlas cell[, tint]);
    'glass' makes a window wall with mullions. flat: openings with a sill
    this high or higher are only painted on, for walls seen over a back fence."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = float(np.linalg.norm(b - a))
    d = (b - a) / length
    n = np.array([d[1], -d[0]])
    sx, sy = MATERIALS[mat].size
    height = z1 - z0

    def at(u, v, out=0.0):
        q = a + d * u + n * out
        return q[0], q[1], z0 + v

    def grade(v):
        return base + (1 - base) * min(1.0, v / height)

    def piece(u0, u1, v0, v1):
        if u1 - u0 > 1e-3 and v1 - v0 > 1e-3:
            m.quad(mat, at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1), (u0 / sx, v0 / sy, u1 / sx, v1 / sy), colour,
                   grade=(grade(v0), grade(v1)))
    if flat is not None:
        for u, v, w, h, kind, *tint in (q for q in holes if q[1] >= flat):
            for grow, out, picture in ((0.1, 0.03, None), (0.0, 0.055, OPEN.uv(kind))):
                corners = (at(e, k, out) for e, k in ((u - w / 2 - grow, v - grow), (u + w / 2 + grow, v - grow), (u + w / 2 + grow, v + h + grow), (u - w / 2 - grow, v + h + grow)))
                m.quad(OPEN.name if picture else 'plain', *corners, picture, (tint or ['#ffffff'])[0] if picture else trim, NOCOL)
        holes = [q for q in holes if q[1] < flat]
    rects = [(max(0.0, q[0] - q[2] / 2), min(length, q[0] + q[2] / 2), q[1], q[1] + q[3], q) for q in holes]
    cuts = sorted({0.0, length, *(round(q[0], 3) for q in rects), *(round(q[1], 3) for q in rects)})
    start = 0.0
    for u0, u1 in zip(cuts, cuts[1:]):
        inside = sorted((q for q in rects if q[0] <= (u0 + u1) / 2 <= q[1]), key=lambda q: q[2])
        if not inside:
            continue
        piece(start, u0, 0, height)
        v = 0.0
        for q in inside:
            piece(u0, u1, v, q[2])
            v = q[3]
        piece(u0, u1, v, height)
        start = u1
    piece(start, length, 0, height)
    reveal = rgb(colour) * 0.62
    for u0, u1, v0, v1, q in rects:
        kind, tint = q[4], q[5] if len(q) > 5 else '#ffffff'
        glass = kind == 'glass'
        i = -deep
        m.quad(mat, at(u0, v0), at(u0, v0, i), at(u0, v1, i), at(u0, v1), colour=reveal, role=NOCOL)
        m.quad(mat, at(u1, v0, i), at(u1, v0), at(u1, v1), at(u1, v1, i), colour=reveal, role=NOCOL)
        m.quad(mat, at(u0, v1, i), at(u1, v1, i), at(u1, v1), at(u0, v1), colour=reveal * 0.8, role=NOCOL)
        m.quad(mat, at(u0, v0), at(u1, v0), at(u1, v0, i), at(u0, v0, i), colour=rgb(colour) * 0.85, role=NOCOL)
        if glass:
            count = max(1, round((u1 - u0) / 2.2))
            w = (u1 - u0) / count
            r = random.Random(seed * 77 + int(u0 * 10) + int(z0 * 7))
            for k in range(count):
                cell = OPEN.uv('glass_b' if r.random() < 0.22 else 'glass_a', (0, 0, 1, 1))
                if r.random() < 0.5:
                    cell = (cell[2], cell[1], cell[0], cell[3])
                p0, p1 = u0 + k * w, u0 + (k + 1) * w
                m.quad(OPEN.name, at(p0, v0, i), at(p1, v0, i), at(p1, v1, i), at(p0, v1, i), cell, tint)
                if k:
                    m.quad('plain', at(p0 - 0.04, v0, i + 0.05), at(p0 + 0.04, v0, i + 0.05), at(p0 + 0.04, v1, i + 0.05),
                           at(p0 - 0.04, v1, i + 0.05), colour=trim, role=NOCOL)
            continue
        m.quad(OPEN.name, at(u0, v0, i), at(u1, v0, i), at(u1, v1, i), at(u0, v1, i), OPEN.uv(kind), tint)
        if trim and kind not in ('laundry', 'barber', 'store', 'kitchen', 'stained', 'shutter'):
            t, o = 0.11, 0.035
            for e0, e1, f0, f1 in ((u0 - t, u0, v0, v1 + t), (u1, u1 + t, v0, v1 + t), (u0, u1, v1, v1 + t)):
                m.quad('plain', at(e0, f0, o), at(e1, f0, o), at(e1, f1, o), at(e0, f1, o), colour=trim, role=NOCOL)
            if v0 > 0.3:                                        # a sill that throws a shadow
                m.quad('plain', at(u0 - t, v0 - 0.09, 0.09), at(u1 + t, v0 - 0.09, 0.09), at(u1 + t, v0, 0.09),
                       at(u0 - t, v0, 0.09), colour=trim, role=NOCOL)
                m.quad('plain', at(u0 - t, v0, 0.09), at(u1 + t, v0, 0.09), at(u1 + t, v0, i), at(u0 - t, v0, i),
                       colour=trim, role=NOCOL)


def volume(m, x0, x1, y0, y1, z0, z1, mat=STUCCO, colour=WHITE, s=(), e=(), n=(), w=(), trim=WHITE, deep=0.14, base=0.84,
           roof=None, roof_mat=PAVING, parapet=0.0, coping=None, seed=0, sides='senw', flat={}):
    """A block of building. Openings: (x or y of the middle, sill, w, h, cell).
    roof: colour of a flat roof (None: none), with a parapet and its coping.
    flat: {side: sill height from which its openings are only painted on}."""
    top = z1 + parapet
    for f, a, b, holes in (('s', (x0, y0), (x1, y0), [(q[0] - x0, *q[1:]) for q in s]),
                           ('e', (x1, y0), (x1, y1), [(q[0] - y0, *q[1:]) for q in e]),
                           ('n', (x1, y1), (x0, y1), [(x1 - q[0], *q[1:]) for q in n]),
                           ('w', (x0, y1), (x0, y0), [(y1 - q[0], *q[1:]) for q in w])):
        if f in sides:
            facade(m, mat, a, b, z0, top, holes, colour, trim, deep, base, seed + ord(f), flat.get(f))
    if roof:
        m.quad(roof_mat, (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1), colour=roof)
    if parapet:
        t = 0.22
        for a, b in (((x0 + t, y1), (x0 + t, y0)), ((x1 - t, y0), (x1 - t, y1)), ((x1, y0 + t), (x0, y0 + t)), ((x0, y1 - t), (x1, y1 - t))):
            m.wall(mat, b, a, z1, top, colour=rgb(colour) * 0.8, role=NOCOL)
        o = 0.05
        for cx, cy, sx, sy in (((x0 + x1) / 2, y0 + t / 2, x1 - x0 + 2 * o, t + 2 * o), ((x0 + x1) / 2, y1 - t / 2, x1 - x0 + 2 * o, t + 2 * o),
                               (x0 + t / 2, (y0 + y1) / 2, t + 2 * o, y1 - y0 - 2 * t), (x1 - t / 2, (y0 + y1) / 2, t + 2 * o, y1 - y0 - 2 * t)):
            m.box('plain', (cx, cy, top), (sx, sy, 0.09), colour=coping or trim, faces='nsewt', role=NOCOL)


def slab(m, mat, corners, thick, colour=WHITE, edge=WHITE, under=None, role=SOLID, uv_turn=False):
    """A plate under four corners (counter-clockwise from above): roofs,
    canopies, awnings. uv_turn: tiles run from corner b to c."""
    a, b, c, d = (np.asarray(q, float) for q in corners)
    low = np.array([0, 0, -thick])
    m.quad(mat, a, b, c, d, colour=colour, role=role)
    m.quad('plain', d + low, c + low, b + low, a + low, colour=under if under is not None else rgb(edge) * 0.6, role=role)
    for p, q in ((a, b), (b, c), (c, d), (d, a)):
        m.quad('plain', p + low, q + low, q, p, colour=edge, role=NOCOL)


def gable(m, x0, x1, y0, y1, z, rise, over=0.45, along='x', mat=SHINGLE, colour='#8d7f74', wall=STUCCO, wall_colour=WHITE,
          trim=WHITE, vent=True):
    """A pitched roof on a rectangle, ridge along x or y, with its gable walls."""
    length, width = (x1 - x0, y1 - y0) if along == 'x' else (y1 - y0, x1 - x0)
    g = Mesh()
    a, b, t = length / 2 + over * 0.7, width / 2 + over, 0.16
    slope = rise / (width / 2)
    eave, ridge = t - over * slope, rise + t
    slab(g, mat, ((-a, -b, eave), (a, -b, eave), (a, 0, ridge), (-a, 0, ridge)), t, colour, trim)
    slab(g, mat, ((a, b, eave), (-a, b, eave), (-a, 0, ridge), (a, 0, ridge)), t, colour, trim)
    g.box('plain', (0, 0, ridge - 0.03), (2 * a, 0.24, 0.07), colour=rgb(colour) * 0.75, faces='nst', role=NOCOL)
    sx, sy = MATERIALS[wall].size
    for s in (-1, 1):
        p = [(s * length / 2, -s * width / 2, 0), (s * length / 2, s * width / 2, 0), (s * length / 2, 0, rise)]
        g.tris(wall, p, [(0, 0), (width / sx, 0), (width / 2 / sx, -rise / sy)], wall_colour)
        if vent and rise > 1.1:
            x = s * (length / 2 + 0.03)
            g.quad(OPEN.name, (x, -s * 0.3, rise * 0.38), (x, s * 0.3, rise * 0.38), (x, s * 0.3, rise * 0.38 + 0.6),
                   (x, -s * 0.3, rise * 0.38 + 0.6), OPEN.uv('vent'), role=NOCOL)
    m.add(g, ((x0 + x1) / 2, (y0 + y1) / 2, z), 0 if along == 'x' else 90)


def hip(m, x0, x1, y0, y1, z, rise, over=0.5, mat=SHINGLE, colour='#8d7f74', trim=WHITE):
    """A roof that slopes to all four sides."""
    turn = 0 if x1 - x0 >= y1 - y0 else 90
    length, width = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
    g = Mesh()
    a, b, t = length / 2 + over, width / 2 + over, 0.16
    slope = rise / (width / 2)
    e, top = t - over * slope, rise + t
    k = length / 2 - width / 2
    s, slant = MATERIALS[mat].size[0], math.hypot(b, top - e)
    for f in (1, -1):
        g.tris(mat, [(-f * a, -f * b, e), (f * a, -f * b, e), (f * k, 0, top), (-f * a, -f * b, e), (f * k, 0, top), (-f * k, 0, top)],
               np.array([(-a, 0), (a, 0), (k, -slant), (-a, 0), (k, -slant), (-k, -slant)]) / s, colour)
        g.tris(mat, [(f * a, -f * b, e), (f * a, f * b, e), (f * k, 0, top)], np.array([(-b, 0), (b, 0), (0, -slant)]) / s, colour)
    g.quad('plain', (-a, b, e - 0.1), (a, b, e - 0.1), (a, -b, e - 0.1), (-a, -b, e - 0.1), colour=rgb(trim) * 0.6, role=NOCOL)
    g.box('plain', (0, 0, e - 0.16), (2 * a, 2 * b, 0.17), colour=trim, faces='nsew', role=NOCOL)
    m.add(g, ((x0 + x1) / 2, (y0 + y1) / 2, z), turn)


def sheet(m, mat, xs, ys, height, colour='#ffffff', skirt=0.7, scale=1.0, rough=0.24, role=SOLID, seed=0):
    """Ground laid over a grid of local lines; height(x, y) arrays. The skirt
    goes down round it, so slopes under it never show. scale > 1: bigger pattern."""
    xs, ys = np.asarray(xs, float), np.asarray(ys, float)
    gx, gy = np.meshgrid(xs, ys)
    z = np.broadcast_to(np.asarray(height(gx, gy), float), gx.shape)
    p = np.dstack([gx, gy, z])
    tint = rgb(colour) * (1 - rough / 2 + rough * P.fbm(gx + seed * 17.0, gy, 7, 3, 3))[..., None]
    k = [p[:-1, :-1], p[:-1, 1:], p[1:, 1:], p[:-1, :-1], p[1:, 1:], p[1:, :-1]]
    c = [tint[:-1, :-1], tint[:-1, 1:], tint[1:, 1:], tint[:-1, :-1], tint[1:, 1:], tint[1:, :-1]]
    pts = np.stack(k, 2).reshape(-1, 3)
    m.tris(mat, pts, pts[:, :2] / MATERIALS[mat].size / scale * (1, -1), np.stack(c, 2).reshape(-1, 3), role)
    if skirt:
        edge = [*p[0], *p[1:, -1], *p[-1, :-1][::-1], *p[1:-1, 0][::-1]]
        for a, b in zip(edge, edge[1:] + edge[:1]):
            m.quad(PAVING, a - (0, 0, skirt), b - (0, 0, skirt), b, a, colour='#a59c8a', role=role)


def lines(a, b, step):
    return np.linspace(a, b, max(2, int(math.ceil((b - a) / step)) + 1))


def dirt(m, x0, x1, y0, y1, z, wide=0.8, dark=0.42):
    """Soft contact shadow on level ground round a building."""
    inner = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    outer = [(x0 - wide, y0 - wide), (x1 + wide, y0 - wide), (x1 + wide, y1 + wide), (x0 - wide, y1 + wide)]
    for i in range(4):
        k = (i + 1) % 4
        q = [(*outer[i], z), (*outer[k], z), (*inner[k], z), (*outer[i], z), (*inner[k], z), (*inner[i], z)]
        c = np.zeros((6, 4))
        c[[2, 4, 5], 3] = dark
        m.tris('plain_glass', q, np.zeros((6, 2)), c, NOCOL)


def stairs(m, x, y, z0, z1, width, turn=0.0, run=0.3, mat=PAVING, colour=WHITE, deep=0.6, ground=None):
    """Steps up along +y (turned) from the middle of the bottom edge.
    ground: height function; the steps then stand on it instead of hanging free."""
    n = max(1, math.ceil((z1 - z0) / 0.19 - 0.05))
    rise = (z1 - z0) / n
    g = Mesh()
    for k in range(n):
        low = -deep if k == 0 else max(-deep, (k - 1) * rise - 0.4)
        if ground:
            u, v = rot2(turn) @ (0, (k + 0.5) * run)
            low = min(low, float(ground(x + u, y + v)) - z0 - 0.6)
        g.box(mat, (0, (k + 0.5) * run, low), (width, run, (k + 1) * rise - low), colour=colour, faces='sewt', grade=(0.72, 1.0))
    m.add(g, (x, y, z0), turn)
    return n * run


def wall_stairs(m, x, y, z0, z1, width, to, ground, colour=WHITE, landing=1.6, iron=DARK, kind='iron', out=1):
    """Stairs along a wall that faces `out` (+1: +y) at y. They start at x, climb
    towards `to` (+1: +x) and end on a landing level with the top of the wall.
    Returns the middle of the landing, where the wall's own railing needs a gate."""
    mid = y + out * (width / 2 + 0.03)
    end = x + to * stairs(m, x, mid, z0, z1, width, -90 * to, colour=colour, ground=ground)
    far = end + to * landing
    low = min(float(ground(e, mid)) for e in (end, far)) - 0.6
    m.box(PAVING, ((end + far) / 2, mid, low), (landing, width, z1 - low), colour=colour, grade=(0.72, 1.0))
    edge = y + out * width
    rail(m, [(x, edge, z0), (end, edge, z1), (far, edge, z1), (far, y, z1)], 1.0, iron, kind)
    return (end + far) / 2


def gated(path, gates):
    """Cut the gates (x, y, z, width) out of a railing's path; gives the pieces."""
    out, piece = [], [path[0]]
    for a, b in zip(path, path[1:]):
        p, q = np.asarray(a, float), np.asarray(b, float)
        n = float(np.linalg.norm(q - p))
        cuts = []
        for x, y, z, width in gates:
            t = float((np.array((x, y, z)) - p) @ (q - p)) / n
            if 0 < t < n and np.linalg.norm(p + (q - p) * t / n - (x, y, z)) < 0.5:
                cuts.append((max(0.0, t - width / 2), min(n, t + width / 2)))
        for t0, t1 in sorted(cuts):
            piece.append(tuple(p + (q - p) * t0 / n))
            out.append(piece)
            piece = [tuple(p + (q - p) * t1 / n)]
        piece.append(b)
    out.append(piece)
    return [p for p in out if math.dist(p[0], p[-1]) > 0.15 or len(p) > 2]


def rail(m, path, high=1.0, colour=DARK, kind='iron', posts=2.0):
    """A railing or chain-link fence along points (x, y, z): 'iron', 'chain' or 'glass'."""
    run = 0.0
    for a, b in zip(path, path[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = float(np.linalg.norm(b - a))
        up = np.array([0, 0, high])
        if kind == 'glass':
            m.quad('plain_glass', a, b, b + up, a + up, colour=(0.45, 0.62, 0.66, 0.30))
        else:
            v = CHAIN if kind == 'chain' else IRON
            rows = max(1, round(high / 1.4)) if kind == 'chain' else 1
            for k in range(rows):
                m.quad(CUT.name, a + up * k / rows, b + up * k / rows, b + up * (k + 1) / rows, a + up * (k + 1) / rows,
                       (run / 4, v[0], (run + n) / 4, v[1]), colour)
        d = (b - a) / max(n, 1e-6)
        side = np.array([-d[1], d[0], 0]) * 0.03
        m.quad('plain', a + up - side, b + up - side, b + up + side, a + up + side, colour=colour, role=NOCOL)
        for s in (-1, 1):
            m.quad('plain', a + up + s * side - (0, 0, 0.05), b + up + s * side - (0, 0, 0.05), b + up + s * side, a + up + s * side,
                   colour=colour, role=NOCOL)
        for k in range(max(1, round(n / posts)) + 1):
            q = a + (b - a) * k / max(1, round(n / posts))
            m.box('plain', q - (0, 0, 0.3), (0.06, 0.06, high + 0.34), math.degrees(math.atan2(d[1], d[0])), colour, NOCOL, faces='nsew')
        run += n


def planks(m, path, high=1.7, colour='#b08a62'):
    """A board fence along points, boards upright, seen from both sides."""
    for a, b in zip(path, path[1:]):
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = float(np.linalg.norm(b - a))
        up = np.array([0, 0, high])
        sx, sy = MATERIALS[BOARDS].size
        side = np.array([-(b - a)[1], (b - a)[0], 0]) / n * 0.035
        shades = np.array([0.66, 0.66, 1.0, 0.66, 1.0, 1.0])
        for s, (p, q) in ((-1, (a, b)), (1, (b, a))):
            pts = [p + s * side, q + s * side, q + s * side + up, p + s * side, q + s * side + up, p + s * side + up]
            uv = [(0, 0), (0, n / sy), (high / sx, n / sy), (0, 0), (high / sx, n / sy), (high / sx, 0)]
            m.tris(BOARDS, pts, uv, rgb(colour) * shades[:, None])
        m.quad('plain', a - side + up, b - side + up, b + side + up, a + side + up, colour=colour, role=NOCOL)


def hedge(m, a, b, z, high=1.3, thick=0.8, seed=0, colour=HEDGE):
    """A clipped hedge from a to b; z a number or a function(x, y)."""
    r = random.Random(seed)
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = float(np.linalg.norm(b - a))
    d = (b - a) / n
    side = np.array([-d[1], d[0]]) * thick / 2
    count = max(1, round(n / 2.2))
    rows = []
    for k in range(count + 1):
        q = a + d * n * k / count
        zz = float(z(*q)) if callable(z) else z
        j, up = r.uniform(0.86, 1.12), high * r.uniform(0.94, 1.06)
        rows.append([(*(q - side), zz - 0.4), (*(q - side * 0.92 * j), zz + up), (*(q + side * 0.92 * j), zz + up), (*(q + side), zz - 0.4)])
    dark, light = 0.5, 1.05
    for p, q in zip(rows, rows[1:]):
        m.quad(LEAF, p[0], q[0], q[1], p[1], colour=colour, grade=(dark, light))
        m.quad(LEAF, p[1], q[1], q[2], p[2], colour=colour, grade=(light, 1.15))
        m.quad(LEAF, q[3], p[3], p[2], q[2], colour=colour, grade=(dark, light))
    p, q = rows[0], rows[-1]
    m.quad(LEAF, p[3], p[0], p[1], p[2], colour=colour, grade=(dark, light))
    m.quad(LEAF, q[0], q[3], q[2], q[1], colour=colour, grade=(dark, light))


def panel(m, atlas, cell, x, y, z, w, h, turn=0.0, thick=0.12, back=DARK, both=False):
    """A sign board: its face looks to local -y; z is the bottom."""
    g = Mesh()
    g.box('plain', (0, 0, 0), (w, thick, h), colour=back, faces='nsewtb', role=NOCOL)
    e = thick / 2 + 0.012
    g.quad(atlas.name, (-w / 2, -e, 0), (w / 2, -e, 0), (w / 2, -e, h), (-w / 2, -e, h), atlas.uv(cell), role=NOCOL)
    if both:
        g.quad(atlas.name, (w / 2, e, 0), (-w / 2, e, 0), (-w / 2, e, h), (w / 2, e, h), atlas.uv(cell), role=NOCOL)
    m.add(g, (x, y, z), turn)


def pool(m, x0, x1, y0, y1, z, rim=0.5, colour='#eee7da', deep=1.5):
    """Water with a coping; z is the deck round it. The basin goes `deep` down."""
    for a, b, c, d in ((x0 - rim, x1 + rim, y0 - rim, y0), (x0 - rim, x1 + rim, y1, y1 + rim), (x0 - rim, x0, y0, y1), (x1, x1 + rim, y0, y1)):
        m.box(PAVING, ((a + b) / 2, (c + d) / 2, z - deep), (b - a, d - c, deep + 0.10), colour=colour, faces='nsewt')
    m.quad('plain', (x0, y0, z - deep), (x1, y0, z - deep), (x1, y1, z - deep), (x0, y1, z - deep), colour='#4db8c4')
    nx, ny = max(1, round((x1 - x0) / 3)), max(1, round((y1 - y0) / 3))
    gx, gy = np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1)
    for i in range(nx):
        for j in range(ny):
            m.quad(OPEN.name, (gx[i], gy[j], z - 0.04), (gx[i + 1], gy[j], z - 0.04), (gx[i + 1], gy[j + 1], z - 0.04), (gx[i], gy[j + 1], z - 0.04),
                   OPEN.uv('pool', inset=3), role=WATER)


def deck(m, site, x0, x1, y0, y1, z, hole=None, mat=PAVING, colour='#ddd3c1', wall=PAVING, wall_colour='#c9bda8', edge=0.0, lip=True):
    """A level terrace held up by walls that go into the ground all round.
    hole: a pool's (x0, x1, y0, y1). edge: height of a parapet wall."""
    low = min(site.span(x0, x1, y0, y1)[0], z) - 1.0
    site.pads.append((x0, x1, y0, y1))
    shape = box(x0, y0, x1, y1)
    if hole:
        a, b, c, d = hole
        shape = shape.difference(box(a - 0.4, c - 0.4, b + 0.4, d + 0.4))
    m.poly(mat, shape, z, colour)
    c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for a, b in zip(c, c[1:] + c[:1]):
        m.wall(wall, a, b, low, z, colour=wall_colour, grade=(0.7, 1.0))
        if lip:
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            m.box('plain', (*mid, z - 0.12), (math.dist(a, b) + 0.2, 0.2, 0.13), math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])),
                  rgb(colour) * 0.93, NOCOL, faces='nsewt')
    return low


def driveway(m, site, x0, x1, y1, z1, colour='#d2cabb', mat=PAVING):
    """From the carriageway to y1 at height z1, over the pavement if there is one."""
    mid = (x0 + x1) / 2
    k = site.kerb(mid)
    site.pads.append((x0, x1, -k, 0.4))
    start = float(site.h(mid, 0.0))
    ys = np.r_[-k - 0.2, -k + 0.35, lines(min(-0.05, 0.4 - k) if k > 0.6 else 0.5, y1, 1.6)]

    def z(x, y):
        ground = site.h(x, y)
        t = np.clip(y / max(y1, 0.1), 0, 1)
        t = t * t * (3 - 2 * t) * 0.5 + t * 0.5
        ramp = np.maximum(start * (1 - t) + z1 * t, np.where(t < 0.85, ground, -99)) + 0.05
        return np.where(y < -k + 0.1, ground - 0.13, np.where(y <= 0, ground + 0.03, ramp))
    sheet(m, mat, np.linspace(x0, x1, 3), ys, z, colour, 0.6, rough=0.16)


# --- Props -------------------------------------------------------------------------------

def icosphere(level):
    t = (1 + 5 ** 0.5) / 2
    v = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                  (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float)
    f = np.array([(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
                  (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1)])
    tri = v[f]
    for _ in range(level):
        a, b, c = tri[:, 0], tri[:, 1], tri[:, 2]
        ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
        tri = np.concatenate([np.stack(q, 1) for q in ((a, ab, ca), (b, bc, ab), (c, ca, bc), (ab, bc, ca))])
    return tri / np.linalg.norm(tri, axis=2, keepdims=True)


def blob(m, at, radius, level=1, colour=HEDGE, seed=0, dark=0.55):
    """A lump of foliage: lumpy, dark underneath."""
    p = icosphere(level).reshape(-1, 3)
    lump = 0.84 + 0.32 * P.fbm(p[:, 0] * 2 + seed * 3.1 + p[:, 2], p[:, 1] * 2 + p[:, 2] * 1.7, 1.1, seed + 40, 2)
    q = p * lump[:, None] * np.asarray(radius, float) + np.asarray(at, float)
    k = dark + (1.12 - dark) * np.clip(p[:, 2] * 0.5 + 0.55, 0, 1)
    uv = np.column_stack([q[:, 0] + q[:, 1] * 0.7, q[:, 2] + q[:, 1] * 0.3]) / 1.8
    m.tris(LEAF, q, uv, rgb(colour) * k[:, None], NOCOL)


def card(m, at, w, h, turn, cell, colour='#ffffff', lean=0.0):
    """An upright cut-out picture standing on `at`, leaning back by `lean`."""
    r = rot2(turn)
    a, b = r @ (-w / 2, 0), r @ (w / 2, 0)
    t = r @ (0, lean)
    x, y, z = at
    m.quad(CUT.name, (x + a[0], y + a[1], z), (x + b[0], y + b[1], z), (x + b[0] + t[0], y + b[1] + t[1], z + h),
           (x + a[0] + t[0], y + a[1] + t[1], z + h), CUT.uv(cell), colour, NOCOL)


def broad_tree(height, spread, colour, cell, trunk='#8a7458', seed=0):
    """Three levels of a garden tree: lumps of leaves with loose cards round them."""
    r = random.Random(seed)
    lumps = [((r.uniform(-0.35, 0.35) * spread, r.uniform(-0.35, 0.35) * spread, height * r.uniform(0.62, 0.82)),
              (spread * r.uniform(0.45, 0.62), spread * r.uniform(0.45, 0.62), height * r.uniform(0.17, 0.25))) for _ in range(4)]
    out = []
    for level in range(3):
        m = Mesh()
        if level < 2:
            m.tube('plain', [(0, 0, -0.4), (0.05, 0, height * 0.3), (0.12, 0.05, height * 0.62)], [height * 0.035, height * 0.026, height * 0.018],
                   6 - 2 * level, trunk, SOLID, caps=False)
            for q, _ in lumps[:3 - level]:
                m.tube('plain', [(0.05, 0, height * 0.34), (q[0] * 0.7, q[1] * 0.7, q[2])], [height * 0.018, height * 0.008], 4, trunk, caps=False)
            for k, (q, s) in enumerate(lumps):
                # a dark heart; the loose cards round it make the outline
                blob(m, q, tuple(v * (0.72, 0.9)[level] for v in s), 1 if level == 0 and k < 2 else 0, rgb(colour) * (0.6, 0.85)[level], seed + k)
        else:
            m.box('plain', (0, 0, -0.3), (height * 0.05, height * 0.05, height * 0.6), colour=trunk, faces='nsew')
            blob(m, (0, 0, height * 0.72), (spread * 0.8, spread * 0.8, height * 0.27), 0, colour, seed)
        for k in range((24, 7, 0)[level]):
            q, s = lumps[k % 4]
            a = k * 2.4
            size = spread * r.uniform(0.75, 1.05)
            card(m, (q[0] + math.cos(a) * s[0] * 0.75, q[1] + math.sin(a) * s[1] * 0.75, q[2] - size * 0.42 + r.uniform(-0.2, 0.3) * s[2]), size, size * 0.85,
                 math.degrees(a) + 90, cell, colour if cell == 'leaves' else '#ffffff')
        out.append(m)
    return out


def palm_tree(height, seed):
    r = random.Random(seed)
    lean = r.uniform(0.3, 0.9)
    path = [(lean * (t / 4) ** 2, 0, height * t / 4 - 0.4 * (t == 0)) for t in range(5)]
    top = np.array(path[-1])
    out = []
    for level in range(3):
        m = Mesh()
        m.tube('plain', path[::1 if level == 0 else 2], np.linspace(0.24, 0.13, 5)[::1 if level == 0 else 2], (7, 5, 3)[level], '#a08a6a', SOLID, caps=False)
        count = (15, 9, 6)[level]
        for k in range(count):
            a = k * math.tau / count + 0.3 * (k % 2)
            droop = (0.35, -0.35, -1.0)[k % 3] if level < 2 else -0.3
            d = np.array([math.cos(a), math.sin(a), 0])
            side = np.array([-d[1], d[0], 0]) * 0.62
            length = 2.5
            mid, end = top + d * length * 0.5 + (0, 0, 0.45 + droop * 0.3), top + d * length * 0.97 + (0, 0, droop * 1.3)
            shade = '#ffffff' if droop > -0.9 else '#c9b58a'
            u0, v0, u1, v1 = CUT.uv('frond')
            if level < 2:
                um = (u0 + u1) / 2
                m.quad(CUT.name, top - side, mid - side, mid + side, top + side, (u0, v0, um, v1), shade, NOCOL)
                m.quad(CUT.name, mid - side, end - side, end + side, mid + side, (um, v0, u1, v1), shade, NOCOL)
            else:
                m.quad(CUT.name, top - side, end - side, end + side, top + side, (u0, v0, u1, v1), shade, NOCOL)
        out.append(m)
    return out


def cypress_tree():
    out = []
    for sides, rings in ((9, 6), (6, 4), (4, 3)):
        m = Mesh()
        prof = [(0.0, 0.35), (0.12, 0.85), (0.35, 1.0), (0.62, 0.78), (0.85, 0.38), (1.0, 0.02)]
        ts = np.linspace(0, 1, rings)
        path = [(0, 0, 0.3 + 6.7 * t) for t in ts]
        radius = [0.78 * np.interp(t, *zip(*prof)) for t in ts]
        m.tube(LEAF, path, radius, sides, '#5f7f4c', NOCOL, caps=False)
        m.shade(lambda p: 0.6 + 0.45 * np.clip(p[:, 2] / 5, 0, 1))
        m.box('plain', (0, 0, -0.3), (0.2, 0.2, 0.9), colour='#7a6650', faces='nsew')
        out.append(m)
    return out


def simple(build, *levels):
    """The same builder at each level of detail."""
    out = []
    for level in levels:
        m = Mesh()
        build(m, level)
        out.append(m)
    return out


def make_props(world):
    def add(name, *levels, **more):
        world.prop_model(name, *map(soften, levels), **more)

    def hoop(m, level):
        """A basketball hoop on a pole, facing -y."""
        m.tube('plain', [(0, 0.5, -0.4), (0, 0.45, 2.6), (0, 0.05, 3.2)], 0.06, 5 if level == 0 else 3, '#50585c', caps=False)
        m.box('plain', (0, 0, 2.85), (1.4, 0.05, 0.95), colour='#f4f1e8', role=NOCOL)
        m.box('plain', (0, -0.035, 3.0), (0.6, 0.02, 0.42), colour='#d2553f', faces='s', role=NOCOL)
        if level == 0:
            ring = [(0.23 * math.cos(k * math.tau / 8), -0.3 + 0.23 * math.sin(k * math.tau / 8), 3.0) for k in range(9)]
            m.tube('plain', ring, 0.018, 3, '#d9663f', caps=False)
            for a, b in zip(ring[::2], ring[2::2]):
                m.quad(CUT.name, (a[0] * 0.6, -0.3 + (a[1] + 0.3) * 0.6, 2.55), (b[0] * 0.6, -0.3 + (b[1] + 0.3) * 0.6, 2.55), b, a, CUT.uv('net'), role=NOCOL)
    add('ho_hoop', *simple(hoop, 0, 1))

    def covered_car(m, level):
        """A car under a grey sheet, for whoever never drives it."""
        rows = [(-2.25, 0.62, 0.55), (-1.9, 0.86, 0.95), (-0.9, 0.9, 1.05), (-0.35, 0.78, 1.5), (0.9, 0.78, 1.52), (1.7, 0.86, 1.08), (2.2, 0.7, 0.7)]
        c = '#b9bfc0'
        for (y0, w0, h0), (y1, w1, h1) in zip(rows, rows[1:]):
            m.quad('plain', (-w0, y0, h0), (w0, y0, h0), (w1, y1, h1), (-w1, y1, h1), colour=c, role=NOCOL)
            for e in (-1, 1):
                m.quad('plain', (e * (w0 + 0.1), y0, 0.05), (e * (w1 + 0.1), y1, 0.05), (e * w1, y1, h1), (e * w0, y0, h0), colour=c, role=NOCOL, grade=(0.5, 0.9))
        for (y, w, h) in (rows[0], rows[-1]):
            m.quad('plain', (-w, y, 0.05), (w, y, 0.05), (w, y, h), (-w, y, h), colour=c, role=NOCOL, grade=(0.5, 0.85))
        m.box('plain', (0, 0, 0), (1.7, 4.3, 1.2), role=COL)
    add('ho_covered_car', *simple(covered_car, 0, 1))

    def camper(m, level):
        """A small round-cornered caravan on its jack."""
        side = [(-2.1, 0.45), (2.0, 0.45), (2.3, 1.2), (2.0, 2.3), (1.4, 2.6), (-1.6, 2.6), (-2.2, 2.2), (-2.4, 1.1)]
        for e in (-1, 1):
            for i in range(1, len(side) - 1):
                m.tris('plain', [(e * 1.05, *side[0]), (e * 1.05, *side[i]), (e * 1.05, *side[i + 1])], np.zeros((3, 2)), '#f1ead9', NOCOL)
            m.quad('plain', (e * 1.06, -2.3, 1.0), (e * 1.06, 2.2, 1.0), (e * 1.06, 2.28, 1.28), (e * 1.06, -2.38, 1.28), colour='#d9834f', role=NOCOL)
            for y, w in ((-1.2, 1.1), (1.1, 0.9)):
                m.quad(OPEN.name, (e * 1.07, y - w / 2, 1.4), (e * 1.07, y + w / 2, 1.4), (e * 1.07, y + w / 2, 2.1), (e * 1.07, y - w / 2, 2.1), OPEN.uv('slider'), role=NOCOL)
            m.tube('plain', [(e * 0.8, 0.1, 0.36), (e * 1.08, 0.1, 0.36)], 0.36, 8 if level == 0 else 5, '#26292b')
        for (y0, z0), (y1, z1) in zip(side, side[1:] + side[:1]):
            m.quad('plain', (-1.05, y0, z0), (1.05, y0, z0), (1.05, y1, z1), (-1.05, y1, z1), colour='#e9e2d0', role=NOCOL)
        m.box('plain', (0, -2.9, 0.42), (0.1, 1.2, 0.1), colour='#50585c', role=NOCOL)
        m.box('plain', (0, -3.3, 0), (0.12, 0.12, 0.6), colour='#50585c', role=NOCOL)
        m.quad(OPEN.name, (1.08, -0.35, 0.6), (1.08, 0.35, 0.6), (1.08, 0.35, 2.3), (1.08, -0.35, 2.3), OPEN.uv('door'), '#d9834f', NOCOL)
        m.box('plain', (0, 0, 0.1), (2.1, 4.5, 2.4), role=COL)
    add('ho_camper', *simple(camper, 0, 1))

    def boat_trailer(m, level):
        """A speedboat on its trailer."""
        rim = [(-0.95, 2.4), (-1.0, 0.4), (-0.75, -1.4), (0, -2.7), (0.75, -1.4), (1.0, 0.4), (0.95, 2.4)]
        keel = [(-0.5, 2.3), (-0.45, 0.4), (-0.25, -1.2), (0, -2.0), (0.25, -1.2), (0.45, 0.4), (0.5, 2.3)]
        for i in range(6):
            m.quad('plain', (*keel[i], 0.6), (*keel[i + 1], 0.6), (*rim[i + 1], 1.35), (*rim[i], 1.35), colour='#f4f1e8', role=NOCOL, grade=(0.65, 1))
            m.quad('plain', (*(1.01 * q for q in rim[i]), 1.15), (*(1.01 * q for q in rim[i + 1]), 1.15), (*(1.01 * q for q in rim[i + 1]), 1.3), (*(1.01 * q for q in rim[i]), 1.3), colour='#c4483c', role=NOCOL)
        m.quad('plain', (*keel[0], 0.6), (*keel[-1], 0.6), (*rim[-1], 1.35), (*rim[0], 1.35), colour='#e6e0d2', role=NOCOL)
        m.poly('plain', Polygon(rim), 1.25, '#c9a67c', NOCOL)
        m.quad('plain', (-0.7, -0.5, 1.3), (0.7, -0.5, 1.3), (0.6, -0.2, 1.85), (-0.6, -0.2, 1.85), colour='#3d5768', role=NOCOL)
        m.box('plain', (0, 2.55, 0.7), (0.4, 0.4, 1.0), colour='#26292b', role=NOCOL)
        if level == 0:
            for y in (0.3, 1.3):
                m.box('plain', (0, y, 1.2), (1.3, 0.45, 0.35), colour='#e9ddc6', role=NOCOL)
            m.box('plain', (0, -0.6, 0.42), (0.12, 5.6, 0.1), colour='#8f9597', role=NOCOL)
        for e in (-0.95, 0.95):
            m.tube('plain', [(e - 0.1, 0.9, 0.32), (e + 0.1, 0.9, 0.32)], 0.32, 8 if level == 0 else 5, '#26292b')
        m.box('plain', (0, 0, 0.1), (1.9, 5, 1.2), role=COL)
    add('ho_boat_trailer', *simple(boat_trailer, 0, 1))

    def trampoline(m, level):
        n = 12 if level == 0 else 7
        disc = [(math.cos(k * math.tau / n), math.sin(k * math.tau / n)) for k in range(n + 1)]
        for (a, b), (c, d) in zip(disc, disc[1:]):
            m.tris('plain', [(0, 0, 0.82), (1.4 * a, 1.4 * b, 0.82), (1.4 * c, 1.4 * d, 0.82)], np.zeros((3, 2)), '#26292b', NOCOL)
            m.quad('plain', (1.4 * a, 1.4 * b, 0.84), (1.4 * c, 1.4 * d, 0.84), (1.8 * c, 1.8 * d, 0.8), (1.8 * a, 1.8 * b, 0.8), colour='#3f7fae', role=NOCOL)
            m.quad('plain', (1.8 * a, 1.8 * b, 0.7), (1.8 * c, 1.8 * d, 0.7), (1.8 * c, 1.8 * d, 0.82), (1.8 * a, 1.8 * b, 0.82), colour='#2f5f86', role=NOCOL)
        for a, b in disc[:-1:2]:
            m.tube('plain', [(1.8 * a, 1.8 * b, 0), (1.8 * a, 1.8 * b, 2.4)], 0.035, 3, '#c9ccca', caps=False)
        m.box('plain', (0, 0, 0), (2.9, 2.9, 0.82), role=COL)
    add('ho_trampoline', *simple(trampoline, 0, 1))

    def swing(m, level):
        for x in (-1.7, 1.7):
            for y in (-1, 1):
                m.tube('plain', [(x, y, -0.1), (x, 0, 2.3)], 0.05, 3, '#c4603f', caps=False)
        m.tube('plain', [(-1.8, 0, 2.3), (1.8, 0, 2.3)], 0.05, 3, '#c4603f')
        for x, y in ((-0.8, 0.25), (0.7, -0.1)):
            for e in (-0.22, 0.22):
                m.tube('plain', [(x + e, 0, 2.3), (x + e, y, 0.55)], 0.015, 3, '#8f9597', caps=False)
            m.box('plain', (x, y, 0.5), (0.5, 0.2, 0.05), colour='#3a6f94', role=NOCOL)
    add('ho_swing', *simple(swing, 0, 1))

    def dining(m, level):
        """A garden table with six chairs."""
        m.box(BOARDS, (0, 0, 0.7), (2.0, 0.95, 0.06), colour='#b98a5e', role=NOCOL)
        for x in (-0.8, 0.8):
            m.box('plain', (x, 0, 0), (0.08, 0.7, 0.7), colour='#50585c', faces='nsew', role=NOCOL)
        for x in ((-0.62, 0, 0.62) if level == 0 else (-0.3, 0.4)):
            for e in (-1, 1):
                m.box('plain', (x, e * 0.78, 0.4), (0.44, 0.44, 0.06), colour='#f1ead9', role=NOCOL)
                m.box('plain', (x, e * 0.98, 0.45), (0.44, 0.05, 0.42), colour='#f1ead9', faces='nst', role=NOCOL)
        m.box('plain', (0, 0, 0), (1.9, 1.6, 0.7), role=COL)
    add('ho_dining', *simple(dining, 0, 1))

    def sofa(m, level):
        """An outdoor corner sofa round a low table."""
        for x, y, w, d in ((0, 1.0, 2.8, 0.85), (-1.0, -0.2, 0.85, 1.55)):
            m.box('plain', (x, y, 0.05), (w, d, 0.24), colour='#8a7a68', faces='nsewt', role=NOCOL)
            m.box('plain', (x, y, 0.29), (w - 0.06, d - 0.06, 0.16), colour='#f1ead9', faces='nsewt', role=NOCOL)
        m.box('plain', (0, 1.36, 0.4), (2.8, 0.16, 0.42), colour='#e6dcc8', faces='nsewt', role=NOCOL)
        m.box('plain', (-1.36, 0.2, 0.4), (0.16, 2.3, 0.42), colour='#e6dcc8', faces='nsewt', role=NOCOL)
        if level == 0:
            for x, y, c in ((1.0, 1.1, '#d9834f'), (-0.2, 1.1, '#3f7f8c'), (-1.0, -0.6, '#d9834f')):
                m.box('plain', (x, y, 0.45), (0.45, 0.2, 0.36), 12, c, NOCOL)
        m.box(BOARDS, (0.35, -0.2, 0.1), (0.95, 0.7, 0.26), colour='#b98a5e', role=NOCOL)
        m.box('plain', (0, 1.0, 0), (2.8, 0.85, 0.5), role=COL)
    add('ho_sofa', *simple(sofa, 0, 1))
    add('ho_shade_tree', *broad_tree(7.5, 3.0, '#7f9d58', 'leaves', seed=3))
    add('ho_citrus', *broad_tree(3.8, 1.6, '#6f9a4a', 'leaves', seed=5))
    add('ho_jacaranda', *broad_tree(6.8, 2.9, '#b59ae0', 'leaves', seed=9))
    add('ho_olive', *broad_tree(5.2, 2.4, '#a5ad86', 'leaves', seed=14))
    add('ho_palm_tall', *palm_tree(10.5, 4))
    add('ho_palm_low', *palm_tree(5.0, 7))
    add('ho_cypress', *cypress_tree())

    def bush(m, level):
        blob(m, (0, 0, 0.42), (0.75, 0.7, 0.6), 0, HEDGE, 3)
        for k in range(4 if level == 0 else 0):
            card(m, (0.2 * math.cos(k * 2.1), 0.2 * math.sin(k * 2.1), 0.0), 1.7, 1.25, k * 45, 'leaves')
    add('ho_bush', *simple(bush, 0, 1))

    def bougainvillea(m, level):
        blob(m, (0, 0, 0.8), (0.65, 0.5, 0.6), 0, '#a8507c', 6)
        for k in range((6, 2)[level]):
            card(m, (0.3 * math.cos(k * 1.6), 0.25 * math.sin(k * 1.6), 0.1), 2.3, 1.7, k * 45, 'bloom')
    add('ho_bloom', *simple(bougainvillea, 0, 1))

    def flowers(m, level):
        for k in range((3, 1)[level]):
            card(m, (0, 0, -0.05), 0.9, 0.7, k * 60, 'flowers')
    add('ho_flowers', *simple(flowers, 0, 1))

    def agave(m, level):
        for k in range((4, 2)[level]):
            card(m, (0, 0, -0.05), 1.5, 1.2, k * 180 / (4, 2)[level], 'agave')
    add('ho_agave', *simple(agave, 0, 1))

    def aircon(m, level):
        m.box('plain', (0, 0, 0), (0.9, 0.9, 0.08), colour=CONCRETE, faces='nsewt', role=NOCOL)
        m.box('plain', (0, 0, 0.08), (0.8, 0.8, 0.75), colour='#c4c5bf', faces='nsewt')
        if level == 0:
            m.quad(OPEN.name, (-0.36, -0.36, 0.84), (0.36, -0.36, 0.84), (0.36, 0.36, 0.84), (-0.36, 0.36, 0.84), OPEN.uv('grille'), role=NOCOL)
            for t in range(4):
                g = Mesh().quad(OPEN.name, (-0.36, -0.415, 0.14), (0.36, -0.415, 0.14), (0.36, -0.415, 0.78), (-0.36, -0.415, 0.78), OPEN.uv('vent'), role=NOCOL)
                m.add(g, turn=90 * t)
    add('ho_aircon', *simple(aircon, 0, 1))

    def bin_(m, level):
        m.box('plain', (0, 0, 0.06), (0.55, 0.6, 0.92), colour='#ffffff', faces='nsewt', grade=(0.7, 1))
        if level == 0:
            m.box('plain', (0, -0.03, 0.98), (0.62, 0.72, 0.07), colour='#c9c9c9', role=NOCOL)
            m.box('plain', (0, 0.26, 0), (0.6, 0.2, 0.2), colour='#222222', faces='new', role=NOCOL)
    for name, colour in (('green', '#4f7a4e'), ('blue', '#3f6a96'), ('black', '#4a4c4e')):
        add(f'ho_bin_{name}', *(Mesh().add(q, tint=colour) for q in simple(bin_, 0, 1)))

    def dish(m, level):
        m.tube('plain', [(0, 0, 0), (0, 0, 0.5)], 0.03, 4, STEEL, caps=False)
        n = (10, 6)[level]
        for k in range(n):
            a, b = k * math.tau / n, (k + 1) * math.tau / n

            def p(t):
                return 0.38 * math.cos(t), -0.18 + 0.1 * math.sin(t), 0.62 + 0.36 * math.sin(t)
            m.tris('plain', [(0, 0.02, 0.58), p(a), p(b)], np.zeros((3, 2)), ('#e4e4e0', '#c9cac6')[k % 2], NOCOL)
        if level == 0:
            m.tube('plain', [(0, 0, 0.5), (0, -0.45, 0.66)], 0.015, 3, STEEL, caps=False)
    add('ho_dish', *simple(dish, 0, 1))

    def chair(m, level):
        c = '#ffffff'
        m.box('plain', (0, 0, 0.40), (0.52, 0.5, 0.05), colour=c, role=NOCOL)
        m.box('plain', (0, 0.25, 0.42), (0.52, 0.05, 0.5), colour=c, role=NOCOL)
        if level == 0:
            for sx in (-1, 1):
                m.box('plain', (sx * 0.24, 0, 0.6), (0.05, 0.48, 0.04), colour=c, role=NOCOL)
                for sy in (-1, 1):
                    m.box('plain', (sx * 0.24, sy * 0.21, 0), (0.05, 0.05, 0.62), colour=c, faces='nsew', role=NOCOL)
    add('ho_chair_white', *simple(chair, 0, 1))
    add('ho_chair_teal', *(Mesh().add(q, tint='#5fa39c') for q in simple(chair, 0, 1)))

    def grill(m, level):
        m.box('plain', (0, 0, 0.68), (0.75, 0.5, 0.26), colour='#2b2d2f')
        m.box('plain', (0, 0, 0.94), (0.7, 0.44, 0.2), colour='#a9352c', role=NOCOL)
        if level == 0:
            m.box('plain', (0.6, 0, 0.84), (0.45, 0.45, 0.04), colour='#a37a4e', role=NOCOL)
            for sx in (-1, 1):
                for sy in (-1, 1):
                    m.box('plain', (sx * 0.33, sy * 0.2, 0), (0.05, 0.05, 0.68), colour='#2b2d2f', faces='nsew', role=NOCOL)
    add('ho_grill', *simple(grill, 0, 1))

    def lounger(m, level):
        m.box('plain', (0, -0.3, 0.26), (0.7, 1.35, 0.1), colour='#fbf6ea', role=NOCOL)
        slab(m, 'plain', ((-0.35, 0.37, 0.36), (0.35, 0.37, 0.36), (0.35, 0.95, 0.85), (-0.35, 0.95, 0.85)), 0.08, '#fbf6ea', '#e9dfca', role=NOCOL)
        if level == 0:
            for s in (-0.8, 0.3):
                m.box('plain', (0, s, 0), (0.62, 0.07, 0.27), colour='#a07c52', role=NOCOL)
    add('ho_lounger', *simple(lounger, 0, 1))

    def parasol(m, level):
        m.tube('plain', [(0, 0, 0), (0, 0, 2.5)], 0.035, 4, '#c9b48c', caps=False)
        n = 8 if level == 0 else 5
        for k in range(n):
            a, b = k * math.tau / n, (k + 1) * math.tau / n
            p, q = (1.5 * math.cos(a), 1.5 * math.sin(a), 2.15), (1.5 * math.cos(b), 1.5 * math.sin(b), 2.15)
            c = ('#f6efdd', '#e2853f')[k % 2]
            m.tris('plain', [p, q, (0, 0, 2.65)], np.zeros((3, 2)), c, NOCOL)
            m.tris('plain', [q, p, (0, 0, 2.6)], np.zeros((3, 2)), rgb(c) * 0.55, NOCOL)
    add('ho_parasol', *simple(parasol, 0, 1))

    def bench(m, level):
        for k in range(3 if level == 0 else 1):
            m.box(BOARDS, (0, -0.18 + 0.18 * k if level == 0 else 0, 0.42), (1.8, 0.15 if level == 0 else 0.5, 0.05), colour='#b98a58', role=NOCOL)
        m.box(BOARDS, (0, 0.27, 0.6), (1.8, 0.05, 0.3), colour='#b98a58', role=NOCOL)
        if level == 0:
            for s in (-0.75, 0.75):
                m.box('plain', (s, 0.02, 0), (0.07, 0.5, 0.42), colour=DARK, role=NOCOL)
                m.box('plain', (s, 0.31, 0.4), (0.07, 0.05, 0.5), colour=DARK, role=NOCOL)
        m.box('plain', (0, 0.02, 0), (1.8, 0.5, 0.45), role=COL)
    add('ho_bench', *simple(bench, 0, 1))

    def telescope(m, level):
        m.tube('plain', [(0, 0, 0), (0, 0, 1.15)], [0.13, 0.08], 6 if level == 0 else 4, '#6f7f86', SOLID, caps=False)
        m.tube('plain', [(0, -0.42, 1.42), (0, -0.1, 1.40), (0, 0.3, 1.34)], [0.17, 0.15, 0.1], 8 if level == 0 else 4, '#8fa3aa')
        if level == 0:
            m.box('plain', (0, 0, 1.1), (0.22, 0.3, 0.2), colour='#5a686e', role=NOCOL)
            m.box('plain', (0, 0.42, 0), (0.5, 0.35, 0.18), colour='#8d8778')
            m.box('plain', (0.13, 0.05, 1.12), (0.06, 0.1, 0.12), colour='#d8b24a', role=NOCOL)
    add('ho_telescope', *simple(telescope, 0, 1))

    def lamp(m, level):
        m.tube('plain', [(0, 0, 0), (0, 0, 2.7)], [0.07, 0.045], 5 if level == 0 else 3, '#3b4144', caps=False)
        m.box('plain', (0, 0, 2.7), (0.26, 0.26, 0.36), colour='#fff0cc', role=NOCOL)
        m.box('plain', (0, 0, 3.06), (0.36, 0.36, 0.07), colour='#3b4144', role=NOCOL)
    add('ho_lamp', *simple(lamp, 0, 1), lights=[world.light('#ffdca8', 0.8, 9.0, (0, 0, 2.85))])

    def mailbox(m, level):
        m.box('plain', (0, 0, 0), (0.09, 0.09, 1.0), colour='#e9e4d6', faces='nsew', role=NOCOL)
        m.box('plain', (0, 0, 1.0), (0.2, 0.46, 0.22), colour='#59636a', role=NOCOL)
        if level == 0:
            m.box('plain', (0.115, -0.05, 1.12), (0.02, 0.05, 0.22), colour='#c43b2e', role=NOCOL)
    add('ho_mailbox', *simple(mailbox, 0, 1))

# --- Southside -----------------------------------------------------------------------------

PASTELS = ['#efcfa0', '#9fc9c4', '#e8a88c', '#cfdcae', '#f3e6c6', '#b4c6e0', '#e08f78', '#ecd87e', '#d9b8cf', '#f0ede2', '#8fb59a', '#c98f62']
ROOFS = ['#8d8278', '#6f7478', '#a0765c', '#7c8a86', '#96655a', '#b5a88f']
# Shapes along a Southside street; gables with the ridge along or across it,
# flat-roofed Mission houses, and taller ones with rooms upstairs.
SHAPES = ['side', 'mission', 'front', 'tall', 'hip', 'dormers', 'front', 'mission', 'tall', 'side', 'dormers']
MISSION = ['#f1dcb4', '#eab896', '#f4ead6', '#c9d8c4', '#e6a183', '#e9cf9a']
DOORS = ['#c4483c', '#2f7f86', '#e3a13a', '#4a6a9c', '#5a8a55', '#f4efe2', '#7a4a6a']


def shed(m, x, y, z, w, d, colour, roof, turn=0.0):
    g = Mesh()
    volume(g, -w / 2, w / 2, -d / 2, d / 2, -0.4, 2.0, BOARDS, colour, s=[(0, 0.45, 0.95, 1.85, 'door', '#cfc8b8')], deep=0.05)
    gable(g, -w / 2, w / 2, -d / 2, d / 2, 2.0, 0.6, 0.2, 'x', SHINGLE, roof, BOARDS, colour, vent=False)
    m.add(g, (x, y, z), turn)


def washing_line(m, x, y, z, length, turn=0.0):
    g = Mesh()
    for s in (-1, 1):
        g.tube('plain', [(s * length / 2, 0, -0.3), (s * length / 2, 0, 1.95)], 0.045, 4, STEEL)
        g.box('plain', (s * length / 2, 0, 1.88), (0.06, 1.3, 0.06), colour=STEEL, role=NOCOL)
    for v in (-0.5, 0.5):
        g.box('plain', (0, v, 1.915), (length, 0.012, 0.012), colour='#e8e8e4', faces='nst', role=NOCOL)
        k = -length / 2 + 0.4 + (v > 0) * 1.2
        while k + 2.2 < length / 2:
            g.quad(CUT.name, (k, v, 0.98), (k + 2.2, v, 0.98), (k + 2.2, v, 1.92), (k, v, 1.92), CUT.uv('washing'), role=NOCOL)
            k += 2.9
    m.add(g, (x, y, z), turn)


def porch_posts(m, xs, y, z0, z1, style, colour=WHITE):
    for x in xs:
        if style == 0:
            m.box('plain', (x, y, z0), (0.14, 0.14, z1 - z0), colour=colour, faces='nsew', grade=(0.8, 1))
        elif style == 1:                                        # craftsman: a pier with a short post
            m.box(PAVING, (x, y, z0 - 0.5), (0.55, 0.55, 1.45), colour='#c79a80', faces='nsewt', grade=(0.7, 1))
            m.box('plain', (x, y, z0 + 0.95), (0.26, 0.26, z1 - z0 - 0.95), colour=colour, faces='nsew')
        else:
            m.box(STUCCO, (x, y, z0 - 0.4), (0.38, 0.38, z1 - z0 + 0.4), colour=colour, faces='nsew', grade=(0.8, 1))


def upright(m, mat, shape, y, thick, colour, base=0.8):
    """A standing plate cut from a shapely shape in (x, z): front at y, back at
    y + thick, with the sides of its outline and of its holes."""
    size = np.asarray(MATERIALS[mat].size)
    t = shapely.get_coordinates(shapely.get_parts(shapely.constrained_delaunay_triangles(shape))).reshape(-1, 4, 2)[:, :3]
    e, g = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
    back = e[:, 0] * g[:, 1] - e[:, 1] * g[:, 0] < 0
    t[back] = t[back][:, ::-1]
    low, high = shape.bounds[1], shape.bounds[3]
    for at, q in ((y, t), (y + thick, t[:, ::-1])):
        q = q.reshape(-1, 2)
        k = base + (1 - base) * (q[:, 1] - low) / (high - low)
        m.tris(mat, np.column_stack([q[:, 0], np.full(len(q), at), q[:, 1]]), q / size * (1, -1), rgb(colour) * k[:, None] * (1 if at == y else 0.75))
    for part in shapely.get_parts(shape):
        part = shapely.geometry.polygon.orient(part)
        for ring in (part.exterior, *part.interiors):
            c = list(ring.coords)
            for (xa, za), (xb, zb) in zip(c, c[1:]):
                under = 0.62 if xb < xa else 0.9                # faces that look down are dark
                m.quad(mat, (xa, y + thick, za), (xb, y + thick, zb), (xb, y, zb), (xa, y, za), colour=rgb(colour) * (1.08 if xb < xa and za > high - 1.2 else under), role=NOCOL)


def arch(x, z, width, high):
    """An opening with a round head, for `upright`."""
    k = width / 2
    return Polygon([(x - k, z), (x + k, z), *((x + k * math.cos(a), z + high - k * 0.7 + 0.7 * k * math.sin(a)) for a in np.linspace(0, math.pi, 7))])


def arcade(m, p0, p1, y0, px, f, low, colour, tile):
    """A Mission porch: plastered arches under a skirt of tiles."""
    top = f + 2.72
    wall = box(p0, low - 0.5, p1, top)
    holes = [arch(px, f - 0.03, 1.5, 2.35)]
    for a, b in ((p0, px - 0.95), (px + 0.95, p1)):
        if b - a > 1.1:
            holes.append(arch((a + b) / 2, f + 0.8, min(1.5, b - a - 0.5), 1.45))
    upright(m, STUCCO, wall.difference(shapely.unary_union(holes)), y0 - 2.2, 0.28, colour)
    side = Mesh()
    upright(side, STUCCO, box(0, low - 0.5, 1.94, top).difference(arch(1.0, f + 0.8, 1.2, 1.45)), 0, 0.26, colour)
    m.add(side, (p0 + 0.26, y0 - 1.93, 0), 90)
    m.add(side, (p1, y0 - 1.93, 0), 90)
    slab(m, TILE, ((p0 - 0.25, y0 - 2.55, top - 0.1), (p1 + 0.25, y0 - 2.55, top - 0.1), (p1 + 0.25, y0 - 0.02, top + 0.55), (p0 - 0.25, y0 - 0.02, top + 0.55)), 0.14, tile, WHITE)


def dormer(m, x, y, z, wide, wall, colour, roof, trim, cell):
    """A window with its own little gable, sitting in the front slope of a roof."""
    facade(m, wall, (x - wide / 2, y), (x + wide / 2, y), z, z + 1.25, [(wide / 2, 0.22, wide - 0.5, 0.9, cell)], colour, trim)
    m.box(wall, (x, y + 1.3, z), (wide, 2.6, 1.25), colour=colour, faces='ew')
    gable(m, x - wide / 2, x + wide / 2, y, y + 3.2, z + 1.25, 0.6, 0.22, 'y', SHINGLE, roof, wall, colour, trim, vent=False)


def bungalow(world, site, name, group, r, number, back=35.5, width=15.0):
    """A small house on a narrow lot: porch in front, drive on one side, a yard
    with a shed or a washing line behind. r: the lot's own random numbers.
    number: its place in the row, so that neighbours differ in shape and colour."""
    kind = SHAPES[number % len(SHAPES)]
    m = Mesh()
    g = r.choice((-1, 1))                                       # which side the drive is on
    half = width / 2
    w, depth = r.uniform(9.0, 9.9), r.uniform(10.5, 12.5)
    xa = -g * (half - 0.9)
    x0, x1 = sorted((xa, xa + g * w))
    y0 = (6.2, 7.4, 5.6, 6.8)[number % 4]
    y1 = y0 + depth
    low, high = site.span(x0, x1, y0 - 2.4, y1)
    f = high + 0.42                                             # the floor
    wall, colour = r.choice((BOARDS, BOARDS, STUCCO)), PASTELS[number * 5 % len(PASTELS)]
    if kind == 'mission':
        wall, colour = STUCCO, MISSION[number // 2 % len(MISSION)]
    roof, door, tall = r.choice(ROOFS), r.choice(DOORS), 2.8
    trim = WHITE if colour != '#f0ede2' else '#7fa3a0'
    bars = r.random() < 0.3
    # yard: tired grass in front, dust and grass behind, concrete strips to the garage end
    sheet(m, GRASS, lines(-half + 0.1, half - 0.1, 5), lines(0.15, y0 + 1, 4), lambda x, y: site.h(x, y) + 0.05,
          r.choice((LAWN, '#d8d2a0', DRY_LAWN, DRY_LAWN)), 0, 1.0, 0.5, seed=r.randrange(99))
    sheet(m, GRASS, lines(-half + 0.1, half - 0.1, 5), lines(y1 - 1, back, 5), lambda x, y: site.h(x, y) + 0.05,
          r.choice((DRY_LAWN, '#d6cf9c', '#d9b98a')), 0, 1.0, 0.6, seed=r.randrange(99))
    dx = sorted((g * (half - 3.7), g * (half - 0.7)))
    driveway(m, site, *dx, y1 + 1.0, float(site.h(sum(dx) / 2, y1 + 1.0)) + 0.03, r.choice(('#cfc8ba', '#b9b2a6', '#c9b9a6')))
    # the house
    m.box(PAVING, ((x0 + x1) / 2, (y0 + y1) / 2, low - 0.6), (x1 - x0 + 0.1, y1 - y0 + 0.1, f - low + 0.6), colour='#a89f92', faces='nsewt', grade=(0.6, 1))
    dirt(m, x0, x1, y0, y1, (low + high) / 2 + 0.10)
    px = xa + g * (w * r.choice((0.3, 0.5, 0.68)))              # the door, middle of the porch
    side = 1 if px < (x0 + x1) / 2 else -1
    big = 'slider' if wall == STUCCO else r.choice(('sash', 'blinds', 'lit'))
    s_holes = [(px, 0.02, 0.95, 2.1, 'security' if bars else r.choice(('door', 'door_glass')), WHITE if bars else door)]
    far = px + side * 2.9
    if x0 + 1 < far < x1 - 1:
        s_holes.append((far, 0.85, 1.9, 1.25, big))
    near = px - side * 2.0
    if x0 + 0.9 < near < x1 - 0.9:
        s_holes.append((near, 0.95, 1.0, 1.25, big if big != 'slider' else 'blinds'))
    side_holes = [(y0 + depth * t, 1.0, 1.0, 1.2, r.choice(('sash', 'blinds'))) for t in (0.25, 0.7)]
    n_holes = [((x0 + x1) / 2 + 2.2, 0.02, 0.9, 2.05, 'door'), ((x0 + x1) / 2 - 1.8, 0.9, 1.5, 1.1, 'slider')]
    flat_top = kind == 'mission'
    volume(m, x0, x1, y0, y1, f, f + tall, wall, colour, s_holes, side_holes, n_holes, side_holes, trim, flat={'n': 0},
           roof='#b9b3a6' if flat_top else None, parapet=0.5 if flat_top else 0.0, coping=trim)
    if number % 3 and wall == BOARDS or flat_top:               # a painted foot under the windows, stopping at the door
        for q0, q1 in ((x0 - 0.03, px - 0.6), (px + 0.6, x1 + 0.03)):
            m.box('plain', ((q0 + q1) / 2, y0 - 0.015, f), (q1 - q0, 0.03, 0.7), colour=rgb(colour) * (0.55, 0.62, 0.7), faces='sewt', role=NOCOL)
    if bars:
        for q in s_holes[1:]:
            m.quad(CUT.name, (q[0] - q[2] / 2, y0 - 0.06, f + q[1]), (q[0] + q[2] / 2, y0 - 0.06, f + q[1]),
                   (q[0] + q[2] / 2, y0 - 0.06, f + q[1] + q[3]), (q[0] - q[2] / 2, y0 - 0.06, f + q[1] + q[3]), CUT.uv('bars'), role=NOCOL)
    top, cx = f + tall, (x0 + x1) / 2
    if kind == 'front':
        gable(m, x0, x1, y0, y1, top, 1.9, 0.45, 'y', SHINGLE, roof, wall, colour, trim)
    elif kind == 'hip':
        hip(m, x0, x1, y0, y1, top, 1.8, 0.5, SHINGLE, roof, trim)
    elif kind == 'mission':                                     # a stepped or a round crest over the front
        crest = (Polygon([(cx - 3.2, top + 0.4), (cx + 3.2, top + 0.4), (cx + 3.2, top + 0.85), (cx + 1.7, top + 0.85), (cx + 1.7, top + 1.35),
                          (cx - 1.7, top + 1.35), (cx - 1.7, top + 0.85), (cx - 3.2, top + 0.85)]) if number % 2 else
                 Polygon([(cx - 2.6, top + 0.4), (cx + 2.6, top + 0.4), *((cx + 2.6 * math.cos(q), top + 0.6 + 1.0 * math.sin(q)) for q in np.linspace(0, math.pi, 9))]))
        upright(m, STUCCO, crest, y0 - 0.06, 0.3, colour, 1.0)
        m.quad(OPEN.name, (cx - 0.3, y0 - 0.09, top + 0.55), (cx + 0.3, y0 - 0.09, top + 0.55), (cx + 0.3, y0 - 0.09, top + 1.1), (cx - 0.3, y0 - 0.09, top + 1.1), OPEN.uv('vent'), role=NOCOL)
    elif kind == 'tall':                                        # rooms upstairs over the back half, a lean-to roof before them
        yr, up = y0 + 3.6, 2.35
        slab(m, SHINGLE, ((x0 - 0.3, y0 - 0.45, top - 0.02), (x1 + 0.3, y0 - 0.45, top - 0.02), (x1 + 0.3, yr, top + 1.2), (x0 - 0.3, yr, top + 1.2)), 0.16, roof, trim)
        for x, a, b in ((x0, yr, y0), (x1, y0, yr)):            # the triangles under its ends
            p = [(x, a, top), (x, b, top), (x, yr, top + 1.05)]
            m.tris(wall, p, [(0, 0), (1.5, 0), (0 if a == yr else 1.5, -0.7)], colour)
        volume(m, x0, x1, yr, y1, top, top + up, wall, colour, [(cx + q, 1.1, 1.3, 1.1, big if big != 'slider' else 'blinds') for q in (-2.4, 2.4)],
               [(yr + 3.5, 0.9, 1.0, 1.1, 'sash')], [(cx, 0.8, 1.2, 1.1, 'sash')], [(yr + 3.5, 0.9, 1.0, 1.1, 'sash')], trim, base=1.0, flat={'n': 0, 'e': 0, 'w': 0})
        gable(m, x0, x1, yr, y1, top + up, 1.7, 0.45, ('x', 'y')[number % 2], SHINGLE, roof, wall, colour, trim)
    else:
        rise = 2.1 if kind == 'side' else 2.9
        gable(m, x0, x1, y0, y1, top, rise, 0.45, 'x', SHINGLE, roof, wall, colour, trim)
        if kind == 'dormers':
            for q in (-2.3, 2.3):
                dormer(m, cx + q, y0 + 1.1, top + 0.55, 1.7, wall, colour, roof, trim, r.choice(('sash', 'lit', 'blinds')))
    # the porch
    pw = r.uniform(4.2, 5.6)
    p0, p1 = max(x0, px - pw / 2), min(x1, px + pw / 2)
    m.box(BOARDS, ((p0 + p1) / 2, y0 - 1.1, low - 0.5), (p1 - p0, 2.2, f - low + 0.47), colour='#b3a48e', faces='sewt', grade=(0.6, 1))
    style = r.randrange(3)
    if kind == 'mission':
        p0, p1 = max(x0, px - 2.7), min(x1, px + 2.7)
        arcade(m, p0 - 0.04, p1 + 0.04, y0 - 0.04, px, f, low, colour, '#e0a488')   # 4 cm proud of the timber floor
    elif r.random() < 0.45 and kind != 'front':                   # its own little gable
        gable(m, p0, p1, y0 - 2.2, y0 + 1.2, f + 2.45, 1.0, 0.3, 'y', SHINGLE, roof, wall, colour, trim, vent=False)
        m.box('plain', ((p0 + p1) / 2, y0 - 2.1, f + 2.27), (p1 - p0, 0.18, 0.2), colour=trim, role=NOCOL)
    else:
        slab(m, SHINGLE, ((p0 - 0.25, y0 - 2.5, f + 2.42), (p1 + 0.25, y0 - 2.5, f + 2.42), (p1 + 0.25, y0 - 0.02, f + 2.78), (p0 - 0.25, y0 - 0.02, f + 2.78)),
             0.14, roof, trim)
    if kind != 'mission':
        posts = (p0 + 0.2, p1 - 0.2) if style else (p0 + 0.12, px - side * 0.75, p1 - 0.12)
        porch_posts(m, posts, y0 - 2.05, f - 0.02, f + 2.36, style, trim)
    foot = float(site.h(px, y0 - 3.0)) + 0.04
    if f - foot > 0.2:                                          # steps, then a path to the pavement
        run = 0.3 * math.ceil((f - 0.03 - foot) / 0.19 - 0.05)
        stairs(m, px, y0 - 2.2 - run, foot, f - 0.03, 1.3, colour='#c4bcae')
        sheet(m, PAVING, [px - 0.6, px + 0.6], lines(0, y0 - 2.2 - run + 0.05, 2.5), lambda x, y: site.h(x, y) + 0.08, '#cbc3b4', 0.3)
    for a, b in ((p0, px - 0.7), (px + 0.7, p1)):
        if b - a > 0.6 and kind != 'mission':
            rail(m, [(a, y0 - 2.1, f - 0.03), (b, y0 - 2.1, f - 0.03)], 0.85, trim, posts=9)
    if r.random() < 0.7:
        c = r.choice(('ho_chair_white', 'ho_chair_teal'))
        site.prop(world, c, px + side * 1.3, y0 - 0.7, f - 0.02, r.uniform(-25, 25))
        if r.random() < 0.5:
            site.prop(world, c, px + side * 2.0, y0 - 0.75, f - 0.02, r.uniform(-25, 25))
    # roof things
    if r.random() < 0.5 and kind not in ('mission', 'tall'):
        m.box(PAVING, (xa + g * 0.25, y0 + depth * 0.6, low), (0.7, 1.1, f - low + tall + 2.4), colour='#b98a72', faces='nsewt')
    if r.random() < 0.6:
        site.prop(world, 'ho_dish', cx - g * 3.9, y0 + 0.4, top + (0.55 if flat_top else 0.15), r.uniform(-50, 50))
    if r.random() < 0.7:                                        # a window unit dripping down the wall
        wy, wx = y0 + depth * 0.25, x1 if g > 0 else x0
        m.box(OPEN.name, (wx + g * 0.2, wy, f + 1.0), (0.5, 0.7, 0.42), colour='#d5d5cf', faces='nsewtb', role=NOCOL)
    # fences: chain-link to the street, boards or chain at the back
    fence = r.random()

    def ground(points):
        return [(x, y, float(site.h(x, y)) + 0.02) for x, y in points]
    gate = sorted((-g * (half - 0.05), g * (half - 4.0)))
    if fence < 0.72:
        a, b = gate
        for p, q in ((a, px - 0.75), (px + 0.75, b)):
            if q - p > 0.5:
                rail(m, ground([(p, 0.25), (q, 0.25)]), 1.1, '#c3c8c6', 'chain', 2.6)
    elif fence < 0.86:
        a, b = gate
        for p, q in ((a, px - 0.75), (px + 0.75, b)):
            if q - p > 0.5:
                hedge(m, (p, 0.55), (q, 0.55), lambda x, y: float(site.h(x, y)), 0.95, 0.7, r.randrange(99))
    e = -half
    if fence < 0.72:
        rail(m, ground([(e, 0.25), (e, y0 + 1)]), 1.1, '#c3c8c6', 'chain', 3.2)
    if r.random() < 0.6:
        c = r.choice(('#b08a62', '#c9b592', '#94a39a', '#d9d2c2'))
        planks(m, ground([(e, y0 + 1), (e, y0 + 10), (e, back)]), 1.7, c)
    else:
        rail(m, ground([(e, y0 + 1), (e, y0 + 10), (e, back)]), 1.3, '#c3c8c6', 'chain', 3.2)
    rear = [(-half, back), (r.uniform(-1.5, 0.5), back)], [(r.uniform(2.2, 3.4), back), (half, back)]
    for part in rear:                                           # the gap is the gate to the alley
        planks(m, ground(part), 1.7, r.choice(('#b08a62', '#a8a294', '#c9b592')))
    if number % 4 == 1:                                         # what stands on the drive for years
        site.prop(world, ('ho_covered_car', 'ho_boat_trailer', 'ho_camper')[number // 4 % 3], sum(dx) / 2, y0 + 4.5, None, 180)
    if number % 5 == 2 and back > 30:                           # somebody was here with a spray can
        a, b = -1.6, -half + 0.2
        za, zb = (float(site.h(q, back)) + 0.15 for q in (a, b))
        m.quad(SIGN.name, (a, back + 0.06, za), (b, back + 0.06, zb), (b, back + 0.06, zb + 1.45), (a, back + 0.06, za + 1.45), SIGN.uv('graffiti'), role=NOCOL)
    # the yard
    yard = back - y1
    if yard > 6:
        zy = float(site.h(-g * 4.5, back - 2.4))
        if r.random() < 0.65:
            shed(m, g * (half - 2.3), back - 2.2, float(site.h(g * 5, back - 2)), 3.2, 2.6, r.choice(PASTELS), r.choice(ROOFS), 0)
        if r.random() < 0.6 and yard > 9:
            washing_line(m, -g * 2.6, y1 + yard * 0.55, zy + 0.05, r.uniform(5, 6.2), r.uniform(-6, 6))
        elif yard > 9:                                          # a paddling pool
            zz = float(site.h(-g * 3, y1 + 6))
            disc = Point(-g * 3, y1 + 6).buffer(1.35, 6)
            m.prism('plain', disc, zz - 0.1, zz + 0.42, colour='#4f9fc9', role=NOCOL)
            m.poly('plain', disc.buffer(-0.06), zz + 0.34, '#8fdbe6', NOCOL)
        if r.random() < 0.55:
            site.prop(world, 'ho_grill', -g * 5.2, y1 + 2.2, None, r.uniform(0, 360))
        site.prop(world, r.choice(('ho_citrus', 'ho_citrus', 'ho_shade_tree', 'ho_palm_tall', 'ho_jacaranda')), -g * r.uniform(4.6, 5.6), back - r.uniform(2.6, 4.5), None,
                  r.uniform(0, 360), r.uniform(0.75, 1.05))
    for k, bin_colour in enumerate(r.sample(('green', 'blue', 'black'), 2)):
        if back > 30:
            site.prop(world, f'ho_bin_{bin_colour}', r.uniform(-6, -3) + k * 0.8, back + 0.55, None, 180 + r.uniform(-14, 14))
    for _ in range(r.randrange(2, 5)):
        x = r.uniform(x0 + 0.4, x1 - 0.4)
        if abs(x - px) > 1.1 and not p0 - 0.4 < x < p1 + 0.4:
            site.prop(world, r.choice(('ho_bush', 'ho_flowers', 'ho_agave', 'ho_bloom')), x, y0 - 0.75, None, r.uniform(0, 360), r.uniform(0.7, 1.0))
    if r.random() < 0.4:
        site.prop(world, r.choice(('ho_palm_tall', 'ho_palm_low', 'ho_jacaranda', 'ho_citrus', 'ho_agave')), -g * (half - 1.6), 2.2, None, r.uniform(0, 360), r.uniform(0.8, 1.0))
    site.register(world, '#c9a184', (x0, x1, y0, y1), wall=colour, roof=roof, z=(low - 0.5, top + (2.3 if kind == 'tall' else 0.5), top + {'mission': 0.6, 'tall': 4.0}.get(kind, 2)))
    site.mark(world, f'home.{name[3:]}', px, y0 - 0.9, f)
    site.place(world, name, m, group)


def walk_up_bar(length, units, colour, door, accent, r, stair=True, street=None):
    """Two storeys of small flats off an open gallery: x 0..length, y 0..8, the
    gallery at -y, floor at 0. street: the end ('e' or 'w') that shows itself to
    the street, with real windows, and none in the other; '' for no windows in
    either. The back's are only painted on."""
    m = Mesh()
    unit = length / units
    front, rear = [], []
    for f in (0.02, 2.92):
        for k in range(units):
            x = k * unit
            front += [(x + 1.2, f, 0.95, 2.1, r.choice(('door', 'door', 'security')), door),
                      (x + unit * 0.62, f + 0.85, 1.7, 1.2, r.choice(('slider', 'slider', 'blinds', 'lit')))]
            rear += [(x + unit * 0.3, f + 1.0, 1.3, 1.1, 'slider'), (x + unit * 0.75, f + 1.3, 0.7, 0.7, 'blinds')]
    m.box(PAVING, (length / 2, 4, -2.0), (length + 0.1, 8.1, 2.0), colour='#a89f92', faces='nsew', grade=(0.6, 1))
    ends = {k: [(y, z, 1.5, 1.25, r.choice(('slider', 'blinds', 'lit'))) for y in (2.0, 6.0) for z in (0.95, 3.85)] if k == street else
            [(4, 3.9, 1.0, 1.1, 'blinds')] if street is None else [] for k in 'ew'}
    volume(m, 0, length, 0, 8, 0, 5.75, STUCCO, colour, front, ends['e'], rear, ends['w'], roof='#c9c4b8', parapet=0.45, coping=accent,
           flat={k: 0 for k in 'new' if k != street})
    # ground walk, gallery, roof over it
    m.box(PAVING, (length / 2, -0.8, -1.2), (length, 1.6, 1.2), colour='#cdc5b6', faces='sewt', grade=(0.6, 1))
    m.box(PAVING, (length / 2, -0.8, 2.68), (length, 1.6, 0.22), colour='#d8d0c0', faces='sewtb')
    m.box('plain', (length / 2, -1.61, 2.66), (length, 0.05, 0.26), colour=accent, role=NOCOL)
    slab(m, SHINGLE, ((-0.2, -1.95, 5.35), (length + 0.2, -1.95, 5.35), (length + 0.2, 0, 5.7), (-0.2, 0, 5.7)), 0.16, '#8d8278', accent)
    for k in range(units + 1):
        x = min(max(k * unit, 0.1), length - 0.1)
        m.box('plain', (x, -1.5, 0), (0.12, 0.12, 5.4), colour=accent, faces='nsew', role=SOLID)
    sx = length - 1.4
    if stair:
        run = 0.3 * 15
        stairs(m, sx - run - 0.0, -2.25, 0.0, 2.9, 1.1, -90, colour='#cdc5b6')
        m.box(PAVING, (sx + 0.6, -2.25, 2.68), (1.2, 1.2, 0.22), colour='#cdc5b6')
        m.box('plain', (sx + 1.1, -2.75, 0), (0.12, 0.12, 2.7), colour=accent, faces='nsew')
        rail(m, [(sx - run, -2.82, 0.1), (sx, -2.82, 2.9), (sx + 1.18, -2.82, 2.9), (sx + 1.18, -1.6, 2.9)], 0.95, accent)
        rail(m, [(0, -1.56, 2.9), (sx, -1.56, 2.9)], 0.95, accent, posts=3)
    else:
        rail(m, [(0, -1.56, 2.9), (length, -1.56, 2.9)], 0.95, accent, posts=3)
    for k in range(units):
        if r.random() < 0.55:                                   # life on the gallery
            m.box(OPEN.name, (k * unit + unit * 0.62, -0.2, 2.9 + 0.35), (0.7, 0.4, 0.42), colour='#cfcfc9', faces='nsewt', role=NOCOL)
    return m


def apartments(world, site, name, group, r, width, depth, colour, accent, door, sign, mural=None):
    """A U of flats round a court that opens to the street. mural: a SIGN cell
    painted on the street end of the left arm, else that end has windows."""
    m = Mesh()
    low, high = site.span(-width / 2, width / 2, 2, depth)
    f = high + 0.14
    arm = depth - 9.6 - 2.5
    left = walk_up_bar(arm, max(2, round(arm / 6)), colour, door, accent, r, street='' if mural else 'w')
    right = walk_up_bar(arm, max(2, round(arm / 6)), colour, door, accent, r, stair=False, street='e')
    rear = walk_up_bar(width, round(width / 6.2), colour, door, accent, r, stair=False)
    # the arms' galleries face each other over the court
    m.add(left, (-width / 2 + 8, 2.5, f), 90)
    m.add(right, (width / 2 - 8, 2.5 + arm, f), -90)
    m.add(rear, (-width / 2, depth - 8, f))
    # the arms' street ends: a dark foot, a band between the floors, hoods over the windows
    deep = rgb(colour) * 0.62
    for s in (-1, 1):
        x = s * (width / 2 - 4)
        m.box('plain', (x, 2.47, f - 0.02), (8.06, 0.06, 0.6), colour=deep, faces='sewt', role=NOCOL)
        if s < 0 and mural:
            m.quad(SIGN.name, (x - 3.7, 2.46, f + 0.8), (x + 3.7, 2.46, f + 0.8), (x + 3.7, 2.46, f + 5.6), (x - 3.7, 2.46, f + 5.6), SIGN.uv(mural), role=NOCOL)
            m.box('plain', (x, 2.42, f + 0.7), (7.6, 0.12, 0.1), colour=WHITE, faces='sewt', role=NOCOL)
            m.box('plain', (x, 2.42, f + 5.6), (7.6, 0.12, 0.1), colour=WHITE, faces='sewb', role=NOCOL)
            continue
        m.box('plain', (x, 2.44, f + 2.72), (8.1, 0.14, 0.2), colour=accent, faces='sewtb', role=NOCOL)
        for e in (-2, 2):
            for z in (2.3, 5.2):
                slab(m, 'plain', ((x + e - 1.0, 1.75, f + z), (x + e + 1.0, 1.75, f + z), (x + e + 1.0, 2.5, f + z + 0.25), (x + e - 1.0, 2.5, f + z + 0.25)), 0.06, accent, accent, role=NOCOL)
        for k in range(5):                                      # a column of breeze blocks between them
            m.box('plain', (x, 2.42, f + 0.75 + k * 0.98), (0.9, 0.16, 0.86), colour=(accent, WHITE)[k % 2], faces='sewt', role=NOCOL)
            m.box('plain', (x, 2.33, f + 0.98 + k * 0.98), (0.4, 0.04, 0.4), 0, deep, NOCOL, faces='s')
    c = width / 2 - 8 - 1.6
    sheet(m, PAVING, lines(-c, c, 4), lines(0.1, depth - 9.6, 5), lambda x, y: np.where(y < 0.3, site.h(x, y) + 0.05, np.maximum(site.h(x, y) + 0.05, f - 0.12)), '#dccfb8', 0.5)
    sheet(m, GRASS, lines(-c + 3.2, c - 3.2, 4), lines(6, depth - 14, 5), lambda x, y: x * 0 + f - 0.02, LAWN, 0.3, 1.0)
    for s in (-1, 1):
        site.prop(world, 'ho_palm_tall', s * (c - 4.4), 8, f, r.uniform(0, 360))
        site.prop(world, 'ho_palm_low', s * (c - 4.4), depth - 16, f, r.uniform(0, 360))
        site.prop(world, 'ho_bench', s * (c - 2.9), (depth - 8) / 2, f - 0.1, -90 * s)
        sheet(m, GRASS, lines(*sorted((s * (c + 1.7), s * width / 2)), 4), [0.1, 2.4], lambda x, y: site.h(x, y) + 0.06, LAWN, 0, 1.0)
        for k in range(3):
            site.prop(world, ('ho_bush', 'ho_agave', 'ho_bloom')[k], s * (width / 2 - 1.5 - k * 2.2), 1.6, None, k * 50, 0.9)
    washing_line(m, 0, depth - 17, f, 6, 4)
    # the name over the way in, on two posts
    for s in (-1, 1):
        m.box(STUCCO, (s * (c - 0.5), 1.4, low - 0.5), (0.5, 0.5, 3.9 + f - low), colour=colour, faces='nsewt')
    m.box('plain', (0, 1.4, f + 2.9), (2 * c - 1, 0.18, 0.18), colour=accent, role=NOCOL)
    panel(m, SIGN, sign, 0, 1.4, f + 3.06, 5.6, 0.88, back=accent, both=True)
    for x in (-width / 2 + 3, width / 2 - 5, 1):
        site.prop(world, 'ho_aircon', x, depth - 4, f + 5.76, r.choice((0, 90)))
        site.prop(world, 'ho_dish', x + 1.6, depth - 2, f + 5.76, r.uniform(-60, 60))
    for k in range(4):
        site.prop(world, f'ho_bin_{("green", "blue", "black", "green")[k]}', -width / 2 + 9.6 + k * 0.8, 1.0, None, r.uniform(-10, 10))
    site.register(world, '#c4937a', (-width / 2, -width / 2 + 8, 2.5, depth), (width / 2 - 8, width / 2, 2.5, depth), (-width / 2, width / 2, depth - 8, depth), wall=colour, z=(low - 0.5, f + 6.1, f + 6.1))
    site.mark(world, f'home.{name[3:]}', 0, 4, f)
    site.place(world, name, m, group, World.light('#ffcf8f', 0.9, 12, (0, 6, 3.2)))


def shop(m, x0, x1, y1, f, low, high, colour, accent, front, sign, awning=None, r=None, holes_e=(), holes_w=()):
    """A one-storey shop, its glass at y = 0 of the lot, door beside the glass."""
    w = x1 - x0
    mid = (x0 + x1) / 2
    m.box(PAVING, (mid, y1 / 2, low - 0.6), (w + 0.06, y1 + 0.06, f - low + 0.6), colour='#8f877b', faces='nsew', grade=(0.6, 1))
    glass = w - 3.4
    holes = [(x0 + 0.7 + glass / 2, 0.35, glass, 2.35, front), (x1 - 1.35, 0.02, 1.05, 2.4, 'door_glass', accent)]
    volume(m, x0, x1, 0, y1, f, f + high, STUCCO, colour, holes, holes_e, [(x0 + 1.6, 0.02, 1.0, 2.1, 'door', '#8f9694'), (x1 - 2, 1.6, 1.6, 0.8, 'vent')], holes_w,
           roof='#bdb8ac', parapet=0.6, coping=accent, deep=0.22)
    for x in (x0 + 0.2, x1 - 0.2):                              # pilasters
        m.box(STUCCO, (x, -0.08, f - 0.3), (0.4, 0.2, high + 1.0), colour=colour, faces='sewt', grade=(0.8, 1), role=NOCOL)
    sw = min(w - 1.2, 7.4)
    panel(m, SIGN, sign, mid, -0.12, f + high - 0.95, sw, sw * 0.1875, back=accent)
    if awning:
        slab(m, BOARDS, ((x0 + 0.4, -1.5, f + 2.75), (x1 - 0.4, -1.5, f + 2.75), (x1 - 0.4, -0.02, f + 3.2), (x0 + 0.4, -0.02, f + 3.2)), 0.06, awning, '#f3efe4', role=NOCOL)
        m.quad(BOARDS, (x0 + 0.4, -1.5, f + 2.42), (x1 - 0.4, -1.5, f + 2.42), (x1 - 0.4, -1.5, f + 2.72), (x0 + 0.4, -1.5, f + 2.72), colour=awning, role=NOCOL)


def boulevard_shops(world):
    """The parade on Meridian Boulevard: flats and four shops, and the mural."""
    r = random.Random(41)
    site = Site(-42, -390, 270)
    m = Mesh()
    group = 'Southside/Boulevard parade'
    low, high = site.span(-39, 39, 0, 15)
    f = high + 0.04
    sheet(m, PAVING, lines(-39.5, 39.5, 6), [0.02, 0.5], lambda x, y: np.maximum(site.h(x, y) + 0.03, np.where(y > 0.3, f, -9)), '#cfc7b8', 0.3)
    x = -38.0
    for w, tall, colour, accent, front, sign, awning in (
            (13, 3.9, '#efd9b0', '#b3261e', 'store', 'market', '#c8453a'), (11, 3.6, '#dfe8e6', '#2f7fa6', 'laundry', 'laundry', None),
            (9, 4.2, '#d98f6a', '#1f2326', 'barber', 'barber', '#34424a'), (10, 3.7, '#e6dfcf', '#1f7a3f', 'store', 'pawn', '#4f8f62'),
            (9, 4.0, '#9aa5ad', '#e65a4a', 'barber', 'tattoo', None)):
        shop(m, x, x + w - 0.02, 13, f, low, tall, colour, accent, front, sign, awning, r)
        for _ in range(2):
            site.prop(world, 'ho_aircon', x + r.uniform(2, w - 2), r.uniform(4, 11), f + tall + 0.02, r.choice((0, 90)))
        if sign == 'market':                                    # crates of fruit under the awning
            for k in range(5):
                m.box(BOARDS, (x + 1.6 + k * 1.05, -0.6, f + 0.35), (0.95, 0.7, 0.22), colour='#b98a58', role=NOCOL)
                m.box(LEAF, (x + 1.6 + k * 1.05, -0.6, f + 0.55), (0.85, 0.6, 0.08), colour=('#f29a3a', '#d8433a', '#f2d24a', '#7fb04a', '#b85aa0')[k], faces='nsewt', role=NOCOL)
            m.box('plain', (x + 3.7, -0.6, f), (5.1, 0.6, 0.35), colour='#6a5a48', faces='nsew', role=NOCOL)
            for k in range(2):                                  # ice and gas bottles
                m.box('plain', (x + 8.2 + k * 1.2, -0.45, f), (1.0, 0.7, 1.7), colour=('#e9eef0', '#7f8f96')[k])
        if sign == 'barber':
            m.box('plain', (x + 0.75, -0.3, f + 1.2), (0.3, 0.3, 0.12), colour='#dfe2e2', role=NOCOL)
            m.box(SIGN.name, (x + 0.75, -0.3, f + 1.32), (0.2, 0.2, 0.0), role=NOCOL)
            for t in range(4):
                g = Mesh().quad(SIGN.name, (-0.11, -0.11, 0), (0.11, -0.11, 0), (0.11, -0.11, 0.85), (-0.11, -0.11, 0.85), SIGN.uv('pole'), role=NOCOL)
                m.add(g, (x + 0.75, -0.3, f + 1.32), 90 * t)
            m.box('plain', (x + 0.75, -0.3, f + 2.17), (0.3, 0.3, 0.14), colour='#dfe2e2', role=NOCOL)
        site.mark(world, f'shop.southside.{sign}', x + w - 1.35, -0.8, f)
        x += w
    # the last house of the row: two floors, flats over a shuttered shop, and the mural on its open side
    x1 = x + 16
    m.box(PAVING, ((x + x1) / 2, 6.5, low - 0.6), (x1 - x + 0.06, 13.06, f - low + 0.6), colour='#8f877b', faces='nsew', grade=(0.6, 1))
    upper = [(x + 2.2 + k * 2.9, 4.4, 1.2, 1.7, ('sash', 'lit', 'blinds', 'sash', 'sash')[k]) for k in range(5)]
    volume(m, x, x1, 0, 13, f, f + 7.4, STUCCO, '#c9705a', [(x + 4, 0.1, 5.4, 2.7, 'shutter'), (x + 8.6, 0.02, 1.0, 2.3, 'door', '#3a5a6a'), (x + 12.4, 0.35, 4.6, 2.35, 'store'), *upper],
           [], upper, roof='#bdb8ac', parapet=0.7, coping=WHITE, deep=0.2)
    m.box('plain', ((x + x1) / 2, -0.12, f + 3.35), (x1 - x + 0.1, 0.3, 0.3), colour=WHITE, role=NOCOL)
    for q in upper:
        m.box(PAVING, (q[0], -0.4, f + 4.15), (1.8, 0.8, 0.1), colour=WHITE, role=NOCOL)
        rail(m, [(q[0] - 0.88, -0.03, f + 4.25), (q[0] - 0.88, -0.77, f + 4.25), (q[0] + 0.88, -0.77, f + 4.25), (q[0] + 0.88, -0.03, f + 4.25)], 0.85, DARK, posts=3)
    m.quad(SIGN.name, (x1 + 0.03, 0.4, f + 0.6), (x1 + 0.03, 12.6, f + 0.6), (x1 + 0.03, 12.6, f + 6.7), (x1 + 0.03, 0.4, f + 6.7), SIGN.uv('mural_sunset'), role=NOCOL)
    x = x1
    # the small car park beside the mural
    sheet(m, PAVING, lines(x + 0.1, 39.8, 4), lines(-0.0, 15, 4), lambda a, b: site.h(a, b) + 0.04, '#a7a49e', 0)
    for k in range(4):
        m.box('plain', (x + 1.2 + k * 2.4 if x + 1.2 + k * 2.4 < 39 else 39, 9, float(site.h(x + 3, 9)) + 0.055), (0.1, 5, 0.012), colour=WHITE, faces='t', role=NOCOL)
    # alley behind the parade
    sheet(m, PAVING, lines(-39.8, 39.8, 6), [13.1, 19.4], lambda a, b: site.h(a, b) + 0.05, '#8f8b84', 0)
    for k, x in enumerate((-33, -21, -8, 6)):
        dumpster(m, x, 14.4, float(site.h(x, 14.4)) + 0.05, ('#3f6a56', '#3f5f8a')[k % 2])
    site.register(world, '#c98f70', (-38, x1 - 16, 0, 13), (x1 - 16, x1, 0, 13), wall='#d9b89a', z=(low - 0.5, f + 4.6, f + 4.6))
    site.place(world, 'ho_boulevard_parade', m, group, World.light('#ffe0a8', 1.0, 12, (-30, -2.2, 3.2)))


def dumpster(m, x, y, z, colour, turn=0.0):
    g = Mesh()
    g.box('plain', (0, 0, 0.12), (1.9, 1.15, 1.05), colour=colour, faces='nsew', grade=(0.6, 1))
    slab(g, 'plain', ((-1.0, -0.62, 1.12), (1.0, -0.62, 1.12), (1.0, 0.6, 1.36), (-1.0, 0.6, 1.36)), 0.05, '#2f3133', '#2f3133')
    for k in (-0.6, 0, 0.6):
        g.box('plain', (k, -0.6, 0.2), (0.07, 0.06, 0.9), colour=rgb(colour) * 0.8, faces='sew', role=NOCOL)
    m.add(g, (x, y, z), turn)


def drive_in(world):
    """Toni's: a glass kitchen under a big winged canopy, stalls to eat in the car."""
    site = Site(-42, -490, 270)
    m = Mesh()
    f = site.span(-39, 39, 0, 36)[1] + 0.02
    sheet(m, PAVING, lines(-39.6, 39.6, 6), lines(0.0, 37, 5), lambda x, y: np.maximum(site.h(x, y) + 0.04, np.where((np.abs(x) < 24) & (y > 5) & (y < 33), f, -9)), '#a9a59d', 0.2)
    for s in (-1, 1):                                           # ways in from the boulevard
        driveway(m, site, s * 30 - 4, s * 30 + 4, 1.5, float(site.h(s * 30, 1.5)) + 0.05, '#a9a59d')
    # the kitchen
    y0, y1, w = 13, 24, 9
    volume(m, -w, w, y0, y1, f - 0.4, f + 3.6, STUCCO, '#f6ead0',
           [(0, 1.3, 9.4, 2.35, 'kitchen'), (-7, 0.42, 1.1, 2.4, 'door_glass', '#c9281f'), (6.9, 1.3, 3.2, 2.2, 'glass')],
           [(18, 1.3, 6, 2.0, 'glass')], [(-4, 0.42, 1.0, 2.1, 'door', '#c9c6be'), (4, 1.6, 2.4, 1.0, 'vent')], [(18, 1.3, 6, 2.0, 'glass')], trim='#c9281f', deep=0.2)
    m.box('plain', (0, y0 - 0.25, f + 0.85), (10, 0.6, 0.1), colour='#dfe2e0', role=NOCOL)
    m.box(BOARDS, (0, (y0 + y1) / 2, f - 0.35), (2 * w + 0.12, y1 - y0 + 0.12, 1.05), colour='#c9281f', faces='nsew')
    # the canopy: two wings rising from the middle, a white edge, posts leaning out
    for s in (-1, 1):
        a = [(0, 7.2, f + 3.75), (s * 21, 6.2, f + 5.0), (s * 21, 30.8, f + 5.0), (0, 29.8, f + 3.75)]
        slab(m, 'plain', a if s > 0 else a[::-1], 0.38, '#efe6d2', '#c9281f', '#f3dcae')
        for y in (9.5, 27.5):
            m.tube('plain', [(s * 13.2, y, f - 0.3), (s * 15.2, y, f + 4.35)], [0.17, 0.12], 6, '#fbf6ea', SOLID, caps=False)
            m.tube('plain', [(s * 13.6, y, f - 0.3), (s * 11.4, y, f + 4.15)], [0.12, 0.09], 6, '#fbf6ea', caps=False)
        for k in range(4):                                      # stalls: menus on posts between the bays
            y = 9.4 + k * 5.6
            m.box(PAVING, (s * 15.3, y, f), (7.2, 0.35, 0.14), colour='#e9d9a8', faces='nsewt')
            m.box('plain', (s * 12.4, y, f), (0.1, 0.1, 1.2), colour=STEEL, faces='nsew', role=NOCOL)
            panel(m, SIGN, 'menu', s * 12.4, y, f + 1.15, 0.8, 1.0, 90 * s, back='#b3261e')
    panel(m, SIGN, 'burger', 0, y0 - 1.5, f + 3.95, 8.6, 2.7, back='#ffc93c', both=True)
    # picnic corner
    for x, y in ((-30, 26), (-30, 31), (-25, 28.5), (30, 27), (26, 31)):
        z = float(site.h(x, y)) + 0.05
        m.box(BOARDS, (x, y, z + 0.72), (1.8, 0.8, 0.06), colour='#c9453a', role=NOCOL)
        for s in (-1, 1):
            m.box(BOARDS, (x, y + s * 0.72, z + 0.42), (1.8, 0.3, 0.05), colour='#c9453a', role=NOCOL)
            m.box('plain', (x + s * 0.6, y, z), (0.08, 1.5, 0.72), colour='#7f8788', role=NOCOL)
        m.box('plain', (x, y, z), (1.8, 1.6, 0.74), role=COL)
        site.prop(world, 'ho_parasol', x, y, z)
    # the sign on the boulevard
    z = float(site.h(-12, 2.4))
    for x in (-13.6, -10.4):
        m.box('plain', (x, 2.4, z - 0.6), (0.35, 0.35, 8.6), colour='#fbf6ea', faces='nsew')
    panel(m, SIGN, 'burger', -12, 2.4, z + 5.0, 7.0, 2.19, thick=0.5, back='#ffc93c', turn=90, both=True)
    panel(m, SIGN, 'burger_round', -12, 2.4, z + 7.4, 3.0, 3.0, thick=0.5, back='#ffc93c', turn=90, both=True)
    for x in (-39, 39):
        planks(m, [(x, 6, float(site.h(x, 6))), (x, 21, float(site.h(x, 21))), (x, 37, float(site.h(x, 37)))], 1.8, '#c9b592')
    planks(m, [(x, 37, float(site.h(x, 37))) for x in (-39, -13, 13, 39)], 1.8, '#c9b592')
    for k, x in enumerate((-37, -20, -6, 8, 20, 37)):
        site.prop(world, ('ho_palm_tall', 'ho_agave')[k % 2], x, 3.0, None, k * 70)
    for x in (-3, 4):
        site.prop(world, 'ho_aircon', x, 22, f + 3.62)
    dumpster(m, 8, 34, float(site.h(8, 34)) + 0.05, '#3f6a56', 180)
    site.register(world, '#d9604a', (-w, w, y0, y1), wall='#f6ead0', roof='#efe6d2', z=(f - 0.5, f + 3.6, f + 5))
    site.mark(world, 'shop.southside.burger', 0, y0 - 1.4, f, 90)
    site.place(world, 'ho_drive_in', m, 'Southside/Tonis drive-in', World.light('#ffe0a0', 1.4, 12, (0, 8, 3.4)))


def church(world):
    """Grace on Willow: a white mission church with an open bell gable and tower."""
    site = Site(262, -330.5, 0)
    m = Mesh()
    low, high = site.span(-21, 21, 0, 42)
    f = high + 0.55
    cream = '#f6efe0'
    m.box(PAVING, (0, 24, low - 0.6), (15, 30, f - low + 0.6), colour='#a99f90', faces='nsewt', grade=(0.6, 1))
    side = [(12.5 + 4.6 * k, 1.6, 1.0, 3.0, 'stained') for k in range(6)]
    # nave
    volume(m, -6.5, 6.5, 10, 38, f, f + 6.2, STUCCO, cream, [], side, [(0, 2.6, 1.4, 3.0, 'stained')], side, deep=0.35, sides='enw')
    gable(m, -6.5, 6.5, 10.4, 38, f + 6.2, 3.4, 0.55, 'y', TILE, '#ffffff', STUCCO, cream, vent=False)
    for k in range(7):                                          # buttresses between the windows
        for s in (-1, 1):
            m.box(STUCCO, (s * 6.8, 10.3 + 4.6 * k, low - 0.4), (0.7, 0.6, f - low + 4.6), colour=cream, faces='nsewt', grade=(0.75, 1))
    # the front: a tall stepped gable wall
    facade(m, STUCCO, (-7.2, 9.6), (7.2, 9.6), f - 0.8, f + 7.0, [(7.2, 0.82, 2.3, 3.3, 'door', '#9c5f3c'), (7.2, 5.1, 1.8, 2.0, 'stained')], cream, '#d9b98a', 0.45)
    for half, z0, z1 in ((7.2, 7.0, 7.6), (4.7, 7.6, 9.6), (2.4, 9.6, 11.6)):
        m.box(STUCCO, (0, 9.95, f + z0), (2 * half, 0.7, z1 - z0), colour=cream, faces='nsewt')
        m.box('plain', (0, 9.95, f + z1), (2 * half + 0.3, 0.95, 0.16), colour='#d9b98a', role=NOCOL)
    m.box(STUCCO, (0, 9.95, f), (14.4, 0.68, 7.0), colour=cream, faces='new')
    m.box('plain', (0, 9.95, f + 11.7), (0.16, 0.16, 2.1), colour='#5a4632', role=NOCOL)
    m.box('plain', (0, 9.95, f + 13.0), (1.2, 0.16, 0.16), colour='#5a4632', role=NOCOL)
    m.box('plain', (0, 9.55, f + 9.9), (1.2, 0.1, 1.3), colour='#4a4038', role=NOCOL)
    m.tube('plain', [(0, 9.45, f + 10.9), (0, 9.45, f + 10.6), (0, 9.45, f + 10.15)], [0.12, 0.3, 0.42], 8, '#c9a04a')
    # tower
    tx, ty, tw = 10.2, 13.4, 2.6
    m.box(STUCCO, (tx, ty, low - 0.6), (2 * tw, 2 * tw, f - low + 11.6), colour=cream, faces='nsew', grade=(0.72, 1))
    m.box('plain', (tx, ty, f + 10.9), (2 * tw + 0.5, 2 * tw + 0.5, 0.3), colour='#d9b98a')
    for sx in (-1, 1):
        for sy in (-1, 1):
            m.box(STUCCO, (tx + sx * 1.95, ty + sy * 1.95, f + 11.2), (1.1, 1.1, 3.2), colour=cream, faces='nsew')
    m.box('plain', (tx, ty, f + 11.2), (3.6, 3.6, 0.04), colour='#8a7f70', faces='t')
    m.box('plain', (tx, ty, f + 14.4), (2 * tw + 0.4, 2 * tw + 0.4, 0.3), colour='#d9b98a')
    hip(m, tx - tw, tx + tw - 0.01, ty - tw, ty + tw, f + 14.7, 2.0, 0.35, TILE, '#ffffff')
    m.tube('plain', [(tx, ty, f + 13.6), (tx, ty, f + 13.2), (tx, ty, f + 12.4)], [0.2, 0.55, 0.75], 10, '#c9a04a')
    for t in range(4):
        g = Mesh()
        facade(g, STUCCO, (-0.8, -tw - 0.04), (0.8, -tw - 0.04), 0, 2.6, [(0.8, 0.3, 0.8, 2.0, 'stained')], cream, '#d9b98a', 0.03)
        m.add(g, (tx, ty, f + 6.5), 90 * t)
    # steps, forecourt, garden
    stairs(m, 0, 9.6 - 2.2 - 0.3 * math.ceil((f - float(site.h(0, 6))) / 0.19), float(site.h(0, 6)) + 0.03, f - 0.02, 6.4, colour='#d9cdb8')
    m.box(PAVING, (0, 8.5, low - 0.4), (6.4, 2.2, f - low + 0.38), colour='#d9cdb8', faces='sewt')
    sheet(m, PAVING, lines(-3.2, 3.2, 4), lines(0.05, 7.4, 3), lambda x, y: site.h(x, y) + 0.05, '#dccfb8', 0)
    for s in (-1, 1):
        sheet(m, GRASS, lines(*sorted((s * 3.2, s * 21.5)), 5), lines(0.1, 9.2, 4), lambda x, y: site.h(x, y) + 0.05, LAWN, 0, 1.0)
        hedge(m, (s * 3.7, 0.9), (s * 3.7, 6.6), lambda x, y: float(site.h(x, y)), 0.7, 0.6, 5)
        for k in range(3):
            site.prop(world, 'ho_cypress', s * (9.5 + k * 4.2), 3.4, None, k * 40, 0.85)
        site.prop(world, 'ho_bloom', s * 5.4, 8.6, None, 0, 1.2)
    sheet(m, PAVING, lines(7, 21.5, 5), lines(17, 43, 5), lambda x, y: site.h(x, y) + 0.05, '#b5b0a6', 0)
    sheet(m, GRASS, lines(-21.5, -7, 5), lines(9.2, 43, 5), lambda x, y: site.h(x, y) + 0.05, DRY_LAWN, 0, 1.0)
    for k in range(4):
        site.prop(world, 'ho_olive', -14 - (k % 2) * 3, 15 + 7 * k, None, k * 77, 0.9)
        site.prop(world, 'ho_bench', -10.5, 14 + 7 * k, None, 90)
    panel(m, SIGN, 'church', -12, 1.2, float(site.h(-12, 1.2)) + 0.6, 6.4, 0.8, back='#4a3a2c')
    m.box(PAVING, (-12, 1.2, low - 0.4), (6.8, 0.5, float(site.h(-12, 1.2)) - low + 1.0), colour='#d9cdb8', faces='nsewt')
    site.register(world, '#e6d6ba', (-7.2, 7.2, 9.6, 38), (tx - tw, tx + tw, ty - tw, ty + tw), wall=cream, roof='#c98a68', z=(low - 0.5, f + 6.8, f + 9.6))
    site.mark(world, 'place.church', 0, 7.6, f)
    site.place(world, 'ho_church', m, 'Southside/Grace on Willow', World.light('#ffd9a0', 1.0, 12, (0, 7, 4)))


def ball_court(world):
    """The neighbourhood's living room: a painted court, bleachers, the wall."""
    x, y, w, d, turn = P.LOTS['ballcourt']
    site = Site(x, y, turn)
    m = Mesh()
    hw, hd = w / 2, d / 2
    z = 0.05
    m.poly(PAVING, box(-hw, -hd, hw, hd).difference(box(-31, -14, 31, 14)), z, '#b9b4aa', cell=25)
    # playing surfaces: a full court and a half court beside it
    cx = -11.0
    outer, inner = '#2f7f94', '#d9764a'

    def flat(shape, lift, colour):
        m.poly(STUCCO, shape, z + lift, colour, NOCOL)

    def stroke(line, wide=0.09, lift=0.075):
        m.poly('plain', LineString(line).buffer(wide / 2, cap_style='flat', quad_segs=2), z + lift, '#f4f0e4', NOCOL)
    m.poly(STUCCO, box(-31, -14, 31, 14), z, outer, cell=16)
    flat(box(cx - 14, -7.5, cx + 14, 7.5), 0.025, inner)
    stroke([(cx - 14, -7.5), (cx + 14, -7.5), (cx + 14, 7.5), (cx - 14, 7.5), (cx - 14, -7.5)])
    stroke([(cx, -7.5), (cx, 7.5)])
    ring = [(cx + 1.8 * math.cos(t), 1.8 * math.sin(t)) for t in np.linspace(0, math.tau, 25)]
    stroke(ring)
    m.quad(OPEN.name, (cx - 2.5, -2.5, z + 0.05), (cx + 2.5, -2.5, z + 0.05), (cx + 2.5, 2.5, z + 0.05), (cx - 2.5, 2.5, z + 0.05), OPEN.uv('court'), role=NOCOL)

    def hoop(bx, by, turn):
        """Backboard at local +x of the hoop's own frame, playing side -x."""
        g = Mesh()
        key = box(-5.8, -2.45, 0, 2.45)
        g.poly(STUCCO, key, 0.05, outer, NOCOL)
        for path in ([(0, -2.45), (-5.8, -2.45), (-5.8, 2.45), (0, 2.45)], [(-5.8 - 1.8 * math.sin(t), 1.8 * math.cos(t)) for t in np.linspace(0, math.pi, 13)],
                     [(0, -6.6), (-3, -6.6), *[(-1.575 - 6.75 * math.cos(t), 6.75 * math.sin(t)) for t in np.linspace(-1.35, 1.35, 21)], (-3, 6.6), (0, 6.6)]):
            g.poly('plain', LineString(path).buffer(0.045, cap_style='flat', quad_segs=2), 0.075, '#f4f0e4', NOCOL)
        g.tube('plain', [(1.3, 0, -0.3), (1.3, 0, 2.7), (0.2, 0, 3.35), (-1.1, 0, 3.4)], [0.13, 0.12, 0.09, 0.06], 6, '#3a4a58', SOLID)
        g.box('plain', (-1.2, 0, 2.9), (0.05, 1.8, 1.05), colour='#f6f4ee')
        for by0, by1, bz0, bz1 in ((-0.3, 0.3, 3.0, 3.05), (-0.3, 0.3, 3.45, 3.5), (-0.3, -0.25, 3.0, 3.5), (0.25, 0.3, 3.0, 3.5), (-0.9, 0.9, 2.9, 2.96), (-0.9, 0.9, 3.89, 3.95)):
            g.quad('plain', (-1.232, by1, bz0), (-1.232, by0, bz0), (-1.232, by0, bz1), (-1.232, by1, bz1), colour='#c9352c', role=NOCOL)
        rim = [(-1.5 + 0.23 * math.cos(t), 0.23 * math.sin(t), 3.05) for t in np.linspace(0, math.tau, 11)]
        g.tube('plain', rim, 0.018, 4, '#e8642a', caps=False)
        for a, b in zip(rim[::2], rim[2::2]):
            pa, pb = np.array(a), np.array(b)
            mid = np.array([-1.5, 0, 0])
            g.quad(CUT.name, mid + (pa - mid) * (0.6, 0.6, 0) + (0, 0, 2.62), mid + (pb - mid) * (0.6, 0.6, 0) + (0, 0, 2.62), pb, pa, CUT.uv('net'), role=NOCOL)
        m.add(g, (bx, by, z), turn)
    hoop(cx + 14, 0, 0)
    hoop(cx - 14, 0, 180)
    flat(box(8.5, -7.5, 26, 7.5), 0.025, '#e2a94c')             # the half court: play goes north-south
    stroke([(8.5, -7.5), (26, -7.5), (26, 7.5), (8.5, 7.5), (8.5, -7.5)])
    hoop(17.25, 7.5, 90)
    # fence with openings at two corners and in the middle of the south side
    for path in ([(-31, -14), (-4, -14)], [(4, -14), (31, -14)], [(31, -14), (31, 9)], [(-31, 14), (31, 14)], [(-31, 14), (-31, -9)]):
        rail(m, [(*q, z) for q in path], 4.0, '#7f9a9a', 'chain', 3.4)
    # bleachers on the north side, five rows, open under the boards
    for k in range(5):
        by, bz = 16.2 + k * 0.85, z + 0.42 + k * 0.42
        m.box(BOARDS, (-11, by, bz), (24, 0.42, 0.07), colour='#c9a06a')
        m.box(BOARDS, (-11, by - 0.42, bz - 0.36), (24, 0.42, 0.06), colour='#a9a59d')
        m.box('plain', (-11, by - 0.62, bz - 0.36), (24, 0.03, 0.4), colour='#5f6b70', faces='ns', role=NOCOL)
    for x in np.linspace(-22.9, 0.9, 6):
        m.tris('plain', [(x, 15.4, z), (x, 20, z), (x, 20, z + 2.1), (x, 15.4, z), (x, 20, z + 2.1), (x, 15.4, z + 0.3)], np.zeros((6, 2)), '#56646a', NOCOL)
    rail(m, [(-23, 20.1, z + 2.15), (1, 20.1, z + 2.15)], 1.0, '#56646a')
    # the wall: writers have had it for years
    m.box(PAVING, (0, 31, -0.5), (64, 0.5, 4.6), colour='#c9c2b4', faces='nsewt', grade=(0.75, 1))
    for k, cell in enumerate(('graffiti', 'mural_bloom', 'graffiti', 'dinghy')):
        a, b = ((-31, -16), (-15, -7), (-6, 9), (12, 17.2))[k]
        m.quad(SIGN.name, (a, 30.73, z + 0.12), (b, 30.73, z + 0.12), (b, 30.73, z + 3.9), (a, 30.73, z + 3.9), SIGN.uv(cell), role=NOCOL)
    # a pull-up frame, tables, a drinking fountain, trees
    for k in range(4):
        m.tube('plain', [(22 + k * 2, 21, -0.3), (22 + k * 2, 21, 2.5 - 0.35 * (k % 2))], 0.05, 5, '#d8b23a', SOLID)
    m.tube('plain', [(22, 21, 2.45), (28, 21, 2.45)], 0.03, 5, '#d8b23a')
    m.tube('plain', [(22, 21, 2.1), (28, 21, 2.1)], 0.03, 5, '#d8b23a')
    m.poly(LEAF, box(20, 18.5, 30, 24), z + 0.03, '#d8b98a', NOCOL)
    for sx, sy in ((-42, -20), (-42, 4), (-41, 24), (40, -24), (41, 0), (40, 24)):
        site_z = z
        m.box(PAVING, (sx, sy, 0), (3.2, 3.2, 0.45), colour='#d9cdb8', faces='nsewt')
        m.box(LEAF, (sx, sy, 0.45), (2.7, 2.7, 0.06), colour='#8a7a5a', faces='t', role=NOCOL)
        site.prop(world, ('ho_shade_tree', 'ho_jacaranda', 'ho_palm_tall')[int(abs(sx + sy)) % 3], sx, sy, site_z + 0.4, sx * 7)
    for bx, by, t in ((-34, -6, 90), (-34, 6, 90), (34, -4, -90), (34, 6, -90), (-10, -17, 0), (10, -17, 0)):
        site.prop(world, 'ho_bench', bx, by, z, t)
    for k in range(3):
        site.prop(world, ('ho_bin_green', 'ho_bin_blue', 'ho_bin_black')[k], 5 + k * 0.8, 15.4, z, k * 9)
    for sx in (-33, 11, 33):                                    # floodlights
        for sy in (-15.5, 15.5):
            if sx == 11 and sy < 0:
                continue
            m.tube('plain', [(sx, sy, -0.4), (sx, sy, 8.2)], [0.13, 0.08], 6, '#4a565c', SOLID)
            m.box('plain', (sx, sy, 8.1), (1.5, 0.3, 0.45), colour='#fff6da', role=NOCOL)
    site.mark(world, 'place.ballcourt', cx, 0, z)
    site.place(world, 'ho_ball_court', m, 'Southside/Ball court')
    for sx in (-25, 3, 28):
        world.place(world.model(f'ho_court_lamp_{sx + 25}', Mesh().box('plain', (0, 0, 0), (0.3, 0.3, 0.1), colour='#fff6da', role=NOCOL)),
                    (*site.out(sx, 13.6), site.z + 7.9), group='Southside/Ball court', light=World.light('#fff0d0', 1.6, 12, (0, -4, -1)))


def alley(world, name, x0, x1, y, wide=5.0):
    """The lane behind the houses, with its poles and wires."""
    m = Mesh()
    site = Site((x0 + x1) / 2, y, 0)
    half = (x1 - x0) / 2
    sheet(m, PAVING, lines(-half, half, 6), [-wide / 2, 0, wide / 2], lambda a, b: site.h(a, b) + 0.05 - 0.05 * (np.abs(b) < 1), '#98938a', 0)
    r = random.Random(name)
    tops = []
    for k in range(4):
        px = -half + 8 + k * (2 * half - 16) / 3
        z = float(site.h(px, wide / 2 - 0.4))
        m.tube('plain', [(px, wide / 2 - 0.4, z - 0.5), (px, wide / 2 - 0.4, z + 8.6)], [0.16, 0.11], 6, '#7d6a54', SOLID, caps=False)
        m.box('plain', (px, wide / 2 - 0.4, z + 7.9), (0.12, 2.0, 0.12), colour='#7d6a54', role=NOCOL)
        if k % 2:
            m.box('plain', (px + 0.3, wide / 2 - 0.4, z + 6.4), (0.45, 0.45, 0.9), colour='#8d9698', role=NOCOL)
        tops.append((px, z + 8.05))
    for (a, za), (b, zb) in zip(tops, tops[1:]):
        for off in (-0.9, 0.9):
            line = [(a + (b - a) * t, wide / 2 - 0.4 + off, za + (zb - za) * t - 3.2 * t * (1 - t)) for t in np.linspace(0, 1, 6)]
            for p, q in zip(line, line[1:]):
                m.quad('plain', p, q, (q[0], q[1], q[2] + 0.035), (p[0], p[1], p[2] + 0.035), colour='#2b2b2b', role=NOCOL)
    for k in range(3):
        px = r.uniform(-half + 6, half - 6)
        dumpster(m, px, -wide / 2 + 0.9, float(site.h(px, 0)) + 0.05, r.choice(('#3f6a56', '#3f5f8a', '#7a5a3c')), 180)
        px += r.choice((-2.6, 2.6))                             # boxes and an old mattress
        z = float(site.h(px, 0)) + 0.05
        m.box('plain', (px, -wide / 2 + 0.5, z), (0.7, 0.5, 0.5), r.uniform(-20, 20), '#b48a5a', NOCOL)
        m.box('plain', (px + 0.5, -wide / 2 + 0.6, z), (0.5, 0.5, 0.35), r.uniform(-20, 20), '#a37c50', NOCOL)
    site.place(world, name, m, 'Southside/Alleys')


def southside(world):
    count = [0]

    def row(x, y, turn, houses, group, back=35.5, width=15.0):
        """Bungalows side by side; x, y: the middle of the row's front line."""
        base = Site(x, y, turn)
        for k in range(houses):
            count[0] += 1
            site = Site(*base.out((k - (houses - 1) / 2) * width, 0), turn)
            bungalow(world, site, f'ho_southside_{count[0]:02}', group, random.Random(1000 + count[0]), count[0], back, width)
    row(160, -330.5, 0, 8, 'Southside/Willow north', 38)
    row(323, -330.5, 0, 5, 'Southside/Willow north', 38)
    row(33.5, -330.5, 0, 6, 'Southside/Willow north', 38)
    row(489, -330.5, 0, 2, 'Southside/Willow north', 38)
    row(160, -349.5, 180, 8, 'Southside/Willow south')
    row(160, -430.5, 0, 8, 'Southside/Cypress north')
    row(80.5, -390, 90, 5, 'Southside/Union Street', 25, 16)
    row(239.5, -390, 270, 5, 'Southside/Kestrel Street', 24, 16)
    row(360.5, -390, 90, 5, 'Southside/Foundry Street', 24, 16)
    row(443, -430.5, 0, 8, 'Southside/Cypress north')
    row(41, -449.5, 180, 5, 'Southside/Cypress south')
    row(41, -530.5, 0, 5, 'Southside/Dockside')
    row(300, -449.5, 180, 8, 'Southside/Cypress south')
    row(300, -530.5, 0, 8, 'Southside/Dockside')
    row(443, -449.5, 180, 8, 'Southside/Cypress south')
    for k, (x, y, turn, colour, accent, door, *signs) in enumerate((
            (421, -330.5, 0, '#e9b98f', '#1f7f7a', '#3f8f8a', 'cypress'), (420, -349.5, 180, '#f0dcae', '#c9553a', '#d9663f', 'palmetto', 'mural_bloom'),
            (471, -349.5, 180, '#a9c9c4', '#efe6d0', '#e3a13a', 'cypress'), (420, -530.5, 0, '#e6cfc0', '#3f6a8a', '#4a6a9c', 'palmetto', 'mural_sunset'),
            (471, -530.5, 0, '#dcd8a8', '#a94a3a', '#c4483c', 'cypress'))):
        apartments(world, Site(x, y, turn), f'ho_flats_{k + 1}', 'Southside/Apartment courts', random.Random(70 + k), 46 if k else 60, 37.5, colour, accent, door, *signs)
    boulevard_shops(world)
    drive_in(world)
    church(world)
    ball_court(world)
    for k, (x0, x1, y) in enumerate(((99.5, 220.5, -390), (380, 506.5, -390), (3, 80, -490), (239.5, 360.5, -490), (380, 506.5, -490))):
        alley(world, f'ho_alley_{k + 1}', x0, x1, y)
    for k, (x0, x1) in enumerate(((-12, 80), (100, 220), (284, 360), (380, 506))):
        alley(world, f'ho_freeway_lane_{k + 1}', x0, x1, -289.0, 6.0)


# --- Along the hill roads --------------------------------------------------------------------

def roadside(name, along, side):
    """A site on the edge of a road, `along` metres from its start; side 1: on
    the left of the way it is drawn, -1: on the right."""
    q = next(q for q in P.ROADS if q['name'] == name)
    c = P.curve(q['points'], 2.0)[:, :2]
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(c, axis=0).T))]

    def at(d):
        return np.array([np.interp(d, run, c[:, 0]), np.interp(d, run, c[:, 1])])
    a, b = at(along - 5), at(along + 5)
    t = math.atan2(*(b - a)[::-1])
    wide, walk, _ = P.CLASSES[q['kind']]
    p = at(along) + np.array([-math.sin(t), math.cos(t)]) * side * (wide / 2 + walk + 0.3)
    return Site(*p, math.degrees(t) + (0 if side > 0 else 180))


def road_length(name):
    q = next(q for q in P.ROADS if q['name'] == name)
    return LineString(P.curve(q['points'], 2.0)[:, :2]).length


# --- Vista Heights ---------------------------------------------------------------------------

FAMILY = [  # wall material, wall colours, roof material, roof colours, shutters
    (BOARDS, ['#f1ece0', '#a9c6d6', '#efd79a', '#a8c19a', '#d9a590', '#8fa7b8', '#c8b79a'], SHINGLE, ['#7f8288', '#8d7f72', '#6f7a78'], True),
    (STUCCO, ['#f3dcae', '#ecc090', '#f1e6cf', '#e8b08c', '#e3a27e', '#f0d2b4'], TILE, ['#ffffff', '#f4e4d8'], False),
    (STUCCO, ['#dcd2be', '#b7cabf', '#e6cfa2', '#c9b6a4', '#a9b8bd'], SHINGLE, ['#8a8078', '#6d7176', '#94745f'], False),
]


def dress_house(world, m, site, r, g, half, house, garage, px, bay, tall, wall, colour, trim, roof, holes):
    """What makes a house lived in: mouldings and a stone foot, a chimney, lamps,
    fences between the neighbours, and the things people leave on the drive."""
    x0, x1, y0, y1, f, low = house
    gx0, gx1, gy0, gy1, fg, glow = garage
    cx, cy, w, d = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
    stone = r.choice(('#b98a72', '#b3a48e', '#a7a096', '#c4a888'))
    outer = -g                                                  # the side away from the garage
    ox = x0 if g > 0 else x1
    if tall > 4:                                                # a moulding between the floors
        m.box('plain', (cx, cy, f + 2.86), (w + 0.14, d + 0.14, 0.2), colour=trim, faces='nsewtb', role=NOCOL)
    if wall == BOARDS:                                          # corner boards
        for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)):
            m.box('plain', (x, y, f), (0.24, 0.24, tall), colour=trim, faces='nsew', role=NOCOL)
        for x in (gx0, gx1):
            m.box('plain', (x, gy0, fg), (0.24, 0.24, 2.9), colour=trim, faces='sew', role=NOCOL)
    else:                                                       # a stone foot, as high as the window sills
        edges = sorted([x0, x1, *(e for q in holes if q[1] < 0.5 for e in (q[0] - q[2] / 2 - 0.15, q[0] + q[2] / 2 + 0.15))])
        for a, b in zip(edges[::2], edges[1::2]):
            m.box(PAVING, ((a + b) / 2, y0 - 0.02, f - 0.1), (b - a, 0.12, 0.76), colour=stone, faces='sewt', role=NOCOL, grade=(0.75, 1))
        m.box(PAVING, (ox + outer * 0.02, cy, f - 0.1), (0.12, d, 0.76), colour=stone, faces='nsewt', role=NOCOL, grade=(0.75, 1))
        m.box(PAVING, (gx1 if g > 0 else gx0, (gy0 + gy1) / 2, fg - 0.1), (0.12, gy1 - gy0, 0.76), colour=stone, faces='nsewt', role=NOCOL, grade=(0.75, 1))
    if r.random() < 0.65:                                       # a chimney breast on the outer wall
        top = f + tall + r.uniform(2.3, 2.9)
        m.box(PAVING, (ox + outer * 0.3, cy, low - 0.6), (0.66, 1.7, f + 2.4 - low + 0.6), colour=stone, faces='nsewt', grade=(0.65, 1))
        m.box(PAVING, (ox + outer * 0.24, cy, f + 2.4), (0.54, 1.05, top - f - 2.4), colour=stone, faces='nsewt')
        m.box('plain', (ox + outer * 0.24, cy, top), (0.72, 1.25, 0.12), colour=trim, role=NOCOL)
        m.box('plain', (ox + outer * 0.24, cy, top + 0.12), (0.3, 0.6, 0.25), colour='#7a4a38', faces='nsewt', role=NOCOL)
    elif tall > 4:                                              # or a climbing plant
        m.quad(CUT.name, (ox + outer * 0.09, cy - 1.6, f - 0.2), (ox + outer * 0.09, cy + 1.6, f - 0.2), (ox + outer * 0.09, cy + 1.6, f + 3.4), (ox + outer * 0.09, cy - 1.6, f + 3.4),
               CUT.uv('bloom' if r.random() < 0.5 else 'leaves'), role=NOCOL)
    for x, y, z in ((px + 0.85, y0 - 0.1, f + 1.75), (gx0 + 0.4, gy0 - 0.1, fg + 1.8), (gx1 - 0.4, gy0 - 0.1, fg + 1.8)):
        m.box('plain', (x, y, z), (0.16, 0.16, 0.32), colour='#fff0cc', faces='sewtb', role=NOCOL)
        m.box('plain', (x, y, z + 0.32), (0.22, 0.24, 0.05), colour=DARK, role=NOCOL)

    def ground(points):
        return [(x, y, float(site.h(x, y)) + 0.02) for x, y in points]
    # from the garage to the lot's edge a fence; on the other side one with a gate
    tone = r.choice(('#c9b592', '#b08a62', '#e4dfd2', '#a9b3a6'))
    edge = g * (half - 0.15)
    if r.random() < 0.8:
        a = gx1 if g > 0 else gx0
        planks(m, ground([(a, gy1 - 1.0), (edge, gy1 - 1.0)] if g > 0 else [(edge, gy1 - 1.0), (a, gy1 - 1.0)]), 1.75, tone)
        planks(m, ground([(edge, y) for y in (gy1 - 1.0, (gy1 + y1 + 5) / 2, y1 + 5)]), 1.75, tone)
        a, b = sorted((ox, outer * (half - 0.15)))
        if b - a > 0.8:
            planks(m, ground([(a, y0 + 3), (b, y0 + 3)]), 1.75, tone)
    front = r.random()
    drive = gx0 if g > 0 else gx1
    for a, b in ((-half + 0.2, px - 0.9), (px + 0.9, half - 0.2)):                      # along the pavement
        a, b = (a, min(b, drive - 0.3)) if g > 0 else (max(a, drive + 0.3), b)
        if b - a < 1.2:
            continue
        if front < 0.28:
            rail(m, ground([(a, 0.3), ((a + b) / 2, 0.3), (b, 0.3)]), 0.85, '#f4f0e6', posts=3)
        elif front < 0.5:
            hedge(m, (a, 0.6), (b, 0.6), lambda x, y: float(site.h(x, y)), 0.8, 0.7, r.randrange(99))
        elif front < 0.68:
            z0, z1 = site.span(a, b, 0.2, 0.5)
            m.box(PAVING, ((a + b) / 2, 0.35, z0 - 0.5), (b - a, 0.35, z1 - z0 + 1.0), colour=stone, faces='nsewt', grade=(0.7, 1))
    mid = (gx0 + gx1) / 2
    slope = (fg - float(site.h(mid, 0))) / gy0
    for k, bin_colour in enumerate(r.sample(('green', 'blue', 'black'), 2)):
        site.prop(world, f'ho_bin_{bin_colour}', (gx1 + 0.45 if g > 0 else gx0 - 0.45), gy0 + 0.7 + k * 0.75, None, 90 * g)
    kind = r.random()
    if kind < 0.35:
        site.prop(world, 'ho_hoop', gx0 - 0.1 if g > 0 else gx1 + 0.1, gy0 - 2.2, None, -90 * g)
    elif kind < 0.72 and abs(slope) < 0.07:
        site.prop(world, r.choice(('ho_covered_car', 'ho_camper', 'ho_boat_trailer')), mid + 1.2 * g, gy0 - 3.4, fg + 0.03 - slope * 3.2, r.uniform(-3, 3))


def family_house(world, site, name, group, r, width=24.0):
    """A house with a garage, a front lawn that follows the slope, and behind it
    whatever the hill allows: a pool terrace, a lawn, or the hill itself."""
    m = Mesh()
    g, half = r.choice((-1, 1)), width / 2
    wall, colours, roof_mat, roofs, shutters = r.choice(FAMILY)
    colour, roof, door = r.choice(colours), r.choice(roofs), r.choice(DOORS)
    y0, depth = 7.6, r.uniform(9.6, 11)
    y1 = y0 + depth
    gx0, gx1 = sorted((g * (half - 1.2), g * (half - 7.6)))     # garage
    x0, x1 = sorted((g * (half - 7.6), -g * (half - 1.6 - r.uniform(0, 1.6))))
    low, high = site.span(x0, x1, y0, y1)
    front = site.span(x0, x1, y0 - 0.5, y0 + 0.5)[1]
    f = front + 0.3
    fg = max(site.span(gx0, gx1, y0 - 1.6, y0)[1] + 0.12, min(f, float(site.h((gx0 + gx1) / 2, 0)) + 0.4))
    behind = site.h(np.linspace(x0, x1, 5), np.full(5, y1 + 1.0))
    uphill, fall = float(behind.max()) > f + 1.0, f - float(site.h((x0 + x1) / 2, y1 + 8))
    two = uphill or r.random() < 0.55
    tall = 5.7 if two else 3.0
    trim = WHITE if colour not in ('#f1ece0', '#f1ead9') else '#8a9a94'

    def free(x, y, z):
        return float(site.h(x, y)) < f + z - 0.3
    windows = ('sash', 'blinds', 'sash', 'blinds', 'sash', 'lit') if wall == BOARDS else ('slider', 'blinds', 'sash')
    px = x0 + (x1 - x0) * (0.32 if g > 0 else 0.68)
    s_holes = [(px, 0.02, 1.05, 2.15, r.choice(('door', 'door_glass')), door)]
    bay = x0 + x1 - px
    s_holes.append((bay, 0.75, 2.3, 1.45, 'slider' if wall == STUCCO else windows[0]))
    if two:
        s_holes += [(x, 3.75, 1.15, 1.35, r.choice(windows)) for x in (x0 + 1.7, px, bay - 0.8, bay + 0.9) if x0 + 1 < x < x1 - 1]
    s_holes = [q for i, q in enumerate(s_holes) if not any(abs(q[0] - p[0]) < (q[2] + p[2]) / 2 + 0.15 and abs(q[1] - p[1]) < 1.5 for p in s_holes[:i])]
    sides = {}
    for key, x, out in (('w', x0, x0 - 0.4), ('e', x1, x1 + 0.4)):
        hidden = (key == 'e') == (g > 0)
        sides[key] = [(y, z, 1.1, 1.25, r.choice(windows)) for y in (y0 + 1.7, y1 - 1.7) for z in ((0.95, 3.75) if two else (0.95,))
                      if free(out, y, z) and not (hidden and z < 3 and y < y0 + 7)]
        if two and hidden and free(out, y0 + depth / 2, 4.0):   # a bathroom over the garage
            sides[key].append(((y0 + y1) / 2, 4.05, 0.8, 0.8, 'blinds'))
    cx = (x0 + x1) / 2
    n_holes = [(cx - 1.6, 0.03, 2.6, 2.2, 'patio_door')] if free(cx - 1.6, y1 + 0.5, 0.6) else []
    n_holes += [(cx + 2.6, z, 1.5, 1.2, 'slider') for z in ((0.95, 3.75) if two else (0.95,)) if free(cx + 2.6, y1 + 0.5, z)]
    n_holes += [(cx - 2.2, 3.75, 1.2, 1.2, 'blinds')] if two and free(cx - 2.2, y1 + 0.5, 3.75) else []
    m.box(PAVING, (cx, (y0 + y1) / 2, low - 0.8), (x1 - x0 + 0.08, depth + 0.08, f - low + 0.8), colour='#b5a896', faces='nsew', grade=(0.62, 1))
    volume(m, x0, x1, y0, y1, f, f + tall, wall, colour, s_holes, sides['e'], n_holes, sides['w'], trim, flat={'n': 3})
    if shutters:
        for q in s_holes[1:]:
            for s in (-1, 1):
                if q[2] < 2:
                    m.box('plain', (q[0] + s * (q[2] / 2 + 0.34), y0 - 0.04, f + q[1]), (0.36, 0.06, q[3]), colour=door, faces='sew', role=NOCOL)
    if fall > 3.2:                                              # rooms under the house on the valley side
        facade(m, PAVING, (x1, y1 + 0.06), (x0, y1 + 0.06), f - 2.9, f - 0.25, [((x1 - x0) / 2 - 2.5, 0.05, 2.6, 2.2, 'patio_door'), ((x1 - x0) / 2 + 2.5, 0.8, 1.8, 1.2, 'slider')], '#c9bda8')
    if roof_mat == TILE or r.random() < 0.5:
        hip(m, x0, x1, y0, y1, f + tall, 2.1, 0.6, roof_mat, roof, trim)
    else:
        gable(m, x0, x1, y0, y1, f + tall, 2.5, 0.5, 'x', roof_mat, roof, wall, colour, trim)
    if r.random() < 0.6:                                        # a gable or a tower bay over the big window
        z1 = f + tall if two and r.random() < 0.5 else f + 3.0
        b0, b1 = bay - 1.9, bay + 1.9
        facade(m, wall, (b0, y0 - 1.1), (b1, y0 - 1.1), f, z1, [(1.9, 0.75, 2.4, 1.45, 'slider' if wall == STUCCO else windows[0])]
               + ([(1.9, 3.75, 1.5, 1.35, windows[1])] if z1 > f + 4 else []), colour, trim)
        m.box(wall, (bay, y0 - 0.55, f), (3.8, 1.1, z1 - f), colour=colour, faces='ew', grade=(0.84, 1))
        m.box(PAVING, (bay, y0 - 0.55, low - 0.8), (3.86, 1.16, f - low + 0.8), colour='#b5a896', faces='sew', grade=(0.62, 1))
        gable(m, b0, b1, y0 - 1.1, y0 + 3, z1, 1.35, 0.35, 'y', roof_mat, roof, wall, colour, trim, vent=False)
    # garage
    glow = site.span(gx0, gx1, y0 - 1.6, y0 + 6)[0]
    garage_side = [(y, 1.05, 1.1, 1.0, 'sash') for y in (y0 + 0.6, y0 + 3.8) if float(site.h(gx1 + 0.4 if g > 0 else gx0 - 0.4, y)) < fg + 0.9]
    m.box(PAVING, ((gx0 + gx1) / 2, y0 + 2.2, glow - 0.8), (gx1 - gx0 + 0.08, 7.68, fg - glow + 0.8), colour='#b5a896', faces='nsew', grade=(0.62, 1))
    volume(m, gx0, gx1, y0 - 1.6, y0 + 6, fg, fg + 2.9, wall, colour, [((gx0 + gx1) / 2, 0.02, 4.9, 2.25, 'garage' if r.random() < 0.7 else 'slats')],
           garage_side if g > 0 else (), (), garage_side if g < 0 else (), trim=trim, deep=0.25)
    dress_house(world, m, site, r, g, half, (x0, x1, y0, y1, f, low), (gx0, gx1, y0 - 1.6, y0 + 6, fg, glow), px, bay, tall, wall, colour, trim, roof, s_holes)
    if two or roof_mat == TILE:
        hip(m, gx0, gx1, y0 - 1.6, y0 + 6, fg + 2.9, 1.5, 0.5, roof_mat, roof, trim)
    else:
        gable(m, gx0, gx1, y0 - 1.6, y0 + 6, fg + 2.9, 1.8, 0.45, 'y', roof_mat, roof, wall, colour, trim)
    driveway(m, site, gx0 + 0.7, gx1 - 0.7, y0 - 1.6, fg, r.choice(('#d6cebf', '#c9b9a6', '#cfcac0')))
    # lawn up to the house, entrance porch, path
    lx0, lx1 = sorted((g * (half - 7.1), -g * (half - 0.3)))
    base = {}

    def lawn(x, y):
        start = base.setdefault('z', site.h(x[0], np.zeros(x.shape[1])))
        t = np.clip(y / (y0 - 0.2), 0, 1)
        return np.maximum(start[None, :] * (1 - t) + (f - 0.14) * t, np.where(y < y0 - 1.5, site.h(x, y), -99)) + 0.06
    sheet(m, GRASS, lines(lx0, lx1, 4), lines(0.1, y0, 2.6), lawn, r.choice((LAWN, '#c2d2a2', '#d6d4a6')), 1.6, 1.0, 0.3, seed=r.randrange(99))
    base.clear()
    sheet(m, PAVING, [px - 0.65, px + 0.65], lines(0.05, y0 - 1.5, 2.6), lambda x, y: lawn(x, y) + 0.05, '#d9cdb8', 0.3)
    m.box(PAVING, (px, y0 - 0.8, f - 1.4), (2.6, 1.6, 1.37), colour='#d9cdb8', faces='sewt', grade=(0.7, 1))
    slab(m, roof_mat, ((px - 1.5, y0 - 1.9, f + 2.5), (px + 1.5, y0 - 1.9, f + 2.5), (px + 1.5, y0 - 0.02, f + 2.95), (px - 1.5, y0 - 0.02, f + 2.95)), 0.14, roof, trim)
    porch_posts(m, (px - 1.2, px + 1.2), y0 - 1.5, f - 0.03, f + 2.45, 0 if wall == BOARDS else 2, trim if wall == BOARDS else colour)
    site.prop(world, 'ho_mailbox', px + 1.3, 0.35, None, 0)
    for k in range(4):
        x = x0 + 0.8 + (x1 - x0 - 1.6) * k / 3
        if abs(x - px) > 1.6:
            site.prop(world, r.choice(('ho_bush', 'ho_flowers', 'ho_bloom', 'ho_agave', 'ho_bush')), x, y0 - (1.7 if abs(x - bay) < 2.3 else 0.8), f - 0.1, r.uniform(0, 360), r.uniform(0.8, 1.1))
    tree = r.choice(('ho_shade_tree', 'ho_jacaranda', 'ho_palm_tall', 'ho_olive', 'ho_citrus', 'ho_shade_tree'))
    site.prop(world, tree, -g * (half - 2.6), 3.0, None, r.uniform(0, 360), r.uniform(0.8, 1.05))
    edge = -g * (half - 0.1)
    if r.random() < 0.7:
        hedge(m, (edge, 0.8), (edge, y0 + 3), lambda x, y: float(site.h(x, y)), r.uniform(0.9, 1.4), 0.8, r.randrange(99))
    # behind the house
    deck_z = f - 0.1
    b0, b1 = -half + 0.8, half - 0.8
    top = site.span(b0, b1, y1 + 0.5, y1 + 9)[1]
    if not uphill and top < f + 0.3:                            # else the hill stands in the garden
        if fall > 3.6:                                          # steep: a balcony, and a pool terrace one floor down
            m.box(BOARDS, (cx, y1 + 1.4, deck_z - 0.16), (x1 - x0, 2.8, 0.16), colour='#b98f62', faces='nsewtb')
            rail(m, [(x0, y1 + 0.05, deck_z), (x0, y1 + 2.75, deck_z), (x1, y1 + 2.75, deck_z), (x1, y1 + 0.05, deck_z)], 1.0, trim, posts=2.6)
            for x in (x0 + 0.2, cx, x1 - 0.2):
                m.box('plain', (x, y1 + 2.6, f - 4), (0.16, 0.16, 3.8), colour=trim, faces='nsew')
            deck_z, top = f - 2.95, site.span(b0, b1, y1 + 4, y1 + 9)[1]
        deck_z = max(deck_z, min(top + 0.06, f - 0.1)) if fall < 3.6 else deck_z
        y2 = y1 + r.uniform(8.6, 10)
        hole = None
        if r.random() < 0.62:
            hx = r.uniform(-2, 2)
            hole = (hx - 3.6, hx + 3.6, y2 - 5.0, y2 - 1.6)
            pool(m, *hole, deck_z)
            for k in range(2):
                site.prop(world, 'ho_lounger', hx + 5.6 + k * 1.1 if hx < 0 else hx - 5.6 - k * 1.1, y2 - 3.2, deck_z, r.uniform(-12, 12))
            site.prop(world, 'ho_parasol', hx + (4.9 if hx < 0 else -4.9), y2 - 2.0, deck_z)
        deck(m, site, b0, b1, y1 + 0.02, y2, deck_z, hole, PAVING if hole else GRASS, '#e0d5c2' if hole else LAWN)
        if fall > 1.6:
            rail(m, [(b0 + 0.1, y1 + 1, deck_z), (b0 + 0.1, y2 - 0.1, deck_z), (b1 - 0.1, y2 - 0.1, deck_z), (b1 - 0.1, y1 + 1, deck_z)], 1.0, '#e9e4d8', posts=3)
        else:
            line = [(b0, y) for y in lines(y1 - 1, y2, 2.2)] + [(x, y2) for x in lines(b0, b1, 2.2)[1:]] + [(b1, y) for y in lines(y1 - 1, y2, 2.2)[-2::-1]]
            planks(m, [(x, y, max(deck_z, float(site.h(x, y)))) for x, y in line], 1.7, r.choice(('#c9b592', '#b08a62', '#e4dfd2')))
        site.prop(world, 'ho_grill', b1 - 1.4, y1 + 1.6, deck_z, 200)
        if hole:
            site.prop(world, 'ho_dining', b0 + 3.0, y1 + 1.9, deck_z, r.uniform(-8, 8))
        else:
            site.prop(world, r.choice(('ho_trampoline', 'ho_swing')), b0 + 3.4, y1 + 4.6, deck_z, r.uniform(-30, 30))
            site.prop(world, 'ho_sofa', b1 - 4.6, y1 + 3.6, deck_z, r.uniform(-8, 8))
        site.prop(world, r.choice(('ho_citrus', 'ho_olive', 'ho_palm_low')), b0 + 1.8, y2 - 1.8, deck_z, r.uniform(0, 360), 0.9)
    else:
        site.prop(world, 'ho_cypress', x0 - 0.9 if g > 0 else x1 + 0.9, y0 + 2, None, 0, 0.9)
    site.prop(world, 'ho_aircon', -g * (half - 0.9), y0 + 6, None)
    far_roof = roof if roof_mat == SHINGLE else '#c98a68'
    site.register(world, '#c9b18c', (x0, x1, y0, y1), wall=colour, roof=far_roof, z=(low - 0.8, f + tall, f + tall + 2.2))
    site.register(world, '#c9b18c', (gx0, gx1, y0 - 1.6, y0 + 6), wall=colour, roof=far_roof, z=(glow - 0.8, fg + 2.9, fg + 4.4))
    site.mark(world, f'home.{name[3:]}', px, y0 - 1.0, f)
    site.place(world, name, m, group)


def bank(world, road, side, taken, used):
    """Where no house stands and the hill comes down to the pavement: a low
    stone wall with a planted bed behind it."""
    r = random.Random(road + str(side))
    m, step, first = Mesh(), 4.0, None
    homes = shapely.union_all(used)
    shapely.prepare(homes)
    for d in np.arange(12, road_length(road) - 8, step):
        site = roadside(road, d, side)
        up = float(site.h(0, 3.2) - site.h(0, 0.3))
        if up < 0.55 or taken.intersects(site.area(-2, 2, 0.4, 3.0)) or homes.intersects(site.area(-2, 2, 0.4, 3.0)):
            continue
        first = first or site
        high = min(1.7, 0.45 + up * 0.75)
        q = Mesh()
        z = float(site.h(0, 0.3))
        q.box(PAVING, (0, 0.55, -0.7), (step + 0.35, 0.42, 0.7 + high), colour='#c4ab8c', faces='nsewt', grade=(0.62, 1))
        q.box('plain', (0, 0.55, high), (step + 0.4, 0.56, 0.09), colour='#e2d3b8', faces='nsewt', role=NOCOL)
        q.quad(LEAF, (-step / 2 - 0.15, 0.7, high - 0.1), (step / 2 + 0.15, 0.7, high - 0.1), (step / 2 + 0.15, 3.4, high + 0.5), (-step / 2 - 0.15, 3.4, high + 0.5), colour=HEDGE)
        turn = math.radians(site.turn - first.turn)
        dx, dy = first.r.T @ np.array([site.x - first.x, site.y - first.y])
        m.add(q, (dx, dy, site.z + z - first.z), math.degrees(turn))
        for k in range(2):
            site.prop(world, r.choice(('ho_bloom', 'ho_agave', 'ho_bush', 'ho_flowers', 'ho_flowers')), -1 + 2 * k, r.uniform(1.4, 2.4), z + high + 0.15, r.uniform(0, 360), r.uniform(0.7, 1.0))
    if first:
        first.place(world, f'ho_bank_{road.split()[0].lower()}_{"l" if side > 0 else "r"}', m, 'Vista Heights/Banks')


def vista_heights(world, used):
    """Houses wherever a lot fits along the lanes, and along Northgate Avenue."""
    taken = P.taken().union(box(-800, 240, -300, 330))      # Palm Shore's last row of houses
    shapely.prepare(taken)
    count = 0
    for road, side, start, stop, width in (
            ('Vista Lane', -1, 14, 400, 25), ('Vista Lane', 1, 20, 396, 25), ('Orchard Lane', 1, 20, 540, 25), ('Orchard Lane', -1, 16, 540, 25),
            ('Juniper Lane', 1, 16, 80, 25), ('Juniper Lane', -1, 16, 158, 24), ('Northgate Avenue', 1, 12, 840, 25)):
        stop = min(stop, road_length(road) - 6)
        s = start + 10
        while s < stop - 10:
            shift = 3
            for wide in (width, 21):                            # a narrower house where a wide one does not fit
                site = roadside(road, s + wide / 2 - 10, side)
                lot = site.area(-wide / 2 + 0.6, wide / 2 - 0.6, 0.5, 27)
                if s + wide - 10 > stop or taken.intersects(lot) or any(lot.intersects(q) for q in used):
                    continue
                z = site.h(np.array([-8.0, 0, 8, -8, 0, 8]), np.array([8.0, 8, 8, 19, 19, 19]))
                if np.ptp(z[:3]) < 5.0 and -8.5 < z.min() and z.max() < 7.5:
                    count += 1
                    used.append(lot)
                    group = 'Vista Heights/' + road if road != 'Northgate Avenue' else 'Vista Heights/Northgate'
                    family_house(world, site, f'ho_vista_{count:02}', group, random.Random(500 + count), wide)
                    shift = wide
                    break
            s += shift
    print(f'  Vista Heights: {count} houses')
    for road, side in (('Vista Lane', 1), ('Vista Lane', -1), ('Orchard Lane', 1), ('Orchard Lane', -1), ('Juniper Lane', 1), ('Juniper Lane', -1)):
        bank(world, road, side, taken, used)
    # the stone at the way in
    site = roadside('Vista Lane', 9, -1)
    m = Mesh()
    z = float(site.h(0, 2.2))
    m.box(PAVING, (0, 2.4, z - 0.8), (6.6, 0.8, 2.3), colour='#c9b99e', faces='nsewt', grade=(0.7, 1))
    panel(m, SIGN, 'vista', 0, 1.95, z + 0.5, 5.4, 0.8, back='#3f5a3a')
    for x in (-3.8, 3.8):
        m.box(PAVING, (x, 2.4, z - 0.8), (1.0, 1.1, 2.9), colour='#c9b99e', faces='nsewt')
    for k in range(6):
        site.prop(world, ('ho_flowers', 'ho_agave')[k % 2], -3 + k * 1.2, 1.2, None, k * 50)
    site.place(world, 'ho_vista_sign', m, 'Vista Heights')


# --- The Crest ---------------------------------------------------------------------------------

STOREY = 3.4


class Villa:
    """A villa composed of blocks and terraces. The openings find themselves:
    glass to the view, a few windows to the road, none where the hill or
    another block is in the way."""

    def __init__(self, name, site, style, colour, accent, view='n', seed=0):
        self.name, self.site, self.style, self.colour, self.accent = name, site, style, colour, accent
        self.view, self.seed = view, seed
        self.m = Mesh()
        self.blocks, self.fixed, self.gates = [], [], []        # gates: (x, y, z, width) left open in railings

    def block(self, x0, x1, y0, y1, z0, z1, roof='flat', colour=None, mat=STUCCO, legs=False, glass=True):
        self.blocks.append((x0, x1, y0, y1, z0, z1, roof, colour or self.colour, mat, legs, glass))

    def opening(self, side, block, *hole):
        """An opening placed by hand (doors, garages): on side s/n/e/w of block number `block`."""
        self.fixed.append((side, block, hole))

    def clear(self, x, y, z, own):
        if float(self.site.h(x, y)) > z + 0.4:
            return False
        return not any(k != own and b[0] < x < b[1] and b[2] < y < b[3] and b[4] - 0.1 < z + 1 < b[5] for k, b in enumerate(self.blocks))

    def openings(self, k, side):
        x0, x1, y0, y1, z0, z1, _, _, _, _, glass = self.blocks[k]
        hand = [q[2] for q in self.fixed if q[0] == side and q[1] == k]
        out = list(hand)
        along, across, away = ((x0, x1), y0 - 0.4, 0) if side == 's' else ((x0, x1), y1 + 0.4, 0) if side == 'n' else \
            ((y0, y1), x0 - 0.4, 1) if side == 'w' else ((y0, y1), x1 + 0.4, 1)
        floors = max(1, round((z1 - z0) / STOREY))
        for f in range(floors):
            z = f * (z1 - z0) / floors
            cells = np.arange(along[0] + 0.6, along[1] - 0.55, 0.5)
            free = [self.clear(*((c, across) if not away else (across, c)), z0 + z + 0.3, k)
                    and not any(abs(c - q[0]) < q[2] / 2 + 0.5 and q[1] < z + 2.4 and q[1] + q[3] > z for q in hand) for c in cells]
            runs, start = [], None
            for c, ok in zip([*cells, None], [*free, False]):
                if ok and start is None:
                    start = c
                if not ok and start is not None:
                    runs.append((start, last))
                    start = None
                last = c
            for a, b in runs:
                n = b - a
                if side == self.view and glass:
                    if self.style == 'modern' and n > 1.6:
                        parts = max(1, math.ceil(n / 8.5))
                        w = (n - 0.6 * (parts - 1)) / parts
                        out += [(a + w / 2 + i * (w + 0.6), z + 0.04, w, 2.75, 'glass') for i in range(parts)]
                    elif n > 1.8:
                        parts = max(1, int(n / 3.0))
                        out += [(a + n * (i + 0.5) / parts, z + 0.04, 1.9, 2.35, 'patio_door') for i in range(parts)]
                elif side in 'ew' and n > 2:
                    mid = (b - 1.8) if self.view == 'n' else (a + 1.8)
                    if self.style == 'modern':
                        out.append((mid, z + 0.04, min(n, 3.0), 2.75, 'glass'))
                    else:
                        out += [(a + n * (i + 0.5) / max(1, int(n / 4.5)), z + 0.9, 1.0, 1.4, 'sash') for i in range(max(1, int(n / 4.5)))]
                elif side in 'ns' and n > 1.6:
                    parts = max(1, int(n / 4))
                    size = (2.2, 0.7, z + 1.7) if self.style == 'modern' else (1.0, 1.4, z + 0.95)
                    out += [(a + n * (i + 0.5) / parts, size[2], min(size[0], n), size[1], 'slider' if self.style == 'modern' else 'blinds') for i in range(parts)]
        return out

    def build(self):
        m, site, modern = self.m, self.site, self.style == 'modern'
        trim = '#3b3f42' if modern else '#f7efe0'
        for k, (x0, x1, y0, y1, z0, z1, roof, colour, mat, legs, _) in enumerate(self.blocks):
            holes = {s: self.openings(k, s) for s in 'senw'}
            volume(m, x0, x1, y0, y1, z0, z1, mat, colour, holes['s'], holes['e'], holes['n'], holes['w'], trim, 0.3 if modern else 0.2, 0.88, seed=self.seed + k)
            low, high = site.span(x0, x1, y0, y1)
            resting = any(j != k and abs(b[5] - z0) < 0.1 and b[0] <= x0 + 0.1 and b[1] >= x1 - 0.1 and b[2] <= y0 + 0.1 and b[3] >= y1 - 0.1 for j, b in enumerate(self.blocks))
            if low < z0 and not resting:
                if legs:                                        # stands on columns over the slope
                    m.quad('plain', (x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0), colour='#8d7a62')
                    for x in np.linspace(x0 + 0.8, x1 - 0.8, max(2, round((x1 - x0) / 5) + 1)):
                        for y in (y0 + 0.8, (y0 + y1) / 2, y1 - 0.8):
                            g = float(site.h(x, y))
                            if g < z0:
                                m.box(PAVING, (x, y, g - 1.0), (0.5, 0.5, z0 - g + 1.0), colour='#d6cfc2', faces='nsew', grade=(0.7, 1))
                else:
                    m.box(PAVING, ((x0 + x1) / 2, (y0 + y1) / 2, low - 1.0), (x1 - x0 + 0.06, y1 - y0 + 0.06, z0 - low + 1.0), colour='#cbbfaa', faces='nsewb', grade=(0.62, 1))
            self.dress(k, holes)
            if roof == 'flat':
                front, back = (1.9, 0.5) if self.view == 'n' else (0.5, 1.9)
                slab(m, PAVING, ((x0 - 0.7, y0 - back, z1 + 0.36), (x1 + 0.7, y0 - back, z1 + 0.36), (x1 + 0.7, y1 + front, z1 + 0.36), (x0 - 0.7, y1 + front, z1 + 0.36)),
                     0.36, '#d5d0c6', '#f7f4ec', '#b98a5c')
            elif roof == 'terrace':
                m.box(PAVING, ((x0 + x1) / 2, (y0 + y1) / 2, z1 - 0.02), (x1 - x0 + 0.3, y1 - y0 + 0.3, 0.14), colour='#dcd2c0', faces='nsewtb')
                above = [b for b in self.blocks if abs(b[4] - z1) < 0.3 and b[0] < x1 and b[1] > x0 and b[2] < y1 and b[3] > y0]
                z = z1 + 0.12
                if self.view == 'n':
                    e, s = y1, max([b[3] for b in above], default=y0)
                else:
                    e, s = y0, min([b[2] for b in above], default=y1)
                if abs(e - s) > 0.6:
                    for path in gated([(x0, s, z), (x0, e, z), (x1, e, z), (x1, s, z)], self.gates):
                        rail(m, path, 1.05, '#e6e9e8' if modern else self.accent, 'glass' if modern else 'iron', 2.6)
            elif roof == 'hip':
                hip(m, x0, x1, y0, y1, z1, 0.19 * min(x1 - x0, y1 - y0) + 0.3, 0.75, TILE, '#ffffff', '#f4ead6')
            elif roof == 'gable':
                gable(m, x0, x1, y0, y1, z1, 2.0, 0.6, 'x' if x1 - x0 > y1 - y0 else 'y', TILE, '#ffffff', mat, colour, '#f4ead6', vent=False)

    def dress(self, k, holes):
        """Cladding where a road-side wall is blank, shutters, and what stands on the roofs."""
        m, modern = self.m, self.style == 'modern'
        x0, x1, y0, y1, z0, z1, roof, _, mat, _, _ = self.blocks[k]
        r = random.Random(self.seed * 31 + k)
        for side in 'sew':
            along = (x0, x1) if side == 's' else (y0, y1)
            taken = sorted((q[0] - q[2] / 2 - 0.3, q[0] + q[2] / 2 + 0.3) for q in holes[side])
            edges = [along[0], *(e for q in taken for e in q), along[1]]
            gaps = [(a, b) for a, b in zip(edges[::2], edges[1::2]) if b - a > 1.0]
            where = {'s': lambda t: (t, y0 - 0.05), 'e': lambda t: (x1 + 0.05, t), 'w': lambda t: (x0 - 0.05, t)}[side]
            if modern and mat == STUCCO and gaps:               # upright timber on the widest blank piece
                a, b = max(gaps, key=lambda q: q[1] - q[0])
                if b - a > 1.3 and float(self.site.h(*where((a + b) / 2))) < z0 + 1.5:
                    n = max(2, round((b - a) / 0.42))
                    for i in range(n):
                        size = ((b - a) / n * 0.72, 0.1) if side == 's' else (0.1, (b - a) / n * 0.72)
                        m.box('plain', (*where(a + (i + 0.5) * (b - a) / n), z0 + 0.1), (*size, z1 - z0 - 0.2), colour=rgb('#a8784e') * (0.88 + 0.2 * r.random()), faces='nsew', role=NOCOL)
            if not modern:
                for q in holes[side]:
                    if q[4] in ('blinds', 'sash'):
                        for e in (-1, 1):
                            size = (0.42, 0.07) if side == 's' else (0.07, 0.42)
                            m.box('plain', (*where(q[0] + e * (q[2] / 2 + 0.3)), z0 + q[1]), (*size, q[3]), colour=self.accent, faces='nsew', role=NOCOL)
        cx, cy, w, d = (x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0
        if roof == 'flat' and w > 6:
            top = z1 + 0.36
            for i in range(max(1, int(w / 7))):                 # roof lights
                x = x0 + w * (i + 0.5) / max(1, int(w / 7))
                m.box('plain', (x, cy + d * 0.18, top), (1.5, 1.1, 0.28), colour='#f4f1ea', faces='nsew', role=NOCOL)
                m.quad(OPEN.name, (x - 0.75, cy + d * 0.18 - 0.55, top + 0.28), (x + 0.75, cy + d * 0.18 - 0.55, top + 0.28), (x + 0.75, cy + d * 0.18 + 0.55, top + 0.34), (x - 0.75, cy + d * 0.18 + 0.55, top + 0.34), OPEN.uv('glass_a'), role=NOCOL)
            for i in range(int(w / 2.4)):                       # solar panels lean to the south
                x = x0 + 1.4 + i * 1.9
                if x < x1 - 1:
                    m.quad('plain', (x - 0.85, y0 + 0.7, top + 0.1), (x + 0.85, y0 + 0.7, top + 0.1), (x + 0.85, y0 + 2.3, top + 0.75), (x - 0.85, y0 + 2.3, top + 0.75), colour='#2d3f5c', role=NOCOL)
                    m.quad('plain', (x - 0.85, y0 + 2.3, top), (x + 0.85, y0 + 2.3, top), (x + 0.85, y0 + 2.3, top + 0.75), (x - 0.85, y0 + 2.3, top + 0.75), colour='#8f9597', role=NOCOL)
            m.box('plain', (x1 - 1.3, y1 - 1.3, top), (1.1, 1.0, 0.8), colour='#c4c5bf', faces='nsewt', role=NOCOL)
        elif roof == 'hip' and w > 8:                           # a chimney with a little tiled hat
            x, y, top = x0 + w * 0.27, cy + d * 0.16, z1 + 0.19 * min(w, d) + 1.5
            m.box(STUCCO, (x, y, z1), (1.0, 0.8, top - z1), colour=self.colour, faces='nsew')
            m.box('plain', (x, y, top), (1.25, 1.05, 0.12), colour='#f7efe0', role=NOCOL)
            hip(m, x - 0.5, x + 0.5, y - 0.4, y + 0.4, top + 0.12, 0.35, 0.1, TILE, '#ffffff', '#f7efe0')

    def finish(self, world, light=None):
        site = self.site
        for b in self.blocks:
            tiled = b[6] in ('hip', 'gable')
            site.register(world, '#d9c7a8', b[:4], wall=b[7], roof='#c98a68' if tiled else '#d8d2c6', z=(b[4] - 0.5, b[5], b[5] + (2.0 if tiled else 0)))
        site.place(world, self.name, self.m, 'The Crest/' + self.name[9:].replace('_', ' ').title(), light)


def pergola(v, x0, x1, y0, y1, z):
    """Beams on posts, with a sail or vines, to sit under."""
    m = v.m
    c = '#8f6b4a' if v.style == 'modern' else '#f4ead6'
    for x in (x0, x1):
        for y in (y0, y1):
            m.box('plain', (x, y, z), (0.16, 0.16, 2.6), colour=c, faces='nsew', role=NOCOL)
    for y in (y0, y1):
        m.box('plain', ((x0 + x1) / 2, y, z + 2.6), (x1 - x0 + 0.7, 0.12, 0.2), colour=c, faces='nsewtb', role=NOCOL)
    n = max(3, round((x1 - x0) / 0.6))
    for k in range(n + 1):
        m.box('plain', (x0 + (x1 - x0) * k / n, (y0 + y1) / 2, z + 2.8), (0.09, y1 - y0 + 0.8, 0.15), colour=c, faces='nsewtb', role=NOCOL)


def pool_side(world, v, x0, x1, y0, y1, z):
    """The part of a pool terrace next to the house: a pergola with a table, a sofa."""
    pergola(v, x0, x0 + 4.2, y0 + 0.4, y1 - 0.3, z)
    v.site.prop(world, 'ho_dining', x0 + 2.1, (y0 + y1) / 2, z)
    v.site.prop(world, 'ho_sofa', x1 - 2.2, (y0 + y1) / 2 - 0.2, z, 180)


def street_wall(v, x0, x1, gate, wide=5.0, y=0.9, high=1.7, colour=None):
    """A wall along the road that steps with it, and open iron gates."""
    m, site = v.m, v.site
    colour = colour or v.colour
    for a, b in ((x0, gate - wide / 2), (gate + wide / 2, x1)):
        n = max(1, round((b - a) / 3))
        for k in range(n):
            p, q = a + (b - a) * k / n, a + (b - a) * (k + 1) / n
            low, top = site.span(p, q, y - 0.2, y + 0.2)
            m.box(STUCCO, ((p + q) / 2, y, low - 0.7), (q - p, 0.3, top - low + 0.7 + high), colour=colour, faces='nsewt', grade=(0.72, 1))
            m.box('plain', ((p + q) / 2, y, top + high), (q - p + 0.06, 0.42, 0.08), colour=v.accent, faces='nsewt', role=NOCOL)
    for s in (-1, 1):
        x = gate + s * (wide / 2 + 0.3)
        z = float(site.h(x, y))
        m.box(STUCCO, (x, y, z - 0.8), (0.7, 0.7, 3.1), colour=colour, faces='nsew', grade=(0.75, 1))
        m.box('plain', (x, y, z + 2.3), (0.9, 0.9, 0.12), colour=v.accent, role=NOCOL)
        m.box('plain', (x, y, z + 2.42), (0.3, 0.3, 0.34), colour='#fff0cc', role=NOCOL)
        g = z + 0.35                                            # a leaf, swung inwards
        rail(m, [(gate + s * wide / 2, y + 0.3, g), (gate + s * (wide / 2 - 0.4), y + 2.6, g)], 1.6, '#2f3437', posts=9)


def terrace(v, x0, x1, y0, y1, z, hole=None, edges='', garden=False, kind=None):
    """A deck in the villa's colours. edges: which sides (n e w s) have a railing."""
    m = v.m
    if hole:
        pool(m, *hole, z)
    deck(m, v.site, x0, x1, y0, y1, z, hole, GRASS if garden else PAVING, LAWN if garden else '#e2d7c4', PAVING, '#cfc3ae')
    c = {'n': ((x1, y1), (x0, y1)), 's': ((x0, y0), (x1, y0)), 'e': ((x1, y0), (x1, y1)), 'w': ((x0, y1), (x0, y0))}
    for e in edges:
        a, b = c[e]
        for path in gated([(*a, z + 0.01), (*b, z + 0.01)], v.gates):
            rail(m, path, 1.05, '#e6e9e8' if v.style == 'modern' else v.accent, kind or ('glass' if v.style == 'modern' else 'iron'), 2.6)


def greens(world, v, *things):
    """Plants and furniture: (prop, x, y, z or None[, turn[, scale]])."""
    for name, x, y, z, *rest in things:
        v.site.prop(world, 'ho_' + name, x, y, z, *rest)


def crest_villas(world, used):
    def start(name, road, along, side, *rest, **more):
        v = Villa('ho_crest_' + name, roadside(road, along, side), *rest, **more)
        used.append(v.site.area(-15, 15, 0.5, 36))
        return v

    # 1. Three white trays down the slope, all glass to the city
    v = start('lookout_house', 'Crest Drive', 178, -1, 'modern', '#f5f2ea', '#3b3f42', seed=1)
    v.block(-9, 9, 9, 17.5, 0.2, 3.6)
    v.block(-12, 12, 10, 21, -3.3, 0.1, 'terrace')
    v.block(3, 9, 10, 15, 3.96, 6.9, 'flat', '#a8784e', BOARDS)
    v.opening('s', 0, 5.6, 0.03, 5.2, 2.5, 'slats')
    v.opening('s', 0, -1.5, 0.03, 1.3, 2.4, 'door', '#c4823f')
    v.build()
    terrace(v, -12, 12, 1.8, 9, 0.18, edges='ew')
    driveway(v.m, v.site, 2.6, 8.6, 1.9, 0.18)
    street_wall(v, -13, 12, 5.6, 6.4)
    x = wall_stairs(v.m, 4.6, 31, -7.2, -3.4, 1.6, 1, v.site.h, '#e2d7c4', iron='#e6e9e8', kind='glass')
    v.gates.append((x, 31, -3.4, 1.4))
    terrace(v, -13, 13, 21, 31, -3.4, (-8, 6, 26, 30.6), 'new')
    pool_side(world, v, -11.5, 11.5, 21, 25.6, -3.4)
    terrace(v, -13, 13, 31, 35, -7.2, garden=True)
    greens(world, v, ('lounger', 8.6, 28.5, -3.4), ('lounger', 9.9, 28.5, -3.4), ('parasol', 11.2, 28, -3.4), ('palm_tall', -11.5, 24, -3.4), ('palm_low', 11, 3.4, 0.2),
           ('agave', -4, 3, 0.2), ('agave', -6, 3.4, 0.2), ('cypress', -9, 33, -7.2), ('cypress', -5, 33, -7.2), ('cypress', -1, 33, -7.2), ('bush', 2.4, 34, -7.2), ('chair_white', -8, 19.5, 0.22), ('chair_white', -6.5, 19.5, 0.22))
    v.site.mark(world, 'home.crest_1', -1.5, 8.2, 0.2)
    v.finish(world)

    # 2. A tower and tiled roofs stacked on the steepest bend
    v = start('casa_alta', 'Crest Drive', 234, -1, 'med', '#f3dcb8', '#8a4f35', seed=2)
    v.block(-10, 6, 7, 16, 0.2, 3.7, 'hip')
    v.block(6, 11, 6.5, 12, -0.4, 7.4, 'hip')
    v.block(-11, 11, 9, 19.5, -3.4, 0.05, 'terrace')
    v.block(-8, 9, 12, 22, -6.9, -3.5, 'terrace')
    v.opening('s', 0, -6, 0.03, 5.0, 2.4, 'slats')
    v.opening('s', 0, 1.5, 0.03, 1.2, 2.3, 'door', '#7a4a2e')
    v.build()
    terrace(v, -10, 11, 1.8, 7, 0.16, edges='e')
    driveway(v.m, v.site, -8.8, -3.2, 1.9, 0.16)
    street_wall(v, -11, 11, -6, 6.0)
    terrace(v, -11, 11, 22, 31, -7.0, (-6, 5, 24.6, 29.4), 'new')
    greens(world, v, ('cypress', 9.6, 3.6, 0.2), ('bloom', 4.4, 6.2, 0.2), ('bloom', -1.2, 6.2, 0.2), ('citrus', 8, 3.8, 0.2), ('lounger', 7.6, 26, -7), ('lounger', 8.8, 26, -7),
           ('parasol', 7, 24, -7), ('palm_low', -9, 24, -7), ('bloom', 10, 23, -7), ('bloom', -10.2, 18.6, 0.17), ('cypress', -10, 30, -7), ('cypress', 10, 30, -7))
    v.site.mark(world, 'home.crest_2', 1.5, 6.2, 0.2)
    v.finish(world)

    # 3. Two long boxes crossing: the upper one flies out over the pool
    v = start('crossbeam', 'Canyon Road', 405, 1, 'modern', '#eceae4', '#2f3437', seed=3)
    v.block(-13, 12, 9, 17, -0.2, 3.2, 'terrace')
    v.block(-3, 5, 6, 23.5, 3.32, 6.7, 'flat', '#8f6b4a', BOARDS)
    v.block(-12, 11, 11, 18.5, -3.6, -0.2, 'terrace')
    v.opening('s', 0, -8.8, 0.03, 5.4, 2.5, 'garage', '#5a5f62')
    v.opening('s', 0, 1.0, 0.03, 1.4, 2.5, 'door_glass', '#3b3f42')
    v.build()
    for x in (-2.4, 4.4):
        v.m.box(PAVING, (x, 22.6, -4.5), (0.55, 0.55, 7.8), colour='#e4e0d6', faces='nsew')
    terrace(v, -13, 12, 1.6, 9, -0.22, edges='w')
    driveway(v.m, v.site, -11.8, -5.8, 1.7, -0.22)
    street_wall(v, -13.5, 13, -8.8, 6.6)
    terrace(v, -13, 13, 18.5, 30, -3.7, (-11, 1.5, 25.4, 29.6), 'new')
    pool_side(world, v, -11.5, 11.5, 18.5, 25, -3.7)
    greens(world, v, ('palm_tall', 8, 4, -0.2), ('palm_tall', 10, 6, -0.2), ('agave', 4, 3, -0.2), ('agave', 5.4, 3.4, -0.2), ('lounger', 5, 27.5, -3.7), ('lounger', 6.3, 27.5, -3.7), ('lounger', 7.6, 27.5, -3.7),
           ('parasol', 9, 27, -3.7), ('grill', 11.4, 20, -3.7), ('olive', -11.4, 21, -3.7, 0, 0.8), ('chair_teal', -8, 15.5, 3.3), ('chair_teal', -6.6, 15.5, 3.3))
    v.site.mark(world, 'home.crest_3', 1.0, 8.2, -0.2)
    v.finish(world)

    # 4. One floor on concrete legs over the canyon
    v = start('stilt_house', 'Canyon Road', 216, 1, 'modern', '#dfe4e2', '#c4643a', seed=4)
    v.block(-10, 10, 7, 17, 0.3, 3.8, 'flat', '#b5855a', BOARDS, True)
    v.block(-6, 4, 8, 14, -3.1, 0.3, 'none', '#e9e6de', STUCCO, True)
    v.opening('s', 0, 6.6, 0.03, 4.8, 2.4, 'slats')
    v.opening('s', 0, -2, 0.03, 1.2, 2.3, 'door', '#d9663f')
    v.build()
    v.m.box(BOARDS, (0, 18.9, 0.1), (20, 3.8, 0.2), colour='#a9835a', faces='nsewtb')
    rail(v.m, [(-10, 17, 0.3), (-10, 20.8, 0.3), (10, 20.8, 0.3), (10, 17, 0.3)], 1.05, '#e6e9e8', 'glass')
    for x in (-9, -3, 3, 9):                                    # raking struts carry the balcony
        v.m.tube('plain', [(x, 14, float(v.site.h(x, 14)) - 0.8), (x, 20.2, 0.05)], 0.16, 6, '#c4643a', SOLID, caps=False)
    terrace(v, -10, 10, 1.4, 7, 0.28, edges='w')
    driveway(v.m, v.site, 4, 9.2, 1.5, 0.28)
    greens(world, v, ('lounger', -7, 18.8, 0.3), ('lounger', -5.6, 18.8, 0.3), ('chair_teal', 4, 18.8, 0.3), ('chair_teal', 5.5, 18.8, 0.3), ('palm_low', -8.6, 3.4, 0.3), ('agave', -5, 2.6, 0.3), ('agave', -3.8, 2.6, 0.3),
           ('grill', 8.6, 18, 0.3))
    v.site.mark(world, 'home.crest_4', -2, 6.2, 0.3)
    v.finish(world)

    # 5. A hacienda round a court, lowest of them all
    v = start('hacienda_robles', 'Canyon Road', 98, 1, 'med', '#efc99c', '#5f7f6a', seed=5)
    v.block(-12, 12, 13, 21, -0.6, 3.0, 'hip')
    v.block(-12, -5.5, 4.5, 13, -0.6, 2.7, 'gable')
    v.block(6.5, 12, 5.5, 13, -0.6, 2.7, 'gable')
    v.block(-10, 9, 14, 21.6, -4.1, -0.7, 'none')
    v.opening('s', 1, -8.7, 0.03, 4.6, 2.2, 'garage', '#8a5a3a')
    v.opening('s', 0, 0.5, 0.03, 1.5, 2.4, 'door', '#4f7f7a')
    v.build()
    for x in np.linspace(-5.2, 6.2, 6):                         # the arcade along the court
        v.m.box(STUCCO, (x, 11.2, -1.4), (0.45, 0.45, 3.5), colour='#efc99c', faces='nsew')
    slab(v.m, TILE, ((-5.5, 10.7, 2.1), (6.5, 10.7, 2.1), (6.5, 13, 2.8), (-5.5, 13, 2.8)), 0.16, '#ffffff', '#f4ead6')
    terrace(v, -5.4, 12.2, 1.6, 13, -0.62)
    terrace(v, -12, -5.4, 1.6, 4.5, -0.61)
    driveway(v.m, v.site, -11.2, -6.2, 1.7, -0.61)
    street_wall(v, -12.5, 13, -8.7, 5.6, colour='#efc99c')
    fountain(v.m, 0.5, 6.6, -0.6, 1.8, '#dcc9a6')
    terrace(v, -12, 12, 21.6, 31, -4.2, (-5, 6, 24.6, 29.6), 'new')
    greens(world, v, ('citrus', -3, 4, -0.6), ('citrus', 4.4, 4, -0.6), ('bloom', -4.6, 9, -0.6), ('bloom', 5.6, 9, -0.6), ('olive', -9.8, 24, -4.2, 0, 0.8), ('lounger', 8.2, 27, -4.2), ('lounger', 9.6, 27, -4.2), ('parasol', 9, 25, -4.2),
           ('cypress', 11, 30.2, -4.2), ('cypress', -11, 30.2, -4.2), ('palm_tall', 10, 3.6, -0.6))
    v.site.mark(world, 'home.crest_5', 0.5, 12.0, -0.6)
    v.finish(world)

    # 6. A dark timber house with one leaning roof
    v = start('cedar_wedge', 'Canyon Road', 152, 1, 'modern', '#8a6a4c', '#2f3437', seed=6)
    v.block(-10, 3, 8, 17.5, 0.1, 3.4, 'none', '#7d6248', BOARDS)
    v.block(3, 10.5, 9.5, 16, 0.1, 3.0, 'flat', '#e6e1d6')
    v.block(-10, 8, 10, 19, -3.4, 0.0, 'terrace', '#e6e1d6')
    v.opening('s', 1, 6.8, 0.03, 5.0, 2.4, 'garage', '#6a6f72')
    v.opening('s', 0, 0.8, 0.03, 1.3, 2.4, 'door', '#e3a13a')
    v.build()
    for s, x in ((-1, -10), (1, 3)):                            # cheeks under the leaning roof
        c = [(x, 8, 3.4), (x, 17.5, 3.4), (x, 17.5, 5.6)]
        v.m.tris(BOARDS, c if s > 0 else c[::-1], np.array([(0, 0), (9.5, 0), (9.5, -2.2)] if s > 0 else [(9.5, -2.2), (9.5, 0), (0, 0)]) / (2.4, 1.44), '#7d6248')
    facade(v.m, BOARDS, (3, 17.5), (-10, 17.5), 3.4, 5.6, [(6.5, 0.15, 11, 1.7, 'glass')], '#7d6248', '#2f3437', 0.3)
    slab(v.m, SHINGLE, ((-10.9, 7.2, 3.45), (3.9, 7.2, 3.45), (3.9, 19.4, 6.3), (-10.9, 19.4, 6.3)), 0.24, '#5f6468', '#2f3437', '#b98a5c')
    terrace(v, -10, 11, 1.6, 9.5, 0.08, edges='w')
    driveway(v.m, v.site, 4, 9.6, 1.7, 0.08)
    street_wall(v, -10.5, 11.5, 6.8, 6.2, colour='#d9d2c4')
    terrace(v, -10.5, 10.5, 19, 28, -3.5, (-7, 3, 23.2, 27.6), 'new')
    pool_side(world, v, -9, 9, 19, 22.8, -3.5)
    greens(world, v, ('olive', -7, 4.6, 0.1, 0, 0.9), ('agave', -3, 3, 0.1), ('agave', -1.8, 3.2, 0.1), ('lounger', 6, 25.5, -3.5), ('lounger', 7.3, 25.5, -3.5), ('bush', -9.6, 22, -3.5), ('shade_tree', 9, 21, -3.5, 0, 0.7))
    v.site.mark(world, 'home.crest_6', 0.8, 7.2, 0.1)
    v.finish(world)

    # 7. On its own knoll: a drive up to a low white house among olives
    v = start('knoll_house', 'Crest Drive', 805, 1, 'modern', '#f3efe6', '#5a6a5c', seed=7)
    v.block(-13, -5.5, 5, 13, 0.4, 3.6, 'terrace', '#cbbfa8', PAVING)
    v.block(-13, 10, 13, 22, 3.72, 7.1, 'flat')
    v.block(4, 10, 17, 25, 3.72, 6.7, 'flat', '#b5855a', BOARDS)
    v.opening('s', 0, -9.2, 0.03, 5.6, 2.5, 'slats')
    v.opening('s', 1, 0.5, 0.03, 1.4, 2.5, 'door_glass', '#3b3f42')
    v.build()
    driveway(v.m, v.site, -12.2, -6.2, 5, 0.4)
    v.gates.append((0.5, 7.5, 3.6, 2.2))
    terrace(v, -5.4, 11, 7.5, 13, 3.6, edges='s')
    foot = float(v.site.h(0.5, 2.1)) + 0.02
    stairs(v.m, 0.5, 2.1, foot, 3.6, 2.2, run=5.4 / max(1, math.ceil((3.6 - foot) / 0.19 - 0.05)), colour='#dcd2c0', ground=v.site.h)
    terrace(v, -13, 13, 22, 33, 3.6, (-9, 3, 27.6, 32.6), 'new')
    pool_side(world, v, -11.5, 11.5, 22, 27.2, 3.6)
    greens(world, v, ('olive', 8, 10, 3.6, 0, 0.9), ('olive', -3.6, 10, 3.6, 40, 0.8), ('agave', 4, 8.6, 3.6), ('olive', 10, 3.5, None, 80), ('lounger', 5, 30, 3.6), ('lounger', 6.4, 30, 3.6), ('lounger', 7.8, 30, 3.6), ('parasol', 9.4, 30, 3.6),
           ('palm_low', -11.6, 24.5, 3.6), ('chair_teal', -8.8, 8, 3.74), ('chair_teal', -10.2, 8, 3.74))
    v.site.mark(world, 'home.crest_7', 0.5, 12.2, 3.7)
    v.finish(world)

    # 8. Terracotta roofs over a loggia, seen from the whole of Palm Shore
    v = start('villa_solana', 'Crest Drive', 968, 1, 'med', '#f7ead2', '#3f6a7a', seed=8)
    v.block(-11, 4, 7.5, 17, 0.5, 7.4, 'hip')
    v.block(4, 12, 9, 16, 0.5, 3.9, 'hip')
    v.block(-12, 12, 10, 20.5, -3.2, 0.4, 'terrace')
    v.opening('s', 1, 8.2, 0.03, 5.2, 2.4, 'garage', '#7f98a0')
    v.opening('s', 0, -3.5, 0.03, 1.4, 2.4, 'door', '#3f6a7a')
    v.build()
    for x in (-10.6, -7.1, -3.6, -0.1, 3.4):                    # upstairs loggia over the terrace
        v.m.box(STUCCO, (x, 19.0, 0.5), (0.42, 0.42, 3.0), colour='#f7ead2', faces='nsew')
    v.m.box(PAVING, (-3.6, 18.1, 3.5), (15.2, 2.5, 0.3), colour='#eadfc8', faces='nsewtb')
    rail(v.m, [(-11.1, 17.1, 3.8), (-11.1, 19.3, 3.8), (3.9, 19.3, 3.8), (3.9, 17.1, 3.8)], 1.0, '#3f6a7a', posts=3)
    terrace(v, -12, 12.4, 1.6, 9, 0.48, edges='e')
    driveway(v.m, v.site, 5.2, 11.2, 1.7, 0.48)
    street_wall(v, -12.5, 13, 8.2, 6.6)
    terrace(v, -13, 13, 20.5, 31.5, -3.3, (-7, 7, 25.2, 30.6), 'new')
    pool_side(world, v, -11.5, 11.5, 20.5, 24.8, -3.3)
    greens(world, v, ('cypress', -11, 3.2, 0.5), ('cypress', -8.6, 3.2, 0.5), ('cypress', -6.2, 3.2, 0.5), ('bloom', -1.6, 6.8, 0.5), ('bloom', -5.6, 6.8, 0.5), ('citrus', 1.6, 4, 0.5), ('palm_tall', -11.4, 23, -3.3), ('palm_tall', 11.4, 23, -3.3),
           ('lounger', 9, 28.5, -3.3), ('lounger', 10.3, 28.5, -3.3), ('parasol', -9.6, 28, -3.3), ('lounger', -10.6, 28.5, -3.3))
    v.site.mark(world, 'home.crest_8', -3.5, 6.6, 0.5)
    v.finish(world)

    # 9. Stacked, turned boxes with a roof terrace, facing the sea
    v = start('pacifica', 'Crest Drive', 1037, 1, 'modern', '#f0ede6', '#b5562f', seed=9)
    v.block(-12, 9, 8, 17, 0.9, 4.3, 'terrace')
    v.block(-6, 11.5, 9.5, 15.5, 4.42, 7.7, 'flat', '#c9c4b8', PAVING)
    v.block(-12, 7, 10, 19.5, -2.6, 0.8, 'terrace')
    v.opening('s', 0, -8.4, 0.03, 5.4, 2.5, 'garage', '#b5562f')
    v.opening('s', 0, 1.8, 0.03, 1.4, 2.5, 'door_glass', '#3b3f42')
    v.build()
    for y in (10.2, 14.8):
        v.m.box(PAVING, (10.6, y, -1.5), (0.5, 0.5, 5.9), colour='#c9c4b8', faces='nsew')
    terrace(v, -12, 12, 1.6, 8, 0.88)
    driveway(v.m, v.site, -11.4, -5.4, 1.7, 0.88)
    street_wall(v, -12.5, 12.5, -8.4, 6.6)
    terrace(v, -13, 11, 19.5, 30, -2.7, (-10, 2, 25, 29.4), 'new')
    pool_side(world, v, -11.5, 9.5, 19.5, 24.6, -2.7)
    greens(world, v, ('palm_tall', 5, 4.6, 0.9), ('palm_low', 9, 4, 0.9), ('agave', -3, 3, 0.9), ('agave', -1.6, 3, 0.9), ('lounger', 4.4, 27, -2.7), ('lounger', 5.8, 27, -2.7), ('parasol', 7.4, 27, -2.7), ('chair_teal', -8, 15.4, 4.44), ('chair_teal', -9.6, 15.4, 4.44),
           ('shade_tree', 9, 22, -2.7, 0, 0.7))
    v.site.mark(world, 'home.crest_9', 1.8, 7.2, 0.9)
    v.finish(world)

    # 10 and 11. Above the road: garage in the hill, steps up, the house on top
    v = start('stairway_house', 'Crest Drive', 581, -1, 'modern', '#f4f1e9', '#3b3f42', view='s', seed=10)
    v.block(-12, -3.5, 4.5, 12, 0.4, 3.9, 'terrace', '#cbbfa8', PAVING, glass=False)
    v.block(-12, 11, 12, 20, 4.02, 7.4, 'terrace')
    v.block(-2, 11, 16, 24, 7.52, 10.9, 'flat', '#a8784e', BOARDS)
    v.opening('s', 0, -7.8, 0.03, 5.6, 2.5, 'slats')
    v.opening('s', 1, -1.8, 0.03, 1.4, 2.5, 'door_glass', '#3b3f42')
    v.build()
    driveway(v.m, v.site, -10.8, -4.8, 4.5, 0.4)
    n = 0.3 * math.ceil(3.55 / 0.19)
    stairs(v.m, -2.0, 9.9 - n, 0.42, 4.0, 2.0, colour='#dcd2c0')
    v.m.box(PAVING, (-2.0, 10.95, -1), (2.0, 2.1, 5.0), colour='#dcd2c0', faces='sewt')
    v.m.box(PAVING, (-2.0, (9.9 - n) / 2, -0.8), (2.0, 9.9 - n, 1.22), colour='#dcd2c0', faces='sewt')
    terrace(v, -0.9, 12, 3.6, 12, 4.0, (1.6, 10, 4.4, 8.6), 'sew')
    greens(world, v, ('lounger', 3, 10.4, 4.0, 180), ('lounger', 4.4, 10.4, 4.0, 180), ('parasol', 6, 10.6, 4.0), ('palm_low', 11, 10.8, 4.0), ('agave', 2, 2.4, None), ('agave', 5, 2.2, None), ('agave', 8, 2.4, None),
           ('chair_white', -9.6, 7, 4.04), ('chair_white', -8, 7, 4.04), ('cypress', -13.2, 9, None), ('cypress', -13.4, 13, None))
    v.site.mark(world, 'home.crest_10', -1.8, 11.2, 4.05)
    v.finish(world)

    v = start('casa_vieja', 'Crest Drive', 938, -1, 'med', '#eec6a6', '#4a6a58', view='s', seed=11)
    v.block(3.5, 11.5, 3.6, 12, 0.6, 4.1, 'terrace', '#d9c3a0', PAVING, glass=False)
    v.block(-11, 11, 12, 20, 4.22, 7.6, 'hip')
    v.block(-11, -5, 9, 15, 4.22, 10.8, 'hip')
    v.opening('s', 0, 7.5, 0.03, 5.2, 2.4, 'garage', '#8a5a3a')
    v.opening('s', 1, 1.0, 0.03, 1.4, 2.4, 'door', '#4a6a58')
    v.build()
    driveway(v.m, v.site, 4.8, 10.4, 3.6, 0.6)
    n = 0.3 * math.ceil((4.1 - 0.1) / 0.19)
    stairs(v.m, 1.6, 8.6 - n, 0.12, 4.1, 2.2, colour='#dcc9a6')
    v.m.box(PAVING, (1.6, 10.3, -1), (2.2, 3.4, 5.1), colour='#dcc9a6', faces='sewt')
    v.m.box(PAVING, (1.6, (8.6 - n) / 2, -0.8), (2.2, 8.6 - n, 0.92), colour='#dcc9a6', faces='sewt')
    terrace(v, -12, 0.4, 3.2, 12, 4.1, (-10, -2.6, 4.0, 7.6), 'sew')
    greens(world, v, ('bloom', 0, 2.2, None), ('bloom', -4, 2.0, None), ('bloom', -8, 2.0, None), ('cypress', 12.4, 8, None), ('cypress', 12.6, 12, None), ('lounger', -4, 9.4, 4.1, 180), ('parasol', -2.4, 9.6, 4.1), ('citrus', -11, 8.4, 4.1), ('citrus', 5, 10, 4.24, 0, 0.6))
    v.site.mark(world, 'home.crest_11', 1.0, 11.2, 4.2)
    v.finish(world)

    # 12. A slim tower of glass on the steepest plot of the observatory road
    v = start('the_needle', 'Observatory Road', 70, -1, 'modern', '#e9e7e1', '#2f3437', seed=12)
    v.block(-6, 6, 7.5, 16, 0.0, 6.8, 'flat')
    v.block(-9, 7, 9, 19, -3.4, -0.1, 'terrace')
    v.block(-7, 9, 11, 22, -6.9, -3.5, 'terrace', '#b5855a', BOARDS)
    v.opening('s', 0, 2.6, 0.03, 5.0, 2.5, 'slats')
    v.opening('s', 0, -3.6, 0.03, 1.3, 2.5, 'door', '#3b3f42')
    v.build()
    terrace(v, -8, 7, 1.6, 7.5, -0.02, edges='ew')
    driveway(v.m, v.site, 0, 5.4, 1.7, -0.02)
    terrace(v, -9, 9, 22, 29.5, -7.0, (-7, 4, 25, 29), 'new')
    greens(world, v, ('palm_low', -6.6, 4, 0), ('agave', -4, 2.6, 0), ('lounger', 5.8, 26.5, -7), ('lounger', 7.2, 26.5, -7), ('chair_white', -5, 17.6, 0.03), ('chair_white', -3.6, 17.6, 0.03), ('cypress', 8, 23, -7))
    v.site.mark(world, 'home.crest_12', -3.6, 6.8, 0)
    v.finish(world)
    mansion(world, used)
    hill_houses(world, used)



def hill_houses(world, used):
    """More villas along the hill roads, wherever the ground allows one: a floor
    at the road, one below it, a pool terrace, sometimes a tower or a top floor."""
    lay_bys = shapely.union_all([Point(at).buffer(length / 2 + 12) for _, at, _, length, _ in PULLOUTS])
    taken = P.taken().union(lay_bys)
    shapely.prepare(taken)
    r = random.Random(77)
    count = 0
    for road, side, start, stop in (('Crest Drive', -1, 30, 1000), ('Crest Drive', 1, 330, 1090), ('Canyon Road', 1, 30, 480), ('Canyon Road', -1, 60, 480),
                                    ('Observatory Road', -1, 30, 330), ('Observatory Road', 1, 30, 330)):
        s = float(start)
        while s < min(stop, road_length(road) - 20):
            site = roadside(road, s, side)
            lot = site.area(-14.5, 14.5, 0.5, 30)
            z = site.h(np.array([-9.0, 0, 9, -9, 0, 9]), np.array([10.0, 10, 10, 24, 24, 24]))
            if taken.intersects(lot) or any(lot.intersects(q) for q in used) or not (-10.0 < z.min() and z[:3].max() < 1.8 and z.max() < 1.8):
                s += 6
                continue
            used.append(lot)
            count += 1
            s += 29 + r.uniform(3, 18)                          # open hill between the neighbours
            modern = count % 3 != 0
            colour = r.choice(('#f5f2ea', '#e6dfd2', '#d9cdb8', '#c9c9c2') if modern else ('#f3dcb8', '#eec6a6', '#f7ead2', '#e8b78f'))
            v = Villa(f'ho_crest_hill_{count:02}', site, 'modern' if modern else 'med', colour, '#3b3f42' if modern else r.choice(('#8a4f35', '#3f6a7a', '#5f7f6a')), seed=40 + count)
            f = max(0.2, site.span(-12, 12, 6, 16)[1] + 0.12)
            g = r.choice((-1, 1))                               # which side the garage is on
            w0, w1, deep = r.uniform(9.5, 12), r.uniform(9, 12), r.uniform(7.5, 9.5)
            y0 = r.uniform(7.6, 9)
            y1 = y0 + deep
            v.block(-w0, w1, y0, y1, f, f + 3.4, 'flat' if modern else 'hip')
            v.block(-w0 - 1, w1 + 1, y0 + 2, y1 + 3.4, f - 3.5, f - 0.1, 'terrace', r.choice((colour, '#d9d2c4')))
            t0, t1 = sorted((-g * 2.0, -g * 8.6))
            if modern and r.random() < 0.7:                     # a timber box on top
                v.block(t0, t1, y0 + 0.8, y1 + 1.0, f + 3.76, f + 6.8, 'flat', r.choice(('#a8784e', '#6f5a48', '#c9c4b8')), BOARDS)
            elif not modern:
                v.block(t0 + 1.4, t1 - 0.6, y0 - 1.0, y0 + 4.0, f - 0.4, f + 6.6, 'hip')
            gate = g * 5.8
            door = -g * 0.9
            v.opening('s', 0, gate, 0.03, 5.2, 2.5, 'slats' if modern else 'garage', '#ffffff' if modern else '#8a5a3a')
            v.opening('s', 0, door, 0.03, 1.4, 2.4, 'door', r.choice(DOORS))
            p0, p1 = y1 + 3.4, y1 + 13.2
            low = f - 3.6                                   # the pool: one floor down, or level where the hill is high
            if site.span(-12.5, 12.5, p0, p1)[1] > low:
                low = f + 0.02
                v.gates.append((0.0, p0, low, 6.0))
            v.build()
            terrace(v, -w0 - 1, w1 + 1, 1.8, y0, f - 0.02, edges='ew')
            driveway(v.m, site, gate - 3, gate + 3, 1.9, f - 0.02)
            street_wall(v, -w0 - 1.2, w1 + 1.2, gate, 6.4)
            hx = -g * r.uniform(2, 4)
            terrace(v, -12.5, 12.5, p0, p1, low, (hx - 5, hx + 5, p1 - 5, p1 - 0.8), 'new')
            pool_side(world, v, -11.4, 11.4, p0, p1 - 5.4, low)
            palms = ('palm_tall', 'palm_low', 'cypress', 'olive', 'citrus')
            greens(world, v, *((r.choice(palms), -g * x, r.uniform(2.8, 4.4), f, r.uniform(0, 360), 0.85) for x in (5.2, 9.4)),
                   *(('bloom', -g * x, 1.9, f - 0.1, r.uniform(0, 360)) for x in (3.2, 7.4)),
                   *(('lounger', hx - g * 0 + g * (6.2 + q * 1.3), p1 - 2.6, low, r.uniform(-6, 6)) for q in range(2)), ('parasol', hx + g * 7.6, p1 - 4.2, low),
                   (r.choice(palms), -11, p1 - 1.4, low), (r.choice(palms), 11.2, p1 - 1.2, low))
            site.mark(world, f'home.hill_{count}', door, y0 - 0.9, f)
            v.finish(world)
    print(f'  The Crest: {count} more villas')


def fountain(m, x, y, z, radius, colour):
    ring = Point(x, y).buffer(radius, 5)
    m.prism(PAVING, ring.difference(Point(x, y).buffer(radius - 0.3, 5)), z - 0.1, z + 0.55, PAVING, colour, colour)
    inner = radius - 0.3
    for k in range(20):
        a, b = k * math.tau / 20, (k + 1) * math.tau / 20
        u0, v0, u1, v1 = OPEN.uv('pool', inset=3)
        uc, vc, h = (u0 + u1) / 2, 1 - (v0 + v1) / 2, (u1 - u0) / 2
        m.tris(OPEN.name, [(x, y, z + 0.4), (x + inner * math.cos(a), y + inner * math.sin(a), z + 0.4), (x + inner * math.cos(b), y + inner * math.sin(b), z + 0.4)],
               [(uc, vc), (uc + h * math.cos(a), vc + h * math.sin(a)), (uc + h * math.cos(b), vc + h * math.sin(b))], role=NOCOL)
    m.tube(PAVING, [(x, y, z), (x, y, z + 1.1), (x, y, z + 1.25), (x, y, z + 1.4)], [0.3, 0.2, radius * 0.42, radius * 0.45], 10, colour, SOLID)
    m.tube(PAVING, [(x, y, z + 1.3), (x, y, z + 2.0), (x, y, z + 2.1), (x, y, z + 2.2)], [0.14, 0.1, radius * 0.2, radius * 0.22], 8, colour)


def mansion(world, used):
    """The Belmonte estate: a colonnade, a ring drive with a fountain, wings with
    tiled roofs, a long pool and a wall round all of it. Somebody owns this city."""
    site = roadside('Crest Drive', 618, 1)
    v = Villa('ho_crest_belmonte_estate', site, 'med', '#faf0dc', '#7a5a34', seed=20)
    used.append(site.area(-30, 30, 0.5, 58))
    f = site.span(-20, 20, 14, 18)[1] + 0.3
    v.block(-13, 13, 18, 30, f, f + 7.6, 'none')
    v.block(-26, -13, 20, 31, f, f + 4.2, 'hip')
    v.block(13, 26, 20, 31, f, f + 4.2, 'hip')
    v.block(-28, -17, 4, 14, f - 0.6, f + 2.9, 'hip')           # four cars
    v.block(-24, 24, 22, 33, f - 3.9, f - 0.1, 'terrace')
    v.gates += [(22.4, 33, f + 0.02, 1.9), (22.0, 48, f - 4.0, 1.6)]            # where the garden stairs come up
    v.opening('s', 0, 0, 0.03, 2.6, 3.4, 'door', '#6f3f28')
    for k in range(2):
        v.opening('e', 3, 6.6 + k * 4.7, 0.03, 4.1, 2.4, 'garage', '#7a5a34')
    v.build()
    m = v.m
    # hipped roof with a terrace cut in the middle, and a cornice
    hip(m, -13, 13, 18, 30, f + 7.6, 2.6, 0.9, TILE, '#ffffff', '#fdf6e6')
    m.box('plain', (0, 24, f + 7.25), (26.5, 12.5, 0.3), colour='#fdf6e6', faces='nsewb', role=NOCOL)
    # portico: six columns two floors high and a pediment
    m.box(PAVING, (0, 16, f - 3), (15, 4, 2.98), colour='#e9dcc2', faces='sewt', grade=(0.6, 1))
    for x in (-6.6, -4.0, -1.7, 1.7, 4.0, 6.6):
        m.tube(STUCCO, [(x, 14.6, f), (x, 14.6, f + 6.4)], [0.42, 0.34], 10, '#fffaf0', SOLID, caps=False)
        for z, s in ((f, 1.05), (f + 6.35, 1.0)):
            m.box('plain', (x, 14.6, z), (s, s, 0.22), colour='#fffaf0', role=NOCOL)
    m.box(STUCCO, (0, 16.0, f + 6.55), (15.4, 4.2, 0.8), colour='#fffaf0', faces='nsewtb')
    gable(m, -7.7, 7.7, 13.9, 19, f + 7.35, 2.2, 0.3, 'y', TILE, '#ffffff', STUCCO, '#fffaf0', '#fdf6e6')
    stairs(m, 0, 14 - 0.3 * 4, f - 0.72, f - 0.02, 9, colour='#e9dcc2')
    # forecourt with a ring drive round the fountain
    court = f - 0.7
    terrace(v, -28, 28, 1.6, 14.02, court)
    terrace(v, -28, -7.5, 14, 20, court)
    terrace(v, 7.5, 28, 14, 20, court)
    for s in (-1, 1):
        driveway(m, site, s * 12 - 3, s * 12 + 3, 1.7, court)
    ring = Point(0, 7.4)
    m.poly(GRASS, ring.buffer(4.0, 8), court + 0.12, LAWN, NOCOL)
    m.prism(PAVING, ring.buffer(4.25, 8).difference(ring.buffer(4.0, 8)), court - 0.2, court + 0.2, PAVING, '#e9dcc2', '#e9dcc2')
    fountain(m, 0, 7.4, court + 0.05, 2.5, '#efe3cb')
    for a, b, gate in ((-29, 0, -12), (0, 29, 12)):
        street_wall(v, a, b, gate, 6.6, high=2.3)
    for s in (-1, 1):
        x = s * 28.6
        for k in range(10):                                     # side walls step down the hill
            y = 2.5 + k * 4
            low, top = site.span(x - 0.3, x + 0.3, y - 2, y + 2)
            m.box(STUCCO, (x, y, low - 0.7), (0.35, 4, top - low + 3), colour=v.colour, faces='nsewt', grade=(0.72, 1))
    # behind: a balcony on columns, the pool terrace one floor down, a garden below it
    for x in np.linspace(-11, 11, 6):
        m.box(STUCCO, (x, 32.4, f), (0.5, 0.5, 3.6), colour='#fffaf0', faces='nsew')
    m.box(PAVING, (0, 31.5, f + 3.6), (24, 3, 0.35), colour='#e9dcc2', faces='nsewtb')
    rail(m, [(-12, 30, f + 3.95), (-12, 32.9, f + 3.95), (12, 32.9, f + 3.95), (12, 30, f + 3.95)], 1.05, '#fdf6e6', posts=3)
    d = f - 4.0
    terrace(v, -27, 27, 33, 48, d, (-13, 13, 38, 45), 'new')
    terrace(v, -24, 24, 48, 56, d - 3.4, garden=True)
    stairs(m, 22.4, 33.15 + 0.3 * 22, d, f + 0.02, 1.9, 180, colour='#e9dcc2', deep=4.2)
    stairs(m, 22.0, 48.0 + 0.3 * 18, d - 3.4, d, 1.6, 180, colour='#e9dcc2', deep=3.6)
    for x, y, z in ((-21, 41, d), (21, 41, d)):                 # pavilions beside the pool
        for sx in (-2, 2):
            for sy in (-2, 2):
                m.box(STUCCO, (x + sx, y + sy, z), (0.36, 0.36, 2.7), colour='#fffaf0', faces='nsew')
        hip(m, x - 2.2, x + 2.2, y - 2.2, y + 1.99 + 0.2, z + 2.7, 1.1, 0.4, TILE, '#ffffff', '#fdf6e6')
        m.box('plain', (x, y, z), (2.2, 0.9, 0.45), colour='#f4ead6')
        m.box('plain', (x, y + 0.5, z + 0.4), (2.2, 0.25, 0.5), colour='#f4ead6', role=NOCOL)
    greens(world, v, *[('palm_tall', s * x, y, z) for s in (-1, 1) for x, y, z in ((8, 3.6, court), (17, 36, d), (26, 46.6, d))],
           *[('cypress', s * x, 50, d - 3.4) for s in (-1, 1) for x in (4, 9, 14, 19)], *[('cypress', s * 9.2, 16.4, court) for s in (-1, 1)],
           *[('lounger', -9 + k * 2.2, 46.6, d, 180) for k in range(9)], ('parasol', -15, 45.6, d), ('parasol', 15, 45.6, d),
           *[('bloom', s * x, 19.4, court) for s in (-1, 1) for x in (15, 19, 23)], *[('flowers', 3.4 * math.cos(a), 7.4 + 3.4 * math.sin(a), court + 0.12) for a in np.arange(0, 6.2, 0.7)],
           ('lamp', 5.2, 12.4, court), ('lamp', -5.2, 12.4, court), ('lamp', 17, 3, court), ('lamp', -16, 3, court), ('olive', 23, 8, court), ('olive', 23, 14, court))
    site.mark(world, 'place.mansion', 0, 16, f)
    site.mark(world, 'home.crest_belmonte', 0, 17, f)
    site.mark(world, 'garage.mansion', -14, 9, court, 0)
    v.finish(world, World.light('#ffd9a0', 1.6, 12, (0, 13.5, 4.5)))
    for k, (x, y, z) in enumerate(((0, 41.5, d + 1.2), (-12, 3, court + 2.6), (12, 3, court + 2.6))):
        world.place(world.model(f'ho_belmonte_lamp_{k + 1}', soften(Mesh().box('plain', (0, 0, 0), (0.22, 0.22, 0.3), colour='#fff0cc', role=NOCOL))),
                    (*site.out(x, y), site.z + z), group='The Crest/Belmonte Estate', light=World.light(('#7fe0e8', '#ffd9a0', '#ffd9a0')[k], 1.2, 12, (0, 0, 0)))


# --- The observatory, the letters, the mast, the viewpoints --------------------------------------

def dome(m, x, y, z, radius, sides=24, rings=7, colour='#fbf9f2', slit=True, turn=-70.0):
    a = np.linspace(0, math.tau, sides + 1)
    e = np.linspace(0, math.pi / 2, rings + 1)

    def p(i, j, r=radius):
        return np.array([x + r * math.cos(e[i]) * math.cos(a[j]), y + r * math.cos(e[i]) * math.sin(a[j]), z + r * math.sin(e[i])])
    for j in range(sides):
        for i in range(rings):
            k = (0.86, 0.94)[j % 2]
            q = [p(i, j), p(i, j + 1), p(i + 1, j + 1), p(i + 1, j)]
            if i == rings - 1:
                m.tris(STUCCO, q[:3], np.array([(0, 0), (1, 0), (0.5, -1)]), rgb(colour) * k)
            else:
                m.quad(STUCCO, *q, colour=rgb(colour) * k)
    if not slit:
        return
    t = math.radians(turn)
    d, s = np.array([math.cos(t), math.sin(t), 0]), np.array([-math.sin(t), math.cos(t), 0])
    ang = np.linspace(0.18, math.pi / 2 + 0.25, 9)
    for a0, a1 in zip(ang, ang[1:]):
        def q(an, off, r):
            return np.array([x, y, z]) + d * math.cos(an) * r + np.array([0, 0, math.sin(an) * r]) + s * off
        w, r0, r1 = radius * 0.13, radius * 1.012, radius * 1.05
        m.quad('plain', q(a0, -w, r0), q(a0, w, r0), q(a1, w, r0), q(a1, -w, r0), colour='#23282c', role=NOCOL)
        for o in (-1, 1):
            b0, b1 = sorted((o * w, o * w * 1.35))
            m.quad('plain', q(a0, b0, r1), q(a0, b1, r1), q(a1, b1, r1), q(a1, b0, r1), colour='#e9e2d0', role=NOCOL)
            for b, flip in ((b0, 1), (b1, 0)):
                c = [q(a0, b, r1), q(a1, b, r1), q(a1, b, radius * 0.99), q(a0, b, radius * 0.99)]
                m.quad('plain', *(c if not flip else c[::-1]), colour='#c9bfa8', role=NOCOL)


def drum(m, x, y, z0, z1, radius, sides, hole, colour, trim, start=0.0):
    """A many-sided round wall with an opening in each side (None: plain)."""
    pts = [(x + radius * math.cos(start + k * math.tau / sides), y + radius * math.sin(start + k * math.tau / sides)) for k in range(sides)]
    for a, b in zip(pts, pts[1:] + pts[:1]):
        n = math.dist(a, b)
        facade(m, STUCCO, a, b, z0, z1, [(n / 2, *hole)] if hole else [], colour, trim, 0.35)
    for r, za, h in ((radius + 0.25, z0 + 0.0, 0.7), (radius + 0.35, z1 - 0.5, 0.5)):
        ring = Point(x, y).buffer(r, max(3, sides // 4))
        m.prism('plain', ring, za, za + h, 'plain', trim, trim, role=NOCOL)


def observatory(world):
    """White domes on the ridge, a long terrace with a parapet, the best view in town."""
    x, y, w, d, turn = P.LOTS['observatory']
    site = Site(x, y, turn)
    m = Mesh()
    white, stone, bronze = '#f8f4ea', '#e4d8c0', '#a9824a'
    group = 'The Crest/Observatory'
    # ground: terrace, forecourt lawns, car park, the way in from the road
    t = 0.6
    terrace_y = -47.0
    deck(m, site, -48, 24, terrace_y, -8, t, None, PAVING, '#e6dac4', PAVING, '#d5c8b0', lip=False)
    for k in range(12):                                         # blind arches in the wall that holds the terrace up
        ax = -45 + k * 6.0
        low = float(site.h(ax, terrace_y - 0.4))
        if low < t - 1.6:
            m.box('plain', (ax, terrace_y - 0.03, low - 0.5), (3.6, 0.1, t - 1.0 - low), colour='#8f826c', faces='s', role=NOCOL)
        m.box(PAVING, (ax + 3.0, terrace_y - 0.25, low - 1.0), (0.9, 0.5, t - low + 1.0), colour='#d5c8b0', faces='sewt', grade=(0.7, 1))
    for a, b in (((24, terrace_y), (-48, terrace_y)), ((-48, terrace_y), (-48, -8)), ((24, -14), (24, terrace_y))):
        n = math.dist(a, b)
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        m.box(PAVING, (*mid, t), (n, 0.4, 0.22), ang, stone, faces='nsewt')
        m.box(PAVING, (*mid, t + 0.82), (n + 0.3, 0.5, 0.16), ang, stone, faces='nsewtb')
        m.box('plain', (*mid, t), (n, 0.2, 0.9), ang, role=COL)
        count = int(n / 0.55)
        for k in range(count + 1):                              # balusters, a pier every eleventh
            q = (a[0] + (b[0] - a[0]) * k / count, a[1] + (b[1] - a[1]) * k / count)
            big = k % 11 == 0
            s = 0.55 if big else 0.16
            m.box(PAVING if big else 'plain', (*q, t + (0 if big else 0.22)), (s, s, 1.1 if big else 0.6), ang, stone, NOCOL, faces='nsewt' if big else 'ns')
    m.poly(PAVING, box(24, -40, 52, 32), 0.07, '#9a968e', NOCOL, cell=14)
    sheet(m, PAVING, [51.8, 56, 60], [-14.5, -10, -5.5], lambda a, b: site.h(a, b) + np.where(a < 53, 0.07, -0.08), '#9a968e', 0.3)
    for k in range(9):
        for lx in (31.2, 46.6):
            m.box('plain', (lx, -34 + k * 3.0 if lx < 40 else 0 + k * 3.0, 0.09), (5.0, 0.12, 0.012), colour=WHITE, faces='t', role=NOCOL)
    m.poly(GRASS, box(-50, 26, 22, 39).union(box(-50, -7.9, -38, 26)), 0.06, LAWN, NOCOL, cell=12)
    m.poly(PAVING, box(-38, -7.9, 24, 26), 0.05, '#dccfb8', NOCOL, cell=14)
    stairs(m, 22, -7.98 + 1.2, 0.07, t, 4, 180, colour='#e6dac4')
    # the building: a great drum, a front with columns, two wings, two small domes
    f, bx, by = t + 0.02, -12.0, 8.0
    volume(m, bx - 27, bx + 27, by - 7, by + 7, f - 0.8, f + 6.0, STUCCO, white,
           [(bx + s * (12.6 + 3.6 * k), 1.6, 1.5, 3.6, 'glass') for s in (-1, 1) for k in range(4)],
           [], [(bx + s * (12.6 + 3.6 * k), 1.6, 1.5, 3.6, 'glass') for s in (-1, 1) for k in range(4)], [], trim=bronze, deep=0.35, roof='#e0d6c4', parapet=1.0, coping=stone)
    m.box('plain', (bx, by, f + 5.75), (54.5, 14.5, 0.35), colour=stone, faces='nsewb', role=NOCOL)
    for s in (-1, 1):
        for k in range(5):                                      # flat pilasters between the tall windows
            for face in (-1, 1):
                m.box(STUCCO, (bx + s * (10.8 + 3.6 * k), by + face * 7.1, f - 0.8), (0.8, 0.22, 6.6), colour=white, faces='nsew', grade=(0.84, 1), role=NOCOL)
        ex = bx + s * 29.5
        drum(m, ex, by, f - 0.8, f + 6.8, 5.6, 12, (2.2, 1.2, 3.0, 'glass'), white, stone)
        dome(m, ex, by, f + 6.8, 5.0, 16, 5, turn=-90 + s * 20)
    drum(m, bx, by, f - 0.8, f + 10.4, 10.6, 16, (6.9, 2.0, 2.2, 'glass'), white, stone, math.pi / 16)
    m.prism('plain', Point(bx, by).buffer(10.2, 6), f + 10.4, f + 11.2, 'plain', bronze, bronze, role=NOCOL)
    dome(m, bx, by, f + 11.1, 9.9, 28, 8)
    # entrance
    px0, px1, py = bx - 6.4, bx + 6.4, by - 14.0
    m.box(PAVING, (bx, (py + by - 7) / 2, 0), (12.8, by - 7 - py, f + 0.32), colour=stone, faces='sewt')
    facade(m, STUCCO, (px0, by - 9.9), (px1, by - 9.9), f + 0.3, f + 6.4, [(3.0, 0.02, 1.7, 3.4, 'door_glass', '#b98a4a'), (6.4, 0.02, 2.0, 3.8, 'door_glass', '#b98a4a'), (9.8, 0.02, 1.7, 3.4, 'door_glass', '#b98a4a')], white, bronze, 0.4)
    m.box(STUCCO, (bx, by - 8.4, f + 0.3), (12.8, 3.0, 6.1), colour=white, faces='ew')
    for k in range(6):
        cx = px0 + 0.7 + k * (px1 - px0 - 1.4) / 5
        m.tube(STUCCO, [(cx, py + 0.8, f + 0.3), (cx, py + 0.8, f + 5.9)], [0.42, 0.35], 10, white, SOLID, caps=False)
        m.box('plain', (cx, py + 0.8, f + 0.3), (1.0, 1.0, 0.25), colour=stone, role=NOCOL)
        m.box('plain', (cx, py + 0.8, f + 5.75), (0.95, 0.95, 0.25), colour=stone, role=NOCOL)
    m.box(STUCCO, (bx, (py + by - 7) / 2 - 0.1, f + 6.0), (13.4, by - 7 - py + 0.6, 1.3), colour=white, faces='nsewtb')
    m.box('plain', (bx, (py + by - 7) / 2 - 0.1, f + 7.3), (13.9, by - 7 - py + 1.0, 0.22), colour=stone, role=NOCOL)
    m.quad(SIGN.name, (bx - 6.2, py - 0.43, f + 6.22), (bx + 6.2, py - 0.43, f + 6.22), (bx + 6.2, py - 0.43, f + 7.16), (bx - 6.2, py - 0.43, f + 7.16), SIGN.uv('observatory'), role=NOCOL)
    m.box(PAVING, (bx, (py - 8) / 2, -0.4), (12.8, py + 8, t + 0.4), colour='#e6dac4')          # the terrace reaches the front door
    stairs(m, bx, py - 0.6, f - 0.02, f + 0.32, 10, colour=stone)
    # up to the roof walk, on the north side
    # and over its parapet: a landing level with the coping, a few steps down inside
    top = f + 7.1
    run = 0.3 * math.ceil((top - 0.06) / 0.19 - 0.05)
    wall_stairs(m, bx + 11.0 + run, by + 7.1, 0.06, top, 1.8, -1, lambda a, b: 0.0, stone, 2.2, bronze)
    stairs(m, bx + 9.9, by + 6.95 - 1.8, f + 6.0, top, 2.0, colour=stone, deep=0.05)
    # a sundial with a bronze ring in the middle of the terrace
    cx, cy = -12, -28
    m.prism(PAVING, Point(cx, cy).buffer(3.4, 6), t - 0.1, t + 0.3, PAVING, stone, stone)
    m.prism(PAVING, Point(cx, cy).buffer(1.1, 4), t + 0.3, t + 1.3, PAVING, white, white)
    for tilt in (0.0, 1.1, 2.1):
        ring = [(cx + 1.7 * math.cos(q) * math.cos(tilt), cy + 1.7 * math.cos(q) * math.sin(tilt), t + 3.1 + 1.7 * math.sin(q)) for q in np.linspace(0, math.tau, 21)]
        m.tube('plain', ring, 0.05, 4, '#b98a4a', caps=False)
    m.tube('plain', [(cx, cy, t + 1.2), (cx + 0.6, cy + 0.6, t + 4.9)], 0.04, 4, '#b98a4a')
    # four garden beds with paths between them make the terrace a place to stroll
    for s in (-1, 1):
        for y0, y1 in ((-40.5, -30.5), (-25.5, -14.5)):
            x0, x1 = sorted((cx + s * 7.5, cx + s * 29.5))
            m.box(PAVING, ((x0 + x1) / 2, (y0 + y1) / 2, t - 0.05), (x1 - x0, y1 - y0, 0.35), colour=stone, faces='nsew')
            m.poly(GRASS, box(x0, y0, x1, y1), t + 0.3, LAWN)
            for a, b in (((x0 + 0.5, y0 + 0.5), (x1 - 0.5, y0 + 0.5)), ((x1 - 0.5, y0 + 1), (x1 - 0.5, y1 - 1)), ((x1 - 0.5, y1 - 0.5), (x0 + 0.5, y1 - 0.5)), ((x0 + 0.5, y1 - 1), (x0 + 0.5, y0 + 1))):
                hedge(m, a, b, t + 0.3, 0.55, 0.7, int(x0 + y0))
            for k in range(3):
                bx_, by_ = x0 + 4 + k * 7, (y0 + y1) / 2
                site.prop(world, ('ho_palm_tall', 'ho_bloom', 'ho_palm_tall')[k], bx_, by_, t + 0.25, k * 80)
                site.prop(world, 'ho_flowers', bx_ + 2, by_ + 2, t + 0.3, k * 40)
                site.prop(world, 'ho_flowers', bx_ + 2, by_ - 2, t + 0.3, k * 70)
    for k in range(7):
        site.prop(world, 'ho_telescope', -42 + k * 10, terrace_y + 1.0, t, 0)
        if k < 6:
            site.prop(world, 'ho_bench', -37 + k * 10, terrace_y + 3.4, t, 180)
    for k, lx in enumerate((-46, -33, -18, -6, 10, 22)):
        site.prop(world, 'ho_lamp', lx, -28 if 0 < k < 5 else terrace_y + 1.6, t)
    for lx, ly in ((-44, 14), (-44, 2), (-30, 32), (-14, 33), (4, 32), (18, 33)):
        site.prop(world, 'ho_cypress' if ly > 20 else 'ho_olive', lx, ly, None, lx * 9, 1.0)
    for s in (-1, 1):
        for k in range(3):
            hx = bx + s * (10 + k * 7.4)
            hedge(m, (hx - 2.8, by - 9.4), (hx + 2.8, by - 9.4), 0.05, 0.7, 0.8, k)
    for sx in (27, 50):
        for ly in (-30, 8, 28):
            site.prop(world, 'ho_lamp', sx, ly, 0.07)
    site.register(world, '#efe6d2', (bx - 27, bx + 27, by - 7, by + 7), (bx - 10, bx + 10, by - 10, by + 10), (px0, px1, py, by - 7))
    site.mark(world, 'place.observatory', bx, py - 2.5, f)
    site.mark(world, 'place.observatory_terrace', -12, terrace_y + 2.5, t, -90)
    site.mark(world, 'park.observatory', 38, -10, 0.1, 180)
    reach(m, LANDMARK, SOLID)
    site.place(world, 'ho_observatory', m, group, World.light('#ffdca8', 1.4, 12, (bx, py - 1.5, 5)))
    for k, (lx, ly) in enumerate(((-40, -40), (16, -40), (38, 0))):
        world.place(world.model(f'ho_observatory_lamp_{k + 1}', soften(Mesh().box('plain', (0, 0, 0), (0.24, 0.24, 0.3), colour='#fff0cc', role=NOCOL))),
                    (*site.out(lx, ly), site.z + t + 2.7), group=group, light=World.light('#ffd9a0', 1.0, 12, (0, 0, 0)))


GLYPHS = {  # strokes on a grid 4 wide, 6 high
    'M': [[(0, 0), (0, 6)], [(4, 0), (4, 6)], [(0, 5.6), (2, 2.2), (4, 5.6)]],
    'E': [[(0, 0), (0, 6)], [(-0.45, 5.55), (3.4, 5.55)], [(0, 3), (2.8, 3)], [(-0.45, 0.45), (3.4, 0.45)]],
    'R': [[(0, 0), (0, 6)], [(-0.45, 5.55), (2.6, 5.55), (3.3, 4.9), (3.3, 3.6), (2.6, 2.95), (0, 2.95)], [(1.6, 2.95), (3.6, 0)]],
    'I': [[(0.45, 0), (0.45, 6)]],
    'D': [[(0, 0), (0, 6)], [(-0.45, 5.55), (2.2, 5.55), (3.5, 4.3), (3.5, 1.7), (2.2, 0.45), (-0.45, 0.45)]],
    'A': [[(0, 0), (1.9, 6)], [(3.8, 0), (1.9, 6)], [(0.8, 1.9), (3.0, 1.9)]],
    'N': [[(0, 0), (0, 6)], [(3.6, 0), (3.6, 6)], [(0.1, 5.7), (3.5, 0.3)]],
}


def hillside_letters(world):
    x, y, w, d, turn = P.LOTS['letters']
    unit, gap = 4.7, 1.35
    word = 'MERIDIAN'
    wide = {k: max(p[0] for s in v for p in s) for k, v in GLYPHS.items()}
    total = sum(wide[k] + gap for k in word) * unit
    at = -total / 2
    r = random.Random(6)
    for k, letter in enumerate(word):
        n = wide[letter] * unit
        site = Site(x + at + n / 2, y - 6 + r.uniform(-1.2, 1.2), r.uniform(-2.5, 2.5))
        low, high = site.span(-n / 2, n / 2, -1.5, 1.5)
        base = high + 1.4
        shape = shapely.union_all([LineString([(a * unit - n / 2, b * unit) for a, b in s]).buffer(0.45 * unit, cap_style='flat', join_style='mitre') for s in GLYPHS[letter]])
        shape = shape.intersection(box(-n, 0, n, 6 * unit))
        flat = Mesh().prism(BOARDS, shape, 0, 1.0, BOARDS, '#e9e6dc', '#fffdf6', bottom=True)
        m = Mesh()
        for (role, mat), chunks in flat.parts.items():          # stand it up: its face to the south
            for p, uv, c in chunks:
                m.tris(mat, np.column_stack([p[:, 0], 0.5 - p[:, 2], p[:, 1] + base]), uv, c, LANDMARK)
        for s in np.linspace(-n / 2 + 0.6, n / 2 - 0.6, 3 if n > 4 else 2):
            m.box('plain', (s, 0.75, float(site.h(s, 0.75)) - 0.8), (0.3, 0.3, base + 20 - float(site.h(s, 0.75))), colour='#8a8f90', faces='nsew', role=NOCOL)
            m.tube('plain', [(s, 5.5, float(site.h(s, 5.5)) - 0.5), (s, 0.8, base + 17)], 0.16, 4, '#8a8f90', caps=False)
            m.tube('plain', [(s, 3.2, float(site.h(s, 3.2)) - 0.5), (s, 0.8, base + 8)], 0.13, 4, '#8a8f90', caps=False)
        site.place(world, f'ho_letter_{k + 1}_{letter.lower()}', m, 'The Crest/Hillside letters', World.light('#fff2d8', 2.4, 12, (0, -5, 6)) if k % 2 == 0 else None)
        at += n + gap * unit


def radio_mast(world):
    site = roadside('Observatory Road', 212, -1)
    m = Mesh()
    low, high = site.span(-9, 9, 14, 30)
    f = high + 0.2
    deck(m, site, -9, 9, 14, 30, f, None, PAVING, '#c9bfae')
    # up the bank from the road, then along the wall to a gate in the fence
    base = site.span(8, 9.8, 11, 14)[1] + 0.1
    low = float(site.h(9, 1.0)) + 0.02
    n = max(1, math.ceil((base - low) / 0.19 - 0.05))
    stairs(m, 9, 1.0, low, base, 1.6, run=10.0 / n, colour='#bdb3a2', ground=site.h)
    m.box(PAVING, (9, 12.5, base - 4), (2.0, 3.0, 4), colour='#bdb3a2')
    gate = wall_stairs(m, 8, 14, base, f, 1.6, -1, site.h, '#bdb3a2', iron='#9aa3a2', out=-1)
    for path in gated([(-8.8, 14.2, f), (8.8, 14.2, f), (8.8, 29.8, f), (-8.8, 29.8, f), (-8.8, 14.2, f)], [(gate, 14.2, f, 1.5)]):
        rail(m, path, 2.2, '#9aa3a2', 'chain', 3)
    # lattice mast, red and white
    cx, cy, tall = -2.5, 23.0, 52.0
    levels = 13
    for k in range(levels):
        a, b = k / levels, (k + 1) / levels
        w0, w1 = 2.4 * (1 - a) + 0.35, 2.4 * (1 - b) + 0.35
        z0, z1 = f + tall * a, f + tall * b
        colour = ('#d2452f', '#f4f1ea')[k % 2]
        corner = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
        for i in range(4):
            p, q = corner[i], corner[(i + 1) % 4]
            m.tube('plain', [(cx + p[0] * w0 / 2, cy + p[1] * w0 / 2, z0), (cx + p[0] * w1 / 2, cy + p[1] * w1 / 2, z1)], 0.09, 4, colour, caps=False)
            m.tube('plain', [(cx + p[0] * w0 / 2, cy + p[1] * w0 / 2, z0), (cx + q[0] * w1 / 2, cy + q[1] * w1 / 2, z1)], 0.05, 3, colour, caps=False)
            m.tube('plain', [(cx + p[0] * w1 / 2, cy + p[1] * w1 / 2, z1), (cx + q[0] * w1 / 2, cy + q[1] * w1 / 2, z1)], 0.05, 3, colour, caps=False)
    m.box('plain', (cx, cy, f), (2.7, 2.7, 4), role=COL)
    m.tube('plain', [(cx, cy, f + tall), (cx, cy, f + tall + 5)], 0.06, 5, '#f4f1ea')
    m.box('plain', (cx, cy, f + tall + 5), (0.4, 0.4, 0.5), colour='#ff5a3c', role=NOCOL)
    for z, a in ((22, 200), (28, 300), (34, 250)):              # dishes
        t = math.radians(a)
        p = np.array([cx + 1.4 * math.cos(t), cy + 1.4 * math.sin(t), f + z])
        d = np.array([math.cos(t), math.sin(t), 0])
        m.tube('plain', [p, p + d * 0.35, p + d * 0.5], [0.3, 0.95, 1.05], 10, '#e9e6dc')
    # the hut and the generator
    volume(m, 2.5, 7.8, 21, 27, f, f + 2.9, STUCCO, '#d9cfb8', [(4, 0.03, 1.0, 2.1, 'door', '#5f7f6a'), (6.4, 1.2, 1.0, 0.9, 'vent')], [], [], [(24, 1.2, 1.2, 0.9, 'vent')], roof='#b5afa2', parapet=0.25)
    m.box('plain', (-6.8, 18, f), (2.2, 1.3, 1.3), colour='#5f7f6a', faces='nsewt', grade=(0.7, 1))
    panel(m, SIGN, 'notice', 3.6, 14.12, f + 0.9, 0.7, 0.9)
    site.prop(world, 'ho_aircon', 5.5, 24, f + 2.92)
    site.register(world, '#b9a58a', (2.5, 7.8, 21, 27))
    site.mark(world, 'place.radio_mast', 4, 19.5, f)
    reach(m, HORIZON, NOCOL)
    site.place(world, 'ho_radio_mast', m, 'The Crest/Radio mast', World.light('#ff5a3c', 2.0, 12, (cx, cy, min(60, f + tall + 5))))


def viewpoint(world, name, road, along, side, width, depth, used):
    """A lay-by with a wall to lean on, benches and a plaque of what you see."""
    site = roadside(road, along, side)
    used.append(site.area(-width / 2 - 2, width / 2 + 2, 0.5, depth + 4))
    m = Mesh()
    hw = width / 2
    f = site.span(-hw * 0.4, hw * 0.4, 0.5, depth)[1] + 0.05

    def level(x, y):                                            # from the road's own slope to the flat edge
        t = np.clip(y / 4.5, 0, 1)
        return np.maximum(site.h(x, y * 0) * (1 - t) + f * t, site.h(x, y)) - 0.09 * (y < 0) + 0.04
    sheet(m, PAVING, lines(-hw, hw, 4), [-0.5, 0.4, 2.4, 4.5], level, '#b9b0a0', 1.4)
    deck(m, site, -hw, hw, 4.5, depth, f + 0.04, None, PAVING, '#d9ccb2', PAVING, '#c9b99c')
    for a, b in (((-hw, depth), (hw, depth)), ((-hw, 5), (-hw, depth)), ((hw, 5), (hw, depth))):
        n = math.dist(a, b)
        t = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        m.box(PAVING, (*mid, f - 0.4), (n + 0.4, 0.45, 1.22), t, '#cdbb98', faces='nsewt', grade=(0.7, 1))
        m.box('plain', (*mid, f + 0.82), (n + 0.6, 0.6, 0.1), t, '#e6dac4', NOCOL)
    for k in range(3):
        site.prop(world, 'ho_bench', (k - 1) * width * 0.3, depth - 2.6, f + 0.04, 180)
    site.prop(world, 'ho_telescope', width * 0.15, depth - 0.9, f + 0.04, 180)
    site.prop(world, 'ho_telescope', -width * 0.15, depth - 0.9, f + 0.04, 180)
    slab(m, 'plain', ((0.75, depth - 0.95, f + 0.95), (-0.75, depth - 0.95, f + 0.95), (-0.75, depth - 0.35, f + 1.2), (0.75, depth - 0.35, f + 1.2))[::-1], 0.06, DARK, DARK, role=NOCOL)
    m.quad(SIGN.name, (0.7, depth - 0.96, f + 0.97), (-0.7, depth - 0.96, f + 0.97), (-0.7, depth - 0.36, f + 1.22), (0.7, depth - 0.36, f + 1.22), SIGN.uv('plate'), role=NOCOL)
    for s in (-1, 1):
        site.prop(world, 'ho_olive', s * (hw - 1.6), 6.4, f, s * 50, 0.9)
        site.prop(world, 'ho_agave', s * (hw - 3.6), 5.4, f)
    site.prop(world, 'ho_bin_green', hw - 1.2, 9, f, 90)
    site.prop(world, 'ho_lamp', -hw + 1.0, depth - 1.0, f)
    site.mark(world, f'place.{name}', 0, depth - 1.8, f, 90)
    site.place(world, f'ho_{name}', m, 'The Crest/Viewpoints')


def hill_lots():
    """The lots taken along the hill roads, found by building them into a world that is thrown away."""
    world, far = World(), Site.far
    world.model = lambda name, mesh, **more: name
    Site.far = Mesh()
    used = [P.lot_polygon('observatory', 8), P.lot_polygon('letters', 6)]
    crest_villas(world, used)
    Site.far = far
    return used + [roadside('Observatory Road', 212, -1).area(-12, 12, 0.5, 32)]


def build(world):
    Site.far = Mesh()
    make_props(world)
    southside(world)
    used = [P.lot_polygon('observatory', 8), P.lot_polygon('letters', 6)]
    viewpoint(world, 'viewpoint_bend', 'Crest Drive', 284, -1, 20, 11, used)
    viewpoint(world, 'viewpoint_canyon', 'Observatory Road', 300, 1, 24, 13, used)
    crest_villas(world, used)
    observatory(world)
    hillside_letters(world)
    radio_mast(world)
    vista_heights(world, used)
    world.place(world.model('ho_far_homes', Site.far), (0, 0, 0), group='Homes far away')
