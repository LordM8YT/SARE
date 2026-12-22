"""What lies round the city: the sky, the open sea and the mountains. Drawn to
the horizon and never solid, except the walls that keep players in."""
import math

import numpy as np
from shapely.geometry import box

import plan
from kit import NOCOL, COL, WATER, Mesh, OUT, cloud, image, material

SKY_RADIUS, SKY_TOP = 2450.0, 720.0     # flat, so the haze thins towards the zenith
EDGE = plan.HALF


def sky_picture():
    w, h = 1024, 512
    up = np.linspace(1, 0, h)[:, None]                  # 1 zenith, 0 horizon
    low, high = np.array([0.80, 0.88, 0.95]), np.array([0.16, 0.42, 0.80])
    t = up ** 0.55
    sky = low * (1 - t[..., None]) + high * t[..., None]
    sky = np.broadcast_to(sky, (h, w, 3)).copy()
    # clouds on a flat layer, seen from below
    elevation = np.radians(np.linspace(88, 2, h))[:, None]
    azimuth = np.linspace(0, math.tau, w, endpoint=False)[None]
    r = np.minimum(1 / np.tan(elevation), 9.0)
    u, v = r * np.cos(azimuth) * 0.42, r * np.sin(azimuth) * 0.42
    n = cloud(1024, 5, 7, 42, 0.56)
    pick = n[(v * 256).astype(int) % 1024, (u * 256).astype(int) % 1024]
    thick = np.clip((pick - 0.53) / 0.16, 0, 1) * np.clip((up - 0.03) / 0.16, 0, 1)
    lit = 0.86 + 0.14 * np.clip((pick - 0.55) * 6, 0, 1)
    thick = (thick * 0.85)[..., None]
    return sky * (1 - thick) + np.repeat(lit[..., None], 3, 2) * thick


material('bd_sky', 1, sky_picture)
material('bd_sea', 46, lambda: image(0.80 + 0.2 * cloud(512, 10, 6, 7, 0.65), '#2f7d9c'))
material('bd_mountain', 70, lambda: image(0.62 + 0.38 * cloud(512, 6, 7, 11, 0.62), '#a79a70'))


def sky(m):
    rings, sides = 14, 48
    a = np.linspace(0, math.tau, sides + 1)
    e = np.linspace(0, math.pi / 2, rings + 1)
    for i in range(rings):
        for j in range(sides):
            def p(ii, jj):
                c = math.cos(e[ii])
                return (SKY_RADIUS * c * math.cos(a[jj]), SKY_RADIUS * c * math.sin(a[jj]), SKY_TOP * math.sin(e[ii]) - 12)

            def t(ii, jj):
                return jj / sides, 1 - min(0.996, 0.004 + e[ii] / (math.pi / 2))
            q = [(i, j + 1), (i, j), (i + 1, j), (i + 1, j + 1)]
            for tri in ((0, 1, 2), (0, 2, 3)):
                m.tris('bd_sky', [p(*q[k]) for k in tri], [t(*q[k]) for k in tri], role=NOCOL)


def mountain(x, y):
    """Peaks outside the playable square, meeting the land at its edge."""
    out = np.maximum(np.maximum(np.abs(x) - EDGE, y - EDGE), 0)
    grow = np.clip(out / 700, 0, 1)
    grow = grow * grow * (3 - 2 * grow)
    ridge = 1 - np.abs(2 * plan.fbm(x, y, 620, 31, 5) - 1)
    # the east falls towards the sea in the south
    south = np.clip((y + 900) / 900, 0.12, 1)
    return out, grow * (90 + 330 * ridge ** 1.6) * south


def build(world):
    m = Mesh()
    sky(m)
    m.poly('bd_sea', box(-2400, -2400, 2400, 2400).difference(plan.LAND.buffer(-14)), 0.0, '#ffffff', WATER, cell=240)
    land = plan.LAND.intersection(box(-2300, -2300, 2300, 2300)).difference(box(-EDGE - 60, -EDGE, EDGE, EDGE))

    def height(x, y):
        out, peak = mountain(x, y)
        cx, cy = np.clip(x, -EDGE, EDGE), np.clip(y, -EDGE, EDGE)
        base = plan.height(cx, cy)
        fade = np.exp(-out / 260)
        shore = np.clip(plan.shapely.distance(plan.shapely.points(x, y), plan.LAND.exterior) / 90, 0, 1)
        return (np.maximum(base, 3) * fade + 14 * (1 - fade) + peak) * shore - 1.5 * (1 - shore)

    def tint(x, y):
        z = height(x, y)
        green = np.array([0.50, 0.62, 0.34])
        dry, rock = np.array([1.0, 0.92, 0.70]), np.array([0.80, 0.74, 0.70])
        a = np.clip((plan.fbm(x, y, 240, 77, 4) - 0.38) * 4, 0, 1)[:, None]
        b = np.clip((z - 190) / 160, 0, 1)[:, None]
        c = np.clip((x - 700) / 500, 0, 1)[:, None]
        ground = (green * (1 - a) + dry * a) * (1 - c) + dry * c
        return (ground * (1 - b) + rock * b) * (0.82 + 0.36 * plan.fbm(x, y, 120, 91, 3))[:, None]
    m.poly('bd_mountain', land, height, '#ffffff', NOCOL, cell=62, tint=tint)
    # nobody walks, drives or swims past these
    for a, b in (((-1060, 960), (948, 960)), ((948, 960), (948, -960)), ((948, -960), (-1060, -960)),
                 ((-1060, -960), (-1060, 960))):
        for p, q in ((a, b), (b, a)):
            m.wall('plain', p, q, -30, 260, role=COL)
    m.save(f'{OUT}/models/backdrop.gltf', horizon=True)
    print(f'  backdrop: {m.triangles():,} triangles')
