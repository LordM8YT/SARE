"""Signs, prints and pictures for Salt & Thread. python3 clothes_signs.py writes tex/clothes_signs.png."""
from signkit import *

ROSE, BLUSH, SAND, SEA, OCHRE, CREAMY, COAL = '#a13b55', '#efcfc2', '#e6d3b8', '#2f6f78', '#e0a93a', '#f7efe4', '#35343c'


def rgb(c):
    return Image.new('RGB', (1, 1), c).getpixel((0, 0))


@cell('logo', 420, 130)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), ROSE)
    text(d, (w / 2, h / 2 - 22), 'Salt & Thread', CREAMY, 'hand', 128, most=w - 60)
    text(d, (w / 2, h - 44), 'CLOTHES FROM THE COAST', '#f0c9b8', 'bold', 26)


@cell('bag', 130, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CREAMY)
    d.ellipse((60, 60, w - 60, 200), ROSE)
    text(d, (w / 2, 130), 'S&T', CREAMY, 'hand', 70)
    text(d, (w / 2, 246), 'Salt & Thread', ROSE, 'hand', 38)


def script(name, words, wide, back=ROSE, front=CREAMY):
    @cell(name, wide, 60)
    def _(d, w, h, im):
        d.rectangle((0, 0, w, h), back)
        d.rectangle((8, 8, w - 9, h - 9), None, front, 2)
        text(d, (w / 2, h / 2 - 3), words, front, 'hand', 66, most=w - 44)


script('s_fitting', 'Fitting rooms', 260)
script('s_shoes', 'Shoes', 170)
script('s_new', 'New this week', 260, SEA)
script('s_knits', 'Knitwear', 200, OCHRE, COAL)
script('s_pay', 'Till', 130)
plate('s_staff', 'STAFF ONLY', COAL, CREAMY, 200, 44, 'black')
plate('s_exit', 'EXIT', '#12804a', '#ffffff', 130, 48, 'black')
for k in range(6):
    @cell(f'n{k}', 56, 56)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), CREAMY)
        d.ellipse((6, 6, w - 6, h - 6), ROSE)
        text(d, (w / 2, h / 2), str(k + 1), CREAMY, 'serif', 70)


def figure(d, x, y, s, skin, hair, top, legs, extra, kind):
    """A drawn figure in the style of a fashion plate; y is the floor, s the height."""
    q = lambda u, v: (x + u * s, y - v * s)
    for t in (-1, 1):
        d.polygon([q(t * .015, .48), q(t * .085, .48), q(t * .075, .04), q(t * .035, .04)], legs)
        d.polygon([q(t * .03, .045), q(t * .08, .045), q(t * .12, .0), q(t * .03, .0)], COAL)
    if kind == 'coat':
        d.polygon([q(-.10, .82), q(.10, .82), q(.075, .62), q(.17, .26), q(-.17, .26), q(-.075, .62)], top)
        d.polygon([q(-.03, .82), q(.03, .82), q(.0, .66)], extra)
        d.line([q(0, .66), q(0, .27)], tuple(int(v * .75) for v in rgb(top)), max(2, int(s * .006)))
        d.polygon([q(-.08, .63), q(.08, .63), q(.078, .605), q(-.078, .605)], extra)
    elif kind == 'dress':
        d.polygon([q(-.08, .82), q(.08, .82), q(.055, .62), q(.2, .2), q(-.2, .2), q(-.055, .62)], top)
        for k in range(9):
            u = -.16 + .04 * k
            d.line([q(u * .4, .56), q(u, .21)], tuple(int(v * .86) for v in rgb(top)), max(2, int(s * .005)))
        d.polygon([q(-.058, .63), q(.058, .63), q(.056, .60), q(-.056, .60)], extra)
    else:
        d.polygon([q(-.095, .82), q(.095, .82), q(.08, .47), q(-.08, .47)], top)
        for k in range(6):
            d.polygon([q(-.088 + .001 * k, .78 - .055 * k), q(.088 - .001 * k, .78 - .055 * k), q(.087, .76 - .055 * k), q(-.087, .76 - .055 * k)], extra)
    arm = skin if kind == 'dress' else top
    d.line([q(-.085, .80), q(-.15, .63), q(-.12, .47)], arm, int(s * .04), 'curve')
    d.line([q(.085, .80), q(.18, .67), q(.085, .60)], arm, int(s * .04), 'curve')
    d.polygon([q(-.022, .88), q(.022, .88), q(.028, .80), q(-.028, .80)], skin)
    d.ellipse((*q(-.062, .995), *q(.062, .855)), hair)
    d.ellipse((*q(-.042, .965), *q(.042, .855)), skin)


for k, (a, b, args) in enumerate((('#f0c9b0', '#e08a6a', (SKINS[1], HAIRS[0], SEA, '#efe3cc', OCHRE, 'coat')), ('#cfe0de', '#8fbcbc', (SKINS[2], HAIRS[1], ROSE, SKINS[2], OCHRE, 'dress')),
                                  ('#f3e2bf', '#e0b45a', (SKINS[3], HAIRS[3], CREAMY, '#2f3a4c', '#2f4a6b', 'shirt')))):
    @cell(f'look{k}', 190, 270)
    def _(d, w, h, im, a=a, b=b, args=args, k=k):
        d.rectangle((0, 0, w, h), a)
        d.ellipse((w * .5 - 130, 70, w * .5 + 130, 330), CREAMY)
        d.polygon([(0, h * .74), (w * .3, h * .70), (w * .7, h * .75), (w, h * .71), (w, h), (0, h)], b)
        figure(d, w / 2, h - 60, 420, *args)
        text(d, (w / 2, 30), ('SHORE', 'LINEN', 'STRIPES')[k], COAL, 'serif', 44)
        text(d, (w / 2, h - 28), 'Salt & Thread', CREAMY, 'hand', 34)

PRINTS = (('TIDE', SEA, CREAMY), ('Salty', CREAMY, ROSE), ('PM 84', COAL, OCHRE), ('SURF', OCHRE, COAL), ('Gulls', '#7fa3b8', CREAMY), ('NOON', ROSE, '#f3e2bf'))
for k, (words, a, b) in enumerate(PRINTS):
    @cell(f'print{k}', 100, 100)
    def _(d, w, h, im, words=words, a=a, b=b, k=k):
        d.rectangle((0, 0, w, h), a)
        if k in (0, 3):
            for j in range(4):
                d.line([(x, 118 + j * 20 + 9 * math.sin(x * .07 + j)) for x in range(24, w - 22, 4)], b, 7)
        elif k in (1, 5):
            d.pieslice((40, 90, 160, 210), 180, 360, b)
            for j in range(7):
                t = math.pi * (1 + j / 6)
                d.line((100 + 70 * math.cos(t), 150 + 70 * math.sin(t), 100 + 90 * math.cos(t), 150 + 90 * math.sin(t)), b, 6)
        elif k == 4:
            for x, y, s in ((60, 130, 34), (130, 108, 26), (120, 164, 22)):
                d.arc((x - s, y - s / 2, x, y + s / 2), 190, 350, b, 6)
                d.arc((x, y - s / 2, x + s, y + s / 2), 190, 350, b, 6)
        else:
            d.rectangle((50, 104, 150, 170), None, b, 7)
        text(d, (w / 2, 58), words, b, 'black' if words.isupper() else 'hand', 60, most=w - 30)


@cell('coast', 380, 200)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f0c9b0')
    d.ellipse((520, 60, 640, 180), '#f7e6c8')
    for k, c in enumerate(('#d8927a', '#b8606a', '#7a4a66', '#2f5a6b', '#24424f')):
        y = 170 + 44 * k
        d.polygon([(0, h), (0, y)] + [(x, y + (26 - 3 * k) * math.sin(x * .009 * (1 + .3 * k) + k * 2)) for x in range(0, w + 1, 10)] + [(w, h)], c)


@cell('sizes', 256, 24)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CREAMY)
    for k, t in enumerate(('XS', 'S', 'M', 'L', 'XL', 'XXL')):
        text(d, (w * (k + .5) / 6, h / 2), t, ROSE, 'black', 30)


@cell('till', 200, 124)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), CREAMY)
    d.rectangle((0, 0, w, 40), ROSE)
    text(d, (14, 20), 'Salt & Thread', CREAMY, 'hand', 28, 'lm')
    for k, (a, b) in enumerate((('Coat, shore', '89.00'), ('T-shirt, tide', '19.00'), ('Belt', '14.50'))):
        text(d, (14, 72 + k * 34), a, INK, 'text', 22, 'lm')
        text(d, (w - 14, 72 + k * 34), b, INK, 'bold', 22, 'rm')
    d.rectangle((0, 184, w, h), COAL)
    text(d, (14, 216), 'Total', CREAMY, 'bold', 28, 'lm')
    text(d, (w - 14, 216), '122.50', OCHRE, 'black', 40, 'rm')


@cell('records', 240, 150)
def _(d, w, h, im):
    d.rectangle((0, 0, w, h), '#f4f0ea')
    d.rectangle((0, 0, 110, h), COAL)
    for k in range(6):
        d.rounded_rectangle((12, 20 + k * 44, 98, 50 + k * 44), 6, ROSE if k == 1 else '#4a4954')
    for k in range(6):
        x, y = 130 + (k % 3) * 114, 20 + (k // 3) * 140
        d.rectangle((x, y, x + 100, y + 96), (BLUSH, SAND, '#cfe0de')[k % 3])
        d.polygon([(x + 34, y + 18), (x + 66, y + 18), (x + 84, y + 40), (x + 70, y + 48), (x + 70, y + 86), (x + 30, y + 86), (x + 30, y + 48), (x + 16, y + 40)], (ROSE, SEA, OCHRE, COAL)[k % 4])
        d.line((x, y + 110, x + 70, y + 110), '#8a8278', 6)


for k, lines in enumerate((('Hem -3 cm', 'blue trousers', 'Friday!'), ('New coats', 'in window 2', ''), ('Thread:', 'rose, cream', 'and coal'))):
    @cell(f'note{k}', 80, 100)
    def _(d, w, h, im, lines=lines, k=k):
        d.rectangle((0, 0, w, h), ('#f7e3a8', CREAMY, '#f0cfc6')[k])
        for j, t in enumerate(lines):
            text(d, (12, 40 + j * 40), t, '#3a3f6a', 'hand', 28, 'lm', w - 20)

for k in range(3):
    @cell(f'sketch{k}', 90, 120)
    def _(d, w, h, im, k=k):
        d.rectangle((0, 0, w, h), CREAMY)
        figure(d, w / 2, h - 14, 215, '#e8d8c8', '#8a8078', (BLUSH, '#b8d0d0', '#ecd6a0')[k], '#d8d0c4', (ROSE, SEA, OCHRE)[k], ('dress', 'coat', 'shirt')[k])


if __name__ == '__main__':
    save('clothes_signs')
