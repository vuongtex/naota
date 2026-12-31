"""A customer bot's reply that never reached the customer says so in the inbox.

A reply is filed in the inbox before the channel sends it, so a message the platform refused used to
look exactly like one the customer had read. While a bot answers one chat (`turn`, opened by
bot_gateway) the channel reports each piece it hands over (`note`), and the end of the turn writes
the outcome on that inbox message as `metadata.delivery`:

- `failed`: the platform refused all of it;
- `partial`: part of it arrived;
- `unknown`: the connection broke while sending, so nobody can tell. It is not sent again.

A delivered reply gets nothing. The chat goes back to "needs a reply", since the customer still has
no answer, and the owner's bell rings at most once per bot every BELL_GAP_S with the number of
replies that failed. A person who blocked the Page or the bot is only marked: nobody can answer them.

Reports count only once the reply is filed (`filed`): what a send tool passed to another chat during
the turn is not this reply (send_receipt covers that). Nothing here raises into a turn."""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import sys
import time
from contextvars import ContextVar

import localefmt

BELL_GAP_S = 3 * 3600
BELL_KEY = 'send_fail_bell:'  # conversations.sync_state: {"at", "n"} per bot
_MAX_LATE = 2000  # accepted messages a channel may still report as undelivered later on

_current: ContextVar = ContextVar('naota_bot_delivery', default=None)
_late: dict = {}  # (channel, platform message id) -> (inbox row, bot id, meta)
_ring_tasks: dict = {}
_wired: dict = {}  # notify(text, channel=link)

# The platform's code or wording for "this person blocked or left the account".
_BLOCKED_CODES = {'551', '50007', '43004', '-213'}
_BLOCKED = re.compile(r'blocked by the user|user is deactivated|bot was kicked', re.I)
# The request left this machine and no answer came back.
_UNCLEAR = re.compile(
    r'ReadTimeout|WriteTimeout|ReadError|WriteError|RemoteProtocolError|HTTP 5\d\d|'
    r'timed? ?out', re.I)
_OFFLINE = re.compile(r'ConnectError|ConnectTimeout|PoolTimeout|getaddrinfo', re.I)


class _Turn:
    def __init__(self):
        self.row = 0
        self.bot_id, self.meta = '', {}
        self.sent = self.refused = self.unclear = 0
        self.error, self.blocked = '', False
        self.ids = []


def wire(notify=None) -> None:
    _wired['notify'] = notify


def _log(what: str, exc: Exception) -> None:
    print(f'[bot delivery] {what}: {type(exc).__name__}: {exc}', file=sys.stderr)


def is_blocked(error, code=None) -> bool:
    text = str(error or '')
    codes = {str(code or ''), *re.findall(r'\((-?\d+)\)', text)}
    return bool(codes & _BLOCKED_CODES or _BLOCKED.search(text))


def reason(error, code=None) -> str:
    """The channel's error in words for the owner; channels already explain the codes they know."""
    text = ' '.join(str(error or '').split())
    if _BLOCKED.search(text):
        return localefmt.chu('khách đã chặn hoặc rời khỏi bot', 'the customer blocked or left the bot')
    if _OFFLINE.search(text):
        return localefmt.chu('máy chạy Naota mất mạng lúc gửi', 'the machine running Naota was offline')
    if _UNCLEAR.search(text):
        return localefmt.chu(
            'đường truyền đứt giữa lúc gửi. Bot không tự gửi lại để khỏi trùng',
            'the connection broke while sending. The bot does not send it again, to avoid a duplicate',
        )
    return text[:300] or localefmt.chu('kênh không nói lý do', 'the channel gave no reason')


@contextlib.contextmanager
def turn():
    """One answer of a customer bot. Settles the inbox message when the answer is over."""
    state = _Turn()
    mark = _current.set(state)
    try:
        yield state
    except BaseException as exc:
        if state.row and not state.refused:
            # The channel broke off (or was stopped) while handing the reply over.
            stopped = isinstance(exc, asyncio.CancelledError)
            state.unclear += 1
            state.error = state.error or ('' if stopped else f'{type(exc).__name__}: {exc}')
        raise
    finally:
        _current.reset(mark)
        _settle(state)


def filed(row, bot_id, meta=None) -> None:
    """The reply of the running turn is inbox message `row`; reports count from here on."""
    state = _current.get()
    if state is not None and row:
        state.row, state.bot_id, state.meta = int(row), str(bot_id or ''), dict(meta or {})


def note(ok, error='', code=None, message_id='', channel='') -> None:
    """One piece of the reply (text, picture, file) went out or did not."""
    state = _current.get()
    if state is None or not state.row:
        return
    if ok:
        state.sent += 1
        if message_id and channel:
            _late[(channel, str(message_id))] = (state.row, state.bot_id, state.meta)
            while len(_late) > _MAX_LATE:
                _late.pop(next(iter(_late)))
        return
    text = str(error or '')
    if _UNCLEAR.search(text) and not _OFFLINE.search(text):
        state.unclear += 1
    else:
        state.refused += 1
    state.error = state.error or reason(text, code)
    state.blocked = state.blocked or is_blocked(text, code)


def _settle(state) -> None:
    if not state.row or not (state.refused or state.unclear):
        return
    outcome = 'partial' if state.sent else 'failed' if state.refused else 'unknown'
    undelivered(state.row, state.bot_id, state.meta, outcome, state.error, state.blocked)


def late_failure(channel, message_id, error, code=None) -> None:
    """The platform took a message and reports now that it could not deliver it (WhatsApp)."""
    known = _late.pop((channel, str(message_id or '')), None)
    if known:
        undelivered(*known, 'failed', reason(error, code), is_blocked(error, code))


def undelivered(row, bot_id, meta, outcome, error='', blocked=False) -> None:
    """Mark inbox message `row`, put the chat back under "needs a reply" and tell the owner."""
    try:
        import conversations

        chat = conversations.mark_undelivered(
            row, {'state': outcome, 'error': str(error or '')[:300], 'blocked': bool(blocked)},
            reopen=not blocked)
        if chat and not blocked:
            _count_for_bell(bot_id, meta, chat, error)
    except Exception as exc:  # noqa: BLE001 - the mark must never cost the turn
        _log('mark', exc)


# ---- the bell: one per bot every BELL_GAP_S -----------------------------------------------------
def _bell_state(bot_id: str) -> dict:
    import conversations

    try:
        kept = json.loads(conversations.doc_trang_thai(BELL_KEY + bot_id) or '{}')
        return {'at': float(kept.get('at') or 0), 'n': int(kept.get('n') or 0)}
    except (ValueError, TypeError, AttributeError):
        return {'at': 0.0, 'n': 0}


def _keep_bell(bot_id: str, at: float, n: int) -> None:
    import conversations

    conversations.ghi_trang_thai(BELL_KEY + bot_id, json.dumps({'at': at, 'n': n}))


def _count_for_bell(bot_id: str, meta: dict, chat: int, error: str) -> None:
    kept, now = _bell_state(bot_id), time.time()
    count = kept['n'] + 1
    left = kept['at'] + BELL_GAP_S - now
    if 0 < left <= BELL_GAP_S:
        _keep_bell(bot_id, kept['at'], count)
        _ring_later(bot_id, chat, error, left)
        return
    _ring(bot_id, chat, error, count)


def _ring_later(bot_id: str, chat: int, error: str, delay: float) -> None:
    running = _ring_tasks.get(bot_id)
    if running is not None and not running.done():
        return
    with contextlib.suppress(RuntimeError):  # no loop: the next failure carries the count
        loop = asyncio.get_running_loop()
        _ring_tasks[bot_id] = loop.create_task(_wait_and_ring(bot_id, chat, error, delay))


async def _wait_and_ring(bot_id: str, chat: int, error: str, delay: float) -> None:
    await asyncio.sleep(delay)
    _ring_tasks.pop(bot_id, None)
    count = _bell_state(bot_id)['n']
    if count:
        _ring(bot_id, chat, error, count)


def _ring(bot_id: str, chat: int, error: str, count: int) -> None:
    _keep_bell(bot_id, time.time(), 0)
    notify = _wired.get('notify')
    if notify is None:
        return
    import chatbot_store

    bot = chatbot_store.get_bot(bot_id) or {}
    name = str(bot.get('name') or bot_id)
    many = 's' if count > 1 else ''
    text = localefmt.chu(
        f'Bot {name}: {count} câu trả lời chưa tới khách\n\nLý do: {error}\n\n'
        'Mở trang Chatbot, thẻ Hòm thư bot để trả lời tay.',
        f'Bot {name}: {count} repl{"ies" if many else "y"} did not reach the customer\n\n'
        f'Reason: {error}\n\nOpen the Chatbot page, Bot inbox tab, to reply by hand.',
    )
    try:
        outcome = notify(text, channel=f'chatbot-chat:{chat}')
        if asyncio.iscoroutine(outcome):
            asyncio.ensure_future(outcome)
    except Exception as exc:  # noqa: BLE001
        _log('bell', exc)
