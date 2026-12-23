"""The eight acceptance tables in team.sqlite3. SQL only, no rules.

A contract row travels as a dict whose JSON columns are decoded and lose their `_json`
tail. That is also the shape of the saved versions, so a lost row can be put back.
"""
import json
import time

from team_db import Db, ensure_table
from team_store import dumps, loads

CONTRACT = [
    ("task_id", "TEXT PRIMARY KEY"), ("team_id", "TEXT NOT NULL"),
    ("criteria_json", "TEXT NOT NULL"), ("fix_rounds", "INTEGER NOT NULL DEFAULT 2"),
    ("rounds_used", "INTEGER NOT NULL DEFAULT 0"), ("status", "TEXT NOT NULL DEFAULT 'pending'"),
    ("revision", "INTEGER"), ("confirmed_by", "TEXT NOT NULL DEFAULT ''"),
    ("confirmed_at", "REAL"), ("confirmed_hashes_json", "TEXT NOT NULL DEFAULT '{}'"),
    ("set_by", "TEXT NOT NULL DEFAULT 'owner'"), ("result_msg_id", "INTEGER"),
    ("message_id", "INTEGER"), ("created_at", "REAL NOT NULL"), ("updated_at", "REAL NOT NULL"),
    ("contract_version", "INTEGER NOT NULL DEFAULT 1"),
    ("contract_hash", "TEXT NOT NULL DEFAULT ''"), ("origin", "TEXT NOT NULL DEFAULT 'owner'"),
    ("template_id", "TEXT NOT NULL DEFAULT ''"), ("template_version", "INTEGER"),
    ("job_revision", "INTEGER NOT NULL DEFAULT 1"),
    ("expected_outputs_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("source_refs_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("output_manifest_json", "TEXT NOT NULL DEFAULT '[]'"),
    ("source_snapshot_hash", "TEXT NOT NULL DEFAULT ''"),
    ("output_manifest_hash", "TEXT NOT NULL DEFAULT ''"),
]
CHECKS = [
    ("id", "INTEGER PRIMARY KEY AUTOINCREMENT"), ("task_id", "TEXT NOT NULL"),
    ("revision", "INTEGER NOT NULL"), ("round", "INTEGER NOT NULL"), ("idx", "INTEGER NOT NULL"),
    ("kind", "TEXT NOT NULL"), ("verdict", "TEXT NOT NULL"),
    ("evidence_json", "TEXT NOT NULL DEFAULT '{}'"), ("at", "REAL NOT NULL"),
    ("contract_version", "INTEGER NOT NULL DEFAULT 1"),
    ("output_manifest_hash", "TEXT NOT NULL DEFAULT ''"),
    ("source_snapshot_hash", "TEXT NOT NULL DEFAULT ''"),
]
OTHERS = (
    ("team_acceptance_versions", [
        ("task_id", "TEXT NOT NULL"), ("contract_version", "INTEGER NOT NULL"),
        ("snapshot", "TEXT NOT NULL")], "PRIMARY KEY (task_id, contract_version)"),
    ("team_acceptance_decisions", [
        ("task_id", "TEXT NOT NULL"), ("decision_key", "TEXT NOT NULL"),
        ("payload_hash", "TEXT NOT NULL"), ("result", "TEXT NOT NULL")],
     "PRIMARY KEY (task_id, decision_key)"),
    ("team_acceptance_intents", [
        ("task_id", "TEXT NOT NULL"), ("decision_key", "TEXT NOT NULL"),
        ("payload_hash", "TEXT NOT NULL"), ("body", "TEXT NOT NULL"),
        ("status", "TEXT NOT NULL DEFAULT 'pending'"),
        ("team_applied", "INTEGER NOT NULL DEFAULT 0"),
        ("signal_claimed", "INTEGER NOT NULL DEFAULT 0"), ("created_at", "REAL NOT NULL")],
     "PRIMARY KEY (task_id, decision_key)"),
    ("team_quality_policy", [
        ("team_id", "TEXT PRIMARY KEY"), ("body", "TEXT NOT NULL"),
        ("updated_at", "REAL NOT NULL")], ""),
    ("team_quality_templates", [
        ("team_id", "TEXT NOT NULL"), ("version", "INTEGER NOT NULL"), ("body", "TEXT NOT NULL"),
        ("created_at", "REAL NOT NULL")], "PRIMARY KEY (team_id, version)"),
    ("team_quality_policy_history", [
        ("id", "INTEGER PRIMARY KEY"), ("team_id", "TEXT NOT NULL"), ("body", "TEXT NOT NULL"),
        ("at", "REAL NOT NULL")], ""),
)
BACKUPS = (
    {"suffix": ".pre-acceptance", "table": "team_acceptance", "column": "contract_version"},
    {"suffix": ".pre-acceptance", "table": "team_acceptance", "new_table": "team_quality_policy"},
    # Whichever store opens an old file first makes the one copy both rely on.
    {"suffix": ".pre-acceptance", "table": "teams", "new_table": "team_cap_settings"},
)
EMPTY = {"criteria": [], "confirmed_hashes": {}, "expected_outputs": [], "source_refs": [],
         "output_manifest": []}


def decode(row):
    contract = {}
    for column in row.keys():
        name = column[:-5] if column.endswith("_json") else column
        contract[name] = loads(row[column], EMPTY[name]) if name in EMPTY else row[column]
    return contract


class AcceptanceStore:
    def __init__(self, path, now=time.time):
        self.now = now
        self.db = Db(path, self._migrate, BACKUPS)
        self.write = self.db.write
        self.close = self.db.close

    @staticmethod
    def _migrate(con):
        ensure_table(con, "team_acceptance", CONTRACT)
        ensure_table(con, "team_acceptance_checks", CHECKS)
        for table, spec, key in OTHERS:
            ensure_table(con, table, spec, key)
        con.execute("CREATE INDEX IF NOT EXISTS team_acceptance_checks_task"
                    " ON team_acceptance_checks(task_id, id)")
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS team_acceptance_one_intent"
                    " ON team_acceptance_intents(task_id) WHERE status='pending'")

    # ---- contracts

    def get(self, task_id):
        row = self.db.one("SELECT * FROM team_acceptance WHERE task_id=?", (task_id,))
        return decode(row) if row else None

    def save(self, contract):
        """Store the row and, in the same write, its copy among the versions."""
        contract["updated_at"] = self.now()
        contract.setdefault("created_at", contract["updated_at"])
        columns = [column for column, _kind in CONTRACT
                   if column.removesuffix("_json") in contract]
        values = [contract[column] if not column.endswith("_json")
                  else dumps(contract[column[:-5]]) for column in columns]
        with self.write() as con:
            con.execute(f"INSERT OR REPLACE INTO team_acceptance({', '.join(columns)})"
                        f" VALUES({', '.join('?' * len(columns))})", values)
            con.execute("INSERT OR REPLACE INTO team_acceptance_versions"
                        "(task_id, contract_version, snapshot) VALUES(?,?,?)",
                        (contract["task_id"], contract["contract_version"],
                         dumps(self.get(contract["task_id"]))))
        return self.get(contract["task_id"])

    def versions(self, task_id):
        """Every saved version, oldest first."""
        rows = self.db.all("SELECT snapshot FROM team_acceptance_versions WHERE task_id=?"
                           " ORDER BY contract_version", (task_id,))
        return [copy for copy in (loads(row[0], {}) for row in rows) if copy.get("criteria")]

    # ---- checks

    def checks(self, task_id):
        return [{**{key: row[key] for key in row.keys() if key != "evidence_json"},
                 "evidence": loads(row["evidence_json"], {})}
                for row in self.db.all("SELECT * FROM team_acceptance_checks WHERE task_id=?"
                                       " ORDER BY id", (task_id,))]

    def add_checks(self, contract, number, rows):
        with self.write() as con:
            con.executemany(
                "INSERT INTO team_acceptance_checks(task_id, revision, round, idx, kind, verdict,"
                " evidence_json, at, contract_version, output_manifest_hash, source_snapshot_hash)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                [(contract["task_id"], contract["revision"], number, row["idx"], row["kind"],
                  row["verdict"], dumps(row["evidence"]), self.now(),
                  contract["contract_version"], contract["output_manifest_hash"],
                  contract["source_snapshot_hash"]) for row in rows])

    # ---- decisions

    def decision(self, task_id, key):
        row = self.db.one("SELECT * FROM team_acceptance_decisions WHERE task_id=?"
                          " AND decision_key=?", (task_id, key)) if key else None
        return {"payload_hash": row["payload_hash"],
                "result": json.loads(row["result"])} if row else None

    def pending_intent(self, task_id):
        row = self.db.one("SELECT * FROM team_acceptance_intents WHERE task_id=?"
                          " AND status='pending'", (task_id,))
        return {**dict(row), "body": loads(row["body"], {})} if row else None

    def pending_tasks(self):
        return [row[0] for row in self.db.all(
            "SELECT task_id FROM team_acceptance_intents WHERE status='pending'")]

    def add_intent(self, task_id, key, payload_hash, body):
        with self.write() as con:
            con.execute("INSERT OR REPLACE INTO team_acceptance_intents(task_id, decision_key,"
                        " payload_hash, body, created_at) VALUES(?,?,?,?,?)",
                        (task_id, key, payload_hash, dumps(body), self.now()))
        return self.pending_intent(task_id)

    def mark_intent(self, intent, **values):
        """Update team_applied, signal_claimed or body of an intent, in memory and on disk."""
        intent.update(values)
        with self.write() as con:
            con.execute("UPDATE team_acceptance_intents SET team_applied=?, signal_claimed=?,"
                        " body=? WHERE task_id=? AND decision_key=?",
                        (intent["team_applied"], intent["signal_claimed"], dumps(intent["body"]),
                         intent["task_id"], intent["decision_key"]))

    def close_intent(self, intent, answer):
        """The intent is over and its answer is kept, both or neither."""
        with self.write() as con:
            con.execute("UPDATE team_acceptance_intents SET status='complete' WHERE task_id=?"
                        " AND decision_key=?", (intent["task_id"], intent["decision_key"]))
            con.execute("INSERT OR REPLACE INTO team_acceptance_decisions(task_id, decision_key,"
                        " payload_hash, result) VALUES(?,?,?,?)",
                        (intent["task_id"], intent["decision_key"], intent["payload_hash"],
                         dumps(answer)))

    # ---- quality

    def policy(self, team_id):
        row = self.db.one("SELECT body FROM team_quality_policy WHERE team_id=?", (team_id,))
        return loads(row[0], {}) if row else None

    def policy_at(self, team_id, at):
        row = self.db.one("SELECT body FROM team_quality_policy_history WHERE team_id=? AND at<=?"
                          " ORDER BY id DESC LIMIT 1", (team_id, at))
        return loads(row[0], {}) if row else None

    def policies(self):
        return {row["team_id"]: loads(row["body"], {})
                for row in self.db.all("SELECT * FROM team_quality_policy")}

    def save_policy(self, team_id, body):
        with self.write() as con:
            con.execute("INSERT OR REPLACE INTO team_quality_policy(team_id, body, updated_at)"
                        " VALUES(?,?,?)", (team_id, dumps(body), self.now()))
            con.execute("INSERT INTO team_quality_policy_history(team_id, body, at)"
                        " VALUES(?,?,?)", (team_id, dumps(body), self.now()))

    def template(self, team_id, at=None):
        """The newest template, or the newest one that existed at a given time."""
        row = self.db.one("SELECT * FROM team_quality_templates WHERE team_id=?"
                          " AND (? IS NULL OR created_at<=?) ORDER BY version DESC LIMIT 1",
                          (team_id, at, at))
        return {**loads(row["body"], {}), "version": row["version"],
                "template_id": team_id} if row else None

    def add_template(self, team_id, version, body):
        with self.write() as con:
            con.execute("INSERT INTO team_quality_templates(team_id, version, body, created_at)"
                        " VALUES(?,?,?,?)", (team_id, version, dumps(body), self.now()))
