"""Signs, posters and screens for the Tideglass beach club. python3 club_signs.py writes tex/club_signs.png."""
from signkit import *

DEEP, SEA, CORAL, SAND, SUNNY, NIGHT, PINK = '#0b3b46', '#0e7f8b', '#e8795a', '#f3e6cb', '#f2c14e', '#14182b', '#ff5fa2'


def waves(d, w, h, y, colours, high=16, long=90):
    for k, c in enumerate(colours):
        base = y + k * (h - y) / len(colours)
        d.polygon([(0, h), *((x, base + high * math.sin(x / long * math.tau + k * 1.7)) for x in range(0, w + 8, 8)), (w, h)], c)


def shell_fan(d, x, y, r, colour, line):
    """A scallop, the mark of the house."""
    pts = []
    for k in range(9):
        a = math.pi * (0.06 + 0.88 * (k + 0.5) / 9)
        pts.append((x + r * math.cos(a), y - r * math.sin(a)))
    for p in pts:
        d.ellipse((p[0] - r * .17, p[1] - r * .17, p[0] + r * .17, p[1] + r * .17), colour)
    d.polygon([(x - r * .12, y + r * .12), *pts[::-1], (x + r * .12, y + r * .12)], colour)
    d.polygon([(x - r * .34, y + r * .02), (x + r * .34, y + r * .02), (x + r * .2, y + r * .2), (x - r * .2, y + r * .2)], colour)
    for k in range(1, 9):
        a = math.pi * (0.06 + 0.88 * k / 9)
        d.line((x, y + r * .1, x + r * .98 * math.cos(a), y - r * .98 * math.sin(a)), line, max(2, int(r * .035)))


def palm(d, x, y, s, colour):
    d.line([(x, y), (x + s * .05, y - s * .5), (x + s * .16, y - s)], colour, max(3, int(s * .05)), 'curve')
    for a in range(8):
        q = math.pi * (0.02 + a * 0.137)
        e = (x + s * .16 + s * .42 * math.cos(q), y - s + s * .16 - s * .3 * math.sin(q))
        d.line([(x + s * .16, y - s), ((x + s * .16 + e[0]) / 2, y - s - s * .16 * math.sin(q) - s * .05), e], colour, max(3, int(s * .05)), 'curve')


@cell('emblem', 200, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.ellipse((10, 10, w - 10, h - 10), SAND)
    d.ellipse((22, 22, w - 22, h - 22), DEEP)
    shell_fan(d, w / 2, 212, 112, CORAL, DEEP)
    text(d, (w / 2, 278), 'TIDEGLASS', SAND, 'black', 50)
    text(d, (w / 2, 322), 'BEACH CLUB', SUNNY, 'bold', 26)


@cell('wall', 560, 180)                                     # the screen behind the stage
def _(d, w, h, im):
    for y in range(h):
        t = y / h
        d.line((0, y, w, y), tuple(int(a + (b - a) * t) for a, b in ((24, 255), (12, 96), (66, 130))))
    d.ellipse((w / 2 - 170, 50, w / 2 + 170, 390), '#ffd36a')
    for k in range(6):
        d.rectangle((w / 2 - 180, 214 + k * 24, w / 2 + 180, 219 + k * 24 + k * 2), '#d1487a')
    waves(d, w, h, 270, ('#8a2f86', '#5a2a86', '#2f2a7a', '#1c2458'), 10, 220)
    for x, s in ((70, 230), (190, 170), (w - 230, 170), (w - 110, 230)):
        palm(d, x, 330, s, '#1a1030')
    text(d, (w / 2, 150), 'TIDEGLASS', '#fff3d9', 'black', 118)


@cell('cocktails', 170, 230)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    shell_fan(d, w / 2, 58, 34, CORAL, DEEP)
    text(d, (w / 2, 96), 'COCKTAILS', SAND, 'black', 44)
    for k, (a, b, c) in enumerate((('Low Tide', 'mint, lime, regret', 9), ('Lost Flip-Flop', 'rum, more rum', 10), ('Lifeguard', 'coffee, vodka', 11), ('Jellyfish', 'blue. do not ask', 12), ('Harbor Fog', 'gin, dry ice', 12), ('The Designated', 'no alcohol, a hug', 5))):
        y = 138 + k * 52
        text(d, (18, y), a, SUNNY, 'bold', 25, 'lm')
        text(d, (w - 18, y), f'${c}', CORAL, 'black', 27, 'rm')
        text(d, (18, y + 23), b, SAND, 'hand', 20, 'lm')


@cell('fullmoon', 150, 214)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), NIGHT)
    d.ellipse((60, 60, 240, 240), '#fff3d0')
    for x, y, r in ((110, 120, 16), (180, 170, 24), (170, 100, 10)):
        d.ellipse((x - r, y - r, x + r, y + r), '#eadcb0')
    waves(d, w, h, 250, ('#1d4a6a', '#17607a', '#0e7f8b'), 8, 130)
    palm(d, 40, 300, 200, '#05070f')
    text(d, (w / 2, 330), 'FULL MOON', SAND, 'black', 46, most=w - 24)
    text(d, (w / 2, 370), 'PARTY', PINK, 'black', 50)
    text(d, (w / 2, 408), 'Every moon counts', SAND, 'hand', 24)


@cell('dj', 150, 214)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CORAL)
    for k in range(9, 0, -1):
        d.ellipse((150 - k * 22, 170 - k * 22, 150 + k * 22, 170 + k * 22), NIGHT if k % 2 else '#262c48')
    d.ellipse((112, 132, 188, 208), SUNNY)
    d.ellipse((143, 163, 157, 177), NIGHT)
    d.rectangle((0, 0, w, 40), CORAL)
    text(d, (w / 2, 26), 'SATURDAY', SAND, 'black', 40)
    d.rectangle((0, 330, w, h), NIGHT)
    text(d, (w / 2, 356), 'DJ RIPTIDE', SAND, 'black', 42, most=w - 20)
    text(d, (w / 2, 400), 'He knows one song', SUNNY, 'hand', 25)


@cell('surf', 150, 214)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SAND)
    d.ellipse((170, 40, 270, 140), CORAL)
    waves(d, w, h, 230, ('#7fc4c0', '#3c9aa0', SEA, DEEP), 16, 170)
    d.ellipse((70, 100, 116, 330), SUNNY)
    d.line((93, 104, 93, 326), CORAL, 6)
    text(d, (w / 2, 384), 'SURF SCHOOL', SAND, 'black', 36, most=w - 20)
    text(d, (w / 2, 412), 'Falling is included', SUNNY, 'hand', 22)


@cell('rules', 150, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SAND)
    d.rectangle((8, 8, w - 8, h - 8), None, DEEP, 4)
    text(d, (w / 2, 38), 'HOUSE RULES', DEEP, 'black', 34)
    for k, t in enumerate(('1. Shoes, or good feet', '2. No sand on the dance floor', '3. The shark is asleep', '4. Tip the bartender', '5. The DJ takes no requests', '6. Yes, not even that one')):
        text(d, (22, 82 + k * 35), t, NIGHT, 'bold', 20, 'lm', w - 40)


@cell('till', 90, 64)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0ea')
    for k in range(12):
        x, y = 6 + (k % 4) * 30, 8 + (k // 4) * 40
        d.rounded_rectangle((x, y, x + 26, y + 34), 5, (CORAL, SEA, SUNNY, PINK, '#7a6bb0')[k * 3 % 5])
    d.rectangle((130, 0, w, h), NIGHT)
    text(d, (w - 6, 104), '$27', SUNNY, 'black', 26, 'rm')
    for k in range(3):
        d.rectangle((134, 12 + k * 18, 172 - 8 * k, 18 + k * 18), SAND)


@cell('mixer', 120, 70)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0d0f16')
    r = random.Random(8)
    for y, c in ((36, '#58c8ff'), (90, PINK)):
        for x in range(4, w - 4, 3):
            q = abs(math.sin(x * .11) * math.sin(x * .031)) * 20 + r.random() * 5
            d.line((x, y - q, x, y + q), c, 2)
    d.line((w / 2, 0, w / 2, 116), '#ffffff', 3)
    text(d, (10, 126), 'RIPTIDE - That Song', SAND, 'bold', 16, 'lm')
    text(d, (w - 10, 126), '124', SUNNY, 'black', 20, 'rm')


@cell('cctv', 160, 100)
def _(d, w, h, im):
    for k, c in enumerate(('#2c3a44', '#33424a', '#2a3440', '#38444a')):
        x, y = (k % 2) * w / 2, (k // 2) * h / 2
        d.rectangle((x + 2, y + 2, x + w / 2 - 2, y + h / 2 - 2), c)
        text(d, (x + 8, y + 14), ('BAR', 'FLOOR', 'TERRACE', 'STORE')[k], '#dfe8ea', 'bold', 14, 'lm')
        for j in range(4):
            q = x + 30 + j * 32
            d.ellipse((q, y + 40 + j % 2 * 8, q + 12, y + 52 + j % 2 * 8), '#9fb0b6')
            d.rectangle((q - 1, y + 53 + j % 2 * 8, q + 13, y + 84), '#7f9198')


@cell('books', 130, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f4f5f1')
    d.rectangle((0, 0, w, 30), SEA)
    text(d, (10, 16), 'Takings', SAND, 'bold', 20, 'lm')
    for k, q in enumerate((60, 72, 50, 84, 104, 118, 96)):
        d.rectangle((16 + k * 34, 166 - q, 40 + k * 34, 166), CORAL if k == 5 else '#7fb5b5')
    text(d, (w / 2, 173), 'M  T  W  T  F  S  S', NIGHT, 'bold', 13)


@cell('list', 70, 98)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    text(d, (w / 2, 18), 'GUEST LIST', DEEP, 'black', 19)
    for k, t in enumerate(('Nora +1', 'Delgado', 'Dr. Okafor', 'Eddie (maybe)', 'The mayor +9', 'Kevin (gull)', 'Rosa')):
        text(d, (10, 48 + k * 21), t, '#2f4a9a', 'hand', 17, 'lm', w - 16)


for k, lines in enumerate((('Ice machine', 'hates us', 'again'), ('WHO fed', 'the shark', 'fries?'), ('Linen comes', 'Tuesday', ''))):
    @cell(f'note{k}', 76, 76)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', '#f0cfc6', '#dfe8ea')[k])
        for j, t in enumerate(lines):
            text(d, (12, 32 + j * 38), t, '#3a3f6a', 'hand', 26, 'lm', w - 20)


for k, (name, back, front) in enumerate((('PELICAN', '#efe3c2', '#8a2f28'), ('HARBOR', '#274a3a', '#e8d49a'), ('NO. 9', '#1b1e2a', '#e9e6de'), ('CORAL', '#f3c3b0', '#a83a2a'), ('AGAVE', '#dfe8c4', '#3f6a3a'), ('BLUE BAY', '#dcecf2', '#1d5f8a'))):
    @cell(f'label{k}', 44, 56)
    def _(d, w, h, im, name=name, back=back, front=front, k=k):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((4, 4, w - 5, h - 5), None, front, 3)
        (shell_fan(d, w / 2, 52, 24, front, back) if k % 2 else d.ellipse((24, 18, 64, 58), front))
        text(d, (w / 2, 78), name, front, 'black', 20, most=w - 14)
        text(d, (w / 2, 97), 'Port Meridian', front, 'text', 10)


@cell('crate', 80, 40)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SEA)
    shell_fan(d, 34, 48, 22, SAND, SEA)
    text(d, (66, 42), 'BLUE BAY', SAND, 'black', 21, 'lm', w - 72)


for name, words, back, wide in (('s_bar', 'BAR', DEEP, 130), ('s_toilets', 'TOILETS', DEEP, 200), ('s_staff', 'STAFF ONLY', CORAL, 200), ('s_stage', 'GREEN ROOM', '#2f6a4a', 200), ('s_office', 'OFFICE', DEEP, 170),
                                ('s_exit', 'EXIT', '#1f7a4a', 110), ('s_floor', 'DANCE FLOOR', PINK, 200), ('s_shark', 'GARY  -  DO NOT TAP THE GLASS', DEEP, 330)):
    plate(name, words, back, '#fff3d9', wide, 44)


if __name__ == '__main__':
    save('club_signs')
