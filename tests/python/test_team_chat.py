"""Sending, reply rows, merging, retrying, history, search, pins, proposals (TC codes)."""

import asyncio
import datetime
import time

from team_fakes import Recorder, World, arefused, block, environ, refused, run_all, running, until


def rows(world, mid=None):
    return world.sql("SELECT * FROM team_replies" + (f" WHERE message_id = {mid}" if mid else "") + " ORDER BY message_id, seq")


def row(world, mid, key):
    return next(r for r in rows(world, mid) if r["agent_key"] == key)


async def settled(world, mid):
    await until(lambda: rows(world, mid) and all(r["status"] in ("done", "error") for r in rows(world, mid)))
    return rows(world, mid)


async def test_tc1_tc2_tc3_who_answers():
    world = World()
    async with running(world) as room:
        one = await room.chat.send("team_1", "Mai mấy giờ mở kho?", client_msg_id="c1")
        assert one["replies"] == ["an"] and one["created"] and one["task_id"] is None  # TC1, TC7
        got = await settled(world, one["message_id"])
        assert (got[0]["status"], got[0]["reason"], got[0]["engine"], got[0]["model"]) == ("done", "", "anthropic-cli", "opus")  # TC22, TC24
        reply = world.sessions.get(got[0]["result_msg_id"])
        assert reply["content"] == "an xong" and reply["reply_to"] == one["message_id"] and reply["role"] == "assistant"
        two = await room.chat.send("team_1", "x", ["chi", "binh", "chi"], client_msg_id="c2")
        assert two["replies"] == ["chi", "binh"]  # TC2
        world.teams.caps["team_1"]["mentions"] = 1
        three = await room.chat.send("team_1", "x", mention_all=True, client_msg_id="c3")
        assert three["replies"] == ["an", "binh", "chi"]  # TC3, leader first, over the limit
        assert not world.jobs.rows and world.team["owner_seen"] == three["message_id"]  # TC7, TC14


async def test_tc4_tc5_tc6_limits_and_departed():
    world = World(mentions=2)
    async with running(world) as room:
        no = await arefused(room.chat.send("team_1", "x", ["an", "binh", "chi"], client_msg_id="a"))
        assert no.status == 400 and "2" in no.text and not world.sessions.rows
        assert (await room.chat.send("team_1", "x", ["an", "binh"], client_msg_id="b"))["replies"] == ["an", "binh"]
        world.agents.add("ma")
        sent = await room.chat.send("team_1", "x", ["ma", "chi"], client_msg_id="c")
        assert sent["replies"] == ["chi"] and "Ma" in sent["notes"][0]
        alone = await room.chat.send("team_1", "x", ["ma"], client_msg_id="d")
        assert alone["replies"] == [] and len(alone["notes"]) == 1  # the leader does not step in
        named = await room.chat.send("team_1", "nhờ @Chi xem", client_msg_id="e")
        assert named["replies"] == ["an"]  # TC6


async def test_tc8_cannot_run_is_still_visible():
    world = World()
    async with running(world) as room:
        world.team["status"] = "paused"
        a = await room.chat.send("team_1", "x", ["binh", "chi"], client_msg_id="a")
        assert a["notes"] == ["team_paused"] and [r["reason"] for r in rows(world, a["message_id"])] == ["team_paused"] * 2
        world.team.update(status="active", leader_key=None)
        b = await room.chat.send("team_1", "x", client_msg_id="b")
        assert b["notes"] == ["no_leader"] and b["replies"] == ["__leader__"]
        world.team["status"] = "paused"
        c = await room.chat.send("team_1", "x", client_msg_id="c")
        assert rows(world, c["message_id"])[0]["agent_key"] == "__leader__" and c["notes"] == ["team_paused"]
        world.team.update(status="active", leader_key="an")
        world.teams.caps["team_1"]["daily_turns"] = 0
        d = await room.chat.send("team_1", "x", client_msg_id="d")
        r = rows(world, d["message_id"])[0]
        assert d["notes"] == ["daily_cap"] and (r["status"], r["reason"], r["detail"]) == ("error", "cap", "daily_turns")
        assert not world.engines.calls


async def test_tc9_same_id_twice_and_at_once():
    world = World()
    docs = Recorder(take=lambda team, files, key: [{"name": f["name"], "path": "p", "image": False} for f in files], room={"max": 9, "used": 0})
    async with running(world, docs=docs) as room:
        args = ("team_1", "Làm đi", ["binh"], False, True, "same", [{"name": "a.pdf"}])
        sent = await asyncio.gather(*(room.chat.send(*args) for _ in range(5)))
        assert sorted(s["created"] for s in sent) == [False] * 4 + [True]
        assert len({s["message_id"] for s in sent}) == 1 and len({s["task_id"] for s in sent}) == 1 and sent[0]["task_id"]
        assert len(docs.named("take")) == 1 and len(world.jobs.rows) == 1


async def test_l3t1_server_died_after_saving():
    world = World()
    async with running(world) as room:
        world.sessions.add("s_team_1", "user", "x", "owner", client_msg_id="k", meta={"mentions": ["binh"], "as_job": False, "notes": []})
        again = await asyncio.gather(*(room.chat.send("team_1", "x", ["binh"], client_msg_id="k") for _ in range(3)))
        assert all(not s["created"] and s["replies"] == ["binh"] for s in again)
        await settled(world, 1)
        await room.chat.send("team_1", "x", ["binh"], client_msg_id="k")
        assert len(world.engines.calls) == 1 and rows(world)[0]["attempt"] == 1


async def test_tc10_tc15_giving_a_job():
    world = World()
    async with running(world, start=False) as room:
        text = "Làm bảng   lương\ntháng 4\n\nXong khi có file bang-luong.xlsx"
        via = {"correlation_id": "q", "kenh": "web"}
        sent = await room.chat.send("team_1", text, ["chi"], as_job=True, client_msg_id="core:q", via=via)
        task = world.jobs.get(sent["task_id"])
        assert task["title"] == "Làm bảng lương tháng 4" and task["intent"] == text and task["assignee_key"] == "chi"
        assert task["source_ref"] == f"msg:s_team_1:{sent['message_id']}" and sent["replies"] == []
        assert world.sessions.get(sent["message_id"])["meta"]["via_core"] == via
        world.team["status"] = "paused"
        long = await room.chat.send("team_1", "a" * 81, as_job=True, client_msg_id="2")
        assert len(world.jobs.get(long["task_id"])["title"]) == 80 and long["notes"] == []


async def test_tc11_tc12_files_and_images():
    world, order = World(), []
    taken = {"full": [], "ok": [{"name": f"{n}.png", "path": f"{n}", "image": True} for n in range(12)]}
    which = {"now": "ok"}
    docs = Recorder(take=lambda *a: taken[which["now"]], room=lambda t: {"max": 3, "used": 3 if which["now"] == "full" else 0},
                    describe=lambda *a: (time.sleep(0.2), order.append("described"), 1 / 0))
    world.engines.script = lambda *a: order.append("asked") or "ok"
    async with running(world, docs=docs) as room:
        sent = await room.chat.send("team_1", "", client_msg_id="f", attachments=[{"name": "x"}] * 12)
        assert sent["text"].startswith("📎 0.png, 1.png") and len(world.sessions.get(sent["message_id"])["meta"]["files"]) == 10
        await settled(world, sent["message_id"])
        assert order == ["described", "asked"]  # and a broken description still lets the answer go
        which["now"] = "full"
        no = await arefused(room.chat.send("team_1", "", client_msg_id="g", attachments=[{"name": "x"}]))
        assert no.status == 400 and "3" in no.text and "trống" not in no.text
        fine = await room.chat.send("team_1", "chữ", client_msg_id="h", attachments=[{"name": "x"}])
        assert "1 file" in fine["notes"][0]


async def test_tc13_refusals():
    world = World()
    async with running(world) as room:
        assert (await arefused(room.chat.send("team_1", "  ", client_msg_id="a"))).status == 400
        assert (await arefused(room.chat.send("team_1", "x"))).status == 400
        assert (await arefused(room.chat.send("team_1", "x", client_msg_id="a", brain="khác"))).status == 404
        world.sessions.known.clear()
        assert (await arefused(room.chat.send("team_1", "x", client_msg_id="a"))).status == 409
        world.team["status"] = "archived"
        assert (await arefused(room.chat.send("team_1", "x", client_msg_id="a"))).status == 409 and not world.sessions.rows


async def test_tc14_tc16_tc50_answers_at_once_and_tells_others():
    world, gate = World(), asyncio.Event()
    judge, signals, approval = Recorder(hint={"decision_id": 7, "agent_key": "chi"}), Recorder(), Recorder()

    async def slow(*_):
        await gate.wait()
        return "ok"
    world.engines.script = slow
    async with running(world, judge=judge, signals=signals, approval=approval) as room:
        sent = await asyncio.wait_for(room.chat.send("team_1", "x", ["binh"], client_msg_id="a", approval_id="card"), 5)
        assert approval.named("asked") == [("card", "team_1")] and signals.named("wake") == [("binh", "team_1", False)]
        assert judge.named("addressed") == [("team_1", sent["message_id"], ["binh"])] and sent["judge"]["decision_id"] == 7
        assert not judge.named("consider")
        gate.set()
        await until(lambda: judge.named("consider") == [("team_1", sent["message_id"])])
        assert rows(world)[0]["status"] == "done"  # considered only after the called ones answered
        assert judge.named("event")[0][1] == "owner_message" and judge.named("posted")[0][0]["applied"]  # TC53, LT66


async def test_tc20_tc21_together_or_in_turn():
    world, seen = World(), []

    async def script(agent, role, prompt, runner):
        seen.append(agent)
        if agent == "chi":
            return [{"type": "error", "content": "hỏng"}]
        await asyncio.sleep(0.2)
        return f"{agent} xong"
    world.engines.script = script
    async with running(world) as room:
        a = await room.chat.send("team_1", "x", ["binh", "chi", "an"], client_msg_id="a")
        got = await settled(world, a["message_id"])
        assert world.engines.most >= 2 and [r["status"] for r in got] == ["done", "error", "done"]
        assert (got[1]["reason"], got[1]["detail"]) == ("engine", "hỏng")
        world.teams.caps["team_1"]["reply_parallel"] = 0
        world.engines.most, seen[:] = 0, []
        await settled(world, (await room.chat.send("team_1", "y", ["binh", "an"], client_msg_id="b"))["message_id"])
        assert world.engines.most == 1 and seen == ["binh", "an"]
        last = world.engines.calls[-1].prompt
        assert last.count("binh xong") == 2  # the second one read the first one's answer


async def test_tc23_busy_in_another_team():
    world = World(busy_wait_s=60)
    world.teams.add("team_2", ["an"], "an", {})
    async with running(world) as room:
        hold = room.kit.process.turn_id()
        assert room.turns.hold_agent("an", "team_2", hold)
        sent = await room.chat.send("team_1", "x", client_msg_id="a")
        await until(lambda: rows(world)[0]["reason"] == "waiting_busy")
        assert rows(world)[0]["detail"] == "Team team_2" and room.turns.busy_elsewhere("team_1", world.teams.members("team_1")) == {"an": "team_2"}
        room.turns.release_agent("an", "team_2", hold)
        assert (await settled(world, sent["message_id"]))[0]["status"] == "done"


async def test_tc26_owner_adds_before_the_answer():
    world, gate = World(), asyncio.Event()

    async def script(agent, role, prompt, runner):
        if "tiếng Nhật" not in prompt:
            await gate.wait()
        return "một câu"
    world.engines.script = script
    async with running(world) as room:
        a = await room.chat.send("team_1", "Soạn thư cảm ơn", ["chi"], client_msg_id="a")
        await until(lambda: world.engines.calls)
        b = await room.chat.send("team_1", "Viết bằng tiếng Nhật nhé", ["chi"], client_msg_id="b")
        assert (await settled(world, b["message_id"]))[0]["reason"] == ""
        old = rows(world, a["message_id"])[0]
        assert (old["status"], old["reason"], old["detail"]) == ("done", "merged", str(b["message_id"]))
        said = [m for m in world.sessions.rows.values() if m["author_kind"] == "agent"]
        assert len(said) == 1 and said[0]["reply_to"] == b["message_id"]
        prompt = world.engines.calls[-1].prompt
        assert prompt.index("Soạn thư") < prompt.rindex("tiếng Nhật") and f"#{a['message_id']}, #{b['message_id']}" in prompt
        assert world.engines.stopped
        await until(lambda: [t["status"] for t in world.sql("SELECT status FROM team_turns ORDER BY created_at")] == ["interrupted", "ok"])
        # sent back to back: even a reply that never began ends as merged or answered
        many = [await room.chat.send("team_1", f"tiếng Nhật {n}", ["binh"], client_msg_id=f"m{n}") for n in range(3)]
        await settled(world, many[2]["message_id"])
        await until(lambda: all(r["status"] == "done" for r in rows(world)))


async def test_tc27_message_for_a_running_step():
    world, gate, box = World(), asyncio.Event(), {}
    steer = Recorder(accepts=True, open=lambda name, turn, read: box.update({name: read}), close=lambda name, turn: box.pop(name))

    async def script(agent, role, prompt, runner):
        if role == "work":
            await gate.wait()
        return f"{role} xong"
    world.engines.script = script
    async with running(world, steer=steer) as room:
        await room.chat.send("team_1", "Làm báo giá", ["binh"], as_job=True, client_msg_id="j")
        await until(lambda: box)
        sent = await room.chat.send("team_1", "đổi giá thành 5", ["binh"], client_msg_id="s")
        text = await until(lambda: steer.named("send"))
        assert text[0] == ("team:team_1:binh", f"[#{sent['message_id']}] đổi giá thành 5")
        await until(lambda: rows(world)[0]["reason"] == "waiting_busy")
        box["team:team_1:binh"]([text[0][1]])
        await until(lambda: (rows(world)[0]["status"], rows(world)[0]["reason"]) == ("running", "steered"))
        gate.set()
        await settled(world, sent["message_id"])
        assert "chỉ xác nhận" in world.engines.of("binh")[-1].prompt and not box


async def test_tc28_retry():
    world = World()
    world.engines.script = lambda *a: [{"type": "error", "content": "hỏng"}]
    async with running(world) as room:
        sent = await room.chat.send("team_1", "x", ["binh"], client_msg_id="a")
        mid = sent["message_id"]
        await settled(world, mid)
        world.engines.script = lambda *a: "được rồi"
        tries = await asyncio.gather(*(room.replies.retry("team_1", mid, "binh") for _ in range(4)))
        assert sorted(t["retried"] for t in tries) == [False] * 3 + [True]
        got = (await settled(world, mid))[0]
        assert (got["status"], got["attempt"]) == ("done", 2) and len(world.engines.calls) == 2
        assert not (await room.replies.retry("team_1", mid, "binh"))["retried"]
        assert sum(m["author_kind"] == "owner" for m in world.sessions.rows.values()) == 1
        # a reply of another assistant has nothing to retry; somebody who left cannot either
        assert (await arefused(room.replies.retry("team_1", got["result_msg_id"], "chi"))).status == 409
        world.sql("UPDATE team_replies SET status = 'error'")
        world.teams.people["team_1"].remove("binh")
        assert (await arefused(room.replies.retry("team_1", mid, "binh"))).status == 409


async def test_tc28_waiting_too_long_and_leader_row():
    world = World(busy_wait_s=9999)
    async with running(world, start=False) as room:
        room.turns.hold_agent("an", "team_9", "tu_x")
        mid = (await room.chat.send("team_1", "x", client_msg_id="a"))["message_id"]
        await until(lambda: rows(world)[0]["reason"] == "waiting_busy")
        world.offset = 590
        assert not (await room.replies.retry("team_1", mid, "an"))["retried"]
        world.offset = 602
        first, second = [await room.replies.retry("team_1", mid, "an") for _ in range(2)]
        assert (first["retried"], second["retried"]) == (True, False)
        room.turns.release_agent("an", "team_9", "tu_x")
        got = (await settled(world, mid))[0]
        assert (got["status"], got["attempt"]) == ("done", 2) and len(world.engines.calls) == 1
        world.team["leader_key"] = None
        b = (await room.chat.send("team_1", "y", client_msg_id="b"))["message_id"]
        assert (await arefused(room.replies.retry("team_1", b, "__leader__"))).status == 409
        world.team["leader_key"] = "chi"
        assert (await room.replies.retry("team_1", b, "__leader__"))["retried"]
        got = await settled(world, b)
        assert [(r["agent_key"], r["reason"]) for r in got] == [("__leader__", "handed_to_leader"), ("chi", "")]


def old_rows(world):
    """What an earlier version left when its process died."""
    world.sql("""CREATE TABLE team_replies (team_id TEXT NOT NULL, message_id INTEGER NOT NULL, agent_key TEXT NOT NULL,
        seq INTEGER NOT NULL DEFAULT 0, status TEXT NOT NULL DEFAULT 'queued', reason TEXT NOT NULL DEFAULT '', detail TEXT NOT NULL DEFAULT '',
        attempt INTEGER NOT NULL DEFAULT 1, turn_id TEXT, result_msg_id INTEGER, engine TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL, updated_at REAL NOT NULL, PRIMARY KEY (team_id, message_id, agent_key))""")
    world.sessions.add("s_team_1", "user", "cũ", "owner", client_msg_id="o1")
    for mid, key, status in ((1, "an", "queued"), (1, "binh", "running"), (1, "chi", "error"), (99, "an", "queued")):
        world.sql("INSERT INTO team_replies (team_id, message_id, agent_key, status, turn_id, created_at, updated_at) VALUES ('team_1',?,?,?,?,1,1)",
                  (mid, key, status, "tu_00112233445566aa" if status == "running" else None))


async def test_tc29_restart():
    world = World()
    old_rows(world)
    async with running(world) as room:
        await until(lambda: sorted(r["status"] for r in rows(world, 1)) == ["done", "done", "error"])
        assert [row(world, 1, k)["attempt"] for k in ("an", "binh", "chi")] == [2, 2, 1] and row(world, 99, "an")["reason"] == "restart"
        assert (await room.replies.retry("team_1", 1, "chi"))["retried"]  # old error rows stay retryable
        async with running(world, start=False) as other:  # a second live process leaves this one's rows alone
            world.engines.script = lambda *a: asyncio.sleep(0.3, "chậm")
            mid = (await room.chat.send("team_1", "x", client_msg_id="z"))["message_id"]
            await other.loop.recover()
            assert row(world, mid, "an")["reason"] != "restart"
            await settled(world, mid)
    for value in ("0", "False", "OFF", "no"):
        world = World()
        old_rows(world)
        with environ(NAOTA_RESUME_AFTER_RESTART=value):
            async with running(world):
                await until(lambda: row(world, 1, "an")["reason"] == "restart")
                assert not world.engines.calls


async def test_tc30_cut_and_tc31_not_applied():
    world, gate = World(), asyncio.Event()

    async def script(agent, *_):
        await gate.wait()
        return "muộn"
    world.engines.script = script
    world.teams.caps["team_1"]["reply_parallel"] = 0
    async with running(world) as room:
        mid = (await room.chat.send("team_1", "x", ["binh", "chi"], client_msg_id="a"))["message_id"]
        await until(lambda: world.engines.calls)
    assert [(r["status"], r["reason"]) for r in rows(world, mid)] == [("error", "interrupted")] * 2
    assert not world.sql("SELECT * FROM agent_busy")
    async with running(world) as room:
        mid = (await room.chat.send("team_1", "y", ["binh"], client_msg_id="b"))["message_id"]
        await until(lambda: len(world.engines.calls) == 2)
        world.teams.people["team_1"].remove("binh")
        gate.set()
        got = (await settled(world, mid))[0]
        assert (got["status"], got["reason"]) == ("done", "member_left") and got["result_msg_id"]


async def test_reasons_of_failed_rows():
    world = World()
    async with running(world) as room:
        async def outcome(n, script):
            world.engines.script = script
            got = (await settled(world, (await room.chat.send("team_1", "x", client_msg_id=str(n)))["message_id"]))[0]
            return got["reason"], got["detail"]
        long = "e" * 600
        assert await outcome(1, lambda *a: [{"type": "final", "content": long, "is_error": True}]) == ("engine", long)
        assert (await outcome(2, lambda *a: [{"type": "final", "content": "x", "auth_refresh_race": True}]))[0] == "auth"
        world.engines.build_error = "chưa cấu hình"
        assert await outcome(3, lambda *a: "x") == ("engine_unavailable", "chưa cấu hình")
        world.engines.build_error = None
        room.turns.hold_agent("an", "team_9", "tu_x")
        assert (await outcome(4, lambda *a: "x"))[0] == "busy"


async def test_tc40_open_job_quota_by_owner_day():
    world = World(auto_jobs=2)
    ask = "Để em làm" + block('{"op":"open_job","title":"' + "t" * 130 + '","brief":"' + "b" * 4100 + '"}')
    world.engines.script = lambda *a: ask
    hanoi = datetime.timezone(datetime.timedelta(hours=7))
    midnight = datetime.datetime.now(hanoi).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    for _ in range(2000):  # L3-T2: noise in the log
        world.teams.log("team_1", "other", "host", None, {})
    for back in (-60, 60):  # L3-T3: one before the owner's midnight, one after
        world.teams.log("team_1", "job_opened", "chat:binh", None, {"task_id": "t_old"})
        world.teams.log_rows[-1]["created_at"] = midnight + back
    world.offset = max(0, midnight + 120 - time.time())
    async with running(world, start=False, owner_tz=lambda: hanoi) as room:
        a = await room.chat.send("team_1", "làm hộ", ["binh", "chi"], client_msg_id="a")
        await settled(world, a["message_id"])
        assert len(world.jobs.rows) == 1  # one message, one job, though both wanted it
        task = next(iter(world.jobs.rows.values()))
        assert len(task["title"]) == 120 and len(task["intent"]) == 4000 and task["created_by"].startswith("agent:chat:")
        assert task["source_ref"] == f"chat:s_team_1:{a['message_id']}" and task["assignee_key"] == ""
        line = next(m for m in world.sessions.rows.values() if m["meta"].get("kind") == "job_opened")
        assert line["meta"]["from_chat"] is True and line["task_id"] == task["id"]
        b = await room.chat.send("team_1", "nữa", ["chi"], client_msg_id="b")
        got = await settled(world, b["message_id"])
        assert len(world.jobs.rows) == 1 and any("Hôm nay" in n for n in world.sessions.get(got[0]["result_msg_id"])["meta"]["notes"])
        prompt = world.engines.calls[-1].prompt
        assert "open_job" not in prompt and "propose_job" not in prompt  # quota gone, and Chi does not lead


async def test_tc41_proposals():
    world, signals = World(auto_jobs=0), Recorder()
    one = block('{"op":"propose_job","title":"Bảng giá","brief":"đủ 5 mục"}')
    world.engines.script = lambda agent, *a: "Đề xuất" + one + one
    async with running(world, start=False, signals=signals) as room:
        ids = []
        for n in range(2):
            sent = await room.chat.send("team_1", "x", client_msg_id=str(n))
            ids.append((await settled(world, sent["message_id"]))[0]["result_msg_id"])
        assert "propose_job" in world.engines.calls[0].prompt
        meta = world.sessions.get(ids[0])["meta"]
        assert meta["proposal"] == {"title": "Bảng giá", "brief": "đủ 5 mục"} and len(meta["notes"]) == 1
        first = room.chat.accept("team_1", ids[0])
        assert room.chat.accept("team_1", ids[0]) == first and world.jobs.get(first["task_id"])["source_ref"] == f"proposal:s_team_1:{ids[0]}"
        assert refused(room.chat.reject, "team_1", ids[0]).status == 409
        assert room.chat.reject("team_1", ids[1])["changed"] and not room.chat.reject("team_1", ids[1])["changed"]
        assert refused(room.chat.accept, "team_1", ids[1]).status == 400 and refused(room.chat.reject, "team_1", 1).status == 409
        assert [a[:2] for a in signals.named("emit")] == [(True, {"an": 1.0}), (False, {"an": 1.0})]
        assert sum(p["type"] == "team_message" and p["message"]["id"] == ids[0] for p in world.packets) == 2


async def test_tc42_tc71_calling_the_owner():
    world = World()
    async with running(world, start=False) as room:
        def asks(text, who="an"):
            return world.sessions.get(room.post("team_1", "agent", text, who))["meta"].get("asks_owner")
        for text in ("@Chủ nhóm xem nhé", "a @CHỦ TEAM", "@chu nhom, ơi", "@owner!", "@Chu\u0309 nho\u0301m."):
            assert asks(text) is True, text
        assert not asks("@Chủ nhómx") and not asks("@owner2") and not asks("me@owner.vn") and not asks("@Chủ nhóm", "binh")
        assert len(world.letters) == 5 and "@" not in world.letters[0][1] and "xem nhé" in world.letters[0][1]
        world.team.update(leader_key=None, notify=False)
        assert asks("@owner", "binh") is True and len(world.letters) == 5
        mid = room.post("team_1", "system", "x", client_msg_id="once")
        assert room.post("team_1", "system", "x", client_msg_id="once") == mid and world.team["touched"]
        assert await room.kit.apost("team_1", "system", "y") > mid
    broken = world.room(push=lambda packet: 1 / 0)
    assert broken.post("team_1", "system", "z")


async def test_tc51_tc52_volunteers():
    world, judge = World(), Recorder(volunteer_info={"clarify": False})
    fail = {"on": True}
    world.engines.script = lambda agent, *a: [{"type": "error", "content": "x"}] if agent == "chi" and fail["on"] else "ý mới"
    async with running(world, judge=judge) as room:
        mid = room.post("team_1", "agent", "giá 5", "an")
        picks = [{"agent_key": "binh"}, {"agent_key": "chi", "clarify": True, "missing": "<b>" + "m" * 300}]
        await room.kit.io(room.replies.run_volunteers, "team_1", mid, picks)  # from a worker thread
        await until(lambda: len(judge.named("outcome")) == 2)
        assert world.engines.most == 1 and judge.named("outcome")[0][3] and judge.named("outcome")[1][3] is None
        prompt = world.engines.of("chi")[0].prompt
        assert "<chat_data>" in prompt and "m" * 201 not in prompt
        assert world.sql("SELECT role FROM team_turns")[0]["role"] == "member_volunteer"
        fail["on"] = False
        assert (await room.replies.retry("team_1", mid, "chi"))["retried"]
        await until(lambda: len(judge.named("outcome")) == 3 and judge.named("outcome")[2][3])


async def test_tc60_history():
    world, moods = World(), Recorder(on_messages=lambda ids: {ids[-1]: {"reaction": "👍"}})
    async with running(world, start=False, feedback=moods) as room:
        task, _ = world.jobs.enqueue(world.team, "Tên việc", "x", "msg:s:1", "", "", "owner")
        for n in range(45):
            world.sessions.add("s_team_1", "user", str(n), "owner", ts=1000.0 + n // 10, task_id=task if n == 44 else None)
        page = room.chat.history("team_1")
        assert len(page["messages"]) == 30 and page["has_more"] and page["messages"][-1]["task_title"] == "Tên việc"
        assert page["messages"][-1]["reaction"] == "👍" and world.sessions.reads <= 2
        first = page["messages"][0]
        rest = room.chat.history("team_1", first["ts"], first["id"], 200)
        assert [m["content"] for m in rest["messages"]] == [str(n) for n in range(15)] and not rest["has_more"]
        assert refused(room.chat.history, "team_1", brain="lạ").status == 404


async def test_tc61_search():
    world = World()
    async with running(world, start=False) as room:
        texts = ["Hóa đơn tháng 3 đã gửi", "x" * 300 + " Ho\u0301a đơn Mac " + "y" * 300, "hóa chất", "İİİİ ßß hoá ĐƠN"]
        for text in texts:
            room.post("team_1", "owner", text)
        found = room.chat.search("team_1", "hoa don")["results"]
        assert [r["id"] for r in found] == [4, 2, 1] and found[2]["snippet"] == texts[0] and "ĐƠN" in found[0]["snippet"]
        mac = found[1]["snippet"]
        assert mac.startswith("...") and mac.endswith("...") and "Ho\u0301a đơn" in mac and 200 <= len(mac) <= 210
        assert room.chat.search("team_1", "ĐƠN hoa", 1)["results"][0]["id"] == 4
        assert refused(room.chat.search, "team_1", " đ ").status == 400 and room.chat.search("team_1", "ab" * 9999)["results"] == []


async def test_tc62_tc63_pins_and_turns():
    world, signals = World(), Recorder()
    async with running(world, signals=signals) as room:
        mid = room.post("team_1", "agent", "giá là 5", "binh")
        assert room.chat.decide("team_1", mid, True) == {"ok": True} and world.sessions.get(mid)["meta"]["decision"] is True
        await settled(world, (await room.chat.send("team_1", "x", client_msg_id="a"))["message_id"])
        assert "ĐÃ GHIM" in world.engines.calls[0].prompt
        room.chat.decide("team_1", mid, False)
        assert world.sessions.get(mid)["meta"]["decision"] is False and signals.named("retract") == [(f"decision:{mid}",)]
        assert refused(room.chat.decide, "team_1", 999, True).status == 404
        assert [t["role"] for t in room.chat.turns("team_1")["turns"]] == ["leader_reply"]


async def test_tc70_typing():
    world, gate = World(), asyncio.Event()

    async def script(*_):
        await gate.wait()
        return "ok"
    world.engines.script = script
    async with running(world) as room:
        await room.chat.send("team_1", "x", client_msg_id="a")
        await until(lambda: room.turns.typing("team_1"))
        shown = [p for p in world.packets if p["type"] == "team_typing"]
        assert shown[0]["typing"][0]["agent_key"] == "an" and set(shown[0]["typing"][0]) == {"agent_key", "role", "engine_at"}
        gate.set()
        await until(lambda: [p for p in world.packets if p["type"] == "team_typing"][-1]["typing"] == [])


def test_l3t3_owner_day():
    world = World()
    for hours in (-11, 0, 7, 13):
        zone = datetime.timezone(datetime.timedelta(hours=hours))
        start = world.room(owner_tz=lambda: zone).kit.day_start()
        assert datetime.datetime.fromtimestamp(start, zone).strftime("%H:%M:%S") == "00:00:00" and 0 <= world.now() - start < 86401


if __name__ == "__main__":
    run_all(globals())
