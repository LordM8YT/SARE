"""An MLO made here, so there is nothing of GTA V's in it: python -m unittest discover -s tools/tests -p test_import_mlo.py"""
import importlib.util
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('import_mlo', TOOLS / 'import-mlo.py')
mlo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mlo)


def drawable(parts, lamps=''):
    shaders = ''.join(f'<Item><Name>normal</Name><Parameters><Item name="DiffuseSampler" type="Texture">'
                      f'<Name>{p}</Name></Item></Parameters></Item>' for p, _ in parts)
    geometries = ''.join(
        f'<Item><ShaderIndex value="{i}"/><VertexBuffer><Layout type="GTAV1"><Position/><Normal/><TexCoord0/></Layout>'
        f'<Data>{" ".join(f"{x} {y} {z} 0 0 1 0 0" for x, y, z in points)}</Data></VertexBuffer>'
        f'<IndexBuffer><Data>{" ".join(map(str, range(len(points))))}</Data></IndexBuffer></Item>'
        for i, (_, points) in enumerate(parts))
    return (f'<Drawable><ShaderGroup><Shaders>{shaders}</Shaders></ShaderGroup><DrawableModelsHigh><Item>'
            f'<Geometries>{geometries}</Geometries></Item></DrawableModelsHigh><Lights>{lamps}</Lights></Drawable>')


def entity(name, at=(0, 0, 0), turn=(0, 0, 0, 1)):
    return (f'<Item type="CEntityDef"><archetypeName>{name}</archetypeName>'
            f'<position x="{at[0]}" y="{at[1]}" z="{at[2]}"/>'
            f'<rotation x="{turn[0]}" y="{turn[1]}" z="{turn[2]}" w="{turn[3]}"/>'
            '<scaleXY value="1"/><scaleZ value="1"/></Item>')


FLOOR = [(0, 0, 0), (4, 0, 0), (0, 4, 0)]
FAR = [(900, 0, 0), (904, 0, 0), (900, 4, 0)]


class ImportMlo(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.source = self.root / 'shop'
        self.source.mkdir()
        lamp = '<Item><Position x="1" y="1" z="2.5"/><Colour r="255" g="128" b="0"/><Intensity value="1"/><Falloff value="6"/></Item>'
        door = [(0, 0, -1), (1, 0, -1), (1, 0.1, 1)]
        self.write('shop_shell.ydr', drawable([('shop_plaster', FLOOR), ('prop_sign_01', FLOOR), ('shop_wood', FAR)], lamp * 2))
        self.write('shop_door.ydr', drawable([('any', door)]))
        half = 2 ** -0.5
        self.write('shop.ytyp', '<CMapTypes><archetypes><Item type="CMloArchetypeDef"><name>shop</name><entities>'
                   + entity('hash_%08X' % mlo.jenkins('shop_shell')) + entity('prop_chair_01')
                   # Stored the other way round: this is a quarter turn to the left.
                   + entity('hash_%08X' % mlo.jenkins('prop_vend_soda_01'), (1, 3, 0.93), (0, 0, -half, half))
                   + entity('shop_door', (2, 2, 1), (0, 0, -half, half)) +
                   '</entities><rooms><Item><bbMin x="0" y="0" z="0"/><bbMax x="4" y="4" z="3"/></Item></rooms>'
                   '</Item></archetypes></CMapTypes>')
        self.write('shop.ybn', '<BoundsFile><Bounds type="GeometryBVH"><GeometryCenter x="0" y="0" z="0"/>'
                   '<Vertices>0, 0, 0\n4, 0, 0\n0, 4, 0\n1, 1, 1\n2, 2, 1\n2, 1, 2\n1, 2, 2</Vertices><Polygons>'
                   '<Triangle v1="0" v2="1" v3="2"/><Box v1="3" v2="4" v3="5" v4="6"/></Polygons></Bounds></BoundsFile>')

    def write(self, name, xml):
        (self.source / (name + '.xml')).write_text(xml)

    def run_tool(self, *more):
        out = self.root / 'shop.zip'
        done = subprocess.run([sys.executable, str(TOOLS / 'import-mlo.py'), str(self.source), '--out', str(out),
                               '--author', 'Me', *more], capture_output=True, text=True)
        return done, out

    def test_rooms_walls_doors_and_lamps_become_an_interior(self):
        done, out = self.run_tool()
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn('Props that are not in the folder, left out: 1', done.stdout)
        with zipfile.ZipFile(out) as archive:
            about = json.loads(archive.read('interior.json'))
            nodes = json.loads(archive.read(about['model']))['nodes']
            names = archive.namelist()
            data = archive.read('assets/interiors/me-shop/building.glb')
        # The sign and the piece 900 m away are not in it.
        self.assertEqual((about['triangles'], about['doors'], about['furniture'], about['lamps']), (1, 1, 1, 1))
        # SARE's own machine stands on the floor where GTA V's was, whose origin is in its middle.
        machine = next(n for n in nodes if n['name'] == 'Vending machine')
        self.assertIn(machine['asset'].removeprefix('self:'), names)
        self.assertAlmostEqual(machine['transform']['rotation'][2], 90, 3)
        for got, want in zip(machine['transform']['position'], (1 - 2, 3 - 2, 0)):
            self.assertAlmostEqual(got, want, 3)
        length = struct.unpack_from('<I', data, 12)[0]
        glb = json.loads(data[20:20 + length])
        meshes = {m['name']: m for m in glb['meshes']}
        self.assertEqual(set(meshes), {'NOCOL_building', 'COL_building'})
        solid = glb['accessors'][meshes['COL_building']['primitives'][0]['attributes']['POSITION']]
        self.assertEqual(solid['count'], 3 * 13)  # A triangle and a box.
        door = next(n for n in nodes if n['name'] == 'Door')['transform']
        self.assertAlmostEqual(door['rotation'][2], 90, 3)
        # The middle of the threshold: from the hinge at 2, 2 half a metre along the wall.
        for got, want in zip(door['position'], (2 - 0.05 - 2, 2 + 0.5 - 2, 0)):
            self.assertAlmostEqual(got, want, 3)

    def test_props_can_stay_out(self):
        done, out = self.run_tool('--no-furniture')
        self.assertIn('Props that are not in the folder, left out: 2', done.stdout)
        with zipfile.ZipFile(out) as archive:
            self.assertFalse([n for n in archive.namelist() if 'vending' in n])

    def test_every_swap_has_a_model_and_every_prop_one_swap(self):
        swaps = json.loads((TOOLS / 'furniture/swaps.json').read_text())
        for swap in swaps:
            self.assertTrue((TOOLS / f"furniture/models/{swap['use']}.glb").is_file(), swap['use'])
        props = [name for swap in swaps for name in swap['instead_of']]
        self.assertEqual(len(props), len(set(props)))

    @unittest.skipUnless(importlib.util.find_spec('PIL'), 'needs Pillow')
    def test_pictures_are_kept_only_when_named(self):
        from PIL import Image
        Image.new('RGB', (4, 4), 'red').save(self.source / 'shop_plaster.dds')
        self.assertIn('Kept pictures: none', self.run_tool()[0].stdout)
        (self.root / 'shop.zip').unlink()
        self.assertIn('Kept pictures: shop_plaster', self.run_tool('--own', 'shop_*')[0].stdout)

    def test_a_folder_without_an_mlo_says_so(self):
        (self.source / 'shop.ytyp.xml').unlink()
        done, out = self.run_tool()
        self.assertIn('no MLO', done.stderr)
        self.assertFalse(out.exists())


if __name__ == '__main__':
    unittest.main()
