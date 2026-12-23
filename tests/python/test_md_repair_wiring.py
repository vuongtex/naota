"""The Documents page's "notes damaged by an old editor" check, through the app's own routes.

    python tests/python/test_md_repair_wiring.py

test_md_repair.py checks the repair itself. This file checks what the app adds around it: the two
routes on main, the paths of the Documents page, the memory of brains found clean (also a file
written by a release before this one), the language of the explanation, and the page code that
reads the answers.
"""

import _paths  # noqa: F401  (puts server/ on sys.path, private temp folder)
import asyncio
import json
import os
import tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-md-repair-state-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import localefmt  # noqa: E402
import main  # noqa: E402
import md_repair  # noqa: E402

red = []
BOTH = ['frontmatter', 'dau-thoat']


def check(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        red.append(label)


def call(route, **params):
    """The route's answer as (status, body), whether it returned a dict or a JSON error reply."""
    reply = asyncio.run(route(**params))
    if isinstance(reply, dict):
        return 200, reply
    return reply.status_code, json.loads(reply.body)


def visit(**params):
    return call(main.files_md_hong, brain='brain', **params)


def press(paths=''):
    return call(main.files_md_hong_sua, brain='brain', paths=paths)


def raw(path):
    return path.read_bytes().decode('utf-8')


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode('utf-8'))


def use_brain(folder):
    main._brain_root = lambda brain: str(folder)
    main.BRAINS_DIR = str(folder.parent)


os.environ['NAOTA_HOST'] = '0.0.0.0'  # a public host caps file access at the brain root
for name in ('NAOTA_FILES_ROOT', 'NAOTA_REQUIRE_LOGIN'):
    os.environ.pop(name, None)

# ---- 1. the repair as the app loads it: damaged notes heal, code and healthy notes stay ----
HEALED = (
    ('both kinds at once',
     '* * *\n\nstatus: active  \npriority: high  \n\n* * *\n\n# Kế Hoạch\n\n## 1\\\\. Tóm tắt\n\n-   Mục A\n',
     '---\nstatus: active\npriority: high\n---\n\n# Kế Hoạch\n\n## 1. Tóm tắt\n\n-   Mục A\n', BOTH),
    ('a list inside the info block',
     '* * *\n\ntype: wiki  \ntags:  \n\\- một  \n\\- hai  \n\n* * *\n\n# Note\n',
     '---\ntype: wiki\ntags:\n- một\n- hai\n---\n\n# Note\n', BOTH[:1]),
    ('a workflow file: steps lost their indent, names repeat',
     '* * *\n\ntype: workflow  \nname: Bán 1-1  \nsteps:  \n\\- agent: thau-hieu  \ntask: Đọc lời khách  \n'
     '\\- agent: viet-bai  \ntask: Viết bản nháp  \n\n* * *\n\nThân\n',
     '---\ntype: workflow\nname: Bán 1-1\nsteps:\n- agent: thau-hieu\ntask: Đọc lời khách\n'
     '- agent: viet-bai\ntask: Viết bản nháp\n---\n\nThân\n', BOTH[:1]),
    ('names with spaces',
     '* * *\n\ndate created: 2026-01-01  \ndate modified: 2026-02-03  \n\n* * *\n\nThân\n',
     '---\ndate created: 2026-01-01\ndate modified: 2026-02-03\n---\n\nThân\n', BOTH[:1]),
    ('one line, a name with accents', '* * *\n\nngười phụ trách: Hà Nội  \n\n* * *\n\nThân\n',
     '---\nngười phụ trách: Hà Nội\n---\n\nThân\n', BOTH[:1]),
    ('a name of five words', '* * *\n\ntype: wiki  \nngày cập nhật cuối cùng: 2026-01-01  \n\n* * *\n\nThân\n',
     '---\ntype: wiki\nngày cập nhật cuối cùng: 2026-01-01\n---\n\nThân\n', BOTH[:1]),
    ('text around code', '1\\\\. Một\n\n```\n\\\\.\n```\n\n2\\\\\\\\. Hai `\\\\.` ba\\\\!\n',
     '1. Một\n\n```\n\\\\.\n```\n\n2. Hai `\\\\.` ba!\n', BOTH[1:]),
    ('a one-line fence is inline code', '```x``` a\n1\\\\. b\n', '```x``` a\n1. b\n', BOTH[1:]),
)
for label, damaged, healed, kinds in HEALED:
    check(f'healed: {label}', md_repair.repair_text(damaged) == (healed, kinds), md_repair.repair_text(damaged))
    check(f'healed once is healed for good: {label}', md_repair.repair_text(healed) == (healed, []))

HEALTHY = (
    '---\nstatus: ok\n---\n\n# Note\n',
    '# Bài\n\n* * *\n\nĐoạn sau.\n',
    '* * *\n\nĐây là một câu văn bình thường.\n\n* * *\n\n# Bài\n',
    '* * *\n\nstatus: active\n\n# Bài\n',
    '## 1\\. Tóm tắt\n',
    'Gõ \\* để in sao\n',
    'C:\\\\Users\\\\note.md\n',
    '',
    'Xin chào.\n',
    '```python\nre.compile(r"\\\\(x\\\\)")\n```\n',
    '~~~\na \\\\[2pt] b\n~~~\n',
    'Mẫu `\\\\.` nghĩa là dấu chấm\n',
    'Dùng ``a ` \\\\* b`` nhé\n',
    '$$\n\\begin{matrix} a \\\\[2pt] b \\end{matrix}\n$$\n',
    '- mục\n\n  ```\n  \\\\.\n  ```\n',
    '```\nkhối chưa đóng \\\\.\n',
    '---\nnguon: ["C:\\\\Users\\\\ADMIN\\\\*.jsonl"]\n---\n\nThân\r\n',
)
untouched = [text for text in HEALTHY if md_repair.repair_text(text) != (text, [])]
check(f'{len(HEALTHY)} healthy notes come back as they were', not untouched, untouched)

# ---- 2. the routes: checking never writes, repairing writes the right files ----
scratch = Path(tempfile.mkdtemp(prefix='naota-md-repair-brain-')).resolve()
brain_dir = scratch / 'brains' / 'Bộ Não'
broken = brain_dir / '06 - Sources' / 'ke-hoach.md'
windows = brain_dir / 'windows.md'
healthy = brain_dir / 'note-lanh.md'
ruled = brain_dir / 'hr-giua-bai.md'
hidden = brain_dir / '.obsidian' / 'an.md'
library = brain_dir / 'node_modules' / 'goi' / 'README.md'
DAMAGED = HEALED[0][1]
put(broken, DAMAGED)
put(windows, '* * *\r\n\r\ntype: wiki  \r\n\r\n* * *\r\n\r\nThân  \r\ndòng hai\r\n')
put(healthy, '---\nstatus: ok\n---\n\n# Lành\n')
put(ruled, '# Bài\n\n* * *\n\nĐoạn sau.\n')
put(hidden, DAMAGED)
put(library, DAMAGED)
use_brain(brain_dir)

status, found = visit()
names = sorted(item['name'] for item in found['items'])
check('check: lists the damaged notes only, not hidden or library folders', names == ['ke-hoach.md', 'windows.md'], found)
first = next(item for item in found['items'] if item['name'] == 'ke-hoach.md')
check('check: the path is the Documents page path', first['path'] == '06 - Sources/ke-hoach.md', first)
check('check: both kinds, in the order the page expects', first['van_de'] == BOTH, first)
check('check: the explanation is a sentence, not the codes', len(first['mo_ta']) > 40 and 'frontmatter' not in first['mo_ta'])
check('check: says whether it stopped early', found['cham_nguong'] is False)
check('CANARY: checking writes nothing to the notes', raw(broken) == DAMAGED)

before = (raw(healthy), raw(ruled), raw(hidden), raw(library))
status, done = press(json.dumps([item['path'] for item in found['items']]))
check('repair: answers ok with what it repaired', status == 200 and done['ok'] is True and len(done['da_sua']) == 2 and done['loi'] == [], done)
check('repair: names the kinds repaired', {row['name']: row['van_de'] for row in done['da_sua']}.get('ke-hoach.md') == BOTH)
check('repair: the note on disk is healed', raw(broken) == HEALED[0][2], raw(broken))
check('repair: a Windows note keeps its line endings and its body', raw(windows) == '---\r\ntype: wiki\r\n---\r\n\r\nThân  \r\ndòng hai\r\n', repr(raw(windows)))
check('CANARY: healthy, hidden and library files are not touched', (raw(healthy), raw(ruled), raw(hidden), raw(library)) == before)
check('repair: no temp file is left in the brain', not [p.name for p in brain_dir.rglob('*.tmp')])
check('after the repair the check finds nothing', visit()[1]['items'] == [])

put(broken, DAMAGED)
second = broken.with_name('note-2.md')
put(second, DAMAGED)
status, picked = press(json.dumps(['06 - Sources/note-2.md']))
check('repair by list: only the chosen note', [row['name'] for row in picked['da_sua']] == ['note-2.md'] and raw(broken) == DAMAGED, picked)
status, everything = press('')
check('repair with no list: every damaged note', [row['name'] for row in everything['da_sua']] == ['ke-hoach.md'] and raw(broken) == HEALED[0][2], everything)

put(broken, DAMAGED)
outside = scratch / 'ngoai.md'
put(outside, DAMAGED)
status, refused = press(json.dumps(['../../ngoai.md', '06 - Sources/ke-hoach.md']))
check('a path outside the brain is refused in words, the rest still heals',
      [row['path'] for row in refused['loi']] == ['../../ngoai.md'] and len(refused['loi'][0]['loi']) > 20
      and [row['name'] for row in refused['da_sua']] == ['ke-hoach.md'] and raw(outside) == DAMAGED, refused)
status, unreadable = press('{not a list')
check('an unreadable list: 400 with the sentence in `error`, where the page reads it',
      status == 400 and len(unreadable.get('error', '')) > 10, (status, unreadable))

# ---- 3. the memory of clean brains ----
BOOK = STATE / 'md_hong_da_soi.json'
clean = scratch / 'brains' / 'Sạch'
put(clean / 'a.md', '# lành\n')
use_brain(clean)
check('first visit of a clean brain: nothing to offer', visit()[1] == {'items': [], 'cham_nguong': False})
put(clean / 'chep-vao.md', DAMAGED)  # copied in afterwards: only a forced check may read it
check('later visits answer from memory, without reading the brain', visit()[1] == {'items': [], 'cham_nguong': False, 'bo_qua': 'da-soi-sach'})
check('force=1 reads the brain again', [item['name'] for item in visit(force='1')[1]['items']] == ['chep-vao.md'])
check('a brain still damaged is read on every visit', len(visit()[1]['items']) == 1 and len(visit()[1]['items']) == 1)
put(clean / 'chep-vao.md', '# lành\n')
visit()  # clean again, and remembered
unseen = scratch / 'brains' / 'Chưa Soi'
put(unseen / 'x.md', DAMAGED)
use_brain(unseen)
check('the clean mark of one brain does not hide another', len(visit()[1]['items']) == 1)
marks = json.loads(BOOK.read_text('utf-8'))
entry = marks[str(clean.resolve())]
check('the memory file keeps its name, key and fields', entry['sach'] is True and isinstance(entry['ts'], float), marks)

# A memory file exactly as the release before this one wrote it (one-space indent, float seconds).
older = scratch / 'brains' / 'Từ Bản Trước'
put(older / 'x.md', DAMAGED)
other_key = str((scratch / 'brains' / 'Khác').resolve())
BOOK.write_text(
    '{\n %s: {\n  "sach": true,\n  "ts": 1797988849.3494644\n },\n %s: {\n  "sach": false,\n  "ts": 1797988850.5\n }\n}'
    % (json.dumps(str(older.resolve()), ensure_ascii=False), json.dumps(other_key, ensure_ascii=False)),
    encoding='utf-8',
)
use_brain(older)
check('a clean mark written by the earlier release is honoured', visit()[1].get('bo_qua') == 'da-soi-sach')
visit(force='1')
marks = json.loads(BOOK.read_text('utf-8'))
check('writing a mark keeps the marks of other brains', marks[other_key] == {'sach': False, 'ts': 1797988850.5} and marks[str(older.resolve())]['sach'] is False, marks)
BOOK.write_text('{broken', encoding='utf-8')
check('a broken memory file means: not checked yet', len(visit()[1]['items']) == 1)

# ---- 4. the explanation follows the reader's language ----
asked = localefmt._UI_YEU_CAU.set('en')
english = visit()[1]['items'][0]['mo_ta']
localefmt._UI_YEU_CAU.reset(asked)
asked = localefmt._UI_YEU_CAU.set('vi')
vietnamese = visit()[1]['items'][0]['mo_ta']
localefmt._UI_YEU_CAU.reset(asked)
check('English reader, English sentence; Vietnamese reader, Vietnamese sentence',
      english == ' '.join(md_repair.MSG[kind][1] for kind in BOTH) and vietnamese == ' '.join(md_repair.MSG[kind][0] for kind in BOTH),
      (english, vietnamese))
use_brain(scratch / 'brains' / 'Không Có')
asked = localefmt._UI_YEU_CAU.set('en')
missing_en, pressed_en = visit(), press('{not a list')
localefmt._UI_YEU_CAU.reset(asked)
asked = localefmt._UI_YEU_CAU.set('vi')
missing_vi = visit()
localefmt._UI_YEU_CAU.reset(asked)
check('a brain that is not there: 400 with the sentence in the reader\'s language',
      missing_en == (400, {'error': md_repair.MSG['no_brain'][1]}) and missing_vi == (400, {'error': md_repair.MSG['no_brain'][0]}),
      (missing_en, missing_vi))
check('the repair button answers in the reader\'s language too', pressed_en == (400, {'error': md_repair.MSG['bad_paths'][1]}), pressed_en)
picked_by = []
real_scan = md_repair.scan
md_repair.scan = lambda hooks, brain, force, pick: picked_by.append(pick) or real_scan(hooks, brain, force, pick)
visit()
md_repair.scan = real_scan
check('the route hands the repair a sentence picker, never a language code',
      len(picked_by) == 1 and callable(picked_by[0]) and picked_by[0]('a', 'b') in ('a', 'b'), picked_by)
use_brain(older)

# ---- 5. the page code that reads these answers ----
console_js = (_paths.DASHBOARD / 'console.js').read_text(encoding='utf-8')


def console_has(*snippets):
    return all(snippet in console_js for snippet in snippets)


check('the Documents page checks on entry', console_has('async function soiMdHong()', 'soiMdHong();', '/files/md-hong?brain='))
check('CANARY: nothing damaged, nothing drawn', console_has('if (!list.length || !fixEl.isConnected) return;'))
check('an error answer keeps the page silent', console_has('if (!resp.ok) return;'))
check('repair-all and later buttons are there', console_has('id="fmFixGo"', 'id="fmFixNo"'))
check('the page reads items, mo_ta, da_sua, loi and error', console_has(').items || []', 'item.mo_ta', 'data.da_sua || []', 'data.loi || []', 'data.error'))
check('after a repair the file list reloads', console_has('if (fixedCount) load(cur);'))
check('the note name keeps its room and shows in full on hover', console_has('.fm-fix-name{display:flex;flex:1;min-width:40%', 'class="fm-fix-name" title="${esc(shown)}"'))
check('the reason wraps, and a phone shows it under the name', console_has('overflow-wrap:anywhere', '.fm-fix-row em{grid-column:2}') and '.fm-fix-row em{display:none}' not in console_js)
vi_words = json.loads((_paths.DASHBOARD / 'i18n' / 'vi.json').read_text(encoding='utf-8'))
check('files that could not be written are counted, not swallowed', console_has('cs.fm_fix_done_c') and 'không ghi được' in vi_words.get('cs.fm_fix_done_c', ''))

print()
if red:
    print(f'FAIL - test_md_repair_wiring: {len(red)} red: ' + '; '.join(red))
    raise SystemExit(1)
print('OK - test_md_repair_wiring: all pass')
