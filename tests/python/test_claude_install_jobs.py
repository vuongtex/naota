"""Scheduled work that needs Claude Code before the container has it: put off, never lost, never twice.

    python tests/run.py claude_install_jobs

Reminders, loops and Kanban with their real stores and ticks; only the engine's own run is a stub.
The install has already given up for now (state `failed`), which used to end such work for good.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import contextlib
import json
import os
import sys
import tempfile
import time
from pathlib import Path

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

work = Path(tempfile.mkdtemp(prefix='naota-claude-jobs-'))
os.environ['NAOTA_HOME_PERSIST'] = str(work)
os.environ['NAOTA_STATE_DIR'] = str(work / 'state')
os.environ.pop('NAOTA_CLI_STATE_DIR', None)

import claude_cli
import claude_sdk_engine
import cli_autoinstall
import reminders
import self_improve
import tasks

failures = []


def expect(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{detail!r}]'))
    if not cond:
        failures.append(name)


(work / '.cli-auto-install').mkdir()
(work / 'state').mkdir(exist_ok=True)
found = {'path': None}
claude_cli.find_claude_cli = lambda: found['path']
ran, owner_notices, posted = [], [], []
cli_autoinstall.tell_owner = owner_notices.append


def state(word):
    now = int(time.time())
    line = f'{word} {now} {now} network registry.npmjs.org\n'
    (work / '.cli-auto-install' / 'claude').write_text(line)


def no_claude():
    found['path'] = None
    state('failed')


def claude_arrives():
    found['path'] = str(work / 'claude')
    state('ok')


async def fake_run(self, prompt):
    ran.append(self.tag)
    yield {'type': 'final', 'content': 'DONE'}


claude_sdk_engine.ClaudeSDK.query = fake_run
claude_sdk_engine._SDK_OK = True


def save_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding='utf-8')


async def send(chat_id, text, viec=None, web='', brain='', dedup=''):
    posted.append(text)
    return True, ''


brain = work / 'brain'
brain.mkdir()

# ---- Reminders ----
feature = reminders.RemindersFeature(
    reminders.RemindersDeps(
        brain_root=lambda _brain: str(brain),
        atomic_write_text=save_text,
        send_telegram=send,
        build_system_prompt=lambda _brain: '',
        aux_model=lambda: None,
        safe_tools=[],
        readonly_tools=[],
        scheduler_brains=lambda: [str(brain)],
    )
)


def add_reminder(rid, mode='task', **extra):
    data = feature._load(str(brain))
    row = {'id': rid, 'mode': mode, 'text': f'job {rid}', 'label': rid, 'chat_id': '', 'status': 'pending'}
    data.setdefault('reminders', []).append({**row, 'due_at': time.time() - 1, **extra})
    feature._save(str(brain), data)


def saved(rid):
    return next(row for row in feature._load(str(brain))['reminders'] if row['id'] == rid)


def make_due(rid):
    data = feature._load(str(brain))
    next(row for row in data['reminders'] if row['id'] == rid)['due_at'] = time.time() - 1
    feature._save(str(brain), data)


async def rounds(count=1):
    for _ in range(count):
        await feature.tick()
        await feature.cho_viec_nen()


no_claude()
add_reminder('once')
add_reminder('gone')
add_reminder('plain', mode='notify')
asyncio.run(rounds(3))
row = saved('once')
expect('a one-time job stays pending', row['status'] == 'pending', row)
expect('... and comes back in about two minutes', 60 < row['due_at'] - time.time() < 130, row)
expect('... having used up no network retry', not row.get('retry_count'), row)
expect('a plain reminder in the same round goes out', any('job plain' in text for text in posted), posted)
expect('the jobs post no error of their own', len(posted) == 1, posted)
expect('the owner hears about it once, with what is blocked', len(owner_notices) == 1 and 'registry.npmjs.org' in owner_notices[0], owner_notices)
gaps = []
for _ in range(5):
    make_due('once')
    asyncio.run(rounds())
    gaps.append(round((saved('once')['due_at'] - time.time()) / 60))
expect('the gaps grow, up to 15 minutes', gaps == [5, 10, 15, 15, 15], gaps)
expect('... for as long as it takes', saved('once')['status'] == 'pending' and not ran)
# Stop on a job that waits: it was not running, so Stop used to answer "not running" and the job ran
# anyway once Claude was there.
add_reminder('stopped')
asyncio.run(rounds())
add_reminder('daily', repeat_min=1440)
asyncio.run(rounds())
press_stop = next(r.endpoint for r in feature._make_router().routes if r.path == '/reminders/stop')
answer = asyncio.run(press_stop(id='stopped'))
expect('Stop on a waiting job says what it did', answer['ok'] and 'Claude Code' in answer['message'], answer)
expect('... a one-time job is cancelled', saved('stopped')['status'] == 'cancelled', saved('stopped'))
answer = asyncio.run(press_stop(id='daily'))
row = saved('daily')
expect('... a repeating one skips to its next time', answer['ok'] and row['status'] == 'pending', row)
expect('... which is a day away, waiting for nothing', row['due_at'] - time.time() > 23 * 3600 and not row.get('put_off'), row)
answer = asyncio.run(press_stop(id='plain'))
expect('a job that neither runs nor waits is still "not running"', not answer['ok'], answer)
feature.cancel(str(brain), 'daily')

feature.cancel(str(brain), 'gone')
claude_arrives()
make_due('once')
make_due('gone')
posted.clear()
asyncio.run(rounds(3))
expect('Claude arrives: the job runs exactly once', len(ran) == 1 and saved('once')['status'] == 'done', (ran, saved('once')))
expect('... and its result is delivered once', posted == ['DONE'], posted)
expect('a job cancelled meanwhile never runs', saved('gone')['status'] == 'cancelled', saved('gone'))
no_claude()
ran.clear()
add_reminder('hourly', repeat_min=60, due_at=time.time() - 3 * 3600)
asyncio.run(rounds())
make_due('hourly')
asyncio.run(rounds())
claude_arrives()
make_due('hourly')
asyncio.run(rounds(3))
row = saved('hourly')
expect('a repeating job catches up with one run, then goes on as scheduled', len(ran) == 1 and row['due_at'] > time.time() and not row.get('put_off'), (ran, row))

# ---- Loops ----
loops = self_improve.LoopFeature(
    self_improve.LoopDeps(
        build_system_prompt=lambda _brain: 'SYS',
        brain_root=lambda _brain: str(brain),
        aux_model=lambda: None,
        atomic_write_text=save_text,
        project_root=work,
        state_dir=work / 'state',
        safe_tools=['Read'],
        readonly_tools=['Read'],
    )
)
loops.scheduler_brains = lambda: ['brain']
(brain / 'Naota' / 'loops').mkdir(parents=True, exist_ok=True)
for slug in ('needs-claude', 'other-brain'):
    save_text(
        brain / 'Naota' / 'loops' / f'{slug}.md',
        f'---\nname: {slug}\ngoal: custom\nmode: suggest\ninterval_min: 10\nenabled: true\n---\ndo it\n',
    )
other_runs = []


class OtherEngine:
    def is_available(self):
        return True

    async def query(self, prompt):
        other_runs.append(1)
        yield {'type': 'final', 'content': 'fine'}


real_make = loops._make_cli
loops._make_cli = lambda loop, *a, **k: OtherEngine() if loop['slug'] == 'other-brain' else real_make(loop, *a, **k)
now = time.time()
loops._update_state('brain', 'needs-claude', last_run=now - 9000)
loops._update_state('brain', 'other-brain', last_run=now - 3000)


async def loop_rounds(count):
    for _ in range(count):
        await loops.tick()
        await loops.wait_background()


no_claude()
ran.clear()
asyncio.run(loop_rounds(3))
entry = loops.read_state('brain')['needs-claude']
expect('the loop without Claude steps back', entry.get('not_before', 0) > time.time() and not entry.get('fail_streak'), entry)
expect('... and the other loop gets its turn', other_runs == [1], other_runs)
claude_arrives()
loops._update_state('brain', 'needs-claude', not_before=0)
asyncio.run(loop_rounds(3))
entry = loops.read_state('brain')['needs-claude']
expect('Claude arrives: the loop runs once and is back to normal', ran == ['loop'] and not entry.get('put_off'), (ran, entry))

# ---- Kanban ----


async def accept(*args, **kwargs):
    return True


async def no_workflow(*args, **kwargs):
    return
    yield


board = tasks.TasksFeature(
    tasks.TasksDeps(
        brain_root=lambda _brain: str(brain),
        atomic_write_text=save_text,
        execute_workflow=no_workflow,
        workflows_dir=lambda _brain: brain / 'workflows',
        build_system_prompt=lambda _brain: 'system',
        aux_model=lambda: None,
        safe_tools=['Read'],
        state_dir=work / 'state',
        scheduler_brains=lambda: [str(brain)],
        report=accept,
    )
)
no_claude()
ran.clear()
job = board.store.enqueue(str(brain), 'Report', 'write the report', capability='files', status='ready')
job_id = job['id'] if isinstance(job, dict) else job


async def work_on(task_id):
    leased = board.store.claim(task_id, 'w1', 90)
    await board._run_worker(leased, 'w1')
    return board.store.get_task(task_id)


row = asyncio.run(work_on(job_id))
expect('a Kanban job goes back to ready for later', row['status'] == 'ready' and row['not_before'] > time.time(), row)
expect('... without using up an attempt', int(row['attempts']) == 0 and not ran, row)
expect('... and says why on the card', 'Claude Code' in str(row.get('block_reason')), row)
for _ in range(5):
    row = asyncio.run(work_on(job_id))
expect('... however long it takes', row['status'] == 'ready' and int(row['attempts']) == 0, row)
claude_arrives()
row = asyncio.run(work_on(job_id))
expect('Claude arrives: the job is done', row['status'] in ('done', 'review'), row)
expect('... after exactly one working run', sum(tag.endswith(':execute') for tag in ran) == 1, ran)
expect('all of it cost the owner one notice', len(owner_notices) == 1, owner_notices)

# ---- What the owner hears, and when ----
cli_autoinstall._told.clear()
owner_notices.clear()


def state_line(word, why, where):
    now = int(time.time())
    (work / '.cli-auto-install' / 'claude').write_text(f'{word} {now} {now} {why} {where}\n')


found['path'] = None
state_line('installing', '-', '-')
for _ in range(50):
    cli_autoinstall.put_off(0)
expect('while it installs: one notice, that work waits', len(owner_notices) == 1 and 'registry' not in owner_notices[0], owner_notices)
state_line('failed', 'network', 'registry.npmjs.org,downloads.claude.ai')
for _ in range(50):
    cli_autoinstall.put_off(3)
expect('the install gives up: one more, with the address and the ways out', len(owner_notices) == 2 and all(word in owner_notices[1] for word in ('registry.npmjs.org', 'downloads.claude.ai', 'NAOTA_CLAUDE_BIN')), owner_notices)
state_line('failed', 'nospace', '800,120')
for _ in range(50):
    cli_autoinstall.put_off(3)
expect('another reason is news again', len(owner_notices) == 3 and '120 MB' in owner_notices[2], owner_notices)

# ---- A backup brain that is broken ----
import aux_engine

calls = []


class WrongKey:
    provider, model, api_key = 'openrouter', 'some/model', 'sk-wrong'

    def is_available(self):
        return True

    async def query(self, prompt):
        calls.append(self.api_key)
        yield {'type': 'error', 'content': 'openrouter: 401 invalid api key'}


backup = WrongKey()


def with_backup(*args, **kwargs):
    return aux_engine._FallbackChain([claude_cli.claude_engine(system_prompt='x', cwd=str(brain), tag='dispatch'), backup])


board._base_cli = with_backup
job = board.store.enqueue(str(brain), 'Two brains', 'write it', capability='files', status='ready')
job_id = job['id'] if isinstance(job, dict) else job
for _ in range(4):
    row = asyncio.run(work_on(job_id))
    aux_engine._COOLDOWN.clear()  # an ordinary rest only moves a link to the back, it is still asked
expect('its own error is what the card shows first', str(row['block_reason']).startswith('openrouter: 401'), row['block_reason'])
expect('... the job is kept all the same', row['status'] == 'ready' and int(row['attempts']) == 0, row)
expect('... and it is not asked again on every try', calls == ['sk-wrong'], calls)
backup.api_key = 'sk-right'
row = asyncio.run(work_on(job_id))
expect('a corrected key is tried at once', calls == ['sk-wrong', 'sk-right'], calls)

if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
