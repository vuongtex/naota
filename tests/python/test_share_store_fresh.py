"""A fresh checkout has no server/share_links.json: the share store must start from nothing.

Run by hand or in CI:

    python tests/run.py share_store_fresh

The file is written by the server at run time and is no longer kept in git, so every read
must treat a missing file (and a missing folder) as "no links yet", and the first write must
create it.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import share_store  # noqa: E402

_fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        _fails.append(name)


base = Path(tempfile.mkdtemp(prefix='share-fresh-'))
saved = share_store.STORE
share_store.STORE = base / 'not-made-yet' / 'share_links.json'
try:
    check('chưa có file thì danh sách rỗng', share_store.list_links() == [])
    check('chưa có file thì không tìm thấy link', share_store.get('abc') is None)
    check('chưa có file thì file chưa có link', share_store.for_file('brain', 'a.md') is None)
    check('xoá link khi chưa có file không lỗi', share_store.remove('abc') is False)
    made = share_store.create('brain', 'a.md', 'A')
    check('tạo link đầu tiên thì file được tạo', share_store.STORE.is_file() and bool(made.get('token')))
    stored = json.loads(share_store.STORE.read_text(encoding='utf-8'))
    check('file mới chứa đúng link vừa tạo', made['token'] in stored)
    check('đọc lại được link vừa tạo', (share_store.get(made['token']) or {}).get('path') == 'a.md')
finally:
    share_store.STORE = saved
    shutil.rmtree(base, ignore_errors=True)

# The runtime file stays out of git (only checked inside a git checkout).
if (ROOT / '.git').exists() and shutil.which('git'):
    tracked = subprocess.run(['git', 'ls-files', '--error-unmatch', 'server/share_links.json'],
                             cwd=str(ROOT), capture_output=True, text=True)
    check('server/share_links.json không còn trong git', tracked.returncode != 0)
    ignored = subprocess.run(['git', 'check-ignore', '-q', 'server/share_links.json'],
                             cwd=str(ROOT))
    check('server/share_links.json nằm trong .gitignore', ignored.returncode == 0)

if _fails:
    print(f'\nFAIL - test_share_store_fresh: {len(_fails)} lỗi: {_fails}')
    sys.exit(1)
print('\nOK - test_share_store_fresh: tất cả pass')
