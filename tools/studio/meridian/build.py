"""Builds the SARE RP Port Meridian world (content/sare-rp-meridian).

    pip install numpy scipy shapely pillow
    python3 tools/studio/meridian/build.py                 # the whole world
    python3 tools/studio/meridian/build.py ground downtown # only these parts

MERIDIAN_OUT=/some/folder/sare-rp-meridian writes it somewhere else.
"""
import importlib
import os
import shutil
import sys
import time

import kit
import plan

PARTS = ['backdrop', 'ground', 'downtown', 'shore', 'homes', 'works', 'street', 'places']


def main():
    wanted = [a for a in sys.argv[1:] if not a.startswith('-')] or PARTS
    shutil.rmtree(kit.OUT, ignore_errors=True)
    os.makedirs(kit.OUT)
    world = kit.World()
    for name in PARTS:
        if (name not in wanted and name != 'backdrop') or not os.path.isfile(os.path.join(kit.HERE, name + '.py')):
            continue
        start = time.time()
        importlib.import_module(name).build(world)
        print(f'{name}: {time.time() - start:.1f} s')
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
