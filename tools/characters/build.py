#!/usr/bin/env python3
"""Build realistic SARE characters from CC0 MakeHuman data.

    python build.py --mpfb .../src/mpfb/data --wardrobe .../assets/human \
        --clips .../meshy/m_casual --out characters.glb

Needs numpy, scipy, Pillow and bpy (only to thin out the triangles and to
measure how open each corner is to the sky).
"""
import argparse
import io
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage
from scipy.spatial.transform import Rotation as R

from human import Human
from gestures import Body, gestures
from held import held
from motion import Clip, retarget

SIZE = 2048


def picture(path, mode='RGBA'):
    return np.asarray(Image.open(path).convert(mode), np.float32) / 255


def grey(rgb):
    return rgb[..., :3] @ np.array([0.3, 0.59, 0.11], np.float32)


def bumps(height, strength, fine=1.0, coarse=12.0):
    """A normal map from the small light and dark detail of a picture."""
    detail = ndimage.gaussian_filter(height, fine) - ndimage.gaussian_filter(height, coarse)
    dy, dx = np.gradient(detail * strength)
    n = np.dstack([-dx, dy, np.ones_like(dx)])
    return n / np.linalg.norm(n, axis=2, keepdims=True) * 0.5 + 0.5


class Atlas:
    def __init__(self):
        self.colour = np.zeros((SIZE, SIZE, 4), np.float32)
        self.normal = np.full((SIZE, SIZE, 3), (0.5, 0.5, 1.0), np.float32)
        self.rough = np.full((SIZE, SIZE), 0.9, np.float32)

    def add(self, part, place, size, colour, normal, rough, cutout=False):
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
        if cutout:
            used = colour[..., 3] > 0.6
        else:
            mask = Image.new('1', (w, h))
            draw = ImageDraw.Draw(mask)
            for triangle in part.uvs[part.faces] * (w, h):
                draw.polygon([tuple(p) for p in triangle], fill=1)
            used = np.asarray(mask)
            colour[..., 3] = 1
        # Spread the edges outwards, so nothing foreign bleeds in from afar.
        near = ndimage.distance_transform_edt(~used, return_distances=False, return_indices=True)
        colour[..., :3] = colour[near[0], near[1], :3]
        if not cutout:
            normal, rough = normal[near[0], near[1]], rough[near[0], near[1]]
        self.put(place, colour, normal, rough)
        part.uvs = (part.uvs * (w, h) + (x, y)) / SIZE

    def put(self, place, colour, normal, rough):
        x, y = place
        h, w = colour.shape[:2]
        self.colour[y:y + h, x:x + w] = colour
        self.normal[y:y + h, x:x + w] = normal
        self.rough[y:y + h, x:x + w] = rough


def islands(part):
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    f, n = part.faces, len(part.points)
    links = coo_matrix((np.ones(len(f) * 2), (np.r_[f[:, 0], f[:, 1]], np.r_[f[:, 1], f[:, 2]])), shape=(n, n))
    return connected_components(links, directed=False)[1][f[:, 0]]


def thin(part, share):
    """Fewer triangles, keeping the picture and the bones' hold."""
    import bpy
    from scipy.spatial import cKDTree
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
    done = thing.evaluated_get(bpy.context.evaluated_depsgraph_get()).to_mesh()
    points = np.array([v.co[:] for v in done.vertices])
    corners = np.array([p.vertices[:] for p in done.polygons]).reshape(-1)
    uv = np.array([d.uv[:] for d in done.uv_layers[0].data])
    bpy.data.objects.remove(thing)
    split, index = np.unique(np.column_stack([corners, np.round(uv, 5)]), axis=0, return_inverse=True)
    points = points[split[:, 0].astype(int)]
    near = cKDTree(part.points).query(points)[1]
    return part.like(points, split[:, 1:], index.reshape(-1, 3), near)


# How much of every part is left from 8 and from 25 metres away.
FAR = ({'head': 0.22, 'uppr': 0.3, 'hair': 0.4, 'jbib': 0.35, 'lowr': 0.35, 'feet': 0.3},
       {'head': 0.05, 'uppr': 0.09, 'hair': 0.12, 'jbib': 0.09, 'lowr': 0.09, 'feet': 0.08})


def from_afar(slots):
    """The same person with fewer triangles, for `.lod1` and `.lod2`."""
    out = {}
    for level, shares in enumerate(FAR, 1):
        for slot, group in slots.items():
            out[slot, level] = [thin(p, shares[slot]) for p in group if p.name != 'eyelashes01']
    return out


def openness(parts, rays=40, reach=0.35):
    """How much of its surroundings every corner sees: dark under a chin and
    inside a collar."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    points, faces, start = [], [], 0
    for p in parts:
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


class Writer:
    def __init__(self):
        self.bin, self.views, self.accessors = bytearray(), [], []

    def view(self, data):
        self.bin += b'\0' * (-len(self.bin) % 4)
        self.views.append({'buffer': 0, 'byteOffset': len(self.bin), 'byteLength': len(data)})
        self.bin += data
        return len(self.views) - 1

    def add(self, array, kind, dtype='<f4', edges=False):
        array = np.ascontiguousarray(array, dtype)
        a = {'bufferView': self.view(array.tobytes()), 'count': len(array), 'type': kind,
             'componentType': {'<f4': 5126, '<u2': 5123, '|u1': 5121, '<u4': 5125}[np.dtype(dtype).str]}
        if edges:
            flat = array.reshape(len(array), -1)
            a['min'], a['max'] = flat.min(0).tolist(), flat.max(0).tolist()
        self.accessors.append(a)
        return len(self.accessors) - 1


def png(array):
    out = io.BytesIO()
    Image.fromarray((np.clip(array, 0, 1) * 255 + 0.5).astype(np.uint8)).save(out, 'PNG', optimize=True)
    return out.getvalue()


def write(path, human, parts, atlas, clips):
    w = Writer()
    nodes = [{'name': 'Armature', 'children': [1]}]
    for i, bone in enumerate(human.bones):
        parent = human.parents[i]
        at = human.heads[i] - (human.heads[parent] if parent >= 0 else 0)
        nodes.append({'name': bone, 'translation': at.tolist()})
        if parent >= 0:
            nodes[parent + 1].setdefault('children', []).append(i + 1)
    inverse = np.repeat(np.eye(4)[None], len(human.bones), 0)
    inverse[:, 3, :3] = -human.heads
    skin = {'joints': list(range(1, len(human.bones) + 1)), 'inverseBindMatrices': w.add(inverse.reshape(-1, 16), 'MAT4')}
    meshes = []
    for name, group in parts.items():
        primitives = []
        for p in group:
            primitives.append({'material': 0, 'indices': w.add(p.faces.reshape(-1), 'SCALAR', '<u4'), 'attributes': {
                'POSITION': w.add(p.points, 'VEC3', edges=True), 'NORMAL': w.add(p.normals, 'VEC3'),
                'TEXCOORD_0': w.add(p.uvs, 'VEC2'), 'JOINTS_0': w.add(p.joints, 'VEC4', '|u1'),
                'WEIGHTS_0': w.add(p.weights, 'VEC4'),
                'COLOR_0': w.add(np.repeat(p.light[:, None], 3, 1), 'VEC3')}})
        nodes.append({'name': name, 'mesh': len(meshes), 'skin': 0})
        nodes[0]['children'].append(len(nodes) - 1)
        meshes.append({'primitives': primitives})
    animations = []
    once = w.add(np.zeros(1), 'SCALAR', edges=True)
    for name, (times, turns, place) in clips.items():
        t = w.add(times - times[0], 'SCALAR', edges=True)
        samplers, channels = [], []
        for node, moves, values, kind in [(1, 'translation', place, 'VEC3')] + [(i + 1, 'rotation', q, 'VEC4') for i, q in enumerate(turns)]:
            # Bones that keep still, fingers mostly, need one value.
            still = np.ptp(values, 0).max() < 1e-5
            channels.append({'sampler': len(samplers), 'target': {'node': node, 'path': moves}})
            samplers.append({'input': once if still else t, 'output': w.add(values[:1] if still else values, kind)})
        animations.append({'name': name, 'samplers': samplers, 'channels': channels})
    orm = np.dstack([np.ones_like(atlas.rough), atlas.rough, np.zeros_like(atlas.rough)])
    images = [{'bufferView': w.view(png(a)), 'mimeType': 'image/png'} for a in (atlas.colour, atlas.normal, orm)]
    material = {'name': 'person', 'alphaMode': 'MASK', 'doubleSided': True, 'normalTexture': {'index': 1},
                'pbrMetallicRoughness': {'baseColorTexture': {'index': 0}, 'metallicRoughnessTexture': {'index': 2}}}
    doc = {'asset': {'version': '2.0', 'generator': 'SARE tools/characters'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
           'nodes': nodes, 'skins': [skin], 'meshes': meshes, 'materials': [material],
           'textures': [{'source': i} for i in range(3)], 'images': images, 'animations': animations,
           'accessors': w.accessors, 'bufferViews': w.views, 'buffers': [{'byteLength': len(w.bin)}]}
    text = json.dumps(doc, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    w.bin += b'\0' * (-len(w.bin) % 4)
    total = 28 + len(text) + len(w.bin)
    Path(path).write_bytes(struct.pack('<4sIII4s', b'glTF', 2, total, len(text), b'JSON') + text +
                           struct.pack('<I4s', len(w.bin), b'BIN\0') + w.bin)


def tinted(image, colour, contrast=1.0):
    out = image.copy()
    light = grey(image)
    out[..., :3] = np.clip(light ** contrast, 0, 1)[..., None] * np.array(colour, np.float32)
    return out


def dressed(human, look):
    """Every part one look is made of, by clothing slot, on one atlas."""
    atlas = Atlas()
    suit, shoes = human.wear('clothes', look['suit']), human.wear('clothes', look['shoes'])
    skin = human.body(np.concatenate([suit.hides, shoes.hides]))
    face = sum(share * picture(human.wardrobe / f'skins/{name}_2k.webp') for name, share in look['skin'].items())
    # Darker brows, stubble and lips stay dull; the T-zone shines a little.
    relief = bumps(grey(face), look.get('pores', 3.0), 0.7, 8)
    shine = np.clip(0.60 - (ndimage.gaussian_filter(grey(face), 6) - 0.6) * 0.25, 0.45, 0.75)
    which = islands(skin)
    slots = {'head': [], 'uppr': [], 'hair': [], 'jbib': [], 'lowr': [], 'feet': []}
    spots = {'head': ((1024, 0), (741, 1389)), 'neck': ((840, 1640), (543, 311)), 'left': ((0, 1640), (395, 379)),
             'right': ((400, 1640), (395, 379)), 'cuff_l': ((1780, 800), (64, 128)), 'cuff_r': ((1850, 800), (64, 128))}
    for i in np.unique(which):
        piece = skin.keep(which == i)
        u, v = (piece.uvs.min(0) + piece.uvs.max(0)) / 2
        name = ('head' if len(piece.faces) > 5000 else 'neck' if v < 0.13 and 0.2 < u < 0.6 else
                'left' if 0.35 < u < 0.56 and v > 0.8 else 'right' if 0.56 < u < 0.77 and v > 0.8 else
                'cuff_l' if u < 0.03 and v < 0.25 else 'cuff_r' if 0.73 < u < 0.76 and v < 0.25 else None)
        if name is None:
            continue  # the inside of the mouth and the eye sockets
        hands = name in ('left', 'right')
        piece = thin(piece, look['thin']['hands'] if hands else look['thin']['head'] if name == 'head' else 1)
        atlas.add(piece, *spots[name], face, relief, shine)
        slots['head' if name in ('head', 'neck') else 'uppr'].append(piece)

    def fabric(part):
        colour = picture(part.pictures[0])
        normal = picture(part.pictures[1], 'RGB') if part.pictures[1] else bumps(grey(colour), 4.0, 0.8, 10)
        return colour, normal
    colour, normal = fabric(suit)
    weave = bumps(grey(colour), 2.5, 0.6, 5)
    normal = np.clip(normal + (weave - (0.5, 0.5, 1.0)) * 1.0, 0, 1).astype(np.float32)
    atlas.add(suit, (0, 0), (1024, 1024), colour, normal, np.full(colour.shape[:2], 0.86, np.float32))
    low = suit.points[suit.faces][:, :, 1].max(1)
    which = islands(suit)
    trousers = np.isin(which, [i for i in np.unique(which) if suit.points[suit.faces[which == i]][:, :, 1].min() < 0.6])
    del low
    slots['lowr'].append(suit.keep(trousers))
    slots['jbib'].append(suit.keep(~trousers))
    colour, normal = fabric(shoes)
    colour[..., :3] = np.clip(colour[..., :3] * look.get('shoe_colour', 1.0), 0, 1)
    atlas.add(shoes, (1400, 1400), (640, 640), colour, normal, np.full(colour.shape[:2], 0.55, np.float32))
    slots['feet'].append(thin(shoes, look['thin']['shoes']))
    hair = human.wear('hair', look['hair'])
    strands = tinted(picture(hair.pictures[0]), look['hair_colour'], 1.3)
    atlas.add(hair, (0, 1030), (600, 600), strands, bumps(grey(picture(hair.pictures[0])), 5.0, 0.7, 6),
              np.full(strands.shape[:2], 0.78, np.float32), cutout=True)
    slots['hair'].append(hair)
    for y, (kind, name) in enumerate((('eyebrows', look['brows']), ('eyelashes', 'eyelashes01'))):
        part = human.wear(kind, name)
        image = picture(part.pictures[0])
        image = tinted(image, look['hair_colour'] if y == 0 else (0.05, 0.04, 0.04), 1.0)
        if y == 0:
            image[..., :3] = np.array(look['hair_colour']) * 0.6
        atlas.add(part, (1780, 264 * y), (256, 256), image, np.full((8, 8, 3), (0.5, 0.5, 1), np.float32),
                  np.full((8, 8), 0.8, np.float32), cutout=True)
        slots['head'].append(part)
    eyes = human.wear('eyes', 'high-poly')
    # Only the half that can be seen, and not the clear cornea over it.
    ball = picture(human.wardrobe / f'eyes/{look["eyes"]}.webp')
    uv = eyes.uvs[eyes.faces].mean(1)
    clear = ball[np.minimum((uv[:, 1] * 512).astype(int), 511), np.minimum((uv[:, 0] * 512).astype(int), 511), 3] < 0.5
    front = eyes.normals[eyes.faces][:, :, 2].mean(1) > 0.0
    eyes = eyes.keep(front & ~clear)
    atlas.add(eyes, (1780, 528), (256, 256), ball, np.full((8, 8, 3), (0.5, 0.5, 1), np.float32),
              np.full((8, 8), 0.12, np.float32))
    slots['head'].append(eyes)
    openness([p for group in slots.values() for p in group])
    eyes.light = np.minimum(eyes.light + 0.25, 1)
    return slots, atlas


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


LOOK = {
    'body': dict(gender=1, age=0.56, muscle=0.66, weight=0.5, height=0.55, proportions=0.75, races={'caucasian': 1}),
    'details': {},
    'suit': 'male_casualsuit05', 'shoes': 'shoes02', 'hair': 'culturalibre_hair_02', 'hair_colour': (0.27, 0.185, 0.125),
    'skin': {'young_caucasian_male': 0.45, 'middleage_caucasian_male': 0.55}, 'eyes': 'brown', 'brows': 'eyebrow010',
    'thin': {'head': 1.0, 'hands': 0.35, 'shoes': 0.4},
}

if __name__ == '__main__':
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ('mpfb', 'wardrobe', 'clips', 'out'):
        ask.add_argument('--' + name, required=True, type=Path)
    ask.add_argument('--atlas', type=Path, help='also save the colour picture here')
    args = ask.parse_args()
    human = Human(args.mpfb, args.wardrobe, LOOK['body'], LOOK['details'])
    slots, atlas = dressed(human, LOOK)
    body = Body(human.bones, human.parents, human.heads, curls(human))
    parts = {f'M.outfit.1.{slot}': group for slot, group in slots.items()}
    parts |= {f'M.outfit.1.{slot}.lod{level}': group for (slot, level), group in from_afar(slots).items()}
    things = held(human, body, atlas, thin)
    openness(things.values())
    parts |= {f'M.held.{name}.all': [part] for name, part in things.items()}
    for name, group in parts.items():
        print(name, sum(len(p.faces) for p in group))
    write(args.out, human, parts, atlas, motions(human, body, args.clips))
    if args.atlas:
        Image.fromarray((np.clip(atlas.colour, 0, 1) * 255).astype(np.uint8)).save(args.atlas)
    print(args.out, args.out.stat().st_size // 1024, 'KB')
