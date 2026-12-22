"""naota_job op=list: one line per background job, even when a stored record has a None field.

    python tests/python/test_naota_job_list_line.py

Offline: the plugin's `tien_trinh_nen` is swapped for a fake, nothing is started or stopped.
"""

from _paths import ROOT  # noqa: E402

import importlib.util
import sys
import types

PLUGIN_FILE = ROOT / 'system' / 'plugins' / 'naota-job' / 'plugin.py'
_spec = importlib.util.spec_from_file_location('naota_job_line', str(PLUGIN_FILE))
plugin = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(plugin)

failed = []


def check(label, passed):
    print(f'{"ok  " if passed else "FAIL "}{label}')
    if not passed:
        failed.append(label)


jobs = [
    {'id': 'j1', 'trang_thai': 'run', 'bat_dau': 100, 'mo_ta': 'render', 'sau_khi_xong': 'gửi'},
    {'id': 'j2', 'trang_thai': None, 'bat_dau': 100, 'ket_thuc': 160, 'mo_ta': None},
]
fake = types.SimpleNamespace(
    POSIX=True,
    gan_day=lambda chat: jobs,
    dang_chay=lambda brain_root='': jobs,
    thoi_luong=lambda seconds: f'{int(seconds)} giây',
)
plugin.tien_trinh_nen = fake
ctx = types.SimpleNamespace(vault_root='')

try:
    out = plugin._chay({'op': 'list', 'chat_id': 'web:abc'}, ctx)
except Exception as exc:  # noqa: BLE001
    out = f'RAISED {type(exc).__name__}: {exc}'
lines = out.splitlines()
check('list: no crash on a None field', not out.startswith('RAISED'))
check('list: two lines', len(lines) == 2)
check('list: running job line', lines[:1] and lines[0].startswith('j1 · đang chạy · ') and lines[0].endswith('render · làm tiếp: gửi'))
check('list: finished job keeps its id and duration', len(lines) == 2 and lines[1].startswith('j2 · None · 60 giây'))

if failed:
    print(f'\nFAIL - {len(failed)} test: {failed}')
    sys.exit(1)
print('\nOK - test_naota_job_list_line: tất cả pass')
