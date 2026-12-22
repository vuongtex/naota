"""The real server is killed and started again while work waits for Claude Code.

    python tests/run.py claude_install_restart   (Linux; about two minutes)

server/main.py runs as its own process with its own scheduler. There is no `claude`, and the container's
state file says the install gave up for now. A reminder and a Kanban job come due, step aside, the server
is killed with SIGKILL, and a second one takes over. Then a `claude` arrives that writes down each
prompt it is given, so what counts is how often each job was handed to it."""

from _paths import ROOT, SERVER  # noqa: E402,F401
import contextlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

failures = []


def expect(name, cond, detail=''):
    print(('ok   ' if cond else 'FAIL ') + name + ('' if cond else f'  [{detail!r}]'), flush=True)
    if not cond:
        failures.append(name)


if os.name == 'nt':
    print('ok   (skipped: the container is Linux)')
    raise SystemExit(0)

work = Path(tempfile.mkdtemp(prefix='naota-restart-'))
brain = work / 'brains' / 'Brain Default'
state_home, bin_dir = work / 'state', work / 'bin'
for folder in (brain / 'Naota', state_home, bin_dir, work / 'home', work / 'persist' / '.cli-auto-install'):
    folder.mkdir(parents=True)
started = work / 'started.log'
notes = work / 'persist' / '.cli-auto-install' / 'claude'
with socket.socket() as probe:
    probe.bind(('127.0.0.1', 0))
    port = probe.getsockname()[1]


def say(word):
    now = int(time.time())
    notes.write_text(f'{word} {now} {now} network registry.npmjs.org\n')


env = {
    'PATH': f'{bin_dir}:/usr/bin:/bin',  # a `claude` of this machine must stay out of sight
    'HOME': str(work / 'home'),
    'PYTHONUTF8': '1',
    'NAOTA_HOST': '127.0.0.1',
    'NAOTA_PORT': str(port),
    'NAOTA_REQUIRE_LOGIN': '0',
    'NAOTA_STATE_DIR': str(state_home),
    'NAOTA_HOME_PERSIST': str(work / 'persist'),
    'BRAINS_DIR': str(work / 'brains'),
    'OBSIDIAN_VAULT_PATH': str(brain),
    'BRAIN_PATH': str(brain),
    'TMPDIR': tempfile.gettempdir(),
}
# Speaks just enough of Claude Code's stream-json to be given the prompt: notes it down and answers.
# An answer, not a failure: a failed job is handed to Claude again by the incident desk.
FAKE_CLAUDE = '''#!{python}
import json, sys
if '--version' in sys.argv:
    print('2.1.355 (Claude Code)')
    sys.exit(0)
if 'stream-json' not in ' '.join(sys.argv):
    sys.exit(1)
for line in sys.stdin:
    said = json.loads(line)
    if said.get('type') == 'control_request':
        reply = {{'subtype': 'success', 'request_id': said['request_id'], 'response': {{}}}}
        print(json.dumps({{'type': 'control_response', 'response': reply}}), flush=True)
    elif said.get('type') == 'user':
        with open({log!r}, 'a') as log:
            log.write(' '.join(job for job in ('REMINDER-JOB', 'KANBAN-JOB') if job in line) + '\\n')
        done = dict(type='result', subtype='success', is_error=False, num_turns=1, session_id='s1',
                    duration_ms=1, duration_api_ms=1, total_cost_usd=0, usage={{}}, result='All done.')
        print(json.dumps(done), flush=True)
'''
server = None


def start():
    global server
    log = open(work / 'server.log', 'a', encoding='utf-8')
    server = subprocess.Popen(
        [sys.executable, 'server/main.py'], cwd=ROOT, env=env, stdout=log, stderr=log, start_new_session=True
    )
    give_up = time.monotonic() + 120
    while time.monotonic() < give_up:
        with contextlib.suppress(OSError):
            urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=3).read()
            return
        if server.poll() is not None:
            break
        time.sleep(0.5)
    print((work / 'server.log').read_text(encoding='utf-8')[-3000:])
    raise SystemExit('FAIL the server did not start')


def kill():
    subprocess.run(['pkill', '-KILL', '-s', str(server.pid)], check=False)
    server.wait()


def reminder():
    rows = json.loads((brain / 'Naota' / 'reminders.json').read_text(encoding='utf-8'))['reminders']
    return next(row for row in rows if row['id'] == 'wait1')


def change_reminder(**fields):
    path = brain / 'Naota' / 'reminders.json'
    data = json.loads(path.read_text(encoding='utf-8')) if path.exists() else {'reminders': []}
    if not data['reminders']:
        data['reminders'].append({'id': 'wait1', 'mode': 'task', 'text': 'REMINDER-JOB', 'label': 'wait1', 'chat_id': '', 'status': 'pending'})
    data['reminders'][0].update(fields)
    path.write_text(json.dumps(data), encoding='utf-8')


def board(sql, *values):
    with contextlib.closing(sqlite3.connect(state_home / 'kanban.sqlite3', timeout=20)) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute(sql, values)]
        db.commit()
        return rows


def job():
    return board("SELECT * FROM tasks WHERE title='KANBAN-JOB'")[0]


def wait_for(question, seconds):
    give_up = time.monotonic() + seconds
    while time.monotonic() < give_up:
        with contextlib.suppress(Exception):
            if question():
                return True
        time.sleep(0.5)
    return False


try:
    say('failed')
    # The Kanban store as the server itself would have written it before the update.
    sys.path.insert(0, str(SERVER))
    from task_store import TaskStore

    store = TaskStore(state_home / 'kanban.sqlite3')
    store.ensure_board(str(brain.resolve()))
    store.enqueue(str(brain.resolve()), 'KANBAN-JOB', 'KANBAN-JOB', capability='files', status='ready')
    change_reminder(due_at=time.time() - 5)

    start()
    board("UPDATE boards SET orchestration='auto'")  # the owner's switch on the Tasks page
    expect('the reminder steps aside', wait_for(lambda: reminder().get('put_off') == 1, 90), reminder())
    expect('the Kanban job steps aside', wait_for(lambda: job()['not_before'] > time.time(), 90), job())
    before = (reminder()['due_at'], job()['not_before'])
    kill()
    expect('nothing is lost with the server', (reminder()['status'], job()['status']) == ('pending', 'ready'), (reminder(), job()))

    start()
    time.sleep(35)  # at least one round of the scheduler
    after = (reminder()['due_at'], job()['not_before'])
    expect('the new server keeps the times and starts nothing early', after == before, (before, after))
    expect('... still without using up an attempt', int(job()['attempts']) == 0, job())
    kill()

    # Claude arrives, both jobs are due, and a third server takes over.
    claude = bin_dir / 'claude'
    claude.write_text(FAKE_CLAUDE.format(python=sys.executable, log=str(started)), encoding='utf-8')
    claude.chmod(0o755)
    say('ok')
    change_reminder(due_at=time.time() - 1)
    board('UPDATE tasks SET not_before=0')
    start()
    expect('the reminder is done', wait_for(lambda: reminder()['status'] == 'done', 120), reminder())
    wait_for(lambda: 'KANBAN-JOB' in started.read_text(), 90)
    time.sleep(35)  # another round: would anything be handed over twice?
    lines = started.read_text().split('\n') if started.exists() else []
    expect('... after being handed to Claude exactly once', sum('REMINDER-JOB' in line for line in lines) == 1, lines)
    expect('the Kanban job reaches Claude too', any('KANBAN-JOB' in line for line in lines), lines)
finally:
    if server is not None and server.poll() is None:
        kill()
    if failures:
        print((work / 'server.log').read_text(encoding='utf-8')[-4000:])
    shutil.rmtree(work, ignore_errors=True)

if failures:
    print(f'\nĐỎ {len(failures)} mục: ' + ', '.join(failures))
    raise SystemExit(1)
print('\nTất cả xanh.')
