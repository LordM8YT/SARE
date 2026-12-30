"""The inside of Halyard Bank, in the building's own metres (see places_civic.bank), its floor at z = 0."""
from roomparts import *

H, LOW, SAFE = 6.07, 4.7, 3.2        # the hall, the rooms behind it, the vault
IN = 0.08                            # half an inside wall
f = 0.13                             # the shell counts its heights from below the floor
FAR = ('hall_big', 'tellers', 'vault_front', 'wing_vault')
HIDDEN = ('vault_shell', 'vault_lights', 'antechamber', 'manager', 'security', 'archive', 'staff')
GREEN, DEEP, CLAYISH = '#1f5a4b', '#12382f', '#8a4a3c'
WALNUT, DARKWOOD, GILT, JADE = 'wood:#9a6238', 'wood:#6d4326', 'metal:#f0cc80:1', 'terrazzo:#2f5a4b'
STEELY, BLUED = 'steel:#aeb8bc:1', 'steel:#5a666c:1'
HALL = [(1.05, 'terrazzo:#3f6a5a'), (H, 'plaster:#efe2c4')]
OFFICE = [(1.05, 'plaster:#7f9a8c'), (LOW, 'plaster:#efe6d2')]
WINDOWS = {'front': (-15.583, -11.75, -7.917, 7.917, 11.75, 15.583), 'hall': (-20.125, -16.375, -12.625, -8.875), 'rooms': (5.0, 9.0)}


def tall_window(axis, at_, c, w, lo, hi, look, blind=0.0):
    opening(axis, at_, c - w / 2, c + w / 2, lo - f, hi - f)
    with into('frames'):
        window_in(axis, at_, c - w / 2, c + w / 2, lo - f, hi - f, look, 0.2, blind, WALNUT)


def windows():
    for x in WINDOWS['front']:
        tall_window('y', -23.5, x, 2.2, 1.2, 5.4, 1)
    opening('y', -23.5, -3.4, 3.4, 3.3 - f, H)
    with into('frames'):
        for s in (-1, 1):
            box((s * 3.45, -23.48, (3.17 + H) / 2), (0.1, 0.06, H - 3.17), GILT, 0.008)
        box((0, -23.48, 3.12), (7.0, 0.06, 0.1), GILT, 0.008)
    for s in (-1, 1):
        for y in WINDOWS['hall']:
            tall_window('x', s * 18.5, y, 1.8, 1.2, 4.6, -s)
        for y in WINDOWS['rooms']:
            tall_window('x', s * 18.5, y, 1.8, 1.2, 4.6, -s, 0.3)


def leaf_low(name, wide, high=1.05):
    with into(name):
        box((wide / 2, 0, high / 2 + 0.06), (wide - 0.03, 0.045, high - 0.12), WALNUT, 0.006)
        for s in (-1, 1):
            box((wide / 2, s * 0.026, high / 2 + 0.06), (wide - 0.24, 0.01, high - 0.36), DARKWOOD, 0.004)
        box((wide / 2, 0, high + 0.01), (wide - 0.02, 0.09, 0.035), GILT, 0.01)


def grille(u0, u1, z0, z1, at_, step=0.14, mat=GILT, r=0.012):
    """Upright bars along x at y = at_, held by flat rails."""
    n = max(1, round((u1 - u0) / step))
    for k in range(n + 1):
        cyl((u0 + (u1 - u0) * k / n, at_, (z0 + z1) / 2), r, z1 - z0, mat, seg=8, bevel=0)
    for z in (z0 + 0.03, z1 - 0.03) + ((1.1,) if z0 < 0.5 else ()):
        box(((u0 + u1) / 2, at_, z), (u1 - u0 + 0.03, 0.045, 0.06), mat, 0.006)
    solid(((u0 + u1) / 2, at_, (z0 + z1) / 2), (u1 - u0, 0.08, z1 - z0))


def gate(name, wide, mat, high=2.3):
    with into(name):
        for x in (0.03, wide - 0.03):
            box((x, 0, high / 2 + 0.02), (0.05, 0.05, high - 0.02), mat, 0.005)
        for z in (0.06, 1.1, high - 0.02):
            box((wide / 2, 0, z), (wide - 0.06, 0.04, 0.055), mat, 0.005)
        n = round((wide - 0.1) / 0.14)
        for k in range(1, n):
            cyl((0.03 + (wide - 0.06) * k / n, 0, high / 2 + 0.02), 0.012, high - 0.06, mat, seg=8, bevel=0)
        box((wide - 0.12, 0, 1.1), (0.16, 0.075, 0.24), mat, 0.008)
        for s in (-1, 1):
            cyl((wide - 0.12, s * 0.04, 1.12), 0.014, 0.008, DARK, 'y', 10)


RING, MID = 1.45, 1.36               # the round doorway of the vault: its radius and how high its middle is


def vault_lid():
    """The round door, hinged on its left, its face to the hall side (-y)."""
    with into('wing_vault'):
        with at(1.86, 0.0, MID):
            lathe([(0, -0.26), (0.5, -0.26), (0.52, -0.24), (1.3, -0.24), (1.6, -0.2), (1.62, -0.17), (1.62, -0.06), (1.6, -0.04), (1.41, -0.03), (1.38, 0.0), (1.38, 0.12), (1.35, 0.15), (1.31, 0.26), (0, 0.26)], STEELY, 56, axis='y')
            for r, t in ((1.22, 0.03), (0.86, 0.025)):
                lathe([(r - t, 0), (r - t, 0.02), (r + t, 0.02), (r + t, 0)][::-1], GILT, 48, (0, -0.24, 0), 'y', (180, 0, 0))
            for k in range(20):
                a = math.tau * k / 20
                cyl((1.42 * math.cos(a), -0.222, 1.42 * math.sin(a)), 0.035, 0.03, BLUED, 'y', 10)
            # the hand wheel, with five spokes, and two dials
            cyl((0, -0.34, 0), 0.075, 0.2, GILT, 'y', 18, 0.01)
            tube([(0.4 * math.cos(math.tau * k / 28), -0.42, 0.4 * math.sin(math.tau * k / 28)) for k in range(29)], 0.022, GILT, 8)
            for k in range(5):
                a = math.tau * k / 5 + 0.3
                tube([(0, -0.42, 0), (0.52 * math.cos(a), -0.42, 0.52 * math.sin(a))], 0.016, GILT, 8)
                lathe([(0, -0.03), (0.024, -0.02), (0.028, 0.02), (0, 0.04)], GILT, 10, (0.53 * math.cos(a), -0.42, 0.53 * math.sin(a)))
            for s in (-1, 1):
                cyl((s * 0.7, -0.27, 0.42), 0.1, 0.06, DARK, 'y', 28, 0.006)
                cyl((s * 0.7, -0.31, 0.42), 0.045, 0.04, STEEL, 'y', 20, 0.006)
                for k in range(12):
                    a = math.tau * k / 12
                    box((s * 0.7 + 0.08 * math.cos(a), -0.3015, 0.42 + 0.08 * math.sin(a)), (0.006, 0.002, 0.014), 'smooth:#f1efe8:1', 0, rot=(0, 90 - math.degrees(a), 0))
            for k in range(14):                             # bolts round the edge, the works behind glass
                a = math.tau * k / 14
                p = [(r * math.cos(a), 0.06, r * math.sin(a)) for r in (1.3, 1.47)]
                tube(p, 0.05, STEEL, 12)
            for k in range(7):
                a = math.tau * k / 7
                tube([(0.2 * math.cos(a), 0.3, 0.2 * math.sin(a)), (1.18 * math.cos(a), 0.3, 1.18 * math.sin(a))], 0.022, GILT, 8)
                cyl((0.75 * math.cos(a), 0.29, 0.75 * math.sin(a)), 0.09, 0.05, STEEL, 'y', 16)
            cyl((0, 0.3, 0), 0.24, 0.06, GILT, 'y', 28)
        for z in (MID - 0.7, MID + 0.7):                    # the hinge
            cyl((0, 0, z), 0.09, 0.42, BLUED, seg=16, bevel=0.01)
            box((0.26, -0.06, z), (0.5, 0.16, 0.24), BLUED, 0.02)


def doorways():
    leaf_glass('wing_glass', 1.4, mat='metal:#c9a64e:1')
    leaf_wood('wing_wood', 1.0, mat=WALNUT)
    leaf_wood('wing_plain', 1.0, glass=False, mat=WALNUT)
    leaf_steel('wing_steel', 0.8, colour='#4d6a60')
    leaf_low('wing_low', 1.1)
    gate('wing_gate', 1.2, GILT)
    gate('wing_cage', 1.1, BLUED)
    vault_lid()
    doorway('front', 'y', -23.75, 0, 2.8, 'wing_glass', 88, True, 0.5, GILT, floor=JADE, prompt='Open / close the doors')
    doorway('back', 'y', 13.75, 14, 1.6, 'wing_steel', 88, True, 0.5, 'steel:#4d6a60:1', floor='concrete:#a8a49a', prompt='Open / close the doors')
    doorway('loans', 'y', -5, -8.6, 1.0, 'wing_wood', 92, mat=WALNUT)
    doorway('meeting', 'y', -5, 8.6, 1.0, 'wing_wood', 92, mat=WALNUT)
    doorway('loans vault', 'x', -7, -1.8, 1.0, 'wing_plain', 92, mat=WALNUT)
    doorway('meeting vault', 'x', 7, -1.8, 1.0, 'wing_plain', -92, mat=WALNUT)
    doorway('manager', 'y', 2, -12.0, 1.0, 'wing_wood', 92, mat=WALNUT)
    doorway('staff', 'y', 2, 15.4, 1.0, 'wing_plain', 92, mat=WALNUT)
    doorway('security', 'x', 11.5, 4.6, 1.0, 'wing_plain', 92, mat=WALNUT)
    doorway('records', 'x', 11.5, 11.2, 1.0, 'wing_plain', 92, mat=WALNUT)
    opening('y', -23.5, -1.4, 1.4, 0, 2.32)                # the outer walls are thicker than a doorway looks for
    opening('y', 13.5, 13.2, 14.8, 0, 2.32)
    opening('y', -5, -3, 3, 0, 4.0)                        # the brass grille in front of the vault
    door('gate', 'wing_gate', (-0.6, -5, 0), 0, 92, 'Open / close the gate')
    door('cage', 'wing_cage', (-0.55, 8.2, 0), 0, 92, 'Open / close the gate')
    door('teller gate', 'wing_low', (6.3, -6.75, 0), 90, 92, 'Open / close the gate')
    door('vault', 'wing_vault', (-1.86, 1.02, 0), 0, -112, 'Open / close the vault', reach=(-1.6, 1.6))
    for x0, x1 in ((-17.6, -10.2), (10.2, 17.6)):           # glass between the hall and the two rooms
        opening('y', -5, x0, x1, 1.05, 2.75)
        with into('frames'):
            pane(x0, x1, 1.05, 2.75, -5)


def pane(x0, x1, z0, z1, at_, thick=0.16):
    for z in (z0 + 0.02, z1 - 0.02):
        box(((x0 + x1) / 2, at_, z), (x1 - x0, thick + 0.06, 0.05), WALNUT, 0.006)
    n = round((x1 - x0) / 1.5)
    for k in range(n + 1):
        box((min(max(x0 + (x1 - x0) * k / n, x0 + 0.03), x1 - 0.03), at_, (z0 + z1) / 2), (0.06, thick + 0.04, z1 - z0), WALNUT, 0.006)
    box(((x0 + x1) / 2, at_, (z0 + z1) / 2), (x1 - x0, 0.01, z1 - z0), 'glass:#b8cdd2:.10', 0)
    box(((x0 + x1) / 2, at_, z0 + 0.62), (x1 - x0, 0.013, 0.1), 'glass:#f0f4f0:.5', 0)
    solid(((x0 + x1) / 2, at_, (z0 + z1) / 2), (x1 - x0, 0.1, z1 - z0))


# --- Small things of a bank --------------------------------------------------------------------------------------------------

def flat(points, z, mat):
    """A flat shape in the floor, corners counter-clockwise round a point it can be seen from."""
    x, y = sum(p[0] for p in points) / len(points), sum(p[1] for p in points) / len(points)
    n = len(points)
    emit([(x, y, z)] + [(*p, z) for p in points], [(0, 0, 1)] * (n + 1), [[0, k + 1, (k + 1) % n + 1] for k in range(n)], mat)


def frame_on_floor(x0, y0, x1, y1, w, mat, z=0.004):
    slab(x0, x1, y0, y1, z, mat, 1, holes=[(x0 + w, x1 - w, y0 + w, y1 - w)], step=0.6, col=False)


def bankers_lamp(x, y, z, turn=0):
    with at(x, y, z, turn):
        lathe([(0, 0), (0.085, 0), (0.085, 0.014), (0.02, 0.03), (0.012, 0.05), (0.012, 0.29), (0, 0.29)], GILT, 18)
        P, N, F = [], [], []
        for i in range(2):
            for k in range(9):
                a = math.pi * k / 8
                P.append((-0.15 + 0.3 * i, 0.08 * math.cos(a), 0.27 + 0.075 * math.sin(a)))
                N.append((0, math.cos(a), math.sin(a)))
        for k in range(8):
            F.append([k, k + 1, k + 10, k + 9])
        emit(P, N, F, f'gloss:{GREEN}:1', round=True)
        for s in (-1, 1):
            emit([(s * 0.15, 0.08 * math.cos(math.pi * k / 8), 0.27 + 0.075 * math.sin(math.pi * k / 8)) for k in range(9)], [(s, 0, 0)] * 9, [list(range(9))[::s]], f'gloss:{GREEN}:1')
        box((0, 0, 0.268), (0.28, 0.13, 0.006), 'glow:#ffeebf', 0)
        light((0, 0, 0.255), 3, (0.24, 0.1), '#ffe9b8')


def cash(x, y, z, count, turn=0, wrap='#c9a64e'):
    """Bundles of notes in a pile."""
    with at(x, y, z, turn):
        for k in range(count):
            with at(0.004 * ((k * 7) % 3 - 1), 0.004 * ((k * 5) % 3 - 1), k * 0.03, (k * 11) % 5 - 2):
                box((0, 0, 0.0145), (0.158, 0.068, 0.029), 'paper:#c3cfa8', 0)
                box((0, 0, 0.0147), (0.032, 0.0695, 0.0305), f'smooth:{wrap}:1', 0)
                if k == count - 1:
                    pic('bill', (0, 0, 0.0292), 0.156, 0.066, 'up')


def sack(x, y, z=0, turn=0, s=1.0):
    with at(m=Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Scale(s, 4)):
        lathe([(0, 0), (0.17, 0.0), (0.21, 0.05), (0.22, 0.16), (0.19, 0.3), (0.09, 0.4), (0.05, 0.43), (0.075, 0.48), (0.1, 0.52), (0, 0.5)], 'cloth:#d3c09a', 14)
        lathe([(0.056, 0.415), (0.066, 0.43), (0.056, 0.445)], 'cloth:#7a2f38', 12)
        disc('sack', (0, -0.213, 0.2), 0.09, seg=18, edge=None, thick=0.002)


def bullion(x, y, z, cols, rows, turn=0):
    """Bars of gold, laid crosswise in layers."""
    with at(x, y, z, turn):
        for j in range(rows):
            for k in range(cols - j % 2 if rows > 3 else cols - j):
                u = (k - (cols - (j % 2 if rows > 3 else j) - 1) / 2) * 0.092
                P = [(u + sx * (0.042 if t == 0 else 0.032), sy * (0.125 if t == 0 else 0.112), j * 0.038 + t * 0.036) for t in (0, 1) for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
                pts, nn, fs = [], [], []
                for q in ((4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)):
                    a, b, c = (Vector(P[i]) for i in q[:3])
                    n = (b - a).cross(c - a).normalized()
                    fs.append([len(pts) + i for i in range(4)])
                    pts += [P[i] for i in q]
                    nn += [tuple(n)] * 4
                emit(pts, nn, fs, 'gloss:#f0b83a:1')


def deposit(axis_x, y0, y1, face, seed, z0=0.12, z1=2.72):
    """A wall of deposit boxes with their backs on x = axis_x."""
    long, r = y1 - y0, random.Random(seed)
    with at(axis_x, (y0 + y1) / 2, 0, FACE[face]):
        box((0, -0.2, (z0 + z1) / 2), (long, 0.4, z1 - z0 + 0.06), BLUED, 0.006, col=True)
        box((0, -0.2, 0.05), (long, 0.38, 0.1), DARK, 0)
        box((0, -0.21, z1 + 0.07), (long + 0.02, 0.44, 0.08), GILT, 0.01)
        u = -long / 2 + 0.02
        cols = round(long / 1.1)
        w = (long - 0.04) / cols
        for c in range(cols):
            n, high = ((3, 0.13), (2, 0.26), (3, 0.2), (4, 0.13))[r.randrange(4) if c % 2 else 0]
            rows = int((z1 - z0) / high)
            for j in range(rows):
                h = (z1 - z0) / rows
                for k in range(n):
                    a, b = u + w * (k + 0.5) / n, z0 + (j + 0.5) * h
                    box((a, -0.408, b), (w / n - 0.012, 0.016, h - 0.012), STEELY if (j + k + c) % 9 else GILT, 0, skip=((1, 1),))
                    box((a - w / n * 0.24, -0.4175, b), (0.05, 0.003, 0.026), 'smooth:#f1efe8:1', 0, skip=((1, 1),))
                    lathe([(0.017, 0), (0.017, 0.008), (0, 0.008)], GILT, 8, (a + w / n * 0.2, -0.416, b), 'y', (180, 0, 0))
            u += w


def trolley(x, y, turn=0):
    with at(x, y, 0, turn):
        for z in (0.28, 0.82):
            box((0, 0, z), (0.9, 0.55, 0.03), STEELY, 0.004)
            for s in (-1, 1):
                box((0, s * 0.275, z + 0.04), (0.9, 0.012, 0.06), STEELY, 0.003)
        for s in (-1, 1):
            for t in (-1, 1):
                cyl((s * 0.43, t * 0.255, 0.47), 0.014, 0.78, STEEL, seg=8, bevel=0)
                cyl((s * 0.43, t * 0.255, 0.05), 0.05, 0.03, RUBBER, 'y', 14)
        tube([(-0.45, -0.25, 0.84), (-0.56, -0.25, 0.96), (-0.56, 0.25, 0.96), (-0.45, 0.25, 0.84)], 0.013, STEEL, 8)
        solid((0, 0, 0.45), (0.92, 0.56, 0.9))


def safe(x, y, turn=0, w=0.8, h=1.3, d=0.7, c='#2f4a42'):
    with at(x, y, 0, turn):
        m = f'steel:{c}:1'
        box((0, 0, h / 2 + 0.03), (w, d, h), m, 0.02, col=True)
        box((0, -d / 2 - 0.012, h / 2 + 0.03), (w - 0.1, 0.03, h - 0.1), m, 0.012)
        for z in (0.22, h - 0.16):
            cyl((-w / 2 + 0.045, -d / 2 - 0.02, z), 0.022, 0.14, STEEL, seg=12)
        cyl((0.12, -d / 2 - 0.045, h * 0.62), 0.06, 0.04, DARK, 'y', 24, 0.005)
        for k in range(3):
            a = math.tau * k / 3 + 0.5
            tube([(-0.1, -d / 2 - 0.07, h * 0.55), (-0.1 + 0.11 * math.cos(a), -d / 2 - 0.07, h * 0.55 + 0.11 * math.sin(a))], 0.011, GILT, 8)
        cyl((-0.1, -d / 2 - 0.05, h * 0.55), 0.028, 0.05, GILT, 'y', 16)
        disc('emblem', (0, -d / 2 - 0.028, h * 0.85), 0.07, seg=24, edge=None, thick=0.002)


def column(x, y, high=H):
    for r, a, b, m in ((0.52, 0, 0.16, JADE), (0.46, 0.16, 0.24, GILT)):
        lathe([(r, a), (r, b), (0, b)], m, 28, (x, y, 0))
    n = 20                                                  # a fluted shaft
    pts, nn = [], []
    zs = np.linspace(0.24, high - 0.5, 12)
    for z in zs:
        for k in range(n * 2):
            a = math.tau * k / (2 * n)
            r = 0.37 if k % 2 == 0 else 0.34
            pts.append((x + r * math.cos(a), y + r * math.sin(a), z))
            nn.append((math.cos(a), math.sin(a), 0))
    m = 2 * n
    emit(pts, nn, [[j * m + k, j * m + (k + 1) % m, (j + 1) * m + (k + 1) % m, (j + 1) * m + k] for j in range(len(zs) - 1) for k in range(m)], 'plaster:#f3ead6')
    lathe([(0.38, high - 0.52), (0.42, high - 0.5), (0.42, high - 0.46), (0.38, high - 0.44)], GILT, 28, (x, y, 0))
    lathe([(0.38, high - 0.44), (0.5, high - 0.2), (0.62, high - 0.06), (0.62, high)], 'plaster:#e9dab6', 28, (x, y, 0))
    for k in range(12):
        a = math.tau * (k + 0.5) / 12
        with at(x + 0.47 * math.cos(a), y + 0.47 * math.sin(a), high - 0.24, math.degrees(a)):
            box((0, 0, 0), (0.02, 0.05, 0.26), GILT, 0.004, rot=(0, 34, 0))
    solid((x, y, high / 2), (0.76, 0.76, high))


def ring_lamp(x, y, r=0.85, z=4.35, name=None):
    for q, h, t in ((r, z, 0.035), (r * 0.55, z + 0.34, 0.028)):
        tube([(x + q * math.cos(math.tau * k / 32), y + q * math.sin(math.tau * k / 32), h) for k in range(33)], t, 'glow:#ffe9bd', 8)
        lathe([(q - 0.02, h + t), (q + 0.045, h + t), (q + 0.045, h + t + 0.05), (q - 0.02, h + t + 0.05)], GILT, 40, (x, y, 0))
    for k in range(3):
        a = math.tau * k / 3
        for q, h in ((r, z), (r * 0.55, z + 0.34)):
            tube([(x + q * math.cos(a), y + q * math.sin(a), h + 0.06), (x, y, H - 0.75)], 0.006, GILT, 5)
    cyl((x, y, H - 0.4), 0.012, 0.75, GILT, seg=8, bevel=0)
    lathe([(0, 0), (0.12, 0), (0.12, 0.03), (0, 0.05)][::-1], GILT, 20, (x, y, H - 0.05), rot=(180, 0, 0))
    light((x, y, z - 0.06), 190, (r * 1.4, r * 1.4), '#ffe6bc')
    light((x, y, z + 0.5), 1, (0.3, 0.3))
    if name:
        lamp(name, (x, y, z - 0.2), '#ffe2ae', 9, 0.55, 0)


def forms(x, y, z, turn=0, name='form', count=3):
    with at(x, y, z, turn):
        for k in range(count):
            box((0, 0, 0.004 + 0.006 * k), (0.17, 0.235, 0.006), 'paper:#fbf8f0', 0, rot=(0, 0, 3 * (k % 3) - 3))
        with at(0, 0, 0.006 * count + 0.003):
            pic(name, (0, 0, 0), 0.165, face='up')


def pens(x, y, z):
    lathe([(0, 0), (0.035, 0), (0.035, 0.1), (0.031, 0.1), (0.031, 0.01), (0, 0.01)], GILT, 12, (x, y, z))
    for k in range(4):
        cyl((x + 0.01 * math.cos(k * 1.7), y + 0.01 * math.sin(k * 1.7), z + 0.1), 0.004, 0.14, ('gloss:#1f5a4b:1', DARK, 'gloss:#2c62b8:1', 'gloss:#c22f28:1')[k], seg=6, rot=(10 * math.cos(k * 2), 10 * math.sin(k * 2), 0))


def rope(points, c='cloth:#7a2f38'):
    for x, y in points:
        lathe([(0, 0), (0.15, 0), (0.155, 0.015), (0.03, 0.035), (0.021, 0.06), (0.021, 0.92), (0.034, 0.94), (0.034, 0.97), (0.018, 0.985), (0, 1.0)], GILT, 16, (x, y, 0))
        solid((x, y, 0.5), (0.1, 0.1, 1.0))
    for (a, b), (c_, d) in zip(points, points[1:]):
        tube([(a + (c_ - a) * t, b + (d - b) * t, 0.9 - 0.22 * (1 - (2 * t - 1) ** 2)) for t in np.linspace(0, 1, 9)], 0.017, c, 8)


def big_pig(x, y, turn=0):
    """The savings pig that children may pat, on its own plinth."""
    pink = 'gloss:#e08a80:1'
    with at(x, y, 0, turn):
        box((0, 0, 0.17), (1.5, 0.9, 0.34), JADE, 0.02, col=True)
        box((0, 0, 0.35), (1.56, 0.96, 0.03), GILT, 0.008)
        S = lambda a, b, c: Matrix.Diagonal((a, b, c, 1))
        ball = [(0, -1)] + [(math.cos(t), math.sin(t)) for t in np.linspace(-1.3, 1.3, 11)] + [(0, 1)]
        def egg(c, a, b, h, m=pink, tilt=0, seg=24):
            with at(m=Matrix.Translation(c) @ Matrix.Rotation(math.radians(tilt), 4, 'Y') @ S(a, b, h)):
                lathe(ball, m, seg)
        egg((0, 0, 0.88), 0.56, 0.36, 0.37)
        egg((0.46, 0, 1.0), 0.27, 0.25, 0.25)
        cyl((0.72, 0, 0.96), 0.105, 0.1, 'gloss:#d2736c:1', 'x', 20, 0.02)
        for s in (-1, 1):
            cyl((0.772, s * 0.036, 0.97), 0.018, 0.006, 'gloss:#8a3f3c:1', 'x', 10)
            egg((0.62, s * 0.16, 1.1), 0.03, 0.03, 0.035, 'gloss:#1a1c20:1', seg=10)
            with at(m=Matrix.Translation((0.42, s * 0.17, 1.25)) @ Matrix.Rotation(math.radians(s * -24), 4, 'X') @ Matrix.Rotation(math.radians(30), 4, 'Y')):
                lathe([(0.09, -0.06), (0.06, 0.05), (0, 0.13)], pink, 10)
            for u in (-0.3, 0.3):
                cyl((u, s * 0.19, 0.5), 0.09, 0.3, pink, seg=16, bevel=0.02)
        tube([(-0.55, 0, 0.95), (-0.63, 0.04, 1.0), (-0.66, 0, 1.06), (-0.62, -0.05, 1.04), (-0.66, -0.02, 0.98)], 0.018, pink, 8)
        box((0, 0, 1.245), (0.26, 0.05, 0.02), DARK, 0.004)
        cyl((0.02, 0, 1.33), 0.13, 0.025, GILT, 'y', 28, 0.005)
        solid((0.05, 0, 0.8), (1.3, 0.6, 0.95))


# --- Rooms -------------------------------------------------------------------------------------------------------------------

def hall():
    x0, y0, x1, y1 = -18.5, -23.5, 18.5, -5 - IN
    room('hall', x0, y0, x1, y1, H, 'terrazzo:#dccfb2', HALL, ceiling='plaster:#f3e8cd', rail=GILT, skirting='terrazzo:#24443a')
    with into('hall_shell'):
        frame_on_floor(-17.6, -22.4, 17.6, -8.9, 0.42, JADE)
        frame_on_floor(-17.05, -21.85, 17.05, -9.45, 0.07, 'terrazzo:#c99a52')
        for x in (-14.8, -11.1, -7.4, 7.4, 11.1, 14.8):       # a lattice of thin brass, open where the star lies
            slab(x - 0.03, x + 0.03, -21.78, -9.52, 0.003, 'terrazzo:#b98f4c', 1, step=1.2, col=False)
        for y in (-19.1, -15.6, -12.1):
            for a, b in ((-16.98, -3.75), (3.75, 16.98)) if y == -15.6 else ((-16.98, 16.98),):
                slab(a, b, y - 0.03, y + 0.03, 0.003, 'terrazzo:#b98f4c', 1, step=1.2, col=False)
        for x in (-14.8, -11.1, -7.4, 7.4, 11.1, 14.8):
            for y in (-19.1, -15.6, -12.1):
                flat([(x + 0.34, y), (x, y + 0.34), (x - 0.34, y), (x, y - 0.34)], 0.005, JADE)
        cy = -15.6                                          # the star everybody meets on
        ring = lambda r, n=48, t=0.0: [(r * math.cos(math.tau * k / n + t), cy + r * math.sin(math.tau * k / n + t)) for k in range(n)]
        for r, m, z in ((3.7, 'terrazzo:#c99a52', 0.004), (3.62, JADE, 0.006), (2.95, 'terrazzo:#c99a52', 0.008), (2.88, 'terrazzo:#efe5cf', 0.010)):
            flat(ring(r), z, m)
        for k in range(16):
            a, L = math.tau * k / 16, (2.8 if k % 4 == 0 else 2.3 if k % 2 == 0 else 1.6)
            tip, w = (L * math.cos(a), cy + L * math.sin(a)), math.tau / 32
            for s, m in ((-1, 'terrazzo:#b9803a'), (1, 'terrazzo:#7d3f30' if k % 2 == 0 else JADE)):
                q = (0.95 * math.cos(a + s * w * 1.6), cy + 0.95 * math.sin(a + s * w * 1.6))
                p = [(0, cy), tip, q] if s > 0 else [(0, cy), q, tip]
                emit([(*v, 0.012 + (0.002 if k % 2 == 0 else 0) + (0.002 if k % 4 == 0 else 0)) for v in p], [(0, 0, 1)] * 3, [[0, 1, 2]], m)
    with into('hall_ceiling'):
        for y in (-21.0, -17.3, -13.6, -9.9, -6.6):
            box((0, y, H - 0.2), (37, 0.42, 0.4), 'plaster:#ecdcb6', 0.02)
            box((0, y, H - 0.41), (37, 0.2, 0.03), GILT, 0.006)
        for x in (-15.6, -11.0, -6.4, 0, 6.4, 11.0, 15.6):
            box((x, (y0 + y1) / 2, H - 0.16), (0.36, y1 - y0, 0.32), 'plaster:#ecdcb6', 0.02)
        for x in (x0, x1):
            box((x, (y0 + y1) / 2, H - 0.25), (0.24, y1 - y0, 0.5), 'plaster:#e4d1a4', 0.03)
        for y, d in ((y0, 1), (y1, -1)):
            for a, b in (((-18.5, -3.5), (3.5, 18.5)) if d > 0 else ((-18.5, 18.5),)):
                box(((a + b) / 2, y, H - 0.25), (b - a, 0.24, 0.5), 'plaster:#e4d1a4', 0.03)
    with into('hall_lights'):
        for k, (x, y) in enumerate(((-13.3, -19.1), (-4.0, -19.1), (4.0, -19.1), (13.3, -19.1), (-13.3, -11.8), (-3.2, -11.8), (3.2, -11.8), (13.3, -11.8))):
            ring_lamp(x, y, name=f'hall_{k}')
        for x in (-8.7, 8.7):
            for y in (-19.1, -15.4, -11.8, -8.2):
                spot(x, y, H, 50)
        for x in (-13.3, 13.3, -4.5, -1.5, 1.5, 4.5):
            spot(x, -8.2, H, 50)
    with into('hall_big'):
        for x in (-6.4, 6.4):
            for y in (-10.9, -18.6):
                column(x, y)
        for s in (-1, 1):                                   # flat piers with lamps between the tall windows
            for y in (-22.6, -18.25, -14.5, -10.75, -6.3):
                box((s * 18.42, y, (H - 0.5) / 2), (0.2, 0.62, H - 0.5), 'plaster:#f3ead6', 0.02)
                box((s * 18.4, y, 0.5), (0.26, 0.7, 1.0), JADE, 0.015)
                box((s * 18.4, y, H - 0.72), (0.26, 0.72, 0.1), GILT, 0.01)
                for k in range(3):
                    box((s * 18.3, y + (k - 1) * 0.14, H - 1.15), (0.03, 0.05, 0.7 - 0.2 * abs(k - 1)), GILT, 0.004)
                lathe([(0.02, 0), (0.1, 0.12), (0.17, 0.32), (0.155, 0.32), (0.09, 0.14)], 'glow:#ffe9bd', 16, (s * 18.2, y, 2.35))
                lathe([(0, 0), (0.03, 0.02), (0.05, 0.08), (0, 0.1)], GILT, 12, (s * 18.2, y, 2.28))
                light((s * 18.05, y, 2.75), 16, (0.3, 0.3), '#ffe2b0')
        for s, m in ((-1, 'mural0'), (1, 'mural1')):
            framed(m, s * 13.2, y1, 4.32, 6.4, '-y', GILT, 0.09)
        # over the vault: the name, the clock, brass sun rays
        letters('HALYARD BANK', (0, y1 - 0.05, 4.55), 0.62, 0.05, 'glow:#ffd98a', 'truetype/freefont/FreeSerifBold.ttf')
        for k in range(5):
            box((0, y1 - 0.02, 4.1), (6.6 - 0.6 * k, 0.03 + 0.012 * k, 0.12), GILT, 0.005)
        for s in (-1, 1):
            box((s * 3.18, y1 - 0.06, 2.1), (0.34, 0.14, 4.2), JADE, 0.015)
            box((s * 3.18, y1 - 0.14, 2.1), (0.08, 0.03, 4.0), GILT, 0.006)
            for k in range(4):
                box((s * (4.3 + 0.17 * k), y1 - 0.02, 4.62), (0.06, 0.035, 0.9 - 0.18 * k), GILT, 0.005)
        # the clock on the star
        with at(0, -15.6, 0):
            lathe([(0.82, 0), (0.82, 0.12), (0.7, 0.14), (0.7, 0.5), (0.78, 0.52), (0.78, 0.58), (0, 0.58)], JADE, 8)
            lathe([(0.34, 0.58), (0.3, 0.66), (0.12, 0.8), (0.085, 1.0), (0.075, 2.3), (0.12, 2.36), (0.2, 2.5), (0.2, 2.56), (0, 2.56)], GILT, 24)
            for k in range(4):
                with at(0, 0, 0, 90 * k):
                    disc('clock', (0, -0.3, 2.98), 0.36, seg=40, edge=GILT, thick=0.02)
            box((0, 0, 2.98), (0.62, 0.62, 0.82), GILT, 0.05)
            lathe([(0.46, 3.38), (0.46, 3.44), (0.3, 3.5), (0.1, 3.72), (0.03, 3.95), (0, 4.0)], f'gloss:{GREEN}:1', 8)
            solid((0, 0, 1.2), (1.3, 1.3, 2.4))
    with into('hall_things'):
        # the lane to the windows
        for s in (-1, 1):
            rope([(s * 1.1, -12.9), (s * 1.1, -11.6), (s * 1.1, -10.3)])
        rope([(1.1, -10.3), (2.9, -10.3), (4.7, -10.3)])
        with at(-1.1, -13.6, 0):
            cyl((0, 0, 0.7), 0.018, 1.4, GILT, seg=10)
            lathe([(0, 0), (0.18, 0), (0.18, 0.02), (0.03, 0.04)], GILT, 20)
            screen('queue', 0, -0.03, 1.35, 0.5, stand=0)
            solid((0, 0, 0.7), (0.3, 0.2, 1.4))
        for x in (-6.4, 6.4):                                # round seats at the feet of the columns by the doors
            lathe([(0.58, 0.05), (0.9, 0.05), (0.9, 0.34), (0.58, 0.34)], WALNUT, 36, (x, -18.6, 0))
            lathe([(0.5, 0.34), (0.94, 0.34), (0.99, 0.38), (0.98, 0.45), (0.9, 0.48), (0.5, 0.48)], f'cloth:{GREEN}', 36, (x, -18.6, 0))
            lathe([(0.905, 0.1), (0.915, 0.13), (0.905, 0.16)], GILT, 36, (x, -18.6, 0))
            for a in (0, 45):
                with at(x, -18.6, 0, a):
                    solid((0, 0, 0.24), (1.4, 1.4, 0.48))
        for x in (-6.4, 6.4):
            thing('plant', x + math.copysign(0.95, x), -10.7, 0, 5 * x, 1.2)
        with at(-17.9, -14.5, 0, 90):                        # folders to take home
            box((0, 0.1, 0.9), (1.3, 0.1, 1.8), WALNUT, 0.012)
            box((0, 0, 0.05), (1.34, 0.4, 0.1), WALNUT, 0.012)
            for j in range(3):
                box((0, -0.02 + 0.04 * j, 0.5 + 0.42 * j), (1.2, 0.12, 0.03), GILT, 0.004)
                for k in range(5):
                    with at(m=Matrix.Translation((-0.48 + 0.24 * k, -0.01 + 0.04 * j, 0.66 + 0.42 * j)) @ Matrix.Rotation(math.radians(-10), 4, 'X')):
                        box((0, 0.012, 0), (0.19, 0.022, 0.27), 'paper:#fbf8f0', 0)
                        pic(f'offer{(k + j) % 3}', (0, 0, 0), 0.19)
            solid((0, 0.05, 0.9), (1.34, 0.4, 1.8))
        # tables to write at
        for x in (-10.8, 10.8):
            with at(x, -13.9, 0, 90):
                box((0, 0, 1.03), (3.0, 0.95, 0.06), 'gloss:#e9e4d8:1', 0.015)
                box((0, 0, 0.96), (2.9, 0.85, 0.08), WALNUT, 0.01)
                for s in (-1, 1):
                    box((s * 1.1, 0, 0.48), (0.3, 0.6, 0.9), WALNUT, 0.015)
                    box((s * 1.1, 0, 0.05), (0.36, 0.68, 0.1), GILT, 0.01)
                box((0, 0, 1.18), (2.4, 0.03, 0.24), 'glass:#b8cdd2:.18', 0)
                for s in (-1, 1):
                    bankers_lamp(s * 0.75, s * 0.24, 1.06, 90 + 90 * s)
                    for k in range(3):
                        forms(-0.95 + 0.62 * k + 0.1 * s, s * 0.27 if k != (2 if s > 0 else 0) else s * 0.3, 1.06, 180 if s > 0 else 0, count=2 + k)
                    pens(s * 0.25, s * 0.14, 1.06)
                solid((0, 0, 0.53), (3.0, 0.95, 1.06))
        # two places to sit, each on its rug
        for s in (-1, 1):
            x = s * 13.2
            box((x, -19.0, 0.009), (5.4, 3.9, 0.018), f"cloth:{(GREEN, CLAYISH)[s > 0]}", 0.004)
            for q, m in ((0.22, 'cloth:#d9b36a'), (0.4, 'cloth:#efe2c4')):
                slab(x - 2.7 + q, x + 2.7 - q, -20.95 + q, -17.05 - q, 0.0195, m, 1, holes=[(x - 2.7 + q + 0.07, x + 2.7 - q - 0.07, -20.95 + q + 0.07, -17.05 - q - 0.07)], step=2, col=False)
            thing('sofa', x, -17.5, 0.018, 0)
            thing('sofa', x, -20.5, 0.018, 180)
            thing('armchair', x - s * 2.0, -19.0, 0.018, -90 * s)
            box((x, -19.0, 0.42), (1.3, 0.7, 0.04), 'gloss:#e9e4d8:1', 0.012)
            for a in (-1, 1):
                for b in (-1, 1):
                    cyl((x + a * 0.56, -19 + b * 0.27, 0.21), 0.018, 0.4, GILT, seg=10)
            solid((x, -19.0, 0.22), (1.3, 0.7, 0.44))
            for k in range(3):
                with at(x - 0.4 + 0.33 * k, -19.0 + 0.05 * (k % 2), 0.441, 15 - 14 * k):
                    box((0, 0, 0.004), (0.17, 0.24, 0.007), 'paper:#fbf8f0', 0)
                    pic(f'offer{k}', (0, 0, 0.0085), 0.165, face='up')
            for u, v in ((17.6, -22.8), (17.7, -9.4), (9.8, -22.9)):
                thing('plant', s * u, v, 0, 40 * u, 1.5)
        # beside the front doors: cash machines, the pig, offers
        for x in (3.0, 4.0, 5.0):
            cash_machine(x, -23.1, 180)
        big_pig(-4.4, -22.4, 90)
        with at(-9.83, y0, 0):
            framed('offer1', 0, 0, 1.9, 0.9, '+y', GILT)
        framed('offer0', -13.67, y0, 1.9, 0.9, '+y', GILT)
        framed('offer2', 9.83, y0, 1.9, 0.9, '+y', GILT)
        framed('offer0', 13.67, y0, 1.9, 0.9, '+y', GILT)
        for x in (-6.4, 6.4):                               # screens on the columns
            screen('rates', x, -11.33, 1.55, 1.1, stand=0)
        nameplate('s_loans', -8.6, y1, '-y', 2.62, 0.9)
        nameplate('s_meeting', 8.6, y1, '-y', 2.62, 0.95)
        for x in (-2.0, 2.0):
            bin_(x, -23.15, 0.17, 0.6, GILT)
        box((0, -22.3, 0.008), (2.6, 1.9, 0.016), f'cloth:{DEEP}', 0.005)
        camera(x0 + 0.05, -6.0, 3.6, '+x', -40)
        camera(x1 - 0.05, -22.0, 3.6, '-x', -35)
        camera(-3.6, y1, 3.5, '-y', 20)
        extinguisher(-2.7, y0, 0.6, '+y')
        extinguisher(9.55, y1, 0.75, '-y')
        with at(x1 - 1.0, -7.2, 0, -90):                    # somewhere for the guard to lean
            box((0, 0, 0.55), (0.9, 0.5, 1.1), WALNUT, 0.012, col=True)
            box((0, 0, 1.12), (1.0, 0.6, 0.04), GILT, 0.01)
            pic('emblem', (0, -0.2515, 0.62), 0.42)
            folders(0.2, 0, 1.14, 2, 10, 8)
            mug(-0.3, 0.05, 1.14, GREEN)


def tellers():
    y = -8.3
    with into('tellers'):
        box((0, y, 0.52), (12.6, 0.5, 1.04), JADE, 0.01)
        box((0, y - 0.01, 0.06), (12.66, 0.54, 0.12), GILT, 0.008)
        box((0, y - 0.03, 1.07), (12.8, 0.66, 0.06), 'gloss:#e9e4d8:1', 0.015)
        for k in range(26):
            u = -6.1 + 12.2 * k / 25
            box((u, y - 0.265, 0.56), (0.05 if k % 5 else 0.12, 0.035, 0.84), GILT if k % 5 == 0 else WALNUT, 0.008)
        solid((0, y, 0.55), (12.7, 0.62, 1.1))
        for s in (-1, 1):                                   # the short sides
            a, b = (-8.05, -5.08) if s < 0 else (-8.05, -6.78)
            box((s * 6.3, (a + b) / 2, 0.52), (0.14, b - a, 1.04), WALNUT, 0.01, col=True)
            box((s * 6.3, (a + b) / 2, 1.07), (0.24, b - a, 0.06), 'gloss:#e9e4d8:1', 0.012)
        box((6.3, -5.36, 0.52), (0.14, 0.56, 1.04), WALNUT, 0.01, col=True)
        box((6.3, -5.36, 1.07), (0.24, 0.56, 0.06), 'gloss:#e9e4d8:1', 0.012)
        for k in range(6):                                  # brass posts, glass, an opening at every window
            u = -6.0 + 2.4 * k
            box((u, y + 0.08, 1.72), (0.07, 0.07, 1.25), GILT, 0.008)
            lathe([(0, 0), (0.05, 0.02), (0.06, 0.07), (0.03, 0.12), (0, 0.16)], GILT, 14, (u, y + 0.08, 2.34))
            if 0 < k < 5:
                box((u, y - 0.12, 1.42), (0.03, 0.44, 0.64), WALNUT, 0.008)
        box((0, y + 0.08, 2.32), (12.1, 0.06, 0.07), GILT, 0.008)
        for k in range(5):
            u = -4.8 + 2.4 * k
            for s in (-1, 1):
                box((u + s * 0.78, y + 0.08, 1.7), (0.72, 0.01, 1.2), 'glass:#b8cdd2:.10', 0)
            box((u, y + 0.08, 1.87), (0.84, 0.01, 0.86), 'glass:#b8cdd2:.10', 0)
            tube([(u - 0.42, y + 0.08, 1.1), (u - 0.42, y + 0.08, 1.4), (u + 0.42, y + 0.08, 1.4), (u + 0.42, y + 0.08, 1.1)], 0.014, GILT, 8)
            with at(u, y + 0.03, 2.5):
                cyl((0, 0.02, 0), 0.19, 0.03, GILT, 'y', 28)
                disc(f't{k}', (0, 0, 0), 0.165, seg=28, edge=None, thick=0.002)
            solid((u, y + 0.08, 1.7), (2.4, 0.06, 1.2))
    with into('teller_things'):
        for k in range(5):
            u = -4.8 + 2.4 * k
            box((u, y + 0.62, 0.74), (2.3, 0.7, 0.04), WALNUT, 0.008)
            solid((u, y + 0.62, 0.38), (2.3, 0.7, 0.76))
            for s in (-1, 1):
                box((u + s * 0.95, y + 0.62, 0.37), (0.4, 0.6, 0.7), 'steel:#4d6a60:1', 0.006)
                for j in range(3):
                    box((u + s * 0.95, y + 0.93, 0.16 + 0.22 * j), (0.36, 0.015, 0.2), 'steel:#5a7a6e:1', 0.004)
                    box((u + s * 0.95, y + 0.945, 0.2 + 0.22 * j), (0.12, 0.016, 0.014), GILT, 0.003)
            with at(u - 0.5, y + 0.55, 0.76, 160):
                screen('till', 0, 0, 0, 0.46, tilt=-4)
            thing('keyboard', u - 0.45, y + 0.82, 0.76, 172)
            with at(u + 0.45, y + 0.62, 0.76, 180):         # a machine that counts notes
                box((0, 0, 0.1), (0.3, 0.26, 0.2), 'smooth:#cfd6d2:1', 0.015)
                box((0, -0.08, 0.21), (0.24, 0.14, 0.05), DARK, 0.008, rot=(20, 0, 0))
                box((0.07, -0.132, 0.12), (0.1, 0.004, 0.05), 'glow:#8fe0b0', 0)
                box((0, 0.02, 0.235), (0.16, 0.05, 0.04), 'paper:#c3cfa8', 0)
            for j in range(3):
                cash(u + 0.8 + 0.18 * (j % 2), y + 0.5 + 0.09 * j, 0.76, 2 + (k + j) % 4, 4)
            forms(u + 0.05, y + 0.7, 0.76, 180, count=2 + k % 3)
            pens(u - 0.12, y + 0.45, 0.76)
            thing('office-chair', u - 0.3, y + 1.42, 0, 15 * (k % 3) - 12)
            if k % 2 == 0:
                bankers_lamp(u + 0.62, y - 0.1, 1.1)
            forms(u - 0.6, y - 0.14, 1.1, 5, f'offer{k % 3}', 4)
        for x in (-5.2, -4.0, 4.0, 5.2):                     # low cupboards against the back wall
            counter(x, -5 - IN - 0.22, 0, 1.15, 0.42, '#4d6a60', None, 0.9, WALNUT)
        framed('head0', -4.6, -5 - IN, 1.75, 0.62, '-y', GILT)
        framed('head1', -5.5, -5 - IN, 1.75, 0.62, '-y', GILT)
        framed('head2', 4.6, -5 - IN, 1.75, 0.62, '-y', GILT)
        framed('rota', 5.5, -5 - IN, 1.7, 0.7, '-y')
        folders(-5.3, -5.32, 0.935, 6, 8, 2)
        folders(3.9, -5.32, 0.935, 4, -8, 5)
        thing('telephone', 5.2, -5.3, 0.935, 0)
        bin_(-5.85, -6.6)
        bin_(2.4, -5.35)


def antechamber():
    x0, y0, x1, y1 = -7 + IN, -5 + IN, 7 - IN, 1.15
    opening('y', y1, -RING, RING, 0, MID + RING)
    opening('y', 1.85, -RING, RING, 0, MID + RING)
    room('antechamber', x0, y0, x1, y1, LOW, 'terrazzo:#d8cbb0', [(1.05, 'terrazzo:#3f6a5a'), (LOW, 'plaster:#e6d8b8')], ceiling='plaster:#f0e4c8', rail=GILT, skirting='terrazzo:#24443a')
    panels(LOW, 'antechamber', (-4.6, 0, 4.6), (-3.2, -0.6), 0, 80, ((-4.6, -0.6), (4.6, -0.6)))
    with into('vault_front'):
        grille(-3, -0.62, 0, 4.0, -5)
        grille(0.62, 3, 0, 4.0, -5)
        grille(-0.62, 0.62, 2.36, 4.0, -5)
        for k in range(3):                                   # a brass fan over the gate
            tube([(0.28 * (k + 1) * math.cos(a), -5.03, 2.42 + 0.42 * (k + 1) * math.sin(a)) for a in np.linspace(0, math.pi, 15)], 0.014, GILT, 6)
        # steel front of the vault, a heavy ring round the doorway
        y = y1
        n = 48
        for z_, look in ((y - 0.02, -1), (1.86, 1)):
            P, N, F = [], [], []
            for k in range(n + 1):
                a = math.tau * k / n
                c, s = math.cos(a), math.sin(a)
                m = 1 / max(abs(c), abs(s))
                P += [(RING * c, z_, MID + RING * s), (2.45 * c * m, z_, max(0.0, MID + (2.3 if look < 0 else 1.8) * s * m))]
                N += [(0, look, 0)] * 2
            for k in range(n):
                F.append([2 * k, 2 * k + 1, 2 * k + 3, 2 * k + 2][::-look])
            emit(P, N, F, STEELY if look < 0 else 'steel:#8d989d:1')
        for s in (-1, 1):
            box((s * 2.45, y - 0.03, 1.83), (0.1, 0.06, 3.66), GILT, 0.01)
            box((s * 1.75, 1.5, 1.4), (0.6, 0.7, 2.8), BLUED, 0)
            solid((s * 1.75, 1.5, 1.4), (1.1, 0.7, 2.8))
        box((0, y - 0.03, 3.66), (5.0, 0.06, 0.1), GILT, 0.01)
        lathe([(RING, -0.3), (RING + 0.22, -0.3), (RING + 0.3, -0.22), (RING + 0.3, 0.02)][::-1], BLUED, 56, (0, y, MID), 'y')
        lathe([(RING, -0.32), (RING, 0.78)], STEELY, 56, (0, y, MID), 'y')
        lathe([(RING + 0.04, 0.72), (RING + 0.3, 0.72)], STEELY, 56, (0, y, MID), 'y')
        for k in range(28):
            a = math.tau * k / 28
            if math.sin(a) > -0.9:
                cyl((1.62 * math.cos(a), y - 0.31, MID + 1.62 * math.sin(a)), 0.035, 0.04, STEEL, 'y', 10)
        box((0, 1.5, 0.004), (2.5, 1.35, 0.02), 'steel:#7b868b:1', 0.004)
        solid((0, 1.5, -0.06), (2.2, 0.9, 0.12))
        letters('VAULT', (0, y - 0.05, 3.25), 0.42, 0.04, GILT, 'truetype/freefont/FreeSerifBold.ttf')
    with into('antechamber_shell'):
        frame_on_floor(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5, 0.3, JADE)
    with into('antechamber_things'):
        for s in (-1, 1):
            spot(s * 1.6, 0.0, LOW, 40)
        with at(2.95, y1, 1.35, 0):                          # the lock with its time clock
            box((0, -0.03, 0), (0.3, 0.06, 0.42), DARK, 0.01)
            box((0, -0.062, 0.12), (0.22, 0.004, 0.09), 'glow:#ff6a50', 0)
            for k in range(12):
                box((-0.07 + 0.07 * (k % 3), -0.063, 0.02 - 0.05 * (k // 3)), (0.05, 0.008, 0.036), 'smooth:#d8dcde:1', 0.002)
        framed('danger', 4.0, y1, 1.7, 0.6, '-y', GILT)
        workdesk(4.7, -3.6, 0, 31, 'cctv', 1.6, WALNUT)       # the guard at the gate
        for s in (-1, 1):
            nameplate('s_loans' if s < 0 else 's_meeting', s * 6.92, -1.8, '+x' if s < 0 else '-x', 2.62, 0.8)
        thing('sofa', -5.0, 0.6, 0, 0)
        thing('plant', -6.4, -4.4, 0, 0, 1.3)
        thing('plant', 6.4, 0.6, 0, 0, 1.3)
        framed('head0', -5.0, y1, 1.9, 0.7, '-y', GILT)
        thing('wall-clock', 5.4, y1 - 0.02, 2.6, 0, 1.2)
        camera(-6.85, -4.3, 3.3, '+x', 30)
        camera(3.4, y1, 3.3, '-y', -20)
        trolley(-4.9, -3.9, 0)
        for k in range(3):
            sack(-5.15 + 0.27 * k, -3.9, 0.835, 20 * k - 20, 0.62)


def vault():
    x0, y0, x1, y1 = -7 + IN, 1.85, 7 - IN, 13.5
    room('vault', x0, y0, x1, y1, SAFE, 'terrazzo:#9aa3a4', [(SAFE, 'steel:#8d989d:1')], ceiling='steel:#a9b2b6:1', rail=None, skirting=BLUED)
    panels(SAFE, 'vault', (-3.2, 0, 3.2), (3.4, 6.2, 9.6, 12.2), 0, 64, ((0, 3.4), (0, 6.2), (-3.2, 12.2), (3.2, 12.2)))
    with into('vault_cage'):
        grille(x0, -0.56, 0, SAFE, 8.2, 0.14, BLUED)
        grille(0.56, x1, 0, SAFE, 8.2, 0.14, BLUED)
        grille(-0.56, 0.56, 2.36, SAFE, 8.2, 0.14, BLUED)
    with into('vault_things'):
        deposit(x0, 2.0, 8.0, '+x', 1)
        deposit(x1, 2.0, 8.0, '-x', 2)
        # a table to open boxes on
        for x in (-2.7, 2.7):
            box((x, 5.6, 0.78), (1.1, 2.4, 0.05), 'gloss:#e9e4d8:1', 0.012)
            for s in (-1, 1):
                box((x, 5.6 + s * 0.9, 0.38), (0.8, 0.1, 0.76), GILT, 0.01)
            solid((x, 5.6, 0.4), (1.1, 2.4, 0.8))
            for k in range(2):
                with at(x + 0.1, 5.0 + 1.1 * k, 0.805, 80 + 24 * k):     # a deposit box with its lid up
                    box((0, 0, 0.05), (0.26, 0.5, 0.1), STEELY, 0.004)
                    box((0, 0, 0.101), (0.23, 0.46, 0.003), f'cloth:{GREEN}', 0)
                    box((0, 0.25, 0.23), (0.26, 0.012, 0.26), STEELY, 0.003, rot=(-14, 0, 0))
                    if k == 0:
                        cash(0, -0.1, 0.103, 3, 0)
                        cash(0, 0.06, 0.103, 2, 0)
                    else:
                        for j in range(3):
                            lathe([(0.02, 0), (0.028, 0.006), (0.02, 0.012), (0.014, 0.006), (0.02, 0)], GILT, 14, (-0.05 + 0.05 * j, -0.1 + 0.1 * j, 0.104))
                        lathe([(0, 0), (0.016, 0.014), (0.01, 0.022), (0, 0.022)], 'gloss:#8fd0e8:1', 8, (0.03, -0.05, 0.104))
            bankers_lamp(x - 0.3, 5.6, 0.805, 90)
            thing('office-chair', x + math.copysign(1.0, -x), 5.5, 0, 100 if x > 0 else -80)
        # behind the bars: gold on pallets, notes on shelves
        for j, x in enumerate((-1.35, 1.35)):
            for k in range(3):
                box((x, 11.25 + 0.3 * (k - 1), 0.05), (1.1, 0.1, 0.1), WALNUT, 0.004)
            box((x, 11.25, 0.115), (1.15, 0.8, 0.03), WALNUT, 0.004)
            for q in range(3):
                bullion(x, 10.98 + 0.27 * q, 0.13, 11, 7 if (q + j) % 2 else 6)
            solid((x, 11.25, 0.25), (1.15, 0.85, 0.5))
        bullion(-1.1, 11.0, 0.396, 4, 3)
        for x in (-4.3, 4.3):                                # notes by the pallet
            for k in range(3):
                box((x, 11.0 + 0.3 * (k - 1), 0.05), (1.1, 0.1, 0.1), WALNUT, 0.004)
            box((x, 11.0, 0.115), (1.15, 0.8, 0.03), WALNUT, 0.004)
            for i in range(6):
                for q in range(8):
                    n = 11 - (i * 3 + q * 5) % 4 if x < 0 else 7 + (i + q) % 2
                    if i in (0, 5) or q in (0, 7):
                        cash(x - 0.42 + 0.168 * i, 10.73 + 0.077 * q, 0.13, n, 0, ('#c9a64e', '#a13b38')[(i + q) % 2])
                    else:
                        cash(x - 0.42 + 0.168 * i, 10.73 + 0.077 * q, 0.13 + (n - 1) * 0.03, 1)
            solid((x, 11.0, 0.3), (1.15, 0.8, 0.6))
        for k, x in enumerate((-5.4, -3.6, 3.6, 5.4)):
            for j, z in enumerate(shelf(x, y1 - 0.27, 0, 1.7, 0.48, 2.3, 5, STEELY)[:-1]):
                for i in range(6):
                    if (i * 3 + j * 5 + k) % 7 == 0:
                        continue
                    for q in range(2):
                        cash(x - 0.68 + 0.27 * i, y1 - 0.36 + 0.13 * q, z, 3 + (i * j + k + q) % 6, 3 * ((i + q) % 3) - 3, ('#c9a64e', '#a13b38', '#2f6f78')[(j + k) % 3])
        for y in (9.6, 10.9):
            safe(x0 + 0.4, y, 90, 0.9, 1.5 if y < 10 else 1.1)
            safe(x1 - 0.4, y, -90, 0.9, 1.1 if y < 10 else 1.5, c='#4a3a34')
        trolley(3.0, 9.4, 8)
        for i in range(4):
            for q in range(3):
                cash(2.68 + 0.21 * i, 9.22 + 0.15 * q, 0.835, 3 + (i + q * 2) % 4, 8)
        trolley(-3.0, 9.5, -12)
        for k in range(3):
            sack(-3.28 + 0.28 * k, 9.5, 0.835, 20 * k, 0.62)
        for k, (x, y) in enumerate(((-4.6, 8.8), (-5.1, 9.1), (-4.9, 8.6))):
            sack(x, y, 0, 40 * k, 0.9)
        camera(0, y1, 2.75, '-y')
        camera(-6.4, y0, 2.9, '+y', 30)
        framed('danger', 2.6, y0, 1.7, 0.5, '+y')


def loans():
    x0, y0, x1, y1 = -18.5, -5 + IN, -7 - IN, 2 - IN
    room('loans', x0, y0, x1, y1, LOW, 'carpet:#6f8078', OFFICE, ceiling='ceiling:#f4f2ea', rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'loans', (-16.6, -13.4, -10.0), (-3.0, 0.1), 0, 84, ((-16.6, -1.4), (-10.0, -1.4)))
    with into('loans_things'):
        for k, x in enumerate((-16.4, -12.9)):
            with at(x, -1.6, 0, 180):
                workdesk(0, 0, 0, 41 + k, ('records', 'till')[k], 1.8, WALNUT, visitor=True)
            bankers_lamp(x + 0.6, -1.75, 0.753)
        low_screen(-14.65, -2.6, -14.65, 0.6)
        for x in (-17.6, -16.6, -15.6):
            thing('filing-cabinet', x, y1 - 0.36, 0, 0)
        framed('offer0', -14.6, y1, 1.95, 0.75, '-y', GILT)
        framed('offer2', -13.6, y1, 1.95, 0.75, '-y', GILT)
        framed('mural1', x0, -1.6, 2.6, 2.8, '+x', GILT)
        nameplate('s_manager', -12.0, y1, '-y', 2.62, 0.85)
        nameplate('s_staff', x1, -1.8, '-x', 2.62, 0.75)
        thing('sofa', -9.3, y1 - 0.55, 0, 0)
        framed('head2', -9.3, y1, 2.0, 0.62, '-y', GILT)
        thing('plant', -7.7, 1.3, 0, 0, 1.4)
        thing('plant', -18.0, -4.4, 0, 0, 1.4)
        cooler(-7.35, -3.6, -90)
        thing('wall-clock', -10.7, y1 - 0.02, 2.75, 0, 1.2)
        bin_(-14.3, -4.6)


def manager():
    x0, y0, x1, y1 = -18.5, 2 + IN, -7 - IN, 13.5
    room('manager', x0, y0, x1, y1, LOW, 'wood:#b98a5c', [(1.5, WALNUT), (LOW, 'plaster:#3f6256')], ceiling='plaster:#f3e8cd', rail=GILT, skirting=DARKWOOD)
    with into('manager_lights'):
        for x in (-16.4, -13.8, -11.2, -8.6):
            for y in (3.8, 6.4, 9.0, 11.6):
                spot(x, y, LOW, 62)
        for k, y in enumerate((5.0, 10.4)):
            lamp(f'manager_{k}', (-12.8, y, LOW - 0.3), '#ffe6c0', 8, 0.55, 0)
    with into('manager_things'):
        for a, b, c, d in ((x0, x1, y0, 1), (x0, x1, y1, -1)):    # raised panels in the wood
            for k in range(9):
                u = a + (b - a) * (k + 0.5) / 9
                if d > 0 and -13 < u < -11:
                    continue
                box((u, c + d * 0.012, 0.82), (1.02, 0.024, 1.0), DARKWOOD, 0.008)
        box((-12.8, 9.6, 0.009), (6.2, 4.4, 0.018), f'cloth:{CLAYISH}', 0.004)
        slab(-15.6, -10.0, 7.7, 11.5, 0.0195, 'cloth:#d9b36a', 1, holes=[(-15.52, -10.08, 7.78, 11.42)], step=2, col=False)
        with at(-12.8, 10.4, 0, 180):                          # the big desk
            box((0, 0, 0.76), (2.6, 1.15, 0.05), WALNUT, 0.012)
            box((0, 0, 0.787), (1.9, 0.8, 0.004), f'cloth:{GREEN}', 0)
            for s in (-1, 1):
                box((s * 0.95, 0, 0.37), (0.6, 1.0, 0.74), WALNUT, 0.012)
                for j in range(3):
                    box((s * 0.95, -0.506, 0.15 + 0.23 * j), (0.52, 0.018, 0.2), DARKWOOD, 0.005)
                    cyl((s * 0.95, -0.525, 0.15 + 0.23 * j), 0.016, 0.025, GILT, 'y', 10)
            box((0, 0.42, 0.45), (1.4, 0.04, 0.6), WALNUT, 0.006)
            with at(0, 0.445, 0.45):
                with at(0, 0, 0, 180):
                    disc('emblem', (0, -0.004, 0), 0.2, seg=30, edge=GILT, thick=0.006)
            solid((0, 0, 0.4), (2.6, 1.15, 0.8))
            with at(-0.55, 0.15, 0.789, 14):
                screen('records', 0, 0, 0, 0.56, tilt=-4)
            thing('keyboard', -0.45, -0.25, 0.789, 6)
            thing('telephone', 0.75, 0.2, 0.789, -10)
            bankers_lamp(0.35, 0.3, 0.789)
            folders(0.95, -0.2, 0.789, 5, 8, 9)
            pens(0.1, 0.3, 0.789)
            mug(-1.1, -0.1, 0.789, GREEN)
            forms(0.25, -0.25, 0.789, 4, 'note0', 2)
            thing('office-chair', 0, -1.05, 0, 172, 1.08)
        for s in (-1, 1):
            thing('armchair', -12.8 + s * 0.85, 8.4, 0.018, 180 - s * 14)
        # books from wall to wall behind the desk, with a safe where the picture swings out
        for x in (-16.9, -8.9):
            books(x, y1, 2.6, 3.0)
        framed('mural0', -12.9, y1, 2.55, 3.4, '-y', GILT, 0.07)
        with at(-7 - IN, 9.4, 1.62, FACE['-x']):               # the wall safe, its picture swung aside
            box((0, -0.03, 0), (0.62, 0.06, 0.52), BLUED, 0.01)
            box((0, -0.065, 0), (0.52, 0.03, 0.42), STEELY, 0.008)
            cyl((0.1, -0.095, 0.05), 0.055, 0.04, DARK, 'y', 24, 0.005)
            tube([(-0.12, -0.08, -0.02), (-0.12, -0.13, -0.02), (-0.12, -0.13, -0.12)], 0.012, GILT, 8)
            with at(-0.42, 0, 0, -68):
                framed('mural1', -0.62, 0, 0, 1.2, '-y', GILT)
        # a table for four by the windows
        with at(-16.4, 5.0, 0):
            lathe([(0, 0.72), (0.72, 0.72), (0.74, 0.74), (0.74, 0.76), (0.72, 0.775), (0, 0.775)], WALNUT, 40)
            lathe([(0.36, 0), (0.36, 0.03), (0.08, 0.08), (0.06, 0.4), (0.12, 0.72)], GILT, 24)
            solid((0, 0, 0.39), (1.15, 1.15, 0.78))
            for k in range(4):
                a = math.radians(45 + 90 * k)
                thing('waiting-chair', 1.12 * math.cos(a), 1.12 * math.sin(a), 0, 45 + 90 * k + 90 + 180)
            for k in range(2):
                mug(0.3 - 0.6 * k, 0.2 * (1 - 2 * k), 0.775, ('#f2efe6', GREEN)[k])
            forms(0, 0.05, 0.775, 20, 'form', 4)
        # a small bar and a globe
        counter(-7 - IN - 0.24, 5.0, -90, 1.9, 0.45, '#6d4326', None, 0.9, 'gloss:#e9e4d8:1')
        for k in range(5):
            lathe([(0, 0), (0.038, 0), (0.04, 0.02), (0.04, 0.16), (0.014, 0.21), (0.014, 0.28), (0, 0.28)], f"gloss:{('#7a3a1c', '#2f5a3a', '#c98a2a', '#4a1f22', '#d8e0dc')[k]}:1", 14, (-7.25, 4.35 + 0.13 * k, 0.935))
        for k in range(4):
            lathe([(0, 0.004), (0.03, 0.004), (0.036, 0.09), (0.033, 0.09), (0.028, 0.01), (0, 0.01)], 'glass:#dce8ea:.35', 12, (-7.4, 5.2 + 0.11 * k, 0.932))
        framed('head1', -7 - IN, 5.0, 1.95, 0.62, '-x', GILT)
        with at(-9.0, 3.2, 0):
            lathe([(0.26, 0), (0.24, 0.03), (0.04, 0.08), (0.035, 0.5), (0.06, 0.55), (0, 0.56)], WALNUT, 20)
            lathe([(0.3 * math.cos(t), 0.88 + 0.3 * math.sin(t)) for t in np.linspace(-math.pi / 2, math.pi / 2, 15)], 'gloss:#3f7f8c:1', 28)
            tube([(0.34 * math.cos(t), 0, 0.88 + 0.34 * math.sin(t)) for t in np.linspace(-1.5, 1.5, 15)], 0.012, GILT, 6)
            for a, h, w in ((0.3, 0.3, 0.5), (1.6, 0.1, 0.4), (2.7, 0.5, 0.6), (3.9, -0.2, 0.5), (5.2, 0.3, 0.45)):
                P = [(0.303 * math.cos(h + dh) * math.cos(a + da), 0.303 * math.cos(h + dh) * math.sin(a + da), 0.88 + 0.303 * math.sin(h + dh)) for da, dh in ((-w / 2, -0.18), (0, -0.34), (w / 2, -0.12), (w / 2.4, 0.2), (0, 0.32), (-w / 2.2, 0.16))]
                emit(P, [tuple((Vector(p) - Vector((0, 0, 0.88))).normalized()) for p in P], [[0, 1, 2, 3, 4, 5]], 'gloss:#c9a86a:1', round=True)
            solid((0, 0, 0.6), (0.6, 0.6, 1.2))
        thing('sofa', -17.8, 11.4, 0, 90)
        thing('plant', -18.0, 13.0, 0, 0, 1.4)
        thing('plant', -7.7, 12.9, 0, 0, 1.4)
        thing('plant', -18.0, 2.7, 0, 0, 1.4)
        framed('offer1', -15.0, y0, 2.3, 0.75, '+y', GILT)
        thing('wall-clock', -9.8, y0 + 0.02, 2.6, 180, 1.2)


def books(x, y, wide, high):
    """A bookcase with its back on the wall at y, looking to -y."""
    r = random.Random(int(x * 10))
    with at(x, y - 0.18, 0):
        box((0, 0.165, high / 2), (wide, 0.02, high), DARKWOOD, 0)
        for s in (-1, 1):
            box((s * wide / 2, 0, high / 2), (0.05, 0.36, high), WALNUT, 0.008)
        box((0, 0, high), (wide + 0.12, 0.42, 0.07), WALNUT, 0.012)
        box((0, 0, 0.05), (wide, 0.36, 0.1), WALNUT, 0.006)
        rows = 7
        for j in range(rows):
            z = 0.1 + (high - 0.15) * j / rows
            box((0, 0, z), (wide, 0.34, 0.025), WALNUT, 0.004)
            u = -wide / 2 + 0.05
            while u < wide / 2 - 0.09:
                t, h = r.uniform(0.025, 0.06), r.uniform(0.24, 0.34)
                if r.random() < 0.06:
                    u += 0.16
                    continue
                c = r.choice(('#6b2a26', '#1f4a3e', '#2a3a5a', '#8a5a2a', '#4a3040', '#b08a4a', '#35343c'))
                box((u + t / 2, -0.02 + r.uniform(-0.01, 0.01), z + 0.013 + h / 2), (t - 0.002, 0.22, h), f'card:{c}', 0)
                if r.random() < 0.4:
                    box((u + t / 2, -0.133, z + 0.013 + h * 0.8), (t - 0.002, 0.004, 0.012), GILT, 0)
                u += t
        solid((0, 0, high / 2), (wide, 0.38, high))


def meeting():
    x0, y0, x1, y1 = 7 + IN, -5 + IN, 18.5, 2 - IN
    room('meeting', x0, y0, x1, y1, LOW, 'carpet:#8a6a58', OFFICE, ceiling='ceiling:#f4f2ea', rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'meeting', (9.4, 12.8, 16.2), (-3.0, 0.1), 0, 84, ((9.4, -1.4), (16.2, -1.4)))
    with into('meeting_things'):
        with at(13.0, -2.0, 0):
            n, L, B = 40, 2.1, 0.75
            out = [(L * math.copysign(abs(math.cos(t)) ** 0.55, math.cos(t)), B * math.copysign(abs(math.sin(t)) ** 0.7, math.sin(t))) for t in np.linspace(0, math.tau, n, endpoint=False)]
            flat(out, 0.765, WALNUT)
            emit([(a, b, z) for z in (0.715, 0.765) for a, b in out], [(a / L, b / B, 0) for a, b in out] * 2, [[k, (k + 1) % n, n + (k + 1) % n, n + k] for k in range(n)], GILT, round=True)
            for s in (-1, 1):
                box((s * 1.1, 0, 0.36), (0.14, 0.7, 0.72), WALNUT, 0.012)
            solid((0, 0, 0.38), (3.9, 1.3, 0.77))
            for k in range(3):
                for s in (-1, 1):
                    thing('office-chair', -1.2 + 1.2 * k, s * 1.15, 0, (0 if s > 0 else 180) + 8 * (k - 1))
                    forms(-1.2 + 1.2 * k, s * 0.42, 0.766, 0 if s < 0 else 180, ('records', 'form', 'note1')[k], 2)
            lathe([(0, 0), (0.07, 0), (0.09, 0.06), (0.05, 0.2), (0.055, 0.24), (0.05, 0.24), (0.045, 0.2), (0, 0.02)], 'glass:#dce8ea:.4', 16, (0, 0, 0.766))
            for k in range(3):
                mug(-0.7 + 0.8 * k, 0.1 * (-1) ** k, 0.766, ('#f2efe6', GREEN, '#f2efe6')[k])
            thing('telephone', 0.5, -0.05, 0.766, 90)
        screen('records', x1 - 0.03, -1.6, 1.35, 2.0, '-x', 0)
        framed('mural0', 11.0, y1, 2.55, 3.0, '-y', GILT)
        counter(11.0, y1 - 0.24, 0, 3.0, 0.46, '#6d4326', None, 0.86, 'gloss:#e9e4d8:1')
        for k in range(5):
            cup = 10.2 + 0.14 * k
            mug(cup, y1 - 0.25, 0.894, '#f2efe6')
        lathe([(0, 0), (0.08, 0), (0.085, 0.02), (0.085, 0.2), (0.05, 0.27), (0.03, 0.28), (0, 0.29)], STEEL, 18, (11.4, y1 - 0.26, 0.894))
        thing('croissant', 11.8, y1 - 0.22, 0.91, 20)
        thing('croissant', 11.95, y1 - 0.3, 0.91, -30)
        box((11.88, y1 - 0.26, 0.9), (0.36, 0.26, 0.012), STEEL, 0.004)
        nameplate('s_staff', 15.4, y1, '-y', 2.62, 0.85)
        nameplate('s_staff', x0, -1.8, '+x', 2.62, 0.75)
        thing('plant', 17.9, 1.3, 0, 0, 1.4)
        thing('plant', 17.9, -4.4, 0, 0, 1.4)
        thing('plant', 7.7, 1.3, 0, 0, 1.4)
        thing('wall-clock', 13.6, y1 - 0.02, 2.7, 0, 1.2)
        framed('head1', x0, 0.4, 1.9, 0.6, '+x', GILT)


def security():
    x0, y0, x1, y1 = 7 + IN, 2 + IN, 11.5 - IN, 7.4 - IN
    room('security', x0, y0, x1, y1, 3.2, 'concrete:#7d8482', [(1.05, 'plaster:#54645e'), (3.2, 'plaster:#c9cfc8')], ceiling='ceiling:#e4e6e0', rail=IRON)
    panels(3.2, 'security', (9.2,), (3.6, 5.9), 0, 40, ((9.2, 4.6),))
    with into('security_things'):
        with at(x0, 4.7, 0, 90):                               # a wall of pictures over a long desk
            for i in range(3):
                for j in range(2):
                    screen('cctv' if (i + j) % 2 == 0 else ('queue', 'records', 'rates')[i], -1.25 + 1.25 * i, -0.06, 1.25 + 0.76 * j, 1.14, stand=0)
            box((0, -0.45, 0.74), (4.0, 0.8, 0.04), 'smooth:#3a4440:1', 0.008)
            for s in (-1, 0, 1):
                box((s * 1.9, -0.45, 0.36), (0.06, 0.7, 0.72), IRON, 0.006)
            solid((0, -0.45, 0.38), (4.0, 0.8, 0.76))
            for s in (-1, 1):
                thing('keyboard', s * 0.9, -0.62, 0.76, 0)
                thing('office-chair', s * 0.9, -1.35, 0, 180 + 14 * s)
            thing('telephone', 0, -0.45, 0.76, 0)
            mug(-0.4, -0.6, 0.76, '#c22f28')
            mug(1.5, -0.4, 0.76)
            with at(0.3, -0.62, 0.76):                         # the alarm button under its lid
                box((0, 0, 0.025), (0.14, 0.14, 0.05), 'smooth:#e0b526:1', 0.006)
                cyl((0, 0, 0.065), 0.04, 0.035, 'gloss:#c1201c:1', seg=20)
        safe(8.0, y1 - 0.4, 0, 0.7, 1.0, 0.6, '#35343c')
        lockers(9.6, y1 - 0.26, 3, 0, 0.38, 1.9, 0.48, '#4d6a60')
        framed('rota', 9.6, y0, 1.7, 0.8, '+y')
        framed('danger', 8.4, y0, 1.7, 0.55, '+y')
        extinguisher(x1, 6.3, 0.7, '-x')


def archive():
    x0, y0, x1, y1 = 7 + IN, 7.4 + IN, 11.5 - IN, 13.5
    room('archive', x0, y0, x1, y1, 3.2, 'concrete:#8f8f86', [(3.2, 'plaster:#dcd8c8')], ceiling='ceiling:#e4e6e0')
    panels(3.2, 'archive', (9.2,), (8.8, 11.8), 90, 40, ((9.2, 10.4),))
    with into('archive_things'):
        for k, y in enumerate((8.5, 9.75, 11.0)):
            r = random.Random(k)
            zs = shelf(x0 + 0.25, y, 90, 1.2, 0.45, 2.4, 6, 'steel:#7d8a84:1')
            for j, z in enumerate(zs[:-1]):
                for i in range(9):
                    c = ('#1f5a4b', '#7a3a2c', '#c9a64e', '#35506a')[(j + k) % 4]
                    if r.random() < 0.9:
                        with at(x0 + 0.25, y - 0.5 + 0.12 * i, z, 90):
                            box((0, 0, 0.16), (0.075, 0.28, 0.32), f'card:{c}', 0)
                            box((0, -0.141, 0.2), (0.05, 0.002, 0.1), 'paper:#fbf8f0', 0)
        for k in range(4):
            thing('filing-cabinet', x0 + 0.4 + 0.5 * k, y1 - 0.36, 0, 0)
        for k in range(2):                                      # racks that blink
            with at(x1 - 0.42, 8.15 + 0.75 * k, 0, -90):
                box((0, 0, 1.0), (0.65, 0.75, 2.0), DARK, 0.012, col=True)
                for j in range(11):
                    box((0, -0.38, 0.18 + 0.165 * j), (0.56, 0.02, 0.14), 'smooth:#2b3034:1', 0.004)
                    for i in range(4):
                        box((-0.2 + 0.05 * i, -0.392, 0.18 + 0.165 * j), (0.016, 0.004, 0.012), ('glow:#5fe08a', 'glow:#5fe08a', 'glow:#ffb040', 'glow:#58a8ff')[(i * 3 + j * k + j) % 4], 0)
        thing('cardboard-box', 10.6, 13.0, 0, 8)
        thing('cardboard-box', 10.6, 13.0, 0.31, -6, 0.9)
        thing('cardboard-box', 10.0, 12.95, 0, 4)


def staff():
    x0, y0, x1, y1 = 11.5 + IN, 2 + IN, 18.5, 13.5
    room('staff', x0, y0, x1, y1, LOW, 'tile:#d8cdb4', OFFICE, ceiling='ceiling:#f4f2ea', rail=WALNUT, skirting=DARKWOOD)
    panels(LOW, 'staff', (13.4, 16.6), (3.8, 7.0, 10.2, 12.6), 0, 76, ((15, 3.8), (15, 7.0), (15, 11.4)))
    with into('staff_things'):
        counter(17.35, y0 + 0.31, 180, 2.2, 0.6, '#3f7a68', 0.45, uppers=True)
        with at(18.1, y0 + 0.3, 0.894, 180):
            box((0, 0, 0.16), (0.28, 0.36, 0.32), 'gloss:#22262a:1', 0.02)
            box((0, -0.185, 0.24), (0.2, 0.006, 0.05), 'glow:#ffd27a', 0)
            lathe([(0, 0), (0.05, 0), (0.06, 0.05), (0.045, 0.11), (0.05, 0.12)], 'glass:#3a2a20:.7', 14, (0, -0.12, 0.02))
        for k in range(3):
            mug(17.7 - 0.13 * k, y0 + 0.4, 0.894, ('#f2efe6', GREEN, '#d9b36a')[k])
        thing('table', 16.6, 7.0, 0, 90)
        for s in (-1, 1):
            for t in (-1, 1):
                thing('waiting-chair-teal', 16.6 + 0.78 * s, 7.0 + 0.36 * t, 0, 90 * s)
        thing('table', 16.6, 9.6, 0, 90)
        for s in (-1, 1):
            thing('waiting-chair-teal', 16.6 + 0.8 * s, 9.6 + 0.2 * s, 0, 90 * s + 8)
        thing('papers', 16.6, 9.5, 0.76, 70)
        mug(16.5, 6.7, 0.75, GREEN)
        thing('croissant', 16.75, 7.25, 0.76, 40)
        thing('vending-machine', x0 + 0.44, 7.4, 0, 90)
        lockers(x0 + 0.26, 9.0, 4, 90, 0.38, 1.9, 0.48, '#4d6a60')
        bench(12.9, 9.0, -90, 1.6, WALNUT, back=False)
        board(x0, 6.0, 1.75, 1.5, 1.0, '+x')
        pinned(['note0', 'rota', 'note1', 'offer1', 'note2'], x0, 6.0, 1.75, 1.4, 0.9, '+x', 0.26, 4)
        thing('sofa', 17.95, 11.6, 0, -90)
        thing('plant', 18.0, 12.95, 0, 0, 1.3)
        nameplate('s_exit', 14, y1, '-y', 2.62, 0.62)
        nameplate('s_security', x0, 4.6, '+x', 2.62, 0.8)
        nameplate('s_records', x0, 11.2, '+x', 2.62, 0.8)
        extinguisher(15.4, y1, 0.75, '-y')
        camera(x0, 12.9, 3.2, '+x', 30)
        trolley(12.35, 12.95, 0)
        for k in range(3):
            sack(12.1 + 0.26 * k, 12.95, 0.835, 25 * k, 0.6)
        thing('wall-clock', 16.4, y1 - 0.02, 2.7, 0, 1.2)
        bin_(14.4, y0 + 0.3)


def everything():
    sheet('bank_signs')
    windows()
    doorways()
    for part in (hall, tellers, antechamber, vault, loans, manager, meeting, security, archive, staff):
        part()
