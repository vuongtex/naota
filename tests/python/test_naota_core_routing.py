"""Where a finished report is delivered, with Naota Core as the home chat and no guessing.

Run by hand:  python tests/python/test_naota_core_routing.py

Rules pinned here (Naota Core goal, parts 6 and 8, the routing and push-notice acceptance lists):

* a report aimed at a live chat lands in that chat only, Naota Core gets no copy;
* a report with no target lands in Naota Core of the brain the job came from, not the brain on screen;
* if the origin chat was deleted, the job's brain decides; with no brain the report stays in the bell;
* with no target and no brain nothing is guessed: bell only, marked no_target;
* Telegram goes to the owner's linked chat or to the one allowed id, never "the first id", never all;
* the same dedup key files and rings once, and a broken channel does not swallow the report.
"""

from _paths import ROOT, SERVER  # noqa: F401  (puts server/ on sys.path)

import asyncio
import contextlib
import inspect
import json
import os
import re
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-route-state-')

import inbox  # noqa: E402
import main  # noqa: E402
import naota_core  # noqa: E402
import notice_glue  # noqa: E402
from notice_desk.rules import GROUPS  # noqa: E402
import tasks  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

# By default Naota Core only rings for urgent notices (test_notice_desk.py owns that rule).
# The routing below is about important notices, so lower every group's bar to "important".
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


# Python 3.14 no longer hands out an implicit loop, so the file owns one loop for every await.
LOOP = asyncio.new_event_loop()


def wait(coro):
    return LOOP.run_until_complete(coro)


def telegram(allowed, owner=None):
    """Write the Telegram section: `allowed` is the allow-list, `owner` the linked owner chat."""
    settings = main.cfgmod.read_settings()
    section = settings.setdefault('telegram', {})
    section.update(enabled=True, token='123:abc', chat_id=allowed)
    if owner is None:
        section.pop('owner_chat_id', None)
    else:
        section['owner_chat_id'] = owner
    main.cfgmod.write_settings(settings)


def save_settings(section, payload):
    return http.post('/settings', data={'section': section, 'data': json.dumps(payload)})


class Outbox:
    """Stands in for main._gui_qua_kenh and remembers every address it was asked to reach."""

    def __init__(self, broken_prefix=None):
        self.targets = []
        self.broken_prefix = broken_prefix

    async def __call__(self, owner_chat, text, **kw):
        self.targets.append(owner_chat)
        if self.broken_prefix is not None and not owner_chat.startswith(self.broken_prefix):
            return False, 'telegram down'
        return True, ''


@contextlib.contextmanager
def channel(fake):
    original = main._gui_qua_kenh
    main._gui_qua_kenh = fake
    try:
        yield fake
    finally:
        main._gui_qua_kenh = original


main.cfgmod.gate_active = lambda: False
http = TestClient(main.app, base_url='http://127.0.0.1')
sessions = main.get_store()
brain_a = Path(tempfile.mkdtemp(prefix='naota-route-brain-a-'))
brain_b = Path(tempfile.mkdtemp(prefix='naota-route-brain-b-'))
key_a = main._brain_key(str(brain_a))
key_b = main._brain_key(str(brain_b))


# == Part 1: who counts as the owner's own Telegram chat ==
for allowed, owner, expected, label in (
    ('111', None, '111', 'one id on the allow-list is the owner'),
    ('111,222', None, '', "two ids and no link: no owner, never 'the first id'"),
    ('111,222', '222', '222', 'a link that is on the allow-list is the owner'),
    ('111,333', '222', '', 'a link that fell off the allow-list does not count'),
):
    telegram(allowed, owner)
    check(label, main._owner_telegram_id() == expected, main._owner_telegram_id())

reply = save_settings('telegram', {'chat_id': '111,222', 'owner_chat_id': '999'})
check(
    'Settings will not link an owner chat that is not allowed',
    reply.status_code == 200
    and main.cfgmod.read_settings()['telegram'].get('owner_chat_id') == '',
)
save_settings('telegram', {'chat_id': '111,222', 'owner_chat_id': '222'})
check(
    'Settings keep an owner link that is allowed',
    main.cfgmod.read_settings()['telegram'].get('owner_chat_id') == '222',
)


# == Part 2: _report_route decides, nothing is sent yet ==
telegram('111,222')
live = sessions.create_session(brain=key_a, channel='web')
route = main._report_route(f'web:{live}', str(brain_b), 'answer')
check(
    'aimed at a live chat: delivered there, Naota Core untouched',
    route['chat'] == live and not route['external'],
)

home_route = main._report_route('', str(brain_a), 'report')
home_a = naota_core.current_default(key_a)
check(
    "no target: Naota Core of the job's own brain",
    bool(home_route['chat'])
    and home_route['chat'] == home_a
    and (sessions.get_session(home_a) or {}).get('channel') == 'agent:naota-core'
    and home_route['brain'] == key_a,
)
other = main._report_route('', str(brain_b), 'report')
check(
    "a job from brain B lands in B's Naota Core, not A's",
    other['chat'] == naota_core.current_default(key_b) and other['chat'] != home_a,
)
check('two ids and no owner link: no outside channel at all', home_route['external'] == '')

deleted = sessions.create_session(brain=key_a, channel='web')
sessions.delete(deleted)
route = main._report_route(f'web:{deleted}', str(brain_a), 'answer')
check(
    "origin chat deleted, brain known: falls back to that brain's Naota Core",
    route['chat'] == home_a and route.get('lost_origin'),
)
route = main._report_route(f'web:{deleted}', '', 'answer')
check(
    'origin chat deleted, brain unknown: no chat is guessed',
    route['chat'] == '' and route.get('routing') == 'lost_origin',
)
route = main._report_route('', '', 'report')
check(
    'neither target nor brain: no chat, no channel, marked no_target',
    route['chat'] == '' and route['external'] == '' and route.get('routing') == 'no_target',
)

telegram('111')
route = main._report_route('', '', 'system')
check(
    "system notice: no chat, only the owner's Telegram (plus the bell)",
    route['chat'] == '' and route['external'] == '111',
)
route = main._report_route('777', str(brain_a), 'answer')
check(
    "a stranger's outside chat keeps its channel and stays out of the owner's Naota Core",
    route['external'] == '777' and route['chat'] == '',
)
route = main._report_route('111', str(brain_a), 'answer')
check(
    "the owner's Telegram chat is mirrored into Naota Core on the dashboard",
    route['external'] == '111' and route['chat'] == home_a,
)
route = main._report_route('111', str(brain_a), 'answer', quiet=True)
check(
    'quiet (the run went fine): Telegram yes, Naota Core chat no',
    route['external'] == '111' and route['chat'] == '',
)
route = main._report_route('', str(brain_a), 'report', quiet=True)
check(
    "quiet with no target: owner's Telegram and the bell, no chat, and not flagged as lost",
    route['chat'] == ''
    and route['external'] == '111'
    and not route.get('routing')
    and route['brain'] == key_a,
)


# == Part 3: _notify_owner end to end, with a fake channel ==
DONE = "✅ Việc 'Báo cáo tuần' đã hoàn thành."
with channel(Outbox()) as box:
    inbox.STORE.unlink(missing_ok=True)
    delivered, _err = wait(
        main._notify_owner('', DONE, kind='report', brain=str(brain_a), dedup='task:t1:done:r1')
    )
    check(
        "a report with no target goes to Naota Core and then the owner's Telegram",
        delivered and box.targets == [f'web:{home_a}', '111'],
        box.targets,
    )
    # Since 2026-11-19 a report filed into Naota Core's chat is hidden in the bell (the chat's own
    # red dot covers it), so the list is read with include_hidden; dedup still applies to it.
    newest = inbox.danh_sach(50, include_hidden=True)
    check(
        'its bell entry remembers the brain and opens Naota Core',
        bool(newest)
        and newest[0]['brain'] == key_a
        and newest[0]['session_id'] == home_a
        and newest[0]['channel'] == 'agent:naota-core'
        and newest[0].get('hidden') is True,
        newest[:1],
    )

    box.targets.clear()
    delivered, _err = wait(
        main._notify_owner('', DONE, kind='report', brain=str(brain_a), dedup='task:t1:done:r1')
    )
    check(
        'sending again under the same dedup key: nothing new filed or sent',
        delivered and box.targets == [] and len(inbox.danh_sach(50, include_hidden=True)) == 1,
        box.targets,
    )

    box.targets.clear()
    wait(main._notify_owner('', 'Báo cáo lạc', kind='report'))
    stray = inbox.danh_sach(50)[0]
    check(
        'no target and no brain: bell only, marked no_target, sent nowhere',
        box.targets == [] and stray.get('routing') == 'no_target' and stray['session_id'] == '',
        (box.targets, stray),
    )

    box.targets.clear()
    wait(main._loop_notify("⚠ Loop 'x' đã tự tạm dừng"))
    notice = inbox.danh_sach(50)[0]
    check(
        "a paused loop or a dead engine: system bell entry plus the owner's chat, no broadcast",
        box.targets == ['111'] and notice['kind'] == 'system',
        (box.targets, notice),
    )

    telegram('111,222')
    box.targets.clear()
    wait(main._loop_notify('⚠ Bộ não AI ngừng'))
    check(
        'two ids and no owner link: the system notice stays in the bell',
        box.targets == [],
        box.targets,
    )

telegram('111')
with channel(Outbox(broken_prefix='web:')) as box:
    delivered, _err = wait(main._notify_owner('', 'Việc xong', kind='report', brain=str(brain_b)))
    check(
        'Telegram failing does not cancel the Naota Core copy or the bell entry',
        delivered
        and box.targets == [f'web:{naota_core.current_default(key_b)}', '111']
        and inbox.danh_sach(1, include_hidden=True)[0]['brain'] == key_b,
        box.targets,
    )


# == Part 4: the outside senders refuse instead of guessing ==
telegram('111,222')
delivered, err = wait(main._gui_qua_kenh('999', 'x'))
check(
    'Telegram refuses an id that is not on the allow-list (no redirect)',
    delivered is False and 'danh sách' in err,
    err,
)
delivered, err = wait(main._gui_qua_kenh('', 'x'))
check('Telegram refuses an empty id', delivered is False, err)

settings = main.cfgmod.read_settings()
settings['zalo_bot'] = {'enabled': True, 'token': 't', 'chat_id': 'aa,bb'}
main.cfgmod.write_settings(settings)
delivered, err = wait(main._zalo_send_to('cc', 'x'))
check('Zalo refuses a chat that is not listed instead of sending to all', delivered is False, err)
delivered, err = wait(main._zalo_send_to('', 'x'))
check('Zalo refuses an empty chat', delivered is False, err)

channels_src = (ROOT / 'server' / 'owner_channels.py').read_text(encoding='utf-8')
send_to_body = channels_src.split('async def send_to', 1)[1].split('async def test', 1)[0]
check('Slack, WhatsApp, Discord and Lark never fall back to ids[0]', 'ids[0]' not in send_to_body)
check(
    '_loop_notify has no loop that broadcasts to every id',
    'for cid in ids' not in inspect.getsource(main._loop_notify),
)


# == Part 5: whoever produces a report passes its own brain and a run key ==
def new_hook(owner_chat, text, *, quiet=False, brain='', dedup='', **kw):
    return None


def old_hook(owner_chat, text, quiet=False):
    return None


check(
    "Kanban hands the job's brain and a per-run key to a hook that accepts them",
    tasks._report_extra(new_hook, '/x/brain', 'task:t:done:r')
    == {'brain': '/x/brain', 'dedup': 'task:t:done:r'},
)
check(
    'Kanban still calls an older hook that takes neither',
    tasks._report_extra(old_hook, '/x', 'k') == {},
)


def server_file(name):
    return (ROOT / 'server' / name).read_text(encoding='utf-8')


loops_src = server_file('self_improve.py')
check(
    'loops send their vault and a per-run key',
    "extras['brain'] = vault_root" in loops_src
    and "extras['dedup'] = f'loop:{vault_root}:{slug}:" in loops_src,
)
reminders_src = server_file('reminders.py')
check(
    'reminders send their brain and a key per firing',
    "extras['brain'] = brain" in reminders_src and "rem:{rem.get('id', '')}" in reminders_src,
)
tasks_src = server_file('tasks.py')
check(
    'blocked-job digests are grouped by recipient and by brain',
    "[str(task.get('chat_id') or ''), str(task.get('brain_root') or '')]" in tasks_src
    and 'bucket = _BUCKET_SEP.join(' in tasks_src,
)
prompt = (ROOT / 'CLAUDE.md').read_text(encoding='utf-8')
check(
    'CLAUDE.md stopped teaching the first-Telegram fallback',
    'first Telegram ID' not in prompt
    and re.search(r"left empty\W+the Naota Core chat of the work's brain", prompt, re.I)
    is not None,
)

LOOP.close()
print()
if failed:
    print(f'FAIL - {len(failed)} check(s)')
    raise SystemExit(1)
print('OK - test_naota_core_routing: all pass')
