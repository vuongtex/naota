"""The backup status line on the Self-learning page speaks the interface language."""

from _paths import SERVER  # noqa: E402,F401
import sys

import localefmt
from routes import backup

FAILED = []


def check(label, ok, detail=''):
    print(('ok   ' if ok else 'FAIL ') + label + ('' if ok else f'  {detail}'))
    if not ok:
        FAILED.append(label)


OUTCOME = {'ok': True, 'applied': 3, 'deleted': 1, 'conflicts': [{'path': 'a.md'}], 'restored': True}
lines = {}
for language in ('vi', 'en'):
    held = localefmt._UI_YEU_CAU.set(language)
    try:
        lines[language] = backup._sync_summary(OUTCOME), backup._sync_summary({'ok': False})
    finally:
        localefmt._UI_YEU_CAU.reset(held)
good, bad = lines['vi']
check('Vietnamese as before', good.startswith('✓ Đồng bộ 2 chiều ') and good.endswith(
    'nhận 3 file, xoá 1, 1 xung đột (giữ cả 2 bản), khôi phục từ backup'), good)
check('Vietnamese failure as before', bad == '✗ lỗi', bad)
good, bad = lines['en']
check('English line', good.startswith('✓ Two-way sync ') and 'received 3 files' in good, good)
check('English line holds no Vietnamese', 'đ' not in (good + bad).lower() and bad == '✗ error', good)

if FAILED:
    print(f'{len(FAILED)} check(s) FAILED: ' + ', '.join(FAILED))
    sys.exit(1)
print('ALL PASS: the backup status follows the language')
