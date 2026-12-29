"""Make the pictures inside a .glb small: players download them with every world.

    python tools/furniture/slim.py model.glb ...     # changes the files
"""
import io
import json
from pathlib import Path
import struct
import sys

from PIL import Image


def slim(path):
    data = Path(path).read_bytes()
    length = struct.unpack_from('<I', data, 12)[0]
    model, blob = json.loads(data[20:20 + length]), data[28 + length:]
    colours = {model['textures'][texture['index']]['source'] for material in model['materials']
               if (texture := material.get('pbrMetallicRoughness', {}).get('baseColorTexture'))}
    pictures = {image['bufferView']: number for number, image in enumerate(model.get('images', []))}
    out = bytearray()
    for number, view in enumerate(model['bufferViews']):
        start = view.get('byteOffset', 0)
        part = blob[start:start + view['byteLength']]
        if number in pictures:
            with Image.open(io.BytesIO(part)) as image:
                if pictures[number] not in colours:
                    # Bumps and gloss do not need to be as sharp as the colour.
                    image = image.convert('RGB')
                    image.thumbnail((512, 512))
                elif image.mode == 'RGB':
                    image = image.quantize(256, dither=Image.Dither.FLOYDSTEINBERG)
                small = io.BytesIO()
                image.save(small, 'PNG', optimize=True)
            part = min(part, small.getvalue(), key=len)
        out += bytes(-len(out) % 4)
        view.update(byteOffset=len(out), byteLength=len(part))
        out += part
    out += bytes(-len(out) % 4)
    model['buffers'] = [{'byteLength': len(out)}]
    text = json.dumps(model, separators=(',', ':')).encode()
    text += b' ' * (-len(text) % 4)
    Path(path).write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 28 + len(text) + len(out), len(text), b'JSON') + text +
                           struct.pack('<I4s', len(out), b'BIN\0') + out)


if __name__ == '__main__':
    for name in sys.argv[1:]:
        slim(name)
