"""News about goals: written with the change that caused it, delivered once."""
import logging
import os
import string
import time

from goal_phrases import PHRASES
from goal_base import clock, open_json, to_json

log = logging.getLogger(__name__)

# Computed in thu_con_so.py.
RETRIES_A_PASS = 7
RETRY_SECONDS = 2.5
NAME_LIMIT, ERROR_LIMIT, LIST_LIMIT, PATH_LIMIT = 120, 200, 300, 32767
CODE_LIMIT = 80
EXPIRE_DAYS = 3
BUDGET_CODES = ("budget", "budget_maker", "budget_reviewer", "budget_exhausted")
ENGINE_CODES = ("engine_blocked", "engine_build")
CONFLICT = "goal.publish_conflict"
BLOCKED = "goal.blocked"
METHOD = "goal.method_changed"
LOST = "goal.monitoring_lost"
SUCCEEDED, MAINTAINED = "goal.succeeded", "goal.maintained"

# Which lines make up a notice; a line with an unfilled blank is dropped.
LINES = {
    SUCCEEDED: ("succeeded", "succeeded_proof", "product"),
    MAINTAINED: ("maintained", "product"),
    "goal.discovery_done": ("discovery_done", "product"),
    "goal.waiting_human": ("waiting_human", "waiting_criteria", "product"),
    BLOCKED: (),  # these two pick their lines in _keys
    CONFLICT: (),
    "goal.guard": ("guard", "guard_list"),
    "goal.stalled": ("stalled", "stalled_rounds", "product"),
    "goal.deadline_passed": ("deadline_passed", "product"),
    LOST: ("monitoring_lost", "guard_list"),
    METHOD: ("method_changed",),
    "goal.expired": ("expired",),
    "goal.failed": ("failed",),
}
BRIEF = {SUCCEEDED: ("succeeded_brief", "product_brief"),
         MAINTAINED: ("maintained_brief", "product_brief")}
# Told once per revision, whatever key the row carries.
ONCE = (SUCCEEDED, MAINTAINED, "goal.discovery_done", "goal.waiting_human", "goal.guard",
        "goal.stalled", "goal.deadline_passed", "goal.expired", "goal.failed")
LOUD_FULL = {"detail": "full", "quiet": False}

PENDING = "SELECT 1 FROM outbox WHERE delivered_at IS NULL"
_TABLE = """CREATE TABLE IF NOT EXISTS outbox(
    id INTEGER PRIMARY KEY AUTOINCREMENT, goal_id TEXT NOT NULL, kind TEXT NOT NULL,
    payload_json TEXT DEFAULT '{}', created_at REAL NOT NULL, delivered_at REAL, idem TEXT)"""
_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS outbox_idem ON outbox(goal_id, idem) "
    "WHERE idem IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS outbox_waiting ON outbox(id) WHERE delivered_at IS NULL",
)


def tick_paused():
    return os.environ.get("NAOTA_RESONANCE_TICK_PAUSED") == "1"


def one_line(value, limit):
    """Readable text from a stored cell of any shape, on one line; "" if there is none."""
    if isinstance(value, (list, tuple)):
        value = "; ".join(filter(None, (one_line(v, limit) for v in value)))
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    text = " ".join(str(value).split())
    if text.lower() in ("none", "null", "nan"):
        return ""
    if len(text) > limit:
        text = text[:limit - 3].rstrip() + "..."
    return text


def whole(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value < 2 ** 63:
        return ""
    return str(int(value))


def yes(value):
    return value is True or str(value).strip().lower() in ("1", "true")


class GoalNotices:
    """`describe(goal_id)` gives understanding, quote, deliverable, criteria_count.
    `style(brain, agent_key, kind)` gives detail and quiet. `receipt(session_id, report,
    goal_id)` gives role and content of the posted message, or None. `read_marks(content)`
    lists the cards in a message, `make_card(goal_id, revision, report)` builds one.
    `method_sentence(goal_id, payload)` is the whole text for a changed method."""

    def __init__(self, store, pick, describe, style, receipt, read_marks, make_card,
                 method_sentence, phrases=None):
        self.store, self.pick = store, pick
        self.describe, self.style = describe, style
        self.receipt, self.read_marks, self.make_card = receipt, read_marks, make_card
        self.method_sentence = method_sentence
        self.phrases = dict(PHRASES, **(phrases or {}))
        self._tried = {}  # row id -> time of its last failed attempt

    def prepare(self, conn=None):
        with self.store.writing(conn) as c:
            c.execute(_TABLE)
            if "idem" not in [r[1] for r in c.execute("PRAGMA table_info(outbox)").fetchall()]:
                c.execute("ALTER TABLE outbox ADD COLUMN idem TEXT")
            for sql in _INDEXES:
                c.execute(sql)

    def post(self, goal_id, kind, payload=None, idem=None, revision=None, conn=None, now=None):
        """Write one piece of news. False when `idem` was already used for this goal."""
        with self.store.writing(conn) as c:
            if idem and self.store.row("SELECT 1 FROM outbox WHERE goal_id=? AND idem=?",
                                       (goal_id, idem), c):
                return False
            if revision is None:
                goal = self.store.row("SELECT revision FROM goals WHERE id=?", (goal_id,), c)
                revision = goal["revision"] if goal else None
            c.execute("INSERT INTO outbox(goal_id,kind,payload_json,created_at,idem) "
                      "VALUES(?,?,?,?,?)",
                      (goal_id, kind, to_json(dict(payload or {}, revision=revision)),
                       clock(now), idem or None))
            return True

    def read(self, row_id):
        row = self.store.row("SELECT o.*, g.brain_id FROM outbox o LEFT JOIN goals g "
                             "ON g.id=o.goal_id WHERE o.id=?", (row_id,))
        return row and dict(row, payload=open_json(row["payload_json"]))

    # -- sentences

    def compose(self, goal_id, kind, payload, detail="full"):
        """The text of one notice, without sending it."""
        payload = payload if isinstance(payload, dict) else {}
        if kind == METHOD:
            try:
                text = self.method_sentence(goal_id, payload)
                if isinstance(text, str) and text.strip():
                    return text.strip()
            except Exception:
                log.exception("no sentence for the changed method of goal %s", goal_id)
        blanks = self._blanks(goal_id, payload)
        keys = BRIEF[kind] if detail == "brief" and kind in BRIEF else self._keys(kind, payload)
        return "\n".join(filter(None, (self._line(key, blanks) for key in keys)))

    def _blanks(self, goal_id, payload):
        try:
            goal = dict(self.describe(goal_id) or {})
        except Exception:
            log.exception("goal %s cannot be described", goal_id)
            goal = {}
        row = self.store.row("SELECT calls_used, budget_calls FROM goals WHERE id=?",
                             (goal_id,)) or {}
        product = one_line(payload.get("deliverable"), PATH_LIMIT) \
            or one_line(goal.get("deliverable"), PATH_LIMIT)
        path = one_line(payload.get("path"), PATH_LIMIT) or product
        proof = payload.get("evidence_ids")
        count = whole(goal.get("criteria_count")) \
            or whole(len(proof) if isinstance(proof, list) else 0)
        code = self._code(payload)
        guards = one_line(payload.get("guards"), LIST_LIMIT)
        if not guards and code == "guard_unknown":
            guards = one_line(payload.get("detail"), LIST_LIMIT)
        return {
            "name": one_line(goal.get("understanding"), NAME_LIMIT)
            or one_line(goal.get("quote"), NAME_LIMIT) or str(goal_id),
            "count": "" if count == "0" else count,
            "link": product and "[%s](%s)" % (product, product),
            "path_link": path and "[%s](%s)" % (path, path),
            "criteria": one_line(payload.get("criteria"), LIST_LIMIT), "guards": guards,
            "used": whole(payload.get("calls_used")) or whole(row.get("calls_used")),
            "budget": whole(payload.get("budget_calls")) or whole(row.get("budget_calls")),
            "days": whole(payload.get("days")) or str(EXPIRE_DAYS),
            "error": one_line(payload.get("detail"), ERROR_LIMIT) or code}

    @staticmethod
    def _code(payload):
        return one_line(payload.get("code"), CODE_LIMIT) \
            or one_line(payload.get("reason"), CODE_LIMIT)

    def _keys(self, kind, payload):
        if kind == LOST:
            reason = "lost_" + one_line(payload.get("reason"), CODE_LIMIT)
            return LINES[kind] + (reason if reason in self.phrases else "lost_other",)
        if kind == CONFLICT:
            if yes(payload.get("drift")):
                return "publish_drift", "publish_path"
            before = payload.get("had_baseline")
            first = "publish_kept" if before is None else (
                "publish_changed" if yes(before) else "publish_existing")
            return first, "publish_path", "publish_draft"
        if kind == BLOCKED:
            code = self._code(payload)
            if code in BUDGET_CODES:
                return "blocked_budget", "blocked_rounds"
            if code == "guard_unknown":
                return "blocked_guard", "guard_list"
            if code in ENGINE_CODES:
                return ("blocked_engine",)
            return ("blocked_final" if yes(payload.get("final")) else "blocked_later",
                    "blocked_error")
        return LINES.get(kind, ())

    def _line(self, key, blanks):
        template = self.pick(*self.phrases[key])
        needed = [field for _, field, _, _ in string.Formatter().parse(template) if field]
        if not all(blanks.get(field) for field in needed):
            return ""
        return template.format(**blanks)

    # -- already told?

    def posted(self, goal_id, report, session_id=None):
        """Whether the agent's message with this report code and card is in the goal's
        chat. The receipt decides, never text found in the chat."""
        try:
            if session_id is None:
                goal = self.store.row("SELECT session_id FROM goals WHERE id=?", (goal_id,))
                session_id = goal and goal["session_id"]
            found = session_id and self.receipt(session_id, report, goal_id)
            if not found or found["role"] != "assistant":
                return False
            return any(m.get("goal_id") == goal_id and m.get("report") == report
                       for m in self.read_marks(found["content"]))
        except Exception:
            log.exception("receipt of %s unreadable", report)
            return False

    # -- sending: blocking pieces, driven by `deliver`

    def waiting(self):
        """Undelivered rows as (never tried, tried before). A row carrying `presentation`
        was tried, maybe by an earlier process, and must not hold up fresh news."""
        fresh, tried = [], []
        for row in self.store.rows(
                "SELECT o.*, g.id AS known_goal, g.brain_id, g.session_id, "
                "g.revision AS goal_revision, a.agent_key FROM outbox o "
                "LEFT JOIN goals g ON g.id=o.goal_id "
                "LEFT JOIN goal_agents a ON a.goal_id=o.goal_id "
                "WHERE o.delivered_at IS NULL ORDER BY o.id"):
            row["payload"] = open_json(row["payload_json"])
            again = row["id"] in self._tried or "presentation" in row["payload"]
            (tried if again else fresh).append(row)
        self._tried = {r["id"]: self._tried.get(r["id"], 0) for r in tried}
        tried.sort(key=lambda r: (self._tried[r["id"]], r["id"]))
        return fresh, tried[:RETRIES_A_PASS]

    def ready(self, row, now):
        """What to hand to `send`, or None when the row is closed without sending."""
        goal_id, kind, payload = row["goal_id"], row["kind"], row["payload"]
        report = "outbox:%d" % row["id"]
        if kind not in LINES or not row["known_goal"] or not row["session_id"] \
                or self._told_before(row) or self.posted(goal_id, report, row["session_id"]):
            self.mark(row, now)
            return None
        shown = self._style(row)
        message = {
            "goal_id": goal_id, "brain_id": row["brain_id"], "session_id": row["session_id"],
            "kind": kind, "report": report, "quiet": shown["quiet"],
            "text": self.compose(goal_id, kind, payload, shown["detail"]),
            "card": self.make_card(goal_id, payload.get("revision") or row["goal_revision"],
                                   report)}
        if payload.get("presentation") != shown:
            try:
                with self.store.writing() as c:
                    c.execute("UPDATE outbox SET payload_json=? WHERE id=?",
                              (to_json(dict(payload, presentation=shown)), row["id"]))
            except Exception:
                log.exception("presentation of %s not kept", report)
        return message

    def _told_before(self, row):
        revision = row["payload"].get("revision")
        if row["kind"] not in ONCE or revision is None:
            return False
        return any(open_json(r["payload_json"]).get("revision") == revision
                   for r in self.store.rows(
                       "SELECT payload_json FROM outbox WHERE goal_id=? AND kind=? "
                       "AND delivered_at IS NOT NULL", (row["goal_id"], row["kind"])))

    def _style(self, row):
        """Only good news may be short, only the regular kind may be silent."""
        if row["kind"] not in BRIEF or not row["agent_key"]:
            return dict(LOUD_FULL)
        try:
            asked = self.style(row["brain_id"], row["agent_key"], row["kind"])
            return {"detail": "brief" if asked["detail"] == "brief" else "full",
                    "quiet": row["kind"] == MAINTAINED and bool(asked["quiet"])}
        except Exception:
            log.exception("notice style unknown")
            return dict(LOUD_FULL)

    def mark(self, row, now):
        with self.store.writing() as c:
            c.execute("UPDATE outbox SET delivered_at=? WHERE id=? AND delivered_at IS NULL",
                      (now, row["id"]))
        self._tried.pop(row["id"], None)

    async def deliver(self, send, run, now=None):
        """Send what is waiting; returns how many reached the owner. `run(fn, *args)`
        awaits a call off the event loop (goal_heart.call)."""
        if tick_paused() or not await run(self.store.exists):
            return 0
        fresh, tried = await run(self.waiting)
        sent, started = 0, time.monotonic()
        for index, row in enumerate(fresh + tried):
            if index == len(fresh):
                started = time.monotonic()
            elif index > len(fresh) and time.monotonic() - started > RETRY_SECONDS:
                break
            try:
                message = await run(self.ready, row, clock(now))
                if message is None:
                    continue
                if await run(send, message):
                    sent += 1
                    await run(self.mark, row, clock(now))
                    continue
            except Exception:
                log.exception("notice %s not delivered", row["id"])
            self._tried[row["id"]] = time.monotonic()
        return sent
