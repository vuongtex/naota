"""The five mandate tables inside the team unit's database file. Nothing else in that file is touched.

Each call opens its own short connection: no transaction outlives a call, so none can be open
while the engine talks to the job queue or the chat.
"""
import json
import sqlite3
from contextlib import contextmanager

from mandate_spec import FIELDS

SCHEMA = """
CREATE TABLE IF NOT EXISTS team_mandates (team_id TEXT PRIMARY KEY, version INTEGER, status TEXT,
  outcome TEXT, metrics_json TEXT, sources_json TEXT, scope TEXT, budget_json TEXT, cadence_min INTEGER,
  autonomy_json TEXT, stop_json TEXT, updated_by TEXT, created_at REAL, updated_at REAL, last_observed_at REAL);
CREATE TABLE IF NOT EXISTS team_mandate_versions (team_id TEXT, version INTEGER, snapshot_json TEXT,
  "by" TEXT, at REAL, PRIMARY KEY (team_id, version));
CREATE TABLE IF NOT EXISTS team_mandate_events (id INTEGER PRIMARY KEY AUTOINCREMENT, team_id TEXT,
  kind TEXT, "by" TEXT, detail_json TEXT, at REAL);
CREATE TABLE IF NOT EXISTS mandate_observations (id INTEGER PRIMARY KEY AUTOINCREMENT, team_id TEXT,
  mandate_version INTEGER, source TEXT, ref TEXT, version_key TEXT, ok INTEGER, summary_json TEXT,
  observed_at REAL);
CREATE TABLE IF NOT EXISTS mandate_opportunities (opp_id TEXT PRIMARY KEY, team_id TEXT,
  mandate_version INTEGER, source TEXT, ref TEXT, version_key TEXT, kind TEXT, reason TEXT, benefit TEXT,
  evidence_json TEXT, decision TEXT, status TEXT, task_id, approval_id, observation_id INTEGER, message_id,
  created_at REAL, expires_at REAL, decided_by TEXT, updated_at REAL,
  UNIQUE (team_id, source, ref, version_key));
CREATE INDEX IF NOT EXISTS mandate_obs_by_source ON mandate_observations (team_id, source, ref, id);
CREATE INDEX IF NOT EXISTS mandate_obs_by_time ON mandate_observations (team_id, observed_at);
CREATE INDEX IF NOT EXISTS mandate_opp_by_team ON mandate_opportunities (team_id, created_at);
CREATE INDEX IF NOT EXISTS mandate_opp_by_status ON mandate_opportunities (status);
CREATE INDEX IF NOT EXISTS mandate_events_by_team ON team_mandate_events (team_id, kind);
"""
JSON_FIELDS = {"metrics": list, "sources": list, "budget": dict, "autonomy": dict, "stop": dict,
               "evidence": list, "summary": dict, "detail": dict, "snapshot": dict}
BASELINE = """FROM mandate_observations WHERE team_id=? AND source=? AND ref=? AND ok=1
  AND NOT (summary_json LIKE '%"suppressed": true%' OR summary_json LIKE '%"suppressed":true%')
  ORDER BY id DESC LIMIT 1"""
# Kept in the event of a revocation until every job and card behind it is closed.
CLEANING = '"cleaning": true'
STRIPPED = '{"suppressed": true}'  # an old look whose listing nothing needs any more


def _row(row):
    """A database row with its *_json columns decoded; an empty or broken one reads as empty."""
    out = {}
    for name in row.keys():
        value = row[name]
        if name.endswith("_json"):
            name = name[:-5]
            try:
                value = json.loads(value)
            except (TypeError, ValueError):
                value = None
            if not isinstance(value, JSON_FIELDS[name]):
                value = JSON_FIELDS[name]()
        out[name] = value
    return out


def dumps(value):
    return json.dumps(value, ensure_ascii=False)


class MandateStore:
    def __init__(self, db_path):
        """db_path: callable giving the path of team.sqlite3."""
        self._path, self._ready = db_path, None

    @contextmanager
    def _open(self, write=False):
        path = self._path()
        db = sqlite3.connect(path, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            if self._ready != path:
                db.executescript(SCHEMA)
                self._ready = path
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db
            if write:
                db.execute("COMMIT")
        finally:
            db.close()  # an unfinished transaction is rolled back here

    def _all(self, sql, *args):
        with self._open() as db:
            return [_row(r) for r in db.execute(sql, args)]

    def _one(self, sql, *args):
        return next(iter(self._all(sql, *args)), None)

    # -- the mandate itself
    def mandate(self, team_id):
        return self._one("SELECT * FROM team_mandates WHERE team_id=?", team_id)

    def active_teams(self):
        """(team_id, cadence_min, last_observed_at) of every active mandate."""
        with self._open() as db:
            return [tuple(r) for r in db.execute(
                "SELECT team_id, cadence_min, last_observed_at FROM team_mandates WHERE status='active'")]

    def save_mandate(self, team_id, fields, status, by, at, detail):
        with self._open(write=True) as db:
            old = db.execute("SELECT version, created_at FROM team_mandates WHERE team_id=?", (team_id,)).fetchone()
            kept = db.execute("SELECT MAX(version) FROM team_mandate_versions WHERE team_id=?", (team_id,)).fetchone()
            version = max(old["version"] or 0 if old else 0, kept[0] or 0) + 1
            row = {"team_id": team_id, "version": version, "status": status, "updated_by": by, "updated_at": at,
                   "created_at": old["created_at"] if old else at, "last_observed_at": None}
            for name in FIELDS:
                row[name + "_json" if name in JSON_FIELDS else name] = (
                    dumps(fields[name]) if name in JSON_FIELDS else fields[name])
            _insert(db, "team_mandates", row, "INSERT OR REPLACE")
            _insert(db, "team_mandate_versions", {"team_id": team_id, "version": version, "by": by, "at": at,
                                                  "snapshot_json": dumps({**fields, "status": status})})
            _event(db, team_id, "edited" if old else "created", by, {**detail, "version": version}, at)
        return version

    def set_status(self, team_id, status, by, at, detail):
        """Also forgets the last look, so a mandate switched back on is looked at right away."""
        with self._open(write=True) as db:
            db.execute("UPDATE team_mandates SET status=?, updated_by=?, updated_at=?, last_observed_at=NULL"
                       " WHERE team_id=?", (status, by, at, team_id))
            return _event(db, team_id, "status", by, detail, at)

    def set_looked(self, team_id, at):
        with self._open(write=True) as db:
            db.execute("UPDATE team_mandates SET last_observed_at=? WHERE team_id=?", (at, team_id))

    def versions(self, team_id):
        with self._open() as db:
            return [dict(r) for r in db.execute('SELECT version, "by", at FROM team_mandate_versions'
                                                " WHERE team_id=? ORDER BY version", (team_id,))]

    def version(self, team_id, version):
        return self._one("SELECT * FROM team_mandate_versions WHERE team_id=? AND version=?", team_id, version)

    # -- the log
    def switched_on_at(self, team_id):
        """When the owner last switched it on from off; None when only an older app knows."""
        with self._open() as db:
            return db.execute("SELECT MAX(at) FROM team_mandate_events WHERE team_id=? AND kind IN"
                              " ('created','edited','status') AND instr(detail_json, '\"switched_on\": true')",
                              (team_id,)).fetchone()[0]

    def unfinished_revocations(self):
        return self._all("SELECT * FROM team_mandate_events WHERE kind='status' AND instr(detail_json, ?)", CLEANING)

    def finish_revocation(self, event_id):
        with self._open(write=True) as db:
            db.execute("UPDATE team_mandate_events SET detail_json=replace(detail_json, ?, '\"cleaning\": false')"
                       " WHERE id=?", (CLEANING, event_id))

    # -- looks
    def looks_since(self, team_id, since):
        with self._open() as db:
            return db.execute("SELECT COUNT(DISTINCT observed_at) FROM mandate_observations"
                              " WHERE team_id=? AND observed_at>=?", (team_id, since)).fetchone()[0]

    def last_look(self, team_id):
        with self._open() as db:
            return db.execute("SELECT MAX(observed_at) FROM mandate_observations WHERE team_id=?",
                              (team_id,)).fetchone()[0]

    def observation(self, obs_id):
        return self._one("SELECT * FROM mandate_observations WHERE id=?", obs_id)

    def latest(self, team_id, source, ref):
        return self._one("SELECT * FROM mandate_observations WHERE team_id=? AND source=? AND ref=?"
                         " ORDER BY id DESC LIMIT 1", team_id, source, ref)

    def baseline(self, team_id, source, ref):
        """The last readable look whose content was not held back: what a change is measured from."""
        return self._one("SELECT * " + BASELINE, team_id, source, ref)

    def record(self, observation, opportunities, keep_since):
        """Write one look at one source and what it revealed, all or nothing. Returns the new opp ids.

        An opportunity already raised for the same data is left out.
        """
        team_id, source, ref = (observation[k] for k in ("team_id", "source", "ref"))
        fresh = []
        with self._open(write=True) as db:
            row = {**observation, "summary_json": dumps(observation["summary"])}
            del row["summary"]
            obs_id = _insert(db, "mandate_observations", row).lastrowid
            for opp in opportunities:
                row = {**opp, "observation_id": obs_id, "evidence_json": dumps(opp["evidence"])}
                del row["evidence"]
                if _insert(db, "mandate_opportunities", row, "INSERT OR IGNORE").rowcount:
                    fresh.append(opp["opp_id"])
                    _event(db, team_id, "opportunity", "naota", {"opp_id": opp["opp_id"]}, opp["created_at"])
            self._trim(db, team_id, source, ref, obs_id, keep_since)
        return fresh

    @staticmethod
    def _trim(db, team_id, source, ref, newest, keep_since):
        """Old looks go, except what a trace points at and what the next look compares with.

        Within the day a row stays, because rows are how the day's looks are counted, but a
        folder listing that nothing needs any more is dropped from it.
        """
        base = db.execute("SELECT id " + BASELINE, (team_id, source, ref)).fetchone()
        idle = ("team_id=? AND id<? AND id<>? AND id NOT IN (SELECT observation_id FROM mandate_opportunities"
                " WHERE team_id=? AND observation_id IS NOT NULL)")
        args = (team_id, newest, base[0] if base else 0, team_id)
        db.execute(f"UPDATE mandate_observations SET summary_json=? WHERE {idle}"
                   " AND source=? AND ref=? AND source='folder' AND ok=1 AND summary_json<>?",
                   (STRIPPED, *args, source, ref, STRIPPED))
        db.execute(f"DELETE FROM mandate_observations WHERE {idle} AND source=? AND ref=? AND observed_at<?",
                   args + (source, ref, keep_since))

    # -- opportunities
    def opportunity(self, opp_id):
        return self._one("SELECT * FROM mandate_opportunities WHERE opp_id=?", opp_id)

    def opportunities(self, team_id, limit=-1, with_job=False, up_to_version=None):
        """Newest first."""
        sql, args = "SELECT * FROM mandate_opportunities WHERE team_id=?", [team_id]
        if with_job:
            sql += " AND task_id IS NOT NULL AND task_id<>''"
        if up_to_version is not None:
            sql += " AND mandate_version<=?"
            args.append(up_to_version)
        return self._all(sql + " ORDER BY created_at DESC, rowid DESC LIMIT ?", *args, limit)

    def needing_care(self, now):
        """(team_id, opp_id) of proposals past their time and of work a dead app left half done."""
        with self._open() as db:
            return [tuple(r) for r in db.execute(
                "SELECT team_id, opp_id FROM mandate_opportunities WHERE status IN ('open','accepting')"
                " UNION ALL SELECT team_id, opp_id FROM mandate_opportunities"
                " WHERE status='proposed' AND expires_at<=?", (now,))]

    def last_raised(self, team_id, source, ref):
        return self._one("SELECT * FROM mandate_opportunities WHERE team_id=? AND source=? AND ref=?"
                         " ORDER BY created_at DESC, rowid DESC LIMIT 1", team_id, source, ref)

    def was_raised(self, team_id, source, ref, version_key):
        return self._one("SELECT opp_id FROM mandate_opportunities WHERE team_id=? AND source=? AND ref=?"
                         " AND version_key=?", team_id, source, ref, version_key) is not None

    def jobs_opened_since(self, team_id, since):
        """Jobs the mandate opened on its own since then, counted at the moment each was opened.

        That moment is in the log; for jobs an older app opened, the opportunity's own time stands in.
        """
        with self._open() as db:
            return db.execute(
                "SELECT COUNT(*) FROM mandate_opportunities o WHERE o.team_id=? AND o.updated_at>=?"
                " AND o.decision IN ('ask','enqueue') AND o.task_id IS NOT NULL AND o.task_id<>''"
                " AND COALESCE((SELECT MIN(e.at) FROM team_mandate_events e WHERE e.team_id=o.team_id AND e.kind IN"
                " ('opportunity_asked','opportunity_enqueued') AND instr(e.detail_json, o.opp_id)), o.created_at)>=?",
                (team_id, since, since)).fetchone()[0]

    def change(self, opp_id, at, by="naota", **fields):
        """Update an opportunity; a new status also goes to the log. Returns the row as it now is."""
        with self._open(write=True) as db:
            old = db.execute("SELECT team_id, status FROM mandate_opportunities WHERE opp_id=?", (opp_id,)).fetchone()
            sets = ", ".join(f"{name}=?" for name in fields)
            db.execute(f"UPDATE mandate_opportunities SET {sets}, updated_at=? WHERE opp_id=?",
                       (*fields.values(), at, opp_id))
            if fields.get("status", old["status"]) != old["status"]:
                _event(db, old["team_id"], "opportunity_" + fields["status"], by, {"opp_id": opp_id}, at)
        return self.opportunity(opp_id)


def _quoted(name):
    return f'"{name}"'  # "by" is a word of SQL


def _insert(db, table, row, verb="INSERT"):
    return db.execute(f"{verb} INTO {table} ({', '.join(map(_quoted, row))}) VALUES ({', '.join('?' * len(row))})",
                      tuple(row.values()))


def _event(db, team_id, kind, by, detail, at):
    return _insert(db, "team_mandate_events", {"team_id": team_id, "kind": kind, "by": by,
                                               "detail_json": dumps(detail), "at": at}).lastrowid
