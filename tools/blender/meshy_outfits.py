"""Add rigged, textured characters (for example made with Meshy) to the SARE
character file as whole outfits. `make_rp_characters.py --outfits DIR` calls
`add_outfits` after it has built the mix-and-match bodies.

DIR holds one folder per outfit, listed in `OUTFITS` below (or in
DIR/outfits.json with the same fields). Each folder has:

    rigged.glb    the rigged character in a T or A pose (Meshy "rigging")
    walking.glb   the walk loop on the same rig  -> clip `walk`
    running.glb   the run loop                   -> clip `run`
    idle.glb      standing idle                  -> clip `idle`
    sit.glb       seated, as when driving        -> clip `sit`
    fall.glb      in the air                     -> clip `fall`

A missing clip file falls back to the closest one we have (idle for sit and
fall, walk for run), so a character with only rigged + walking still works.

What happens to each character, so they stay cheap on weak PCs:
- All meshes are joined and decimated to `TRIANGLES` triangles; skin
  weights are limited to 4 per vertex and normalised.
- Its base colour texture is scaled to `TILE` px and packed into one shared
  atlas (SARE draws all characters with one texture); UVs move with it.
- It is scaled to the outfit's height, stood on Z = 0, centred, and keeps
  facing Blender -Y (glTF +Z).
- The mesh is renamed `<body>.outfit.<n>.body` and its clips become NLA
  tracks named like the mix-and-match clips, so the exporter merges them
  into the same `idle`/`walk`/... animations.
"""
import json
import math
import os

import bpy
from mathutils import Vector

TRIANGLES = 3000
TILE = 512

# folder, body, outfit number, name, height in metres. The numbers match
# RPConfig.Looks.outfits in sare_rp_core (entry n + 1 is outfit n).
OUTFITS = [
    ('m_casual', 'M', 1, 'Casual', 1.80),
    ('m_police', 'M', 2, 'Police', 1.82),
    ('m_mechanic', 'M', 3, 'Mechanic', 1.78),
    ('f_casual', 'F', 1, 'Casual', 1.68),
    ('f_paramedic', 'F', 2, 'Paramedic', 1.68),
    ('f_business', 'F', 3, 'Business', 1.70),
]

# Clip -> files to try, in order.
CLIP_FILES = {
    'idle': ['idle.glb'],
    'walk': ['walking.glb'],
    'run': ['running.glb', 'walking.glb'],
    'sit': ['sit.glb', 'idle.glb'],
    'fall': ['fall.glb', 'idle.glb'],
}


def action_fcurves(action):
    """F-curves of an action: Blender 4 (`action.fcurves`) and the layered
    actions of Blender 4.4+/5 (layers -> strips -> channel bags)."""
    if hasattr(action, 'fcurves'):
        return list(action.fcurves)
    curves = []
    for layer in action.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                curves.extend(bag.fcurves)
    return curves


def _import(path):
    """Import a glTF file; returns the new objects."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    return [o for o in bpy.data.objects if o not in before]


def _remove(objects):
    for obj in objects:
        if obj.name in bpy.data.objects:
            bpy.data.objects.remove(obj, do_unlink=True)


def _action_of(objects):
    for obj in objects:
        data = obj.animation_data
        if obj.type != 'ARMATURE' or not data:
            continue
        if data.action:
            return data.action
        for track in data.nla_tracks:
            for strip in track.strips:
                if strip.action:
                    return strip.action
    return None


def _base_image(meshes):
    for obj in meshes:
        for slot in obj.material_slots:
            mat = slot.material
            if not mat or not mat.use_nodes:
                continue
            for node in mat.node_tree.nodes:
                if node.type == 'TEX_IMAGE' and node.image:
                    for link in node.outputs['Color'].links:
                        if link.to_socket.name == 'Base Color':
                            return node.image
    return None


def _tile_pixels(image):
    """The image scaled to TILE x TILE, as a flat RGBA float list."""
    copy = image.copy()
    copy.scale(TILE, TILE)
    pixels = list(copy.pixels)
    bpy.data.images.remove(copy)
    return pixels


def _fallback_pixels(meshes):
    """A flat tile from the first material's colour, for untextured input."""
    rgb = (0.7, 0.7, 0.7)
    for obj in meshes:
        for slot in obj.material_slots:
            if slot.material:
                rgb = tuple(slot.material.diffuse_color[:3])
                break
    return list(rgb) + [1.0]


def _clean_mesh(rig, meshes, height):
    """Join, decimate, limit weights; scale and stand the rig on the ground."""
    bpy.ops.object.select_all(action='DESELECT')
    for obj in meshes:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = meshes[0]
    if len(meshes) > 1:
        bpy.ops.object.join()
    body = bpy.context.view_layer.objects.active
    tris = sum(len(p.vertices) - 2 for p in body.data.polygons)
    if tris > TRIANGLES:
        mod = body.modifiers.new('decimate', 'DECIMATE')
        mod.ratio = TRIANGLES / tris
        # Keep the armature modifier last so the decimate applies to the
        # rest shape.
        while body.modifiers.find('decimate') > 0:
            bpy.ops.object.modifier_move_up(modifier='decimate')
        bpy.ops.object.modifier_apply(modifier='decimate')
    bpy.ops.object.mode_set(mode='OBJECT')
    if body.vertex_groups:
        bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4)
        bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)

    # Size and place from the rest pose bounds.
    corners = [body.matrix_world @ Vector(c) for c in body.bound_box]
    low = Vector((min(c.x for c in corners), min(c.y for c in corners), min(c.z for c in corners)))
    high = Vector((max(c.x for c in corners), max(c.y for c in corners), max(c.z for c in corners)))
    scale = height / max(high.z - low.z, 1e-3)
    centre = Vector(((low.x + high.x) / 2, (low.y + high.y) / 2, low.z))
    rig.location = (rig.location - centre) * scale
    rig.scale = rig.scale * scale
    # Bone translation keys are in rest units, which the apply below scales.
    factor = rig.scale.z
    bpy.ops.object.select_all(action='DESELECT')
    rig.select_set(True)
    body.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return body, factor


def _scale_action(action, scale):
    """Translation keys follow the rig when it is scaled."""
    for fcurve in action_fcurves(action):
        if fcurve.data_path.endswith('.location'):
            for key in fcurve.keyframe_points:
                key.co.y *= scale
                key.handle_left.y *= scale
                key.handle_right.y *= scale


def _in_place(action, rig):
    """Remove forward drift of the root bone so loops stay in place."""
    root = next((b.name for b in rig.data.bones if b.parent is None), None)
    if not root:
        return
    path = f'pose.bones["{root}"].location'
    for fcurve in action_fcurves(action):
        # Bone-local X/Z of a Y-up root bone are the ground plane in most
        # rigs; flatten any steady drift and keep the bob.
        if fcurve.data_path != path or fcurve.array_index == 1:
            continue
        keys = fcurve.keyframe_points
        if len(keys) < 2:
            continue
        first, last = keys[0].co, keys[-1].co
        span = max(last.x - first.x, 1e-6)
        slope = (last.y - first.y) / span
        for key in keys:
            drift = first.y + slope * (key.co.x - first.x)
            key.co.y -= drift
            key.handle_left.y -= drift
            key.handle_right.y -= drift


def _specs(folder):
    listed = os.path.join(folder, 'outfits.json')
    if os.path.exists(listed):
        with open(listed) as f:
            return [(o['dir'], o['body'], int(o['outfit']), o['name'], float(o['height']))
                    for o in json.load(f)]
    return OUTFITS


def add_outfits(folder, clip_names):
    """Import every outfit in `folder`; returns the number added."""
    specs = [s for s in _specs(folder) if os.path.exists(os.path.join(folder, s[0], 'rigged.glb'))]
    if not specs:
        print('outfits: none found in', folder)
        return 0
    columns = min(4, len(specs))
    rows = math.ceil(len(specs) / columns)
    atlas_pixels = [1.0] * (columns * TILE * rows * TILE * 4)
    width = columns * TILE
    material = bpy.data.materials.new('outfit')
    material.use_nodes = True

    for index, (name, body_kind, number, label, height) in enumerate(specs):
        path = os.path.join(folder, name)
        objects = _import(os.path.join(path, 'rigged.glb'))
        rig = next(o for o in objects if o.type == 'ARMATURE')
        meshes = [o for o in objects if o.type == 'MESH']
        image = _base_image(meshes)
        pixels = _tile_pixels(image) if image else None
        if pixels is None:
            colour = _fallback_pixels(meshes)
            pixels = colour * (TILE * TILE)
        body, factor = _clean_mesh(rig, meshes, height)

        # Paste the tile and move the UVs into it (Blender UVs: origin bottom left).
        col, row = index % columns, index // columns
        for y in range(TILE):
            src = y * TILE * 4
            dst = ((row * TILE + y) * width + col * TILE) * 4
            atlas_pixels[dst:dst + TILE * 4] = pixels[src:src + TILE * 4]
        if body.data.uv_layers:
            for loop in body.data.uv_layers.active.data:
                u = min(max(loop.uv.x, 0.0), 1.0)
                v = min(max(loop.uv.y, 0.0), 1.0)
                # A texel of margin keeps neighbours from bleeding in.
                margin = 1.0 / TILE
                u = margin + u * (1 - 2 * margin)
                v = margin + v * (1 - 2 * margin)
                loop.uv = ((col + u) / columns, (row + v) / rows)
        else:
            body.data.uv_layers.new()
            for loop in body.data.uv_layers.active.data:
                loop.uv = ((col + 0.5) / columns, (row + 0.5) / rows)
        body.data.materials.clear()
        body.data.materials.append(material)
        body.name = f'{body_kind}.outfit.{number}.body'
        body.data.name = body.name
        rig.name = f'{body_kind}.outfit.{number}.rig'
        rig.data.name = rig.name

        # Clips: take each file's action onto this rig as an NLA track.
        rig.animation_data_create()
        rig.animation_data.action = None
        for clip in clip_names:
            source = next((f for f in CLIP_FILES.get(clip, [])
                           if os.path.exists(os.path.join(path, f))), None)
            if source is None:
                print(f'outfits: {name} has no {clip} clip; rest pose')
                continue
            extra = _import(os.path.join(path, source))
            action = _action_of(extra)
            action = action.copy() if action else None
            _remove(extra)
            if action is None:
                print(f'outfits: {name}/{source} has no animation')
                continue
            action.name = f'{clip}.{body_kind}{number}'
            action.use_fake_user = True
            if abs(factor - 1.0) > 1e-3:
                _scale_action(action, factor)
            if clip in ('idle', 'walk', 'run'):
                _in_place(action, rig)
            track = rig.animation_data.nla_tracks.new()
            track.name = clip
            track.strips.new(clip, int(action.frame_range[0]), action)
            track.mute = True
        print(f'outfits: {body.name} ({label}) '
              f'{sum(len(p.vertices) - 2 for p in body.data.polygons)} triangles')

    atlas = bpy.data.images.new('outfits', width, rows * TILE, alpha=False)
    atlas.pixels = atlas_pixels
    atlas.file_format = 'PNG'
    atlas.pack()
    nodes = material.node_tree.nodes
    tex = nodes.new('ShaderNodeTexImage')
    tex.image = atlas
    material.node_tree.links.new(tex.outputs['Color'], nodes['Principled BSDF'].inputs['Base Color'])
    nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.8
    # Clean up materials and images the imports left behind.
    for mat in list(bpy.data.materials):
        if mat.users == 0:
            bpy.data.materials.remove(mat)
    for img in list(bpy.data.images):
        if img.users == 0:
            bpy.data.images.remove(img)
    return len(specs)
