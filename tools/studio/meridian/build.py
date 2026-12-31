"""Builds the SARE RP Port Meridian world (content/sare-rp-meridian).

    pip install numpy scipy shapely pillow
    python3 tools/studio/meridian/build.py                 # the whole world
    python3 tools/studio/meridian/build.py ground downtown # only these parts
    python3 tools/studio/meridian/build.py --update street # make these again, keep
                                                           # the rest of the last build

MERIDIAN_OUT=/some/folder/sare-rp-meridian writes it somewhere else.
"""
import importlib
import multiprocessing
import os
import pickle
import shutil
import sys
import time

import kit
import plan
import settle

PARTS = ['backdrop', 'ground', 'downtown', 'shore', 'homes', 'works', 'quarry', 'street', 'places']

SLOWEST_FIRST = ['ground', 'homes', 'downtown', 'works', 'shore', 'places', 'quarry', 'backdrop']


KEPT = kit.OUT.rstrip('/') + '.parts'       # every part's objects, for --update


def part(name, world=None):
    """Build one part. The street gets the world so far, to keep clear of it."""
    start = time.time()
    world = world or kit.World()
    importlib.import_module(name).build(world)
    print(f'{name}: {time.time() - start:.1f} s', flush=True)
    if name != 'street':
        with open(os.path.join(KEPT, name), 'wb') as f:
            pickle.dump(world, f)
    return world


def kept(name):
    with open(os.path.join(KEPT, name), 'rb') as f:
        return pickle.load(f)


def main():
    wanted = [a for a in sys.argv[1:] if not a.startswith('-')] or PARTS
    update = '--update' in sys.argv
    if not update:
        shutil.rmtree(kit.OUT, ignore_errors=True)
        shutil.rmtree(KEPT, ignore_errors=True)
    os.makedirs(kit.OUT, exist_ok=True)
    os.makedirs(KEPT, exist_ok=True)
    names = [n for n in PARTS if n in wanted or n == 'backdrop' or update]
    world = kit.World()
    # Parts do not depend on each other, so they are made side by side, slowest
    # first. The street comes last: trees and cars keep out of what is there.
    first = [n for n in SLOWEST_FIRST if n in names and (n in wanted or not update)]
    with multiprocessing.get_context('fork').Pool(4) as pool:
        made = dict(zip(first, pool.map(part, first, chunksize=1)))
    for name in names:
        if name != 'street':
            world.join(made.get(name) or kept(name))
    if 'street' in names:
        part('street', world)
    settle.settle(world)
    x, y = 160.0, -35.0
    spawn = (x, y, plan.height(x, y) + 0.4)
    backdrop = 'models/backdrop.glb'
    # Clear afternoon light in Studio and alone; servers run their own clock.
    settings = {'hour': 16, 'weather': 'clear', 'fog': 0.42,
                'look': {'exposure': 1.0, 'contrast': 1.12, 'saturation': 1.12, 'warmth': 0.12, 'bloom': 1.0,
                         'vignette': 0.08}}
    world.write(settings, spawn, backdrop)
    shutil.copy(os.path.join(kit.HERE, 'cover.png'), kit.OUT)
    world.report()
    if len(names) == len(PARTS):
        for extra in ('radar', 'server'):
            importlib.import_module(extra).write(world)


if __name__ == '__main__':
    main()
