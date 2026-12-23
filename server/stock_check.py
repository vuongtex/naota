"""Hold a bot reply that says an item is in stock while the POS said it is sold out (radar weapon
4, part C).

"Dạ mẫu này còn hàng ạ" when the POS shows 0 left is the second costly mistake a shop bot makes
after a wrong price: the customer transfers money, the shop has nothing to ship, and the owner has
to apologise and refund. price_check.py guards prices; this guards the "còn hàng" sentence.

When the owner turns it on for a bot (`stock_check` on the bot record, OFF by default, because a
held reply makes the customer wait for the owner), the stock figures that the bot's own tools
returned in this turn (a POS product or inventory lookup) are compared with the finished reply:

  - a sentence of the reply that says "còn hàng", "có sẵn", "còn size M"... and names an item the
    tools showed with nothing left, or
  - a reply that says something is in stock, names no item, never says anything is sold out, while
    every item the tools showed this turn has nothing left,

is not sent: it waits as a draft in the Inbox, and the bell names the item.

What it never does:

  - It never calls the POS itself and never calls a model: it reads only what the bot's tools
    already returned in the turn, so it costs nothing.
  - It never changes the reply text.
  - With no stock figure read in the turn it holds nothing: a bot without a POS answers as before.
  - It only reads structured results (JSON with a stock, inventory or available field), not
    free text, so a product description that says "0 phí ship" is not taken for a stock count.
  - An item shown both with stock and without (two warehouses, two variants of one name) counts as
    in stock.

Learned from respond.io's AI answer checks (idea only, no code).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import unicodedata
from collections import deque
from typing import Any, Awaitable, Callable, Dict, List, Optional

SWITCH_KEY = 'stock_check'
MAX_KEPT = 200  # tool results held for bot turns, all bots together
RESULT_CHARS = 400_000  # characters of one tool result that are parsed
MAX_ITEMS = 500  # stock rows kept from one tool result
MAX_DEPTH = 12  # nesting read in one result
SHOWN_MAX = 3  # sold out items named in the owner's note
NAME_MIN = 3  # shorter item names (a size "M", a code "A1") are not matched in the reply

_lock = threading.Lock()
_kept: deque = deque(maxlen=MAX_KEPT)

# Field names that hold how many are left, written the ways POS apps write them (folded, no marks,
# "_" between words). A field that only says "quantity" counts when it sits inside a stock block.
_STOCK_KEYS = {
    'stock',
    'stocks',
    'in_stock',
    'instock',
    'is_in_stock',
    'stock_quantity',
    'stock_qty',
    'stock_level',
    'quantity_in_stock',
    'inventory',
    'inventory_quantity',
    'inventory_qty',
    'available',
    'available_quantity',
    'available_qty',
    'quantity_available',
    'qty_available',
    'availability',
    'on_hand',
    'onhand',
    'quantity_on_hand',
    'remain',
    'remaining',
    'remain_quantity',
    'ton',
    'ton_kho',
    'tonkho',
    'so_luong_ton',
    'sl_ton',
    'con_lai',
    'actual_quantity',
    'sellable',
    'sellable_quantity',
}
_STOCK_BLOCKS = ('stock', 'inventory', 'inventories', 'warehouse', 'kho', 'ton_kho')
_BLOCK_QTY = {'quantity', 'qty', 'total', 'remain', 'available', 'so_luong', 'count'}
_NAME_KEYS = (
    'name',
    'product_name',
    'title',
    'display_name',
    'full_name',
    'item_name',
    'variation_name',
    'variant_name',
    'ten',
    'ten_san_pham',
)
_OUT_WORDS = {
    'out_of_stock',
    'outofstock',
    'sold_out',
    'soldout',
    'unavailable',
    'het_hang',
    'het',
    'none',
    'no',
    'false',
}
_IN_WORDS = {'in_stock', 'instock', 'available', 'con_hang', 'con', 'yes', 'true'}

# "còn hàng", "có sẵn", "còn size M", "còn 2 cái", "in stock": the reply says it can be had.
_CLAIM = re.compile(
    r'\bcon (?:hang|san|size|sz|mau|day du|nhieu|it|nha|nhe|a|do|ban|sp|san pham|mau nay)\b'
    r'|\bcon \d+ ?(?:cai|chiec|bo|doi|sp|san pham|hop|chai|goi|cuon|cay|tui|hu|lo)\b'
    r'|\b(?:co san|san hang|van con|hang co san|in stock|available now|still available)\b'
)
# Words right before a claim that turn it around: "không còn hàng", "chưa có sẵn".
_NEGATED = re.compile(r'\b(?:khong|chua|het|ko|k|hong|cha|not|no longer)\s*(?:\w+\s*){0,1}$')
# The reply itself says something is sold out somewhere.
_OUT_CUE = re.compile(
    r'\b(?:het hang|het size|het mau|het roi|tam het|da het|khong con|ko con|chua co hang'
    r'|chay hang|out of stock|sold out)\b'
)
_SENTENCE = re.compile(r'[.!?\n;]+')


def _fold_char(ch: str) -> str:
    if ch in 'đĐ':
        return 'd'
    base = unicodedata.normalize('NFD', ch)[:1].lower()
    return base if len(base) == 1 else ch


def fold(text: Any) -> str:
    """Lower case without Vietnamese marks and with plain spaces: "Áo Thun Đen" -> "ao thun den"."""
    shown = unicodedata.normalize('NFC', str(text or ''))
    return re.sub(r'\s+', ' ', ''.join(_fold_char(ch) for ch in shown)).strip()


def _key(raw: Any) -> str:
    return re.sub(r'[^a-z0-9]+', '_', fold(raw)).strip('_')


# ---------------------------------------------------------------- stock rows in a tool result
def _number(raw: Any) -> Optional[float]:
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return float(raw)
    if isinstance(raw, str):
        s = raw.strip()
        if re.fullmatch(r'-?\d+(?:[.,]\d+)?', s):
            return float(s.replace(',', '.'))
    return None


def _stock_state(raw: Any) -> Optional[bool]:
    """True when the value says some are left, False when none are, None when it says neither."""
    if isinstance(raw, bool):
        return raw
    number = _number(raw)
    if number is not None:
        return number > 0
    if isinstance(raw, str):
        word = _key(raw)
        if word in _OUT_WORDS:
            return False
        if word in _IN_WORDS:
            return True
    return None


def _name_of(node: dict) -> str:
    for want in _NAME_KEYS:
        for k, v in node.items():
            if _key(k) == want and isinstance(v, str) and v.strip():
                return v.strip()[:120]
    return ''


def _block_state(node: dict) -> Optional[bool]:
    """A stock block such as {"quantity": 3} or {"available": 0, "reserved": 2}."""
    states = []
    for k, v in node.items():
        key = _key(k)
        if key in _STOCK_KEYS or key in _BLOCK_QTY:
            state = _stock_state(v)
            if state is not None:
                states.append(state)
    if not states:
        return None
    return any(states)


def _walk(node: Any, name: str, rows: List[tuple], depth: int) -> None:
    if depth > MAX_DEPTH or len(rows) >= MAX_ITEMS:
        return
    if isinstance(node, list):
        for item in node[:MAX_ITEMS]:
            _walk(item, name, rows, depth + 1)
        return
    if not isinstance(node, dict):
        return
    own = _name_of(node)
    if own and name and fold(name) not in fold(own):
        here = f'{name} {own}'
    else:
        here = own or name
    states = []
    for k, v in node.items():
        key = _key(k)
        if key in _STOCK_KEYS:
            if isinstance(v, dict):
                state = _block_state(v)
            elif isinstance(v, list):
                parts = [_block_state(x) for x in v if isinstance(x, dict)]
                parts = [p for p in parts if p is not None]
                state = any(parts) if parts else None
            else:
                state = _stock_state(v)
            if state is not None:
                states.append(state)
        elif key in _STOCK_BLOCKS and isinstance(v, (dict, list)):
            blocks = v if isinstance(v, list) else [v]
            parts = [_block_state(x) for x in blocks if isinstance(x, dict)]
            parts = [p for p in parts if p is not None]
            if parts:
                states.append(any(parts))
    if states and here:
        rows.append((here, any(states)))
    for k, v in node.items():
        if isinstance(v, (dict, list)) and _key(k) not in _STOCK_BLOCKS:
            _walk(v, here, rows, depth + 1)


def _parsed(result: Any) -> Any:
    """The JSON a tool returned: a dict or list as is, a JSON string decoded, MCP text blocks
    ({"type": "text", "text": "{...}"}) opened. Free text gives None."""
    if isinstance(result, (dict, list)):
        if isinstance(result, list) and all(
            isinstance(x, dict) and set(x) >= {'type', 'text'} for x in result
        ):
            return [_parsed(x.get('text')) for x in result]
        if (
            isinstance(result, dict)
            and set(result) >= {'content'}
            and isinstance(result.get('content'), list)
        ):
            return _parsed(result['content'])
        return result
    if isinstance(result, str):
        s = result.strip()[:RESULT_CHARS]
        if s[:1] in '[{':
            try:
                return json.loads(s)
            except ValueError:
                return None
    return None


def stock_rows(result: Any) -> List[tuple]:
    """(item name, has some left) for each item a tool result shows a stock figure for."""
    rows: List[tuple] = []
    data = _parsed(result)
    if data is not None:
        _walk(data, '', rows, 0)
    return rows


def merge(rows: List[tuple]) -> Dict[str, tuple]:
    """Folded name -> (name as written, has some left); any row with stock makes the item in stock."""
    out: Dict[str, tuple] = {}
    for name, left in rows:
        key = fold(name)
        if len(key) < NAME_MIN:
            continue
        shown, before = out.get(key, (name, False))
        out[key] = (shown, before or bool(left))
    return out


# ---------------------------------------------------------------- the reply against the rows
def _claims(sentence: str) -> bool:
    for m in _CLAIM.finditer(sentence):
        if not _NEGATED.search(sentence[max(0, m.start() - 20) : m.start()]):
            return True
    return False


def _mentions(sentence: str, name_key: str) -> bool:
    padded = f' {re.sub(r"[^a-z0-9]+", " ", sentence)} '
    words = [w for w in re.sub(r'[^a-z0-9]+', ' ', name_key).split() if w]
    if not words:
        return False
    if f' {" ".join(words)} ' in padded:
        return True
    # "áo thun basic đen" named as "mẫu basic đen": every word past the first, when 2 or more.
    tail = words[1:] if len(words) >= 3 else []
    return bool(tail) and f' {" ".join(tail)} ' in padded


def sold_out_claims(reply: Any, rows: List[tuple]) -> List[str]:
    """Items the reply says are in stock while the tool rows of the turn show none left."""
    items = merge(rows)
    if not items or not str(reply or '').strip():
        return []
    text = fold(reply)
    if not _CLAIM.search(text):
        return []
    held: List[str] = []
    named_any = False
    claimed_bare = False
    for sentence in _SENTENCE.split(text):
        if not _claims(sentence):
            continue
        named = [key for key in items if _mentions(sentence, key)]
        if named:
            named_any = True
            if _OUT_CUE.search(sentence):
                continue  # "mẫu A hết, mẫu B còn hàng": mixed sentence, leave to the owner's rules
            for key in named:
                shown, left = items[key]
                if not left and shown not in held:
                    held.append(shown)
        else:
            claimed_bare = True
    if not held and claimed_bare and not named_any and not _OUT_CUE.search(text):
        if not any(left for _shown, left in items.values()):
            held = [shown for shown, _left in items.values()]
    return held


# ---------------------------------------------------------------- what tools returned in a bot turn
def _turn() -> dict:
    try:
        import turn_context

        return turn_context.current() or {}
    except Exception:  # noqa: BLE001 - the record must never cost the tool its result
        return {}


def _note(result: Any) -> None:
    turn = _turn()
    bot = str(turn.get('bot_id') or '')
    if not bot:
        return
    rows = stock_rows(result)
    if not rows:
        return
    with _lock:
        _kept.append(
            {
                'at': time.time(),
                'bot_id': bot,
                'chat_id': str(turn.get('chat_id') or ''),
                'rows': rows,
            }
        )


def take(bot_id: Any, chat_id: Any, since: float) -> List[tuple]:
    """Stock rows the tools of a bot's turn returned in `chat_id` since `since`, and forget them."""
    bot, chat = str(bot_id or ''), str(chat_id or '')
    out: List[tuple] = []
    rest = []
    with _lock:
        for e in _kept:
            if e['bot_id'] == bot and e['chat_id'] == chat and e['at'] >= since:
                out.extend(e['rows'])
            else:
                rest.append(e)
        _kept.clear()
        _kept.extend(rest)
    return out


def wrap(call: Callable[[Any], Awaitable[Any]]) -> Callable[[Any], Awaitable[Any]]:
    """A route's `call` that notes the stock rows its result holds. The result goes back untouched."""

    async def _call(args):
        result = await call(args)
        try:
            _note(result)
        except Exception:  # noqa: BLE001
            pass
        return result

    return _call


# ---------------------------------------------------------------- the switch and the owner's note
def allowed() -> bool:
    """`NAOTA_STOCK_CHECK=0` turns the check off for every bot of this machine."""
    return str(os.environ.get('NAOTA_STOCK_CHECK', '1')).strip().lower() not in {
        '0',
        'false',
        'off',
    }


def on(bot: Optional[dict]) -> bool:
    return allowed() and bool((bot or {}).get(SWITCH_KEY))


def owner_note(items: List[str], customer: str = '') -> str:
    """Bell text: which items the bot called in stock, and that the reply waits as a draft."""
    import localefmt

    shown = ', '.join(items[:SHOWN_MAX])
    if len(items) > SHOWN_MAX:
        shown += ', ...'
    who = str(customer or '').strip()[:60]
    return localefmt.chu(
        f'Bot định nói còn hàng ({shown})'
        + (f' với {who}' if who else '')
        + ' nhưng POS vừa báo hết. Câu trả lời đang chờ bạn duyệt trong Hộp thư.',
        f'The bot was about to say {shown} is in stock'
        + (f' to {who}' if who else '')
        + ' but the POS has just shown none left. The reply is waiting for your approval in the Inbox.',
    )
