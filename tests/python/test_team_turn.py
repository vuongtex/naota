"""One turn: admission, holds, models, prompts, reading, accepting, books (LT codes)."""

import asyncio
import json
import sqlite3
import time
from pathlib import Path

from team_fakes import Recorder, World, block, environ, run_all, running, until

import team_directives as directives
import team_prompts as prompts
from team_engine import Reader, SlotGate, slot_limits, timeout_s
from team_kit import sha_text
from team_turn import TurnRequest
from team_turn_store import LEASE_S


def ask(key="binh", role="member_reply", **more):
    return TurnRequest("team_1", key, role, "Trả lời đi.", **more)


def job(world, room, created_by="owner", source="pulse:x:y", **more):
    task_id, _ = world.jobs.enqueue(world.team, "Việc A", "Làm A", source, "", "an", created_by, **more)
    world.jobs.claim(task_id, room.jobs.owner, 900, None, None, False, world.jobs.versions["team_1"])
    return world.jobs.get(task_id)


def step(kind="work", agent="binh", revision=1, **more):
    return {"step_id": "st_0", "kind": kind, "agent_key": agent, "brief": "gửi", "job_revision": revision, "input_refs": [], **more}


def turns(world):
    return world.sql("SELECT * FROM team_turns ORDER BY created_at, turn_id")


def says(*events):
    return lambda *a: list(events)


def final(content="ok", **more):
    return {"type": "final", "content": content, **more}


# may it run

async def test_lt1_lt2_caps_and_the_last_place():
    world = World(task_turns=2, daily_turns=5)
    async with running(world, start=False) as room, running(world, start=False) as other:
        task = job(world, room)
        got = await asyncio.gather(*(r.turns.run(ask(k, "work", task=task, step=step(agent=k)))
                                     for r in (room, other) for k in ("an", "binh", "chi")))
        assert sorted(g.status for g in got) == ["cap"] * 4 + ["done"] * 2 and {g.reason for g in got if g.status == "cap"} == {"task_turns"}
        more = await asyncio.gather(*(r.turns.run(ask(k)) for r in (room, other) for k in ("an", "binh", "chi")))
        assert sum(g.status == "done" for g in more) == 3 and {g.reason for g in more if g.status == "cap"} == {"daily_turns"}
        assert room.turns.usage_today("team_1") == {"today": 5, "cap": 5}  # LT73


async def test_lt3_lt4_refunds_and_the_server_ledger():
    world = World()
    ledger = Recorder(reserve=True, capped=False)
    async with running(world, start=False, ledger=ledger) as room:
        world.engines.build_error = "thiếu khoá"
        got = await room.turns.run(ask())
        assert (got.status, got.touched, got.error) == ("error", False, "thiếu khoá")  # LT24
        assert turns(world)[0]["status"] == "refunded" and len(ledger.named("refund")) == 1
        world.engines.build_error = None
        world.engines.script = says({"type": "error", "content": "hỏng"})
        assert (await room.turns.run(ask())).touched and turns(world)[1]["status"] == "error" and turns(world)[1]["engine_at"]
        assert len(ledger.named("refund")) == 1 and ledger.named("settle")[0][1] == "error" and len(ledger.named("mark")) == 1
        ledger.answers["reserve"] = False
        got = await room.turns.run(ask())
        assert (got.status, got.reason) == ("cap", "server_ceiling") and turns(world)[2]["status"] == "refunded"
        world.engines.script = says(final())
        ledger.answers.update(reserve=lambda *a: 1 / 0, capped=True)
        got = await room.turns.run(ask())
        assert (got.status, got.kind) == ("error", "internal") and turns(world)[3]["status"] == "refunded"
        ledger.answers.update(capped=False, mark=lambda *a: 1 / 0, settle=lambda *a: 1 / 0)
        assert (await room.turns.run(ask())).status == "done"


async def test_lt5_one_at_a_time_in_order():
    world, order = World(), []

    async def script(agent, role, prompt, runner):
        order.append(runner.label)
        await asyncio.sleep(0.05)
        return "ok"
    world.engines.script = script
    world.teams.add("team_2", ["binh"], "binh", {})
    async with running(world, start=False) as room:
        tasks = []
        for _ in range(4):
            tasks.append(asyncio.create_task(room.turns.run(ask())))
            await asyncio.sleep(0.02)
        elsewhere = await room.turns.run(TurnRequest("team_2", "binh", "leader_reply", "x"))
        got = [await t for t in tasks]
        assert elsewhere.status == "done" and world.engines.most == 2  # another team runs alongside
        assert [label for label in order if label != elsewhere.turn_id] == [g.turn_id for g in got]


async def test_lt5_whole_agent_holds():
    world = World(busy_wait_s=1)
    async with running(world, start=False) as room:
        waits, began = [], time.monotonic()
        assert room.turns.hold_agent("binh", "team_9", "tu_other") and not room.turns.hold_agent("binh", "team_1", "tu_more")
        got = await room.turns.run(ask(on_wait=waits.append))
        assert got.status == "busy_long" and time.monotonic() - began >= 1 and waits[0]["team_id"] == "team_9"
        assert turns(world)[0]["status"] == "refunded" and room.turns.agent_busy("binh")
        room.turns.release_agent("binh", "team_9", "tu_other")
        gate = asyncio.Event()
        world.engines.script = lambda *a: gate.wait()
        running_turn = asyncio.create_task(room.turns.run(ask()))
        await until(lambda: world.engines.live)
        assert not room.turns.hold_agent("binh", "team_9", "tu_other") and room.turns.busy_agents() == ["binh"]
        assert room.turns.busy_elsewhere("team_2", [{"agent_key": "binh"}]) == {}  # does not stop another team
        running_turn.cancel()
        await asyncio.wait({running_turn})
        assert not room.turns.agent_busy("binh") and turns(world)[1]["status"] == "interrupted"  # LT55, LT3
        assert world.engines.stopped == [turns(world)[1]["turn_id"]]


async def test_lt6_leases():
    world = World()
    async with running(world, start=False) as room:
        store = room.turns.store
        assert LEASE_S == 900 and store.take("binh", "team_1", "tu_a") is None
        assert world.sql("SELECT agent_key, lease_until FROM agent_busy")[0]["agent_key"] == "binh#team_1"
        world.offset = 899
        assert store.take("binh", "team_1", "tu_b")["turn_id"] == "tu_a"
        world.offset = 901
        assert store.take("binh", "team_1", "tu_b") is None and not store.renew("binh", "team_1", "tu_a")
        store.release("binh", "team_1", "tu_a")  # late: must not free the next holder
        assert store.take("binh", "team_1", "tu_c")["turn_id"] == "tu_b"
        store.release("binh", "team_1", "tu_b")
        assert store.take("binhx", "team_1", "tu_d") is None and store.take("binh", "t", "tu_e", whole=True) is None

        # a renewal that fails now and then is fine; a rival is not
        room.turns.keep_every_s, renew, fails = 0.02, store.renew, {"left": 3}

        def shaky(*args):
            fails["left"] -= 1
            if fails["left"] >= 0:
                raise sqlite3.OperationalError("database is locked")
            return renew(*args)
        store.renew = shaky
        world.engines.script = lambda *a: asyncio.sleep(0.3, "ok")
        assert (await room.turns.run(ask("chi"))).status == "done" and fails["left"] < 0

        def rival(*a):
            world.sql("UPDATE agent_busy SET turn_id = 'tu_z' WHERE agent_key = 'chi#team_1'")
            return asyncio.sleep(0.3, "muộn")
        world.engines.script = rival
        got = await room.turns.run(ask("chi"))
        assert (got.status, got.reason, got.applied) == ("lease_lost", "busy_taken", False)
        assert world.sessions.get(got.message_id)["meta"]["lease_lost"] == "busy_taken"
        assert world.sql("SELECT turn_id FROM agent_busy WHERE agent_key = 'chi#team_1'")[0]["turn_id"] == "tu_z"
        world.sql("DELETE FROM agent_busy")
        store.renew = lambda *a: 1 / 0

        def jump(*a):
            world.offset += 901
            return asyncio.sleep(0.2, "x")
        world.engines.script = jump
        assert (await room.turns.run(ask("chi"))).reason == "store_error"


async def test_lt7_job_moved_to_another_process():
    world, mine = World(), {"yes": True}
    async with running(world, start=False) as room:
        task = job(world, room)

        def take_away(*a):
            mine["yes"] = False
            return "xong"
        world.engines.script = take_away
        request = ask(role="work", task=task, step=step(), still_mine=lambda: mine["yes"])
        got = await room.turns.run(request)
        assert (got.status, got.reason, got.applied) == ("lease_lost", "job_lost", False) and got.message_id
        got = await room.turns.run(ask(role="work", task=task, step=step(), still_mine=lambda: False))
        assert got.reason == "job_lost" and not got.touched and len(world.engines.calls) == 1


async def test_lt8_authority_is_the_row_at_admission():
    world = World()
    world.sql("CREATE TABLE team_authority (id INTEGER PRIMARY KEY, team_id TEXT, leader_key TEXT, grant_json TEXT, granted_at REAL, revoked_at REAL)")
    world.sql("INSERT INTO team_authority VALUES (1,'team_1','an','{}',1,NULL)")
    ops = Recorder(run=["đã làm"], describe="Được tự mở việc.")

    def script(*a):
        world.sql("UPDATE team_authority SET revoked_at = 2")
        world.sql("INSERT INTO team_authority VALUES (2,'team_1','an','{}',3,NULL)")
        return "ok" + block('{"op":"set_cap","cap":"x"}') * 11
    world.engines.script = script
    async with running(world, start=False, leader_ops=ops) as room:
        got = await room.turns.run(ask("an", "leader_reply"))
        args = ops.named("run")[0]
        assert args[3] == 1 and len(args[4]) == 10 and turns(world)[0]["authority_id"] == 1  # LT58: ten a turn
        assert "đã làm" in got.notes and "Được tự mở việc." in world.engines.calls[0].prompt
        world.engines.script = lambda *a: "ok" + block('{"op":"set_cap"}')
        got = await room.turns.run(ask("binh"))
        assert turns(world)[1]["authority_id"] is None and "set_cap" in got.notes[0] and len(ops.named("run")) == 1


async def test_lt9_paused_team():
    world = World()
    async with running(world, start=False) as room:
        task = job(world, room)
        world.team["status"] = "paused"
        assert (await room.turns.run(ask())).status == "team_paused" and not turns(world)
        assert (await room.turns.run(ask(role="work", task=task, step=step()))).status == "done"
        world.team["status"] = "active"
        room.turns.hold_agent("binh", "team_9", "tu_x")
        world.teams.caps["team_1"]["busy_wait_s"] = 60
        waiting = asyncio.create_task(room.turns.run(ask()))
        await asyncio.sleep(0.2)
        world.team["status"] = "archived"
        assert (await waiting).status == "team_paused" and turns(world)[-1]["status"] == "refunded"


async def test_lt10_observed_jobs():
    world = World(task_turns=5)
    async with running(world, start=False) as room:
        cap = room.turns.task_cap
        task = {"created_by": "owner", "source_ref": "msg:s:1"}
        assert cap(world.team, task) == 5
        world.team["quality"] = {"enabled": True, "mode": "observe", "chosen_at": 1}
        assert cap(world.team, task) is None and cap(world.team, dict(task, created_by="user")) is None
        for other in (dict(task, created_by="agent:chat:an"), dict(task, source_ref="leader:tu#op1"), dict(task, source_ref="mandate:3")):
            assert cap(world.team, other) == 5
        world.teams.granted = {"task_turns": 9}
        assert cap(world.team, task) == 9
        world.teams.reset = {"task_turns"}
        assert cap(world.team, task) == 5


# which model

async def test_lt20_to_lt23_choosing():
    world = World()
    async with running(world, start=False) as room:
        choose, binh = room.turns.runner.choose, world.agents.rows["binh"]
        assert choose(binh, False).provider == "anthropic-cli" and not choose(binh, False).notes
        binh.update(model="m9", provider="openai-oauth", effort="high")
        world.engines.efforts = {"anthropic-cli": "low", "api-x": "mid"}
        got = choose(binh, False)
        assert (got.provider, got.model, got.effort) == ("openai-oauth", "m9", "high")
        world.engines.off = {"openai-oauth": "cần đăng nhập lại"}
        got = choose(binh, False)
        assert (got.provider, got.effort) == ("anthropic-cli", "low") and "cần đăng nhập lại" in got.notes[0] and "m9" in got.notes[0]
        world.engines.off["anthropic-cli"] = "x"
        assert choose(binh, False).provider == "api-x" and choose(binh, False).effort == "mid"
        world.engines.off["api-x"] = "x"
        assert choose(binh, False).provider == "anthropic-cli"  # LT22: the main model tells its own error
        world.engines.off = {}
        binh.update(model="g4", provider="grok-cli")  # LT23
        assert choose(binh, True).provider == "grok-cli" and choose(binh, False).provider == "anthropic-cli"
        binh.update(model="")
        assert choose(binh, False).effort == "high"  # LT27: the assistant follows the main model


def accounts_world():
    world = World()
    pool = [{"id": n, "name": f"tk{n}"} for n in range(3)]
    state = {"now": 0}

    def rest(provider, account, until_ts, text):
        state["now"] += 1
        return pool[state["now"]] if state["now"] < len(pool) else None
    limited = lambda provider, text: {"until": None} if text == "hết lượt" else None  # noqa: E731
    world.extra["accounts"] = Recorder(current=lambda p: pool[state["now"]] if state["now"] < 3 else None, rest=rest, limit_of=limited,
                                       printed_limit=limited, max_hops=2)
    world.extra["usage"] = Recorder()
    return world


async def test_lt25_accounts_of_one_plan():
    world = accounts_world()
    world.engines.script = lambda agent, role, prompt, r: "xong" if r.account["id"] == 1 else says({"type": "error", "content": "hết lượt"})()
    async with running(world, start=False) as room:
        got = await room.turns.run(ask())
        assert got.status == "done" and "tk0" in got.notes[0] and "tk1" in got.notes[0] and len(turns(world)) == 1
        assert [u[0]["status"] for u in world.extra["usage"].named("record")] == ["error", "ok"]  # LT71
        world.engines.script = says({"type": "tool_call", "name": "gui"}, {"type": "error", "content": "hết lượt"})
        got = await room.turns.run(ask(role="work", task=job(world, room), step=step()))
        assert got.tools == 1 and got.limit and len(world.engines.calls) == 3 and len(world.extra["accounts"].named("rest")) == 2
        world.engines.script = says(final("hết lượt"))  # LT51: printed as if it were an answer
        got = await room.turns.run(ask())
        assert got.status == "error" and got.error == "hết lượt" and got.message_id is None
        world.engines.script = says(final("Khách hỏi vì sao hết lượt gọi miễn phí."))
        assert (await room.turns.run(ask())).status == "done"


async def test_lt26_signed_out():
    accounts = Recorder(is_signed_out=lambda p, text: "đăng nhập" in text)
    world = World()
    async with running(world, start=False, accounts=accounts) as room:
        world.engines.script = says({"type": "error", "content": "cần đăng nhập"})
        got = await room.turns.run(ask())
        assert got.kind == "auth" and accounts.named("signed_out") == [("anthropic-cli", "cần đăng nhập")] and len(world.engines.calls) == 1


# tools

async def test_lt30_text_only_is_locked():
    world = World()
    async with running(world, start=False) as room:
        world.engines.locked = None
        got = await room.turns.run(ask())
        assert not got.touched and not world.engines.calls and turns(world)[0]["status"] == "refunded"
        world.engines.locked = True
        for role in ("plan", "synthesize"):
            await room.turns.run(ask("an", role, task=job(world, room, source=f"pulse:{role}"), step=step(role, "an")))
            assert world.engines.calls[-1].tools["text"]
        folder = Path(world.engines.calls[-1].tools["cwd"])
        assert not folder.exists()
        world.engines.script = says({"type": "tool_use", "name": "x"}, final("đã làm"))
        got = await room.turns.run(ask())
        assert got.status == "error" and got.message_id is None and got.tools == 1 and turns(world)[-1]["status"] == "error"


async def test_lt31_lt33_lt35_where_a_step_works():
    import contextlib
    world, scopes = World(), []
    gate = Recorder(can_gate=(True, ""), open="g1", close={"blocked": 1}, usable=["Codex"])

    def scope(facts):
        scopes.append(facts)
        return contextlib.nullcontext()
    async with running(world, start=False, gate=gate, tool_scope=scope) as room:
        task, brain = job(world, room), world.team["brain"]

        def go():
            return room.turns.run(ask(role="work", task=task, step=step(), once_key="team:x:y"))
        await go()
        assert world.engines.calls[-1].tools["cwd"] == brain and world.engines.calls[-1].tools["mode"] == "full" and not gate.calls
        world.team["folder"] = str(world.dir / "mất")
        await go()
        assert world.engines.calls[-1].tools["cwd"] == brain
        (world.dir / "ghim").mkdir()
        world.team.update(folder=str(world.dir / "ghim"), authority="gated")
        got = await go()
        assert world.engines.calls[-1].tools["cwd"] == world.team["folder"] and world.engines.calls[-1].tools["gate_id"] == "g1"
        assert got.gate_report == {"blocked": 1} and scopes[-1]["once_key"] == "team:x:y" and scopes[-1]["gate_id"] == "g1"
        world.team["folder"], world.engines.home = "", ("openai-oauth", "gpt")
        await go()
        assert Path(world.engines.calls[-1].tools["cwd"]) == Path(brain) / "teams" / "team_1"
        world.engines.script = lambda *a: 1 / 0
        await go()
        assert len(gate.named("close")) == 3  # LT32: closed after an error too


async def test_lt32_no_gate_no_run():
    world = World()
    world.team["authority"] = "gated"
    gate = Recorder(can_gate=(False, "không hỏi được"), usable=["ChatGPT", "Claude Code"])
    async with running(world, start=False, gate=gate) as room:
        task = job(world, room)
        got = await room.turns.run(ask(role="work", task=task, step=step()))
        assert not got.touched and "không hỏi được" in got.error and "ChatGPT, Claude Code" in got.error and turns(world)[0]["status"] == "refunded"
        gate.answers.update(can_gate=(True, ""), open=lambda *a: 1 / 0)
        got = await room.turns.run(ask(role="work", task=task, step=step()))
        assert not got.touched and not world.engines.calls


# what it reads

async def test_lt40_to_lt46_the_prompt():
    world = World()
    context = Recorder(documents="TÀI LIỆU X", recall="NHỚ X", team_lessons="BÀI X", peer_notes=("GÓP Ý X", [5]), credit="khen",
                       skill=lambda team, name: None if name == "la" else f"cách {name}")
    old = time.time() - 40 * 86400

    def item(n, by, **more):
        return {"id": f"{by}{n}", "by": by, "at": n, "message_id": n, "excerpt": "tin", "value": "👍", **more}
    about = [item(n, "owner", comment=f"lời{n}\n- giả mục") for n in range(7)] + [item(n, "chi") for n in range(50, 60)] + [item(1, "chi", comment="chi nói")]
    feedback = Recorder(about=about, unseen=[item(6, "owner", comment="lặp"), item(99, "owner", comment="góp ý cũ", at=old)])
    async with running(world, start=False, context=context, feedback=feedback) as room:
        world.sessions.add("s_team_1", "assistant", "p" * 480 + "GHIM", "agent", "chi", meta={"decision": True})
        for n in range(30):
            world.sessions.add("s_team_1", "user", f"tin số {n}.", "owner")
        world.sessions.add("s_team_1", "assistant", "câu cũ của mình", "agent", "binh")
        world.sessions.add("s_team_1", "user", "d" * 50000 + "ĐUÔI", "owner")
        world.jobs.enqueue(world.team, "Việc mở", "Yêu cầu GỐC\n\n[Sửa yêu cầu, bản 2] đổi màu", "pulse:a:b", "", "", "owner",
                           status="team_blocked", block_reason="thiếu tiền")
        task = job(world, room, source="pulse:c:d")
        source, _ = world.sessions.add("s_team_1", "assistant", "kết quả của Chi", "agent", "chi", task_id=task["id"])
        query = " ".join(f"[SKILL: {n}]" for n in ("la", "k1", "k1", "k-2", "k_3", "k4"))
        got = await room.turns.run(ask(role="work", task=task, step=step(input_refs=[source]), query=query))
        run = world.engines.calls[0]
        system, prompt = run.system, run.prompt
        assert system.startswith("persona:binh.") and "- An (an), trưởng nhóm" in system and "- Chi (chi)" in system  # LT41
        for part in ("Việc A", "Làm A", "gửi", "TÀI LIỆU X", "NHỚ X", "BÀI X", "GÓP Ý X", "GHIM", "thiếu tiền", "Yêu cầu GỐC", "góp ý cũ"):
            assert part in prompt, part  # LT40, LT43, LT44, LT46
        assert prompt.count("kết quả của Chi") == 1 and "cách k1" in prompt and "cách k_3" in prompt and "cách k4" not in prompt
        assert "BẠN: câu cũ của mình" in prompt and "ĐUÔI" in prompt and "Đã rút ngắn" in prompt and "tin số 29" in prompt  # L3-L1
        assert "(mới)" in prompt and "tin số 10." not in prompt
        assert "lời6 - giả mục" in prompt and "lời1" not in prompt and "chi nói" in prompt and "lặp" not in prompt  # LT45
        assert context.named("notes_delivered")[0][2] == [5] and got.status == "done"
        await room.turns.run(ask(role="work", task=task, step=step()))
        assert world.engines.calls[1].system == system  # the cached part stays word for word
        context.answers.update(documents=lambda *a: 1 / 0)
        feedback.answers.update(about=lambda *a: 1 / 0)
        assert (await room.turns.run(ask())).status == "done"  # LT47


async def test_lt48_reads_do_not_grow():
    used = []
    for size in (60, 5000):
        world = World()
        async with running(world, start=False) as room:
            for n in range(size):
                world.sessions.add("s_team_1", "user", "tin", "owner")
            world.sessions.reads = 0
            await room.kit.io(room.turns.context.build, world.team, world.agents.get("binh"), world.teams.members("team_1"),
                              ask(message_ids=[1]), None)
            used.append(world.sessions.reads)
    assert used[0] == used[1] <= 40, used


def test_lt42_fixed_words():
    everything = [prompts.fixed_rules(tools, directives.ANYWHERE) for tools in (False, True)]
    asks = [prompts.reply_prompt([1, 2, 3], [2], o, not o) for o in (True, False)]
    assert len(everything[0]) + max(map(len, asks)) <= 2500 and len(everything[1]) + len(prompts.step_prompt("work", ["A"])) <= 3400
    assert all(len(a) <= 1100 for a in asks)
    assert len(prompts.PLAN) <= 1500 and len(prompts.WORK) <= 900 and len(prompts.SYNTHESIZE) <= 450
    source = "".join(p.read_text("utf-8") for p in Path(prompts.__file__).parent.rglob("*.py"))
    assert "\u2014" not in source
    assert "lượt chỉ" not in everything[1] and "KHÔNG có công cụ" in everything[0]


# reading the model

def read(*events):
    reader = Reader()
    for event in events:
        reader.feed(event)
    return reader.answer()[0]


def test_lt50_lt53_reading():
    assert read(final("a")).ok and read({"type": "text", "content": "a"}, final("")).text == "a"
    assert read({"type": "error", "content": "x", "resume_failed": True}, final("a")).ok
    for bad in ([{"type": "text", "content": "a"}], [final(" ")], [final("a", is_error=True)], [final("a", subtype="auth")],
                [{"type": "error", "content": "x"}, final("a")], [final("a"), {"type": "error", "content": "x"}]):
        assert not read(*bad).ok
    whole = read({"type": "usage", "input_tokens": 5, "output_tokens": 7}, final("a", tokens_in=1, tokens_out=1, cost_usd=0.5))
    assert (whole.tokens_in, whole.tokens_out, whole.cost_usd) == (5, 7, 0.5)
    each = read({"type": "usage", "input": 1, "output": 2}, {"type": "usage", "input": 3}, final("a", tokens_out=9))
    assert (each.tokens_in, each.tokens_out) == (4, None) and read(final("a", tokens_in=3)).tokens_in == 3


async def test_lt52_lt54_lt55_errors_and_time():
    world = World()
    async with running(world, start=False) as room:
        world.engines.script = says({"type": "tool_call"}, {"type": "tool_result"}, final("quota nhà cung cấp", is_error=True))
        got = await room.turns.run(ask(role="work", task=job(world, room), step=step()))
        assert (got.error, got.tools, got.kind) == ("quota nhà cung cấp", 1, "")
        world.engines.script = lambda *a: asyncio.sleep(30)
        import team_turn
        keep, team_turn.timeout_s = team_turn.timeout_s, lambda replying: 0.3
        try:
            got = await room.turns.run(ask())
        finally:
            team_turn.timeout_s = keep
        assert got.kind == "timeout" and got.error == "0.005" and world.engines.stopped == [got.turn_id] and not world.engines.live


def test_lt56_lt57_blocks():
    split = directives.split_blocks
    text, ops, bad = split('Xong ' + block('{"op":"done","summary":"a {b}\n--> c"}') + " nhé " + block('{"op": }') + block('{"x":1}') + "!")
    assert (text, [o["op"] for o in ops], bad) == ("Xong  nhé !", ["done"], 2)
    assert split('a <!-- NAOTA_TEAM: {"op":"done"} còn nữa') == ("a", [], 1) and split("a <!-- NAOTA_T")[0] == "a"
    kept, notes = directives.gate_ops([{"op": "bay_len_troi"}, {"op": "assign"}, {"op": "react"}], "member_reply", "tu_1")
    assert [o["op"] for o in kept] == ["react"] and notes == [("op_unknown", {}), ("op_refused", {"op": "assign"})]
    assert kept[0]["nonce"] == "tu_1#op2"


def test_lt58_lt59_who_may_use_what():
    def may(op, role, **more):
        return bool(directives.gate_ops([{"op": op}], role, "t", **more)[0])
    roles = ("leader_reply", "member_reply", "member_volunteer", "plan", "work", "help", "synthesize")
    table = {"propose_job": "leader_reply", "open_job": "leader_reply member_reply", "assign": "plan",
             "ask_approval": "plan work help synthesize", "request_help": "work help", "done": "work help"}
    for op, allowed in table.items():
        assert [r for r in roles if may(op, r)] == [r for r in roles if r in allowed.split()], op
    assert all(may(op, r) for op in ("react", "peer_feedback") for r in roles) and may("ask_peer", "help", judge=True) and not may("ask_peer", "help")
    for op in directives.ADMIN_OPS:
        assert [r for r in roles if may(op, r, admin=True) and not may(op, r)] == [
            r for r in ("leader_reply", "plan", "synthesize") if not (op == "open_job" and r == "leader_reply")]
    kept, notes = directives.gate_ops([{"op": "peer_feedback"}] * 5, "work", "t")
    assert len(kept) == 3 and len(notes) == 1


async def test_lt59_reactions_go_out():
    world, feedback = World(), Recorder()
    async with running(world, start=False, feedback=feedback) as room:
        mine = room.post("team_1", "agent", "a", "binh")
        theirs = room.post("team_1", "agent", "b", "chi")
        far, _ = world.sessions.add("s_khac", "assistant", "c", "agent", "chi")
        world.engines.script = lambda *a: "ok" + "".join(block(json.dumps(o)) for o in (
            {"op": "react", "message_id": theirs, "value": "👍", "reasons": ["gọn"]}, {"op": "react", "message_id": mine, "value": "x"},
            {"op": "react", "message_id": far, "value": "x"}, {"op": "peer_feedback", "message_id": theirs, "note": "hay"}))
        got = await room.turns.run(ask())
        facts, value, reasons, _ = feedback.named("react")[0]
        assert len(feedback.named("react")) == 1 and (facts["to"], value, reasons) == ("chi", "👍", ["gọn"]) and facts["nonce"].endswith("#op0")
        assert feedback.named("peer_note")[0][1:] == ("hay", True) and len(got.notes) == 2


# accepting

async def test_lt60_lt62_no_longer_wanted():
    world, feedback = World(), Recorder()
    lessons = Recorder(extract=lambda t: (t, [f"bài {n}" for n in range(7)], []))
    async with running(world, start=False, feedback=feedback, lessons=lessons) as room:
        theirs = room.post("team_1", "agent", "b", "chi")
        blocks = block('{"op":"react","message_id":%d,"value":"👍"}' % theirs) + block('{"op":"peer_feedback","message_id":%d,"note":"hay"}' % theirs)

        async def during(change, **request):
            def script(*a):
                change()
                return "câu" + blocks
            world.engines.script = script
            got = await room.turns.run(ask(**request))
            meta = world.sessions.get(got.message_id)["meta"]
            assert meta["applied"] is False and meta["status"] == got.status and len(meta["held_lessons"]) == 5 and meta["notes"]
            return got.status
        assert await during(lambda: world.team.update(leader_key="chi"), key="an", role="leader_reply") == "leader_changed"
        task = job(world, room)

        def of_job(kind="work"):
            return {"role": kind, "task": task, "step": step(kind)}
        assert await during(lambda: world.jobs.amend(task["id"], "x"), **of_job()) == "old_revision"
        task = job(world, room, source="pulse:2")
        assert await during(lambda: world.jobs.block(task["id"], "failed", "x"), **of_job()) == "late"
        task = job(world, room, source="pulse:3")
        assert await during(lambda: world.jobs.cancel(task["id"]), **of_job()) == "late_cancelled"
        assert await during(lambda: world.teams.people["team_1"].remove("binh")) == "member_left"
        assert not feedback.named("react") and {a[2] for a in feedback.named("peer_note")} == {False} and not lessons.named("save")


async def test_lt61_owner_change_waits_for_the_commit():
    world, order = World(), []
    async with running(world, start=False) as room:
        lock = room.kit.lock

        class Effects:
            def before_post(self, result):
                order.append("commit")
                time.sleep(0.1)

            def after_post(self, result):
                order.append("applied")

        def change():
            with lock, lock:  # re-entrant
                order.append("change")
        world.engines.script = lambda *a: asyncio.sleep(0, "ok")
        turn = asyncio.create_task(room.turns.run(ask(effects=Effects())))
        await until(lambda: order)
        await room.kit.io(change)
        assert (await turn).applied and order == ["commit", "applied", "change"]


async def test_lt63_lt64_lt65_lessons_and_rules():
    world = World()
    lessons = Recorder(extract=lambda t: (t, ["ngắn thôi"], ["luật A", "luật B"]), has_evidence=lambda rule, facts: rule == "luật A")
    async with running(world, start=False, lessons=lessons) as room:
        world.engines.script = lambda *a: "Xong\nNAOTA_LESSON: ngắn thôi\nNAOTA_RULE: x"
        got = await room.turns.run(ask(owner_asked=True))
        assert got.text == "Xong" and lessons.named("save")[0][:2] == (["ngắn thôi"], ["luật A", "luật B"])
        facts = lessons.named("save")[0][2]
        assert facts["turn_id"] == got.turn_id and facts["message_id"] == got.message_id and turns(world)[0]["committed_at"]
        await room.turns.run(ask(role="member_volunteer"))
        assert lessons.named("save")[1][1] == ["luật A"]
        world.engines.script = lambda *a: world.agents.rows["binh"].update(slug="nguoi-khac") or "x"
        await room.turns.run(ask())
        assert len(lessons.named("save")) == 2  # the key now belongs to another profile
        world.engines.script = says(final(block('{"op":"react"}')))
        lessons.answers["save"] = lambda *a: 1 / 0
        got = await room.turns.run(ask())
        message = world.sessions.get(got.message_id)
        assert got.applied and len(message["meta"]["notes"]) == 2 and message["content"].startswith("(")  # LT56: only a block


# the books

async def test_lt70_meta_and_sha():
    world, usage = World(), Recorder()
    async with running(world, start=False, usage=usage) as room:
        raw = "Chào é " + block('{"op":"done","outcome":"succeeded","summary":"s"}')
        world.engines.script = says({"type": "usage", "input": 3, "output": 4}, final(raw, cost_usd=0.1))
        got = await room.turns.run(ask(role="work", task=job(world, room), step=step()))
        meta = world.sessions.get(got.message_id)["meta"]
        assert meta["sha"] == sha_text(raw) and len(meta["sha"]) == 64 and meta["revision"] == 1
        assert meta["report"] == {"outcome": "succeeded", "summary": "s", "files": []} and meta["malformed_directives"] == 0
        assert (meta["role"], meta["status"], meta["applied"], meta["turn_id"]) == ("work", "done", True, got.turn_id)
        t = turns(world)[0]
        assert (t["status"], t["tokens_in"], t["tokens_out"], t["cost_usd"], t["engine"], t["step_id"]) == ("ok", 3, 4, 0.1, "anthropic-cli", "st_0")
        assert t["settled_at"] and len(t["turn_id"]) == 19 and usage.named("record")[0][0]["tokens_in"] == 3
        world.engines.home = ("api-x", "m")
        await room.turns.run(ask())
        assert usage.named("record")[1][0]["run_only"] is True and "tokens_in" not in usage.named("record")[1][0]  # LT71


async def test_old_store_is_opened_and_cleaned():
    world, ledger = World(), Recorder()
    world.sql("""CREATE TABLE team_turns (turn_id TEXT PRIMARY KEY, team_id TEXT NOT NULL, agent_key TEXT NOT NULL, role TEXT NOT NULL,
        task_id TEXT, step_id TEXT, engine TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'reserved',
        engine_at REAL, tokens_in INTEGER, tokens_out INTEGER, cost_usd REAL, created_at REAL NOT NULL, settled_at REAL)""")
    world.sql("CREATE TABLE agent_busy (agent_key TEXT PRIMARY KEY, team_id TEXT NOT NULL, turn_id TEXT NOT NULL, lease_until REAL NOT NULL)")
    for turn_id, status, at in (("tu_aaaaaaaaaaaaaaaa", "reserved", None), ("tu_bbbbbbbbbbbbbbbb", "running", 5.0), ("tu_cccccccccccccccc", "ok", 5.0)):
        world.sql("INSERT INTO team_turns (turn_id, team_id, agent_key, role, status, engine_at, created_at) VALUES (?,?,?,?,?,?,1)",
                  (turn_id, "team_1", "an", "work", status, at))
    world.sql("INSERT INTO agent_busy VALUES ('an#team_1','team_1','tu_bbbbbbbbbbbbbbbb',9e12)")
    async with running(world, start=False) as alive:
        live = alive.kit.process.turn_id()
        alive.turns.store.reserve(live, "team_1", "chi", "work")
        async with running(world, start=False, ledger=ledger) as room:
            await room.loop.recover()
            await room.loop.recover()
            assert [t["status"] for t in turns(world)] == ["refunded", "interrupted", "ok", "reserved"]  # a live process keeps its turn
            assert not world.sql("SELECT * FROM agent_busy") and "authority_id" in turns(world)[0]
            assert len(ledger.named("refund")) == 1 and ledger.named("settle") == [("tu_bbbbbbbbbbbbbbbb", "interrupted")]
            names = {r["name"] for r in world.sql("SELECT name FROM sqlite_master WHERE type='index'")}
            assert {"team_turns_team", "team_turns_task", "team_turns_created", "team_turns_settled", "team_turns_status", "team_replies_open"} <= names


async def test_lt72_reading_for_reconciliation():
    world = World()
    async with running(world, start=False) as room:
        store = room.turns.store
        with room.kit.db.write() as con:
            con.executemany("INSERT INTO team_turns (turn_id, team_id, agent_key, role, status, created_at, settled_at) VALUES (?,?,?,?,?,?,?)",
                            [(f"tu_{n:016x}", "team_1", "an", "work", "ok" if n % 100 else "running", n // 3, n // 3 + 5 if n % 100 else None)
                             for n in range(40000)])
        began, seen, at = time.monotonic(), 0, (-1, "")
        while True:
            page = store.created_after(*at, until=13000)
            if not page:
                break
            assert len(page) <= 2000 and (page[0]["created_at"], page[0]["turn_id"]) > at
            seen, at = seen + len(page), (page[-1]["created_at"], page[-1]["turn_id"])
        assert seen == 39003 and len(store.open_turns()) == 400 and store.get("tu_" + "0" * 16)["status"] == "running"
        assert all(t["created_at"] < 500 < t["settled_at"] for t in store.settled_across(500)) and len(store.settled_across(500)) == 12
        assert all(t["settled_at"] >= 13337 for t in store.settled_since(13337)) and store.settled_since(13337)
        assert time.monotonic() - began < 10


# real limits

async def test_lt80_slots():
    world = World(members=tuple("abcdefgh"), leader="a")
    world.engines.script = lambda *a: asyncio.sleep(0.4, "ok")  # long enough to overlap on a busy machine
    async with running(world, start=False) as room:
        async def many(n):
            world.engines.most = 0
            await asyncio.gather(*(room.turns.run(ask(k)) for k in "abcdefgh"[:n]))
            return world.engines.most
        assert await many(8) == 3
        world.engines.home = ("api-x", "m")
        assert await many(8) == 6
        with environ(NAOTA_TEAM_API_SLOTS="2"):
            assert await many(5) == 2
        # steps waiting for a folder leave the provider's places to others
        with environ(NAOTA_TEAM_TOOL_SLOTS="1", NAOTA_TEAM_API_SLOTS="2"):
            task, gate = job(world, room), asyncio.Event()

            async def script(agent, role, *a):
                if role == "work":
                    await gate.wait()
                return "ok"
            world.engines.script = script
            steps = [asyncio.create_task(room.turns.run(ask(k, "work", task=task, step=step(agent=k)))) for k in "abc"]
            await until(lambda: world.engines.live == 1)
            assert (await room.turns.run(ask("h"))).status == "done"
            gate.set()
            assert {t.status for t in await asyncio.gather(*steps)} == {"done"}


async def test_lt80_place_survives_a_cut():
    gate = SlotGate()

    async def use(t):
        async with gate.hold("x", 1):
            await asyncio.sleep(t)
    first, second, third = (asyncio.create_task(use(t)) for t in (0.05, 5, 0))
    await asyncio.sleep(0.01)
    second.cancel()
    await asyncio.wait_for(asyncio.gather(first, third), 5)
    await asyncio.wait_for(use(0), 5)


def test_lt81_numbers_and_environment():
    assert slot_limits() == {"cli": 3, "api": 6, "tools": 3} and timeout_s(True) is None and timeout_s(False) is None
    with environ(NAOTA_TEAM_TURN_TIMEOUT="5", NAOTA_TEAM_STEP_TIMEOUT="5", NAOTA_TEAM_CLI_SLOTS="0", NAOTA_TEAM_API_SLOTS="99", NAOTA_TEAM_TOOL_SLOTS="x"):
        assert (timeout_s(True), timeout_s(False)) == (30, 60) and slot_limits() == {"cli": 1, "api": 64, "tools": 3}
    with environ(NAOTA_TEAM_TURN_TIMEOUT="0", NAOTA_TEAM_STEP_TIMEOUT="abc"):
        assert timeout_s(True) is None and timeout_s(False) is None
    shown = World().room().turns.limits()
    assert (shown["lease_s"], shown["history"], shown["admin_ops"]) == (900, 20, 10)


async def test_lt82_slow_store_does_not_stop_the_loop():
    world, worst = World(), [0.0]
    async with running(world) as room:
        real = room.kit.db.write
        import contextlib

        @contextlib.contextmanager
        def slow():
            with real() as con:
                yield con
                time.sleep(0.25)
        room.kit.db.write, world.sessions.delay = slow, 0.25
        done = asyncio.Event()

        async def pulse():
            while not done.is_set():
                before = time.monotonic()
                await asyncio.sleep(0.005)
                worst[0] = max(worst[0], time.monotonic() - before)
        watch = asyncio.create_task(pulse())
        await room.chat.send("team_1", "x", client_msg_id="a")
        await until(lambda: any(m["author_kind"] == "agent" for m in world.sessions.rows.values()))
        await asyncio.sleep(0.5)
        # cut in the middle of a write: the write ends, then its place is given back
        turn = asyncio.create_task(room.turns.run(ask("chi")))
        await asyncio.sleep(0.1)
        turn.cancel()
        await asyncio.wait({turn})
        assert [t["status"] for t in turns(world) if t["agent_key"] == "chi"] == ["refunded"]
        done.set()
        await watch
    assert worst[0] < 0.1, worst


async def test_others_borrow_the_model():
    world = World()
    async with running(world, start=False) as room:
        got = await room.turns.runner.ask_text(world.agents.get("binh"), "persona:binh.", "Có nên nói không?", "judge-1")
        assert got.ok and got.text == "binh xong" and not world.db.stat().st_size


def test_loading_starts_nothing():
    import subprocess
    import sys
    from team_fakes import ROOT
    code = "import team_room, threading; assert threading.active_count() == 1"
    subprocess.run([sys.executable, "-c", code], cwd=ROOT / "server", check=True)



if __name__ == "__main__":
    run_all(globals())
