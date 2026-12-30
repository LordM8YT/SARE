"""Cars on show: the game's own vehicles (tools/vehicles) as props that stand still, in any paint."""
import io
import json
import os
import struct

import numpy as np
from PIL import Image


def read(path):
    with open(path, 'rb') as f:
        data = f.read()
    n = struct.unpack('<I', data[12:16])[0]
    return json.loads(data[20:20 + n]), data[28 + n:]


def level_of(node):
    return int(node['name'][-1]) if '.lod' in node['name'] else 0


def linear(colour):
    c = np.array([int(colour.lstrip('#')[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    return [float(round(v, 5)) for v in np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)]


def save(source, colour, paths):
    """Write one file for each level of detail, standing on the ground; returns their triangle counts."""
    doc, blob = read(source)
    nodes = [n for n in doc['nodes'] if 'mesh' in n]
    ends = lambda n: [(np.array(a[side]) + n.get('translation', (0, 0, 0))) for side in ('min', 'max')
                      for p in doc['meshes'][n['mesh']]['primitives'] for a in [doc['accessors'][p['attributes']['POSITION']]]]
    corners = np.array([c for n in nodes if level_of(n) == 0 for c in ends(n)])
    low, high = corners.min(0), corners.max(0)
    counts = []
    for level, path in enumerate(paths):
        out, data, seen = {'asset': {'version': '2.0', 'generator': 'SARE cars on show'}, 'scene': 0}, bytearray(), {}
        views, accessors, meshes, stand = [], [], [], []

        def add(raw, **more):
            data.extend(b'\0' * (-len(data) % 4))
            views.append({'buffer': 0, 'byteOffset': len(data), 'byteLength': len(raw), **more})
            data.extend(raw)
            return len(views) - 1

        def take(i):
            if i not in seen:
                a = doc['accessors'][i]
                v = doc['bufferViews'][a['bufferView']]
                start = v.get('byteOffset', 0)
                accessors.append({**a, 'bufferView': add(blob[start:start + v['byteLength']], target=v['target'])})
                seen[i] = len(accessors) - 1
            return seen[i]

        for n in nodes:
            if level_of(n) == level:
                meshes.append({'primitives': [{**p, 'attributes': {k: take(i) for k, i in p['attributes'].items()}, 'indices': take(p['indices'])}
                                              for p in doc['meshes'][n['mesh']]['primitives']]})
                x, y, z = n.get('translation', (0, 0, 0))
                stand.append({'name': 'NOCOL_' + n['name'], 'mesh': len(meshes) - 1, 'translation': [x, y - float(low[1]), z]})
        counts.append(sum(accessors[p['indices']]['count'] // 3 for m in meshes for p in m['primitives']))
        if level == 0:                                  # what players bump into: the body, and the cabin on it
            size, mid = high - low, (low + high) / 2
            for name, wide, tall, z0, z1 in (('COL_body', 0.94, 0.62, low[2], high[2]), ('COL_cabin', 0.74, 0.96, mid[2] - size[2] * 0.2, mid[2] + size[2] * 0.3)):
                x = size[0] * wide / 2
                P = np.array([(a, b, c) for a in (mid[0] - x, mid[0] + x) for b in (0, size[1] * tall) for c in (z0, z1)], '<f4')
                F = np.array([(0, 1, 3), (0, 3, 2), (4, 6, 7), (4, 7, 5), (0, 4, 5), (0, 5, 1), (2, 3, 7), (2, 7, 6), (0, 2, 6), (0, 6, 4), (1, 5, 7), (1, 7, 3)], '<u2')
                accessors.append({'bufferView': add(P.tobytes(), target=34962), 'componentType': 5126, 'count': 8, 'type': 'VEC3',
                                  'min': [float(v) for v in P.min(0)], 'max': [float(v) for v in P.max(0)]})
                accessors.append({'bufferView': add(F.tobytes(), target=34963), 'componentType': 5123, 'count': 36, 'type': 'SCALAR'})
                meshes.append({'primitives': [{'attributes': {'POSITION': len(accessors) - 2}, 'indices': len(accessors) - 1}]})
                stand.append({'name': name, 'mesh': len(meshes) - 1})
        # A material shines in a world only when it brings a picture of how: one white dot will do.
        dot = io.BytesIO()
        Image.new('RGB', (1, 1), '#ffffff').save(dot, 'PNG')
        materials = []
        for m in doc['materials']:
            m = json.loads(json.dumps(m))
            pbr = m['pbrMetallicRoughness']
            if m['name'] == 'paint':
                pbr['baseColorFactor'] = [*linear(colour), 1]
            if m.get('alphaMode') != 'BLEND':
                pbr['metallicRoughnessTexture'] = {'index': 0}
            materials.append(m)
        out.update(scenes=[{'nodes': list(range(len(stand)))}], nodes=stand, meshes=meshes, materials=materials, accessors=accessors, textures=[{'source': 0}],
                   images=[{'bufferView': add(dot.getvalue()), 'mimeType': 'image/png'}], bufferViews=views)
        data.extend(b'\0' * (-len(data) % 4))
        out['buffers'] = [{'byteLength': len(data)}]
        text = json.dumps(out, separators=(',', ':')).encode()
        text += b' ' * (-len(text) % 4)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(text) + len(data), len(text), b'JSON') + text + struct.pack('<I4s', len(data), b'BIN\0') + data)
    return counts
