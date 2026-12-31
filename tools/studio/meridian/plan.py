"""The plan of SARE RP Port Meridian: coast, heights, roads, districts and lots.

Everything else in this folder reads this file, so the ground, the buildings
and the roleplay places agree on where things are. Pack metres: x east,
y north, z up, sea level at 0. Original design: no real or game map is copied.

    python3 tools/studio/meridian/plan.py out.png      # draw the plan
"""
import functools
import math
import sys

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

HALF = 950.0                    # the playable square is 1900 m across
CITY = 6.0                      # height of the low city above the sea

# --- Coast ---------------------------------------------------------------------
# Land lies inside this line; it runs on past the playable square to the north
# and east, where the backdrop mountains start.
QUAY_Z = 3.4
MARINA = (10, -665, 185, -560)  # basin cut into the south coast
LAND = Polygon([(-880, 2800), (-900, 700), (-880, 480), (-850, 250), (-825, 60), (-835, -120),
                (-800, -290), (-735, -440), (-625, -560), (-480, -632), (-300, -660), (-120, -668), (0, -665),
                (10, -665), (10, -560), (185, -560), (185, -665), (240, -665), (240, -710), (930, -710),
                (1000, -760), (2800, -900), (2800, 2800)])
BEACH_WIDTH = 62.0              # sand from the water's edge inland, west of the marina


def _smooth(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# --- Roads ---------------------------------------------------------------------
# class -> (carriageway width, pavement width each side, lanes each way)
CLASSES = {
    'boulevard': (25.0, 5.5, 2),    # planted median 3 m, two lanes and parking
    'avenue': (17.0, 4.5, 2),
    'street': (12.0, 3.5, 1),       # parking bays both sides
    'coast': (13.0, 4.0, 1),
    'hill': (8.5, 0.0, 1),
    'lane': (8.0, 2.0, 1),
    'dirt': (7.0, 0.0, 1),
    'alley': (5.0, 0.0, 1),
}


def r(name, kind, *points):
    return {'name': name, 'kind': kind, 'points': [tuple(map(float, p)) for p in points]}


ROADS = [
    # Downtown and the spine from the marina to the hills
    r('Meridian Boulevard', 'boulevard', (-60, -590), (-60, 330)),
    r('Union Street', 'street', (90, -540), (90, 330)),
    r('Kestrel Street', 'street', (230, -640), (230, 330)),
    r('Foundry Street', 'street', (370, -540), (370, 330)),
    r('Harbor Avenue', 'avenue', (520, -640), (520, 330)),
    r('Commerce Avenue', 'avenue', (-60, -180), (900, -180)),
    r('Third Street', 'street', (-615, -100), (-480, -65), (-350, -60), (-60, -60), (900, -60)),
    r('Plaza Street', 'street', (-615, 60), (-480, 70), (-350, 70), (-60, 70), (900, 70)),
    r('Fifth Street', 'street', (-60, 200), (520, 200)),
    r('Northgate Avenue', 'avenue', (-350, 330), (-60, 330), (520, 330)),
    # Southside
    r('Willow Street', 'street', (-60, -340), (520, -340)),
    r('Cypress Street', 'street', (-60, -440), (520, -440)),
    r('Dockside Street', 'street', (-60, -540), (520, -540)),
    # Midtown, round the park
    r('Linden Street', 'street', (-350, -300), (-350, 330)),
    r('Arcade Street', 'street', (-205, -180), (-205, 70)),
    r('Market Street', 'street', (-60, -180), (-205, -180), (-350, -180), (-500, -200), (-600, -225), (-718, -262)),
    # Palm Shore, along the beach
    r('Ocean Drive', 'coast', (-60, -590), (-250, -580), (-420, -548), (-550, -492), (-650, -390), (-712, -262),
      (-740, -100), (-745, 60), (-765, 260), (-795, 450), (-800, 540)),
    r('Second Avenue', 'street', (-60, -440), (-250, -440), (-400, -415), (-505, -345), (-575, -240), (-615, -100),
      (-615, 60), (-630, 240)),
    r('Pelican Street', 'street', (-250, -580), (-250, -440), (-250, -300)),
    r('Coral Street', 'street', (-420, -548), (-400, -415), (-350, -300)),
    r('Lagoon Street', 'street', (-550, -492), (-505, -345), (-440, -250), (-350, -180)),
    r('Sunset Street', 'street', (-250, -300), (-350, -300)),
    r('Heron Street', 'street', (-740, -100), (-615, -100)),
    r('Pier Street', 'street', (-745, 60), (-615, 60)),
    r('Dune Street', 'street', (-765, 260), (-630, 240), (-440, 225), (-350, 200)),
    # Industry and the port
    r('Forge Street', 'street', (660, -180), (660, 200)),
    r('Kiln Street', 'street', (790, -180), (790, 200)),
    r('Eastline Road', 'avenue', (900, -640), (900, 200)),
    r('Container Road', 'street', (520, -420), (900, -420)),
    r('Quay Road', 'avenue', (520, -600), (900, -600)),
    r('Anvil Street', 'street', (520, 200), (900, 200)),
    # The dry east
    r('Dust Road', 'hill', (520, 330), (590, 400), (690, 430), (800, 400), (880, 310), (900, 200)),
    r('Airfield Track', 'dirt', (690, 430), (705, 480), (700, 545)),
    r('Trailer Track', 'dirt', (590, 400), (600, 310), (690, 290), (800, 300), (880, 310)),
    # The hills
    r('Crest Drive', 'hill', (-60, 330), (-62, 400), (-30, 470), (45, 520), (70, 585), (20, 645), (-80, 665),
      (-180, 640), (-280, 680), (-390, 690), (-490, 650), (-590, 670), (-690, 640), (-760, 590), (-800, 540)),
    r('Canyon Road', 'hill', (370, 330), (385, 400), (340, 470), (250, 500), (190, 560), (120, 580), (70, 585)),
    r('Observatory Road', 'hill', (190, 560), (270, 610), (300, 690), (240, 760), (170, 765)),
    r('Vista Lane', 'lane', (-62, 400), (-160, 420), (-270, 415), (-380, 430), (-470, 420)),
    r('Orchard Lane', 'lane', (-270, 415), (-285, 500), (-370, 540), (-460, 520), (-470, 420), (-440, 330), (-440, 225)),
    r('Juniper Lane', 'lane', (-160, 420), (-165, 520), (-120, 560)),
    # The quarry in the north-east
    r('Quarry Road', 'dirt', (590, 400), (562, 450), (538, 505), (532, 560), (548, 620), (578, 662), (584, 690)),
]

# The elevated freeway: centreline points with the deck's height above the sea.
# It comes out of a tunnel in the eastern ridge and goes into one in the
# north-west hills. Two carriageways of 10.5 m, 1 m median.
FREEWAY_WIDTH = 23.0
FREEWAY = [(1010, -262, 16), (800, -262, 16), (520, -262, 16), (230, -262, 16), (0, -262, 16), (-180, -262, 16),
           (-330, -235, 16), (-440, -150, 16), (-510, -20, 16), (-540, 130, 17), (-545, 300, 22), (-585, 440, 30),
           (-660, 545, 38), (-720, 660, 44), (-730, 780, 46)]
# Ramps: from the deck down to a surface street, one lane 6 m wide. The first
# point joins the deck's edge, the last lies on the street.
RAMPS = [
    ('Harbor on-ramp', [(700, -245, 16), (640, -238, 14.5), (560, -222, 9), (529, -205, 6)]),
    ('Harbor off-ramp', [(340, -245, 16), (400, -238, 14.5), (480, -222, 9), (511, -205, 6)]),
    ('Midtown on-ramp', [(-120, -245, 16), (-160, -230, 14), (-215, -205, 9), (-260, -186, 6)]),
    ('Shore off-ramp', [(-556, 210, 19), (-572, 160, 17), (-590, 110, 11), (-606, 62, 6)]),
]


def curve(points, step=6.0):
    """Points on a smooth (centripetal-ish Catmull-Rom) curve through `points`
    of any dimension, at most `step` metres apart. Straight runs stay straight."""
    p = np.asarray(points, float)
    out = [p[0]]
    for i in range(len(p) - 1):
        p1, p2 = p[i], p[i + 1]
        d = np.linalg.norm(p2[:2] - p1[:2])

        def tangent(a, b, c):
            u, v = b - a, c - b
            lu, lv = np.linalg.norm(u[:2]) or 1.0, np.linalg.norm(v[:2]) or 1.0
            return (u / lu * lv + v / lv * lu) / (lu + lv) if lu and lv else v
        m1 = tangent(p[i - 1], p1, p2) if i else (p2 - p1) / d
        m2 = tangent(p1, p2, p[i + 2]) if i + 2 < len(p) else (p2 - p1) / d
        n = max(1, int(math.ceil(d / step)))
        for k in range(1, n + 1):
            t = k / n
            h00, h10 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t
            h01, h11 = -2 * t**3 + 3 * t**2, t**3 - t**2
            out.append(h00 * p1 + h10 * d * m1 + h01 * p2 + h11 * d * m2)
    return np.array(out)


# --- Districts -----------------------------------------------------------------
# name -> polygon. Used for style, colours and the map's labels.
DISTRICTS = {
    'Downtown': box(-60, -180, 520, 330),
    'Midtown': Polygon([(-350, -240), (-60, -240), (-60, 330), (-350, 330)]),
    'Palm Shore': Polygon([(-60, -600), (-60, -300), (-350, -300), (-440, -240), (-540, -20), (-560, 260), (-800, 270),
                           (-770, -100), (-730, -280), (-640, -440), (-450, -570), (-250, -610)]),
    'Southside': box(-60, -560, 520, -285),
    'Port': box(520, -710, 940, -290),
    'Eastworks': box(520, -240, 940, 215),
    'Dry Flats': box(530, 230, 940, 690),
    'Vista Heights': Polygon([(-60, 345), (-60, 640), (-560, 640), (-530, 345)]),
    'The Crest': Polygon([(-840, 520), (-560, 640), (-60, 640), (0, 345), (480, 345), (480, 900), (-840, 900)]),
}

# --- Lots kept for named places --------------------------------------------------
# key -> (x, y, width, depth, turn). turn 0: the front faces south (-y); the
# front is the local -y side, turned counter-clockwise by `turn` degrees. The
# ground under a lot is level.
LOTS = {
    # roleplay buildings with interiors
    'police':    (15, -120, 100, 84, 0),        # Mission-style station and a gated yard
    'hospital':  (160, 265, 112, 100, 180),
    'city_hall': (160, 128, 96, 84, 0),         # looks over the square
    'square':    (160, 5, 118, 108, 0),         # Meridian Square, where new players start
    'bank':      (272, 5, 48, 60, 270),         # its front faces the square, west
    'garage':    (300, -120, 104, 92, 0),       # multi-storey car park
    'dealer':    (-125, -118, 66, 64, 90),      # on the boulevard, faces east
    'clothes':   (-262, -20, 36, 30, 180),
    'shop_247':  (-480, -455, 40, 34, 60),
    'club':      (-680, -165, 48, 40, 270),     # beach club bar, faces the ocean
    'mechanic':  (592, -122, 84, 70, 0),
    'courier':   (600, -505, 96, 76, 0),
    'taxi':      (15, -388, 70, 60, 180),
    'fuel_south': (300, -392, 66, 52, 180),
    'fuel_east': (725, 110, 72, 52, 0),
    'fire':      (444, 135, 84, 84, 90),
    # landmarks
    'park':      (-205, 200, 246, 226, 0),
    'tower':     (300, 135, 104, 96, 0),        # the skyline's tallest
    'observatory': (112, 775, 104, 80, 0),
    'ballcourt': (160, -490, 100, 74, 0),
    'trailers':  (745, 345, 150, 70, 0),
    'airstrip':  (720, 585, 380, 60, 8),
    'letters':   (-300, 800, 230, 30, 0),       # hillside letters, face south
    'quarry':    (540, 770, 240, 250, 0),       # Ember Ridge Quarry, cut into the hill: see QUARRY
}
FREE_LOTS = ('park', 'letters', 'quarry')       # these follow the land instead of being levelled
RP_LOTS = ('police', 'hospital', 'city_hall', 'square', 'bank', 'garage', 'dealer', 'clothes', 'shop_247', 'club',
           'mechanic', 'courier', 'taxi', 'fuel_south', 'fuel_east', 'fire')
PIER = ((-745, -20), (-1010, -52), 17.0)        # root, head, width: pier with the big wheel; deck at z 6.5

# The quarry: a level floor and yard, with rock walls stepped up into the hill
# to the west. quarry.py draws it; `dig` gives its heights.
QUARRY = Polygon([(459, 812), (459, 788), (468, 758), (492, 738), (528, 727), (531, 682), (545, 674), (632, 672), (646, 690),
                  (645, 730), (630, 786), (624, 846), (588, 872), (524, 868), (480, 850)])
QUARRY_Z, BENCH, LEDGE, BENCHES = 34.0, 10.0, 9.0, 6     # floor height, a wall's height, a ledge's width, how many
MINE = (459.0, 800.0)                                   # the tunnel's mouth in the lowest wall, facing east


def dig(x, y, z):
    """The land z at x, y after the quarry was dug (and its yard filled up)."""
    x0, y0, x1, y1 = QUARRY.bounds
    r = LEDGE * BENCHES
    near = np.flatnonzero((x > x0 - r) & (x < x1 + r) & (y > y0 - r) & (y < y1 + r))
    if not len(near):
        return z
    z = z.copy()
    d = shapely.distance(QUARRY, shapely.points(x[near], y[near]))
    level = QUARRY_Z + BENCH * (np.floor(np.maximum(d - 1e-6, 0) / LEDGE) + 1)
    fill = 1 - _smooth(d / 16.0)
    old = z[near]
    old = np.where(old < QUARRY_Z, old * (1 - fill) + QUARRY_Z * fill, old)
    z[near] = np.where(d <= 0, QUARRY_Z, np.minimum(old, level))
    return z


def lot_polygon(key, grow=0.0):
    x, y, w, d, turn = LOTS[key]
    shape = box(-w / 2 - grow, -d / 2 - grow, w / 2 + grow, d / 2 + grow)
    return shapely.affinity.translate(shapely.affinity.rotate(shape, turn, origin=(0, 0)), x, y)


# --- Heights -------------------------------------------------------------------

def _value_noise(x, y, size, seed):
    x, y = np.asarray(x, float) / size, np.asarray(y, float) / size
    xi, yi = np.floor(x), np.floor(y)

    def h(i, j):
        v = np.sin(i * 127.1 + j * 311.7 + seed * 74.7) * 43758.5453
        return v - np.floor(v)
    u, v = _smooth(x - xi), _smooth(y - yi)
    return (h(xi, yi) * (1 - u) + h(xi + 1, yi) * u) * (1 - v) + (h(xi, yi + 1) * (1 - u) + h(xi + 1, yi + 1) * u) * v


def fbm(x, y, size=160.0, seed=1, octaves=4):
    total, amp, out = 0.0, 1.0, 0.0
    for k in range(octaves):
        out = out + amp * _value_noise(x, y, size / 2**k, seed + k)
        total += amp
        amp *= 0.5
    return out / total


def natural(x, y):
    """The land before roads and lots level it (metres above the sea)."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    z = np.full(np.broadcast(x, y).shape, CITY)
    z = z + 7.0 * _smooth((y + 120) / 450)                          # downtown climbs gently north
    z = np.where(True, z, z) + 0
    # the port and the south-east lie low, at quay height
    low = _smooth((x - 440) / 90) * _smooth((-300 - y) / 90)
    z = z * (1 - low) + QUAY_Z * low
    # hills in the north, broken into ridges
    n = fbm(x, y, 300, 5)
    rise = _smooth((y - 345 - 30 * np.sin(x / 140)) / 470)
    east = 1 - 0.75 * _smooth((x - 330) / 230)
    z = z + rise * east * (96 + 75 * (n - 0.5)) + rise * east * 22 * (fbm(x, y, 90, 9) - 0.5)
    # the dry east: low swells
    dry = _smooth((x - 520) / 120) * _smooth((y - 225) / 120)
    z = z + dry * (9 * fbm(x, y, 170, 21) - 2)
    return z


_LEVEL = {}


def _levelled():
    """Road centrelines with their own heights, and lots with theirs."""
    if _LEVEL:
        return _LEVEL
    from scipy import sparse
    from scipy.sparse.linalg import spsolve
    from scipy.spatial import cKDTree
    pts, half, ids, stiff = [], [], [], []
    for k, road in enumerate(ROADS):
        c = curve(road['points'], 8.0)
        w, p, _ = CLASSES[road['kind']]
        pts.append(c[:, :2])
        half.append(np.full(len(c), w / 2 + p + 1.0))
        ids.append(np.full(len(c), k))
        stiff.append(np.full(len(c), 0.0025 if road['kind'] in ('hill', 'dirt', 'lane') else 0.03))
    p, half, ids, pull = map(np.concatenate, (pts, half, ids, stiff))
    goal = natural(p[:, 0], p[:, 1])
    for key in LOTS:                                # roads meet the lots they touch
        if key in FREE_LOTS:
            continue
        x, y = LOTS[key][:2]
        inside = shapely.contains(lot_polygon(key, 14.0), shapely.points(p))
        level = float(natural(x, y))
        goal[inside], pull[inside] = level, 1.0
    inside = shapely.contains(QUARRY.buffer(8), shapely.points(p))
    goal[inside], pull[inside] = QUARRY_Z, 1.0
    # One network: neighbours along a road, and roads that meet, pull each
    # other level. Solving it gives gentle climbs without steps at junctions.
    i = np.flatnonzero(ids[:-1] == ids[1:])
    links = [np.column_stack([i, i + 1])]
    tree = cKDTree(p)
    near = tree.query_pairs(11.0, output_type='ndarray')
    links.append(near[ids[near[:, 0]] != ids[near[:, 1]]])
    e = np.vstack(links)
    n = len(p)
    power = np.r_[np.ones(len(links[0])), np.full(len(links[1]), 6.0)] * 1.0
    adj = sparse.coo_matrix((power, (e[:, 0], e[:, 1])), shape=(n, n))
    adj = adj + adj.T
    lap = sparse.diags(np.asarray(adj.sum(1)).ravel()) - adj
    z = spsolve((lap + sparse.diags(pull)).tocsc(), pull * goal)
    _LEVEL.update(pts=p, z=z, half=half, tree=tree)
    _LEVEL['lots'] = {}
    for key, (x, y, w, d, turn) in LOTS.items():
        if key in FREE_LOTS:
            continue
        _LEVEL['lots'][key] = float(natural(x, y))
    return _LEVEL


def _road_blend(x, y):
    lv = _LEVEL
    base = natural(x, y)
    d, i = lv['tree'].query(np.column_stack([x, y]), k=12)
    near = d - lv['half'][i]
    w = np.exp(-np.maximum(near, 0) / 5.0) / (1 + d) ** 2
    z = (w * lv['z'][i]).sum(1) / np.maximum(w.sum(1), 1e-12)
    t = 1 - _smooth(near.min(1) / 26.0)
    return base * (1 - t) + z * t


def height(x, y):
    """The ground's height at x, y (arrays or numbers): the surface roads, lots
    and grass share. Beach and sea bed included. Pavements stand 0.15 higher."""
    scalar = np.isscalar(x) and np.isscalar(y)
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    shape = x.shape
    x, y = x.ravel(), y.ravel()
    lv = _levelled()
    z = _road_blend(x, y)
    for key, level in lv['lots'].items():
        lx, ly, w, d, turn = LOTS[key]
        a = math.radians(-turn)
        u = (x - lx) * math.cos(a) - (y - ly) * math.sin(a)
        v = (x - lx) * math.sin(a) + (y - ly) * math.cos(a)
        out = np.hypot(np.maximum(np.abs(u) - w / 2, 0), np.maximum(np.abs(v) - d / 2, 0))
        t = 1 - _smooth(out / (4.0 if key in RP_LOTS else 16.0))
        z = z * (1 - t) + level * t
    z = dig(x, y, z)
    # coast: d > 0 inland
    pts = shapely.points(x, y)
    d = shapely.distance(pts, LAND.exterior) * np.where(shapely.contains(LAND, pts), 1.0, -1.0)
    quay = x > -10                                      # walls, no beach
    dr, i = lv['tree'].query(np.column_stack([x, y]))
    room = np.maximum(dr - lv['half'][i] - 2, 0)        # the sand stops at the promenade
    beach = _smooth(d / np.minimum(BEACH_WIDTH, np.maximum(d, 0) + room + 1e-3))
    sandy = np.where(d > 0, 0.25 + (z - 0.25) * beach, np.maximum(-9.0, 0.25 + d * 0.09))
    walled = np.where(d > 0, z, -8.0)
    z = np.where(quay, walled, sandy)
    return float(z[0]) if scalar else z.reshape(shape)


# --- Shapes others need ----------------------------------------------------------

@functools.lru_cache(None)
def carriageways():
    """Union of every surface road, with rounded street corners."""
    parts = [LineString(curve(q['points'], 6.0)[:, :2]).buffer(CLASSES[q['kind']][0] / 2, cap_style='round')
             for q in ROADS]
    return unary_union(parts).buffer(5).buffer(-5)


@functools.lru_cache(None)
def pavements():
    """Pavements: strips along the roads that have one, outside carriageways."""
    parts = [LineString(curve(q['points'], 6.0)[:, :2]).buffer(CLASSES[q['kind']][0] / 2 + CLASSES[q['kind']][1])
             for q in ROADS if CLASSES[q['kind']][1]]
    return unary_union(parts).buffer(2).buffer(-2).difference(carriageways())


@functools.lru_cache(None)
def freeway():
    return LineString(curve(FREEWAY, 6.0)[:, :2]).buffer(FREEWAY_WIDTH / 2, cap_style='flat')


@functools.lru_cache(None)
def ramps():
    return unary_union([LineString(curve(p, 4.0)[:, :2]).buffer(3.6) for _, p in RAMPS])


@functools.lru_cache(None)
def blocks():
    """City blocks: the ground between roads and pavements, inside the coast and
    the playable square, biggest first. Freeway and lots are NOT cut out."""
    ground = box(-HALF, -HALF, HALF, HALF).intersection(LAND)
    rest = ground.difference(unary_union([carriageways(), pavements()]))
    return sorted((g for g in getattr(rest, 'geoms', [rest]) if g.area > 60), key=lambda g: -g.area)


def taken(exclude=()):
    """Ground no ordinary building may touch: roads, pavements, the freeway and
    its ramps (with clearance) and every lot except `exclude`."""
    return unary_union([carriageways(), pavements(), freeway().buffer(5), ramps().buffer(3)]
                       + [lot_polygon(k, 2.0) for k in LOTS if k not in exclude])


def district_at(x, y):
    p = Point(x, y)
    return next((name for name, shape in DISTRICTS.items() if shape.contains(p)), None)


def draw(path, scale=1.0):
    from PIL import Image, ImageDraw
    n = int(2 * 1000 * scale)
    img = Image.new('RGB', (n, n), (74, 132, 168))
    d = ImageDraw.Draw(img)

    def px(c):
        return [((x + 1000) * scale, (1000 - y) * scale) for x, y in c]

    def fill(shape, colour):
        for g in getattr(shape, 'geoms', [shape]):
            if g.geom_type == 'Polygon' and not g.is_empty:
                mask = Image.new('L', (n, n))
                m = ImageDraw.Draw(mask)
                m.polygon(px(g.exterior.coords), fill=255)
                for hole in g.interiors:
                    m.polygon(px(hole.coords), fill=0)
                img.paste(colour, mask=mask)
    fill(LAND.intersection(box(-1000, -1000, 1000, 1000)), (196, 190, 160))
    tint = dict(zip(DISTRICTS, [(170, 175, 190), (190, 180, 170), (225, 205, 165), (205, 175, 150), (160, 165, 170),
                                (175, 170, 160), (215, 190, 140), (165, 190, 140), (140, 170, 115)]))
    for name, shape in DISTRICTS.items():
        fill(shape.intersection(LAND), tint[name])
    fill(pavements(), (222, 220, 214))
    fill(carriageways(), (92, 94, 98))
    for key in LOTS:
        fill(lot_polygon(key), (214, 120, 90) if key in RP_LOTS else (120, 170, 110))
    fill(freeway(), (60, 62, 70))
    fill(ramps(), (110, 80, 120))
    (a, b, w) = PIER
    fill(LineString([a, b]).buffer(w / 2), (150, 110, 80))
    d = ImageDraw.Draw(img)
    for key, (x, y, *_rest) in LOTS.items():
        d.text(px([(x - 25, y + 5)])[0], key, fill=(20, 20, 20))
    for name, shape in DISTRICTS.items():
        c = shape.centroid
        d.text(px([(c.x - 30, c.y + 30)])[0], name.upper(), fill=(120, 20, 20))
    img.save(path)


if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'plan.png'
    draw(out)
    c = np.linspace(-HALF, HALF, 20)
    gx, gy = np.meshgrid(c, c[::-1])
    print(np.round(height(gx, gy)).astype(int))
    for q in ROADS:                                     # steepest climb of every road
        p = curve(q['points'], 8.0)
        z = height(p[:, 0], p[:, 1])
        grade = np.max(np.abs(np.diff(z)) / np.hypot(*np.diff(p[:, :2], axis=0).T))
        if grade > 0.1:
            print(f"{q['name']}: {grade:.0%} steep")
    cw = unary_union([carriageways(), pavements(), freeway(), ramps()])
    for key in LOTS:
        over = lot_polygon(key).intersection(cw).area
        if over > 1:
            print(f'lot {key} overlaps roads by {over:.0f} m2')
    ks = list(LOTS)
    for i, a in enumerate(ks):
        for b in ks[i + 1:]:
            over = lot_polygon(a).intersection(lot_polygon(b)).area
            if over > 1:
                print(f'lots {a} and {b} overlap by {over:.0f} m2')
