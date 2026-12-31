"""Pictures, rugs and papers for the homes. python3 home_signs.py writes tex/home_signs.png."""
from signkit import *

SAND, SKY, CORAL, NIGHT, LEAF, CLAY, CHALK = '#e8d6ae', '#a9d0d6', '#e07a5a', '#1c2540', '#5f7f4a', '#b8623f', '#f4efe2'


def hills(d, w, h, lines, seed):
    r = random.Random(seed)
    for y, c in lines:
        a, b, p = r.uniform(.02, .06), r.uniform(1, 3), r.uniform(0, 6)
        d.polygon([(0, h), *((x, h * (y + a * math.sin(x / w * b * 6 + p) + a * .4 * math.sin(x / w * 23 + p))) for x in range(0, w + 8, 8)), (w, h)], c)


@cell('art_shapes', 190, 260)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.ellipse((60, 60, 290, 290), CORAL)
    d.pieslice((80, 210, 340, 470), 90, 270, NIGHT)
    d.rectangle((210, 210, 330, 470), SAND)
    d.arc((110, 260, 330, 480), 0, 180, '#2f6f74', 14)
    d.line((40, 420, 340, 130), '#23262b', 5)


@cell('art_sea', 330, 210)
def _(d, w, h, im):
    for y in range(h // 2 + 20):
        t = y / (h / 2)
        d.line((0, y, w, y), tuple(int(a + (b - a) * min(1, t)) for a, b in zip((86, 122, 158), (246, 196, 140))))
    d.ellipse((400, 150, 470, 220), '#fff1cc')
    d.rectangle((0, 218, w, h), '#3f7886')
    r = random.Random(4)
    for _ in range(420):
        y = r.uniform(220, h)
        q = (y - 214) / 14
        x = r.gauss(435, 60 + q * 5) if r.random() < .5 else r.uniform(0, w)
        d.line((x - q, y, x + q, y), r.choice(('#f2c79a', '#5f97a0', '#2f6270')), max(1, int(q / 8)))
    d.polygon([(150, 235), (150, 110), (215, 225)], CHALK)
    d.polygon([(144, 228), (144, 130), (100, 224)], '#ead9b6')
    d.polygon([(90, 238), (226, 238), (205, 258), (110, 258)], '#6b3b2a')


@cell('art_hills', 190, 260)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f3d9b0')
    d.ellipse((210, 70, 310, 170), CORAL)
    hills(d, w, h, ((.42, '#c9a58a'), (.52, '#9a8f8a'), (.62, '#6f7f80'), (.74, '#3f5a58'), (.87, '#23393a')), 8)


@cell('art_ink', 190, 260)
def _(d, w, h, im):
    r = random.Random(12)
    d.rectangle((0, 0, w, h), '#ece5d6')
    for k in range(9):
        x, y = 190 + r.uniform(-20, 20), 470
        a, bend = r.uniform(-.5, .5), r.uniform(-.12, .12)
        for s in range(20):
            nx, ny = x + 17 * math.sin(a), y - 17 * math.cos(a)
            d.line((x, y, nx, ny), '#2f4a3e', 4)
            if s > 4:
                for q in (-1, 1):
                    b = a + q * 1.0
                    d.polygon([(x, y), (x + 26 * math.sin(b - .3), y - 26 * math.cos(b - .3)), (x + 44 * math.sin(b), y - 44 * math.cos(b)), (x + 26 * math.sin(b + .3), y - 26 * math.cos(b + .3))], '#4f7060')
            x, y, a = nx, ny, a + bend


@cell('art_city', 420, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), NIGHT)
    r = random.Random(7)
    d.ellipse((600, 30, 690, 120), '#f3dfae')
    for layer, c in enumerate(('#33406a', '#273154', '#10162a')):
        x = -20
        while x < w:
            q, t = r.randint(40, 90), r.randint(60, 190) - layer * 30
            d.rectangle((x, h - 60 - t, x + q, h), c)
            for a in range(int(q / 14)):
                for b in range(int(t / 18)):
                    if r.random() < .33:
                        d.rectangle((x + 5 + a * 14, h - 54 - t + b * 18, x + 11 + a * 14, h - 46 - t + b * 18), ('#f7c667', '#ffe6ac')[a % 2])
            x += q + r.randint(0, 12)


@cell('art_blocks', 300, 300)
def _(d, w, h, im):
    r = random.Random(21)
    d.rectangle((0, 0, w, h), '#e9dfc8')
    for j in range(4):
        for i in range(4):
            x, y, c = 24 + i * 139, 24 + j * 139, r.sample((NIGHT, CORAL, '#2f6f74', '#d9a441', CLAY, '#f4efe2'), 2)
            d.rectangle((x, y, x + 135, y + 135), c[0])
            k, a = r.randrange(3), r.randrange(4) * 90
            if k == 0:
                d.pieslice((x, y, x + 135, y + 135), a, a + 180, c[1])
            elif k == 1:
                d.ellipse((x + 22, y + 22, x + 113, y + 113), c[1])
            else:
                d.polygon([(x, y), (x + 135, y), (x, y + 135)], c[1])


@cell('band', 150, 210)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#d9382e')
    for k in range(14):
        a, b = math.tau * k / 14, math.tau * (k + .5) / 14
        d.polygon([(150, 220), (150 + 500 * math.cos(a), 220 + 500 * math.sin(a)), (150 + 500 * math.cos(b), 220 + 500 * math.sin(b))], '#f2b33c')
    d.ellipse((60, 130, 240, 310), INK)
    d.ellipse((120, 190, 180, 250), '#d9382e')
    text(d, (w / 2, 60), 'LOW TIDE', INK, 'black', 60, most=270)
    text(d, (w / 2, 352), 'HARBOR SESSIONS', CHALK, 'black', 30, most=270)
    text(d, (w / 2, 390), 'SIDE A / SIDE B', CHALK, 'bold', 20)


@cell('surf', 150, 210)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f6dcae')
    d.ellipse((90, 60, 210, 180), CORAL)
    hills(d, w, h, ((.55, '#2f8a94'), (.68, '#1f6a78'), (.8, '#174f5e')), 3)
    d.polygon([(150, 250), (172, 330), (150, 400), (128, 330)], CHALK)
    d.line((150, 254, 150, 396), CORAL, 4)
    text(d, (w / 2, 34), 'PALM SHORE', '#174f5e', 'black', 38, most=270)


@cell('game', 150, 210)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#1a1236')
    for k in range(9):
        d.line((0, 260 + k * k * 2.2, w, 260 + k * k * 2.2), '#ff4fa3', 2)
        d.line((150, 250, -300 + k * 112, h), '#ff4fa3', 2)
    d.pieslice((70, 140, 230, 300), 180, 360, '#ffb02a')
    auto(d, 'sports', 78, 356, 150, '#3fd0d6')
    text(d, (w / 2, 60), 'NIGHT', '#3fd0d6', 'black', 60)
    text(d, (w / 2, 112), 'CIRCUIT', '#ff4fa3', 'black', 50)


@cell('kid1', 120, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbf7ec')
    d.rectangle((70, 80, 150, 150), None, '#c8452f', 6)
    d.line((60, 84, 110, 36, 160, 84), '#3a62b0', 7)
    d.rectangle((100, 110, 122, 150), '#7a4a2a')
    d.ellipse((186, 12, 226, 52), '#f2c21f')
    for k, c in enumerate(('#c8452f', '#3a8a4a', '#8a3ab0')):
        x = 20 + k * 16
        d.ellipse((x - 7, 100, x + 7, 114), None, c, 4)
        d.line((x, 114, x, 140), c, 4)
        d.line((x - 8, 124, x + 8, 124), c, 3)
    d.line((0, 153, w, 153), '#3a8a4a', 7)


@cell('kid2', 90, 120)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fdf3df')
    for k, c in enumerate(('#c8452f', '#e88a2a', '#f2c21f', '#3a8a4a', '#3a62b0')):
        d.arc((14 + k * 11, 50 + k * 11, 166 - k * 11, 202 - k * 11), 180, 360, c, 10)
    d.ellipse((66, 156, 126, 204), '#a8744a')
    d.ellipse((108, 138, 142, 172), '#a8744a')
    d.line((78, 200, 78, 224), '#a8744a', 7)
    d.line((112, 200, 112, 224), '#a8744a', 7)
    text(d, (90, 26), 'REX', '#3a62b0', 'hand', 34)


for n, (people, back) in enumerate((((0, 1, 2), '#a9c4cc'), ((3, 4), '#d9c49a'), ((1,), '#9fb48a'), ((2, 0, 4, 3), '#c4b2a4'))):
    @cell(f'photo{n}', 110, 80)
    def _(d, w, h, im, people=people, back=back, n=n):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((0, 104, w, h), '#7f9a5a' if n % 2 == 0 else '#e4d0a0')
        for k, p in enumerate(people):
            x = w * (k + 1) / (len(people) + 1)
            small = 16 if (n == 0 and k == 1) or (n == 3 and k > 1) else 23
            person(d, x, 78 + (23 - small) * 2, small, SKINS[p], HAIRS[(p + n) % 5], ('#c9553a', '#2f6f74', '#e4d6b4', '#2b3a55', '#d9a441')[p])


@cell('rug_east', 330, 210)
def _(d, w, h, im):
    for k, c in enumerate(('#6b2230', '#d9bd8a', '#2b3a55', '#d9bd8a', '#8a2f38', '#7a2832')):
        q = (0, 16, 24, 58, 64, 76)[k]
        d.rectangle((q, q, w - q, h - q), c)
    for k in range(22):
        for y in (41, h - 41):
            star(d, 50 + k * 26.6, y, 11, '#d9bd8a', 4, .4)
    for k in range(12):
        for x in (41, w - 41):
            star(d, x, 72 + k * 25, 11, '#d9bd8a', 4, .4)
    for q, c in ((130, '#d9bd8a'), (118, '#2b3a55'), (84, '#d9bd8a'), (74, '#8a2f38'), (40, '#c9774f'), (20, '#2b3a55')):
        d.polygon([(w / 2 - q * 1.6, h / 2), (w / 2, h / 2 - q), (w / 2 + q * 1.6, h / 2), (w / 2, h / 2 + q)], c)
    for x in (130, w - 130):
        for y in (118, h - 118):
            star(d, x, y, 30, '#d9bd8a', 8, .5)
            star(d, x, y, 16, '#2b3a55', 8, .5)


@cell('rug_soft', 270, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#e6dcc6')
    for k in range(-8, 16):
        d.line((k * 60, 0, k * 60 + 360, 360), '#5a5650', 5)
        d.line((k * 60 + 360, 0, k * 60, 360), '#5a5650', 5)


@cell('rug_lines', 270, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#e4d3b0')
    x = 0
    for q, c in ((40, '#c9774f'), (16, '#e4d3b0'), (12, '#2f6f74'), (30, '#e4d3b0'), (70, '#b8623f'), (10, '#f4efe2'), (50, '#2f6f74'), (16, '#e4d3b0'), (80, '#d9a441'), (14, '#e4d3b0'), (30, '#2b3a55'), (18, '#e4d3b0'), (60, '#c9774f'), (12, '#f4efe2'), (90, '#2f6f74')):
        d.rectangle((x, 0, x + q, h), c)
        x += q


@cell('rug_road', 270, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#7fae6a')
    d.rounded_rectangle((40, 40, w - 40, h - 40), 60, None, '#4a4d52', 44)
    d.rectangle((250, 44, 294, h - 44), '#4a4d52')
    for k in range(9):
        d.rectangle((90 + k * 42, 60, 110 + k * 42, 64), '#f2e6c0')
        d.rectangle((90 + k * 42, h - 64, 110 + k * 42, h - 60), '#f2e6c0')
    for x, y, c in ((130, 130, '#c8452f'), (190, 200, '#e8c94a'), (360, 130, '#3a62b0'), (420, 210, '#e88a2a')):
        d.rectangle((x - 24, y - 16, x + 24, y + 22), c)
        d.polygon([(x - 30, y - 16), (x + 30, y - 16), (x, y - 42)], '#7a4a2a')
    d.ellipse((330, 200, 390, 250), '#6fb4d0')


@cell('desktop', 210, 130)
def _(d, w, h, im):
    hills(d, w, h, ((-.2, '#274a6a'), (.5, '#2f6f74'), (.65, '#1f4a55'), (.82, '#132e3a')), 5)
    d.rectangle((150, 30, 390, 190), '#f1ecdf')
    d.rectangle((150, 30, 390, 50), '#c9553a')
    for k in range(6):
        d.rectangle((166, 66 + k * 19, 166 + (200, 170, 210, 120, 190, 90)[k], 74 + k * 19), '#9a958a')
    d.rectangle((0, h - 18, w, h), '#0c1a22')
    for k in range(6):
        d.rectangle((150 + k * 22, h - 15, 163 + k * 22, h - 3), ('#c9553a', '#d9a441', '#58c8a8')[k % 3])


@cell('list', 80, 110)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbf3c4')
    text(d, (w / 2, 24), 'Shopping', INK, 'hand', 30)
    for k, t in enumerate(('milk', 'eggs', 'coffee!!', 'new lock', 'cat food')):
        text(d, (22, 62 + k * 32), '- ' + t, '#2b3a75', 'hand', 26, 'lm')


@cell('bill', 80, 110)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbfaf5')
    d.rectangle((0, 0, w, 36), TEAL)
    text(d, (w / 2, 18), 'MERIDIAN POWER', CHALK, 'bold', 16, most=150)
    for k in range(7):
        d.rectangle((14, 54 + k * 16, 14 + (110, 80, 120, 60, 100, 118, 40)[k], 59 + k * 16), '#a9a69c')
    text(d, (w / 2, 192), 'PAST DUE', RED, 'black', 28)


@cell('calendar', 110, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbfaf5')
    hills(d, w, 130, ((-.2, '#8fc0cc'), (.55, '#e8d6ae'), (.75, '#3f8894')), 2)
    d.rectangle((0, 130, w, h), '#fbfaf5')
    text(d, (w / 2, 152), 'JANUARY', INK, 'black', 24)
    for k in range(31):
        text(d, (24 + (k + 4) % 7 * 29, 180 + (k + 4) // 7 * 21), str(k + 1), RED if (k + 4) % 7 == 6 else INK, 'text', 15)
    d.ellipse((104, 214, 132, 242), None, RED, 3)


@cell('magazine', 80, 105)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#2f6f74')
    text(d, (w / 2, 30), 'COAST', CHALK, 'black', 46, most=150)
    d.ellipse((30, 70, 130, 170), CORAL)
    d.rectangle((0, 130, w, 180), '#174f5e')
    text(d, (w / 2, 194), 'HOMES YOU WILL ENVY', CHALK, 'bold', 14, most=150)


@cell('worldmap', 330, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#b7d3d6')
    land = ([(60, 60), (190, 40), (230, 80), (180, 130), (150, 170), (110, 130), (70, 110)], [(170, 180), (225, 200), (215, 260), (185, 320), (165, 250)],
            [(300, 60), (380, 50), (390, 110), (320, 130)], [(300, 150), (390, 145), (420, 200), (380, 290), (340, 270), (310, 200)],
            [(400, 50), (560, 45), (610, 90), (560, 150), (500, 200), (440, 150), (400, 120)], [(530, 240), (600, 235), (615, 285), (545, 295)])
    for k, p in enumerate(land):
        d.polygon(p, ('#d9b46a', '#8fae6a', '#c9774f', '#d9c49a', '#a9b46a', '#c98a5a')[k])
    for k in range(1, 8):
        d.line((k * w / 8, 0, k * w / 8, h), '#9fc0c4', 1)
    for k in range(1, 5):
        d.line((0, k * h / 5, w, k * h / 5), '#9fc0c4', 1)
    for x, y in ((130, 90), (360, 90), (480, 120), (350, 200), (570, 262)):
        d.ellipse((x - 5, y - 5, x + 5, y + 5), RED)


@cell('spines', 200, 60)
def _(d, w, h, im):
    r, x = random.Random(8), 0
    while x < w:
        q = r.randint(8, 13)
        d.rectangle((x, 0, x + q, h), r.choice(('#c8452f', '#23262b', '#e4d6b4', '#2f6f74', '#d9a441', '#3a4a7a', '#8a3a5a', '#f1ecdf')))
        d.rectangle((x + q // 2 - 1, 16, x + q // 2 + 1, h - 30), r.choice(('#f4efe2', '#d9a441')))
        x += q + 1


for n, (a, b, t) in enumerate((('#d9382e', '#f2c21f', 'CRUNCH-O'), ('#2f6f74', '#f4efe2', 'OAT DAYS'), ('#e88a2a', '#7a2f38', 'CORN POPS'))):
    @cell(f'box{n}', 60, 90)
    def _(d, w, h, im, a=a, b=b, t=t):
        d.rectangle((0, 0, w, h), a)
        d.ellipse((14, 74, 106, 166), b)
        text(d, (w / 2, 38), t, b, 'black', 30, most=108)


if __name__ == '__main__':
    save('home_signs')
