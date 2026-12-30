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
