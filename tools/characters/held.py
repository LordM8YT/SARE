"""Things people hold, each fixed to the bone that carries it. The names are
the ones in native/crates/scene/src/character.rs (`HELD`)."""
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from gestures import GESTURES, Pose, frame_of
from human import Glb, Part

FURNITURE = Path(__file__).parent.parent / 'furniture/models'
# Where each colour is on the picture of small things, in shares of it.
COLOURS = {'black': (0, 0), 'screen': (1, 0), 'paper': (2, 0), 'lid': (3, 0), 'leather': (0, 1), 'metal': (1, 1), 'money': (2, 1)}


def colours(size=188):
    """Plain squares for small things, a phone's screen and a bank note."""
    image, rough = Image.new('RGB', (size, size)), Image.new('L', (size, size), 150)
    draw, dull = ImageDraw.Draw(image), ImageDraw.Draw(rough)
    c = size // 4
    fill = {'black': ((22, 22, 24), 90), 'screen': ((38, 92, 160), 40), 'paper': ((150, 108, 72), 210), 'lid': ((236, 234, 228), 120),
            'leather': ((46, 30, 22), 130), 'metal': ((170, 170, 172), 70), 'money': ((178, 196, 168), 220)}
    for name, (rgb, shine) in fill.items():
        x, y = (v * c for v in COLOURS[name])
        draw.rectangle((x, y, x + c - 1, y + c - 1), fill=rgb)
        dull.rectangle((x, y, x + c - 1, y + c - 1), fill=shine)
    x, y = (v * c for v in COLOURS['screen'])
    draw.rectangle((x + 4, y + 4, x + c - 5, y + 10), fill=(240, 240, 245))
    for i in range(3):
        for k in range(4):
            draw.rectangle((x + 6 + i * 13, y + 15 + k * 8, x + 13 + i * 13, y + 20 + k * 8), fill=(235 - 50 * i, 120 + 30 * k, 90 + 60 * i))
    x, y = (v * c for v in COLOURS['money'])
    draw.rectangle((x + 4, y + 10, x + c - 5, y + c - 11), outline=(80, 112, 84), width=2)
    draw.ellipse((x + 17, y + 15, x + c - 18, y + c - 16), fill=(98, 128, 100))
    full = np.ones((size, size, 4), np.float32)
    full[..., :3] = np.asarray(image, np.float32) / 255
    return full, np.asarray(rough, np.float32) / 255


def square(colour, u, v):
    at = np.array(COLOURS[colour], float)
    return (at + 0.04 + 0.92 * np.stack([u, v], -1)) / 4


def block(size, colour, top=None, at=(0, 0, 0)):
    """A box with its middle at `at`; `top` is the colour of its +Y side."""
    points, uvs, faces = [], [], []
    for axis in range(3):
        for sign in (1, -1):
            a, b = [(1, 2), (2, 0), (0, 1)][axis]
            corner = np.zeros((4, 3))
            corner[:, axis] = sign
            corner[:, a], corner[:, b] = np.array([-1, 1, 1, -1]) * sign, [-1, -1, 1, 1]
            faces += [[len(points) + k for k in f] for f in ((0, 1, 2), (0, 2, 3))]
            points += (corner * np.array(size) / 2 + at).tolist()
            u, v = (corner[:, 0], -corner[:, 2]) if axis == 1 else (corner[:, a], -corner[:, b])
            uvs += square(top if top and axis == 1 and sign > 0 else colour, u / 2 + 0.5, 0.5 - v / 2).tolist()
    return np.array(points), np.array(uvs), np.array(faces)


def round_thing(rings, sides=14):
    """Rings of (height, radius, colour) around the Y axis, closed at both ends."""
    points, uvs, faces = [], [], []
    angle = np.linspace(0, 2 * np.pi, sides, endpoint=False)
    for (y0, r0, colour), (y1, r1, _) in zip(rings, rings[1:]):
        n = len(points)
        for y, r, v in ((y0, r0, 0.0), (y1, r1, 1.0)):
            points += np.stack([np.sin(angle) * r, np.full(sides, y), np.cos(angle) * r], 1).tolist()
            uvs += square(colour, angle / 7, np.full(sides, v)).tolist()
        for i in range(sides):
            k = (i + 1) % sides
            faces += [[n + i, n + k, n + sides + k], [n + i, n + sides + k, n + sides + i]]
    return np.array(points), np.array(uvs), np.array(faces)


def together(*things):
    points, uvs, faces = zip(*things)
    start = np.cumsum([0] + [len(p) for p in points])
    return np.concatenate(points), np.concatenate(uvs), np.concatenate([f + s for f, s in zip(faces, start)])


def model(name):
    """The mesh and the pictures of a piece of furniture."""
    import io
    glb = Glb(FURNITURE / f'{name}.glb')
    doc = glb.json
    node = next(n for n in doc['nodes'] if n['name'].startswith('NOCOL_'))
    part, = doc['meshes'][node['mesh']]['primitives']
    material = doc['materials'][part['material']]

    def picture(info, mode):
        view = doc['bufferViews'][doc['images'][doc['textures'][info['index']]['source']]['bufferView']]
        data = glb.bin[view.get('byteOffset', 0):][:view['byteLength']]
        return np.asarray(Image.open(io.BytesIO(data)).convert(mode), np.float32) / 255
    a = part['attributes']
    mesh = glb.read(a['POSITION']).astype(float), glb.read(a['TEXCOORD_0']).astype(float), glb.read(part['indices']).reshape(-1, 3).astype(int)
    return mesh, picture(material['pbrMetallicRoughness']['baseColorTexture'], 'RGBA'), picture(material['normalTexture'], 'RGB'), \
        picture(material['pbrMetallicRoughness']['metallicRoughnessTexture'], 'RGB')[..., 1]


def held(human, body, atlas, thin):
    """Every thing as a part of the character, by name."""
    plain, dull = colours()
    out, spots = {}, iter([(604, 1034), (812, 1034), (604, 1240), (812, 1240), (604, 1446)])
    small = []

    def add(name, mesh, bone, pose, middle, ahead, up, share=1, pictures=None, size=1.0):
        """Put `mesh` where it is seen in `pose`: its own middle at `middle`,
        +Z along `ahead` and +Y along `up`. The bone keeps it there."""
        points, uvs, faces = mesh
        points = (points - (points.min(0) + points.max(0)) / 2) * size
        points = frame_of(ahead, up).apply(points) + middle
        place, turned = body.spot(pose, bone)
        i = human.bones.index(bone)
        points = turned.inv().apply(points - place) + human.heads[i]
        joints = np.zeros((len(points), 4), int)
        joints[:, 0] = i
        weights = np.tile([1.0, 0, 0, 0], (len(points), 1))
        part = thin(Part(name, points, uvs, faces, joints, weights, None), share)
        if pictures:
            colour, normal, rough = pictures
            colour = colour.copy()
            colour[..., 3] = 1
            atlas.add(part, next(spots), (200, 200), colour, normal, rough)
        else:
            small.append(part)
        out[name] = part

    def in_hand(gesture, t, side='Right', out_=0.09, off=0.035):
        """A pose, and the place in its fist with the hand's own directions."""
        pose = GESTURES[gesture][0](t)
        hand = pose.hands[side]
        at, _ = body.spot(pose, side + 'Hand')
        turn = frame_of(hand.fingers, hand.palm).as_matrix()
        across, palm, fingers = turn.T
        return pose, at + fingers * out_ + palm * off, across, palm, fingers
    mesh, *pictures = model('cardboard-box')
    add('box', mesh, 'Spine2', GESTURES['carry'][0](0), (0, 1.09, 0.385), (0, 0, 1), (0, 1, 0), 1, pictures, 0.92)
    mesh, *pictures = model('clipboard')
    pose, at, _, palm, fingers = in_hand('write', 0.5, 'Left', 0.10, 0.03)
    add('clipboard', mesh, 'LeftHand', pose, at + (0.03, 0.03, 0.05), (0, 0.45, 1), (0, 1, -0.45), 0.12, pictures, 0.9)
    pose, at, across, palm, fingers = in_hand('phone', 0, out_=0.10, off=0.028)
    phone = together(block((0.074, 0.009, 0.152), 'black'), block((0.068, 0.0012, 0.144), 'black', 'screen', (0, 0.005, 0)))
    add('phone', phone, 'RightHand', pose, at, fingers, palm)
    pose, at, across, palm, fingers = in_hand('drink', 0)
    cup = round_thing([(0, 0, 'paper'), (0, 0.029, 'paper'), (0.095, 0.038, 'lid'), (0.097, 0.041, 'lid'), (0.108, 0.038, 'lid'), (0.108, 0, 'lid')])
    add('cup', cup, 'RightHand', pose, at + palm * 0.012, (0, 0, 1), (0, 1, 0))
    mesh, *pictures = model('wrench')
    pose, at, across, palm, fingers = in_hand('hammer', 0, off=0.03)
    up = across if across[1] > 0 else -across
    add('tool', mesh, 'RightHand', pose, at + up * 0.075, palm, up, 0.12, pictures)
    rest = Pose()
    hand, _ = body.spot(rest, 'RightHandMiddle1')
    mesh, *pictures = model('rubbish-bag')
    add('bag', mesh, 'RightHand', rest, hand + (-0.05, -0.235, 0), (0, 0, 1), (0, 1, 0), 0.2, pictures, 0.8)
    pose, at, across, palm, fingers = in_hand('give', 0.5, out_=0.14, off=0.035)
    add('cash', block((0.066, 0.012, 0.15), 'money'), 'RightHand', pose, at, fingers, palm)
    mesh, *pictures = model('croissant')
    pose, at, across, palm, fingers = in_hand('drink', 0)
    add('food', mesh, 'RightHand', pose, at + fingers * 0.045 + palm * 0.01, palm, fingers, 0.2, pictures, 0.8)
    case = together(block((0.10, 0.29, 0.42), 'leather'), block((0.102, 0.012, 0.422), 'metal', at=(0, 0.06, 0)),
                    block((0.02, 0.014, 0.13), 'black', at=(0, 0.185, 0)), block((0.02, 0.05, 0.014), 'black', at=(0, 0.165, 0.06)),
                    block((0.02, 0.05, 0.014), 'black', at=(0, 0.165, -0.06)))
    add('case', case, 'RightHand', rest, hand + (0, -0.17, 0), (0, 0, 1), (0, 1, 0))
    # All the small things use the whole of one small picture.
    start = 812, 1446
    atlas.put(start, plain, np.array((0.5, 0.5, 1), np.float32), dull)
    for part in small:
        part.uvs = (part.uvs * len(plain) + start) / len(atlas.colour)
    return out
