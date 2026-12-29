"""Palm Shore and the coast: Halcyon Pier, Ocean Drive's front, the beach
bungalows behind it, the beach itself and the marina.

How it is made
- Buildings are built in their own frame: x to the right, the front at y = 0
  facing -y, the ground at the door at z = 0. `put` turns them to their street.
- Everything drawn is 'nocol'; plain 'col' boxes and ramps carry the player.
- `Parcels` walks along a street and hands out plots that fit between roads,
  named lots and the neighbours, so moving a road in plan.py moves the houses.
- Painted atlases (windows, signs, murals, cut-outs) are looked up by name.
"""
import math

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

import ground                   # noqa: F401 (its lawn texture is used on the sea front)
import plan
from kit import COL, MATERIALS, NOCOL, Mesh, World, cloud, image, material, rgb

FONTS = '/usr/share/fonts/truetype/'
GROUP = 'Palm Shore'
KERB = 0.15                     # pavements and plots above plan.height
FLOOR = 3.1                     # storey height


# --- Textures --------------------------------------------------------------------

def array(img):
    return np.asarray(img, float) / 255


def grain(img, amount=0.10, seed=3):
    """Photograph-like unevenness over a painted atlas."""
    a = array(img)
    n = cloud(a.shape[0], 8, 6, seed, 0.7)[:, :a.shape[1], None]
    a[..., :3] *= 1 - amount + 2 * amount * n
    return a


def plaster():
    n = 512
    a = 0.90 + 0.10 * cloud(n, 3, 6, 21, 0.6)
    streak = np.repeat(cloud(n, 32, 3, 8, 0.7)[:1], n, 0) * cloud(n, 3, 4, 5)       # rain marks
    a -= 0.16 * np.clip(streak - 0.27, 0, 1) * 2
    a += 0.035 * (np.random.default_rng(2).random((n, n)) - 0.5)
    patch = np.clip((cloud(n, 4, 5, 77) - 0.62) * 12, 0, 1)                          # repainted patches
    a = a * (1 - 0.02 * patch)
    warm = np.stack([a, a * 0.985, a * 0.955], -1)
    return warm


def boards():
    """Twelve painted boards, 20 cm each, running across the picture."""
    n, rows = 512, 12
    y = np.arange(n) * rows / n
    r = np.random.default_rng(5)
    tone = 0.80 + 0.17 * r.random(rows)
    a = tone[y.astype(int) % rows][:, None] * np.ones((1, n))
    fibre = np.array([np.interp(np.arange(n), np.linspace(0, n, 17), np.r_[q, q[:1]])
                      for q in r.random((n, 16))])
    a = a * (0.90 + 0.12 * fibre) * (0.92 + 0.12 * cloud(n, 4, 5, 9))
    gap = np.minimum(y % 1, 1 - y % 1)
    a *= np.where(gap < 0.045, 0.42, np.where(gap < 0.10, 0.86, 1.0))[:, None]
    for k in range(rows):                                                           # butt joints with nails
        x = int(r.integers(0, n))
        y0, y1 = int(k * n / rows) + 2, int((k + 1) * n / rows) - 2
        a[y0:y1, x:x + 3] *= 0.5
        for dx in (-9, 11):
            for yy in (y0 + 9, y1 - 11):
                a[yy:yy + 3, (x + dx) % n:(x + dx) % n + 3] *= 0.6
    return np.stack([a, a * 0.97, a * 0.92], -1)


def concrete():
    n = 512
    a = 0.80 + 0.2 * cloud(n, 4, 7, 31, 0.68)
    a -= 0.10 * np.clip((cloud(n, 6, 4, 90) - 0.6) * 6, 0, 1)
    a += 0.06 * (np.random.default_rng(4).random((n, n)) - 0.5)
    return np.stack([a, a * 0.985, a * 0.95], -1)


def clay_tiles():
    """Barrel tiles: 8 columns and 6 courses in 2.4 m."""
    n = 512
    t = np.arange(n) / n
    col, row = t * 8 % 1, t * 6 % 1
    round_ = 0.72 + 0.30 * np.sin(np.pi * col)
    lip = np.where(row > 0.92, 0.62, 0.90 + 0.12 * row)
    r = np.random.default_rng(6).random((6, 8))
    tone = 0.84 + 0.26 * r[(t * 6).astype(int)][:, (t * 8).astype(int)]
    a = round_[None] * lip[:, None] * tone * (0.88 + 0.2 * cloud(n, 5, 6, 12))
    return np.stack([a, a * 0.93, a * 0.88], -1)


def foliage():
    n = 512
    r = np.random.default_rng(12)
    img = Image.new('RGB', (n, n), (40, 58, 26))
    d = ImageDraw.Draw(img)
    for k in range(5200):
        x, y, s = r.integers(0, n), r.integers(0, n), r.uniform(5, 13)
        a, g = r.uniform(0, math.pi), 0.35 + 0.65 * k / 5200
        c = tuple(int(q * g) for q in (132 + r.integers(-14, 16), 164 + r.integers(-14, 14), 78))
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                if -20 < x + ox < n + 20 and -20 < y + oy < n + 20:
                    u, v = math.cos(a) * s, math.sin(a) * s
                    p = (x + ox, y + oy)
                    d.polygon([(p[0] - u, p[1] - v), (p[0] - v * .4, p[1] + u * .4), (p[0] + u, p[1] + v),
                               (p[0] + v * .4, p[1] - u * .4)], fill=c)
    return array(img)


# Eight striped cloths side by side; the stripes repeat upwards.
CLOTHS = [('#f4efe2', '#d9604c'), ('#f4efe2', '#3f97a3'), ('#f6e7b8', '#e79b3c'), ('#f4efe2', '#4a6fa8'),
          ('#f3c9c2', '#d8707f'), ('#f4efe2', '#6da06b'), ('#fbf6ea', '#fbf6ea'), ('#f7d774', '#d9604c')]


def cloth():
    n, k = 256, len(CLOTHS)
    a = np.zeros((n, n, 3))
    stripe = (np.arange(n) * 4 // n) % 2
    for i, pair in enumerate(CLOTHS):
        two = np.array([image(np.ones((1, 1)), c)[0, 0] for c in pair])
        a[:, i * n // k:(i + 1) * n // k] = two[stripe][:, None]
    return a * (0.90 + 0.12 * cloud(n, 5, 5, 14))[..., None]


# Windows and doors: a 4 x 4 atlas.
PANES = ['sash', 'slider', 'plain', 'lit', 'deco', 'shutter', 'french', 'blind',
         'door', 'glassdoor', 'garage', 'roller', 'surfshop', 'boutique', 'cafe', 'bar']


def panes():
    n = 256
    sheet = Image.new('RGB', (4 * n, 4 * n))
    r = np.random.default_rng(8)

    def glass(top=(150, 190, 214), low=(44, 62, 74), seed=0):
        t = np.linspace(0, 1, n)[:, None, None]
        a = np.array(top) * (1 - t) ** 1.3 + np.array(low) * (1 - (1 - t) ** 1.3)
        a = np.broadcast_to(a, (n, n, 3)).copy()
        a *= (0.86 + 0.28 * cloud(n, 3, 4, 40 + seed))[..., None]
        x, y = np.meshgrid(np.arange(n), np.arange(n))
        a += 26 * (((x + y * 0.6 + seed * 37) % 210) < 48)[..., None]               # slanting reflection
        return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))

    def frame(d, c, w=12, bars_x=(), bars_y=(), bar=7):
        for q in (0, n - w):
            d.rectangle((q, 0, q + w, n), fill=c)
            d.rectangle((0, q, n, q + w), fill=c)
        for x in bars_x:
            d.rectangle((x * n - bar / 2, 0, x * n + bar / 2, n), fill=c)
        for y in bars_y:
            d.rectangle((0, y * n - bar / 2, n, y * n + bar / 2), fill=c)

    def curtains(d, c, part=0.24):
        for side in (0, 1):
            for k in range(6):
                x = 12 + k * part * n / 6
                x = n - x - 8 if side else x
                g = 0.80 + 0.2 * (k % 2)
                d.rectangle((x, 12, x + part * n / 6 + 2, n - 12), fill=tuple(int(q * g) for q in c))

    def goods(d, base, count, colours, lo, hi):
        for k in range(count):
            x, w, h = r.uniform(16, n - 40), r.uniform(9, 26), r.uniform(lo, hi)
            d.rectangle((x, base - h, x + w, base), fill=colours[k % len(colours)])
    white, cream, dark = (236, 232, 222), (226, 214, 190), (52, 54, 58)
    bright = [(214, 96, 76), (238, 190, 92), (84, 160, 168), (236, 226, 206), (120, 150, 104), (190, 120, 150)]
    for i, name in enumerate(PANES):
        img = glass(seed=i)
        d = ImageDraw.Draw(img)
        if name == 'sash':
            curtains(d, (222, 212, 190))
            frame(d, white, 14, (0.5,), (0.5,))
        elif name == 'slider':
            curtains(d, (196, 178, 150), 0.18)
            frame(d, (208, 208, 204), 10, (0.5,))
        elif name == 'plain':
            frame(d, white, 12)
        elif name == 'lit':
            img = glass((250, 214, 150), (206, 140, 82), i)
            d = ImageDraw.Draw(img)
            curtains(d, (240, 206, 150))
            frame(d, white, 14, (0.5,), (0.5,))
        elif name == 'deco':
            frame(d, (232, 236, 230), 11, (0.25, 0.75), (0.25, 0.5, 0.75), 6)
        elif name == 'shutter':
            d.rectangle((0, 0, n, n), fill=(112, 156, 156))
            for y in range(16, n - 12, 11):
                d.rectangle((14, y, n - 14, y + 4), fill=(74, 112, 114))
            frame(d, (134, 178, 176), 13, (0.5,), (0.5,), 14)
        elif name == 'french':
            curtains(d, (226, 218, 202), 0.2)
            frame(d, white, 13, (0.5,), (0.34, 0.67), 9)
        elif name == 'blind':
            for y in range(12, int(n * r.uniform(.5, .8)), 9):
                d.rectangle((12, y, n - 12, y + 6), fill=(214, 208, 192))
            frame(d, (218, 214, 204), 12, (0.5,))
        elif name == 'door':
            d.rectangle((0, 0, n, n), fill=(232, 228, 220))
            for x0 in (0.14, 0.55):
                for y0, y1 in ((0.07, 0.30), (0.36, 0.62), (0.68, 0.93)):
                    d.rectangle((x0 * n, y0 * n, (x0 + .31) * n, y1 * n), fill=(196, 192, 184))
                    d.rectangle((x0 * n + 7, y0 * n + 5, (x0 + .31) * n, y1 * n), fill=(222, 218, 210))
            d.ellipse((n * .885, n * .5, n * .95, n * .535), fill=(150, 120, 60))
        elif name == 'glassdoor':
            frame(d, (196, 196, 190), 16, (0.5,), (0.82,), 14)
            for x in (0.43, 0.54):
                d.rectangle((x * n, n * .42, x * n + 7, n * .64), fill=(224, 220, 206))
        elif name == 'garage':
            d.rectangle((0, 0, n, n), fill=(226, 222, 212))
            for y in range(0, n, n // 5):
                d.rectangle((0, y, n, y + 4), fill=(150, 146, 138))
                for x in range(10, n, n // 4):
                    d.rectangle((x, y + 12, x + 46, y + 40), outline=(188, 184, 174), width=4)
        elif name == 'roller':
            for y in range(0, n, 10):
                g = 168 + (y // 10 % 2) * 22
                d.rectangle((0, y, n, y + 10), fill=(g, g, g - 6))
                d.rectangle((0, y + 8, n, y + 10), fill=(112, 112, 110))
        elif name == 'surfshop':
            d.rectangle((0, n * .3, n, n), fill=(60, 66, 66))
            for k in range(7):                                                      # boards on a rack
                x = 26 + k * 32
                d.ellipse((x - 11, n * .22 + k % 3 * 9, x + 11, n * .93), fill=bright[k % 6])
                d.line((x, n * .26 + k % 3 * 9, x, n * .9), fill=(240, 236, 226), width=2)
            frame(d, white, 11, (0.5,), (0.14,))
        elif name == 'boutique':
            d.rectangle((0, n * .45, n, n), fill=(86, 80, 74))
            for x in (52, 122, 196):                                                # dummies
                c = bright[(x // 7) % 6]
                d.polygon([(x - 16, 110), (x + 16, 110), (x + 22, 190), (x - 22, 190)], fill=c)
                d.ellipse((x - 8, 86, x + 8, 106), fill=(214, 186, 160))
                d.rectangle((x - 3, 190, x + 3, 232), fill=(210, 206, 196))
            goods(d, 240, 7, bright, 8, 22)
            frame(d, white, 11, (), (0.16,))
        elif name == 'cafe':
            d.rectangle((0, n * .34, n, n), fill=(104, 72, 48))
            for x in (46, 128, 208):                                                # lamps, counter, cakes
                d.line((x, 0, x, 58), fill=(40, 34, 30), width=3)
                d.ellipse((x - 14, 52, x + 14, 78), fill=(255, 220, 140))
            d.rectangle((12, 168, n - 12, 244), fill=(182, 142, 98))
            goods(d, 168, 12, bright, 10, 30)
            frame(d, dark, 11, (0.5,), (0.18,))
        elif name == 'bar':
            d.rectangle((0, n * .2, n, n), fill=(58, 38, 48))
            for y in (96, 140):
                d.rectangle((14, y, n - 14, y + 5), fill=(140, 96, 70))
                for k in range(15):
                    d.rectangle((20 + k * 15, y - 26 + k % 3 * 5, 28 + k * 15, y), fill=bright[(k * 5) % 6])
            d.rectangle((10, 184, n - 10, 246), fill=(118, 66, 58))
            frame(d, (190, 178, 152), 11, (), (0.18,))
        sheet.paste(img, (i % 4 * n, i // 4 * n))
    return grain(sheet, 0.06)


# name: (text, font, board, letters, second line). Wide signs are 512 x 96
# pixels, blade signs 128 x 256.
WIDE = {
    'pier': ('HALCYON PIER', 'dejavu/DejaVuSans-Bold.ttf', '#17455a', '#ffe9b0', ''),
    'arcade': ('PENNY MOON', 'freefont/FreeSansBoldOblique.ttf', '#5b2450', '#ffd257', 'ARCADE  -  PRIZES  -  PINBALL'),
    'surf': ('Low Tide Surf Co.', 'crosextra/Caladea-BoldItalic.ttf', '#f2ead6', '#1f7f8c', 'BOARDS  WAX  REPAIRS'),
    'cafe': ('Café Marisol', 'crosextra/Caladea-BoldItalic.ttf', '#7c3a2c', '#f8e6c2', ''),
    'gull': ('THE GILDED GULL', 'dejavu/DejaVuSerif-Bold.ttf', '#f1e7cd', '#a4552f', 'SEAFOOD ON THE QUAY'),
    'harbor': ('HARBOR OFFICE', 'dejavu/DejaVuSans-Bold.ttf', '#1f3b57', '#f4f1e6', 'PORT MERIDIAN MARINA'),
    'tacos': ('TACO VELERO', 'dejavu/DejaVuSans-Bold.ttf', '#e2a13a', '#5b1f1c', ''),
    'ice': ('Snowbird Ices', 'crosextra/Carlito-BoldItalic.ttf', '#f7c9cd', '#a83a57', '24 FLAVOURS'),
    'burger': ('BIG WAVE BURGERS', 'dejavu/DejaVuSans-Bold.ttf', '#b93a2d', '#ffeec4', ''),
    'skate': ('CURBSIDE SKATE', 'dejavu/DejaVuSans-Bold.ttf', '#22262b', '#b6f05a', ''),
    'books': ('Driftwood Books', 'crosextra/Caladea-Bold.ttf', '#34523f', '#f0e4c4', ''),
    'laundry': ('SUDS & SUN LAUNDRY', 'dejavu/DejaVuSans-Bold.ttf', '#e8eef0', '#2d6fa3', ''),
    'motel': ('THE SANDPIPER', 'dejavu/DejaVuSerif-Bold.ttf', '#1d6470', '#ffdf9a', 'MOTEL  -  POOL  -  WEEKLY RATES'),
    'bikes': ('SPOKE & SALT RENTALS', 'dejavu/DejaVuSans-Bold.ttf', '#f0d36b', '#26434f', ''),
    'ink': ('BLUE HERON TATTOO', 'dejavu/DejaVuSans-Bold.ttf', '#20222a', '#69d3e6', ''),
    'beachbar': ('THE WET FLIP-FLOP', 'dejavu/DejaVuSans-Bold.ttf', '#286b63', '#ffe08a', ''),
}
BLADES = {
    'miramar': ('MIRAMAR', '#1c3f5c', '#ff9fb2'), 'coralina': ('CORALINA', '#7a2638', '#ffe3a1'),
    'avalon': ('AVALINE', '#0f5a58', '#9ff3e2'), 'pelican': ('PELICAN', '#56336b', '#ffc76e'),
    'vacancy': ('VACANCY', '#a43326', '#fff0c9'), 'parador': ('PARADOR', '#1f2a4d', '#7ee0ff'),
    'open': ('OPEN 24', '#20343a', '#ffd36a'), 'bait': ('BAIT & ICE', '#2c5e8a', '#ffffff'),
}


def signs():
    img = Image.new('RGB', (1024, 1024), '#dddddd')
    glow = Image.new('RGB', img.size)

    def fit(text, path, w, h):
        size = h
        while True:
            font = ImageFont.truetype(FONTS + path, size)
            b = font.getbbox(text)
            if b[2] - b[0] <= w and b[3] - b[1] <= h:
                return font, b
            size -= 1
    d, g = ImageDraw.Draw(img), ImageDraw.Draw(glow)
    for i, (text, path, board, ink, small) in enumerate(WIDE.values()):
        x, y = i % 2 * 512, i // 2 * 96
        d.rectangle((x, y, x + 511, y + 95), fill=board)
        d.rectangle((x + 5, y + 5, x + 506, y + 90), outline=ink, width=3)
        font, b = fit(text, path, 456, 44 if small else 60)
        at = (x + 256 - (b[0] + b[2]) / 2, y + (38 if small else 48) - (b[1] + b[3]) / 2)
        for q in (d, g):
            q.text(at, text, font=font, fill=ink)
        if small:
            font, b = fit(small, 'dejavu/DejaVuSans-Bold.ttf', 420, 15)
            d.text((x + 256 - (b[0] + b[2]) / 2, y + 74 - (b[1] + b[3]) / 2), small, font=font, fill=ink)
    for i, (text, board, ink) in enumerate(BLADES.values()):
        x, y = i * 128, 768
        d.rectangle((x, y, x + 127, y + 255), fill=board)
        d.rectangle((x + 6, y + 6, x + 121, y + 249), outline=ink, width=4)
        step = 228 / len(text)
        for k, letter in enumerate(text):
            font, b = fit(letter, 'dejavu/DejaVuSans-Bold.ttf', 74, int(step * 0.78))
            for q in (d, g):
                q.text((x + 64 - (b[0] + b[2]) / 2, y + 14 + step * (k + .5) - (b[1] + b[3]) / 2), letter, font=font, fill=ink)
    halo = array(glow.filter(ImageFilter.GaussianBlur(7)))                          # painted neon glow
    return np.clip(array(img) + 0.45 * halo, 0, 1)


MURALS = ['sunset', 'pelican', 'leaves', 'letters']


def murals():
    n = 512
    sheet = Image.new('RGB', (2 * n, 2 * n))
    r = np.random.default_rng(31)
    for i, name in enumerate(MURALS):
        img = Image.new('RGB', (n, n), {'sunset': '#f2b06a', 'pelican': '#58a9b4', 'leaves': '#1f4f56', 'letters': '#efdcb4'}[name])
        d = ImageDraw.Draw(img)
        if name == 'sunset':
            for k in range(24):
                a0, a1 = math.tau * k / 24, math.tau * (k + .5) / 24
                d.polygon([(256, 270), (256 + 700 * math.cos(a0), 270 + 700 * math.sin(a0)),
                           (256 + 700 * math.cos(a1), 270 + 700 * math.sin(a1))], fill='#ef8f5c')
            d.ellipse((136, 150, 376, 390), fill='#f9e3a0')
            for k, c in enumerate(('#2f7f93', '#e9dcc0', '#24607c', '#58b3b4', '#1b4564')):
                y = 300 + k * 44
                top = [(x, y + 22 * math.sin(x / 41 + k * 1.7)) for x in range(0, n + 8, 8)]
                d.polygon(top + [(n, n), (0, n)], fill=c)
        elif name == 'pelican':
            for k in range(9):
                d.arc((-120 + k * 34, 330 + k * 14, 660 - k * 26, 760), 180, 360, fill='#8fd0cc', width=8)
            d.ellipse((330, 40, 460, 170), fill='#f6d272')
            d.polygon([(120, 300), (240, 210), (400, 260), (470, 360), (330, 400), (190, 390)], fill='#f4ede0')
            d.polygon([(250, 250), (430, 280), (480, 372), (330, 350)], fill='#c9b9a4')
            d.line([(170, 300), (130, 210), (180, 140)], fill='#f4ede0', width=44, joint='curve')
            d.ellipse((146, 92, 226, 164), fill='#f4ede0')
            d.polygon([(160, 124), (20, 236), (60, 262), (170, 156)], fill='#ec8f3f')
            d.ellipse((176, 112, 192, 128), fill='#20262b')
            for x in (270, 330):
                d.line([(x, 390), (x, 480)], fill='#ec8f3f', width=12)
        elif name == 'leaves':
            for k in range(46):
                x, y, a, s = r.uniform(0, n), r.uniform(0, n), r.uniform(0, math.tau), r.uniform(60, 130)
                u, v = math.cos(a), math.sin(a)
                c = ['#3f8f6d', '#6fb07a', '#e77f6b', '#f2c078', '#2f7378', '#c95a6c'][k % 6]
                rim = [(x + u * s * t + side * v * w * s, y + v * s * t - side * u * w * s)
                       for side, order in ((1, (0, 1, 2, 3, 4)), (-1, (4, 3, 2, 1, 0)))
                       for t, w in [((-1, -.5, 0, .5, 1)[q], (0, .24, .3, .2, 0)[q]) for q in order]]
                d.polygon(rim, fill=c)
                d.line([(x - u * s, y - v * s), (x + u * s, y + v * s)], fill='#173c44', width=4)
        else:
            for k, c in enumerate(('#d9604c', '#eda04a', '#f0c866', '#5aa7a0', '#2f6f86')):
                d.arc((40 + k * 34, 40 + k * 34, 472 - k * 34, 472 - k * 34), 180, 360, fill=c, width=30)
            d.rectangle((0, 262, n, 420), fill='#24566a')
            for text, y, size in (('PALM', 274, 78), ('SHORE', 344, 70)):
                font = ImageFont.truetype(FONTS + 'dejavu/DejaVuSans-Bold.ttf', size)
                d.text((256 - font.getlength(text) / 2, y - 6), text, font=font, fill='#f7e6bd')
            for x in range(0, n, 64):
                d.polygon([(x, 420), (x + 64, 420), (x + 32, 512)], fill='#d9604c' if x % 128 else '#eda04a')
        sheet.paste(img, (i % 2 * n, i // 2 * n))
    return grain(sheet, 0.14, 9)


# Cut-outs: strips that tile sideways (name: top, bottom pixel row, height in
# metres), then a row of leaves.
STRIPS = {'rail': (0, 128, 1.1), 'bars': (128, 256, 1.1), 'mesh': (256, 384, 2.4), 'net': (384, 512, 1.2),
          'picket': (512, 640, 1.1), 'truss': (640, 768, 1.6)}
LEAVES = {'frond': (0, 512), 'flowers': (512, 768), 'agave': (768, 1024)}


def cutouts():
    n = 1024
    img = Image.new('RGBA', (n, n), (225, 225, 225, 0))
    d = ImageDraw.Draw(img)
    solid = (240, 240, 238, 255)

    def bar(x0, y0, x1, y1, c=solid):
        d.rectangle((x0, y0, x1 - 1, y1 - 1), fill=c)
    bar(0, 2, n, 16), bar(0, 108, n, 118)
    for x in range(0, n, 16):
        bar(x, 2, x + 6, 118)
    for y in (130, 164, 198, 232):
        bar(0, y, n, y + 9)
    for x in range(0, n, 128):
        bar(x, 128, x + 10, 256)
    for x in range(-128, n + 128, 13):
        d.line((x, 256, x + 128, 384), fill=(205, 210, 210, 255), width=3)
        d.line((x + 128, 256, x, 384), fill=(205, 210, 210, 255), width=3)
    d.rectangle((0, 384, n, 512), fill=(225, 225, 225, 0))
    bar(0, 256, n, 263)
    for x in range(0, n, 128):
        bar(x, 256, x + 8, 384)
    for x in range(0, n, 16):
        bar(x, 390, x + 4, 506)
    for y in range(392, 508, 16):
        bar(0, y, n, y + 4)
    bar(0, 386, n, 398), bar(0, 500, n, 508)
    for x in range(0, n, 16):
        d.polygon([(x, 640), (x, 522), (x + 5, 514), (x + 10, 522), (x + 10, 640)], fill=solid)
    bar(0, 540, n, 550), bar(0, 606, n, 616)
    bar(0, 640, n, 654), bar(0, 752, n, 767)
    for x in range(0, n, 128):
        d.line((x, 646, x + 64, 762), fill=solid, width=11)
        d.line((x + 64, 762, x + 128, 646), fill=solid, width=11)
    r = np.random.default_rng(17)
    for k in range(120):                                                            # palm frond, stem at the left
        x = 8 + k * 4.1
        for side in (-1, 1):
            reach = 122 * min(1, 0.25 + x / 130) * min(1, (530 - x) / 210) * r.uniform(.8, 1)
            g = r.uniform(0.72, 1.05)
            tip = (min(510, x + reach * 0.75), 896 + side * reach)
            d.polygon([(x, 896 - 4), (x + 9, 896 + 4), tip], fill=(int(126 * g), int(152 * g), int(70 * g), 255))
    d.line((0, 896, 500, 896), fill=(168, 160, 96, 255), width=7)
    for k in range(560):                                                            # flowering bush
        a, q = r.uniform(0, math.tau), math.sqrt(r.random())
        x, y, s = 640 + math.cos(a) * q * 116, 902 + math.sin(a) * q * 112, r.uniform(6, 13)
        g = r.uniform(.55, 1.05)
        c = (226, 92, 134) if r.random() < 0.34 else (int(116 * g), int(146 * g), int(70 * g))
        d.ellipse((x - s, y - s * .6, x + s, y + s * .6), fill=(*c, 255))
    for k in range(17):                                                             # agave
        a = math.pi * (0.04 + 0.92 * k / 16)
        g = 0.75 + 0.3 * (k % 2)
        u, v = math.cos(a), -math.sin(a)
        d.polygon([(896 - v * 15, 1016 + u * 15), (896 + v * 15, 1016 - u * 15), (896 + u * 122, 1016 + v * 236)],
                  fill=(int(132 * g), int(164 * g), int(136 * g), 255))
    return array(img)


material('sh_plaster', 7.0, plaster)
material('sh_boards', 2.4, boards)
material('sh_concrete', 4.0, concrete)
material('sh_tiles', 2.4, clay_tiles)
material('sh_leaf', 2.0, foliage)
material('sh_cloth', 1, cloth)
material('sh_panes', 1, panes)
material('sh_signs', 1, signs)
material('sh_murals', 1, murals)
material('sh_cut', 1, cutouts, alpha='MASK')


# --- Looking up pictures ------------------------------------------------------------

def pane(name, inset=0.006):
    i = PANES.index(name)
    u, v = i % 4 / 4, 1 - (i // 4 + 1) / 4
    return u + inset, v + inset, u + 0.25 - inset, v + 0.25 - inset


def wide(name):
    i = list(WIDE).index(name)
    u, top = i % 2 / 2, 1 - i // 2 * 96 / 1024
    return u + 0.002, top - 95 / 1024, u + 0.498, top - 1 / 1024


def blade(name):
    i = list(BLADES).index(name)
    return i / 8 + 0.002, 0.002, (i + 1) / 8 - 0.002, 0.248


def mural(name):
    i = MURALS.index(name)
    u, v = i % 2 / 2, 0.5 - i // 2 / 2
    return u + 0.004, v + 0.004, u + 0.496, v + 0.496


def strip(name, length, start=0.0):
    """A cut-out strip pulled `length` metres along."""
    top, low, height = STRIPS[name]
    metres = height * 1024 / (low - top)
    return start / metres, 1 - (low - 0.5) / 1024, (start + length) / metres, 1 - (top + 0.5) / 1024


def leaves(name):
    a, b = LEAVES[name]
    return a / 1024 + 0.002, 0.002, b / 1024 - 0.002, 0.248


# --- Building parts -----------------------------------------------------------------

def shade(colour, k):
    return rgb(colour) * k


def solid(m, x0, y0, x1, y1, z0, z1):
    """An unseen box that players and cars bump into."""
    m.box('plain', ((x0 + x1) / 2, (y0 + y1) / 2, z0), (x1 - x0, y1 - y0, z1 - z0), role=COL)


def slab(m, x0, y0, x1, y1, z0, z1, colour='#ffffff', mat='sh_plaster', faces='nsewt', top=None, grade=None):
    m.box(mat, ((x0 + x1) / 2, (y0 + y1) / 2, z0), (x1 - x0, y1 - y0, z1 - z0), 0, colour, NOCOL, top, faces, grade)


def facade(m, a, b, z0, z1, rows=(), colour='#ffffff', mat='sh_plaster', inset=0.2, base=0.0):
    """A wall from a to b (seen with a on the left) with recessed openings.

    rows: (bottom, top, [(centre along the wall, width, pane name), ...]), low to
    high. The wall below `base` + 0.9 m darkens towards the ground. inset 0:
    windows flush with the wall, for backs."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    length = float(np.linalg.norm(b - a))
    d = (b - a) / length
    inward = np.array([-d[1], d[0]])
    sx = kit_size(mat)
    tint = rgb(colour)

    def at(u, z, k=0.0):
        return (*(a + d * u + inward * k), z)

    def light(z):
        return 0.70 + 0.30 * min(1.0, max(0.0, (z - base) / 1.1))

    def piece(u0, u1, za, zb, under=1.0):
        if u1 - u0 > 0.01 and zb - za > 0.01:
            m.quad(mat, at(u0, za), at(u1, za), at(u1, zb), at(u0, zb), (u0 / sx, za / sx, u1 / sx, zb / sx),
                   tint, NOCOL, (light(za), light(zb) * under))
    z = z0
    if not rows and z1 - base > 2.0:
        piece(0, length, z0, base + 1.1)
        z = base + 1.1
    for low, high, openings in rows:
        piece(0, length, z, low)
        u = 0.0
        for centre, width, name in sorted(openings):
            l, r = centre - width / 2, centre + width / 2
            piece(u, l, low, high)
            for p, q, dark in (((l, low), (l, high), 0.62), ((r, high), (r, low), 0.80), ((l, high), (r, high), 0.50),
                               ((r, low), (l, low), 0.92)) if inset else ():
                m.quad(mat, at(*p), at(*p, inset), at(*q, inset), at(*q), (0, 0, inset / sx, 1), tint * dark, NOCOL)
            repeat = max(1, round(width / 3.4)) if name in ('surfshop', 'boutique', 'cafe', 'bar') else 1
            for k in range(repeat):
                s, e = l + width * k / repeat, l + width * (k + 1) / repeat
                m.quad('sh_panes', at(s, low, inset), at(e, low, inset), at(e, high, inset), at(s, high, inset),
                       pane(name), '#f4f2ee', NOCOL, (0.86, 0.94))
            u = r
        piece(u, length, low, high)
        z = high
    piece(0, length, z, z1, .80)


def kit_size(mat):
    return MATERIALS[mat].size[0]


def spaced(length, count, width, name, margin=0.0):
    """`count` equal openings spread along a wall."""
    step = (length - 2 * margin) / count
    return [(margin + step * (k + .5), width, name) for k in range(count)]


def shell(m, x0, y0, x1, y1, z0, z1, front=(), back=(), left=(), right=(), colour='#ffffff', mat='sh_plaster', base=0.0):
    """Four walls with openings and one collision box."""
    facade(m, (x0, y0), (x1, y0), z0, z1, front, colour, mat, base=base)
    facade(m, (x1, y0), (x1, y1), z0, z1, right, colour, mat, 0.1, base)
    facade(m, (x1, y1), (x0, y1), z0, z1, back, colour, mat, 0, base)
    facade(m, (x0, y1), (x0, y0), z0, z1, left, colour, mat, 0.1, base)
    solid(m, x0, y0, x1, y1, z0, z1)


def flat_roof(m, x0, y0, x1, y1, z, up=0.7, colour='#ffffff', cap='#efe8da', deck='#b9b2a4'):
    """A tarred roof inside a parapet; the walls end at z."""
    t = 0.25
    slab(m, x0 + t, y0 + t, x1 - t, y1 - t, z - 0.05, z, deck, 'sh_concrete', 't')
    for (ax, ay), (bx, by), n in (((x0, y0), (x1, y0), (0, 1)), ((x1, y0), (x1, y1), (-1, 0)),
                                  ((x1, y1), (x0, y1), (0, -1)), ((x0, y1), (x0, y0), (1, 0))):
        length = math.dist((ax, ay), (bx, by))
        e, i = 0.07, t                                      # the cap sticks out a little
        def q(px, py, k, zz):
            return px + n[0] * k, py + n[1] * k, zz
        m.quad('sh_plaster', q(ax, ay, 0, z), q(bx, by, 0, z), q(bx, by, 0, z + up), q(ax, ay, 0, z + up),
               (0, z / 5, length / 5, (z + up) / 5), colour, NOCOL)
        m.quad('sh_plaster', q(ax, ay, -e, z + up - .1), q(bx, by, -e, z + up - .1), q(bx, by, -e, z + up + .06),
               q(ax, ay, -e, z + up + .06), colour=cap, role=NOCOL)
        m.quad('sh_plaster', q(ax, ay, -e, z + up + .06), q(bx, by, -e, z + up + .06), q(bx, by, i, z + up + .06),
               q(ax, ay, i, z + up + .06), colour=cap, role=NOCOL)
        m.quad('sh_plaster', q(bx, by, i, z), q(ax, ay, i, z), q(ax, ay, i, z + up), q(bx, by, i, z + up),
               colour=shade(colour, .72), role=NOCOL)


def roof_clutter(m, r, x0, y0, x1, y1, z, count=3):
    """Cooling units, a stair hut, vents and a dish."""
    if x1 - x0 < 5 or y1 - y0 < 5:
        return
    for k in range(count):
        x, y = r.uniform(x0 + 1.6, x1 - 1.6), r.uniform(y0 + (y1 - y0) * .35, y1 - 1.6)
        kind = r.integers(0, 4)
        if kind == 0 and x1 - x0 > 8:
            slab(m, x - 1.3, y - 1.4, x + 1.3, y + 1.4, z, z + 2.3, '#d9d0bf', faces='nsewt')
            m.wall('sh_panes', (x - .5, y - 1.43), (x + .5, y - 1.43), z + .05, z + 2.05, pane('door'), '#8c9a98', NOCOL)
        elif kind == 1:
            m.tube('sh_concrete', [(x, y, z), (x, y, z + 1.0), (x + .35, y, z + 1.3)], .16, 5, '#c4c2ba')
        else:
            slab(m, x - .8, y - .55, x + .8, y + .55, z + .15, z + 1.15, '#cfd0ca', 'sh_concrete')
            slab(m, x - .55, y - .4, x + .55, y + .4, z + 1.16, z + 1.2, '#50545a', 'plain', 't')


def awning(m, x0, x1, y, z, out=1.5, band=0, drop=0.6):
    """A striped cloth awning on a wall that faces -y."""
    n = 0.62                                                # one stripe repeat, metres
    u = (band + .1) / 8, (band + .9) / 8
    a, b, c, d = (x0, y - out, z - drop), (x1, y - out, z - drop), (x1, y, z), (x0, y, z)
    length = (x1 - x0) / n / 2
    m.tris('sh_cloth', [a, b, c, a, c, d], [(u[0], 0), (u[0], length), (u[1], length), (u[0], 0), (u[1], length), (u[1], 0)],
           role=NOCOL)
    low = [(x0, y - out, z - drop - .28), (x1, y - out, z - drop - .28)]
    m.tris('sh_cloth', [low[0], low[1], b, low[0], b, a],
           [(u[0], 0), (u[0], length), (u[1], length), (u[0], 0), (u[1], length), (u[1], 0)], shade('#ffffff', .85), NOCOL)
    for x in (x0, x1):
        m.tris('sh_cloth', [(x, y - out, z - drop), (x, y, z - drop), (x, y, z)], [(u[0], .05), (u[1], .05), (u[1], .1)],
               shade('#ffffff', .75), NOCOL)


def sign(m, name, x, y, z, w, back='#4a4640', depth=0.14):
    """A signboard facing -y: middle x, wall face y, lower edge z, width w."""
    h = w * 95 / 508
    slab(m, x - w / 2, y - depth, x + w / 2, y, z, z + h, back, 'plain', 'ewt')
    m.wall('sh_signs', (x - w / 2, y - depth - .005), (x + w / 2, y - depth - .005), z, z + h, wide(name), role=NOCOL)


def blade_sign(m, name, x, y, z, h, out=1.0):
    """A tall sign standing out from a wall that faces -y, read from both sides."""
    w = h / 2
    slab(m, x - .13, y - out - w, x + .13, y - out, z, z + h, '#3c3a3c', 'plain', 'nst')
    for side in (-1, 1):
        ys = (y - out, y - out - w) if side < 0 else (y - out - w, y - out)
        m.wall('sh_signs', (x + side * .135, ys[0]), (x + side * .135, ys[1]), z, z + h, blade(name), role=NOCOL)
    for q in (z + .5, z + h - .5):
        slab(m, x - .05, y - out, x + .05, y, q, q + .1, '#3c3a3c', 'plain', 'ewtb')


def railing(m, points, z, kind='rail', colour='#f2efe6', height=None, cap=True, role=NOCOL):
    """A see-through railing along (x, y) points with a solid top rail. z: a number or one per point."""
    h = height or STRIPS[kind][2]
    zs = np.broadcast_to(np.asarray(z, float), len(points))
    run = 0.0
    for (a, za), (b, zb) in zip(zip(points, zs), list(zip(points, zs))[1:]):
        n = math.dist(a, b)
        m.quad('sh_cut', (*a, za), (*b, zb), (*b, zb + h), (*a, za + h), strip(kind, n, run), colour, role)
        if cap:
            d = np.array([-(b[1] - a[1]), b[0] - a[0]]) / n * 0.05
            m.quad('plain', (*(a - d), za + h), (*(b - d), zb + h), (*(b + d), zb + h + .03), (*(a + d), za + h + .03),
                   colour=shade(colour, .95), role=role)
        m.quad('plain', (*a, za), (*b, zb), (*b, zb + h), (*a, za + h), role=COL)
        run += n


def steps(m, x0, x1, y0, z0, y1, z1, colour='#d9d2c4', mat='sh_concrete', count=None):
    """A straight flight from (y0, z0) up to (y1, z1) with a ramp to walk on."""
    n = count or max(2, round(abs(z1 - z0) / 0.19))
    dy, dz = (y1 - y0) / n, (z1 - z0) / n
    for k in range(n):
        y, z = y0 + dy * k, z0 + dz * (k + 1)
        m.quad(mat, (x0, y, z - dz), (x1, y, z - dz), (x1, y, z), (x0, y, z), colour=shade(colour, .62), role=NOCOL)
        m.quad(mat, (x0, y, z), (x1, y, z), (x1, y + dy, z), (x0, y + dy, z), colour=colour, role=NOCOL)
    for x in (x0, x1):
        m.quad('plain', (x, y0, z0 - .05), (x, y1, z1 - .3), (x, y1, z1), (x, y0, z0 + .15), colour=shade(colour, .55), role=NOCOL)
    m.quad('plain', (x0, y0, z0), (x1, y0, z0), (x1, y1, z1), (x0, y1, z1), role=COL)


def balcony(m, x0, x1, y, z, out=1.4, kind='rail', colour='#f2efe6', slab_colour='#efe8da'):
    slab(m, x0, y - out, x1, y, z - .16, z, slab_colour, faces='sewtb')
    railing(m, [(x0 + .04, y), (x0 + .04, y - out + .05), (x1 - .04, y - out + .05), (x1 - .04, y)], z, kind, colour)
    solid(m, x0, y - out, x1, y, z - .16, z)


def pitched_roof(m, x0, y0, x1, y1, z, rise, over=0.55, colour='#c06f4c', hip=True, wall='#ffffff', mat='sh_tiles'):
    """A tiled hip roof, or a gable roof with its ridge along x."""
    X0, Y0, X1, Y1 = x0 - over, y0 - over, x1 + over, y1 + over
    along = X1 - X0 >= Y1 - Y0
    run = min(X1 - X0, Y1 - Y0) / 2 if hip else 0.0
    if along or not hip:
        r0, r1 = (X0 + run, (Y0 + Y1) / 2), (X1 - run, (Y0 + Y1) / 2)
    else:
        r0, r1 = ((X0 + X1) / 2, Y0 + run), ((X0 + X1) / 2, Y1 - run)
    top = z + rise
    c = [(X0, Y0), (X1, Y0), (X1, Y1), (X0, Y1)]
    near = ((r0, r1), (r1, r1), (r1, r0), (r0, r0)) if along or not hip else ((r0, r0), (r0, r1), (r1, r1), (r1, r0))
    size = kit_size(mat)
    for k in range(4):
        a, b = np.array(c[k]), np.array(c[(k + 1) % 4])
        t0, t1 = near[k]
        if not hip and k in (1, 3):                         # gable ends are wall
            e = x1 if k == 1 else x0
            ys = (y0, y1) if k == 1 else (y1, y0)
            m.tris('sh_plaster', [(e, ys[0], z - .02), (e, ys[1], z - .02), (e, (y0 + y1) / 2, top - rise * over / (Y1 - Y0) * 2)],
                   [(0, 0), ((y1 - y0) / 5, 0), ((y1 - y0) / 10, -rise / 5)], wall, NOCOL)
            continue
        d = (b - a) / np.linalg.norm(b - a)
        n = np.array([-d[1], d[0]])

        def uv(p, zz):
            v = np.hypot(np.dot(np.array(p) - a, n), zz - z)
            return np.dot(np.array(p) - a, d) / size, -v / size
        q = [(a, z), (b, z), (t1, top), (t0, top)]
        order = (0, 1, 2) if t0 == t1 else (0, 1, 2, 0, 2, 3)
        k_light = (1.0, .93, .88, .95)[k]
        m.tris(mat, [(*q[i][0], q[i][1]) for i in order], [uv(*q[i]) for i in order], shade(colour, k_light), NOCOL)
        m.quad('plain', (*a, z - .18), (*b, z - .18), (*b, z), (*a, z), colour='#e8e0d0', role=NOCOL)       # fascia
    slab(m, X0, Y0, X1, Y1, z - .18, z - .17, '#a89c8a', 'plain', 't')                                      # soffit
    solid(m, x0, y0, x1, y1, z, z + rise * .55)


# --- Placing -------------------------------------------------------------------------

class Parcels:
    """Hands out building plots inside `area` along streets, never twice."""

    def __init__(self, area):
        self.area, self.used = area, []

    def fits(self, shape):
        return self.area.contains(shape) and not any(shape.intersects(u) for u in self.used)

    def walk(self, road, side, start, end, sizes, setback=0.4):
        """Plots along `road` on its `side` (+1 left, -1 right) between distances
        start and end. sizes: a function s -> (width, depth, what), or None to
        end. Yields (x, y, turn, width, depth, what): the front's middle."""
        line = LineString(plan.curve(road['points'], 4.0)[:, :2])
        half = sum(plan.CLASSES[road['kind']][:2]) - plan.CLASSES[road['kind']][0] / 2
        s, end = start, min(end, line.length)
        while s < end:
            size = sizes(s)
            if size is None:
                return
            w, depth, what = size
            for width in (w, w * .8, w * .62):
                a, b = (np.array(line.interpolate(q).coords[0]) for q in (s, s + width))
                if s + width > end or np.linalg.norm(b - a) < width * .9:
                    continue
                d = (b - a) / np.linalg.norm(b - a)
                out = np.array([-d[1], d[0]]) * side
                turn = math.degrees(math.atan2(-out[1], -out[0])) + 90
                spot = None
                for back in np.arange(half + setback, half + setback + 4.1, .5):
                    mid = (a + b) / 2 + out * back
                    if self.fits(rect(*mid, turn, width - .1, depth)):
                        spot = mid
                        break
                if spot is not None:
                    break
            if spot is None:
                s += 2.0
                continue
            self.used.append(rect(*spot, turn, width - .1, depth))
            yield (*spot, turn, width, depth, what)
            s += width + .3

    def left(self, room):
        """What nobody took, `room` metres away from everything."""
        rest = self.area.difference(unary_union(self.used)).buffer(-room)
        return [g for g in shapely.get_parts(rest) if g.area > 60]


def rect(x, y, turn, w, d, y0=0.0):
    """A plot: front edge middle at x, y; it runs back from the front."""
    shape = shapely.affinity.rotate(box(-w / 2, y0, w / 2, d), turn, origin=(0, 0))
    return shapely.affinity.translate(shape, x, y)


def local(x, y, turn, u, v):
    a = math.radians(turn)
    return x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)


def land(x, y):
    """Where feet stand: pavements and plots."""
    return plan.height(x, y) + KERB


def seat(m, x, y, turn, w, d):
    """Sets a plot on sloping ground: a retaining wall holds it up where the ground
    falls away. False where the hill would stand in its garden."""
    u, v = np.meshgrid(np.linspace(-w / 2, w / 2, 7), np.linspace(0, d, 9))
    a = math.radians(turn)
    ground = land(x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)) - land(x, y)
    if ground.max() > .7:
        return False
    if ground.min() < -.3:
        low = float(ground.min()) - .5
        slab(m, -w / 2, 0, w / 2, d, low, -.02, '#b7ad9d', 'sh_concrete', 'nsewt', grade=(.7, 1))
        solid(m, -w / 2, 0, w / 2, d, low, -.02)
    return True


def faded(m, keep=0.62, lift=0.03):
    """Sun-bleached: pulls every vertex colour towards its own grey. The engine
    shows colours stronger than they are painted, so all of Palm Shore passes here."""
    for chunks in m.parts.values():
        for i, (p, uv, c) in enumerate(chunks):
            grey = c[:, :3] @ (0.30, 0.55, 0.15)
            chunks[i] = (p, uv, np.column_stack([grey[:, None] * (1 - keep) + c[:, :3] * keep + lift * grey[:, None], c[:, 3]]))
    return m


class Town:
    """The world plus counters for names."""

    def __init__(self, world):
        self.world, self.count, self.row = world, {}, None

    def gather(self, kind, mesh, x, y, turn, group, outline=None, colour='#d8b48c', most=4):
        """Like put, but up to `most` neighbours become one model: the engine
        keeps a copy of the textures for every model while it loads a world."""
        if self.row and (self.row[0] != (kind, group) or self.row[5] >= most or math.dist((x, y), self.row[2:4]) > 70):
            self.flush()
        if not self.row:
            self.row = [(kind, group), Mesh(), x, y, turn, 0]
        _, joined, x0, y0, turn0, _ = self.row
        a = math.radians(-turn0)
        dx, dy = x - x0, y - y0
        joined.add(mesh, (dx * math.cos(a) - dy * math.sin(a), dx * math.sin(a) + dy * math.cos(a), land(x, y) - land(x0, y0)), turn - turn0)
        self.row[5] += 1
        if outline is not None:
            self.world.footprints.append((outline, colour))

    def flush(self):
        if self.row:
            (kind, group), mesh, x, y, turn, _ = self.row
            self.put(kind, mesh, x, y, turn, group)
            self.row = None

    def put(self, kind, mesh, x, y, turn, group, outline=None, colour='#d8b48c', z=None, light=None):
        k = self.count[kind] = self.count.get(kind, 0) + 1
        name = self.world.model(f'sh_{kind}_{k:02d}', faded(mesh))
        z = land(x, y) if z is None else z
        self.world.place(name, (x, y, z), turn, f'{GROUP}/{group}', light=light)
        if outline is not None:
            self.world.footprints.append((outline, colour))

    def props(self, name, x, y, turn, spots, z=None):
        """Copies at (u, v, turn[, height]) in a building's own frame."""
        base = land(x, y) if z is None else z
        for u, v, t, *up in spots:
            px, py = local(x, y, turn, u, v)
            self.world.prop(name, px, py, base + (up[0] if up else 0), turn + t)


# --- Ocean Drive's front ---------------------------------------------------------------

WALLS = ['#f0b9a0', '#b4dbc8', '#f3dc9c', '#a9cede', '#efc2c0', '#f1ead9', '#f4c79c', '#cdbfdc', '#8cc7c1', '#e99a7f']
TRIMS = ['#f5efe0', '#2f7f86', '#d8664d', '#f5efe0', '#35597a', '#f3d58a']
ROOFS = ['#dc9b7c', '#cf8d70', '#e3ac8c', '#c98f7c', '#aebcb0']


def foot(m, w, d, colour='#a79c8c'):
    """The part below the door, down a slope, and a dark line where it meets the ground."""
    slab(m, -w / 2, 0, w / 2, d, -1.6, 0.0, colour, 'sh_concrete', 'nsew')
    slab(m, -w / 2 - .03, -.03, w / 2 + .03, d + .03, -.2, .28, shade(colour, .8), 'sh_concrete', 'nsew')


def forecourt(m, w, depth=4.0, colour='#d8cdb9'):
    """Paving between the building and the pavement."""
    slab(m, -w / 2, -depth, w / 2, .1, -.5, .035, colour, 'sh_concrete')
    solid(m, -w / 2, -depth, w / 2, .1, -.5, .035)


def fancy_parapet(m, w, z, r, colour, trim):
    """A stepped, curved or mission-like front above the roof line."""
    kind = r.integers(0, 3)
    t = .32
    if kind == 0:
        for k, share in enumerate((.72, .46, .2)):
            slab(m, -w / 2 * share, -.06 - k * .015, w / 2 * share, t, z + k * .55, z + (k + 1) * .55 + .75, colour)
            slab(m, -w / 2 * share - .06, -.12 - k * .015, w / 2 * share + .06, t, z + (k + 1) * .55 + .72,
                 z + (k + 1) * .55 + .84, trim)
    elif kind == 1:
        a = np.linspace(0, math.pi, 13)
        rim = [(math.cos(q) * w * .34, z + .7 + math.sin(q) * w * .16) for q in a]
        for (x0, z0), (x1, z1) in zip(rim, rim[1:]):
            m.quad('sh_plaster', (x1, -.05, z), (x0, -.05, z), (x0, -.05, z0), (x1, -.05, z1), colour=colour, role=NOCOL)
            m.quad('sh_plaster', (x0, -.12, z0), (x0, t, z0), (x1, t, z1), (x1, -.12, z1), colour=trim, role=NOCOL)
            m.quad('sh_plaster', (x0, t, z), (x1, t, z), (x1, t, z1), (x0, t, z0), colour=shade(colour, .8), role=NOCOL)
    else:
        for side in (-1, 1):
            slab(m, side * w * .42 - .5, -.12, side * w * .42 + .5, .8, z, z + 1.9, colour)
            slab(m, side * w * .42 - .62, -.24, side * w * .42 + .62, .92, z + 1.9, z + 2.05, trim)


def shop(r, w, d, floors, name, goods):
    """A shop with a real recessed front, awning and sign; rooms or a mural above."""
    m = Mesh()
    wall, trim = WALLS[r.integers(len(WALLS))], TRIMS[r.integers(len(TRIMS))]
    foot(m, w, d), forecourt(m, w)
    h0 = 4.1
    top = h0 + (floors - 1) * FLOOR
    door_at = r.choice([-1, 1]) * w * .27 + w / 2
    glass = [(w * (.33 if door_at > w / 2 else .67), w * .46, goods)]
    rows = [(.55, 2.75, glass)]
    for f in range(1, floors):
        z = h0 + (f - 1) * FLOOR
        rows.append((z + .75, z + 2.25, spaced(w, max(2, int(w / 3.2)), 1.5, r.choice(['sash', 'slider', 'shutter', 'lit']), .6)))
    side = [(h0 + (f - 1) * FLOOR + .8, h0 + (f - 1) * FLOOR + 2.1, spaced(d, 3, 1.1, 'sash', 1)) for f in range(1, floors)]
    shell(m, -w / 2, 0, w / 2, d, 0, top, rows, side, side, side, wall)
    x = door_at - w / 2
    door(m, x, 0, 0, 2.1, 'glassdoor', trim, 2.75)
    slab(m, -w / 2 - .08, -.10, w / 2 + .08, .1, h0 - .28, h0 - .06, trim, faces='sewtb')
    for z in (h0 + FLOOR * f for f in range(1, floors - 1)):
        slab(m, -w / 2 - .05, -.07, w / 2 + .05, .1, z - .1, z + .05, trim, faces='sewtb')
    for f in range(1, floors):
        for c, ww, _ in rows[f][2]:
            slab(m, c - w / 2 - ww / 2 - .12, -.14, c - w / 2 + ww / 2 + .12, .05, rows[f][0] - .1, rows[f][0], trim, faces='sewtb')
    awning(m, -w / 2 + .25, w / 2 - .25, 0, 3.35, 1.7, r.integers(0, 6), .55)
    if name:
        width = min(w * .74, 6.2)
        if floors > 1:
            sign(m, name, 0, -.02, h0 - .1, min(width, 4.6))
        else:
            slab(m, -w * .43, -.08, w * .43, .3, top, top + 1.7, shade(wall, .95))
            sign(m, name, 0, -.1, top + .22, width)
    flat_roof(m, -w / 2, 0, w / 2, d, top, .7, wall, trim)
    if floors > 1:
        fancy_parapet(m, w, top, r, wall, trim)
    roof_clutter(m, r, -w / 2, 0, w / 2, d, top)
    # back yard: door, bins, a drainpipe
    m.tube('plain', [(w / 2 - .4, d + .1, 0), (w / 2 - .4, d + .1, top)], .06, 4, '#b9b3a6')
    door(m, -w * .2, d, 0, 1.0, 'door', '#9a9184', 2.1, back=True)
    if r.random() < .75:
        paint(m, r, w, d, min(top - .2, 7.6))
    return m, wall


def paint(m, r, w, d, h):
    """A mural on a side wall, near the street."""
    name, size = MURALS[r.integers(4)], min(h - .5, d * .8)
    side = r.choice([-1, 1])
    x = side * (w / 2 + .03)
    ends = ((x, .6), (x, .6 + size)) if side > 0 else ((x, .6 + size), (x, .6))
    m.wall('sh_murals', *ends, .4, .4 + size, mural(name), '#e9e4da', NOCOL, (.85, 1))


def corner_side(m, s, w, d, floors, k):
    """The side of a corner building, which looks at a street too: a shop window
    with an awning below and a painting above. s: 1 right, -1 left."""
    g = Mesh()                                              # facing -y, the wall at y = 0
    span = min(d - 2.4, 9.0)
    slab(g, -span / 2 - .12, -.08, span / 2 + .12, 0, .5, .62, '#f5efe0', 'plain', 'sewt')
    slab(g, -span / 2 - .12, -.08, span / 2 + .12, 0, 2.8, 2.94, '#f5efe0', 'plain', 'sewtb')
    count = 3
    for j in range(count):
        a, b = (-span / 2 + span * q / count for q in (j, j + 1))
        g.wall('sh_panes', (a, -.05), (b, -.05), .62, 2.8, pane(('cafe', 'boutique', 'bar')[k % 3]), '#f4f2ee', NOCOL)
        for x in (a, b) if j == 0 else (b,):
            slab(g, x - .07, -.1, x + .07, 0, .5, 2.8, '#f5efe0', 'plain', 'sew')
    awning(g, -span / 2 - .1, span / 2 + .1, 0, 3.4, 1.3, k % 6, .5)
    tall = min((floors - 1) * FLOOR - .3, d - 2)
    if tall > 2.5:
        slab(g, -tall / 2 - .12, -.07, tall / 2 + .12, 0, 3.98, 4.18 + tall, '#f5efe0', 'plain', 'sewt')
        g.wall('sh_murals', (-tall / 2, -.09), (tall / 2, -.09), 4.08, 4.08 + tall, mural(MURALS[k % 4]), '#efe9dd', NOCOL, (.9, 1))
    m.add(g, (s * w / 2, d / 2, 0), 90 * s)


def door(m, x, y, z, w, name, trim, h=2.2, back=False):
    """A door with a frame standing 12 cm proud, a dark reveal and a step."""
    s = 1 if back else -1
    y0, y1 = sorted((y, y + s * .14))
    for a, b in ((x - w / 2 - .14, x - w / 2), (x + w / 2, x + w / 2 + .14)):
        slab(m, a, y0, b, y1, z, z + h + .14, trim, faces='nsew')
    slab(m, x - w / 2, y0, x + w / 2, y1, z + h, z + h + .14, trim, faces='nsb')
    ends = ((x + w / 2, y + .03), (x - w / 2, y + .03)) if back else ((x - w / 2, y - .03), (x + w / 2, y - .03))
    m.wall('sh_panes', *ends, z + .03, z + h, pane(name), '#ece8de', NOCOL, (.75, .95))


def hotel(r, w, d, floors, name, colours=None):
    """Art deco: a stepped centre with fins and a blade sign, ledges over the
    windows, a colonnade with a terrace on the street."""
    m = Mesh()
    wall, accent, trim = colours or (WALLS[r.integers(len(WALLS))], ['#e98e86', '#5fb0ad', '#e9b765', '#7f94c4'][r.integers(4)], '#f7f1e3')
    foot(m, w, d), forecourt(m, w, 5.0, '#e0c9b4')
    set_back, h0 = 3.4, 3.9
    top = h0 + (floors - 1) * FLOOR
    centre = w * .24
    # ground floor stands back behind columns
    shell(m, -w / 2, set_back, w / 2, d, 0, h0, [(.5, 2.8, [(w * .2, w * .26, 'cafe'), (w * .8, w * .26, 'bar')])],
          colour=shade(wall, .97))
    door(m, 0, set_back, 0, 2.4, 'glassdoor', accent, 2.9)
    slab(m, -w / 2, -.2, w / 2, set_back + .1, h0 - .45, h0, trim, faces='sewb')
    solid(m, -w / 2, -.2, w / 2, set_back, h0 - .45, h0)
    count = max(4, int(w / 3.6))
    for k in range(count + 1):
        x = -w / 2 + .3 + (w - .6) * k / count
        if abs(x) > 1.0:
            m.tube('sh_plaster', [(x, .15, 0), (x, .15, h0 - .4)], .2, 8, trim, caps=False)
            slab(m, x - .28, -.13, x + .28, .43, 0, .3, accent)
            solid(m, x - .2, -.05, x + .2, .35, 0, h0 - .4)
    for f, q in enumerate((.30, .16)):
        slab(m, -w / 2 - .04, -.24 - .01 * f, w / 2 + .04, .1, h0 - q - .05, h0 - q + .03, accent, 'plain', 'sew')
    # rooms
    n = max(2, int((w / 2 - centre / 2) / 2.9))
    wing = w / 2 - centre / 2
    rows, side = [], []
    for f in range(1, floors):
        z = h0 + (f - 1) * FLOOR
        cells = spaced(wing, n, min(2.0, wing / n - .5), 'deco', .2)
        rows.append((z + .8, z + 2.25, cells + [(c + w - wing, a, b) for c, a, b in cells]))
        side.append((z + .8, z + 2.2, spaced(d, 4, 1.3, 'slider', .8)))
    shell(m, -w / 2, 0, w / 2, d, h0, top, rows, side, side, side, wall, base=-9)
    for f in range(1, floors):
        z = h0 + (f - 1) * FLOOR
        for a, b in ((-w / 2, -centre / 2), (centre / 2, w / 2)):
            slab(m, a - (.3 if a < -centre else 0), -.55, b + (.3 if b > centre else 0), .05, z + 2.32, z + 2.46, trim, faces='sewtb')
            slab(m, a, -.05, b, .05, z + .5, z + .62, accent, 'plain', 's')
    # the centre: 60 cm proud, higher, three fins
    ct = top + 2.6
    slab(m, -centre / 2, -.6, centre / 2, 1.4, h0, ct, wall, faces='nsewtb', grade=(.95, 1))
    cells = [(h0 + (f - 1) * FLOOR + .7, h0 + (f - 1) * FLOOR + 2.3) for f in range(1, floors)]
    for lo, hi in cells:
        m.wall('sh_panes', (-centre * .3, -.62), (centre * .3, -.62), lo, hi, pane('deco'), '#e8eef0', NOCOL)
    for k in (-1, 0, 1):
        x = k * centre * .36
        slab(m, x - .14, -.95, x + .14, -.55, h0 + .1, ct + (1.5 if k == 0 else .6), accent if k == 0 else trim)
    for k, z in enumerate((ct - .7, ct - .4, ct - .1)):
        slab(m, -centre / 2 - .08, -.68, centre / 2 + .08, 1.45, z, z + .12, accent if k % 2 else trim, faces='nsewtb')
    if name:
        blade_sign(m, name, centre * .36 + .4, -.6, h0 + .6, min(6.4, top - h0 + 1.0), .3)
    flat_roof(m, -w / 2, 0, w / 2, d, top, .8, wall, trim)
    roof_clutter(m, r, -w / 2, 2, w / 2, d, top, 4)
    return m, wall


def flats(r, w, d, floors):
    """Apartments with balconies, garages below and stairs up one side."""
    m = Mesh()
    wall, trim = WALLS[r.integers(len(WALLS))], '#f5efe0'
    second = shade(wall, .82)
    foot(m, w, d), forecourt(m, w)
    h0, lane = 2.9, 1.2
    stairs = lane * 2 + .1
    x0, x1 = -w / 2, w / 2 - stairs                         # the stair runs along the right side
    top = h0 + (floors - 1) * FLOOR
    width = x1 - x0
    bays = max(2, int(width / 4.4))
    rows = [(.02, 2.35, [(c, a, r.choice(['garage', 'garage', 'roller', 'garage'])) for c, a, _ in spaced(width, bays, 2.9, '', .2)])]
    side = [(1.2, 1.8, spaced(d, 2, .8, 'plain', 1))]
    for f in range(1, floors):
        z = h0 + (f - 1) * FLOOR
        rows.append((z + .06, z + 2.25, [(c + (.5 if k % 2 else -.5) * .6, 2.1, r.choice(['french', 'slider', 'french', 'lit']))
                                         for k, (c, _, _) in enumerate(spaced(width, bays, 2, '', .2))]))
        side.append((z + .85, z + 2.1, spaced(d, 3, 1.2, r.choice(['sash', 'slider']), .8)))
    shell(m, x0, 0, x1, d, 0, top, rows, side, side, side, wall)
    kind = r.choice(['rail', 'bars'])
    metal = r.choice(['#f2efe6', '#3a4a52', '#5aa39c'])
    for f in range(1, floors):
        z = h0 + (f - 1) * FLOOR + .03
        for k, (c, _, _) in enumerate(rows[f][2]):
            c += x0
            balcony(m, max(x0, c - 1.6), min(x1, c + 1.6), 0, z, 1.5, kind, metal, trim)
            if r.random() < .3:                             # a towel over the rail
                u = r.uniform(-1.1, .2)
                band = r.integers(0, 6)
                m.quad('sh_cloth', (c + u, -1.52, z + .35), (c + u + .8, -1.52, z + .35), (c + u + .8, -1.52, z + 1.14),
                       (c + u, -1.52, z + 1.14), (band / 8 + .01, 0, (band + 1) / 8 - .01, .9), role=NOCOL)
    # outside stair: one flight a floor, up one lane and back up the other, landings at the doors
    for f in range(1, floors):
        z0, z1 = (0 if f == 1 else h0 + (f - 2) * FLOOR), h0 + (f - 1) * FLOOR
        run = min(6.2, d - 2.8)
        ya, yb = (1.2, 1.2 + run) if f % 2 else (1.2 + run, 1.2)
        a, b = (x1 + stairs - lane, x1 + stairs) if f % 2 else (x1 + .1, x1 + .1 + lane)
        steps(m, a, b, ya, z0, yb, z1, '#cfc5b4')
        lo, hi = (yb, yb + 1.4) if f % 2 else (yb - 1.4, yb)
        slab(m, x1, lo, x1 + stairs, hi, z1 - .16, z1, '#e6ddcc', faces='nsewtb')
        solid(m, x1, lo, x1 + stairs, hi, z1 - .16, z1)
        out = x1 + stairs - .03
        far = hi - .03 if f % 2 else lo + .03
        railing(m, [(b - .03, ya), (b - .03, yb)], [z0, z1], 'bars', metal)
        railing(m, [(out, yb), (out, far), (x1, far)], z1, 'bars', metal)
        if f == floors - 1:                                 # nothing goes on from the last landing
            near = lo + .03 if f % 2 else hi - .03
            gap = (x1, a) if f % 2 else (b, out)
            railing(m, [(gap[0], near), (gap[1], near)], z1, 'bars', metal)
        side_x = x1 + .03
        m.wall('sh_panes', (side_x, (lo + hi) / 2 - .45), (side_x, (lo + hi) / 2 + .45), z1, z1 + 2.05, pane('door'),
               r.choice(['#d98a6c', '#7fb0ae', '#e8d9a8']), NOCOL)
    for z in [h0 + FLOOR * f for f in range(floors - 1)]:
        slab(m, x0 - .04, -.06, x1 + .04, .1, z - .3, z - .12, trim, faces='sewtb')
    slab(m, x0 + .01, -.03, x1 - .01, .02, h0 - .29, h0 - .13, second, 'plain', 's')
    if r.random() < .5:
        pitched_roof(m, x0, 0, x1, d, top + .1, min(3, width * .2), .5, ROOFS[r.integers(5)])
    else:
        flat_roof(m, x0, 0, x1, d, top, .8, wall, trim)
        roof_clutter(m, r, x0, 0, x1, d, top)
    return m, wall


def cafe(r, w, d, name='cafe'):
    """One floor, a terrace in front and a roof terrace under slats."""
    plot = Mesh()
    foot(plot, w, d), forecourt(plot, w, 5.2, '#c98d6c')
    lane = 1.3                                              # kept free along the right side for the stairs to the roof
    w -= lane
    m = Mesh()
    wall, trim = r.choice(['#f3e3c3', '#efb79f', '#a7d3cc']), '#7a4b34'
    front = 3.0
    h = 3.7
    n = max(2, int(w / 4.2))
    shell(m, -w / 2, front, w / 2, d, 0, h, [(.45, 2.7, [q for q in spaced(w, n + n % 2, w / (n + n % 2) - 1.1, 'cafe', .9)])],
          colour=wall)
    door(m, 0, front, 0, 1.7, 'glassdoor', trim, 2.7)
    awning(m, -w / 2 + .1, w / 2 - .1, front, 3.3, 2.4, r.integers(0, 6), .7)
    sign(m, name, 0, front - .02, h - .1, 5.0)
    railing(m, [(-w / 2 + .1, front), (-w / 2 + .1, -.6), (-1.6, -.6)], .03, 'bars', '#4b3a30')
    railing(m, [(1.6, -.6), (w / 2 - .1, -.6), (w / 2 - .1, front)], .03, 'bars', '#4b3a30')
    slab(m, -w / 2 + .15, front + .15, w / 2 - .15, d - .15, h, h + .05, '#b98f68', 'sh_boards', 't')
    railing(m, [(w / 2 - .1, d - .3), (w / 2 - .1, d - .1), (-w / 2 + .1, d - .1), (-w / 2 + .1, front + .1), (w / 2 - .1, front + .1), (w / 2 - .1, d - 1.6)],
            h + .05, 'rail', '#f2efe6')
    solid(m, -w / 2, front, w / 2, d, h, h + .05)
    posts = [(-w / 2 + 1, front + 1.3), (w / 2 - 1, front + 1.3), (-w / 2 + 1, d - 1.2), (w / 2 - 1, d - 1.2)]
    for x, y in posts:
        slab(m, x - .08, y - .08, x + .08, y + .08, h, h + 2.7, trim, 'sh_boards', 'nsew')
    for k in range(int((w - 2) / .55)):
        x = -w / 2 + 1 + k * .55
        slab(m, x, front + .9, x + .12, d - .8, h + 2.7, h + 2.86, trim, 'sh_boards', 'ewtb')
    # stairs to the roof
    a, b = w / 2, w / 2 + 1.25
    steps(m, a + .05, b, d - 7.6, 0, d - 1.6, h + .05, '#b98f68', 'sh_boards')
    slab(m, a, d - 1.6, b, d - .3, h - .13, h + .05, '#b98f68', 'sh_boards')
    solid(m, a, d - 1.6, b, d - .3, h - .13, h + .05)
    slab(m, b - .14, d - .44, b, d - .3, -.4, h - .13, trim, 'sh_boards', 'nsew')
    slab(m, b - .14, d - 1.6, b, d - 1.46, -.4, h - .13, trim, 'sh_boards', 'nsew')
    railing(m, [(b - .03, d - 7.6), (b - .03, d - 1.6), (b - .03, d - .33), (a, d - .33)], [0, h + .05, h + .05, h + .05], 'rail', '#f2efe6')
    plot.add(m, (-lane / 2, 0, 0))
    return plot, wall


# --- Bungalows and courts ---------------------------------------------------------------

def hedge(m, x0, y0, x1, y1, h=1.0, colour='#ffffff'):
    slab(m, x0, y0, x1, y1, -.3, h, colour, 'sh_leaf', 'nsewt', grade=(.55, 1))
    solid(m, x0, y0, x1, y1, -.3, h)


def fence(m, a, b, h=1.75, colour='#b89a78'):
    """A board fence, both faces with one sheet."""
    n = math.dist(a, b) / 2.4
    p = [(*a, -.5), (*b, -.5), (*b, h), (*a, h)]
    t = [(0, 0), (0, n), ((h + .5) / 2.4, n), ((h + .5) / 2.4, 0)]                   # boards stand upright
    order = (0, 1, 2, 0, 2, 3)
    light = np.array([.62, .62, 1, .62, 1, 1])[:, None]
    m.tris('sh_boards', [p[i] for i in order], [t[i] for i in order], rgb(colour) * light, NOCOL)
    m.quad('plain', (*a, -.5), (*b, -.5), (*b, h), (*a, h), role=COL)


def bungalow(r, w, d):
    """A beach house on its plot: porch, drive and garage, front garden, fences."""
    m = Mesh()
    board = r.random() < .4
    wall = WALLS[r.integers(len(WALLS))]
    trim, roof = '#f6f1e4', ROOFS[r.integers(5)]
    mat = 'sh_boards' if board else 'sh_plaster'
    mirror = r.choice([-1, 1])                              # which side the drive is on
    drive = 3.5
    front = r.uniform(4.6, 6.0)
    hw = w - drive - 1.6                                    # house width
    cx = -mirror * (w / 2 - hw / 2 - .7)
    x0, x1 = cx - hw / 2, cx + hw / 2
    deep = min(d - front - 5.0, r.uniform(9, 12))
    y0, y1 = front, front + deep
    fl, h = .45, 3.35
    slab(m, x0 - .02, y0 - .02, x1 + .02, y1 + .02, -1.4, fl, '#a2978a', 'sh_concrete', 'nsew')
    porch_w = hw * r.uniform(.45, .6)
    px0, px1 = (x0, x0 + porch_w) if mirror > 0 else (x1 - porch_w, x1)
    dx = (px0 + px1) / 2 - x0
    other = (px1 - x0 + hw) / 2 if mirror > 0 else (px0 - x0) / 2
    kind = r.choice(['sash', 'slider', 'shutter', 'blind', 'lit'])
    rows = [(1.25, 2.65, [(dx + porch_w * .27, 1.2, kind), (other, min(2.0, hw - porch_w - .8), kind)])]
    side = [(1.4, 2.5, spaced(deep, 2, 1.2, 'sash', 1))]
    shell(m, x0, y0, x1, y1, fl, h, rows, side, side, side, wall, mat, base=.2)
    door(m, x0 + dx - porch_w * .2, y0, fl, 1.0, 'door', trim, 2.1)
    for c, ww, _ in rows[0][2]:
        slab(m, x0 + c - ww / 2 - .12, y0 - .1, x0 + c + ww / 2 + .12, y0 + .03, 1.13, 1.25, trim, faces='sewtb')
        slab(m, x0 + c - ww / 2 - .12, y0 - .06, x0 + c + ww / 2 + .12, y0 + .03, 2.65, 2.78, trim, faces='sewb')
    # porch
    py = y0 - 2.1
    slab(m, px0, py, px1, y0, -.6, fl, '#cbb394', 'sh_boards')
    solid(m, px0, py, px1, y0, -.6, fl)
    for x in np.linspace(px0 + .12, px1 - .12, 3):
        slab(m, x - .09, py + .05, x + .09, py + .23, fl, 2.75, trim, faces='nsew')
    m.quad('sh_tiles', (px0 - .3, py - .35, 2.7), (px1 + .3, py - .35, 2.7), (px1 + .3, y0 + .1, 3.3), (px0 - .3, y0 + .1, 3.3),
           colour=roof, role=NOCOL)
    slab(m, px0 - .3, py - .35, px1 + .3, py - .28, 2.54, 2.72, trim, 'plain', 'nsew')
    gate = x0 + dx - porch_w * .2
    railing(m, [(px0 + .1, y0), (px0 + .1, py + .1), (gate - .7, py + .1)], fl, 'rail', trim, .85)
    railing(m, [(gate + .7, py + .1), (px1 - .1, py + .1), (px1 - .1, y0)], fl, 'rail', trim, .85)
    steps(m, gate - .65, gate + .65, py - .65, 0, py, fl, '#cfc4b2', count=2)
    pitched_roof(m, x0, y0, x1, y1, h, r.uniform(1.7, 2.5), .6, roof, r.random() < .6, wall)
    if r.random() < .5:
        slab(m, cx - .35, y1 - 3, cx + .35, y1 - 2.3, h, h + 3.0, shade(wall, .85))
    # path, drive, garage
    gx = mirror * (w / 2 - drive / 2 - .3)
    lane = '#c9bfae'
    slab(m, gate - .6, -.6, gate + .6, py - .6, -1.2, .05, lane, 'sh_concrete')
    solid(m, gate - .6, -.6, gate + .6, py - .6, -1.2, .05)
    slab(m, gx - drive / 2 + .3, -.6, gx + drive / 2 - .3, y0 + 4.0, -.4, .05, lane, 'sh_concrete')
    ga, gb = gx - drive / 2 + .05, gx + drive / 2 - .05
    if r.random() < .65:
        shell(m, ga, y0 + 4, gb, y0 + 9.5, -.5, 2.6, [(.05, 2.2, [((gb - ga) / 2, 2.6, 'garage')])], colour=wall)
        flat_roof(m, ga, y0 + 4, gb, y0 + 9.5, 2.6, .25, wall, trim)
    else:                                                   # a carport
        slab(m, ga, y0 + 3, gb, y0 + 8.6, 2.5, 2.66, '#d8d2c2', 'sh_boards', 'nsewtb')
        for x in (ga + .1, gb - .1):
            for y in (y0 + 3.1, y0 + 8.4):
                slab(m, x - .06, y - .06, x + .06, y + .06, 0, 2.5, trim, 'plain', 'nsew')
    # front edge
    edge = (-w / 2 + .1, gx - drive / 2) if mirror > 0 else (gx + drive / 2, w / 2 - .1)
    style = r.integers(0, 3)
    for a, b in ((edge[0], gate - .7), (gate + .7, edge[1])):
        if b - a < .4:
            continue
        if style == 0:
            hedge(m, a, .1, b, .75, r.uniform(.7, 1.1))
        elif style == 1:
            railing(m, [(a, .15), (b, .15)], 0, 'picket', trim, cap=False)
        else:
            slab(m, a, .05, b, .3, -.4, .8, wall, grade=(.7, 1))
            slab(m, a - .03, 0, b + .03, .35, .8, .9, trim)
            solid(m, a, .05, b, .3, -.4, .9)
    tone = r.choice(['#c3a581', '#a98b6d', '#d8cfc0', '#9fb3a6'])
    fence(m, (-w / 2 + .05, y0), (-w / 2 + .05, d - .1), 1.75, tone)
    fence(m, (w / 2 - .05, y0), (w / 2 - .05, d - .1), 1.75, tone)
    fence(m, (-w / 2 + .05, d - .1), (w / 2 - .05, d - .1), 1.75, tone)
    # the garden: grass before and behind, or a paved yard with a paddling pool
    dry = r.choice(['#ccd2ac', '#dcc78f', '#d4cfa0', '#c4d0a6'])
    for a, b in ((edge[0], gate - .7), (gate + .7, edge[1])):
        if b - a > .5:
            slab(m, a, .3, b, y0, 0, .07, dry, 'gr_lawn', 't')
    paved = d - y1 > 5.5 and r.random() < .45
    slab(m, -w / 2 + .1, y1, w / 2 - .1, d - .15, -.3, .07, '#dccbb0' if paved else dry, 'sh_concrete' if paved else 'gr_lawn', 't')
    if paved:
        px, py2 = cx + r.uniform(-1.5, 1.5), (y1 + d) / 2 + .3
        slab(m, px - 2.3, py2 - 1.6, px + 2.3, py2 + 1.6, 0, .22, '#f7f3ea', 'sh_concrete')
        slab(m, px - 2.0, py2 - 1.3, px + 2.0, py2 + 1.3, .1, .25, '#4fb9cc', 'sh_concrete', 't')
        solid(m, px - 2.3, py2 - 1.6, px + 2.3, py2 + 1.6, 0, .22)
    elif r.random() < .35:                                  # washing line
        a, b = x0 + .6, x1 - .6
        y = d - 1.8
        for x in (a, b):
            slab(m, x - .04, y - .04, x + .04, y + .04, 0, 1.9, '#d9d4c6', 'plain', 'nsew')
        for k in range(4):
            x, band = a + .6 + k * (b - a - 1.2) / 4, r.integers(0, 8)
            m.wall('sh_cloth', (x, y), (x + .8, y), .9, 1.85, (band / 8 + .01, .02, (band + 1) / 8 - .01, .3), role=NOCOL)
    green = [(-mirror * w * .38, front * .35, r.uniform(0, 360)), (cx + hw * .3, d - 1.6, r.uniform(0, 360))]
    return m, wall, green


def court(r, w, d):
    """Two floors of small flats round a planted yard, with a gallery and stairs."""
    m = Mesh()
    wall, trim = WALLS[r.integers(len(WALLS))], '#f5efe0'
    foot(m, w, d)
    wing, h = 7.0, 2 * FLOOR
    yard = (-w / 2 + wing, w / 2 - wing)
    slab(m, yard[0], -.4, yard[1], d - wing, -.3, .06, '#d2a883', 'sh_concrete', 't')
    solid(m, yard[0], -.4, yard[1], d - wing, -.3, .06)
    deep = d - wing
    side_rows = [(f * FLOOR + .8, f * FLOOR + 2.1, spaced(d, 5, 1.2, ('sash', 'slider')[f], 1)) for f in (0, 1)]
    end_rows = [(f * FLOOR + .75, f * FLOOR + 2.15, spaced(wing, 2, 1.6, ('shutter', 'french')[f], .5)) for f in (0, 1)]
    inner = [(f * FLOOR + .8, f * FLOOR + 2.1, spaced(deep, 4, 1.3, ('slider', 'blind')[f], .5)) for f in (0, 1)]
    for s in (-1, 1):
        a, b = sorted((s * w / 2, s * (w / 2 - wing)))
        shell(m, a, 0, b, d, -.2, h, end_rows, (), side_rows if s < 0 else inner, inner if s < 0 else side_rows, wall)
        pitched_roof(m, a, 0, b, d, h, 1.5, .5, ROOFS[0] if s < 0 else ROOFS[2])
    n = max(2, int((yard[1] - yard[0]) / 3))
    back = [(f * FLOOR + .8, f * FLOOR + 2.1, spaced(yard[1] - yard[0], n, 1.3, 'sash', .3)) for f in (0, 1)]
    shell(m, yard[0], deep, yard[1], d, -.2, h, back, back, colour=wall)
    pitched_roof(m, yard[0] - 1, deep, yard[1] + 1, d, h, 1.5, .5, ROOFS[1])
    z = FLOOR
    gallery = 1.4
    for x0, y0, x1, y1 in ((yard[0], .5, yard[0] + gallery, deep), (yard[1] - gallery, .5, yard[1], deep),
                           (yard[0] + gallery, deep - gallery, yard[1] - gallery, deep)):
        slab(m, x0, y0, x1, y1, z - .18, z, trim, faces='nsewtb')
        solid(m, x0, y0, x1, y1, z - .18, z)
    x0, x1 = yard[0] + gallery - .05, yard[1] - gallery + .05
    railing(m, [(yard[0], .55), (x0, .55), (x0, deep - gallery - 6.6)], z, 'rail', trim)
    railing(m, [(x0, deep - gallery - 5.2), (x0, deep - gallery), (x1, deep - gallery), (x1, .55), (yard[1], .55)], z, 'rail', trim)
    for x in (x0, x1):
        for y in np.linspace(.6, deep - gallery, 4):
            slab(m, x - .08, y - .08, x + .08, y + .08, 0, z - .18, trim, 'plain', 'nsew')
    # the stair climbs along the left gallery and meets its gap
    steps(m, x0 + .05, x0 + 1.25, deep - gallery - 13.5, .05, deep - gallery - 6.6, z, '#d9cdb9')
    slab(m, x0, deep - gallery - 6.6, x0 + 1.25, deep - gallery - 5.2, z - .18, z, trim, faces='nsewtb')
    solid(m, x0, deep - gallery - 6.6, x0 + 1.25, deep - gallery - 5.2, z - .18, z)
    railing(m, [(x0 + 1.25, deep - gallery - 13.5), (x0 + 1.25, deep - gallery - 6.6), (x0 + 1.25, deep - gallery - 5.2),
                (x0, deep - gallery - 5.2)], [.05, z, z, z], 'bars', trim)
    for s in (-1, 1):                                       # doors under and on the gallery
        x = s * (w / 2 - wing - .03)
        for k in range(3):
            y = 2.0 + k * deep / 4 + deep / 8
            for f in (0, 1):
                e = ((x, y - .45), (x, y + .45)) if s < 0 else ((x, y + .45), (x, y - .45))
                m.wall('sh_panes', *e, f * FLOOR + .06, f * FLOOR + 2.1, pane('door'), ['#7fb0ae', '#d98a6c', '#e8d9a8'][k], NOCOL)
    hedge(m, -1.1, 4, 1.1, deep - 9 if deep > 17 else deep - 7, .6)
    slab(m, yard[0] + .02, -.2, yard[1] - .02, .1, 2.6, 3.0, wall)                 # gateway beam
    return m, wall, [(0, 6, 40), (0, deep - 9.5, 200)]


def duplex(r, w, d):
    """A small modern house with a flat roof, a deck above the garage and boards."""
    m = Mesh()
    wall, dark = r.choice(['#f3eee2', '#f1d9c0', '#c9dcd6', '#e9d6d2']), r.choice(['#b98a5e', '#8fa9a6', '#c58c6d', '#6f7f88'])
    front, deep = 4.0, min(12.0, d - 7)
    y0, y1 = front, front + deep
    foot_z = -1.4
    slab(m, -w / 2 + .6, y0, w / 2 - .6, y1, foot_z, .1, '#a2978a', 'sh_concrete', 'nsew')
    x0, x1, split = -w / 2 + .6, w / 2 - .6, -w / 2 + .6 + (w - 1.2) * .46
    shell(m, x0, y0, x1, y1, 0, FLOOR, [(.03, 2.4, [((split - x0) / 2, min(4.6, split - x0 - .6), 'garage')])],
          [(.3, 2.4, [((x1 - x0) / 2, 4.2, 'french')])], [(.9, 2.2, spaced(deep, 2, 1.4, 'plain', 1))],
          [(.9, 2.2, spaced(deep, 2, 1.4, 'plain', 1))], wall)
    door(m, (split + x1) / 2, y0, .02, 1.2, 'door', dark, 2.3)
    side = [(FLOOR + .8, FLOOR + 2.2, spaced(deep - 3, 2, 1.6, 'slider', .8))]
    shell(m, split, y0 - .8, x1, y1, FLOOR, 2 * FLOOR, [(FLOOR + .5, FLOOR + 2.5, [((x1 - split) / 2, (x1 - split) * .66, 'slider')])],
          (), side, side, dark, 'sh_boards', base=-9)
    shell(m, x0, y0 + 3, split, y1, FLOOR, 2 * FLOOR, [(FLOOR + .05, FLOOR + 2.3, [((split - x0) / 2, 2.6, 'french')])], (), (), side, wall, base=-9)
    slab(m, split, y0 - .8, x1, y0, FLOOR - .02, FLOOR, dark, faces='b')
    slab(m, x0, y0, split, y0 + 3, FLOOR, FLOOR + .05, '#b98f68', 'sh_boards', 't')
    railing(m, [(x0 + .05, y0 + 3), (x0 + .05, y0 + .05), (split, y0 + .05)], FLOOR + .05, 'bars', '#4a555b')
    for a, b, y in ((split, x1, y0 - .8), (x0, split, y0 + 3)):
        flat_roof(m, a, y, b, y1, 2 * FLOOR, .3, wall, '#ddd5c4')
    slab(m, x0 + .3, -.6, split - .2, y0, -.4, .05, '#cfc6b6', 'sh_concrete')
    slab(m, (split + x1) / 2 - .8, -.6, (split + x1) / 2 + .8, y0, -.4, .05, '#cfc6b6', 'sh_concrete')
    hedge(m, x1 - 1.0, .2, x1 + .3, y0 - 1.2, .7)
    for e in (-1, 1):
        fence(m, (e * (w / 2 - .05), y0), (e * (w / 2 - .05), d - .1), 1.8, dark)
    fence(m, (-w / 2, d - .1), (w / 2, d - .1), 1.8, dark)
    return m, wall, [(x1 - .5, 1.6, 30), (x0 + 2, d - 2, 80)]


def motel(r, w, d):
    """Two floors in a U round a pool, parking in the middle, a tall road sign."""
    m = Mesh()
    wall, trim, accent = '#f2c3a8', '#f7f1e3', '#2f8a8c'
    foot(m, w, d)
    slab(m, -w / 2, -.6, w / 2, d, -.4, .05, '#8f8d88', 'sh_concrete', 't')
    solid(m, -w / 2, -.6, w / 2, d, -.4, .05)
    wing, h, g = 7.5, 2 * FLOOR, 1.7
    rooms = {}
    for tag, x0, y0, x1, y1, face in (('l', -w / 2, 6, -w / 2 + wing, d - wing, 'right'), ('r', w / 2 - wing, 14, w / 2, d - wing, 'left'),
                                      ('b', -w / 2, d - wing, w / 2, d, 'front')):
        length = (x1 - x0) if face == 'front' else (y1 - y0)
        n = max(3, int(length / 4.3))
        rows = [(f * FLOOR + .9, f * FLOOR + 2.2, [(c + .7, 1.7, ('blind', 'slider', 'lit')[(k + f) % 3]) for k, (c, _, _) in
                                                   enumerate(spaced(length, n, 1, '', .2))]) for f in (0, 1)]
        back = [(f * FLOOR + 1.5, f * FLOOR + 2.1, spaced(length, n, .7, 'plain', .2)) for f in (0, 1)]
        opposite = {'front': 'back', 'left': 'right', 'right': 'left'}[face]
        shell(m, x0, y0, x1, y1, 0, h, **{face: rows, opposite: back}, colour=wall)
        flat_roof(m, x0, y0, x1, y1, h, .45, wall, trim)
        rooms[tag] = (x0, y0, x1, y1, n, length)
        for k, (c, _, _) in enumerate(spaced(length, n, 1, '', .2)):                # doors
            for f in (0, 1):
                z = f * FLOOR + .06
                e = {'front': ((x0 + c - 1.3, y0 - .03), (x0 + c - .4, y0 - .03)),
                     'right': ((x1 + .03, y0 + c - 1.3), (x1 + .03, y0 + c - .4)),
                     'left': ((x0 - .03, y1 - c + 1.3), (x0 - .03, y1 - c + .4))}[face]
                m.wall('sh_panes', *e, z, z + 2.05, pane('door'), accent, NOCOL)
    lx, rx, by = -w / 2 + wing, w / 2 - wing, d - wing
    for x0, y0, x1, y1 in ((lx, 6, lx + g, by), (rx - g, 14, rx, by), (lx + g, by - g, rx - g, by)):
        for z, t in ((FLOOR, .18), (h + .05, .14)):
            slab(m, x0, y0, x1, y1, z - t, z, trim, faces='nsewtb')
        solid(m, x0, y0, x1, y1, FLOOR - .18, FLOOR)
    rail = [(lx, 6.05), (lx + g, 6.05), (lx + g, by - g), (rx - g, by - g), (rx - g, 15.5)]
    railing(m, rail, FLOOR, 'bars', accent)
    for (ax, ay), (bx, by_) in zip(rail, rail[1:]):
        n = max(1, int(math.dist((ax, ay), (bx, by_)) / 4.5))
        for k in range(n + 1):
            x, y = ax + (bx - ax) * k / n, ay + (by_ - ay) * k / n
            slab(m, x - .07, y - .07, x + .07, y + .07, 0, h - .05, trim, 'plain', 'nsew')
    steps(m, rx - g - .1, rx, 7.6, .05, 14, FLOOR, '#d9cdb9')
    # pool behind a low fence
    px0, px1, py0, py1 = lx + 5, lx + 13, by - 21, by - 6.5
    slab(m, px0 - 2.4, py0 - 2.4, px1 + 2.4, py1 + 2.2, 0, .16, '#e6d5bd', 'sh_concrete')
    solid(m, px0 - 2.4, py0 - 2.4, px1 + 2.4, py1 + 2.2, 0, .16)
    slab(m, px0 - .25, py0 - .25, px1 + .25, py1 + .25, .16, .24, '#f7f3ea', 'sh_concrete')
    slab(m, px0, py0, px1, py1, .1, .26, '#4fb9cc', 'sh_concrete', 't')
    for x in (px0 + 2.6, px1 - 2.6):                        # lane marks on the bottom
        slab(m, x - .12, py0 + 1.5, x + .12, py1 - 1.5, .27, .275, '#3590ab', 'plain', 't')
    fence_line = [(px0 - 2.3, py0 - 2.3), (px1 + 2.3, py0 - 2.3), (px1 + 2.3, py1 + 2.1), (px0 + 2, py1 + 2.1)]
    railing(m, fence_line, .16, 'rail', '#f2efe6')
    railing(m, [(px0 - .6, py1 + 2.1), (px0 - 2.3, py1 + 2.1), (px0 - 2.3, py0 - 2.3)], .16, 'rail', '#f2efe6')
    for k in range(8):                                      # parking bays, right half
        y = by - 6 - k * 2.9
        slab(m, rx - g - 6.2, y, rx - g - .8, y + .12, .05, .07, '#f3efe2', 'plain', 't')
    # office front and the sign on two posts
    slab(m, lx - wing, 1.5, lx - .5, 6, 0, 3.6, accent, grade=(.75, 1))
    solid(m, lx - wing, 1.5, lx - .5, 6, 0, 3.6)
    m.wall('sh_panes', (lx - wing + .8, 1.47), (lx - 1.4, 1.47), .3, 2.8, pane('glassdoor'), role=NOCOL)
    slab(m, lx - wing - .2, .4, lx + .3, 6, 3.6, 3.8, trim, faces='nsewtb')
    sx = w / 2 - 6
    for x in (sx - 2.4, sx + 2.4):
        slab(m, x - .16, 1.4, x + .16, 1.8, 0, 9.4, trim, 'plain')
        solid(m, x - .16, 1.4, x + .16, 1.8, 0, 4)
    slab(m, sx - 4.0, 1.38, sx + 4.0, 1.82, 6.2, 7.9, accent, 'plain')
    for y, s in ((1.36, 1), (1.84, -1)):
        m.wall('sh_signs', (sx - 3.9 * s, y), (sx + 3.9 * s, y), 6.32, 7.78, wide('motel'), role=NOCOL)
    blade_sign(m, 'vacancy', sx - 3.2, 1.4, 2.6, 3.2, -.75)
    for k in range(5):                                      # an arrow of bulbs
        a = math.pi * k / 4
        slab(m, sx - 2.6 * math.cos(a) - .3, 1.45, sx - 2.6 * math.cos(a) + .3, 1.75, 8.1 + 1.9 * math.sin(a), 8.5 + 1.9 * math.sin(a), '#ffcf66', 'plain')
    spots = {'palm': [(px1 + 5, py0 - 5, 20), (px0 - 1.4, py0 - 6, 200), (w / 2 - 3, 6, 90)],
             'lounger': [(px0 - 1.4, py0 + 2 + k * 2.4, 90, .16) for k in range(5)],
             'table': [(px1 + 1.2, py0 + 2.5, 0, .16), (px1 + 1.2, py1 - 2.5, 40, .16)]}
    return m, wall, spots


def strip_mall(r, w, d):
    """Four little shops under one roof behind a car park."""
    m = Mesh()
    foot(m, w, d)
    slab(m, -w / 2, -.6, w / 2, d - 12, -.4, .05, '#87857f', 'sh_concrete', 't')
    solid(m, -w / 2, -.6, w / 2, d - 12, -.4, .05)
    y, h = d - 12, 4.0
    n = 4
    rows = [(.4, 2.7, [((k + .36) * w / n, w / n * .5, ('cafe', 'boutique', 'bar', 'surfshop')[k]) for k in range(n)])]
    shell(m, -w / 2, y, w / 2, d, 0, h, rows, [(.8, 2, spaced(w, 6, .9, 'roller', 1))], colour='#efd7b4')
    slab(m, -w / 2 - .2, y - 2.8, w / 2 + .2, y, 3.1, 3.5, '#dc9b7c', faces='nsewtb')
    m.quad('sh_tiles', (-w / 2 - .3, y - 3, 3.5), (w / 2 + .3, y - 3, 3.5), (w / 2 + .3, y + .3, 4.9), (-w / 2 - .3, y + .3, 4.9),
           colour='#dc9b7c', role=NOCOL)
    slab(m, -w / 2, y - 2.8, w / 2, y, 0, .15, '#d9d0c0', 'sh_concrete')
    solid(m, -w / 2, y - 2.8, w / 2, y, 0, .15)
    for k in range(n + 1):
        x = -w / 2 + .3 + k * (w - .6) / n
        slab(m, x - .2, y - 2.7, x + .2, y - 2.3, .15, 3.1, '#f5efe0')
    for k, name in enumerate(('laundry', 'tacos', 'ink', 'bikes')):
        x = -w / 2 + (k + .5) * w / n
        door(m, -w / 2 + (k + .82) * w / n, y, .15, 1.2, 'glassdoor', '#f5efe0', 2.4)
        slab(m, x - 2.6, y - 2.2, x + 2.6, y - 1.9, 3.9, 5.2, '#f5efe0')
        sign(m, name, x, y - 2.2, 4.0, 5.0)
    flat_roof(m, -w / 2, y, w / 2, d, h, 1.0, '#efd7b4')
    roof_clutter(m, r, -w / 2, y, w / 2, d, h, 6)
    for k in range(int(w / 2.8)):
        x = -w / 2 + 1 + k * 2.8
        slab(m, x, y - 9, x + .12, y - 4, .05, .075, '#f3efe2', 'plain', 't')
    return m, '#efd7b4', {'palm': [(-w / 2 + 1.2, .8, 0), (w / 2 - 1.2, .8, 100)]}


# --- Props ----------------------------------------------------------------------------

def palm(seed, height, detail):
    m = Mesh()
    r = np.random.default_rng(seed)
    lean = r.uniform(-.09, .09, 2) * height
    n = (4, 2, 1)[detail]
    t = np.linspace(0, 1, n + 1)
    path = np.column_stack([lean[0] * t**2, lean[1] * t**2, -.4 + (height + .4) * t])
    m.tube('sh_boards', path, .20 - .07 * t, (5, 4, 3)[detail], '#b39a7c', caps=False)
    top = path[-1]
    fronds, cuts = ((15, 2), (9, 2), (6, 1))[detail]
    u0, v0, u1, v1 = leaves('frond')
    mid = (v0 + v1) / 2
    for k in range(fronds):
        a = math.tau * k / fronds + r.uniform(-.2, .2)
        rise, reach = r.uniform(-.25, 1.0) if detail < 2 else .35, r.uniform(2.7, 3.4)
        out, across = np.array([math.cos(a), math.sin(a), 0]), np.array([-math.sin(a), math.cos(a), 0])
        s = np.linspace(0, 1, cuts + 1)
        spine = [top + out * reach * q * (1 - .12 * q) + np.array([0, 0, 1]) * (rise * 1.5 * q - (1.7 + rise) * q * q) for q in s]
        tone = .78 + .3 * r.random()
        for i in range(cuts):
            for side in (-1, 1):
                if detail == 2 and side < 0:
                    # one flat leaf: both halves in a single sheet
                    m.quad('sh_cut', spine[i] - across * .8, spine[i + 1] - across * .8, spine[i + 1] + across * .8,
                           spine[i] + across * .8, (u0, v0, u1, v1), shade('#ffffff', tone), NOCOL)
                    break
                drop = np.array([0, 0, -.32])
                e0, e1 = spine[i] + across * side * .85 + drop, spine[i + 1] + across * side * .85 + drop
                m.quad('sh_cut', spine[i], spine[i + 1], e1, e0,
                       (u0 + (u1 - u0) * s[i], mid, u0 + (u1 - u0) * s[i + 1], v1 if side > 0 else v0),
                       shade('#ffffff', tone), NOCOL)
    if detail == 0:
        for k in range(5):                                  # dry skirt under the crown
            a = math.tau * k / 5
            p = top + np.array([math.cos(a) * .3, math.sin(a) * .3, -1.1])
            m.tris('sh_cut', [top, p + (-.25 * math.sin(a), .25 * math.cos(a), 0), p + (.25 * math.sin(a), -.25 * math.cos(a), 0)],
                   [(.1, .87), (.3, .84), (.3, .9)], '#c9a878', NOCOL)
        solid(m, -.2, -.2, .2, .2, -.4, 3)
    return m


def bush(name, w, h, sheets):
    m = Mesh()
    for k in range(sheets):
        a = math.pi * k / sheets + .3
        u, v = math.cos(a) * w / 2, math.sin(a) * w / 2
        m.quad('sh_cut', (-u, -v, -.28), (u, v, -.28), (u, v, h), (-u, -v, h), leaves(name), role=NOCOL, grade=(.7, 1.05))
    return m


def canopy(m, x, y, z, radius, band, sides=8, rise=.55):
    """A striped parasol."""
    u = (band + .1) / 8, (band + .9) / 8
    for k in range(sides):
        a, b = math.tau * k / sides, math.tau * (k + 1) / sides
        v = .06 + .5 * (k % 2) * .5
        m.tris('sh_cloth', [(x + radius * math.cos(a), y + radius * math.sin(a), z), (x + radius * math.cos(b), y + radius * math.sin(b), z),
                            (x, y, z + rise)], [(u[0], v), (u[1], v), (sum(u) / 2, v)], shade('#ffffff', .9 + .1 * (k % 2)), NOCOL)


def towel(m, x, y, band, turn=0.0):
    c = Mesh()
    c.quad('sh_cloth', (-.42, -.9, .24), (.42, -.9, .24), (.42, .9, .24), (-.42, .9, .24), (band / 8 + .01, 0, (band + 1) / 8 - .01, .8), role=NOCOL)
    m.add(c, (x, y, 0), turn)


def parasol_set(band, detail, slope):
    m = Mesh()
    if detail < 2:
        m.tube('plain', [(0, 0, -.3), (.12, 0, 2.15)], .03, 3, '#f0ece2', caps=False)
    canopy(m, .12, 0, 1.75, 1.25, band, (10, 6, 4)[detail])
    for k, x in enumerate((-.75, .75)):
        on_sand(m, x, -.3, (band + 2 + k * 3) % 8, k * 9 - 4, slope)
    if detail == 0:
        slab(m, .1, .7, .55, 1.0, 0, .55, ('#d95f4c', '#3f97a3', '#f0c659')[band % 3], 'plain')
        slab(m, -.5, -1.3, -.2, -1.1, 0, .45, '#e9d9b8', 'plain')
    return m


def lounger(detail):
    m = Mesh()
    m.quad('plain', (-.33, -.95, .34), (.33, -.95, .34), (.33, .35, .34), (-.33, .35, .34), colour='#f4efe4', role=NOCOL)
    m.quad('plain', (-.33, .35, .34), (.33, .35, .34), (.33, .95, .82), (-.33, .95, .82), colour='#e3ddd0', role=NOCOL)
    if detail == 0:
        for x in (-.33, .33):
            m.quad('plain', (x, -.95, .26), (x, .35, .26), (x, .35, .36), (x, -.95, .36), colour='#cfc9bc', role=NOCOL)
            for y in (-.8, .3):
                slab(m, x - .03, y - .03, x + .03, y + .03, 0, .3, '#cfc9bc', 'plain', 'nsew')
        towel(m, 0, -.2, 1)
        m = Mesh().add(m, (0, 0, .12))
    return m


def table_set(band, detail):
    m = Mesh()
    slab(m, -.45, -.45, .45, .45, .70, .75, '#f1eadb', 'plain', 'nsewt' if detail == 0 else 't')
    if detail < 2:
        m.tube('plain', [(0, 0, 0), (0, 0, 2.5)], .03, 3, '#d8d2c4', caps=False)
    canopy(m, 0, 0, 2.2, 1.35, band, (8, 6, 4)[detail])
    if detail < 2:
        for k in range(4):
            a = math.pi / 2 * k + math.pi / 4
            x, y = .95 * math.cos(a), .95 * math.sin(a)
            slab(m, x - .2, y - .2, x + .2, y + .2, .42, .47, '#8f5a3c', 'plain', 'nsewt' if detail == 0 else 't')
            if detail == 0:
                bx, by = x * 1.2, y * 1.2
                d = np.array([-math.sin(a), math.cos(a)]) * .2
                m.wall('plain', (bx - d[0], by - d[1]), (bx + d[0], by + d[1]), .45, .92, colour='#7d4d33', role=NOCOL)
                m.tube('plain', [(x, y, 0), (x, y, .43)], .025, 3, '#5a4334', caps=False)
    if detail == 0:
        solid(m, -.45, -.45, .45, .45, 0, .75)
    return m


def bench(detail):
    m = Mesh()
    slab(m, -.9, -.22, .9, .22, .42, .48, '#b98a5e', 'sh_boards', 'nsewt' if detail == 0 else 't')
    m.quad('sh_boards', (-.9, .2, .55), (.9, .2, .55), (.9, .3, .92), (-.9, .3, .92), colour='#b98a5e', role=NOCOL)
    if detail == 0:
        for x in (-.7, .7):
            slab(m, x - .04, -.2, x + .04, .25, 0, .42, '#4a5356', 'plain', 'nsew')
        solid(m, -.9, -.22, .9, .25, 0, .5)
    return m


def pier_lamp(detail):
    m = Mesh()
    m.tube('plain', [(0, 0, 0), (0, 0, 4.2)], (.07, .05), (5, 3, 3)[detail], '#2d5a66', caps=False)
    for x in (-.5, .5):
        if detail == 0:
            m.tube('plain', [(0, 0, 3.6), (x * .7, 0, 3.75), (x, 0, 4.0)], .03, 3, '#2d5a66', caps=False)
        slab(m, x - .15, -.15, x + .15, .15, 4.0, 4.32, '#fff3d2', 'plain', 'nsewtb' if detail == 0 else 'nsew')
    if detail == 0:
        slab(m, -.16, -.16, .16, .16, 0, .5, '#24474f', 'plain')
        slab(m, -.45, -.02, -.08, .02, 2.4, 3.3, '#e8b04c', 'plain')           # banner
        slab(m, .08, -.02, .45, .02, 2.4, 3.3, '#d9604c', 'plain')
    return m


def rock(seed, detail):
    """A boulder about 2 m across."""
    r = np.random.default_rng(seed)
    n, k = ((8, 5), (6, 3), (5, 2))[detail]
    m = Mesh()
    bumps = r.uniform(-1, 1, (7, 3))

    def p(i, j):
        a, e = math.tau * (i % n) / n + .3 * (j % 2), math.pi * j / k
        v = np.array([math.cos(a) * math.sin(e), math.sin(a) * math.sin(e), math.cos(e)])
        size = 1 + sum(.10 * math.sin(3 * np.dot(v, b) + q) for q, b in enumerate(bumps))
        return v * size * (1.05, .9, .72)
    for j in range(k):
        for i in range(n):
            q = [p(i, j + 1), p(i + 1, j + 1), p(i + 1, j), p(i, j)]
            tone = .55 + .4 * (1 - (j + .5) / k) + r.uniform(-.06, .06)
            tris = ([q[0], q[1], q[2]] if j < k - 1 else []) + ([q[0], q[2], q[3]] if j else [])
            if j == k - 1:
                tris = [q[0], q[2], q[3]]
            m.tris('sh_concrete', tris, [(t[0] / 3 + t[2] / 3, t[1] / 3 + t[2] / 4) for t in tris], shade('#a5937c', tone), NOCOL)
    if detail == 0:
        solid(m, -.8, -.7, .8, .7, -.7, .55)
    return m


def sheet(m, mat, a, b, c, d, uv=None, colour='#ffffff'):
    """Cloth, sails, wires: one sheet, the engine draws both its sides."""
    m.quad(mat, a, b, c, d, uv, colour, NOCOL)


SLOPES = (.045, .13)            # the sand climbs gently by the boardwalk, steeper further down
SLOPE = .09


def on_sand(m, x, y, band, turn=0.0, slope=SLOPE):
    """A towel that follows the slope of the beach."""
    a = math.radians(turn)
    q = [(x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a)) for u, v in ((-.45, -.95), (.45, -.95), (.45, .95), (-.45, .95))]
    m.quad('sh_cloth', *((u, v, .05 + v * slope) for u, v in q), (band / 8 + .01, 0, (band + 1) / 8 - .01, .8), role=NOCOL)


def ball(m, x, y, z, radius, colour, other):
    ring = [(0, -1), (.8, -.6), (.8, .6), (0, 1)]
    for (r0, z0), (r1, z1) in zip(ring, ring[1:]):
        for k in range(6):
            a, b = math.tau * k / 6, math.tau * (k + 1) / 6
            q = [(x + radius * p * math.cos(t), y + radius * p * math.sin(t), z + radius * h) for p, t, h in ((r0, a, z0), (r0, b, z0), (r1, b, z1), (r1, a, z1))]
            m.quad('plain', *q, colour=colour if k % 2 else other, role=NOCOL)


def camp(k, detail, slope):
    """People have settled here: towels in a ring, chairs, a cool box, a ball."""
    m = Mesh()
    r = np.random.default_rng(700 + k)
    n = (3, 4, 5, 2)[k]
    for q in range(n):
        a = math.tau * q / n + k
        on_sand(m, 1.9 * math.cos(a), 1.9 * math.sin(a), int(r.integers(8)), math.degrees(a) + 90 + r.uniform(-25, 25), slope)
    if k != 1:
        if detail < 2:
            m.tube('plain', [(.1, 0, -.3), (.25, 0, 2.2)], .03, 3, '#f0ece2', caps=False)
        canopy(m, .25, 0, 1.85, 1.45, (k * 2 + 1) % 6, (10, 6, 4)[detail])
    if detail < 2:
        for q in range((2, 3, 0, 1)[k]):                    # low chairs that look at the sea
            x, y = -1.0 + q * 1.1, 1.0 + .3 * (q % 2)
            z, c = y * slope + .22, ('#d95f4c', '#3f97a3', '#f0c659')[(q + k) % 3]
            sheet(m, 'plain', (x - .28, y - .5, z), (x + .28, y - .5, z), (x + .28, y, z - .05), (x - .28, y, z - .05), colour=c)
            sheet(m, 'plain', (x - .28, y, z - .05), (x + .28, y, z - .05), (x + .28, y + .4, z + .6), (x - .28, y + .4, z + .6), colour=c)
    if detail == 0:
        x, y = r.uniform(-1, 1), -1.0
        slab(m, x - .3, y - .2, x + .3, y + .2, -.1, .32, ('#3f7fb0', '#d95f4c', '#4f9a7a', '#f0c659')[k], 'plain')
        slab(m, x - .32, y - .22, x + .32, y + .22, .32, .4, '#f4f1e8', 'plain')
        slab(m, .8, .3, 1.15, .5, 0, .5, '#e9d9b8', 'plain')
        ball(m, -1.6 + k * .4, -2.4, -.05, .2, '#f4f1e8', ('#d95f4c', '#3f97a3', '#e79b3c', '#4a6fa8')[k])
    return m


def windbreak(band, detail, slope):
    """Striped cloth on poles round a few towels, against the sea breeze."""
    m = Mesh()
    p = [(-2.2, .6), (-1.2, 1.7), (.6, 1.9), (2.0, 1.0)]
    for i, ((x0, y0), (x1, y1)) in enumerate(zip(p, p[1:])):
        sheet(m, 'sh_cloth', (x0, y0, .1), (x1, y1, .1), (x1, y1, 1.15), (x0, y0, 1.15), (band / 8 + .01, 0, (band + 1) / 8 - .01, .95))
    if detail == 0:
        for x, y in p:
            m.tube('plain', [(x, y, -.2), (x, y, 1.35)], .03, 3, '#d9c49a', caps=False)
        slab(m, .9, .2, 1.4, .55, -.1, .34, '#4f9a7a', 'plain')
    for x in (-.9, .4):
        on_sand(m, x, -.2, (band + 3 + int(x > 0) * 2) % 8, 8, slope)
    return m


def gazebo(band, detail):
    """A folding party tent with a table and cool boxes."""
    m = Mesh()
    u = band / 8 + .01, (band + 1) / 8 - .01
    c = [(-1.6, -1.6), (1.6, -1.6), (1.6, 1.6), (-1.6, 1.6)]
    for (x0, y0), (x1, y1) in zip(c, c[1:] + c[:1]):
        m.tris('sh_cloth', [(x0, y0, 2.25), (x1, y1, 2.25), (0, 0, 3.15)], [(u[0], 0), (u[1], 0), (sum(u) / 2, .5)], role=NOCOL)
        m.quad('sh_cloth', (x0, y0, 1.98), (x1, y1, 1.98), (x1, y1, 2.25), (x0, y0, 2.25), (u[0], 0, u[1], .2), role=NOCOL)
        if detail < 2:
            m.tube('plain', [(x0, y0, -.5), (x0, y0, 2.2)], .035, 3, '#e6e8e6', caps=False)
    if detail < 2:
        slab(m, -1.0, .3, 1.0, 1.0, .68, .74, '#f4f1e8', 'plain', 'nsewt')
    if detail == 0:
        for x in (-.8, .8):
            slab(m, x - .04, .4, x + .04, .9, 0, .68, '#9aa0a0', 'plain', 'nsew')
        for x, h, q in ((-.6, .3, '#d95f4c'), (0, .2, '#f0c659'), (.5, .34, '#3f7fb0')):
            slab(m, x - .18, .5, x + .18, .8, .74, .74 + h, q, 'plain')
        slab(m, -1.3, -1.0, -.7, -.6, -.1, .4, '#3f7fb0', 'plain')
        ball(m, 1.0, -1.2, .1, .22, '#f0c659', '#d95f4c')
        on_sand(m, .1, -1.0, 3, 80)
    return m


def board_at(m, x, y, z, turn, lean, length, colour, stripe, flat=False):
    """A surfboard: standing in the sand, or lying (flat)."""
    b = Mesh()
    rim = [(0, 0), (.17, .15), (.25, .5), (.23, 1.1), (.12, 1.7), (0, 1.9), (-.12, 1.7), (-.23, 1.1), (-.25, .5), (-.17, .15)]
    k = length / 1.9
    for side, y0 in ((1, -.03), (-1, .03)):
        pts = [(u, y0, v * k) for u, v in rim][::side]
        for i in range(1, 9):
            b.tris('plain', [pts[0], pts[i], pts[i + 1]], np.zeros((3, 2)), colour if side > 0 else shade(colour, .85), NOCOL)
        b.quad('plain', *((p[0], y0 - .008 * side, p[2]) for p in [(-.035, 0, .1), (.035, 0, .1), (.035, 0, 1.75 * k), (-.035, 0, 1.75 * k)][::side]), colour=stripe, role=NOCOL)
    a = math.radians(90 if flat else lean)
    for chunks in b.parts.values():
        for i, (p, uv, c) in enumerate(chunks):
            chunks[i] = (np.column_stack([p[:, 0], p[:, 1] * math.cos(a) + p[:, 2] * math.sin(a), p[:, 2] * math.cos(a) - p[:, 1] * math.sin(a)]), uv, c)
    m.add(b, (x, y, z), turn)


BOARDS = [('#f4efe2', '#d95f4c'), ('#f0c659', '#24566a'), ('#3f97a3', '#f4efe2'), ('#e2674f', '#f0c659'), ('#f4efe2', '#3b6f9f'), ('#b6d29a', '#f4efe2'), ('#eeb1b8', '#8f3f57')]


def boards_stuck(detail):
    """Surfboards standing in the sand beside a few towels."""
    m = Mesh()
    for k in range(5 if detail == 0 else 3):
        board_at(m, -1.6 + k * .8, .25 * math.sin(k * 2), -.25, 12 * math.sin(k * 3), 7 + 4 * math.sin(k * 5), 2.2 - .12 * (k % 3), *BOARDS[k])
    for k in range(2):
        on_sand(m, -.8 + k * 1.7, -2.0, 1 + k * 3, 10 - 25 * k)
    return m


def kayaks(detail):
    """Kayaks on a rack, for rent."""
    m = Mesh()
    for k in range(6 if detail == 0 else 3):
        z, y = .5 + (k // 2) * .6, -.4 + .8 * (k % 2)
        c = ('#e2674f', '#f0c659', '#3f97a3', '#e79b3c', '#6da06b', '#d8707f')[k]
        m.tube('plain', [(-1.9, y, z + .1), (-1.0, y, z), (1.0, y, z), (1.9, y, z + .1)], (.03, .27, .27, .03), 6 if detail == 0 else 4, c, caps=False)
    for x in (-1.0, 1.0):
        for y in (-.8, .8):
            slab(m, x - .05, y - .05, x + .05, y + .05, -.5, 2.2, '#a98b6d', 'plain', 'nsew')
        for z in (.2, .8, 1.4):
            slab(m, x - .04, -.8, x + .04, .8, z, z + .06, '#a98b6d', 'plain', 'ewt')
    solid(m, -1.7, -.8, 1.7, .8, 0, 2)
    return m


def catamaran(k, detail):
    """A beach catamaran pulled up on the sand, its sail in broad bands."""
    m = Mesh()
    sail = [('#e2674f', '#f0c659', '#f4efe2'), ('#24566a', '#5aa7a0', '#f4efe2'), ('#8f6fae', '#eeb1b8', '#f0c659')][k]
    for x in (-1.15, 1.15):
        m.tube('plain', [(x, -2.6, .55), (x, -1.6, .25), (x, 1.2, .35), (x, 2.1, .5)], (.04, .22, .22, .12), 5 if detail == 0 else 3, '#f4f1e8')
    m.quad('plain', (-1.1, -.7, .5), (1.1, -.7, .5), (1.1, 1.3, .7), (-1.1, 1.3, .7), colour='#33434c', role=NOCOL)
    if detail < 2:
        m.tube('plain', [(0, -.6, .4), (0, -.5, 7.2)], .05, 3, '#e6e8e6', caps=False)
    top, foot = np.array((0, -.42, 6.9)), (np.array((0, -.42, 1.2)), np.array((.7, 2.2, 1.35)))
    cuts = np.linspace(0, .97, 4)
    for c, t0, t1 in zip(sail, cuts, cuts[1:]):
        a, b = (f + (top - f) * t0 for f in foot)
        d, e = (f + (top - f) * t1 for f in foot)
        sheet(m, 'plain', a, b, e, d, colour=c)
    solid(m, -1.4, -2.2, 1.4, 2.0, 0, .7)
    return m


def fire_ring(detail):
    """Stones round a burnt patch, with logs to sit on."""
    m = Mesh()
    n = 8 if detail == 0 else 5
    for k in range(n):
        a = math.tau * k / n
        slab(m, .75 * math.cos(a) - .16, .75 * math.sin(a) - .14, .75 * math.cos(a) + .16, .75 * math.sin(a) + .14, -.2, .2 + .06 * (k % 2), ('#8f8778', '#a59c8a')[k % 2], 'plain')
    slab(m, -.5, -.5, .5, .5, -.2, .1, '#2b2623', 'plain', 't')
    for a in (.4, 1.5, 2.6):
        m.tube('sh_boards', [(-.45 * math.cos(a), -.45 * math.sin(a), .12), (.35 * math.cos(a), .35 * math.sin(a), .42)], .07, 4, '#4a3b30')
    for k in range(4):
        a = math.tau * k / 4 + .4
        u, v = math.cos(a), math.sin(a)
        m.tube('sh_boards', [(2.2 * u - v * .9, 2.2 * v + u * .9, .15 + 2.2 * v * SLOPE), (2.2 * u + v * .9, 2.2 * v - u * .9, .15 + 2.2 * v * SLOPE)], .2, 6 if detail == 0 else 4, '#b99c74')
    return m


def sand_castle(detail):
    m = Mesh()
    c = '#d9bd86'
    slab(m, -.8, -.8, .8, .8, -.3, .22, c, 'plain', grade=(.8, 1))
    for x, y, h in ((-.7, -.7, .6), (.7, -.7, .55), (.7, .7, .7), (-.7, .7, .62), (0, 0, 1.0)):
        m.tube('plain', [(x, y, 0), (x, y, h), (x, y, h + .22)], (.22, .17, .01), 6 if detail == 0 else 4, c, caps=False)
    if detail == 0:
        m.tube('plain', [(0, 0, 1.15), (0, 0, 1.6)], .015, 3, '#8f6b48', caps=False)
        sheet(m, 'plain', (0, 0, 1.4), (.3, .05, 1.45), (.3, .05, 1.5), (0, 0, 1.6), colour='#d95f4c')
        m.tube('plain', [(1.3, -.4, 0), (1.3, -.4, .3)], (.12, .16), 6, '#d95f4c', caps=False)
        on_sand(m, 1.9, .9, 4, 30)
    return m


def dune_grass(detail):
    """A tuft of dry beach grass on its little hump of sand."""
    m = Mesh()
    r = np.random.default_rng(3)
    n = (26, 10, 5)[detail]
    for k in range(n):
        a, q = r.uniform(0, math.tau), r.uniform(0, .8)
        x, y, h, w = q * math.cos(a), q * math.sin(a), r.uniform(.5, 1.0), .05 * (26 / n) ** .7
        b = r.uniform(0, math.tau)
        u, v = math.cos(b) * w, math.sin(b) * w
        tip = (x * 1.5 + v * 5, y * 1.5 - u * 5, h)
        c = shade(('#a9a35e', '#c2b577', '#8f9455')[k % 3], r.uniform(.8, 1.1))
        m.tris('plain', [(x - u, y - v, -.25), (x + u, y + v, -.25), tip], np.zeros((3, 2)), c, NOCOL)
    return m


def rope_fence(detail):
    """Posts and two ropes, 8 m, to keep feet off the dunes."""
    m = Mesh()
    for x in (-4, -1.33, 1.33):
        slab(m, x - .06, -.06, x + .06, .06, -.5, .95, '#b99c74', 'sh_boards', 'nsew' if detail == 0 else 'ns')
    for z in (.45, .85)[detail:]:
        for x in (-4, -1.33, 1.33):
            for a, b, p, q in ((0, 1.33, 0, .1), (1.33, 2.67, .1, 0)):
                sheet(m, 'plain', (x + a, 0, z - p), (x + b, 0, z - q), (x + b, 0, z - q + .04), (x + a, 0, z - p + .04), colour='#d9c9a2')
    return m


def patrol_truck(detail):
    """The lifeguards' yellow pick-up."""
    m = Mesh()
    y, dark = '#f0c23c', '#2d3a42'
    slab(m, -.95, -2.4, .95, 2.4, .5, 1.05, y, 'plain', 'nsewtb', grade=(.7, 1))
    slab(m, -.96, -.6, .96, 1.0, 1.05, 1.1, y, 'plain')
    for a, b, c, d in (((-.85, -.7), (.85, -.7), (.75, -.1), (-.75, -.1)), ((.85, 1.0), (-.85, 1.0), (-.75, .8), (.75, .8)),
                       ((.88, -.7), (.88, 1.0), (.76, .8), (.76, -.1)), ((-.88, 1.0), (-.88, -.7), (-.76, -.1), (-.76, .8))):
        m.quad('plain', (*a, 1.05), (*b, 1.05), (*c, 1.68), (*d, 1.68), colour=dark, role=NOCOL)
    slab(m, -.78, -.12, .78, .82, 1.66, 1.74, y, 'plain')
    slab(m, -.6, .1, .6, .35, 1.74, 1.9, '#d9553f', 'plain')
    slab(m, -.8, 1.15, .8, 2.3, 1.06, 1.07, '#3b4147', 'plain', 't')
    if detail == 0:
        for s in (-.93, .85):
            slab(m, s, 1.0, s + .08, 2.4, 1.05, 1.35, y, 'plain')
        slab(m, -.85, 2.32, .85, 2.4, 1.05, 1.35, y, 'plain')
        board_at(m, .3, 1.0, 1.35, 180, 0, 2.6, '#d9553f', '#f4efe2', True)
        for x in (-.7, .7):
            slab(m, x - .15, -2.44, x + .15, -2.4, .75, .92, '#fff6dc', 'plain', 's')
            slab(m, x - .12, 2.4, x + .12, 2.44, .75, .92, '#c23a2c', 'plain', 'n')
    for x in (-.9, .9):
        for q in (-1.5, 1.5):
            m.tube('plain', [(x - .14, q, .4), (x + .14, q, .4)], .42, 8 if detail == 0 else 5, '#23262a')
    solid(m, -1, -2.4, 1, 2.4, .3, 1.5)
    return m


def picnic_table(detail):
    m = Mesh()
    slab(m, -.9, -.38, .9, .38, .70, .76, '#b98a5e', 'sh_boards', 'nsewtb' if detail == 0 else 't')
    for s in (-1, 1):
        slab(m, -.9, s * .75 - .14, .9, s * .75 + .14, .42, .47, '#a97c54', 'sh_boards', 'nsewt' if detail == 0 else 't')
        if detail == 0:
            for q in (-1, 1):
                m.tube('plain', [(s * .7, q * .7, 0), (s * .7, q * .15, .7)], .05, 3, '#8f6b48', caps=False)
            slab(m, s * .7 - .04, -.8, s * .7 + .04, .8, .36, .42, '#8f6b48', 'plain', 'nsew')
    if detail == 0:
        solid(m, -.9, -.8, .9, .8, 0, .75)
    return m


def make_props(world):
    def add(name, make, levels, **more):
        world.prop_model(name, *(faded(make(q), .75) for q in range(levels)), **more)
    for k, h in enumerate((8.5, 11.0, 6.2)):
        add(f'sh_palm{k}', lambda q: palm(40 + k, h, q), 3)
    for k in range(3):
        add(f'sh_table{k}', lambda q: table_set(k, q), 3)
    add('sh_lounger', lounger, 2)
    add('sh_pole', pole, 3)
    add('sh_bins', bins, 2)
    add('sh_bench', bench, 2)
    add('sh_lamp', pier_lamp, 3, lights=[world.light('#ffe2b4', 1.0, 10.0, (0, 0, 4.1))])
    add('sh_flowers', lambda q: bush('flowers', 2.0, 1.7, 3 - q), 2)
    add('sh_agave', lambda q: bush('agave', 1.7, 1.3, 3 - q), 2)
    for k in range(2):
        add(f'sh_rock{k}', lambda q: rock(60 + k, q), 3)
    for steep, slope in enumerate(SLOPES):                  # two of each: see `prop` in build_beach
        for band in range(6):
            add(f'sh_parasol{band}_{steep}', lambda q: parasol_set(band, q, slope), 3)
        for k in range(4):
            add(f'sh_camp{k}_{steep}', lambda q: camp(k, q, slope), 3)
        for k, band in enumerate((1, 4, 7)):
            add(f'sh_windbreak{k}_{steep}', lambda q: windbreak(band, q, slope), 2)
    for k in range(3):
        add(f'sh_catamaran{k}', lambda q: catamaran(k, q), 3)
        add(f'sh_gazebo{k}', lambda q: gazebo((3, 6, 5)[k], q), 3)
    for name, make, levels in (('boards', boards_stuck, 2), ('kayaks', kayaks, 2), ('fire', fire_ring, 2), ('castle', sand_castle, 2),
                               ('dune', dune_grass, 3), ('rope', rope_fence, 2), ('truck', patrol_truck, 2), ('picnic', picnic_table, 2)):
        add('sh_' + name, make, levels)


# --- Alleys ------------------------------------------------------------------------------

def alley_lanes():
    """Back lanes through the deep blocks, as roads plan.py does not know."""
    straight = [[(-688, 66), (-692, 160), (-698, 252)], [(-680, 54), (-678, -94)], [(-354, 150), (-524, 147)], [(-354, 4), (-505, -8)],
                [(-74, -513), (-245, -509)], [(-255, -503), (-412, -487)], [(-74, -362), (-245, -362)], [(-354, -128), (-446, -136)],
                [(-536, 158), (-618, 160)], [(-526, -16), (-611, -12)]]
    bend = [coast(s, -68)[:2] for s in np.linspace(530, 765, 7)]
    return [{'name': f'Alley {k + 1}', 'kind': 'alley', 'points': q} for k, q in enumerate([*straight, bend])]


def lane_shape(lane, area):
    line = LineString(plan.curve(lane['points'], 5.0)[:, :2])
    return line.buffer(plan.CLASSES['alley'][0] / 2, cap_style='flat').intersection(area)


def pole(detail):
    """A leaning power pole with a cross arm and a transformer."""
    m = Mesh()
    m.tube('sh_boards', [(0, 0, -.5), (.12, 0, 8.6)], (.15, .10), (6, 4, 3)[detail], '#8a7156', caps=False)
    slab(m, .02, -1.1, .16, 1.1, 7.9, 8.05, '#8a7156', 'sh_boards', 'nsewtb' if detail == 0 else 'ew')
    if detail < 2:
        m.tube('plain', [(.42, 0, 6.2), (.42, 0, 7.2)], .25, 7 - 2 * detail, '#9aa09c')
    if detail == 0:
        for y in (-1.0, 0, 1.0):
            m.tube('plain', [(.09, y, 8.05), (.09, y, 8.25)], .05, 4, '#d9d6cc')
        slab(m, .1, -.2, .3, .2, 1.4, 2.0, '#8d9490', 'plain')
        solid(m, -.15, -.15, .15, .15, -.5, 4)
    return m


def bins(detail):
    """Two wheeled bins, a box and a bag."""
    m = Mesh()
    for x, c in ((-.45, '#3f6b57'), (.35, '#35516e')):
        slab(m, x - .3, -.32, x + .3, .32, .06, 1.0, c, 'plain', 'nsew', grade=(.7, 1))
        m.quad('plain', (x - .33, -.38, 1.0), (x + .33, -.38, 1.0), (x + .33, .36, 1.1), (x - .33, .36, 1.1), colour=shade(c, 1.2), role=NOCOL)
    if detail == 0:
        slab(m, .85, -.3, 1.4, .25, 0, .45, '#b98f62', 'plain', grade=(.75, 1))
        m.tube('plain', [(-1.15, 0, 0), (-1.15, 0, .35), (-1.12, 0, .55)], (.32, .27, .05), 6, '#2d3034', caps=False)
        solid(m, -.8, -.35, .7, .35, 0, 1)
    return m


def lane_wires(line):
    """Pole spots along a lane and the wires between them; world coordinates."""
    m, spots = Mesh(), []
    count = max(1, round((line.length - 8) / 26))
    for k in range(count + 1):
        s = 4 + (line.length - 8) * k / count
        p, q = line.interpolate(s - .5), line.interpolate(s + .5)
        dx, dy = q.x - p.x, q.y - p.y
        x, y = p.x - dy * 2.1, p.y + dx * 2.1
        spots.append((x, y, land(x, y), math.degrees(math.atan2(dy, dx)), (-dy, dx)))
    for a, b in zip(spots, spots[1:]):
        for off in (-1.0, 0, 1.0):
            t = np.linspace(0, 1, 5)
            ends = [np.array([q[0] + q[4][0] * off, q[1] + q[4][1] * off, q[2] + 8.25]) for q in (a, b)]
            wire = [ends[0] * (1 - q) + ends[1] * q - (0, 0, 2.6 * q * (1 - q)) for q in t]
            for p, q in zip(wire, wire[1:]):
                m.quad('plain', p, q, q + (0, 0, .035), p + (0, 0, .035), colour='#2b2b2d', role=NOCOL)
    return m, spots


def lane_surface(shape):
    """Patched tar; world coordinates."""
    m = Mesh()
    m.poly('sh_concrete', shape, lambda x, y: land(x, y) + .04, '#8f8b84', NOCOL, cell=5, tint=lambda x, y: .74 + .4 * plan.fbm(x, y, 9, 15, 3))
    return m


def lock_ups(r, w, d):
    """A row of garages."""
    m = Mesh()
    wall = WALLS[r.integers(len(WALLS))]
    foot(m, w, d)
    n = max(1, int(w / 3.4))
    shell(m, -w / 2, 0, w / 2, d, 0, 2.9, [(.03, 2.3, [(c, a, r.choice(['garage', 'roller'])) for c, a, _ in spaced(w, n, 2.7, '')])], colour=wall)
    flat_roof(m, -w / 2, 0, w / 2, d, 2.9, .3, wall)
    return m, wall


def cottage(r, w, d):
    """A one-room house at the back of somebody's garden."""
    m = Mesh()
    wall = WALLS[r.integers(len(WALLS))]
    x, y0, y1 = w / 2 - 1.2, 2.2, d - 1.2
    foot(m, 0.1, .1)
    shell(m, -x, y0, x, y1, -.6, 2.9, [(.95, 2.1, [(x * .55, 1.3, 'sash'), (x * 1.6, 1.0, 'shutter')])], (), [(1, 2.1, [((y1 - y0) / 2, 1.3, 'slider')])],
          [(1, 2.1, [((y1 - y0) / 2, 1.3, 'slider')])], wall, r.choice(['sh_boards', 'sh_plaster']))
    door(m, x * .12, y0, 0, .95, 'door', '#f6f1e4', 2.1)
    pitched_roof(m, -x, y0, x, y1, 2.9, 1.8, .5, ROOFS[r.integers(5)], False, wall)
    slab(m, -x, .6, x * .7, y0, -.3, .06, '#c9bfae', 'sh_concrete', 'nsewt')
    hedge(m, -w / 2 + .1, .2, -w / 2 + .8, d - .3, .9)
    return m, wall


def back_parking(r, w, d):
    m = Mesh()
    slab(m, -w / 2, -.2, w / 2, d, -.5, .06, '#84817b', 'sh_concrete')
    solid(m, -w / 2, -.2, w / 2, d, -.5, .06)
    for k in range(int(w / 2.7) + 1):
        slab(m, -w / 2 + k * 2.7, d - 5.4, -w / 2 + k * 2.7 + .1, d - .5, .07, .08, '#efe9da', 'plain', 't')
    slab(m, -w / 2, d - .25, w / 2, d, 0, 1.5, '#d9c9ae', grade=(.7, 1))
    solid(m, -w / 2, d - .25, w / 2, d, 0, 1.5)
    name = MURALS[r.integers(4)]
    u0, v0, u1, v1 = mural(name)
    m.wall('sh_murals', (-w / 4, d - .28), (w / 4, d - .28), .1, 1.45, (u0, v0 + .1, u1, v0 + .1 + .49 * 1.35 / (w / 2)), role=NOCOL)
    slab(m, w / 2 - 2.6, d - 1.9, w / 2 - .5, d - .5, .06, 1.35, '#56755f', 'plain', grade=(.7, 1))       # skip
    solid(m, w / 2 - 2.6, d - 1.9, w / 2 - .5, d - .5, .06, 1.35)
    return m, '#84817b'


def pool_yard(r, w, d):
    """A private pool behind a board fence with a gate gap."""
    m = Mesh()
    tone = r.choice(['#c3a581', '#d8cfc0', '#9fb3a6'])
    slab(m, -w / 2 + .3, .4, w / 2 - .3, d - .4, -.4, .10, '#e2cfb4', 'sh_concrete')
    solid(m, -w / 2 + .3, .4, w / 2 - .3, d - .4, -.4, .10)
    x, y = w / 2 - 3.0, d - 3.6
    slab(m, -x - .3, 2.7, x + .3, y + .3, .10, .17, '#f7f3ea', 'sh_concrete')
    slab(m, -x, 3.0, x, y, .1, .19, '#4fb9cc', 'sh_concrete', 't')
    for a, b in (((-w / 2 + .1, .2), (-1, .2)), ((.4, .2), (w / 2 - .1, .2)), ((-w / 2 + .1, .2), (-w / 2 + .1, d - .2)),
                 ((w / 2 - .1, .2), (w / 2 - .1, d - .2)), ((-w / 2 + .1, d - .2), (w / 2 - .1, d - .2))):
        fence(m, a, b, 1.9, tone)
    return m, '#5cc0d0'


def vegetable_plot(r, w, d):
    m = Mesh()
    for x in np.arange(-w / 2 + 1.6, w / 2 - 1, 2.6):
        slab(m, x - .7, 1.4, x + .7, d - 1.4, -.3, .4, '#a5825c', 'sh_boards')
        slab(m, x - .6, 1.5, x + .6, d - 1.5, .35, r.uniform(.6, 1.1), r.choice(['#ffffff', '#d8e0a0', '#e8c8a0']), 'sh_leaf')
        solid(m, x - .7, 1.4, x + .7, d - 1.4, -.3, .5)
    for a, b in (((-w / 2, .1), (-.8, .1)), ((.8, .1), (w / 2, .1)), ((-w / 2, .1), (-w / 2, d)), ((w / 2, .1), (w / 2, d))):
        railing(m, [a, b], 0, 'picket', '#f4efe2', cap=False)
    slab(m, w / 2 - 2.4, d - 2.0, w / 2 - .3, d - .2, -.3, 2.2, '#9fb3a6', 'sh_boards', grade=(.75, 1))
    solid(m, w / 2 - 2.4, d - 2.0, w / 2 - .3, d - .2, -.3, 2.2)
    m.quad('sh_boards', (w / 2 - 2.6, d - 2.3, 2.15), (w / 2 - .1, d - 2.3, 2.15), (w / 2 - .1, d, 2.6), (w / 2 - 2.6, d, 2.6), colour='#8a4b3c', role=NOCOL)
    return m, '#8a9a5a'


def hard_court(r, w, d):
    """A tennis court behind a wire fence."""
    m = Mesh()
    ground, field = [('#5f8f7c', '#3f6f8f'), ('#b5694c', '#5f8f6c'), ('#6f8f9a', '#a9603f')][r.integers(3)]
    slab(m, -w / 2, 0, w / 2, d, -.9, .06, ground, 'sh_concrete')
    solid(m, -w / 2, 0, w / 2, d, -.9, .06)
    y0, y1, mid = d / 2 - 11.9, d / 2 + 11.9, d / 2
    slab(m, -5.5, y0, 5.5, y1, .05, .085, field, 'sh_concrete', 't')
    for a, b, c, e in ((-5.5, y0, -5.4, y1), (5.4, y0, 5.5, y1), (-4.15, y0, -4.05, y1), (4.05, y0, 4.15, y1), (-5.5, y0, 5.5, y0 + .1), (-5.5, y1 - .1, 5.5, y1),
                       (-4.1, mid - 6.4, 4.1, mid - 6.3), (-4.1, mid + 6.3, 4.1, mid + 6.4), (-.05, mid - 6.4, .05, mid + 6.4)):
        slab(m, a, b, c, e, .1, .11, '#f4f1e8', 'plain', 't')
    m.wall('sh_cut', (-6, mid), (6, mid), .1, 1.05, strip('net', 12), '#f4f1e8', NOCOL)
    for x in (-6, 6):
        m.tube('plain', [(x, mid, 0), (x, mid, 1.15)], .06, 4, '#33434c')
    e = .15
    railing(m, [(-1, e), (-w / 2 + e, e), (-w / 2 + e, d - e), (w / 2 - e, d - e), (w / 2 - e, e), (1, e)], .06, 'mesh', '#9fb0a8', 2.8)
    slab(m, w / 2 - 1.3, mid - 1.2, w / 2 - .8, mid + 1.2, .06, .5, '#b98a5e', 'sh_boards')
    return m, field


def play_yard(r, w, d):
    """A family's back lawn: a trampoline, a shed, washing, a board fence."""
    m = Mesh()
    slab(m, -w / 2 + .1, .2, w / 2 - .1, d - .1, -.6, .08, '#ccd2ac', 'gr_lawn')
    solid(m, -w / 2 + .1, .2, w / 2 - .1, d - .1, -.6, .08)
    tone = r.choice(['#c3a581', '#a98b6d', '#d8cfc0', '#9fb3a6'])
    for a, b in (((-w / 2, .1), (-.8, .1)), ((.8, .1), (w / 2, .1)), ((-w / 2, .1), (-w / 2, d)), ((w / 2, .1), (w / 2, d)), ((-w / 2, d), (w / 2, d))):
        fence(m, a, b, 1.7, tone)
    x, y = -w / 2 + 2.6, d - 2.7                            # trampoline
    m.tube('plain', [(x, y, .75), (x, y, .85)], 1.75, 12, ('#3b6f9f', '#4f9a7a')[r.integers(2)], caps=False)
    m.poly('plain', Point(x, y).buffer(1.75, 3), .84, '#e8c04f', NOCOL), m.poly('plain', Point(x, y).buffer(1.4, 3), .87, '#24282c', NOCOL)
    for q in range(6):
        a = math.tau * q / 6
        m.tube('plain', [(x + 1.7 * math.cos(a), y + 1.7 * math.sin(a), 0), (x + 1.7 * math.cos(a), y + 1.7 * math.sin(a), 2.3)], .035, 3, '#c9ccca', caps=False)
    solid(m, x - 1.4, y - 1.4, x + 1.4, y + 1.4, 0, .85)
    wall = WALLS[r.integers(len(WALLS))]                    # shed
    slab(m, w / 2 - 3.2, d - 2.7, w / 2 - .4, d - .4, 0, 2.1, wall, 'sh_boards', grade=(.7, 1))
    solid(m, w / 2 - 3.2, d - 2.7, w / 2 - .4, d - .4, 0, 2.1)
    m.wall('sh_panes', (w / 2 - 2.3, d - 2.73), (w / 2 - 1.4, d - 2.73), .1, 1.95, pane('door'), role=NOCOL)
    slab(m, w / 2 - 3.4, d - 3.0, w / 2 - .2, d - .2, 2.1, 2.22, ROOFS[r.integers(5)], 'sh_tiles', 'nsewtb')
    for q in (-w / 2 + 1, w / 2 - 1):                       # washing
        slab(m, q - .04, 2.4, q + .04, 2.48, 0, 1.95, '#d9d4c6', 'plain', 'nsew')
    sheet(m, 'plain', (-w / 2 + 1, 2.44, 1.88), (w / 2 - 1, 2.44, 1.88), (w / 2 - 1, 2.44, 1.91), (-w / 2 + 1, 2.44, 1.91), colour='#e8e8e4')
    for q in range(int((w - 3) / 1.3)):
        band, px = int(r.integers(8)), -w / 2 + 1.5 + q * 1.3
        sheet(m, 'sh_cloth', (px, 2.44, .95), (px + .9, 2.44, .95), (px + .9, 2.44, 1.88), (px, 2.44, 1.88), (band / 8 + .01, .02, (band + 1) / 8 - .01, .35))
    return m, '#8a9a5a'


def garden_court(r, w, d):
    """A shared garden: a round bed, crossing paths, benches under pergolas."""
    m = Mesh()
    slab(m, -w / 2, 0, w / 2, d, -.7, .07, '#ccd2ac', 'gr_lawn')
    solid(m, -w / 2, 0, w / 2, d, -.7, .07)
    for a, b, c, e in ((-.9, 0, .9, d), (-w / 2, d / 2 - .9, w / 2, d / 2 + .9)):
        slab(m, a, b, c, e, .05, .10 + .012 * (a < -1), '#dccbb0', 'sh_concrete', 't')
    m.prism('sh_concrete', Point(0, d / 2).buffer(2.6, 3), -.2, .55, 'sh_leaf', '#d9c3a0', '#9fae6c', NOCOL)
    solid(m, -2, d / 2 - 2, 2, d / 2 + 2, 0, .55)
    slab(m, -.9, d / 2 - .9, .9, d / 2 + .9, .5, 1.3, '#d98ab0', 'sh_leaf')
    for s in (-1, 1):
        a, b = sorted((s * (w / 2 - .7), s * w / 2))
        hedge(m, a, .3, b, d / 2 - 1.4, 1.1)
        hedge(m, a, d / 2 + 1.4, b, d - .3, 1.1)
        x, y = s * w / 4, d * (.25 if s < 0 else .75)       # pergola
        for px in (x - 1.5, x + 1.5):
            for py in (y - 1.1, y + 1.1):
                slab(m, px - .08, py - .08, px + .08, py + .08, 0, 2.5, '#f4efe2', 'plain', 'nsew')
        for q in range(6):
            slab(m, x - 1.8 + q * .7, y - 1.5, x - 1.7 + q * .7, y + 1.5, 2.5, 2.66, '#f4efe2', 'plain', 'nsewtb')
        slab(m, x - 1.2, y + .4, x + 1.2, y + .85, .07, .5, '#b98a5e', 'sh_boards')
    return m, '#8a9a5a'


def fill_yards(town, parcels, r):
    """The middles of the blocks: courts, gardens, pools and garages, largest
    first, on a grid that follows each leftover piece."""
    plans = [(hard_court, 17, 33, 7), (back_parking, 24, 15, 5), (garden_court, 17, 15, 12), (play_yard, 13, 12, 99), (pool_yard, 13, 13, 26),
             (vegetable_plot, 11, 10, 14), (lock_ups, 15, 6.5, 10), (cottage, 10, 11, 14), (play_yard, 9.5, 9.5, 99), (vegetable_plot, 7, 8, 14)]
    made = [0] * len(plans)
    for piece in sorted(parcels.left(.4), key=lambda g: -g.area):
        c = np.array(piece.minimum_rotated_rectangle.exterior.coords)
        long = max(zip(c, c[1:]), key=lambda q: math.dist(*q))
        turn = math.degrees(math.atan2(*(long[1] - long[0])[::-1]))
        shapely.prepare(piece)
        x0, y0, x1, y1 = piece.bounds
        spots = [(x, y) for x in np.arange(x0, x1, 2.5) for y in np.arange(y0, y1, 2.5) if piece.contains(Point(x, y))]
        r.shuffle(spots)
        order = list(range(len(plans)))
        if r.random() < .5:                                 # not the same mixture everywhere
            order[2:7] = r.permutation(order[2:7])
        for k in order:
            make, w, d, most = plans[k]
            here = 0
            for x, y in spots:
                if made[k] >= most or here >= (1 if k < 3 else 2 if k < 7 else 4):
                    break
                t = turn + 90 * int(r.integers(4))
                plot = rect(x, y, t, w, d)
                if not piece.contains(plot) or not parcels.fits(plot):
                    continue
                corner = np.array(plot.exterior.coords)[:4]
                if np.ptp(plan.height(corner[:, 0], corner[:, 1])) > .9:
                    continue
                mesh, wall = make(r, w, d)
                if not seat(mesh, x, y, t, w, d):
                    continue
                parcels.used.append(plot.buffer(.5))
                town.gather('yards', mesh, x, y, t, 'Back yards', plot if make in (lock_ups, cottage) else None, wall, 5)
                if make is pool_yard:
                    town.props('sh_lounger', x, y, t, [(-w / 2 + 1.4, 4 + q * 2.0, 90, .1) for q in range(3)])
                    town.props(f'sh_table{r.integers(3)}', x, y, t, [(-w / 2 + 1.6, 1.8, 20, .1)])
                here, made[k] = here + 1, made[k] + 1


# --- The pier ---------------------------------------------------------------------------
# Its frame: x runs out to sea from the middle of Ocean Drive, y to the south.

DECK = 6.5
P0, P1 = np.array(plan.PIER[0], float), np.array(plan.PIER[1], float)
PIER_TURN = math.degrees(math.atan2(*(P1 - P0)[::-1]))
PIER_START = 10.7               # the pavement's outer edge
HALF_WIDTH = plan.PIER[2] / 2
PIER_SHAPE = unary_union([box(PIER_START, -HALF_WIDTH, 250, HALF_WIDTH), box(92, -27, 205, 27),
                          Point(270, 0).buffer(27, 4)])


def pier_xy(s, v):
    a = math.radians(PIER_TURN)
    return P0[0] + s * math.cos(a) - v * math.sin(a), P0[1] + s * math.sin(a) + v * math.cos(a)


def deck_height(s, v):
    """Level with the pavement at the root, then an easy slope down to DECK."""
    s, v = np.asarray(s, float), np.asarray(v, float)
    ground = plan.height(*pier_xy(np.minimum(s, 22.0), v)) + KERB + .02
    t = np.clip((s - 22) / 25, 0, 1)
    t = t * t * (3 - 2 * t)
    return ground * (1 - t) + DECK * t


def pier_deck():
    m = Mesh()
    m.poly('sh_boards', PIER_SHAPE, deck_height, '#cdb08a', cell=6, turn=90,
           tint=lambda x, y: .84 + .28 * plan.fbm(x, y, 22, 4, 3) - .10 * np.exp(-(np.abs(y) - 2.2)**2 / .8))
    m.poly('plain', PIER_SHAPE, lambda x, y: deck_height(x, y) - .7, '#4a3f33', NOCOL, cell=24)
    ring = [p for p in PIER_SHAPE.exterior.segmentize(12).coords]
    ring = ring if PIER_SHAPE.exterior.is_ccw else ring[::-1]
    rail, runs = [], []
    for a, b in zip(ring, ring[1:]):
        za, zb = float(deck_height(*a)), float(deck_height(*b))
        m.quad('sh_boards', (*a, za - .75), (*b, zb - .75), (*b, zb + .06), (*a, za + .06), colour='#9c7f5e', role=NOCOL)
        if max(a[0], b[0]) < PIER_START + .5:               # open to the street
            runs.append(rail)
            rail = []
            continue
        rail = rail or [a]
        rail.append(b)
    for line in [runs[-1] + rail if runs and rail else rail] + runs[:-1]:
        if len(line) > 1:
            inner = [(x, y) for x, y in line]
            railing(m, inner, [float(deck_height(*p)) for p in inner], 'rail', '#f4f1e8')
    # piles, with braces under each row
    for s in np.arange(27, 295, 6.2):
        reach = shapely.intersection(PIER_SHAPE, LineString([(s, -40), (s, 40)])).bounds
        if not reach:
            continue
        lo, hi = reach[1] + .7, reach[3] - .7
        row = np.linspace(lo, hi, max(2, round((hi - lo) / 6.0) + 1))
        for v in row:
            foot_z = plan.height(*pier_xy(s, v)) - 1
            m.tube('sh_boards', [(s, v, foot_z), (s, v, 1.1), (s, v, DECK - .6)], .24, 4, '#8d7256', caps=False)
            m.wall('plain', (s - .2, v), (s + .2, v), foot_z, DECK - .6, role=COL)
            m.wall('plain', (s, v - .2), (s, v + .2), foot_z, DECK - .6, role=COL)
        if s > 50:
            m.quad('sh_cut', (s, lo, 3.2), (s, hi, 3.2), (s, hi, DECK - .7), (s, lo, DECK - .7), strip('truss', (hi - lo) * .4), '#8a7157', NOCOL)
        slab(m, s - .16, lo - .6, s + .16, hi + .6, DECK - 1.05, DECK - .7, '#7d6549', 'sh_boards', 'ewb')

    def wet(p):
        return np.where(p[:, 2] < 1.2, .45, 1.0)
    return m.shade(wet)


def pier_arch():
    """The gate: two towers with little domes, a sign between them on an arch."""
    m = Mesh()
    cream, teal, coral = '#f6ecd6', '#2f7f8c', '#dd6b52'
    for s in (-1, 1):
        v = s * 7.0
        slab(m, -1.2, v - 1.2, 1.2, v + 1.2, -.6, 1.2, teal, grade=(.6, 1))
        slab(m, -1.0, v - 1.0, 1.0, v + 1.0, 1.2, 8.2, cream, grade=(.85, 1))
        solid(m, -1.2, v - 1.2, 1.2, v + 1.2, -.6, 8.2)
        for z, k, c in ((3.6, 1.1, coral), (7.6, 1.18, teal), (8.2, 1.3, cream), (9.9, 1.15, coral)):
            slab(m, -k, v - k, k, v + k, z, z + .22, c, faces='nsewtb')
        for x in (-1.02, 1.02):                             # tall panes on the towers
            m.wall('sh_panes', (x, v + .5 * -np.sign(x)), (x, v + .5 * np.sign(x)), 4.4, 7.0, pane('deco'), role=NOCOL)
            m.wall('sh_murals', (x, v + .85 * -np.sign(x)), (x, v + .85 * np.sign(x)), 1.5, 3.3, mural('sunset'), role=NOCOL)
        slab(m, -.7, v - .7, .7, v + .7, 8.4, 9.9, cream)
        t = np.linspace(0, math.pi / 2, 5)
        m.tube('sh_tiles', [(0, v, 10.1 + 1.5 * math.sin(q)) for q in t], [1.15 * math.cos(q) + .02 for q in t], 10, teal, caps=False)
        m.tube('plain', [(0, v, 11.5), (0, v, 14.6)], .05, 4, '#f3efe4')
        m.quad('plain', (0, v, 13.5), (-1.5, v + .3, 13.4), (-1.5, v + .3, 14.3), (0, v, 14.5), colour=coral, role=NOCOL)
    for x, d in ((-.36, 1), (.36, -1)):                     # sign, readable coming and going
        m.wall('sh_signs', (x, 5.9 * d), (x, -5.9 * d), 6.0, 8.2, wide('pier'), role=NOCOL)
    slab(m, -.34, -6.0, .34, 6.0, 5.85, 8.35, '#143846', 'plain')
    a = np.linspace(.12, math.pi - .12, 17)
    rim = [(0, -5.9 * math.cos(q), 8.3 + 2.4 * math.sin(q)) for q in a]
    m.tube('plain', rim, .13, 5, coral)
    for x, y, z in rim[1:-1]:
        slab(m, -.16, y - .16, .16, y + .16, z + .1, z + .42, '#ffe08c', 'plain')
    for k in range(1, 8):
        y = -5.9 + 11.8 * k / 8
        m.tube('plain', [(0, y, 8.3), (0, y, 8.3 + 2.4 * math.sqrt(max(0, 1 - (y / 5.9)**2)))], .05, 4, cream, caps=False)
    return m


def big_wheel():
    """34 m high, 20 gondolas. Local: the wheel stands in the x-z plane."""
    m = Mesh()
    radius, hub, n = 14.6, 18.2, 20
    white = '#f5f3ec'
    ring = [(math.cos(math.tau * k / 40), math.sin(math.tau * k / 40)) for k in range(41)]
    for y in (-1.25, 1.25):
        for rad, thick, c in ((radius, .20, white), (radius - 1.7, .13, '#e2674f'), (5.2, .12, '#2f8f98')):
            m.tube('plain', [(rad * u, y, hub + rad * v) for u, v in ring], thick, 4, c, caps=False)
        for k in range(n):
            u, v = ring[k * 2]
            m.tube('plain', [(.9 * u, y * .75, hub + .9 * v), (radius * u, y, hub + radius * v)], .085, 3, white, caps=False)
            u2, v2 = ring[k * 2 + 1]                        # lattice between the two rims
            rim = radius - 1.7
            m.tube('plain', [(radius * u, y, hub + radius * v), (rim * u2, y, hub + rim * v2)], .06, 3, white, caps=False)
            u3, v3 = ring[k * 2 + 2]
            m.tube('plain', [(rim * u2, y, hub + rim * v2), (radius * u3, y, hub + radius * v3)], .06, 3, white, caps=False)
        for k in range(12):                                 # painted sunburst on the hub
            u, v = math.cos(math.tau * k / 12), math.sin(math.tau * k / 12)
            u2, v2 = math.cos(math.tau * (k + 1) / 12), math.sin(math.tau * (k + 1) / 12)
            yy = y * 1.12
            m.tris('plain', [(0, yy, hub), (2.1 * u, yy, hub + 2.1 * v), (2.1 * u2, yy, hub + 2.1 * v2)], np.zeros((3, 2)),
                   '#f3b84b' if k % 2 else '#e2674f', NOCOL)
        side = np.sign(y)
        for x in (-7.2, 7.2):                               # legs
            m.tube('plain', [(x, side * 4.6, 0), (0, side * 1.9, hub)], (.42, .28), 6, '#2f7f8c')
            slab(m, x - .8, side * 4.6 - .8, x + .8, side * 4.6 + .8, 0, .7, '#d8cfbf', 'sh_concrete')
            solid(m, x - .8, side * 4.6 - .8, x + .8, side * 4.6 + .8, 0, 3)
        m.tube('plain', [(-4.1, side * 3.45, 7.8), (4.1, side * 3.45, 7.8)], .2, 5, '#2f7f8c')
    m.tube('plain', [(0, -2.4, hub), (0, 2.4, hub)], .7, 10, '#e8e3d6')
    colours = ['#e2674f', '#f3b84b', '#3b9aa3', '#f5f0e0', '#8f6fae']
    for k in range(n):
        u, v = ring[k * 2]
        x, z = radius * u, hub + radius * v
        m.tube('plain', [(x, -1.3, z), (x, 1.3, z)], .07, 3, '#c9c5ba')
        c = colours[k % 5]
        slab(m, x - .85, -.8, x + .85, .8, z - 2.5, z - 1.55, c, 'plain', 'nsewb', grade=(.75, 1))
        slab(m, x - .75, -.7, x + .75, .7, z - 1.55, z - .85, '#3f5e70', 'plain', 'nsew')
        for e in (-1, 1):                                   # little roofs
            m.quad('plain', (x - .95 * e, -.9, z - .85), (x - .95 * e, .9, z - .85), (x, .9, z - .3), (x, -.9, z - .3), colour=c, role=NOCOL)
            m.tris('plain', [(x - .95, e * .9, z - .85), (x + .95, e * .9, z - .85), (x, e * .9, z - .3)], np.zeros((3, 2)), c, NOCOL)
    # boarding platform with a ramp
    slab(m, -4.2, -3.2, 4.2, 3.2, 0, .55, '#c9a67c', 'sh_boards')
    solid(m, -4.2, -3.2, 4.2, 3.2, 0, .55)
    m.quad('sh_boards', (-1.6, 5.4, .02), (1.6, 5.4, .02), (1.6, 3.2, .55), (-1.6, 3.2, .55), colour='#b5936b')
    railing(m, [(-4.1, 3.1), (-1.6, 3.1)], .55), railing(m, [(1.6, 3.1), (4.1, 3.1)], .55)
    return m


def coaster():
    """A small white wooden coaster in an 80 x 16 m strip."""
    m = Mesh()
    pts = np.array([(-34, -6.2, 1.6), (-24, -6.6, 3.2), (-6, -6.6, 11.8), (3, -6.6, 13.2), (11, -6.6, 11.4), (21, -6.4, 3.2),
                    (30, -5.2, 6.6), (37, 0, 8.4), (30, 5.6, 7.2), (20, 6.6, 2.8), (9, 6.6, 8.8), (0, 6.4, 3.0), (-9, 6.4, 7.4),
                    (-19, 6.4, 2.6), (-30, 5.8, 5.0), (-37.5, 0, 3.6), (-34, -6.2, 1.6)], float)
    path = plan.curve(np.vstack([pts[-2], pts, pts[1]]), 2.4)
    begin = int(np.argmin(np.linalg.norm(path - pts[0], axis=1)[:len(path) // 2]))
    end = len(path) // 2 + int(np.argmin(np.linalg.norm(path - pts[-1], axis=1)[len(path) // 2:]))
    path = path[begin:end + 1]
    d = np.gradient(path[:, :2], axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    side = np.column_stack([-d[:, 1], d[:, 0]])
    white, red = '#f4efe3', '#d9553f'

    def edge(i, k, up=0.0):
        return (*(path[i, :2] + side[i] * k), path[i, 2] + up)
    for i in range(len(path) - 1):
        j = i + 1
        m.quad('sh_boards', edge(i, -.75), edge(i, .75), edge(j, .75), edge(j, -.75), (0, 0, .62, 1), '#d9c7a6', NOCOL)
        for k in (-.5, .5):
            m.quad('plain', edge(i, k, .02), edge(j, k, .02), edge(j, k, .2), edge(i, k, .2), colour=red, role=NOCOL)
        for k in (-.9, .9):                                 # side rail and beam
            m.quad('plain', edge(i, k, .55), edge(j, k, .55), edge(j, k, .72), edge(i, k, .72), colour=white, role=NOCOL)
            m.quad('plain', edge(i, k, -.42), edge(j, k, -.42), edge(j, k, .02), edge(i, k, .02), colour=shade(white, .85), role=NOCOL)
        if i % 2:
            continue
        x0, x1 = edge(i, -.9), edge(i, .9)
        h = path[i, 2]
        spread = .05 * h
        feet = [(*(path[i, :2] + side[i] * k * (.9 + spread)), 0) for k in (-1, 1)]
        for top, low in zip((x0, x1), feet):
            m.tube('plain', [low, (top[0], top[1], h + .7)], .10, 4, white, caps=False)
        level = 2.4
        while level < h - .4:                               # cross beams with diagonals between the posts
            a, b = (np.array(f) + (np.array(t) - np.array(f)) * (level / h) for f, t in zip(feet, (x0, x1)))
            m.quad('plain', a, b, b + (0, 0, .18), a + (0, 0, .18), colour=white, role=NOCOL)
            c = np.array(feet[0]) + (np.array(x0) - np.array(feet[0])) * ((level - 2.4) / h)
            m.quad('plain', c, b, b + (0, 0, .16), c + (0, 0, .16), colour=shade(white, .8), role=NOCOL)
            if i + 2 < len(path):                           # long beams to the next frame
                e = np.array(edge(i + 2, .9 + .05 * (path[i + 2, 2] - level)))[:2]
                if path[i + 2, 2] > level:
                    m.quad('plain', b, (*e, level), (*e, level + .16), b + (0, 0, .16), colour=shade(white, .9), role=NOCOL)
            level += 2.4
    # a train on the lift hill, a station, a fence round it all
    for k, c in enumerate(('#e8b545', '#2f8f98', '#2f8f98', '#2f8f98')):
        i = 11 - k
        a, b = np.array(edge(i, 0, .25)), np.array(edge(i + 1, 0, .25))
        s = (*side[i], 0) * np.array([.62, .62, 0])
        for q in (-1, 1):
            m.quad('plain', a + s * q, b + s * q, b + s * q + (0, 0, .8), a + s * q + (0, 0, .8), colour=c, role=NOCOL)
        m.quad('plain', a - s, a + s, a + s + (0, 0, .8), a - s + (0, 0, .8), colour=shade(c, .8), role=NOCOL)
        m.quad('plain', b - s, b + s, b + s + (0, 0, 1.0), b - s + (0, 0, 1.0), colour=shade(c, .8), role=NOCOL)
        m.quad('plain', a - s + (0, 0, .4), a + s + (0, 0, .4), b + s + (0, 0, .4), b - s + (0, 0, .4), colour='#2c2a30', role=NOCOL)
    slab(m, -36, -9.0, -22, -7.6, 0, 1.0, '#c9a67c', 'sh_boards')
    solid(m, -36, -9.0, -22, -7.6, 0, 1.0)
    for x in (-35.5, -29, -22.5):
        slab(m, x - .1, -8.9, x + .1, -8.7, 1, 4.6, white, 'plain', 'nsew')
        slab(m, x - .1, -4.9, x + .1, -4.7, 0, 4.6, white, 'plain', 'nsew')
    m.quad('sh_tiles', (-37, -9.5, 4.5), (-21.5, -9.5, 4.5), (-21.5, -6.8, 5.8), (-37, -6.8, 5.8), colour='#d9604c', role=NOCOL)
    m.quad('sh_tiles', (-21.5, -4.2, 4.5), (-37, -4.2, 4.5), (-37, -6.8, 5.8), (-21.5, -6.8, 5.8), colour='#d9604c', role=NOCOL)
    steps(m, -33.4, -31.2, -10.6, 0, -9.0, 1.0, '#c9a67c', 'sh_boards')
    railing(m, [(-20.2, -8.9), (39, -8.9), (39, 8.6), (-39, 8.6), (-39, -8.9), (-36.1, -8.9)], 0, 'picket', '#3b9aa3', cap=False)
    return m


def arcade_hall(r):
    """Front to -y, 42 x 15 m with a curved roof."""
    m = Mesh()
    w, d, h = 42.0, 15.0, 5.2
    wall, trim = '#f1cf9d', '#5b2f58'
    rows = [(.3, 3.1, [(6 + k * 7.5, 5.2, ('bar', 'cafe')[k % 2]) for k in (0, 1, 3, 4)])]
    shell(m, -w / 2, 0, w / 2, d, 0, h, rows, [(1.6, 3, spaced(w, 9, 1.8, 'deco', 1))], [(1.4, 3, spaced(d, 3, 1.8, 'deco', 1))],
          [(1.4, 3, spaced(d, 3, 1.8, 'deco', 1))], wall)
    door(m, 0, 0, 0, 4.4, 'glassdoor', trim, 3.2)
    a = np.linspace(0, math.pi, 13)
    arch = [(d / 2 - math.cos(q) * (d / 2 + .5), h + math.sin(q) * 4.0) for q in a]
    for k, ((y0, z0), (y1, z1)) in enumerate(zip(arch, arch[1:])):
        m.quad('sh_tiles', (-w / 2 - .4, y0, z0), (w / 2 + .4, y0, z0), (w / 2 + .4, y1, z1), (-w / 2 - .4, y1, z1),
               colour=shade('#4f9ea0', .82 + .18 * math.sin(a[k])), role=NOCOL)
        for x in (-w / 2, w / 2):
            m.tris('sh_plaster', [(x, y0, z0), (x, y1, z1), (x, d / 2, h)], [(y0 / 5, -z0 / 5), (y1 / 5, -z1 / 5), (d / 10, -h / 5)], '#f6e4c4', NOCOL)
    solid(m, -w / 2, 1, w / 2, d - 1, h, h + 3)
    for x in (-w / 2 + 1.5, w / 2 - 1.5, -5.2, 5.2):         # towers in the front
        slab(m, x - 1.1, -.5, x + 1.1, 1.7, 0, h + 3.2, '#f6e4c4', grade=(.8, 1))
        solid(m, x - 1.1, -.5, x + 1.1, 1.7, 0, h)
        for z in (h - .4, h + 2.9):
            slab(m, x - 1.25, -.65, x + 1.25, 1.85, z, z + .25, trim, faces='nsewtb')
        for q in (0, 1):
            m.quad('sh_tiles', (x - 1.3, -.7 + q * 2.6, h + 3.4), (x + 1.3, -.7 + q * 2.6, h + 3.4), (x, .6, h + 5.4), (x, .6, h + 5.4), colour='#d9604c', role=NOCOL)
            m.quad('sh_tiles', (x - 1.3 + q * 2.6, -.7, h + 3.4), (x - 1.3 + q * 2.6, 1.9, h + 3.4), (x, .6, h + 5.4), (x, .6, h + 5.4), colour='#b84c3c', role=NOCOL)
    slab(m, -4.1, -.25, 4.1, .4, h - 1.4, h + 3.0, '#3f1f3d')
    sign(m, 'arcade', 0, -.3, h - .1, 7.8)
    for k in range(20):                                     # bulbs round the sign and along the front
        slab(m, -4 + k * .42 - .07, -.42, -4 + k * .42 + .07, -.28, h + 2.6 + .35 * math.sin(k * math.pi / 19), h + 2.76 + .35 * math.sin(k * math.pi / 19), '#ffd86b', 'plain', 'nsewt')
    for x0, x1, band in ((-18.2, -6.6, 4), (6.6, 18.2, 1)):
        awning(m, x0, x1, 0, 4.2, 2.2, band, .7)
    roof_clutter(m, r, -w / 2, 5, w / 2, 9, h + 3.8, 2)
    return m


def carousel():
    m = Mesh()
    n, rad = 16, 5.4
    ring = [(math.cos(math.tau * k / n), math.sin(math.tau * k / n)) for k in range(n + 1)]
    disc = Polygon([(rad * u, rad * v) for u, v in ring[:-1]])
    m.prism('sh_boards', disc, 0, .4, 'sh_boards', '#d9604c', '#d8b98f')
    for k in range(n):
        (u, v), (u2, v2) = ring[k], ring[k + 1]
        band = (1, 4)[k % 2]
        b0, b1 = band / 8 + .01, (band + 1) / 8 - .01
        q = .3 if k % 2 else .05
        m.tris('sh_cloth', [(6 * u, 6 * v, 4.2), (6 * u2, 6 * v2, 4.2), (0, 0, 7.0)], [(b0, q), (b1, q), (b0, q)], role=NOCOL)
        m.quad('sh_signs', (6 * u, 6 * v, 3.6), (6 * u2, 6 * v2, 3.6), (6 * u2, 6 * v2, 4.3), (6 * u, 6 * v, 4.3), (.76, .952, .79, .957),
               '#f3c463' if k % 2 else '#f7efdc', NOCOL)
        m.quad('sh_murals', (1.5 * u, 1.5 * v, .4), (1.5 * u2, 1.5 * v2, .4), (1.5 * u2, 1.5 * v2, 4.3), (1.5 * u, 1.5 * v, 4.3),
               (.02 + k % 4 * .12, .02, .02 + (k % 4 + 1) * .12, .48), role=NOCOL)
    m.tube('plain', [(0, 0, 7), (0, 0, 8.4)], (.12, .03), 5, '#f3c463')
    for k in range(14):
        a = math.tau * k / 14
        rr = 4.6 if k % 2 else 3.2
        horse = Mesh()
        c = ('#f5efe2', '#c98f5c', '#6b5444', '#e8dcc4')[k % 4]
        slab(horse, -.55, -.17, .55, .17, .55, 1.0, c, 'plain', 'nsewtb')
        horse.quad('plain', (.35, 0, .85), (.7, 0, .9), (.95, 0, 1.55), (.6, 0, 1.6), colour=c, role=NOCOL)
        slab(horse, .6, -.1, 1.12, .1, 1.35, 1.6, c, 'plain')
        slab(horse, -.2, -.19, .2, .19, .95, 1.07, '#d9604c' if k % 2 else '#2f8f98', 'plain')
        for x, lean in ((-.45, -.3), (-.4, .1), (.4, .35), (.45, -.05)):
            horse.quad('plain', (x - .06, .08, .6), (x + .06, .08, .6), (x + lean + .05, .08, .05), (x + lean - .05, .08, .05), colour=c, role=NOCOL)
        horse.tube('plain', [(0, 0, 0), (0, 0, 3.7)], .035, 4, '#e9c25a', caps=False)
        m.add(horse, (rr * math.cos(a), rr * math.sin(a), .45 + .3 * (k % 3) / 2), math.degrees(a) + 90)
    solid(m, -1.4, -1.4, 1.4, 1.4, 0, 4)
    return m


def stall(r, name, k):
    """A food kiosk, 4.4 x 3 m, open to -y."""
    m = Mesh()
    c = ['#e98e78', '#7fc0b8', '#f0cb78', '#9fb9dc', '#eeb1b8', '#b6d29a'][k % 6]
    w, d, h = 4.4, 3.0, 2.9
    shell(m, -w / 2, 0, w / 2, d, 0, h, [(1.05, 2.35, [(w / 2, 3.5, ('bar', 'cafe')[k % 2])])], [(.05, 2.1, [(w * .3, .9, 'door')])],
          colour=c, mat='sh_boards')
    slab(m, -w / 2 + .3, -.45, w / 2 - .3, .05, .98, 1.06, '#f3ead6', faces='nsewtb')
    awning(m, -w / 2 - .1, w / 2 + .1, 0, 2.95, 1.5, k % 6, .5)
    slab(m, -w / 2 - .15, -.15, w / 2 + .15, d + .15, h, h + .16, '#f5efe0', faces='nsewtb')
    if name:
        slab(m, -2.0, .2, 2.0, .34, h + .1, h + 1.0, '#f5efe0')
        sign(m, name, 0, .2, h + .2, 3.8)
    if k % 3 == 0:                                          # a giant ice cream on the roof
        m.tube('sh_boards', [(1.3, 1.8, h + .2), (1.3, 1.8, h + 1.4)], (.08, .42), 7, '#d9a05e')
        t = np.linspace(-.3, math.pi / 2, 5)
        m.tube('plain', [(1.3, 1.8, h + 1.5 + .55 * math.sin(q)) for q in t], [.55 * math.cos(q) + .01 for q in t], 8, '#f7c4cf', caps=False)
    elif k % 3 == 1:
        slab(m, .4, 1.2, 1.5, 2.3, h + .16, h + .9, '#c9cbc6', 'sh_concrete')
    return m


def pavilion():
    """The round fishing house at the end, with a lantern on top."""
    m = Mesh()
    n = 8

    def ring(rad, z, turn=.5):
        return [(rad * math.cos(math.tau * (k + turn) / n), rad * math.sin(math.tau * (k + turn) / n), z) for k in range(n + 1)]

    def cone(r0, z0, r1, z1, mat, c):
        a, b = ring(r0, z0), ring(r1, z1)
        for k in range(n):
            m.quad(mat, a[k], a[k + 1], b[k + 1], b[k], colour=shade(c, .84 + .16 * (k % 3) / 2), role=NOCOL)
    wall = ring(5.0, 0)
    for k in range(n):
        a, b = wall[k][:2], wall[k + 1][:2]
        cells = [(math.dist(a, b) / 2, 2.4, ('bar', 'cafe')[k % 2])] if k % 2 else [(math.dist(a, b) / 2, 1.7, 'sash')]
        facade(m, a, b, 0, 3.6, [(1.0, 2.6, cells)], '#f3ecd9', 'sh_boards')
    door(m, 0, -4.62, 0, 1.4, 'glassdoor', '#2f7f8c', 2.4)
    solid(m, -4.4, -4.4, 4.4, 4.4, 0, 4)
    cone(7.6, 3.2, 3.0, 5.6, 'sh_tiles', '#4f9ea0')
    for x, y, _ in ring(7.2, 0)[:-1]:
        slab(m, x - .1, y - .1, x + .1, y + .1, 0, 3.3, '#f7f1e3', 'plain', 'nsew')
        solid(m, x - .1, y - .1, x + .1, y + .1, 0, 3.3)
    cone(2.6, 5.5, 2.6, 7.4, 'sh_plaster', '#f3ecd9')
    cone(2.62, 6.0, 2.62, 7.0, 'plain', '#4d7488')
    cone(3.3, 7.3, .1, 9.6, 'sh_tiles', '#d9604c')
    m.tube('plain', [(0, 0, 9.4), (0, 0, 12.6)], (.09, .03), 5, '#f3efe4')
    blade_sign(m, 'bait', 3.4, -5.6, 1.4, 2.2, 0)
    return m


def sky_swing():
    """Halcyon's landmark at the pier head: a 46 m lattice tower with a crown
    of swings flying out over the sea."""
    m = Mesh()
    white, red, gold, blue = '#f5f3ec', '#e2674f', '#f3b84b', '#2f7f8c'
    tall, levels = 40.0, 10
    corner = [(-1, -1), (1, -1), (1, 1), (-1, 1)]

    def half(z):
        return 1.9 - 1.0 * z / tall
    for k in range(levels):
        z0, z1 = 2.6 + (tall - 2.6) * k / levels, 2.6 + (tall - 2.6) * (k + 1) / levels
        w0, w1, c = half(z0), half(z1), (white, red)[k % 2]
        for i in range(4):
            (px, py), (qx, qy) = corner[i], corner[(i + 1) % 4]
            m.tube('plain', [(px * w0, py * w0, z0), (px * w1, py * w1, z1)], .17, 4, c, caps=False)
            m.tube('plain', [(px * w0, py * w0, z0), (qx * w1, qy * w1, z1)] if k % 2 else [(qx * w0, qy * w0, z0), (px * w1, py * w1, z1)], .08, 3, c, caps=False)
            m.tube('plain', [(px * w1, py * w1, z1), (qx * w1, qy * w1, z1)], .08, 3, gold, caps=False)
    slab(m, -.75, -.75, .75, .75, 2, tall, '#5a6a72', 'plain', 'nsew')              # the lift shaft: it still reads from far off
    solid(m, -2.0, -2.0, 2.0, 2.0, 0, tall)

    def ring(radius, z, n=16):
        return [(radius * math.cos(math.tau * k / n), radius * math.sin(math.tau * k / n), z) for k in range(n + 1)]

    def band(r0, z0, r1, z1, mat, colours, n=16):
        a, b = ring(r0, z0, n), ring(r1, z1, n)
        for k in range(n):
            m.quad(mat, a[k], a[k + 1], b[k + 1], b[k], colour=shade(colours[k % len(colours)], .85 + .15 * math.cos(math.tau * k / n + 1)), role=NOCOL)
    # base: a round drum with a striped roof and a platform you climb to
    band(7.0, 0, 7.0, .55, 'sh_boards', ['#c9a67c'])
    m.poly('sh_boards', Point(0, 0).buffer(7.0, 4), .55, '#d9bd92', NOCOL)
    m.poly('plain', Point(0, 0).buffer(7.0, 4), .55, role=COL)
    for turn in (0, 90, 180, 270):
        step = Mesh().quad('sh_boards', (-1.6, -9.0, .03), (1.6, -9.0, .03), (1.6, -6.7, .56), (-1.6, -6.7, .56), colour='#b5936b')
        m.add(step, turn=turn)
    band(3.0, .55, 3.0, 3.6, 'plain', [blue, white])
    band(4.6, 3.2, 2.2, 5.2, 'plain', [red, white])
    band(3.05, 2.9, 4.6, 3.2, 'plain', [gold])
    # the crown: a carousel top half way up with 20 pairs of seats
    z, n = 28.0, 20
    band(2.2, z - .9, 5.4, z, 'plain', [gold, white], n)
    band(5.4, z, 5.4, z + 1.1, 'plain', [red, gold], n)
    band(5.4, z + 1.1, 1.2, z + 3.4, 'plain', [white, blue], n)
    for k in range(n):
        a = math.tau * k / n
        u, v = math.cos(a), math.sin(a)
        for q, (reach, drop) in enumerate(((10.6, 6.2), (9.0, 7.6))[:1 + k % 2]):
            seat = np.array((reach * u, reach * v, z - drop))
            for e in (-.3, .3):
                m.tube('plain', [(5.1 * u, 5.1 * v, z + .1), (seat[0] - v * e, seat[1] + u * e, seat[2] + .8)], .03, 3, '#8f9494', caps=False)
            c = (red, gold, '#3b9aa3', '#8f6fae')[k % 4]
            slab(m, seat[0] - .38, seat[1] - .38, seat[0] + .38, seat[1] + .38, seat[2], seat[2] + .12, c, 'plain', 'nsewtb')
            sheet(m, 'plain', (seat[0] + .35 * u - v * .38, seat[1] + .35 * v + u * .38, seat[2]), (seat[0] + .35 * u + v * .38, seat[1] + .35 * v - u * .38, seat[2]),
                 (seat[0] + .45 * u + v * .38, seat[1] + .45 * v - u * .38, seat[2] + .8), (seat[0] + .45 * u - v * .38, seat[1] + .45 * v + u * .38, seat[2] + .8), colour=c)
    # the top: a gold star on a mast
    band(1.7, tall, .1, tall + 2.8, 'plain', [red, gold], 8)
    m.tube('plain', [(0, 0, tall + 2.5), (0, 0, tall + 4.0)], .07, 4, white, caps=False)
    points = [((1.5 if k % 2 == 0 else .62) * math.sin(math.tau * k / 10), (1.5 if k % 2 == 0 else .62) * math.cos(math.tau * k / 10)) for k in range(10)]
    for side in (-1, 1):
        for k in range(10):
            p, q = points[k], points[(k + 1) % 10]
            tri = [(0, side * .25, tall + 5.3), (p[0], 0, tall + 5.3 + p[1]), (q[0], 0, tall + 5.3 + q[1])][::-side]
            m.tris('plain', tri, np.zeros((3, 2)), gold if k % 2 else '#ffe08a', NOCOL)
    return m


def build_pier(town):
    r = np.random.default_rng(900)
    light = town.world.light

    def put(kind, mesh, s, v, turn=0.0, lamp=None, outline=None, colour='#e3c08a', z=DECK):
        x, y = pier_xy(s, v)
        town.put(kind, mesh, x, y, PIER_TURN + turn, 'Halcyon Pier', outline, colour, z, lamp)
    whole = shapely.affinity.translate(shapely.affinity.rotate(PIER_SHAPE, PIER_TURN, origin=(0, 0)), *P0)
    x, y = pier_xy(0, 0)
    town.put('pier_deck', pier_deck(), x, y, PIER_TURN, 'Halcyon Pier', whole, '#b99467', 0)
    put('pier_gate', pier_arch(), 29, 0, lamp=light('#ffb37a', 3, 12, (0, 0, 5.4)), z=float(deck_height(29, 0)))
    put('big_wheel', big_wheel(), 171, -17, -32, light('#ff8fb0', 5, 12, (0, 5, 5)))
    put('coaster', coaster(), 137, 17.4, 0, light('#ffd9a0', 3, 12, (-20, -10, 5)))
    put('arcade', arcade_hall(r), 121, -10.6, 180, light('#d48cff', 4, 12, (0, -3, 4)), rect(*pier_xy(121, -10.6), PIER_TURN + 180, 42, 15), '#d99a5b')
    put('carousel', carousel(), 193, 16.5, 0, light('#ffcf7a', 3, 12, (0, 0, 3.4)))
    put('pavilion', pavilion(), 284, 0, -90, light('#ffd9a0', 3, 12, (0, -6, 3)), Point(*pier_xy(284, 0)).buffer(5), '#5aa0a0')
    put('sky_swing', sky_swing(), 262, 0, 0, light('#ff9f7a', 6, 12, (0, -5, 5)), Point(*pier_xy(262, 0)).buffer(6), '#e2674f')
    names = ['ice', 'burger', 'tacos', None, 'cafe', 'ice', None, 'beachbar', 'burger', 'bikes']
    for k, name in enumerate(names):
        s = 54 + (k // 2) * 8.4
        if k < 8:
            put('stall', stall(r, name, k), s + (3.6 if k % 2 else 0), 5.2 if k % 2 == 0 else -5.2, 0 if k % 2 == 0 else 180,
                light(('#ffcf8a', '#ffb0a0')[k % 2], 1.5, 8, (0, -1, 2.6)) if k in (0, 3, 6) else None)
        else:
            put('stall', stall(r, name, k), 212 + (k - 8) * 9, 6.0 - (k - 8) * 12, 0 if k == 8 else 180, light('#ffcf8a', 1.5, 8, (0, -1, 2.6)))
    world = town.world

    def prop(name, s, v, turn=0.0):
        world.prop(name, *pier_xy(s, v), float(deck_height(s, v)), PIER_TURN + turn)
    for k, s in enumerate(np.arange(38, 250, 11.5)):
        for side in (-1, 1):
            v = side * (26.4 if 92 < s < 205 else HALF_WIDTH - .5)
            if s < 236:
                prop('sh_lamp', s, v, 90)
                if k % 2 and not 50 < s < 90:
                    prop('sh_bench', s + 4, v - side * .3, 0 if side > 0 else 180)
    for k, s in enumerate(np.arange(98, 204, 15)):          # and an avenue of them across the wide part
        for v in (-7.4, 7.4):
            prop('sh_lamp', s, v, 90)
        prop('sh_flowers', s + 7, -7.6, k * 50)
    for k, (s, v) in enumerate([(97, 3.8), (150, -9), (155, -6.2), (186, 8.5), (188, -6), (200, 6), (256, 19), (274, 18), (276, -17), (254, -20)]):
        prop(f'sh_table{k % 3}', s, v, k * 31)
    for k in range(10):                                     # benches that look out over the rail
        a = math.radians(-100 + 200 * k / 9)
        prop('sh_bench', 270 + 24.0 * math.cos(a), 24.0 * math.sin(a), math.degrees(a) + 90)
    x, y = pier_xy(44, 0)
    world.markers['pier.gate'] = (x, y, float(deck_height(44, 0)), 90.0)
    x, y = pier_xy(272, 22)
    world.markers['pier.fishing'] = (x, y, DECK, 263.0)


# --- The beach ----------------------------------------------------------------------------

def road(name):
    return next(q for q in plan.ROADS if q['name'] == name)


COAST = LineString(plan.curve(road('Ocean Drive')['points'], 4.0)[:, :2])
PIER_AT = COAST.project(Point(plan.PIER[0]))            # where the pier leaves Ocean Drive
WALK = 33.0                                             # the boardwalk's distance from the road's middle


def coast(s, out):
    """A spot `out` metres seaward of Ocean Drive's middle, s metres along it,
    and the turn that faces the sea."""
    a, b = COAST.interpolate(max(0, s - 2)), COAST.interpolate(s + 2)
    n = math.dist(a.coords[0], b.coords[0])
    dx, dy = (b.x - a.x) / n, (b.y - a.y) / n
    p = COAST.interpolate(s)
    return p.x - dy * out, p.y + dx * out, math.degrees(math.atan2(dx, -dy)) + 90


def boardwalk(s0, s1):
    """Planks along the sand with low edges; world coordinates, z absolute."""
    m = Mesh()
    s = np.linspace(s0, s1, int((s1 - s0) / 6) + 1)
    half, rows = 2.1, []
    for q in s:
        a, b = coast(q, WALK - half)[:2], coast(q, WALK + half)[:2]
        z = max(land(*a), land(*b), land(*coast(q, WALK)[:2])) + .06
        rows.append(((*a, z), (*b, z)))
    for k, ((a, b), (c, d)) in enumerate(zip(rows, rows[1:])):
        tone = .92 + .1 * math.sin(k * 2.4)
        t = 6 / 2.4
        # boards lie across the walk: picture x runs from a to b
        m.tris('sh_boards', [a, b, d, a, d, c], [(0, k * t), (1.75, k * t), (1.75, (k + 1) * t), (0, k * t), (1.75, (k + 1) * t), (0, (k + 1) * t)],
               shade('#c9ab84', tone), 'solid')
        for p, q in ((a, c), (d, b)):
            low = lambda e: (e[0], e[1], e[2] - .9)
            m.quad('sh_boards', low(p), low(q), q, p, colour='#8b7155', role=NOCOL)
    return m


def lifeguard(colour):
    """A hut on legs with a ramp; the front (-y) looks at the sea."""
    m = Mesh()
    for x in (-1.5, 1.5):
        for y in (-1.3, 1.5):
            m.tube('sh_boards', [(x, y, -1.4), (x, y, 1.6)], .11, 4, '#c9b694', caps=False)
    m.quad('sh_cut', (-1.5, -1.3, .1), (1.5, -1.3, .1), (1.5, -1.3, 1.5), (-1.5, -1.3, 1.5), strip('truss', 3), '#c9b694', NOCOL)
    slab(m, -2.2, -2.4, 2.2, 2.0, 1.55, 1.72, '#c9b08a', 'sh_boards', 'nsewtb')
    solid(m, -2.2, -2.4, 2.2, 2.0, 1.55, 1.72)
    m2 = Mesh()
    shell(m2, -1.4, -.9, 1.4, 1.6, 0, 2.3, [(.9, 1.9, [(1.4, 2.0, 'plain')])], [(.05, 2.0, [(.8, .8, 'door')])],
          [(1, 1.8, [(1.2, 1.2, 'shutter')])], [(1, 1.8, [(1.2, 1.2, 'shutter')])], colour, 'sh_boards', base=-3)
    m.add(m2, (0, 0, 1.72))
    m.quad('sh_boards', (-1.8, -2.2, 4.35), (1.8, -2.2, 4.35), (1.8, 2.0, 3.95), (-1.8, 2.0, 3.95), colour='#f2ead8', role=NOCOL)
    slab(m, -1.8, -2.25, 1.8, -2.15, 4.15, 4.4, '#d9553f', 'plain')
    rail = [(-1.0, 2.0), (-2.15, 2.0), (-2.15, -2.35), (2.15, -2.35), (2.15, 2.0), (1.0, 2.0)]
    railing(m, rail, 1.72, 'bars', '#f5f0e2', .9)
    m.quad('sh_boards', (-.8, 6.6, -.1), (.8, 6.6, -.1), (.8, 2.0, 1.72), (-.8, 2.0, 1.72), colour='#b99c74')
    m.quad('sh_boards', (-.8, 6.6, -.4), (-.8, 6.6, -.1), (-.8, 2.0, 1.72), (-.8, 2.0, 1.4), colour='#8b7155', role=NOCOL)
    m.tube('plain', [(1.6, 1.8, 1.7), (1.6, 1.8, 6.2)], .04, 4, '#f5f0e2')
    m.quad('plain', (1.6, 1.8, 5.4), (2.8, 2.1, 5.3), (2.8, 2.1, 6.0), (1.6, 1.8, 6.1), colour='#e9b23f', role=NOCOL)
    m.quad('plain', (-1.9, -2.46, 1.95), (-1.4, -2.46, 1.95), (-1.4, -2.46, 2.45), (-1.9, -2.46, 2.45), colour='#e2572f', role=NOCOL)
    return m


def volleyball():
    m = Mesh()
    for x in (-4.6, 4.6):
        m.tube('plain', [(x, 0, -1), (x, 0, 2.5)], .06, 5, '#f0d060')
    m.wall('sh_cut', (-4.5, 0), (4.5, 0), 1.35, 2.42, strip('net', 9), '#f4f0e6', NOCOL)
    return m


def skate_park():
    """A concrete pad, 46 x 18 m: quarter pipes at both ends, a funbox with a
    rail, a pyramid, a bank and a manual pad. All of it can be ridden."""
    m = Mesh()
    grey, w, d = '#cfcac0', 46.0, 18.0
    slab(m, -w / 2, -d / 2, w / 2, d / 2, -1.2, .12, grey, 'sh_concrete', 'nsew')
    top = box(-w / 2, -d / 2, w / 2, d / 2)
    m.poly('sh_concrete', top, .12, grey, 'solid', cell=6, tint=lambda x, y: .84 + .26 * plan.fbm(x, y, 9, 3, 3))
    z = .12
    paint = ['#e2674f', '#3b9aa3', '#f0c659', '#8f6fae']

    def quarter(x, facing, y0, y1, height):
        """A curved ramp rising towards `facing` (+1 east) with a deck behind it."""
        radius = height * 1.25
        a = np.linspace(0, math.acos(1 - height / radius), 8)
        prof = [(x + facing * radius * math.sin(q), z + radius * (1 - math.cos(q))) for q in a]
        for k, ((x0, z0), (x1, z1)) in enumerate(zip(prof, prof[1:])):
            m.quad('sh_concrete', (x0, y0, z0), (x0, y1, z0), (x1, y1, z1), (x1, y0, z1), colour=shade('#d9d3c6', .86 + .02 * k))
            for y in (y0, y1):
                m.quad('sh_concrete', (x0, y, z), (x1, y, z), (x1, y, z1), (x0, y, z0), colour='#a29b8f')
        xe = prof[-1][0]
        lo, hi = sorted((xe, xe + facing * 2.0))
        slab(m, lo, y0, hi, y1, z, z + height, '#b5aea2', 'sh_concrete')
        solid(m, lo, y0, hi, y1, z, z + height)
        m.tube('plain', [(xe, y0, z + height + .02), (xe, y1, z + height + .02)], .05, 5, '#d8dadb')
        back = xe + facing * 1.95
        railing(m, [(back, y0), (back, y1)], z + height, 'bars', '#3b4a52')
        ends = ((back + .06 * facing, y0), (back + .06 * facing, y1))
        m.wall('sh_murals', *(ends if facing > 0 else ends[::-1]), z + .05, z + height - .05, mural('leaves')[:1] + (.10, .496, .30), role=NOCOL)
    quarter(16.5, 1, -8, 8, 2.0)
    quarter(-17.0, -1, -8, 2.5, 1.6)

    def ridge(x0, x1, x2, x3, y0, y1, h, c):
        """Up, flat, down along x."""
        for (a, za), (b, zb) in (((x0, 0), (x1, h)), ((x1, h), (x2, h)), ((x2, h), (x3, 0))):
            m.quad('sh_concrete', (a, y0, z + za), (b, y0, z + zb), (b, y1, z + zb), (a, y1, z + za), colour=c)
        for y in (y0, y1):
            m.quad('sh_concrete', (x0, y, z), (x3, y, z), (x2, y, z + h), (x1, y, z + h), colour='#9a9388')
    ridge(-5.5, -2.2, 1.4, 4.7, -3.6, 1.0, .85, '#dcd6c8')
    slab(m, -2.4, 1.0, 1.6, 1.9, z, z + 1.15, paint[0], 'sh_concrete')
    solid(m, -2.4, 1.0, 1.6, 1.9, z, z + 1.15)
    m.tube('plain', [(-5.2, -1.6, z + .5), (-2.2, -1.6, z + 1.3), (1.4, -1.6, z + 1.3), (4.4, -1.6, z + .5)], .05, 5, '#e9c04d')
    for x in (-2.2, 1.4):
        m.tube('plain', [(x, -1.6, z + .8), (x, -1.6, z + 1.3)], .04, 4, '#e9c04d')
    tip, base = (10.5, 4.2, z + 1.0), [(7.3, 1.2, z), (13.7, 1.2, z), (13.7, 7.2, z), (7.3, 7.2, z)]
    for k in range(4):
        a, b = base[k], base[(k + 1) % 4]
        m.tris('sh_concrete', [a, b, tip], [(0, 0), (1.6, 0), (.8, .8)], shade('#e0d2b4', (1, .9, .82, .94)[k]), 'solid')
    slab(m, 7, -6.6, 13, -4.6, z, z + .32, '#d6cfc1', 'sh_concrete')
    solid(m, 7, -6.6, 13, -4.6, z, z + .32)
    m.tube('plain', [(-13, 6.2, z + .55), (-5, 6.2, z + .55)], .05, 5, '#d8dadb')
    for x in (-12.6, -5.4):
        m.tube('plain', [(x, 6.2, z), (x, 6.2, z + .55)], .05, 4, '#d8dadb')
    for k, (x, y, s, name) in enumerate(((-10.5, -4.5, 3.4, 'sunset'), (5.8, -6.2, 0, ''), (-9, 3.2, 2.6, 'letters'))):
        if s:                                               # painted ground
            m.quad('sh_murals', (x - s, y - s, z + .025), (x + s, y - s, z + .025), (x + s, y + s, z + .025), (x - s, y + s, z + .025), mural(name),
                   '#d8d2c6', NOCOL)
    slab(m, -7, 8.0, 7, 8.6, z, z + .5, '#cbb48e', 'sh_boards')
    solid(m, -7, 8.0, 7, 8.6, z, z + .5)
    slab(m, -2.6, 8.72, 2.6, 8.9, z, z + 2.7, '#22262b')
    sign(m, 'skate', 0, 8.72, z + 1.5, 4.8)
    return m


def gym():
    """An outdoor gym: bars, benches with weights and a rubber floor."""
    m = Mesh()
    blue, steel = '#2f7fb0', '#c9ccca'
    slab(m, -9, -5.5, 9, 5.5, -1.0, .1, '#6f7f86', 'sh_concrete', grade=(.7, 1))
    solid(m, -9, -5.5, 9, 5.5, -1.0, .1)
    slab(m, -8.6, -5.1, 8.6, 5.1, .1, .125, '#c9734f', 'sh_concrete', 't')
    for x0, x1, y, h in ((-8, -5.6, -3.5, 2.5), (-5.6, -3.2, -3.5, 2.2), (-8, -5.6, 3.6, 1.4)):
        for x in (x0, x1):
            m.tube('plain', [(x, y, .1), (x, y, h)], .06, 5, blue)
        m.tube('plain', [(x0, y, h - .05), (x1, y, h - .05)], .035, 5, steel)
    for k in range(9):                                      # monkey bars
        x = -1.8 + k * .5
        m.tube('plain', [(x, -4.2, 2.4), (x, -3.0, 2.4)], .03, 4, steel)
    for y in (-4.2, -3.0):
        m.tube('plain', [(-1.9, y, .1), (-1.9, y, 2.4), (2.3, y, 2.4), (2.3, y, .1)], .055, 5, blue)
    for k in range(4):                                      # benches with a loaded bar
        x = -1.5 + k * 2.8
        slab(m, x - .16, -.6, x + .16, .9, .5, .6, '#2c3238', 'plain')
        slab(m, x - .1, -.4, x + .1, .7, .1, .5, blue, 'plain', 'nsew')
        for s in (-.55, .55):
            m.tube('plain', [(x + s, .75, .1), (x + s, .75, 1.25)], .04, 4, blue)
        m.tube('plain', [(x - 1.05, .75, 1.27), (x + 1.05, .75, 1.27)], .02, 4, steel)
        for s in (-.9, .9):
            m.tube('plain', [(x + s - .07, .75, 1.27), (x + s + .07, .75, 1.27)], .24, 8, '#25282c')
        solid(m, x - .3, -.6, x + .3, .9, .1, .7)
    slab(m, 3, 3.4, 8, 4.0, .1, .9, '#3a4248', 'plain')
    solid(m, 3, 3.4, 8, 4.0, .1, .9)
    for k in range(9):
        m.tube('plain', [(3.3 + k * .54, 3.45, 1.0), (3.3 + k * .54, 3.95, 1.0)], .10, 6, '#22262b')
    slab(m, -3.2, 5.2, 3.2, 5.35, .1, 2.6, '#f1ead9')
    m.wall('sh_murals', (-1.2, 5.17), (1.2, 5.17), .2, 2.5, mural('letters'), role=NOCOL)
    return m


def beach_bar(r, k):
    """A thatched bar on a deck; the front (-y) looks at the sea."""
    m = Mesh()
    c = ('#e98e78', '#5fb0ad', '#f0cb78')[k % 3]
    slab(m, -7, -5, 7, 4, -1.9, .25, '#c9a67c', 'sh_boards', grade=(.6, 1))
    solid(m, -7, -5, 7, 4, -1.9, .25)
    shell(m, -3.2, 0, 3.2, 3, .25, 2.9, [(1.3, 2.5, [(3.2, 5.4, 'bar')])], [(.3, 2.3, [(1.6, .9, 'door')])], colour=c, mat='sh_boards')
    slab(m, -3.0, -.7, 3.0, -.2, .25, 1.3, '#8f5f3e', 'sh_boards')
    slab(m, -3.15, -.85, 3.15, -.1, 1.3, 1.38, '#e9d3a6', 'sh_boards')
    solid(m, -3.1, -.8, 3.1, -.2, .25, 1.38)
    for q in range(6):
        x = -2.5 + q
        m.tube('plain', [(x, -1.25, .25), (x, -1.25, 1.0)], .03, 4, '#4a3b32', caps=False)
        m.tube('plain', [(x, -1.25, .98), (x, -1.25, 1.05)], .18, 6, c)
    for x in (-4.4, 4.4):
        for y in (-2.4, 3.6):
            m.tube('sh_boards', [(x, y, .2), (x, y, 3.0)], .1, 5, '#8f6b48', caps=False)
    pitched_roof(m, -4.6, -2.6, 4.6, 3.8, 3.0, 2.5, .6, '#c8a765', mat='sh_boards')
    sign(m, 'beachbar' if k % 2 == 0 else 'ice', 0, -3.15, 2.9, 4.6)
    railing(m, [(-1.2, -4.9), (-6.9, -4.9), (-6.9, 3.9)], .25, 'bars', '#8f6b48')
    railing(m, [(1.2, -4.9), (6.9, -4.9), (6.9, 3.9)], .25, 'bars', '#8f6b48')
    steps(m, -1.2, 1.2, -7.7, -1.85, -5, .25, '#c9a67c', 'sh_boards')      # the lowest ones are under the sand
    m.quad('sh_boards', (-1.2, 7.5, .2), (1.2, 7.5, .2), (1.2, 4, .25), (-1.2, 4, .25), colour='#c9a67c')
    for q in range(3):                                      # boards for hire against the wall
        m.quad('plain', (3.3, .5 + q * .7, .3), (3.3, .95 + q * .7, .3), (3.45, .95 + q * .7, 2.5), (3.45, .5 + q * .7, 2.5),
               colour=('#f0c659', '#f4efe2', '#e2674f')[q], role=NOCOL)
    return m


def washrooms(k):
    m = Mesh()
    slab(m, -5.5, -.5, 5.5, 5.5, -1, .1, '#cfc6b4', 'sh_concrete')
    solid(m, -5.5, -.5, 5.5, 5.5, -1, .1)
    shell(m, -4.5, 0, 4.5, 5, .1, 3.2, [(.12, 2.3, [(1.4, 1.1, 'door'), (7.6, 1.1, 'door')]), (2.32, 2.8, [(4.5, 2.2, 'blind')])],
          [(2.0, 2.7, spaced(9, 3, 1.6, 'blind', .5))], colour='#8cc7c1' if k else '#f0b9a0')
    slab(m, -5.1, -.9, 5.1, 5.6, 3.2, 3.42, '#f5efe0', faces='nsewtb')
    m.wall('sh_murals', (-4.0 + 2.5, -.03), (1.5, -.03), .2, 2.28, mural(MURALS[k])[:1] + (mural(MURALS[k])[1] + .1, mural(MURALS[k])[2], mural(MURALS[k])[3] - .06), role=NOCOL)
    for x in (5.0, 5.4):                                    # showers
        m.tube('plain', [(x, 2 + x, .1), (x, 2 + x, 2.3), (x + .35, 2 + x, 2.3)], .04, 4, '#c9ccca')
    return m


# What stands between the promenade and the boardwalk, with lawns in the gaps:
# metres along Ocean Drive, half its length, what it is.
FRONT = [(215, 8, 'washrooms'), (300, 18, 'shops'), (440, 13, 'playground'), (512, 18, 'shops'), (590, 26, 'skate park'), (690, 14, 'gym'),
         (795, 18, 'shops'), (945, 8, 'washrooms'), (985, 18, 'shops'), (1036.8, 13, 'pier'), (1095, 18, 'shops'), (1232, 13, 'playground')]
STAIRS = (42.2, 104.1, 165.6, 227.2, 288.6, 349.6, 411.0, 471.5, 531.4, 591.8, 652.5, 712.9, 773.7, 831.3, 892.4, 954.0, 1015.2, 1077.1, 1139.7,
          1202.0, 1264.2, 1326.5)       # where ground.py leads steps down to the sand


def sand(x, y, out):
    """The sand's height: the wind has dug it away at the foot of the promenade."""
    t = np.clip((out - 11.5) / 13, 0, 1)
    return plan.height(x, y) - .45 * (1 - t * t * (3 - 2 * t))


def lawn_edge(s):
    """How far seaward the grass goes at s: a soft wavy line."""
    return 26.6 + 1.5 * math.sin(s / 13) + .8 * math.sin(s / 5.3 + 1)


def lawn(s0, s1):
    """A strip of park between the promenade and the boardwalk, with a low
    concrete edge and paths from the promenade's steps; world coordinates."""
    m = Mesh()
    n = max(2, round((s1 - s0) / 3.5))
    grid = []
    for q in np.linspace(s0, s1, n + 1):
        end = min(1, math.sqrt(max(0, min(q - s0, s1 - q)) / 9))                    # round ends
        far = 13.4 + (lawn_edge(q) - 13.4) * (.45 + .55 * end)
        near = 13.4 + 3.0 * (1 - end)
        row = [coast(q, o)[:2] for o in np.linspace(near, far, 6)]
        z = [float(sand(*p, o)) + .17 for p, o in zip(row, np.linspace(near, far, 6))]
        grid.append(np.column_stack([row, z]))
    grid = np.array(grid)
    tone = .72 + .45 * plan.fbm(grid[..., 0], grid[..., 1], 14, 8, 3)
    dry = np.clip(plan.fbm(grid[..., 0], grid[..., 1], 30, 4, 2) * 2 - .75, 0, 1)[..., None]
    tint = (rgb('#ccd2ac') * (1 - dry) + rgb('#dcc78f') * dry) * tone[..., None]
    for i in range(n):
        for j in range(5):
            k = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j), (i + 1, j + 1), (i, j + 1)]
            p = np.array([grid[q] for q in k])
            u, v = p[1] - p[0], p[2] - p[0]
            if u[0] * v[1] < u[1] * v[0]:                   # keep it facing up
                k = [k[q] for q in (0, 2, 1, 3, 5, 4)]
                p = np.array([grid[q] for q in k])
            m.tris('gr_lawn', p, p[:, :2] / MATERIALS['gr_lawn'].size, np.array([tint[q] for q in k]), 'solid')
    rim = [*grid[:, 0], *grid[-1, 1:], *grid[::-1, -1][1:], *grid[0, ::-1][1:]]
    for a, b in zip(rim, rim[1:]):
        d = (b - a)[:2] / max(1e-6, np.linalg.norm((b - a)[:2]))
        out = np.array([-d[1], d[0]])                                               # the sea is on the left of the way we go
        out = np.array([*(out * .22), 0])
        if np.linalg.norm((b - a)[:2]) < .05:
            continue
        lift = np.array([0, 0, .05])
        m.quad('sh_concrete', a + lift, b + lift, b + lift + out, a + lift + out, colour='#d9cfba', role=NOCOL)
        m.quad('sh_concrete', b + out - (0, 0, .7), a + out - (0, 0, .7), a + lift + out, b + lift + out, colour='#b9ac93', role=NOCOL)
        m.quad('sh_concrete', a + lift, b + lift, b + lift + out, a + lift + out, colour='#d9cfba', role=COL)
    return m


def path(s, z_at, wide=2.6):
    """Paving from the promenade's steps to the boardwalk; world coordinates."""
    m = Mesh()
    rows = []
    for o in np.linspace(12.2, WALK - 2.0, 8):
        a, b = coast(s - wide / 2, o)[:2], coast(s + wide / 2, o)[:2]
        rows.append([np.array((*p, z_at(p, o))) for p in (a, b)])
    for (a, b), (c, d) in zip(rows, rows[1:]):
        m.quad('sh_concrete', b, a, c, d, colour='#ddd0b6')
        for p, q in ((a, c), (d, b)):
            m.quad('sh_concrete', p - (0, 0, .5), q - (0, 0, .5), q, p, colour='#a99c84', role=NOCOL)
    return m


def surf_shack(r, k):
    """A hire hut on a low deck: boards in racks, a hatch and a crooked roof; the
    front (-y) looks at the sea."""
    m = Mesh()
    c = ('#3f97a3', '#e98e78', '#f0cb78')[k % 3]
    slab(m, -5.2, -2.6, 5.2, 4.6, -1.0, .22, '#c9a67c', 'sh_boards', grade=(.6, 1))
    solid(m, -5.2, -2.6, 5.2, 4.6, -1.0, .22)
    shell(m, -2.8, 0, 2.8, 4, .22, 3.1, [(.25, 2.4, [(1.0, 1.0, 'door')])], [(1.4, 2.5, [(2.8, 1.8, 'shutter')])],
          colour=c, mat='sh_boards')
    m.wall('sh_panes', (-.6, -.04), (2.4, -.04), 1.15, 2.4, pane('surfshop'), role=NOCOL)
    slab(m, -.8, -.5, 2.6, .02, 1.06, 1.14, '#f3ead6', 'sh_boards', 'nsewtb')
    pitched_roof(m, -2.8, 0, 2.8, 4, 3.1, 1.5, .8, '#8f9aa0', False, c, 'sh_boards')
    awning(m, -2.6, 2.6, -.06, 3.05, 1.6, (1, 0, 2)[k % 3], .5)
    slab(m, -2.6, -.34, 2.6, -.22, 3.1, 4.15, '#f2ead6', 'sh_boards')
    sign(m, ('surf', 'bikes', 'surf')[k % 3], 0, -.35, 3.15, 4.8)
    for side in (-1, 1):                                    # racks at both ends
        x = side * 4.1
        for z in (.75, 1.6):
            slab(m, x - .9, 1.0, x + .9, 1.1, z, z + .08, '#8f6b48', 'plain')
        for q in range(4):
            board_at(m, x - .66 + q * .44, .75, .24, 0, 6, 2.5 - .15 * (q % 3), *BOARDS[(q * 2 + k + side) % 7])
        solid(m, x - .9, .6, x + .9, 1.3, .2, 2.2)
    m.quad('sh_boards', (-5.2, -4.2, -.25), (5.2, -4.2, -.25), (5.2, -2.6, .22), (-5.2, -2.6, .22), colour='#b5936b')
    m.quad('sh_boards', (5.2, 6.4, -.05), (-5.2, 6.4, -.05), (-5.2, 4.6, .22), (5.2, 4.6, .22), colour='#b5936b')
    return m


def shop_row(r, k):
    """Kiosks side by side on a paved terrace, 35 m long, their fronts to the
    boardwalk; strings of lamps between poles over the tables."""
    m = Mesh()
    slab(m, -17.5, -7.5, 17.5, 6.5, -1.2, .06, '#d9c3a0', 'sh_concrete', grade=(.75, 1))
    solid(m, -17.5, -7.5, 17.5, 6.5, -1.2, .06)
    names = [('ice', 'burger', 'surf', 'tacos'), ('tacos', 'books', 'ice', 'cafe'), ('skate', 'burger', 'cafe', 'bikes'), ('ink', 'ice', 'tacos', 'surf'),
             ('cafe', 'surf', 'burger', 'ice')][k % 5]
    for q, name in enumerate(names):
        x = (-14.4, -8.9, 8.9, 14.4)[q]
        m.add(stall(r, name, k * 2 + q * 5 + q), (x, 0, .06))
        m.add(Mesh().quad('sh_murals', (1.5, 3.03, .2), (-1.0, 3.03, .2), (-1.0, 3.03, 2.7), (1.5, 3.03, 2.7), mural(MURALS[(q + k) % 4]), role=NOCOL), (x, 0, .06))
        slab(m, x - .8, 3.05, x + .8, 3.9, .06, 1.25, ('#56755f', '#4a6a8a')[q % 2], 'plain', grade=(.65, 1))     # bins behind
        solid(m, x - .8, 3.05, x + .8, 3.9, .06, 1.25)
    big = shop(r, 10.5, 5.0, 1, ('skate', 'surf', 'bikes', 'books', 'burger')[k % 5], ('surfshop', 'boutique')[k % 2])[0]
    m.add(big, (0, .6, .06))
    posts = [(x, y) for y in (-6.9, -2.6) for x in (-17, -8.5, 0, 8.5, 17)]
    for x, y in posts:
        m.tube('plain', [(x, y, 0), (x, y, 3.7)], .05, 4, '#4a555b', caps=False)
        solid(m, x - .08, y - .08, x + .08, y + .08, 0, 3)
    pairs = [(posts[i], posts[i + 1]) for i in (0, 1, 2, 3, 5, 6, 7, 8)] + [(posts[i], posts[i + 6]) for i in range(4)]
    for (x0, y0), (x1, y1) in pairs:
        t = np.linspace(0, 1, 5)
        run = [(x0 + (x1 - x0) * q, y0 + (y1 - y0) * q, 3.65 - 2.0 * q * (1 - q)) for q in t]
        for a, b in zip(run, run[1:]):
            sheet(m, 'plain', a, b, (b[0], b[1], b[2] + .03), (a[0], a[1], a[2] + .03), colour='#3b3a38')
        for x, y, z in run[1:-1]:
            slab(m, x - .07, y - .07, x + .07, y + .07, z - .16, z, '#fff0c0', 'plain', 'nsewb')
    for x in (-11.6, 11.6):                                 # planters at the ends of the terrace
        slab(m, x - 1.4, -7.3, x + 1.4, -6.5, .06, .6, '#c06a4c', 'sh_concrete', grade=(.7, 1))
        slab(m, x - 1.3, -7.2, x + 1.3, -6.6, .5, 1.05, '#b9cf86', 'sh_leaf')
        solid(m, x - 1.4, -7.3, x + 1.4, -6.5, .06, .9)
    return m


def playground(k):
    """A stranded ship to climb, swings, a slide and a sand-coloured soft floor."""
    m = Mesh()
    slab(m, -12, -6.5, 12, 6.5, -1.2, .1, ('#c9805c', '#7fa9a6')[k], 'sh_concrete', grade=(.7, 1))
    solid(m, -12, -6.5, 12, 6.5, -1.2, .1)
    slab(m, -12.2, -6.7, 12.2, -6.5, -1, .3, '#b98a5e', 'sh_boards'), slab(m, -12.2, 6.5, 12.2, 6.7, -1, .3, '#b98a5e', 'sh_boards')
    for q in range(5):                                      # painted islands
        disc = Point(-9 + q * 4.6, 3.6 * math.sin(q * 2.2)).buffer(1.3 + .4 * (q % 2), 5)
        m.poly('plain', disc, .125, ('#f0c659', '#3f97a3', '#e98e78', '#f4efe2', '#6da06b')[q], NOCOL)
    # the ship: bow to +x, deck 1.5 m up, a mast with a crow's nest
    rim = [(-9.5, -1.7), (-4, -2.0), (-1.4, -1.2), (.4, 0), (-1.4, 1.2), (-4, 2.0), (-9.5, 1.7)]
    for a, b in zip(rim, rim[1:] + rim[:1]):
        lift = [.8 if p[0] > -.5 else .35 if p[0] < -9 else 0 for p in (a, b)]
        foot_a, foot_b = ((-4.5 + (p[0] + 4.5) * .82, p[1] * .62) for p in (a, b))
        m.quad('sh_boards', (*foot_a, .1), (*foot_b, .1), (*b, 2.3 + lift[1]), (*a, 2.3 + lift[0]), (0, 0, math.dist(a, b) / 2.4, 1), '#a9623f', NOCOL, (.6, 1))
        m.quad('sh_boards', (*b, 1.5), (*a, 1.5), (*a, 2.3 + lift[0]), (*b, 2.3 + lift[1]), (0, 0, math.dist(a, b) / 2.4, .3), '#c98a5c', NOCOL)
        m.quad('plain', (*a, 2.0 + lift[0]), (*b, 2.0 + lift[1]), (*b, 2.12 + lift[1]), (*a, 2.12 + lift[0]), colour='#f0c659', role=NOCOL)
    m.poly('sh_boards', Polygon(rim), 1.5, '#d9b684', NOCOL)
    solid(m, -9.3, -1.6, -1.2, 1.6, .1, 1.5)
    m.tube('sh_boards', [(-5, 0, 0), (-5, 0, 7.4)], (.16, .09), 6, '#8f6b48')
    solid(m, -5.15, -.15, -4.85, .15, 0, 6)
    m.tube('plain', [(-5, 0, 4.6), (-5, 0, 5.4)], (.5, .75), 8, '#c98a5c')
    for z0, z1, w in ((2.9, 4.4, 2.6), (5.6, 6.7, 1.8)):
        sheet(m, 'sh_cloth', (-4.8, -w / 2, z0), (-4.8, w / 2, z0), (-4.8, w * .42, z1), (-4.8, -w * .42, z1), (.01, 0, .115, .8))
    m.quad('plain', (-10.9, .5, .15), (-10.9, -.5, .15), (-9.2, -.5, 1.55), (-9.2, .5, 1.55), colour='#f0c659')      # slide
    m.quad('sh_cut', (-3.6, -3.4, .1), (-5.8, -3.4, .1), (-5.8, -1.9, 1.7), (-3.6, -1.9, 1.7), strip('net', 2.2), '#e9d9b8', NOCOL)
    m.quad('sh_boards', (-7.6, 3.9, .1), (-6.4, 3.9, .1), (-6.4, 1.6, 1.5), (-7.6, 1.6, 1.5), colour='#c9a67c')
    # swings
    for x in (3.4, 8.6):
        for y in (-1.3, 1.3):
            m.tube('plain', [(x, y, 0), (x, 0, 2.7)], .07, 5, '#3f97a3', caps=False)
    m.tube('plain', [(3.2, 0, 2.7), (8.8, 0, 2.7)], .07, 5, '#3f97a3')
    for q, x in enumerate((4.4, 6.0, 7.6)):
        sway = (.35, -.2, 0)[q]
        for e in (-.24, .24):
            m.tube('plain', [(x + e, 0, 2.65), (x + e, sway, .62)], .012, 3, '#8f9494', caps=False)
        slab(m, x - .26, sway - .12, x + .26, sway + .12, .58, .63, '#23262a', 'plain', 'nsewtb')
    for q, (x, y) in enumerate(((4.4, -4.6), (7.0, -4.2), (9.6, 4.4))):             # springers
        m.tube('plain', [(x, y, .1), (x, y, .5)], .1, 5, '#8f9494', caps=False)
        slab(m, x - .45, y - .14, x + .45, y + .14, .5, .95, ('#e2674f', '#f0c659', '#8f6fae')[q], 'plain', 'nsewtb')
        slab(m, x + .2, y - .12, x + .55, y + .12, .95, 1.3, ('#e2674f', '#f0c659', '#8f6fae')[q], 'plain')
    return m


def mats(spots, reach=22.0):
    """Roll-out boardwalks from the promenade walk towards the water; world coordinates."""
    m = Mesh()
    for s in spots:
        rows = []
        for o in np.linspace(WALK + 2.0, WALK + 2.0 + reach, 8):
            rows.append([np.array((*p[:2], float(plan.height(*p[:2])) + .07)) for p in (coast(s - .8, o), coast(s + .8, o))])
        rows[0][0][2] += .1
        rows[0][1][2] += .1
        for k, ((a, b), (c, d)) in enumerate(zip(rows, rows[1:])):
            t = reach / 7 / 2.4
            m.tris('sh_boards', [b, a, c, b, c, d], [(0, k * t), (.67, k * t), (.67, (k + 1) * t), (0, k * t), (.67, (k + 1) * t), (0, (k + 1) * t)],
                   shade('#d9c09a', .9 + .1 * math.sin(k * 2.1 + s)), 'solid')
    return m


def court_lines(spots):
    """Blue tape round the volleyball courts, 16 x 8 m; world coordinates."""
    m = Mesh()
    for s, out in spots:
        c = [(s - 8, out - 4), (s + 8, out - 4), (s + 8, out + 4), (s - 8, out + 4)]
        for (s0, o0), (s1, o1) in zip(c, c[1:] + c[:1]):
            wide = np.array((.05, 0)) if s0 == s1 else np.array((0, .05))
            t = np.linspace(0, 1, 5 if s0 != s1 else 4)
            rows = [[(*p[:2], float(plan.height(*p[:2])) + .06) for p in (coast(*(q - wide)), coast(*(q + wide)))]
                    for q in (np.array((s0 + (s1 - s0) * k, o0 + (o1 - o0) * k)) for k in t)]
            for (a, b), (d, e) in zip(rows, rows[1:]):
                m.quad('plain', a, d, e, b, colour='#3b6f9f', role=NOCOL)
    return m


def tracks(s0, s1, seed):
    """Tyre tracks of the lifeguards' truck and the rake's dark bands; world coordinates."""
    m = Mesh()
    s = np.arange(s0, s1 + 1, 4.0)
    for off, wide, dark in ((-.8, .26, .20), (.8, .26, .20), (6.4, 1.7, .07), (-9.6, 2.2, .06)):
        rows = []
        for q in s:
            o = 55 + 2.6 * math.sin(q / 37 + seed) + 1.2 * math.sin(q / 14) + off
            rows.append([(*p[:2], float(plan.height(*p[:2])) + .06) for p in (coast(q, o - wide / 2), coast(q, o + wide / 2))])
        for (a, b), (c, d) in zip(rows, rows[1:]):
            k = np.tile([.18, .12, .05, dark], (6, 1))
            m.tris('plain_glass', [a, c, d, a, d, b], np.zeros((6, 2)), k, NOCOL)
    return m


def build_beach(town):
    world = town.world
    r = np.random.default_rng(77)
    busy = []                                               # (s, out, room round it)

    def put(kind, mesh, s, out, turn=0.0, light=None, room=9.0, up=.05):
        x, y, t = coast(s, out)
        town.put(kind, mesh, x, y, t + turn, 'Beach', z=float(sand(x, y, out)) + up, light=light)
        busy.append((s, out, room))

    def free(s, out, room=2.0):
        return abs(s - PIER_AT) > 12 + room and all(math.hypot(s - a, out - b) > c + room for a, b, c in busy)

    def prop(name, s, out, turn=0.0, room=2.0, size=1.0, sink=0.0):
        """One thing on the sand if there is room; it faces the sea."""
        x, y, t = coast(s, out)
        z = float(sand(x, y, out))
        if z < .75 or not free(s, out, room):
            return False
        if name.startswith(('sh_camp', 'sh_parasol', 'sh_windbreak')):              # towels lie flat on the slope
            climb = (float(sand(*coast(s, out - 2)[:2], out - 2)) - float(sand(*coast(s, out + 2)[:2], out + 2))) / 4
            name += f'_{int(climb > sum(SLOPES) / 2)}'
        world.prop(name, x, y, z - sink, t + turn, size)
        busy.append((s, out, room))
        return True
    end = 1345.0
    for s0, s1 in ((30, 260), (260, 500), (500, 740), (740, PIER_AT - 9.4), (PIER_AT + 9.4, 1200), (1200, end)):
        town.put('boardwalk', boardwalk(s0, s1), 0, 0, 0, 'Beach', z=0)
    # the strip along the promenade
    rows = 0
    for s, half, kind in FRONT:
        if kind == 'skate park':
            put('skate_park', skate_park(), s, 20.6, light=World.light('#e8f0ff', 3, 12, (0, 0, 6)), room=0)
        elif kind == 'gym':
            put('gym', gym(), s, 20, room=0)
        elif kind == 'washrooms':
            put('washrooms', washrooms(int(s > 500)), s, 25, room=0)
        elif kind == 'playground':
            put('playground', playground(int(s > 500)), s, 21, room=0)
        elif kind == 'shops':
            put('beach_shops', shop_row(r, rows), s, 21.5, light=World.light('#ffd9a0', 3, 12, (0, -4, 3)), room=0, up=.18)
            x, y, t = coast(s, 21.5)
            town.props(f'sh_table{rows % 3}', x, y, t, [(u, v, u * 23, .06) for u, v in ((-14, -4.6), (-10, -5.0), (-5.6, -3.6), (5.4, -4.6), (9.6, -4.0), (14, -5.0))],
                       z=float(sand(x, y, 21.5)) + .18)
            rows += 1
    ends = [32.0] + [q for s, half, _ in FRONT for q in (s - half - 1.2, s + half + 1.2)] + [end - 4]
    lawns = [(a, b) for a, b in zip(ends[::2], ends[1::2]) if b - a > 6]

    def under(p, o):
        """What a path lies on: grass or sand."""
        q = COAST.project(Point(p))
        green = any(a < q < b for a, b in lawns) and 13.4 < o < lawn_edge(q)
        return float(sand(*p, o)) + (.25 if green else .10)
    for a, b in lawns:
        town.put('front_lawn', lawn(a, b), 0, 0, 0, 'Beach', z=0)
    ways = Mesh()
    for s in STAIRS:
        if any(abs(s - q) < half + 1.5 for q, half, _ in FRONT):
            continue
        ways.add(path(s, under))
    town.put('front_paths', ways, 0, 0, 0, 'Beach', z=0)
    for a, b in lawns:
        for s in np.arange(a + 5, b - 3, 8.5):
            clear = min(abs(s - q) for q in STAIRS)
            for _ in range(r.integers(1, 3)):               # palms in loose pairs
                ps, out = s + r.uniform(-3, 3), r.uniform(15.5, 24.5)
                if min(abs(ps - q) for q in STAIRS) > 2.6 and a + 3 < ps < b - 3:
                    x, y, t = coast(ps, out)
                    world.prop(f'sh_palm{r.integers(0, 3)}', x, y, float(sand(x, y, out)) - .1, r.uniform(0, 360), r.uniform(.85, 1.15))
            kind = r.random()
            if clear > 3.5 and kind < .75:
                x, y, t = coast(s + 4, out := r.uniform(18, 23))
                if min(abs(s + 4 - q) for q in STAIRS) > 3:
                    world.prop('sh_picnic' if kind < .42 else 'sh_agave' if kind < .6 else 'sh_flowers', x, y, float(sand(x, y, out)) + .17, t + r.uniform(-20, 20))
    for s in np.arange(48, end, 17):                        # benches with their backs to the lawn
        if abs(s - PIER_AT) > 16 and not any(k == 'shops' and abs(s - q) < h for q, h, k in FRONT):
            x, y, t = coast(s, WALK - 2.9)
            world.prop('sh_bench', x, y, float(sand(x, y, WALK - 2.9)) + .05, t)
    # on the sand
    for k, (s, out) in enumerate(((330, 47), (850, 46), (1165, 44))):
        put('beach_bar', beach_bar(r, k), s, out, light=World.light('#ffc98a', 2, 10, (0, -2, 2.6)), up=.15)
    for k, (s, out) in enumerate(((175, 42), (640, 43), (975, 43))):
        put('surf_shack', surf_shack(r, k), s, out, up=.3, room=8)
        for q in (-1, 1):
            prop('sh_kayaks', s + q * 9.5, out + 2, 90, 0)
            prop('sh_boards', s + q * 5, out + 9, q * 20, 0)
    tower = [world.model(f'sh_lifeguard_{k}', faded(lifeguard(c))) for k, c in enumerate(('#7fc4c0', '#f0b483', '#f1d67c'))]
    for k, s in enumerate((60, 130, 260, 420, 560, 720, 790, 910, 1000, 1110, 1210, 1290)):
        x, y, t = coast(s, 60)
        world.place(tower[k % 3], (x, y, land(x, y) - .05), t, f'{GROUP}/Beach')
        busy.append((s, 60, 5))
        if k % 3 == 1:
            prop('sh_truck', s + 7, 58, 80 + r.uniform(-12, 12), 0)
    net = world.model('sh_volleyball', faded(volleyball()))
    courts = ((452, 46), (478, 46), (501, 46), (524, 46), (815, 47), (1060, 46), (1092, 46))
    town.put('court_lines', court_lines(courts), 0, 0, 0, 'Beach', z=0)
    for s, out in courts:
        x, y, t = coast(s, out)
        world.place(net, (x, y, land(x, y) - .1), t + 90, f'{GROUP}/Beach')
        busy.append((s, out, 9))
        prop('sh_bench', s - 8.8, out, 90, -8)
    for a, b in ((40, 330), (330, 620), (620, 1020), (1054, 1330)):
        town.put('beach_tracks', tracks(a, b, a), 0, 0, 0, 'Beach', z=0)
    ways = [55, 110, 185, 250, 312, 372, 415, 545, 575, 615, 668, 705, 755, 800, 880, 925, 1005, 1075, 1125, 1200, 1262, 1305]
    town.put('beach_mats', mats(ways), 0, 0, 0, 'Beach', z=0)
    busy += [(s, out, 1.2) for s in ways for out in np.arange(WALK + 3, WALK + 25, 2.4)]
    for s in np.arange(70, end, 31):                        # coco palms that grew where the walk is now
        ps, out = s + r.uniform(-8, 8), r.uniform(WALK + 5, WALK + 13)
        for _ in range(r.integers(1, 4)):
            prop(f'sh_palm{r.integers(0, 3)}', ps + r.uniform(-3, 3), out + r.uniform(-2, 2), r.uniform(0, 360), .4, r.uniform(.75, 1.1), .1)
    for k, (s, out) in enumerate(((150, 66), (156, 66.5), (162, 66), (655, 66), (661, 67), (667, 66), (673, 66.5), (960, 65), (1180, 63), (1186, 64))):
        prop(f'sh_catamaran{k % 3}', s, out, r.uniform(-9, 9), .4)
    hot = [(110, 25), (185, 20), (330, 26), (400, 25), (490, 32), (640, 24), (740, 22), (850, 28), (965, 24), (1010, 16), (1066, 18), (1120, 22), (1165, 20), (1250, 26)]
    for s, wide in hot:
        for _ in range(60):                                 # crowds near the bars, the pier and the huts
            ps, out = s + r.normal(0, wide * .75), r.uniform(39, 71)
            k = r.random()
            name, room = (f'sh_camp{r.integers(4)}', 2.6) if k < .5 else (f'sh_parasol{r.integers(6)}', 1.5) if k < .72 else \
                (f'sh_windbreak{r.integers(3)}', 2.3) if k < .84 else (f'sh_gazebo{r.integers(3)}', 2.2) if k < .91 else ('sh_castle', 1.4) if k < .95 else ('sh_boards', 2.0)
            if 40 < ps < end:
                prop(name, ps, out, r.normal(0, 12), room)
    for _ in range(260):                                    # and people everywhere else, thinner
        prop((f'sh_camp{r.integers(4)}', f'sh_parasol{r.integers(6)}', f'sh_windbreak{r.integers(3)}')[r.integers(3)], r.uniform(45, end), r.uniform(39, 70), r.normal(0, 14), 3)
    for s in (100, 285, 385, 560, 760, 900, 1140, 1310):
        prop('sh_fire', s, 50 + r.uniform(-4, 4), r.uniform(0, 360), 3)
    # dunes seaward of the boardwalk, roped off
    for s in np.arange(44, end, 1.7):
        if .5 * math.sin(s / 19) + .5 * math.sin(s / 7.3 + 2) > .28:
            for _ in range(2):
                out = WALK + 4.4 + abs(r.normal(0, 3.4))
                if free(s, out, -2.2 if out < 38 else 0):
                    x, y, t = coast(s + r.uniform(-.8, .8), out)
                    world.prop('sh_dune', x, y, float(sand(x, y, out)), r.uniform(0, 360), r.uniform(.8, 1.5))
            if int(s / 1.7) % 5 == 0 and free(s, WALK + 3.4, -1.5):
                x, y, t = coast(s, WALK + 3.4)
                world.prop('sh_rope', x, y, float(sand(x, y, WALK + 3.4)), t)
    # boulders under the northern cliffs, and a few along the tide line
    for k in range(90):
        s = r.uniform(end + 10, 1595)
        x, y, t = coast(s, r.uniform(58, 104))
        world.prop(f'sh_rock{k % 2}', x, y, max(-.8, plan.height(x, y)) - .1, r.uniform(0, 360), r.uniform(.7, 2.6))
    x, y, t = coast(590, 9)
    world.markers['shore.skatepark'] = (x, y, land(x, y), 220.0)
    x, y, t = coast(850, 39)
    world.markers['shore.beachbar'] = (x, y, land(x, y), 260.0)


# --- The marina -----------------------------------------------------------------------------

JETTY = .62


def hull(m, length, beam, high, colour, stripe, deck='#e9dcc0', draft=.6, bow=.32, stations=9):
    """A boat's hull with the bow towards +x, floating at z = 0."""
    x = np.linspace(-length / 2, length / 2, stations)
    t = (x / length + .5)
    half = beam / 2 * np.where(t < 1 - bow, .90 + .10 * np.sin(math.pi * np.clip(t / (1 - bow), 0, 1)),
                               np.cos(np.clip((t - 1 + bow) / bow, 0, 1) * math.pi / 2) ** .75)
    top = high * (1 + .32 * t**2.2)
    rows = [(.0, -draft, .15), (.72, -.05, .7), (.86, .26, .72), (1.0, 1.0, 1.0)]          # share of half, height, bow pull
    def at(i, k, side):
        w, h, pull = rows[k]
        z = h * top[i] if k == 3 else h * high if k == 2 else h
        shift = (pull - 1) * .16 * length * max(0, (t[i] - .6) / .4)
        return x[i] + shift, side * half[i] * w, z
    for side in (-1, 1):
        for i in range(stations - 1):
            for k, c in enumerate(('#7a3b34', stripe, colour)):
                m.quad('plain', at(i, k, side), at(i + 1, k, side), at(i + 1, k + 1, side), at(i, k + 1, side),
                       colour=shade(c, .9 + .1 * (side > 0)), role=NOCOL)
    for k in range(3):                                      # transom
        m.quad('plain', at(0, k, -1), at(0, k, 1), at(0, k + 1, 1), at(0, k + 1, -1), colour=shade(colour, .85), role=NOCOL)
    for i in range(stations - 1):
        a, b, c, d = (np.array(q) - (0, 0, .12) for q in (at(i, 3, -1), at(i, 3, 1), at(i + 1, 3, 1), at(i + 1, 3, -1)))
        m.tris('sh_boards', [a, b, c, a, c, d], [(q[0] / 2.4, q[1] / 2.4) for q in (a, b, c, a, c, d)], deck, NOCOL)
    solid(m, -length / 2, -beam / 2, length * .28, beam / 2, -draft, high)
    solid(m, length * .28, -beam / 4, length / 2, beam / 4, -draft, high)


def cabin(m, x0, x1, half, z, h, colour='#f6f3ea', rake=.5):
    """A deckhouse with a dark window band and a raked front."""
    rows = ((0, .35, colour), (.35, .8, '#22333f'), (.8, 1, colour))
    for a, b, c in rows:
        ha, hb = half * (1 - .12 * a), half * (1 - .12 * b)
        fa, fb = x1 - rake * h * a, x1 - rake * h * b
        za, zb = z + h * a, z + h * b
        ring_a, ring_b = [(x0, -ha), (fa, -ha), (fa, ha), (x0, ha)], [(x0, -hb), (fb, -hb), (fb, hb), (x0, hb)]
        for k in range(4):
            j = (k + 1) % 4
            m.quad('plain', (*ring_a[k], za), (*ring_a[j], za), (*ring_b[j], zb), (*ring_b[k], zb),
                   colour=shade(c, (.9, 1, .96, .8)[k]), role=NOCOL)
    hb = half * .92
    slab(m, x0 - .25, -hb, x1 - rake * h + .2, hb, z + h, z + h + .1, colour, 'plain', 'nsewtb')
    solid(m, x0, -half, x1 - rake * h, half, z, z + h)


def boat_models(world):
    """Sail boat, day cruiser, open runabout, fishing boat and a motor yacht."""
    out = {}
    m = Mesh()
    hull(m, 10.5, 3.2, 1.15, '#f7f4ec', '#2b5c86', bow=.55)
    cabin(m, -1.6, 2.2, 1.05, 1.1, .7)
    m.tube('plain', [(1.2, 0, 1.0), (1.2, 0, 14.0)], (.09, .05), 5, '#e3e2dc')
    m.tube('plain', [(1.2, 0, 2.5), (-4.4, 0, 2.6)], .06, 4, '#e3e2dc')
    m.tube('plain', [(1.0, 0, 2.75), (-4.2, 0, 2.8)], (.2, .12), 6, '#2f7f8c')              # furled sail
    for end in ((5.2, 0, 1.5), (-5.1, 0, 1.2), (1.2, 1.5, 1.2), (1.2, -1.5, 1.2)):
        m.tube('plain', [end, (1.2, 0, 13.6)], .015, 3, '#8b8f90', caps=False)
    out['sail'] = m
    m = Mesh()
    hull(m, 11.5, 3.7, 1.35, '#f7f4ec', '#c0503f')
    cabin(m, -2.0, 3.0, 1.45, 1.35, 1.25)
    m.tube('plain', [(-2.2, -1.3, 2.6), (-2.6, -1.3, 3.6), (-2.6, 1.3, 3.6), (-2.2, 1.3, 2.6)], .05, 4, '#dfe0dc')
    slab(m, -2.4, -1.2, .4, 1.2, 3.5, 3.6, '#2f5f86', 'plain', 'nsewtb')
    slab(m, -5.2, -1.4, -4.6, 1.4, 1.2, 1.75, '#e9ddc6', 'plain')
    out['cruiser'] = m
    m = Mesh()
    hull(m, 6.4, 2.3, .8, '#2f8f98', '#f3efe4')
    m.quad('plain', (.9, -.8, .8), (.9, .8, .8), (.5, .65, 1.4), (.5, -.65, 1.4), colour='#31495a', role=NOCOL)
    for x in (-.4, -1.9):
        slab(m, x - .3, -.8, x + .3, .8, .7, 1.15, '#f1e2c2', 'plain')
    slab(m, -3.5, -.25, -3.05, .25, .3, 1.25, '#2b2f33', 'plain')
    out['runabout'] = m
    m = Mesh()
    hull(m, 12.5, 4.2, 1.6, '#3f79a6', '#f3efe4')
    cabin(m, .6, 3.4, 1.4, 1.75, 2.0, '#f3ead2', .2)
    m.tube('plain', [(-1.6, 0, 1.5), (-1.6, 0, 6.8)], .09, 5, '#e9b04a')
    for y in (-1, 1):
        m.tube('plain', [(-1.6, 0, 2.6), (-3.4, y * 3.4, 6.0)], .06, 4, '#e9b04a')
    slab(m, -5.6, -1.2, -4.2, 1.2, 1.5, 2.2, '#c9723f', 'plain')
    out['fisher'] = m
    m = Mesh()
    hull(m, 25, 6.2, 2.3, '#fbfaf4', '#1f3a54', bow=.42, stations=12)
    cabin(m, -7.5, 5.5, 2.6, 2.5, 2.0, rake=1.1)
    cabin(m, -5.0, 2.2, 2.0, 4.6, 1.8, rake=1.0)
    slab(m, -10.5, -2.5, -5, 2.5, 4.5, 4.62, '#fbfaf4', 'plain', 'nsewtb')
    railing(m, [(-10.4, 2.4), (-10.4, -2.4), (-7.4, -2.4)], 4.62, 'bars', '#d9dcda', .8)
    for y in (-2.3, 2.3):
        m.tube('plain', [(-10.2, y, 2.3), (-10.2, y, 4.5)], .06, 4, '#d9dcda', caps=False)
    m.tube('plain', [(-3.6, -1.6, 6.4), (-4.4, -1.4, 7.8), (-4.4, 1.4, 7.8), (-3.6, 1.6, 6.4)], .12, 5, '#fbfaf4')
    m.tube('plain', [(-4.4, 0, 7.8), (-4.4, 0, 9.6)], .04, 4, '#d9dcda')
    slab(m, -11.8, -2.2, -11.0, 2.2, 1.6, 2.3, '#e9ddc6', 'plain')
    out['yacht'] = m
    for name, mesh in out.items():
        world.model(f'sh_boat_{name}', faded(mesh, .8))


def pontoon(m, x0, y0, x1, y1):
    """A floating walkway with floats and a rubbing strip."""
    along = x1 - x0 > y1 - y0
    slab(m, x0, y0, x1, y1, JETTY - .3, JETTY, '#a98c68', 'sh_boards', 'nsew')
    m.poly('sh_boards', box(x0, y0, x1, y1), JETTY, '#d2b78f', NOCOL, turn=90 if along else 0, cell=12,
           tint=lambda x, y: .86 + .24 * plan.fbm(x, y, 13, 6, 2))
    solid(m, x0, y0, x1, y1, JETTY - .9, JETTY)
    n = max(1, int((x1 - x0 if along else y1 - y0) / 6))
    for k in range(n):
        if along:
            cx = x0 + (k + .5) * (x1 - x0) / n
            slab(m, cx - 1.6, y0 + .15, cx + 1.6, y1 - .15, -.35, JETTY - .3, '#4d5a60', 'plain', 'nsew')
        else:
            cy = y0 + (k + .5) * (y1 - y0) / n
            slab(m, x0 + .15, cy - 1.6, x1 - .15, cy + 1.6, -.35, JETTY - .3, '#4d5a60', 'plain', 'nsew')


def jetty(length, sides=(-1, 1)):
    """A spine running to -y from the origin with fingers and mooring piles."""
    m = Mesh()
    pontoon(m, -1.4, -length, 1.4, 0)
    for k in range(int((length - 6) / 11) + 1):
        y = -6 - k * 11
        for s in sides:
            a, b = sorted((s * 1.4, s * 11.0))
            pontoon(m, a, y - .55, b, y + .55)
            m.tube('plain', [(s * 11.2, y, -6), (s * 11.2, y, 2.6)], .17, 6, '#6f7a7c')
            m.tube('plain', [(s * 11.2, y, 2.6), (s * 11.2, y, 2.95)], (.22, .03), 6, '#f3efe4')
            slab(m, s * 1.1 - .15, y + 1.2, s * 1.1 + .15, y + 1.5, JETTY, JETTY + 1.0, '#f3efe4', 'plain')     # power post
            slab(m, s * 1.1 - .17, y + 1.18, s * 1.1 + .17, y + 1.52, JETTY + .8, JETTY + .92, '#3b9aa3', 'plain', 'nsew')
    return m


def gangway(drop):
    """From the quay (origin, z 0) down to a jetty 21 m along +x."""
    m = Mesh()
    run = 21.0
    m.quad('sh_boards', (0, -.9, .03), (run, -.9, -drop), (run, .9, -drop), (0, .9, .03), (0, 0, run / 2.4, .75), '#c2a57f')
    m.quad('plain', (0, -.9, -.25), (run, -.9, -drop - .28), (run, .9, -drop - .28), (0, .9, -.25), colour='#59666b', role=NOCOL)
    for y in (-.9, .9):
        railing(m, [(0, y), (run, y)], [.03, -drop], 'rail', '#dfe3e0')
        m.quad('plain', (0, y, -.3), (run, y, -drop - .3), (run, y, -drop + .05), (0, y, .08), colour='#8c989b', role=NOCOL)
    return m


def harbour_office(r):
    m = Mesh()
    w, d = 15.0, 9.0
    wall, trim = '#f4efe2', '#24577a'
    foot(m, w, d), forecourt(m, w, 3)
    rows = [(.8, 2.5, [(3, 2.6, 'slider'), (12, 2.6, 'slider')]), (4.2, 5.7, spaced(w, 5, 1.7, 'plain', .5))]
    side = [(.9, 2.3, spaced(d, 2, 1.6, 'sash', .6)), (4.2, 5.7, spaced(d, 3, 1.6, 'plain', .4))]
    shell(m, -w / 2, 0, w / 2, d, 0, 6.6, rows, side, side, side, wall, 'sh_boards')
    door(m, 0, 0, 0, 1.8, 'glassdoor', trim, 2.5)
    balcony(m, -w / 2, w / 2, 0, 3.4, 1.6, 'bars', trim)
    pitched_roof(m, -w / 2, 0, w / 2, d, 6.6, 2.2, .7, '#c06a4c')
    slab(m, -2.1, 2.4, 2.1, 6.6, 6.6, 11.4, wall, 'sh_boards')                     # look-out room
    for y, e in ((2.38, 1), (6.62, -1)):
        m.wall('sh_panes', (-1.8 * e, y), (1.8 * e, y), 9.4, 10.9, pane('plain'), role=NOCOL)
    for x, e in ((2.12, 1), (-2.12, -1)):
        m.wall('sh_panes', (x, 4.5 - 1.8 * e), (x, 4.5 + 1.8 * e), 9.4, 10.9, pane('plain'), role=NOCOL)
    pitched_roof(m, -2.1, 2.4, 2.1, 6.6, 11.4, 1.6, .6, '#c06a4c')
    m.tube('plain', [(0, 4.5, 12.8), (0, 4.5, 17)], .06, 4, '#e9e6dc')
    m.quad('plain', (0, 4.5, 15.6), (1.8, 4.8, 15.5), (1.8, 4.8, 16.6), (0, 4.5, 16.8), colour='#d9553f', role=NOCOL)
    sign(m, 'harbor', 0, -1.6, 3.42, 6.4)
    return m


def seafood_house(r):
    """Boards and glass on a timber terrace over the corner of the quay."""
    m = Mesh()
    w, d, h = 19.0, 13.0, 4.0
    wall, trim = '#d97a5b', '#f6efdf'
    slab(m, -13, -7, 13, 15, -7, 0, '#8b8378', 'sh_concrete', 'nsew', grade=(.5, 1))
    slab(m, -13, -7, 13, 15, -.02, .12, '#c9a67c', 'sh_boards')
    solid(m, -13, -7, 13, 15, -7, .12)
    rows = [(.6, 3.2, [(4.2, 5.6, 'cafe'), (14.8, 5.6, 'bar')])]
    side = [(.7, 3.1, spaced(d, 3, 2.9, 'plain', .5))]
    shell(m, -w / 2, 0, w / 2, d, .12, h, rows, [(1.2, 2.8, spaced(w, 4, 2.4, 'plain', .6))], side, side, wall, 'sh_boards')
    door(m, 0, 0, .12, 2.0, 'glassdoor', trim, 2.7)
    pitched_roof(m, -w / 2, 0, w / 2, d, h, 3.6, 1.0, '#5d8a93')
    slab(m, -3.4, -.9, 3.4, 2.6, h - .2, h + 2.2, trim, 'sh_boards')
    sign(m, 'gull', 0, -.9, h + .35, 6.4)
    m.tube('sh_boards', [(-6.6, 9, h), (-6.6, 9, h + 5)], .5, 6, '#8f5a46')
    # a big wooden gull over the door
    for s in (-1, 1):
        m.tris('plain', [(0, -.8, h + 3.0), (s * 2.6, -.7, h + 4.2), (s * .5, -.8, h + 2.5)], np.zeros((3, 2)), '#f8f5ea', NOCOL)
        m.tris('plain', [(s * 2.6, -.7, h + 4.2), (s * 3.5, -.6, h + 3.6), (s * 1.4, -.75, h + 3.1)], np.zeros((3, 2)), '#5f6b70', NOCOL)
    slab(m, -.45, -1.2, .45, -.6, h + 2.3, h + 3.1, '#f8f5ea', 'plain')
    m.tris('plain', [(-.12, -1.2, h + 2.9), (.12, -1.2, h + 2.9), (0, -1.9, h + 2.6)], np.zeros((3, 2)), '#e8a53d', NOCOL)
    railing(m, [(-2, -6.9), (-12.9, -6.9), (-12.9, 14.9), (12.9, 14.9), (12.9, -6.9), (2, -6.9)], .12, 'rail', trim)
    return m


def boat_yard():
    """The dry dock: a travel lift over a slot, cradles and a shed of racks. 30 x 80 m,
    long side along y, the water to -x."""
    m = Mesh()
    slab(m, -15, -40, 15, 40, .0, .05, '#a39d92', 'sh_concrete', 't')
    solid(m, -15, -40, 15, 40, -.5, .05)
    blue = '#2f6f9f'
    for y in (-4, 4):                                       # the lift
        for x in (-6.5, 1.5):
            slab(m, x - .3, y - .3, x + .3, y + .3, .9, 8.2, blue, 'plain')
            m.tube('plain', [(x - .55, y, .85), (x + .55, y, .85)], .8, 10, '#24272a')
            solid(m, x - .6, y - .6, x + .6, y + .6, 0, 4)
        slab(m, -7, y - .35, 2, y + .35, 7.6, 8.4, blue, 'plain', 'nsewtb')
        for x in (-4.5, -.5):
            m.tube('plain', [(x, y * .9, 7.7), (x, y * .55, 2.6), (x, 0, 2.2)], .06, 4, '#e9b04a', caps=False)
    slab(m, 1.2, -4, 1.8, 4, 7.6, 8.4, blue, 'plain', 'nsewtb')
    slab(m, 1.9, -1.2, 3.4, 1.2, .8, 2.4, '#e9b04a', 'plain')
    # open shed with three levels of racks
    x0, x1, y0, y1, h = 4.0, 14.5, 8, 38, 9.2
    slab(m, x0 - .4, y0 - .6, x1 + .3, y1 + .6, h, h + .3, '#7d9aa3', 'sh_concrete', 'nsewtb')
    slab(m, x1 - .15, y0, x1, y1, 0, h, '#a9bcc0', 'sh_boards', 'nsewt')
    solid(m, x1 - .15, y0, x1, y1, 0, h)
    colours = ['#f5f1e6', '#d95f4c', '#3b8f9a', '#f0c659', '#35597a']
    for i, y in enumerate(np.linspace(y0 + .2, y1 - .2, 7)):
        for x in (x0, x1 - .5):
            slab(m, x - .12, y - .12, x + .12, y + .12, 0, h, '#56707a', 'plain', 'nsew')
        solid(m, x0 - .12, y - .12, x1, y + .12, 0, h)
        if i == 6:
            break
        for f, z in enumerate((.5, 3.4, 6.2)):
            m.quad('plain', (x0, y, z), (x0, y + 4.9, z), (x0, y + 4.9, z + .2), (x0, y, z + .2), colour='#d98a3c', role=NOCOL)
            if (i * 3 + f * 5) % 7 == 0:
                continue
            c = colours[(i + f * 2) % 5]
            cx, cy = x0 + 4.2, y + 2.5
            ring = [(cx - 4.4, cy), (cx - 2.4, cy - 1.05), (cx + 3.4, cy - 1.1), (cx + 3.4, cy + 1.1), (cx - 2.4, cy + 1.05)]
            for a, b in zip(ring, ring[1:] + ring[:1]):
                fa, fb = ((cx + (q[0] - cx) * .85, cy + (q[1] - cy) * .4) for q in (a, b))
                m.quad('plain', (*fa, z + .3), (*fb, z + .3), (*b, z + 1.4), (*a, z + 1.4), colour=c, role=NOCOL)
            m.poly('plain', Polygon(ring), z + 1.38, '#e9ddc6', NOCOL)
            m.quad('plain', (cx - 1.2, cy - .9, z + 1.4), (cx - 1.2, cy + .9, z + 1.4), (cx - .6, cy + .7, z + 2.0), (cx - .6, cy - .7, z + 2.0), colour='#2d4353', role=NOCOL)
    slab(m, 5, -38, 14, -30, 0, 4.4, '#d9c9a8', 'sh_boards', grade=(.75, 1))       # paint shop
    solid(m, 5, -38, 14, -30, 0, 4.4)
    m.wall('sh_panes', (4.97, -31), (4.97, -37), .1, 3.8, pane('roller'), '#c9d6d8', NOCOL)
    slab(m, 4.6, -38.4, 14.4, -29.6, 4.4, 4.7, '#8a4b3c', 'sh_concrete', 'nsewtb')
    for x, y in ((3.4, -26), (3.4, -23.4), (13.6, -24)):
        slab(m, x - .6, y - .5, x + .6, y + .5, .05, 1.1, '#5f7f63', 'plain')
    return m


def boathouse():
    """An old timber boathouse on piles in the corner of the basin, 17 x 22 m:
    slips below, the rowing club's room and balcony above. z 0 is the water."""
    m = Mesh()
    red, white, top = '#b5523f', '#f4efe2', 6.15
    w, d = 8.5, 11.0
    for x in (-w, -w / 3, w / 3, w):
        for y in np.linspace(-d, d, 5):
            m.tube('sh_boards', [(x, y, -7), (x, y, top - .2)], .22, 5, '#7d6549', caps=False)
    for x in (-w, w):                                       # boarded sides over the slips
        m.quad('sh_boards', *((x, y, z) for y, z in ([(-d, 1.0), (d, 1.0), (d, top), (-d, top)] if x > 0 else [(d, 1.0), (-d, 1.0), (-d, top), (d, top)])),
               colour=red, role=NOCOL, grade=(.6, 1))
        solid(m, x - .1, -d, x + .1, d, -2, top)
    m.wall('sh_boards', (w, d), (-w, d), .6, top, colour=shade(red, .6), role=NOCOL)
    m.wall('sh_boards', (-w, d - .2), (w, d - .2), .6, top, colour=shade(red, .35), role=NOCOL)
    for x0 in (-w, -w / 3, w / 3):                          # trim over the three openings, white like the windows
        x1 = x0 + w * 2 / 3
        slab(m, x0, -d - .1, x1, -d + .1, top - 1.1, top, white, 'sh_boards', 'nsb')
        m.quad('sh_boards', (x0 + .1, -d - .06, 2.6), (x0 + .5, -d - .06, 2.6), (x0 + 1.5, -d - .06, top - 1.1), (x0 + .1, -d - .06, top - 1.1), colour=white, role=NOCOL)
        m.quad('sh_boards', (x1 - .5, -d - .06, 2.6), (x1 - .1, -d - .06, 2.6), (x1 - .1, -d - .06, top - 1.1), (x1 - 1.5, -d - .06, top - 1.1), colour=white, role=NOCOL)
    pontoon(m, -w + .3, d - 5.0, w - .3, d - .3)
    slab(m, -w - .1, -d - 2.4, w + .1, d, top - .3, top, '#c9a67c', 'sh_boards', 'nsewtb')
    solid(m, -w - .1, -d - 2.4, w + .1, d, top - .3, top)
    room = [(top + .7, top + 2.5, [(3.0, 3.2, 'french'), (8.5, 4.4, 'french'), (14.0, 3.2, 'french')])]
    side = [(top + .9, top + 2.3, spaced(2 * d, 6, 1.4, 'sash', 1))]
    shell(m, -w, -d, w, d, top, top + 3.4, room, [(top + .9, top + 2.3, [(3, 1.6, 'sash'), (14, 1.6, 'sash')])], side, side, red, 'sh_boards', base=-9)
    door(m, 0, d, top, 1.8, 'glassdoor', white, 2.5, back=True)
    r = Mesh()                                              # a steep roof, its gable to the water
    pitched_roof(r, -d, -w, d, w, 0, 4.2, .9, '#6f8a92', False, red)
    m.add(r, (0, 0, top + 3.4), 90)
    m.wall('sh_panes', (-1.3, -d - .06), (1.3, -d - .06), top + 4.0, top + 5.8, pane('deco'), role=NOCOL)
    railing(m, [(-w, -d), (-w, -d - 2.3), (w, -d - 2.3), (w, -d)], top, 'rail', white)
    for x in (-w, w):
        for y in np.linspace(-d + 1, d - 1, 6):
            slab(m, x - .08, y - .1, x + .08, y + .1, 1, top + 3.4, white, 'plain', 'ew')
    slab(m, -.9, -.9, .9, .9, top + 7.0, top + 9.0, white, 'sh_boards')              # clock lantern
    pitched_roof(m, -.9, -.9, .9, .9, top + 9.0, 1.4, .4, '#6f8a92')
    m.tube('plain', [(0, 0, top + 10.2), (0, 0, top + 12)], .05, 4, white, caps=False)
    m.wall('sh_murals', (2.0, d + .04), (-2.0, d + .04), top + 3.6, top + 5.4, (.004, .10, .496, .32), role=NOCOL)
    for k in range(4):                                      # oars and boards along the balcony
        board_at(m, -6 + k * .6, -d - .12, top + .02, 0, -4, 2.3, *BOARDS[k + 1])
    slab(m, -1.8, d, 1.8, d + 2.0, top - .3, top + .02, '#c9a67c', 'sh_boards')       # bridge to the quay
    solid(m, -1.8, d, 1.8, d + 2.0, top - .3, top + .02)
    return m


def quay_shop(r, k):
    """A small pavilion on the north quay, 11 x 4.8 m, open to the water (-y)
    and to the street."""
    m = Mesh()
    w, d, h = 11.0, 4.8, 3.5
    wall, trim = ('#f4efe2', '#a9cede', '#f0b9a0', '#b4dbc8')[k % 4], ('#24577a', '#f5efe0', '#2f7f86', '#d8664d')[k % 4]
    goods, name = (('cafe', 'cafe'), ('surfshop', 'bikes'), ('bar', 'tacos'), ('boutique', 'books'))[k % 4]
    foot(m, w, d)
    shell(m, -w / 2, 0, w / 2, d, 0, h, [(.6, 2.6, [(2.9, 4.6, goods), (8.4, 3.6, goods)])], [(.7, 2.6, [(2.6, 3.4, goods), (7.6, 4.6, goods)])],
          [(1.0, 2.4, [(d / 2, 1.8, 'slider')])], [(1.0, 2.4, [(d / 2, 1.8, 'slider')])], wall, 'sh_boards')
    door(m, .6, 0, 0, 1.2, 'glassdoor', trim, 2.4)
    door(m, .1, d, 0, 1.2, 'glassdoor', trim, 2.4, back=True)
    awning(m, -w / 2 + .1, w / 2 - .1, 0, 3.3, 1.7, k % 6, .5)
    back = Mesh()
    awning(back, -w / 2 + .1, w / 2 - .1, 0, 3.3, 1.1, k % 6, .4)
    sign(back, name, 0, -.02, 3.42, 5.4)
    m.add(back, (0, d, 0), 180)
    pitched_roof(m, -w / 2, 0, w / 2, d, h, 1.5, .5, ('#6f8a92', '#c06a4c')[k % 2], True, wall)
    slab(m, -2.9, -.14, 2.9, .1, 3.4, 4.5, trim, 'sh_boards')
    sign(m, name, 0, -.14, 3.42, 5.4)
    for x in (-4.6, 4.6):
        slab(m, x - .5, -.9, x + .5, -.2, 0, .6, '#c06a4c', 'sh_concrete', grade=(.7, 1))
        slab(m, x - .42, -.82, x + .42, -.28, .5, 1.1, '#b9cf86', 'sh_leaf')
        solid(m, x - .5, -.9, x + .5, -.2, 0, .9)
    return m


def quay_face(top):
    """What hangs on the basin's bare walls, in world metres: weed at the water
    line, timber walings, tyres, drains with their stains, and the long
    painting that the boats look at. top: the quay's height."""
    m = Mesh()
    x0, y0, x1, y1 = plan.MARINA
    for a, b in (((x0, y0), (x0, y1)), ((x0, y1), (x1, y1)), ((x1, y1), (x1, y0))):
        a, b = np.array(a, float), np.array(b, float)
        length = np.linalg.norm(b - a)
        t = (b - a) / length
        out = np.array([t[1], -t[0]])

        def face(u0, u1, z0, z1, off, mat, uv, colour, role=NOCOL, grade=None):
            p, q = a + t * u0 + out * off, a + t * u1 + out * off
            m.wall(mat, p, q, z0, z1, uv, colour, role, grade)
        # weed: a ragged dark band that fades into the concrete
        n = int(length / 2.2)
        rag = .75 + .75 * plan.fbm(np.arange(n + 1) * 2.2 + a[0], np.zeros(n + 1) + a[1], 5, 3, 2)
        for k in range(n):
            p, q = (a + t * length * j / n + out * .035 for j in (k, k + 1))
            dark, pale = rgb('#3d4a30'), rgb('#86836a')
            m.tris('sh_concrete', [(*p, -.6), (*q, -.6), (*q, rag[k + 1]), (*p, -.6), (*q, rag[k + 1]), (*p, rag[k])],
                   [(k, .4), (k + 1, .4), (k + 1, 0), (k, .4), (k + 1, 0), (k, 0)], [dark, dark, pale, dark, pale, pale], NOCOL)
        for z in (1.75, top - .95):                         # walings, in lengths between the fenders
            for u in np.arange(9, length - 5, 14):
                u0, u1 = u + .5, min(u + 13.5, length - .4)
                c = a + t * (u0 + u1) / 2 + out * .09
                m.box('sh_boards', (*c, z), (u1 - u0, .18, .26), math.degrees(math.atan2(t[1], t[0])), '#8a6f52', NOCOL, faces='sewtb')
        for k, u in enumerate(np.arange(12.5, length - 6, 7)):      # tyres on ropes
            if k % 2:
                continue
            c, z, ring = a + t * u, 1.35, []
            for j in range(9):
                q = j * math.tau / 8
                ring.append([(*(c + t * r * math.cos(q) + out * o), z + r * math.sin(q)) for r, o in ((.5, .04), (.5, .3), (.24, .3), (.24, .06))])
            for p, q in zip(ring, ring[1:]):
                for i, dark in enumerate(('#1d1e20', '#35363a', '#101113')):
                    m.quad('plain', p[i], q[i], q[i + 1], p[i + 1], colour=dark, role=NOCOL)
            face(u - .02, u + .02, 1.8, top, .2, 'plain', None, '#c9b48c')
        for u in np.arange(23, length - 8, 35):             # drains
            z = top - 1.5
            face(u - .5, u + .5, .5, z, .03, 'sh_concrete', None, '#6d5a44', grade=(1.5, .75))
            p = a + t * u
            m.tube('plain', [(*(p - out * .1), z + .1), (*(p + out * .35), z + .1)], .24, 7, '#6b6f6c')
            face(u - .17, u + .17, z - .08, z + .28, .36, 'plain', None, '#1c1d1e')
    # the painting on the north wall: waves that run on, with pictures between them
    x, low, high = 59.5, .95, top - .45
    tall = high - low
    left, bottom, right, _ = mural('sunset')
    waves = bottom + .235
    for k, name in enumerate(('waves', 'pelican', 'waves', 'sunset', 'waves', 'letters', 'waves')):
        wide = tall * 2.1 if name == 'waves' else tall
        uv = mural(name) if name != 'waves' else (left, bottom, right, waves) if k % 4 else (right, bottom, left, waves)
        m.wall('sh_murals', (x, y1 - .05), (x + wide, y1 - .05), low, high, uv, role=NOCOL, grade=(.8, 1))
        x += wide
    for z in (low - .08, high):
        slab(m, 59.4, y1 - .1, x + .1, y1, z, z + .1, '#f4efe2', 'plain', 'sewtb')
    return m


FLOATS = [('#d97a5b', '#f6efdf', '#5d8a93'), ('#4f8f96', '#f6efdf', '#c06a4c'), ('#ecc46a', '#fbf7ec', '#6f8a92'), ('#c9d8c6', '#d8664d', '#8a5a4a')]


def floating_home(k):
    """A house on a barge, 9.4 x 6 m. Its porch and door face -x, where the
    jetty is; two floors or one with a roof terrace. z 0 is the water."""
    m = Mesh()
    wall, trim, roof = FLOATS[k % 4]
    x0, x1, half, deck_z = -4.7, 4.7, 3.0, JETTY + .05
    slab(m, x0, -half, x1, half, -.5, deck_z - .12, '#6b6257', 'sh_concrete', 'nsew', grade=(.5, 1))
    slab(m, x0, -half, x1, half, deck_z - .12, deck_z, '#cdb08a', 'sh_boards', 'nsewt')
    solid(m, x0, -half, x1, half, -.6, deck_z)
    a, b, w, h = -2.9, 4.1, 2.3, deck_z + 2.8               # the ground floor
    g = Mesh()                                              # built with its front to -y, then turned
    side = [(deck_z + .8, deck_z + 2.1, [(1.7, 1.5, 'slider'), (5.0, 1.5, 'sash')])]
    shell(g, -w, a, w, b, deck_z, h, [(deck_z + .8, deck_z + 2.1, [(3.35, 1.3, 'lit')])], [(deck_z + .8, deck_z + 2.1, [(2.3, 2.6, 'slider')])],
          side, side, wall, 'sh_boards', deck_z - 1)
    door(g, -.9, a, deck_z, 1.0, 'door', trim, 2.1)
    slab(g, -w - .15, a - 1.5, w + .15, a, h - .16, h, trim, 'sh_boards', 'nsewtb')              # porch roof on two posts
    for x in (-w, w):
        slab(g, x - .06, a - 1.4, x + .06, a - 1.28, deck_z, h - .16, trim, 'plain', 'nsew')
    if k % 2:                                               # a cabin upstairs behind a balcony
        up = [(h + .8, h + 1.9, [(2.0, 1.2, 'sash')])]
        shell(g, -w, a + 2.2, w, b, h, h + 2.4, [(h + .1, h + 2.1, [(w, 2.4, 'french')])], up, up, up, trim if k == 1 else wall, 'sh_boards', deck_z - 1)
        pitched_roof(g, -w, a + 2.2, w, b, h + 2.4, 1.3, .4, roof, k == 1, wall)
        slab(g, -w, a, w, a + 2.2, h, h + .06, '#cdb08a', 'sh_boards', 't')
        railing(g, [(-w, a + 2.2), (-w, a - 1.4), (w, a - 1.4), (w, a + 2.2)], h, 'rail', trim, .9)
    else:                                                   # a sun deck with a hut and a cloth
        slab(g, -w - .1, a, w + .1, b + .1, h, h + .12, '#cdb08a', 'sh_boards', 'nsewt')
        railing(g, [(-w, b), (-w, a - 1.4), (w, a - 1.4), (w, b), (-w, b)], h + .1, 'rail', trim, .9)
        for x in (-1.6, 1.6):
            for y in (a + 1.0, a + 4.4):
                slab(g, x - .04, y - .04, x + .04, y + .04, h, h + 2.3, trim, 'plain', 'nsew')
        g.quad('sh_cloth', (-1.8, a + .8, h + 2.2), (1.8, a + .8, h + 2.2), (1.8, a + 4.6, h + 2.45), (-1.8, a + 4.6, h + 2.45), (.01, .02, .12, .3), role=NOCOL)
        slab(g, -1.0, a + 2.0, 1.0, a + 2.8, h + .1, h + .5, '#f1e2c2', 'plain')
    m.add(g, turn=-90)
    for y in (-half + .35, half - .35):                     # flower boxes along both sides
        slab(m, -1.5, y - .22, 2.8, y + .22, deck_z, deck_z + .4, roof, 'sh_boards')
        slab(m, -1.4, y - .18, 2.7, y + .18, deck_z + .3, deck_z + .75, '#b9cf86', 'sh_leaf')
    for x in (-3.4, 0, 3.4):                                # tyres along the hull
        for y, e in ((-half - .02, 1), (half + .02, -1)):
            m.wall('plain', (x - .3 * e, y - .08 * e), (x + .3 * e, y - .08 * e), -.1, .5, colour='#222326', role=NOCOL)
    return m


def build_marina(town):
    world = town.world
    r = np.random.default_rng(501)
    x0, y0, x1, y1 = plan.MARINA
    group = f'{GROUP}/Marina'
    boat_models(world)
    quay = land(x0 + 60, y1 + 4)

    def boat(name, x, y, turn):
        world.place(f'sh_boat_{name}', (x, y, 0), turn, group)
    fleet = ['cruiser', 'sail', 'runabout', 'sail', 'fisher', 'cruiser', 'sail', 'runabout', 'cruiser', 'sail', 'sail', 'fisher', 'runabout',
             'cruiser', 'sail', 'cruiser']
    # two jetties; each has its landing under the north quay and a gangway down to it
    k = 0
    for j, (jx, length) in enumerate(((52, 74), (118, 62))):
        top = y1 - 5.5
        town.put('jetty', jetty(length), jx, top, 0, 'Marina', z=0)
        landing = Mesh()
        pontoon(landing, -1.4, -.2, 10, 3.6)
        town.put('landing', landing, jx, top, 0, 'Marina', z=0, light=world.light('#ffe2b0', 2, 10, (0, -8, 3)))
        town.put('gangway', gangway(quay - JETTY - .02), jx + 8 + 21, y1 - 2.4, 180, 'Marina', z=quay)
        bridge = Mesh()                                     # from the quay's edge onto the gangway
        slab(bridge, -1.6, -3.4, 1.6, .3, -.25, .04, '#c2a57f', 'sh_boards', 'nsewtb')
        solid(bridge, -1.6, -3.4, 1.6, .3, -.25, .04)
        railing(bridge, [(1.6, .2), (1.6, -3.35), (-1.6, -3.35)], .04, 'rail', '#dfe3e0')
        town.put('gangway_head', bridge, jx + 8 + 21 + 1.5, y1, 0, 'Marina', z=quay)
        for f in range(int((length - 6) / 11)):
            for s in (-1, 1):
                name = fleet[k % 16]
                k += 1
                if (f * 2 + (s > 0) + j) % 7 == 5:          # a few free berths
                    continue
                y = top - 6 - f * 11 - 5.5 + r.uniform(-1.4, 1.4)
                boat(name, jx + s * 7.6, y, (0 if s > 0 else 180) + r.uniform(-2, 2) + (180 if r.random() < .3 else 0))
    # a third jetty in the lee of the yard, reached along a walkway: small boats, then the floating homes
    top = y1 - 5.5
    town.put('jetty', jetty(62), 156, top, 0, 'Marina', z=0)
    walkway = Mesh()
    pontoon(walkway, 119.4, top - 1.9, 154.6, top - .1)
    town.put('jetty_walkway', walkway, 0, 0, 0, 'Marina', z=0)
    for f, (left, right) in enumerate((('runabout', 'sail'), ('cruiser', 'fisher'), ('sail', 'cruiser'))):
        for side, name in ((-1, left), (1, right)):
            boat(name, 156 + side * 7.6, top - 11.5 - f * 11 + r.uniform(-1, 1), (0 if side > 0 else 180) + r.uniform(-2, 2))
    for k in range(4):
        side, y = (-1, 1)[k % 2], top - 6 - (3 + k // 2) * 11 - 5.5
        hx = 156 + side * 6.35
        town.put('floating_home', floating_home(k), hx, y, 0 if side > 0 else 180, 'Marina', rect(hx, y, 0, 9.4, 3, -3), FLOATS[k][0], z=0,
                 light=world.light('#ffd49a', .8, 9, (-4.2, 0, 2.9)))
        world.markers[f'home.float_{k + 1}'] = (156 + side * 2.3, y, JETTY + .05, 270.0 if side < 0 else 90.0)
        world.prop('sh_table1', hx - side * 4.0, y + side * 1.7, JETTY + .05, k * 40, .8)
    town.put('quay_face', quay_face(quay), 0, 0, 0, 'Marina', z=0)
    town.put('boathouse', boathouse(), 20, -573.2, 0, 'Marina', box(11.5, -584, 28.5, -562), '#b5523f', z=0, light=world.light('#ffd9a0', 3, 12, (0, -12, 8)))
    boat('runabout', 17.2, -579, 90), boat('runabout', 23, -578, 90)
    for k, x in enumerate((64, 112, 170)):
        town.put('quay_shop', quay_shop(r, k), x, -555.4, 0, 'Marina', rect(x, -555.4, 0, 11, 4.8), '#d9c3a0', light=world.light('#ffd9a0', 2, 10, (0, -1.5, 2.8)))
        town.props(f'sh_table{k}', x, -555.4, 0, [(-4.2, -2.6, 10), (-1.6, -2.9, 40), (3.0, -2.6, 70)])
    for k, (x, y) in enumerate(((36, -646), (88, -652), (100, -640), (140, -650))):     # boats at anchor in the mouth
        boat(('sail', 'runabout', 'sail', 'cruiser')[k], x, y, 60 + k * 37)
    boat('yacht', x1 - 5, -590, 90)
    boat('yacht', x0 + 5, -622, 90)
    # quayside
    office = local(-20, -580, 90, 0, 0)
    town.put('harbour_office', harbour_office(r), *office, 90, 'Marina', rect(*office, 90, 15, 9), '#e8dcc0', light=world.light('#ffe2b0', 2, 10, (0, -3, 3)))
    gx, gy = -11, -640
    town.put('gilded_gull', seafood_house(r), gx, gy, 0, 'Marina', rect(gx, gy, 0, 19, 13), '#d97a5b', z=6.15, light=world.light('#ffc98a', 3, 12, (0, -4, 3)))
    town.props('sh_table0', gx, gy, 0, [(-9, -4, 10, .12), (-5, -4.4, 50, .12), (5, -4.4, 20, .12), (9, -4, 70, .12), (11.2, 2, 30, .12),
                                        (11.2, 7, 0, .12), (-11.2, 3, 12, .12), (-11.2, 9, 60, .12)], z=6.15)
    town.put('boat_yard', boat_yard(), 203, -606, 0, 'Marina', box(207, -598, 217.5, -568), '#a9bcc0', z=land(203, -606))
    base = land(203, -606) + .05
    for name, x, y, turn in (('fisher', 201, -606, 0), ('sail', 200, -622, 5), ('cruiser', 199, -631, -4)):
        cradle = Mesh()
        for q in (-2.6, 2.2):
            slab(cradle, q - .15, -1.5, q + .15, 1.5, 0, .5, '#b98a5e', 'sh_boards')
            for s in (-1, 1):
                cradle.tube('plain', [(q, s * 1.7, 0), (q, s * 1.2, 1.4)], .07, 4, '#d98a3c')
        town.put('cradle', cradle, x, y, turn, 'Marina', z=base)
        world.place(f'sh_boat_{name}', (x, y, base + (1.7 if name == 'fisher' else 1.05)), turn, group)
    for x in np.arange(24, 180, 17):                        # benches and lamps on the north quay
        world.prop('sh_lamp', x, y1 + 1.6, quay, 0)
        world.prop('sh_bench', x + 7, y1 + 1.9, quay, 180)
    for y in np.arange(-655, -565, 18):
        if y > -622:
            world.prop('sh_lamp', x0 - 1.4, y, land(x0 - 1.4, y), 90)
    world.markers['marina.office'] = (-24.5 + 7, -580, land(-18, -580), 270.0)
    world.markers['marina.jetty'] = (52, y1 - 30, JETTY, 180.0)
    world.cameras['floating_homes'] = ('156 -598 =2.4 156 -625 =2', 16)
    world.markers['marina.yard'] = (192, -606, base, 90.0)


# --- Gull Point ----------------------------------------------------------------------------

def surf_van(k):
    """A round-nosed camper with a pop-up roof, its nose to +x and the awning side to -y."""
    m = Mesh()
    body, band = [('#e98a4e', '#f7f1e3'), ('#5fb0ad', '#f7f1e3'), ('#f0c659', '#b5523f'), ('#a9cede', '#f7f1e3')][k % 4]
    side = [(-2.3, .45), (2.1, .45), (2.4, 1.1), (1.95, 1.95), (-2.15, 1.95), (-2.35, 1.2)]
    glass = [(-1.95, -.75), (-.6, .55), (.72, 1.7)]
    for e in (-1, 1):
        flat = np.array([(x, e * .95 * (1 if z < 1.5 else .92), z) for x, z in side])
        for i in range(1, 5):
            tri = flat[[0, i, i + 1]] if e < 0 else flat[[0, i + 1, i]]
            m.tris('plain', tri, np.zeros((3, 2)), band, NOCOL)
        a, b = (((-2.3, -.97), (2.36, -.97)), ((2.36, .97), (-2.3, .97)))[e > 0]
        m.wall('plain', a, b, .45, 1.12, colour=body, role=NOCOL, grade=(.7, 1))
        for u0, u1 in glass:
            a, b = ((u0, -.95), (u1, -.95)) if e < 0 else ((u1, .95), (u0, .95))
            m.wall('plain', a, b, 1.22, 1.78, colour='#263a46', role=NOCOL)
        for x in (-1.5, 1.5):
            m.tube('plain', [(x, e * .78, .36), (x, e * 1.0, .36)], .36, 9, '#222427')
            m.tube('plain', [(x, e * 1.0, .36), (x, e * 1.02, .36)], .2, 7, '#e6e6e0')
    for (xa, za), (xb, zb) in zip(side[1:], side[2:] + side[:1]):
        ka, kb = (.95 if z < 1.5 else .874 for z in (za, zb))
        m.quad('plain', (xa, -ka, za), (xa, ka, za), (xb, kb, zb), (xb, -kb, zb), colour=body if za < 1.15 and xa > 0 else band, role=NOCOL)
    m.quad('plain', (2.36, -.78, 1.24), (2.36, .78, 1.24), (2.05, .72, 1.86), (2.05, -.72, 1.86), colour='#263a46', role=NOCOL)
    for y in (-.68, .68):
        slab(m, 2.2, y - .13, 2.36, y + .13, .72, .98, '#fff3cf', 'plain', 'new')
    m.quad('sh_cloth', (-1.8, -.7, 1.96), (1.3, -.7, 1.96), (1.3, -.7, 2.2), (-1.8, -.7, 2.75), (.01, .02, .3, .3), role=NOCOL)
    m.quad('sh_cloth', (1.3, .7, 1.96), (-1.8, .7, 1.96), (-1.8, .7, 2.75), (1.3, .7, 2.2), (.01, .02, .3, .3), role=NOCOL)
    m.quad('plain', (-1.8, .7, 1.96), (-1.8, -.7, 1.96), (-1.8, -.7, 2.75), (-1.8, .7, 2.75), colour='#d8cbb0', role=NOCOL)
    m.quad('plain', (-1.9, -.78, 2.76), (1.4, -.78, 2.2), (1.4, .78, 2.2), (-1.9, .78, 2.76), colour=band, role=NOCOL)
    if k % 2 == 0:                                          # an awning on two poles, a rug below it
        m.quad('sh_cloth', (-1.7, -3.2, 2.0), (1.1, -3.2, 2.0), (1.1, -.9, 2.2), (-1.7, -.9, 2.2), (k / 8 + .01, .02, k / 8 + .115, .5), role=NOCOL)
        m.quad('plain', (-1.7, -.9, 2.18), (1.1, -.9, 2.18), (1.1, -3.2, 1.98), (-1.7, -3.2, 1.98), colour='#9a8c74', role=NOCOL)
        for x in (-1.65, 1.05):
            slab(m, x - .025, -3.2, x + .025, -3.15, 0, 2.0, '#e6e0d0', 'plain', 'nsew')
        m.quad('sh_cloth', (-1.5, -3.0, .03), (.9, -3.0, .03), (.9, -1.2, .03), (-1.5, -1.2, .03), (.51, .02, .615, .6), role=NOCOL)
    solid(m, -2.3, -.95, 2.35, .95, 0, 2.0)
    return m


def build_gull_point(town):
    """A gravel terrace on the bluff north of the beach, level with Ocean Drive:
    vans, picnic tables, a fire and the whole bay under a string of lamps."""
    world, group = town.world, 'Gull Point'
    x0, x1, y0, y1 = -816.0, -789.0, 312.0, 382.0         # open to the road north of the promenade's wall
    ox, oy = -800.0, 346.0
    base = land(-789, oy)
    ys = np.arange(y0, y1 + 1, 7)
    level = plan.height(np.full(len(ys), -789.0), ys) + KERB - base

    def z(x, y):
        return np.interp(np.asarray(y) + oy, ys, level)
    m = Mesh()
    a, b, c, d = x0 - ox, x1 - ox, y0 - oy, y1 - oy
    line = COAST.buffer(10.4)                               # up to the pavement's outer edge
    pad = shapely.affinity.translate(box(x0, y0, -770, y1).difference(line), -ox, -oy)
    pad = max(shapely.get_parts(pad), key=lambda g: g.area if g.bounds[0] < b else 0)

    def ruts(x, y):                                         # wheels keep one lane bare, its sides stay darker
        lane = np.exp(-((x - 1.5) / 2.6) ** 2)
        return (.62 + .5 * plan.fbm(x, y, 9, 4, 3)) * (1 + .22 * lane)
    m.poly('sh_concrete', pad, z, '#cdb893', cell=3.5, tint=ruts)
    for ya, yb in zip(ys - oy, ys[1:] - oy):                # the wall that holds it, on the sea side
        q = [(a, yb), (a, ya)]
        m.quad('sh_concrete', (*q[0], float(z(0, yb)) - 9), (*q[1], float(z(0, ya)) - 9), (*q[1], float(z(0, ya))), (*q[0], float(z(0, yb))), colour='#a89a84', grade=(.55, 1))
        for h in (.45, .95):                                # a ranch rail along the edge
            m.quad('sh_boards', (a + .3, yb, float(z(0, yb)) + h), (a + .3, ya, float(z(0, ya)) + h), (a + .3, ya, float(z(0, ya)) + h + .14), (a + .3, yb, float(z(0, yb)) + h + .14), colour='#b8966e', role=NOCOL)
            m.quad('sh_boards', (a + .24, ya, float(z(0, ya)) + h), (a + .24 + .12, yb, float(z(0, yb)) + h), (a + .36, yb, float(z(0, yb)) + h + .14), (a + .36, ya, float(z(0, ya)) + h + .14), colour='#c9a67c', role=NOCOL)
        slab(m, a + .22, ya - .1, a + .42, ya + .1, float(z(0, ya)) - .3, float(z(0, ya)) + 1.2, '#a5855f', 'sh_boards')
        solid(m, a + .2, ya, a + .4, yb, min(z(0, ya), z(0, yb)), max(z(0, ya), z(0, yb)) + 1.1)
    for y, e in ((c, 0), (d, 1)):                           # end walls
        ends = [(a, y), (b + 4, y)][::-1 if e else 1]
        m.wall('sh_concrete', *ends, float(z(0, y)) - 9, float(z(0, y)), colour='#a89a84', grade=(.55, 1))
        slab(m, a + .2, y - .12 + .3 * (.5 - e), b, y + .12 + .3 * (.5 - e), float(z(0, y)) - .1, float(z(0, y)) + .55, '#b8966e', 'sh_boards')
    # lamps on a wire down the middle
    posts = [(-4.0 + 5 * (k % 2), y) for k, y in enumerate(np.linspace(c + 9, d - 9, 5))]
    for x, y in posts:
        h = float(z(0, y))
        m.tube('sh_boards', [(x, y, h - .3), (x, y, h + 4.4)], (.1, .07), 5, '#8a6f52')
        solid(m, x - .1, y - .1, x + .1, y + .1, h, h + 3)
    for (xa, ya), (xb, yb) in zip(posts, posts[1:]):
        ha, hb = float(z(0, ya)) + 4.3, float(z(0, yb)) + 4.3
        wire = [(xa + (xb - xa) * t, ya + (yb - ya) * t, ha + (hb - ha) * t - 3.0 * t * (1 - t)) for t in np.linspace(0, 1, 7)]
        for p, q in zip(wire, wire[1:]):
            m.quad('plain', p, q, (*q[:2], q[2] + .03), (*p[:2], p[2] + .03), colour='#2b2b2b', role=NOCOL)
            m.quad('plain', (*q[:2], q[2] + .03), (*p[:2], p[2] + .03), p, q, colour='#2b2b2b', role=NOCOL)
            m.box('plain', (*q[:2], q[2] - .16), (.13, .13, .17), 45, '#ffe9b0', NOCOL, faces='nsewb')
    # the board at the way in
    h, entry = float(z(0, d - 10)), d - 10
    for y in (entry - 2.5, entry + 2.5):
        slab(m, b - 1.6, y - .12, b - 1.36, y + .12, h - .5, h + 3.4, '#8a6f52', 'sh_boards')
    for turn, x in ((90, b - 1.34), (-90, b - 1.62)):
        g = Mesh()
        g.wall('sh_murals', (-2.4, 0), (2.4, 0), 1.5, 3.3, (.504, .004 + .492 * .18, .996, .004 + .492 * .55), role=NOCOL)
        m.add(g, (x, entry, h), turn)
    town.put('gull_point', m, ox, oy, 0, group, z=base, light=world.light('#ffd9a0', 1, 12, (-2, 0, 4)))
    world.footprints.append((box(x0, y0, x1, y1), '#d9cba8'))

    def at(x, y):
        return x + ox, y + oy, base + float(z(0, y))
    for k, (y, turn) in enumerate(((c + 15, 172), (c + 23, 184), (c + 38, 177), (c + 56, 190))):
        world.model(f'sh_van_{k + 1}', faded(surf_van(k)))
        world.place(f'sh_van_{k + 1}', at(a + 4.2, y), turn, f'{GROUP}/{group}', light=world.light('#ffcf95', 1, 7, (0, -2, 1.9)) if k == 2 else None)
    for name, x, y, turn in (('sh_picnic', -3, c + 13, 10), ('sh_picnic', -2, c + 45, 80), ('sh_fire', -7, c + 31, 0), ('sh_boards', a + 3, c + 29.5, 90), ('sh_boards', a + 2.6, d - 7, 80),
                             ('sh_lounger', a + 2.6, c + 47, 90), ('sh_lounger', a + 2.6, c + 49, 95), ('sh_bench', a + 1.6, c + 7, 90), ('sh_bench', a + 1.6, d - 3.5, 90),
                             ('sh_kayaks', b - 5, d - 5, 20), ('sh_bins', b - 2, c + 12, 90), ('sh_flowers', b - 1.4, entry - 1.6, 0), ('sh_agave', b - 1.4, entry + 1.8, 0),
                             ('sh_palm1', b - 3, c + 24, 0), ('sh_palm2', b - 3.5, c + 48, 60), ('sh_palm0', b - 2.6, c + 51, 160)):
        px, py, pz = at(x, y)
        world.prop(name, px, py, pz, turn)
    for k in range(12):                                     # beach grass where nobody drives
        px, py, pz = at(*((a + .9, c + 3 + k * 5.6) if k % 3 else (b - .7, c + 2 + k * 4)))
        world.prop('sh_dune', px, py, pz, k * 50, .9)
    world.cameras['gull_point'] = ('-793 322 2.2 -812 360 1.5', 18)
    x, y, h = at(0, c + 32)
    world.markers['shore.gullpoint'] = (x, y, h, 270.0)


# --- Streets ----------------------------------------------------------------------------------

def shore_area():
    """The blocks this file builds on: Palm Shore, and what is left between it,
    the freeway and Midtown up to y = 330. The beach is not in it."""
    beach = Polygon([*(coast(s, 0)[:2] for s in np.linspace(0, COAST.length, 80)), *(coast(s, 400)[:2] for s in (COAST.length, 900, 600, 300, 0))])
    region = unary_union([plan.DISTRICTS['Palm Shore'], Polygon([(-820, -640), (-60, -640), (-60, -282), (-352, -282), (-352, 330), (-820, 330)])])
    return region.intersection(plan.LAND).difference(unary_union([beach.buffer(0), plan.taken()])).buffer(-.3)


def build_streets(town):
    r = np.random.default_rng(2024)
    area, lanes = shore_area(), alley_lanes()
    shapes = [lane_shape(q, area) for q in lanes]
    parcels = Parcels(area.difference(unary_union(shapes)))
    world = town.world
    drive = road('Ocean Drive')

    def place(kind, mesh, plot, wall, group, light=None):
        x, y, turn, w, d, _ = plot
        town.put(kind, mesh, x, y, turn, group, rect(x, y, turn, w * .9, d * .9), wall, light=light)

    # one motel and one parade of shops first: they need the room
    for plot in parcels.walk(drive, -1, 655, 730, lambda s: (46, 52, 'motel')):
        mesh, wall, spots = motel(r, plot[3], plot[4])
        place('motel', mesh, plot, wall, 'Ocean Drive', world.light('#ff9fb0', 4, 12, (plot[3] / 2 - 6, 0, 6)))
        for name, at in spots.items():
            town.props(name_of(name, r), *plot[:3], at)
        x, y = local(*plot[:3], 2, 10)
        world.markers['motel.lot'] = (x, y, land(x, y), 0.0)
        break
    for plot in parcels.walk(road('Third Street'), 1, 130, 262, lambda s: (40, 34, 'mall')):
        mesh, wall, spots = strip_mall(r, plot[3], plot[4])
        place('shops', mesh, plot, wall, 'Third Street', world.light('#ffe2b0', 3, 12, (0, plot[4] - 15, 3)))
        for name, at in spots.items():
            town.props(name_of(name, r), *plot[:3], at)
        break

    # Ocean Drive: hotels thick near the pier, cafes and shops, then flats
    names = iter(['surf', 'books', 'ink', 'burger', 'bikes', 'tacos', 'skate', 'ice', 'surf', 'laundry', 'bikes', 'tacos', 'ice', 'surf', 'books', 'burger'] * 3)
    blades = iter(['miramar', 'coralina', 'avalon', 'pelican', 'parador'] * 5)
    order = ['shop', 'flats', 'cafe', 'hotel', 'shop', 'shop', 'flats', 'hotel', 'cafe', 'flats', 'shop']
    turn_of = {'n': 0}
    ways = unary_union([plan.carriageways(), plan.pavements()])

    def front(s):
        k = turn_of['n']
        turn_of['n'] += 1
        kind = order[k % len(order)]
        if abs(s - PIER_AT) < 110:
            kind = ('hotel', 'shop', 'cafe', 'hotel', 'shop')[k % 5]
        if s > 1290:
            kind = ('flats', 'house', 'house')[k % 3]
        w, d = {'shop': (r.uniform(10, 14), 14), 'flats': (r.uniform(14, 18), 14), 'cafe': (r.uniform(12, 16), 14),
                'hotel': (r.uniform(19, 25), 18), 'house': (15.5, 25)}[kind]
        return w, d, kind
    for plot in parcels.walk(drive, -1, 34, 1420, front, 3.6):
        x, y, turn, w, d, kind = plot
        lamp = None
        extra = []
        floors = 1
        near = abs(COAST.project(Point(x, y)) - PIER_AT) < 200
        if kind == 'hotel' and w > 15:
            name = next(blades)
            floors = int(r.integers(3, 5))
            mesh, wall = hotel(r, w, d, floors, name)
            lamp = world.light(('#ff8fb0', '#7fe0e8')[turn_of['n'] % 2], 3, 12, (0, -1.5, 3.4)) if near else None
            extra = [(f'sh_table{q % 3}', (-w / 2 + 2.4 + q * (w - 4.8) / 3, 1.6, q * 40)) for q in (0, 3)]
        elif kind == 'cafe' and w > 9:
            mesh, wall = cafe(r, w, d, ('cafe', 'tacos', 'burger')[turn_of['n'] % 3])
            lamp = world.light('#ffcf95', 2, 10, (0, 1, 3)) if near else None
            extra = [(f'sh_table{q % 3}', (u, 1.0, q * 37)) for q, u in enumerate((-w / 2 + 1.8, -w / 4 - .4, w / 4 + .4, w / 2 - 1.8))]
        elif kind == 'house':
            mesh, wall, green = bungalow(r, w, d)
            extra = [('sh_flowers', g) for g in green]
        elif kind == 'flats' and w > 10:
            floors = int(r.integers(3, 5))
            mesh, wall = flats(r, w, d, floors)
        else:
            kind = 'shop'
            floors = int(r.integers(1, 4))
            mesh, wall = shop(r, w, d, floors, next(names), ('surfshop', 'boutique')[turn_of['n'] % 2])
        if kind in ('hotel', 'shop'):
            for side in (-1, 1):
                if ways.contains(Point(local(x, y, turn, side * (w / 2 + 6), d / 2))):
                    corner_side(mesh, side, w, d, floors, turn_of['n'] + (side > 0))
        place(kind, mesh, plot, wall, 'Ocean Drive', lamp)
        for name, at in extra:
            town.props(name, x, y, turn, [at])

    # the streets behind: bungalows, courts and small modern houses
    streets = [('Second Avenue', 1), ('Second Avenue', -1), ('Pelican Street', 1), ('Pelican Street', -1), ('Coral Street', 1),
               ('Coral Street', -1), ('Lagoon Street', 1), ('Lagoon Street', -1), ('Dune Street', 1), ('Dune Street', -1),
               ('Plaza Street', 1), ('Plaza Street', -1), ('Third Street', 1), ('Third Street', -1), ('Pier Street', 1), ('Pier Street', -1),
               ('Heron Street', 1), ('Heron Street', -1), ('Market Street', 1), ('Market Street', -1), ('Linden Street', 1),
               ('Sunset Street', 1), ('Sunset Street', -1), ('Orchard Lane', 1), ('Orchard Lane', -1)]
    counter, empty = {'n': 0}, 0

    def back(s):
        counter['n'] += 1
        k = counter['n'] % 9
        if k == 4:
            return 28, 32, 'court'
        if k in (2, 7):
            return 13, 23, 'duplex'
        return r.uniform(15, 17), r.uniform(23, 26), 'bungalow'
    for name, side in streets:
        for plot in parcels.walk(road(name), side, 6, 5000, back, .3):
            x, y, turn, w, d, kind = plot
            if kind == 'court' and w > 23:
                mesh, wall, green = court(r, w, d)
            elif kind == 'duplex' or w < 12.3:
                kind = 'duplex'
                mesh, wall, green = duplex(r, w, d)
            else:
                kind = 'bungalow'
                mesh, wall, green = bungalow(r, w, d)
            if not seat(mesh, x, y, turn, w, d):
                empty += 1
                continue
            town.gather('houses', mesh, x, y, turn, name, rect(x, y, turn, w * .9, d * .9), wall)
            for g in green:
                town.props(('sh_flowers', 'sh_agave', 'sh_flowers', 'sh_agave', 'sh_palm2')[r.integers(5)], x, y, turn, [g])

    print(f'  Palm Shore: {empty} plots too steep to build on')

    # along the lanes behind them
    makers = [(lock_ups, 15, 6.5), (back_parking, 19, 13), (cottage, 10, 11), (pool_yard, 12, 12), (vegetable_plot, 11, 10), (lock_ups, 11, 6.5),
              (cottage, 11, 12), (pool_yard, 11, 13)]
    for lane, shape in zip(lanes, shapes):
        surface = lane_surface(shape)
        inside = max((g for g in shapely.get_parts(LineString(plan.curve(lane['points'], 5.0)[:, :2]).intersection(area))), key=lambda g: g.length)
        wires, spots = lane_wires(inside)
        town.put('alley', surface.add(wires), 0, 0, 0, 'Alleys', z=0)
        for x, y, z, turn, _ in spots:
            world.prop('sh_pole', x, y, z, turn)
            bx, by = local(x, y, turn, r.uniform(4, 10), r.choice([.1, -4.2]))
            world.prop('sh_bins', bx, by, land(bx, by) + .04, turn + r.choice([0, 180]))
        for side in (1, -1):
            for plot in parcels.walk(lane, side, 2, 5000, lambda s: (*makers[r.integers(len(makers))][1:], None), .3):
                x, y, turn, w, d, _ = plot
                fits = [q for q in makers if q[2] <= d and abs(q[1] - w) < 3] or [makers[4]]
                make = fits[r.integers(len(fits))][0]
                mesh, wall = make(r, w, d)
                if not seat(mesh, x, y, turn, w, d):
                    continue
                town.gather('back_lots', mesh, x, y, turn, 'Alleys', rect(x, y, turn, w, d) if make in (lock_ups, cottage) else None, wall, 7)
                if make is pool_yard:
                    town.props('sh_lounger', x, y, turn, [(-w / 2 + 1.4, 4 + k * 2.3, 90, .1) for k in range(2)])

    fill_yards(town, parcels, r)
    town.flush()

    # what is left inside the blocks: palms and bushes
    for piece in parcels.left(1.8):
        for _ in range(int(piece.area / 100) + 1):
            bx0, by0, bx1, by1 = piece.bounds
            x, y = r.uniform(bx0, bx1), r.uniform(by0, by1)
            if piece.contains(Point(x, y)):
                world.prop(('sh_palm0', 'sh_palm1', 'sh_palm2', 'sh_flowers', 'sh_agave')[r.integers(5)], x, y, plan.height(x, y) + .1,
                           r.uniform(0, 360), r.uniform(.8, 1.2))


def name_of(kind, r):
    return {'palm': f'sh_palm{r.integers(2)}', 'lounger': 'sh_lounger', 'table': f'sh_table{r.integers(3)}'}[kind]


def build(world):
    town = Town(world)
    make_props(world)
    build_pier(town)
    build_beach(town)
    build_marina(town)
    build_gull_point(town)
    build_streets(town)
