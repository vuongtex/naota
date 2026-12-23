"""Live customer bots pause for a random few seconds before each reply goes out.

    python tests/run.py bot_reply_delay      (offline: a fake engine, waits are recorded, never slept)

Replying to every message after the same tiny delay looks robotic to customers and to the platform.
So every bot keeps a "random reply time" range, 3 to 10 seconds unless the form says otherwise.
What is covered here:
  1. the setting: `reply_delay_s` is normalised to [min, max] whole seconds within 0-60, stored, left
     alone on junk input and cleared on blank; `reply_delay_of` returns the bot's range or 3 to 10,
     and zero for the internal API;
  2. time spent composing is subtracted, so a reply that is already late does not wait at all;
  3. a live turn waits exactly once within the range; silent turns, drafts, "Try bot" and the
     owner's draft skip it;
  4. a human who takes the chat over during the pause wins: the reply is dropped and logged;
  5. wiring: a started bot's connector gets the paced answer, the create route and the form carry
     the field, and both dictionaries have its words.
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401
import asyncio, contextlib, json, os, random, sys, tempfile, time  # noqa: E401
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-reply-delay-')
with contextlib.suppress(Exception):
    sys.stdout.reconfigure(encoding='utf-8')

# The other tests run with the wait switched off; here it is the subject, and it is never slept.
os.environ.pop('NAOTA_NO_REPLY_DELAY', None)

import bot_glue, chatbot_store, conversations  # noqa: E401,E402
from _bot_harness import chatbot_log  # noqa: E402
import _bot_harness as rt  # noqa: E402

failed = []


def check(label, passed, detail=''):
    note = '  [' + str(detail)[:300] + ']' if detail and not passed else ''
    print(('ok   ' if passed else 'FAIL ') + label + note)
    if not passed:
        failed.append(label)


def stored_range(bot_id):
    return chatbot_store.get_bot(bot_id)['reply_delay_s']


def set_range(bot_id, value):
    chatbot_store.update_bot(bot_id, {'reply_delay_s': value})


def always_top(lo, hi):
    return hi


def aim(pick):
    """How a turn picks its target inside the range; None is the real random pick."""
    bot_glue.engine.parts.uniform = pick


composing = {'seconds': 0.0}  # how long the fake engine seems to take


def turn_clock():
    return time.time() + composing['seconds']


bot_glue.engine._clock = turn_clock


# 1. Normalising and storing the range.
clean = chatbot_store.clean_reply_delay
ACCEPTED = [
    ('3-10', [3, 10]),
    (' 3 - 10 ', [3, 10]),
    ([2, 8], [2, 8]),
    ('[1, 4]', [1, 4]),
    ('5', [5, 5]),
    (7, [7, 7]),
    ('0-0', [0, 0]),
]
REJECTED = ('', None, 'x', '3-61', '1.5-3', '-1-3', '10-3', '1-2-3', True, [True, 2], '[1,', [])
check(
    "clean: the form's text, a list, its JSON and one number",
    all(clean(raw) == want for raw, want in ACCEPTED),
    (clean('3-10'), clean('5')),
)
check(
    'clean: blank, junk, fractions, out of range, reversed and booleans are unset',
    all(clean(raw) is None for raw in REJECTED),
)
check(
    'clean: the top of the range is allowed',
    clean('60-60') == [60, 60] and clean('0-60') == [0, 60],
)
check(
    'clean: NaN and infinity are unset, not an error',
    clean('[1e999, 5]') is None
    and clean([float('nan'), 5]) is None
    and clean(float('inf')) is None,
)

lan_id, create_error = chatbot_store.create_bot(
    {
        'name': 'Lan',
        'agent_slug': 'lan',
        'brain': 'b',
        'muc_quyen': 'suggest',
        'reply_delay_s': '4-9',
    }
)
check(
    '(setup) bot created with a range',
    bool(lan_id) and not create_error and stored_range(lan_id) == [4, 9],
    create_error,
)
set_range(lan_id, 'abc')
check('update: an unreadable range keeps the old one', stored_range(lan_id) == [4, 9])
set_range(lan_id, '0-0')
check('update: 0 to 0 is kept (answer at once)', stored_range(lan_id) == [0, 0])
set_range(lan_id, '')
check('update: blank clears it', stored_range(lan_id) is None)
mai_id, _ = chatbot_store.create_bot(
    {'name': 'Mai', 'agent_slug': 'mai', 'brain': 'b', 'muc_quyen': 'suggest'}
)
check(
    'a new bot without the field is unset',
    chatbot_store.get_bot(mai_id).get('reply_delay_s') is None,
)

range_of = chatbot_store.reply_delay_of
check(
    'default: 3 to 10 seconds',
    range_of({}, 'telegram') == chatbot_store.DEFAULT_REPLY_DELAY_S == (3, 10),
)
check("the bot's own range", range_of({'reply_delay_s': [2, 5]}, 'messenger') == (2, 5))
check(
    'a broken stored value falls back to the default',
    range_of({'reply_delay_s': 'zz'}, 'zalo') == (3, 10),
)
check(
    "the internal API never waits: a caller's HTTP request is waiting",
    range_of({'reply_delay_s': [5, 9]}, 'api') == (0, 0),
)

# 2-4. Real turns through the live answer function.
BRAIN_DIR = Path(tempfile.mkdtemp(prefix='naota-reply-delay-brain-'))
NORMAL_REPLY = 'Dạ shop còn hàng ạ.'
engine_reply = {'text': NORMAL_REPLY}


while_composing = []  # what happens while the engine is still writing


async def fake_engine(text, meta, progress, *, channel='', bot=None, **kw):
    composing['seconds'] += engine_reply.get('takes', 0)
    for act in while_composing:
        act()
    return {'text': engine_reply['text'], 'files': []}


rt.wire(
    answer=fake_engine,
    brain_root=lambda b: str(BRAIN_DIR),
    read_agent=lambda br, slug: ({'name': 'Lan', 'role': 'Bán hàng'}, 'Trả lời ngắn.'),
    session_probe=lambda key: ('sid', 0),
    session_undo=lambda key, keep: None,
)
set_range(lan_id, '3-10')

waits_seen = []
during_wait = []


async def recording_sleep(seconds):
    waits_seen.append(seconds)
    for hook in during_wait:
        hook()


bot_glue.engine._sleep = recording_sleep
paced_answer = rt._make_answer_fn(lan_id)
TELEGRAM_META = {
    'chat_id': '900',
    'chat_type': 'private',
    'user_id': '900',
    'user_name': 'Chị Hoa',
    'message_id': '',
    'account_id': '',
    'platform': 'telegram',
    '_kenh': 'telegram',
}


def send(answer_fn, text, **meta_overrides):
    waits_seen.clear()
    return asyncio.run(answer_fn(text, dict(TELEGRAM_META, **meta_overrides)))


def field(result, key):
    return (result or {}).get(key)


def ai_message_count(conv_id):
    return sum(1 for msg in conversations.tin_nhan(conv_id) if msg['sender_type'] == 'ai')


def last_skip_reason():
    return (chatbot_log.doc(lan_id, 1) or [{}])[-1].get('bo_qua')


# Pinning the pick to the top keeps this stable: the measured wait is the pick minus composing time,
# and a slow CI box can spend a second composing, so a low random pick could dip under any floor.
aim(always_top)
result = send(paced_answer, 'Còn hàng không em?')
check('live: the reply goes out', field(result, 'text') == NORMAL_REPLY, result)
check(
    'live: it waited once, the target minus composing',
    len(waits_seen) == 1 and 5 <= waits_seen[0] <= 10,
    waits_seen,
)

engine_reply['takes'] = 4
result = send(paced_answer, 'Còn hàng không em?', message_id='m1b')
check(
    'the wait is the target minus what composing took',
    len(waits_seen) == 1 and 4 <= waits_seen[0] <= 6,
    waits_seen,
)
engine_reply['takes'] = 12
result = send(paced_answer, 'Còn hàng không em?', message_id='m1c')
check(
    'a reply that took longer than the target goes at once',
    field(result, 'text') == NORMAL_REPLY and waits_seen == [],
    (result, waits_seen),
)
engine_reply['takes'] = 0
composing['seconds'] = 0.0

aim(None)
targets = []
real_uniform = random.uniform


def noting_uniform(lo, hi):
    targets.append(real_uniform(lo, hi))
    return targets[-1]


random.uniform = noting_uniform
for number in range(40):
    send(paced_answer, 'Còn hàng không em?', message_id=f'r{number}')
random.uniform = real_uniform
check(
    'the real pick stays inside the range and varies',
    len(targets) == 40
    and min(targets) >= 3
    and max(targets) <= 10
    and len({round(target) for target in targets}) >= 4,
    targets,
)
aim(always_top)

waits_seen.clear()
trial = asyncio.run(rt.try_message(lan_id, 'Còn hàng không em?'))
check('"Try bot" never waits', field(trial, 'text') and waits_seen == [], (trial, waits_seen))
os.environ['NAOTA_NO_REPLY_DELAY'] = '1'
result = send(paced_answer, 'Còn hàng không em?', message_id='m2')
os.environ.pop('NAOTA_NO_REPLY_DELAY')
check(
    "the test suite's switch skips the wait",
    field(result, 'text') and waits_seen == [],
    (result, waits_seen),
)

set_range(lan_id, '0-0')
result = send(paced_answer, 'Ship tỉnh không em?', message_id='m3')
check(
    '0 to 0: the live bot answers at once',
    field(result, 'text') and waits_seen == [],
    waits_seen,
)
set_range(lan_id, '3-10')

engine_reply['text'] = '[IM_LANG]'
result = send(paced_answer, 'ok', message_id='m4')
check(
    'a silent turn never waits',
    field(result, 'im_lang') and waits_seen == [],
    (result, waits_seen),
)
engine_reply['text'] = NORMAL_REPLY

matching = [c for c in conversations.danh_sach(limit=50) if c.get('external_chat_id') == '900']
conv_id = matching[0]['id'] if matching else 0
check('(setup) the turns made a conversation', bool(conv_id), matching)
conversations.dat_che_do(conv_id, 'draft')
result = send(paced_answer, 'Giá bao nhiêu em?', message_id='m5')
check(
    'a draft waits for the owner, not the customer: no wait',
    field(result, 'draft') and waits_seen == [],
    (result, waits_seen),
)

conversations.dat_che_do(conv_id, 'ai')
during_wait.append(lambda: conversations.dat_che_do(conv_id, 'human'))
ai_before = ai_message_count(conv_id)
result = send(paced_answer, 'Có màu đỏ không em?', message_id='m6')
during_wait.clear()
check(
    'Take over during the wait: the bot does not send',
    field(result, 'im_lang') and not field(result, 'text') and len(waits_seen) == 1,
    (result, waits_seen),
)
check("...nor writes the reply as the bot's words", ai_message_count(conv_id) == ai_before)
last_entry = (chatbot_log.doc(lan_id, 1) or [{}])[-1]
check(
    '...and the bot log says why',
    last_entry.get('bo_qua') == 'taken_over_while_waiting',
    last_entry,
)
conversations.dat_che_do(conv_id, 'ai')

# Composing can take longer than the wait, or there is no wait at all: the check still runs.
set_range(lan_id, '0-0')
while_composing.append(lambda: conversations.dat_che_do(conv_id, 'human'))
result = send(paced_answer, 'Có màu xanh không em?', message_id='m7')
while_composing.clear()
check(
    'Take over while the bot is still writing: nothing is sent either',
    field(result, 'im_lang') and not field(result, 'text') and waits_seen == [],
    (result, waits_seen),
)
conversations.dat_che_do(conv_id, 'ai')
set_range(lan_id, '3-10')

# On personal Zalo the bot talks through the owner's own account. When the owner types a reply in
# the Zalo app, the channel records it in `zalo_personal_channel._TAY` (not as a staff takeover),
# and that also has to cancel the pending bot reply.
import zalo_personal_channel as zc  # noqa: E402

ZALO_META = dict(
    TELEGRAM_META,
    chat_id='901',
    user_id='901',
    account_id='zc-test',
    platform='zalo_personal',
    _kenh='zalo_personal',
)
during_wait.append(lambda: zc._TAY.__setitem__(('zc-test', '901'), time.time()))
result = send(paced_answer, 'Còn size M không em?', **ZALO_META)
during_wait.clear()
check(
    "personal Zalo: the owner answering by hand during the wait drops the bot's reply",
    field(result, 'im_lang') and not field(result, 'text') and len(waits_seen) == 1,
    (result, waits_seen),
)
check('...and the bot log says why', last_skip_reason() == 'taken_over_while_waiting')

GROUP_META = dict(
    ZALO_META,
    chat_id='902902',
    user_id='u-77',
    chat_type='group',
    chat_title='Nhóm khách sỉ',
    mentioned=True,
)
chatbot_store.update_bot(lan_id, {'groups': '902902'})
during_wait.append(lambda: zc._TAY.__setitem__(('zc-test', '902902'), time.time()))
result = send(paced_answer, 'Lan ơi giá sỉ sao em?', **GROUP_META)
during_wait.clear()
check(
    'personal Zalo group: the owner talking in the group does not silence the bot',
    field(result, 'text') == NORMAL_REPLY and len(waits_seen) == 1,
    (result, waits_seen),
)
zc._TAY[('zc-test', '901')] = time.time() - 3600
result = send(paced_answer, 'Còn size S không em?', **dict(ZALO_META, message_id='z2'))
check(
    'personal Zalo: a hand reply from before the turn began does not count',
    field(result, 'text') == NORMAL_REPLY,
    result,
)

# A customer who writes again during the wait gets ONE answer, from the turn that has both messages.
zc._SEQ[('zc-test', '901')] = 1
during_wait.append(lambda: zc._SEQ.__setitem__(('zc-test', '901'), 2))
result = send(paced_answer, 'Còn size XL không em?', **dict(ZALO_META, message_id='z3', seq_cuoi=1))
during_wait.clear()
check(
    'a customer writing again during the wait gets one answer: this one is dropped and handed on',
    field(result, 'khach_nhan_them') is True and not field(result, 'text') and len(waits_seen) == 1,
    (result, waits_seen),
)

# 5. Wiring in the server, the form and the dictionaries.
main_code = main_family_source()
import channel_accounts, channels  # noqa: E401,E402

connected = []


class RecordingLink:
    """Stands for the Telegram connector: keeps what the runner hands it."""

    def __init__(self, token, allowed, answer_fn, command_fn=None, **options):
        self.answer_fn, self.last_error = answer_fn, ''
        connected.append(self)

    def start(self):
        pass

    def stop(self):
        pass


account, account_error = channel_accounts.create_account(
    {'channel': 'telegram', 'token': '123:fake', 'label': 'Shop'}
)
chatbot_store.update_bot(lan_id, {'account_ids': account})
telegram = channels.module('telegram')
real_link, telegram.Transport = telegram.Transport, RecordingLink
rt.start_bot(lan_id)
result = send(connected[0].answer_fn, 'Còn hàng không em?', message_id='m9') if connected else {}
rt.stop_bot(lan_id)
telegram.Transport = real_link
check(
    "a started bot's connector gets the answer that waits",
    field(result, 'text') == NORMAL_REPLY and len(waits_seen) == 1,
    (account_error, result, waits_seen),
)
check(
    'create route takes the field',
    "reply_delay_s: str = Form('')" in main_code and "'reply_delay_s': reply_delay_s" in main_code,
)
check('update accepts the field', 'reply_delay_s' in chatbot_store._PATCHABLE)

FORM_SNIPPETS = (
    "box('cbDelayMin', 0, '3'",
    "box('cbDelayMax', 1, '10'",
    'reply_delay_s: timing.delay,',
    "return { error: 'cb.reply_delay_sai' }",
    'if (timing.error) return alert(window.t(timing.error));',
)
form_code = (ROOT / 'dashboard' / 'chatbots.js').read_text(encoding='utf-8')
check(
    'form: two number boxes, checked and saved',
    all(snippet in form_code for snippet in FORM_SNIPPETS),
)

DICTIONARY_KEYS = (
    'cb.reply_delay',
    'cb.reply_delay_to',
    'cb.reply_delay_unit',
    'cb.reply_delay_min',
    'cb.reply_delay_max',
    'cb.hint_reply_delay',
    'cb.reply_delay_sai',
)
for lang in ('vi', 'en'):
    words = json.loads((ROOT / 'dashboard' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
    check(
        f"i18n {lang}: the control's words exist",
        all(words.get(key) for key in DICTIONARY_KEYS),
    )

check('no em dash in this file', chr(0x2014) not in open(__file__, encoding='utf-8').read())

if failed:
    print(f'\n{len(failed)} FAIL')
    sys.exit(1)
print('\nPASS')
