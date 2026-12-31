"""Customer chats and bot logs for the owner's scripts (files in <brain>/Naota/scripts).

While a script job runs, Naota hands it two environment variables, NAOTA_INBOX_URL and
NAOTA_INBOX_KEY. A GET with `Authorization: Bearer <key>` answers, by `op`:

  chats     the inbox list (q, status=need_reply|unread|human, limit, offset)
  messages  one chat (id, limit, before)
  bots      the chatbots
  bot_log   the turns one bot logged (bot, limit)

A key names the brain its script belongs to and stops working when the script ends. `brain=` asks for
another brain (its folder name, or `*` for every brain). That is refused unless the owner ticked the box
for this brain in the Channels tab, and the box is looked up on every call, so unticking closes it at
once. There is nothing here to write or send with.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from typing import Callable, Optional

from fastapi import APIRouter, Form, Query, Request
from fastapi.responses import JSONResponse

import brain_ident
import channel_accounts
import chatbot_log
import chatbot_store
import config
import conversations
import localefmt

PATH = '/script-inbox'
SETTING = 'inbox_read_others'
PAGE_MAX = 200
STATUSES = ('need_reply', 'unread', 'human')

router = APIRouter()
_runs: dict[str, str] = {}  # key -> root of the brain whose script holds it
_wired: dict[str, Callable] = {}


# ---- the key of one run ----


def open_run(brain_root) -> dict[str, str]:
    """The two variables for a script that is about to start. Give them back to `close_run`."""
    key = secrets.token_urlsafe(32)
    _runs[key] = str(brain_root)
    port = (os.getenv('NAOTA_PORT') or '').strip()
    address = f'http://127.0.0.1:{port if port.isdigit() else 7777}{PATH}'
    return {'NAOTA_INBOX_URL': address, 'NAOTA_INBOX_KEY': key}


def close_run(variables: dict) -> None:
    _runs.pop(variables.get('NAOTA_INBOX_KEY', ''), None)


# ---- the owner's box ----


def may_read_others(brain) -> bool:
    listed = config.read_settings().get(SETTING)
    here = brain_ident.canonical(brain)
    return bool(here) and isinstance(listed, list) and here in listed


def set_read_others(brain, on: bool) -> bool:
    here = brain_ident.canonical(brain)
    if not here:
        return False
    listed = config.read_settings().get(SETTING)
    kept = [entry for entry in listed if entry != here] if isinstance(listed, list) else []
    config.update_settings({SETTING: kept + [here] if on else kept})
    return True


# ---- reading ----


class Refused(Exception):
    def __init__(self, status: int, vi: str, en: str):
        super().__init__(localefmt.chu(vi, en))
        self.status = status


class _Scope:
    """What one call may see: this brain, one other brain, or all of them."""

    def __init__(self, home: str, wanted: str):
        wanted = (wanted or '').strip()
        self.brain = home
        self.everything = wanted == '*'
        self.other = False
        if wanted and not self.everything:
            beside = brain_ident.default_dir().parent / Path(wanted).name
            named = wanted if wanted == brain_ident.DEFAULT_ALIAS else str(beside)
            self.other = not brain_ident.same_brain(named, home)
            self.brain = named if self.other else home
        if (self.everything or self.other) and not may_read_others(home):
            raise Refused(
                403,
                'Bộ não này chưa được phép đọc tin khách của bộ não khác. Chủ bật ô đó ở trang Chatbot, thẻ Kênh.',
                'This brain may not read the customer chats of other brains. The owner can tick that box on the '
                'Chatbot page, Channels tab.',
            )

    def accounts(self) -> dict:
        """The account filter for `conversations.danh_sach`. The home brain follows the inbox's own rule: it
        also shows accounts that belong to no brain. Another brain shows only what is its own."""
        if self.everything:
            return {}
        if not self.other:
            return {'exclude_account_ids': channel_accounts.keys_of_other_brains(self.brain) or None}
        owned = [
            f'{entry.get("channel")}:{entry.get("id")}'
            for entry in channel_accounts.list_accounts()
            if brain_ident.same_brain(entry.get('brain'), self.brain)
        ]
        return {'account_ids': owned or ['none']}

    def has_account(self, key: str) -> bool:
        rule = self.accounts()
        if rule.get('account_ids'):
            return key in rule['account_ids']
        return key not in (rule.get('exclude_account_ids') or ())

    def has_bot(self, bot: dict) -> bool:
        owner = bot.get('brain') or ''
        if self.everything or brain_ident.same_brain(owner, self.brain):
            return True
        return not self.other and not owner


def _chat(row: dict) -> dict:
    return {
        'id': row.get('id'),
        'channel': row.get('channel'),
        'account': row.get('account_name') or '',
        'customer': row.get('customer_name') or row.get('title') or '',
        'type': row.get('chat_type'),
        'bot': row.get('bot_id') or '',
        'mode': row.get('mode') or 'ai',
        'unread': int(row.get('unread_count') or 0),
        'last_from': row.get('last_sender_type') or '',
        'last_message': row.get('last_message') or '',
        'last_at': row.get('last_message_at'),
    }


def _message(row: dict) -> dict:
    return {
        'id': row.get('id'),
        'from': row.get('sender_type'),
        'name': row.get('sender_name') or '',
        'text': row.get('text') or '',
        'type': row.get('message_type'),
        'at': row.get('created_at'),
    }


def _bots(scope: _Scope) -> list[dict]:
    return [bot for bot in chatbot_store.list_bots() if scope.has_bot(bot)]


def read(home: str, op: str, ask: dict) -> dict:
    scope = _Scope(home, ask.get('brain') or '')
    limit = max(1, min(int(ask.get('limit') or 50), PAGE_MAX))
    if op == 'chats':
        status = ask.get('status') or ''
        rows = conversations.danh_sach(
            q=ask.get('q') or '',
            status=status if status in STATUSES else '',
            limit=limit,
            offset=max(0, int(ask.get('offset') or 0)),
            **scope.accounts(),
        )
        return {'chats': [_chat(row) for row in rows]}
    if op == 'messages':
        chat = conversations.chi_tiet(int(ask.get('id') or 0))
        if not chat or not scope.has_account(str(chat.get('channel_account_id') or '')):
            raise Refused(404, 'Không có cuộc chat này trong bộ não đang đọc.', 'No such chat in the brain being read.')
        rows = conversations.tin_nhan(chat['id'], limit=limit, before_id=int(ask.get('before') or 0))
        return {'chat': _chat(chat), 'messages': [_message(row) for row in rows]}
    if op == 'bots':
        return {'bots': [{'id': bot.get('id'), 'name': bot.get('name') or ''} for bot in _bots(scope)]}
    if op == 'bot_log':
        wanted = str(ask.get('bot') or '').strip()
        match = next((bot for bot in _bots(scope) if wanted and wanted in (bot.get('id'), bot.get('name'))), None)
        if match is None:
            raise Refused(404, 'Không có bot này trong bộ não đang đọc.', 'No such bot in the brain being read.')
        return {'bot': match['id'], 'turns': chatbot_log.doc(match['id'], limit)}
    raise Refused(400, 'op phải là chats, messages, bots hoặc bot_log.', 'op must be chats, messages, bots or bot_log.')


# ---- routes ----


def _answer(status: int, message: str) -> JSONResponse:
    return JSONResponse({'ok': False, 'error': message}, status_code=status)


@router.get(PATH)
def script_inbox(
    request: Request,
    op: str = 'chats',
    brain: str = '',
    q: str = '',
    status: str = '',
    bot: str = '',
    chat: int = Query(0, alias='id'),
    before: int = 0,
    limit: int = 50,
    offset: int = 0,
):
    """Open without a session (app_guards.py), so it takes only a call made on this machine with a live key."""
    if not _wired['local_request'](request):
        return _answer(403, 'local calls only')
    kind, _, key = (request.headers.get('authorization') or '').partition(' ')
    home: Optional[str] = _runs.get(key.strip()) if kind.lower() == 'bearer' else None
    if not home:
        return _answer(401, 'unknown or ended script run')
    ask = dict(brain=brain, q=q, status=status, bot=bot, id=chat, before=before, limit=limit, offset=offset)
    try:
        return {'ok': True, **read(home, op, ask)}
    except Refused as refusal:
        return _answer(refusal.status, str(refusal))


@router.get(PATH + '/allow')
def allow_state(brain: str = ''):
    return {'ok': True, 'on': may_read_others(brain)}


@router.post(PATH + '/allow')
def allow_set(brain: str = Form(''), on: str = Form('')):
    done = set_read_others(brain, on == '1')
    return {'ok': done, 'on': may_read_others(brain)}


def register(app, local_request: Callable) -> None:
    _wired['local_request'] = local_request
    app.include_router(router)
