"""Signs, posters and screens for Vanterra Motors. python3 dealer_signs.py writes tex/dealer_signs.png."""
from signkit import *

COAL, SIGNAL, SNOW, SEA, SAND, SLATE = '#17191d', '#c8452f', '#f4f3ee', '#2e5f7d', '#e0a93a', '#5a6066'
CARS = {                                                    # as in sare_rp_core/shared/config.lua
    'compact': ('COMPACT', 4500, SAND, 'Small outside, big weekends'),
    'sedan': ('SEDAN', 9000, SEA, 'Comfort, all the way home'),
    'pickup': ('PICKUP', 14000, '#8a6b48', 'Carries more than its weight'),
    'suv': ('SUV', 16500, '#dcd8cc', 'The hills are not in the way'),
    'sports': ('SPORTS CAR', 42000, '#b8322b', 'Port to pier in a heartbeat'),
}
ROOFS = {                                                   # the outline over the wheels, nose to the right: 0-1 along, 0-1 up
    'compact': [(0, .3), (.01, .62), (.08, .72), (.16, .98), (.3, 1), (.56, .98), (.74, .66), (.95, .56), (1, .44), (1, .26)],
    'sedan': [(0, .3), (0, .56), (.05, .64), (.17, .66), (.32, .97), (.42, 1), (.55, .98), (.7, .67), (.95, .56), (1, .44), (1, .26)],
    'pickup': [(0, .34), (0, .64), (.4, .64), (.42, .98), (.5, 1), (.63, .98), (.74, .68), (.96, .62), (1, .5), (1, .3)],
    'suv': [(0, .32), (0, .66), (.05, .98), (.2, 1), (.55, .99), (.7, .7), (.95, .63), (1, .5), (1, .3)],
    'sports': [(0, .28), (0, .55), (.04, .6), (.2, .64), (.38, .86), (.48, .88), (.6, .8), (.72, .57), (.94, .44), (1, .34), (1, .22)],
}


def auto(d, kind, x, y, long, colour, glass='#22303a'):
    """A car from the side, its wheels standing on y."""
    high = long * (.38 if kind in ('suv', 'pickup') else .35 if kind == 'compact' else .32)
    p = [(x + u * long, y - v * high) for u, v in ROOFS[kind]]
    d.polygon([(x + .02 * long, y - .16 * high), *p, (x + .98 * long, y - .16 * high)], colour)
    top = [(u, v) for u, v in ROOFS[kind] if v > .74]
    a, b = min(u for u, _ in top), max(u for u, _ in top)
    lid = max(v for _, v in top)
    d.polygon([(x + (a + .02) * long, y - .68 * high), (x + (a + .07) * long, y - (lid - .07) * high), (x + (b - .04) * long, y - (lid - .07) * high), (x + (b + .09) * long, y - .68 * high)], glass)
    m = x + (a + b + .06) / 2 * long
    d.rectangle((m - long * .008, y - lid * high, m + long * .008, y - .6 * high), colour)
    d.line((x + .02 * long, y - .44 * high, x + .98 * long, y - .42 * high), '#ffffff', max(1, int(long * .004)))
    d.polygon([(x + .93 * long, y - .5 * high), (x + .995 * long, y - .42 * high), (x + .92 * long, y - .4 * high)], '#fff6d0')
    d.rectangle((x, y - .52 * high, x + .025 * long, y - .4 * high), '#e0352c')
    for u in (.19, .8):
        r = high * .27
        c = x + u * long
        d.ellipse((c - r * 1.13, y - 2.1 * r, c + r * 1.13, y + r * .1), '#0e1013')
        d.ellipse((c - r, y - 2 * r, c + r, y), '#1c1e21')
        d.ellipse((c - r * .62, y - 1.62 * r, c + r * .62, y - .38 * r), '#c9ced2')
        for k in range(5):
            t = math.tau * k / 5
            d.line((c, y - r, c + r * .58 * math.cos(t), y - r + r * .58 * math.sin(t)), '#54595f', max(2, int(r * .14)))


def emblem(d, x, y, r, back=COAL, front=SNOW, mark=SIGNAL):
    d.ellipse((x - r, y - r, x + r, y + r), front)
    d.ellipse((x - r * .92, y - r * .92, x + r * .92, y + r * .92), back)
    d.polygon([(x - r * .66, y - r * .42), (x - r * .36, y - r * .42), (x, y + r * .3), (x + r * .36, y - r * .42), (x + r * .66, y - r * .42), (x, y + r * .72)], front)
    d.polygon([(x - r * .2, y - r * .42), (x + r * .2, y - r * .42), (x, y)], mark)


money = lambda v: '$' + format(v, ',')


@cell('emblem', 180, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    emblem(d, w / 2, h / 2, w / 2 - 6)


SKY = {'sports': ('#f0b27a', '#d8674a', '#6a3a4a'), 'suv': ('#cfe0de', '#8fb0a8', '#4a6a5a'), 'sedan': ('#dfe6e4', '#9db8c4', '#3f5f70'), 'compact': ('#f7e6bd', '#eebf6a', '#b8743a')}
for kind, (sky, hill, low) in SKY.items():
    @cell(f'ad_{kind}', 330, 200)
    def _(d, w, h, im, kind=kind, sky=sky, hill=hill, low=low):
        name, price, colour, line = CARS[kind]
        d.rectangle((0, 0, w, h), sky)
        d.ellipse((w * .62, 40, w * .62 + 130, 170), '#fbf2dc')
        for c, y, a, q in ((hill, 190, 34, .011), (low, 240, 20, .019)):
            d.polygon([(0, h)] + [(x, y + a * math.sin(x * q + len(kind))) for x in range(0, w + 1, 10)] + [(w, h)], c)
        d.rectangle((0, 292, w, h), '#3a3d42')
        for x in range(10, w, 90):
            d.rectangle((x, 336, x + 50, 341), '#e8e0c8')
        auto(d, kind, 90, 318, 470, colour)
        text(d, (26, 46), name, COAL, 'black', 50, 'lm')
        text(d, (28, 88), line, COAL, 'text', 23, 'lm')
        emblem(d, w - 46, h - 40, 28)
        text(d, (28, h - 28), 'VANTERRA', SNOW, 'black', 26, 'lm')

for kind, (name, price, colour, line) in CARS.items():
    if kind == 'pickup':
        continue
    @cell(f'price_{kind}', 150, 190)
    def _(d, w, h, im, kind=kind, name=name, price=price, colour=colour):
        d.rectangle((0, 0, w, h), SNOW)
        d.rectangle((0, 0, w, 78), COAL)
        text(d, (w / 2, 40), name, SNOW, 'black', 40, most=w - 30)
        auto(d, kind, 40, 186, 220, colour if kind != 'suv' else '#8a9298')
        text(d, (w / 2, 240), money(price), SIGNAL, 'black', 58)
        for k, t in enumerate(('2 years warranty', 'Full tank included', 'Home today')):
            y = 290 + k * 28
            d.line((44, y, 50, y + 7, 62, y - 8), '#3f8a5a', 5)
            text(d, (74, y), t, INK, 'text', 20, 'lm')


@cell('config', 380, 220)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#22262c')
    d.rectangle((0, 0, w, 56), COAL)
    text(d, (24, 29), 'MAKE IT YOURS', SNOW, 'black', 30, 'lm')
    text(d, (w - 24, 29), 'Sports car', '#a8b0b8', 'text', 24, 'rm')
    d.ellipse((90, 270, 590, 330), '#2f353d')
    auto(d, 'sports', 100, 304, 480, SIGNAL)
    for k, c in enumerate((SIGNAL, SAND, SEA, '#4d7f58', SNOW, '#0c0d0f')):
        x, y = 660 + (k % 2) * 56, 100 + (k // 2) * 62
        if k == 0:
            d.ellipse((x - 27, y - 27, x + 27, y + 27), SNOW)
        d.ellipse((x - 21, y - 21, x + 21, y + 21), c)
    for k, t in enumerate(('Paint', 'Wheels', 'Seats', 'Sound')):
        d.rounded_rectangle((24 + k * 142, 366, 154 + k * 142, 418), 12, SIGNAL if k == 0 else '#3a414a')
        text(d, (89 + k * 142, 392), t, SNOW, 'bold', 24)
    text(d, (w - 24, 392), money(42000), SNOW, 'black', 34, 'rm')


@cell('records', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0f1')
    d.rectangle((0, 0, w, 44), COAL)
    text(d, (16, 23), 'Stock', SNOW, 'bold', 26, 'lm')
    for k, (kind, (name, price, c, _l)) in enumerate(CARS.items()):
        y = 76 + k * 46
        auto(d, kind, 16, y + 16, 82, c)
        text(d, (120, y), name.capitalize(), INK, 'bold', 22, 'lm')
        text(d, (340, y), money(price), INK, 'text', 22, 'rm')
        d.rounded_rectangle((366, y - 15, 464, y + 15), 8, '#3f8a5a' if k != 2 else SAND)
        text(d, (415, y), 'In stock' if k != 2 else 'Friday', SNOW, 'bold', 18)


@cell('loan', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SNOW)
    d.rectangle((0, 0, w, 44), SEA)
    text(d, (16, 23), 'Your plan', SNOW, 'bold', 26, 'lm')
    for k, q in enumerate((.95, .82, .7, .57, .45, .32, .2, .1)):
        d.rectangle((30 + k * 54, 250 - 170 * q, 68 + k * 54, 250), SEA if k % 2 else SIGNAL)
    text(d, (30, 276), 'Now', INK, 'text', 20, 'lm')
    text(d, (w - 30, 276), 'Paid', INK, 'text', 20, 'rm')


@cell('film', 330, 186)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#1d3a4c')
    d.ellipse((w * .72, 56, w * .72 + 150, 206), '#f0b27a')
    d.rectangle((0, 160, w, h), '#2e6a7d')
    for k in range(6):
        d.line([(x, 180 + k * 14 + 4 * math.sin(x * .05 + k)) for x in range(0, w + 1, 8)], '#5a98a8', 3)
    d.polygon([(0, h), (0, 300), (w, 236), (w, h)], '#33363b')
    d.line((0, 338, w, 272), '#e8e0c8', 5)
    auto(d, 'sedan', 200, 296, 330, '#c9d2d8')
    text(d, (26, 44), 'TAKE THE COAST ROAD', SNOW, 'black', 36, 'lm')
    text(d, (28, 82), 'Free test drive, every day', SNOW, 'text', 24, 'lm')


for k, (title, lines, back) in enumerate((('0% FOR THE FIRST YEAR', ('Ask Finance today.', 'Bring your licence.'), SEA), ('WE BUY YOUR OLD CAR', ('Any colour.', 'Almost any condition.'), SIGNAL), ('TWO YEARS WARRANTY', ('Parts, paint and patience.',), '#3f6a58'))):
    @cell(f'offer{k}', 150, 210)
    def _(d, w, h, im, title=title, lines=lines, back=back, k=k):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((12, 12, w - 13, h - 13), None, SNOW, 3)
        words, row, y = title.split(), '', 60
        for word in words + ['']:
            if not word or d.textlength(row + ' ' + word, font('black', 42)) > w - 50:
                text(d, (w / 2, y), row, SNOW, 'black', 42, most=w - 44)
                y += 46
                row = word
            else:
                row = (row + ' ' + word).strip()
        auto(d, ('sedan', 'compact', 'suv')[k], 40, 320, 220, SNOW, back)
        for j, t in enumerate(lines):
            text(d, (w / 2, 352 + j * 28), t, SNOW, 'text', 21, most=w - 40)

for k, (year, kind, c) in enumerate(((1962, 'pickup', '#c8b48a'), (1978, 'sedan', '#b09a72'), (1994, 'compact', '#a88a62'))):
    @cell(f'photo{k}', 170, 130)
    def _(d, w, h, im, year=year, kind=kind, c=c, k=k):
        d.rectangle((0, 0, w, h), '#f3ead6')
        d.rectangle((16, 16, w - 16, h - 50), '#d8c6a0')
        d.rectangle((60, 66, 250, 170), '#8a7450')
        d.rectangle((50, 54, 260, 72), '#6a563a')
        text(d, (155, 86), 'VANTERRA', '#f3ead6', 'serif', 24)
        d.rectangle((16, 168, w - 16, h - 50), '#a8926a')
        auto(d, kind, 110 + 10 * k, 200, 190, c, '#5a4a34')
        text(d, (w / 2, h - 26), str(year), '#5a4630', 'hand', 30)


@cell('team', 250, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    text(d, (w / 2, 36), 'SELLER OF THE MONTH', SNOW, 'black', 34)
    for k, (name, n) in enumerate((('Mara', 14), ('Theo', 11), ('Inez', 9))):
        x = 90 + k * 160
        d.rounded_rectangle((x - 66, 72, x + 66, 250), 10, (SIGNAL, SEA, SLATE)[k])
        person(d, x, 126, 34, SKINS[(k * 2 + 1) % 5], HAIRS[k], COAL)
        d.rectangle((x - 66, 214, x + 66, 250), SNOW)
        text(d, (x, 232), name, INK, 'bold', 24)
        text(d, (x, 290), f'{n} cars', SNOW, 'bold', 28)


@cell('congrats', 420, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SIGNAL)
    text(d, (w / 2, 66), 'THE KEYS ARE YOURS', SNOW, 'black', 66, most=w - 60)
    text(d, (w / 2, 134), 'Enjoy the first mile', SNOW, 'hand', 46)


@cell('roadmat', 250, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#7fae7a')
    d.rectangle((330, 0, 420, 90), '#5f9ab4')
    for a, b, c, e in ((40, 60, 440, 60), (40, 280, 440, 280), (60, 40, 60, 300), (420, 40, 420, 300), (240, 60, 240, 280)):
        d.line((a, b, c, e), '#4a4d52', 46)
    for a, b, c, e in ((40, 60, 440, 60), (40, 280, 440, 280), (60, 40, 60, 300), (420, 40, 420, 300), (240, 60, 240, 280)):
        n = 9
        for k in range(0, n, 2):
            d.line((a + (c - a) * k / n, b + (e - b) * k / n, a + (c - a) * (k + 1) / n, b + (e - b) * (k + 1) / n), SNOW, 4)
    for x, y, c in ((110, 110, SIGNAL), (160, 180, SAND), (300, 120, SNOW), (330, 200, SEA)):
        d.rectangle((x, y, x + 50, y + 44), c)
        d.polygon([(x - 6, y), (x + 56, y), (x + 25, y - 24)], COAL)


@cell('hours', 110, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    emblem(d, w / 2, 56, 40)
    text(d, (w / 2, 126), 'WE ARE OPEN', SNOW, 'black', 26)
    for k, (a, b) in enumerate((('Mon-Fri', '9-20'), ('Saturday', '10-18'), ('Sunday', '11-16'))):
        text(d, (18, 176 + k * 38), a, SNOW, 'text', 21, 'lm')
        text(d, (w - 18, 176 + k * 38), b, SAND, 'bold', 21, 'rm')


@cell('paints', 420, 28)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    for k, t in enumerate(('Signal', 'Sunrise', 'Harbour', 'Palm', 'Dune', 'Foam', 'Night')):
        text(d, (w * (k + .5) / 7, h / 2), t, SNOW, 'bold', 26)


@cell('checklist', 90, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    text(d, (w / 2, 26), 'DELIVERY', INK, 'black', 26)
    for k, t in enumerate(('Washed', 'Polished', 'Fuel', 'Mats', 'Bow', 'Keys')):
        y = 62 + k * 30
        d.rectangle((16, y - 9, 34, y + 9), None, INK, 2)
        if k < 5:
            d.line((18, y, 24, y + 7, 36, y - 12), SIGNAL, 4)
        text(d, (48, y), t, INK, 'text', 20, 'lm')


for k in range(3):
    @cell(f'leaflet{k}', 74, 104)
    def _(d, w, h, im, k=k):
        kind = ('sports', 'sedan', 'suv')[k]
        d.rectangle((0, 0, w, h), (SIGNAL, SEA, SAND)[k])
        text(d, (w / 2, 34), CARS[kind][0], SNOW, 'black', 26, most=w - 16)
        auto(d, kind, 14, 130, 120, SNOW, COAL)
        d.rectangle((0, 160, w, h), COAL)
        text(d, (w / 2, 184), 'VANTERRA', SNOW, 'black', 20)

for k, lines in enumerate((('Test drive', '14:30', 'full tank!'), ('Blue sedan:', 'keys in box 7', ''), ('Order more', 'red bows', ''))):
    @cell(f'note{k}', 80, 80)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', '#dfe8ea', '#f0cfc6')[k])
        for j, t in enumerate(lines):
            text(d, (12, 34 + j * 38), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)


@cell('contract', 80, 112)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    text(d, (14, 24), 'Contract of sale', INK, 'bold', 18, 'lm')
    for k in range(9):
        d.line((14, 50 + k * 14, w - 14 - 30 * (k % 3 == 2), 50 + k * 14), '#8a8c8e', 3)
    d.line([(20 + t, 196 - 9 * math.sin(t * .22)) for t in range(0, 70, 3)], '#2f4a9a', 3)


for name, words, back in (('s_finance', 'FINANCE', SEA), ('s_lounge', 'LOUNGE', SLATE), ('s_delivery', 'DELIVERY', SIGNAL), ('s_studio', 'COLOUR STUDIO', SLATE),
                          ('s_staff', 'STAFF ONLY', COAL), ('s_keys', 'KEYS', COAL), ('s_exit', 'EXIT', '#1f7a4a')):
    plate(name, words, back, SNOW, 200, 44)
plate('number', 'VAN 1', SNOW, COAL, 120, 28, 'black')


if __name__ == '__main__':
    save('dealer_signs')
