"""Pack the SARE Interiors add-on into a ZIP that Blender installs:

    python tools/package-blender-addon.py [output folder]

Default output folder: native/target/packages."""
import pathlib
import sys
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'tools/blender/sare_interiors'
NAME = 'SARE-Interiors-Blender.zip'


def package(folder):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / NAME
    with zipfile.ZipFile(target, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(SOURCE.iterdir()):
            if path.suffix in {'.py', '.toml'}:
                archive.write(path, path.name)
        archive.write(ROOT / 'LICENSE', 'LICENSE')
    return target


if __name__ == '__main__':
    print(package(pathlib.Path(sys.argv[1]) if len(sys.argv) > 1
                  else ROOT / 'native/target/packages'))
