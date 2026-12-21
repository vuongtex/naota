"""Server side of the new composer: the Fast mode setting, and mapping a file already stored in
the brain to its absolute path.

Run it with: python tests/run.py khung_go_server
"""

import _paths  # noqa: F401  (server/ must be importable before the imports further down)
import json
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-khunggo-')
from fastapi.testclient import TestClient  # noqa: E402
import main  # noqa: E402
import config as cfgmod  # noqa: E402

failures = []
# A fresh STATE_DIR has no account, so no login is needed (same trick as test_messenger).
client = TestClient(main.app, base_url='http://localhost')


def check(label, passed, detail=''):
    note = f'  [{detail}]' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + note)
    if not passed:
        failures.append(label)


def save_fast(value):
    payload = json.dumps({'fast': value})
    return client.post('/settings', data={'section': 'model', 'data': payload})


def fast_setting():
    return cfgmod.read_settings()['model']['fast']


def resolve(path):
    return client.get('/files/resolve', params={'brain': 'brain', 'path': path})


def check_fast_mode():
    section = cfgmod.read_settings().get('model')
    check('Fast starts switched off', (section or {}).get('fast') is False, section)
    reply = save_fast(True)
    check(
        'POST /settings stores fast=true',
        reply.status_code == 200 and fast_setting() is True,
        reply.text,
    )
    save_fast('yes')
    check('anything that is not a boolean counts as false', fast_setting() is False)


def check_resolve(work_dir, outside_dir):
    target = work_dir / 'bao-cao.md'
    target.write_text('doanh thu', encoding='utf-8')
    files_root = Path(main._files_root('brain')).resolve()

    def relative(path):
        return path.relative_to(files_root).as_posix()

    reply = resolve(relative(target.resolve()))
    body = reply.json()
    check(
        'resolve answers with the absolute path inside the brain',
        reply.status_code == 200
        and body.get('ok')
        and Path(body['path']) == target.resolve()
        and body['name'] == 'bao-cao.md'
        and body['kind'] == 'file',
        body,
    )
    # Escaping the brain, an absolute path, an empty path and a file that does not exist.
    for bad_path in (
        '../../etc/passwd',
        str(target.resolve()),
        '',
        relative(work_dir) + '/missing.md',
    ):
        reply = resolve(bad_path)
        check(
            f'resolve refuses {bad_path!r}',
            reply.status_code == 400 and reply.json().get('ok') is False,
            reply.text,
        )
    elsewhere = outside_dir / 'x.txt'
    elsewhere.write_text('x', encoding='utf-8')
    link = work_dir / 'link-out.txt'
    try:
        link.symlink_to(elsewhere)
    except OSError:
        print('skip symlink (this machine cannot create symlinks)')
        return
    reply = resolve(relative(link))
    check(
        'resolve refuses a symlink that leads out of the brain',
        reply.status_code == 400,
        reply.text,
    )


check_fast_mode()

# _brain_root points at the REAL brain of this checkout, so the work happens in a randomly named
# folder that is deleted afterwards however the checks finish.
brain_root = Path(main._brain_root('brain'))
brain_root.mkdir(parents=True, exist_ok=True)
with (
    tempfile.TemporaryDirectory(
        prefix='_test-khung-go-', dir=brain_root, ignore_cleanup_errors=True
    ) as inside,
    tempfile.TemporaryDirectory(prefix='outside-', ignore_cleanup_errors=True) as outside,
):
    check_resolve(Path(inside), Path(outside))

if failures:
    print('\nFAIL - test_khung_go_server: ' + ', '.join(failures))
    sys.exit(1)
print('\nOK - test_khung_go_server: all pass')
