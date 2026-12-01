"""Place the cleaned Meshy props in the Oslo world.

`make_oslo.py` calls `place(m)` with itself as `m`, after the greybox is
built. The props come from `props/models/<name>.glb` (made by
`props/clean_props.py`); a prop whose model is missing is skipped, so the
map still builds without them.

Every copy of a prop shares one mesh (a glTF instance), so the pack file
stays small. SARE still loads every copy as its own triangles, so the props
have a triangle budget per group (`BUDGET`, about 1.7 million in all), and
each prop is placed at one fixed level of detail (`LOD`). Collision is the prop's simple ``COL_`` shape only.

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
# Triangles per group of props, so one group cannot crowd out the others.
BUDGET = {'street': 400_000, 'lamps': 500_000, 'fuel': 60_000, 'shore': 120_000, 'parks': 600_000}

# The level of detail placed for each prop. SARE does not switch LODs by
# distance yet, so this is what players see up close: the lowest level that
# still looks right in the renders (see props/README.md).
LOD = {
    'tree_birch': 1, 'tree_spruce': 1, 'tree_linden': 0, 'bush': 2, 'boulder': 2,
    'lamp_classic': 1, 'lamp_modern': 1, 'traffic_light': 1,
    'bench_park': 1, 'bus_shelter': 1, 'trash_bin': 2, 'post_box': 1, 'kiosk': 1,
    'bike_rack': 0, 'planter': 0, 'ev_charger': 2, 'fuel_pump': 1,
    'boathouse_red': 0, 'facade_bygard': 1, 'villa_wood': 1,
}
rng = random.Random(23)


class Library:
    """One hidden copy of every prop; placed copies share its meshes."""

    def __init__(self):
        self.meshes = {}
        self.tris = {}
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
                # the importer bakes nothing: clear the root transform into the mesh
                o.data.transform(o.matrix_world)
                found[o.name.split('.')[0]] = o.data
            bpy.data.objects.remove(o, do_unlink=True)
        self.meshes[name] = found
        return found

    def place(self, group, name, x, y, z, heading, scale=1.0):
        lod = LOD[name]
        meshes = self.load(name)
        if not meshes:
            return False
        mesh = meshes.get(f'NOCOL_{name}_LOD{lod}') or meshes.get(f'NOCOL_{name}_LOD0')
        tris = sum(len(p.vertices) - 2 for p in mesh.polygons)
        if self.tris.get(group, 0) + tris > BUDGET[group]:
            return False
        coll = bpy.context.scene.collection
        for key, data in ((f'NOCOL_{name}', mesh), (f'COL_{name}', meshes.get(f'COL_{name}'))):
            if data is None:
                continue
            obj = bpy.data.objects.new(key, data)
            obj.location = (x, y, z)
            obj.rotation_euler = (0, 0, heading)
            obj.scale = (scale, scale, scale)
            coll.objects.link(obj)
        self.tris[group] = self.tris.get(group, 0) + tris
        self.counts[name] = self.counts.get(name, 0) + 1
        return True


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
    lib = Library()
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
                 ('planter', 300), ('ev_charger', 1100)]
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
    for kinds, step in ((('main',), 55), (('motorway',), 90)):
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

    # Parks in and near the built-up districts: trees, bushes, boulders.
    green = (m.CLS == 1) & ~m.ROAD & ~m.STREET
    near_city = nd.distance_transform_edt(m.CLS != 2) * m.PX < 250
    park = green & near_city
    step = 5                       # px, about 32 m between trees
    cand = []
    for py in range(2, m.H - 2, step):
        for px in range(2, m.W - 2, step):
            jx = px + rng.uniform(-2, 2)
            jy = py + rng.uniform(-2, 2)
            if park[int(jy), int(jx)] and on_land(m, *m.to_m(jx, jy)):
                cand.append((jx, jy))
    rng.shuffle(cand)
    for px, py in cand:
        x, y = m.to_m(px, py)
        z = m.height_at(x, y)
        kind = kind_at(m, x, y)
        r = rng.random()
        if r < 0.08:
            lib.place('parks', 'boulder', x, y, z - 0.2, rng.uniform(0, 6.28), rng.uniform(0.7, 1.5))
            continue
        if r < 0.22:
            lib.place('parks', 'bush', x, y, z, rng.uniform(0, 6.28), rng.uniform(0.8, 1.3))
            continue
        if z > 15:
            name = 'tree_spruce'
        elif kind == 'villa':
            name = rng.choice(['tree_birch', 'tree_birch', 'tree_spruce'])
        else:
            name = rng.choice(['tree_linden', 'tree_birch', 'tree_birch'])
        if not lib.place('parks', name, x, y, z - 0.1, rng.uniform(0, 6.28), rng.uniform(0.8, 1.2)):
            break

    total = sum(lib.counts.values())
    print(f'  props: {total} placed, {sum(lib.tris.values())} triangles '
          f'({", ".join(f"{g} {t}" for g, t in lib.tris.items())})')
    for name, n in sorted(lib.counts.items()):
        print(f'    {name}: {n}')
    return lib.counts
