"""What changed when the room was joined to the rest of the app (LN codes)."""

import asyncio
import re
import hashlib
import json

from team_fakes import Recorder, World, refused, run_all, running, until
from test_team_chat import row, settled
from test_team_jobs import Script, assign, cmd, ends, failing, give, said, steps

import team_words
from team_turn import TurnRequest


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def by_agent(world):
    return [m for m in world.sessions.rows.values() if m["author_kind"] == "agent"]


# the doors to other units

async def test_ln1_ln2_documents_and_skills():
    world, context = World(), Recorder(documents="TÀI LIỆU", skill="cách làm")
    Script(world)
    async with running(world, context=context) as room:
        sent = await room.chat.send("team_1", "[SKILL: viet-thu] x", ["binh"], client_msg_id="a")
        await settled(world, sent["message_id"])
        assert context.named("documents") == [("team_1", False)] and context.named("skill") == [("team_1", "viet-thu")]
        task = give(world, assignee="binh")
        room.jobs.wake()
        await ends(world, task)
        assert context.named("documents")[-1] == ("team_1", True)
        task = give(world)  # planning is part of a job, but has no tools
        room.jobs.wake()
        await ends(world, task)
        assert context.named("documents")[-1] == ("team_1", False)


async def test_ln3_ln4_wake_and_hint():
    world, signals, judge = World(), Recorder(), Recorder()
    world.agents.add("ma")
    async with running(world, start=False, signals=signals, judge=judge) as room:
        await room.chat.send("team_1", "x", ["binh", "ma", "chi"], client_msg_id="a")
        await room.chat.send("team_1", "y", ["chi"], as_job=True, client_msg_id="b")
        await room.chat.send("team_1", "z", client_msg_id="c")
        assert signals.named("wake") == [("binh", "team_1", False), ("chi", "team_1", False), ("chi", "team_1", True), ("an", "team_1", False)]
        assert judge.named("hint") == [("team_1", "x", ["binh", "chi"]), ("team_1", "y", ["chi"]), ("team_1", "z", [])]


async def test_ln5_images_come_with_what_was_typed():
    world = World()
    docs = Recorder(take=lambda team, files, key: [{"name": f["name"], "path": "p", "image": f["name"].endswith("png")} for f in files])
    async with running(world, docs=docs) as room:
        files = [{"name": "a.pdf"}, {"name": "b.png"}]
        for n, text in enumerate(("Xem 📎 a.pdf này", "")):
            sent = await room.chat.send("team_1", text, client_msg_id=str(n), attachments=files)
            await settled(world, sent["message_id"])
            team_id, images, typed = docs.named("describe")[n]
            assert (team_id, [f["name"] for f in images], typed) == ("team_1", ["b.png"], text)
        world.sql("UPDATE team_replies SET status = 'running', turn_id = 'tu_dead' WHERE message_id = 1")
    async with running(world, docs=docs):  # run again after a restart
        await until(lambda: len(docs.named("describe")) == 3)
        assert docs.named("describe")[2][2] == "Xem 📎 a.pdf này"


def test_ln6_whose_model_is_asked_about():
    world = World()
    world.engines.off = {"api-x": "hết", "anthropic-cli": "hỏng"}
    world.engines.order = [("anthropic-cli", "opus"), ("deepseek", "d")]
    room = world.room()
    assert room.turns.runner.choose({"model": "m1", "provider": "api-x"}, True).provider == "deepseek"
    assert world.engines.asked == [("api-x", True, True), ("anthropic-cli", True, False), ("deepseek", True, False)]
    world.engines.asked.clear()
    room.turns.runner.choose({}, False)
    assert world.engines.asked == [("anthropic-cli", False, False), ("deepseek", False, False)]


async def test_ln7_refused_feedback_says_why():
    for error, expected in ((ValueError("Hình này không dùng được."), "Hình này không dùng được."), (ValueError(" "), None), (OSError("đĩa"), None)):
        world = World()

        def fail(*args, error=error):
            raise error
        async with running(world, start=False, feedback=Recorder(react=fail, peer_note=fail)) as room:
            mid = room.post("team_1", "agent", "b", "chi")
            world.engines.script = lambda *a: "ok" + cmd("react", message_id=mid, value="x") + cmd("peer_feedback", message_id=mid, note="n")
            got = await room.turns.run(TurnRequest("team_1", "binh", "member_reply", "x"))
            words = [expected or room.kit.say("op_failed", op=op) for op in ("react", "peer_feedback")]
            assert got.notes == words == world.sessions.get(got.message_id)["meta"]["notes"], error


# telling the owner

async def test_ln8_ln9_a_stop_is_a_note_in_its_own_words():
    world = World(leader=None)
    Script(world, work="hỏng" + cmd("done", outcome="failed", summary="thiếu"))
    async with running(world) as room:
        for task in (give(world), give(world, assignee="binh")):
            room.jobs.wake()
            await ends(world, task)
        assert [letter[2] for letter in world.letters] == ["note", "note"]
        line, letter = said(world, "job_blocked")[-1]["content"], world.letters[-1][1]
        slots = {"title": "Làm tờ rơi", "reason": world.jobs.get(task)["block_reason"]}
        assert line == room.kit.say("job_blocked_line", **slots) and letter == room.kit.say("job_blocked_letter", **slots) and line != letter
        world.offset = 25 * 3600
        world.letters.clear()
        room.loop.remind()
        room.post("team_1", "agent", "@owner ơi", "binh")
        assert {letter[2] for letter in world.letters} == {"waiting"}


# one whole sentence per case

async def test_ln10_each_limit_has_its_own_sentences():
    for cap in ("task_turns", "daily_turns", "task_steps"):
        world = World(**{cap: 1})
        Script(world, plan="x" + assign("binh") + assign("chi"))
        async with running(world) as room:
            task = give(world, by="agent:chat:an")
            room.jobs.wake()
            got = await ends(world, task)
            assert got["block_kind"] == "cap_reached" and got["block_reason"] == room.kit.say(f"why_cap_{cap}", limit=1)
            added = room.control.extend("team_1", task)
            line = said(world, "caps_extended")[0]
            assert added["cap"] == cap and line["task_id"] is None  # LN16
            assert line["content"] == room.kit.say(f"caps_extended_{cap}", title="Làm tờ rơi", added=added["added"], value=added["value"])
            assert (await ends(world, task))["status"] == "done"


async def test_ln11_out_of_quota_is_told_apart():
    for text, shown in (("resets  3pm\n" + "g" * 100, "resets 3pm " + "g" * 66 + "..."), (None, "")):
        world = World()
        world.engines.label = lambda provider: "Claude Max"
        limit = {"until": world.now() + 500, **({"text": text} if text else {})}
        accounts = Recorder(limit_of=limit, max_hops=0)
        Script(world, work=failing("hết lượt"))
        async with running(world, accounts=accounts) as room:
            task = give(world, assignee="binh")
            room.jobs.wake()
            got = await ends(world, task)
            at = room.kit.owner_time(got["not_before"]).strftime("%H:%M")
            slots = {"name": "Binh", "at": at, "n": 1, "max": 3, "title": "Làm tờ rơi"}
            assert got["block_kind"] == "auto_retry" and len(shown) <= 80
            assert got["block_reason"] == room.kit.say("retry_wait_plan", plan="Claude Max", reset=shown, **slots).strip()
            assert room.kit.say("retry_wait", text="hết lượt", **slots) != got["block_reason"]


def test_ln9_ln10_ln11_the_table():
    needs = {"job_blocked_line": "title reason", "job_blocked_letter": "title reason", "retry_wait": "name text at n max title",
             "retry_wait_plan": "name plan reset at n max title"}
    for cap in ("task_turns", "daily_turns", "task_steps"):
        needs.update({f"why_cap_{cap}": "limit", f"caps_extended_{cap}": "title added value"})
    for key, slots in needs.items():
        for words in team_words.WORDS[key]:
            assert set(re.findall(r"{(\w+)}", words)) <= set(slots.split()), (key, words)


# the chat

async def test_ln12_who_will_answer_shows_at_once():
    world, gate = World(), asyncio.Event()

    async def script(*_):
        await gate.wait()
        return [{"type": "error", "content": "hỏng"}]
    world.engines.script = script
    async with running(world, start=False) as room:
        mid = (await room.chat.send("team_1", "x", ["binh", "chi"], client_msg_id="a"))["message_id"]
        first, second = world.packets[:2]
        assert first["type"] == "team_message" and first["message"]["id"] == mid
        assert (second["type"], second["message_id"]) == ("team_replies", mid)
        assert [(r["agent_key"], r["status"]) for r in second["replies"]] == [("binh", "queued"), ("chi", "queued")]
        gate.set()
        await settled(world, mid)
        world.packets.clear()
        await room.replies.retry("team_1", mid, "chi")
        pushed = next(p for p in world.packets if p["type"] == "team_replies")
        assert [(r["agent_key"], r["status"], r["attempt"]) for r in pushed["replies"]] == [("binh", "error", 1), ("chi", "queued", 2)]


async def test_ln13_waiting_for_a_busy_assistant():
    world = World(busy_wait_s=9999)
    async with running(world, start=False) as room:
        room.turns.hold_agent("an", "team_9", "tu_x")
        a, b = [(await room.chat.send("team_1", t, client_msg_id=t))["message_id"] for t in ("một", "hai")]
        await until(lambda: (row(world, a, "an")["reason"], row(world, b, "an")["reason"]) == ("merged", "waiting_busy"))
        assert row(world, b, "an")["status"] == "running"
        assert not (await room.replies.retry("team_1", b, "an"))["retried"]
        world.offset = 601  # it still has not begun, so the owner may start it again
        assert (await room.replies.retry("team_1", b, "an"))["retried"]
        await until(lambda: row(world, b, "an")["reason"] == "waiting_busy")
    world.sql("UPDATE team_replies SET status = 'running', reason = 'waiting_busy', turn_id = 'tu_dead' WHERE message_id = 2")
    world.sql("DELETE FROM agent_busy")
    async with running(world):
        await until(lambda: row(world, b, "an")["status"] == "done")
        assert len(by_agent(world)) == 1


async def test_ln14_content_sha_everywhere():
    world, text = World(), "Hóa đơn 📎"
    async with running(world, start=False, feedback=Recorder(on_messages=lambda ids: {i: {"reaction": "👍", "content_sha": "khác"} for i in ids})) as room:
        task = give(world)
        for kind in ("owner", "agent", "system"):
            room.post("team_1", kind, text, "an" if kind == "agent" else "", task_id=task)
        shown = (room.chat.history("team_1")["messages"] + room.chat.search("team_1", "hoa don")["results"]
                 + room.views.one("team_1", task)["messages"] + [p["message"] for p in world.packets if p["type"] == "team_message"])
        assert len(shown) == 12 and {m["content_sha"] for m in shown} == {sha(text)}


async def test_ln15_opened_job_comes_before_the_answer():
    world = World()
    world.engines.script = lambda *a: "Để em làm" + cmd("open_job", title="Báo giá", brief="b")
    async with running(world, start=False) as room:
        mid = (await room.chat.send("team_1", "làm hộ", ["binh"], client_msg_id="a"))["message_id"]
        got = (await settled(world, mid))[0]
        assert said(world, "job_opened")[0]["id"] < got["result_msg_id"] and len(world.jobs.rows) == 1
        told = [p["message"]["meta"].get("kind") for p in world.packets if p["type"] == "team_message"]
        assert told[:3] == [None, "job_opened", None]

        def leave(*_):  # dropped: the author leaves before the answer is taken
            world.teams.people["team_1"].remove("binh")
            return "Em làm" + cmd("open_job", title="Hai")
        world.engines.script = leave
        mid = (await room.chat.send("team_1", "nữa", ["binh"], client_msg_id="b"))["message_id"]
        assert (await settled(world, mid))[0]["reason"] == "member_left"

        def replaced(*_):  # late: another try has taken the row over
            world.sql("UPDATE team_replies SET turn_id = 'tu_other' WHERE agent_key = 'chi'")
            return "Em làm" + cmd("open_job", title="Ba")
        world.engines.script = replaced
        await room.chat.send("team_1", "tiếp", ["chi"], client_msg_id="c")
        late = await until(lambda: [m for m in by_agent(world) if m["author_ref"] == "chi"])
        assert room.kit.say("job_late") in late[0]["meta"]["notes"]
        assert len(world.jobs.rows) == 1 and len(said(world, "job_opened")) == 1


async def test_ln16_the_owners_message_carries_no_job():
    world, judge, signals = World(), Recorder(), Recorder()
    async with running(world, start=False, judge=judge, signals=signals) as room:
        first = await room.chat.send("team_1", "Làm", ["binh"], as_job=True, client_msg_id="a")
        assert world.sessions.get(first["message_id"])["task_id"] is None
        assert world.jobs.get(first["task_id"])["source_ref"] == f"msg:s_team_1:{first['message_id']}"
        world.jobs.rows[first["task_id"]]["status"] = "done"
        await room.kit.idle()
        woken = []
        room.jobs.wake = lambda: woken.append(1)
        packets, told = len(world.packets), len(judge.calls) + len(signals.calls)
        again = await room.chat.send("team_1", "Làm", ["binh"], as_job=True, client_msg_id="a")
        assert (again["created"], again["task_id"], again["message_id"]) == (False, first["task_id"], first["message_id"])
        assert (len(world.packets), len(judge.calls) + len(signals.calls), woken, len(world.jobs.rows)) == (packets, told, [], 1)
        # saved, but the server died before the job was made
        world.sessions.add("s_team_1", "user", "Hai", "owner", client_msg_id="k", meta={"mentions": ["chi"], "as_job": True})
        got = [await room.chat.send("team_1", "Hai", client_msg_id="k") for _ in range(2)]
        assert got[0]["task_id"] == got[1]["task_id"] and len(world.jobs.rows) == 2 and woken == [1]
        assert signals.named("wake")[-1] == ("chi", "team_1", True)


# jobs

async def test_ln17_the_plan_shows_the_request():
    world = World()
    Script(world, plan="x" + assign("binh") + assign("chi"))
    async with running(world) as room:
        text = "Làm tờ rơi " + "đ" * 5000
        task = give(world, text)
        room.jobs.wake()
        await ends(world, task)
        assert steps(world, task, "kind", "brief")[0] == ("plan", text[:4000]) and steps(world, task, "kind", "brief")[-1] == ("synthesize", "")
        assert "Phần việc:" not in world.engines.calls[0].prompt  # not read twice


async def test_ln18_no_step_without_a_leader():
    world = World(leader=None)
    script = Script(world, plan="x" + assign("binh") + assign("chi"), synthesize="gộp")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "no_leader" and steps(world, task) == []

        def work(prompt):  # the leader goes while the parts are being done
            world.team["leader_key"] = None
            return "phần"
        script.answers["work"] = work
        world.team["leader_key"] = "an"
        room.control.leader_changed("team_1")
        await until(lambda: ("chi", "done") in steps(world, task, "agent_key", "status"))
        assert (await ends(world, task))["block_kind"] == "no_leader" and len(steps(world, task)) == 3
        world.team["leader_key"] = "an"
        room.control.leader_changed("team_1")
        assert (await ends(world, task))["result"] == "gộp" and "" not in steps(world, task, "agent_key")


async def test_ln18_somebody_leaves_a_team_without_a_leader():
    world, gate = World(), asyncio.Event()

    async def wait(prompt):
        await gate.wait()
        return "muộn"
    script = Script(world, plan=["x" + assign("binh") + assign("chi"), "tổng kết"], binh_work=wait, chi_work="phần chi")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        await until(lambda: ("chi", "done") in steps(world, task, "agent_key", "status") and world.engines.live == 1)
        world.team["leader_key"] = None
        world.teams.people["team_1"].remove("binh")
        room.control.member_left("team_1", "binh")
        gate.set()
        assert (await ends(world, task))["block_kind"] == "no_leader" and len(steps(world, task)) == 3
        world.team["leader_key"] = "chi"
        script.answers["chi_plan"] = "tổng kết của Chi"
        room.control.leader_changed("team_1")
        assert (await ends(world, task))["result"] == "tổng kết của Chi"  # divided again, not closed on half the work
        assert "phần chi" in world.engines.calls[-1].prompt


async def test_ln18_answering_without_a_leader():
    world = World(leader=None)
    async with running(world, start=False) as room:
        task = give(world)
        world.jobs.block(task, "failed", "x")
        assert refused(room.control.answer, "team_1", task, "a", client_msg_id="z").status == 409
        assert not world.sessions.rows and steps(world, task) == []


async def test_ln19_a_card_keeps_the_words_in_effect():
    world, lessons = World(), Recorder(extract=lambda text: (text, ["bài"], []))
    approval = Recorder(review="c9")
    Script(world, work="Em xin gửi thư" + cmd("ask_approval", what="gửi"))
    async with running(world, approval=approval, lessons=lessons) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        assert (await ends(world, task))["block_kind"] == "waiting_user"
        step = steps(world, task)[0]
        meta = world.sessions.get(step["result_msg_id"])["meta"]
        assert meta["applied"] is True and meta["status"] == "done" and "superseded" not in meta
        assert (step["status"], step["applied"]) == ("waiting_owner", 0) and len(lessons.named("save")) == 1


async def test_ln20_words_said_in_the_team_chat_during_the_merge():
    world, tries, new = World(members=("an", "binh", "chi", "tu")), [], []

    def merge(prompt):
        tries.append(prompt)
        if len(tries) == 1:
            def say(text, who, **meta):
                new.append(room.post("team_1", "agent", text, who, meta=meta))
            say("ngoài việc", "tu")
            say("bị thay", "binh", superseded=True)
            say("không áp dụng", "binh", applied=False)
            say("lời trưởng nhóm", "an")
            say("giá mới của Binh", "binh")
            for n in range(450):  # more than two pages of chat after it
                room.post("team_1", "owner", str(n))
            say("Chi nói thêm", "chi")
        return f"gộp {len(tries)}"
    Script(world, plan="x" + assign("binh") + assign("chi"), synthesize=merge)
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        assert (await ends(world, task))["result"] == "gộp 2"
        first, second = steps(world, task)[-2:]
        assert json.loads(second["input_refs_json"]) == json.loads(first["input_refs_json"]) + [new[4], new[5]] and second["note"] == "resynth"
    world = World()  # only the merging leader and people outside the job spoke: one merge is enough
    Script(world, plan="x" + assign("an", id="1") + assign("binh", id="2"), synthesize=lambda p: room.post("team_1", "agent", "x", "an") and "gộp")
    async with running(world) as room:
        task = give(world)
        room.jobs.wake()
        assert (await ends(world, task))["result"] == "gộp" and steps(world, task, "kind").count("synthesize") == 1


async def test_ln21_asking_a_teammate_by_any_name():
    world, judge = World(), Recorder()
    world.agents.add("chi", name="Chị Chi")
    async with running(world, start=False, judge=judge) as room:
        async def asks(*who):
            world.engines.script = lambda *a: "ok" + "".join(cmd("ask_peer", **w) for w in who)
            got = await room.turns.run(TurnRequest("team_1", "binh", "member_reply", "x"))
            assert world.sessions.get(got.message_id)["meta"]["notes"] == got.notes
            return judge.named("posted")[-1][0]["asks"], got.notes
        assert await asks({"agent_key": "chi"}, {"agent": "@chị chi"}, {"agent_key": "slug-an"}) == (["chi", "an"], [])
        assert await asks({"agent": "now-chi"}) == (["chi"], [])
        assert await asks({"agent_key": "Lạ"}, {"agent": "Binh"}, {}) == ([], [
            room.kit.say("ask_peer_gone", who="Lạ"), room.kit.say("ask_peer_self"), room.kit.say("ask_peer_gone", who="?")])


if __name__ == "__main__":
    run_all(globals())
