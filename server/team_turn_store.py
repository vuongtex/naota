"""team_turns and agent_busy: who may run, who holds an assistant, what a turn cost."""

import json

from team_room_db import marks

LEASE_S = 900
OPEN = "('reserved', 'running')"


def hold_key(agent_key, team_id, whole=False):
    return agent_key if whole else f"{agent_key}#{team_id}"


class TurnStore:
    def __init__(self, kit):
        self.db, self.now, self.process = kit.db, kit.now, kit.process

    # the ledger of turns

    def reserve(self, turn_id, team_id, agent_key, role, task_id=None, step_id=None, task_cap=None, day_cap=None,
                day_start=0.0, leader=False):
        """Count and take a place in one transaction. Returns (blocking cap or "", authority id)."""
        with self.db.write() as con:
            def used(where, *args):
                return con.execute(f"SELECT COUNT(*) FROM team_turns WHERE status != 'refunded' AND {where}", args).fetchone()[0]
            if task_id and task_cap is not None and used("task_id = ?", task_id) >= task_cap:
                return "task_turns", None
            if day_cap is not None and used("team_id = ? AND created_at >= ?", team_id, day_start) >= day_cap:
                return "daily_turns", None
            authority = self._authority(con, team_id, agent_key) if leader else None
            con.execute("""INSERT INTO team_turns (turn_id, team_id, agent_key, role, task_id, step_id, created_at, authority_id)
                VALUES (?,?,?,?,?,?,?,?)""", (turn_id, team_id, agent_key, role, task_id, step_id, self.now(), authority))
        return "", authority

    @staticmethod
    def _authority(con, team_id, agent_key):
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='team_authority'").fetchone():
            return None
        row = con.execute("SELECT id, leader_key FROM team_authority WHERE team_id = ? AND revoked_at IS NULL "
                          "ORDER BY id DESC LIMIT 1", (team_id,)).fetchone()
        return row["id"] if row and row["leader_key"] == agent_key else None

    def start(self, turn_id, engine, model):
        now = self.now()
        self.db.change("UPDATE team_turns SET status = 'running', engine = ?, model = ?, engine_at = COALESCE(engine_at, ?) "
                       "WHERE turn_id = ? AND settled_at IS NULL", (engine, model, now, turn_id))
        return now

    def settle(self, turn_id, status, tokens_in=None, tokens_out=None, cost_usd=None):
        return self.db.change(
            "UPDATE team_turns SET status = ?, tokens_in = ?, tokens_out = ?, cost_usd = ?, settled_at = ? "
            "WHERE turn_id = ? AND settled_at IS NULL", (status, tokens_in, tokens_out, cost_usd, self.now(), turn_id)) > 0

    def refund(self, turn_id, never_called=False):
        """Give the place back; true only the one time it really happens.

        never_called: the caller knows the model was not reached even if the start was already written.
        """
        only = "" if never_called else " AND engine_at IS NULL"
        return self.db.change("UPDATE team_turns SET status = 'refunded', settled_at = ? "
                              f"WHERE turn_id = ? AND settled_at IS NULL{only}", (self.now(), turn_id)) > 0

    def commit_lessons(self, turn_id):
        return self.db.change("UPDATE team_turns SET committed_at = ? WHERE turn_id = ? AND committed_at IS NULL",
                              (self.now(), turn_id)) > 0

    def undo_commit(self, turn_id):
        self.db.change("UPDATE team_turns SET committed_at = NULL WHERE turn_id = ?", (turn_id,))

    # reading, also for the server-wide ledger to reconcile against

    def get(self, turn_id):
        return self.db.row("SELECT * FROM team_turns WHERE turn_id = ?", (turn_id,))

    def created_after(self, at, turn_id, until, limit=2000):
        return self.db.rows("SELECT * FROM team_turns WHERE (created_at, turn_id) > (?, ?) AND created_at <= ? "
                            "ORDER BY created_at, turn_id LIMIT ?", (at, turn_id, until, max(1, min(2000, limit))))

    def open_turns(self):
        return self.db.rows(f"SELECT * FROM team_turns WHERE status IN {OPEN} ORDER BY created_at")

    def settled_across(self, moment):
        """Created before the moment, settled after it."""
        return self.db.rows("SELECT * FROM team_turns WHERE settled_at > ? AND created_at < ? ORDER BY settled_at", (moment, moment))

    def settled_since(self, moment):
        return self.db.rows("SELECT * FROM team_turns WHERE settled_at >= ? ORDER BY settled_at", (moment,))

    def recent(self, team_id, since=0.0, limit=500):
        return self.db.rows("SELECT * FROM team_turns WHERE team_id = ? AND created_at >= ? "
                            "ORDER BY created_at DESC, turn_id DESC LIMIT ?", (team_id, since, limit))

    def used_today(self, team_id, day_start):
        return self.db.rows("SELECT COUNT(*) n FROM team_turns WHERE team_id = ? AND created_at >= ? AND status != 'refunded'",
                            (team_id, day_start))[0]["n"] if self.db.exists() else 0

    def used_by_task(self, task_id):
        row = self.db.row("SELECT COUNT(*) n FROM team_turns WHERE task_id = ? AND status != 'refunded'", (task_id,))
        return row["n"] if row else 0

    def last_of_step(self, task_id, step_id):
        return self.db.row("SELECT * FROM team_turns WHERE task_id = ? AND step_id = ? ORDER BY created_at DESC, turn_id DESC LIMIT 1",
                           (task_id, step_id))

    # holding an assistant

    def take(self, agent_key, team_id, turn_id, whole=False):
        """None when the assistant is now held for this turn, otherwise the row in the way."""
        key, now = hold_key(agent_key, team_id, whole), self.now()
        with self.db.write() as con:
            # '#' and '$' are neighbours, so this range is exactly "<agent>#...".
            clash = "(agent_key = ? OR (agent_key >= ? AND agent_key < ?))" if whole else "agent_key IN (?, ?)"
            args = (agent_key, agent_key + "#", agent_key + "$") if whole else (agent_key, key)
            row = con.execute(f"SELECT * FROM agent_busy WHERE {clash} AND lease_until > ? AND turn_id != ? LIMIT 1",
                              args + (now, turn_id)).fetchone()
            if row:
                return dict(row, whole=row["agent_key"] == agent_key)
            con.execute("INSERT OR REPLACE INTO agent_busy (agent_key, team_id, turn_id, lease_until) VALUES (?,?,?,?)",
                        (key, team_id, turn_id, now + LEASE_S))
        return None

    def renew(self, agent_key, team_id, turn_id, whole=False):
        """False only when somebody else holds the assistant now."""
        return self.take(agent_key, team_id, turn_id, whole) is None

    def release(self, agent_key, team_id, turn_id, whole=False):
        self.db.change("DELETE FROM agent_busy WHERE agent_key = ? AND turn_id = ?",
                       (hold_key(agent_key, team_id, whole), turn_id))

    def holds(self):
        """{agent key: [row]} of everything held now."""
        found = {}
        for row in self.db.rows("SELECT * FROM agent_busy WHERE lease_until > ?", (self.now(),)):
            agent_key, split, _ = row["agent_key"].partition("#")
            found.setdefault(agent_key, []).append(dict(row, whole=not split))
        return found

    def free_dead_holds(self, dead):
        rows = [row["turn_id"] for row in self.db.rows("SELECT turn_id FROM agent_busy") if dead(row["turn_id"])]
        if rows:
            self.db.change(f"DELETE FROM agent_busy WHERE turn_id IN ({marks(rows)})", rows)


REPLY_OPEN = "('queued', 'running')"


class ReplyStore:
    """team_replies: one row per person who owes the owner an answer to a message."""

    def __init__(self, kit):
        self.db, self.now, self.process = kit.db, kit.now, kit.process

    def add(self, team_id, message_id, keys, status="queued", reason="", detail=""):
        """Create missing rows; returns {agent key: turn id} for the rows this call created."""
        now, mine = self.now(), {}
        with self.db.write() as con:
            seq = con.execute("SELECT COALESCE(MAX(seq) + 1, 0) FROM team_replies WHERE team_id = ? AND message_id = ?",
                              (team_id, message_id)).fetchone()[0]
            for key in keys:
                turn_id = self.process.turn_id() if status == "queued" else None
                made = con.execute(
                    "INSERT OR IGNORE INTO team_replies (team_id, message_id, agent_key, seq, status, reason, detail, turn_id, "
                    "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (team_id, message_id, key, seq, status, reason, detail, turn_id, now, now)).rowcount
                if made:
                    mine[key], seq = turn_id, seq + 1
        return mine

    def update(self, turn_id, team_id, message_id, agent_key, only=REPLY_OPEN, **fields):
        """Change a row only while it still belongs to this try."""
        fields["updated_at"] = self.now()
        sets = ", ".join(f"{name} = ?" for name in fields)
        return self.db.change(
            f"UPDATE team_replies SET {sets} WHERE team_id = ? AND message_id = ? AND agent_key = ? AND turn_id = ? "
            f"AND status IN {only}", (*fields.values(), team_id, message_id, agent_key, turn_id)) > 0

    def again(self, row, stale_s):
        """Start the next try if the row failed or waited too long. Returns the new turn id or None."""
        turn_id, now = self.process.turn_id(), self.now()
        # Waiting for a busy assistant shows as running, but nothing has started yet.
        won = self.db.change(
            "UPDATE team_replies SET status = 'queued', reason = '', detail = '', attempt = attempt + 1, turn_id = ?, "
            "result_msg_id = NULL, engine = '', model = '', updated_at = ? "
            "WHERE team_id = ? AND message_id = ? AND agent_key = ? AND attempt = ? "
            "AND (status = 'error' OR ((status = 'queued' OR (status = 'running' AND reason = 'waiting_busy')) AND CASE attempt WHEN 1 THEN created_at ELSE updated_at END <= ?))",
            (turn_id, now, row["team_id"], row["message_id"], row["agent_key"], row["attempt"], now - stale_s))
        return turn_id if won else None

    def close_row(self, row, status, reason, detail=""):
        """Close a row nobody is running; the try number guards against a race."""
        return self.db.change(
            "UPDATE team_replies SET status = ?, reason = ?, detail = ?, updated_at = ? WHERE team_id = ? AND message_id = ? "
            "AND agent_key = ? AND attempt = ? AND status = ?",
            (status, reason, detail, self.now(), row["team_id"], row["message_id"], row["agent_key"], row["attempt"], row["status"])) > 0

    def get(self, team_id, message_id, agent_key):
        return self.db.row("SELECT * FROM team_replies WHERE team_id = ? AND message_id = ? AND agent_key = ?",
                           (team_id, message_id, agent_key))

    def of(self, team_id, message_ids):
        found = {}
        if message_ids:
            for row in self.db.rows(f"SELECT * FROM team_replies WHERE team_id = ? AND message_id IN ({marks(message_ids)}) "
                                    "ORDER BY message_id, seq", (team_id, *message_ids)):
                found.setdefault(row["message_id"], []).append(row)
        return found

    def open_rows(self):
        return self.db.rows(f"SELECT * FROM team_replies WHERE status IN {REPLY_OPEN} ORDER BY created_at, seq")


STEP_OPEN = ("queued", "held", "running", "waiting", "waiting_owner")


class StepStore:
    """team_steps: every step of every job."""

    def __init__(self, kit):
        self.db, self.now = kit.db, kit.now

    @staticmethod
    def read(row):
        def listed(text, empty):
            try:
                value = json.loads(text) if text else empty
            except ValueError:
                value = empty
            return value if isinstance(value, list) else empty
        row = dict(row)
        row["input_refs"] = [n for n in listed(row.pop("input_refs_json"), []) if isinstance(n, int)]
        row["after"] = listed(row.pop("after_json"), None)
        return row

    def insert(self, con, new_id, task_id, team_id, spec, revision):
        seq = con.execute("SELECT COALESCE(MAX(seq), 0) + 1 FROM team_steps WHERE task_id = ?", (task_id,)).fetchone()[0]
        after, now = spec.get("after"), self.now()
        con.execute(
            "INSERT INTO team_steps (step_id, task_id, team_id, seq, kind, agent_key, job_revision, brief, input_refs_json, status, "
            "parent_step, note, part, after_json, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (new_id, task_id, team_id, seq, spec["kind"], spec["agent"], revision, str(spec.get("brief") or "")[:8000],
             json.dumps(list(spec.get("inputs") or [])), "held" if spec.get("held") else "queued", spec.get("parent"),
             str(spec.get("note") or "")[:TEXT_KEEP], str(spec.get("part") or "")[:40],
             None if after is None else json.dumps(list(after), ensure_ascii=False), now, now))

    def update(self, step_id, only=(), **fields):
        if "input_refs" in fields:
            fields["input_refs_json"] = json.dumps(fields.pop("input_refs"))
        if "note" in fields:
            fields["note"] = str(fields["note"])[:TEXT_KEEP]
        fields["updated_at"] = self.now()
        sets = ", ".join(f"{name} = ?" for name in fields)
        where = f" AND status IN ({marks(only)})" if only else ""
        return self.db.change(f"UPDATE team_steps SET {sets} WHERE step_id = ?{where}", (*fields.values(), step_id, *only)) > 0

    def cancel_open(self, task_id, before_revision=None, but=()):
        rows = [s for s in self.of_task(task_id) if s["status"] in STEP_OPEN and s["step_id"] not in but
                and (before_revision is None or s["job_revision"] < before_revision)]
        for step in rows:
            self.update(step["step_id"], only=STEP_OPEN, status="cancelled")
        return rows

    def get(self, step_id):
        row = self.db.row("SELECT * FROM team_steps WHERE step_id = ?", (step_id,))
        return self.read(row) if row else None

    def of_task(self, task_id):
        return [self.read(r) for r in self.db.rows("SELECT * FROM team_steps WHERE task_id = ? ORDER BY seq", (task_id,))]

    def of_tasks(self, task_ids):
        """{task id: steps}, a few reads whatever the number of jobs."""
        found, task_ids = {}, list(task_ids)
        for at in range(0, len(task_ids), 500):  # SQLite allows at least 999 slots in one statement
            part = task_ids[at:at + 500]
            for row in self.db.rows(f"SELECT * FROM team_steps WHERE task_id IN ({marks(part)}) ORDER BY task_id, seq", part):
                found.setdefault(row["task_id"], []).append(self.read(row))
        return found

    def running_in(self, team_id):
        return [self.read(r) for r in self.db.rows(
            "SELECT * FROM team_steps WHERE team_id = ? AND status = 'running' ORDER BY created_at", (team_id,))]

    def created_between(self, team_id, start, end, limit=400):
        return [self.read(r) for r in self.db.rows(
            "SELECT * FROM team_steps WHERE team_id = ? AND created_at >= ? AND created_at < ? ORDER BY created_at, seq LIMIT ?",
            (team_id, start, end, max(1, min(400, limit))))]


TEXT_KEEP = 1000
