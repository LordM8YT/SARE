"""What SARE's people wear: every face, hairstyle, piece of clothing and prop,
by body (`M`, `F`), slot and number. The numbers are what scripts use, so new
things go last. The names are in docs/content-packs.md."""
import numpy as np


from cloth import Cloth, band, bumps, clip, fit, grey, islands, joined, picture, rim, shape, shell, spots, take, text, thin
from human import Part

NAVY, WHITE, BLACK, GOLD = (0.075, 0.095, 0.16), (0.86, 0.86, 0.85), (0.045, 0.045, 0.05), (0.86, 0.66, 0.24)
SILVER, YELLOW, GREEN = (0.80, 0.82, 0.84), (0.80, 0.86, 0.16), (0.07, 0.26, 0.20)
STAR = [(np.sin(a) * r, np.cos(a) * r) for a, r in ((k * np.pi / 6, 0.034 if k % 2 == 0 else 0.019) for k in range(12))]
CROSS = np.array([(-1, 3), (1, 3), (1, 1), (3, 1), (3, -1), (1, -1), (1, -3), (-1, -3), (-1, -1), (-3, -1), (-3, 1), (-1, 1)]) * 0.011

# The first is the everyday one that any skin colour is tinted from. Races
# and ages are shares, and `more` are details of the face.
FACES = {
    'M': [
        dict(skin={'young_caucasian_male': 0.45, 'middleage_caucasian_male': 0.55}, races={'caucasian': 1}, eyes='brown', brows='eyebrow010', hair=(0.27, 0.185, 0.125)),
        dict(skin={'young_african_male': 1}, races={'african': 1}, eyes='brown', brows='eyebrow001', hair=(0.05, 0.045, 0.04)),
        dict(skin={'young_asian_male': 1}, races={'asian': 1}, eyes='brown', brows='eyebrow002', hair=(0.06, 0.05, 0.05)),
        dict(skin={'old_caucasian_male': 1}, races={'caucasian': 1}, age=0.92, eyes='lightblue', brows='eyebrow012', hair=(0.55, 0.54, 0.52),
             more={'nose/nose-hump-incr': 0.6, 'nose/nose-scale-vert-incr': 0.4}),
        dict(skin={'middleage_african_male': 1}, races={'african': 0.7, 'caucasian': 0.3}, age=0.7, eyes='brown', brows='eyebrow010', hair=(0.06, 0.05, 0.045),
             more={'head/head-square': 0.7, 'chin/chin-width-incr': 0.5}),
        dict(skin={'middleage_asian_male': 1}, races={'asian': 0.8, 'caucasian': 0.2}, age=0.7, eyes='brown', brows='eyebrow003', hair=(0.07, 0.06, 0.055),
             more={'head/head-fat-incr': 0.6}),
        dict(skin={'young_caucasian_male2': 1}, races={'caucasian': 1}, age=0.5, eyes='blue', brows='eyebrow002', hair=(0.56, 0.42, 0.25),
             more={'nose/nose-scale-horiz-decr': 0.5, 'head/head-oval': 0.6, 'mouth/mouth-scale-horiz-incr': 0.4}),
        dict(skin={'old_african_male': 1}, races={'african': 1}, age=0.92, eyes='brown', brows='eyebrow012', hair=(0.45, 0.44, 0.43)),
    ],
    'F': [
        dict(skin={'young_caucasian_female': 1}, races={'caucasian': 1}, eyes='green', brows='eyebrow007', hair=(0.27, 0.18, 0.12)),
        dict(skin={'young_african_female': 1}, races={'african': 1}, eyes='brown', brows='eyebrow006', hair=(0.05, 0.045, 0.04)),
        dict(skin={'young_asian_female': 1}, races={'asian': 1}, eyes='brown', brows='eyebrow007', hair=(0.06, 0.05, 0.05)),
        dict(skin={'old_caucasian_female': 1}, races={'caucasian': 1}, age=0.92, eyes='grey', brows='eyebrow008', hair=(0.60, 0.59, 0.57)),
        dict(skin={'middleage_african_female': 1}, races={'african': 0.7, 'caucasian': 0.3}, age=0.68, eyes='brown', brows='eyebrow008', hair=(0.06, 0.05, 0.045),
             more={'head/head-round': 0.5}),
        dict(skin={'middleage_asian_female': 1}, races={'asian': 0.8, 'caucasian': 0.2}, age=0.68, eyes='brown', brows='eyebrow006', hair=(0.07, 0.06, 0.055),
             more={'head/head-oval': 0.5}),
        dict(skin={'young_caucasian_female2': 1}, races={'caucasian': 1}, age=0.5, eyes='blue', brows='eyebrow007', hair=(0.60, 0.46, 0.28),
             more={'nose/nose-scale-horiz-decr': 0.4, 'mouth/mouth-lowerlip-volume-incr': 0.4, 'head/head-oval': 0.4}),
        dict(skin={'middleage_caucasian_female': 1}, races={'caucasian': 0.8, 'african': 0.2}, age=0.72, eyes='brownlight', brows='eyebrow008', hair=(0.30, 0.16, 0.10),
             more={'nose/nose-hump-incr': 0.4, 'head/head-rectangular': 0.4}),
    ],
}

# Both bodies have the same list; how much of its triangles each keeps.
HAIR = [
    ('Buzz cut', 'short04'), ('Short', 'culturalibre_hair_02'), ('Quiff', 'short01'), ('Long', 'culturalibre_hair_01'),
    ('Ponytail', 'ponytail01'), ('Afro', 'afro01'), ('Bun', 'rehmanpolanski_hair_bun_brown'), ('Bob', 'bob02'), ('Braid', 'braid01'),
    ('Side parting', 'short02'), ('Fringe', 'short03'), ('Blunt bob', 'toigo_blunt_bob_with_bangs'), ('Wild', 'sonntag78_junglebook_hair'),
    ('Curled bob', 'toigo_curled_under_bob'),
]


def cloth(human, source, which, kind='cloth', plain=None, tint=None, least=None, most=None, rough=0.88, tris=5000, cut=None, weave=0.05, **more):
    """A piece of a set of clothes, ready to wear."""
    part = take(human, source, which, tris)
    if cut is not None:
        side, height = cut
        part = clip(part, lambda p: (p[:, 1] - height) * side)
    if least is not None:
        fit(human, part, *human.hips, least=least)
    if most is not None:
        fit(human, part, *human.belt, most=most)
        fit(human, part, 0, on(human, 0.40), least=0.007)
    colour, normal = part.pictures
    colour = picture(colour)
    normal = picture(normal) if normal else bumps(grey(colour), 4.0, 0.8, 10)
    out = Cloth(part, colour, normal, rough, kind)
    if plain is not None:
        out.plain(plain, weave)
    elif tint is not None:
        out.tint(tint, more.get('contrast', 1.0))
    else:
        # The weave shows as fine relief too.
        out.normal = np.clip(out.normal + (bumps(grey(out.colour), 2.5, 0.6, 5) - (0.5, 0.5, 1.0)), 0, 1).astype(np.float32)
    out.hides = part.hides
    return out


def on(human, high):
    """A height given for the man's body (1.82 m) on this one."""
    return np.interp(high, human.MAN, human.landmarks)


def two_piece(human, source, kind, least=0.016, **how):
    """The top of a set in two materials: what is under a jacket keeps its own
    colours when the jacket is dyed."""
    out = cloth(human, source, 'top', kind, least=least, **how)
    piece = islands(out.part)
    names = np.unique(piece)
    means, size = [], []
    for i in names:
        mask = out.mask(out.part.faces[piece == i])
        means.append(out.colour[mask].mean(0) if mask.any() else np.zeros(3))
        a, b, c = (out.part.points[out.part.faces[piece == i][:, k]] for k in range(3))
        size.append(np.linalg.norm(np.cross(b - a, c - a), axis=1).sum())
    means, size = np.array(means), np.array(size)
    main = means[np.argmax(size)]
    other = np.linalg.norm(means - main, axis=1) > 0.16
    if other.any() and not other.all():
        inner = np.isin(piece, names[other])
        out.also = [('cloth', out.part.keep(inner))]
        out.part = out.part.keep(~inner)
    return out


def sleeveless(human, source, kind, **how):
    """Only what is around the trunk: the sleeves are pieces of their own."""
    out = cloth(human, source, 'top', kind, least=0.016, **how)
    piece = islands(out.part)
    far = {i: np.abs(out.part.points[out.part.faces[piece == i]][..., 0].mean()) for i in np.unique(piece)}
    out.part = out.part.keep(np.isin(piece, [i for i, x in far.items() if x < 0.12]))
    arms = np.abs(human.points[out.hides][:, 0]) > human.shoulder
    out.hides = out.hides[~arms]
    return out


def shorts(human, source, length, **how):
    """Trousers cut off above the knee, a little wider at the edge."""
    out = cloth(human, source, 'legs', 'pants', cut=(1, length), most=0.012, **how)
    p = out.part
    wide = np.clip(1 - (p.points[:, 1] - length) / 0.22, 0, 1) * 0.012
    side = np.sign(p.points[:, 0])
    leg = human.heads[human.bones.index('LeftLeg')]
    away = p.points - np.stack([side * leg[0], p.points[:, 1], np.full(len(side), leg[2])], 1)
    p.points = p.points + away / np.maximum(np.linalg.norm(away, axis=1, keepdims=True), 1e-6) * wide[:, None]
    out.part = rim(p, 0.004)
    out.hides = out.hides[human.points[out.hides][:, 1] > length + 0.03]
    return out


def police_shirt(human):
    out = cloth(human, 'male_casualsuit01', 'top', plain=NAVY, tris=4600)
    y = on(human, 1.37)
    arms = band(on(human, 1.33), on(human, 1.41), (0.02, 0.025, 0.05), lambda p: np.abs(p[..., 0]) > human.shoulder + 0.03)
    return out.paint(shape(STAR, human.chest, y, GOLD), arms)


def medic_shirt(human):
    out = cloth(human, 'male_casualsuit01', 'top', plain=GREEN, tris=4600)
    low = on(human, 1.17)
    marks = [band(low, low + 0.055, YELLOW), band(low + 0.013, low + 0.042, SILVER)]
    return out.paint(*marks, text('PARAMEDIC', 0, on(human, 1.39), 0.041, WHITE, back=True), shape(CROSS, human.chest, on(human, 1.37), WHITE))


def medic_trousers(human):
    out = cloth(human, 'male_casualsuit01', 'legs', plain=(0.05, 0.12, 0.10), most=0.012, tris=5200)
    low = on(human, 0.36)
    return out.paint(band(low, low + 0.055, YELLOW), band(low + 0.013, low + 0.042, SILVER))


def dungarees(human, which, dirty=False):
    """One piece that is cut in two at the waist, as tops and trousers are
    changed one by one."""
    out = cloth(human, 'male_worksuit01', 'all', 'cloth' if dirty else 'top' if which == 'top' else 'pants',
                cut=(1 if which == 'top' else -1, human.waist), tris=6400)
    if dirty:
        light = grey(out.colour)
        shirt = (out.colour.min(-1) > 0.72)[..., None]
        blue = np.clip(light[..., None] * 1.25, 0, 1) * np.array((0.12, 0.17, 0.30), np.float32)
        out.colour = np.where(shirt, light[..., None] * np.array((0.42, 0.43, 0.45), np.float32), blue).astype(np.float32)
        out.paint(spots((0.03, 0.028, 0.025), 0.55))
    return out


def tops(human, sex):
    """By number: what is worn, or a function that makes it."""
    def c(*a, **k):
        return lambda: cloth(human, *a, **k)

    def two(source, **k):
        return lambda: two_piece(human, source, 'top', **k)
    every = [
        c('male_casualsuit06', 'top', 'top', plain=WHITE, least=0.016),
        c('male_casualsuit02', 'top', 'top', plain=(0.30, 0.33, 0.38), least=0.016),
        c('male_casualsuit02', 'top', 'top', plain=(0.42, 0.40, 0.37), least=0.024, weave=0.13),
        (lambda: sleeveless(human, 'male_casualsuit06', 'top', plain=WHITE)) if sex == 'M' else c('female_sportsuit01', 'top', 'top', plain=(0.16, 0.17, 0.19)),
        two('male_casualsuit05'),
    ]
    if sex == 'M':
        every += [
            two('male_elegantsuit01', rough=0.8), c('male_casualsuit01', 'top', 'top'), c('male_casualsuit03', 'top', 'top', least=0.016),
            two('toigo_male_suit_3', rough=0.8), two('toigo_male_double-breasted_suit', rough=0.8), two('toigo_suit_with_dinner_jacket', rough=0.75),
            lambda: dungarees(human, 'top'),
        ]
    else:
        every += [
            two('toigo_female_suit_2', rough=0.8, tint=(0.13, 0.13, 0.15)), c('female_elegantsuit01', 'top', 'top', least=0.016),
            two('toigo_female_suit', rough=0.8), two('toigo_female_double-breasted_suit', rough=0.8),
            c('toigo_shift_dress', 'all', 'top'), c('toigo_dress_with_tiered_skirt', 'all', 'top', tris=6500),
            c('toigo_halter_dress_knee_length', 'all', 'top'), c('toigo_cut_out_dress', 'all', 'top'), c('toigo_camisole_dress_with_full_skirt', 'all', 'top', tris=6000),
            lambda: dungarees(human, 'top'), c('male_casualsuit01', 'top', 'top'),
        ]
    every += [lambda: police_shirt(human), lambda: medic_shirt(human), lambda: dungarees(human, 'top', True)]
    return every


def trousers(human, sex):
    def c(*a, **k):
        return lambda: cloth(human, *a, most=0.012, **k)
    jeans = c('male_casualsuit06' if sex == 'M' else 'female_casualsuit01', 'legs', 'pants')
    if sex == 'M':
        every = [
            jeans, lambda: shorts(human, 'male_casualsuit06', on(human, 0.56), plain=(0.48, 0.43, 0.34)),
            c('male_casualsuit06', 'legs', 'pants', plain=(0.40, 0.36, 0.27), weave=0.08), c('male_elegantsuit01', 'legs', 'pants', rough=0.8),
            c('male_casualsuit01', 'legs', 'pants'), c('toigo_male_suit_3', 'legs', 'pants', rough=0.8),
            c('toigo_male_double-breasted_suit', 'legs', 'pants', rough=0.8), lambda: dungarees(human, 'legs'),
        ]
    else:
        every = [
            jeans, c('female_casualsuit02', 'legs', 'pants'), c('female_sportsuit01', 'legs', 'pants', plain=(0.07, 0.07, 0.08)),
            c('female_elegantsuit01', 'legs', 'pants'), c('toigo_female_suit_2', 'legs', 'pants', rough=0.8, tint=(0.13, 0.13, 0.15)),
            lambda: tights(human), c('toigo_female_suit', 'legs', 'pants', rough=0.8), c('male_casualsuit01', 'legs', 'pants'),
            lambda: dungarees(human, 'legs'),
        ]
    every += [c('male_casualsuit01', 'legs', plain=(0.055, 0.065, 0.10), tris=5200), lambda: medic_trousers(human), lambda: dungarees(human, 'legs', True)]
    return every


def tights(human):
    """Short, tight shorts: the bare legs that go under a dress."""
    y = human.points[human.faces[:, :, 0]][..., 1]
    x = np.abs(human.points[human.faces[:, :, 0]][..., 0])
    body = np.isin(human.region_of_faces, ('legs', 'torso')) & (x < human.shoulder + 0.05).all(1)
    low, high = on(human, 0.80), human.waist + 0.03
    part = shell(human, body & (y.max(1) > low - 0.03) & (y.min(1) < high + 0.02), 0.0025)
    part = clip(clip(part, lambda p: p[:, 1] - low), lambda p: high - p[:, 1])
    out = drawn(part, 'pants', (0.06, 0.06, 0.07), 0.8)
    out.hides = np.flatnonzero((human.points[:, 1] > low + 0.02) & (human.points[:, 1] < high - 0.02))
    return out


SHOES = [
    ('Trainers', 'shoes05', None), ('Black shoes', 'shoes03', None), ('Dress shoes', 'shoes04', None), ('Brown shoes', 'shoes01', None),
    ('Blue trainers', 'shoes06', None), ('Outdoor shoes', 'shoes02', None),
]


def shoes(human, number):
    _, source, _ = SHOES[number]
    out = cloth(human, source, 'all', 'shoes', rough=0.72 if number in (0, 4, 5) else 0.5, tris=2400)
    # The socks close to the skin, or they would show through tight trousers.
    fit(human, out.part, on(human, 0.155), human.waist, most=0.002)
    return out


def drawn(part, kind, rgb, rough=0.85, size=(256, 256), marks=(), weave=0.04):
    """A shell with a plain picture, wrapped around the body like a label."""
    points = part.points
    middle = (points.min(0) + points.max(0)) / 2
    angle = np.arctan2(points[:, 0] - middle[0], points[:, 2] - middle[2]) / (2 * np.pi) + 0.5
    # Triangles over the seam at the back get points of their own.
    faces, near, u = part.faces.copy(), list(range(len(points))), list(angle)
    again = {}
    for f in np.flatnonzero(np.ptp(angle[faces], 1) > 0.5):
        for k in range(3):
            i = faces[f, k]
            if angle[i] < 0.5:
                if i not in again:
                    again[i] = len(near)
                    near.append(i)
                    u.append(angle[i] + 1)
                faces[f, k] = again[i]
    u = np.array(u)
    v = 1 - (points[near][:, 1] - points[:, 1].min()) / np.ptp(points[:, 1])
    part = part.like(points[near], np.stack([(u - u.min()) / np.ptp(u), v], 1) * 0.98 + 0.01, faces, np.array(near))
    colour = np.full((size[1], size[0], 3), rgb, np.float32)
    out = Cloth(part, colour, np.full((8, 8, 3), (0.5, 0.5, 1), np.float32), rough, kind)
    out.used[:] = True
    out.plain(rgb, weave)
    out.hides = np.array([], int)
    return out.paint(*marks) if marks else out


def vest(human):
    """A vest with pockets that goes over a shirt."""
    p = human.points[human.faces[:, :, 0]]
    low, high = on(human, 1.09), on(human, 1.47)
    inside = np.isin(human.region_of_faces, ('torso',)) & (np.abs(p[..., 0]) < human.shoulder - 0.012).all(1)
    body = inside & (p[..., 1].max(1) > low - 0.03) & (p[..., 1].min(1) < high + 0.03)
    # Shirts hang further out behind.
    part = shell(human, body, 0.036 + 0.024 * np.clip(-human.normals[:, 2], 0, 1), 6)
    # Lower in front of the throat than on the shoulders.
    part = clip(clip(part, lambda p: p[:, 1] - low), lambda p: high - np.clip(1 - np.abs(p[:, 0]) / 0.085, 0, 1) * 0.10 - p[:, 1])
    out = drawn(rim(part, 0.022), 'cloth', (0.045, 0.05, 0.06), 0.9, (1024, 512))
    place, facing = out.where()
    height = np.zeros(out.colour.shape[:2], np.float32)
    front = facing[..., 2] > 0.2
    for x in (-0.09, 0.0, 0.09):
        pocket = front & (np.abs(place[..., 0] - x) < 0.037) & (np.abs(place[..., 1] - on(human, 1.16)) < 0.045)
        height[pocket] = 1
        out.colour[pocket & (place[..., 1] > on(human, 1.16) + 0.018)] *= 1.5
    webbing = np.sin(np.nan_to_num(place[..., 1]) * 2 * np.pi / 0.038) > 0.55
    height += 0.25 * webbing
    out.colour[webbing] *= 1.22
    from scipy import ndimage
    dy, dx = np.gradient(ndimage.gaussian_filter(height, 1.2) * 3)
    n = np.dstack([-dx, dy, np.ones_like(dx)])
    out.normal = (n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5).astype(np.float32)
    label = lambda high, back: [text('POLICE', 0, on(human, high), 0.045, WHITE, back=back)]  # noqa: E731
    return out.paint(*label(1.315, False), *label(1.36, True))


def above_brim(human, points):
    """How far points are above the line where a hat ends."""
    (front, high), (back, low) = human.brim
    return points[:, 1] - (low + (points[:, 2] - back) / (front - back) * (high - low))


def cap(human, rgb, words=None, badge=False):
    part = shell(human, human.region_of_faces == 'head', 0.013, 3)
    keep = part.keep((part.normals[part.faces] * (part.points[part.faces] - human.skull)).sum(-1).min(1) > 0)
    dome = clip(keep, lambda p: above_brim(human, p) - 0.004)
    piece = islands(dome)
    names, count = np.unique(piece, return_counts=True)
    dome = rim(dome.keep(piece == names[np.argmax(count)]), 0.006)
    # The peak: a bent sheet from ear to ear, thick enough to see from below.
    edge = dome.points[np.abs(above_brim(human, dome.points) - 0.004) < 0.002]
    centre, wide = edge.mean(0), np.ptp(edge, 0) / 2
    angle, reach = np.meshgrid(np.linspace(-1.05, 1.05, 17), np.linspace(0, 1, 5))
    out = (1 - (np.abs(angle) / 1.05) ** 2.5) * 0.072 * reach
    x = np.sin(angle) * (wide[0] + out * 0.35)
    z = centre[2] + np.cos(angle) * wide[2] + out
    points = np.stack([x + centre[0], np.zeros_like(x), z], -1).reshape(-1, 3)
    points[:, 1] = -above_brim(human, points) + 0.006 - (np.abs(x) ** 2 * 1.6 + out * 0.25).reshape(-1)
    n = np.arange(4 * 17).reshape(4, 17)[:, :-1].reshape(-1)
    top = np.concatenate([np.c_[n, n + 17, n + 18], np.c_[n, n + 18, n + 1]])
    points = np.r_[points, points - (0, 0.004, 0)]
    faces = np.r_[top, top[:, ::-1] + 85]
    lip = np.arange(68, 84)
    faces = np.r_[faces, np.c_[lip, lip + 85, lip + 86], np.c_[lip, lip + 86, lip + 1]]
    joints = np.zeros((len(points), 4), int)
    joints[:, 0] = human.bones.index('Head')
    weights = np.tile([1.0, 0, 0, 0], (len(points), 1))
    peak = Part('peak', points, np.zeros((len(points), 2)), faces, joints, weights, None)
    dome.joints, dome.weights = np.repeat(joints[:1], len(dome.points), 0), np.repeat(weights[:1], len(dome.points), 0)
    whole = joined([dome, peak])
    marks = []
    y = human.brim[0][1] + 0.045
    if words:
        marks.append(text(words, 0, y, 0.022, WHITE))
    if badge:
        marks.append(shape(np.array(STAR) * 0.75, 0, y, GOLD))
    return drawn(whole, 'cloth' if words or badge else 'top', rgb, 0.88, (512, 256), marks)


def fedora(human):
    return cloth(human, 'fedora01', 'all', 'top', rough=0.92, tris=1244)


def glasses(human, frame, lens):
    """Glasses in front of the eyes, with bars back to the ears."""
    points, faces, light = [], [], []

    def sheet(grid, dark):
        rows, columns = grid.shape[:2]
        start = len(points)
        points.extend(grid.reshape(-1, 3))
        light.extend([dark] * rows * columns)
        n = (np.arange((rows - 1) * columns).reshape(rows - 1, columns)[:, :-1] + start).reshape(-1)
        both = np.concatenate([np.c_[n, n + columns, n + columns + 1], np.c_[n, n + columns + 1, n + 1]])
        faces.extend(both), faces.extend(both[:, ::-1])
    left, right = human.eyes
    out = human.face_out
    for eye in (left, right):
        side = np.sign(eye[0])
        round_, far = np.meshgrid(np.linspace(0, 2 * np.pi, 21), np.linspace(0, 1, 4))

        def oval(share):
            c, s = np.cos(round_), np.sin(round_)
            x = np.sign(c) * np.abs(c) ** 0.7 * 0.029 * share
            y = np.sign(s) * np.abs(s) ** 0.75 * 0.022 * share - 0.004
            z = 0.029 + out - (x * side + 0.029) ** 2 * 3.0
            return np.stack([eye[0] + side * 0.003 + x, eye[1] + y, eye[2] + z], -1)
        sheet(oval(far * 0.93), 1)
        sheet(oval(0.93 + far * 0.10) + (0, 0, 0.0012), 0)
        ear = human.ear
        a = np.array([eye[0] + side * 0.031, eye[1] + 0.006, eye[2] + 0.029 + out - 0.0105])
        b = np.array([side * ear[0], ear[1], ear[2]])
        t = np.linspace(0, 1, 6)[:, None]
        way = a + (b - a) * t
        way[:, 0] = a[0] + (b[0] - a[0]) * np.sqrt(t[:, 0])
        sheet(np.stack([way - (0, 0.0025, 0), way + (0, 0.0025, 0)]), 0)
    a, b = left + (-0.026, 0.004, 0.028 + out), right + (0.026, 0.004, 0.028 + out)
    sheet(np.stack([a + (b - a) * np.linspace(0, 1, 4)[:, None] + (0, h, 0) for h in (-0.002, 0.002)]), 0)
    points = np.array(points)
    joints = np.zeros((len(points), 4), int)
    joints[:, 0] = human.bones.index('Head')
    uvs = np.stack([np.where(np.array(light) == 1, 0.75, 0.25), np.full(len(light), 0.5)], 1)
    part = Part('glasses', points, uvs, np.array(faces), joints, np.tile([1.0, 0, 0, 0], (len(points), 1)), None)
    colour = np.zeros((8, 16, 3), np.float32)
    colour[:, :8], colour[:, 8:] = frame, lens
    made = Cloth(part, colour, np.full((8, 8, 3), (0.5, 0.5, 1), np.float32), 0.12)
    made.colour, made.normal, made.used = colour, None, np.ones((8, 16), bool)
    part.uvs = uvs
    made.hides = np.array([], int)
    return made


def mask(human, whole):
    """A balaclava, or a scarf over nose and mouth."""
    p = human.points[human.faces[:, :, 0]]
    middle = p.mean(1)
    eye = human.eyes[0]
    head = human.region_of_faces == 'head'
    front = middle[:, 2] > eye[2] - 0.045
    if whole:
        hole = front & (np.abs(middle[:, 1] - eye[1]) < 0.021) & (np.abs(middle[:, 0]) < 0.062)
        part = shell(human, head & human.outside & ~hole, human.face_out_all + 0.004, 1)
    else:
        part = shell(human, head & human.outside, human.face_out_all + 0.006, 5)
        part = clip(part, lambda p: eye[1] - 0.022 - p[:, 1] - np.clip((eye[2] - p[:, 2]) * 0.2, 0, 0.02))
    piece = islands(part)
    names, count = np.unique(piece, return_counts=True)
    part = part.keep(piece == names[np.argmax(count)])
    return drawn(thin(part, 0.6), 'cloth' if whole else 'top', (0.05, 0.05, 0.055) if whole else (0.45, 0.09, 0.09), 0.9, (512, 512), weave=0.12)


def backpack(human):
    """A backpack with its two straps."""
    grid = np.linspace(-1, 1, 9)
    points, faces = [], []
    for axis in range(3):
        for sign in (1, -1):
            a, b = np.meshgrid(grid, grid)
            p = np.zeros((81, 3))
            p[:, axis], p[:, (axis + 1) % 3], p[:, (axis + 2) % 3] = sign, a.reshape(-1), b.reshape(-1)
            n = (np.arange(72).reshape(8, 9)[:, :-1]).reshape(-1) + len(points)
            two = np.concatenate([np.c_[n, n + 1, n + 10], np.c_[n, n + 10, n + 9]])
            faces.extend(two if sign > 0 else two[:, ::-1])
            points.extend(p)
    p = np.array(points)
    p = p / (np.abs(p) ** 6).sum(1, keepdims=True) ** (1 / 6)
    back = human.points[human.trunk_index]
    spine = back[(np.abs(back[:, 0]) < 0.05) & (np.abs(back[:, 1] - on(human, 1.32)) < 0.1), 2].min()
    size = np.array((0.145, 0.215, 0.075))
    p = p * size * np.stack([np.ones(len(p)), np.ones(len(p)), 1 - 0.25 * p[:, 1]], 1)
    p += (0, on(human, 1.29), spine - 0.095)
    joints = np.zeros((len(p), 4), int)
    joints[:, 0] = human.bones.index('Spine2')
    box = Part('bag', p, np.zeros((len(p), 2)), np.array(faces), joints, np.tile([1.0, 0, 0, 0], (len(p), 1)), None)
    middle = human.points[human.faces[:, :, 0]].mean(1)
    x = np.abs(middle[:, 0])
    line = human.shoulder * 0.62
    strap = (human.region_of_faces == 'torso') & (np.abs(x - line) < 0.05) & (middle[:, 1] > on(human, 1.13))
    part = shell(human, strap, 0.030, 4)
    part = rim(clip(part, lambda p: 0.022 - np.abs(np.abs(p[:, 0]) - line)), 0.01)
    return drawn(joined([box, part]), 'top', (0.10, 0.11, 0.12), 0.85, (512, 512), weave=0.08)


def gloves(human):
    out = shell(human, human.region_of_faces == 'hands', 0.0022)
    return drawn(thin(out, 0.4), 'cloth', (0.05, 0.05, 0.055), 0.6, (128, 128))


def watch(human):
    """On the left wrist."""
    a, b = human.heads[human.bones.index('LeftForeArm')], human.heads[human.bones.index('LeftHand')]
    along = (b - a) / np.linalg.norm(b - a)
    at = b - along * 0.022
    far = (human.points[human.used] - at) @ along
    ring = human.points[human.used][np.abs(far) < 0.012]
    ring = ring[np.linalg.norm(ring - at, axis=1) < 0.06]
    hand = human.heads[human.bones.index('LeftHandMiddle1')], human.heads[human.bones.index('LeftHandIndex1')], human.heads[human.bones.index('LeftHandPinky1')]
    across = hand[1] - hand[2]
    across -= along * (across @ along)
    across /= np.linalg.norm(across)
    up = np.cross(across, along)
    up *= np.sign(up[1]) or 1
    flat = ring - at
    middle = at + across * ((flat @ across).max() + (flat @ across).min()) / 2 + up * ((flat @ up).max() + (flat @ up).min()) / 2
    rx, ry = np.ptp(flat @ across) / 2 + 0.003, np.ptp(flat @ up) / 2 + 0.003
    angle = np.linspace(0, 2 * np.pi, 25)
    points, faces, uvs = [], [], []

    def tube(rows, v):
        start = len(points)
        for r in rows:
            points.extend(r)
            uvs.extend([(v, 0.5)] * len(r))
        k = len(rows[0])
        for j in range(len(rows) - 1):
            n = np.arange(k - 1) + start + j * k
            faces.extend(np.concatenate([np.c_[n, n + k, n + k + 1], np.c_[n, n + k + 1, n + 1]]))

    def loop(out, w):
        return middle + along * w + np.outer(np.cos(angle) * (rx + out), across) + np.outer(np.sin(angle) * (ry + out), up)
    tube([loop(-0.002, -0.009), loop(0.0015, -0.009), loop(0.0015, 0.009), loop(-0.002, 0.009)], 0.17)
    top = middle + up * ry

    def disc(r, h):
        return top + up * h + np.outer(np.cos(angle) * r, across) + np.outer(np.sin(angle) * r, along)
    tube([disc(0.019, -0.004), disc(0.019, 0.006), disc(0.0165, 0.0075)], 0.5)
    tube([disc(0.0165, 0.007), disc(0.0001, 0.007)], 0.83)
    points, faces = np.array(points), np.array(faces)
    # Every side seen from outside.
    tri = points[faces]
    outward = ((tri.mean(1) - middle) * np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])).sum(1) < 0
    faces[outward] = faces[outward][:, ::-1]
    joints = np.zeros((len(points), 4), int)
    joints[:, 0] = human.bones.index('LeftForeArm')
    part = Part('watch', points, np.array(uvs), faces, joints, np.tile([1.0, 0, 0, 0], (len(points), 1)), None)
    colour = np.zeros((8, 24, 3), np.float32)
    colour[:, :8], colour[:, 8:16], colour[:, 16:] = (0.05, 0.045, 0.04), (0.72, 0.73, 0.75), (0.09, 0.11, 0.16)
    made = Cloth(part, colour, None, 0.3)
    made.colour, made.used, part.uvs = colour, np.ones((8, 24), bool), np.array(uvs, float)
    made.hides = np.array([], int)
    return made


# Outfits: a list of (slot, number, texture) for each body, from 1.
def outfits(sex):
    # Where the uniforms start among the tops and the trousers.
    top, legs = (12, 8) if sex == 'M' else (16, 9)
    police = [('jbib', top), ('lowr', legs), ('feet', 1), ('task', 1), ('p_head', 1)]
    medic = [('jbib', top + 1), ('lowr', legs + 1), ('feet', 1)]
    mechanic = [('jbib', top + 2), ('lowr', legs + 2), ('feet', 5), ('p_head', 0, 1)]
    if sex == 'M':
        return [[('jbib', 4), ('lowr', 0), ('feet', 3)], police, mechanic, medic, [('jbib', 5), ('lowr', 3), ('feet', 2)]]
    return [[('jbib', 4), ('lowr', 0), ('feet', 0)], medic, [('jbib', 5), ('lowr', 4), ('feet', 2)], police, mechanic]
