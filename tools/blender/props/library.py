"""Write cleaned Meshy props into a content pack.

A map script makes a `Library`, calls `place(...)` for every copy and then
`export(pack_dir)`. The models come from `models/<name>.glb` (made by
`clean_props.py`); a prop whose model is missing is skipped, so the map
still builds without it.

The copies are not baked into the world: they go into `props.json` with one
small `.glb` per prop and level of detail, and SARE turns them into triangles
near the player only, at the level for their distance. Collision is each
prop's simple ``COL_`` shape.
"""
import os

import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, 'models')

# Where the engine switches to the next level of detail (metres from the
# player). Beyond DETAIL_RADIUS (700 m) props are not loaded at all.
LOD_DISTANCES = [60, 180]
# Which cleaned level (LOD0/1/2 in the model file) each prop shows at each
# distance band. Most use 0, 1, 2; where a level looked broken in the renders
# the band reuses the level before it.
LEVELS = {
    'tree_linden': [0, 0, 2],
    'boathouse_red': [0, 0, 2],
    'bike_rack': [0, 0, 2],
    'planter': [0, 0, 2],
    # Meshy buildings are big and seen from far away: their decimated levels
    # melt up close, so they keep full detail to 180 m.
    'house_red_farm': [0, 0, 1],
    'house_sveitser_white': [0, 0, 1],
    'house_yellow': [0, 0, 1],
    'house_bluegrey': [0, 0, 1],
    'house_funkis_white': [0, 0, 1],
    'house_terrace_row': [0, 0, 1],
    'church_wood_white': [0, 0, 1],
    'lighthouse_harbour': [0, 0, 1],
    'hotel_brick_corner': [0, 0, 1],
}


class Library:
    """The cleaned props and every placed copy.

    Copies are not Blender objects: they are written to `props.json` and the
    engine turns them into triangles near the player only (see
    native/crates/scene/src/pack_props.rs)."""

    def __init__(self):
        self.meshes = {}
        self.instances = []
        self.counts = {}

    def load(self, name):
        if name in self.meshes:
            return self.meshes[name]
        path = os.path.join(MODELS, f'{name}.glb')
        if not os.path.exists(path):
            print(f'  props: {name} has no model yet, skipped')
            self.meshes[name] = None
            return None
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=path)
        new = [o for o in bpy.data.objects if o not in before]
        found = {}
        for o in new:
            if o.type == 'MESH':
                # bake the importer's root transform into the mesh
                o.data.transform(o.matrix_world)
                found[o.name.split('.')[0]] = o.data
            bpy.data.objects.remove(o, do_unlink=True)
        self.meshes[name] = found
        return found

    def place(self, group, name, x, y, z, heading, scale=1.0):
        if not self.load(name):
            return False
        self.instances.append((name, x, y, z, heading, scale))
        self.counts[name] = self.counts.get(name, 0) + 1
        return True

    def export(self, out_dir):
        """Write props/<name>-<level>.glb and props.json into the pack."""
        import json
        import shutil
        folder = os.path.join(out_dir, 'props')
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        names = sorted(n for n, m in self.meshes.items() if m)
        models = []
        for name in names:
            meshes = self.meshes[name]
            files = {}
            for level in sorted(set(LEVELS.get(name, [0, 1, 2]))):
                parts = [(f'NOCOL_{name}', meshes[f'NOCOL_{name}_LOD{level}'])]
                if level == 0 and f'COL_{name}' in meshes:
                    parts.append((f'COL_{name}', meshes[f'COL_{name}']))
                bpy.ops.object.select_all(action='DESELECT')
                temp = []
                for key, data in parts:
                    obj = bpy.data.objects.new(key, data)
                    bpy.context.scene.collection.objects.link(obj)
                    obj.select_set(True)
                    temp.append(obj)
                rel = f'props/{name}-{level}.glb'
                bpy.ops.export_scene.gltf(filepath=os.path.join(out_dir, rel), export_format='GLB',
                                          use_selection=True, export_yup=True, export_apply=True,
                                          export_normals=True, export_vertex_color='ACTIVE',
                                          export_texcoords=True, export_cameras=False,
                                          export_lights=False, export_extras=False,
                                          export_image_format='AUTO')
                for obj in temp:
                    bpy.data.objects.remove(obj, do_unlink=True)
                files[level] = rel
            models.append({'name': name, 'lods': [files[l] for l in LEVELS.get(name, [0, 1, 2])]})
        index = {n: i for i, n in enumerate(names)}
        doc = {
            'lod_distances': LOD_DISTANCES,
            'models': models,
            'instances': [[index[n], round(x, 2), round(y, 2), round(z, 2), round(h, 3), round(s, 2)]
                          for n, x, y, z, h, s in self.instances],
        }
        with open(os.path.join(out_dir, 'props.json'), 'w', encoding='utf-8') as f:
            json.dump(doc, f, separators=(',', ':'))
        size = sum(os.path.getsize(os.path.join(folder, n)) for n in os.listdir(folder))
        print(f'wrote props.json ({len(self.instances)} copies) and {len(os.listdir(folder))} '
              f'prop files, {size / 1e6:.1f} MB')
        return 'props.json'
