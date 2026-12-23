"""The working side of Port Meridian: the port, Eastworks and the Dry Flats.

Layout of this file: textures, building tools, vehicles and machines, props,
then one function per place (`port_quay`, `eastworks_mall`, `trailer_park` ...)
and `build` at the end. Buildings are made round their own origin with the
floor at z 0 and the front facing south, then placed and turned.
"""
import functools
import math

import numpy as np
import shapely
from PIL import Image, ImageDraw, ImageFont
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box

import places_tex                               # its plaster: `pl_stucco` for painted walls
import plan
from kit import COL, MATERIALS, NOCOL, SOLID, Mesh, World, cloud, image, material, rgb, rot2

YARD = 0.21             # our paving over plan.height: just above the block interiors (0.15)
RUST = np.array([0.45, 0.30, 0.20])

# --- Textures ------------------------------------------------------------------


def stretched(h, w, down, across, seed):
    """Tileable smooth noise with its own number of bumps each way, 0-1."""
    g = np.random.default_rng(seed).random((down, across))

    def axis(n, cells):
        t = np.arange(n) * cells / n
        i = t.astype(int)
        f = t - i
        return i, (i + 1) % cells, f * f * (3 - 2 * f)
    i, i2, f = axis(h, down)
    j, j2, q = axis(w, across)
    top = g[np.ix_(i, j)] * (1 - q) + g[np.ix_(i, j2)] * q
    low = g[np.ix_(i2, j)] * (1 - q) + g[np.ix_(i2, j2)] * q
    return top * (1 - f)[:, None] + low * f[:, None]


def streaks(h, w, seed, fine=90):
    """Runs of dirt and rust down a wall, 0-1."""
    a = stretched(h, w, 3, fine, seed) * 0.6 + stretched(h, w, 6, fine * 2, seed + 1) * 0.4
    return np.clip((a - 0.52) * 3.2, 0, 1) * np.clip(stretched(h, w, 2, 9, seed + 2) * 1.8 - 0.4, 0, 1)


def mix(a, colour, amount):
    return a * (1 - amount[..., None]) + np.asarray(colour) * amount[..., None]


def grey(a):
    return np.repeat(np.asarray(a, float)[..., None], 3, 2)


def rusted(base, seed, amount=1.0, fine=90):
    """A grey picture with rust: streaks, and patches where the paint is gone."""
    h, w = base.shape
    n = max(h, w)
    out = mix(grey(base), RUST * 1.1, streaks(h, w, seed, fine) * 0.55 * amount)
    c = cloud(n, 13, 6, seed + 5, 0.62)[:h, :w]
    # in clusters and drawn out downwards, or it looks like spots
    c = c * 0.3 + stretched(h, w, 7, 48, seed + 8) * 0.3 + cloud(n, 3, 3, seed + 9)[:h, :w] * 0.4
    patch = np.clip((c - (0.665 - 0.045 * amount)) * 11, 0, 1)
    edge = np.clip((c - (0.63 - 0.045 * amount)) * 9, 0, 1)
    grain = 0.75 + 0.5 * cloud(n, 60, 3, seed + 6)[:h, :w]
    out = mix(out, (0.62, 0.42, 0.27), edge * 0.5)
    return mix(out, RUST, patch * 0.85) * grain[..., None] ** 0.35


def sheet_picture():
    """Trapezoid steel cladding: 20 ribs across 5.12 m, sheets 2.56 m high."""
    n = 1024
    t = (np.arange(n) * 20 / n) % 1
    rib = np.select([t < 0.12, t < 0.5, t < 0.62], [0.98, 0.86, 0.58], 0.76)
    a = np.tile(rib, (n, 1)) * (0.90 + 0.14 * cloud(n, 5, 5, 3))
    for y in (0, 512):
        a[y:y + 5] *= 0.62
        a[y + 5:y + 8] *= 1.08
        for k in range(20):
            x = int((k + 0.31) * n / 20)
            a[y + 14:y + 19, x:x + 5] *= 0.55
    return rusted(a, 21, 0.8, 100)


def brick_picture():
    """Running bond, 6.72 x 6.0 m: 32 bricks across, 80 courses."""
    w, h = 1024, 1024
    r = np.random.default_rng(4)
    y, x = np.mgrid[0:h, 0:w]
    row = y * 80 // h
    fx = x * 32 / w + (row % 2) * 0.5
    col = fx.astype(int) % 32
    tone = r.random((80, 32))[row, col]
    burnt = r.random((80, 32))[row, col] > 0.93
    red = np.stack([0.57 + 0.16 * tone, 0.39 + 0.12 * tone, 0.32 + 0.11 * tone], -1)
    red[burnt] *= 0.66
    mortar = ((fx % 1) < 0.045) | ((y * 80 / h) % 1 < 0.14)
    red = np.where(mortar[..., None], np.array([0.66, 0.60, 0.53]), red)
    red *= (0.80 + 0.32 * cloud(n := 1024, 5, 6, 9))[..., None]
    red = mix(red, (0.85, 0.82, 0.78), np.clip((cloud(n, 7, 5, 15) - 0.66) * 6, 0, 0.4))       # lime
    return mix(red, (0.20, 0.16, 0.13), streaks(h, w, 17, 60) * 0.42)


def concrete_picture():
    """Worn concrete, 8 m: slabs of 4 m, cracks, oil and tyre dirt."""
    n = 1024
    a = 0.60 + 0.26 * (cloud(n, 4, 7, 31, 0.62) - 0.5) + 0.09 * (cloud(n, 120, 2, 32) - 0.5)
    crack = np.abs(cloud(n, 5, 5, 33) - 0.5)
    a *= 1 - 0.38 * np.clip(1 - crack / 0.0022, 0, 1) * (cloud(n, 3, 3, 34) > 0.56)
    for k in (0, 512):
        a[k:k + 3] *= 0.80
        a[:, k:k + 3] *= 0.80
    out = grey(a) * np.array([1.0, 0.985, 0.955])
    return mix(out, (0.22, 0.20, 0.18), np.clip((cloud(n, 9, 6, 35) - 0.60) * 2.2, 0, 0.26))


def steel_picture():
    """Painted plate with weld seams, 8 m, rust breaking through."""
    n = 1024
    a = 0.90 + 0.12 * (cloud(n, 5, 6, 41) - 0.5)
    for k in range(4):
        a[k * 256:k * 256 + 3] *= 0.76
    for k in range(4):
        for j in range(2):
            x = (j * 512 + (k % 2) * 256) % n
            a[k * 256:(k + 1) * 256, x:x + 3] *= 0.80
    return rusted(a, 44, 0.25, 70)


def wood_picture():
    """Weathered boards lying across, 16 of them in 2.56 m."""
    n = 512
    r = np.random.default_rng(6)
    y, x = np.mgrid[0:n, 0:n]
    row = y // 32
    tone = 0.62 + 0.26 * r.random(16)[row]
    grain = stretched(n, n, 128, 5, 7) * 0.6 + stretched(n, n, 256, 11, 8) * 0.4
    a = tone * (0.74 + 0.42 * grain)
    a[(y % 32) < 3] *= 0.36
    cut = (r.integers(0, n, 16)[row] - x) % n < 3
    a[cut] *= 0.45
    return mix(image(a, '#efe2cc'), (0.42, 0.37, 0.32), np.clip((cloud(n, 4, 5, 9) - 0.5) * 2.4, 0, 0.6))


def dirt_picture():
    """Dry earth with gravel and tyre-packed streaks, 10 m; blended at its edges."""
    n = 1024
    a = 0.80 + 0.30 * (cloud(n, 5, 7, 51, 0.6) - 0.5)
    pebble = cloud(n, 256, 2, 52)
    a += np.where(pebble > 0.78, 0.07, 0) - np.where(pebble < 0.2, 0.09, 0)
    return np.dstack([image(a, '#dccbb0'), np.ones((n, n))])


# Containers: greys to be tinted, white markings. Rows are 12.2 x 2.6 m sides.
BOX = {'side0': (0, 0, 1024, 218), 'side1': (0, 218, 1024, 218), 'side2': (0, 436, 1024, 218),
       'doors': (0, 654, 206, 218), 'front': (206, 654, 206, 218), 'roof': (412, 654, 612, 218),
       'floor': (0, 872, 512, 152), 'inside': (512, 872, 512, 152)}


def font(size, face='liberation/LiberationSans-Bold'):
    return ImageFont.truetype(f'/usr/share/fonts/truetype/{face}.ttf', size)


def fitted(draw, area, text, colour, face='liberation/LiberationSans-Bold', most=400):
    """Text as big as fits in area (x, y, w, h), centred."""
    x, y, w, h = area
    size = 8
    while size < most:
        b = draw.textbbox((0, 0), text, font=font(size + 2, face))
        if b[2] - b[0] > w or b[3] - b[1] > h:
            break
        size += 2
    b = draw.textbbox((0, 0), text, font=font(size, face))
    draw.text((x + (w - b[2] + b[0]) / 2 - b[0], y + (h - b[3] + b[1]) / 2 - b[1]), text, fill=colour, font=font(size, face))


def container_picture():
    n = 1024
    a = np.full((n, n), 0.60)
    x = np.arange(n)

    def ribs(period):
        t = (x / period) % 1
        return np.select([t < 0.35, t < 0.5, t < 0.85], [0.66, 0.44, 0.55], 0.75)
    for key in ('side0', 'side1', 'side2', 'front', 'inside'):
        x0, y0, w, h = BOX[key]
        a[y0:y0 + h, x0:x0 + w] = ribs(23.3)[:w]
    x0, y0, w, h = BOX['roof']
    a[y0:y0 + h, x0:x0 + w] = ribs(30.6)[:w] * 0.5 + 0.36
    for key in ('side0', 'side1', 'side2', 'front', 'doors'):       # frame rails
        x0, y0, w, h = BOX[key]
        a[y0:y0 + 12, x0:x0 + w] = 0.74
        a[y0 + h - 15:y0 + h, x0:x0 + w] = 0.55
        a[y0 + h - 17:y0 + h - 15, x0:x0 + w] = 0.3
        a[y0:y0 + h, x0:x0 + 10] = 0.70
        a[y0:y0 + h, x0 + w - 10:x0 + w] = 0.70
    img = Image.fromarray((np.clip(grey(a), 0, 1) * 255).astype(np.uint8))
    d = ImageDraw.Draw(img)
    x0, y0, w, h = BOX['doors']
    d.line((x0 + w // 2, y0 + 12, x0 + w // 2, y0 + h - 16), fill=(60, 60, 60), width=3)
    for u in (30, 78, 126, 174):                                    # locking bars and handles
        d.line((x0 + u, y0 + 8, x0 + u, y0 + h - 8), fill=(208, 208, 208), width=4)
        d.line((x0 + u + 3, y0 + 8, x0 + u + 3, y0 + h - 8), fill=(70, 70, 70), width=1)
        d.line((x0 + u - 14, y0 + 132, x0 + u + 14, y0 + 132), fill=(215, 215, 215), width=5)
    for k in range(4):
        d.text((x0 + 112, y0 + 26 + 13 * k), ('KRVU 204518', '45G1', 'MAX 30480 KG', 'TARE 3870 KG')[k],
               fill=(250, 250, 250), font=font(10))
    fitted(d, (90, BOX['side0'][1] + 45, 560, 110), 'KORVANE', (250, 250, 250))
    fitted(d, (420, BOX['side1'][1] + 60, 420, 84), 'tideline', (250, 250, 250), 'dejavu/DejaVuSans-Bold')
    d.arc((330, BOX['side1'][1] + 62, 410, BOX['side1'][1] + 142), 180, 360, fill=(250, 250, 250), width=14)
    for key in ('side0', 'side1', 'side2'):
        d.text((880, BOX[key][1] + 24), 'KRVU 204518 4', fill=(245, 245, 245), font=font(15))
    out = np.asarray(img) / 255 * (0.88 + 0.2 * cloud(n, 7, 6, 61))[..., None]
    c = np.clip((cloud(n, 22, 5, 62, 0.62) - 0.67) * 12, 0, 1)
    out = mix(out, RUST, c * 0.7)
    for key in ('side0', 'side1', 'side2', 'doors', 'front'):       # rust climbs from the bottom rail
        x0, y0, w, h = BOX[key]
        k = streaks(h, w, 63 + y0, 70) * np.linspace(1.0, 0.5, h)[:, None]
        low = np.clip((np.linspace(0, 1, h)[:, None] - 0.86) * 5, 0, 1) * stretched(h, w, 2, 30, 64 + y0)
        out[y0:y0 + h, x0:x0 + w] = mix(out[y0:y0 + h, x0:x0 + w], RUST, np.clip(k * 0.7 + low, 0, 0.85))
    x0, y0, w, h = BOX['floor']
    out[y0:y0 + h, x0:x0 + w] = (wood_picture()[:h, :w] * 0.62)
    return out


# Doors and windows, coloured. key -> (x, y, w, h) in pixels.
OPEN = {'sash': (0, 0, 256, 256), 'sash_dirty': (256, 0, 256, 256), 'sash_lit': (512, 0, 256, 256),
        'roll': (768, 0, 256, 256), 'shop': (0, 256, 512, 256), 'door': (512, 256, 128, 256),
        'door_wood': (640, 256, 128, 256), 'roll_rust': (768, 256, 256, 256), 'office': (0, 512, 256, 128),
        'office_lit': (0, 640, 256, 128), 'home': (256, 512, 128, 128), 'home_lit': (384, 512, 128, 128),
        'home_curtain': (256, 640, 128, 128), 'boarded': (384, 640, 128, 128), 'louvre': (512, 512, 256, 128),
        'strip': (512, 640, 256, 128), 'storage': (768, 512, 256, 256), 'diner': (0, 768, 512, 256),
        'dark': (512, 768, 128, 256), 'door_glass': (640, 768, 128, 256), 'dock': (768, 768, 256, 256)}


def sky_glass(h, w, seed, dark=0.0):
    """Glass with the sky in it: brighter at the top, a skyline's dark foot, slanted glare."""
    t = np.linspace(1, 0, h)[:, None]
    y, x = np.mgrid[0:h, 0:w]
    a = np.array([0.15, 0.20, 0.24]) * (1 - t[..., None]) + np.array([0.47, 0.61, 0.70]) * t[..., None]
    a = np.broadcast_to(a, (h, w, 3)).copy()
    foot = 0.34 + 0.2 * stretched(1, w, 1, 9, seed)[0]
    a[(1 - y / h) < foot] *= 0.62
    glare = ((x + y * 0.7) / max(w, h) * 1.7 + seed * 0.37) % 1
    a += np.where((glare > 0.42) & (glare < 0.56), 0.09, 0)[..., None]
    return a * (0.9 + 0.2 * stretched(h, w, 5, 5, seed + 1))[..., None] * (1 - dark)


def openings_picture():
    pic = np.zeros((1024, 1024, 3))
    r = np.random.default_rng(12)

    def cell(key, a):
        x, y, w, h = OPEN[key]
        pic[y:y + h, x:x + w] = a

    def inside(h, w, seed, lit=0.0):
        """A shop seen through its window: shelves, shapes, a lit back wall."""
        a = np.ones((h, w, 3)) * np.array([0.20, 0.19, 0.18]) * (1 + 2.2 * lit)
        q = np.random.default_rng(seed)
        for _ in range(26):
            x, y = q.integers(0, w - 20), q.integers(h // 3, h - 12)
            c = np.array([0.62, 0.50, 0.38]) * (0.4 + 0.6 * q.random()) + (q.random(3) - 0.5) * 0.16
            a[y:y + q.integers(8, 40), x:x + q.integers(8, 34)] = c * (0.55 + lit)
        a[:h // 5] = np.array([0.85, 0.74, 0.52]) * (0.35 + lit)
        return a

    def grid(a, nx, ny, bar, colour, edge=6):
        h, w = a.shape[:2]
        for i in range(1, nx):
            a[:, i * w // nx - bar // 2:i * w // nx + (bar + 1) // 2] = colour
        for j in range(1, ny):
            a[j * h // ny - bar // 2:j * h // ny + (bar + 1) // 2] = colour
        for s in (np.s_[:edge], np.s_[-edge:], np.s_[:, :edge], np.s_[:, -edge:]):
            a[s] = colour
        return a
    for key, seed in (('sash', 1), ('sash_dirty', 2), ('sash_lit', 3)):
        a = sky_glass(256, 256, seed)
        for i in range(6):                                      # every pane its own tone; some gone or painted
            for j in range(6):
                s = np.s_[j * 256 // 6:(j + 1) * 256 // 6, i * 256 // 6:(i + 1) * 256 // 6]
                a[s] *= 0.72 + 0.55 * r.random()
                pick = r.random()
                if key == 'sash_dirty' and pick < 0.2:
                    a[s] = np.array([0.06, 0.06, 0.06])
                elif key == 'sash_dirty' and pick < 0.42:
                    a[s] = np.array([0.50, 0.53, 0.47]) * (0.8 + 0.3 * r.random())
                elif key == 'sash_lit' and pick < 0.7:
                    a[s] = np.array([0.97, 0.84, 0.60]) * (0.70 + 0.3 * r.random())
        cell(key, grid(a, 6, 6, 5, (0.17, 0.20, 0.19)))
    y = np.arange(256)[:, None]
    slat = np.select([y % 16 < 2, y % 16 < 6], [0.42, 0.94], 0.80) * np.ones((256, 256))
    slat[236:] = 0.45
    slat *= 0.86 + 0.24 * cloud(256, 4, 5, 71)
    cell('roll', mix(grey(slat), (0.25, 0.22, 0.20), np.clip((y - 170) / 86, 0, 1) * 0.35 * np.ones((256, 256))))
    cell('roll_rust', rusted(slat * 0.95, 75, 1.6, 40))
    st = slat.copy()
    for s in (np.s_[:, :6], np.s_[:, -6:], np.s_[:6]):
        st[s] = 0.5
    st[196:206, 104:152] = 0.25
    cell('storage', grey(st))
    a = sky_glass(256, 512, 5) * 0.45 + inside(256, 512, 6, 0.3) * 0.75
    a[206:] = np.array([0.34, 0.33, 0.32])
    cell('shop', grid(a, 4, 1, 8, (0.62, 0.62, 0.60), 10))
    a = sky_glass(256, 512, 7) * 0.35 + inside(256, 512, 8, 0.75) * 0.8
    for i in range(5):                                          # booths under hanging lamps
        x = 14 + i * 102
        a[176:256, x:x + 34] = (0.72, 0.16, 0.14)
        a[196:206, x + 34:x + 76] = (0.85, 0.83, 0.78)
        a[40:62, x + 44:x + 66] = (1.0, 0.86, 0.55)
    cell('diner', grid(a, 5, 1, 7, (0.80, 0.82, 0.83), 8))
    for key, colour in (('door', (0.60, 0.62, 0.62)), ('door_wood', (0.50, 0.34, 0.22))):
        a = np.ones((256, 128, 3)) * colour * (0.85 + 0.2 * cloud(256, 5, 5, 81))[:, :128, None]
        grid(a, 1, 1, 0, np.array(colour) * 0.6, 7)
        if key == 'door':
            a[34:92, 42:86] = sky_glass(58, 44, 3)
            a[212:246, 14:114] *= 0.72
        else:
            for y0, y1 in ((22, 112), (134, 236)):
                for x0 in (20, 70):
                    a[y0:y1, x0:x0 + 38] *= 0.74
                    a[y0 + 5:y1 - 5, x0 + 5:x0 + 33] *= 1.24
        a[124:138, 102:114] = (0.85, 0.80, 0.66)
        cell(key, a)
    a = sky_glass(256, 128, 9) * 0.5 + inside(256, 128, 9, 0.3) * 0.6
    grid(a, 2, 1, 8, (0.55, 0.56, 0.56), 9)
    a[120:150, 50:56] = a[120:150, 72:78] = 0.9
    cell('door_glass', a)
    for key, seed in (('office', 11), ('office_lit', 12)):
        a = sky_glass(128, 256, seed)
        blind = 28 + 6 * seed % 30
        a[:blind] = np.where((np.arange(blind) % 5 < 2)[:, None, None], 0.55, 0.76)
        if key == 'office_lit':
            a[blind:] = a[blind:] * 0.35 + np.array([0.92, 0.80, 0.58]) * 0.68
        cell(key, grid(a, 3, 1, 6, (0.80, 0.80, 0.78), 6))
    for key in ('home', 'home_lit', 'home_curtain', 'boarded'):
        a = sky_glass(128, 128, len(key))
        if key == 'home_lit':
            a = a * 0.2 + np.array([1.0, 0.80, 0.48]) * 0.75
        if key != 'home':
            fold = 0.75 + 0.25 * np.sin(np.arange(128) * 0.8)
            for s in (np.s_[:, :36], np.s_[:, 92:]):
                a[s] = np.array([0.82, 0.66, 0.52]) * fold[s[1]][None, :, None] * (1.0 if key != 'home_lit' else 1.15)
        grid(a, 1, 2, 6, (0.88, 0.87, 0.83), 8)
        if key == 'boarded':
            w = wood_picture()
            for k in range(4):
                a[6 + 30 * k:32 + 30 * k, 2:126] = w[32 * k + 3:32 * k + 29, 40:164] * 0.85
        cell(key, a)
    y = np.arange(128)[:, None]
    cell('louvre', grid(grey(np.select([y % 12 < 4, y % 12 < 7], [0.18, 0.78], 0.55) * np.ones((128, 256))), 2, 1, 6, 0.6))
    a = sky_glass(128, 256, 14, 0.15)
    cell('strip', grid(a, 5, 1, 10, (0.90, 0.90, 0.88), 9))
    cell('dark', np.ones((256, 128, 3)) * np.linspace(0.05, 0.15, 256)[:, None, None])
    a = grey(slat) * 0.92                                        # loading dock: door in rubber seals, bumpers
    a[:44] = a[:, :34] = a[:, -34:] = 0.13
    a[:44:8] = 0.2
    a[222:] = np.where((np.arange(256) // 18 % 2)[None, :, None], (0.10, 0.10, 0.10), (0.92, 0.74, 0.10))
    cell('dock', a)
    return pic


# Cut-outs. The first four rows tile across.
CUT = {'mesh': (0, 0, 1024, 256), 'barb': (0, 256, 1024, 64), 'rail': (0, 320, 1024, 128),
       'truss': (0, 448, 1024, 128), 'scrub0': (0, 576, 256, 256), 'scrub1': (256, 576, 256, 256),
       'weeds0': (512, 576, 256, 256), 'weeds1': (768, 576, 256, 256), 'PORT MERIDIAN': (0, 832, 512, 96),
       'KORVANE LINE': (512, 832, 512, 96), 'MERIDIAN DAWN': (0, 928, 512, 96), 'DRYDOCK': (512, 928, 512, 96)}
CUT_ACROSS = {'mesh': 8.0, 'barb': 8.0, 'rail': 8.8, 'truss': 16.0}      # metres in one picture width


def cutouts_picture():
    img = Image.new('RGBA', (1024, 1024), (150, 150, 146, 0))
    d = ImageDraw.Draw(img)
    r = np.random.default_rng(5)
    wire = (168, 172, 172, 255)
    for k in range(-256, 1280, 16):
        d.line((k, 0, k + 256, 256), fill=wire, width=2)
        d.line((k, 256, k + 256, 0), fill=(138, 142, 142, 255), width=2)
    d.line((0, 3, 1024, 3), fill=wire, width=7)
    d.line((0, 252, 1024, 252), fill=(110, 110, 108, 255), width=6)
    for y in (268, 286, 304):
        d.line((0, y, 1024, y), fill=(150, 146, 140, 255), width=3)
        for x in range(8, 1024, 32):
            d.line((x - 5, y - 6, x + 5, y + 6), fill=(160, 150, 140, 255), width=2)
            d.line((x - 5, y + 6, x + 5, y - 6), fill=(130, 120, 110, 255), width=2)
    white = (235, 235, 232, 255)
    for y, w in ((325, 9), (365, 5), (402, 5)):
        d.line((0, y, 1024, y), fill=white, width=w)
    for x in range(0, 1025, 128):
        d.line((x, 320, x, 448), fill=(215, 215, 212, 255), width=9)
    d.line((0, 454, 1024, 454), fill=white, width=13)
    d.line((0, 569, 1024, 569), fill=(200, 200, 198, 255), width=13)
    for x in range(0, 1024, 128):
        d.line((x, 569, x + 64, 454), fill=white, width=10)
        d.line((x + 64, 454, x + 128, 569), fill=(205, 205, 200, 255), width=10)
    for key, warm in (('scrub0', 0), ('scrub1', 1)):
        x0, y0, w, h = CUT[key]
        for _ in range(520):                                    # twigs and small leaves in a dome
            a, q = r.random() * math.pi, r.random() ** 0.5
            x, y = x0 + 128 + 118 * q * math.cos(a), y0 + 250 - 215 * q * math.sin(a)
            tone = 0.55 + 0.45 * r.random() * (0.4 + q * math.sin(a))
            c = tuple(int(v * tone) for v in ((196, 184, 118) if warm else (150, 160, 98))) + (255,)
            if _ % 6 == 0:
                d.line((x0 + 128, y0 + 254, x, y), fill=(112, 92, 66, 255), width=3)
            s = 4 + 7 * r.random()
            d.ellipse((x - s, y - s * 0.7, x + s, y + s * 0.7), fill=c)
    for key in ('weeds0', 'weeds1'):
        x0, y0, w, h = CUT[key]
        for _ in range(90):
            x = x0 + 30 + 196 * r.random()
            lean, tall = r.normal(0, 26), 90 + 150 * r.random()
            tone = 0.6 + 0.4 * r.random()
            c = tuple(int(v * tone) for v in (222, 196, 120)) + (255,)
            d.line((x, y0 + 256, x + lean * 0.4, y0 + 256 - tall * 0.6, min(max(x + lean, x0 + 6), x0 + 250),
                    y0 + 256 - tall), fill=c, width=4)
    for key in list(CUT)[8:]:
        x, y, w, h = CUT[key]
        fitted(d, (x + 6, y + 8, w - 12, h - 16), key, (246, 246, 242, 255))
    return np.asarray(img) / 255


# Signs: key -> (pixels wide, high, back, ink, lines, typeface)
SERIF, SANS, MONO = 'liberation/LiberationSerif-Bold', 'liberation/LiberationSans-Bold', 'dejavu/DejaVuSans-Bold'
SIGNS = {
    'port': (512, 88, '#1d3f5c', '#f4f1e6', ['PORT MERIDIAN', 'TERMINAL 2 - GATE A'], SANS),
    'customs': (512, 40, '#e9e4d4', '#23405a', ['CUSTOMS & PORT OFFICE'], SERIF),
    'tideway': (512, 88, '#d9dcd6', '#b13a22', ['TIDEWAY FREIGHT'], SANS),
    'coldstar': (512, 88, '#22577a', '#eef4f4', ['COLDSTAR STORAGE'], MONO),
    'brewery': (512, 128, '#1f2d24', '#e6c67a', ['DRYDOCK', 'BREWING COMPANY'], SERIF),
    'steel': (512, 128, '#3a2c26', '#f0d9b0', ['ANVIL & SONS', 'STEEL FOUNDRY'], SANS),
    'mill': (512, 88, '#8c4a35', '#ecdcc0', ['WHITLOCK MILL'], SERIF),
    'lofts': (512, 88, '#20262b', '#f0ece0', ['BOILERHOUSE STUDIOS'], MONO),
    'storage': (512, 88, '#e07b1c', '#fff8ea', ['LOCKHAVEN', 'SELF STORAGE'], SANS),
    'diner': (512, 128, '#c2272d', '#fff3d8', ["DOTTIE'S", 'DINER - OPEN 24 HOURS'], SERIF),
    'laundry': (256, 40, '#2f8fa8', '#ffffff', ['SUDS LAUNDRY'], SANS),
    'pawn': (256, 40, '#f0c21c', '#1d1d1d', ['PAWN & LOAN'], SANS),
    'noodle': (256, 40, '#a31f1f', '#ffe9a8', ['LUCKY NOODLE'], SERIF),
    'liquor': (256, 40, '#1f6b3a', '#fff6d8', ['EAST LIQUOR'], SANS),
    'tattoo': (256, 40, '#16161a', '#ef5a8a', ['BLACK TIDE TATTOO'], SERIF),
    'thrift': (256, 40, '#6c4a86', '#fdf0d0', ['SECOND SPIN'], MONO),
    'bar': (512, 128, '#5a1f1a', '#ffd98a', ['THE', 'DRY WELL', 'COLD BEER - POOL'], SERIF),
    'trailers': (512, 88, '#4c7a74', '#fff4d6', ['CACTUS ROW', 'MOBILE HOME PARK'], SERIF),
    'airfield': (512, 88, '#d8d2c0', '#2c4a66', ['HOLLOW CREEK AIRFIELD'], SANS),
    'scrap': (512, 88, '#e8dcc0', '#a8281c', ['BIG LOU SCRAP', 'CASH FOR CARS'], SANS),
    'works': (256, 40, '#d6d2c6', '#2b2b2b', ['COLLINS WELDING'], SANS),
    'glass': (256, 40, '#31506b', '#f2f2ea', ['EASTSIDE GLASS'], SANS),
    'tyres': (256, 40, '#1c1c1c', '#f3c51e', ['TREAD TYRES'], MONO),
    'taco': (256, 40, '#e94f37', '#fff2cc', ['TACO LUNA'], SERIF),
    'burger': (256, 40, '#2d6a6a', '#ffd76a', ['BURGER BARGE'], SANS),
    'coffee': (256, 40, '#3b2a22', '#f0dcc0', ['SLOW DRIP'], SERIF),
    'rivet': (256, 40, '#26343a', '#f0b45a', ['THE RIVET TAPROOM'], SERIF),
    'print': (256, 40, '#ece4d2', '#7a2f2a', ['HARLOW PRINTWORKS'], SERIF),
    'timber': (256, 40, '#2f5a3c', '#f5e6bd', ['COAST TIMBER'], SANS),
    'readymix': (256, 40, '#e6e2d8', '#1f5c78', ['BAYSIDE READY-MIX'], SANS),
    'bodyshop': (256, 40, '#3a2b56', '#ffcf4a', ["TITO'S BODY SHOP"], SANS),
    'gym': (256, 40, '#8f241e', '#fff4dc', ['IRON PIER BOXING'], SANS),
    'carwash': (256, 40, '#1f86b5', '#ffffff', ['BUBBLE BAY CAR WASH'], SANS),
    'cafe': (256, 40, '#d9822b', '#fff8e2', ['LONG HAUL CAFE'], MONO),
    'records': (256, 40, '#1c1c22', '#f28fae', ['WAX & WIRE RECORDS'], MONO),
    'rooms': (256, 40, '#214a42', '#f3e3b0', ['HOTEL FULTON - ROOMS'], SERIF),
    'bonded': (256, 40, '#39424a', '#e8d9a6', ['BONDED STORES 11-12'], SANS),
    'motel': (256, 40, '#f3e3c4', '#b3433a', ['DESERT ROSE MOTEL'], SERIF),
    'lastgas': (256, 40, '#e2d8bf', '#8c3a2c', ['LAST CHANCE GAS'], SANS),
    'drivein': (256, 40, '#1d2350', '#ffd35c', ['STARDUST DRIVE-IN'], SANS),
    'tonight': (256, 40, '#f4ecd6', '#b3261e', ['TONIGHT: THE LONG TIDE'], SANS),
    'danger': (128, 88, '#f0c21c', '#1d1d1d', ['DANGER', 'FLAMMABLE'], SANS),
    'visitors': (128, 88, '#f2f2ee', '#b1261e', ['STOP', 'REPORT', 'TO GATE'], SANS),
    'lease': (128, 88, '#f4f4f0', '#1d4c8c', ['FOR', 'LEASE'], SANS),
    'keepout': (128, 88, '#f2f2ee', '#b1261e', ['PRIVATE', 'KEEP OUT'], SANS),
    'plane': (128, 48, '#efeadc', '#24486c', ['SR-27M'], SANS),
    'hazard': (256, 32, '#f0c21c', '#1d1d1d', [], SANS),
    **{f'n{k}': (48, 48, '#e9e6da', '#25282b', [str(k)], SANS) for k in range(1, 9)},
}


@functools.lru_cache(None)
def sign_cells():
    """Where each sign lies in the atlas: rows of equal height."""
    out, x, y, row = {}, 0, 0, 0
    for key, (w, h, *_rest) in sorted(SIGNS.items(), key=lambda q: (-q[1][1], -q[1][0])):
        if x + w > 1024:
            x, y, row = 0, y + row, 0
        out[key] = (x, y, w, h)
        x, row = x + w, max(row, h)
    assert y + row <= 1024
    return out


def signs_picture():
    img = Image.new('RGB', (1024, 1024), '#777777')
    d = ImageDraw.Draw(img)
    for key, (x, y, w, h) in sign_cells().items():
        _, _, back, ink, lines, face = SIGNS[key]
        d.rectangle((x, y, x + w - 1, y + h - 1), fill=back)
        if key == 'hazard':
            stripes = Image.new('RGB', (w, h), back)            # apart, so they stay in their cell
            for k in range(-32, w, 32):
                ImageDraw.Draw(stripes).polygon([(k, h), (k + 16, h), (k + 48, 0), (k + 32, 0)], fill=ink)
            img.paste(stripes, (x, y))
            continue
        edge = max(2, h // 24)
        d.rectangle((x + edge, y + edge, x + w - 1 - edge, y + h - 1 - edge), outline=ink, width=max(1, edge // 2))
        share = [1.0] if len(lines) == 1 else ([0.62, 0.38] if len(lines) == 2 else [0.2, 0.52, 0.28])
        top, room = y + 3 * edge, h - 6 * edge
        for text, part in zip(lines, share):
            fitted(d, (x + 4 * edge, top + room * part * 0.1, w - 8 * edge, room * part * 0.8), text, ink, face)
            top += room * part
    a = np.asarray(img) / 255
    n = cloud(1024, 6, 6, 91)
    return mix(a, (0.62, 0.54, 0.44), np.clip((n - 0.56) * 2.4, 0, 0.42)) * (0.9 + 0.16 * n)[..., None]


material('wo_sheet', 5.12, sheet_picture)
material('wo_brick', (6.72, 6.0), brick_picture)
material('wo_concrete', 8.0, concrete_picture)
material('wo_steel', 8.0, steel_picture)
material('wo_wood', 2.56, wood_picture)
material('wo_dirt', 10.0, dirt_picture, alpha='BLEND')
material('wo_container', 1, container_picture)
material('wo_openings', 1, openings_picture)
material('wo_cutouts', 1, cutouts_picture, alpha='MASK')
material('wo_signs', 1, signs_picture)

# --- Building tools ----------------------------------------------------------------


def cut_uv(atlas, key, side=1024, inset=1.5):
    x, y, w, h = atlas[key]
    return ((x + inset) / side, 1 - (y + h - inset) / side, (x + w - inset) / side, 1 - (y + inset) / side)


def part_uv(uv, u0, v0, u1, v1):
    """A piece of an atlas cell, the piece given in shares of the cell."""
    a, b, c, d = uv
    return a + (c - a) * u0, b + (d - b) * v0, a + (c - a) * u1, b + (d - b) * v1


def bar(m, a, b, size, colour='#ffffff', mat='wo_steel', role=NOCOL, sides=4):
    """A beam or pipe without end caps: 8 triangles."""
    return m.tube(mat, [a, b], size * (0.707 if sides == 4 else 0.5), sides, colour, role, caps=False)


def facade(m, mat, a, b, z0, z1, holes=(), colour='#ffffff', depth=0.25, dirt=1.4, whole=None, role=SOLID, sill=None,
           pane=NOCOL):
    """A wall from a to b (a on the left, seen from outside) with real recesses.

    holes: (from, to, bottom, top, cell[, tint]) in metres along the wall and
    local heights; cell names a picture in OPEN, None leaves a way through.
    The wall darkens towards the ground over `dirt` metres and a little under
    its top. whole: the wall's (bottom, top) when this is only a band of it.
    sill: colour of a stone sill under every hole that starts above 0.5 m."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = np.linalg.norm(b - a)
    d = (b - a) / n
    inward = np.array([-d[1], d[0]])
    low, high = whole or (z0, z1)
    sx, sy = MATERIALS[mat].size
    base = rgb(colour)

    def tone(z):
        foot = 0.58 + 0.42 * min(1.0, max(0.0, (z - max(low, 0)) / dirt)) if dirt else 1.0
        return foot * (0.80 if z > high - 0.02 else 1.0)

    def at(u, z, back=0.0):
        p = a + d * u + inward * back
        return p[0], p[1], z

    def piece(u0, u1, v0, v1):
        c = np.array([base * tone(v) for v in (v0, v0, v1, v0, v1, v1)])
        t = np.array([[u, 1 - v] for u, v in ((u0 / sx, v0 / sy), (u1 / sx, v0 / sy), (u1 / sx, v1 / sy),
                                              (u0 / sx, v0 / sy), (u1 / sx, v1 / sy), (u0 / sx, v1 / sy))])
        q = at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)
        m.tris(mat, [q[0], q[1], q[2], q[0], q[2], q[3]], t, c, role)
    holes = [h for h in holes if h[2] < z1 - 0.01 and h[3] > z0 + 0.01]
    cuts = sorted({0.0, n, *(u for h in holes for u in h[:2])})
    columns = []
    for u0, u1 in zip(cuts, cuts[1:]):
        if u1 - u0 < 1e-4:
            continue
        mid = (u0 + u1) / 2
        runs, z = [], z0
        for h in sorted((h for h in holes if h[0] < mid < h[1]), key=lambda h: h[2]):
            if h[2] > z + 1e-4:
                runs.append((z, h[2]))
            z = max(z, h[3])
        if z < z1 - 1e-4:
            runs.append((z, z1))
        if columns and columns[-1][2] == runs:
            columns[-1][1] = u1
        else:
            columns.append([u0, u1, runs])
    edge = max(low, 0) + dirt
    for u0, u1, runs in columns:
        for v0, v1 in runs:
            stops = [v0] + ([edge] if dirt and v0 + 0.1 < edge < v1 - 0.1 else []) \
                + ([high - 0.7] if z1 >= high and v0 < high - 0.8 < v1 and high - 0.8 > edge else []) + [v1]
            for p, q in zip(stops, stops[1:]):
                piece(u0, u1, p, q)
    for u0, u1, v0, v1, key, *more in holes:
        c0, c1 = max(v0, z0), min(v1, z1)
        side = tuple(base * 0.62)
        m.quad(mat, at(u0, c0), at(u0, c0, depth), at(u0, c1, depth), at(u0, c1), colour=side, role=role)
        m.quad(mat, at(u1, c0, depth), at(u1, c0), at(u1, c1), at(u1, c1, depth), colour=side, role=role)
        if c1 == v1:
            m.quad(mat, at(u0, v1), at(u0, v1, depth), at(u1, v1, depth), at(u1, v1), colour=tuple(base * 0.4), role=role)
        if c0 == v0 and v0 > 0.1 and not (sill and v0 > 0.5):   # a stone sill reaches in and covers it
            m.quad(mat, at(u0, v0), at(u1, v0), at(u1, v0, depth), at(u0, v0, depth), colour=tuple(base * 0.8), role=role)
        if key:
            uv = part_uv(cut_uv(OPEN, key), 0, (c0 - v0) / (v1 - v0), 1, (c1 - v0) / (v1 - v0))
            m.quad('wo_openings', at(u0, c0, depth), at(u1, c0, depth), at(u1, c1, depth), at(u0, c1, depth), uv,
                   more[0] if more else '#ffffff', role=SOLID if pane == SOLID else NOCOL)
        if sill and v0 > 0.5 and c0 == v0:
            p = a + d * (u0 + u1) / 2 + inward * (depth - 0.16) / 2
            turn = math.degrees(math.atan2(d[1], d[0]))
            m.box('wo_concrete', (p[0], p[1], v0 - 0.16), (u1 - u0 + 0.3, depth + 0.16, 0.16), turn, sill, NOCOL, faces='stb')
    return m


def even(length, count, width, z0, z1, cells, margin=0.0, tints=None):
    """`count` equal holes spread along a wall; cells are taken in turn."""
    step = (length - 2 * margin) / count
    out = []
    for k in range(count):
        c = margin + step * (k + 0.5)
        pick = (k * 7 + int(z0 * 10) * 5 + k // 3) % len(cells)      # mixed, or lit windows line up in columns
        out.append((c - width / 2, c + width / 2, z0, z1, cells[pick], *([tints[k % len(tints)]] if tints else [])))
    return out


def shell(m, mat, w, d, z0, z1, holes=None, sides='senw', at=(0, 0), **more):
    """Four facades round a w x d plan. Holes per side, measured from its left end
    seen from outside. A solid core stops players behind the panes."""
    x, y = at
    p = {'s': ((-1, -1), (1, -1)), 'e': ((1, -1), (1, 1)), 'n': ((1, 1), (-1, 1)), 'w': ((-1, 1), (-1, -1))}
    for s in sides:
        a, b = (((x + i * w / 2), (y + j * d / 2)) for i, j in p[s])
        facade(m, mat, a, b, z0, z1, (holes or {}).get(s, ()), **more)
    return m


def core(m, w, d, z0, z1, at=(0, 0), inset=0.1):
    """Collision for a building nobody enters."""
    return m.box('plain', (*at, z0), (w - 2 * inset, d - 2 * inset, z1 - z0), role=COL)


def sign(m, key, a, b, z0, out=0.12, height=None, posts=False):
    """A sign board from a to b (seen with a on the left), its foot at z0. The
    height follows the picture unless given."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = np.linalg.norm(b - a)
    cell = sign_cells()[key]
    h = height or n * cell[3] / cell[2]
    d = (b - a) / n
    o = np.array([d[1], -d[0]])
    c = (a + b) / 2 + o * out / 2
    m.box('plain', (*c, z0), (n + 0.06, out, h), math.degrees(math.atan2(d[1], d[0])), '#3b3a38', NOCOL)
    p, q = a + o * (out + 0.02), b + o * (out + 0.02)
    m.quad('wo_signs', (*p, z0 + 0.03), (*q, z0 + 0.03), (*q, z0 + h - 0.03), (*p, z0 + h - 0.03),
           cut_uv(sign_cells(), key), role=NOCOL)
    if posts:
        for k in (0.12, 0.88):
            e = a + (b - a) * k - o * 0.06
            bar(m, (*e, -0.6), (*e, z0 + h), 0.14, '#6d6a64')
    return h


def letters(m, key, a, b, z0, colour='#ffffff', out=0.04):
    """Painted letters straight on a wall."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    n = np.linalg.norm(d)
    o = np.array([d[1], -d[0]]) / n * out
    h = n * CUT[key][3] / CUT[key][2]
    m.quad('wo_cutouts', (*(a + o), z0), (*(b + o), z0), (*(b + o), z0 + h), (*(a + o), z0 + h), cut_uv(CUT, key),
           colour, NOCOL)


def strip(m, key, a, b, height, colour='#ffffff', solid=False):
    """A tiling cut-out (railing, mesh, truss) standing on the line a-b in 3D."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = np.linalg.norm(b - a)
    x, y, w, h = CUT[key]
    up = np.array([0, 0, height])
    m.quad('wo_cutouts', a, b, b + up, a + up, (0, 1 - (y + h - 1) / 1024, n / CUT_ACROSS[key], 1 - (y + 1) / 1024),
           colour, NOCOL)
    if solid:
        m.quad('plain', a, b, b + up, a + up, role=COL)


def fence(m, points, ground, height=2.4, barbed=True, gaps=(), colour='#ffffff'):
    """Chain-link along points with posts; gaps are shapely shapes left open."""
    line = LineString(points)
    if gaps:
        line = line.difference(shapely.union_all(list(gaps)))
    for piece in shapely.get_parts(line):
        c = list(piece.coords)
        for a, b in zip(c, c[1:]):
            n = max(1, round(math.dist(a, b) / 7.0))
            p = np.linspace(a, b, n + 1)
            z = [ground(*q) for q in p]
            for k in range(n):
                q0, q1 = (*p[k], z[k] - 0.05), (*p[k + 1], z[k + 1] - 0.05)
                strip(m, 'mesh', q0, q1, height, colour, solid=True)
                if barbed:
                    strip(m, 'barb', (*p[k], z[k] + height - 0.05), (*p[k + 1], z[k + 1] + height - 0.05), 0.42, colour)
            for q, h in zip(p, z):
                bar(m, (*q, h - 0.3), (*q, h + height + (0.4 if barbed else 0.05)), 0.07, '#8d918f')
    return m


def stairs(m, foot, turn, width, rise, run, colour='#ffffff', mat='wo_steel', rails=True, solid=False):
    """Steps going up along local +y from foot (x, y, z). Players climb a ramp."""
    r = rot2(turn)
    n = max(2, round(rise / 0.2))

    def p(u, v, z):
        q = r @ (u, v)
        return foot[0] + q[0], foot[1] + q[1], foot[2] + z
    for k in range(n):
        c = p(0, (k + 0.5) * run / n, k * rise / n)
        if solid:
            m.box(mat, (c[0], c[1], foot[2] - 0.3), (width, run / n, (k + 1) * rise / n + 0.3), turn, colour, NOCOL, faces='swet')
        else:
            m.box(mat, (c[0], c[1], c[2] + rise / n - 0.05), (width, run / n + 0.03, 0.05), turn, colour, NOCOL, faces='st')
    m.quad('plain', p(-width / 2, 0, 0), p(width / 2, 0, 0), p(width / 2, run, rise), p(-width / 2, run, rise), role=COL)
    for s in (-1, 1):
        if not solid:
            bar(m, p(s * width / 2, 0, 0.0), p(s * width / 2, run, rise - 0.05), 0.12, colour)
        if rails:
            strip(m, 'rail', p(s * width / 2, 0, 0.05), p(s * width / 2, run, rise + 0.05), 1.05, solid=True)
    return m


def roof_sheet(m, a, b, c, d, colour, thick=0.16, mat='wo_sheet'):
    """A sloping roof slab, eaves a-b, ridge d-c, ribs running up it."""
    m.quad(mat, a, b, c, d, colour=colour)
    drop = np.array([0, 0, -thick])
    a, b, c, d = (np.asarray(q, float) for q in (a, b, c, d))
    for p, q in ((a, b), (b, c), (d, a)):
        m.quad('plain', p + drop, q + drop, q, p, colour=tuple(rgb(colour) * 0.55), role=NOCOL)


def shed(m, w, d, h, rise, wall='#ffffff', roof='#ffffff', holes=None, plinth=1.0, sink=-1.5, mat='wo_sheet', along='x',
         enter=False, over=0.5, plinth_colour='#ffffff', vents=0, trim='#d8d6cf'):
    """A gabled hall. plinth: height of the concrete foot. along: the ridge's axis."""
    if plinth:
        shell(m, 'wo_concrete', w, d, sink, plinth, holes, whole=(sink, h), colour=plinth_colour, depth=0.3)
    shell(m, mat, w, d, plinth or sink, h, holes, whole=(sink, h), colour=wall, depth=0.3)
    x, y = w / 2, d / 2
    dark = tuple(rgb(wall) * 0.86)
    if along == 'x':
        ends = [((x, -y), (x, y)), ((-x, y), (-x, -y))]
        slopes = [((-x - over, -y - over), (x + over, -y - over), (x + over, 0), (-x - over, 0)),
                  ((x + over, y + over), (-x - over, y + over), (-x - over, 0), (x + over, 0))]
        drop = rise * over / y
    else:
        ends = [((-x, -y), (x, -y)), ((x, y), (-x, y))]
        slopes = [((x + over, -y - over), (x + over, y + over), (0, y + over), (0, -y - over)),
                  ((-x - over, y + over), (-x - over, -y - over), (0, -y - over), (0, y + over))]
        drop = rise * over / x
    for a, b in ends:
        mid = (np.array(a) + b) / 2
        n = math.dist(a, b) / 5.12
        m.tris(mat, [(*a, h), (*b, h), (*mid, h + rise)], [(0, -h / 5.12), (n, -h / 5.12), (n / 2, -(h + rise) / 5.12)], dark)
    for a, b, c, e in slopes:
        roof_sheet(m, (*a, h - drop + 0.08), (*b, h - drop + 0.08), (*c, h + rise + 0.08), (*e, h + rise + 0.08), roof)
    ridge = [(-x - over, 0, h + rise + 0.1), (x + over, 0, h + rise + 0.1)] if along == 'x' \
        else [(0, -y - over, h + rise + 0.1), (0, y + over, h + rise + 0.1)]
    bar(m, *ridge, 0.34, trim)
    for s in (-1, 1):                                       # corner trims and downpipes
        for t in (-1, 1):
            m.box('wo_steel', (s * x, t * y, sink), (0.22, 0.22, h - sink - 0.1), colour=trim, role=NOCOL, faces='nsew')
    for k in range(vents):
        f = (k + 0.5) / vents - 0.5
        px, py = (f * w, 0) if along == 'x' else (0, f * d)
        m.box('wo_steel', (px, py, h + rise - 0.2), (1.3, 1.3, 1.0), colour='#c9c9c4', role=NOCOL, faces='nsew')
        m.box('wo_steel', (px, py, h + rise + 0.95), (1.8, 1.8, 0.16), colour='#a5a49e', role=NOCOL)
    if not enter:
        core(m, w, d, sink, h)
    return m


def drum(m, mat, x, y, z0, z1, r, sides=20, colour='#ffffff', role=SOLID, roof='#ffffff', dome=0.0, r1=None, dirt=True):
    """An upright cylinder (or cone, with r1) with a flat, coned or domed top."""
    r1 = r if r1 is None else r1
    a = np.linspace(0, math.tau, sides + 1)
    ring0 = np.column_stack([x + r * np.cos(a), y + r * np.sin(a)])
    ring1 = np.column_stack([x + r1 * np.cos(a), y + r1 * np.sin(a)])
    sx, sy = MATERIALS[mat].size
    around = max(1, round(math.tau * r / sx)) / sides
    for k in range(sides):
        m.quad(mat, (*ring0[k], z0), (*ring0[k + 1], z0), (*ring1[k + 1], z1), (*ring1[k], z1),
               (k * around, 0, (k + 1) * around, (z1 - z0) / sy), colour, role, grade=(0.62, 1.0) if dirt else None)
        if dome or roof:
            m.tris(mat, [(*ring1[k], z1), (*ring1[k + 1], z1), (x, y, z1 + dome)],
                   [ring1[k] / sx, ring1[k + 1] / sx, (x / sx, y / sy)], roof, role)
    return m


def rails_round(m, x, y, z, r, sides=16, skip=()):
    a = np.linspace(0, math.tau, sides + 1)
    for k in range(sides):
        if k not in skip:
            strip(m, 'rail', (x + r * math.cos(a[k]), y + r * math.sin(a[k]), z),
                  (x + r * math.cos(a[k + 1]), y + r * math.sin(a[k + 1]), z), 1.05)


def wheel(m, x, y, z, r, wide, colour='#1b1b1c', hub='#8f8c86', sides=9, discs=(-1, 1)):
    """A tyre whose axle runs along y; discs: which of its two faces show."""
    a = np.linspace(0, math.tau, sides + 1)
    c, s = r * np.cos(a), r * np.sin(a)
    for k in range(sides):
        m.quad('plain', (x + c[k], y + wide / 2, z + s[k]), (x + c[k], y - wide / 2, z + s[k]),
               (x + c[k + 1], y - wide / 2, z + s[k + 1]), (x + c[k + 1], y + wide / 2, z + s[k + 1]), colour=colour, role=NOCOL)
        for t in discs:
            m.tris('plain', [(x + c[k], y + t * wide / 2, z + s[k]), (x + c[k + 1], y + t * wide / 2, z + s[k + 1]),
                             (x, y + t * wide / 2, z)], np.zeros((3, 2)), colour, NOCOL)
            h = 0.52
            m.tris('plain', [(x + c[k] * h, y + t * (wide / 2 + 0.02), z + s[k] * h),
                             (x + c[k + 1] * h, y + t * (wide / 2 + 0.02), z + s[k + 1] * h), (x, y + t * (wide / 2 + 0.02), z)],
                   np.zeros((3, 2)), hub, NOCOL)


def frustum(m, mat, low, high, z0, z1, colour='#ffffff', faces='nsewt', role=NOCOL, sides_colour=None):
    """A box whose top differs from its bottom; low, high = (x0, x1, y0, y1)."""
    def ring(q, z):
        return [(q[0], q[2], z), (q[1], q[2], z), (q[1], q[3], z), (q[0], q[3], z)]
    a, b = ring(low, z0), ring(high, z1)
    for k, f in enumerate('senw'):
        if f in faces:
            j = (k + 1) % 4
            m.quad(mat, a[k], a[j], b[j], b[k], colour=sides_colour or colour, role=role)
    if 't' in faces:
        m.quad(mat, *b, colour=colour, role=role)
    return m


SLABS = np.array([(1, 1, 1), (1.05, 1.0, 0.92), (0.97, 0.98, 1), (1, 1, 1), (0.66, 0.65, 0.66), (1.16, 1.12, 1.05), (1.02, 0.95, 0.86), (0.95, 0.96, 0.97),
                  (1, 1, 1), (0.80, 0.83, 0.87), (1.08, 1.0, 0.90)])


def yard(m, shape, tint=None, mat='wo_concrete', colour='#ffffff', cell=8, lift=YARD, role=SOLID):
    """Paving that follows the ground, its kerb hidden in the block's grass. Slabs
    of `cell` metres were poured in different years: each has its own tone."""
    def spots(x, y):
        k = 0.62 + 0.62 * plan.fbm(x, y, 42, 71, 3)
        i, j = (np.floor(v.reshape(-1, 3).mean(1) / cell).astype(int) for v in (x, y))
        slab = SLABS[(i * 7 + j * 13 + (i // 3) * (j // 2) * 5) % len(SLABS)]
        return (k if tint is None else k * tint(x, y))[:, None] * np.repeat(slab, 3, axis=0)
    m.poly(mat, shape, lambda x, y: plan.height(x, y) + lift, colour, role, cell=cell, tint=spots)
    return m


def dirt(m, shape, colour='#ffffff', fade=6.0, lift=0.19, strength=1.0, cell=5):
    """Bare earth blended into whatever lies under it over `fade` metres. Over a
    `yard` give that one's cell, or its corners poke through on slopes."""
    layer = Mesh().poly('wo_dirt', shape, lambda x, y: plan.height(x, y) + lift, colour, NOCOL, cell=cell,
                        tint=lambda x, y: 0.82 + 0.3 * plan.fbm(x, y, 40, 5, 3))
    rim = shape.boundary
    for p, uv, c in layer.parts.get((NOCOL, 'wo_dirt'), []):
        d = shapely.distance(shapely.points(p[:, 0], p[:, 1]), rim)
        c[:, 3] = np.clip(d / fade, 0, 1) * strength * (0.72 + 0.5 * plan.fbm(p[:, 0], p[:, 1], 14, 8, 2)).clip(0, 1)
    return m.add(layer)


def streaks_on(m, points, lift, colour='#4a4540', alpha=0.45, gauge=1.75, wide=0.7, step=8.0, ground=plan.height):
    """Two soft wheel tracks along a smooth line. gauge 0: one track."""
    p = plan.curve(np.array(points, float), step)[:, :2]
    d = np.gradient(p, axis=0)
    left = np.column_stack([-d[:, 1], d[:, 0]]) / np.linalg.norm(d, axis=1)[:, None]
    tone = rgb(colour)
    fade = np.r_[0, np.full(len(p) - 2, alpha), 0]
    for side in ((-gauge / 2, gauge / 2) if gauge else (0,)):
        rows = [p + left * (side + e * wide / 2) for e in (-1, 0, 1)]
        rows = [np.column_stack([q, ground(q[:, 0], q[:, 1]) + lift]) for q in rows]
        for (a, fa), (b, fb) in (((rows[0], 0), (rows[1], 1)), ((rows[1], 1), (rows[2], 0))):
            q = np.stack([a[:-1], b[1:], b[:-1], a[:-1], a[1:], b[1:]], 1).reshape(-1, 3)
            f = np.stack([fade[:-1] * fa, fade[1:] * fb, fade[:-1] * fb, fade[:-1] * fa, fade[1:] * fa, fade[1:] * fb], 1).reshape(-1)
            m.tris('wo_dirt', q, q[:, :2] / 10, np.column_stack([np.tile(tone, (len(q), 1)), f]), NOCOL)


def painted(m, a, b, z0, shapes, out=0.04):
    """A picture of flat shapes on an upright face from a to b: (shapely shape in
    metres from its lower left corner, colour), the front ones last."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    a = a + np.array((d[1], -d[0])) * out
    front = Polygon()
    for shape, colour in reversed(shapes):
        seen = shape.difference(front)
        front = front.union(shape)
        if seen.is_empty:
            continue
        for p, uv, c in Mesh().poly('plain', seen, 0, colour).parts.get((SOLID, 'plain'), []):
            m.tris('plain', np.column_stack([a[0] + d[0] * p[:, 0], a[1] + d[1] * p[:, 0], z0 + p[:, 1]]), uv, c, NOCOL)


def coast_mural(w, h, seed=0):
    """Shapes for `painted`: a low sun over the bay, ridges, waves and a palm."""
    sky = (('#e9785a', '#f09a62', '#f6bd74', '#f8d995'), ('#2f7f9a', '#59a5ae', '#98c7b8', '#efdcae'), ('#7a4f86', '#b9617f', '#e8836c', '#f6b877'))[seed % 3]
    frame = box(0, 0, w, h)
    out = [(box(0, h * (0.80 - 0.2 * k), w, h * (1.0 - 0.2 * k)), c) for k, c in enumerate(sky)]
    x = w * (0.66 if seed % 2 else 0.34)
    out.append((Point(x, h * 0.42).buffer(h * 0.30, 6), '#fff0b8' if seed % 3 == 1 else '#fbe7a0'))
    for k, c in enumerate(('#8d5a72', '#5b4668') if seed % 3 != 1 else ('#3f7f86', '#2b5f70')):
        u = np.linspace(0, w, 7)
        r = h * (0.42 - 0.08 * k) + h * 0.13 * np.sin(u / w * 9 + seed * 2 + k * 2.4)
        out.append((Polygon([(0, 0), *zip(u, r), (w, 0)]), c))
    for k, c in enumerate(('#2c8f9d', '#f3ead2', '#1f6f86')):
        u = np.linspace(0, w, max(9, int(w)))
        r = h * (0.27 - 0.075 * k) + h * 0.025 * np.cos(u * 1.5 + k * 2)
        out.append((Polygon([(0, 0), *zip(u, r), (w, 0)]), c))
    px, dark = w * (0.16 if seed % 2 else 0.84), '#26313d'
    top = np.array((px + h * 0.08, h * 0.74))
    out.append((Polygon([(px - h * 0.03, 0), (px + h * 0.03, 0), top + (h * 0.015, 0), top - (h * 0.015, 0)]), dark))
    for t in (-0.5, 0.25, 0.95, 2.1, 2.9, 3.65):
        e = np.array((math.cos(t), math.sin(t) * 0.7)) * h * 0.30
        side = np.array((-e[1], e[0])) * 0.16
        out.append((Polygon([top, top + e * 0.5 + side + (0, h * 0.04), top + e - (0, h * 0.05), top + e * 0.45 - side + (0, h * 0.01)]).buffer(0), dark))
    return [(q.intersection(frame), c) for q, c in out]


def lighten(m, ground=lambda x, y: 0.0, high=1.0):
    """Leave out faces nobody can see: undersides less than `high` metres above the
    ground, or resting on something."""
    drawn = [(chunks, k) for (role, _), chunks in m.parts.items() if role in (SOLID, NOCOL) for k in range(len(chunks)) if len(chunks[k][0])]
    if not drawn:
        return m
    t = np.vstack([chunks[k][0] for chunks, k in drawn]).reshape(-1, 3, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    level = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    mid = t.mean(1)
    down, up = np.flatnonzero(level < -0.999), np.flatnonzero(level > 0.95)
    drop = np.zeros(len(t), bool)
    drop[down] = mid[down, 2] < ground(mid[down, 0], mid[down, 1]) + high
    if len(up) and len(down):
        tree = shapely.STRtree(shapely.polygons(t[up][:, :, :2]))
        a, b = tree.query(shapely.points(mid[down][:, :2]), predicate='intersects')
        gap = mid[down[a], 2] - t[up[b], :, 2].mean(1)
        drop[down[a[(gap > -0.12) & (gap < 0.32)]]] = True
    start = 0
    for chunks, k in drawn:
        p, uv, c = chunks[k]
        keep = np.repeat(~drop[start:start + len(p) // 3], 3)
        start += len(p) // 3
        chunks[k] = (p[keep], uv[keep], c[keep])
    return m


class Site:
    """Places meshes in one group of the Explorer and registers their outlines."""

    def __init__(self, world, group):
        self.world, self.group = world, group

    def put(self, name, mesh, x, y, turn=0.0, z=None, foot=None, colour='#8c8a84', light=None, lift=YARD):
        """foot: (w, d) or a local shape: the outline on the radar map."""
        z = plan.height(x, y) + lift if z is None else z
        if name not in self.world.models:
            self.world.model(name, lighten(mesh))
        self.world.place(name, (x, y, z), turn, self.group, light=light)
        if foot is not None:
            shape = foot if hasattr(foot, 'geoms') or hasattr(foot, 'exterior') else \
                box(-foot[0] / 2, -foot[1] / 2, foot[0] / 2, foot[1] / 2)
            self.world.footprints.append((affinity.translate(affinity.rotate(shape, turn, origin=(0, 0)), x, y), colour))
        return z

    def ground(self, name, mesh):
        """A mesh already in world coordinates."""
        self.world.place(self.world.model(name, lighten(mesh, plan.height)), (0, 0, 0), 0, self.group)


def lamp(colour='#ffd9a0', size=1.0, radius=11.0, offset=(0, 0, 4)):
    """A light for `put`. The engine draws a glowing ball `size` across, so it
    is kept small; 12 m is the engine's longest reach."""
    return World.light(colour, size * 0.3, min(radius, 12.0), offset)


# --- Props: containers, wrecks, clutter ---------------------------------------------


L40, L20, WIDE, TALL = 12.19, 6.06, 2.44, 2.59
# The engine deepens colours: sun-bleached paint has to be paler here than it should look.
PAINT = {'red': '#c98476', 'blue': '#86a9c4', 'green': '#94b39a', 'orange': '#e0ab7c', 'grey': '#d6d5cf', 'navy': '#7f90a8',
         'cream': '#ece4cb', 'brown': '#b08c7a'}


def box_picture(m, key, a, b, z0, z1, colour, share=1.0, role=NOCOL, grade=None):
    m.wall('wo_container', a, b, z0, z1, part_uv(cut_uv(BOX, key), 0, 0, share, 1), colour, role, grade)


def container(length, side, colour, detail=0):
    m = Mesh()
    x, y = length / 2, WIDE / 2
    share = 1.0 if length > 8 else 0.5
    i = 0.05 if detail == 0 else 0.0            # skins sit behind the corner posts
    g = (0.80, 1.0)
    box_picture(m, side, (-x, -y + i), (x, -y + i), 0.02, TALL, colour, share, grade=g)
    box_picture(m, side, (x, y - i), (-x, y - i), 0.02, TALL, colour, share, grade=g)
    box_picture(m, 'doors', (x - i, -y), (x - i, y), 0.02, TALL, colour, grade=g)
    box_picture(m, 'front', (-x + i, y), (-x + i, -y), 0.02, TALL, colour, grade=g)
    m.quad('wo_container', (-x, -y, TALL - i), (x, -y, TALL - i), (x, y, TALL - i), (-x, y, TALL - i),
           cut_uv(BOX, 'roof'), colour, NOCOL)
    if detail == 0:
        frame = tuple(rgb(colour) * 0.62)
        for s in (-1, 1):
            for t in (-1, 1):
                m.box('plain', (s * (x - 0.08), t * (y - 0.08), 0), (0.17, 0.17, TALL), colour=frame, role=NOCOL,
                      faces=('e' if s > 0 else 'w') + ('n' if t > 0 else 's'))
            for z in (0.0, TALL - 0.12):
                m.box('plain', (0, s * (y - 0.03), z), (length, 0.07, 0.12), colour=frame, role=NOCOL, faces='nt' if s > 0 else 'st')
        m.box('plain', (0, 0, 0), (length, WIDE, TALL), role=COL, faces='nsewt')
    return m


def open_container(length, colour, through=False, detail=0):
    """Doors swung open, hollow: a place to hide or, open at both ends, a way through."""
    if detail:
        return container(length, 'side2', colour, 1)
    m = Mesh()
    x, y = length / 2, WIDE / 2
    dark = tuple(rgb(colour) * 0.42)
    for s in (1, -1):
        a, b = ((-x, -y), (x, -y)) if s > 0 else ((x, y), (-x, y))
        box_picture(m, 'side2', a, b, 0.05, TALL, colour, role=SOLID, grade=(0.8, 1.0))
        k = 0.07 * s
        box_picture(m, 'inside', (a[0], a[1] + k), (b[0], b[1] + k), 0.12, TALL - 0.07, dark, role=NOCOL)
    m.quad('wo_container', (-x, -y, TALL), (x, -y, TALL), (x, y, TALL), (-x, y, TALL), cut_uv(BOX, 'roof'), colour)
    m.quad('wo_container', (-x, -y, TALL - 0.08), (x, -y, TALL - 0.08), (x, y, TALL - 0.08), (-x, y, TALL - 0.08),
           cut_uv(BOX, 'roof'), dark, NOCOL)
    m.quad('wo_container', (-x, -y, 0.14), (x, -y, 0.14), (x, y, 0.14), (-x, y, 0.14), cut_uv(BOX, 'floor'), '#c8c0b4')
    uv = cut_uv(BOX, 'doors')
    for e in ((1, -1) if through else (1,)):
        m.quad('plain', (e * x, -y, 0), (e * x, y, 0), (e * x, y, 0.14), (e * x, -y, 0.14), colour=dark, role=NOCOL)
        for s in (-1, 1):                                       # leaves folded back along the sides
            a, b = np.array((e * x, s * y)), np.array((e * (x + 0.35), s * (y + 1.12)))
            m.quad('wo_container', (*a, 0.1), (*b, 0.1), (*b, TALL - 0.08), (*a, TALL - 0.08), part_uv(uv, 0.5, 0, 1, 1), colour)
    if not through:
        box_picture(m, 'front', (-x, y), (-x, -y), 0.02, TALL, colour, role=SOLID)
        r = np.random.default_rng(int(length))
        for k in range(4):                                      # what is left of the cargo
            s = 0.6 + 0.4 * r.random()
            m.box('wo_wood', (-x + 0.7 + k * 1.05, (-1) ** k * 0.5, 0.14), (s, s, s), r.random() * 30, '#d0b893', faces='nsewt')
    return m


CAR_PAINT = ['#d9d8d2', '#8fa3b5', '#b98078', '#6f7679', '#e6dfcc', '#8fa08c']
WRECK_PAINT = ['#8d5a3c', '#5e7480', '#8f8b7c', '#7c3b30', '#5f6b4c', '#b09a62']


def car_shell(m, colour, glass=False, squash=1.0, van=False, roof=True):
    """A plain old saloon or van body, 4.6 m, on z 0.32."""
    c, dark = colour, tuple(rgb(colour) * 0.55)
    h = squash
    frustum(m, 'wo_steel', (-2.25, 2.3, -0.86, 0.86), (-2.3, 2.32, -0.92, 0.92), 0.30, 0.62 * h + 0.02, dark)
    frustum(m, 'wo_steel', (-2.3, 2.32, -0.92, 0.92), (-2.2, 2.2, -0.84, 0.84), 0.62 * h, 0.94 * h, c)
    if van:
        low, high = (-2.2, 1.25, -0.86, 0.86), (-2.12, 0.75, -0.78, 0.78)
        top = 1.95 * h
    else:
        low, high = (-1.65, 0.85, -0.82, 0.82), (-1.1, 0.25, -0.64, 0.64)
        top = 1.42 * h
    pane = '#2b3338' if glass else '#0e0d0c'
    frustum(m, 'plain', low, high, 0.94 * h, top, pane, faces='nsew')
    if van:                                                     # closed panels behind the front doors
        frustum(m, 'wo_steel', (-2.22, 0.1, -0.88, 0.88), (-2.14, 0.0, -0.80, 0.80), 0.94 * h, top, c, faces='nsw')
    if roof:
        x0, x1, y0, y1 = high
        m.box('wo_steel', ((x0 + x1) / 2, 0, top - 0.03), (x1 - x0 + 0.1, y1 - y0 + 0.1, 0.07), colour=c, role=NOCOL)
        for s, t in ((0, 2), (0, 3), (1, 2), (1, 3)):
            bar(m, (low[s], low[t], 0.92 * h), (high[s], high[t], top), 0.09, c, sides=3)
        mid = (low[0] * 0.5 + low[1] * 0.5, (high[0] + high[1]) / 2)
        for t in (2, 3):
            bar(m, (mid[0], low[t] * 1.01, 0.92 * h), (mid[1], high[t] * 1.01, top), 0.09, c, sides=3)
    for s in (-1, 1):                                           # empty lamps and a bumper hanging on
        m.box('plain', (2.27, s * 0.62, 0.62 * h), (0.12, 0.34, 0.17), colour='#cfc9b4', role=NOCOL, faces='et')
        m.box('plain', (-2.27, s * 0.68, 0.64 * h), (0.10, 0.26, 0.15), colour='#6d1d17', role=NOCOL, faces='wt')
    m.box('plain', (2.34, 0.08, 0.36), (0.12, 1.7, 0.16), 3, '#8f8c86', NOCOL)
    return m


def wreck(kind, colour, detail=0):
    m = Mesh()
    van = kind == 'van'
    if detail == 0:
        car_shell(m, colour, van=van, roof=kind != 'burnt')
        for k, (x, y) in enumerate(((1.45, -0.8), (1.45, 0.8), (-1.4, -0.8), (-1.4, 0.8))):
            if kind == 'blocks' and k != 1:
                m.box('wo_concrete', (x, y, 0), (0.42, 0.3, 0.34), 8 * k, '#b5b0a6', NOCOL, faces='nsew')
            elif not (kind == 'burnt' and k == 0):
                wheel(m, x, y, 0.27, 0.30, 0.2, sides=8, discs=(np.sign(y),))
        if kind == 'hood':                                      # bonnet up, engine showing
            m.quad('wo_steel', (0.95, -0.8, 0.95), (0.95, 0.8, 0.95), (1.55, 0.8, 1.85), (1.55, -0.8, 1.85), colour=colour, role=NOCOL)
            m.box('plain', (1.55, 0, 0.8), (0.8, 0.7, 0.22), colour='#3a3733', role=NOCOL)
        m.box('plain', (0, 0, 0), (4.5, 1.8, 0.95), role=COL)
        m.box('plain', (-0.4, 0, 0.95), (1.9, 1.5, 1.0 if van else 0.45), role=COL)
    else:
        frustum(m, 'plain', (-2.3, 2.3, -0.9, 0.9), (-2.2, 2.2, -0.84, 0.84), 0.2, 0.94, tuple(rgb(colour) * 0.72))
        low, high, top = ((-2.2, 1.2, -0.85, 0.85), (-2.12, 0.75, -0.78, 0.78), 1.95) if van else ((-1.65, 0.85, -0.8, 0.8), (-1.1, 0.25, -0.64, 0.64), 1.42)
        frustum(m, 'plain', low, high, 0.94, top - 0.1, tuple(rgb(colour) * 0.62) if van else '#2b3134', faces='nsew')
        m.box('plain', ((high[0] + high[1]) / 2, 0, top - 0.1), (high[1] - high[0] + 0.2, 1.5, 0.1), colour=tuple(rgb(colour) * 0.8), role=NOCOL, faces='nsewt')
    return m


def parked(colour, van=False, detail=0):
    """An everyday car on its wheels, for car parks nobody else fills."""
    if detail:
        return wreck('van' if van else 'saloon', colour, 1)
    m = car_shell(Mesh(), colour, glass=True, van=van)
    for x in (1.45, -1.4):
        for y in (-0.8, 0.8):
            wheel(m, x, y, 0.32, 0.32, 0.22, hub='#b9bbb8', sides=8, discs=(np.sign(y),))
    m.box('plain', (0, 0, 0), (4.5, 1.8, 0.95), role=COL)
    m.box('plain', (-0.4, 0, 0.95), (1.9, 1.5, 1.0 if van else 0.45), role=COL)
    return m


def crushed(seed, detail=0):
    """A stack of flattened cars."""
    m, r = Mesh(), np.random.default_rng(seed)
    z = 0.0
    n = 3 + seed % 3
    for k in range(n):
        colour = WRECK_PAINT[(seed * 2 + k) % len(WRECK_PAINT)]
        h = 0.55 + 0.25 * r.random()
        turn, x, y = r.normal(0, 4), r.normal(0, 0.12), r.normal(0, 0.1)
        if detail == 0:
            one = Mesh()
            frustum(one, 'wo_steel', (-2.2, 2.2, -0.92, 0.92), (-2.1, 2.15, -0.86, 0.9), 0.0, h * 0.55, tuple(rgb(colour) * 0.62))
            frustum(one, 'plain', (-1.7, 1.2, -0.84, 0.82), (-1.5, 0.9, -0.8, 0.78), h * 0.55, h * 0.8, '#15120f', 'nsew')
            frustum(one, 'wo_steel', (-1.75, 1.3, -0.88, 0.86), (-1.5, 0.9, -0.8, 0.84), h * 0.78, h, colour)
            for p, uv, c in (q for ch in one.parts.values() for q in ch):       # dents, the same for shared corners
                p += 0.07 * np.sin(p[:, [1, 2, 0]] * 9.1 + seed + k)
            for x1 in (-1.4, 1.4):
                one.box('plain', (x1, -0.9, 0.05), (0.55, 0.1, 0.3), colour='#191817', role=NOCOL, faces='nsewt')
            m.add(one, (x, y, z), turn)
        else:
            m.box('plain', (x, y, z), (4.3, 1.8, h * 0.9), turn, tuple(rgb(colour) * 0.6), NOCOL, faces='nsewt')
        z += h
    if detail == 0:
        m.box('plain', (0, 0, 0), (4.4, 1.9, z), role=COL)
    return m


def rock(seed, detail=0):
    """A boulder: a rough ball, flat below."""
    m, r = Mesh(), np.random.default_rng(seed)
    n, k = (7, 4) if detail == 0 else (5, 2)
    shape = r.random((8, 5)) * 0.34 + 0.8
    ax = 0.75 + 0.5 * r.random(3)

    def p(i, j):
        a, b = i % n * math.tau / n, j / k * math.pi / 2
        s = shape[i % n, j] * (1.0 if j < k else 0.9)
        if j == k:
            a = 0
        return np.array([math.cos(a) * math.cos(b) * ax[0], math.sin(a) * math.cos(b) * ax[1], math.sin(b) * ax[2] * 0.8]) * s - (0, 0, 0.15)
    for i in range(n):
        for j in range(k):
            tone = tuple(np.array([0.60, 0.42, 0.28]) * (0.62 + 0.38 * j / k) * (0.86 + 0.28 * ((i * 7 + j * 3) % 5) / 5))
            m.quad('wo_concrete', p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1), colour=tone, role=SOLID if detail == 0 else NOCOL)
    return m


def tuft(key, w, h, cards=3, colour='#ffffff'):
    m = Mesh()
    for k in range(cards):
        a = k * math.pi / cards + 0.3
        x, y = w / 2 * math.cos(a), w / 2 * math.sin(a)
        m.quad('wo_cutouts', (-x, -y, -0.05), (x, y, -0.05), (x, y, h), (-x, -y, h), cut_uv(CUT, key), colour, NOCOL, grade=(0.6, 1.0))
    return m


def pallets(detail=0):
    m = Mesh()
    for k in range(6 if detail == 0 else 1):
        z, turn = k * 0.145, (k * 37 % 9) - 4
        if detail == 0:
            m.box('wo_wood', (0, 0, z + 0.10), (1.2, 1.0, 0.035), turn, '#d8c4a2', NOCOL, faces='nsewt')
            for y in (-0.45, 0.45):
                q = rot2(turn) @ (0, y)
                m.box('wo_wood', (q[0], q[1], z), (1.2, 0.1, 0.1), turn, '#a6917a', NOCOL, faces='new' if y > 0 else 'sew')
        else:
            m.box('wo_wood', (0, 0, 0), (1.2, 1.0, 0.87), 0, '#9c8058', NOCOL, faces='nsewt')
    if detail == 0:
        m.box('plain', (0, 0, 0), (1.2, 1.0, 0.87), role=COL)
    return m


def oil_drum(colour, detail=0):
    m = Mesh()
    sides = 9 if detail == 0 else 5
    drum(m, 'wo_steel', 0, 0, 0, 0.88, 0.29, sides, colour, NOCOL, roof=tuple(rgb(colour) * 0.7))
    if detail == 0:
        for z in (0.28, 0.58):
            drum(m, 'plain', 0, 0, z, z + 0.04, 0.305, sides, tuple(rgb(colour) * 0.5), NOCOL, roof=None, dirt=False)
        m.box('plain', (0, 0, 0), (0.5, 0.5, 0.88), role=COL)
    return m


def tyre_stack(detail=0):
    m = Mesh()
    for k in range(4):
        x, y = 0.05 * math.sin(k * 2.4), 0.05 * math.cos(k * 3.1)
        drum(m, 'plain', x, y, k * 0.2, k * 0.2 + 0.18, 0.33, 8 if detail == 0 else 5, '#1f1e1e', NOCOL, roof='#121111')
    if detail == 0:
        m.box('plain', (0, 0, 0), (0.6, 0.6, 0.8), role=COL)
    return m


def crates(detail=0):
    m = Mesh()
    for x, y, z, s, t in ((0, 0, 0, 1.2, 4), (1.3, 0.1, 0, 1.0, -7), (0.2, 0.05, 1.2, 0.9, 16)):
        m.box('wo_wood', (x, y, z), (s, s, s), t, '#d6bf9c', NOCOL, faces='nsewt', grade=(0.62, 1.0))
        if detail == 0:
            for u in (-1, 1):
                for v in (-1, 1):
                    q = rot2(t) @ (u * s / 2, v * s / 2)
                    m.box('wo_wood', (x + q[0], y + q[1], z), (0.1, 0.1, s + 0.02), t, '#a68f70', NOCOL, faces='nsew')
            m.box('plain', (x, y, z), (s, s, s), t, role=COL)
    return m


def jersey(detail=0):
    m = Mesh()
    frustum(m, 'wo_concrete', (-1.5, 1.5, -0.3, 0.3), (-1.5, 1.5, -0.12, 0.12), 0, 0.85, '#d8d4c8')
    if detail == 0:
        m.box('plain', (0, 0, 0), (3, 0.5, 0.85), role=COL)
        for s in (-1, 1):
            m.quad('wo_signs', *((x * s, -s * y, z) for x, y, z in ((-1.4, 0.245, 0.28), (1.4, 0.245, 0.28), (1.4, 0.2, 0.52), (-1.4, 0.2, 0.52))),
                   cut_uv(sign_cells(), 'hazard'), role=NOCOL)
    return m


def cactus(kind, detail=0):
    """A tall ribbed cactus with arms."""
    m = Mesh()
    sides, green = (8, '#8fa37a') if detail == 0 else (4, '#7d9168')
    tall = (4.2, 3.0, 5.2)[kind]

    def limb(path, r):
        m.tube('plain', path, r, sides, green, NOCOL, caps=False)
    limb([(0, 0, -0.3), (0, 0, tall * 0.5), (0, 0, tall - 0.25), (0, 0, tall)], [0.24, 0.27, 0.22, 0.04])
    arms = ((0.42, 1.0, 1.7), (0.55, -0.9, 1.2), (0.36, 0.2, 1.4))[: (2, 1, 3)[kind]]
    for k, (z, side, up) in enumerate(arms):
        a = k * 2.3 + (0 if side > 0 else math.pi)
        c, q = math.cos(a), math.sin(a)
        limb([(0.15 * c, 0.15 * q, tall * z), (0.75 * c, 0.75 * q, tall * z + 0.1), (0.85 * c, 0.85 * q, tall * z + 0.5), (0.85 * c, 0.85 * q, tall * z + up)],
             [0.14, 0.17, 0.17, 0.05])
    if detail == 0:
        m.box('plain', (0, 0, 0), (0.45, 0.45, tall), role=COL)
    return m


def dead_tree(detail=0):
    m, r = Mesh(), np.random.default_rng(3)
    sides = 6 if detail == 0 else 3
    m.tube('wo_wood', [(0, 0, -0.3), (0.1, 0, 1.4), (0.35, 0.1, 2.8)], [0.3, 0.22, 0.15], sides, '#a8937c', NOCOL, caps=False)
    for k in range(9 if detail == 0 else 5):
        a, z = k * 2.4, 1.3 + 0.17 * k
        reach = 1.1 + 1.1 * r.random()
        p = np.array((0.1 + 0.08 * k / 3, 0, z))
        q = p + (math.cos(a) * reach * 0.6, math.sin(a) * reach * 0.6, 0.7)
        t = q + (math.cos(a + 0.5) * reach * 0.6, math.sin(a + 0.5) * reach * 0.6, 0.9 + 0.5 * r.random())
        m.tube('wo_wood', [p, q, t], [0.11, 0.07, 0.015], 4 if detail == 0 else 3, '#a8937c', NOCOL, caps=False)
    if detail == 0:
        m.box('plain', (0.1, 0, 0), (0.45, 0.45, 2.6), role=COL)
    return m


def pole(detail=0):
    """A wooden power pole; the wires are part of the ground models."""
    m = Mesh()
    m.tube('wo_wood', [(0, 0, -0.5), (0, 0, 9)], [0.17, 0.12], 7 if detail == 0 else 3, '#a08a72', NOCOL, caps=False)
    m.box('wo_wood', (0, 0, 8.1), (2.6, 0.14, 0.16), colour='#a08a72', role=NOCOL)
    if detail == 0:
        for x in (-1.2, -0.5, 0.5, 1.2):
            m.box('plain', (x, 0, 8.26), (0.1, 0.1, 0.18), colour='#6f8f8a', role=NOCOL)
        for s in (-1, 1):
            bar(m, (0, 0, 7.4), (s * 0.8, 0, 8.15), 0.06, '#8a8c8a')
        m.tube('wo_steel', [(0.35, 0, 6.2), (0.35, 0, 7.1)], 0.24, 8, '#c4c8c4')
        m.box('plain', (0, 0, 0), (0.35, 0.35, 8), role=COL)
    return m


def skip(colour, detail=0):
    """An open steel skip full of rubble."""
    m = Mesh()
    frustum(m, 'wo_steel', (-1.6, 1.6, -0.85, 0.85), (-2.0, 2.0, -0.92, 0.92), 0.06, 1.35, colour, 'nsew')
    frustum(m, 'wo_wood', (-1.8, 1.8, -0.85, 0.85), (-1.0, 0.8, -0.4, 0.4), 1.05, 1.5, '#a5967f')
    if detail == 0:
        for y in (-0.94, 0.94):
            bar(m, (-2.0, y, 1.33), (2.0, y, 1.33), 0.1, colour)
            for x in (-1.0, 0, 1.0):
                m.box('wo_steel', (x, y * 0.97, 0.1), (0.1, 0.08, 1.2), colour=colour, role=NOCOL)
        for k in range(5):
            bar(m, (-1.2 + k * 0.5, -0.5, 1.2), (-0.9 + k * 0.45, 0.6, 1.75 + 0.1 * (k % 3)), 0.09, '#b99a72', 'wo_wood')
        m.box('plain', (0, 0, 0), (3.6, 1.8, 1.4), role=COL)
    return m


def dumpster(detail=0):
    m = Mesh()
    frustum(m, 'wo_steel', (-0.9, 0.9, -0.55, 0.5), (-0.95, 0.95, -0.65, 0.55), 0.18, 1.2, '#8fae9a', 'nsew')
    m.quad('plain', (-0.97, -0.68, 1.15), (0.97, -0.68, 1.15), (0.97, 0.56, 1.42), (-0.97, 0.56, 1.42), colour='#3b4642', role=NOCOL)
    for x in ((-0.95, 0.95) if detail == 0 else ()):
        m.tris('wo_steel', [(x, -0.66, 1.15), (x, 0.56, 1.15), (x, 0.56, 1.42)], np.zeros((3, 2)), '#8fae9a', NOCOL)
        m.box('plain', (x * 1.02, 0, 0.75), (0.08, 0.7, 0.14), colour='#5d7567', role=NOCOL)
        for y in (-0.45, 0.4):
            m.box('plain', (x * 0.85, y, 0), (0.1, 0.16, 0.2), colour='#1d1e1e', role=NOCOL)
    if detail == 0:
        m.box('plain', (0, 0, 0), (1.9, 1.2, 1.35), role=COL)
    return m


def yard_lamp(detail=0):
    """A tall floodlight mast for yards."""
    m = Mesh()
    m.tube('plain', [(0, 0, -0.3), (0, 0, 14)], [0.16, 0.09], 6 if detail == 0 else 3, '#8a8f90', NOCOL, caps=False)
    for x in ((-0.7, 0.7) if detail == 0 else (0,)):
        m.box('plain', (x, -0.2, 13.8), (1.0 if detail == 0 else 2.4, 0.5, 0.3), 0, '#e9e4cf', NOCOL)
    if detail == 0:
        m.box('plain', (0, 0, 13.7), (2.4, 0.12, 0.12), colour='#6f7374', role=NOCOL)
        m.box('wo_concrete', (0, 0, -0.3), (0.8, 0.8, 0.9), colour='#d0ccc0')
    return m


def make_props(world):
    def add(name, make, *args):
        world.prop_model('wo_' + name, lighten(make(*args, 0)), lighten(make(*args, 1)))
    for k, (name, colour) in enumerate(PAINT.items()):
        add(f'box40_{name}', container, L40, f'side{k % 3}', colour)
    for name in ('blue', 'orange', 'grey'):
        add(f'box20_{name}', container, L20, 'side2', PAINT[name])
    add('open_blue', open_container, L40, PAINT['blue'], False)
    add('open_brown', open_container, L20, PAINT['brown'], False)
    add('open_green', open_container, L40, PAINT['green'], True)
    for k, kind in enumerate(('blocks', 'burnt', 'hood', 'van', 'saloon')):
        add(f'wreck_{kind}', wreck, kind, WRECK_PAINT[k] if kind != 'burnt' else '#4a3428')
    for k, colour in enumerate(CAR_PAINT):
        add(f'car{k}', parked, colour, k == 4)
    for k in range(4):
        add(f'crushed{k}', crushed, k)
    for k in range(3):
        add(f'rock{k}', rock, k)
    for key, w, h in (('scrub0', 1.7, 1.2), ('scrub1', 2.2, 1.5), ('weeds0', 0.9, 0.7), ('weeds1', 1.1, 0.85)):
        world.prop_model('wo_' + key, tuft(key, w, h), tuft(key, w, h, 2))
    add('pallets', pallets)
    add('drum_blue', oil_drum, '#2f5d86')
    add('drum_rust', oil_drum, '#8a5236')
    add('tyres', tyre_stack)
    add('crates', crates)
    add('jersey', jersey)
    add('mast', yard_lamp)
    for k in range(3):
        add(f'cactus{k}', cactus, k)
    add('dead_tree', dead_tree)
    add('pole', pole)
    add('skip_yellow', skip, '#e0bb72')
    add('skip_blue', skip, '#8fa9bf')
    add('dumpster', dumpster)
    add('lorry_tideway', lorry, '#d8957f', 'box', 'tideway')
    add('lorry_white', lorry, '#9db9cc', 'box', 'coldstar')
    add('hauler_red', lorry, '#e6c678', 'red', None)
    add('hauler_blue', lorry, '#e6c678', 'navy', None)
    add('cabin_white', cabin, '#e6e2d6')
    add('cabin_blue', cabin, '#9db5c4')
    add('van', parked, '#d9dcd8', True)
    add('timber', timber)
    add('tote', tote)
    add('cable_drum', cable_drum)

# --- Vehicles and machines ------------------------------------------------------------


def lorry_trailer(colour, brand=None):
    """A 13 m box trailer on its legs, doors towards -y, for loading docks."""
    m = Mesh()
    shell(m, 'wo_sheet', 2.5, 13, 1.15, 3.95, colour=colour, dirt=0)
    m.quad('wo_steel', (-1.25, -6.5, 3.95), (1.25, -6.5, 3.95), (1.25, 6.5, 3.95), (-1.25, 6.5, 3.95), colour='#d4d4ce')
    m.box('plain', (0, 0, 0.95), (2.3, 13, 0.2), colour='#2a2b2c', role=NOCOL)
    m.quad('wo_container', (-1.2, -6.53, 1.2), (1.2, -6.53, 1.2), (1.2, -6.53, 3.9), (-1.2, -6.53, 3.9), cut_uv(BOX, 'doors'), colour, NOCOL)
    for y in (-5.2, -4.0, -2.8):
        for x in (-1.0, 1.0):
            w = Mesh()
            wheel(w, 0, 0, 0, 0.5, 0.35)
            m.add(w, (x, y, 0.5), 90)
    for x in (-0.8, 0.8):
        bar(m, (x, 3.6, 0), (x, 3.6, 1.0), 0.16, '#55585a')
    m.box('plain', (0, -4, 0), (2.4, 4, 1.1), role=COL)
    if brand:
        for s in (1, -1):
            sign(m, brand, (s * 1.25, -s * 4.2), (s * 1.25, s * 4.2), 1.7, out=0.03)
    return m


def reach_stacker(colour, load=None):
    """The port's own machine: a boom over the cab holding a container across the front (+x)."""
    m = Mesh()
    frustum(m, 'wo_steel', (-4.2, 3.0, -1.7, 1.7), (-4.0, 2.7, -1.5, 1.5), 0.9, 2.1, colour)
    m.box('wo_steel', (-3.4, 0, 2.1), (1.6, 2.9, 0.7), colour=colour, role=NOCOL)
    m.box('wo_signs', (-4.22, 0, 1.0), (0.05, 2.8, 0.5), colour='#e8b820', role=NOCOL)
    frustum(m, 'plain', (-1.9, -0.1, -0.75, 0.75), (-1.8, -0.3, -0.7, 0.7), 2.1, 3.7, '#25323a')
    m.box('plain', (-1.05, 0, 3.7), (1.9, 1.6, 0.1), colour='#e8e6dc', role=NOCOL)
    for x, r in ((2.0, 0.9), (-3.0, 0.75)):
        for y in (-1.75, 1.75):
            wheel(m, x, y, r, r, 0.75, hub='#d9b23a')
    foot, tip = np.array((-3.6, 0, 3.0)), np.array((5.0, 0, 6.4))
    for y in (-0.95, 0.95):
        m.tube('plain', [(0.6, y, 2.0), (1.6, y * 0.7, 4.7)], 0.13, 6, '#c9cbca', caps=False)
    bar(m, foot, foot * 0.35 + tip * 0.65, 0.95, colour)
    bar(m, foot * 0.4 + tip * 0.6, tip, 0.7, '#d8d6cc')
    bar(m, tip, tip - (0, 0, 1.3), 0.5, '#3b3d3e')
    m.box('wo_steel', (5.0, 0, 4.75), (0.6, 10.5, 0.35), colour='#e0b42c', role=NOCOL)
    if load:
        m.add(container(L40, 'side1', load), (5.0, 0, 2.1), 90)
    m.box('plain', (-0.6, 0, 0), (7.2, 3.4, 3.0), role=COL)
    return m


def forklift(colour):
    m = Mesh()
    frustum(m, 'wo_steel', (-1.3, 0.7, -0.55, 0.55), (-1.2, 0.6, -0.5, 0.5), 0.25, 1.05, colour)
    for x, y in ((0.55, -0.5), (0.55, 0.5), (-0.6, -0.5), (-0.6, 0.5)):
        bar(m, (x * (1 if x > 0 else 1.3), y, 1.0), (x * 0.8, y, 2.1), 0.07, '#2b2c2d')
        wheel(m, 0.45 if x > 0 else -0.9, y * 1.05, 0.28, 0.28, 0.24, sides=8)
    m.box('plain', (0, 0, 2.08), (1.1, 1.1, 0.06), colour='#2b2c2d', role=NOCOL)
    m.box('plain', (-0.35, 0, 1.05), (0.5, 0.5, 0.5), colour='#1c1c1d', role=NOCOL)
    for y in (-0.28, 0.28):
        bar(m, (0.85, y, 0.1), (0.85, y, 2.4), 0.1, '#3a3b3c')
        m.box('plain', (1.45, y, 0.12), (1.1, 0.12, 0.05), colour='#6a6b6a', role=NOCOL)
    m.box('plain', (0, 0, 0), (2.0, 1.1, 2.1), role=COL)
    return m


def wagon(kind, colour):
    """A 14 m rail wagon along x, wheels on z 0.18."""
    m = Mesh()
    m.box('wo_steel', (0, 0, 0.95), (14, 2.5, 0.3), colour='#4a413a')
    for x in (-5, -3.4, 3.4, 5):
        for y in (-0.75, 0.75):
            wheel(m, x, y, 0.62, 0.46, 0.14, '#4d4038', '#3a322c', 10)
    for x in (-4.2, 4.2):
        for y in (-0.95, 0.95):
            m.box('plain', (x, y, 0.45), (2.6, 0.12, 0.4), colour='#332d29', role=NOCOL)
    for x in (-7.2, 7.2):
        m.box('plain', (x, 0, 0.95), (0.5, 0.3, 0.3), colour='#2c2826', role=NOCOL)
    if kind == 'box':
        door = [(5.2, 8.0, 1.35, 3.7, 'roll_rust', colour)]
        shell(m, 'wo_sheet', 13.2, 2.7, 1.25, 4.0, {'s': door, 'n': door}, colour=colour, dirt=0, depth=0.08)
        for s in (-1, 1):
            m.quad('wo_steel', (-6.8 * s, -1.45 * s, 3.95), (6.8 * s, -1.45 * s, 3.95), (6.8 * s, 0, 4.4), (-6.8 * s, 0, 4.4), colour='#9a9890')
    elif kind == 'hopper':
        frustum(m, 'wo_steel', (-3.5, 3.5, -0.7, 0.7), (-6.6, 6.6, -1.4, 1.4), 1.25, 2.4, colour, 'nsew', SOLID)
        frustum(m, 'wo_steel', (-6.6, 6.6, -1.4, 1.4), (-6.6, 6.6, -1.4, 1.4), 2.4, 3.7, colour, 'nsew', SOLID)
        for x in np.linspace(-6, 6, 7):
            for y in (-1.44, 1.44):
                m.box('plain', (x, y, 2.3), (0.14, 0.12, 1.4), colour=tuple(rgb(colour) * 0.6), role=NOCOL)
        m.quad('wo_dirt', (-6.5, -1.3, 3.4), (6.5, -1.3, 3.4), (6.5, 1.3, 3.4), (-6.5, 1.3, 3.4), colour='#8a8078')
    elif kind == 'tank':
        m.tube('wo_steel', [(-6.6, 0, 2.6), (-6.2, 0, 2.6), (6.2, 0, 2.6), (6.6, 0, 2.6)], [0.8, 1.35, 1.35, 0.8], 14, colour, SOLID)
        m.box('plain', (0, 0, 3.9), (1.2, 1.0, 0.4), colour='#4a4d4e', role=NOCOL)
        m.box('plain', (0, 0, 3.88), (5, 0.8, 0.06), colour='#6f7270', role=NOCOL)
        for x in (-0.3, 0.3):
            bar(m, (x, -1.42, 1.1), (x, -1.0, 3.95), 0.05, '#c9c9c4')
        sign(m, 'danger', (3.0, -1.32), (4.2, -1.32), 2.2, out=0.05)
    else:                                                       # shunter
        frustum(m, 'wo_steel', (-6.6, 2.2, -0.95, 0.95), (-6.5, 2.2, -0.85, 0.85), 1.25, 2.9, colour, role=SOLID)
        frustum(m, 'wo_steel', (2.2, 5.0, -1.4, 1.4), (2.2, 5.0, -1.4, 1.4), 1.25, 2.6, colour, role=SOLID)
        frustum(m, 'plain', (2.25, 4.95, -1.36, 1.36), (2.3, 4.9, -1.3, 1.3), 2.6, 3.7, '#242d33', 'nsew')
        m.box('wo_steel', (3.6, 0, 3.7), (3.3, 3.0, 0.16), colour='#d9d6ca')
        for x in (2.25, 3.6, 4.95):
            for y in (-1.36, 1.36):
                bar(m, (x, y, 2.6), (x, y, 3.7), 0.14, colour)
        for x in np.linspace(-6, 1.4, 6):
            for y in (-0.94, 0.94):
                m.quad('wo_openings', *[(x - 0.55 * k * (1 if y > 0 else -1), y * 1.01, z) for k, z in ((-1, 1.6), (1, 1.6), (1, 2.5), (-1, 2.5))],
                       cut_uv(OPEN, 'louvre'), colour, NOCOL)
        for e in (-7.0, 6.95):
            m.box('wo_signs', (e, 0, 0.55), (0.06, 2.5, 0.5), colour='#e8b820', role=NOCOL)
        for y in (-1.2, 1.2):
            strip(m, 'rail', (-6.9, y, 1.25), (2.0, y, 1.25), 0.95)
    return m


def food_truck(brand, colour):
    """A step van with a serving hatch towards -y."""
    m = Mesh()
    hatch = (1.2, 4.0, 1.75, 2.75, 'dark')
    facade(m, 'wo_steel', (-3.0, -1.1), (2.4, -1.1), 0.5, 3.05, [hatch], colour, depth=0.5, dirt=0)
    facade(m, 'wo_steel', (2.4, 1.1), (-3.0, 1.1), 0.5, 3.05, (), colour, dirt=0)
    facade(m, 'wo_steel', (-3.0, 1.1), (-3.0, -1.1), 0.5, 3.05, [(0.6, 1.6, 0.7, 2.6, 'door')], colour, depth=0.06, dirt=0)
    frustum(m, 'wo_steel', (2.4, 3.6, -1.1, 1.1), (2.4, 3.4, -1.1, 1.1), 0.5, 1.6, colour)
    frustum(m, 'plain', (2.4, 3.4, -1.08, 1.08), (2.4, 2.75, -1.08, 1.08), 1.6, 2.75, '#28333a', 'nse')
    m.box('wo_steel', (-0.15, 0, 2.95), (5.9, 2.35, 0.16), colour='#efece2')
    m.box('plain', (-1.9, 0.3, 3.1), (0.9, 0.9, 0.45), colour='#a4a6a4', role=NOCOL)
    m.tube('plain', [(0.6, 0.4, 3.0), (0.6, 0.4, 3.75)], 0.13, 6, '#8f9190')
    m.quad('wo_steel', (-1.85, -1.1, 2.8), (1.05, -1.1, 2.8), (1.05, -2.3, 3.05), (-1.85, -2.3, 3.05), colour=colour, role=NOCOL)
    m.box('wo_steel', (-0.4, -1.3, 1.62), (2.9, 0.42, 0.05), colour='#dadcd8', role=NOCOL)
    sign(m, brand, (-2.9, -1.1), (1.3, -1.1), 0.68, out=0.04, height=0.85)
    m.box('plain', (3.62, 0, 0.45), (0.15, 2.2, 0.25), colour='#c5c7c4', role=NOCOL)
    for x in (-1.9, 2.5):
        for y in (-0.95, 0.95):
            wheel(m, x, y, 0.42, 0.42, 0.28)
    m.box('plain', (0.1, 0, 0), (6.6, 2.2, 3.1), role=COL)
    return m


def light_plane(colour='#e9e2cf', stripe='#a63a2a'):
    """A high-wing two-seater, nose towards +x, tail wheel on the ground."""
    m = Mesh()
    path = [(-4.0, 0, 1.0), (-2.4, 0, 1.15), (-0.9, 0, 1.38), (0.4, 0, 1.5), (1.4, 0, 1.45), (2.3, 0, 1.42), (2.55, 0, 1.42)]
    m.tube('wo_steel', path, [0.10, 0.27, 0.50, 0.62, 0.56, 0.44, 0.26], 10, colour)
    frustum(m, 'plain', (-0.9, 1.1, -0.52, 0.52), (-0.6, 0.6, -0.46, 0.46), 1.75, 2.35, '#26323a', 'nsew')
    for y in (-0.5, 0.5):
        bar(m, (0.05, y, 1.7), (0.05, y * 0.92, 2.36), 0.08, colour)
        s = 1 if y > 0 else -1
        m.quad('plain', *[(x, s * w, z) for x, w, z in ((-3.4, 0.24, 1.08), (1.9, 0.555, 1.42), (1.9, 0.55, 1.6), (-3.4, 0.24, 1.2))],
               colour=stripe, role=NOCOL)
    for s in (-1, 1):                                           # wings, tapered to the tips
        a = [(-0.75, 0, 2.36), (0.75, 0, 2.36), (0.62, s * 5.2, 2.5), (-0.55, s * 5.2, 2.5)]
        b = [(x, y, z + (0.17 if y == 0 else 0.10)) for x, y, z in a]
        m.quad('wo_steel', *b, colour=colour, role=NOCOL)
        m.quad('wo_steel', *a, colour='#b9b3a2', role=NOCOL)
        for k in range(4):
            j = (k + 1) % 4
            m.quad('plain', a[k], a[j], b[j], b[k], colour=stripe if k == 2 else '#cfc8b6', role=NOCOL)
        bar(m, (0.2, s * 0.55, 1.2), (0.2, s * 2.7, 2.42), 0.09, colour)
        m.box('wo_steel', (-3.65, s * 0.85, 1.12), (0.85, 1.6, 0.06), colour=colour, role=NOCOL)
        bar(m, (0.95, s * 0.35, 1.05), (1.05, s * 0.95, 0.36), 0.1, '#8a8c8a')
        wheel(m, 1.05, s * 1.02, 0.30, 0.30, 0.2, sides=10)
    m.tris('wo_steel', [(-4.1, 0, 1.0), (-3.1, 0, 1.15), (-3.95, 0, 2.25)], np.zeros((3, 2)), stripe, NOCOL)
    m.tris('wo_steel', [(-4.1, 0, 1.0), (-3.95, 0, 2.25), (-4.45, 0, 2.2)], np.zeros((3, 2)), stripe, NOCOL)
    wheel(m, -3.9, 0, 0.14, 0.14, 0.1, sides=6)
    m.tube('plain', [(2.5, 0, 1.42), (2.85, 0, 1.42)], [0.22, 0.05], 8, stripe)
    for s in (-1, 1):
        m.quad('plain', (2.66, 0.05 * s, 1.42), (2.70, 0.13 * s + 0.1, 1.42 + s * 0.5), (2.66, 0.05, 1.42 + s * 1.0),
               (2.63, -0.07, 1.42 + s * 0.95), colour='#2b2724', role=NOCOL)
    for s in (-1, 1):
        sign(m, 'plane', (s * 0.8 - 2.1, s * 0.4), (-s * 0.8 - 2.1, s * 0.4), 1.2, out=0.02, height=0.36)
    m.box('plain', (-0.7, 0, 0.6), (6.4, 1.1, 1.4), role=COL)
    m.box('plain', (0, 0, 2.3), (1.3, 10.2, 0.3), role=COL)
    return m


def beam_lattice(m, a, b, size, colour, step=None):
    """A square lattice girder from a to b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    n = np.linalg.norm(d)
    d /= n
    side = np.cross(d, (0, 0, 1.0))
    side = side / np.linalg.norm(side) if np.linalg.norm(side) > 0.05 else np.array([1.0, 0, 0])
    up = np.cross(side, d)
    ring = [(side * i + up * j) * size / 2 for i, j in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    for q in ring:
        bar(m, a + q, b + q, size * 0.11, colour)
    count = max(1, round(n / (step or size)))
    for k in range(count):
        p0, p1 = a + d * n * k / count, a + d * n * (k + 1) / count
        for s in range(4):
            e, f = (ring[s], ring[(s + 1) % 4]) if (k + s) % 2 else (ring[(s + 1) % 4], ring[s])
            bar(m, p0 + e, p1 + f, size * 0.06, colour, sides=3)


def scrap_crane():
    """An old lattice crane with a grab over the scrap."""
    m = Mesh()
    for y in (-1.6, 1.6):
        m.box('plain', (0, y, 0), (5.4, 0.8, 1.0), colour='#2c2925')
        for x in np.linspace(-2.1, 2.1, 5):
            wheel(m, x, y, 0.45, 0.34, 0.86, '#48403a', '#6f665c', 8)
    m.box('wo_steel', (0, 0, 1.0), (2.2, 2.2, 0.5), colour='#4b463f')
    m.box('wo_steel', (-0.9, 0.35, 1.5), (4.6, 2.2, 2.0), colour='#c79a2c', grade=(0.7, 1.0))
    m.box('plain', (-3.1, 0.35, 1.4), (0.7, 2.6, 1.7), colour='#3a3632')
    frustum(m, 'plain', (0.7, 2.2, -1.5, -0.4), (0.7, 1.9, -1.5, -0.4), 1.5, 3.4, '#27323a')
    m.box('wo_steel', (1.4, -0.95, 3.4), (1.6, 1.3, 0.1), colour='#c79a2c', role=NOCOL)
    tip = np.array((13.0, 0.35, 14.0))
    beam_lattice(m, (1.4, 0.35, 2.0), tip, 0.95, '#c79a2c', 1.6)
    for y in (-0.1, 0.8):
        bar(m, (-2.2, y, 3.4), (-1.0, y, 6.0), 0.12, '#8a6a22')
        bar(m, (-1.0, y, 6.0), tip, 0.045, '#2a2a2a', sides=3)
    bar(m, tip, (13.0, 0.35, 6.2), 0.05, '#2a2a2a', sides=3)
    for k in range(5):
        a = k * math.tau / 5
        c, s = math.cos(a), math.sin(a)
        m.tube('plain', [(13 + 0.2 * c, 0.35 + 0.2 * s, 6.2), (13 + 1.0 * c, 0.35 + 1.0 * s, 5.4), (13 + 0.35 * c, 0.35 + 0.35 * s, 4.5)],
               [0.12, 0.2, 0.04], 4, '#4a3428', caps=False)
    return m


# --- Small works, yards and yard machinery ------------------------------------------------

BRICKS = ['#f0e2d6', '#e2cdbd', '#efdccb', '#d9c3b4', '#f2e6d4', '#e6d3c6']
STUCCO = ['#efe4cf', '#c9d3cb', '#e8c9a4', '#d3d6d6', '#e3b8a2', '#b9c4cc']
TINS = ['#b9c6c4', '#d8c7ae', '#a9b9c4', '#cdb3a2', '#c9d0c0', '#dccf9f']
DOORS = ['#d9b0a0', '#a9bfcc', '#c9ccb4', '#e6d2a0', '#b9c9b2', '#dcdcd6']


def unit(w, d, bays, seed=0, wall=None, mat=None, roof='flat', name=None, floors=1, h=5.4, awning=None, sides='ew'):
    """A small works or shop. bays: one letter for each along the front: R roller
    door, D door, E glazed entrance, W window, G shop window, L loading dock,
    '.' bare wall. roof: flat, gable or bow. Upper floors are flats and offices.
    mat None: brick or painted render, by the seed."""
    m, r = Mesh(), np.random.default_rng(seed)
    mat = mat or ('wo_brick', 'pl_stucco', 'wo_brick', 'pl_stucco', 'pl_stucco')[seed % 5]
    wall = wall or {'wo_brick': BRICKS, 'pl_stucco': STUCCO}.get(mat, TINS)[seed % 6]
    step, front = w / len(bays), []
    for k, bay in enumerate(bays):
        c = step * (k + 0.5)
        wide, z0, z1, cell = {'R': (3.8, 0, 3.9, 'roll_rust' if (seed + k) % 4 == 1 else 'roll'), 'D': (1.1, 0, 2.2, 'door'),
                              'E': (1.9, 0, 2.8, 'door_glass'), 'W': (min(step - 0.9, 2.6), 1.2, 2.9, ('sash', 'sash_dirty')[(seed + k) % 2]),
                              'G': (min(step - 0.7, 5.0), 0.55, 2.9, 'shop'), 'L': (3.0, 1.15, 4.2, 'dock'), '.': (0, 0, 0, None)}[bay]
        if wide:
            front.append((c - wide / 2, c + wide / 2, z0, z1, cell, *((DOORS[(seed * 2 + k) % 6],) if bay == 'R' else ())))
    low = 4.1 if floors > 1 else h
    back = [(1.2, 2.3, 0, 2.2, 'door'), *even(w - 3.5, max(1, int(w // 7)), 1.9, 1.7, 3.0, ['sash_dirty', 'louvre', 'boarded'])]
    back[1:] = [(a + 3.2, b + 3.2, *q) for a, b, *q in back[1:]]
    side = even(d, max(1, int(d // 6)), 2.0, 1.7, 3.2, ['sash_dirty', 'sash'])
    holes = {'s': front, 'n': back, **{q: side for q in sides}}
    if roof == 'gable':
        shed(m, w, d, h, d * 0.16 + 0.4, wall, ('#b7a596', '#a9b0ae', '#c2a592')[seed % 3], holes, plinth=0.9, sink=-3, mat=mat, vents=1 + seed % 2,
             plinth_colour='#d8d2c6')
        top = h
    else:
        shell(m, mat, w, d, -3, low, holes, whole=(-3, 99), colour=wall, depth=0.26, sill='#cfc6b6', dirt=1.3)
        top = low + 3.5 * (floors - 1)
        for f in range(1, floors):
            z = low + 3.5 * (f - 1)
            n = max(2, round(w / 3.4))
            rows = even(w, n, 1.5, z + 0.9, z + 2.6, ['home', 'home_curtain', 'home', 'home_lit', 'home'])
            shell(m, mat, w, d, z, z + 3.5, {'s': rows, 'n': rows, 'e': even(d, 2, 1.4, z + 0.9, z + 2.6, ['home', 'home_curtain'])}, whole=(-3, top),
                  colour=wall, depth=0.22, sill='#d9cfbf', dirt=0)
        core(m, w, d, -2, top)
        if floors > 1:
            m.box('wo_concrete', (0, 0, low - 0.15), (w + 0.36, d + 0.36, 0.28), colour='#cfc4b2', role=NOCOL, faces='nsewtb')
            for f in range(1, floors):                          # a fire escape down the back
                z, a = low + 3.5 * (f - 1) + 0.3, w * 0.22
                m.box('wo_steel', (a, d / 2 + 0.7, z), (4.2, 1.3, 0.08), colour='#5b5f60', role=NOCOL)
                strip(m, 'rail', (a + 2.1, d / 2 + 1.34, z), (a - 2.1, d / 2 + 1.34, z), 1.0, '#7d8182')
                for e in (-2.0, 2.0):
                    bar(m, (a + e, d / 2 + 1.3, z - 0.1), (a + e, d / 2, z - 0.8), 0.08, '#5b5f60')
                if f > 1:                                       # flights between the landings, a drop ladder below
                    bar(m, (a - 1.7, d / 2 + 0.95, z - 3.4), (a + 1.5, d / 2 + 0.95, z), 0.3, '#6b6f70')
                else:
                    for e in (-1.8, -1.4):
                        bar(m, (a + e, d / 2 + 1.2, z - 3.0), (a + e, d / 2 + 1.2, z + 1.0), 0.05, '#6b6f70')
    if roof == 'flat':
        shell(m, mat, w, d, top, top + 0.8, colour=wall, dirt=0)
        cornice(m, w, d, top + 0.55, ('#cfc6b6', '#d9cfbd', '#b9aa9a')[seed % 3], 0.26, 0.34)
        m.box('wo_concrete', (0, 0, top), (w, d, 0.1), colour='#8f8a80', faces='t')
        for k in range(2 + int(w > 16)):                        # plant, a skylight, a stack
            x, y = (k + 0.5) / (2 + int(w > 16)) * w - w / 2 + r.normal(0, 0.8), r.normal(0, d * 0.12)
            if (k + seed) % 3 == 2:
                m.tube('wo_steel', [(x, y, top), (x, y, top + 2.4)], 0.24, 6, '#b0a69c')
            else:
                m.box('wo_steel', (x, y, top + 0.1), (1.5 + r.random(), 1.4 + 0.6 * r.random(), 0.9 + 0.5 * r.random()), colour='#c4c6c0', role=NOCOL, faces='nsewt')
    elif roof == 'bow':
        a = np.linspace(0, math.pi, 7)
        arc = [(-(d / 2 + 0.3) * math.cos(t), h - 0.05 + d * 0.21 * math.sin(t)) for t in a]
        for (y0, z0), (y1, z1) in zip(arc, arc[1:]):
            m.quad('wo_sheet', (-w / 2 - 0.3, y0, z0), (w / 2 + 0.3, y0, z0), (w / 2 + 0.3, y1, z1), (-w / 2 - 0.3, y1, z1), colour=('#b9b0a4', '#a9b0ae')[seed % 2])
            for s in (-1, 1):
                tri = [(s * w / 2, y0, h - 0.1), (s * w / 2, y1, h - 0.1), (s * w / 2, y1, z1), (s * w / 2, y0, z0)]
                uv = [(q[1] / 5, -q[2] / 5) for q in tri]
                order = (0, 1, 2, 0, 2, 3) if s > 0 else (0, 2, 1, 0, 3, 2)
                m.tris(mat, [tri[q] for q in order], [uv[q] for q in order], tuple(rgb(wall) * 0.86))
    for k, s in enumerate((-1, 1)):                             # the side walls: a painted foot, pipe, meters, a cooler
        if 'we'[k] not in sides and roof != 'gable':
            continue
        a, b = np.array((s * w / 2, -s * d / 2)), np.array((s * w / 2, s * d / 2))
        if mat == 'pl_stucco':
            foot = tuple(rgb(DOORS[(seed + 1) % 6]) * 0.75)
            m.wall('pl_stucco', a + (s * 0.03, 0), b + (s * 0.03, 0), -1.5, 1.15, colour=foot, role=NOCOL, grade=(0.7, 1.0))
        m.box('plain', (s * (w / 2 + 0.07), -d * 0.42, -0.5), (0.12, 0.12, top + 0.3), colour='#8a857c', role=NOCOL, faces='nsew')
        m.box('wo_steel', (s * (w / 2 + 0.17), -d * 0.36, 0.8), (0.34, 0.9, 1.1), colour='#a9b0a8', role=NOCOL)
        m.box('plain', (s * (w / 2 + 0.05), -d * 0.36 + 0.3, 1.9), (0.08, 0.08, min(top, 4.6) - 1.9), colour='#8a857c', role=NOCOL, faces='nsew')
        if (seed + k) % 2:
            m.box('wo_steel', (s * (w / 2 + 0.35), d * 0.3, 3.4), (0.7, 1.0, 0.75), colour='#d0d2cc', role=NOCOL)
        if floors > 1 and s < 0 and roof == 'flat' and mat != 'wo_sheet':     # the upper floors have no windows here
            n = np.array((s * 0.04, 0))
            if seed % 2:
                q, high = (b - a) / d * d * 0.36, 2.4 * (floors - 1)
                painted(m, (a + b) / 2 - q, (a + b) / 2 + q, low + 0.5, coast_mural(d * 0.72, high, seed), 0.03)
            else:
                old = ('brewery', 'diner', 'mill', 'coffee')[(seed // 2) % 4]
                cell, q = sign_cells()[old], (b - a) / d * d * 0.38
                high, mid = d * 0.76 * cell[3] / cell[2], (a + b) / 2 + n
                z = low + (top - low - high) / 2
                m.quad('wo_signs', (*(mid - q), z), (*(mid + q), z), (*(mid + q), z + high), (*(mid - q), z + high), cut_uv(sign_cells(), old), '#dfd3c2', NOCOL)
        key = name or ('brewery', 'timber', 'print', 'storage', None, None)[(seed * 5 + k) % 6]
        if key and d > 9:                                       # paint on the wall: whose place it is, or an old advert
            cell, wide = sign_cells()[key], min(d * 0.62, 4.4 if floors > 1 else 9)
            high, c, u = wide * cell[3] / cell[2], (a + b) / 2 + (s * 0.035, 0), (b - a) / d * wide / 2
            z = low - high - 0.2
            if z > 3.2 and mat != 'wo_sheet':
                m.quad('wo_signs', (*(c - u), z), (*(c + u), z), (*(c + u), z + high), (*(c - u), z + high), cut_uv(sign_cells(), key), '#e6dccb', NOCOL)
    for k, x in enumerate((-w * 0.41, w * 0.06, w * 0.44)):     # the back: downpipes, coolers, a flue
        m.box('plain', (x, d / 2 + 0.07, -0.5), (0.12, 0.12, top + 0.3), colour='#8a857c', role=NOCOL, faces='new')
        if k < 2:
            m.box('wo_steel', (x + 1.6, d / 2 + 0.3, 3.0 if k else 1.0), (0.9, 0.6, 0.7), colour='#c9cbc6', role=NOCOL)
    y = -d / 2
    if name:
        wide = min(w * 0.62, 7.0)
        sign(m, name, (-wide / 2, y), (wide / 2, y), (low - wide * 0.172 - (0.2 if roof == 'flat' and floors == 1 else 0.35)), out=0.14)
    if awning:
        for k, bay in enumerate(bays):
            if bay in 'GE':
                x, s = -w / 2 + step * (k + 0.5), min(step - 0.4, 5.4) / 2
                m.quad('plain', (x - s, y - 1.3, 2.75), (x + s, y - 1.3, 2.75), (x + s, y - 0.02, 3.2), (x - s, y - 0.02, 3.2), colour=awning, role=NOCOL)
                m.wall('plain', (x - s, y - 1.3), (x + s, y - 1.3), 2.52, 2.75, colour='#efe6d2', role=NOCOL)
    for k, bay in enumerate(bays):
        x = -w / 2 + step * (k + 0.5)
        if bay == 'R':                                          # guard posts, a lamp over the door
            for s in (-2.15, 2.15):
                m.box('plain', (x + s, y - 0.3, -0.3), (0.2, 0.2, 1.25), colour='#d9a94a', role=NOCOL, faces='sewt')
            m.box('plain', (x, y - 0.25, 4.05), (0.5, 0.5, 0.14), colour='#3b4142', role=NOCOL, faces='sewt')
        elif bay == 'L':
            m.box('wo_sheet', (x, y - 1.2, 4.6), (4.4, 2.4, 0.14), colour='#d8c8a8', role=NOCOL)
            for s in (-1.35, 1.35):
                m.box('plain', (x + s, y - 0.12, 0.35), (0.3, 0.26, 0.55), colour='#17181a', role=NOCOL)
        elif bay in 'DE':
            m.box('wo_concrete', (x, y - 0.5, -0.6), (1.7, 1.0, 0.62), colour='#c9c4b8')
    return m


def front_height(x, y, turn, w, d):
    """The floor for a building there: level with the highest point before its front."""
    r_ = rot2(turn)
    return max(plan.height(*(np.array((x, y)) + r_ @ (u * w / 2, -d / 2 - 0.5))) for u in (-1, 0, 1)) + YARD


def terrace(s, name, turn, units, colour='#a8745c', light=0):
    """Neighbouring `unit`s as one model. units: (x, y, w, d, bays, more settings)."""
    m, first, spots = Mesh(), None, []
    for k, (x, y, w, d, bays, more) in enumerate(units):
        z = front_height(x, y, turn, w, d)
        first = first or (x, y, z)
        m.add(unit(w, d, bays, **more), (x - first[0], y - first[1], z - first[2]), turn)
        shape = affinity.translate(affinity.rotate(box(-w / 2, -d / 2, w / 2, d / 2), turn, origin=(0, 0)), x, y)
        s.world.footprints.append((shape, colour))
        if k == light:
            q = rot2(turn) @ (0, -d / 2 - 2)
            spots = (x - first[0] + q[0], y - first[1] + q[1], z - first[2] + 3.4)
    s.put(name, m, *first[:2], z=first[2], light=lamp(offset=spots))


def lean_to(w, d, high, seed, back=True, wall='#b9b0a4', roof='#b7a596'):
    """A tin roof on posts, open to the south, with a working day's mess under it."""
    m, r = Mesh(), np.random.default_rng(seed)
    x, y = w / 2, d / 2
    roof_sheet(m, (-x - 0.3, -y - 0.5, high - 0.7), (x + 0.3, -y - 0.5, high - 0.7), (x + 0.3, y, high), (-x - 0.3, y, high), roof, 0.12)
    m.quad('wo_sheet', (-x - 0.3, y, high - 0.13), (x + 0.3, y, high - 0.13), (x + 0.3, -y - 0.5, high - 0.83), (-x - 0.3, -y - 0.5, high - 0.83),
           colour=tuple(rgb(roof) * 0.45), role=NOCOL)
    n = max(2, round(w / 4.5) + 1)
    for u in np.linspace(-x, x, n):
        m.box('wo_steel', (u, -y, -1), (0.16, 0.16, high + 0.25), colour='#8a7f70', faces='nsew')
    if back:
        m.wall('wo_sheet', (-x, y - 0.05), (x, y - 0.05), -1.0, high - 0.1, colour=wall, grade=(0.5, 0.8))
        m.wall('wo_sheet', (x, y), (-x, y), -1.0, high - 0.1, colour=wall, grade=(0.6, 1.0))
    for k in range(int(w // 2.6)):                              # benches, racks of bar and pipe, boxes
        u, kind = -x + 1.5 + k * 2.6, r.integers(4)
        if kind == 0:
            m.box('wo_wood', (u, y - 0.7, 0), (2.0, 0.8, 0.92), colour='#b99a72', faces='nsewt', grade=(0.5, 1.0))
            m.box('plain', (u + 0.4, y - 0.7, 0.92), (0.5, 0.4, 0.4), colour=('#a8432f', '#3c6f8a', '#6d7478')[r.integers(3)], role=NOCOL)
        elif kind == 1:
            for z in (0.3, 1.1, 1.9):
                m.box('wo_steel', (u, y - 0.6, z), (2.3, 0.7, 0.24), colour=('#a07a64', '#8b8f8d', '#b08a78')[r.integers(3)], role=NOCOL, faces='sewt')
            m.box('plain', (u, y - 0.6, 0), (2.3, 0.7, 2.1), role=COL)
        elif kind == 2:
            s = 0.8 + 0.4 * r.random()
            m.box('wo_wood', (u, y - 1.0, 0), (s, s, s), r.random() * 40, '#c9ad84', faces='nsewt', grade=(0.6, 1.0))
    return m


def yard_wall(m, points, high=2.5, gaps=(), mat='wo_brick', colour='#e6d6c8'):
    """A solid wall round a yard with a coping, stepped down the slope."""
    line = LineString(points)
    if gaps:
        line = line.difference(shapely.union_all(list(gaps)))
    for piece in shapely.get_parts(line):
        c = list(piece.coords)
        for a, b in zip(c, c[1:]):
            n = max(1, round(math.dist(a, b) / 9.0))
            p = np.linspace(a, b, n + 1)
            for q, e in zip(p, p[1:]):
                mid, z = (q + e) / 2, max(plan.height(*q), plan.height(*e)) + YARD
                turn = math.degrees(math.atan2(*(e - q)[::-1]))
                wide = math.dist(q, e)
                m.box(mat, (*mid, z - 0.9), (wide, 0.3, high + 0.9), turn, colour, faces='nsew', grade=(0.62, 1.0))
                m.box('wo_concrete', (*mid, z + high), (wide + 0.06, 0.46, 0.12), turn, '#cfc6b6', NOCOL)
    return m


def gate(m, a, b, high=2.4, colour='#5f7f86'):
    """Gate posts at a and b and a mesh gate slid back behind the fence, past b."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / math.dist(a, b)
    n = np.array((-d[1], d[0])) * 0.25
    for q in (a, b):
        z = plan.height(*q)
        m.box('wo_steel', (*q, z - 0.4), (0.3, 0.3, high + 0.9), colour=colour, grade=(0.7, 1.0))
    p, q = b + n, b + n + d * math.dist(a, b) * 0.9
    z = plan.height(*b) + YARD
    strip(m, 'mesh', (*p, z + 0.1), (*q, z + 0.1), high - 0.2, solid=True)
    for u, v in (((*p, z + 0.12), (*q, z + 0.12)), ((*p, z + high - 0.1), (*q, z + high - 0.1)), ((*q, z + 0.1), (*q, z + high - 0.1))):
        bar(m, u, v, 0.09, colour)


def apron(m, shape, colour='#9b9892', cell=8, lift=0.05):
    """A darker lane or patch laid on a `yard` with the same cell."""
    m.poly('wo_concrete', shape, lambda x, y: plan.height(x, y) + YARD + lift, colour, NOCOL, cell=cell, turn=90,
           tint=lambda x, y: 0.82 + 0.34 * plan.fbm(x, y, 22, 17, 3))


def pipe_bridge(m, points, high, truss=True, colours=('#c9ccc4', '#d9b870', '#b98f7c')):
    """Pipes on trestles; points are (x, y), high the height above the sea."""
    p = [np.array(q, float) for q in points]
    for a, b in zip(p, p[1:]):
        d = (b - a) / math.dist(a, b)
        n = np.array((-d[1], d[0]))
        for k, colour in enumerate(colours):
            o = n * (k - 1) * 0.62
            m.tube('wo_steel', [(*(a + o), high + 0.35), (*(b + o), high + 0.35)], (0.24, 0.17, 0.2)[k % 3], 6, colour, caps=False)
        for s in (-1.1, 1.1):
            if truss:
                strip(m, 'truss', (*(a + n * s), high - 0.1), (*(b + n * s), high - 0.1), 1.3, '#a5a79f')
            else:
                bar(m, (*(a + n * s), high), (*(b + n * s), high), 0.2, '#8f928d')
    for k, q in enumerate(p):
        z = plan.height(*q)
        if high - z < 1.5:
            continue
        d = (p[min(k + 1, len(p) - 1)] - p[max(k - 1, 0)])
        n = np.array((-d[1], d[0])) / np.linalg.norm(d)
        for s in (-1.05, 1.05):
            m.box('wo_steel', (*(q + n * s), z - 0.6), (0.3, 0.3, high - z + 0.6), colour='#8f928d', faces='nsew', grade=(0.7, 1.0))
        bar(m, (*(q - n * 1.4), high), (*(q + n * 1.4), high), 0.26, '#8f928d')
        bar(m, (*(q - n * 1.05), z + 1), (*(q + n * 1.05), high - 0.4), 0.12, '#8f928d', sides=3)


def silos(count, r, h, colours, name=None):
    """Hopper silos in a row on one steel frame, a walkway over them and an elevator leg."""
    m = Mesh()
    step = r * 2 + 0.5
    x0 = -(count - 1) * step / 2
    for k in range(count):
        x, c = x0 + k * step, colours[k % len(colours)]
        drum(m, 'wo_steel', x, 0, 2.6, 5.2, 0.45, 12, c, NOCOL, roof=None, r1=r)
        drum(m, 'wo_steel', x, 0, 5.2, 5.2 + h, r, 12, c, NOCOL, roof='#d4d4cc', dome=0.9)
        drum(m, 'plain', x, 0, 5.2 + h * 0.5, 5.4 + h * 0.5, r + 0.06, 12, tuple(rgb(c) * 0.7), NOCOL, roof=None, dirt=False)
        for u in (-0.72, 0.72):
            for v in (-0.72, 0.72):
                m.box('wo_steel', (x + u * r, v * r, -1), (0.26, 0.26, 6.6), colour='#8f928d', faces='nsew')
        m.box('plain', (x, 0, 5.0), (1.7 * r, 1.7 * r, h), role=COL)
    top, x1 = 5.2 + h + 0.95, x0 + (count - 1) * step
    m.box('wo_steel', ((x0 + x1) / 2, 0, top), (x1 - x0 + 2 * r, 1.1, 0.1), colour='#8f928d', role=NOCOL)
    for v in (-0.55, 0.55):
        strip(m, 'rail', (x0 - r, v, top + 0.1), (x1 + r, v, top + 0.1), 1.0)
    m.box('wo_steel', (x1 + r + 0.9, 0, -0.5), (1.0, 1.0, top + 2.6), colour='#d8c8a8', grade=(0.7, 1.0))
    bar(m, (x1 + r + 0.6, 0, top + 1.9), (x1, 0, top - 0.4), 0.4, '#c9c9c4')
    if name:
        wide = min(x1 - x0 + 1.2 * r, 9)
        sign(m, name, (-wide / 2, -r - 0.04), (wide / 2, -r - 0.04), 5.2 + h * 0.62, out=0.1)
    return m


def goliath(span, high, long=7.0, colour='#d9b45a'):
    """A travelling gantry crane; it spans x and runs along y."""
    m = Mesh()
    for s in (-1, 1):
        for v in (-1, 1):
            bar(m, (s * span / 2, v * long / 2, 0.5), (s * span / 2, v * 1.0, high), 0.5, colour)
            m.box('plain', (s * span / 2, v * long / 2, 0), (0.6, 1.6, 0.7), colour='#33302c')
        bar(m, (s * span / 2, -long / 2, 1.0), (s * span / 2, long / 2, 1.0), 0.4, colour)
        m.box('plain', (s * span / 2, 0, 0), (0.6, long, 2.2), role=COL)
        strip(m, 'truss', (-span / 2 - 1, s, high), (span / 2 + 1, s, high), 1.9, colour)
        for z in (high, high + 1.9):
            bar(m, (-span / 2 - 1, s, z), (span / 2 + 1, s, z), 0.24, colour)
    x = span * 0.16
    m.box('wo_steel', (x, 0, high + 1.9), (2.4, 2.8, 1.1), colour='#c9ccc4', role=NOCOL)
    frustum(m, 'plain', (x - 3.6, x - 1.8, -0.9, 0.9), (x - 3.6, x - 1.8, -0.9, 0.9), high - 2.2, high - 0.1, '#2b3a42')
    for u in (-0.3, 0.3):
        bar(m, (x + u, 0, high + 1.9), (x + u, 0, high - 4.6), 0.06, '#2a2a2a', sides=3)
    m.box('plain', (x, 0, high - 5.2), (0.7, 0.4, 0.7), colour='#3a3632', role=NOCOL)
    return m


def gas_holder(r, h):
    """A town-gas holder: a riveted drum inside its guide frame."""
    m = Mesh()
    drum(m, 'wo_concrete', 0, 0, -3, 0.9, r + 0.5, 20, '#c9bfae', roof='#b9b2a4')
    drum(m, 'wo_steel', 0, 0, 0.9, h * 0.72, r, 20, '#a9b7a4', roof='#b7c2b0', dome=1.2)
    a = np.arange(9) * math.tau / 8
    q = [(math.cos(t) * (r + 0.9), math.sin(t) * (r + 0.9)) for t in a]
    for (x, y), (u, v) in zip(q, q[1:]):
        m.box('wo_steel', (x, y, -3), (0.45, 0.45, h + 3), colour='#8d9a88', faces='nsewt')
        for z in (h * 0.5, h - 0.3):
            bar(m, (x, y, z), (u, v, z), 0.3, '#8d9a88')
        bar(m, (x, y, h * 0.5), (u, v, h - 0.3), 0.1, '#8d9a88', sides=3)
    return m


def flat_tank(long, r, colour, legs=1.0):
    """A lying tank along x on concrete cradles."""
    m = Mesh()
    z, x = legs + r, long / 2
    m.tube('wo_steel', [(-x, 0, z), (-x + 0.4, 0, z), (x - 0.4, 0, z), (x, 0, z)], [r * 0.6, r, r, r * 0.6], 12, colour, SOLID)
    for u in (-x * 0.6, x * 0.6):
        m.box('wo_concrete', (u, 0, -1), (0.6, r * 1.8, legs + 1.35), colour='#cfc8ba', faces='nsewt')
    m.box('plain', (0, 0, z + r - 0.1), (0.9, 0.9, 0.4), colour='#6f7270', role=NOCOL)
    m.tube('wo_steel', [(x * 0.3, 0, z + r), (x * 0.3, 0, z + r + 0.7), (x * 0.3, r + 0.5, z + r + 0.7), (x * 0.3, r + 0.5, -0.4)], 0.1, 5, '#c9b48c')
    return m


def substation():
    """A small switchyard: two transformers under a gantry of insulators."""
    m = Mesh()
    m.box('wo_concrete', (0, 0, -1.5), (13, 9, 1.65), colour='#cfcabd')
    for x in (-3, 3):
        m.box('wo_steel', (x, -0.8, 0.15), (2.4, 1.7, 2.1), colour='#a9b7a8')
        for s in (-1, 1):
            for k in range(4):
                m.box('wo_steel', (x - 0.9 + 0.6 * k, -0.8 + s * 1.15, 0.5), (0.16, 0.5, 1.5), colour='#94a294', role=NOCOL, faces='nsewt')
        for k in (-0.7, 0, 0.7):
            drum(m, 'plain', x + k, -0.8, 2.25, 3.1, 0.13, 6, '#8a4a34', NOCOL, roof='#d8d4c8', r1=0.08, dirt=False)
            bar(m, (x + k, -0.8, 3.1), (x + k, 2.6, 5.4), 0.04, '#2a2a2a', sides=3)
    for x in (-5.6, 0, 5.6):
        bar(m, (x, 2.6, 0), (x, 2.6, 6.8), 0.24, '#9aa0a0')
    for z in (5.5, 6.7):
        bar(m, (-5.8, 2.6, z), (5.8, 2.6, z), 0.2, '#9aa0a0')
    m.box('wo_steel', (0, 3.6, 0.15), (3.4, 1.0, 2.0), colour='#c4c9bd')
    sign(m, 'danger', (-1.2, 3.1), (0, 3.1), 0.9, out=0.05)
    return m


def bunkers(count, wide=6.0, deep=7.0, high=2.6):
    """Concrete bays, open to the south, heaped with sand, gravel and stone."""
    m = Mesh()
    x0 = -count * wide / 2
    for k in range(count + 1):
        m.box('wo_concrete', (x0 + k * wide, 0, -1), (0.4, deep, high + 1), colour='#cfc9bb', grade=(0.6, 1.0), faces='nsewt')
    m.box('wo_concrete', (0, deep / 2, -1), (count * wide + 0.4, 0.4, high + 1.3), colour='#cfc9bb', grade=(0.6, 1.0), faces='nsewt')
    for k in range(count):
        colour = ('#d9bd8c', '#a9a59c', '#c98f70', '#7d7a76')[k % 4]
        x, z = x0 + (k + 0.5) * wide, high * (0.75 + 0.13 * (k * 2 % 3))
        heap = Mesh()
        drum(heap, 'wo_concrete', 0, 0, -0.4, z, wide * 0.52, 9, colour, roof=colour, r1=0.5, dome=0.2)
        for chunks in heap.parts.values():                      # kept between the walls
            for p, _, _ in chunks:
                np.clip(p[:, 0], -wide / 2 + 0.2, wide / 2 - 0.2, out=p[:, 0])
        m.add(heap, (x, deep * 0.08, 0), scale=(1, 1.05, 1))
    return m


def car_wash():
    """A tunnel wash to drive through, south to north: arches, brushes, a pay post."""
    m = Mesh()
    w, d, h = 9.0, 22.0, 5.0
    mouth = [(2.0, 7.0, 0, 3.7, None)]
    side = even(d, 5, 3.2, 1.0, 3.2, ['strip'])
    shell(m, 'wo_steel', w, d, -2, h, {'s': mouth, 'n': mouth, 'e': side, 'w': side}, colour='#d9ecf2', depth=0.3, dirt=0.8, pane=SOLID)
    for x in (-2.7, 2.7):                                       # inside walls and what turns on them
        s = -1 if x > 0 else 1
        a, b = ((x, d / 2 - 0.3), (x, -d / 2 + 0.3))[::s]
        m.wall('wo_steel', a, b, 0, 3.8, colour='#7fa9bb', grade=(0.5, 0.9))
        for k, y in enumerate((-6.5, -2.0, 2.5, 7.0)):
            drum(m, 'plain', x + s * 0.45, y, 0.25, 3.1, 0.42, 8, ('#d9574a', '#3f8fb8', '#e6b23e')[k % 3], NOCOL, roof='#5b6466', dirt=False)
    m.box('wo_steel', (0, 0, 3.75), (5.4, d - 0.6, 0.1), colour='#8fb4c2', role=NOCOL, faces='b')
    for y in (-8.5, 0, 8.5):
        m.box('plain', (0, y, 3.62), (3.4, 0.3, 0.1), colour='#fffbe8', role=NOCOL)
    m.box('wo_concrete', (0, 0, -0.5), (5.4, d + 1.4, 0.55), colour='#b9bdbb')
    m.box('wo_steel', (0, 0, h), (w + 0.4, d + 0.4, 0.14), colour='#cfd6d6')
    for y in (-d / 2, d / 2):
        for k, colour in enumerate(('#1f86b5', '#e6b23e', '#d9574a')):
            m.box('plain', (0, y, h - 0.15 + 0.38 * k), (w + 0.7 - k * 0.5, 0.5, 0.36), colour=colour, role=NOCOL)
    sign(m, 'carwash', (-4.0, -d / 2 - 0.26), (4.0, -d / 2 - 0.26), h + 1.0)
    m.box('plain', (-3.6, -d / 2 - 3.4, -0.3), (0.5, 0.5, 1.7), colour='#1f86b5')
    return m


def canopy(w, d, high, colour='#2f5a7a', key=None):
    """A flat steel roof over lanes, on two rows of posts."""
    m = Mesh()
    m.box('wo_steel', (0, 0, high), (w, d, 0.9), colour=colour)
    m.box('plain', (0, 0, high - 0.05), (w - 0.5, d - 0.5, 0.06), colour='#8d9698', role=NOCOL, faces='b')
    for x in np.linspace(-w / 2 + 1, w / 2 - 1, max(2, round(w / 9) + 1)):
        for y in (-d / 2 + 1, d / 2 - 1):
            m.box('wo_steel', (x, y, -0.6), (0.4, 0.4, high + 0.6), colour='#e6e2d6', faces='nsew', grade=(0.6, 1.0))
            m.box('plain', (x, y, 0), (0.5, 0.5, 1.1), colour='#d9a928', role=NOCOL, faces='nsew')
    if key:
        wide = min(w - 1, 9)
        sign(m, key, (wide / 2, d / 2), (-wide / 2, d / 2), high + 0.05, height=0.8)
    return m


# Bigger things that stand about in numbers, with levels of detail


def tyre(m, x, y, r, wide, sides=8):
    """A lorry wheel, its axle along x, its face to the outside."""
    a, s = np.linspace(0, math.tau, sides + 1), 1 if x > 0 else -1
    c, z = r * np.cos(a), r + r * np.sin(a)
    x0, x1 = x - s * wide / 2, x + s * wide / 2
    for k in range(sides):
        q = [(x0, y + c[k], z[k]), (x1, y + c[k], z[k]), (x1, y + c[k + 1], z[k + 1]), (x0, y + c[k + 1], z[k + 1])]
        m.quad('plain', *(q[::-1] if s > 0 else q), colour='#1c1c1d', role=NOCOL)
        for f, o, colour in ((1.0, 0, '#1c1c1d'), (0.55, 0.02, '#9a9790')):
            t = [(x1 + s * o, y + c[k] * f, r + (z[k] - r) * f), (x1 + s * o, y + c[k + 1] * f, r + (z[k + 1] - r) * f), (x1 + s * o, y, r)]
            m.tris('plain', t if s > 0 else t[::-1], np.zeros((3, 2)), colour, NOCOL)


def tractor(m, colour, low=False):
    """A lorry's front, nose towards +y; low: the port's one-man terminal tractor."""
    m.box('plain', (0, -0.6, 0.6), (1.1, 5.6, 0.35), colour='#26282a', role=NOCOL)
    x0, high = (0.1, 2.9) if low else (1.2, 3.4)
    frustum(m, 'wo_steel', (-1.2, x0, 0.5, 2.7), (-1.2, x0, 0.55, 2.6), 0.55, 1.75, colour)
    frustum(m, 'plain', (-1.18, x0 - 0.02, 0.6, 2.58), (-1.1, x0 - 0.1, 0.7, 2.3), 1.75, 2.75, '#222a30', 'nsew')
    frustum(m, 'wo_steel', (-1.16, x0 - 0.04, 0.5, 2.4), (-1.0, x0 - 0.2, 0.6, 1.7), 2.75, high, colour)
    m.box('plain', (0, 2.7, 0.35), (2.4, 0.25, 0.5), colour='#8f9290', role=NOCOL, faces='nsewt')
    m.box('plain', ((x0 - 1.2) / 2, 2.68, 1.0), (1.0, 0.06, 0.55), colour='#1c1e20', role=NOCOL, faces='n')
    for x in (-0.85, 0.85):
        m.box('plain', (x, 2.72, 0.85), (0.4, 0.1, 0.25), colour='#f0ecd8', role=NOCOL, faces='nt')
    for x, y in ((-1.05, 1.8), (1.05, 1.8), (-0.95, -2.0), (0.95, -2.0)):
        tyre(m, x, y, 0.5, 0.4)


def lorry(colour, body, brand=None, detail=0):
    """Tractor unit and trailer in one, 16 m, nose towards +y, its middle at 0.
    body: 'box', or a container's paint for a chassis with a box on it."""
    m, carries = Mesh(), body != 'box'
    if detail:
        m.box('plain', (0, 6.2, 0.4), (2.4, 2.2, 1.35), colour=colour, role=NOCOL, faces='nsewt')
        m.box('plain', (0, 6.1, 1.75), (2.3, 1.9, 1.0), colour='#222a30', role=NOCOL, faces='nsew')
        m.box('plain', (0, 5.9, 2.75), (2.2, 1.7, 0.6), colour=colour, role=NOCOL, faces='nsewt')
        if carries:
            m.add(container(L40, 'side1', PAINT[body], 1), (0, -2.0, 1.2), 90)
        else:
            m.box('plain', (0, -1.6, 1.1), (2.5, 12.6, 2.85), colour='#dcdad2', role=NOCOL, faces='nsewt')
        return m
    front = Mesh()
    tractor(front, colour, low=carries)
    m.add(front, (0, 4.6, 0))
    m.box('plain', (0, -1.8, 0.95), (2.2, 12.4, 0.2), colour='#2a2b2c', role=NOCOL)
    if carries:
        m.add(container(L40, 'side1', PAINT[body]), (0, -2.0, 1.17), 90, role=NOCOL)
    else:
        shell(m, 'wo_sheet', 2.5, 12.6, 1.15, 3.95, colour='#e6e3da', dirt=0, at=(0, -1.6), role=NOCOL)
        m.box('wo_steel', (0, -1.6, 3.95), (2.5, 12.6, 0.02), colour='#d4d4ce', role=NOCOL, faces='t')
        m.quad('wo_container', (-1.2, -7.93, 1.2), (1.2, -7.93, 1.2), (1.2, -7.93, 3.9), (-1.2, -7.93, 3.9), cut_uv(BOX, 'doors'), '#e6e3da', NOCOL)
        for s in ((1, -1) if brand else ()):
            sign(m, brand, (s * 1.25, -1.6 - s * 4.2), (s * 1.25, -1.6 + s * 4.2), 1.7, out=0.03)
    for y in (-6.6, -5.4):
        for x in (-1.0, 1.0):
            tyre(m, x, y, 0.5, 0.5)
    m.box('plain', (0, -1.6, 0), (2.5, 12.6, 3.9), role=COL)
    m.box('plain', (0, 5.9, 0), (2.4, 2.4, 3.2), role=COL)
    return m


def cabin(colour, detail=0):
    """A site cabin, 6 x 2.5 m, door and window to the south."""
    m = Mesh()
    m.box('wo_steel', (0, 0, 0.12), (6, 2.5, 2.6), colour=colour, role=NOCOL, faces='nsew', grade=(0.72, 1.0))
    m.box('wo_steel', (0, 0, 2.72), (6.2, 2.7, 0.14), colour='#e9e6dc', role=NOCOL, faces='nsewt')
    if detail == 0:
        for key, a, b, z0, z1 in (('door', -2.4, -1.5, 0.15, 2.2), ('office', -0.8, 1.0, 1.05, 2.05), ('office_lit', 1.3, 2.7, 1.05, 2.05)):
            m.wall('wo_openings', (a, -1.28), (b, -1.28), z0, z1, cut_uv(OPEN, key), role=NOCOL)
            m.box('plain', ((a + b) / 2, -1.33, z1 + 0.04), (b - a + 0.16, 0.16, 0.06), colour='#4b5254', role=NOCOL)
        m.wall('wo_openings', (0.7, 1.28), (-0.9, 1.28), 1.05, 2.05, cut_uv(OPEN, 'office'), role=NOCOL)
        m.box('wo_steel', (-1.95, -1.65, 0), (1.2, 0.8, 0.15), colour='#8f9594', role=NOCOL)
        m.box('plain', (2.2, 1.45, 1.4), (0.8, 0.4, 0.6), colour='#c9cbc6', role=NOCOL)
        m.box('plain', (0, 0, 0), (6, 2.5, 2.8), role=COL)
    return m


def timber(detail=0):
    """Sawn timber stacked on bearers, 5 m long."""
    m = Mesh()
    for k in range(3 if detail == 0 else 1):
        for x in ((-0.62, 0.62) if detail == 0 else (0,)):
            z = 0.12 + k * 0.86
            size = (5.0 - 0.3 * k, 1.12, 0.74) if detail == 0 else (5.0, 2.4, 2.5)
            m.box('wo_wood', (0.12 * k, x, z), size, 0, ('#efd3a0', '#e2bf8a', '#f2dcb4')[(k + int(x > 0)) % 3], NOCOL, faces='nsewt', grade=(0.72, 1.0))
        if detail == 0:
            for u in (-1.6, 1.6):
                m.box('wo_wood', (u, 0, k * 0.86), (0.12, 2.4, 0.12), colour='#7d6a54', role=NOCOL, faces='nsew')
    if detail == 0:
        m.box('plain', (0, 0, 0), (5, 2.4, 2.6), role=COL)
    return m


def tote(detail=0):
    """A white liquid tote in its cage on a pallet."""
    m = Mesh()
    m.box('wo_wood', (0, 0, 0), (1.2, 1.0, 0.16), colour='#a6917a', role=NOCOL, faces='nsewt')
    m.box('wo_steel', (0, 0, 0.16), (1.14, 0.94, 0.95), colour='#eef0ea', role=NOCOL, faces='nsewt', grade=(0.75, 1.0))
    if detail == 0:
        for s in (-1, 1):
            strip(m, 'rail', (-0.6 * s, 0.5 * -s, 0.16), (0.6 * s, 0.5 * -s, 0.16), 1.0, '#b9bfc0')
            strip(m, 'rail', (0.6 * s, -0.5 * s, 0.16), (0.6 * s, 0.5 * s, 0.16), 1.0, '#b9bfc0')
        m.box('plain', (0, 0, 1.1), (0.3, 0.3, 0.1), colour='#2f5d86', role=NOCOL)
        m.box('plain', (0, 0, 0), (1.2, 1.0, 1.15), role=COL)
    return m


def cable_drum(detail=0):
    """A big wooden cable reel on its rims."""
    m = Mesh()
    for y in (-0.55, 0.55):
        wheel(m, 0, y, 0.95, 0.95, 0.12, '#c9a87a', '#8d7358', 12 if detail == 0 else 6)
    if detail == 0:
        m.tube('plain', [(0, -0.5, 0.95), (0, 0.5, 0.95)], 0.6, 8, '#2b3a4a', caps=False)
        m.box('plain', (0, 0, 0), (1.7, 1.2, 1.9), role=COL)
    return m


# --- The port ---------------------------------------------------------------------------
# The quay wall is at y -710, the ship lies south of it and the stacks north of the cranes.
QUAY = plan.QUAY_Z + YARD
SHIP = (716.0, -726.4)                          # its middle
CRANES = ((652, False), (727, False), (806, True))      # x, boom up?
GATE_X = 711.0


def gantry_crane(raised):
    """Ship-to-shore crane, about 60 m high. Rails along x, sea towards -y."""
    m = Mesh()
    c, white, dark = '#e39a70', '#f0ece2', '#3a3c3e'
    front, back, wide, deck = -9.0, 9.0, 9.0, 34.0
    for x in (-wide, wide):
        for y in (front, back):
            m.box('wo_steel', (x, y, 2.0), (1.5, 1.5, deck + 1), colour=c, grade=(0.72, 1.0), faces='nsew')
            m.box('plain', (x, y, 0.95), (5.6, 1.0, 1.1), colour=dark)
            for u in (-2.1, -0.75, 0.75, 2.1):
                wheel(m, x + u, y, 0.45, 0.42, 0.5, '#54504b', '#837c72', 8)
            m.box('wo_signs', (x, y + (-0.8 if y < 0 else 0.8), 2.1), (1.4, 0.05, 1.0), colour='#e8b820', role=NOCOL)
        m.box('wo_steel', (x, 0, 13.0), (1.1, back - front, 1.5), colour=c)
        bar(m, (x, front, 14.2), (x, back, deck - 0.5), 0.75, c)
        m.box('wo_steel', (x, 0, deck), (1.2, back - front + 1.4, 1.6), colour=c)
    for y in (front, back):
        for z, h in ((13.2, 1.6), (deck + 0.2, 1.5)):
            m.box('wo_steel', (0, y, z), (2 * wide, 1.0, h), colour=c)
    letters(m, 'PORT MERIDIAN', (-7.5, front - 0.5), (7.5, front - 0.5), 13.0, out=0.06)
    letters(m, 'PORT MERIDIAN', (7.5, back + 0.5), (-7.5, back + 0.5), 13.0, out=0.06)
    apex = deck + 24
    for x in (-3.2, 3.2):                                       # the mast over the front legs
        bar(m, (x * 2.6, front, deck + 1), (x, front + 1, apex), 0.85, c)
        bar(m, (x * 2.6, back, deck + 1), (x, front + 1.4, apex - 0.6), 0.55, c)
    m.box('wo_steel', (0, front + 1, apex - 0.8), (7.4, 1.1, 1.1), colour=c, role=NOCOL)
    m.box('wo_steel', (0, front + 1, apex - 9), (9.8, 0.7, 0.7), colour=c, role=NOCOL)
    hinge = np.array((0, front - 2.0, deck + 1.6))
    reach = 46.0
    a = math.radians(76 if raised else 0)
    along = np.array((0, -math.cos(a), math.sin(a)))
    up = np.array((0, math.sin(a), math.cos(a)))
    tail = 27.0
    for x in (-2.7, 2.7):
        s = np.array((x, 0, 0))
        bar(m, hinge + s, (x, back + tail, deck + 1.6), 1.25, c)
        bar(m, hinge + s, hinge + s + along * reach, 1.2, c)
        for k in (0.48, 0.97):                                  # stays
            end = hinge + s + along * reach * k + up * 0.6
            bar(m, (x, front + 1, apex - 0.4), end, 0.26 if not raised else 0.2, c, sides=3)
        bar(m, (x, front + 1, apex - 0.4), (x, back + tail - 2, deck + 2.2), 0.3, c, sides=3)
        o = np.array((x * 1.35, 0, 0))
        p, q = hinge + o, hinge + o + along * reach
        if not raised:
            strip(m, 'rail', p + up * 0.5, q + up * 0.5, 1.1)
        strip(m, 'rail', (o[0], front - 2, deck + 2.2), (o[0], back + tail, deck + 2.2), 1.1)
    for k in range(9):
        p = hinge + along * reach * (k + 0.5) / 9
        bar(m, p - (2.7, 0, 0), p + (2.7, 0, 0), 0.4, c)
    for k in range(6):
        y = front + (back + tail - front) * (k + 0.5) / 6
        bar(m, (-2.7, y, deck + 1.6), (2.7, y, deck + 1.6), 0.4, c)
    m.box('wo_sheet', (0, back + 13, deck + 2.3), (7.0, 13, 4.6), colour=white, grade=(0.8, 1.0))
    m.box('wo_steel', (0, back + 13, deck + 6.9), (7.6, 13.6, 0.25), colour='#b9b6ac', role=NOCOL)
    for x in (-3.55, 3.55):
        for y in (back + 9.5, back + 16.5):
            s = 1 if x > 0 else -1
            m.quad('wo_openings', (x, y - s * 1.6, deck + 3.3), (x, y + s * 1.6, deck + 3.3), (x, y + s * 1.6, deck + 5.3),
                   (x, y - s * 1.6, deck + 5.3), cut_uv(OPEN, 'louvre'), role=NOCOL)
    trolley = -14.0 if raised else -24.0                        # trolley, cab and spreader
    y0 = trolley if not raised else 2.0
    m.box('plain', (0, y0, deck + 0.4), (6.6, 4.2, 0.9), colour=dark, role=NOCOL)
    frustum(m, 'plain', (0.9, 3.3, y0 + 2.4, y0 + 5.0), (0.7, 3.3, y0 + 2.2, y0 + 5.0), deck - 2.6, deck - 0.2, '#2a3a44')
    m.box('plain', (2.1, y0 + 3.7, deck - 0.25), (2.8, 3.0, 0.2), colour=white, role=NOCOL)
    low = 22.0 if raised else 19.0
    for x in (-2.4, 2.4):
        for v in (-0.8, 0.8):
            bar(m, (x, y0 + v, deck + 0.4), (x * 1.2, y0 + v, low + 0.4), 0.07, '#2a2a2a', sides=3)
    m.box('wo_steel', (0, y0, low), (12.0, 2.2, 0.45), colour='#e0b42c', role=NOCOL)
    if not raised:
        m.add(container(L40, 'side0', PAINT['navy']), (0, y0, low - TALL), role=NOCOL)
    x = wide + 1.4                                              # zigzag stair up a back leg
    for k in range(8):
        z = 2.0 + k * 4.0
        ya, yb = (back - 5.4, back) if k % 2 == 0 else (back, back - 5.4)
        bar(m, (x, ya, z), (x, yb, z + 4.0), 0.5, '#c9c6ba')
        strip(m, 'rail', (x + 0.4, ya, z + 0.2), (x + 0.4, yb, z + 4.2), 1.0)
        m.box('plain', (x, yb, z + 3.9), (1.2, 1.2, 0.1), colour='#c9c6ba', role=NOCOL)
    return m


def ship_section(points, z):
    return [(x, y, z) for x, y in points]


def container_ship():
    """The Meridian Dawn: 180 m, its bow to the east (+x), z 0 at the sea."""
    m = Mesh()
    deck = 8.2
    navy, boot, white, green = '#5d7f9b', '#b07767', '#f4f1e8', '#93ab9c'
    xs = [-88, -84, -60, 0, 44, 60, 74, 84, 91]
    half = [10.5, 13.0, 14.0, 14.0, 14.0, 12.8, 9.6, 5.4, 0.4]
    xw = [-80, -78, -58, 0, 40, 54, 66, 75, 81]
    halfw = [6.0, 10.0, 13.6, 14.0, 13.2, 10.0, 5.8, 2.4, 0.2]
    rise = [0, 0, 0, 0, 0, 0.8, 1.7, 2.4, 2.9]                  # the bow climbs
    n = len(xs)
    run = np.r_[0, np.cumsum(np.hypot(np.diff(xs), np.diff(half)))]
    for s in (-1, 1):
        for k in range(n - 1):
            i, j = (k, k + 1) if s < 0 else (k + 1, k)
            rows = []
            for q in (i, j):
                low, top = np.array((xw[q], s * halfw[q])), np.array((xs[q], s * half[q]))
                mid = low + (top - low) * 0.12
                rows.append([(*low, -6.0), (*low, 0.3), (*mid, 1.5), (*top, deck + rise[q] + 0.0), (*top, deck + rise[q] + (1.2 if q >= 5 else 0))])
            for band, colour in ((0, boot), (1, boot), (2, navy)):
                a, b, c, d = rows[0][band], rows[1][band], rows[1][band + 1], rows[0][band + 1]
                u0, u1 = run[i] / 8, run[j] / 8
                m.quad('wo_steel', a, b, c, d, (u0, a[2] / 8, u1, d[2] / 8), colour, grade=(0.80, 1.0) if band == 2 else None)
            if k >= 4:                                          # bulwark, outside and in
                a, b, c, d = rows[0][3], rows[1][3], rows[1][4], rows[0][4]
                m.quad('wo_steel', a, b, c, d, colour=navy)
                pull = np.array((-0.18, -0.18 * s, 0))
                m.quad('wo_steel', *(np.array(q) + pull for q in (a, b, c, d)), colour='#b9c0b4', role=NOCOL)
    stern = [(-80, 6.0, -6.0), (-80, 6.0, 0.3), (-80.96, 6.54, 1.5), (-88, 10.5, deck)]
    for a, b, colour in zip(stern, stern[1:], (boot, boot, navy)):
        m.quad('wo_steel', a, (a[0], -a[1], a[2]), (b[0], -b[1], b[2]), b, colour=colour)
    outline = Polygon([(x, -h) for x, h in zip(xs, half)] + [(x, h) for x, h in zip(xs[::-1], half[::-1])])
    m.poly('wo_steel', outline, lambda x, y: deck + np.interp(x, xs, rise), green, cell=16)
    for s in (-1, 1):                                           # names and stripes on the hull
        ends = ((-44, s * 14.12), (32, s * 14.12))
        a, b = ends if s < 0 else ends[::-1]
        letters(m, 'KORVANE LINE', (a[0] * 0.62, a[1]), (b[0] * 0.62, b[1]), 1.6 if s < 0 else 1.6, out=0.10)
        m.wall('plain', a, b, deck - 0.45, deck - 0.12, colour=white, role=NOCOL)
        p, q = ((47, -14.0), (60, -12.9)) if s < 0 else ((60, 12.9), (47, 14.0))
        letters(m, 'MERIDIAN DAWN', p, q, 5.4, out=0.05)
    letters(m, 'MERIDIAN DAWN', (-87.4, 6), (-87.4, -6), 5.2, out=0.25)
    # hatch covers with walkways left and right
    for k in range(7):
        x = -45.5 + k * 13.6
        m.box('wo_steel', (x, 0, deck), (12.8, 21.4, 1.3), colour='#b98f7d', grade=(0.62, 1.0))
        for y in (-10.75, 10.75):
            for u in (-4.5, 4.5):
                m.box('plain', (x + u, y, deck), (0.25, 0.3, 1.2), colour='#5e3427', role=NOCOL)
    gap = (-36.0, -31.5)                                        # opening for the gangway, on the quay side
    for s in (-1, 1):
        y = s * 13.75
        for a, b in (((-84, gap[0]), (gap[1], 47)) if s > 0 else ((-84, 47),)):
            y0 = s * 12.9 if a == -84 else y
            strip(m, 'rail', (a + 1, y0, deck), (-60, y, deck), 1.1, solid=True) if a == -84 else None
            strip(m, 'rail', (max(a, -60), y, deck), (b, y, deck), 1.1, solid=True)
    strip(m, 'rail', (-87, 10, deck), (-87, -10, deck), 1.1, solid=True)
    # the house, aft
    hx, hw = -68.5, 14.0
    for k in range(6):
        z = deck + k * 2.9
        w = 24.0 if k < 5 else 19.0
        row = even(w, 8, 1.0, z + 1.15, z + 2.05, ['home', 'home_curtain', 'home', 'home_lit'])
        ends = even(hw, 4, 1.0, z + 1.15, z + 2.05, ['home', 'home_curtain'])
        doors = [(5.6, 6.6, z, z + 2.1, 'door')]
        # sides: east and west faces are 24 m, north and south 14 m
        shell(m, 'wo_steel', hw, w, z, z + 2.9, {'e': row, 'w': row, 's': ends if k else doors + ends[2:], 'n': ends if k else doors + ends[2:]},
              at=(hx, 0), colour=white, depth=0.12, dirt=0)
        m.box('wo_steel', (hx, 0, z + 2.82), (hw + 2.6, w + (3.0 if k < 4 else 4.0), 0.18), colour='#cfd2c6')
        if k < 5:
            for s in (-1, 1):
                y = s * (w / 2 + 1.35)
                strip(m, 'rail', (hx - hw / 2 - 1.2, y, z + 3.0), (hx + hw / 2 + 1.2, y, z + 3.0), 1.05, solid=True)
                x, end = hx + s * (hw / 2 + 1.2), w / 2 + 1.3
                gate = (2.4, 3.9) if k % 2 == 0 else (-4.5, -3.0)   # the stairs come up here, on the front
                for a, b in ((-end, gate[0]), (gate[1], end)) if s > 0 and k < 4 else ((-end, end),):
                    strip(m, 'rail', (x, a, z + 3.0), (x, b, z + 3.0), 1.05, solid=True)
    core(m, hw, 24, deck, deck + 14.5, at=(hx, 0))
    z = deck + 17.4                                             # bridge with wings over the full beam
    span = 27.6
    pieces = [(0.6 + k * 4.4, 0.6 + k * 4.4 + 4.1, z + 1.0, z + 2.35, 'strip') for k in range(6)]
    shell(m, 'wo_steel', 8.0, span, z, z + 3.0, {'e': pieces, 'w': pieces, 's': [(0.8, 7.2, z + 1.0, z + 2.3, 'strip')],
                                                'n': [(0.8, 7.2, z + 1.0, z + 2.3, 'strip')]}, at=(hx + 3, 0), colour=white, depth=0.15, dirt=0)
    m.box('wo_steel', (hx + 3, 0, z + 3.0), (9.2, span + 1, 0.2), colour='#cfd2c6')
    core(m, 8.0, span, z, z + 3, at=(hx + 3, 0))
    for y in (-3, 0, 3):                                        # mast and radar
        bar(m, (hx + 2, y * 0.6, z + 3.2), (hx + 2, 0, z + 9.5), 0.35, white)
    m.box('plain', (hx + 2.6, 0, z + 8.2), (0.4, 4.6, 0.4), colour='#d9d6ca', role=NOCOL)
    m.box('plain', (hx + 2.4, 0, z + 6.4), (0.4, 3.0, 0.35), colour='#d9d6ca', role=NOCOL)
    m.box('wo_steel', (hx - 12, 0, deck), (7, 11, 12), colour=white, grade=(0.8, 1.0))          # engine casing, funnel
    frustum(m, 'wo_steel', (hx - 15, hx - 9, -3.4, 3.4), (hx - 14.6, hx - 9.8, -2.8, 2.8), deck + 12, deck + 23, '#e39a70', role=SOLID)
    m.box('plain', (hx - 12.1, 0, deck + 21.6), (5.2, 6.1, 1.5), colour='#22262a', role=NOCOL)
    m.box('wo_steel', (hx - 12.1, 0, deck + 17.2), (5.8, 6.5, 1.6), colour='#f0ece0', role=NOCOL)
    for y in (-1.4, 0, 1.4):
        m.tube('plain', [(hx - 12.2, y, deck + 22.8), (hx - 12.6, y, deck + 24.6)], 0.38, 7, '#2a2a2b')
    # stairs up the front of the house to the fourth deck: a lookout for climbers
    for k in range(4):
        z0, z1 = deck + (k * 2.9 + 0.1 if k else 0.02), deck + 3.0 + k * 2.9
        x = hx + hw / 2 + 1.3                                   # edge of the walkways; two lanes outside it
        foot, turn, lane, land = (-3.0, 0, x + 1.6, 3.15) if k % 2 == 0 else (2.4, 180, x + 0.55, -3.75)
        stairs(m, (lane, foot, z0), turn, 0.9, z1 - z0, 5.4, '#c9ccc0')
        m.box('wo_steel', (x + 1.05, land, z1 - 0.14), (2.1, 1.5, 0.14), colour='#cfd2c6')
        far = land + (0.75 if k % 2 == 0 else -0.75)
        strip(m, 'rail', (x + 2.1, land - 0.75, z1), (x + 2.1, land + 0.75, z1), 1.05, solid=True)
        strip(m, 'rail', (x, far, z1), (x + 2.1, far, z1), 1.05, solid=True)
        for y in (land - 0.65, land + 0.65):
            bar(m, (x + 2.0, y, deck), (x + 2.0, y, z1 - 0.1), 0.14, '#c9ccc0')
    # foredeck: mast, winches, anchor chain, vents
    f = deck + 1.0
    beam_lattice(m, (57, 0, f - 0.4), (57, 0, f + 13), 1.1, white, 2.2)
    bar(m, (57, -3, f + 9), (57, 3, f + 9), 0.25, white)
    m.box('wo_steel', (53.5, 0, deck), (1.0, 18, 3.4), colour=white)                       # breakwater
    for y in (-4.5, 4.5):
        zf = deck + np.interp(68, xs, rise)
        m.box('plain', (68, y, zf), (2.6, 2.6, 0.5), colour='#4b5a52', role=NOCOL)
        w = Mesh()
        wheel(w, 0, 0, 0, 0.85, 1.7, '#5e4a3a', '#d0a93a', 12)
        m.add(w, (68, y, zf + 1.1))
        m.box('plain', (68, y, zf), (2.4, 2.4, 1.8), role=COL)
        m.tube('plain', [(70, y, zf + 0.6), (76, y * 0.7, zf + 0.9), (80, y * 0.7, zf + 0.9)], 0.13, 5, '#5e4a3a')
        for x in (62, 73, 78):
            zf2 = deck + np.interp(x, xs, rise)
            for v in (-0.35, 0.35):
                m.tube('plain', [(x + v, y * 1.5 * (0.7 if x > 70 else 1), zf2), (x + v, y * 1.5 * (0.7 if x > 70 else 1), zf2 + 0.7)], 0.17, 7, '#2b2f31')
    return m, outline


def gangway():
    """From the quay (z 0) along the ship's side up to its deck; walk east then step aboard."""
    m = Mesh()
    rise = 8.2 - QUAY
    stairs(m, (0, 0, 0), 270, 1.2, rise, 11.5, '#cfd2cc')
    top = 11.5
    m.box('wo_steel', (top + 1.6, -1.35, rise - 0.12), (3.2, 4.0, 0.12), colour='#b9bdb6')
    strip(m, 'rail', (top + 3.2, 0.6, rise), (top + 3.2, -3.3, rise), 1.05, solid=True)
    strip(m, 'rail', (top, 0.62, rise), (top + 3.2, 0.62, rise), 1.05, solid=True)
    for x in (top + 0.2, top + 3.0):
        bar(m, (x, 0.5, 0), (x, 0.5, rise), 0.16, '#8f938e')
    bar(m, (top + 0.2, 0.5, 0.2), (top + 3.0, 0.5, rise - 0.3), 0.08, '#8f938e')
    sign(m, 'n2', (-0.9, -0.75), (-0.3, -0.75), 1.2, posts=True)
    return m


def stack_yard(world):
    """The container maze: bays of 12 m with walkable gaps, car lanes every third bay."""
    r = np.random.default_rng(77)
    names = [f'wo_box40_{k}' for k in PAINT]
    rows = (-679.0, -676.4, -668.2, -665.6, -663.0, -654.8, -652.2, -644.0, -641.4, -638.8)      # car lanes between them
    west = [560 + k * 14.0 + (k // 3) * 4.5 for k in range(10)]
    east = [728 + k * 14.0 + (k // 3) * 4.5 for k in range(10)]
    for bay, x in enumerate([q for q in west if q < 694] + [q for q in east if q < 880]):
        tall = r.integers(1, 5)
        for k, y in enumerate(rows):
            if r.random() < 0.13:
                continue                                        # holes that link the lanes
            if (bay * 5 + k * 3) % 17 == 4:
                world.prop('wo_open_green' if bay % 2 else 'wo_open_blue', x, y, QUAY, 180 if bay % 3 else 0)
                high = 0 if r.random() < 0.5 else 1
                base = 1
            else:
                high, base = int(np.clip(tall + r.integers(-1, 2), 1, 4)), 0
            half = r.random() < 0.12
            for level in range(base, base + high):
                z = QUAY + level * (TALL + 0.02)
                if half and level == base:
                    for u in (-3.07, 3.07):
                        world.prop(('wo_box20_blue', 'wo_box20_orange', 'wo_box20_grey')[r.integers(3)], x + u, y, z, 180 * r.integers(2))
                else:
                    world.prop(names[r.integers(len(names))], x + r.normal(0, 0.06), y + r.normal(0, 0.03), z, 180 * r.integers(2))


def ship_cargo(world):
    r = np.random.default_rng(5)
    names = [f'wo_box40_{k}' for k in PAINT]
    high = (3, 4, 0, 4, 3, 2, 1)                                 # the third hatch is being unloaded
    for k in range(7):
        x = SHIP[0] - 45.5 + k * 13.6
        for j in range(8):
            for level in range(max(0, high[k] - (1 if r.random() < 0.3 else 0))):
                world.prop(names[r.integers(len(names))], x, SHIP[1] - 8.75 + j * 2.5, 9.5 + level * (TALL + 0.02), 180 * r.integers(2))
    for j in (0, 1, 5):
        world.prop('wo_box40_orange' if j else 'wo_open_green', SHIP[0] - 18.3, SHIP[1] - 8.75 + j * 2.5, 9.5)


def ground_paint(m, x0, y0, x1, y1, colour, lift=0.03, role=NOCOL):
    m.quad('plain', *((x, y, QUAY + lift) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))), colour=colour, role=role)


def quay_marks(m):
    """Paint and wear on the quay: lane numbers, hatched keep-clear boxes under the
    cranes, a green footpath, black wheel tracks where the machines turn."""
    for k, x in enumerate((552.5, 706.5, 715.5, 883)):          # numbers at the mouths of the car lanes
        for j, y in enumerate((-672.3, -658.9, -648.1)):
            q = [(x - 1.3, y - 1.3), (x + 1.3, y - 1.3), (x + 1.3, y + 1.3), (x - 1.3, y + 1.3)]
            turn = 1 if k % 2 else 3
            q = q[turn:] + q[:turn]
            m.quad('wo_signs', *((*p, QUAY + 0.035) for p in q), cut_uv(sign_cells(), f'n{j + 1 + 3 * (k // 2)}'), '#e6dcc0', NOCOL)
    for k, (y0, y1) in enumerate(((-680.6, -674.8), (-669.8, -661.4), (-656.4, -650.6), (-645.6, -637.2))):      # the blocks' edges and corners
        for x0, x1 in ((553.5, 696), (721.5, 881)):
            for y in (y0, y1):
                ground_paint(m, x0, y - 0.1, x1, y + 0.1, ('#d9a928', '#e9e4d2')[k % 2])
            for x in np.arange(x0 + 6, x1 - 2, 28):
                ground_paint(m, x, y0 + 0.4, x + 13, y1 - 0.4, ('#5c7f8c', '#a8604a', '#7d8a5c', '#6d6a80')[k], 0.022)
    for x, _ in CRANES:
        for e in (-13, 13):                                     # hatched boxes beside the legs
            ground_paint(m, x + e - 3, -704.6, x + e + 3, -704.35, '#d9a928')
            ground_paint(m, x + e - 3, -698.65, x + e + 3, -698.4, '#d9a928')
            for k in range(5):
                a = x + e - 3 + k * 1.2
                m.quad('plain', (a, -704.4, QUAY + 0.03), (a + 0.35, -704.4, QUAY + 0.03), (a + 1.2, -698.6, QUAY + 0.03), (a + 0.85, -698.6, QUAY + 0.03), colour='#d9a928', role=NOCOL)
    for x0, x1 in ((548, 700), (722, 882)):                     # the way for people on foot, along the sheds
        ground_paint(m, x0, -632.6, x1, -631.2, '#5f8f78')
        for y in (-632.75, -631.2):
            ground_paint(m, x0, y, x1, y + 0.15, '#e9e4d2')
    for k in range(9):                                          # stop lines and a crossing by the gate
        ground_paint(m, GATE_X - 6.4 + k * 1.5, -637.2, GATE_X - 5.6 + k * 1.5, -633.6, '#e9e4d2')
    for points in ([(552, -672), (700, -672.6), (712, -678), (716, -690), (800, -692)], [(552, -659), (640, -658.6), (704, -659.4)], [(712, -622), (711, -650), (706, -668), (690, -672)],
                   [(712, -640), (716, -656), (730, -659), (880, -658.6)], [(556, -648), (700, -648.4), (709, -640), (711, -624)], [(714, -622), (715, -662), (722, -671), (740, -672), (880, -672.4)],
                   [(560, -692), (640, -690), (700, -684), (709, -672)], [(880, -692), (860, -684), (800, -683), (724, -684)]):
        streaks_on(m, points, YARD + 0.022, '#37332f', 0.5, 2.1, 1.0, 14)


def port_quay(world):
    s = Site(world, 'Port/Quay')
    m = Mesh()
    yard(m, box(531, -709.7, 889, -613), cell=8)
    for y in (-705.5, -687.5):                                  # crane rails in their channel
        m.quad('plain', (545, y - 0.32, QUAY + 0.025), (885, y - 0.32, QUAY + 0.025), (885, y + 0.32, QUAY + 0.025), (545, y + 0.32, QUAY + 0.025),
               colour='#4a4742', role=NOCOL)
        m.box('plain', (715, y, QUAY + 0.02), (340, 0.12, 0.08), colour='#8f7f70', role=NOCOL, faces='nst')
    for y in (-684.6, -631.0):
        m.quad('plain', (548, y - 0.12, QUAY + 0.03), (882, y - 0.12, QUAY + 0.03), (882, y + 0.12, QUAY + 0.03), (548, y + 0.12, QUAY + 0.03),
               colour='#d9a928', role=NOCOL)
    for x in np.arange(560, 880, 18.0):                          # worn lane arrows between the crane legs
        m.quad('plain', (x, -696.7, QUAY + 0.03), (x + 5, -696.7, QUAY + 0.03), (x + 5, -696.4, QUAY + 0.03), (x, -696.4, QUAY + 0.03),
               colour='#cfcabc', role=NOCOL)
    quay_marks(m)
    s.ground('wo_quay_paving', m)
    m = Mesh()
    for z0, z1, colour in ((-8.5, 0.9, '#6f7a68'), (0.9, QUAY, '#cfcabd')):
        m.wall('wo_concrete', (530, -710.03), (931, -710.03), z0, z1, colour=colour, grade=(0.55, 1.0))
    m.box('wo_concrete', (710, -709.65, QUAY - 0.25), (358, 0.7, 0.45), colour='#d8d4c8')
    for x in np.arange(540, 886, 12.0):
        m.box('plain', (x, -709.65, QUAY + 0.2), (6.0, 0.72, 0.02), colour='#d9a928', role=NOCOL, faces='nst')
    for x in np.arange(546, 886, 24.0):                          # bollards, fenders of old tyres
        drum(m, 'plain', x, -708.6, QUAY - 0.1, QUAY + 0.55, 0.26, 8, '#26282a', roof='#3a3c3e')
        drum(m, 'plain', x, -708.6, QUAY + 0.5, QUAY + 0.72, 0.42, 8, '#d9a928', roof='#b98d20', dirt=False)
    for x in np.arange(552, 886, 12.0):
        for z in (0.6, 1.9):
            m.box('plain', (x, -710.35, z), (1.5, 0.55, 1.1), colour='#1c1c1d', role=NOCOL, faces='sewt')
    s.ground('wo_quay_edge', m)
    for k, up in enumerate((False, True)):
        world.model('wo_crane_' + ('up' if up else 'down'), lighten(gantry_crane(up)))
    for k, (x, up) in enumerate(CRANES):
        world.place('wo_crane_' + ('up' if up else 'down'), (x, -696.5, QUAY), 0, 'Port/Quay', f'Crane {k + 1}',
                    light=lamp('#ffe2b0', 1.4, 24, (0, 0, 12)))
        world.footprints.append((box(x - 9, -743, x + 9, -662), '#d8582c'))
    ship, outline = container_ship()
    s.put('wo_ship', ship, *SHIP, z=0.0, foot=outline, colour='#3a5a72', light=lamp('#fff0d0', 1.2, 22, (-58, 8, 17)))
    ship_cargo(world)
    g = gangway()
    s.put('wo_gangway', g, SHIP[0] - 33.75 - 13.1, -709.95 + 0.6, z=QUAY, light=lamp('#ffd9a0', 1.0, 10, (6, 1, 5)))
    m = Mesh()                                                  # mooring lines
    for x0, y0, z0, x1 in ((72, 7.0, 10.0, 835), (60, 11.5, 9.2, 810), (-84, 11, 8.6, 618), (-78, 12.6, 8.4, 641)):
        a, b = np.array((SHIP[0] + x0, SHIP[1] + y0, z0)), np.array((round((x1 - 546) / 24) * 24 + 546, -708.6, QUAY + 0.55))
        t = np.linspace(0, 1, 6)[:, None]
        p = a * (1 - t) + b * t
        p[:, 2] -= 1.3 * np.sin(t[:, 0] * math.pi) * 0.6
        m.tube('plain', p, 0.06, 4, '#cdb98a', caps=False)
    s.ground('wo_mooring', m)
    stack_yard(world)
    stacker = reach_stacker('#e2a07c', PAINT['cream'])
    s.put('wo_reach_stacker_loaded', stacker, 711, -681.5, 14)
    s.put('wo_reach_stacker', reach_stacker('#e6c678'), 868, -693, 160)
    # gate on Quay Road
    m = Mesh()
    shell(m, 'wo_concrete', 5, 3.4, -0.5, 1.1, colour='#e4dfd0')
    shell(m, 'wo_concrete', 5, 3.4, 1.1, 3.1, {'s': [(0.4, 4.6, 1.2, 2.4, 'strip')], 'n': [(0.4, 3.2, 1.2, 2.4, 'strip')],
                                              'e': [(0.4, 3.0, 1.2, 2.4, 'strip')], 'w': [(1.2, 2.2, 1.1, 2.7, 'dark')]}, colour='#e4dfd0', dirt=0)
    m.box('wo_steel', (0, 0, 3.1), (6.6, 5, 0.35), colour='#2f5a7a')
    core(m, 5, 3.4, 0, 3.1)
    s.put('wo_gatehouse', m, GATE_X, -619.5, foot=(5, 3.4), light=lamp(offset=(0, 3, 3.4)))
    m = Mesh()
    z = QUAY
    for side in (-1, 1):
        x = GATE_X + side * 3.6
        m.box('plain', (x, -616.5, z), (0.5, 0.5, 1.15), colour='#d9a928')
        for k in range(6):                                      # raised booms
            a = math.radians(62)
            p = np.array((x + side * math.cos(a) * k, -616.5, z + 1.0 + math.sin(a) * k))
            bar(m, p, p + (side * math.cos(a), 0, math.sin(a)), 0.13, '#c5321f' if k % 2 else '#f0ede2')
    for x in (GATE_X - 11, GATE_X + 11):
        m.box('wo_concrete', (x, -614.5, z - 0.3), (0.7, 0.7, 7.2), colour='#d8d4c8', grade=(0.6, 1.0))
    m.box('wo_steel', (GATE_X, -614.5, z + 5.6), (22.6, 0.5, 1.9), colour='#2f5a7a', role=NOCOL)
    sign(m, 'port', (GATE_X + 4.9, -614.25), (GATE_X - 4.9, -614.25), z + 5.65)
    sign(m, 'visitors', (GATE_X + 9.6, -613.9), (GATE_X + 8.2, -613.9), z + 1.3, posts=True)
    holes = [box(GATE_X - 11, -620, GATE_X + 11, -600), box(575, -620, 583, -600), box(858, -620, 866, -600)]
    fence(m, [(532, -700), (532, -614.3), (888, -614.3), (888, -700)], lambda x, y: QUAY - 0.05, gaps=holes)
    s.ground('wo_port_gate', m)
    r = np.random.default_rng(3)
    for x, y in ((538, -630), (700, -684), (722, -684), (880, -640), (545, -684), (792, -634)):
        world.prop('wo_mast', x, y, QUAY, 0)
    for k in range(26):                                         # clutter at the feet of things
        x, y = 545 + 335 * r.random(), (-690.5 if k % 2 else -634.0) + r.normal(0, 0.8)
        if abs(x - GATE_X) > 9:
            world.prop(('wo_pallets', 'wo_drum_blue', 'wo_drum_rust', 'wo_crates', 'wo_tyres')[k % 5], x, y, QUAY, r.random() * 360)
    for k in range(5):
        world.prop('wo_jersey', 541, -690 + k * 3.4, QUAY, 90)
    world.markers['port.gate'] = (GATE_X, -608, plan.height(GATE_X, -608) + 0.2, 180)
    world.markers['port.ship'] = (SHIP[0] - 33.5, SHIP[1] + 12.2, 8.3, 180)
    world.markers['port.deal'] = (727, -644, QUAY + 0.1, 90)


def warehouse(name, w, d, h, wall, roof, docks, trim='#d8d6cf', doors=(), office=True):
    """A freight shed with loading docks to the south: raised doors under a canopy."""
    m = Mesh()
    front = [(u - 1.5, u + 1.5, 1.15, 4.35, 'dock') for u in docks] + [(u - 2.4, u + 2.4, 0, 5.0, 'roll', '#c8d2d6') for u in doors]
    if office:
        front += [(w - 2.6, w - 1.5, 0.0, 2.2, 'door'), (w - 6.6, w - 3.4, 1.1, 2.4, 'office'), (w - 6.6, w - 3.4, 4.0, 5.3, 'office_lit')]
    side = even(d, max(2, int(d // 9)), 3.6, h - 2.3, h - 1.0, ['strip'])
    shed(m, w, d, h, d * 0.10, wall, roof, {'s': front, 'e': side, 'w': side, 'n': [(w / 2 - 2, w / 2 + 2, 0, 4.4, 'roll_rust')]},
         plinth=1.1, vents=max(2, int(w // 14)), trim=trim)
    y = -d / 2
    if docks:
        a, b = min(docks) - w / 2 - 2.6, max(docks) - w / 2 + 2.6
        m.box('wo_sheet', ((a + b) / 2, y - 1.5, 4.95), (b - a, 3.0, 0.16), colour=trim, role=NOCOL)
        for x in np.linspace(a + 0.4, b - 0.4, max(2, int((b - a) // 5))):
            bar(m, (x, y, 6.4), (x, y - 2.8, 5.1), 0.09, '#77797a')
        for k, u in enumerate(docks):
            x = u - w / 2
            m.box('plain', (x - 1.35, y - 0.12, 0.35), (0.3, 0.26, 0.55), colour='#17181a', role=NOCOL)
            m.box('plain', (x + 1.35, y - 0.12, 0.35), (0.3, 0.26, 0.55), colour='#17181a', role=NOCOL)
            sign(m, f'n{k % 8 + 1}', (x - 0.35, y), (x + 0.35, y), 5.35 + 0.0, out=0.05)
    for u in doors:                                             # frames and guard posts
        x = u - w / 2
        for s in (-2.6, 2.6):
            m.tube('plain', [(x + s, y - 0.5, -0.2), (x + s, y - 0.5, 1.1)], 0.13, 7, '#e0b84a')
    if name:
        sign(m, name, (-w * 0.16, y), (w * 0.16, y), h - w * 0.32 * 0.17 - 0.35)
    return m


def empty_warehouse():
    """Hall 9, to let and open to anyone: 44 x 30 m, one big door up, a mezzanine office."""
    m = Mesh()
    w, d, h = 44, 30, 8.5
    front = [(5, 10.5, 0, 5.2, None), (15, 20.5, 0, 5.2, 'roll_rust'), (25.5, 26.7, 0, 2.3, None),
             *[(30 + 3.4 * k, 32.6 + 3.4 * k, 4.6, 7.0, 'sash_dirty') for k in range(4)]]
    side = even(d, 5, 3.0, 4.8, 7.2, ['sash_dirty', 'sash', 'sash_dirty'])
    back = even(w, 7, 3.0, 4.8, 7.2, ['sash', 'sash_dirty', 'sash_dirty']) + [(8, 9.2, 0, 2.3, None)]
    shed(m, w, d, h, 3.4, '#a9b5b2', '#b7a596', {'s': front, 'e': side, 'w': side, 'n': back}, plinth=1.1, enter=True, vents=3)
    m.box('wo_sheet', (-14.25, -14.8, 5.1), (5.4, 0.2, 0.5), colour='#9aa0a0', role=NOCOL)      # rolled-up door
    m.quad('wo_concrete', (-22, -15, 0.02), (22, -15, 0.02), (22, 15, 0.02), (-22, 15, 0.02), colour='#a19c92')
    steel = '#8c9698'
    for x in np.linspace(-22 + 7.33, 22 - 7.33, 5):             # portal frames
        for y in (-14.6, 14.6):
            m.box('wo_steel', (x, y, 0), (0.3, 0.45, h), colour=steel, grade=(0.6, 0.9))
        m.box('wo_steel', (x, 0, 0), (0.35, 0.35, h + 2.2), colour=steel, grade=(0.6, 0.9))
        for s in (-1, 1):
            bar(m, (x, s * 14.6, h - 0.2), (x, 0, h + 3.0), 0.34, steel)
            bar(m, (x, s * 14.6, h - 0.5), (x, 0, h - 0.5), 0.16, steel)
            bar(m, (x, s * 7.3, h - 0.5), (x, s * 7.3, h + 1.3), 0.12, steel)
            bar(m, (x, s * 7.3, h + 1.3), (x, 0, h - 0.5), 0.10, steel)
    for y in (-9.5, -4.7, 4.7, 9.5):
        z = h + 3.2 * (1 - abs(y) / 15) - 0.1
        m.box('plain', (0, y, z), (43.6, 0.12, 0.2), colour='#6d7475', role=NOCOL, faces='nsb')
    # mezzanine in the back east corner with an office looking down on the floor
    mx, my, mz = 15.5, 9.5, 3.4
    m.box('wo_steel', (mx, my, mz - 0.3), (13, 11, 0.3), colour='#8a8f8c')
    for x in (9.4, 15.5, 21.6):
        m.box('wo_steel', (x, 4.3, 0), (0.25, 0.25, mz - 0.3), colour='#d0b25a')
    shell(m, 'wo_wood', 8, 6, mz, mz + 2.8, {'s': [(0.6, 1.7, mz, mz + 2.1, None), (2.6, 7.2, mz + 1.0, mz + 2.2, 'office_lit')],
                                            'w': [(1.4, 4.6, mz + 1.0, mz + 2.2, 'office')]}, at=(18, 12), sides='sw', colour='#d9cdb0', dirt=0, depth=0.1, pane=SOLID)
    m.box('wo_wood', (18, 12, mz + 2.8), (8.2, 6.2, 0.15), colour='#a39a86')
    m.box('wo_wood', (19.6, 13.4, mz), (1.8, 0.8, 0.76), colour='#c09a6a')
    strip(m, 'rail', (9.0, 4.05, mz), (22, 4.05, mz), 1.05, solid=True)
    strip(m, 'rail', (9.0, 15, mz), (9.0, 5.4, mz), 1.05, solid=True)
    stairs(m, (3.6, 4.7, 0), 270, 1.2, mz, 5.4, '#b7b9b4')
    for k in range(3):                                          # racking along the back wall
        x = -17 + k * 5.6
        for z in (0.1, 2.0, 3.9):
            m.box('wo_steel', (x, 13.6, z), (5.4, 1.1, 0.12), colour='#d98f5a', role=NOCOL)
        for u in (-2.7, 0, 2.7):
            for v in (13.1, 14.1):
                bar(m, (x + u, v, 0), (x + u, v, 5.0), 0.1, '#5f7f9a')
        if k != 1:
            m.box('wo_wood', (x - 1.2, 13.6, 2.12), (1.6, 0.9, 1.0), colour='#d6bf9c', role=NOCOL)
            m.box('wo_wood', (x + 1.1, 13.6, 0.22), (1.3, 0.9, 0.8), 6, '#b58a58', NOCOL)
        m.box('plain', (x, 13.6, 0), (5.4, 1.1, 5), role=COL)
    for x in (-14, 0, 12):                                      # hanging lamps
        bar(m, (x, -4, h - 0.3), (x, -4, 6.6), 0.04, '#2a2a2a', sides=3)
        drum(m, 'plain', x, -4, 6.2, 6.6, 0.5, 8, '#4d5a56', NOCOL, roof='#3e4a46', r1=0.12, dirt=False)
        m.box('plain', (x, -4, 6.12), (0.5, 0.5, 0.1), colour='#ffe9b8', role=NOCOL)
    sign(m, 'lease', (6.2, -15), (8.2, -15), 2.4)
    sign(m, 'n8', (1.0, -15), (2.6, -15), 6.0)
    return m


def port_office():
    """Three storeys, warm stucco panels and long windows, a clock-less watch room on top."""
    m = Mesh()
    w, d = 34, 13
    for k in range(3):
        z = k * 3.6
        row = even(w, 9, 2.7, z + 1.0, z + 2.7, ['office', 'office', 'office_lit', 'office'], margin=0.6)
        if k == 0:
            row = [h for h in row if not 14.6 < (h[0] + h[1]) / 2 < 19.4] + [(15.4, 18.6, 0, 2.9, 'door_glass')]
        ends = even(d, 3, 2.6, z + 1.0, z + 2.7, ['office', 'office_lit', 'office'])
        shell(m, 'pl_stucco', w, d, z if k else -1.5, z + 3.6, {'s': row, 'n': row if k else even(w, 9, 2.7, 1.0, 2.7, ['office']), 'e': ends, 'w': ends},
              colour='#f3e8d2' if k else '#dccbb4', whole=(-1.5, 10.8), sill='#d8d2c4')
        m.box('wo_concrete', (0, 0, z + 3.45), (w + 0.5, d + 0.5, 0.28), colour='#e9e3d3', role=NOCOL)
    m.box('wo_concrete', (0, 0, 10.8), (w, d, 0.1), colour='#8f8a80')
    shell(m, 'pl_stucco', w, d, 10.8, 11.6, colour='#f3e8d2', dirt=0)
    shell(m, 'wo_concrete', 9, 7, 10.8, 14.4, {q: [(0.5, 8.5 if q in 'sn' else 6.5, 12.0, 13.6, 'strip')] for q in 'senw'}, at=(9, 1),
          colour='#e9e3d3', dirt=0)
    m.box('wo_steel', (9, 1, 14.4), (10.4, 8.4, 0.3), colour='#7f9cae')
    beam_lattice(m, (13, 4, 11), (13, 4, 21), 0.7, '#e6e2d6', 1.6)
    m.box('wo_steel', (-7, 2, 10.9), (3, 2.2, 1.6), colour='#c9cac4', role=NOCOL)
    m.box('wo_steel', (-12, 0, 10.9), (2, 2, 1.2), colour='#b9bab2', role=NOCOL)
    m.box('wo_concrete', (0, -d / 2 - 1.6, 3.05), (7, 3.4, 0.3), colour='#7f9cae', role=NOCOL)      # porch
    for x in (-3.1, 3.1):
        m.box('wo_concrete', (x, -d / 2 - 3.0, -0.3), (0.35, 0.35, 3.4), colour='#e9e3d3')
    m.box('wo_concrete', (0, -d / 2 - 1.7, -0.3), (7, 3.6, 0.36), colour='#c9c4b8')
    sign(m, 'customs', (-7.5, -d / 2), (7.5, -d / 2), 7.35 - 0.6, height=0.95)
    core(m, w, d, -1, 14)
    return m


def fuel_tank(r, h, colour, label=None):
    """A storage tank with a roof rail and a stair winding up its side."""
    m = Mesh()
    drum(m, 'wo_steel', 0, 0, -0.4, h, r, 26, colour, roof='#c9cac2', dome=r * 0.08)
    for z in (h * 0.36, h * 0.7, h - 0.12):
        drum(m, 'plain', 0, 0, z, z + 0.14, r + 0.09, 26, tuple(rgb(colour) * 0.72), NOCOL, roof=None, dirt=False)
    rails_round(m, 0, 0, h, r - 0.1, 20)
    n = 14
    a0, turn = math.radians(-120), math.radians(125) * 9 / max(r, 6)
    for k in range(n):
        a, b = a0 + turn * k / n, a0 + turn * (k + 1) / n
        p, q = (np.array((math.cos(t) * (r + 0.75), math.sin(t) * (r + 0.75), h * u / n)) for t, u in ((a, k), (b, k + 1)))
        i, j = (np.array((math.cos(t) * r, math.sin(t) * r, h * u / n)) for t, u in ((a, k), (b, k + 1)))
        m.quad('wo_steel', i, p, q, j, colour='#a9aca6', role=NOCOL)
        out = 1.55 / 0.75 - 0.7
        strip(m, 'rail', i + (p - i) * out, j + (q - j) * out, 1.0)
        m.quad('wo_steel', i, i + (p - i) * out, j + (q - j) * out, j, colour='#8f928d', role=NOCOL)
    if label:
        a = -math.pi / 2
        for t in (0,):
            sign(m, label, (-1.1, -r - 0.02), (1.1, -r - 0.02), 1.7, out=0.12)
    return m


def port_yards(world):
    """Block B: freight halls, the empty hall, the port office. Block A: tanks and rails."""
    s = Site(world, 'Port/Freight')
    m = Mesh()
    yard(m, box(533, -586.5, 887, -430).difference(plan.lot_polygon('courier', 2.2)), cell=12)
    for x in (662, 672, 682, 692, 702, 712, 722, 733):          # bay lines before the docks
        m.quad('plain', (x - 5.06, -506, QUAY + 0.03), (x - 4.94, -506, QUAY + 0.03), (x - 4.94, -487, QUAY + 0.03), (x - 5.06, -487, QUAY + 0.03),
               colour='#d9c06a', role=NOCOL)
    for x in np.arange(664, 740, 3.0):                          # car park behind the office
        m.quad('plain', (x - 0.06, -556, QUAY + 0.03), (x + 0.06, -556, QUAY + 0.03), (x + 0.06, -551, QUAY + 0.03), (x - 0.06, -551, QUAY + 0.03),
               colour='#e3dfd2', role=NOCOL)
    s.ground('wo_freight_paving', m)
    docks = [5, 15, 25, 35, 45]
    s.put('wo_hall_tideway', warehouse('tideway', 66, 36, 9.5, '#e3dccb', '#a9b0ae', docks, '#c98476', doors=(54,)), 695, -455, 0,
          foot=(66, 36), colour='#b9b1a0', light=lamp('#ffe0ac', 1.2, 12, (-10, -20, 5)))
    s.put('wo_hall_empty', empty_warehouse(), 762, -462, 0, foot=(44, 30), colour='#8f9a98', light=lamp('#ffdfa6', 1.6, 12, (0, -2, 6)))
    s.put('wo_hall_cold', warehouse('coldstar', 56, 40, 11, '#cfe0e8', '#dfe3e2', [6, 14, 22, 30], '#7f9cae', doors=(40,)), 852, -460, 0,
          foot=(56, 40), colour='#9db4c0', light=lamp('#dfeaff', 1.2, 12, (-8, -23, 5)))
    s.put('wo_port_office', port_office(), 700, -574, 0, foot=(34, 13), colour='#d9c9a4', light=lamp(offset=(0, -8, 3)))
    red, blue = lorry_trailer('#e6e3da', 'tideway'), lorry_trailer('#9db9cc', 'coldstar')
    for x, y, turn, mesh, name in ((667, -480.2, 180, red, 'red'), (707, -480.2, 180, red, 'red'),
                                   (838, -487.2, 180, blue, 'blue')):
        s.put(f'wo_trailer_{name}', mesh, x, y, turn)
    for x, y, turn, name in ((687, -481.8, 180, 'tideway'), (846, -488.8, 180, 'white'), (876, -512, 0, 'white')):
        world.prop(f'wo_lorry_{name}', x, y, QUAY, turn)
    s.put('wo_forklift', forklift('#e6bf62'), 717, -486, 200)
    world.place('wo_forklift', (752, -466, QUAY), 40, s.group)
    r = np.random.default_rng(8)
    names = [f'wo_box40_{k}' for k in PAINT]
    for i, x in enumerate((790, 804.5, 819, 833.5)):            # an overflow stack by Quay Road
        for j, y in enumerate((-580, -577.4, -570.5, -567.9, -561.0, -558.4)):
            if (i + 2 * j) % 7 != 3:
                for level in range(int(r.integers(1, 4))):
                    world.prop(names[r.integers(len(names))], x, y, QUAY + level * 2.61, 180 * r.integers(2))
    world.prop('wo_open_blue', 775, -574, QUAY, 90)
    world.prop('wo_open_brown', 768, -580, QUAY, 180)
    for k in range(34):
        x, y = ((549.8 + 1.5 * r.random(), -566 + 125 * r.random()), (660 + 215 * r.random(), -434.5), (745 + 34 * r.random(), -449.5 + r.normal(0, 0.5)))[k % 3]
        if not shapely.contains(plan.lot_polygon('courier', 3), Point(x, y)) and not (k % 3 == 1 and x < 735):
            world.prop(('wo_pallets', 'wo_crates', 'wo_drum_rust', 'wo_tyres', 'wo_pallets', 'wo_drum_blue')[k % 6], x, y, QUAY, 360 * r.random())
    for x, y in ((655, -520), (740, -505), (812, -510), (882, -545), (745, -582)):
        world.prop('wo_mast', x, y, QUAY, 180)
    m = Mesh()
    flat = lambda x, y: plan.height(x, y) + 0.17
    fence(m, [(762, -585.5), (886, -585.5), (886, -431)], flat, gaps=[box(845, -590, 862, -580)])
    fence(m, [(886, -431), (735, -431)], flat, gaps=[box(778, -440, 786, -425)])
    s.ground('wo_freight_fence', m)
    world.markers['warehouse.empty'] = (747.8, -474, QUAY + 0.05, 0)
    world.markers['port.office'] = (700, -585, plan.height(700, -585) + 0.25, 0)

    s = Site(world, 'Port/Tank farm and rails')
    m = Mesh()
    area = box(533, -409.9, 887, -279.5)
    yard(m, area, cell=12, colour='#dcd8d0')
    z0 = plan.height(840, -350)
    s.ground('wo_rail_paving', m)
    m = Mesh()                                                  # the bund: a wall round the tanks, steps over it
    x0, y0, x1, y1 = 776, -404, 882, -290
    zb = min(plan.height(x, y) for x in (x0, x1) for y in (y0, y1)) - 0.5
    top = max(plan.height(x, y) for x in (x0, x1) for y in (y0, y1)) + 1.2
    m.prism('wo_concrete', box(x0, y0, x1, y1).difference(box(x0 + 0.4, y0 + 0.4, x1 - 0.4, y1 - 0.4)), zb, top, 'wo_concrete',
            '#d6cfbf', '#e4dfd2', grade=(0.62, 1.0))
    for y, turn, xx in ((-347, 270, x0 - 1.8), (-347, 90, x0 + 2.2)):
        zz = plan.height(xx, y) + YARD
        stairs(m, (xx, y, zz), turn, 1.4, top - zz, 1.8, '#c9c4b8', 'wo_concrete', rails=False, solid=True)
    pipes = ((790, '#c9ccc4'), (791.1, '#d9b870'), (792.2, '#b9c7cf'))
    zp = z0 + 1.1
    for k, (x, colour) in enumerate(pipes):                     # pipe rack from the tanks to the filling bay
        m.tube('wo_steel', [(x, -398, zp + 0.25), (x, -296, zp + 0.25)], 0.2, 8, colour)
        m.tube('wo_steel', [(x, -345 - 4 * k, zp + 0.25), (x, -345 - 4 * k, zp + 4.6), (746, -345 - 4 * k, zp + 4.6), (746, -345 - 4 * k, zp - 0.6)], 0.2, 8, colour)
    for y in np.arange(-396, -296, 9.0):
        m.box('wo_steel', (791.1, y, z0 - 0.4), (3.2, 0.25, 1.5), colour='#8f928d', role=NOCOL)
    for x in (752, 762, 771):
        for y in (-344, -354):
            bar(m, (x, y, z0 - 0.5), (x, y, zp + 4.4), 0.25, '#8f928d')
        bar(m, (x, -344, zp + 4.35), (x, -354, zp + 4.35), 0.25, '#8f928d')
    for x, y in ((784, -404.02), (840, -404.02)):
        sign(m, 'danger', (x, y), (x + 1.6, y), top - 1.35, out=0.05)
    s.ground('wo_tank_bund', m)
    for k, (x, y, r_, h, colour) in enumerate(((814, -318, 13, 12, '#eceade'), (858, -320, 14.5, 14, '#e9dcc4'), (812, -377, 12, 10, '#dfe5e2'),
                                               (858, -374, 15, 12, '#eceade'), (835.5, -347, 6, 15, '#d9b08c'))):
        s.put(f'wo_tank{k}', fuel_tank(r_, h, colour, 'danger'), x, y, 0, foot=Point(0, 0).buffer(r_, 8), colour='#c9c6b8')
    m = Mesh()                                                  # sidings with ballast
    for y in (-287.5, -293.5):
        m.poly('wo_dirt', box(538, y - 2.2, 772, y + 2.2), lambda x, q: plan.height(x, q) + YARD + 0.03, '#a8968a', NOCOL, cell=8)
        for x in np.arange(539, 772, 2.0):
            m.box('wo_wood', (x, y, plan.height(x, y) + YARD), (0.26, 2.5, 0.1), 0, '#6f5a48', NOCOL, faces='ewt')
        for v in (-0.75, 0.75):
            p = np.arange(538, 773, 9.0)
            for a, b in zip(p, p[1:]):
                za, zb2 = plan.height(a, y) + YARD, plan.height(b, y) + YARD
                m.quad('plain', (a, y + v - 0.05, za + 0.2), (b, y + v - 0.05, zb2 + 0.2), (b, y + v + 0.05, zb2 + 0.2), (a, y + v + 0.05, za + 0.2), colour='#a59a8c', role=NOCOL)
                for e in (-0.05, 0.05):
                    m.quad('plain', (a, y + v + e, za), (b, y + v + e, zb2), (b, y + v + e, zb2 + 0.2), (a, y + v + e, za + 0.2), colour='#6b4a38', role=NOCOL)
        zz = plan.height(772, y)
        m.box('wo_wood', (772.4, y, zz), (0.5, 2.8, 1.3), colour='#d9b45a')
    s.ground('wo_siding', m)
    cars = {'box': wagon('box', '#c98f78'), 'hopper': wagon('hopper', '#a3aeb0'), 'tank': wagon('tank', '#dcd9cc'), 'shunter': wagon('shunter', '#e0b25c')}
    world.model('wo_wagon_box2', lighten(wagon('box', '#9db0a0')))
    for x, y, key in ((756, -287.5, 'tank'), (741, -287.5, 'tank'), (726, -287.5, 'tank'), (700, -287.5, 'shunter'),
                      (640, -293.5, 'box'), (625, -293.5, 'box2'), (610, -293.5, 'hopper'), (595, -293.5, 'hopper'), (564, -293.5, 'box')):
        z = plan.height(x, y) + YARD + 0.02
        if key != 'box2' and f'wo_wagon_{key}' not in world.models:
            world.model(f'wo_wagon_{key}', cars[key])
        world.place(f'wo_wagon_{key}', (x, y, z), 0, s.group)
    m = warehouse('', 84, 22, 7, '#d8b7a0', '#a59c94', [8, 18, 28, 38, 48, 58, 68], '#d8c8a8', office=True)
    s.put('wo_goods_shed', m, 590, -318, 180, foot=(84, 22), colour='#a98d7c', light=lamp(offset=(10, -13, 5)))
    for i, x in enumerate((648, 662.5, 677, 698, 712.5, 727)):  # empties, five high at the back
        for j, y in enumerate((-398, -395.4, -392.8, -384.0, -381.4, -371.0, -368.4)):
            if (i * 3 + j) % 8 != 5:
                for level in range(int(r.integers(1, 5)) if j < 5 else 1 + (i + j) % 2):
                    world.prop(names[r.integers(len(names))], x, y, plan.height(x, y) + YARD + level * 2.61, 180 * r.integers(2))
    world.prop('wo_open_green', 662, -377.0, plan.height(662, -377) + YARD, 0)
    world.place('wo_reach_stacker', (690, -352, plan.height(690, -352) + YARD), 230, s.group)
    for x, y, t in ((560, -350, 90), (560, -356, 90)):
        world.place('wo_trailer_red', (x, y, plan.height(x, y) + YARD), t, s.group)
    m = Mesh()
    fence(m, [(886, -281), (886, -409)], flat)
    fence(m, [(886, -409), (534, -409), (534, -281)], flat, gaps=[box(620, -415, 634, -400), box(530, -345, 540, -333), box(742, -415, 750, -400)])
    s.ground('wo_rail_fence', m)
    for x, y in ((640, -340), (745, -366), (580, -380), (690, -300)):
        world.prop('wo_mast', x, y, plan.height(x, y) + YARD, 0)
    for k in range(20):
        x, y = 640 + 90 * r.random(), -335 - 26 * r.random()
        world.prop(('wo_pallets', 'wo_tyres', 'wo_drum_rust', 'wo_crates')[k % 4], x, y, plan.height(x, y) + YARD, 360 * r.random())

    # north of the freeway: a police impound behind mesh
    s = Site(world, 'Port/Impound')
    m = Mesh()
    lot = box(708, -243.5, 886, -194)
    yard(m, lot, cell=8, colour='#d4d1ca')
    fence(m, [(709, -243), (885, -243), (885, -195), (709, -195), (709, -243)], flat, gaps=[box(790, -200, 800, -190)])
    s.ground('wo_impound', m)
    for k, x in enumerate(np.arange(714, 884, 5.0)):
        for y in (-237, -227, -213, -203):
            if (k * 5 + int(-y)) % 7 not in (1, 4) and not (y > -215 and 788 < x < 803):
                kind = ('saloon', 'hood', 'van', 'blocks')[(k + int(-y) // 20) % 4]
                world.prop('wo_wreck_' + kind, x, y, plan.height(x, y) + YARD, 90 + r.normal(0, 5))
    world.markers['impound'] = (795, -202, plan.height(795, -202) + 0.3, 180)


def tug(colour='#b0604c'):
    """A harbour tug, 21 m, its bow to the east; z 0 is the sea."""
    m = Mesh()
    xs, half, deck = [-10.5, -9, -2, 5, 8.5, 10.8], [2.4, 3.1, 3.5, 3.3, 2.0, 0.3], [1.5, 1.4, 1.4, 1.9, 2.5, 2.9]
    for s in (-1, 1):
        for k in range(5):
            i, j = (k, k + 1) if s < 0 else (k + 1, k)
            a, b = (xs[i], s * half[i]), (xs[j], s * half[j])
            low = [(p[0] * 0.95, p[1] * 0.8, -1.5) for p in (a, b)]
            m.quad('wo_steel', low[0], low[1], (*b, deck[j]), (*a, deck[i]), colour='#33393d', grade=(0.5, 1.0))
            m.quad('wo_steel', (*a, deck[i]), (*b, deck[j]), (*b, deck[j] + 0.7), (*a, deck[i] + 0.7), colour=colour)
            m.quad('wo_steel', (b[0], b[1] * 0.95, deck[j]), (a[0], a[1] * 0.95, deck[i]), (a[0], a[1] * 0.95, deck[i] + 0.7), (b[0], b[1] * 0.95, deck[j] + 0.7), colour='#d8cfb8', role=NOCOL)
            c = (np.array(a) + b) / 2 * (1, 1.05)
            m.tube('plain', [(c[0] - 0.4, c[1], deck[k] - 0.6), (c[0] + 0.4, c[1], deck[k] - 0.6)], 0.45, 7, '#1a1a1b')
    m.quad('wo_steel', (-10.5, 2.4, -1.5), (-10.5, -2.4, -1.5), (-10.5, -2.4, 2.2), (-10.5, 2.4, 2.2), colour='#33393d')
    outline = Polygon([(x, -h) for x, h in zip(xs, half)] + [(x, h) for x, h in zip(xs[::-1], half[::-1])])
    m.poly('wo_steel', outline, lambda x, y: np.interp(x, xs, deck), '#8f6a58', cell=6)
    row = even(5.5, 3, 1.0, 2.6, 3.4, ['home', 'home_curtain'])
    shell(m, 'wo_steel', 6.5, 4.4, 1.3, 4.2, {'s': row, 'n': row}, at=(1.5, 0), colour='#ece6d6', dirt=0, depth=0.08)
    m.box('wo_steel', (1.5, 0, 4.2), (7.2, 5.0, 0.14), colour='#c9cbc4')
    ring = {q: [(0.2, (3.2 if q in 'sn' else 2.8), 5.1, 6.3, 'strip')] for q in 'senw'}
    shell(m, 'wo_steel', 3.4, 3.0, 4.3, 6.8, ring, at=(2.6, 0), colour='#ece6d6', dirt=0, depth=0.06)
    m.box('wo_steel', (2.6, 0, 6.8), (4.2, 3.8, 0.16), colour=colour)
    core(m, 6.5, 4.4, 1.3, 6.6, at=(1.5, 0))
    drum(m, 'wo_steel', -0.9, 0, 4.3, 7.4, 0.75, 9, colour, NOCOL, roof='#201f1f', dirt=False)
    bar(m, (2.4, 0, 6.9), (2.4, 0, 10.6), 0.14, '#ece6d6')
    bar(m, (2.4, -1.2, 9.2), (2.4, 1.2, 9.2), 0.1, '#ece6d6')
    m.box('plain', (-6.4, 0, 1.4), (1.6, 1.8, 1.2), colour='#4b5a52')
    return m


def barge():
    """A flat work barge with a crawler crane's worth of gravel on it."""
    m = Mesh()
    frustum(m, 'wo_steel', (-15.5, 15.5, -5.2, 5.2), (-17, 17, -5.5, 5.5), -1.4, 1.5, '#5d6468', 'nsewt', SOLID)
    for x in np.linspace(-14, 14, 8):
        for s in (-1, 1):
            m.box('plain', (x, s * 5.65, 0.2), (0.9, 0.35, 1.0), colour='#1b1b1c', role=NOCOL)
    for a, b in (((-12, -4), (12, -4)), ((12, 4), (-12, 4)), ((12, -4), (12, 4)), ((-12, 4), (-12, -4))):
        m.wall('wo_steel', a, b, 1.5, 2.9, colour='#a98474')
        m.wall('wo_steel', b, a, 1.5, 2.9, colour='#8a6c60', role=NOCOL)
    for x, h, c in ((-6.5, 2.2, '#c9a878'), (0.5, 2.8, '#c9a878'), (7, 2.0, '#a9a59c')):
        drum(m, 'wo_concrete', x, 0, 1.5, 1.5 + h, 3.9, 9, c, roof=c, r1=0.6, dome=0.2)
    for x in (-15.6, 15.6):
        for s in (-1, 1):
            m.box('plain', (x, s * 4.4, 1.5), (0.4, 0.4, 0.6), colour='#2b2f31', role=NOCOL)
    return m


def port_life(world):
    """Sheds, cabins, machines and boats that fill the port between its landmarks."""
    def put(spots, z=None):
        for name, x, y, t in spots:
            world.prop('wo_' + name, x, y, plan.height(x, y) + YARD if z is None else z, t)

    s = Site(world, 'Port/Quay')
    terrace(s, 'wo_crane_workshop', 0, [(567, -623.2, 46, 14, 'RRRWD', dict(seed=2, h=8.0, roof='gable', mat='wo_sheet'))], colour='#8fa3a8')
    terrace(s, 'wo_lashing_store', 0, [(775, -623.5, 34, 13, 'RRWD', dict(seed=3, h=6.0, roof='bow', mat='wo_sheet'))], colour='#a59c94')
    s.put('wo_gate_canopy', canopy(25, 9, 5.6, key='port'), GATE_X, -627.4, 0, z=QUAY, foot=(25, 9), colour='#2f5a7a', light=lamp('#e8f0ff', 1.2, 12, (0, 0, 5)))
    m = Mesh()
    for x in (GATE_X - 6.2, GATE_X, GATE_X + 6.2):              # booths between the gate's lanes
        m.box('wo_concrete', (x, -627.4, QUAY), (1.9, 7.5, 0.18), colour='#d9b45a')
        m.box('wo_steel', (x, -627.4, QUAY + 0.18), (1.5, 2.6, 2.4), colour='#e6e2d6', grade=(0.7, 1.0))
        for e in (-0.77, 0.77):
            a, b = (x + e, -627.4 - e * 1.4), (x + e, -627.4 + e * 1.4)
            m.wall('wo_openings', a, b, QUAY + 1.2, QUAY + 2.2, cut_uv(OPEN, 'office_lit'), role=NOCOL)
    for x in (646, 660, 820, 838):                              # racks where cooled boxes hang on power
        for u in (-1, 1):
            m.box('wo_steel', (x + u * 6.6, -626, QUAY), (0.3, 6.4, 5.6), colour='#7f9cae', faces='nsewt')
        for z in (2.7, 5.4):
            m.box('wo_steel', (x, -629.1, QUAY + z), (13.4, 0.8, 0.1), colour='#8f9594', role=NOCOL)
            strip(m, 'rail', (x - 6.7, -629.5, QUAY + z), (x + 6.7, -629.5, QUAY + z), 1.0)
    # hatch covers, spreaders and lashing cages along the quay
    for x, y, n in ((597, -696, 3), (690, -697, 2), (770, -696, 4), (848, -697, 3)):
        for k in range(n):
            m.box('wo_steel', (x + 0.3 * k, y, QUAY + 0.1 + k * 0.95), (12.4, 9.5, 0.75), colour=('#b98f7d', '#9fb0ac', '#a98474', '#c9b48a')[(k + n) % 4], grade=(0.6, 1.0))
            for u in (-5.2, 5.2):                               # bright ends and lifting sockets
                m.box('plain', (x + 0.3 * k + u, y, QUAY + 0.32 + k * 0.95), (1.3, 9.54, 0.3), colour='#d9b45a', role=NOCOL, faces='ns')
            m.box('wo_wood', (x + 0.3 * k, y, QUAY + 0.0 + k * 0.95), (11, 9.0, 0.12), colour='#6f5a48', role=NOCOL, faces='nsew')
    for x, y in ((622, -691), (742, -691), (832, -692)):
        m.box('wo_steel', (x, y, QUAY + 0.3), (12, 2.3, 0.5), colour='#e0b42c', faces='nsewt')
        for u in (-5.4, 5.4):
            m.box('plain', (x + u, y, QUAY), (0.5, 2.3, 0.3), colour='#3a3b3c', role=NOCOL)
    s.ground('wo_quay_gear', m)
    for x in (646, 660, 820, 838):
        for y in (-627.2, -624.7):
            for level in range(2):
                world.prop('wo_box40_grey', x, y, QUAY + level * 2.75, 0)
    put([('hauler_red', 632, -700, 90), ('hauler_blue', 675, -690.5, 90), ('hauler_red', 757, -684, 270), ('hauler_blue', 690, -634, 90),
         ('hauler_red', 800, -634.5, 270), ('lorry_tideway', 705, -640, 0), ('cabin_blue', 604, -622, 0),
         ('cabin_white', 612, -622, 0), ('cabin_white', 750, -621, 0), ('cabin_blue', 874, -622, 0), ('tote', 598, -619, 0), ('tote', 599.5, -619, 4),
         ('cable_drum', 580, -689, 30), ('cable_drum', 583, -688, 80), ('dumpster', 594, -629.5, 0), ('van', 756, -633.5, 90), ('car2', 604, -630, 90),
         ('car5', 610, -630, 92), ('drum_rust', 700, -652, 0), ('crates', 723, -660, 10), ('pallets', 700, -672, 0), ('tyres', 723.5, -676, 0)], QUAY)
    for x, y in ((604, -622), (874, -622)):                     # a second cabin on top
        world.prop('wo_cabin_white', x, y, QUAY + 2.88, 0)
    world.place('wo_reach_stacker', (706, -665, QUAY), 100, s.group)
    s.put('wo_tug', tug(), 586, -715.5, 0, z=0.0, foot=(22, 7), colour='#b0503c')
    s.put('wo_barge', barge(), 835, -717, 0, z=0.0, foot=(34, 11), colour='#5b5f60')
    world.markers['port.lanes'] = (708, -650, QUAY + 0.1, 0)

    s = Site(world, 'Port/Freight')
    terrace(s, 'wo_bonded_stores', 0, [(812, -527, 84, 20, 'LLLDLLLWDLLL', dict(seed=1, h=7.6, roof='gable', name='bonded'))], colour='#a56a50')
    terrace(s, 'wo_quay_road_row', 0, [
        (566, -576.5, 26, 15, 'RRWD', dict(seed=50, h=6.6, roof='gable', mat='wo_sheet')),
        (592, -576.5, 24, 15, 'GEGW', dict(seed=51, floors=2)),
        (631, -576.5, 32, 15, 'RRRRD', dict(seed=52, h=6.2))], colour='#a07060')
    terrace(s, 'wo_harbor_yard_row', 270, [
        (541.5, -545, 24, 14, 'RRWD', dict(seed=53, h=6.0)),
        (541.5, -518, 22, 14, 'WEWR', dict(seed=54, h=6.4, roof='bow', mat='wo_sheet'))], colour='#a07060')
    terrace(s, 'wo_container_road_row', 180, [
        (546.5, -438.5, 24, 15, 'GEGR', dict(seed=55, floors=2, awning='#a9604e')),
        (571.5, -438.5, 25, 15, 'RRRD', dict(seed=56, h=6.4, roof='gable', mat='wo_sheet')),
        (609, -438.5, 26, 15, 'RRWD', dict(seed=57, h=6.0)),
        (636.5, -438.5, 28, 15, 'RRRWD', dict(seed=58, h=7.0, roof='bow', mat='wo_sheet'))], colour='#a07060')
    m = Mesh()
    apron(m, box(536, -565.5, 886, -558), cell=12)              # the lorry road through the yard, darker with wear
    apron(m, box(654, -558, 660, -487), cell=12)
    apron(m, box(748, -558, 756, -482), cell=12)
    for k in range(13):                                         # the lorry park's bays
        x = 664 + k * 4.6
        m.quad('plain', (x - 0.07, -548, QUAY + 0.06), (x + 0.07, -548, QUAY + 0.06), (x + 0.07, -531, QUAY + 0.06), (x - 0.07, -531, QUAY + 0.06), colour='#e3dfd2', role=NOCOL)
    flat = lambda x, y: plan.height(x, y) + 0.17
    fence(m, [(661.5, -529.5), (721.5, -529.5)], flat, 2.2, barbed=False)
    yard_wall(m, [(586, -431.2), (594.5, -431.2)], 2.6, [box(586.6, -433, 593.9, -430)])
    yard_wall(m, [(606, -569.3), (613, -569.3)], 2.6, [box(606.5, -571, 612.5, -568)])
    bed(world, m, 684, -585.4, 695, -583.6, 7)
    bed(world, m, 705, -585.4, 716, -583.6, 8)
    bed(world, m, 722, -582, 724, -562, 9)
    s.ground('wo_lorry_park', m)
    for k in (0, 1, 3, 4, 7, 9, 12, 13, 17, 20, 22):            # the port office's own car park
        world.prop(f'wo_car{k % 6}', 665.5 + 3 * k, -553.5, QUAY, 90 + 180 * (k % 2))
    put([('lorry_tideway', 666.3, -540, 0), ('lorry_white', 670.9, -540.4, 0), ('hauler_red', 680.1, -540, 180), ('lorry_tideway', 689.3, -540, 0),
         ('hauler_blue', 693.9, -539.5, 0), ('lorry_white', 707.7, -540, 180), ('lorry_white', 780, -547.5, 0), ('lorry_tideway', 822, -547.5, 0), ('hauler_blue', 841, -547.5, 0),
         ('cabin_white', 727, -545, 90), ('cabin_blue', 731, -545, 90), ('car0', 737, -548, 90), ('van', 737, -542, 88)], QUAY)
    # the back lane between Quay Road's works and the courier: skips, pallets, dark corners
    put([('dumpster', 562, -567, 0), ('pallets', 570, -566.5, 5), ('crates', 580, -567, 0), ('dumpster', 600, -567, 0), ('drum_rust', 605, -567.4, 0), ('open_brown', 618, -563, 180),
         ('box40_red', 634, -551, 0), ('open_blue', 616, -551, 0), ('wreck_van', 595, -555, 12), ('tyres', 588, -567, 0), ('tote', 641, -567, 0), ('van', 575, -553, 84)], None)
    put([('dumpster', 556, -449, 0), ('crates', 590, -449, 10), ('pallets', 596, -447, 0), ('car3', 600, -452, 5), ('drum_blue', 622, -448, 0), ('tote', 628, -448.4, 0),
         ('cable_drum', 640, -449, 20), ('wreck_saloon', 652, -452, 80), ('box20_orange', 586, -453.5, 90)], None)
    world.markers['port.backlane'] = (606, -559, plan.height(606, -559) + 0.25, 270)
    r = np.random.default_rng(18)
    names = [f'wo_box40_{k}' for k in PAINT]
    for i, x in enumerate((850, 864.5, 878.5)):                 # the overflow stack runs on to the fence
        for j, y in enumerate((-580, -577.4, -570.5)):
            if (i + j) % 4 != 3 and x < 876:
                for level in range(int(r.integers(1, 4))):
                    world.prop(names[r.integers(len(names))], x, y, QUAY + level * 2.61, 180 * r.integers(2))

    # Container Road's side: planted strips and gum trees before the halls; the loading courts in asphalt
    m = Mesh()
    for k, (x0, x1) in enumerate(((664, 690), (694, 728), (790, 818), (846, 880))):
        bed(world, m, x0, -433.4, x1, -431.6, 30 + k, every=2.0)
        for x in np.arange(x0 + 3, x1 - 1, 9.0):
            world.prop('gum_tree', x, -432.5, plan.height(x, -432.5) + YARD, x * 37, 0.8 + (x * 7 % 5) * 0.05)
    for x, y in ((676, -584.5), (690, -584.5), (710, -584.5), (723, -578), (723, -566), (557, -584.5), (655, -431), (539.5, -480), (539.5, -500)):
        world.prop('fan_palm', x, y, plan.height(x, y) + YARD, x * 31, 0.85)
    apron(m, box(661, -531, 738, -487), '#8d8a86', 12, lift=0.02)
    apron(m, box(822, -531, 882, -481), '#8d8a86', 12, lift=0.02)
    for x0, x1, y, key in ((664, 735, -508, 'n5'), (826, 878, -509, 'n6')):     # the courts: turning circles, box stores, stop lines
        for points in ([(x0, y - 18), (x0 + 12, y - 12), (x0 + 16, y + 4), (x0 + 13, y + 20)], [(x1, y - 17), (x1 - 16, y - 13), (x1 - 24, y + 2), (x1 - 23, y + 20)],
                       [(x0 + 4, y - 2), (x0 + 22, y - 9), (x1 - 20, y - 9), (x1 - 4, y - 1)]):
            streaks_on(m, points, YARD + 0.075, '#1f1d1b', 0.6, 2.1, 0.9)
        for a in np.arange(x0 + 2, x1 - 2, 6):
            ground_paint(m, a, y + 1.6, a + 3, y + 1.85, '#d9c06a', 0.1)
    bed(world, m, 672, -513, 690, -510.6, 41, every=2.0)        # a planted island with shade for the drivers
    bed(world, m, 706, -513, 724, -510.6, 42, every=2.0)
    for x in (675, 681, 687, 709, 715, 721):
        world.prop('gum_tree', x, -511.8, QUAY + 0.2, x * 41, 0.75 + (x % 3) * 0.08)
    for y in (-522, -516, -505):
        world.prop('wo_box20_orange' if y == -516 else 'wo_box20_grey', 734.6, y, QUAY, 90)
    s.ground('wo_freight_green', m)
    s.put('wo_pallet_shed', lean_to(28, 7, 5.0, 31, wall='#a9b9c4'), 800, -499, 0, foot=(28, 7), colour='#a59c94')
    for i, x in enumerate((764.5, 767.5, 770.5, 776.5, 779.5, 782.5)):   # pallets by the hundred, with paths between them
        for j, y in enumerate((-509, -506.5, -501, -498.5, -493, -490.5)):
            if (i * 2 + j) % 5:
                world.prop('wo_pallets', x, y, QUAY, (i * 5 + j * 3) % 9 - 4, 1.5 if (i + j) % 3 else 1.15)
    put([('timber', 792, -511, 0), ('timber', 799, -511.5, 4), ('cable_drum', 806, -510, 20), ('cable_drum', 809, -511, 70), ('van', 789, -505.5, 90), ('dumpster', 817, -500, 90)], QUAY)

    s = Site(world, 'Port/Bayside Ready-Mix')
    s.put('wo_mix_silos', silos(3, 2.1, 9.5, ['#e6e2d8', '#dfe3e2', '#e6dcc6'], 'readymix'), 578, -384, 0, foot=(14, 4.4), colour='#d8d4c8')
    s.put('wo_mix_bins', bunkers(5), 556, -400.5, 0, foot=(30, 7), colour='#c9b28c')
    m = Mesh()
    a, b = (560, -391, plan.height(560, -391) + 1.2), (573.5, -384.5, plan.height(573, -384) + 9.4)
    beam_lattice(m, a, b, 1.1, '#d9b45a', 2.6)                  # belt from the bins to the mixer
    m.quad('plain', (a[0] - 0.3, a[1] + 0.5, a[2] + 0.6), (a[0] + 0.3, a[1] - 0.5, a[2] + 0.6), (b[0] + 0.3, b[1] - 0.5, b[2] + 0.6), (b[0] - 0.3, b[1] + 0.5, b[2] + 0.6),
           colour='#2c2a28', role=NOCOL)
    yard_wall(m, [(537, -376), (537, -396)], 1.2, mat='wo_concrete', colour='#d6cfbf')
    apron(m, box(548, -380, 632, -366), cell=12)
    s.ground('wo_mix_belt', m)
    terrace(s, 'wo_mix_garage', 0, [(608, -392, 30, 12, 'RRRWD', dict(seed=60, h=6.4, mat='wo_sheet'))], colour='#8fa3a8')
    s = Site(world, 'Port/Tank farm and rails')
    s.put('wo_port_switchyard', substation(), 757, -390, 0, foot=(13, 9), colour='#a9b0a4')
    s.put('wo_rail_shelter', lean_to(30, 7, 5.6, 5, back=False), 668, -303, 0, foot=(30, 7), colour='#a59c94')
    m = Mesh()
    apron(m, box(536, -345, 772, -336), cell=12)
    s.ground('wo_goods_road', m)
    m = Mesh()                                                  # gravel, sand and precast kerbs stand on the mixing yard
    for x, y, r_, h, c in ((595, -401.5, 4.2, 2.6, '#d9c49a'), (603.5, -402.5, 3.4, 2.0, '#b9b4aa'), (545, -384, 3.6, 2.2, '#c9b28c')):
        z = plan.height(x, y) + YARD
        a = np.linspace(0, math.tau, 12)
        rim = [(x + r_ * (1 + 0.12 * math.sin(3 * q + x)) * math.cos(q), y + r_ * (1 + 0.12 * math.sin(3 * q + x)) * math.sin(q), z - 0.1) for q in a[:-1]]
        for k in range(11):
            m.tris('plain', [rim[k], rim[(k + 1) % 11], (x + 0.3, y - 0.2, z + h)], np.zeros((3, 2)), tuple(rgb(c) * (0.82 + 0.1 * (k % 3))))
    for k in range(4):
        m.box('wo_concrete', (617.5, -402.5 + k * 1.5, plan.height(617, -400) + YARD), (6, 1.0, 1.0 + 0.5 * (k % 2)), colour='#d6cfbf')
    s.ground('wo_mix_heaps', m)
    for x, y in ((560, -408), (572, -408), (584, -408), (640, -407.5), (656, -407.5), (690, -407.5), (706, -407.5), (724, -407.5), (736, -407.5), (536, -370), (536, -352), (536, -318)):
        world.prop('gum_tree', x, y, plan.height(x, y) + YARD, x * 37, 0.85)
    put([('lorry_white', 590, -371, 90), ('pallets', 628, -388, 0), ('pallets', 628, -390, 6), ('tote', 625, -399, 0), ('lorry_tideway', 566, -340, 90), ('hauler_red', 650, -341, 270), ('cabin_white', 640, -328, 180), ('cabin_blue', 648, -328, 180), ('cable_drum', 700, -330, 0),
         ('cable_drum', 703, -329, 40), ('cable_drum', 701, -326.6, 80), ('timber', 712, -326, 4), ('timber', 712, -322, 0), ('timber', 720, -325, 90), ('tote', 740, -330, 0),
         ('van', 600, -338, 88), ('dumpster', 640, -312, 90), ('pallets', 560, -334, 0), ('pallets', 562, -333.6, 8), ('crates', 584, -334, 0)])


# --- Eastworks ----------------------------------------------------------------------------


def brick_piers(m, a, b, z0, z1, count, colour='#ffffff', out=0.28, wide=0.7):
    """Flat piers dividing a brick front."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = (b - a) / np.linalg.norm(b - a)
    o = np.array([d[1], -d[0]])
    turn = math.degrees(math.atan2(d[1], d[0]))
    for k in range(count + 1):
        p = a + (b - a) * k / count + o * out / 2
        m.box('wo_brick', (*p, z0), (wide, out, z1 - z0), turn, colour, NOCOL, faces='swet', grade=(0.7, 1.0))


def cornice(m, w, d, z, colour='#d9cfbd', out=0.35, high=0.45):
    for k, (o, h) in enumerate(((out * 0.5, high * 0.5), (out, high * 0.5))):
        m.box('wo_concrete', (0, 0, z + k * high * 0.5), (w + 2 * o, d + 2 * o, h), colour=colour, role=NOCOL)


def mill():
    """Whitlock Mill: a brick weaving shed under nine saw teeth, its front to the west road."""
    m = Mesh()
    w, d, h, teeth = 78, 50, 7.2, 9
    front = even(w, 11, 4.2, 1.5, 5.6, ['sash', 'sash_dirty', 'sash', 'sash_lit'], margin=1.0)
    front[5] = (w / 2 - 2.2, w / 2 + 2.2, 0, 4.6, 'roll_rust')
    ends = even(d, 7, 4.2, 1.5, 5.6, ['sash_dirty', 'sash', 'sash'], margin=1.0)
    west = list(ends)
    west[3] = (d / 2 - 1.6, d / 2 + 1.6, 0, 3.6, 'door_glass')
    shell(m, 'wo_brick', w, d, -3.0, h, {'s': front, 'n': even(w, 11, 4.2, 1.5, 5.6, ['sash_dirty', 'sash'], margin=1.0), 'e': ends, 'w': west},
          colour='#f4ece4', sill='#d8cfc0', depth=0.35)
    x, y = w / 2, d / 2
    brick_piers(m, (-x, -y), (x, -y), -2, h - 0.4, 11)
    brick_piers(m, (-x, y), (-x, -y), -2, h - 0.4, 7)
    brick_piers(m, (x, -y), (x, y), -2, h - 0.4, 7)
    cornice(m, w, d, h - 0.35)
    step = w / teeth
    for k in range(teeth):                                      # glass to the west, slope to the east
        a, b = -x + k * step, -x + (k + 1) * step
        z = h + 0.1
        top = z + 4.0
        n = 10
        for j in range(n):
            y0, y1 = y - j * d / n, y - (j + 1) * d / n
            m.quad('wo_openings', (a, y0, z + 0.5), (a, y1, z + 0.5), (a + 0.35, y1, top - 0.2), (a + 0.35, y0, top - 0.2),
                   cut_uv(OPEN, ('sash', 'sash_dirty', 'sash', 'sash', 'sash_lit')[(j * 3 + k * 2) % 5]))
        m.box('wo_concrete', (a + 0.1, 0, z), (0.5, d, 0.5), colour='#cfc6b6', role=NOCOL, faces='nswt')
        roof_sheet(m, (b, -y, z), (b, y, z), (a + 0.35, y, top), (a + 0.35, -y, top), '#c2a592' if k % 3 else '#b3aaa2')
        for s in (-1, 1):
            tri = [(a, s * y, h), (b, s * y, h), (a + 0.35, s * y, top)]
            m.tris('wo_brick', tri if s < 0 else tri[::-1], [(p[0] / 6.72, -p[2] / 6.0) for p in (tri if s < 0 else tri[::-1])], '#e8dcd2')
    sign(m, 'mill', (-x - 0.3, 9.5), (-x - 0.3, -9.5), h - 0.2 + 0.5, height=2.6)
    for v in (-8.2, 0, 8.2):
        bar(m, (-x + 0.3, v, h), (-x - 0.25, v, h + 2.8), 0.15, '#55585a')
    core(m, w, d, -2, h)
    return m


def chimney(m, x, y, h, r, mat='wo_brick', colour='#f0e6dc', bands=True, z=-1.0):
    m.box('wo_brick' if mat == 'wo_brick' else 'wo_concrete', (x, y, z), (r * 2.8, r * 2.8, 5 - z), colour=colour, grade=(0.6, 1.0))
    parts = 5
    for k in range(parts):
        r0, r1 = r * (1 - 0.4 * k / parts), r * (1 - 0.4 * (k + 1) / parts)
        drum(m, mat, x, y, 5 + (h - 5) * k / parts, 5 + (h - 5) * (k + 1) / parts, r0, 14, colour, NOCOL, roof=None, r1=r1, dirt=False)
    if bands:
        for z0, k in ((h - 1.4, 1.22), (h - 4.0, 1.12)):
            drum(m, 'wo_concrete', x, y, z0, z0 + 0.7, r * 0.6 * k, 14, '#cfc4b4', NOCOL, roof='#8a8076', dirt=False)
    drum(m, 'plain', x, y, h - 0.02, h, r * 0.52, 14, '#1a1716', NOCOL, roof='#0e0d0c')
    m.box('plain', (x, y, 0), (r * 1.6, r * 1.6, h), role=COL)
    bar(m, (x + r * 1.02, y, 5), (x + r * 0.64, y, h), 0.3, '#6f6a64', sides=3)


def brewery():
    """Drydock Brewing: a four-storey brick brewhouse, copper kettles behind tall glass, steel tanks and a stack."""
    m = Mesh()
    w, d = 38, 24
    for k in range(4):
        z = 0.6 + k * 4.4 if k else 0.0
        top = 0.6 + (k + 1) * 4.4
        row = even(w, 7, 3.4, z + (1.3 if k else 1.7), top - 0.8, ['sash', 'sash_lit', 'sash', 'sash_dirty', 'sash'], margin=0.8)
        side = even(d, 4, 3.4, z + (1.3 if k else 1.7), top - 0.8, ['sash', 'sash', 'sash_lit'], margin=0.8)
        south, west = list(row), list(side)
        if k == 0:
            south[3] = (w / 2 - 1.5, w / 2 + 1.5, 0, 3.4, 'door_glass')
            south[5] = (south[5][0], south[5][1], 0, 4.0, 'roll')
        shell(m, 'wo_brick', w, d, z if k else -3, top, {'s': south, 'n': row, 'w': west, 'e': side}, colour='#efe2d6', sill='#d9cfbf',
              whole=(-3, 18.2), depth=0.35)
        m.box('wo_concrete', (0, 0, top - 0.25), (w + 0.3, d + 0.3, 0.25), colour='#cfc4b2', role=NOCOL)
    x, y = w / 2, d / 2
    brick_piers(m, (-x, -y), (x, -y), -2, 18.4, 7)
    brick_piers(m, (-x, y), (-x, -y), -2, 18.4, 4)
    shell(m, 'wo_brick', w, d, 18.2, 19.6, colour='#e6d6c8', dirt=0)
    cornice(m, w, d, 19.0, '#d9cfbd', 0.5, 0.7)
    m.box('wo_concrete', (0, 0, 18.3), (w, d, 0.12), colour='#8d877c')
    for v in (-10, 4):                                          # roof: vents, a tower with the name up in lights
        m.box('wo_steel', (v, 5, 18.4), (3.4, 2.4, 1.9), colour='#c4c6c0', role=NOCOL)
    shell(m, 'wo_brick', 9, 9, 18.2, 25, {q: even(9, 2, 2.6, 20.6, 23.8, ['sash_dirty']) for q in 'senw'}, at=(-x + 5.5, -y + 5.5), colour='#e6d6c8', dirt=0)
    m.box('wo_concrete', (-x + 5.5, -y + 5.5, 25), (10, 10, 0.5), colour='#cfc4b2')
    for a in (-3.8, 3.8):
        for b in (-3.8, 3.8):
            bar(m, (-x + 5.5 + a, -y + 5.5 + b, 25.4), (-x + 5.5 + a, -y + 5.5 + b, 32), 0.25, '#4a4d4e')
    for p, q in (((-x + 1.4, -y + 9.6), (-x + 1.4, -y + 1.4)), ((-x + 1.4, -y + 1.4), (-x + 9.6, -y + 1.4)), ((-x + 9.6, -y + 1.4), (-x + 9.6, -y + 9.6))):
        letters(m, 'DRYDOCK', p, q, 28.6, '#f3d9a0', out=0.1)
        for zz in (28.3, 30.3):
            bar(m, (*p, zz), (*q, zz), 0.14, '#4a4d4e')
    sign(m, 'brewery', (-5.2, -y - 0.3), (5.2, -y - 0.3), 4.35, height=1.5)
    core(m, w, d, -2, 18)
    # tanks on the east side, tied with pipes and walkways
    for k in range(4):
        cx, cy = x + 5 + (k % 2) * 7.6, -7 + (k // 2) * 8.4
        for a in (45, 135, 225, 315):
            q = np.array((math.cos(math.radians(a)), math.sin(math.radians(a)))) * 2.6
            bar(m, (cx + q[0], cy + q[1], -2.5), (cx + q[0], cy + q[1], 4.2), 0.32, '#9aa0a0')
        drum(m, 'wo_steel', cx, cy, 1.8, 4.2, 0.5, 14, '#dfe3e2', NOCOL, roof=None, r1=3.3)
        drum(m, 'wo_steel', cx, cy, 4.2, 20.5, 3.3, 18, '#eef0ee', roof='#d7dad8', dome=1.5, dirt=False)
        for z in (8, 12.2, 16.4, 20.3):
            drum(m, 'plain', cx, cy, z, z + 0.16, 3.38, 18, '#a7adad', NOCOL, roof=None, dirt=False)
        m.tube('wo_steel', [(cx, cy, 21.9), (cx, cy, 22.8), (x - 1, cy * 0.4, 22.8), (x - 1, cy * 0.4, 18.3)], 0.22, 7, '#c9b48c')
    m.box('plain', (x + 8.8, -2.8, -2), (14, 15, 23), role=COL)
    m.box('wo_steel', (x + 8.8, -2.8, 21.0), (1.4, 16, 0.12), colour='#8f9594', role=NOCOL)
    for v in (-0.7, 0.7):
        strip(m, 'rail', (x + 8.8 + v, -10.8, 21.1), (x + 8.8 + v, 5.2, 21.1), 1.05)
    chimney(m, x - 5, y + 5, 46, 2.1)
    return m


def foundry():
    """Anvil & Sons: a tall dark hall with a glowing mouth, a furnace house and two steel stacks."""
    m = Mesh()
    w, d, h = 58, 30, 15
    front = [(6, 13, 0, 7.5, 'roll_rust'), (20, 27, 0, 7.5, 'dark'), (33.5, 34.7, 0, 2.3, 'door'), *even(w, 9, 4.6, 9.2, 12.6, ['sash_dirty', 'sash', 'sash_lit'])]
    side = even(d, 4, 4.6, 9.2, 12.6, ['sash_dirty', 'sash'])
    shed(m, w, d, h, 4, '#bfa596', '#a99c92', {'s': front, 'n': even(w, 9, 4.6, 9.2, 12.6, ['sash_dirty']), 'e': side, 'w': side}, plinth=1.8,
         sink=-3, trim='#a58c7e')
    m.quad('plain', (-8.6, -14.66, 0.1), (-2.4, -14.66, 0.1), (-2.9, -14.66, 3.4), (-8.1, -14.66, 3.4), colour='#f0883c', role=NOCOL)
    m.quad('plain', (-7.6, -14.63, 0.1), (-3.4, -14.63, 0.1), (-4.2, -14.63, 2.1), (-6.8, -14.63, 2.1), colour='#ffd98a', role=NOCOL)
    shed(m, w - 6, 7, h + 5.2, 1.4, '#c9b2a2', '#a99c92', {q: even(w - 6, 10, 4.0, h + 3.0, h + 4.7, ['louvre']) for q in 'sn'}, plinth=0, sink=h + 1)
    tower = Mesh()                                              # furnace house with its bleeder pipes
    shed(tower, 13, 13, 25, 3, '#b39a8c', '#99887c', {q: even(13, 3, 2.6, 18, 21, ['louvre', 'sash_dirty']) for q in 'senw'}, plinth=2, sink=-3)
    m.add(tower, (w / 2 - 6, d / 2 + 5, 0))
    for k, (x, y, r_, hh) in enumerate(((w / 2 - 15.5, d / 2 + 5, 1.5, 52), (w / 2 - 20.5, d / 2 + 5, 1.5, 47))):
        drum(m, 'wo_steel', x, y, -2, 4, r_ * 1.5, 14, '#a58f82', roof='#6b5d54')
        for j in range(4):
            drum(m, 'wo_steel', x, y, 4 + (hh - 4) * j / 4, 4 + (hh - 4) * (j + 1) / 4, r_, 12, ('#cbb5a6', '#d9a08a', '#efe9dd', '#d9a08a')[j], NOCOL, roof=None, dirt=False)
        drum(m, 'plain', x, y, hh - 0.6, hh, r_ + 0.15, 12, '#4a4440', NOCOL, roof='#151312', dirt=False)
        for z in (20, hh - 8):
            drum(m, 'plain', x, y, z, z + 0.15, r_ + 1.0, 12, '#6b6660', NOCOL, roof='#6b6660', dirt=False)
            rails_round(m, x, y, z + 0.15, r_ + 0.95, 8)
        m.box('plain', (x, y, 0), (r_ * 2, r_ * 2, hh), role=COL)
    m.tube('wo_steel', [(w / 2 - 6, d / 2 + 5, 27), (w / 2 - 6, d / 2 + 5, 33), (w / 2 - 15.5, d / 2 + 5, 24), (w / 2 - 20.5, d / 2 + 5, 24)], 0.9, 9, '#b9a496')
    beam_lattice(m, (-w / 2 - 1, d / 2 - 4, 13), (w / 2 - 13, d / 2 + 4.5, 24), 2.0, '#b08a72', 3)       # conveyor
    m.quad('wo_sheet', (-w / 2 - 1, d / 2 - 5, 14.1), (w / 2 - 13, d / 2 + 3.5, 25.1), (w / 2 - 13, d / 2 + 5.5, 25.1), (-w / 2 - 1, d / 2 - 3, 14.1), colour='#a99c92', role=NOCOL)
    sign(m, 'steel', (7, -d / 2), (19, -d / 2), 4.4, height=3.0)
    return m


def lofts():
    """Boilerhouse Studios: an old brick store turned into flats and rooms to rent, fire escapes to the street."""
    m = Mesh()
    w, d, floors = 78, 19, 5
    x, y = w / 2, d / 2
    for k in range(floors):
        z, top = (k * 3.9 + 0.7 if k else -3.0), (k + 1) * 3.9 + 0.7
        low = k * 3.9 + (1.6 if k else 1.2)
        row = even(w, 13, 3.6, low, top - 0.7, ['sash', 'sash_lit', 'sash', 'sash', 'sash_dirty', 'sash', 'sash'], margin=0.6)
        end = even(d, 3, 3.6, low, top - 0.7, ['sash', 'sash_lit'], margin=0.6)
        south = list(row)
        if k == 0:
            for j in (2, 6, 10):
                south[j] = (south[j][0] + 0.4, south[j][1] - 0.4, 0, 3.4, 'door_glass')
            for j in (0, 1, 4, 5, 8, 9):
                south[j] = (south[j][0] - 0.3, south[j][1] + 0.3, 0.7, 3.6, 'shop')
        shell(m, 'wo_brick', w, d, z, top, {'s': south, 'n': row, 'e': end, 'w': end}, colour='#e9ddd0', sill='#d9cfbf', whole=(-3, 20.2), depth=0.35)
    m.box('wo_concrete', (0, 0, 4.35), (w + 0.4, d + 0.4, 0.3), colour='#cfc4b2', role=NOCOL)
    brick_piers(m, (-x, -y), (x, -y), -2, 20.2, 13)
    brick_piers(m, (x, y), (-x, y), -2, 20.2, 13)
    shell(m, 'wo_brick', w, d, 20.2, 21.4, colour='#dccbbd', dirt=0)
    cornice(m, w, d, 20.7, '#d9cfbd', 0.45, 0.7)
    m.box('wo_concrete', (0, 0, 20.2), (w, d, 0.12), colour='#8d877c')
    for a in (-24, 12):                                         # fire escapes
        for k in range(1, floors):
            z = k * 3.9 + 0.9
            m.box('wo_steel', (a, -y - 0.95, z), (6.4, 1.3, 0.08), colour='#5b5f60', role=NOCOL)
            strip(m, 'rail', (a - 3.2, -y - 1.6, z), (a + 3.2, -y - 1.6, z), 1.0, '#7d8182')
            for e in (-3.2, 3.2):
                strip(m, 'rail', (a + e, -y - 0.3, z), (a + e, -y - 1.6, z), 1.0, '#7d8182')
            if k < floors - 1:
                s = 1 if k % 2 else -1
                bar(m, (a - 2.2 * s, -y - 1.2, z), (a + 2.2 * s, -y - 1.2, z + 3.9), 0.4, '#5b5f60')
        bar(m, (a + 2.8, -y - 1.2, 2.6), (a + 2.8, -y - 1.2, 4.8), 0.3, '#5b5f60')
    for a in (-30, -8, 20):
        m.box('wo_steel', (a, 3, 20.3), (3, 2.2, 1.6), colour='#c4c6c0', role=NOCOL)
    # water tank on the roof
    for a in (-1.6, 1.6):
        for b in (-1.6, 1.6):
            bar(m, (33 + a, 2 + b, 20.2), (33 + a, 2 + b, 24), 0.25, '#5b5f60')
    drum(m, 'wo_wood', 33, 2, 24, 28.2, 2.4, 14, '#c9a27c', roof='#8a7a6a', dome=1.6)
    for a in (-32.5, -20.5, -8.5, 9.5, 21.0):                   # awnings over the shops
        m.quad('wo_steel', (a - 2.6, -y - 1.9, 3.4), (a + 2.6, -y - 1.9, 3.4), (a + 2.6, -y - 0.05, 4.2), (a - 2.6, -y - 0.05, 4.2),
               colour=('#a9604e', '#5f7f73', '#d0a95c')[int(a) % 3], role=NOCOL)
        m.wall('plain', (a - 2.6, -y - 1.9), (a + 2.6, -y - 1.9), 3.15, 3.4, colour='#e6ddc8', role=NOCOL)
    sign(m, 'lofts', (-5.5, -y - 0.3), (5.5, -y - 0.3), 4.55, height=1.5)
    core(m, w, d, -2, 20)
    return m


def strip_mall(levels):
    """Seven small shops under one arcade, each with its own colour and, as the
    street climbs, its own floor level."""
    m = Mesh()
    unit, d, h = 9.0, 14, 5.0
    shops = (('laundry', '#dfe9ea'), ('pawn', '#ead9a8'), ('noodle', '#e3b8a6'), ('liquor', '#bcd0bd'), ('tattoo', '#b9b2c4'), ('thrift', '#dccde2'), (None, '#ded6c6'))
    w = unit * len(shops)
    for k, ((key, colour), level) in enumerate(zip(shops, levels)):
        u = Mesh()
        half = unit / 2
        glass = 'boarded' if key is None else 'shop'
        front = [(0.7, 5.9, 0.5, 3.0, glass), (6.5, 8.0, 0, 2.7, 'door_glass')]
        if k % 2:
            front = [(unit - b, unit - a, z0, z1, c) for a, b, z0, z1, c in front]
        facade(u, 'pl_stucco', (-half, -d / 2), (half, -d / 2), -2, h, front, colour, depth=0.3, dirt=0.9)
        facade(u, 'pl_stucco', (half, d / 2), (-half, d / 2), -2, h, [(3, 4.1, 0, 2.2, 'door'), (5.4, 6.8, 2.2, 3.2, 'louvre')], '#d8cfbf', depth=0.15)
        for a, b in (((half, -d / 2), (half, d / 2)), ((-half, d / 2), (-half, -d / 2))):
            facade(u, 'pl_stucco', a, b, -2, h + 0.6, (), '#d8cfbf')
        high = h + (1.5 if k % 3 == 0 else 0.7)                 # parapets of different heights
        u.box('pl_stucco', (0, -d / 2 + 0.2, h), (unit, 0.5, high - h), colour=colour)
        u.box('wo_concrete', (0, -d / 2 + 0.2, high), (unit + 0.1, 0.7, 0.14), colour='#d9d2c2', role=NOCOL)
        if key:
            sign(u, key, (-3.6, -d / 2 - 0.05), (3.6, -d / 2 - 0.05), 3.75, height=1.2)
        else:
            sign(u, 'lease', (-1, -d / 2), (1, -d / 2), 3.7)
        u.box('wo_steel', (1.6, 2.5 - k % 3, h + 0.2), (2.2, 1.8, 1.2), colour='#c4c6c0', role=NOCOL)
        for e in ((-half + 0.2, half - 0.2) if k == len(shops) - 1 else (-half + 0.2,)):
            u.box('wo_steel', (e, -d / 2 - 2.9, -0.8), (0.3, 0.3, 4.0), colour='#e4dac6', grade=(0.6, 1.0))
        u.box('wo_concrete', (0, 0.2, h), (unit, d, 0.15), colour='#aaa59c')
        u.box('wo_steel', (0, -d / 2 - 1.6, 3.2), (unit, 3.4, 0.3), colour='#c49c8c', role=NOCOL)
        u.box('wo_concrete', (0, -d / 2 - 1.7, -1.6), (unit, 3.6, 1.72), colour='#dedbd4')
        core(u, unit, d, -2, h)
        m.add(u, (-w / 2 + unit * (k + 0.5), 0, level))
    e = w / 2                                                   # the end walls face two streets
    painted(m, (e, -d / 2 + 0.6), (e, d / 2 - 0.6), levels[-1] + 0.7, coast_mural(d - 1.2, 4.4, 1))
    painted(m, (-e, d / 2 - 0.6), (-e, -d / 2 + 0.6), levels[0] + 0.7, coast_mural(d - 1.2, 4.4, 2))
    return m


def diner():
    """Dottie's: a round-ended chrome diner, red bands, booths behind glass."""
    m = Mesh()
    w, d, h = 19, 8.4, 3.7
    r = d / 2
    n = 6
    a = np.linspace(-math.pi / 2, math.pi / 2, n + 1)
    east = [(w / 2 - r + r * math.cos(t), r * math.sin(t)) for t in a]
    west = [(-w / 2 + r - r * math.cos(t), -r * math.sin(t)) for t in a]
    outline = [(-w / 2 + r, -r)] + east + west
    ring = [p for k, p in enumerate(outline) if k == 0 or math.dist(p, outline[k - 1]) > 0.01]
    ring = ring[:-1] if math.dist(ring[0], ring[-1]) < 0.01 else ring
    for p, q in zip(ring, ring[1:] + ring[:1]):
        s = math.dist(p, q)
        if s > 5:
            holes = [(0.3, 4.1, 0.95, 2.75, 'diner'), (4.5, 6.1, 0, 2.75, 'door_glass'), (6.5, s - 0.3, 0.95, 2.75, 'diner')] if p[1] < 0 else \
                [(2, 3.1, 0, 2.2, 'door'), (5, 7, 1.6, 2.5, 'louvre')]
        else:
            holes = [(0.15, s - 0.15, 0.95, 2.75, 'strip')]
        facade(m, 'wo_steel', p, q, -1.5, h, holes, '#e9eceb', depth=0.16, dirt=0.5)
        for z, hh, colour in ((0.55, 0.22, '#c8574a'), (2.95, 0.3, '#c8574a'), (3.45, 0.12, '#f2f2ee'), (0.35, 0.08, '#8f9696')):
            o = np.array((q[1] - p[1], p[0] - q[0])) / s * 0.05
            if s > 5 and z < 2 and p[1] < 0:
                e = (np.array(q) - p) / s
                for u0, u1 in ((0, 4.4), (6.2, s)):
                    m.wall('plain', np.array(p) + e * u0 + o, np.array(p) + e * u1 + o, z, z + hh, colour=colour, role=NOCOL)
            else:
                m.wall('plain', np.array(p) + o, np.array(q) + o, z, z + hh, colour=colour, role=NOCOL)
    shape = Polygon(ring)
    m.prism('wo_steel', shape.buffer(0.45), h, h + 0.3, 'wo_steel', '#f0f0ec', '#c9c9c2')
    m.prism('wo_steel', shape.buffer(-0.8), h + 0.3, h + 0.9, 'wo_steel', '#d98d80', '#c9c9c2', role=NOCOL)
    m.box('wo_concrete', (-w / 2 + r + 5.3, -r - 0.8, -1.2), (2.4, 1.7, 1.3), colour='#d6d2c8')
    sign(m, 'diner', (-4.4, -r + 0.6), (4.4, -r + 0.6), h + 0.35)
    m.box('wo_steel', (4.5, 1.2, h + 0.9), (2.2, 1.6, 1.0), colour='#c4c6c0', role=NOCOL)
    core(m, w - 3, d, -1, h, inset=0.2)
    return m


def pylon(key, colour, w=6.0, high=9.0):
    """A tall roadside sign, both sides painted."""
    m = Mesh()
    h = w * sign_cells()[key][3] / sign_cells()[key][2]
    for x in (-w * 0.28, w * 0.28):
        m.box('wo_steel', (x, 0, -0.8), (0.35, 0.35, high + 0.8), colour=colour, grade=(0.6, 1.0))
    m.box('wo_steel', (0, 0, high - 0.15), (w + 0.3, 0.5, h + 0.3), colour=colour, role=NOCOL)
    sign(m, key, (-w / 2, -0.2), (w / 2, -0.2), high, out=0.1)
    sign(m, key, (w / 2, 0.2), (-w / 2, 0.2), high, out=0.1)
    m.box('wo_steel', (0, 0, high + h + 0.15), (w * 0.4, 0.4, 0.5), colour='#e6bd6a', role=NOCOL)
    return m


def workshops(w, units, wall, names, mat='wo_brick'):
    """A row of garages with roller doors, some open a hand's breadth."""
    m = Mesh()
    d, h = 15, 5.6
    step = w / units
    front = []
    for k in range(units):
        x = step * k
        front += [(x + 0.8, x + 5.2, 0, 4.0, 'roll' if k % 3 else 'roll_rust', ('#d9b0a0', '#a9bfcc', '#c9ccb4', '#e6d2a0')[k % 4])]
        if step > 8:
            front += [(x + 6.0, x + 7.1, 0, 2.2, 'door'), (x + 7.5, x + step - 0.5, 1.2, 2.4, 'office')]
    side = [(3, 6, 2.2, 3.9, 'sash_dirty'), (9, 12, 2.2, 3.9, 'sash')]
    shell(m, mat, w, d, -3, h, {'s': front, 'n': even(w, units, 3, 2.4, 4.0, ['sash_dirty', 'sash']), 'e': side, 'w': side}, colour=wall, sill='#cfc6b6', depth=0.3)
    m.box('wo_sheet', (0, 0, h), (w, d, 0.1), colour='#b0a69c')
    shell(m, mat, w, d, h, h + 0.8, colour=wall, dirt=0)
    cornice(m, w, d, h + 0.6, '#cfc6b6', 0.2, 0.3)
    for k in range(units + 1):
        m.box(mat, (-w / 2 + k * step, -d / 2 - 0.12, -2), (0.5, 0.3, h + 2.6), colour=wall, role=NOCOL, faces='swet', grade=(0.7, 1.0))
    for k, key in enumerate(names):
        if key:
            x = -w / 2 + step * (k + 0.5)
            sign(m, key, (x - 2.2, -d / 2), (x + 2.2, -d / 2), 4.35, height=1.05)
    for k in range(units):
        m.tube('wo_steel', [(-w / 2 + step * (k + 0.7), 2, h), (-w / 2 + step * (k + 0.7), 2, h + 1.9)], 0.22, 7, '#b0a69c')
    core(m, w, d, -2, h)
    return m


def storage_row(w, d=7.0, h=3.0):
    """Self-storage: a low row of numbered orange doors on both long sides."""
    m = Mesh()
    n = int(w // 3.4)
    doors = even(w, n, 2.7, 0, 2.35, ['storage'], margin=0.4, tints=['#f0b98c', '#f0b98c', '#efb184'])
    shell(m, 'wo_concrete', w, d, -1.5, h, {'s': doors, 'n': doors}, colour='#f2ebdc', depth=0.16, dirt=0.9)
    for s in (-1, 1):
        m.quad('wo_sheet', *((x * s, y * s, z) for x, y, z in ((-w / 2 - 0.3, -d / 2 - 0.5, h), (w / 2 + 0.3, -d / 2 - 0.5, h), (w / 2 + 0.3, 0, h + 0.8), (-w / 2 - 0.3, 0, h + 0.8))), colour='#d9d6cc')
        m.wall('plain', (-s * (w / 2 + 0.3), -s * (d / 2 + 0.5)), (s * (w / 2 + 0.3), -s * (d / 2 + 0.5)), h - 0.2, h + 0.02, colour='#e39a5c', role=NOCOL)
    core(m, w, d, -1, h)
    return m


def storage_office():
    m = Mesh()
    shell(m, 'pl_stucco', 9, 7, -1.5, 3.6, {'s': [(0.6, 1.8, 0, 2.5, 'door_glass'), (2.4, 8.2, 0.8, 2.6, 'shop')], 'w': [(1, 5, 0.9, 2.5, 'office')], 'e': [(2, 5, 0.9, 2.5, 'office')]},
          colour='#f0b98c', depth=0.2)
    m.box('wo_steel', (0, 0, 3.6), (10, 8, 0.3), colour='#f2efe6')
    sign(m, 'storage', (-4, -3.5), (4, -3.5), 3.95, height=1.4)
    core(m, 9, 7, -1, 3.6)
    return m


def picnic_table():
    m = Mesh()
    m.box('wo_wood', (0, 0, 0.72), (1.9, 0.8, 0.06), colour='#d9a878', role=NOCOL)
    for y in (-0.68, 0.68):
        m.box('wo_wood', (0, y, 0.42), (1.9, 0.28, 0.05), colour='#c99868', role=NOCOL)
    for x in (-0.7, 0.7):
        for s in (-1, 1):
            bar(m, (x, s * 0.75, 0), (x, s * 0.2, 0.72), 0.08, '#8b6a48', 'wo_wood')
    m.box('plain', (0, 0, 0), (1.9, 1.5, 0.72), role=COL)
    return m


def parasol(colour):
    m = picnic_table()
    m.tube('plain', [(0, 0, 0.7), (0, 0, 2.5)], 0.035, 5, '#d9d6cc', caps=False)
    a = np.linspace(0, math.tau, 9)
    for k in range(8):
        m.tris('plain', [(1.5 * math.cos(a[k]), 1.5 * math.sin(a[k]), 2.15), (1.5 * math.cos(a[k + 1]), 1.5 * math.sin(a[k + 1]), 2.15), (0, 0, 2.65)],
               np.zeros((3, 2)), colour if k % 2 else '#efe8d8', NOCOL)
    return m


def string_lights(m, points, colour='#ffe6a8'):
    """Bulbs on a sagging wire between posts."""
    for a, b in zip(points, points[1:]):
        t = np.linspace(0, 1, 9)
        p = np.array(a) * (1 - t[:, None]) + np.array(b) * t[:, None]
        p[:, 2] -= 0.7 * np.sin(t * math.pi)
        for q, w in zip(p, p[1:]):
            bar(m, q, w, 0.025, '#2a2a2a', 'plain', sides=3)
        for q in p[1:-1]:
            m.box('plain', (q[0], q[1], q[2] - 0.16), (0.12, 0.12, 0.15), colour=colour, role=NOCOL, faces='nsewb')


def bays(m, x0, y0, count, step, length, turn=0, colour='#e3dfd2'):
    """Painted parking bays: `count` + 1 lines from (x0, y0), along local x."""
    r_ = rot2(turn)
    for k in range(count + 1):
        c = np.array((x0, y0)) + r_ @ (k * step, length / 2)
        u, v = r_ @ (0.06, 0), r_ @ (0, length / 2)
        q = [c - u - v, c + u - v, c + u + v, c - u + v]
        m.quad('plain', *[(*p, plan.height(*p) + YARD + 0.03) for p in q], colour=colour, role=NOCOL)


def park(world, x0, y0, count, step, length, turn, seed, full=0.45):
    """Cars in the bays that `bays` painted with the same numbers."""
    r = np.random.default_rng(seed)
    for k in range(count):
        if r.random() < full:
            x, y = np.array((x0, y0)) + rot2(turn) @ ((k + 0.5) * step, length / 2 + r.normal(0, 0.15))
            kinds = ('wo_car0', 'wo_car1', 'wo_car2', 'wo_car3', 'wo_car5', 'wo_car1', 'wo_car2', 'wo_car4', 'hatchback_red', 'pickup_grey', 'suv_sand', 'sedan_silver')
            world.prop(kinds[r.integers(len(kinds))], x, y, plan.height(x, y) + YARD, turn + (90 if r.random() < 0.6 else 270) + r.normal(0, 1.5))


def floods(world, group, spots, colour='#ffd9a0'):
    """Lamps on posts for the dark hours: (x, y, height of the lamp). The light belongs to
    the post: the engine lays its pool on the ground at the foot of the lit object."""
    for x, y, high in spots:
        z = plan.height(x, y) + YARD
        name = f'wo_flood_post{round(high * 10)}'
        if name not in world.models:
            world.model(name, Mesh().tube('plain', [(0, 0, -0.4), (0, 0, high)], [0.09, 0.06], 5, '#6f7374', caps=False).box(
                'wo_concrete', (0, 0, -0.3), (0.5, 0.5, 0.75), colour='#d0ccc0').box('plain', (0, 0, high), (0.9, 0.36, 0.14), colour='#fff6dc', role=NOCOL))
        world.place(name, (x, y, z), x * 7 % 90, group, light=lamp(colour, 1.4, 12, (0, 0, high - 0.9)))


def bed(world, m, x0, y0, x1, y1, seed, every=1.5):
    """A kerbed strip of dry shrubs that breaks up a car park."""
    r = np.random.default_rng(seed)
    long = max(x1 - x0, y1 - y0)
    n = max(1, round(long / 8))
    along = x1 - x0 > y1 - y0
    for k in range(n):
        a, b = k / n, (k + 1) / n
        q = box(x0 + (x1 - x0) * a, y0, x0 + (x1 - x0) * b, y1) if along else box(x0, y0 + (y1 - y0) * a, x1, y0 + (y1 - y0) * b)
        c = q.centroid
        w, d = q.bounds[2] - q.bounds[0], q.bounds[3] - q.bounds[1]
        z = plan.height(c.x, c.y) + YARD
        m.box('wo_concrete', (c.x, c.y, z - 0.6), (w, d, 0.82), colour='#d8d4c8')
        m.box('wo_dirt', (c.x, c.y, z), (w - 0.3, d - 0.3, 0.245), colour='#a98f6c', role=NOCOL, faces='t')
        for u in np.arange(every / 2, long / n, every):
            x, y = (q.bounds[0] + u, c.y) if along else (c.x, q.bounds[1] + u)
            world.prop(('wo_scrub0', 'wo_scrub1', 'wo_weeds0', 'wo_scrub0')[r.integers(4)], x + r.normal(0, 0.15), y + r.normal(0, 0.15), z + 0.2, 360 * r.random(), 0.55 + 0.35 * r.random())


def weeds(world, points, every, seed, lift=YARD):
    """Dry weeds in the cracks along a fence or a wall."""
    r = np.random.default_rng(seed)
    line = LineString(points)
    for t in np.arange(0, line.length, every):
        p = line.interpolate(t + r.random() * every)
        x, y = p.x + r.normal(0, 0.35), p.y + r.normal(0, 0.35)
        world.prop(f'wo_weeds{r.integers(2)}', x, y, plan.height(x, y) + lift, r.random() * 360, 0.6 + 0.7 * r.random())


def scatter(world, names, area, count, seed, avoid=None, turn=360, scale=(0.8, 1.25), lift=0.15):
    """Props at random in a shape, seeded; avoid: a shape to keep clear."""
    r = np.random.default_rng(seed)
    x0, y0, x1, y1 = area.bounds
    room = area if avoid is None else area.difference(avoid)
    shapely.prepare(room)
    p = np.column_stack([x0 + (x1 - x0) * r.random(count * 8), y0 + (y1 - y0) * r.random(count * 8)])
    p = p[shapely.contains(room, shapely.points(p))][:count]
    z = plan.height(p[:, 0], p[:, 1]) + lift
    for (x, y), h in zip(p, z):
        world.prop(names[r.integers(len(names))], x, y, h, turn * r.random(), scale[0] + (scale[1] - scale[0]) * r.random())


def eastworks(world):
    flat = lambda x, y: plan.height(x, y) + 0.17
    shops = Site(world, 'Eastworks/Harbor Avenue')
    m = Mesh()                                                  # mall and diner, facing downtown
    yard(m, box(533.3, -50, 650, 60), cell=8, colour='#c4c4c4')
    bays(m, 586, -20, 25, 2.8, 5.2, 90)
    bays(m, 562, -6, 20, 2.8, 5.2, 90)
    park(world, 586, -20, 25, 2.8, 5.2, 90, 1, 0.6)
    park(world, 562, -6, 20, 2.8, 5.2, 90, 2, 0.35)
    for y in (-16, 44):                                         # planted islands that end the bays
        m.box('wo_concrete', (571, y - 8 if y < 0 else y + 8, plan.height(571, y) - 0.3), (22, 1.6, 0.72), colour='#d8d4c8')
    s = shops
    s.ground('wo_mall_paving', m)
    x, y = 612, 17
    base = plan.height(x - 9, y) + YARD
    levels = [plan.height(x - 9, y + 27 - 9 * k - 2) + YARD - base for k in range(7)]
    s.put('wo_strip_mall', strip_mall(levels), x, y, 270, z=base, foot=(63, 14), colour='#cdb9a0', light=lamp('#ffe3b0', 1.4, 12, (0, -9, 2.8)))
    s.put('wo_diner', diner(), 556, -35, 0, z=plan.height(556, -40) + YARD, foot=(19, 8.4), colour='#c8574a', light=lamp('#ffd0a0', 1.4, 12, (0, -6, 3.2)))
    s.put('wo_diner_sign', pylon('diner', '#c8867c', 6.5, 8.5), 539, -30, 90)
    s.put('wo_mall_sign', pylon('noodle', '#c9b48c', 4.0, 6.0), 539, 30, 90)
    for k, yy in enumerate(np.arange(-12, 50, 9.0)):            # the back alley
        world.prop(('wo_crates', 'wo_pallets', 'wo_drum_blue', 'wo_tyres')[k % 4], 622.5, yy, plan.height(622.5, yy) + YARD, k * 37)

    s = Site(world, 'Eastworks/Boilerhouse')
    m = Mesh()
    yard(m, box(533.3, 80, 650, 190), cell=8, colour='#d2cec6')
    dirt(m, box(570, 82, 648, 148), '#e8dcc8', 5, lift=YARD + 0.05, strength=0.8, cell=8)
    s.ground('wo_boilerhouse_paving', m)
    s.put('wo_lofts', lofts(), 547.5, 135, 270, z=plan.height(535, 128) + YARD, foot=(78, 19), colour='#a56a50', light=lamp(offset=(0, -11, 4)))
    m = workshops(60, 5, '#e6d6c6', ['tyres', 'glass', None, 'works', None])
    s.put('wo_workshops_brick', m, 612, 179, 180, z=plan.height(612, 189) + YARD - 0.2, foot=(60, 15), colour='#a8745c')
    trucks = (('taco', '#f0c0a8', 584, 128, 20), ('burger', '#a9c7c4', 600, 134, -8), ('coffee', '#d9c4ae', 617, 130, -24))
    for key, colour, x, y, turn in trucks:
        s.put(f'wo_food_truck_{key}', food_truck(key, colour), x, y, turn, light=lamp('#ffdc9a', 1.2, 10, (0, -2, 2.8)))
    world.model('wo_picnic_table', lighten(picnic_table()))
    world.model('wo_parasol', lighten(parasol('#d98a70')))
    r = np.random.default_rng(14)
    for k in range(13):
        x, y = 582 + (k % 5) * 9.5 + r.normal(0, 0.8), 98 + (k // 5) * 8.5 + r.normal(0, 0.8)
        world.place('wo_parasol' if k % 2 else 'wo_picnic_table', (x, y, plan.height(x, y) + YARD), r.random() * 180, s.group)
    m = Mesh()
    posts = [(578, 92), (600, 90), (624, 92), (626, 114), (602, 116), (578, 113)]
    top = [(x, y, plan.height(x, y) + 5.0) for x, y in posts]
    for x, y, z in top:
        bar(m, (x, y, z - 5.5), (x, y, z + 0.1), 0.14, '#a9794e', 'wo_wood')
    string_lights(m, top + top[:1])
    string_lights(m, [top[1], top[4]])
    string_lights(m, [top[0], top[3]])
    s.ground('wo_food_lot', m)
    world.markers['food.trucks'] = (600, 122, plan.height(600, 122) + 0.3, 0)
    world.markers['diner'] = (554.7, -42, plan.height(554.7, -42) + 0.3, 0)

    s = Site(world, 'Eastworks/Lockhaven Storage')
    m = Mesh()
    yard(m, box(669.6, -166.8, 780.4, -69.6), cell=8, colour='#d9d7d2')
    s.ground('wo_storage_paving', m)
    row = storage_row(82)
    for k, y in enumerate((-146, -130, -114, -98)):
        s.put('wo_storage_row', row, 727, y, 0, foot=(82, 7), colour='#d9a27c')
    s.put('wo_storage_office', storage_office(), 680, -156, 0, foot=(9, 7), colour='#e39a5c', light=lamp(offset=(0, -5, 3)))
    m = Mesh()
    fence(m, [(670.5, -166), (779.5, -166), (779.5, -86.5), (670.5, -86.5), (670.5, -166)], flat, 2.6,
          gaps=[box(686, -170, 694, -160), box(674, -170, 685.5, -160), box(672, -90, 681, -80)])
    s.ground('wo_storage_fence', m)
    world.prop('wo_open_brown', 700, -89, plan.height(700, -89) + YARD, 180)
    world.markers['storage'] = (690, -160, plan.height(690, -160) + 0.3, 0)

    s = Site(world, 'Eastworks/Kiln Street')
    m = Mesh()
    yard(m, box(799.6, -166.8, 886.8, -69.6), cell=8, colour='#cfccc4')
    dirt(m, box(802, -130, 885, -72), '#d8ccba', 6, lift=YARD + 0.05, strength=0.7, cell=8)
    s.ground('wo_kiln_paving', m)
    s.put('wo_workshops_sheet', workshops(66, 6, '#b5c4c0', [None, 'works', None, 'tyres', None, 'glass'], 'wo_sheet'), 843, -148, 0, foot=(66, 15), colour='#8fa39c',
          light=lamp(offset=(0, -9, 4)))
    s.put('wo_kiln_shed', warehouse('', 40, 24, 8, '#d8bfae', '#a99c92', [], '#d8c8a8', doors=(8, 20), office=True), 850, -98, 180, foot=(40, 24), colour='#a98d7c')
    m = Mesh()
    fence(m, [(886, -138), (886, -71), (825, -71)], flat, gaps=[box(836, -75, 846, -66)]) 
    fence(m, [(801, -86), (801, -138)], flat, gaps=[box(795, -125, 806, -116)])
    s.ground('wo_kiln_fence', m)
    for k, (x, y, t) in enumerate(((812, -138.4, 0), (833, -138.4, 180), (851, -138.2, 4), (873, -138.6, 0))):
        world.prop(('wo_wreck_hood', 'wo_wreck_blocks', 'wo_wreck_saloon', 'wo_wreck_van')[k], x, y, plan.height(x, y) + YARD, t)

    s = Site(world, 'Eastworks/Whitlock Mill')
    m = Mesh()
    yard(m, box(669.6, -50.3, 780.4, 60.3), cell=8, colour='#d2cec6')
    s.ground('wo_mill_paving', m)
    x, y = 731, 12
    s.put('wo_mill', mill(), x, y, 0, z=plan.height(690, 0) + YARD, foot=(78, 50), colour='#a56a50', light=lamp(offset=(-41, 0, 4)))
    for k, x in enumerate((690, 704.5, 760)):
        for level in range(2 - k % 2):
            world.prop(('wo_box40_brown', 'wo_box40_cream', 'wo_box40_green')[k], x, -44, plan.height(x, -44) + YARD + level * 2.61, 0)
    scatter(world, ['wo_pallets', 'wo_crates', 'wo_drum_blue'], box(706, -40, 734, -24), 12, 33, lift=YARD, scale=(1, 1))

    s = Site(world, 'Eastworks/Drydock Brewery')
    m = Mesh()
    yard(m, box(799.6, -50.3, 886.8, 60.3), cell=8, colour='#d2cec6')
    bays(m, 806, -46, 13, 2.8, 5.2)
    park(world, 806, -46, 13, 2.8, 5.2, 0, 3)
    s.ground('wo_brewery_paving', m)
    s.put('wo_brewery', brewery(), 830, 4, 0, z=plan.height(830, -9) + YARD, foot=box(-19, -12, 34, 12), colour='#a56a50', light=lamp(offset=(0, -14, 4)))
    m = Mesh()
    fence(m, [(801, 43), (801, 20)], flat, 2.2, barbed=False, gaps=[box(796, 33, 806, 39)])
    for k in range(8):                                          # kegs by the loading door
        z = plan.height(840 + k, -13) + YARD
        drum(m, 'wo_steel', 851 + (k % 4) * 0.75, -11.5 - (k // 4) * 0.75, z, z + 0.62, 0.3, 9, '#e3e6e4', roof='#b9bdbb')
    s.ground('wo_brewery_yard', m)
    for x, y, k in ((812, -30, 0), (820, -32, 1), (828, -29, 0), (836, -31, 1)):
        world.place('wo_parasol' if k else 'wo_picnic_table', (x, y, plan.height(x, y) + YARD), 20 * k, s.group)

    s = Site(world, 'Eastworks/Anvil Foundry')
    m = Mesh()
    yard(m, box(799.6, 79.7, 886.8, 190.3), cell=8, colour='#c2bab0')
    dirt(m, box(802, 82, 885, 122), '#b8a898', 6, lift=YARD + 0.05, strength=0.75, cell=8)
    s.ground('wo_foundry_paving', m)
    s.put('wo_foundry', foundry(), 842, 140, 0, z=plan.height(842, 122) + YARD, foot=box(-29, -15, 29, 26), colour='#8a7468', light=lamp('#ff9a4a', 2.0, 12, (-5.5, -17, 3)))
    m = Mesh()
    fence(m, [(886, 81), (886, 173)], flat)
    fence(m, [(801, 168), (801, 81), (886, 81)], flat, gaps=[box(795, 96, 806, 106), box(850, 76, 860, 86)])
    r = np.random.default_rng(9)
    for k in range(5):                                          # billets and pipes in stacks
        x, y = 812 + k * 14, 92 + (k % 2) * 7
        z = plan.height(x, y) + YARD
        if k % 2:
            for j in range(9):
                lev = 0 if j < 4 else (1 if j < 7 else 2)
                off = (j - (0, 4, 7)[lev]) * 0.7 + lev * 0.35
                m.tube('wo_steel', [(x - 4, y + off, z + 0.33 + lev * 0.6), (x + 4, y + off, z + 0.33 + lev * 0.6)], 0.33, 8, '#b08a78', NOCOL)
            m.box('plain', (x, y + 1.05, z), (8, 2.8, 1.5), role=COL)
        else:
            for j in range(3):
                m.box('wo_steel', (x, y, z + j * 0.42), (7 - j * 0.3, 2.6 - j * 0.5, 0.36), r.normal(0, 1.5), '#a88f82')
    s.ground('wo_foundry_yard', m)
    scatter(world, ['wo_drum_rust', 'wo_pallets', 'wo_tyres'], box(826, 112, 868, 121), 12, 37, lift=YARD, scale=(1, 1))

    s = Site(world, 'Eastworks/Anvil Street')
    m = Mesh()                                                  # behind the filling station
    yard(m, box(669.6, 141, 780.4, 190.3), cell=8, colour='#cfccc4')
    s.ground('wo_anvil_paving', m)
    s.put('wo_anvil_garages', workshops(88, 8, '#e3ceb8', ['glass', None, 'tyres', None, None, 'works', None, 'lease'][:7]), 725, 178, 180,
          z=plan.height(725, 189) + YARD - 0.2, foot=(88, 15), colour='#a8745c', light=lamp(offset=(0, -9, 4)))
    scatter(world, ['wo_tyres', 'wo_pallets', 'wo_drum_rust', 'wo_crates'], box(690, 152, 760, 167), 18, 39, lift=YARD, scale=(1, 1))
    for k, (x, y, t) in enumerate(((696, 155, 15), (691, 151, 70), (752, 151, 5), (757, 156, 160))):
        world.prop(('wo_wreck_saloon', 'wo_wreck_van', 'wo_wreck_hood', 'wo_wreck_burnt')[k], x, y, plan.height(x, y) + YARD, t)


def back_streets(world):
    """What fills the Eastworks blocks round their big halls: rows of small works
    along the kerbs with alleys and yards behind them."""
    def put(names, spots, group_lift=YARD):
        for k, (x, y, t) in enumerate(spots):
            world.prop('wo_' + names[k % len(names)], x, y, plan.height(x, y) + group_lift, t)

    # Forge Street, west side: small shops with flats over them, an alley behind
    s = Site(world, 'Eastworks/Forge Street')
    terrace(s, 'wo_forge_row_south', 90, [
        (640.5, -40.5, 17, 13, 'GEG', dict(seed=3, floors=3, name='rooms', awning='#a9604e')),
        (640.5, -13.5, 20, 13, 'GEGR', dict(seed=1, floors=2, name='records', awning='#5f7f73')),
        (640.5, 5.5, 18, 13, 'RRD', dict(seed=5, h=5.6, name='print')),
        (640.5, 33, 19, 13, 'WRDR', dict(seed=2, h=6.2, roof='gable', mat='wo_sheet')),
        (640.5, 51, 16, 13, 'GEG', dict(seed=4, floors=3, awning='#d0a95c'))])
    terrace(s, 'wo_forge_row_north', 90, [
        (642.5, 90.5, 17, 10.5, 'GEG', dict(seed=6, floors=2, awning='#5f7f73')),
        (642.5, 107, 15, 10.5, 'WEW', dict(seed=8, floors=2, name='gym')),
        (642.5, 134, 22, 10.5, 'RRDR', dict(seed=9, h=5.8, roof='bow')),
        (642.5, 153.5, 16, 10.5, 'RDW', dict(seed=10, h=5.2))], light=1)
    terrace(s, 'wo_rivet', 270, [(545.5, 47, 18, 14, 'GEWG', dict(seed=0, floors=2, name='rivet', awning='#26343a'))])
    m = Mesh()
    yard_wall(m, [(634.3, -31.4), (634.3, -24)], 2.4)
    yard_wall(m, [(637.5, 114.8), (637.5, 115.5)], 2.4)
    gate(m, (637.4, 122.4), (637.4, 115.2))
    yard_wall(m, [(636.8, 161.8), (636.8, 170)], 2.6)
    yard_wall(m, [(534.2, 94), (534.2, 81), (570, 81)], 0.9, [box(540, 78, 556, 84)])
    bed(world, m, 534.4, -17, 536, 27, 1)                       # green edges for the mall's and the diner's asphalt
    bed(world, m, 541, -48.6, 553.5, -47, 2)
    bed(world, m, 558, -48.6, 584, -47, 3)
    bed(world, m, 573, -30, 574.6, -18, 4)
    bays(m, 574, -46, 8, 2.8, 5.2)
    s.ground('wo_forge_yards', m)
    park(world, 574, -46, 8, 2.8, 5.2, 0, 71, 0.7)
    put(('dumpster', 'crates', 'pallets', 'drum_blue', 'tyres', 'dumpster', 'tote', 'crates'),
        [(630.6, -44, 90), (632, -36, 10), (632.2, -17, 80), (632.4, -8, 0), (632.2, 3, 0), (630.9, 16, 90), (632.4, 29, 8), (632, 44, 40)])
    put(('crates', 'cable_drum', 'pallets', 'tote', 'dumpster', 'drum_rust'),
        [(635, 99, 20), (634, 128, 70), (635, 137, 4), (635.2, 146, 0), (634.6, 86, 90), (635.4, 150, 0)])
    put(('car1', 'van', 'car3'), [(562.5, 104, 88), (562, 131, 92), (562.4, 140, 270)])

    # Third Street and Harbor Avenue, round Torque & Sons
    s = Site(world, 'Eastworks/Third Street')
    m = Mesh()
    yard(m, box(533.3, -85, 650.2, -69.8), cell=8, colour='#d2cec6')
    s.ground('wo_third_paving', m)
    terrace(s, 'wo_third_row_west', 180, [
        (543.5, -77.3, 18, 13.5, 'GEG', dict(seed=12, floors=3, awning='#a9604e')),
        (563.5, -77.3, 21, 13.5, 'RRDW', dict(seed=13, h=5.6)),
        (584.0, -77.3, 19, 13.5, 'WEWR', dict(seed=14, h=6.0, roof='bow', mat='wo_sheet', name='bodyshop'))], colour='#a07060')
    terrace(s, 'wo_third_row_east', 180, [
        (611.5, -77.3, 20, 13.5, 'GEGG', dict(seed=15, floors=2, awning='#d0a95c')),
        (632.0, -77.3, 20, 13.5, 'RDRW', dict(seed=16, h=5.4))], colour='#a07060')
    m = Mesh()
    gate(m, (594.4, -71.4), (600.8, -71.4), colour='#8a6a4a')
    yard_wall(m, [(594, -71.4), (594.4, -71.4)], 2.4)
    s.ground('wo_third_gates', m)
    put(('dumpster', 'pallets', 'crates'), [(597.5, -82, 0), (596, -76, 90), (600, -79, 20)])
    terrace(s, 'wo_harbor_shop', 270, [(540.5, -103, 19, 12, 'GEWR', dict(seed=17, floors=2, awning='#5f7f73'))], colour='#a07060')

    # Lockhaven Storage, the strip on Third Street
    s = Site(world, 'Eastworks/Lockhaven Storage')
    terrace(s, 'wo_locker_row', 180, [
        (693, -78, 19, 14, 'RRWD', dict(seed=18, h=5.6, roof='gable')),
        (713, -78, 20, 14, 'WEWW', dict(seed=19, floors=2)),
        (742, -78, 21, 14, 'RRRD', dict(seed=20, h=6.4, roof='bow', mat='wo_sheet')),
        (764.5, -78, 23, 14, 'GEGRD', dict(seed=21, h=5.2, awning='#a9604e'))])
    put(('van', 'car4', 'box20_grey', 'wreck_blocks', 'car2', 'box20_blue', 'cabin_white', 'van'),
        [(774, -148, 92), (774, -143, 88), (774, -134, 90), (774, -124, 86), (774, -118, 92), (774, -108, 90), (727, -88.5, 180), (709, -160, 178)])
    put(('car0', 'van', 'car5', 'car1', 'lorry_white'), [(720, -160, 90), (726, -160, 90), (732, -160.3, 270), (741, -160, 90), (757, -161, 90)])

    # Coast Timber takes the yard between the Kiln Street sheds
    s = Site(world, 'Eastworks/Coast Timber')
    terrace(s, 'wo_timber_office', 180, [(813, -78.5, 22, 13, 'GEWR', dict(seed=22, floors=2, name='timber', awning='#2f5a3c'))])
    s.put('wo_timber_rack', lean_to(26, 6, 5.0, 4), 881, -108, 270, foot=(26, 6), colour='#a59c94', lift=YARD)
    s.put('wo_timber_saw', lean_to(20, 7, 5.4, 9, back=False), 845, -118.5, 0, foot=(20, 7), colour='#a59c94')
    r = np.random.default_rng(44)
    for k in range(26):
        x, y = 806 + (k % 9) * 6.4, -134 + (k // 9) * 5.2
        if not (832 < x < 858 and y > -126) and k % 7 != 4:
            world.prop('wo_timber', x, y, plan.height(x, y) + YARD, r.normal(0, 2) + 180 * r.integers(2))
            if r.random() < 0.4:
                world.prop('wo_timber', x, y, plan.height(x, y) + YARD + 2.6, r.normal(0, 3))

    # Whitlock Mill: works along Plaza Street, a loading side, a wall round its yard
    s = Site(world, 'Eastworks/Whitlock Mill')
    terrace(s, 'wo_plaza_row_west', 180, [
        (680, 52, 19, 13, 'GEGW', dict(seed=24, floors=3, awning='#d0a95c')),
        (700.5, 52, 21, 13, 'RDRW', dict(seed=25, h=5.6))])
    terrace(s, 'wo_plaza_row_east', 180, [
        (730.5, 52, 22, 13, 'RRRD', dict(seed=26, h=6.0, roof='gable', mat='wo_sheet')),
        (752, 52, 20, 13, 'WEWG', dict(seed=27, floors=2)),
        (771, 52, 17, 13, 'RRD', dict(seed=28, h=5.4))])
    s.put('wo_mill_dock', lean_to(46, 6, 5.0, 12, back=False), 716, -16.2, 0, foot=(46, 6), colour='#a59c94')
    m = Mesh()
    yard_wall(m, [(671, -14), (671, -49.6), (779.6, -49.6), (779.6, 44)], 2.5, [box(664, -34, 676, -24), box(734, -55, 745, -45)])
    gate(m, (671, -24), (671, -34))
    gate(m, (745, -49.6), (734, -49.6))
    yard_wall(m, [(711.5, 57.8), (719, 57.8)], 2.6, [box(712.4, 50, 718.4, 60)])
    pipe_bridge(m, [(771, 24), (779.4, 24), (799.8, 24), (812, 14)], plan.height(790, 24) + 7.2)
    bays(m, 688, -9, 15, 2.8, 5.2, 90)
    bed(world, m, 671.6, -12, 673.2, 6, 5)
    bed(world, m, 671.6, 16, 673.2, 42, 6)
    s.ground('wo_mill_walls', m)
    park(world, 688, -9, 15, 2.8, 5.2, 90, 61, 0.5)
    put(('lorry_tideway', 'lorry_white', 'cabin_blue', 'lorry_white'), [(716, -31.5, 90), (724, -36.2, 90), (749, -46.5, 0), (765, -38, 90)])
    put(('dumpster', 'crates', 'pallets', 'drum_blue', 'tote', 'crates', 'tyres'),
        [(700, 42, 0), (712, 41, 10), (724, 42.6, 0), (733, 42.8, 0), (745, 42.4, 5), (760, 42, 30), (771, 42.6, 0)])
    s.put('wo_mill_tank', flat_tank(8, 1.4, '#d9b08c'), 775.2, 5, 90, foot=(8, 2.8), colour='#b98a6a')
    s.put('wo_mill_tank2', flat_tank(7, 1.2, '#dfe3dc'), 775.2, -8, 90, foot=(7, 2.4), colour='#b9b7a4')

    # Drydock Brewery: bottling hall, barrel stores, a cafe on the corner
    s = Site(world, 'Eastworks/Drydock Brewery')
    terrace(s, 'wo_bottling_hall', 90, [(877, 10, 38, 15, 'RLLRD', dict(seed=30, h=6.6, roof='gable'))])
    terrace(s, 'wo_barrel_stores', 180, [
        (813, 51, 26, 14.5, 'RRWD', dict(seed=31, h=6.0, roof='gable')),
        (838.5, 51, 22, 14.5, 'GEWR', dict(seed=32, floors=2, awning='#5f7f73')),
        (873, 51, 26, 14.5, 'RRRD', dict(seed=33, h=5.6))])
    terrace(s, 'wo_long_haul', 0, [(872, -39, 20, 12, 'GEGG', dict(seed=34, h=4.8, name='cafe', wall='#efe3cc', mat='pl_stucco', awning='#d9822b', sides='ewn'))], colour='#d9a25c')
    s.put('wo_keg_shelter', lean_to(24, 6, 4.8, 21), 824, 39.6, 0, foot=(24, 6), colour='#a59c94')
    put(('cabin_white', 'tote', 'tote', 'pallets', 'crates', 'box20_orange', 'box20_blue', 'cable_drum'),
        [(806, 26, 90), (845, 24, 0), (846.4, 24.2, 0), (850, 25, 0), (854, 33, 20), (856, 38, 90), (859, 38, 90), (842, 38, 60)])

    # behind Mesa Fuel: a tyre shop, a car wash, a gate to the garages' yard
    s = Site(world, 'Eastworks/Anvil Street')
    terrace(s, 'wo_anvil_row', 270, [
        (678.7, 91, 21, 13, 'GEGR', dict(seed=36, floors=2, awning='#a9604e')),
        (678.7, 111.5, 19, 13, 'RRD', dict(seed=37, h=5.6, name='tyres', roof='bow', mat='wo_sheet')),
        (678.7, 141.5, 20, 13, 'RDRW', dict(seed=38, h=5.6)),
        (678.7, 158.8, 14, 13, 'WEW', dict(seed=39, floors=2))])
    s.put('wo_car_wash', car_wash(), 771.7, 101, 0, foot=(9, 22), colour='#7fb4c9', light=lamp('#dff2ff', 1.2, 12, (0, -4, 3.4)))
    terrace(s, 'wo_kiln_corner', 90, [
        (772.5, 128, 16, 14, 'RRD', dict(seed=40, h=5.6)),
        (772.5, 146, 19, 14, 'GEGW', dict(seed=41, floors=2, awning='#d0a95c'))])
    m = Mesh()
    gate(m, (673, 129.8), (673, 122.4), colour='#8a6a4a')
    yard_wall(m, [(673, 121.2), (673, 122.4)], 2.4)
    s.ground('wo_anvil_gates', m)
    put(('lorry_white', 'box40_brown', 'cabin_blue', 'tote', 'cable_drum', 'dumpster'), [(728, 148.5, 90), (704, 142.5, 0), (740, 142, 180), (690, 146, 0), (693, 164, 20), (762, 160, 90)])

    # Anvil Foundry: gas holder, stock yard under a travelling crane, switchyard, sheds
    s = Site(world, 'Eastworks/Anvil Foundry')
    s.put('wo_gas_holder', gas_holder(8.2, 17), 812.5, 177.5, 0, foot=Point(0, 0).buffer(9, 6), colour='#8d9a88')
    terrace(s, 'wo_foundry_row', 180, [
        (838, 181.8, 27, 14, 'RRRWD', dict(seed=42, h=6.0, roof='gable')),
        (869, 181.8, 30, 14, 'RRDWWR', dict(seed=43, h=5.6))])
    s.put('wo_goliath', goliath(54, 11), 843, 97, 0, foot=(54, 5), colour='#c9a24a')
    s.put('wo_switchyard', substation(), 806.2, 128, 90, foot=(13, 9), colour='#a9b0a4')
    s.put('wo_foundry_bins', bunkers(3, 5.5, 6), 811.5, 113.5, 0, foot=(16.5, 6), colour='#b9a98c')
    m = Mesh()
    for x in (816, 870):                                        # the crane's rails
        q = [(x - 0.35, 82), (x + 0.35, 82), (x + 0.35, 121), (x - 0.35, 121)]
        m.quad('plain', *[(*p, plan.height(*p) + YARD + 0.09) for p in q], colour='#4a4038', role=NOCOL)
    pipe_bridge(m, [(806, 137), (806, 152), (812, 168)], plan.height(806, 152) + 6.0, truss=False)
    s.ground('wo_foundry_rails', m)
    put(('hauler_red', 'cabin_white', 'wreck_van', 'cable_drum', 'cable_drum'), [(878, 100, 0), (880.5, 118, 90), (880, 140, 95), (846, 84, 10), (849, 84.5, 40)])


# --- The Dry Flats ---------------------------------------------------------------------------


def mobile_home(length, wall, trim, seed, detail='awning'):
    """A trailer home on blocks, its door and porch to the south. Every seed is another one."""
    m = Mesh()
    r = np.random.default_rng(seed)
    w, d, z0, h = length, 4.1, 0.75, 3.35
    door = w * (0.36 + 0.22 * r.random())
    kinds = ['home', 'home_curtain', 'home', 'home_lit', 'boarded'] if seed % 4 == 1 else ['home', 'home_curtain', 'home_curtain', 'home_lit']
    front = [(door, door + 1.0, z0, z0 + 2.05, 'door_wood' if seed % 2 else 'door')]
    u = 0.9
    while u < w - 2.2:
        wide = 1.2 + 0.7 * r.random()
        if u + wide < door - 0.4 or u > door + 1.4:
            front.append((u, u + wide, z0 + 0.95, z0 + 1.95, kinds[r.integers(len(kinds))]))
        u += wide + 1.1 + r.random()
    back = even(w, max(2, int(w // 4)), 1.2, z0 + 0.95, z0 + 1.95, kinds, margin=0.6)
    end = [(1.3, 2.8, z0 + 0.9, z0 + 1.95, 'home_curtain')]
    band = z0 + 0.95                                            # two-tone: a coloured band under the windows
    more = {'depth': 0.09, 'whole': (z0, h)}
    shell(m, 'wo_steel', w, d, z0, band, {'s': front, 'n': back, 'e': end, 'w': end}, colour=trim, dirt=0.7, **more)
    shell(m, 'wo_steel', w, d, band, h, {'s': front, 'n': back, 'e': end, 'w': end}, colour=wall, dirt=0, **more)
    skirt = '#b8ada0' if seed % 3 else '#a3978a'
    shell(m, 'wo_sheet' if seed % 2 else 'wo_wood', w - 0.2, d - 0.2, -0.6, z0, colour=skirt, dirt=0.7)
    for s in (-1, 1):                                           # low-pitched sheet roof
        m.quad('wo_sheet', *((x * s, y * s, z) for x, y, z in ((-w / 2 - 0.25, -d / 2 - 0.3, h), (w / 2 + 0.25, -d / 2 - 0.3, h), (w / 2 + 0.25, 0, h + 0.42), (-w / 2 - 0.25, 0, h + 0.42))),
               colour=('#cfcac0', '#c4a28e', '#b9c0bd')[seed % 3])
        m.wall('plain', (-s * (w / 2 + 0.25), -s * (d / 2 + 0.3)), (s * (w / 2 + 0.25), -s * (d / 2 + 0.3)), h - 0.14, h + 0.02, colour='#e6e0d2', role=NOCOL)
        m.tris('wo_steel', [(s * w / 2, -s * d / 2, h), (s * w / 2, s * d / 2, h), (s * w / 2, 0, h + 0.4)], [(0, 0), (0.5, 0), (0.25, 0.05)], wall, NOCOL)
    core(m, w, d, -0.5, h)
    dx = -w / 2 + door + 0.5
    y = -d / 2
    pw, pd = (4.2, 2.6) if seed % 3 else (2.0, 1.5)             # porch
    px = dx + (0.8 if seed % 3 else 0)
    m.box('wo_wood', (px, y - pd / 2, z0 - 0.17), (pw, pd, 0.15), colour='#c9a683')
    for a in (-pw / 2 + 0.1, pw / 2 - 0.1):
        for b in (0.15, pd - 0.1):
            bar(m, (px + a, y - b, -0.5), (px + a, y - b, z0 - 0.1), 0.12, '#8d7358', 'wo_wood')
    stairs(m, (px - pw / 2 + 0.7, y - pd - 0.75, 0), 0, 1.0, z0, 0.8, '#c9a683', 'wo_wood', rails=False, solid=True)
    for a, b in (((px - pw / 2 + 1.3, y - pd), (px + pw / 2, y - pd)), ((px + pw / 2, y - pd), (px + pw / 2, y))):
        n = max(1, round(math.dist(a, b) / 1.3))
        for q in np.linspace(a, b, n + 1):
            bar(m, (*q, z0), (*q, z0 + 0.95), 0.08, '#d6bd9c', 'wo_wood')
        for zz in (0.45, 0.92):
            bar(m, (*a, z0 + zz), (*b, z0 + zz), 0.08, '#d6bd9c', 'wo_wood')
        mid = (np.array(a) + b) / 2
        m.box('plain', (*mid, z0), (max(0.1, abs(b[0] - a[0])), max(0.1, abs(b[1] - a[1])), 0.95), role=COL)
    if pw > 3:                                                  # its roof: striped awning or a sheet on posts
        cols = ('#c98c7c', '#efe6d4') if detail == 'awning' else ('#b9b2a6', '#aaa297')
        n = 8
        for k in range(n):
            a, b = px - pw / 2 - 0.2 + (pw + 0.4) * k / n, px - pw / 2 - 0.2 + (pw + 0.4) * (k + 1) / n
            m.quad('wo_steel', (a, y - pd - 0.3, z0 + 2.05), (b, y - pd - 0.3, z0 + 2.05), (b, y, z0 + 2.45), (a, y, z0 + 2.45), colour=cols[k % 2], role=NOCOL)
        for a in (-pw / 2 + 0.1, pw / 2 - 0.1):
            bar(m, (px + a, y - pd, z0), (px + a, y - pd, z0 + 2.1), 0.09, '#e6e0d2')
        m.box('wo_wood', (px + 1.2, y - 0.7, z0), (1.4, 0.6, 0.45), colour='#8f9f7f', role=NOCOL)       # old sofa
        m.box('wo_wood', (px + 1.2, y - 0.42, z0 + 0.45), (1.4, 0.15, 0.4), colour='#8f9f7f', role=NOCOL)
    m.box('wo_steel', (w * 0.3, d / 2 + 0.3, z0 + 1.0), (0.7, 0.5, 0.5), colour='#cfd0c8', role=NOCOL)      # air conditioner
    if seed % 2:                                                # gas bottles at the drawbar end, or the drawbar
        for k in (0, 0.45):
            m.tube('wo_steel', [(w / 2 + 0.4, -0.3 + k, 0), (w / 2 + 0.4, -0.3 + k, 1.1), (w / 2 + 0.4, -0.3 + k, 1.25)], [0.18, 0.18, 0.08], 7, '#e3e4de')
    else:
        for s in (-1, 1):
            bar(m, (w / 2, s * 0.8, 0.5), (w / 2 + 1.4, 0, 0.45), 0.12, '#4a4642')
    x = -w / 2 + 1.2                                            # dish and vent on the roof
    bar(m, (x, 0.6, h), (x, 0.6, h + 0.9), 0.06, '#8a8c8a')
    drum(m, 'plain', x, 0.6, h + 0.85, h + 1.0, 0.1, 8, '#e4e4de', NOCOL, roof=None, r1=0.42, dirt=False)
    m.tube('wo_steel', [(w * 0.2, 0.5, h), (w * 0.2, 0.5, h + 0.9)], 0.1, 6, '#b9b2a6')
    return m


def washing_line(seed):
    m = Mesh()
    r = np.random.default_rng(seed)
    for x in (-3, 3):
        bar(m, (x, 0, -0.4), (x, 0, 2.1), 0.1, '#b9a184', 'wo_wood')
        bar(m, (x, -0.7, 2.05), (x, 0.7, 2.05), 0.08, '#b9a184', 'wo_wood')
    for y in (-0.55, 0.55):
        bar(m, (-3, y, 2.05), (3, y, 2.05), 0.02, '#dcd8cc', 'plain', sides=3)
        x = -2.7
        while x < 2.3:
            w, h = 0.45 + 0.8 * r.random(), 0.6 + 0.7 * r.random()
            c = ('#efece2', '#a9bccb', '#d9a396', '#e3cf98', '#a8b89c', '#efece2')[r.integers(6)]
            sway = r.normal(0, 0.1)
            m.quad('plain', (x, y + sway, 2.03 - h), (x + w, y + sway * 0.6, 2.03 - h), (x + w, y, 2.03), (x, y, 2.03), colour=c, role=NOCOL, grade=(0.82, 1.0))
            x += w + 0.12 + 0.4 * r.random()
    return m


def kiddie_pool():
    m = Mesh()
    drum(m, 'plain', 0, 0, 0, 0.35, 1.3, 14, '#9cc3d4', NOCOL, roof=None, dirt=False)
    m.poly('plain', Point(0, 0).buffer(1.22, 4), 0.24, '#7fb6c9', NOCOL)
    return m


def garden_shed(wall):
    m = Mesh()
    shed(m, 2.6, 2.2, 2.0, 0.5, wall, '#c4a898', {'s': [(0.7, 1.7, 0, 1.85, 'door_wood')]}, plinth=0, sink=-0.4, over=0.2)
    return m


def carport():
    """Four posts and a sheet, with a bench of tools under it."""
    m = Mesh()
    for x in (-1.7, 1.7):
        for y in (-2.7, 2.7):
            bar(m, (x, y, -0.3), (x, y, 2.3 + (0.25 if x > 0 else 0)), 0.1, '#d9d2c2')
    roof_sheet(m, (-2.0, 3.1, 2.28), (-2.0, -3.1, 2.28), (2.0, -3.1, 2.6), (2.0, 3.1, 2.6), '#c4b0a4', 0.1)
    m.box('wo_wood', (0, 2.4, 0.75), (2.4, 0.6, 0.08), colour='#c4ab88', role=NOCOL)
    m.box('wo_steel', (-0.5, 2.4, 0.83), (0.7, 0.35, 0.3), colour='#c98f80', role=NOCOL)
    for x in (-1.1, 1.1):
        m.box('wo_wood', (x, 2.4, 0), (0.1, 0.5, 0.75), colour='#a08a6a', role=NOCOL)
    return m


def plank_fence(m, points, high=1.3):
    """Boards nailed up side by side, some missing."""
    line = LineString(points)
    n = int(line.length / 0.55)
    for k in range(n):
        if (k * 7) % 13 == 5:
            continue
        a, b = (np.array(line.interpolate(q / n, normalized=True).coords[0]) for q in (k, k + 0.86))
        z = plan.height(*a)
        m.wall('wo_wood', a, b, z - 0.1, z + high + 0.12 * ((k * 5) % 3), (0, 0.06 * (k % 9), 0.2, 0.06 * (k % 9) + 0.055), '#e0d2bc', NOCOL, grade=(0.7, 1.0))
    c = [(*p, plan.height(*p)) for p in line.coords]
    for p, q in zip(c, c[1:]):
        for h in (0.35, high - 0.25):
            bar(m, (p[0], p[1], p[2] + h), (q[0], q[1], q[2] + h), 0.07, '#b9a68a', 'wo_wood')
        m.wall('plain', p[:2], q[:2], min(p[2], q[2]) - 0.1, max(p[2], q[2]) + high, role=COL)


def trailer_park(world):
    s = Site(world, 'Dry Flats/Cactus Row')
    lot = plan.lot_polygon('trailers')
    m = Mesh()
    dirt(m, lot.buffer(6), '#ead9c0', 7, lift=0.18)
    dirt(m, box(672, 341, 818, 349).union(box(738, 292, 746, 345)).buffer(2), '#cdb99c', 2.5, lift=0.21, strength=0.9)
    s.ground('wo_trailer_ground', m)
    looks = [('#e6e0cc', '#a9c2bd'), ('#d6e0dc', '#c98f80'), ('#eddcb4', '#b59a78'), ('#cfd9e0', '#7f9cae'), ('#e8d4c4', '#a98d7c'), ('#dfe3d2', '#94ad8a'),
             ('#eae6dc', '#d0a878'), ('#d9c9cf', '#9d8a98'), ('#e3e6e2', '#8fa8a4'), ('#efe2c6', '#c98f80'), ('#d3dcd0', '#b0a184')]
    looks.append(('#e9e2d0', '#a7b28c'))
    # both rows close to the lane, a last one across its end
    spots = [(681, 358, 6), (702, 358.5, -9), (723, 357, 4), (744, 359, 13), (765, 357.5, -5), (787, 358, 9),
             (681, 333, 186), (702, 332, 173), (723, 333, 182), (762, 332, 190), (784, 333, 176), (808, 346, 268)]
    for k, ((x, y, turn), (wall, trim)) in enumerate(zip(spots, looks)):
        length = 12.0 + (k * 5 % 4) * 1.1
        mesh = mobile_home(length, wall, trim, k + 3, 'awning' if k % 2 else 'sheet')
        light = lamp('#ffd9a0', 0.9, 9, (0, -4, 2.8)) if k % 3 == 0 else None
        s.put(f'wo_mobile_home_{k + 1}', mesh, x, y, turn, foot=(length, 4.1), colour=trim, light=light, lift=0.18)
    for k, (x, y, turn) in enumerate(((686, 371, 10), (736, 372, 70), (770, 319, 20), (692, 322, 80))):
        s.put(f'wo_washing_{k}', washing_line(k), x, y, turn, lift=0.15)
    for k, (x, y, turn) in enumerate(((692, 365, 0), (713, 367, 14), (755, 368, -8), (776, 367, 5), (713, 323, 178), (731, 326, 170), (795, 322, 90), (799, 366, 0))):
        s.put(f'wo_garden_shed_{k % 3}', garden_shed(('#a9bdb2', '#d8bfae', '#cfd2cc')[k % 3]), x, y, turn, lift=0.17)
    for x, y, turn in ((733.5, 360, -4), (776, 357, 2), (751.5, 333, 5), (692, 333, -3)):
        s.put('wo_carport', carport(), x, y, turn, lift=0.17)
    s.put('wo_kiddie_pool', kiddie_pool(), 711.5, 351.5, 0, lift=0.18)
    world.model('wo_park_table', lighten(picnic_table()))
    for x, y, t in ((691, 352, 20), (754, 353, 80), (773, 338, 100), (712, 338, 10)):
        world.place('wo_park_table', (x, y, plan.height(x, y) + 0.18), t, s.group)
    s.put('wo_trailers_sign', pylon('trailers', '#c9a88c', 5.6, 3.0), 732, 299, 8, lift=0.1)
    m = Mesh()                                                  # a fire pit with tyres and logs to sit on
    z = plan.height(741.5, 330) + 0.18
    for k in range(9):
        a = k * math.tau / 9
        m.box('wo_concrete', (741.5 + 0.9 * math.cos(a), 330 + 0.9 * math.sin(a), z - 0.1), (0.5, 0.35, 0.4), math.degrees(a) + 90, '#b3a596', NOCOL)
    m.poly('plain', Point(741.5, 330).buffer(0.8, 3), z + 0.05, '#2a2421', NOCOL)
    for a in (0.4, 1.9, 3.6, 5.0):
        c = np.array((741.5 + 2.6 * math.cos(a), 330 + 2.6 * math.sin(a)))
        e = np.array((-math.sin(a), math.cos(a))) * 0.9
        m.tube('wo_wood', [(*(c - e), z + 0.2), (*(c + e), z + 0.2)], 0.22, 7, '#b0916e', SOLID)
    fence(m, [(668, 306), (668, 383), (803, 383)], lambda x, y: plan.height(x, y) + 0.12, 1.5, barbed=False, gaps=[box(664, 342, 672, 350)], colour='#d9c4b0')
    for points in ([(672, 351.5), (680, 351.5)], [(697, 352), (712.8, 352.6), (712.8, 362)], [(716, 351.5), (729, 351.5)], [(754.6, 352), (754.6, 363)], [(757, 351.5), (771, 351.5)],
                   [(781, 352), (797, 351.5), (797, 362)], [(672, 340), (687, 340)], [(696, 339.5), (712.6, 339.5), (712.6, 329)], [(716, 339.8), (731, 339.8), (731, 330)],
                   [(756, 339.5), (772.8, 339.5), (772.8, 328)], [(777, 340), (793, 339.6)]):
        plank_fence(m, points)
    s.ground('wo_trailer_yard', m)
    cactus_lane(world, s)
    homes = shapely.union_all([Point(x, y).buffer(9) for x, y, _ in spots] + [box(670, 339, 822, 351), box(736, 300, 748, 345), Point(741.5, 330).buffer(4), box(690, 354, 694, 380)])
    for k, (x, y, t) in enumerate(((695, 341, 5), (733.5, 359, 85), (776, 356, 268), (751.5, 332, 92), (797, 341, 0))):
        if k % 2:
            world.prop('wo_wreck_blocks' if k == 1 else 'wo_wreck_hood', x, y, plan.height(x, y) + 0.18, t)
        else:
            world.prop(f'wo_car{k}', x, y, plan.height(x, y) + 0.18, t)
    scatter(world, ['wo_tyres', 'wo_drum_rust', 'wo_pallets', 'wo_crates', 'wo_drum_blue'], lot, 26, 51, homes, lift=0.17, scale=(0.9, 1))
    scatter(world, ['wo_weeds0', 'wo_weeds1', 'wo_scrub0', 'wo_scrub1'], lot.buffer(5), 110, 52, homes.buffer(-2), lift=0.15)
    world.markers['trailers'] = (742, 343, plan.height(742, 343) + 0.3, 0)


def cactus_lane(world, s):
    """What makes the trailers' lane a street: a worn track, front gardens, lights
    strung across it, letter boxes, a hoop at its end."""
    m = Mesh()
    ground = lambda x, y, up=0.0: (x, y, plan.height(x, y) + 0.2 + up)
    # watered grass behind the fences, dry grass along the lane's edges and between its wheel tracks
    for x0, x1, y in ((669, 714, 354), (715, 731, 353.8), (755, 773, 354), (780, 798, 354.6), (669, 688, 337), (695, 714, 336.8), (715, 732, 337.4), (755, 774, 336.8), (776, 795, 337.6)):
        streaks_on(m, [(x0, y), (x1, y)], 0.20, '#7f8c48', 1.0, 1.7, 3.6, 7.0)
    for points in ([(669, 341.6), (736, 341.4)], [(748, 341.4), (800, 341.4)], [(669, 350.2), (800, 350.4)], [(737.5, 340), (737.5, 296)], [(747, 339), (747, 298)]):
        streaks_on(m, points, 0.21, '#8d8c4c', 0.95, 0, 2.7, 6.0)
    streaks_on(m, [(674, 345.4), (720, 345.8), (770, 345.6), (798, 345.4)], 0.215, '#94894c', 0.7, 0, 1.3, 6.0)
    for points in ([(742, 292), (741.6, 325), (737, 341), (715, 345.6), (671, 345)], [(742, 292), (742.6, 325), (748, 341), (768, 345.6), (800, 345)],
                   [(672, 346.6), (720, 346.9), (770, 346.6), (799, 346.4)]):
        streaks_on(m, points, 0.225, '#6d5236', 0.55, 1.8, 0.95, 6.0)
    for k, x in enumerate((684, 706, 728, 757, 779)):           # posts either side, bulbs across
        a, b = (x, 340.3), (x + (3, -3)[k % 2], 351.2)
        for q in (a, b):
            m.tube('wo_wood', [ground(*q, -0.5), ground(*q, 4.7)], [0.1, 0.07], 5, '#a98e6e', caps=False)
        string_lights(m, [ground(*a, 4.6), ground(*b, 4.6)], '#ffdf9a')
    for k in range(12):                                         # letter boxes in a row by the way in
        x, y, z = ground(747.2 + 0.42 * (k % 6), 336.6, 1.0 + 0.36 * (k // 6))
        m.box('plain', (x, y, z), (0.36, 0.5, 0.28), colour=('#c98476', '#dfe3dc', '#7f9cae', '#d9b45a', '#94ad8a')[k * 3 % 5], role=NOCOL)
    x, y, z = ground(748.25, 336.6)
    m.box('wo_wood', (x, y, z - 0.3), (2.7, 0.14, 1.26), colour='#9a8060')
    x, y, z = ground(801.5, 345)                                # the hoop, with a painted key
    m.tube('plain', [(x, y, z - 0.5), (x, y, z + 2.9), (x - 0.9, y, z + 3.2)], 0.07, 6, '#7f8486', caps=False)
    m.box('plain', (x - 0.95, y, z + 2.75), (0.06, 1.8, 1.1), colour='#efece0', role=NOCOL)
    m.box('plain', (x - 0.99, y, z + 2.95), (0.04, 0.6, 0.45), colour='#c5321f', role=NOCOL, faces='w')
    m.tube('plain', [(x - 1.25 + 0.23 * math.cos(t), y + 0.23 * math.sin(t), z + 3.0) for t in np.linspace(0, math.tau, 9)], 0.02, 3, '#d9702c', caps=False)
    m.box('plain', (x, y, z), (0.2, 0.2, 2.8), role=COL)
    for x, y, t in ((689, 353.4, 20), (690.2, 354.1, 80), (721, 353.6, 140), (763, 337.2, 200), (764.1, 336.5, 250)):      # plastic flamingos
        x, y, z = ground(x, y)
        d = rot2(t) @ (1, 0)
        m.tube('plain', [(x, y, z), (x, y, z + 0.55)], 0.015, 3, '#4a4642', caps=False)
        m.tube('plain', [(x - d[0] * 0.28, y - d[1] * 0.28, z + 0.62), (x, y, z + 0.66), (x + d[0] * 0.2, y + d[1] * 0.2, z + 0.62)], [0.03, 0.13, 0.05], 6, '#ee7f9b')
        m.tube('plain', [(x + d[0] * 0.17, y + d[1] * 0.17, z + 0.64), (x + d[0] * 0.3, y + d[1] * 0.3, z + 0.9), (x + d[0] * 0.24, y + d[1] * 0.24, z + 1.02), (x + d[0] * 0.38, y + d[1] * 0.38, z + 0.95)],
               [0.035, 0.03, 0.035, 0.02], 4, '#ee7f9b', caps=False)
    for x in np.arange(671, 800, 2.3):                          # half-buried tyres painted white keep cars off the fences
        for y in (341.0, 350.9):
            if not (736 < x < 748 and y < 345) and not (687 < x < 697 or 731 < x < 756 or 772 < x < 781):
                m.box('plain', ground(x, y, -0.1), (0.62, 0.2, 0.36), colour='#e9e3d4' if int(x) % 3 else '#c98476', role=NOCOL, faces='nsewt', grade=(0.6, 1))
    s.ground('wo_cactus_lane', m)
    for name, x, y, size in (('gum_tree', 714, 339.2, 0.75), ('gum_tree', 733, 353.5, 0.85), ('gum_tree', 774.6, 340.4, 0.8), ('gum_tree', 690, 351.2, 0.7), ('fan_palm', 754.8, 339.8, 0.9),
                             ('fan_palm', 735.8, 332, 0.8), ('fan_palm', 749.5, 306, 0.95), ('fan_palm', 734.5, 306, 0.85), ('gum_tree', 800.5, 352.6, 0.9),
                             ('agave', 747, 304, 1.2), ('agave', 736.5, 303.4, 1.3), ('agave', 675, 353.4, 1), ('flowers_red', 682, 353, 1), ('flowers_red', 700, 353.2, 1), ('flowers_red', 705, 338, 1),
                             ('flowers_red', 725, 353.2, 1), ('agave', 760, 353.4, 1), ('flowers_red', 767, 353.4, 1), ('agave', 785, 338, 1), ('flowers_red', 789, 353.6, 1), ('flowers_red', 722, 338.2, 1)):
        world.prop(name, x, y, plan.height(x, y) + 0.17, x * 37 % 360, size)


DRIVE_IN = box(573, 212, 704, 288)


def screen_tower():
    """The drive-in's screen, looking south: a white face on a timber frame. The
    picture on it is a still: a car on the coast road at sundown."""
    m = Mesh()
    w, h, z = 31.0, 13.0, 3.4
    for x in np.linspace(-w / 2 + 0.6, w / 2 - 0.6, 6):
        m.box('wo_wood', (x, 0.5, -1.5), (0.4, 0.4, z + h + 1.4), colour='#8d7358', faces='nsewt')
        bar(m, (x, 5.2, -0.8), (x, 0.7, z + h * 0.72), 0.3, '#8d7358', 'wo_wood')
        m.box('wo_concrete', (x, 5.2, -1.2), (0.9, 0.9, 1.4), colour='#cfc6b6')
    for k in (0.1, 0.5, 0.9):
        m.box('wo_wood', (0, 0.75, z + h * k), (w - 0.6, 0.25, 0.3), colour='#8d7358', role=NOCOL)
    m.box('wo_steel', (0, 0.1, z), (w, 0.4, h), colour='#efece0')
    m.box('wo_steel', (0, 0.0, z - 0.35), (w + 0.8, 0.9, 0.4), colour='#2b3266', role=NOCOL)
    for e in (-1, 1):
        m.box('wo_steel', (e * (w / 2 + 0.2), 0.0, z), (0.4, 0.9, h + 0.4), colour='#2b3266', role=NOCOL)
    m.box('wo_steel', (0, 0.0, z + h), (w + 0.8, 0.9, 0.4), colour='#2b3266', role=NOCOL)
    W, H = w - 1.0, h - 1.0
    frame = box(0, 0, W, H)
    dusk = ('#33335f', '#6a4470', '#a8566f', '#de7a5c', '#f5a85e', '#fbd07c')
    shapes = [(box(0, H * (0.40 + 0.1 * (5 - k)), W, H * (0.52 + 0.1 * (5 - k))), c) for k, c in enumerate(dusk)]
    shapes += [(Point(W * 0.66, H * 0.42).buffer(H * 0.20, 8), '#fff2bd'), (box(0, 0, W * 0.62, H * 0.4), '#7c4a4c'), (box(W * 0.55, 0, W, H * 0.4), '#2f5f86')]
    for k in range(5):                                          # the sun's path on the water
        y = H * (0.37 - 0.055 * k)
        shapes.append((box(W * (0.66 - 0.05 + 0.008 * k), y, W * (0.66 + 0.06 - 0.006 * k), y + H * 0.018), '#ffd98a'))
    shapes += [(Polygon([(0, H * 0.3), (0, H * 0.78), (W * 0.12, H * 0.74), (W * 0.2, H * 0.58), (W * 0.33, H * 0.54), (W * 0.42, H * 0.42), (W * 0.52, H * 0.38), (W * 0.5, H * 0.3)]), '#4c3150'),
               (Polygon([(0, 0), (0, H * 0.3), (W * 0.36, H * 0.36), (W * 0.52, H * 0.38), (W * 0.66, 0)]), '#8d5a48'),
               (Polygon([(W * 0.10, 0), (W * 0.40, H * 0.30), (W * 0.50, H * 0.375), (W * 0.515, H * 0.375), (W * 0.49, H * 0.28), (W * 0.52, 0)]), '#3a3340')]
    for a, b in ((0.0, 0.10), (0.16, 0.22), (0.27, 0.31)):      # dashes run to the vanishing point
        p, q = (np.array((W * 0.31, 0)) * (1 - t / 0.375) + np.array((W * 0.505, H * 0.375)) * (t / 0.375) for t in (a, b))
        shapes.append((Polygon([p - (0.16, 0), p + (0.16, 0), q + (0.07, 0), q - (0.07, 0)]), '#f5d77a'))
    car = [(0.0, 0.16), (0.02, 0.62), (0.32, 0.72), (0.46, 1.16), (1.54, 1.16), (1.68, 0.72), (1.98, 0.62), (2.0, 0.16)]      # seen from behind
    cx, cy, k = W * 0.405, H * 0.07, 1.45
    shapes.append((box(cx + 0.1 * k, cy, cx + 0.42 * k, cy + 0.4 * k).union(box(cx + 1.58 * k, cy, cx + 1.9 * k, cy + 0.4 * k)), '#15151a'))
    shapes.append((Polygon([(cx + u * k, cy + v * k) for u, v in car]), '#b3261e'))
    shapes.append((Polygon([(cx + u * k, cy + v * k) for u, v in ((0.44, 0.76), (0.55, 1.08), (1.45, 1.08), (1.56, 0.76))]), '#f0a070'))
    for u in (0.1, 1.6):
        shapes.append((box(cx + u * k, cy + 0.42 * k, cx + (u + 0.3) * k, cy + 0.56 * k), '#ffe08a'))
    shapes += [(box(0, 0, W, H * 0.055), '#101014'), (box(0, H * 0.945, W, H), '#101014')]
    painted(m, (-W / 2, -0.1), (W / 2, -0.1), z + 0.5, [(q.intersection(frame), c) for q, c in shapes], 0.03)
    return m


def snack_bar():
    """The drive-in's kitchen and projection booth: a low round-nosed box in cream and blue."""
    m = Mesh()
    w, d, h = 13, 6.5, 3.3
    serve = [(1.0, 4.6, 1.05, 2.5, 'shop'), (5.2, 6.3, 0, 2.2, 'door_glass'), (7.2, 11.6, 1.05, 2.5, 'shop')]
    shell(m, 'pl_stucco', w, d, -1.5, h, {'n': serve, 's': [(2, 3.1, 0, 2.2, 'door'), (6, 8.6, 1.2, 2.3, 'home_lit')], 'e': [(2, 4.4, 1.1, 2.4, 'home_lit')]}, colour='#f3e6c8', dirt=0.8, depth=0.15)
    m.box('wo_steel', (0, 0, h), (w + 1.6, d + 3.0, 0.32), colour='#2b3266')
    m.box('plain', (0, 0, h + 0.1), (w + 1.7, d + 3.1, 0.1), colour='#ffd35c', role=NOCOL, faces='nsew')
    shell(m, 'pl_stucco', 5, 4, h + 0.3, h + 2.9, {'n': [(0.7, 1.7, h + 1.3, h + 2.1, 'dark'), (3.0, 4.0, h + 1.3, h + 2.1, 'dark')]}, colour='#f3e6c8', depth=0.1)
    m.box('wo_steel', (0, 0, h + 2.9), (5.6, 4.6, 0.25), colour='#b3433a')
    core(m, w, d, 0, h)
    m.box('wo_steel', (0, d / 2 + 0.35, 0.95), (w - 1.6, 0.6, 0.08), colour='#dfe3dc', role=NOCOL)
    sign(m, 'tonight', (4.6, d / 2 + 1.55), (-4.6, d / 2 + 1.55), h + 0.34, height=1.4)
    sign(m, 'drivein', (-4.6, -d / 2 - 1.55), (4.6, -d / 2 - 1.55), h + 0.34, height=1.4)
    for x in (-w / 2 - 0.4, w / 2 + 0.4):
        for y in (-d / 2 - 1.1, d / 2 + 1.1):
            bar(m, (x, y, -0.4), (x, y, h), 0.14, '#efe8d8')
    return m


def drive_in(world):
    """The Stardust Drive-In between Anvil Street and Cactus Row: a place to park up
    together, day or night. In from Anvil Street, out on the same side."""
    s = Site(world, 'Dry Flats/Stardust Drive-In')
    m = Mesh()
    up = lambda x, y, z=0.0: (x, y, plan.height(x, y) + 0.2 + z)
    field = Polygon([(577, 214), (700, 214), (700, 262), (672, 284), (604, 284), (577, 262)])
    dirt(m, field, '#c2bcb0', 5, lift=0.17, cell=8)
    for x in (590, 688):                                        # drives to the street, over the verge
        m.poly('wo_concrete', box(x - 4, 209.0, x + 4, 219), lambda u, v: plan.height(u, v) + 0.2, '#8d8a86', cell=5)
    for k, (y, half) in enumerate(((264, 26), (253, 36), (242, 44), (231, 50))):
        n = int(half * 2 / 6.2)                                 # low earth humps tilt the cars up to the screen
        x = np.linspace(638 - half, 638 + half, 9)
        for a, b in zip(x, x[1:]):
            if y == 231 and abs((a + b) / 2 - 638) < 16:
                continue                                        # the snack bar stands here
            prof = ((y - 2.6, 0.0), (y + 0.8, 0.42), (y + 2.0, 0.42), (y + 3.6, 0.0))
            for (y0, z0), (y1, z1) in zip(prof, prof[1:]):
                m.quad('wo_dirt', up(a, y0, z0), up(b, y0, z0), up(b, y1, z1), up(a, y1, z1), (a / 10, y0 / 10, b / 10, y1 / 10), '#a8a093' if z1 >= z0 else '#cdc4b4')
        for j in range(n + 1):                                  # a speaker post between every two cars
            q = 638 - half + 2 * half * j / n
            if y == 231 and abs(q - 638) < 17:
                continue
            x_, y_, z = up(q, y + 1.6)
            m.box('plain', (x_, y_, z), (0.09, 0.09, 1.5), colour='#e9e3d4' if j % 2 else '#7fb5b0', role=NOCOL, faces='nsew')
            m.box('plain', (x_, y_, z + 1.2), (0.4, 0.18, 0.28), colour='#4c5a66', role=NOCOL)
    for points in ([(590, 212), (590, 232), (586, 246), (596, 258), (640, 259), (680, 258), (690, 246), (688, 230), (688, 212)], [(590, 230), (600, 236.5), (640, 237.4), (676, 236.5), (688, 230)],
                   [(588, 246), (604, 247.8), (640, 248.2), (676, 247.8), (689, 246)]):
        streaks_on(m, points, 0.205, '#5e503e', 0.5, 1.8, 0.9)
    s.ground('wo_drivein_ground', m)
    s.put('wo_drivein_screen', screen_tower(), 638, 282.5, 0, foot=(31, 6), colour='#e8e2d0', lift=0.0)
    s.put('wo_drivein_bar', snack_bar(), 638, 226, 0, z=plan.height(638, 230) + 0.25, foot=(13, 6.5), colour='#d9b45a', light=lamp('#ffd9a0', 1.4, 12, (0, 4.6, 3)))
    world.footprints.append((field, '#d9cbb0'))
    m = Mesh()                                                  # marquee on the street, ticket hut, fence, lights
    x, y, z = up(597.5, 213.6)
    for e in (-3.6, 3.6):
        m.box('wo_steel', (x + e, y, z - 0.6), (0.5, 0.5, 8.6), colour='#b3433a', grade=(0.7, 1))
    m.box('wo_steel', (x, y, z + 3.2), (9.0, 0.6, 3.9), colour='#2b3266', role=NOCOL)
    for turn in (1, -1):
        sign(m, 'drivein', (x - 4.3 * turn, y - 0.3 * turn), (x + 4.3 * turn, y - 0.3 * turn), z + 5.2, height=1.6, out=0.06)
        sign(m, 'tonight', (x - 4.3 * turn, y - 0.3 * turn), (x + 4.3 * turn, y - 0.3 * turn), z + 3.5, height=1.4, out=0.06)
    star = Polygon([((1.7 if k % 2 == 0 else 0.68) * np.array((math.sin(k * math.pi / 5), math.cos(k * math.pi / 5)))) + (2, 2) for k in range(10)])
    for turn in (1, -1):
        painted(m, (x - 2 * turn, y - 0.1 * turn), (x + 2 * turn, y - 0.1 * turn), z + 7.4, [(star, '#ffd35c')], 0.0 + 0.05)
    for k in range(15):                                         # bulbs round the board
        for zz in (3.2, 7.02):
            m.box('plain', (x - 4.4 + k * 8.8 / 14, y, z + zz), (0.14, 0.8, 0.14), colour='#ffe9a8', role=NOCOL)
    x, y, z = up(584.4, 220)
    hut = Mesh()
    shell(hut, 'pl_stucco', 2.4, 2.4, -0.8, 2.6, {'e': [(0.5, 1.9, 1.0, 2.0, 'office_lit')], 's': [(0.6, 1.8, 1.0, 2.0, 'office_lit')]}, colour='#b9d4cc', depth=0.08)
    hut.box('wo_steel', (0, 0, 2.6), (3.4, 3.4, 0.25), colour='#b3433a', role=NOCOL)
    core(hut, 2.4, 2.4, -0.5, 2.6)
    m.add(hut, (x, y, z))
    r = np.random.default_rng(23)
    for points in ([(577, 214), (577, 262), (604, 285), (622, 285)], [(654, 285), (672, 285), (700, 262), (700, 214)], [(605, 213.6), (682, 213.6)]):      # board fence
        for a, b in zip(points, points[1:]):
            n = max(1, round(math.dist(a, b) / 7))
            q = np.linspace(a, b, n + 1)
            for c, e in zip(q, q[1:]):
                z = min(plan.height(*c), plan.height(*e))
                tone = ('#8fb5ac', '#dcd3bd', '#7fa39c', '#c9c2ae')[r.integers(4)]
                k = r.random()
                for f, g in ((c, e), (e, c)):
                    m.wall('wo_wood', f, g, z - 0.3, z + 1.7, (k, 0, k + 2.7, 0.78), tone, SOLID if f is c else NOCOL, grade=(0.68, 1))
    posts = [(626, 238.6), (650, 238.6)]
    for q in posts:
        m.tube('wo_wood', [up(*q, -0.5), up(*q, 4.4)], 0.09, 5, '#a98e6e', caps=False)
    string_lights(m, [up(631.2, 230.8, 3.3), up(626, 238.6, 4.3), up(650, 238.6, 4.3), up(644.8, 230.8, 3.3)], '#ffdf9a')
    s.ground('wo_drivein_things', m)
    for k, (x, y) in enumerate(((629, 234.6), (633.6, 236), (642.4, 236), (647, 234.6))):
        world.place('wo_parasol' if k % 2 else 'wo_picnic_table', (x, y, plan.height(x, y) + 0.2), 25 * k, s.group)
    for name, x, y, t in (('pickup_grey', 632, 252.6, 180), ('sedan_navy', 644.4, 252.6, 0), ('suv_sand', 619.6, 263.4, 0), ('hatchback_red', 650.6, 263.4, 0), ('wo_car4', 607.4, 252.5, 0),
                          ('wo_car1', 663, 241.4, 0), ('sedan_silver', 613.4, 241.5, 0), ('wo_dumpster', 647.8, 224, 90), ('wo_crates', 630, 223, 10)):
        world.prop(name, x, y, plan.height(x, y) + (0.33 if y > 240 else 0.2), t)
    for x, y, k in ((581, 217, 0), (603, 216.2, 1), (609, 216.4, 2), (676, 216.2, 0), (695, 217, 1), (599, 287, 2), (678, 287, 0)):
        world.prop(('fan_palm', 'agave', 'agave')[k], x, y, plan.height(x, y) + 0.15, x * 13, 1.0 if k == 0 else 1.4)
    world.model('wo_footlight', Mesh().box('plain', (0, 0, 0), (1.1, 0.5, 0.4), colour='#3a3f45').box('plain', (0, 0.05, 0.4), (0.9, 0.4, 0.06), colour='#fff2cc', role=NOCOL))
    for x in (629.5, 638, 646.5):                               # footlights: the picture shows at night
        world.place('wo_footlight', (x, 279.6, plan.height(x, 279.6) + 0.17), 0, s.group, light=lamp('#ffe0b0', 1.0, 12, (0, 0.8, 5.0)))
    world.markers['drivein'] = (638, 245, plan.height(638, 245) + 0.3, 0)
    world.markers['drivein.tickets'] = (588.4, 220, plan.height(588.4, 220) + 0.3, 270)


def pipeline(world):
    """The old water main along Eastline Road: a riveted pipe on saddles that dives
    into the ridge the freeway tunnel runs through, with gum trees behind it and boards for those driving in."""
    s = Site(world, 'Port/Water main')
    x = 926.0
    for part, (y0, y1) in enumerate(((-628, -346), (-176, 186))):
        m = Mesh()
        n = round((y1 - y0) / 19)
        y = np.linspace(y0, y1, n + 1)
        z = plan.height(np.full(n + 1, x), y) + 1.75
        tone = '#7f9f98' if part else '#a99284'
        down = [(x, y0 - 3, z[0] - 1.2), (x, y0 - 3.2, z[0] - 4)], [(x, y1 + 3, z[-1] - 1.2), (x, y1 + 3.2, z[-1] - 4)]
        m.tube('wo_steel', [*down[0][::-1], *zip(np.full(n + 1, x), y, z), *down[1]], 0.95, 9, tone, SOLID, caps=False)
        for k in range(n + 1):
            m.box('wo_concrete', (x, y[k], z[k] - 2.6), (2.3, 0.7, 2.0), colour='#cfc8ba', faces='nsewt', grade=(0.6, 1))
            if k % 2:
                m.tube('wo_steel', [(x, y[k] - 0.12, z[k]), (x, y[k] + 0.12, z[k])], 1.08, 9, '#5f6f6c')
        c, zc = y[n // 2] + 7, z[n // 2]
        for a in range(8):                                      # a valve wheel on top
            p, q = (np.array((x + 0.55 * math.cos(t), c + 0.55 * math.sin(t), zc + 1.75)) for t in (a * math.pi / 4, (a + 1) * math.pi / 4))
            bar(m, p, q, 0.09, '#b3433a')
        bar(m, (x, c, zc + 0.8), (x, c, zc + 1.75), 0.14, '#b3433a')
        s.ground(f'wo_water_main_{part + 1}', m)
        for k in range(int((y1 - y0) // 31)):
            v = y0 + 12 + k * 31 + (k * 7 % 5) * 2
            world.prop('gum_tree', 934 + (k * 5 % 4) * 2.2, v, plan.height(934, v), k * 77, 0.85 + 0.08 * (k % 4))
        weeds(world, [(923.6, y0), (923.6, y1)], 7, 240 + part, lift=0.0)
    for k, (key, y, tone) in enumerate((('drivein', -470, '#2b3266'), ('diner', 40, '#a98a68'))):
        s.put(f'wo_eastline_board_{k}', pylon(key, tone, 11, 5.0), 936, y, 8, lift=0)


def scrapyard(world):
    s = Site(world, 'Dry Flats/Big Lou Scrap')
    area = box(712, 217, 858, 279)
    m = Mesh()
    dirt(m, area.buffer(4), '#c9b6a0', 6, lift=0.20)
    s.ground('wo_scrap_ground', m)
    r = np.random.default_rng(61)
    clear = [box(776, 214, 792, 262), Point(815, 247).buffer(13), box(716, 219, 742, 238)]      # way in, crane, office
    lanes = shapely.union_all(clear)
    for y in (275, 270.5, 262, 257.5, 249, 244.5, 236, 231.5, 223, 219.5):
        for x in np.arange(717, 856, 5.4):
            if lanes.intersects(Point(x, y).buffer(2.2)) or r.random() < 0.16 or (abs(x - 757) < 3):
                continue
            z = plan.height(x, y) + 0.17
            if r.random() < 0.62:
                k = r.integers(4)
                world.prop(f'wo_crushed{k}', x, y, z, 90 * r.integers(1) + r.normal(0, 4))
                if r.random() < 0.3:
                    world.prop(f'wo_crushed{(k + 1) % 4}', x, y, z + 0.68 * (3 + k % 3), r.normal(0, 4))
            else:
                world.prop('wo_wreck_' + ('blocks', 'burnt', 'hood', 'van', 'saloon')[r.integers(5)], x, y, z, r.normal(0, 9) + 180 * r.integers(2))
    s.put('wo_scrap_crane', scrap_crane(), 812, 247, 150, lift=0.17)
    m = Mesh()                                                  # heap under the grab
    c = np.array((812, 247)) + rot2(150) @ (13, 0.35)
    for k in range(46):
        a, q = r.random() * math.tau, 4.6 * r.random() ** 0.7
        z = plan.height(*c) + 0.1 + max(0, 2.6 - q * 0.62)
        m.box('wo_steel', (c[0] + q * math.cos(a), c[1] + q * math.sin(a), z - 0.4), (0.6 + 1.6 * r.random(), 0.4 + r.random(), 0.3 + 0.6 * r.random()), r.random() * 180,
              ('#a07a64', '#8b8f8d', '#b08a78', '#7d6a5c', '#c2a27c')[k % 5], NOCOL)
    drum(m, 'plain', *c, plan.height(*c) - 0.5, plan.height(*c) + 1.9, 4.4, 12, '#5a4a40', roof='#6b584a', dome=0.6, r1=1.4)
    s.ground('wo_scrap_heap', m)
    m = Mesh()                                                  # office: a hut and half a container
    shell(m, 'wo_wood', 8, 4.6, -0.8, 3.0, {'s': [(1.0, 2.0, 0.05, 2.1, 'door_wood'), (3.0, 5.4, 1.0, 2.2, 'office_lit')], 'e': [(1.2, 3.2, 1.0, 2.2, 'boarded')]}, colour='#d9cdb8', depth=0.1)
    m.quad('wo_sheet', (-4.4, -2.9, 2.85), (4.4, -2.9, 2.85), (4.4, 2.6, 3.6), (-4.4, 2.6, 3.6), colour='#bfa392')
    sign(m, 'scrap', (-3.6, -2.75), (3.6, -2.75), 2.95, height=1.75)
    core(m, 8, 4.6, 0, 3)
    s.put('wo_scrap_office', m, 730, 229, 0, foot=(8, 4.6), colour='#a89880', light=lamp(offset=(0, -4, 3)), lift=0.2)
    m = Mesh()                                                  # the fence is roofing sheet nailed to posts
    line = LineString([(713, 217.5), (857, 217.5), (857, 278.5), (713, 278.5), (713, 217.5)]).difference(box(778, 210, 790, 222))
    for piece in shapely.get_parts(line):
        n = int(piece.length // 2.6)
        for k in range(n):
            a, b = (np.array(piece.interpolate(q / n, normalized=True).coords[0]) for q in (k, k + 1))
            if math.dist(a, b) < 1.5:
                continue
            z = min(plan.height(*a), plan.height(*b))
            tone = ('#c9ad9c', '#aab5b0', '#b89a88', '#cfc8ba', '#9fb0ba')[r.integers(5)]
            m.wall('wo_sheet', a, b, z - 0.3, z + 2.3 + 0.5 * r.random(), (k * 0.31, 0.5, k * 0.31 + 0.5, 1.0), tone, grade=(0.62, 1.0))
    for x in (777.5, 790.5):
        z = plan.height(x, 217.5)
        m.box('wo_wood', (x, 217.5, z - 0.5), (0.4, 0.4, 5.6), colour='#a98a68')
    z = plan.height(784, 217.5)
    m.box('wo_wood', (784, 217.5, z + 4.7), (13.6, 0.3, 0.35), colour='#a98a68', role=NOCOL)
    sign(m, 'scrap', (780, 217.3), (788, 217.3), z + 2.95 + 0.0, height=1.7)
    s.ground('wo_scrap_fence', m)
    scatter(world, ['wo_tyres', 'wo_drum_rust', 'wo_weeds1', 'wo_tyres'], area.buffer(-2), 46, 62, lanes, lift=0.17, scale=(0.9, 1.1))
    world.markers['scrapyard'] = (784, 212, plan.height(784, 212) + 0.3, 0)


def roadside_bar():
    """The Dry Well: board walls, a tin roof, a deep porch facing south."""
    m = Mesh()
    w, d, h = 20, 11, 3.6
    front = [(9.2, 10.9, 0.3, 2.6, 'door_wood'), (1.4, 3.6, 1.2, 2.5, 'home_lit'), (4.6, 6.8, 1.2, 2.5, 'home_curtain'), (13.0, 15.2, 1.2, 2.5, 'home_lit'), (16.2, 18.4, 1.2, 2.5, 'home_curtain')]
    side = [(2.4, 4.4, 1.3, 2.5, 'home_curtain'), (6.6, 8.4, 1.3, 2.5, 'boarded')]
    shell(m, 'wo_wood', w, d, -1.5, h, {'s': front, 'e': side, 'w': side, 'n': [(3, 4.1, 0.3, 2.4, 'door'), (8, 9.6, 1.6, 2.5, 'louvre')]}, colour='#d6b79c', depth=0.12)
    x, y = w / 2, d / 2
    m.prism('wo_wood', box(-x, -y - 0.05, x, -y + 0.35), h, h + 2.2, 'wo_wood', '#c98f7c', '#c98f7c')     # false front
    m.prism('wo_wood', box(-4.6, -y - 0.05, 4.6, -y + 0.35), h + 2.2, h + 3.4, 'wo_wood', '#c98f7c', '#c98f7c')
    m.box('wo_wood', (0, -y + 0.15, h + 3.4), (9.6, 0.7, 0.16), colour='#efe0c4', role=NOCOL)
    for e in (-7.3, 7.3):
        m.box('wo_wood', (e, -y + 0.15, h + 2.2), (5.4, 0.7, 0.16), colour='#efe0c4', role=NOCOL)
    roof_sheet(m, (x + 0.4, y + 0.6, h), (-x - 0.4, y + 0.6, h), (-x - 0.4, -y + 0.35, h + 1.6), (x + 0.4, -y + 0.35, h + 1.6), '#c2a38f')
    for e in (-1, 1):
        tri = [(e * x, -y + 0.3, h), (e * x, y, h), (e * x, -y + 0.3, h + 1.6)]
        m.tris('wo_wood', tri, [(0, 0), (4, 0), (0, 0.6)], '#c9aa90')
    core(m, w, d, -1, h)
    m.box('wo_wood', (0, -y - 1.6, 0.1), (w + 0.6, 3.2, 0.18), colour='#c9a683')
    m.box('wo_wood', (0, -y - 1.6, -1.2), (w + 0.4, 3.0, 1.3), colour='#8d7358')
    m.box('wo_wood', (0, -y - 3.5, -0.4), (3.2, 0.6, 0.54), colour='#c9a683')
    roof_sheet(m, (-x - 0.6, -y - 3.5, 2.75), (x + 0.6, -y - 3.5, 2.75), (x + 0.6, -y, 3.45), (-x - 0.6, -y, 3.45), '#b9a294', 0.1)
    for e in np.linspace(-x + 0.1, x - 0.1, 7):
        bar(m, (e, -y - 3.05, 0.2), (e, -y - 3.05, 2.85), 0.17, '#d9bd9c', 'wo_wood')
    for a, b in ((-x + 0.1, -2), (2, x - 0.1)):
        for zz in (0.7, 1.15):
            bar(m, (a, -y - 3.05, zz), (b, -y - 3.05, zz), 0.1, '#d9bd9c', 'wo_wood')
        m.box('plain', ((a + b) / 2, -y - 3.05, 0.2), (b - a, 0.12, 1.0), role=COL)
    for e in (-7.5, -4.6, 5.5):                                 # benches and barrels on the porch
        m.box('wo_wood', (e, -y - 0.5, 0.62), (1.7, 0.45, 0.07), colour='#b58f68', role=NOCOL)
        for q in (-0.7, 0.7):
            m.box('wo_wood', (e + q, -y - 0.5, 0.28), (0.1, 0.4, 0.34), colour='#8d7358', role=NOCOL)
    for e in (8.4, 2.6):
        drum(m, 'wo_wood', e, -y - 0.7, 0.28, 1.15, 0.36, 9, '#b58f68', NOCOL, roof='#8d7358')
    sign(m, 'bar', (-4.3, -y - 0.05), (4.3, -y - 0.05), h + 0.75, height=2.4)
    for k in range(7):                                          # bulbs along the false front
        e = -4.4 + k * 8.8 / 6
        m.box('plain', (e, -y - 0.35, h + 3.2), (0.16, 0.16, 0.16), colour='#ffe6a0', role=NOCOL)
    m.box('wo_steel', (5, 2, h + 0.9), (1.8, 1.6, 0.9), colour='#b9b2a6', role=NOCOL)
    return m


def water_tower():
    """An old farm water tower on six legs, 26 m."""
    m = Mesh()
    leg = [(4.6 * math.cos(k * math.tau / 6), 4.6 * math.sin(k * math.tau / 6)) for k in range(6)]
    top = [(x * 0.72, y * 0.72) for x, y in leg]
    for (x, y), (u, v) in zip(leg, top):
        m.box('wo_concrete', (x, y, -0.8), (1.2, 1.2, 1.2), colour='#d6cfc2')
        bar(m, (x, y, 0.3), (u, v, 17), 0.36, '#b5a092')
        m.box('plain', (x * 0.95, y * 0.95, 0), (0.6, 0.6, 5), role=COL)
    for k in range(6):
        j = (k + 1) % 6
        for t0, t1 in ((0.02, 0.36), (0.36, 0.68), (0.68, 0.98)):
            def at(i, t):
                return (leg[i][0] * (1 - 0.28 * t), leg[i][1] * (1 - 0.28 * t), 0.3 + 16.7 * t)
            bar(m, at(k, t0), at(j, t1), 0.09, '#a08c80', sides=3)
            bar(m, at(j, t0), at(k, t1), 0.09, '#a08c80', sides=3)
            bar(m, at(k, t1), at(j, t1), 0.18, '#a08c80')
    drum(m, 'wo_steel', 0, 0, 14.8, 17, 0.6, 18, '#b9a799', NOCOL, roof=None, r1=4.9, dirt=False)
    drum(m, 'wo_steel', 0, 0, 17, 23, 4.9, 18, '#e3d6c4', NOCOL, roof='#c49684', dome=2.8, dirt=False)
    for z in (17, 20, 22.8):
        drum(m, 'plain', 0, 0, z, z + 0.16, 5.0, 18, '#a58c7e', NOCOL, roof=None, dirt=False)
    m.poly('wo_steel', Point(0, 0).buffer(5.9, 5).difference(Point(0, 0).buffer(4.8, 5)), 17.0, '#9c8c80', NOCOL)
    rails_round(m, 0, 0, 17.05, 5.85, 16)
    m.tube('wo_steel', [(0, 0, -0.5), (0, 0, 15)], 0.35, 8, '#b9a799')
    for s in (-0.25, 0.25):
        bar(m, (4.7, s, 0), (5.2, s, 23), 0.05, '#8f8278')
    m.tube('wo_steel', [(0, 0, 25.6), (0, 0, 27.4)], 0.06, 5, '#6b6460')
    return m


def farmhouse():
    """Left to the wind: two storeys of bare boards, a sagging porch, a hole in the roof. Its ground floor is open."""
    m = Mesh()
    w, d, h = 10.5, 8.5, 5.6
    front = [(4.6, 5.8, 0.4, 2.6, None), (1.2, 2.5, 1.2, 2.7, 'boarded'), (7.6, 8.9, 1.2, 2.7, None), (1.2, 2.4, 3.7, 5.0, 'dark'), (4.6, 5.8, 3.7, 5.0, 'boarded'), (7.7, 8.9, 3.7, 5.0, 'home')]
    side = [(1.4, 2.6, 1.2, 2.7, None), (5.6, 6.8, 1.2, 2.7, 'boarded'), (3.4, 4.6, 3.7, 5.0, 'dark')]
    shell(m, 'wo_wood', w, d, -1.2, h, {'s': front, 'e': side, 'w': side, 'n': [(2, 3.2, 0.4, 2.5, None), (6, 7.2, 1.2, 2.7, 'boarded')]}, colour='#d3cabb', depth=0.12, pane=SOLID)
    x, y = w / 2, d / 2
    m.box('wo_wood', (0, 0, 0.2), (w - 0.1, d - 0.1, 0.18), colour='#a4937e')
    m.box('wo_wood', (0, 0, 3.1), (w - 0.1, d - 0.1, 0.12), colour='#96866f')
    m.box('wo_wood', (0.6, 1.0, 0.38), (0.12, 5.6, 2.72), colour='#c4b8a4')
    m.box('wo_brick', (-x + 0.9, 1.0, -0.5), (1.1, 1.5, 9.6), colour='#dccfc4')
    m.box('wo_wood', (-2.4, -1.8, 0.38), (1.5, 0.8, 0.75), 24, '#a98a68')
    m.box('wo_wood', (3.6, 2.6, 0.38), (1.8, 0.8, 0.5), 8, '#8a9080')
    ridge = h + 3.0
    for s in (-1, 1):
        a, b, c, e = ((s * v[0], s * v[1], v[2]) for v in ((-x - 0.4, -y - 0.4, h - 0.2), (x + 0.4, -y - 0.4, h - 0.2), (x + 0.4, 0, ridge - (0.35 if s > 0 else 0)), (-x - 0.4, 0, ridge - (0 if s > 0 else 0.35))))
        if s > 0:                                               # the hole: roof in two pieces, rafters showing
            a, b, c, e = map(np.array, (a, b, c, e))
            p, q = 0.52, 0.76
            m.quad('wo_wood', a, a + (b - a) * p, e + (c - e) * p, e, colour='#a5917e')
            m.quad('wo_wood', a + (b - a) * q, b, c, e + (c - e) * q, colour='#a5917e')
            lo0, lo1, hi0, hi1 = a + (b - a) * p, a + (b - a) * q, e + (c - e) * p, e + (c - e) * q
            m.quad('wo_wood', lo0, lo1, lo1 + (hi1 - lo1) * 0.35, lo0 + (hi0 - lo0) * 0.25, colour='#a5917e')
            for k in (0.55, 0.61, 0.67, 0.73):
                bar(m, a + (b - a) * k, e + (c - e) * k, 0.12, '#7d6a54', 'wo_wood')
        else:
            m.quad('wo_wood', a, b, c, e, colour='#a5917e')
    for s in (-1, 1):
        m.tris('wo_wood', [(s * x, -s * y, h), (s * x, s * y, h), (s * x, 0, ridge - 0.1)], [(0, 0), (3.3, 0), (1.6, 1.1)], '#c4b8a4')
    m.box('wo_wood', (0, -y - 1.2, -1.2), (w, 2.4, 1.54), colour='#b09b80')
    m.box('wo_wood', (0, -y - 2.7, -0.4), (2.0, 0.6, 0.62), colour='#a08a70')
    for k, e in enumerate((-x + 0.2, -1.9, 1.9, x - 0.2)):
        bar(m, (e, -y - 2.2, 0.3), (e + (0.25 if k == 3 else 0), -y - 2.2, 2.85 - (0.55 if k == 3 else 0)), 0.16, '#c4b8a4', 'wo_wood')
    m.quad('wo_wood', (-x - 0.3, -y - 2.6, 2.85), (x + 0.3, -y - 2.6, 2.25), (x + 0.3, -y, 3.2), (-x - 0.3, -y, 3.45), colour='#9c8874', role=NOCOL)
    return m


def barn():
    """A leaning barn with open doors both ends."""
    m = Mesh()
    w, d, h = 10, 15, 4.6
    gate = [(3.0, 7.0, 0, 3.9, None)]
    side = [(3, 4.2, 1.8, 2.8, 'boarded'), (9, 10.2, 1.8, 2.8, None)]
    shell(m, 'wo_wood', w, d, -1.2, h, {'s': gate, 'n': gate, 'e': side, 'w': side}, colour='#c9907c', depth=0.12, pane=SOLID)
    x, y = w / 2, d / 2
    for s in (-1, 1):                                           # a gambrel roof
        a = [(s * (x + 0.4), h - 0.2), (s * x * 0.62, h + 2.2), (0, h + 3.5)]
        for p, q in zip(a, a[1:]):
            m.quad('wo_sheet', *((p[0], -s * v, p[1]) if k < 2 else (q[0], -s * v, q[1]) for k, v in enumerate((y + 0.5, -y - 0.5, -y - 0.5, y + 0.5))), colour='#c2a38f')
        face = [(-x, h), (x, h), (x * 0.62, h + 2.2), (0, h + 3.4), (-x * 0.62, h + 2.2)]
        pts = [(u * (1 if s < 0 else -1), s * y, z) for u, z in face]
        for k in range(1, 4):
            m.tris('wo_wood', [pts[0], pts[k], pts[k + 1]], [(p[0] / 2.56, -p[2] / 2.56) for p in (pts[0], pts[k], pts[k + 1])], '#c08a76')
    for s in (-1, 1):                                           # doors swung out
        m.quad('wo_wood', (s * 2.0, -y - 0.05, 0.05), (s * 3.7, -y - 1.1, 0.05), (s * 3.7, -y - 1.1, 3.8), (s * 2.0, -y - 0.05, 3.8), colour='#c08a76')
    for k in range(5):
        m.tube('wo_wood', [(-3.6 + (k % 2) * 1.4, 1.5 + (k // 2) * 1.5, 0.6), (-2.4 + (k % 2) * 1.4, 1.5 + (k // 2) * 1.5, 0.6)], 0.62, 9, '#e0c68c', SOLID)
    return m


def hangar():
    """A round-roofed hangar, open to the runway in the south."""
    m = Mesh()
    w, d, r = 24, 20, 12.0
    n = 10
    a = np.linspace(0, math.pi, n + 1)
    arc = [(r * math.cos(t), 1.6 + 6.6 * math.sin(t)) for t in a]
    for (x0, z0), (x1, z1) in zip(arc, arc[1:]):
        s = math.hypot(x1 - x0, z1 - z0) / 5.12
        k = (x0 / r + 1) * 3
        m.quad('wo_sheet', (x0, -d / 2, z0), (x0, d / 2, z0), (x1, d / 2, z1), (x1, -d / 2, z1), (0, k, d / 5.12, k + s), '#c9cfca')
    for s in (-1, 1):
        p, q = ((r * s, -s * d / 2), (r * s, s * d / 2))
        facade(m, 'wo_concrete', p, q, -1.5, 1.6, (), '#dcd6ca', dirt=1.2)
        for k in range(4):
            y = -d / 2 + 0.2 + k * (d - 0.4) / 3                # ribs
            for (x0, z0), (x1, z1) in zip(arc[: n // 2 + 1], arc[1:n // 2 + 1]):
                bar(m, (s * x0 * 0.985, y, z0 - 0.08), (s * x1 * 0.985, y, z1 - 0.08), 0.22, '#8c9698')
    back = [(-r, 1.6)] + [(-x, z) for x, z in arc[1:-1]] + [(r, 1.6)]
    facade(m, 'wo_sheet', (r, d / 2), (-r, d / 2), -1.5, 1.6, [(3, 4.1, 0, 1.6, None)], '#b9c4c0', dirt=1.2)
    for (x0, z0), (x1, z1) in zip(back, back[1:]):
        q = [(x1, d / 2, 1.6), (x0, d / 2, 1.6), (x0, d / 2, z0), (x1, d / 2, z1)]
        t = [(p[0] / 5.12, -p[2] / 5.12) for p in q]
        m.tris('wo_sheet', [q[k] for k in (0, 1, 2, 0, 2, 3)], [t[k] for k in (0, 1, 2, 0, 2, 3)], '#b9c4c0')
    for s in (-1, 1):                                           # doors slid to the sides, and the arch above
        m.quad('wo_sheet', (s * 12, -d / 2 - 0.25, 0), (s * 7.6, -d / 2 - 0.25, 0), (s * 7.6, -d / 2 - 0.25, 5.2), (s * 12, -d / 2 - 0.25, 5.2), colour='#d3a08c')
    for (x0, z0), (x1, z1) in zip(back, back[1:]):
        if min(z0, z1) > 5.2 or max(z0, z1) > 5.4:
            q = [(x0, -d / 2, 5.2), (x1, -d / 2, 5.2), (x1, -d / 2, max(5.2, z1)), (x0, -d / 2, max(5.2, z0))]
            m.tris('wo_sheet', [q[k] for k in (0, 1, 2, 0, 2, 3)], [(q[k][0] / 5.12, -q[k][2] / 5.12) for k in (0, 1, 2, 0, 2, 3)], '#c9cfca')
    m.quad('wo_concrete', (-12, -10, 0.03), (12, -10, 0.03), (12, 10, 0.03), (-12, 10, 0.03), colour='#cfcbc2')
    sign(m, 'airfield', (-5.6, -d / 2 - 0.05), (5.6, -d / 2 - 0.05), 5.45, height=1.5)
    m.box('wo_wood', (-9, 8.6, 0.03), (4, 1.0, 0.95), colour='#b99a72')
    m.box('wo_steel', (9.4, 8.2, 0.03), (1.4, 0.7, 1.8), colour='#c98f80')
    m.box('wo_steel', (7.6, 8.2, 0.03), (1.0, 0.7, 1.1), colour='#c98f80')
    m.box('plain', (0, 1, 7.6), (3, 0.3, 0.12), colour='#fff0c8', role=NOCOL)
    return m


def windsock():
    m = Mesh()
    m.tube('plain', [(0, 0, -0.5), (0, 0, 7.2)], [0.09, 0.05], 6, '#e6e2d6')
    m.box('plain', (0, 0, 0), (0.25, 0.25, 6), role=COL)
    p = np.array([(0.15, 0, 7.0), (0.8, 0.1, 6.95), (1.5, 0.25, 6.8), (2.2, 0.45, 6.55), (2.8, 0.65, 6.2)])
    rad = (0.42, 0.38, 0.33, 0.27, 0.2)
    for k in range(4):
        m.tube('plain', p[k:k + 2], rad[k:k + 2], 9, '#e88a4c' if k % 2 == 0 else '#f0ece0', caps=False)
    return m


def airstrip(world):
    s = Site(world, 'Dry Flats/Hollow Creek Airfield')
    x0, y0, w, d, turn = plan.LOTS['airstrip']

    def at(u, v):
        return tuple(np.array((x0, y0)) + rot2(turn) @ (u, v))
    lot = plan.lot_polygon('airstrip')
    m = Mesh()
    dirt(m, lot.buffer(8), '#ead7ba', 12, lift=0.17, cell=8)
    strip_ = affinity.translate(affinity.rotate(box(-184, -18, 184, 4), turn, origin=(0, 0)), x0, y0)
    dirt(m, strip_, '#c9b498', 3, lift=0.20, cell=8)
    z = plan.height(x0, y0) + 0.235
    for u in np.arange(-150, 151, 25):                          # faded dashes, number bars at the ends
        q = [at(u - 5, -7.4), at(u + 5, -7.4), at(u + 5, -6.7), at(u - 5, -6.7)]
        m.quad('plain', *[(*p, z) for p in q], colour='#d9cdb8', role=NOCOL)
    for e in (-176, 172):
        for k in range(6):
            q = [at(e, -15.5 + k * 3.0), at(e + 7, -15.5 + k * 3.0), at(e + 7, -14.2 + k * 3.0), at(e, -14.2 + k * 3.0)]
            m.quad('plain', *[(*p, z) for p in q], colour='#d9cdb8', role=NOCOL)
    for u in np.arange(-180, 181, 30):                          # half tyres painted white mark the edges
        for v in (-19, 5):
            p = at(u, v)
            m.box('plain', (*p, z - 0.1), (0.9, 0.3, 0.4), turn, '#efeadc', NOCOL)
    s.ground('wo_airstrip_ground', m)
    gx, gy = at(-60, 18.5)
    s.put('wo_hangar', hangar(), gx, gy, turn, foot=(24, 20), colour='#a3aca8', light=lamp('#ffe3b0', 1.4, 12, (0, -4, 6)), lift=0.18)
    hut = Mesh()
    shell(hut, 'wo_wood', 7, 5, -0.8, 2.9, {'s': [(0.8, 1.8, 0.05, 2.1, 'door_wood'), (2.8, 6.0, 1.0, 2.2, 'office')], 'w': [(1.2, 3.6, 1.0, 2.2, 'office_lit')], 'e': [(1.2, 3.6, 1.0, 2.2, 'office')]}, colour='#dfe0d2', depth=0.1)
    hut.box('wo_steel', (0, 0, 2.9), (8, 6.4, 0.22), colour='#c49684')
    bar(hut, (3, 2, 3), (3, 2, 9), 0.08, '#8a8c8a')
    core(hut, 7, 5, 0, 2.9)
    s.put('wo_airfield_hut', hut, *at(-34, 20), turn, foot=(7, 5), colour='#b9b7a4', lift=0.18)
    s.put('wo_light_plane', light_plane(), *at(-60, 16), turn - 90, lift=0.21)
    s.put('wo_light_plane_blue', light_plane('#e4e9ea', '#5f84a6'), *at(-14, 12), turn - 62, lift=0.18)
    s.put('wo_windsock', windsock(), *at(8, 24), turn, lift=0.1)
    s.put('wo_airfield_sign', pylon('airfield', '#b9a48c', 6.5, 2.2), 708, 551, 0, lift=0.05)
    for k in range(9):
        u, v = -41 + (k % 3) * 0.75, 14 + (k // 3) * 0.75
        x, y = at(u, v)
        world.prop('wo_drum_rust' if k % 4 == 1 else 'wo_drum_blue', x, y, plan.height(x, y) + 0.17, k * 40)
    x, y = at(-26, 14)
    world.prop('wo_car4', x, y, plan.height(x, y) + 0.17, 20)
    x, y = at(120, 21)
    world.prop('wo_wreck_van', x, y, plan.height(x, y) + 0.15, 70)
    scatter(world, ['wo_weeds0', 'wo_weeds1', 'wo_scrub0'], lot.buffer(6), 90, 72, shapely.union_all([strip_, Point(at(-45, 18)).buffer(28), plan.carriageways()]))
    px, py = at(-60, 4)
    world.markers['airfield'] = (px, py, plan.height(px, py) + 0.3, (360 - turn) % 360)


def power_line(world, points, every=34.0):
    """Poles beside a road with sagging wires."""
    s = Site(world, 'Dry Flats/Power line')
    line = LineString(points)
    n = int(line.length // every)
    m, before = Mesh(), None
    for k in range(n + 1):
        t = k / n
        p, q = (line.interpolate(v, normalized=True) for v in (max(0, t - 0.01), min(1, t + 0.01)))
        a = math.atan2(q.y - p.y, q.x - p.x)
        c = line.interpolate(t, normalized=True)
        z = plan.height(c.x, c.y)
        world.prop('wo_pole', c.x, c.y, z, math.degrees(a) + 90)
        side = np.array((-math.sin(a), math.cos(a)))
        now = [(*(np.array((c.x, c.y)) + side * v), z + 8.45) for v in (-1.2, -0.5, 0.5, 1.2)]
        if before:
            for u, v in zip(before, now):
                f = np.linspace(0, 1, 5)[:, None]
                w = np.array(u) * (1 - f) + np.array(v) * f
                w[:, 2] -= 0.9 * np.sin(f[:, 0] * math.pi)
                m.tube('plain', w, 0.022, 3, '#26282a', caps=False)
        before = now
    s.ground('wo_power_wires', m)


def overgrowth(world):
    """Weeds along the fences and walls of the port and Eastworks, and skips in their corners."""
    for k, line in enumerate(([(533.5, -613.2), (700, -613.2)], [(722, -613.2), (886, -613.2)], [(886, -584), (886, -432)], [(762, -585), (845, -585)],
                              [(735, -432), (885, -432)], [(534.8, -300), (534.8, -408), (770, -408)], [(775.2, -404), (775.2, -290)], [(710, -242), (884, -242)],
                              [(710, -196), (788, -196)], [(633.6, -48), (633.6, 58)], [(636.6, 84), (636.6, 114)], [(671.8, -36), (671.8, -48.8), (732, -48.8)], [(778.6, -48), (778.6, 40)],
                              [(671, -165), (671, -87), (779, -87), (779, -165), (696, -165)], [(802, 58), (802, 20)], [(802, 165), (802, 108)],
                              [(885, 172), (885, 82), (862, 82)], [(802, -136), (802, -87)], [(850, -72), (885, -72)], [(558, 96), (558, 172)])):
        weeds(world, line, 2.2 if k < 9 else 1.8, 200 + k)
    for x, y, turn, name in ((628, 53, 90, 'skip_yellow'), (632, 95, 90, 'dumpster'), (623.4, -10, 90, 'dumpster'), (623.4, 26, 90, 'dumpster'), (689, 36, 90, 'skip_blue'),
                             (774, -20, 90, 'skip_yellow'), (818, 30, 0, 'skip_blue'), (872, 112, 20, 'skip_yellow'), (566, 104, 90, 'dumpster'), (566, 152, 90, 'dumpster'),
                             (806, -98, 90, 'skip_blue'), (706, 150, 10, 'skip_yellow'), (770, -470, 90, 'skip_yellow'), (735, -441, 90, 'skip_blue'), (763, 164, 90, 'dumpster'),
                             (545, -48.0, 0, 'dumpster'), (674, -90, 90, 'dumpster')):
        world.prop('wo_' + name, x, y, plan.height(x, y) + YARD, turn)


def motel():
    """The Desert Rose: nine rooms under one long porch, an office at the end with its
    window to the road. The third room stands open and empty."""
    m = Mesh()
    w, d, h = 46, 7.5, 3.2
    front, step, x0 = [], 4.4, 6.4
    for k in range(9):
        x = x0 + k * step
        front += [(x + 0.4, x + 1.4, 0, 2.15, None if k == 2 else 'door', ('#d98f80', '#8fb5ac')[k % 2]) if k != 2 else (x + 0.4, x + 1.4, 0, 2.15, None),
                  (x + 2.0, x + 3.8, 0.9, 2.1, ('home_curtain', 'home_lit', 'home_curtain', 'home')[k % 4])]
    front += [(0.7, 1.8, 0, 2.3, 'door_glass'), (2.4, 5.6, 0.7, 2.4, 'shop')]
    back = even(w, 9, 0.8, 1.7, 2.3, ['home'], margin=1)
    shell(m, 'pl_stucco', w, d, -2, h, {'s': front, 'n': back, 'w': [(2, 5.4, 0.7, 2.4, 'shop')]}, colour='#f3dcc0', dirt=0.9, depth=0.14, pane=SOLID)
    a, b = -w / 2 + x0 + 2 * step, -w / 2 + x0 + 3 * step       # the open room, solid all round it
    for u0, u1 in ((-w / 2, a), (b, w / 2)):
        core(m, u1 - u0, d, -1, h, at=((u0 + u1) / 2, 0))
    for u, v in ((a, b), (b, a)):
        s = 1 if u < v else -1
        m.wall('pl_stucco', *(((u, d / 2), (u, -d / 2)) if s > 0 else ((u, -d / 2), (u, d / 2))), 0, h, colour='#c9b89a', grade=(0.6, 0.9))
    m.wall('wo_steel', (a, d / 2 - 0.16), (b, d / 2 - 0.16), 0, h, colour='#b3a284', role=NOCOL, grade=(0.6, 0.9))
    m.box('wo_wood', ((a + b) / 2, 0, -0.2), (b - a, d - 0.2, 0.23), colour='#8d7a66', faces='t')
    m.box('wo_steel', ((a + b) / 2, 0, h - 0.1), (b - a, d, 0.05), colour='#8a7d68', role=NOCOL, faces='b')
    m.box('wo_wood', (b - 1.2, 1.6, 0.03), (1.9, 2.1, 0.3), colour='#7d6a54')
    m.box('plain', (b - 1.2, 1.6, 0.33), (1.8, 2.0, 0.22), 3, '#c9bfae', NOCOL)
    m.box('wo_wood', (a + 0.6, 2.6, 0.03), (0.6, 1.4, 0.8), colour='#a08468')
    m.box('plain', ((a + b) / 2, 0, h - 0.2), (0.4, 0.4, 0.1), colour='#fff0c8', role=NOCOL)
    y = -d / 2
    m.box('wo_concrete', (0, y - 1.0, -1), (w + 0.4, 2.0, 1.04), colour='#d8d2c6')
    roof_sheet(m, (-w / 2 - 0.4, y - 2.1, 2.75), (w / 2 + 0.4, y - 2.1, 2.75), (w / 2 + 0.4, y + 0.1, 3.25), (-w / 2 - 0.4, y + 0.1, 3.25), '#c98f80', 0.12)
    m.quad('plain', (-w / 2, y, 3.05), (w / 2, y, 3.05), (w / 2, y - 2.0, 2.6), (-w / 2, y - 2.0, 2.6), colour='#b0a48e', role=NOCOL)
    roof_sheet(m, (w / 2 + 0.4, d / 2 + 0.4, h), (-w / 2 - 0.4, d / 2 + 0.4, h), (-w / 2 - 0.4, y, h + 0.5), (w / 2 + 0.4, y, h + 0.5), '#b9ada0')
    m.box('wo_steel', (0, y - 0.02, h), (w + 0.4, 0.2, 1.0), colour='#e9cfae', role=NOCOL, faces='nsewt')
    for u in np.linspace(-w / 2 + 0.2, w / 2 - 0.2, 11):
        bar(m, (u, y - 1.9, 0), (u, y - 1.9, 2.8), 0.12, '#f0e8d6')
    for k in range(9):                                          # a chair and a number by the doors, coolers behind
        x = -w / 2 + x0 + k * step
        sign(m, f'n{k % 8 + 1}', (x + 0.75, y), (x + 1.05, y), 2.25, out=0.03)
        if k % 3 != 2:
            m.box('plain', (x + 2.8, y - 0.6, 0.35), (0.5, 0.5, 0.06), colour='#8fb5ac', role=NOCOL)
            m.box('plain', (x + 2.8, y - 0.36, 0.41), (0.5, 0.06, 0.5), colour='#8fb5ac', role=NOCOL)
            for e in (-0.2, 0.2):
                m.box('plain', (x + 2.8 + e, y - 0.6, 0.04), (0.05, 0.45, 0.32), colour='#d9d6cc', role=NOCOL)
        m.box('wo_steel', (x + 2.9, d / 2 + 0.25, 0.9), (0.7, 0.45, 0.5), colour='#cfd0c8', role=NOCOL)
    sign(m, 'motel', (-w / 2 + 0.4, y - 0.1), (-w / 2 + 5.9, y - 0.1), h + 0.15, height=1.1)
    return m


def last_gas():
    """A filling station that ran dry: a board shop, a leaning canopy, two old pumps."""
    m = Mesh()
    front = [(1.0, 2.1, 0, 2.2, None), (3.0, 6.4, 0.8, 2.3, 'boarded'), (7.4, 9.4, 0.8, 2.3, 'boarded')]
    w, d, h = 10.4, 6.4, 3.3
    shell(m, 'pl_stucco', w, d, -1.6, h, {'s': front, 'e': [(1.5, 3.5, 0.9, 2.2, 'sash_dirty')], 'w': [(2.5, 4.5, 0.9, 2.2, 'boarded')]}, colour='#d9cfb4', depth=0.16, pane=SOLID)
    m.box('wo_concrete', (0, 0, -1), (w - 0.1, d - 0.1, 1.03), colour='#9a9186', faces='t')
    m.box('wo_steel', (0, -0.05, h), (w + 0.4, d + 0.5, 0.2), colour='#b08a78')
    m.box('wo_steel', (0, -d / 2 - 0.05, h + 0.2), (w + 0.4, 0.25, 1.1), colour='#c98f80', role=NOCOL)
    sign(m, 'lastgas', (-4.2, -d / 2 - 0.18), (4.2, -d / 2 - 0.18), h + 0.2, height=1.05, out=0.05)
    for x, y, s, t, c in ((-1.2, 1.6, (4.2, 0.7, 1.0), 0, '#a98a68'), (3.6, 1.2, (0.9, 1.9, 1.7), 12, '#8f9594'), (2.2, -1.4, (0.8, 0.6, 0.4), 33, '#c9ad84')):
        m.box('wo_wood', (x, y, 0.03), s, t, c)
    roof_sheet(m, (-4.2, -11.4, 3.55), (4.2, -11.4, 3.3), (4.2, -d / 2, 3.35), (-4.2, -d / 2, 3.45), '#c9b8a4', 0.3)
    m.quad('plain', (-4.2, -d / 2, 3.1), (4.2, -d / 2, 3.0), (4.2, -11.4, 2.98), (-4.2, -11.4, 3.2), colour='#8f8370', role=NOCOL)
    for x, top in ((-3.6, 3.4), (3.6, 3.1)):
        m.box('wo_steel', (x, -10.6, -0.6), (0.26, 0.26, top + 0.6), 0, '#d8cfbc')
    m.box('wo_concrete', (0, -8.2, -0.5), (6, 1.2, 0.68), colour='#cfc6b6')
    for x, c in ((-1.4, '#c98476'), (1.4, '#d8cfbc')):
        m.box('wo_steel', (x, -8.2, 0.18), (0.62, 0.5, 1.35), colour=c)
        m.box('plain', (x, -8.2, 1.53), (0.5, 0.42, 0.42), colour='#e6e0cc', role=NOCOL)
        m.tube('plain', [(x + 0.36, -8.2, 1.2), (x + 0.62, -8.2, 0.7), (x + 0.4, -8.2, 0.35)], 0.03, 4, '#26282a', caps=False)
    return m


def wire_fence(m, points, high=1.25, every=7.0, seed=1):
    """Posts and two wires along a country road; here and there one leans."""
    r = np.random.default_rng(seed)
    line = LineString(points)
    n = int(line.length // every)
    top = []
    for k in range(n + 1):
        p = line.interpolate(k / n, normalized=True)
        z, dx, dy = plan.height(p.x, p.y), *(r.normal(0, 0.10, 2) if r.random() > 0.12 else r.normal(0, 0.45, 2))
        top.append((np.array((p.x, p.y, z)), np.array((p.x + dx, p.y + dy, z + high))))
        m.tube('wo_wood', [(p.x, p.y, z - 0.3), top[-1][1]], 0.075, 3, '#a08a72', NOCOL, caps=False)
    for (a, b), (c, e) in zip(top, top[1:]):
        for t in (0.5, 0.92):
            m.tube('plain', [a + (b - a) * t, c + (e - c) * t], 0.014, 3, '#8a8278', NOCOL, caps=False)


def verge(road, start, stop, out):
    """Points along a stretch of a named road (shares of its length), `out` metres to its left."""
    line = LineString(plan.curve(next(q['points'] for q in plan.ROADS if q['name'] == road), 6.0)[:, :2])
    points = []
    for t in np.linspace(start, stop, max(2, round(line.length * (stop - start) / 12))):
        a, b, c = (np.array(line.interpolate(v, normalized=True).coords[0]) for v in (t, max(0, t - 0.004), min(1, t + 0.004)))
        d = (c - b) / np.linalg.norm(c - b)
        points.append(tuple(a + np.array((-d[1], d[0])) * out))
    return points


def shade_hangar():
    """An open tin roof for two planes, with drums and a crate of parts."""
    m = lean_to(24, 10, 4.6, 7, back=True, wall='#c4c9bd', roof='#c9b8a4')
    m.quad('wo_concrete', (-12, -5, 0.03), (12, -5, 0.03), (12, 5, 0.03), (-12, 5, 0.03), colour='#c4beb2', role=NOCOL)
    return m


def roadside(world):
    """The motel at the edge of town, the dry filling station, wire fences and what
    people left beside Dust Road."""
    def put(spots):
        for name, x, y, t in spots:
            world.prop('wo_' + name, x, y, plan.height(x, y) + 0.17, t)
    s = Site(world, 'Dry Flats/Desert Rose Motel')
    x, y = 558, 268
    m = Mesh()
    dirt(m, box(532, 240, 566, 297), '#d8c8b0', 5, lift=0.18)
    apron(m, box(543.5, 246.5, 552, 292), '#8d8b86', 6, lift=0.02)      # tired asphalt with a bay for each room
    for k in range(10):
        bay = LineString([(548.6, 249.2 + k * 4.4), (551.6, 249.2 + k * 4.4)]).buffer(0.06, cap_style='flat')
        m.poly('plain', bay, lambda x, y: plan.height(x, y) + YARD + 0.05, '#e3dfd2', role=NOCOL)
    bed(world, m, 540.2, 249, 542.2, 262, 61)
    bed(world, m, 540.2, 268, 542.2, 284, 62)
    s.ground('wo_motel_ground', m)
    for v, k in ((252, 0), (259.5, 1), (271, 2), (281, 0)):
        world.prop(f'wo_cactus{k}', 541.2, v, plan.height(541.2, v) + YARD + 0.15, v * 7)
    for k, v in enumerate((255, 262.5, 271)):                   # the picnic corner under parasols
        world.place('wo_parasol', (535.6, v, plan.height(535.6, v) + 0.17), 15 * k, s.group)
    s.put('wo_motel', motel(), x, y, 270, z=front_height(x, y, 270, 46, 9) + 0.02, foot=(46, 7.5), colour='#d9a08c', light=lamp('#ffd2a0', 1.3, 12, (-14, -6, 3)))
    s.put('wo_motel_sign', pylon('motel', '#8fb5ac', 6.5, 6.5), 536, 291, 90, lift=0.1)
    put([('car1', 549.6, 286.6, 178), ('van', 549.2, 273.4, 2), ('car3', 549.7, 260.2, 181), ('car5', 549.5, 251.4, 3), ('wreck_hood', 569, 252, 95), ('dumpster', 566, 293, 90), ('pallets', 565, 246, 10), ('skip_blue', 540, 243, 20)])
    world.markers['motel'] = (549, 288, plan.height(549, 288) + 0.3, 90)

    s = Site(world, 'Dry Flats/Last Chance Gas')
    x, y, t = 738, 446, -6
    m = Mesh()
    dirt(m, affinity.translate(affinity.rotate(box(-15, -21, 15, 9), t, origin=(0, 0)), x, y), '#d8c8b0', 5, lift=0.18)
    s.ground('wo_gas_ground', m)
    s.put('wo_last_gas', last_gas(), x, y, t, z=front_height(x, y, t, 10, 20) + 0.05, foot=(10.4, 6.4), colour='#b9a48c')
    put([('wreck_burnt', 726, 445, 60), ('wreck_blocks', 750, 440, 100), ('tyres', 731, 449, 0), ('drum_rust', 744.8, 443, 0), ('drum_rust', 745.6, 443.6, 0), ('dead_tree', 754, 449, 0)])
    world.markers['last_gas'] = (736, 434, plan.height(736, 434) + 0.3, 0)

    s = Site(world, 'Dry Flats/Dust Road')
    m = Mesh()
    lines = [verge('Dust Road', a, b, out) for a, b, out in ((0.03, 0.22, 7.5), (0.26, 0.36, 8), (0.44, 0.52, -7), (0.56, 0.78, 8), (0.82, 0.97, 8), (0.05, 0.13, -7.5))]
    lines += [verge('Trailer Track', a, b, out) for a, b, out in ((0.12, 0.42, -7), (0.5, 0.72, 7))] + [verge('Airfield Track', 0.2, 0.75, -7)]
    drive = box(733, 284, 751, 312)                             # the way in to Cactus Row
    for k, points in enumerate(lines):
        for piece in shapely.get_parts(LineString(points).difference(drive)):
            wire_fence(m, piece.coords, seed=k)
    s.ground('wo_wire_fences', m)
    s.put('wo_dust_billboard', pylon('brewery', '#a98a68', 11, 3.4), 566, 405, 40, lift=0)
    s.put('wo_dust_billboard2', pylon('storage', '#a98a68', 11, 3.4), 908, 306, 285, lift=0)
    # the water tower's foot: pump house, trough, a mesh fence with a hole in it
    s = Site(world, 'Dry Flats/Old farm')
    m = Mesh()
    flat = lambda x, y: plan.height(x, y)
    fence(m, [(861, 372), (861, 357), (876, 357), (876, 373), (861, 373)], flat, 1.8, barbed=False, gaps=[box(867, 355, 869, 359)], colour='#d9c4b0')
    z = plan.height(872, 369)
    hut = Mesh()
    shed(hut, 3.4, 2.8, 2.4, 0.7, '#b9c0b0', '#c49684', {'s': [(1.1, 2.1, 0, 2.0, 'door_wood')]}, plinth=0.3, sink=-0.8, over=0.25)
    m.add(hut, (872.8, 369.6, z + 0.1), 200)
    m.tube('wo_steel', [(871.4, 368.4, z + 0.5), (868, 364.4, z + 0.5), (868, 364, z + 1.6)], 0.14, 6, '#b9a799')
    dirt(m, box(858, 354, 879, 376), '#d8c8b0', 4, lift=0.12)
    s.ground('wo_tower_foot', m)

    s = Site(world, 'Dry Flats/Hollow Creek Airfield')
    x0, y0, *_, turn = plan.LOTS['airstrip']

    def at(u, v):
        return tuple(np.array((x0, y0)) + rot2(turn) @ (u, v))
    s.put('wo_shade_hangar', shade_hangar(), *at(-96, 20), turn, foot=(24, 10), colour='#b9b7a4', lift=0.18)
    s.put('wo_light_plane_red', light_plane('#efe6cf', '#c98a2c'), *at(-101, 18), turn - 92, lift=0.22)
    s.put('wo_avgas', flat_tank(6, 1.1, '#e6e2d6', 0.7), *at(-41, 24), turn, foot=(6, 2.2), colour='#c9c6b8', lift=0.18)
    m = Mesh()                                                  # benches, a grill and edge lamps by the hut
    for k, u in enumerate(np.arange(-170, 171, 20)):
        p = at(u, 6.4)
        z = plan.height(*p) + 0.2
        m.box('plain', (*p, z), (0.12, 0.12, 0.35), turn, '#8a8c8a', NOCOL)
        m.box('plain', (*p, z + 0.35), (0.2, 0.2, 0.16), turn, '#ffe9a8', NOCOL)
    for u, v in ((-31, 15.6), (-37, 15.6)):
        p = at(u, v)
        z = plan.height(*p) + 0.18
        m.box('wo_wood', (*p, z + 0.42), (2.2, 0.45, 0.07), turn, '#b58f68', NOCOL)
        for e in (-0.8, 0.8):
            m.box('wo_wood', (*at(u + e, v), z), (0.1, 0.4, 0.42), turn, '#8d7358', NOCOL)
    wire_fence(m, [at(-185, 28), at(-112, 28)], seed=20)
    wire_fence(m, [at(20, 28), at(186, 28), at(186, -26)], seed=21)
    s.ground('wo_airfield_bits', m)
    for name, u, v, t in (('van', -48, 14, 95), ('cabin_white', -20, 22, turn), ('crates', -84, 17, 0), ('cable_drum', -80, 22, 0), ('tote', -45, 21, 0), ('tyres', -72, 11, 0),
                          ('wreck_burnt', 60, 24, 140), ('box20_grey', -112, 20, 80), ('pallets', -76, 26, 0), ('crates', -73.5, 24, 30)):
        p = at(u, v)
        world.prop('wo_' + name, *p, plan.height(*p) + 0.17, t)
    # junk and small gardens between the homes on Cactus Row
    put([('van', 805.5, 336.5, 92), ('tote', 698, 362, 0), ('cable_drum', 734, 327, 50), ('timber', 803, 356, 85), ('wreck_saloon', 812, 367, 30), ('skip_yellow', 815, 336, 80),
         ('cactus0', 673, 352.5, 0), ('cactus1', 760, 366, 0), ('cactus2', 796, 366, 0), ('dead_tree', 716, 372, 0), ('dead_tree', 803, 326, 0), ('tyres', 687, 340.8, 0), ('crates', 779, 340.6, 0)])


def night(world):
    """Light where people meet after dark, and pools of it where they would rather not be seen."""
    floods(world, 'Port/Quay', [(702, -661.3, 4.6), (614, -661.3, 4.6), (797, -661.3, 4.6), (640, -686, 4.6), (760, -686, 4.6)], '#ffe2b0')
    floods(world, 'Port/Freight', [(662.5, -558, 4.6), (741, -531, 4.6), (742, -486.5, 4.6), (788, -513, 4.6), (606, -568.5, 4.2)], '#ffe2b0')
    floods(world, 'Eastworks', [(587, -13, 4.6), (587, 13, 4.6), (561, -23, 4.6), (587, 39, 4.6), (642.5, -66, 4.2), (690, 40, 4.2), (770, 66, 4.2), (812, 140, 4.2)])
    floods(world, 'Dry Flats', [(543, 266, 4.2), (612, 378, 4.2), (700, 351.6, 4.2), (765, 351.6, 4.2)])


def flats(world):
    trailer_park(world)
    drive_in(world)
    scrapyard(world)
    airstrip(world)
    power_line(world, [(536, 334), (584, 383), (606, 397), (680, 418), (694, 420), (740, 414), (800, 391), (846, 338), (874, 304), (888, 262), (890, 222)])
    s = Site(world, 'Dry Flats/The Dry Well')
    m = Mesh()
    lot = Polygon([(603, 338), (662, 336), (664, 402), (640, 398), (612, 392)])
    dirt(m, lot, '#e0cdb0', 6, lift=0.19)
    s.ground('wo_bar_ground', m)
    s.put('wo_bar', roadside_bar(), 634, 362, 180, z=plan.height(634, 370) + 0.2, foot=(20, 11), colour='#b08a70', light=lamp('#ffcf90', 1.6, 12, (0, -8, 3)))
    s.put('wo_bar_sign', pylon('bar', '#c98f7c', 8.0, 8.5), 655, 397, 25, lift=0.1)
    for k, (x, y, t) in enumerate(((612, 383, 80), (618, 384, 95), (629, 387, 88), (644, 388, 100), (652, 384, 70))):
        world.prop(f'wo_car{(k * 2 + 1) % 6}', x, y, plan.height(x, y) + 0.18, t)
    for x, y, n in ((621, 352, 'wo_crates'), (624, 353, 'wo_drum_blue'), (640, 353, 'wo_pallets'), (646, 356, 'wo_tyres')):
        world.prop(n, x, y, plan.height(x, y) + 0.17, x * 7)
    world.markers['bar'] = (634, 376, plan.height(634, 376) + 0.3, 180)

    s = Site(world, 'Dry Flats/Old farm')
    s.put('wo_farm_water_tower', water_tower(), 868, 364, 10, foot=Point(0, 0).buffer(5, 4), colour='#b9a799', lift=0)
    zf = max(plan.height(610 + a, 478 + b) for a in (-5, 5) for b in (-5, 5))
    s.put('wo_farmhouse', farmhouse(), 610, 478, 14, z=zf - 0.15, foot=(10.5, 8.5), colour='#a39a88')
    zb = max(plan.height(640 + a, 492 + b) for a in (-4, 4) for b in (-7, 7))
    s.put('wo_barn', barn(), 640, 492, 160, z=zb - 0.1, foot=(10, 15), colour='#a8796a')
    m = Mesh()
    dirt(m, Polygon([(596, 455), (668, 462), (690, 476), (660, 512), (600, 504)]), '#e0cdb0', 9, lift=0.14)
    r = np.random.default_rng(81)
    posts = [(590, 450), (620, 446), (655, 452), (688, 466)]    # a broken paddock fence
    line = LineString(posts)
    for k in range(int(line.length // 3)):
        a, b = (np.array(line.interpolate(3.0 * q).coords[0]) for q in (k, k + 1))
        za, zb2 = plan.height(*a), plan.height(*b)
        bar(m, (*a, za - 0.4), (a[0] + r.normal(0, 0.12), a[1], za + 1.25), 0.14, '#b3a48e', 'wo_wood')
        for high in (0.5, 1.0):
            if r.random() < 0.78:
                bar(m, (*a, za + high), (*b, zb2 + high - (0.45 if r.random() < 0.15 else 0)), 0.1, '#b3a48e', 'wo_wood')
    s.ground('wo_farm_yard', m)
    for x, y, n, t in ((624, 464, 'wo_wreck_burnt', 30), (655, 484, 'wo_wreck_blocks', 110), (598, 490, 'wo_tyres', 0), (629, 480, 'wo_crates', 20)):
        world.prop(n, x, y, plan.height(x, y) + 0.14, t)
    world.markers['farmhouse'] = (611.5, 468, plan.height(611.5, 468) + 0.3, 346)

    # open country: scrub, rocks and the odd wreck, off roads and lots
    wild = plan.DISTRICTS['Dry Flats'].union(box(530, 222, 712, 300)).intersection(box(531, 222, 940, 690))
    keep = shapely.union_all([plan.taken(), box(708, 212, 862, 284), lot, Point(610, 478).buffer(11), Point(640, 492).buffer(12), box(858, 354, 879, 376),
                              box(530, 238, 570, 299), DRIVE_IN.buffer(1), box(721, 424, 757, 457)])
    scatter(world, ['wo_scrub0', 'wo_scrub1', 'wo_scrub1', 'wo_weeds0', 'wo_weeds1'], wild, 1050, 91, keep, lift=0.0, scale=(0.7, 1.6))
    scatter(world, ['wo_rock0', 'wo_rock1', 'wo_rock2'], wild, 120, 92, keep.buffer(2), lift=-0.1, scale=(0.4, 2.2))
    scatter(world, ['wo_cactus0', 'wo_cactus1', 'wo_cactus2'], wild, 130, 94, keep.buffer(2), lift=0.0, scale=(0.7, 1.25))
    scatter(world, ['wo_dead_tree'], wild, 26, 95, keep.buffer(3), lift=0.0, scale=(0.8, 1.4))
    scatter(world, ['wo_wreck_burnt', 'wo_wreck_blocks', 'wo_wreck_saloon'], wild, 7, 93, keep.buffer(4), lift=0.0, scale=(1, 1))


def build(world):
    make_props(world)
    port_quay(world)
    port_yards(world)
    port_life(world)
    eastworks(world)
    back_streets(world)
    overgrowth(world)
    flats(world)
    roadside(world)
    pipeline(world)
    night(world)
    world.cameras.update({
        'port_lane': ('620 -659 =4.9 760 -659 =7', 18), 'port_quay': ('585 -690 =5.1 700 -692 =9', 16), 'port_gate': ('714 -600 =5.2 714 -660 =8', 9),
        'port_air': ('650 -340 +80 670 -480 +4', 9), 'forge_street': ('655 30 +1.7 600 130 +8', 16), 'third_street': ('655 -66 +1.7 590 -80 +4', 10),
        'drive_in': ('622 226 +2.2 640 282 +7', 18), 'motel': ('540 245 +1.7 554 275 +2', 18), 'cactus_row': ('690 346.5 +1.7 740 348 +2', 9), 'dry_well': ('640 390 +1.7 634 366 +3', 19)})
