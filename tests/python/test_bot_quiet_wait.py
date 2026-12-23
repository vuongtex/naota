"""In a private chat a customer bot waits until the customer stops typing, then replies once.

    python tests/run.py bot_quiet_wait      (no network: the transport is a fake)

Why it exists: batching a customer's quick messages used to happen on personal Zalo only. On
Messenger, the prefilled question of an ad plus two quick-reply taps 12 seconds later got two
separate answers. The checks below cover:
  1. the setting: `quiet_wait_s` takes whole seconds from 0 to 60, can be saved and cleared, and
     `quiet_wait_of` picks a per-chat exception first, then the bot's value, then the default;
     groups and comments always get 0;
  2. three fast private messages to a customer bot collapse into one turn, in order;
  3. groups, comments, owner bots and a bot set to 0 seconds answer at once;
  4. however long the customer keeps typing, GATHER_CAP_S caps the wait;
  5. personal Zalo reads the same bot value, the runtime and the form pass it on, and both
     dictionaries have its labels.
"""

from _paths import ROOT, SERVER, main_family_source  # sets up sys.path for the server modules
import asyncio
import contextlib
import json
import os
import re
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-quiet-')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

# Both read NAOTA_STATE_DIR when imported, so they come after it is set.
import bot_gateway  # noqa: E402 - needs the state folder above
import chatbot_store  # noqa: E402 - needs the state folder above
import _bot_harness as harness  # noqa: E402

failed_names = []


def check(label, passed, detail=''):
    note = f'  [{detail}]' if detail and not passed else ''
    print(f'{"ok   " if passed else "FAIL "}{label}{note}')
    if not passed:
        failed_names.append(label)


# ---- 1. cleaning, saving and resolving the value ------------------------------------------------
clean = chatbot_store.clean_quiet_wait
rejected_inputs = ('', None, 'x', 1.5, 61, -1, True)
check(
    'clean: blank, junk, fractions and out of range are unset',
    all(clean(raw) is None for raw in rejected_inputs),
)
check(
    'clean: 0 and a whole number are kept',
    clean('0') == 0 and clean(10) == 10 and clean('60') == 60,
)

new_bot = {
    'name': 'Lan',
    'agent_slug': 'lan',
    'brain': 'b',
    'muc_quyen': 'suggest',
    'quiet_wait_s': '9',
}
bot_id, create_error = chatbot_store.create_bot(new_bot)


def saved_wait():
    return chatbot_store.get_bot(bot_id)['quiet_wait_s']


check(
    '(setup) bot created with a wait',
    bool(bot_id) and not create_error and saved_wait() == 9,
    create_error,
)
chatbot_store.update_bot(bot_id, {'quiet_wait_s': 'abc'})
check('update: an unreadable value keeps the old one', saved_wait() == 9)
chatbot_store.update_bot(bot_id, {'quiet_wait_s': ''})
check('update: blank clears it', saved_wait() is None)

wait_for = chatbot_store.quiet_wait_of
private_chat = {'chat_type': 'private', 'chat_id': 'u1', 'account_id': 'a1'}
silent_exception = {'chat_id': 'u1', 'account_id': 'a1', 'muc_quyen': 'suggest', 'cho_giay': 0}
check('default: 5 seconds', wait_for({}, private_chat) == chatbot_store.DEFAULT_QUIET_WAIT_S == 5)
check("the bot's own wait", wait_for({'quiet_wait_s': 12}, private_chat) == 12)
check(
    "the chat's exception wins",
    wait_for({'quiet_wait_s': 12, 'ngoai_le': [silent_exception]}, private_chat) == 0,
)
group_chat = {'chat_type': 'group', 'chat_id': 'g'}
check('a group answers at once', wait_for({'quiet_wait_s': 12}, group_chat) == 0)
check(
    'a comment under a post answers at once', wait_for({}, {**private_chat, 'comment': True}) == 0
)


# ---- 2-4. the gateway's batching ----------------------------------------------------------------
class StubTransport(bot_gateway.HangLuot):
    """The smallest channel `_dispatch` can run on. Turns are recorded, no model is called."""

    # HangLuot expects these hooks; this fake has neither.
    command_fn = None
    precheck_fn = None

    def __init__(self, customer=True, wait=0.3):
        self.giau_trang_thai = customer
        self._current = {}
        self._cho = {}
        self._stop = False
        self.turns = []
        self.sent = []
        if wait is not None:
            self.quiet_wait_fn = lambda chat, meta: wait

    async def _send(self, client, chat, text, *args, **kwargs):
        self.sent.append(text)

    async def _handle_turn(self, client, chat, text, meta=None):
        self.turns.append((chat, text))


PRIVATE_META = {'chat_type': 'private'}
BURST = ('Nhập hàng lần đầu cần vốn bao nhiêu?', 'Giá sỉ', 'Ship tỉnh')


async def send_burst():
    transport = StubTransport()
    for position, message in enumerate(BURST):
        if position:
            await asyncio.sleep(0.1)
        await transport._dispatch(None, 'u1', message, PRIVATE_META)
    while_typing = list(transport.turns)
    await asyncio.sleep(0.6)
    return while_typing, transport.turns


turns_while_typing, turns_after = asyncio.run(send_burst())
check(
    'nothing is answered while the customer keeps writing',
    turns_while_typing == [],
    turns_while_typing,
)
check(
    'three quick messages become ONE turn, in order',
    turns_after == [('u1', 'Nhập hàng lần đầu cần vốn bao nhiêu?\nGiá sỉ\nShip tỉnh')],
    turns_after,
)


def turns_after_one_hello(transport, chat, meta):
    async def scenario():
        await transport._dispatch(None, chat, 'Chào shop', meta)
        await asyncio.sleep(0.05)
        return list(transport.turns)

    return asyncio.run(scenario())


check(
    "a group message answers at once (the transport's wait fn says 0)",
    turns_after_one_hello(StubTransport(wait=0), 'g1', {'chat_type': 'group'})
    == [('g1', 'Chào shop')],
)
check(
    'an owner bot never waits',
    turns_after_one_hello(StubTransport(customer=False), 'o1', PRIVATE_META)
    == [('o1', 'Chào shop')],
)
check(
    'a transport without the wait fn answers at once',
    turns_after_one_hello(StubTransport(wait=None), 'u2', PRIVATE_META) == [('u2', 'Chào shop')],
)


async def keep_typing_past_cap():
    # A short cap keeps the test fast; the patch puts the real value back afterwards.
    with mock.patch.object(bot_gateway, 'GATHER_CAP_S', 0.5):
        transport = StubTransport(wait=0.3)
        for n in range(8):
            await transport._dispatch(None, 'u3', f'tin {n}', PRIVATE_META)
            await asyncio.sleep(0.1)
        await asyncio.sleep(0.4)
        return transport.turns


capped_turns = asyncio.run(keep_typing_past_cap())
first_text = capped_turns[0][1] if capped_turns else ''
all_text = '\n'.join(text for _, text in capped_turns)
check(
    'the wait stops at the cap: the first turn runs before the customer stops writing',
    len(capped_turns) >= 2 and first_text.startswith('tin 0') and 'tin 7' not in first_text,
    capped_turns,
)
check('...and no message is lost', all(f'tin {n}' in all_text for n in range(8)), capped_turns)


# ---- 5. the setting reaches every place that needs it -------------------------------------------
def server_source(name):
    return (SERVER / name).read_text(encoding='utf-8')


zalo_src = server_source('zalo_personal_channel.py')
# zalo_personal_channel may bind chatbot_store to a shorter local name, so accept either spelling.
aliased_call = re.search(r'import chatbot_store as (\w+)[\s\S]*?\b\1\.quiet_wait_of\(cfg', zalo_src)
check(
    'personal Zalo reads the same setting',
    aliased_call is not None or 'chatbot_store.quiet_wait_of(cfg' in zalo_src,
)
check('personal Zalo falls back to its own default wait', 'default=CHO_KHACH_IM' in zalo_src)


class FakeConnector:
    def __init__(self, token, allowed, answer, command, **extras):
        self.last_error = ''

    def start(self):
        pass

    stop = start


# A running bot hands its connector the wait, read from the newest record at every message.
live_bot, live_error = chatbot_store.create_bot({**new_bot, 'token': '1:quiet', 'quiet_wait_s': '12'})
with mock.patch.object(harness.bot_glue.channels, 'module', lambda name: SimpleNamespace(Transport=FakeConnector)):
    started, start_error = harness.start_bot(live_bot)
wait_of_link = getattr(harness.link_of(live_bot), 'quiet_wait_fn', None)
check(
    'a running customer bot gives its connector the wait',
    started and wait_of_link and wait_of_link('u1', PRIVATE_META) == 12,
    (live_error, start_error),
)
check('...0 for a group', wait_of_link and wait_of_link('g1', {'chat_type': 'group'}) == 0)
chatbot_store.update_bot(live_bot, {'quiet_wait_s': '3'})
check('...and a changed value counts without a restart', wait_of_link and wait_of_link('u1', PRIVATE_META) == 3)
harness.stop_all()
main_src = main_family_source()
check(
    'create route takes the field',
    "quiet_wait_s: str = Form('')" in main_src and "'quiet_wait_s': quiet_wait_s" in main_src,
)
form_js = (ROOT / 'dashboard' / 'chatbots.js').read_text(encoding='utf-8')
form_needles = (
    '<input type="number" id="${id}"',
    "const quiet = field('#cbQuietWait')",
    'quiet_wait_s: timing.quiet',
)
check(
    'form: the control is drawn and saved',
    bool(re.search(r"numberRow\(\s*'cbQuietWait',", form_js))
    and all(needle in form_js for needle in form_needles),
)
LABEL_KEYS = ('cb.quiet_wait', 'cb.ph_quiet_wait', 'cb.hint_quiet_wait', 'cb.quiet_wait_sai')
for lang in ('vi', 'en'):
    dictionary_path = ROOT / 'dashboard' / 'i18n' / f'{lang}.json'
    words = json.loads(dictionary_path.read_text(encoding='utf-8'))
    check(f"i18n {lang}: the control's words exist", all(words.get(key) for key in LABEL_KEYS))

check('no em dash in this file', chr(0x2014) not in open(__file__, encoding='utf-8').read())

if failed_names:
    print(f'\n{len(failed_names)} FAIL')
    sys.exit(1)
print('\nPASS')
