"""Signs, pictures and screens for Halyard Bank. python3 bank_signs.py writes tex/bank_signs.png."""
from signkit import *

GREEN, DEEP, BRASS, IVORY, CLAY, SEA, NIGHT = '#1f5a4b', '#12382f', '#c9a64e', '#f3ead6', '#b8603c', '#2f7a86', '#16263f'


def ship(d, x, y, r, c, line=None):
    """The bank's mark: a two-masted boat."""
    d.polygon([(x - r * .78, y + r * .34), (x + r * .82, y + r * .34), (x + r * .5, y + r * .66), (x - r * .52, y + r * .66)], c)
    d.polygon([(x - r * .08, y - r * .78), (x - r * .08, y + r * .24), (x - r * .74, y + r * .24)], c)
    d.polygon([(x + r * .04, y - r * .62), (x + r * .04, y + r * .24), (x + r * .66, y + r * .24)], line or c)


@cell('logo', 420, 84)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.rectangle((8, 8, w - 9, h - 9), None, BRASS, 3)
    ship(d, 82, h / 2 - 4, 52, BRASS, IVORY)
    text(d, (w / 2 + 62, h / 2 - 2), 'HALYARD BANK', IVORY, 'serif', 96, most=w - 230)


@cell('emblem', 150, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.ellipse((12, 12, w - 12, h - 12), None, BRASS, 8)
    d.ellipse((62, 62, w - 62, h - 62), None, BRASS, 4)
    round_text(im, w / 2, h / 2, 110, 'HALYARD BANK', IVORY, 34)
    round_text(im, w / 2, h / 2, 110, 'SINCE 1921', BRASS, 26, math.pi, True)
    ship(d, w / 2, h / 2, 74, BRASS, IVORY)


@cell('clock', 128, 128)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), IVORY)
    for k in range(60):
        a = math.tau * k / 60
        r = 100 if k % 5 == 0 else 110
        d.line((w / 2 + r * math.sin(a), h / 2 - r * math.cos(a), w / 2 + 118 * math.sin(a), h / 2 - 118 * math.cos(a)), DEEP, 7 if k % 5 == 0 else 2)
    for k, t in enumerate(('XII', 'III', 'VI', 'IX')):
        a = math.tau * k / 4
        text(d, (w / 2 + 80 * math.sin(a), h / 2 - 80 * math.cos(a)), t, DEEP, 'serif', 34)
    for a, r, t in ((math.tau * (10.15 / 12), 54, 10), (math.tau * (9 / 60), 88, 6)):
        d.line((w / 2 - 14 * math.sin(a), h / 2 + 14 * math.cos(a), w / 2 + r * math.sin(a), h / 2 - r * math.cos(a)), DEEP, t)
    d.ellipse((w / 2 - 9, h / 2 - 9, w / 2 + 9, h / 2 + 9), BRASS)


@cell('mural0', 460, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f0cf95')
    cx, cy = w * .5, h * .72
    for k in range(24):                                     # rays, sun, sea, ships
        a = math.pi * (1 + k / 24)
        if k % 2:
            d.polygon([(cx, cy), (cx + 1200 * math.cos(a), cy + 1200 * math.sin(a)), (cx + 1200 * math.cos(a + math.pi / 24), cy + 1200 * math.sin(a + math.pi / 24))], '#e6b26c')
    d.ellipse((cx - 92, cy - 92, cx + 92, cy + 92), '#c9603c')
    d.rectangle((0, cy, w, h), '#24606a')
    for k in range(7):
        y = cy + 12 + 13 * k
        d.line([(x, y + 4 * math.sin(x * .03 + k)) for x in range(0, w + 1, 8)], ('#3f8a8e', '#e6b26c')[k % 3 == 0], 4)
    for x, r, c in ((190, 92, IVORY), (330, 52, '#f7ddb0'), (640, 66, IVORY), (770, 110, '#fff6e2')):
        ship(d, x, cy - r * .5, r, '#6d2f28' if r > 80 else GREEN, c)
        d.polygon([(x - r * .08, cy - r * 1.28), (x - r * .08, cy - r * .26), (x - r * .74, cy - r * .26)], c)


@cell('mural1', 460, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#bcd6cc')
    for k, (y, c, a) in enumerate(((150, '#8fb8a4', 34), (196, '#5f9a7a', 26), (236, '#e0b45a', 18), (276, '#3f7a5a', 14), (310, '#24564a', 8))):
        d.polygon([(0, h)] + [(x, y + a * math.sin(x * .008 + k * 1.9)) for x in range(0, w + 1, 8)] + [(w, h)], c)
    d.ellipse((90, 36, 180, 126), '#fff3d0')
    d.polygon([(690, 250), (742, 250), (732, 80), (700, 80)], IVORY)
    for k in range(3):
        d.polygon([(692 + k * 2, 222 - k * 56), (740 - k * 2, 222 - k * 56), (738 - k * 2, 196 - k * 56), (694 + k * 2, 196 - k * 56)], '#b8483c')
    d.rectangle((696, 56, 736, 80), DEEP)
    d.polygon([(690, 56), (742, 56), (716, 32)], '#b8483c')
    d.polygon([(736, 60), (w, 10), (w, 110), (736, 74)], '#eef0d0')
    for x in range(270, 610, 58):                           # the town as steps of deco blocks
        t = 70 + (x * 7) % 90
        d.rectangle((x, 250 - t, x + 44, 262), (IVORY, '#e9b98a', '#d8cfc0')[x % 3])
        for j in range(int(t // 22)):
            for i in range(3):
                d.rectangle((x + 6 + i * 13, 258 - t + j * 22, x + 13 + i * 13, 270 - t + j * 22), '#4a6a70')


for k, (big, small, a, b) in enumerate((('YOUR FIRST HOME', 'Mortgages from 3.9 %', '#cfe2da', GREEN), ('SAVE A LITTLE', 'Every single week', '#f2d9a4', CLAY), ('OPEN A SHOP', 'Loans for small firms', '#bcd4e0', NIGHT))):
    @cell(f'offer{k}', 150, 212)
    def _(d, w, h, im, big=big, small=small, a=a, b=b, k=k):
        d.rectangle((0, 0, w, h), a)
        d.rectangle((0, h - 76, w, h), b)
        for i, t in enumerate(big.rsplit(' ', 1)):
            text(d, (w / 2, 44 + 46 * i), t, b, 'black', 44, most=w - 30)
        cx, cy = w / 2, 232
        if k == 0:
            d.rectangle((cx - 74, cy - 20, cx + 74, cy + 84), IVORY)
            d.polygon([(cx - 96, cy - 18), (cx + 96, cy - 18), (cx, cy - 90)], CLAY)
            d.rectangle((cx - 18, cy + 24, cx + 18, cy + 84), GREEN)
            for s in (-50, 50):
                d.rectangle((cx + s - 16, cy + 8, cx + s + 16, cy + 40), SEA)
        elif k == 1:
            d.ellipse((cx - 86, cy - 50, cx + 70, cy + 60), '#e58a80')
            d.ellipse((cx + 40, cy - 40, cx + 104, cy + 24), '#e58a80')
            d.rounded_rectangle((cx + 88, cy - 18, cx + 116, cy + 10), 8, '#c96a64')
            for s in (-50, 30):
                d.rectangle((cx + s - 12, cy + 40, cx + s + 12, cy + 80), '#c96a64')
            d.rectangle((cx - 30, cy - 52, cx + 14, cy - 46), '#7a3a38')
            d.ellipse((cx - 32, cy - 112, cx + 16, cy - 64), BRASS, '#8a6a20', 4)
        else:
            d.rectangle((cx - 90, cy - 30, cx + 90, cy + 84), IVORY)
            for i in range(6):
                d.polygon([(cx - 96 + 32 * i, cy - 60), (cx - 64 + 32 * i, cy - 60), (cx - 64 + 32 * i, cy - 14), (cx - 96 + 32 * i, cy - 14)], (CLAY, 'white')[i % 2])
            d.rectangle((cx - 74, cy, cx + 10, cy + 60), SEA)
            d.rectangle((cx + 28, cy, cx + 72, cy + 84), NIGHT)
        text(d, (w / 2, h - 52), small, IVORY, 'bold', 24, most=w - 20)
        text(d, (w / 2, h - 22), 'Halyard Bank', BRASS, 'serif', 24)

for k, (name, years) in enumerate((('E. HALYARD', '1921-1948'), ('R. OKORO', '1948-1977'), ('M. LINDQVIST', '1977-2009'))):
    @cell(f'head{k}', 110, 146)
    def _(d, w, h, im, name=name, years=years, k=k):
        d.rectangle((0, 0, w, h), ('#4a3a2c', '#2c4038', '#3a3448')[k])
        d.ellipse((20, 10, w - 20, 220), ('#6a5540', '#44604f', '#56506a')[k])
        person(d, w / 2, 100, 46, (SKINS[2], SKINS[4], SKINS[0])[k], (HAIRS[4], HAIRS[3], HAIRS[2])[k], ('#23262b', '#1b3150', '#5a2430')[k])
        d.rectangle((0, h - 54, w, h), BRASS)
        text(d, (w / 2, h - 36), name, INK, 'serif', 26, most=w - 16)
        text(d, (w / 2, h - 14), years, INK, 'text', 18)


@cell('rates', 250, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    d.rectangle((0, 0, w, 50), GREEN)
    text(d, (18, 25), "TODAY'S RATES", IVORY, 'black', 28, 'lm')
    ship(d, w - 34, 24, 22, BRASS, IVORY)
    for k, (a, b) in enumerate((('Savings', '2.40 %'), ('Fixed, 1 year', '3.15 %'), ('Home loan', '3.90 %'), ('Car loan', '6.20 %'), ('Business', '5.75 %'))):
        text(d, (18, 80 + k * 46), a, IVORY, 'text', 28, 'lm')
        text(d, (w - 18, 80 + k * 46), b, '#8fe0b0' if k < 2 else '#ffd27a', 'black', 32, 'rm')


@cell('queue', 200, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), DEEP)
    text(d, (w / 2, 34), 'NOW SERVING', BRASS, 'black', 30)
    text(d, (w / 2, 118), 'B 27', IVORY, 'black', 116)
    d.rectangle((0, 192, w, h), GREEN)
    text(d, (w / 2, 220), 'Window 3', IVORY, 'bold', 34)


@cell('till', 200, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef2ef')
    d.rectangle((0, 0, w, 38), GREEN)
    text(d, (14, 19), 'Account 4471 0926', IVORY, 'bold', 22, 'lm')
    for k, (a, b) in enumerate((('Pay in', '+ 1,250'), ('Card, Quickmoon', '- 14'), ('Rent', '- 820'), ('Wages', '+ 2,300'))):
        d.rectangle((10, 50 + k * 32, 270, 78 + k * 32), 'white' if k % 2 else '#e0e8e3')
        text(d, (18, 64 + k * 32), a, INK, 'text', 19, 'lm')
        text(d, (262, 64 + k * 32), b, GREEN if '+' in b else CLAY, 'bold', 19, 'rm')
    text(d, (18, 216), '$ 8,416', GREEN, 'black', 40, 'lm')
    for k, c in enumerate((GREEN, BRASS, CLAY)):
        d.rounded_rectangle((286, 52 + k * 62, w - 12, 102 + k * 62), 10, c)
        text(d, ((286 + w - 12) / 2, 77 + k * 62), ('Pay in', 'Pay out', 'Close')[k], 'white', 'bold', 20)


@cell('records', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f2f4f1')
    d.rectangle((0, 0, w, 36), DEEP)
    text(d, (14, 18), 'Loan 20-118', IVORY, 'bold', 20, 'lm')
    d.line([(24 + 28 * k, 240 - 6.5 * k - 26 * math.sin(k * .9)) for k in range(9)], GREEN, 6)
    for k in range(5):
        d.line((20, 250 - 44 * k, 260, 250 - 44 * k), '#d0d8d2', 2)
    for k in range(8):
        d.rectangle((280, 54 + k * 28, w - 14, 74 + k * 28), '#e0e8e3' if k % 2 else 'white')
        d.line((288, 64 + k * 28, 288 + rnd.randint(50, 120), 64 + k * 28), '#5a6a62', 5)
        d.line((w - 60, 64 + k * 28, w - 24, 64 + k * 28), CLAY if k % 3 == 0 else GREEN, 5)


@cell('cctv', 250, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0a0c0e')
    for k, where in enumerate(('HALL', 'TELLERS', 'VAULT', 'BACK DOOR')):
        x, y = 5 + (k % 2) * 247, 5 + (k // 2) * 148
        d.rectangle((x, y, x + 241, y + 141), '#4e5a56')
        d.polygon([(x, y + 141), (x + 80, y + 58), (x + 165, y + 58), (x + 241, y + 141)], '#8a958f')
        if k == 2:
            d.ellipse((x + 82, y + 34, x + 160, y + 112), '#aab4ae', '#2f3835', 5)
            d.line((x + 121, y + 50, x + 121, y + 96), '#2f3835', 5)
            d.line((x + 98, y + 73, x + 144, y + 73), '#2f3835', 5)
        else:
            for i in range(4):
                a = 20 + i * 54
                d.rectangle((x + a, y + 26 + 8 * (i % 2), x + a + 14, y + 112), '#37423e')
        text(d, (x + 8, y + 14), where + '  14:07', '#e8f4ee', 'bold', 15, 'lm')


@cell('atm', 170, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0f4a3a')
    text(d, (w / 2, 44), 'HALYARD BANK', 'white', 'black', 34, most=w - 40)
    for k, t in enumerate(('Take out cash', 'Balance', 'Change code')):
        d.rounded_rectangle((40, 80 + k * 52, w - 40, 122 + k * 52), 8, '#1f8f6a')
        text(d, (w / 2, 101 + k * 52), t, 'white', 'bold', 24)


@cell('bill', 128, 56)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#dfe6cc')
    d.rectangle((7, 7, w - 8, h - 8), None, '#4f7a56', 4)
    d.ellipse((w / 2 - 34, 18, w / 2 + 34, h - 18), '#8fae86', '#4f7a56', 3)
    ship(d, w / 2, h / 2, 24, '#3a6044')
    for x in (44, w - 44):
        text(d, (x, h / 2), '100', '#3a6044', 'serif', 34)


@cell('form', 90, 126)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#fbf8f0')
    d.rectangle((0, 0, w, 34), GREEN)
    text(d, (w / 2, 17), 'PAYING IN', IVORY, 'black', 22)
    for k in range(7):
        d.rectangle((14, 50 + k * 27, w - 14, 68 + k * 27), None, '#8a9a90', 2)
        d.line((20, 59 + k * 27, 20 + (k * 37) % 90, 59 + k * 27), '#39508a', 3)


for k, lines in enumerate((('Mr Aldo 10:30', 'bring the', 'blue folder'), ('Vault check', 'every Friday', '16:00'), ('Coffee is', "Ines' turn", ''))):
    @cell(f'note{k}', 80, 100)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', IVORY, '#cfe2da')[k])
        for j, t in enumerate(lines):
            text(d, (12, 40 + j * 40), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)


@cell('rota', 200, 130)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), 'white')
    text(d, (w / 2, 24), 'WHO IS AT WHICH WINDOW', GREEN, 'black', 24)
    for j in range(5):
        d.line((14, 72 + 38 * j, 90, 72 + 38 * j), INK, 5)
        for i in range(5):
            d.rectangle((110 + i * 56, 56 + 38 * j, 158 + i * 56, 88 + 38 * j), ('#e0e8e3', '#8fc0a4', '#f2d9a4')[(i * 2 + j) % 3])


@cell('sack', 90, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#d3c09a')
    d.ellipse((14, 14, w - 14, h - 14), None, DEEP, 8)
    text(d, (w / 2, h / 2), '$', DEEP, 'serif', 116)


@cell('danger', 120, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f2c230')
    d.rectangle((8, 8, w - 9, h - 9), None, INK, 5)
    text(d, (w / 2, 56), 'ALARM', INK, 'black', 52, most=w - 40)
    text(d, (w / 2, 120), 'on day and night', INK, 'bold', 24)


plate('s_loans', 'LOANS', DEEP, IVORY, 200, 44, 'black')
plate('s_meeting', 'MEETING ROOM', DEEP, IVORY, 230, 44, 'black')
plate('s_manager', 'MANAGER', DEEP, IVORY, 200, 44, 'black')
plate('s_security', 'SECURITY', '#7a2f28', IVORY, 200, 44, 'black')
plate('s_records', 'RECORDS', DEEP, IVORY, 200, 44, 'black')
plate('s_staff', 'STAFF ONLY', '#35343c', IVORY, 200, 44, 'black')
plate('s_vault', 'VAULT', DEEP, BRASS, 200, 44, 'black')
plate('s_exit', 'EXIT', '#12804a', '#ffffff', 130, 48, 'black')
plate('s_cash', 'CASH', '#12804a', '#ffffff', 170, 44, 'black')
for k in range(5):
    @cell(f't{k}', 56, 56)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), DEEP)
        d.ellipse((8, 8, w - 8, h - 8), None, BRASS, 5)
        text(d, (w / 2, h / 2), str(k + 1), IVORY, 'serif', 72)


if __name__ == '__main__':
    save('bank_signs')
