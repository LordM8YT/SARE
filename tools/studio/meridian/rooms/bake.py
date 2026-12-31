"""Works out the light in a building's rooms and writes them for the game: <building>/*.glb and nodes.json.

    pip install bpy numpy                          # Blender as a Python module, Python 3.13
    python3 surfaces.py && python3 police_signs.py <a built world>   # tex/, only when those change
    python3 bake.py police                         # SAMPLES=16 for a quick look

The town build (Site.rooms in ../places_kit.py) only copies the result, so it does not need Blender.
"""
import importlib
import json
import math
import os
import struct
import sys
import time

import bpy
import numpy as np
from mathutils import Matrix, Vector

import roomkit as kit
from roomkit import COL, DOORS, GLIM, HERE, LAMPS, MARKS, SMALL, TEX, THINGS, tint

SAMPLES = int(os.environ.get('SAMPLES', '96'))
ONE = Matrix()


def new(name, mesh, at=ONE):
    o = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(o)
    o.matrix_world = at
    return o


def hinge(d, model_turn=0):
    return Matrix.Translation(d['hinge']) @ Matrix.Rotation(math.radians(d['turn'] + model_turn), 4, 'Z')


def shadows():
    """Furniture and the other wings: they stop light, and get none written."""
    known = {}
    for name, at, turn, scale in THINGS:
        if name not in known:
            before = set(bpy.data.objects)
            kind, *paint = name.split('#')
            bpy.ops.import_scene.gltf(filepath=f'{kit.CARS}/{kind}.glb' if paint else f'{kit.FURNITURE}/{name}.glb')
            added = set(bpy.data.objects) - before
            keep = []
            for o in added:
                if o.type == 'MESH' and not o.name.startswith(('COL_', 'Icosphere')) and ('.lod1' in o.name or not paint):
                    o.data.transform(o.matrix_world)
                    keep.append(o.data)
            for o in added:
                bpy.data.objects.remove(o)
            known[name] = keep
        m = Matrix.Translation(at) @ Matrix.Rotation(math.radians(turn), 4, 'Z') @ Matrix.Scale(scale, 4)
        for me in known[name]:
            new('shadow', me, m)


def bake(groups):
    scene = bpy.context.scene
    objs = {}
    for name, g in groups.items():
        first = next((d for d in DOORS if d['model'] == name), None)
        objs[name] = g.object()
        if first:
            objs[name].matrix_world = hinge(first)
        elif name.startswith('loose_'):                      # up in the open, away from the rooms
            objs[name].matrix_world = Matrix.Translation((0, 0, 50 + 5 * len(objs)))
        for d in DOORS:
            if d['model'] == name and d is not first:
                new('shadow', objs[name].data, hinge(d))
    shadows()
    for l in GLIM:
        d = bpy.data.lights.new('l', 'AREA')
        d.shape, d.energy, d.color = 'RECTANGLE', l['power'] * 2.6, l['colour']
        d.size, d.size_y = l['size']
        new('l', d, Matrix.Translation(l['at']) @ Matrix.Rotation(math.pi * l['up'], 4, 'X'))
    w = bpy.data.worlds.new('sky')
    scene.world = w
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.72, 0.82, 1, 1)
    w.node_tree.nodes['Background'].inputs[1].default_value = 0.9
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = SAMPLES
    scene.cycles.max_bounces = 5
    scene.cycles.use_denoising = False
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs.values():
        a = o.data.color_attributes.new('Light', 'FLOAT_COLOR', 'CORNER')
        o.data.color_attributes.active_color = a
        o.select_set(True)
    bpy.context.view_layer.objects.active = next(iter(objs.values()))
    scene.render.bake.target = 'VERTEX_COLORS'
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'DIRECT', 'INDIRECT'}, target='VERTEX_COLORS')
    return {n: brightness(n, o.data) for n, o in objs.items()}


def brightness(name, me):
    """How bright every vertex is drawn, 0-1."""
    a = me.color_attributes['Light'].data
    c = np.empty(len(a) * 4, 'f')
    a.foreach_get('color', c)
    L = c.reshape(-1, 4)[:, :3] @ np.array([0.2126, 0.7152, 0.0722])
    vi = np.empty(len(a), 'i')
    me.loops.foreach_get('vertex_index', vi)
    n = len(me.vertices)
    v = np.bincount(vi, L, n) / np.maximum(np.bincount(vi, minlength=n), 1)
    if name.endswith('_shell'):                         # soften the grain of the bake on big flat walls
        e = np.empty(len(me.edges) * 2, 'i')
        me.edges.foreach_get('vertices', e)
        e = e.reshape(-1, 2)
        v = np.minimum(v, np.percentile(v, 98))
        for _ in range(2):
            d = np.bincount(e.ravel(), minlength=n) + 1
            v = (v + np.bincount(e[:, 0], v[e[:, 1]], n) + np.bincount(e[:, 1], v[e[:, 0]], n)) / d
    up = np.array([p.normal.z for p in me.polygons]) if name.endswith('_shell') else None
    if up is not None:                                  # nothing shines on a ceiling but what the floor throws back
        roof = np.zeros(n, bool)
        roof[[i for p, z in zip(me.polygons, up) if z < -0.9 for i in p.vertices]] = True
        v = np.where(roof, v * 1.7 + 0.12, v)
    ref = 1.25
    print(f'{name:18} light {np.percentile(v, (5, 50, 95)).round(2)}')
    return np.clip(0.36 + 0.64 * (1 - np.exp(-2.1 * v / ref)), 0, 1)


def paint(spec):
    """A surface's colour for the game, which shows colours stronger than they are (as kit's calm)."""
    kind, colour = spec.split(':')[:2]
    c = np.array(tint(colour)[:3])
    grey = c @ (0.30, 0.59, 0.11)
    return grey + (c - grey) * (0.62 if kind == 'wood' else 0.76)


def snap(l):
    """The game draws a glow round a lamp: it belongs on the nearest light in the ceiling."""
    x, y, z = l['at']
    near = min((g for g in GLIM if g['at'][2] > 2.6 and not g['up']), key=lambda g: math.hypot(g['at'][0] - x, g['at'][1] - y))
    return np.array([*near['at'][:2], near['at'][2] - 0.04])


# --- glTF ---------------------------------------------------------------------------------------------------------------

def short(values):
    """32-bit numbers with no more digits than they have."""
    return [float(str(v)) for v in values]


def yup(p):
    return np.column_stack([p[:, 0], p[:, 2], -p[:, 1]])


class File:
    """A .glb whose pictures lie beside it in tex/, shared by all models."""

    def __init__(self):
        self.blob = bytearray()
        self.images = {}
        self.slots = {}
        self.doc = {'asset': {'version': '2.0', 'generator': 'SARE rooms'}, 'scene': 0, 'scenes': [{'nodes': []}], 'nodes': [], 'meshes': [],
                    'materials': [], 'accessors': [], 'bufferViews': [], 'images': [], 'textures': [], 'samplers': [{'wrapS': 10497, 'wrapT': 10497}]}

    def accessor(self, data, kind, ctype, target=34962, **more):
        self.blob.extend(b'\0' * (-len(self.blob) % 4))
        self.doc['bufferViews'].append({'buffer': 0, 'byteOffset': len(self.blob), 'byteLength': data.nbytes, 'target': target})
        self.blob.extend(data.tobytes())
        self.doc['accessors'].append({'bufferView': len(self.doc['bufferViews']) - 1, 'componentType': ctype, 'count': len(data), 'type': kind, **more})
        return len(self.doc['accessors']) - 1

    def picture(self, file):
        if file not in self.images:
            end = 'jpg' if os.path.exists(f'{TEX}/{file}.jpg') else 'png'
            self.doc['images'].append({'uri': f'tex/{file}.{end}'})
            self.doc['textures'].append({'source': len(self.doc['images']) - 1, 'sampler': 0})
            self.images[file] = len(self.doc['textures']) - 1
        return {'index': self.images[file]}

    def material(self, name, spec):
        if name in self.slots:
            return self.slots[name]
        kind, *a = spec.split(':')
        pbr = {'metallicFactor': 0, 'roughnessFactor': 1}
        m = {'name': name, 'pbrMetallicRoughness': pbr}
        if kind in kit.SIZE:
            pbr['baseColorTexture'] = self.picture(f'rm_{kind}-colour')
            pbr['metallicRoughnessTexture'] = self.picture(f'rm_{kind}-rough')
            pbr['metallicFactor'] = 1
            m['normalTexture'] = self.picture(f'rm_{kind}-normal')
            if name.startswith('round'):
                pbr['baseColorFactor'] = [*map(float, paint(spec)), 1]
        elif kind in ('sign', 'glowsign'):
            pbr['baseColorTexture'] = self.picture(a[0])
        else:
            pbr['baseColorFactor'] = [*tint(a[0])[:3], float(a[1]) if kind == 'glass' else 1]
            if kind == 'glass':
                m['alphaMode'] = 'BLEND'
        self.doc['materials'].append(m)
        self.slots[name] = len(self.doc['materials']) - 1
        return self.slots[name]

    def node(self, name, primitives):
        self.doc['meshes'].append({'primitives': primitives})
        self.doc['nodes'].append({'name': name, 'mesh': len(self.doc['meshes']) - 1})
        self.doc['scenes'][0]['nodes'].append(len(self.doc['nodes']) - 1)

    def corners(self, pos, tri, mat, uv=None, col=None, nrm=None):
        """One primitive; equal corners are written once."""
        cols = [np.round(pos, 4)] + [np.round(x, 4) for x in (uv, nrm) if x is not None] + ([np.round(col * 255)] if col is not None else [])
        both = np.hstack(cols)[tri].astype('f4') + 0.0
        _, first, back = np.unique(both.view([('', 'V%d' % (4 * both.shape[1]))]), return_index=True, return_inverse=True)
        keep, back = tri[first], back.reshape(-1).astype('u4')
        p = pos[keep].astype('<f4')
        attr = {'POSITION': self.accessor(p, 'VEC3', 5126, min=short(p.min(0)), max=short(p.max(0)))}
        if uv is not None:
            attr['TEXCOORD_0'] = self.accessor(uv[keep].astype('<f4'), 'VEC2', 5126)
        if nrm is not None:
            attr['NORMAL'] = self.accessor(nrm[keep].astype('<f4'), 'VEC3', 5126)
        if col is not None:
            attr['COLOR_0'] = self.accessor(np.round(col[keep] * 65535).astype('<u2'), 'VEC4', 5123, normalized=True)
        small = len(keep) < 65535
        idx = self.accessor(back.astype('<u2' if small else '<u4'), 'SCALAR', 5123 if small else 5125, 34963)
        return {'attributes': attr, 'indices': idx, **({'material': mat} if mat is not None else {})}

    def groups(self, groups, light, role, shift):
        """Drawn meshes, one primitive for each surface."""
        parts = {}
        for name, g in groups.items():
            loop = 0
            P, N = np.array(g.v, 'f8') + shift, np.array(g.n, 'f8')
            for f, k, soft in zip(g.f, g.m, g.round):
                spec = g.mats[k]
                kind, *a = spec.split(':')
                if kind in ('glow', 'glowsign'):
                    way = 'GLOW_' + spec
                elif kind in ('glass', 'sign'):
                    way = spec
                else:
                    way = f'round:{spec}' if soft and (kind in SMALL or kind == 'cloth') else kind
                part = parts.setdefault((way, spec if way != kind else kind), ([], [], [], [], [0]))
                n = len(f)
                o = part[4][0]
                part[4][0] += n
                part[0].append(P[f])
                part[1].append(g.uv[loop:loop + n])
                b = light[name][f][:, None]
                if way == kind:
                    c = b * paint(spec)[None]
                elif way.startswith('GLOW_') or kind == 'glass':
                    c = np.ones((n, 3))
                else:
                    c = np.repeat(b, 3, 1)
                part[2].append((np.hstack([c, np.ones((n, 1))]), N[f]))
                part[3].extend((o, o + i, o + i + 1) for i in range(1, n - 1))
                loop += n
        prims = []
        count = 0
        for (way, spec), (p, uv, cn, tri, _) in sorted(parts.items()):
            soft = way.startswith('round')
            tri = np.array(tri).ravel()
            count += len(tri) // 3
            lit = way.startswith('GLOW_') or spec.startswith('glass')
            uv = np.vstack(uv)
            uv = np.column_stack([uv[:, 0], 1 - uv[:, 1]])
            prims.append(self.corners(yup(np.vstack(p)), tri, self.material(way, spec), uv, None if lit else np.vstack([c[0] for c in cn]),
                                      yup(np.vstack([c[1] for c in cn])) if soft else None))
        self.node(role, prims)
        return count

    def solid(self, boxes, shift):
        P = np.array([[tuple(v) for v in b] for b in boxes]).reshape(-1, 3) + shift
        F = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)])
        tri = (F[None] + 8 * np.arange(len(boxes))[:, None, None]).ravel()
        self.node('COL_solid', [self.corners(yup(P), tri, None)])

    def save(self, path):
        doc = {k: v for k, v in self.doc.items() if v != []}
        doc['buffers'] = [{'byteLength': len(self.blob)}]
        t = json.dumps(doc, separators=(',', ':')).encode()
        t += b' ' * (-len(t) % 4)
        b = bytes(self.blob) + b'\0' * (-len(self.blob) % 4)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sII', b'glTF', 2, 28 + len(t) + len(b)) + struct.pack('<I4s', len(t), b'JSON') + t + struct.pack('<I4s', len(b), b'BIN\0') + b)
        print(f'{os.path.basename(path):18} {os.path.getsize(path) / 1e6:.2f} MB')


def main(building):
    start = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    module = importlib.import_module(building)
    module.everything()
    groups = {n: g for n, g in kit.Group.all.items() if g.f}
    wings = {d['model'] for d in DOORS}
    light = {n: np.ones(len(g.v)) * 0.8 for n, g in groups.items()} if SAMPLES == 0 else bake(groups)
    print(f'baked in {time.time() - start:.0f} s')
    out = os.path.join(HERE, building)
    os.makedirs(out, exist_ok=True)
    loose = {n: g for n, g in groups.items() if n.startswith('loose_')}
    still = {n: g for n, g in groups.items() if n not in wings and n not in loose}
    # The prop stands in the middle of the rooms: how far off it is decides how much of it is drawn.
    P = np.vstack([np.array(g.v) for g in still.values()])
    mid = [round(float(v), 2) for v in (P.min(0) + P.max(0)) / 2][:2] + [0.0]
    shift = -np.array(mid)
    count = []
    f = File()
    count.append(f.groups(still, light, 'NOCOL_rooms', shift))
    f.solid(COL, shift)
    f.save(f'{out}/inside-0.glb')
    f = File()
    far = {n: g for n, g in still.items() if n in module.FAR or n.endswith(('_shell', '_ceiling', '_lights', 'frames')) and not n.startswith(getattr(module, 'HIDDEN', ()) or '-')}
    count.append(f.groups(far, light, 'NOCOL_rooms', shift))
    f.save(f'{out}/inside-1.glb')
    f = File()
    f.solid([[Vector((x * 0.01, y * 0.01, z * 0.01 - 0.3)) for x in (0, 1) for y in (0, 1) for z in (0, 1)]], np.zeros(3))
    f.doc['nodes'][0]['name'] = 'NOCOL_speck'
    f.save(f'{out}/inside-2.glb')
    wing_count = {}
    for w in sorted(wings):
        f = File()
        wing_count[w] = f.groups({w: groups[w]}, light, 'SOLID_' + w, np.zeros(3))
        f.save(f'{out}/{w}.glb')
    loose_count = {}
    for n, g in loose.items():                              # things scripts put out and take away again
        f = File()
        loose_count[n[6:]] = f.groups({n: g}, light, 'NOCOL_' + n[6:], np.zeros(3))
        f.save(f'{out}/{n}.glb')
    r = lambda v: [round(float(q), 3) + 0.0 for q in v]
    with open(f'{out}/nodes.json', 'w') as file:
        json.dump({
            'at': mid,
            'triangles': [*count, 12],
            'wings': wing_count,
            'pictures': sorted({i['uri'][4:] for n in os.listdir(out) if n.endswith('.glb') for i in pictures(f'{out}/{n}')}),
            'doors': [{**d, 'hinge': r(d['hinge']), 'wide': round(max(v.x for v in groups[d['model']].v), 2)} for d in DOORS],
            'lamps': [{'color': r(c * l['strength'] for c in l['colour']), 'size': 0.1, 'radius': l['radius'], 'offset': r(snap(l) + shift), 'always': True} for l in LAMPS],
            'things': [[n, *r(p), round(t % 360, 1), round(s, 3)] for n, p, t, s in THINGS],
            **({'loose': loose_count} if loose else {}),
            **({'marks': {n: [*r(p), round(t % 360, 1)] for n, (*p, t) in MARKS.items()}} if MARKS else {}),
        }, file, indent=1)
    print('triangles', count, 'boxes', len(COL), 'lamps', len(LAMPS), 'doors', len(DOORS), 'things', len(THINGS), f'{time.time() - start:.0f} s')


def pictures(path):
    with open(path, 'rb') as f:
        f.seek(12)
        return json.loads(f.read(4 + struct.unpack('<I', f.read(4))[0])[4:]).get('images', [])


if __name__ == '__main__':
    sys.path.insert(0, HERE)
    main(sys.argv[1])
