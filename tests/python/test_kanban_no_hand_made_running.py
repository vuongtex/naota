"""Only the dispatcher marks a job as running. Set by hand it had no worker: the page showed it
running until the next restart, and it could not be moved or cancelled.

Run:
    python tests/python/test_kanban_no_hand_made_running.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, os, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-hand-running-state-')

import memory_layout, tasks  # noqa: E402,E401

failures = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(label)


brain = Path(tempfile.mkdtemp(prefix='naota-hand-running-brain-'))
board = tasks.TasksFeature(
    tasks.TasksDeps(
        brain_root=lambda _b: str(brain),
        atomic_write_text=memory_layout.atomic_write_text,
        execute_workflow=None,
        workflows_dir=lambda _b: brain / 'workflows',
        build_system_prompt=lambda _b: '',
        aux_model=lambda: None,
        safe_tools=[],
        state_dir=Path(tempfile.mkdtemp(prefix='naota-hand-running-db-')),
        scheduler_brains=lambda: ['b'],
    )
)
move = next(r.endpoint for r in board.router.routes if r.path == '/kanban/task/move')
job = board.store.enqueue(board._ensure('b'), 'soạn bài', 'x', status='todo')


def move_to(status):
    return asyncio.run(move(id=job, status=status, brain='b')), board.store.get_task(job)['status']


reply, status = move_to('running')
expect('running is refused', not reply['ok'] and status == 'todo', (reply, status))
reply, status = move_to('done')
expect('the other moves work as before', reply['ok'] and status == 'done', (reply, status))

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
