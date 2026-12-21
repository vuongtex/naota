"""Checks /path/exists, which the brain picker calls to hide external folders that are gone.

Run it with `python tests/run.py path_exists`. Everything stays offline: the route coroutine is
awaited straight from main against a throwaway folder. Each probe states the (exists, is_dir)
answer the picker needs: a real folder, a deleted path, a plain file (the dropdown must drop it)
and an empty string.
"""

import _paths  # noqa: F401  - puts server/ on sys.path (see _paths.py)
import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-pathtest-'))

import main  # noqa: E402

failures = []


def check(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def route_answer(target):
    """The (exists, is_dir) pair the route gives back for `target`."""
    reply = asyncio.run(main.path_exists(path=str(target)))
    return reply['exists'], reply['is_dir']


def probe_table(root):
    """Lay out the sandbox under `root` and list (target, label, exists, is_dir) rows."""
    real_folder = root / 'brain-that'
    real_folder.mkdir()
    plain_file = root / 'la-file.md'
    plain_file.write_text('hi', encoding='utf-8')
    return (
        (real_folder, 'thư mục thật: exists=True, is_dir=True', True, True),
        (root / 'da-xoa', 'path đã xoá: exists=False, is_dir=False', False, False),
        (plain_file, 'là FILE: exists=True nhưng is_dir=False (dropdown sẽ loại)', True, False),
        ('', 'path rỗng: exists=False', False, False),
    )


def run_probes():
    sandbox = tempfile.TemporaryDirectory(prefix='naota-pathexists-', ignore_cleanup_errors=True)
    with sandbox as scratch:
        for target, label, want_exists, want_dir in probe_table(Path(scratch).resolve()):
            seen_exists, seen_dir = route_answer(target)
            check(label, seen_exists is want_exists and seen_dir is want_dir)


def report_and_exit():
    if failures:
        print(f'\n{len(failures)} FAIL: {failures}')
        sys.exit(1)
    print('\nTẤT CẢ PASS')


run_probes()
report_and_exit()
