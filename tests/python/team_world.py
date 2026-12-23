"""A small stand-in for the rest of the server, and a runner for `python test_x.py`."""
import logging
import shutil
import sys
import tempfile
import traceback
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[2]
for folder in (ROOT / "server", ROOT / "server" / "routes"):
    sys.path.insert(0, str(folder))
sys.dont_write_bytecode = True
logging.getLogger("naota.team").setLevel(logging.CRITICAL)

from acceptance_quality import QualitySettings  # noqa: E402
from acceptance_service import Acceptance  # noqa: E402
from acceptance_store import AcceptanceStore  # noqa: E402
from team_ports import TeamPorts  # noqa: E402
from team_service import TeamService  # noqa: E402
from team_store import TeamStore  # noqa: E402
from team_views import TeamViews  # noqa: E402


class Crash(BaseException):
    """The machine went off: nothing may catch this."""


class World(TeamPorts):
    """Chat, jobs and registry that survive a restart of the units under test."""

    def __init__(self, folder):
        super().__init__()
        self.folder = Path(folder)
        self.brain = str(self.folder / "brain")
        Path(self.brain, "agents").mkdir(parents=True)
        self.clock = 1_900_000_000.0
        self.people, self.keys = {}, {}
        self.sessions, self.messages, self.dedup = {}, {}, {}
        self.tasks, self.applied, self.required, self.steps = {}, set(), {}, {}
        self.packets, self.letters, self.phones, self.signals = [], [], [], []
        self.calls, self.later, self.revoked, self.closed = [], [], [], []
        self.crash = None      # (method, "before" or "after")
        self.cap_left = 99
        self.turn = {}
        self.reports, self.report_answer = [], True
        self.unread = {}

    def path(self, name):
        path = Path(self.brain, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    def now(self):
        self.clock += 0.001
        return self.clock

    def broadcast(self, packet):
        self.packets.append(packet)

    def spawn(self, work):
        self.later.append(work)

    def run_later(self):
        while self.later:
            self.later.pop(0)()

    # agents
    def add_agent(self, slug, name=None, **more):
        self.people[slug] = {"slug": slug, "name": name or slug.title(), "avatar": {"f": slug},
                             "title": "", "model": "main", "model_label": "Main",
                             "model_main": True, **more}
        key = f"k{len(self.keys)}_{slug}"
        self.keys[key] = {"agent_key": key, "slug": slug, "status": "active", "enabled": False}
        return key

    def drop_agent(self, slug):
        self.people.pop(slug)
        for entry in self.keys.values():
            if entry["slug"] == slug:
                entry["status"] = "missing"

    def key(self, slug):
        return next(k for k, e in self.keys.items()
                    if e["slug"] == slug and e["status"] == "active")

    def brain_path(self, name):
        return self.brain if name == "brain" else None

    def agents(self, brain):
        self.calls.append("agents")
        return [dict(one) for one in self.people.values()]

    def issue_key(self, brain, slug):
        return self.keys[self.key(slug)]

    def lookup_keys(self, brain, keys):
        self.calls.append("lookup_keys")
        return {key: self.keys[key] for key in keys if key in self.keys}

    # chat
    def create_session(self, brain, team_id, title, channel):
        sid = f"s{len(self.sessions) + 1}"
        self.sessions[sid] = {"title": title, "channel": channel}
        return sid

    def delete_session(self, session_id):
        self.sessions.pop(session_id)

    def say(self, text, kind="agent", ref="", sid="s1", meta=None):
        number = len(self.messages) + 1
        self.messages[number] = {"id": number, "content": text, "author_kind": kind,
                                 "author_ref": ref, "ts": self.clock, "sid": sid,
                                 "meta": dict(meta or {})}
        return number

    def post_system(self, session_id, text, meta, dedup=None, task_id=None):
        self._maybe("post_system", "before")
        if dedup not in self.dedup or dedup is None:
            number = self.say(text, "system", sid=session_id, meta=meta)
            self.messages[number]["task_id"] = task_id
            self.dedup[dedup] = number
        self._maybe("post_system", "after")
        return self.dedup[dedup]

    def edit_meta(self, message_id, patch):
        self._maybe("edit_meta", "before")
        self.messages[message_id]["meta"].update(patch)

    def message(self, message_id):
        return self.messages.get(message_id)

    def last_messages(self, session_ids):
        return {m["sid"]: m for m in self.messages.values()}

    def unread_counts(self, since):
        self.since = since
        return {sid: self.unread.get(sid, {"n": 0, "at": 0}) for sid in since}

    def lines(self, kind):
        return [m for m in self.messages.values() if m["meta"].get("kind") == kind]

    # jobs
    def job(self, team_id, **more):
        tid = f"t{len(self.tasks) + 1}"
        self.tasks[tid] = {"id": tid, "team_id": team_id, "title": "Viết bài", "revision": 1,
                           "status": "team_queued", "block_kind": "", "contract_version": 0,
                           "ready": False, "created_at": self.now(), "created_by": "owner",
                           "source": "team", "result": "", "reason": "", "metadata": {}, **more}
        return tid

    def task(self, task_id):
        return dict(self.tasks[task_id]) if task_id in self.tasks else None

    def waiting_tasks(self, team_id):
        return [t["id"] for t in self.tasks.values() if t["team_id"] == team_id
                and t["status"] in ("team_queued", "team_blocked")]

    def checking_tasks(self):
        return [t["id"] for t in self.tasks.values() if t["block_kind"] == "acceptance_checking"]

    def _maybe(self, name, when):
        if self.crash == (name, when):
            self.crash = None
            raise Crash(name)

    def _change(self, name, task_id, revision, key, **values):
        self._maybe(name, "before")
        task = self.tasks[task_id]
        old = "applied"
        if (task_id, key) not in self.applied:
            if task["revision"] != revision or task["status"] in ("done", "cancelled"):
                return None
            old = task["status"]
            task.update(values)
            self.applied.add((task_id, key))
            self.calls.append(name)
        self._maybe(name, "after")
        return old

    def finish_task(self, task_id, result, revision, key):
        return self._change("finish_task", task_id, revision, key, status="done", result=result,
                            block_kind="")

    def requeue_task(self, task_id, revision, key):
        return self._change("requeue_task", task_id, revision, key, status="team_queued",
                            block_kind="")

    def block_task(self, task_id, kind, reason, revision, key):
        return self._change("block_task", task_id, revision, key, status="team_blocked",
                            block_kind=kind, reason=reason)

    def decision_applied(self, task_id, key):
        return (task_id, key) in self.applied

    def team_required(self, team_id):
        return self.required.get(team_id, False)

    def set_team_required(self, team_id, enabled):
        self._maybe("set_team_required", "before")
        self.required[team_id] = enabled

    def mark_ready(self, task_id, revision, contract_version, ready=True):
        self._maybe("mark_ready", "before")
        self.tasks[task_id].update(ready=ready, contract_version=contract_version)

    def task_closed(self, task_id):
        self.closed.append(task_id)

    def result_step(self, task_id, message_id):
        return next((s for s in self.steps.get(task_id, []) if s["msg"] == message_id), None)

    def work(self, task_id, text, agent="k_an", brief="Viết bài Tết"):
        """An agent finishes the waiting (or a first) step with a result message."""
        steps = self.steps.setdefault(task_id, [])
        if not steps or steps[-1]["status"] != "waiting":
            steps.append({"step_id": f"st{len(steps)}", "kind": "write", "agent": agent,
                          "brief": brief, "inputs": ["i1"], "parent": None})
        steps[-1].update(status="done", msg=self.say(text, ref=agent))
        self.tasks[task_id].update(status="team_running", block_kind="")
        return steps[-1]["msg"]

    def add_repair_step(self, con, task_id, old_step_id, new_step_id, repair):
        assert con.in_transaction
        self._maybe("add_repair_step", "before")
        steps = self.steps[task_id]
        if any(step["step_id"] == new_step_id for step in steps):
            return "exists"
        if self.cap_left <= 0:
            con.execute("INSERT INTO team_events(team_id, kind, after_json, created_at)"
                        " VALUES(?, 'cap_blocked', ?, 1)",
                        (self.tasks[task_id]["team_id"], '{"task_id": "%s"}' % task_id))
            return "cap"
        next(s for s in steps if s["step_id"] == old_step_id)["status"] = "continued"
        steps.append({"step_id": new_step_id, "status": "waiting", "msg": None, **repair})
        return "added"

    def signal(self, team_id, task_id, kind, good, source_id):
        self._maybe("signal", "before")
        if source_id not in [s[1] for s in self.signals]:
            self.signals.append((good, source_id))
        self._maybe("signal", "after")

    # team effects
    def cancel_team_tasks(self, team_id):
        self.calls.append("cancel_team_tasks")

    def resume_team(self, team_id):
        self.calls.append("resume_team")

    def requeue_leaderless(self, team_id):
        self.calls.append("requeue_leaderless")

    def wake_dispatcher(self):
        self.calls.append("wake_dispatcher")

    def revoke_authority(self, con, team_id, by, reason):
        assert con.in_transaction
        self.revoked.append((team_id, by, reason))

    def avatar_ok(self, name):
        return name == "anh.png"

    def inbox(self, item):
        if item["ref"] is None or item["ref"] not in [one["ref"] for one in self.letters]:
            self.letters.append(item)

    def phone(self, item):
        self.phones.append(item)

    def mark_ref_read(self, ref):
        self.calls.append("read:" + ref)
        return sum(1 for one in self.letters if one["ref"] == ref)

    def refresh_bell(self):
        self.calls.append("bell")


class Room:
    """A temporary machine with the units on top of a World."""

    def __init__(self, agents=("an", "binh", "chi")):
        self.folder = Path(tempfile.mkdtemp(prefix="tam-", dir=ROOT))
        self.world = World(self.folder)
        for slug in agents:
            self.world.add_agent(slug)
        self.start()

    def start(self):
        path = self.folder / "team.sqlite3"
        self.store = TeamStore(path, self.world.now)
        self.service = TeamService(self.store, self.world)
        self.views = TeamViews(self.service)
        self.astore = AcceptanceStore(path, self.world.now)
        self.quality = QualitySettings(self.astore, self.service)
        self.acceptance = Acceptance(self.astore, self.quality, self.service)

    def stop(self):
        self.store.close()
        self.astore.close()

    def restart(self):
        """The machine comes back: memory is gone, the stores are not."""
        self.stop()
        self.world.later.clear()
        self.world.crash = None
        self.start()

    def team(self, name="Tết", members=("an",), leader=None, **more):
        return self.service.create(self.world.brain, name, list(members), leader,
                                   **more)["team"]

    def __enter__(self):
        return self

    def __exit__(self, *error):
        self.stop()
        shutil.rmtree(self.folder, ignore_errors=True)


def refused(call, *args, **more):
    """The error a call raises; fails when it does not raise."""
    try:
        call(*args, **more)
    except Exception as error:
        return error
    raise AssertionError(f"{call} was not refused")


def run(names):
    failed = 0
    tests = [(name, call) for name, call in names.items() if name.startswith("test_")]
    for name, call in tests:
        try:
            call()
        except BaseException:
            failed += 1
            print("FAILED", name)
            traceback.print_exc()
    print(f"{len(tests) - failed}/{len(tests)} passed")
    sys.exit(1 if failed else 0)
