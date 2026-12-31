"""SARE's product version: check it, raise it, and write its release notes.

The rules are in docs/versioning.md. The version lives in native/Cargo.toml,
and every program takes it from there. What is new waits under "Unreleased" in
docs/client-release-notes.md until a release gives it a number.

    python tools/release.py version
    python tools/release.py check --base origin/main
    python tools/release.py prepare patch --title "Smoother doors"
    python tools/release.py notes --commit <sha>     # text of the GitHub release
    python tools/release.py decide 0.99.0            # publish or skip, for CI
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CARGO = 'native/Cargo.toml'
LOCK = 'native/Cargo.lock'
NOTES = 'docs/client-release-notes.md'
PROTOCOL = 'native/crates/net/src/lib.rs'
URL = 'https://github.com/LordM8YT/SARE'
UNRELEASED = 'Unreleased'
BREAKING = '**Breaking:**'
HEADING = re.compile(r'^(?:Version (\d+\.\d+\.\d+)(?: — (.+))?|(Unreleased)):[ \t]*$', re.M)
# The workspace version is the first one in the file, under [workspace.package].
VERSION_LINE = re.compile(r'^(version\s*=\s*")([^"]*)(")', re.M)


class Problem(Exception):
    """Something the person who releases has to fix."""


def number(version: str) -> tuple:
    if not re.fullmatch(r'(0|[1-9]\d*)(\.(0|[1-9]\d*)){2}', version):
        raise Problem(f'"{version}" is not a version like 0.99.1')
    return tuple(int(part) for part in version.split('.'))


def cargo_version(text: str) -> str:
    match = VERSION_LINE.search(text)
    if not match:
        raise Problem(f'No version in {CARGO}')
    number(match[2])
    return match[2]


def raised(version: str, part: str) -> str:
    major, minor, patch = number(version)
    return {'major': f'{major + 1}.0.0', 'minor': f'{major}.{minor + 1}.0',
            'patch': f'{major}.{minor}.{patch + 1}'}[part]


def sections(notes: str) -> dict:
    """{version or 'Unreleased': (title, text)}, the newest first."""
    found = list(HEADING.finditer(notes))
    result = {}
    for match, following in zip(found, found[1:] + [None]):
        name = match[1] or UNRELEASED
        if name in result:
            raise Problem(f'{NOTES} has "{name}" twice')
        end = following.start() if following else len(notes)
        result[name] = (match[2] or '', notes[match.end():end].strip())
    return result


def protocol(source: str) -> int:
    return int(re.search(r'^pub const VERSION: u32 = (\d+);', source, re.M)[1])


def local_packages(lock: str) -> dict:
    """{name: version} of SARE's own crates: the ones without a source."""
    return {match[1]: match[2] for match in
            re.finditer(r'\[\[package\]\]\nname = "(sa-[^"]+)"\nversion = "([^"]+)"\n(?!source)', lock)}


def check(read, base=None) -> list:
    """What is wrong. `read` and `base` give a file's text now and before."""
    version = cargo_version(read(CARGO))
    problems = [f'{LOCK} has {name} {found}, but SARE is {version}. Run cargo check in native/.'
                for name, found in local_packages(read(LOCK)).items() if found != version]
    notes = sections(read(NOTES))
    if UNRELEASED not in notes:
        problems.append(f'{NOTES} needs an "Unreleased:" heading, also when nothing waits there')
    text = notes.get(version, ('', ''))[1]
    if not text:
        problems.append(f'{NOTES} says nothing about version {version}')
    if base is None:
        return problems
    before = cargo_version(base(CARGO))
    if version != before:
        steps = {raised(before, part): part for part in ('patch', 'minor', 'major')}
        if version not in steps:
            problems.append(f'{version} does not follow {before}. The next version is one of ' + ', '.join(steps))
        elif steps[version] == 'patch' and BREAKING in text:
            problems.append(f'{version} breaks something, so it cannot be a patch. Use {raised(before, "minor")}.')
    if protocol(read(PROTOCOL)) != protocol(base(PROTOCOL)):
        new = notes.get(UNRELEASED, ('', ''))[1] + (text if version != before else '')
        if BREAKING not in new:
            problems.append(f'The network protocol changed, so older players and servers cannot meet newer ones. '
                            f'Say so in {NOTES} under "Unreleased", on a line that starts with "- {BREAKING}".')
    return problems


def decide(released: str, version: str) -> str:
    """Whether a tested build of main becomes a release."""
    if number(version) < number(released):
        raise Problem(f'This build is {version}, older than the released {released}')
    return 'skip' if version == released else 'publish'


def release_notes(notes: str, version: str, commit: str, network: int) -> str:
    known = sections(notes)
    title, text = known.get(version, ('', ''))
    if not text:
        raise Problem(f'{NOTES} says nothing about version {version}')
    # Work merged after the version was set, but before this build, is in it too.
    waiting = known.get(UNRELEASED, ('', ''))[1]
    entries = re.split(r'\n(?=- )', text) + (re.split(r'\n(?=- )', waiting) if waiting else [])
    breaking = [entry for entry in entries if BREAKING in entry]
    lines = [f'**{title}**', ''] if title else []
    if breaking:
        lines += ['## ⚠️ Breaking changes', '', *(entry.replace(BREAKING + ' ', '') for entry in breaking), '']
    if len(breaking) < len(entries):
        lines += ['## Changes', '', *(entry for entry in entries if entry not in breaking), '']
    lines += [
        '## Compatibility', '',
        f'- Network protocol {network}: players, servers and relays need SARE with the same protocol.',
        f'- Resources that need this version write `dependency \'/sare:{version}\'`.', '',
        f'Build `{commit[:12]}` · [All release notes]({URL}/blob/{commit}/{NOTES}) · '
        f'[What the numbers mean]({URL}/blob/main/docs/versioning.md)', '']
    return '\n'.join(lines)


def prepare(part: str, title: str, root: Path = REPO) -> str:
    """Gives what waits under "Unreleased" the next version number."""
    paths = {name: root / name for name in (CARGO, LOCK, NOTES)}
    texts = {name: path.read_text(encoding='utf-8') for name, path in paths.items()}
    old = cargo_version(texts[CARGO])
    new = raised(old, part)
    waiting = sections(texts[NOTES]).get(UNRELEASED, ('', ''))[1]
    if not waiting:
        raise Problem(f'Nothing waits under "Unreleased" in {NOTES}, so there is nothing to release')
    if part == 'patch' and BREAKING in waiting:
        raise Problem('Something under "Unreleased" is breaking, so this cannot be a patch')
    texts[CARGO] = VERSION_LINE.sub(rf'\g<1>{new}\g<3>', texts[CARGO], count=1)
    for name in local_packages(texts[LOCK]):
        texts[LOCK] = texts[LOCK].replace(f'name = "{name}"\nversion = "{old}"', f'name = "{name}"\nversion = "{new}"')
    heading = f'Version {new} — {title}:' if title else f'Version {new}:'
    texts[NOTES] = re.sub(r'^Unreleased:[ \t]*$', lambda _: f'{UNRELEASED}:\n\n{heading}', texts[NOTES], count=1, flags=re.M)
    for name, path in paths.items():
        path.write_text(texts[name], encoding='utf-8', newline='\n')
    return new


def working_tree(name: str) -> str:
    return (REPO / name).read_text(encoding='utf-8')


def at(commit: str):
    def read(name: str) -> str:
        return subprocess.run(['git', 'show', f'{commit}:{name}'], cwd=REPO, capture_output=True, check=True).stdout.decode('utf-8')
    return read


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('version', help='print the version')
    checking = commands.add_parser('check', help='check the version and its notes')
    checking.add_argument('--base', help='the commit this change builds on')
    preparing = commands.add_parser('prepare', help='set the next version')
    preparing.add_argument('part', choices=['patch', 'minor', 'major'])
    preparing.add_argument('--title', default='', help='a few words on what the release is about')
    noting = commands.add_parser('notes', help='print the text of the GitHub release')
    noting.add_argument('--commit', required=True)
    deciding = commands.add_parser('decide', help='print publish or skip')
    deciding.add_argument('released', help='the version of the newest release')
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding='utf-8')
    version = cargo_version(working_tree(CARGO))
    if args.command == 'version':
        print(version)
    elif args.command == 'check':
        problems = check(working_tree, at(args.base) if args.base else None)
        if problems:
            raise Problem('\n'.join(problems))
        print(f'SARE {version} is in order')
    elif args.command == 'prepare':
        print(prepare(args.part, args.title))
    elif args.command == 'notes':
        print(release_notes(working_tree(NOTES), version, args.commit, protocol(working_tree(PROTOCOL))))
    else:
        print(decide(args.released, version))


if __name__ == '__main__':
    try:
        main()
    except Problem as problem:
        sys.exit(str(problem))
