"""The inside of Salt & Thread, in the building's own metres (see places_trade.clothes), its floor at z = 0."""
from roomparts import *

H = 3.27
IN = 0.08                            # half an inside wall
FAR = ('windows_things', 'figures', 'till')
HIDDEN = ('fitting', 'stock')
ROSE, BLUSH, SEA, OCHRE, CREAMY, COAL = '#a13b55', '#efcfc2', '#2f6f78', '#e0a93a', '#f7efe4', '#35343c'
WALLS = [(2.5, 'plaster:#f3e9dc'), (H, 'plaster:#e3b7a6')]
MAPLE, GOLD, LINEN = 'wood:#d8b184', 'metal:#d9b36a:1', 'smooth:#f1e9dd:1'
TONES = ('#a13b55', '#2f6f78', '#e0a93a', '#efe3cc', '#35343c', '#c96a4e', '#7fa3b8', '#8a9a6a', '#d99aa8', '#5b4a6a', '#c9b28c', '#2f4a6b')
f = 0.13                             # the shell counts its heights from below the floor
r_ = random.Random(84)


def windows():
    for axis, at_, look, some in (('y', -9.7, 1, ((-7.8, 8.4, 0.5, 2.9), (7.8, 8.4, 0.5, 2.9))), ('x', 12.7, -1, tuple((c, 1.6, 1.2, 2.7) for c in (-6.2, -2.4, 6.7)))):
        for c, w, lo, hi in some:
            opening(axis, at_, c - w / 2, c + w / 2, lo - f, hi - f)
            with into('frames'):
                window_in(axis, at_, c - w / 2, c + w / 2, lo - f, hi - f, look, blind=0 if axis == 'y' else 0.25, frame=MAPLE)


def doorways():
    leaf_glass('wing_glass', 1.2, mat=f'steel:{COAL}:1')
    leaf_wood('wing_wood', 1.0, glass=False, mat='wood:#d8b184')
    leaf_steel('wing_steel', 0.8, colour='#a89a90')
    doorway('front', 'y', -9.85, 0, 2.4, 'wing_glass', 88, True, 0.3, f'steel:{COAL}:1', floor='terrazzo:#5a5058', prompt='Open / close the doors')
    doorway('staff', 'y', 4.58, 7.9, 1.0, 'wing_wood', 92, mat=MAPLE)
    doorway('back', 'y', 8.85, 9, 1.6, 'wing_steel', 88, True, 0.3, 'steel:#a89a90:1', floor='concrete:#a8a49a', prompt='Open / close the doors')
    doorway('', 'y', 4.58, -8.7, 2.0, None, mat=MAPLE, floor='wood:#c9a57a')


def planks(x0, x1, y0, y1, tones=('wood:#c4b096', 'wood:#b9a489', 'wood:#cdbaa0'), wide=0.17, long=1.9):
    """A floor of boards along x."""
    r = random.Random(3)
    rows = round((y1 - y0) / wide)
    for j in range(rows):
        a, b = y0 + (y1 - y0) * j / rows, y0 + (y1 - y0) * (j + 1) / rows
        x = x0 - r.uniform(0, long)
        while x < x1:
            u, v = max(x, x0), min(x + long, x1)
            if v - u > 0.01:
                n = max(1, round((v - u) / 0.65))
                p = [(u + (v - u) * k / n, y, 0) for k in range(n + 1) for y in (a, b)]
                emit(p, [(0, 0, 1)] * len(p), [[2 * k, 2 * k + 2, 2 * k + 3, 2 * k + 1] for k in range(n)], r.choice(tones), long=0)
            x += long
    solid(((x0 + x1) / 2, (y0 + y1) / 2, -0.06), (x1 - x0, y1 - y0, 0.12))


# --- Clothes -----------------------------------------------------------------------------------------------------------------

def loft(rings, mat, seg=16, folds=0.0, waves=7, close=True, smooth=2):
    """Oval rings (x, y, z, half width, half depth) from the bottom up, with a skin drawn smoothly over them.
    folds: how deep the cloth hangs in folds at the bottom; they fade upwards."""
    R = [np.array(r, float) for r in rings]
    if smooth > 1:                                       # more rings along a soft curve
        out = []
        for i in range(len(R) - 1):
            a, b, c, d = R[max(i - 1, 0)], R[i], R[i + 1], R[min(i + 2, len(R) - 1)]
            for k in range(smooth):
                t = k / smooth
                q = 0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
                q[3:] = np.maximum(q[3:], 0.004)
                out.append(q)
        R = out + [R[-1]]
    P, n = [], len(R)
    for j, (x, y, z, rx, ry) in enumerate(R):
        deep = folds * (1 - j / (n - 1)) ** 1.3
        for k in range(seg):
            t = math.tau * k / seg
            m = 1 + deep * math.cos(waves * t + 0.7)
            P.append((x + rx * m * math.cos(t), y + ry * m * math.sin(t), z))
    P = np.array(P).reshape(n, seg, 3)
    du = np.roll(P, -1, 1) - np.roll(P, 1, 1)
    dv = np.concatenate([P[1:2] - P[:1], P[2:] - P[:-2], P[-1:] - P[-2:-1]])
    N = np.cross(du, dv)
    N /= np.maximum(np.linalg.norm(N, axis=2, keepdims=True), 1e-9)
    F = [[j * seg + k, j * seg + (k + 1) % seg, (j + 1) * seg + (k + 1) % seg, (j + 1) * seg + k] for j in range(n - 1) for k in range(seg)]
    pts, nn = [tuple(p) for p in P.reshape(-1, 3)], [tuple(p) for p in N.reshape(-1, 3)]
    if close:
        pts.append(tuple(R[-1][:3] + np.array([0, 0, R[-1][3] * 0.25])))
        nn.append((0, 0, 1))
        F += [[(n - 1) * seg + k, (n - 1) * seg + (k + 1) % seg, len(pts) - 1] for k in range(seg)]
    emit(pts, nn, F, mat, round=True)


def limb(points, mat, seg=8):
    """An arm or a sleeve: (x, y, z, radius) from the hand up or down."""
    for (a, b) in zip(points, points[1:]):
        p, q = Vector(a[:3]), Vector(b[:3])
        d = q - p
        M = Matrix.Translation(p) @ d.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        with at(m=M):
            lathe([(0, -a[3] * 0.5), (a[3], 0), (b[3], d.length), (0, d.length + b[3] * 0.5)], mat, seg)


def hanging_piece(x, y, z, kind, colour, turn=0):
    """One garment on its hanger, seen from the side along the rail; the hook is at z."""
    m = f'cloth:{colour}'
    long = {'shirt': 0.66, 'dress': 1.08, 'coat': 1.02, 'jacket': 0.7}[kind]
    deep = {'shirt': 0.026, 'dress': 0.03, 'coat': 0.045, 'jacket': 0.04}[kind]
    with at(x, y, z, turn):
        tube([(0, 0, 0.012), (0.014, 0, 0.0), (0.004, 0, -0.03), (0, 0, -0.06)], 0.003, STEEL, 4)
        wide = 0.2 if kind != 'dress' else 0.17
        hem = wide * (1.35 if kind == 'dress' else 1.05)
        loft([(0, 0, -0.08 - long, hem, deep * 1.3), (0, 0, -0.08 - long * 0.55, wide * (0.86 if kind == 'dress' else 0.98), deep * 1.1), (0, 0, -0.17, wide, deep), (0, 0, -0.1, wide * 0.72, deep * 0.8), (0, 0, -0.065, 0.055, deep * 0.6)],
             m, 10, 0.3 if kind == 'dress' else 0.12, 4, smooth=1)
        if kind != 'dress':
            for s in (-1, 1):
                limb([(s * (wide + 0.035), 0, -0.1 - (0.56 if kind != 'shirt' else 0.3), deep * 0.9), (s * (wide - 0.01), 0, -0.15, deep * 1.05)], m, 6)


def rail(x, y, long, turn=0, high=1.42, seed=0, kinds=('shirt',), tones=TONES, step=0.075, frame=True):
    """A clothes rail with garments, sorted a little by colour. It runs along x."""
    r = random.Random(seed)
    with at(x, y, 0, turn):
        cyl((0, 0, high), 0.014, long, GOLD, 'x', 10, 0)
        if frame:
            for s in (-1, 1):
                u = s * (long / 2 - 0.02)
                tube([(u, -0.28, 0.02), (u, 0, 0.05), (u, 0, high)], 0.014, GOLD, 8)
                tube([(u, 0.28, 0.02), (u, 0, 0.05)], 0.014, GOLD, 8)
            cyl((0, 0, 0.22), 0.01, long - 0.04, GOLD, 'x', 8, 0)
            solid((0, 0, 0.75), (long, 0.44, 1.5))
        u = -long / 2 + 0.09
        while u < long / 2 - 0.09:
            kind, c = r.choice(kinds), r.choice(tones)
            for _ in range(r.randint(3, 6)):
                if u > long / 2 - 0.09:
                    break
                hanging_piece(u, 0, high, kind, c, 90 + r.uniform(-7, 7))
                u += step * (1.25 if kind in ('coat', 'jacket') else 1)
            u += r.choice((0.0, 0.05, 0.14))


def folded(x, y, z, count, turn=0, seed=0, tones=TONES, w=0.27, d=0.33):
    r = random.Random(seed)
    with at(x, y, z, turn):
        c = r.choice(tones)
        for k in range(count):
            box((r.uniform(-0.005, 0.005), r.uniform(-0.005, 0.005), 0.018 + k * 0.034), (w, d, 0.033), f'cloth:{c}', 0.012)
        z1 = 0.0345 + (count - 1) * 0.034
        box((0, -d / 2 + 0.05, z1 + 0.002), (0.13, 0.05, 0.012), f'cloth:{c}', 0.004)
        box((0.07, -d / 2 - 0.002, 0.02), (0.045, 0.002, 0.03), LINEN, 0)
    return z1


def shoe(x, y, z, colour, kind, turn=0):
    """One shoe, its toe towards -y."""
    with at(x, y, z, turn):
        sole = 'smooth:#f4f0e6:1' if kind == 'sneaker' else 'smooth:#3a2a20:1'
        up, thick = {'sneaker': (0.085, 0.024), 'loafer': (0.06, 0.016), 'boot': (0.2, 0.02)}[kind]
        out = [(0.036 * math.cos(t) * (1.08 if math.sin(t) < 0 else 0.92), 0.13 * math.sin(t)) for t in np.linspace(0, math.tau, 14, endpoint=False)]
        P = [(a, b, h) for h in (0, thick) for a, b in out]
        N = [(a / 0.036, b / 0.13 * 0.3, 0) for a, b in out] * 2
        emit(P, N, [[k, (k + 1) % 14, 14 + (k + 1) % 14, 14 + k] for k in range(14)], sole, round=True)
        m = f'smooth:{colour}:1' if kind != 'loafer' else f'gloss:{colour}:1'
        loft([(0, 0, thick, 0.037, 0.13), (0, 0.004, thick + 0.022, 0.036, 0.122), (0, 0.03, thick + 0.045, 0.032, 0.09), (0, 0.06, up, 0.03, 0.058)] + ([(0, 0.065, 0.14, 0.034, 0.05), (0, 0.065, 0.2, 0.038, 0.052)] if kind == 'boot' else []), m, 14, smooth=1, close=False)
        lathe([(0.028, 0), (0, 0)], DARK, 10, (0, 0.066, up - 0.006))
        if kind == 'sneaker':
            for k in range(3):
                box((0, -0.02 + 0.022 * k, thick + 0.05 + 0.006 * k), (0.045, 0.006, 0.005), 'smooth:#ffffff:1', 0, rot=(-24, 0, 0))


def pair(x, y, z, colour, kind, turn=0):
    with at(x, y, z, turn):
        shoe(-0.05, 0, 0, colour, kind, -4)
        shoe(0.05, 0.01, 0, colour, kind, 5)


def handbag(x, y, z, colour, turn=0, w=0.28):
    with at(x, y, z, turn):
        m = f'smooth:{colour}:1'
        loft([(0, 0, 0, w / 2, 0.055), (0, 0, 0.06, w / 2 * 1.02, 0.06), (0, 0, 0.17, w / 2 * 0.9, 0.035), (0, 0, 0.2, w / 2 * 0.86, 0.012)], m, 18, smooth=2)
        box((0, -0.045, 0.14), (w * 0.62, 0.03, 0.09), m, 0.008, rot=(12, 0, 0))
        box((0, -0.066, 0.115), (0.03, 0.01, 0.022), GOLD, 0.003)
        tube([(w * 0.34 * math.cos(t), 0, 0.19 + 0.13 * math.sin(t)) for t in np.linspace(0, math.pi, 9)], 0.007, m, 6)


def hat(x, y, z, colour, kind='brim', turn=0):
    m = f'cloth:{colour}'
    with at(x, y, z, turn):
        if kind == 'brim':
            lathe([(0.19, 0.008), (0.185, 0.0), (0.1, 0.006), (0.092, 0.07), (0.08, 0.115), (0.05, 0.12), (0, 0.105)], m, 20)
            lathe([(0.1005, 0.008), (0.098, 0.035)], 'smooth:#35343c:1', 20)
            lathe([(0.1, 0.004), (0.19, 0.0)], m, 20, rot=(180, 0, 0), c=(0, 0, 0.008))
        else:
            lathe([(0.092, 0), (0.09, 0.05), (0.066, 0.1), (0, 0.118)], m, 16)
            box((0, -0.12, 0.006), (0.15, 0.1, 0.008), m, 0.003, rot=(8, 0, 0))


def tee(x, y, z, k, face='-y'):
    """A T-shirt with a print, hung flat with its front to the room."""
    c = ('#2f6f78', '#f7efe4', '#35343c', '#e0a93a', '#7fa3b8', '#a13b55')[k]
    m = f'cloth:{c}'
    with at(x, y, z, FACE[face]):
        loft([(0, -0.05, -0.68, 0.235, 0.028), (0, -0.05, -0.3, 0.23, 0.03), (0, -0.05, -0.06, 0.225, 0.028), (0, -0.05, 0.0, 0.13, 0.02), (0, -0.05, 0.012, 0.07, 0.014)], m, 16, 0.12, 5, smooth=1)
        for s in (-1, 1):
            limb([(s * 0.33, -0.05, -0.2, 0.05), (s * 0.19, -0.05, -0.05, 0.045)], m, 8)
        tube([(0, -0.05, 0.02), (0, -0.05, 0.06), (0, -0.01, 0.08)], 0.004, GOLD, 5)
        pic(f'print{k}', (0, -0.0835, -0.24), 0.24)


SKIN = 'smooth:#e9dfd0:1'


def figure(x, y, z, look, top, legs, extra, turn=0, seed=0):
    """A shop window figure, 1.82 m, in one of five outfits, facing -y."""
    cloth, trousers, third = f'cloth:{top}', f'cloth:{legs}', f'cloth:{extra}'
    with at(x, y, z, turn):
        lathe([(0, 0), (0.2, 0), (0.2, 0.008), (0.19, 0.014), (0, 0.014)], STEEL, 24)
        bare = look == 'dress'
        for s in (-1, 1):
            q = s * 0.045
            loft([(s * 0.09, q, 0.07, 0.034, 0.04), (s * 0.093, q + 0.012, 0.14, 0.036, 0.042), (s * 0.1, q + 0.012, 0.32, 0.052, 0.058), (s * 0.097, q, 0.5, 0.05, 0.052), (s * 0.09, q * 0.5, 0.72, 0.07, 0.076), (s * 0.08, 0, 0.94, 0.082, 0.09)] if bare else
                 [(s * 0.095, q, 0.055, 0.068, 0.082), (s * 0.097, q, 0.3, 0.066, 0.076), (s * 0.094, q, 0.5, 0.066, 0.072), (s * 0.09, q * 0.5, 0.74, 0.08, 0.088), (s * 0.08, 0, 0.94, 0.088, 0.098)], SKIN if bare else trousers, 12, 0 if bare else 0.05, 5)
            shoe(s * 0.092, q - 0.04, 0.014, extra if bare else '#35343c', 'loafer' if look != 'sport' else 'sneaker', s * 7)
        body = [(0, 0, 0.98, 0.165, 0.12), (0, 0, 1.1, 0.128, 0.098), (0, -0.006, 1.24, 0.156, 0.118), (0, 0, 1.34, 0.17, 0.104), (0, 0, 1.4, 0.168, 0.082), (0, 0, 1.45, 0.09, 0.062)]
        if look == 'dress':
            loft([(0, 0, 0.44, 0.3, 0.26), (0, 0, 0.7, 0.23, 0.19), (0, 0, 0.93, 0.17, 0.132), (0, 0, 1.08, 0.121, 0.096)], cloth, 40, 0.16, 11, smooth=2, close=False)
            loft([(0, 0, 1.05, 0.124, 0.098), (0, 0, 1.08, 0.122, 0.097), (0, 0, 1.115, 0.124, 0.098)], third, 20, close=False)
            loft([(0, 0, 1.1, 0.123, 0.096), (0, -0.006, 1.24, 0.154, 0.12), (0, 0, 1.33, 0.158, 0.104), (0, 0, 1.38, 0.13, 0.086)], cloth, 20)
            loft([(0, 0, 1.3, 0.148, 0.094), (0, 0, 1.39, 0.16, 0.08), (0, 0, 1.44, 0.1, 0.066), (0, 0, 1.46, 0.055, 0.052)], SKIN, 18)
        elif look == 'coat':
            loft([(0, 0, 0.5, 0.25, 0.2), (0, 0, 0.8, 0.205, 0.158), (0, 0, 1.0, 0.176, 0.136), (0, 0, 1.1, 0.146, 0.116), (0, -0.004, 1.25, 0.18, 0.134), (0, 0, 1.36, 0.196, 0.112), (0, 0, 1.42, 0.178, 0.09), (0, 0, 1.47, 0.085, 0.07)], cloth, 28, 0.08, 7)
            loft([(0, 0, 1.075, 0.153, 0.122), (0, 0, 1.1, 0.15, 0.12), (0, 0, 1.125, 0.155, 0.123)], third, 24, close=False)
            for s in (-1, 1):                              # lapels, buttons
                emit([(s * 0.012, -0.137, 1.14), (s * 0.1, -0.128, 1.33), (s * 0.055, -0.098, 1.445), (s * 0.02, -0.1, 1.44)], [(0, -1, 0.1)] * 4, [[0, 1, 2, 3] if s > 0 else [3, 2, 1, 0]], cloth)
            for k in range(3):
                cyl((0.03, -0.142 - 0.012 * k, 1.0 - 0.12 * k), 0.013, 0.008, 'gloss:#35343c:1', 'y', 10)
            loft([(0, -0.004, 1.42, 0.1, 0.092), (0, -0.01, 1.47, 0.09, 0.088), (0, -0.008, 1.515, 0.07, 0.072)], third, 18, 0.1, 6)
        elif look == 'jacket':
            loft(body, third, 18)
            loft([(0, 0, 0.88, 0.196, 0.146), (0, 0, 1.0, 0.18, 0.136), (0, 0, 1.12, 0.158, 0.122), (0, -0.004, 1.25, 0.184, 0.138), (0, 0, 1.36, 0.198, 0.114), (0, 0, 1.42, 0.178, 0.09), (0, 0, 1.455, 0.085, 0.07)], cloth, 24, 0.03, 6)
            emit([(-0.012, -0.147, 1.06), (0.012, -0.147, 1.06), (0.06, -0.128, 1.4), (-0.06, -0.128, 1.4)], [(0, -1, 0)] * 4, [[0, 1, 2, 3]], third)
            for s in (-1, 1):
                emit([(s * 0.012, -0.1485, 1.06), (s * 0.1, -0.142, 1.31), (s * 0.06, -0.12, 1.44), (s * 0.05, -0.134, 1.36)], [(s * 0.2, -1, 0)] * 4, [[0, 1, 2, 3] if s > 0 else [3, 2, 1, 0]], f"cloth:{'#2a2930' if top == COAL else '#8a7a68'}")
            for k in range(2):
                cyl((0.012, -0.15 + 0.004 * k, 1.02 - 0.09 * k), 0.011, 0.008, 'gloss:#2b2622:1', 'y', 10)
        else:                                              # a striped or plain jersey, a belt
            zs = np.linspace(0.9, 1.455, 14 if look == 'stripes' else 2)
            prof = np.array([(0.9, 0.18, 0.134), (1.0, 0.172, 0.13), (1.11, 0.15, 0.116), (1.25, 0.17, 0.128), (1.35, 0.182, 0.108), (1.41, 0.17, 0.086), (1.455, 0.08, 0.066)])
            if look == 'stripes':
                for k, (a, b) in enumerate(zip(zs, zs[1:])):
                    loft([(0, 0, t, np.interp(t, prof[:, 0], prof[:, 1]), np.interp(t, prof[:, 0], prof[:, 2])) for t in (a, b)], third if k % 2 else cloth, 24, smooth=1, close=k == 12)
            else:
                loft([(0, 0, *p) for p in prof], cloth, 24, 0.04, 6)
                box((0, -0.128, 1.2), (0.07, 0.012, 0.07), third, 0.003)
        arm = SKIN if bare else cloth
        th = (0.036, 0.034, 0.042) if bare else (0.046, 0.05, 0.056)
        for s in (-1, 1):
            if s == (1 if seed % 2 else -1) and look != 'coat':     # a hand on the hip
                a, b, c = (s * 0.19, 0.0, 1.39), (s * 0.35, 0.06, 1.16), (s * 0.2, -0.06, 1.0)
            else:
                a, b, c = (s * 0.19, 0, 1.39), (s * 0.255, 0.03, 1.13), (s * 0.27, -0.06, 0.88)
            limb([(*a, th[2]), (*b, th[1])], arm, 12)
            limb([(*b, th[1]), (*c, th[0])], arm, 12)
            v = (Vector(c) - Vector(b)).normalized()
            limb([(*(Vector(c) - v * 0.02), 0.027), (*(Vector(c) + v * 0.08), 0.034), (*(Vector(c) + v * 0.17), 0.014)], SKIN, 10)
        loft([(0, 0.004, 1.42, 0.056, 0.056), (0, 0, 1.5, 0.046, 0.05), (0, -0.006, 1.56, 0.046, 0.054)], SKIN, 14)
        loft([(0, -0.03, 1.535, 0.024, 0.026), (0, -0.022, 1.565, 0.05, 0.062), (0, -0.012, 1.62, 0.067, 0.086), (0, -0.004, 1.69, 0.075, 0.095), (0, 0.004, 1.75, 0.068, 0.086), (0, 0.006, 1.79, 0.042, 0.054), (0, 0.006, 1.803, 0.012, 0.016)], SKIN, 18)
        if seed % 3 == 0 and look != 'dress':
            hat(0, 0.0, 1.715, extra if look != 'coat' else legs)
        if look == 'dress':
            s = -1 if seed % 2 else 1
            handbag(s * 0.285, -0.1, 0.42, extra, 90, 0.24)
        solid((0, 0, 0.9), (0.46, 0.38, 1.8))


# --- Fittings ----------------------------------------------------------------------------------------------------------------

def pendant(x, y, z, c=ROSE, r=0.22, power=26):
    tube([(x, y, H), (x, y, z + 0.24)], 0.004, DARK, 5)
    lathe([(0.03, 0.26), (0.05, 0.24), (r * 0.6, 0.17), (r, 0.0), (r - 0.008, 0.0), (r * 0.58, 0.16), (0, 0.2)], f'smooth:{c}:1', 28, (x, y, z))
    lathe([(0, -0.03), (0.035, -0.02), (0.045, 0.015), (0.03, 0.06), (0, 0.07)], GLOW, 14, (x, y, z + 0.05))
    light((x, y, z - 0.01), power, (0.2, 0.2), '#ffe4c4')


def table(x, y, w, d, high=0.78, top=MAPLE, turn=0):
    with at(x, y, 0, turn):
        box((0, 0, high - 0.02), (w, d, 0.04), top, 0.01)
        for s in (-1, 1):
            for t in (-1, 1):
                tube([(s * (w / 2 - 0.06), t * (d / 2 - 0.06), high - 0.04), (s * (w / 2 - 0.02), t * (d / 2 - 0.02), 0)], 0.016, GOLD, 8)
        box((0, 0, 0.26), (w - 0.14, d - 0.14, 0.024), top, 0.006)
        solid((0, 0, high / 2), (w, d, high))


def little_card(name, x, y, z, w=0.16, turn=0):
    with at(x, y, z, turn):
        h = w / shape(name)
        box((0, 0.004, h / 2 + 0.01), (w + 0.012, 0.006, h + 0.012), LINEN, 0.002)
        pic(name, (0, 0.0, h / 2 + 0.01), w)
        box((0, 0.01, 0.005), (w * 0.7, 0.05, 0.01), GOLD, 0.002)


def mirror(x, y, face, w=0.9, high=2.1, z=0.08):
    with at(x, y, z, FACE[face]):
        box((0, -0.012, high / 2), (w, 0.024, high), GOLD, 0.006)
        box((0, -0.0255, high / 2), (w - 0.05, 0.003, high - 0.05), 'metal:#dfe6e8:1', 0)


def wall_bay(y, long, seed, kinds, tones):
    """Along the left wall: a rail with a shelf over it and lamps under the shelf. Made facing +x."""
    with at(-12.7, y, 0, 90):
        for s in (-1, 1):
            box((s * long / 2, -0.24, 1.15), (0.035, 0.46, 2.3), MAPLE, 0.006)
        for z in (1.82, 2.28):
            box((0, -0.24, z), (long - 0.03, 0.44, 0.03), MAPLE, 0.005)
        box((0, -0.24, 0.12), (long - 0.03, 0.44, 0.03), MAPLE, 0.005)
        box((0, -0.40, 1.80), (long - 0.1, 0.02, 0.012), 'glow:#ffe4bc', 0)
        light((0, -0.40, 1.78), 14, (long - 0.2, 0.05), '#ffe4c4')
        solid((0, -0.24, 1.15), (long, 0.48, 2.3))
        rail(0, -0.25, long - 0.05, 0, 1.68, seed, kinds, tones, frame=False)
        r = random.Random(seed)
        u = -long / 2 + 0.25
        while u < long / 2 - 0.2:
            k = r.randrange(4)
            if k == 0:
                handbag(u, -0.26, 1.836, r.choice(TONES), r.uniform(-10, 10))
            elif k == 1:
                hat(u, -0.26, 1.836, r.choice(TONES), r.choice(('brim', 'cap')), r.uniform(-30, 30))
            else:
                folded(u, -0.24, 1.836, r.randint(3, 6), 0, seed * 10 + int(u * 7) + 90)
            u += 0.42
        u = -long / 2 + 0.3
        while u < long / 2 - 0.25:
            pair(u, -0.27, 0.135, r.choice(TONES), r.choice(('sneaker', 'loafer', 'boot')))
            u += 0.36


# --- Rooms -------------------------------------------------------------------------------------------------------------------

def salon():
    x0, y0, x1, y1 = -12.7, -9.7, 12.7, 4.5
    with into('salon_shell'):
        planks(x0, x1, y0, y1)
        slab(x0, x1, y0, y1, H, 'plaster:#f6efe4', -1, step=0.6, col=False)
        bands('x', x0, y0, y1, 1, WALLS, MAPLE)
        bands('x', x1, y0, y1, -1, WALLS, MAPLE)
        bands('y', y0, x0, x1, 1, WALLS, MAPLE)
        bands('y', y1, x0, x1, -1, WALLS, MAPLE)
        slab(-1.35, 1.35, y0, -8.1, 0.006, 'carpet:#5a5058', step=0.6, col=False)
        slab(-2.3, 2.3, -6.4, 0.6, 0.006, 'carpet:#d9b0a2', step=0.5, col=False)
        slab(2.2, 6.2, 1.2, 4.0, 0.006, 'carpet:#7a9a9c', step=0.5, col=False)
    with into('salon_lights'):
        for i in range(12):
            for j in range(7):
                spot(-11.6 + 2.11 * i, -8.9 + 2.0 * j, H, 40)
        for k, p in enumerate(((-8.2, -7.6), (8.2, -7.6), (-8.2, -2.6), (0, -2.8), (8.2, -2.6), (-5.5, 2.6), (8.6, 1.6))):
            lamp(f'salon_{k}', (*p, H - 0.3), '#ffe6c8', 7, 0.5, 0)

    with into('windows_things'):
        for s in (-1, 1):
            box((s * 7.8, -8.95, 0.12), (8.6, 1.3, 0.24), 'plaster:#f1e4d6', 0.01, col=True)
            box((s * 7.8, -8.95, 0.245), (8.5, 1.2, 0.012), MAPLE, 0.003)
        for k, (x, w, h, c) in enumerate(((-11.6, 0.5, 0.45, '#e3b7a6'), (-6.9, 0.45, 0.7, '#e0a93a'), (-4.1, 0.5, 0.35, '#2f6f78'), (4.2, 0.45, 0.6, '#e3b7a6'), (8.1, 0.5, 0.4, '#a13b55'), (11.5, 0.5, 0.7, '#7fa3b8'))):
            box((x, -8.75, 0.25 + h / 2), (w, 0.45, h), f'smooth:{c}:1', 0.012)
            if k % 2:
                handbag(x, -8.77, 0.25 + h, TONES[(k * 3) % 12])
            else:
                pair(x, -8.8, 0.25 + h, TONES[(k * 5 + 1) % 12], ('loafer', 'boot', 'sneaker')[k // 2])
        for x in (-7.8, 7.8):                                  # tall paper suns behind the figures
            lathe([(0, 0), (0.75, 0), (0.75, 0.03), (0, 0.03)], 'plaster:#e8a88a', 48, (x, -8.36, 1.62), 'y')
            for s in (-1, 1):
                tube([(x + s * 0.4, -8.35, H), (x + s * 0.4, -8.35, 2.2)], 0.003, DARK, 4)
    with into('figures'):
        for k, (x, *look) in enumerate(((-10.7, 'jacket', '#b8503c', '#2f3a4c', '#f3ead8'), (-9.0, 'dress', '#e9c46a', '#5a4636', '#a13b55'), (-6.0, 'coat', '#2f6f78', '#3a3436', '#e0a93a'), (-5.0, 'stripes', '#f1e4cf', '#2f4a6b', '#2f4a6b'),
                                        (5.2, 'dress', '#c95f7d', '#efe3cc', '#35343c'), (6.6, 'jacket', '#35343c', '#8d7660', '#d9dde0'), (9.4, 'sport', '#e0a93a', '#7d6450', '#35343c'), (10.5, 'coat', '#8a4a3a', '#35343c', '#efe3cc'))):
            figure(x, -9.05, 0.25, *look, turn=(k % 3 - 1) * 16, seed=k)
        lathe([(0, 0.2), (1.25, 0.2), (1.27, 0.18), (1.27, 0)][::-1], 'plaster:#f1e4d6', 48, (0, 2.6, 0))
        lathe([(1.275, 0.02), (1.28, 0.06), (1.275, 0.1)], f'smooth:{ROSE}:1', 48, (0, 2.6, 0))
        solid((0, 2.6, 0.1), (1.9, 1.9, 0.2))
        for k, (x, y, *look) in enumerate(((-0.6, 2.75, 'coat', '#c9b28c', '#2f3a4c', '#a13b55'), (0.02, 2.05, 'dress', '#2f6f78', '#efe3cc', '#e0a93a'), (0.65, 2.8, 'jacket', '#efe3cc', '#35343c', '#7fa3b8'))):
            figure(x, y, 0.2, *look, turn=(-18, 4, 20)[k], seed=k + 1)
    with into('till'):
        for k in range(24):                                    # a ring of light over the group
            a, b = math.tau * k / 24, math.tau * (k + 1) / 24
            tube([(1.05 * math.cos(a), 2.6 + 1.05 * math.sin(a), 2.72), (1.05 * math.cos(b), 2.6 + 1.05 * math.sin(b), 2.72)], 0.02, 'glow:#ffeccb', 6)
        for k in range(3):
            a = math.tau * k / 3
            tube([(1.05 * math.cos(a), 2.6 + 1.05 * math.sin(a), 2.72), (0.2 * math.cos(a), 2.6 + 0.2 * math.sin(a), H)], 0.003, GOLD, 4)
        light((0, 2.6, 2.68), 60, (1.6, 1.6), '#ffeccb')
        # the wall behind the group: slats, picture
        for k in range(30):
            box((-2.6 + k * 0.185, y1 - 0.02, 1.35), (0.075, 0.04, 2.6), MAPLE, 0.004)
        framed('coast', 0.08, y1 - 0.05, 1.75, 2.5, '-y', GOLD)
        # --- the till
        box((8.4, 1.0, 0.47), (0.66, 3.6, 0.94), 'plaster:#e3b7a6', 0.02)
        for k in range(24):
            box((8.06, -0.7 + k * 0.148, 0.46), (0.03, 0.07, 0.84), MAPLE, 0.008)
        box((8.4, 1.0, 0.965), (0.78, 3.72, 0.05), 'terrazzo:#f4ece0', 0.012)
        solid((8.4, 1.0, 0.5), (0.74, 3.68, 1.0))
        for k in range(32):                                    # slats and the name behind it
            box((x1 - 0.02, -0.9 + k * 0.125, 1.35), (0.04, 0.055, 2.6), MAPLE, 0.004)
        letters('Salt & Thread', (x1 - 0.08, 1.02, 2.2), 0.62, 0.03, 'glow:#ff9a7a', 'truetype/freefont/FreeSerifBoldItalic.ttf', '-x')
    with into('till_things'):
        register(8.45, 0.3, 0.99, 90)
        with at(8.25, 1.75, 0.99, -90):
            box((0, 0, 0.006), (0.7, 0.42, 0.012), f'smooth:{BLUSH}:1', 0.003)
        folded(8.3, 1.75, 1.003, 2, -80, 5)
        for k in range(3):                                     # paper bags ready
            with at(8.5, 2.3 + 0.16 * k, 0.99, -90 + 5 * k):
                box((0, 0, 0.17), (0.26, 0.1, 0.34), 'paper:#f7efe4', 0.003)
                pic('bag', (0, -0.052, 0.18), 0.22)
                tube([(-0.06, 0, 0.34), (-0.04, 0, 0.42), (0.04, 0, 0.42), (0.06, 0, 0.34)], 0.004, f'smooth:{ROSE}:1', 5)
        lathe([(0, 0), (0.06, 0), (0.07, 0.1), (0.05, 0.16), (0.055, 0.18)], 'gloss:#2f6f78:1', 16, (8.2, -0.55, 0.99))
        for k in range(7):
            a = k * 2.4
            tube([(8.2, -0.55, 1.1), (8.2 + 0.05 * math.cos(a), -0.55 + 0.05 * math.sin(a), 1.28), (8.2 + 0.12 * math.cos(a), -0.55 + 0.12 * math.sin(a), 1.38 + 0.02 * (k % 3))], 0.003, 'smooth:#5a7a4a:1', 4)
            lathe([(0, 0), (0.028, 0.012), (0.034, 0.032), (0.014, 0.03), (0, 0.022)], f"smooth:{('#e8a0a8', '#f3ead8', '#e0a93a')[k % 3]}:1", 8, (8.2 + 0.12 * math.cos(a), -0.55 + 0.12 * math.sin(a), 1.38 + 0.02 * (k % 3)))
        counter(x1 - 0.31, 1.0, -90, 3.6, 0.6, '#e3b7a6', None, top=MAPLE)
        with at(x1 - 0.05, 1.0, 0, -90):
            for z in (1.3, 1.66):
                box((0, -0.17, z), (3.4, 0.3, 0.026), MAPLE, 0.005)
            for k in range(8):
                folded(-1.5 + 0.43 * k, -0.17, 1.314, 5 - k % 3, 0, 300 + k)
                if k % 2:
                    hat(-1.5 + 0.43 * k, -0.17, 1.675, TONES[k], 'brim', 20 * k)
                else:
                    handbag(-1.5 + 0.43 * k, -0.17, 1.675, TONES[(k * 5 + 3) % 12])
        thing('telephone', x1 - 0.35, 2.4, 0.896, -80)
        for y in (-0.1, 1.0, 2.1):
            pendant(8.4, y, 2.05, ROSE, 0.15, 14)
        # tables of knits, prints and small things
        table(0, -5.0, 2.6, 1.3)
        table(0, -1.6, 2.6, 1.3)
        for y, seed in ((-5.0, 0), (-1.6, 40)):
            for i in range(6):
                for j in range(2):
                    if (i, j) not in ((2, 0), (3, 1)):
                        folded(-1.05 + 0.42 * i, y - 0.32 + 0.64 * j, 0.78, 3 + (i * 3 + j * 2 + seed) % 5, 180 * j, seed + i * 2 + j)
                    folded(-0.95 + 0.4 * i, y - 0.28 + 0.56 * j, 0.272, 4, 180 * j, seed + 20 + i * 2 + j)
            for x in (-0.7, 0.7):
                pendant(x, y, 1.95)
        little_card('s_knits', -0.2, -5.4, 0.78, 0.3)
        little_card('s_new', -0.2, -2.0, 0.78, 0.34)
        hat(0.22, -4.72, 0.78, '#e0a93a', turn=30)
        handbag(0.22, -1.3, 0.78, '#a13b55', 170)
        # the left wall
        for k, (y, n) in enumerate(((-6.6, 2.6), (-3.95, 2.6), (-1.3, 2.6), (1.35, 2.6))):
            wall_bay(y, n, k + 1, (('coat', 'jacket'), ('dress',), ('shirt', 'jacket'), ('shirt', 'dress'))[k], TONES[k * 2:k * 2 + 6])
        framed('look0', x0, 3.55, 1.6, 0.95, '+x', GOLD)
        # rails on the floor
        for k, (x, y, kinds) in enumerate(((-9.1, -5.9, ('shirt',)), (-5.6, -5.9, ('dress', 'shirt')), (-9.1, -3.1, ('jacket', 'coat')), (-5.6, -3.1, ('shirt', 'jacket')), (5.4, -5.9, ('dress',)), (9.0, -5.9, ('coat', 'jacket')), (5.4, -3.1, ('shirt',)), (9.0, -3.1, ('shirt', 'dress')))):
            rail(x, y, 1.9, 0, 1.4, 60 + k, kinds, TONES[k % 6:k % 6 + 5])
            for s in (-1, 1):
                little_card('sizes', x, y + 0.12 * s, 1.43, 0.34, 0 if s < 0 else 180)
        # shoes on the wall by the fitting rooms
        with at(-4.9, y1, 0, 0):
            for j, z in enumerate((0.45, 0.85, 1.25, 1.65)):
                box((0, -0.15, z), (4.0, 0.3, 0.028), MAPLE, 0.005)
                box((0, -0.27, z - 0.02), (3.9, 0.012, 0.008), 'glow:#ffe4bc', 0)
                for k in range(11):
                    if (k * 3 + j * 5) % 13 != 4:
                        pair(-1.8 + 0.36 * k, -0.16, z + 0.014, TONES[(k * 5 + j * 3) % 12], ('boot', 'loafer', 'sneaker', 'sneaker')[j])
                light((0, -0.27, z - 0.04), 9, (3.8, 0.04), '#ffe4c4')
            for s in (-1, 0, 1):
                box((s * 2.0, -0.15, 1.05), (0.03, 0.3, 1.35), MAPLE, 0.005)
            solid((0, -0.15, 1.05), (4.05, 0.32, 1.4))
        nameplate('s_shoes', -4.9, y1, '-y', 2.2, 0.8)
        for x in (-6.0, -4.0):                                 # soft stools to try them on
            lathe([(0, 0.06), (0.24, 0.06), (0.28, 0.1), (0.29, 0.25), (0.27, 0.4), (0.2, 0.44), (0, 0.45)], f"cloth:{'#c97a88' if x < -5 else '#7a9a9c'}", 26, (x, 3.1, 0))
            lathe([(0, 0), (0.22, 0), (0.22, 0.06)], GOLD, 26, (x, 3.1, 0))
            solid((x, 3.1, 0.22), (0.5, 0.5, 0.44))
        nameplate('s_fitting', -8.7, y1, '-y', 2.62, 1.3)
        mirror(-11.2, y1, '-y', 1.3)
        framed('look1', -7.25, y1, 1.6, 0.42, '-y', GOLD)
        # somewhere to wait
        thing('sofa', 4.2, 3.95, 0, 0)
        thing('armchair', 2.75, 2.3, 0, 60)
        lathe([(0, 0.4), (0.4, 0.4), (0.4, 0.375), (0.03, 0.36), (0.03, 0.03), (0.22, 0.012), (0.22, 0)][::-1], GOLD, 28, (4.3, 2.5, 0))
        solid((4.3, 2.5, 0.2), (0.7, 0.7, 0.4))
        with at(4.2, 2.5, 0.402, 20):
            pic('look2', (0, 0, 0.002), 0.2, face='up')
        mug(4.5, 2.6, 0.4, SEA)
        thing('plant', 6.2, 4.0, 0, 0, 1.3)
        thing('plant', 12.2, 4.0, 0, 0, 1.3)
        thing('plant', 2.2, -8.9, 0, 0, 1.2)
        framed('look2', 4.2, y1, 1.75, 0.8, '-y', GOLD)
        nameplate('s_staff', 7.9, y1, '-y', 2.5, 0.7)
        # prints on the right wall
        for k, y in enumerate((-8.1, -7.45, -4.95, -4.3, -3.65, -1.2)):
            tee(x1, y, 1.98, k, '-x')
        cyl((x1 - 0.05, -4.3, 2.07), 0.01, 2.2, GOLD, 'y', 8, 0)
        # glass case with sunglasses and rings
        with at(5.4, -0.6, 0, 0):
            box((0, 0, 0.42), (1.5, 0.55, 0.84), 'plaster:#f1e4d6', 0.012)
            box((0, 0, 0.86), (1.44, 0.5, 0.03), 'cloth:#a13b55', 0)
            for (c, s) in (((0, -0.265, 1.0), (1.5, 0.008, 0.3)), ((0, 0.265, 1.0), (1.5, 0.008, 0.3)), ((-0.746, 0, 1.0), (0.008, 0.52, 0.3)), ((0.746, 0, 1.0), (0.008, 0.52, 0.3)), ((0, 0, 1.152), (1.5, 0.54, 0.01))):
                box(c, s, 'glass:#dce8ea:.12', 0)
            for k in range(7):
                with at(-0.6 + 0.2 * k, 0.1, 0.875):
                    for s in (-1, 1):
                        cyl((s * 0.034, 0, 0.022), 0.027, 0.005, 'gloss:#1a1c20:1', 'y', 14, 0)
                        tube([(s * 0.062, 0, 0.028), (s * 0.064, 0.11, 0.024)], 0.0025, ('gloss:#7d4f33:1', GOLD, DARK)[k % 3], 4)
                    box((0, 0, 0.026), (0.02, 0.005, 0.005), GOLD, 0)
                lathe([(0.02, 0), (0.026, 0.004), (0.02, 0.008), (0.016, 0.004), (0.02, 0)], GOLD, 14, (-0.55 + 0.18 * k, -0.12, 0.876))
            solid((0, 0, 0.58), (1.5, 0.56, 1.16))
        camera(x0 + 0.02, 4.2, 2.9, '+x', -35)
        camera(x1 - 0.02, -9.3, 2.9, '-x', -35)
        extinguisher(11.0, y1, 0.75, '-y')
        thing('wall-clock', 10.2, y1 - 0.02, 2.5, 0, 1.1)


def fitting():
    x0, y0, x1, y1 = -12.7, 4.58 + IN, -0.9 - IN, 8.7
    room('fitting', x0, y0, x1, y1, H, 'carpet:#b98a90', [(H, 'plaster:#e8c4b6')], ceiling='plaster:#f6efe4', rail=None, skirting=MAPLE)
    with into('fitting_lights'):
        for k in range(6):
            spot(-11.8 + 1.78 * k, 7.7, H, 34)
            spot(-11.8 + 1.78 * k, 5.6, H, 26)
        for k, x in enumerate((-10.5, -5)):
            lamp(f'fitting_{k}', (x, 6.0, H - 0.3), '#ffe6c8', 6, 0.5, 0)
    with into('fitting_things'):
        for k in range(7):
            x = x0 + 0.03 + 1.78 * k
            box((x, 7.68, 1.2), (0.06, 2.0, 2.4), 'plaster:#f1e4d6', 0.008, col=True)
            box((x, 6.67, 1.2), (0.09, 0.05, 2.44), MAPLE, 0.006)
        for k in range(6):
            c = x0 + 0.03 + 1.78 * (k + 0.5)
            mirror(c, y1, '-y', 0.8, 2.0)
            box((c + 0.62, 8.3, 0.43), (0.42, 0.7, 0.05), MAPLE, 0.01)
            solid((c + 0.62, 8.3, 0.22), (0.42, 0.7, 0.44))
            box((c + 0.62, 8.3, 0.2), (0.36, 0.6, 0.4), f'smooth:{BLUSH}:1', 0.006)
            for j in range(3):
                tube([(c - 0.86, 7.4 + 0.25 * j, 1.75), (c - 0.79, 7.4 + 0.25 * j, 1.72), (c - 0.78, 7.4 + 0.25 * j, 1.77)], 0.006, GOLD, 6)
            drape(H, f"cloth:{(ROSE, '#c97a88')[k % 2]}", c - 0.85, 6.66, c + 0.85, 6.66, (0.35, 1.0, 0.3, 0.4, 1.0, 0.3)[k], k % 2)
            with at(c, 6.66, 2.72):
                box((0, 0.005, 0), (0.2, 0.02, 0.2), GOLD, 0.004)
                pic(f'n{k}', (0, -0.0065, 0), 0.18)
        hanging_piece(x0 + 0.13, 7.65, 1.75, 'dress', '#2f6f78', 90)
        hanging_piece(x0 + 0.13 + 1.78 * 3, 7.4, 1.75, 'jacket', '#e0a93a', 90)
        rail(-1.6, 7.7, 1.5, 90, 1.5, 77, ('shirt', 'dress', 'jacket'))
        box((-4.4, y0 + 0.26, 0.44), (2.4, 0.48, 0.1), f'cloth:{ROSE}', 0.03)
        for s in (-1, 1):
            box((-4.4 + s * 1.05, y0 + 0.26, 0.2), (0.05, 0.42, 0.4), GOLD, 0.006)
        solid((-4.4, y0 + 0.26, 0.24), (2.4, 0.48, 0.48))
        framed('look1', -5.2, y0, 1.75, 0.7, '+y', GOLD)
        framed('look0', -3.7, y0, 1.75, 0.7, '+y', GOLD)
        thing('plant', -12.2, y0 + 0.4, 0, 0, 1.1)
        mirror(x1, 5.7, '-x', 1.2)


def stock():
    x0, y0, x1, y1 = -0.9 + IN, 4.58 + IN, 12.7, 8.7
    room('stock', x0, y0, x1, y1, H, 'concrete:#aaa69c', [(1.1, 'plaster:#b9a49a'), (H, 'plaster:#f1e9de')], ceiling='plaster:#f1ece2', rail=MAPLE)
    with into('stock_lights'):
        for k, x in enumerate((1.4, 5.0, 8.6, 11.6)):
            tube_lamp(x, 6.6, H - 0.35, H, 0, 1.5, 62, f'stock_{k}' if k % 2 == 0 else None)
    with into('stock_things'):
        for k in range(3):
            x = 0.25 + 1.86 * k
            for j, z in enumerate(shelf(x, y1 - 0.27, 0, 1.8, 0.5, 2.4, 5)[:-1]):
                for i in range(4):
                    if (i + j * 3 + k) % 5 == 0:
                        thing('cardboard-box', x - 0.6 + 0.42 * i, y1 - 0.28, z, 4 * i - 6, 0.85)
                    else:
                        n = 4 + (i * j + k) % 5
                        folded(x - 0.62 + 0.42 * i, y1 - 0.28, z, n, 0, k * 40 + j * 9 + i)
        for k in range(2):
            rail(2.0 + 2.3 * k, 6.1, 2.0, 0, 1.6, 90 + k, ('coat', 'dress', 'jacket'))
        # the mending corner: sewing machine, thread, iron
        with at(11.3, y0 + 0.4, 0, 180):
            table(0, 0, 1.7, 0.75, 0.76)
            with at(0.2, 0.02, 0.76):
                box((0, 0, 0.03), (0.44, 0.18, 0.06), 'gloss:#f1ece0:1', 0.012)
                box((0.17, 0, 0.17), (0.1, 0.14, 0.24), 'gloss:#f1ece0:1', 0.02)
                box((0.0, 0, 0.27), (0.42, 0.12, 0.1), 'gloss:#f1ece0:1', 0.025)
                box((-0.17, 0, 0.19), (0.08, 0.11, 0.12), 'gloss:#f1ece0:1', 0.015)
                cyl((-0.17, 0, 0.1), 0.005, 0.08, STEEL, seg=6, bevel=0)
                cyl((0.235, 0, 0.25), 0.05, 0.02, STEEL, 'x', 18)
                cyl((0.06, 0, 0.35), 0.018, 0.06, f'cloth:{ROSE}', seg=10)
                box((-0.17, -0.02, 0.066), (0.3, 0.4, 0.006), f'cloth:{SEA}', 0.002)
            for k in range(8):
                cyl((-0.68 + 0.075 * (k % 4), 0.2 - 0.09 * (k // 4), 0.79), 0.02, 0.06, f'cloth:{TONES[k]}', seg=10)
        thing('office-chair', 11.1, 6.3, 0, 20)
        board(11.3, y0, 1.7, 1.5, 0.9, '+y')
        pinned(['sketch0', 'note0', 'sketch1', 'note1', 'sketch2', 'note2'], 11.3, y0, 1.7, 1.4, 0.8, '+y', 0.24, 2)
        with at(x1 - 0.45, 7.3, 0, 90):                         # ironing board
            loft([(0, 0, 0.88, 0.62, 0.17), (0, 0, 0.91, 0.63, 0.18)], 'cloth:#cfe0de', 24, smooth=1)
            for s in (-1, 1):
                tube([(s * 0.42, 0.12, 0), (0, 0, 0.45), (-s * 0.36, 0, 0.88)], 0.012, STEEL, 6)
            loft([(0.32, 0, 0.925, 0.11, 0.055), (0.32, 0, 0.965, 0.09, 0.045), (0.3, 0, 0.98, 0.05, 0.03)], 'gloss:#2f6f78:1', 14, smooth=1)
            tube([(0.23, 0, 0.98), (0.25, 0, 1.03), (0.37, 0, 1.03), (0.38, 0, 0.975)], 0.012, DARK, 8)
            solid((0, 0, 0.45), (1.25, 0.36, 0.92))
        for k in range(4):
            cyl((x0 + 0.12 + 0.13 * (k % 2), y0 + 0.2 + 0.14 * (k // 2), 0.7), 0.055, 1.4, f'cloth:{TONES[k * 2 + 1]}', seg=14)
        solid((x0 + 0.2, y0 + 0.28, 0.7), (0.36, 0.4, 1.4))
        workdesk(6.4, y1 - 0.5, 0, 21, 'records', wide=1.4, top=MAPLE)
        lockers(5.7, y0 + 0.26, 4, 180, 0.36, 1.9, 0.48, '#c9a89c')
        nameplate('s_exit', 9, y1, '-y', 2.5, 0.6)
        extinguisher(10.4, y1, 0.75, '-y')
        bin_(9.6, y0 + 0.3)


def everything():
    sheet('clothes_signs')
    windows()
    doorways()
    for part in (salon, fitting, stock):
        part()
