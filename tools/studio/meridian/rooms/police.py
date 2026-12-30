"""The inside of the police station, in the building's own metres (see places_civic.police), its floor at z = 0."""
from roomparts import *

H = 3.27
FAR = ('desk', 'badge_wall', 'captain', 'offices_desks')   # still drawn when seen from across the street
SKY, CREAMY = 'plaster:#47668a', 'plaster:#f0eadb'
PAINT = [(1.1, SKY), (H, CREAMY)]
CLAY = 'plaster:#e4ddcc'
BLUE = 'steel:#2c4766:1'
IN = 0.08                       # half an inside wall


def windows():
    f = 0.13
    for c, w, lo, hi, blind in ((-43.19, 1.7, 1, 2.9, 0.35), (-39.56, 1.7, 1, 2.9, 0.5), (-35.94, 1.7, 1, 2.9, 0.35), (-32.31, 1.7, 1, 2.9, 0.6),
                                (-26.75, 2.2, 0.9, 2.9, 0.25), (-17.25, 2.2, 0.9, 2.9, 0.25), (-10.5, 1.8, 1, 2.9, 0.75), (-5.5, 1.8, 1, 2.9, 0.75)):
        opening('y', -29.7, c - w / 2, c + w / 2, lo - f, hi - f)
        with into('frames'):
            window_in('y', -29.7, c - w / 2, c + w / 2, lo - f, hi - f, 1, blind=blind)
    for c, w, lo, hi, bars in ((-25.9, 1.0, 2.5, 3.2, 1), (-30.1, 1.0, 2.5, 3.2, 1), (-34.3, 1.0, 2.5, 3.2, 1), (-39, 1.4, 2.0, 3.1, 1), (-43, 1.4, 2.0, 3.1, 1)):
        opening('y', -6.3, c - w / 2, c + w / 2, lo - f, hi - f)
        with into('frames'):
            window_in('y', -6.3, c - w / 2, c + w / 2, lo - f, hi - f, -1, blind=0, frame='steel:#59626b:1', bars=bars)
    for y0, y1, blind in ((-10.75, -9.25, 0.4), (-14.75, -13.56, 0.3), (-18.75, -17.25, 0.5), (-22.75, -21.25, 0.35), (-26.75, -25.25, 0.45)):
        opening('x', -45.7, y0, y1, 1 - f, 2.9 - f)
        with into('frames'):
            window_in('x', -45.7, y0, y1, 1 - f, 2.9 - f, 1, blind=blind)
    for c, blind in ((-26, 0.75), (-20, 0.95)):
        opening('x', -2.3, c - 0.85, c + 0.85, 1 - f, 2.9 - f)
        with into('frames'):
            window_in('x', -2.3, c - 0.85, c + 0.85, 1 - f, 2.9 - f, -1, blind=blind)
    for c in (-7, -14):
        opening('y', -6.3, c - 2.5, c + 2.5, 0, 3.3 - f)


def doorway(name, axis, at_, c, w, model, swing=90, double=False, thick=0.16, mat=OAK, trim=True, prompt='Open / close the door', floor=None):
    opening(axis, at_, c - w / 2, c + w / 2, 0, 2.32)
    if trim:
        with into('frames'):
            casing(axis, at_, c - w / 2, c + w / 2, 2.32, thick, mat, floor=floor)
    if not model:
        return
    p = lambda u: (at_, u, 0) if axis == 'x' else (u, at_, 0)
    turn = 90 if axis == 'x' else 0
    if double:
        door(name + '_a', model, p(c - w / 2), turn, swing, prompt=prompt, pair=name + '_b')
        door(name + '_b', model, p(c + w / 2), turn + 180, -swing, prompt=prompt)
    else:
        door(name, model, p(c - w / 2), turn, swing, prompt=prompt)


def doorways():
    leaf_glass('wing_glass', 1.2)
    leaf_wood('wing_wood', 1.1)
    leaf_steel('wing_steel', 1.1)
    leaf_steel('wing_back', 0.8)
    leaf_bars('wing_bars', 1.1)
    doorway('front', 'y', -29.85, -22, 2.4, 'wing_glass', 88, True, 0.3, BLUE, floor='terrazzo:#5d6672')
    doorway('rec_cor_w', 'y', -16, -26.7, 1.1, 'wing_wood', 92)
    doorway('rec_cor_e', 'y', -16, -17.7, 1.1, 'wing_wood', 92)
    doorway('off_cor', 'y', -16, -38.3, 1.1, 'wing_wood', -92)
    doorway('int_cor', 'y', -16, -9.7, 1.1, 'wing_wood', -92)
    doorway('watch_cor', 'y', -16, -4.2, 1.1, 'wing_wood', -92)
    doorway('rec_off', 'x', -30, -23.7, 1.1, 'wing_wood', 92)
    doorway('rec_brief', 'x', -14, -26.7, 1.1, 'wing_wood', -92)
    doorway('cor_arm', 'y', -13.4, -40.7, 1.1, 'wing_steel', 92, mat=BLUE)
    doorway('cor_gar', 'y', -13.4, -11.4, 1.1, 'wing_steel', -92, mat=BLUE)
    doorway('cor_back', 'y', -13.4, -20.7, 1.8, None, mat=BLUE)
    doorway('back', 'y', -6.15, -20.7, 1.6, 'wing_back', 88, True, 0.3, BLUE)
    opening('x', -6, -21.2, -18, 0.95, 2.35)            # the one-way window


# --- Furniture of our own -----------------------------------------------------------------------------------------------

def workdesk(x, y, turn=0, seed=1, look='records', wide=1.6, top=OAK, chair=True, second=None, visitor=False):
    """A desk in use. Whoever works here sits on the -y side."""
    r = random.Random(seed)
    with at(x, y, 0, turn):
        box((0, 0, 0.735), (wide, 0.78, 0.035), top, 0.006)
        for s in (-1, 1):
            tube([(s * (wide / 2 - 0.06), -0.33, 0), (s * (wide / 2 - 0.06), -0.33, 0.7), (s * (wide / 2 - 0.06), 0.33, 0.7), (s * (wide / 2 - 0.06), 0.33, 0)], 0.02, IRON, 6)
        box((0, 0.3, 0.48), (wide - 0.16, 0.02, 0.4), 'steel:#9aa4ab:1', 0.003)
        with at(wide / 2 - 0.32, 0.0, 0):
            box((0, 0, 0.36), (0.4, 0.6, 0.62), 'steel:#c4cacd:1', 0.006)
            for k in range(3):
                box((0, -0.306, 0.17 + k * 0.2), (0.37, 0.015, 0.185), 'steel:#c4cacd:1', 0.004)
                box((0, -0.32, 0.22 + k * 0.2), (0.13, 0.018, 0.014), STEEL, 0.003)
        solid((0, 0, 0.38), (wide, 0.78, 0.76))
        z = 0.7525
        a = r.uniform(-0.12, 0.05)
        with at(a, 0.12, z, r.uniform(-6, 6)):
            screen(look, 0, 0, 0, 0.56, tilt=-4)
        if second:
            with at(a - 0.6, 0.1, z, 18):
                screen(second, 0, 0, 0, 0.5, tilt=-4)
        thing('keyboard', a, -0.2, z, r.uniform(-4, 4))
        box((a + 0.32, -0.2, z + 0.012), (0.06, 0.1, 0.024), DARK, 0.01)
        thing('telephone', wide / 2 - 0.2, 0.12, z, -15)
        folders(-wide / 2 + 0.24 if not second else wide / 2 - 0.45, -0.12, z, r.randint(2, 6), r.uniform(-15, 15), seed)
        with at(wide / 2 - 0.3 if not second else -wide / 2 + 0.2, -0.2, z + 0.001, r.uniform(-20, 20)):
            pic(r.choice(('note0', 'note1', 'note2')), (0, 0, 0.002), 0.2, face='up')
        mug(-wide / 2 + 0.16, 0.24, z, r.choice(('#f2efe6', '#2c4766', '#8e2f28', '#d9b36a')))
        if r.random() < 0.6:
            with at(-wide / 2 + 0.4, 0.26, z):
                box((0, 0, 0.09), (0.15, 0.012, 0.18), 'wood:#5d4128', 0.004, rot=(-12, 0, 0))
        if chair:
            thing('office-chair', a + r.uniform(-0.1, 0.1), -0.78, 0, 180 + r.uniform(-35, 35))
        if visitor:
            for s in (-0.42, 0.42):
                thing('waiting-chair-blue', s, 0.92, 0, r.uniform(-8, 8))


def low_screen(x0, y0, x1, y1, high=1.35):
    """A cloth screen between desks."""
    L = math.hypot(x1 - x0, y1 - y0)
    with at((x0 + x1) / 2, (y0 + y1) / 2, 0, math.degrees(math.atan2(y1 - y0, x1 - x0))):
        n = max(1, round(L / 1.6))
        for k in range(n):
            u = -L / 2 + (k + 0.5) * L / n
            box((u, 0, high / 2 + 0.05), (L / n - 0.05, 0.045, high - 0.14), 'cloth:#5d7590', 0.008)
            box((u, 0, high - 0.005), (L / n, 0.06, 0.03), 'steel:#c4cacd:1', 0.004)
            box((u, 0, 0.09), (L / n, 0.06, 0.03), 'steel:#c4cacd:1', 0.004)
        for k in range(n + 1):
            box((-L / 2 + k * L / n, 0, high / 2), (0.05, 0.06, high), 'steel:#c4cacd:1', 0.005)
        solid((0, 0, high / 2), (L, 0.08, high))


def glazed(axis, at_, a, b, high=2.5, gap=None):
    """A partition of glass in oak posts. gap: (from, to) left open."""
    def bar(u, z, w, h, mat=OAK, t=0.07):
        box((at_, u, z) if axis == 'x' else (u, at_, z), (t, w, h) if axis == 'x' else (w, t, h), mat, 0.005)
    runs = [(a, b)] if not gap else [(a, gap[0]), (gap[1], b)]
    bar((a + b) / 2, high + 0.03, b - a, 0.09)
    wall(axis, at_ - 0.03, a, b, high + 0.07, H, CLAY, -1, step=0.5, col=False)
    wall(axis, at_ + 0.03, a, b, high + 0.07, H, CLAY, 1, step=0.5, col=False)
    solid((at_, (a + b) / 2, (high + H) / 2) if axis == 'x' else ((a + b) / 2, at_, (high + H) / 2), (0.1, b - a, H - high) if axis == 'x' else (b - a, 0.1, H - high))
    for p, q in runs:
        if q - p < 0.05:
            continue
        n = max(1, round((q - p) / 1.2))
        for k in range(n + 1):
            bar(min(max(p + (q - p) * k / n, p + 0.035), q - 0.035), high / 2, 0.07, high)
        bar((p + q) / 2, 0.45, q - p - 0.05, 0.8, 'wood:#b9854f', 0.045)
        bar((p + q) / 2, 0.88, q - p, 0.06)
        bar((p + q) / 2, 0.04, q - p, 0.08)
        bar((p + q) / 2, (0.91 + high) / 2, q - p - 0.05, high - 0.93, 'glass:#b8cdd2:.16', 0.01)
        bar((p + q) / 2, 1.5, q - p - 0.05, 0.12, 'glass:#f0f4f4:.5', 0.014)
        solid((at_, (p + q) / 2, high / 2) if axis == 'x' else ((p + q) / 2, at_, high / 2), (0.1, q - p, high) if axis == 'x' else (q - p, 0.1, high))


def nameplate(name, x, y, face, z=2.62, w=0.92):
    """The sign over a door, on two brackets."""
    with at(x, y, z, FACE[face]):
        box((0, -0.02, 0), (w + 0.04, 0.04, w / shape(name) + 0.04), 'smooth:#142342:1', 0.006)
        pic(name, (0, -0.0415, 0), w, glow=1)


def trophies(x, y, turn):
    """A glazed oak case with cups and medals."""
    with at(x, y, 0, turn):
        box((0, 0, 0.4), (1.7, 0.42, 0.8), OAK, 0.008)
        for s in (-0.42, 0.42):
            box((s, -0.215, 0.42), (0.78, 0.02, 0.62), 'wood:#b9854f', 0.01)
            cyl((s - 0.3 * (1 if s > 0 else -1), -0.235, 0.5), 0.014, 0.03, BRASS, 'y', 10)
        box((0, 0.2, 1.4), (1.7, 0.02, 1.2), 'cloth:#2c4766', 0)
        for s in (-0.83, 0.83):
            box((s, 0, 1.4), (0.04, 0.42, 1.2), OAK, 0.005)
        for z in (1.22, 1.62):
            box((0, 0, z), (1.62, 0.36, 0.012), 'glass:#b8cdd2:.35', 0)
        box((0, 0, 2.02), (1.74, 0.46, 0.05), OAK, 0.008)
        box((0, -0.2, 1.4), (1.62, 0.006, 1.18), 'glass:#b8cdd2:.10', 0)
        box((0, -0.05, 1.99), (1.5, 0.05, 0.012), GLOW, 0)
        light((0, -0.05, 1.96), 10, (1.4, 0.05))
        r = random.Random(4)
        for z in (0.80, 1.226, 1.626):
            for k in range(5):
                u, h = -0.62 + k * 0.31, r.uniform(0.16, 0.3) * (1 if z < 1.5 else 0.85)
                m = BRASS if (k + int(z * 3)) % 3 else STEEL
                if (k + int(z * 10)) % 4 == 1:
                    box((u, 0.08, z + 0.12), (0.2, 0.012, 0.24), 'wood:#5d4128', 0.006, rot=(-10, 0, 0))
                    cyl((u, 0.06, z + 0.14), 0.06, 0.012, m, 'y', 18)
                    continue
                box((u, 0, z + 0.025), (0.09, 0.09, 0.05), 'wood:#3a281a', 0.004)
                lathe([(0, 0.05), (0.03, 0.05), (0.01, 0.08), (0.012, h * 0.45), (0.05, h * 0.6), (0.06, h), (0.052, h), (0.03, h * 0.62), (0, h * 0.6)], m, 14, (u, 0, z))
                for s in (-1, 1):
                    tube([(u + s * 0.055, 0, z + h * 0.92), (u + s * 0.095, 0, z + h * 0.85), (u + s * 0.08, 0, z + h * 0.66), (u + s * 0.045, 0, z + h * 0.6)], 0.005, m, 5)
        solid((0, 0, 1.02), (1.74, 0.46, 2.05))


# --- Rooms ------------------------------------------------------------------------------------------------------------------

def reception():
    room('reception', -30 + IN, -29.7, -14 - IN, -16 - IN, H, 'terrazzo:#d8d0c0', PAINT)
    with into('reception_shell'):
        def ring(x0, y0, x1, y1, w, mat, z):
            slab(x0, x1, y0, y1, z, mat, 1, holes=[(x0 + w, x1 - w, y0 + w, y1 - w)], step=0.6, col=False)
        ring(-29.3, -29.1, -14.7, -21.9, 0.28, 'terrazzo:#2f4a6b', 0.004)
        ring(-28.92, -28.72, -15.08, -22.28, 0.06, 'terrazzo:#c99a52', 0.004)
    with into('reception_floor'):
        disc('badge', (-22, -25.6, 0.002), 1.35, 'up', 56, BRASS, 0.005)
        # the mat inside the front doors
        box((-22, -28.9, 0.008), (2.5, 1.3, 0.016), 'cloth:#2b2f36', 0.005)
    with into('reception_ceiling'):
        for k, y in enumerate((-28.2, -25.4, -22.6, -19.8, -17.2)):
            box((-22, y, H - 0.14), (15.84, 0.2, 0.28), 'wood:#8a5f3a', 0.012)
            for x in (-29.86, -14.14):
                box((x, y, H - 0.36), (0.12, 0.16, 0.2), 'wood:#8a5f3a', 0.012)
        for y in (-26.8, -24.0, -21.2, -18.5):
            for x in (-27.4, -23.8, -20.2, -16.6):
                panel(x, y, H, power=62)
        for n, (x, y) in enumerate(((-26, -26.8), (-18, -26.8), (-26, -21.2), (-18, -21.2))):
            lamp(f'reception_{n}', (x, y, H - 0.3), radius=6, strength=0.5, power=0)
        for x in (-25.4, -18.6):
            box((x, -24.6, H / 2), (0.44, 0.44, H), CLAY, 0.02, col=True)
            box((x, -24.6, 0.62), (0.52, 0.52, 1.16), OAK, 0.012)
            box((x, -24.6, 1.22), (0.58, 0.58, 0.05), 'wood:#8a5f3a', 0.012)
            box((x, -24.6, 0.07), (0.58, 0.58, 0.14), 'wood:#7d5a38', 0.012)
            box((x, -24.6, H - 0.34), (0.56, 0.56, 0.12), 'wood:#8a5f3a', 0.012)
            for s in (-1, 1):
                for a in (0, 90):
                    with at(x, -24.6, 0, a):
                        box((0, s * 0.265, 0.66), (0.34, 0.012, 0.84), 'wood:#b9854f', 0.005)
    with into('desk'):
        x0, x1, y = -25.4, -18.6, -20.5
        box(((x0 + x1) / 2, y + 0.06, 0.52), (x1 - x0, 0.5, 1.04), 'smooth:#22344c:1', 0.005)
        n = 62
        for k in range(n):
            u = x0 + 0.05 + (k + 0.5) * (x1 - x0 - 0.1) / n
            box((u, y - 0.215, 0.56), (0.062, 0.04, 0.88), OAK, 0.006)
        box(((x0 + x1) / 2, y - 0.2, 0.06), (x1 - x0, 0.03, 0.12), STEEL, 0.004)
        box(((x0 + x1) / 2, y - 0.02, 1.07), (x1 - x0 + 0.1, 0.62, 0.06), 'gloss:#e9e4d8:1', 0.012)
        box(((x0 + x1) / 2, y - 0.262, 1.02), (x1 - x0 - 0.1, 0.008, 0.014), 'glow:#ffe2ae', 0)
        light(((x0 + x1) / 2, y - 0.3, 1.0), 10, (6, 0.03), '#ffe2ae')
        box(((x0 + x1) / 2, y + 0.62, 0.74), (x1 - x0, 0.68, 0.035), OAK, 0.006)
        solid(((x0 + x1) / 2, y + 0.3, 0.55), (x1 - x0 + 0.1, 1.3, 1.1))
        # the way behind the desk is on its left; its right end is closed
        box((x1 - 0.12, -18.1, 0.5), (0.1, 3.7, 1.0), OAK, 0.008, col=True)
        box((x1 - 0.12, -18.1, 1.02), (0.18, 3.74, 0.05), 'gloss:#e9e4d8:1', 0.01)
        for k in range(4):                              # glass on the counter with a gap to talk through
            u = x0 + 0.9 + k * 1.67
            box((u, y + 0.1, 1.68), (1.3, 0.012, 0.86), 'glass:#b8cdd2:.08', 0)
            for s in (-0.6, 0.6):
                cyl((u + s, y + 0.1, 1.24), 0.012, 0.28, STEEL, seg=8)
                box((u + s, y + 0.1, 1.108), (0.07, 0.07, 0.014), STEEL, 0.003)
        for u, s in ((-24.4, 'records'), (-22, 'cctv'), (-19.8, 'records')):
            with at(u, y + 0.6, 0.7575, 180):
                screen(s, 0, 0.08, 0, 0.54, tilt=-4)
                thing('keyboard', 0, -0.17, 0, 0)
            thing('office-chair', u + 0.1, y + 1.55, 0, 12)
        thing('telephone', -23.2, y + 0.7, 0.7575, 170)
        thing('telephone', -20.7, y + 0.7, 0.7575, 190)
        folders(-23.5, y + 0.55, 0.7575, 5, 10, 3)
        folders(-21.0, y + 0.5, 0.7575, 3, -10, 4)
        mug(-21.3, y + 0.75, 0.7575, '#2c4766')
        mug(-24.95, y + 0.7, 0.7575)
        for u in (-24.0, -20.4):                        # pens, forms and a bell on the counter
            with at(u, y - 0.13, 1.101):
                lathe([(0, 0), (0.05, 0), (0.05, 0.012), (0.042, 0.03), (0.02, 0.045), (0.006, 0.05), (0.006, 0.062), (0, 0.062)], BRASS, 16)
                with at(0.36, 0, 0, 8):
                    pic('note0', (0, 0, 0.003), 0.21, face='up')
                with at(0.66, 0.02, 0):
                    lathe([(0, 0), (0.035, 0), (0.035, 0.1), (0.031, 0.1), (0.031, 0.01), (0, 0.01)], DARK, 12)
                    for k in range(4):
                        cyl((0.01 * math.cos(k * 1.7), 0.01 * math.sin(k * 1.7), 0.1), 0.004, 0.14, ('gloss:#2c62b8:1', 'gloss:#c22f28:1', DARK, 'gloss:#e0b526:1')[k], seg=6, rot=(10 * math.cos(k * 2), 10 * math.sin(k * 2), 0))
        with at(-22, y - 0.1, 1.1):
            box((0, 0.02, 0.055), (0.95, 0.03, 0.2), 'smooth:#142342:1', 0.005, rot=(-12, 0, 0))
            with at(m=Matrix.Rotation(math.radians(-12), 4, 'X')):
                pic('s_reception', (0, 0.0045, 0.06), 0.82)
    with into('badge_wall'):
        a, b, y = -25.6, -18.95, -16 - IN
        box(((a + b) / 2, y - 0.012, H / 2), (b - a, 0.024, H), 'smooth:#1c2c42:1', 0)
        n = 58
        for k in range(n):
            u = a + (k + 0.5) * (b - a) / n
            box((u, y - 0.042, H / 2 + 0.03), (0.07, 0.042, H - 0.06), OAK, 0.007)
        with at(-22.3, y - 0.07, 0):
            cyl((0, -0.02, 2.36), 0.60, 0.04, 'smooth:#142342:1', 'y', 40)
            disc('badge', (0, -0.03, 2.36), 0.56, seg=48, thick=0.03)
            letters('PORT MERIDIAN', (0, -0.03, 1.56), 0.30, 0.04, 'glow:#ffeccb')
            letters('POLICE DEPARTMENT', (0, -0.03, 1.32), 0.17, 0.03, 'glow:#d9b36a')
        for x in (-25.0, -23.4, -21.2, -19.5):
            spot(x, -16.55, H, 16)
    with into('reception_things'):
        for x, c in ((-25.95, '#1d2f52'), (-18.62, '#1d6f7a')):
            flag(x, -16.62, c, 0)
        for x in (-27.55, -16.45):                      # seats back to back, a low table at the end
            for k in range(4):
                for s in (-1, 1):
                    thing('waiting-chair-blue', x + s * 0.29, -26.3 + k * 0.56, 0, 90 * s)
            solid((x, -25.46, 0.4), (1.1, 2.3, 0.8))
            box((x, -23.65, 0.4), (0.9, 0.55, 0.035), OAK, 0.008)
            for s in (-1, 1):
                for t in (-1, 1):
                    cyl((x + s * 0.38, -23.65 + t * 0.21, 0.19), 0.016, 0.385, IRON, seg=8)
            for k in range(3):
                with at(x - 0.25 + k * 0.24, -23.65 + 0.03 * k, 0.4185 + 0.001 * k, 20 - 25 * k):
                    pic(('recruit', 'belt', 'rules')[k], (0, 0, 0.002), 0.2, face='up')
            solid((x, -23.65, 0.2), (0.9, 0.55, 0.42))
        for x in (-26.75, -17.25):
            radiator(x, -29.7, '+y', 1.8)
        thing('plant', -29.35, -29.1, 0, 20, 1.35)
        thing('plant', -14.7, -29.05, 0, 160, 1.3)
        thing('plant', -29.35, -16.7, 0, 80, 1.5)
        for x in (-23.8, -20.2):                        # ropes on brass posts lead to the desk
            for y in (-23.3, -22.3, -21.3):
                lathe([(0, 0), (0.15, 0), (0.155, 0.015), (0.03, 0.035), (0.021, 0.06), (0.021, 0.92), (0.034, 0.94), (0.034, 0.97), (0.018, 0.985), (0, 1.0)], BRASS, 16, (x, y, 0))
                solid((x, y, 0.5), (0.1, 0.1, 1.0))
            for y in (-23.3, -22.3):
                tube([(x, y + t, 0.9 - 0.2 * (1 - (2 * t - 1) ** 2)) for t in np.linspace(0, 1, 9)], 0.017, 'cloth:#8e2430', 8)
        # west wall: wanted board, map of town, tickets
        x = -30 + IN
        board(x, -20.0, 1.75, 2.5, 1.35, '+x')
        pinned(['wanted0', 'wanted1', 'wanted2', 'wanted3', 'recruit', 'belt'], x, -20.0, 1.75, 2.35, 1.2, '+x', 0.36, 3)
        with at(x, -21.95, 0, 90):
            box((0, -0.18, 0.62), (0.34, 0.3, 1.24), BLUE, 0.02, col=True)
            box((0, -0.345, 1.02), (0.24, 0.02, 0.14), DARK, 0.004)
            pic('ticket', (0, -0.357, 1.02), 0.19, glow=1)
            box((0, -0.34, 0.8), (0.14, 0.03, 0.02), DARK, 0.002)
            box((0, -0.375, 0.78), (0.08, 0.002, 0.09), 'paper:#ffffff', 0)
        for k in range(4):
            framed(f'officer{k}', x, -25.35 - k * 0.72, 1.78, 0.46, '+x')
        plate('s_offices', x, -23.7, 2.62, 0.92, '+x')
        camera(-29.75, -16.6, 2.9, '+x', -40)
        # east wall
        x = -14 - IN
        framed('map', x, -22.6, 1.8, 1.7, '-x', 'wood:#5d4128', 0.05)
        thing('vending-machine', x - 0.46, -20.2, 0, -90)
        thing('plant', x - 0.6, -24.6, 0, 40, 1.35)
        trophies(x - 0.25, -18.4, -90)
        plate('s_briefing', x, -26.7, 2.62, 0.92, '-x')
        framed('rules', x, -28.6, 1.7, 0.6, '-x')
        thing('wall-clock', -22, -29.68, 2.75, 180, 1.3)
        extinguisher(-24.05, -29.7, 0.5, '+y')
        bin_(-19.6, -29.35)
        switch(-25.95, -16 - IN, '-y')
        for x, n in ((-26.7, 's_cells'), (-17.7, 's_interview')):
            nameplate(n, x, -16 - IN, '-y')


def offices():
    room('offices', -45.7, -29.7, -30 - IN, -16 - IN, H, 'carpet:#74808c', PAINT)
    with into('offices_lights'):
        for x in (-43.4, -40.0, -36.6, -33.0):
            for y in (-28, -25, -22.4):
                panel(x, y, H, 90, power=58)
        for x in (-43.4, -40.0):
            panel(x, -18.6, H, 90, power=58)
        for x in (-35.2, -32.0):
            panel(x, -18.8, H, 0, power=48)
        for n, (x, y) in enumerate(((-41.6, -26), (-34.6, -25.6), (-42, -19), (-33.5, -18.8))):
            lamp(f'offices_{n}', (x, y, H - 0.3), radius=6, strength=0.5, power=0)
    with into('offices_desks'):
        seed = 10
        for x in (-43.0, -39.6):
            for y, t in ((-26.95, 0), (-25.0, 180), (-21.5, 0)):
                workdesk(x, y + (0.1 if t else 0), t, seed, ('records', 'cctv', 'records', 'briefing')[seed % 4], second='records' if seed % 3 == 0 else None)
                seed += 1
        workdesk(-34.6, -26.95, 0, 31, 'cctv', second='records')
        workdesk(-34.6, -24.9, 180, 32, 'records')
        low_screen(-44.1, -25.93, -38.5, -25.93)
        low_screen(-35.7, -25.93, -33.5, -25.93)
    with into('offices_walls'):
        y = -16 - IN
        # the case board: photographs, notes and red string
        board(-42.4, y, 1.75, 2.9, 1.6)
        pic('case', (-42.4, y - 0.0175, 1.75), 2.2, 1.46)
        pinned(['note0', 'officer2', 'note1', 'wanted2', 'note2'], -40.98 - 0.14, y, 1.75, 0.3, 1.5, '-y', 0.2, 5)
        framed('shifts', -30 - IN, -28.0, 1.75, 1.7, '-x', 'steel:#c4cacd:1')
        framed('map', -45.7, -24.0, 1.8, 0.95, '+x')
        framed('cert', -45.7, -20.0, 1.75, 0.6, '+x')
        plate('s_reception', -30 - IN, -23.7, 2.62, 0.92, '-x')
        nameplate('s_cells', -38.3, y, '-y')
        thing('wall-clock', -45.68, -20.0, 2.35, 90, 1.2)
        for k in range(3):
            thing('filing-cabinet', -45.35, -28.95 + k * 0.48, 0, 90)
        for k in range(2):
            thing('filing-cabinet', -45.35, -24.24 + k * 0.48, 0, 90)
        thing('plant', -45.0, -16.9, 0, 10, 1.35)
        thing('plant', -30.6, -29.1, 0, 200, 1.3)
        cooler(-30.35, -22.35, -90)
        for x in (-43.19, -39.56, -35.94, -32.31):
            radiator(x, -29.7, '+y', 1.4)
        # coffee corner by the way to the reception
        with at(-30 - IN, -25.6, 0, -90):
            box((0, -0.3, 0.44), (1.5, 0.58, 0.86), 'smooth:#e6e2d8:1', 0.006, col=True)
            box((0, -0.3, 0.89), (1.54, 0.62, 0.04), OAK, 0.006)
            for k in range(3):
                box((-0.5 + k * 0.5, -0.595, 0.46), (0.47, 0.018, 0.76), 'smooth:#2f4a6b:1', 0.004)
                box((-0.32 + k * 0.5, -0.612, 0.74), (0.02, 0.018, 0.12), STEEL, 0.003)
            with at(-0.42, -0.28, 0.91):                 # coffee machine
                box((0, 0.05, 0.19), (0.26, 0.22, 0.38), DARK, 0.015)
                box((0, -0.09, 0.34), (0.26, 0.14, 0.09), DARK, 0.012)
                box((0, -0.09, 0.015), (0.24, 0.16, 0.03), DARK, 0.006)
                lathe([(0, 0), (0.07, 0), (0.078, 0.06), (0.055, 0.14), (0.05, 0.14), (0.07, 0.06), (0, 0.01)], 'glass:#3a2010:.8', 16, (0, -0.09, 0.03))
                box((0.09, -0.163, 0.35), (0.012, 0.004, 0.012), 'glow:#ff5030', 0)
            for k in range(5):
                mug(0.0 + 0.1 * (k % 3), -0.35 + 0.12 * (k // 3), 0.91, ('#f2efe6', '#2c4766', '#d9b36a', '#8e2f28', '#f2efe6')[k])
            box((0.5, -0.25, 1.05), (0.42, 0.34, 0.27), 'smooth:#d8d8d4:1', 0.012)
            box((0.45, -0.423, 1.05), (0.28, 0.006, 0.2), 'gloss:#0f1418:1', 0)
            box((0.65, -0.425, 1.12), (0.07, 0.004, 0.03), 'glow:#5fe08a', 0)
        # the copier
        with at(-45.25, -19.85, 0, 90):
            box((0, 0, 0.45), (0.62, 0.6, 0.86), 'smooth:#dcdcd6:1', 0.015, col=True)
            for k in range(3):
                box((0, -0.306, 0.2 + k * 0.2), (0.54, 0.016, 0.18), 'smooth:#c8c9c4:1', 0.004)
            box((0, 0.02, 0.96), (0.62, 0.5, 0.12), 'smooth:#9aa0a4:1', 0.02)
            box((0.18, -0.24, 0.96), (0.2, 0.12, 0.02), 'gloss:#0f1418:1', 0.003, rot=(25, 0, 0))
            box((-0.36, 0, 0.7), (0.2, 0.34, 0.015), 'smooth:#9aa0a4:1', 0.003, rot=(0, 15, 0))
            box((-0.36, 0, 0.716), (0.18, 0.28, 0.01), 'paper:#ffffff', 0, rot=(0, 15, 0))
        bin_(-41.3, -23.2)
        bin_(-36.1, -28.9)
        extinguisher(-39.4, y, 0.5, '-y')
    with into('captain'):
        glazed('x', -37, -21.6, -16 - IN, gap=None)
        glazed('y', -21.6, -37, -30 - IN, gap=(-36.6, -35.4))
        nameplate('s_captain', -36.0, -21.66, '-y', 2.72, 0.8)
        # The chief works at the window side, the wall of evidence lockers behind.
        with at(-31.65, -20.2, 0, 90):
            workdesk(0, 0, 0, 44, 'briefing', wide=1.9, top='wood:#7d5a38')
        for s in (-0.45, 0.45):
            thing('waiting-chair-blue', -32.75, -20.2 + s, 0, 270)
        lockers(-33.6, -16.36, 14, 0, 0.42, 1.9, 0.5, '#6f7f8c')
        plate('s_evidence', -33.6, -16 - IN, 2.4, 1.0)
        x = -30 - IN
        framed('cert', x, -19.0, 1.75, 0.5, '-x')
        framed('cert', x, -19.7, 1.75, 0.5, '-x')
        framed('officer1', x, -20.4, 1.75, 0.4, '-x')
        flag(-30.5, -21.1, '#1d2f52', 180, 2.3)


def briefing():
    room('briefing', -14 + IN, -29.7, -2.3, -23 - IN, H, 'carpet:#66727f', PAINT)
    y = -23 - IN
    with into('briefing_things'):
        for x in (-11.6, -8.1, -4.6):
            for yy in (-28.1, -25.6):
                panel(x, yy, H, power=52)
        for n, x in enumerate((-10.6, -5.4)):
            lamp(f'briefing_{n}', (x, -26.4, H - 0.3), radius=6, strength=0.5, power=0)
        # the big screen
        box((-8.1, y - 0.03, 1.9), (3.7, 0.06, 2.1), DARK, 0.015)
        pic('briefing', (-8.1, y - 0.0625, 1.9), 3.55, 1.98, glow=1)
        light((-8.1, y - 0.3, 1.9), 14, (3, 1), '#bcd4ff')
        for s, n in ((-1, 'shifts'), (1, 'map')):
            framed(n, -8.1 + s * 3.4, y, 1.75, 1.5 if s < 0 else 1.25, '-y', 'steel:#c4cacd:1')
        with at(-4.9 - 0.35, -24.0, 0, 0):               # lectern
            box((0, 0, 0.55), (0.55, 0.36, 1.1), OAK, 0.01, col=True)
            box((0, 0.0, 1.13), (0.64, 0.5, 0.04), 'wood:#7d5a38', 0.008, rot=(14, 0, 0))
            disc('badge', (0, -0.18, 0.72), 0.17, seg=32, thick=0.012)
            tube([(0.2, 0.1, 1.15), (0.2, 0.08, 1.38), (0.17, 0.02, 1.45)], 0.007, DARK, 6)
            cyl((0.165, 0.0, 1.46), 0.016, 0.06, DARK, 'y', 8)
        for r in range(4):
            for k in range(8):
                x = -12.0 + k * 0.72 + (1.2 if k > 3 else 0)
                thing('waiting-chair', x, -25.6 - r * 0.95, 0, 180 + (7 if (r * 5 + k) % 6 == 0 else 0))
        for r in range(4):
            for x in (-10.92, -6.84):
                solid((x, -25.6 - r * 0.95, 0.4), (2.6, 0.5, 0.8))
        radiator(-10.5, -29.7, '+y', 1.5)
        radiator(-5.5, -29.7, '+y', 1.5)
        thing('plant', -2.95, -23.75, 0, 0, 1.4)
        for k in range(4):
            framed(('recruit', 'belt', 'rules', 'wanted1')[k], -2.3, -24.0 - (k % 2) * 0.55 if k < 2 else -27.7 - (k % 2) * 0.55, 1.75, 0.42, '-x')
        board(-14 + IN, -24.5, 1.7, 1.9, 1.2, '+x')
        pinned(['note0', 'note1', 'wanted3', 'note2', 'cert'], -14 + IN, -24.5, 1.7, 1.8, 1.1, '+x', 0.26, 7)
        plate('s_reception', -14 + IN, -26.7, 2.62, 0.92, '+x')
        thing('wall-clock', -14 + IN + 0.02, -28.5, 2.3, 90, 1.2)


def interview():
    room('interview', -14 + IN, -23 + IN, -6 - IN, -16 - IN, H, 'terrazzo:#8f979b', [(1.1, 'plaster:#55636c'), (H, 'plaster:#c9cdc9')], rail='steel:#59626b:1', skirting='smooth:#3b4349:1')
    room('watch', -6 + IN, -23 + IN, -2.3, -16 - IN, H, 'carpet:#4c5660', [(H, 'plaster:#6b7985')], rail=None, skirting='smooth:#20262c:1')
    with into('interview_things'):
        panel(-9.8, -19.6, H, power=95)
        lamp('interview', (-9.8, -19.6, H - 0.4), radius=6, strength=0.6, power=0)
        panel(-12.6, -17.4, H, power=26)
        for z in (0.95, 2.35):                          # the frame round the one-way glass
            box((-6, -19.6, z), (0.2, 3.3, 0.06), IRON, 0.006)
        for y in (-21.2, -19.6, -18):
            box((-6, y, 1.65), (0.2, 0.06, 1.4), IRON, 0.006)
        box((-6.02, -19.6, 1.65), (0.012, 3.2, 1.4), 'glass:#20343c:.55', 0)
        solid((-6, -19.6, 1.65), (0.12, 3.2, 1.4))
        with at(-9.8, -19.6):                           # steel table, bolted down, with a ring for cuffs
            box((0, 0, 0.755), (1.7, 0.85, 0.03), STEEL, 0.006, col=False)
            box((0, 0, 0.71), (1.56, 0.7, 0.06), IRON, 0.004)
            for s in (-1, 1):
                box((s * 0.6, 0, 0.35), (0.07, 0.4, 0.68), IRON, 0.006)
                box((s * 0.6, 0, 0.01), (0.2, 0.6, 0.02), IRON, 0.004)
            tube([(0.0 + 0.05 * math.cos(t), 0.22, 0.77 + 0.05 * math.sin(t)) for t in np.linspace(0, math.pi, 9)], 0.008, STEEL, 6)
            solid((0, 0, 0.38), (1.7, 0.85, 0.77))
            folders(-0.35, -0.2, 0.7705, 3, 12, 9)
            with at(0.05, -0.2, 0.7715, -8):
                pic('case', (0, 0, 0.002), 0.4, face='up')
            box((0.5, -0.02, 0.8), (0.22, 0.15, 0.06), DARK, 0.008)
            box((0.45, -0.097, 0.805), (0.012, 0.004, 0.012), 'glow:#ff4030', 0)
            mug(0.68, 0.25, 0.7705)
            lathe([(0, 0), (0.03, 0), (0.036, 0.09), (0.033, 0.09), (0.027, 0.01), (0, 0.01)], 'paper:#f4f1e8', 12, (-0.55, 0.25, 0.7705))
        thing('waiting-chair', -9.75, -18.75, 0, 4)
        thing('waiting-chair', -10.3, -20.5, 0, 186)
        thing('waiting-chair', -9.35, -20.52, 0, 174)
        for k in range(5):                              # sound panels
            for j in range(2):
                box((-14 + IN + 0.03, -21.9 + k * 1.02, 1.55 + j * 0.78), (0.06, 0.96, 0.72), ('cloth:#46545f', 'cloth:#5d6c77')[(k + j) % 2], 0.02)
        camera(-13.6, -22.6, 2.95, '+x', 45)
        pic('s_rec', (-8.4, -16 - IN - 0.045, 2.62), 0.46, glow=1)
        box((-8.4, -16 - IN - 0.022, 2.62), (0.52, 0.044, 0.23), DARK, 0.006)
        with at(-13.4, -17.2, 0, 90):                    # fingerprints
            box((0, 0, 0.5), (0.6, 0.5, 1.0), BLUE, 0.012, col=True)
            box((0, -0.02, 1.04), (0.64, 0.54, 0.06), DARK, 0.01, rot=(10, 0, 0))
            box((-0.12, -0.12, 1.072), (0.2, 0.16, 0.012), 'glow:#4fc3a8', 0.002, rot=(10, 0, 0))
            with at(0.02, 0.2, 1.06):
                screen('records', 0, 0, 0, 0.5, stand=0.2, tilt=-6)
        framed('rules', -12.4, -16 - IN, 1.7, 0.5, '-y')
        thing('wall-clock', -11.4, -16 - IN - 0.02, 2.4, 0, 1.1)
        bin_(-13.6, -22.5)
    with into('watch_things'):
        for y in (-21.2, -17.6):
            panel(-3.6, y, H, power=11)
        lamp('watch', (-4.1, -19.5, H - 0.5), '#a9c8ff', 4.5, 0.3, 0)
        box((-5.3, -19.6, 0.76), (0.7, 3.4, 0.04), 'smooth:#2b3138:1', 0.008)
        box((-5.7 + 0.08, -19.6, 0.38), (0.04, 3.3, 0.74), 'smooth:#2b3138:1', 0.004)
        for y in (-21.2, -18.0):
            box((-5.3, y, 0.38), (0.66, 0.05, 0.74), 'smooth:#2b3138:1', 0.004)
        solid((-5.35, -19.6, 0.4), (0.8, 3.4, 0.8))
        for y, n in ((-20.8, 'cctv'), (-20.05, 'records'), (-18.4, 'cctv')):
            with at(-5.4, y, 0.78, 90):
                screen(n, 0, 0, 0, 0.62, stand=0.1)
        thing('keyboard', -5.1, -20.4, 0.78, 90)
        box((-5.15, -19.2, 0.81), (0.34, 0.5, 0.06), DARK, 0.01)
        for k in range(12):
            cyl((-5.24 + 0.06 * (k % 3), -19.36 + 0.09 * (k // 3), 0.848), 0.012, 0.02, ('gloss:#c22f28:1', STEEL, 'glow:#5fe08a')[k % 3], seg=8)
        light((-5.1, -19.6, 1.1), 10, (0.4, 3), '#a9c8ff')
        thing('office-chair', -4.4, -20.4, 0, -80)
        thing('office-chair', -4.35, -18.5, 0, -110)
        thing('shelves', -4.2, -22.68, 0, 180)
        mug(-5.05, -18.0 - 0.3, 0.78, '#2c4766')


def corridor():
    y0, y1 = -16 + IN, -13.4 - IN
    room('corridor', -45.7, y0, -2.3, y1, H, 'terrazzo:#cfc8b8', PAINT, sides='swe')
    with into('corridor_shell'):
        bands('y', y1, -45.7, -36, -1, PAINT)
        bands('y', y1, -23.4, -2.3, -1, PAINT)
        slab(-45.7, -2.3, y1, -13.4 + IN, 0, 'terrazzo:#cfc8b8', step=0.6)
        slab(-45.7, -2.3, y1 + 0.001, -13.4 + IN, H, 'ceiling:#f4f2ea', -1, step=0.6, col=False)
        for a, b in ((-45.1, -2.9),):
            slab(a, b, y0 + 0.24, y0 + 0.34, 0.004, 'terrazzo:#2f4a6b', step=0.6, col=False)
            slab(a, b, y1 - 0.34, y1 - 0.24, 0.004, 'terrazzo:#2f4a6b', step=0.6, col=False)
    with into('corridor_things'):
        for k in range(11):
            x = -43.7 + k * 3.9
            panel(x, -14.7, H, power=44)
        for n, x in enumerate((-42, -34, -26, -18, -10)):
            lamp(f'corridor_{n}', (x, -14.7, H - 0.3), radius=5, strength=0.42, power=0)
        for name, x, face in (('s_reception', -26.7, '+y'), ('s_reception', -17.7, '+y'), ('s_offices', -38.3, '+y'), ('s_interview', -9.7, '+y'), ('s_watch', -4.2, '+y'),
                              ('s_armoury', -40.7, '-y'), ('s_booking', -20.7, '-y'), ('s_garage', -11.4, '-y')):
            nameplate(name, x, y0 if face == '+y' else y1, face)
        for x in (-32.6, -22.2, -13.6):
            bench(x, y0 + 0.3, 180, 1.8)
        for k, n in enumerate(('officer0', 'officer1', 'officer2', 'officer3', 'cert', 'cert')):
            framed(n, -34.2 + k * 0.62, y0, 1.72, 0.42 if k < 4 else 0.52, '+y')
        framed('map', -22.2, y0, 1.8, 1.2, '+y')
        framed('recruit', -13.9, y0, 1.75, 0.5, '+y')
        framed('belt', -13.2, y0, 1.75, 0.5, '+y')
        extinguisher(-24.6, y0, 0.5, '+y')
        extinguisher(-12.6, y1, 0.5, '-y')
        extinguisher(-42.3, y1, 0.5, '-y')
        thing('plant', -45.15, -15.4, 0, 30, 1.3)
        thing('plant', -2.85, -14.0, 0, 70, 1.3)
        board(-16.2, y1, 1.7, 2.6, 1.2, '-y')
        pinned(['note1', 'wanted0', 'note0', 'recruit', 'note2', 'wanted3', 'rules'], -16.2, y1, 1.7, 2.45, 1.1, '-y', 0.26, 11)
        thing('wall-clock', -7.5, y1 - 0.02, 2.4, 0, 1.2)
        cooler(-8.6, y1 - 0.2)
        lockers(-6.0, y1 - 0.22, 9, 0, 0.36, 1.85, 0.42, '#5d7890')
        camera(-45.55, -14.0 - 1.6, 2.95, '+x', 0)
        camera(-2.45, -15.5, 2.95, '-x', 0)


def cells():
    x0, y0, y1 = -36, -13.4, -6.3
    look = [(1.3, 'block:#7c96a3'), (H, 'block:#dcdfd8')]
    bar = 'steel:#59626b:1'
    for n in range(3):
        a, b = x0 + n * 4.2 + IN, x0 + (n + 1) * 4.2 - IN
        room(f'cell{n}', a, y0 + IN, b, y1, H, 'concrete:#a3a6a4', look, ceiling='plaster:#d3d5d0', rail=None, skirting=None, sides='nwe')
        with into(f'cell{n}_things'):
            c = (a + b) / 2
            g0, g1 = c - 0.55, c + 0.55
            for p, q in ((a, g0), (g1, b)):              # the bars, and the gate between them
                k = round((q - p) / 0.11)
                for i in range(k):
                    cyl((p + (i + 0.5) * (q - p) / k, y0, H / 2), 0.012, H, bar, seg=8, bevel=0)
                for z in (0.05, 1.05, 2.36, H - 0.03):
                    box(((p + q) / 2, y0, z), (q - p, 0.045, 0.06), bar, 0.005)
                solid(((p + q) / 2, y0, H / 2), (q - p, 0.1, H))
            for u in (g0 - 0.03, g1 + 0.03):
                box((u, y0, H / 2), (0.06, 0.07, H), bar, 0.006)
            box((c, y0, 2.36), (1.16, 0.07, 0.06), bar, 0.006)
            for i in range(9):
                cyl((g0 + 0.06 + i * 0.122, y0, 2.82), 0.012, 0.9, bar, seg=8, bevel=0)
            solid((c, y0, 2.85), (1.1, 0.1, 0.85))
            door(f'cell_{n}', 'wing_bars', (g0, y0, 0), 0, 95, prompt='Open / close the cell')
            with at(c, y0 - 0.045, 2.62):
                box((0, 0, 0), (0.42, 0.02, 0.21), 'smooth:#142342:1', 0.004)
                pic(f's_c{n + 1}', (0, -0.0115, 0), 0.38)
            # concrete bunk with a mattress along one wall
            s = -1 if n != 1 else 1
            w = a if s < 0 else b
            with at(w - s * 0.45, -7.45, 0, 0):
                box((0, 0, 0.2), (0.9, 2.2, 0.4), 'concrete:#b9bab4', 0.02, col=True)
                box((0, 0, 0.47), (0.82, 2.1, 0.13), 'cloth:#46617c', 0.04)
                box((0, 0.82, 0.57), (0.6, 0.38, 0.11), 'cloth:#d9d7cc', 0.04)
                box((s * 0.0, -0.45, 0.545), (0.86, 1.1, 0.03), 'cloth:#8d8f86', 0.012)
                box((0, 0.12, 0.555), (0.86, 0.14, 0.035), 'cloth:#c9c7ba', 0.012)
            # toilet behind a low wall, basin and a steel mirror
            u = b if s < 0 else a
            thing('toilet', u + s * 0.75, -6.68, 0, 0)
            box((u + s * 0.65, -7.7, 0.55), (1.3, 0.1, 1.1), 'block:#dcdfd8', 0.012, col=True)
            box((u + s * 0.65, -7.7, 1.115), (1.34, 0.14, 0.04), 'concrete:#b9bab4', 0.008)
            with at(u, -8.4, 0, 90 * (1 if s > 0 else -1)):
                box((0, -0.19, 0.78), (0.46, 0.38, 0.05), STEEL, 0.008)
                box((0, -0.19, 0.66), (0.34, 0.28, 0.2), STEEL, 0.03)
                lathe([(0, 0.0), (0.14, 0.0), (0.15, 0.004)], DARK, 18, (0, -0.2, 0.806))
                tube([(0, -0.03, 0.8), (0, -0.03, 0.95), (0, -0.12, 0.97), (0, -0.15, 0.92)], 0.011, STEEL, 8)
                box((0, -0.008, 1.5), (0.4, 0.016, 0.55), 'metal:#dfe4e6:1', 0.004)
                solid((0, -0.19, 0.68), (0.46, 0.38, 0.28))
            lathe([(0, 0.0), (0.09, 0.0), (0.095, 0.006), (0.07, 0.008), (0, 0.004)], DARK, 18, (c, -9.2, 0.001))
            cyl((c, -8.4, H - 0.05), 0.17, 0.1, IRON, seg=18)
            cyl((c, -8.4, H - 0.105), 0.14, 0.02, GLOW, seg=18, bevel=0)
            cyl((c, -11.6, H - 0.05), 0.17, 0.1, IRON, seg=18)
            cyl((c, -11.6, H - 0.105), 0.14, 0.02, GLOW, seg=18, bevel=0)
            for y in (-8.4, -11.6):
                light((c, y, H - 0.13), 62, (0.3, 0.3), '#f3f4ea')
            for k, (z, h) in enumerate(((1.62, 0.12), (1.5, 0.1), (1.62, 0.14))):   # days scratched in the wall
                for i in range(5):
                    box((w - s * 0.002, -9.3 - k * 0.32 - i * 0.045, z), (0.003, 0.006, h), 'smooth:#8d948f:1', 0, rot=((60 if i == 4 else 4 * (i % 3) - 4), 0, 0))
    with into('cell1_things'):
        for n, x in enumerate((-33.9, -29.7, -25.5)):
            lamp(f'cells_{n}', (x, -10, H - 0.35), '#f3f4ea', 5.5, 0.45, 0)


def back_hall():
    x0, x1, y0, y1 = -23.4 + IN, -18 - IN, -13.4 + IN, -6.3
    room('booking', x0, y0, x1, y1, H, 'terrazzo:#b4b8b4', [(1.1, SKY), (H, 'plaster:#e2e0d6')])
    with into('booking_things'):
        for y in (-11.6, -8.2):
            panel(-20.7, y, H, power=62)
        lamp('booking', (-20.7, -9.8, H - 0.3), radius=6, strength=0.52, power=0)
        x = x0                                          # where the photographs are taken
        box((x + 0.025, -8.0, 1.35), (0.05, 1.5, 2.2), 'smooth:#dfe2e0:1', 0.004)
        for u in (-0.42, 0.42):
            with at(x + 0.052, -8.0 + u, 1.3, 90):
                pic('height', (0, -0.001, 0), 0.62, 2.02)
        slab(x0 + 0.05, x0 + 0.75, -8.4, -7.6, 0.006, 'terrazzo:#c99a52', step=0, col=False)
        with at(-21.4, -8.0, 0, 90):                    # camera on three legs
            for k in range(3):
                t = math.radians(90 + 120 * k)
                tube([(0, 0, 1.2), (0.38 * math.cos(t), 0.38 * math.sin(t), 0)], 0.013, DARK, 6)
            cyl((0, 0, 1.28), 0.018, 0.2, DARK, seg=8)
        with at(-21.4, -8.0, 1.44, -90):
            box((0, 0, 0), (0.15, 0.08, 0.11), DARK, 0.012)
            cyl((0, -0.075, -0.005), 0.037, 0.08, DARK, 'y', 16)
            cyl((0, -0.118, -0.005), 0.03, 0.006, 'gloss:#16202c:1', 'y', 16)
            box((0, 0, 0.075), (0.07, 0.05, 0.04), DARK, 0.008)
            solid((0, 0, -0.7), (0.4, 0.4, 1.4))
        with at(-18.6, -11.2, 0, 90):                   # desk for belongings
            workdesk(0, -0.0, 180, 61, 'records', wide=1.8, chair=False)
        for k in range(4):                              # trays
            box((-18.45, -12.0 + 0.02 * k, 0.79 + k * 0.05), (0.3, 0.42, 0.045), 'smooth:#5d6b78:1', 0.012) if k < 3 else None
        nx = x1
        for r in range(4):                              # small lockers for what prisoners carry
            for k in range(6):
                box((nx - 0.17, -9.6 + k * 0.36, 0.72 + r * 0.36), (0.34, 0.35, 0.35), 'steel:#8b98a2:1', 0.008)
                box((nx - 0.345, -9.6 + k * 0.36 + 0.1, 0.72 + r * 0.36), (0.02, 0.05, 0.05), STEEL, 0.004)
                box((nx - 0.342, -9.6 + k * 0.36 - 0.06, 0.8 + r * 0.36), (0.004, 0.09, 0.04), 'smooth:#f3efe2:1', 0)
        box((nx - 0.17, -8.7, 0.27), (0.34, 2.16, 0.53), 'steel:#6d7a85:1', 0.008)
        solid((nx - 0.17, -8.7, 1.0), (0.36, 2.2, 2.0))
        with at(x0 + 0.27, -11.4, 0, 90):               # steel bench with a rail for cuffs
            box((0, 0, 0.45), (2.4, 0.44, 0.04), STEEL, 0.01)
            for s in (-0.95, 0, 0.95):
                box((s, 0, 0.22), (0.06, 0.36, 0.43), IRON, 0.005)
            tube([(-1.15, 0.24, 0.95), (-1.15, 0.17, 0.95), (1.15, 0.17, 0.95), (1.15, 0.24, 0.95)], 0.018, STEEL, 8)
            solid((0, 0, 0.23), (2.4, 0.46, 0.47))
        plate('s_booking', x0, -11.4, 2.3, 0.9, '+x')
        with at(-20.7, y1, 2.62, 0):                    # the way out
            box((0, -0.03, 0), (0.5, 0.06, 0.24), 'smooth:#0f5a36:1', 0.008)
            pic('s_exit', (0, -0.062, 0), 0.46, glow=1)
        camera(-18.25, -6.45, 2.95, '-y', -45)
        extinguisher(-19.3, y1, 0.5, '-y')


def rifle(x, y, z, turn, seed=0):
    """A police carbine, standing on its butt in a rack."""
    m = 'smooth:#1b1d20:1'
    with at(x, y, z, turn):
        box((0, 0, 0.14), (0.035, 0.12, 0.28), m, 0.01)                 # stock
        box((0, 0.0, 0.40), (0.04, 0.075, 0.28), m, 0.006)             # receiver
        box((0, 0.0, 0.64), (0.046, 0.055, 0.24), 'steel:#33373c:1', 0.01)  # fore-end
        cyl((0, 0.005, 0.84), 0.0095, 0.22, 'steel:#33373c:1', seg=8)
        cyl((0, 0.005, 0.95), 0.013, 0.05, m, seg=8)
        box((0, -0.10, 0.43), (0.026, 0.13, 0.055), m, 0.006, rot=(12, 0, 0))   # magazine
        box((0, -0.075, 0.29), (0.03, 0.09, 0.04), m, 0.008, rot=(-22, 0, 0))    # grip
        cyl((0, 0.062, 0.42), 0.018, 0.11, m, seg=10)                  # sight
        box((0, 0.04, 0.74), (0.012, 0.03, 0.02), m, 0.003)


def armoury():
    x0, x1, y0, y1 = -45.7, -36 - IN, -13.4 + IN, -6.3
    grey = [(H, 'block:#c3c8c8')]
    room('armoury', x0, y0, x1, y1, H, 'concrete:#8d9294', grey, ceiling='plaster:#cfd2ce', rail=None, skirting=None)
    with into('armoury_things'):
        for x in (-43.6, -39.6):
            for y in (-11.6, -8.6):
                tube_lamp(x, y, H - 0.35, H, 0, 1.5, 58)
        for n, x in enumerate((-43, -38.6)):
            lamp(f'armoury_{n}', (x, -10, H - 0.5), '#eef3ff', 6, 0.5, 0)
        lockers(-40.9, y1 - 0.26, 18, 0, 0.5, 1.75, 0.5, '#42566b')
        # rack of carbines along the east wall, behind bars
        x = x1
        box((x - 0.02, -9.9, 1.25), (0.04, 4.4, 2.1), 'steel:#aeb6bc:1', 0.004)
        for row_ in (0, 1):
            z = 0.32 + row_ * 1.08
            box((x - 0.16, -9.9, z - 0.03), (0.3, 4.4, 0.05), 'steel:#4a525a:1', 0.006)
            box((x - 0.09, -9.9, z + 0.62), (0.12, 4.4, 0.04), 'steel:#4a525a:1', 0.006)
            for k in range(14):
                if (k * 7 + row_ * 3) % 11 == 4:
                    continue
                rifle(x - 0.15, -11.85 + k * 0.3, z, 90)
        for y in (-12.1, -9.9, -7.7):
            box((x - 0.17, y, 1.25), (0.34, 0.05, 2.14), 'steel:#4a525a:1', 0.006)
        box((x - 0.17, -9.9, 2.33), (0.34, 4.45, 0.05), 'steel:#4a525a:1', 0.006)
        box((x - 0.3, -9.9, 2.24), (0.03, 4.2, 0.02), 'glow:#dfeaff', 0)
        light((x - 0.45, -9.9, 2.2), 16, (0.05, 4), '#dfeaff')
        solid((x - 0.18, -9.9, 1.2), (0.36, 4.5, 2.4))
        with at(-39.0, -10.0, 0, 90):                   # table to clean and hand out on
            box((0, 0, 0.9), (2.4, 0.9, 0.05), 'wood:#a77b4c', 0.008)
            box((0, 0, 0.932), (2.2, 0.72, 0.014), 'cloth:#2e4a3a', 0.004)
            for s in (-1, 1):
                for t in (-1, 1):
                    box((s * 1.1, t * 0.36, 0.44), (0.06, 0.06, 0.88), IRON, 0.006)
            box((0, 0, 0.25), (2.2, 0.72, 0.03), 'steel:#6d7780:1', 0.004)
            solid((0, 0, 0.46), (2.4, 0.9, 0.93))
            for k in range(4):                          # cases under it, ammunition and a pistol case on it
                box((-0.8 + k * 0.52, 0, 0.36), (0.42, 0.5, 0.2), ('steel:#4d5a3a:1', 'steel:#3b4046:1')[k % 2], 0.012)
            for k in range(6):
                box((-0.9 + 0.13 * (k % 3), 0.18, 0.965 + 0.05 * (k // 3)), (0.12, 0.07, 0.05), ('card:#b33f34', 'card:#c9a24a')[k % 2], 0.002)
            with at(0.35, 0.0, 0.94, 8):
                box((0, 0, 0.03), (0.42, 0.3, 0.06), DARK, 0.012)
                box((0, 0.155, 0.17), (0.42, 0.05, 0.28), DARK, 0.012, rot=(-12, 0, 0))
                box((0, 0, 0.062), (0.37, 0.25, 0.006), 'cloth:#4a4f55', 0)
                box((0.0, 0.04, 0.078), (0.19, 0.03, 0.026), 'steel:#33373c:1', 0.004)
                box((0.06, -0.012, 0.078), (0.035, 0.1, 0.026), DARK, 0.006, rot=(0, 0, 14))
            with at(-0.3, -0.15, 0.94, -20):
                for k in range(2):
                    tube([(0.045 * math.cos(t) + k * 0.12, 0.045 * math.sin(t), 0.008) for t in np.linspace(0, 2 * math.pi, 15)], 0.005, STEEL, 6)
                tube([(0.045, 0, 0.008), (0.075, 0, 0.008)], 0.005, STEEL, 6)
        # west wall: shelves with cases and helmets
        for y, n in ((-12.3, 0), (-8.2, 1)):
            zs = shelf(x0 + 0.25, y, 90, 1.7, 0.45, 2.1, 5)
            with at(x0 + 0.25, y, 0, 90):
                for j, z in enumerate(zs[:-1]):
                    for k in range(4):
                        u = -0.62 + k * 0.41
                        if (j + n) % 3 == 0:            # helmets
                            lathe([(0.125, 0), (0.135, 0.02), (0.13, 0.09), (0.1, 0.16), (0.05, 0.195), (0, 0.205)], 'smooth:#22344c:1', 16, (u, 0, z))
                            box((u, -0.12, z + 0.06), (0.2, 0.012, 0.1), 'glass:#b8cdd2:.35', 0.003, rot=(-10, 0, 0))
                        elif (j + n) % 3 == 1:
                            box((u, 0, z + 0.11), (0.35, 0.36, 0.22), ('steel:#4d5a3a:1', 'smooth:#2b3138:1')[k % 2], 0.014)
                            box((u, -0.186, z + 0.15), (0.12, 0.014, 0.025), STEEL, 0.003)
                        else:
                            thing('cardboard-box', u, 0, z, 0, 0.78)
        # vests on a rail, shields and batons by the door
        with at(-43.2, y0, 0, 180):
            tube([(-1.0, -0.02, 1.75), (-1.0, -0.28, 1.75), (1.0, -0.28, 1.75), (1.0, -0.02, 1.75)], 0.016, STEEL, 8)
            for k in range(6):
                u = -0.8 + k * 0.32
                with at(u, -0.28, 1.7, 78 + 5 * (k % 3)):
                    tube([(0, 0, 0.075), (0, 0, 0.02), (-0.18, 0, -0.03), (0.18, 0, -0.03), (0, 0, 0.02)], 0.005, STEEL, 5)
                    for s in (-1, 1):
                        box((s * 0.12, 0, -0.1), (0.09, 0.09, 0.16), 'cloth:#1c2634', 0.02)
                        box((0, s * 0.05, -0.38), (0.44, 0.05, 0.46), 'cloth:#1c2634', 0.022)
                        for j in range(3):
                            box((-0.13 + j * 0.13, s * 0.088, -0.48), (0.11, 0.035, 0.15), 'cloth:#26344a', 0.012)
                        box((0, s * 0.077, -0.25), (0.3, 0.006, 0.08), 'smooth:#e8e6da:1', 0)
            solid((0, -0.2, 1.3), (2.0, 0.4, 1.0))
        plate('s_armoury', -43.2, y0, 2.3, 0.9, '+y')
        for k in range(3):
            with at(-37.6 + k * 0.1 - 0.4 * k, y0 + 0.16 + 0.03 * k, 0, 0):
                box((0, 0, 0.6), (0.56, 0.012, 1.1), 'glass:#9fb8c0:.35', 0.003, rot=(8, 0, 0))
                box((0, 0.04, 0.85), (0.5, 0.01, 0.13), 'smooth:#142342:1', 0.002, rot=(8, 0, 0))


def garage():
    x0, x1, y0, y1 = -18 + IN, -2.3, -13.4 + IN, -6.3
    room('garage', x0, y0, x1, y1, H, 'concrete:#8f9294', [(1.1, 'block:#4d6780'), (H, 'block:#d9dbd5')], ceiling='plaster:#c9ccc8', rail=None, skirting=None)
    with into('garage_things'):
        for x in (-15.2, -10.4, -5.4):
            for y in (-11.4, -8.4):
                tube_lamp(x, y, H - 0.3, H, 90, 1.5, 62)
        for n, x in enumerate((-14.2, -6)):
            lamp(f'garage_{n}', (x, -9.9, H - 0.5), '#f1f5ff', 7, 0.55, 0)
        for x in (-16.5, -11.5, -9.5, -4.5):            # yellow lines
            slab(x - 0.05, x + 0.05, -12.0, -6.3, 0.004, 'concrete:#e0a92a', step=0.8, col=False)
        slab(-16.55, -4.45, -12.1, -12.0, 0.004, 'concrete:#e0a92a', step=0.8, col=False)
        for c in (-7, -14):                             # posts by the gates
            for s in (-2.55, 2.55):
                cyl((c + s, y1 - 0.12, 0.5), 0.06, 1.0, 'gloss:#e0a92a:1', seg=14, col=True)
                for z in (0.35, 0.7):
                    cyl((c + s, y1 - 0.12, z), 0.062, 0.12, DARK, seg=14, bevel=0)
        # workbench with tools on a board
        with at(x1 - 0.4, -10.4, 0, -90):
            box((0, 0, 0.9), (3.0, 0.72, 0.06), 'wood:#a77b4c', 0.01)
            for s in (-1.4, -0.4, 0.6, 1.4):
                box((s, 0, 0.44), (0.07, 0.62, 0.88), 'steel:#2c4766:1', 0.006)
            box((0.1, 0, 0.2), (2.9, 0.6, 0.03), 'steel:#6d7780:1', 0.004)
            box((-0.9, 0, 0.66), (0.9, 0.62, 0.4), 'steel:#b3362c:1', 0.008)
            for k in range(3):
                box((-0.9, -0.318, 0.54 + k * 0.125), (0.84, 0.014, 0.115), 'steel:#b3362c:1', 0.004)
                box((-0.9, -0.332, 0.57 + k * 0.125), (0.5, 0.018, 0.014), STEEL, 0.003)
            solid((0, 0, 0.47), (3.0, 0.72, 0.94))
            box((0, 0.375, 1.65), (3.0, 0.02, 1.1), 'steel:#8b98a2:1', 0.004)
            r = random.Random(6)
            for k in range(11):                         # spanners by size, then hammers and saws
                u, L = -1.35 + k * 0.13, 0.34 - k * 0.018
                box((u, 0.355, 1.86), (0.018, 0.008, L), STEEL, 0.002)
                for s in (-1, 1):
                    cyl((u, 0.355, 1.86 + s * L / 2), 0.02, 0.01, STEEL, 'y', 10)
            for k in range(4):
                u = 0.2 + k * 0.2
                box((u, 0.35, 1.8), (0.026, 0.022, 0.32), ('wood:#c9955c', 'gloss:#c22f28:1')[k % 2], 0.006)
                box((u, 0.345, 1.98), (0.12, 0.034, 0.04), 'steel:#3b4046:1', 0.006)
            for k in range(8):
                u = -1.3 + k * 0.1
                cyl((u, 0.345, 1.42), 0.013, 0.1, ('gloss:#c22f28:1', 'gloss:#e0b526:1', 'gloss:#2c62b8:1')[k % 3], seg=8)
                cyl((u, 0.345, 1.31), 0.004, 0.13, STEEL, seg=6)
            for k in range(3):
                lathe([(0.1, -0.02), (0.13, -0.02), (0.13, 0.02), (0.1, 0.02), (0.1, -0.02)], ('smooth:#e0862a:1', DARK, 'smooth:#2c62b8:1')[k], 20, (1.05 + 0.14 * k - 0.1, 0.33, 1.95 - 0.33 * (k % 2)), 'y')
            with at(0.9, -0.2, 0.93):                   # vice
                box((0, 0, 0.06), (0.14, 0.2, 0.12), 'steel:#2f6b8a:1', 0.012)
                box((0, -0.14, 0.1), (0.15, 0.05, 0.09), 'steel:#2f6b8a:1', 0.008)
                cyl((0, -0.22, 0.07), 0.011, 0.14, STEEL, 'y', 8)
                cyl((0, -0.28, 0.07), 0.007, 0.2, STEEL, 'x', 8)
            thing('cardboard-box', 0.2, 0.05, 0.93, 12, 0.7)
            for k in range(5):
                lathe([(0, 0), (0.035, 0), (0.035, 0.14), (0.012, 0.17), (0.012, 0.19), (0, 0.19)], ('gloss:#c22f28:1', 'gloss:#e0b526:1', 'smooth:#22344c:1')[k % 3], 12, (-0.25 + k * 0.08, 0.22, 0.93))
            box((0.0, 0.3, 2.42), (2.6, 0.1, 0.05), WHITE_, 0.008)
            box((0.0, 0.3, 2.392), (2.5, 0.05, 0.008), GLOW, 0)
            light((0, 0.2, 2.35), 24, (2.5, 0.08))
        # tyres
        def tyre(x, y, z, r=0.33, lie=True, turn=0):
            lathe([(r * 0.62, -0.09), (r * 0.9, -0.105), (r, -0.075), (r, 0.075), (r * 0.9, 0.105), (r * 0.62, 0.09), (r * 0.62, -0.09)], 'smooth:#1d1e20:1', 26, (x, y, z), 'z' if lie else 'y', (0, 0, turn))
            lathe([(0.0, 0.03), (0.06, 0.05), (0.08, 0.02), (r * 0.5, 0.0), (r * 0.6, 0.075), (r * 0.63, 0.085)][::-1], STEEL, 22, (x, y, z), 'z' if lie else 'y', (0, 0, turn))
        for k in range(4):
            tyre(-17.4 + 0.02 * (k % 2), -12.8, 0.11 + k * 0.215)
        solid((-17.4, -12.8, 0.45), (0.7, 0.7, 0.9))
        for k in range(3):
            tyre(-16.4, -12.85, 0.11 + k * 0.215, 0.31)
        solid((-16.4, -12.85, 0.35), (0.65, 0.65, 0.7))
        zs = shelf(-14.4, y0 + 0.28, 180, 2.2, 0.5, 2.2, 5, 'steel:#c46a26:1')
        for j, z in enumerate(zs[:-1]):
            for k in range(4):
                u = -15.2 + k * 0.53
                if (j + k) % 3 == 0:
                    thing('cardboard-box', u, y0 + 0.28, z, 4 * k, 0.95)
                elif (j + k) % 3 == 1:
                    for i in range(3):
                        lathe([(0, 0), (0.06, 0), (0.06, 0.2), (0.025, 0.25), (0.025, 0.28), (0, 0.28)], ('gloss:#2c62b8:1', 'smooth:#22344c:1', 'gloss:#e0b526:1')[(i + j) % 3], 12, (u - 0.14 + i * 0.14, y0 + 0.3, z))
                else:
                    box((u, y0 + 0.28, z + 0.12), (0.42, 0.36, 0.24), ('steel:#b3362c:1', 'smooth:#2b3138:1')[j % 2], 0.014)
        for k in range(2):                              # drums
            x = -8.9 + k * 0.68
            lathe([(0, 0), (0.29, 0), (0.3, 0.01), (0.29, 0.02), (0.285, 0.29), (0.3, 0.3), (0.285, 0.31), (0.285, 0.58), (0.3, 0.59), (0.285, 0.6), (0.285, 0.86), (0.3, 0.88), (0.29, 0.885), (0.28, 0.87), (0, 0.87)], ('steel:#2c62a8:1', 'steel:#3d4a3a:1')[k], 26, (x, y0 + 0.36, 0))
            cyl((x + 0.15, y0 + 0.36, 0.88), 0.03, 0.02, STEEL, seg=10)
            solid((x, y0 + 0.36, 0.44), (0.6, 0.6, 0.9))
        for k in range(4):                              # cones
            x, y = (-3.0, -7.0 - 0.0) if k < 3 else (-3.6, -7.1)
            z = 0.09 * (k if k < 3 else 0)
            box((x, y, z + 0.015), (0.32, 0.32, 0.03), DARK, 0.008)
            lathe([(0.12, 0.03), (0.075, 0.24)], 'smooth:#e2621b:1', 18, (x, y, z))
            lathe([(0.075, 0.24), (0.052, 0.35)], 'smooth:#f3f0e6:1', 18, (x, y, z))
            lathe([(0.052, 0.35), (0.028, 0.47), (0.0, 0.47)], 'smooth:#e2621b:1', 18, (x, y, z))
        with at(-10.4 - 0.1, -10.9, 0, 15):              # trolley jack
            box((0, 0, 0.09), (0.24, 0.6, 0.08), 'gloss:#c22f28:1', 0.012)
            for s in (-1, 1):
                for t in (-1, 1):
                    cyl((s * 0.14, t * 0.24, 0.05), 0.05, 0.05, DARK, 'x', 12)
            cyl((0, 0.18, 0.16), 0.05, 0.05, DARK, seg=12)
            tube([(0, -0.28, 0.1), (0, -0.75, 0.62)], 0.014, STEEL, 8)
        extinguisher(-10.4, y0, 0.5, '+y')
        camera(-17.7, -6.5, 2.9, '+x', -35)


def everything():
    sheet('police_signs')
    windows()
    doorways()
    for part in (reception, offices, briefing, interview, corridor, cells, back_hall, armoury, garage):
        part()
