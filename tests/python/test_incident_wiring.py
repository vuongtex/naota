"""The incident desk inside the real server: who reports to it, what a rerun does, where a notice
goes, and that the ledger of the previous version still opens.

    python tests/run.py incident_wiring        (no network, no model call)
"""

from _paths import ROOT, moi_duong_dan  # noqa: E402
import asyncio, contextlib, json, os, tempfile
from pathlib import Path

STATE = Path(tempfile.mkdtemp(prefix='naota-incident-wiring-'))
os.environ['NAOTA_STATE_DIR'] = str(STATE)

import httpx  # noqa: E402

import main  # noqa: E402

LEDGER = STATE / 'incidents.json'
FORMER = (ROOT / 'tests' / 'fixtures' / 'incidents_1_176.json').read_text(encoding='utf-8')
desk, glue = main.incident_desk, main.scheduler_glue
failures, notices, questions = [], [], []


def expect(label, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + label, '' if passed else detail)
    if not passed:
        failures.append(label)


async def notify(chat, text, **card):
    notices.append((chat, text, card))


async def telegram_copy(*_a, **_k):
    return False, 'no_owner_telegram'


def model_says(line):
    """Script the model: `line` goes behind the closing mark the question asks for."""

    async def turn(prompt, system, tag, cwd_name):
        questions.append((prompt, system, tag))
        mark = prompt.split('CHOT ')[1].split(':')[0]
        return f'Đã xem.\nCHOT {mark}: {line}'

    glue._sandbox_text_turn = turn


main._notify_owner = notify
glue.alert_owner_telegram = telegram_copy


async def broke(source, ref, **fields):
    notices.clear()
    taken = desk.report(source, ref, **fields)
    await desk.drain()
    return taken


async def ask_page(method, url, **kw):
    transport = httpx.ASGITransport(app=main.app, client=('127.0.0.1', 5000))
    async with httpx.AsyncClient(transport=transport, base_url='http://127.0.0.1:7777') as page:
        return await page.request(method, url, **kw)


async def incidents(query=''):
    return (await ask_page('GET', '/incidents' + query)).json()


# ---- wiring ----
features = (main.tasks_feature, main.loop_feature, main.reminders_feature, main.webhook_feature)
expect('four sources report to the desk', all(f.deps.incident_hook == desk.report for f in features))
expect(
    'jobs and reminders tell the desk when they work',
    all(f.deps.incident_worked == desk.job_finished for f in (features[0], features[2])),
)
served = moi_duong_dan(main.app)
expect('both routes are served', {'/incidents', '/incidents/resolve'} <= served)
expect(
    'neither route is public',
    not any('/incidents'.startswith(prefix) for prefix in main._AUTH_PUBLIC_PREFIX),
)


async def old_ledger():
    LEDGER.write_text(FORMER, encoding='utf-8')
    before = json.loads(FORMER)['incidents']
    page = await incidents('?limit=50')
    expect('the former ledger is listed whole, newest first', page == {'ok': True, 'incidents': before[::-1]})
    mine = await incidents('?brain=D:/Shop2/brain')
    expect('one brain only', [i['ref'] for i in mine['incidents']] == ['wh_1'])
    desk.job_finished('kanban', 'job-1')
    desk.job_finished('kanban', 'job-2')
    await desk.drain()
    states = {i['ref']: i['status'] for i in (await incidents())['incidents']}
    expect('a rerun started by the former version closes', states['job-1'] == 'resolved', states)
    expect('one waiting for the owner stays', states['job-2'] == 'needs_you', states)
    closed = await ask_page('POST', '/incidents/resolve', json={'id': before[1]['id']})
    expect('the owner closes one', closed.json() == {'ok': True}, closed.text)
    for body in ({'id': 'inc_khongco'}, {}):
        reply = await ask_page('POST', '/incidents/resolve', json=body)
        expect(f'an unknown id says no {body}', reply.json() == {'ok': False}, reply.text)
    after = json.loads(LEDGER.read_text(encoding='utf-8'))['incidents']
    same = [{k: v for k, v in i.items() if k != 'status'} for i in after]
    expect('nothing but the state changed', same == [{k: v for k, v in i.items() if k != 'status'} for i in before])


async def a_job_is_rerun():
    board = main.tasks_feature
    root = board._ensure(tempfile.mkdtemp(prefix='naota-incident-brain-'))
    job = board.store.enqueue(root, 'Quét đơn', 'x', status='ready', capability='vault-read')
    board.store.claim(job, 'w', 90)
    board.store.block(job, 'w', 'transient', 'ReadTimeout: timed out')
    model_says('retry | Mạng chập, em thử lại.')
    await broke('kanban', job, brain=root, title='Quét đơn', error='ReadTimeout', chat='web:s1')
    expect('the job is back in the queue', board.store.get_task(job)['status'] == 'ready')
    chat, text, card = notices[0]
    expect(
        'one calm line to the chat that gave the job',
        len(notices) == 1 and chat == 'web:s1' and 'Quét đơn' in text and card['level'] == 'info',
        notices,
    )
    expect(
        'the model turn is told to follow the question, which asks for no JSON',
        questions[-1][2] == 'incident-triage' and 'JSON' not in questions[-1][0] + questions[-1][1],
        questions[-1][1],
    )
    await broke('kanban', job, brain=root, title='Quét đơn', error='mật khẩu POS hết hạn', chat='web:s1')
    chat, text, card = notices[0]
    expect(
        'broken again: one urgent notice with the newest error',
        len(notices) == 1 and text.startswith('⚠') and 'mật khẩu POS' in text and card['level'] == 'urgent',
        notices,
    )
    await broke('kanban', job, brain=root, title='Quét đơn', error='vẫn vậy')
    newest = (await incidents('?limit=1'))['incidents'][0]
    expect('a third failure is only counted', not notices and newest['count'] == 3, (notices, newest))


async def a_deleted_reminder():
    model_says('retry | thử lại')
    await broke('reminder', 'r_daxoa', brain='brain', title='Báo doanh thu', error='đứt mạng')
    newest = (await incidents('?limit=1'))['incidents'][0]
    expect(
        'a reminder that is gone goes to the owner',
        newest['status'] == 'needs_you' and newest['note'] == 'reminder not found' and notices[0][1].startswith('⚠'),
        newest,
    )


async def no_model_and_switch():
    async def dead(*_a, **_k):
        raise RuntimeError('no engine')

    glue._sandbox_text_turn = dead
    await broke('webhook', 'wh_9', brain='brain', title='Đơn mới', error='connection reset')
    newest = (await incidents('?limit=1'))['incidents'][0]
    expect(
        'without a model the fixed rule tells the owner, a webhook is never rerun',
        (newest['status'], newest['decided_by']) == ('needs_you', 'rule') and not notices[0][0],
        newest,
    )
    settings = main.cfgmod.read_settings()
    settings['incidents'] = {'enabled': False}
    keep, main.cfgmod.read_settings = main.cfgmod.read_settings, lambda: settings
    size = LEDGER.stat().st_size
    expect('switched off: nothing is taken', not await broke('loop', 'x', error='x') and not notices)
    expect('switched off: nothing is stored', LEDGER.stat().st_size == size)
    main.cfgmod.read_settings = keep


async def held_ledger():
    """Windows: another program holds the file. The old content must survive."""
    before = LEDGER.read_bytes()
    real = Path.read_bytes

    def refused(self):
        if self.name == LEDGER.name:
            raise PermissionError(13, 'in use')
        return real(self)

    Path.read_bytes = refused
    try:
        await broke('loop', 'giu', brain='brain', title='Kiểm đơn', error='boom')
        page = await incidents()
    finally:
        Path.read_bytes = real
    expect('a held ledger is not written over', LEDGER.read_bytes() == before)
    expect('the owner is told all the same', len(notices) == 1 and 'Kiểm đơn' in notices[0][1], notices)
    expect('the page still gets a list', page['incidents'] == [], page)


async def run():
    await old_ledger()
    await a_job_is_rerun()
    await a_deleted_reminder()
    await no_model_and_switch()
    await held_ledger()


asyncio.run(run())
with contextlib.suppress(OSError):
    LEDGER.unlink()
if failures:
    raise SystemExit(f'{len(failures)} failed: {failures}')
print('All good.')
