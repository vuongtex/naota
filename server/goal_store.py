"""Tables of the goal cluster inside resonance.sqlite3, and the reads and writes all parts share.

Other units write to these tables directly, so nothing is cached between calls, columns are always
named, and no column is ever added beyond the ones listed here. Nothing here commits.
"""
import secrets

import goal_frame
from goal_text import dumps, loads

CHUNK = 900          # older SQLite builds take fewer than 1,000 parameters
OPEN_CARDS = 20

# (table, columns in their historical order, table constraints). The order matters: an earlier
# version of the app inserted rows by position.
TABLES = (
    ("intents", (
        "id TEXT PRIMARY KEY", "brain_id TEXT NOT NULL", "session_id TEXT NOT NULL DEFAULT ''",
        "message_id INTEGER", "text TEXT NOT NULL", "constraints_json TEXT NOT NULL DEFAULT '[]'",
        "prev_intent_id TEXT", "relation TEXT NOT NULL DEFAULT ''", "created_at REAL NOT NULL"), ()),
    ("goals", (
        "id TEXT PRIMARY KEY", "brain_id TEXT NOT NULL", "owner TEXT NOT NULL",
        "revision INTEGER NOT NULL", "status TEXT NOT NULL",
        "session_id TEXT NOT NULL DEFAULT ''", "request_ref TEXT NOT NULL DEFAULT ''",
        "idempotency_key TEXT NOT NULL", "output_root TEXT NOT NULL",
        "user_constraints_json TEXT NOT NULL DEFAULT '[]'",
        "budget_calls INTEGER NOT NULL DEFAULT 0", "calls_used INTEGER NOT NULL DEFAULT 0",
        "paused INTEGER NOT NULL DEFAULT 0", "created_at REAL NOT NULL", "updated_at REAL NOT NULL",
        "run_state TEXT NOT NULL DEFAULT 'ready'", "block_reason TEXT NOT NULL DEFAULT ''",
        "lease_owner TEXT", "lease_until REAL", "method_ref TEXT NOT NULL DEFAULT 'work.v1'",
        "method_prev_ref TEXT NOT NULL DEFAULT ''", "method_revision INTEGER NOT NULL DEFAULT 0",
        "method_prev_revision INTEGER NOT NULL DEFAULT 0", "explore_used INTEGER NOT NULL DEFAULT 0",
    ), ("UNIQUE (brain_id, idempotency_key)",)),
    ("goal_revisions", (
        "goal_id TEXT NOT NULL", "revision INTEGER NOT NULL", "intent_id TEXT NOT NULL",
        "frame_json TEXT NOT NULL", "reason TEXT NOT NULL DEFAULT ''", '"by" TEXT NOT NULL DEFAULT \'\'',
        "created_at REAL NOT NULL"), ("PRIMARY KEY (goal_id, revision)",)),
    ("goal_events", (
        "id INTEGER PRIMARY KEY AUTOINCREMENT", "goal_id TEXT NOT NULL", "revision INTEGER",
        "kind TEXT NOT NULL", "source TEXT NOT NULL DEFAULT ''",
        "message_ref TEXT NOT NULL DEFAULT ''", "payload_json TEXT NOT NULL DEFAULT '{}'",
        '"by" TEXT NOT NULL DEFAULT \'\'', "idempotency_key TEXT", "created_at REAL NOT NULL",
    ), ("UNIQUE (goal_id, idempotency_key)",)),
    ("call_ledger", (
        "id INTEGER PRIMARY KEY AUTOINCREMENT", "brain_id TEXT NOT NULL", "kind TEXT NOT NULL",
        "ref TEXT NOT NULL DEFAULT ''", "status TEXT NOT NULL", "created_at REAL NOT NULL",
        "updated_at REAL NOT NULL"), ()),
    ("actions", (
        "id TEXT PRIMARY KEY", "goal_id TEXT NOT NULL", "revision INTEGER NOT NULL",
        "kind TEXT NOT NULL", "seq INTEGER NOT NULL", "status TEXT NOT NULL", "lease_until REAL",
        "intent_json TEXT NOT NULL DEFAULT '{}'", "receipt_json TEXT NOT NULL DEFAULT '{}'",
        "created_at REAL NOT NULL", "updated_at REAL NOT NULL"),
     ("UNIQUE (goal_id, revision, kind, seq)",)),
    ("assessments", (
        "id INTEGER PRIMARY KEY AUTOINCREMENT", "goal_id TEXT NOT NULL", "revision INTEGER NOT NULL",
        "verdict TEXT NOT NULL", "payload_json TEXT NOT NULL DEFAULT '{}'",
        "created_at REAL NOT NULL"), ()),
    ("evidence_links", (
        "goal_id TEXT NOT NULL", "revision INTEGER NOT NULL", "action_id TEXT NOT NULL DEFAULT ''",
        "evidence_id TEXT NOT NULL", "kind TEXT NOT NULL", "content_hash TEXT NOT NULL DEFAULT ''",
        "created_at REAL NOT NULL"), ("PRIMARY KEY (goal_id, evidence_id)",)),
    ("handoffs", (
        "goal_id TEXT NOT NULL", "revision INTEGER NOT NULL", "message_ref TEXT NOT NULL",
        "owner TEXT NOT NULL", "status TEXT NOT NULL", "created_at REAL NOT NULL",
        "updated_at REAL NOT NULL"), ("PRIMARY KEY (goal_id, revision)",)),
    ("handoff_agents", (
        "goal_id TEXT NOT NULL", "revision INTEGER NOT NULL", "agent_key TEXT NOT NULL",
        "agent_config_version INTEGER NOT NULL", "created_at REAL NOT NULL"),
     ("PRIMARY KEY (goal_id, revision)",)),
    ("source_observations", (
        "goal_id TEXT NOT NULL", "path TEXT NOT NULL", "sha256 TEXT NOT NULL",
        "first_seen_at REAL NOT NULL", "verdict TEXT NOT NULL DEFAULT ''"),
     ("PRIMARY KEY (goal_id, path, sha256)",)),
)
INDEXES = (
    ("goals_open", "goals (brain_id, status, session_id)"),
    ("goal_events_msg", "goal_events (message_ref)"),
    ("goal_events_goal_kind", "goal_events (goal_id, kind, id)"),
    ("actions_goal", "actions (goal_id, created_at)"),
    ("actions_goal_kind", "actions (goal_id, kind, revision, created_at)"),
    ("assessments_goal_rev", "assessments (goal_id, revision, id)"),
    ("evidence_links_goal_rev", "evidence_links (goal_id, revision, kind)"),
)


def ensure_schema(conn):
    """Make sure every table, column and index exists. Safe to repeat; changes no row."""
    for name, columns, limits in TABLES:
        conn.execute("CREATE TABLE IF NOT EXISTS %s (%s)" % (name, ", ".join(columns + limits)))
        present = {row[1] for row in conn.execute("PRAGMA table_info(%s)" % name)}
        for column in columns:
            if column.split()[0].strip('"') not in present:
                conn.execute("ALTER TABLE %s ADD COLUMN %s" % (name, column))
    for name, target in INDEXES:
        conn.execute("CREATE INDEX IF NOT EXISTS %s ON %s" % (name, target))


def rows(conn, sql, args=()):
    """Dictionaries whatever row factory the caller's connection uses."""
    cursor = conn.execute(sql, args)
    names = [item[0] for item in cursor.description]
    return [dict(zip(names, tuple(row))) for row in cursor]


def one(conn, sql, args=()):
    found = rows(conn, sql, args)
    return found[0] if found else None


def insert(conn, table, **values):
    names = ", ".join('"%s"' % name for name in values)
    marks = ", ".join("?" * len(values))
    return conn.execute("INSERT INTO %s (%s) VALUES (%s)" % (table, names, marks),
                        tuple(values.values())).lastrowid


def in_chunks(items):
    items = list(items)
    for start in range(0, len(items), CHUNK):
        part = items[start:start + CHUNK]
        yield part, ",".join("?" * len(part))


def new_id(prefix):
    return "%s_%s" % (prefix, secrets.token_hex(8))


class GoalStore:
    def __init__(self, ports):
        self.p = ports

    # ------------------------------------------------------------ reading

    def _finish(self, conn, found):
        """Add the frame and the assistant to raw goal rows, with two queries per 900 rows."""
        agents, frames = {}, {}
        for part, marks in in_chunks([goal["id"] for goal in found]):
            agents.update(self.p.switch.agents_of(conn, part) or {})
            for row in rows(conn, "SELECT r.goal_id, r.intent_id, r.frame_json FROM goal_revisions r "
                                  "JOIN goals g ON g.id = r.goal_id AND g.revision = r.revision "
                                  "WHERE g.id IN (%s)" % marks, part):
                frames[row["goal_id"]] = row
        for goal in found:
            row = frames.get(goal["id"], {})
            goal["frame"] = goal_frame.read(loads(row.get("frame_json")), self.p.tz())
            goal["intent_id"] = row.get("intent_id") or ""
            goal["user_constraints"] = [c for c in loads(goal["user_constraints_json"], list)
                                        if isinstance(c, str)]
            goal["agent_key"] = agents.get(goal["id"]) or ""
            goal["path"] = goal_frame.main_path(goal["frame"])
        return found

    def load(self, conn, goal_id, brain_id=None):
        """The live record, or None. With a brain id, a goal of another brain does not exist."""
        if conn is None:
            return None
        found = rows(conn, "SELECT * FROM goals WHERE id = ?", (str(goal_id),))
        if not found or (brain_id is not None and found[0]["brain_id"] != brain_id):
            return None
        return self._finish(conn, found)[0]

    def get(self, goal_id, brain_id=None):
        with self.p.open_read() as conn:
            return self.load(conn, goal_id, brain_id)

    def brief(self, goal_id):
        """{brain_id, status, revision} for the message-reaction unit, or None."""
        with self.p.open_read() as conn:
            return conn and one(conn, "SELECT brain_id, status, revision FROM goals WHERE id = ?",
                                (str(goal_id),))

    def frame_at(self, conn, goal_id, revision):
        """{frame, intent_id} of exactly that revision, or None."""
        row = one(conn, "SELECT intent_id, frame_json FROM goal_revisions WHERE goal_id = ? "
                        "AND revision = ?", (goal_id, revision))
        return row and {"intent_id": row["intent_id"],
                        "frame": goal_frame.read(loads(row["frame_json"]), self.p.tz())}

    def by_message(self, conn, brain_id, message_ref):
        """The goal this message created in this brain, or None."""
        found = rows(conn, "SELECT * FROM goals WHERE brain_id = ? AND idempotency_key = ?",
                     (brain_id, message_ref)) if conn is not None else []
        return self._finish(conn, found)[0] if found else None

    def touched_by(self, conn, message_ref):
        """[{id, kind}] for every goal the message created or revised; kind created or reframe."""
        out = {}
        for row in rows(conn, "SELECT goal_id, kind FROM goal_events WHERE message_ref = ? AND kind "
                              "IN ('created', 'reframe') ORDER BY id", (message_ref,)):
            out.setdefault(row["goal_id"], row["kind"])
        return [{"id": goal_id, "kind": kind} for goal_id, kind in out.items()]

    def listed(self, conn, brain_id, session_id="", agent_key="", unassigned=False,
               limit=OPEN_CARDS, still_open=True):
        """Goals of a brain, latest change first. Only the ones returned are read in full."""
        if conn is None:
            return []
        sql, args = "SELECT * FROM goals WHERE brain_id = ?", [brain_id]
        sql += " AND status = 'active'" if still_open else " AND status <> 'active'"
        if session_id:
            sql, args = sql + " AND session_id = ?", args + [session_id]
        found = rows(conn, sql + " ORDER BY updated_at DESC, id DESC", args)
        if agent_key or unassigned:
            agents = {}
            for part, _ in in_chunks([goal["id"] for goal in found]):
                agents.update(self.p.switch.agents_of(conn, part) or {})
            found = [goal for goal in found if (agents.get(goal["id"]) or "") == agent_key]
        return self._finish(conn, found if limit is None else found[:limit])

    def agent_goals(self, brain_id, agent_key, closed_limit):
        """Lines for the assistant's Work tab: every open goal first, then a few closed ones."""
        with self.p.open_read() as conn:
            if conn is None:
                return []
            found = self.listed(conn, brain_id, agent_key=agent_key, limit=None)
            found += self.listed(conn, brain_id, agent_key=agent_key, limit=closed_limit,
                                 still_open=False)
            role = {goal["id"]: "owner" for goal in found}
            for goal_id in self.p.legacy.reviewed_by(conn, brain_id, agent_key):
                goal = None if goal_id in role else self.load(conn, goal_id, brain_id)
                if goal:
                    role[goal_id] = "reviewer"
                    found.append(goal)
            found.sort(key=lambda g: (g["status"] != "active", -g["updated_at"]))
            closed = [g for g in found if g["status"] != "active"][closed_limit:]
            extra = {g["id"] for g in closed}
            found = [g for g in found if g["id"] not in extra]
            ids = [g["id"] for g in found]
            removed, stuck = set(), set()
            for part, marks in in_chunks(ids):
                removed.update(self.p.legacy.review_removed(conn, part))
                stuck.update(row["goal_id"] for row in rows(
                    conn, "SELECT DISTINCT goal_id FROM goal_events WHERE kind = 'expired' "
                          "AND goal_id IN (%s)" % marks, part))

        def why(goal):
            if goal["status"] == "active" and goal["paused"]:
                return "review_removed" if goal["id"] in removed else "paused"
            return "stuck_closed" if goal["status"] == "cancelled" and goal["id"] in stuck else ""

        keep = ("id", "status", "run_state", "block_reason", "revision", "request_ref", "session_id",
                "updated_at")
        return [dict({name: goal[name] for name in keep}, paused=bool(goal["paused"]),
                     understanding=goal["frame"]["understanding"], role=role[goal["id"]],
                     reason_code=why(goal)) for goal in found]

    def agent_of(self, goal_id):
        with self.p.open_read() as conn:
            return (self.p.switch.agents_of(conn, [goal_id]).get(goal_id) or "") if conn else ""

    # ------------------------------------------------------------ writing, inside the caller's write

    def add_event(self, conn, goal_id, kind, payload=None, by="host", revision=None, source="host",
                  key=None, message_ref=""):
        """(event id, duplicate). The same key again gives the first event back."""
        if key:
            old = one(conn, "SELECT id FROM goal_events WHERE goal_id = ? AND idempotency_key = ?",
                      (goal_id, key))
            if old:
                return old["id"], True
        return insert(conn, "goal_events", goal_id=goal_id, revision=revision, kind=kind,
                      source=source, message_ref=message_ref, payload_json=dumps(payload or {}),
                      by=by, idempotency_key=key or None, created_at=self.p.now()), False

    def set_state(self, conn, goal, run_state, reason="", by="host"):
        """Move an open goal to a state, only while it is still at this revision.
        Returns "" when that is no longer so, "same" when nothing changed, else "changed"."""
        now = one(conn, "SELECT run_state, block_reason FROM goals WHERE id = ? AND revision = ? "
                        "AND status = 'active'", (goal["id"], goal["revision"]))
        if not now:
            return ""
        goal["run_state"], goal["block_reason"] = run_state, reason
        if (now["run_state"], now["block_reason"]) == (run_state, reason):
            return "same"
        conn.execute("UPDATE goals SET run_state = ?, block_reason = ?, updated_at = ? WHERE id = ?",
                     (run_state, reason, self.p.now(), goal["id"]))
        self.add_event(conn, goal["id"], "run." + run_state, {"reason": reason}, by, goal["revision"])
        return "changed"

    def close(self, conn, goal, status, by="host", payload=None, key=None):
        """End a goal, only while it is open and (for the host) still at this revision."""
        sql, args = "", [status, self.p.now(), goal["id"]]
        if by == "host":
            sql, args = " AND revision = ?", args + [goal["revision"]]
        done = conn.execute("UPDATE goals SET status = ?, run_state = 'dormant', block_reason = '', "
                            "updated_at = ? WHERE id = ? AND status = 'active'" + sql, args).rowcount
        if done:
            self.add_event(conn, goal["id"], status, payload, by, goal["revision"],
                           "host" if by == "host" else "owner", key)
            self.p.pulse.clear(conn, goal["id"])
            self.p.method.close(conn, goal["id"], None, "goal_closed")
            goal.update(status=status, run_state="dormant", block_reason="")
        return bool(done)

    def link_evidence(self, conn, goal, revision, evidence_id, kind, content_hash, action_id=""):
        if evidence_id:
            conn.execute(
                "INSERT OR IGNORE INTO evidence_links (goal_id, revision, action_id, evidence_id, "
                "kind, content_hash, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (goal["id"], revision, action_id, evidence_id, kind, content_hash, self.p.now()))
