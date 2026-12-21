"""On the Files page, the check for ".md damaged by an old release" runs at most ONCE per brain.

Run it with: python tests/run.py vault_soi_md_mot_lan

What the owner reported: *"tìm kiếm trên cây thư mục ở phần naota load rất lâu và chậm"*.

The search box itself was fine. Each time the Files page opened, the dashboard asked
`/files/md-hong`, and that endpoint OPENED EVERY .md of the brain and ran regexes over it. With a
few thousand notes that is tens of MB read again on each visit, competing for disk and threads
with the search the owner had only just started.

The check is really a ONE-TIME MIGRATION, hunting for damage from a release nobody runs any
more. A brain found clean cannot become damaged that way again, so each later scan is pure waste.

Three rules are locked in here: a clean result ends the scanning, a damaged result keeps being
scanned (the owner has not repaired it yet), and `force=1` always scans again (useful for an old
vault brought over from another computer).
"""

import _paths  # noqa: F401 - puts server/ on sys.path and turns on the test switches
import asyncio
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-mdhong-'))

import main  # noqa: E402

red = []
BROKEN_FINDING = {'path': 'hong.md', 'name': 'hong.md', 'van_de': ['fm'], 'mo_ta': 'x'}


def check(label, passed, detail=''):
    if passed:
        print('ok   ' + label)
        return
    print('FAIL ' + label + (f'  [{detail}]' if detail else ''))
    red.append(label)


def brain_with_note(prefix, file_name, text):
    root = Path(tempfile.mkdtemp(prefix=prefix))
    (root / file_name).write_text(text, encoding='utf-8')
    return str(root)


def visit(brain, **params):
    """What the dashboard does when the Files page opens for `brain`."""
    return asyncio.run(main.files_md_hong(brain=brain, **params))


def has_clean_mark(brain):
    return main._md_hong_da_sach(str(Path(brain).resolve()))


class FakeScan:
    """Takes the place of the disk scan: remembers how often it ran, answers with `findings`."""

    def __init__(self):
        self.runs = 0
        self.findings = []

    def __call__(self, brain_arg, chi_path=None):
        self.runs += 1
        return list(self.findings)


def check_clean_brain(scan, brain):
    first = visit(brain)
    check('the first visit does scan', scan.runs == 1, scan.runs)
    check('a clean brain gets no repair offer', first.get('items') == [], first)

    # From here on the disk must not be read again.
    second = visit(brain)
    check(
        'the second visit does NOT scan again (the whole point of the fix)',
        scan.runs == 1,
        scan.runs,
    )
    check('and the reply says why it skipped', second.get('bo_qua') == 'da-soi-sach', second)
    for _visit in range(5):
        visit(brain)
    check('five more visits still do not scan', scan.runs == 1, scan.runs)

    visit(brain, force='1')
    check('force=1 does scan again', scan.runs == 2, scan.runs)


def check_damaged_brain(scan, brain):
    # Until the owner repairs it, a brain with damaged files is scanned on every visit.
    scan.findings = [BROKEN_FINDING]
    runs_so_far = scan.runs
    replies = [visit(brain), visit(brain)]
    check(
        'a brain that is still damaged is scanned again next time',
        scan.runs == runs_so_far + 2,
        scan.runs,
    )
    check(
        'and it is still offered the repair',
        all(len(reply.get('items') or []) == 1 for reply in replies),
    )


clean = brain_with_note('naota-brain-', 'ghi-chu.md', '# lành\n')
scan = FakeScan()
with patch.object(main, '_quet_md_hong', scan):
    check_clean_brain(scan, clean)
    damaged = brain_with_note('naota-brain-hong-', 'hong.md', '* * *\n')
    check_damaged_brain(scan, damaged)
    # The clean mark belongs to one brain and never spreads to another.
    check('the clean brain carries its own clean mark', has_clean_mark(clean) is True)
    check('the damaged brain carries no clean mark', has_clean_mark(damaged) is False)

print()
if red:
    print(f'ĐỎ {len(red)} mục: ' + '; '.join(red[:4]))
    sys.exit(1)
print('Tất cả xanh.')
