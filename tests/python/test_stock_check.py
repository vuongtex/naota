"""Stock check before a bot reply goes out (radar weapon 4, part C).

    python tests/run.py stock_check      (no network, no model)

Guarded here:
  1. `stock_rows`: stock figures are read from the JSON POS tools return (a number, a bool, a
     word, a stock block, variants under a product, MCP text blocks); free text gives nothing.
  2. `sold_out_claims`: "còn hàng" for an item shown with 0 left is caught, by name or bare when
     every item read is sold out; "hết hàng", "không còn", a mixed sentence, an item with stock,
     another item and a reply with no claim are left alone.
  3. `wrap` / `take`: rows a tool returned are kept only inside a bot turn, for that bot and
     chat, the result is untouched, and taking them forgets them.
  4. `sold_out_held` in the bot turn: off with the switch off, with the machine switch off and
     with no stock read; a failing check never holds a reply; the bell names the item.
  5. Wiring: the hub wraps every tool, both turns (customer reply, staff relay) keep a held reply
     as a draft, the switch is off on a new bot, kept on create and edit, sent by the Chatbot
     form, worded in both languages.
"""

from _paths import ROOT, SERVER, main_family_source  # noqa: E402,F401
import asyncio
import json
import os
import sys
import tempfile

os.environ['NAOTA_STATE_DIR'] = tempfile.mkdtemp(prefix='naota-stock-check-')
try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

import stock_check  # noqa: E402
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


# ============================================================
# 1. Stock figures in a tool result
# ============================================================
rows = stock_check.stock_rows(
    {'products': [{'name': 'Áo thun đen', 'stock': 0}, {'name': 'Quần jean', 'stock': 4}]}
)
check('numbers per product', rows == [('Áo thun đen', False), ('Quần jean', True)], rows)
rows = stock_check.stock_rows('[{"product_name": "Giày trắng", "in_stock": false}]')
check('a JSON string and a bool', rows == [('Giày trắng', False)], rows)
rows = stock_check.stock_rows([{'type': 'text', 'text': '{"title": "Túi da", "available": "0"}'}])
check('MCP text blocks and a number written as text', rows == [('Túi da', False)], rows)
rows = stock_check.stock_rows({'name': 'Váy hoa', 'status': 'x', 'availability': 'out_of_stock'})
check('a stock word', rows == [('Váy hoa', False)], rows)
rows = stock_check.stock_rows(
    {'name': 'Mũ len', 'inventory': {'quantity': 3, 'reserved': 1}, 'price': 120000}
)
check('a stock block', rows == [('Mũ len', True)], rows)
rows = stock_check.stock_rows(
    {
        'name': 'Áo polo',
        'variations': [
            {'name': 'Trắng M', 'remain_quantity': 0},
            {'name': 'Đen L', 'remain_quantity': 2},
        ],
    }
)
check(
    'variants carry the product name',
    rows == [('Áo polo Trắng M', False), ('Áo polo Đen L', True)],
    rows,
)
rows = stock_check.stock_rows(
    {'name': 'Áo polo', 'variations': [{'name': 'Áo polo Xanh', 'stock': 0}]}
)
check(
    'a variant that repeats the product name is not doubled',
    rows == [('Áo polo Xanh', False)],
    rows,
)
check('free text gives nothing', stock_check.stock_rows('Áo thun còn 0 cái, 0 phí ship') == [])
check('no stock field gives nothing', stock_check.stock_rows({'name': 'Áo', 'price': 1}) == [])
check(
    'an order quantity is not stock',
    stock_check.stock_rows({'name': 'Áo thun', 'quantity': 0}) == [],
)
check('broken JSON gives nothing', stock_check.stock_rows('{"name": "Áo", "stock": ') == [])

# ============================================================
# 2. The reply against the rows
# ============================================================
SHEET = [('Áo thun đen', False), ('Quần jean', True)]


def held(reply, rows=SHEET):
    return stock_check.sold_out_claims(reply, rows)


check(
    'in stock for a sold out item is caught', held('Dạ áo thun đen còn hàng ạ') == ['Áo thun đen']
)
check('"có sẵn" counts too', held('Áo thun đen bên em có sẵn nha chị') == ['Áo thun đen'])
check('"còn size M" counts too', held('Mẫu áo thun đen còn size M ạ') == ['Áo thun đen'])
check('"còn 2 cái" counts too', held('Áo thun đen còn 2 cái thôi ạ') == ['Áo thun đen'])
check('an item with stock passes', held('Quần jean còn hàng ạ') == [])
check('"hết hàng" passes', held('Dạ áo thun đen hết hàng rồi ạ') == [])
check('"không còn hàng" passes', held('Áo thun đen không còn hàng ạ') == [])
check('"chưa có sẵn" passes', held('Áo thun đen chưa có sẵn ạ') == [])
check(
    'sold out said, another item offered',
    held('Áo thun đen hết rồi ạ. Quần jean thì còn hàng nha chị') == [],
)
check(
    'a mixed sentence is left to the owner',
    held('Áo thun đen hết hàng, quần jean còn hàng ạ') == [],
)
check('no claim, nothing held', held('Dạ áo thun đen giá 250k ạ') == [])
only_out = [('Áo thun đen', False)]
check(
    'a bare claim when all read are sold out',
    held('Dạ còn hàng ạ chị', only_out) == ['Áo thun đen'],
)
check('a bare claim when something has stock passes', held('Dạ còn hàng ạ chị') == [])
check(
    'a bare claim with a sold out word passes',
    held('Màu này hết rồi, còn hàng màu khác ạ', only_out) == [],
)
check(
    'an item both with and without stock counts in stock',
    held('Áo thun đen còn hàng ạ', SHEET + [('Áo thun đen', True)]) == [],
)
check('no rows, nothing held', held('Áo thun đen còn hàng ạ', []) == [])
check(
    'names under 3 letters are not matched',
    held('Size M còn hàng ạ', [('M', False), ('Áo', True)]) == [],
)
variants = [('Áo polo Trắng M', False), ('Áo polo Đen L', True), ('Áo polo', True)]
check(
    'a sold out variant by its name',
    held('Áo polo trắng M còn hàng ạ', variants) == ['Áo polo Trắng M'],
)
check('the product in stock passes', held('Áo polo còn hàng ạ', variants) == [])
check('in English too', held('The Áo thun đen is in stock') == ['Áo thun đen'])

# ============================================================
# 3. Rows kept for a bot turn
# ============================================================


async def pos_tool(args):
    return {'items': [{'name': 'Giày', 'stock': 0}]}


wrapped = stock_check.wrap(pos_tool)
plain = asyncio.run(wrapped({}))
check('outside a bot turn nothing is kept', stock_check.take('b1', 'c1', 0) == [])
check('the result is untouched', plain == asyncio.run(pos_tool({})))
tok = turn_context.bind({'bot_id': 'b1', 'chat_id': 'c1', 'kenh': 'telegram'})
try:
    asyncio.run(wrapped({}))
finally:
    turn_context.reset(tok)
check('another chat gets nothing', stock_check.take('b1', 'c2', 0) == [])
got = stock_check.take('b1', 'c1', 0)
check('the bot turn gets the rows', got == [('Giày', False)], got)
check('taking forgets them', stock_check.take('b1', 'c1', 0) == [])


async def broken_tool(args):
    raise RuntimeError('pos down')


try:
    asyncio.run(stock_check.wrap(broken_tool)({}))
    raised = False
except RuntimeError:
    raised = True
check('a failing tool still fails as before', raised)

# ============================================================
# 4. The check inside a bot turn
# ============================================================
import bot_glue  # noqa: E402
import asyncio, time  # noqa: E401,E402
from types import SimpleNamespace  # noqa: E402
from bot_reply import Reply  # noqa: E402

on = {'id': 'b1', 'stock_check': True}
reply = 'Dạ áo thun đen còn hàng ạ'


def held_in_turn(bot, text, rows):
    stock_check._kept.append({'at': time.time(), 'bot_id': 'b1', 'chat_id': 'c1', 'rows': rows})
    turn = SimpleNamespace(bot=bot, place=SimpleNamespace(bot_id='b1', chat='c1'), start=time.time() - 5)
    return asyncio.run(bot_glue.engine._sold_out(turn, SimpleNamespace(error='', text=text)))


def bell_words(prices, items, who):
    waiting = Reply()
    waiting.prices, waiting.sold_out = prices, items
    return bot_glue.engine.held_words(who, waiting)


check('switch off: never held', held_in_turn({'id': 'b1'}, reply, SHEET) == [])
check('switch on: held', held_in_turn(on, reply, SHEET) == ['Áo thun đen'])
check('no stock read: never held', held_in_turn(on, reply, []) == [])
os.environ['NAOTA_STOCK_CHECK'] = '0'
check('the machine switch turns it off', held_in_turn(on, reply, SHEET) == [])
os.environ.pop('NAOTA_STOCK_CHECK')
real = stock_check.sold_out_claims
stock_check.sold_out_claims = lambda *a: (_ for _ in ()).throw(ValueError('broken'))
try:
    check(
        'a failing check never holds a reply', held_in_turn(on, reply, SHEET) == []
    )
finally:
    stock_check.sold_out_claims = real
note = bell_words([], ['Áo thun đen'], 'Lan')
check('the bell names the item', 'Áo thun đen' in note and 'Lan' in note, note)
both = bell_words(['375k'], ['Áo thun đen'], 'Lan')
check('price and stock in one bell', '375k' in both and 'Áo thun đen' in both, both)

# ============================================================
# 5. Wiring and the switch
# ============================================================
import chatbot_store  # noqa: E402

hub = (ROOT / 'server' / 'mcp_hub.py').read_text(encoding='utf-8')
check('the hub wraps every tool', 'add_stock_evidence(route)' in hub)
rt = (ROOT / 'server' / 'chatbot_runtime.py').read_text(encoding='utf-8')
check('the staff relay drafts a doubtful reply too', 'drafting = reply.doubtful or' in rt)
check('a new bot has it off', stock_check.on({}) is False)
check('the store accepts the switch from the form', 'stock_check' in chatbot_store._PATCHABLE)
src = (ROOT / 'server' / 'chatbot_store.py').read_text(encoding='utf-8')
check("a new bot keeps the form's value", "'stock_check': clean_bat(field('stock_check'))" in src)
check('an edit keeps it', "'stock_check': _switch('stock_check')" in src)
mainsrc = main_family_source()
check(
    'creating a bot accepts it',
    "stock_check: str = Form('')" in mainsrc and "'stock_check': stock_check" in mainsrc,
)
js = (ROOT / 'dashboard' / 'chatbots.js').read_text(encoding='utf-8')
check('the Chatbot form sends it', "stock_check: flag(tickOf('#cbStockCheck'))" in js)
for lang in ('vi', 'en'):
    w = json.loads((ROOT / 'dashboard' / 'i18n' / f'{lang}.json').read_text(encoding='utf-8'))
    check(
        f'its words exist in {lang}',
        all(w.get(k) for k in ('cb.stock_check', 'cb.hint_stock_check')),
    )

print()
if fails:
    print(f'FAIL - test_stock_check: {len(fails)}')
    sys.exit(1)
print('OK - test_stock_check: all pass')
