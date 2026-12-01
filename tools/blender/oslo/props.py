"""Place the cleaned Meshy props in the Oslo world.

`make_oslo.py` calls `place(m)` with itself as `m`, after the greybox is
built. The props come from `props/models/<name>.glb` (made by
`props/clean_props.py`); a prop whose model is missing is skipped, so the
map still builds without them.

The copies are not baked into the world: they go into `props.json` with one
small `.glb` per prop and level of detail (`export()`), and SARE turns them
into triangles only near the player, at the level for their distance. So the
map can hold tens of thousands of trees. Collision is each prop's simple
``COL_`` shape.

What goes where:
  - street lamps along every main road (classic in the city, modern on the
    motorways), traffic lights where main roads meet
  - bus shelters, benches, bins, post boxes, kiosks, bike racks, planters and
    EV chargers on the pavements of main roads in the city districts
  - small fuel stations (pumps and a charger) along main roads
  - trees, bushes and boulders in the parks of the built-up districts
  - red boathouses on the shore of the villa districts
"""
import math
import os
import random

import bpy
import numpy as np
from scipy import ndimage as nd

HERE = os.path.dirname(os.path.abspath(__file__))
MODELS = os.path.join(HERE, 'props', 'models')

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
}
rng = random.Random(23)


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


LIBRARY = None


def along_roads(m, kinds, step, offset, phase=0.0):
    """Points every `step` m along main roads, `offset` m to the side.

    Yields (x, y, heading_to_road, road_name, kind); heading turns a prop's
    front (Blender -Y) towards the road."""
    for name, (kind, line) in m.ROAD_LINES.items():
        if kind not in kinds:
            continue
        pts = np.array(line)
        seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        dist = np.concatenate([[0], np.cumsum(seg)])
        t = phase
        side = 1
        while t < dist[-1]:
            i = min(np.searchsorted(dist, t, 'right') - 1, len(seg) - 1)
            f = (t - dist[i]) / (seg[i] or 1.0)
            p = pts[i] + (pts[i + 1] - pts[i]) * f
            d = (pts[i + 1] - pts[i]) / (seg[i] or 1.0)
            n = np.array([-d[1], d[0]]) * side
            q = p + n * (m.ROAD_WIDTH[kind] / 2 + offset)
            # heading: the prop's local -Y faces the road (towards -n)
            heading = math.atan2(-n[1], -n[0]) + math.pi / 2
            yield q[0], q[1], heading, name, kind
            t += step
            side = -side


def pixel(m, x, y):
    px, py = m.to_px(x, y)
    ix, iy = int(px), int(py)
    if not (0 <= ix < m.W and 0 <= iy < m.H):
        return None
    return ix, iy


def kind_at(m, x, y):
    p = pixel(m, x, y)
    if p is None:
        return None
    return m.L.DISTRICTS[m.DISTRICT[p[1], p[0]]][2]


FREE = None


def on_land(m, x, y):
    """On dry land and off the RP places (their yards stay clear)."""
    global FREE
    if FREE is None:
        FREE = ~m.places_mask() if hasattr(m, 'places_mask') else np.ones((m.H, m.W), bool)
    p = pixel(m, x, y)
    return (p is not None and not m.WATER[p[1], p[0]] and FREE[p[1], p[0]]
            and m.height_at(x, y) > 0.2)


def junctions(m):
    """Where two main roads cross or meet (within 12 m), one point each."""
    lines = [(n, np.array(l)) for n, (k, l) in m.ROAD_LINES.items()]
    found = []
    for i, (na, a) in enumerate(lines):
        for nb, b in lines[i + 1:]:
            d = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
            ia, ib = np.unravel_index(np.argmin(d), d.shape)
            if d[ia, ib] < 12:
                found.append(((a[ia] + b[ib]) / 2, a, ia, m.ROAD_LINES[na][0]))
    return found


def place(m):
    global LIBRARY
    lib = LIBRARY = Library()
    city = ('centre', 'city', 'highrise', 'mixed')

    # Traffic lights first: few, and they mark the junctions.
    for p, line, i, kind in junctions(m):
        j = min(i + 1, len(line) - 1)
        d = line[j] - line[max(i - 1, 0)]
        d = d / (np.linalg.norm(d) or 1.0)
        n = np.array([-d[1], d[0]])
        for s in (1, -1):
            q = p + (n * (m.ROAD_WIDTH[kind] / 2 + 2) + d * 10) * s
            if on_land(m, *q):
                lib.place('street', 'traffic_light', q[0], q[1], m.height_at(*q),
                          math.atan2(d[1], d[0]) * s + math.pi / 2)

    # Pavement furniture along main roads in the city.
    furniture = [('bus_shelter', 420), ('bench_park', 160), ('trash_bin', 110),
                 ('post_box', 600), ('kiosk', 900), ('bike_rack', 500),
                 ('planter', 150), ('ev_charger', 1100)]
    for name, step in furniture:
        for x, y, h, road, kind in along_roads(m, ('main',), step, 2.2, phase=rng.uniform(5, step)):
            if kind_at(m, x, y) in city and on_land(m, x, y):
                lib.place('street', name, x, y, m.height_at(x, y), h)

    # Small fuel stations: two pumps and a charger, set back from the road.
    for x, y, h, road, kind in along_roads(m, ('main',), 1700, 9.0, phase=600):
        if kind_at(m, x, y) in ('mixed', 'industry', 'villa', 'city') and on_land(m, x, y):
            fwd = np.array([math.cos(h), math.sin(h)])
            for k, name in ((-4, 'fuel_pump'), (4, 'fuel_pump'), (10, 'ev_charger')):
                q = np.array([x, y]) + fwd * k
                lib.place('fuel', name, q[0], q[1], m.height_at(*q), h)

    # Street lamps: classic in the city, modern elsewhere and on motorways.
    for kinds, step in ((('main',), 40), (('motorway',), 70)):
        for x, y, h, road, kind in along_roads(m, kinds, step, 1.2, phase=20):
            if not on_land(m, x, y):
                continue
            name = 'lamp_classic' if kind == 'main' and kind_at(m, x, y) in city else 'lamp_modern'
            lib.place('lamps', name, x, y, m.height_at(x, y), h)

    # Boathouses on the villa shores.
    shore = m.WATER & nd.binary_dilation(~m.WATER, iterations=2)
    ys, xs = np.nonzero(shore)
    order = list(zip(xs, ys))
    rng.shuffle(order)
    gy, gx = np.gradient(nd.gaussian_filter(m.WATER.astype(float), 2))
    count = 0
    taken = []
    for px, py in order:
        x, y = m.to_m(px, py)
        if count >= 40:
            break
        if kind_at(m, x, y) != 'villa' or any(math.hypot(x - a, y - b) < 120 for a, b in taken):
            continue
        # step onto the land and face the water
        vx, vy = gx[py, px], -gy[py, px]
        if not (vx or vy):
            continue
        v = np.array([vx, vy]) / math.hypot(vx, vy)
        q = np.array([x, y]) - v * 6
        if on_land(m, *q) and lib.place('shore', 'boathouse_red', q[0], q[1], max(m.height_at(*q), 0.3),
                                        math.atan2(v[1], v[0]) - math.pi / 2):
            taken.append((x, y))
            count += 1

    # Parks and woods: every green patch gets trees, closer together in the
    # parks of the built-up districts (about 26 m) than in the woods on the
    # hills (about 39 m). Bushes and boulders in between.
    green = (m.CLS == 1) & ~m.ROAD & ~m.STREET
    near_city = nd.distance_transform_edt(m.CLS != 2) * m.PX < 250
    for area, step in ((green & near_city, 4), (green & ~near_city, 6)):
        for py in range(2, m.H - 2, step):
            for px in range(2, m.W - 2, step):
                jx = px + rng.uniform(-step / 2, step / 2)
                jy = py + rng.uniform(-step / 2, step / 2)
                if not area[min(int(jy), m.H - 1), min(int(jx), m.W - 1)]:
                    continue
                x, y = m.to_m(jx, jy)
                if not on_land(m, x, y):
                    continue
                z = m.height_at(x, y)
                kind = kind_at(m, x, y)
                r = rng.random()
                if r < 0.05:
                    lib.place('parks', 'boulder', x, y, z - 0.2, rng.uniform(0, 6.28), rng.uniform(0.7, 1.5))
                    continue
                if r < 0.18:
                    lib.place('parks', 'bush', x, y, z, rng.uniform(0, 6.28), rng.uniform(0.8, 1.3))
                    continue
                if z > 15 or step == 6:
                    name = rng.choice(['tree_spruce', 'tree_spruce', 'tree_spruce', 'tree_birch'])
                elif kind == 'villa':
                    name = rng.choice(['tree_birch', 'tree_birch', 'tree_spruce'])
                else:
                    name = rng.choice(['tree_linden', 'tree_birch', 'tree_birch'])
                lib.place('parks', name, x, y, z - 0.1, rng.uniform(0, 6.28), rng.uniform(0.8, 1.2))

    total = sum(lib.counts.values())
    print(f'  props: {total} placed')
    for name, n in sorted(lib.counts.items()):
        print(f'    {name}: {n}')
    return lib.counts
