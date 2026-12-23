"""A pretend team unit (jobs, chat, approvals, clock) for the mandate tests."""
import os
import tempfile
import threading


class Died(BaseException):
    """The process dies here: nothing may catch it."""


START = 1_800_000_000.0
DAY = 86400


class World:
    """Everything the mandate engine is handed, faked, with one switchable failure per port."""

    def __init__(self, teams=("t1", "t2")):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = os.path.join(self.tmp.name, "brain")
        os.makedirs(self.root)
        self.db = os.path.join(self.tmp.name, "team.sqlite3")
        self.time = START
        self.teams = {t: {"name": t, "brain": "brain", "active": True} for t in teams}
        self.jobs, self.by_source, self.approvals = {}, {}, {}
        self.chat, self.patches, self.kicks = [], [], 0
        self.failed, self.connections = [], {}
        self.command = lambda cmd, cwd: {"ran": True, "exit": 0, "output": "", "error": ""}
        self.breaks = {}  # port name -> exception to raise, or callable run before the port
        self.commands = []
        self.lock = threading.Lock()

    def close(self):
        self.tmp.cleanup()

    def engine(self, watching=True):
        from mandate_engine import MandateEngine
        ports = {name: self._port(name) for name in (
            "team", "brain_dir", "failed_jobs", "connection", "run_command", "open_job", "job", "cancel_job",
            "ask_approval", "job_records", "post", "patch_message", "team_changed", "kick")}
        if not watching:
            for name in ("failed_jobs", "connection", "run_command", "open_job"):
                del ports[name]
        return MandateEngine(lambda: self.db, now=lambda: self.time, pick=lambda vi, en: vi,
                             midnight=lambda: self.time - (self.time - START + 10 * 3600) % DAY, **ports)

    def _port(self, name):
        real = getattr(self, "do_" + name)

        def call(*args, **kwargs):
            trouble = self.breaks.get(name)
            if isinstance(trouble, BaseException):
                raise trouble
            if trouble:
                trouble(*args)
            return real(*args, **kwargs)
        return call

    def do_team(self, team_id):
        return self.teams.get(team_id)

    def do_brain_dir(self, brain):
        return self.root

    def do_failed_jobs(self, brain, since):
        return [j for j in self.failed if j["at"] >= since]

    def do_connection(self, ref):
        return self.connections.get(ref, {"known": False})

    def do_run_command(self, command, cwd):
        self.commands.append(command)
        return self.command(command, cwd)

    def do_open_job(self, team_id, title, body, source_ref, created_by, waiting):
        with self.lock:
            if source_ref in self.by_source:
                return {"id": self.by_source[source_ref], "created": False}
            task = f"job{len(self.jobs) + 1}"
            self.jobs[task] = {"title": title, "body": body, "source_ref": source_ref, "created_by": created_by,
                               "status": "team_blocked" if waiting else "team_queued", "team": team_id,
                               "block_kind": "approval" if waiting else "", "result": "", "team_rev": 1}
            self.by_source[source_ref] = task
            return {"id": task, "created": True}

    def do_job(self, task):
        return self.jobs.get(task)

    def do_cancel_job(self, task, reason):
        job = self.jobs[task]
        if job["status"] in ("done", "cancelled"):
            return False
        job["status"], job["cancel_reason"] = "cancelled", reason
        for card in self.approvals.values():
            if card["task_id"] == task:
                card["status"] = "closed"
        return True

    def do_ask_approval(self, team_id, task_id, title, **facts):
        card = f"ap{len(self.approvals) + 1}"
        self.approvals[card] = {"id": card, "task_id": task_id, "title": title, "status": "open", **facts}
        return card

    def do_job_records(self, team_id, task):
        return {"approvals": [a for a in self.approvals.values() if a["task_id"] == task],
                "steps": [{"step_id": "s1", "kind": "work", "agent_key": "a", "status": "done", "note": ""}],
                "acceptance": None}

    def do_post(self, team_id, text, meta):
        self.chat.append({"team": team_id, "text": text, "meta": meta})
        return len(self.chat)

    def do_patch_message(self, team_id, message_id, changes):
        self.patches.append((message_id, changes))
        self.chat[message_id - 1]["meta"].update(changes)

    def do_team_changed(self, team_id):
        pass

    def do_kick(self):
        self.kicks += 1

    # -- shorthands for the cases
    def write(self, path, text="x", age=0):
        full = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
        os.utime(full, (START - age, START - age))

    def look(self, engine, minutes=0):
        """Let time pass, then one full tick."""
        self.time += minutes * 60
        engine.tick()
        assert engine.wait(20), "a background run never ended"

    def kinds(self, team=None):
        return [m["meta"]["kind"] for m in self.chat if team in (None, m["team"])]


def body(sources, status="active", **more):
    return {"outcome": "khách nhận hàng đúng hẹn", "sources": sources, "status": status, **more}


ALL = ["file_changed", "job_failed", "connection_down", "test_failing"]
