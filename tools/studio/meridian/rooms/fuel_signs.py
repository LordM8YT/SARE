"""Signs, posters and car goods for the Pit Stop, the shop in both fuel stations. All brands are made up. python3 fuel_signs.py writes tex/fuel_signs.png."""
from signkit import *

COAL, AMBER, CREAM_, ROAD, LEAF, SEA, BRICK = '#262b31', '#f2b632', '#f6efdf', '#4a5058', '#3f8f56', '#1f8f93', '#c8452f'


def check(d, x0, y0, x1, side, rows=2, a=COAL, b='#ffffff'):
    for i in range(math.ceil((x1 - x0) / side)):
        for j in range(rows):
            d.rectangle((x0 + i * side, y0 + j * side, min(x1, x0 + (i + 1) * side), y0 + (j + 1) * side), a if (i + j) % 2 else b)


def nozzle(d, x, y, s, c, dark):
    """A fuel nozzle, its spout to the left; s is about half its length."""
    d.line([(x - s, y + s * .25), (x - s * .62, y - s * .28), (x - s * .1, y - s * .28)], dark, int(s * .17), 'curve')
    d.rounded_rectangle((x - s * .2, y - s * .5, x + s * .6, y - s * .05), int(s * .14), c)
    d.polygon([(x + s * .3, y - s * .2), (x + s * .6, y - s * .2), (x + s * .78, y + s * .72), (x + s * .46, y + s * .72)], c)
    d.line([(x + s * .05, y - s * .05), (x + s * .1, y + s * .36), (x + s * .44, y + s * .42)], dark, int(s * .08), 'curve')


@cell('logo', 330, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    d.rectangle((0, h - 40, w, h), '#ffffff')
    check(d, 0, h - 40, w, 20)
    nozzle(d, 74, 66, 50, AMBER, '#ffffff')
    text(d, (140, 68), 'PIT STOP', AMBER, 'black', 108, 'lm', w - 160)


def hanging(name, words, back=COAL, front='#ffffff', wide=210):
    @cell(name, wide, 52)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((0, h - 12, w, h), AMBER)
        text(d, (w / 2, h / 2 - 5), words, front, 'black', 60, most=w - 40)


hanging('s_road', 'FOR THE CAR', wide=270)
hanging('s_coffee', 'COFFEE & BITES', '#5a3322', wide=300)
hanging('s_drinks', 'COLD DRINKS', '#1f5f9f', wide=280)
hanging('s_snacks', 'SNACKS', BRICK)
hanging('s_pantry', 'PANTRY', SEA)
hanging('s_pay', 'PAY FOR FUEL HERE', wide=340)
plate('s_staff', 'STAFF ONLY', '#a8281f', '#ffffff', 220, 44, 'black')
plate('s_wc', 'RESTROOM', COAL, '#ffffff', 200, 44, 'black')
plate('s_exit', 'EXIT', '#12804a', '#ffffff', 130, 48, 'black')

# --- Goods for the car ----------------------------------------------------------------------------------------------------------

for k, (words, sub, a, b) in enumerate((('GLIDE', '5W-30', '#1d4a86', AMBER), ('GLIDE', '10W-40', '#a81e22', '#ffffff'), ('GRIT', 'GEAR OIL', COAL, '#7de83c'))):
    @cell(f'oil{k}', 70, 84)
    def _(d, w, h, im, words=words, sub=sub, a=a, b=b):
        d.rectangle((0, 0, w, h), a)
        d.polygon([(0, h * .52), (w, h * .3), (w, h * .5), (0, h * .74)], b)
        text(d, (w / 2, 30), words, b, 'black', 46, most=w - 14)
        text(d, (w / 2, h - 24), sub, '#ffffff', 'black', 30, most=w - 14)

for k, (words, sub, a, b) in enumerate((('CLEAR VIEW', 'SCREEN WASH', '#2f86e0', '#ffffff'), ('ICE COLD', 'COOLANT', '#2fa36a', '#ffffff'))):
    @cell(f'wash{k}', 84, 96)
    def _(d, w, h, im, words=words, sub=sub, a=a, b=b, k=k):
        d.rectangle((0, 0, w, h), b)
        d.rectangle((0, 0, w, 70), a)
        text(d, (w / 2, 36), words, b, 'black', 34, most=w - 14)
        if k:
            for i in range(6):
                t = i * math.pi / 3
                d.line((w / 2, 118, w / 2 + 34 * math.cos(t), 118 + 34 * math.sin(t)), a, 8)
        else:
            d.pieslice((22, 84, w - 22, 200), 180, 360, '#bfe0f4', a, 5)
            d.line((w / 2, 142, w - 52, 100), COAL, 7)
        text(d, (w / 2, h - 22), sub, COAL, 'black', 25, most=w - 12)

for k, (words, sub, a) in enumerate((('BULB KIT', 'H4  H7  P21', AMBER), ('FUSES', '40 PIECES', '#4fb3a9'), ('JUMP LEADS', '3 METERS', BRICK), ('FIRST AID', 'FOR THE CAR', '#2f8f56'))):
    @cell(f'kit{k}', 96, 80)
    def _(d, w, h, im, words=words, sub=sub, a=a, k=k):
        d.rectangle((0, 0, w, h), a)
        d.rectangle((0, h - 44, w, h), COAL)
        text(d, (w / 2, 28), words, COAL if k < 2 else '#ffffff', 'black', 36, most=w - 16)
        text(d, (w / 2, h - 22), sub, '#ffffff', 'bold', 24, most=w - 16)
        x, y = w / 2, 82
        if k == 0:
            d.ellipse((x - 24, y - 26, x + 14, y + 26), '#fff8d8', COAL, 4)
            d.rectangle((x + 10, y - 14, x + 38, y + 14), COAL)
        elif k == 1:
            for i, c in enumerate((BRICK, '#2470b8', '#e8c81e', LEAF)):
                d.rounded_rectangle((x - 66 + i * 34, y - 18, x - 40 + i * 34, y + 14), 5, c)
        elif k == 2:
            for s, c in ((-1, '#1a1c1f'), (1, AMBER)):
                d.arc((x - 40 + 14 * s, y - 26, x + 40 + 14 * s, y + 26), 0, 360, c, 9)
        else:
            d.rectangle((x - 9, y - 27, x + 9, y + 27), '#ffffff')
            d.rectangle((x - 27, y - 9, x + 27, y + 9), '#ffffff')

for k, (a, words) in enumerate((('#e58a9a', 'COCONUT'), ('#4a8fc9', 'SEA BREEZE'), (AMBER, 'VANILLA'))):
    @cell(f'air{k}', 60, 84)                            # little fish that smell of something
    def _(d, w, h, im, a=a, words=words):
        d.rectangle((0, 0, w, h), '#f4f1ea')
        d.rectangle((0, 0, w, 34), COAL)
        text(d, (w / 2, 17), 'FRESH FISH', '#ffffff', 'black', 20, most=w - 10)
        d.polygon([(w * .7, 88), (w - 10, 58), (w - 10, 118)], a)
        d.ellipse((12, 56, w * .8, 120), a)
        d.ellipse((28, 76, 40, 88), '#ffffff')
        d.ellipse((31, 79, 37, 85), COAL)
        d.arc((44, 70, 70, 106), 270, 90, '#ffffff', 4)
        text(d, (w / 2, h - 20), words, COAL, 'black', 20, most=w - 10)


@cell('map', 60, 110)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#8fc4d0')
    d.polygon([(30, 90), (84, 76), (104, 130), (88, 196), (40, 204), (18, 150)], '#e6d6a4')
    d.line([(36, 100), (62, 130), (56, 170), (84, 184)], BRICK, 6, 'curve')
    d.line([(28, 146), (62, 130), (98, 120)], AMBER, 6, 'curve')
    d.rectangle((0, 0, w, 62), COAL)
    text(d, (w / 2, 22), 'ROAD MAP', '#ffffff', 'black', 25, most=w - 10)
    text(d, (w / 2, 46), 'MERIDIAN', AMBER, 'bold', 18, most=w - 10)


# --- On the walls ---------------------------------------------------------------------------------------------------------------

@cell('mural', 640, 170)
def _(d, w, h, im):
    for y in range(h):
        t = y / h
        d.line((0, y, w, y), tuple(int(a + (b - a) * min(1, t * 1.7)) for a, b in zip((240, 138, 74), (252, 222, 160))))
    d.ellipse((880, 60, 1050, 230), '#fff1c4')
    d.rectangle((0, 196, w, h), '#2f8f98')
    for k in range(26):
        x, y = rnd.uniform(700, w), rnd.uniform(200, 250)
        d.line((x, y, x + rnd.uniform(20, 70), y), '#f8dca0', 3)
    d.polygon([(0, 120), (150, 70), (300, 130), (430, 100), (640, 196), (720, h), (0, h)], '#a8583a')
    d.polygon([(0, 170), (180, 130), (360, 196), (560, 230), (640, h), (0, h)], '#7a3d2c')
    d.polygon([(0, 262), (420, 246), (820, 268), (w, 236), (w, 306), (820, 326), (420, 312), (0, 326)], ROAD)
    for k in range(17):
        x = 20 + k * 78
        y = 294 - 14 * math.sin(k * .42)
        d.line((x, y, x + 40, y - 2), '#ffe9a8', 5)
    d.polygon([(0, 326), (420, 312), (820, 326), (w, 306), (w, h), (0, h)], '#d9b070')
    auto(d, 'sports', 560, 296, 210, BRICK)
    auto(d, 'pickup', 130, 300, 190, SEA)
    for x, s in ((90, 1.0), (1180, 1.2), (1090, .8)):
        d.line([(x, 330), (x + 6 * s, 250), (x + 22 * s, 330 - 190 * s)], '#4a2e20', int(11 * s), 'curve')
        for i in range(7):
            t = math.pi * (1 + i / 6)
            cx, cy = x + 22 * s, 330 - 190 * s
            d.line([(cx, cy), (cx + 36 * s * math.cos(t), cy + 30 * s * math.sin(t) - 8), (cx + 66 * s * math.cos(t), cy + 26 * s * math.sin(t) + 20)], '#2f5a3a', int(9 * s), 'curve')
    text(d, (430, 54), 'TAKE THE LONG WAY', '#ffffff', 'black', 66, most=700)


@cell('menu', 280, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    check(d, 0, 0, w, 14)
    text(d, (30, 62), 'FILL UP', AMBER, 'black', 46, 'lm')
    for k, (a, b) in enumerate((('Drip coffee', '1.80'), ('Latte', '2.60'), ('Hot dog', '3.00'), ('Croissant', '2.20'), ('Slush', '1.50'))):
        text(d, (30, 116 + k * 44), a, '#f4e8d4', 'bold', 32, 'lm')
        text(d, (w - 30, 116 + k * 44), b, '#f4e8d4', 'black', 32, 'rm')


def poster(name, big, small, a, b, draw):
    @cell(name, 150, 212)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), a)
        draw(d, w, h)
        text(d, (w / 2, 52), big, b, 'black', 62, most=w - 28)
        text(d, (w / 2, h - 42), small, b, 'bold', 28, most=w - 28)
        d.rectangle((8, 8, w - 9, h - 9), None, b, 4)


def tyre(d, w, h):
    d.ellipse((50, 100, 250, 300), '#1a1c1f')
    d.ellipse((92, 142, 208, 258), '#c9ced2')
    for i in range(5):
        t = math.tau * i / 5 + .3
        d.line((150, 200, 150 + 54 * math.cos(t), 200 + 54 * math.sin(t)), '#54595f', 14)
    d.arc((38, 88, 262, 312), 200, 300, '#ffffff', 6)


def pumps(d, w, h):
    for x, c in ((70, BRICK), (160, '#ffffff')):
        d.rounded_rectangle((x, 130, x + 70, 320), 12, c, COAL, 5)
        d.rectangle((x + 12, 150, x + 58, 190), COAL)
        d.ellipse((x + 12, 82, x + 58, 128), '#fff1c4', COAL, 5)


def washing(d, w, h):
    auto(d, 'compact', 45, 290, 210, AMBER)
    r = random.Random(3)
    for _ in range(40):
        x, y, s = r.uniform(40, 260), r.uniform(100, 300), r.uniform(5, 18)
        d.ellipse((x - s, y - s, x + s, y + s), None, '#ffffff', 3)


poster('p_tyre', 'SOFT TIRES?', 'AIR IS FREE OUTSIDE', '#1f5f8f', '#ffffff', tyre)
poster('p_pumps', 'SINCE 1954', 'SAME PUMPS, NEW COFFEE', '#f0d8a0', COAL, pumps)
poster('p_wash', 'BUG SEASON', 'SCREEN WASH 2 FOR 5.00', '#1f8f93', '#ffffff', washing)


@cell('pumps', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#10151a')
    text(d, (14, 24), 'PUMPS', AMBER, 'black', 28, 'lm')
    for k, (state, sum_, c) in enumerate((('FREE', '0.00', LEAF), ('FILLING', '23.40', AMBER), ('PAY', '41.75', BRICK), ('FREE', '0.00', LEAF))):
        x, y = 12 + (k % 2) * 232, 48 + (k // 2) * 124
        d.rounded_rectangle((x, y, x + 222, y + 114), 10, '#222a32', c, 5)
        text(d, (x + 40, y + 57), str(k + 1), '#ffffff', 'black', 68)
        text(d, (x + 208, y + 34), state, c, 'black', 28, 'rm')
        text(d, (x + 208, y + 78), sum_, '#ffffff', 'black', 42, 'rm')


@cell('found', 150, 60)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#e8d8b0')
    text(d, (w / 2, 40), 'LOST & FOUND', COAL, 'black', 38, most=w - 20)
    text(d, (w / 2, 86), 'mostly fuel caps', BRICK, 'hand', 32)


@cell('claw', 200, 60)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#d85a8a')
    text(d, (w / 2, h / 2), 'GRAB A CRAB', '#ffffff', 'black', 58, most=w - 50)


@cell('restkey', 90, 44)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#ffffff')
    text(d, (w / 2, 30), 'RESTROOM KEY', COAL, 'black', 26, most=w - 14)
    text(d, (w / 2, 62), 'bring back the hubcap', BRICK, 'hand', 22, most=w - 10)


if __name__ == '__main__':
    save('fuel_signs')
