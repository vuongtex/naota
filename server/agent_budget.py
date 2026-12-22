"""How many self-started turns each agent may take per day, `agent_daily_calls` (T3 part L).

Background: team-adaptive section 9, contract team-chat-t3-contract section 3, notes in
team-chat-t3-learn.

- An agent gets 6 turns a day unless changed. ONLY the owner may change it (the "Không giới hạn"
  choice, stored as None, included); a team lead cannot, not even with full access.
- There is no second ledger: the count reads the shared turn ledger `agent_calls`, taking the
  agent's rows of the day (machine clock), leaving out `refunded` rows, whose purpose is
  self-started (`proactive`, `scan`, `review`, `reaction_review`), plus proactive judging in a
  PRIVATE chat (`judge_batch` carrying an `agent_key` and a `dm:` context). Batch judging inside a
  team is charged to that team's `judge_daily` instead.
- Who goes first: `reaction_review` > `related_review` > `wait_unblocked` > proactive/scan/review.
  Two turns of each day stay free for the first two kinds: every other kind can use at most
  `cap - (2 - turns those two kinds already used today)`.
- `try_spend` only CHECKS; it records nothing. The caller reserves the ledger right afterwards and
  that row is the real count, so a refunded turn (the model was never reached) frees the slot
  again. When nothing is left the caller keeps the reason `pending` and shows "Chờ hạn mức".
- After midnight a reason that had to wait gets at most ONE turn per day (no catching up all at
  once).
- Learning, feedback and an agent's own instructions can never raise the allowance.
"""

from __future__ import annotations

import time
from contextlib import closing, suppress
from typing import Any, Callable, Optional

# Self-started turns per agent per day: the default, the two kept for the review kinds, the top limit.
DEFAULT_DAILY, RESERVED, MAX_DAILY = 6, 2, 200
PRIORITY = dict(
    reaction_review=0,
    related_review=1,
    wait_unblocked=2,
    **dict.fromkeys(('proactive', 'proactive_judge', 'scan', 'review'), 3),
)
RESERVED_FOR = ('reaction_review', 'related_review')
LEDGER_PURPOSES = ('proactive', 'scan', 'review', 'reaction_review')

_SCHEMA = """
CREATE TABLE IF NOT EXISTS agent_budget(
  agent_key TEXT PRIMARY KEY, daily_calls INTEGER, unlimited INTEGER NOT NULL DEFAULT 0,
  by TEXT NOT NULL DEFAULT '', updated_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS agent_budget_waits(
  agent_key TEXT NOT NULL, reason_ref TEXT NOT NULL, day TEXT NOT NULL, at REAL NOT NULL,
  PRIMARY KEY(agent_key, reason_ref, day));
"""
_UPSERT_CAP = (
    'INSERT INTO agent_budget(agent_key,daily_calls,unlimited,by,updated_at) VALUES(?,?,?,?,?) '
    'ON CONFLICT(agent_key) DO UPDATE SET daily_calls=excluded.daily_calls, '
    'unlimited=excluded.unlimited, by=excluded.by, updated_at=excluded.updated_at'
)
_NO_LIMIT_WORDS = ('unlimited', 'none')
_IN_FLIGHT = "('reserved','running')"
_WAIT_KEEP_S = 7 * 24 * 60 * 60
_READY: set = set()
_STORE: list = [None]

# Ledger rows that count against the allowance: one of the self-started purposes, or proactive
# judging in a private chat.
_SELF_STARTED = ','.join(f"'{name}'" for name in LEDGER_PURPOSES)
_COUNTED = (
    "agent_key=? AND created_at>=? AND status<>'refunded' AND "
    f"(purpose IN ({_SELF_STARTED}) OR (purpose='judge_batch' AND context_ref LIKE 'dm:%'))"
)


def _clock(at: Optional[float]) -> float:
    return time.time() if at is None else float(at)


def wire(store_fn: Optional[Callable[[], Any]]) -> None:
    """Called by `main.py` with the default resonance store (a callable giving a store or None);
    P and J rely on it when they call `try_spend(agent_key, purpose)` without a store."""
    _STORE[0] = store_fn


def _wired_store():
    make = _STORE[0]
    with suppress(Exception):
        if make is not None:
            return make()


def ensure(store, force: bool = False) -> None:
    """Make the two tables, once per store path (or again with `force`)."""
    key = str(getattr(store, 'path', id(store)))
    if force or key not in _READY:
        with closing(store._conn()) as conn:
            conn.executescript(_SCHEMA)
        _READY.add(key)


def _read(store):
    """A connection that closes itself, once the tables exist."""
    ensure(store)
    return closing(store._conn())


def _write(store):
    """A write transaction, once the tables exist."""
    ensure(store)
    return store._Tx(store)


def day_start(at: float) -> float:
    """Local midnight at the start of the day that holds `at`."""
    t = time.localtime(at)
    return time.mktime((t.tm_year, t.tm_mon, t.tm_mday, 0, 0, 0, 0, 0, -1))


def day_tag(at: float) -> str:
    return time.strftime('%Y-%m-%d', time.localtime(at))


def get_cap(store, agent_key: str) -> Optional[int]:
    """The agent's daily cap: a number, or None if the owner picked "Không giới hạn".
    Not set yet: the default 6."""
    with _read(store) as conn:
        row = conn.execute(
            'SELECT daily_calls, unlimited FROM agent_budget WHERE agent_key=?', (str(agent_key),)
        ).fetchone()
    if row is not None and row['unlimited']:
        cap = None
    else:
        calls = None if row is None else row['daily_calls']
        cap = DEFAULT_DAILY if calls is None else int(calls)
    return cap


def _as_cap(value: Any) -> int:
    cap = None
    with suppress(TypeError, ValueError):
        cap = int(value)
    if cap is None:
        raise ValueError('hạn mức phải là số hay Không giới hạn')
    if not 0 <= cap <= MAX_DAILY:
        raise ValueError(f'hạn mức phải trong 0 tới {MAX_DAILY}')
    return cap


def set_cap(
    store, agent_key: str, value: Any, by: str = 'owner', at: Optional[float] = None
) -> Optional[int]:
    """Only the owner sets the daily cap: a number 0..200, or "unlimited"/None for none at all.

    Anybody else gets PermissionError: learning, feedback, a team lead or full access can never
    lift this cap.
    """
    if str(by) != 'owner':
        raise PermissionError('chỉ chủ mới đổi được hạn mức lượt mỗi ngày của trợ lý')
    # An empty string does NOT mean "no limit" (review T3 L P3): a blank box is bad input (400),
    # never a quiet removal of the cap.
    no_limit = value is None or str(value).strip().lower() in _NO_LIMIT_WORDS
    cap = None if no_limit else _as_cap(value)
    with _write(store) as conn:
        conn.execute(_UPSERT_CAP, (str(agent_key), cap, int(no_limit), 'owner', _clock(at)))
    return cap


def _bucket(row, related: set) -> str:
    """The purpose a counted row is filed under; a private judging turn is either a related
    review (its reason is one) or proactive judging."""
    purpose = row['purpose']
    if purpose != 'judge_batch':
        return purpose
    return 'related_review' if row['reason_ref'] in related else 'proactive_judge'


def usage(store, agent_key: str, at: Optional[float] = None) -> dict:
    """Today's allowance: {cap, used, reserved_used, left, by_purpose, day_start}; a `cap` of None
    means unlimited."""
    since = day_start(_clock(at))
    agent = str(agent_key)
    with _read(store) as conn:
        rows = conn.execute(
            f'SELECT purpose, reason_ref FROM agent_calls WHERE {_COUNTED}', (agent, since)
        ).fetchall()
        wake_ids = conn.execute(
            "SELECT id FROM agent_wake_reasons WHERE agent_key=? AND code='related_review'",
            (agent,),
        ).fetchall()
    related = {'wr:' + str(w['id']) for w in wake_ids}
    tally: dict = {}
    for row in rows:
        name = _bucket(row, related)
        tally[name] = tally.get(name, 0) + 1
    cap = get_cap(store, agent)
    return {
        'agent_key': agent,
        'cap': cap,
        'used': len(rows),
        'reserved_used': sum(tally.get(name, 0) for name in RESERVED_FOR),
        'left': None if cap is None else max(0, cap - len(rows)),
        'reserved': RESERVED,
        'by_purpose': tally,
        'day_start': since,
    }


def runs(store, agent_key: str, finished_limit: int = 40) -> list:
    """The agent's self-started turns: exactly the rows `usage` counts (same condition, any day).
    First every turn still going, then the latest `finished_limit` finished ones (by start time,
    the order the tab shows its cards). The assistant's Work tab reads this, so its "did it N times
    today" figure and its list always agree."""
    ensure(store)
    agent = str(agent_key or '')
    if not agent:
        return []
    columns = 'id, purpose, context_ref, reason_ref, status, created_at, settled_at'
    query = 'SELECT {} FROM agent_calls WHERE {} AND status {} {} ORDER BY created_at DESC, id DESC'
    live = query.format(columns, _COUNTED, 'IN', _IN_FLIGHT)
    done = query.format(columns, _COUNTED, 'NOT IN', _IN_FLIGHT) + ' LIMIT ?'
    with closing(store._conn()) as conn:
        found = conn.execute(live, (agent, 0)).fetchall()
        found += conn.execute(done, (agent, 0, max(0, int(finished_limit)))).fetchall()
    return [dict(row) for row in found]


def _already_caught_up(store, agent: str, reason_ref: str, when: float, since: float) -> bool:
    """True if this reason waited on some earlier day AND has had its single turn today."""
    with closing(store._conn()) as conn:
        waited = conn.execute(
            'SELECT 1 FROM agent_budget_waits WHERE agent_key=? AND reason_ref=? AND day<?',
            (agent, reason_ref, day_tag(when)),
        ).fetchone()
        ran = conn.execute(
            "SELECT 1 FROM agent_calls WHERE reason_ref=? AND created_at>=? AND status<>'refunded'",
            (reason_ref, since),
        ).fetchone()
    return bool(waited and ran)


def try_spend(
    agent_key: str,
    purpose: str,
    at: Optional[float] = None,
    *,
    store: Any = None,
    reason_ref: Optional[str] = None,
    units: int = 1,
) -> tuple:
    """Can ONE more self-started turn of `purpose` run today: (True, "") or (False, reason).

    Ask BEFORE reserving the ledger. `reason_ref` (`wr:<id>`): once a reason has had to wait, it
    gets a single turn per day from then on. `units`: how many turns must still be free (a
    reaction review in a private chat needs 2, the review plus judging the new message, review
    T3 L P2-1). With no store wired or reachable the answer is yes (no self-started turn can run
    then anyway; the server-wide cap at the ledger still holds).
    """
    db = _wired_store() if store is None else store
    if db is None:
        return True, ''
    when = _clock(at)
    kind = str(purpose or '')
    if kind not in PRIORITY:
        kind = 'proactive'
    agent = str(agent_key or '')
    if not agent:
        return True, ''
    today = usage(db, agent, when)
    if reason_ref and _already_caught_up(db, agent, str(reason_ref), when, today['day_start']):
        return False, 'backlog_once'
    if today['cap'] is None:
        return True, ''
    held_back = 0 if kind in RESERVED_FOR else max(0, RESERVED - today['reserved_used'])
    also_needed = max(0, int(units or 1) - 1)
    if today['used'] + also_needed < today['cap'] - held_back:
        return True, ''
    if reason_ref:
        note_wait(db, agent, str(reason_ref), when)
    return False, 'agent_daily_calls'


def note_wait(store, agent_key: str, reason_ref: str, at: Optional[float] = None) -> None:
    """Record that this reason waited on the allowance today (so the following day does not catch
    up everything at once). Marks over 7 days old are dropped."""
    when = _clock(at)
    with _write(store) as conn:
        conn.execute(
            'INSERT OR IGNORE INTO agent_budget_waits(agent_key,reason_ref,day,at) VALUES(?,?,?,?)',
            (str(agent_key), str(reason_ref), day_tag(when), when),
        )
        conn.execute('DELETE FROM agent_budget_waits WHERE at<?', (when - _WAIT_KEEP_S,))


def sort_by_priority(reasons: list) -> list:
    """Layer-3 reasons in the order they may spend the allowance (`code`), oldest first inside
    one kind."""
    return sorted(
        reasons or [],
        key=lambda r: (PRIORITY.get(str(r.get('code') or ''), 9), int(r.get('id') or 0)),
    )


def limits_row(store: Any = None, agent_key: Optional[str] = None) -> dict:
    """This setting's row in the T1 limits table ("owner" group): 6 by default, "no limit"
    allowed; the owner adjusts each assistant in the Lessons and allowance table."""
    cap: Optional[int] = DEFAULT_DAILY
    if agent_key and store is not None:
        with suppress(Exception):
            cap = get_cap(store, agent_key)
    return dict(
        key='agent_daily_calls',
        category='owner',
        value=cap,
        unit='count',
        unlimited_ok=True,
        reserved=RESERVED,
    )
