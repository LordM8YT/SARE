"""SARE Interiors: build rooms with doors, windows and lamps in Blender and
export them as one ZIP that SARE Studio imports. See
docs/blender-interiors.md. Everything the panel does is an operator
(`bpy.ops.sare.*`), so scripts and AI assistants can build interiors too."""
import math
import os

import bpy
from bpy.app.handlers import persistent
from bpy.props import (BoolProperty, EnumProperty, FloatProperty, FloatVectorProperty,
                       PointerProperty, StringProperty)
from mathutils import Matrix

from . import export, geometry

WALLS = [('NORTH', 'North (+Y)', ''), ('SOUTH', 'South (-Y)', ''),
         ('EAST', 'East (+X)', ''), ('WEST', 'West (-X)', '')]
MATERIALS = {
    'SARE Wall': (0.80, 0.78, 0.73, 1),
    'SARE Floor': (0.36, 0.23, 0.14, 1),
    'SARE Ceiling': (0.90, 0.90, 0.88, 1),
    'SARE Outside': (0.55, 0.52, 0.48, 1),
    'SARE Door': (0.32, 0.18, 0.09, 1),
    'SARE Metal': (0.45, 0.45, 0.47, 1),
    'SARE Window frame': (0.86, 0.86, 0.84, 1),
    'SARE Glass': (0.60, 0.78, 0.85, 0.3),
    'SARE Lamp': (1.0, 0.95, 0.82, 1),
}
SLOTS = {
    'ROOM': ('SARE Wall', 'SARE Floor', 'SARE Ceiling', 'SARE Outside'),
    'DOOR': ('SARE Door', 'SARE Metal'),
    'WINDOW': ('SARE Window frame', 'SARE Glass'),
    'LAMP': ('SARE Lamp',),
}


def material(name):
    found = bpy.data.materials.get(name)
    if found:
        return found
    color = MATERIALS[name]
    made = bpy.data.materials.new(name)
    if not made.node_tree:  # Always there from Blender 5 on.
        made.use_nodes = True
    made.diffuse_color = color
    shader = next(n for n in made.node_tree.nodes if n.type == 'BSDF_PRINCIPLED')
    shader.inputs['Base Color'].default_value = (*color[:3], 1)
    shader.inputs['Alpha'].default_value = color[3]
    shader.inputs['Roughness'].default_value = 0.8
    if color[3] < 1:
        made.surface_render_method = 'BLENDED'
    return made


def objects(scene, *kinds):
    return [o for o in scene.objects if o.type == 'MESH' and o.sare.kind in kinds]


def cuts_of(room, openings):
    """The holes the openings make in a room: wall name -> [Hole]."""
    s = room.sare
    to_room = room.matrix_world.inverted()
    holes = {}
    for opening in openings:
        local = to_room @ opening.matrix_world
        place = geometry.find_wall(s.width, s.depth, s.thickness, local.translation[:2],
                                   local.col[0][:2], opening.sare.thickness)
        bottom = local.translation.z
        o = opening.sare
        if place and bottom < s.height and bottom + o.height > 0:
            holes.setdefault(place[0], []).append(
                geometry.Hole(place[1], bottom, o.width, o.height))
    return holes


def set_mesh(obj, quads):
    """Give `obj` the shape `quads`, keeping the materials put on it."""
    mesh = obj.data
    points = [p for q in quads for p in q.points]
    faces, start = [], 0
    for q in quads:
        faces.append(range(start, start + len(q.points)))
        start += len(q.points)
    mesh.clear_geometry()
    mesh.from_pydata(points, [], faces)
    mesh.polygons.foreach_set('material_index', [q.material for q in quads])
    uv = mesh.uv_layers.new(name='UVMap')
    uv.data.foreach_set('uv', [c for q in quads for t in q.uvs for c in t])
    if not mesh.materials:
        for name in SLOTS[obj.sare.kind]:
            mesh.materials.append(material(name))
    mesh.update()


def rebuild(obj, scene=None):
    s = obj.sare
    if s.kind == 'ROOM':
        openings = objects(scene or bpy.context.scene, 'DOOR', 'WINDOW')
        quads = geometry.room(s.width, s.depth, s.height, s.thickness, cuts_of(obj, openings))
    elif s.kind == 'DOOR':
        quads = geometry.door(s.width, s.height, s.thickness)
    elif s.kind == 'WINDOW':
        quads = geometry.window(s.width, s.height, s.thickness)
    elif s.kind == 'LAMP':
        quads = geometry.lamp()
    else:
        return
    set_mesh(obj, quads)


def rebuild_rooms(scene):
    for room in objects(scene, 'ROOM'):
        rebuild(room, scene)


# --- Rooms follow their doors and windows when those are moved by hand. ------
_seen = {}


def _state(scene):
    return tuple((o.name, *(round(v, 4) for row in o.matrix_world for v in row),
                  o.sare.width, o.sare.depth, o.sare.height, o.sare.thickness)
                 for o in objects(scene, 'ROOM', 'DOOR', 'WINDOW'))


def _refresh():
    scene = bpy.context.scene
    state = _state(scene)
    if _seen.get(scene.name) != state and bpy.context.mode == 'OBJECT':
        _seen[scene.name] = state
        rebuild_rooms(scene)


@persistent
def _changed(scene, _depsgraph=None):
    if _seen.get(scene.name) != _state(scene) and not bpy.app.timers.is_registered(_refresh):
        # Meshes must not be changed from inside this handler.
        bpy.app.timers.register(_refresh, first_interval=0.05)


_quiet = False


def set_quietly(settings, **values):
    """Set several properties without a rebuild after each."""
    global _quiet
    _quiet = True
    try:
        for key, value in values.items():
            setattr(settings, key, value)
    finally:
        _quiet = False


def _resized(self, _context):
    if _quiet:
        return
    obj = self.id_data
    if self.kind in {'DOOR', 'WINDOW'}:
        rebuild(obj)
        rebuild_rooms(bpy.context.scene)
    elif self.kind == 'ROOM':
        # Doors, windows and lamps stay on the wall or ceiling that moved.
        for child in obj.children:
            wall = child.sare.wall
            if child.sare.kind in {'DOOR', 'WINDOW'} and wall:
                x, y, _, _, _ = geometry.walls_of(self.width, self.depth, self.thickness)[wall]
                set_quietly(child.sare, thickness=self.thickness)
                if wall in {'NORTH', 'SOUTH'}:
                    child.location.y = y
                else:
                    child.location.x = x
            elif child.sare.kind == 'LAMP':
                child.location.z = self.height
        bpy.context.view_layer.update()
        rebuild(obj)


# --- Properties --------------------------------------------------------------
class SareObject(bpy.types.PropertyGroup):
    kind: EnumProperty(name='Kind', items=[
        ('NONE', 'Model', 'An ordinary model: furniture, props'),
        ('ROOM', 'Room', ''), ('DOOR', 'Door', 'Opens and closes in SARE'),
        ('WINDOW', 'Window', ''), ('LAMP', 'Lamp', 'Gives light in SARE')])
    width: FloatProperty(name='Width', default=6, min=0.3, max=100, unit='LENGTH',
                         update=_resized)
    depth: FloatProperty(name='Depth', default=5, min=0.3, max=100, unit='LENGTH',
                         update=_resized)
    height: FloatProperty(name='Height', default=2.8, min=0.3, max=30, unit='LENGTH',
                          update=_resized)
    thickness: FloatProperty(name='Wall thickness', default=0.2, min=0.05, max=2,
                             unit='LENGTH', update=_resized)
    wall: StringProperty()
    collision: EnumProperty(name='Collision', items=[
        ('AUTO', 'Automatic', 'Exact for simple models, a box for detailed ones'),
        ('EXACT', 'Exact', 'Solid exactly where the model is'),
        ('BOX', 'Box', 'One simple solid box: best for furniture'),
        ('NONE', 'None', 'Players walk through it')])
    prompt: StringProperty(name='Text', default='Open / close the door', maxlen=80,
                           description='Shown to players at the door')
    color: FloatVectorProperty(name='Colour', subtype='COLOR', size=3, min=0, max=1,
                               default=(1.0, 0.85, 0.6))
    radius: FloatProperty(name='Reach', default=3.5, min=0.5, max=12, unit='LENGTH',
                          description='How far the light reaches on the floor')
    strength: FloatProperty(name='Strength', default=0.4, min=0.05, max=1, subtype='FACTOR')


class SareScene(bpy.types.PropertyGroup):
    name: StringProperty(name='Name', default='My interior', maxlen=60)
    author: StringProperty(name='Made by', maxlen=60)
    licence: StringProperty(name='Licence', default='All rights reserved', maxlen=80)


# --- Operators ---------------------------------------------------------------
def new_object(context, name, kind, parent=None, **values):
    obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
    context.collection.objects.link(obj)
    set_quietly(obj.sare, kind=kind, **values)
    obj.parent = parent
    return obj


def select(context, obj):
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj


def active_room(context):
    obj = context.active_object
    while obj:
        if obj.type == 'MESH' and obj.sare.kind == 'ROOM':
            return obj
        obj = obj.parent
    rooms = objects(context.scene, 'ROOM')
    return rooms[0] if len(rooms) == 1 else None


class Tool:
    bl_options = {'REGISTER', 'UNDO'}

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'


class RoomTool(Tool):
    @classmethod
    def poll(cls, context):
        if context.mode != 'OBJECT':
            return False
        if not active_room(context):
            cls.poll_message_set('Select a room first')
            return False
        return True


class SARE_OT_add_room(Tool, bpy.types.Operator):
    bl_idname = 'sare.add_room'
    bl_label = 'Room'
    bl_description = 'Add a room. With a room selected, the new one stands against its wall'
    width: FloatProperty(name='Width', default=6, min=1, max=100, unit='LENGTH')
    depth: FloatProperty(name='Depth', default=5, min=1, max=100, unit='LENGTH')
    height: FloatProperty(name='Height', default=2.8, min=1.5, max=30, unit='LENGTH')
    thickness: FloatProperty(name='Wall thickness', default=0.2, min=0.05, max=2, unit='LENGTH')
    side: EnumProperty(name='Beside', items=WALLS, default='EAST',
                       description='Which side of the selected room it stands on')

    def execute(self, context):
        beside = active_room(context)
        room = new_object(context, 'Room', 'ROOM', width=self.width, depth=self.depth,
                          height=self.height, thickness=self.thickness)
        if beside:
            s = beside.sare
            gap = s.thickness + self.thickness
            x = (s.width + self.width) / 2 + gap
            y = (s.depth + self.depth) / 2 + gap
            step = {'NORTH': (0, y), 'SOUTH': (0, -y), 'EAST': (x, 0), 'WEST': (-x, 0)}[self.side]
            room.matrix_world = beside.matrix_world @ Matrix.Translation((*step, 0))
        context.view_layer.update()
        rebuild_rooms(context.scene)
        select(context, room)
        return {'FINISHED'}


def add_opening(op, context, kind):
    room = active_room(context)
    s = room.sare
    x, y, turn, length, _ = geometry.walls_of(s.width, s.depth, s.thickness)[op.wall]
    inside = s.width if op.wall in {'NORTH', 'SOUTH'} else s.depth
    bottom = getattr(op, 'bottom', 0.0)
    if op.width > inside or bottom + op.height > s.height:
        op.report({'ERROR'}, f'That does not fit: the wall is {inside:.2f} m wide '
                             f'and {s.height:.2f} m high')
        return {'CANCELLED'}
    along = max(-(inside - op.width) / 2, min((inside - op.width) / 2, op.along))
    # Seen from inside the room, positive is to the right on every wall.
    obj = new_object(context, kind.title(), kind, room, width=op.width, height=op.height,
                     thickness=s.thickness)
    obj.sare.wall = op.wall
    dx, dy = geometry.turned((along, 0), turn)
    obj.location = (x + dx, y + dy, bottom)
    obj.rotation_euler.z = math.radians(turn)
    context.view_layer.update()
    rebuild(obj)
    rebuild_rooms(context.scene)
    select(context, obj)
    return {'FINISHED'}


class SARE_OT_add_door(RoomTool, bpy.types.Operator):
    bl_idname = 'sare.add_door'
    bl_label = 'Door'
    bl_description = 'Add a door and its opening to the selected room'
    wall: EnumProperty(name='Wall', items=WALLS, default='SOUTH')
    along: FloatProperty(name='Along the wall', default=0, unit='LENGTH',
                         description='From the middle of the wall; to the right seen from inside')
    width: FloatProperty(name='Width', default=1.0, min=0.6, max=6, unit='LENGTH')
    height: FloatProperty(name='Height', default=2.1, min=1.8, max=6, unit='LENGTH')

    def execute(self, context):
        return add_opening(self, context, 'DOOR')


class SARE_OT_add_window(RoomTool, bpy.types.Operator):
    bl_idname = 'sare.add_window'
    bl_label = 'Window'
    bl_description = 'Add a window and its opening to the selected room'
    wall: EnumProperty(name='Wall', items=WALLS, default='NORTH')
    along: FloatProperty(name='Along the wall', default=0, unit='LENGTH',
                         description='From the middle of the wall; to the right seen from inside')
    width: FloatProperty(name='Width', default=1.6, min=0.3, max=20, unit='LENGTH')
    height: FloatProperty(name='Height', default=1.2, min=0.3, max=10, unit='LENGTH')
    bottom: FloatProperty(name='Above the floor', default=0.9, min=0, max=20, unit='LENGTH')

    def execute(self, context):
        return add_opening(self, context, 'WINDOW')


class SARE_OT_add_lamp(RoomTool, bpy.types.Operator):
    bl_idname = 'sare.add_lamp'
    bl_label = 'Lamp'
    bl_description = 'Add a ceiling lamp that gives light in SARE from dusk to dawn'
    x: FloatProperty(name='X', default=0, unit='LENGTH')
    y: FloatProperty(name='Y', default=0, unit='LENGTH')

    def execute(self, context):
        room = active_room(context)
        lamp = new_object(context, 'Lamp', 'LAMP', room)
        lamp.location = (self.x, self.y, room.sare.height)
        lamp.sare.collision = 'NONE'
        context.view_layer.update()
        rebuild(lamp)
        select(context, lamp)
        return {'FINISHED'}


class SARE_OT_add_example(Tool, bpy.types.Operator):
    bl_idname = 'sare.add_example'
    bl_label = 'Example interior'
    bl_description = 'Add a small office with two rooms to look at, change and export'

    def execute(self, context):
        context.view_layer.objects.active = None
        ops = bpy.ops.sare
        ops.add_room(width=7, depth=5)
        front = context.active_object
        front.name = 'Front room'
        ops.add_door(wall='SOUTH', along=1.5)
        for along in (-2.2, 0.0):
            select(context, front)
            ops.add_window(wall='SOUTH', along=along, width=1.4)
        for x in (-1.8, 1.8):
            select(context, front)
            ops.add_lamp(x=x)
        select(context, front)
        ops.add_room(width=4, depth=5, side='EAST')
        back = context.active_object
        back.name = 'Back office'
        ops.add_door(wall='WEST', along=1.2)
        select(context, back)
        ops.add_window(wall='EAST', width=2.0)
        select(context, back)
        ops.add_lamp()
        wood, metal = material('SARE Door'), material('SARE Metal')
        for name, room, slot, boxes, x, y, turn in (
            ('Counter', front, wood, [((-1.2, -0.3, 0), (1.2, 0.3, 1.05)),
                                      ((-1.3, -0.38, 1.05), (1.3, 0.38, 1.1))], -1.4, 1.0, 0),
            ('Desk', back, wood, [((-0.8, -0.4, 0.7), (0.8, 0.4, 0.75)),
                                  ((-0.78, -0.35, 0), (-0.72, 0.35, 0.7)),
                                  ((0.72, -0.35, 0), (0.78, 0.35, 0.7))], 0.6, 0.6, 90),
            ('Cabinet', back, metal, [((-0.5, -0.25, 0), (0.5, 0.25, 1.9))], -0.9, 2.2, 0),
        ):
            obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
            context.collection.objects.link(obj)
            obj.data.materials.append(slot)
            set_mesh(obj, [q for low, high in boxes for q in geometry.box(low, high)])
            obj.parent = room
            obj.location = (x, y, 0)
            obj.rotation_euler.z = math.radians(turn)
            obj.sare.collision = 'BOX'
        context.scene.sare.name = 'Example office'
        select(context, front)
        return {'FINISHED'}


class SARE_OT_check(bpy.types.Operator):
    bl_idname = 'sare.check'
    bl_label = 'Check'
    bl_description = 'Look for things that would not work in SARE'

    def execute(self, context):
        rebuild_rooms(context.scene)
        errors, warnings = export.check(context, cuts_of)
        for text in errors:
            self.report({'ERROR'}, text)
        for text in warnings:
            self.report({'WARNING'}, text)
        if not errors and not warnings:
            self.report({'INFO'}, 'Everything looks good')
        return {'FINISHED'}


class SARE_OT_export(bpy.types.Operator):
    bl_idname = 'sare.export'
    bl_label = 'Export to SARE'
    bl_description = 'Save the interior as one ZIP to sell, share or drop into SARE Studio'
    filepath: StringProperty(subtype='FILE_PATH')
    filter_glob: StringProperty(default='*.zip', options={'HIDDEN'})
    check_existing: BoolProperty(default=True, options={'HIDDEN'})

    @classmethod
    def poll(cls, context):
        return context.mode == 'OBJECT'

    def invoke(self, context, _event):
        folder = os.path.dirname(bpy.data.filepath) or os.path.expanduser('~')
        self.filepath = os.path.join(folder, export.interior_id(context.scene.sare) + '.zip')
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        rebuild_rooms(context.scene)
        context.view_layer.update()
        errors, warnings = export.check(context, cuts_of)
        for text in warnings:
            self.report({'WARNING'}, text)
        if errors:
            self.report({'ERROR'}, '\n'.join(errors))
            return {'CANCELLED'}
        path = bpy.path.ensure_ext(bpy.path.abspath(self.filepath), '.zip')
        try:
            info = export.write(context, path)
        except (OSError, ValueError) as error:
            self.report({'ERROR'}, f'Could not export: {error}')
            return {'CANCELLED'}
        self.report({'INFO'}, f'Saved {path}: {info["triangles"]} triangles, '
                              f'{info["doors"]} doors, {info["lamps"]} lamps')
        return {'FINISHED'}


# --- Panel -------------------------------------------------------------------
class SARE_PT_interior(bpy.types.Panel):
    bl_label = 'SARE Interior'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'SARE'

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = False
        grid = layout.grid_flow(columns=2, align=True, even_columns=True)
        grid.operator('sare.add_room', icon='MESH_CUBE')
        grid.operator('sare.add_door', icon='HOME')
        grid.operator('sare.add_window', icon='MESH_GRID')
        grid.operator('sare.add_lamp', icon='LIGHT')
        if not objects(context.scene, 'ROOM'):
            layout.operator('sare.add_example', icon='OUTLINER_OB_GROUP_INSTANCE')
        obj = context.active_object
        if obj and obj.type == 'MESH':
            s = obj.sare
            box = layout.box()
            box.label(text=obj.name)
            fields = {'ROOM': ('width', 'depth', 'height', 'thickness'),
                      'DOOR': ('width', 'height', 'prompt'),
                      'WINDOW': ('width', 'height'),
                      'LAMP': ('color', 'strength', 'radius')}.get(s.kind, ('collision',))
            for field in fields:
                box.prop(s, field)
        box = layout.box()
        for field in ('name', 'author', 'licence'):
            box.prop(context.scene.sare, field)
        row = layout.row(align=True)
        row.operator('sare.check', icon='CHECKMARK')
        row.operator('sare.export', icon='EXPORT')


CLASSES = (SareObject, SareScene, SARE_OT_add_room, SARE_OT_add_door, SARE_OT_add_window,
           SARE_OT_add_lamp, SARE_OT_add_example, SARE_OT_check, SARE_OT_export,
           SARE_PT_interior)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Object.sare = PointerProperty(type=SareObject)
    bpy.types.Scene.sare = PointerProperty(type=SareScene)
    bpy.app.handlers.depsgraph_update_post.append(_changed)


def unregister():
    bpy.app.handlers.depsgraph_update_post.remove(_changed)
    if bpy.app.timers.is_registered(_refresh):
        bpy.app.timers.unregister(_refresh)
    del bpy.types.Scene.sare
    del bpy.types.Object.sare
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
