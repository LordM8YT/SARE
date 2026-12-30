"""Build a car: `python build.py --out content/sare-rp-town/vehicles/sedan.glb`.

Needs numpy, scipy, shapely and bpy (only for its triangulation).
"""
import argparse
import json
import struct
from pathlib import Path

import numpy as np

import bpy  # noqa: F401  (gives mathutils)
import parts
import sedan as car
from parts import about, block, turned
from skin import Mesh, Skin

# Colour (sRGB), roughness, metal, opacity.
MATERIALS = {
    'paint': ((255, 255, 255), 0.09, 0.4, 1),
    'glass': ((16, 20, 22), 0.06, 0.0, 0.42),
    'lens': ((235, 240, 245), 0.06, 0.0, 0.10),
    'red lens': ((150, 8, 10), 0.06, 0.0, 0.62),
    'gloss': ((9, 9, 10), 0.08, 0.0, 1),
    'black': ((20, 20, 21), 0.62, 0.0, 1),
    'dark': ((5, 5, 5), 0.95, 0.0, 1),
    'chrome': ((205, 207, 210), 0.12, 1.0, 1),
    'satin': ((150, 152, 156), 0.38, 1.0, 1),
    'rim': ((168, 171, 176), 0.24, 0.95, 1),
    'barrel': ((62, 63, 66), 0.35, 0.8, 1),
    'disc': ((130, 128, 126), 0.36, 0.9, 1),
    'caliper': ((60, 61, 64), 0.4, 0.3, 1),
    'tyre': ((22, 22, 23), 0.86, 0.0, 1),
    'mirror': ((190, 196, 200), 0.06, 1.0, 1),
    'lamp': ((250, 250, 245), 0.25, 0.0, 1),
    'red': ((190, 12, 14), 0.22, 0.0, 1),
    'amber': ((215, 105, 20), 0.25, 0.0, 1),
    'plate': ((228, 229, 226), 0.45, 0.0, 1),
    'ink': ((28, 32, 60), 0.5, 0.0, 1),
    'leather': ((34, 32, 31), 0.55, 0.0, 1),
    'cloth': ((120, 116, 110), 0.95, 0.0, 1),
    'carpet': ((18, 18, 19), 1.0, 0.0, 1),
    'screen': ((12, 16, 24), 0.08, 0.0, 1),
}


def shell(near):
    """The right half of the body with what is drawn on it."""
    step, fine = [(0.05, 0.034), (0.115, 0.075), (0.27, 0.2)][near]
    skin = Skin(car.shape, car.SPINE, car.HEIGHT, step, fine)
    car.draw(skin, near == 0)
    skin.cut(car.BOTTOM)
    out = Mesh()

    def put(material, name, sink=0.0):
        out.add(material, *skin.corners(name, sink))
    put('paint', '')
    put('glass', 'window', 0.003 if near == 0 else 0)
    put('gloss', 'gloss')
    put('chrome', 'chrome')
    put('black', 'black')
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
    high = corners[..., 2].min(1) > 0.95
    inside = np.abs(corners[..., 1]).max(1) < 1.7
    ahead = corners[..., 1].max(1) < 0.95
    out.add('cloth', corners[high & inside & ahead], -normals[high & inside & ahead])
    return skin, out


def strip(skin, mesh, material, view, line, sink, radius, sides=6, flat=1.0):
    """A bar along a line on the surface, `sink` metres in."""
    p = skin.seen(view, line)
    parts.tube(mesh, material, p - skin.normal(p) * sink, radius, sides, flat=flat)


def lamps(skin, out):
    """What is behind the lenses, and the bars of the grille (right half)."""
    # Running light: a bright line under the lamp that turns up at its end.
    t = np.linspace(0, 1, 24)
    strip(skin, out, 'lamp', 'nose', np.stack([32 + 43 * t, 0.664 + 0.002 * t + 0.072 * t ** 2.4], 1), 0.016, 0.0055)
    for degrees, z in ((38, 0.693), (48, 0.701), (57.5, 0.713)):
        p = skin.seen('nose', [(degrees, z)])
        one = Mesh()
        parts.lathe(one, 'chrome', [(-0.02, 0.012), (0.0, 0.024), (0.003, 0.0255), (0.0, 0.027), (-0.02, 0.027)], 20)
        parts.lathe(one, 'screen', [(-0.02, 0.022), (-0.008, 0.021), (0.0, 0.015), (0.004, 0.0)], 20)
        way = np.array([[0.0, -1, 0], [1, 0, 0], [0, 0, 1]])  # +x to +y
        out.merge(turned(one, about('z', -(degrees - 34) * 0.7) @ way, (p - skin.normal(p) * 0.036)[0]))
    strip(skin, out, 'amber', 'nose', [(66, 0.722), (76, 0.744)], 0.014, 0.005)
    # Grille: thin bars, each a little deeper than the frame.
    for z in np.linspace(0.462, 0.675, 11):
        wide = np.interp(z, [0.45, 0.62, 0.69], [18.5, 26.8, 26.5])
        strip(skin, out, 'satin', 'nose',
              np.stack([np.linspace(-0.5, wide, 8), np.full(8, z)], 1), 0.018, 0.0036, 6, 1.8)
    ring = car.GRILLE[car.GRILLE[:, 0] > 1]
    first = np.argmin(np.where(ring[:, 1] > 0.6, ring[:, 0], 99))
    ring = np.roll(ring, -first, 0)
    ring = np.concatenate([[(-0.5, ring[0, 1])], ring, [(-0.5, ring[-1, 1])]])
    strip(skin, out, 'chrome', 'nose', ring, -0.001, 0.0055, 8)
    for z in (0.288, 0.306, 0.324):
        strip(skin, out, 'black', 'nose', np.stack([np.linspace(-0.5, 25, 8), np.full(8, z)], 1), 0.03, 0.005, 5)
    # Rear: a light line around each lamp and two bars in it.
    t = np.linspace(0, 1, 20)
    strip(skin, out, 'red', 'tail', np.stack([27 + 48 * t, 0.892 + 0.012 * np.sin(t * 3)], 1), 0.014, 0.0055)
    strip(skin, out, 'red', 'tail', np.stack([30 + 44 * t, 0.835 - 0.020 * np.sin(t * 2.6) + 0.035 * t ** 3], 1), 0.014, 0.0055)
    strip(skin, out, 'lamp', 'tail', [(36, 0.862), (46, 0.864)], 0.016, 0.006)
    strip(skin, out, 'amber', 'tail', [(50, 0.864), (64, 0.868)], 0.016, 0.006)
    # Reflectors low in the bumper, and the exhaust.
    strip(skin, out, 'red', 'tail', [(46, 0.42), (56, 0.425)], -0.001, 0.007, 6, 0.5)
    pipe = Mesh()
    parts.lathe(pipe, 'chrome', [(-0.12, 0.034), (0.0, 0.036), (0.002, 0.034), (0.0, 0.031), (-0.03, 0.030)], 20)
    parts.lathe(pipe, 'dark', [(-0.03, 0.030), (-0.03, 0.0)], 20)
    out.merge(turned(pipe, [[0, 1.4, 0], [-1, 0, 0], [0, 0, 1]], (0.52, -2.305, 0.262)))


def under(near):
    """Floor and wheel wells (right half)."""
    out = Mesh()
    z = car.BOTTOM + (0.004 if near == 0 else 0)
    half = 0.86
    ys = [-2.18, *[a + s * 0.40 for a in reversed(car.AXLES) for s in (-1, 1)], 2.05]
    for a, b, x in [(ys[0], ys[1], half - 0.1), (ys[1], ys[2], 0.58), (ys[2], ys[3], half), (ys[3], ys[4], 0.58),
                    (ys[4], ys[5], half - 0.14)]:
        q = [(0, a, z), (x, a, z), (x, b, z), (0, b, z)]
        out.add('dark', [[q[0], q[1], q[2]], [q[0], q[2], q[3]]], np.broadcast_to([0, 0, -1.0], (2, 3, 3)))
    t = np.linspace(-0.35, np.pi + 0.35, [18, 9, 6][near])
    for axle in car.AXLES:
        r = car.ARCH + 0.012
        rows = [[(x, axle + np.cos(a) * r, car.HUB + np.sin(a) * r) for a in t] for x in (0.58, 0.885)]
        parts.sheet(out, 'dark', rows)
        middle = np.array([0.58, axle, car.HUB])
        ring = np.array(rows[0])
        fan = np.stack([np.repeat(middle[None], len(t) - 1, 0), ring[:-1], ring[1:]], 1)
        out.add('dark', fan, np.broadcast_to([1.0, 0, 0], fan.shape))
    return out


def details(skin, near):
    """Mirrors, handles and small things (right half)."""
    out = Mesh()
    foot = skin.seen('side', [(0.66, 0.935)])[0]
    out.merge(turned(parts.mirror(near), about('z', -6), foot + [0.0, 0.0, 0.0]))
    if near:
        return out
    for y in (-0.02, -1.0):
        p = skin.seen('side', [(y, 0.795 if y > -0.5 else 0.815)])[0]
        lean = about('y', 6) @ about('z', 0)
        out.merge(turned(parts.handle(), lean, p))
    for axle in car.AXLES:
        out.merge(turned(parts.caliper(), about('x', 0 if axle > 0 else 180), (car.TRACK, axle, car.HUB)))
    return out


def middle():
    """What is not the same on both sides."""
    out = Mesh()
    # Wipers.
    skin = Skin(car.shape, car.SPINE, car.HEIGHT, 1, 1)
    for a, b in [((-0.60, 0.985), (0.02, 0.972)), ((0.0, 0.985), (0.58, 0.985))]:
        x = np.linspace(a[0], b[0], 9)
        line = np.stack([np.abs(x), np.linspace(a[1], b[1], 9)], 1)
        p = skin.seen('ahead', line)
        n = skin.normal(p)
        sign = np.where(x < 0, -1.0, 1)[:, None] * [1, 0, 0] + [0, 1, 1]
        p, n = p * sign, n * sign
        parts.tube(out, 'black', p + n * 0.008, 0.006, 5)
        parts.tube(out, 'black', [p[4] + n[4] * 0.018, p[1] + n[1] * 0.025 + [0, 0.03, -0.02]], 0.007, 5)
    # Number plate with made-up letters, and a shark fin.
    p = skin.seen('tail', [(0, 0.717)])[0]
    block(out, 'plate', (0.36, 0.008, 0.095), p + [0, -0.006, 0], 0.003, about('x', 3), n=2)
    place = {'a': (0, 1, 1), 'b': (1, 0.5, 0), 'c': (1, -0.5, 0), 'd': (0, -1, 1), 'e': (-1, -0.5, 0), 'f': (-1, 0.5, 0), 'g': (0, 0, 1)}
    text = {'S': 'afgcd', 'E': 'adefg', '4': 'bcfg', '2': 'abged', '0': 'abcdef', '7': 'abc'}
    for i, letter in enumerate('SE4207'):
        x = (i - 2.5) * 0.052 + (0.008 if i > 1 else -0.004)
        for s in text[letter]:
            dx, dz, flat = place[s]
            size = (0.030, 0.003, 0.008) if flat else (0.008, 0.003, 0.032)
            # Read from behind the car.
            block(out, 'ink', size, p + [x + dx * 0.012, -0.0115, dz * 0.026], 0, n=2)
    t = np.linspace(0, 1, 8)
    fin = [[(w * (0.024 * (1 - s) ** 0.7 + 0.001) * (1 - (2 * u - 1) ** 4 * 0.9), -0.80 - 0.15 * u - 0.035 * s * (1 - u),
             1.408 + 0.052 * s * np.sin(min(u * 1.25, 1) * np.pi / 2) - 0.02 * u)
            for s in (0, 0.5, 1)] for u in t for w in (1,)]
    fin = np.array(fin)
    parts.sheet(out, 'paint', fin)
    parts.sheet(out, 'paint', fin * [-1, 1, 1])
    out.merge(cabin())
    return out


def cabin():
    out = Mesh()
    floor = 0.30
    for x in (-0.38, 0.38):
        out.merge(turned(parts.seat(), np.eye(3), (x, -0.36, floor + 0.12)))
    out.merge(turned(parts.bench(), np.eye(3), (0, -1.22, floor + 0.14)))
    block(out, 'carpet', (1.62, 2.7, 0.02), (0, -0.25, floor - 0.02), 0, n=2)
    # Dashboard: a long soft roll with a screen, instruments and vents.
    y = np.array([[1.02, 0.93], [0.80, 0.955], [0.64, 0.93], [0.60, 0.88], [0.615, 0.80], [0.70, 0.66], [0.72, 0.36]])
    xs = np.linspace(-0.76, 0.76, 13)
    parts.sheet(out, 'leather', [[(x, a - 0.05 * (x / 0.76) ** 2, b - 0.02 * (x / 0.76) ** 2) for a, b in y] for x in xs], sharp=50)
    parts.sheet(out, 'satin', [[(x, a, b) for a, b in ((0.606, 0.835), (0.603, 0.825))] for x in xs])
    block(out, 'screen', (0.30, 0.016, 0.15), (0.0, 0.60, 0.955), 0.008, about('x', -12))
    block(out, 'black', (0.34, 0.16, 0.06), (-0.38, 0.66, 0.945), 0.03, about('x', -8))
    block(out, 'screen', (0.29, 0.01, 0.08), (-0.38, 0.590, 0.925), 0.004, about('x', -15), n=2)
    out.merge(turned(parts.steering_wheel(), about('x', -24), (-0.38, 0.45, 0.83)))
    block(out, 'leather', (0.20, 0.95, 0.26), (0, 0.12, floor + 0.12), 0.04)
    block(out, 'gloss', (0.13, 0.42, 0.01), (0, 0.24, floor + 0.253), 0.004, n=2)
    block(out, 'leather', (0.045, 0.045, 0.09), (0, 0.32, floor + 0.29), 0.02)
    block(out, 'leather', (0.17, 0.32, 0.06), (0, -0.16, floor + 0.28), 0.03)
    # Door cards, and the shelf behind the back seat.
    for side in (-1, 1):
        for a, b in ((-0.19, 0.95), (-1.25, -0.22)):
            block(out, 'leather', (0.05, b - a, 0.62), (side * 0.80, (a + b) / 2, 0.635), 0.025)
            block(out, 'leather', (0.08, (b - a) * 0.6, 0.05), (side * 0.765, (a + b) / 2 - 0.05, 0.72), 0.022)
            block(out, 'satin', (0.012, 0.10, 0.018), (side * 0.772, (a + b) / 2 + 0.25, 0.83), 0.006, n=2)
    block(out, 'leather', (1.28, 0.42, 0.03), (0, -1.56, 1.005), 0.01, n=2)
    block(out, 'carpet', (1.30, 0.03, 0.70), (0, -1.40, 0.66), 0, n=2)
    block(out, 'black', (0.22, 0.03, 0.065), (0, 0.32, 1.31), 0.015, about('x', 10))
    return out


def simple_middle(near):
    out = Mesh()
    if near == 1:
        block(out, 'leather', (1.45, 0.5, 0.35), (0, 0.80, 0.78), 0, n=2)
        for x in (-0.38, 0.38):
            block(out, 'leather', (0.46, 0.14, 0.70), (x, -0.45, 0.80), 0, about('x', 24), n=2)
        block(out, 'leather', (1.2, 0.14, 0.55), (0, -1.33, 0.75), 0, about('x', 26), n=2)
    block(out, 'dark', (1.6, 2.5, 0.05), (0, -0.25, 0.62), 0, n=2)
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


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', required=True)
    out = parser.parse_args().out
    drop = np.array([0, 0, car.ORIGIN])
    nodes = []
    for near, tag in enumerate(['', '.lod1', '.lod2']):
        skin, half = shell(near)
        if near == 0:
            lamps(skin, half)
        half.merge(under(near))
        if near < 2:
            half.merge(details(skin, near))
        body = half.mirrored()
        body.merge(middle() if near == 0 else simple_middle(near))
        nodes.append((f'body{tag}', -drop, body))
        count = body.triangles()
        wheel = parts.wheel(car.WHEEL, near)
        for name, side, axle in [('lf', -1, 0), ('rf', 1, 0), ('lb', -1, 1), ('rb', 1, 1)]:
            hub = np.array([side * car.TRACK, car.AXLES[axle], car.HUB]) - drop
            one = wheel if side > 0 else turned(wheel, about('z', 180))
            nodes.append((f'wheel_{name}{tag}', hub, one))
            count += one.triangles()
        print(f'{tag or "near"}: {count} triangles')
    write(out, nodes)
    print(f'{Path(out).stat().st_size / 1e6:.2f} MB')


if __name__ == '__main__':
    main()
