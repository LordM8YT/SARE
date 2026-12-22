"""Builds the SARE RP Port Meridian world (content/sare-rp-meridian).

    pip install numpy scipy shapely pillow
    python3 tools/studio/meridian/build.py                 # the whole world
    python3 tools/studio/meridian/build.py ground downtown # only these parts

MERIDIAN_OUT=/some/folder/sare-rp-meridian writes it somewhere else.
"""
import importlib
import multiprocessing
import os
import shutil
import sys
import time

import kit
import plan

PARTS = ['backdrop', 'ground', 'downtown', 'shore', 'homes', 'works', 'street', 'places']

SLOWEST_FIRST = ['ground', 'homes', 'downtown', 'works', 'shore', 'places', 'backdrop']


def part(name):
    start = time.time()
    world = kit.World()
    importlib.import_module(name).build(world)
    print(f'{name}: {time.time() - start:.1f} s', flush=True)
    return world


def main():
    wanted = [a for a in sys.argv[1:] if not a.startswith('-')] or PARTS
    shutil.rmtree(kit.OUT, ignore_errors=True)
    os.makedirs(kit.OUT)
    names = [n for n in PARTS if (n in wanted or n == 'backdrop') and os.path.isfile(os.path.join(kit.HERE, n + '.py'))]
    world = kit.World()
    # Parts do not depend on each other, so they are made side by side, slowest
    # first. The street comes last: trees and cars keep out of what is there.
    first = [n for n in SLOWEST_FIRST if n in names]
    with multiprocessing.get_context('fork').Pool(4) as pool:
        made = dict(zip(first, pool.map(part, first, chunksize=1)))
    for name in names:
        if name in made:
            world.join(made[name])
    if 'street' in names:
        start = time.time()
        importlib.import_module('street').build(world)
        print(f'street: {time.time() - start:.1f} s', flush=True)
    x, y = 160.0, -35.0
    spawn = (x, y, plan.height(x, y) + 0.4)
    backdrop = 'models/backdrop.gltf'
    # Clear afternoon light in Studio and alone; servers run their own clock.
    settings = {'hour': 16, 'weather': 'clear', 'fog': 0.42,
                'look': {'exposure': 1.0, 'contrast': 1.12, 'saturation': 1.12, 'warmth': 0.12, 'bloom': 1.0,
                         'vignette': 0.08}}
    world.write(settings, spawn, backdrop)
    world.report()
    if len(wanted) == len(PARTS):
        for extra in ('radar', 'server'):
            if os.path.isfile(os.path.join(kit.HERE, extra + '.py')):
                importlib.import_module(extra).write(world)


if __name__ == '__main__':
    main()
