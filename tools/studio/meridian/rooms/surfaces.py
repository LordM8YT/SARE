"""The surfaces every detailed room in town shares, in tex/: python3 surfaces.py

One picture each for colour, bumps and roughness with metal. They are light and
nearly grey: a room paints them through its vertex colours, so ten rooms in ten
colours still load one copy. Photos are from Poly Haven (CC0), the rest is drawn.
"""
import io
import os
import urllib.request

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

TEX = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'tex')
SOURCE = 'https://dl.polyhaven.org/file/ph-assets/Textures/jpg/1k/{0}/{0}_{1}_1k.jpg'
# Ours: (Poly Haven's, pixels, average brightness, how much of its own colours it keeps, how flat to make big
# patches, times the bumps, roughness (times, plus), turned)
PHOTOS = {
    'terrazzo': ('terrazzo_tiles', 1024, 0.80, 0.25, 0.5, 1.0, (0.55, 0.14), False),
    'concrete': ('concrete_floor_02', 1024, 0.72, 0.15, 0.4, 1.0, (0.9, 0.08), False),
    'plaster': ('painted_plaster_wall', 512, 0.86, 0.10, 0.6, 1.4, (0.8, 0.2), False),
    'block': ('painted_brick', 1024, 0.80, 0.0, 0.5, 1.2, (0.9, 0.1), False),
    'wood': ('oak_veneer_01', 512, 0.74, 0.55, 0.6, 1.0, (0.8, 0.05), True),
    'tile': ('long_white_tiles', 512, 0.84, 0.3, 0.6, 1.0, (0.7, 0.2), False),
}


def fetch(name, kind):
    request = urllib.request.Request(SOURCE.format(name, kind), headers={'User-Agent': 'furniture-tools/1.0'})
    with urllib.request.urlopen(request, timeout=60) as answer:
        return Image.open(io.BytesIO(answer.read())).convert('RGB')


def save(name, colour, rough, metal, normal, small=2):
    """small: bumps and gloss are this many times smaller than the colour."""
    def out(a, end, colours=256):
        im = Image.fromarray((np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8))
        if end != 'colour' and im.width >= 512:
            im = im.resize((im.width // small, im.height // small), Image.Resampling.BOX)
        if end == 'colour' and im.width >= 512:     # a photograph: half the size of a PNG
            return im.save(os.path.join(TEX, f'rm_{name}-{end}.jpg'), quality=90, subsampling=0, optimize=True)
        im.quantize(colours, dither=Image.Dither.FLOYDSTEINBERG).save(os.path.join(TEX, f'rm_{name}-{end}.png'), optimize=True)
    out(colour, 'colour')
    out(np.dstack([np.zeros_like(rough), rough, np.full_like(rough, metal) if np.isscalar(metal) else metal]), 'rough')
    out(normal, 'normal')


def photo(name):
    source, size, bright, keep, flat, bumps, (times, plus), turned = PHOTOS[name]
    c, r, n = (fetch(source, k).resize((size, size), Image.Resampling.LANCZOS) for k in ('diff', 'rough', 'nor_gl'))
    if turned:                                      # grain along the picture's width
        c, r, n = (im.rotate(90) for im in (c, r, n))
    c, r, n = (np.asarray(im, float) / 255 for im in (c, r, n))
    if turned:
        n = np.dstack([1 - n[..., 1], n[..., 0], n[..., 2]])
    light = c.mean(2)
    c = c * ((light.mean() / gaussian_filter(light, size / 11, mode='wrap')) ** flat)[..., None]
    grey = c.mean(2, keepdims=True)
    c = grey + (c - grey) * keep
    c = c / c.mean() * bright
    if name in ('terrazzo', 'concrete', 'block'):   # calmer than the photo: a floor is mopped
        c = bright + (c - bright) * 0.62
    elif name == 'plaster':                         # a kept building, not a ruin
        c = bright + (c - bright) * 0.3
    n = np.dstack([0.5 + (n[..., :2] - 0.5) * bumps, np.ones(n.shape[:2])])
    save(name, c, np.clip(r[..., 0] * times + plus, 0.05, 1), 0.0, n)


def noise(size, across, down, seed, octaves=4):
    out, amp = 0.0, 1.0
    for k in range(octaves):
        a, b = min(down * 2 ** k, size), min(across * 2 ** k, size)
        g = np.random.default_rng(seed * 31 + k).random((a, b))
        y, x = np.arange(size) * a / size, np.arange(size) * b / size
        i, j = y.astype(int), x.astype(int)
        f, h = y - i, x - j
        f, h = (f * f * (3 - 2 * f))[:, None], h * h * (3 - 2 * h)
        i2, j2 = (i + 1) % a, (j + 1) % b
        out = out + amp * ((g[np.ix_(i, j)] * (1 - h) + g[np.ix_(i, j2)] * h) * (1 - f) + (g[np.ix_(i2, j)] * (1 - h) + g[np.ix_(i2, j2)] * h) * f)
        amp *= 0.55
    return (out - out.min()) / np.ptp(out)


def drawn(name, shade, rough, height, deep, metal=0.0):
    right = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * deep
    down = (np.roll(height, -1, 0) - np.roll(height, 1, 0)) * deep
    n = np.dstack([-right, down, np.ones_like(height)])
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    shade = shade if shade.ndim == 3 else np.dstack([shade] * 3)
    save(name, shade, np.broadcast_to(rough, height.shape).astype(float), metal, n * 0.5 + 0.5, 1)


def draw():
    # Carpet tiles, 0.5 m each, laid a quarter turned: 2 x 2 in the picture
    s = 512
    y, x = np.mgrid[0:s, 0:s] / s
    tuft = np.random.default_rng(4).random((s, s))
    tuft = gaussian_filter(tuft, 0.7, mode='wrap')
    tuft = (tuft - tuft.min()) / np.ptp(tuft)
    turned = ((x * 2).astype(int) + (y * 2).astype(int)) % 2 == 1
    lines = np.where(turned, np.sin(x * math_tau * 64), np.sin(y * math_tau * 64)) * 0.5 + 0.5
    seam = np.minimum(np.minimum(x * 2 % 1, 1 - x * 2 % 1), np.minimum(y * 2 % 1, 1 - y * 2 % 1)) < 0.006
    wear = noise(s, 3, 3, 9)
    drawn('carpet', (0.60 + 0.28 * tuft + 0.09 * lines + 0.03 * turned) * (0.92 + 0.12 * wear) * np.where(seam, 0.7, 1), 0.96,
          0.6 * tuft + 0.4 * lines, 1.2)
    # Ceiling boards, 0.6 m each, with pinholes and worm marks, in a T-bar grid
    u, v = np.minimum(x * 2 % 1, 1 - x * 2 % 1) * 0.6, np.minimum(y * 2 % 1, 1 - y * 2 % 1) * 0.6
    edge = np.minimum(u, v)
    holes = gaussian_filter((np.random.default_rng(7).random((s, s)) > 0.985).astype(float), 0.8, mode='wrap')
    holes = np.clip(holes / holes.max() * 1.5, 0, 1)
    bar = edge < 0.012
    board = 0.90 - 0.45 * holes - 0.05 * noise(s, 60, 60, 3, 2)
    board = np.where((edge < 0.018) & ~bar, 0.55, board)
    drawn('ceiling', np.where(bar, 0.97, board), np.where(bar, 0.5, 0.95), np.where(bar, 1.0, 0.35 - 0.3 * holes - 0.4 * (edge < 0.018)), 1.5)
    # Small ones: metal, painted steel, cloth, cardboard, paper, plastic
    s = 256
    y, x = np.mgrid[0:s, 0:s] / s
    brushed, soft, fine = noise(s, 4, 128, 71, 3), noise(s, 5, 5, 72), noise(s, 90, 90, 81, 3)
    drawn('metal', 0.80 + 0.1 * brushed + 0.06 * soft, 0.26 + 0.18 * brushed + 0.12 * soft, 0.15 * brushed, 1, 1.0)
    drawn('steel', 0.86 + 0.08 * soft, 0.36 + 0.14 * soft + 0.08 * fine, 0.3 * fine, 0.7, 0.1)
    weave = np.sin(x * math_tau * 48) * np.sin(y * math_tau * 48)
    drawn('cloth', 0.74 + 0.10 * weave + 0.12 * fine, 0.95, 0.4 * weave + 0.3 * fine, 1.2)
    flute = 0.5 + 0.5 * np.sin(x * math_tau * 40)
    card = np.array([0.80, 0.64, 0.45]) * (0.88 + 0.16 * fine + 0.03 * flute)[..., None]
    drawn('card', card, 0.88, 0.15 * flute + 0.1 * fine, 1)
    leaf = np.random.default_rng(8).random(64)[(y * 64).astype(int)]
    drawn('paper', 0.74 + 0.22 * leaf, 0.9, leaf, 1.2)
    for name, rough in (('gloss', 0.28), ('smooth', 0.55)):
        q = noise(64, 6, 6, 82)
        drawn(name, 0.93 + 0.05 * q, rough + 0.08 * q, 0.02 * q, 1)


math_tau = 2 * np.pi

if __name__ == '__main__':
    os.makedirs(TEX, exist_ok=True)
    for key in PHOTOS:
        photo(key)
    draw()
    print(sum(os.path.getsize(os.path.join(TEX, f)) for f in os.listdir(TEX)) // 1024, 'KB')
