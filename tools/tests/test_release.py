"""The rules of docs/versioning.md, and publishing against a stand-in for GitHub."""
import importlib.util
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).parents[2]
spec = importlib.util.spec_from_file_location('release', REPO / 'tools/release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def tree(version='0.99.0', notes=None, protocol=9, lock=None):
    if notes is None:
        notes = f'Intro.\n\nUnreleased:\n\nVersion {version} — Doors:\n- Fixed doors.\n\nVersion 0.97.0:\n- Old.\n'
    return {
        release.CARGO: f'[workspace.package]\nversion = "{version}"\n\n[workspace.dependencies]\nzip = "4"\n',
        release.LOCK: f'[[package]]\nname = "sa-net"\nversion = "{lock or version}"\ndependencies = []\n\n'
                      '[[package]]\nname = "zip"\nversion = "4.0.0"\nsource = "registry"\n',
        release.NOTES: notes,
        release.PROTOCOL: f'pub const VERSION: u32 = {protocol};\n',
    }


def check(now, before=None):
    return release.check(now.__getitem__, before.__getitem__ if before else None)


class VersionRules(unittest.TestCase):
    def test_the_repository_follows_its_own_rules(self):
        self.assertEqual(release.check(release.working_tree), [])

    def test_only_the_next_version_is_allowed(self):
        for good in ('0.99.0', '0.99.1', '0.100.0', '1.0.0'):
            self.assertEqual(check(tree(good), tree()), [], good)
        for bad in ('0.98.0', '0.99.2', '0.100.1', '0.101.0', '1.1.0', '2.0.0'):
            self.assertIn('does not follow', check(tree(bad), tree())[0], bad)

    def test_a_version_needs_release_notes(self):
        for notes in ('Unreleased:\n\nVersion 0.98.0:\n- Old.\n', 'Unreleased:\n\nVersion 0.99.1:\n\nVersion 0.98.0:\n- Old.\n'):
            self.assertIn('says nothing', check(tree('0.99.1', notes), tree())[0])

    def test_lock_file_must_agree(self):
        self.assertIn('sa-net 0.98.0', check(tree(lock='0.98.0'))[0])

    def test_breaking_changes_are_not_patches(self):
        notes = 'Unreleased:\n\nVersion {}:\n- **Breaking:** Doors have names.\n'
        self.assertIn('Use 0.100.0', check(tree('0.99.1', notes.format('0.99.1')), tree())[0])
        self.assertEqual(check(tree('0.100.0', notes.format('0.100.0')), tree()), [])

    def test_a_new_protocol_must_be_announced(self):
        self.assertIn('network protocol', check(tree(protocol=10), tree())[0])
        told = 'Unreleased:\n- **Breaking:** Update servers too.\n\nVersion 0.99.0:\n- Doors.\n'
        self.assertEqual(check(tree(notes=told, protocol=10), tree()), [])

    def test_a_build_is_only_released_with_a_newer_version(self):
        self.assertEqual(release.decide('0.99.0', '0.99.0'), 'skip')
        self.assertEqual(release.decide('0.99.0', '0.100.0'), 'publish')
        with self.assertRaises(release.Problem):
            release.decide('0.100.0', '0.99.9')

    def test_prepare_moves_the_waiting_notes_to_the_next_version(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            notes = 'Intro.\n\nUnreleased:\n- New doors.\n\nVersion 0.99.0 — Old:\n- Old.\n'
            for name, text in tree(notes=notes).items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text, encoding='utf-8')
            self.assertEqual(release.prepare('minor', 'Doors', root), '0.100.0')
            now = {name: (root / name).read_text(encoding='utf-8') for name in tree()}
            self.assertEqual(now[release.NOTES],
                             'Intro.\n\nUnreleased:\n\nVersion 0.100.0 — Doors:\n- New doors.\n\nVersion 0.99.0 — Old:\n- Old.\n')
            self.assertIn('name = "zip"\nversion = "4.0.0"', now[release.LOCK])
            self.assertEqual(check(now, tree(notes=notes)), [])
            with self.assertRaises(release.Problem):
                release.prepare('patch', '', root)

    def test_release_text_holds_only_this_version(self):
        notes = 'Unreleased:\n- Late.\n\nVersion 0.100.0 — Doors:\n- New\n  doors.\n- **Breaking:** Names.\n\nVersion 0.99.0:\n- Old.\n'
        text = release.release_notes(notes, '0.100.0', 'a' * 40, 9)
        self.assertLess(text.index('## ⚠️ Breaking changes\n\n- Names.'), text.index('## Changes\n\n- New\n  doors.\n- Late.'))
        self.assertIn('Network protocol 9', text)
        self.assertIn('Build `aaaaaaaaaaaa`', text)
        self.assertNotIn('Old.', text)


# Answers like GitHub's command line tool and keeps its state in a JSON file.
GH = r'''#!%s
import json, os, sys
path = os.environ['FAKE_GH']; state = json.load(open(path)); args = sys.argv[1:]
def done(text='', code=0):
    json.dump(state, open(path, 'w'))
    if text: print(text)
    sys.exit(code)
def option(name): return args[args.index(name) + 1]
if args[:2] == ['release', 'view']:
    if args[2].startswith('--'): done(state['latest'])
    found = state['releases'].get(args[2])
    done(json.dumps(found['draft']), 0) if found else done(code=1)
if args[:2] == ['release', 'create']:
    state['releases'][args[2]] = {'draft': True, 'title': option('--title'), 'notes': open(option('--notes-file'), encoding='utf-8').read(), 'assets': []}; done()
if args[:2] == ['release', 'upload']:
    state['releases'][args[2]]['assets'] += [os.path.basename(a) for a in args if a.endswith(('.zip', '.exe'))]; done()
if args[:2] == ['release', 'edit']:
    state['releases'][args[2]]['draft'] = False; state['latest'] = args[2]; done()
url = next(a for a in args if a.startswith('repos/'))
if '/contents/' in url: done('version = "%%s"\nzip = { version = "4" }' %% state['released'])
if '/compare/' in url: done(state['compare'])
if '/git/ref/tags/' in url: done(code=0 if url.split('/')[-1] in state['tags'] else 1)
if url.endswith('/git/refs'):
    fields = dict(a.split('=', 1) for a in args if a.startswith(('ref=', 'sha=')))
    state['tags'][fields['ref'].removeprefix('refs/tags/')] = fields['sha']; done()
done('unexpected: ' + ' '.join(args), 9)
'''


@unittest.skipUnless(sys.platform == 'linux', 'releases are published from Linux')
class Publishing(unittest.TestCase):
    OLD, NEW = 'a' * 40, 'b' * 40

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / 'bin').mkdir()
        gh = self.root / 'bin/gh'
        gh.write_text(GH % sys.executable, encoding='utf-8')
        gh.chmod(gh.stat().st_mode | stat.S_IXUSR)
        self.version = release.cargo_version(release.working_tree(release.CARGO))
        self.packages = self.root / 'packages'
        self.packages.mkdir()
        for name in ('SARE-Setup.exe', 'SARE-windows-test.zip', 'SARE-linux-test.zip', 'SARE-server-windows.zip',
                     'SARE-server-linux.zip', 'SARE-Interiors-Blender.zip'):
            (self.packages / name).write_bytes(b'x')
        self.state = {'latest': f'client-{self.OLD}', 'released': '0.0.1', 'compare': 'ahead', 'tags': {},
                      'releases': {f'client-{self.OLD}': {'draft': False}}}

    def run_script(self, *args):
        (self.root / 'state.json').write_text(json.dumps(self.state), encoding='utf-8')
        (self.root / 'output').write_text('')
        env = {**os.environ, 'PATH': f'{self.root}/bin:{os.environ["PATH"]}', 'FAKE_GH': str(self.root / 'state.json'),
               'GITHUB_SHA': self.NEW, 'GITHUB_REPOSITORY': 'LordM8YT/SARE', 'GITHUB_OUTPUT': str(self.root / 'output'),
               'DISCORD_WEBHOOK_URL': ''}
        result = subprocess.run([REPO / 'tools/publish-release.sh', *args], env=env, capture_output=True, text=True)
        self.state = json.loads((self.root / 'state.json').read_text(encoding='utf-8'))
        return result.returncode, (self.root / 'output').read_text().strip(), result.stdout + result.stderr

    def test_the_same_version_is_not_released_again(self):
        self.state['released'] = self.version
        for _ in range(2):
            self.assertEqual(self.run_script('plan')[:2], (0, 'publish=false'))
        self.assertEqual(list(self.state['releases']), [f'client-{self.OLD}'])
        self.assertEqual(self.state['tags'], {f'v{self.version}': self.OLD})

    def test_a_new_version_is_released_once_with_a_tag_installed_copies_accept(self):
        self.assertEqual(self.run_script('plan')[:2], (0, 'publish=true'))
        code, _, log = self.run_script('publish', str(self.packages))
        self.assertEqual(code, 0, log)
        tag = f'client-{self.NEW}'
        made = self.state['releases'][tag]
        self.assertEqual((self.state['latest'], made['draft'], made['title']), (tag, False, f'SARE {self.version}'))
        self.assertEqual(len(made['assets']), 6)
        self.assertEqual(self.state['tags'], {f'v{self.version}': self.NEW})
        # What the updaters in the client and the server look for.
        for source in ('launcher/src/updater.rs', 'server/src/update.rs'):
            text = (REPO / 'native/crates' / source).read_text(encoding='utf-8')
            self.assertTrue(re.search(r'strip_prefix\("client-"\)', text), source)
        self.assertEqual(self.run_script('publish', str(self.packages))[0], 0)
        self.assertEqual(self.state['releases'][tag], made)

    def test_older_builds_taken_versions_and_foreign_releases_stop(self):
        self.state['compare'] = 'behind'
        self.assertIn('not newer', self.run_script('plan')[2])
        self.state.update(compare='ahead', tags={f'v{self.version}': 'c' * 40})
        self.assertIn('taken by another commit', self.run_script('plan')[2])
        self.state.update(tags={}, released='99.0.0')
        self.assertEqual(self.run_script('plan')[:2], (1, ''))
        self.state.update(released='0.0.1', latest='v0.99.0')
        self.assertIn('cannot update from it', self.run_script('plan')[2])


if __name__ == '__main__':
    unittest.main()
