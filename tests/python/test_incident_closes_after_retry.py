"""An incident whose retried job worked closes by itself instead of staying "running again" forever.

Run:
    python tests/python/test_incident_closes_after_retry.py
"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see _paths.py)
import asyncio, os, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-incident-close-state-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import incident_desk, localefmt, main, memory_layout, once_ledger, reminders, store_guard  # noqa: E402,E401

once_ledger.configure(STATE / 'ledger.sqlite3')
failures = []


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


expect(
    'the server tells the desk when a job or a reminder works',
    all(
        f.deps.incident_worked == main.incident_desk.job_finished
        for f in (main.tasks_feature, main.reminders_feature)
    ),
)

brain = Path(tempfile.mkdtemp(prefix='naota-incident-close-brain-'))
answers = []


async def send(_chat, _text, **_card):
    return True, ''


feature = reminders.RemindersFeature(
    reminders.RemindersDeps(
        brain_root=lambda _b: str(brain),
        atomic_write_text=memory_layout.atomic_write_text,
        send_telegram=send,
        build_system_prompt=lambda _b: '',
        aux_model=lambda: None,
        readonly_tools=[],
        safe_tools=[],
        scheduler_brains=lambda: ['b'],
    )
)


async def run_task(*_a, **_k):
    return answers.pop(0)


feature._run_task = run_task


async def retry_reminder(inc):
    feature._chay_nen('b', dict(feature._record(feature._load('b'), inc['ref'])))
    return True, 'again'


async def ask(prompt):
    return f"CHOT {prompt.split('CHOT ')[1].split(':')[0]}: retry |"


desk = incident_desk.IncidentDesk(
    STATE,
    store_guard.read_json,
    memory_layout.atomic_write_text,
    localefmt.chu,
    ask_model=ask,
    retriers={'reminder': retry_reminder},
)
feature.deps.incident_hook = desk.report
feature.deps.incident_worked = desk.job_finished


def fire(*results):
    """One repeating reminder whose runs answer `results` in turn; the incident it leaves."""
    answers[:] = results
    rec = feature._create('b', 'tổng hợp đơn', mode='task', delay_min=60, repeat_min=60)

    async def go():
        feature._chay_nen('b', dict(rec))
        for _ in range(3):
            await feature.cho_viec_nen()
            await desk.drain()
            await asyncio.sleep(0)

    asyncio.run(go())
    return next(i for i in listed() if i['ref'] == rec['id'])


def listed():
    return asyncio.run(desk.list_incidents())


broken = ('', 'model overloaded')
expect('retry worked: closed', fire(broken, ('đủ 12 đơn', ''))['status'] == 'resolved')
expect('retry worked with nothing to report: closed', fire(broken, ('[SILENT]', ''))['status'] == 'resolved')
expect('retry failed again: needs the owner', fire(broken, broken)['status'] == 'needs_you')

waiting = fire(broken, broken)


async def works_later():
    desk.job_finished('reminder', waiting['ref'])
    await desk.drain()


asyncio.run(works_later())
expect('one waiting for the owner is left to the owner', next(i for i in listed() if i['id'] == waiting['id'])['status'] == 'needs_you')

# ---- a Kanban job ----
board = main.tasks_feature
kanban = board.store
root = board._ensure(str(brain))
job = kanban.get_task(kanban.enqueue(root, 'Soạn báo cáo', 'x', status='ready', capability='vault-read'))
told = []
board.deps.incident_worked = lambda source, ref: told.append((source, ref))


async def nothing(*_a, **_k):
    return None


async def finish(task, _lease, outcome):
    outcome['task'] = {**task, 'status': 'done'}


board._execute_stage, board._report, board._feed_learner = finish, nothing, nothing
asyncio.run(board._run_worker(kanban.claim(job['id'], 'w', 90), 'w'))
expect('a finished Kanban job closes its incident', told == [('kanban', job['id'])])

if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
