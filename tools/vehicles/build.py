"""Build cars: `python build.py sedan police --to content/sare-rp-town/vehicles`
(all of them with no name).

Needs numpy, scipy, shapely and bpy (only for its triangulation).
"""
import argparse
import importlib
import json
import struct
from pathlib import Path

import numpy as np

import bpy  # noqa: F401  (gives mathutils)
import parts
from parts import about, block, turned
from skin import Mesh, Skin

CARS = ['sedan', 'police', 'taxi', 'sports', 'compact', 'suv', 'pickup', 'towtruck', 'ambulance', 'dumper']

# Colour (sRGB), roughness, metal, opacity.
MATERIALS = {
    'paint': ((255, 255, 255), 0.09, 0.4, 1),
    'glass': ((16, 20, 22), 0.06, 0.0, 0.42),
    'lens': ((235, 240, 245), 0.06, 0.0, 0.10),
    'red lens': ((150, 8, 10), 0.06, 0.0, 0.62),
    'red dome': ((235, 22, 20), 0.08, 0.0, 0.8),
    'blue dome': ((24, 84, 255), 0.08, 0.0, 0.8),
    'amber dome': ((255, 140, 10), 0.08, 0.0, 0.8),
    'white': ((236, 237, 236), 0.12, 0.1, 1),
    'gloss': ((9, 9, 10), 0.08, 0.0, 1),
    'black': ((20, 20, 21), 0.62, 0.0, 1),
    'dark': ((5, 5, 5), 0.95, 0.0, 1),
    'chrome': ((205, 207, 210), 0.12, 1.0, 1),
    'satin': ((150, 152, 156), 0.38, 1.0, 1),
    'rim': ((168, 171, 176), 0.24, 0.95, 1),
    'steel': ((30, 31, 33), 0.42, 0.5, 1),
    'barrel': ((62, 63, 66), 0.35, 0.8, 1),
    'disc': ((130, 128, 126), 0.36, 0.9, 1),
    'caliper': ((60, 61, 64), 0.4, 0.3, 1),
    'tyre': ((22, 22, 23), 0.86, 0.0, 1),
    'mirror': ((190, 196, 200), 0.06, 1.0, 1),
    'lamp': ((250, 250, 245), 0.25, 0.0, 1),
    'red': ((190, 12, 14), 0.22, 0.0, 1),
    'blue': ((14, 60, 215), 0.22, 0.0, 1),
    'amber': ((215, 105, 20), 0.25, 0.0, 1),
    'plate': ((228, 229, 226), 0.45, 0.0, 1),
    'ink': ((28, 32, 60), 0.5, 0.0, 1),
    'leather': ((34, 32, 31), 0.55, 0.0, 1),
    'cloth': ((120, 116, 110), 0.95, 0.0, 1),
    'rust': ((118, 82, 58), 0.85, 0.2, 1),
    'carpet': ((18, 18, 19), 1.0, 0.0, 1),
    'screen': ((12, 16, 24), 0.08, 0.0, 1),
}


def shell(car, near):
    """The right half of the body with what is drawn on it."""
    step, fine = [(0.05, 0.034), (0.115, 0.075), (0.27, 0.2)][near]
    plain = getattr(car, 'PLAIN', 1)                        # a flat body does with fewer
    skin = Skin(car.shape, car.SPINE, car.HEIGHT, step * plain, fine * plain, car.LOW)
    car.draw(skin, near == 0)
    skin.cut(car.BOTTOM)
    out = Mesh()

    def put(material, name, sink=0.0):
        out.add(material, *skin.corners(name, sink))
    put('paint', '')
    put('glass', 'window', 0.003 if near == 0 else 0)
    put('gloss', 'gloss')
    put('chrome', 'chrome')
    put('white', 'white')
    put('satin', 'satin')
    put('black', 'black')
    for name in ('red', 'blue', 'amber'):
        put(name, name)
    if near:
        for name, material in [('grille', 'gloss'), ('intake', 'black'), ('vent', 'black'), ('headlamp', 'satin'),
                               ('taillamp', 'red'), ('lightbar', 'red'), ('plate', 'plate')]:
            put(material, name)
        return skin, out
    out.add('dark', *skin.rim('gap', 0.012))
    put('dark', 'gap', 0.010)
    # Openings with a floor inside.
    for name, depth, wall, floor in [
            ('grille', 0.05, 'gloss', 'dark'), ('intake', 0.06, 'black', 'dark'), ('vent', 0.04, 'gloss', 'dark'),
            ('headlamp', 0.05, 'gloss', 'gloss'), ('taillamp', 0.030, 'gloss', 'gloss'),
            ('lightbar', 0.008, 'gloss', 'red'), ('plate', 0.012, 'black', 'black')]:
        out.add(wall, *skin.rim(name, depth))
        put(floor, name, depth)
    put('lens', 'headlamp')
    put('red lens', 'taillamp')
    put('red lens', 'lightbar')
    # The edge of the wheel arch turns inward.
    out.add('paint', *skin.rim('hole', 0.018))
    # The roof and pillars from inside.
    corners, normals, _ = skin.corners('', 0.018)
    low, back, front = car.LINING
    high = corners[..., 2].min(1) > low
    inside = corners[..., 1].min(1) > back
    ahead = corners[..., 1].max(1) < front
    out.add('cloth', corners[high & inside & ahead], -normals[high & inside & ahead])
    return skin, out


def under(car, part, skin, near):
    """Floor and wheel wells (right half)."""
    out = Mesh()
    z = part.BOTTOM + (0.004 if near == 0 else 0)
    wells = getattr(part, 'WELLS', car.AXLES)
    half = car.TRACK + 0.065
    inner = car.TRACK - 0.215
    wide = car.ARCH + 0.015
    ys = [part.FLOOR[0], *[a + s * wide for a in reversed(wells) for s in (-1, 1)], part.FLOOR[1]]
    widths = [half - 0.1, *([inner, half] * len(wells))]
    widths[-1] = half - 0.14
    for a, b, x in zip(ys, ys[1:], widths):
        q = [(0, a, z), (x, a, z), (x, b, z), (0, b, z)]
        out.add('dark', [[q[0], q[1], q[2]], [q[0], q[2], q[3]]], np.broadcast_to([0, 0, -1.0], (2, 3, 3)))
    t = np.linspace(-0.35, np.pi + 0.35, [18, 9, 6][near])
    for axle in wells:
        r = car.ARCH + 0.012
        ring = np.stack([np.cos(t), np.sin(t)], 1)
        # From just inside the skin to the inner wall.
        edge = skin.seen('side', ring * (r - 0.008) + [axle, car.HUB])
        rows = [[(inner, *p) for p in ring * r + [axle, car.HUB]], edge - skin.normal(edge) * 0.010]
        parts.sheet(out, 'dark', rows)
        middle = np.array([inner, axle, car.HUB])
        ring = np.array(rows[0])
        fan = np.stack([np.repeat(middle[None], len(t) - 1, 0), ring[:-1], ring[1:]], 1)
        out.add('dark', fan, np.broadcast_to([1.0, 0, 0], fan.shape))
    return out


def details(car, skin, near):
    """Mirrors, handles and small things (right half)."""
    out = Mesh()
    foot = skin.seen('side', [car.MIRROR])[0]
    out.merge(turned(parts.mirror(near), about('z', -6), foot))
    if near:
        return out
    for at in car.HANDLES:
        out.merge(turned(parts.handle(), about('y', 6), skin.seen('side', [at])[0]))
    for axle in car.AXLES:
        out.merge(turned(parts.caliper(car.WHEEL / 0.342), about('x', 0 if axle > 0 else 180), (car.TRACK, axle, car.HUB)))
    return out


def middle(car, skin, last):
    """What is not the same on both sides."""
    out = Mesh()
    for a, b in car.WIPERS:
        x = np.linspace(a[0], b[0], 9)
        line = np.stack([np.abs(x), np.linspace(a[1], b[1], 9)], 1)
        p = skin.seen('ahead', line)
        n = skin.normal(p)
        sign = np.where(x < 0, -1.0, 1)[:, None] * [1, 0, 0] + [0, 1, 1]
        p, n = p * sign, n * sign
        parts.tube(out, 'black', p + n * 0.008, 0.006, 5)
        parts.tube(out, 'black', [p[4] + n[4] * 0.018, p[1] + n[1] * 0.025 + [0, 0.03, -0.02]], 0.007, 5)
    # Number plate with made-up letters, and a shark fin.
    p = last.seen('tail', [(0, car.PLATE_AT)])[0]
    block(out, 'plate', (0.36, 0.008, 0.095), p + [0, -0.006, 0], 0.003, about('x', 3), n=2)
    parts.cut_out(out, 'ink', parts.lettering(car.PLATE_TEXT, 0.062), lambda q: (
        np.stack([q[:, 0], 0 * q[:, 0] + p[1] - 0.0115, q[:, 1] + p[2]], 1), np.tile([0, -1.0, 0], (len(q), 1))))
    if car.FIN:
        t = np.linspace(0, 1, 8)
        fin = np.array([[(0.024 * (1 - s) ** 0.7 + 0.001, car.FIN[0] - 0.15 * u - 0.035 * s * (1 - u),
                          car.FIN[1] + 0.052 * s * np.sin(min(u * 1.25, 1) * np.pi / 2) - 0.02 * u)
                         for s in (0, 0.5, 1)] for u in t])
        fin[..., 0] *= (1 - (2 * t - 1) ** 4 * 0.9)[:, None]
        parts.sheet(out, 'paint', fin)
        parts.sheet(out, 'paint', fin * [-1, 1, 1])
    out.merge(cabin(**car.CABIN))
    return out


def cabin(driver, floor, back, dash, half, doors, shelf, glass, sill, tall=1.0):
    out = Mesh()
    # The seats fit somebody whose clip has the hips over these feet, and whose
    # hands are where the wheel is ("drive" in tools/characters).
    ahead, feet = driver
    front = ahead - 0.22
    for x in (-0.38, 0.38):
        out.merge(turned(parts.seat(), np.diag([1, 1, tall]), (x, front, feet + 0.36)))
        block(out, 'carpet', (0.38, 0.42, max(feet + 0.38 - floor, 0.03)), (x, front + 0.24, (feet + 0.38 + floor) / 2), 0.01, n=2)
    if back:
        out.merge(turned(parts.bench(), np.diag([half / 0.8, 1, 1]), (0, back, floor + 0.14)))
    ends = np.array(doors)
    low, high = ends.min() - 0.35, 0.97 + dash[0]
    block(out, 'carpet', (2 * half + 0.02, high - low, 0.02), (0, (high + low) / 2, floor - 0.02), 0, n=2)
    # Dashboard: a long soft roll with a screen, instruments and vents.
    board = Mesh()
    y = np.array([[0.98, 0.90], [0.80, 0.955], [0.64, 0.93], [0.60, 0.88], [0.615, 0.80], [0.70, 0.66], [0.72, 0.36]])
    xs = np.linspace(-0.76, 0.76, 13) * half / 0.8
    parts.sheet(board, 'leather', [[(x * (1 - 0.35 * max(a - 0.7, 0)), a - 0.05 * (x / 0.76) ** 2, b - 0.02 * (x / 0.76) ** 2)
                                     for a, b in y] for x in xs], sharp=50)
    parts.sheet(board, 'satin', [[(x, a, b) for a, b in ((0.606, 0.835), (0.603, 0.825))] for x in xs])
    block(board, 'screen', (0.30, 0.016, 0.15), (0.0, 0.60, 0.955), 0.008, about('x', -12))
    block(board, 'black', (0.34, 0.16, 0.06), (-0.38, 0.66, 0.945), 0.03, about('x', -8))
    block(board, 'screen', (0.29, 0.01, 0.08), (-0.38, 0.590, 0.925), 0.004, about('x', -15), n=2)
    out.merge(turned(parts.steering_wheel(), about('x', -24), (-0.38, ahead + 0.47, feet + 0.88)))
    out.merge(turned(board, np.eye(3), (0, *dash)))
    at = front + 0.36
    block(out, 'leather', (0.20, 0.95, 0.26), (0, at + 0.12, floor + 0.12), 0.04)
    block(out, 'gloss', (0.13, 0.42, 0.01), (0, at + 0.24, floor + 0.253), 0.004, n=2)
    block(out, 'leather', (0.045, 0.045, 0.09), (0, at + 0.32, floor + 0.29), 0.02)
    block(out, 'leather', (0.17, 0.32, 0.06), (0, at - 0.16, floor + 0.28), 0.03)
    # Door cards, and the shelf behind the back seat.
    for side in (-1, 1):
        for a, b in doors:
            block(out, 'leather', (0.05, b - a, sill - floor - 0.02), (side * half, (a + b) / 2, (sill + floor + 0.02) / 2), 0.025)
            block(out, 'leather', (0.08, (b - a) * 0.6, 0.05), (side * (half - 0.035), (a + b) / 2 - 0.05, sill - 0.225), 0.022)
            block(out, 'satin', (0.012, 0.10, 0.018), (side * (half - 0.028), (a + b) / 2 + 0.25, sill - 0.115), 0.006, n=2)
    if shelf:
        block(out, 'leather', (1.28, 0.42, 0.03), (0, *shelf), 0.01, n=2)
        block(out, 'carpet', (1.30, 0.03, 0.70), (0, shelf[0] + 0.16, shelf[1] - 0.345), 0, n=2)
    block(out, 'black', (0.22, 0.03, 0.065), (0, 0.32 + dash[0], glass), 0.015, about('x', 10))
    return out


def simple_middle(car, near):
    out, c = Mesh(), car.CABIN
    up, wide = c['floor'] - 0.30, c['half'] / 0.8
    if near == 1:
        block(out, 'leather', (1.45 * wide, 0.5, 0.35), (0, 0.80 + c['dash'][0], 0.78 + c['dash'][1]), 0, n=2)
        for x in (-0.38, 0.38):
            block(out, 'leather', (0.46, 0.14, 0.70 * c.get('tall', 1)), (x, c['driver'][0] - 0.31, c['driver'][1] + 0.38 + 0.38 * c.get('tall', 1)), 0, about('x', 24), n=2)
        if c['back']:
            block(out, 'leather', (1.2 * wide, 0.14, 0.55), (0, c['back'] - 0.11, 0.75 + up), 0, about('x', 26), n=2)
    high = 1.0 + c['dash'][0]
    low = max(high - 2.5, car.FLOOR[0])
    block(out, 'dark', (1.6 * wide, high - low, 0.05), (0, (low + high) / 2, 0.62 + up), 0, n=2)
    return out


def write(path, nodes):
    """A .glb with (name, place, mesh) nodes; y up, the nose along -z."""
    data, views, accessors, meshes, listed = bytearray(), [], [], [], []
    names = list(MATERIALS)

    def store(array, kind, target):
        while len(data) % 4:
            data.append(0)
        views.append({'buffer': 0, 'byteOffset': len(data), 'byteLength': array.nbytes, 'target': target})
        data.extend(array.tobytes())
        size = {'VEC3': 5126, 'SCALAR': 5125}[kind]
        one = {'bufferView': len(views) - 1, 'componentType': size, 'count': len(array), 'type': kind}
        if target == 34962:
            one |= {'min': array.min(0).tolist(), 'max': array.max(0).tolist()}
        accessors.append(one)
        return len(accessors) - 1
    turn = lambda v: np.stack([v[..., 0], v[..., 2], -v[..., 1]], -1)
    for name, place, mesh in nodes:
        primitives = []
        for material, pieces in mesh.parts.items():
            if not sum(len(c) for c, *_ in pieces):
                continue
            corners = turn(np.concatenate([c for c, *_ in pieces])).reshape(-1, 3)
            normals = turn(np.concatenate([n for _, n, _ in pieces])).reshape(-1, 3)
            shade = np.concatenate([s for *_, s in pieces]).reshape(-1, 1)
            both = np.concatenate([corners.round(5), normals.round(3), shade.round(2)], 1).astype('<f4') + 0.0
            unique, index = np.unique(both, axis=0, return_inverse=True)
            normal = unique[:, 3:6] / np.linalg.norm(unique[:, 3:6], axis=1, keepdims=True)
            primitives.append({
                'attributes': {'POSITION': store(unique[:, :3].copy(), 'VEC3', 34962),
                               'NORMAL': store(normal.astype('<f4'), 'VEC3', 34962)},
                'indices': store(index.ravel().astype('<u4'), 'SCALAR', 34963),
                'material': names.index(material)})
            if unique[:, 6].min() < 1:
                primitives[-1]['attributes']['COLOR_0'] = store(np.repeat(unique[:, 6:], 3, 1), 'VEC3', 34962)
        meshes.append({'name': name, 'primitives': primitives})
        listed.append({'name': name, 'mesh': len(meshes) - 1, 'translation': turn(np.array(place, float)).tolist()})
    linear = lambda c: (c / 255 / 12.92) if c <= 10 else ((c / 255 + 0.055) / 1.055) ** 2.4
    document = {
        'asset': {'version': '2.0', 'generator': 'SARE tools/vehicles (CC0)'}, 'scene': 0,
        'scenes': [{'nodes': list(range(len(listed)))}], 'nodes': listed, 'meshes': meshes,
        'materials': [{
            'name': name, 'doubleSided': True, 'alphaMode': 'OPAQUE' if alpha == 1 else 'BLEND',
            'pbrMetallicRoughness': {'baseColorFactor': [*(round(linear(c), 5) for c in color), alpha],
                                     'roughnessFactor': rough, 'metallicFactor': metal}}
            for name, (color, rough, metal, alpha) in MATERIALS.items()],
        'accessors': accessors, 'bufferViews': views, 'buffers': [{'byteLength': len(data)}]}
    text = json.dumps(document, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    data.extend(b'\0' * (-len(data) % 4))
    body = struct.pack('<II', len(text), 0x4E4F534A) + text + struct.pack('<II', len(data), 0x004E4942) + data
    Path(path).write_bytes(struct.pack('<III', 0x46546C67, 2, 12 + len(body)) + body)


def build(car, path):
    drop = np.array([0, getattr(car, 'MIDDLE', 0), car.ORIGIN])
    nodes = []
    for near, tag in enumerate(['', '.lod1', '.lod2']):
        half, skins = Mesh(), []
        # A pickup's bed is a second body behind the first.
        whole = [car, *getattr(car, 'MORE', [])]
        for part in whole:
            skin, one = shell(part, near)
            if near == 0:
                part.lamps(skin, one)
            one.merge(under(car, part, skin, near))
            half.merge(one)
            skins.append(skin)
        skin = skins[0]
        if near < 2:
            half.merge(details(car, skin, near))
        body = half.mirrored()
        body.merge(middle(car, skin, skins[-1]) if near == 0 else simple_middle(car, near))
        # What only this car has.
        for part, skin in zip(whole, skins):
            part.extras(skin, body, near)
        nodes.append((f'body{tag}', -drop, body))
        count = body.triangles()
        wheel = turned(parts.wheel(car.WHEEL, near, car.RIMS), np.diag([getattr(car, 'TYRES', 1), 1, 1]))
        for name, side, axle in [('lf', -1, 0), ('rf', 1, 0), ('lb', -1, 1), ('rb', 1, 1)]:
            hub = np.array([side * car.TRACK, car.AXLES[axle], car.HUB]) - drop
            one = wheel if side > 0 else turned(wheel, about('z', 180))
            nodes.append((f'wheel_{name}{tag}', hub, one))
            count += one.triangles()
        print(f'  {tag or "near"}: {count} triangles')
    write(path, nodes)
    print(f'  {path.stat().st_size / 1e6:.2f} MB')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('cars', nargs='*', default=CARS)
    parser.add_argument('--to', required=True, type=Path)
    args = parser.parse_args()
    for name in args.cars:
        print(name)
        build(importlib.import_module(name), args.to / f'{name}.glb')


if __name__ == '__main__':
    main()
