"""Signs, posters and screens for Fire Station 7. python3 fire_signs.py writes tex/fire_signs.png."""
from signkit import *

FLAME, COAL, CHALK, BRASSY, SMOKE, LEAF = '#a3231d', '#1c1e22', '#f4ead2', '#c9a64e', '#48525c', '#4a7a55'


def cross(d, x, y, r, colour, back):
    """The old badge of fire brigades: four wide arms round a disc."""
    for k in range(4):
        a = math.pi / 2 * k
        q = lambda u, v: (x + u * math.cos(a) - v * math.sin(a), y + u * math.sin(a) + v * math.cos(a))
        d.polygon([q(r * .16, -r * .2), q(r * .95, -r * .5), q(r, 0), q(r * .95, r * .5), q(r * .16, r * .2)], colour)
    d.ellipse((x - r * .52, y - r * .52, x + r * .52, y + r * .52), back)
    d.ellipse((x - r * .46, y - r * .46, x + r * .46, y + r * .46), colour)


def flame(d, x, y, r, outer, inner):
    for c, s in ((outer, 1), (inner, .55)):
        q = r * s
        d.polygon([(x + q * u, y + r * .5 - (v + .5) * q) for u, v in ((-.5, -.2), (-.62, .25), (-.3, .1), (-.2, .75), (.05, 1.1), (.12, .6), (.36, .8), (.34, .35), (.6, .4), (.52, -.2), (.25, -.5), (-.25, -.5))], c)


@cell('emblem', 180, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), FLAME)
    cross(d, w / 2, h / 2, w / 2 - 14, BRASSY, CHALK)
    text(d, (w / 2, h / 2 + 4), '7', FLAME, 'serif', 170)


for k in (1, 2, 3):
    @cell(f'bay{k}', 110, 110)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), FLAME)
        d.rectangle((10, 10, w - 11, h - 11), None, CHALK, 5)
        text(d, (w / 2, h / 2 + 4), str(k), CHALK, 'black', 170)


BLOCKS = [(x, y) for x in range(7) for y in range(5)]


def town(d, x0, y0, w, h, land, road, sea):
    """The town from above, much simplified."""
    d.rectangle((x0, y0, x0 + w, y0 + h), road)
    for x, y in BLOCKS:
        a, b = x0 + w * (.02 + .115 * x), y0 + h * (.03 + .195 * y)
        d.rectangle((a, b, a + w * .098, b + h * .165), land[(x * 3 + y * 5) % len(land)])
    d.polygon([(x0 + w * .84, y0), (x0 + w, y0), (x0 + w, y0 + h), (x0 + w * .8, y0 + h), (x0 + w * .86, y0 + h * .55)], sea)
    d.line([(x0 + w * .78, y0), (x0 + w * .8, y0 + h * .55), (x0 + w * .75, y0 + h)], '#e0a93a', max(3, int(w * .012)))


@cell('map', 380, 240)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.rectangle((0, 0, w, 50), FLAME)
    text(d, (20, 26), 'PORT MERIDIAN  WATER AND ROADS', CHALK, 'black', 28, 'lm')
    town(d, 14, 62, w - 28, h - 76, ('#d9cfb4', '#cfd6bc', '#dcc7a8', '#c9cfc9'), '#f7f2e4', '#8fb8c4')
    for x, y in BLOCKS:
        if (x + 2 * y) % 3 == 0:
            a, b = 14 + (w - 28) * (.125 + .115 * x), 62 + (h - 76) * (.205 + .195 * y)
            d.ellipse((a - 7, b - 7, a + 7, b + 7), '#2458a0')
    d.polygon([(280, 250), (300, 222), (320, 250)], FLAME)
    d.rectangle((284, 250, 316, 276), FLAME)
    text(d, (300, 263), '7', CHALK, 'black', 24)


@cell('dispatch', 300, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#10181e')
    town(d, 0, 40, w * .62, h - 40, ('#1d2a33', '#22323c', '#1a262e'), '#31444f', '#143344')
    for x, y, c in ((160, 150, '#ff5a3c'), (250, 240, '#58c8a8'), (96, 262, '#58c8a8')):
        d.ellipse((x - 20, y - 20, x + 20, y + 20), None, c, 4)
        d.ellipse((x - 8, y - 8, x + 8, y + 8), c)
    d.rectangle((0, 0, w, 40), FLAME)
    text(d, (14, 21), 'DISPATCH', CHALK, 'black', 26, 'lm')
    text(d, (w - 14, 21), '16:00', CHALK, 'bold', 24, 'rm')
    for k, (a, b, c) in enumerate((('Engine 1', 'Ready', '#58c8a8'), ('Engine 2', 'Ready', '#58c8a8'), ('Chief', 'Lunch', '#e0b035'))):
        y = 82 + k * 78
        d.rounded_rectangle((388, y - 30, w - 14, y + 34), 8, '#1d2a33')
        text(d, (402, y - 10), a, CHALK, 'bold', 24, 'lm')
        text(d, (402, y + 17), b, c, 'bold', 22, 'lm')


@cell('calls', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0f1')
    d.rectangle((0, 0, w, 44), COAL)
    text(d, (16, 23), 'Today', CHALK, 'bold', 26, 'lm')
    for k, (t, what, c) in enumerate((('07:12', 'Toast, burnt', LEAF), ('09:40', 'Cat in palm tree', LEAF), ('11:05', 'Bin fire, market', LEAF), ('13:30', 'Kitchen, Harbor Ave', LEAF), ('15:48', 'Same cat', '#e0b035'))):
        y = 72 + k * 44
        text(d, (16, y), t, INK, 'bold', 23, 'lm')
        text(d, (100, y), what, INK, 'text', 23, 'lm')
        d.ellipse((w - 44, y - 11, w - 22, y + 11), c)


@cell('crew', 330, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    text(d, (w / 2, 30), 'THE CREW OF STATION 7', CHALK, 'black', 32)
    for k, name in enumerate(('Ortega', 'Lund', 'Bay', 'Imani', 'Rook')):
        x = 70 + k * 130
        d.rounded_rectangle((x - 56, 60, x + 56, 270), 10, (FLAME, SMOKE)[k % 2])
        person(d, x, 122, 32, SKINS[(k * 2) % 5], HAIRS[k], '#c9a03c')
        d.rectangle((x - 56, 232, x + 56, 270), CHALK)
        text(d, (x, 251), name, INK, 'bold', 25)


@cell('old', 260, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#efe3c8')
    d.rectangle((16, 16, w - 16, h - 52), '#c9b48c')
    d.rectangle((80, 34, 440, 230), '#8a6f4a')                        # the old station, with its first engine
    for k in range(3):
        d.pieslice((104 + k * 112, 100, 196 + k * 112, 190), 180, 360, '#4f3d28')
        d.rectangle((104 + k * 112, 145, 196 + k * 112, 230), '#4f3d28')
    text(d, (260, 64), 'FIRE STATION', '#efe3c8', 'serif', 32)
    d.rectangle((150, 208, 380, 256), '#6a3a2c')
    d.rectangle((330, 176, 380, 210), '#6a3a2c')
    d.line((130, 190, 330, 176), '#efe3c8', 7)
    for x in (190, 340):
        d.ellipse((x - 32, 232, x + 32, 296), '#3a2c1c')
        d.ellipse((x - 20, 244, x + 20, 284), '#c9b48c')
    d.rectangle((0, h - 52, w, h), '#efe3c8')
    text(d, (w / 2, h - 27), 'The first engine, and the last horse', '#5a4630', 'hand', 30, most=w - 30)


@cell('smoke', 200, 280)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#26465a')
    d.ellipse((90, 170, 310, 390), CHALK)
    d.ellipse((170, 250, 230, 310), FLAME)
    for k in range(10):
        a = math.tau * k / 10
        d.line((200 + 56 * math.cos(a), 280 + 56 * math.sin(a), 200 + 88 * math.cos(a), 280 + 88 * math.sin(a)), '#b9b3a4', 9)
    text(d, (w / 2, 62), 'IT ONLY', CHALK, 'black', 64)
    text(d, (w / 2, 122), 'NEEDS A PUSH', BRASSY, 'black', 50, most=w - 36)
    text(d, (w / 2, 452), 'Test your smoke alarm', CHALK, 'bold', 32, most=w - 36)
    text(d, (w / 2, 500), 'on the first of every month', CHALK, 'text', 26, most=w - 36)


@cell('chili', 170, 240)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#d9822b')
    d.pieslice((50, 200, w - 50, 460), 0, 180, COAL)
    d.rectangle((40, 312, w - 40, 340), COAL)
    d.ellipse((60, 296, w - 60, 336), FLAME)
    flame(d, w / 2, 240, 90, FLAME, BRASSY)
    text(d, (w / 2, 54), 'CHILI NIGHT', CHALK, 'black', 50, most=w - 30)
    text(d, (w / 2, 104), 'Thursday at seven', CHALK, 'hand', 34)
    text(d, (w / 2, h - 28), 'We put it out ourselves', CHALK, 'bold', 24, most=w - 24)


@cell('duties', 220, 160)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f7f8f6')
    text(d, (w / 2, 28), 'Who does what', '#2458a0', 'hand', 38)
    for k, (a, b) in enumerate((('Dishes', 'Rook'), ('Hoses', 'Lund, Bay'), ('Floor', 'Imani'), ('Coffee', 'everyone'), ('Cat', 'Ortega'))):
        y = 78 + k * 48
        d.line((16, y + 23, w - 16, y + 23), '#c9d0d4', 3)
        text(d, (22, y), a, INK, 'hand', 34, 'lm')
        text(d, (w - 22, y), b, FLAME, 'hand', 34, 'rm')


for k in range(3):
    @cell(f'child{k}', 110, 84)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), '#fbf8ef')
        d.rectangle((0, h - 34, w, h), '#8fc27a')
        d.ellipse((w - 54, 8, w - 14, 48), '#f2c230')
        if k == 0:
            d.rectangle((30, 74, 150, 122), '#d8342a')
            d.rectangle((118, 50, 150, 80), '#d8342a')
            for x in (56, 124):
                d.ellipse((x - 16, 106, x + 16, 138), '#26282b')
            d.line((24, 70, 118, 56), '#7a7c80', 6)
        elif k == 1:
            d.line((80, 130, 96, 50), '#8a5a34', 12)
            for a in range(6):
                d.line((96, 50, 96 + 52 * math.cos(a * 1.05), 50 - 34 * math.sin(a * 1.05)), '#3f8a4a', 9)
            d.ellipse((84, 28, 116, 56), '#e08a30')
            d.line((130, 134, 104, 60), '#7a7c80', 6)
        else:
            d.ellipse((72, 30, 112, 70), '#e8c3a2')
            d.pieslice((60, 14, 124, 66), 180, 360, '#d8342a')
            d.rectangle((70, 70, 114, 126), '#c9a03c')
            d.line((70, 84, 40, 60), '#c9a03c', 12)
        text(d, (w / 2, h - 15), ('THANK YOU', 'FOR BRUNO', 'MY MUM')[k], '#2458a0', 'hand', 26)


@cell('film', 330, 186)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#4a8a4f')
    for k in range(0, 8, 2):
        d.rectangle((k * w / 8, 0, (k + 1) * w / 8, h), '#438048')
    d.line((w / 2, 0, w / 2, h), CHALK, 5)
    d.ellipse((w / 2 - 70, h / 2 - 70, w / 2 + 70, h / 2 + 70), None, CHALK, 5)
    r = random.Random(4)
    for k in range(14):
        x, y = r.uniform(40, w - 40), r.uniform(70, h - 30)
        d.ellipse((x - 9, y - 22, x + 9, y - 4), SKINS[k % 5])
        d.rectangle((x - 11, y - 6, x + 11, y + 18), (FLAME, '#f4f3ee')[k % 2])
    d.ellipse((350, 200, 364, 214), '#ffffff')
    d.rectangle((16, 16, 300, 58), COAL)
    text(d, (30, 38), 'PORT 2', CHALK, 'black', 28, 'lm')
    text(d, (286, 38), 'HILLS 1', CHALK, 'black', 28, 'rm')


@cell('gauge', 70, 70)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbf8ef')
    for k in range(11):
        a = math.radians(140 + 26 * k)
        d.line((w / 2 + 46 * math.cos(a), h / 2 + 46 * math.sin(a), w / 2 + 60 * math.cos(a), h / 2 + 60 * math.sin(a)), FLAME if k > 8 else INK, 5)
    a = math.radians(230)
    d.line((w / 2, h / 2, w / 2 + 46 * math.cos(a), h / 2 + 46 * math.sin(a)), FLAME, 6)
    d.ellipse((w / 2 - 9, h / 2 - 9, w / 2 + 9, h / 2 + 9), INK)


@cell('chevrons', 240, 120)
def _(d, w, h, im):
    half = Image.new('RGB', (w // 2, h), FLAME)
    q = ImageDraw.Draw(half)
    for k in range(-3, 4):
        q.polygon([(k * 80 + h, 0), (k * 80 + h + 40, 0), (k * 80 + 40, h), (k * 80, h)], '#e8d23c')
    im.paste(half, (w // 2, 0))
    im.paste(half.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (0, 0))


@cell('livery', 256, 44)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    text(d, (w / 2, h / 2 + 2), 'PORT MERIDIAN FIRE', FLAME, 'black', 60, most=w - 24)


@cell('report', 80, 112)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    d.rectangle((0, 0, w, 32), FLAME)
    text(d, (w / 2, 17), 'REPORT', CHALK, 'black', 24)
    for k in range(9):
        d.line((14, 54 + k * 14, w - 14 - 34 * (k % 3 == 2), 54 + k * 14), '#8a8c8e', 3)
    d.line([(20 + t, 200 - 9 * math.sin(t * .22)) for t in range(0, 70, 3)], '#2f4a9a', 3)


for k, lines in enumerate((('Bruno the cat', 'likes tuna', ''), ('Who took', 'my helmet?', 'Lund'), ('School visit', 'Friday 10:00', ''))):
    @cell(f'note{k}', 80, 80)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', '#f0cfc6', '#dfe8ea')[k])
        for j, t in enumerate(lines):
            text(d, (12, 34 + j * 38), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)


for k, name in enumerate(('ORTEGA', 'LUND', 'BAY', 'IMANI', 'ROOK', 'SPARE')):
    plate(f'name{k}', name, COAL, CHALK, 100, 28, 'black')
for name, words, back in (('s_engines', 'ENGINES', FLAME), ('s_gear', 'TURNOUT ROOM', COAL), ('s_day', 'DAY ROOM', SMOKE), ('s_watch', 'WATCH ROOM', FLAME), ('s_exit', 'EXIT', '#1f7a4a')):
    plate(name, words, back, CHALK, 200, 44)


if __name__ == '__main__':
    save('fire_signs')
