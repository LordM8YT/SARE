"""Textures of the named places: eight tiling ones and two atlases (signs, and
everything with a face: goods, pictures, screens, painted window glass)."""
import functools
import random

from PIL import ImageDraw, ImageFilter, ImageFont

from kit import *

INTER = '/usr/share/fonts/opentype/inter/'
FONTS = {'sans': ('Inter-Bold.otf', 'DejaVuSans-Bold.ttf'), 'black': ('InterDisplay-Black.otf', 'DejaVuSans-Bold.ttf'),
         'light': ('InterDisplay-Medium.otf', 'DejaVuSans.ttf'), 'serif': ('Caladea-Bold.ttf', 'DejaVuSerif-Bold.ttf'),
         'script': ('Caladea-BoldItalic.ttf', 'DejaVuSerif-Bold.ttf')}


@functools.lru_cache(None)
def font(kind, size):
    """The nicest installed font for a kind of sign, or DejaVu."""
    for name in FONTS[kind]:
        for path in (name, INTER + name):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                pass
    return ImageFont.load_default(size)


# --- Tiling textures -------------------------------------------------------------

def _stucco():
    n = 512
    a = 0.94 + 0.035 * (cloud(n, 4, 4, 3) - 0.5) + 0.07 * (cloud(n, 64, 3, 5) - 0.5)
    a = a - 0.08 * np.clip(cloud(n, 3, 5, 11) - 0.60, 0, 1)
    return image(a, '#fffcf6')


def _blocks(rows, cols, seed, joint, offset=0.5, vary=0.10, wobble=0.06, n=512):
    """Running-bond stones or bricks with darker joints, 0-1."""
    y, x = np.mgrid[0:n, 0:n] / n
    row = (y * rows).astype(int)
    u = (x * cols + (row % 2) * offset) % cols
    v = y * rows % 1
    tone = np.random.default_rng(seed).random((rows, cols))[row, u.astype(int)]
    edge = np.minimum(np.minimum(u % 1, 1 - u % 1) * n / cols, np.minimum(v, 1 - v) * n / rows)
    face = 1 - vary + 2 * vary * (tone - 0.5) + wobble * (cloud(n, 16, 4, seed + 1) - 0.5) * 2
    return face, np.clip(edge / joint, 0, 1)


def _stone():
    face, edge = _blocks(6, 3, 7, 3.0)
    return image(face * (0.68 + 0.32 * edge), '#fffaf0')


def _brick():
    face, edge = _blocks(16, 6, 21, 2.2, vary=0.22, wobble=0.1)
    face, edge = face[..., None], edge[..., None]
    return np.clip(face * np.array([0.72, 0.40, 0.32]) * edge + (1 - edge) * np.array([0.74, 0.70, 0.64]), 0, 1)


def _tiles():
    face, edge = _blocks(4, 4, 31, 2.0, offset=0, vary=0.035, wobble=0.03)
    return image((face + 0.03) * (0.74 + 0.26 * edge))


def _wood():
    n = 512
    y, x = np.mgrid[0:n, 0:n] / n
    plank = (y * 8).astype(int)
    r = np.random.default_rng(4)
    grain = cloud(n, 8, 5, 8)[(np.arange(n) * 1)[:, None], (np.arange(n) // 8)[None, :]]
    seam = np.minimum(y * 8 % 1, 1 - y * 8 % 1) * n / 8
    ends = np.abs((x - r.random(8)[plank] + 0.5) % 1 - 0.5) * n
    a = (0.84 + 0.22 * (r.random(8)[plank] - 0.5) + 0.3 * (grain - 0.5)) * (0.55 + 0.45 * np.clip(seam / 2.5, 0, 1))
    return image(a * (0.6 + 0.4 * np.clip(ends / 2, 0, 1)), '#fff6ea')


def _metal():
    n = 256
    x = np.arange(n) / n
    rib = 0.86 + 0.13 * np.sin(x * math.tau * 8) + 0.05 * np.sin(x * math.tau * 16)
    dirt = cloud(n, 4, 4, 17)
    return image(np.tile(rib, (n, 1)) * (0.92 + 0.16 * (dirt - 0.5)))


def _concrete():
    """Poured slabs: soft stains, sawn joints every five metres, two mended spots."""
    n = 1024
    y, x = np.mgrid[0:n, 0:n] / n
    a = 0.90 + 0.09 * (cloud(n, 5, 6, 41) - 0.5) + 0.10 * (cloud(n, 160, 2, 43) - 0.5)
    a = a - 0.28 * np.clip(cloud(n, 7, 5, 47) - 0.62, 0, 1)
    for u, v, w, h, tone in ((0.62, 0.14, 0.13, 0.06, 0.93), (0.11, 0.66, 0.06, 0.15, 0.95)):
        a = np.where((x > u) & (x < u + w) & (y > v) & (y < v + h), a * tone, a)
    joint = np.minimum(np.abs((x * 2 + 0.5) % 1 - 0.5), np.abs((y * 2 + 0.5) % 1 - 0.5)) * n / 2
    return image(a * (0.80 + 0.20 * np.clip(joint / 2.2, 0, 1)), '#fbfaf8')


def _rooftile():
    n = 512
    y, x = np.mgrid[0:n, 0:n] / n
    col, row = x * 10, y * 8
    barrel = np.abs(np.sin(col * math.pi))
    tone = np.random.default_rng(9).random((8, 10))[row.astype(int), col.astype(int)]
    a = (0.38 + 0.62 * barrel ** 0.7) * (0.80 + 0.40 * tone) * (0.62 + 0.38 * np.clip((row % 1) * 5, 0, 1))
    return np.clip(a[..., None] * np.array([0.82, 0.47, 0.33]) * (0.9 + 0.2 * cloud(n, 8, 4, 12))[..., None], 0, 1)


material('pl_stucco', 5.0, _stucco)
material('pl_stone', (3.6, 3.0), _stone)
material('pl_brick', (1.5, 1.28), _brick)
material('pl_tile', 2.4, _tiles)
material('pl_wood', (2.4, 1.6), _wood)
material('pl_metal', 2.0, _metal)
material('pl_concrete', 10.0, _concrete)
material('pl_rooftile', (2.6, 3.2), _rooftile)


# --- Atlases -----------------------------------------------------------------------

class Atlas:
    """Pictures packed in rows on one texture; `uv` places one, `size` is its
    shape in pixels."""

    def __init__(self, name, width, height):
        self.name, self.wh = name, (width, height)
        self.cells, self.painters = {}, []
        self.pen = [0, 0, 0]
        material(name, 1, self.paint)

    def add(self, name, w, h, painter):
        """painter(draw, w, h, image) paints one cell w x h pixels big."""
        x, y, row = self.pen
        if x + w > self.wh[0]:
            x, y, row = 0, y + row, 0
        if y + h > self.wh[1]:
            raise ValueError(f'{self.name} is full at {name}')
        self.pen = [x + w, y, max(row, h)]
        self.cells[name] = (x, y, w, h)
        self.painters.append(painter)

    def uv(self, name, part=(0, 0, 1, 1)):
        """(u0, v0, u1, v1) for Mesh.quad; part: a piece of the cell, v up."""
        x, y, w, h = self.cells[name]
        W, H = self.wh
        x, y, w, h = x + 1.5, y + 1.5, w - 3, h - 3         # stay off the neighbours when it is mipmapped
        return ((x + part[0] * w) / W, 1 - (y + (1 - part[1]) * h) / H,
                (x + part[2] * w) / W, 1 - (y + (1 - part[3]) * h) / H)

    def ratio(self, name):
        return self.cells[name][3] / self.cells[name][2]

    def paint(self):
        sheet = Image.new('RGB', self.wh, (128, 128, 128))
        for (x, y, w, h), painter in zip(self.cells.values(), self.painters):
            cell = Image.new('RGB', (w, h))
            painter(ImageDraw.Draw(cell), w, h, cell)
            sheet.paste(cell, (x, y))
        return np.asarray(sheet, float) / 255


def text(draw, w, h, words, colour, kind='sans', scale=0.62, y=0.5):
    """One line in the middle of a cell, shrunk until it fits."""
    size = int(h * scale)
    while size > 6 and draw.textlength(words, font(kind, size)) > w * 0.92:
        size -= 1
    draw.text((w / 2, h * y), words, colour, font(kind, size), anchor='mm')


def board(words, back, front, kind='sans', scale=0.62, line=None):
    """A painter for a plain sign."""
    def paint(d, w, h, _):
        d.rectangle((0, 0, w, h), back)
        if line:
            d.rectangle((4, 4, w - 5, h - 5), outline=line, width=3)
        text(d, w, h, words, front, kind, scale)
    return paint


SIGNS = Atlas('pl_signs', 1024, 1024)
GOODS = Atlas('pl_goods', 1024, 1024)

for key, words, back, front, kind in (
        ('police', 'MERIDIAN POLICE', '#1d2f52', '#f6e7bd', 'serif'),
        ('hospital', 'MERIDIAN GENERAL', '#f7f9f8', '#0c6f74', 'black'),
        ('cityhall', 'PORT MERIDIAN CITY HALL', '#cfc4ad', '#4b4234', 'serif'),
        ('bank', 'HALYARD BANK', '#12382f', '#e8cf8e', 'serif'),
        ('garage', 'HARBORLIGHT PARKING', '#1b4f8f', '#ffffff', 'black'),
        ('dealer', 'VANTERRA MOTORS', '#17191d', '#f4f4f0', 'black'),
        ('clothes', 'Salt & Thread', '#f3e3d8', '#a13b55', 'script'),
        ('shop', 'QUICKMOON 24/7', '#28206a', '#ffe14d', 'black'),
        ('club', 'TIDEGLASS', '#0e7f8b', '#fff3d9', 'black'),
        ('mechanic', 'TORQUE & SONS AUTO', '#c8481f', '#fff6e2', 'black'),
        ('courier', 'SWIFTGULL COURIER', '#f0f1ee', '#c4302b', 'black'),
        ('taxi', 'SUNLINE CABS', '#1c1c1e', '#ffc81f', 'black'),
        ('fuel_a', 'OCTAVO', '#d9331f', '#fff8e6', 'black'),
        ('fuel_b', 'MESA FUEL', '#1f6a5a', '#ffe9a8', 'black'),
        ('fire', 'FIRE STATION 7', '#8e1d1b', '#fbeed0', 'serif')):
    SIGNS.add(key, 512, 64, board(words, back, front, kind))
SIGNS.add('kiosk', 512, 64, board('COFFEE  ·  JUICE  ·  NEWS', '#2f5d50', '#fbeed0', 'sans', 0.5))
for key, words, back, front in (
        ('emergency', 'EMERGENCY', '#c8202a', '#ffffff'), ('reception', 'RECEPTION', '#2b3440', '#f3f1ea'),
        ('cells', 'CELLS', '#2b3440', '#f3f1ea'), ('armoury', 'ARMOURY', '#2b3440', '#f3f1ea'),
        ('interview', 'INTERVIEW', '#2b3440', '#f3f1ea'), ('offices', 'OFFICES', '#2b3440', '#f3f1ea'),
        ('ward', 'WARD A', '#0c6f74', '#ffffff'), ('operating', 'OPERATING ROOM', '#0c6f74', '#ffffff'),
        ('waiting', 'WAITING ROOM', '#0c6f74', '#ffffff'), ('staff', 'STAFF ONLY', '#8b2f28', '#ffffff'),
        ('exit', 'EXIT', '#1f7a45', '#ffffff'), ('enter', 'ENTER', '#1f7a45', '#ffffff'),
        ('jobs', 'JOB CENTRE', '#6b4b2a', '#fbeed0'), ('permits', 'PERMITS', '#6b4b2a', '#fbeed0'),
        ('council', 'COUNCIL', '#6b4b2a', '#fbeed0'), ('vault', 'VAULT', '#12382f', '#e8cf8e'),
        ('fitting', 'FITTING ROOMS', '#a13b55', '#fff3ec'), ('restroom', 'RESTROOMS', '#2b3440', '#f3f1ea'),
        ('shop_word', 'SHOP', '#f4f1e6', '#28303a'), ('parcels', 'PARCEL DESK', '#c4302b', '#ffffff'),
        ('clearance', 'CLEARANCE 2.6 m', '#f2c51d', '#1c1c1e'), ('sales', 'SALES', '#17191d', '#f4f4f0'),
        ('bar', 'BAR', '#0e7f8b', '#fff3d9'), ('gear', 'GEAR ROOM', '#8e1d1b', '#fbeed0'),
        ('pay', 'PAY HERE', '#1b4f8f', '#ffffff'), ('exam', 'EXAMINATION', '#0c6f74', '#ffffff')):
    SIGNS.add(key, 192, 40, board(words, back, front, 'sans', 0.6))


def _checker(d, w, h, _):
    s = h // 2
    for i in range(w // s + 1):
        for j in range(2):
            d.rectangle((i * s, j * s, i * s + s, j * s + s), '#ffc81f' if (i + j) % 2 else '#1c1c1e')


def _stripes(d, w, h, _):
    d.rectangle((0, 0, w, h), '#f2c51d')
    for i in range(-h, w, 32):
        d.polygon([(i, h), (i + h, 0), (i + h + 16, 0), (i + 16, h)], '#1c1c1e')


def _prices(a, b):
    def paint(d, w, h, _):
        d.rectangle((0, 0, w, h), a)
        for k, (name, price) in enumerate((('UNL 87', '3.49'), ('PLUS', '3.79'), ('DIESEL', '3.95'))):
            y = h * (0.06 + 0.31 * k)
            d.rectangle((8, y, w - 8, y + h * 0.27), '#15171a')
            d.text((16, y + h * 0.135), name, b, font('sans', 11), anchor='lm')
            d.text((w - 14, y + h * 0.135), price, '#ffd23c', font('black', 22), anchor='rm')
    return paint


def _letter(ch, back, front):
    def paint(d, w, h, _):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((5, 5, w - 6, h - 6), outline=front, width=4)
        text(d, w, h, ch, front, 'black', 0.78)
    return paint


def _star(d, w, h, _):
    d.rectangle((0, 0, w, h), '#1d2f52')
    pts = [(w / 2 + r * w * math.sin(k * math.pi / 7), h / 2 - r * h * math.cos(k * math.pi / 7))
           for k in range(14) for r in ((0.44, 0.30)[k % 2],)]
    d.polygon(pts, '#e2b84a')
    d.ellipse((w * 0.3, h * 0.3, w * 0.7, h * 0.7), '#1d2f52')
    text(d, w, h, 'PM', '#f6e7bd', 'serif', 0.26)


SIGNS.add('checker', 256, 32, _checker)
SIGNS.add('stripes', 256, 32, _stripes)
SIGNS.add('P', 96, 96, _letter('P', '#1b4f8f', '#ffffff'))
SIGNS.add('H', 96, 96, _letter('H', '#0c6f74', '#ffffff'))
for number in '1237':
    SIGNS.add(number, 64, 64, _letter(number, '#f4f1e6', '#28303a'))
SIGNS.add('star', 96, 96, _star)
SIGNS.add('prices_a', 128, 128, _prices('#d9331f', '#fff8e6'))
SIGNS.add('prices_b', 128, 128, _prices('#1f6a5a', '#fff8e6'))

BRIGHT = ('#d94f3c', '#f2c230', '#3c8ad9', '#5cb85c', '#f08a2c', '#8e5bb5', '#f3f0e6', '#2f9c95', '#e06a94', '#2b3a55')


def _shelf(seed, rows, kind):
    """Rows of packets, bottles or books on a dark back wall."""
    def paint(d, w, h, _):
        r = random.Random(seed)
        d.rectangle((0, 0, w, h), '#4a463f' if kind != 'fridge' else '#dbe8ec')
        step = h / rows
        for k in range(rows):
            foot, x = (k + 1) * step - 5, 3
            while x < w - 8:
                colour = r.choice(BRIGHT)
                n = r.randint(2, 4)
                pw = r.randint(9, 20) if kind == 'packets' else r.randint(8, 12) if kind != 'books' else r.randint(4, 9)
                ph = step * (r.uniform(0.5, 0.8) if kind != 'books' else r.uniform(0.62, 0.84))
                for _ in range(n if kind != 'books' else 1):
                    if x + pw > w - 3:
                        break
                    if kind in ('packets', 'books'):
                        d.rectangle((x, foot - ph, x + pw - 2, foot), colour)
                        d.rectangle((x + 1, foot - ph * 0.7, x + pw - 3, foot - ph * 0.45), r.choice(('#fff8ea', '#ffe9a0')))
                    else:
                        d.rectangle((x, foot - ph * 0.68, x + pw - 3, foot), colour)
                        d.rectangle((x + pw * 0.3, foot - ph, x + pw * 0.5, foot - ph * 0.68), colour)
                        d.rectangle((x, foot - ph * 0.45, x + pw - 3, foot - ph * 0.2), '#fff8ea')
                    x += pw
                x += r.randint(0, 3)
            d.rectangle((0, foot, w, foot + 5), '#c9ccd0' if kind != 'books' else '#7a5638')
            if kind == 'packets':
                for tag in range(6, w, 26):
                    d.rectangle((tag, foot + 1, tag + 11, foot + 4), '#ffdf55')
    return paint


def _fridge(d, w, h, img):
    _shelf(77, 5, 'fridge')(d, w, h, img)
    for k in range(3):
        d.rectangle((k * w / 3, 0, (k + 1) * w / 3 - 1, h), outline='#59626a', width=5)
        d.line((k * w / 3 + 22, h * 0.15, k * w / 3 + 50, h * 0.02), '#f4fbff', 3)
        d.rectangle(((k + 1) * w / 3 - 12, h * 0.4, (k + 1) * w / 3 - 9, h * 0.6), '#20262b')


def _glass(seed, lit=False):
    """A painted window: sky and a far roofline mirrored, blinds behind."""
    def paint(d, w, h, img):
        r = random.Random(seed)
        for y in range(h):
            t = y / h
            d.line((0, y, w, y), tuple(int(a + (b - a) * t) for a, b in zip((112, 150, 178), (52, 66, 76))))
        x = 0
        while x < w:
            s = r.randint(8, 20)
            d.rectangle((x, h * r.uniform(0.55, 0.8), x + s, h), '#38464e')
            x += s
        blind = h * r.uniform(0.15, 0.6)
        colour = '#e8c98c' if lit else r.choice(('#a9b2b0', '#97a3a8', '#b9b3a2'))
        for y in range(0, int(blind), 5):
            d.rectangle((5, y, w - 6, y + 3), colour)
        shine = Image.new('L', (w, h))
        ImageDraw.Draw(shine).polygon([(w * 0.1, h), (w * 0.6, 0), (w * 0.85, 0), (w * 0.35, h)], 46)
        img.paste('#dcecf4', mask=shine)
        d.rectangle((0, 0, w - 1, h - 1), outline='#2a3036', width=4)
        d.line((w / 2, 0, w / 2, h), '#2a3036', 4)
    return paint


def _art(seed):
    """Invented prints: sunsets, waves and cut-paper shapes."""
    def paint(d, w, h, _):
        r = random.Random(seed)
        sky = r.choice((('#f7b267', '#f25c54'), ('#9ad1d4', '#f4e9cd'), ('#f6bd60', '#84a59d'), ('#cdb4db', '#ffc8dd')))
        a, b = (np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)]) for c in sky)
        for y in range(h):
            d.line((0, y, w, y), tuple((a + (b - a) * y / h).astype(int)))
        s = r.uniform(0.14, 0.2) * w
        x, y = r.uniform(0.3, 0.7) * w, r.uniform(0.25, 0.45) * h
        d.ellipse((x - s, y - s, x + s, y + s), '#fff3d6')
        for k in range(3):
            base, wave = h * (0.55 + 0.14 * k), r.uniform(3, 9)
            pts = [(i, base + wave * math.sin(i / w * math.tau * r.uniform(0.98, 1.02) + k * 2 + seed)) for i in range(0, w + 8, 8)]
            d.polygon(pts + [(w, h), (0, h)], ('#2a6f7f', '#1f4f63', '#173648')[k])
        d.rectangle((0, 0, w - 1, h - 1), outline='#f7f2e6', width=6)
        d.rectangle((0, 0, w - 1, h - 1), outline='#2c2620', width=2)
    return paint


def _map(d, w, h, _):
    d.rectangle((0, 0, w, h), '#e9dfc4')
    d.polygon([(0, 0), (w * 0.16, 0), (w * 0.2, h * 0.55), (w * 0.45, h * 0.88), (w, h * 0.9), (w, h), (0, h)], '#7fb0c4')
    for k in range(7):
        d.line((w * (0.45 + 0.08 * k), h * 0.3, w * (0.45 + 0.08 * k), h * 0.85), '#b5a27c', 2)
        d.line((w * 0.25, h * (0.3 + 0.08 * k), w * 0.95, h * (0.3 + 0.08 * k)), '#b5a27c', 2)
    d.line((w * 0.2, 0, w * 0.32, h * 0.5, w * 0.5, h * 0.63, w, h * 0.63), '#c9603c', 4)
    d.rectangle((0, 0, w - 1, h - 1), outline='#4b3a28', width=4)


def _notices(d, w, h, _):
    r = random.Random(3)
    d.rectangle((0, 0, w, h), '#b98f5e')
    for _k in range(15):
        x, y = r.randint(6, w - 38), r.randint(6, h - 36)
        d.rectangle((x, y, x + r.randint(20, 32), y + r.randint(20, 32)), r.choice(('#fdfbf2', '#ffe98c', '#cfe8f3', '#f8cfc4')))
        for j in range(3):
            d.line((x + 3, y + 6 + j * 5, x + 17, y + 6 + j * 5), '#6b6b6b')
    d.rectangle((0, 0, w - 1, h - 1), outline='#5a3d22', width=5)


def _screen(d, w, h, _):
    r = random.Random(6)
    d.rectangle((0, 0, w, h), '#10151b')
    d.rectangle((5, 5, w - 6, h - 6), '#1f4e79')
    d.rectangle((5, 5, w - 6, 16), '#dfe9f0')
    for k in range(6):
        d.rectangle((12, 24 + k * 10, 12 + r.randint(20, w - 36), 28 + k * 10), '#a8d4ee')


def _xray(d, w, h, _):
    d.rectangle((0, 0, w, h), '#0b1016')
    d.line((w / 2, 8, w / 2, h - 8), '#cfe4ee', 5)
    for k in range(6):
        y = h * (0.2 + 0.1 * k)
        d.arc((w * 0.2, y - 8, w * 0.8, y + 14), 180, 360, '#9fc0cf', 3)


def _menu(d, w, h, _):
    d.rectangle((0, 0, w, h), '#1f2a2c')
    d.text((w / 2, 14), 'DRINKS', '#ffd98a', font('serif', 18), anchor='mm')
    for k, item in enumerate(('Sea Breeze  8', 'Low Tide  9', 'Pier Punch  9', 'Lime Soda  4', 'Cold Brew  5')):
        d.text((w / 2, 36 + k * 17), item, '#f4efe2', font('light', 13), anchor='mm')


def _machine(back, words, front):
    """The face of a cash machine, a pump or a vending machine."""
    def paint(d, w, h, _):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((6, 6, w - 7, h * 0.13), '#f7f4ea')
        d.text((w / 2, h * 0.07), words, front, font('black', 17), anchor='mm')
        d.rectangle((14, h * 0.2, w - 15, h * 0.42), '#0e1b26')
        d.rectangle((20, h * 0.22, w - 21, h * 0.4), '#3b8fc4')
        d.text((w / 2, h * 0.31), 'WELCOME', '#f2fbff', font('sans', 11), anchor='mm')
        for i in range(3):
            for j in range(4):
                d.rectangle((30 + i * 16, h * 0.48 + j * 13, 41 + i * 16, h * 0.48 + j * 13 + 9), '#d6d9dc')
        d.rectangle((w - 40, h * 0.5, w - 16, h * 0.53), '#101418')
        d.rectangle((24, h * 0.75, w - 25, h * 0.79), '#101418')
    return paint


def _vending(d, w, h, img):
    d.rectangle((0, 0, w, h), '#b8272d')
    inner = Image.new('RGB', (w - 34, int(h * 0.62)))
    _shelf(12, 5, 'bottles')(ImageDraw.Draw(inner), *inner.size, inner)
    img.paste(inner, (8, 26))
    text(d, w, 28, 'FIZZ', '#fff6df', 'black', 0.8)
    d.rectangle((14, h * 0.8, w - 40, h * 0.92), '#15171a')
    d.rectangle((w - 22, h * 0.35, w - 8, h * 0.55), '#e8e8e4')


def _tools(d, w, h, _):
    r = random.Random(8)
    d.rectangle((0, 0, w, h), '#5d6a72')
    for i in range(6, w, 12):
        for j in range(6, h, 12):
            d.point((i, j), '#39434a')
    for i in range(14, w - 12, 20):
        n = r.randint(int(h * 0.35), int(h * 0.7))
        d.line((i, 12, i, 12 + n), r.choice(('#d8dcdf', '#c8ccd0', '#e4b53a')), 5)
        d.rectangle((i - 6, 8, i + 6, 18), r.choice(('#c4302b', '#d8dcdf', '#28303a')))


def _lockers(d, w, h, _):
    d.rectangle((0, 0, w, h), '#53687c')
    for k in range(4):
        x = k * w / 4
        d.rectangle((x + 2, 3, x + w / 4 - 3, h - 4), '#6d8499', '#31404e')
        for j in range(4):
            d.line((x + 9, 14 + j * 5, x + w / 4 - 10, 14 + j * 5), '#31404e', 2)
        d.rectangle((x + w / 4 - 11, h * 0.45, x + w / 4 - 7, h * 0.53), '#d8dcdf')


def _parcel(d, w, h, _):
    d.rectangle((0, 0, w, h), '#b88a58')
    d.rectangle((0, h * 0.42, w, h * 0.56), '#d9bd8e')
    d.rectangle((w * 0.55, h * 0.12, w * 0.9, h * 0.36), '#f6f2e6')
    d.rectangle((0, 0, w - 1, h - 1), outline='#8a6238', width=2)


def _keys(d, w, h, _):
    d.rectangle((0, 0, w, h), '#22262a')
    for i in range(4, w - 6, 7):
        for j in range(4, h - 5, 7):
            d.rectangle((i, j, i + 4, j + 4), '#7a8087')


def _clock(d, w, h, _):
    d.rectangle((0, 0, w, h), '#d8cdb6')
    d.ellipse((3, 3, w - 4, h - 4), '#fbf6e8', '#3a3226', 3)
    for k in range(12):
        a = k * math.pi / 6
        d.line([(w / 2 + q * w * math.sin(a), h / 2 - q * h * math.cos(a)) for q in (0.36, 0.42)], '#3a3226', 3)
    d.line((w / 2, h / 2, w * 0.66, h * 0.66), '#3a3226', 5)
    d.line((w / 2, h / 2, w / 2, h * 0.16), '#3a3226', 4)


def _shutter(d, w, h, _):
    for y in range(0, h, 8):
        d.rectangle((0, y, w, y + 5), '#eef0f0')
        d.rectangle((0, y + 6, w, y + 8), '#9da3a6')


GOODS.add('shelf_a', 256, 192, _shelf(1, 4, 'packets'))
GOODS.add('shelf_b', 256, 192, _shelf(2, 4, 'packets'))
GOODS.add('fridge', 256, 192, _fridge)
GOODS.add('books', 128, 192, _shelf(5, 5, 'books'))
GOODS.add('lockers', 128, 192, _lockers)
GOODS.add('bottles', 256, 128, _shelf(9, 3, 'bottles'))
GOODS.add('tools', 256, 128, _tools)
GOODS.add('map', 160, 128, _map)
GOODS.add('notices', 160, 128, _notices)
GOODS.add('menu', 96, 128, _menu)
GOODS.add('xray', 96, 128, _xray)
for k in range(4):
    GOODS.add(f'glass{k}', 112, 160, _glass(30 + k))
GOODS.add('glass_lit', 112, 160, _glass(41, True))
for k in range(4):
    GOODS.add(f'art{k}', 112, 144, _art(60 + k))
GOODS.add('atm', 96, 192, _machine('#12382f', 'CASH', '#12382f'))
GOODS.add('pump', 96, 192, _machine('#e9e6da', 'FUEL', '#c4302b'))
GOODS.add('vending', 96, 192, _vending)
GOODS.add('screen', 128, 88, _screen)


def _video_off():
    """What a video screen shows before anyone picks a video: a play sign."""
    v, u = np.mgrid[0:256, 0:512]
    a = np.zeros((256, 512, 3)) + (0.035, 0.05, 0.075)
    a += (0.05 * (1 - v / 256))[..., None]
    x, y = (u - 256) / 1.125, v - 128            # the screen is 16:9, the picture 2:1
    ring = np.abs(np.hypot(x, y) - 44) < 3
    sign = (x > -14) & (np.abs(y) < (26 - x) * 0.6)
    a[ring | sign] = (0.85, 0.72, 0.42)
    return a


material('VIDEO_SCREEN_SQUARE', 1.0, _video_off)
GOODS.add('parcel', 96, 96, _parcel)
GOODS.add('clock', 96, 96, _clock)
GOODS.add('shutter', 128, 96, _shutter)
GOODS.add('keys', 64, 32, _keys)
