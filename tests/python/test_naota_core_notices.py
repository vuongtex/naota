"""System notices: read marks kept on the server, asking Naota Core about one, and clean pushes.

Run by hand:  python tests/python/test_naota_core_notices.py

Covers parts 7, 8 and 15 of the Naota Core goal:

* which News items were read is stored by the server, so every device and every brain agree;
* opening a notice in Naota Core copies it (source, time, a "snapshot" warning) into that person's
  Naota Core chat of the right brain, one time only, and leaves the shared notice as it was;
* a push device belongs to the login that subscribed it: logging out removes it and an ended login
  is skipped;
* with "hide content" on, a push only says that something arrived.
"""

from _paths import ROOT, SERVER  # noqa: F401  (puts server/ on sys.path)

import asyncio
import contextlib
import json
import os
import re
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-notices-state-')

import inbox  # noqa: E402
import account_wiring  # noqa: E402
import main  # noqa: E402
import naota_core  # noqa: E402
import notice_glue  # noqa: E402
from notice_desk.rules import GROUPS  # noqa: E402
import webpush  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

# Naota Core rings for urgent notices only unless told otherwise (see test_notice_desk.py).
# These checks are about important notices, so every group is lowered to "important".
for group in GROUPS:
    notice_glue.rules.set_group(group, 'important')

failed = []


def check(label, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + label
    if detail and not passed:
        line += f'  [{str(detail)[:300]}]'
    print(line)
    if not passed:
        failed.append(label)


# One loop for the whole file: Python 3.14 has no implicit loop for get_event_loop() any more.
LOOP = asyncio.new_event_loop()


def wait(coro):
    return LOOP.run_until_complete(coro)


@contextlib.contextmanager
def patched(owner, attr, value):
    saved = getattr(owner, attr)
    setattr(owner, attr, value)
    try:
        yield
    finally:
        setattr(owner, attr, saved)


main.cfgmod.gate_active = lambda: False
http = TestClient(main.app, base_url='http://127.0.0.1')
sessions = main.get_store()
brain_open = Path(tempfile.mkdtemp(prefix='naota-notices-open-'))
brain_job = Path(tempfile.mkdtemp(prefix='naota-notices-job-'))
key_open = main._brain_key(str(brain_open))
key_job = main._brain_key(str(brain_job))


def news_item(item_id, kind, title, summary, body):
    return {
        'id': item_id,
        'kind': kind,
        'title': title,
        'summary': summary,
        'body': body,
        'published_at': '2026-10-16',
    }


FEED = {
    'items': [
        news_item('release:9.9.9', 'update', 'NAOTA v9.9.9', 'Bản mới', '• điểm 1'),
        news_item('ann:bao-tri', 'community', 'Bảo trì tối nay', '22h-23h', ''),
    ]
}


async def canned_feed():
    return FEED


main._notifications_data = canned_feed


def read_state():
    return http.get('/notifications/read').json()


def mark(**body):
    http.post('/notifications/read', json=body)


def cite(source, item_id, brain=None):
    body = {'source': source, 'id': item_id}
    if brain is not None:
        body['brain'] = str(brain)
    return http.post('/naota-core/cite', json=body)


# == Part 1: News read marks live on the server ==
check('nothing is marked read at first', read_state() == {'read': [], 'initialized': False})
mark(ids=['ann:bao-tri'])
check('a mark made on one device is what every device reads', read_state()['read'] == ['ann:bao-tri'])
mark(ids=['ann:bao-tri'])
check('marking the same item again does not add a second entry', read_state()['read'] == ['ann:bao-tri'])
mark(all=True, initialized=True)
state = read_state()
check(
    '"read all" covers every shown item and records the first-run pass',
    set(state['read']) == {'ann:bao-tri', 'release:9.9.9'} and state['initialized'] is True,
    state,
)

panel_js = (ROOT / 'dashboard' / 'notifications.js').read_text(encoding='utf-8')
check(
    'the dashboard keeps read marks on the server and uploads its old local list once',
    all(
        needle in panel_js
        for needle in (
            "fetch('/notifications/read'",
            "postJson('/notifications/read', body)",
            'sendNewsRead({ ids: localOnly, initialized: true })',
            'sendNewsRead({ all: true })',
        )
    ),
)


# == Part 2: opening a notice in Naota Core ==
outage = inbox.add('⚠ Bộ não AI ngừng trả lời', kind='system', source='system')
job_report = inbox.add(
    "✅ Việc 'Tổng hợp' đã hoàn thành.\nchi tiết",
    kind='report',
    source='kanban',
    label='Kanban',
    brain=key_job,
)

first = cite('inbox', outage['id'], brain_open)
core_open = first.json().get('id')
history = sessions.get_messages(core_open)
check(
    'a system notice opens in Naota Core of the brain on screen',
    first.status_code == 200 and core_open == naota_core.current_default(key_open) and bool(history),
    first.text,
)
copy_text = str(history[-1]['content']) if history else ''
check(
    'the copied message names the notice, its origin, and says it is a snapshot',
    'Bộ não AI ngừng trả lời' in copy_text
    and 'không phải trạng thái hiện tại' in copy_text
    and f"<!-- naota-cite:inbox:{outage['id']} -->" in copy_text
    and bool(history)
    and history[-1]['role'] == 'assistant',
    copy_text,
)
second = cite('inbox', outage['id'], brain_open).json()
check(
    'opening the same notice again reuses the earlier copy',
    second['reused'] is True and len(sessions.get_messages(core_open)) == len(history),
)
for_job = cite('inbox', job_report['id'], brain_open).json()
check(
    "a job report opens in Naota Core of the job's brain, not the one on screen",
    for_job['id'] == naota_core.current_default(key_job) and for_job['id'] != core_open,
)
for_news = cite('news', 'ann:bao-tri', brain_open).json()
check(
    'a News item can be opened in Naota Core as well',
    for_news['id'] == core_open
    and 'Bảo trì tối nay' in str(sessions.get_messages(core_open)[-1]['content']),
)
check(
    'the shared notice itself is left untouched',
    inbox.get(outage['id'])['body'] == '⚠ Bộ não AI ngừng trả lời',
)
check('a notice id that does not exist answers 404', cite('inbox', 'x').status_code == 404)
tap_opens_core = re.search(
    r"hidePanel\(\);\s*if \(!item\.session_id\) \{\s*askCore\('inbox', item\.id\);\s*return;",
    panel_js,
)
check(
    'tapping a notice without its own chat opens it in Naota Core (no extra Ask button)',
    tap_opens_core is not None and "openCommand('agent', 'naota-core', cited.id)" in panel_js,
)
check(
    'notice cards no longer have an Ask Naota Core button',
    'nutHoi' not in panel_js and 'noti-ask' not in panel_js,
)


# == Part 3: push subscriptions belong to a login ==
webpush.SUBS_FILE.unlink(missing_ok=True)


def subscribe(path, label, token):
    endpoint = {'endpoint': f'https://push.example/{path}', 'keys': {'p256dh': 'p', 'auth': 'a'}}
    return webpush.dang_ky(endpoint, label, phien=main._phien_bam(token))


with patched(webpush, 'ma_hoa', lambda *a, **k: b''):
    phone_ok, _ = subscribe('abc', 'Phone', 'tok-1')
    subscribe('def', 'Laptop', 'tok-2')

subs = webpush.danh_sach_sub()
check(
    'each subscription stores a hash of its login, never the token itself',
    phone_ok and bool(subs) and all(s.get('phien') and 'tok-' not in str(s) for s in subs),
    subs,
)
check(
    'a login that has ended gets nothing, filtered before any network call',
    wait(webpush.gui_het('t', 'b', phien_hop_le=set())) == (0, 0, []),
)
check('when no login is required (local use) nothing is filtered', main._phien_con_hieu_luc() is None)

from account_state import PARTS, session_key  # noqa: E402

PARTS.sessions._all[session_key('tok-2')] = PARTS.sessions._all[session_key(PARTS.sessions.open())]
http.cookies.set('naota_session', 'tok-2')
http.post('/auth/logout')
http.cookies.clear()
labels_left = [s['nhan'] for s in webpush.danh_sach_sub()]
check('logging out removes that device and keeps the other', labels_left == ['Phone'], labels_left)


# == Part 4: "hide content" pushes ==
pushed = []


async def capture_push(title, body, url='/', tag='naota', phien_hop_le=None, **_kw):
    pushed.append((title, body))
    return 1, 0, []


def set_preview(mode):
    http.post('/settings', data={'section': 'push', 'data': json.dumps({'preview': mode})})


async def file_revenue_report():
    await main._bo_vao_hom_thu('', 'Doanh thu hôm nay 12.500.000đ', kind='report')
    await asyncio.sleep(0.05)  # the push itself is sent from a background task


with patched(webpush, 'gui_het', capture_push):
    set_preview('hidden')
    wait(file_revenue_report())
    check(
        'preview hidden: the push shows only "Naota", not the report text',
        bool(pushed) and pushed[-1][0] == 'Naota' and '12.500.000' not in pushed[-1][1],
        pushed,
    )
    set_preview('full')
    wait(file_revenue_report())
    # A push has two lines (result, then next step); a one-line report sits entirely in the title.
    check(
        'preview full again: the report text is back in the push',
        bool(pushed) and '12.500.000' in pushed[-1][0] + pushed[-1][1],
        pushed,
    )

check(
    'the bell keeps the whole report whatever the preview setting',
    '12.500.000' in inbox.danh_sach(1)[0]['body'],
)

LOOP.close()
print()
if failed:
    print(f'FAIL - {len(failed)} check(s)')
    raise SystemExit(1)
print('OK - test_naota_core_notices: all pass')
