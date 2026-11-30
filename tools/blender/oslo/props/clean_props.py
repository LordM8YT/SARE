"""Clean Meshy models into small, game-ready SARE props.

Every prop goes through the same Blender pass before it may be placed in the
Oslo map:

1. Import the raw Meshy GLB, join it into one mesh and merge loose vertices.
2. Scale it to its real height (``PROPS`` below), stand it on the ground with
   the origin at the bottom centre, facing north (Blender +Y).
3. Decimate to at most ``LOD0`` triangles (5 000 by default).
4. Shrink the colour texture to 512 x 512 PNG and drop every other map
   (normal, roughness, metallic): SARE uses only the base colour.
5. Make two lower levels of detail: ``LOD1`` (about a third) and ``LOD2``
   (a few hundred triangles) for far away and for mass scattering.
6. Add simple collision: a ``COL_`` box or trunk cylinder, and name the
   detailed mesh ``NOCOL_`` so players collide with the cheap shape only.
   Small decoration (bushes) gets no collision at all.

Output per prop, in ``tools/blender/oslo/props/models/``:
``<name>.glb`` with the nodes ``<name>_LOD0``, ``<name>_LOD1``,
``<name>_LOD2`` (all ``NOCOL_``) and ``COL_<name>`` (if solid), sharing one
512 px texture. ``props.json`` lists sizes and triangle counts.

Run::

    pip install bpy==5.1.2
    python3 tools/blender/oslo/props/clean_props.py RAW_DIR [--only NAME ...]

``RAW_DIR`` holds one folder per prop with the Meshy GLB inside, as written by
``meshy download --output-dir RAW_DIR/<name>``.
"""
import json
import math
import os
import sys

import bpy
import bmesh
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'models')

TEXTURE = 512
LOD0 = 5000

# name: (height in metres, collision, LOD1 tris, LOD2 tris)
# collision: 'box' = bounding box, 'trunk' = thin cylinder at the base,
#            'none' = walk through it.
PROPS = {
    # Trees: decimating leaf cards tears them apart, so LOD1 stays close to
    # LOD0 and LOD2 is a simple crown-and-trunk shape (see tree_proxy).
    'tree_birch':    (11.0, 'trunk', 4000, 150),
    'tree_spruce':   (14.0, 'trunk', 4000, 150),
    'tree_linden':   (12.0, 'trunk', 4000, 150),
    'lamp_classic':  (4.5,  'trunk', 800, 150),
    'lamp_modern':   (8.0,  'trunk', 800, 150),
    'bench_park':    (0.9,  'box', 800, 150),
    'bus_shelter':   (2.7,  'box', 1500, 300),
    'fuel_pump':     (2.0,  'box', 1000, 200),
    'trash_bin':     (1.0,  'box', 500, 100),
    'traffic_light': (4.0,  'trunk', 800, 150),
    'post_box':      (1.3,  'box', 500, 100),
    'kiosk':         (3.0,  'box', 1000, 200),
    'bike_rack':     (1.1,  'box', 1200, 250),
    'planter':       (1.0,  'box', 600, 120),
    'bush':          (1.4,  'none', 600, 80),
    'boulder':       (1.8,  'box', 600, 120),
    'facade_bygard': (17.0, 'box', 1600, 300),
    'villa_wood':    (8.5,  'box', 1500, 300),
    'boathouse_red': (5.0,  'box', 1000, 200),
    'ev_charger':    (1.6,  'box', 500, 100),
}


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def find_glb(folder):
    for root, _, files in os.walk(folder):
        for f in sorted(files):
            if f.lower().endswith('.glb'):
                return os.path.join(root, f)
    return None


def import_joined(path):
    bpy.ops.import_scene.gltf(filepath=path)
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    if not meshes:
        raise RuntimeError(f'{path}: no mesh')
    bpy.ops.object.select_all(action='DESELECT')
    for o in meshes:
        o.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    # Bake parent transforms (glTF import adds a Y-up root) into the mesh.
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for o in list(bpy.context.scene.objects):
        if o is not obj:
            bpy.data.objects.remove(o, do_unlink=True)
    return obj


def tris(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


def merge_and_triangulate(obj):
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()


def fit(obj, height):
    """Scale to height, bottom centre at the origin."""
    pts = [v.co for v in obj.data.vertices]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    s = height / max(hi.z - lo.z, 1e-6)
    centre = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    for v in obj.data.vertices:
        v.co = (v.co - centre) * s
    obj.data.update()
    return (hi - lo) * s


def decimate(obj, target):
    """Collapse edges until the mesh has at most `target` triangles, or as
    close as the mesh allows (loose leaf cards stop collapsing; welding them
    together tears the model apart, so that is not done)."""
    for _ in range(4):
        n = tris(obj)
        if n <= target:
            return
        mod = obj.modifiers.new('Decimate', 'DECIMATE')
        mod.decimate_type = 'COLLAPSE'
        mod.ratio = max(target / n, 0.01)
        mod.use_collapse_triangulate = True
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.modifier_apply(modifier=mod.name)
        if tris(obj) > n * 0.95:
            break
    if tris(obj) > target:
        print(f'  {obj.name}: {tris(obj)} triangles, wanted {target}')


def face_colours(obj, image):
    """sRGB texture colour under the centre of every face."""
    import numpy as np
    if image is None:
        return np.full((len(obj.data.polygons), 3), 0.5, np.float32)
    w, h = image.size
    px = np.array(image.pixels[:], np.float32).reshape(h, w, 4)
    uv = obj.data.uv_layers.active.data
    out = []
    for f in obj.data.polygons:
        u = sum(uv[i].uv.x for i in f.loop_indices) / len(f.loop_indices)
        v = sum(uv[i].uv.y for i in f.loop_indices) / len(f.loop_indices)
        out.append(px[int(v % 1 * (h - 1)), int(u % 1 * (w - 1)), :3])
    return np.array(out)


def linear(c):
    """Mean sRGB colour as a linear RGBA colour attribute value."""
    import numpy as np
    m = np.mean(c, axis=0) if len(c) else np.array([0.5, 0.5, 0.5])
    return (*[float(((x + 0.055) / 1.055) ** 2.4 if x > 0.04045 else x / 12.92) for x in m], 1.0)


def tree_proxy(obj, name, image, target):
    """Far LOD for trees and bushes: a solid crown (the convex hull of the
    leaves, simplified) on a six-sided trunk, coloured from the texture.
    Decimating leaf cards instead leaves a few floating triangles."""
    cols = face_colours(obj, image)
    green = (cols[:, 1] > cols[:, 0] * 1.05) & (cols[:, 1] > cols[:, 2] * 1.05)
    polys = obj.data.polygons
    leaves = [f for f in polys if green[f.index]] or list(polys)
    trunk = [f for f in polys if not green[f.index]]
    crown_col = linear(cols[green] if green.any() else cols)
    trunk_col = linear(cols[~green])
    # the trunk reaches up to where the crown starts
    split = 0.0 if name.startswith('NOCOL_bush') else min(f.center.z for f in leaves) + 0.5
    bm = bmesh.new()
    verts = [bm.verts.new(obj.data.vertices[i].co) for f in leaves for i in f.vertices]
    bmesh.ops.remove_doubles(bm, verts=verts, dist=0.01)
    hull = bmesh.ops.convex_hull(bm, input=bm.verts)
    for g in hull['geom_interior'] + hull['geom_unused']:
        if isinstance(g, bmesh.types.BMVert) and g.is_valid:
            bm.verts.remove(g)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    crown = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(crown)
    decimate(crown, max(target - 12, 24))
    n_crown = len(crown.data.polygons)
    if split > 0:
        r = max(0.12, min(obj.dimensions.x, obj.dimensions.y) * 0.035)
        bm = bmesh.new()
        bm.from_mesh(crown.data)
        bmesh.ops.create_cone(bm, cap_ends=False, segments=6, radius1=r, radius2=r * 0.7,
                              depth=split * 1.2, matrix=__import__('mathutils').Matrix.Translation((0, 0, split * 0.6)))
        bm.to_mesh(crown.data)
        bm.free()
    attr = crown.data.color_attributes.new('Color', 'FLOAT_COLOR', 'CORNER')
    for poly in crown.data.polygons:
        col = crown_col if poly.index < n_crown else trunk_col
        for li in poly.loop_indices:
            attr.data[li].color = col
    crown.data.color_attributes.active_color = attr
    mat = bpy.data.materials.new(f'{name}_plain')
    crown.data.materials.append(mat)
    merge_and_triangulate(crown)
    return crown


def copy_lod(obj, name, target):
    new = obj.copy()
    new.data = obj.data.copy()
    new.name = new.data.name = name
    bpy.context.scene.collection.objects.link(new)
    decimate(new, target)
    return new


def simplify_material(obj, name):
    """One material per prop: base colour texture at TEXTURE px, nothing else."""
    image = None
    for slot in obj.material_slots:
        mat = slot.material
        if not mat or not mat.use_nodes:
            continue
        for node in mat.node_tree.nodes:
            if node.type == 'BSDF_PRINCIPLED':
                link = node.inputs['Base Color'].links
                if link and link[0].from_node.type == 'TEX_IMAGE':
                    image = link[0].from_node.image
                    break
        if image:
            break
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes['Principled BSDF']
    bsdf.inputs['Roughness'].default_value = 0.9
    if image is not None:
        image.scale(TEXTURE, TEXTURE)
        image.name = name
        image.file_format = 'PNG'
        tex = mat.node_tree.nodes.new('ShaderNodeTexImage')
        tex.image = image
        mat.node_tree.links.new(tex.outputs['Color'], bsdf.inputs['Base Color'])
    obj.data.materials.clear()
    obj.data.materials.append(mat)
    for p in obj.data.polygons:
        p.material_index = 0
    return image is not None


def collision(name, kind, size):
    if kind == 'none':
        return None
    if kind == 'trunk':
        r = max(0.12, min(size.x, size.y) * 0.04)
        bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=r, depth=min(size.z, 3.0),
                                            location=(0, 0, min(size.z, 3.0) / 2))
    else:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, size.z / 2))
        o = bpy.context.active_object
        o.scale = (size.x, size.y, size.z)
        bpy.ops.object.transform_apply(scale=True)
    o = bpy.context.active_object
    o.name = o.data.name = f'COL_{name}'
    o.data.materials.clear()
    return o


def clean(name, src):
    height, col, lod1, lod2 = PROPS[name]
    reset()
    obj = import_joined(src)
    raw = tris(obj)
    merge_and_triangulate(obj)
    size = fit(obj, height)
    obj.name = obj.data.name = f'NOCOL_{name}_LOD0'
    textured = simplify_material(obj, name)
    image = obj.data.materials[0].node_tree.nodes.get('Image Texture')
    image = image.image if image else None
    decimate(obj, LOD0)
    l1 = copy_lod(obj, f'NOCOL_{name}_LOD1', lod1)
    if name.startswith('tree_') or name == 'bush':
        l2 = tree_proxy(obj, f'NOCOL_{name}_LOD2', image, lod2)
    else:
        l2 = copy_lod(obj, f'NOCOL_{name}_LOD2', lod2)
    c = collision(name, col, size)
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, f'{name}.glb')
    bpy.ops.export_scene.gltf(filepath=path, export_format='GLB', export_yup=True,
                              export_apply=True, export_normals=True, export_vertex_color='ACTIVE', export_texcoords=True,
                              export_cameras=False, export_lights=False, export_extras=False,
                              export_image_format='AUTO', export_materials='EXPORT')
    info = {
        'height': round(size.z, 2), 'width': round(size.x, 2), 'depth': round(size.y, 2),
        'raw_tris': raw, 'lod0': tris(obj), 'lod1': tris(l1), 'lod2': tris(l2),
        'collision': col, 'texture': TEXTURE if textured else None,
        'bytes': os.path.getsize(path),
    }
    print(name, info, flush=True)
    return info


def main():
    argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
    raw_dir = argv[0]
    only = argv[argv.index('--only') + 1:] if '--only' in argv else None
    manifest_path = os.path.join(OUT, 'props.json')
    manifest = {}
    if os.path.exists(manifest_path):
        with open(manifest_path) as f:
            manifest = json.load(f)
    for name in PROPS:
        if only and name not in only:
            continue
        src = find_glb(os.path.join(raw_dir, name))
        if not src:
            print(name, 'missing, skipped')
            continue
        manifest[name] = clean(name, src)
    os.makedirs(OUT, exist_ok=True)
    with open(manifest_path, 'w') as f:
        json.dump(manifest, f, indent=1, sort_keys=True)


if __name__ == '__main__':
    main()
