"""Naota Gate notes go to the brain touched last, never to the brain of some pinned chat.

    python tests/run.py gate_note_latest_brain -v      (offline)

`chat_bridge` used to open the "From <AI>: <name>" conversation in whichever brain came first in
`list_sessions(limit=1)`. That list puts pinned chats on top, so an old pinned chat in a second
brain kept winning and claude.ai notes ended up there (seen on 07/11 and again on 22/11). Notes and
transcripts now ask `sessions.brain_gan_nhat`, the same "open brain" the MCP hub picks for the
Gate file tools.
"""

import _paths  # noqa: F401
import os
import tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='gate-note-brain-')

import chat_bridge  # noqa: E402

problems = []

# A pinned chat of Side Brain sorts first, although Main Brain is where the owner worked last.
PINNED_FIRST = (
    {'id': 'pinned', 'brain': 'Side Brain', 'pinned': 1},
    {'id': 'recent', 'brain': 'Main Brain', 'pinned': 0},
)


def expect(label, passed, detail=None):
    tail = '' if passed else f'  {detail!r}'
    print(('ok  ' if passed else 'FAIL') + ' ' + label + tail)
    if not passed:
        problems.append(label)


class StubStore:
    """A session store stand-in that records every brain a new chat is opened in.

    `latest=None` imitates a store from before `brain_gan_nhat` existed: the helper blows up.
    """

    def __init__(self, rows=PINNED_FIRST, latest='Main Brain'):
        self.rows = rows
        self.latest = latest
        self.opened = []

    def list_sessions(self, limit=50, **_filters):
        return list(self.rows)[:limit]

    def brain_gan_nhat(self):
        if self.latest is None:
            raise AttributeError('older store')
        return self.latest

    def get_session(self, _session_id):
        # No chat exists yet, so the bridge must create one.
        return None

    def create_session(self, brain, **_options):
        self.opened.append(brain)
        return 's' + str(len(self.opened))


# Keep the note ledger in memory: nothing is read from or written to disk.
chat_bridge._doc_so = dict
chat_bridge._ghi_so = lambda _ledger: None

store = StubStore()
chat_bridge._phien_ghi_chep(store, 'claude.ai', 'Plan')
expect(
    'the Gate note goes to the brain used last instead of the brain of the pinned chat',
    store.opened == ['Main Brain'],
    store.opened,
)
expect(
    'a store lacking the helper still ends up with a brain',
    chat_bridge._latest_brain(StubStore(latest=None)) == 'Side Brain',
)
expect(
    'with no conversations at all the plain brain name is used',
    chat_bridge._latest_brain(StubStore(rows=(), latest='')) == 'brain',
)

# Both Gate paths try the brain picked in the Gate selector first; with nothing picked they fall
# through to `_latest_brain`, which is what the checks above cover.
bridge_source = Path(chat_bridge.__file__).read_text(encoding='utf-8')
expect(
    'none of the Gate paths takes its brain from the pinned-first list anymore',
    bridge_source.count('brain=brain or _latest_brain(st)') == 1
    and bridge_source.count('brain=_gate_brain(st)') == 1
    and 'return _fixed_brain() or _latest_brain(st)' in bridge_source,
)

if problems:
    raise SystemExit(f'{len(problems)} failed')
print('all ok')
