"""Code in a note is code: its "- [ ]" lines are not tasks and its tags are not tags.

A block fenced with ~~~ gave tasks and tags as if it were text. (That the repair button leaves
code alone is checked in test_md_repair.py and test_md_repair_wiring.py.)
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-code-'))

import main  # noqa: E402,F401  (wires brain_paths)

note = (
    '- [ ] thật #viec\n~~~\n- [ ] ví dụ #gia\n```\n- [ ] vẫn là ví dụ\n~~~\n'
    '````\n```\n- [ ] lồng nhau\n```\n````\n- [x] thật nữa\n'
)
import brain_paths  # noqa: E402

_meta, tags, tasks = brain_paths.scan_note(note)
assert [(task['line'], task['text']) for task in tasks] == [(1, 'thật #viec'), (12, 'thật nữa')], tasks
assert tags == ['#viec']

_meta, _tags, tasks = brain_paths.scan_note('```x``` một dòng\n- [ ] sau đó\n')
assert len(tasks) == 1

print('OK - test_notes_code_untouched: all pass')
