"""Saving new acceptance criteria on a Team job left the recheck parked in acceptance_checking.

Run it with `python tests/run.py team_spawn_worker_798`.

Why it broke: route bodies execute on a worker thread, and the body of
`PUT /teams/{id}/tasks/{task}/acceptance` queued its recheck in a way that wanted an event loop on
the thread that CALLS it. From the worker thread that raised "RuntimeError: There is no current
event loop in thread 'asyncio_0'" after the job had already switched to acceptance_checking, so
nothing ever moved it on. The checks go through the real address of a running main.app, with a
scripted engine: the job must leave acceptance_checking on its own after such a save.
"""

from _paths import SERVER  # noqa: E402,F401
import asyncio
import os
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-team-spawn-798-')
BRAIN = Path(tempfile.mkdtemp(prefix='naota-team-spawn-798-brain-')).resolve()
(BRAIN / 'agents').mkdir()
(BRAIN / 'agents' / 'lan.md').write_text(
    '---\nname: Lan\nrole: Thành viên\n---\nBạn là Lan.\n', encoding='utf-8'
)

import main  # noqa: E402
import _team_harness as TR  # noqa: E402

failures = []


def check(label, passed, shown_on_fail=None):
    tail = '' if passed or shown_on_fail is None else f'  {shown_on_fail}'
    print(('ok   ' if passed else 'FAIL ') + label + tail)
    if not passed:
        failures.append(label)


def engine_for(team, agent_key, role):
    async def answer(request):
        return {'text': 'Đã viết xong bản nháp.'}

    return 'fake', 'fake-model', answer


NEEDS_FILE = {'criteria': [{'kind': 'file_exists', 'path': 'out/bai.md'}], 'fix_rounds': 0}
Q = {'brain': str(BRAIN)}
kanban = main.tasks_feature.store

with TR.LiveHost(main, engine_for) as host:
    web = host.client
    made = web.post('/teams', params=Q, json={'name': 'Nội dung', 'members': ['lan'], 'leader_slug': 'lan'})
    team = made.json()['team']
    path = f"/teams/{team['team_id']}"

    def turns():
        return web.get(f'{path}/turns', params=Q).json()['turns']

    # A paused team keeps the job waiting until its criteria are in place.
    web.patch(path, params=Q, json={'status': 'paused'})
    job = web.post(
        f'{path}/messages', params=Q,
        json={'text': 'Viết bài', 'as_job': True, 'client_msg_id': 'j1', 'mentions': [team['leader_key']]},
    ).json()['task_id']
    first = web.put(f'{path}/tasks/{job}/acceptance', params=Q, json=NEEDS_FILE)
    web.patch(path, params=Q, json={'status': 'active'})
    host.idle()
    host.run(asyncio.sleep, 0.3)
    host.idle()
    stopped = kanban.get_task(job)
    check(
        'setup: without its file the job stops at acceptance_failed',
        first.status_code == 200 and stopped['block_kind'] == 'acceptance_failed',
        (first.text, stopped['status'], stopped['block_kind']),
    )

    # The save that used to park the job: there is a product, so it is checked again, not made again.
    (BRAIN / 'out').mkdir()
    (BRAIN / 'out' / 'bai.md').write_text('Bài viết', encoding='utf-8')
    turns_before = len(turns())
    saved = web.put(f'{path}/tasks/{job}/acceptance', params=Q, json=NEEDS_FILE)
    for _ in range(100):
        now = kanban.get_task(job)
        if now['status'] == 'done':
            break
        host.run(asyncio.sleep, 0.05)
    check(
        'a recheck queued from a route body (worker thread) actually runs and closes the job',
        saved.status_code == 200 and now['status'] == 'done',
        (saved.text, now['status'], now['block_kind'], now['block_reason']),
    )
    check(
        'and no model was asked again for it',
        len(turns()) == turns_before == 1,
        turns(),
    )
    for _ in range(100):
        if not host.api.main._running:
            break
        host.run(asyncio.sleep, 0.05)
    check('a finished background job is no longer held', not host.api.main._running, host.api.main._running)

if failures:
    raise SystemExit(f'{len(failures)} FAIL')
print('\nPASS - test_team_spawn_worker_798')
