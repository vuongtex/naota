"""A log of customer conversations for each bot, and from it the questions the bot got stuck on.

The stuck questions are what this module is really for. Ordinary logging is a bonus; a question
the bot could not answer tells the owner, in the customer's own words, exactly which document the
brain still lacks, so nobody has to guess what to write next.

Reasons for a JSONL file of its own rather than the shared session store:

- The session store (channel `bot:<slug>`) already holds every message, and a second copy would be
  waste. It cannot hold the facts known only during a turn, such as whether documents were found
  or whether the chat was handed to a person, and widening a shared table for one feature lets it
  sprawl.
- This file is cut back to a fixed number of lines. Data that ages out by design does not belong
  beside data people expect to keep.

Each turn is one appended line, so a corrupt line harms nothing else and readers simply skip it.
"""

from __future__ import annotations

import contextlib
import json
import re
import sys
import threading
import time
import unicodedata
from pathlib import Path

from config import STATE_DIR

THU_MUC = STATE_DIR / 'chatbot-logs'

_MAX_LINES = 2_000  # once a bot's file holds more lines than this it gets trimmed
_KEEP_AFTER_TRIM = 1_500  # trimming drops straight to this many, so it does not run every turn
_MAX_TEXT = 2_000  # cap on a stored question or answer
_SIZE_GATE = 200_000  # bytes; a smaller file cannot hold more than _MAX_LINES lines

_append_guard = threading.Lock()

# Per stored text field: (record key, character cap or None, value when missing).
# `loi`: the technical reason a turn broke (engine error, quota, missing setup). Customers only
#   get a generic apology, so this is where the owner finds out why the bot fell silent.
# `muc_quyen`: the permission level the turn actually used. The owner may lower the setting after
#   an incident, and "what did the bot do that day" must show the level of that day.
# `canh_bao`: the turn answered fine but short of the setup the owner chose. Unlike `loi` it does
#   not count towards the stuck tally or page the person on duty.
# `bo_qua`: a short code when the bot decided to stay silent (dropped by Auto-judge, or the Agent
#   wrote [IM_LANG]). Such rows are not answered turns and stay out of the `tom_tat` rate.
_TEXT_FIELDS = (
    ('chat_id', None, ''),
    ('chat_type', None, ''),
    ('user_name', 80, ''),
    ('hoi', _MAX_TEXT, ''),
    ('dap', _MAX_TEXT, ''),
    ('loi', 500, ''),
)
_TAIL_TEXT_FIELDS = (
    ('muc_quyen', 20, 'suggest'),
    ('canh_bao', 500, ''),
    ('bo_qua', 40, ''),
)


def _path(bot_id: str) -> Path:
    name = re.sub(r'[^A-Za-z0-9_-]', '', str(bot_id or ''))[:64] or 'khong-ten'
    return THU_MUC / f'{name}.jsonl'


def _clip(value, cap, missing) -> str:
    text = str(value or missing)
    return text[:cap] if cap is not None else text


def _record(rec: dict, now: float) -> dict:
    """The line written for one turn; key order is the order fields appear in the file."""
    entry: dict = {'ts': now}
    for key, cap, missing in _TEXT_FIELDS:
        entry[key] = _clip(rec.get(key), cap, missing)
    entry['co_tai_lieu'] = bool(rec.get('co_tai_lieu'))
    entry['nguon'] = [str(src)[:200] for src in rec.get('nguon') or []][:8]
    entry['chuyen_nguoi'] = bool(rec.get('chuyen_nguoi'))
    entry['bi'] = bool(rec.get('bi'))
    for key, cap, missing in _TAIL_TEXT_FIELDS:
        entry[key] = _clip(rec.get(key), cap, missing)
    return entry


def ghi(bot_id: str, rec: dict) -> None:
    """Log one turn. Nothing raises from here: losing a statistic is fine, delaying the reply a
    customer is waiting for is not."""
    try:
        payload = json.dumps(_record(rec, time.time()), ensure_ascii=False) + '\n'
        log_file = _path(bot_id)
        with _append_guard:
            log_file.parent.mkdir(parents=True, exist_ok=True)
            with log_file.open('a', encoding='utf-8') as out:
                out.write(payload)
            _trim(log_file)
    except Exception as exc:
        print(f'[chatbot log] {exc}', file=sys.stderr)


def _trim(log_file: Path) -> None:
    """Cut the oldest lines from an overlong file; the caller already holds _append_guard."""
    try:
        # Checking the size first avoids reading the file on every single turn.
        big = log_file.stat().st_size >= _SIZE_GATE
        rows = log_file.read_text(encoding='utf-8', errors='replace').splitlines() if big else []
        if len(rows) > _MAX_LINES:
            staging = log_file.with_suffix('.jsonl.tmp')
            staging.write_text('\n'.join(rows[-_KEEP_AFTER_TRIM:]) + '\n', encoding='utf-8')
            staging.replace(log_file)
    except Exception as exc:
        print(f'[chatbot log cắt] {exc}', file=sys.stderr)


def _nap(bot_id: str) -> list[dict]:
    """All turns logged for the bot in write order; a line that is not valid JSON is skipped."""
    content = ''
    try:
        content = _path(bot_id).read_text(encoding='utf-8', errors='replace')
    except Exception as exc:
        if not isinstance(exc, FileNotFoundError):
            print(f'[chatbot log đọc] {exc}', file=sys.stderr)
    turns = []
    for row in filter(str.strip, content.splitlines()):
        # A single bad line should cost only itself, never the rest of the log.
        with contextlib.suppress(Exception):
            turns.append(json.loads(row.strip()))
    return turns


def _bounded(value, default: int, top: int) -> int:
    return max(1, min(int(value or default), top))


def doc(bot_id: str, limit: int = 50) -> list[dict]:
    """Most recent turns, newest at the front."""
    return _nap(bot_id)[::-1][: _bounded(limit, 50, 500)]


def _fold(text: str) -> str:
    """Grouping key for a question with accents, case and punctuation stripped, so that
    "Giá bao nhiêu?" and "gia bao nhieu" count as the same question asked twice."""
    lowered = unicodedata.normalize('NFD', str(text or '').lower())
    plain = ''.join(ch for ch in lowered if unicodedata.category(ch) != 'Mn').replace('đ', 'd')
    return re.sub(r'[^a-z0-9]+', ' ', plain).strip()


def _gap_key(turn: dict) -> str:
    """Grouping key when the turn shows a missing document, '' otherwise.

    A turn that BROKE is also marked bi=True, yet it points at a fault in the bot, not at a gap
    in the documents. Counting it here would fill the "write these docs" list with technical
    errors and send the owner after the wrong fix; such turns live on the Conversations tab."""
    if turn.get('bi') and not turn.get('loi'):
        return _fold(turn.get('hoi'))
    return ''


def lo_hong(bot_id: str, limit: int = 30) -> list[dict]:
    """Unanswered questions grouped together, the most frequently asked at the top.

    Frequency beats recency here: the first document to write is the one the most customers
    need, not the one somebody asked about a minute ago."""
    by_key: dict[str, dict] = {}
    for turn in _nap(bot_id):
        key = _gap_key(turn)
        if key:
            entry = by_key.setdefault(
                key, {'hoi': turn.get('hoi') or '', 'lan': 0, 'lan_cuoi': 0.0, 'chuyen_nguoi': 0}
            )
            entry['lan'] += 1
            when = turn.get('ts') or 0
            # Ties go to the later line (it was written later, and its wording is usually the
            # most fully accented). The Windows clock ticks about every 15 ms, so neighbouring
            # turns share timestamps often enough that a strict `>` would keep the older text.
            if when >= entry['lan_cuoi']:
                entry['lan_cuoi'] = when
                entry['hoi'] = turn.get('hoi') or entry['hoi']
            entry['chuyen_nguoi'] += 1 if turn.get('chuyen_nguoi') else 0
    order = sorted(by_key.values(), key=lambda g: (-g['lan'], -g['lan_cuoi']))
    return order[: _bounded(limit, 30, 200)]


def tom_tat(bot_id: str) -> dict:
    """Headline numbers for the bot card. It reads the full file; avoid calling it in a loop."""
    turns = _nap(bot_id)
    # Rows the bot chose to skip (`bo_qua`) are tallied separately from luot, bi and the rate.
    replied = [t for t in turns if not t.get('bo_qua')]
    stuck = sum(1 for t in replied if t.get('bi'))
    summary = {
        'luot': len(replied),
        'bi': stuck,
        'chuyen_nguoi': sum(1 for t in replied if t.get('chuyen_nguoi')),
        'ty_le_bi': round(stuck * 100.0 / len(replied), 1) if replied else 0.0,
        'lan_cuoi': max((t.get('ts') or 0 for t in turns), default=0.0),
        'bo_qua': len(turns) - len(replied),
    }
    return summary


def xoa(bot_id: str) -> None:
    """Remove the log of a bot being deleted; with the bot gone nobody can open it anyway."""
    try:
        _path(bot_id).unlink(missing_ok=True)
    except Exception as exc:
        print(f'[chatbot log xoá] {exc}', file=sys.stderr)


def forget_chat(bot_id: str, chat_id: str) -> int:
    """Drop every logged turn of one chat (the owner erased that customer); returns how many went.
    The log is capped in size, so rewriting it is cheap."""
    wanted = str(chat_id or '')
    if not wanted:
        return 0
    try:
        with _append_guard:
            log_file = _path(bot_id)
            if not log_file.exists():
                return 0
            rows = log_file.read_text(encoding='utf-8', errors='replace').splitlines()
            kept = []
            for row in rows:
                try:
                    same = str(json.loads(row).get('chat_id') or '') == wanted
                except Exception:  # noqa: BLE001 - an unreadable line is kept as it was
                    same = False
                if not same:
                    kept.append(row)
            if len(kept) == len(rows):
                return 0
            staging = log_file.with_suffix('.jsonl.tmp')
            staging.write_text('\n'.join(kept) + ('\n' if kept else ''), encoding='utf-8')
            staging.replace(log_file)
            return len(rows) - len(kept)
    except Exception as exc:
        print(f'[chatbot log forget] {exc}', file=sys.stderr)
        return 0


def _last_value(bot_id: str, key: str) -> str:
    turns = _nap(bot_id)
    return str(turns[-1].get(key) or '') if turns else ''


def loi_gan_nhat(bot_id: str) -> str:
    """Why the newest turn broke, or '' if it went through.

    Used by the bot card on the Chatbot page. The poller can report "running" while every reply
    fails because the model is unreachable, which once left a green dot on a bot that sent
    customers nothing but apologies. Only the newest turn is read, so a fix clears it at once."""
    return _last_value(bot_id, 'loi')


def canh_bao_gan_nhat(bot_id: str) -> str:
    """Set when the newest turn answered but below the level the owner chose; '' otherwise.

    Kept apart from `loi_gan_nhat` since the remedies differ. `loi` means the bot failed (change
    engine, reload a token); this means it replied correctly with fewer permissions (change engine,
    connect a source, or lower the level so no one is misled). Merging them would name the wrong
    problem and point the owner at the wrong fix."""
    return _last_value(bot_id, 'canh_bao')
