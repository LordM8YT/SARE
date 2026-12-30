"""The signs, boards, posters and screens of the police station: tex/police_signs.png and .json.

python3 police_signs.py WORLD    (a built Port Meridian: its radar.png is the map on the wall)
Every name, face and case here is made up.
"""
import os
import sys

from signkit import *


def badge(d, im, x, y, r, back=None):
    d.ellipse((x - r, y - r, x + r, y + r), GOLD)
    d.ellipse((x - r * .95, y - r * .95, x + r * .95, y + r * .95), NAVY)
    d.ellipse((x - r * .68, y - r * .68, x + r * .68, y + r * .68), GOLD)
    d.ellipse((x - r * .65, y - r * .65, x + r * .65, y + r * .65), '#21406a')
    star(d, x, y, r * .60, '#8f6f2c')
    star(d, x, y - r * .015, r * .57, GOLD)
    d.ellipse((x - r * .2, y - r * .2, x + r * .2, y + r * .2), NAVY)
    for k in range(3):                                             # the sea in the middle
        d.arc((x - r * .15, y - r * .08 + k * r * .07, x, y + r * .02 + k * r * .07), 180, 360, CREAM, max(1, int(r * .02)))
        d.arc((x, y - r * .08 + k * r * .07, x + r * .15, y + r * .02 + k * r * .07), 0, 180, CREAM, max(1, int(r * .02)))
    round_text(im, x, y, r * .81, 'PORT MERIDIAN', CREAM, r * .19)
    round_text(im, x, y, r * .81, 'POLICE', CREAM, r * .19, math.pi, True)


@cell('badge', 420, 420)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#8a6a44')
    badge(d, im, w / 2, h / 2, w * .49)


@cell('map', 420, 420)
def _(d, w, h, im):
    im.paste(Image.open(os.path.join(sys.argv[1], 'radar.png')).convert('RGB').resize((w, h), Image.Resampling.LANCZOS))
    for k, (x, y) in enumerate(((.5, .56), (.33, .4), (.62, .7), (.4, .75), (.7, .35), (.56, .3))):
        c = (RED, '#e0a21c', TEAL)[k % 3]
        d.ellipse((x * w - 12, y * h - 12, x * w + 12, y * h + 12), c, 'white', 3)
    d.rectangle((0, 0, w, 50), NAVY)
    text(d, (w / 2, 25), 'PATROL DISTRICTS', CREAM, 'bold', 30)
    for x in (.36, .66):
        d.line((x * w, 50, (x - .04) * w, h), NAVY, 4)
    d.line((0, .5 * h, w, .53 * h), NAVY, 4)
    for t, x, y in (('1', .1, .2), ('2', .48, .2), ('3', .85, .2), ('4', .1, .85), ('5', .48, .88), ('6', .85, .85)):
        text(d, (x * w, y * h), t, NAVY, 'black', 80)


for k, (name, crime, price) in enumerate((('"THE PELICAN"', 'BOAT THEFT', '$ 12,000'), ('M. HALLOWAY', 'FALSE NOTES', '$ 25,000'), ('"TWO-TONE"', 'CAR THEFT', '$ 8,000'), ('UNKNOWN', 'BANK ROBBERY', '$ 40,000'))):
    @cell(f'wanted{k}', 150, 212)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), ('#efe3c4', '#f1ecdf', '#eadfc6', '#f3eee2')[k])
        d.rectangle((8, 8, w - 8, h - 8), None, INK, 3)
        text(d, (w / 2, 46), 'WANTED', INK, 'black', 62)
        d.rectangle((44, 88, w - 44, 280), '#a9a592')
        part = Image.new('RGB', (w - 88, 192), '#a9a592')
        q = ImageDraw.Draw(part)
        if k < 3:
            person(q, part.width / 2, 86, 52, SKINS[k], HAIRS[k + 1], ('#4c5648', '#6b3431', '#33414f')[k])
        else:
            q.ellipse((part.width / 2 - 50, 26, part.width / 2 + 50, 142), INK)
            q.ellipse((part.width / 2 - 100, 128, part.width / 2 + 100, 330), INK)
            text(q, (part.width / 2, 84), '?', '#a9a592', 'black', 70)
        im.paste(part, (44, 88))
        text(d, (w / 2, 306), name, INK, 'bold', 32, most=w - 40)
        text(d, (w / 2, 338), crime, RED, 'bold', 24, most=w - 40)
        text(d, (w / 2, 378), price, INK, 'black', 38, most=w - 40)


@cell('height', 130, 424)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#e9e6dd')                          # from 1.0 to 2.1 m
    for k in range(23):
        y = h - k * h / 22
        big = k % 2 == 0
        d.line((0, y, w * (1 if big else .4), y), INK, 5 if big else 2)
        if big and 0 < k < 22:
            text(d, (w * .7, y - 17), str(100 + k * 5), INK, 'bold', 28)


@cell('case', 420, 280)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#b58a5a')
    for _k in range(5000):
        x, y = rnd.random() * w, rnd.random() * h
        d.point((x, y), rnd.choice(('#a57a4c', '#c79c6b', '#8f6a42')))
    spots = [(110, 110), (320, 90), (540, 130), (730, 100), (150, 330), (390, 300), (620, 350), (740, 450), (300, 470), (90, 490), (510, 490)]
    for k, (x, y) in enumerate(spots):
        im2 = Image.new('RGBA', (130, 150), (0, 0, 0, 0))
        q = ImageDraw.Draw(im2)
        q.rectangle((8, 8, 122, 142), ('#f6f3ea', '#f3e27a', '#f6f3ea', '#cfe3ea')[k % 4])
        if k % 4 in (0, 2):
            q.rectangle((16, 16, 114, 108), '#8f9a98')
            sub = Image.new('RGB', (98, 92), ('#8f9a98', '#6f8291')[k % 2])
            s = ImageDraw.Draw(sub)
            if k % 3:
                person(s, 49, 42, 24, SKINS[k % 5], HAIRS[k % 5], ('#4c5648', '#6b3431', '#33414f')[k % 3])
            else:
                s.rectangle((0, 50, 98, 92), '#55524c')
                s.rectangle((14, 34, 84, 62), ('#7a2b25', '#d9d5c8')[k % 2])
                s.ellipse((20, 54, 38, 72), INK)
                s.ellipse((60, 54, 78, 72), INK)
            im2.paste(sub, (16, 16))
        else:
            for j in range(6):
                q.line((20, 32 + j * 17, 20 + rnd.randint(50, 88), 32 + j * 17), '#3b4b6b', 4)
        im2 = im2.rotate(rnd.uniform(-9, 9), Image.Resampling.BICUBIC, expand=True)
        im.paste(im2, (int(x - im2.width / 2), int(y - im2.height / 2)), im2)
    for a, b in ((0, 1), (1, 5), (5, 4), (5, 2), (2, 3), (3, 6), (5, 8), (6, 10), (6, 7), (8, 9)):
        (x0, y0), (x1, y1) = spots[a], spots[b]
        d.line((x0, y0 - 58, x1, y1 - 58), '#c0231c', 4)
    for x, y in spots:
        d.ellipse((x - 7, y - 65, x + 7, y - 51), '#d8342b')


@cell('shifts', 420, 280)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f4f6f5')
    text(d, (30, 40), 'SHIFTS THIS WEEK', '#1c3f8f', 'hand', 46, 'lm')
    days = ('MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT', 'SUN')
    for k, day in enumerate(days):
        x = 180 + k * 92
        text(d, (x + 40, 98), day, INK, 'bold', 24)
        d.line((x - 6, 80, x - 6, 440), '#9aa7b5', 2)
    for j, name in enumerate(('Vance', 'Okafor', 'Reyes', 'Lindqvist', 'Marsh', 'Dufour')):
        y = 145 + j * 50
        d.line((20, y - 25, w - 30, y - 25), '#9aa7b5', 2)
        text(d, (30, y), name, '#1c3f8f', 'hand', 34, 'lm')
        for k in range(7):
            c = rnd.choice(('D', 'D', 'N', 'E', '', 'off'))
            text(d, (220 + k * 92, y), c, {'N': '#b3261e', 'off': '#8b9099'}.get(c, '#1f7a43'), 'hand', 32)
    text(d, (30, 480), 'Unit 4: brakes!!', RED, 'hand', 40, 'lm')
    text(d, (w - 30, 520), 'who took my mug?  - Marsh', '#1c3f8f', 'hand', 32, 'rm')


@cell('briefing', 420, 236)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0f1c31')
    world = Image.open(os.path.join(sys.argv[1], 'radar.png')).convert('L').resize((h, h)).convert('RGB')
    world = Image.blend(world, Image.new('RGB', world.size, '#1d4f8a'), .55)
    im.paste(world, (w - h, 0))
    text(d, (30, 46), 'TONIGHT', GOLD, 'black', 54, 'lm')
    for k, line in enumerate(('Street race, Harbor Ave', 'False notes downtown', 'Stolen boats, marina', 'Check docks, pier 4')):
        d.ellipse((32, 116 + k * 68, 48, 132 + k * 68), GOLD)
        text(d, (62, 124 + k * 68), line, 'white', 'text', 26, 'lm', most=290)
    for x, y in ((.5, .4), (.7, .62), (.36, .7)):
        d.ellipse((w - h + x * h - 22, y * h - 22, w - h + x * h + 22, y * h + 22), None, '#ff5a4a', 6)


@cell('cctv', 256, 160)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#0a0d10')
    for k in range(4):
        x, y = k % 2 * w // 2, k // 2 * h // 2
        a, b = w // 2 - 6, h // 2 - 6
        d.rectangle((x + 3, y + 3, x + a, y + b), ('#46545a', '#3a4540', '#50524c', '#39424e')[k])
        d.polygon([(x + 3, y + b), (x + a, y + b), (x + a * .65, y + b * .45), (x + a * .35, y + b * .45)], ('#75807f', '#5c6a62', '#7a7a70', '#5b6675')[k])
        for j in range(3):
            q = x + 30 + j * 74 + k * 9
            d.rectangle((q, y + b * .5 + j * 8, q + 20, y + b * .5 + 44 + j * 8), '#1b2024')
        text(d, (x + 14, y + 20), f'CAM {k + 1}', '#d7f5d7', 'bold', 18, 'lm')


@cell('records', 256, 160)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#e6ebf0')
    d.rectangle((0, 0, w, 40), NAVY)
    text(d, (16, 20), 'MPD RECORDS', CREAM, 'bold', 22, 'lm')
    d.rectangle((16, 56, 136, 196), '#a9b4bd')
    part = Image.new('RGB', (120, 140), '#a9b4bd')
    person(ImageDraw.Draw(part), 60, 62, 36, SKINS[1], HAIRS[0], '#6b3431')
    im.paste(part, (16, 56))
    for k in range(6):
        d.rectangle((156, 60 + k * 24, 156 + (320, 250, 300, 180, 280, 220)[k], 70 + k * 24), '#7d8b99')
    for k in range(4):
        d.rectangle((16, 214 + k * 26, w - 16, 234 + k * 26), ('#d3dbe3', '#f7f9fb')[k % 2])
        d.rectangle((24, 220 + k * 26, 24 + 80 + k * 30, 228 + k * 26), '#5a6977')


for key, words in (('s_reception', 'RECEPTION'), ('s_offices', 'OFFICES'), ('s_briefing', 'BRIEFING ROOM'), ('s_interview', 'INTERVIEW 1'), ('s_watch', 'OBSERVATION'),
                   ('s_cells', 'CUSTODY'), ('s_armoury', 'ARMOURY'), ('s_evidence', 'EVIDENCE'), ('s_captain', 'CAPT. R. VANCE'), ('s_booking', 'BOOKING')):
    plate(key, words)
plate('s_exit', 'EXIT', '#1c7a44', 'white', 128)
plate('s_staff', 'STAFF ONLY', RED, 'white', 200)
plate('s_garage', 'VEHICLE BAY', '#d6a21c', INK, 256)
plate('s_c1', 'CELL 1', '#3a4048', 'white', 128)
plate('s_c2', 'CELL 2', '#3a4048', 'white', 128)
plate('s_c3', 'CELL 3', '#3a4048', 'white', 128)
plate('s_rec', 'RECORDING', '#2a0f0d', '#ff5546', 160)


@cell('rules', 150, 212)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), 'white')
    d.rectangle((0, 0, w, 64), RED)
    text(d, (w / 2, 32), 'CUSTODY RULES', 'white', 'bold', 34, most=w - 30)
    for k, line in enumerate(('Empty your pockets', 'No shouting', 'One phone call', 'Ask for a lawyer', 'Hands off the bars', 'Soup is at six')):
        text(d, (22, 100 + k * 52), f'{k + 1}', RED, 'black', 32, 'lm')
        text(d, (54, 100 + k * 52), line, INK, 'text', 25, 'lm', most=w - 70)


@cell('recruit', 150, 212)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), TEAL)
    for k in range(9):
        d.pieslice((-w, h * .1, 2 * w, h * .1 + 3 * w), 180 + k * 20, 190 + k * 20, '#2b8792')
    person(d, w / 2, 190, 62, SKINS[3], HAIRS[3], NAVY, True)
    d.rectangle((0, 316, w, h), NAVY)
    text(d, (w / 2, 348), 'YOUR CITY', GOLD, 'black', 42, most=w - 30)
    text(d, (w / 2, 392), 'NEEDS YOU', CREAM, 'black', 42, most=w - 30)


@cell('belt', 150, 212)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f0b429')
    d.line((40, 60, w - 40, 300), INK, 44)
    d.rectangle((w / 2 - 36, 150, w / 2 + 36, 214), RED)
    d.rectangle((0, 316, w, h), INK)
    text(d, (w / 2, 348), 'CLICK IT.', '#f0b429', 'black', 42, most=w - 30)
    text(d, (w / 2, 392), 'EVERY TIME', 'white', 'black', 42, most=w - 30)


for k in range(4):
    @cell(f'officer{k}', 104, 132)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), ('#5d7a94', '#8a8f86', '#59788a', '#7c8794')[k])
        person(d, w / 2, 104, 52, SKINS[(k * 2 + 1) % 5], HAIRS[(k + 2) % 5], NAVY, True)
        d.rectangle((0, h - 34, w, h), '#e8dfc8')
        text(d, (w / 2, h - 17), ('A. OKAFOR', 'S. REYES', 'T. MARSH', 'E. DUFOUR')[k], INK, 'bold', 20)


for k in range(3):
    @cell(f'note{k}', 92, 130)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), ('#f7f5ee', '#dfe9f2', '#f6ecc4')[k])
        text(d, (w / 2, 28), ('NOTICE', 'LOST CAT', 'TEAM GAME')[k], (NAVY, RED, TEAL)[k], 'black', 28, most=w - 20)
        if k == 1:
            d.ellipse((50, 70, 134, 150), '#c98a3c')
            d.polygon([(56, 92), (60, 54), (86, 76)], '#c98a3c')
            d.polygon([(128, 92), (124, 54), (98, 76)], '#c98a3c')
            d.ellipse((72, 98, 82, 110), INK)
            d.ellipse((102, 98, 112, 110), INK)
        for j in range(4 if k == 1 else 9):
            y = (174 if k == 1 else 62) + j * 21
            d.line((18, y, 18 + rnd.randint(90, w - 36), y), '#737a80', 4)


@cell('cert', 170, 130)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f6f0dd')
    d.rectangle((12, 12, w - 12, h - 12), None, GOLD, 6)
    text(d, (w / 2, 60), 'FOR BRAVERY', NAVY, 'serif', 36)
    for k in range(3):
        d.line((80, 106 + k * 26, w - 80, 106 + k * 26), '#a79c80', 3)
    star(d, w / 2, h - 52, 32, GOLD)


@cell('ticket', 96, 56)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#160a08')
    text(d, (w / 2, h / 2), '047', '#ff4b32', 'black', 78)


if __name__ == '__main__':
    save('police_signs')
