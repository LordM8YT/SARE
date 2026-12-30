"""The signs, posters and screens of the hospital: tex/hospital_signs.png and .json.

python3 hospital_signs.py
Every name and patient here is made up. The mark is a white H on a wave: the red cross is a protected emblem.
"""
from signkit import *

DEEP, SEA, CORAL, SAND, SKY = '#0c5a60', '#1f8f93', '#e0704c', '#f3e7d3', '#2f7fc0'


def wave(d, x, y, w, colour, thick, count=2):
    p = [(x + w * t / 60, y - math.sin(t / 60 * math.tau * count) * w * .035) for t in range(61)]
    d.line(p, colour, thick, joint='curve')


@cell('mark', 300, 300)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.ellipse((8, 8, w - 8, h - 8), SAND)
    d.ellipse((22, 22, w - 22, h - 22), DEEP)
    for x in (w * .33, w * .67):
        d.rounded_rectangle((x - 34, h * .2, x + 34, h * .68), 8, 'white')
    d.rectangle((w * .33, h * .39, w * .67, h * .49), 'white')
    for k, c in enumerate((SEA, '#7fc4bf')):
        wave(d, w * .2, h * (.76 + .07 * k), w * .6, c, 14)


@cell('directory', 300, 424)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SAND)
    d.rectangle((0, 0, w, 130), DEEP)
    text(d, (w / 2, 48), 'MERIDIAN GENERAL', 'white', 'black', 44, most=w - 50)
    text(d, (w / 2, 96), 'Where do you need to go?', '#bfe0dc', 'text', 30)
    rows = (('A', 'Emergency', CORAL, '<'), ('B', 'X-ray', CORAL, '<'), ('C', 'Ward 1', SKY, '<'), ('D', 'Intensive care', SKY, '<'),
            ('E', 'Surgery', '#c58a1c', '^'), ('F', 'Laboratory', '#c58a1c', '^'), ('G', 'Waiting room', SEA, '>'), ('H', 'Pharmacy', SEA, '>'), ('I', 'Staff', '#6f7a80', '>'))
    for k, (a, words, c, way) in enumerate(rows):
        y = 176 + k * 76
        d.rounded_rectangle((26, y - 28, 82, y + 28), 10, c)
        text(d, (54, y), a, 'white', 'black', 40)
        text(d, (106, y), words, INK, 'bold', 36, 'lm')
        arrow = {'<': [(-16, 0), (12, -18), (12, 18)], '>': [(16, 0), (-12, -18), (-12, 18)], '^': [(0, -16), (-18, 12), (18, 12)]}[way]
        d.polygon([(w - 50 + a, y + b) for a, b in arrow], c)
        d.line((26, y + 38, w - 26, y + 38), '#d8c9b0', 2)


for key, words, back in (
        ('s_reception', 'RECEPTION', DEEP), ('s_emergency', 'EMERGENCY', CORAL), ('s_imaging', 'X-RAY', CORAL), ('s_waiting', 'WAITING ROOM', SEA),
        ('s_pharmacy', 'PHARMACY', SEA), ('s_ward', 'WARD 1', SKY), ('s_icu', 'INTENSIVE CARE', SKY), ('s_surgery', 'SURGERY', '#c58a1c'),
        ('s_lab', 'LABORATORY', '#c58a1c'), ('s_staff', 'STAFF ROOM', '#59656b'), ('s_doctor', 'DR. M. ADEYEMI', '#59656b'), ('s_entrance', 'MAIN ENTRANCE', DEEP)):
    plate(key, words, back, 'white')
plate('s_exit', 'EXIT', '#1c7a44', 'white', 128)
plate('s_rays', 'X-RAY IN USE', '#2a0f0d', '#ff5546', 200)
plate('s_theatre', 'OPERATING', '#2a0f0d', '#ff5546', 200)
plate('s_sterile', 'STERILE AREA', RED, 'white', 200)
plate('s_queue', 'PLEASE TAKE A NUMBER', DEEP, 'white', 256)
for k in range(1, 9):
    @cell(f'bed{k}', 40, 40)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), SKY)
        text(d, (w / 2, h / 2), str(k), 'white', 'black', 58)


# --- Screens ---

def trace(d, x, y, w, h, colour, kind, seed):
    r, p = random.Random(seed), []
    for i in range(int(w / 3)):
        t = i * 3 / w * 5 % 1
        if kind == 'heart':
            v = .1 * math.exp(-((t - .2) / .04) ** 2) - .16 * math.exp(-((t - .36) / .012) ** 2) + math.exp(-((t - .4) / .014) ** 2) - .25 * math.exp(-((t - .44) / .014) ** 2) + .22 * math.exp(-((t - .65) / .05) ** 2)
        elif kind == 'pulse':
            v = max(0, math.sin(min(t * 1.6, 1) * math.pi)) ** 1.5 * .8 + .12 * math.exp(-((t - .55) / .05) ** 2)
        else:
            v = .5 + .45 * math.sin(i * 3 / w * math.tau * 2)
        p.append((x + i * 3, y - v * h + r.uniform(-.6, .6)))
    d.line(p, colour, 4, joint='curve')


for k, (rate, oxygen, press) in enumerate(((72, 98, '118/76'), (94, 95, '134/88'), (61, 99, '110/70'))):
    @cell(f'vitals{k}', 256, 176)
    def _(d, w, h, im, k=k, rate=rate, oxygen=oxygen, press=press):
        d.rectangle((0, 0, w, h), '#05090c')
        for j, (colour, kind, name, value) in enumerate((('#58e07a', 'heart', 'HR', rate), ('#54c8f0', 'pulse', 'SpO2', oxygen), ('#f0d254', 'breath', 'RESP', 14 + k))):
            y = 108 + j * 104
            trace(d, 14, y - 12, 350, 68, colour, kind, k * 3 + j)
            text(d, (380, y - 80), name, colour, 'bold', 20, 'lm')
            text(d, (380, y - 36), str(value), colour, 'black', 60, 'lm')
        text(d, (w - 14, h - 14), press, '#ff8a70', 'bold', 26, 'rs')


@cell('chest', 176, 216)
def _(d, w, h, im):
    """A chest X-ray: ribs, spine and heart, soft at the edges."""
    a = Image.new('L', (w, h), 14)
    q = ImageDraw.Draw(a)
    q.rounded_rectangle((26, 60, w - 26, h + 40), 90, 96)
    for s in (-1, 1):
        q.ellipse((w / 2 + s * 74 - 58, 92, w / 2 + s * 74 + 58, 372), 34)
    q.polygon([(w / 2 - 34, 210), (w / 2 + 50, 200), (w / 2 + 84, 330), (w / 2 - 40, 344)], 150)
    a = a.filter(ImageFilter.GaussianBlur(9))
    b = Image.new('L', (w, h), 0)
    q = ImageDraw.Draw(b)
    for j in range(9):
        for s in (-1, 1):
            q.arc((w / 2 + s * 78 - 74, 66 + j * 32, w / 2 + s * 78 + 74, 156 + j * 32), 186 if s < 0 else 200, 340 if s < 0 else 354, 92, 9)
    for j in range(16):
        q.rounded_rectangle((w / 2 - 15, 30 + j * 25, w / 2 + 15, 50 + j * 25), 5, 96)
    for s in (-1, 1):
        q.line((w / 2 + s * 14, 92, w / 2 + s * 134, 70), 130, 13)
    a = ImageChops.add(a, b.filter(ImageFilter.GaussianBlur(2)))
    im.paste(ImageOps.colorize(a, '#03070c', '#e6f2ff', '#5f7f9c'))
    text(d, (16, 26), 'L', '#dff0ff', 'bold', 30, 'lm')


@cell('hand', 176, 216)
def _(d, w, h, im):
    a = Image.new('L', (w, h), 12)
    q = ImageDraw.Draw(a)
    fingers = [(-104, 200, -50), (-58, 78, -16), (-10, 46, -3), (40, 66, 9), (84, 116, 22)]
    for soft in (True, False):
        for x, top, lean in fingers:
            foot, base = (w / 2 + x * .42, 330), (w / 2 + x * .72, 236 if x > -100 else 280)
            tip = (w / 2 + x, top)
            if soft:
                q.line((*foot, *base, *tip), 58, 50, joint='curve')
                q.ellipse((tip[0] - 25, tip[1] - 25, tip[0] + 25, tip[1] + 25), 58)
            else:
                joints = [foot, base, *[tuple(base[i] + (tip[i] - base[i]) * t for i in (0, 1)) for t in (.45, .76, 1)]]
                for m, n in zip(joints, joints[1:]):
                    u = [tuple(m[i] + (n[i] - m[i]) * t for i in (0, 1)) for t in (.08, .92)]
                    q.line((*u[0], *u[1]), 175, 13)
                    for c in u:
                        q.ellipse((c[0] - 11, c[1] - 11, c[0] + 11, c[1] + 11), 205)
        if soft:
            q.rounded_rectangle((w / 2 - 66, 230, w / 2 + 62, 360), 40, 58)
            q.rectangle((w / 2 - 46, 340, w / 2 + 44, h), 58)
    for k in range(7):
        q.ellipse((w / 2 - 44 + (k % 4) * 23, 330 + k // 4 * 20, w / 2 - 20 + (k % 4) * 23, 352 + k // 4 * 20), 190)
    for s in (-1, 1):
        q.line((w / 2 + s * 20, 380, w / 2 + s * 18, h), 175, 24)
    im.paste(ImageOps.colorize(a.filter(ImageFilter.GaussianBlur(1.6)), '#03070c', '#eef6ff', '#5f7f9c'))


@cell('slices', 256, 176)
def _(d, w, h, im):
    """Six slices of a head from the scanner."""
    d.rectangle((0, 0, w, h), '#05070a')
    for k in range(6):
        x, y, r = 84 + k % 3 * 172, 92 + k // 3 * 172, 44 + (0, 14, 22, 24, 18, 6)[k]
        d.ellipse((x - r, y - r * 1.18, x + r, y + r * 1.18), '#d8dee4')
        d.ellipse((x - r + 6, y - r * 1.18 + 6, x + r - 6, y + r * 1.18 - 6), '#59626b')
        r2 = random.Random(k)
        for _k in range(26):
            t, q = r2.uniform(0, math.tau), r2.uniform(.2, .78) * r
            a, b = x + q * math.cos(t), y + q * 1.15 * math.sin(t)
            d.arc((a - 9, b - 7, a + 9, b + 7), r2.randrange(360), r2.randrange(360), '#8d979f', 3)
        for s in (-1, 1):
            d.ellipse((x + s * r * .18 - 6, y - r * .3, x + s * r * .18 + 6, y + r * .24), '#1b2127')
        text(d, (x - 74, y - 72), str(k * 4 + 8), '#6fd0ff', 'bold', 18, 'lm')


@cell('records', 256, 160)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef3f3')
    d.rectangle((0, 0, w, 40), DEEP)
    text(d, (16, 20), 'PATIENTS TODAY', 'white', 'bold', 22, 'lm')
    for k in range(8):
        y = 54 + k * 32
        d.rectangle((14, y, w - 14, y + 26), ('#dbe7e6', '#f8fbfb')[k % 2])
        d.ellipse((22, y + 5, 38, y + 21), ('#4fae6b', CORAL, '#e0a92c')[k * 5 % 3])
        d.rectangle((54, y + 8, 54 + rnd.randint(90, 180), y + 18), '#5a6977')
        d.rectangle((270, y + 8, 270 + rnd.randint(60, 190), y + 18), '#9fb0b5')


@cell('queue', 256, 144)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    text(d, (24, 40), 'NOW SERVING', '#bfe0dc', 'bold', 32, 'lm')
    text(d, (24, 146), 'A 47', 'white', 'black', 124, 'lm')
    d.rectangle((330, 0, w, h), '#0a474c')
    for k, (n, r) in enumerate((('A 46', '1'), ('P 12', '3'), ('A 45', '2'))):
        text(d, (350, 60 + k * 62), n, 'white', 'bold', 34, 'lm')
        text(d, (w - 20, 60 + k * 62), r, '#ffcf6b', 'black', 34, 'rm')
    d.rectangle((0, h - 50, w, h), CORAL)
    text(d, (w / 2, h - 25), 'Waiting time: about 20 minutes', 'white', 'bold', 26, most=w - 30)


@cell('reef', 256, 144)
def _(d, w, h, im):
    """What the television in the waiting room shows: fish."""
    for y in range(h):
        t = y / h
        d.line((0, y, w, y), tuple(int(a + (b - a) * t) for a, b in zip((62, 178, 206), (10, 60, 104))))
    for k in range(9):
        x = 30 + k * 60
        for j in range(3):
            d.line((x, h, x + rnd.randint(-30, 30), h - rnd.randint(40, 100)), ('#e0704c', '#d94f7a', '#e8b04a')[(k + j) % 3], 12)
    for k in range(9):
        x, y, s, c = rnd.randint(50, w - 60), rnd.randint(40, h - 100), rnd.choice((-1, 1)), ('#ffcf4a', '#ff8a4a', '#f3f3ee')[k % 3]
        d.ellipse((x - 24, y - 13, x + 24, y + 13), c)
        d.polygon([(x - s * 20, y), (x - s * 42, y - 14), (x - s * 42, y + 14)], c)
        d.ellipse((x + s * 13 - 3, y - 5, x + s * 13 + 3, y + 1), INK)


# --- On the walls ---

@cell('rota', 340, 226)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f6f8f7')
    text(d, (22, 36), 'WARD 1', '#1c3f8f', 'hand', 44, 'lm')
    for k, words in enumerate(('BED', 'PATIENT', 'DOCTOR', 'TODAY')):
        text(d, ((26, 100, 300, 470)[k], 84), words, INK, 'bold', 20, 'lm')
    for j, (name, doctor, note) in enumerate((('Mr. Alder', 'Adeyemi', 'X-ray 10:00'), ('Ms. Brandt', 'Sato', 'home!'), ('K. Duarte', 'Sato', 'cast off'), ('', '', ''), ('Mrs. Finch', 'Adeyemi', 'no coffee'),
                                                ('P. Grady', 'Ilves', 'walk x2'), ('J. Holm', 'Ilves', 'blood test'), ('T. Imari', 'Sato', 'sleep'))):
        y = 116 + j * 40
        d.line((16, y - 19, w - 16, y - 19), '#a9b7bd', 2)
        text(d, (38, y), str(j + 1), SKY, 'black', 26)
        for x, words, c in ((100, name, '#1c3f8f'), (300, doctor, '#1f7a43'), (470, note, RED if j in (1, 4) else '#1c3f8f')):
            text(d, (x, y), words, c, 'hand', 30, 'lm')


def poster(name, back, head, foot, front='white', wide=150, high=212):
    def deco(paint):
        @cell(name, wide, high)
        def _(d, w, h, im):
            d.rectangle((0, 0, w, h), back)
            paint(d, w, h)
            text(d, (w / 2, 42), head, front, 'black', 44, most=w - 28)
            text(d, (w / 2, h - 34), foot, front, 'bold', 28, most=w - 28)
        return paint
    return deco


@poster('wash', SEA, 'WASH YOUR HANDS', '20 seconds. Every time.')
def _(d, w, h):
    for s in (-1, 1):
        d.rounded_rectangle((w / 2 + s * 44 - 40, 190, w / 2 + s * 44 + 40, 310), 34, ('#e8c3a2', '#b27d58')[s > 0])
        for k in range(4):
            x = w / 2 + s * 44 - 30 + k * 20
            d.rounded_rectangle((x - 9, 120 + abs(k - 1.5) * 12, x + 9, 230), 9, ('#e8c3a2', '#b27d58')[s > 0])
    for x, y, r in ((70, 120, 22), (110, 90, 12), (230, 110, 26), (200, 82, 11), (56, 250, 14), (250, 260, 18), (150, 300, 20)):
        d.ellipse((x - r, y - r, x + r, y + r), '#d9f1ef', 'white', 3)


@poster('heart', '#f7efe2', 'YOUR HEART', 'Walk a little every day', DEEP)
def _(d, w, h):
    p = [(16 * math.sin(t) ** 3, -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))) for t in [k * math.tau / 60 for k in range(60)]]
    d.polygon([(w / 2 + x * 7.4, 220 + y * 7.4) for x, y in p], CORAL)
    trace(d, 20, 238, w - 40, 90, 'white', 'heart', 1)


@poster('blood', '#a8323a', 'GIVE BLOOD', 'Ask at the reception')
def _(d, w, h):
    d.ellipse((w / 2 - 74, 180, w / 2 + 74, 328), 'white')
    d.polygon([(w / 2, 82), (w / 2 - 66, 218), (w / 2 + 66, 218)], 'white')
    text(d, (w / 2, 254), '+1', '#a8323a', 'black', 84)


@poster('sun', '#f2c14e', 'SUNSCREEN!', 'It is sunny here. All year.', INK)
def _(d, w, h):
    for k in range(12):
        t = k * math.tau / 12
        d.line((w / 2, 210, w / 2 + 128 * math.cos(t), 210 + 128 * math.sin(t)), CORAL, 16)
    d.ellipse((w / 2 - 82, 128, w / 2 + 82, 292), '#fff3cf')
    for s in (-1, 1):
        d.rounded_rectangle((w / 2 + s * 34 - 28, 180, w / 2 + s * 34 + 28, 214), 10, INK)
    d.line((w / 2 - 20, 190, w / 2 + 20, 190), INK, 6)
    d.arc((w / 2 - 40, 210, w / 2 + 40, 266), 20, 160, INK, 6)


@cell('eyes', 120, 212)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), 'white')
    y = 60
    for k, row in enumerate(('S', 'A R', 'P O M', 'E L T H', 'D N Z O F', 'C V T P E A', 'H U B R L O D')):
        size = 84 - k * 11
        text(d, (w / 2, y), row, INK, 'black', size, most=w - 20)
        y += size * .8 + 8


for k in range(4):
    @cell(f'child{k}', 104, 80)
    def _(d, w, h, im, k=k):
        """Drawings by the children."""
        d.rectangle((0, 0, w, h), ('#fbf8ee', '#eef6fb', '#fdf3e6', '#f4fbef')[k])
        if k == 0:
            d.line((0, 130, w, 126), '#4fae6b', 14)
            d.rectangle((60, 70, 120, 128), None, RED, 6)
            d.line((52, 72, 90, 36, 128, 72), SKY, 7)
            d.ellipse((150, 14, 192, 56), '#f2b92e')
        elif k == 1:
            for j, c in enumerate((RED, '#f2902e', '#f2c92e', '#4fae6b', SKY, '#8a5fc0')):
                d.arc((20 + j * 8, 34 + j * 8, 188 - j * 8, 230 - j * 8), 180, 360, c, 8)
        elif k == 2:
            d.ellipse((60, 60, 150, 112), '#8a6a44')
            d.ellipse((132, 36, 176, 80), '#8a6a44')
            for x in (74, 92, 116, 134):
                d.line((x, 104, x, 142), '#8a6a44', 8)
            d.line((62, 80, 34, 54), '#8a6a44', 7)
            d.ellipse((158, 50, 166, 58), INK)
        else:
            for x, c in ((58, CORAL), (104, SKY), (150, '#8a5fc0')):
                d.ellipse((x - 14, 30, x + 14, 58), None, c, 5)
                d.line((x, 58, x, 104), c, 5)
                d.line((x - 20, 72, x + 20, 72), c, 5)
                d.line((x - 14, 136, x, 104, x + 14, 136), c, 5)


for k in range(3):
    @cell(f'note{k}', 92, 130)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), ('#f7f5ee', '#dff0ee', '#fbe9dc')[k])
        text(d, (w / 2, 26), ('CHART', 'VISITING HOURS', 'CAKE FRIDAY')[k], (DEEP, SEA, CORAL)[k], 'black', 26, most=w - 20)
        for j in range(9):
            y = 58 + j * 21
            d.line((18, y, 18 + rnd.randint(90, w - 36), y), '#737a80', 4)
        if k == 0:
            trace(d, 16, 214, w - 32, 50, RED, 'heart', 3)


for k in range(4):
    @cell(f'staff{k}', 104, 132)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), ('#9cc4c2', '#c9b79c', '#8fb0c8', '#d0a898')[k])
        person(d, w / 2, 104, 52, SKINS[(k * 2 + 1) % 5], HAIRS[(k + 3) % 5], ('#f4f4f0', SEA, '#f4f4f0', SKY)[k])
        d.rectangle((0, h - 34, w, h), 'white')
        text(d, (w / 2, h - 17), ('DR. ADEYEMI', 'N. ROWE', 'DR. SATO', 'DR. ILVES')[k], INK, 'bold', 20, most=w - 12)


@cell('coast', 420, 210)
def _(d, w, h, im):
    """A big calm picture of the bay for the waiting room."""
    for y in range(h):
        t = y / h
        a, b, u = ((250, 214, 170), (240, 150, 110), t / .5) if t < .5 else ((60, 140, 160), (16, 78, 96), (t - .5) / .5)
        d.line((0, y, w, y), tuple(int(p + (q - p) * u) for p, q in zip(a, b)))
    d.ellipse((560, 96, 660, 196), '#fff0cf')
    for k, c in enumerate(('#b0786c', '#7d6470', '#4d5a70')):
        p = [(0, h * .5)] + [(x, h * .5 - (60 - k * 16) * (.5 + .5 * math.sin(x * .011 * (k + 1) + k * 2)) * (1 - x / w * .7)) for x in range(0, w + 1, 12)] + [(w, h * .5)]
        d.polygon(p, c)
    for k in range(60):
        y = h * (.52 + .46 * rnd.random())
        x, r = 610 + rnd.uniform(-1, 1) * (30 + (y - h / 2) * 1.2), rnd.uniform(12, 50)
        d.line((x - r, y, x + r, y), '#ffe2b4', 3)
    d.polygon([(250, 262), (330, 262), (312, 280), (264, 280)], '#f7f3ea')
    d.polygon([(292, 160), (292, 256), (244, 256)], '#f7f3ea')
    d.polygon([(298, 176), (298, 256), (332, 256)], CORAL)


if __name__ == '__main__':
    save('hospital_signs')
