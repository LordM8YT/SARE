"""Building kit for SARE RP Port Meridian: meshes, tiling textures and the
SARE Studio world they go into. Needs numpy, scipy, shapely and Pillow.

- `material(name, size, make)`  a tiling texture `size` metres across
- `Mesh`                        polygons, boxes, walls, tubes -> one .glb model
- `World`                       places models, props and lights, writes the pack

Axes are Blender's: x east, y north, z up, metres. Colours are what you see
(sRGB hex); they multiply the texture. `photos.py` gives some materials bumps
and gloss; put other depth into geometry, texture and vertex colour. Meshes
have no normals: that is how the engine knows the vertex colours are colours.
"""
import io
import json
import math
import os
import shutil
import struct

import numpy as np
import shapely
from PIL import Image
from shapely.geometry import Polygon, box

import photos
import showcars

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))
PACK_ID = 'sare-rp-meridian'
OUT = os.environ.get('MERIDIAN_OUT') or os.path.join(ROOT, 'content', PACK_ID)

SOLID, NOCOL, COL, WATER = 'solid', 'nocol', 'col', 'water'
FAR_AREA = 4.0                  # m2: faces smaller than this are left out of far stand-ins
FAR_HEIGHT = 2.5                # m: flatter models have no far stand-in
PREFIX = {SOLID: '', NOCOL: 'NOCOL_', COL: 'COL_', WATER: 'WATER_'}


# --- Colours and textures --------------------------------------------------------

def short(values):
    """32-bit numbers with no more digits than they have."""
    return [float(str(v)) for v in np.asarray(values, 'f4')]


def rgb(colour):
    """'#d8c7a0' (or a 0-1 linear triple) -> linear RGB for vertex colours."""
    if not isinstance(colour, str):
        return np.asarray(colour, float)[:3]
    h = colour.lstrip('#')
    c = np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)]) / 255
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def noise(n, cells, seed=0):
    """Tileable smooth noise, n x n, 0-1, `cells` bumps across."""
    r = np.random.default_rng(seed)
    g = r.random((cells, cells))
    t = np.arange(n) * cells / n
    i = t.astype(int)
    f = t - i
    f = f * f * (3 - 2 * f)
    j = (i + 1) % cells
    top = g[np.ix_(i, i)] * (1 - f) + g[np.ix_(i, j)] * f
    low = g[np.ix_(j, i)] * (1 - f) + g[np.ix_(j, j)] * f
    return top * (1 - f)[:, None] + low * f[:, None]


def cloud(n, cells=4, octaves=5, seed=0, fade=0.55):
    """Tileable fractal noise, 0-1."""
    out, amp, total = 0.0, 1.0, 0.0
    for k in range(octaves):
        if cells * 2**k > n:
            break
        out = out + amp * noise(n, cells * 2**k, seed + 13 * k)
        total += amp
        amp *= fade
    return out / total


def image(shade, tint='#ffffff'):
    """A grey (n, n) or coloured (n, n, 3|4) 0-1 picture in sRGB, tinted."""
    a = np.asarray(shade, float)
    if a.ndim == 2:
        h = tint.lstrip('#')
        a = a[..., None] * np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    return a


class Material:
    def __init__(self, name, size, make, alpha=None):
        self.name, self.size, self.make, self.alpha = name, size, make, alpha


MATERIALS = {}


def material(name, size=1.0, make=None, alpha=None):
    """Register a texture. `make()` returns an sRGB 0-1 array (h, w, 3|4), a
    power of two wide and high, at most 1024. `size`: how many metres it covers
    (a number, or (across, up)); 1 for atlases placed with explicit UVs. alpha:
    None, 'MASK' (leaves, fences: cut out) or 'BLEND' (glass, dirt decals).
    make=None: plain colour, no texture. Names are global: prefix them with
    your module's name (`dt_curtain_wall`)."""
    if name in MATERIALS:
        raise ValueError(f'material {name} is already there')
    if name in photos.PHOTOS and photos.PHOTOS[name][1] >= 1:
        size = photos.PHOTOS[name][1]
    size = (size, size) if np.isscalar(size) else tuple(size)
    MATERIALS[name] = Material(name, size, make, alpha)
    return name


material('plain')
material('plain_glass', alpha='BLEND')          # colours with an alpha: 4 numbers


WRITTEN = {}


def write_texture(name, folder):
    """A material's picture in folder, once: its file name. A photograph is a JPEG, half the size of a PNG with
    256 colours; what is drawn or see-through stays a PNG."""
    if name not in WRITTEN:
        os.makedirs(folder, exist_ok=True)
        a = np.clip(np.asarray(MATERIALS[name].make(), float), 0, 1)
        if name in photos.PHOTOS:
            a = photos.picture(name, a)
        picture = Image.fromarray((a * 255 + 0.5).astype(np.uint8))
        files = {'png': {'format': 'PNG'}}
        if picture.mode == 'RGB' and name in photos.PHOTOS:
            files['jpg'] = {'format': 'JPEG', 'quality': 90, 'subsampling': 0, 'optimize': True}
        made = {}
        for end, how in files.items():
            made[end] = io.BytesIO()
            picture.save(made[end], **how)
        end = min(made, key=lambda e: made[e].tell() * (1 if e == 'png' else 1.3))
        WRITTEN[name] = f'{name}.{end}'
        path = os.path.join(folder, WRITTEN[name])
        part = f'{path}.{os.getpid()}'              # parts may write the same one at once
        with open(part, 'wb') as f:
            f.write(made[end].getvalue())
        os.replace(part, path)
    return WRITTEN[name]


def write_surface(name, folder):
    """The pictures of a material's bumps, gloss and glow, beside its colour: their file names."""
    files = photos.surface(name, MATERIALS[name].make)
    for file, picture in files.items():
        path = os.path.join(folder, file)
        if path not in WRITTEN:
            WRITTEN[path] = file
            part = f'{path}.{os.getpid()}.png'
            picture.save(part)
            os.replace(part, path)
    return list(files)


# --- Meshes --------------------------------------------------------------------

def rot2(turn):
    a = math.radians(turn)
    return np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])


class Mesh:
    """Triangles by (role, material). Every method takes the material name first.

    role: 'solid' drawn and solid (default), 'nocol' drawn only (thin trim,
    signs, decals), 'col' collision only, 'water' swimmable. Solid is right for
    big simple shapes; give detailed things `role='nocol'` and one `col` box.
    """

    def __init__(self):
        self.parts = {}
        self.things = []                # modelled furniture standing in it: (name, at, turn, scale)

    def tris(self, mat, points, uv, colour='#ffffff', role=SOLID):
        """The base of everything: points (n*3, 3), uv (n*3, 2) in texture
        units, colour one colour or (n*3, 3|4) linear. Counter-clockwise from outside."""
        p = np.asarray(points, float).reshape(-1, 3)
        if not len(p):
            return self
        uv = np.asarray(uv, float).reshape(-1, 2)
        if isinstance(colour, str):
            c = np.tile(np.r_[rgb(colour), 1.0], (len(p), 1))
        else:
            c = np.asarray(colour, float)
            if c.ndim == 1:
                c = np.tile(c, (len(p), 1))
            if c.shape[1] == 3:
                c = np.column_stack([c, np.ones(len(c))])
        if mat not in MATERIALS:
            raise KeyError(f'no material {mat!r}')
        if mat in photos.GLASS:         # off the first repeat: the engine lights only some rooms of a picture that repeats
            uv = uv + 8
        self.parts.setdefault((role, mat), []).append((p, uv, c))
        return self

    def quad(self, mat, a, b, c, d, uv=None, colour='#ffffff', role=SOLID, grade=None):
        """a b along the bottom, c d back along the top, seen from outside.
        uv: None = metres, or (u0, v0, u1, v1) in texture units (v up from the
        bottom of the picture). grade: (bottom, top) brightness."""
        a, b, c, d = (np.asarray(q, float) for q in (a, b, c, d))
        if uv is None:
            sx, sy = MATERIALS[mat].size
            w, h = np.linalg.norm(b - a) / sx, np.linalg.norm(d - a) / sy
            u0, v0, u1, v1 = 0, 0, w, h
        else:
            u0, v0, u1, v1 = uv
        t = np.array([[u0, 1 - v0], [u1, 1 - v0], [u1, 1 - v1], [u0, 1 - v0], [u1, 1 - v1], [u0, 1 - v1]])
        col = colour
        if grade is not None:
            base = np.r_[rgb(colour), 1.0] if isinstance(colour, str) else np.r_[np.asarray(colour, float), 1.0][:4]
            k = np.array([grade[0], grade[0], grade[1], grade[0], grade[1], grade[1]])
            col = np.tile(base, (6, 1))
            col[:, :3] *= k[:, None]
        return self.tris(mat, [a, b, c, a, c, d], t, col, role)

    def box(self, mat, at, size, turn=0.0, colour='#ffffff', role=SOLID, top=None, faces='nsewtb', grade=None):
        """A box standing on z: `at` is the middle of its bottom. top: another
        material for the top. faces: which to make (local n s e w, t, b)."""
        x, y, z = at
        w, d, h = size
        r = rot2(turn)

        def p(u, v, k):
            q = r @ (u * w / 2, v * d / 2)
            return x + q[0], y + q[1], z + k * h
        ring = {'s': ((-1, -1), (1, -1)), 'e': ((1, -1), (1, 1)), 'n': ((1, 1), (-1, 1)), 'w': ((-1, 1), (-1, -1))}
        for f, (a, b) in ring.items():
            if f in faces:
                self.quad(mat, p(*a, 0), p(*b, 0), p(*b, 1), p(*a, 1), colour=colour, role=role, grade=grade)
        if 't' in faces:
            self.quad(top or mat, p(-1, -1, 1), p(1, -1, 1), p(1, 1, 1), p(-1, 1, 1), colour=colour, role=role)
        if 'b' in faces:
            self.quad(mat, p(-1, 1, 0), p(1, 1, 0), p(1, -1, 0), p(-1, -1, 0), colour=colour, role=role)
        return self

    def wall(self, mat, a, b, z0, z1, uv=None, colour='#ffffff', role=SOLID, grade=None):
        """One upright face from a to b (x, y). You see it with a on your left."""
        return self.quad(mat, (*a, z0), (*b, z0), (*b, z1), (*a, z1), uv, colour, role, grade)

    def poly(self, mat, shape, z=0.0, colour='#ffffff', role=SOLID, cell=None, tint=None, turn=0.0):
        """A flat-ish area facing up from a shapely (multi)polygon. z: a number
        or a function (x array, y array) -> heights. cell: cut into squares this
        big first, so z and tint can vary inside. tint(x, y) -> brightness (n,)
        or colour (n, 3), multiplies. UVs are world metres, so pieces join."""
        shape = shapely.make_valid(shape)
        pieces = [g for g in shapely.get_parts(shape) if g.geom_type == 'Polygon' and g.area > 1e-6]
        if cell:
            cut = []
            for g in pieces:
                x0, y0, x1, y1 = g.bounds
                i0, i1 = math.floor(x0 / cell), math.ceil(x1 / cell)
                j0, j1 = math.floor(y0 / cell), math.ceil(y1 / cell)
                gi, gj = np.meshgrid(np.arange(i0, i1), np.arange(j0, j1))
                sq = shapely.box(gi.ravel() * cell, gj.ravel() * cell, (gi.ravel() + 1) * cell, (gj.ravel() + 1) * cell)
                shapely.prepare(g)
                sq = sq[shapely.intersects(g, sq)]
                whole = shapely.contains(g, sq)
                cut += list(sq[whole])
                cut += [q for q in shapely.get_parts(shapely.intersection(sq[~whole], g))
                        if q.geom_type == 'Polygon' and q.area > 1e-4]
            pieces = cut
        if not pieces:
            return self
        t = shapely.get_parts(shapely.constrained_delaunay_triangles(np.array(pieces)))
        p = shapely.get_coordinates(t).reshape(-1, 4, 2)[:, :3]
        e, f = p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]
        area = e[:, 0] * f[:, 1] - e[:, 1] * f[:, 0]
        p[area < 0] = p[area < 0][:, ::-1]
        p = p[np.abs(area) > 1e-7].reshape(-1, 2)
        zz = z(p[:, 0], p[:, 1]) if callable(z) else np.full(len(p), float(z))
        col = colour
        if tint is not None:
            k = np.asarray(tint(p[:, 0], p[:, 1]), float)
            col = rgb(colour) * (k[:, None] if k.ndim == 1 else k)
        uv = p @ rot2(turn) / MATERIALS[mat].size * (1, -1)
        return self.tris(mat, np.column_stack([p, zz]), uv, col, role)

    def prism(self, mat, shape, z0, z1, roof=None, colour='#ffffff', roof_colour='#ffffff', role=SOLID, grade=None,
              bottom=False):
        """A shapely polygon pulled up from z0 to z1, walls round it and a roof
        (roof=None: no roof; the same material name works)."""
        for g in shapely.get_parts(shape):
            g = shapely.geometry.polygon.orient(g)
            for ring in (g.exterior, *g.interiors):
                c = list(ring.coords)
                run = 0.0
                for a, b in zip(c, c[1:]):
                    n = math.dist(a, b)
                    sx, sy = MATERIALS[mat].size
                    self.wall(mat, a[:2], b[:2], z0, z1, (run / sx, 0, (run + n) / sx, (z1 - z0) / sy), colour, role, grade)
                    run += n
            if roof:
                self.poly(roof, g, z1, roof_colour, role)
            if bottom:
                m = Mesh().poly(mat, g, z0, colour, role)
                for (ro, ma), chunks in m.parts.items():
                    for p, uv, col in chunks:
                        self.tris(ma, p.reshape(-1, 3, 3)[:, ::-1].reshape(-1, 3), uv.reshape(-1, 3, 2)[:, ::-1], col, ro)
        return self

    def tube(self, mat, path, radius, sides=8, colour='#ffffff', role=NOCOL, caps=True):
        """A round pipe along points; radius a number or one per point."""
        p = np.asarray(path, float)
        rad = np.broadcast_to(np.asarray(radius, float), len(p))
        t = np.gradient(p, axis=0)
        t /= np.linalg.norm(t, axis=1)[:, None]
        up = np.array([0, 0, 1.0]) if abs(t[0][2]) < 0.9 else np.array([1.0, 0, 0])
        rings = []
        for q, d, k in zip(p, t, rad):
            u = np.cross(up, d)
            u /= np.linalg.norm(u)
            v = np.cross(d, u)
            up = v
            a = np.arange(sides) * math.tau / sides
            rings.append(q + k * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v))
        sx, sy = MATERIALS[mat].size
        run = 0.0
        for i in range(len(p) - 1):
            n = np.linalg.norm(p[i + 1] - p[i])
            for j in range(sides):
                k = (j + 1) % sides
                w = math.tau * rad[i] / sides
                self.quad(mat, rings[i][j], rings[i][k], rings[i + 1][k], rings[i + 1][j],
                          (j * w / sx, run / sy, (j + 1) * w / sx, (run + n) / sy), colour, role)
            run += n
        if caps:
            for ring, flip in ((rings[0], True), (rings[-1], False)):
                for j in range(1, sides - 1):
                    tri = [ring[0], ring[j], ring[j + 1]]
                    self.tris(mat, tri[::-1] if flip else tri, np.zeros((3, 2)), colour, role)
        return self

    def sweep(self, mat, path, profile, colour='#ffffff', role=SOLID, closed=False):
        """A profile [(across, up), ...] pulled along a path of (x, y, z): kerbs,
        barriers, cornices. `across` is to the left of the way you go; list the
        profile so its outside is on the right of its direction."""
        p = np.asarray(path, float)
        n = len(p)
        flat = p[:, :2]
        d = np.roll(flat, -1, 0) - np.roll(flat, 1, 0) if closed else np.gradient(flat, axis=0)
        d /= np.maximum(np.linalg.norm(d, axis=1), 1e-9)[:, None]
        left = np.column_stack([-d[:, 1], d[:, 0]])
        sx, sy = MATERIALS[mat].size
        run = 0.0
        ends = range(n if closed else n - 1)
        for i in ends:
            k = (i + 1) % n
            s = np.linalg.norm(flat[k] - flat[i])
            if s < 1e-6:
                continue
            u = (flat[k] - flat[i]) / s                 # mitre: keep the width in bends
            m = 1 / max(0.35, abs(np.dot(left[i], (-u[1], u[0]))))
            mk = 1 / max(0.35, abs(np.dot(left[k], (-u[1], u[0]))))
            v = 0.0
            for (a0, u0), (a1, u1) in zip(profile, profile[1:]):
                h = math.hypot(a1 - a0, u1 - u0)

                def at(q, a, up, mm):
                    return (*(flat[q] + left[q] * a * mm), p[q][2] + up)
                self.quad(mat, at(i, a0, u0, m), at(k, a0, u0, mk), at(k, a1, u1, mk), at(i, a1, u1, m),
                          (run / sx, v / sy, (run + s) / sx, (v + h) / sy), colour, role)
                v += h
            run += s
        return self

    def add(self, other, at=(0, 0, 0), turn=0.0, scale=1.0, role=None, tint=None):
        """Another mesh, turned and moved into this one."""
        r = rot2(turn)
        s = np.broadcast_to(np.asarray(scale, float), 3)
        for (ro, mat), chunks in other.parts.items():
            for p, uv, c in chunks:
                q = p * s
                q = np.column_stack([q[:, :2] @ r.T, q[:, 2]]) + np.asarray(at, float)
                if tint is not None:
                    c = np.column_stack([c[:, :3] * rgb(tint), c[:, 3]])
                self.parts.setdefault((role or ro, mat), []).append((q, uv, c))
        for name, p, t, k in other.things:
            q = np.asarray(p) * s
            self.things.append((name, (*(r @ q[:2] + at[:2]), q[2] + at[2]), t + turn, k * float(s[2])))
        return self

    def shade(self, function):
        """Multiply every drawn vertex colour by function(points) -> (n,): dirt
        towards the ground, darkness under eaves."""
        for chunks in self.parts.values():
            for i, (p, uv, c) in enumerate(chunks):
                k = np.asarray(function(p), float)
                chunks[i] = (p, uv, np.column_stack([c[:, :3] * k[:, None], c[:, 3]]))
        return self

    def triangles(self, drawn=True):
        return sum(len(p) // 3 for (ro, _), ch in self.parts.items() if not (drawn and ro == COL) for p, _, _ in ch)

    def far(self, area=FAR_AREA):
        """The cheap stand-in seen from the other side of town: only the big faces."""
        out = Mesh()
        for (ro, mat), chunks in self.parts.items():
            if ro in (COL, WATER):
                continue
            for p, uv, c in chunks:
                t = p.reshape(-1, 3, 3)
                keep = np.repeat(np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) > 2 * area, 3)
                if keep.any():
                    out.parts.setdefault((NOCOL, mat), []).append((p[keep], uv[keep], c[keep]))
        return out

    def bounds(self):
        p = np.vstack([p for ch in self.parts.values() for p, _, _ in ch])
        return p.min(0), p.max(0)

    def save(self, path, horizon=False, far=None):
        """Write path (.glb), with shared PNGs in tex/ beside it.
        far: a second mesh drawn in place of this one more than 450 m away.
        horizon: name the meshes GROUND_, drawn at any distance (backdrop only)."""
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        blob = bytearray()
        doc = {'asset': {'version': '2.0', 'generator': 'SARE Meridian kit'}, 'scene': 0, 'scenes': [{'nodes': []}],
               'nodes': [], 'meshes': [], 'materials': [], 'accessors': [], 'bufferViews': [], 'images': [],
               'textures': [], 'samplers': [{'wrapS': 10497, 'wrapT': 10497}]}
        slots = {}

        def view(data, target):
            while len(blob) % 4:
                blob.append(0)
            doc['bufferViews'].append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': data.nbytes, 'target': target})
            blob.extend(data.tobytes())
            return len(doc['bufferViews']) - 1

        def accessor(data, kind, ctype, target=34962, **more):
            doc['accessors'].append({'bufferView': view(data, target), 'componentType': ctype, 'count': len(data),
                                     'type': kind, **more})
            return len(doc['accessors']) - 1
        meshes = [(ro, mat, chunks, '') for (ro, mat), chunks in sorted(self.parts.items())]
        if far:
            meshes += [(ro, mat, chunks, 'FAR_') for (ro, mat), chunks in sorted(far.parts.items())]
        for ro, mat, chunks, reach in meshes:
            p = np.vstack([c[0] for c in chunks])
            uv = np.vstack([c[1] for c in chunks])
            col = np.vstack([c[2] for c in chunks])
            if mat not in slots:
                m = MATERIALS[mat]
                entry = {'name': mat, 'pbrMetallicRoughness': {'metallicFactor': 0, 'roughnessFactor': 1}}
                if m.make:
                    doc['images'].append({'uri': f"tex/{write_texture(mat, os.path.join(folder, 'tex'))}"})
                    doc['textures'].append({'source': len(doc['images']) - 1, 'sampler': 0})
                    entry['pbrMetallicRoughness']['baseColorTexture'] = {'index': len(doc['textures']) - 1}
                    for file in write_surface(mat, os.path.join(folder, 'tex')):
                        doc['images'].append({'uri': f'tex/{file}'})
                        doc['textures'].append({'source': len(doc['images']) - 1, 'sampler': 0})
                        slot = {'index': len(doc['textures']) - 1}
                        if file.endswith('-bumps.png'):
                            entry['normalTexture'] = slot
                        elif file.endswith('-glow.png'):
                            entry['emissiveTexture'], entry['emissiveFactor'] = slot, [1, 1, 1]
                        else:
                            entry['pbrMetallicRoughness']['metallicRoughnessTexture'] = slot
                            entry['pbrMetallicRoughness']['metallicFactor'] = int(file.endswith('-gloss.png'))
                if m.alpha:
                    entry['alphaMode'] = m.alpha
                doc['materials'].append(entry)
                slots[mat] = len(doc['materials']) - 1
            row = np.column_stack([p[:, 0], p[:, 2], -p[:, 1], uv]).astype('<f4')
            c8 = (np.clip(col, 0, 1) * 65535 + 0.5).astype('<u2')
            key = np.column_stack([np.round(row, 4).view('<u4'), c8.view('<u4')])
            _, first, index = np.unique(key, axis=0, return_index=True, return_inverse=True)
            row, c8 = row[first], c8[first]
            attr = {'POSITION': accessor(row[:, :3].copy(), 'VEC3', 5126, min=short(row[:, :3].min(0)),
                                         max=short(row[:, :3].max(0)))}
            if ro != COL:
                attr['TEXCOORD_0'] = accessor(row[:, 3:].copy(), 'VEC2', 5126)
                attr['COLOR_0'] = accessor(c8, 'VEC4', 5123, normalized=True)
            small = len(row) < 65535                    # half the size, and nearly every mesh fits
            index = accessor(index.reshape(-1).astype('<u2' if small else '<u4'), 'SCALAR', 5123 if small else 5125, 34963)
            label = PREFIX[ro] + reach + mat
            if horizon:
                label = f'GROUND_WATER_{mat}' if ro == WATER else f'{PREFIX[ro]}GROUND_{mat}'
            doc['meshes'].append({'name': label, 'primitives': [
                {'attributes': attr, 'indices': index, 'material': slots[mat]}]})
            doc['nodes'].append({'name': label, 'mesh': len(doc['meshes']) - 1})
            doc['scenes'][0]['nodes'].append(len(doc['nodes']) - 1)
        doc['buffers'] = [{'byteLength': len(blob)}]
        for k in ('images', 'textures'):
            if not doc[k]:
                del doc[k]
        text = json.dumps(doc, separators=(',', ':')).encode()
        text += b' ' * (-len(text) % 4)
        blob += bytes(-len(blob) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(text) + len(blob), len(text), b'JSON') + text
                    + struct.pack('<I4s', len(blob), b'BIN\0') + blob)


# --- The world -----------------------------------------------------------------

class World:
    """The Studio world: a tree of placed models, props and lights."""

    def __init__(self):
        self.nodes, self.groups, self.models, self.far = [], {}, {}, {}
        self.prop_models, self.instances = {}, []
        self.prop_lights = {}
        self.on_call = set()            # props with no copy in the map, for scripts
        self.footprints = []            # (shapely polygon, sRGB hex): buildings on the radar map
        self.markers = {}               # 'duty.police': (x, y, z, heading) for the RP scripts
        self.cameras = {}               # name: (eye, target, hour)

    def _node(self, name, parent=None, **more):
        parent = self.group(parent) if parent else None     # may add nodes first
        node = {'id': len(self.nodes) + 1, 'name': name, **more}
        if parent:
            node['parent'] = parent
        self.nodes.append(node)
        return node['id']

    def group(self, path):
        """'Downtown/Block 3' -> the id of that folder in Studio's Explorer."""
        if path not in self.groups:
            head, _, tail = path.rpartition('/')
            self.groups[path] = self._node(tail, head or None)
        return self.groups[path]

    def join(self, other):
        """Take over everything in another world (a part made on its own)."""
        ids = {}
        paths = {v: k for k, v in other.groups.items()}
        for node in other.nodes:
            if node['id'] in paths:                     # folders with the same path become one
                ids[node['id']] = self.group(paths[node['id']])
                continue
            other_id = node['id']
            node = {**node, 'id': len(self.nodes) + 1}
            if 'parent' in node:
                node['parent'] = ids[node['parent']]
            if 'gameplay' in node:                      # doors come before what opens them
                actions = [{**a, 'node': ids[a['node']]} for a in node['gameplay']['actions']]
                node['gameplay'] = {**node['gameplay'], 'actions': actions}
            ids[other_id] = node['id']
            self.nodes.append(node)
        for name in other.models.keys() & self.models.keys() | other.prop_models.keys() & self.prop_models.keys():
            raise ValueError(f'two parts made a model called {name}')
        self.models.update(other.models)
        self.far.update(other.far)
        for name, (_, files, triangles) in other.prop_models.items():
            self.prop_models[name] = (len(self.prop_models), files, triangles)
        self.prop_lights.update(other.prop_lights)
        self.on_call |= other.on_call
        self.instances += other.instances
        self.footprints += other.footprints
        self.markers.update(other.markers)
        self.cameras.update(other.cameras)

    def model(self, name, mesh, horizon=False):
        """Store a mesh as models/<name>.glb. Place it as often as you like.
        horizon: ground that is drawn at any distance."""
        if name in self.models:
            raise ValueError(f'model {name} is already there')
        low, high = mesh.bounds()
        far = mesh.far() if high[2] - low[2] > FAR_HEIGHT and not horizon else None
        mesh.save(os.path.join(OUT, 'models', name + '.glb'), horizon, far)
        self.models[name] = mesh.triangles()
        self.far[name] = far.triangles() if far else 0
        return name

    def place(self, model, at, turn=0.0, group=None, name=None, light=None, scale=1.0):
        """A copy of a model as one Studio object. light: see `light`."""
        s = [scale] * 3 if np.isscalar(scale) else list(scale)
        more = {'light': light} if light else {}
        return self._node(name or model, group, asset=f'self:models/{model}.glb',
                          transform={'position': [round(float(v), 3) for v in at], 'rotation': [0, 0, round(turn, 2)],
                                     'scale': s}, **more)

    @staticmethod
    def light(colour='#ffd9a0', size=1.0, radius=9.0, offset=(0, 0, 3)):
        """A lamp from dusk to dawn. The 32 nearest the camera light surfaces, the others paint a pool."""
        return {'color': [round(float(v), 3) for v in rgb(colour)], 'size': size, 'radius': radius, 'offset': list(offset)}

    def prop_model(self, name, *levels, lights=()):
        """A small thing placed many times: 1-4 meshes, most detailed first.
        lights: the lamps on every copy, see `light`."""
        if name in self.prop_models:
            raise ValueError(f'prop {name} is already there')
        files = []
        for k, mesh in enumerate(levels):
            files.append(f'models/prop_{name}-{k}.glb')
            mesh.save(os.path.join(OUT, files[-1]))
        self.prop_models[name] = (len(self.prop_models), files, [m.triangles() for m in levels])
        if lights:
            self.prop_lights[name] = list(lights)
        return name

    def furniture(self, name, simple):
        """A piece from tools/furniture as a prop. simple: the mesh farther off."""
        if name not in self.prop_models:
            source = os.path.join(ROOT, 'tools', 'furniture', 'models', name + '.glb')
            files = [f'models/prop_furniture_{name}-{k}.glb' for k in range(2)]
            simple.save(os.path.join(OUT, files[1]))
            shutil.copy(source, os.path.join(OUT, files[0]))
            with open(source, 'rb') as f:
                f.seek(12)
                doc = json.loads(f.read(4 + struct.unpack('<I', f.read(4))[0])[4:])
            count = sum(doc['accessors'][p['indices']]['count'] // 3 for n in doc['nodes'] if not n['name'].startswith('COL_')
                        for p in doc['meshes'][n['mesh']]['primitives'])
            self.prop_models[name] = (len(self.prop_models), files, [count, simple.triangles()])
        return name

    def show_car(self, kind, colour):
        """One of the game's cars as a prop, nose to +y."""
        name = f"car_{kind}_{colour.lstrip('#')}"
        if name not in self.prop_models:
            files = [f'models/prop_{name}-{k}.glb' for k in range(3)]
            source = os.path.join(ROOT, 'content', 'sare-rp-town', 'vehicles', kind + '.glb')
            self.prop_models[name] = (len(self.prop_models), files, showcars.save(source, colour, [os.path.join(OUT, f) for f in files]))
        return name

    def prop(self, name, x, y, z, turn=0.0, scale=1.0):
        """One copy of a prop. turn in degrees, counter-clockwise from above."""
        self.instances.append((name, float(x), float(y), float(z), math.radians(turn), float(scale)))

    def write(self, settings, spawn, scene=None, lod=(60, 160)):
        used = [n for n in self.prop_models if n in self.on_call or any(i[0] == n for i in self.instances)]
        index = {n: k for k, n in enumerate(used)}
        with open(os.path.join(OUT, 'props.json'), 'w', encoding='utf-8') as f:
            json.dump({'lod_distances': list(lod), 'models': [{'name': n, 'lods': self.prop_models[n][1],
                                                                              **({'lights': self.prop_lights[n]} if n in self.prop_lights else {})} for n in used],
                       'instances': [[index[n], *(round(v, 3) for v in rest)] for n, *rest in self.instances
                                     if n in index]}, f, separators=(',', ':'))
        with open(os.path.join(OUT, 'layout.json'), 'w', encoding='utf-8') as f:
            json.dump({'format': 'sare-world-layout', 'version': 2, 'next_id': len(self.nodes) + 1,
                       'settings': settings, 'nodes': self.nodes}, f, separators=(',', ':'))
        town = os.path.join(ROOT, 'content', 'sare-rp-town')
        with open(os.path.join(town, 'content.json'), encoding='utf-8') as f:
            town_manifest = json.load(f)
        shutil.copytree(os.path.join(town, 'vehicles'), os.path.join(OUT, 'vehicles'), dirs_exist_ok=True)
        world = {'layout': 'layout.json', 'props': 'props.json', 'spawn': [round(v, 2) for v in spawn]}
        if scene:
            world['scene'] = scene
        with open(os.path.join(OUT, 'content.json'), 'w', encoding='utf-8') as f:
            json.dump({'id': PACK_ID, 'name': 'SARE RP Port Meridian', 'version': '0.3.0', 'license': 'CC0-1.0',
                       'author': 'SARE contributors',
                       'description': 'A sunny coast city for roleplay: downtown towers, a beach with a pier, a port, '
                                      'villas in the hills and a dry edge of town. Made for SARE Studio: open it '
                                      'there and change anything.',
                       'world': world,
                       'vehicles': town_manifest['vehicles']}, f, indent=2)

    def report(self):
        placed = {}
        for n in self.nodes:
            a = n.get('asset', '')
            if a.startswith('self:models/'):
                m = a[12:-4]
                placed[m] = placed.get(m, 0) + 1
        world = sum(self.models[m] * k for m, k in placed.items())
        near = sum(self.prop_models[i[0]][2][0] for i in self.instances)
        far = sum(self.prop_models[i[0]][2][-1] for i in self.instances)
        print(f'{len(self.nodes)} Studio objects, {world:,} triangles in {len(self.models)} models; '
              f'{len(self.instances):,} props, {near:,} triangles at full detail and {far:,} far away')
        print(f'far stand-ins: {sum(self.far[m] * k for m, k in placed.items()):,} triangles')
        for m, k in sorted(placed.items(), key=lambda q: -self.far[q[0]] * q[1])[:12]:
            print(f'  far {self.far[m] * k:>9,}  {m} x{k}')
        for m, k in sorted(placed.items(), key=lambda q: -self.models[q[0]] * q[1])[:12]:
            print(f'  {self.models[m] * k:>9,}  {m} x{k}')


__all__ = [n for n in dir() if not n.startswith('_')] + ['Polygon', 'box']
