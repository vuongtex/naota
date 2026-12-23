"""Unread counts and newest-first ordering for private chats with partner assistants.

What is covered:
- the session store activity query (partner replies after the read mark, the newest message from
  either side) and the per-channel unread counts behind the history dots;
- the routes exist and require login.

Mute has its own files: test_agent_mute.py and test_agent_mute_wiring.py.

Run:
    python tests/run.py agent_unread
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import os
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix='naota-agent-unread-')
os.environ['NAOTA_STATE_DIR'] = _TMP

import sessions  # noqa: E402

fails = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if not cond:
        fails.append(name)


# --- Activity and unread counts in the session store ---
conv = sessions.SessionStore(Path(_TMP) / 'conv.db')


def new_chat(channel, brain='/b'):
    return conv.create_session(brain=brain, engine='cli', channel=channel)


asked_chat = new_chat('agent:viet')
draft_chat = new_chat('agent:viet')
elsewhere_chat = new_chat('agent:viet', brain='/c')
conv.append_message(asked_chat, 'user', 'viết giúp anh')
conv.append_message(asked_chat, 'assistant', 'đây ạ')
conv.append_message(draft_chat, 'assistant', 'bản 2')
conv.append_message(elsewhere_chat, 'assistant', 'brain khác')

activity = conv.agent_activity(['/b'], {'viet': 0, 'none': 0})
newest = activity['viet']['last_at']
check('partner messages across its chats are counted, this brain only', activity['viet']['n'] == 2)
check('newest message time', newest > 0 and activity['none'] == {'n': 0, 'last_at': 0.0})
check(
    'read mark hides older messages',
    conv.agent_activity(['/b'], {'viet': newest})['viet']['n'] == 0,
)
check(
    'count=False reads only the newest time',
    conv.agent_activity(['/b'], {'viet': 0}, count=False)['viet'] == {'n': 0, 'last_at': newest},
)


def unread(**options):
    return conv.channel_unread(['/b'], **options)


# A row's count adds up each chat's own read mark, the same marks that drive the history dots.
check(
    "unread per channel from each chat's read mark",
    unread() == {'agent:viet': {'chats': 2, 'n': 2}},
)
conv.mark_read(asked_chat)
check(
    "reading ONE chat leaves the other chat's dot and count",
    unread() == {'agent:viet': {'chats': 1, 'n': 1}},
)
check('the chat open on screen is skipped', unread(skip=[draft_chat]) == {})

workflow_chat = new_chat('workflow:bao-cao')
for step in ('xong bước 1', 'xong bước 2'):
    conv.append_message(workflow_chat, 'assistant', step)
check('workflow chats are counted too', unread().get('workflow:bao-cao') == {'chats': 1, 'n': 2})
conv.archive(workflow_chat)
check('archived chats are left out', 'workflow:bao-cao' not in unread())

coding_chat = new_chat('coding:repo')
conv.append_message(coding_chat, 'assistant', 'x')
check('only the asked prefixes', 'coding:repo' not in unread())

chatty_chat = new_chat('agent:dai')
for index in range(5):
    conv.append_message(chatty_chat, 'assistant', f'tin {index}')
check('replies capped', unread(cap=3)['agent:dai'] == {'chats': 1, 'n': 3})
conv.mark_unread(asked_chat)
check(
    'mark as unread brings the chat back into the count',
    unread()['agent:viet']['chats'] == 2,
)

# --- Routes in main ---
import main as app_main  # noqa: E402
from _paths import moi_duong_dan  # noqa: E402

NOTIFY_ROUTES = ('/agents/unread', '/agents/opened', '/agents/mute')
registered = moi_duong_dan(app_main.app)
check('routes registered', set(NOTIFY_ROUTES) <= registered)
public_prefixes = app_main._AUTH_PUBLIC_PREFIX
check(
    'routes behind login',
    not any(route.startswith(prefix) for route in NOTIFY_ROUTES for prefix in public_prefixes),
)

print()
print('FAIL' if fails else 'PASS', f'({len(fails)} failed)')
raise SystemExit(1 if fails else 0)
