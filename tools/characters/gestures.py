"""What people do with their hands: working at a counter, carrying, picking
things up and more. Made with numbers instead of motion capture: a gesture says
where the hands, feet and back are at any moment, and the limbs follow.

Places are metres in front of a person who stands at 0, 0 and looks along +Z,
with +X to their left. `GESTURES` has them all; the names are the ones in
native/crates/scene/src/character.rs (`GESTURES`).
"""
import numpy as np
from scipy.spatial.transform import Rotation as R

from motion import between

SIDES = (('Left', 1), ('Right', -1))
# How far hands turn in from the rest pose when the arms hang, in degrees.
HAND_TURN = 35
FINGERS = [f'{f}{k}' for f in ('Index', 'Middle', 'Ring', 'Pinky') for k in '123']


def unit(v):
    v = np.array(v, float)
    return v / np.linalg.norm(v)


def frame_of(ahead, normal):
    """The turn that lays X, Y, Z along `normal` x `ahead`, `normal`, `ahead`."""
    ahead = unit(ahead)
    normal = unit(np.array(normal, float) - ahead * (np.array(normal, float) @ ahead))
    return R.from_matrix(np.stack([np.cross(normal, ahead), normal, ahead], 1))


class Hand:
    """Where a wrist is, which way the fingers point and the palm faces."""
    def __init__(self, at, fingers=(0, 0, 1), palm=(0, -1, 0), grip=1.0, elbow=None):
        self.at, self.fingers, self.palm, self.grip = np.array(at, float), fingers, palm, grip
        self.elbow = elbow


class Pose:
    def __init__(self, left=None, right=None, hips=(0, 0, 0), turn=(0, 0, 0), spine=(0, 0, 0), head=(0, 0, 0),
                 left_foot=None, right_foot=None, seat=None):
        """Hands that are None hang down. `seat` is how high the hips are when a
        chair decides it. `hips` moves them from where they
        rest and `turn`, `spine` and `head` bend, in degrees, forwards, to the
        left and sideways. A foot is its place, how far its heel is up in
        degrees and which way the knee points."""
        self.hands = {'Left': left, 'Right': right}
        self.hips, self.turn, self.spine, self.head = (np.array(v, float) for v in (hips, turn, spine, head))
        self.seat = seat
        self.feet = {'Left': left_foot, 'Right': right_foot}


class Body:
    def __init__(self, bones, parents, heads, curl):
        self.bones, self.parents, self.curl = bones, parents, curl
        self.at = {b: heads[i] for i, b in enumerate(bones)}
        self.rest = {}
        for side, _ in SIDES:
            hand = self.at[side + 'Hand']
            index, little = (self.at[f'{side}Hand{f}1'] - hand for f in ('Index', 'Pinky'))
            palm = np.cross(index, little)
            self.rest[side] = frame_of(self.at[side + 'HandMiddle1'] - hand, palm if palm[1] < 0 else -palm)

    def bend(self, start, end, a, b, towards):
        """Where the elbow or knee between two points is."""
        line = end - start
        far = np.clip(np.linalg.norm(line), abs(a - b) + 1e-4, (a + b) * 0.9995)
        way = unit(line)
        out = np.array(towards, float)
        out = unit(out - way * (out @ way))
        cos = (a * a + far * far - b * b) / (2 * a * far)
        return start + way * a * cos + out * a * np.sqrt(max(1 - cos * cos, 0)), start + way * far

    def world(self, pose):
        at = self.at
        hips = at['Hips'] + [0, -0.012, 0] + pose.hips
        if pose.seat:
            hips[1] = pose.seat
        world = {'Hips': R.from_euler('xyz', pose.turn, degrees=True)}
        whole = R.from_euler('xyz', pose.turn + pose.spine, degrees=True)
        for k, bone in enumerate(('Spine', 'Spine1', 'Spine2')):
            world[bone] = R.from_euler('xyz', pose.turn + pose.spine * (k + 1) / 3, degrees=True)
        world['Neck'] = whole * R.from_euler('xyz', pose.head * 0.4 + [2, 0, 0], degrees=True)
        world['Head'] = whole * R.from_euler('xyz', pose.head, degrees=True)
        spots = {'Hips': hips}
        for bone, parent in (('Spine', 'Hips'), ('Spine1', 'Spine'), ('Spine2', 'Spine1')):
            spots[bone] = spots[parent] + world[parent].apply(at[bone] - at[parent])
        for side, out in SIDES:
            hand = pose.hands[side]
            collar = spots['Spine2'] + whole.apply(at[side + 'Shoulder'] - at['Spine2'])
            line = at[side + 'Arm'] - at[side + 'Shoulder']
            if hand is None:
                world[side + 'Shoulder'] = whole * between(line, line + [0, -0.012, 0])
                for bone, end, way in (('Arm', 'ForeArm', [out * 0.21, -1, -0.06]), ('ForeArm', 'Hand', [out * 0.03, -1, 0.24])):
                    world[side + bone] = whole * between(at[side + end] - at[side + bone], np.array(way))
                along = unit(world[side + 'ForeArm'].apply(at[side + 'Hand'] - at[side + 'ForeArm']))
                world[side + 'Hand'] = R.from_rotvec(along * np.radians(out * HAND_TURN)) * world[side + 'ForeArm']
                world[side + 'ForeArm'] = R.from_rotvec(along * np.radians(out * HAND_TURN / 2)) * world[side + 'ForeArm']
                continue
            # The shoulder follows the hand a little.
            to = whole.inv().apply(hand.at - collar)
            world[side + 'Shoulder'] = whole * between(line, unit(line) + unit(to) * 0.22)
            shoulder = collar + world[side + 'Shoulder'].apply(line)
            upper, fore = at[side + 'ForeArm'] - at[side + 'Arm'], at[side + 'Hand'] - at[side + 'ForeArm']
            hint = hand.elbow if hand.elbow is not None else (out * 0.55, -1, -0.45)
            elbow, wrist = self.bend(shoulder, hand.at, np.linalg.norm(upper), np.linalg.norm(fore), whole.apply(hint))
            world[side + 'Arm'] = whole * between(upper, whole.inv().apply(elbow - shoulder))
            straight = world[side + 'Arm'] * between(fore, world[side + 'Arm'].inv().apply(wrist - elbow))
            turned = frame_of(hand.fingers, hand.palm) * self.rest[side].inv()
            # The forearm takes most of the hand's twist, as real ones do.
            along = unit(wrist - elbow)
            twist = (turned * straight.inv()).as_quat()
            angle = 2 * np.arctan2(twist[:3] @ along, twist[3])
            angle = (angle + np.pi) % (2 * np.pi) - np.pi
            world[side + 'ForeArm'] = R.from_rotvec(along * angle * 0.6) * straight
            world[side + 'Hand'] = turned
        for side, out in SIDES:
            foot = pose.feet[side] or (at[side + 'Foot'] * [0.62, 1, 1], 0, (out * 0.12, 0, 1))
            place, heel, knee = foot
            hip = hips + world['Hips'].apply(at[side + 'UpLeg'] - at['Hips'])
            thigh, shin = at[side + 'Leg'] - at[side + 'UpLeg'], at[side + 'Foot'] - at[side + 'Leg']
            joint, ankle = self.bend(hip, np.array(place, float), np.linalg.norm(thigh), np.linalg.norm(shin), knee)
            world[side + 'UpLeg'] = between(thigh, joint - hip)
            world[side + 'Leg'] = between(shin, ankle - joint)
            world[side + 'Foot'] = R.from_euler('yx', [out * 6, heel], degrees=True)
            # Toes stay on the floor when the heel is up.
            world[side + 'ToeBase'] = R.from_euler('yx', [out * 6, min(heel, 90) * 0.35], degrees=True)
        for i, bone in enumerate(self.bones):
            if bone not in world:
                turn = self.curl.get(bone, R.identity())
                hand = pose.hands['Left' if bone.startswith('Left') else 'Right']
                if hand is not None and any(bone.endswith(f) for f in FINGERS):
                    turn = R.from_rotvec(turn.as_rotvec() * hand.grip)
                world[bone] = world[self.bones[self.parents[i]]] * turn
        return hips, world

    def spot(self, pose, bone):
        """Where a bone ends up, and how it is turned."""
        hips, world = self.world(pose)
        i, chain = self.bones.index(bone), []
        while self.parents[i] >= 0:
            chain.append(i)
            i = self.parents[i]
        place = hips
        for i in reversed(chain):
            parent = self.bones[self.parents[i]]
            place = place + world[parent].apply(self.at[self.bones[i]] - self.at[parent])
        return place, world[bone]

    def clip(self, pose_at, seconds, rate=15):
        times = np.linspace(0, seconds, int(round(seconds * rate)) + 1)
        turns, place = [[] for _ in self.bones], []
        for t in times:
            hips, world = self.world(pose_at(t / seconds))
            for i, bone in enumerate(self.bones):
                parent = self.parents[i]
                own = world[bone] if parent < 0 else world[self.bones[parent]].inv() * world[bone]
                turns[i].append(own.as_quat())
            place.append(hips)
        return times, [np.array(q) for q in turns], np.array(place)


def wave(t, times=1, shift=0.0):
    return np.sin(2 * np.pi * (t * times + shift))


def rise(t, start, end):
    """0 before `start`, 1 after `end`, softly in between."""
    x = np.clip((t - start) / (end - start), 0, 1)
    return x * x * (3 - 2 * x)


def tap(t, times, shift=0.0):
    """Quick little pushes: 0 most of the time, 1 at the bottom."""
    return max(wave(t, times, shift), 0) ** 3


def mix(a, b, share):
    return np.array(a, float) * (1 - share) + np.array(b, float) * share


def idle(t):
    """At ease: breathing, and the weight drifts from one foot to the other."""
    slow, breath = wave(t), wave(t, 2)
    return Pose(hips=(0.012 * slow, -0.002 * breath, 0), turn=(0, 2 * slow, 1.2 * slow),
                spine=(0.2 - breath, -2 * slow, -1.8 * slow), head=(0.8 + breath, 5 * slow, 0))


def work(t):
    """Busy hands on a counter or a workbench."""
    a, b = wave(t, 2), wave(t, 3, 0.2)
    return Pose(Hand((0.15 + 0.05 * a, 1.09 + 0.015 * b, 0.42 + 0.04 * b), (-0.35, -0.25, 1), (-0.4, -1, 0), 1.6),
                Hand((-0.13 - 0.06 * b, 1.10 + 0.02 * a, 0.40 - 0.05 * a), (0.35, -0.3, 1), (0.4, -1, 0), 1.8),
                spine=(11 + a, 3 * b, 0), head=(17, 5 * a, 0))


def typing(t):
    left, right = (tap(t, 7, s) + tap(t, 5, s + 0.3) for s in (0, 0.45))
    return Pose(Hand((0.12 + 0.01 * wave(t, 2), 1.12 - 0.012 * left, 0.40), (-0.2, -0.22 - 0.1 * left, 1), (0, -1, 0), 1.3),
                Hand((-0.12 + 0.025 * wave(t, 1), 1.12 - 0.012 * right, 0.40), (0.2, -0.22 - 0.1 * right, 1), (0, -1, 0), 1.3),
                spine=(7, 0, 0), head=(12 + 5 * wave(t, 1), 4 * wave(t, 1, 0.25), 0))


def operate(t):
    """One hand on a lever, the other pushes the buttons of a machine."""
    pull = rise(t, 0.08, 0.3) - rise(t, 0.5, 0.75)
    push = tap(t, 4, 0.1)
    return Pose(Hand((0.17, 1.22, 0.42 + 0.05 * push), (-0.1, 0.35, 1), (-0.1, -0.5, 1), 0.7),
                Hand((-0.24, 1.33 - 0.24 * pull, 0.46 - 0.05 * pull), (0.2, 0.3, 1), (0.3, -1, 0.2), 3.2),
                spine=(5 + 5 * pull, -4 * pull, 0), head=(10 + 6 * pull, -8 + 14 * rise(t, 0.4, 0.55) - 14 * rise(t, 0.85, 1), 0))


def carry(t):
    sway = 0.006 * wave(t)
    hands = [Hand((out * 0.24, 1.03 + sway, 0.29), (-out * 0.1, -0.05, 1), (-out, 0.3, 0), 0.8) for _, out in SIDES]
    return Pose(*hands, spine=(-3, 0, 0), head=(5, 0, 0))


def haul(t):
    """Arms still, for something heavy that hangs from a hand."""
    return Pose(spine=(1, 0, -3 + 0.5 * wave(t)))


def lift(t):
    """Down to the floor for something with both hands, and up with it."""
    down = rise(t, 0, 0.42) - rise(t, 0.55, 1)
    held = rise(t, 0.42, 0.55)
    hands = [Hand(mix(mix((out * 0.27, 0.93, 0.16), (out * 0.24, 1.03, 0.29), held), (out * 0.2, 0.29, 0.44), down),
                  mix((0, -0.7, 0.7), (-out * 0.12, -0.6, 1), down), (-out, 0.2, 0), 1.0) for _, out in SIDES]
    feet = [((out * 0.15, 0.075, 0.03 - 0.10 * (out < 0)), 22 * down * (out < 0), (out * 0.3, 0, 1)) for _, out in SIDES]
    return Pose(*hands, hips=(0, -0.42 * down, -0.13 * down), turn=(24 * down, 0, 0), spine=(30 * down, 0, 0),
                head=(-14 * down + 8, 0, 0), left_foot=feet[0], right_foot=feet[1])


def give(t):
    out = rise(t, 0.1, 0.4) - rise(t, 0.62, 1)
    return Pose(None, Hand(mix((-0.27, 0.9, 0.12), (-0.10, 1.18, 0.52), out), mix((0, -0.8, 0.5), (0.15, 0.05, 1), out),
                           mix((1, 0, 0), (0.3, 1, 0), out), 1.0),
                spine=(5 * out, 6 * out, 0), head=(7 * out, 0, 0))


KNEEL = dict(left_foot=((0.12, 0.075, 0.30), 0, (0.15, 0, 1)), right_foot=((-0.13, 0.13, -0.42), 55, (-0.1, -0.3, 1)),
             hips=(0, -0.50, -0.03))


def kneel(t):
    """On one knee, both hands busy with something low."""
    a, b = wave(t, 2), wave(t, 3, 0.3)
    return Pose(Hand((0.10 + 0.02 * b, 0.55 + 0.02 * a, 0.52), (-0.3, -0.1, 1), (-0.8, -0.6, 0), 2.0),
                Hand((-0.12 + 0.05 * a, 0.58 + 0.05 * b, 0.50 - 0.03 * a), (0.4, 0, 1), (0.6, -0.8, 0), 3.0),
                turn=(6, 0, 0), spine=(22 + 2 * a, 3 * b, 0), head=(8, 5 * b, 0), **KNEEL)


def pump(t):
    """Both hands on the chest of somebody on the ground."""
    press = 0.5 - 0.5 * np.cos(2 * np.pi * t * 4)
    y = 0.42 - 0.05 * press
    return Pose(Hand((0.02, y + 0.03, 0.50), (-0.6, -0.2, 0.8), (0, -1, 0), 0.5, (1, 0.2, 0)),
                Hand((-0.02, y, 0.49), (0.6, -0.2, 0.8), (0, -1, 0), 0.5, (-1, 0.2, 0)),
                hips=(0, -0.50 - 0.02 * press, 0.02), turn=(18, 0, 0), spine=(30 + 4 * press, 0, 0), head=(5, 0, 0),
                left_foot=((0.13, 0.13, -0.42), 55, (0.15, -0.3, 1)), right_foot=((-0.13, 0.13, -0.42), 55, (-0.15, -0.3, 1)))


def write(t):
    """A clipboard on the left arm and a pen in the right hand."""
    a, b = wave(t, 5), wave(t, 1)
    down = rise(t, 0.0, 0.1) - rise(t, 0.75, 0.9)
    return Pose(Hand((0.13, 1.17, 0.27), (-0.75, 0.05, 0.6), (-0.15, 1, -0.35), 0.2),
                Hand((-0.10 + 0.03 * b + 0.006 * a, 1.27 + 0.03 * (1 - down) + 0.006 * wave(t, 7), 0.29), (0.75, -0.35, 0.6), (0.5, -0.8, -0.3), 2.2),
                spine=(2, 0, 0), head=(24 - 14 * (1 - down), 4 * b, 0))


def text(t):
    """Looking down at a phone, the thumb at work."""
    return Pose(None, Hand((-0.10, 1.24 + 0.004 * wave(t, 5), 0.29), (0.35, 0.65, 0.62), (0.25, 0.55, -0.8), 1.7, (-0.25, -1, -0.3)),
                spine=(2, 2, 0), head=(23 + 2 * wave(t), 5, 0))


def call(t):
    return Pose(None, Hand((-0.155, 1.60 + 0.004 * wave(t), 0.105), (0.03, 0.85, -0.5), (0.95, 0.0, 0.1), 1.8, (-0.55, -1, 0.35)),
                spine=(0, 3 * wave(t), 0), head=(4 + 4 * wave(t, 2), 5 * wave(t, 1, 0.3), 4))


def drink(t):
    """Up to the mouth now and then: a cup, a bottle or something to eat."""
    up = rise(t, 0.12, 0.3) - rise(t, 0.55, 0.75)
    return Pose(None, Hand(mix((-0.16, 1.18, 0.30), (-0.115, 1.525, 0.165), up), mix((0.45, 0.1, 1), (0.85, 0.45, 0.35), up),
                           mix((1, 0, -0.4), (0.35, -0.1, -1), up), 2.2, mix((-0.35, -1, -0.3), (-0.8, -0.8, 0.2), up)),
                head=(4 - 12 * up, 0, 0))


def hands_up(t):
    s = 0.008 * wave(t)
    return Pose(*[Hand((out * 0.36, 1.83 + s, 0.06), (-out * 0.05, 1, 0), (0, 0, 1), 0.6, (out, -0.6, -0.1)) for _, out in SIDES],
                head=(0, 5 * wave(t), 0))


def cuffed(t):
    s = 0.006 * wave(t)
    return Pose(Hand((0.05, 1.00 + s, -0.17), (-0.4, -1, 0), (0, 0, -1), 1.3, (1, -0.4, -0.7)),
                Hand((-0.05, 1.02 + s, -0.19), (0.4, -1, 0), (0, 0, -1), 1.3, (-1, -0.4, -0.7)),
                spine=(4, 0, 0), head=(10, 3 * wave(t), 0))


def hello(t):
    side = wave(t, 3)
    return Pose(None, Hand((-0.38 - 0.06 * side, 1.66, 0.20), (-0.35 * side, 1, 0.1), (0, 0, 1), 0.3, (-0.7, -1, -0.1)),
                head=(0, 0, -2))


def point(t):
    return Pose(None, Hand((-0.17, 1.46 + 0.004 * wave(t), 0.60), (0.05, 0.02, 1), (0.8, -0.6, 0), 1.6), spine=(0, 5, 0))


def hammer(t):
    x = (t * 3) % 1
    up = rise(x, 0.0, 0.55) - rise(x, 0.62, 0.8)
    return Pose(Hand((0.15, 1.09, 0.42), (-0.6, -0.2, 0.8), (0, -1, 0), 1.8),
                Hand((-0.13, 1.16 + 0.30 * up, 0.42 - 0.14 * up), (0.1, -0.1 + 0.9 * up, 1), (1, 0, 0), 3.2),
                spine=(12 - 4 * up, 0, 0), head=(16, 0, 0))


def crossed(t):
    s = 0.004 * wave(t)
    return Pose(Hand((-0.11, 1.27 + s, 0.235), (-1, 0.12, -0.15), (0, -0.25, -1), 1.0, (0.7, -1, 0.1)),
                Hand((0.10, 1.22 + s, 0.27), (1, 0.18, -0.2), (0, -0.25, -1), 1.0, (-0.7, -1, 0.1)),
                spine=(-2, 0, 0), head=(2, 5 * wave(t), 0))


def knock(t):
    hit = tap(t, 4)
    out = rise(t, 0, 0.12) - rise(t, 0.88, 1)
    return Pose(None, Hand(mix((-0.27, 0.95, 0.12), (-0.14, 1.42, 0.38 + 0.07 * hit), out), mix((0, -1, 0.3), (0, 0.6, 0.8), out),
                           mix((1, 0, 0), (0.2, -0.8, 0.6), out), 3.2))


def salute(t):
    up = rise(t, 0, 0.2) - rise(t, 0.8, 1)
    return Pose(None, Hand(mix((-0.27, 0.95, 0.1), (-0.20, 1.70, 0.13), up), mix((0, -1, 0.1), (0.85, 0.5, 0.1), up),
                           mix((1, 0, 0), (0.2, -0.75, 0.6), up), 0.2, (-1, -0.5, 0)), spine=(-2 * up, 0, 0))


def clap(t):
    gap = 0.5 + 0.5 * np.cos(2 * np.pi * t * 5)
    return Pose(*[Hand((out * (0.045 + 0.10 * gap), 1.25, 0.32), (-out * 0.25, 0.55, 1), (-out, 0, 0.1), 0.4) for _, out in SIDES],
                head=(4, 0, 0))


def drive(t):
    """At the wheel of a car, leaning back. The wheel's middle is 0.88 up and
    0.47 ahead (tools/vehicles puts it there); the feet are over its floor."""
    s = 0.004 * wave(t)
    hands = [Hand((out * 0.165, 0.90 + s * out, 0.425), (-out * 0.15, 0.45, 1), (-out, -0.15, 0.1), 2.6, (out * 0.5, -1, -0.1))
             for _, out in SIDES]
    return Pose(*hands, hips=(0, 0, -0.02), seat=0.63, turn=(-23, 0, 0), spine=(-3 + wave(t, 2) * 0.4, 0, 0), head=(22, 3 * wave(t), 0),
                left_foot=((0.13, 0.41, 0.76), -28, (0.25, 1, 0)), right_foot=((-0.09, 0.41, 0.80), -28, (-0.12, 1, 0)))


# Name: what it is and how many seconds it takes.
GESTURES = {
    'idle': (idle, 6.0),
    'work': (work, 4.0), 'type': (typing, 4.0), 'operate': (operate, 4.0), 'carry': (carry, 3.0), 'haul': (haul, 3.0),
    'pickup': (lift, 1.6), 'give': (give, 1.6), 'kneel': (kneel, 4.0), 'cpr': (pump, 2.2), 'write': (write, 4.0),
    'phone': (text, 4.0), 'call': (call, 5.0), 'drink': (drink, 5.0), 'handsup': (hands_up, 4.0),
    'cuffed': (cuffed, 4.0), 'wave': (hello, 2.0), 'point': (point, 3.0), 'hammer': (hammer, 2.4),
    'armscrossed': (crossed, 5.0), 'knock': (knock, 1.6), 'salute': (salute, 2.0), 'clap': (clap, 2.0), 'drive': (drive, 6.0),
}


def gestures(body):
    return {name: body.clip(pose, seconds) for name, (pose, seconds) in GESTURES.items()}
