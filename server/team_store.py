"""The team store: teams, members, log and owner-set limits. SQL only, no rules."""
import json
import time

import team_caps
from team_db import Db, ensure_table

TEAMS = [
    ("team_id", "TEXT PRIMARY KEY"), ("brain_id", "TEXT NOT NULL"), ("name", "TEXT NOT NULL"),
    ("description", "TEXT NOT NULL DEFAULT ''"), ("session_id", "TEXT NOT NULL"),
    ("leader_key", "TEXT"), ("leader_mode", "TEXT NOT NULL DEFAULT 'limited'"),
    ("status", "TEXT NOT NULL DEFAULT 'active'"), ("caps_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("created_at", "REAL NOT NULL"), ("updated_at", "REAL NOT NULL"), ("pinned_at", "REAL"),
    ("created_by", "TEXT NOT NULL DEFAULT 'owner'"), ("avatar_image", "TEXT NOT NULL DEFAULT ''"),
    ("client_req_id", "TEXT"), ("tags_json", "TEXT NOT NULL DEFAULT '[]'"), ("owner_at", "REAL"),
    ("read_at", "REAL"), ("muted", "INTEGER NOT NULL DEFAULT 0"),
    ("work_mode", "TEXT NOT NULL DEFAULT 'gated'"),
]
MEMBERS = [
    ("team_id", "TEXT NOT NULL"), ("agent_key", "TEXT NOT NULL"),
    ("slug_at_join", "TEXT NOT NULL DEFAULT ''"), ("role", "TEXT NOT NULL DEFAULT 'member'"),
    ("status", "TEXT NOT NULL DEFAULT 'active'"),
    ("managed_by_team", "INTEGER NOT NULL DEFAULT 0"), ("joined_at", "REAL NOT NULL"),
    ("left_at", "REAL"), ("identity_json", "TEXT"),
]
EVENTS = [
    ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"), ("team_id", "TEXT NOT NULL"),
    ("kind", "TEXT NOT NULL"), ("by", "TEXT NOT NULL DEFAULT ''"),
    ("before_json", "TEXT NOT NULL DEFAULT '{}'"), ("after_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("created_at", "REAL NOT NULL"),
]
CAP_SETTINGS = [
    ("team_id", "TEXT NOT NULL"), ("cap", "TEXT NOT NULL"), ("set_at", "REAL NOT NULL"),
    ("event_id", "INTEGER NOT NULL DEFAULT 0"),
]
# Rows of a deleted team that other parts keep in this file.
FOLLOWERS = ("team_steps", "team_turns", "agent_busy", "team_replies", "team_reactions",
             "team_reaction_log", "team_authority")
OWN = ("team_cap_settings", "team_events", "team_members", "teams")
BACKUPS = (
    {"suffix": ".pre-gate", "table": "teams", "column": "work_mode"},
    {"suffix": ".pre-acceptance", "table": "teams", "new_table": "team_cap_settings"},
)


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


def loads(text, default):
    """Stored JSON of the same type as `default`, or `default` when it is damaged."""
    try:
        value = json.loads(text) if text else default
    except (TypeError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def as_team(row):
    team = {key: row[key] for key in row.keys() if key not in ("caps_json", "tags_json")}
    team.pop("client_req_id", None)
    team["caps"] = team_caps.effective(team_caps.stored(row["caps_json"]))
    team["tags"] = [tag for tag in loads(row["tags_json"], []) if isinstance(tag, str)]
    team["muted"] = bool(row["muted"])
    return team


def as_member(row):
    member = {key: row[key] for key in row.keys() if key != "identity_json"}
    member["identity"] = loads(row["identity_json"], {}) or None
    return member


def as_event(row):
    return {"id": row["id"], "team_id": row["team_id"], "kind": row["kind"], "by": row["by"],
            "before": loads(row["before_json"], {}), "after": loads(row["after_json"], {}),
            "created_at": row["created_at"]}


class TeamStore:
    def __init__(self, path, now=time.time):
        self.now = now
        self.db = Db(path, self._migrate, BACKUPS)
        self.exists = self.db.exists
        self.write = self.db.write
        self.close = self.db.close

    def _migrate(self, con):
        added = ensure_table(con, "teams", TEAMS)
        if "read_at" in added:  # teams older than the unread badge count as read
            con.execute("UPDATE teams SET read_at=?", (self.now(),))
        ensure_table(con, "team_members", MEMBERS, "PRIMARY KEY (team_id, agent_key)")
        ensure_table(con, "team_events", EVENTS)
        ensure_table(con, "team_cap_settings", CAP_SETTINGS, "PRIMARY KEY (team_id, cap)")
        for statement in (
                "INDEX IF NOT EXISTS teams_brain ON teams(brain_id, updated_at)",
                "UNIQUE INDEX IF NOT EXISTS teams_client_req ON teams(brain_id, client_req_id)"
                " WHERE client_req_id IS NOT NULL",
                "INDEX IF NOT EXISTS team_members_agent ON team_members(agent_key, status)",
                "INDEX IF NOT EXISTS team_events_team ON team_events(team_id, id)"):
            con.execute("CREATE " + statement)

    # ---- teams

    def get(self, team_id):
        row = self.db.one("SELECT * FROM teams WHERE team_id=?", (team_id,))
        return as_team(row) if row else None

    def by_session(self, session_id):
        row = self.db.one("SELECT * FROM teams WHERE session_id=?", (session_id,))
        return as_team(row) if row else None

    def by_request(self, brain_id, request_id):
        row = self.db.one("SELECT * FROM teams WHERE brain_id=? AND client_req_id=?",
                          (brain_id, request_id)) if request_id else None
        return as_team(row) if row else None

    def all_open(self):
        """Every team of every brain that is not archived."""
        return [as_team(row) for row in self.db.all(
            "SELECT * FROM teams WHERE status!='archived' ORDER BY updated_at DESC, rowid DESC")]

    def of_brain(self, brain_id, archived=False):
        extra = "" if archived else " AND status!='archived'"
        return [as_team(row) for row in self.db.all(
            f"SELECT * FROM teams WHERE brain_id=?{extra} ORDER BY updated_at DESC, rowid DESC",
            (brain_id,))]

    def page(self, brain_id, before, limit):
        """One page of the list and the cursor of the next one.

        The cursor is the time of the last team shown. When the page ends between
        teams of the very same time it is minus the row number instead, so that no
        team is skipped and no page grows.
        """
        base = "SELECT rowid AS row_no, * FROM teams WHERE brain_id=? AND status!='archived' AND "
        pinned = [] if before is not None else self.db.all(
            base + "pinned_at IS NOT NULL ORDER BY pinned_at DESC, rowid DESC", (brain_id,))
        where, args = "pinned_at IS NULL", [brain_id]
        if before is not None and before < 0:
            mark = self.db.one("SELECT updated_at FROM teams WHERE rowid=?", (int(-before),))
            if mark:  # gone meanwhile: start again, repeating beats losing teams
                where += " AND (updated_at<? OR (updated_at=? AND rowid<?))"
                args += [mark[0], mark[0], int(-before)]
        elif before is not None:
            where += " AND updated_at<?"
            args.append(before)
        rows = self.db.all(f"{base}{where} ORDER BY updated_at DESC, rowid DESC LIMIT ?",
                           (*args, limit + 1))
        cursor = None
        if len(rows) > limit:
            last = rows[limit - 1]
            tie = rows[limit]["updated_at"] == last["updated_at"]
            cursor = -last["row_no"] if tie else last["updated_at"]
        teams = [as_team(row) for row in [*pinned, *rows[:limit]]]
        for team in teams:
            del team["row_no"]
        return teams, cursor

    def touch(self, team_id):
        """Something new happened in the team: move it up the list, without a log line."""
        with self.write() as con:
            con.execute("UPDATE teams SET updated_at=? WHERE team_id=?", (self.now(), team_id))

    # ---- members

    def members(self, team_id, gone=False):
        extra = "" if gone else " AND status='active'"
        return [as_member(row) for row in self.db.all(
            f"SELECT * FROM team_members WHERE team_id=?{extra} ORDER BY joined_at, rowid",
            (team_id,))]

    def members_of_brain(self, brain_id):
        return [as_member(row) for row in self.db.all(
            "SELECT m.* FROM team_members m JOIN teams t ON t.team_id=m.team_id"
            " WHERE t.brain_id=? ORDER BY m.joined_at, m.rowid", (brain_id,))]

    def member(self, team_id, agent_key):
        row = self.db.one("SELECT * FROM team_members WHERE team_id=? AND agent_key=?",
                          (team_id, agent_key))
        return as_member(row) if row else None

    def is_active(self, team_id, agent_key):
        member = self.member(team_id, agent_key)
        return bool(member and member["status"] == "active")

    def teams_of(self, agent_key):
        """Ids of the teams the agent is active in."""
        return {row[0] for row in self.db.all(
            "SELECT team_id FROM team_members WHERE agent_key=? AND status='active'",
            (agent_key,))}

    def teams_ever(self, agent_keys):
        """For each agent, the open teams it is or was in, newest first; one read for all."""
        found = {key: [] for key in agent_keys}
        for row in self.db.all(
                "SELECT m.agent_key AS member_key, t.* FROM team_members m"
                " JOIN teams t ON t.team_id=m.team_id WHERE t.status!='archived'"
                " ORDER BY t.updated_at DESC, t.rowid DESC"):
            if row["member_key"] in found:
                team = as_team(row)
                del team["member_key"]
                found[row["member_key"]].append(team)
        return found

    def save_identities(self, snapshots):
        """Refresh the name and picture kept for a key, in every team that has it."""
        with self.write() as con:
            con.executemany("UPDATE team_members SET identity_json=? WHERE agent_key=?",
                            [(dumps(snap), key) for key, snap in snapshots.items()])

    # ---- log

    def add_event(self, team_id, kind, by="", before=None, after=None):
        with self.write() as con:
            return con.execute(
                "INSERT INTO team_events(team_id, kind, by, before_json, after_json, created_at)"
                " VALUES(?,?,?,?,?,?)",
                (team_id, kind, by, dumps(before or {}), dumps(after or {}), self.now())).lastrowid

    def events(self, team_id, limit=50):
        return [as_event(row) for row in self.db.all(
            "SELECT * FROM team_events WHERE team_id=? ORDER BY id DESC LIMIT ?",
            (team_id, limit))]

    def latest_event_id(self, team_id):
        row = self.db.one("SELECT MAX(id) FROM team_events WHERE team_id=?", (team_id,))
        return (row and row[0]) or 0

    def _about(self, team_id, kind, task_id):
        """Every line of one kind about one job, newest first, however long the log is."""
        for row in self.db.all("SELECT * FROM team_events WHERE team_id=? AND kind=?"
                               " ORDER BY id DESC", (team_id, kind)):
            event = as_event(row)
            if event["after"].get("task_id") == task_id:
                yield event

    def last_event(self, team_id, kind, task_id):
        return next(self._about(team_id, kind, task_id), None)

    def was_reminded(self, team_id, task_id, blocked_at):
        return any(event["after"].get("blocked_at") == blocked_at
                   for event in self._about(team_id, "blocked_reminder", task_id))

    # ---- limits

    def owner_caps(self, team_id, after_event=None):
        """Limits the owner chose: {name: {set_at, event_id}}, or only those set after a line."""
        return {row["cap"]: {"set_at": row["set_at"], "event_id": row["event_id"]}
                for row in self.db.all("SELECT * FROM team_cap_settings WHERE team_id=?",
                                       (team_id,))
                if after_event is None or row["event_id"] > after_event}
