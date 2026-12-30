"""Goods, posters and screens for the Quickmoon 24/7. All brands are made up. python3 shop_signs.py writes tex/shop_signs.png."""
from signkit import *

NIGHT, MOON, CORAL, SEA, LEAF, SKY, SAND = '#28206a', '#ffd83d', '#e2553c', '#1f8f93', '#3f8f56', '#4a8fc9', '#f3e2bf'


def moon(d, x, y, r, front, back):
    d.ellipse((x - r, y - r, x + r, y + r), front)
    d.ellipse((x - r * .35, y - r * 1.05, x + r * 1.35, y + r * .65), back)


def fan(d, w, h, cx, cy, a, b, rays=16):
    d.rectangle((0, 0, w, h), a)
    for k in range(rays):
        t, u = 2 * math.pi * k / rays, 2 * math.pi * (k + .5) / rays
        d.polygon([(cx, cy), (cx + 900 * math.cos(t), cy + 900 * math.sin(t)), (cx + 900 * math.cos(u), cy + 900 * math.sin(u))], b)


# --- Goods: the four corners keep the colour of the pack, its sides are drawn with it ---------------------------------------

for k, (words, a, b, c) in enumerate((('WAVERS', '#e8b021', '#c22f28', '#fff4d0'), ('TIDE CRISPS', '#2c6fb8', '#1d4a86', '#ffffff'), ('DUNE PUFFS', '#e07a2c', '#a8461c', '#fff0c8'),
                                      ('SEA SALT', '#2f8f84', '#1c5f5a', '#ffffff'), ('HOT REEF', '#c02c2a', '#7a1518', '#ffe27a'), ('LIME KICK', '#6fa534', '#42701c', '#ffffff'),
                                      ('CORN LOOPS', '#f0cf3e', '#d0791e', '#5a2a10'), ('ONION RINGS', '#7a4a9a', '#4d2a68', '#ffffff'))):
    @cell(f'bag{k}', 92, 124)
    def _(d, w, h, im, words=words, a=a, b=b, c=c, k=k):
        fan(d, w, h, w / 2, h * .62, a, a)
        d.pieslice((-60, h * .5, w + 60, h * 1.7), 180, 360, b)
        r = random.Random(k)
        for _ in range(9):
            x, y, s = r.uniform(30, w - 30), r.uniform(h * .62, h * .9), r.uniform(14, 26)
            d.ellipse((x - s, y - s * .7, x + s, y + s * .7), ('#f0c25a', '#e6a83c', '#f6d67c')[_ % 3], '#b87420', 2)
        d.ellipse((14, 34, w - 14, 124), b)
        for j, part in enumerate(words.split()):
            text(d, (w / 2, (79 if ' ' not in words else 62 + 36 * j)), part, c, 'black', 40, most=w - 44)
        d.rectangle((0, 0, w, 14), b)
        d.rectangle((0, h - 12, w, h), b)

for k, (words, a, b, c) in enumerate((('MORNING REEF', '#2c6fb8', '#f4c53a', '#ffffff'), ('OAT HARBOR', '#c98d4a', '#f7ead0', '#4a2a14'), ('STAR HOOPS', '#c02c2a', '#ffd83d', '#ffffff'), ('RICE CAKES', '#5a9a4a', '#f2f6e4', '#ffffff'),
                                      ('PASTA SHELLS', '#1f5f8f', '#f0d79a', '#ffffff'), ('SALT CRACKERS', '#d8b23c', '#8a2a20', '#5a1a14'), ('TEA 40 BAGS', '#2f6f5a', '#e8ddb8', '#ffffff'), ('PANCAKE MIX', '#e58a9a', '#fff3e0', '#7a1f38'))):
    @cell(f'pack{k}', 88, 124)
    def _(d, w, h, im, words=words, a=a, b=b, c=c, k=k):
        d.rectangle((0, 0, w, h), a)
        d.ellipse((18, 112, w - 18, 226), b)
        r = random.Random(k + 40)
        for _ in range(14):
            t, q, s = r.uniform(0, 6.3), r.uniform(0, 1) ** .5, r.uniform(7, 12)
            x, y = w / 2 + 50 * q * math.cos(t), 170 + 38 * q * math.sin(t)
            d.ellipse((x - s, y - s, x + s, y + s), ('#e0a040', '#c97f30', '#d8b060')[_ % 3], '#8a5520', 2)
        for j, part in enumerate(words.split(' ', 1)):
            text(d, (w / 2, 34 + 36 * j), part, c, 'black', 38, most=w - 26)
        text(d, (w / 2, 98), 'FAMILY PACK' if k % 2 else 'NEW RECIPE', c, 'bold', 15)

DRINKS = (('MOON COLA', '#a81e22', '#ffffff'), ('FIZZO', '#e88a1e', '#ffffff'), ('LEMON TIDE', '#e6c81e', '#2f6f2a'), ('VOLT', '#15171c', '#7de83c'), ('BLUE REEF', '#2470b8', '#ffffff'),
          ('ICED TEA', '#b8763a', '#fff3d8'), ('LIME SODA', '#4a9a3c', '#ffffff'), ('SPARK', '#dfe6ea', '#c02c2a'))
for k, (words, a, c) in enumerate(DRINKS):
    @cell(f'can{k}', 168, 88)
    def _(d, w, h, im, words=words, a=a, c=c, k=k):
        d.rectangle((0, 0, w, h), a)
        for s in (0, w // 2):                       # twice round, so every side shows the name
            d.line([(s + x, h * .78 + 12 * math.sin(x * .0374 * 1) - x * 0) for x in range(0, w // 2 + 1, 6)], c, 7)
            for j, part in enumerate(words.split()):
                text(d, (s + w / 4, (h * .42 if ' ' not in words else h * (.26 + .28 * j))), part, c, 'black', 46, most=w / 2 - 34)

for k, (words, a, c) in enumerate((('TOMATO SOUP', '#c02c2a', '#fff3d8'), ('SWEET CORN', '#3f8f56', '#ffe27a'), ('TUNA', '#1f5f8f', '#ffffff'), ('BEANS', '#1f8f93', '#ffffff'), ('PEACHES', '#e88a4a', '#ffffff'))):
    @cell(f'tin{k}', 150, 66)
    def _(d, w, h, im, words=words, a=a, c=c):
        d.rectangle((0, 0, w, h), a)
        d.rectangle((0, 10, w, 18), c)
        d.rectangle((0, h - 18, w, h - 10), c)
        for s in (0, w // 2):
            for j, part in enumerate(words.split()):
                text(d, (s + w / 4, h * (.5 if ' ' not in words else .36 + .27 * j)), part, c, 'black', 32, most=w / 2 - 20)

for k, (words, a, b, c) in enumerate((('MOONBAR', NIGHT, MOON, '#ffffff'), ('CRUNCHO', '#c02c2a', '#ffd83d', '#ffffff'), ('NUTTY', '#c98d4a', '#5a2a10', '#fff3d8'), ('MINTIES', '#dff0ea', '#1f8f93', '#1f6f6a'),
                                      ('BERRY GUM', '#d85a8a', '#8a1f4a', '#ffffff'), ('TOFFEE', '#e8b84a', '#7a3a10', '#5a2a10'), ('COCOA', '#4a2a1c', '#d8a860', '#f0d8a8'), ('FRUITIES', '#5a9a4a', '#ffd83d', '#ffffff'))):
    @cell(f'bar{k}', 108, 38)
    def _(d, w, h, im, words=words, a=a, b=b, c=c):
        d.rectangle((0, 0, w, h), a)
        d.polygon([(30, h), (62, 0), (92, 0), (60, h)], b)
        text(d, (w / 2 + 8, h / 2), words, c, 'black', 36, most=w - 50)

for k, (words, sub, a, b) in enumerate((('NOODLE BOWL', 'CHICKEN', '#e8b84a', '#c02c2a'), ('NOODLE BOWL', 'SHRIMP', '#f0e8d8', '#1f8f93'), ('DISH SOAP', 'LEMON', '#e6d43c', '#2f6f2a'), ('LAUNDRY', 'FRESH SEA', '#2470b8', '#ffffff'),
                                        ('SHAMPOO', 'COCONUT', '#e58a9a', '#ffffff'), ('PET FOOD', 'WITH FISH', '#5a9a4a', '#ffffff'), ('PAPER', '8 ROLLS', '#cfe2ee', '#2c4f8a'), ('WIPES', 'SOFT', '#f4f1ea', '#8a5a9a'))):
    @cell(f'home{k}', 84, 100)
    def _(d, w, h, im, words=words, sub=sub, a=a, b=b):
        d.rectangle((0, 0, w, h), a)
        d.ellipse((24, 104, w - 24, 188), b)
        moon(d, w / 2, 146, 22, a, b)
        for j, part in enumerate(words.split()):
            text(d, (w / 2, 30 + 32 * j), part, b, 'black', 34, most=w - 22)
        text(d, (w / 2, 92), sub, b, 'bold', 17, most=w - 22)

for k, (words, a, b, c) in enumerate((('HARBOR LIFE', '#e8b89a', '#7a2f3a', '#7a2f3a'), ('WHEELS', '#2b3034', '#e2553c', '#ffffff'), ('TIDE', '#8fc4d0', '#1d4a86', '#ffffff'), ('GARDEN', '#b8d09a', '#3f6f3a', '#2f5a2c'),
                                      ('PIXEL', '#4d2a68', '#7de8d0', '#ffffff'), ('KITCHEN', '#f0d8a8', '#c02c2a', '#c02c2a'), ('SURF', '#f0a04a', '#1f5f8f', '#ffffff'), ('HOMES', '#d8d4ca', '#4a5a6a', '#2b3a4a'))):
    @cell(f'mag{k}', 84, 112)
    def _(d, w, h, im, words=words, a=a, b=b, c=c, k=k):
        for y in range(h):
            f_ = y / h
            d.line((0, y, w, y), tuple(int(p * (1 - f_ * .35)) for p in Image.new('RGB', (1, 1), a).getpixel((0, 0))))
        if k in (0, 5):
            person(d, w / 2, 120, 36, SKINS[k % 5], HAIRS[k % 5], b)
        elif k == 1:
            d.rounded_rectangle((20, 130, w - 20, 168), 12, b)
            d.polygon([(48, 132), (64, 106), (112, 106), (130, 132)], b)
            for x in (50, 118):
                d.ellipse((x - 15, 154, x + 15, 184), '#0e0f11')
        elif k == 4:
            for i in range(60):
                x, y = 12 * rnd.randint(2, 11), 12 * rnd.randint(7, 15)
                d.rectangle((x, y, x + 11, y + 11), (b, '#e2553c', MOON)[i % 3])
        else:
            for i in range(4):
                d.pieslice((-20 + i * 14, 110 + i * 16, w + 30 - i * 18, 300), 180, 360, (b, '#f4efe0')[i % 2])
            d.ellipse((108, 60, 144, 96), MOON)
        text(d, (w / 2, 26), words, c, 'black', 40, most=w - 14)
        for i in range(3):
            d.rectangle((10, h - 40 + i * 11, 10 + (90, 70, 110)[i], h - 35 + i * 11), c)


@cell('daily', 96, 122)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#ece7da')
    text(d, (w / 2, 22), 'The Meridian Post', INK, 'serif', 24, most=w - 14)
    d.line((8, 40, w - 8, 40), INK, 2)
    text(d, (w / 2, 58), 'NEW ROOMS OPEN AT', INK, 'bold', 17, most=w - 18)
    text(d, (w / 2, 78), 'THE HOSPITAL', INK, 'black', 22, most=w - 18)
    d.rectangle((10, 96, w - 10, 160), '#8a949a')
    d.rectangle((60, 112, 130, 160), '#dfe2e0')
    text(d, (95, 134), 'H', TEAL, 'black', 34)
    for c in range(3):
        for i in range(11):
            d.line((10 + 61 * c, 170 + i * 7, 10 + 61 * c + rnd.choice((52, 52, 40)), 170 + i * 7), '#77736a', 2)


for k, (a, top, words) in enumerate((('#e8d8b0', '#c9803a', 'HAM & CHEESE'), ('#e8d8b0', '#5a9a4a', 'EGG & CRESS'), ('#e8d8b0', '#c86a5a', 'SHRIMP'))):
    @cell(f'sandwich{k}', 90, 74)
    def _(d, w, h, im, a=a, top=top, words=words):
        d.rectangle((0, 0, w, h), a)
        for i in range(4):
            y = 26 + i * 19
            d.rectangle((0, y, w, y + 11), (top, '#f6efdc', '#7ab04a', '#f2c95a')[i])
        d.rectangle((26, 92, w - 26, 132), NIGHT)
        text(d, (w / 2, 112), words, 'white', 'bold', 19, most=w - 62)

for k, (a, b, words) in enumerate((('#1f5f5a', '#e8a04a', 'CURRY RICE'), ('#8a2a20', '#f0d8a0', 'PASTA BOX'), ('#3a4a2c', '#8ab84a', 'GREEN SALAD'))):
    @cell(f'meal{k}', 116, 84)
    def _(d, w, h, im, a=a, b=b, words=words, k=k):
        d.rectangle((0, 0, w, h), '#16181b')
        d.rounded_rectangle((8, 8, w - 8, h - 8), 14, a)
        r = random.Random(k + 9)
        for i in range(90):
            x, y, s = r.uniform(22, w - 22), r.uniform(22, h - 22), r.uniform(5, 13)
            d.ellipse((x - s, y - s * .7, x + s, y + s * .7), (b, '#f4ead0', '#c8502c', '#5f9a3a')[i % 4 if i % 5 else 0])
        d.rectangle((0, h / 2 - 20, w, h / 2 + 20), MOON)
        text(d, (w / 2, h / 2), words, NIGHT, 'black', 27, most=w - 24)

# --- Signs --------------------------------------------------------------------------------------------------------------------

@cell('logo', 420, 96)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), NIGHT)
    moon(d, 92, h / 2, 62, MOON, NIGHT)
    text(d, (180, h / 2 - 4), 'Quickmoon', 'white', 'black', 104, 'lm', 440)
    d.rounded_rectangle((640, 40, w - 26, h - 40), 20, MOON)
    text(d, ((640 + w - 26) / 2, h / 2), '24/7', NIGHT, 'black', 70)


def hanging(name, words, back, front='#ffffff', wide=210):
    @cell(name, wide, 52)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((0, h - 12, w, h), MOON)
        text(d, (w / 2, h / 2 - 5), words, front, 'black', 60, most=w - 40)


hanging('s_snacks', 'SNACKS', CORAL)
hanging('s_pantry', 'PANTRY', SEA)
hanging('s_home', 'HOME', LEAF)
hanging('s_drinks', 'COLD DRINKS', '#1f5f9f', wide=300)
hanging('s_coffee', 'HOT COFFEE', '#5a3322', wide=300)
hanging('s_fresh', 'FRESH TODAY', LEAF, wide=300)
hanging('s_ice', 'ICE CREAM', '#4a9fc9', wide=240)
hanging('s_cash', 'CASH', '#1c6f4a', wide=150)
hanging('s_pay', 'PLEASE PAY HERE', NIGHT, wide=300)
plate('s_staff', 'STAFF ONLY', '#a8281f', '#ffffff', 220, 44, 'black')
plate('s_wc', 'TOILET', NIGHT, '#ffffff', 160, 44, 'black')
plate('s_exit', 'EXIT', '#12804a', '#ffffff', 130, 48, 'black')


@cell('prices', 512, 14)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f7f5ee')
    for k in range(13):
        x = 8 + k * w / 13
        d.rectangle((x, 2, x + 58, h - 3), MOON if k % 4 == 1 else 'white', '#b8b4a8')
        text(d, (x + 29, h / 2), f'{rnd.randint(1, 9)}.{rnd.choice((29, 49, 79, 99))}', '#c02c2a' if k % 4 == 1 else INK, 'black', 20)


@cell('coffee', 280, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#33211a')
    text(d, (30, 40), 'COFFEE TO GO', MOON, 'black', 46, 'lm')
    for k, (a, b) in enumerate((('Black', '2.00'), ('Latte', '2.80'), ('Cappuccino', '2.80'), ('Hot cocoa', '2.50'), ('Tea', '1.80'))):
        text(d, (30, 100 + k * 46), a, '#f4e8d4', 'bold', 34, 'lm')
        text(d, (w - 30, 100 + k * 46), b, '#f4e8d4', 'black', 34, 'rm')
        d.line((270, 112 + k * 46, w - 120, 112 + k * 46), '#6a4a3a', 2)


@cell('hotfood', 280, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CORAL)
    text(d, (30, 40), 'HOT ALL NIGHT', 'white', 'black', 46, 'lm')
    for k, (a, b) in enumerate((('Hot dog', '3.00'), ('Chili dog', '3.50'), ('Pretzel', '2.20'), ('Slush S', '1.50'), ('Slush L', '2.50'))):
        text(d, (30, 100 + k * 46), a, 'white', 'bold', 34, 'lm')
        text(d, (w - 30, 100 + k * 46), b, MOON, 'black', 34, 'rm')


for k, (big, small, a, b) in enumerate((('2 FOR 1', 'CROISSANTS BEFORE 9', SAND, '#8a4a1c'), ('BRAIN FREEZE', 'SLUSH FROM 1.50', '#2470b8', '#ffffff'), ('MOON COLA', 'COLDER THAN SPACE', '#a81e22', '#ffffff'), ('OPEN', 'ALL DAY. ALL NIGHT.', NIGHT, MOON))):
    @cell(f'poster{k}', 150, 212)
    def _(d, w, h, im, big=big, small=small, a=a, b=b, k=k):
        fan(d, w, h, w / 2, 230, a, tuple(int(v * .93) for v in Image.new('RGB', (1, 1), a).getpixel((0, 0))))
        if k == 0:
            for x, y in ((95, 210), (190, 260)):
                for i in range(5):
                    t = math.pi * (1.1 + i * .2)
                    s = 34 - abs(i - 2) * 8
                    d.ellipse((x + 62 * math.cos(t) - s, y + 50 * math.sin(t) - s + 30, x + 62 * math.cos(t) + s, y + 50 * math.sin(t) + s + 30), ('#d08a3a', '#c07828')[i % 2], '#8a4a1c', 3)
        elif k == 1:
            d.polygon([(95, 190), (205, 190), (190, 330), (110, 330)], '#f4f8fa')
            d.pieslice((85, 120, 215, 260), 180, 360, '#e2553c')
            d.line((165, 150, 190, 90), MOON, 12)
        elif k == 2:
            d.rounded_rectangle((100, 130, 200, 320), 16, '#c8242a', '#f0f0f0', 5)
            d.line([(104, 280 - x * 1.0) if False else (104 + x, 270 - 50 * math.sin(x * .034)) for x in range(0, 93, 6)], 'white', 14)
            for i in range(24):
                x, y = rnd.uniform(106, 194), rnd.uniform(140, 312)
                d.ellipse((x, y, x + 6, y + 8), '#f0b0b0')
        else:
            moon(d, w / 2, 220, 88, MOON, a)
            for i in range(26):
                star(d, rnd.uniform(10, w - 10), rnd.uniform(100, 340), rnd.uniform(3, 8), '#fff3c0')
        text(d, (w / 2, 54), big, b, 'black', 70, most=w - 26)
        text(d, (w / 2, h - 46), small, b, 'bold', 30, most=w - 26)


@cell('till', 200, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0f4')
    d.rectangle((0, 0, 150, h), 'white')
    for k, (a, b) in enumerate((('Moon Cola', '1.99'), ('Wavers', '2.49'), ('Hot dog', '3.00'))):
        text(d, (8, 24 + k * 26), a, INK, 'text', 17, 'lm')
        text(d, (142, 24 + k * 26), b, INK, 'bold', 17, 'rm')
    text(d, (142, 200), '7.48', NIGHT, 'black', 42, 'rm')
    for i in range(4):
        for j in range(4):
            d.rounded_rectangle((160 + i * 59, 12 + j * 57, 212 + i * 59, 62 + j * 57), 8, (SKY, CORAL, LEAF, MOON, SEA)[(i * 3 + j) % 5])


@cell('atm', 170, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0f4a3a')
    text(d, (w / 2, 44), 'HALYARD BANK', 'white', 'black', 34, most=w - 40)
    for k, t in enumerate(('Take out cash', 'Balance', 'Change code')):
        d.rounded_rectangle((40, 80 + k * 52, w - 40, 122 + k * 52), 8, '#1f8f6a')
        text(d, (w / 2, 101 + k * 52), t, 'white', 'bold', 24)


@cell('cctv', 220, 136)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0a0c0e')
    for k in range(4):
        x, y = 6 + (k % 2) * 218, 6 + (k // 2) * 134
        d.rectangle((x, y, x + 210, y + 126), '#59635f')
        d.polygon([(x, y + 126), (x + 70, y + 50), (x + 150, y + 50), (x + 210, y + 126)], '#8d9791')
        for i in range(3):
            a = 24 + i * 60
            d.polygon([(x + a, y + 110), (x + a + 16, y + 40), (x + a + 34, y + 40), (x + a + 30, y + 110)], '#39423f')
        text(d, (x + 8, y + 14), f'CAM {k + 1}  03:12', '#e8f4ee', 'bold', 14, 'lm')


@cell('records', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f2f4f6')
    d.rectangle((0, 0, w, 36), NIGHT)
    text(d, (14, 18), 'Orders this week', 'white', 'bold', 20, 'lm')
    for k in range(9):
        d.rectangle((14, 50 + k * 27, w - 200, 70 + k * 27), '#dde3ea' if k % 2 else '#ffffff')
        d.line((24, 60 + k * 27, 24 + rnd.randint(60, 180), 60 + k * 27), '#5a6470', 5)
    for k in range(6):
        v = rnd.randint(40, 200)
        d.rectangle((w - 180 + k * 28, h - 20 - v, w - 160 + k * 28, h - 20), (SKY, CORAL)[k % 2])


@cell('rota', 200, 140)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), 'white')
    text(d, (w / 2, 24), 'WHO WORKS WHEN', NIGHT, 'black', 26)
    for i in range(7):
        text(d, (90 + i * 44, 58), 'MTWTFSS'[i], INK, 'bold', 20)
        for j in range(5):
            d.rectangle((70 + i * 44, 74 + j * 38, 110 + i * 44, 108 + j * 38), ('#ffffff', '#f7d774', '#a9c4dc', '#e3b79a')[rnd.randrange(4)], '#c8c4ba')
    for j, n in enumerate(('Rolf', 'Ines', 'Tomo', 'Ada', 'Lee')):
        text(d, (10, 91 + j * 38), n, INK, 'hand', 24, 'lm')


for k, lines in enumerate((('Milk', 'Eggs x 40', 'Cups!', 'Ice'), ('Fridge 4', 'hums again', 'call Ines'), ('Delivery', 'Tuesday 6:00', 'back door'))):
    @cell(f'note{k}', 80, 100)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#fff2a8', '#f6f3ea', '#cfe6f0')[k])
        for j, t in enumerate(lines):
            text(d, (14, 36 + j * 38), t, '#2c3f6a', 'hand', 30, 'lm', w - 24)


@cell('wash', 110, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#dff0f2')
    text(d, (w / 2, 34), 'WASH YOUR', SEA, 'black', 34)
    text(d, (w / 2, 72), 'HANDS', SEA, 'black', 44)
    d.rounded_rectangle((70, 150, 150, 230), 30, '#e8c3a2')
    for k in range(4):
        d.rounded_rectangle((72 + k * 20, 112, 88 + k * 20, 170), 8, '#e8c3a2')
    for k in range(12):
        x, y, r = rnd.uniform(40, 180), rnd.uniform(110, 270), rnd.uniform(6, 15)
        d.ellipse((x - r, y - r, x + r, y + r), '#ffffff', '#9fd0d8', 3)


if __name__ == '__main__':
    save('shop_signs')
