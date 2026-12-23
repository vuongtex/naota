"""Naota's door to the provider book (provider_ledger.py).

The ledger knows nothing about Naota: it gets the `model` settings section, the rest book and
the name of a card's old key field handed in. This module binds those to this server, and turns
ledger answers into the plain dicts the routes, the chat router and background work pass around.

Every function takes the `model` section itself. A function that changes it edits that dict in
place; the caller holds the settings lock and writes the file.
"""

from __future__ import annotations

import secrets
import threading

import config as cfgmod
import localefmt
from provider_ledger import DEFAULT_LEVEL, LEVELS, Ledger, RestBook  # noqa: F401 (read as routing_book.<name>)

# The name every release so far gave the one key a card had before it kept a list of keys.
OLD_KEY_NAME = 'Key 1'

# Step names the Models page and background chains already know, by ledger role.
_STEP_OF_ROLE = {'background': 'background', 'primary': 'main', 'fallback': 'fallback'}

_rest_guard = threading.Lock()
_rest_book = None
_rest_home = None


def rests() -> RestBook:
    """The one rest book of this process, kept in the state folder."""
    global _rest_book, _rest_home
    home = str(cfgmod.STATE_DIR)
    with _rest_guard:
        if _rest_book is None or _rest_home != home:
            _rest_book, _rest_home = RestBook(home), home
        found = _rest_book
    found.load()
    return found


def book(m, provider: str = '', field: str = '') -> Ledger:
    """A ledger over `m`. Name a card and its old key field when the card's keys matter."""
    fields = {provider: field} if provider and field else {}
    return Ledger(m, rests(), fields, pick=localefmt.chu)


def level(value) -> str:
    """`value` when it is a thinking level Naota knows, else the default level."""
    return value if isinstance(value, str) and value in LEVELS else DEFAULT_LEVEL


# ---- order and cards ----


def cards(m, signed_in=None) -> list:
    return book(m).order(signed_in)


def saved_cards(m) -> list:
    """The order as saved; [] on settings that never stored one."""
    listed = (m or {}).get('order') if isinstance(m, dict) else None
    return book(m).order() if isinstance(listed, list) and listed else []


def head(m) -> str:
    return book(m).primary()


def card(m, provider: str) -> dict:
    """{'model', 'reasoning'} of one card."""
    return book(m).profile(provider)


def set_card(m, provider: str, model=None, reasoning=None) -> None:
    book(m).set_profile(provider, model=None if model is None else str(model or ''),
                        reasoning=reasoning)


def reorder(m, wanted) -> None:
    book(m).save_order(list(wanted or []))


def lift(m, provider: str, model=None) -> None:
    """Put a card on top, optionally on a new model."""
    book(m).promote(provider, None if model is None else str(model or ''))


def join(m, provider: str) -> None:
    book(m).connect(provider)


def leave(m, provider: str) -> None:
    book(m).remove(provider)


# ---- keys of a card ----


def _row(account) -> dict:
    return {'id': account.id, 'label': account.label, 'enabled': account.enabled,
            'key': account.key}


def _listed(m, provider: str) -> set:
    """Ids in the card's saved list; empty while the card only has its old single key."""
    lists = m.get('accounts') if isinstance(m, dict) else None
    rows = lists.get(provider) if isinstance(lists, dict) else None
    return {row.get('id') for row in rows if isinstance(row, dict)} if isinstance(rows, list) else set()


def keys(m, provider: str, field: str = '') -> list:
    """A card's accounts, top first, as dicts with id, label, enabled and key.

    The old single key, shown as the first account while no list was saved, is named "Key 1"."""
    saved = _listed(m, provider)
    rows = [_row(account) for account in book(m, provider, field).accounts(provider)]
    for row in rows:
        if field and not row['label'] and row['id'] not in saved:
            row['label'] = OLD_KEY_NAME
    return rows


def save_keys(m, provider: str, rows, field: str = '') -> None:
    book(m, provider, field).save_accounts(provider, list(rows or []))


def ready_keys(m, provider: str, field: str = '') -> list:
    """Accounts that can take a call now: on, holding a key if the card needs one, not resting."""
    free = {account.id for account in book(m, provider, field).accounts(provider)
            if account.enabled and (account.key or not field) and not account.rest_until}
    return [row for row in keys(m, provider, field) if row['id'] in free]


def key_in_turn(m, provider: str, field: str = ''):
    found = book(m, provider, field).current_account(provider)
    if not found:
        return None
    return next((row for row in keys(m, provider, field) if row['id'] == found.id), _row(found))


def rest_holder(m, provider: str, key: str, field: str = '', *, seconds=None) -> None:
    """Rest the account of `provider` that holds `key`."""
    book(m, provider, field).rest_key(key, provider, seconds=seconds)


def new_id() -> str:
    return 'acc_' + secrets.token_hex(5)


# ---- rests ----


def rest(provider: str, account, *, seconds=None, until=None, stated: bool = False) -> None:
    """Rest one account. `stated` only when the provider itself gave the time."""
    rests().rest(provider, account or None, seconds=seconds or None, until=until or None,
                 stated=stated)


def wake(provider: str, account) -> None:
    rests().clear(provider, account or None)


def resting(provider: str, account, now=None) -> float:
    """Epoch second the account may be tried again; 0.0 when it is free (at `now`, if given)."""
    ends = rests().until(provider, account or None)
    if now is not None and ends <= now:
        return 0.0
    return ends


# ---- background work ----


def picks(m, provider: str) -> dict:
    """What Naota picked for a card's background work (`auto_background`), as stored."""
    table = (m or {}).get('auto_background') if isinstance(m, dict) else None
    found = table.get(provider) if isinstance(table, dict) else None
    return found if isinstance(found, dict) else {}


def background(m, kind: str = 'mid') -> dict:
    """{'provider', 'model', 'reasoning', 'auto'} of the background model."""
    return book(m).background(kind if kind in ('light', 'mid') else 'mid')


def automatic(m) -> bool:
    return book(m).background('mid')['auto']


def chain(m, signed_in=None, first=None, once=()) -> list:
    """What a background job tries, in order; each step names its place as `step`."""
    ledger = book(m)
    start = first or ledger.background('mid')
    plan = ledger.background_plan('mid', agent_model=start, plan_providers=once or (),
                                  signed_in=signed_in)
    return [{'provider': item['provider'], 'model': item['model'],
             'reasoning': item['reasoning'], 'step': _STEP_OF_ROLE[item['role']]}
            for item in plan]


# ---- pins ----


def chat_pin(m, chat_key) -> dict:
    """{'provider', 'model'} pinned on one Telegram chat, {} while it follows the top card."""
    found = book(m).chat_model(str(chat_key or ''))
    return {'provider': found['provider'], 'model': found['model']} if found['pinned'] else {}


def pin_chat(m, chat_key, provider: str, model: str = '') -> None:
    book(m).pin_chat(str(chat_key or ''), provider or '', model or '')


def _who(brain, slug) -> tuple:
    return str(brain or '').strip(), str(slug or '').strip()


def agent_slot(brain, slug) -> str:
    """Name of one assistant's record in `agent_chats`."""
    return '|'.join(_who(brain, slug))


def agent_pin(m, brain, slug) -> dict:
    found = book(m).agent_model(*_who(brain, slug))
    return {'provider': found['provider'], 'model': found['model']} if found['pinned'] else {}


def agent_level(m, brain, slug) -> str:
    found = book(m).agent_model(*_who(brain, slug))
    return found['reasoning'] if found['reasoning_pinned'] else ''


def pin_agent(m, brain, slug, provider: str, model: str = '') -> None:
    book(m).pin_agent_model(*_who(brain, slug), str(provider or ''), str(model or ''))


def pin_agent_level(m, brain, slug, wanted) -> None:
    book(m).pin_agent_reasoning(*_who(brain, slug), str(wanted or '').strip())


# ---- one-time moves of old settings ----


def moved(m) -> bool:
    """Whether these settings already went through `move_old`."""
    mark = (m or {}).get('routing_version') if isinstance(m, dict) else None
    return isinstance(mark, int) and not isinstance(mark, bool) and mark >= 1


def move_old(m, *, signed_in, defaults, key_fields, known_chats=()) -> bool:
    """Bring settings from before the usage order to today's book. True when `m` changed."""
    fields = dict(key_fields or {})
    unlisted = [provider for provider in fields if not _listed(m, provider)]
    ledger = Ledger(m, rests(), fields, pick=localefmt.chu)
    changed = ledger.upgrade_routing(signed_in=list(signed_in or []), defaults=defaults or {},
                                     known_chats=list(known_chats or []))
    lists = m.get('accounts') if changed and isinstance(m, dict) else None
    for provider in unlisted if isinstance(lists, dict) else ():
        rows = lists.get(provider)
        # The old key just became the card's first account: it keeps the name it always showed.
        if isinstance(rows, list) and rows and isinstance(rows[0], dict) and not rows[0].get('label'):
            rows[0]['label'] = OLD_KEY_NAME
    return changed


def raise_old_levels(m) -> bool:
    """Lift, once, the "off" an old default left behind. True when `m` changed."""
    return book(m).upgrade_reasoning()
