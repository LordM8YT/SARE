"""The MakeHuman body, clothes and hair (all CC0) as plain numpy arrays.

`MPFB` is `src/mpfb/data` from https://github.com/makehumancommunity/mpfb2 and
`WARDROBE` is `assets/human` from https://github.com/abdulrehman043/humanforge,
which holds the CC0 system and community assets in one place (see its
LICENSE.ASSETS.md for the author of each). Only data is read from them.
"""
import gzip
import json
import struct
from pathlib import Path

import numpy as np

TYPES = {5120: 'i1', 5121: 'u1', 5122: '<i2', 5123: '<u2', 5125: '<u4', 5126: '<f4'}
WIDTH = {'SCALAR': 1, 'VEC2': 2, 'VEC3': 3, 'VEC4': 4, 'MAT4': 16}


class Glb:
    def __init__(self, path):
        data = Path(path).read_bytes()
        if data[:2] == b'\x1f\x8b':
            data = gzip.decompress(data)
        size = struct.unpack('<I', data[12:16])[0]
        self.json = json.loads(data[20:20 + size])
        self.bin = data[28 + size:]

    def read(self, index):
        a = self.json['accessors'][index]
        view = self.json['bufferViews'][a['bufferView']]
        kind, width = np.dtype(TYPES[a['componentType']]), WIDTH[a['type']]
        start = view.get('byteOffset', 0) + a.get('byteOffset', 0)
        stride = view.get('byteStride') or kind.itemsize * width
        rows = np.lib.stride_tricks.as_strided(
            np.frombuffer(self.bin, np.uint8, (a['count'] - 1) * stride + kind.itemsize * width, start),
            (a['count'], kind.itemsize * width), (stride, 1))
        out = np.ascontiguousarray(rows).view(kind).reshape(a['count'], width)
        if a.get('normalized'):
            out = out / np.iinfo(kind).max
        return out


def mixed(value, low, middle, high):
    if value < 0.5:
        return {low: 1 - 2 * value, middle: 2 * value}
    return {middle: 2 - 2 * value, high: 2 * value - 1}


class Human:
    """One body shape. `shape` values go from 0 to 1 as in MakeHuman; `details`
    are extra targets and how much of each."""

    MAN = 0, 0.075, 0.51, 1.031, 1.567, 1.816  # ground, ankle, knee, hip, neck, top

    def __init__(self, mpfb, wardrobe, shape, details):
        self.shape = shape
        self.mpfb, self.wardrobe = Path(mpfb), Path(wardrobe)
        points, uvs, faces, group = [], [], [], ''
        for line in (self.mpfb / '3dobjs/base.obj').read_text().splitlines():
            p = line.split()
            if not p:
                continue
            if p[0] == 'v':
                points.append([float(x) for x in p[1:4]])
            elif p[0] == 'vt':
                uvs.append([float(p[1]), 1 - float(p[2])])
            elif p[0] == 'g':
                group = p[1]
            elif p[0] == 'f' and group == 'body':
                corners = [tuple(int(n) - 1 for n in c.split('/')[:2]) for c in p[1:]]
                faces += [(corners[0], corners[i], corners[i + 1]) for i in range(1, len(corners) - 1)]
        self.points, self.uvs, self.faces = np.array(points), np.array(uvs), np.array(faces)
        for name, weight in {**self.macro(**shape), **details}.items():
            self.morph(name, weight)
        self.points *= 0.1  # decimetres
        groups = json.loads((self.mpfb / 'mesh_metadata/basemesh_vertex_groups.json').read_text())
        self.groups = {k: np.concatenate([np.arange(a, b + 1) for a, b in v]) for k, v in groups.items()}
        self.points[:, 1] -= self.points[self.groups['joint-ground'], 1].mean()
        rig = json.loads((self.mpfb / 'rigs/standard/rig.mixamo.json').read_text())['bones']
        self.manifest = json.loads((self.wardrobe / 'manifest.json').read_text())
        self.bones = [b['name'].split(':')[1] for b in self.manifest['bones']]
        self.parents = [b['parent'] for b in self.manifest['bones']]

        def place(joint):
            verts = self.groups[joint['cube_name']] if joint['strategy'] == 'CUBE' else joint['vertex_indices']
            return self.points[verts].mean(0)
        self.heads = np.array([place(rig['mixamorig:' + b]['head']) for b in self.bones])
        self.tails = np.array([place(rig['mixamorig:' + b]['tail']) for b in self.bones])
        full = np.zeros((len(self.points), len(self.bones)))
        weights = json.loads((self.mpfb / 'rigs/standard/weights.mixamo.json').read_text())['weights']
        for name, pairs in weights.items():
            pairs = np.array(pairs)
            full[pairs[:, 0].astype(int), self.bones.index(name.split(':')[1])] = pairs[:, 1]
        self.joints = np.argsort(-full, 1)[:, :4]
        self.weights = np.take_along_axis(full, self.joints, 1)
        self.weights /= np.maximum(self.weights.sum(1, keepdims=True), 1e-9)

    def morph(self, name, weight):
        path = self.mpfb / f'targets/{name}.target.gz'
        if not weight:
            return
        if not path.exists():
            raise SystemExit(f'no target {name}')
        rows = [line.split() for line in gzip.open(path, 'rt') if line.strip() and line[0] != '#']
        if not rows:
            return
        index = np.array([int(r[0]) for r in rows])
        self.points[index] += np.array([[float(x) for x in r[1:4]] for r in rows]) * weight

    def macro(self, gender, age, muscle, weight, height, proportions, races, cup=0.5, firm=0.5):
        out = {}
        ages = {'young': 1 - (age - 0.5) * 2, 'old': (age - 0.5) * 2}
        for g, gw in (('female', 1 - gender), ('male', gender)):
            for a, aw in ages.items():
                for race, rw in races.items():
                    out[f'macrodetails/{race}-{g}-{a}'] = rw * gw * aw
                for m, mw in mixed(muscle, 'minmuscle', 'averagemuscle', 'maxmuscle').items():
                    for w, ww in mixed(weight, 'minweight', 'averageweight', 'maxweight').items():
                        key, amount = f'{g}-{a}-{m}-{w}', gw * aw * mw * ww
                        out[f'macrodetails/universal-{key}'] = amount
                        out[f'macrodetails/height/{key}-{"maxheight" if height > 0.5 else "minheight"}'] = amount * abs(2 * height - 1)
                        kind = 'idealproportions' if proportions > 0.5 else 'uncommonproportions'
                        out[f'macrodetails/proportions/{key}-{kind}'] = amount * abs(2 * proportions - 1)
                        for c, cw in mixed(cup, 'mincup', 'averagecup', 'maxcup').items():
                            for f, fw in mixed(firm, 'minfirmness', 'averagefirmness', 'maxfirmness').items():
                                if g == 'female' and (c, f) != ('averagecup', 'averagefirmness'):
                                    out[f'breast/{key}-{c}-{f}'] = amount * cw * fw
        return {k: v for k, v in out.items() if v > 1e-6}

    def measure(self, collars):
        """The places that clothes are cut and fitted by. `collars` are the
        points under any collar: the face ends above them."""
        from scipy.spatial import cKDTree
        self.used = np.unique(self.faces[:, :, 0])
        a, b, c = (self.points[self.faces[:, i, 0]] for i in range(3))
        flat = np.cross(b - a, c - a)
        self.normals = np.zeros_like(self.points)
        for i in range(3):
            np.add.at(self.normals, self.faces[:, i, 0], flat)
        self.normals /= np.maximum(np.linalg.norm(self.normals, axis=1, keepdims=True), 1e-12)
        full = np.zeros((len(self.points), len(self.bones)))
        np.put_along_axis(full, self.joints, self.weights, 1)

        def held_by(*names):
            return full[:, [i for i, b in enumerate(self.bones) if b.startswith(names)]].sum(1)
        at = {b: self.heads[i] for i, b in enumerate(self.bones)}
        self.waist = at['Hips'][1] + 0.01
        region = np.full(len(self.points), 2)
        region[(self.points[:, 1] < self.waist) & (held_by('Left', 'Right') - held_by('LeftUpLeg', 'RightUpLeg', 'LeftLeg', 'RightLeg', 'LeftFoot', 'RightFoot',
                                                                                      'LeftToe', 'RightToe') < 0.5)] = 1
        region[held_by('LeftHand', 'RightHand') > 0.6] = 3
        neck = held_by('Neck', 'Head') > 0.5
        neck[collars] = False
        region[neck] = 4
        self.region_of_faces = np.array(['', 'legs', 'torso', 'hands', 'head'])[region[self.faces[:, :, 0]].max(1)]
        limbs = held_by('LeftArm', 'RightArm', 'LeftFore', 'RightFore', 'LeftHand', 'RightHand', 'Head', 'Neck')
        self.trunk_index = self.used[limbs[self.used] < 0.3]
        self.trunk, self.trunk_normals = cKDTree(self.points[self.trunk_index]), self.normals[self.trunk_index]
        self.shoulder = abs(at['LeftArm'][0]) - 0.02
        self.chest = self.shoulder * 0.62
        self.landmarks = [0, at['LeftFoot'][1], at['LeftLeg'][1], at['Hips'][1], at['Neck'][1], self.points[self.used][:, 1].max()]
        self.hips, self.belt = (self.waist - 0.22, self.waist + 0.10), (self.waist - 0.06, self.waist + 0.12)

    def copy(self, points):
        out = object.__new__(Human)
        out.__dict__.update(self.__dict__, points=points)
        return out

    def body(self, hidden):
        """The skin that `hidden` base points do not cover, as a part."""
        gone = np.zeros(len(self.points), bool)
        gone[hidden] = True
        faces = self.faces[~gone[self.faces[:, :, 0]].any(1)]
        corners, index = np.unique(faces.reshape(-1, 2), axis=0, return_inverse=True)
        out = Part('skin', self.points[corners[:, 0]], self.uvs[corners[:, 1]], index.reshape(-1, 3),
                   self.joints[corners[:, 0]], self.weights[corners[:, 0]], corners[:, 0])
        out.base = corners[:, 0]
        return out

    def wear(self, kind, name):
        """Hair, clothes, eyes and so on, fitted to this body."""
        entry = next(p for p in self.manifest['proxies'] if p['kind'] == kind and p['id'] == name)
        glb = Glb(self.wardrobe / entry['file'])
        primitive = glb.json['meshes'][0]['primitives'][0]
        get = {k: glb.read(v) for k, v in primitive['attributes'].items()}
        size = np.array([abs(self.points[a, k] - self.points[b, k]) / d for k, (a, b, d) in enumerate(entry['scale'])])
        refs, share = get['_REFS'].astype(int), get['_REFW']
        points = (self.points[refs] * share[:, :, None]).sum(1) + get['_OFFS'] * size
        part = Part(name, points, get['TEXCOORD_0'], glb.read(primitive['indices']).reshape(-1, 3).astype(int),
                    get['_JOINTS'].astype(int), get['_WEIGHTS'], None)
        ranges = entry.get('deleteVerts', [])
        part.hides = np.concatenate([np.arange(a, b + 1) for a, b in ranges]) if ranges else np.array([], int)
        part.pictures = [self.wardrobe / entry[k] if entry.get(k) else None for k in ('texture', 'normalTexture')]
        return part


class Part:
    def __init__(self, name, points, uvs, faces, joints, weights, same):
        self.name, self.points, self.uvs, self.faces = name, points, uvs, faces
        self.joints, self.weights = joints, weights
        # Points split only for the picture's seams keep one normal.
        if same is None:
            _, same = np.unique(np.round(points, 5), axis=0, return_inverse=True)
        same = np.unique(same.reshape(-1), return_inverse=True)[1]
        a, b, c = (points[faces[:, i]] for i in range(3))
        flat = np.cross(b - a, c - a)
        total = np.zeros((same.max() + 1, 3))
        for i in range(3):
            np.add.at(total, same[faces[:, i]], flat)
        self.normals = total[same]
        self.normals /= np.maximum(np.linalg.norm(self.normals, axis=1, keepdims=True), 1e-12)

    def like(self, points, uvs, faces, near):
        """A copy with other triangles; the rest as at the points `near`."""
        out = object.__new__(Part)
        out.__dict__.update(self.__dict__, points=points, uvs=uvs, faces=faces)
        for key in ('joints', 'weights', 'normals', 'light', 'base'):
            if hasattr(self, key):
                setattr(out, key, getattr(self, key)[near])
        return out

    def keep(self, faces):
        """A copy with only some of the triangles."""
        used, index = np.unique(self.faces[faces], return_inverse=True)
        return self.like(self.points[used], self.uvs[used], index.reshape(-1, 3), used)
