"""Inbox polling no longer pulls the channel list on every 5-second tick (follow-up to #1999).

    python tests/run.py inbox_tick_channels

Runs offline. The first page of GET /conversations carries the channel list: labels, forms and,
since #1999, the network logos of every channel a Store pack provides. That list changes only when
a pack is installed, yet each tick of the inbox downloaded it again. What is checked:
1. without any extra parameter the first page still has `channels` (page load and other callers
   are unaffected);
2. `channels=0` removes only that key and leaves the rest of the first page intact;
3. pages after the first never carried it;
4. conversations.js adds `channels=0` only on a tick (`quiet`) and only after it holds a list.
"""

from _paths import DASHBOARD

import os
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-inbox-tick-')

import main  # noqa: E402
import conversations  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

FIRST_PAGE_KEYS = ('items', 'stats', 'facets', 'tags', 'who_counts')
TICK_QUERY = "listUrl(rowCount, 0) + (quiet && _channels.length ? '&channels=0' : '')"
failures = []


def check(label, passed, extra=''):
    """Print one result line; on failure, append up to 300 characters of `extra`."""
    shown = f'  [{str(extra)[:300]}]' if extra and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + shown)
    if not passed:
        failures.append(label)


def log_inbound(chat_number):
    """Record one customer message in its own chat on the single Telegram test account."""
    conversations.ghi_su_kien(
        {
            'account_id': 'acc-1',
            'channel': 'telegram',
            'external_chat_id': f'c{chat_number}',
            'sender_id': f'u{chat_number}',
            'sender_type': 'customer',
            'text': f'hi {chat_number}',
        }
    )


def get_page(client, **query):
    reply = client.get('/conversations', params={'limit': 2, **query})
    return reply.status_code, reply.json()


def row_ids(page):
    return [row['id'] for row in page['items']]


for chat_number in range(3):
    log_inbound(chat_number)
api = TestClient(main.app, base_url='http://127.0.0.1:8080')

code, default_page = get_page(api)
check(
    '1. by default the first page still includes the channel list',
    code == 200 and isinstance(default_page.get('channels'), list) and default_page['channels'],
    sorted(default_page),
)

code, lean_page = get_page(api, channels=0)
check(
    '2. channels=0 omits the list',
    code == 200 and 'channels' not in lean_page,
    sorted(lean_page),
)
check(
    '2. ...while the rest of the first page stays the same',
    all(key in lean_page for key in FIRST_PAGE_KEYS)
    and row_ids(lean_page) == row_ids(default_page),
    sorted(lean_page),
)

code, next_page = get_page(api, offset=2)
check('3. pages after the first have no channel list', code == 200 and 'channels' not in next_page)

check(
    '4. once it has a list, the inbox tick requests the page without it',
    TICK_QUERY in (DASHBOARD / 'conversations.js').read_text(encoding='utf-8'),
)

print()
print('FAILED: ' + ', '.join(failures) if failures else 'all ok')
raise SystemExit(1 if failures else 0)
