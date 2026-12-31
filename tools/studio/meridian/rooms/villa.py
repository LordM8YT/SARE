"""The home of somebody with money, up on The Crest: a big room round a fire, a kitchen with an island, a study with a
safe, a bedroom with its own bath and a dressing room. It has no outside, see ../inside.py. The floor is at z = 0."""
from homeparts import *

H = 3.1
FAR, HIDDEN = (), ('hall', 'master', 'spa', 'office', 'dressing')
W, S, E, N = -10.0, -7.0, 10.0, 7.0
MID, NORTH, SOUTH = 2.08, 0.88, -0.78
KITCHEN, SPA, DRESS = 1.88, 7.08, 6.08
IN = 0.08
ROOF, WALL, DARKF = 'plaster:#f6f3ea', 'plaster:#e6e0d3', 'smooth:#23272b:1'
FLOOR_, WARM = 'terrazzo:#d8d1c2', 'wood:#8f6240'
SILK = '#d8d0c0'


def openings():
    solid(((W + E) / 2, (S + N) / 2, H + 0.1), (E - W, N - S, 0.2))        # heads and the camera stay under the ceiling
    for a, b in ((-9.0, -6.6), (-6.0, -3.6), (-3.0, -0.6)):
        window('y', S, a, b, 0.12, 2.6, 1, H, SILK, DARKF, 0)
    window('x', W, 3.6, 5.6, 0.95, 2.4, 1, H, None, DARKF, 0.3)
    window('y', N, 3.4, 5.9, 0.4, 2.5, -1, H, '#4a5660', DARKF, 0)
    window('y', S, 2.9, 4.9, 0.5, 2.5, 1, H, '#5a4a3f', DARKF, 0.35)
    leaf_wood('wing', 0.92, 2.28, False, WARM)
    doorway('master', 'y', NORTH, 3.2, 0.92, 'wing', -88, mat=DARKF)
    doorway('office', 'y', SOUTH, 3.4, 0.92, 'wing', 88, mat=DARKF)
    doorway('dressing', 'y', SOUTH, 8.0, 0.92, 'wing', 88, mat=DARKF)
    doorway('bathroom', 'x', SPA, 2.0, 0.92, 'wing', -88, mat=DARKF)
    doorway('corridor', 'x', MID, 0.05, 1.3, None, mat=DARKF, floor=FLOOR_)
    doorway('kitchen', 'y', KITCHEN, -4.0, 5.4, None, mat=DARKF, floor=FLOOR_)


def lounge():
    x1, y1 = MID - IN, KITCHEN - IN
    room('lounge', W, S, x1, y1, H, FLOOR_, [(H, WALL)], ceiling=ROOF, rail=None, skirting=DARKF)
    with into('lounge_lights'):
        spots(H, 'lounge', (-9.0, -6.6, -4.2, -1.8, 0.6), (-5.6, -2.9, 0.6), 59, lamps=((-6.6, -2.9), (-1.8, -2.9), (0.6, -5.6)))
    with into('lounge'):
        front_door(0.75, S, 180, '#23272b', DARKF)
        mark('exit', 0.75, S + 0.95, 180)
        fireplace(W + 0.26, -2.6, 90, 2.4, H)
        with at(W + 0.52, -2.6, 0, 90):
            framed('art_city', 0, 0, 1.95, 1.7, '-y', DARK, 0.02)
        for v in (-4.55, -0.65):                             # shelves on both sides of the fire
            bookcase(W + 0.18, v, 90, 1.3, 2.4, 0.34, 6, WARM, int(20 + v))
        mark('loot_shelves', W + 0.8, -0.65, 90)
        slab(-8.6, -4.2, -4.5, -0.7, 0.012, 'cloth:#cfc6b4', 1, step=0.4, col=False)
        couch(-4.75, -2.6, -90, 3.0, '#c9c2b4', ('#2b3a55', '#a8744a', '#2b3a55'), DARKF, 1.0, 4)
        couch(-6.9, -0.95, 0, 2.2, '#c9c2b4', ('#a8744a', '#e4d6b4'), DARKF, 1.0, 5)
        couch(-7.7, -4.5, 200, 0.98, '#7a4a30', (), DARKF, seed=6)
        coffee_table(-6.75, -2.7, 90, 1.5, 0.95, 'terrazzo:#4a4e50', BRASS)
        with at(-6.75, -2.7, 0.418, 90):
            pic('magazine', (-0.45, 0.2, 0.034), 0.22, face='up')
            box((-0.45, 0.2, 0.016), (0.26, 0.33, 0.03), 'card:#23272b', 0.002)
            fruit(0.15, -0.1, 0, 7)
            vase(0.52, 0.22, 0, '#efece4', 1.1)
            twigs(0.52, 0.22, 0.2, 0.5, seed=5)
        floor_lamp(-4.75, -0.65, '#efe3c8', BRASS)
        floor_lamp(-8.9, -5.2, '#efe3c8', BRASS)
        # the wall beside the kitchen: television
        drawers(x1 - 0.24, -3.6, -90, 2.4, 0.5, 0.42, 1, 4, WARM, legs=0.12)
        mark('tv', x1 - 0.24, -3.6, -90, 0.515)
        mark('loot_tv_bench', x1 - 0.95, -2.95, -90)
        statue(-1.1, 1.3)
        pool_table(-1.6, -4.3, 90)
        for v in (-4.85, -3.75):
            pendant(-1.6, v, 1.85, H, '#1f5a44', 0.2, 34)
        statue(1.55, -5.7, 0, 0.9, 'metal:#d9b36a:1')
        framed('art_blocks', 0.6, y1, 1.75, 1.3, '-y', BRASS, 0.02)
        planter(1.4, 1.2)
        planter(-9.45, 1.2)
        pot(-9.4, -6.4)
        # a grand piano would not come through the door; a drinks trolley did
        with at(-2.6, y1 - 0.35, 0):
            for z in (0.3, 0.8):
                box((0, 0, z), (0.9, 0.45, 0.015), 'glass:#bcd3d6:.35', 0)
                for s in (-1, 1):
                    box((0, s * 0.225, z), (0.92, 0.015, 0.025), BRASS, 0.003)
                    box((s * 0.45, 0, z), (0.015, 0.45, 0.025), BRASS, 0.003)
            for a in (-1, 1):
                for b in (-1, 1):
                    tube([(a * 0.45, b * 0.225, 0.05), (a * 0.45, b * 0.225, 0.95)], 0.011, BRASS, 8)
                    cyl((a * 0.45, b * 0.225, 0.04), 0.04, 0.02, RUBBER, 'y', 14)
            for k, c in enumerate(('#6b3a1a', '#1f3a2a', '#c9a04a', '#2a1a1c', '#8fa9b5')):
                bottle(-0.32 + 0.13 * k, 0.08 - 0.05 * (k % 2), 0.808, c)
            for k in range(4):
                lathe([(0, 0), (0.03, 0), (0.035, 0.08), (0.032, 0.08), (0.028, 0.008), (0, 0.008)], 'glass:#e8f0f0:.3', 14, (-0.25 + 0.1 * k, -0.12, 0.808))
            solid((0, 0, 0.45), (0.95, 0.47, 0.9))
        mark('loot_bar', -2.6, y1 - 0.95, 0)


def kitchen():
    x1, y0 = MID - IN, KITCHEN + IN
    room('kitchen', W, y0, x1, N, H, FLOOR_, [(H, WALL)], ceiling=ROOF, rail=None, skirting=DARKF)
    with into('kitchen_lights'):
        spots(H, 'kitchen', (-8.8, -6.4, -4.0, -1.6, 0.8), (2.9, 5.9), 54, lamps=((-6.4, 5.9), (-1.6, 2.9)))
    with into('kitchen'):
        tall_units(-7.9, N - 0.31, 0, 2.4)
        counter(-5.2, N - 0.31, 0, 3.0, 0.6, '#23282c', sink=0.7, top='terrazzo:#efece4', uppers=True)
        mark('microwave', -6.3, N - 0.3, 0, 0.9)
        mark('toaster', -4.95, N - 0.26, 0, 0.9)
        mark('loot_kitchen', -5.5, N - 0.95, 0)
        mark('loot_cupboard', -8.8, N - 1.05, 0)
        island(-5.6, 4.5, 0, 3.0, 1.0)
        solid((-5.6, 4.5, 0.48), (2.9, 0.9, 0.96))
        with at(-5.6, 4.5, 0.96):
            box((-0.7, 0.12, 0.004), (0.75, 0.5, 0.008), BLACK, 0.002)
            for a, b, r in ((-0.88, 0.0, 0.08), (-0.52, 0.0, 0.08), (-0.88, 0.24, 0.07), (-0.52, 0.24, 0.09)):
                lathe([(r, 0.009), (r - 0.006, 0.009)], 'steel:#7f868a:1', 26, (a, b, 0))
            pan(-0.52, 0.24, 0.009, 'gloss:#2f6f74:1', 0.12, 120, True)
            box((0.45, 0.1, 0.012), (0.5, 0.32, 0.024), OAKY, 0.006)
            box((0.55, 0.12, 0.03), (0.24, 0.035, 0.002), STEEL, 0, rot=(0, 0, 14))
            fruit(1.15, 0.05, 0, 9)
        for k in range(4):
            stool(-6.65 + 0.7 * k, 3.7, '#7a4a30', 0.7, BRASS)
        for k in range(3):
            pendant(-6.5 + 0.9 * k, 4.5, 1.85, H, '#23272b', 0.15, 26)
        dining(-0.6, 4.4, 90, 2.6, 1.05, WARM, 3, '#4a5660')
        for v in (3.6, 4.4, 5.2):
            pendant(-0.6, v, 1.8, H, '#c9a04a', 0.13, 24)
        with at(-0.6, 4.4, 0.753):
            vase(0, 0, 0, '#23272b', 1.3)
            twigs(0, 0, 0.25, 0.55, seed=9)
            for a in (-0.32, 0.32):
                for b in (-0.8, 0, 0.8):
                    plates(a, b, 0, 1, r=0.14)
        wine_rack(1.0, N - 0.17, 0, 1.6, 2.4)
        mark('loot_wine', 1.0, N - 0.8, 0)
        framed('art_shapes', x1, 5.4, 1.75, 0.85, '-x', DARK, 0.02)
        framed('art_ink', x1, 3.6, 1.75, 0.85, '-x', DARK, 0.02)
        planter(-9.45, 2.6)


def hall():
    room('hall', MID + IN, SOUTH + IN, E, NORTH - IN, H, FLOOR_, [(H, WALL)], ceiling=ROOF, rail=None, skirting=DARKF)
    with into('hall_lights'):
        spots(H, 'hall', (3.2, 5.2, 7.2, 9.2), (0.05,), 45, lamps=((5.2, 0.05),))
    with into('hall'):
        with at(5.6, 0.05, 0):
            slab(-3.1, 3.1, -0.42, 0.42, 0.01, 'cloth:#5a4a3f', 1, step=0.4, col=False)
        framed('art_sea', 5.2, NORTH - IN, 1.7, 1.2, '-y', BRASS, 0.02)
        framed('art_hills', 5.6, SOUTH + IN, 1.7, 0.75, '+y', BRASS, 0.02)
        statue(9.6, 0.05, 0, 1.0)


def master():
    x0, y0, x1 = MID + IN, NORTH + IN, SPA - IN
    room('master', x0, y0, x1, N, H, WARM, [(H, 'plaster:#b9b4a8')], ceiling=ROOF, rail=None, skirting=DARKF)
    with into('master_lights'):
        spots(H, 'master', (3.4, 5.6), (2.2, 5.2), 45, lamps=((4.5, 3.8),))
    with into('master'):
        slab(x0 + 0.1, 5.2, 2.6, 6.1, 0.012, 'cloth:#d8d0c0', 1, step=0.4, col=False)
        bed(x0 + 1.16, 4.35, 90, 2.0, DARKF, '#4a5660', '#f4f1ea', '#a8744a', 11, 1.25, '#8a8478')
        nightstand(x0 + 0.27, 5.75, 90, WARM)
        nightstand(x0 + 0.27, 2.95, 90, WARM, True, False)
        mark('loot_nightstand', x0 + 0.95, 2.75, 90)
        framed('art_city', x0, 4.35, 2.05, 1.9, '+x', BRASS, 0.02)
        drawers(x1 - 0.26, 4.2, -90, 1.9, 0.8, 0.48, 3, 3, WARM, ajar=(2, 0))
        mark('loot_drawers', x1 - 1.0, 4.2, -90)
        with at(x1 - 0.26, 4.2, 0.813, -90):
            box((-0.5, 0, 0.06), (0.3, 0.2, 0.12), 'gloss:#23272b:1', 0.006)
            box((-0.5, -0.103, 0.07), (0.03, 0.006, 0.03), BRASS, 0.002)
            table_lamp(0.75, 0.03, 0, BRASS)
            for k, c in enumerate(('#e8c9a0', '#c9a0a8', '#a0c0c9')):
                box((0.1 + 0.1 * k, 0.04, 0.05), (0.05, 0.03, 0.09), f'glass:{c}:.6', 0)
                box((0.1 + 0.1 * k, 0.04, 0.11), (0.022, 0.022, 0.03), BRASS, 0.003)
        box((x1 - 0.012, 4.2, 1.65), (0.024, 1.2, 1.0), BRASS, 0.008)
        box((x1 - 0.026, 4.2, 1.65), (0.006, 1.14, 0.94), MIRROR, 0.002)
        couch(5.9, 6.1, -35, 0.98, '#a8744a', ('#e4d6b4',), DARKF, seed=12)
        bench(x0 + 2.9, 4.35, 90, 1.5, WARM, back=False)
        pillow((x0 + 2.9, 4.7, 0.5), (0.45, 0.4, 0.1), 'cloth:#2b3a55', rot=(0, 0, 12), square=2)


def spa():
    x0, y0 = SPA + IN, NORTH + IN
    room('spa', x0, y0, E, N, H, 'tile:#4a5054', [(H, 'tile:#d8d4c8')], ceiling=ROOF, rail=None, skirting=None)
    with into('spa_lights'):
        spots(H, 'spa', (8.0, 9.2), (2.0, 4.0, 6.0), 40, '#fff0dc', lamps=((8.6, 4.0),))
    with into('spa'):
        shower(x0 + 0.62, N - 0.62, 0, 1.24, 1.24)
        bath(E - 0.42, 5.0, -90, 1.9, None, H)
        basin(E - 0.29, 2.6, -90, 1.6, WARM, True, 2)
        mark('loot_bathroom', E - 0.95, 2.6, -90)
        thing('toilet', x0 + 0.38, 3.9, 0, 90)
        paper_holder(x0, 3.3, '+x')
        towels(E, 3.75, '-x', ('#efeae0', '#4a5660'), 1.35, 0.6)
        pillow((8.75, 5.0, 0.03), (0.6, 1.0, 0.06), 'cloth:#efeae0', square=12)
        planter(7.5, 4.75)


def office():
    x0, x1, y1 = MID + IN, DRESS - IN, SOUTH - IN
    room('office', x0, S, x1, y1, H, WARM, [(1.1, 'wood:#6d4326'), (H, 'plaster:#2f4a44')], ceiling=ROOF, rail='wood:#5b3a22', skirting=DARKF)
    with into('office_lights'):
        spots(H, 'office', (3.2, 5.0), (-5.6, -3.4, -1.8), 51, lamps=((4.1, -3.9),))
    with into('office'):
        rug('rug_east', 4.1, -4.1, 2.9)
        with at(3.8, -4.2, 0, 180):                          # the desk looks at the door
            box((0, 0, 0.74), (1.8, 0.95, 0.05), DARKY, 0.01)
            for s in (-1, 1):
                box((s * 0.62, 0.02, 0.37), (0.46, 0.8, 0.7), DARKY, 0.006)
                for z in (0.18, 0.4, 0.61):
                    box((s * 0.62, -0.39, z), (0.42, 0.02, 0.19), WALNUT, 0.004)
                    cyl((s * 0.62, -0.41, z), 0.013, 0.025, BRASS, 'y', 12)
            box((0, 0.38, 0.45), (0.8, 0.03, 0.52), DARKY, 0.004)
            box((0, -0.12, 0.768), (0.8, 0.5, 0.004), 'cloth:#1f4a3e', 0)
            solid((0, 0, 0.38), (1.8, 0.95, 0.76))
        laptop(3.8, -4.3, 0.772, 180)
        bankers_lamp(3.1, -4.1, 0.767, 180)
        mug(4.45, -4.35, 0.767, '#23272b')
        forms(4.3, -4.05, 0.767, 170, 'bill', 3)
        thing('office-chair', 3.8, -5.15, 0, 185)
        mark('loot_desk', 4.75, -5.3, 0)
        for v in (-5.6, -4.2, -2.8):
            bookcase(x1 - 0.18, v, -90, 1.36, 2.5, 0.34, 6, DARKY, int(40 - v))
        mark('loot_shelves_office', x1 - 0.95, -3.5, -90)
        safe(x0 + 0.32, -6.45, 90)
        mark('loot_safe', x0 + 0.95, -6.35, 90)
        framed('art_hills', x0, -5.45, 1.75, 0.8, '+x', GILT, 0.05)
        framed('art_sea', x0, -3.7, 1.75, 1.2, '+x', GILT, 0.05)
        couch(2.72, -2.5, 90, 0.98, '#6d3a28', (), DARKY, seed=14)
        floor_lamp(2.5, -3.4, '#efe3c8', BRASS)


def dressing():
    x0, y1 = DRESS + IN, SOUTH - IN
    room('dressing', x0, S, E, y1, H, 'cloth:#b9b0a0', [(H, WALL)], ceiling=ROOF, rail=None, skirting=DARKF)
    with into('dressing_lights'):
        spots(H, 'dressing', (7.2, 9.0), (-5.8, -3.9, -2.0), 45, lamps=((8.05, -3.9),))
    with into('dressing'):
        for side, x, look in (('w', x0 + 0.3, 90), ('e', E - 0.3, -90)):
            with at(x, -4.0, 0, look):
                box((0, 0.27, 1.2), (4.4, 0.02, 2.4), WARM, 0)
                box((0, 0, 2.4), (4.4, 0.56, 0.03), WARM, 0.003)
                box((0, 0, 0.32), (4.4, 0.56, 0.03), WARM, 0.003)
                for k in range(4):
                    box((-2.2 + 4.4 * k / 3, 0, 1.2), (0.03, 0.56, 2.4), WARM, 0.003)
                box((0, -0.02, 2.375), (4.2, 0.03, 0.012), GLOW, 0)
                light((0, -0.1, 2.35), 24, (4.0, 0.05))
                clothes_rail(-2.15, 0.02, -0.76, 0.02, 2.15, 1 if side == 'w' else 4)
                clothes_rail(0.77, 0.02, 2.15, 0.02, 2.15, 2 if side == 'w' else 5)
                for z in (0.75, 1.15, 1.55, 1.95):           # shoes, bags and folded things in the middle
                    box((0, 0, z), (1.42, 0.5, 0.02), WARM, 0.003)
                r = random.Random(3 if side == 'w' else 8)
                for j, z in enumerate((0.335, 0.76, 1.16, 1.56, 1.96)):
                    for q in range(4):
                        u, c = -0.52 + 0.35 * q, r.choice(CLOTHES)
                        if j < 2:
                            for s in (-0.05, 0.05):
                                pillow((u + s, -0.05, z + 0.05), (0.09, 0.27, 0.1), f'cloth:{c}', square=3, cells=6)
                        elif j == 2:
                            box((u, 0, z + 0.11), (0.27, 0.13, 0.2), f'gloss:{c}:1', 0.025)
                            tube([(u - 0.07, 0, z + 0.2), (u - 0.05, 0, z + 0.3), (u + 0.05, 0, z + 0.3), (u + 0.07, 0, z + 0.2)], 0.007, BRASS, 8)
                        else:
                            for i in range(r.randint(2, 4)):
                                box((u, 0, z + 0.03 + 0.045 * i), (0.27, 0.32, 0.042), f'cloth:{r.choice(CLOTHES)}', 0.014)
                solid((0, 0, 1.2), (4.4, 0.56, 2.4))
        mark('loot_clothes', x0 + 0.95, -5.3, 90)
        mark('loot_bags', E - 0.95, -4.0, -90)
        with at(8.05, -4.0, 0):                              # the glass case with the watches
            box((0, 0, 0.44), (0.8, 1.5, 0.84), WARM, 0.006, col=True)
            for v in (-0.5, 0, 0.5):
                for s in (-1, 1):
                    box((s * 0.405, v, 0.5), (0.016, 0.47, 0.3), WARM, 0.004)
                    cyl((s * 0.42, v, 0.5), 0.012, 0.02, BRASS, 'x', 12)
            box((0, 0, 0.87), (0.76, 1.46, 0.02), 'cloth:#2b3a55', 0)
            for a in (-0.2, 0, 0.2):
                for k in range(6):
                    lathe([(0.022, 0), (0.03, 0.004), (0.03, 0.014), (0.022, 0.018)], ('metal:#f0cc80:1', CHROME)[k % 2], 14, (a, -0.55 + 0.22 * k, 0.881))
                    cyl((a, -0.55 + 0.22 * k, 0.888), 0.02, 0.008, ('gloss:#f4f1ea:1', DARK)[(k + int(a * 5)) % 2], seg=14, bevel=0)
            box((0, 0, 0.955), (0.8, 1.5, 0.012), 'glass:#dfe8ea:.14', 0)
            for s in (-1, 1):
                box((s * 0.395, 0, 0.92), (0.012, 1.5, 0.08), BRASS, 0.002)
                box((0, s * 0.745, 0.92), (0.8, 0.012, 0.08), BRASS, 0.002)
        mark('loot_watches', 8.05, -5.3, 0)
        box((8.05, S + 0.012, 1.25), (1.2, 0.024, 2.3), BRASS, 0.008)
        box((8.05, S + 0.026, 1.25), (1.12, 0.006, 2.22), MIRROR, 0.002)


def everything():
    sheet('home_signs')
    openings()
    for part in (lounge, kitchen, hall, master, spa, office, dressing):
        part()
