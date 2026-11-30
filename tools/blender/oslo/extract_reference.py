"""Turn the SARE RP Oslo reference map into the small data image the
generator reads.

    python3 tools/blender/oslo/extract_reference.py REFERENCE.png

The reference is Patrick's 1402 x 1122 px overview map of the shrunk city
(1 px = 6.44 m, so the world is about 9.0 x 7.2 km). This writes
`tools/blender/oslo/map-data.png` beside this script, same size:

    red   = ground class: 0 water, 128 park/forest, 255 built-up
    green = 255 where the reference shows a street

Labels, the legend, the logo and road signs are painted out first. Needs
numpy, scipy, scikit-image and Pillow.
"""
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage as nd
from skimage.morphology import remove_small_objects

HERE = os.path.dirname(os.path.abspath(__file__))

# Overlays in the reference (x0, y0, x1, y1 in px) and what lies under them.
FOREST_OVERLAYS = [(20, 15, 250, 170), (675, 15, 790, 62), (1265, 82, 1388, 128), (15, 508, 127, 553),
                   (1305, 795, 1388, 841)]
WATER_OVERLAYS = [(8, 838, 196, 1045), (8, 1050, 308, 1108), (205, 965, 258, 1040)]
LABELS = [(362, 100, 474, 127), (726, 128, 818, 155), (989, 168, 1068, 195), (164, 241, 252, 268),
          (480, 317, 588, 344), (700, 325, 848, 352), (881, 365, 1000, 392), (272, 385, 350, 412),
          (380, 440, 497, 460), (1034, 430, 1096, 457), (1273, 425, 1355, 475), (278, 507, 353, 534),
          (680, 565, 790, 598), (830, 545, 896, 572), (946, 598, 1038, 625), (493, 677, 612, 704),
          (798, 712, 882, 739), (1032, 688, 1144, 715), (1143, 822, 1225, 849), (162, 709, 238, 736)]


def main(path):
    im = np.asarray(Image.open(path).convert('RGB')).astype(float)
    r, g, b = im[..., 0], im[..., 1], im[..., 2]
    lum = im.mean(2)
    sat = im.max(2) - im.min(2)

    water = (b > r + 15) & (b >= g) & (r < 90)
    water = nd.binary_opening(nd.binary_closing(water, iterations=2), iterations=3)
    lab, n = nd.label(water)
    sizes = nd.sum(water, lab, range(1, n + 1))
    water = np.isin(lab, 1 + np.where(sizes > 1500)[0])
    green = nd.uniform_filter(((g > r + 8) & (g > b + 5)).astype(float), 9) > 0.5

    tophat = lum - nd.grey_opening(lum, size=(5, 5))
    yellow = (r > 140) & (g > 110) & (b < 110) & (r - b > 60) & (r >= g)
    street = ((tophat > 18) & (sat < 45) & (lum > 95)) | yellow

    for x0, y0, x1, y1 in FOREST_OVERLAYS:
        water[y0:y1, x0:x1] = False
        green[y0:y1, x0:x1] = True
        street[y0:y1, x0:x1] = False
    for x0, y0, x1, y1 in WATER_OVERLAYS:
        water[y0:y1, x0:x1] = True
        street[y0:y1, x0:x1] = False
    for x0, y0, x1, y1 in LABELS:
        street[y0:y1, x0:x1] = False
    street &= ~water
    street = remove_small_objects(street, max_size=12)

    out = np.zeros(im.shape, np.uint8)
    out[..., 0] = np.where(water, 0, np.where(green, 128, 255))
    out[..., 1] = np.where(street, 255, 0)
    dest = os.path.join(HERE, 'map-data.png')
    Image.fromarray(out).save(dest, optimize=True)
    print('wrote', dest, os.path.getsize(dest), 'bytes')


if __name__ == '__main__':
    main(sys.argv[1])
