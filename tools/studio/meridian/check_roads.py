"""Looks for anything that lies on or across a road of the built world, and for holes in it.

    python3 check_roads.py          (MERIDIAN_OUT picks the pack)
"""
import collections
import json
import os
import sys

import numpy as np

import kit
import plan
import settle


def main():
    with open(os.path.join(kit.OUT, 'layout.json'), encoding='utf-8') as f:
        world = type('World', (), {'nodes': json.load(f)['nodes']})
    points, names = [], []
    for road in plan.ROADS:
        c = plan.curve(road['points'], 4.0)[:, :2]
        d = np.gradient(c, axis=0)
        across = np.column_stack([-d[:, 1], d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None]
        half = plan.CLASSES[road['kind']][0] / 2
        for lane in (-0.75, -0.25, 0.25, 0.75):
            points.append(c + across * lane * half)
            names += [road['name']] * len(c)
    points = np.vstack(points)
    ground = plan.height(points[:, 0], points[:, 1])
    bad = collections.defaultdict(list)
    for name, (x, y), z, found in zip(names, points, ground, settle.heights(world, points)):
        if ((found > z + 0.35) & (found < z + 4.5)).any():
            bad[name, 'something lies on it'].append((round(x), round(y)))
        if not ((found > z - 0.3) & (found < z + 0.3)).any():
            bad[name, 'a hole in it'].append((round(x), round(y)))
    for (name, what), at in bad.items():
        print(f'{name}: {what}, {len(at)} places, first {at[:3]}')
    print(f'{len(points)} points on {len(plan.ROADS)} roads, {sum(map(len, bad.values()))} wrong')
    return bool(bad)


if __name__ == '__main__':
    sys.exit(main())
