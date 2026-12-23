"""What may open a model round, how long to wait, and the ledger of attempts."""
import math
from datetime import datetime, time as day_time

from goal_base import batches, clock, has_table, marks, open_json

POLICY = "goal-pulse-1"
MINUTE, HOUR, DAY = 60.0, 3600.0, 86400.0

OWNER_WORDS = ("feedback", "user_schedule", "user_retry")
REVIEWER = ("review_changes",)
FIRST_STEPS = ("created", "revised", "assigned")
METHODS = ("method_followup", "method_trial")
RETRIES = ("retry_not_met", "error_retry", "recovery")
OPENERS = OWNER_WORDS + REVIEWER + FIRST_STEPS + METHODS + RETRIES
# An action opened by one of these starts the counts again.
FRESH_START = OWNER_WORDS + REVIEWER + FIRST_STEPS
# Timers that keep pulling the schedule while a goal is parked.
PARKED_CHECKS = ("agent_recheck", "guard_recheck", "drift_recheck", "handoff_wait",
                 "prepare_recheck", "review_recheck")

HOPELESS = ("engine_build", "engine_blocked", "budget_exhausted", "output_scope",
            "invalid_action_id", "too_large", "snapshot_mismatch")
RESERVED_ROUNDS = 1
STALL_LIMIT = 2
FAIL_LIMIT = 3

# Every number below is computed in thu_con_so.py from the stated needs.
# Ten goals due at once with three kinds of wake each, three a beat: ten beats. Every
# promise of "no later than" is kept by planning this much earlier.
QUEUE = 5 * MINUTE
GROWTH = 1.75  # each wait against the one before: the fewest looks times the longest wait
RETRY_FIRST = 15 * MINUTE - QUEUE
RETRY_MAX = DAY - QUEUE
ERROR_DELAYS = (HOUR - QUEUE, 550 * MINUTE)
QUOTA_MARGIN = MINUTE
REVIEW_FIRST = 6 * HOUR - QUEUE
REVIEW_MAX = 7 * DAY - QUEUE
GUARD_EVERY = HOUR - QUEUE
DEADLINE_SHARE = 1 - 1 / GROWTH  # the same ladder, run backwards from the deadline
NEAR_DEADLINE = GUARD_EVERY
END_OF_DAY = day_time(23, 59, 59)
DRIFT_FIRST = HOUR - QUEUE
DRIFT_MAX = DAY - QUEUE
RECHECK = {"agent_recheck": 6 * HOUR - QUEUE, "guard_recheck": 6 * HOUR - QUEUE,
           "review_recheck": 6 * HOUR - QUEUE, "prepare_recheck": ERROR_DELAYS[0],
           "handoff_wait": 30.0}

PREPARE_WAIT = "prepare_wait"
MET, HUMAN, NOT_MET, UNKNOWN = "met", "waiting_human", "not_met", "unknown"
WORK, TRIAL, EVALUATE, EXHAUSTED = "work", "trial", "evaluate", "exhausted"
NO_ATTEMPT = {"best": -1, "stall": 0, "fails": 0, "last_error": "", "open_action": ""}


def backoff(first, step, longest):
    steps = math.ceil(math.log(longest / first, GROWTH))  # more would only overflow
    return min(first * GROWTH ** min(step, steps), longest)


def may_retry(progress, rounds_left):
    """"" when the machine may try again by itself, else why not."""
    if rounds_left <= 0:
        return "exhausted"
    if progress["last_error"] in HOPELESS:
        return "hopeless_error"
    if progress["fails"] >= FAIL_LIMIT:
        return "failed_out"
    if progress["stall"] >= STALL_LIMIT:
        return "stalled"
    if rounds_left <= RESERVED_ROUNDS:
        return "reserve"
    return ""


def error_delay(fails):
    return ERROR_DELAYS[min(max(fails, 1), len(ERROR_DELAYS)) - 1]


def decide(reasons, has_work, result, rounds_left, progress, holds_round=False,
           trial_ready=False, prepare_failed_at=None):
    """One decision for one wake. `reasons` are the due rows, `result` the current
    judgement, `holds_round` a round kept for a winning method, `prepare_failed_at`
    from `WakeBook.facts`. Returns decision, code (what opened it), why."""
    def verdict(decision, code="", why=""):
        return {"decision": decision, "code": code, "why": why or code or "nothing to open"}

    if result in (MET, HUMAN):
        return verdict(EVALUATE, why=result)
    if prepare_failed_at is not None:
        # Only words newer than the failure may skip the wait.
        reasons = [r for r in reasons
                   if r["code"] in OWNER_WORDS and r["created_at"] > prepare_failed_at]
        if not reasons:
            return verdict(EVALUATE, why=PREPARE_WAIT)
    codes = {r["code"] for r in reasons}

    def first(group):
        return next((code for code in group if code in codes), "")

    code = first(OWNER_WORDS)
    if code:
        return verdict(WORK if rounds_left > 0 or holds_round else EXHAUSTED, code)
    code = first(REVIEWER) or (not has_work and first(FIRST_STEPS))
    if code:
        return verdict(WORK if rounds_left > 0 else EXHAUSTED, code)
    if "method_followup" in codes and holds_round:
        return verdict(WORK, "method_followup")
    if "method_trial" in codes and trial_ready:
        return verdict(TRIAL if rounds_left > 0 else EXHAUSTED, "method_trial")
    code = first(RETRIES)
    if code:
        stop = may_retry(progress, rounds_left)
        if stop == "exhausted":
            return verdict(EXHAUSTED, code)
        return verdict(EVALUATE, why=stop) if stop else verdict(WORK, code)
    return verdict(EVALUATE)


def read_deadline(value):
    """Epoch seconds, or None for no deadline or an unreadable one. A bare date
    lasts until the end of that day, local time."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) and value > 0 else None
    try:
        text = value.strip()
        if len(text) == 10:
            day = datetime.fromisoformat(text).date()
            return datetime.combine(day, END_OF_DAY).timestamp()
        if text[-1:] in "zZ":
            text = text[:-1] + "+00:00"
        return datetime.fromisoformat(text).timestamp()
    except (AttributeError, ValueError, OverflowError, OSError):
        return None


def next_look(now, step, deadline):
    """(when, reason code) of the next routine look."""
    gap = backoff(REVIEW_FIRST, step, REVIEW_MAX)
    if deadline is not None and deadline > now:
        gap = min(gap, max((deadline - now) * DEADLINE_SHARE, NEAR_DEADLINE))
        if now + gap >= deadline:
            return deadline, "deadline"
    return now + gap, "review"


class Ledger:
    """`heartbeat_state`: per goal and revision, what the attempts came to."""

    def __init__(self, store):
        self.store = store

    def prepare(self, conn):
        fresh = not has_table(conn, "heartbeat_state")
        conn.execute("""CREATE TABLE IF NOT EXISTS heartbeat_state(
            goal_id TEXT, revision INTEGER, best INTEGER NOT NULL DEFAULT -1,
            stall INTEGER NOT NULL DEFAULT 0, fails INTEGER NOT NULL DEFAULT 0,
            last_error TEXT NOT NULL DEFAULT '', open_action TEXT NOT NULL DEFAULT '',
            updated_at REAL NOT NULL, PRIMARY KEY(goal_id, revision))""")
        if fresh and has_table(conn, "goals"):
            self._seed(conn)

    def _seed(self, c):
        """Goals already stuck before this ledger existed must not start over."""
        goals = {g["id"]: g for g in self.store.rows(
            "SELECT id, revision, block_reason, updated_at FROM goals WHERE status='active'",
            (), c)}
        stalled = {k for k, g in goals.items() if g["block_reason"] == "stalled"}
        if has_table(c, "outbox"):
            for row in self.store.rows(
                    "SELECT goal_id, payload_json FROM outbox WHERE kind='goal.stalled'", (), c):
                goal = goals.get(row["goal_id"])
                if goal and open_json(row["payload_json"]).get("revision") == goal["revision"]:
                    stalled.add(row["goal_id"])
        failed = {r["goal_id"]: r["n"] for r in self.store.rows(
            "SELECT a.goal_id, COUNT(*) AS n FROM actions a JOIN goals g ON g.id=a.goal_id "
            "AND g.revision=a.revision WHERE g.status='active' AND a.kind='work' "
            "AND a.status='failed' GROUP BY a.goal_id", (), c)}
        for goal_id in stalled | set(failed):
            goal = goals[goal_id]
            self._save(c, goal_id, goal["revision"], dict(
                NO_ATTEMPT, stall=STALL_LIMIT if goal_id in stalled else 0,
                fails=failed.get(goal_id, 0)), goal["updated_at"])

    def progress(self, goal_id, revision, conn=None):
        """The counts, including an attempt whose result was never written down."""
        return self._read(goal_id, revision, conn)

    def _read(self, goal_id, revision, conn, keep=""):
        row = self.store.row("SELECT best, stall, fails, last_error, open_action FROM "
                             "heartbeat_state WHERE goal_id=? AND revision=?",
                             (goal_id, revision), conn)
        row = row or dict(NO_ATTEMPT)
        action = row["open_action"]
        if not action or action == keep:
            return row
        done = self.store.row("SELECT status, receipt_json FROM actions WHERE id=?",
                              (action,), conn)
        status = done["status"] if done else "cancelled"
        if status == "running":
            return row
        if status == "succeeded":
            row.update(stall=row["stall"] + 1, last_error="")
        elif status != "cancelled":
            code = open_json(done["receipt_json"]).get("error_code")
            row.update(fails=row["fails"] + 1, last_error=str(code or status)[:80])
        return dict(row, open_action="")

    def _save(self, c, goal_id, revision, row, now):
        row = dict(row, last_error=row["last_error"][:80])
        c.execute("INSERT OR REPLACE INTO heartbeat_state(goal_id,revision,best,stall,fails,"
                  "last_error,open_action,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                  (goal_id, revision, row["best"], row["stall"], row["fails"],
                   row["last_error"], row["open_action"], now))
        return row

    def open(self, goal_id, revision, action, fresh=False, conn=None, now=None):
        """Start an attempt; `fresh` when the owner's word or a first step opened it."""
        with self.store.writing(conn) as c:
            row = self._read(goal_id, revision, c, keep=action)
            if row["open_action"] == action:
                return row
            if row["open_action"]:  # still marked running, yet another one is starting
                row.update(fails=row["fails"] + 1, last_error="interrupted")
            if fresh:
                row.update(stall=0, fails=0, last_error="")
            return self._save(c, goal_id, revision, dict(row, open_action=action), clock(now))

    def close(self, goal_id, revision, action, met_count=None, error=None, held=False,
              conn=None, now=None):
        """Write down how `action` ended: criteria met, an error code, or `held`
        (done but not published because the owner paused). Repeating is harmless."""
        with self.store.writing(conn) as c:
            row = self._read(goal_id, revision, c, keep=action)
            if row["open_action"] != action or not action:
                return row
            if error is not None:
                row.update(fails=row["fails"] + 1, last_error=str(error or "error"))
            elif held:
                row["last_error"] = ""
            else:
                self._judge(row, met_count or 0)
            return self._save(c, goal_id, revision, dict(row, open_action=""), clock(now))

    def drop(self, goal_id, revision, action, conn=None, now=None):
        """The attempt never reached the model: as if it had not been."""
        with self.store.writing(conn) as c:
            c.execute("UPDATE heartbeat_state SET open_action='', updated_at=? WHERE goal_id=? "
                      "AND revision=? AND open_action=?", (clock(now), goal_id, revision, action))

    def adopt(self, goal_id, revision, met_count, conn=None, now=None):
        """A version written in chat counts as the revision's first attempt."""
        with self.store.writing(conn) as c:
            row = self._read(goal_id, revision, c)
            if row["best"] >= 0 or row["open_action"]:
                return row
            self._judge(row, met_count or 0)
            return self._save(c, goal_id, revision, row, clock(now))

    @staticmethod
    def _judge(row, met_count):
        better = met_count > row["best"]
        row.update(best=max(met_count, row["best"]), last_error="",
                   stall=0 if better else row["stall"] + 1)


def work_actions(store, goal_ids, conn):
    """Every work action of the goals' current revisions, oldest first."""
    found = []
    for part in batches(goal_ids):
        found += store.rows(
            "SELECT a.* FROM actions a JOIN goals g ON g.id=a.goal_id AND g.revision=a.revision "
            "WHERE a.kind='work' AND a.goal_id IN (%s) ORDER BY a.created_at, a.id" % marks(part),
            part, conn)
    return found
