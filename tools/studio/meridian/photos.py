"""Photographed surfaces from Poly Haven (CC0) in place of the drawn ones.

    python3 photos.py           # fetch the pictures in photos/ again

The scripts draw every texture themselves (`kit.material`). Where a photo is
better, `PHOTOS` names it: `kit` then uses the photo's detail with the drawn
picture's average colour, so all the tints in the town still fit.
"""
import io
import os
import urllib.request

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'photos')
SOURCE = 'https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{0}/{0}_diff_1k.jpg'
# Material: (photo, metres it covers, how much of its own colours it keeps).
# Below 1 it is a part of the drawn picture instead: the photo's grain goes over that picture, which
# keeps its joints, stains and size.
PHOTOS = {
    'dt_brick': ('red_brick', 2.2, 0.35), 'wo_brick': ('red_brick', 2.2, 0.8), 'pl_brick': ('red_brick', 2.0, 0.8),
    'dt_concrete': ('concrete_wall_008', 4.0, 0.6), 'wo_concrete': ('concrete_floor_worn_001', 0.5, 0.7),
    'pl_concrete': ('concrete_floor_worn_001', 0.5, 0.7), 'gr_concrete': ('concrete_floor_worn_001', 0.5, 0.7),
    'sh_concrete': ('concrete_floor_worn_001', 4.0, 0.5), 'ho_paving': ('concrete_floor_worn_001', 4.0, 0.5),
    'dt_stucco': ('beige_wall_001', 4.0, 0.5), 'pl_stucco': ('beige_wall_001', 3.0, 0.5),
    'ho_stucco': ('painted_plaster_wall', 3.0, 0.5), 'sh_plaster': ('painted_plaster_wall', 4.0, 0.5),
    'gr_asphalt': ('asphalt_04', 6.0, 0.6), 'gr_slabs': ('large_floor_tiles_02', 4.5, 0.4),
    'gr_pavers': ('concrete_pavement_02', 3.6, 0.6), 'gr_lawn': ('grass_ground', 4.0, 0.7),
    'gr_sand': ('dense_sand', 5.0, 0.8), 'gr_land': ('dry_ground_rocks', 0.5, 0.4),
    'gr_rock': ('rock_face_03', 7.0, 0.7), 'gr_rock_fade': ('rock_face_03', 7.0, 0.7),
    'gr_gravel': ('gravel_floor', 2.5, 0.8),
    'ho_shingle': ('roof_slates_02', 3.0, 0.4),
    'ho_tile': ('clay_roof_tiles_02', 3.0, 0.8), 'pl_rooftile': ('clay_roof_tiles_02', 3.0, 0.8),
    'sh_tiles': ('clay_roof_tiles_02', 3.0, 0.15),
    'pl_wood': ('laminate_floor_02', 2.0, 0.6),
    'wo_wood': ('dark_wooden_planks', 2.0, 0.7),
}

# Seen from close by, so worth 1024 pixels. The others keep the drawn picture's size, and so the graphics memory it took.
SHARP = {'pl_wood', 'ho_tile', 'ho_stucco'}


def picture(name, drawn):
    """The photo for a material, with the average colour (and alpha) of the drawn picture."""
    photo, metres, keep = PHOTOS[name]
    pixels = 1024 if name in SHARP else max(512, len(drawn))
    with Image.open(os.path.join(FOLDER, photo + '.jpg')) as f:
        a = np.asarray(f.convert('RGB').resize((pixels, pixels)), float) / 255 + 1e-3
    # Big light and dark patches give away where the picture repeats.
    light = a.mean(2)
    a = a * ((light.mean() / gaussian_filter(light, pixels / 11, mode='wrap')) ** 0.75)[..., None]
    a = a / a.mean((0, 1))
    grey = a.mean(2, keepdims=True)
    drawn = np.asarray(drawn, float)
    a = grey + (a - grey) * keep
    if metres < 1:
        times = round(1 / metres)
        small = a[:pixels // times * times, :pixels // times * times]
        small = small.reshape(pixels // times, times, pixels // times, times, 3).mean((1, 3))
        a = np.tile(small, (times, times, 1)) * drawn[..., :3]
    else:
        a = a * drawn[..., :3].mean((0, 1))
    out = np.clip(a, 0, 1)
    return out if drawn.shape[2] == 3 else np.dstack([out, np.full(out.shape[:2], drawn[..., 3].mean())])


def main():
    os.makedirs(FOLDER, exist_ok=True)
    for photo in sorted({p[0] for p in PHOTOS.values()}):
        request = urllib.request.Request(SOURCE.format(photo), headers={'User-Agent': 'furniture-tools/1.0'})
        with urllib.request.urlopen(request, timeout=60) as answer:
            Image.open(io.BytesIO(answer.read())).convert('RGB').save(os.path.join(FOLDER, photo + '.jpg'), quality=88)


if __name__ == '__main__':
    main()
