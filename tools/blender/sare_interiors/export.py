"""Checks an interior and writes the ZIP SARE Studio imports:

    interior.json                       name, author, licence, size
    models/<id>.model.json              the model with its doors and lamps
    assets/interiors/<id>/*.glb         the room, and each door and lamp

It is laid out like a world folder, so unpacking it into one works too.
The format is described in docs/blender-interiors.md."""
import json
import math
import os
import tempfile
import unicodedata
import zipfile

import bpy
from mathutils import Matrix, Vector

from . import geometry

FORMAT = 'sare-interior'
VERSION = 1
# Above these an interior gets heavy on weak PCs.
MANY_TRIANGLES = 60_000
MANY_LAMPS = 16
BIG_TEXTURE = 2048
# SARE Studio refuses more than this.
MAX_TRIANGLES = 1_000_000
# "Automatic" collision is exact up to this many triangles, then a box.
EXACT_TRIANGLES = 300


def slug(text):
    plain = text.translate(str.maketrans({'ø': 'o', 'Ø': 'O', 'æ': 'ae', 'Æ': 'AE'}))
    plain = unicodedata.normalize('NFKD', plain).encode('ascii', 'ignore').decode().lower()
    return '-'.join(''.join(c if c.isalnum() else ' ' for c in plain).split())


def interior_id(info):
    """Author and name, so two sellers' interiors never share an id."""
    return slug(f'{info.author} {info.name}')[:48].strip('-') or 'interior'


def exported(context):
    """The meshes that go into the interior: everything visible."""
    return [o for o in context.scene.objects if o.type == 'MESH' and o.visible_get()]


def triangles(mesh):
    return sum(len(p.vertices) - 2 for p in mesh.polygons)


def base_color_images(material):
    """The image SARE can show for a material, and whether its colour comes
    from something SARE cannot read (procedural nodes)."""
    if not material or not material.node_tree:
        return [], False
    shader = next((n for n in material.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not shader:
        return [], True
    links = shader.inputs['Base Color'].links
    if not links:
        return [], False
    images = [n.image for n in material.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image]
    return images, not images


def check(context, cuts_of):
    """(errors, warnings) as plain sentences. Errors stop the export."""
    errors, warnings = [], []
    info = context.scene.sare
    objects = exported(context)
    rooms = [o for o in objects if o.sare.kind == 'ROOM']
    openings = [o for o in objects if o.sare.kind in {'DOOR', 'WINDOW'}]
    if not objects:
        errors.append('There is nothing to export: add a room first')
    if not info.name.strip():
        errors.append('Give the interior a name')
    if not info.author.strip():
        warnings.append('"Made by" is empty, so buyers cannot see who made it')
    for opening in openings:
        if not any(cuts_of(room, [opening]) for room in rooms):
            warnings.append(f'{opening.name} is not in a wall, so it has no opening')
    for obj in objects:
        if obj.sare.kind in {'ROOM', 'DOOR', 'WINDOW'} and \
                any(abs(v - 1) > 0.001 for v in obj.matrix_world.to_scale()):
            warnings.append(f'{obj.name} is scaled: change its Width, Depth and Height instead')
    total = 0
    depsgraph = context.evaluated_depsgraph_get()
    for obj in objects:
        count = triangles(obj.evaluated_get(depsgraph).data)
        total += count
        if count == 0:
            warnings.append(f'{obj.name} is empty')
    if total > MAX_TRIANGLES:
        errors.append(f'{total:,} triangles is too many (at most {MAX_TRIANGLES:,})')
    elif total > MANY_TRIANGLES:
        warnings.append(f'{total:,} triangles is heavy for weak PCs: try to stay under '
                        f'{MANY_TRIANGLES:,} (Decimate helps)')
    lamps = sum(o.sare.kind == 'LAMP' for o in objects)
    if lamps > MANY_LAMPS:
        warnings.append(f'{lamps} lamps: try to stay under {MANY_LAMPS}')
    seen = set()
    for material in {s.material for o in objects for s in o.material_slots if s.material}:
        images, unreadable = base_color_images(material)
        if unreadable:
            warnings.append(f'Material {material.name} has colours made by nodes, which SARE '
                            'cannot show: bake them to an image texture')
        for image in images:
            if image.name in seen:
                continue
            seen.add(image.name)
            if not image.has_data and not image.packed_file and \
                    not os.path.exists(bpy.path.abspath(image.filepath)):
                errors.append(f'The picture {image.name} is missing')
            elif max(image.size) > BIG_TEXTURE:
                warnings.append(f'The picture {image.name} is {image.size[0]} x {image.size[1]}: '
                                f'{BIG_TEXTURE} or less is enough')
    return errors, sorted(warnings)


class Pngs:
    """While this is open every picture is written as PNG, the only picture
    format SARE reads: others are swapped for a PNG copy."""

    def __enter__(self):
        self.swapped, self.copies = [], {}
        try:
            self.swap()
        except BaseException:
            self.__exit__()
            raise
        return self

    def swap(self):
        for material in bpy.data.materials:
            for node in material.node_tree.nodes if material.node_tree else ():
                image = node.image if node.type == 'TEX_IMAGE' else None
                if not image or image.file_format == 'PNG' or not image.size[0]:
                    continue
                if image not in self.copies:
                    if len(image.pixels) != 4 * image.size[0] * image.size[1]:
                        raise ValueError(f'{image.name}: save this picture as PNG first')
                    copy = bpy.data.images.new(image.name, *image.size, alpha=True)
                    self.copies[image] = copy
                    copy.colorspace_settings.name = image.colorspace_settings.name
                    pixels = [0.0] * len(image.pixels)
                    image.pixels.foreach_get(pixels)
                    copy.pixels.foreach_set(pixels)
                    copy.file_format = 'PNG'
                    copy.pack()
                self.swapped.append((node, image))
                node.image = self.copies[image]

    def __exit__(self, *_):
        for node, image in self.swapped:
            node.image = image
        for copy in self.copies.values():
            bpy.data.images.remove(copy)


def glb(context, parts):
    """The bytes of a .glb with `parts`: [(name, mesh)]. Uses up the meshes."""
    made = []
    selected, active = context.selected_objects, context.view_layer.objects.active
    for obj in selected:
        obj.select_set(False)
    try:
        for name, mesh in parts:
            mesh.name = name
            obj = bpy.data.objects.new(name, mesh)
            context.scene.collection.objects.link(obj)
            obj.select_set(True)
            made.append(obj)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, 'part.glb')
            bpy.ops.export_scene.gltf(
                filepath=path, export_format='GLB', use_selection=True, export_yup=True,
                export_animations=False, export_skins=False, export_morph=False,
                export_tangents=False, export_extras=False)
            with open(path, 'rb') as file:
                return file.read()
    finally:
        for obj in made:
            bpy.data.meshes.remove(obj.data)
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = active


def baked(obj, depsgraph, matrix):
    """A copy of the object's mesh with its modifiers, moved by `matrix`."""
    mesh = bpy.data.meshes.new_from_object(obj.evaluated_get(depsgraph), depsgraph=depsgraph)
    mesh.transform(matrix)
    if matrix.determinant() < 0:
        mesh.flip_normals()
    return mesh


def bounds(points):
    return ([min(p[i] for p in points) for i in range(3)],
            [max(p[i] for p in points) for i in range(3)])


def box_mesh(low, high, matrix):
    mesh = bpy.data.meshes.new('COL_box')
    quads = geometry.box(low, high)
    points = [p for q in quads for p in q.points]
    mesh.from_pydata(points, [], [range(i, i + 4) for i in range(0, len(points), 4)])
    mesh.transform(matrix)
    return mesh


def still_parts(obj, depsgraph, matrix):
    """The drawn and solid meshes of a room, a window or a model."""
    mesh = baked(obj, depsgraph, matrix)
    name = slug(obj.name) or 'model'
    if obj.name.upper().startswith(('COL_', 'NOCOL_')):
        # Named by hand the way SARE worlds are.
        return [(obj.name, mesh)]
    collision = obj.sare.collision
    if obj.sare.kind == 'ROOM':
        collision = 'EXACT'
    elif obj.sare.kind == 'WINDOW':
        collision = 'BOX'  # SARE lets players through glass otherwise.
    elif collision == 'AUTO':
        collision = 'EXACT' if triangles(mesh) <= EXACT_TRIANGLES else 'BOX'
    if collision == 'EXACT':
        return [('SOLID_' + name, mesh)]
    parts = [('NOCOL_' + name, mesh)]
    corners = [v.co for v in obj.evaluated_get(depsgraph).data.vertices]
    if collision == 'BOX' and corners:
        parts.append(('COL_' + name, box_mesh(*bounds(corners), matrix)))
    return parts


def tidy(values, digits=4):
    # + 0.0 turns -0.0 into 0.0.
    return [round(v, digits) + 0.0 for v in values]


def write(context, path):
    """Write the interior to the ZIP `path`; returns its interior.json."""
    info = context.scene.sare
    ident = interior_id(info)
    folder = f'assets/interiors/{ident}'
    depsgraph = context.evaluated_depsgraph_get()
    objects = [o for o in exported(context) if triangles(o.evaluated_get(depsgraph).data)]
    rooms = [o for o in objects if o.sare.kind == 'ROOM']

    # The pivot: the middle of the floor plan, on the ground.
    low, high = bounds([o.matrix_world @ Vector(c) for o in rooms or objects for c in o.bound_box])
    pivot = Matrix.Translation((-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2]))

    files, nodes = {}, []
    total = sum(triangles(o.evaluated_get(depsgraph).data) for o in objects)

    def add_file(name, data):
        # Doors that look the same share one file.
        for known, other in files.items():
            if other == data:
                return known
        number, relative = 1, f'{folder}/{name}.glb'
        while relative in files:
            number += 1
            relative = f'{folder}/{name}-{number}.glb'
        files[relative] = data
        return relative

    def add_node(name, relative, position, turn, **extra):
        nodes.append({'id': len(nodes) + 2, 'name': name, 'parent': 1,
                      'asset': f'self:{relative}',
                      'transform': {'position': tidy(position), 'rotation': tidy(turn),
                                    'scale': [1.0, 1.0, 1.0]}, **extra})

    with Pngs():
        still = [part for o in objects if o.sare.kind not in {'DOOR', 'LAMP'}
                 for part in still_parts(o, depsgraph, pivot @ o.matrix_world)]
        if still:
            add_node('Building', add_file('building', glb(context, still)), (0, 0, 0), (0, 0, 0))
        for obj in objects:
            kind = obj.sare.kind
            if kind not in {'DOOR', 'LAMP'}:
                continue
            position, rotation, scale = (pivot @ obj.matrix_world).decompose()
            size = Matrix.Diagonal((*scale, 1))
            turn = [math.degrees(a) for a in rotation.to_euler('XYZ')]
            if kind == 'DOOR':
                data = glb(context, [('SOLID_door', baked(obj, depsgraph, size))])
                add_node(obj.name, add_file('door', data), position, turn, gameplay={
                    'kind': 'interact',
                    'size': tidy([obj.sare.width + 1.0, 3.0, obj.sare.height + 0.2]),
                    'prompt': obj.sare.prompt,
                    # No node named: the door itself.
                    'actions': [{'do': 'toggle'}],
                })
            else:
                # SARE paints the light at the object's own height, so the
                # lamp's object stands on the floor with the lamp above it.
                height = max(0.0, position.z - floor_under(obj, rooms, pivot))
                lifted = Matrix.Translation((0, 0, height)) @ rotation.to_matrix().to_4x4() @ size
                data = glb(context, [('NOCOL_lamp', baked(obj, depsgraph, lifted))])
                add_node(obj.name, add_file('lamp', data), (position.x, position.y, position.z - height),
                         (0, 0, 0), collision=False, light={
                             'color': tidy(c * obj.sare.strength for c in obj.sare.color),
                             'size': 0.25,
                             'radius': round(obj.sare.radius, 3),
                             'offset': tidy([0, 0, max(0.1, height - 0.15)])})

    model = {'format': 'sare-world-layout', 'version': 2, 'next_id': len(nodes) + 2,
             'nodes': [{'id': 1, 'name': info.name.strip(), 'model': True}] + nodes}
    about = {'format': FORMAT, 'version': VERSION, 'id': ident, 'name': info.name.strip(),
             'author': info.author.strip(), 'licence': info.licence.strip(),
             'model': f'models/{ident}.model.json',
             'size': tidy([high[i] - low[i] for i in range(3)], 2), 'triangles': total,
             'doors': sum(o.sare.kind == 'DOOR' for o in objects),
             'lamps': sum(o.sare.kind == 'LAMP' for o in objects)}
    partial = path + '.part'
    try:
        with zipfile.ZipFile(partial, 'w', zipfile.ZIP_DEFLATED) as archive:
            archive.writestr('interior.json', json.dumps(about, indent=2, ensure_ascii=False))
            archive.writestr(about['model'], json.dumps(model, indent=2, ensure_ascii=False))
            for relative, data in files.items():
                archive.writestr(relative, data)
        os.replace(partial, path)
    finally:
        if os.path.exists(partial):
            os.remove(partial)
    return about


def floor_under(lamp, rooms, pivot):
    """The height of the floor of the room the lamp hangs in."""
    parent = lamp.parent
    room = parent if parent in rooms else (rooms[0] if rooms else None)
    return (pivot @ room.matrix_world).translation.z if room else 0.0
