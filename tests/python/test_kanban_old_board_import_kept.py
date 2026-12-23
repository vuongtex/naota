"""A Naota/kanban.json that cannot be read when a brain is first opened is not lost.

The file is imported once and then replaced by the mirror of the new board. A brain brought over from
another machine with a damaged or held file used to start empty, and the mirror wrote over the jobs.

Run:
    python tests/python/test_kanban_old_board_import_kept.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import json, os, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-old-board-state-')

import memory_layout, tasks  # noqa: E402,E401

failures = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


def open_brain(content):
    brain = Path(tempfile.mkdtemp(prefix='naota-old-board-brain-'))
    old = brain / 'Naota' / 'kanban.json'
    old.parent.mkdir()
    old.write_bytes(content)
    board = tasks.TasksFeature(
        tasks.TasksDeps(
            brain_root=lambda _b: str(brain),
            atomic_write_text=memory_layout.atomic_write_text,
            execute_workflow=None,
            workflows_dir=lambda _b: brain / 'workflows',
            build_system_prompt=lambda _b: '',
            aux_model=lambda: None,
            safe_tools=[],
            state_dir=Path(tempfile.mkdtemp(prefix='naota-old-board-db-')),
            scheduler_brains=lambda: ['b'],
        )
    )
    return board, old


def titles(board):
    root = board._ensure('b')
    return [t['title'] for t in board.store.list_tasks(root)]


good = json.dumps({'tasks': [{'id': 't1', 'title': 'việc cũ', 'intent': 'x', 'status': 'ready'}]}).encode()

board, old = open_brain(good)
expect('a readable old board is imported', titles(board) == ['việc cũ'])

board, old = open_brain(good[:-9])
root = board._ensure('b')
board._snapshot(root)
kept = [p.read_bytes() for p in old.parent.glob('kanban.broken-*')]
expect('a damaged one is kept aside', kept == [good[:-9]])
expect('and the new board works', titles(board) == [])

board, old = open_brain(good)
real = Path.read_bytes, Path.read_text


def held(which):
    def read(self, *args, **kwargs):
        if self == old:
            raise PermissionError(13, 'in use')
        return real[which](self, *args, **kwargs)

    return read


Path.read_bytes, Path.read_text = held(0), held(1)
try:
    root = board._ensure('b')
    board._snapshot(root)
finally:
    Path.read_bytes, Path.read_text = real
expect('a held one is not written over', old.read_bytes() == good)
expect('and is imported as soon as it can be read', titles(board) == ['việc cũ'], titles(board))
board._snapshot(root)
expect('the mirror is written again after that', json.loads(old.read_text(encoding='utf-8')).get('schema') == 2)

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
