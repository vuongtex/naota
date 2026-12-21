"""Searching inside one teammate's history column may only return chats from that teammate.

Run it with: python tests/run.py tim_theo_kenh

On the teammates page the history column is the chat page module (dashboard/sessions-ui.js)
with a channel filter on top. Listing already went through `/sessions?channel=`, yet the search
box hit `/sessions/search`, which looked across the entire brain. One typed word could then show
a chat between the user and the main brain, and opening it dropped you out of the assistant you
were working with.
"""

import _paths  # noqa: F401 - puts server/ on sys.path and turns on the test switches
import os
import tempfile
from pathlib import Path

work_dir = Path(tempfile.mkdtemp(prefix='naota-timkenh-'))
os.environ['NAOTA_STATE_DIR'] = str(work_dir)
os.environ['NAOTA_SESSIONS_DB'] = str(work_dir / 'conv.db')

import sessions  # noqa: E402

BRAIN = 'b'
WORDS = 'ngân sách'
CHANNELS = ('web', 'agent:nguoi-viet', 'agent:ke-toan', 'workflow:ban-tin')
missed = []


def check(name, cond):
    print(('ok   ' if cond else 'FAIL ') + name)
    if cond:
        return
    missed.append(name)


def run_checks(store):
    # The same sentence goes into every chat, so the channel filter is the only thing that can
    # separate them.
    ids = {}
    for channel in CHANNELS:
        ids[channel] = store.create_session(brain=BRAIN, channel=channel)
        store.append_message(ids[channel], 'user', 'ngân sách quảng cáo tháng này')

    def hits(**filters):
        return {row['session_id'] for row in store.search(WORDS, brain=BRAIN, **filters)}

    def count(channel):
        return len(store.search(WORDS, brain=BRAIN, channel=channel))

    writer = hits(channel='agent:nguoi-viet')
    check('leaving the channel out still searches the whole brain', hits() == set(ids.values()))
    check(
        "naming a channel returns that teammate's chats and nothing else",
        writer == {ids['agent:nguoi-viet']},
    )
    check(
        'chats of the other assistants stay out of the result',
        ids['agent:ke-toan'] not in writer and ids['workflow:ban-tin'] not in writer,
    )
    check(
        'filtering on a workflow channel works the same way',
        hits(channel='workflow:ban-tin') == {ids['workflow:ban-tin']},
    )
    check(
        'an unknown channel gives an empty result',
        store.search(WORDS, brain=BRAIN, channel='agent:khong-co-ai') == [],
    )
    # The endpoint forwards Query("") unchanged. Treating "" as a channel name would compare
    # `s.channel = ''` and match nothing, so an empty value has to mean "do not filter".
    check('an empty channel value turns the filter off', count('') == 4)
    check('a channel of only spaces turns the filter off as well', count('  ') == 4)


chat_store = sessions.SessionStore(str(work_dir / 'kho.db'))
try:
    run_checks(chat_store)
finally:
    chat_store.close()
if missed:
    print('\nFAIL:', len(missed), missed)
    raise SystemExit(1)
print('\nOK - tim theo kenh')
