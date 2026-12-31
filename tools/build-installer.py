"""Build the Windows installer (SARE-Setup.exe) from the tested client ZIP.

The installer holds exactly the files of SARE-windows-test.zip, so the
installed folder is a normal packaged client and the launcher's own updater
keeps it up to date afterwards. Needs Inno Setup 6 (ISCC.exe) on Windows.

    python tools/build-installer.py                 # build
    python tools/build-installer.py --smoke-test    # build, then silently
                                                    # install, move, uninstall
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / 'tools/installer/sare.iss'
PACKAGES = REPO / 'native/target/packages'


def iscc() -> Path:
    candidates = [os.environ.get('ISCC', '')]
    for root in (os.environ.get('ProgramFiles(x86)'), os.environ.get('ProgramFiles'), os.environ.get('LOCALAPPDATA')):
        if root:
            candidates += [Path(root) / 'Inno Setup 6/ISCC.exe', Path(root) / 'Programs/Inno Setup 6/ISCC.exe']
    candidates.append(shutil.which('iscc') or '')
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    raise SystemExit('Inno Setup 6 (ISCC.exe) not found; install it or set ISCC')


def workspace_version() -> str:
    text = (REPO / 'native/Cargo.toml').read_text(encoding='utf-8')
    match = re.search(r'^version\s*=\s*"(\d+)\.(\d+)\.(\d+)"', text, re.M)
    if not match:
        raise SystemExit('No workspace version in native/Cargo.toml')
    return '.'.join(match.groups())


def build(package: Path, output: Path) -> Path:
    with zipfile.ZipFile(package) as archive:
        build_info = json.loads(archive.read('sare-build.json'))
        if build_info.get('platform') != 'windows':
            raise SystemExit(f'{package.name} is not a Windows client package')
        with tempfile.TemporaryDirectory(prefix='sare-installer-') as staging:
            archive.extractall(staging)
            version = workspace_version()
            output.mkdir(parents=True, exist_ok=True)
            subprocess.run([
                str(iscc()), '/Q',
                f'/DSourceDir={staging}',
                f'/DOutputDir={output.resolve()}',
                f'/DAppVersion={version} ({build_info["commit"][:7]})',
                f'/DNumericVersion={version}.0',
                str(SCRIPT),
            ], check=True)
    return output / 'SARE-Setup.exe'


def verify_install(root: Path) -> None:
    """Every file of sare-build.json is installed byte for byte."""
    build_info = json.loads((root / 'sare-build.json').read_text(encoding='utf-8'))
    for entry in build_info['files']:
        path = root / entry['path']
        data = path.read_bytes()
        if len(data) != entry['size'] or hashlib.sha256(data).hexdigest() != entry['sha256']:
            raise SystemExit(f'Installed file differs from the package: {entry["path"]}')
    print(f'Installed {len(build_info["files"])} files, all match the package')


def wait_until(condition, what: str, seconds: float = 120) -> None:
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            raise SystemExit(f'Timed out waiting for {what}')
        time.sleep(1)


def run_setup(program: Path, *arguments: str) -> int:
    return subprocess.run([str(program), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', *arguments]).returncode


def installed_folder():
    """Where Windows says SARE is installed for this user, or None."""
    import winreg
    app_id = re.search(r'^AppId=\{(\{[0-9A-F-]+\})', SCRIPT.read_text(encoding='utf-8'), re.M)[1]
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            rf'Software\Microsoft\Windows\CurrentVersion\Uninstall\{app_id}_is1') as key:
            return Path(winreg.QueryValueEx(key, 'Inno Setup: App Path')[0])
    except FileNotFoundError:
        return None


def smoke_test(installer: Path) -> None:
    """Silent install, move to another folder, verify, then uninstall."""
    if installed_folder():
        raise SystemExit('SARE is installed for this user, and the smoke test would move and remove it. '
                         'Uninstall it first, or build without --smoke-test')
    temp = Path(tempfile.mkdtemp(prefix='sare-install-'))
    first, root = temp / 'SARE', temp / 'Spill på D/SARE'

    def files(folder):
        return {p.relative_to(folder).as_posix(): p.read_bytes() for p in folder.rglob('*') if p.is_file()}

    def write(folder, name, text):
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding='utf-8')

    # Folders the updater could not work in are refused, also in a silent
    # install, and nothing is written there.
    write(temp, 'game/gta_sa.exe', '')
    for refused in (temp / 'game', Path(os.environ['ProgramFiles']) / 'SARE smoke test'):
        if run_setup(installer, f'/DIR={refused}') == 0 or (refused / 'sare-build.json').exists():
            raise SystemExit(f'The installer accepted {refused}')

    if run_setup(installer, f'/DIR={first}') != 0:
        raise SystemExit('The installer failed')
    verify_install(first)
    # A player's own world and mod must survive a move and an uninstall.
    own = {'content/my-world/content.json': b'{}', 'mods/my-mod/fxmanifest.lua': b'own'}
    for name, data in own.items():
        write(first, name, data.decode())
    # Things the launcher and the game leave behind go away.
    write(first, '.sare-update/last-result.txt', 'done')
    write(first, 'sare-runtime.log', 'log')
    # A bundled file the player changed must not be lost or replace the new one.
    changed = 'content/README.md'
    write(first, changed, 'my notes')

    if run_setup(installer, f'/DIR={root}') != 0:
        raise SystemExit('Moving to another folder failed')
    verify_install(root)
    if files(first) != {changed: b'my notes'}:
        raise SystemExit(f'Moving left {sorted(files(first))}, expected only {changed}')
    moved = files(root)
    if any(moved.get(name) != data for name, data in own.items()):
        raise SystemExit("Moving lost the player's own worlds or mods")
    if installed_folder() != root:
        raise SystemExit(f'Windows still has SARE in {installed_folder()}')
    print("Moved SARE to another folder with the player's own worlds and mods")

    # Without /DIR a newer installer stays in the folder the player picked.
    if run_setup(installer) != 0 or installed_folder() != root:
        raise SystemExit('Upgrading left the chosen folder')
    verify_install(root)

    write(root, '.sare-update/last-result.txt', 'done')
    write(root, 'sare-runtime.log', 'log')
    run_setup(root / 'unins000.exe')
    # The uninstaller hands over to a copy of itself and returns at once.
    try:
        wait_until(lambda: files(root) == own, 'the uninstaller')
    except SystemExit:
        raise SystemExit(f'Uninstall left {sorted(files(root))}, expected only {sorted(own)}')
    print("Uninstall removed SARE and kept the player's own worlds and mods")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--package', type=Path, default=PACKAGES / 'SARE-windows-test.zip')
    parser.add_argument('--output', type=Path, default=PACKAGES)
    parser.add_argument('--smoke-test', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise SystemExit('The installer is built on Windows')
    result = build(args.package, args.output)
    print(result)
    if args.smoke_test:
        smoke_test(result)
