"""Daily self-run budget of an agent.

Caps how many turns an agent may start on its own per day. Owner messages,
assigned work, team work and goals never pass through here.
"""
import re
import sqlite3
import threading
import time
from datetime import date, datetime, timedelta
from typing import Any, Callable, NamedTuple, Optional

DEFAULT_CAP = 6
RESERVED = 2  # turns kept for the owner's reactions and related messages
MIN_CAP, MAX_CAP = 0, 200
DENY_CAP = "agent_daily_calls"
DENY_BACKLOG = "backlog_once"
OWNER = "owner"
RESERVED_KINDS = ("reaction_review", "related_review")
# Who is served first when the day is nearly used up, one tier per kind.
PRIORITY = ("reaction_review", "related_review", "wait_unblocked")
# One shared tier after those: oldest first, so no kind is pushed back forever.
SELF_STARTED = ("proactive", "proactive_judge", "scan", "review")
RUN_FIELDS = ("id", "purpose", "context_ref", "reason_ref", "status",
              "created_at", "settled_at")
UNLIMITED_WORDS = ("unlimited", "none")
# A wait mark older than this no longer throttles its story (see quyet-dinh.md).
WAIT_KEEP_DAYS = 31
# The longest local day is 25 hours, so this always lands inside the next day.
NEXT_DAY_PROBE = 25 * 3600

# The shared ledger rows that count against this budget.
_COUNTED = ("agent_key = ? AND COALESCE(status, '') != 'refunded' AND ("
            "purpose IN ('proactive', 'scan', 'review', 'reaction_review') OR "
            "(purpose = 'judge_batch' AND substr(context_ref, 1, 3) = 'dm:'))")
_LIVE = "COALESCE(status IN ('reserved', 'running'), 0)"
_WAKE_REF = re.compile(r"wr:([0-9]+)")
_WHOLE = re.compile(r"[+-]?[0-9]+")
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS agent_budget (agent_key TEXT PRIMARY KEY, "
    "daily_calls INTEGER, unlimited INTEGER NOT NULL DEFAULT 0, "
    '"by" TEXT, updated_at INTEGER)',
    "CREATE TABLE IF NOT EXISTS agent_budget_waits (agent_key TEXT NOT NULL, "
    "reason_ref TEXT NOT NULL, day TEXT NOT NULL, at INTEGER, "
    "PRIMARY KEY (agent_key, reason_ref, day))",
)


class BudgetError(Exception):
    """A refused change: HTTP status plus a short sentence the owner reads."""

    def __init__(self, status: int, error: str):
        super().__init__(error)
        self.status, self.error = status, error


class Store:
    """Access to resonance.sqlite3, handed in by the host.

    `read` and `write` take no argument and return a `with` block yielding a
    SQLite connection whose rows read by column name; `write` commits on exit.
    """

    def __init__(self, read: Callable[[], Any], write: Callable[[], Any]):
        self.read, self.write = read, write
        self._ready = False
        self._lock = threading.Lock()


class Target(NamedTuple):
    """What the review unit resolves for the budget address."""
    agent_key: str
    store: Optional[Store]
    by: str
    pick: Callable[[str, str], str]


_default_store: Optional[Callable[[], Optional[Store]]] = None


def set_default_store(provider: Optional[Callable[[], Optional[Store]]]) -> None:
    """Wire the default store once at startup; the provider may return None."""
    global _default_store
    _default_store = provider


def _use(store: Optional[Store]) -> Optional[Store]:
    if store is None and _default_store is not None:
        store = _default_store()
    if store is not None and not store._ready:
        with store._lock:  # own tables are created once per store
            if not store._ready:
                with store.write() as conn:
                    for statement in _SCHEMA:
                        conn.execute(statement)
                store._ready = True
    return store


def _rows(conn, sql: str, args: tuple = ()) -> list:
    try:
        return conn.execute(sql, args).fetchall()
    except sqlite3.OperationalError as exc:
        if "no such table" in str(exc):
            return []  # a sibling unit has not created its table yet
        raise


def _clock(now: Optional[float]) -> float:
    return time.time() if now is None else now


def day_start(t: Optional[float] = None) -> int:
    """Unix second of the server-local midnight opening the day holding t."""
    moment = datetime.fromtimestamp(_clock(t))  # server clock on purpose
    # Rebuilt from the calendar date so 23 and 25 hour days come out right.
    return int(datetime(moment.year, moment.month, moment.day).timestamp())


def day_name(t: Optional[float] = None) -> str:
    """The same server-local day, written like 2027-01-31."""
    return datetime.fromtimestamp(_clock(t)).strftime("%Y-%m-%d")  # server clock on purpose


def _cap(conn, agent_key: str) -> Optional[int]:
    rows = _rows(conn, "SELECT daily_calls, unlimited FROM agent_budget "
                 "WHERE agent_key = ? ORDER BY updated_at DESC LIMIT 1", (agent_key,))
    if not rows:
        return DEFAULT_CAP
    calls, unlimited = rows[0]["daily_calls"], rows[0]["unlimited"]
    if calls is None:
        return None if unlimited == 1 else DEFAULT_CAP
    # A damaged value must never read as unlimited.
    if isinstance(calls, (int, float)) and calls == calls // 1 and calls >= MIN_CAP:
        return int(min(calls, MAX_CAP))
    return DEFAULT_CAP


def _is_related(conn, agent_key: str, reason_ref) -> bool:
    match = _WAKE_REF.fullmatch(reason_ref or "")
    return bool(match and _rows(
        conn, "SELECT 1 FROM agent_wake_reasons WHERE id = ? AND agent_key = ? "
        "AND code = 'related_review'", (int(match.group(1)), agent_key)))


def _today(conn, agent_key: str, start: int) -> list:
    """Counted turns of the day as (label, reason_ref) pairs."""
    rows = _rows(conn, "SELECT purpose, reason_ref FROM agent_calls WHERE "
                 f"{_COUNTED} AND created_at >= ? AND created_at < ?",
                 (agent_key, start, day_start(start + NEXT_DAY_PROBE)))
    turns = []
    for row in rows:
        label = row["purpose"]
        if label == "judge_batch":
            related = _is_related(conn, agent_key, row["reason_ref"])
            label = "related_review" if related else "proactive_judge"
        turns.append((label, row["reason_ref"] or ""))
    return turns


def read_cap(agent_key: str, store: Optional[Store] = None) -> Optional[int]:
    """The agent's daily cap; None means unlimited."""
    store = _use(store)
    if store is None or not agent_key:
        return DEFAULT_CAP
    with store.read() as conn:
        return _cap(conn, agent_key)


def usage(agent_key: str, store: Optional[Store] = None,
          now: Optional[float] = None) -> dict:
    """The `budget` block of the rhythm card."""
    start = day_start(now)
    cap, turns = DEFAULT_CAP, []
    store = _use(store)
    if store is not None and agent_key:
        with store.read() as conn:
            cap = _cap(conn, agent_key)
            turns = _today(conn, agent_key, start)
    by_purpose: dict = {}
    for label, _ in turns:
        by_purpose[label] = by_purpose.get(label, 0) + 1
    return {
        "agent_key": agent_key, "cap": cap, "used": len(turns),
        "reserved_used": sum(by_purpose.get(kind, 0) for kind in RESERVED_KINDS),
        "left": None if cap is None else max(0, cap - len(turns)),
        "reserved": RESERVED, "by_purpose": by_purpose, "day_start": start,
    }


def _mark_wait(store: Store, agent_key: str, ref: str, today: str,
               cutoff: str, now: float) -> None:
    key = (agent_key, ref, today)
    with store.write() as conn:
        # NOT EXISTS instead of a conflict clause: works on any table shape.
        conn.execute(
            "INSERT INTO agent_budget_waits (agent_key, reason_ref, day, at) "
            "SELECT ?, ?, ?, ? WHERE NOT EXISTS (SELECT 1 FROM agent_budget_waits "
            "WHERE agent_key = ? AND reason_ref = ? AND day = ?)",
            key + (int(now),) + key)
        conn.execute("DELETE FROM agent_budget_waits WHERE day < ?", (cutoff,))


def can_run(agent_key: str, kind: str, reason_ref: str = "", need: int = 1,
            store: Optional[Store] = None, now: Optional[float] = None) -> tuple:
    """Is there room for `need` turns of this kind? -> (allowed, deny code)."""
    store = _use(store)
    if store is None or not agent_key:
        return True, ""  # nothing self-starts in this state either
    now = _clock(now)
    start, today, ref = day_start(now), day_name(now), str(reason_ref or "")
    cutoff = (date.fromtimestamp(now) - timedelta(days=WAIT_KEEP_DAYS)).isoformat()  # server clock on purpose
    with store.read() as conn:
        cap = _cap(conn, agent_key)
        turns = _today(conn, agent_key, start)
        marks = [row["day"] for row in _rows(
            conn, "SELECT day FROM agent_budget_waits WHERE agent_key = ? "
            "AND reason_ref = ? AND day >= ?", (agent_key, ref, cutoff))] if ref else []
    # A story that already waited gets one turn a day: no catching up.
    if any(day < today for day in marks) and any(r == ref for _, r in turns):
        return False, DENY_BACKLOG
    if cap is None:
        return True, ""
    held = sum(1 for label, _ in turns if label in RESERVED_KINDS)
    limit = cap if kind in RESERVED_KINDS else cap - max(0, RESERVED - held)
    if len(turns) + max(1, int(need)) <= limit:
        return True, ""
    if ref and today not in marks:
        _mark_wait(store, agent_key, ref, today, cutoff, now)
    return False, DENY_CAP


def order_reasons(reasons) -> list:
    """Stories in the order they may spend the budget; unknown codes last."""
    def rank(item):
        code = item["code"]
        if code in PRIORITY:
            return PRIORITY.index(code), item["id"]
        return len(PRIORITY) + (code not in SELF_STARTED), item["id"]
    return sorted(reasons or [], key=rank)


def list_runs(agent_key: str, limit: int, store: Optional[Store] = None) -> list:
    """Self-run turns for the Tasks tab: all live ones, then the newest done."""
    store = _use(store)
    if store is None or not agent_key:
        return []
    head = f"SELECT {', '.join(RUN_FIELDS)} FROM agent_calls WHERE {_COUNTED} AND"
    order = "ORDER BY created_at DESC, id DESC"
    with store.read() as conn:
        rows = _rows(conn, f"{head} {_LIVE} {order}", (agent_key,))
        rows += _rows(conn, f"{head} NOT {_LIVE} {order} LIMIT ?",
                      (agent_key, max(0, int(limit))))
    return [{field: row[field] for field in RUN_FIELDS} for row in rows]


def team_limit_row(store: Optional[Store] = None, agent_key: str = "") -> dict:
    """One row for the team limits table."""
    value: Optional[int] = DEFAULT_CAP
    if store is not None and agent_key:
        try:
            value = read_cap(agent_key, store)
        except Exception:
            pass  # an unreadable store keeps the default, never unlimited
    return {"key": DENY_CAP, "category": "owner", "value": value,
            "unit": "count", "unlimited_ok": True, "reserved": RESERVED}


def parse_cap(value: Any, pick: Callable[[str, str], str]) -> Optional[int]:
    """Validate a requested cap; None means unlimited."""
    if value is None:
        return None
    if isinstance(value, str):
        text = value.strip()
        if text.lower() in UNLIMITED_WORDS:
            return None
        if not text:  # an empty box is not "unlimited"
            raise BudgetError(400, pick("hạn mức đang để trống", "the budget is empty"))
        if not _WHOLE.fullmatch(text):
            value = None
        else:  # too many digits is out of range; skip a huge int conversion
            long = len(text.lstrip("+-0")) > len(str(MAX_CAP))
            value = MAX_CAP + 1 if long else int(text)
    if isinstance(value, bool) or not isinstance(value, (int, float)) \
            or value != value // 1:
        raise BudgetError(400, pick("hạn mức phải là số nguyên hoặc unlimited",
                                    "the budget must be a whole number or unlimited"))
    if not MIN_CAP <= value <= MAX_CAP:
        raise BudgetError(400, pick(f"hạn mức phải trong {MIN_CAP} tới {MAX_CAP}",
                                    f"the budget must be from {MIN_CAP} to {MAX_CAP}"))
    return int(value)


def _require_owner(by: str, pick: Callable[[str, str], str]) -> None:
    if by != OWNER:
        raise BudgetError(403, pick("chỉ chủ mới đổi được hạn mức tự chạy",
                                    "only the owner can change the self-run budget"))


def set_cap(agent_key: str, value: Any, pick: Callable[[str, str], str],
            by: str = OWNER, store: Optional[Store] = None,
            now: Optional[float] = None) -> dict:
    """Store the owner's cap; returns {daily_calls} once it is written."""
    _require_owner(by, pick)
    cap = parse_cap(value, pick)
    store = _use(store)
    if store is None or not agent_key:
        raise RuntimeError("no store or agent key to write the budget to")
    args = (cap, int(cap is None), OWNER, int(_clock(now)), agent_key)
    with store.write() as conn:
        # Update first: a table made by an older version may lack a unique key.
        done = conn.execute('UPDATE agent_budget SET daily_calls = ?, unlimited = ?, '
                            '"by" = ?, updated_at = ? WHERE agent_key = ?', args).rowcount
        if not done:
            conn.execute('INSERT INTO agent_budget (daily_calls, unlimited, "by", '
                         "updated_at, agent_key) VALUES (?, ?, ?, ?, ?)", args)
    return {"daily_calls": cap}


def apply_request(body: Any, target: Target,
                  build_view: Optional[Callable[[Target], Any]] = None) -> tuple:
    """The budget address without HTTP: -> (status, response body)."""
    try:
        _require_owner(target.by, target.pick)
        if not isinstance(body, dict) or "daily_calls" not in body:
            raise BudgetError(400, target.pick("thiếu hạn mức", "missing budget"))
        result = set_cap(target.agent_key, body["daily_calls"], target.pick,
                         target.by, target.store)
    except BudgetError as exc:
        return exc.status, {"ok": False, "error": exc.error}
    view = None
    try:
        view = build_view(target) if build_view else None
    except Exception:
        pass  # the value is written; a failed redraw must not report failure
    return 200, {"ok": True, "result": result, "view": view}


def make_router(resolve: Callable[[str, str, Any], Target],
                build_view: Optional[Callable[[Target], Any]] = None):
    """FastAPI router; `resolve` raises BudgetError for 404, 409 and 403."""
    from fastapi import APIRouter, Request
    from fastapi.concurrency import run_in_threadpool
    from fastapi.responses import JSONResponse

    router = APIRouter()

    def work(slug: str, brain: str, body: Any, request: Any) -> tuple:
        try:
            target = resolve(slug, brain, request)
        except BudgetError as exc:
            return exc.status, {"ok": False, "error": exc.error}
        return apply_request(body, target, build_view)

    @router.post("/agents/{slug}/budget")
    async def post_budget(slug: str, request: Request, brain: str = ""):
        try:
            body = await request.json()
        except Exception:
            body = None  # unreadable body: answered as a missing budget
        # SQLite work stays off the event loop.
        status, payload = await run_in_threadpool(work, slug, brain, body, request)
        return JSONResponse(payload, status_code=status)

    return router
