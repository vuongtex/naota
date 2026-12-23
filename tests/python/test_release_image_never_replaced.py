"""The publish step pushes an image only after the registry clearly said that version is new.

    python tests/run.py release_image_never_replaced
"""

from _paths import ROOT  # noqa: E402
import os, shutil, subprocess, sys, tempfile, textwrap  # noqa: E401
from pathlib import Path

import yaml

failed = []


def check(name, passed):
    print(('ok   ' if passed else 'FAIL ') + name)
    if not passed:
        failed.append(name)


bash = next((p for p in (r'C:\Program Files\Git\bin\bash.exe', shutil.which('bash')) if p and Path(p).exists()), None)
flow = yaml.safe_load((ROOT / '.github/workflows/docker-publish.yml').read_text(encoding='utf-8'))
steps = flow['jobs']['build-and-push']['steps']
script = next(step['run'] for step in steps if 'imagetools' in str(step.get('run')))
box = Path(tempfile.mkdtemp(prefix='naota-publish-'))
(box / 'step.sh').write_text(script, encoding='utf-8', newline='\n')


def run(answer, code):
    fake = f'#!/bin/bash\necho "{answer}" >&2\nexit {code}\n'
    (box / 'docker').write_text(fake, encoding='utf-8', newline='\n')
    os.chmod(box / 'docker', 0o755)
    (box / 'env').write_text('')
    here = box.as_posix()
    line = textwrap.dedent(f"""
        cd '{here}'; export PATH="$PWD:$PATH" GITHUB_ENV=env GITHUB_STEP_SUMMARY=summary
        export IMAGE=ghcr.io/x/naota APP_VERSION=1.2.3
        bash -eo pipefail step.sh""")
    done = subprocess.run([bash, '-c', line], capture_output=True, text=True, encoding='utf-8')
    return done.returncode, (box / 'env').read_text().strip()


if bash is None:
    print('skipped: no bash on this machine')
else:
    check('a version that is out stays as it is', run('Name: x', 0) == (0, 'PUBLISH=false'))
    check('a new version is published', run('ERROR: ghcr.io/x/naota:1.2.3: not found', 1) == (0, 'PUBLISH=true'))
    for trouble in ('unexpected status 503 Service Unavailable', 'dial tcp: i/o timeout', 'denied: denied'):
        code, said = run('ERROR: ' + trouble, 1)
        check(f'"{trouble}" publishes nothing', code != 0 and 'true' not in said)

print('\n' + ('FAILED: ' + ', '.join(failed) if failed else 'All checks passed.'))
sys.exit(1 if failed else 0)
