#!/usr/bin/env python3
"""Make SARE's furniture in Blender: shapes, wear and dirt, baked into three pictures.

    pip install bpy pillow numpy
    python tools/furniture/make.py                 # everything
    python tools/furniture/make.py toilet bin      # only these

Every function under PIECES builds one thing in metres, standing on the floor
with its middle at 0, 0 and its front towards -Y. The result is
models/<name>.glb: one mesh (NOCOL_), one box around it to bump into (COL_,
only for things you cannot step over), and one picture each for colour,
roughness with metal, and small bumps.
"""
import math
from pathlib import Path
import sys

import bpy

from slim import slim

OUT = Path(__file__).with_name('models')
PIECES = {}
MADE = {}       # Material name: (material, colour, roughness, metal), as node sockets.


# --- Materials -----------------------------------------------------------------

def linear(colour):
    """The colour as light, a little greyer and darker: SARE's sun makes clean paint look like toys."""
    light = [(int(colour[i:i + 2], 16) / 255) ** 2.2 for i in (1, 3, 5)]
    grey = sum(light) / 3
    return [(v * 0.84 + grey * 0.16) * 0.80 for v in light] + [1]


def material(colour, rough=0.5, metal=0.0, wear=0.0, grime=0.35, rust=0.0, scratch=0.0, bump=0.0,
             fine=420, patch=6, stretch=(1, 1, 1), uneven=0.10, bare='#8d8a84', weave=0.0):
    """A surface that has been used: worn to `bare` on its edges, dirty in its corners.

    wear, grime, rust, scratch: how much, 0 to 1. bump and fine: how rough it
    feels and how small the bumps are. patch, stretch, uneven: the size, shape
    and strength of the stains in its colour. weave: threads, as in cloth.
    """
    name = f'm{len(MADE)}'
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    geometry = nodes.new('ShaderNodeNewGeometry')
    place = geometry.outputs['Position']

    def put(value, socket):
        if hasattr(value, 'links'):
            links.new(value, socket)
        else:
            socket.default_value = value

    def sums(operation, a, b=0.0, clamp=False):
        node = nodes.new('ShaderNodeMath')
        node.operation, node.use_clamp = operation, clamp
        put(a, node.inputs[0])
        put(b, node.inputs[1])
        return node.outputs[0]

    def noise(size, detail=8, at=None):
        node = nodes.new('ShaderNodeTexNoise')
        node.inputs['Scale'].default_value = size
        node.inputs['Detail'].default_value = detail
        node.inputs['Roughness'].default_value = 0.6
        links.new(at or place, node.inputs['Vector'])
        return node.outputs[0]

    def mapped(scale, turn=(0, 0, 0)):
        node = nodes.new('ShaderNodeMapping')
        node.inputs['Scale'].default_value = scale
        node.inputs['Rotation'].default_value = turn
        links.new(place, node.inputs[0])
        return node.outputs[0]

    def between(value, low, high):
        return sums('MULTIPLY', sums('SUBTRACT', value, low), 1 / (high - low), True)

    def mixed(share, a, b):
        node = nodes.new('ShaderNodeMix')
        node.data_type = 'RGBA'
        put(share, node.inputs[0])
        put(a, node.inputs[6])
        put(b, node.inputs[7])
        return node.outputs[2]

    def scaled(colour, by):
        node = nodes.new('ShaderNodeVectorMath')
        node.operation = 'SCALE'
        put(colour, node.inputs[0])
        put(by, node.inputs['Scale'])
        return node.outputs[0]

    corner = nodes.new('ShaderNodeAmbientOcclusion')
    corner.samples = 16
    corner.inputs['Distance'].default_value = 0.25
    big, small = noise(patch, at=mapped(stretch)), noise(patch * 9)
    # An edge is where a rounded normal leaves the flat one.
    rounded = nodes.new('ShaderNodeBevel')
    rounded.samples = 8
    rounded.inputs[0].default_value = 0.007
    dot = nodes.new('ShaderNodeVectorMath')
    dot.operation = 'DOT_PRODUCT'
    links.new(geometry.outputs['True Normal'], dot.inputs[0])
    links.new(rounded.outputs[0], dot.inputs[1])
    edge = between(sums('SUBTRACT', 1.0, dot.outputs['Value']), 0.004, 0.09)
    worn = 0.0
    if wear:
        worn = between(sums('MULTIPLY', edge, noise(26, 6)), 0.62 - 0.34 * wear, 0.70 - 0.34 * wear)
    if scratch:
        lines = 0.0
        for turn, scale in ((0.35, (3, 3, 140)), (-1.1, (150, 4, 4)), (0.9, (4, 120, 6))):
            line = noise(1.0, 3, mapped(scale, (turn, turn * 0.7, turn * 0.4)))
            lines = sums('MAXIMUM', lines, between(line, 0.72 - 0.05 * scratch, 0.76 - 0.05 * scratch))
        worn = sums('MAXIMUM', worn, sums('MULTIPLY', lines, sums('MULTIPLY', between(noise(5), 0.45, 0.62), 0.55)))
    split = nodes.new('ShaderNodeSeparateXYZ')
    links.new(place, split.inputs[0])
    height = split.outputs[2]
    look = scaled(linear(colour)[:3], sums('ADD', 1 - uneven / 2, sums('MULTIPLY', big, uneven)))
    look = mixed(worn, look, linear(bare))
    rusty = 0.0
    if rust:
        spots = between(sums('MULTIPLY', edge, noise(11, 7)), 0.42 - 0.1 * rust, 0.50 - 0.1 * rust)
        rusty = sums('MULTIPLY', spots, sums('SUBTRACT', 1.0, between(height, 0.05, 0.9)))
        look = mixed(rusty, look, linear('#5a3420'))
    # Dirt collects in corners and near the floor.
    corners = between(sums('SUBTRACT', 1.0, corner.outputs['AO']), 0.10, 0.85)
    low = sums('MULTIPLY', sums('SUBTRACT', 1.0, between(height, 0.0, 0.35)), 0.45)
    stains = between(sums('ADD', sums('MULTIPLY', big, 0.6), sums('MULTIPLY', small, 0.4)), 0.30, 0.68)
    dirty = sums('MULTIPLY', sums('MULTIPLY', sums('ADD', corners, low), stains), grime, True)
    look = mixed(dirty, look, linear('#3a332a'))
    # A little shadow, so creases read in soft light.
    look = scaled(look, sums('ADD', sums('MULTIPLY', corner.outputs['AO'], 0.55), 0.45))

    dull = sums('ADD', rough - 0.10, sums('MULTIPLY', small, 0.20))
    dull = sums('ADD', dull, sums('ADD', sums('MULTIPLY', dirty, 0.45), sums('MULTIPLY', rusty, 0.4)), True)
    if (wear or scratch) and not metal:
        dull = sums('ADD', sums('MULTIPLY', dull, sums('SUBTRACT', 1.0, worn)), sums('MULTIPLY', worn, 0.38))
    shows = 0.9 if bare == '#8d8a84' else 0.0      # Only bare metal shines like metal.
    steel = sums('MULTIPLY', sums('MAXIMUM', metal, sums('MULTIPLY', worn, shows)),
                 sums('SUBTRACT', 1.0, sums('MAXIMUM', dirty, rusty)), True)

    height = sums('SUBTRACT', sums('MULTIPLY', noise(fine, 3), bump), sums('MULTIPLY', worn, 0.5))
    if weave:
        for axis in range(3):
            thread = sums('ABSOLUTE', sums('SINE', sums('MULTIPLY', split.outputs[axis], 1600.0)))
            height = sums('ADD', height, sums('MULTIPLY', thread, weave))
    lumps = nodes.new('ShaderNodeBump')
    lumps.inputs['Distance'].default_value = 0.0006
    lumps.inputs['Strength'].default_value = 0.6
    links.new(height, lumps.inputs['Height'])
    links.new(rounded.outputs[0], lumps.inputs['Normal'])
    links.new(lumps.outputs[0], nodes['Principled BSDF'].inputs['Normal'])
    MADE[name] = (m, look, dull, steel)
    return m


# --- Shapes --------------------------------------------------------------------

def finish(m, bevel, steps=1):
    obj = bpy.context.object
    obj.data.materials.append(m)
    if bevel:
        modifier = obj.modifiers.new('bevel', 'BEVEL')
        modifier.width, modifier.segments = bevel, steps
        modifier.limit_method, modifier.angle_limit = 'ANGLE', math.radians(40)
    return obj


def box(m, at, size, bevel=0.003, steps=1, turn=(0, 0, 0)):
    bpy.ops.mesh.primitive_cube_add(size=1, location=at, rotation=[math.radians(a) for a in turn])
    bpy.context.object.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False)
    return finish(m, bevel, steps)


AXES = {'x': (0, 90, 0), 'y': (90, 0, 0), 'z': (0, 0, 0)}


def cylinder(m, at, radius, length, axis='z', bevel=0.002, sides=16, turn=None, top=None):
    turn = [math.radians(a) for a in turn or AXES[axis]]
    bpy.ops.mesh.primitive_cone_add(radius1=radius, radius2=radius if top is None else top, depth=length,
                                    location=at, rotation=turn, vertices=sides)
    return finish(m, bevel)


def ring(m, at, radius, thick, axis='y', sides=32, round_=8):
    bpy.ops.mesh.primitive_torus_add(location=at, rotation=[math.radians(a) for a in AXES[axis]], major_radius=radius,
                                     minor_radius=thick, major_segments=sides, minor_segments=round_)
    return finish(m, 0)


def ball(m, at, size, sides=20):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=sides, ring_count=sides // 2, radius=1, location=at)
    bpy.context.object.scale = size
    bpy.ops.object.transform_apply(location=False, rotation=False)
    return finish(m, 0)


def tube(m, points, radius, sides=8, smooth=0.03):
    """A bent pipe through `points`."""
    curve = bpy.data.curves.new('tube', 'CURVE')
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = '3D', radius, max(0, sides // 4 - 1)
    curve.use_fill_caps = True
    line = []
    for i, p in enumerate(points):
        if 0 < i < len(points) - 1 and smooth:
            for other in (points[i - 1], points[i + 1]):
                away = math.dist(p, other)
                step = min(smooth, away / 2) / away
                line.append([a + (b - a) * step for a, b in zip(p, other)])
        else:
            line.append(p)
    spline = curve.splines.new('POLY')
    spline.points.add(len(line) - 1)
    for point, p in zip(spline.points, line):
        point.co = (*p, 1)
    obj = bpy.data.objects.new('tube', curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(m)
    return obj


def turned_shape(m, outline, sides=32, at=(0, 0, 0), squash=1.0):
    """A shape turned on a lathe: outline is [(radius, height)]."""
    points, faces = [], []
    for radius, height in outline:
        for i in range(sides):
            a = math.tau * i / sides
            points.append((at[0] + math.cos(a) * radius, at[1] + math.sin(a) * radius * squash, at[2] + height))
    for row in range(len(outline) - 1):
        for i in range(sides):
            j = (i + 1) % sides
            faces.append((row * sides + i, row * sides + j, (row + 1) * sides + j, (row + 1) * sides + i))
    mesh = bpy.data.meshes.new('turned')
    mesh.from_pydata(points, [], faces)
    obj = bpy.data.objects.new('turned', mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(m)
    return obj


# --- Baking --------------------------------------------------------------------

def bake(name, pixels, solid):
    scene = bpy.context.scene
    meshes = [o for o in scene.objects if o.type in {'MESH', 'CURVE'}]
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.convert(target='MESH')
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = 'NOCOL_' + name
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(35))
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='SELECT')
    bpy.ops.uv.smart_project(angle_limit=math.radians(60), island_margin=4 / pixels)
    bpy.ops.object.mode_set(mode='OBJECT')
    used = [MADE[slot.material.name] for slot in obj.material_slots]
    # The floor it stands on keeps its underside dark.
    bpy.ops.mesh.primitive_plane_add(size=6)
    floor = bpy.context.object
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    pictures = {}
    for kind in ('colour', 'rough', 'normal'):
        size = pixels // 2 if kind == 'rough' else pixels
        image = pictures[kind] = bpy.data.images.new(f'{name}-{kind}', size, size)
        if kind != 'colour':
            image.colorspace_settings.name = 'Non-Color'
        for m, look, dull, steel in used:
            nodes, links = m.node_tree.nodes, m.node_tree.links
            target = nodes.new('ShaderNodeTexImage')
            target.image = image
            nodes.active = target
            result = nodes['Principled BSDF'].outputs[0]
            if kind != 'normal':
                light = nodes.new('ShaderNodeEmission')
                if kind == 'rough':
                    join = nodes.new('ShaderNodeCombineXYZ')
                    links.new(dull, join.inputs[1])
                    links.new(steel, join.inputs[2])
                    look = join.outputs[0]
                links.new(look, light.inputs[0])
                result = light.outputs[0]
            links.new(result, next(n for n in nodes if n.type == 'OUTPUT_MATERIAL').inputs[0])
        scene.cycles.samples = 32 if kind == 'colour' else 8
        bpy.ops.object.bake(type='NORMAL' if kind == 'normal' else 'EMIT', margin=6)
        image.pack()
    bpy.data.objects.remove(floor)
    dress(obj, name, pictures)
    if solid:
        low, high = ([f(v.co[i] for v in obj.data.vertices) for i in range(3)] for f in (min, max))
        bpy.ops.mesh.primitive_cube_add(size=1, location=[(a + b) / 2 for a, b in zip(low, high)])
        bpy.context.object.scale = [b - a for a, b in zip(low, high)]
        bpy.context.object.name = 'COL_' + name
        obj.select_set(True)
    OUT.mkdir(exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(OUT / f'{name}.glb'), use_selection=True, export_image_format='AUTO')
    slim(OUT / f'{name}.glb')
    size = ' x '.join(f'{v:.2f}' for v in obj.dimensions)
    print(f'MADE {name}: {sum(len(p.vertices) - 2 for p in obj.data.polygons)} triangles, {size} m')


def dress(obj, name, pictures):
    """One material with the baked pictures, wired as glTF wants them."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nodes, links = m.node_tree.nodes, m.node_tree.links
    shader, image = nodes['Principled BSDF'], {}
    for kind, picture in pictures.items():
        image[kind] = nodes.new('ShaderNodeTexImage')
        image[kind].image = picture
    links.new(image['colour'].outputs[0], shader.inputs['Base Color'])
    split = nodes.new('ShaderNodeSeparateColor')
    links.new(image['rough'].outputs[0], split.inputs[0])
    links.new(split.outputs[1], shader.inputs['Roughness'])
    links.new(split.outputs[2], shader.inputs['Metallic'])
    bumps = nodes.new('ShaderNodeNormalMap')
    links.new(image['normal'].outputs[0], bumps.inputs['Color'])
    links.new(bumps.outputs[0], shader.inputs['Normal'])
    obj.data.materials.clear()
    obj.data.materials.append(m)


def piece(pixels=512, solid=True):
    def keep(function):
        PIECES[function.__name__.strip('_').replace('_', '-')] = (function, pixels, solid)
        return function
    return keep


# --- The furniture -------------------------------------------------------------

def painted(colour, **more):
    """Sheet steel with paint on it."""
    return material(colour, **{'rough': 0.42, 'wear': 0.55, 'scratch': 0.6, 'bump': 0.5, 'grime': 0.55, 'rust': 0.5, **more})


def chrome():
    return material('#c4c7ca', rough=0.2, metal=1.0, grime=0.35)


def plastic(colour, **more):
    return material(colour, **{'rough': 0.45, 'wear': 0.3, 'bare': '#6b6b68', 'bump': 0.25, 'fine': 900, 'grime': 0.4, **more})


def drawers(count, height):
    wide, deep = 0.46, 0.62
    body, front = painted('#7d8478'), painted('#868d80')
    dark, shiny = material('#1c1d1d', rough=0.7), material('#b9bbbd', rough=0.28, metal=1.0, grime=0.4)
    paper = material('#d8cfb4', rough=0.9, grime=0.2)
    box(dark, (0, 0, 0.03), (wide - 0.04, deep - 0.05, 0.06), 0)
    box(dark, (0, 0.012, height / 2 + 0.02), (wide - 0.03, deep - 0.03, height - 0.08), 0)
    box(body, (0, 0.02, height - 0.012), (wide, deep - 0.02, 0.024), 0.005, 2)
    for side in (-1, 1):
        box(body, (side * (wide / 2 - 0.008), 0.02, height / 2 + 0.02), (0.016, deep - 0.02, height - 0.05))
    box(body, (0, deep / 2 - 0.004, height / 2 + 0.02), (wide - 0.01, 0.008, height - 0.05), 0.002)
    box(body, (0, -deep / 2 + 0.03, 0.055), (wide - 0.02, 0.03, 0.05))
    each = (height - 0.115) / count
    for k in range(count):
        z, y = 0.085 + each * (k + 0.5), -deep / 2 + 0.012
        box(front, (0, y, z), (wide - 0.044, 0.024, each - 0.012), 0.006, 2)
        y -= 0.012
        box(dark, (0, y - 0.0005, z + 0.055), (0.13, 0.003, 0.034), 0)
        box(shiny, (0, y - 0.012, z + 0.066), (0.14, 0.024, 0.008))
        box(shiny, (0, y - 0.022, z + 0.056), (0.14, 0.005, 0.024), 0.002)
        box(shiny, (0, y - 0.002, z - 0.005), (0.092, 0.005, 0.042), 0.0015)
        box(paper, (0, y - 0.0035, z - 0.005), (0.078, 0.005, 0.030), 0)
    cylinder(shiny, (wide / 2 - 0.05, -deep / 2 - 0.004, height - 0.065), 0.010, 0.012, 'y')


@piece(1024)
def filing_cabinet():
    drawers(4, 1.32)


@piece()
def filing_cabinet_low():
    drawers(2, 0.74)


@piece(1024)
def filing_cabinet_tall():
    drawers(6, 1.88)


@piece(1024)
def washing_machine():
    wide, deep, high = 0.70, 0.72, 1.12
    y = -deep / 2
    body = material('#a9adb0', rough=0.36, metal=1.0, stretch=(1, 1, 40), patch=14, uneven=0.18, scratch=0.7, grime=0.45)
    side = painted('#6f787e', grime=0.6, rust=0.6)
    dark, rubber = material('#17191b', rough=0.6), material('#121314', rough=0.8)
    shiny, glass = chrome(), material('#0b1216', rough=0.12, uneven=0.3, grime=0.12)
    panel, white = material('#18202a', rough=0.35, wear=0.2, scratch=0.4), plastic('#d9dad6')
    red, green = plastic('#a82a1e', rough=0.35), plastic('#2f8f58', rough=0.35)
    screen = material('#5fae94', rough=0.2, grime=0.05)
    box(dark, (0, 0.01, 0.035), (wide - 0.06, deep - 0.08, 0.07), 0)
    box(side, (0, 0.012, high / 2 + 0.03), (wide, deep - 0.024, high - 0.06), 0.008, 2)
    box(body, (0, y + 0.010, 0.46), (wide - 0.012, 0.02, 0.76), 0.006, 2)
    box(body, (0, y + 0.010, 0.10), (wide - 0.012, 0.02, 0.055), 0.004)
    box(body, (0, y + 0.020, high - 0.13), (wide - 0.004, 0.06, 0.21), 0.012, 2)
    box(panel, (0, y - 0.0115, high - 0.13), (wide - 0.06, 0.004, 0.155), 0.0015)
    box(body, (0, 0.01, high - 0.004), (wide + 0.006, deep - 0.02, 0.016), 0.005)
    z, r = 0.48, 0.235
    cylinder(shiny, (0, y - 0.004, z), r + 0.022, 0.030, 'y', 0.008, 40)
    cylinder(rubber, (0, y - 0.012, z), r - 0.028, 0.030, 'y', 0.004, 40)
    ring(shiny, (0, y - 0.030, z), r - 0.004, 0.021, sides=40)
    ball(glass, (0, y - 0.022, z), (r - 0.030, 0.045, r - 0.030), 28)
    box(shiny, (r + 0.028, y - 0.030, z), (0.050, 0.030, 0.13), 0.008, 2)
    box(dark, (r + 0.030, y - 0.046, z), (0.022, 0.006, 0.085), 0.002)
    for s in (-1, 1):
        box(shiny, (-r - 0.022, y - 0.022, z + s * 0.07), (0.045, 0.024, 0.05), 0.006)
    cylinder(shiny, (-r - 0.040, y - 0.030, z), 0.011, 0.20, sides=12)
    z = high - 0.13
    box(body, (-0.225, y - 0.018, z), (0.17, 0.016, 0.12), 0.005, 2)
    box(dark, (-0.225, y - 0.0265, z - 0.035), (0.08, 0.004, 0.022), 0.001)
    cylinder(shiny, (0.02, y - 0.018, z), 0.050, 0.016, 'y', 0.004, 28)
    cylinder(white, (0.02, y - 0.036, z), 0.036, 0.032, 'y', 0.006, 28)
    box(red, (0.02, y - 0.0535, z + 0.020), (0.005, 0.003, 0.022), 0)
    for k in range(9):
        a = math.radians(-130 + k * 32.5)
        box(white, (0.02 + math.sin(a) * 0.061, y - 0.0145, z + math.cos(a) * 0.061), (0.004, 0.002, 0.011), 0,
            turn=(0, math.degrees(a), 0))
    box(dark, (0.20, y - 0.015, z + 0.033), (0.15, 0.006, 0.052), 0.002)
    box(screen, (0.20, y - 0.0185, z + 0.033), (0.13, 0.002, 0.034), 0)
    for i, m in enumerate((green, white, white, red)):
        cylinder(m, (0.145 + i * 0.037, y - 0.017, z - 0.030), 0.0115, 0.012, 'y', 0.002, 12)
    box(white, (0, y - 0.0015, 0.165), (0.20, 0.003, 0.03), 0)
    for s in (-1, 1):
        for q in (-1, 1):
            cylinder(shiny, (s * (wide / 2 - 0.035), y - 0.001, 0.46 + q * 0.345), 0.007, 0.006, 'y', 0, 8)
            cylinder(dark, (s * (wide / 2 - 0.06), q * (deep / 2 - 0.08), 0.012), 0.028, 0.024, bevel=0, sides=10)


@piece(1024)
def vending_machine():
    wide, deep, high = 0.98, 0.82, 1.86
    y = -deep / 2
    red, dark = painted('#a01f1b', rust=0.2), material('#15171a', rough=0.55, scratch=0.4)
    inside, shelf = material('#c9ccc8', rough=0.6, grime=0.3), chrome()
    steel = material('#8f9396', rough=0.38, metal=1.0, grime=0.5)
    white, screen = plastic('#e4e2da'), material('#7fc9a6', rough=0.2, grime=0.05)
    box(dark, (0, 0, 0.05), (wide - 0.08, deep - 0.08, 0.10), 0)
    # A frame round the window, so the goods stand inside it.
    x0, x1, z0, z1 = -wide / 2 + 0.07, wide / 2 - 0.27, 0.62, high - 0.27
    box(red, (0, 0.14, high / 2 + 0.05), (wide, deep - 0.28, high - 0.10), 0.02, 2)
    box(red, ((-wide / 2 + x0) / 2, y + 0.15, high / 2 + 0.05), (x0 + wide / 2, 0.30, high - 0.10), 0.01, 2)
    box(red, ((wide / 2 + x1) / 2, y + 0.15, high / 2 + 0.05), (wide / 2 - x1, 0.30, high - 0.10), 0.01, 2)
    box(red, ((x0 + x1) / 2, y + 0.15, (z1 + high) / 2), (x1 - x0, 0.30, high - z1), 0.004)
    box(red, ((x0 + x1) / 2, y + 0.15, (0.10 + z0) / 2), (x1 - x0, 0.30, z0 - 0.10), 0.004)
    middle, width = (x0 + x1) / 2, x1 - x0
    box(inside, (middle, y + 0.29, (z0 + z1) / 2), (width, 0.02, z1 - z0), 0)
    drinks = [plastic(c, rough=0.25, wear=0, grime=0.1) for c in ('#1f7f78', '#d8a02a', '#244e96', '#b8432c', '#5b8f36')]
    cap, label = plastic('#e9e6de', wear=0), material('#efeadb', rough=0.6, grime=0.05)
    rows = 5
    for row in range(rows):
        z = z0 + 0.02 + (z1 - z0) * row / rows
        box(shelf, (middle, y + 0.17, z), (width, 0.22, 0.012), 0)
        box(white, (middle, y + 0.062, z - 0.004), (width, 0.006, 0.030), 0)
        for k in range(7):
            x = x0 + width * (k + 0.5) / 7
            m = drinks[(row + (k + row) // 2) % len(drinks)]
            cylinder(m, (x, y + 0.13, z + 0.071), 0.032, 0.13, bevel=0.006, sides=12)
            cylinder(label, (x, y + 0.13, z + 0.070), 0.0327, 0.045, bevel=0, sides=12)
            cylinder(cap, (x, y + 0.13, z + 0.142), 0.014, 0.018, bevel=0, sides=8)
    for x, w in ((x0 - 0.006, 0.024), (x1 + 0.006, 0.024)):
        box(steel, (x, y - 0.003, (z0 + z1) / 2), (w, 0.022, z1 - z0 + 0.036), 0.004)
    for z in (z0 - 0.006, z1 + 0.006):
        box(steel, (middle, y - 0.003, z), (width, 0.022, 0.024), 0.004)
    box(dark, (middle, y - 0.004, 0.36), (width - 0.10, 0.02, 0.20), 0.008, 2)
    box(steel, (middle, y - 0.016, 0.37), (width - 0.16, 0.012, 0.14), 0.004)
    side = (wide / 2 + x1) / 2 + 0.012
    box(dark, (side, y - 0.004, 1.30), (0.17, 0.016, 0.42), 0.006)
    box(screen, (side, y - 0.013, 1.44), (0.12, 0.004, 0.045), 0)
    for r in range(4):
        for c in range(3):
            box(white, (side + (c - 1) * 0.038, y - 0.014, 1.365 - r * 0.034), (0.026, 0.008, 0.022), 0.002)
    box(steel, (side, y - 0.014, 1.165), (0.10, 0.012, 0.035), 0.003)
    box(dark, (side, y - 0.021, 1.165), (0.055, 0.004, 0.007), 0)
    box(steel, (side, y - 0.012, 0.92), (0.10, 0.014, 0.10), 0.005)
    box(dark, (side, y - 0.020, 0.915), (0.07, 0.004, 0.06), 0)
    box(white, (middle, y - 0.004, high - 0.13), (width - 0.02, 0.014, 0.16), 0.006, 2)
    for k, tall in enumerate((0.05, 0.08, 0.10, 0.08, 0.05)):       # A row of bubbles, no words.
        cylinder(drinks[k], (middle + (k - 2) * 0.105, y - 0.012, high - 0.13), tall / 2, 0.008, 'y', 0.002, 20)


def waiting(colour, bare):
    frame, dark = chrome(), plastic('#1c1d1f', rough=0.7)
    seat = material(colour, rough=0.42, wear=0.35, bare=bare, bump=0.6, fine=700, grime=0.5)
    for s in (-1, 1):
        x = s * 0.225
        tube(frame, [(x, -0.24, 0.02), (x, -0.24, 0.43), (x, 0.17, 0.43), (x, 0.27, 0.86)], 0.0125, 8, 0.05)
        tube(frame, [(x, 0.10, 0.43), (x, 0.24, 0.02)], 0.0125, 8, 0)
        for y in (-0.24, 0.24):
            cylinder(dark, (x, y, 0.012), 0.018, 0.024, sides=10)
    tube(frame, [(-0.225, 0.20, 0.14), (0.225, 0.20, 0.14)], 0.009, 8, 0)
    tube(frame, [(-0.225, -0.24, 0.30), (0.225, -0.24, 0.30)], 0.009, 8, 0)
    box(dark, (0, -0.04, 0.445), (0.43, 0.42, 0.012), 0.004)
    box(seat, (0, -0.04, 0.476), (0.45, 0.45, 0.055), 0.024, 4)
    box(seat, (0, 0.225, 0.725), (0.45, 0.050, 0.27), 0.022, 4, (-13, 0, 0))


@piece()
def waiting_chair():
    waiting('#5a1f1d', '#8c7a62')


@piece()
def waiting_chair_blue():
    waiting('#24405f', '#7f8c98')


@piece()
def waiting_chair_teal():
    waiting('#1f6b66', '#8fa39c')


@piece()
def desk():
    wood = material('#7a5434', rough=0.45, wear=0.5, bare='#b08d63', stretch=(1.2, 18, 18), patch=5, uneven=0.55, grime=0.4, scratch=0.5)
    steel, dark = painted('#4b5054', rust=0.2), material('#1b1c1d', rough=0.7)
    box(wood, (0, 0, 0.735), (1.5, 0.75, 0.03), 0.004, 2)
    for x in (-0.53, 0.53):
        box(steel, (x, 0.02, 0.37), (0.40, 0.66, 0.70), 0.005)
        for k, (z, h) in enumerate(((0.60, 0.20), (0.39, 0.20), (0.165, 0.23))):
            box(steel, (x, -0.316, z), (0.376, 0.020, h - 0.012), 0.004, 2)
            box(dark, (x, -0.329, z + h / 2 - 0.045), (0.12, 0.010, 0.014), 0.002)
    box(steel, (0, 0.28, 0.45), (0.68, 0.016, 0.54), 0)


@piece()
def table():
    wood = material('#8d6b45', rough=0.4, wear=0.5, bare='#c2a274', stretch=(1.2, 18, 18), patch=5, uneven=0.5, grime=0.5, scratch=0.6)
    legs = painted('#2d2f31', rust=0.3)
    box(wood, (0, 0, 0.735), (1.4, 0.8, 0.03), 0.006, 2)
    for x in (-0.64, 0.64):
        for y in (-0.34, 0.34):
            box(legs, (x, y, 0.36), (0.04, 0.04, 0.72))
        box(legs, (x, 0, 0.695), (0.03, 0.64, 0.05))
    for y in (-0.34, 0.34):
        box(legs, (0, y, 0.695), (1.24, 0.03, 0.05))


def cardboard(**more):
    return material('#a57f53', rough=0.85, wear=0.4, bare='#c9ab80', uneven=0.22, bump=0.4, fine=260, grime=0.35, **more)


@piece()
def cardboard_box():
    card, tape = cardboard(stretch=(1, 1, 30)), material('#b79a66', rough=0.25, grime=0.2)
    box(card, (0, 0, 0.148), (0.46, 0.36, 0.296), 0.004)
    for s in (-1, 1):
        box(card, (0, s * 0.0905, 0.299), (0.458, 0.178, 0.005), 0.001, turn=(s * -0.8, 0, 0))
        box(tape, (s * 0.2305, 0, 0.255), (0.002, 0.05, 0.09), 0)
    box(tape, (0, 0, 0.3035), (0.462, 0.05, 0.002), 0)
    box(material('#e6e2d6', rough=0.8, grime=0.2), (0.11, -0.1805, 0.19), (0.13, 0.002, 0.08), 0)


@piece()
def shelves():
    steel = painted('#5b6468')
    card, tape = cardboard(), material('#b79a66', rough=0.25)
    bins = [plastic(c) for c in ('#27507d', '#8f2f23', '#3a3d40')]
    for x in (-0.58, 0.58):
        for y in (-0.19, 0.19):
            box(steel, (x, y, 0.95), (0.035, 0.035, 1.90), 0.003)
        box(steel, (x, 0, 1.70), (0.006, 0.36, 0.03), 0)
    for k in range(4):
        z = 0.12 + k * 0.56
        box(steel, (0, 0, z), (1.18, 0.40, 0.03), 0.004)
    for x, z, w, h, m in ((-0.36, 0.135, 0.40, 0.30, card), (0.08, 0.135, 0.38, 0.36, card), (-0.32, 0.695, 0.44, 0.26, card),
                          (0.38, 0.135, 0.18, 0.24, bins[2]), (0.12, 0.695, 0.30, 0.20, bins[0]), (0.43, 0.695, 0.26, 0.20, bins[1]),
                          (-0.38, 1.255, 0.32, 0.22, bins[0]), (0.22, 1.255, 0.52, 0.30, card)):
        box(m, (x, -0.01, z + h / 2), (w - 0.02, 0.33, h), 0.004)
        if m is card:
            box(tape, (x, -0.01, z + h + 0.0005), (w - 0.018, 0.05, 0.002), 0)
        else:
            box(m, (x, -0.01, z + h), (w, 0.35, 0.02), 0.004)


@piece()
def shelves_empty():
    steel = painted('#5b6468')
    for x in (-0.58, 0.58):
        for y in (-0.19, 0.19):
            box(steel, (x, y, 0.94), (0.035, 0.035, 1.88), 0.003)
        for z in (0.5, 1.4):
            box(steel, (x, 0, z), (0.006, 0.36, 0.03), 0)
    for z in (0.065, 0.945, 1.835):
        box(steel, (0, 0, z), (1.18, 0.40, 0.03), 0.004)


@piece()
def toilet():
    china, seat = material('#dcdad2', rough=0.14, grime=0.55, uneven=0.05), plastic('#e7e5dd', rough=0.3)
    # The bowl leans towards the front.
    turned_shape(china, [(0.0, 0.0), (0.115, 0.0), (0.12, 0.02), (0.10, 0.10), (0.105, 0.18), (0.15, 0.28), (0.182, 0.36),
                         (0.187, 0.385), (0.178, 0.395), (0.145, 0.39), (0.12, 0.33), (0.07, 0.24), (0.0, 0.22)],
                 32, (0, -0.12, 0), 1.28)
    box(china, (0, 0.13, 0.19), (0.20, 0.26, 0.38), 0.03, 3)
    ring_ = turned_shape(seat, [(0.130, 0.402), (0.135, 0.418), (0.165, 0.422), (0.190, 0.414), (0.190, 0.400), (0.130, 0.402)],
                         32, (0, -0.12, 0), 1.28)
    ring_.name = 'seat'
    box(seat, (0, 0.105, 0.60), (0.37, 0.022, 0.40), 0.010, 3, (-8, 0, 0))
    box(china, (0, 0.235, 0.58), (0.42, 0.17, 0.36), 0.022, 3)
    box(china, (0, 0.232, 0.775), (0.44, 0.19, 0.035), 0.012, 2)
    cylinder(chrome(), (0, 0.232, 0.796), 0.022, 0.012, sides=16)


@piece()
def bin():
    m, bag = plastic('#34383b', scratch=0.5), material('#101112', rough=0.3, bump=0.8, fine=60)
    turned_shape(m, [(0.0, 0.0), (0.135, 0.0), (0.14, 0.01), (0.175, 0.50), (0.185, 0.505), (0.185, 0.525), (0.172, 0.525),
                     (0.165, 0.49), (0.13, 0.04), (0.0, 0.035)], 24)
    turned_shape(bag, [(0.168, 0.50), (0.170, 0.531), (0.190, 0.531), (0.192, 0.47), (0.189, 0.44)], 24)


@piece()
def mop_bucket():
    m, dark, steel = plastic('#c79a1c', scratch=0.5, grime=0.7), plastic('#1f2022', rough=0.7), chrome()
    turned_shape(m, [(0.0, 0.07), (0.15, 0.07), (0.16, 0.08), (0.20, 0.38), (0.212, 0.385), (0.212, 0.40), (0.196, 0.40),
                     (0.15, 0.10), (0.0, 0.095)], 24, squash=0.75)
    turned_shape(material('#5b5a50', rough=0.1, grime=0.6), [(0.0, 0.25), (0.176, 0.25)], 24, squash=0.75)
    box(m, (0.09, 0, 0.44), (0.17, 0.24, 0.14), 0.012, 2)
    box(dark, (0.09, 0, 0.512), (0.13, 0.20, 0.006), 0)
    tube(steel, [(0.0, -0.155, 0.38), (-0.10, -0.155, 0.62), (-0.10, 0.155, 0.62), (0.0, 0.155, 0.38)], 0.006, 8, 0.04)
    for x in (-0.12, 0.12):
        for y in (-0.09, 0.09):
            cylinder(dark, (x, y, 0.03), 0.03, 0.022, 'x', 0.003, 12)
            box(steel, (x, y, 0.062), (0.03, 0.02, 0.03), 0)
    tube(material('#a8875a', rough=0.6, wear=0.3, bare='#c9ab80'), [(-0.05, 0.02, 0.27), (-0.12, 0.10, 1.35)], 0.012, 8, 0)


@piece()
def laundry_basket():
    m = plastic('#cfd6d8', grime=0.5)
    cloths = [material(c, rough=0.95, weave=0.5, uneven=0.3, grime=0.15) for c in ('#7b3b34', '#33506e', '#cdc6b2')]
    wide, deep, high = 0.58, 0.40, 0.28
    box(m, (0, 0, 0.015), (wide - 0.08, deep - 0.08, 0.02), 0.006, 2)
    for z, t in ((0.09, 0.020), (0.17, 0.020), (high - 0.012, 0.034)):
        grow = 0.08 * (1 - z / high)
        for s in (-1, 1):
            box(m, (0, s * (deep - grow) / 2, z), (wide - grow, 0.012, t), 0.003)
            box(m, (s * (wide - grow) / 2, 0, z), (0.012, deep - grow, t), 0.003)
    for k in range(10):
        x = (k - 4.5) * 0.054
        for s in (-1, 1):
            tube(m, [(x * 0.86, s * (deep - 0.08) / 2, 0.02), (x, s * deep / 2, high)], 0.006, 4, 0)
    for k in range(7):
        y = (k - 3) * 0.052
        for s in (-1, 1):
            tube(m, [(s * (wide - 0.08) / 2, y * 0.86, 0.02), (s * wide / 2, y, high)], 0.006, 4, 0)
    for i, (x, y, z, r) in enumerate(((-0.13, 0.02, 0.20, 0.17), (0.13, -0.02, 0.21, 0.16), (0.02, 0.05, 0.25, 0.13), (0.0, -0.08, 0.17, 0.15))):
        ball(cloths[i % 3], (x, y, z), (r, r * 0.8, 0.10), 14)
        lumps = bpy.context.object.modifiers.new('folds', 'DISPLACE')
        lumps.texture = bpy.data.textures.new('folds', 'CLOUDS')
        lumps.texture.noise_scale, lumps.strength = 0.07, 0.07


@piece()
def crate():
    m = plastic('#2c5a86', grime=0.6, scratch=0.6)
    wide, deep, high = 0.60, 0.40, 0.30
    box(m, (0, 0, 0.012), (wide - 0.01, deep - 0.01, 0.016), 0.003)
    for s in (-1, 1):
        for z, h in ((0.03, 0.05), (0.14, 0.03), (high - 0.03, 0.06)):
            box(m, (0, s * (deep / 2 - 0.008), z), (wide, 0.014, h), 0.003)
            box(m, (s * (wide / 2 - 0.008), 0, z), (0.014, deep, h), 0.003)
        for k in range(7):
            box(m, ((k - 3) * 0.097, s * (deep / 2 - 0.008), high / 2), (0.016, 0.012, high - 0.02), 0)
        for k in range(5):
            box(m, (s * (wide / 2 - 0.008), (k - 2) * 0.094, high / 2), (0.012, 0.016, high - 0.02), 0)


@piece()
def plant():
    import random
    rand = random.Random(4)
    pot, soil = material('#93502f', rough=0.8, wear=0.4, bare='#b5764f', grime=0.6, bump=0.4, fine=120), material('#2a1e14', rough=1.0, bump=1.0, fine=90)
    leaf, stem = [material(c, rough=0.35, uneven=0.4, grime=0.15) for c in ('#2f5a28', '#3f6f2e')], material('#4b4a2a', rough=0.8)
    turned_shape(pot, [(0.0, 0.0), (0.11, 0.0), (0.15, 0.24), (0.165, 0.245), (0.165, 0.285), (0.145, 0.285), (0.14, 0.25)], 24)
    turned_shape(soil, [(0.0, 0.262), (0.142, 0.255)], 24)
    for k in range(46):
        a, up = k * 2.399 + rand.uniform(-0.2, 0.2), 0.35 + 0.62 * k / 46
        out = 0.10 + 0.17 * math.sin(math.pi * min(1, (k + 9) / 55)) * rand.uniform(0.8, 1.2)
        base = (math.cos(a) * 0.02, math.sin(a) * 0.02, 0.25)
        tip = (math.cos(a) * out, math.sin(a) * out, up)
        tube(stem, [base, tip], 0.004, 4, 0)
        # A leaf folded along its middle.
        long, wide = rand.uniform(0.18, 0.26), rand.uniform(0.06, 0.085)
        droop = rand.uniform(0.15, 0.5)
        rows = []
        for j in range(5):
            t = j / 4
            r, w = out + long * t * math.cos(droop * t * 1.6), wide * math.sin(math.pi * min(1, t * 0.86 + 0.14)) * (1 - 0.3 * t)
            z = up + long * t * (0.45 - droop * t * 1.3)
            c, s = math.cos(a), math.sin(a)
            rows.append([(c * r - s * side * w, s * r + c * side * w, z + abs(side) * w * 0.35) for side in (-1, 0, 1)])
        points = [p for row in rows for p in row]
        faces = [(j * 3 + i, j * 3 + i + 1, j * 3 + i + 4, j * 3 + i + 3) for j in range(4) for i in range(2)]
        mesh = bpy.data.meshes.new('leaf')
        mesh.from_pydata(points, [], faces)
        obj = bpy.data.objects.new('leaf', mesh)
        bpy.context.collection.objects.link(obj)
        obj.data.materials.append(leaf[k % 2])


@piece(solid=False)
def monitor():
    dark, glass = plastic('#1d1f21', rough=0.5), material('#07090b', rough=0.08, grime=0.15)
    box(dark, (0, 0, 0.009), (0.24, 0.18, 0.018), 0.006, 2)
    box(dark, (0, 0.045, 0.12), (0.06, 0.025, 0.22), 0.006, 2)
    box(dark, (0, 0.0, 0.29), (0.54, 0.035, 0.33), 0.008, 2)
    box(glass, (0, -0.0185, 0.297), (0.51, 0.003, 0.288), 0)
    box(plastic('#3fae5a', wear=0), (0.24, -0.019, 0.138), (0.008, 0.003, 0.004), 0)


@piece(solid=False)
def keyboard():
    dark, keys = plastic('#222426'), plastic('#36393c', wear=0.5, bare='#6d6f70')
    box(dark, (0, 0, 0.010), (0.45, 0.155, 0.018), 0.005, 2, (4, 0, 0))
    for row in range(5):
        y = 0.052 - row * 0.026
        for k in range(17):
            if row == 4 and 3 < k < 9:
                continue
            box(keys, ((k - 8) * 0.0252, y, 0.0225 + y * 0.07), (0.0215, 0.022, 0.009), 0)
    box(keys, (-0.05, -0.052, 0.0190), (0.123, 0.022, 0.009), 0)


@piece(solid=False)
def computer():
    case, dark = plastic('#26282b', rough=0.4, scratch=0.5), material('#0d0e10', rough=0.5)
    box(case, (0, 0, 0.215), (0.19, 0.43, 0.42), 0.008, 2)
    for k in range(9):
        box(dark, (0, -0.2155, 0.06 + k * 0.016), (0.15, 0.003, 0.007), 0)
    for z in (0.375, 0.33):
        box(dark, (0, -0.216, z), (0.15, 0.004, 0.036), 0.002)
    cylinder(chrome(), (0.055, -0.216, 0.285), 0.010, 0.006, 'y', 0.001, 16)


@piece(256, solid=False)
def telephone():
    m, keys = plastic('#25272a', rough=0.35), plastic('#c9c8c0')
    box(m, (0, 0, 0.028), (0.18, 0.21, 0.045), 0.010, 2, (7, 0, 0))
    box(m, (-0.058, 0, 0.070), (0.045, 0.20, 0.022), 0.010, 2, (7, 0, 0))
    for y in (-0.075, 0.075):
        box(m, (-0.058, y, 0.058 + y * 0.12), (0.052, 0.055, 0.030), 0.010, 2)
    box(material('#7f9d87', rough=0.2), (0.035, 0.065, 0.0605), (0.085, 0.030, 0.003), 0, turn=(7, 0, 0))
    for r in range(4):
        for c in range(3):
            y = 0.022 - r * 0.026
            box(keys, (0.009 + c * 0.026, y, 0.0515 + y * 0.123), (0.019, 0.017, 0.007), 0.002, turn=(7, 0, 0))


@piece(256, solid=False)
def binders():
    colours, paper = ('#1d3a63', '#6e1f1d', '#23252a', '#2d5b45'), material('#e2ddcd', rough=0.9)
    for k, c in enumerate(colours):
        x = (k - 1.5) * 0.068
        cover = material(c, rough=0.5, wear=0.5, bare='#b9b3a2', bump=0.4, fine=500)
        box(cover, (x, 0, 0.158), (0.064, 0.28, 0.315), 0.003)
        box(paper, (x, 0.005, 0.3165), (0.052, 0.262, 0.003), 0)
        box(paper, (x, -0.1405, 0.20), (0.044, 0.002, 0.11), 0)
        cylinder(chrome(), (x, -0.141, 0.075), 0.012, 0.003, 'y', 0, 12)


@piece(256, solid=False)
def papers():
    paper, folder = material('#ddd8c8', rough=0.9, uneven=0.06, grime=0.2), cardboard()
    box(folder, (0, 0, 0.004), (0.24, 0.32, 0.006), 0.001)
    for k, turn in enumerate((2, -5, 8)):
        box(paper, (0.004 * k, -0.006 * k, 0.0105 + k * 0.0055), (0.21, 0.297, 0.005), 0, turn=(0, 0, turn))


@piece(256, solid=False)
def washing_powder():
    card, print_, white = material('#1f5f9c', rough=0.4, wear=0.5, bare='#d9d3c4', grime=0.3), material('#e0b22c', rough=0.4), material('#eceae2', rough=0.45)
    box(card, (0, 0, 0.135), (0.20, 0.075, 0.27), 0.002)
    cylinder(white, (0, -0.0377, 0.16), 0.066, 0.002, 'y', 0, 24)
    cylinder(print_, (0, -0.0390, 0.16), 0.048, 0.002, 'y', 0, 24)
    for k in range(3):
        cylinder(white, (-0.02 + k * 0.022, -0.0402, 0.15 + k * 0.012), 0.008 + k * 0.003, 0.002, 'y', 0, 14)
    box(white, (0, -0.0380, 0.045), (0.17, 0.002, 0.030), 0)


@piece(256, solid=False)
def bottle():
    m, cap = plastic('#d8dcd8', rough=0.3, grime=0.3), plastic('#a8322a')
    box(m, (0, 0, 0.10), (0.11, 0.065, 0.20), 0.016, 3)
    box(material('#2f7f56', rough=0.4), (0, -0.0330, 0.09), (0.085, 0.002, 0.095), 0)
    box(material('#e9e6da', rough=0.4), (0, -0.0343, 0.105), (0.065, 0.002, 0.022), 0)
    cylinder(m, (0, 0, 0.212), 0.022, 0.03, sides=16)
    cylinder(cap, (0, 0, 0.240), 0.025, 0.036, bevel=0.003, sides=16)


@piece(256, solid=False)
def camera():
    """A security camera: its middle is where it hangs on the wall."""
    white, dark = plastic('#d2d2cb'), material('#0a0b0d', rough=0.1)
    box(white, (0, -0.01, 0), (0.08, 0.02, 0.10), 0.004, 2)
    tube(white, [(0, -0.01, 0), (0, -0.09, 0), (0, -0.13, 0.045)], 0.012, 8, 0.02)
    box(white, (0, -0.17, 0.075), (0.075, 0.20, 0.065), 0.010, 2, (12, 0, 0))
    box(white, (0, -0.175, 0.112), (0.090, 0.23, 0.006), 0.002, turn=(12, 0, 0))
    cylinder(dark, (0, -0.270, 0.055), 0.026, 0.012, bevel=0.002, sides=20, turn=(102, 0, 0))


@piece(256, solid=False)
def desk_lamp():
    m, warm = painted('#26382f', rust=0), material('#f2e6c4', rough=0.5, grime=0)
    cylinder(m, (0, 0, 0.012), 0.085, 0.024, bevel=0.006, sides=24)
    tube(m, [(0, 0.04, 0.02), (0, 0.10, 0.24), (0, -0.05, 0.42)], 0.008, 8, 0.02)
    turned_shape(m, [(0.02, 0.05), (0.035, 0.045), (0.085, -0.05), (0.082, -0.05), (0.033, 0.035), (0.0, 0.035)], 24, (0, -0.09, 0.40))
    ball(warm, (0, -0.09, 0.385), (0.028, 0.028, 0.034), 12)


@piece(256, solid=False)
def fire_extinguisher():
    red, dark, steel = painted('#a81b17', rust=0.1), plastic('#16171a', rough=0.5), chrome()
    turned_shape(red, [(0.0, 0.0), (0.070, 0.0), (0.075, 0.012), (0.075, 0.38), (0.055, 0.425), (0.025, 0.44), (0.022, 0.46), (0.0, 0.46)], 24)
    turned_shape(material('#e4e1d6', rough=0.4), [(0.0757, 0.16), (0.0757, 0.29)], 24)
    cylinder(steel, (0, 0, 0.475), 0.020, 0.04, sides=14)
    box(dark, (0, -0.045, 0.515), (0.022, 0.15, 0.012), 0.003, turn=(-8, 0, 0))
    box(dark, (0, -0.040, 0.488), (0.022, 0.12, 0.010), 0.003, turn=(6, 0, 0))
    tube(dark, [(0, 0.02, 0.475), (0.05, 0.08, 0.46), (0.085, 0.03, 0.30), (0.088, 0.0, 0.14)], 0.010, 8, 0.05)


def main():
    names = sys.argv[1:] or list(PIECES)
    for name in names:
        if name not in PIECES:
            sys.exit(f'{name} is not one of: {", ".join(PIECES)}')
    for name in names:
        build, pixels, solid = PIECES[name]
        bpy.ops.wm.read_factory_settings(use_empty=True)
        MADE.clear()
        scene = bpy.context.scene
        scene.render.engine, scene.cycles.device = 'CYCLES', 'CPU'
        scene.world = bpy.data.worlds.new('world')
        build()
        bake(name, pixels, solid)


if __name__ == '__main__':
    main()
