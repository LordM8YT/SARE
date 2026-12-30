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


def save(name):
    """Lay the pictures out and write tex/<name>.png and .json."""
    used = pack()
    high = 512 if used <= 512 else H
    sheet.crop((0, 0, W, high)).quantize(256, dither=Image.Dither.NONE).save(os.path.join(HERE, 'tex', name + '.png'), optimize=True)
    with open(os.path.join(HERE, 'tex', name + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'size': [W, high], 'rects': rects}, f)
    print('used', used, 'of', high, os.path.getsize(os.path.join(HERE, 'tex', name + '.png')) // 1024, 'KB')
