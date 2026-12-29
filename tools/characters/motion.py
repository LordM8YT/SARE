"""Move clips from one skeleton to another: every bone keeps the turn it had
from the source's rest pose, after the target's limbs are laid along the
source's."""
import numpy as np
from scipy.spatial.transform import Rotation as R

from human import Glb

# Target bone: source bone, for characters rigged by Meshy.
MESHY = {
    'Hips': 'Hips', 'Spine': 'Spine02', 'Spine1': 'Spine01', 'Spine2': 'Spine', 'Neck': 'neck', 'Head': 'Head',
    **{side + a: side + b for side in ('Left', 'Right') for a, b in (
        ('Shoulder', 'Shoulder'), ('Arm', 'Arm'), ('ForeArm', 'ForeArm'), ('Hand', 'Hand'),
        ('UpLeg', 'UpLeg'), ('Leg', 'Leg'), ('Foot', 'Foot'), ('ToeBase', 'ToeBase'))},
}
# Bones whose length is laid along the source's, and the bone at their end.
LIMBS = {side + a: side + b for side in ('Left', 'Right') for a, b in (
    ('Shoulder', 'Arm'), ('Arm', 'ForeArm'), ('ForeArm', 'Hand'), ('UpLeg', 'Leg'), ('Leg', 'Foot'))}

# How far hands turn in from the rest pose when the arms hang, in degrees.
HAND_TURN = 35


def between(a, b):
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    axis = np.cross(a, b)
    size = np.linalg.norm(axis)
    if size < 1e-8:
        return R.identity()
    return R.from_rotvec(axis / size * np.arctan2(size, a @ b))


class Clip:
    def __init__(self, path):
        glb = Glb(path)
        nodes = glb.json['nodes']
        self.names = {n.get('name'): i for i, n in enumerate(nodes)}
        parent = [None] * len(nodes)
        for i, n in enumerate(nodes):
            for c in n.get('children', []):
                parent[c] = i
        order, seen = [], set()

        def visit(i):
            if i in seen:
                return
            if parent[i] is not None:
                visit(parent[i])
            seen.add(i)
            order.append(i)
        for i in range(len(nodes)):
            visit(i)
        clip = glb.json['animations'][0]
        tracks = {}
        for c in clip['channels']:
            s = clip['samplers'][c['sampler']]
            tracks[c['target']['node'], c['target']['path']] = (glb.read(s['input'])[:, 0], glb.read(s['output']))
        self.times = max((t for t, _ in tracks.values()), key=len)
        n = len(self.times)

        def track(i, path, rest):
            if (i, path) not in tracks:
                return np.repeat([rest], n, 0)
            t, v = tracks[i, path]
            if len(t) == n:
                return v
            return np.stack([np.interp(self.times, t, v[:, k]) for k in range(v.shape[1])], 1)
        world = {}
        for i in order:
            node = nodes[i]
            m = np.zeros((n, 4, 4))
            m[:, 3, 3] = 1
            m[:, :3, :3] = R.from_quat(track(i, 'rotation', node.get('rotation', [0, 0, 0, 1]))).as_matrix()
            m[:, :3, :3] *= track(i, 'scale', node.get('scale', [1, 1, 1]))[:, None, :]
            m[:, :3, 3] = track(i, 'translation', node.get('translation', [0, 0, 0]))
            world[i] = m if parent[i] is None else world[parent[i]] @ m
        self.world = world
        skin = glb.json['skins'][0]
        inverse = glb.read(skin['inverseBindMatrices']).reshape(-1, 4, 4).transpose(0, 2, 1)
        self.rest = {j: np.linalg.inv(m) for j, m in zip(skin['joints'], inverse)}

    def turns(self, name):
        i = self.names[name]

        def pure(m):
            return R.from_matrix(m[..., :3, :3] / np.linalg.norm(m[..., :3, :3], axis=-2, keepdims=True))
        return pure(self.world[i]) * pure(self.rest[i]).inv()

    def at_rest(self, name):
        return self.rest[self.names[name]][:3, 3]


def retarget(clip, bones, parents, heads, curl=None, facing=0.0, step=1):
    """Local rotations per bone and the hips' places for a body whose bones all
    have no rotation at rest. `facing` turns the whole clip, in radians."""
    n = len(clip.times)
    turn = R.from_euler('y', facing)
    laid, world = {}, []
    for i, bone in enumerate(bones):
        if bone not in MESHY:
            # Fingers follow the hand, a little bent.
            local = curl.get(bone, R.identity()) if curl else R.identity()
            world.append(world[parents[i]] * local)
            continue
        source = MESHY[bone]
        if bone in LIMBS:
            end = LIMBS[bone]
            laid[bone] = between(heads[bones.index(end)] - heads[i], clip.at_rest(MESHY[end]) - clip.at_rest(source))
        elif bone.endswith('Hand'):
            laid[bone] = laid[bone.replace('Hand', 'ForeArm')]
        world.append(turn * clip.turns(source) * laid.get(bone, R.identity()))
    local = [w if p < 0 else world[p].inv() * w for w, p in zip(world, parents)]
    hips = clip.names['Hips']
    rest = clip.rest[hips][:3, 3]
    moved = clip.world[hips][:, :3, 3]
    size = heads[0][1] / rest[1]
    place = turn.apply(moved * size)
    place[:, 0] += heads[0][0]
    place[:, 2] += heads[0][2]
    return clip.times[::step], [np.broadcast_to(q.as_quat(), (n, 4))[::step] for q in local], place[::step]


def standing(bones, parents, heads, curl, seconds=6.0, rate=10):
    """At ease: arms down, breathing, and the weight drifting from one foot to
    the other while the feet stay where they are."""
    at = {b: heads[i] for i, b in enumerate(bones)}
    n = int(seconds * rate) + 1
    times = np.linspace(0, seconds, n)
    turns, place = [[] for _ in bones], []
    for t in times:
        slow, breath = np.sin(2 * np.pi * t / seconds), np.sin(2 * np.pi * t / seconds * 2)
        # Relaxed knees: the hips hang a little lower than in the rest pose.
        hips = at['Hips'] + [0.012 * slow, -0.012 - 0.002 * breath, 0]
        world = {'Hips': R.from_euler('yz', [2 * slow, 1.2 * slow], degrees=True)}
        world['Spine'] = R.from_euler('xz', [1.0, -0.6 * slow], degrees=True)
        world['Spine1'] = R.from_euler('xz', [0.5 - 0.6 * breath, -0.8 * slow], degrees=True)
        world['Spine2'] = R.from_euler('xz', [-0.5 - 1.0 * breath, -0.6 * slow], degrees=True)
        world['Neck'] = R.from_euler('xy', [2.0, 2 * slow], degrees=True)
        world['Head'] = R.from_euler('xy', [0.5, 5 * slow], degrees=True)
        for side, out in (('Left', 1), ('Right', -1)):
            chest = world['Spine2']
            for bone, end, way in (
                    ('Shoulder', 'Arm', at[side + 'Arm'] - at[side + 'Shoulder'] + [0, -0.012 + 0.004 * breath, 0]),
                    ('Arm', 'ForeArm', [out * (0.21 + 0.01 * breath), -1, -0.06]),
                    ('ForeArm', 'Hand', [out * 0.03, -1, 0.24 + 0.02 * slow])):
                lay = between(at[side + end] - at[side + bone], np.array(way, float))
                world[side + bone] = chest * lay
            # Palms face the thighs, not the back.
            along = world[side + 'ForeArm'].apply(at[side + 'Hand'] - at[side + 'ForeArm'])
            along /= np.linalg.norm(along)
            world[side + 'Hand'] = R.from_rotvec(along * np.radians(out * HAND_TURN)) * world[side + 'ForeArm']
            world[side + 'ForeArm'] = R.from_rotvec(along * np.radians(out * HAND_TURN / 2)) * world[side + 'ForeArm']
            hip = hips + world['Hips'].apply(at[side + 'UpLeg'] - at['Hips'])
            foot = at[side + 'Foot'] * [0.62, 1, 1]
            thigh = at[side + 'Leg'] - at[side + 'UpLeg']
            shin = at[side + 'Foot'] - at[side + 'Leg']
            a, b = np.linalg.norm(thigh), np.linalg.norm(shin)
            line = foot - hip
            far = min(np.linalg.norm(line), (a + b) * 0.9999)
            down = line / np.linalg.norm(line)
            ahead = np.array([out * 0.12, 0, 1.0])
            ahead -= down * (ahead @ down)
            ahead /= np.linalg.norm(ahead)
            cos = (a * a + far * far - b * b) / (2 * a * far)
            knee = hip + down * a * cos + ahead * a * np.sqrt(max(1 - cos * cos, 0))
            world[side + 'UpLeg'] = between(thigh, knee - hip)
            world[side + 'Leg'] = between(shin, foot - knee)
            world[side + 'Foot'] = world[side + 'ToeBase'] = R.from_euler('y', out * 6, degrees=True)
        for i, bone in enumerate(bones):
            if bone not in world:
                world[bone] = world[bones[parents[i]]] * curl.get(bone, R.identity())
            own = world[bone] if parents[i] < 0 else world[bones[parents[i]]].inv() * world[bone]
            turns[i].append(own.as_quat())
        place.append(hips)
    return times, [np.array(q) for q in turns], np.array(place)
