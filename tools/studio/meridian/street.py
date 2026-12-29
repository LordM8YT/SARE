"""Everything that stands along the streets and on the hills: trees and plants,
lamps, signs and benches, parked cars. Nearly all are props (small models with
levels of detail, placed many times) and rules decide where each one goes.

The file runs from small to large:
  1. atlases     one picture per family of props, painted here
  2. plants      palms, trees, bushes
  3. furniture   lamps, lights, benches, signs, poles
  4. cars        eight body shapes in a handful of colours
  5. planting    where it all goes, read from plan.py
  6. places      the square, the park, South Quay and the lots by the freeway

A prop uses ONE texture for all its levels: the engine keeps a prop's pictures
by their number in the file, so every level must name the same picture first.
"""
import functools
import math

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from shapely.geometry import LineString, Point, box

import ground
import plan
from kit import COL, NOCOL, SOLID, Mesh, cloud, material, rgb, rot2

UP = np.array([0.0, 0.0, 1.0])


# --- 1. Atlases ------------------------------------------------------------------

class Atlas:
    """A picture divided into named cells (x, y, width, height in pixels, from
    the top left). Cells as wide as the picture repeat along their length."""

    def __init__(self, name, w, h, cells):
        self.name, self.w, self.h, self.cells = name, w, h, cells
        self.painters = []
        # No alpha mode: the engine cuts every opaque material out where its
        # picture's alpha is under one half, and only opaque ones write depth.
        # As 'MASK' the leaves of a tree would be painted over each other.
        material(name, 1, self.paint)

    def painter(self, function):
        """Decorator: function(atlas, canvas) paints some of the cells, in order."""
        self.painters.append(function)
        return function

    @functools.lru_cache(None)
    def paint(self):
        canvas = np.zeros((self.h, self.w, 4))
        for function in self.painters:
            function(self, canvas)
        return bleed(canvas)

    def put(self, canvas, cell, picture):
        """Picture (h, w, 3|4), 0-1, into a cell, resized to fit."""
        x, y, w, h = self.cells[cell]
        a = np.clip(np.asarray(picture, float), 0, 1)
        if a.shape[2] == 3:
            a = np.dstack([a, np.ones(a.shape[:2])])
        if a.shape[:2] != (h, w):
            a = shrink(a, w, h)
        canvas[y:y + h, x:x + w] = a

    def uv(self, cell, s, t):
        """s (right) and t (up), 0-1 inside the cell -> texture coordinates."""
        x, y, w, h = self.cells[cell]
        s, t = np.asarray(s, float), np.asarray(t, float)
        edge = 0.0 if w == self.w else 0.75         # stay off the neighbour's pixels
        return np.stack([(x + edge + s * (w - 2 * edge)) / self.w, (y + 0.75 + (1 - t) * (h - 1.5)) / self.h], -1)


def shrink(a, w, h):
    """Resize an RGBA picture without dark fringes round what is cut out."""
    alpha = a[..., 3:]
    layers = np.dstack([a[..., :3] * alpha, alpha])
    small = np.dstack([np.asarray(Image.fromarray(layers[..., k].astype('f4')).resize((w, h), Image.BOX))
                       for k in range(4)])
    small[..., :3] /= np.maximum(small[..., 3:], 1e-4)
    return small


def bleed(a):
    """Give see-through pixels the colour next to them, so edges filter well."""
    out, solid = a.copy(), a[..., 3] > 0.05
    if solid.all() or not solid.any():
        return out
    i, j = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
    out[..., :3] = a[i, j, :3]
    return out


def mix(a, b, t):
    return np.asarray(a, float) * (1 - t) + np.asarray(b, float) * t


def srgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])


def byte(colour, alpha=255):
    return (*(int(np.clip(v, 0, 1) * 255) for v in colour), alpha)


class Canvas:
    """PIL drawing in 0-1 coordinates (y up), four times too big."""

    def __init__(self, w, h, fill=None, over=4):
        self.w, self.h = w * over, h * over
        self.img = Image.new('RGBA', (self.w, self.h), byte(fill) if fill is not None else (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def px(self, points):
        return [(x * self.w, (1 - y) * self.h) for x, y in points]

    def poly(self, points, colour):
        self.d.polygon(self.px(points), fill=byte(colour))

    def line(self, points, colour, width):
        self.d.line(self.px(points), fill=byte(colour), width=max(1, int(width * self.w)))

    def array(self):
        return np.asarray(self.img, float) / 255


def leaf_shape(at, direction, length, width):
    """A pointed leaf from its stalk outwards."""
    c, s = math.cos(direction), math.sin(direction)
    outline = ((0, 0), (0.25, 0.42), (0.55, 0.5), (0.85, 0.25), (1, 0), (0.85, -0.25), (0.55, -0.5), (0.25, -0.42))
    return [(at[0] + c * a * length - s * b * width, at[1] + s * a * length + c * b * width) for a, b in outline]


def bark(w, h, dark, light, seed, rings=0, plates=0):
    """Bark lying on its side: x runs along the trunk and repeats, y round it."""
    n = cloud(1024, 6, 6, seed)
    shade = 0.6 * n[:h * 4, ::1][:, :w] + 0.4 * cloud(1024, 24, 4, seed + 5)[:h * 4, :w]
    x = np.arange(w)[None] / w
    y = np.arange(h * 4)[:, None] / (h * 4)
    if rings:                                       # old leaf scars round a palm
        wave = (x * rings + 0.18 * np.sin(y * math.tau * 2)) % 1
        shade = shade - 0.35 * np.exp(-((wave - 0.5) / 0.12) ** 2)
    if plates:                                      # diamonds of cut frond stalks
        a, b = (x * plates + y * 4) % 1, (x * plates - y * 4) % 1
        shade = shade - 0.45 * np.maximum(np.exp(-(a / 0.16) ** 2), np.exp(-(b / 0.16) ** 2)) + 0.12 * a * b
    shade = np.clip((shade - 0.2) / 0.55, 0, 1)
    return shrink(np.dstack([mix(dark, light, shade[..., None]), np.ones(shade.shape)]), w, h)


# Pictures of whole crowns, taken from the detailed model, for the last level.

def snapshot(mesh, w, h, view):
    """Render a mesh straight from the side (view 'side': x right, z up) or
    from above ('top': x right, y up) into an RGBA picture."""
    over = 2
    W, H = w * over, h * over
    colour, depth = np.zeros((H, W, 4)), np.full((H, W), -1e9)
    lo, hi = mesh.bounds()
    axes, toward = ((0, 2), -1) if view == 'side' else ((0, 1), 1)
    away = 1 if view == 'side' else 2
    for (_, mat), chunks in mesh.parts.items():
        atlas = ATLASES[mat]
        picture = atlas.canvas
        for p, uv, c in chunks:
            x = (p[:, axes[0]] - lo[axes[0]]) / (hi - lo)[axes[0]] * (W - 1)
            y = (hi[axes[1]] - p[:, axes[1]]) / (hi - lo)[axes[1]] * (H - 1)
            z = p[:, away] * toward
            tone = np.clip(c[:, :3], 0, 1) ** (1 / 2.2)
            for i in range(0, len(p), 3):
                k = slice(i, i + 3)
                x0, x1 = int(x[k].min()), int(math.ceil(x[k].max())) + 1
                y0, y1 = int(y[k].min()), int(math.ceil(y[k].max())) + 1
                gx, gy = np.meshgrid(np.arange(x0, min(x1, W)), np.arange(y0, min(y1, H)))
                (ax, bx, cx), (ay, by, cy) = x[k], y[k]
                area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
                if abs(area) < 1e-6:
                    continue
                v = ((gx - ax) * (cy - ay) - (cx - ax) * (gy - ay)) / area
                q = ((bx - ax) * (gy - ay) - (gx - ax) * (by - ay)) / area
                b = np.stack([1 - v - q, v, q], -1)
                t = b @ uv[k]
                pick = picture[(t[..., 1] * atlas.h).astype(int) % atlas.h, (t[..., 0] * atlas.w).astype(int) % atlas.w]
                d = b @ z[k]
                hit = (b >= 0).all(-1) & (pick[..., 3] > 0.5) & (d > depth[gy, gx])
                yy, xx = gy[hit], gx[hit]
                depth[yy, xx] = d[hit]
                colour[yy, xx] = np.column_stack([pick[hit][:, :3] * (b[hit] @ tone[k]), np.ones(len(yy))])
    small = shrink(colour, w, h)
    small[..., 3] = np.clip(small[..., 3] * 1.5, 0, 1)      # thin leaves must not vanish
    return small


ATLASES = {}


def atlas(name, w, h, cells):
    ATLASES[name] = Atlas(name, w, h, cells)
    return ATLASES[name]


# --- Drawing with atlas cells ---

def card(m, a, cell, corners, tone=1.0, tint='#ffffff', role=NOCOL):
    """A quad (bottom left, bottom right, top right, top left) showing a cell.
    tone: brightness, one number or one per corner."""
    p = np.asarray(corners, float)
    uv = a.uv(cell, [0, 1, 1, 0], [0, 0, 1, 1])
    t = np.broadcast_to(np.asarray(tone, float), 4)
    c = rgb(tint) * t[:, None]
    k = [0, 1, 2, 0, 2, 3]
    m.tris(a.name, p[k], uv[k], c[k], role)


def limb(m, a, cell, path, radius, sides=6, metres=4.0, tone=(1.0, 1.0), tint='#ffffff'):
    """A trunk or branch. The bark cell lies along it and repeats every
    `metres`; tone runs from its foot to its tip."""
    p = np.asarray(path, float)
    r = np.broadcast_to(np.asarray(radius, float), len(p))
    d = np.gradient(p, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    side = np.cross(d, np.eye(3)[np.abs(d).max(axis=0).argmin()])     # the axis it follows least
    side /= np.linalg.norm(side, axis=1)[:, None]
    other = np.cross(d, side)
    angle = np.arange(sides + 1) * math.tau / sides
    ring = p[:, None] + r[:, None, None] * (np.cos(angle)[None, :, None] * side[:, None]
                                            + np.sin(angle)[None, :, None] * other[:, None])
    run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    shade = np.linspace(tone[0], tone[1], len(p))
    i, j = np.meshgrid(np.arange(len(p) - 1), np.arange(sides), indexing='ij')
    i, j = i.ravel(), j.ravel()
    ii = np.stack([i, i, i + 1, i, i + 1, i + 1], 1).ravel()
    jj = np.stack([j, j + 1, j + 1, j, j + 1, j], 1).ravel()
    m.tris(a.name, ring[ii, jj], a.uv(cell, run[ii] / metres, jj / sides), rgb(tint) * shade[ii][:, None], NOCOL)


def bent(foot, head, bow, n):
    """A path from foot to head that bows out by `bow` (x, y) in the middle."""
    t = np.linspace(0, 1, n)[:, None]
    return np.asarray(foot, float) * (1 - t) + np.asarray(head, float) * t + np.array([*bow, 0.0]) * np.sin(t * math.pi)


def frond(m, a, cell, at, turn, pitch, droop, length, width, steps=3, fold=0.35, tone=(0.55, 1.0), tint='#ffffff'):
    """A palm leaf: a strip folded along its middle that arches over. pitch:
    the way it leaves the trunk, droop: how much it has turned down at the tip."""
    out = np.array([math.cos(turn), math.sin(turn), 0.0])
    left = np.array([-out[1], out[0], 0.0])
    s = np.linspace(0, 1, steps + 1)
    angle = pitch - droop * s ** 1.2
    step = length / steps
    mid = [np.asarray(at, float)]
    for k in range(steps):
        half = (angle[k] + angle[k + 1]) / 2
        mid.append(mid[-1] + step * (out * math.cos(half) + UP * math.sin(half)))
    mid = np.array(mid)
    normal = -out * np.sin(angle)[:, None] + UP * np.cos(angle)[:, None]
    wing = left * math.cos(fold) * width / 2
    drop = normal * math.sin(fold) * width / 2
    shade = np.linspace(tone[0], tone[1], steps + 1)
    for side, u in ((-1, 1.0), (1, 0.0)):
        edge = mid + side * wing - drop
        for k in range(steps):
            q = np.array([edge[k], edge[k + 1], mid[k + 1], mid[k]])
            uv = a.uv(cell, [u, u, 0.5, 0.5], [s[k], s[k + 1], s[k + 1], s[k]])
            c = shade[[k, k + 1, k + 1, k]]
            order = [0, 1, 2, 0, 2, 3] if side < 0 else [0, 2, 1, 0, 3, 2]     # both halves face up
            m.tris(a.name, q[order], uv[order], rgb(tint) * c[order][:, None], NOCOL)


def crossed(m, a, side, top, lo, hi, tone=1.0, level=0.45):
    """The last level of a crown: two upright pictures of it and one lying flat."""
    (x0, y0, z0), (x1, y1, z1) = lo, hi
    cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2
    card(m, a, side, [(x0, cy, z0), (x1, cy, z0), (x1, cy, z1), (x0, cy, z1)], tone)
    card(m, a, side, [(cx, cy - half, z0), (cx, cy + half, z0), (cx, cy + half, z1), (cx, cy - half, z1)], tone)
    if top:
        z = z0 + (z1 - z0) * level
        card(m, a, top, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], tone)


def post(m, r, h):
    """The solid part of a trunk or a pole."""
    m.box('plain', (0, 0, -0.3), (2 * r, 2 * r, h + 0.3), role=COL, faces='nsew')


# --- 2. Plants -------------------------------------------------------------------

PALM = atlas('st_palm', 1024, 1024, {
    'bark_fan': (0, 0, 1024, 64), 'bark_date': (0, 64, 1024, 64),
    'fan': (0, 128, 256, 256), 'dead': (256, 128, 256, 256),
    'fan_side': (512, 128, 256, 256), 'fan_top': (768, 128, 256, 256),
    'date': (0, 384, 128, 512), 'coco': (128, 384, 128, 512),
    'date_side': (512, 384, 256, 256), 'date_top': (768, 384, 256, 256),
    'coco_side': (512, 640, 256, 256), 'coco_top': (768, 640, 256, 256),
    'fruit': (256, 384, 128, 256),
})


def fan_leaf(inner, outer, rib, seed, ragged=0.0):
    """A round pleated leaf on a stalk, its fingers split towards the edge."""
    r = np.random.default_rng(seed)
    c = Canvas(256, 256)
    hub = np.array([0.5, 0.36])
    c.line([(0.5, 0), tuple(hub)], mix(inner, rib, 0.6), 0.022)
    n = 25
    for layer in (0, 1):                            # the pleats' shaded, then lit sides
        for k in range(n):
            a = math.radians(-52 + 284 * (k + 0.5) / n)
            reach = (0.60 - 0.12 * abs(k - n / 2) / (n / 2)) * r.uniform(0.86, 1.0) * (1 - ragged * r.random())
            reach = min(reach, 0.485 / max(abs(math.cos(a)), 1e-3))
            half = math.radians(284 / n * 0.60)
            for part in range(5):
                t0, t1 = part / 5, (part + 1) / 5

                def at(t, side):
                    # full width to 60 % of its length, then a point
                    w = half * min(1.0, (1.02 - t) / 0.42) * side
                    d = reach * t
                    return hub + d * np.array([math.cos(a + w), math.sin(a + w)])
                tone = mix(inner, outer, (part / 4) ** 0.8) * r.uniform(0.94, 1.06)
                if layer == 0:
                    c.poly([at(t0, -1), at(t1, -1), at(t1, 1), at(t0, 1)], tone * 0.74)
                else:
                    c.poly([at(t0, -0.1), at(t1, -0.1), at(t1, 0.85), at(t0, 0.85)], tone)
    return c.array()


def feather_leaf(inner, outer, rib, seed, pairs, hang):
    """A long leaf with leaflets on both sides of its rib. hang: how far the
    leaflets point forward (radians from square)."""
    r = np.random.default_rng(seed)
    c = Canvas(128, 512)
    for k in range(pairs):
        t = (k + 0.5) / pairs
        y = 0.05 + 0.90 * t
        long = 0.49 * min(1.0, 0.35 + 3.2 * t) * min(1.0, 0.30 + 2.6 * (1 - t))
        for side in (-1, 1):
            a = hang + r.uniform(-0.10, 0.10)
            tip = (0.5 + side * long * r.uniform(0.86, 1.0), y + long * math.tan(a) * 0.25)
            wide = 0.0105 * (56 / pairs)
            tone = mix(inner, outer, 0.25 + 0.75 * r.random()) * (0.86 if side < 0 else 1.0)
            c.poly([(0.5, y - wide), ((0.5 + tip[0]) / 2, (y + tip[1]) / 2 - wide), tip,
                    ((0.5 + tip[0]) / 2, (y + tip[1]) / 2 + wide), (0.5, y + wide)], tone)
    c.poly([(0.47, 0), (0.53, 0), (0.505, 0.97), (0.495, 0.97)], rib)
    return c.array()


@PALM.painter
def paint_palm_parts(a, canvas):
    a.put(canvas, 'bark_fan', bark(1024, 64, srgb('#5d4f41'), srgb('#a8957c'), 3, rings=22))
    a.put(canvas, 'bark_date', bark(1024, 64, srgb('#43352a'), srgb('#97805f'), 4, plates=14))
    a.put(canvas, 'fan', fan_leaf(srgb('#33481f'), srgb('#7d9147'), srgb('#a5a860'), 1))
    a.put(canvas, 'dead', fan_leaf(srgb('#5a4630'), srgb('#ab8d5f'), srgb('#b99f70'), 2, 0.25))
    a.put(canvas, 'date', feather_leaf(srgb('#3c5226'), srgb('#82954f'), srgb('#a8a262'), 3, 52, 0.75))
    a.put(canvas, 'coco', feather_leaf(srgb('#3f5a24'), srgb('#8ea04a'), srgb('#b3a960'), 4, 40, 0.45))
    fruit = Canvas(128, 256)
    r = np.random.default_rng(8)
    for _ in range(16):
        x = 0.5 + r.normal(0, 0.07)
        fruit.line([(0.5, 1), (x, 0.7), (x + r.normal(0, 0.12), r.uniform(0.02, 0.3))], srgb('#a87f45') * r.uniform(.7, 1), 0.02)
    a.put(canvas, 'fruit', fruit.array())


@PALM.painter
def paint_palm_crowns(a, canvas):
    a.canvas = canvas
    for name, crown in (('fan', fan_crown()), ('date', date_crown()), ('coco', coco_crown())):
        for view in ('side', 'top'):
            a.put(canvas, f'{name}_{view}', snapshot(crown, 256, 256, view))


GOLDEN = math.pi * (3 - math.sqrt(5))               # spreads leaves evenly round a stem


@functools.lru_cache(None)
def fan_crown(leaves=36, skirt=13, steps=2):
    """The head of a Washingtonia: a ball of fans over a skirt of dead ones."""
    r = np.random.default_rng(11)
    m = Mesh()
    for k in range(skirt):
        t = k / skirt
        frond(m, PALM, 'dead', (0, 0, -0.25 - 1.5 * t), k * GOLDEN + r.normal(0, 0.1), r.uniform(-0.9, -0.6), 0.75,
              r.uniform(1.0, 1.35), 1.05, 1, 0.35, (0.38, 0.85), '#e8d8c0')
    for k in range(leaves):
        t = (k + 0.5) / leaves                      # 0 at the top, 1 lowest
        pitch = 1.45 - 2.15 * t ** 0.85 + r.normal(0, 0.08)
        young = 1 - t
        frond(m, PALM, 'fan', (0, 0, 0.30 * young), k * GOLDEN + r.normal(0, 0.12), pitch, 0.35 + 0.55 * t,
              r.uniform(1.75, 2.15), r.uniform(1.5, 1.8), steps, 0.30, (0.30 + 0.2 * young, 0.72 + 0.28 * young),
              '#ffffff' if t < 0.8 else '#ecdcaa')
    return m


@functools.lru_cache(None)
def date_crown(leaves=46, steps=3, width=0.85):
    r = np.random.default_rng(12)
    m = Mesh()
    for k in range(leaves):
        t = (k + 0.5) / leaves
        frond(m, PALM, 'date', (0, 0, 0.25 * (1 - t)), k * GOLDEN + r.normal(0, 0.12), 1.42 - 1.75 * t ** 0.9 + r.normal(0, 0.07),
              0.85 + 0.45 * t, r.uniform(3.0, 3.6) * (0.8 + 0.2 * min(1, 3 * t)), width, steps, 0.45,
              (0.34, 0.72 + 0.28 * (1 - t)), '#ffffff' if t < 0.85 else '#e2d2a0')
    for k in range(4):                              # bunches of dates under it
        a = k * 1.6 + 0.4
        x, y = math.cos(a), math.sin(a)
        card(m, PALM, 'fruit', [(0.5 * x - .3 * y, 0.5 * y + .3 * x, -1.3), (0.5 * x + .3 * y, 0.5 * y - .3 * x, -1.3),
                                (0.3 * x + .3 * y, 0.3 * y - .3 * x, -0.1), (0.3 * x - .3 * y, 0.3 * y + .3 * x, -0.1)], 0.75)
    return m


@functools.lru_cache(None)
def coco_crown(leaves=24, steps=4):
    r = np.random.default_rng(13)
    m = Mesh()
    for k in range(leaves):
        t = (k + 0.5) / leaves
        frond(m, PALM, 'coco', (0, 0, 0.15), k * GOLDEN + r.normal(0, 0.15), 1.35 - 1.55 * t + r.normal(0, 0.1), 1.35 + 0.35 * t,
              r.uniform(3.4, 4.2), 1.15, steps, 0.75, (0.42, 0.75 + 0.25 * (1 - t)), '#ffffff' if t < 0.8 else '#e8d9a2')
    return m


def palm(world, name, crown, kind, height, foot, head, bark_cell, lean=(0.0, 0.0), bow=(0.0, 0.0), light_crown=None):
    """One palm: a trunk with its crown at three levels of detail."""
    top = np.array([*lean, height])
    lo, hi = crown.bounds()

    def trunk(m, n, sides):
        path = bent((0, 0, -0.4), top, bow, n)
        t = np.linspace(0, 1, n)
        r = head + (foot - head) * (1 - t) ** 1.6
        r[0] *= 1.35                                # the swollen foot
        limb(m, PALM, bark_cell, path, r, sides, tone=(0.62, 0.95))
    levels = [Mesh(), Mesh(), Mesh()]
    trunk(levels[0], 9, 7)
    levels[0].add(crown, top)
    post(levels[0], foot * 0.8, 3.0)
    trunk(levels[1], 6, 5)
    levels[1].add(light_crown, top)
    trunk(levels[2], 3, 3)
    crossed(levels[2], PALM, f'{kind}_side', f'{kind}_top', top + lo, top + hi, 1.0, 0.5)
    world.prop_model(name, *levels)


BROAD = atlas('st_broad', 1024, 1024, {
    'bark_grey': (0, 0, 1024, 64), 'bark_brown': (0, 64, 1024, 64),
    'fig_a': (0, 128, 256, 256), 'fig_b': (256, 128, 256, 256),
    'jacaranda_a': (512, 128, 256, 256), 'jacaranda_b': (768, 128, 256, 256),
    'plane_a': (0, 384, 256, 256), 'plane_b': (256, 384, 256, 256),
    'fig_side': (512, 384, 256, 256), 'fig_top': (768, 384, 256, 256),
    'jacaranda_side': (0, 640, 256, 256), 'jacaranda_top': (256, 640, 256, 256),
    'plane_side': (512, 640, 256, 256), 'plane_top': (768, 640, 256, 256),
})
HARDY = atlas('st_hardy', 1024, 1024, {
    'bark_pine': (0, 0, 1024, 64), 'bark_gum': (0, 64, 1024, 64),
    'pine_a': (0, 128, 256, 256), 'cypress_a': (256, 128, 256, 256),
    'gum_a': (512, 128, 256, 256), 'olive_a': (768, 128, 256, 256),
    'pine_side': (0, 384, 256, 256), 'pine_top': (256, 384, 256, 256),
    'gum_side': (512, 384, 256, 256), 'gum_top': (768, 384, 256, 256),
    'olive_side': (0, 640, 256, 256), 'olive_top': (256, 640, 256, 256),
    'cypress_side': (512, 640, 128, 384),
})


def spray(colours, leaf, count, seed, spread=0.40, twigs=7, stem='#4a3c2c', upward=0.0, hang=0.0):
    """A leafy branch end seen from outside: dark leaves deep inside, light
    ones in front and at the tips. leaf: (length, width) of one leaf."""
    r = np.random.default_rng(seed)
    c = Canvas(256, 256)
    dark, middle, light = (srgb(h) for h in colours)
    ends = []
    for k in range(twigs):
        a = k * math.tau / twigs + r.normal(0, 0.25)
        d = spread * r.uniform(0.55, 1.0)
        ends.append((0.5 + d * math.cos(a), 0.5 + d * math.sin(a) * 0.92 + upward * 0.1))
        c.line([(0.5, 0.45), ends[-1]], srgb(stem), 0.010)
    ends = np.array(ends + [(0.5, 0.5)] * 2)
    for k in range(count):
        t = k / count                               # painted from the back to the front
        near = ends[r.integers(len(ends))]
        p = near + r.normal(0, 0.085, 2)
        away = p - 0.5
        reach = np.linalg.norm(away)
        if reach > spread + 0.03:
            p = 0.5 + away / reach * (spread + 0.03) * r.uniform(0.8, 1)
        a = math.atan2(away[1], away[0]) + r.normal(0, 0.9)
        if hang:
            a = -math.pi / 2 + r.normal(0, 0.35) if r.random() < hang else a
        tone = np.clip(0.75 * t + 0.5 * reach + 0.25 * away[1] + r.normal(0, 0.12), 0, 1)
        colour = mix(dark, middle, tone * 2) if tone < 0.5 else mix(middle, light, tone * 2 - 1)
        size = r.uniform(0.75, 1.15)
        shape = leaf_shape(p, a, leaf[0] * size, leaf[1] * size)
        c.poly(shape, colour)
        if leaf[1] > 0.025:                         # one half catches the light
            c.poly(shape[:5], mix(colour, light, 0.25))
    return c.array()


def blossom(count, seed):
    """Jacaranda: clouds of violet bells with a little fern-like green."""
    base = spray(('#33421f', '#55682f', '#78894a'), (0.075, 0.018), 150, seed, 0.40)
    r = np.random.default_rng(seed + 1)
    c = Canvas(256, 256)
    c.img = Image.fromarray((np.asarray(base) * 255).astype('u1'), 'RGBA')
    c.d = ImageDraw.Draw(c.img)
    dark, middle, light = srgb('#4b3a70'), srgb('#7d68ad'), srgb('#b3a0d6')
    heads = [(0.5 + d * math.cos(a), 0.5 + d * math.sin(a))
             for a, d in zip(r.uniform(0, math.tau, 13), 0.40 * np.sqrt(r.random(13)))]
    for k in range(count):
        t = k / count
        p = np.array(heads[r.integers(len(heads))]) + r.normal(0, 0.045, 2)
        tone = np.clip(0.8 * t + 0.5 * (p[1] - 0.5) + r.normal(0.05, 0.12), 0, 1)
        colour = mix(dark, middle, tone * 2) if tone < 0.5 else mix(middle, light, tone * 2 - 1)
        c.poly(leaf_shape(p, r.uniform(0, math.tau), 0.035, 0.022), colour)
    return c.array()


def needles(colours, seed, tufts, length, upright=False):
    """Pine tufts, or the tight upright sprays of a cypress."""
    r = np.random.default_rng(seed)
    c = Canvas(256, 256)
    dark, middle, light = (srgb(h) for h in colours)
    for k in range(tufts):
        t = k / tufts
        d, a = 0.36 * math.sqrt(r.random()), r.uniform(0, math.tau)
        x, y = 0.5 + d * math.cos(a), 0.5 + d * math.sin(a) * (1.05 if upright else 0.8)
        tone = np.clip(0.7 * t + 0.6 * (y - 0.4) + r.normal(0, 0.1), 0, 1)
        colour = mix(dark, middle, tone * 2) if tone < 0.5 else mix(middle, light, tone * 2 - 1)
        for _ in range(16):
            b = r.normal(math.pi / 2, 0.33) if upright else r.uniform(-0.5, math.pi + 0.5)
            n = length * r.uniform(0.6, 1.1)
            c.line([(x, y), (x + n * math.cos(b), y + n * math.sin(b))], colour * r.uniform(0.85, 1.1), 0.0085)
    return c.array()


@BROAD.painter
def paint_broad(a, canvas):
    a.put(canvas, 'bark_grey', bark(1024, 64, srgb('#5b5349'), srgb('#a39a8b'), 21))
    a.put(canvas, 'bark_brown', bark(1024, 64, srgb('#3b2f26'), srgb('#7f6b57'), 22))
    fig, plane_tree = ('#1f2f14', '#3f5a26', '#7c9447'), ('#2a3a1c', '#566b38', '#8f9d62')
    a.put(canvas, 'fig_a', spray(fig, (0.085, 0.045), 300, 1))
    a.put(canvas, 'fig_b', spray(fig, (0.080, 0.042), 230, 2, twigs=5))
    a.put(canvas, 'plane_a', spray(plane_tree, (0.070, 0.050), 330, 3))
    a.put(canvas, 'plane_b', spray(plane_tree, (0.068, 0.048), 250, 4, twigs=5))
    a.put(canvas, 'jacaranda_a', blossom(900, 5))
    a.put(canvas, 'jacaranda_b', blossom(560, 6))
    a.canvas = canvas
    for name in ('fig', 'jacaranda', 'plane'):
        for view in ('side', 'top'):
            a.put(canvas, f'{name}_{view}', snapshot(TREES[name]()[1], 256, 256, view))


@HARDY.painter
def paint_hardy(a, canvas):
    a.put(canvas, 'bark_pine', bark(1024, 64, srgb('#3d2c22'), srgb('#8d6a4e'), 31))
    a.put(canvas, 'bark_gum', bark(1024, 64, srgb('#94836c'), srgb('#d8cbb4'), 32))
    a.put(canvas, 'pine_a', needles(('#1b2a17', '#38502a', '#6b8045'), 1, 62, 0.12))
    a.put(canvas, 'cypress_a', needles(('#16241a', '#2d4527', '#58703d'), 2, 90, 0.13, True))
    a.put(canvas, 'gum_a', spray(('#33402c', '#647353', '#9ba582'), (0.115, 0.020), 210, 3, hang=0.75))
    a.put(canvas, 'olive_a', spray(('#38412f', '#6c7758', '#a9b08d'), (0.070, 0.017), 330, 4))
    a.canvas = canvas
    for name in ('pine', 'gum', 'olive'):
        for view in ('side', 'top'):
            a.put(canvas, f'{name}_{view}', snapshot(TREES[name]()[1], 256, 256, view))
    a.put(canvas, 'cypress_side', snapshot(TREES['cypress']()[1], 128, 384, 'side'))


def leaf_card(m, a, cell, at, normal, size, tone, spin, tint='#ffffff'):
    """A square of leaves facing `normal`. tone: brightness at (bottom, top)."""
    n = normal / np.linalg.norm(normal)
    right = np.cross(UP, n)
    if np.linalg.norm(right) < 0.05:
        right = np.array([1.0, 0, 0])
    right /= np.linalg.norm(right)
    up = np.cross(n, right)
    c, s = math.cos(spin) * size / 2, math.sin(spin) * size / 2
    u, v = right * c + up * s, up * c - right * s
    card(m, a, cell, [at - u - v, at + u - v, at + u + v, at - u + v], (tone[0], tone[0], tone[1], tone[1]), tint)


def crown(a, cells, lobes, count, size, seed, spin=math.pi, flat=0.0, inner=0.16, tint='#ffffff'):
    """Leaves over a heap of ellipsoids [(centre, radii), ...]: most lie on the
    surface, some stick out and break the outline, a few dark ones fill the
    inside. Lower and inner leaves are darker."""
    r = np.random.default_rng(seed)
    centres = np.array([c for c, _ in lobes], float)
    radii = np.array([q for _, q in lobes], float)
    low, high = (centres[:, 2] - radii[:, 2]).min(), (centres[:, 2] + radii[:, 2]).max()
    share = (radii[:, 0] * radii[:, 2]) / (radii[:, 0] * radii[:, 2]).sum()
    m = Mesh()
    made = 0
    while made < count:
        k = r.choice(len(lobes), p=share)
        d = r.normal(0, 1, 3)
        d /= np.linalg.norm(d)
        if d[2] < -0.55 and r.random() < 0.6:
            continue                                # few leaves underneath
        deep = r.random() < inner
        p = centres[k] + radii[k] * d * (r.uniform(0.3, 0.6) if deep else r.uniform(0.80, 1.02))
        others = ((p - centres) / radii)
        if not deep and (np.delete((others ** 2).sum(1), k) < 0.6).any():
            continue                                # inside another lobe
        normal = d + r.normal(0, 0.45, 3) + UP * flat
        if r.random() < 0.22:                       # edge-on: the ragged outline
            normal = np.cross(d, r.normal(0, 1, 3))
        height = (p[2] - low) / (high - low)
        light = (0.42 + 0.58 * height) * (0.5 if deep else 1.0) * r.uniform(0.88, 1.08)
        leaf_card(m, a, cells[made % len(cells)], p, normal, size * r.uniform(0.8, 1.2),
                  (light * 0.82, min(1.0, light * 1.08)), r.uniform(-spin, spin), tint)
        made += 1
    return m


def wood(a, cell, trunk, radius, forks, sides=6, tint='#ffffff'):
    """A trunk path and its forks [(end point, radius), ...] from its top."""
    m = Mesh()
    limb(m, a, cell, trunk, radius, sides, tone=(0.6, 0.85), tint=tint)
    top = np.asarray(trunk[-1], float)
    for end, r in forks:
        start = top - UP * 0.25
        middle = (start + np.asarray(end, float)) / 2 + UP * 0.12 * np.linalg.norm(np.asarray(end) - start)
        limb(m, a, cell, [start, middle, end], [r, r * 0.8, r * 0.45], 4, tone=(0.75, 0.5), tint=tint)
    return m


def ring_of(n, distance, z, radii, seed, wobble=0.18):
    """n lobes round the trunk, for a crown that is wider than it is high."""
    r = np.random.default_rng(seed)
    out = []
    for k in range(n):
        a = k * math.tau / n + r.normal(0, wobble)
        d = distance * r.uniform(0.85, 1.12)
        s = r.uniform(0.88, 1.12)
        out.append(((d * math.cos(a), d * math.sin(a), z + r.normal(0, 0.35)), tuple(q * s for q in radii)))
    return out


def tree(a, cells, bark_cell, trunk, radius, lobes, count, size, seed, **more):
    """(wood, crown, light crown): the parts the three levels are made of."""
    forks = [((c[0] * 0.8, c[1] * 0.8, c[2] - 0.1 * q[2]), radius[-1] * 0.62) for c, q in lobes]
    return (wood(a, bark_cell, trunk, radius, forks), crown(a, cells, lobes, count, size, seed, **more),
            crown(a, cells, lobes, count * 2 // 5, size * 1.32, seed + 1, **more))


@functools.lru_cache(None)
def fig_tree():
    lobes = ring_of(5, 1.9, 4.6, (1.75, 1.75, 1.45), 1) + [((0.1, 0, 5.8), (1.9, 1.9, 1.5))]
    return tree(BROAD, ('fig_a', 'fig_b'), 'bark_grey', bent((0, 0, -0.3), (0.1, 0, 2.7), (0.08, 0.05), 4),
                [0.34, 0.24, 0.21, 0.2], lobes, 228, 1.40, 1)


@functools.lru_cache(None)
def jacaranda_tree():
    lobes = ring_of(5, 2.5, 5.7, (1.7, 1.7, 1.1), 2, 0.3) + ring_of(3, 0.9, 6.9, (1.6, 1.6, 1.0), 3)
    return tree(BROAD, ('jacaranda_a', 'jacaranda_b'), 'bark_brown', bent((0, 0, -0.3), (0.3, 0.1, 2.5), (0.2, -0.1), 4),
                [0.27, 0.19, 0.17, 0.17], lobes, 212, 1.44, 2, inner=0.08)


@functools.lru_cache(None)
def plane_tree():
    lobes = ring_of(4, 1.25, 5.4, (1.5, 1.5, 1.6), 4) + ring_of(3, 0.7, 7.5, (1.35, 1.35, 1.4), 5) + [((0, 0, 9.0), (1.0, 1.0, 1.1))]
    return tree(BROAD, ('plane_a', 'plane_b'), 'bark_grey', bent((0, 0, -0.3), (0.05, 0.05, 3.6), (0.05, 0.05), 4),
                [0.25, 0.18, 0.16, 0.15], lobes, 210, 1.40, 3)


@functools.lru_cache(None)
def pine_tree():
    lobes = ring_of(4, 2.0, 8.3, (1.9, 1.9, 0.85), 6, 0.3) + ring_of(2, 0.9, 9.7, (1.9, 1.9, 0.9), 7) + [((1.1, -0.9, 6.5), (1.3, 1.3, 0.6))]
    return tree(HARDY, ('pine_a',), 'bark_pine', bent((0, 0, -0.4), (0.5, 0.2, 6.9), (0.45, -0.2), 6),
                [0.33, 0.25, 0.23, 0.21, 0.19, 0.16], lobes, 218, 1.51, 4, spin=0.5, flat=0.8)


@functools.lru_cache(None)
def gum_tree():
    lobes = [((1.7, 0.4, 7.2), (1.5, 1.4, 1.3)), ((-1.5, 0.9, 8.6), (1.6, 1.5, 1.4)), ((0.2, -1.6, 9.8), (1.5, 1.6, 1.3)),
             ((0.6, 0.7, 11.6), (1.8, 1.7, 1.6)), ((-0.6, -0.3, 13.0), (1.2, 1.2, 1.2))]
    return tree(HARDY, ('gum_a',), 'bark_gum', bent((0, 0, -0.4), (0.3, 0, 6.5), (-0.35, 0.2), 6),
                [0.36, 0.27, 0.24, 0.22, 0.2, 0.18], lobes, 212, 1.55, 5, spin=0.35, inner=0.1)


@functools.lru_cache(None)
def olive_tree():
    lobes = ring_of(4, 1.2, 3.0, (1.15, 1.15, 0.95), 8, 0.35) + [((0, 0.2, 3.8), (1.25, 1.25, 0.9))]
    return tree(HARDY, ('olive_a',), 'bark_gum', bent((0, 0, -0.3), (0.2, -0.1, 1.5), (0.18, 0.1), 4),
                [0.32, 0.22, 0.2, 0.19], lobes, 157, 1.09, 6)


@functools.lru_cache(None)
def cypress_tree():
    """A dark flame: sprays hug a tall spindle and all point up."""
    r = np.random.default_rng(9)

    def spindle(count, size):
        m = Mesh()
        for k in range(count):
            t = (k + 0.5) / count
            z = 0.7 + 9.6 * t
            wide = 1.05 * math.sin(min(1.0, 0.16 + 1.1 * t) * math.pi) ** 0.7 * (1 - 0.25 * t) * r.uniform(0.75, 1.05)
            a = k * GOLDEN
            d = np.array([math.cos(a), math.sin(a), 0.15])
            light = (0.55 + 0.45 * t) * r.uniform(0.85, 1.05)
            leaf_card(m, HARDY, 'cypress_a', np.array([wide * d[0] * 0.7, wide * d[1] * 0.7, z]), d + r.normal(0, 0.3, 3) * (1, 1, 0.3),
                      size * r.uniform(0.85, 1.15) * (1.1 - 0.35 * t), (light * 0.7, light), r.normal(0, 0.12))
        return m
    trunk = Mesh()
    limb(trunk, HARDY, 'bark_pine', [(0, 0, -0.3), (0, 0, 2.0)], [0.2, 0.14], 5, tone=(0.5, 0.4))
    return trunk, spindle(138, 1.55), spindle(70, 1.9)


TREES = {'fig': fig_tree, 'jacaranda': jacaranda_tree, 'plane': plane_tree, 'pine': pine_tree, 'gum': gum_tree,
         'olive': olive_tree, 'cypress': cypress_tree}


def tree_props(world):
    for name, parts in TREES.items():
        trunk, leaves, light_leaves = parts()
        a = ATLASES[next(iter(leaves.parts))[1]]
        full = Mesh().add(trunk).add(leaves)
        post(full, 0.24, 2.6)
        middle = Mesh().add(trunk).add(light_leaves)
        far = Mesh()
        lo, hi = leaves.bounds()
        stem = {'gum': 'bark_gum', 'olive': 'bark_gum', 'pine': 'bark_pine', 'cypress': 'bark_pine', 'fig': 'bark_grey',
                'plane': 'bark_grey', 'jacaranda': 'bark_brown'}[name]
        reach = lo[2] + (hi[2] - lo[2]) * 0.4
        limb(far, a, stem, [(0, 0, -0.3), (0.1, 0, reach)], [0.26, 0.15], 3, tone=(0.65, 0.6))
        crossed(far, a, f'{name}_side', None if name == 'cypress' else f'{name}_top', lo, hi, 1.0)
        world.prop_model(name + '_tree', full, middle, far)


def palm_props(world):
    light_fan = fan_crown(24, 9, 1)
    light_date = date_crown(28, 2, 1.05)
    light_coco = coco_crown(18, 3)
    palm(world, 'fan_palm_tall', fan_crown(), 'fan', 17.5, 0.31, 0.19, 'bark_fan', (0.5, 0.2), (0.35, 0.1), light_fan)
    palm(world, 'fan_palm', fan_crown(), 'fan', 12.5, 0.33, 0.21, 'bark_fan', (-0.2, 0.3), (-0.2, 0.2), light_fan)
    palm(world, 'fan_palm_young', fan_crown(), 'fan', 5.2, 0.36, 0.25, 'bark_fan', (0.1, 0), (0, 0.05), light_fan)
    palm(world, 'date_palm', date_crown(), 'date', 8.6, 0.40, 0.33, 'bark_date', (0.1, 0.1), (0.05, 0), light_date)
    palm(world, 'coco_palm', coco_crown(), 'coco', 9.5, 0.27, 0.15, 'bark_fan', (2.3, 0.4), (-0.75, 0.1), light_coco)


# --- Low plants ---

LOW = atlas('st_low', 512, 512, {
    'bush': (0, 0, 128, 128), 'dry': (128, 0, 128, 128), 'grass': (256, 0, 128, 128), 'straw': (384, 0, 128, 128),
    'red': (0, 128, 128, 128), 'pink': (128, 128, 128, 128), 'white': (256, 128, 128, 128), 'hedge': (384, 128, 128, 128),
    'agave': (0, 256, 64, 128), 'cactus': (0, 384, 256, 64), 'pad': (128, 256, 128, 128), 'rock': (256, 256, 128, 128),
    'sage': (384, 256, 128, 128),
})


def blades(colours, seed, count):
    """A tuft of grass, thin and leaning out."""
    r = np.random.default_rng(seed)
    c = Canvas(128, 128)
    for k in range(count):
        x = 0.5 + r.normal(0, 0.16)
        tip = x + (x - 0.5) * 1.1 + r.normal(0, 0.10)
        h = r.uniform(0.45, 0.98) * (1 - 0.8 * abs(x - 0.5))
        base, end = srgb(colours[0]), mix(srgb(colours[1]), srgb(colours[2]), r.random())
        middle = ((x * 0.6 + tip * 0.4), h * 0.6)
        c.poly([(x - 0.014, 0), (x + 0.014, 0), (middle[0] + 0.011, middle[1]), (middle[0] - 0.011, middle[1])], mix(base, end, 0.3))
        c.poly([(middle[0] - 0.011, middle[1]), (middle[0] + 0.011, middle[1]), (tip, h)], end)
    return c.array()


def flowering(petals, seed):
    base = Image.fromarray((spray(('#26351a', '#465d2c', '#6f8643'), (0.075, 0.035), 170, seed) * 255).astype('u1'), 'RGBA')
    c = Canvas(256, 256)
    c.img, c.d = base, ImageDraw.Draw(base)
    r = np.random.default_rng(seed)
    for _ in range(150):
        d, a = 0.41 * math.sqrt(r.random()), r.uniform(0, math.tau)
        p = (0.5 + d * math.cos(a), 0.5 + d * math.sin(a))
        colour = srgb(petals) * r.uniform(0.65, 1.0)
        for k in range(3):
            c.poly(leaf_shape(p, a + k * 2.1, 0.042, 0.034), colour * (1 - 0.08 * k))
    return c.array()


@LOW.painter
def paint_low(a, canvas):
    r = np.random.default_rng(5)
    a.put(canvas, 'bush', spray(('#22301a', '#43582c', '#758a4b'), (0.085, 0.040), 260, 41))
    a.put(canvas, 'sage', spray(('#3d4233', '#6d7357', '#a3a684'), (0.060, 0.022), 330, 42))
    a.put(canvas, 'dry', spray(('#4a3f2a', '#85744d', '#b7a474'), (0.070, 0.016), 260, 43, twigs=11, stem='#6b5a42'))
    a.put(canvas, 'grass', blades(('#3b4a22', '#6f8240', '#98a35c'), 44, 70))
    a.put(canvas, 'straw', blades(('#75643c', '#b09a63', '#cdb987'), 45, 70))
    for name, colour in (('red', '#c8402f'), ('pink', '#cc3f86'), ('white', '#ece4d2')):
        a.put(canvas, name, flowering(colour, 46))
    leaves = spray(('#33462a', '#587141', '#879c5c'), (0.050, 0.030), 700, 47, 0.62)
    solid = np.ones((256, 256, 3)) * srgb('#33462a')
    a.put(canvas, 'hedge', solid * (1 - leaves[::4, ::4, 3:]) + leaves[::4, ::4, :3] * leaves[::4, ::4, 3:])
    y, x = np.mgrid[1:0:256j, 0:1:128j]
    edge = np.abs(x - 0.5) * 2
    blade = mix(srgb('#5d7363'), srgb('#a3b39a'), (0.35 + 0.5 * y + 0.2 * edge)[..., None])
    blade[edge > 0.86] = srgb('#c9bd86')
    a.put(canvas, 'agave', blade)
    y, x = np.mgrid[0:1:128j, 0:1:512j]                 # it lies on its side, like bark
    rib = 0.5 + 0.5 * np.cos(y * math.tau * 8)
    skin = mix(srgb('#5b7349'), srgb('#93a873'), rib[..., None])
    skin[(rib > 0.85) & ((x * 60) % 1 < 0.35)] = srgb('#e0d8b0')
    a.put(canvas, 'cactus', skin)
    c = Canvas(128, 128)
    ring = [(0.5 + 0.40 * math.sin(q) * (0.72 + 0.28 * math.sin(q / 2) ** 2), 0.5 - 0.48 * math.cos(q)) for q in np.linspace(0, math.tau, 26)]
    c.poly(ring, srgb('#6d8752'))
    for _ in range(46):
        px, py = 0.5 + r.uniform(-0.3, 0.3), r.uniform(0.1, 0.9)
        c.poly([(px, py), (px + 0.018, py), (px + 0.009, py + 0.03)], srgb('#d6cf9f'))
    a.put(canvas, 'pad', c.array())
    a.put(canvas, 'rock', mix(srgb('#7a6a55'), srgb('#c3b294'), np.clip(cloud(256, 5, 6, 48) * 1.7 - 0.35, 0, 1)[..., None]))


def shrub(world, name, lobes, cells, count, size, seed, tint='#ffffff'):
    """A bush at three levels; the last is two or three crossed cards."""
    full = crown(LOW, cells, lobes, count, size, seed, inner=0.12, tint=tint)
    middle = crown(LOW, cells, lobes, count * 2 // 5, size * 1.35, seed, inner=0.0, tint=tint)
    far = Mesh()
    for k, (at, r) in enumerate(lobes[:3]):
        for turn in (0, 90):
            q = math.radians(turn + 40 * k)
            u = np.array([math.cos(q), math.sin(q), 0]) * r[0] * 1.35
            foot = np.array([at[0], at[1], at[2] - r[2]])
            card(far, LOW, cells[k % len(cells)], [foot - u, foot + u, foot + u + UP * r[2] * 2.3, foot - u + UP * r[2] * 2.3],
                 (0.6, 0.6, 0.95, 0.95), tint)
    world.prop_model(name, full, middle, far)


def scatter_lobes(seed, n, spread, size, high):
    r = np.random.default_rng(seed)
    out = []
    for k in range(n):
        s = size * r.uniform(0.6, 1.25)
        a = k * GOLDEN + r.normal(0, 0.3)
        d = spread * math.sqrt((k + 0.2) / n)
        out.append(((d * math.cos(a), d * math.sin(a), s * high * 0.75), (s, s, s * high)))
    return sorted(out, key=lambda q: -q[1][0])


def grass_prop(world, name, cell, tint='#ffffff'):
    r = np.random.default_rng(51)
    full, far = Mesh(), Mesh()
    for k in range(11):
        a = k * GOLDEN
        x, y = 0.75 * math.sqrt(k / 11) * math.cos(a), 0.75 * math.sqrt(k / 11) * math.sin(a)
        q = r.uniform(0, math.pi)
        w, h = r.uniform(0.32, 0.5), r.uniform(0.38, 0.75)
        u = np.array([math.cos(q), math.sin(q), 0]) * w
        lean = np.array([x, y, 0]) * 0.25
        foot = np.array([x, y, -0.06])
        for m in (full, far) if k in (1, 6) else (full,):
            s = 1.0 if m is full else 1.7
            card(m, LOW, cell, [foot - u * s, foot + u * s, foot + u * s + UP * h + lean, foot - u * s + UP * h + lean], (0.55, 0.55, 1, 1), tint)
    world.prop_model(name, full, far)


def agave_prop(world):
    levels = [Mesh(), Mesh()]
    for m, n in ((levels[0], 22), (levels[1], 9)):
        for k in range(n):
            t = k / n
            a, pitch, long = k * GOLDEN, 1.35 - 1.05 * t, 0.62 + 0.3 * t
            out = np.array([math.cos(a), math.sin(a), 0])
            side = np.array([-out[1], out[0], 0])
            b = UP * 0.05
            mid = b + (out * math.cos(pitch) + UP * math.sin(pitch)) * long * 0.5
            tip = b + (out * math.cos(pitch - 0.25) + UP * math.sin(pitch - 0.25)) * long
            w = 0.085 if m is levels[0] else 0.14
            card(m, LOW, 'agave', [b - side * w * 0.7, b + side * w * 0.7, mid + side * w, mid - side * w], (0.45, 0.45, 0.8, 0.8))
            card(m, LOW, 'agave', [mid - side * w, mid + side * w, tip + side * 0.006, tip - side * 0.006], (0.8, 0.8, 1, 1))
    world.prop_model('agave', *levels)


def column_cactus(world):
    """A tall ribbed cactus with two raised arms."""
    def make(sides, n):
        m = Mesh()

        def arm(path, r):
            limb(m, LOW, 'cactus', path, r, sides, 4.4, (0.7, 1.0))
        z = np.linspace(-0.3, 3.9, n)
        r = np.full(n, 0.24)
        r[-1] = 0.05
        r[-2] = 0.2
        arm([(0, 0, q) for q in z], r)
        arm([(0.1, 0, 1.6), (0.6, 0.05, 1.75), (0.72, 0.05, 2.1), (0.72, 0.05, 2.9), (0.72, 0.05, 3.1)], [0.14, 0.15, 0.15, 0.14, 0.03])
        arm([(-0.1, 0, 1.2), (-0.5, -0.1, 1.32), (-0.6, -0.1, 1.6), (-0.6, -0.1, 2.2), (-0.6, -0.1, 2.4)], [0.12, 0.13, 0.13, 0.12, 0.03])
        return m
    full = make(8, 6)
    post(full, 0.2, 3.5)
    world.prop_model('column_cactus', full, make(3, 4))


def prickly_pear(world):
    r = np.random.default_rng(53)
    full, far = Mesh(), Mesh()
    stack = [(np.array([0.0, 0.0, -0.05]), 0.0, 0)]
    made = 0
    while stack and made < 26:
        at, lean, depth = stack.pop(0)
        a = r.uniform(0, math.tau)
        face = np.array([math.cos(a), math.sin(a), 0])
        n = np.array([-face[1], face[0], 0])
        up = UP + (n * r.normal(0, 0.35) + face * lean)
        up /= np.linalg.norm(up)
        h, w = r.uniform(0.32, 0.42), r.uniform(0.17, 0.22)
        for m in (full, far) if made in (0, 2, 5, 9) else (full,):
            s = 1 if m is full else 1.7
            for side in (-1, 1):                    # a pad is two thin faces
                o = n * 0.022 * side
                card(m, LOW, 'pad', [at - face * w * s + o, at + face * w * s + o, at + face * w * s + up * h * s + o,
                                     at - face * w * s + up * h * s + o], (0.7, 0.7, 1, 1) if side > 0 else (0.55, 0.55, .8, .8))
                if m is far:
                    break
        made += 1
        if depth < 3:
            for q in r.permutation([-0.75, 0.0, 0.75])[:3 if depth == 0 else 2]:
                stack.append((at + up * h * 0.86 + face * w * 0.7 * q, q, depth + 1))
    world.prop_model('prickly_pear', full, far)


def boulder(world):
    """A group of three weathered stones, half sunk."""
    r = np.random.default_rng(54)

    def stones(rings, sides, count):
        m = Mesh()
        for k, (x, y, s) in enumerate(((0, 0, 1.0), (1.25, 0.5, 0.55), (-0.6, 1.0, 0.4))[:count]):
            q = np.random.default_rng(60 + k)
            bump = q.uniform(0.78, 1.15, (rings + 1, sides))
            bump[-1] = bump[-1][0]

            def at(i, j):
                e = -0.35 + (math.pi / 2 + 0.35) * i / rings
                a = j % sides * math.tau / sides
                b = bump[i, j % sides] * s
                return np.array([x + math.cos(a) * math.cos(e) * b * 1.05, y + math.sin(a) * math.cos(e) * b * 0.8, 0.62 * b * math.sin(e)])
            for i in range(rings):
                for j in range(sides):
                    low, high = 0.55 + 0.45 * i / rings, 0.55 + 0.45 * (i + 1) / rings
                    card(m, LOW, 'rock', [at(i, j), at(i, j + 1), at(i + 1, j + 1), at(i + 1, j)], (low, low, high, high))
        return m
    full = stones(3, 7, 3)
    full.box('plain', (0, 0, -0.3), (1.5, 1.2, 0.8), role=COL, faces='nsewt')
    world.prop_model('boulders', full, stones(2, 5, 2))


def hedge(world):
    """Two metres of clipped hedge."""
    r = np.random.default_rng(55)
    full, far = Mesh(), Mesh()
    for m in (full, far):
        block(m, LOW, 'hedge', (0, 0, -0.1), (2.04, 0.62, 0.92), faces='nsewt', tone=(0.62, 1.0))
    for k in range(26):
        x, side = r.uniform(-1, 1), r.integers(3)
        p, n = [((x, -0.31, r.uniform(0.1, 0.8)), -np.eye(3)[1]), ((x, 0.31, r.uniform(0.1, 0.8)), np.eye(3)[1]),
                ((x, r.uniform(-0.3, 0.3), 0.83), UP)][side]
        leaf_card(full, LOW, 'bush', np.array(p), n + r.normal(0, 0.5, 3), 0.42, (0.7 + 0.35 * p[2], 0.8 + 0.35 * p[2]), r.uniform(-3, 3))
    full.box('plain', (0, 0, -0.1), (2.0, 0.6, 0.9), role=COL, faces='nsewt')
    world.prop_model('hedge', full, far)


def flower_bed(world, name, cells):
    """A patch of low flowers, 2 m by 1 m."""
    r = np.random.default_rng(56)
    levels = [Mesh(), Mesh()]
    for m, n, size in ((levels[0], 26, 0.55), (levels[1], 6, 0.95)):
        for k in range(n):
            p = np.array([r.uniform(-0.9, 0.9), r.uniform(-0.4, 0.4), r.uniform(0.12, 0.26)])
            n3 = np.array([r.normal(0, 0.7), r.normal(0, 0.7), 0.75])
            leaf_card(m, LOW, cells[k % len(cells)], p, n3, size * r.uniform(0.8, 1.2), (0.7, 1.0), r.uniform(-3, 3))
    world.prop_model(name, *levels)


def low_props(world):
    shrub(world, 'bush', scatter_lobes(1, 3, 0.5, 0.75, 0.85), ('bush',), 46, 0.72, 61)
    shrub(world, 'scrub_green', scatter_lobes(2, 6, 2.4, 0.95, 0.75), ('sage', 'bush', 'sage'), 84, 0.85, 62)
    shrub(world, 'scrub_dry', scatter_lobes(3, 6, 2.6, 0.75, 0.70), ('dry', 'sage', 'dry'), 72, 0.80, 63)
    shrub(world, 'scrub_olive', scatter_lobes(5, 5, 1.7, 1.05, 0.95), ('bush', 'sage', 'bush'), 74, 0.90, 65, '#c9c890')
    shrub(world, 'oleander', scatter_lobes(4, 3, 0.5, 0.95, 1.10), ('pink', 'bush', 'pink'), 64, 0.85, 64)
    grass_prop(world, 'grass', 'grass')
    grass_prop(world, 'straw', 'straw')
    agave_prop(world)
    column_cactus(world)
    prickly_pear(world)
    boulder(world)
    hedge(world)
    flower_bed(world, 'flowers_red', ('red', 'white', 'red'))
    flower_bed(world, 'flowers_pink', ('pink', 'white', 'pink'))


# --- 3. Furniture ----------------------------------------------------------------

def block(m, a, cell, at, size, turn=0.0, tint='#ffffff', faces='nsewt', tone=(1.0, 1.0), role=NOCOL):
    """A box standing on `at`, each face showing the whole cell."""
    x, y, z = at
    w, d, h = (q / 2 for q in size)
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))

    def p(u, v, k):
        return x + u * w * c - v * d * s, y + u * w * s + v * d * c, z + 2 * h * k
    sides = {'s': ((-1, -1), (1, -1)), 'e': ((1, -1), (1, 1)), 'n': ((1, 1), (-1, 1)), 'w': ((-1, 1), (-1, -1))}
    for f, (q0, q1) in sides.items():
        if f in faces:
            card(m, a, cell, [p(*q0, 0), p(*q1, 0), p(*q1, 1), p(*q0, 1)], (tone[0], tone[0], tone[1], tone[1]), tint, role)
    if 't' in faces:
        card(m, a, cell, [p(-1, -1, 1), p(1, -1, 1), p(1, 1, 1), p(-1, 1, 1)], tone[1], tint, role)
    if 'b' in faces:
        card(m, a, cell, [p(-1, 1, 0), p(1, 1, 0), p(1, -1, 0), p(-1, -1, 0)], tone[0], tint, role)


BOARDS = [                                          # painted name boards: words, ground, ink
    ('SOUTH QUAY MARKET', '#efe3c8', '#7a3524'), ('MEET SOUTH QUAY', '#1d2430', '#f2b13c'), ('fish & citrus', '#2f6f73', '#f6ead0'),
    ('LOW TIDE BAR', '#26323a', '#ff9d6b'), ('THE UNDERDECK', '#e4572e', '#fff3dc'), ('COMMERCE PARKING', '#24508a', '#ffffff'),
    ('PAY HERE', '#24508a', '#ffd24a'), ('Overpass Garden', '#3d6b42', '#f6ead0'), ('KEEL & SONS  dry dock', '#1f3f5c', '#ffffff'),
    ('MERIDIAN PARK SHELL', '#f3e6cb', '#a5432f'), ('records  .  books', '#6b3d5c', '#f6ead0'), ('oranges', '#e08a2e', '#fff6e0'),
    ('flowers', '#7d9b57', '#fff6e0'), ('honey & bread', '#d8b25a', '#4a2f1a'), ('ceramics', '#4d7f91', '#fff6e0'),
    ('NO JUMPING  shallow', '#f3f0e6', '#a5281f'), ('PILLAR ROW', '#26323a', '#ffc65a')]
KIT = atlas('st_kit', 512, 1024, {
    **{f'board_{k}': (256 * (k % 2), 512 + 64 * (k // 2), 256, 64) for k in range(16)},
    'board_16': (288, 448, 224, 64),
    'chain': (0, 352, 128, 128), 'banner_a': (128, 352, 48, 160), 'banner_b': (176, 352, 48, 160), 'chalk': (224, 352, 64, 96),
    'rung': (288, 352, 96, 96), 'soil': (384, 352, 64, 64),
    'steel': (0, 0, 512, 32), 'timber': (0, 32, 512, 32),           # these two repeat along a pole
    'paint': (0, 64, 64, 64), 'slats': (64, 64, 128, 64), 'dumpster': (192, 64, 128, 64), 'concrete': (320, 64, 64, 64),
    'glow': (384, 64, 32, 32), 'dark': (416, 64, 32, 32), 'pane': (384, 96, 64, 32), 'mesh': (448, 64, 64, 64),
    'go': (0, 128, 48, 128), 'stop': (48, 128, 48, 128), 'walk': (96, 128, 48, 48), 'meter': (96, 176, 48, 80),
    'news': (144, 128, 64, 96), 'poster_a': (336, 128, 80, 128), 'poster_b': (416, 128, 80, 128),
    'stopsign': (0, 256, 96, 96), 'busstop': (96, 256, 48, 96), 'post_box': (144, 256, 64, 64),
})


@functools.lru_cache(None)
def font(size, bold=True, family='DejaVuSans'):
    return ImageFont.truetype(f'/usr/share/fonts/truetype/dejavu/{family}{"-Bold" if bold else ""}.ttf', size)


def write(img, text, at, size, colour, width=None, family='DejaVuSans'):
    """Centred text; shrunk to fit `width` pixels."""
    f = font(size, True, family)
    while width and f.getlength(text) > width and size > 6:
        size -= 1
        f = font(size, True, family)
    ImageDraw.Draw(img).text(at, text, fill=colour, font=f, anchor='mm')


@KIT.painter
def paint_kit(a, canvas):
    grime = cloud(512, 6, 6, 71)
    along = grime[:32]
    around = np.linspace(-1, 1, 32)[:, None]
    a.put(canvas, 'steel', image3((0.80 + 0.2 * along) * (1 - 0.18 * around ** 2)))
    wood = np.clip(0.55 * cloud(512, 4, 6, 72)[:, :32].T.repeat(16, 1)[:, :512] + 0.55 * along, 0, 1)
    a.put(canvas, 'timber', mix(srgb('#4b3a2b'), srgb('#97836b'), wood[..., None]))
    a.put(canvas, 'paint', image3(0.84 + 0.16 * grime[:64, :64]))
    slats = np.full((64, 128), 0.10)
    for k in range(5):
        slats[k * 13 + 1:k * 13 + 11] = 0.75 + 0.25 * grime[k * 20:k * 20 + 10, :128]
    a.put(canvas, 'slats', slats[..., None] * srgb('#c08e5c'))
    ribs = 0.72 + 0.28 * grime[100:164, :128]
    ribs[:, ::16] *= 0.55
    ribs[:, 1::16] *= 1.15
    ribs[44:] *= np.linspace(1, 0.6, 20)[:, None]
    a.put(canvas, 'dumpster', image3(ribs))
    a.put(canvas, 'concrete', image3(0.70 + 0.3 * grime[200:264, 200:264]))
    a.put(canvas, 'glow', np.ones((32, 32, 3)) * srgb('#fff4d6'))
    a.put(canvas, 'dark', np.ones((32, 32, 3)) * 0.10)
    glass = np.linspace(0.85, 0.45, 32)[:, None, None] * srgb('#a9c6d2') * np.ones((32, 64, 1))
    a.put(canvas, 'pane', glass)
    yy, xx = np.mgrid[:64, :64]
    net = np.where(((xx % 8) < 2) | ((yy % 8) < 2), 0.75, 0.16)
    a.put(canvas, 'mesh', image3(net))
    for cell, lit in (('go', 2), ('stop', 0)):
        img = Image.new('RGB', (96, 256), (22, 24, 24))
        d = ImageDraw.Draw(img)
        for k, (on, off) in enumerate((('#ff4a36', '#4a1612'), ('#ffb42e', '#4a3710'), ('#4dffa0', '#113f2a'))):
            y = 44 + k * 84
            d.ellipse((14, y - 34, 82, y + 34), fill=(8, 8, 8))
            d.ellipse((19, y - 29, 77, y + 29), fill=on if k == lit else off)
        a.put(canvas, cell, np.asarray(img) / 255.0)
    img = Image.new('RGB', (96, 96), (18, 18, 18))
    write(img, 'WAIT', (48, 48), 30, '#ff8a4a')
    a.put(canvas, 'walk', np.asarray(img) / 255.0)
    img = Image.new('RGB', (96, 160), (108, 114, 118))
    d = ImageDraw.Draw(img)
    d.rectangle((16, 16, 80, 60), fill=(186, 205, 178))
    write(img, '2:00', (48, 38), 22, '#2b3a2b')
    d.rectangle((40, 80, 56, 104), fill=(20, 20, 20))
    d.rectangle((16, 118, 80, 142), fill=(40, 88, 150))
    a.put(canvas, 'meter', np.asarray(img) / 255.0)
    img = Image.new('RGB', (128, 192), (230, 230, 226))
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, 128, 44), fill=(36, 60, 110))
    write(img, 'The Tide', (64, 22), 24, '#ffffff', 116, 'DejaVuSerif')
    d.rectangle((12, 56, 116, 150), fill=(24, 28, 34))
    d.rectangle((22, 64, 106, 142), fill=(236, 230, 214))
    write(img, 'HARBOR DEAL', (64, 76), 13, '#202020', 80)
    d.rectangle((28, 86, 100, 116), fill=(120, 140, 160))
    for y in (124, 130, 136):
        d.line((28, y, 100, y), fill=(120, 116, 110), width=2)
    a.put(canvas, 'news', np.asarray(img) / 255.0)
    for cell, back, big, small, ink in (('poster_a', '#e9b949', 'SOLERO', 'the orange that bites', '#a3341f'),
                                        ('poster_b', '#1d4e63', 'NIGHT TIDE', 'live at the pier', '#f3d9a4')):
        img = Image.new('RGB', (160, 256), back)
        d = ImageDraw.Draw(img)
        if cell == 'poster_a':
            d.ellipse((30, 70, 130, 170), fill='#e8742c')
            d.ellipse((44, 84, 116, 156), fill='#f29a45')
        else:
            d.ellipse((96, 30, 136, 70), fill='#f3d9a4')
            for k in range(5):
                d.arc((-20 + 36 * k, 130 + 8 * k, 70 + 36 * k, 190 + 8 * k), 180, 360, fill='#5aa3b5', width=6)
        write(img, big, (80, 208), 34, ink, 146)
        write(img, small, (80, 236), 14, ink, 146)
        a.put(canvas, cell, np.asarray(img) / 255.0)
    c = Canvas(96, 96)
    c.poly([(0.5 + 0.5 * math.cos(q), 0.5 + 0.5 * math.sin(q)) for q in np.arange(8) * math.tau / 8 + math.tau / 16], np.ones(3))
    c.poly([(0.5 + 0.46 * math.cos(q), 0.5 + 0.46 * math.sin(q)) for q in np.arange(8) * math.tau / 8 + math.tau / 16], srgb('#b3231d'))
    write(c.img, 'STOP', (c.w // 2, c.h // 2), 120, '#ffffff')
    a.put(canvas, 'stopsign', c.array())
    img = Image.new('RGB', (96, 192), (32, 92, 140))
    write(img, 'BUS', (48, 40), 34, '#ffffff')
    ImageDraw.Draw(img).rounded_rectangle((22, 70, 74, 120), 8, fill='#ffffff')
    ImageDraw.Draw(img).rectangle((28, 78, 68, 98), fill=(32, 92, 140))
    write(img, '4  11  27', (48, 158), 18, '#ffffff')
    a.put(canvas, 'busstop', np.asarray(img) / 255.0)
    img = Image.new('RGB', (128, 128), (44, 74, 122))
    write(img, 'POST', (64, 74), 30, '#ffffff')
    ImageDraw.Draw(img).rectangle((20, 26, 108, 38), fill=(12, 16, 24))
    a.put(canvas, 'post_box', np.asarray(img) / 255.0)


@KIT.painter
def paint_boards(a, canvas):
    """Name boards, banners, a menu, chain link, a bicycle wheel."""
    worn = 0.86 + 0.14 * cloud(512, 8, 5, 74)
    for k, (words, ground_, ink) in enumerate(BOARDS):
        img = Image.new('RGB', (1024, 256), ground_)
        ImageDraw.Draw(img).rectangle((14, 14, 1009, 241), outline=ink, width=8)
        write(img, words, (512, 128), 150, ink, 930, 'DejaVuSerif' if k % 3 == 2 else 'DejaVuSans')
        a.put(canvas, f'board_{k}', np.asarray(img) / 255.0 * worn[:256, :256].repeat(4, 1)[..., None])
    for cell, ground_, ink in (('banner_a', '#d9623f', '#ffeccb'), ('banner_b', '#2f7f86', '#ffeccb')):
        img = Image.new('RGB', (640, 192), ground_)
        write(img, 'MERIDIAN', (290, 96), 110, ink, 520)
        ImageDraw.Draw(img).ellipse((568, 66, 628, 126), fill='#f2b13c')
        a.put(canvas, cell, np.asarray(img.rotate(90, expand=True)) / 255.0)
    img = Image.new('RGB', (128, 192), '#22282a')
    ImageDraw.Draw(img).rectangle((2, 2, 125, 189), outline='#9a7a52', width=8)
    write(img, 'TODAY', (64, 34), 24, '#ffffff')
    for k in range(5):
        ImageDraw.Draw(img).line((24, 66 + 22 * k, 104 - 9 * (k % 3), 66 + 22 * k), fill=('#f2d9a0', '#e8e8e0')[k % 2], width=5)
    a.put(canvas, 'chalk', np.asarray(img) / 255.0)
    y, x = np.mgrid[:128, :128]
    wire = ((x + y) * 12 / 128 % 1 < 0.2) | ((x - y) * 12 / 128 % 1 < 0.2) | (y < 5) | (y > 123)
    a.put(canvas, 'chain', np.dstack([image3(0.62 + 0.12 * ((x + y) % 32 < 16)), wire * 1.0]))
    y, x = np.mgrid[-1:1:96j, -1:1:96j]
    r, q = np.hypot(x, y), np.arctan2(y, x)
    a.put(canvas, 'rung', np.dstack([image3(np.where(r > 0.82, 0.10, 0.7)),
                                     ((r < 0.98) & ((r > 0.80) | (r < 0.1) | (np.abs(np.sin(q * 5)) < 0.09 / np.maximum(r, 0.1)))) * 1.0]))
    a.put(canvas, 'soil', cloud(64, 8, 3, 75)[..., None] * srgb('#7a5a3e') + 0.05)


def image3(shade):
    return np.repeat(np.asarray(shade, float)[..., None], 3, 2)


def pole(m, path, r, sides=6, tint='#8b9093', cell='steel'):
    limb(m, KIT, cell, path, r, sides, 3.0, (0.75, 1.0), tint)


def spin(m, profile, sides, tint, cell='paint', at=(0, 0)):
    """A turned shape: profile [(radius, height), ...] from the bottom up."""
    a = np.arange(sides + 1) * math.tau / sides
    for (r0, z0), (r1, z1) in zip(profile, profile[1:]):
        for k in range(sides):
            c0, s0, c1, s1 = math.cos(a[k]), math.sin(a[k]), math.cos(a[k + 1]), math.sin(a[k + 1])
            card(m, KIT, cell, [(at[0] + r0 * c0, at[1] + r0 * s0, z0), (at[0] + r0 * c1, at[1] + r0 * s1, z0),
                                (at[0] + r1 * c1, at[1] + r1 * s1, z1), (at[0] + r1 * c0, at[1] + r1 * s0, z1)],
                 0.8 + 0.2 * (z1 > 0.3), tint)


def contact(m, w, d, dark=0.6, soft=0.45, at=(0, 0), z=0.04):
    """The dark a thing leaves where it stands: the sun's shadow alone leaves
    a bright gap under it. A see-through rectangle that fades at its rim."""
    x, y = at
    inner = [(x + a * (w / 2 - soft), y + b * (d / 2 - soft), z) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    outer = [(x + a * (w / 2 + soft), y + b * (d / 2 + soft), z) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    deep, none = (0.01, 0.01, 0.012, dark), (0.01, 0.01, 0.012, 0.0)
    p, c = [inner[k] for k in (0, 1, 2, 0, 2, 3)], [deep] * 6
    for k in range(4):
        j = (k + 1) % 4
        p += [outer[k], outer[j], inner[j], outer[k], inner[j], inner[k]]
        c += [none, none, deep, none, deep, deep]
    m.tris('plain_glass', p, np.zeros((len(p), 2)), np.array(c), NOCOL)


GREEN, IRON = '#4d7465', '#676d71'


def street_lamp(full, double=False):
    """Modern lamp: a tapering mast with a bowed arm over the road (+x)."""
    m = Mesh()
    s = 7 if full else 3
    if full:
        spin(m, [(0.17, -0.1), (0.17, 0.55), (0.10, 0.75)], 7, IRON)
        post(m, 0.1, 5)
    pole(m, [(0, 0, 0), (0, 0, 4.2), (0, 0, 8.4)], [0.10, 0.08, 0.055], s, IRON)
    for side in (1, -1) if double else (1,):
        path = [(0, 0, 8.2), (0.35 * side, 0, 8.75), (1.1 * side, 0, 9.0), (2.0 * side, 0, 9.05)]
        pole(m, path if full else path[::3], 0.045, 5 if full else 3, IRON)
        block(m, KIT, 'paint', (2.25 * side, 0, 8.96), (0.85, 0.30, 0.11), tint=IRON, faces='nsewt')
        card(m, KIT, 'glow', [(2.25 * side - 0.36, 0.11, 8.95), (2.25 * side + 0.36, 0.11, 8.95), (2.25 * side + 0.36, -0.11, 8.95), (2.25 * side - 0.36, -0.11, 8.95)])
    return m


def globe_lamp(full):
    """Old seaside lamp: a fluted green post with two milk-glass globes."""
    m = Mesh()
    s = 6 if full else 3
    if full:
        spin(m, [(0.20, -0.1), (0.20, 0.18), (0.12, 0.30), (0.13, 0.62), (0.07, 0.75)], 6, GREEN)
        post(m, 0.12, 3)
    pole(m, [(0, 0, 0.4), (0, 0, 3.75)], [0.07, 0.05], s, GREEN)
    pole(m, [(-0.42, 0, 3.72), (0, 0, 3.58), (0.42, 0, 3.72)], 0.03, 4 if full else 3, GREEN)
    globes = ((-0.42, 3.72), (0.42, 3.72), (0, 3.82))
    for x, z in globes:
        if full:
            spin(m, [(0.05, z), (0.17, z + 0.10), (0.19, z + 0.22), (0.12, z + 0.36), (0.0, z + 0.40)], 6, '#ffffff', 'glow', (x, 0))
        else:
            spin(m, [(0.06, z), (0.19, z + 0.20), (0.0, z + 0.40)], 5, '#ffffff', 'glow', (x, 0))
    return m


def signal(full, main, cross):
    """Traffic light on a far right corner. Drivers come along -y and see it
    ahead; the mast arm reaches over their lanes (+x). A second head faces the
    drivers of the cross street who come along -x."""
    m = Mesh()
    if full:
        spin(m, [(0.22, -0.1), (0.22, 0.35), (0.12, 0.5)], 7, IRON)
        post(m, 0.12, 5)
    pole(m, [(0, 0, 0), (0, 0, 6.2)], [0.12, 0.09], 7 if full else 3, IRON)
    pole(m, [(0, 0, 5.8), (3.2, 0, 6.15), (6.6, 0, 6.2)], [0.08, 0.06, 0.04], 5 if full else 3, IRON)

    def head(x, y, z, turn, cell):
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        block(m, KIT, 'dark', (x, y, z), (0.34, 0.24, 0.98), turn, '#8a8a80', 'nsewt' if full else 'ns')
        o = 0.135
        card(m, KIT, cell, [(x - 0.17 * c + o * s, y - 0.17 * s - o * c, z), (x + 0.17 * c + o * s, y + 0.17 * s - o * c, z),
                            (x + 0.17 * c + o * s, y + 0.17 * s - o * c, z + 0.98), (x - 0.17 * c + o * s, y - 0.17 * s - o * c, z + 0.98)])
        if full:                                    # hoods over the lenses
            for k in range(3):
                q = z + 0.30 + 0.325 * k
                f = o + 0.16
                card(m, KIT, 'dark', [(x - 0.14 * c + f * s, y - 0.14 * s - f * c, q - 0.03), (x + 0.14 * c + f * s, y + 0.14 * s - f * c, q - 0.03),
                                      (x + 0.14 * c + o * s, y + 0.14 * s - o * c, q), (x - 0.14 * c + o * s, y - 0.14 * s - o * c, q)])
    head(6.2, 0, 5.55, 180, main)
    head(3.4, 0, 5.5, 180, main)
    head(0.25, 0, 2.9, 180, main)
    head(0, -0.28, 2.9, 90, cross)
    if full:
        block(m, KIT, 'walk', (0.0, 0.2, 2.25), (0.3, 0.2, 0.3), tint='#ffffff', faces='nsew')
        block(m, KIT, 'paint', (0.0, 0.14, 1.05), (0.12, 0.06, 0.22), tint='#d8b32c')
    return m


def bench(full):
    m = Mesh()
    seat = [(-0.95, 0.26, 0.45), (0.95, 0.26, 0.45), (0.95, -0.24, 0.42), (-0.95, -0.24, 0.42)]
    card(m, KIT, 'slats', [seat[3], seat[2], seat[1], seat[0]])
    back = [(-0.95, 0.27, 0.52), (0.95, 0.27, 0.52), (0.95, 0.36, 0.92), (-0.95, 0.36, 0.92)]
    card(m, KIT, 'slats', back)
    if full:
        card(m, KIT, 'slats', [(q[0], q[1] + 0.03, q[2]) for q in (back[1], back[0], back[3], back[2])], 0.6)
        card(m, KIT, 'slats', [(-0.95, -0.24, 0.37), (0.95, -0.24, 0.37), (0.95, -0.24, 0.42), (-0.95, -0.24, 0.42)], 0.7)
        for x in (-0.8, 0.0, 0.8):
            block(m, KIT, 'paint', (x, -0.18, 0), (0.05, 0.05, 0.42), tint=IRON, faces='nsew')
            block(m, KIT, 'paint', (x, 0.28, 0), (0.05, 0.06, 0.9), tint=IRON, faces='nsew')
        for x in (-0.93, 0.93):
            block(m, KIT, 'paint', (x, 0.0, 0.62), (0.05, 0.5, 0.04), tint=IRON, faces='nsewtb')
        m.box('plain', (0, 0, 0), (1.9, 0.5, 0.45), role=COL, faces='nsewt')
        contact(m, 1.9, 0.5, 0.45, 0.24)
    return m


def shelter(full):
    """Bus shelter, open to the road (-y), with a lit poster at one end."""
    m = Mesh()
    block(m, KIT, 'paint', (0, 0.05, 2.45), (4.0, 1.7, 0.10), tint='#50565a', faces='nsewtb')
    for x in (-1.92, 1.92) if not full else (-1.92, -0.6, 0.7, 1.92):
        block(m, KIT, 'paint', (x, 0.75, 0), (0.07, 0.07, 2.45), tint=IRON, faces='nsew')
    for x0, x1 in ((-1.88, -0.64), (-0.56, 0.66), (0.74, 1.88)) if full else ():
        for z0, z1 in ((0.3, 1.25), (1.33, 2.3)):   # the back is clear glass: draw a rim and a slim tint
            for a, b in ((z0, z0 + 0.05), (z1 - 0.05, z1)):
                card(m, KIT, 'pane', [(x0, 0.75, a), (x1, 0.75, a), (x1, 0.75, b), (x0, 0.75, b)])
    block(m, KIT, 'paint', (1.92, 0.1, 0.1), (0.14, 1.25, 2.1), tint=IRON, faces='nst')
    for x, cell, flip in ((2.0, 'poster_a', 1), (1.84, 'poster_b', -1)):
        card(m, KIT, cell, [(x, 0.1 - 0.62 * flip, 0.12), (x, 0.1 + 0.62 * flip, 0.12), (x, 0.1 + 0.62 * flip, 2.18), (x, 0.1 - 0.62 * flip, 2.18)])
    if full:
        block(m, KIT, 'slats', (-0.6, 0.45, 0.42), (2.2, 0.36, 0.05), faces='nsewtb')
        for x in (-1.5, 0.3):
            block(m, KIT, 'paint', (x, 0.45, 0), (0.06, 0.3, 0.42), tint=IRON, faces='nsew')
        pole(m, [(-2.5, -0.6, 0), (-2.5, -0.6, 2.7)], 0.035, 5)
        for y, f in ((-0.62, 1), (-0.58, -1)):
            card(m, KIT, 'busstop', [(-2.5 - 0.22 * f, y, 1.9), (-2.5 + 0.22 * f, y, 1.9), (-2.5 + 0.22 * f, y, 2.75), (-2.5 - 0.22 * f, y, 2.75)])
        m.box('plain', (1.92, 0.1, 0), (0.14, 1.25, 2.4), role=COL, faces='nsew')
        m.box('plain', (0, 0.75, 0), (3.9, 0.07, 2.4), role=COL, faces='nsew')
    return m


def small_props(world):
    """Bins, hydrants, meters and the rest: a few dozen triangles each."""
    def two(name, make):
        world.prop_model(name, make(True), make(False))

    # As the ones in `lamps`, but not objects of their own in Studio.
    lamp = lambda *at: world.light('#ffe0b8', 1.0, 12.0, at)
    for name, make, lights in (('street_lamp', street_lamp, [lamp(2.2, 0, 8.5)]),
                               ('street_lamp_double', lambda full: street_lamp(full, True), [lamp(2.2, 0, 8.5), lamp(-2.2, 0, 8.5)]),
                               ('globe_lamp', globe_lamp, [lamp(0, 0, 3.6)])):
        world.prop_model(name, make(True), make(False), lights=lights)
    two('signal_go', lambda full: signal(full, 'go', 'stop'))
    two('signal_stop', lambda full: signal(full, 'stop', 'go'))
    two('bench', bench)
    two('bus_shelter', shelter)

    def bin_(full):
        m = Mesh()
        s = 10 if full else 4
        spin(m, [(0.24, 0), (0.29, 0.12), (0.30, 0.82)], s, '#86a596', 'mesh' if full else 'paint')
        spin(m, [(0.33, 0.82), (0.33, 0.90), (0.20, 1.0), (0.0, 1.03)] if full else [(0.33, 0.82), (0.0, 1.03)], s, '#5a6e64')
        if full:
            post(m, 0.25, 0.9)
        return m
    two('bin', bin_)

    def hydrant(full):
        m = Mesh()
        if not full:
            spin(m, [(0.13, 0), (0.12, 0.6), (0.0, 0.75)], 4, '#c23a26')
            return m
        spin(m, [(0.18, 0), (0.18, 0.06), (0.12, 0.09), (0.12, 0.50), (0.17, 0.52), (0.17, 0.57), (0.11, 0.68), (0.04, 0.73), (0.04, 0.79), (0.0, 0.79)], 6, '#c23a26')
        for at, size in (((0.17, 0, 0.36), (0.12, 0.12, 0.12)), ((-0.17, 0, 0.36), (0.12, 0.12, 0.12)), ((0, -0.18, 0.31), (0.16, 0.13, 0.16))):
            block(m, KIT, 'paint', at, size, tint='#d9c25a', faces='nsewtb')
        post(m, 0.13, 0.75)
        return m
    two('hydrant', hydrant)

    def meter(full):
        m = Mesh()
        pole(m, [(0, 0, 0), (0, 0, 1.12)], 0.032, 5 if full else 3)
        block(m, KIT, 'paint', (0, 0, 1.08), (0.17, 0.11, 0.30), tint='#6d7478')
        card(m, KIT, 'meter', [(-0.08, -0.065, 1.09), (0.08, -0.065, 1.09), (0.08, -0.065, 1.36), (-0.08, -0.065, 1.36)])
        if full:
            spin(m, [(0.085, 1.38), (0.06, 1.45), (0.0, 1.47)], 6, '#50565a')
        return m
    two('parking_meter', meter)

    def news(tint):
        def make(full):
            m = Mesh()
            block(m, KIT, 'paint', (0, 0, 0.28), (0.48, 0.42, 0.80), tint=tint, faces='nsewt')
            card(m, KIT, 'news', [(-0.22, -0.23, 0.32), (0.22, -0.23, 0.32), (0.22, -0.23, 1.04), (-0.22, -0.23, 1.04)])
            block(m, KIT, 'paint', (0, 0, 0), (0.2, 0.2, 0.28), tint=IRON, faces='nsew')
            if full:
                block(m, KIT, 'paint', (0, 0, 0), (0.44, 0.38, 0.04), tint=IRON)
                m.box('plain', (0, 0, 0), (0.48, 0.42, 1.05), role=COL, faces='nsewt')
            return m
        return make
    two('news_box_blue', news('#2f5288'))
    two('news_box_red', news('#a83a2c'))

    def post_box(full):
        m = Mesh()
        block(m, KIT, 'post_box', (0, 0, 0.18), (0.55, 0.5, 0.95), faces='nsew')
        block(m, KIT, 'paint', (0, 0, 1.13), (0.5, 0.42, 0.10), tint='#2c4a7a')
        if full:
            for x in (-0.22, 0.22):
                block(m, KIT, 'paint', (x, 0, 0), (0.06, 0.42, 0.2), tint='#24344e', faces='nsew')
            m.box('plain', (0, 0, 0), (0.55, 0.5, 1.2), role=COL, faces='nsewt')
        return m
    two('post_box', post_box)

    def bollard(full):
        m = Mesh()
        s = 8 if full else 4
        spin(m, [(0.09, 0), (0.09, 0.80), (0.075, 0.90), (0.0, 0.93)] if full else [(0.09, 0), (0.09, 0.9), (0.0, 0.93)], s, IRON)
        if full:
            spin(m, [(0.097, 0.66), (0.097, 0.74)], s, '#e8e4d8')
            post(m, 0.09, 0.9)
        return m
    two('bollard', bollard)

    def planter(full):
        m = Mesh()
        s = 12 if full else 6
        spin(m, [(0.40, 0), (0.62, 0.50), (0.66, 0.58), (0.60, 0.58), (0.56, 0.50), (0.0, 0.50)], s, '#cfc4b0', 'concrete')
        for p, uv, c in m.parts[(NOCOL, 'st_kit')][-s:]:
            c[:, :3] *= rgb('#6b5236')                 # the soil
        if full:
            m.box('plain', (0, 0, 0), (1.0, 1.0, 0.55), role=COL, faces='nsewt')
        return m
    two('planter', planter)

    def dumpster(full):
        m = Mesh()
        block(m, KIT, 'dumpster', (0, 0, 0.12), (1.9, 1.15, 1.05), tint='#4d7258', faces='nsew', tone=(0.7, 1.0))
        a, b = [(-0.97, -0.6, 1.18), (0.97, -0.6, 1.18), (0.97, 0.6, 1.42), (-0.97, 0.6, 1.42)], '#2b2f30'
        card(m, KIT, 'paint', a, 1, b)
        for x in (-0.95, 0.95):
            card(m, KIT, 'dumpster', [(x, -0.575, 1.17), (x, 0.575, 1.17), (x, 0.575, 1.40), (x, -0.575, 1.17)], 0.9, '#4d7258')
        card(m, KIT, 'dumpster', [(0.95, 0.575, 1.17), (-0.95, 0.575, 1.17), (-0.95, 0.575, 1.40), (0.95, 0.575, 1.40)], 0.9, '#4d7258')
        if full:
            for x in (-0.75, 0.75):
                for y in (-0.42, 0.42):
                    block(m, KIT, 'dark', (x, y, 0), (0.10, 0.16, 0.14), faces='nsew')
                block(m, KIT, 'paint', (x * 1.32, 0, 0.75), (0.08, 0.7, 0.10), tint='#3a5644', faces='nsewtb')
            block(m, KIT, 'paint', (0.35, -0.2, 1.25), (0.5, 0.4, 0.22), 15, '#23262a', tone=(0.8, 1.2))    # a full bag
            m.box('plain', (0, 0, 0), (1.9, 1.15, 1.3), role=COL, faces='nsewt')
        return m
    two('dumpster', dumpster)

    def utility_pole(full):
        m = Mesh()
        limb(m, KIT, 'timber', [(0, 0, -0.4), (0.02, 0, 5), (0, 0, 10.2)], [0.17, 0.14, 0.11], 7 if full else 3, 3.0, (0.6, 1.0))
        block(m, KIT, 'timber', (0, 0.12, 9.35), (2.5, 0.10, 0.13), tint='#c0b0a0', faces='nsewtb' if full else 'nst')
        if full:
            block(m, KIT, 'timber', (0, 0.12, 8.45), (1.7, 0.09, 0.12), tint='#c0b0a0', faces='nsewtb')
            for x in WIRES:
                spin(m, [(0.04, 9.48), (0.055, 9.55), (0.03, 9.62), (0.0, 9.64)], 5, '#5f7f86', 'paint', (x, 0.12))
            post(m, 0.14, 6)
        spin(m, [(0.0, 7.3), (0.24, 7.32), (0.24, 8.1), (0.0, 8.2)], 8 if full else 4, '#8d9294', 'paint', (0.36, -0.1))
        return m
    two('utility_pole', utility_pole)

    def stop_sign(full):
        m = Mesh()
        pole(m, [(0, 0, 0), (0, 0, 2.75)], 0.03, 5 if full else 3)
        card(m, KIT, 'stopsign', [(-0.38, -0.05, 2.0), (0.38, -0.05, 2.0), (0.38, -0.05, 2.76), (-0.38, -0.05, 2.76)])
        return m
    two('stop_sign', stop_sign)


WIRES = (-1.1, -0.45, 0.45, 1.1)                    # where the wires sit on a pole's cross-arm



# --- 4. Parked cars ----------------------------------------------------------------
# The nose points along +y, like the drivable cars'. A body is a row of
# cross-sections from nose to tail; the wheel arches are cut into its lower edge.

CARS = atlas('st_cars', 512, 512, {
    'side_4': (0, 0, 512, 64), 'side_2': (0, 64, 512, 64), 'side_box': (0, 128, 512, 64), 'side_taxi': (0, 192, 512, 64),
    'paint': (0, 256, 64, 64), 'glass': (64, 256, 128, 64), 'glass_side': (192, 256, 128, 64), 'dark': (320, 256, 32, 32),
    'chrome': (352, 256, 32, 32), 'tyre': (320, 288, 32, 32), 'plate': (352, 288, 32, 16), 'lamp_red': (384, 256, 64, 32),
    'lamp': (384, 288, 64, 32), 'round': (448, 256, 64, 64),
    'wheel': (0, 320, 96, 96), 'wire': (96, 320, 96, 96), 'steelie': (192, 320, 96, 96),
    'grille': (288, 320, 128, 48), 'grille_old': (288, 368, 128, 48), 'taxi_sign': (416, 320, 96, 32), 'bed': (416, 352, 64, 64),
    'van_text': (0, 416, 256, 64),
})


def side_panel(doors, crease=0.62, handles=True, checker=False):
    """White flank with door gaps, a sky-lit shoulder and road dirt below.
    doors: the gaps' places along the car, 0 the tail, 1 the nose."""
    w, h = 1024, 128
    t = np.linspace(1, 0, h)[:, None]                   # height
    shade = np.where(t > crease, 0.90 + 0.10 * (t - crease) / (1 - crease), 0.72 + 0.14 * t / crease)
    shade = shade - 0.16 * np.clip(0.22 - t, 0, 1) / 0.22
    shade = np.repeat(shade, w, 1) + 0.03 * (cloud(1024, 10, 4, 81)[:h] - 0.5)
    a = np.repeat(shade[..., None], 3, 2)
    a[t[:, 0] < 0.25] *= np.array([1.0, 0.97, 0.92])    # dust
    img = Image.fromarray((np.clip(a, 0, 1) * 255).astype('u1'))
    d = ImageDraw.Draw(img)
    if checker:
        for k in range(64):
            for row in (0, 1):
                d.rectangle((k * 16, 46 + row * 10, k * 16 + 15, 55 + row * 10), fill=(26, 26, 26) if (k + row) % 2 else (245, 245, 240))
        write(img, 'BAYLINE CAB', (540, 88), 24, '#1c1c1c', 220)
    for x in doors:
        d.line((x * w, 4, x * w, h * 0.86), fill=(58, 58, 60), width=4)
    d.line((min(doors) * w, h * 0.86, max(doors) * w, h * 0.86), fill=(70, 70, 72), width=3)
    if handles:
        for x in doors[:-1]:
            d.rounded_rectangle((x * w + 12, 26, x * w + 46, 34), 3, fill=(70, 70, 74))
    d.rectangle((w - 40, 30, w - 14, 44), fill=(214, 128, 50))      # side markers
    d.rectangle((8, 30, 34, 44), fill=(170, 40, 34))
    return np.asarray(img) / 255.0


@CARS.painter
def paint_cars(a, canvas):
    a.put(canvas, 'side_4', side_panel([0.24, 0.46, 0.68]))
    a.put(canvas, 'side_2', side_panel([0.36, 0.67]))
    a.put(canvas, 'side_box', side_panel([0.30, 0.52, 0.74], 0.75))
    a.put(canvas, 'side_taxi', side_panel([0.24, 0.46, 0.68], checker=True))
    a.put(canvas, 'paint', image3(0.95 + 0.05 * cloud(64, 4, 3, 82)))
    y, x = np.mgrid[1:0:128j, 0:1:256j]
    # the sky above, a line of houses, the dark inside with seats
    sky = mix(srgb('#6f8a99'), srgb('#c3dae4'), np.clip((y - 0.45) / 0.55, 0, 1)[..., None])
    skyline = 0.36 + 0.10 * cloud(256, 12, 2, 83)[0][None]
    inside = mix(srgb('#1d2529'), srgb('#46565e'), np.clip(y * 1.6, 0, 1)[..., None])
    glass = np.where((y > skyline)[..., None], sky * 0.62 + inside * 0.38, inside)
    streak = np.exp(-((x + 0.45 * y - 0.75) / 0.05) ** 2) + 0.6 * np.exp(-((x + 0.45 * y - 0.92) / 0.02) ** 2)
    glass = glass + 0.16 * streak[..., None]
    for cell, seats in (('glass', (0.28, 0.72)), ('glass_side', (0.30, 0.62))):
        g = glass.copy()
        for q in seats:
            head = ((x - q) / 0.075) ** 2 + ((y - 0.52) / 0.17) ** 2 < 1
            g[head | ((np.abs(x - q) < 0.13) & (y < 0.40))] *= 0.55
        a.put(canvas, cell, g)
    a.put(canvas, 'dark', np.ones((32, 32, 3)) * srgb('#3c3f42'))
    a.put(canvas, 'tyre', np.ones((32, 32, 3)) * srgb('#34353a'))
    a.put(canvas, 'chrome', np.linspace(1.0, 0.45, 32)[:, None, None] * np.ones((32, 32, 3)) * srgb('#dfe5ea'))
    img = Image.new('RGB', (128, 64), '#e9e6da')
    write(img, '7KMR204', (64, 40), 27, '#27406b', 108)
    ImageDraw.Draw(img).rectangle((0, 0, 128, 14), fill='#d98f3c')
    a.put(canvas, 'plate', np.asarray(img) / 255.0)
    y, x = np.mgrid[1:0:64j, 0:1:128j]
    red = mix(srgb('#6e1512'), srgb('#d8392c'), (0.3 + 0.7 * ((x * 8) % 1 < 0.8) * (0.4 + 0.6 * y))[..., None])
    red[(x > 0.36) & (x < 0.58)] = srgb('#e9e2d6')
    a.put(canvas, 'lamp_red', red)
    lamp = mix(srgb('#8b9aa3'), srgb('#f6f7f2'), np.clip(1.2 - 2.6 * np.abs(y - 0.5), 0, 1)[..., None])
    lamp[(np.hypot((x - 0.35) * 2, y - 0.5) < 0.30)] = srgb('#ffffff')
    lamp[x > 0.86] = srgb('#e08a35')
    a.put(canvas, 'lamp', lamp)
    y, x = np.mgrid[1:-1:128j, -1:1:128j]
    r = np.hypot(x, y)
    disc = np.where((r < 0.8)[..., None], mix(srgb('#ffffff'), srgb('#aab6bc'), np.clip(r, 0, 1)[..., None]), srgb('#c9ced1'))
    a.put(canvas, 'round', np.dstack([disc, r < 0.98]))
    y, x = np.mgrid[1:-1:192j, -1:1:192j]
    r, q = np.hypot(x, y), np.arctan2(y, x)
    for cell in ('wheel', 'wire', 'steelie'):
        wheel = np.ones((192, 192, 3)) * srgb('#33343a')
        wheel[np.abs(r - 0.86) < 0.015] = srgb('#4a4b50')
        rim = r < 0.70
        if cell == 'wheel':                         # five double spokes
            open_ = (np.abs(((q * 5 / math.tau) % 1) - 0.5) > 0.22) & (r > 0.22) & (r < 0.60)
            face = mix(srgb('#dadde0'), srgb('#90969b'), (r / 0.7)[..., None])
        elif cell == 'wire':
            open_ = (((q * 24 / math.tau) % 1) > 0.42) & (r > 0.20) & (r < 0.60)
            face = np.ones((192, 192, 3)) * srgb('#eef0f2')
            wheel[np.abs(r - 0.80) < 0.045] = srgb('#ece8dc')       # white wall
        else:
            open_ = (((q * 10 / math.tau) % 1) > 0.55) & (r > 0.42) & (r < 0.56)
            face = mix(srgb('#c5c8ca'), srgb('#85898c'), (r / 0.7)[..., None])
        wheel[rim] = face[rim]
        wheel[open_ & rim] = srgb('#26282b')
        wheel[(r > 0.64) & rim] = srgb('#e2e5e7')
        wheel[r < 0.09] = srgb('#6d7175')
        a.put(canvas, cell, np.dstack([wheel, r < 1.0]))
    y, x = np.mgrid[1:0:96j, 0:1:256j]
    bars = np.where((y * 7) % 1 < 0.35, 0.42, 0.10)
    bars = np.where((x < 0.03) | (x > 0.97) | (y < 0.07) | (y > 0.93), 0.72, bars)
    a.put(canvas, 'grille', image3(bars))
    bars = np.where((x * 26) % 1 < 0.5, 0.86, 0.14)
    a.put(canvas, 'grille_old', image3(np.where((y < 0.12) | (y > 0.88), 0.9, bars)))
    img = Image.new('RGB', (192, 64), '#f3c33a')
    write(img, 'TAXI', (96, 33), 42, '#1b1b1b')
    a.put(canvas, 'taxi_sign', np.asarray(img) / 255.0)
    img = Image.new('RGB', (512, 128), '#f4f4f2')
    write(img, 'PELICAN PLUMBING', (256, 46), 40, '#1f5f86', 470)
    write(img, 'day and night  555-0148', (256, 92), 26, '#c4512e', 440)
    a.put(canvas, 'van_text', np.asarray(img) / 255.0)
    floor = 0.36 + 0.10 * ((np.mgrid[0:1:64j, 0:1:64j][1] * 8) % 1 < 0.5)
    a.put(canvas, 'bed', image3(floor))


def shape(length, width, height, axles, wheel, belt, hood, deck, glass, **more):
    """glass: windscreen foot, roof front, roof rear, rear window foot (y)."""
    return {'L': length, 'W': width, 'H': height, 'axles': axles, 'r': wheel, 'belt': belt, 'hood': hood, 'deck': deck,
            'glass': glass, 'side': 'side_4', 'rim': 'wheel', 'nose': 0.10, 'inset': 0.76, 'sill': 0.0, 'panel': None,
            'open': None, 'old': False, **more}


SHAPES = {
    'sedan': shape(4.70, 1.84, 1.45, (1.42, -1.36), 0.33, 0.93, 0.86, 0.98, (0.98, 0.28, -0.92, -1.62)),
    'hatchback': shape(3.95, 1.74, 1.50, (1.24, -1.22), 0.31, 0.95, 0.90, 0.98, (1.02, 0.36, -1.35, -1.86), side='side_2'),
    'suv': shape(4.75, 1.96, 1.80, (1.48, -1.38), 0.39, 1.14, 1.06, 1.14, (1.02, 0.52, -1.92, -2.24), inset=0.82, sill=0.06, rails=True),
    'pickup': shape(5.40, 1.98, 1.86, (1.72, -1.52), 0.40, 1.13, 1.08, 1.13, (1.14, 0.62, -0.42, -0.56), side='side_2', inset=0.82,
                    sill=0.10, open=(-0.62, -2.60), rim='steelie'),
    'van': shape(5.15, 1.98, 2.18, (1.75, -1.50), 0.35, 1.16, 1.12, 1.16, (2.02, 1.12, -2.45, -2.56), side='side_box', inset=0.86,
                 panel=0.55, rim='steelie'),
    'coupe': shape(4.42, 1.86, 1.29, (1.32, -1.34), 0.34, 0.86, 0.78, 0.92, (0.78, 0.02, -0.72, -1.75), side='side_2', nose=0.18),
    'lowrider': shape(5.45, 1.98, 1.36, (1.66, -1.55), 0.32, 0.86, 0.84, 0.86, (0.86, 0.34, -0.86, -1.40), side='side_2', rim='wire',
                      nose=0.04, old=True, sill=-0.05),
}
SHAPES['taxi'] = {**SHAPES['sedan'], 'side': 'side_taxi', 'rim': 'steelie', 'sign': True}


def car_body(m, q, tint, stations):
    """The painted hull. stations: how finely an arch is cut (0 = none)."""
    L, half, r = q['L'] / 2, q['W'] / 2, q['r']
    sill = r * 0.62 + q['sill']
    arch = r + 0.075
    cuts = {L: 0, L - 0.10: 0, L - 0.42: 0, -L: 0, -L + 0.08: 0, -L + 0.40: 0, q['glass'][0]: 0, q['glass'][3]: 0}
    if q['open']:
        cuts.update({q['open'][0]: 0, q['open'][1]: 0})
    cuts = {y: z for y, z in cuts.items() if all(abs(y - a) > arch + 0.03 for a in q['axles']) or not stations}
    cuts = {y: sill for y in cuts}
    if stations:
        for a in q['axles']:
            for k in range(stations + 1):
                e = math.pi * k / stations
                cuts[a + arch * math.cos(e)] = r + arch * math.sin(e) * 0.98
            cuts[a + arch + 0.012] = cuts[a - arch - 0.012] = sill
    ys = sorted(cuts, reverse=True)
    wind, _, _, rear = q['glass']

    def section(y):
        front, back = (L - y) / 0.42, (y + L) / 0.40
        round_ = 1 - q['nose'] * max(0, 1 - front) ** 2 - 0.05 * max(0, 1 - back) ** 2
        w = half * round_
        if y >= wind:                               # the bonnet falls towards the nose
            t = (y - wind) / (L - wind)
            top = q['belt'] + (q['hood'] - q['belt']) * t - 0.10 * t ** 3 * (1 - 0.5 * q['old'])
        elif y <= rear:
            t = (rear - y) / max(L + rear, 1e-3)
            top = q['belt'] + (q['deck'] - q['belt']) * min(1.0, 2 * t) - 0.05 * t ** 3
        else:
            top = q['belt']
        low = cuts[y]
        belly = max(low + 0.02, 0.52 * q['belt'] + 0.10)
        edge = top - 0.07
        return [(w * 0.93, low), (w, belly), (w * 0.985, max(edge, belly + 0.01)), (w * 0.90, top), (0.0, top + 0.035)]
    rows = [(y, section(y)) for y in ys]
    base = min(0.2, sill)
    colour = rgb(tint)
    lower = {'side': q['side']}

    def strip(k, y0, s0, y1, s1, side, cell, tones):
        (x0, z0), (x1, z1) = s0[k], s0[k + 1]
        (x2, z2), (x3, z3) = s1[k + 1], s1[k]
        p = np.array([(x0 * side, y0, z0), (x1 * side, y0, z1), (x2 * side, y1, z2), (x3 * side, y1, z3)])
        if cell == 'paint':
            uv = CARS.uv('paint', [0, 1, 1, 0], [0, 0, 1, 1])
        else:
            uv = CARS.uv(cell, (p[:, 1] + L) / (2 * L), (p[:, 2] - base) / (q['belt'] - base))
        order = [0, 2, 1, 0, 3, 2] if side < 0 else [0, 1, 2, 0, 2, 3]
        t = np.array([tones[0], tones[1], tones[1], tones[0]])
        m.tris('st_cars', p[order], uv[order], np.minimum(colour * t[order][:, None], 1), NOCOL)
    for (y0, s0), (y1, s1) in zip(rows, rows[1:]):
        hollow = q['open'] and y1 < q['open'][0] - 0.01 and y0 > q['open'][1] + 0.01
        for side in (-1, 1):
            strip(0, y0, s0, y1, s1, side, lower['side'], (0.72, 0.95))
            strip(1, y0, s0, y1, s1, side, lower['side'], (0.95, 1.0))
            strip(2, y0, s0, y1, s1, side, 'paint', (1.0, 1.08))
            if not hollow and not (rear - 0.01 < y1 and y0 < wind + 0.01):
                strip(3, y0, s0, y1, s1, side, 'paint', (1.0, 0.96))
    for (y, s), way in ((rows[0], 1), (rows[-1], -1)):          # nose and tail
        for (x0, z0), (x1, z1), t0, t1 in zip(s, s[1:], (0.7, 0.9, 0.95, 1.0), (0.9, 0.95, 1.0, 1.0)):
            a, b = [(x0 * way, y, z0), (-x0 * way, y, z0)], [(-x1 * way, y, z1), (x1 * way, y, z1)]
            card(m, CARS, 'paint', a[::-1] + b[::-1] if way > 0 else a[::-1] + b[::-1], (t0, t0, t1, t1), tint)
    return rows


def car_cabin(m, q, tint, fine):
    """Glass, pillars and roof."""
    wind, front, back, rear = q['glass']
    foot, top = q['W'] / 2 * 0.90, q['W'] / 2 * q['inset']
    z0, z1 = q['belt'] - 0.01, q['H'] - 0.05
    A, B, C, D = (foot, wind), (top, front), (top, back), (foot, rear)

    def at(side, p, z, out=0.0):
        return np.array([side * (p[0] + out), p[1], z])
    rear_z = q['belt'] + (q['deck'] - q['belt']) * 0.6
    card(m, CARS, 'glass', [at(1, A, z0), at(-1, A, z0), at(-1, B, z1), at(1, B, z1)])
    card(m, CARS, 'paint' if q['panel'] else 'glass', [at(-1, D, rear_z), at(1, D, rear_z), at(1, C, z1), at(-1, C, z1)], 0.9, tint if q['panel'] else '#ffffff')
    for s in (-1, 1):
        quad = [at(s, D, z0), at(s, A, z0), at(s, B, z1), at(s, C, z1)]
        card(m, CARS, 'glass_side', quad if s > 0 else [quad[1], quad[0], quad[3], quad[2]])
        lean = np.array([s * 0.014, 0, 0.006])

        def bar(p, w0, r_, w1, cell='paint', colour=tint, tone=0.95):
            """An upright from p at the belt (w0 wide) to r_ at the roof (w1 wide)."""
            e = [np.array([s * foot, p, z0]) + lean, np.array([s * foot, p + w0, z0]) + lean,
                 np.array([s * top, r_ + w1, z1]) + lean, np.array([s * top, r_, z1]) + lean]
            card(m, CARS, cell, e if s > 0 else [e[1], e[0], e[3], e[2]], tone, colour)
        bar(wind - 0.12, 0.12, front - 0.09, 0.09)                          # A
        bar(rear, 0.34 if not q['open'] else 0.12, back, 0.22 if not q['open'] else 0.12)          # C
        middle = (front + back) / 2 + (0.1 if not q['panel'] else 0)
        if q['panel']:                              # a van's blind side
            bar(rear, q['panel'] - rear, back, q['panel'] - back)
            if fine:
                e = [(s * (foot * 0.995 + top * 0.005) + s * 0.028, y, z) for y, z in ((-2.0, 1.25), (0.3, 1.25))]
                k = (1.25 + 0.5 - z0) / (z1 - z0)
                xx = s * (foot + (top - foot) * k + 0.028)
                x0 = s * (foot + (top - foot) * (1.25 - z0) / (z1 - z0) + 0.028)
                e = [(x0, -1.9, 1.25), (x0, 0.2, 1.25), (xx, 0.2, 1.75), (xx, -1.9, 1.75)]
                card(m, CARS, 'van_text', e if s > 0 else [e[1], e[0], e[3], e[2]], 1.0, tint)
        elif not q['open'] and q['side'] != 'side_2':
            bar(middle - 0.05, 0.08, middle - 0.05, 0.07, 'dark', '#ffffff', 1.0)
        if fine:                                    # the windscreen's frame
            e = [at(s, A, z0), at(s, (foot - 0.07, wind), z0), at(s, (top - 0.06, front), z1), at(s, B, z1)]
            e = [v + np.array([0, 0.014, 0.01]) for v in e]
            card(m, CARS, 'paint', e if s > 0 else [e[1], e[0], e[3], e[2]], 0.9, tint)
    # the roof: a shallow slab with a soft edge
    inner = 0.13
    ring = [np.array(v) for v in ((-top - 0.012, front + 0.03, z1 - 0.01), (-top - 0.012, back - 0.03, z1 - 0.01),
                                  (top + 0.012, back - 0.03, z1 - 0.01), (top + 0.012, front + 0.03, z1 - 0.01))]
    lid = [np.array(v) for v in ((-top + inner, front - inner, q['H']), (-top + inner, back + inner, q['H']),
                                 (top - inner, back + inner, q['H']), (top - inner, front - inner, q['H']))]
    card(m, CARS, 'paint', lid, 1.0, tint)
    for k in range(4):
        j = (k + 1) % 4
        card(m, CARS, 'paint', [ring[k], ring[j], lid[j], lid[k]], (0.9, 0.9, 1, 1), tint)
    if q.get('rails') and fine:
        for s in (-1, 1):
            block(m, CARS, 'dark', (s * (top - 0.05), (front + back) / 2 - 0.1, q['H']), (0.05, 1.9, 0.07), faces='nsewt')
    if q.get('sign'):
        block(m, CARS, 'taxi_sign', (0, (front + back) / 2, q['H']), (0.72, 0.22, 0.2), faces='nsewt')


def car_wheels(m, q, sides):
    half = q['W'] / 2
    for y in q['axles']:
        for s in (-1, 1):
            r, x = q['r'], s * (half - 0.005)
            a = np.arange(sides) * math.tau / sides + 0.2
            rim = [(y + r * math.cos(k), r + r * math.sin(k)) for k in a]
            uv = [CARS.uv(q['rim'], 0.5 + 0.49 * math.cos(k), 0.5 + 0.49 * math.sin(k)) for k in a]
            for k in range(1, sides - 1):
                order = (0, k, k + 1) if s > 0 else (0, k + 1, k)
                m.tris('st_cars', [(x, *rim[i]) for i in order], [uv[i] for i in order], role=NOCOL)
            for k in range(sides):
                j = (k + 1) % sides
                if rim[k][1] > r * 1.3 and rim[j][1] > r * 1.3:
                    continue                        # hidden in the arch
                e = [(x - s * 0.22, *rim[k]), (x, *rim[k]), (x, *rim[j]), (x - s * 0.22, *rim[j])]
                card(m, CARS, 'tyre', e if s > 0 else e[::-1], 0.8)


def car_details(m, q, tint, rows, fine):
    L, half, belt = q['L'] / 2, q['W'] / 2, q['belt']
    chrome = 'chrome' if q['old'] or q['side'] == 'side_2' and q['open'] else 'dark'
    for way, (y, s) in ((1, rows[0]), (-1, rows[-1])):
        w, z_top = s[2][0], s[2][1]
        y += way * 0.022

        def plate(cell, x0, x1, z0, z1, tone=1.0, colour='#ffffff', o=0.0):
            e = [(x1, y + way * o, z0), (x0, y + way * o, z0), (x0, y + way * o, z1), (x1, y + way * o, z1)]
            card(m, CARS, cell, e if way > 0 else [e[1], e[0], e[3], e[2]], tone, colour)
        low = s[0][1]
        if way > 0:
            tall = 0.20 if q['r'] > 0.36 else 0.15
            if q['old']:
                plate('grille_old', -w * 0.52, w * 0.52, z_top - 0.22, z_top - 0.02)
                for k in (-0.86, -0.66, 0.66, 0.86):
                    plate('round', k * w - 0.085, k * w + 0.085, z_top - 0.2, z_top - 0.03, o=0.01)
            else:
                plate('grille', -w * 0.55, w * 0.55, z_top - tall - 0.02, z_top - 0.03)
                plate('lamp', w * 0.56, w * 0.98, z_top - tall, z_top - 0.01, 1.0)
                plate('lamp', -w * 0.56, -w * 0.98, z_top - tall, z_top - 0.01, 1.0)
        else:
            if q['side'] in ('side_box', 'side_2') and belt > 0.94:
                for k in (-1, 1):                   # upright lamps
                    plate('lamp_red', k * w * 0.78, k * w * 0.97, z_top - 0.34, z_top - 0.02)
            else:
                for k in (-1, 1):
                    plate('lamp_red', k * w * 0.42, k * w * 0.98, z_top - 0.17, z_top - 0.02)
        plate('plate', -0.17, 0.17, low + 0.22, low + 0.33, o=0.075)
        # the bumper
        z = low + 0.10
        block(m, CARS, chrome, (0, y + way * 0.01, z), (2 * w * 0.98, 0.12, 0.17), faces='nsewtb', tone=(0.8, 1.15))
    if not fine:
        return
    for s in (-1, 1):                               # mirrors
        block(m, CARS, 'paint', (s * (half * 0.90 + 0.13), q['glass'][0] - 0.30, belt + 0.03), (0.20, 0.10, 0.14), tint=tint, faces='nsewtb')
    if q['glass'][0] < 1.5:                         # wipers and the shut line of the bonnet
        y = q['glass'][0]
        card(m, CARS, 'dark', [(-half * 0.8, y + 0.10, belt + 0.052), (half * 0.8, y + 0.10, belt + 0.052),
                               (half * 0.8, y + 0.02, belt + 0.055), (-half * 0.8, y + 0.02, belt + 0.055)][::-1])


def car(shape_name, tint, level):
    q = SHAPES[shape_name]
    m = Mesh()
    L, half = q['L'] / 2, q['W'] / 2
    if level == 2:
        # a box with a painted flank and four dark wheels
        z0, z1 = q['r'] * 0.8, q['belt']
        block(m, CARS, 'paint', (0, 0, z0), (q['W'] * 0.97, q['L'], z1 - z0), tint=tint, faces='nst', tone=(0.7, 1.0))
        block(m, CARS, q['side'], (0, 0, z0), (q['W'] * 0.97, q['L'], z1 - z0), tint=tint, faces='ew', tone=(0.8, 1.0))
        wind, front, back, rear = q['glass']
        top, foot, h = half * q['inset'], half * 0.9, q['H']
        base = [(foot, wind, z1), (-foot, wind, z1), (-foot, rear, z1), (foot, rear, z1)]
        roof = [(top, front, h), (-top, front, h), (-top, back, h), (top, back, h)]
        for k in range(4):
            j = (k + 1) % 4
            blind = q['panel'] and k > 0
            card(m, CARS, 'paint' if blind else 'glass', [base[k], base[j], roof[j], roof[k]], 0.9, tint if blind else '#ffffff')
        card(m, CARS, 'paint', roof, 1.0, tint)
        for y in q['axles']:
            r = q['r']
            for s in (-1, 1):
                x = s * (half + 0.01)
                e = [(x, y - r, 0), (x, y + r, 0), (x, y + r, 2 * r), (x, y - r, 2 * r)]
                card(m, CARS, q['rim'], e if s > 0 else [e[1], e[0], e[3], e[2]])
        return m
    fine = level == 0
    rows = car_body(m, q, tint, 8 if fine else 4)
    car_cabin(m, q, tint, fine)
    car_wheels(m, q, 14 if fine else 9)
    car_details(m, q, tint, rows, fine)
    # the dark underside and wheel wells
    block(m, CARS, 'dark', (0, 0, q['r'] * 0.72), (q['W'] - 0.44, q['L'] - 0.3, q['belt'] - q['r'] * 0.72 - 0.12), faces='ewb', tone=(0.3, 0.3))
    if q['open']:
        y0, y1 = q['open']
        w, z = half - 0.14, 0.66
        card(m, CARS, 'bed', [(-w, y1, z), (w, y1, z), (w, y0, z), (-w, y0, z)], 0.9)
        for a, b in (((-w, y1), (-w, y0)), ((w, y0), (w, y1)), ((-w, y0), (w, y0)), ((w, y1), (-w, y1))):
            card(m, CARS, 'paint', [(*a, z), (*b, z), (*b, q['belt'] - 0.01), (*a, q['belt'] - 0.01)], (0.45, 0.45, 0.8, 0.8), tint)
            # and the rim on top of the walls
        for s in (-1, 1):
            e = [(s * w, y1, q['belt']), (s * half * 0.90, y1, q['belt']), (s * half * 0.90, y0, q['belt']), (s * w, y0, q['belt'])]
            card(m, CARS, 'dark', e if s > 0 else [e[1], e[0], e[3], e[2]])
    contact(m, q['W'], q['L'], 0.78)
    if fine:
        m.box('plain', (0, 0, 0.1), (q['W'], q['L'], q['belt'] - 0.1), role=COL, faces='nsewt')
        wind, front, back, rear = q['glass']
        m.box('plain', (0, (front + back) / 2, q['belt'] - 0.1), (q['W'] * 0.8, front - back + 0.4, q['H'] - q['belt'] + 0.1), role=COL, faces='nsewt')
    return m


# How common each is: mostly white, grey and black, now and then a bright one.
PAINTS = {
    'white': '#f1f0ea', 'silver': '#b9bdc0', 'grey': '#7f8488', 'black': '#3d4044', 'navy': '#3a5078', 'red': '#ad4a40',
    'sand': '#c8b592', 'green': '#4f6b58', 'yellow': '#d9b45c', 'teal': '#5f9a97', 'wine': '#7d3040', 'cab': '#e6bb55',
}
FLEET = [  # shape, paint, weight
    ('sedan', 'white', 10), ('sedan', 'silver', 9), ('sedan', 'black', 8), ('sedan', 'navy', 4),
    ('hatchback', 'white', 7), ('hatchback', 'grey', 7), ('hatchback', 'red', 4),
    ('suv', 'black', 8), ('suv', 'white', 7), ('suv', 'sand', 3),
    ('pickup', 'white', 5), ('pickup', 'red', 3), ('pickup', 'grey', 3), ('van', 'white', 6), ('van', 'silver', 2),
    ('coupe', 'red', 2), ('coupe', 'yellow', 2), ('coupe', 'grey', 4), ('lowrider', 'teal', 2), ('lowrider', 'wine', 2),
    ('taxi', 'cab', 4),
]


def car_props(world):
    for shape_name, paint, _ in FLEET:
        world.prop_model(f'{shape_name}_{paint}', *(car(shape_name, PAINTS[paint], level) for level in range(3)))



# --- 5. Signs and wires: one-off models ---------------------------------------------

STREETS = [q['name'] for q in plan.ROADS]
ADVERTS = 6
SIGNS = atlas('st_signs', 1024, 1024, {
    **{name: (256 * (k % 4), 32 * (k // 4), 256, 32) for k, name in enumerate(STREETS)},
    **{f'advert_{k}': (512 * (k % 2), 352 + 224 * (k // 2), 512, 224) for k in range(ADVERTS)},
    'back': (0, 336, 1024, 16),
})


def advert(k):
    """Six invented adverts, 1024 x 448."""
    w, h = 1024, 448
    y, x = np.mgrid[1:0:h * 1j, 0:1:w * 1j]

    def fade(low, high):
        return Image.fromarray((mix(srgb(low), srgb(high), y[..., None]) * 255).astype('u1'))
    serif = 'DejaVuSerif'
    if k == 0:                                      # orange soda
        img = fade('#f7c65b', '#f08a3c')
        d = ImageDraw.Draw(img)
        d.ellipse((690, 40, 1060, 410), fill='#f6a23f')
        d.ellipse((720, 70, 1030, 380), fill='#ffd07a')
        for q in range(8):
            a = q * math.tau / 8
            d.polygon([(875, 225), (875 + 140 * math.cos(a), 225 + 140 * math.sin(a)), (875 + 140 * math.cos(a + 0.62), 225 + 140 * math.sin(a + 0.62))], fill='#f08a3c')
        write(img, 'SOLERO', (350, 180), 150, '#ffffff', 600)
        write(img, 'the orange that bites back', (350, 310), 46, '#7a2a14', 600)
    elif k == 1:                                    # an airline
        img = fade('#f2b27c', '#3f6f9c')
        d = ImageDraw.Draw(img)
        d.ellipse((760, 250, 900, 390), fill='#ffe2a8')
        d.polygon([(560, 210), (900, 120), (960, 80), (975, 86), (930, 140), (600, 236)], fill='#ffffff')
        d.polygon([(720, 172), (640, 60), (670, 60), (800, 150)], fill='#dfe8ee')
        write(img, 'Halcyon Air', (330, 170), 96, '#ffffff', 560, serif)
        write(img, 'Four islands. One hour.', (330, 290), 44, '#ffffff', 560)
    elif k == 2:                                    # a lawyer
        img = fade('#1f2f4a', '#30486e')
        d = ImageDraw.Draw(img)
        d.ellipse((90, 70, 270, 270), fill='#c99a78')
        d.pieslice((70, 40, 290, 230), 180, 360, fill='#3a2a20')
        d.polygon([(20, 448), (60, 300), (180, 262), (300, 300), (340, 448)], fill='#15181f')
        d.polygon([(150, 280), (210, 280), (180, 400)], fill='#ffffff')
        d.polygon([(170, 290), (190, 290), (198, 400), (180, 420), (162, 400)], fill='#b3231d')
        write(img, 'IN TROUBLE?', (670, 120), 92, '#ffd24a', 620)
        write(img, 'CALL MARLOWE PIKE', (670, 230), 60, '#ffffff', 620)
        write(img, '555-0177', (670, 345), 100, '#ffffff', 620)
    elif k == 3:                                    # radio
        img = fade('#3a1d4f', '#b13f73')
        d = ImageDraw.Draw(img)
        for q in range(26):
            t = 40 + 150 * abs(math.sin(q * 0.9) * math.cos(q * 0.37))
            d.rounded_rectangle((30 + q * 38, 430 - t, 54 + q * 38, 430), 8, fill='#f7a35c')
        write(img, '98.6 FEVER FM', (512, 130), 120, '#ffffff', 960)
        write(img, 'the coast runs hot', (512, 238), 52, '#ffd9b0')
    elif k == 4:                                    # burgers
        img = fade('#f3e6c4', '#fbf4dd')
        d = ImageDraw.Draw(img)
        d.pieslice((70, 60, 430, 360), 180, 360, fill='#c9803a')
        d.rounded_rectangle((60, 212, 440, 244), 14, fill='#6f9a3c')
        d.rounded_rectangle((70, 244, 430, 300), 20, fill='#5a3220')
        d.polygon([(80, 240), (420, 240), (330, 290), (250, 250), (170, 286)], fill='#f2b632')
        d.rounded_rectangle((76, 300, 424, 372), 26, fill='#c9803a')
        write(img, 'BIG GULLY', (735, 160), 110, '#b3231d', 540)
        write(img, 'open till the tide turns', (735, 280), 42, '#4a2a1a', 540)
    else:                                           # the car dealer
        img = fade('#d9dee0', '#8fb7c9')
        d = ImageDraw.Draw(img)
        d.rectangle((0, 350, 1024, 448), fill='#4a4f54')
        d.polygon([(560, 330), (580, 260), (690, 245), (760, 180), (900, 180), (960, 250), (1000, 270), (1000, 330)], fill='#a83a2c')
        d.polygon([(710, 244), (770, 194), (825, 194), (825, 246)], fill='#24343c')
        d.polygon([(838, 194), (894, 194), (936, 246), (838, 246)], fill='#24343c')
        for q in (650, 920):
            d.ellipse((q - 44, 288, q + 44, 376), fill='#1b1c1e')
            d.ellipse((q - 22, 310, q + 22, 354), fill='#c9ced1')
        write(img, 'BOULEVARD', (290, 110), 84, '#1d3f5c', 520)
        write(img, 'MOTORS', (290, 200), 84, '#1d3f5c', 520)
        write(img, 'no credit? no worries', (290, 290), 40, '#1d3f5c', 520)
    return np.asarray(img.convert('RGB')) / 255.0


@SIGNS.painter
def paint_signs(a, canvas):
    for name in STREETS:
        img = Image.new('RGB', (512, 64), '#1f6b52')
        ImageDraw.Draw(img).rectangle((4, 4, 507, 59), outline='#ffffff', width=3)
        write(img, name, (256, 32), 40, '#ffffff', 480)
        a.put(canvas, name, np.asarray(img) / 255.0)
    for k in range(ADVERTS):
        a.put(canvas, f'advert_{k}', advert(k))
    a.put(canvas, 'back', image3(0.78 + 0.22 * cloud(1024, 16, 4, 91)[:16]))


def name_sign(first, angle_a, second, angle_b):
    """Two name blades on a post, each lying along its street (degrees)."""
    m = Mesh()
    limb(m, SIGNS, 'back', [(0, 0, 0), (0, 0, 3.35)], 0.035, 5, 8, (0.45, 0.6))
    for name, angle, z in ((first, angle_a, 2.72), (second, angle_b, 3.02)):
        u = np.array([math.cos(math.radians(angle)), math.sin(math.radians(angle)), 0]) * 0.78
        n = np.array([u[1], -u[0], 0]) / 0.78 * 0.012
        for side in (1, -1):
            a, b = n * side - u * side + UP * z, n * side + u * side + UP * z
            card(m, SIGNS, name, [a, b, b + UP * 0.24, a + UP * 0.24])
    return m


def billboard(front, back, z=6.0):
    """Two adverts back to back on steel legs, with a gangway and lamps; z:
    where the picture starts. High ones stand on one stout column."""
    m = Mesh()
    w, h = 10.6, 4.65
    if z > 10:
        limb(m, SIGNS, 'back', [(0, 0, -0.6), (0, 0, z)], 0.55, 10, 8, (0.4, 0.6))
        m.box('plain', (0, 0, 0), (0.9, 0.9, 5), role=COL, faces='nsew')
    for x in (-3.4, 3.4) if z <= 10 else ():
        limb(m, SIGNS, 'back', [(x, 0, -0.6), (x, 0, z + 0.4)], 0.22, 8, 8, (0.35, 0.55))
        m.box('plain', (x, 0, 0), (0.4, 0.4, 5), role=COL, faces='nsew')
        limb(m, SIGNS, 'back', [(x, 0, 2.0), (-x, 0, 5.6)], 0.05, 4, 8, (0.4, 0.4))     # cross-bracing
    block(m, SIGNS, 'back', (0, 0, z - 0.15), (w + 0.3, 0.55, h + 0.3), faces='nsewtb', tone=(0.42, 0.55))
    for k, y, s in ((front, -0.30, 1), (back, 0.30, -1)):
        e = [(-w / 2 * s, y, z), (w / 2 * s, y, z), (w / 2 * s, y, z + h), (-w / 2 * s, y, z + h)]
        card(m, SIGNS, f'advert_{k}', e)
        block(m, SIGNS, 'back', (0, y * 2.6, z - 0.35), (w, 0.8, 0.06), faces='nsewtb', tone=(0.35, 0.4))
        for x in (-3.5, 0, 3.5):
            limb(m, SIGNS, 'back', [(x, y * 2.6, z - 0.3), (x, y * 4.6, z - 0.1)], 0.03, 4, 8, (0.4, 0.4))
            block(m, SIGNS, 'back', (x, y * 4.8, z - 0.14), (0.5, 0.2, 0.16), tone=(0.6, 0.6))
    return m


def wires(points, turns):
    """Sagging cables between the tops of utility poles, as thin upright strips."""
    m = Mesh()
    for p, q, tp, tq in zip(points, points[1:], turns, turns[1:]):
        for w in WIRES:
            a = p + np.array([math.cos(tp), math.sin(tp), 0]) * w + UP * 9.62
            b = q + np.array([math.cos(tq), math.sin(tq), 0]) * w + UP * 9.62
            t = np.linspace(0, 1, 6)[:, None]
            along = (b - a) / np.linalg.norm(b - a)
            flat = (UP + np.array([-along[1], along[0], 0])) * 0.022       # tilted: seen from the side and from below
            line = a * (1 - t) + b * t - UP * (4 * t * (1 - t)) * 0.022 * np.linalg.norm(b - a)
            for c, d in zip(line, line[1:]):
                card(m, SIGNS, 'back', [c - flat, d - flat, d + flat, c + flat], 0.16)
    return m


# --- 6. Where it all goes ------------------------------------------------------------

class Town:
    """Knows the roads and what is taken, and remembers what has been placed."""
    CELL = 6.0

    def __init__(self, world):
        self.world = world
        self.r = np.random.default_rng(2026)
        self.grid = {}
        self.waiting = []
        self.roads = []
        for q in plan.ROADS:
            c = plan.curve(q['points'], 2.0)[:, :2]
            run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
            width, pavement, _ = plan.CLASSES[q['kind']]
            self.roads.append({**q, 'line': LineString(c), 'c': c, 'run': run, 'half': width / 2, 'pavement': pavement})
        self.net = ground.Net()                     # where the street part painted its lines
        self.lines = np.array([q['line'] for q in self.roads])
        self.halves = np.array([q['half'] for q in self.roads])
        self.roadway = plan.carriageways()
        self.pavement = plan.pavements()
        self.paths = shapely.union_all([self.roadway, self.pavement])
        self.houses = [shape for shape, _ in world.footprints]
        self.house_tree = shapely.STRtree(self.houses) if self.houses else None
        self.overhead = shapely.union_all([plan.freeway().buffer(3), plan.ramps().buffer(2.5)])
        # Yards with vehicles need their whole front free, except at the corners.
        yards = ('police', 'hospital', 'garage', 'dealer', 'mechanic', 'courier', 'taxi', 'fuel_south', 'fuel_east', 'fire')
        self.gates = shapely.union_all([self.front(k) for k in yards])
        self.lots = shapely.union_all([plan.lot_polygon(k, 0.5) for k in plan.LOTS if k != 'park'] + [ground.sites_area()])
        for shape in (self.roadway, self.pavement, self.paths, self.overhead, self.gates, self.lots):
            shapely.prepare(shape)
        for name, x, y, *_ in world.instances:      # what the other parts have planted
            self.mark(x, y, 1.0)

    @staticmethod
    def bus_stop(run, side):
        """The bus box ground.bus_stop marks in a stretch of road, or None."""
        a, b = run['mark']
        start = a + 12 if side < 0 else b - 29
        return (start, start + 17) if b - a > 80 else None

    @staticmethod
    def front(key):
        x, y, w, d, turn = plan.LOTS[key]
        cross = box(-w / 2 + 7, -d / 2 - 16, w / 2 - 7, d / 2 + 16).union(box(-w / 2 - 16, -d / 2 + 7, w / 2 + 16, d / 2 - 7))
        return shapely.affinity.translate(shapely.affinity.rotate(cross, turn, origin=(0, 0)), x, y)

    def mark(self, x, y, r):
        self.grid.setdefault((int(x // self.CELL), int(y // self.CELL)), []).append((x, y, r))

    def free(self, x, y, r, room=None, gates=True, overhead=True):
        """Room for a thing of radius r here? room: how far from buildings."""
        i, j = int(x // self.CELL), int(y // self.CELL)
        for a in range(i - 1, i + 2):
            for b in range(j - 1, j + 2):
                for px, py, pr in self.grid.get((a, b), ()):
                    if (px - x) ** 2 + (py - y) ** 2 < (pr + r) ** 2:
                        return False
        p = Point(x, y)
        if (gates and self.gates.contains(p)) or (overhead and self.overhead.contains(p)):
            return False
        room = r if room is None else room
        return self.house_tree is None or not len(self.house_tree.query(p, 'dwithin', room))

    def put(self, name, x, y, turn=0.0, scale=1.0, r=0.5, sink=0.0):
        self.mark(x, y, r)
        self.waiting.append((name, x, y, turn, scale, sink))

    def ground(self, x, y):
        """Standing height: pavements and yards lie a kerb above the road."""
        x, y = np.asarray(x, float), np.asarray(y, float)
        return plan.height(x, y) + np.where(shapely.contains_xy(self.roadway, x, y), 0.0, 0.15)

    def flush(self):
        x, y = np.array([(q[1], q[2]) for q in self.waiting]).T
        for (name, px, py, turn, scale, sink), z in zip(self.waiting, self.ground(x, y)):
            self.world.prop(name, px, py, z - sink, turn, scale)
        self.waiting = []

    def road(self, name):
        return next(k for k, q in enumerate(self.roads) if q['name'] == name)

    def along(self, k, offset, start, step, clear=6.0, wobble=0.0):
        """Spots along road k, `offset` to the left of its centre (minus: right):
        (x, y, direction in degrees). clear: metres kept from other roads' kerbs."""
        q = self.roads[k]
        s = np.arange(start, q['run'][-1] - 1, step)
        if wobble:
            s = np.clip(s + self.r.uniform(-wobble, wobble, len(s)), 1.5, q['run'][-1] - 1.5)
        if not len(s):
            return
        x, y = (np.interp(s, q['run'], q['c'][:, i]) for i in (0, 1))
        ax, ay = (np.interp(s + 1, q['run'], q['c'][:, i]) - np.interp(s - 1, q['run'], q['c'][:, i]) for i in (0, 1))
        n = np.hypot(ax, ay)
        x, y = x - ay / n * offset, y + ax / n * offset
        gap = shapely.distance(self.lines[:, None], shapely.points(x, y)[None]) - self.halves[:, None]
        gap[k] = 1e9
        for i in np.flatnonzero(gap.min(0) > clear):
            yield float(x[i]), float(y[i]), math.degrees(math.atan2(ay[i], ax[i]))

    def junctions(self):
        """Where two roads meet: (x, y, road a, road b)."""
        out = []
        for a in range(len(self.roads)):
            for b in range(a + 1, len(self.roads)):
                hit = self.lines[a].intersection(self.lines[b])
                for p in shapely.get_parts(hit):
                    if p.geom_type == 'Point' and not any(math.dist((p.x, p.y), o[:2]) < 12 for o in out):
                        out.append((p.x, p.y, a, b))
        return out

    def heading(self, k, x, y):
        """Direction of road k near a point, as a unit vector."""
        q = self.roads[k]
        s = q['line'].project(Point(x, y))
        a = np.array([np.interp(s - 6, q['run'], q['c'][:, i]) for i in (0, 1)])
        b = np.array([np.interp(s + 6, q['run'], q['c'][:, i]) for i in (0, 1)])
        return (b - a) / np.linalg.norm(b - a)


# Street trees: one kind to a street, so every street has its own face.
# road -> (kind(s), metres between them, size)
AVENUES = {
    'Union Street': (('plane_tree',), 15, 0.85), 'Kestrel Street': (('fig_tree',), 17, 0.75),
    'Foundry Street': (('jacaranda_tree',), 15, 0.80), 'Third Street': (('fan_palm',), 16, 1.0),
    'Plaza Street': (('plane_tree',), 15, 0.80), 'Fifth Street': (('jacaranda_tree',), 14, 0.80),
    'Northgate Avenue': (('fan_palm_tall', 'fan_palm'), 15, 1.0), 'Commerce Avenue': (('fan_palm_tall',), 19, 0.95),
    'Harbor Avenue': (('fig_tree',), 22, 0.80), 'Willow Street': (('olive_tree',), 21, 1.1),
    'Cypress Street': (('fan_palm',), 24, 0.95), 'Dockside Street': (('fan_palm_tall',), 26, 0.85),
    'Linden Street': (('plane_tree',), 13, 0.95), 'Arcade Street': (('jacaranda_tree',), 12, 0.90),
    'Market Street': (('jacaranda_tree',), 15, 0.90), 'Second Avenue': (('fan_palm_tall', 'fan_palm'), 16, 0.95),
    'Pelican Street': (('coco_palm',), 15, 0.95), 'Coral Street': (('fan_palm',), 15, 1.0),
    'Lagoon Street': (('jacaranda_tree',), 14, 0.90), 'Sunset Street': (('fig_tree',), 14, 0.80),
    'Heron Street': (('date_palm',), 14, 0.85), 'Pier Street': (('date_palm',), 12, 0.90),
    'Dune Street': (('fig_tree',), 16, 0.85), 'Forge Street': (('gum_tree',), 34, 0.85),
    'Kiln Street': (('olive_tree',), 34, 1.1), 'Eastline Road': (('fan_palm_tall',), 38, 0.85),
    'Anvil Street': (('gum_tree',), 40, 0.8), 'Vista Lane': (('jacaranda_tree',), 14, 0.95),
    'Orchard Lane': (('olive_tree', 'plane_tree'), 17, 0.95), 'Juniper Lane': (('cypress_tree',), 9, 0.80),
}
CROWN = {'fig_tree': 3.4, 'plane_tree': 2.7, 'jacaranda_tree': 3.6, 'olive_tree': 2.3, 'gum_tree': 3.0, 'pine_tree': 3.6,
         'cypress_tree': 0.9, 'fan_palm': 1.6, 'fan_palm_tall': 1.6, 'date_palm': 2.8, 'coco_palm': 3.2, 'fan_palm_young': 1.7}
BUILT_UP = ('Downtown', 'Midtown', 'Palm Shore')


def plant(t, kind, x, y, low=0.9, high=1.1, room=None, **more):
    """One tree, if there is room for its crown beside the houses."""
    scale = t.r.uniform(low, high)
    if not t.free(x, y, 1.0, CROWN[kind] * scale * 0.72 if room is None else room, **more):
        return False
    t.put(kind, x, y, t.r.uniform(0, 360), scale, 1.0)
    return True


def corners(t):
    """Traffic lights, stop signs and street names, before anything else
    takes the corners."""
    major = ('boulevard', 'avenue')
    group = 0
    for x, y, a, b in t.junctions():
        qa, qb = t.roads[a], t.roads[b]
        kinds = {qa['kind'], qb['kind']}
        if kinds & {'dirt', 'hill'} and not kinds & {'avenue'}:
            continue
        lights = qa['kind'] in major and qb['kind'] in major + ('street',) or qb['kind'] in major and qa['kind'] == 'street'
        lights = lights and plan.district_at(x, y) != 'Dry Flats'
        da, db = t.heading(a, x, y), t.heading(b, x, y)
        for d, q, cross, go in ((da, qa, qb, True), (-da, qa, qb, True), (db, qb, qa, False), (-db, qb, qa, False)):
            right = np.array([d[1], -d[0]])
            here = np.array([x, y])
            before = here - d * (cross['half'] + 12)
            if not t.roadway.contains(Point(before)):
                continue                            # nobody comes from there
            turn = math.degrees(math.atan2(d[1], d[0])) + 90
            if lights:
                p = here + d * (cross['half'] + 1.9) + right * (q['half'] + 1.9)
                if not t.roadway.contains(Point(p)) and t.free(*p, 0.4, gates=False):
                    t.put('signal_go' if go else 'signal_stop', *p, turn, 1.0, 0.7)
            elif cross['kind'] in ('coast', 'street') and not go and q['kind'] in ('street', 'lane'):
                p = here - d * (cross['half'] + 3.6) + right * (q['half'] + 0.7)
                if not t.roadway.contains(Point(p)) and t.free(*p, 0.3, gates=False):
                    t.put('stop_sign', *p, turn - 180, 1.0, 0.4)
        # the names, on the first corner with pavement
        for sa, sb in ((1, 1), (-1, -1), (1, -1), (-1, 1)):
            p = np.array([x, y]) + da * sa * (qb['half'] + 3.4) + db * sb * (qa['half'] + 1.6)
            if t.pavement.contains(Point(p)) and t.free(*p, 0.3, gates=False):
                group += 1
                name = f'st_sign_{group:02}'
                t.world.model(name, name_sign(qa['name'], math.degrees(math.atan2(da[1], da[0])), qb['name'], math.degrees(math.atan2(db[1], db[0]))))
                t.world.place(name, (*p, float(t.ground(*p))), group='Street/Name signs', name=f"{qa['name']} / {qb['name']}")
                t.mark(*p, 0.5)
                break


def shelters(t):
    """Bus shelters beside the bus boxes painted on the road."""
    for name, step in (('Meridian Boulevard', 2), ('Harbor Avenue', 2), ('Commerce Avenue', 2), ('Northgate Avenue', 1)):
        road, runs = next((q, u) for q, u in zip(t.net.roads, t.net.free) if q.name == name)
        for n, run in enumerate(runs[::step]):
            side = 1 if n % 2 else -1
            stop = t.bus_stop(run, side)
            if stop and run['mark'][1] - run['mark'][0] > 90:
                s = stop[0] + 8.5
                (x, y), h = road.at([s], side * (road.half + 2.2))[0], road.heading(s)
                if t.free(x, y, 2.2, 1.2):
                    t.put('bus_shelter', x, y, math.degrees(math.atan2(h[1], h[0])) + (0 if side > 0 else 180), 1.0, 2.6)


def big_palms(t):
    """The two great palm rows: Ocean Drive and the boulevard, and the square."""
    k = t.road('Ocean Drive')
    half = t.roads[k]['half']
    for side, start in ((1, 4.0), (-1, 11.0)):
        for n, (x, y, _) in enumerate(t.along(k, side * (half + 1.1), start, 13.5, 4.0)):
            plant(t, 'fan_palm_tall' if n % 5 else 'fan_palm', x, y, 0.86, 1.12)
    k = t.road('Meridian Boulevard')
    half = t.roads[k]['half']
    for n, (x, y, a) in enumerate(t.along(k, 0.0, 6.0, 6.5, 5.0)):
        if n % 2 == 0:
            plant(t, 'date_palm', x, y, 0.92, 1.05, overhead=True)
        elif t.free(x, y, 0.8):
            t.put(('flowers_red', 'flowers_pink')[n // 2 % 2], x, y, a, 1.25, 0.8)
            for s in (-2.6, 2.6):
                c = math.radians(a)
                t.put('agave', x + s * math.cos(c), y + s * math.sin(c), n * 40, 0.9, 0.4)
    for side, start in ((1, 7.0), (-1, 15.0)):
        for x, y, _ in t.along(k, side * (half + 1.3), start, 16.5, 5.0):
            plant(t, 'fan_palm_tall', x, y, 0.92, 1.12)
    square = plan.lot_polygon('square', 1.6).exterior
    for s in np.arange(4, square.length, 11.8):
        p = square.interpolate(s)
        if t.roadway.distance(p) > 0.8:
            plant(t, 'fan_palm_tall', p.x, p.y, 0.80, 0.95)


def street_trees(t):
    for name, (kinds, step, size) in AVENUES.items():
        k = t.road(name)
        q = t.roads[k]
        for side, start in ((1, 5.0), (-1, 5.0 + step / 2)):
            for n, (x, y, _) in enumerate(t.along(k, side * (q['half'] + 1.0), start, step, 7.0, 0.6)):
                if t.r.random() < 0.06:
                    continue                        # one has died and was never replaced
                plant(t, kinds[n % len(kinds)], x, y, size * 0.9, size * 1.08)


# Lamps that are objects of their own, to move or switch in Studio: (road,
# metres along it), where people meet at night. The others are props.
LIT = {'Meridian Boulevard': 78, 'Third Street': 90, 'Plaza Street': 90, 'Ocean Drive': 105, 'Commerce Avenue': 130,
       'Arcade Street': 80, 'Kestrel Street': 110, 'Willow Street': 120, 'Quay Road': 120, 'Vista Lane': 120}


def lamps(t):
    world = t.world
    lit = {'street_lamp': street_lamp(True), 'globe_lamp': globe_lamp(True)}
    for name, mesh in lit.items():
        world.model('st_' + name, mesh)
    old = ('Ocean Drive', 'Pier Street', 'Arcade Street', 'Plaza Street', 'Third Street', 'Heron Street')
    for k, q in enumerate(t.roads):
        if q['kind'] in ('dirt', 'hill'):
            continue
        seaside = q['name'] in old
        step = 27.0 if seaside else 40.0
        every = LIT.get(q['name'])
        since = 1e9
        for side in (1, -1):
            for x, y, a in t.along(k, side * (q['half'] + 0.55), 8.0 if side > 0 else 8.0 + step, step * 2, 3.0):
                model = 'globe_lamp' if seaside and plan.district_at(x, y) in BUILT_UP else 'street_lamp'
                if not t.free(x, y, 0.35, gates=False, overhead=model == 'street_lamp'):
                    continue
                turn = a - 90 * side                # the arm points at the road
                since += step * 2
                if every and since >= every * 2:
                    since = 0.0
                    up = (0, 0, 3.6) if model == 'globe_lamp' else (2.2, 0, 8.5)
                    light = world.light('#ffe0b8', 1.0, 12.0, up)          # 12 m is the engine's limit
                    world.place('st_' + model, (x, y, float(t.ground(x, y))), turn, 'Street/Lamps with light', light=light)
                    t.mark(x, y, 0.6)
                else:
                    t.put(model, x, y, turn, 1.0, 0.6)


def furniture(t):
    """Benches, bins and boxes in the busy districts, back to the shops or to
    the road, in a rhythm that never quite repeats."""
    r = t.r
    busy = ['bin', 'bench', 'news_box_blue', 'bench', 'hydrant', 'planter', 'bin', 'post_box', 'bench', 'news_box_red', 'planter', 'hydrant']
    quiet = ['hydrant', None, None, 'bin', None, None, 'post_box', None]
    count = 0
    for k, q in enumerate(t.roads):
        if q['pavement'] < 3:
            continue
        for side in (1, -1):
            for x, y, a in t.along(k, side * (q['half'] + 0.75), 16.0, 25.0, 4.0, 4.0):
                district = plan.district_at(x, y)
                things = busy if district in BUILT_UP else quiet
                if district in ('Port', 'Eastworks') and r.random() < 0.6:
                    continue
                count += 1
                name = things[count % len(things)]
                if name and t.free(x, y, 0.75):
                    # +y is the back: turn it to the road, so people face the shops
                    turn = a if side < 0 else a + 180
                    if q['name'] == 'Ocean Drive' and name == 'bench':
                        turn += 180 if side < 0 else 0          # look at the sea
                    t.put(name, x, y, turn, 1.0, 0.9)
                    if name == 'planter':
                        t.waiting.append(('bush' if count % 2 else 'agave', x, y, count * 50, 0.72, -0.46))
    # bollards at the corners of the square and the head of the pier
    square = plan.lot_polygon('square', 1.2).exterior
    for corner in list(square.coords)[:4]:
        for s in np.arange(-6, 6.1, 1.5):
            p = square.interpolate((square.project(Point(corner)) + s) % square.length)
            if not t.roadway.contains(p) and t.free(p.x, p.y, 0.25):
                t.put('bollard', p.x, p.y, 0, 1.0, 0.3)


BAY = 5.8                                           # length of a painted bay


def parked_cars(t):
    """Cars in the kerbside bays, nose the way their lane drives."""
    r = t.r
    weight = np.array([w for *_, w in FLEET], float)
    share = {'Downtown': 0.12, 'Midtown': 0.11, 'Palm Shore': 0.09, 'Southside': 0.10, 'Eastworks': 0.05, 'Port': 0.02, None: 0.03}
    spots = []
    for road, runs in zip(t.net.roads, t.net.free):
        line = {'street': 3.5, 'coast': 3.75, 'boulevard': 9.4}.get(road.kind)     # as ground.markings paints them
        if line is None:
            continue
        for run in runs:
            a, b = run['mark'][0] + 5, run['mark'][1] - 5
            count = int((b - a) // BAY)
            for side in (-1,) if road.kind == 'coast' else (-1, 1):
                stop = t.bus_stop(run, side) if road.kind == 'boulevard' else None
                full = 0.5
                for k in range(count if count > 1 else 0):
                    s = (a + b - count * BAY) / 2 + (k + 0.5) * BAY
                    # full and empty stretches rather than an even sprinkle
                    full = 0.6 * full + 0.4 * r.random()
                    x, y = road.at([s], side * (line + road.half - 0.35) / 2)[0]
                    chance = share.get(plan.district_at(x, y), 0.1) * np.clip(full * 2.4 - 0.2, 0.15, 1.9)
                    if road.kind == 'street' and k % 3 == 1 and plan.district_at(x, y) == 'Downtown':
                        px, py = road.at([s - BAY / 2], side * (road.half + 0.45))[0]
                        if t.free(px, py, 0.2):     # a meter for every third bay, its face to the pavement
                            h = road.heading(s)
                            t.put('parking_meter', px, py, math.degrees(math.atan2(h[1], h[0])) + (180 if side > 0 else 0), 1.0, 0.25)
                    if r.random() < chance and not t.gates.contains(Point(x, y)) and not (stop and stop[0] - 4 < s < stop[1] + 4):
                        h = road.heading(s)
                        spots.append((x, y, math.degrees(math.atan2(h[1], h[0])), side))
    for x, y, a, side in spots:
        poor = plan.district_at(x, y) == 'Southside'
        w = np.array([v * (3.5 if poor and s in ('lowrider', 'pickup') else 1) for (s, _, _), v in zip(FLEET, weight)])
        shape_name, paint, _ = FLEET[r.choice(len(FLEET), p=w / w.sum())]
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        slip, off = r.uniform(-0.15, 0.15), r.uniform(-0.08, 0.08)
        turn = a - 90 if side < 0 else a + 90
        if t.free(x, y, 1.5, 1.4, overhead=False):
            t.put(f'{shape_name}_{paint}', x + slip * c - off * s, y + slip * s + off * c, turn + r.uniform(-1.5, 1.5), 1.0, 2.0)
    # some more stand where people really leave them
    for name, x, y, turn in (('pickup_red', 662, 318, 70), ('lowrider_wine', 803, 372, 160), ('pickup_grey', 838, 330, 20),
                             ('van_silver', 640, 612, 98), ('pickup_white', 866, 640, 10), ('suv_sand', 176, 742, 5)):
        if t.free(x, y, 2.2) and not t.roadway.contains(Point(x, y)):
            t.put(name, x, y, turn, 1.0, 2.6)


def power_lines(t):
    """Timber poles with sagging wires along the poorer streets and the dry road."""
    for n, (name, side, step) in enumerate((('Willow Street', 1, 34), ('Cypress Street', -1, 34), ('Dockside Street', 1, 36),
                                            ('Dust Road', -1, 38), ('Trailer Track', -1, 30), ('Kiln Street', 1, 36), ('Airfield Track', 1, 34))):
        k = t.road(name)
        q = t.roads[k]
        offset = side * (q['half'] + max(q['pavement'] - 0.45, 1.6))
        line = []
        for x, y, a in t.along(k, offset, 10.0, step, 1.5):
            if t.free(x, y, 0.4, gates=False):
                t.put('utility_pole', x, y, a - 90, 1.0, 0.7)
                line.append((x, y, a))
        # wires only where the next pole is really the next one
        runs, current = [], line[:1]
        for p, w in zip(line, line[1:]):
            if math.dist(p[:2], w[:2]) > step * 1.8:
                runs.append(current)
                current = []
            current.append(w)
        for i, part in enumerate(runs + [current]):
            if len(part) > 1:
                xy = np.array(part)
                z = t.ground(xy[:, 0], xy[:, 1])
                start = np.array([xy[0, 0], xy[0, 1], z[0]])
                m = wires(list(np.column_stack([xy[:, :2], z]) - start), [math.radians(a - 90) for a in xy[:, 2]])
                model = t.world.model(f'st_wires_{n}_{i}', m)
                t.world.place(model, start, group='Street/Power lines', name=f'{name} wires')


def billboards(t):
    for n, (x, y, turn, front, back) in enumerate(((-88, -300, 60, 0, 2), (466, -300, -40, 3, 1), (690, -300, 20, 5, 4),
                                                   (868, 246, 35, 2, 0), (560, 372, -60, 4, 5), (-520, 258, 70, 1, 3), (420, 352, 180, 0, 4))):
        for shift in range(0, 60, 5):               # walk away from anything in the way
            a = shift * 2.4
            px, py = x + shift * 0.6 * math.cos(a), y + shift * 0.6 * math.sin(a)
            reach = box(-5.6, -1.6, 5.6, 1.6)
            reach = shapely.affinity.translate(shapely.affinity.rotate(reach, turn, origin=(0, 0)), px, py)
            if not (reach.intersects(t.paths) or reach.intersects(t.overhead) or reach.intersects(t.lots)
                    or (t.house_tree is not None and len(t.house_tree.query(reach.buffer(1), 'intersects')))):
                name = f'st_billboard_{n}'
                t.world.model(name, billboard(front, back))
                t.world.place(name, (px, py, float(t.ground(px, py))), turn, 'Street/Billboards', f'Billboard {n + 1}')
                for s in (-4, -1.5, 1.5, 4):
                    t.mark(px + s * math.cos(math.radians(turn)), py + s * math.sin(math.radians(turn)), 1.6)
                break
    # tall ones beside the freeway, for the drivers on it
    for n, (x, y, turn, front, back) in enumerate(((21, -240.5, 82, 0, 3), (308, -280, 97, 1, 4), (-128, -284.5, 97, 5, 2), (716, -281.5, 97, 3, 0))):
        name = f'st_billboard_high_{n}'
        t.world.model(name, billboard(front, back, 15.5))
        t.world.place(name, (x, y, float(t.ground(x, y))), turn, 'Street/Billboards', f'Freeway billboard {n + 1}')
        t.mark(x, y, 1.0)


def dumpsters(t):
    """Against the back walls: far from the road, close to a building."""
    made = 0
    for shape in t.houses:
        p = shape.representative_point()
        if plan.district_at(p.x, p.y) not in ('Southside', 'Midtown', 'Eastworks', 'Palm Shore') or t.r.random() < 0.55:
            continue
        ring = shapely.geometry.polygon.orient(shapely.get_parts(shape)[0]).exterior
        c = np.array(ring.coords)
        for a, b in sorted(zip(c, c[1:]), key=lambda e: -t.roadway.distance(Point((e[0] + e[1]) / 2))):
            u = b[:2] - a[:2]
            long = np.linalg.norm(u)
            if long < 5:
                continue
            u /= long
            q = a[:2] + u * long * t.r.uniform(0.3, 0.7) + np.array([u[1], -u[0]]) * 0.85
            if t.roadway.distance(Point(q)) > 11 and t.free(*q, 1.2, 0.25) and not t.lots.contains(Point(q)):
                t.put('dumpster', *q, math.degrees(math.atan2(u[1], u[0])) + t.r.uniform(-4, 4), 1.0, 1.4)
                made += 1
            break
        if made >= 30:
            break


def scatter(t, area, tries, choose, road=4.0, room=3.0, gates=True):
    """Throw `tries` darts at an area. choose(x, y, slope, noise) names what
    grows there: (prop, size low, size high, own radius), or None."""
    x0, y0, x1, y1 = area.bounds
    r = t.r
    x, y = r.uniform(x0, x1, tries), r.uniform(y0, y1, tries)
    keep = shapely.contains_xy(area, x, y)
    keep &= shapely.distance(shapely.points(x, y), t.paths) > road
    keep &= ~shapely.contains_xy(t.lots, x, y)
    x, y = x[keep], y[keep]
    z = plan.height(x, y)
    slope = np.hypot(plan.height(x + 2, y) - z, plan.height(x, y + 2) - z) / 2
    noise = plan.fbm(x, y, 85, 33, 3)
    made = 0
    for px, py, s, n, h in zip(x, y, slope, noise, z):
        pick = choose(px, py, s, n) if h > 1.5 else None
        if pick:
            name, low, high, own = pick
            if t.free(px, py, own, room, gates=gates):
                size = r.uniform(low, high)
                t.put(name, px, py, r.uniform(0, 360), size, own, 0.10 + 0.9 * min(s, 0.6) * size * (0.5 if name.endswith('tree') else 1.0))
                made += 1
    return made


def pick(r, table):
    """[(weight, value), ...] -> a value"""
    w = np.array([q[0] for q in table], float)
    return table[r.choice(len(table), p=w / w.sum())][1]


def countryside(t):
    r = t.r
    edge = box(-plan.HALF + 8, -plan.HALF + 8, plan.HALF - 8, plan.HALF - 8)
    land = plan.LAND.buffer(-6).intersection(edge)
    hills = land.intersection(box(-950, 336, 545, 950))

    drives = shapely.union_all([q['line'] for q in t.roads if q['kind'] in ('hill', 'lane')])
    shapely.prepare(drives)

    def on_hills(x, y, slope, noise):
        dry = np.clip((x + 250) / 750, 0, 1)        # the east gets no rain
        near = drives.distance(Point(x, y)) < 55    # most of it where people drive past
        if r.random() > (0.50 if near else 0.20) + 1.7 * np.clip(noise - 0.38, 0, 0.45) - 0.12 * dry:
            return None
        if noise > 0.47 and r.random() < 0.40 - 0.22 * dry:     # trees stand in the thick of it
            return pick(r, [(5 * (1 - dry) + 1, ('pine_tree', 0.75, 1.15, 2.6)), (2.5, ('cypress_tree', 0.75, 1.15, 1.5)),
                            (2.5, ('gum_tree', 0.7, 1.05, 2.4)), (2 + 2 * dry, ('olive_tree', 0.9, 1.3, 2.0))])
        return pick(r, [(5 * (1 - dry) + 1.5, ('scrub_green', 0.9, 1.7, 2.6)), (2 + 4 * dry, ('scrub_dry', 0.9, 1.6, 2.4)), (3.0 * (1 - dry), ('scrub_olive', 0.8, 1.6, 2.2)), (1.6, ('grass', 1.2, 2.2, 0.8)),
                        (1.2 + dry, ('boulders', 0.6, 1.5, 1.6)), (0.8, ('straw', 1.0, 1.8, 0.8)), (0.2 + 0.4 * dry, ('agave', 1.0, 1.5, 0.8))])
    scatter(t, hills, 4500, on_hills)
    flats = land.intersection(box(530, 215, 950, 950)).union(land.intersection(box(912, -640, 950, 230)))

    def on_flats(x, y, slope, noise):
        if r.random() > 0.10 + 1.0 * np.clip(noise - 0.36, 0, 0.4):
            return None
        return pick(r, [(5, ('scrub_dry', 0.6, 1.1, 2.2)), (3, ('straw', 1.0, 1.7, 0.9)), (1.6, ('column_cactus', 0.7, 1.25, 1.0)),
                        (1.6, ('prickly_pear', 0.9, 1.5, 1.0)), (1.4, ('agave', 0.9, 1.4, 0.8)), (1.6, ('boulders', 0.6, 1.4, 1.6)),
                        (0.4, ('olive_tree', 0.8, 1.1, 2.0))])
    scatter(t, flats, 2100, on_flats)
    # the green belt under and beside the freeway, and what is left open in the west
    belt = land.intersection(box(-840, -292, -62, 332))

    def in_belt(x, y, slope, noise):
        if r.random() > 0.35:
            return None
        return pick(r, [(2.5, ('gum_tree', 0.7, 1.0, 2.6)), (2, ('fan_palm', 0.75, 1.0, 1.8)), (2, ('pine_tree', 0.7, 0.95, 2.8)),
                        (1.5, ('olive_tree', 0.9, 1.2, 2.2)), (3, ('bush', 0.8, 1.3, 1.1)), (2, ('oleander', 0.8, 1.2, 1.2)),
                        (3, ('grass', 1.0, 1.6, 0.8)), (1.2, ('scrub_green', 0.7, 0.9, 2.3))])
    scatter(t, belt.difference(plan.lot_polygon('park', 6)), 900, in_belt, 3.0, 4.0)
    # gaps between the houses in the flat city
    town = land.intersection(box(-60, -560, 940, 325)).union(land.intersection(box(-560, -600, -62, -292)))

    def in_town(x, y, slope, noise):
        name = plan.district_at(x, y)
        if name in (None, 'Port', 'Eastworks', 'Southside'):
            return pick(r, [(3, ('straw', 0.8, 1.3, 0.8)), (1, ('scrub_dry', 0.5, 0.7, 2.0)), (0.5, ('fan_palm_young', 0.8, 1.1, 1.8))]) if r.random() < 0.25 else None
        return pick(r, [(2, ('bush', 0.7, 1.1, 1.1)), (1.5, ('fan_palm_young', 0.8, 1.2, 1.8)), (1, ('oleander', 0.7, 1.0, 1.2)), (2, ('grass', 0.9, 1.3, 0.8))]) if r.random() < 0.30 else None
    scatter(t, town, 1100, in_town, 2.5, 2.6)


def park(t):
    """Groves round open lawns, thickest along the edges."""
    r = t.r
    area = plan.lot_polygon('park', -3)
    clear = ground.park_keep_clear()
    shapely.prepare(clear)

    def grove(x, y, slope, noise):
        rim = area.exterior.distance(Point(x, y))
        if clear.contains(Point(x, y)) or r.random() > (0.85 if rim < 14 else 0.05 if noise < 0.46 else 0.7):
            return None
        if rim < 14:
            return pick(r, [(3, ('fig_tree', 0.9, 1.2, 3.0)), (3, ('plane_tree', 0.95, 1.2, 2.6)), (2, ('jacaranda_tree', 0.95, 1.15, 2.9)),
                            (1.5, ('fan_palm_tall', 0.8, 1.05, 2.0)), (3, ('bush', 0.9, 1.3, 1.2)), (1.5, ('oleander', 0.9, 1.2, 1.2)),
                            (2, ('grass', 1.0, 1.5, 0.8))])
        return pick(r, [(2, ('plane_tree', 1.0, 1.3, 3.4)), (2, ('fig_tree', 1.0, 1.35, 3.6)), (1.4, ('pine_tree', 0.9, 1.2, 3.4)),
                        (1.2, ('date_palm', 0.9, 1.1, 2.6)), (2, ('flowers_pink', 1.0, 1.3, 1.0)), (2, ('grass', 1.0, 1.5, 0.8))])
    scatter(t, area, 900, grove, 1.0, 3.5)


def beach(t):
    """Coco palms in little groups where the sand meets the promenade."""
    r = t.r
    k = t.road('Ocean Drive')
    q = t.roads[k]
    # the road runs from the marina to the north-west: the sea is on its left
    for x, y, a in t.along(k, q['half'] + q['pavement'] + 7.0, 40.0, 47.0, 4.0, 10.0):
        for n in range(r.integers(2, 5)):
            d, b = r.uniform(1.5, 6.0), r.uniform(0, math.tau)
            px, py = x + d * math.cos(b), y + d * math.sin(b)
            if t.paths.distance(Point(px, py)) > 1.5 and plan.height(px, py) > 1.5:
                plant(t, 'coco_palm', px, py, 0.8, 1.15)


# --- 7. Places to meet -----------------------------------------------------------------
# ground.py lays their floors and paints their bays (ground.SITES); this stands
# the things on them. Things other parts made (food trucks, boats, containers)
# are used again here where those parts are in the build.

def cylinder(m, r, z0, z1, sides=8):
    """The solid part of something round."""
    m.prism('plain', Point(0, 0).buffer(r, quad_segs=sides // 4), z0, z1, 'plain', role=COL)


def outdoor_props(world):
    def two(name, make):
        world.prop_model(name, make(True), make(False))

    def tree_seat(full):
        """A round planter for a tree with a timber bench round it."""
        m = Mesh()
        s = 16 if full else 7
        spin(m, [(1.75, 0), (1.75, 0.34)], s, '#c9bca4', 'concrete')
        spin(m, [(2.05, 0.36), (2.05, 0.45), (1.42, 0.45)], s, '#fff0d6', 'timber')
        spin(m, [(1.42, 0.45), (1.46, 0.74), (1.24, 0.74), (1.24, 0.62)], s, '#e6dac2', 'concrete')
        spin(m, [(1.26, 0.64), (0.0, 0.70)], s, '#ffffff', 'soil')
        if full:
            contact(m, 3.9, 3.9, 0.5, 0.35)
            cylinder(m, 1.95, 0, 0.45)
            cylinder(m, 1.4, 0.45, 0.74)
        return m
    two('tree_seat', tree_seat)

    def stall(tint, board, goods):
        def make(full):
            """A market stall, open to -y."""
            m = Mesh()
            if full:
                contact(m, 3.0, 1.9, 0.5, 0.4)
            for x in (-1.45, 1.45):
                for y, h in ((-1.0, 2.25), (0.95, 2.6)):
                    block(m, KIT, 'paint', (x, y, 0), (0.07, 0.07, h), tint='#e9e2d2', faces='nsew')
            n = 8 if full else 2
            for k in range(n):                      # the striped canopy with its valance
                x0, x1 = -1.6 + 3.2 * k / n, -1.6 + 3.2 * (k + 1) / n
                c = tint if k % 2 or not full else '#f6efe0'
                top = [(x0, -1.35, 2.2), (x1, -1.35, 2.2), (x1, 1.1, 2.68), (x0, 1.1, 2.68)]
                card(m, KIT, 'paint', top, 1.0, c)
                card(m, KIT, 'paint', [(q[0], q[1], q[2] - 0.02) for q in (top[1], top[0], top[3], top[2])], 0.55, c)
                card(m, KIT, 'paint', [(x0, -1.35, 1.95), (x1, -1.35, 1.95), (x1, -1.35, 2.2), (x0, -1.35, 2.2)], 0.92, c)
            block(m, KIT, 'timber', (0, -0.55, 0.72), (2.8, 0.9, 0.08), tint='#f4e2c6', faces='nsewtb' if full else 't')
            card(m, KIT, 'paint', [(-1.38, -0.98, 0.05), (1.38, -0.98, 0.05), (1.38, -0.98, 0.74), (-1.38, -0.98, 0.74)], (0.5, 0.5, 0.9, 0.9), tint)
            card(m, KIT, board, [(-1.0, -0.99, 0.18), (1.0, -0.99, 0.18), (1.0, -0.99, 0.66), (-1.0, -0.99, 0.66)])
            if full:
                r = np.random.default_rng(80)
                for k in range(5):
                    x = -1.1 + 0.55 * k
                    block(m, KIT, 'timber', (x, -0.55, 0.80), (0.48, 0.7, 0.13), tint='#ecd6b4')
                    for j in range(5):
                        q = r.uniform(0.09, 0.14)
                        block(m, KIT, 'paint', (x + r.uniform(-.14, .14), -0.55 + r.uniform(-.24, .24), 0.90), (q, q, q), 45 * j, goods[(k + j // 4) % len(goods)], tone=(0.7, 1.05))
                for x in (-0.9, 0.2, 0.95):
                    block(m, KIT, 'slats', (x, 0.6, 0), (0.6, 0.5, 0.5), 7 * x, '#e8d0a8')
                m.box('plain', (0, -0.5, 0), (2.8, 1.0, 1.0), role=COL, faces='nsewt')
            return m
        return make
    two('stall_red', stall('#c8503c', 'board_11', ('#e8892b', '#d8442f', '#e9c13c')))
    two('stall_teal', stall('#3f8a8c', 'board_14', ('#d9e2dc', '#4d7f91', '#c9824f')))
    two('stall_yellow', stall('#e0a83c', 'board_13', ('#c98a4a', '#8a5a34', '#f0c65a')))
    two('stall_green', stall('#6d9450', 'board_12', ('#cc3f86', '#f0c65a', '#e8e0f0')))
    two('stall_plum', stall('#7a4a72', 'board_10', ('#2f5288', '#b5402f', '#e6dcc0')))

    def banner(cell):
        def make(full):
            m = Mesh()
            pole(m, [(0, 0, 0), (0, 0, 7.4)], [0.07, 0.045], 7 if full else 3, '#d9d4c8')
            pole(m, [(-0.06, 0, 7.0), (1.05, 0, 7.0)], 0.03, 4 if full else 3, '#d9d4c8')
            for side in (1, -1):
                e = [(0.1, -0.02 * side, 3.7), (1.0, -0.02 * side, 3.7), (1.0, -0.02 * side, 6.95), (0.1, -0.02 * side, 6.95)]
                card(m, KIT, cell, e if side > 0 else [e[1], e[0], e[3], e[2]])
            if full:
                spin(m, [(0.22, 0), (0.22, 0.12), (0.08, 0.2)], 8, '#8d8a80')
                post(m, 0.07, 3)
            return m
        return make
    two('banner_a', banner('banner_a'))
    two('banner_b', banner('banner_b'))

    def bikes(full):
        """A rack with three bicycles."""
        m = Mesh()
        for x in (-1.0, -0.35, 0.35, 1.0):
            block(m, KIT, 'paint', (x, 0, 0), (0.05, 0.05, 0.75), tint=IRON, faces='nsew')
            block(m, KIT, 'paint', (x, 0.45, 0), (0.05, 0.05, 0.75), tint=IRON, faces='nsew')
            block(m, KIT, 'paint', (x, 0.225, 0.75), (0.05, 0.5, 0.05), tint=IRON, faces='ewt')
        for x, c in ((-0.85, '#c8503c'), (-0.2, '#4a90a0'), (0.8, '#e0b04a')):
            for y in (-0.52, 0.52):
                for side in (-1, 1):
                    e = [(x, y - 0.34 * side, 0), (x, y + 0.34 * side, 0), (x, y + 0.34 * side, 0.68), (x, y - 0.34 * side, 0.68)]
                    card(m, KIT, 'rung', e)
            if full:
                a, b, crank, seat, head = (x, 0.52, 0.34), (x, -0.52, 0.34), (x, -0.08, 0.30), (x, -0.22, 0.88), (x, 0.36, 0.86)
                for p, q in ((b, crank), (crank, seat), (seat, head), (crank, head), (head, a), (b, seat)):
                    pole(m, [p, q], 0.022, 3, c)
                block(m, KIT, 'dark', (x, -0.24, 0.88), (0.13, 0.26, 0.06))
                pole(m, [(x - 0.24, 0.30, 0.98), (x, 0.38, 0.95), (x + 0.24, 0.30, 0.98)], 0.018, 3, '#303438')
        if full:
            contact(m, 2.2, 1.2, 0.35, 0.3)
        return m
    two('bikes', bikes)

    def picnic(full):
        m = Mesh()
        block(m, KIT, 'slats', (0, 0, 0.72), (1.9, 0.8, 0.06), tint='#e0c9a4', faces='nsewtb' if full else 'nsewt')
        for y in (-0.72, 0.72):
            block(m, KIT, 'slats', (0, y, 0.42), (1.9, 0.28, 0.05), tint='#e0c9a4', faces='nsewtb' if full else 't')
        if full:
            for x in (-0.65, 0.65):
                block(m, KIT, 'timber', (x, 0, 0.36), (0.09, 1.7, 0.07), tint='#e6d2b2', faces='nsewtb')
                for y in (-0.5, 0.5):
                    pole(m, [(x, y * 1.35, 0), (x, y * 0.5, 0.74)], 0.05, 4, '#e6d2b2', 'timber')
            m.box('plain', (0, 0, 0), (1.9, 1.7, 0.45), role=COL, faces='nsewt')
            m.box('plain', (0, 0, 0.45), (1.9, 0.8, 0.33), role=COL, faces='nsewt')
            contact(m, 1.9, 1.7, 0.45, 0.35)
        return m
    two('picnic_table', picnic)

    def menu(full):
        m = Mesh()
        for s in (-1, 1):
            e = [(-0.3 * s, -0.28 * s, 0.0), (0.3 * s, -0.28 * s, 0.0), (0.3 * s, -0.02 * s, 0.95), (-0.3 * s, -0.02 * s, 0.95)]
            card(m, KIT, 'chalk', e)
            if full:
                card(m, KIT, 'dark', [e[1], e[0], e[3], e[2]])
        return m
    two('menu_board', menu)

    def raised_bed(full):
        """A timber box of soil, 4 m by 1.3 m."""
        m = Mesh()
        for y in (-0.62, 0.62):
            block(m, KIT, 'timber', (0, y, 0), (4.0, 0.08, 0.42), tint='#ecd6b4')
        for x in (-1.98, 1.98):
            block(m, KIT, 'timber', (x, 0, 0), (0.08, 1.24, 0.42), tint='#ecd6b4')
        card(m, KIT, 'soil', [(-1.95, -0.6, 0.34), (1.95, -0.6, 0.34), (1.95, 0.6, 0.34), (-1.95, 0.6, 0.34)])
        if full:
            contact(m, 4.0, 1.3, 0.5, 0.3)
            m.box('plain', (0, 0, 0), (4.0, 1.3, 0.42), role=COL, faces='nsewt')
        return m
    two('raised_bed', raised_bed)

    def cone(full):
        m = Mesh()
        s = 7 if full else 3
        for (r0, z0), (r1, z1), c in (((0.17, 0.03), (0.12, 0.28), '#e8622a'), ((0.12, 0.28), (0.09, 0.45), '#f2efe6'), ((0.09, 0.45), (0.03, 0.72), '#e8622a')):
            spin(m, [(r0, z0), (r1, z1)], s, c)
        block(m, KIT, 'paint', (0, 0, 0), (0.42, 0.42, 0.04), tint='#d9531f', faces='nsewt' if full else 't')
        return m
    two('road_cone', cone)


# --- Building blocks for the one-off models ---

def rail(m, points, h=1.0, tint='#4f6a72', step=2.0, bars=(0.5, 1.0)):
    """A steel railing along (x, y, z) points."""
    for a, b in zip(points, points[1:]):
        a, b = np.array(a, float), np.array(b, float)
        n = max(1, int(np.linalg.norm(b - a) / step))
        turn = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        for k in range(n + 1):
            block(m, KIT, 'paint', a + (b - a) * k / n, (0.05, 0.05, h), turn, tint, 'nsew')
        side = np.array([b[1] - a[1], a[0] - b[0], 0]) / np.linalg.norm(b - a) * 0.03
        for z in bars:
            u = UP * h * z
            for s, t, d in ((a, b, side), (b, a, -side)):
                card(m, KIT, 'paint', [s + d + u - UP * 0.05, t + d + u - UP * 0.05, t + d + u, s + d + u], 0.95, tint)
            card(m, KIT, 'paint', [a + side + u, b + side + u, b - side + u, a - side + u], 1.05, tint)
        m.wall('plain', a[:2], b[:2], min(a[2], b[2]), max(a[2], b[2]) + h, role=COL)
        m.wall('plain', b[:2], a[:2], min(a[2], b[2]), max(a[2], b[2]) + h, role=COL)


def chain_fence(t, m, points, h=2.2, gates=()):
    """Chain link on steel posts over the ground; gates: shapes to leave open."""
    for a, b in zip(points, points[1:]):
        n = max(1, round(math.dist(a, b) / 2.4))
        p = np.array(a, float) + (np.array(b, float) - np.array(a, float)) * np.linspace(0, 1, n + 1)[:, None]
        z = t.ground(p[:, 0], p[:, 1])
        open_ = [any(g.contains(Point((p[k] + p[k + 1]) / 2)) for g in gates) for k in range(n)]
        for k in range(n + 1):
            if not (open_[min(k, n - 1)] and open_[max(k - 1, 0)]):
                block(m, KIT, 'paint', (*p[k], z[k] - 0.1), (0.07, 0.07, h + 0.2), tint='#9aa19f', faces='nsew')
        for k in range(n):
            if open_[k]:
                continue
            q = [np.array([*p[k], z[k]]), np.array([*p[k + 1], z[k + 1]])]
            for u, v in (q, q[::-1]):
                card(m, KIT, 'chain', [u, v, v + UP * h, u + UP * h], 0.9)
                m.quad('plain', u, v, v + UP * h, u + UP * h, role=COL)


def name_board(m, k, a, b, z, h, tint='#ffffff', back=True):
    """Board k of BOARDS from a to b (x, y), read with a on the left."""
    a, b = np.array([*a, z], float), np.array([*b, z], float)
    n = np.array([b[1] - a[1], a[0] - b[0], 0]) / np.linalg.norm(b - a) * 0.06
    card(m, KIT, f'board_{k}', [a + n, b + n, b + n + UP * h, a + n + UP * h], 1.0, tint)
    if back:
        card(m, KIT, 'paint', [b - n, a - n, a - n + UP * h, b - n + UP * h], 0.5, '#6a6a66')
        card(m, KIT, 'paint', [a + n + UP * h, b + n + UP * h, b - n + UP * h, a - n + UP * h], 0.9, '#8a8a84')


def festoon(m, points, sag=0.055, gap=1.5, poles=True):
    """Warm bulbs on a sagging cable between (x, y, z) points."""
    for k, (a, b) in enumerate(zip(points, points[1:])):
        a, b = np.array(a, float), np.array(b, float)
        long = np.linalg.norm(b - a)
        n = max(3, int(long / gap))
        s = np.linspace(0, 1, n + 1)
        line = a + (b - a) * s[:, None] - UP * (4 * s * (1 - s) * sag * long)[:, None]
        flat = (UP + np.cross((b - a) / long, UP)) * 0.012
        for p, q in zip(line, line[1:]):
            card(m, KIT, 'dark', [p - flat, q - flat, q + flat, p + flat])
            card(m, KIT, 'dark', [q - flat, p - flat, p + flat, q + flat])
        for p in line[1:-1]:
            block(m, KIT, 'glow', p - UP * 0.17, (0.085, 0.085, 0.12), 45, '#ffe6b0', 'nsewb')


def mast(m, x, y, z, h, tint='#4a4f50'):
    block(m, KIT, 'paint', (x, y, z - 0.1), (0.12, 0.12, h + 0.1), 0, tint, 'nsewt')
    m.box('plain', (x, y, z), (0.14, 0.14, 2.5), role=COL, faces='nsew')


def stand(t, name, m, group, label, at, light=None):
    """Store a mesh made in world coordinates and place it with its pivot at `at`."""
    t.world.model(name, Mesh().add(m, (-at[0], -at[1], -at[2])))
    t.world.place(name, at, 0, group, label, light=light)


def put_model(t, model, x, y, turn, group, up=0.0, r=2.0, light=None):
    """Place a model another part made, if that part is in this build."""
    if model in t.world.models:
        t.world.place(model, (x, y, float(t.ground(x, y)) + up), turn, group, light=light)
        t.mark(x, y, r)


def put_prop(t, name, x, y, turn=0.0, scale=1.0, r=1.0, sink=0.0):
    """The same for another part's prop."""
    if name in t.world.prop_models:
        t.put(name, x, y, turn, scale, r, sink)


def seat_tree(t, kind, x, y, scale=0.9):
    """A tree in its round bench, with flowers at its foot."""
    t.put('tree_seat', x, y, t.r.uniform(0, 360), 1.0, 2.1)
    t.waiting.append((kind, x, y, t.r.uniform(0, 360), scale, -0.62))
    for k in range(3):
        a = k * 2.1 + t.r.uniform(0, 1)
        t.waiting.append(('grass' if k else 'flowers_pink', x + 0.72 * math.cos(a), y + 0.72 * math.sin(a), k * 80, 0.42, -0.66))


def lit(t, x, y, turn=0.0, model='st_globe_lamp', group='Street/Lamps with light', up=(0, 0, 3.6)):
    t.world.place(model, (x, y, float(t.ground(x, y))), turn, group, light=t.world.light('#ffe0b8', 1.0, 12.0, up))
    t.mark(x, y, 0.5)


def hedge_row(t, a, b, gaps=()):
    """Clipped hedge from a to b in pieces of 2 m."""
    long = math.dist(a, b)
    turn = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
    for s in np.arange(1.0, long - 0.9, 2.0):
        x, y = a[0] + (b[0] - a[0]) * s / long, a[1] + (b[1] - a[1]) * s / long
        if not any(g.contains(Point(x, y)) for g in gaps) and t.free(x, y, 0.5, gates=False, overhead=False):
            t.put('hedge', x, y, turn, 1.0, 0.8)


# --- Meridian Square ---

def square(t):
    """Two shady rooms beside the southern path, cafe terraces under strings of
    light to the west and east, market stalls along the northern edge."""
    x, y = plan.LOTS['square'][:2]
    z = float(t.ground(x, y))
    for side in (-1, 1):
        for k, dy in enumerate((-45.0, -36.6)):
            seat_tree(t, 'jacaranda_tree', x + side * 12.2, y + dy, 0.92 - 0.08 * k)
        t.put('bench', x + side * 9.4, y - 40.8, 90 * -side, 1.0, 1.0)     # looks across the path
        t.put('bin', x + side * 9.4, y - 38.9, 0, 1.0, 0.4)
        for dx in (30, 44):                             # and a row behind the kiosks
            seat_tree(t, 'jacaranda_tree' if dx == 44 else 'plane_tree', x + side * dx, y - 43, 0.82)
        # the terrace: trees at both ends, tables between them
        for dy in (-9, 17):
            seat_tree(t, 'plane_tree', x + side * 50, y + dy, 0.85)
        for i, dx in enumerate((46.5, 53.0)):
            for j, dy in enumerate((-3.6, 11.0)):
                put_prop(t, f'sh_table{(i + j) % 3}', x + side * dx, y + dy, 30 * i + 50 * j, 1.0, 1.4)
        put_prop(t, 'sh_table1', x + side * 46.5, y + 5.2, 20, 1.0, 1.4)
        m = Mesh()
        posts = [(44.6, -12.4), (55.4, -12.4), (55.4, 20.4), (44.6, 20.4)]
        top = [(side * px, py, 4.3) for px, py in posts]
        for px, py, _ in top:
            mast(m, px, py, 0, 4.4)
        festoon(m, [*top, top[0]])
        festoon(m, [top[0], top[2]])
        festoon(m, [top[1], top[3]])
        name = f"st_square_lights_{'we'[side > 0]}"
        t.world.model(name, m)
        t.world.place(name, (x, y, z), 0, 'Street/Meridian Square', 'Terrace lights')
        for px, py, _ in top:
            t.mark(x + px, y + py, 0.4)
        t.put('menu_board', x + side * 43.5, y + 14, 90 * side, 1.0, 0.4)
        # stalls look south over the square
        for k, name in enumerate((('stall_red', 'stall_teal', 'stall_yellow'), ('stall_plum', 'stall_green', 'stall_red'))[side > 0]):
            t.put(name, x + side * (26 + 5.2 * k) + side * 0.4, y + 49.5, t.r.uniform(-3, 3), 1.0, 1.9)
        for dx, dy in ((22.8, -21.5), (22.8, 24.5)):
            lit(t, x + side * dx * 1.12, y + dy * 1.12)
        for k, dy in enumerate((-51.5, -33.0)):         # banners along the path
            t.put(('banner_a', 'banner_b')[k], x + side * 5.6, y + dy, 0 if side > 0 else 180, 1.0, 0.5)
        for dx in (15, 19):
            t.put('banner_b' if dx == 15 else 'banner_a', x + side * dx, y + 50.2, 0 if side > 0 else 180, 1.0, 0.5, -0.45)
        t.put('bikes', x + side * 36, y - 48.0, 0, 1.0, 1.4)
        # the raised gardens: one small tree each
        for dy in (-1, 1):
            t.waiting.append(('olive_tree', x + side * 19.6, y + dy * 19.6, 70 * dy + 40 * side, 1.05, -0.5))
    # curved row of benches facing the fountain, between the paths
    for a in (28, 45, 62, 118, 135, 152, 208, 225, 242, 298, 315, 332):
        q = math.radians(a)
        px, py = x + 35.4 * math.cos(q), y + 35.4 * math.sin(q)
        if t.free(px, py, 0.9):
            t.put('bench', px, py, a - 90, 1.0, 1.1)
    for a in (36.5, 53.5, 126.5, 143.5, 216.5, 233.5, 306.5, 323.5):
        q = math.radians(a)
        px, py = x + 35.4 * math.cos(q), y + 35.4 * math.sin(q)
        if t.free(px, py, 0.8):
            t.put('planter', px, py, 0, 1.25, 0.9)
            t.waiting.append((('agave', 'flowers_pink', 'bush')[int(a) % 3], px, py, a, 0.95, -0.58))


# --- Meridian Park ---

def band_shell():
    """A painted timber shell over a stage, open to -y."""
    m = Mesh()
    stage = Point(0, 0).buffer(6.2, quad_segs=6)
    m.prism('gr_concrete', stage, -0.5, 0.75, None, '#d9ccb4', grade=(0.55, 1))
    m.poly('gr_concrete', stage, 0.75, '#c79a6c')
    for k in range(2):
        m.box('gr_concrete', (4.6, -4.9 - 0.35 * k, -0.4), (1.8, 0.8, 0.9 - 0.25 * k), 40, '#d9ccb4', faces='nsewt')
    colours = ('#f3e6cb', '#e8a06a', '#d9623f', '#a5432f', '#6d2f38')
    n = 12
    rings = []
    for k in range(6):                                  # arches that shrink towards the back
        s = k / 5
        r, h, d = 6.4 - 2.6 * s ** 1.5, 7.0 - 3.0 * s ** 1.4, -1.6 + 6.0 * s
        a = np.linspace(0, math.pi, n + 1)
        rings.append(np.column_stack([r * np.cos(a), np.full(n + 1, d), 0.75 + h * np.sin(a)]))
    for k, (p, q) in enumerate(zip(rings, rings[1:])):
        for i in range(n):
            shade = 0.72 + 0.3 * math.sin(math.pi * (i + 0.5) / n)
            c = rgb(colours[k]) * shade
            m.quad('gr_concrete', p[i + 1], p[i], q[i], q[i + 1], colour=c, role=NOCOL)       # inside
            up = np.array([0.10 * math.cos(math.pi * (i + 0.5) / n), 0, 0.12])       # and the outside, a hand's breadth off
            m.quad('gr_concrete', p[i] + up, p[i + 1] + up, q[i + 1] + up, q[i] + up, colour=rgb('#e6dac2') * shade)
    back = rings[-1]
    for i in range(1, n):
        for order, c, y in (((0, i, i + 1), '#e6dac2', 0.1), ((0, i + 1, i), '#4a2530', 0.0)):
            m.tris('gr_concrete', back[list(order)] + (0, y, 0), np.zeros((3, 2)), c, SOLID)
    front = rings[0]
    for i in range(n):                                  # the thick white lip
        out = [(v - (0, 0, 0.75)) * (1.07, 1, 1.06) + (0, -0.25, 0.75) for v in (front[i], front[i + 1])]
        m.quad('gr_concrete', out[1], out[0], front[i], front[i + 1], colour='#fbf4e4', role=NOCOL)
        m.quad('gr_concrete', out[0], out[1], front[i + 1] + (0, 0.4, 0.25), front[i] + (0, 0.4, 0.25), colour='#fbf4e4', role=NOCOL)
    name_board(m, 9, (-2.6, -6.25), (2.6, -6.25), 0.12, 0.55, back=False)
    for x in (-4.4, 4.4):                               # speakers
        block(m, KIT, 'dark', (x, -2.6, 0.75), (0.8, 0.7, 1.9), -12 * np.sign(x), '#ffffff')
        for z in (1.05, 1.75):
            card(m, KIT, 'mesh', [(x - 0.3, -2.98, z), (x + 0.3, -2.98, z), (x + 0.3, -2.98, z + 0.6), (x - 0.3, -2.98, z + 0.6)], 0.5)
    return m


def playground():
    """Swings, a tower with a slide, a climbing dome and a seesaw."""
    m = Mesh()
    red, blue, yellow = '#d9523a', '#3f7fa6', '#ecb93e'
    # swings
    for x in (-8.0, -3.4):
        for y in (4.0, 6.2):
            pole(m, [(x, y, -0.1), (x, 5.1, 2.7)], 0.05, 6, blue, 'paint')
    pole(m, [(-8.2, 5.1, 2.7), (-3.2, 5.1, 2.7)], 0.05, 6, blue, 'paint')
    for x, sway in ((-6.9, 0.25), (-5.7, -0.1), (-4.5, 0.0)):
        for d in (-0.22, 0.22):
            pole(m, [(x + d, 5.1, 2.68), (x + d, 5.1 + sway, 0.55)], 0.012, 3, '#8d9294')
        block(m, KIT, 'dark', (x, 5.1 + sway, 0.5), (0.5, 0.2, 0.05), faces='nsewtb')
    # the tower
    for x in (3.0, 5.0):
        for y in (2.0, 4.0):
            block(m, KIT, 'timber', (x, y, -0.1), (0.14, 0.14, 3.5), tint='#f4e2c6', faces='nsewt')
    m.box('gr_concrete', (4.0, 3.0, 1.55), (2.2, 2.2, 0.12), colour='#c79a6c')
    eaves = ((2.7, 1.7), (5.3, 1.7), (5.3, 4.3), (2.7, 4.3))
    for k in range(4):
        a, b = eaves[k], eaves[(k + 1) % 4]
        card(m, KIT, 'paint', [(*a, 3.3), (*b, 3.3), (4.0, 3.0, 4.5), (4.0, 3.0, 4.5)], 0.8 + 0.07 * k, red)
        card(m, KIT, 'paint', [(*b, 3.3), (*a, 3.3), (4.0, 3.0, 4.5), (4.0, 3.0, 4.5)], 0.5, red)
    for a, b in (((5.0, 2.0), (5.0, 4.0)), ((3.0, 4.0), (3.0, 2.0))):
        for z in (1.9, 2.3):
            m.quad('plain', (*a, z), (*b, z), (*b, z + 0.12), (*a, z + 0.12), colour=yellow, role=NOCOL)
            m.quad('plain', (*b, z), (*a, z), (*a, z + 0.12), (*b, z + 0.12), colour=yellow, role=NOCOL)
    slide = [(4.0, 1.9, 1.62), (4.0, 0.9, 1.05), (4.0, -0.4, 0.42), (4.0, -1.3, 0.28)]
    for p, q in zip(slide, slide[1:]):
        p, q = np.array(p), np.array(q)
        w = np.array([0.32, 0, 0])
        m.quad('plain', q - w, q + w, p + w, p - w, colour=yellow)
        m.quad('plain', q + w, q - w, p - w, p + w, colour='#a9822a', role=NOCOL)
        for s in (-1, 1):
            e = [q + w * s, p + w * s, p + w * s + UP * 0.2, q + w * s + UP * 0.2]
            m.quad('plain', *e, colour=yellow, role=NOCOL)
            m.quad('plain', *(e[k] for k in (1, 0, 3, 2)), colour=yellow, role=NOCOL)
    for k in range(6):                                  # a stair up the back
        m.box('gr_concrete', (4.0, 5.7 - 0.27 * k, -0.1), (1.0, 0.28, 0.35 + 0.26 * k), colour='#c79a6c')
    # the dome
    c, r = np.array([-3.0, -4.6, 0.0]), 1.9
    level = [[c + r * np.array([math.cos(a + 0.4 * j) * math.cos(e), math.sin(a + 0.4 * j) * math.cos(e), math.sin(e)])
              for a in np.arange(8) * math.tau / 8] for j, e in enumerate((0.0, 0.55, 1.08))]
    for j, ring in enumerate(level):
        for k in range(8):
            if j:
                pole(m, [ring[k], ring[(k + 1) % 8]], 0.025, 3, (red, yellow)[j % 2], 'paint')
            if j < 2:
                pole(m, [ring[k], level[j + 1][k]], 0.025, 3, blue, 'paint')
                pole(m, [ring[(k + 1) % 8], level[j + 1][k]], 0.025, 3, blue, 'paint')
    # the seesaw and two spring animals
    pole(m, [(3.2, -5.2, 0.35), (6.4, -6.2, 0.85)], 0.09, 5, red, 'paint')
    block(m, KIT, 'paint', (4.8, -5.7, 0), (0.3, 0.5, 0.6), tint=blue)
    for x, y, col in ((7.4, 0.6, blue), (8.2, -1.8, red)):
        spin(m, [(0.12, 0), (0.09, 0.4)], 6, '#6d7478', 'paint', (x, y))
        block(m, KIT, 'paint', (x, y, 0.4), (0.85, 0.24, 0.34), 25, col)
        block(m, KIT, 'paint', (x + 0.36, y + 0.17, 0.62), (0.24, 0.2, 0.42), 25, col)
    return m


def park_places(t):
    """The band shell with rows of benches, the playground, picnic tables,
    lamps along the paths and seats by the water."""
    group = 'Street/Meridian Park'
    r = t.r
    sx, sy = ground.SHELL
    t.world.model('st_band_shell', band_shell())
    t.world.place('st_band_shell', (sx, sy, float(t.ground(sx, sy))), -45, group, 'Band shell',
                  light=t.world.light('#ffe0b8', 1.2, 12.0, (0, -1, 5)))
    t.world.footprints.append((Point(sx, sy).buffer(6.4), '#d99a72'))
    t.mark(sx, sy, 8)
    for row, n in ((10.5, 4), (13.5, 5), (16.5, 6)):
        for k in range(n):
            a = 225 + (k - (n - 1) / 2) * math.degrees(2.5 / row)
            px, py = sx + row * math.cos(math.radians(a)), sy + row * math.sin(math.radians(a))
            t.put('bench', px, py, a - 90, 1.0, 1.0)
    px, py = ground.PLAYGROUND
    t.world.model('st_playground', playground())
    t.world.place('st_playground', (px, py, float(t.ground(px, py)) + 0.01), 0, group, 'Playground')
    t.mark(px, py, 10)
    for a in (20, 75, 200, 255, 320):
        q = math.radians(a)
        t.put('bench', px + 12.8 * math.cos(q), py + 12.8 * math.sin(q), a - 90, 1.0, 1.0)
    for k, (x, y) in enumerate(ground.MEADOW):
        t.put('picnic_table', x, y, k * 37, 1.0, 1.6)
        t.put('picnic_table', x + 3.2, y + 1.8 * (-1) ** k, k * 53 + 20, 1.0, 1.6)
        plant(t, ('plane_tree', 'fig_tree', 'jacaranda_tree')[k % 3], x - 2.6, y + 3.4, 1.05, 1.25)
        t.put('bin', x + 1.0, y - 2.4, 0, 1.0, 0.5)
    # lamps and benches along the walks
    paths = ground.park_paths()
    n = 0
    for walk in ground.WALKS:
        line = LineString(plan.curve([tuple(map(float, q)) for q in walk], 4.0))
        for s in np.arange(9, line.length - 5, 16):
            a, b = line.interpolate(s - 1), line.interpolate(s + 1)
            u = np.array([b.x - a.x, b.y - a.y]) / math.dist((a.x, a.y), (b.x, b.y))
            side = 1 if n % 2 else -1
            x, y = np.array([(a.x + b.x) / 2, (a.y + b.y) / 2]) + np.array([-u[1], u[0]]) * side * 2.5
            n += 1
            if ground.POND.distance(Point(x, y)) < 1.5 or paths.distance(Point(x, y)) < 0.3:
                continue
            turn = math.degrees(math.atan2(u[1], u[0]))
            if n % 3 == 0 and t.free(x, y, 0.5):
                if n % 9 == 0:
                    lit(t, x, y, turn, group=group)
                else:
                    t.put('globe_lamp', x, y, turn, 1.0, 0.5)
            elif t.free(x, y, 1.0):
                t.put('bench', x, y, turn + (0 if side > 0 else 180), 1.0, 1.1)
    put_model(t, 'wo_food_truck_coffee', -284, 190, 25, group, r=4.5, light=t.world.light('#ffdc9a', 1.2, 10, (0, -2, 2.8)))
    for k, (x, y) in enumerate(((-283, 184.6), (-279, 186.4), (-288, 183.2))):
        put_prop(t, f'sh_table{k}', x, y, 40 * k, 1.0, 1.4)
    for x, y, a in ((-160, 254, 180), (-236, 255, 180), (-262, 246, 215), (-140, 206, 330), (-250, 194, 20)):
        if t.free(x, y, 0.8):
            t.put('bench', x, y, a, 1.0, 1.1)


# --- South Quay ---

def park_row(t, row, pool, full, nose_in=0.7):
    """Cars in a row of painted bays (ground.bay_row)."""
    x0, x1, y, deep = row
    for x, mid in ground.bay_row(*row):
        if t.r.random() < full and t.free(x, mid, 1.05, 1.0, overhead=False):
            turn = 0 if (deep > 0) == (t.r.random() < nose_in) else 180
            t.put(pool[t.r.integers(len(pool))], x + t.r.uniform(-.1, .1), mid + t.r.uniform(-.2, .2), turn + t.r.uniform(-2, 2), 1.0, 1.2)


EVERYDAY = [f'{shape}_{paint}' for shape, paint, weight in FLEET if weight >= 3]
SHOWY = ['lowrider_teal', 'lowrider_wine', 'coupe_red', 'coupe_yellow', 'coupe_grey', 'coupe_yellow', 'lowrider_teal', 'pickup_red', 'hatchback_red']


def market_hall():
    """The old customs shed: a long arcade with shutters under a sawtooth of
    skylights. Its front looks south to the water."""
    m = Mesh()
    x0, y0, x1, y1 = ground.MARKET_HALL.bounds
    w, d = x1 - x0, y1 - y0
    h, wall = 6.2, '#cf8f6c'
    n = 11
    step = w / n
    m.box('gr_concrete', (w / 2, d / 2, -1.2), (w + 0.5, d + 0.5, 1.45), colour='#9a8f80')
    r = np.random.default_rng(90)
    for y, s in ((0, 1), (d, -1)):
        for k in range(n):
            a, b = (k * step, (k + 1) * step) if s > 0 else (w - k * step, w - (k + 1) * step)
            u = lambda q, a=a, s=s: a + s * q
            left, right, top = 1.3, step - 1.3, 4.1
            for p, q, z0, z1 in ((0, left, 0, h), (right, step, 0, h), (left, right, top, h)):
                m.wall('gr_concrete', (u(p), y), (u(q), y), z0, z1, colour=wall, grade=(0.62 if z0 == 0 else 0.95, 1.0))
            # the arch: corners cut off, reveals, and what is behind
            deep = y + s * 0.55
            for p, q in ((left, left + 0.8), (right, right - 0.8)):
                tri = [(u(p), y, top - 0.9), (u(q), y, top), (u(p), y, top)]
                m.tris('gr_concrete', tri if (q > p) else [tri[0], tri[2], tri[1]], np.zeros((3, 2)), wall)
            m.wall('gr_concrete', (u(left), y), (u(left), deep), 0, top, colour='#a8694a', grade=(0.5, 0.8))
            m.wall('gr_concrete', (u(right), deep), (u(right), y), 0, top, colour='#a8694a', grade=(0.5, 0.8))
            kind = r.integers(3)
            green = ('#3f6f60', '#2f5f73', '#8a4636')[int(r.integers(3))]
            if kind < 2:                                # a rolling shutter, or two doors
                for j in range(2):
                    p, q = left + j * (right - left) / 2, left + (j + 1) * (right - left) / 2
                    card(m, KIT, 'dumpster' if kind else 'slats', [(u(p), deep, 0), (u(q), deep, 0), (u(q), deep, top), (u(p), deep, top)],
                         (0.6, 0.6, 0.9, 0.9), green if kind else '#cfe0d4', SOLID)
            else:                                       # shop windows
                for j in range(4):
                    p, q = left + j * (right - left) / 4, left + (j + 1) * (right - left) / 4
                    card(m, KIT, 'pane', [(u(p + .05), deep, 0.7), (u(q - .05), deep, 0.7), (u(q - .05), deep, 3.0), (u(p + .05), deep, 3.0)], 0.55, role=SOLID)
                m.wall('gr_concrete', (u(left), deep + s * 0.03), (u(right), deep + s * 0.03), 0, top, colour='#4d3a30')
            if k % 2 == 0 and s > 0:                    # awnings on the water side
                stripes = 8
                for j in range(stripes):
                    p, q = left + j * (right - left) / stripes, left + (j + 1) * (right - left) / stripes
                    c = '#f6efe0' if j % 2 else ('#c8503c', '#3f8a8c', '#e0a83c')[k // 2 % 3]
                    e = [(p + k * step, -2.0, 2.75), (q + k * step, -2.0, 2.75), (q + k * step, -0.02, 3.7), (p + k * step, -0.02, 3.7)]
                    card(m, KIT, 'paint', e, 1.0, c)
                    card(m, KIT, 'paint', [e[1], e[0], e[3], e[2]], 0.5, c)
                    card(m, KIT, 'paint', [(e[0][0], -2.0, 2.45), (e[1][0], -2.0, 2.45), e[1], e[0]], 0.92, c)
    for x, a, b in ((0, d, 0), (w, 0, d)):              # the gables
        mid = d / 2
        m.wall('gr_concrete', (x, a), (x, b), 0, h, colour=wall, grade=(0.62, 1.0))
        m.tris('gr_concrete', [(x, a, h), (x, b, h), (x, mid, h + 3.6)], [(0, 0), (d / 10, 0), (d / 20, -0.36)], wall)
        for z in (1.6, 4.6):
            s = 1 if x else -1
            for q in (4.0, d / 2, d - 4.0):
                e = [(x + 0.04 * s, q - 1.0 * s, z), (x + 0.04 * s, q + 1.0 * s, z), (x + 0.04 * s, q + 1.0 * s, z + 1.7), (x + 0.04 * s, q - 1.0 * s, z + 1.7)]
                card(m, KIT, 'pane', e, 0.6)
    for y, s in ((-0.25, 1), (d + 0.25, -1)):           # cornice and roof
        m.box('gr_concrete', (w / 2, y + 0.1 * s, h - 0.35), (w + 0.7, 0.5, 0.35), colour='#efe3c8', role=NOCOL)
        for k in range(22):
            a, b = w * k / 22, w * (k + 1) / 22
            low, high = (y - 0.4 * s, h - 0.02), (d / 2, h + 3.75)
            e = [(a, *low), (b, *low), (b, *high), (a, *high)] if s > 0 else [(b, *low), (a, *low), (a, *high), (b, *high)]
            card(m, KIT, 'dumpster', e, (0.75, 0.75, 1, 1), '#8fa39a' if k % 5 else '#a3a08c', SOLID)
    m.box('gr_concrete', (w / 2, d / 2, h + 3.4), (w * 0.8, 3.0, 1.5), colour='#e8dcc4', role=NOCOL)
    for s in (-1, 1):
        for k in range(16):
            p, q = w / 2 - w * 0.4 + w * 0.8 * (k + 0.1) / 16, w / 2 - w * 0.4 + w * 0.8 * (k + 0.9) / 16
            e = [(p, d / 2 + 1.53 * s, h + 3.95), (q, d / 2 + 1.53 * s, h + 3.95), (q, d / 2 + 1.53 * s, h + 4.75), (p, d / 2 + 1.53 * s, h + 4.75)]
            card(m, KIT, 'pane', e if s < 0 else [e[1], e[0], e[3], e[2]], 0.9)
    m.box('gr_concrete', (w / 2, d / 2, h + 4.9), (w * 0.8 + 0.8, 3.9, 0.18), colour='#7f938a', role=NOCOL)
    name_board(m, 0, (w / 2 - 7.5, -0.42), (w / 2 + 7.5, -0.42), h - 0.2, 2.4)
    name_board(m, 0, (w / 2 + 6, d + 0.42), (w / 2 - 6, d + 0.42), h - 0.2, 1.9)
    return m


def gateway(k, half, h=5.4, tint='#2b3440'):
    """Two posts and a board over a drive, read from both sides."""
    m = Mesh()
    for x in (-half, half):
        m.box('gr_concrete', (x, 0, -0.5), (0.9, 0.9, 1.3), colour='#d9ccb4')
        block(m, KIT, 'paint', (x, 0, 0.8), (0.32, 0.32, h - 0.6), tint=tint)
        m.box('plain', (x, 0, 0.8), (0.4, 0.4, 3), role=COL, faces='nsew')
    block(m, KIT, 'paint', (0, 0, h - 0.15), (2 * half + 0.8, 0.2, 0.15), tint=tint, faces='nsewtb')
    long = min(half * 0.95, 4.6)
    for s in (-1, 1):
        name_board(m, k, (-long * s, -0.02 * s), (long * s, -0.02 * s), h, 2.0, back=False)
    block(m, KIT, 'paint', (0, 0, h + 2.0), (2 * long + 0.2, 0.3, 0.12), tint=tint, faces='nsewtb')
    return m


def dj_booth():
    """A flatbed stage with speaker stacks, facing +y."""
    m = Mesh()
    m.box('gr_concrete', (0, 0, 0), (7.0, 2.6, 0.8), colour='#8a6a4a', grade=(0.6, 1))
    for x in (-2.8, 2.8):
        for z in (0.8, 1.9):
            block(m, KIT, 'dark', (x, 0.2, z), (1.1, 0.9, 1.05))
            card(m, KIT, 'mesh', [(x + 0.48, 0.66, z + 0.08), (x - 0.48, 0.66, z + 0.08), (x - 0.48, 0.66, z + 0.98), (x + 0.48, 0.66, z + 0.98)], 0.6)
    block(m, KIT, 'paint', (0, 0.5, 0.8), (2.2, 0.7, 1.0), tint='#d9523a')
    name_board(m, 1, (1.1, 0.8), (-1.1, 0.8), 0.95, 0.6, back=False)
    for x in (-0.55, 0.55):
        block(m, KIT, 'dark', (x, 0.45, 1.8), (0.5, 0.45, 0.08))
    for x in (-3.4, 3.4):
        block(m, KIT, 'paint', (x, -1.1, 0.8), (0.1, 0.1, 3.2), tint='#aab0b0', faces='nsew')
        block(m, KIT, 'paint', (x, 1.1, 0.8), (0.1, 0.1, 2.9), tint='#aab0b0', faces='nsew')
    for a, b, tone in (((-3.7, 1.5, 3.65), (3.7, -1.4, 4.1), 1.0), ((3.7, 1.5, 3.63), (-3.7, -1.4, 4.08), 0.5)):
        card(m, KIT, 'paint', [b, (a[0], *b[1:]), a, (b[0], *a[1:])], tone, '#e9e2d2')
    return m


def waterfront(t):
    """South Quay, west of the port: a promenade, food trucks, the lot where
    car clubs meet, boats on the hard and the old customs shed."""
    world, r, group = t.world, t.r, 'Street/South Quay'
    # promenade: rail, palms, lamps, benches that look at the sea
    m = Mesh()
    z = lambda x, y: float(t.ground(x, y))
    for x0, x1 in ((252, 296), (300, 352), (356, 420), (424, 505)):
        s = np.linspace(x0, x1, 5)
        rail(m, [(x, -708.6, z(x, -708.6)) for x in s])
    for y0, y1 in ((-707, -688), (-684, -667)):
        rail(m, [(241.3, y0, z(241.3, y0)), (241.3, y1, z(241.3, y1))])
    for x in (320, 460):
        name_board(m, 15, (x + 1.1, -708.4), (x - 1.1, -708.4), z(x, -708.4) + 0.35, 0.55)
    stand(t, 'st_quay_rail', m, group, 'Quay railing', (380, -708, z(380, -708)))
    for k, x in enumerate(np.arange(247, 512, 9.0)):
        plant(t, 'fan_palm_tall' if k % 4 else 'date_palm', x, -699.6, 0.85, 1.05)
        if k % 2:
            t.put('bench', x + 4.5, -703.2, 0, 1.0, 1.1)
        elif k % 4 == 0:
            lit(t, x + 4.5, -705.8, 90)
        else:
            t.put('globe_lamp', x + 4.5, -705.8, 90, 1.0, 0.5)
        if k % 6 == 3:
            t.put('bin', x + 6.6, -703.2, 0, 1.0, 0.5)
    for boat, x, y, turn in (('sh_boat_yacht', 335, -715.4, 180), ('sh_boat_fisher', 278, -715.4, 0), ('sh_boat_cruiser', 388, -713.8, 0),
                             ('sh_boat_sail', 474, -713.6, 180), ('sh_boat_runabout', 237.6, -690, 90)):
        if boat in world.models:
            world.place(boat, (x, y, 0.0), turn, group)
    # food trucks round their tables
    for n, (truck, x, y, turn) in enumerate((('taco', 259.5, -672, 90), ('burger', 288.5, -664, -90), ('coffee', 259.5, -622, 90),
                                             ('taco', 288.5, -615, -90))):
        put_model(t, f'wo_food_truck_{truck}', x, y, turn, group, r=4.0, light=world.light('#ffdc9a', 1.2, 10, (0, -2, 2.8)) if n < 3 else None)
        side = 1 if turn > 0 else -1
        t.put('menu_board', x + side * 3.0, y - 3.4, turn, 1.0, 0.4)
    for k, (x, y) in enumerate(((267, -676), (272, -669), (279, -674), (266.5, -664), (274, -658), (281, -682), (268, -686), (268, -626), (275, -620), (281, -628), (270, -612), (279, -686), (281, -667), (267.5, -658), (276, -612), (272, -681))):
        if k % 3 == 2:
            t.put('picnic_table', x, y, 30 * k, 1.0, 1.7)
        else:
            put_prop(t, f'sh_table{k % 3}', x, y, 40 * k, 1.0, 1.5)
    for x, y, kind in ((274, -688, 'plane_tree'), (274, -664.5, 'olive_tree'), (263.5, -652, 'plane_tree'), (285, -652, 'plane_tree'),
                       (264, -606, 'olive_tree'), (284, -606, 'olive_tree')):
        seat_tree(t, kind, x, y, 0.85)
    for k, (x, y) in enumerate(((260, -690), (288, -689), (289, -676), (259, -656), (288, -606.5), (274, -634.4))):
        t.put(('stall_green', 'stall_yellow', 'stall_teal', 'stall_red', 'stall_plum', 'stall_yellow')[k], x, y, (180, 180, -90, 90, -90, 180)[k], 1.0, 1.9)
    m = Mesh()
    for y0, y1 in ((-690, -650), (-633, -607)):
        top = [(x, y, z(x, y) + 4.6) for x, y in ((263, y0), (285, y0), (285, y1), (263, y1), (274, (y0 + y1) / 2))]
        for x, y, h in top:
            mast(m, x, y, h - 4.6, 4.7)
            t.mark(x, y, 0.4)
        festoon(m, [*top[:4], top[0]])
        for q in top[:4]:
            festoon(m, [q, top[4]])
    stand(t, 'st_quay_lights', m, group, 'Food court lights', (274, -670, z(274, -670)))
    t.put('bikes', 291, -634.5, 0, 1.0, 1.4)
    # the lot
    k = t.road('Dockside Street')
    gate = (365, t.roads[k]['line'].bounds[1] - 12.5)
    world.model('st_quay_gate', gateway(1, 5.0))
    world.place('st_quay_gate', (*gate, z(*gate)), 0, group, 'South Quay gateway')
    for x in (gate[0] - 5, gate[0] + 5):
        t.mark(x, gate[1], 0.8)
    model = world.model('st_meet_lamp', street_lamp(True, True))
    for n, x in enumerate((322.5, 364, 405.5)):
        lit(t, x, -631.3, 90, model, up=(0, 2.2, 8.5))
    for x, y in ((303.6, -631.3), (424.6, -631.3), (303.6, -690), (424.6, -690)):
        seat_tree(t, 'fan_palm', x, y, 0.9)
    for row, pool, full in zip(ground.MEET_ROWS, (EVERYDAY, EVERYDAY, EVERYDAY + SHOWY, EVERYDAY, SHOWY + EVERYDAY[:8]), (0.45, 0.35, 0.40, 0.35, 0.30)):
        park_row(t, row, pool, full)
    for side in (-1, 1):                                # the show cars stand aslant
        for n in range(11):
            for mid, flip in ((-687.2, 0), (-661.2, 180)):
                x = 364 + side * (19 + 3.4 * n + 1.7 + 0.8)
                if r.random() < 0.62 and t.free(x, mid, 1.2, 1.0):
                    t.put(SHOWY[int(r.integers(len(SHOWY)))], x, mid, -15.9 * side + flip + r.uniform(-2, 2), 1.0, 1.3)
    world.model('st_dj_booth', dj_booth())
    world.place('st_dj_booth', (364, -690.8, z(364, -690.8)), 0, group, 'DJ booth', light=world.light('#ff9fc4', 1.2, 12.0, (0, 2, 4)))
    t.mark(364, -690.8, 4)
    for k, name in enumerate(('coupe_yellow', 'lowrider_wine', 'coupe_red', 'lowrider_teal')):      # the stars of the evening
        a = math.radians(45 + 90 * k)
        t.put(name, 364 + 4.6 * math.cos(a), -674 + 4.6 * math.sin(a), 45 + 90 * k - 90, 1.0, 2.0)
    for k in range(18):
        a = k * math.tau / 18 + 0.17
        put_prop(t, 'wo_tyres', 364 + 14.2 * math.cos(a), -674 + 14.2 * math.sin(a), 50 * k, 1.0, 0.5)
    # boats on the hard
    m = Mesh()
    x0, y0, x1, y1 = ground.YARD.buffer(-0.6).bounds
    gates = [box(462, y1 - 2, 474, y1 + 2)]
    chain_fence(t, m, [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)], 2.2, gates)
    for u in ((455, y1 + 0.1), (481, y1 + 0.1)):
        name_board(m, 8, (u[0] + 3, u[1]), (u[0] - 3, u[1]), z(*u) + 0.9, 1.1)
    stand(t, 'st_boat_yard', m, group, 'Boat yard fence', (469, -673, z(469, -673)))
    for n, (boat, x, y, turn) in enumerate((('sail', 442.5, -675, 90), ('cruiser', 450.5, -676, 90), ('fisher', 461, -678, 90), ('sail', 478, -677, 90),
                                            ('runabout', 487, -671, 80), ('cruiser', 495.5, -677, 90), ('runabout', 487, -684, 95))):
        put_model(t, f'sh_boat_{boat}', x, y, turn, group, 1.45, 3.0)
        put_model(t, f'sh_cradle_0{n % 3 + 1}', x, y, turn, group, 0.02, 1.0)
    for name, x, y, turn in (('wo_box20_blue', 440.5, -659, 0), ('wo_pallets', 446, -663, 20), ('wo_drum_rust', 447.6, -659, 0),
                             ('wo_drum_blue', 448.4, -659.4, 0), ('wo_crates', 498, -656.5, 90), ('wo_pallets', 494, -658, 70)):
        put_prop(t, name, x, y, turn, 1.0, 1.4)
    # a bar made of containers
    for name, x, y, turn, up in (('wo_box40_navy', 468, -625, 0, 0), ('wo_box40_orange', 474, -615.5, 90, 0), ('wo_box20_grey', 463, -625, 0, 2.6)):
        put_prop(t, name, x, y, turn, 1.0, 3.0, -up)
    m = Mesh()
    base = z(462, -616)
    m.box('gr_concrete', (461, -616, base - 0.6), (18, 12, 0.85), colour='#b98d64', grade=(0.6, 1))
    name_board(m, 3, (464.4, -623.6), (471.6, -623.6), z(468, -625) + 1.4, 1.1)
    top = [(x, y, base + 4.2) for x, y in ((453, -621), (469, -621), (469, -611), (453, -611))]
    for x, y, h in top:
        mast(m, x, y, base + 0.2, 4.0)
    festoon(m, [*top, top[0]])
    festoon(m, [top[0], top[2]])
    festoon(m, [top[1], top[3]])
    stand(t, 'st_quay_bar', m, group, 'Low Tide deck', (461, -616, base), world.light('#ffdc9a', 1.2, 12.0, (0, 0, 3.6)))
    for k, (x, y) in enumerate(((456, -618.5), (461, -615), (465.5, -613.5), (456, -613))):
        put_prop(t, f'sh_table{k % 3}', x, y, 33 * k, 1.0, 1.5, z(x, y) - base - 0.25)
    # the customs shed and the greens round it
    x0, y0 = ground.MARKET_HALL.bounds[:2]
    c = ground.MARKET_HALL.centroid
    world.model('st_market_hall', market_hall())
    world.place('st_market_hall', (x0, y0, max(z(x0, y0), z(c.x, c.y))), 0, group, 'South Quay Market')
    world.footprints.append((ground.MARKET_HALL, '#c98a68'))
    t.houses.append(ground.MARKET_HALL)
    t.house_tree = shapely.STRtree(t.houses)
    for k, x in enumerate((396, 416, 452, 478)):
        t.put(('stall_yellow', 'stall_green', 'stall_red', 'stall_teal')[k], x, -582.6, 0, 1.0, 1.8)
    hedge_row(t, (247, -554.2), (354, -554.2), [box(296, -560, 304, -550)])
    for k, (x, y) in enumerate(((262, -584), (276, -568), (292, -588), (316, -564), (330, -586), (344, -570))):
        plant(t, ('fig_tree', 'pine_tree', 'gum_tree', 'fig_tree', 'pine_tree', 'date_palm')[k], x, y, 1.0, 1.25)
        t.put('picnic_table', x + 5, y - 3.0, 47 * k, 1.0, 1.6)
        for j in range(5):
            a = j * 1.3 + k
            t.put(('oleander', 'bush', 'grass', 'flowers_red', 'agave')[j], x - 4 - 2.4 * math.cos(a), y + 2.5 * math.sin(a), 60 * j, 1.0, 0.8)
    for x in np.arange(250, 352, 12):
        t.put('bench', x, -599.6, 180, 1.0, 1.0)
        plant(t, 'fan_palm', x + 6, -600.2, 0.85, 1.0, room=0.5)
    for x in np.arange(378, 502, 9.5):
        plant(t, 'olive_tree', x, -592, 0.9, 1.1)


# --- Below the freeway ---

def parking(t):
    """Commerce Parking: a paid lot with a booth, half full."""
    group = 'Street/Commerce Parking'
    x0, y0, x1, y1 = ground.PARKING.bounds
    for row, full in zip(ground.PARKING_ROWS, (0.55, 0.45, 0.6, 0.5, 0.35, 0.3, 0.22)):
        park_row(t, row, EVERYDAY, full)
    m = Mesh()
    gate = box(13, y1 - 3, 29, y1 + 3)
    chain_fence(t, m, [(x0, y0 + 1), (x0, y1), (x1, y1), (x1, y0 + 1)], 1.6, [gate])
    z = float(t.ground(21, y1))
    m.box('gr_concrete', (21, y1 - 4, z - 0.3), (1.8, 5.0, 0.45), colour='#d9c25a', grade=(0.7, 1))      # the island
    block(m, KIT, 'paint', (21, y1 - 4.4, z + 0.15), (1.5, 1.9, 1.0), tint='#e8e2d2')
    block(m, KIT, 'pane', (21, y1 - 4.4, z + 1.15), (1.46, 1.86, 1.05), faces='nsew', tone=(0.8, 0.9))
    block(m, KIT, 'paint', (21, y1 - 4.4, z + 2.2), (2.1, 2.5, 0.16), tint='#24508a', faces='nsewtb')
    m.box('plain', (21, y1 - 4.4, z), (1.5, 1.9, 2.3), role=COL, faces='nsew')
    name_board(m, 6, (21.9, y1 - 3.42), (20.1, y1 - 3.42), z + 0.45, 0.45, back=False)
    for x, up in ((19.6, 1.2), (22.4, 1.2)):              # barrier arms, one of them open
        s = -1 if x < 21 else 1
        end = (x + s * 3.6, y1 - 2, z + 1.0) if s > 0 else (x - 1.1, y1 - 2, z + 4.3)
        pole(m, [(x, y1 - 2, z), (x, y1 - 2, z + 1.1)], 0.09, 5, '#d9b32c', 'paint')
        pole(m, [(x, y1 - 2, z + 1.0), end], 0.045, 4, '#e8e4da', 'paint')
    stand(t, 'st_parking', m, group, 'Booth and fence', (21, y1 - 4, z))
    gate_m = gateway(5, 7.4, 4.6, '#24508a')
    t.world.model('st_parking_gate', gate_m)
    t.world.place('st_parking_gate', (21, y1 + 0.6, z), 0, group, 'Commerce Parking sign')
    t.mark(21, y1 - 4, 2)
    for row, full in zip(ground.RIDE_ROWS, (0.42, 0.3)):    # the free lot south of the depot
        park_row(t, row, EVERYDAY, full)
    for model, x, turn in (('wo_trailer_blue', 412, 90), ('wo_lorry_cab', 477, 90)):
        put_model(t, model, x, -262, turn, 'Street/Depot', r=3)
    for k, x in enumerate((-8, 49)):
        t.put('street_lamp_double', x, -219.5, 90, 0.85, 0.6)
    for x, y in ((-33.5, -219.5), (17.2, -219.5), (25, -219.5), (73.5, -219.5)):
        seat_tree(t, 'plane_tree', x, y, 0.8)
    hedge_row(t, (x0 + 1, y1 + 1.4), (x1 - 1, y1 + 1.4), [gate])


def quarter(m, a, b, h, z, colour='#cfc6b6', run=None):
    """A quarter pipe from a to b (x, y), rising to the right of the way."""
    a, b = np.array(a, float), np.array(b, float)
    t = (b - a) / np.linalg.norm(b - a)
    out = np.array([t[1], -t[0]])
    run = run or h * 1.25
    q = np.linspace(0, 1, 7)
    d, up = run * q, h * (1 - np.sqrt(np.maximum(0, 1 - q ** 2)))
    d, up = np.r_[d, run + 1.6], np.r_[up, h]
    at = lambda p, k: (*(p + out * d[k]), z + up[k] + 0.01)
    long = np.linalg.norm(b - a)
    for k in range(len(d) - 1):
        m.quad('gr_concrete', at(b, k), at(a, k), at(a, k + 1), at(b, k + 1), (0, d[k] / 10, long / 10, d[k + 1] / 10), rgb(colour) * (0.86 + 0.14 * k / 6))
    back = run + 1.6
    m.wall('gr_concrete', b + out * back, a + out * back, z - 0.4, z + h, colour='#a89f90', grade=(0.6, 1))
    for p, flip in ((a, 1), (b, -1)):
        for k in range(len(d) - 1):
            e = [(*(p + out * d[k]), z - 0.3), (*(p + out * d[k + 1]), z - 0.3), at(p, k + 1), at(p, k)]
            m.quad('gr_concrete', *(e if flip > 0 else [e[1], e[0], e[3], e[2]]), colour='#b3aa9a')
    edge = [(*(p + out * run), z + h + 0.03) for p in (a, b)]
    pole(m, edge, 0.05, 5, '#d8b04a', 'paint')


def tagged(m, a, b, z, h, first, colour='#bdb3a2'):
    """A free-standing wall painted on both sides."""
    a, b = np.array(a, float), np.array(b, float)
    long = np.linalg.norm(b - a)
    t = (b - a) / long
    turn = math.degrees(math.atan2(t[1], t[0]))
    m.box('gr_concrete', (*((a + b) / 2), z - 0.4), (long, 0.3, h + 0.4), turn, colour, faces='nsewt', grade=(0.6, 1))
    out = np.array([t[1], -t[0]]) * 0.175
    n = max(1, int(long / 5.6))
    for k in range(n):
        for s in (1, -1):
            mid = a + (b - a) * (k + 0.5) / n + out * s
            w = min(long / n * 0.92, h * 2.4) / 2
            m.quad('gr_signs', (*(mid - t * w * s), z + 0.25), (*(mid + t * w * s), z + 0.25), (*(mid + t * w * s), z + h - 0.25),
                   (*(mid - t * w * s), z + h - 0.25), ground.tag_uv((first + 3 * k + (s < 0)) % 8), role=NOCOL)


def skate_park(t):
    """The Underdeck: quarter pipes, a fun box and ledges below the freeway,
    with painted walls."""
    m = Mesh()
    z = float(t.ground(160, -240))
    x0, y0, x1, y1 = ground.UNDERDECK.bounds
    # the painted floor: big flat shapes that run across the whole park
    floor = ground.UNDERDECK.buffer(-1.2)
    disc = lambda x, y, q: Point(x, y).buffer(q, quad_segs=10)
    left = floor
    for shape, colour in ((disc(154, -242, 7), '#f0dcab'), (disc(154, -242, 11).difference(disc(154, -242, 9.6)), '#f6ead0'),
                          (disc(196, -262, 13), '#ecb8a0'), (disc(196, -262, 19).difference(disc(196, -262, 15)), '#f0dcab'),
                          (disc(118, -236, 15), '#a3c6c4'), (disc(118, -236, 21).difference(disc(118, -236, 17.5)), '#f6ead0'),
                          (shapely.Polygon([(100, -284), (150, -284), (219, -215), (219, -196), (207, -196)]), '#bccfc6'),
                          (shapely.Polygon([(100, -262), (128, -284), (219, -238), (219, -226)]), '#e2c0ae')):
        m.poly('gr_concrete', shape.intersection(left), z + 0.022, colour, NOCOL, cell=12, tint=lambda x, y: ground.dirtied(x, y, 84, 0.25))
        left = left.difference(shape)
    quarter(m, (x1 - 6, y0 + 14), (x1 - 6, y0 + 44), 2.0, z)
    quarter(m, (150, -271.5), (168, -271.5), 1.6, z, '#9fb8b4')
    quarter(m, (x0 + 6, y0 + 40), (x0 + 6, y0 + 14), 1.5, z, '#c9a48c')
    quarter(m, (150, -210), (128, -210), 1.2, z, '#a9bcc0')
    # the fun box: up, a table, down, with a ledge and a rail
    for a, b, za, zb in ((146, 150.5, 0, 1.0), (150.5, 158, 1.0, 1.0), (158, 162.5, 1.0, 0)):
        m.quad('gr_concrete', (a, -246, z + za), (b, -246, z + zb), (b, -238, z + zb), (a, -238, z + za), (0, 0, 0.5, 0.8), '#d9b48c')
        for y, s in ((-246, 1), (-238, -1)):
            e = [(a, y, z - 0.2), (b, y, z - 0.2), (b, y, z + zb), (a, y, z + za)]
            m.quad('gr_concrete', *(e if s > 0 else [e[1], e[0], e[3], e[2]]), colour='#a88a6c')
    m.box('gr_concrete', (154.2, -242, z + 1.0), (7.4, 0.6, 0.45), colour='#e4572e', grade=(0.8, 1))
    for x, y, w, h, c in ((184, -244, 7, 0.9, '#8fa9a6'), (128, -246, 6, 0.7, '#e0a07c')):        # pyramids
        low = [(x - w / 2, y - w / 2, z), (x + w / 2, y - w / 2, z), (x + w / 2, y + w / 2, z), (x - w / 2, y + w / 2, z)]
        high = [(x + (p[0] - x) * 0.3, y + (p[1] - y) * 0.3, z + h) for p in low]
        for k in range(4):
            j = (k + 1) % 4
            m.quad('gr_concrete', low[k], low[j], high[j], high[k], colour=rgb(c) * (0.8, 0.95, 1.0, 0.7)[k])
        m.quad('gr_concrete', *high, colour=c)
    for x, y, long, turn, c in ((180, -232, 7, 0, '#8fa9a6'), (204, -240, 8, 90, '#f6ead0'), (150, -262, 10, 0, '#e4572e'), (132, -228, 6, 90, '#d9b04a'), (190, -254, 9, 12, '#c98a6a'), (124, -256, 6, -20, '#8fa9a6')):
        m.box('gr_concrete', (x, y, z - 0.1), (long, 0.7, 0.52), turn, c, grade=(0.75, 1))
    for a, b in (((172, -222), (180, -222)), ((140, -258), (148, -258))):
        for p in (a, b):
            pole(m, [(*p, z), (*p, z + 0.45)], 0.04, 4, '#d8b04a', 'paint')
        pole(m, [(*a, z + 0.45), (*b, z + 0.45)], 0.04, 6, '#d8b04a', 'paint')
    m.box('gr_concrete', (176, -206, z - 0.2), (14, 1.2, 0.65), colour='#d9ccb4', grade=(0.7, 1))        # steps to sit on
    m.box('gr_concrete', (176, -204.8, z - 0.2), (14, 1.2, 1.1), colour='#d9ccb4', grade=(0.7, 1))
    tagged(m, (104, -276), (126, -276), z, 3.2, 0)
    tagged(m, (136, -276.5), (164, -276.5), z, 3.4, 2)
    tagged(m, (176, -276), (200, -276), z, 3.0, 5)
    tagged(m, (104, -203), (122, -203), z, 2.6, 4)
    chain_fence(t, m, [(186, -199), (218, -199), (218, -226)], 2.6)
    name_board(m, 4, (217, -198.8), (206, -198.8), z + 0.5, 1.8)
    stand(t, 'st_underdeck', m, 'Street/The Underdeck', 'Skate park', (160, -240, z), t.world.light('#ffe0b8', 1.2, 12.0, (0, -10, 7)))
    t.mark(154, -242, 8)
    for x, y, a in ((140, -203.5, 180), (150, -203.5, 180), (163, -203.5, 180), (170, -270, 0), (130, -270, 0)):
        t.put('bench', x, y, a, 1.0, 1.1)
    for x, y in ((134.5, -203.5), (174, -270)):
        t.put('bin', x, y, 0, 1.0, 0.5)
    t.put('bikes', 196, -204, 90, 1.0, 1.4)
    for x in (130, 146, 160):
        seat_tree(t, 'plane_tree', x, -199.5, 0.8)
    put_model(t, 'wo_food_truck_burger', 206, -212, -90, 'Street/The Underdeck', r=4)


def garden(t):
    """The Overpass Garden: raised beds, fruit trees and a shed."""
    r = t.r
    x0, y0, x1, y1 = ground.GARDEN.bounds
    paths = [box(x0, -227, x1, -221), box(296, y0, 304, y1 + 2)]
    m = Mesh()
    z = float(t.ground(350, -245))
    m.box('gr_concrete', (351, -244, z - 0.3), (6, 4, 2.7), colour='#7f9b6a', grade=(0.6, 1))
    for s in (-1, 1):
        for k in range(4):
            a, b = 347.7 + 1.65 * k, 347.7 + 1.65 * (k + 1)
            e = [(a, -244 - 2.4 * s, z + 2.3), (b, -244 - 2.4 * s, z + 2.3), (b, -244, z + 3.6), (a, -244, z + 3.6)]
            card(m, KIT, 'dumpster', e if s > 0 else [e[1], e[0], e[3], e[2]], 0.95, '#b5b0a2')
    for x, s in ((348, -1), (354, 1)):
        e = [(x, -244 - 2 * s, z + 2.4), (x, -244 + 2 * s, z + 2.4), (x, -244, z + 3.5)]
        m.tris('gr_concrete', e, np.zeros((3, 2)), '#7f9b6a')
    card(m, KIT, 'slats', [(351.5, -241.97, z), (350.3, -241.97, z), (350.3, -241.97, z + 2.1), (351.5, -241.97, z + 2.1)], 0.9, '#f3e0b8')
    for k in range(5):                                  # an arbour over the crossing
        x = 296.5 + 1.75 * k
        for y in (-227.6, -220.4):
            if k in (0, 4):
                block(m, KIT, 'timber', (x, y, z - 0.2), (0.14, 0.14, 2.9), tint='#f2dfc2')
                m.box('plain', (x, y, z), (0.14, 0.14, 2.5), role=COL, faces='nsew')
        block(m, KIT, 'timber', (x, -224, z + 2.75), (0.1, 8.2, 0.16), tint='#f2dfc2', faces='nsewtb')
    for y in (-227.6, -220.4):
        block(m, KIT, 'timber', (300, y, z + 2.6), (8.2, 0.1, 0.16), tint='#f2dfc2', faces='nsewtb')
    name_board(m, 7, (303.6, y1 + 0.6), (296.4, y1 + 0.6), z + 2.5, 1.1)
    for x in (296.2, 303.8):
        block(m, KIT, 'timber', (x, y1 + 0.6, z - 0.2), (0.16, 0.16, 3.9), tint='#e6d2b2')
    stand(t, 'st_garden', m, 'Street/Overpass Garden', 'Shed and arbour', (300, -224, z))
    t.mark(351, -244, 4)
    for i, x in enumerate((251, 257.5, 264, 270.5, 277, 283.5, 290, 310, 316.5, 323, 329.5, 336)):
        for j, y in enumerate((-243, -234, -213, -205)):
            if r.random() < 0.18 or not t.free(x, y, 1.8, overhead=False):
                continue
            t.put('raised_bed', x, y, 90 if j % 2 else 0, 1.0, 1.9)
            crop = ('flowers_red', 'grass', 'bush', 'flowers_pink', 'agave', 'straw')[int(r.integers(6))]
            for s in (-1.3, 0, 1.3):
                dx, dy = (0, s) if j % 2 else (s, 0)
                t.waiting.append((crop, x + dx, y + dy, r.uniform(0, 360), 0.78, -0.30))
    for x, y in ((246, -247), (246, -216), (293.5, -231), (307, -216), (343, -232), (355, -217), (343, -206), (355, -203), (293, -202)):
        plant(t, 'olive_tree', x, y, 0.7, 0.95, overhead=False)
    hedge_row(t, (x0 + 0.6, y1 + 0.5), (x1 - 0.6, y1 + 0.5), paths)
    for x, y in ((312, -224), (330, -224.6), (270, -223.6)):
        t.put('picnic_table', x, y, 5, 1.0, 1.6)


def depot(t):
    """A haulier's yard round the foot of the freeway ramp."""
    m = Mesh()
    x0, y0, x1, y1 = ground.DEPOT.bounds
    chain_fence(t, m, [(x0, y0), (x0, y1), (x1 - 34, y1)], 2.4, [box(400, y1 - 2, 414, y1 + 2)])
    stand(t, 'st_depot', m, 'Street/Depot', 'Depot fence', (420, -210, float(t.ground(420, -210))))
    colours = ('red', 'blue', 'green', 'orange', 'grey', 'navy', 'cream', 'brown')
    for k, (x, y, turn, up) in enumerate(((388, -240, 90, 0), (391, -240, 90, 0), (388, -240, 90, 2.6), (394.2, -240, 90, 0), (391.2, -240, 90, 2.6),
                                          (438, -247, 0, 0), (452, -247, 0, 0), (445, -247, 0, 2.6), (468, -247, 0, 0), (484, -247, 0, 0), (484, -247, 0, 2.6))):
        put_prop(t, f'wo_box40_{colours[(k * 3) % 8]}', x, y, turn, 1.0, 1.6, -up)
    for model, x, y, turn in (('wo_trailer_red', 431, -207, 0), ('wo_trailer_blue', 436, -207, 0), ('wo_lorry_cab', 424, -209, 8), ('wo_forklift', 403, -236, 40)):
        put_model(t, model, x, y, turn, 'Street/Depot', r=2.5)
    for name, x, y in (('wo_pallets', 400, -246), ('wo_pallets', 402, -245), ('wo_crates', 386, -204), ('wo_tyres', 390, -202.5), ('wo_tyres', 391, -202.8),
                       ('wo_drum_rust', 393, -202.6), ('wo_skip_yellow', 446, -203), ('wo_jersey', 418, -199.8), ('wo_jersey', 421.4, -199.8)):
        if t.free(x, y, 0.5, overhead=False):
            put_prop(t, name, x, y, t.r.uniform(-20, 20), 1.0, 1.0)


def overpass_park(t):
    """The green strip where the freeway bends through Midtown: a winding path,
    groves, tables and a ball court."""
    r = t.r
    group = 'Street/Overpass Strip'
    walk = LineString(plan.curve([tuple(map(float, q)) for q in ground.OVERPASS_WALK], 4.0))
    x0, y0, x1, y1 = ground.COURT.bounds
    y = (y0 + y1) / 2
    m = Mesh()
    z = float(t.ground((x0 + x1) / 2, y))
    for x, d in ((x0 + 0.2, 1), (x1 - 0.2, -1)):            # two hoops
        pole(m, [(x, y, z), (x, y, z + 3.0), (x + d * 1.0, y, z + 3.5)], 0.07, 6, '#3f5f6a')
        block(m, KIT, 'paint', (x + d * 1.05, y, z + 2.95), (0.05, 1.8, 1.05), tint='#f1efe8', faces='nsewtb')
        for a, b in (((-0.3, 3.1), (0.3, 3.1)), ((-0.3, 3.5), (0.3, 3.5))):
            pole(m, [(x + d * 1.09, y + a[0], z + a[1]), (x + d * 1.09, y + b[0], z + b[1])], 0.02, 3, '#d9523a', 'paint')
        ring = [(x + d * 1.35 + 0.23 * math.cos(a), y + 0.23 * math.sin(a), z + 3.05) for a in np.linspace(0, math.tau, 9)]
        pole(m, ring, 0.018, 3, '#e8632f', 'paint')
        m.box('plain', (x, y, z), (0.2, 0.2, 3), role=COL, faces='nsew')
    chain_fence(t, m, [(x0, y0 - 0.4), (x1, y0 - 0.4)], 3.0)
    tagged(m, (x1 + 3, y0 + 1), (x1 + 3, y1 - 1), z, 2.8, 1)
    stand(t, 'st_ball_court', m, group, 'Ball court', ((x0 + x1) / 2, y, z))
    t.mark((x0 + x1) / 2 - 7, y, 7.5)
    t.mark((x0 + x1) / 2 + 7, y, 7.5)
    for x in (x0 + 6, x0 + 14, x0 + 22):
        t.put('bench', x, y1 + 1.0, 0, 1.0, 1.0)
    for n, s in enumerate(np.arange(8, walk.length - 4, 13)):
        a, b = walk.interpolate(s - 1), walk.interpolate(s + 1)
        u = np.array([b.x - a.x, b.y - a.y]) / 2
        side = 1 if n % 2 else -1
        x, y = np.array([(a.x + b.x) / 2, (a.y + b.y) / 2]) + np.array([-u[1], u[0]]) * side * 2.6
        name = ('globe_lamp', 'bench', 'bench', 'bin')[n % 4]
        if t.free(x, y, 0.9):
            t.put(name, x, y, math.degrees(math.atan2(u[1], u[0])) + (0 if side > 0 else 180), 1.0, 0.9)
    for k, (x, y) in enumerate(((-318, -224), (-318, -262), (-276, -236), (-258, -286), (-190, -230), (-168, -290), (-150, -226), (-112, -262), (-100, -293))):
        t.put('picnic_table', x, y, 40 * k, 1.0, 1.7)
        t.put('picnic_table', x + 3.4, y + 2.0, 55 * k, 1.0, 1.7)
    kinds = ('fig_tree', 'plane_tree', 'jacaranda_tree', 'pine_tree', 'gum_tree', 'fan_palm')
    low = ('bush', 'oleander', 'grass', 'agave', 'flowers_pink', 'flowers_red')
    bx0, by0, bx1, by1 = ground.OVERPASS.bounds
    for k in range(330):
        x, y = r.uniform(bx0 + 2, bx1 - 2), r.uniform(by0 + 2, by1 - 2)
        if not ground.OVERPASS.contains(Point(x, y)) or walk.distance(Point(x, y)) < 3.4 or ground.COURT.distance(Point(x, y)) < 2.5:
            continue
        if k % 3 == 0:
            plant(t, kinds[int(r.integers(6))], x, y, 0.9, 1.25)
        elif t.free(x, y, 1.2):                         # low plants also grow in the shade of the deck's edge
            t.put(low[int(r.integers(6))], x, y, r.uniform(0, 360), r.uniform(0.9, 1.4), 1.2)


def pillar_row(t):
    """Pillar Row: food stalls and long tables between the tiled columns of the
    freeway, under strings of bulbs. It is open when everything else is shut."""
    r, group = t.r, 'Street/Pillar Row'
    x0, y0, x1, y1 = ground.PILLAR_ROW.bounds
    m = Mesh()
    z = float(t.ground(300, -262))
    # rugs of colour on the floor, one to a bay
    for k, colour in enumerate(('#d8b49c', '#a9c2bd', '#e3d1a6')):
        x = 261 + 36 * k
        ring = box(x - 13, -266.5, x + 13, -257.5)
        m.poly('gr_concrete', ring.difference(ring.buffer(-0.5, join_style='mitre')), z + 0.03, '#f3e6c8', NOCOL)
        m.poly('gr_concrete', ring.buffer(-0.5, join_style='mitre'), z + 0.03, colour, NOCOL, cell=6, tint=lambda x, y: ground.dirtied(x, y, 91, 0.4))
    for side in (-1, 1):                                    # bulbs from column to column and across
        festoon(m, [(x, -262 + side * 6, z + 4.6) for x in (243, 279, 315, 351)], 0.03, 1.8)
    for x in np.arange(249, 350, 12.0):
        festoon(m, [(x, -268, z + 4.2), (x, -256, z + 4.2)], 0.05, 1.6)
    # a long bar with stools and a roof of corrugated iron
    for x, k in ((261, 3), (333, 2)):
        m.box('gr_concrete', (x, -271.2, z), (9.0, 1.0, 1.05), colour='#7a4632', grade=(0.6, 1))
        block(m, KIT, 'timber', (x, -271.0, z + 1.05), (9.4, 1.5, 0.08), tint='#f2dfc2', faces='nsewtb')
        for n in range(7):
            sx = x - 3.9 + 1.3 * n
            pole(m, [(sx, -269.6, z), (sx, -269.6, z + 0.72)], 0.03, 4)
            spin(m, [(0.2, z + 0.70), (0.2, z + 0.78), (0.0, z + 0.79)], 8, ('#d9803f', '#2f7f7c', '#e0ab3c')[n % 3], at=(sx, -269.6))
        for s in (-4.6, 4.6):
            for dy in (-272.6, -270.0):
                block(m, KIT, 'timber', (x + s, dy, z), (0.12, 0.12, 3.1), tint='#e6d2b2')
        for a, b, tone in (((x - 5, -269.4, z + 2.95), (x + 5, -273.2, z + 3.45), 1.0), ((x + 5, -269.4, z + 2.93), (x - 5, -273.2, z + 3.43), 0.5)):
            card(m, KIT, 'dumpster', [a, (b[0], *a[1:]), b, (a[0], *b[1:])], tone, '#b9653f')
        name_board(m, k, (x + 3.6, -269.35), (x - 3.6, -269.35), z + 2.98, 0.95, back=False)
        block(m, KIT, 'paint', (x, -272.8, z + 1.15), (7.6, 0.25, 0.06), tint='#6a5a48', faces='nsewtb')
        for n in range(22):                                 # bottles on the shelf
            block(m, KIT, 'paint', (x - 3.6 + 0.34 * n, -272.8, z + 1.21), (0.09, 0.09, 0.2 + 0.12 * float(r.random())), 20 * n, ('#3f7f5a', '#b5542f', '#d9c27a', '#4d7f91')[n % 4])
    stand(t, 'st_pillar_row', m, group, 'Bars, bulbs and floor', (300, -262, z), t.world.light('#ffc878', 1.2, 12.0, (0, 0, 4)))
    for x in (261, 333):
        t.mark(x - 2.5, -271, 2.6)
        t.mark(x + 2.5, -271, 2.6)
    for x in (264, 336):                                    # two more lights, over the tables
        t.world.model(f'st_row_lantern_{x}', Mesh().add(lantern()))
        t.world.place(f'st_row_lantern_{x}', (x, -262, z + 3.2), 0, group, 'Paper lantern', light=t.world.light('#ff9a5a', 1.0, 12.0, (0, 0, 0)))
    for k, (x, y) in enumerate(((251, -260), (255, -264.6), (263, -260), (268, -264.4), (290, -259.6), (296, -264.6), (304, -260), (309, -264.6), (327, -259.6), (331, -264.4), (339, -260), (343, -264.8))):
        t.put('picnic_table', x, y, 90 * (k % 3 == 0) + r.uniform(-6, 6), 1.0, 1.6)
    kinds = ('stall_red', 'stall_yellow', 'stall_teal', 'stall_plum', 'stall_green')
    for k, x in enumerate((248, 254, 285, 290.5, 296, 301.5, 307, 321, 327, 333, 355)):
        if t.free(x, -253, 1.4, overhead=False):
            t.put(kinds[k % 5], x, -253, r.uniform(-3, 3), 1.0, 1.7)
            t.put('menu_board', x + 1.9, -254.9, r.uniform(-20, 20), 1.0, 0.4)
    put_model(t, 'wo_food_truck_taco', 270, -253, 0, group, r=4)
    put_model(t, 'wo_food_truck_coffee', 345, -253, 0, group, r=4)
    for x, y in ((246.5, -256), (283, -268.5), (311, -269), (354, -268)):
        t.put('bin', x, y, 0, 1.0, 0.5)
    for x, turn in ((x0 - 0.2, 90), (x1 + 0.2, 90)):        # a board over each end, on the pavement side
        name = f'st_row_gate_{int(x)}'
        t.world.model(name, gateway(16, 5.2, 4.4, '#a93f3a'))
        t.world.place(name, (x, -262, z), turn, group, 'Pillar Row sign')
    for x in np.arange(247, 357, 7.4):                      # the green strip between the market and the alley
        kind = ('jacaranda_tree', 'oleander', 'olive_tree', 'bush')[int(x) % 4]
        if kind.endswith('tree'):
            plant(t, kind, x, -280, 0.75, 0.95)
        elif t.free(x, -280, 1.2):
            t.put(kind, x, -280, 40 * x, 1.3, 1.2)
        if t.free(x + 3, -276, 0.9, overhead=False):
            t.put(('flowers_pink', 'agave', 'grass', 'flowers_red')[int(x) % 4], x + 3, -276, 50 * x, 1.1, 0.9)
    hedge_row(t, (x0 + 1, -284.8), (x1 - 1, -284.8), [box(296, -290, 304, -270)])


def lantern():
    """A big paper lantern."""
    m = Mesh()
    spin(m, [(0.12, -0.55), (0.42, -0.35), (0.55, 0.0), (0.42, 0.35), (0.12, 0.55)], 10, '#ff9d5c', 'glow')
    pole(m, [(0, 0, 0.5), (0, 0, 2.6)], 0.015, 3)
    return m


# Letters as strokes on a 1 x 1.6 grid, for signs one can walk round.
STROKES = {
    'P': [[(0, 0), (0, 1.6), (0.75, 1.6), (1, 1.4), (1, 0.95), (0.75, 0.72), (0, 0.72)]],
    'O': [[(0.25, 0), (0, 0.25), (0, 1.35), (0.25, 1.6), (0.75, 1.6), (1, 1.35), (1, 0.25), (0.75, 0), (0.25, 0)]],
    'R': [[(0, 0), (0, 1.6), (0.75, 1.6), (1, 1.4), (1, 0.95), (0.75, 0.72), (0, 0.72)], [(0.5, 0.72), (1, 0)]],
    'T': [[(0, 1.6), (1, 1.6)], [(0.5, 1.6), (0.5, 0)]],
    'M': [[(0, 0), (0, 1.6), (0.55, 0.7), (1.1, 1.6), (1.1, 0)]],
    'E': [[(1, 0), (0, 0), (0, 1.6), (1, 1.6)], [(0, 0.8), (0.85, 0.8)]],
    'I': [[(0, 0), (0, 1.6)]],
    'D': [[(0, 0), (0, 1.6), (0.65, 1.6), (1, 1.25), (1, 0.35), (0.65, 0), (0, 0)]],
    'A': [[(0, 0), (0.5, 1.6), (1, 0)], [(0.2, 0.5), (0.8, 0.5)]],
    'N': [[(0, 0), (0, 1.6), (1, 0), (1, 1.6)]],
}


def standing_letters(m, words, x, z, size, colour, edge):
    """Cut-out letters from x on along +x, their faces to -y and +y."""
    for word in words:
        if word == ' ':
            x += 0.8 * size
            continue
        shape = shapely.union_all([LineString(q).buffer(0.17, cap_style='square', join_style='mitre') for q in STROKES[word]])
        x += 0.17 * size
        letter = Mesh().prism('plain', shape, -0.16, 0.16, 'plain', edge, colour, NOCOL, bottom=True)
        for (role, mat), chunks in letter.parts.items():    # stand it up: its top looks to -y
            for p, uv, c in chunks:
                m.tris(mat, np.column_stack([x + p[:, 0] * size, -p[:, 2], z + p[:, 1] * size]), uv, c, role)
        x += (shape.bounds[2] + 0.22) * size
    return x


def gateway_green(t):
    """Harbor Junction: the city's name in front of palms on one corner, and on
    the other the Hoop, a sculpture people give as a meeting point."""
    r, group = t.r, 'Street/Harbor Junction'
    # --- the name. Read from the junction, with the avenue's palms behind it
    x, y = 552.5, -202.6
    z = float(t.ground(x, y))
    m = Mesh()
    m.box('gr_concrete', (0, 0, -0.6), (17.8, 2.6, 1.4), colour='#e2d3b4', grade=(0.6, 1))
    m.box('gr_concrete', (0, 0, 0.8), (17.2, 1.8, 0.32), colour='#b98468', grade=(0.75, 1))
    long = standing_letters(Mesh(), 'PORT MERIDIAN', 0, 0, 1.0, '#ffffff', '#ffffff')
    size = 16.6 / long
    standing_letters(m, 'PORT MERIDIAN', -8.3, 1.2, size, '#fff6e2', '#d9803f')
    m.box('plain', (0, 0, 0.9), (16.4, 0.4, 2.1), role=COL)
    turn = -58
    t.world.model('st_gateway_name', m)
    t.world.place('st_gateway_name', (x, y, z), turn, group, 'PORT MERIDIAN sign', light=t.world.light('#ffe6bc', 1.2, 12.0, (0, -3.5, 1.5)))
    c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    for k in range(-4, 5):
        t.mark(x + 2 * k * c, y + 2 * k * s, 1.5)
    for k in range(11):                                     # flowers at its foot
        a = -8 + 1.6 * k
        t.put(('flowers_red', 'flowers_pink', 'agave')[k % 3], x + a * c + 2.3 * s, y + a * s - 2.3 * c, 40 * k, 0.95, 0.7)
    # --- the Hoop: two steel rings, one leaning through the other
    hx, hy = 490, -204.5
    hz = float(t.ground(hx, hy))
    m = Mesh()
    m.prism('gr_concrete', Point(0, 0).buffer(4.2, quad_segs=6), -0.5, 0.45, 'gr_pavers', '#e2d3b4', '#d9c4a2')
    for radius, lean, spin_, colour in ((3.6, 0.0, 25, '#e0762f'), (2.7, 0.5, 115, '#2f8583')):
        a = np.linspace(0, math.tau, 25)
        u, v = radius * np.sin(a), radius * (1 - np.cos(a))
        q = rot2(spin_)
        flat = np.column_stack([u, (v - radius) * math.sin(lean)]) @ q.T
        m.tube('plain', np.column_stack([flat, 0.35 + radius + (v - radius) * math.cos(lean)]), 0.26, 7, colour, NOCOL, caps=False)
    m.box('plain', (0, 0, 0.4), (1.4, 1.4, 2.0), role=COL)
    t.world.model('st_hoop', m)
    t.world.place('st_hoop', (hx, hy, hz), 0, group, 'The Hoop', light=t.world.light('#ffd9a0', 1.0, 11.0, (0, 0, 2.5)))
    t.mark(hx, hy, 5)
    views = [shapely.MultiPoint([(524, -186), (532, -213), (548, -194), (557, -211)]).convex_hull.buffer(1.8),         # nothing tall in front of either
             shapely.MultiPoint([(512, -188), (hx - 4, hy - 1), (hx + 1, hy - 4), (hx + 3, hy + 4)]).convex_hull]
    for k in range(4):
        a = math.radians(20 + 50 * k)
        bx, by = hx + 6.2 * math.cos(a), hy + 6.2 * math.sin(a)
        if ground.GATE_WEST.contains(Point(bx, by)):
            t.put('bench', bx, by, math.degrees(a) - 90, 1.0, 1.0)
    # --- palms and low planting on both corners
    for shape, count in ((ground.GATE_EAST, 150), (ground.GATE_WEST, 90)):
        bx0, by0, bx1, by1 = shape.bounds
        inner = shape.buffer(-1.1)
        for k in range(count):
            px, py = r.uniform(bx0, bx1), r.uniform(by0, by1)
            if not inner.contains(Point(px, py)):
                continue
            if any(v.contains(Point(px, py)) for v in views):
                if k % 2 and t.free(px, py, 0.9):
                    t.put(('agave', 'flowers_red', 'grass', 'flowers_pink')[k // 2 % 4], px, py, 50 * k, 0.8, 0.9)
            elif k % 6 == 0 and py > -248:
                plant(t, ('fan_palm_tall', 'date_palm', 'fan_palm')[k // 6 % 3], px, py, 0.8, 1.1)
            elif t.free(px, py, 1.1, overhead=False):
                t.put(('agave', 'bush', 'flowers_red', 'grass', 'oleander', 'flowers_pink')[k % 6], px, py, r.uniform(0, 360), r.uniform(0.9, 1.3), 1.0)


def freeway_life(t):
    """Things on the freeway's shoulder: people in trouble and people at work."""
    f = ground.freeway_line()
    world = t.world

    def on(name, s, lat, turn=0.0):
        """turn 0: nose the way that side drives (traffic keeps right)."""
        h = f.heading(s) * (-1 if lat > 0 else 1)
        world.prop(name, *f.point(s, lat)[0], math.degrees(math.atan2(h[1], h[0])) - 90 + turn)
    for name, s, side, turn in (('sedan_silver', 402, -1, 1), ('van_white', 742, 1, -1), ('pickup_red', 1046, -1, 2), ('taxi_cab', 1075, 1, 1),
                                ('hatchback_red', 1560, 1, -2), ('suv_sand', 1850, -1, 1), ('sedan_navy', 225, 1, 0)):
        on(name, s, side * 9.65, turn)
        for k in range(3):
            on('road_cone', s + side * (4.2 + 2.2 * k), side * (9.0 + 0.25 * k))
    # night work on the outer lane, eastbound: a taper of cones, barriers, a truck
    for k in range(16):
        on('road_cone', 905 - 4.5 * k, 8.3 - min(k, 5) * 0.72)
    for s in np.arange(842, 872, 3.6):
        if 'wo_jersey' in world.prop_models:
            on('wo_jersey', s, 5.3, 90)
    on('pickup_white', 868, 7.2, 0)
    on('van_silver', 851, 7.4, 3)
    for name, s, lat in (('wo_pallets', 861, 7.4), ('wo_drum_blue', 858.6, 6.6), ('wo_drum_rust', 858.4, 7.6), ('wo_cable_drum', 844, 7.2)):
        if name in world.prop_models:
            on(name, s, lat, 12)
    m = Mesh()                                              # the arrow board that closes the lane
    block(m, KIT, 'paint', (0, 0, 0.35), (1.3, 2.0, 0.35), tint='#e0a63c', faces='nsewtb')
    for x in (-0.62, 0.62):
        pole(m, [(x - 0.09, 0, 0.32), (x + 0.09, 0, 0.32)], 0.32, 9, '#2a2c2e', 'paint')
    pole(m, [(0, 0, 0.7), (0, 0, 2.0)], 0.06, 5)
    block(m, KIT, 'dark', (0, 0, 1.75), (2.3, 0.14, 1.25), faces='nsewtb')
    for x in np.linspace(-0.8, 0.8, 7):
        block(m, KIT, 'glow', (x, -0.09, 2.3), (0.13, 0.05, 0.13), tint='#ffb52e', faces='nsewtb')
    for x, up in ((-0.55, 0.26), (-0.55, -0.26), (-0.28, 0.5), (-0.28, -0.5)):
        block(m, KIT, 'glow', (x, -0.09, 2.3 + up), (0.13, 0.05, 0.13), tint='#ffb52e', faces='nsewtb')
    m.box('plain', (0, 0, 0), (2.0, 1.6, 3), role=COL)
    h = -f.heading(884)
    world.model('st_arrow_board', m)
    world.place('st_arrow_board', f.point(884, 6.9)[0], math.degrees(math.atan2(h[1], h[0])) - 90, 'Street/Freeway', 'Arrow board',
                light=world.light('#ffb347', 0.8, 9.0, (0, -1, 2.3)))


def swap_meet(t):
    """Stalls and tailgates in rows: the Sunday swap meet that never closes."""
    r = t.r
    stalls = ('stall_red', 'stall_teal', 'stall_yellow', 'stall_green', 'stall_plum')
    m = Mesh()
    x0, y0, x1, y1 = ground.SWAP.bounds
    chain_fence(t, m, [(x0 + 0.5, y1 - 0.5), (x1, y1 - 0.5)], 2.0, [box(625, y1 - 3, 640, y1 + 3)])
    z = float(t.ground(632, y1))
    stand(t, 'st_swap_fence', m, 'Street/Swap meet', 'Fence', (632, y1, z))
    for row, (y, turn) in enumerate(((-205.5, 0), (-216.5, 180), (-221.5, 0), (-232.5, 180))):
        for k, x in enumerate(np.arange(x0 + 8, x1 - 5, 6.4)):
            x += r.uniform(-0.6, 0.6)
            if abs(x - 632.5) < 6 and row == 0 or not t.free(x, y, 1.7, overhead=False):
                continue
            what = r.random()
            if what < 0.55:
                t.put(stalls[int(r.integers(5))], x, y, turn + r.uniform(-4, 4), 1.0, 1.8)
            elif what < 0.75:                           # selling from the back of a car
                t.put(('pickup_grey', 'van_white', 'pickup_white', 'van_silver', 'pickup_red')[int(r.integers(5))], x, y, turn + r.uniform(-5, 5), 1.0, 2.2)
            elif what < 0.88:
                t.put('picnic_table', x, y, r.uniform(-20, 20), 1.0, 1.6)
                put_prop(t, 'wo_crates', x + 1.9, y + 0.6, r.uniform(0, 90), 0.8, 0.8)
    put_model(t, 'wo_food_truck_taco', 684, -226.5, -90, 'Street/Swap meet', r=4.0, light=t.world.light('#ffdc9a', 1.2, 10, (0, -2, 2.8)))
    for x, y in ((677, -229), (676, -224)):
        put_prop(t, 'sh_table0', x, y, 10 * x, 1.0, 1.5)


def build(world):
    palm_props(world)
    tree_props(world)
    low_props(world)
    small_props(world)
    car_props(world)
    outdoor_props(world)
    t = Town(world)
    before = len(world.instances)
    corners(t)
    shelters(t)
    lamps(t)
    square(t)
    park_places(t)
    waterfront(t)
    parking(t)
    skate_park(t)
    garden(t)
    depot(t)
    overpass_park(t)
    swap_meet(t)
    pillar_row(t)
    gateway_green(t)
    freeway_life(t)
    big_palms(t)
    power_lines(t)
    billboards(t)
    furniture(t)
    street_trees(t)
    parked_cars(t)
    dumpsters(t)
    beach(t)
    park(t)
    countryside(t)
    t.flush()
    mine = [i[0] for i in world.instances[before:]]
    tris = world.prop_models
    print(f'  street: {len(mine):,} props, {sum(tris[n][2][0] for n in mine):,} triangles near, {sum(tris[n][2][-1] for n in mine):,} far')
    world.cameras.update({
        'boulevard': ('-52 -150 1.7 -62 40 7', 17), 'ocean_drive': ('-655 -372 1.7 -716 -230 6', 17),
        'jacaranda_street': ('-203 -170 1.7 -205 0 4', 16), 'crest_pines': ('32 510 1.8 120 200 10', 18),
        'pillar_row': ('247 -262 1.7 300 -261 1.9', 21), 'gateway': ('531 -190 1.7 553 -203 3', 17), 'freeway': ('705 -256 =17.5 540 -242 =23', 17),
        'dry_flats': ('640 418 1.7 760 380 3', 18), 'palms_from_the_air': ('-760 -330 46 -560 -500 4', 17),
    })
