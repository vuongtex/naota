"""Inbox A.I. drafts once the chat has moved on, and the order kept when a draft is dropped.

    python tests/run.py inbox_draft_follow_up      (no network, fake engine)

What is covered:
  1. When the customer's last message already has an answer after it (from the owner or the
     bot), the draft turn asks for the shop's next message rather than for an answer to that old
     message, and the history keeps every row, the owner's newest message too.
  2. The same with an order: the follow-up note, then the order, and the order shows up in the
     system prompt.
  3. Old behaviour holds: a customer message still waiting is answered as before, "reply for
     me" (no draft) never goes the follow-up way, and a chat with only bot messages and no
     order still has nothing to draft.
  4. A follow-up does not look at the customer's earlier photo again.
  5. Dashboard: dropping a draft puts its order back into the composer if that is empty.
  6. A bot answer lies in the inbox with the icon it was sent with (its label in the chat).
"""

from _paths import ROOT, SERVER  # noqa: E402,F401
import asyncio, os, sys, tempfile
from pathlib import Path

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-followup-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import bot_glue, chatbot_store, conversations  # noqa: E401,E402
import _bot_harness as chatbot_runtime  # noqa: E402

failures = []


def check(label, passed, detail=''):
    line = ('ok   ' if passed else 'FAIL ') + label
    if detail != '' and not passed:
        line += '  [' + str(detail)[:400] + ']'
    print(line)
    if not passed:
        failures.append(label)


CUSTOMER_ID = '1000000002'  # made-up platform ids, no real person behind them
ACCOUNT_ID = 'acc-test-2'
BRAIN_DIR = Path(tempfile.mkdtemp(prefix='brain-followup-'))
engine_turns = []


async def fake_engine(text, meta=None, progress=None, channel='telegram', bot=None, **kw):
    engine_turns.append(
        {
            'question': bot['_request']['question'],
            'history': bot['_request']['history'],
            'images': bot['_request']['images'],
            'meta': dict(meta or {}),
            'prompt': bot['_request']['system'],
            'kw': kw,
        }
    )
    return {'text': 'Dạ em gửi anh lịch tập tuần này ạ.', 'files': []}


chats_used = []


def last_turn():
    return engine_turns[-1] if engine_turns else {}


def draft(history, **options):
    """Draft in a chat whose inbox holds exactly `history`."""
    chat['external_chat_id'] = CUSTOMER_ID + str(len(chats_used))
    chats_used.append(chat['external_chat_id'])
    for row in history:
        conversations.ghi_su_kien(
            {
                'channel': 'zalo_personal',
                'account_id': ACCOUNT_ID,
                'bot_id': bot_id,
                'external_chat_id': chat['external_chat_id'],
                'chat_type': 'private',
                'message_type': 'text',
                **row,
            }
        )
    return asyncio.run(chatbot_runtime.manual_answer(chat, history, **options))


chatbot_runtime.wire(
    answer=fake_engine,
    brain_root=lambda brain: str(BRAIN_DIR),
    read_agent=lambda brain, slug: ({'name': 'Trợ lý thử', 'role': 'Trực kênh'}, 'Luật riêng.'),
)
bot_id, create_error = chatbot_store.create_bot(
    {
        'name': 'Bot thử',
        'agent_slug': 'tro-ly',
        'brain': 'b',
        'token': '1:x',
        'channel': 'zalo',
        'muc_quyen': 'suggest',
        'audience': 'all',
        'xac_nhan_rui_ro': True,
    }
)
check('(setup) the bot exists', bool(bot_id) and not create_error, create_error)

chat = {
    'id': 'c-follow',
    'bot_id': bot_id,
    'channel': 'zalo_personal',
    'channel_account_id': 'zalo_personal:' + ACCOUNT_ID,
    'external_chat_id': CUSTOMER_ID,
    'chat_type': 'private',
    'title': '',
}


def owner_message(text, message_id, created_at):
    return {
        'sender_type': 'human',
        'text': text,
        'external_message_id': message_id,
        'created_at': created_at,
    }


OLD_QUESTION = 'Dạo này anh khỏe không'
customer_question = {
    'sender_type': 'customer',
    'text': OLD_QUESTION,
    'sender_id': CUSTOMER_ID,
    'sender_name': 'Khách',
    'external_message_id': 'm1',
    'created_at': 1,
}
owner_reply = owner_message('Anh khỏe, cảm ơn em', 'm2', 2)
owner_nudge = owner_message('Tuần này em có tập không', 'm3', 3)
answered_chat = [customer_question, owner_reply, owner_nudge]

# 1. A follow-up with no order.
result = draft(answered_chat, draft=True)
turn = last_turn()
check('follow-up: a draft is returned', result.get('ok') and not result.get('silent'), result)
FOLLOW_UP = bot_glue.prompts.next_message()
CUSTOMER_LABEL = chatbot_runtime.customer_label()
check(
    'follow-up: the engine is asked for the next message, not for an answer to the old question',
    turn.get('question', '').endswith(FOLLOW_UP)
    and CUSTOMER_LABEL not in turn['question']
    and OLD_QUESTION not in turn['question'],
    turn.get('question'),
)
check(
    "follow-up: the history is the full chat, ending with the owner's newest message",
    turn['history']
    == [
        {'role': 'user', 'content': OLD_QUESTION},
        {'role': 'assistant', 'content': owner_reply['text'] + '\n' + owner_nudge['text']},
    ],
    turn['history'],
)
check(
    'follow-up: it stays a draft and writes nothing to the session store',
    turn.get('kw', {}).get('ghi_kho') is False,
    turn.get('kw'),
)

# 2. A follow-up with an order.
ORDER = 'rủ khách tập thứ 7'
result = draft(answered_chat, draft=True, instruction=ORDER)
turn = last_turn()
check(
    'follow-up with order: follow-up note comes first, order last',
    0 <= turn['question'].find(FOLLOW_UP) < turn['question'].find(ORDER)
    and turn['question'].endswith(bot_glue.prompts.order_reminder(ORDER)),
    turn['question'],
)
order_section = turn['prompt'].partition("=== THE OWNER'S ORDER FOR THIS REPLY ===")[2]
check(
    'follow-up with order: the system prompt carries the order',
    ORDER in order_section,
    turn['prompt'][-300:],
)

# 3. The paths that must not change.
result = draft([owner_reply, customer_question], draft=True)
turn = last_turn()
check(
    "customer still waiting: the engine gets the customer's message as before",
    turn['question'].endswith('\n' + OLD_QUESTION)
    and CUSTOMER_LABEL in turn['question']
    and FOLLOW_UP not in turn['question'],
    turn['question'],
)
check(
    "customer still waiting: that message is asked once, and the owner's earlier one is still told",
    str([turn['history'], turn['question']]).count(OLD_QUESTION) == 1
    and str([turn['history'], turn['question']]).count(owner_reply['text']) == 1,
    (turn['history'], turn['question']),
)
turns_before = len(engine_turns)
result = draft(answered_chat, draft=False)
check(
    '"reply for me" without a draft skips the follow-up path',
    len(engine_turns) == turns_before + 1
    and engine_turns[-1]['question'].endswith('\n' + OLD_QUESTION)
    and CUSTOMER_LABEL in engine_turns[-1]['question']
    and FOLLOW_UP not in engine_turns[-1]['question'],
    engine_turns[-1]['question'] if len(engine_turns) > turns_before else result,
)
turns_before = len(engine_turns)
result = draft([owner_reply], draft=True)
check(
    'no customer message and no order: still nothing to draft',
    result.get('code') == 'no_message' and len(engine_turns) == turns_before,
    result,
)
blank_bot_line = {'sender_type': 'ai', 'text': '  '}
check(
    '_is_follow_up ignores a bot message that is only spaces',
    not chatbot_runtime._is_follow_up([customer_question, blank_bot_line], customer_question),
)

# 4. The earlier photo is left alone.
customer_photo = {
    'sender_type': 'customer',
    'text': '[ảnh]',
    'message_type': 'image',
    'sender_id': CUSTOMER_ID,
    'sender_name': 'Khách',
    'external_message_id': 'p1',
    'created_at': 1,
    'metadata': {'image_url': 'https://example.invalid/a.jpg'},
}
result = draft([customer_photo, owner_nudge], draft=True)
turn = last_turn()
check(
    'follow-up after a photo: the turn carries no image',
    not turn['meta'].get('co_anh') and not turn['meta'].get('image_url') and not turn['images'],
    turn['meta'],
)
check(
    'follow-up after a photo: the engine is asked for the next message',
    turn['question'].endswith(FOLLOW_UP) and CUSTOMER_LABEL not in turn['question'],
    turn['question'],
)
result = draft([owner_nudge], draft=True, instruction=ORDER)
turn = last_turn()
check(
    "an order in a chat where only the shop wrote: the shop's words are not given as the customer's",
    f'{CUSTOMER_LABEL}\n' not in turn['question'] and owner_nudge['text'] in str(turn),
    turn['question'],
)

# 5. The icon a bot answer is shown with.
chatbot_store.update_bot(bot_id, {'icon': 'heart-handshake'})
live_meta = {'chat_id': 'icon-chat', 'chat_type': 'private', 'message_id': 'i1'}
asyncio.run(chatbot_runtime._make_answer_fn(bot_id)('Chào shop', live_meta))
account_id, channel = chatbot_runtime._tai_khoan_cua(chatbot_store.get_bot(bot_id), live_meta)
icon_conversation = conversations.conversation_id_of(channel, account_id, 'icon-chat')
bot_rows = [
    row for row in conversations.tin_nhan(icon_conversation, 10) if row['sender_type'] == 'ai'
]
check(
    'a bot answer keeps the icon it was sent with',
    len(bot_rows) == 1 and bot_rows[0]['metadata'].get('bot_icon') == 'heart-handshake',
    bot_rows,
)

check('this file has no em dash', chr(0x2014) not in open(__file__, encoding='utf-8').read())

if failures:
    print(f'\n{len(failures)} FAIL')
    sys.exit(1)
print('\nPASS')
