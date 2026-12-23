"""Stand-ins for everything outside the team room, built from the descriptions only."""

import asyncio
import contextlib
import inspect
import itertools
import os
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "server"))
TEMP = Path(tempfile.mkdtemp(prefix="naota-team-room-"))
tempfile.tempdir = str(TEMP)
for name in [n for n in os.environ if n.startswith("NAOTA_")]:
    del os.environ[name]

from team_room import Ports, Refused, Room  # noqa: E402

HOUR = 3600


def block(text):
    return "<!-- NAOTA_TEAM: " + text + " -->"


class World:
    """One server's surroundings. Two rooms may share a world, as two processes share a disk."""

    def __init__(self, members=("an", "binh", "chi"), leader="an", **limits):
        self.dir = Path(tempfile.mkdtemp(prefix="team-test-"))
        self.db = self.dir / "team.sqlite3"
        sqlite3.connect(self.db).close()
        self.offset, self.lock = 0.0, threading.RLock()
        self.teams, self.jobs, self.sessions, self.agents, self.engines = Teams(self), Jobs(self), Sessions(self), Agents(), Engines(self)
        self.packets, self.letters = [], []
        self.members = list(members)
        for key in members:
            self.agents.add(key)
        self.team = self.teams.add("team_1", members, leader, limits)
        self.extra, self.locks = {}, []

    def now(self):
        return time.time() + self.offset

    def room(self, **extra):
        ports = dict(db_path=lambda: self.db, teams=self.teams, agents=self.agents, engines=self.engines, sessions=self.sessions,
                     jobs=self.jobs, pick=lambda vi, en: vi, push=self.packets.append, lock=threading.RLock(),
                     notify=lambda team, text, kind, key: self.letters.append((team["id"], text, kind, key)))
        ports = Ports(**{**ports, **self.extra, **extra})
        self.locks.append(ports.lock)
        return Room(ports, clock=self.now)

    def sql(self, text, args=()):
        con = sqlite3.connect(self.db)
        con.row_factory = sqlite3.Row
        try:
            rows = [dict(r) for r in con.execute(text, args)]
            con.commit()
            return rows
        finally:
            con.close()


class Teams:
    def __init__(self, world):
        self.world, self.rows, self.caps, self.log_rows, self.people = world, {}, {}, [], {}
        self.reads = 0
        self.reset, self.granted = set(), {}

    def add(self, team_id, members, leader, limits):
        self.rows[team_id] = {"id": team_id, "name": f"Team {team_id}", "description": "", "brain": str(self.world.dir / "brain"),
                              "session_id": f"s_{team_id}", "leader_key": leader, "status": "active", "authority": "full",
                              "folder": "", "notify": True, "quality": {}}
        (self.world.dir / "brain").mkdir(exist_ok=True)
        self.people[team_id] = list(members)
        self.caps[team_id] = {"mentions": 5, "auto_jobs": 3, "daily_turns": None, "task_turns": 40, "task_steps": 20, "help_depth": 2,
                              "busy_wait_s": 1, "reply_parallel": 1, **limits}
        self.world.sessions.known.add(f"s_{team_id}")
        return self.rows[team_id]

    def get(self, team_id):
        return dict(self.rows[team_id]) if team_id in self.rows else None

    def members(self, team_id):
        return [{"agent_key": k, "slug": f"slug-{k}"} for k in self.people[team_id]]

    def is_member(self, team_id, key):
        return key in self.people.get(team_id, ())

    def limits(self, team_id, agent_key=""):
        return dict(self.caps[team_id])

    def raise_limit(self, team_id, cap, value):
        self.caps[team_id][cap] = value

    def caps_reset_since(self, team_id, at):
        return self.reset

    def authority_cap(self, team_id, cap):
        return self.granted.get(cap)

    def touch(self, team_id):
        self.rows[team_id]["touched"] = True

    def owner_seen(self, team_id, message_id):
        self.rows[team_id]["owner_seen"] = message_id

    def archive(self, team_id):
        self.rows[team_id]["status"] = "archived"

    def open_ids(self):
        return [t["id"] for t in self.rows.values() if t["status"] != "archived"]

    def log(self, team_id, kind, by, before, after):
        self.log_rows.append({"team_id": team_id, "kind": kind, "by": by, "before": before, "after": after, "created_at": self.world.now()})

    def events(self, team_id, kind, task_id="", limit=None):
        found = [e for e in reversed(self.log_rows) if e["team_id"] == team_id and e["kind"] == kind
                 and (not task_id or (e["after"] or {}).get("task_id") == task_id)]
        return found[:limit]

    def count_events(self, team_id, kind, by_prefix="", since=0):
        return sum(e["team_id"] == team_id and e["kind"] == kind and e["by"].startswith(by_prefix) and e["created_at"] >= since
                   for e in self.log_rows)


class Agents:
    def __init__(self):
        self.rows = {}

    def add(self, key, **more):
        self.rows[key] = {"key": key, "slug": f"now-{key}", "name": key.capitalize(), "system_prompt": f"persona:{key}.", "model": "",
                          "provider": "", "effort": "", **more}

    def get(self, key):
        return dict(self.rows[key]) if key in self.rows else None


class Engines:
    """`script(agent, role, prompt, runner)` answers with text, a list of events, or an async function of the runner."""

    def __init__(self, world):
        self.world, self.off, self.locked, self.calls, self.stopped = world, {}, True, [], []
        self.script = lambda agent, role, prompt, runner: f"{agent} xong"
        self.order, self.home, self.efforts = [("anthropic-cli", "opus"), ("api-x", "m1")], ("anthropic-cli", "opus"), {}
        self.live = self.most = 0
        self.build_error, self.asked = None, []

    def main(self):
        return self.home

    def priority(self):
        return self.order

    def ready(self, provider, tools, own):
        self.asked.append((provider, tools, own))
        return provider not in self.off, self.off.get(provider, "")

    def provider_of(self, model):
        return "api-x"

    def effort(self, provider):
        return self.efforts.get(provider, "")

    def label(self, provider):
        return provider

    def _build(self, provider, model, system, label, tools):
        if self.build_error:
            raise RuntimeError(self.build_error)
        return Runner(self, provider, model, system, label, tools)

    def build_text(self, provider, model, system, label, cwd):
        return self._build(provider, model, system, label, {"cwd": cwd, "text": True}), self.locked

    def build_tools(self, provider, model, system, label, **tools):
        return self._build(provider, model, system, label, tools)

    def stop(self, label):
        self.stopped.append(label)

    def of(self, agent=None):
        return [c for c in self.calls if agent in (None, c.agent)]


ROLE_WORDS = (("lập kế hoạch cho việc", "plan"), ("Gộp các kết quả", "synthesize"), ("Bước của bạn: giúp", "help"),
              ("Bước của bạn: làm", "work"), ("Tin này không gọi bạn", "volunteer"), ("MỘT câu hỏi ngắn", "volunteer"))


class Runner:
    def __init__(self, engines, provider, model, system, label, tools):
        self.engines, self.provider, self.model, self.system, self.label, self.tools = engines, provider, model, system, label, tools
        self.agent = system.split("persona:")[1].split(".")[0] if "persona:" in system else ""
        self.account, self.effort, self.prompt, self.role = None, None, "", ""

    def set_effort(self, level):
        self.effort = level

    def set_account(self, account):
        self.account = account

    async def run(self, prompt):
        self.prompt, engines = prompt, self.engines
        self.role = next((role for words, role in ROLE_WORDS if words in prompt), "reply")
        engines.calls.append(self)
        engines.live += 1
        engines.most = max(engines.most, engines.live)
        try:
            said = engines.script(self.agent, self.role, prompt, self)
            if inspect.isawaitable(said):
                said = await said
            await asyncio.sleep(0)
            for event in [{"type": "final", "content": said}] if isinstance(said, str) else said:
                yield event
        finally:
            engines.live -= 1


class Sessions:
    def __init__(self, world):
        self.world, self.rows, self.known, self.ids, self.reads = world, {}, set(), itertools.count(1), 0
        self.delay = 0

    def exists(self, session_id):
        return session_id in self.known

    def add(self, session_id, role, content, author_kind, author_ref="", reply_to=None, task_id=None, step_id=None, meta=None,
            client_msg_id=None, ts=None):
        time.sleep(self.delay)
        with self.world.lock:
            old = self.by_client(session_id, client_msg_id) if client_msg_id else None
            if old:
                return old["id"], False
            mid = next(self.ids)
            self.rows[mid] = {"id": mid, "session_id": session_id, "role": role, "content": content, "ts": ts or self.world.now(),
                              "author_kind": author_kind, "author_ref": author_ref, "client_msg_id": client_msg_id,
                              "reply_to": reply_to, "task_id": task_id, "step_id": step_id, "meta": dict(meta or {})}
            return mid, True

    def _of(self, session_id):
        self.reads += 1
        with self.world.lock:
            return [m for m in self.rows.values() if m["session_id"] == session_id]

    def get(self, mid):
        self.reads += 1
        return dict(self.rows[mid], meta=dict(self.rows[mid]["meta"])) if mid in self.rows else None

    def many(self, mids):
        self.reads += 1
        return [dict(self.rows[m]) for m in mids if m in self.rows]

    def by_client(self, session_id, client_msg_id):
        return next((dict(m) for m in self.rows.values() if m["session_id"] == session_id and m["client_msg_id"] == client_msg_id), None)

    def page(self, session_id, before_ts=None, before_id=None, limit=30):
        rows = sorted(self._of(session_id), key=lambda m: (m["ts"], m["id"]))
        if before_ts is not None:
            rows = [m for m in rows if (m["ts"], m["id"]) < (before_ts, before_id or 0)]
        return [dict(m) for m in rows[-limit:]]

    def count(self, session_id):
        return len(self._of(session_id))

    def pinned(self, session_id, limit):
        return [m for m in self._of(session_id) if m["meta"].get("decision") is True][-limit:]

    def last_by(self, session_id, key):
        return next((m for m in reversed(self._of(session_id)) if m["author_ref"] == key), None)

    def of_task(self, task_id, after_id=0):
        return [dict(m) for m in list(self.rows.values()) if m["task_id"] == task_id and m["id"] > after_id]

    def patch_meta(self, mid, patch):
        self.rows[mid]["meta"].update(patch)


class Jobs:
    """The team's rows of the job store."""

    def __init__(self, world):
        self.world, self.rows, self.versions, self.seq = world, {}, {}, itertools.count(1)
        self.broken = None

    def bump(self, task):
        self.versions[task["team_id"]] = self.versions.get(task["team_id"], 0) + 1
        task["updated_at"] = self.world.now()

    def enqueue(self, team, title, intent, source_ref, assignee_key, coordinator_key, created_by, **more):
        with self.world.lock:
            for task in self.rows.values():
                if task["team_id"] == team["id"] and task["source_ref"] == source_ref:
                    return task["id"], False
            n = next(self.seq)
            now = self.world.now()
            task = {"id": f"t_{n:012x}", "status": "team_queued", "title": title, "intent": intent, "lane": "team", "team_id": team["id"],
                    "assignee_key": assignee_key, "coordinator_key": coordinator_key, "source_ref": source_ref, "team_seq": n,
                    "team_rev": 1, "team_prio": None, "block_kind": "", "block_reason": "", "result": "", "created_by": created_by,
                    "claimed_by": "", "claim_expires_at": 0, "not_before": 0, "created_at": now, "updated_at": now, **more}
            self.rows[task["id"]] = task
            self.bump(task)
            return task["id"], True

    def get(self, task_id):
        return dict(self.rows[task_id]) if task_id in self.rows else None

    def titles(self, team_id, ids):
        return {i: self.rows[i]["title"] for i in ids if i in self.rows and self.rows[i]["team_id"] == team_id}

    def _order(self, task):
        return (task["team_prio"] is None, task["team_prio"] or 0, task["team_seq"])

    def queue(self, team_id):
        rows = sorted((t for t in self.rows.values() if t["team_id"] == team_id), key=self._order)
        pick = lambda status: [dict(t) for t in rows if t["status"] == status]  # noqa: E731
        return {"version": self.versions.get(team_id, 0), "running": pick("team_running"), "waiting": pick("team_queued"),
                "blocked": pick("team_blocked")}

    def waiting_teams(self):
        return sorted({t["team_id"] for t in self.rows.values() if t["status"] == "team_queued"})

    def by_status(self, status, team_id=None):
        return [dict(t) for t in self.rows.values() if t["status"] == status and team_id in (None, t["team_id"])]

    def claim(self, task_id, owner, lease_s, max_teams, max_jobs, alone, version):
        with self.world.lock:
            if self.broken:
                raise RuntimeError(self.broken)
            task, running = self.rows[task_id], self.by_status("team_running")
            mine = [t for t in running if t["team_id"] == task["team_id"]]
            if (task["status"] != "team_queued" or self.versions[task["team_id"]] != version or (alone and mine)
                    or (max_jobs and len(mine) >= max_jobs)
                    or (max_teams and not mine and len({t["team_id"] for t in running}) >= max_teams)):
                return None
            task.update(status="team_running", claimed_by=owner, claim_expires_at=self.world.now() + lease_s)
            self.bump(task)
            return dict(task)

    def renew(self, task_id, owner, lease_s):
        return self.owns(task_id, owner)

    def owns(self, task_id, owner):
        return self.rows[task_id]["status"] == "team_running" and self.rows[task_id]["claimed_by"] == owner

    def _move(self, task_id, froms, owner=None, **to):
        with self.world.lock:
            task = self.rows[task_id]
            if task["status"] not in froms or (owner is not None and task["claimed_by"] != owner):
                return False
            task.update(to)
            self.bump(task)
            return True

    def block(self, task_id, kind, reason, owner=None, not_before=0):
        return self._move(task_id, ("team_running", "team_queued", "team_blocked"), owner, status="team_blocked", block_kind=kind,
                          block_reason=reason, not_before=not_before, claimed_by="")

    def unblock(self, task_id, kinds=None):
        with self.world.lock:
            if kinds and self.rows[task_id]["block_kind"] not in kinds:
                return False
            return self._move(task_id, ("team_blocked",), status="team_queued", block_kind="", block_reason="", not_before=0)

    def release(self, task_id, owner):
        return self._move(task_id, ("team_running",), owner, status="team_queued", claimed_by="")

    def finish(self, task_id, revision, result, owner):
        with self.world.lock:
            return self.rows[task_id]["team_rev"] == revision and self._move(task_id, ("team_running",), owner, status="done", result=result)

    def cancel(self, task_id):
        with self.world.lock:
            before = self.rows[task_id]["status"]
            return before if self._move(task_id, ("team_queued", "team_running", "team_blocked"), status="cancelled") else None

    def amend(self, task_id, text):
        with self.world.lock:
            task = self.rows[task_id]
            if task["status"] in ("done", "cancelled"):
                return None
            task["team_rev"] += 1
            task["intent"] += f"\n\n[Sửa yêu cầu, bản {task['team_rev']}] {text}"
            self.bump(task)
            return task["team_rev"]

    def set_coordinator(self, task_id, key):
        self.rows[task_id]["coordinator_key"] = key

    def prioritize(self, team_id, task_id, on, version):
        with self.world.lock:
            task = self.rows[task_id]
            if self.versions[team_id] != version:
                return "changed"
            if task["status"] not in ("team_queued", "team_blocked"):
                return "gone"
            if on != (task["team_prio"] is not None):
                task["team_prio"] = 1 + max([t["team_prio"] or 0 for t in self.rows.values()]) if on else None
                self.bump(task)
            return "ok"

    def due_retries(self, now):
        return [t for t in self.by_status("team_blocked") if t["block_kind"] == "auto_retry" and t["not_before"] <= now]

    def unfinished(self, team_id, limit):
        return [dict(t) for t in self.rows.values() if t["team_id"] == team_id and t["status"].startswith("team_")][:limit]

    def ended(self, team_id, limit):
        rows = [dict(t) for t in self.rows.values() if t["team_id"] == team_id and t["status"] in ("done", "cancelled")]
        return sorted(rows, key=lambda t: -t["updated_at"])[:limit]


class Recorder:
    """An optional unit: remembers every call and answers with what the test set."""

    def __init__(self, **answers):
        self.calls, self.answers = [], answers

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def call(*args, **kwargs):
            self.calls.append((name, args))
            answer = self.answers.get(name)
            return answer(*args, **kwargs) if callable(answer) else answer
        return call

    def named(self, name):
        return [args for called, args in self.calls if called == name]


async def until(check, seconds=15):
    """Wait for something to become true; the machine may be busy, so the bound is wide."""
    end = time.monotonic() + seconds
    while True:
        found = check()
        if found:
            return found
        if time.monotonic() > end:
            raise AssertionError(f"never happened: {inspect.getsource(check).strip()}")
        await asyncio.sleep(0.01)


@contextlib.asynccontextmanager
async def running(world, start=True, **extra):
    room = world.room(**extra)
    room.kit.bind()
    if start:
        room.start()
    try:
        yield room
    finally:
        await room.close()


@contextlib.contextmanager
def environ(**values):
    os.environ.update(values)
    try:
        yield
    finally:
        for name in values:
            os.environ.pop(name, None)


def refused(fn, *args, **kwargs):
    """The status and text of a refusal."""
    try:
        found = fn(*args, **kwargs)
        if inspect.isawaitable(found):
            raise TypeError("await it with arefused")
    except Refused as no:
        return no
    raise AssertionError("was not refused")


async def arefused(coro):
    try:
        await coro
    except Refused as no:
        return no
    raise AssertionError("was not refused")


def run_all(names):
    """Run every test_* of a file; `python file.py part` runs those whose name holds the word."""
    chosen = [(n, f) for n, f in names.items() if n.startswith("test_") and all(w in n for w in sys.argv[1:])]
    failed = []
    for name, fn in chosen:
        try:
            if inspect.iscoroutinefunction(fn):
                asyncio.run(asyncio.wait_for(fn(), 90))
            else:
                fn()
            print("ok  ", name)
        except Exception:
            failed.append(name)
            print("FAIL", name)
            traceback.print_exc()
    shutil.rmtree(TEMP, ignore_errors=True)
    print(f"{len(chosen) - len(failed)}/{len(chosen)} passed")
    sys.exit(bool(failed))
