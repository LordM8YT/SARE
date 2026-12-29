#!/usr/bin/env python3
"""Fetch the pictures of floors and walls in surfaces/ from Poly Haven (CC0) and make them small.

    pip install pillow
    python tools/furniture/surfaces.py

One picture each for colour, roughness with metal, and bumps. They repeat, and
cover METRES of a wall. The colour is moved to a chosen average, so that rooms
are light enough and wood is not orange in SARE's light.
"""
import io
from pathlib import Path
import urllib.request

from PIL import Image, ImageStat

OUT = Path(__file__).with_name('surfaces')
SOURCE = 'https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{0}/{0}_{1}_1k.jpg'
# Name: (Poly Haven's name, the average colour).
SURFACES = {
    'plaster': ('beige_wall_001', (198, 193, 181)),
    'concrete': ('concrete_floor_worn_001', (134, 133, 129)),
    'planks': ('laminate_floor_02', (132, 104, 80)),
    'wood': ('oak_veneer_01', (126, 98, 72)),
    'tiles': ('interior_tiles', (176, 166, 154)),
    'brick': ('red_brick', (128, 82, 68)),
}


def fetch(name, kind):
    request = urllib.request.Request(SOURCE.format(name, kind), headers={'User-Agent': 'furniture-tools/1.0'})
    with urllib.request.urlopen(request, timeout=60) as answer:
        return Image.open(io.BytesIO(answer.read())).convert('RGB')


def main():
    OUT.mkdir(exist_ok=True)
    for name, (source, wanted) in SURFACES.items():
        colour = fetch(source, 'diff')
        factors = [w / m for w, m in zip(wanted, ImageStat.Stat(colour).mean)]
        colour = Image.merge('RGB', [band.point(lambda v, f=f: min(255, round(v * f)))
                                     for band, f in zip(colour.split(), factors)])
        # 256 colours of the picture's own: a third of the size, and nobody sees it.
        colour.quantize(256, dither=Image.Dither.FLOYDSTEINBERG).save(OUT / f'{name}-colour.png', optimize=True)
        rough = fetch(source, 'rough').resize((512, 512)).getchannel(0)
        flat = Image.new('L', rough.size)
        Image.merge('RGB', (flat, rough, flat)).save(OUT / f'{name}-rough.png', optimize=True)
        fetch(source, 'nor_gl').resize((512, 512)).save(OUT / f'{name}-normal.png', optimize=True)
        if name == 'wood':
            # For doors: each is a file of its own, with these pictures in it.
            for kind in ('colour', 'rough', 'normal'):
                with Image.open(OUT / f'{name}-{kind}.png') as image:
                    small = image.convert('RGB').resize((image.width // 4, image.height // 4))
                    small.save(OUT / f'{name}-{kind}-small.png', optimize=True)
        print(name, sum(f.stat().st_size for f in OUT.glob(f'{name}-*.png')) // 1024, 'KB')


if __name__ == '__main__':
    main()
