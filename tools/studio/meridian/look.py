"""Pictures of the built world from the real engine, for checking it.

    python3 look.py OUTDIR 'name ex ey ez tx ty tz [hour]' ...   (pack metres)
    python3 look.py OUTDIR --file views.txt

ez and tz are heights above the ground at that spot, so 1.7 is eye level;
write them as =20 for a height above the sea. MERIDIAN_OUT picks the pack.
Needs a built sa-runtime (cargo build --release -p sa-runtime) and xvfb.
"""
import os
import subprocess
import sys

import kit
import plan


def main():
    out, *views = sys.argv[1:]
    if views and views[0] == '--file':
        with open(views[1], encoding='utf-8') as f:
            views = [v for v in f.read().splitlines() if v.strip() and not v.startswith('#')]
    os.makedirs(out, exist_ok=True)
    lines = []
    for view in views:
        name, *v = view.split()

        def point(x, y, z):
            x, y = float(x), float(y)
            up = float(z[1:]) if z.startswith('=') else float(z) + max(0.0, plan.height(x, y))
            return f'{2500 + x:.2f} {-1670 + y:.2f} {up:.2f}'
        lines.append(' '.join([name, point(*v[:3]), point(*v[3:6]), *v[6:7]]))
    listing = os.path.join(out, 'views.txt')
    with open(listing, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    env = {**os.environ, 'VK_ICD_FILENAMES': '/usr/share/vulkan/icd.d/lvp_icd.json'}
    runtime = os.environ.get('SARE_RUNTIME') or os.path.join(kit.ROOT, 'native', 'target', 'release', 'sa-runtime')
    log = os.path.join(out, 'log.txt')
    with open(log, 'w', encoding='utf-8') as f:
        done = subprocess.run(['timeout', str(120 + 25 * len(lines)), 'xvfb-run', '-a', '-s', '-screen 0 1600x1000x24',
                               runtime, '--content', kit.OUT, '--smoke-views', listing, '--capture-dir', out],
                              env=env, cwd=kit.ROOT, stdout=f, stderr=f)
    missing = [v.split()[0] for v in views if not os.path.isfile(os.path.join(out, v.split()[0] + '.png'))]
    print(f'exit {done.returncode}; missing {missing or "none"}; log {log}')


if __name__ == '__main__':
    main()
