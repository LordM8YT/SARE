"""Modelling kit for detailed rooms: bevelled shapes, surfaces in true metres, sheets of signs, collision and doors.

A surface is written "kind:#tint:gloss" and comes from tex/rm_<kind>-*.png (surfaces.py). Kinds in PAINTED get their
tint through the vertex colours, so all rooms in town share one picture; the small ones carry it in the material and
are drawn smooth. "glow:#tint" shines day and night, "glass:#tint:opacity" is see-through, "sign:sheet" is a sheet of
pictures and "glowsign:sheet" one that shines.
"""

import bpy, math, json, os, random, numpy as np
from mathutils import Matrix, Vector, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
TEX = os.path.join(HERE, 'tex')
rnd = random.Random(12)
PAINTED = {
    'terrazzo': 1.8,
    'concrete': 2.4,
    'plaster': 2.4,
    'block': 1.7,
    'wood': 1.4,
    'tile': 1.2,
    'carpet': 1.0,
    'ceiling': 1.2,
    'card': 0.6,
    'paper': 0.26,
    'cloth': 0.4,
}  # metres the picture covers
SMALL = {'metal': 1.0, 'steel': 1.0, 'smooth': 1.0, 'gloss': 1.0}
SIZE = {**PAINTED, **SMALL}
WORLD = {'terrazzo', 'concrete', 'plaster', 'block', 'tile', 'carpet', 'ceiling'}  # joints run on from piece to piece
SHEET = {}


def sheet(name):
    """Use the pictures of tex/<name>.png from here on."""
    with open(f'{TEX}/{name}.json') as f:
        SHEET.update(name=name, **json.load(f))


T = [Matrix()]


class at:
    """Everything made inside `with at(...)` is moved and turned together."""

    def __init__(s, x=0, y=0, z=0, turn=0, m=None):
        s.m = m or Matrix.Translation((x, y, z)) @ Matrix.Rotation(math.radians(turn), 4, 'Z')

    def __enter__(s):
        T.append(T[-1] @ s.m)

    def __exit__(s, *a):
        T.pop()


class Group:
    all = {}

    def __init__(s, name):
        s.name = name
        s.v = []
        s.n = []
        s.f = []
        s.uv = []
        s.m = []
        s.round = []
        s.mats = []
        Group.all[name] = s

    def add(s, pts, nrm, faces, uvs, mat, round=False):
        o = len(s.v)
        M = T[-1]
        R = M.to_3x3()
        s.v += [M @ Vector(p) for p in pts]
        s.n += [(R @ Vector(n)).normalized() for n in nrm]
        if mat not in s.mats:
            s.mats.append(mat)
        k = s.mats.index(mat)
        if M.determinant() < 0:
            raise ValueError('mirrored')
        for f, u in zip(faces, uvs):
            s.f.append([o + i for i in f])
            s.uv += u
            s.m.append(k)
            s.round.append(round)

    def object(s):
        me = bpy.data.meshes.new(s.name)
        me.from_pydata(s.v, [], s.f)
        me.polygons.foreach_set('material_index', s.m)
        me.polygons.foreach_set('use_smooth', [True] * len(s.f))
        for m in s.mats:
            me.materials.append(material(m))
        me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(s.uv, 'f').ravel())
        me.normals_split_custom_set_from_vertices(s.n)
        o = bpy.data.objects.new(s.name, me)
        bpy.context.scene.collection.objects.link(o)
        return o


CUR = [None]


class into:
    def __init__(s, name):
        s.g = Group.all.get(name) or Group(name)

    def __enter__(s):
        CUR.append(s.g)
        return s.g

    def __exit__(s, *a):
        CUR.pop()


COL = []


def solid(c, s, rot=(0, 0, 0)):
    """A plain box players bump into."""
    M = T[-1] @ Matrix.Translation(c) @ Euler([math.radians(a) for a in rot]).to_matrix().to_4x4()
    COL.append(
        [M @ Vector((x * s[0] / 2, y * s[1] / 2, z * s[2] / 2)) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    )


def tint(h):
    h = h.lstrip('#')
    return tuple(
        (lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4)(int(h[i : i + 2], 16) / 255)
        for i in (0, 2, 4)
    ) + (1,)


def material(spec):
    """The Blender material that the light is baked with; export.py writes the game's."""
    if spec in bpy.data.materials:
        return bpy.data.materials[spec]
    kind, *a = spec.split(':')
    m = bpy.data.materials.new(spec)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Roughness'].default_value = 0.8
    c = tint(a[0] if kind not in ('sign', 'glowsign') else '#b0a898')
    b.inputs['Base Color'].default_value = tuple(v * 0.8 for v in c[:3]) + (1,)
    if kind == 'glass':
        b.inputs['Alpha'].default_value = float(a[1])
    return m


def flat_uv(pts, n, mat, off, long=None):
    """Texture by metres, straight onto the side the face looks at; grain along the longest side."""
    s = SIZE.get(mat.split(':')[0], 1)
    k = max(range(3), key=lambda i: abs(n[i]))
    a, b = [i for i in range(3) if i != k]
    if long is not None and long == b:
        a, b = b, a
    return [(p[a] / s + off[0], p[b] / s + off[1]) for p in pts]


def emit(pts, nrm, faces, mat, long=None, uvs=None, round=False):
    """round: drawn smooth in the game, for turned shapes and hanging cloth."""
    kind = mat.split(':')[0]
    world = kind in WORLD
    off = (0, 0) if world else (rnd.random(), rnd.random())
    M = T[-1]
    if uvs is None:
        uvs = []
        for f in faces:
            q = [Vector(pts[i]) for i in f]
            if world:
                q = [M @ p for p in q]
            n = (q[1] - q[0]).cross(q[2] - q[0])
            if n.length < 1e-9 and len(q) > 3:
                n = (q[2] - q[0]).cross(q[3] - q[0])
            uvs.append(flat_uv(q, n, mat, off, None if world else long))
    CUR[-1].add(pts, nrm, faces, uvs, mat, round)


def box(c, s, mat, bevel=0.004, rot=(0, 0, 0), col=False, skip=()):
    """Box with rounded edges that catch the light. bevel=0 is a plain box."""
    h = [d / 2 for d in s]
    b = min(bevel, min(s) * 0.3)
    P = []
    Nn = []
    ix = {}
    for sx in (-1, 1):
        for sy in (-1, 1):
            for sz in (-1, 1):
                g = (sx, sy, sz)
                for a in range(3):
                    ix[g, a] = len(P)
                    P.append([g[i] * (h[i] - (0 if i == a else b)) for i in range(3)])
                    Nn.append([g[i] if i == a else 0 for i in range(3)])
    F = []

    def face(q):
        p = [Vector(P[i]) for i in q]
        n = (p[1] - p[0]).cross(p[2] - p[0])
        mid = sum(p, Vector())
        F.append(q if n.dot(mid) > 0 else q[::-1])

    for a in range(3):
        u, v = [i for i in range(3) if i != a]
        for sg in (-1, 1):
            if (a, sg) in skip:
                continue
            q = []
            for su, sv in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                g = [0] * 3
                g[a] = sg
                g[u] = su
                g[v] = sv
                q.append(ix[tuple(g), a])
            face(q)
    if b > 0:
        for a in range(3):  # edges along a
            u, v = [i for i in range(3) if i != a]
            for su in (-1, 1):
                for sv in (-1, 1):
                    g = [0] * 3
                    g[u] = su
                    g[v] = sv
                    g1 = list(g)
                    g1[a] = -1
                    g2 = list(g)
                    g2[a] = 1
                    g1, g2 = tuple(g1), tuple(g2)
                    face([ix[g1, u], ix[g2, u], ix[g2, v], ix[g1, v]])
        for sx in (-1, 1):
            for sy in (-1, 1):
                for sz in (-1, 1):
                    face([ix[(sx, sy, sz), a] for a in range(3)])
    m = at(m=Matrix.Translation(c) @ Euler([math.radians(a) for a in rot]).to_matrix().to_4x4())
    with m:
        # One spot in the picture per corner and side, so that the thin bevels share the corners of the big faces.
        world, size = mat.split(':')[0] in WORLD, SIZE.get(mat.split(':')[0], 1)
        off = (0, 0) if world else (rnd.random(), rnd.random())
        long, uv = max(range(3), key=lambda i: s[i]), []
        for p, n in zip(P, Nn):
            p, n = Vector(p), Vector(n)
            if world:
                p, n = T[-1] @ p, T[-1].to_3x3() @ n
            k = max(range(3), key=lambda i: abs(n[i]))
            a, b_ = [i for i in range(3) if i != k]
            if not world and long == b_:
                a, b_ = b_, a
            uv.append((p[a] / size + off[0], p[b_] / size + off[1]))
        emit(P, Nn, F, mat, uvs=[[uv[i] for i in f] for f in F])
    if col:
        solid(c, s, rot)


def lathe(prof, mat, seg=16, c=(0, 0, 0), axis='z', rot=(0, 0, 0)):
    """Turned shape: prof = [(radius, height), ...], corners sharper than 50 degrees stay sharp."""
    P = []
    Nn = []
    F = []
    U = []
    s = SIZE.get(mat.split(':')[0], 1)
    dist = 0
    o = (rnd.random(), rnd.random())
    for (r0, z0), (r1, z1) in zip(prof, prof[1:]):
        L = math.hypot(r1 - r0, z1 - z0)
        if L < 1e-6:
            continue
        nr, nz = (z1 - z0) / L, -(r1 - r0) / L
        k = len(P)
        for r, z in ((r0, z0), (r1, z1)):
            for i in range(seg):
                a = 2 * math.pi * i / seg
                P.append((r * math.cos(a), r * math.sin(a), z))
                Nn.append((nr * math.cos(a), nr * math.sin(a), nz))
        R = max(r0, r1)
        for i in range(seg):
            j = (i + 1) % seg
            q = [k + i, k + j, k + seg + j, k + seg + i]
            w = 2 * math.pi * R / seg / s
            u = [
                (i * w + o[0], dist / s + o[1]),
                ((i + 1) * w + o[0], dist / s + o[1]),
                ((i + 1) * w + o[0], (dist + L) / s + o[1]),
                (i * w + o[0], (dist + L) / s + o[1]),
            ]
            if r0 < 1e-6:
                q, u = [q[0], q[2], q[3]], [u[0], u[2], u[3]]
            elif r1 < 1e-6:
                q, u = q[:3], u[:3]
            F.append(q)
            U.append(u)
        dist += L
    A = {'z': Matrix(), 'x': Matrix.Rotation(math.pi / 2, 4, 'Y'), 'y': Matrix.Rotation(-math.pi / 2, 4, 'X')}[axis]
    with at(m=Matrix.Translation(c) @ Euler([math.radians(a) for a in rot]).to_matrix().to_4x4() @ A):
        emit(P, Nn, F, mat, uvs=U, round=True)


def cyl(c, r, h, mat, axis='z', seg=16, bevel=0.003, col=False, rot=(0, 0, 0)):
    b = min(bevel, r * 0.3, h * 0.3)
    lathe(
        [(0, -h / 2), (r - b, -h / 2), (r, -h / 2 + b), (r, h / 2 - b), (r - b, h / 2), (0, h / 2)],
        mat,
        seg,
        c,
        axis,
        rot,
    )
    if col:
        s = [2 * r] * 3
        s['xyz'.index(axis)] = h
        solid(c, s)


def tube(pts, r, mat, seg=8):
    """A pipe, wire or rail through the points."""
    P = [Vector(p) for p in pts]
    V = []
    Nn = []
    F = []
    U = []
    up = Vector((0, 0, 1))
    d = 0
    s = SIZE.get(mat.split(':')[0], 1)
    for i, p in enumerate(P):
        t = ((P[i + 1] - p).normalized() if i < len(P) - 1 else Vector()) + (
            (p - P[i - 1]).normalized() if i else Vector()
        )
        t.normalize()
        a = t.cross(up if abs(t.z) < 0.95 else Vector((1, 0, 0))).normalized()
        b = t.cross(a)
        d += (p - P[i - 1]).length if i else 0
        for k in range(seg):
            w = 2 * math.pi * k / seg
            n = a * math.cos(w) + b * math.sin(w)
            V.append(p + n * r)
            Nn.append(n)
        if i:
            for k in range(seg):
                j = (k + 1) % seg
                o = (i - 1) * seg
                F.append([o + k, o + j, o + seg + j, o + seg + k][::-1])
                l = (p - P[i - 1]).length
                U.append(
                    [(k / seg, d / s), ((k + 1) / seg, d / s), ((k + 1) / seg, (d - l) / s), (k / seg, (d - l) / s)][2:]
                    + [(k / seg, d / s), ((k + 1) / seg, d / s)][:2]
                )
    emit(V, Nn, F, mat, uvs=U, round=True)


FACE = {'-y': 0, '+x': 90, '+y': 180, '-x': 270}


def rect(name):
    (W, H), (x, y, w, h) = SHEET['size'], SHEET['rects'][name]
    return x / W, 1 - (y + h) / H, (x + w) / W, 1 - y / H


def shape(name):
    """Width over height of a picture."""
    return SHEET['rects'][name][2] / SHEET['rects'][name][3]


def pic(name, c, w, h=None, face='-y', tilt=0, glow=0, bend=0, mat=None):
    """A flat picture facing the way `face` says; 'up' lies on a table. bend lets paper sag."""
    u0, v0, u1, v1 = rect(name)
    h = h or w / shape(name)
    mat = mat or ('glowsign:' if glow else 'sign:') + SHEET['name']
    n = 6 if bend else 1
    R = (
        Matrix.Rotation(math.radians(-90), 4, 'X')
        if face == 'up'
        else Matrix.Rotation(math.radians(FACE[face]), 4, 'Z')
    )
    P = []
    Nn = []
    F = []
    U = []
    for i in range(n + 1):
        t = i / n
        for k in (0, 1):
            P.append(((k - 0.5) * w, bend * math.sin(t * math.pi) - (0.0), (t - 0.5) * h))
            Nn.append((0, -1, 0))
        if i:
            o = i * 2 - 2
            F.append([o, o + 1, o + 3, o + 2])
            a, b = (i - 1) / n, t
            U.append(
                [(u0, v0 + (v1 - v0) * a), (u1, v0 + (v1 - v0) * a), (u1, v0 + (v1 - v0) * b), (u0, v0 + (v1 - v0) * b)]
            )
    with at(m=Matrix.Translation(c) @ R @ Matrix.Rotation(math.radians(tilt), 4, 'Y')):
        emit(P, Nn, F, mat, uvs=U)


def cuts(a, b, holes, step):
    s = sorted({a, b, *[h for h in holes if a < h < b]})
    out = [a]
    for p, q in zip(s, s[1:]):
        n = max(1, round((q - p) / step)) if step else 1
        out += [p + (q - p) * (i + 1) / n for i in range(n)]
    return out


def wall(axis, at_, u0, u1, z0, z1, mat, look, holes=(), step=0.36, thick=0.12, col=True):
    """Flat wall on x=at_ or y=at_, looking +1 or -1 along it, with holes [(u0,u1,z0,z1)]. Fine squares hold the baked light."""

    def cells(st):
        us = cuts(u0, u1, [v for h in holes for v in h[:2]], st)
        zs = cuts(z0, z1, [v for h in holes for v in h[2:]], st)
        for a, b in zip(us, us[1:]):
            for c, d in zip(zs, zs[1:]):
                if not any(h[0] < (a + b) / 2 < h[1] and h[2] < (c + d) / 2 < h[3] for h in holes):
                    yield a, b, c, d

    P = []
    Nn = []
    F = []
    ix = {}
    nn = (look, 0, 0) if axis == 'x' else (0, look, 0)
    flip = (look > 0) == (axis == 'y')

    def p(u, z):
        if (u, z) not in ix:
            ix[u, z] = len(P)
            P.append((at_, u, z) if axis == 'x' else (u, at_, z))
            Nn.append(nn)
        return ix[u, z]

    for a, b, c, d in cells(step):
        q = [p(a, c), p(b, c), p(b, d), p(a, d)]
        F.append(q[::-1] if flip else q)
    emit(P, Nn, F, mat)
    if col:
        for a, b, c, d in cells(None):
            m = at_ - look * thick / 2
            solid(
                (m, (a + b) / 2, (c + d) / 2) if axis == 'x' else ((a + b) / 2, m, (c + d) / 2),
                (thick, b - a, d - c) if axis == 'x' else (b - a, thick, d - c),
            )


def slab(x0, x1, y0, y1, z, mat, up=1, holes=(), step=0.36, col=True, thick=0.12):
    P = []
    Nn = []
    F = []
    ix = {}
    xs = cuts(x0, x1, [v for h in holes for v in h[:2]], step)
    ys = cuts(y0, y1, [v for h in holes for v in h[2:]], step)

    def p(x, y):
        if (x, y) not in ix:
            ix[x, y] = len(P)
            P.append((x, y, z))
            Nn.append((0, 0, up))
        return ix[x, y]

    for a, b in zip(xs, xs[1:]):
        for c, d in zip(ys, ys[1:]):
            if any(h[0] < (a + b) / 2 < h[1] and h[2] < (c + d) / 2 < h[3] for h in holes):
                continue
            q = [p(a, c), p(b, c), p(b, d), p(a, d)]
            F.append(q if up > 0 else q[::-1])
    emit(P, Nn, F, mat)
    if col:
        solid(((x0 + x1) / 2, (y0 + y1) / 2, z - up * thick / 2), (x1 - x0, y1 - y0, thick))


_text = {}


def letters(text, c, size, depth, mat, font='opentype/inter/InterDisplay-Black.otf', face='-y', bevel=0, res=3):
    key = (text, size, depth, bevel, res)
    if key not in _text:
        cu = bpy.data.curves.new('t', 'FONT')
        cu.body = text
        cu.font = bpy.data.fonts.load('/usr/share/fonts/' + font, check_existing=True)
        cu.size = size
        cu.extrude = depth / 2
        cu.bevel_depth = bevel
        cu.bevel_resolution = 0
        cu.resolution_u = res
        cu.align_x = 'CENTER'
        cu.align_y = 'CENTER'
        o = bpy.data.objects.new('t', cu)
        bpy.context.scene.collection.objects.link(o)
        bpy.context.view_layer.update()
        me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        V = []
        Nn = []
        F = []
        for f in me.polygons:
            k = len(V)
            V += [tuple(me.vertices[i].co) for i in f.vertices]
            Nn += [tuple(f.normal)] * len(f.vertices)
            F.append(list(range(k, k + len(f.vertices))))
        _text[key] = (V, Nn, F)
        bpy.data.objects.remove(o)
    V, Nn, F = _text[key]
    with at(
        m=Matrix.Translation(c)
        @ Matrix.Rotation(math.radians(FACE[face]), 4, 'Z')
        @ Matrix.Rotation(math.pi / 2, 4, 'X')
    ):
        emit(V, Nn, F, mat)


LAMPS = []


def lamp(name, c, colour='#ffe9cc', radius=5, strength=0.6, power=70, size=(1.2, 0.3)):
    """A lamp in the game, and the same light for the baked shading. power 0: only in the game."""
    LAMPS.append(
        dict(
            name=name,
            at=tuple(T[-1] @ Vector(c)),
            colour=tint(colour)[:3],
            radius=radius,
            strength=strength,
            power=power,
            size=size,
        )
    )


GLIM = []


def light(c, power=70, size=(1.2, 0.6), colour='#fff1dc', up=False):
    """Light in the baked shading only; it shines down, or up."""
    GLIM.append(dict(at=tuple(T[-1] @ Vector(c)), power=power, size=size, colour=tint(colour)[:3], up=up))


DOORS = []


def door(name, model, hinge, turn, swing, prompt='Open / close the door', pair=None, reach=(-1.4, 1.4)):
    """A wing: the group called `model`, whose origin is the hinge, stands here and opens `swing` degrees.
    reach: from where to where across the closed door one can press E; a cell only opens from outside."""
    DOORS.append(
        dict(
            name=name,
            model=model,
            hinge=tuple(T[-1] @ Vector(hinge)),
            turn=turn,
            swing=swing,
            prompt=prompt,
            pair=pair,
            reach=reach,
        )
    )


THINGS = []
SIZES = {}
FURNITURE = os.path.normpath(os.path.join(HERE, '../../../furniture/models'))
CARS = os.path.normpath(os.path.join(HERE, '../../../../content/sare-rp-town/vehicles'))


def thing(name, x, y, z=0, turn=0, scale=1.0):
    """A piece from tools/furniture, or a car as 'sports#b8322b'; the town places it as a prop. It only throws shadow here."""
    p = T[-1] @ Vector((x, y, z))
    q = math.degrees(T[-1].to_euler().z)
    THINGS.append((name, tuple(p), turn + q, scale))


MARKS = {}


def mark(name, x, y, turn=0, z=0.0):
    """A place for scripts, with somebody who stands there looking at a piece turned `turn` (0 is +y)."""
    p = T[-1] @ Vector((x, y, z))
    MARKS[name] = (*p, turn + math.degrees(T[-1].to_euler().z))
