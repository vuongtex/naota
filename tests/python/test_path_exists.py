"""Test endpoint /path/exists (dùng cho dropdown chọn não dọn folder ngoài đã
xoá). Chạy:

    python tests/run.py path_exists

KHÔNG mạng: gọi thẳng hàm endpoint. Phủ: thư mục thật → is_dir True; path đã xoá
→ is_dir False + exists False; file (không phải thư mục) → exists True nhưng
is_dir False; path rỗng."""

from _paths import ROOT, SERVER  # noqa: E402,F401  - nạp server/ vào sys.path (xem tests/python/_paths.py)
import asyncio
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-pathtest-'))

import main  # noqa: E402

_failures = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        _failures.append(label)


_TMP = Path(tempfile.mkdtemp(prefix='naota-pathexists-')).resolve()
_DIR = _TMP / 'brain-that'
_DIR.mkdir()
_FILE = _TMP / 'la-file.md'
_FILE.write_text('hi', encoding='utf-8')
_GONE = _TMP / 'da-xoa'  # chưa từng tạo

try:
    r = asyncio.run(main.path_exists(path=str(_DIR)))
    expect('thư mục thật → exists=True, is_dir=True', r['exists'] is True and r['is_dir'] is True)

    r = asyncio.run(main.path_exists(path=str(_GONE)))
    expect(
        'path đã xoá → exists=False, is_dir=False', r['exists'] is False and r['is_dir'] is False
    )

    r = asyncio.run(main.path_exists(path=str(_FILE)))
    expect(
        'là FILE → exists=True nhưng is_dir=False (dropdown sẽ loại)',
        r['exists'] is True and r['is_dir'] is False,
    )

    r = asyncio.run(main.path_exists(path=''))
    expect('path rỗng → exists=False', r['exists'] is False and r['is_dir'] is False)
finally:
    import shutil

    shutil.rmtree(_TMP, ignore_errors=True)

print()
if _failures:
    print(f'{len(_failures)} FAIL: {_failures}')
    sys.exit(1)
print('TẤT CẢ PASS')
