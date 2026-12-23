"""Limits on advertising messages Naota sends to customers on its own (Decree 91/2020 on spam).

The decree (articles 11, 13 and 15) allows an advertising message only between 7:00 and 22:00, at
most 3 per recipient per day, each starting with "[QC]". Naota reaches customers on its own through
the `inbox_reply` tool, called by loops, reminders, Kanban jobs and the owner's chat (one message to
many people is a bulk send). This module is the gate in front of that path:

  * A REPLY is never held: when the customer wrote last and within `REPLY_WINDOW_S`, Naota is
    answering them, not advertising, so nothing here applies.
  * Otherwise a message is ADVERTISING when the caller marks it so (`promotional=true`), or, when the
    caller says nothing, when it comes from background work (no live chat turn, or a Kanban job) or is
    a bulk send (the same text to `BULK_RECIPIENTS` or more chats within `BULK_WINDOW_S`). A caller
    that knows a message is a service note (an order update) passes `promotional=false`.
  * An advertising message gets the "[QC] " prefix. Outside 7:00 to 22:00 on the machine's configured
    clock (Settings timezone), or past the daily cap for that recipient, it is NOT dropped: it waits in
    a queue and goes out at 7:00 the next morning (`flush_due`, called from the background heartbeat).

State lives in `STATE_DIR/promo_gate.json`: what went to whom today, recent texts for the bulk check,
and the waiting queue. It holds conversation ids and message texts only, the same texts the inbox keeps.
"""

from __future__ import annotations

import hashlib
import json
import os
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Optional

OPEN_HOUR = 7
CLOSE_HOUR = 22  # sends are allowed while 7 <= hour < 22
DAILY_CAP = 3
PREFIX = '[QC] '
REPLY_WINDOW_S = 24 * 3600
BULK_RECIPIENTS = 3
BULK_WINDOW_S = 3600
QUEUE_LIMIT = 2000  # a runaway loop cannot grow the file without end
MAX_TRIES = 3

_lock = threading.Lock()


def _path() -> Path:
    import config

    return Path(config.STATE_DIR) / 'promo_gate.json'


def _empty() -> dict:
    return {'sent': {}, 'bulk': {}, 'queue': []}


def _read() -> dict:
    try:
        data = json.loads(_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return _empty()
    if not isinstance(data, dict):
        return _empty()
    for key, empty in _empty().items():
        if not isinstance(data.get(key), type(empty)):
            data[key] = empty
    return data


def _write(data: dict) -> None:
    target = _path()
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.with_suffix('.json.tmp')
    staging.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
    os.replace(staging, target)


def _zone():
    import localefmt

    return localefmt.tz()


def local(moment: float) -> datetime:
    return datetime.fromtimestamp(float(moment), tz=_zone())


def in_window(moment: float) -> bool:
    return OPEN_HOUR <= local(moment).hour < CLOSE_HOUR


def next_open(moment: float) -> float:
    """The next 7:00 on the configured clock: today's when it is still before 7, else tomorrow's."""
    here = local(moment)
    opening = here.replace(hour=OPEN_HOUR, minute=0, second=0, microsecond=0)
    if here >= opening:
        opening = opening + timedelta(days=1)
    return opening.timestamp()


def _day(moment: float) -> str:
    return local(moment).strftime('%Y-%m-%d')


def is_reply(conv: Optional[dict], now: Optional[float] = None) -> bool:
    """The customer wrote last, recently: Naota is answering, never advertising."""
    row = conv or {}
    moment = time.time() if now is None else float(now)
    if str(row.get('last_sender_type') or '') != 'customer':
        return False
    try:
        return moment - float(row.get('last_message_at') or 0) <= REPLY_WINDOW_S
    except (TypeError, ValueError):
        return False


def from_background(turn: Optional[dict]) -> bool:
    """No live chat turn behind the call (a loop or reminder) or a Kanban job: work Naota started itself."""
    if not turn:
        return True
    return bool(str(turn.get('job') or '').strip())


def _text_key(text: str) -> str:
    folded = ' '.join(str(text or '').lower().split())
    return hashlib.sha1(folded.encode('utf-8')).hexdigest()[:20]


def _bulk_peers(data: dict, text: str, conv_id: int, now: float) -> set:
    rows = data['bulk'].get(_text_key(text)) or []
    return {int(cid) for cid, at in rows if now - float(at) < BULK_WINDOW_S and int(cid) != conv_id}


def sent_today(conv_id: int, now: Optional[float] = None) -> int:
    moment = time.time() if now is None else float(now)
    with _lock:
        stamps = _read()['sent'].get(str(int(conv_id))) or []
    today = _day(moment)
    return sum(1 for at in stamps if _day(at) == today)


def with_prefix(text: str) -> str:
    body = str(text or '').strip()
    if body.upper().startswith('[QC]'):
        return body
    return (PREFIX + body).strip()


def _as_flag(value: Any) -> Optional[bool]:
    if value is None or value == '':
        return None
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ('1', 'true', 'yes', 'on')


def decide(
    conv: dict,
    text: str,
    promotional: Any = None,
    turn: Optional[dict] = None,
    now: Optional[float] = None,
) -> dict:
    """What to do with one message Naota is about to send into chat `conv`:

        {'action': 'send', 'text': ..., 'promotional': bool}
        {'action': 'defer', 'text': ..., 'promotional': True, 'due': ts, 'reason': 'hours' | 'daily_cap'}

    `promotional`: the caller's mark (True, False or None for "not said")."""
    moment = time.time() if now is None else float(now)
    body = str(text or '')
    if is_reply(conv, moment):
        return {'action': 'send', 'text': body, 'promotional': False, 'reply': True}
    marked = _as_flag(promotional)
    conv_id = int((conv or {}).get('id') or 0)
    if marked is None:
        with _lock:
            peers = _bulk_peers(_read(), body, conv_id, moment) if body.strip() else set()
        marked = from_background(turn) or len(peers) + 1 >= BULK_RECIPIENTS
    if not marked:
        return {'action': 'send', 'text': body, 'promotional': False}
    shown = with_prefix(body)
    if not in_window(moment):
        return {
            'action': 'defer',
            'text': shown,
            'promotional': True,
            'due': next_open(moment),
            'reason': 'hours',
        }
    if sent_today(conv_id, moment) >= DAILY_CAP:
        return {
            'action': 'defer',
            'text': shown,
            'promotional': True,
            'due': next_open(moment),
            'reason': 'daily_cap',
        }
    return {'action': 'send', 'text': shown, 'promotional': True}


def note_sent(conv_id: int, text: str, promotional: bool, now: Optional[float] = None) -> None:
    """Record one message that went out: the bulk check sees every send, the daily cap only ads."""
    moment = time.time() if now is None else float(now)
    key = str(int(conv_id))
    try:
        with _lock:
            data = _read()
            if str(text or '').strip():
                bucket = [
                    row
                    for row in data['bulk'].get(_text_key(text)) or []
                    if moment - float(row[1]) < BULK_WINDOW_S
                ]
                bucket.append([int(conv_id), moment])
                data['bulk'][_text_key(text)] = bucket[-200:]
            data['bulk'] = {
                k: v for k, v in data['bulk'].items() if v and moment - float(v[-1][1]) < BULK_WINDOW_S
            }
            if promotional:
                today = _day(moment)
                stamps = [at for at in data['sent'].get(key) or [] if _day(at) == today]
                stamps.append(moment)
                data['sent'][key] = stamps
            data['sent'] = {
                k: v for k, v in data['sent'].items() if v and moment - float(v[-1]) < 2 * 86400
            }
            _write(data)
    except OSError:
        pass


# ---- the waiting queue ----


def enqueue(conv_id: int, text: str, due: float, files: Optional[list] = None, reason: str = '') -> dict:
    item = {
        'id': uuid.uuid4().hex[:12],
        'conversation_id': int(conv_id),
        'text': str(text or ''),
        'files': [str(path) for path in files or []],
        'due': float(due),
        'reason': str(reason or ''),
        'created': time.time(),
        'tries': 0,
    }
    with _lock:
        data = _read()
        if len(data['queue']) >= QUEUE_LIMIT:
            raise OverflowError('queue full')
        data['queue'].append(item)
        _write(data)
    return item


def queued(conv_id: Optional[int] = None) -> list:
    with _lock:
        rows = list(_read()['queue'])
    if conv_id is None:
        return rows
    return [row for row in rows if int(row.get('conversation_id') or 0) == int(conv_id)]


def forget_chat(conv_id: int) -> int:
    """Drop everything kept for one chat (the customer was erased): waiting messages and counts."""
    key = str(int(conv_id))
    with _lock:
        data = _read()
        before = len(data['queue'])
        data['queue'] = [row for row in data['queue'] if str(row.get('conversation_id')) != key]
        data['sent'].pop(key, None)
        try:
            _write(data)
        except OSError:
            pass
        return before - len(data['queue'])


def _due_ids(now: float, limit: int) -> list:
    with _lock:
        rows = _read()['queue']
    return [row['id'] for row in rows if float(row.get('due') or 0) <= now][:limit]


def _take(item_id: str) -> Optional[dict]:
    """Take ONE message out of the queue, right before it is sent. The others stay on disk, so a server
    that stops half-way loses none of them, and the one leaving is not sent a second time."""
    with _lock:
        data = _read()
        item = next((row for row in data['queue'] if row.get('id') == item_id), None)
        if item is not None:
            data['queue'] = [row for row in data['queue'] if row.get('id') != item_id]
            _write(data)
    return item


def _put_back(item: dict) -> None:
    with _lock:
        data = _read()
        data['queue'].append(item)
        _write(data)


async def flush_due(send, now: Optional[float] = None, limit: int = 50) -> dict:
    """Send waiting messages whose time came. `send(item) -> awaitable (ok, error)` does the real
    delivery (the inbox's own send path). Each item goes through the gate again: still outside the
    hours or over the cap moves it to the next 7:00, a failure is retried a few times then dropped
    with a log line. Returns counts."""
    import conversations

    moment = time.time() if now is None else float(now)
    if not in_window(moment):
        return {'sent': 0, 'later': 0, 'dropped': 0}
    report = {'sent': 0, 'later': 0, 'dropped': 0}
    for item_id in _due_ids(moment, limit):
        item = _take(item_id)
        if item is None:
            continue  # dropped meanwhile (the customer was erased)
        conv = conversations.chi_tiet(int(item['conversation_id']))
        if not conv:
            report['dropped'] += 1
            continue
        if sent_today(conv['id'], moment) >= DAILY_CAP:
            item['due'] = next_open(moment)
            _put_back(item)
            report['later'] += 1
            continue
        try:
            ok, error = await send(item)
        except Exception as exc:  # noqa: BLE001 - one bad item must not stop the rest
            ok, error = False, f'{type(exc).__name__}: {exc}'
        if ok:
            note_sent(conv['id'], item.get('text') or '', True, moment)
            report['sent'] += 1
            continue
        item['tries'] = int(item.get('tries') or 0) + 1
        if item['tries'] >= MAX_TRIES:
            print(f'[promo gate] dropped a waiting message after {MAX_TRIES} tries: {error}')
            report['dropped'] += 1
        else:
            item['due'] = moment + 600
            _put_back(item)
            report['later'] += 1
    return report
