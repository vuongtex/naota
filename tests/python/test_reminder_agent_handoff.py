"""The reminder store hands a pending job to another assistant (or back to
Naota) on update.

Expected:
  - update(agent=<slug>) stores the slug, the view shows it, other fields stay;
  - update(agent=AGENT_CLEAR) takes the assistant off, so the job runs as Naota;
  - a slug that is a path is refused and nothing changes;
  - update without agent keeps the assistant it had;
  - the /reminders/update route takes an `agent` form field and passes it on.

Run:
    python tests/python/test_reminder_agent_handoff.py"""

from _paths import ROOT, SERVER  # noqa: E402,F401  - puts server/ on sys.path (see tests/python/_paths.py)
import inspect
import os
import sys
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-reminder-agent-state-')

import once_ledger  # noqa: E402
import reminders  # noqa: E402

once_ledger.configure(
    Path(tempfile.mkdtemp(prefix='naota-reminder-agent-ledger-')) / 'ledger.sqlite3'
)

failures = []
brain = Path(tempfile.mkdtemp(prefix='naota-reminder-agent-brain-'))


def expect(label, passed):
    print(('ok   ' if passed else 'FAIL ') + label)
    if not passed:
        failures.append(label)


def write_atomically(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding='utf-8')


async def stub_send(chat_id, text, viec=None, web='', brain='', dedup=''):
    return True, ''


deps = reminders.RemindersDeps(
    brain_root=lambda _brain: str(brain),
    atomic_write_text=write_atomically,
    send_telegram=stub_send,
    build_system_prompt=lambda _brain: '',
    aux_model=lambda: None,
    safe_tools=[],
    readonly_tools=[],
    scheduler_brains=lambda: [],
)
feature = reminders.RemindersFeature(deps)

rem = feature._create(
    'b',
    'Remind the customer list',
    cron='0 9 * * *',
    chat_id='web:s1',
    mode='task',
    label='Care',
    allow_no_channel=True,
)
rid = rem['id']
expect('a new job runs as Naota', not rem.get('agent'))

out = feature.update('b', rid, agent='sales-helper')
expect('agent is stored and shown', out['ok'] and out['reminder']['agent'] == 'sales-helper')
expect(
    'other fields stay',
    out['reminder']['chat_id'] == 'web:s1' and out['reminder']['cron'] == '0 9 * * *',
)

out = feature.update('b', rid, label='Care 2')
expect(
    'an update without agent keeps the assistant',
    out['ok'] and out['reminder']['agent'] == 'sales-helper',
)

out = feature.update('b', rid, agent='../etc/passwd')
expect('a path is refused', not out['ok'] and out['error'])
expect('and nothing changed', feature.live_views('b')[0]['agent'] == 'sales-helper')

expect('AGENT_CLEAR can never be a real slug', reminders.agent_slug(reminders.AGENT_CLEAR) == '')
out = feature.update('b', rid, agent='none')
expect(
    "an assistant named 'none' is assigned, not read as clear",
    out['ok'] and out['reminder']['agent'] == 'none',
)

out = feature.update('b', rid, agent=reminders.AGENT_CLEAR)
expect('AGENT_CLEAR gives the job back to Naota', out['ok'] and out['reminder']['agent'] == '')

src = inspect.getsource(reminders.RemindersFeature)
expect(
    'the route takes an agent form field',
    'agent: str = Form(None)' in src and 'agent=agent)' in src,
)

if failures:
    print(f'\nFAIL - {len(failures)}: {failures}')
    sys.exit(1)
print('\nOK - test_reminder_agent_handoff')
