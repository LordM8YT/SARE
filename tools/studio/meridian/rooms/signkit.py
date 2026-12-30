"""Drawing kit for the sheets of signs, posters and screens in the detailed rooms. Needs the Inter and FreeFont typefaces."""
import json
import math
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps

HERE = os.path.dirname(os.path.abspath(__file__))
W, H = 2048, 1024
NAVY, GOLD, CREAM, TEAL, RED, INK, PAPER = '#16263f', '#d9b45c', '#f2ead8', '#1d6f7a', '#b3261e', '#23262b', '#f1ecdf'
FONTS = {'black': 'opentype/inter/InterDisplay-Black.otf', 'bold': 'opentype/inter/Inter-Bold.otf', 'text': 'opentype/inter/Inter-Medium.otf',
         'serif': 'truetype/freefont/FreeSerifBold.ttf', 'hand': 'truetype/freefont/FreeSerifBoldItalic.ttf'}
sheet = Image.new('RGB', (W, H), '#808080')
rects, cells = {}, []
rnd = random.Random(5)


def font(kind, size):
    return ImageFont.truetype('/usr/share/fonts/' + FONTS[kind], max(6, int(size)))


def text(d, xy, words, colour, kind='bold', size=20, anchor='mm', most=None):
    while most and size > 6 and d.textlength(words, font(kind, size)) > most:
        size -= 1
    d.text(xy, words, colour, font(kind, size), anchor=anchor)


def cell(name, w, h):
    """A picture on the sheet, painted at twice its size."""
    def deco(paint):
        im = Image.new('RGB', (w * 2, h * 2), PAPER)
        paint(ImageDraw.Draw(im), w * 2, h * 2, im)
        cells.append((name, im.resize((w, h), Image.Resampling.LANCZOS)))
        return paint
    return deco


def pack():
    """Tallest first, in rows; low ones stack up beside a tall one."""
    x = y = tall = 0
    left = sorted(cells, key=lambda c: (-c[1].height, -c[1].width))
    while left:
        name, im = left.pop(0)
        if x + im.width > W:
            x, y, tall = 0, y + tall + 4, 0
        tall = tall or im.height
        column = [(name, im)]
        used = im.height + 4
        for c in list(left):
            if c[1].width <= im.width and used + c[1].height <= tall:
                column.append(c)
                left.remove(c)
                used += c[1].height + 4
        top = y
        for n, p in column:
            assert top + p.height <= H, n
            sheet.paste(p, (x, top))
            rects[n] = [x, top, p.width, p.height]
            top += p.height + 4
        x += im.width + 4
    return y + tall


def star(d, x, y, r, colour, points=5, inner=0.45, turn=0.0):
    p = [(x + (r if k % 2 == 0 else r * inner) * math.sin(math.pi * k / points + turn), y - (r if k % 2 == 0 else r * inner) * math.cos(math.pi * k / points + turn))
         for k in range(points * 2)]
    d.polygon(p, colour)


def round_text(im, x, y, r, words, colour, size, middle=0.0, inside=False):
    f = font('serif', size)
    d = ImageDraw.Draw(im)
    wide = [d.textlength(c, f) + size * 0.09 for c in words]
    a = middle - sum(wide) / r / 2 * (-1 if inside else 1)
    for c, w in zip(words, wide):
        a += w / r / 2 * (-1 if inside else 1)
        glyph = Image.new('L', (int(size * 2),) * 2)
        ImageDraw.Draw(glyph).text((size, size), c, 255, f, anchor='mm')
        glyph = glyph.rotate(-math.degrees(a) + (180 if inside else 0), Image.Resampling.BICUBIC)
        px, py = x + r * math.sin(a), y - r * math.cos(a)
        im.paste(colour, (int(px - size), int(py - size)), glyph)
        a += w / r / 2 * (-1 if inside else 1)


def person(d, x, y, r, skin, hair, coat, cap=False):
    d.ellipse((x - r * 1.5, y + r * .9, x + r * 1.5, y + r * 4), coat)
    d.rectangle((x - r * .35, y + r * .5, x + r * .35, y + r * 1.2), skin)
    d.ellipse((x - r * .98, y - r * 1.25, x + r * .98, y + r * .7), hair)
    d.ellipse((x - r * .8, y - r, x + r * .8, y + r), skin)
    for s in (-1, 1):
        d.ellipse((x + s * r * .32 - r * .09, y - r * .15, x + s * r * .32 + r * .09, y + r * .02), INK)
    d.line((x - r * .25, y + r * .5, x + r * .25, y + r * .5), '#6b3b30', max(2, int(r * .07)))
    d.pieslice((x - r * .95, y - r * 1.3, x + r * .95, y + r * .4), 190, 350, hair)
    if cap:
        d.pieslice((x - r * 1.1, y - r * 1.5, x + r * 1.1, y + r * .2), 180, 360, NAVY)
        d.rectangle((x - r * 1.0, y - r * .72, x + r * 1.0, y - r * .5), INK)
        star(d, x, y - r * 1.0, r * .22, GOLD)


SKINS, HAIRS = ('#d9a883', '#8f5f41', '#e8c3a2', '#b27d58', '#6d4630'), ('#2b211c', '#6b4527', '#b98d4a', '#141416', '#8a8580')


def plate(name, words, back=NAVY, front=CREAM, wide=256, high=56, kind='bold'):
    @cell(name, wide, high)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((6, 6, w - 7, h - 7), None, front, 2)
        text(d, (w / 2, h / 2), words, front, kind, h * .52, most=w * .86)


ROOFS = {                                                   # the outline over the wheels, nose to the right: 0-1 along, 0-1 up
    'compact': [(0, .3), (.01, .62), (.08, .72), (.16, .98), (.3, 1), (.56, .98), (.74, .66), (.95, .56), (1, .44), (1, .26)],
    'sedan': [(0, .3), (0, .56), (.05, .64), (.17, .66), (.32, .97), (.42, 1), (.55, .98), (.7, .67), (.95, .56), (1, .44), (1, .26)],
    'pickup': [(0, .34), (0, .64), (.4, .64), (.42, .98), (.5, 1), (.63, .98), (.74, .68), (.96, .62), (1, .5), (1, .3)],
    'suv': [(0, .32), (0, .66), (.05, .98), (.2, 1), (.55, .99), (.7, .7), (.95, .63), (1, .5), (1, .3)],
    'sports': [(0, .28), (0, .55), (.04, .6), (.2, .64), (.38, .86), (.48, .88), (.6, .8), (.72, .57), (.94, .44), (1, .34), (1, .22)],
}


def auto(d, kind, x, y, long, colour, glass='#22303a'):
    """A car from the side, its wheels standing on y."""
    high = long * (.38 if kind in ('suv', 'pickup') else .35 if kind == 'compact' else .32)
    p = [(x + u * long, y - v * high) for u, v in ROOFS[kind]]
    d.polygon([(x + .02 * long, y - .16 * high), *p, (x + .98 * long, y - .16 * high)], colour)
    top = [(u, v) for u, v in ROOFS[kind] if v > .74]
    a, b = min(u for u, _ in top), max(u for u, _ in top)
    lid = max(v for _, v in top)
    d.polygon([(x + (a + .02) * long, y - .68 * high), (x + (a + .07) * long, y - (lid - .07) * high), (x + (b - .04) * long, y - (lid - .07) * high), (x + (b + .09) * long, y - .68 * high)], glass)
    m = x + (a + b + .06) / 2 * long
    d.rectangle((m - long * .008, y - lid * high, m + long * .008, y - .6 * high), colour)
    d.line((x + .02 * long, y - .44 * high, x + .98 * long, y - .42 * high), '#ffffff', max(1, int(long * .004)))
    d.polygon([(x + .93 * long, y - .5 * high), (x + .995 * long, y - .42 * high), (x + .92 * long, y - .4 * high)], '#fff6d0')
    d.rectangle((x, y - .52 * high, x + .025 * long, y - .4 * high), '#e0352c')
    for u in (.19, .8):
        r = high * .27
        c = x + u * long
        d.ellipse((c - r * 1.13, y - 2.1 * r, c + r * 1.13, y + r * .1), '#0e1013')
        d.ellipse((c - r, y - 2 * r, c + r, y), '#1c1e21')
        d.ellipse((c - r * .62, y - 1.62 * r, c + r * .62, y - .38 * r), '#c9ced2')
        for k in range(5):
            t = math.tau * k / 5
            d.line((c, y - r, c + r * .58 * math.cos(t), y - r + r * .58 * math.sin(t)), '#54595f', max(2, int(r * .14)))


def save(name):
    """Lay the pictures out and write tex/<name>.png and .json."""
    used = pack()
    high = 512 if used <= 512 else H
    sheet.crop((0, 0, W, high)).quantize(256, dither=Image.Dither.NONE).save(os.path.join(HERE, 'tex', name + '.png'), optimize=True)
    with open(os.path.join(HERE, 'tex', name + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'size': [W, high], 'rects': rects}, f)
    print('used', used, 'of', high, os.path.getsize(os.path.join(HERE, 'tex', name + '.png')) // 1024, 'KB')
