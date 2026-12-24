"""Price check before a bot reply goes out (radar weapon 4, part A).

    python tests/run.py price_check      (no network, no model)

Guarded here:
  1. `reply_amounts`: money written the Vietnamese way is read (450.000đ, 450k, 1tr2, 1,5 triệu,
     "giá 450.000"); phone numbers, sizes, quantities, weights and dollars are not prices.
  2. `unseen`: an amount found in the sources passes, so do whole multiples and a multiple plus
     shipping; a price sheet in thousands ("450") covers 450k; a made up price is caught.
  3. `wrap` / `take`: numbers a tool returned are kept only inside a bot turn, for that bot and
     chat, the result is untouched, and taking them forgets them.
  4. `unseen_prices` in the bot turn: nothing happens with the switch off or the machine switch
     off; with it on, the bot prompt, the customer's message, the chat history and tool numbers
     all count as seen; a failing check never holds a reply.
  5. Wiring: the hub wraps every tool, the turn keeps a held reply as a draft and rings the bell,
     the switch is off on a new bot, kept on create and edit, sent by the Chatbot form, worded in
     both languages.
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

import price_check  # noqa: E402
import turn_context  # noqa: E402

fails = []


def check(name, cond, more=''):
    print(
        ('ok   ' if cond else 'FAIL ')
        + name
        + (('  [' + str(more)[:400] + ']') if more and not cond else '')
    )
    if not cond:
        fails.append(name)


def values(text):
    return [v for v, _ in price_check.reply_amounts(text)]


# ============================================================
# 1. What counts as a price in a reply
# ============================================================
check('450.000đ', values('Dạ mẫu này giá 450.000đ ạ') == [450000], values('450.000đ'))
check('450k and 30k', values('Áo 450k, ship 30k') == [450000, 30000])
check('1tr2', values('Bộ này 1tr2 nha chị') == [1200000])
check('2tr5 and 1,5 triệu', values('Tổng 1,5 triệu, combo 2tr5') == [1500000, 2500000])
check('the sign ₫', values('Giá 99.000₫') == [99000])
check('VND and đồng', values('Còn 1.250.000 VND, hoặc 300 nghìn đồng') == [1250000, 300000])
check('a grouped number after a price word', values('giá 450.000 ạ') == [450000])
check('a bare grouped number elsewhere is not a price', values('Mã đơn 450.000 đã tạo') == [])
check('a phone number is not a price', values('Chị gọi 0912345678 nhé') == [])
check('a phone number with a stray d is not a price', values('SĐT 0912345678d') == [])
check('a size and a count are not prices', values('Size 39 còn 2 cái') == [])
check('kilograms are not thousands', values('2 kg cam') == [])
check('dollars are left out', values('Giá $12 nha') == [])
check('under 1.000 is not a price', values('Tặng 500đ') == [])
check(
    'the words come back as written',
    price_check.reply_amounts('Giá 1,5 triệu')[0][1] == '1,5 triệu',
)

# ============================================================
# 2. Seen or unseen
# ============================================================
sheet = ['Áo thun trắng: 450.000đ', 'Phí ship nội thành 30.000đ']
check('a listed price passes', price_check.unseen('Dạ áo này 450k ạ', sheet) == [])
check('two items pass', price_check.unseen('Hai áo là 900k ạ', sheet) == [])
check('two items plus shipping pass', price_check.unseen('Tổng 930.000đ gồm ship ạ', sheet) == [])
made_up = price_check.unseen('Dạ áo này 350k ạ', sheet)
check('a made up price is caught', [v for v, _ in made_up] == [350000], made_up)
check(
    'a sheet in thousands covers 450k',
    price_check.unseen('Dạ 450k ạ', ['| Áo thun | 450 |']) == [],
)
check('numbers from tools count', price_check.unseen('Dạ 1tr2 ạ', [], {1200000}) == [])
check('a reply without a price is never held', price_check.unseen('Dạ còn hàng ạ', []) == [])
check(
    'only the unseen amount is named',
    [v for v, _ in price_check.unseen('Áo 450k, quần 275k', sheet)] == [275000],
)
note = price_check.owner_note(made_up, 'Lan')
check('the bell names the amount and the customer', '350k' in note and 'Lan' in note, note)

# ============================================================
# 3. Tool numbers of a bot turn
# ============================================================


async def pos_tool(args):
    return {'items': [{'name': 'Giày', 'price': 1250000}, {'name': 'Dép', 'price': '199.000'}]}


wrapped = price_check.wrap(pos_tool)
plain = asyncio.run(wrapped({}))
check('outside a bot turn nothing is kept', price_check.take('b1', 'c1', 0) == set())
check('the result is untouched', plain == asyncio.run(pos_tool({})))
tok = turn_context.bind({'bot_id': 'b1', 'chat_id': 'c1', 'kenh': 'telegram'})
try:
    asyncio.run(wrapped({}))
finally:
    turn_context.reset(tok)
check('another chat gets nothing', price_check.take('b1', 'c2', 0) == set())
got = price_check.take('b1', 'c1', 0)
check('the bot turn gets the tool numbers', {1250000, 199000} <= got, got)
check('taking forgets them', price_check.take('b1', 'c1', 0) == set())


async def broken_tool(args):
    raise RuntimeError('pos down')


try:
    asyncio.run(price_check.wrap(broken_tool)({}))
    raised = False
except RuntimeError:
    raised = True
check('a failing tool still fails as before', raised)

# ============================================================
# 4. The check inside a bot turn
# ============================================================
import chatbot_runtime  # noqa: E402
import conversations  # noqa: E402

history = {7: [{'text': 'Quần jean bên em 320k ạ', 'sender_type': 'ai'}]}
real_prompt, real_msgs = chatbot_runtime.build_bot_prompt, conversations.tin_nhan
chatbot_runtime.build_bot_prompt = lambda cfg: 'Bảng giá: Áo thun 450.000đ. Ship 30k.'
conversations.tin_nhan = lambda cid, n=50, **kw: history.get(cid, [])
try:
    on = {'id': 'b1', 'price_check': True}
    check(
        'switch off: never held',
        chatbot_runtime.unseen_prices({'id': 'b1'}, {}, 'giá?', 'Dạ 350k ạ', set(), 7) == [],
    )
    check(
        'switch on: a made up price is held',
        bool(chatbot_runtime.unseen_prices(on, {}, 'giá?', 'Dạ 375k ạ', set(), 7)),
    )
    check(
        'the bot prompt counts',
        chatbot_runtime.unseen_prices(on, {}, 'giá?', 'Dạ áo 450k ạ', set(), 7) == [],
    )
    check(
        'the chat history counts',
        chatbot_runtime.unseen_prices(on, {}, 'lấy 2 quần', 'Dạ 2 quần 640k ạ', set(), 7) == [],
    )
    check(
        "the customer's own message counts",
        chatbot_runtime.unseen_prices(
            on, {}, 'em ck 500k rồi nhé', 'Dạ em nhận 500k ạ', set(), None
        )
        == [],
    )
    check(
        'tool numbers count',
        chatbot_runtime.unseen_prices(on, {}, 'giá?', 'Dạ 1.250.000đ ạ', {1250000}, None) == [],
    )
    os.environ['NAOTA_PRICE_CHECK'] = '0'
    check(
        'the machine switch turns it off',
        chatbot_runtime.unseen_prices(on, {}, 'giá?', 'Dạ 375k ạ', set(), 7) == [],
    )
    os.environ.pop('NAOTA_PRICE_CHECK')

    def broken(cfg):
        raise ValueError('agent file unreadable')

    chatbot_runtime.build_bot_prompt = broken
    check(
        'a failing check never holds a reply',
        chatbot_runtime.unseen_prices(on, {}, 'giá?', 'Dạ 375k ạ', set(), 7) == [],
    )
finally:
    chatbot_runtime.build_bot_prompt, conversations.tin_nhan = real_prompt, real_msgs

# ============================================================
# 5. Wiring and the switch
# ============================================================
import chatbot_store  # noqa: E402

hub = (ROOT / 'server' / 'mcp_hub.py').read_text(encoding='utf-8')
check('the hub wraps every tool', 'add_price_evidence(route)' in hub)
rt = (ROOT / 'server' / 'chatbot_runtime.py').read_text(encoding='utf-8')
check('the turn takes the tool numbers', 'price_check.take(bot_id, chat_id, turn_started)' in rt)
check(
    'a held reply becomes a draft and rings the bell',
    "or conversations.che_do(channel, account, chat_id) == 'draft'" in rt
    and 'price_held\n                or stock_held' in rt
    and 'price_check.owner_note(price_held, who)' in rt
    and 'held_note(price_held, stock_held, who)' in rt,
)
check('a new bot has it off', price_check.on({}) is False)
check('the store accepts the switch from the form', 'price_check' in chatbot_store._PATCHABLE)
src = (ROOT / 'server' / 'chatbot_store.py').read_text(encoding='utf-8')
check("a new bot keeps the form's value", "'price_check': clean_bat(field('price_check'))" in src)
check('an edit keeps it', "'price_check': _switch('price_check')" in src)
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
