#!/usr/bin/env python3
"""Build SARE's people from CC0 MakeHuman data: two bodies, their faces, hair,
clothes and props, and everything they do.

    python build.py --mpfb .../src/mpfb/data --wardrobe .../assets/human \\
        --clips .../meshy/m_casual --out ../../native/assets/characters/sare-default.glb

Needs numpy, scipy, Pillow and bpy (only to thin out the triangles and to
measure how open each corner is to the sky). `--only jbib.3,head` makes just
those, to look at while working on them.
"""
import argparse
import io
import json
import struct
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFile
from scipy import ndimage
from scipy.spatial.transform import Rotation as R

import wardrobe
from cloth import bumps, clip, grey, islands, picture, thin
from gestures import Body, gestures
from held import held
from human import Human
from motion import Clip, retarget

# Room for JPEG files of fine weaves.
ImageFile.MAXBLOCK = 2 ** 23


class Atlas:
    def __init__(self, size):
        self.colour = np.zeros((size, size, 4), np.float32)
        self.normal = np.full((size, size, 3), (0.5, 0.5, 1.0), np.float32)
        self.rough = np.full((size, size), 0.9, np.float32)

    def add(self, part, place, size, colour, normal, rough):
        """Copy the piece of `colour` that `part` uses to `place`, and move its
        texture coordinates there."""
        lo, hi = part.uvs.min(0), part.uvs.max(0)
        margin = 0.006
        lo, hi = np.maximum(lo - margin, 0), np.minimum(hi + margin, 1)
        x, y = place
        w, h = size

        def cut(image):
            H, W = image.shape[:2]
            box = (lo[0] * W, lo[1] * H, hi[0] * W, hi[1] * H)
            layers = image if image.ndim == 3 else image[..., None]
            out = [np.asarray(Image.fromarray(layers[..., k]).resize((w, h), Image.LANCZOS, box=box))
                   for k in range(layers.shape[2])]
            return np.clip(np.dstack(out), 0, 1)
        colour, normal, rough = cut(colour), cut(normal), cut(rough)[..., 0]
        part.uvs = (part.uvs - lo) / (hi - lo)
        mask = Image.new('1', (w, h))
        draw = ImageDraw.Draw(mask)
        for triangle in part.uvs[part.faces] * (w, h):
            draw.polygon([tuple(p) for p in triangle], fill=1)
        used = np.asarray(mask)
        colour[..., 3] = 1
        # Spread the edges outwards, so nothing foreign bleeds in from afar.
        near = ndimage.distance_transform_edt(~used, return_distances=False, return_indices=True)
        colour[..., :3] = colour[near[0], near[1], :3]
        normal, rough = normal[near[0], near[1]], rough[near[0], near[1]]
        self.put(place, colour, normal, rough)
        part.uvs = (part.uvs * (w, h) + (x, y)) / len(self.colour)

    def put(self, place, colour, normal, rough):
        x, y = place
        h, w = colour.shape[:2]
        self.colour[y:y + h, x:x + w] = colour
        self.normal[y:y + h, x:x + w] = normal
        self.rough[y:y + h, x:x + w] = rough


class Skin:
    """The body's own skin: its pieces between clothes, and a picture of it for
    every face. The head has most of the picture and the hands a good part."""

    #        place, size
    SPOTS = {'head': ((0, 0), (632, 1184)), 'hands': ((640, 616), (608, 292)), 'rest': ((640, 0), (608, 608))}
    SIZE = 1248, 1184

    def __init__(self, human):
        self.human = human
        self.full = full = human.body([])
        which = islands(full)
        names = np.empty(len(full.faces), object)
        for i in np.unique(which):
            mine = which == i
            uv = full.uvs[full.faces[mine]].reshape(-1, 2)
            u, v = (uv.min(0) + uv.max(0)) / 2
            region = human.region_of_faces[mine]
            heads = (region == 'head').mean()
            # The mouth and the eye sockets are never seen.
            names[mine] = ('head' if mine.sum() > 5000 and heads > 0.5 else 'hands' if v > 0.8 and 0.35 < u < 0.77 and (region == 'hands').mean() > 0.5
                           else 'inside' if heads > 0.9 and mine.sum() < 5000 and uv[:, 1].min() > 0.13 else 'rest')
        self.names = names
        human.outside = names != 'inside'
        self.boxes = {}
        for name, (place, size) in self.SPOTS.items():
            used = np.unique(full.faces[names == name])
            uv = full.uvs[used]
            lo, hi = (np.zeros(2), np.ones(2)) if name == 'rest' else (uv.min(0) - 0.003, uv.max(0) + 0.003)
            self.boxes[name] = lo, hi
            full.uvs[used] = ((uv - lo) / (hi - lo) * size + place) / self.SIZE

    def piece(self, region, hides, share=1.0):
        gone = np.zeros(len(self.human.points), bool)
        gone[hides] = True
        faces = (self.human.region_of_faces == region) & (self.names != 'inside') & ~gone[self.human.faces[:, :, 0]].any(1)
        return thin(self.full.keep(faces), share, True) if faces.any() else None

    def pictures(self, shares):
        face = sum(share * picture(self.human.wardrobe / f'skins/{name}_2k.webp') for name, share in shares.items())
        # Clothes hide the chest and hips; nobody needs a picture of those.
        h, w = face.shape[:2]
        mask = Image.new('L', (w, h))
        draw = ImageDraw.Draw(mask)
        points = self.human.points[self.human.faces[:, :, 0]].mean(1)
        low, high = np.interp([0.88, 1.40], self.human.MAN, self.human.landmarks)
        private = (self.names == 'rest') & (points[:, 1] > low) & (points[:, 1] < high) & (np.abs(points[:, 0]) < self.human.shoulder)
        source = self.human.uvs[self.human.faces[:, :, 1]]
        for triangle in source[private] * (w, h):
            draw.polygon([tuple(p) for p in triangle], fill=255)
        mask = ndimage.gaussian_filter(np.asarray(mask, np.float32) / 255, 6)[..., None]
        used = Image.new('L', (w, h))
        draw = ImageDraw.Draw(used)
        for triangle in source * (w, h):
            draw.polygon([tuple(p) for p in triangle], fill=255)
        used = np.asarray(used, np.float32) / 255
        smooth = np.dstack([ndimage.gaussian_filter(face[..., k] * used, 40) for k in range(3)]) / np.maximum(ndimage.gaussian_filter(used, 40), 1e-3)[..., None]
        face = face * (1 - mask) + smooth * mask
        relief = bumps(grey(face), 3.0, 0.7, 8)
        # The T-zone shines a little; brows, stubble and lips stay dull.
        shine = np.clip(0.60 - (ndimage.gaussian_filter(grey(face), 6) - np.median(grey(face)[used > 0])) * 0.25, 0.45, 0.75)
        out = [np.zeros((self.SIZE[1], self.SIZE[0], k), np.float32) for k in (3, 3, 1)]
        for name, ((x, y), size) in self.SPOTS.items():
            lo, hi = self.boxes[name]
            box = lo[0] * w, lo[1] * h, hi[0] * w, hi[1] * h
            for full, image in zip(out, (face, relief, shine[..., None])):
                for k in range(image.shape[2]):
                    full[y:y + size[1], x:x + size[0], k] = np.asarray(Image.fromarray(image[..., k].astype(np.float32)).resize(size, Image.LANCZOS, box=box))
        return [np.clip(image, 0, 1) for image in out]


def faced(human, face):
    """The same body with another face: only what is in front of the ears and
    above the jaw changes, so all hair and every collar fits everybody."""
    shape = {**human.shape, 'races': face['races'], 'age': face.get('age', human.shape['age'])}
    other = Human(human.mpfb, human.wardrobe, shape, face.get('more', {}))
    ear, chin = human.ear, human.chin
    p = human.points
    behind = human.used[(np.abs(p[human.used][:, 2] - ear[2]) < 0.02) & (p[human.used][:, 1] > ear[1] - 0.03)]
    moved = other.points + (p[behind] - other.points[behind]).mean(0)
    smooth = lambda x: np.clip(x, 0, 1) ** 2 * (3 - 2 * np.clip(x, 0, 1))  # noqa: E731
    share = smooth((p[:, 2] - ear[2] - 0.005) / 0.045) * smooth((p[:, 1] - chin + 0.035) / 0.035) * smooth((human.eyes[0][1] + 0.075 - p[:, 1]) / 0.03)
    return human.copy(p + (moved - p) * share[:, None])


def openness(parts, others=(), rays=24, reach=0.35):
    """How much of its surroundings every corner sees: dark under a chin and
    inside a collar."""
    import bpy  # noqa: F401, which brings mathutils
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    points, faces, start = [], [], 0
    for p in [*parts, *others]:
        points.append(p.points)
        faces.append(p.faces + start)
        start += len(p.points)
    tree = BVHTree.FromPolygons(np.concatenate(points).tolist(), np.concatenate(faces).tolist())
    i = np.arange(rays) + 0.5
    up, round_ = np.arccos(1 - 2 * i / rays), np.pi * (1 + 5 ** 0.5) * i
    ways = np.stack([np.cos(round_) * np.sin(up), np.sin(round_) * np.sin(up), np.cos(up)], 1)
    for p in parts:
        light = np.empty(len(p.points))
        for k, (point, normal) in enumerate(zip(p.points, p.normals)):
            seen = total = 0.0
            origin = Vector(point + normal * 0.003)
            facing = ways @ normal
            for way, amount in zip(ways[facing > 0.05], facing[facing > 0.05]):
                hit = tree.ray_cast(origin, Vector(way), reach)
                total += amount
                seen += amount * (1.0 if hit[3] is None else (hit[3] / reach) ** 0.7)
            light[k] = seen / max(total, 1e-6)
        p.light = light


def packed(image, quality=84):
    """A picture as a file: JPEG, or PNG when it has see-through parts."""
    out = io.BytesIO()
    pixels = (np.clip(image, 0, 1) * 255 + 0.5).astype(np.uint8).squeeze()
    if pixels.ndim == 3 and pixels.shape[2] in (2, 4):
        # Few steps of light in hair and brows: nobody sees it, and it is half the size.
        pixels[..., :-1] = np.round(pixels[..., :-1] / 8) * 8.2
        pixels[..., -1] = np.round(pixels[..., -1] / 17) * 17
    pixels = Image.fromarray(pixels)
    if pixels.mode in ('RGB', 'L') and min(pixels.size) > 16:
        pixels.save(out, 'JPEG', quality=quality, subsampling=0 if quality > 86 else 2, optimize=True)
    else:
        pixels.save(out, 'PNG', optimize=True)
    return out.getvalue()


def half(image):
    size = image.shape[1] // 2, image.shape[0] // 2
    layers = [np.asarray(Image.fromarray(image[..., k]).resize(size, Image.BOX)) for k in range(image.shape[2])]
    return np.dstack(layers)


class Material:
    """`rough` is one number or a picture of it."""

    def __init__(self, name, colour, normal=None, rough=0.88, tint=(1, 1, 1)):
        self.name, self.tint = name, tint
        self.average = colour[..., :3].reshape(-1, colour[..., :3].shape[2]).mean(0)
        self.colour, self.small = packed(colour), half(half(half(colour))) if min(colour.shape[:2]) > 64 else colour
        self.normal = packed(half(normal), 90) if normal is not None else None
        self.rough = packed(half(np.concatenate([rough * 0 + 1, rough, rough * 0], 2))) if isinstance(rough, np.ndarray) else rough

    def flat(self):
        """The same without a picture, for who is far away: the corners have
        its colours."""
        out = object.__new__(Material)
        out.name, out.average, out.colour, out.normal, out.rough = self.name, self.average, None, None, 0.9
        return out


def linear(c):
    c = np.asarray(c, float)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


class Writer:
    def __init__(self):
        self.bin, self.views, self.accessors, self.known = bytearray(), [], [], {}
        self.images, self.materials = [], []

    def view(self, data):
        if data not in self.known:
            self.bin += b'\0' * (-len(self.bin) % 4)
            self.known[data] = len(self.views)
            self.views.append({'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data)})
            self.bin += data
        return self.known[data]

    def add(self, array, kind, dtype='<f4', edges=False, share=False):
        """`share`: numbers from 0 to 1 (or -1 to 1) kept as whole ones."""
        if share:
            array = np.round(np.clip(array, -1, 1) * np.iinfo(dtype).max)
        array = np.ascontiguousarray(array, dtype)
        a = {'bufferView': self.view(array.tobytes()), 'count': len(array), 'type': kind,
             'componentType': {'<f4': 5126, '<u2': 5123, '|u1': 5121, '<u4': 5125, '<i2': 5122}[np.dtype(dtype).str]}
        if share:
            a['normalized'] = True
        if edges:
            flat = array.reshape(len(array), -1)
            a['min'], a['max'] = flat.min(0).tolist(), flat.max(0).tolist()
        self.accessors.append(a)
        return len(self.accessors) - 1

    def image(self, data):
        made = {'bufferView': self.view(data), 'mimeType': 'image/png' if data[:4] == b'\x89PNG' else 'image/jpeg'}
        if made not in self.images:
            self.images.append(made)
        return {'index': self.images.index(made)}

    def material(self, m):
        surface = {'roughnessFactor': 1 if isinstance(m.rough, bytes) else round(m.rough, 3), 'metallicFactor': 0}
        made = {'name': m.name, 'alphaMode': 'MASK', 'doubleSided': True, 'pbrMetallicRoughness': surface}
        if m.colour:
            surface['baseColorTexture'] = self.image(m.colour)
            if min(m.tint) < 1:
                surface['baseColorFactor'] = [*linear(m.tint).round(5).tolist(), 1]
            made['normalTexture'] = self.image(m.normal or packed(np.full((4, 4, 3), (0.5, 0.5, 1.0))))
        else:
            surface['baseColorFactor'] = [*linear(m.average).round(5).tolist(), 1]
        if isinstance(m.rough, bytes):
            surface['metallicRoughnessTexture'] = self.image(m.rough)
        if made not in self.materials:
            self.materials.append(made)
        return self.materials.index(made)


def even(numbers, bits):
    """Rounded to 1/2^bits: the file packs to half of what it was."""
    return np.round(numbers * 2 ** bits) / 2 ** bits


def write(path, people, sets):
    """`people` is a list of (body, human, parts, clips), parts being lists of
    (part, material) by name."""
    w = Writer()
    nodes, skins, meshes, roots = [], [], [], []
    moves = {}
    once = w.add(np.zeros(1), 'SCALAR', edges=True)
    for letter, human, parts, clips in people:
        root = len(nodes)
        roots.append(root)
        nodes.append({'name': f'Armature.{letter}', 'children': [root + 1]})
        for i, bone in enumerate(human.bones):
            parent = human.parents[i]
            at = human.heads[i] - (human.heads[parent] if parent >= 0 else 0)
            nodes.append({'name': bone, 'translation': at.round(6).tolist()})
            if parent >= 0:
                nodes[root + parent + 1].setdefault('children', []).append(root + i + 1)
        inverse = np.repeat(np.eye(4)[None], len(human.bones), 0)
        inverse[:, 3, :3] = -human.heads
        skins.append({'joints': list(range(root + 1, root + len(human.bones) + 1)), 'inverseBindMatrices': w.add(inverse.reshape(-1, 16), 'MAT4')})
        for name, group in parts.items():
            primitives = []
            for p, material in group:
                light = np.repeat(p.light[:, None], 3, 1)
                attributes = {'POSITION': w.add(even(p.points, 13), 'VEC3', edges=True), 'NORMAL': w.add(even(p.normals, 7), 'VEC3'),
                              'JOINTS_0': w.add(p.joints, 'VEC4', '|u1'), 'WEIGHTS_0': w.add(p.weights, 'VEC4', '|u1', share=True)}
                if material.colour:
                    attributes['TEXCOORD_0'] = w.add(p.uvs, 'VEC2', '<u2', share=True)
                else:
                    light = light * p.colours
                light = np.concatenate([light, np.ones((len(light), 1))], 1)
                attributes['COLOR_0'] = w.add(light, 'VEC4', '|u1', share=True)
                primitives.append({'material': w.material(material), 'attributes': attributes,
                                   'indices': w.add(p.faces.reshape(-1), 'SCALAR', '<u2' if len(p.points) < 65536 else '<u4')})
            nodes.append({'name': f'{letter}.{name}', 'mesh': len(meshes), 'skin': len(skins) - 1})
            nodes[root]['children'].append(len(nodes) - 1)
            meshes.append({'primitives': primitives})
        for number, worn in enumerate(sets[letter], 1):
            for piece in worn:
                nodes.append({'name': '.'.join([letter, 'outfit', str(number), *map(str, piece)])})
                nodes[root]['children'].append(len(nodes) - 1)
        for name, (times, turns, place) in clips.items():
            t = w.add(times - times[0], 'SCALAR', edges=True)
            samplers, channels = moves.setdefault(name, ([], []))
            for node, what, values, kind in [(1, 'translation', place, 'VEC3')] + [(i + 1, 'rotation', q, 'VEC4') for i, q in enumerate(turns)]:
                # Bones that keep still, fingers mostly, need one value.
                still = np.ptp(values, 0).max() < 1e-5
                values = values[:1] if still else values
                turned = what == 'rotation'
                channels.append({'sampler': len(samplers), 'target': {'node': root + node, 'path': what}})
                samplers.append({'input': once if still else t, 'output': w.add(values, kind, '<i2' if turned else '<f4', share=turned)})
    animations = [{'name': name, 'samplers': samplers, 'channels': channels} for name, (samplers, channels) in moves.items()]
    doc = {'asset': {'version': '2.0', 'generator': 'SARE tools/characters'}, 'scene': 0, 'scenes': [{'nodes': roots}],
           'nodes': nodes, 'skins': skins, 'meshes': meshes, 'materials': w.materials,
           'textures': [{'source': i} for i in range(len(w.images))], 'images': w.images, 'animations': animations,
           'accessors': w.accessors, 'bufferViews': w.views, 'buffers': [{'byteLength': len(w.bin)}]}
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    w.bin += b'\0' * (-len(w.bin) % 4)
    total = 28 + len(text) + len(w.bin)
    Path(path).write_bytes(struct.pack('<4sIII4s', b'glTF', 2, total, len(text), b'JSON') + text +
                           struct.pack('<I4s', len(w.bin), b'BIN\0') + w.bin)


# How much of every part is left from 8 and from 25 metres away.
FAR = {'skin': (0.22, 0.05), 'hands': (0.3, 0.09), 'hair': (0.4, 0.12), 'cloth': (0.35, 0.09)}


def afar(group, level, kind):
    """The same with fewer triangles; from far away without pictures, so that
    a whole person takes one draw call. Hair needs its see-through parts."""
    out = []
    for part, material in group:
        name = 'skin' if material.name == 'skin' and kind != 'hands' else kind
        less = thin(part, FAR[name][level - 1], material.name == 'skin')
        if level == 2 and kind != 'hair':
            h, w = material.small.shape[:2]
            x, y = (np.clip(less.uvs, 0, 0.9999) * (w, h)).astype(int).T
            less.colours = np.clip(material.small[y, x, :3] / np.maximum(material.average, 1e-3), 0, 1)
            material = material.flat()
        out.append((less, material))
    return out


def curls(human):
    """Which way fingers bend, and how much when nobody thinks of them."""
    bend = {}
    for side, sign in (('Left', 1), ('Right', -1)):
        for finger, amount in (('Index', 14), ('Middle', 20), ('Ring', 24), ('Pinky', 26)):
            for k in '123':
                i, j = human.bones.index(f'{side}HandIndex1'), human.bones.index(f'{side}HandPinky1')
                along = human.tails[human.bones.index(f'{side}HandMiddle1')] - human.heads[human.bones.index(f'{side}HandMiddle1')]
                across = human.heads[j] - human.heads[i]
                axis = across - along * (across @ along) / (along @ along)
                bend[f'{side}Hand{finger}{k}'] = R.from_rotvec(sign * np.radians(amount) * axis / np.linalg.norm(axis))
    return bend


def motions(human, body, folder):
    out = gestures(body)
    for name, file, step in (('walk', 'walking', 1), ('run', 'running', 1), ('sit', 'sit', 4), ('fall', 'fall', 2)):
        clip = Clip(Path(folder) / f'{file}.glb')
        yaw = np.arctan2(*clip.turns('Hips').apply([0, 0, 1]).mean(0)[[0, 2]])
        times, turns, place = retarget(clip, human.bones, human.parents, human.heads, body.curl,
                                       -yaw if name == 'sit' else 0.0, step)
        if name == 'sit':
            place[:, [0, 2]] -= place[:, [0, 2]].mean(0)
        if name == 'fall':
            n = max(2, int(np.searchsorted(times, 0.5)))
            times, turns, place = times[:n], [q[:n] for q in turns], np.repeat(human.heads[:1], n, 0)
        out[name] = (times, turns, place)
    return out


SHAPES = {
    'M': dict(gender=1, age=0.56, muscle=0.66, weight=0.5, height=0.55, proportions=0.75, races={'caucasian': 1}),
    'F': dict(gender=0, age=0.54, muscle=0.5, weight=0.45, height=0.5, proportions=0.8, races={'caucasian': 1}, cup=0.55),
}


class Maker:
    """Everything for one body. Each `make` is one style of one slot, as a list
    of (part, material) by node name."""

    def __init__(self, sex, mpfb, folder):
        self.sex = sex
        self.human = human = Human(mpfb, folder, SHAPES[sex], {})
        collars = [human.wear('clothes', p['id']).hides for p in human.manifest['proxies']
                   if p['kind'] == 'clothes' and p['id'] not in ('hijab01', 'amira01')]
        human.measure(np.unique(np.concatenate(collars)))
        eyes = human.wear('eyes', 'high-poly').points
        human.eyes = [eyes[eyes[:, 0] * side > 0].mean(0) for side in (1, -1)]
        head = human.points[np.unique(human.faces[human.region_of_faces == 'head'][:, :, 0])]
        human.ear = head[np.argmax(head[:, 0])]
        front = head[(np.abs(head[:, 0]) < 0.012) & (head[:, 1] < human.eyes[0][1] - 0.07) & (head[:, 1] > human.eyes[0][1] - 0.15)]
        human.chin = front[np.argmax(front[:, 2]), 1]
        human.skull = np.array([0, human.eyes[0][1] + 0.02, human.ear[2]])
        human.brim = (head[:, 2].max(), human.eyes[0][1] + 0.052), (head[:, 2].min(), human.eyes[0][1] + 0.008)
        self.skin = Skin(human)
        self.faces = [faced(human, face) for face in wardrobe.FACES[sex]]
        out = np.stack([((f.points - human.points) * human.normals).sum(1) for f in self.faces]).max(0)
        human.face_out_all = np.maximum(out, 0)
        nose = human.used[(np.abs(human.points[human.used][:, 0]) < 0.012) & (np.abs(human.points[human.used][:, 1] - human.eyes[0][1]) < 0.015)]
        human.face_out = human.face_out_all[nose].max()
        self.tops, self.trousers = wardrobe.tops(human, sex), wardrobe.trousers(human, sex)
        self.count = {
            'head': range(len(self.faces)), 'berd': (1, 2), 'hair': range(len(wardrobe.HAIR)), 'uppr': range(2), 'lowr': range(len(self.trousers)),
            'hand': (1,), 'feet': range(len(wardrobe.SHOES) + 1), 'task': (1,), 'jbib': range(len(self.tops)),
            'p_head': range(3), 'p_eyes': range(2), 'p_lwrist': range(1)}

    def make(self, slot, number):
        human, skin, name = self.human, self.skin, f'{slot}.{number}'
        others = [skin.piece('head', []), skin.piece('hands', [])]
        if slot == 'head':
            groups = {name: self.head(number)}
        elif slot == 'hair':
            groups = self.hair(name, number)
        else:
            cloth, bare = None, []
            shod = human.wear('clothes', 'shoes01').hides
            if slot == 'uppr':
                cloth = wardrobe.gloves(human) if number else None
                bare = [] if number else [skin.piece('hands', [], 0.35)]
            elif slot == 'jbib':
                cloth = self.tops[number]()
                bare = [skin.piece('torso', cloth.hides)]
            elif slot == 'lowr':
                cloth = self.trousers[number]()
                bare = [skin.piece('legs', np.r_[cloth.hides, shod], 0.5)]
            elif slot == 'feet' and number < len(wardrobe.SHOES):
                cloth = wardrobe.shoes(human, number)
            elif slot == 'feet':
                bare = [skin.piece('legs', np.setdiff1d(human.used, shod), 0.5)]
            else:
                cloth = {
                    'berd.1': lambda: wardrobe.mask(human, True), 'berd.2': lambda: wardrobe.mask(human, False),
                    'hand.1': lambda: wardrobe.backpack(human), 'task.1': lambda: wardrobe.vest(human),
                    'p_head.0': lambda: wardrobe.cap(human, (0.10, 0.11, 0.14)),
                    'p_head.1': lambda: wardrobe.cap(human, wardrobe.NAVY, badge=True), 'p_head.2': lambda: wardrobe.fedora(human),
                    'p_eyes.0': lambda: wardrobe.glasses(human, (0.03, 0.03, 0.035), (0.02, 0.02, 0.025)),
                    'p_eyes.1': lambda: wardrobe.glasses(human, (0.62, 0.48, 0.24), (0.14, 0.09, 0.05)),
                    'p_lwrist.0': lambda: wardrobe.watch(human)}[name]()
            group = []
            if cloth:
                if min(cloth.colour.shape[:2]) > 16:
                    cloth.spread()
                for kind, part in [(cloth.kind, cloth.part), *getattr(cloth, 'also', [])]:
                    group.append((part, Material(kind, cloth.colour, cloth.normal, cloth.rough)))
            group += [(part, self.bare()) for part in bare if part is not None]
            openness([p for p, _ in group], others if slot != 'uppr' else [])
            groups = {name: group}
        kind = {'hair': 'hair', 'uppr': 'hands'}.get(slot, 'cloth')
        out = {}
        for key, group in groups.items():
            out[key] = group
            if sum(len(p.faces) for p, _ in group) > 200:
                out |= {f'{key}.lod{level}': afar(group, level, kind) for level in (1, 2)}
        return out

    def bare(self, number=0):
        if not hasattr(self, 'pictures'):
            self.pictures = {}
        if number not in self.pictures:
            self.pictures[number] = Material('skin', *self.skin.pictures(wardrobe.FACES[self.sex][number]['skin']))
        return self.pictures[number]

    def head(self, number):
        face, human = wardrobe.FACES[self.sex][number], self.faces[number]
        piece = self.skin.piece('head', [])
        turned = human.body([])
        piece.points = human.points[piece.base]
        near = {b: n for b, n in zip(turned.base, turned.normals)}
        piece.normals = np.array([near[b] for b in piece.base])
        openness([piece], [self.skin.piece('torso', [])])
        # Eyes, brows and lashes share one picture.
        size = 256
        colour = np.zeros((size * 2, size * 2, 4), np.float32)
        rough = np.full((size * 2, size * 2, 1), 0.8, np.float32)
        parts = []
        for k, (kind, name) in enumerate((('eyebrows', face['brows']), ('eyelashes', 'eyelashes01'), ('eyes', 'high-poly'))):
            part = human.wear(kind, name)
            if kind == 'eyes':
                # Only the half that can be seen, and not the clear cornea over it.
                image = picture(human.wardrobe / f'eyes/{face["eyes"]}.webp', 'RGBA')
                uv = part.uvs[part.faces].mean(1)
                h, w = image.shape[:2]
                clear = image[np.minimum((uv[:, 1] * h).astype(int), h - 1), np.minimum((uv[:, 0] * w).astype(int), w - 1), 3] < 0.5
                part = part.keep((part.normals[part.faces][:, :, 2].mean(1) > 0.0) & ~clear)
                image[..., 3] = 1
            else:
                image = picture(part.pictures[0], 'RGBA')
                image[..., :3] = np.array(face['hair']) * 0.6 if kind == 'eyebrows' else (0.03, 0.025, 0.025)
            lo, hi = np.maximum(part.uvs.min(0) - 0.006, 0), np.minimum(part.uvs.max(0) + 0.006, 1)
            h, w = image.shape[:2]
            box = lo[0] * w, lo[1] * h, hi[0] * w, hi[1] * h
            x, y = k % 2 * size, k // 2 * size
            for c in range(4):
                colour[y:y + size, x:x + size, c] = np.asarray(Image.fromarray(image[..., c]).resize((size, size), Image.LANCZOS, box=box))
            if kind == 'eyes':
                rough[y:y + size, x:x + size] = 0.12
            part.uvs = ((part.uvs - lo) / (hi - lo) * size + (x, y)) / (size * 2)
            parts.append(part)
        openness(parts, [piece])
        parts[2].light = np.minimum(parts[2].light + 0.25, 1)
        material = Material('face', np.clip(colour, 0, 1), None, rough)
        return [(piece, self.bare(number))] + [(p, material) for p in parts]

    def hair(self, name, number):
        human = self.human
        source = wardrobe.HAIR[number][1]
        part = human.wear('hair', source)
        image = picture(part.pictures[0], 'RGBA')
        lo, hi = np.maximum(part.uvs.min(0) - 0.004, 0), np.minimum(part.uvs.max(0) + 0.004, 1)
        h, w = image.shape[:2]
        size = np.maximum(((hi - lo) * 512 / (hi - lo).max() / 4).astype(int) * 4, 16)
        box = lo[0] * w, lo[1] * h, hi[0] * w, hi[1] * h
        image = np.dstack([np.asarray(Image.fromarray(image[..., c]).resize(tuple(size), Image.LANCZOS, box=box)) for c in range(4)])
        image = np.clip(image, 0, 1)
        part.uvs = (part.uvs - lo) / (hi - lo)
        part = thin(part, 5000 / len(part.faces))
        solid = image[..., 3] > 0.6
        near = ndimage.distance_transform_edt(~solid, return_distances=False, return_indices=True)
        light = grey(image)[near[0], near[1]] + 0.02
        # Only the strands: some pictures are black at the roots, and a light dye would show it.
        light = np.clip(0.55 * (light / ndimage.gaussian_filter(light, 14)) ** 1.1, 0.3, 1)
        material = Material('hair', np.dstack([light, image[..., 3]]), bumps(light, 5.0, 0.7, 6), 0.78, (0.27, 0.185, 0.125))
        openness([part], [self.skin.piece('head', []), self.skin.piece('torso', [])])
        # A hat takes the place of what is above its brim.
        out = {name + '.crown': clip(part, lambda p: wardrobe.above_brim(human, p)), name + '.hair': clip(part, lambda p: -wardrobe.above_brim(human, p))}
        return {key: [(p, material)] for key, p in out.items() if len(p.faces)}


def job(ask):
    sex, slot, number = ask
    return sex, makers[sex].make(slot, number)


if __name__ == '__main__':
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('mpfb', 'wardrobe', 'clips', 'out'):
        ask.add_argument('--' + name, required=True, type=Path)
    ask.add_argument('--only', help='slots or styles to make, such as jbib.3,head')
    args = ask.parse_args()
    makers = {sex: Maker(sex, args.mpfb, args.wardrobe) for sex in SHAPES}
    wanted = [(sex, slot, number) for sex, m in makers.items() for slot, numbers in m.count.items() for number in numbers]
    if args.only:
        only = args.only.split(',')
        wanted = [w for w in wanted if w[1] in only or f'{w[1]}.{w[2]}' in only]
    made = {sex: {} for sex in SHAPES}
    with Pool() as pool:
        for sex, parts in pool.imap(job, wanted):
            made[sex] |= parts
    people, sets = [], {}
    for sex, m in makers.items():
        body = Body(m.human.bones, m.human.parents, m.human.heads, curls(m.human))
        atlas = Atlas(640)
        things = held(m.human, body, atlas, thin)
        openness(things.values())
        material = Material('thing', atlas.colour[..., :3], atlas.normal, atlas.rough[..., None])
        made[sex] |= {f'held.{name}.all': [(part, material)] for name, part in things.items()}
        people.append((sex, m.human, made[sex], motions(m.human, body, args.clips)))
        sets[sex] = wardrobe.outfits(sex)
        near = {name: sum(len(p.faces) for p, _ in group) for name, group in made[sex].items() if '.lod' not in name}
        print(sex, near)
    write(args.out, people, sets)
    print(args.out, args.out.stat().st_size // 1024, 'KB')
