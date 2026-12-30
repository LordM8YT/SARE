"""Signs, pictures and screens for City Hall. python3 city_signs.py writes tex/city_signs.png."""
from signkit import *

SEA, DEEP, CLAY, BRASS, IVORY, SAND, LEAF = '#1d6f7a', '#123f47', '#a8583e', '#c9a45a', '#f4ecda', '#e8cf9f', '#5d8a5a'


def lighthouse(d, x, y, h, bands=CLAY):
    """Its foot in the middle at x, y."""
    w = h * .13
    d.polygon([(x - w, y), (x + w, y), (x + w * .62, y - h * .78), (x - w * .62, y - h * .78)], IVORY)
    for k in range(3):
        a, b = k * .26 + .06, k * .26 + .19
        q = lambda t: w * (1 - .49 * t)
        d.polygon([(x - q(a), y - h * a), (x + q(a), y - h * a), (x + q(b), y - h * b), (x - q(b), y - h * b)], bands)
    d.rectangle((x - w * .9, y - h * .8, x + w * .9, y - h * .77), DEEP)
    d.rectangle((x - w * .5, y - h * .9, x + w * .5, y - h * .8), '#ffe39a')
    d.polygon([(x - w * .75, y - h * .9), (x + w * .75, y - h * .9), (x, y - h)], bands)


def waves(d, x0, x1, y, rows, c, step=30, gap=16):
    for j in range(rows):
        d.line([(x, y + j * gap + 5 * math.sin(x / step * math.pi + j * 1.6)) for x in range(int(x0), int(x1) + 1, 4)], c, 4)


@cell('seal', 200, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.ellipse((6, 6, w - 6, h - 6), BRASS)
    d.ellipse((16, 16, w - 16, h - 16), DEEP)
    d.ellipse((74, 74, w - 74, h - 74), SAND, BRASS, 6)
    round_text(im, w / 2, h / 2, 154, 'CITY OF PORT MERIDIAN', IVORY, 42)
    round_text(im, w / 2, h / 2, 154, 'EST. 1868', BRASS, 34, math.pi, True)
    for k in range(9):
        a = math.pi + math.pi * k / 8
        d.line((w / 2 + 62 * math.cos(a), 216 + 62 * math.sin(a), w / 2 + 106 * math.cos(a), 216 + 106 * math.sin(a)), BRASS, 5)
    lighthouse(d, w / 2, 236, 128)
    d.chord((82, 82, w - 82, h - 82), 20, 160, SEA)
    waves(d, 112, 288, 250, 3, IVORY)


@cell('mural_town', 560, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f3cf97')
    d.ellipse((w * .5 - 70, 60, w * .5 + 70, 200), '#f7ecd0')
    d.polygon([(0, h)] + [(x, 190 - 60 * math.sin(x * .0042 + .5) - 14 * math.sin(x * .021)) for x in range(0, w + 1, 8)] + [(w, h)], '#d79a6a')
    d.polygon([(0, h)] + [(x, 226 - 34 * math.sin(x * .006 + 2.2)) for x in range(0, w + 1, 8)] + [(w, h)], '#a8683e')
    r = random.Random(4)
    x = 60
    while x < w - 150:                                      # the town between the hills and the water
        b, t = r.choice((34, 46, 58)), r.randint(40, 150 if abs(x - w / 2) < 330 else 80)
        c = r.choice((IVORY, '#e9b98a', '#d87f5a', '#7fa8a2', '#efdcb4'))
        d.rectangle((x, 262 - t, x + b, 270), c)
        d.rectangle((x - 3, 257 - t, x + b + 3, 264 - t), DEEP if r.random() < .5 else CLAY)
        for j in range(int(t // 22)):
            for i in range(b // 16):
                d.rectangle((x + 7 + i * 16, 272 - t + j * 22, x + 14 + i * 16, 283 - t + j * 22), '#355a60')
        x += b + r.choice((4, 10, 20))
    d.rectangle((w / 2 - 80, 200, w / 2 + 80, 270), IVORY)    # City Hall itself
    d.polygon([(w / 2 - 88, 202), (w / 2 + 88, 202), (w / 2, 168)], '#e8d9b4')
    d.pieslice((w / 2 - 36, 128, w / 2 + 36, 206), 180, 360, '#4f8d80')
    d.line((w / 2, 104, w / 2, 130), BRASS, 5)
    for k in range(6):
        d.rectangle((w / 2 - 66 + 25 * k, 212, w / 2 - 58 + 25 * k, 268), '#c9b48a')
    d.rectangle((0, 268, w, h), SEA)
    waves(d, 0, w, 284, 4, '#5aa0a4', 44)
    lighthouse(d, w - 74, 286, 210)
    for x, q in ((150, 60), (330, 40), (760, 52), (910, 74)):
        d.polygon([(x - q * .6, 300), (x + q * .7, 300), (x + q * .45, 300 + q * .28), (x - q * .4, 300 + q * .28)], DEEP)
        d.polygon([(x, 298), (x, 298 - q), (x - q * .5, 298)], IVORY)
        d.polygon([(x + 5, 298), (x + 5, 298 - q * .85), (x + q * .55, 298)], '#e8b48a')


@cell('mural_work', 380, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#cfdfd2')
    for k in range(16):
        a = math.pi * (1 + k / 16)
        if k % 2:
            d.polygon([(w / 2, 300), (w / 2 + 900 * math.cos(a), 300 + 900 * math.sin(a)), (w / 2 + 900 * math.cos(a + .196), 300 + 900 * math.sin(a + .196))], '#e6e6c8')
    for x, t in ((40, 150), (640, 170)):                      # cranes over the harbour
        d.rectangle((x + 20, 300 - t, x + 32, 320), CLAY)
        d.polygon([(x - 20, 300 - t), (x + 110, 270 - t), (x + 110, 280 - t), (x - 20, 312 - t)], CLAY)
        d.line((x + 100, 280 - t, x + 100, 230), INK, 3)
        d.rectangle((x + 78, 230, x + 122, 262), SEA)
    for k, (coat, hair, skin) in enumerate((('#1b3150', HAIRS[0], SKINS[3]), ('#c9602c', HAIRS[2], SKINS[0]), (IVORY, HAIRS[1], SKINS[4]), ('#4f7a4a', HAIRS[3], SKINS[1]), ('#d9a93c', HAIRS[4], SKINS[2]))):
        person(d, 150 + k * 116, 196 + 18 * (k % 2), 44, skin, hair, coat)
    d.rectangle((0, h - 40, w, h), DEEP)
    text(d, (w / 2, h - 20), 'MANY HANDS, ONE HARBOUR', IVORY, 'black', 28)


@cell('mural_bay', 340, 180)
def _(d, w, h, im):
    for y in range(0, 210, 6):
        t = y / 210
        d.rectangle((0, y, w, y + 6), tuple(int(a + (b - a) * t) for a, b in zip((92, 132, 160), (246, 190, 140))))
    d.ellipse((w * .3 - 52, 124, w * .3 + 52, 228), '#fff0c8')
    d.rectangle((0, 206, w, h), '#2f6f80')
    waves(d, 0, w, 226, 9, '#6fa6ac', 60)
    waves(d, w * .3 - 60, w * .3 + 60, 220, 8, '#ffe2b0', 20)
    d.polygon([(w * .55, h), (w * .66, 250), (w * .8, 222), (w, 200), (w, h)], '#4a6a50')
    d.polygon([(w * .7, h), (w * .84, 286), (w, 262), (w, h)], '#33503f')
    lighthouse(d, w * .82, 236, 170)


for k, (name, years, skin, hair, coat, back) in enumerate((
        ('A. MARSH', '1868-1889', 0, 4, '#23262b', '#4a3a2c'), ('J. ADEYEMI', '1931-1952', 4, 3, '#2c3f5a', '#3c5048'),
        ('C. DUVAL', '1974-1990', 1, 1, '#6a2a34', '#50465c'), ('P. SANTORO', '2009-2021', 2, 0, '#355048', '#5a4a34'))):
    @cell(f'head{k}', 116, 150)
    def _(d, w, h, im, name=name, years=years, skin=skin, hair=hair, coat=coat, back=back):
        d.rectangle((0, 0, w, h), back)
        d.ellipse((16, 6, w - 16, 226), tuple(min(255, int(back[i:i + 2], 16) + 34) for i in (1, 3, 5)))
        person(d, w / 2, 104, 48, SKINS[skin], HAIRS[hair], coat)
        d.line([(w / 2 - 44, 170), (w / 2, 226), (w / 2 + 44, 170)], BRASS, 7)
        d.ellipse((w / 2 - 15, 214, w / 2 + 15, 244), BRASS)
        d.rectangle((0, h - 54, w, h), BRASS)
        text(d, (w / 2, h - 36), name, INK, 'serif', 27, most=w - 16)
        text(d, (w / 2, h - 14), 'Mayor ' + years, INK, 'text', 18)


@cell('directory', 170, 240)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.rectangle((0, 0, w, 74), CLAY)
    text(d, (w / 2, 38), 'WHERE TO GO', IVORY, 'black', 42)
    for k, (a, b, way) in enumerate((('Enquiries', 'straight ahead', 0), ('Job Centre', 'on the left', -1), ('ID and licences', 'on the left', -1), ('Council chamber', 'on the right', 1), ("Mayor's office", 'on the right', 1), ('Ceremony room', 'at the back', 0))):
        y = 112 + k * 62
        d.line((16, y + 32, w - 16, y + 32), '#2f646c', 2)
        text(d, (70, y - 8), a, IVORY, 'bold', 28, 'lm')
        text(d, (70, y + 17), b, BRASS, 'text', 20, 'lm')
        c = 38
        d.polygon({0: [(c - 14, y + 8), (c + 14, y + 8), (c, y - 16)], -1: [(c + 10, y - 14), (c + 10, y + 14), (c - 14, y)], 1: [(c - 10, y - 14), (c - 10, y + 14), (c + 14, y)]}[way], BRASS)


JOBS = (('POLICE', 'Serve the city', '#1b3150', '#8fb4e0'), ('AMBULANCE', 'Every minute counts', '#a8302a', '#f4d8cc'), ('MECHANIC', 'Keep them running', '#c9702c', '#f6e2bc'),
        ('TAXI', 'Know every street', '#d9a020', '#fbf0c8'), ('COURIER', 'Doors and parcels', '#3f7a5a', '#dbe9d4'))


def sign_of(d, k, x, y, r, c, b):
    if k == 0:
        star(d, x, y, r, c, 7, .72)
        star(d, x, y, r * .5, b)
    elif k == 1:
        d.rectangle((x - r * .3, y - r * .85, x + r * .3, y + r * .85), c)
        d.rectangle((x - r * .85, y - r * .3, x + r * .85, y + r * .3), c)
    elif k == 2:
        star(d, x, y, r, c, 9, .78)
        d.ellipse((x - r * .38, y - r * .38, x + r * .38, y + r * .38), b)
    elif k == 3:
        d.rounded_rectangle((x - r, y - r * .1, x + r, y + r * .5), r * .15, c)
        d.polygon([(x - r * .6, y - r * .05), (x - r * .38, y - r * .5), (x + r * .38, y - r * .5), (x + r * .62, y - r * .05)], c)
        d.rectangle((x - r * .24, y - r * .74, x + r * .24, y - r * .54), c)
        for s in (-.55, .55):
            d.ellipse((x + r * (s - .2), y + r * .3, x + r * (s + .2), y + r * .7), b, c, max(2, int(r * .1)))
    else:
        d.polygon([(x - r * .8, y - r * .45), (x, y - r * .8), (x + r * .8, y - r * .45), (x, y - r * .1)], c)
        d.polygon([(x - r * .8, y - r * .36), (x - r * .05, y - r * .02), (x - r * .05, y + r * .8), (x - r * .8, y + r * .45)], c)
        d.polygon([(x + r * .8, y - r * .36), (x + r * .05, y - r * .02), (x + r * .05, y + r * .8), (x + r * .8, y + r * .45)], c)


for k, (name, line, c, b) in enumerate(JOBS):
    @cell(f'job{k}', 130, 186)
    def _(d, w, h, im, k=k, name=name, line=line, c=c, b=b):
        d.rectangle((0, 0, w, h), b)
        d.rectangle((0, 262, w, h), c)
        text(d, (w / 2, 40), 'JOIN US', c, 'black', 40)
        sign_of(d, k, w / 2, 160, 88, c, b)
        text(d, (w / 2, 298), name, 'white', 'black', 42, most=w - 24)
        text(d, (w / 2, 338), line, b, 'bold', 23, most=w - 24)


@cell('vacancies', 280, 158)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f4f1e6')
    d.rectangle((0, 0, w, 52), SEA)
    text(d, (18, 26), 'VACANCIES TODAY', IVORY, 'black', 32, 'lm')
    text(d, (w - 18, 26), 'Job Centre', SAND, 'serif', 26, 'rm')
    for k, (name, line, c, b) in enumerate(JOBS):
        y = 60 + k * 50
        d.rounded_rectangle((12, y, w - 12, y + 44), 8, 'white')
        sign_of(d, k, 40, y + 22, 18, c, 'white')
        text(d, (74, y + 22), name.capitalize(), INK, 'bold', 26, 'lm')
        text(d, (232, y + 22), line, '#5a6a6a', 'text', 20, 'lm', 196)
        d.rounded_rectangle((w - 120, y + 7, w - 22, y + 37), 8, c)
        text(d, (w - 71, y + 22), 'Apply', 'white', 'bold', 19)


@cell('kiosk', 130, 196)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    text(d, (w / 2, 42), 'FIND A JOB', IVORY, 'black', 40)
    for k, (name, line, c, b) in enumerate(JOBS):
        y = 84 + k * 56
        d.rounded_rectangle((16, y, w - 16, y + 48), 8, c)
        sign_of(d, k, 46, y + 24, 18, 'white', c)
        text(d, (76, y + 24), name.capitalize(), 'white', 'bold', 26, 'lm')
    text(d, (w / 2, h - 16), 'Touch to begin', SAND, 'text', 20)


@cell('fees', 260, 158)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.rectangle((0, 0, w, 50), CLAY)
    text(d, (18, 25), 'ID AND LICENCES', IVORY, 'black', 30, 'lm')
    for k, (a, b) in enumerate((('ID card', 'Window 1'), ('Driving licence', 'Window 2'), ('Business permit', 'Window 3'), ('Boat and fishing', 'Window 3'), ('Change of name', 'Window 4'))):
        text(d, (18, 82 + k * 49), a, IVORY, 'text', 29, 'lm')
        text(d, (w - 18, 82 + k * 49), b, SAND, 'bold', 27, 'rm')


@cell('queue', 190, 118)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    text(d, (w / 2, 32), 'NOW SERVING', BRASS, 'black', 30)
    text(d, (w / 2, 112), 'C 41', IVORY, 'black', 110)
    d.rectangle((0, 182, w, h), SEA)
    text(d, (w / 2, 209), 'Window 2', IVORY, 'bold', 32)


@cell('agenda', 280, 158)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f4f1e6')
    d.rectangle((0, 0, w, 54), DEEP)
    text(d, (18, 27), 'COUNCIL MEETING', IVORY, 'black', 32, 'lm')
    text(d, (w - 18, 27), '19:00', SAND, 'bold', 30, 'rm')
    for k, t in enumerate(('Minutes of the last meeting', 'Lights along the harbour', 'More parking at the beach', 'Night bus to the hills', 'Questions from the public')):
        y = 84 + 47 * k
        d.ellipse((18, y - 17, 52, y + 17), CLAY if k == 1 else SEA)
        text(d, (35, y), str(k + 1), 'white', 'black', 24)
        text(d, (68, y), t, INK, 'bold' if k == 1 else 'text', 28, 'lm')
        if k < 1:
            text(d, (w - 20, y), 'done', LEAF, 'bold', 24, 'rm')


@cell('vote', 280, 158)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    text(d, (w / 2, 34), 'LIGHTS ALONG THE HARBOUR', SAND, 'black', 32, most=w - 30)
    for k, (t, n, c) in enumerate((('FOR', 6, '#5fae7a'), ('AGAINST', 2, '#c9604a'), ('NOT PRESENT', 1, '#8a9a9a'))):
        x = 16 + k * 178
        d.rounded_rectangle((x, 66, x + 168, 236), 10, '#1c5560')
        text(d, (x + 84, 138), str(n), c, 'black', 116)
        text(d, (x + 84, 214), t, IVORY, 'bold', 21)
    d.rounded_rectangle((16, 250, w - 16, 302), 10, '#5fae7a')
    text(d, (w / 2, 276), 'CARRIED', 'white', 'black', 32)


@cell('records', 230, 144)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f0f3f1')
    d.rectangle((0, 0, w, 36), SEA)
    text(d, (14, 18), 'Citizen register', IVORY, 'bold', 20, 'lm')
    d.rectangle((16, 52, 130, 196), '#cddadb')
    person(d, 73, 110, 32, SKINS[1], HAIRS[1], SEA)
    d.rectangle((16, 206, 130, 236), CLAY)
    text(d, (73, 221), 'Print card', 'white', 'bold', 18)
    for k in range(8):
        d.rectangle((146, 52 + k * 28, w - 14, 74 + k * 28), 'white' if k % 2 else '#dfe8e6')
        d.line((156, 63 + k * 28, 156 + rnd.randint(50, 120), 63 + k * 28), '#50666a', 5)
        d.line((320, 63 + k * 28, 320 + rnd.randint(30, 100), 63 + k * 28), SEA, 5)


@cell('plan', 300, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#efe7d2')
    d.polygon([(0, 270), (120, 262), (260, 300), (420, 286), (w, 320), (w, h), (0, h)], '#9cc4c8')
    waves(d, 20, w - 20, 332, 3, '#7fb0b6', 26)
    r = random.Random(8)
    for i in range(9):
        for j in range(4):
            x, y = 20 + i * 64, 48 + j * 54
            if y + 44 > 256:
                continue
            d.rectangle((x, y, x + 52, y + 42), r.choice(('#e2a884', '#e8cd94', '#a8c49a', '#d9d0bc', '#c9b0c4')), '#8a7a62', 2)
            for q in range(r.randint(1, 3)):
                a, b = x + 6 + q * 15, y + r.randint(6, 18)
                d.rectangle((a, b, a + 10, b + r.randint(10, 18)), '#7a6a54')
    d.line((0, 30, w, 44), '#b8604a', 7)
    d.ellipse((338, 146, 402, 210), '#a8c49a', '#8a7a62', 2)
    d.rectangle((w - 180, h - 56, w - 10, h - 10), IVORY, INK, 2)
    text(d, (w - 95, h - 40), 'PORT MERIDIAN', INK, 'black', 18)
    text(d, (w - 95, h - 21), 'City plan, sheet 4', INK, 'text', 15)


@cell('eyes', 90, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), 'white')
    for t, y, q in (('E', 48, 84), ('F P', 112, 56), ('T O Z', 160, 42), ('L P E D', 198, 32), ('P E C F D', 228, 25), ('E D F C Z P', 253, 20), ('F E L O P Z D', 274, 15)):
        text(d, (w / 2, y), t, INK, 'black', q)
    d.line((14, 214, w - 14, 214), CLAY, 3)


@cell('idcard', 150, 100)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#dcebe8')
    d.rectangle((0, 0, w, 44), SEA)
    text(d, (w / 2, 22), 'CITY OF PORT MERIDIAN', IVORY, 'black', 21)
    person(d, 57, 104, 26, SKINS[2], HAIRS[0], CLAY)
    d.rectangle((0, 176, w, h), SEA)
    text(d, (114, 74), 'SAMPLE', CLAY, 'black', 32, 'lm')
    for k in range(4):
        d.line((114, 104 + k * 20, 200 + (k * 37) % 70, 104 + k * 20), '#50666a', 6)


@cell('charter', 130, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#ead9b0')
    d.rectangle((8, 8, w - 9, h - 9), None, '#a8874e', 3)
    text(d, (w / 2, 42), 'City Charter', '#4a3018', 'hand', 38)
    text(d, (w / 2, 74), 'the 3rd of May, 1868', '#4a3018', 'hand', 20)
    r = random.Random(3)
    for k in range(13):
        d.line([(x, 100 + k * 13 + r.uniform(-2, 2)) for x in range(26, w - 26 - r.randint(0, 40), 6)], '#5a4024', 2)
    for k in range(3):
        d.line([(30 + k * 62 + q * 5, 288 + 9 * math.sin(q * 1.7 + k)) for q in range(9)], '#2a2438', 3)
    d.ellipse((w - 78, h - 62, w - 34, h - 18), '#9a2a22')


@cell('vows', 130, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), IVORY)
    d.rectangle((10, 10, w - 11, h - 11), None, BRASS, 3)
    text(d, (w / 2, 54), 'Getting married?', CLAY, 'hand', 32)
    for s in (-1, 1):
        d.ellipse((w / 2 + s * 24 - 44, 92, w / 2 + s * 24 + 44, 180), None, BRASS, 9)
    for k, t in enumerate(('Every day', 'from noon to six.', 'Ask at Enquiries.')):
        text(d, (w / 2, 224 + 32 * k), t, INK, 'serif', 25)


for k, (big, small, a, b) in enumerate((('NEW IN TOWN?', 'Five first steps', '#cfe2da', SEA), ('OPEN A SHOP', 'Permits made simple', '#f2d9a4', CLAY), ('YOUR HARBOUR', 'Have your say', '#c3d6e2', '#2c4766'))):
    @cell(f'leaflet{k}', 90, 126)
    def _(d, w, h, im, big=big, small=small, a=a, b=b, k=k):
        d.rectangle((0, 0, w, h), a)
        d.rectangle((0, h - 60, w, h), b)
        text(d, (w / 2, 30), big, b, 'black', 27, most=w - 14)
        if k == 0:
            star(d, 90, 116, 62, b, 4, .3)
            star(d, 90, 116, 34, IVORY, 4, .4, math.pi / 4)
        elif k == 1:
            d.rectangle((40, 96, 140, 172), IVORY)
            for i in range(5):
                d.rectangle((34 + i * 23, 70, 56 + i * 23, 100), (b, 'white')[i % 2])
        else:
            lighthouse(d, 90, 184, 126)
        text(d, (w / 2, h - 38), small, 'white', 'bold', 18, most=w - 10)
        text(d, (w / 2, h - 15), 'City Hall', SAND, 'serif', 18)


@cell('form', 90, 126)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbf8f0')
    d.rectangle((0, 0, w, 34), SEA)
    text(d, (w / 2, 17), 'APPLICATION', IVORY, 'black', 21)
    for k in range(7):
        d.rectangle((14, 50 + k * 27, w - 14, 68 + k * 27), None, '#8a9a9a', 2)
        d.line((20, 59 + k * 27, 20 + (k * 37) % 90, 59 + k * 27), '#39508a', 3)


for k, lines in enumerate((('Ribbon and', 'scissors for', 'Saturday'), ('Dome lamp 3', 'blinks again', ''), ('Cake for Ines', 'at 14:00', 'shhh!'))):
    @cell(f'note{k}', 80, 100)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', IVORY, '#cfe2da')[k])
        for j, t in enumerate(lines):
            text(d, (12, 40 + j * 40), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)

for k, (big, small, c) in enumerate((('LOST CAT', 'Answers to Captain', '#c9602c'), ('BEACH CLEAN-UP', 'Sunday at ten', SEA), ('CHOIR', 'needs two basses', '#6a4a7a'), ('BIKE FOR SALE', 'nearly new', LEAF))):
    @cell(f'notice{k}', 86, 118)
    def _(d, w, h, im, big=big, small=small, c=c, k=k):
        d.rectangle((0, 0, w, h), ('white', '#e2efe8', '#f6ecd0', 'white')[k])
        text(d, (w / 2, 30), big, c, 'black', 30, most=w - 16)
        x, y = w / 2, 122
        if k == 0:
            d.ellipse((x - 48, y - 30, x + 48, y + 50), c)
            for s in (-1, 1):
                d.polygon([(x + s * 46, y - 52), (x + s * 40, y + 6), (x + s * 8, y - 24)], c)
                d.ellipse((x + s * 20 - 8, y - 4, x + s * 20 + 8, y + 12), '#f7e3a8')
        elif k == 1:
            waves(d, 24, w - 24, y - 20, 4, c, 18)
        elif k == 2:
            for i in range(3):
                d.ellipse((34 + i * 40, y + 20 - i * 12, 58 + i * 40, y + 40 - i * 12), c)
                d.line((56 + i * 40, y + 30 - i * 12, 56 + i * 40, y - 40 - i * 12), c, 5)
        else:
            for s in (-1, 1):
                d.ellipse((x + s * 40 - 30, y - 10, x + s * 40 + 30, y + 50), None, c, 6)
            d.line([(x - 40, y + 20), (x - 12, y - 22), (x + 28, y - 22), (x + 40, y + 20)], c, 6)
        text(d, (w / 2, h - 32), small, INK, 'bold', 20, most=w - 12)


@cell('rota', 190, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), 'white')
    text(d, (w / 2, 24), 'WHO IS WHERE THIS WEEK', SEA, 'black', 24)
    for j in range(5):
        d.line((14, 70 + 37 * j, 90, 70 + 37 * j), INK, 5)
        for i in range(5):
            d.rectangle((106 + i * 53, 54 + 37 * j, 152 + i * 53, 86 + 37 * j), ('#dfe8e6', '#8fc0b8', '#f2d9a4')[(i * 2 + j) % 3])


@cell('clock', 128, 128)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), IVORY)
    for k in range(12):
        a = math.tau * k / 12
        r = 88 if k % 3 == 0 else 98
        d.line((w / 2 + r * math.sin(a), h / 2 - r * math.cos(a), w / 2 + 116 * math.sin(a), h / 2 - 116 * math.cos(a)), DEEP, 11 if k % 3 == 0 else 5)
    for a, r, t in ((math.tau * (10.15 / 12), 58, 12), (math.tau * (9 / 60), 92, 7)):
        d.line((w / 2 - 16 * math.sin(a), h / 2 + 16 * math.cos(a), w / 2 + r * math.sin(a), h / 2 - r * math.cos(a)), DEEP, t)
    d.ellipse((w / 2 - 10, h / 2 - 10, w / 2 + 10, h / 2 + 10), CLAY)


for k, name in enumerate(('R. FINCH', 'A. OSEI', 'T. NAKANO', 'L. BRANDT', 'MAYOR', 'S. RIVERA', 'E. KAUR', 'D. MOREAU', 'G. WEST')):
    plate(f'seat{k}', name, CLAY if k == 4 else DEEP, IVORY, 120, 30, 'black')
plate('s_jobs', 'JOB CENTRE', SEA, IVORY, 230, 44, 'black')
plate('s_permits', 'ID AND LICENCES', SEA, IVORY, 260, 44, 'black')
plate('s_council', 'COUNCIL CHAMBER', CLAY, IVORY, 270, 44, 'black')
plate('s_office', "MAYOR'S OFFICE", CLAY, IVORY, 250, 44, 'black')
plate('s_mayor', 'THE MAYOR', CLAY, IVORY, 200, 44, 'black')
plate('s_meeting', 'MEETING ROOM', DEEP, IVORY, 230, 44, 'black')
plate('s_ceremony', 'CEREMONY ROOM', CLAY, IVORY, 250, 44, 'black')
plate('s_records', 'RECORDS', DEEP, IVORY, 200, 44, 'black')
plate('s_staff', 'STAFF ONLY', '#35343c', IVORY, 200, 44, 'black')
plate('s_exit', 'EXIT', '#12804a', '#ffffff', 130, 48, 'black')
for k in range(5):
    @cell(f't{k}', 56, 56)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), DEEP)
        d.ellipse((8, 8, w - 8, h - 8), None, BRASS, 5)
        text(d, (w / 2, h / 2), str(k + 1), IVORY, 'serif', 72)


if __name__ == '__main__':
    save('city_signs')
