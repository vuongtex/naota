"""Code in a note is code: the repair leaves it alone and its "- [ ]" lines are not tasks.

The repair button removes the backslashes an old editor piled up ("1\\\\."). That editor never
escaped inside code, yet a regular expression or LaTeX in a code block was reported as damage and
rewritten. And a block fenced with ~~~ gave tasks and tags as if it were text.
"""

import _paths  # noqa: F401  (puts server/ on sys.path)
import os
import tempfile

os.environ.setdefault('NAOTA_STATE_DIR', tempfile.mkdtemp(prefix='naota-code-'))

import main  # noqa: E402,F401  (wires brain_paths)
import md_repair  # noqa: E402

HEALTHY = (
    '```python\nre.compile(r"\\\\(x\\\\)")\n```\n',
    '~~~\na \\\\[2pt] b\n~~~\n',
    'Mẫu `\\\\.` nghĩa là dấu chấm\n',
    'Dùng ``a ` \\\\* b`` nhé\n',
    '$$\n\\begin{matrix} a \\\\[2pt] b \\end{matrix}\n$$\n',
    '- mục\n\n  ```\n  \\\\.\n  ```\n',
    '```\nkhối chưa đóng \\\\.\n',
)
for text in HEALTHY:
    assert md_repair.tim_van_de(text) == [], text
    assert md_repair.sua(text) == (text, []), text

mixed = '1\\\\. Một\n\n```\n\\\\.\n```\n\n2\\\\\\\\. Hai `\\\\.` ba\\\\!\n'
fixed, kinds = md_repair.sua(mixed)
assert kinds == [md_repair.DAU_THOAT]
assert fixed == '1. Một\n\n```\n\\\\.\n```\n\n2. Hai `\\\\.` ba!\n', fixed
assert md_repair.tim_van_de(fixed) == []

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
assert md_repair.sua('```x``` a\n1\\\\. b\n')[0] == '```x``` a\n1. b\n'

print('OK - test_notes_code_untouched: all pass')
