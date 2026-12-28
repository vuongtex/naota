"""The health scan inside the real server. Every ledger is written by the module that owns it, then
read back by the page's address, by a department mandate and by the command.

    python tests/run.py health_scan_wiring        (no network, no model call)
"""

from _paths import ROOT  # noqa: E402
import asyncio, errno, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from types import SimpleNamespace

HOME = Path(tempfile.mkdtemp(prefix='naota-health-wiring-'))
STATE, BRAIN = HOME / 'state', HOME / 'brains' / 'Bộ não shop'
STATE.mkdir()
(BRAIN / 'Naota').mkdir(parents=True)
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import httpx  # noqa: E402

import main  # noqa: E402
import memory_layout, reminders, self_improve, task_store, team_host, webhook_hub, webhook_rollback  # noqa: E402,E401

NOW = time.time()
failures = []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label, '' if passed else detail)
    if not passed:
        failures.append(label)


# ---- the owners of the five ledgers write them
board = task_store.TaskStore(STATE / 'kanban.sqlite3')  # stays open, as in the running app


def broken_job(title, age, kind, reason, root=BRAIN):
    task_store.now = lambda: NOW - age
    job = board.enqueue(str(root), title, title, status='ready', dedupe_title=False)
    board.claim(job, 'w')
    board.block(job, 'w', kind, reason)
    task_store.now = time.time
    return job


first = broken_job('Đăng bài 1', 7200.25, 'crash', 'Drive refused the upload, attempt 2 of 5')
second = broken_job('Gọi kho', 60.123456, 'crash', 'api_key=sk-live-9f8e7d6c5b4a is not valid')
broken_job('Chờ ảnh', 50, 'needs_input', 'Cần chọn ảnh')
broken_job('Hết lượt', 50, 'limit', 'usage limit reached')
broken_job('Chưa đạt', 50, 'acceptance_failed', 'thiếu bảng giá')
broken_job('Kho khác', 40, 'crash', 'disk full', HOME / 'brains' / 'khac')
broken_job('Cũ', 3 * 86400, 'crash', 'old trouble')


async def sent(*_a, **_k):
    return True, ''


class FailingEngine:
    max_wall_s = None

    def is_available(self):
        return True

    async def query(self, _prompt):
        yield {'type': 'error', 'content': 'Google Sheets quota'}


async def write_the_others():
    shared = dict(brain_root=lambda _b: str(BRAIN), atomic_write_text=memory_layout.atomic_write_text,
                  build_system_prompt=lambda _b: '', aux_model=lambda: None, readonly_tools=[], safe_tools=[])
    alarm = reminders.RemindersFeature(reminders.RemindersDeps(
        send_telegram=sent, scheduler_brains=lambda: ['b'], **shared))
    create = next(r.endpoint for r in alarm.router.routes if r.path == '/reminders' and 'POST' in r.methods)
    await create({'text': 'Gửi lịch ca', 'delay_min': 60, 'brain': 'b', 'allow_no_channel': True})
    entry = alarm._load('b')['reminders'][-1]
    outcome = reminders._Outcome(error='Drive refused the upload, attempt 4 of 5')
    await alarm._record_firing('b', entry, outcome, None, 0, False, '')
    loops = self_improve.LoopFeature(self_improve.LoopDeps(project_root=STATE, state_dir=STATE, **shared))
    loops._make_cli = lambda *_a, **_k: FailingEngine()
    loops.save_loop('b', {'slug': 'canh-kho', 'enabled': True, 'body': 'xem kho'})
    for _ in range(3):
        await loops.run_cycle('b', 'canh-kho', 'auto')
    main.scheduler_glue._sandbox_text_turn = lambda *_a: asyncio.sleep(0, '')
    main._notify_owner = main.scheduler_glue.alert_owner_telegram = sent
    main.incident_desk.report('kanban', first, brain=str(BRAIN), title='Đăng bài 1', error='disk full')
    await main.incident_desk.drain()


asyncio.run(write_the_others())
lead = [{'id': 'wh_1', 'name': 'Lead', 'brain': str(BRAIN), 'enabled': True, 'target': 'task', 'text': 'x',
                      'token_hash': 'h', 'history': [{'at': NOW - 30, 'status': 'failed', 'result': 'engine timeout'},
                                                     {'at': NOW - 20, 'status': 'done', 'result': 'ok'}]}]
(STATE / 'webhooks.json').write_text(json.dumps({'version': 1, 'hooks': lead}), encoding='utf-8')
hooks = webhook_hub.WebhookHub(state_dir=lambda: str(STATE))
hooks.open()
hooks._close_store()
expect('the old ledger went into the store', not (STATE / 'webhooks.json').exists())
expect('the rollback tool wrote the webhook ledger', webhook_rollback.main(['--state-dir', str(STATE)]) == 0)


# ---- the page's address
async def ask(path):
    transport = httpx.ASGITransport(app=main.app, client=('127.0.0.1', 5000))
    async with httpx.AsyncClient(transport=transport, base_url='http://127.0.0.1:7777') as page:
        reply = await page.get(path)
        return reply.status_code, reply.json()


glue_deps = main.scheduler_glue._deps
brains = {'brains': [{'path': str(BRAIN)}, {'name': 'no path'}]}
main.scheduler_glue._deps = glue_deps._replace(list_brains=lambda: brains)
main.scheduler_glue.cfgmod.STATE_DIR = STATE
code, report = asyncio.run(ask('/sentinel/scan'))
expect('the address answers', code == 200, report)
expect('each source is counted', report['counts'] == {'kanban': 3, 'reminder': 1, 'loop': 1, 'webhook': 1}, report['counts'])
expect('the incident desk ledger is read', report['incidents'] == 1, report['incidents'])
expect('one cause is one line', report['issues'][0]['count'] == 2 and report['issues'][0]['sources'] == ['kanban', 'reminder'])
expect('the page gets every field', report['window_h'] == 24 and all(
    {'signature', 'count', 'error', 'sources', 'first_at', 'last_at', 'examples'} <= set(i) and
    all({'source', 'ref', 'brain', 'title', 'at'} == set(e) for e in i['examples']) for i in report['issues']))
expect('no key leaves the machine', '9f8e7d' not in json.dumps(report))
for asked, used in (('0', 24), ('0.2', 1), ('48', 48), ('9999', 336)):
    expect(f'hours={asked}', asyncio.run(ask(f'/sentinel/scan?hours={asked}'))[1]['window_h'] == used)


def no_list():
    raise OSError('brains folder gone')


main.scheduler_glue._deps = glue_deps._replace(list_brains=no_list)
expect('no brain list: shared ledgers still shown', asyncio.run(ask('/sentinel/scan'))[1]['counts'] == {'kanban': 3, 'webhook': 1})

# ---- a department mandate
team_host.cfgmod.STATE_DIR = STATE
team_host.host = SimpleNamespace(_brain_root=lambda _b: str(BRAIN))
sources = team_host.mandate_senses()
seen = sources.failed_jobs('b', NOW - 86400)
expect('its own brain only, oldest first', [item['id'] for item in seen] == [first, second], seen)
expect('the moment is the one in the ledger', [item['at'] for item in seen] == [NOW - 7200.25, NOW - 60.123456])
expect('the key is masked inside the sentence', seen[1]['error'] == 'api_key=*** is not valid', seen[1]['error'])
expect('the title is whole', seen[0]['title'] == 'Đăng bài 1')
expect('a window that starts at the failure keeps it', len(sources.failed_jobs('b', NOW - 60.123456)) == 1)

# A mandate that already acted on these jobs before the update stays quiet about them after it.
from mandate_watch import judge  # noqa: E402

rows = {row['id']: row['updated_at'] for row in board._rows("SELECT id, updated_at FROM tasks WHERE id IN (?, ?)", first, second)}


def raised_before(ref):  # as the previous version stored them: the moment, in words
    return {'at': NOW, 'foreign': True, 'has': lambda key: key == str(float(rows[ref]))}


again = judge('kanban', '', {'jobs': seen, 'since': 0}, None, NOW + 7200, 'x', lambda vi, en: vi, raised_before)[3]
expect('old jobs are not reported again after the update', again == [], again)

# ---- the command, the app still running
done = subprocess.run([sys.executable, str(ROOT / 'tools' / 'sentinel.py'), '--state-dir', str(STATE), '--brains-dir',
                       str(HOME / 'brains'), '--json'], capture_output=True, encoding='utf-8')
told = json.loads(done.stdout)
expect('the command tells the same story', done.returncode == 0 and told['issues'] == report['issues'], done.stderr)

# ---- a disk with no room left: the very morning this report is needed
import builtins, io  # noqa: E402,E401

really_open, really_os_open = builtins.open, os.open


def full():
    raise OSError(errno.ENOSPC, 'No space left on device')


def open_on_full_disk(file, mode='r', *a, **k):
    return full() if set(mode) & set('wax+') else really_open(file, mode, *a, **k)


def os_open_on_full_disk(path, flags, *a, **k):
    return full() if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT) else really_os_open(path, flags, *a, **k)


builtins.open = io.open = open_on_full_disk
os.open = os_open_on_full_disk
expect('disk full: failed jobs are still shown', asyncio.run(ask('/sentinel/scan'))[1]['counts'].get('kanban') == 3)
expect('disk full: the mandate still sees them', len(sources.failed_jobs('b', NOW - 86400)) == 2)
builtins.open = io.open = really_open
os.open = really_os_open

# ---- a board with a long past: asking costs the failed jobs, not the whole history
board._exec("INSERT INTO task_events(task_id, event_type, message, created_at) "
            "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 50000) "
            "SELECT 'past', 'note', printf('%.*c', 3000, 'x'), 0 FROM n")
board.close()
spent = []
for _ in range(5):
    begun = time.perf_counter()
    sources.failed_jobs('b', NOW - 86400)
    spent.append(time.perf_counter() - begun)
size = sum(p.stat().st_size for p in STATE.glob('kanban.sqlite3*')) // 2**20
expect(f'a {size} MB board answers at once', min(spent) < 0.1, f'{min(spent) * 1000:.0f} ms')

print()
print('FAIL' if failures else 'PASS', f'({len(failures)} failed)')
raise SystemExit(1 if failures else 0)
