"""The home of a family: a living room, a kitchen to eat in, two bedrooms, a study and a bathroom off a corridor. It has
no outside, see ../inside.py. The floor is at z = 0."""
from homeparts import *

H = 2.72
FAR, HIDDEN = (), ('hall', 'parents', 'children', 'study', 'bath')
W, S, E, N = -7.0, -5.0, 7.0, 5.0
MID, NORTH, SOUTH = 0.08, 0.88, -0.58                # the wall by the corridor's end, and the two along it
KITCHEN = 1.08                                       # the wall between the living room and the kitchen
IN = 0.08
FRAME, ROOF = 'smooth:#f1efe8:1', 'plaster:#f4f0e6'
LEAF = 'smooth:#efece3:1'


def openings():
    solid(((W + E) / 2, (S + N) / 2, H + 0.1), (E - W, N - S, 0.2))        # heads and the camera stay under the ceiling
    window('y', S, -3.7, -1.5, 0.6, 2.15, 1, H, '#d9c9a4', FRAME)
    window('x', W, -3.2, -1.4, 0.6, 2.15, 1, H, '#d9c9a4', FRAME)
    window('x', W, 2.4, 3.8, 1.0, 2.15, 1, H, None, FRAME, 0.35)
    window('y', N, 1.2, 2.8, 0.85, 2.15, -1, H, '#8a5a6a', FRAME, 0.75)
    window('y', S, 1.1, 2.5, 0.85, 2.15, 1, H, '#e8c13a', FRAME, 0.4)
    window('x', E, -3.9, -2.4, 0.85, 2.15, -1, H, '#5a6a5a', FRAME)
    leaf_wood('wing', 0.86, 2.28, False, LEAF)
    doorway('parents', 'y', NORTH, 1.0, 0.86, 'wing', -88, mat=FRAME)
    doorway('bathroom', 'y', NORTH, 5.3, 0.86, 'wing', -88, mat=FRAME)
    doorway('children', 'y', SOUTH, 0.95, 0.86, 'wing', 88, mat=FRAME)
    doorway('study', 'y', SOUTH, 4.4, 0.86, 'wing', 88, mat=FRAME)
    doorway('corridor', 'x', MID, 0.15, 1.1, None, mat=FRAME, floor='wood:#a87a4c')
    doorway('kitchen', 'y', KITCHEN, -3.6, 2.4, None, mat=FRAME, floor='wood:#a87a4c')


def living():
    x1, y1 = MID - IN, KITCHEN - IN
    room('living', W, S, x1, y1, H, 'wood:#a87a4c', [(H, 'plaster:#d8dccb')], ceiling=ROOF, rail=None, skirting=FRAME)
    with into('living_lights'):
        plafond(-4.9, -2.0, H, 'living_a')
        plafond(-1.6, -1.6, H, 'living_b')
    with into('living'):
        front_door(-0.75, S, 180, '#7a2f38')
        mark('exit', -0.75, S + 0.95, 180)
        rug('rug_lines', -4.35, -2.1, 3.0)
        couch(-4.4, -0.55, 0, 2.5, '#8a8f98', ('#d9a441', '#2f6f74', '#e4d6b4'))
        couch(-6.25, -2.2, 90, 0.98, '#8a5a3f', ('#e4d6b4',), seed=3)
        coffee_table(-4.4, -2.05, 0, 1.2, 0.6)
        with at(-4.4, -2.05, 0.418):
            pic('magazine', (-0.36, 0.05, 0.004), 0.2, face='up')
            pic('kid2', (0.1, -0.08, 0.003), 0.21, face='up')
            for k, c in enumerate(('#c8452f', '#3a62b0', '#3a8a4a')):
                cyl((0.27 + 0.03 * k, -0.02 - 0.05 * k, 0.006), 0.005, 0.1, f'gloss:{c}:1', 'x', 8, 0, rot=(0, 0, 40 * k))
            mug(0.42, 0.16, 0, '#d9a441')
        tv_bench(-4.4, S + 0.26, 180, 1.9, OAKY)
        mark('tv', -4.4, S + 0.26, 180, 0.475)
        mark('loot_tv_bench', -3.75, S + 0.85, 180)
        floor_lamp(-6.55, -0.6, '#e4d6b4')
        floor_lamp(-2.72, -4.55, '#e4d6b4')
        bookcase(-6.0, y1 - 0.17, 0, 1.2, 2.0, 0.3, 5, OAKY, 5)
        mark('loot_books', -6.0, y1 - 0.75, 0)
        framed('art_blocks', -4.4 + 2.55, y1, 1.62, 0.8, '-y', OAKY)
        for k, (n, z) in enumerate((('photo0', 1.75), ('photo3', 1.45), ('photo1', 1.75), ('photo2', 1.45))):
            framed(n, x1, -4.1 + 0.42 * k, z, 0.34, '-x', (OAKY, DARK)[k % 2], 0.02)
        drawers(x1 - 0.21, -3.4, -90, 1.3, 0.82, 0.38, 2, 3, OAKY)
        with at(x1 - 0.21, -3.4, 0.833, -90):
            table_lamp(-0.48, 0.02, 0, 'gloss:#c9774f:1')
            lathe([(0, 0), (0.05, 0), (0.1, 0.035), (0.095, 0.035), (0.045, 0.006), (0, 0.006)], 'gloss:#2f6f74:1', 24, (0.1, -0.03, 0))
            for k in range(3):                               # keys
                box((0.09 + 0.02 * k, -0.03, 0.012 + 0.004 * k), (0.012, 0.05, 0.003), BRASS, 0, rot=(0, 0, 50 * k))
            pic('bill', (0.42, 0, 0.003), 0.15, face='up')
        for k, c in enumerate(('#23262b', '#c8452f', '#3a62b0', '#7a4a2a')):
            for s in (-0.05, 0.05):
                q = 0.7 if k in (1, 2) else 1
                pillow((x1 - 0.22, -2.45 + 0.24 * k + s * q, 0.05), (0.27 * q, 0.09 * q, 0.1 * q), f'cloth:{c}', square=3, cells=6)
        radiator(W, -2.3, '+x', 1.5)
        bricks(-3.2, -3.1, 0, 3, 18)
        teddy(-5.35, -0.62, 0.5, 15)
        thing('plant', -2.55, 0.5, 0, 70)
        switch(-1.6, S, '+y')


def kitchen():
    x1, y0 = MID - IN, KITCHEN + IN
    room('kitchen', W, y0, x1, N, H, 'tile:#cfc6b2', [(H, 'plaster:#ece2ca')], ceiling=ROOF, rail=None, skirting=FRAME)
    with into('kitchen_lights'):
        plafond(-5.4, 3.0, H, 'kitchen_a')
        plafond(-1.7, 3.0, H, 'kitchen_b', power=58)
    with into('kitchen'):
        counter(-5.6, N - 0.31, 0, 1.8, 0.6, '#e4ddca', sink=0.4, top='wood:#8a5a38', uppers=True)
        cooker(-4.39, N - 0.3)
        box((-4.39, N - 0.006, 1.2), (0.62, 0.012, 0.62), 'tile:#6f8f8a', 0)
        counter(-3.18, N - 0.31, 0, 1.8, 0.6, '#e4ddca', top='wood:#8a5a38', uppers=True)
        fridge(-1.9, N - 0.36, 0, 'gloss:#c9553a:1', ('kid1', 'kid2', 'list', 'photo3'))
        mark('microwave', -2.6, N - 0.3, 0, 0.9)
        mark('toaster', -3.55, N - 0.28, 0, 0.9)
        mark('loot_kitchen', -5.4, N - 0.95, 0)
        mark('loot_fridge', -1.9, N - 1.05, 0)
        kettle(-4.88, N - 0.3, 0.895)
        knives(-3.05, N - 0.14, 0.895)
        pan(-4.25, N - 0.43, 0.915, 'gloss:#c8452f:1', 0.12, 200, True)
        pan(-4.53, N - 0.17, 0.915, BLACK, 0.1, 140)
        plates(-6.15, N - 0.3, 0.895, 6)
        dining(-1.9, 2.75, 0, 1.7, 0.9, OAKY, 2, '#c9774f', True)
        pendant(-2.35, 2.75, 1.7, H, '#2f6f74', 0.17)
        pendant(-1.45, 2.75, 1.7, H, '#2f6f74', 0.17)
        with at(-1.9, 2.75, 0.753):
            fruit(0, 0, 0, 5)
            plates(-0.45, -0.24, 0, 1)
            plates(0.42, 0.24, 0, 1)
            mug(-0.2, -0.28, 0, '#c8452f')
        with at(W + 0.24, 1.75, 0, 90):                      # breakfast is always out
            drawers(0, 0, 0, 0.9, 0.85, 0.42, 1, 2, OAKY)
            for k in range(3):
                carton(f'box{k}', -0.28 + 0.16 * k, 0.863, 0.14, 0.21, 0.05, -0.02 + 0.03 * (k % 2))
            vase(0.3, 0.04, 0.863, '#d9a441')
        framed('calendar', x1, 4.3, 1.6, 0.36, '-x', FRAME, 0.012)
        framed('art_ink', x1, 2.3, 1.6, 0.6, '-x', OAKY)
        bin_(-1.35, N - 0.25, 0.17, 0.55, 'steel:#c4c8cb:1')
        towels(-4.39, N - 0.62, '-y', ('#c9774f',), 0.68, 0.3)
    thing('wall-clock', x1 - 0.03, 3.4, 1.95, -90)


def hall():
    room('hall', MID + IN, SOUTH + IN, E, NORTH - IN, H, 'wood:#a87a4c', [(H, 'plaster:#d8dccb')], ceiling=ROOF, rail=None, skirting=FRAME)
    with into('hall_lights'):
        plafond(2.0, 0.15, H, 'hall_a', 0.14, 60)
        plafond(5.2, 0.15, H, None, 0.14, 60)
    with into('hall'):
        rug('rug_soft', 3.0, 0.15, 1.3)
        framed('worldmap', 2.85, NORTH - IN, 1.62, 0.95, '-y', OAKY)
        framed('photo1', 2.3, SOUTH + IN, 1.6, 0.4, '+y', DARK, 0.02)
        framed('photo0', 2.85, SOUTH + IN, 1.6, 0.4, '+y', DARK, 0.02)
        framed('art_shapes', E, 0.15, 1.6, 0.5, '-x', OAKY)


def parents():
    x0, y0, x1 = MID + IN, NORTH + IN, 3.9
    room('parents', x0, y0, x1, N, H, 'cloth:#b3a590', [(H, 'plaster:#c4a9a0')], ceiling=ROOF, rail=None, skirting=FRAME)
    with into('parents_lights'):
        plafond(2.0, 2.8, H, 'parents', power=79)
    with into('parents'):
        bed(x0 + 1.2, 3.72, 90, 1.7, DARKY, '#8a5a6a', '#efeae0', None, 6)
        nightstand(x0 + 0.3, 4.72, 90, DARKY)
        nightstand(x0 + 0.3, 2.62, 90, DARKY, True, False)
        mark('loot_nightstand', x0 + 0.95, 2.45, 90)
        wardrobe(x1 - 0.32, 3.9, -90, 2.0, 2.2, 0.6, DARKY, 4, 1)
        mark('loot_wardrobe', x1 - 1.0, 3.9, -90)
        drawers(x1 - 0.24, 1.95, -90, 1.1, 0.8, 0.45, 3, 2, DARKY, ajar=(2, 1))
        mark('loot_drawers', x1 - 0.95, 1.95, -90)
        with at(x1 - 0.24, 1.95, 0.813, -90):
            box((-0.28, 0, 0.05), (0.24, 0.16, 0.1), 'gloss:#7a2f38:1', 0.006)
            box((-0.28, -0.083, 0.055), (0.03, 0.006, 0.03), BRASS, 0.002)
            lathe([(0, 0), (0.02, 0), (0.025, 0.05), (0.008, 0.06), (0.012, 0.085), (0, 0.09)], 'glass:#e8c9a0:.6', 14, (0.05, 0.05, 0))
            lathe([(0, 0), (0.016, 0), (0.016, 0.07), (0, 0.08)], 'gloss:#c9a04a:1', 14, (0.12, 0, 0))
            lathe([(0.13, 0), (0.15, 0), (0.02, 0.03)], BRASS, 18, (0.36, 0.04, 0))
        framed('art_sea', x0, 3.72, 1.75, 1.1, '+x', DARKY)
        rug('rug_east', 2.2, 1.85, 1.5)


def children():
    x0, x1, y1 = MID + IN, 3.45, SOUTH - IN
    room('children', x0, S, x1, y1, H, 'cloth:#8fa9b5', [(1.0, 'plaster:#e8c98a'), (H, 'plaster:#f2ead6')], ceiling=ROOF, rail=FRAME, skirting=FRAME)
    with into('children_lights'):
        plafond(1.8, -2.8, H, 'children', power=87, colour='#fff0d0')
    with into('children'):
        bunk(x1 - 0.55, S + 1.12, 180, PALE)
        rug('rug_road', 1.55, -2.7, 1.9)
        for k, (a, b, c, t) in enumerate(((1.1, -2.9, '#c8452f', 20), (1.9, -2.42, '#e8c13a', 95), (2.05, -3.05, '#3a62b0', 170))):
            with at(a, b, 0.014, t):                         # toy cars
                box((0, 0, 0.022), (0.13, 0.058, 0.026), f'gloss:{c}:1', 0.008)
                box((-0.008, 0, 0.042), (0.066, 0.05, 0.022), BLACK, 0.007)
                for u in (-0.04, 0.04):
                    cyl((u, 0, 0.012), 0.013, 0.064, DARK, 'y', 10, 0)
        bricks(0.75, -3.5, 0, 9, 26)
        teddy(0.55, -4.45, 0.0, 215, s=1.6)
        teddy(x1 - 0.55, S + 0.5, 0.52, 180, '#e4d6b4', 0.8)
        desk_home(x0 + 0.32, -2.4, 90, 1.1, PALE, 'smooth:#f1efe8:1')
        chair(x0 + 0.85, -2.4, 90 + 160, PALE, '#e8c13a')
        mark('loot_children', x0 + 0.95, -3.15, 90)
        drawers(x1 - 0.22, -1.7, -90, 1.0, 0.75, 0.4, 3, 2, 'smooth:#f1efe8:1')
        mark('loot_toys', x1 - 0.85, -1.7, -90)
        with at(x1 - 0.22, -1.7, 0.763, -90):
            shelf_books(-0.2, 0.05, 0, 0.4, 7, 0.24)
            for k, r in enumerate((0.11, 0.085, 0.06)):
                lathe([(r, 0), (r + 0.01, 0.02), (r, 0.04), (0.02, 0.04), (0.02, 0), (r, 0)], f"gloss:{('#c8452f', '#e8c13a', '#3a8a4a')[k]}:1", 22, (0.3, 0, 0.04 * k))
        framed('game', x0, -1.6, 1.7, 0.42, '+x', DARK)
        framed('kid1', 2.75, y1, 1.6, 0.4, '-y', PALE, 0.02)
        framed('kid2', 2.2, y1, 1.6, 0.3, '-y', PALE, 0.02)


def study():
    x0, y1 = 3.61, SOUTH - IN
    room('study', x0, S, E, y1, H, 'wood:#a87a4c', [(H, 'plaster:#6f8378')], ceiling=ROOF, rail=None, skirting=FRAME)
    with into('study_lights'):
        plafond(5.2, -2.6, H, 'study', power=87)
    with into('study'):
        desk_home(E - 0.34, -3.15, -90, 1.5, OAKY)
        thing('office-chair', E - 1.05, -3.2, 0, 75)
        mark('loot_desk', E - 1.0, -2.35, -90)
        bookcase(4.4, S + 0.17, 180, 1.2, 2.1, 0.3, 6, OAKY, 11)
        bookcase(5.62, S + 0.17, 180, 1.2, 2.1, 0.3, 6, OAKY, 12)
        mark('loot_shelves', 5.0, S + 0.8, 180)
        couch(x0 + 0.48, -2.7, 90, 0.98, '#7a3f2c', ('#d9a441',), seed=8)
        floor_lamp(x0 + 0.3, -1.9, '#e4d6b4')
        rug('rug_east', 5.15, -2.75, 1.7, 90)
        framed('band', x0, -3.6, 1.65, 0.45, '+x', DARK)
        framed('surf', x0, -2.75, 1.65, 0.45, '+x', DARK)
        thing('cardboard-box', 6.6, -1.05, 0, 14)
        thing('cardboard-box', 6.62, -1.07, 0.31, -8)


def bathroom():
    x0, y0 = 4.06, NORTH + IN
    room('bath', x0, y0, E, N, H, 'tile:#5f7a80', [(1.5, 'tile:#eef0ea'), (H, 'plaster:#d4e0dc')], ceiling=ROOF, rail=FRAME, skirting=None)
    with into('bath_lights'):
        plafond(5.4, 2.9, H, 'bathroom', 0.17, 100, '#fff2dc')
    with into('bathroom'):
        bath(5.95, N - 0.4, 0, 1.9, '#3a62b0', H)
        basin(x0 + 0.29, 2.9, 90, 1.2, OAKY, True, 2)
        mark('loot_bathroom', x0 + 0.95, 2.9, 90)
        thing('toilet', E - 0.38, 2.6, 0, -90)
        paper_holder(E, 3.25, '-x')
        thing('washing-machine', E - 0.36, 1.5, 0, -90)
        thing('laundry-basket', 4.45, 4.55, 0, 20)
        towels(x0, 1.7, '+x', ('#c8452f', '#3a62b0', '#e8c13a'), 1.35, 0.8)
        pillow((5.85, 3.95, 0.025), (0.85, 0.5, 0.05), 'cloth:#e4d6b4', square=12)
        lathe([(0.05, 0), (0.06, 0.02), (0.045, 0.05), (0.02, 0.06), (0.024, 0.09), (0, 0.105)], 'gloss:#e8c13a:1', 16, (6.6, N - 0.72, 0.575))


def everything():
    sheet('home_signs')
    openings()
    for part in (living, kitchen, hall, parents, children, study, bathroom):
        part()
