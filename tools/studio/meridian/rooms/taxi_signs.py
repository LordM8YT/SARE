"""Signs, posters and screens for Sunline Cabs. python3 taxi_signs.py writes tex/taxi_signs.png."""
from signkit import *

SUN, INKY, CHALK, BURNT, TEAL, ROSE = '#ffc81f', '#1c1c1e', '#f7f0dc', '#d3642a', '#2b7a78', '#b8402f'


def sun(d, x, y, r, colour, back, lines=5):
    """The sun of the firm: half a disc with stripes across, on the road."""
    d.pieslice((x - r, y - r, x + r, y + r), 180, 360, colour)
    for k in range(lines):
        h = r * (0.03 + 0.022 * (lines - k))
        z = y - r * (0.1 + 0.17 * k)
        d.rectangle((x - r, z - h, x + r, z), back)


def rays(d, w, h, x, y, a, b, n=18):
    d.rectangle((0, 0, w, h), a)
    for k in range(n):
        p, q = math.pi * (k * 2) / n, math.pi * (k * 2 + 1) / n
        d.polygon([(x, y), (x + 2000 * math.cos(p), y + 2000 * math.sin(p)), (x + 2000 * math.cos(q), y + 2000 * math.sin(q))], b)


@cell('emblem', 200, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), INKY)
    d.ellipse((10, 10, w - 10, h - 10), SUN)
    d.ellipse((24, 24, w - 24, h - 24), INKY)
    sun(d, w / 2, 236, 116, SUN, INKY)
    text(d, (w / 2, 270), 'SUNLINE', CHALK, 'black', 58)
    text(d, (w / 2, 322), 'CABS  1961', SUN, 'bold', 30)


@cell('chequer', 200, 50)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SUN)
    for x in range(8):
        for y in range(2):
            if (x + y) % 2:
                d.rectangle((x * w / 8, y * h / 2, (x + 1) * w / 8, (y + 1) * h / 2), INKY)


@cell('mural', 420, 190)
def _(d, w, h, im):
    rays(d, w, h, w / 2, 300, '#f3b33c', '#ee9f33')
    sun(d, w / 2, 300, 210, '#fbe6a4', '#f0a636')
    d.rectangle((0, 300, w, h), '#3b3f4a')
    for k in range(9):
        d.rectangle((40 + k * 95, 338, 90 + k * 95, 345), SUN)
    r = random.Random(3)
    for x in range(-10, w, 58):
        if not 250 < x < 560:
            q = r.randint(60, 170)
            d.rectangle((x, 300 - q, x + 50, 300), ('#8a4a3a', '#a65a3e', '#74414a')[x % 3])
            for a in range(3):
                for b in range(q // 26):
                    if r.random() < .6:
                        d.rectangle((x + 7 + a * 15, 308 - q + b * 26, x + 15 + a * 15, 320 - q + b * 26), '#ffd56a')
    auto(d, 'sedan', 270, 362, 300, SUN)
    for k in range(10):
        d.rectangle((300 + k * 24, 312 + 8 * (k % 2), 312 + k * 24, 320 + 8 * (k % 2)), INKY)
    text(d, (w / 2, 46), 'THE SUN IS ALWAYS ON THE METER', INKY, 'black', 38, most=w - 60)


@cell('zones', 300, 210)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.rectangle((0, 0, w, 48), INKY)
    text(d, (18, 25), 'FARES BY ZONE', SUN, 'black', 32, 'lm')
    back = ('#f6d98a', '#e9a77e', '#a8cbb8')
    for k, rad in enumerate((330, 220, 110)):
        d.pieslice((250 - rad, 240 - rad, 250 + rad, 240 + rad), 0, 360, back[k])
    d.rectangle((0, 0, w, 48), INKY)
    text(d, (18, 25), 'FARES BY ZONE', SUN, 'black', 32, 'lm')
    for k in range(9):
        d.line((20 + k * 58, 52, 20 + k * 58, h), CHALK, 6)
    for k in range(6):
        d.line((0, 78 + k * 62, 500, 78 + k * 62), CHALK, 6)
    d.polygon([(500, 48), (w, 48), (w, h), (470, h), (510, 200)], '#7fb0bd')
    for x, y, t in ((250, 240, '1'), (250, 372, '2'), (62, 100, '3')):
        d.ellipse((x - 26, y - 26, x + 26, y + 26), INKY)
        text(d, (x, y + 1), t, SUN, 'black', 34)


@cell('fares', 130, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SUN)
    d.rectangle((12, 12, w - 12, h - 12), None, INKY, 5)
    text(d, (w / 2, 52), 'FARES', INKY, 'black', 60)
    for k, (a, b) in enumerate((('Flag down', '$3'), ('Per block', '$1'), ('Airport', '$25'), ('Suitcase', 'free'), ('Surfboard', '$2'), ('Bad singing', '$5'))):
        y = 100 + k * 36
        text(d, (26, y), a, INKY, 'bold', 23, 'lm')
        text(d, (w - 26, y), b, ROSE, 'black', 28, 'rm')
    text(d, (w / 2, 322), 'Tips keep us sunny', INKY, 'hand', 24)


@cell('board', 330, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#11161a')
    text(d, (20, 28), 'CABS ON THE ROAD', SUN, 'black', 32, 'lm')
    text(d, (w - 20, 28), '16:00', CHALK, 'bold', 30, 'rm')
    for k, (n, who, where, c) in enumerate((('07', 'Delgado', 'Harbor Avenue', '#58c8a8'), ('12', 'Nora', 'Free', SUN), ('15', 'Big Tom', 'Airport', '#58c8a8'), ('21', 'Farah', 'Free', SUN), ('33', 'Eddie', 'Lost again', '#ff6a4c'))):
        y = 86 + k * 56
        d.rectangle((14, y - 24, w - 14, y + 24), '#1c242a')
        text(d, (30, y), n, SUN, 'black', 32, 'lm')
        text(d, (110, y), who, CHALK, 'bold', 28, 'lm')
        text(d, (300, y), where, c, 'text', 28, 'lm')
        d.ellipse((w - 58, y - 12, w - 34, y + 12), c)


@cell('calls', 200, 130)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0ea')
    d.rectangle((0, 0, w, 42), BURNT)
    text(d, (14, 22), 'Waiting  3', CHALK, 'bold', 26, 'lm')
    for k, (a, b) in enumerate((('City Hall', '2 min'), ('Quickmoon 24/7', '4 min'), ('Hospital, two people', '6 min'), ('The pier, with a dog', 'when dry'))):
        y = 72 + k * 50
        text(d, (14, y), a, INKY, 'text', 24, 'lm')
        text(d, (w - 14, y), b, ROSE, 'bold', 22, 'rm')
        d.line((14, y + 25, w - 14, y + 25), '#c9cdc4', 2)


@cell('driver', 150, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), TEAL)
    text(d, (w / 2, 40), 'DRIVER OF', CHALK, 'black', 38, most=w - 40)
    text(d, (w / 2, 80), 'THE MONTH', CHALK, 'black', 38, most=w - 40)
    d.ellipse((60, 108, 240, 288), SUN)
    person(d, w / 2, 196, 46, SKINS[1], HAIRS[3], INKY)
    d.rectangle((0, 300, w, h), INKY)
    text(d, (w / 2, 328), 'NORA', SUN, 'black', 40)
    text(d, (w / 2, 368), '0 dents, 1 proposal', CHALK, 'text', 24, most=w - 20)


@cell('beach', 140, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f2a65a')
    sun(d, w / 2, 220, 90, '#fbe6a4', '#f2a65a')
    d.rectangle((0, 220, w, 290), TEAL)
    d.rectangle((0, 290, w, h), '#ecd29a')
    for x, s in ((44, 1), (238, -1)):
        d.line([(x, 320), (x + 8 * s, 200), (x + 26 * s, 120)], '#5a3a2a', 12, 'curve')
        for a in range(7):
            q = math.pi * (0.05 + a * 0.15)
            d.line([(x + 26 * s, 120), (x + 26 * s + 34 * math.cos(q), 100 - 22 * math.sin(q)), (x + 26 * s + 62 * math.cos(q), 126 - 20 * math.sin(q))], '#2c5a46', 9, 'curve')
    text(d, (w / 2, 38), 'BEACH, $12', INKY, 'black', 42, most=w - 24)
    text(d, (w / 2, 348), 'Sand stays outside', INKY, 'hand', 30, most=w - 20)


@cell('pinball', 120, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#3a1f4a')
    for k in range(40):
        r = random.Random(k)
        star(d, r.randrange(w), r.randrange(h), r.uniform(2, 5), '#fbe6a4')
    auto(d, 'sedan', 40, 140, 160, SUN)
    text(d, (w / 2, 44), 'LAST FARE', SUN, 'black', 46, most=w - 20)
    text(d, (w - 16, 160), '88 400', '#ff6a4c', 'black', 24, 'rm')


@cell('field', 90, 190)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#274a6a')
    d.rectangle((30, 0, w - 30, h), '#3b3f4a')
    for k in range(9):
        d.rectangle((w / 2 - 4, 10 + k * 44, w / 2 + 4, 34 + k * 44), SUN)
    for k, (x, y, c) in enumerate(((52, 70, ROSE), (128, 70, SUN), (90, 130, TEAL), (44, 210, SUN), (136, 210, ROSE))):
        d.ellipse((x - 20, y - 20, x + 20, y + 20), CHALK)
        d.ellipse((x - 15, y - 15, x + 15, y + 15), c)
        text(d, (x, y + 1), str((k + 1) * 10), CHALK, 'black', 17)


@cell('juke', 90, 70)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    for k in range(10):
        x, y = 6 + (k % 2) * 86, 6 + (k // 2) * 26
        d.rectangle((x, y, x + 80, y + 22), '#fff8e6', ROSE, 2)
        text(d, (x + 40, y + 11), ('Meter Running', 'Red Light Blues', 'Back Seat Baby', 'Third Gear', 'Rain, Pay Double', 'Horn Section', 'Lost on Fifth', 'U Turn', 'Keep the Change', 'Sunline')[k], INKY, 'bold', 11, most=72)


@cell('darts', 100, 100)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), INKY)
    c = w / 2
    for a, b, x, y in ((94, 86, ROSE, TEAL), (86, 56, INKY, CHALK), (56, 48, ROSE, TEAL), (48, 14, INKY, CHALK)):
        for k in range(20):
            d.pieslice((c - a, c - a, c + a, c + a), k * 18 - 9, k * 18 + 9, (x, y)[k % 2])
    d.ellipse((c - 12, c - 12, c + 12, c + 12), TEAL)
    d.ellipse((c - 6, c - 6, c + 6, c + 6), ROSE)


@cell('list', 70, 98)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    text(d, (w / 2, 18), 'TRIP SHEET', INKY, 'black', 20)
    for k in range(11):
        d.line((10, 40 + k * 14, w - 10, 40 + k * 14), '#b9bbb8', 2)
        d.line([(14 + t, 35 + k * 14 - 3 * math.sin(t * .5 + k)) for t in range(0, 40 + 13 * (k % 4), 3)], '#2f4a9a', 2)


for k, lines in enumerate((('Eddie: the', 'pier is NOT', 'a shortcut'), ('Who left', 'fish in 21?', ''), ('Radio check', 'at 18:00', 'Rosa'))):
    @cell(f'note{k}', 76, 76)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', '#f0cfc6', '#dfe8ea')[k])
        for j, t in enumerate(lines):
            text(d, (12, 32 + j * 38), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)


@cell('till', 90, 60)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.rectangle((0, 0, w, 26), SUN)
    text(d, (10, 14), 'Cab 12', INKY, 'bold', 18, 'lm')
    text(d, (12, 52), 'Ready at the rank', INKY, 'text', 18, 'lm')
    text(d, (w - 12, 92), '$8.00', ROSE, 'black', 34, 'rm')


@cell('meter', 60, 30)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#1a0f0c')
    text(d, (w - 12, h / 2 + 2), '12.40', '#ff5a3a', 'black', 36, 'rm', w - 20)


@cell('cab1', 96, 44)
def _(d, w, h, im):
    d.rounded_rectangle((0, 0, w - 1, h - 1), 10, SUN)
    d.rounded_rectangle((5, 5, w - 6, h - 6), 8, None, INKY, 3)
    text(d, (w / 2, h / 2 + 2), 'CAB 1', INKY, 'black', 54)


@cell('taxi', 110, 36)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fff0b8')
    text(d, (w / 2, h / 2 + 2), 'TAXI', INKY, 'black', 60)


for k, name in enumerate(('PORT MERIDIAN', 'AIRPORT', "EDDIE'S WATCH")):
    plate(f'city{k}', name, INKY, SUN, 150, 30, 'black')
for name, words, back in (('s_dispatch', 'DISPATCH', INKY), ('s_drivers', 'DRIVERS', TEAL), ('s_rank', 'CABS THIS WAY', BURNT), ('s_exit', 'EXIT', '#1f7a4a'), ('s_lobby', 'FRONT DESK', INKY)):
    plate(name, words, back, CHALK, 200, 44)


if __name__ == '__main__':
    save('taxi_signs')
