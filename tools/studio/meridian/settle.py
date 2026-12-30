"""Puts plants, stones and bins on the ground that was really built.

The parts are made side by side and place their props on plan.height, while the
finished surface can lie elsewhere: a slope in 6 m cells, a garden that was
levelled, a rock wall. This looks at the finished models and moves the props
that would hang in the air or sink in."""
import json
import os
import struct

import numpy as np
from scipy.spatial import cKDTree

import kit

KINDS = ('scrub', 'grass', 'straw', 'weeds', 'cactus', 'agave', 'bush', 'flowers', 'tree', 'palm', 'bloom', 'olive', 'citrus',
         'jacaranda', 'cypress', 'pear', 'oleander', 'boulders', '_bin_', 'bench')
REACH = 5.0                     # farther off than this is not a mistake of the ground


def surfaces(path):
    """The triangles of a model one can see and that face up, (n, 3, 3)."""
    with open(path, 'rb') as f:
        raw = f.read()
    size = struct.unpack('<I', raw[12:16])[0]
    doc, body = json.loads(raw[20:20 + size]), raw[28 + size:]

    def read(k, kind, width):
        a = doc['accessors'][k]
        v = doc['bufferViews'][a['bufferView']]
        start = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        return np.frombuffer(body, kind, a['count'] * width, start).reshape(-1, width)
    out = [np.zeros((0, 3, 3))]
    for node in doc['nodes']:
        if 'mesh' not in node or node['name'].startswith(('COL_', 'FAR_', 'NOCOL_FAR_', 'WATER_', 'GROUND_WATER')):
            continue
        for p in doc['meshes'][node['mesh']]['primitives']:
            q = read(p['attributes']['POSITION'], '<f4', 3)[read(p['indices'], {5123: '<u2', 5125: '<u4'}[doc['accessors'][p['indices']]['componentType']], 1).ravel()].astype(float)
            out.append(np.column_stack([q[:, 0], -q[:, 2], q[:, 1]]).reshape(-1, 3, 3))
    t = np.vstack(out)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    return t[n[:, 2] > 0.3 * np.linalg.norm(n, axis=1) + 1e-9]


def heights(world, points):
    """All surface heights over each of the points (n, 2), a sorted array each."""
    tree, found, models = cKDTree(points), [[] for _ in points], {}
    for node in world.nodes:
        if not node.get('asset', '').startswith('self:'):
            continue
        path = node['asset'][5:]
        if path not in models:
            models[path] = surfaces(os.path.join(kit.OUT, path))
        t, put = models[path], node['transform']
        if not len(t):
            continue
        t = t * put['scale']
        t = np.concatenate([t[..., :2] @ kit.rot2(put['rotation'][2]).T, t[..., 2:]], -1) + put['position']
        low, high = t[..., :2].min(1), t[..., :2].max(1)
        near = tree.query_ball_point((low + high) / 2, np.linalg.norm(high - low, axis=1) / 2 + 0.01)
        k = np.repeat(np.arange(len(t)), [len(q) for q in near])
        if not len(k):
            continue
        p = np.concatenate([q for q in near if q]).astype(int)
        a = t[k, 0]
        u, v, w = t[k, 1] - a, t[k, 2] - a, points[p] - a[:, :2]
        area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        r, s = (w[:, 0] * v[:, 1] - w[:, 1] * v[:, 0]) / area, (u[:, 0] * w[:, 1] - u[:, 1] * w[:, 0]) / area
        inside = (r >= -1e-6) & (s >= -1e-6) & (r + s <= 1 + 1e-6)
        z = a[:, 2] + r * u[:, 2] + s * v[:, 2]
        for i, h in zip(p[inside], z[inside]):
            found[i].append(h)
    return [np.sort(q) for q in found]


def settle(world):
    chosen = [k for k, i in enumerate(world.instances) if any(q in i[0] for q in KINDS)]
    points = np.array([world.instances[k][1:3] for k in chosen])
    moved = 0
    for k, found in zip(chosen, heights(world, points)):
        name, x, y, z, *rest = world.instances[k]
        deep = 0.6 if 'boulders' in name else 0.25          # stones may lie well into the ground
        if not len(found) or ((found > z - 0.2) & (found < z + deep)).any():
            continue
        above, below = found[found > z], found[found <= z]
        if len(below) and (z - below[-1] < 1.0 or not len(above) or above[0] - z > REACH):
            best = below[-1]
        else:                                               # sunk; the ground can have older layers under it
            best = above[0]
        while ((found > best + 1e-6) & (found < best + 0.4)).any():     # paving on the ground, a lawn on a slab
            best = found[(found > best + 1e-6) & (found < best + 0.4)].max()
        if abs(best - z) < REACH:
            world.instances[k] = (name, x, y, float(best) - 0.03, *rest)
            moved += 1
    print(f'settled {moved} of {len(chosen)} plants and small things')
