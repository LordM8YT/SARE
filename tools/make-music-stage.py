"""Build the music stage in content/music-stage/: a festival stage whose
lights follow the song, to play, copy and change.

Everything here is made by this script, song and video too, so it is all CC0.
It needs Python and NumPy, and FFmpeg to pack the song and the video.

Run from the project root:  python tools/make-music-stage.py
"""
from __future__ import annotations

import json
import math
import struct
import subprocess
import wave
from pathlib import Path

import numpy as np

PACK = Path(__file__).resolve().parents[1] / "content/music-stage"

PINK, VIOLET, BLUE, CYAN, WHITE = (
    (1.0, 0.08, 0.42), (0.55, 0.12, 1.0), (0.1, 0.3, 1.0), (0.05, 0.85, 1.0), (1.0, 0.95, 0.85))
# Material: colour, see-through. The MUSIC_ ones follow a part of the song.
MATERIALS = {
    "Grass": ((0.1, 0.17, 0.08), False),
    "Floor": ((0.16, 0.16, 0.18), False),
    "Stage": ((0.07, 0.07, 0.08), False),
    "Metal": ((0.32, 0.33, 0.36), False),
    "Speaker": ((0.03, 0.03, 0.035), False),
    "VIDEO_SCREEN": ((0.01, 0.01, 0.015), False),
    "MUSIC_BASS": (PINK, False),
    "MUSIC_LOW": (VIOLET, False),
    "MUSIC_HIGH": (CYAN, False),
    "MUSIC_TREBLE": (WHITE, False),
    "MUSIC_BASS_BEAM": (PINK, True),
    "MUSIC_LOW_BEAM": (VIOLET, True),
    "MUSIC_HIGH_BEAM": (CYAN, True),
}


# Lamps stand on these: east, north.
POLES = [(-14.5, -3), (14.5, -3), (-14.5, -14), (14.5, -14)]


class Shape:
    """Triangles of one material. Coordinates are Blender's: east, north, up."""

    def __init__(self):
        self.places, self.normals, self.uvs, self.colours = [], [], [], []

    def face(self, corners, opacity=(1, 1, 1, 1)):
        a, b, c = (np.array(p, float) for p in corners[:3])
        normal = np.cross(b - a, c - a)
        normal /= np.linalg.norm(normal)
        uvs = [(0, 1), (1, 1), (1, 0), (0, 0)]
        for i in (0, 1, 2, 0, 2, 3):
            x, y, z = corners[i]
            self.places.append((x, z, -y))
            self.normals.append((normal[0], normal[2], -normal[1]))
            self.uvs.append(uvs[i])
            self.colours.append((1, 1, 1, opacity[i]))

    def box(self, low, high):
        (a, b, c), (d, e, f) = low, high
        self.face([(a, b, f), (d, b, f), (d, e, f), (a, e, f)])
        self.face([(a, e, c), (d, e, c), (d, b, c), (a, b, c)])
        self.face([(d, b, c), (d, e, c), (d, e, f), (d, b, f)])
        self.face([(a, e, c), (a, b, c), (a, b, f), (a, e, f)])
        self.face([(d, e, c), (a, e, c), (a, e, f), (d, e, f)])
        self.face([(a, b, c), (d, b, c), (d, b, f), (a, b, f)])

    def beam(self, lamp, end, width):
        """A cone of light that thins out on its way."""
        lamp, end = np.array(lamp, float), np.array(end, float)
        along = (end - lamp) / np.linalg.norm(end - lamp)
        side = np.cross(along, (0, 0, 1))
        side /= np.linalg.norm(side)
        up = np.cross(side, along)
        turns = [side * math.cos(t) + up * math.sin(t) for t in np.linspace(0, math.tau, 13)]
        for a, b in zip(turns, turns[1:]):
            self.face([lamp + a * 0.12, lamp + b * 0.12, end + b * width, end + a * width],
                      (0.3, 0.3, 0, 0))


def shapes() -> dict[str, dict[str, Shape]]:
    """Object name to its material and shape. The stage looks south, over the crowd."""
    world = {}

    def add(name, material):
        return world.setdefault(name, {}).setdefault(material, Shape())

    add("Ground", "Grass").face([(-70, -70, 0), (70, -70, 0), (70, 70, 0), (-70, 70, 0)])
    add("Floor", "Floor").box((-14, -22, 0), (14, 0, 0.06))
    add("Stage", "Stage").box((-13, 0, 0), (13, 10, 1.3))
    metal = add("Truss", "Metal")
    for x in (-13, 12.4):
        for y in (0.2, 9.2):
            metal.box((x, y, 0), (x + 0.6, y + 0.6, 11))
    for y in (0.2, 9.2):
        metal.box((-13, y, 10.6), (13, y + 0.6, 11.2))
    for x in (-13, 12.4):
        metal.box((x, 0.2, 10.6), (x + 0.6, 9.8, 11.2))
    # 16:9, its picture from the lower left corner.
    add("Screen frame", "Stage").box((-6.8, 8.75, 2.0), (6.8, 9.1, 9.9))
    add("NOCOL_Screen", "VIDEO_SCREEN").face(
        [(-6.4, 8.7, 2.35), (6.4, 8.7, 2.35), (6.4, 8.7, 9.55), (-6.4, 8.7, 9.55)])
    for side in (-1, 1):
        def across(low, high):
            return tuple(sorted((side * low, side * high)))
        for i in range(5):
            z = 2.1 + i * 1.6
            for (low, high), material in (((7.2, 8.9), "MUSIC_LOW"), ((9.2, 10.9), "MUSIC_BASS")):
                x0, x1 = across(low, high)
                add("NOCOL_Panels", material).box((x0, 8.6, z), (x1, 8.8, z + 1.35))
        x0, x1 = across(10.2, 12.0)
        for i in range(3):
            z = 1.3 + i * 1.7
            add("Speakers", "Speaker").box((x0, 1.0, z), (x1, 2.6, z + 1.6))
            add("NOCOL_Speaker lights", "MUSIC_BASS").box((x0 + 0.35, 0.93, z + 0.3), (x1 - 0.35, 1.0, z + 1.3))
    for i in range(12):
        x = -12 + i * 2 + 0.55
        add("NOCOL_Strobes", "MUSIC_TREBLE").box((x, 0.05, 10.72), (x + 0.9, 0.2, 11.08))
    for i in range(24):
        x = -12.8 + i * 1.07
        add("NOCOL_Edge", "MUSIC_HIGH").box((x, -0.06, 0.95), (x + 0.92, 0.02, 1.15))
    # The dance floor: a chequered pattern of all four.
    bands = ["MUSIC_BASS", "MUSIC_LOW", "MUSIC_HIGH", "MUSIC_LOW"]
    for i in range(10):
        for j in range(5):
            x, y = -10 + i * 2, -14 + j * 2
            add("NOCOL_Dance floor", bands[(i + 2 * j) % 4]).box(
                (x + 0.08, y + 0.08, 0.05), (x + 1.92, y + 1.92, 0.075))
    beams = ["BASS", "LOW", "HIGH", "BASS", "HIGH", "LOW", "BASS"]
    for i, band in enumerate(beams):
        x = -10.5 + i * 3.5
        add("NOCOL_Beams", f"MUSIC_{band}_BEAM").beam(
            (x, 0.1, 10.5), (x * 1.5, -17 - (i % 2) * 5, 0.3), 1.5)
    # A fan up from the back of the stage, and two crossing pairs from the
    # poles beside the floor. None may pass in front of the screen.
    for i in range(8):
        x = -11.2 + i * 3.2
        add("NOCOL_Beams", f"MUSIC_{('LOW', 'HIGH')[i % 2]}_BEAM").beam(
            (x, 9.6, 11.2), (x * 2.4, 13, 30), 1.3)
    for x, y in POLES:
        add("Poles", "Metal").box((x - 0.12, y - 0.12, 0), (x + 0.12, y + 0.12, 5))
        side = math.copysign(1, x)
        add("NOCOL_Beams", "MUSIC_BASS_BEAM").beam((x, y, 5.3), (side * -9, y + 9, 24), 1.4)
    add("Booth", "Stage").box((-2.2, 3.6, 1.3), (2.2, 4.6, 2.35))
    add("NOCOL_Booth front", "MUSIC_BASS").box((-2.0, 3.52, 1.5), (2.0, 3.6, 2.2))
    return world


def lamp(band: str) -> dict[str, dict[str, Shape]]:
    """A lamp with a glowing front, seen from every side."""
    body, glass = Shape(), Shape()
    body.box((-0.3, -0.3, -0.05), (0.3, 0.3, 0.15))
    glass.box((-0.25, -0.25, -0.45), (0.25, 0.25, -0.05))
    return {"NOCOL_Lamp": {"Metal": body, f"MUSIC_{band.upper()}": glass}}


def write_glb(path: Path, world: dict[str, dict[str, Shape]]):
    names = list(MATERIALS)
    data, views, accessors, meshes, nodes = b"", [], [], [], []

    def store(values, kind):
        nonlocal data
        array = np.array(values, "<f4")
        views.append({"buffer": 0, "byteOffset": len(data), "byteLength": array.nbytes})
        data += array.tobytes()
        accessor = {"bufferView": len(views) - 1, "componentType": 5126,
                    "count": len(array), "type": kind}
        if kind == "VEC3":
            accessor |= {"min": array.min(0).tolist(), "max": array.max(0).tolist()}
        accessors.append(accessor)
        return len(accessors) - 1

    for name, parts in world.items():
        meshes.append({"name": name, "primitives": [{
            "attributes": {"POSITION": store(shape.places, "VEC3"),
                           "NORMAL": store(shape.normals, "VEC3"),
                           "TEXCOORD_0": store(shape.uvs, "VEC2"),
                           "COLOR_0": store(shape.colours, "VEC4")},
            "material": names.index(material)} for material, shape in parts.items()]})
        nodes.append({"name": name, "mesh": len(meshes) - 1})
    document = {
        "asset": {"version": "2.0", "generator": "make-music-stage.py"},
        "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}],
        "nodes": nodes, "meshes": meshes, "accessors": accessors, "bufferViews": views,
        "buffers": [{"byteLength": len(data)}],
        "materials": [{"name": name, "doubleSided": True,
                       "alphaMode": "BLEND" if clear else "OPAQUE",
                       "pbrMetallicRoughness": {"baseColorFactor": [*colour, 1]}}
                      for name, (colour, clear) in MATERIALS.items()],
    }
    text = json.dumps(document, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 4)
    path.write_bytes(struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(data))
                     + struct.pack("<I4s", len(text), b"JSON") + text
                     + struct.pack("<I4s", len(data), b"BIN\0") + data)


def layout() -> dict:
    # Players arrive looking south, so the stage stands there, facing them.
    nodes = [{"id": 1, "name": "Stage", "asset": "self:stage.glb",
              "transform": {"position": [0, 0, 0], "rotation": [0, 0, 180], "scale": [1, 1, 1]}}]
    lamps = [(("bass", "low")[i // 2], x, y, 5.5) for i, (x, y) in enumerate(POLES)]
    lamps += [("high", x, 0.5, 10.5) for x in (-9, 9)] + [("bass", x, 0.5, 10.5) for x in (-4, 4)]
    lamps += [("low", x, 4.5, 10.5) for x in (-6, 6)] + [("treble", 0, 4.5, 10.5)]
    colours = {"bass": PINK, "low": VIOLET, "high": CYAN, "treble": WHITE}
    for i, (band, x, y, z) in enumerate(lamps):
        nodes.append({
            "id": i + 2, "name": f"Lamp {i + 1}", "asset": f"self:lamp-{band}.glb",
            "transform": {"position": [-x, -y, z], "rotation": [0, 0, 0], "scale": [1, 1, 1]},
            "light": {"color": list(colours[band]), "size": 1.6, "radius": 12.0,
                      "offset": [0, 0, -0.25], "music": band}})
    return {"format": "sare-world-layout", "version": 1, "next_id": len(nodes) + 1,
            "settings": {
                "hour": 23, "weather": "clear", "sky": [0.012, 0.01, 0.035], "brightness": 0.4,
                "look": {"exposure": 1.0, "contrast": 1.05, "saturation": 1.1, "warmth": 0.0,
                         "bloom": 1.6, "vignette": 0.15}}, "nodes": nodes}


def song(path: Path):
    """Thirty-two bars of house at 124 beats a minute; the end meets the start."""
    rate, tempo = 44100, 124
    beat = rate * 60 // tempo
    bars = 32
    length = beat * 4 * bars
    chance = np.random.default_rng(7)
    left, right = np.zeros(length), np.zeros(length)

    def put(sound, at, volume, side=0.0):
        """Mixes a sound in; what runs over the end goes on at the start."""
        where = (int(at) + np.arange(len(sound))) % length
        left[where] += sound * volume * min(1, 1 - side)
        right[where] += sound * volume * min(1, 1 + side)

    def time(seconds):
        return np.arange(int(rate * seconds)) / rate

    def note(number):
        return 440 * 2 ** ((number - 69) / 12)

    t = time(0.4)
    kick = np.sin(math.tau * (48 * t + 7 * (1 - np.exp(-t * 32)))) * np.exp(-t * 9)
    t = time(0.07)
    hat = np.diff(chance.standard_normal(len(t) + 2), 2) * np.exp(-t * 70)
    t = time(0.3)
    open_hat = np.diff(chance.standard_normal(len(t) + 2), 2) * np.exp(-t * 14)
    t = time(0.22)
    clap = np.diff(chance.standard_normal(len(t) + 1)) * np.exp(-t * 22)

    def saw(frequency, seconds, bright, fall):
        t = time(seconds)
        out = sum(np.sin(math.tau * frequency * k * t + k) / k * math.exp(-k / bright)
                  for k in range(1, 24) if frequency * k < 15000)
        return out * np.exp(-t * fall) * np.minimum(1, t * 400)

    chords = [(45, (57, 60, 64, 67)), (41, (57, 60, 65, 69)),
              (48, (55, 60, 64, 67)), (43, (55, 59, 62, 67))]
    for bar in range(bars):
        root, chord = chords[bar // 2 % 4]
        drums = 4 <= bar < 14 or bar >= 16
        full = 8 <= bar < 14 or bar >= 18
        start = bar * 4 * beat
        for step in range(16):
            at = start + step * beat / 4
            if drums and step % 4 == 0:
                put(kick, at, 0.85)
            if full and step % 4 == 2:
                put(open_hat, at, 0.11)
            if drums:
                put(hat, at, 0.05 if step % 2 else 0.08, 0.3 if step % 4 == 1 else -0.2)
            if full and step in (4, 12):
                put(clap, at, 0.22)
            if drums and step % 4 != 0:
                put(saw(note(root - 12 + (12 if step % 8 == 7 else 0)), 0.16, 4, 9), at, 0.28)
            if step in (0, 3, 6, 10, 12) and (full or bar % 4 > 1):
                for i, key in enumerate(chord):
                    put(saw(note(key), 0.35, 6 if full else 3, 8), at, 0.055, (i - 1.5) * 0.3)
            if bar >= 8 and step % 2 == 0:
                key = chord[(step // 2 * 3 + bar) % 4] + 12
                put(saw(note(key), 0.3, 5, 10), at, 0.05, 0.5 if step % 4 else -0.5)
        if not drums:
            for i, key in enumerate(chord):
                t = np.arange(beat * 4) / rate
                pad = np.sin(math.tau * note(key) * t) * np.sin(math.pi * t / t[-1]) ** 0.5
                put(pad, start, 0.07, (i - 1.5) * 0.4)
        if bar in (7, 15, 17):
            noise = chance.standard_normal(beat * 4) * np.linspace(0, 1, beat * 4) ** 2
            put(np.diff(noise, prepend=0), start, 0.09)
    sound = np.tanh(np.stack([left, right], 1) * 1.15)
    raw = path.with_suffix(".wav")
    with wave.open(str(raw), "wb") as file:
        file.setnchannels(2)
        file.setsampwidth(2)
        file.setframerate(rate)
        file.writeframes((sound / np.abs(sound).max() * 31000).astype("<i2").tobytes())
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-c:a", "libvorbis", "-q:a", "4",
                    "-metadata", "title=Night Shift", "-metadata", "artist=SARE", path], check=True)
    raw.unlink()


def visuals(path: Path):
    """Eight seconds of rings and rays that end where they began."""
    width, height, rate, seconds = 960, 540, 30, 8
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    x, y = (x - width / 2) / height, (y - height / 2) / height
    away, angle = np.hypot(x, y), np.arctan2(y, x)
    pink, cyan = np.array([255, 40, 160]), np.array([40, 210, 255])
    encoder = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
         f"{width}x{height}", "-r", str(rate), "-i", "-", "-c:v", "libvpx-vp9", "-crf", "36",
         "-b:v", "0", "-row-mt", "1", "-pix_fmt", "yuv420p", path], stdin=subprocess.PIPE)
    for frame in range(rate * seconds):
        turn = 2 * np.pi * frame / (rate * seconds)
        rings = np.clip(np.sin(9 / (away + 0.25) + 4 * turn), 0, 1) ** 4
        rays = np.clip(np.cos(6 * angle + turn + 3 * away * np.sin(turn)), 0, 1) ** 3
        light = (rings * 0.75 + rays * 0.35) * np.clip(away * 2.2, 0, 1)
        blend = (0.5 + 0.5 * np.sin(angle + 2 * turn))[..., None]
        picture = light[..., None] * (pink * blend + cyan * (1 - blend))
        encoder.stdin.write(np.clip(picture, 0, 255).astype(np.uint8).tobytes())
    encoder.stdin.close()
    if encoder.wait():
        raise SystemExit("FFmpeg could not write the video")


def main():
    (PACK / "music").mkdir(parents=True, exist_ok=True)
    write_glb(PACK / "stage.glb", shapes())
    for band in ("bass", "low", "high", "treble"):
        write_glb(PACK / f"lamp-{band}.glb", lamp(band))
    (PACK / "layout.json").write_text(json.dumps(layout(), indent=1) + "\n")
    (PACK / "content.json").write_text(json.dumps({
        "id": "music-stage", "name": "Music Stage", "version": "1.0.0", "license": "CC0-1.0",
        "author": "SARE contributors",
        "description": "A festival stage with lights that follow the music. Put your own songs in "
                       "its music folder, or copy the lights into your world.",
        "world": {"layout": "layout.json", "spawn": [0, 9, 0.1]}}, indent=2) + "\n")
    song(PACK / "music/Night Shift.ogg")
    visuals(PACK / "music/visuals.webm")


if __name__ == "__main__":
    main()
