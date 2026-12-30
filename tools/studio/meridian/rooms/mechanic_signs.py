"""Signs, posters and screens for Torque & Sons. python3 mechanic_signs.py writes tex/mechanic_signs.png."""
from signkit import *

RUST, COAL, CHALK, PETROL, MUSTARD, MOSS = '#c8481f', '#1b1d20', '#fff6e2', '#245a66', '#e0b035', '#4d6b4a'


def gear(d, x, y, r, colour, hole, teeth=12):
    p = []
    for k in range(teeth):
        for u, q in ((-.3, .82), (-.2, 1), (.2, 1), (.3, .82)):
            a = math.tau * (k + u) / teeth
            p.append((x + r * q * math.cos(a), y + r * q * math.sin(a)))
    d.polygon(p, colour)
    d.ellipse((x - r * .62, y - r * .62, x + r * .62, y + r * .62), hole)


def spanner(d, x, y, long, turn, colour, back):
    """An open-ended spanner, its middle on x, y."""
    c, s = math.cos(turn), math.sin(turn)
    q = lambda u, v: (x + u * c - v * s, y + u * s + v * c)
    w = long * .075
    d.polygon([q(-long * .4, -w), q(long * .4, -w), q(long * .4, w), q(-long * .4, w)], colour)
    for e in (-1, 1):
        a, b = q(e * long * .42, 0)
        r = long * .14
        d.ellipse((a - r, b - r, a + r, b + r), colour)
        d.polygon([q(e * long * .42, -w * .9), q(e * long * .6, -w * 1.1), q(e * long * .6, w * 1.1), q(e * long * .42, w * .9)], back)


def emblem(d, x, y, r, back=COAL):
    gear(d, x, y, r, RUST, CHALK)
    for t in (math.pi / 4, -math.pi / 4):
        spanner(d, x, y, r * 1.02, t, back, CHALK)


@cell('emblem', 180, 180)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    emblem(d, w / 2, h / 2, w / 2 - 10)


for k in (1, 2, 3):
    @cell(f'bay{k}', 120, 120)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), RUST)
        text(d, (w / 2, h / 2 + 4), str(k), CHALK, 'black', 210)


@cell('services', 250, 300)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    d.rectangle((0, 0, w, 104), RUST)
    text(d, (w / 2, 54), 'WHAT WE DO', CHALK, 'black', 62)
    for k, (a, b) in enumerate((('Engine', 'If it turns, we listen'), ('Brakes', 'Checked while you wait'), ('Tyres', 'Fitted and balanced'), ('Bodywork', 'Dents out, paint on'), ('Towing', 'Day and night'), ('Second opinions', 'Always free'))):
        y = 146 + k * 74
        gear(d, 50, y + 12, 20, MUSTARD, COAL, 8)
        text(d, (92, y), a, CHALK, 'bold', 34, 'lm')
        text(d, (92, y + 32), b, '#c9c0ac', 'text', 23, 'lm')


@cell('jobs', 380, 220)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#22262c')
    d.rectangle((0, 0, w, 58), RUST)
    text(d, (22, 30), 'TODAY IN THE WORKSHOP', CHALK, 'black', 32, 'lm')
    text(d, (w - 22, 30), '16:00', CHALK, 'bold', 30, 'rm')
    for k, (bay, kind, job, state, c) in enumerate((('1', 'compact', 'Respray', 'Primer dry', MUSTARD), ('2', 'suv', 'Brakes, front', 'On the lift', '#4f9aa8'), ('3', 'sports', 'Oil and filter', 'Ready 17:30', '#5da065'), ('Yard', 'pickup', 'Gearbox', 'Waiting for parts', '#8a8f95'))):
        y = 108 + k * 88
        d.rounded_rectangle((18, y - 36, w - 18, y + 38), 10, '#2e343c')
        text(d, (62, y), bay, CHALK, 'black', 36, most=76)
        auto(d, kind, 116, y + 22, 128, ('#a9adaf', '#b08a5c', '#e0a93a', '#8a6b48')[k], '#101418')
        text(d, (272, y), job, CHALK, 'bold', 30, 'lm')
        d.rounded_rectangle((520, y - 22, w - 34, y + 22), 10, c)
        text(d, (623, y), state, COAL, 'bold', 24, most=196)


@cell('records', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0f1')
    d.rectangle((0, 0, w, 44), COAL)
    text(d, (16, 23), 'Job card 0417', CHALK, 'bold', 26, 'lm')
    auto(d, 'suv', 24, 150, 190, '#b08a5c')
    for k, t in enumerate(('Discs', 'Pads', 'Fluid', 'Test drive')):
        y = 76 + k * 34
        d.rectangle((250, y - 11, 272, y + 11), None, INK, 2)
        if k < 2:
            d.line((253, y, 260, y + 8, 276, y - 13), MOSS, 5)
        text(d, (288, y), t, INK, 'text', 24, 'lm')
    d.rectangle((24, 226, w - 24, 250), '#d3d8da')
    d.rectangle((24, 226, 24 + (w - 48) * .5, 250), RUST)


@cell('stock', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#eef0f1')
    d.rectangle((0, 0, w, 44), PETROL)
    text(d, (16, 23), 'Parts', CHALK, 'bold', 26, 'lm')
    for k, (t, n) in enumerate((('Oil filters', 34), ('Brake pads', 18), ('Spark plugs', 96), ('Bulbs', 52), ('Belts', 7), ('Batteries', 11))):
        y = 72 + k * 37
        text(d, (18, y), t, INK, 'bold', 23, 'lm')
        d.rectangle((210, y - 9, 400, y + 9), '#d3d8da')
        d.rectangle((210, y - 9, 210 + 190 * min(1, n / 60), y + 9), RUST if n < 10 else PETROL)
        text(d, (w - 18, y), str(n), INK, 'text', 23, 'rm')


@cell('scan', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0f1a1e')
    for x in range(0, w, 40):
        d.line((x, 0, x, h), '#1c3038', 2)
    for y in range(0, h, 40):
        d.line((0, y, w, y), '#1c3038', 2)
    for c, a, q, y0 in (('#58c8a8', 44, .055, 120), ('#e0b035', 26, .11, 200)):
        d.line([(x, y0 + a * math.sin(x * q) * (.6 + .4 * math.sin(x * .017))) for x in range(0, w + 1, 3)], c, 5)
    text(d, (16, 28), 'ENGINE  820 rpm', CHALK, 'bold', 26, 'lm')
    d.rounded_rectangle((w - 134, h - 52, w - 14, h - 14), 8, '#3f8a5a')
    text(d, (w - 74, h - 32), 'NO FAULTS', CHALK, 'bold', 19)


@cell('ad_tyres', 230, 310)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), MUSTARD)
    d.polygon([(0, h), (0, 420), (w, 330), (w, h)], COAL)
    x, y, r = w / 2, 330, 168
    d.ellipse((x - r, y - r, x + r, y + r), '#26282b')
    for k in range(36):
        a = math.tau * k / 36
        d.line((x + r * .86 * math.cos(a), y + r * .86 * math.sin(a), x + r * math.cos(a + .06), y + r * math.sin(a + .06)), '#0f1012', 7)
    d.ellipse((x - r * .64, y - r * .64, x + r * .64, y + r * .64), '#c9ced2')
    d.ellipse((x - r * .54, y - r * .54, x + r * .54, y + r * .54), '#54595f')
    for k in range(5):
        a = math.tau * k / 5 - math.pi / 2
        d.line((x, y, x + r * .56 * math.cos(a), y + r * .56 * math.sin(a)), '#d8dcdf', 30)
    d.ellipse((x - 26, y - 26, x + 26, y + 26), RUST)
    text(d, (w / 2, 62), 'GRIP IS', COAL, 'black', 78)
    text(d, (w / 2, 126), 'EVERYTHING', COAL, 'black', 62, most=w - 40)
    text(d, (w / 2, h - 52), 'Ask for a free tread check', CHALK, 'bold', 28)


@cell('ad_oil', 230, 310)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PETROL)
    d.ellipse((60, 150, w - 60, 490), '#e8d9b4')
    d.polygon([(150, 270), (300, 270), (330, 310), (330, 440), (150, 440)], RUST)       # an oil can
    d.polygon([(318, 296), (396, 218), (408, 232), (330, 326)], RUST)
    d.rectangle((190, 248, 262, 272), COAL)
    d.rectangle((170, 322, 310, 396), CHALK)
    text(d, (240, 360), 'OIL', COAL, 'black', 60)
    d.polygon([(404, 250), (416, 290), (404, 304), (392, 290)], COAL)
    text(d, (w / 2, 66), 'CHANGE IT', CHALK, 'black', 72)
    text(d, (w / 2, 122), 'before it changes you', CHALK, 'hand', 42)
    text(d, (w / 2, h - 60), 'TORQUE & SONS', MUSTARD, 'black', 44)


@cell('safety', 170, 230)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f2ead8')
    d.rectangle((0, 0, w, 74), '#2458a0')
    text(d, (w / 2, 38), 'IN THE WORKSHOP', '#ffffff', 'black', 34, most=w - 24)
    for k, t in enumerate(('Goggles on', 'Gloves on', 'Sleeves in', 'Nobody under a car on a jack')):
        y = 124 + k * 86
        d.ellipse((22, y - 30, 82, y + 30), '#2458a0')
        d.line((38, y + 2, 50, y + 14, 68, y - 14), '#ffffff', 8)
        words = t.split(' ')
        if len(t) > 14:
            text(d, (98, y - 14), ' '.join(words[:3]), INK, 'bold', 26, 'lm', w - 108)
            text(d, (98, y + 14), ' '.join(words[3:]), INK, 'bold', 26, 'lm', w - 108)
        else:
            text(d, (98, y), t, INK, 'bold', 30, 'lm')


@cell('calendar', 150, 220)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), PAPER)
    d.rectangle((0, 0, w, 210), '#f0b27a')
    d.ellipse((180, 30, 270, 120), '#fbf2dc')
    d.polygon([(0, 160), (90, 110), (190, 150), (w, 104), (w, 210), (0, 210)], '#8a5a4a')
    d.rectangle((0, 184, w, 210), '#3a3d42')
    auto(d, 'sports', 30, 202, 210, RUST)
    text(d, (w / 2, 240), 'DECEMBER', INK, 'black', 34)
    for k in range(31):
        x, y = 34 + (k + 1) % 7 * 39, 284 + (k + 1) // 7 * 33
        text(d, (x, y), str(k + 1), RUST if (k + 1) % 7 > 4 else INK, 'bold', 20)
        if k < 18:
            d.line((x - 11, y - 10, x + 11, y + 10), '#7a7c80', 2)


@cell('founders', 230, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#efe3c8')
    d.rectangle((16, 16, w - 16, h - 56), '#c9b48c')
    d.rectangle((60, 40, w - 60, 78), '#7a5f3e')
    text(d, (w / 2, 60), 'TORQUE & SONS', '#efe3c8', 'serif', 28)
    auto(d, 'pickup', 40, 276, 230, '#a88a5c', '#5a4a34')
    for x, r, hair in ((300, 34, '#c9bfa8'), (360, 28, '#4a3a28'), (412, 24, '#4a3a28')):
        person(d, x, 180 + (34 - r) * 1.6, r, '#e0c49c', hair, '#6a563a')
    d.rectangle((0, h - 56, w, h), '#efe3c8')
    text(d, (w / 2, h - 28), 'Opening day', '#5a4630', 'hand', 34)


@cell('team', 250, 170)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    text(d, (w / 2, 36), 'YOUR MECHANICS', CHALK, 'black', 38)
    for k, name in enumerate(('Walt', 'Nico', 'Bea')):
        x = 90 + k * 160
        d.rounded_rectangle((x - 66, 72, x + 66, 270), 10, (PETROL, MOSS, MUSTARD)[k])
        person(d, x, 136, 36, SKINS[(k * 2 + 2) % 5], ('#8a8580', '#2b211c', '#6b4527')[k], RUST)
        d.rectangle((x - 66, 232, x + 66, 270), CHALK)
        text(d, (x, 251), name, INK, 'bold', 28)
    text(d, (w / 2, 310), 'One family, many spanners', '#c9c0ac', 'hand', 30)


@cell('hours', 110, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    emblem(d, w / 2, 58, 44)
    text(d, (w / 2, 128), 'COME IN', CHALK, 'black', 32)
    for k, (a, b) in enumerate((('Mon-Fri', '7-18'), ('Saturday', '9-15'), ('Towing', '24 h'))):
        text(d, (18, 178 + k * 38), a, CHALK, 'text', 21, 'lm')
        text(d, (w - 18, 178 + k * 38), b, MUSTARD, 'bold', 21, 'rm')


for name, title, line, back, mark in (('b_filter', 'OIL FILTER', 'fits most', RUST, 'ring'), ('b_pads', 'BRAKE PADS', 'set of four', '#2458a0', 'arc'), ('b_plugs', 'SPARK PLUGS', 'set of eight', MUSTARD, 'bolt'),
                                      ('b_bulbs', 'BULBS', 'warm white', PETROL, 'sun'), ('b_belt', 'BELT', 'heavy duty', MOSS, 'loop'), ('b_wiper', 'WIPERS', 'a pair', '#6a3a5a', 'line')):
    @cell(name, 110, 90)
    def _(d, w, h, im, title=title, line=line, back=back, mark=mark):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((0, h - 62, w, h), CHALK)
        x, y = w / 2, 58
        if mark in ('ring', 'sun'):
            if mark == 'sun':
                for k in range(8):
                    a = math.tau * k / 8
                    d.line((x + 26 * math.cos(a), y + 26 * math.sin(a), x + 44 * math.cos(a), y + 44 * math.sin(a)), CHALK, 6)
            d.ellipse((x - 34 + 14 * (mark == 'sun'), y - 34 + 14 * (mark == 'sun'), x + 34 - 14 * (mark == 'sun'), y + 34 - 14 * (mark == 'sun')), CHALK)
            if mark == 'ring':
                d.ellipse((x - 15, y - 15, x + 15, y + 15), back)
        elif mark == 'arc':
            d.arc((x - 60, y - 34, x + 60, y + 86), 200, 340, CHALK, 24)
        elif mark == 'bolt':
            d.polygon([(x + 12, y - 42), (x - 24, y + 8), (x - 2, y + 8), (x - 12, y + 42), (x + 24, y - 8), (x + 2, y - 8)], CHALK)
        elif mark == 'loop':
            d.rounded_rectangle((x - 66, y - 24, x + 66, y + 24), 24, None, CHALK, 10)
        else:
            d.line((x - 70, y + 20, x + 70, y - 14), CHALK, 10)
            d.line((x, y + 3, x + 20, y + 44), CHALK, 8)
        text(d, (w / 2, h - 40), title, COAL, 'black', 28, most=w - 16)
        text(d, (w / 2, h - 14), line, COAL, 'text', 19)


for k, (words, back, front) in enumerate((('PRT 417', CHALK, '#1d3f7a'), ('OLD 1', MUSTARD, COAL), ('TORQUE', '#2f5a46', CHALK), ('LUCKY 7', '#8a2f28', CHALK), ('BEA 002', CHALK, '#8a2f28'), ('SLOW 55', '#dfe6ea', COAL))):
    @cell(f'tag{k}', 116, 58)
    def _(d, w, h, im, words=words, back=back, front=front):
        d.rounded_rectangle((0, 0, w, h), 10, back)
        d.rounded_rectangle((5, 5, w - 6, h - 6), 8, None, front, 3)
        text(d, (w / 2, 20), 'PORT MERIDIAN', front, 'bold', 15)
        text(d, (w / 2, 68), words, front, 'black', 50, most=w - 26)


@cell('jobcard', 80, 112)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f7eecb')
    d.rectangle((0, 0, w, 34), RUST)
    text(d, (w / 2, 18), 'JOB CARD', CHALK, 'black', 24)
    for k, t in enumerate(('Oil', 'Filter', 'Brakes', 'Lights', 'Tyres')):
        y = 60 + k * 30
        d.rectangle((14, y - 9, 32, y + 9), None, INK, 2)
        if k % 3 != 2:
            d.line((16, y, 22, y + 7, 34, y - 11), '#2f4a9a', 4)
        text(d, (44, y), t, INK, 'text', 20, 'lm')
    d.line([(16 + t, 210 - 7 * math.sin(t * .25)) for t in range(0, 80, 3)], '#2f4a9a', 3)


for k, lines in enumerate((('Ring Mrs. Hall', 'car is done', ''), ('10 mm socket', 'WHO HAS IT?', ''), ('Friday:', 'cake', 'Bea brings'))):
    @cell(f'note{k}', 80, 80)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', '#f0cfc6', '#dfe8ea')[k])
        for j, t in enumerate(lines):
            text(d, (12, 34 + j * 38), t, '#3a3f6a', 'hand', 27, 'lm', w - 20)


@cell('gauge', 70, 70)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    for k in range(11):
        a = math.radians(140 + 26 * k)
        d.line((w / 2 + 46 * math.cos(a), h / 2 + 46 * math.sin(a), w / 2 + 60 * math.cos(a), h / 2 + 60 * math.sin(a)), RUST if k > 8 else INK, 5)
    a = math.radians(300)
    d.line((w / 2, h / 2, w / 2 + 46 * math.cos(a), h / 2 + 46 * math.sin(a)), RUST, 6)
    d.ellipse((w / 2 - 9, h / 2 - 9, w / 2 + 9, h / 2 + 9), INK)


@cell('stripes', 256, 20)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), COAL)
    for x in range(-40, w, 64):
        d.polygon([(x, h), (x + 32, h), (x + 72, 0), (x + 40, 0)], MUSTARD)


@cell('drum', 120, 70)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CHALK)
    d.rectangle((0, 0, w, 44), RUST)
    text(d, (w / 2, 23), 'WASTE OIL', CHALK, 'black', 32)
    text(d, (w / 2, 76), 'Not for the drain', INK, 'text', 24)
    text(d, (w / 2, 112), 'Ask Walt', INK, 'hand', 26)


for name, words, back in (('s_parts', 'PARTS', PETROL), ('s_staff', 'STAFF ONLY', COAL), ('s_office', 'RECEPTION', PETROL), ('s_paint', 'PAINT BOOTH', RUST), ('s_exit', 'EXIT', '#1f7a4a')):
    plate(name, words, back, CHALK, 200, 44)


if __name__ == '__main__':
    save('mechanic_signs')
