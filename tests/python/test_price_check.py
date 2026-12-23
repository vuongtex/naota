"""Price check before a bot reply goes out, from the tool that gave a number to the held reply.

    python tests/run.py price_check      (no network, no model)

How amounts are read and compared is in test_bot_money.py. Guarded here:
  1. the tool hub: numbers a tool returned are kept only inside a bot turn, for that bot and chat;
     the result is untouched, taking them forgets them, a failing tool fails as before;
  2. a live turn: nothing happens with the bot's switch off or the machine switch off; with it on,
     a made up price goes to nobody, becomes the owner's draft and rings the bell, while the bot
     prompt, the customer's message, the chat history and tool numbers all count as seen; a failing
     check never holds a reply;
  3. the switch: off on a new bot, kept on create and edit, accepted by the route, sent by the
     Chatbot form, worded in both languages.
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-price-check-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import bot_money  # noqa: E402
import chatbot_store  # noqa: E402
import conversations  # noqa: E402
import mcp_hub  # noqa: E402
import turn_context  # noqa: E402
import _bot_harness as chatbot_runtime  # noqa: E402
from bot_figures import FIGURES  # noqa: E402

fails = []


def check(name, cond, more=''):
    print(
        ('ok   ' if cond else 'FAIL ')
        + name
        + (('  [' + str(more)[:400] + ']') if more and not cond else '')
    )
    if not cond:
        fails.append(name)


# ============================================================
# 1. Tool numbers of a bot turn, through the hub
# ============================================================


async def pos_tool(args):
    return {'items': [{'name': 'Giày', 'price': 1250000}, {'name': 'Dép', 'price': '199.000'}]}


async def broken_tool(args):
    raise RuntimeError('pos down')


def amounts(bot_id, chat_id):
    return {value for figures in FIGURES.take((bot_id, chat_id), 0) for value in figures.sure}


def in_bot_turn(call, bot_id, chat_id):
    token = turn_context.bind({'bot_id': bot_id, 'chat_id': chat_id, 'kenh': 'telegram'})
    try:
        return asyncio.run(call({}))
    finally:
        turn_context.reset(token)


route = mcp_hub.add_price_evidence({'pos__items': {'call': pos_tool}, 'pos__down': {'call': broken_tool}})
wrapped = route['pos__items']['call']
plain = asyncio.run(wrapped({}))
check('outside a bot turn nothing is kept', amounts('b1', 'c1') == set())
check('the result is untouched', plain == asyncio.run(pos_tool({})), plain)
in_bot_turn(wrapped, 'b1', 'c1')
check('another chat gets nothing', amounts('b1', 'c2') == set())
got = amounts('b1', 'c1')
check('the bot turn gets the tool numbers', {1250000, 199000} <= got, got)
check('taking forgets them', amounts('b1', 'c1') == set())
try:
    asyncio.run(route['pos__down']['call']({}))
    raised = False
except RuntimeError:
    raised = True
check('a failing tool still fails as before', raised)

# ============================================================
# 2. The check inside a live turn
# ============================================================
BRAIN = tempfile.mkdtemp(prefix='naota-price-brain-')
bell = []
engine_plan = {'reply': '', 'tool': False}


async def fake_engine(text, meta, progress, *, channel='', bot=None, **kw):
    if engine_plan['tool']:
        token = turn_context.bind({'bot_id': bot['id'], 'chat_id': meta['chat_id'], 'kenh': channel})
        try:
            await wrapped({})
        finally:
            turn_context.reset(token)
    return {'text': engine_plan['reply'], 'files': []}


chatbot_runtime.wire(
    answer=fake_engine,
    brain_root=lambda brain: BRAIN,
    read_agent=lambda brain, slug: ({'name': 'Lan'}, 'Bảng giá: Áo thun 450.000đ. Ship 30k.'),
    notify=lambda text, channel=None: bell.append(text),
)
bot_id, problem = chatbot_store.create_bot(
    {'name': 'Lan', 'agent_slug': 'lan', 'brain': 'b', 'muc_quyen': 'suggest'}
)
check('(setup) bot created', bool(bot_id) and not problem, problem)
check('a new bot has it off', chatbot_store.get_bot(bot_id).get('price_check') is not True)
answer = chatbot_runtime._make_answer_fn(bot_id)
message_number = [0]


def ask(chat, text, reply, tool=False):
    """One live turn whose engine says `reply`."""
    message_number[0] += 1
    engine_plan.update(reply=reply, tool=tool)
    meta = {'chat_id': chat, 'chat_type': 'private', 'user_id': chat, 'user_name': 'Chị Hoa',
            'message_id': f'm{message_number[0]}', 'platform': 'telegram', '_kenh': 'telegram'}  # fmt: skip
    return asyncio.run(answer(text, meta))


def sent(result, reply):
    return result.get('text') == reply and not result.get('price_held')


def switch(value):
    chatbot_store.update_bot(bot_id, {'price_check': value})
    return chatbot_store.get_bot(bot_id).get('price_check')


out = ask('1', 'giá?', 'Dạ 375k ạ')
check('switch off: never held', sent(out, 'Dạ 375k ạ'), out)
check('an edit turns it on', switch('1') is True)

bell.clear()
out = ask('2', 'giá?', 'Dạ 375k ạ')
check(
    'switch on: a made up price is held, the customer gets nothing',
    out.get('price_held') is True and out.get('text') == '' and out.get('im_lang') is True,
    out,
)
check(
    'the bell names the amount and the customer',
    len(bell) == 1 and '375k' in bell[0] and 'Chị Hoa' in bell[0],
    bell,
)
conversation = conversations.conversation_id_of('telegram', bot_id, '2')
rows = conversations.tin_nhan(conversation)
check(
    'the held reply is not filed as something the bot said',
    [row['sender_type'] for row in rows] == ['customer'],
    rows,
)
chat_row = next(c for c in conversations.danh_sach(limit=50) if c['id'] == conversation)
draft = conversations.draft_of(chat_row) or {}
check("the held reply waits as the owner's draft", draft.get('text') == 'Dạ 375k ạ', chat_row)

out = ask('3', 'giá?', 'Dạ áo 450k ạ')
check('the bot prompt counts', sent(out, 'Dạ áo 450k ạ'), out)
conversations.ghi_su_kien(
    {'channel': 'telegram', 'account_id': bot_id, 'bot_id': bot_id, 'external_chat_id': '4',
     'chat_type': 'private', 'sender_type': 'human', 'text': 'Quần jean bên em 320k ạ',
     'external_message_id': 'h1'}
)  # fmt: skip
out = ask('4', 'lấy 2 quần', 'Dạ 2 quần 640k ạ')
check('the chat history counts', sent(out, 'Dạ 2 quần 640k ạ'), out)
out = ask('5', 'lấy 2 quần', 'Dạ 2 quần 640k ạ')
check("...but not the history of somebody else's chat", out.get('price_held') is True, out)
out = ask('6', 'em ck 500k rồi nhé', 'Dạ em nhận 500k ạ')
check("the customer's own message counts", sent(out, 'Dạ em nhận 500k ạ'), out)
out = ask('7', 'giá giày?', 'Dạ 1.250.000đ ạ', tool=True)
check('tool numbers count', sent(out, 'Dạ 1.250.000đ ạ'), out)
out = ask('8', 'giá giày?', 'Dạ 1.250.000đ ạ')
check('...for the turn that called the tool only', out.get('price_held') is True, out)

os.environ['NAOTA_PRICE_CHECK'] = '0'
out = ask('9', 'giá?', 'Dạ 375k ạ')
os.environ.pop('NAOTA_PRICE_CHECK')
check('the machine switch turns it off', sent(out, 'Dạ 375k ạ'), out)


def broken_check(*args, **kw):
    raise ValueError('agent file unreadable')


real_check, bot_money.unseen_prices = bot_money.unseen_prices, broken_check
out = ask('10', 'giá?', 'Dạ 375k ạ')
bot_money.unseen_prices = real_check
check('a failing check never holds a reply', sent(out, 'Dạ 375k ạ'), out)

# ============================================================
# 3. The switch
# ============================================================
check('an edit turns it off again', switch('0') is not True)
switched, problem = chatbot_store.create_bot(
    {'name': 'Mai', 'agent_slug': 'mai', 'brain': 'b', 'muc_quyen': 'suggest', 'price_check': '1'}
)
check(
    "a new bot keeps the form's value",
    bool(switched) and chatbot_store.get_bot(switched).get('price_check') is True,
    problem,
)
mainsrc = main_family_source()
check(
    'creating a bot accepts it',
    "price_check: str = Form('')" in mainsrc and "'price_check': price_check" in mainsrc,
)
js = (ROOT / 'dashboard' / 'chatbots.js').read_text(encoding='utf-8')
check('the Chatbot form sends it', "price_check: flag(tickOf('#cbPriceCheck'))" in js)
for lang in ('vi', 'en'):
    w = json.loads((ROOT / 'dashboard' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
    check(
        f'its words exist in {lang}',
        all(w.get(k) for k in ('cb.price_check', 'cb.hint_price_check')),
    )

print()
if fails:
    print(f'FAIL - test_price_check: {len(fails)}')
    sys.exit(1)
print('OK - test_price_check: all pass')
