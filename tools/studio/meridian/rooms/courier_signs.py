"""Signs, labels, posters and screens for Swiftgull Courier. python3 courier_signs.py writes tex/courier_signs.png."""
from signkit import *

POST, CHALK, COAL, SEA, SAND, CARD, LEAF = '#c4302b', '#f0f1ee', '#1e2226', '#2f6a7a', '#e2b52c', '#c79a63', '#4a8a5a'


def gull(d, x, y, r, body, wing, beak=SAND):
    """The gull of the firm, seen from the side, flying to the right."""
    q = lambda pts: [(x + r * a, y - r * b) for a, b in pts]
    d.polygon(q([(-1.0, .02), (-.55, .16), (0, .2), (.5, .2), (.72, .1), (.6, -.06), (.1, -.2), (-.45, -.12), (-.98, -.12)]), body)
    d.ellipse((x + r * .42, y - r * .34, x + r * .78, y + r * .02), body)
    d.polygon(q([(.74, .2), (1.04, .1), (.74, .06)]), beak)
    d.polygon(q([(.25, .1), (-.1, .72), (-.75, 1.0), (-.5, .55), (-.4, .1)]), wing)
    d.polygon(q([(.32, .12), (.22, .62), (-.1, .95), (-.02, .5), (-.12, .1)]), body)
    d.ellipse((x + r * .6 - 3, y - r * .22 - 3, x + r * .6 + 3, y - r * .22 + 3), COAL)


@cell('mural', 420, 190)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), POST)
    d.ellipse((60, 30, 380, 350), '#d6453c')
    gull(d, 230, 220, 150, CHALK, '#d9dcd8')
    text(d, (600, 150), 'SWIFTGULL', CHALK, 'black', 76, most=430)
    text(d, (600, 226), 'WE STEAL CHIPS, NOT PARCELS', '#f3c9b8', 'bold', 28, most=430)


@cell('livery', 256, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    gull(d, 86, 104, 66, POST, '#8f211d')
    text(d, (334, 70), 'SWIFTGULL', POST, 'black', 62, most=330)
    text(d, (334, 124), 'COURIER', COAL, 'bold', 40)


@cell('badge', 120, 120)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), POST)
    gull(d, w / 2, h / 2 + 34, 92, CHALK, '#d9dcd8')


for k in range(1, 6):
    @cell(f'dock{k}', 100, 100)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), COAL)
        d.rectangle((8, 8, w - 9, h - 9), None, SAND, 5)
        text(d, (w / 2, h / 2 + 4), str(k), SAND, 'black', 150)

for k, (a, b) in enumerate((('A', 'HARBOR'), ('B', 'DOWNTOWN'), ('C', 'THE HILLS'), ('D', 'BEACH'), ('E', 'AIRPORT'))):
    plate(f'lane{k}', f'{a}  {b}', (SEA, POST, LEAF, '#d07a2a', COAL)[k], CHALK, 190, 44, 'black')


def bars(d, x, y, w, h, seed):
    r = random.Random(seed)
    u = x
    while u < x + w - 5:
        b = r.choice((2, 2, 4, 6))
        d.rectangle((u, y, u + b, y + h), COAL)
        u += b + r.choice((3, 3, 5))


for k, who in enumerate(('R. Ortega', 'The Print Shop', 'Halyard Bank', 'Bruno (cat)')):
    @cell(f'label{k}', 76, 52)
    def _(d, w, h, im, k=k, who=who):
        d.rectangle((0, 0, w, h), '#fbfaf5')
        d.rectangle((0, 0, w, 24), POST if k % 2 else COAL)
        text(d, (w / 2, 13), 'SWIFTGULL', CHALK, 'black', 18)
        text(d, (10, 42), who, COAL, 'bold', 18, 'lm', w - 20)
        bars(d, 10, 58, w - 20, 34, k)


@cell('carton', 90, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CARD)
    d.rectangle((0, h * .42, w, h * .58), '#dcc08c')
    for k, x in enumerate((38, 90, 142)):
        if k == 1:
            d.polygon([(x - 16, 24), (x + 16, 24), (x + 4, 44), (x + 4, 60), (x + 12, 64), (x - 12, 64), (x - 4, 60), (x - 4, 44)], '#6b4a2a')
        else:
            d.polygon([(x, 22), (x + 16, 42), (x + 6, 42), (x + 6, 64), (x - 6, 64), (x - 6, 42), (x - 16, 42)], '#6b4a2a')
    text(d, (w / 2, 140), 'FRAGILE', '#6b4a2a', 'black', 34, most=w - 20)


@cell('board', 360, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#10151a')
    text(d, (22, 28), 'DEPARTURES', SAND, 'black', 34, 'lm')
    text(d, (w - 22, 28), '16:00', CHALK, 'bold', 32, 'rm')
    for k, (t, where, dock, s, c) in enumerate((('16:05', 'Harbor and Foundry', '1', 'Loading', SAND), ('16:10', 'Downtown', '3', 'Loading', SAND), ('16:20', 'The Hills', '2', 'On time', '#58c8a8'),
                                                ('16:35', 'Beach', '4', 'On time', '#58c8a8'), ('16:50', 'Airport freight', '5', 'Late, gulls', '#ff6a4c'))):
        y = 86 + k * 56
        d.rectangle((14, y - 24, w - 14, y + 24), '#1a2229')
        text(d, (26, y), t, CHALK, 'bold', 28, 'lm')
        text(d, (130, y), where, CHALK, 'text', 28, 'lm')
        text(d, (470, y), dock, SAND, 'black', 28)
        text(d, (w - 26, y), s, c, 'bold', 26, 'rm')


@cell('sorter', 220, 130)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#10181e')
    d.rectangle((0, 0, w, 40), SEA)
    text(d, (14, 21), 'BELT 1  RUNNING', CHALK, 'black', 24, 'lm')
    text(d, (w - 14, 21), '412 / h', CHALK, 'bold', 22, 'rm')
    d.rectangle((24, 120, w - 24, 140), '#3a4a54')
    for k in range(5):
        x = 60 + k * 80
        d.rectangle((x - 10, 140, x + 10, 200), '#3a4a54')
        d.rectangle((x - 18, 98 - 8 * (k % 2), x + 4, 118), (CARD, '#58c8a8')[k % 2])
        text(d, (x, 226), 'ABCDE'[k], ('#58c8a8', '#58c8a8', SAND, '#58c8a8', '#58c8a8')[k], 'black', 28)


@cell('routes', 240, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f3efe2')
    r = random.Random(8)
    for x in range(8):
        for y in range(5):
            a, b = 16 + x * 50, 58 + y * 58
            d.rectangle((a, b, a + 42, b + 48), ('#dcd5c0', '#d2d8c6', '#e0ccb0')[(x * 2 + y) % 3])
    d.polygon([(420, 50), (w, 50), (w, h), (404, h), (430, 200)], '#8fb8c4')
    for k, c in enumerate((SEA, POST, LEAF, '#d07a2a')):
        p = [(212, 200)]
        for j in range(5):
            x, y = p[-1]
            p.append((min(max(x + r.choice((-50, 50, 100)), 12), 412), y) if j % 2 == k % 2 else (x, min(max(y + r.choice((-58, 58)), 54), 344)))
        d.line([(x + k * 3, y + k * 3) for x, y in p], c, 7)
        d.ellipse((p[-1][0] - 9, p[-1][1] - 9, p[-1][0] + 9, p[-1][1] + 9), c)
    d.rectangle((0, 0, w, 46), COAL)
    text(d, (16, 24), 'ROUTES THIS WEEK', CHALK, 'black', 28, 'lm')
    d.ellipse((198, 186, 226, 214), COAL)


@cell('lift', 130, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SAND)
    text(d, (w / 2, 46), 'LIFT WITH', COAL, 'black', 44, most=w - 24)
    text(d, (w / 2, 92), 'YOUR LEGS', COAL, 'black', 44, most=w - 24)
    d.ellipse((88, 128, 128, 168), COAL)
    d.line([(112, 172), (92, 240), (146, 262), (118, 318)], COAL, 24, 'curve')
    d.line([(108, 190), (168, 222)], COAL, 16)
    d.rectangle((158, 176, 226, 236), '#8a5a2c')
    text(d, (w / 2, 340), 'Your back has one owner', COAL, 'text', 20, most=w - 20)


@cell('wanted', 130, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#e9d9b4')
    text(d, (w / 2, 42), 'WANTED', '#5a3a22', 'serif', 58, most=w - 30)
    d.rectangle((34, 82, w - 34, 236), '#cdb98c')
    gull(d, w / 2 - 6, 200, 84, '#fbf8ef', '#9aa4a8')
    text(d, (w / 2, 264), 'KEVIN', '#5a3a22', 'black', 40)
    text(d, (w / 2, 302), 'for 11 sandwiches', '#5a3a22', 'text', 23, most=w - 20)
    text(d, (w / 2, 334), 'and one birthday cake', '#5a3a22', 'text', 23, most=w - 20)


@cell('prices', 200, 230)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.rectangle((0, 0, w, 70), POST)
    text(d, (w / 2, 37), 'SEND A PARCEL', CHALK, 'black', 40, most=w - 30)
    for k, (a, b, c) in enumerate((('Letter', 'fits a letterbox', '$2'), ('Small', 'a pair of shoes', '$6'), ('Medium', 'a birthday cake', '$9'), ('Large', 'a guitar', '$15'), ('Huge', 'bring a friend', '$30'))):
        y = 108 + k * 70
        s = 12 + k * 7
        d.rectangle((40 - s * .8, y + 14 - s, 40 + s * .8, y + 14), CARD, '#7a5a34', 2)
        text(d, (88, y - 12), a, COAL, 'bold', 30, 'lm')
        text(d, (88, y + 17), b, '#6b7075', 'text', 20, 'lm')
        text(d, (w - 18, y), c, POST, 'black', 38, 'rm')


@cell('safe', 220, 140)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), SEA)
    text(d, (w / 2, 50), 'DAYS SINCE A GULL GOT IN', CHALK, 'bold', 28, most=w - 30)
    d.rounded_rectangle((150, 82, 290, 252), 10, CHALK)
    text(d, (w / 2, 170), '0', POST, 'black', 150)


@cell('till', 90, 60)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.rectangle((0, 0, w, 26), POST)
    text(d, (10, 14), 'New parcel', CHALK, 'bold', 18, 'lm')
    text(d, (12, 52), '2.4 kg  Medium', COAL, 'text', 18, 'lm')
    text(d, (w - 12, 92), '$9.00', POST, 'black', 34, 'rm')


@cell('locker', 120, 90)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#142a33')
    text(d, (w / 2, 34), 'PICK UP HERE', CHALK, 'black', 30, most=w - 20)
    d.rounded_rectangle((36, 62, w - 36, 104), 8, CHALK)
    text(d, (w / 2, 83), '4 7 _ _', COAL, 'bold', 32)
    for k in range(6):
        d.rounded_rectangle((36 + (k % 3) * 60, 116 + (k // 3) * 30, 84 + (k % 3) * 60, 140 + (k // 3) * 30), 5, SEA)


@cell('weight', 60, 26)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0c1512')
    text(d, (w / 2, h / 2 + 2), '2.40 kg', '#5af0a0', 'bold', 34, most=w - 12)


@cell('list', 70, 98)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    text(d, (w / 2, 18), 'ROUTE B', POST, 'black', 24)
    for k in range(10):
        d.rectangle((12, 38 + k * 15, 21, 47 + k * 15), None, COAL, 2)
        d.line((30, 43 + k * 15, w - 14 - 26 * (k % 3 == 1), 43 + k * 15), '#8a8c8e', 3)
        if k < 6:
            d.line((12, 42 + k * 15, 16, 47 + k * 15, 24, 35 + k * 15), LEAF, 3)


for k, lines in enumerate((('Close the', 'window!!', 'KEVIN'), ('Dock 4', 'ramp sticks', ''), ('Cake for', 'Lena, Friday', ''))):
    @cell(f'note{k}', 76, 76)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', '#f0cfc6', '#dfe8ea')[k])
        for j, t in enumerate(lines):
            text(d, (12, 32 + j * 38), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)


for name, words, back in (('s_hall', 'SORTING HALL', COAL), ('s_staff', 'BREAK ROOM', SEA), ('s_desk', 'PARCEL DESK', POST), ('s_exit', 'EXIT', '#1f7a4a'), ('s_only', 'STAFF ONLY', COAL), ('s_lost', 'LOST AND FOUND', SAND), ('s_plate', 'SWG 07', CHALK)):
    plate(name, words, back, COAL if back in (SAND, CHALK) else CHALK, 200, 44)


if __name__ == '__main__':
    save('courier_signs')
