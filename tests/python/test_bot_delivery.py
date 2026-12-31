"""A bot reply the platform refused says so in the inbox, on every channel (server/bot_delivery.py).

    python tests/run.py bot_delivery      (nothing leaves this machine)

What it pins:
  1. refused, partly sent and unclear replies are marked, a delivered one is not;
  2. the chat counts as "needs a reply" again and is unread, unless a newer message came;
  3. one bell per bot in three hours, the next one carrying the count;
  4. a customer who blocked the Page or bot is only marked;
  5. Messenger names the app that holds the chat; WhatsApp's late "failed" status counts too;
  6. every channel reports through the same turn, and Zalo OA can send its files.
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, itertools, json, os, sys, tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-delivery-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import httpx  # noqa: E402
import bot_delivery, chatbot_store, conversations  # noqa: E402
import discord_bot, lark_bot, messenger_bot, slack_bot, telegram_bot, threads_bot  # noqa: E402
import wechat_bot, whatsapp_bot, zalo_bot, zalo_oa_bot  # noqa: E402

failures = []


def check(name, passed, detail=''):
    print(('ok   ' if passed else 'FAIL ') + name + (f'  [{detail}]' if detail and not passed else ''))
    if not passed:
        failures.append(name)


BELLS = []
bot_delivery.wire(notify=lambda text, channel='': BELLS.append((text, channel)))
chatbot_store.get_bot = lambda bot_id: {'id': bot_id, 'name': 'Mika'}
numbers = itertools.count(1)


def file_message(chat, who, text, channel='messenger'):
    stored = conversations.ghi_su_kien({
        'channel': channel, 'account_id': 'acc', 'external_chat_id': chat, 'chat_type': 'private',
        'external_message_id': f'm{next(numbers)}', 'sender_type': who, 'sender_id': chat, 'text': text,
    })
    return stored['conversation_id'], stored['message_id']


def run_turn(bot, client, chat, reply='Dạ còn hàng ạ', bot_id='b1', files=None):
    """One real `_turn` of a channel bot whose answer is filed in the inbox before it goes out."""
    conv, _asked = file_message(chat, 'customer', 'Còn hàng không shop?')
    conversations.danh_dau_da_doc(conv)
    row = {}

    async def answer(_text, _meta, _progress=None):
        row['id'] = file_message(chat, 'ai', reply)[1]
        bot_delivery.filed(row['id'], bot_id, {})
        return {'text': reply, 'files': files or []}

    bot.answer_fn = answer

    async def go():
        await bot._turn(client, chat, 'Còn hàng không shop?', {'chat_type': 'private'})
        await asyncio.sleep(0)

    asyncio.run(go())
    message = next(m for m in conversations.tin_nhan(conv, limit=20) if m['id'] == row['id'])
    return conversations.chi_tiet(conv), message['metadata'].get('delivery')


def graph(*answers):
    """An httpx client that answers message posts with `answers` in turn (the last one repeats)."""
    left = list(answers)

    def handle(request):
        body = request.content.decode('utf-8', 'replace')
        if 'sender_action' in body or request.url.path.endswith('sendChatAction'):
            return httpx.Response(200, json={'ok': True})
        found = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(found, Exception):
            raise found
        return httpx.Response(found[0], json=found[1])

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


def page():
    keys = {'page_id': '55', 'access_token': 'T', 'app_secret': 'S'}
    return messenger_bot.MessengerBot(keys, '', None, giau_trang_thai=True)


def meta_error(code, message, sub=None):
    return 400, {'error': {'code': code, 'message': message, 'error_subcode': sub}}


OK = (200, {'message_id': 'mid', 'ok': True})

chat, mark = run_turn(page(), graph(OK), '101')
check('a delivered reply has no mark', mark is None, mark)
check('and the chat stays answered', chat['last_sender_type'] == 'ai' and not chat['unread_count'])
check('and rings nothing', not BELLS)

refused = meta_error(10, '(#10) Message failed to send because another app is controlling this'
                         ' thread now.', 2018300)
chat, mark = run_turn(page(), graph(refused), '102')
check('a refused reply is marked', (mark or {}).get('state') == 'failed', mark)
check('another app holding the chat is named as the reason',
      'app khác' in mark['error'] or 'another app' in mark['error'], mark)
check('the chat needs a reply again', chat['last_sender_type'] == 'customer' and chat['unread_count'] == 1, chat)
check('the list shows the customer message', chat['last_message'] == 'Còn hàng không shop?', chat['last_message'])
check('the "needs a reply" filter finds it', conversations.khach_dang_cho({**chat, 'mode': 'ai'}))
check('the owner hears of it, with the chat to open',
      len(BELLS) == 1 and BELLS[0][1] == f"chatbot-chat:{chat['id']}", BELLS)

chat, mark = run_turn(page(), graph(refused), '103')
chat, mark = run_turn(page(), graph(refused), '104')
check('no second bell inside three hours', len(BELLS) == 1, BELLS)
kept = json.loads(conversations.doc_trang_thai(bot_delivery.BELL_KEY + 'b1'))
kept['at'] -= bot_delivery.BELL_GAP_S + 1
conversations.ghi_trang_thai(bot_delivery.BELL_KEY + 'b1', json.dumps(kept))
run_turn(page(), graph(refused), '105')
check('the next bell carries the count', len(BELLS) == 2 and ' 3 ' in BELLS[1][0], BELLS[1:])
run_turn(page(), graph(refused), '106', bot_id='b2')
check('another bot has its own bell', len(BELLS) == 3)

chat, mark = run_turn(page(), graph(meta_error(551, 'This person is not available')), '107', bot_id='b3')
check('a customer who blocked the Page is marked', mark and mark['blocked'], mark)
check('without a bell and without reopening the chat',
      len(BELLS) == 3 and chat['last_sender_type'] == 'ai' and not chat['unread_count'], chat)

long_reply = '\n\n'.join('Dòng %d ' % n + 'x' * 1500 for n in range(3))
_chat, mark = run_turn(page(), graph(OK, refused), '108', long_reply)
check('a reply cut off halfway says so', mark and mark['state'] == 'partial', mark)
_chat, mark = run_turn(page(), graph(httpx.ReadTimeout('slow')), '109')
check('no clear answer is shown as unknown', mark and mark['state'] == 'unknown', mark)
_chat, mark = run_turn(page(), graph(httpx.ConnectError('getaddrinfo failed')), '110')
check('being offline is a plain failure', mark and mark['state'] == 'failed', mark)

conv, _ = file_message('120', 'customer', 'A')
_, answer_row = file_message('120', 'ai', 'B')
file_message('120', 'human', 'C')
bot_delivery.undelivered(answer_row, 'b9', {}, 'failed', 'x')
check('a person who answered since keeps the chat answered',
      conversations.chi_tiet(conv)['last_sender_type'] == 'human')

# Telegram, end to end.
def telegram():
    return telegram_bot.TelegramBot('1:T', '', None, giau_trang_thai=True)


_chat, mark = run_turn(telegram(), graph((200, {'ok': True, 'result': {'message_id': 1}})), '201')
check('Telegram: delivered, no mark', mark is None, mark)
_chat, mark = run_turn(
    telegram(), graph((403, {'ok': False, 'description': 'Forbidden: bot was blocked by the user'})), '202')
check('Telegram: a customer who blocked the bot', mark and mark['blocked'], mark)
_chat, mark = run_turn(
    telegram(), graph((400, {'ok': False, 'description': 'Bad Request: chat not found'})), '203', bot_id='b4')
check('Telegram: refused', mark and mark['state'] == 'failed' and not mark['blocked'], mark)


# The other channels, with their one low-level send call swapped out.
def answers_with(result):
    async def call(*_args, **_kwargs):
        return dict(result) if isinstance(result, dict) else result

    return call


NO = {'ok': False, 'error': 'refused', 'code': 7}
CHANNELS = [
    ('WhatsApp', lambda: whatsapp_bot.WhatsAppBot({'phone_number_id': '5', 'access_token': 'T'}, '', None,
                                                  giau_trang_thai=True), '_post_json', {'ok': True}, NO),
    ('Zalo OA', lambda: zalo_oa_bot.ZaloOABot({}, '', None, giau_trang_thai=True), '_send_one', {'ok': True}, NO),
    ('Zalo Bot', lambda: zalo_bot.ZaloBot('1:T', '', None, giau_trang_thai=True), '_post_piece',
     {'ok': True}, {'ok': False, 'description': 'refused', 'error_code': 400}),
    ('Slack', lambda: slack_bot.SlackBot({}, '', None, giau_trang_thai=True), '_post',
     {'ok': True}, {'ok': False, 'error': 'not_in_channel'}),
    ('Discord', lambda: discord_bot.DiscordBot('T', '', None, giau_trang_thai=True), '_post_chunk',
     (200, {'id': '1'}), (403, {'code': 50013})),
    ('Lark', lambda: lark_bot.LarkBot({}, '', None, giau_trang_thai=True), '_deliver_chunk',
     {'code': 0}, {'code': 230002}),
    ('Threads', lambda: threads_bot.ThreadsBot({}, '', None, giau_trang_thai=True), '_reply', {'ok': True}, NO),
    ('WeChat', lambda: wechat_bot.WeChatBot({}, '', None, giau_trang_thai=True), '_post_text', {'ok': True}, NO),
]
for name, build, call, good, bad in CHANNELS:
    marks = []
    for result in (good, bad):
        bot = build()
        setattr(bot, call, answers_with(result))
        marks.append(run_turn(bot, graph((200, {'ok': True, 'code': 0, 'errcode': 0})), f'3-{name}',
                              bot_id=f'b-{name}')[1])
    check(f'{name}: only the refused reply is marked',
          marks[0] is None and (marks[1] or {}).get('state') == 'failed', marks)

# A picture from a Zalo OA bot reaches `send_file` with the right chat.
bot = zalo_oa_bot.ZaloOABot({}, '', None, giau_trang_thai=True)
bot._send_one, handed = answers_with({'ok': True}), []


async def take_file(path, caption='', chat=None):
    handed.append((path, chat))
    return True, ''


bot.send_file = take_file
_chat, mark = run_turn(bot, graph(OK), '401', files=[{'path': 'a.jpg', 'caption': ''}])
check('Zalo OA sends its files', handed == [('a.jpg', '401')] and mark is None, (handed, mark))

# WhatsApp takes the message, then reports it undeliverable.
bot = CHANNELS[0][1]()
bot._post_json = answers_with({'ok': True, 'messages': [{'id': 'wamid.1'}]})
chat, mark = run_turn(bot, graph(OK), '501', bot_id='b5')
check('WhatsApp: accepted, no mark yet', mark is None, mark)
whatsapp_bot._note_failed_deliveries(
    {'statuses': [{'id': 'wamid.1', 'status': 'failed', 'recipient_id': '501',
                   'errors': [{'code': 131047, 'title': 'Re-engagement message'}]}]}, None)
late = conversations.tin_nhan(chat['id'], limit=5)[-1]['metadata'].get('delivery')
check('WhatsApp: the late failure is marked', late and late['state'] == 'failed', late)


# "Needs you" is the list the owner opens on, and a running bot normally keeps its chats out of it.
import inbox_state  # noqa: E402


def handled_by(external, light):
    rows = conversations.danh_sach(limit=200, _light=light)
    row = next(r for r in rows if r['external_chat_id'] == external)
    everyone = {'id': 'b', 'audience': 'all', 'reply_when': 'always'}
    return inbox_state.state(row, everyone, running=True, waiting=conversations.can_tra_loi(row))['who_code']


def says(sender, words, number):
    return conversations.ghi_su_kien({
        'channel': 'telegram', 'account_id': 'q', 'external_chat_id': '901', 'chat_type': 'private',
        'sender_type': sender, 'sender_id': '901', 'text': words, 'external_message_id': number})


says('customer', 'còn hàng không', 'q1')
answer = says('ai', 'Dạ còn ạ', 'q2')
check('a delivered answer: the AI has it', handled_by('901', True) == 'ai', handled_by('901', True))
conversations.mark_undelivered(answer['message_id'], {'state': 'failed', 'error': ''})
check('a lost answer puts the chat under "Needs you"',
      [handled_by('901', light) for light in (True, False)] == ['undelivered'] * 2)
says('customer', 'alo', 'q3')
check('the next message hands it back to the bot', handled_by('901', True) == 'ai', handled_by('901', True))
answer = says('ai', 'Dạ', 'q4')
conversations.mark_undelivered(answer['message_id'], {'state': 'failed', 'blocked': True}, reopen=False)
check('blocked by the customer: not there', handled_by('901', True) == 'ai')


# Personal Zalo keeps its own line under the message; the chat and the bell work as elsewhere.
from channels import zalo_personal  # noqa: E402

worker = next(v for v in vars(zalo_personal).values() if isinstance(v, type) and '_set_delivery' in vars(v))
nick = worker.__new__(worker)
nick._cfg = lambda: {'id': 'bz'}
says('customer', 'alo shop', 'z1')
answer = says('ai', 'Dạ em đây', 'z2')
nick._set_delivery(answer['message_id'], 'failed', 'refused')
check('personal Zalo: a refused reply puts the chat under "Needs you"',
      handled_by('901', True) == 'undelivered', handled_by('901', True))


# What a send tool passes to another chat before the reply is filed is not this reply.
def before_filing():
    with bot_delivery.turn() as state:
        bot_delivery.note(False, 'x')
        return state.refused


check('a report before the reply is filed is ignored', before_filing() == 0)
check('outside a customer turn nothing is recorded', bot_delivery.note(False, 'x') is None)

print(f'\n{"HỎNG " + str(failures) if failures else "Đạt hết"}')
sys.exit(1 if failures else 0)
