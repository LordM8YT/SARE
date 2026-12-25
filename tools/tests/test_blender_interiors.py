"""The SARE Interiors add-on for Blender (tools/blender/sare_interiors). The
shapes are checked without Blender; the rest runs where the `bpy` module is
installed (`pip install bpy`) and is skipped elsewhere."""
import importlib.util
import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).parents[2]
ADDON = REPO / 'tools/blender/sare_interiors'
EXAMPLE = REPO / 'native/crates/editor/tests/data/example-office.zip'

spec = importlib.util.spec_from_file_location('sare_geometry', ADDON / 'geometry.py')
geometry = importlib.util.module_from_spec(spec)
spec.loader.exec_module(geometry)

HAS_BLENDER = importlib.util.find_spec('bpy') is not None


def area(quad):
    a, b, c = quad.points[:3]
    u = [b[i] - a[i] for i in range(3)]
    v = [c[i] - b[i] for i in range(3)]
    cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
    return sum(x * x for x in cross) ** 0.5


def covered(quads, x, z, y):
    """How many faces of the wall lie at (x, y, z)."""
    count = 0
    for q in quads:
        low = [min(p[i] for p in q.points) for i in range(3)]
        high = [max(p[i] for p in q.points) for i in range(3)]
        if low[1] == high[1] == y and low[0] < x < high[0] and low[2] < z < high[2]:
            count += 1
    return count


class Geometry(unittest.TestCase):
    def test_a_wall_is_open_where_its_doors_and_windows_are(self):
        door = geometry.Hole(-1.0, 0.0, 1.0, 2.1)
        window = geometry.Hole(1.0, 0.9, 1.4, 1.2)
        quads = geometry.wall(6, 2.8, 0.2, [door, window], True)
        for y in (-0.1, 0.1):
            self.assertEqual(covered(quads, -1.01, 1.01, y), 0)
            self.assertEqual(covered(quads, 1.01, 1.51, y), 0)
            self.assertEqual(covered(quads, 1.01, 0.51, y), 1, 'wall below the window')
            self.assertEqual(covered(quads, -1.01, 2.51, y), 1, 'wall above the door')
        faces = sum(area(q) for q in quads if {p[1] for p in q.points} == {-0.1})
        self.assertAlmostEqual(faces, 6 * 2.8 - 1 * 2.1 - 1.4 * 1.2, places=4)
        # The sides of the openings: the door has no sill, the floor is there.
        sides = [q for q in quads if len({p[1] for p in q.points}) == 2]
        inside = sum(area(q) for q in sides if q.material == geometry.WALL)
        self.assertAlmostEqual(inside, 0.2 * ((2 * 2.1 + 1) + 2 * (1.4 + 1.2)), places=4)

    def test_overlapping_and_overhanging_holes_are_fine(self):
        holes = [geometry.Hole(0, 0, 2, 2), geometry.Hole(0.5, 0.5, 2, 2),
                 geometry.Hole(3, 1, 2, 5)]
        quads = geometry.wall(6, 2.8, 0.2, holes, True)
        self.assertEqual(covered(quads, 0.2, 1.1, -0.1), 0)
        self.assertEqual(covered(quads, 2.9, 2.7, -0.1), 0)

    def test_an_opening_finds_its_wall_and_the_wall_behind_it(self):
        find = geometry.find_wall
        self.assertEqual(find(6, 5, 0.2, (1, 2.6), (1, 0), 0.2), ('NORTH', 1))
        self.assertEqual(find(6, 5, 0.2, (1, -2.6), (-1, 0), 0.2), ('SOUTH', -1))
        self.assertEqual(find(6, 5, 0.2, (3.1, 1), (0, -1), 0.2), ('EAST', -1))
        # In the wall of the room next door, back to back with this one.
        self.assertEqual(find(6, 5, 0.2, (3.3, 1), (0, 1), 0.2), ('EAST', -1))
        self.assertIsNone(find(6, 5, 0.2, (0, 0), (1, 0), 0.2))
        self.assertIsNone(find(6, 5, 0.2, (1, 2.6), (0, 1), 0.2), 'turned across the wall')

    def test_a_room_faces_inwards_and_has_every_side(self):
        quads = geometry.room(6, 5, 2.8, 0.2, {})
        sums = {}
        for q in quads:
            sums[q.material] = sums.get(q.material, 0) + area(q)
        # The floor and ceiling also lie under and over the walls.
        self.assertAlmostEqual(sums[geometry.FLOOR], 6.4 * 5.4, places=4)
        self.assertAlmostEqual(sums[geometry.CEILING], 6.4 * 5.4, places=4)
        self.assertAlmostEqual(sums[geometry.WALL], 2.8 * (2 * 6.4 + 2 * 5), places=4)


class Package(unittest.TestCase):
    def test_the_example_the_editor_tests_use_is_a_whole_interior(self):
        with zipfile.ZipFile(EXAMPLE) as archive:
            about = json.loads(archive.read('interior.json'))
            model = json.loads(archive.read(about['model']))
            names = set(archive.namelist())
        self.assertEqual((about['format'], about['version']), ('sare-interior', 1))
        used = {n['asset'].removeprefix('self:') for n in model['nodes'] if 'asset' in n}
        self.assertEqual(names, used | {'interior.json', about['model']})


@unittest.skipUnless(HAS_BLENDER, 'needs the bpy module')
class Blender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import bpy
        sys.path.insert(0, str(ADDON.parent))
        import sare_interiors
        cls.bpy, cls.addon = bpy, sare_interiors
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sare_interiors.register()

    @classmethod
    def tearDownClass(cls):
        cls.addon.unregister()

    def setUp(self):
        for obj in list(self.bpy.data.objects):
            self.bpy.data.objects.remove(obj)
        self.bpy.context.scene.sare.author = 'Test'

    def export(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'out.zip')
            self.assertEqual(self.bpy.ops.sare.export(filepath=path), {'FINISHED'})
            with zipfile.ZipFile(path) as archive:
                return {n: archive.read(n) for n in archive.namelist()}

    @staticmethod
    def document(glb):
        length, = struct.unpack_from('<I', glb, 12)
        return json.loads(glb[20:20 + length])

    def test_the_example_exports_as_the_committed_one(self):
        self.bpy.ops.sare.add_example()
        self.bpy.context.scene.sare.author = 'SARE'
        files = self.export()
        with zipfile.ZipFile(EXAMPLE) as archive:
            for name in archive.namelist():
                if name.endswith('.json'):
                    self.assertEqual(json.loads(files[name]), json.loads(archive.read(name)))

    def test_a_door_between_two_rooms_opens_both_walls(self):
        ops, context = self.bpy.ops.sare, self.bpy.context
        ops.add_room(width=4, depth=4)
        first = context.active_object
        ops.add_room(width=4, depth=4, side='NORTH')
        second = context.active_object
        ops.add_door(wall='SOUTH')
        door = context.active_object
        for room, wall in ((first, 'NORTH'), (second, 'SOUTH')):
            self.assertEqual(list(self.addon.cuts_of(room, [door])), [wall])

    def test_a_resized_room_keeps_its_door_in_the_wall(self):
        self.bpy.ops.sare.add_room(width=4, depth=4)
        room = self.bpy.context.active_object
        self.bpy.ops.sare.add_door(wall='EAST')
        door = self.bpy.context.active_object
        room.sare.width = 8
        room.sare.thickness = 0.3
        self.assertAlmostEqual(door.location.x, 4.15, places=4)
        self.assertEqual(list(self.addon.cuts_of(room, [door])), ['EAST'])

    def test_a_moved_door_moves_its_opening(self):
        self.bpy.ops.sare.add_room(width=8, depth=4)
        room = self.bpy.context.active_object
        self.bpy.ops.sare.add_door(wall='NORTH')
        door = self.bpy.context.active_object
        before = sorted({round(v.co.x, 3) for v in room.data.vertices})
        door.location.x = 2
        self.bpy.context.view_layer.update()
        self.addon._refresh()
        after = sorted({round(v.co.x, 3) for v in room.data.vertices})
        self.assertIn(-0.5, before)
        self.assertIn(1.5, after)
        self.assertNotIn(-0.5, after)

    def test_materials_put_on_a_room_stay_when_it_changes(self):
        self.bpy.ops.sare.add_room()
        room = self.bpy.context.active_object
        mine = self.bpy.data.materials.new('Mine')
        room.data.materials[0] = mine
        room.sare.height = 4
        self.assertEqual(room.data.materials[0], mine)

    def test_a_jpeg_texture_is_written_as_png(self):
        bpy = self.bpy
        with tempfile.TemporaryDirectory() as folder:
            source = bpy.data.images.new('tiles', 16, 8)
            source.pixels = [1.0, 0.0, 0.0, 1.0] * 128
            source.file_format = 'JPEG'
            source.filepath_raw = str(Path(folder) / 'tiles.jpg')
            source.save()
            image = bpy.data.images.load(source.filepath_raw)
            material = bpy.data.materials.new('Tiles')
            material.use_nodes = True
            nodes = material.node_tree.nodes
            texture = nodes.new('ShaderNodeTexImage')
            texture.image = image
            shader = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
            material.node_tree.links.new(shader.inputs['Base Color'], texture.outputs['Color'])
            bpy.ops.sare.add_room()
            bpy.context.active_object.data.materials[1] = material
            files = self.export()
            self.assertEqual(texture.image, image, 'the scene is left as it was')
        building = next(v for k, v in files.items() if k.endswith('building.glb'))
        self.assertEqual([i['mimeType'] for i in self.document(building)['images']], ['image/png'])

    def test_what_is_solid(self):
        self.bpy.ops.sare.add_room()
        self.bpy.ops.sare.add_window()
        for name, choice in (('Chair', 'BOX'), ('Plant', 'NONE'), ('Shelf', 'AUTO')):
            self.bpy.ops.mesh.primitive_cube_add()
            obj = self.bpy.context.active_object
            obj.name = name
            obj.sare.collision = choice
        files = self.export()
        building = next(v for k, v in files.items() if k.endswith('building.glb'))
        names = {n['name'] for n in self.document(building)['nodes']}
        self.assertEqual(names, {'SOLID_room', 'NOCOL_window', 'COL_window', 'NOCOL_chair',
                                 'COL_chair', 'NOCOL_plant', 'SOLID_shelf'})

    def test_problems_are_told(self):
        check = self.addon.export.check
        errors, _ = check(self.bpy.context, self.addon.cuts_of)
        self.assertTrue(errors, 'an empty scene')
        self.bpy.ops.sare.add_room()
        self.bpy.ops.sare.add_door()
        door = self.bpy.context.active_object
        door.location.y = 0
        self.bpy.context.view_layer.update()
        errors, warnings = check(self.bpy.context, self.addon.cuts_of)
        self.assertFalse(errors)
        self.assertTrue(any('not in a wall' in w for w in warnings))


if __name__ == '__main__':
    unittest.main()
