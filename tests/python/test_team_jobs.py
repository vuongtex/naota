"""Team jobs from start to end, stops, the owner's buttons, restarts, the Jobs tab (VT codes)."""

import asyncio
import json
import time

from team_fakes import HOUR, Recorder, World, arefused, block, environ, refused, run_all, running, until

import team_plan as plan
from team_directives import read_report
from team_jobs import job_limits


def cmd(op, **fields):
    return block(json.dumps({"op": op, **fields}, ensure_ascii=False))


def assign(agent, brief="làm phần này", **more):
    return cmd("assign", agent=agent, brief=brief, **more)


def give(world, text="Làm tờ rơi", assignee="", source=None, by="owner", team=None):
    return world.jobs.enqueue(team or world.team, text.split("\n")[0], text, source or f"pulse:{time.monotonic_ns()}", assignee, "an", by)[0]


def steps(world, task, *fields):
    found = world.sql("SELECT * FROM team_steps WHERE task_id = ? ORDER BY seq", (task,)) if world.sql(
        "SELECT 1 FROM sqlite_master WHERE name = 'team_steps'") else []
    return [tuple(s[f] for f in fields) if len(fields) > 1 else s[fields[0]] for s in found] if fields else found


async def ends(world, task, *states):
    """Wait until the job is done or stopped."""
    await until(lambda: world.jobs.rows[task]["status"] in (states or ("done", "team_blocked", "cancelled")))
    for lock in world.locks:  # whoever changed the job still posts and writes letters under this lock
        with lock:
            pass
    return world.jobs.get(task)


def said(world, kind):
    return [m for m in world.sessions.rows.values() if m["meta"].get("kind") == kind]


def failing(text="hỏng", tools=0):
    return [{"type": "tool_call"}] * tools + [{"type": "error", "content": text}]


class Script:
    """Answers by (agent, role); a list is used up one by one, its last entry repeating."""

    def __init__(self, world, **answers):
        self.answers, self.seen = answers, []
        world.engines.script = self

    def __call__(self, agent, role, prompt, runner):
        self.seen.append((agent, role))
        said_ = self.answers.get(f"{agent}_{role}", self.answers.get(role, f"{agent} {role} {len(self.seen)}"))
        if isinstance(said_, list) and said_ and not isinstance(said_[0], dict):
            said_ = said_.pop(0) if len(said_) > 1 else said_[0]
        return said_(prompt) if callable(said_) else said_


# how a job runs

async def test_vt1_named_people():
    world, hooks = World(), []
    Script(world)
    async with running(world, on_job_done=(lambda task, mid: hooks.append((task["id"], task["status"], mid)), lambda *a: 1 / 0)) as room:
        sent = await room.chat.send("team_1", "Viết 3 câu chào", ["binh", "chi"], as_job=True, client_msg_id="a")
        task = await ends(world, sent["task_id"])
        assert task["status"] == "done" and steps(world, task["id"], "kind", "agent_key") == [
            ("work", "binh"), ("work", "chi"), ("synthesize", "an")]
        first, final = steps(world, task["id"])[0], steps(world, task["id"])[-1]
        assert json.loads(first["input_refs_json"]) == [sent["message_id"]] and world.sessions.get(first["result_msg_id"])["reply_to"] == sent["message_id"]
        meta = world.sessions.get(final["result_msg_id"])["meta"]
        assert meta["job_result"] is True and task["result"].startswith("an synthesize")  # VT10, VT12
        await until(lambda: hooks == [(task["id"], "done", final["result_msg_id"])])
        world.team["leader_key"] = None  # works without a leader, and nobody's result is lost
        sent = await room.chat.send("team_1", "Chào", ["binh", "chi"], as_job=True, client_msg_id="b")
        task = await ends(world, sent["task_id"])
        assert task["status"] == "done" and "Binh: binh work" in task["result"] and "Chi: chi work" in task["result"]
        gone = give(world, assignee="ma")
        room.jobs.wake()
        assert (await ends(world, gone))["block_kind"] == "assignee_removed"


async def test_vt2_leader_missing_then_chosen():
    world = World(leader=None)
    Script(world, plan="Kết quả luôn")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "no_leader" and len(world.letters) == 1
        world.team["leader_key"] = "chi"
        room.control.leader_changed("team_1")
        got = await ends(world, task, "done")
        assert got["result"] == "Kết quả luôn" and got["coordinator_key"] == "chi"  # VT3
        event = world.teams.events("team_1", "coordinator_changed")[0]
        assert event["before"] == {"task_id": task, "coordinator_key": "an"} and event["after"]["coordinator_key"] == "chi"


async def test_vt4_broken_plans():
    world = World()
    async with running(world) as room:
        for bad in (assign("người lạ"), "chia nhé " + block('{"op":"assign", hỏng')):
            Script(world, plan=bad)
            task = give(world)
            room.jobs.wake()
            got = await ends(world, task)
            assert got["block_kind"] == "failed" and got["result"] == "" and steps(world, task, "status") == ["failed"]
        Script(world, plan="ok" + assign("lạ") + assign("Binh"))
        task = give(world)
        room.jobs.wake()
        assert (await ends(world, task))["status"] == "done"
        note = world.sessions.get(steps(world, task)[0]["result_msg_id"])["meta"]["notes"]
        assert len(note) == 1 and "lạ" in note[0]


async def test_vt5_flyer_example():
    """The first example: a part starts when exactly what it needs is done."""
    world = World(members=("an", "mai", "khoa", "tu"))
    slow = asyncio.Event()

    async def tu(prompt):
        await slow.wait()
        return "đã gửi xe"
    Script(world, plan="Chia nhé" + assign("Mai", "viết chữ", id="chu") + assign("@khoa", "vẽ ảnh", id="anh")
           + assign("slug-mai", "ghép lại", id="ghep", after=["chu", "anh"]) + assign("tu", "gửi xe", id="gui-xe"),
           tu_work=tu, khoa_work="ảnh KHOA", mai_work=["chữ MAI", "bản ghép"], synthesize="Xong cả")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: ("ghep", "done") in steps(world, task, "part", "status"))
        assert ("gui-xe", "running") in steps(world, task, "part", "status")
        prompt = world.engines.of("mai")[1].prompt
        inputs = prompt.split("ĐẦU VÀO CỦA BƯỚC")[1]
        assert "chữ MAI" in inputs and "ảnh KHOA" in inputs and "Chia nhé" in inputs and "Đang cùng làm việc này: Tu" in prompt  # VT8
        slow.set()
        got = await ends(world, task)
        assert got["result"] == "Xong cả" and len(json.loads(steps(world, task)[-1]["input_refs_json"])) == 4


def test_vt6_plans_always_end():
    def find(who):
        return who if who in ("a", "b") else None

    def build(*ops, **more):
        parts, notes = plan.build_parts([{"brief": "x", "agent": "a", **op} for op in ops], find, **more)
        return [(p["part"], p["after"]) for p in parts], [n[0] for n in notes]
    got, notes = build({"id": "x", "after": ["x", "y", "0", 9]}, {"id": "x", "after": 1}, {"after": "X", "wait": "no"}, {"wait": "Yes"})
    assert got == [("x", []), ("x-2", ["x"]), ("part-3", ["x"]), ("part-4", ["x", "x-2", "part-3"])] and notes == ["plan_dropped_after"] * 4
    assert build({"id": "k" * 60}, {"id": "k" * 60})[0][1][0] == "k" * 38 + "-2"
    assert build({"agent": "z", "id": "p"}, {"after": ["p", 1]}) == ([("part-2", [])], ["plan_dropped_agent", "plan_dropped_after", "plan_dropped_after"])
    assert all(build({}, {"wait": w})[0][1][1] == ["part-1"] for w in (True, 1, "true", "yes"))
    assert build({"id": "a"}, in_order=True, taken=("A",))[0] == [("a-2", [])]
    many = [{"brief": "b", "agent": "ab"[n % 2], "id": str(n % 3), "after": [n, n + 1, "zz"]} for n in range(30)]
    parts, _ = plan.build_parts(many, find)
    names = [p["part"] for p in parts]
    assert all(names.index(a) < names.index(p["part"]) for p in parts for a in p["after"]) and len(set(names)) == 30


def test_vt7_wording():
    yes = ("đợi in xong rồi gửi", "làm lần lượt", "sau khi bước một hoàn thành thì gửi", "Sau khi in xong", "sau khi vẽ hoàn tất", "sau khi họp kết thúc",
           "theo thứ tự", "tuần tự", "từng bước một", "doi in xong", "lan luot", "sau khi in xong", "theo thu tu", "tuan tu", "tung buoc mot",
           "after step 2", "in sequence", "once step 2", "one after another", "one at a time", "only after", "Sequentially", "ĐỢI A XONG",
           "Gọi nhà in, xong rồi mới viết bài", "đợi Hà xong".replace("ợ", "o\u031b\u0323"))
    no = ("sau khi khai trương thì đăng ảnh", "after lunch", "Đội nào làm cũng được", "đăng bài sau khi mở cửa", "", "đổi màu. Xong báo em",
          "after the launch party send photos", "không cần lần lượt")
    assert [t for t in yes if not plan.says_in_order(t)] == [] and [t for t in no if plan.says_in_order(t)] == []


async def test_vt7_vt8_order_and_parallel():
    world = World(members=("an", "b", "c", "d", "e"), leader="an")

    async def work(prompt):
        await asyncio.sleep(0.4)  # long enough to overlap on a busy machine
        return "ok"
    parts = "".join(assign(k) for k in "bcde")
    async with running(world) as room:
        for text, expected in (("Gọi nhà in, xong rồi mới viết bài", 1), ("Làm tờ rơi", 3)):
            Script(world, plan="x" + parts, work=work)
            world.engines.most = 0
            task = give(world, text)
            room.jobs.wake()
            assert (await ends(world, task))["status"] == "done" and world.engines.most == expected
        with environ(NAOTA_TEAM_JOB_PARALLEL="2"):
            world.engines.most = 0
            Script(world, plan="x" + parts, work=work)
            task = give(world)
            room.jobs.wake()
            assert (await ends(world, task))["status"] == "done" and world.engines.most == 2
        Script(world, plan="x" + assign("b") * 3, work=work)  # one person, one step at a time
        world.engines.most, task = 0, give(world)
        room.jobs.wake()
        assert (await ends(world, task))["status"] == "done" and world.engines.most == 1


async def test_vt9_help():
    world = World(help_depth=1)
    script = Script(world, plan="x" + assign("binh", id="a") + assign("an", "dùng kết quả", id="b", after="a"),
                    binh_work=["Cần giá" + cmd("request_help", agent="Chi", question="Giá bao nhiêu?"), "Giá là 5, xong"],
                    chi_help=["Hỏi lại" + cmd("request_help", agent="binh", question="q"), "không dùng tới"], synthesize="gộp")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        assert (await ends(world, task))["status"] == "done"
        assert steps(world, task, "kind", "agent_key", "status", "part") == [
            ("plan", "an", "done", ""), ("work", "binh", "continued", "a"), ("work", "an", "done", "b"), ("help", "chi", "done", ""),
            ("work", "binh", "done", "a"), ("synthesize", "an", "done", "")]
        found = steps(world, task)
        assert found[4]["note"] == f"continues:{found[1]['step_id']}" and found[3]["parent_step"] == found[1]["step_id"]
        assert "Hỏi lại" in world.engines.of("binh")[1].prompt and "Giá là 5" in world.engines.of("an")[1].prompt
        assert "binh" not in json.dumps(world.sessions.get(found[3]["result_msg_id"])["meta"]["notes"]) and script.seen.count(("chi", "help")) == 1
        for asked in ({"agent": "binh", "question": "q"}, {"agent": "ma", "question": "q"}, {"agent": "chi"}):
            Script(world, work="xong" + cmd("request_help", **asked))
            task = give(world, assignee="binh")
            room.jobs.wake()
            assert (await ends(world, task))["status"] == "done"  # dropped with a note, the job goes on
            assert len(world.sessions.get(steps(world, task)[0]["result_msg_id"])["meta"]["notes"]) == 1


async def test_vt10_newer_words_during_the_merge():
    world, times = World(), []

    def merge(prompt):
        times.append("giá đổi" in prompt)
        room.post("team_1", "agent", f"giá đổi {len(times)}", "binh", task_id=task)
        return f"gộp {len(times)}"
    Script(world, plan="x" + assign("binh") + assign("chi"), synthesize=merge)
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        got = await ends(world, task)
        assert got["status"] == "done" and got["result"] == "gộp 2" and times == [False, True]
        assert steps(world, task, "note", "applied")[-2:] == [("", 0), ("resynth", 1)]


async def test_vt11_vt16_reports():
    assert read_report([{"op": "done", "outcome": "succeeded"}, {"op": "done", "outcome": "lạ", "summary": "s" * 900, "files": ["a", "a", "b" * 400] + [
        str(n) for n in range(30)]}]) == {"outcome": "succeeded", "summary": "s" * 800, "files": ["a", "b" * 300] + [str(n) for n in range(18)]}
    assert read_report([{"op": "done", "outcome": "FAILED"}])["outcome"] == "failed" and read_report([]) is None
    world = World()
    Script(world, work=["hỏng" + cmd("done", outcome="failed", summary="thiếu mật khẩu"), "được" + cmd("done", outcome="succeeded", files="x.pdf")])
    async with running(world) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        got = await ends(world, task)
        assert got["block_kind"] == "failed" and "thiếu mật khẩu" in got["block_reason"] and said(world, "job_blocked")[0]["meta"]["block_kind"] == "failed"
        assert world.letters[-1][2] == "note" and "NAOTA" not in world.sessions.get(1)["content"]
        room.control.unblock("team_1", task, "retry")
        got = await ends(world, task)
        assert got["status"] == "done" and steps(world, task, "status") == ["done"]
        assert world.sessions.get(steps(world, task)[0]["result_msg_id"])["meta"]["report"]["files"] == ["x.pdf"]


def test_vt17_l3v1_inputs_of_the_next_step():
    long = "ĐẦU" + "x" * 9000 + "KẾT LUẬN"
    assert plan.result_for_next({"id": 7, "content": "y" * 4000}) == "y" * 4000
    short = plan.result_for_next({"id": 7, "content": long})
    assert "KẾT LUẬN" in short and "ĐẦU" in short and "#7" in short and "rút" in short and len(short) <= 4000
    told = plan.result_for_next({"id": 7, "content": long, "meta": {"report": {"outcome": "succeeded", "summary": "tóm", "files": ["a.md"]}}})
    assert "tóm" in told and "a.md" in told and "#7" in told and "xxx" not in told


async def test_vt13_acceptance_and_approval_doors():
    world, held = World(), {"now": "held"}
    acceptance = Recorder(prepare=True, on_result=lambda *a: held["now"], view=({"ok": 1}, False))
    review = {"card": "c9"}
    approval = Recorder(review=lambda *a: review.pop("card", None), prompt="XIN DUYỆT")
    Script(world, plan="x" + assign("binh", id="p1") + assign("chi", id="p2", after="p1") + cmd("ask_approval", what="x"))
    async with running(world, acceptance=acceptance, approval=approval) as room:
        task = give(world)
        room.jobs.wake()
        got = await ends(world, task)
        assert got["block_kind"] == "waiting_user" and steps(world, task, "status", "note") == [("waiting_owner", "awaiting:c9")]
        assert not world.letters and not said(world, "job_blocked") and "XIN DUYỆT" in world.engines.calls[0].prompt
        for wrong in (lambda: room.control.unblock("team_1", task, "resume"), lambda: room.control.extend("team_1", task),
                      lambda: room.control.answer("team_1", task, "a", client_msg_id="z")):
            assert refused(wrong).status == 409  # VT20
        parts = approval.named("review")[0][7]
        assert [(p["part"], p["after"]) for p in parts] == [("p1", []), ("p2", ["p1"])]  # L3-V3
        room.control.set_step(steps(world, task)[0]["step_id"], status="done", applied=1, note="approved:c9")
        assert room.control.add_steps(task, parts) == "added" and room.control.release_job(task, ("waiting_user",))
        await until(lambda: acceptance.named("on_result"))
        assert steps(world, task, "part", "status")[1:3] == [("p1", "done"), ("p2", "done")] and world.jobs.get(task)["status"] == "team_running"
        assert acceptance.named("prepare")
        old = [{"kind": "work", "agent": k, "brief": "x", "inputs": []} for k in ("binh", "chi")]  # kept by an earlier version
        await until(lambda: not room.jobs.runs)
        assert room.control.add_steps(task, old) == "added" and steps(world, task, "status")[-2:] == ["queued"] * 2
        held["now"] = "close"
    world2 = World()
    Script(world2)
    refuse = Recorder(prepare=lambda task: world2.jobs.block(task["id"], "acceptance_review", "x") and False)
    async with running(world2, acceptance=refuse) as room:
        task = give(world2, assignee="binh")
        room.jobs.wake()
        assert (await ends(world2, task))["block_kind"] == "acceptance_review" and not world2.engines.calls


async def test_vt14_many_jobs_in_a_team():
    world, gate = World(), asyncio.Event()

    async def work(prompt):
        await gate.wait()
        return "ok"
    Script(world, work=work)
    async with running(world) as room:
        a, b, c, d = (give(world, t, k) for t, k in (("Một", "binh"), ("Hai", "chi"), ("làm lần lượt", "an"), ("Bốn", "an")))
        room.jobs.wake()
        await until(lambda: world.engines.live == 2)
        await asyncio.sleep(0.1)
        assert [world.jobs.get(t)["status"] for t in (a, b, c, d)] == ["team_running", "team_running", "team_queued", "team_queued"]
        gate.set()
        for task in (a, b, c, d):
            assert (await ends(world, task))["status"] == "done"


async def test_vt15_limits_set_by_the_server_owner():
    world, gate = World(), asyncio.Event()
    second = world.teams.add("team_2", ["binh"], "binh", {})

    async def work(prompt):
        await gate.wait()
        return "ok"
    Script(world, work=work)
    with environ(NAOTA_TEAM_PARALLEL="1", NAOTA_TEAM_JOBS="2"):
        assert job_limits()["teams"] == 1 and job_limits()["jobs"] == 2
        async with running(world) as room, running(world) as other:
            mine = [give(world, assignee=k) for k in ("an", "binh", "chi")]
            theirs = give(world, assignee="binh", team=second)
            for _ in range(5):
                room.jobs.wake()
                other.jobs.wake()
            await until(lambda: world.engines.live == 2)
            await asyncio.sleep(0.2)
            assert [world.jobs.get(t)["status"] for t in mine] == ["team_running"] * 2 + ["team_queued"]
            assert world.jobs.get(theirs)["status"] == "team_queued"
            gate.set()
            for task in mine + [theirs]:
                await until(lambda: (room.jobs.wake(), other.jobs.wake(), world.jobs.rows[task]["status"] == "done")[2])
            assert len(world.engines.calls) == 4
    assert job_limits() == {"teams": None, "jobs": None, "steps": 3, "auto_retries": 3}


# stopping

async def test_vt21_good_parts_survive_a_bad_one():
    world = World(members=("an", "mai", "khoa", "tu"))
    gate = asyncio.Event()

    async def later(prompt):
        await gate.wait()
        return "tốt"
    script = Script(world, plan="x" + assign("mai", id="1") + assign("khoa", id="2") + assign("tu", id="3") + assign("mai", id="4", after="1"),
                    mai_work=later, tu_work=later, khoa_work=[failing(tools=1), "khoa làm lại"], synthesize="gộp ba")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: ("2", "failed") in steps(world, task, "part", "status"))
        gate.set()
        got = await ends(world, task)
        assert got["block_kind"] == "failed" and steps(world, task, "part", "status")[1:] == [("1", "done"), ("2", "failed"), ("3", "done"), ("4", "held")]
        assert script.seen.count(("mai", "work")) == 1
        room.control.unblock("team_1", task, "retry")
        assert (await ends(world, task))["status"] == "done" and script.seen.count(("khoa", "work")) == 2
        assert script.seen.count(("tu", "work")) == 1


async def test_vt22_no_progress():
    world = World()
    Script(world, work=["Cần" + cmd("request_help", agent="chi", question="q")] * 2 + ["khác rồi"], help="đây")
    async with running(world) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "no_progress" and steps(world, task, "applied")[-1] == 0
        room.control.unblock("team_1", task, "retry")
        assert (await ends(world, task))["result"] == "khác rồi"


async def test_vt23_vt24_inner_trouble():
    world = World()
    Script(world)
    async with running(world) as room:
        real, room.jobs._finish = room.jobs._finish, lambda *a: 1 / 0
        task = give(world, assignee="binh")
        room.jobs.wake()
        got = await ends(world, task)
        assert got["block_kind"] == "failed" and "division" in got["block_reason"]
        room.jobs._finish = real
        room.control.unblock("team_1", task, "retry")
        assert (await ends(world, task))["status"] == "done"
        world.jobs.broken = "kho bận"  # failing while claiming leaves the job in the queue
        task = give(world, assignee="binh")
        room.jobs.wake()
        await asyncio.sleep(0.2)
        assert world.jobs.get(task)["status"] == "team_queued"
        world.jobs.broken = None

        def rob(prompt):
            world.sql("UPDATE agent_busy SET turn_id = 'tu_z' WHERE agent_key = 'binh#team_1'")
            world.sql("UPDATE agent_busy SET lease_until = 1")
            return asyncio.sleep(0.2, "x")
        room.turns.keep_every_s = 0.02
        rob_script = Script(world, work=rob)
        room.turns.store.renew = lambda *a: False
        room.jobs.wake()
        got = await ends(world, task)
        assert got["block_kind"] == "failed" and len(rob_script.seen) == 4  # a few tries, then stop


async def test_vt25_vt32_steps_run_out():
    """The fourth example: 8 allowed, 7 used, 3 more needed."""
    world = World(task_steps=8)
    async with running(world) as room:
        task = give(world)
        Script(world, plan="x" + assign("binh", id="a") + assign("chi", id="b", after="a") + assign("an", id="c"), synthesize="gộp")
        with room.kit.db.write() as con:
            for n in range(6):
                room.jobs.steps.insert(con, f"st_{n}", task, "team_1", {"kind": "work", "agent": "binh", "note": "acceptance_rejected"}, 0)
        room.jobs.wake()
        got = await ends(world, task)
        event = world.teams.events("team_1", "cap_blocked")[0]["after"]
        assert got["block_kind"] == "cap_reached" and len(steps(world, task)) == 7
        assert event["cap"] == "task_steps" and event["continues"] is None and [s["part"] for s in event["specs"]] == ["a", "b", "c"]
        assert event["specs"][1]["after"] == ["a"] and event["specs"][1]["held"] and event["specs"][0]["rev"] == 1
        for n in range(3000):  # noise, and another job's stop
            world.teams.log("team_1", "cap_blocked", "host", None, {"task_id": f"t_{n}", "cap": "task_turns", "specs": []})
        results = []
        for _ in range(2):
            try:
                results.append(await room.kit.io(room.control.extend, "team_1", task))
            except Exception as no:
                results.append(no.status)
        assert results == [{"ok": True, "cap": "task_steps", "added": 6, "value": 14}, 409]
        assert (await ends(world, task))["status"] == "done" and steps(world, task, "part")[7:10] == ["a", "b", "c"]
        assert world.teams.caps["team_1"]["task_steps"] == 14 and world.teams.events("team_1", "caps_extended")[0]["by"] == "owner"
        assert "bước" in said(world, "caps_extended")[0]["content"]


async def test_vt32_turns_run_out():
    world = World(task_turns=1)
    async with running(world) as room:
        Script(world, plan="x" + assign("binh"))
        task = give(world, by="agent:chat:an")
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "cap_reached" and steps(world, task, "status") == ["done", "queued"]
        assert world.teams.events("team_1", "cap_blocked")[0]["after"] == {"task_id": task, "cap": "task_turns", "specs": [], "continues": None}
        world.teams.log_rows.clear()  # stopped before stops were recorded: worked out from what was used
        assert room.control.extend("team_1", task) == {"ok": True, "cap": "task_turns", "added": 6, "value": 7}
        assert (await ends(world, task))["status"] == "done"
        world.teams.caps["team_1"]["task_turns"] = 0
        task = give(world, assignee="binh")
        room.jobs.wake()
        await ends(world, task)
        world.teams.caps["team_1"]["task_turns"] = 50  # already raised by hand
        assert room.control.extend("team_1", task) == {"ok": True, "cap": None, "added": 0, "value": None}
        assert (await ends(world, task))["status"] == "done"
        ledger = Recorder(reserve=False)
    async with running(world, ledger=ledger) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "server_ceiling"
        assert refused(room.control.extend, "team_1", task).status == 409


def test_vt30_when_to_try_again():
    now, ok = 1000.0, {"kind": "", "text": "Overloaded", "touched": True, "tools": 0, "limit": None}

    def at(**more):
        tries = more.pop("tries", 0)
        got = plan.retry_at({**ok, **more}, tries, 3, now)
        return got and round(got[0] - now)
    assert [at(tries=n) for n in range(4)] == [60, 240, 960, None]
    for text in ("429 too many requests", "HTTP 503", "ECONNRESET", "getaddrinfo ENOTFOUND api", "Internal server error", "network error",
                 "Temporary failure in name resolution"):
        assert at(text=text) == 60, text
    for no in ({"text": "invalid prompt"}, {"kind": "timeout"}, {"kind": "auth"}, {"kind": "internal"}, {"touched": False}, {"tools": 1}, {"tools": None}):
        assert at(**no) is None, no
    assert at(limit={"until": now + 500}) == 545 and at(limit={"until": now + 90000}) is None and at(limit={"until": None}) == HOUR
    assert plan.retry_at(ok, 0, 0, now) is None


async def test_vt30_vt31_waiting_and_answering():
    world = World()
    Script(world, work=[failing("overloaded"), failing("overloaded"), "xong"])
    async with running(world) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        got = await ends(world, task)
        assert got["block_kind"] == "auto_retry" and 50 < got["not_before"] - world.now() <= 60 and not world.letters
        line, event = said(world, "job_retry_wait")[0], world.teams.events("team_1", "auto_retry_scheduled")[0]["after"]
        assert line["meta"]["retry_at"] == got["not_before"] == event["at"] and (event["kind"], event["attempt"]) == ("transient", 1)
        assert "Binh" in line["content"] and "1/3" in line["content"]
    async with running(world) as room:  # the plan to try again survives a restart
        await asyncio.sleep(0.2)
        assert world.jobs.get(task)["status"] == "team_blocked"
        world.offset += 61
        room.jobs.wake()
        await until(lambda: len(world.teams.events("team_1", "auto_retry_scheduled")) == 2)
        assert (await ends(world, task))["not_before"] - world.now() > 200
        before = steps(world, task)[0]
        got = room.control.answer("team_1", task, "gửi lại nhé", "Gửi lại nhé!", "ans")
        assert got["created"] and room.control.answer("team_1", task, "x", client_msg_id="ans") == {"ok": True, "message_id": got["message_id"], "created": False}
        assert (await ends(world, task))["status"] == "done"
        message, new = world.sessions.get(got["message_id"]), steps(world, task)[-1]
        assert message["meta"]["kind"] == "job_answer" and message["meta"]["agent_key"] == "binh" and message["content"] == "Gửi lại nhé!"
        assert steps(world, task, "status") == ["continued", "done"] and "gửi lại nhé" in new["brief"] and "overloaded" in new["brief"]
        assert plan.step_key(task, before) != plan.step_key(task, new) and new["agent_key"] == "binh"
        assert refused(room.control.answer, "team_1", task, "x", client_msg_id="n").status == 409
        assert refused(room.control.answer, "team_1", task, " ", client_msg_id="n").status == 400


async def test_vt30_tools_used_or_hard_error_wins():
    world = World()
    Script(world, binh_work=failing("overloaded", tools=1))
    async with running(world) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "failed" and len(world.letters) == 1
        with environ(NAOTA_TEAM_AUTO_RETRIES="0"):
            Script(world, binh_work=failing("overloaded"))
            room.control.unblock("team_1", task, "retry")
            assert (await ends(world, task))["block_kind"] == "failed"
        # one part waits for a calmer model, another breaks for good: the job must not start again by itself
        Script(world, plan="x" + assign("binh") + assign("chi"), binh_work=failing("overloaded"),
               chi_work=lambda p: asyncio.sleep(0.3, failing("overloaded", tools=2)))
        task = give(world)
        room.jobs.wake()
        got = await ends(world, task)
        assert got["block_kind"] == "failed" and steps(world, task, "status")[1:] == ["queued", "failed"]
        assert not [e for e in world.teams.events("team_1", "auto_retry_scheduled") if e["after"]["task_id"] == task]


async def test_vt33_one_reminder_per_stop():
    world = World()
    async with running(world, start=False) as room:
        task, waiting, checking = (give(world) for _ in range(3))
        for one, kind in ((task, "failed"), (waiting, "auto_retry"), (checking, "acceptance_checking")):
            world.jobs.block(one, kind, "lý do")
        world.offset = 23 * HOUR
        room.loop.remind()
        assert not world.letters
        world.offset = 25 * HOUR
        room.loop.remind()
        world.room().loop.remind()
        assert len(world.letters) == 1 and world.letters[0][3] == f"job:{task}"
        assert world.teams.events("team_1", "blocked_reminder")[0]["after"] == {"task_id": task, "blocked_at": world.jobs.get(task)["updated_at"]}


# the owner's buttons

async def test_vt40_priority():
    world = World()
    async with running(world, start=False) as room:
        a, b, c = (give(world) for _ in range(3))

        def order():
            return [t["id"] for t in room.views.queue("team_1")["waiting"]]

        def press(task, on):
            return room.views.prioritize("team_1", task, on, world.jobs.versions["team_1"])
        assert [t["id"] for t in press(c, True)["queue"]["waiting"]] == [c, a, b]
        press(b, True)
        press(c, True)
        assert order() == [c, b, a]
        press(c, False)
        assert order() == [b, a, c]
        no = refused(room.views.prioritize, "team_1", a, True, 0)
        assert no.status == 409 and no.extra["code"] == "queue_changed" and no.extra["queue"]["waiting"]
        world.jobs.cancel(a)
        assert refused(press, a, True).status == 409


async def test_vt41_amend():
    """The fifth example: the late answer stays visible, the leader plans again."""
    world, gate, signals = World(), asyncio.Event(), Recorder()

    async def binh(prompt):
        await gate.wait()
        return "theo yêu cầu cũ"
    script = Script(world, plan=["x" + assign("binh") + assign("chi"), "Bản mới xong"], binh_work=binh)
    async with running(world, signals=signals) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: world.engines.live == 1 and ("chi", "done") in steps(world, task, "agent_key", "status"))
        assert room.control.amend("team_1", task, "màu đỏ") == {"ok": True, "revision": 2}
        await until(lambda: script.seen.count(("an", "plan")) == 2)
        assert "màu đỏ" in world.engines.calls[-1].prompt and "chi work" in world.engines.calls[-1].prompt
        assert (await ends(world, task))["result"] == "Bản mới xong"
        gate.set()
        late = await until(lambda: [m for m in world.sessions.rows.values() if m["content"] == "theo yêu cầu cũ"])
        assert late[0]["meta"]["applied"] is False and late[0]["meta"]["status"] in ("old_revision", "late")
        assert signals.named("emit")[0][:2] == (False, {"chi": 1.0})  # VT43: whoever made the result so far
        assert refused(room.control.amend, "team_1", task, "x").status == 409 and refused(room.control.amend, "team_1", task, " ").status == 400


async def test_vt42_cancel():
    world, never = World(), asyncio.Event()
    Script(world, plan="x" + assign("binh", id="1") + assign("chi", after="1"), work=lambda p: never.wait())
    signals = Recorder()
    async with running(world, signals=signals) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: world.engines.live and ("work", "running") in steps(world, task, "kind", "status"))
        assert await room.control.cancel("team_1", task) == {"ok": True, "previous": "team_running"}
        assert not world.sql("SELECT * FROM agent_busy") and not world.engines.live and not room.jobs.runs
        assert steps(world, task, "status") == ["done", "cancelled", "cancelled"] and world.engines.stopped
        assert (await arefused(room.control.cancel("team_1", task))).status == 409 and not signals.named("emit")
        assert (await arefused(room.control.cancel("team_1", "t_khác"))).status == 404


async def test_vt43_who_made_it():
    world = World()
    Script(world, plan="x" + assign("binh", id="1") + assign("binh", id="2") + assign("chi", id="3"))
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        done = await ends(world, task)
        assert room.control.contributors(done) == {"binh": 0.5, "chi": 0.5}
        room.kit.ports.split_shares = lambda mid, leader, makers: {leader: 0.4, **{k: 0.3 for k in makers}}
        assert room.control.contributors(done) == {"an": 0.4, "binh": 0.3, "chi": 0.3}


# people and leaders changing

async def test_vt50_people_leaving():
    world, gate = World(members=("an", "binh", "chi", "tu")), asyncio.Event()

    async def wait(prompt):
        await gate.wait()
        return "muộn"

    def leave(key):
        world.teams.people["team_1"].remove(key)
        room.control.member_left("team_1", key)
    script = Script(world, plan=["x" + assign("binh") + assign("chi", id="2"), "Đủ rồi: tổng kết"], binh_work=wait, chi_work="phần chi")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: ("chi", "done") in steps(world, task, "agent_key", "status") and world.engines.live == 1)
        leave("binh")
        await until(lambda: script.seen.count(("an", "plan")) == 2)
        assert "phần chi" in world.engines.calls[-1].prompt
        gate.set()
        assert (await ends(world, task))["result"] == "Đủ rồi: tổng kết"
        # the named person leaves
        gate.clear()
        task = give(world, assignee="chi")
        script.answers["chi_work"] = wait
        room.jobs.wake()
        await until(lambda: world.engines.live)
        leave("chi")
        gate.set()
        assert (await ends(world, task))["block_kind"] == "assignee_removed"
        # a helper leaves: whoever asked does the part again
        gate.clear()
        script.answers.update(an_work=["hỏi" + cmd("request_help", agent="tu", question="q"), "tự làm xong"], tu_help=wait)
        task = give(world, assignee="an")
        room.jobs.wake()
        await until(lambda: ("tu", "running") in steps(world, task, "agent_key", "status"))
        leave("tu")
        assert (await ends(world, task))["result"] == "tự làm xong"


async def test_vt51_leader_changes_mid_plan():
    world, gate = World(), asyncio.Event()

    async def slow(prompt):
        await gate.wait()
        return "kế hoạch cũ"
    script = Script(world, an_plan=slow, chi_plan="kế hoạch của Chi")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: world.engines.live)
        world.team["leader_key"] = "chi"
        room.control.leader_changed("team_1")
        gate.set()
        assert (await ends(world, task))["result"] == "kế hoạch của Chi" and script.seen == [("an", "plan"), ("chi", "plan")]


async def test_vt52_closing_loses_to_a_change_elsewhere():
    world = World()
    Script(world, work=["bản 1", "bản 2"])
    async with running(world) as room:
        real = world.jobs.finish

        def finish(task_id, *a):
            world.jobs.finish = real
            world.jobs.amend(task_id, "đổi")  # another process, between posting and closing
            return real(task_id, *a)
        world.jobs.finish = finish
        task = give(world, assignee="binh")
        room.jobs.wake()
        assert (await ends(world, task))["result"] == "bản 2"
        meta = next(m for m in world.sessions.rows.values() if m["content"] == "bản 1")["meta"]
        assert meta["superseded"] is True and meta["applied"] is False and meta["status"] == "old_revision"


async def test_vt53_pause_and_archive():
    world, gate = World(), asyncio.Event()

    async def slow(prompt):
        await gate.wait()
        return "x" + assign("binh")
    Script(world, plan=slow)
    async with running(world) as room:
        task, other = give(world), None
        room.jobs.wake()
        await until(lambda: world.engines.live)
        world.team["status"] = "paused"
        room.control.team_changed("team_1")
        gate.set()
        await until(lambda: world.jobs.get(task)["status"] == "team_queued")
        assert steps(world, task, "status") == ["done", "queued"]
        world.team["status"] = "active"
        room.control.team_changed("team_1")
        assert (await ends(world, task))["status"] == "done"
        gate.clear()
        task, other = give(world), give(world)
        world.jobs.block(other, "failed", "x")
        room.jobs.wake()
        await until(lambda: world.engines.live)
        world.team["status"] = "archived"
        room.control.archive_jobs("team_1")
        assert world.jobs.get(other)["status"] == "cancelled" and world.jobs.get(task)["status"] == "team_running"
        gate.set()
        assert (await ends(world, task))["status"] == "cancelled"


# restarts

def old_steps(world, task, *found):
    """Steps as the first version stored them: no `part`, no `after_json`."""
    world.sql("""CREATE TABLE IF NOT EXISTS team_steps (step_id TEXT PRIMARY KEY, task_id TEXT NOT NULL, team_id TEXT NOT NULL, seq INTEGER NOT NULL,
        kind TEXT NOT NULL, agent_key TEXT NOT NULL, job_revision INTEGER NOT NULL, brief TEXT NOT NULL DEFAULT '',
        input_refs_json TEXT NOT NULL DEFAULT '[]', status TEXT NOT NULL DEFAULT 'queued', parent_step TEXT, result_msg_id INTEGER,
        applied INTEGER NOT NULL DEFAULT 0, note TEXT NOT NULL DEFAULT '', created_at REAL NOT NULL, updated_at REAL NOT NULL, UNIQUE (task_id, seq))""")
    for n, (kind, agent, status, *more) in enumerate(found, 1):
        extra = {"note": "", "parent_step": None, "result_msg_id": None, **(more[0] if more else {})}
        world.sql("INSERT INTO team_steps (step_id, task_id, team_id, seq, kind, agent_key, job_revision, brief, status, parent_step, result_msg_id,"
                  " applied, note, created_at, updated_at) VALUES (?,?,?,?,?,?,1,?,?,?,?,?,?,1,1)",
                  (f"st_old{n}", task, "team_1", n, kind, agent, f"phần {n}", status, extra["parent_step"], extra["result_msg_id"],
                   int(status == "done"), extra["note"]))


def old_running(world, assignee=""):
    task = give(world, assignee=assignee)
    world.jobs.rows[task].update(status="team_running", claimed_by="host:123", claim_expires_at=world.now() + 800)
    return task


async def test_vt60_vt61_old_work_goes_on():
    world = World()
    task = old_running(world)
    mids = [world.sessions.add("s_team_1", "assistant", t, "agent", "an", task_id=task)[0] for t in ("kế hoạch", "câu hỏi")]
    old_steps(world, task, ("plan", "an", "done", {"result_msg_id": mids[0]}), ("work", "binh", "running"),
              ("work", "chi", "waiting", {"result_msg_id": mids[1]}), ("help", "an", "queued", {"parent_step": "st_old3"}), ("work", "chi", "held"))
    world.sql("""CREATE TABLE team_turns (turn_id TEXT PRIMARY KEY, team_id TEXT NOT NULL, agent_key TEXT NOT NULL, role TEXT NOT NULL,
        task_id TEXT, step_id TEXT, engine TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'reserved',
        engine_at REAL, tokens_in INTEGER, tokens_out INTEGER, cost_usd REAL, created_at REAL NOT NULL, settled_at REAL)""")
    world.sql(f"INSERT INTO team_turns (turn_id, team_id, agent_key, role, task_id, step_id, status, engine_at, created_at) VALUES "
              f"('tu_1111111111111111','team_1','binh','work','{task}','st_old2','running',5,1)")
    approval = Recorder(prompt="")
    Script(world)
    async with running(world, approval=approval):
        assert (await ends(world, task))["status"] == "done"
        got = steps(world, task, "kind", "agent_key", "status")
        assert got[1] == ("work", "binh", "interrupted") and got[2] == ("work", "chi", "continued") and got[-1] == ("synthesize", "an", "done")
        copy = steps(world, task)[5]
        assert (copy["brief"], copy["agent_key"]) == ("phần 2", "binh") and world.sql("SELECT status FROM team_turns")[0]["status"] == "interrupted"
        assert len(said(world, "job_resumed")) == 1 and world.teams.events("team_1", "job_resumed_after_restart")[0]["after"]["steps"] == [copy["step_id"]]
        assert steps(world, task)[4]["updated_at"] > steps(world, task)[5]["created_at"]  # held on every earlier one
    world = World()
    task = old_running(world, "binh")
    old_steps(world, task, ("work", "binh", "running"))
    Script(world)
    async with running(world, start=False) as room:
        room.kit.db.rows("SELECT 1")
        world.sql(f"INSERT INTO team_turns (turn_id, team_id, agent_key, role, task_id, step_id, created_at) VALUES ('tu_2','team_1','binh','work','{task}','st_old1',1)")
        await room.loop.recover()  # never reached the model
        assert steps(world, task, "status") == ["queued"] and not said(world, "job_resumed") and world.jobs.get(task)["status"] == "team_queued"


async def test_vt62_when_not_to_go_on():
    for case in ("off", "unclear", "often"):
        world = World()
        task = old_running(world, "binh")
        old_steps(world, task, *([("work", "binh", "interrupted")] * 2 if case == "often" else []), ("work", "binh", "running"))
        world.sql("UPDATE team_steps SET brief = 'gửi'")
        once = Recorder(unclear=lambda key: ["gửi thư"] if case == "unclear" and key == plan.step_key(task, steps(world, task)[-1]) else [])
        Script(world)
        with environ(**({"NAOTA_RESUME_AFTER_RESTART": "off"} if case == "off" else {})):
            async with running(world, once=once) as room:
                got = await ends(world, task)
                assert got["block_kind"] == "interrupted" and got["block_reason"] and not world.engines.calls, case
                assert ("gửi thư" in got["block_reason"]) == (case == "unclear")
                room.control.unblock("team_1", task, "retry")
                assert (await ends(world, task))["status"] == "done" and len(world.engines.calls) == 1


async def test_vt63_vt64_same_key_and_approval_follow():
    assert plan.step_key("t_1", {"kind": "work", "agent_key": "ag_a", "brief": "gửi", "job_revision": 1}) == "team:t_1:1c7acaffaac4e0cd"
    assert plan.step_key("t", {"kind": "work", "agent_key": "a", "brief": "\ud800", "job_revision": 1}).startswith("team:t:")
    world, approval = World(), Recorder()
    task = old_running(world, "binh")
    old_steps(world, task, ("work", "binh", "running", {"note": "approval:c5"}))
    keys = []
    import contextlib
    Script(world)
    async with running(world, approval=approval, tool_scope=lambda f: keys.append(f["once_key"]) or contextlib.nullcontext()):
        assert (await ends(world, task))["status"] == "done"
        old, new = steps(world, task)
        assert keys == [plan.step_key(task, old)] == [plan.step_key(task, new)] and new["note"] == "approval:c5"
        assert approval.named("carry") == [("c5", old["step_id"], new["step_id"])] and approval.named("step_done")[0][0] == "c5"


async def test_vt65_vt66_missing_session_and_once_only():
    world = World()
    task, waiting = old_running(world), give(world)
    old_steps(world, task, ("work", "binh", "running"))
    world.sessions.known.clear()
    acceptance = Recorder(prepare=True)
    async with running(world, start=False, acceptance=acceptance) as room:
        await room.loop.recover()
        assert world.team["status"] == "archived" and {world.jobs.get(t)["status"] for t in (task, waiting)} == {"cancelled"}
        assert world.teams.events("team_1", "session_missing")[0]["after"] == {"session_id": "s_team_1"}
        await room.loop.recover()
        assert len(acceptance.named("resume")) == 1
    fresh = World()
    fresh.db.unlink()
    async with running(fresh) as room:
        await asyncio.sleep(0.1)
        await room.loop.tick()
        assert sorted(p.name for p in fresh.dir.iterdir()) == ["brain"]  # VT72


async def test_l3v2_two_processes_one_job():
    world = World()
    script = Script(world, work=lambda p: asyncio.sleep(0.2, "ok"))
    async with running(world) as one, running(world) as two:
        assert one.jobs.owner != two.jobs.owner
        tasks = [give(world, assignee="binh") for _ in range(3)]
        for _ in range(3):
            one.jobs.wake()
            two.jobs.wake()
            await two.kit.io(two.loop.resume_orphans)
        for task in tasks:
            assert (await ends(world, task))["status"] == "done"
        assert len(script.seen) == 3 and not said(world, "job_resumed")
    world = World()
    Script(world)
    async with running(world, start=False) as dead:  # a process that died leaves its job to the living
        task = give(world, assignee="binh")
        world.jobs.claim(task, dead.jobs.owner, 900, None, None, False, world.jobs.versions["team_1"])
    async with running(world):
        assert (await ends(world, task))["status"] == "done"


# the beat

async def test_vt70_vt71_vt73_beat():
    world, order = World(), []
    async with running(world, start=False) as room:
        room.loop.register("cards", 0, lambda: order.append("cards"), first=True)
        room.loop.register("bad", 0, lambda: 1 / 0)
        room.loop.register("after", 0, lambda: order.append("after"))
        room.loop.register("long", 0, lambda: (order.append("long"), time.sleep(0.5)), beside=True)

        async def own():
            order.append("coroutine")
        room.loop.register("own", 0, own)
        claim, room.jobs.claim_ready = room.jobs.claim_ready, lambda: order.append("claim") or asyncio.sleep(0)
        await room.loop.tick()
        await room.loop.tick()
        await asyncio.sleep(0.1)
        assert order.index("cards") < order.index("claim") < order.index("after") and order.count("long") == 1 and "coroutine" in order
        room.jobs.claim_ready = claim
        Script(world)
        room.start()
        await asyncio.sleep(0.2)
        began, task = time.monotonic(), await room.kit.io(give, world, "x", "binh")
        await room.kit.io(room.jobs.wake)  # from a worker thread
        await ends(world, task)
        assert time.monotonic() - began < 4
        quiet = give(world, "y", "binh")  # nobody wakes it
        assert (await ends(world, quiet))["status"] == "done" and time.monotonic() - began < 14


async def test_vt72_one_bad_team():
    world = World()
    world.teams.add("team_0", ["an"], "an", {})
    Script(world)
    real = world.jobs.queue
    world.jobs.queue = lambda team: 1 / 0 if team == "team_0" else real(team)
    async with running(world) as room:
        give(world, team=world.teams.rows["team_0"])
        task = give(world, assignee="binh")
        room.jobs.wake()
        assert (await ends(world, task))["status"] == "done"


# the Jobs tab

async def test_vt80_vt81_vt82_views():
    world = World()
    marks = Recorder(of_team=lambda team: {ids[0]: "archived", ids[1]: "deleted"})
    async with running(world, start=False, marks=marks, usage=Recorder(for_task={"cost_usd": 1})) as room:
        ids = [give(world, f"v{n}") for n in range(700)]
        for n, task in enumerate(ids):
            if n < 690:
                world.jobs.rows[task].update(status="done", result="r" * 5000, updated_at=1000.0 - n)
        old_ids = ids[:3] + ids[690:691]
        with room.kit.db.write() as con:
            for task in old_ids:
                for n in range(25):
                    room.jobs.steps.insert(con, f"st_{task}{n}", task, "team_1", {"kind": "work", "agent": "ab"[n % 2], "brief": "b \n" * 300}, 1)
        world.jobs.block(ids[690], "failed", "x")
        room.turns.hold_agent("chi", "team_7", "tu_x")
        opened, reads = room.kit.db._open, []
        room.kit.db._open = lambda: reads.append(1) or opened()
        got = room.views.queue("team_1")
        assert len(reads) <= 5  # hundreds of jobs, a handful of reads
        assert len(got["waiting"]) == 9 and got["busy"] == {"chi": "team_7"} and got["version"] == world.jobs.versions["team_1"]
        card = got["blocked"][0]["steps"]
        assert len(card) == 20 and set(card[0]) == {"agent_key", "kind", "status", "brief"} and len(card[0]["brief"]) == 240 and "\n" not in card[0]["brief"]
        assert len(got["finished"]) == 30 and len(got["finished"][0]["result"]) == 4000 and got["finished"][0]["task_id"] == ids[2]
        light = got["archived"][0]
        assert light["agents"] == ["a", "b"] and light["id"] == f"team:{ids[0]}" and "result" not in light and "steps" not in light and not light["cancelled"]
        assert set(light) == {"id", "task_id", "title", "bucket", "status", "cancelled", "created_at", "updated_at", "agents"}
        room.jobs.steps.of_tasks = lambda ids: 1 / 0
        assert len(room.views.queue("team_1")["blocked"]) == 1
        room.post("team_1", "agent", "tin của việc", "an", task_id=ids[2])
        one = room.views.one("team_1", ids[2])
        assert len(one["steps"]) == 25 and len(one["steps"][0]["brief"]) == 900 and one["messages"][0]["content"] == "tin của việc"
        assert one["completion_valid"] is True and one["usage"] == {"turns": 0, "steps": 25, "cost_usd": 1}
        assert {"step_id", "input_refs", "parent_step", "after", "part", "note", "applied", "seq"} <= set(one["steps"][0])
        assert refused(room.views.one, "team_1", "t_x").status == 404 and refused(room.views.queue, "team_1", brain="lạ").status == 404
        assert len(room.jobs.steps.created_between("team_1", 0, 9e12)) == 100 and room.jobs.steps.running_in("team_1") == []


async def test_routes():
    try:
        from fastapi import FastAPI
        from fastapi.testclient import TestClient
    except Exception as exc:
        print("     routes not tried, no test client:", exc)
        return
    from routes.team_room_routes import build_router
    world = World()
    Script(world)
    room, app = world.room(), FastAPI()
    app.include_router(build_router(room))

    @app.on_event("startup")
    async def go():
        room.start()

    def talk():
        brain = {"brain": world.team["brain"]}
        with TestClient(app) as web:
            def post(path, status, **body):
                got = web.post(f"/teams/team_1{path}", params=brain, json=body)
                assert got.status_code == status, (path, got.text)
                return got.json()

            def get(path, status=200, **query):
                got = web.get(f"/teams/team_1{path}", params={**brain, **query})
                assert got.status_code == status, (path, got.text)
                return got.json()
            sent = post("/messages", 200, text="Làm", mentions=["binh"], as_job=True, client_msg_id="a")
            assert post("/messages", 400, text="", client_msg_id="b")["ok"] is False
            assert web.get("/teams/team_1/queue", params={"brain": "x"}).status_code == 404
            task, mid = sent["task_id"], sent["message_id"]
            end = time.monotonic() + 15
            while get(f"/tasks/{task}")["task"]["status"] != "done" and time.monotonic() < end:
                time.sleep(0.05)
            assert get("/queue")["finished"][0]["task_id"] == task and get("/messages", limit=1)["has_more"]
            assert get("/search", q="binh")["results"] and get("/search", 400, q="b")["error"] and get("/turns")["turns"]
            post(f"/messages/{mid}/decision", 200, on=True)
            post(f"/messages/{mid}/accept", 400)
            post(f"/messages/{mid}/reject", 409)
            post(f"/messages/{mid}/replies/binh/retry", 409)
            post(f"/tasks/{task}/amend", 400, text="")
            for path in ("cancel", "extend"):
                post(f"/tasks/{task}/{path}", 409)
            post(f"/tasks/{task}/unblock", 400, action="lạ")
            post(f"/tasks/{task}/unblock", 409, action="retry")
            post(f"/tasks/{task}/answer", 409, answer="x", client_msg_id="z")
            got = post(f"/queue/{task}/priority", 409, on=True, expected_queue_version=0)
            assert got["code"] == "queue_changed" and got["queue"]["ok"]
            web.portal.call(room.close)
    await asyncio.to_thread(talk)


if __name__ == "__main__":
    run_all(globals())
