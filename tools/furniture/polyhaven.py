#!/usr/bin/env python3
"""Fetch models from Poly Haven (CC0) into models/, light enough for a game.

    pip install bpy pillow numpy
    python tools/furniture/polyhaven.py                  # everything in PIECES
    python tools/furniture/polyhaven.py wall-clock       # only this one

Each becomes one mesh with at most TRIANGLES triangles, with its middle at 0, 0
and its foot on the floor, and a box to bump into when it is big (see make.py).
"""
import json
from pathlib import Path
import sys
import tempfile
import urllib.request

import bpy
from mathutils import Matrix, Vector
from PIL import Image

from slim import slim

OUT = Path(__file__).with_name('models')
TRIANGLES = 5000
# Our name: (Poly Haven's name, pixels, degrees to the left so that its front is towards -Y, a box around it).
PIECES = {
    'wall-clock': ('wall_clock', 512, 0, False),
    'boombox': ('boombox', 512, 0, False),
    'television': ('television_02', 512, 0, False),
    'wet-floor-sign': ('WetFloorSign_01', 512, 0, False),
    'rubbish-bag': ('trashbag', 512, 0, False),
    'clipboard': ('clipboard', 512, 0, False),
    'wooden-crate': ('wooden_crate_02', 512, 90, True),
    'cleaner': ('all_purpose_cleaner', 512, 0, False),
    'bleach': ('bleach_bottle', 512, 0, False),
    'wrench': ('adjustable_wrench', 512, 0, False),
    'croissant': ('croissant', 512, 0, False),
    'metal-desk': ('metal_office_desk', 1024, 0, True),
    'sofa': ('sofa_02', 1024, 0, True),
    'armchair': ('modern_arm_chair_01', 1024, 0, True),
    'flat-cabinet': ('drawer_cabinet', 1024, 0, True),
}


def get(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'furniture-tools/1.0'})
    with urllib.request.urlopen(request, timeout=60) as answer:
        return answer.read()


def make(name, folder):
    source, pixels, turn, solid = PIECES[name]
    files = json.loads(get(f'https://api.polyhaven.com/files/{source}'))['gltf']['1k']['gltf']
    main = folder / 'model.gltf'
    main.write_bytes(get(files['url']))
    for relative, file in files['include'].items():
        path = (folder / relative).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise ValueError(f'{relative} is outside the folder')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(get(file['url']))
    # SARE reads PNG only, and small pictures are enough for small things.
    model = json.loads(main.read_text())
    for image in model.get('images', []):
        with Image.open(folder / image['uri']) as picture:
            picture.thumbnail((pixels, pixels))
            image.update(uri=str(Path(image['uri']).with_suffix('.png')), mimeType='image/png')
            picture.save(folder / image['uri'])
    main.write_text(json.dumps(model))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=str(main))
    meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
    for obj in bpy.context.scene.objects:
        obj.select_set(obj in meshes)
    bpy.context.view_layer.objects.active = meshes[0]
    bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
    if len(meshes) > 1:
        bpy.ops.object.join()
    obj = bpy.context.object
    obj.data.transform(Matrix.Rotation(turn * 3.14159265 / 180, 4, 'Z') @ obj.matrix_world)
    obj.matrix_world = Matrix()
    low, high = (Vector([f(v.co[i] for v in obj.data.vertices) for i in range(3)]) for f in (min, max))
    obj.data.transform(Matrix.Translation((-(low.x + high.x) / 2, -(low.y + high.y) / 2, -low.z)))
    obj.name = 'NOCOL_' + name
    count = sum(len(p.vertices) - 2 for p in obj.data.polygons)
    if count > TRIANGLES:
        fewer = obj.modifiers.new('fewer', 'DECIMATE')
        fewer.ratio = TRIANGLES / count
        bpy.ops.object.modifier_apply(modifier='fewer')
    size = high - low
    if solid:
        bpy.ops.mesh.primitive_cube_add(size=1, location=(0, 0, size.z / 2), scale=size)
        bpy.context.object.name = 'COL_' + name
        obj.select_set(True)
    target = OUT / f'{name}.glb'
    bpy.ops.export_scene.gltf(filepath=str(target), use_selection=True, export_image_format='AUTO')
    slim(target)
    print(f"MADE {name}: {sum(len(p.vertices) - 2 for p in obj.data.polygons)} of {count} triangles, "
          f"{' x '.join(f'{v:.2f}' for v in size)} m, {target.stat().st_size // 1024} KB, {len(obj.material_slots)} materials")


def main():
    for name in sys.argv[1:] or PIECES:
        with tempfile.TemporaryDirectory() as folder:
            make(name, Path(folder))


if __name__ == '__main__':
    main()
