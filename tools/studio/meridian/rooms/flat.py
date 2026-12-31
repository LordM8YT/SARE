"""A small home in Southside: one room to live and cook in, a bedroom and a bathroom. It has no outside: people come in
through a door in the street and stand here (see ../inside.py). The floor is at z = 0."""
from homeparts import *

H = 2.72
FAR, HIDDEN = (), ('bed', 'bath')
W, S, E, N = -5.0, -4.0, 5.0, 4.0
MID = 1.08                                           # the wall behind the bedroom and the bathroom
CUT = -1.1                                           # the wall between those two
IN = 0.08
FRAME, WALL, WARM = 'smooth:#f1efe8:1', 'plaster:#e9dfc8', 'plaster:#c98f6a'


def openings():
    solid(((W + E) / 2, (S + N) / 2, H + 0.1), (E - W, N - S, 0.2))        # heads and the camera stay under the ceiling
    window('x', W, -1.4, 0.6, 0.85, 2.15, 1, H, '#c9774f', FRAME)
    window('y', N, 2.3, 3.9, 0.9, 2.15, -1, H, '#5f7f94', FRAME, 0.75)
    leaf_wood('wing', 0.86, 2.28, False, 'smooth:#efece3:1')
    doorway('bedroom', 'x', MID, 0.2, 0.86, 'wing', 88, mat=FRAME)
    doorway('bathroom', 'x', MID, -2.6, 0.86, 'wing', 88, mat=FRAME)


def living():
    x1 = MID - IN
    room('living', W, S, x1, N, H, 'wood:#b98a5c', [(H, WALL)], ceiling='plaster:#f4f0e6', rail=None, skirting=FRAME)
    with into('living_lights'):
        plafond(-2.0, -1.6, H, 'living_a')
        plafond(-2.6, 2.4, H, 'living_b')
    with into('living'):
        front_door(-0.4, S, 180, '#3f5a4a')
        mark('exit', -0.4, S + 0.95, 180)
        # where the shoes and the coats go
        for k in range(4):
            cyl((-2.05 + 0.2 * k, S + 0.05, 1.68), 0.012, 0.09, BRASS, 'y', 10)
        box((-1.75, S + 0.012, 1.68), (0.9, 0.024, 0.1), OAKY, 0.005)
        for k, (c, long) in enumerate((('#2b3a55', 0.85), ('#8a6a4a', 0.95), ('#7a2f38', 0.6))):
            with at(-2.02 + 0.27 * k, S + 0.12, 1.68):
                rows = [[(half * math.cos(a), t * math.sin(a) * (1 + 0.3 * math.sin(4 * a + k)), h) for a in np.linspace(0, math.tau, 15)]
                        for h, half, t in ((-long, 0.17, 0.05), (-long * 0.5, 0.15, 0.06), (-0.12, 0.13, 0.06), (0.0, 0.05, 0.03), (0.02, 0.01, 0.01))]
                soft(rows, f'cloth:{c}')
        for k, c in enumerate(('#23262b', '#f1efe8', '#7a4a2a')):
            for s in (-0.055, 0.055):
                pillow((-2.0 + 0.26 * k + s, S + 0.2, 0.05), (0.09, 0.27, 0.1), f'cloth:{c}', square=3, cells=6)
        # the sofa looks at the television on the long wall
        rug('rug_east', -2.9, -1.35, 2.3, 90)
        couch(-1.35, -1.35, -90, 2.1, '#5f7470', ('#c9774f', '#e4d6b4'))
        coffee_table(-2.75, -1.35, 90, 1.05, 0.55)
        with at(-2.75, -1.35, 0.418, 90):
            pic('magazine', (0.28, 0.08, 0.004), 0.2, face='up', tilt=0)
            mug(-0.3, -0.1, 0, '#2f6f74')
            box((0.0, -0.12, 0.012), (0.05, 0.17, 0.02), BLACK, 0.004, rot=(0, 0, 24))
        tv_bench(W + 0.28, -2.55, 90, 1.5, OAKY)
        mark('tv', W + 0.28, -2.55, 90, 0.475)
        mark('loot_tv_bench', W + 1.0, -2.2, 90)
        floor_lamp(W + 0.35, -3.6)
        framed('art_sea', W, -2.55, 1.72, 0.95, '+x', OAKY)
        framed('band', x1, -3.35, 1.6, 0.42, '-x', DARK)
        framed('surf', x1, -1.55, 1.62, 0.42, '-x', OAKY)
        bookcase(x1 - 0.17, -0.9, -90, 0.8, 1.9, 0.3, 5, OAKY, 2)
        mark('loot_books', x1 - 0.7, -0.9, -90)
        switch(0.35, S, '+y')
        radiator(W, -0.4, '+x', 1.3)
        thing('plant', W + 0.4, 0.95, 0, 40)
        # table for two, half way to the kitchen
        dining(-0.75, 1.75, 90, 0.95, 0.75, OAKY, 1, '#7a9a94')
        pendant(-0.75, 1.75, 1.75, H, '#b8402f')
        with at(-0.75, 1.75, 0.753):
            fruit(0.1, 0.05, 0)
            pic('bill', (-0.18, -0.22, 0.003), 0.15, face='up')
            pic('bill', (-0.12, -0.27, 0.006), 0.15, face='up')
            mug(0.2, -0.3, 0, '#d9a441')
    with into('kitchen'):
        # the kitchen: along the far wall
        slab(W, -0.55, 1.95, N, 0.006, 'tile:#c9bfa8', 1, step=0.5, col=False)
        counter(-3.94, N - 0.31, 0, 2.1, 0.6, '#4f7a78', sink=0.35, top='wood:#b98a56', uppers=True)
        cooker(-2.58, N - 0.3)
        counter(-1.93, N - 0.31, 0, 0.66, 0.6, '#4f7a78', top='wood:#b98a56', uppers=True)
        fridge(-1.22, N - 0.36, notes=('list', 'kid1', 'photo2'))
        box((-2.58, N - 0.006, 1.2), (0.62, 0.012, 0.62), 'tile:#f1efe8', 0)
        mark('microwave', -4.7, N - 0.3, 0, 0.9)
        mark('toaster', -1.95, N - 0.26, 0, 0.9)
        mark('loot_kitchen', -3.2, N - 0.95, 0)
        mark('loot_fridge', -1.22, N - 1.05, 0)
        kettle(-3.02, N - 0.3, 0.895)
        knives(-4.18, N - 0.16, 0.895)
        pan(-2.72, N - 0.43, 0.915, BLACK, 0.12, 215)
        plates(-3.95, N - 0.33, 0.895, 5)
        bin_(-4.75, 2.9, 0.17, 0.55, 'steel:#c4c8cb:1')
        framed('calendar', W, 2.95, 1.6, 0.34, '+x', FRAME, 0.012)
        towels(W, 2.35, '+x', ('#c9774f',), 1.05, 0.34)
    thing('wall-clock', x1 - 0.03, 2.6, 1.95, -90)


def bedroom():
    x0, y0 = MID + IN, CUT + IN
    room('bed', x0, y0, E, N, H, 'cloth:#a89a86', [(H, 'plaster:#a9bfc0')], ceiling='plaster:#f4f0e6', rail=None, skirting=FRAME)
    with into('bed_lights'):
        plafond(3.0, 1.3, H, 'bedroom', power=79)
    with into('bedroom'):
        bed(3.1, N - 1.32, 0, 1.6, OAKY, '#3f5f6f', '#efeae0', '#c9774f', 3)
        nightstand(1.92, N - 0.35, 0, OAKY)
        nightstand(4.28, N - 0.35, 0, OAKY, True, False)
        mark('loot_nightstand', 1.75, N - 0.95, 0)
        wardrobe(E - 0.32, 0.35, -90, 1.7, 2.15, 0.6, OAKY, 3, 1)
        mark('loot_wardrobe', E - 1.0, 0.35, -90)
        drawers(2.75, y0 + 0.24, 180, 1.1, 0.8, 0.45, 3, 2, OAKY, ajar=(1, 0))
        mark('loot_drawers', 2.75, y0 + 0.85, 180)
        with at(2.75, y0 + 0.22, 0.813, 180):
            vase(-0.38, 0.03, 0, '#c9774f', 0.9)
            twigs(-0.38, 0.03, 0.15, 0.45)
            box((0.08, -0.02, 0.05), (0.22, 0.15, 0.1), DARKY, 0.006)      # the box with the rings
            box((0.08, -0.098, 0.06), (0.03, 0.006, 0.03), BRASS, 0.002)
            box((0.38, 0.08, 0.1), (0.2, 0.02, 0.2), OAKY, 0.004, rot=(-10, 0, 0))
            pic('photo0', (0.38, 0.066, 0.1), 0.17, 0.15)
        box((2.75, y0 + 0.012, 1.55), (0.62, 0.024, 0.85), OAKY, 0.01)
        box((2.75, y0 + 0.026, 1.55), (0.54, 0.006, 0.77), MIRROR, 0.002)
        framed('art_hills', x0, 1.9, 1.6, 0.6, '+x', OAKY)
        rug('rug_soft', 1.95, 1.35, 1.3, 90)
        # what somebody wore yesterday
        chair(4.55, y0 + 0.42, 215, OAKY, '#7a9a94')
        pillow((4.55, y0 + 0.42, 0.53), (0.4, 0.34, 0.12), 'cloth:#7a2f38', rot=(4, 6, 20), square=2)


def bathroom():
    x0, y1 = MID + IN, CUT - IN
    room('bath', x0, S, E, y1, H, 'tile:#8fa5a3', [(1.4, 'tile:#eef0ea'), (H, 'plaster:#dfe8e2')], ceiling='plaster:#f4f0e6', rail=FRAME, skirting=None)
    with into('bath_lights'):
        plafond(2.9, -2.6, H, 'bathroom', 0.16, 90, '#fff2dc')
    with into('bathroom'):
        bath(E - 0.92, y1 - 0.4, 0, 1.75, '#c9774f', H)
        basin(E - 0.29, -3.05, -90, 0.8, OAKY)
        thing('toilet', 3.05, S + 0.38, 0, 180)
        paper_holder(2.4, S, '+y')
        thing('washing-machine', x0 + 0.34, S + 0.36, 0, 90)
        mark('loot_bathroom', E - 0.95, -2.95, -90)
        towels(x0, -1.55, '+x', ('#2f6f74', '#efeae0'), 1.35, 0.6)
        pillow((3.9, -2.35, 0.025), (0.85, 0.5, 0.05), 'cloth:#efeae0', square=12)
        thing('laundry-basket', E - 0.32, S + 0.32, 0, 10)
        framed('art_shapes', 4.0, S, 1.72, 0.32, '+y', FRAME)


def everything():
    sheet('home_signs')
    flat_tv('loose_home_tv')
    microwave('loose_home_microwave')
    toaster('loose_home_toaster')
    openings()
    for part in (living, bedroom, bathroom):
        part()
