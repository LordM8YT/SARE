#!/usr/bin/env python3
"""Turn a FiveM interior (MLO) you may use into an interior ZIP for SARE Studio.

    python tools/import-mlo.py C:/Downloads/my-shop --out my-shop.zip --own "t_myshop_*"

The licence of an MLO covers what its maker made. Most of them also use GTA V's
own textures and props, which nobody else can give away, so:

- props that are not in the folder are left out (they are GTA V's). Where SARE has
  something like it in tools/furniture, that stands there instead,
- pictures are only kept when their name fits --own,
- other surfaces get one of SARE's own pictures (walls, floors, wood) or a plain
  colour (metal, glass), and other things with such a picture on them are left out.

The report says what was kept. Doors open, walls are solid and lamps glow. The ZIP
is described in docs/blender-interiors.md. Needs Pillow, and .NET for raw files.
"""
import argparse
from collections import Counter
import fnmatch
import importlib.util
import io
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import zipfile

from fivem_collision import IDENTITY, matrix
from fivem_map import jenkins

spec = importlib.util.spec_from_file_location('import_fivem', Path(__file__).with_name('import-fivem.py'))
fivem = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fivem)
require, parse_xml = fivem.require, fivem.converter.parse_xml

FURNITURE = Path(__file__).with_name('furniture')
MAX_TRIANGLES = 1_000_000   # What Studio accepts.
MAX_LAMPS = 16              # What weak PCs keep up with.
LAMP_DISTANCE = 2.5         # Metres.
BIG_PICTURE = 1024
SIZES = {'Position': 3, 'Normal': 3, 'Tangent': 4, 'BlendWeights': 4, 'BlendIndices': 4,
         **{f'Colour{i}': 4 for i in range(2)}, **{f'TexCoord{i}': 2 for i in range(8)}}
# What a surface looks like when its picture stays behind, by words in its name: a
# plain colour (sRGB), or one of SARE's own pictures and how many metres it covers.
SURFACES = (
    (r'glass|window|mirror', (0.62, 0.72, 0.76, 0.3)),
    (r'plank|parquet|laminate', ('planks', 1.7)),
    (r'wood', ('wood', 1.83)),
    (r'plaster|wall|paint', ('plaster', 3.0)),
    (r'tile', ('tiles', 2.0)),
    (r'conc|cement', ('concrete', 3.0)),
    (r'brick', ('brick', 2.0)),
    (r'carpet|cloth|fabric', (0.35, 0.36, 0.4, 1)),
    (r'metal|steel|frame|chrome|pipe|duct|galv|shel(f|ves)', (0.42, 0.44, 0.46, 1)),
)
# Pictures of things, not of surfaces.
THINGS = re.compile(r'(^|_)(prop|dlc\w*|sign\w*|poster\w*|decal\w*|page\w*)(_|\d|$)', re.I)


def number(node, tag, default=0.0):
    child = node.find(tag)
    return float(child.get('value', default)) if child is not None else default


def vector(node, tag, axes='xyz'):
    child = node.find(tag)
    values = [float(child.get(axis, 0)) for axis in axes] if child is not None else [0.0] * len(axes)
    require(all(math.isfinite(v) and abs(v) < 100000 for v in values), f'Invalid {tag}')
    return values


def turned(q, p):
    """`p` turned by the quaternion `q` (x, y, z, w)."""
    x, y, z, w = q
    t = [2 * (y * p[2] - z * p[1]), 2 * (z * p[0] - x * p[2]), 2 * (x * p[1] - y * p[0])]
    return [p[0] + w * t[0] + y * t[2] - z * t[1],
            p[1] + w * t[1] + z * t[0] - x * t[2],
            p[2] + w * t[2] + x * t[1] - y * t[0]]


def angles(q):
    """The quaternion as a SARE object has it: degrees about x, y and z, turned about x first."""
    x, y, z, w = q
    return [math.degrees(a) for a in (math.atan2(2 * (w * x + y * z), 1 - 2 * (x * x + y * y)),
                                      math.asin(max(-1, min(1, 2 * (w * y - z * x)))),
                                      math.atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z)))]


def place(entity):
    """Where an object stands and how it is turned. GTA V stores the turn the other way round."""
    x, y, z, w = vector(entity, 'rotation', 'xyzw')
    return vector(entity, 'position'), [-x, -y, -z, w]


def only_used(points, indices):
    used = sorted(set(indices))
    new = {old: i for i, old in enumerate(used)}
    return [points[i] for i in used], [new[i] for i in indices]


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


class Model:
    """The most detailed version of a YDR: [(shader, picture, vertices, indices)] and its lamps."""

    def __init__(self, root):
        shaders = [(s.findtext('Name') or '',
                    next(((p.findtext('Name') or '') for p in s.iterfind('Parameters/Item')
                          if p.get('name') == 'DiffuseSampler'), ''))
                   for s in root.iterfind('ShaderGroup/Shaders/Item')]
        self.parts = []
        for geometry in root.iterfind('DrawableModelsHigh/Item/Geometries/Item'):
            buffer = geometry.find('VertexBuffer')
            layout = [f.tag for f in buffer.find('Layout')]
            require(all(f in SIZES for f in layout), f'Unknown vertex layout {layout}')
            at, width = {}, 0
            for field in layout:
                at[field] = width
                width += SIZES[field]
            data = [float(v) for v in (buffer.findtext('Data') or buffer.findtext('Data2') or '').split()]
            require(data and len(data) % width == 0, 'Broken vertex data')

            def pick(row, field, count, default):
                start = at.get(field)
                return default if start is None else data[row + start:row + start + count]
            vertices = [(pick(row, 'Position', 3, None), pick(row, 'Normal', 3, [0, 0, 1]),
                         pick(row, 'TexCoord0', 2, [0, 0])) for row in range(0, len(data), width)]
            indices = [int(v) for v in (geometry.findtext('IndexBuffer/Data') or '').split()]
            require(len(indices) % 3 == 0 and all(0 <= i < len(vertices) for i in indices), 'Broken triangles')
            shader = int(number(geometry, 'ShaderIndex'))
            require(0 <= shader < len(shaders), 'Unknown shader')
            self.parts.append((*shaders[shader], vertices, indices))
        self.lamps = []
        for lamp in root.iterfind('Lights/Item'):
            colour = lamp.find('Colour')
            self.lamps.append((vector(lamp, 'Position'), [int(colour.get(c, 255)) / 255 for c in 'rgb'],
                               number(lamp, 'Intensity', 1), number(lamp, 'Falloff', 5)))


def corners_box(points):
    """The twelve triangles around `points`."""
    low, high = ([f(p[i] for p in points) for i in range(3)] for f in (min, max))
    v = [[high[i] if n & (1 << i) else low[i] for i in range(3)] for n in range(8)]
    return [[v[a], v[b], v[c]] for a, b, c in (
        (0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6), (0, 1, 5), (0, 5, 4),
        (2, 6, 7), (2, 7, 3), (0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5))]


def collision(root):
    """The triangles of a YBN. Round shapes become boxes."""
    faces = []

    def visit(node, parent, depth):
        require(depth <= 16, 'YBN is nested too deep')
        child = matrix(node)
        m = [sum(parent[k * 4 + row] * child[col * 4 + k] for k in range(4))
             for col in range(4) for row in range(4)]

        def emit(face):
            faces.append([[sum(m[c * 4 + r] * p[c] for c in range(3)) + m[12 + r] for r in range(3)]
                          for p in face])
            require(len(faces) <= MAX_TRIANGLES, 'Too much collision')
        kind = node.get('type')
        if kind == 'Composite':
            for item in node.find('Children'):
                visit(item, m, depth + 1)
        elif kind in ('Geometry', 'GeometryBVH'):
            centre = vector(node, 'GeometryCenter')
            points = [[float(v) + c for v, c in zip(row.replace(',', ' ').split(), centre)]
                      for row in (node.findtext('Vertices') or '').strip().splitlines()]
            for polygon in node.find('Polygons'):
                at = [points[int(polygon.get(k))] for k in ('v1', 'v2', 'v3', 'v4', 'v')
                      if polygon.get(k) is not None]
                if polygon.tag == 'Triangle':
                    emit(at)
                    continue
                radius = float(polygon.get('radius', 0))
                if polygon.tag == 'Box':
                    # Four of the corners, no two beside each other: the opposite ones follow.
                    middle = [sum(p[i] for p in at) / 4 for i in range(3)]
                    at += [[2 * m_ - v for m_, v in zip(middle, p)] for p in at]
                    a, b, c, d, a_, b_, c_, d_ = at
                    for q in ((a, d_, b, c_), (a, c_, d, b_), (a, b_, c, d_),
                              (a_, d, b_, c), (a_, c, d_, b), (a_, b, c_, d)):
                        emit([q[0], q[1], q[2]])
                        emit([q[0], q[2], q[3]])
                    continue
                grown = [[p[i] + s * radius for i in range(3)] for p in at for s in (-1, 1)]
                for face in corners_box(grown):
                    emit(face)
        else:
            for face in corners_box([vector(node, 'BoxMin'), vector(node, 'BoxMax')]):
                emit(face)
    visit(root.find('Bounds'), IDENTITY, 0)
    return faces


class Look:
    """Decides what a part looks like, and remembers what was left out."""

    def __init__(self, own, pictures):
        self.own, self.pictures = own, pictures
        self.kept, self.plain, self.left_out = Counter(), Counter(), Counter()
        self.png = {}

    def of(self, shader, picture, triangles):
        name = picture.lower()
        if name in self.pictures and any(fnmatch.fnmatch(name, o) for o in self.own):
            self.kept[picture] += triangles
            return ('picture', name)
        if 'decal' in shader or not name or THINGS.search(name):
            self.left_out[picture or f'({shader})'] += triangles
            return None
        for words, value in SURFACES:
            if re.search(words, name):
                self.plain[picture] += triangles
                return ('surface' if isinstance(value[0], str) else 'colour', value)
        self.left_out[picture] += triangles
        return None

    def bytes(self, name):
        if name not in self.png:
            from PIL import Image
            with Image.open(self.pictures[name]) as image:
                image = image.convert('RGBA')
                if image.getextrema()[3][0] > 250:
                    image = image.convert('RGB')
                image.thumbnail((BIG_PICTURE, BIG_PICTURE))
                out = io.BytesIO()
                image.save(out, 'PNG', optimize=True)
            self.png[name] = (out.getvalue(), image.mode == 'RGBA')
        return self.png[name]


def own_picture(name, kind, small):
    path = FURNITURE / 'surfaces' / f'{name}-{kind}.png'
    if not small:
        return path.read_bytes()
    from PIL import Image
    out = io.BytesIO()
    with Image.open(path) as image:
        image.convert('RGB').resize((image.width // 4, image.height // 4)).save(out, 'PNG', optimize=True)
    return out.getvalue()


def boxed(vertices, indices, metres):
    """The part with its picture laid flat on every side, as large as in real life."""
    points, order, known = [], [], {}
    for face in zip(*[iter(indices)] * 3):
        a, b, c = (vertices[i][0] for i in face)
        u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
        out = [abs(u[1] * v[2] - u[2] * v[1]), abs(u[2] * v[0] - u[0] * v[2]), abs(u[0] * v[1] - u[1] * v[0])]
        side = out.index(max(out))
        across, up = ((1, 2), (0, 2), (0, 1))[side]
        for i in face:
            if (i, side) not in known:
                known[i, side] = len(points)
                p, n, _ = vertices[i]
                points.append((p, n, [p[across] / metres, -p[up] / metres]))
            order.append(known[i, side])
    return points, order


def linear(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def glb(meshes, look, small=False):
    """The bytes of a .glb: {mesh name: {look: (vertices, indices)}}. SARE is z up, glTF y up."""
    blob, views, accessors = bytearray(), [], []
    materials, images, known, nodes, out = [], [], {}, [], []

    def view(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        views.append({'buffer': 0, 'byteOffset': len(blob), 'byteLength': len(data),
                      **({'target': target} if target else {})})
        blob.extend(data)
        return len(views) - 1

    def accessor(data, count, kind, component, target, **extra):
        accessors.append({'bufferView': view(data, target), 'count': count, 'type': kind,
                          'componentType': component, **extra})
        return len(accessors) - 1

    def picture(data):
        images.append({'bufferView': view(data), 'mimeType': 'image/png'})
        return {'index': len(images) - 1}

    def material(what):
        if what not in known:
            kind, value = what
            surface = {'metallicFactor': 0, 'roughnessFactor': 0.8}
            made = {'name': str(value), 'pbrMetallicRoughness': surface, 'doubleSided': True}
            if kind == 'picture':
                png, alpha = look.bytes(value)
                surface['baseColorTexture'] = picture(png)
                if alpha:
                    made.update(alphaMode='MASK', alphaCutoff=0.5)
            elif kind == 'surface':
                surface.update(metallicFactor=1, roughnessFactor=1,
                               baseColorTexture=picture(own_picture(value[0], 'colour', small)),
                               metallicRoughnessTexture=picture(own_picture(value[0], 'rough', small)))
                made['normalTexture'] = picture(own_picture(value[0], 'normal', small))
            else:
                surface['baseColorFactor'] = [*map(linear, value[:3]), value[3]]
                if value[3] < 1:
                    made['alphaMode'] = 'BLEND'
            materials.append(made)
            known[what] = len(materials) - 1
        return known[what]

    for name, looks in meshes.items():
        primitives = []
        for what, (vertices, indices) in looks.items():
            if what[0] == 'surface':
                vertices, indices = boxed(vertices, indices, what[1][1])
            points = [(p[0], p[2], -p[1]) for p, _, _ in vertices]
            attributes = {
                'POSITION': accessor(b''.join(struct.pack('<3f', *p) for p in points), len(points), 'VEC3',
                                     5126, 34962, min=[min(p[i] for p in points) for i in range(3)],
                                     max=[max(p[i] for p in points) for i in range(3)]),
                'NORMAL': accessor(b''.join(struct.pack('<3f', n[0], n[2], -n[1]) for _, n, _ in vertices),
                                   len(points), 'VEC3', 5126, 34962),
                'TEXCOORD_0': accessor(b''.join(struct.pack('<2f', *uv) for _, _, uv in vertices),
                                       len(points), 'VEC2', 5126, 34962)}
            primitives.append({'attributes': attributes, 'material': material(what),
                               'indices': accessor(struct.pack(f'<{len(indices)}I', *indices), len(indices),
                                                   'SCALAR', 5125, 34963)})
        out.append({'name': name, 'primitives': primitives})
        nodes.append({'name': name, 'mesh': len(out) - 1})
    document = {'asset': {'version': '2.0', 'generator': 'SARE import-mlo'}, 'scene': 0,
                'scenes': [{'nodes': list(range(len(nodes)))}], 'nodes': nodes, 'meshes': out,
                'materials': materials, 'accessors': accessors, 'bufferViews': views,
                'buffers': [{'byteLength': len(blob)}]}
    if images:
        document.update(images=images, samplers=[{}],
                        textures=[{'source': i, 'sampler': 0} for i in range(len(images))])
    text = json.dumps(document, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    blob += bytes(-len(blob) % 4)
    return (struct.pack('<4sII', b'glTF', 2, 28 + len(text) + len(blob)) +
            struct.pack('<I4s', len(text), b'JSON') + text + struct.pack('<I4s', len(blob), b'BIN\0') + blob)


def read(source, work):
    """Every file of the resource as XML: ({name: root} for each kind, {picture: path})."""
    found = {kind: {} for kind in ('.ydr', '.ytyp', '.ybn')}
    pictures = {}
    snapshot = work / 'xml'
    snapshot.mkdir()
    for number_, path in enumerate(fivem.checked_tree(source)):
        path = Path(path)
        raw = path.name.lower().removesuffix('.xml')
        kind = Path(raw).suffix
        if kind not in (*found, '.ytd'):
            continue
        folder = snapshot / str(number_)
        xml = fivem.converter.extract(path, folder)
        for picture in (path.parent if xml == path else folder).rglob('*.dds'):
            pictures.setdefault(picture.stem.lower(), picture)
        if kind in found:
            found[kind].setdefault(Path(raw).stem, parse_xml(xml))
    return found, pictures


def build(args, work):
    found, pictures = read(args.source, work)
    models = {'hash_%08X' % jenkins(name): name for name in found['.ydr']}

    def name_of(node, tag):
        text = (node.findtext(tag) or '').strip()
        return models.get(text, text.lower())
    mlos = [(name, a) for name, root in found['.ytyp'].items() for a in root.iterfind('archetypes/Item')
            if a.get('type') == 'CMloArchetypeDef']
    require(mlos, 'There is no MLO in this resource')
    require(len(mlos) == 1 or args.mlo, 'More than one MLO: choose one with --mlo: ' + ', '.join(n for n, _ in mlos))
    title, mlo = next((m for m in mlos if not args.mlo or m[0] == args.mlo), (None, None))
    require(mlo is not None, f'No MLO called {args.mlo}')

    # Stray geometry far from the rooms is a mistake in the file.
    rooms = [(vector(r, 'bbMin'), vector(r, 'bbMax')) for r in mlo.iterfind('rooms/Item')]
    require(rooms, 'The MLO has no rooms')
    near = [(min(r[0][i] for r in rooms) - 15, max(r[1][i] for r in rooms) + 15) for i in range(3)]
    look = Look([o.lower() for o in args.own], pictures)
    building, doors, lamps, missing, furniture = {}, [], [], Counter(), []
    swaps = {} if args.no_furniture else {
        name: swap for swap in json.loads((FURNITURE / 'swaps.json').read_text()) for name in swap['instead_of']}
    models |= {'hash_%08X' % jenkins(name): name for name in swaps}
    loaded = {}
    for entity in mlo.iterfind('entities/Item'):
        name = name_of(entity, 'archetypeName')
        if name not in found['.ydr']:
            missing[name] += 1
            if name in swaps:
                furniture.append((name, entity))
            continue
        if name not in loaded:
            loaded[name] = Model(found['.ydr'][name])
        model = loaded[name]
        at, turn = place(entity)
        scale = [number(entity, 'scaleXY', 1)] * 2 + [number(entity, 'scaleZ', 1)]
        door = 'door' in name and 'frame' not in name
        target = {} if door else building
        for shader, picture, vertices, indices in model.parts:
            what = ('surface', ('wood', 1.83)) if door else look.of(shader, picture, len(indices) // 3)
            if what is None:
                continue
            points, order = target.setdefault(what, ([], []))
            base = len(points)
            for p, n, uv in vertices:
                p = [a * b for a, b in zip(p, scale)]
                if not door:
                    p, n = [a + b for a, b in zip(turned(turn, p), at)], turned(turn, n)
                points.append((p, n, uv))
            for face in zip(*[iter(indices)] * 3):
                if door or all(a <= v <= b for i in face for v, (a, b) in zip(points[base + i][0], near)):
                    order.extend(i + base for i in face)
        if door:
            doors.append((name, at, turn, target))
        for p, colour, strength, reach in model.lamps:
            p = [a + b for a, b in zip(turned(turn, [a * b for a, b in zip(p, scale)]), at)]
            lamps.append((p, colour, strength, reach))
    require(building, 'Nothing is left: name the pictures that the maker made with --own')

    # Its walls have the name of the MLO, or the one it gives.
    wanted = {(mlo.findtext(tag) or '').strip().lower() for tag in ('physicsDictionary', 'name')}
    bounds = [root for name, root in found['.ybn'].items() if {name, 'hash_%08x' % jenkins(name)} & wanted]
    solid = collision(bounds[0]) if bounds else []
    ident = slug(f'{args.author} {args.name}')[:48].strip('-') or 'interior'
    folder = f'assets/interiors/{ident}'

    building = {what: only_used(*part) for what, part in building.items() if part[1]}
    everything = [p for points, _ in building.values() for p, _, _ in points]
    low, high = ([f(p[i] for p in everything) for i in range(3)] for f in (min, max))
    # The ground floor is where the front door stands, not the bottom of a cellar.
    ground = args.ground if args.ground is not None else 0.0
    pivot = [(low[0] + high[0]) / 2, (low[1] + high[1]) / 2, ground]

    def moved(points):
        return [([a - b for a, b in zip(p, pivot)], n, uv) for p, n, uv in points]
    meshes = {('NOCOL_' if solid else 'SOLID_') + 'building':
              {w: (moved(p), i) for w, (p, i) in building.items()}}
    if solid:
        points = [(p, [0, 0, 1], [0, 0]) for face in solid for p in face]
        meshes['COL_building'] = {('colour', (0.5, 0.5, 0.5, 1)): (moved(points), list(range(len(points))))}
    files = {f'{folder}/building.glb': glb(meshes, look)}
    nodes = []

    def add(name, relative, position, turn=(0, 0, 0), scale=(1, 1, 1), **extra):
        nodes.append({'id': len(nodes) + 2, 'name': name, 'parent': 1, 'asset': f'self:{relative}',
                      'transform': {'position': [round(a - b, 4) + 0.0 for a, b in zip(position, pivot)],
                                    'rotation': [round(v, 4) + 0.0 for v in turn],
                                    'scale': [round(v, 4) for v in scale]}, **extra})
    add('Building', f'{folder}/building.glb', pivot)
    for name, at, turn, target in doors:
        relative = f'{folder}/{slug(name)}.glb'
        points = [p for v, _ in target.values() for p, _, _ in v]
        start, end = ([f(p[i] for p in points) for i in range(3)] for f in (min, max))
        size = [b - a for a, b in zip(start, end)]
        # Hung by the hinge in GTA V; SARE wants the middle of the threshold.
        middle = [(start[0] + end[0]) / 2, (start[1] + end[1]) / 2, start[2]]
        at = [a + b for a, b in zip(turned(turn, middle), at)]
        files.setdefault(relative, glb({'SOLID_door': {
            what: ([([a - b for a, b in zip(p, middle)], n, uv) for p, n, uv in v], i)
            for what, (v, i) in target.items()}}, look, small=True))
        add('Door', relative, at, (0, 0, angles(turn)[2]), gameplay={
            'kind': 'interact', 'size': [round(max(size[:2]) + 1, 2), 3.0, round(size[2] + 0.2, 2)],
            'prompt': 'Open or close the door', 'actions': [{'do': 'toggle'}]})
    for name, entity in furniture:
        swap = swaps[name]
        at, turn = place(entity)
        size = [number(entity, tag, 1) * swap.get('scale', 1) for tag in ('scaleXY', 'scaleXY', 'scaleZ')]
        # SARE's furniture stands on its origin. Some of GTA V's has it higher up.
        at = [a + b for a, b in zip(turned(turn, [0, 0, -swap.get('origin', 0)]), at)]
        relative = f"{folder}/{swap['use']}.glb"
        if relative not in files:
            files[relative] = (FURNITURE / 'models' / f"{swap['use']}.glb").read_bytes()
        add(swap['use'].replace('-', ' ').capitalize(), relative, at, angles(turn), size)
        missing[name] -= 1
    # Lamps close together become one.
    lamps.sort(key=lambda l: -l[2] * l[3])
    chosen = []
    for lamp in lamps:
        if all(math.dist(lamp[0], other[0]) > LAMP_DISTANCE for other in chosen):
            chosen.append(lamp)
    bulb = f'{folder}/lamp.glb'
    if chosen:
        points = [([a * 0.12, b * 0.12, c * 0.04], [0, 0, -1], [0, 0]) for face in
                  corners_box([[-1, -1, -1], [1, 1, 1]]) for a, b, c in face]
        files[bulb] = glb({'NOCOL_lamp': {('colour', (1.0, 0.97, 0.9, 1)): (points, list(range(36)))}}, look)
    for position, colour, _, reach in chosen[:MAX_LAMPS]:
        add('Lamp', bulb, position, collision=False, light={
            'color': [round(c, 3) for c in colour], 'size': 0.25, 'radius': round(min(max(reach, 4), 12), 2),
            'offset': [0.0, 0.0, -0.1]})
    triangles = sum(len(i) // 3 for _, i in building.values())
    require(triangles <= MAX_TRIANGLES, 'Too many triangles')
    model = {'format': 'sare-world-layout', 'version': 2, 'next_id': len(nodes) + 2,
             'nodes': [{'id': 1, 'name': args.name, 'model': True}] + nodes}
    about = {'format': 'sare-interior', 'version': 1, 'id': ident, 'name': args.name, 'author': args.author,
             'licence': args.licence, 'model': f'models/{ident}.model.json',
             'size': [round(b - a, 2) for a, b in zip(low, high)], 'triangles': triangles,
             'doors': len(doors), 'furniture': len(furniture), 'lamps': min(len(chosen), MAX_LAMPS)}
    with zipfile.ZipFile(args.out, 'x', zipfile.ZIP_DEFLATED) as archive:
        archive.writestr('interior.json', json.dumps(about, indent=2, ensure_ascii=False))
        archive.writestr(about['model'], json.dumps(model, indent=2, ensure_ascii=False))
        for relative, data in files.items():
            archive.writestr(relative, data)
    return about, look, missing, len(solid)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', type=Path, help='the unpacked FiveM resource')
    parser.add_argument('--out', type=Path, required=True, help='the new ZIP')
    parser.add_argument('--name', help='the name players see')
    parser.add_argument('--author', default='', help='who made it')
    parser.add_argument('--licence', default='', help='what the maker allows')
    parser.add_argument('--own', action='append', default=[], metavar='PATTERN',
                        help='pictures that the maker made, such as "t_myshop_*"; repeat for more')
    parser.add_argument('--mlo', help='which YTYP, when there are more')
    parser.add_argument('--no-furniture', action='store_true',
                        help="leave GTA V's props out instead of putting SARE's own furniture there")
    parser.add_argument('--ground', type=float, help='height of the ground floor in the MLO (0)')
    args = parser.parse_args()
    args.name = args.name or args.source.resolve().name
    try:
        with tempfile.TemporaryDirectory() as work:
            about, look, missing, solid = build(args, Path(work))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Not made: {error}\n')

    def some(counter):
        return ', '.join(f'{name} ({count})' for name, count in counter.most_common(12)) or 'none'
    print(f"{args.out}: {about['triangles']:,} triangles, {solid:,} for collision, "
          f"{about['doors']} doors, {about['lamps']} lamps, {' x '.join(map(str, about['size']))} m")
    print('Kept pictures:', some(look.kept))
    print("SARE's own surface instead of:", some(look.plain))
    print('Left out:', some(look.left_out))
    print(f"SARE's own furniture instead of GTA V's props: {about['furniture']}")
    print(f'Props that are not in the folder, left out: {sum(missing.values())}')


if __name__ == '__main__':
    main()
