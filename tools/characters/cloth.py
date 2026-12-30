"""Pieces of clothing from the MakeHuman wardrobe: taken apart, cut, coloured,
painted and fitted so that any top goes with any trousers."""
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

from human import Part


def picture(path, mode='RGB'):
    return np.asarray(Image.open(path).convert(mode), np.float32) / 255


def grey(rgb):
    return rgb[..., :3] @ np.array([0.3, 0.59, 0.11], np.float32)


def bumps(height, strength, fine=1.0, coarse=12.0):
    """A normal map from the small light and dark detail of a picture."""
    detail = ndimage.gaussian_filter(height, fine) - ndimage.gaussian_filter(height, coarse)
    dy, dx = np.gradient(detail * strength)
    n = np.dstack([-dx, dy, np.ones_like(dx)])
    return (n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5).astype(np.float32)


def islands(part):
    """Which connected piece each triangle belongs to."""
    f, n = part.faces, len(part.points)
    links = coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(n, n))
    return connected_components(links, directed=False)[1][f[:, 0]]


def thin(part, share, keep_edges=False):
    """Fewer triangles, keeping the picture and the bones' hold."""
    import bpy
    if share >= 1:
        return part
    # Points on both sides of a picture's seam become one, or it would open.
    _, first, same = np.unique(np.round(part.points, 5), axis=0, return_index=True, return_inverse=True)
    faces = same.reshape(-1)[part.faces]
    whole = (faces[:, 0] != faces[:, 1]) & (faces[:, 1] != faces[:, 2]) & (faces[:, 2] != faces[:, 0])
    whole &= np.isin(np.arange(len(faces)), np.unique(np.sort(faces, 1), axis=0, return_index=True)[1])
    mesh = bpy.data.meshes.new('thin')
    mesh.from_pydata(part.points[first].tolist(), [], faces[whole].tolist())
    layer = mesh.uv_layers.new(name='uv')
    layer.data.foreach_set('uv', part.uvs[part.faces[whole].reshape(-1)].astype(np.float32).reshape(-1))
    thing = bpy.data.objects.new('thin', mesh)
    bpy.context.scene.collection.objects.link(thing)
    change = thing.modifiers.new('thin', 'DECIMATE')
    change.ratio = share
    change.use_collapse_triangulate = True
    if keep_edges:
        # Where it meets another piece every point has to stay.
        sides, count = np.unique(np.sort(np.concatenate([faces[whole][:, [0, 1]], faces[whole][:, [1, 2]], faces[whole][:, [2, 0]]]), 1),
                                 axis=0, return_counts=True)
        edge = np.isin(np.arange(len(first)), sides[count == 1])
        group = thing.vertex_groups.new(name='loose')
        group.add(np.flatnonzero(~edge).tolist(), 1.0, 'REPLACE')
        change.vertex_group = 'loose'
        change.vertex_group_factor = 1000
    done = thing.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    points = np.array([v.co[:] for v in done.vertices])
    corners = np.array([p.vertices[:] for p in done.polygons]).reshape(-1)
    uv = np.array([d.uv[:] for d in done.uv_layers[0].data])
    bpy.data.objects.remove(thing)
    split, index = np.unique(np.column_stack([corners, np.round(uv, 5)]), axis=0, return_inverse=True)
    points = points[split[:, 0].astype(int)]
    near = cKDTree(part.points).query(points)[1]
    return part.like(points, split[:, 1:], index.reshape(-1, 3), near)


def clip(part, side):
    """Where `side` of the points is above zero, cut straight through
    triangles."""
    side = side(part.points)
    points, uvs, near, faces, cuts = [], [], [], [], {}

    def corner(i):
        key = i, i
        if key not in cuts:
            cuts[key] = len(points)
            points.append(part.points[i]), uvs.append(part.uvs[i]), near.append(i)
        return cuts[key]

    def crossing(i, j):
        key = min(i, j), max(i, j)
        if key not in cuts:
            a, b = key
            t = side[a] / (side[a] - side[b])
            cuts[key] = len(points)
            points.append(part.points[a] + (part.points[b] - part.points[a]) * t)
            uvs.append(part.uvs[a] + (part.uvs[b] - part.uvs[a]) * t)
            near.append(a if t < 0.5 else b)
        return cuts[key]
    for face in part.faces:
        out = []
        for i, j in zip(face, np.roll(face, -1)):
            if side[i] >= 0:
                out.append(corner(i))
            if (side[i] >= 0) != (side[j] >= 0):
                out.append(crossing(i, j))
        faces += [(out[0], out[k], out[k + 1]) for k in range(1, len(out) - 1)]
    return part.like(np.array(points), np.array(uvs), np.array(faces), np.array(near))


def joined(parts):
    """Several parts on the same picture as one."""
    first, start = parts[0], np.cumsum([0] + [len(p.points) for p in parts])
    out = first.like(first.points, first.uvs, first.faces, slice(None))
    for key in ('points', 'uvs', 'normals', 'joints', 'weights'):
        setattr(out, key, np.concatenate([getattr(p, key) for p in parts]))
    out.faces = np.concatenate([p.faces + s for p, s in zip(parts, start)])
    return out


class Cloth:
    """A part with its pictures. `kind` names its material: `top`, `pants`,
    `shoes` and `hair` can be dyed, any other keeps its colours."""

    def __init__(self, part, colour, normal, rough=0.88, kind='cloth', most=1024):
        self.part, self.rough, self.kind = part, rough, kind
        # Only the piece of the pictures that it uses.
        lo = np.maximum(part.uvs.min(0) - 0.006, 0)
        hi = np.minimum(part.uvs.max(0) + 0.006, 1)
        H, W = colour.shape[:2]
        size = (hi - lo) * (W, H)
        size = np.maximum((size * min(1, most / size.max()) / 4).round().astype(int) * 4, 8)

        def cut(image):
            h, w = image.shape[:2]
            box = (lo[0] * w, lo[1] * h, hi[0] * w, hi[1] * h)
            layers = [Image.fromarray(image[..., k]).resize(tuple(size), Image.LANCZOS, box=box) for k in range(image.shape[2])]
            return np.clip(np.dstack([np.asarray(layer) for layer in layers]), 0, 1)
        self.colour = cut(colour)
        self.normal = cut(normal) if normal is not None else None
        part.uvs = (part.uvs - lo) / (hi - lo)
        self.used = self.mask(part.faces)

    def mask(self, faces):
        h, w = self.colour.shape[:2]
        image = Image.new('1', (w, h))
        draw = ImageDraw.Draw(image)
        for triangle in self.part.uvs[faces] * (w, h):
            draw.polygon([tuple(p) for p in triangle], fill=1)
        return np.array(image)

    def spread(self):
        """Carry the edges outwards, so nothing foreign bleeds in from afar."""
        near = ndimage.distance_transform_edt(~self.used, return_distances=False, return_indices=True)
        self.colour[..., :3] = self.colour[near[0], near[1], :3]
        if self.normal is not None:
            self.normal = self.normal[near[0], near[1]]

    def where(self):
        """The place on the body and the way it faces, for every pixel."""
        h, w = self.colour.shape[:2]
        place, facing = np.full((h, w, 3), np.nan, np.float32), np.zeros((h, w, 3), np.float32)
        p = self.part
        for face in p.faces:
            uv = p.uvs[face] * (w, h) - 0.5
            lo, hi = np.maximum(np.floor(uv.min(0)).astype(int) - 1, 0), np.minimum(np.ceil(uv.max(0)).astype(int) + 2, (w, h))
            (ax, ay), (bx, by), (cx, cy) = uv
            area = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
            if abs(area) < 1e-9 or (hi <= lo).any():
                continue
            x, y = np.meshgrid(np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]))
            b = ((x - ax) * (cy - ay) - (cx - ax) * (y - ay)) / area
            c = ((bx - ax) * (y - ay) - (x - ax) * (by - ay)) / area
            inside = (b > -0.15) & (c > -0.15) & (b + c < 1.15)
            share = np.stack([1 - b - c, b, c], -1)[inside]
            place[y[inside], x[inside]] = share @ p.points[face]
            facing[y[inside], x[inside]] = share @ p.normals[face]
        return place, facing

    def plain(self, rgb, weave=0.05, folds=0.55):
        """One new cloth all over: its folds from the bumps, and some weave."""
        h, w = self.colour.shape[:2]
        shade = np.ones((h, w), np.float32)
        if self.normal is not None:
            wide = ndimage.gaussian_filter(self.normal[..., 1] - 0.5, 2.0)
            shade += np.clip(wide * folds, -0.25, 0.25)
        noise = np.random.default_rng(7).normal(0, 1, (h, w)).astype(np.float32)
        shade += ndimage.gaussian_filter(noise, 0.7) * weave
        self.colour = np.clip(np.array(rgb, np.float32) * shade[..., None], 0, 1)
        return self

    def tint(self, rgb, contrast=1.0):
        """The same picture in another colour, with its light and shade."""
        light = grey(self.colour)
        light = (light / max(light[self.used].mean(), 1e-3)) ** contrast
        self.colour = np.clip(light[..., None] * np.array(rgb, np.float32), 0, 1)
        return self

    def paint(self, *marks):
        """Draw on it where it is on the body: see `band`, `text`, `spots`."""
        place, facing = self.where()
        for mark in marks:
            rgb, cover = mark(place, facing)
            cover = np.nan_to_num(np.clip(cover, 0, 1))[..., None]
            self.colour = self.colour * (1 - cover) + np.array(rgb, np.float32) * cover
        return self


def band(low, high, rgb, part=None):
    """A stripe around the body between two heights."""
    def mark(place, _facing):
        y = place[..., 1]
        edge = 0.002
        inside = np.clip((y - low) / edge, 0, 1) * np.clip((high - y) / edge, 0, 1)
        return rgb, inside if part is None else inside * part(place)
    return mark


def text(words, x, y, height, rgb, back=False):
    """Words with their middle at x, y (metres), on the front or the back."""
    font = ImageFont.load_default(size=120)
    box = font.getbbox(words)
    image = Image.new('L', (box[2] - box[0] + 8, box[3] - box[1] + 8))
    ImageDraw.Draw(image).text((4 - box[0], 4 - box[1]), words, 255, font=font, stroke_width=3)
    sheet = np.asarray(image, np.float32) / 255
    size = height / sheet.shape[0]

    def mark(place, facing):
        # Seen from behind, the body's own right is on the right.
        across = -(place[..., 0] - x) if back else place[..., 0] - x
        u, v = across / size + sheet.shape[1] / 2, (y - place[..., 1]) / size + sheet.shape[0] / 2
        u, v = np.nan_to_num(u, nan=-9), np.nan_to_num(v, nan=-9)
        seen = facing[..., 2] < -0.2 if back else facing[..., 2] > 0.2
        return rgb, ndimage.map_coordinates(sheet, [v, u], order=1, cval=0) * seen
    return mark


def shape(outline, x, y, rgb, back=False):
    """A filled outline (metres from its middle at x, y)."""
    image = Image.new('L', (256, 256))
    outline = np.array(outline, float)
    size = np.abs(outline).max() * 2.1
    ImageDraw.Draw(image).polygon([tuple(p) for p in (outline * (1, -1) / size + 0.5) * 256], fill=255)
    sheet = np.asarray(image, np.float32) / 255

    def mark(place, facing):
        u = np.nan_to_num((place[..., 0] - x) / size + 0.5, nan=-9) * 256
        v = np.nan_to_num((y - place[..., 1]) / size + 0.5, nan=-9) * 256
        seen = facing[..., 2] < -0.2 if back else facing[..., 2] > 0.2
        return rgb, ndimage.map_coordinates(sheet, [v, u], order=1, cval=0) * seen
    return mark


def spots(rgb, amount, seed=3, size=0.03):
    """Oil and dirt here and there."""
    rng = np.random.default_rng(seed)
    middles = rng.uniform((-0.3, 0.1, -0.2), (0.3, 1.5, 0.2), (400, 3))
    wide = rng.uniform(0.3, 1.0, 400) * size

    def mark(place, _facing):
        good = np.isfinite(place[..., 0])
        far, which = cKDTree(middles).query(place[good])
        cover = np.zeros(good.shape, np.float32)
        cover[good] = np.clip(1.2 - far / wide[which], 0, 1) * amount
        return rgb, cover
    return mark


def take(human, source, which, most=5000):
    """`top`, `legs` or `all` of a set of clothes on this body, thinned out.
    Its `hides` are the points of the body under the whole set."""
    whole = human.wear('clothes', source)
    if which != 'all':
        piece = islands(whole)
        names, count = np.unique(piece, return_counts=True)
        top = np.array([whole.points[whole.faces[piece == i]][..., 1].max() for i in names])
        legs = top < human.waist + 0.10
        # Buttons and pockets go with what they sit on.
        big = count > 150
        for i in np.flatnonzero(~big):
            points = whole.points[whole.faces[piece == names[i]]].reshape(-1, 3)
            far = [cKDTree(whole.points[whole.faces[piece == names[k]]].reshape(-1, 3)).query(points)[0].mean() if big[k] else np.inf
                   for k in range(len(names))]
            legs[i] = legs[np.argmin(far)]
        keep = whole.keep(np.isin(piece, names[legs == (which == 'legs')]))
    else:
        keep = whole
    part = thin(keep, most / len(keep.faces))
    part.hides, part.pictures = whole.hides, whole.pictures
    return part


def fit(human, part, low, high, least=None, most=None):
    """Keep it at least, or at most, so far from the skin between two heights,
    so that a shirt hangs outside any trousers."""
    y = part.points[:, 1]
    reach = 0.03
    share = np.clip((y - low + reach) / reach, 0, 1) * np.clip((high + reach - y) / reach, 0, 1)
    near = human.trunk.query(part.points)[1]
    normal = human.trunk_normals[near]
    out = ((part.points - human.trunk.data[near]) * normal).sum(1)
    part.points = part.points + normal * ((np.clip(out, least, most) - out) * share)[:, None]
    return part


def shell(human, faces, out, smooth=0):
    """The skin at `faces` moved outwards: the start of gloves, vests, caps
    and masks. `out` may be one distance for each point of the body."""
    used, index = np.unique(human.faces[faces][:, :, 0], return_inverse=True)
    index = index.reshape(-1, 3)
    normal = human.normals[used]
    points = human.points[used] + normal * (np.broadcast_to(out, len(human.points))[used])[:, None]
    links = np.concatenate([index[:, [0, 1]], index[:, [1, 2]], index[:, [2, 0]]])
    links = np.concatenate([links, links[:, ::-1]])
    net = coo_matrix((np.ones(len(links)), links.T), shape=(len(used),) * 2).tocsr()
    net.data[:] = 1
    each = np.asarray(net.sum(1)).reshape(-1, 1)
    for _ in range(smooth):
        points = points * 0.4 + (net @ points) / each * 0.6
    uvs = np.zeros((len(used), 2))
    return Part('shell', points, uvs, index, human.joints[used], human.weights[used], None)


def rim(part, depth):
    """Close the open edges of a shell inwards, to give it some thickness."""
    f = part.faces
    sides = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    _, first, count = np.unique(np.sort(sides, 1), axis=0, return_index=True, return_counts=True)
    open_ = sides[first[count == 1]]
    used, index = np.unique(open_, return_inverse=True)
    index = index.reshape(-1, 2) + len(part.points)
    near = np.r_[np.arange(len(part.points)), used]
    points = np.r_[part.points, part.points[used] - part.normals[used] * depth]
    faces = np.r_[f, np.c_[open_[:, 1], open_[:, 0], index[:, 0]], np.c_[open_[:, 1], index[:, 0], index[:, 1]]]
    return part.like(points, part.uvs[near], faces, near)
