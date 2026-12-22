"""Switching a loop on or off, or editing it on the Tasks page, keeps what the owner wrote in the file.

The owner may add their own properties, comments and advanced fields to Naota/loops/<slug>.md in
Obsidian. Only the values that changed may be rewritten.

Run:
    python tests/python/test_loop_keeps_owner_fields.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, inspect, os, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-loop-fields-state-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import yaml  # noqa: E402

import memory_layout, self_improve  # noqa: E402,E401

failures = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


brain = Path(tempfile.mkdtemp(prefix='naota-loop-fields-brain-'))
folder = brain / 'Naota' / 'loops'
folder.mkdir(parents=True)
loops = self_improve.LoopFeature(
    self_improve.LoopDeps(
        project_root=STATE,
        state_dir=STATE,
        brain_root=lambda _b: str(brain),
        atomic_write_text=memory_layout.atomic_write_text,
        aux_model=lambda: None,
        build_system_prompt=lambda _b: '',
        readonly_tools=[],
        safe_tools=[],
    )
)


def call(path, **form):
    endpoint = next(
        r.endpoint for r in loops.router.routes if r.path == path and 'POST' in r.methods
    )
    for name, param in inspect.signature(endpoint).parameters.items():
        form.setdefault(name, getattr(param.default, 'default', None))
    return asyncio.run(endpoint(**form))


def meta_of(path):
    return yaml.safe_load(path.read_text(encoding='utf-8').split('---')[1])


SOURCE = """---
type: loop
name: Đọc tin
enabled: false # bật vào mùa bán hàng
# khách VIP hỏi nhiều
tags:
- bán hàng
- tin tức
interval_min: 30
people: {phụ trách: Lan}
ghi_chu: |
  dòng một
  dòng hai: có dấu hai chấm
ambient_mcp: true
goal: custom
---

Đọc tin trong ngành.
"""
loop_file = folder / 'đọc tin.md'
loop_file.write_text(SOURCE, encoding='utf-8')
own = ('tags', 'people', 'ghi_chu')
before = meta_of(loop_file)

reply = call('/loops/toggle', slug='đọc tin', brain='b')
after = meta_of(loop_file)
expect('the loop is switched on', reply['ok'] and after['enabled'] is True)
expect('switching keeps the fields the owner added', all(after.get(k) == before[k] for k in own))
expect('switching keeps the owner\'s comment', '# khách VIP hỏi nhiều' in loop_file.read_text(encoding='utf-8'))
expect('the task text is unchanged', loops.get_loop('b', 'đọc tin')['body'] == 'Đọc tin trong ngành.')

reply = call('/loops', name='Đọc tin sáng', slug='đọc tin', interval_min='45', body='Đọc 5 tin.', brain='b')
after = meta_of(loop_file)
expect('an edit applies', reply['ok'] and after['name'] == 'Đọc tin sáng' and after['interval_min'] == 45)
expect('an edit keeps the fields the owner added', all(after.get(k) == before[k] for k in own))
expect('an edit keeps the advanced field', after.get('ambient_mcp') is True)
expect('an edit makes no copy', [p.name for p in folder.iterdir()] == ['đọc tin.md'])
loops.save_loop('b', {**loops.get_loop('b', 'đọc tin'), 'agent': 'lan'})
loops.save_loop('b', {**loops.get_loop('b', 'đọc tin'), 'agent': ''})
expect('a cleared assistant leaves the file', 'agent' not in meta_of(loop_file))

# A list property at the end, tabs and quotes the simple line reader cannot follow: values still win.
odd = folder / 'la.md'
odd.write_text('---\n"name": \'Lạ\'\n? khoá\n: giá trị\nenabled: no\n---\nviệc\n', encoding='utf-8')
call('/loops/toggle', slug='la', brain='b')
expect('unusual YAML keeps its values too', meta_of(odd).get('khoá') == 'giá trị' and meta_of(odd)['enabled'] is True)

# Saved by Notepad with a byte order mark: still a loop.
bom = folder / 'bom.md'
bom.write_text(SOURCE, encoding='utf-8-sig')
expect('a file saved with a BOM is still listed', loops.get_loop('b', 'bom') is not None)

# A file whose frontmatter is broken is not listed; a new loop of that name must not erase it.
hurt = folder / 'bao-cao.md'
hurt.write_text('---\nname: "Báo cáo\n---\nviết báo cáo dài\n', encoding='utf-8')
call('/loops', name='Báo cáo', body='mới', brain='b')
kept = [p for p in folder.iterdir() if '.broken-' in p.name]
expect('a new loop keeps the broken file of the same name aside', len(kept) == 1 and 'viết báo cáo dài' in kept[0].read_text(encoding='utf-8'))
expect('the file set aside is not taken for a loop', all(p.suffix != '.md' for p in kept))

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
