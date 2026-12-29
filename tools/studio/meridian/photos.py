"""Photographed surfaces from Poly Haven (CC0) in place of the drawn ones.

    python3 photos.py           # fetch the pictures in photos/ again

The scripts draw every texture themselves (`kit.material`). Where a photo is
better, `PHOTOS` names it: `kit` then uses the photo's detail with the drawn
picture's average colour, so all the tints in the town still fit. The photo's
bumps and gloss come along (`surface`), and `GLASS` makes towers mirror the sky.
"""
import io
import os
import urllib.request

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'photos')
SOURCE = 'https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{0}/{0}_{1}_1k.jpg'
MAPS = {'': 'diff', '-bumps': 'nor_gl', '-rough': 'rough'}       # the end of our file's name: theirs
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


def _curtain(px, py):
    """Glass, darker panels between the storeys, and metal frames: (roughness, metal)."""
    frame = (px % 1 < 0.07) | (np.abs(py % 1 - 0.76) < 0.02) | (py % 1 < 0.02)
    panel = py % 1 > 0.76
    return np.where(frame, 0.45, np.where(panel, 0.25, 0.08)), np.where(frame, 0.3, 0.55)


def _ribbon(px, py):
    glass = (py % 1 >= 0.05) & (py % 1 <= 0.56) & (px % 1 >= 0.05)
    return np.where(glass, 0.08, 0.85), np.where(glass, 0.5, 0.0)


# Shallow in the photo, or too glossy for a street that is walked and rained on: (times the bumps, roughness added).
TUNE = {'red_brick': (1.8, 0), 'large_floor_tiles_02': (3, -0.12), 'asphalt_04': (2.5, -0.08),
        'concrete_floor_worn_001': (3, 0.22), 'concrete_wall_008': (3, 0), 'beige_wall_001': (3, 0.15),
        'painted_plaster_wall': (2.5, 0), 'concrete_pavement_02': (2, 0), 'gravel_floor': (1.3, 0.35),
        'dark_wooden_planks': (1.8, 0), 'grass_ground': (1.6, 0), 'dense_sand': (1.4, 0)}

# Drawn towers: (panes across, storeys up, how glossy and how much like a mirror each spot is).
GLASS = {'dt_curtain': (16, 8, _curtain), 'dt_ribbon': (12, 8, _ribbon)}


# Drawn ones with joints, boards or ribs: (how deep the dark lines are, roughness, metal).
DRAWN = {'dt_stone': (5, 0.75, 0), 'pl_stone': (5, 0.7, 0), 'dt_roof': (3, 0.9, 0), 'sh_boards': (5, 0.7, 0),
         'ho_boards': (5, 0.7, 0), 'wo_sheet': (5, 0.5, 0.25), 'wo_steel': (3, 0.5, 0.35),
         'pl_metal': (3, 0.4, 0.5), 'pl_tile': (3, 0.25, 0)}


# Sheets of windows and doors: the glass in them is what is painted sky blue.
WINDOWS = {'dt_windows', 'sh_panes', 'ho_openings', 'wo_openings'}


def _panes(name, drawn):
    red, green, blue = np.moveaxis(drawn[..., :3], 2, 0)
    glass = (blue - red > 0.03) & (blue - red < 0.35) & (blue > green)
    if name == 'dt_windows':                                    # there the houses opposite are painted in too
        glass |= (red - blue > 0) & (red - blue < 0.08) & (red > 0.25) & (red < 0.5)
    glass = gaussian_filter(glass.astype(float), 1.5) > 0.5
    return np.dstack([np.zeros(glass.shape), np.where(glass, 0.07, 0.7), np.where(glass, 0.45, 0)])


# What shines from dusk to dawn: how much, and the cells (x, y, width, height in 1024ths of the sheet).
# Windows with someone at home, shops, and signs with a lamp in them.
GLOW = {
    'dt_windows': (0.8, [(c * 128, 0, 128, 1024) for c in (2, 3, 6)]),
    'dt_shops': (0.8, [(0, 0, 1024, 512), (0, 512, 768, 256), (256, 768, 768, 256)]),
    'dt_signs': (0.8, [(0, 0, 1024, 1024)]),
    'sh_panes': (0.8, [(256, 0, 256, 256), (768, 0, 256, 256), (0, 768, 1024, 256)]),
    'sh_signs': (0.9, [(0, 0, 1024, 1024)]),
    'ho_openings': (0.8, [(128, 0, 128, 192), (512, 0, 128, 192), (0, 192, 256, 256), (0, 448, 1024, 224), (800, 672, 224, 160)]),
    'ho_signs': (0.8, [(0, 416, 1024, 340)]),
    'wo_openings': (0.8, [(512, 0, 256, 256), (0, 640, 384, 128), (384, 512, 128, 128), (0, 768, 512, 256)]),
    'wo_signs': (0.6, [(0, 0, 1024, 600)]),
    'pl_signs': (0.8, [(0, 0, 1024, 510)]),
}


def _glow(name, drawn):
    """The cells that shine, without the window frames: those are what the edge of a cell looks like."""
    much, cells = GLOW[name]
    out = np.zeros(drawn.shape[:2])
    k = drawn.shape[0] // 1024 or 1
    for x, y, w, h in cells:
        step = 128 if name == 'dt_windows' else h
        for top in range(y, y + h, step):
            spot = np.s_[top * k:(top + step) * k, x * k:(x + w) * k]
            out[spot] = much
            if name in WINDOWS:
                part = drawn[spot][..., :3]
                frame = np.median(part[:, 1:4].reshape(-1, 3), 0)
                out[spot] = np.where(np.abs(part - frame).max(2) < 0.09, 0, much)
    return Image.fromarray((gaussian_filter(out, 0.7) * 255 + 0.5).astype(np.uint8)).quantize(16)


def surface(name, make):
    """`_surface`, and what shines at night: {file name: picture}."""
    out = _surface(name, make)
    if name in GLOW:
        if not out:
            out[f'{name}-gloss.png'] = Image.new('RGB', (4, 4), (0, 190, 0))
        out[f'{name}-glow.png'] = _glow(name, np.clip(np.asarray(make(), float), 0, 1))
    elif name in GLASS:
        a = np.asarray(out[f'{name}-gloss.png'].convert('RGB'))
        out[f'{name}-glow.png'] = Image.fromarray(np.where(a[..., 1] < 26, 255, 0).astype(np.uint8))
    return out


def _surface(name, make):
    """How a material takes light: {file name: picture}, bumps as in glTF and roughness (green) with
    metal (blue). Empty for one that is only drawn. Materials with the same photo share the files.
    make() draws its picture."""
    if name in DRAWN:
        deep, rough, metal = DRAWN[name]
        light = Image.fromarray((np.clip(np.asarray(make(), float)[..., :3], 0, 1).mean(2) * 255).astype(np.uint8))
        light = gaussian_filter(np.asarray(light.resize((512, 512), Image.Resampling.BOX), float) / 255, 0.6, mode='wrap')
        right = (np.roll(light, -1, 1) - np.roll(light, 1, 1)) / 2
        down = (np.roll(light, -1, 0) - np.roll(light, 1, 0)) / 2
        a = np.dstack([0.5 - right * deep / 2, 0.5 + down * deep / 2, np.ones_like(light)])
        a = Image.fromarray((np.clip(a, 0.1, 0.9) * 255 + 0.5).astype(np.uint8)).quantize(128)
        return {f'{name}-bumps.png': a, f'{name}-gloss.png': Image.new('RGB', (4, 4), (0, round(rough * 255), round(metal * 255)))}
    if name in WINDOWS:
        a = _panes(name, np.clip(np.asarray(make(), float), 0, 1))
        return {f'{name}-gloss.png': Image.fromarray((a * 255 + 0.5).astype(np.uint8)).quantize(4)}
    if name in GLASS:
        across, up, spots = GLASS[name]
        y, x = np.mgrid[0:512, 0:512] / 512
        rough, metal = spots(x * across, y * up)
        a = np.dstack([np.zeros_like(rough), rough, metal])
        # No two panes hang quite alike, so each mirrors another bit of the sky.
        lean = np.random.default_rng(4).normal(0, 0.012, (up, across, 2))[(y * up).astype(int), (x * across).astype(int)]
        lean = np.dstack([np.where((metal > 0.4)[..., None], lean, 0) * 0.5 + 0.5, np.ones_like(rough)])
        return {f'{name}{end}.png': Image.fromarray((b * 255 + 0.5).astype(np.uint8)).quantize(64)
                for end, b in (('-gloss', a), ('-bumps', lean))}
    if name not in PHOTOS:
        return {}
    photo, metres, _ = PHOTOS[name]
    times = round(1 / metres) if metres < 1 else 1
    out = {}
    for end in ('-bumps', '-rough'):
        with Image.open(os.path.join(FOLDER, photo + end + '.jpg')) as f:
            size = f.width // times
            a = np.tile(np.asarray(f.resize((size, size), Image.Resampling.BOX)), (times, times, 1)[:3 if end == '-bumps' else 2])
        bumps, rougher = TUNE.get(photo, (1, 0))
        if end == '-bumps':
            a = np.clip((a - 128.0) * bumps + 128, 20, 236).astype(np.uint8)
            a[..., 2] = 255                                     # not read, and smaller so
        else:
            a = np.clip(a / 255 + rougher, 0.05, 1) * 255
            a = a.astype(np.uint8)
        out[f'{photo}{times}{end}.png'] = Image.fromarray(a)
    return out


def main():
    os.makedirs(FOLDER, exist_ok=True)
    for photo in sorted({p[0] for p in PHOTOS.values()}):
        for end, theirs in MAPS.items():
            request = urllib.request.Request(SOURCE.format(photo, theirs), headers={'User-Agent': 'furniture-tools/1.0'})
            with urllib.request.urlopen(request, timeout=60) as answer:
                picture = Image.open(io.BytesIO(answer.read())).convert('L' if end == '-rough' else 'RGB')
            if end:
                picture = picture.resize((512, 512), Image.Resampling.LANCZOS)
            picture.save(os.path.join(FOLDER, photo + end + '.jpg'), quality=88)


if __name__ == '__main__':
    main()
