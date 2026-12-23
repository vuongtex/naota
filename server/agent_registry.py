"""Lasting identity of each agent, its Auto switch, and the one gate every
self-running path asks."""
import logging
import uuid

from agent_roster import CORE, brain_present, has_file
from goal_base import (AGENT_STATE, CHANGED, HOST, INVALID, NOT_FOUND, Refused, batches,
                             clock, has_table, marks, open_json, require_owner, to_json)

log = logging.getLogger(__name__)

ALIVE = "status IN ('active','missing')"
# Why a goal may be stuck on its agent; assigning one clears these.
AGENT_BLOCKS = ("unassigned", "feature_off", "agent_off", "agent_missing", "agent_retired")

_TABLES = (
    """CREATE TABLE IF NOT EXISTS resonance_agents(
        agent_key TEXT PRIMARY KEY, brain_id TEXT NOT NULL, slug TEXT NOT NULL,
        status TEXT NOT NULL, enabled INTEGER NOT NULL DEFAULT 0,
        config_version INTEGER NOT NULL DEFAULT 1,
        created_at REAL NOT NULL, updated_at REAL NOT NULL)""",
    """CREATE UNIQUE INDEX IF NOT EXISTS resonance_agents_live
        ON resonance_agents(brain_id, slug) WHERE status IN ('active','missing')""",
    """CREATE TABLE IF NOT EXISTS resonance_agent_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, agent_key TEXT NOT NULL, brain_id TEXT NOT NULL,
        kind TEXT NOT NULL, by TEXT NOT NULL DEFAULT '', version_before INTEGER,
        version_after INTEGER, payload_json TEXT NOT NULL DEFAULT '{}', created_at REAL)""",
    """CREATE INDEX IF NOT EXISTS resonance_agent_events_key
        ON resonance_agent_events(agent_key, id)""",
    """CREATE TABLE IF NOT EXISTS session_agents(
        session_id TEXT PRIMARY KEY, brain_id TEXT NOT NULL, agent_key TEXT NOT NULL,
        by TEXT NOT NULL DEFAULT '', created_at REAL)""",
    """CREATE TABLE IF NOT EXISTS goal_agents(
        goal_id TEXT PRIMARY KEY, brain_id TEXT NOT NULL, agent_key TEXT NOT NULL,
        by TEXT NOT NULL DEFAULT '', created_at REAL)""",
    "CREATE INDEX IF NOT EXISTS goal_agents_key ON goal_agents(agent_key)",
)


def as_agent(row):
    return dict(row, enabled=bool(row["enabled"])) if row else None


def add_event(conn, agent, kind, by, now, before, after, **payload):
    conn.execute(
        "INSERT INTO resonance_agent_events(agent_key,brain_id,kind,by,version_before,"
        "version_after,payload_json,created_at) VALUES(?,?,?,?,?,?,?,?)",
        (agent["agent_key"], agent["brain_id"], kind, by, before, after, to_json(payload), now))


class AgentRegistry:
    """`book` is the WakeBook. `pulse_seconds(tier)` and `pulse_start` describe the
    pulse tiers. `sync_rights(conn, goal_id)` refreshes file rights after an assignment."""

    def __init__(self, store, book, pulse_start, pulse_seconds, sync_rights=None):
        self.store, self.book = store, book
        self.pulse_start, self.pulse_seconds = pulse_start, pulse_seconds
        self.sync_rights = sync_rights or (lambda conn, goal_id: None)
        self._listeners = []

    # -- setup

    def prepare(self, conn=None):
        with self.store.writing(conn) as c:
            for sql in _TABLES:
                c.execute(sql)

    def fill_pulse(self, conn=None, now=None):
        """Every key gets its overall pulse row. Run after agent_pulse exists."""
        now = clock(now)
        with self.store.writing(conn) as c:
            c.execute(
                "INSERT INTO agent_pulse(agent_key,context_ref,state,tier,last_change_dir,"
                "resumed_at,updated_at) SELECT a.agent_key,'*',"
                "CASE WHEN a.enabled=1 AND a.status='active' THEN 'awake' ELSE 'off' END,?,0,"
                "CASE WHEN a.enabled=1 AND a.status='active' THEN ? END,? "
                "FROM resonance_agents a WHERE NOT EXISTS(SELECT 1 FROM agent_pulse p "
                "WHERE p.agent_key=a.agent_key AND p.context_ref='*')",
                (self.pulse_start, now, now))

    def on_new_key(self, listener):
        """`listener(brain, slug, agent_key)`, called after the key is committed."""
        self._listeners.append(listener)

    # -- looking up

    def find(self, brain, slug, conn=None):
        return as_agent(self.store.row(
            "SELECT * FROM resonance_agents WHERE brain_id=? AND slug=? AND " + ALIVE,
            (brain, slug), conn))

    def get(self, brain, key, conn=None):
        found = self.get_any(key, conn)
        return found if found and found["brain_id"] == brain else None

    def get_any(self, key, conn=None):
        return as_agent(self.store.row(
            "SELECT * FROM resonance_agents WHERE agent_key=?", (key,), conn))

    def get_many(self, brain, keys):
        found = {}
        if not self.store.exists():
            return found
        with self.store.reading() as c:
            for part in batches(set(keys)):
                for row in self.store.rows(
                        "SELECT * FROM resonance_agents WHERE brain_id=? AND agent_key IN (%s)"
                        % marks(part), [brain] + part, c):
                    found[row["agent_key"]] = as_agent(row)
        return found

    def all(self, brain, retired=False, conn=None):
        sql = "SELECT * FROM resonance_agents WHERE brain_id=?"
        if not retired:
            sql += " AND " + ALIVE
        return [as_agent(r) for r in self.store.rows(
            sql + " ORDER BY slug, created_at", (brain,), conn)]

    def history(self, brain, key):
        rows = self.store.rows("SELECT * FROM resonance_agent_events WHERE brain_id=? "
                               "AND agent_key=? ORDER BY id", (brain, key))
        return [dict(r, payload=open_json(r["payload_json"])) for r in rows]

    def last_on(self, key, context="*"):
        row = self.store.row("SELECT MAX(resumed_at) AS at FROM agent_pulse WHERE agent_key=? "
                             "AND context_ref IN (?,'*')", (key, context))
        return row and row["at"]

    def goal_owner(self, goal_id, conn=None):
        row = self.store.row("SELECT agent_key FROM goal_agents WHERE goal_id=?",
                             (goal_id,), conn)
        return row["agent_key"] if row else ""

    def goals_open(self, brain, conn=None):
        """({agent_key: open goals}, open goals nobody holds)."""
        rows = self.store.rows(
            "SELECT COALESCE(a.agent_key,'') AS k, COUNT(*) AS n FROM goals g "
            "LEFT JOIN goal_agents a ON a.goal_id=g.id "
            "WHERE g.brain_id=? AND g.status='active' GROUP BY k", (brain,), conn)
        counts = {r["k"]: r["n"] for r in rows}
        return counts, counts.pop("", 0)

    # -- the switch

    def set_enabled(self, actor, slug, enabled, conn=None, now=None):
        """Turn Auto on or off by file name. Returns a change: `agent`, `woke`
        (None when nothing needed waking, False when waking failed). With `conn`
        the caller has checked the file and runs `follow_up(change)` after commit."""
        require_owner(actor)
        slug, now = self._slug(slug), clock(now)
        if slug == CORE and not enabled:
            raise Refused(AGENT_STATE, "core_always_on")
        if conn is None:
            if not enabled and not self.store.exists():
                return self._change(None)
            if enabled and not has_file(actor.brain, slug):
                self._note_lost(actor.brain, self.find(actor.brain, slug), now)
                raise Refused(NOT_FOUND, "agent_file_missing", self.find(actor.brain, slug))
        with self.store.writing(conn) as c:
            agent = self.find(actor.brain, slug, c)
            if agent is None:
                change = self._change(
                    self._create(c, actor.brain, slug, True, actor.by, now), new=True
                ) if enabled else self._change(None)
            elif enabled and agent["status"] == "missing":
                if slug != CORE:
                    raise Refused(AGENT_STATE, "agent_missing", agent)
                agent = self._return(c, agent, "restored", HOST, now,
                                     reason="same_origin", origin="")
                change = self._change(agent, wake=True)
            elif agent["enabled"] == bool(enabled):
                change = self._change(agent)
            else:
                agent = self._move(c, agent, "enabled" if enabled else "disabled",
                                   actor.by, now, enabled=int(enabled))
                self._pulse(c, agent["agent_key"], enabled, now)
                change = self._change(agent, wake=bool(enabled))
        return change if conn is not None else self.follow_up(change, now)

    def grant_key(self, actor, slug, reason="team_member", conn=None, now=None):
        """A key without turning Auto on; the living key when there is one."""
        require_owner(actor)
        slug, now = self._slug(slug), clock(now)
        with self.store.writing(conn) as c:
            agent = self.find(actor.brain, slug, c)
            if agent:
                change = self._change(agent)
            else:
                extra = {"reason": reason} if reason else {}
                change = self._change(
                    self._create(c, actor.brain, slug, False, actor.by, now, **extra), new=True)
        return change if conn is not None else self.follow_up(change, now)

    def follow_up(self, change, now=None):
        """The part of a change that belongs after commit: listeners, waking goals."""
        agent = change["agent"]
        if change["new"]:
            for listener in self._listeners:
                try:
                    listener(agent["brain_id"], agent["slug"], agent["agent_key"])
                except Exception:
                    log.exception("new agent listener failed")
        if change["wake"]:
            change["woke"] = self._wake(agent, now)
        return change

    def retire(self, actor, slug, reason="deleted", now=None):
        require_owner(actor)
        if not self.store.exists():
            return None
        with self.store.writing() as c:
            agent = self.find(actor.brain, slug, c)
            return agent and self._move(c, agent, "retired", actor.by, clock(now),
                                        status="retired", enabled=0, reason=reason)

    # -- file gone, file back

    def mark_missing(self, brain, key, now=None):
        if not self.store.exists():
            return None
        with self.store.writing() as c:
            agent = self.get(brain, key, c)
            if agent and agent["status"] == "active":
                agent = self._move(c, agent, "missing", HOST, clock(now), status="missing")
            return agent

    def confirm(self, actor, key, same, now=None):
        """The owner's answer about a file that came back. Returns a change."""
        require_owner(actor)
        now = clock(now)
        agent = self.get(actor.brain, key)
        if agent is None:
            raise Refused(NOT_FOUND, "agent_unknown")
        if agent["status"] == "missing" and not has_file(actor.brain, agent["slug"]):
            raise Refused(AGENT_STATE, "agent_file_missing")
        with self.store.writing() as c:
            agent = self.get(actor.brain, key, c)
            if agent["status"] != "missing":
                raise Refused(AGENT_STATE, "not_waiting", agent)
            if same:
                agent = self._return(c, agent, "confirmed_same", actor.by, now)
                change = self._change(agent, wake=agent["enabled"])
            else:
                self._move(c, agent, "retired", actor.by, now, status="retired", enabled=0,
                           reason="replaced")
                # Listeners stay silent: they would hand old knowledge to a newcomer.
                change = self._change(self._create(c, actor.brain, agent["slug"], False,
                                                   actor.by, now, replaces=key))
        return self.follow_up(change, now)

    def confirm_pack(self, actor, pack, packs, now=None):
        """"Still the same" for every waiting agent whose file is this pack's own."""
        require_owner(actor)
        done = []
        for agent in self.all(actor.brain):
            if pack and agent["status"] == "missing" and packs.get(agent["slug"]) == pack:
                try:
                    done.append(self.confirm(actor, agent["agent_key"], True, now)["agent"])
                except Refused:
                    pass  # someone answered first, or the file left again
        return done

    def reconcile(self, brain, names, packs, now=None):
        """Bring the registry in line with the files. `packs` maps names to the pack
        whose untouched file they are, None when that could not be read.
        Returns (lost, returned)."""
        now, names = clock(now), set(names)
        if not self.store.exists() or (not names and not brain_present(brain)):
            return [], []
        if self._file_moves(brain, names, packs) == []:
            return [], []  # the usual case costs no write lock
        lost, returned = [], []
        with self.store.writing() as c:
            for agent, move, detail in self._file_moves(brain, names, packs, c):
                if move == "missing":
                    lost.append(self._move(c, agent, "missing", HOST, now, status="missing"))
                    continue
                if move == "restored":
                    agent = self._return(c, agent, "restored", HOST, now,
                                         reason=detail["reason"], origin=detail["origin"] or "")
                    returned.append(agent)
                if move == "origin" or detail["origin"] != detail["known"]:
                    self._stamp_origin(c, agent, detail["origin"], now)
        for agent in returned:
            if agent["enabled"]:
                self._wake(agent, now)
        return lost, returned

    def _file_moves(self, brain, names, packs, conn=None):
        with self.store.reading(conn) as c:
            agents = self.all(brain, conn=c)
            known = {r["agent_key"]: open_json(r["payload_json"]).get("origin", "")
                     for r in self.store.rows(
                         "SELECT agent_key, payload_json FROM resonance_agent_events WHERE id IN "
                         "(SELECT MAX(id) FROM resonance_agent_events WHERE brain_id=? "
                         "AND kind='origin' GROUP BY agent_key)", (brain,), c)}
            waiting = any(a["status"] == "missing" and a["slug"] in names for a in agents)
            counts = self.goals_open(brain, c)[0] if waiting else {}
        moves = []
        for agent in agents:
            key, slug = agent["agent_key"], agent["slug"]
            was = known.get(key)
            pack = (packs or {}).get(slug)
            origin = "pack:%s" % pack if pack else ""
            detail = {"origin": was if packs is None else origin, "known": was}
            if slug not in names:
                if agent["status"] == "active":
                    moves.append((agent, "missing", detail))
            elif agent["status"] == "missing":
                same = (pack and was == origin) or slug == CORE
                # A pack's file landing on the owner's own agent is a real question.
                taken_over = pack and was == ""
                idle = not agent["enabled"] and not counts.get(key) and not taken_over
                if same or idle:
                    detail["reason"] = "same_origin" if same else "nothing_open"
                    moves.append((agent, "restored", detail))
            elif detail["origin"] != was:
                moves.append((agent, "origin", detail))
        return moves

    # -- the gate

    def gate(self, brain, key, version=None, now=None):
        """(agent, "") when it may run by itself, else (agent or None, reason code)."""
        agent = self.get(brain, key) if key else None
        if agent and agent["status"] == "active" and not has_file(brain, agent["slug"]):
            agent = self._note_lost(brain, agent, now)
            return agent, "agent_missing"
        return agent, self._verdict(key, agent, version)

    def gate_on(self, conn, brain, key, version=None):
        """The same question inside an open transaction, without touching the disk."""
        agent = self.get(brain, key, conn) if key else None
        return agent, self._verdict(key, agent, version)

    @staticmethod
    def _verdict(key, agent, version):
        if not key:
            return "unassigned"
        if agent is None:
            return "agent_unknown"
        if agent["status"] != "active":
            return "agent_" + agent["status"]
        if not agent["enabled"]:
            return "agent_off"
        if version is not None and version != agent["config_version"]:
            return "agent_changed"
        return ""

    # -- goals

    def bind_goal(self, conn, actor, goal_id, key, version=None, now=None):
        """Tie a goal being created to its agent. "" when done, else the gate's code."""
        _, code = self.gate_on(conn, actor.brain, key, version)
        if code:
            return code
        holder = self.goal_owner(goal_id, conn)
        if holder and holder != key:
            raise Refused(CHANGED, "already_assigned")
        if not holder:
            self._hold_goal(conn, goal_id, actor, key, clock(now))
        return ""

    def assign_goal(self, actor, goal_id, key, revision, now=None):
        """Give an ownerless goal its agent, once."""
        require_owner(actor)
        if not self.store.exists():
            raise Refused(NOT_FOUND, "goal_unknown")
        now = clock(now)
        with self.store.writing() as c:
            goal = self.store.row("SELECT * FROM goals WHERE id=? AND brain_id=?",
                                  (goal_id, actor.brain), c)
            if goal is None:
                raise Refused(NOT_FOUND, "goal_unknown")
            if goal["revision"] != revision:
                raise Refused(CHANGED, "goal_changed")
            if self.goal_owner(goal_id, c):
                raise Refused(CHANGED, "already_assigned")
            agent = self.get(actor.brain, key, c)
            if agent is None or agent["status"] != "active":
                raise Refused(AGENT_STATE, self._verdict(key, agent, None), agent)
            self._hold_goal(c, goal_id, actor, key, now)
            event = c.execute(
                "INSERT INTO goal_events(goal_id,revision,kind,source,message_ref,payload_json,"
                "by,idempotency_key,created_at) VALUES(?,?,'agent_assigned','owner','',?,?,"
                "'agent_assigned',?)",
                (goal_id, revision, to_json({"agent_key": key, "slug": agent["slug"]}),
                 actor.by, now)).lastrowid
            open_goal = goal["status"] == "active"
            if open_goal and goal["block_reason"] in AGENT_BLOCKS:
                c.execute("UPDATE goals SET run_state='ready', block_reason='', updated_at=? "
                          "WHERE id=?", (now, goal_id))
            self.sync_rights(c, goal_id)
            if open_goal:
                self.book.record(goal_id, "assigned", "ev:%d" % event, conn=c, now=now)
        return agent

    @staticmethod
    def _hold_goal(conn, goal_id, actor, key, now):
        conn.execute("INSERT INTO goal_agents(goal_id,brain_id,agent_key,by,created_at) "
                     "VALUES(?,?,?,?,?)", (goal_id, actor.brain, key, actor.by, now))

    # -- inside a transaction

    @staticmethod
    def _slug(slug):
        slug = str(slug or "").strip()
        if not slug:
            raise Refused(INVALID, "slug_missing")
        return slug

    @staticmethod
    def _change(agent, new=False, wake=False):
        return {"agent": agent, "new": new, "wake": wake or (new and agent["enabled"]),
                "woke": None}

    def _create(self, c, brain, slug, enabled, by, now, **payload):
        key = "ag_" + uuid.uuid4().hex
        c.execute("INSERT INTO resonance_agents(agent_key,brain_id,slug,status,enabled,"
                  "config_version,created_at,updated_at) VALUES(?,?,?,'active',?,1,?,?)",
                  (key, brain, slug, int(enabled), now, now))
        agent = self.get_any(key, c)
        add_event(c, agent, "registered", by, now, None, 1, slug=slug, enabled=enabled, **payload)
        self._pulse(c, key, enabled, now)
        return agent

    def _move(self, c, agent, kind, by, now, status=None, enabled=None, **payload):
        before = agent["config_version"]
        c.execute("UPDATE resonance_agents SET status=?, enabled=?, config_version=?, "
                  "updated_at=? WHERE agent_key=?",
                  (status or agent["status"],
                   int(agent["enabled"]) if enabled is None else enabled,
                   before + 1, now, agent["agent_key"]))
        add_event(c, agent, kind, by, now, before, before + 1, **payload)
        return self.get_any(agent["agent_key"], c)

    def _return(self, c, agent, kind, by, now, **payload):
        agent = self._move(c, agent, kind, by, now, status="active", **payload)
        if agent["enabled"]:
            self._pulse(c, agent["agent_key"], True, now)
        return agent

    @staticmethod
    def _stamp_origin(c, agent, origin, now):
        version = agent["config_version"]
        add_event(c, agent, "origin", HOST, now, version, version, origin=origin)

    def _pulse(self, c, key, on, now):
        """Keep the pulse rows in step with the switch, in the same transaction."""
        if not has_table(c, "agent_pulse"):
            return
        rows = self.store.rows("SELECT context_ref, state, max_tier FROM agent_pulse "
                               "WHERE agent_key=?", (key,), c)
        if not any(r["context_ref"] == "*" for r in rows):
            c.execute("INSERT INTO agent_pulse(agent_key,context_ref,state,tier,last_change_dir,"
                      "resumed_at,updated_at) VALUES(?,'*',?,?,0,?,?)",
                      (key, "awake" if on else "off", self.pulse_start, now if on else None, now))
        if not on:
            c.execute("UPDATE agent_pulse SET state='off', updated_at=? WHERE agent_key=? "
                      "AND state<>'off'", (now, key))
            return
        c.execute("UPDATE agent_pulse SET resumed_at=?, updated_at=? WHERE agent_key=?",
                  (now, now, key))
        for row in rows:
            if row["state"] != "off":
                continue
            tier = max(self.pulse_start, row["max_tier"] or 0)  # smaller is faster
            c.execute("UPDATE agent_pulse SET state='awake', tier=?, last_change_dir=0, "
                      "last_change_at=? WHERE agent_key=? AND context_ref=?",
                      (tier, now, key, row["context_ref"]))
            if row["context_ref"] != "*":
                c.execute("UPDATE agent_pulse SET next_due_at=? WHERE agent_key=? "
                          "AND context_ref=?",
                          (now + self.pulse_seconds(tier), key, row["context_ref"]))

    # -- after commit, or outside one

    def _note_lost(self, brain, agent, now):
        """Record the loss, unless the whole brain is away (an unplugged drive)."""
        if agent and agent["status"] == "active" and brain_present(brain):
            return self.mark_missing(brain, agent["agent_key"], now)
        return agent

    def _wake(self, agent, now):
        try:
            self.book.wake_agent(agent["brain_id"], agent["agent_key"], now=now)
            return True
        except Exception:
            log.exception("could not wake the goals of %s", agent["agent_key"])
            return False
