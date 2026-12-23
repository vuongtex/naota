"""A Telegram customer message that arrives around a restart of the server is not lost and never answered
twice. Drives the real poll loop of `TelegramBot` with the real customer-bot hooks against a fake Bot API
that forgets an update once a later offset is asked for, exactly like Telegram.

    python tests/run.py telegram_restart_keeps_messages      (no network, fake token and chats)
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio
import os
import sys
import tempfile
import time

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-tgrestart-')
sys.stdout.reconfigure(encoding='utf-8')

import channel_accounts  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
import chatbot_store  # noqa: E402
import conversations  # noqa: E402
import telegram_bot  # noqa: E402

fails = []


def check(name, cond, extra=''):
    print(('ok   ' if cond else 'FAIL ') + name + (f'  [{str(extra)[:400]}]' if extra != '' and not cond else ''))
    if not cond:
        fails.append(name)


class Answer:
    status_code = 200

    def __init__(self, result, ok=True):
        self._body = {'ok': ok, 'result': result}
        self.headers = {}
        self.content = b'{}'

    def json(self):
        return self._body


class FakeTelegram:
    """One Bot API for every client of this test; it outlives a "restart" of the bot."""

    def __init__(self):
        self.waiting, self.sent, self.next_id = [], [], 500

    def customer_writes(self, chat, text, ago=0.0, **more):
        self.next_id += 1
        message = {
            'message_id': self.next_id * 10, 'date': int(time.time() - ago), 'text': text,
            'chat': {'id': int(chat), 'type': 'private'}, 'from': {'id': int(chat), 'first_name': f'K{chat}'}, **more,
        }  # fmt: skip
        self.waiting.append({'update_id': self.next_id, 'message': message})

    async def call(self, url, params=None, payload=None):
        method = url.rsplit('/', 1)[-1]
        if method == 'getUpdates':
            offset = int(params.get('offset') or 0)
            if offset < 0:
                self.waiting = self.waiting[offset:]
            else:
                self.waiting = [u for u in self.waiting if u['update_id'] >= offset]
            if not self.waiting:
                await asyncio.sleep(0.01)
            return Answer(list(self.waiting)[:100])
        if method == 'getMe':
            return Answer({'id': 77, 'username': 'shop_test_bot'})
        if method == 'sendMessage':
            self.sent.append((str(payload['chat_id']), payload['text']))
        return Answer({'message_id': 1})


API = FakeTelegram()


class Client:
    def __init__(self, *a, **k):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def get(self, url, params=None, **k):
        return await API.call(url, params=params or {})

    async def post(self, url, json=None, **k):
        return await API.call(url, payload=json or {})


telegram_bot.httpx = type('H', (), {'AsyncClient': Client})
TG, err = channel_accounts.create_account(
    {'channel': 'telegram', 'token': '123:fake', 'label': 'Shop', 'external_id': 'shop_test_bot'}
)
VAULT = tempfile.mkdtemp(prefix='naota-tgrestart-brain-')
asked = []


async def fake_engine(text, meta, progress, channel='telegram', bot=None, **kw):
    asked.append((str(meta['chat_id']), text))
    if 'treo' in text:
        await asyncio.sleep(30)
    return {'text': f'Trả lời: {text}', 'files': []}


chatbot_runtime._deps.update(answer=fake_engine, brain_root=lambda b: VAULT, session_undo=None)
bot_id, err = chatbot_store.create_bot(
    {'name': 'Shop', 'agent_slug': 'sales', 'brain': VAULT, 'account_ids': TG, 'muc_quyen': 'suggest', 'audience': 'all', 'xac_nhan_rui_ro': True}
)
check('a bot for the test', bool(bot_id), err)
quiet = [0.3]
chatbot_store.quiet_wait_of = lambda bot, meta: quiet[0]


async def run_for(seconds, until=None):
    """Start the bot, let it work (until `until()` holds, at most 15 s), then stop it as a restart does."""
    chatbot_runtime.start_bot(bot_id)
    give_up = time.monotonic() + 15
    while until and not until() and time.monotonic() < give_up:
        await asyncio.sleep(0.05)
    await asyncio.sleep(seconds)
    chatbot_runtime.stop_bot(bot_id)
    await asyncio.sleep(0.05)


def inbox_texts(chat):
    conv = conversations.conversation_id_of('telegram', TG, chat)
    return [m['text'] for m in conversations.tin_nhan(conv)] if conv else []


def answers(chat):
    return [text for to, text in API.sent if to == chat]


async def main():
    # Down for a few minutes: written while no server was reading.
    API.customer_writes('1001', 'còn size M không', ago=200)
    # Down since yesterday evening.
    API.customer_writes('1002', 'mai shop mở cửa mấy giờ', ago=7 * 3600)
    API.customer_writes('1003', '/start', ago=7 * 3600)
    await run_for(0.5, lambda: answers('1001') and inbox_texts('1002'))
    check('a message written during the restart is answered', answers('1001') == ['Trả lời: còn size M không'], API.sent)
    check('... and is in the inbox', 'còn size M không' in inbox_texts('1001'))
    check('a message from hours ago is in the inbox', 'mai shop mở cửa mấy giờ' in inbox_texts('1002'), inbox_texts('1002'))
    check('... but the bot does not answer out of the blue', answers('1002') == [], answers('1002'))
    conv = conversations.chi_tiet(conversations.conversation_id_of('telegram', TG, '1002') or 0) or {}
    check('... and keeps the time it was written', abs(float(conv.get('last_message_at') or 0) - (time.time() - 7 * 3600)) < 60, conv.get('last_message_at'))
    check('an old command does nothing', answers('1003') == [], answers('1003'))

    # The server stops while the bot waits for the customer to finish typing (already acknowledged).
    quiet[0] = 1.5
    API.customer_writes('1004', 'shop ơi')
    await run_for(0.2, lambda: not API.waiting)
    check('(setup) stopped inside the quiet wait, Telegram has forgotten the message', answers('1004') == [] and not API.waiting, API.waiting)
    API.customer_writes('1004', 'cho hỏi giá áo đỏ')
    await run_for(0.8, lambda: answers('1004'))
    check('both messages are answered once, together', answers('1004') == ['Trả lời: shop ơi\ncho hỏi giá áo đỏ'], answers('1004'))
    quiet[0] = 0.0

    # The server stops while the answer is being written: the message is in the inbox, no second turn.
    API.customer_writes('1005', 'treo máy giúp')
    await run_for(0.1, lambda: ('1005', 'treo máy giúp') in asked)
    before = len(asked)
    await run_for(0.4)
    check('a turn cut half-way is not run a second time', len(asked) == before, asked[before:])
    check('its message is in the inbox once', inbox_texts('1005') == ['treo máy giúp'], inbox_texts('1005'))

    # Several restarts with nothing new: nobody hears from the bot again.
    sent = len(API.sent)
    for _ in range(3):
        await run_for(0.2)
    check('further restarts repeat nothing', len(API.sent) == sent, API.sent[sent:])
    # An update handled just before the stop, whose acknowledgement never reached Telegram.
    API.customer_writes('1006', 'chốt 2 cái nhé')
    lost_ack = list(API.waiting)
    await run_for(0.3, lambda: answers('1006'))
    API.waiting = lost_ack
    conversations.xoa_trang_thai('telegram_updates:')
    await run_for(0.4)
    check('an update Telegram delivers again is answered once', len(answers('1006')) == 1, answers('1006'))
    stored = conversations.doc_trang_thai('telegram_updates:123', '')
    check('nothing is kept once every turn ended', '"held": []' in stored, stored[:300])

    # The owner's own bot is unchanged: it skips what came while it was off.
    seen = []

    async def owner_answer(text, meta, progress):
        seen.append(text)
        return 'ok'

    API.customer_writes('42', 'xoá hết việc hôm qua', ago=60)
    admin = telegram_bot.TelegramBot('123:fake', '42', owner_answer)
    admin.start()
    await asyncio.sleep(0.3)
    admin.stop()
    check("the owner's own bot still skips its backlog", seen == [], seen)


asyncio.run(main())
print()
if fails:
    print(f'FAILED {len(fails)}: {fails}')
    sys.exit(1)
print('OK - test_telegram_restart_keeps_messages: all pass')
