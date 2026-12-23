"""The second round of changes after joining (LM codes)."""

import asyncio
import datetime

from team_fakes import Recorder, World, run_all, running, until
from test_team_jobs import Script, ends, failing, give, said, steps
from test_team_turn import ask, final, job, says, step, turns

import team_plan as plan

FAILED = {"kind": "", "text": "", "touched": True, "tools": 0, "limit": None}
ZONE = datetime.timezone(datetime.timedelta(hours=7))


def again(text):
    return plan.retry_at({**FAILED, "text": text}, 0, 3, 1000.0)


def test_lm1_pad_after_the_plan_is_back():
    def at(until_ts):
        return plan.retry_at({**FAILED, "limit": {"until": until_ts}}, 0, 3, 1000.0)
    assert at(1500.0) == (1545.0, "limit") and at(900.0) == (1045.0, "limit")  # 45 is imposed
    assert at(1000.0 + 86400 - 45) and at(1000.0 + 86400 - 44) is None  # the pad counts in the one day of waiting


def test_lm2_more_passing_errors():
    for text in ("Can't assign requested address", "can’t assign requested address", "EADDRNOTAVAIL", "nodename nor servname provided, or not known",
                 "The read timed out", "timed out while reading", "try again", "Something broke, please try again later", "api_error",
                 "Network connection lost.", "temporary failure", "write EPIPE", "Broken pipe"):
        for said_ in (text, text.upper(), text.lower()):
            assert again(said_) == (1060.0, "transient"), said_
    assert again("Rate limit reached for gpt-x. Please try again in 20s. Add a payment method to raise it") and again("the model is overloaded, try again")
    assert again("429 You exceeded your current quota, check your plan and billing details. Please retry in 30s") and again("steepipes") is None


def test_lm2_waiting_does_not_cure_these():
    for text in ("Your credit balance is too low", "insufficient_quota", "Insufficient balance", "402 Payment Required", "This request requires more credits",
                 "You exceeded your current quota, please check your plan and billing details", "Tài khoản hết tiền",
                 "invalid x-api-key", "Incorrect API key provided: sk-1", "API key not valid", "authentication_error", "401 Unauthorized", "sai khoá", "sai khóa",
                 "Not logged in · Please run /login", "You are not signed in", "Please log in", "OAuth token has expired, sign in again", "Chưa đăng nhập",
                 "model_not_found", "The model `gpt-9` does not exist", "models/gemini-9 is not found for API version v1", "Unknown model x",
                 "model: opus-9 not_found_error", "The 'x' model is not supported when using Codex", "sai tên model"):
        for tail in (". Please try again later", " try again", ""):
            assert again(text + tail) is None, text + tail


async def cut_turn(world, room, before, provider="anthropic-cli", **more):
    """Run a turn whose model reports `before`, then hangs, and cancel it there."""
    world.engines.home = (provider, "m")
    reached, original = asyncio.Event(), world.engines._build

    def build(*args):
        runner = original(*args)

        async def run(prompt):
            for event in before:
                yield event
            reached.set()
            await asyncio.Event().wait()
        runner.run = run
        return runner
    world.engines._build = build
    going = asyncio.create_task(room.turns.run(ask(**more)))
    await asyncio.wait_for(reached.wait(), 15)
    going.cancel()
    await asyncio.wait({going})
    assert going.cancelled()
    world.engines._build = original
    row = turns(world)[-1]
    return row["status"], row["tokens_in"], row["tokens_out"], row["cost_usd"]


async def test_lm3_numbers_survive_a_cut():
    world, usage = World(), Recorder()
    async with running(world, start=False, usage=usage) as room:
        def told():
            entry = usage.named("record")[-1][0]
            return entry["status"], entry.get("tokens_in"), entry.get("tokens_out"), entry.get("cost_usd")
        each = [{"type": "usage", "input": 3, "output": 4}, {"type": "usage", "input": 5, "output": 6}]
        assert await cut_turn(world, room, each) == told() == ("interrupted", 8, 10, None)
        assert await cut_turn(world, room, [{"type": "usage", "input_tokens": 9}]) == told() == ("interrupted", 9, None, None)
        assert await cut_turn(world, room, [final("xong", tokens_in=1, tokens_out=2, cost_usd=0.5)]) == told() == ("interrupted", 1, 2, 0.5)
        assert await cut_turn(world, room, [{"type": "text", "content": "x"}]) == told() == ("interrupted", None, None, None)
        assert await cut_turn(world, room, each, provider="api-x") == ("interrupted", 8, 10, None)
        assert usage.named("record")[-1][0]["run_only"] is True and "tokens_in" not in usage.named("record")[-1][0]
        assert len(usage.named("record")) == 5 and not world.sql("SELECT * FROM agent_busy")


async def test_lm3_cut_while_the_answer_is_being_read():
    world, usage, inside = World(), Recorder(), []

    def slow(provider, text):
        inside[0].cancel_from_thread()
    async with running(world, start=False, usage=usage, accounts=Recorder(printed_limit=slow)) as room:
        world.engines.script = says({"type": "usage", "input": 3, "output": 4}, final("ok"))
        going, loop = asyncio.create_task(room.turns.run(ask())), asyncio.get_running_loop()

        class Cutter:
            @staticmethod
            def cancel_from_thread():
                asyncio.run_coroutine_threadsafe(cut(), loop).result()

        async def cut():
            going.cancel()
        inside.append(Cutter)
        await asyncio.wait({going})
        assert going.cancelled() and [(r[0]["status"], r[0]["tokens_in"]) for r in usage.named("record")] == [("interrupted", 3)]
        assert (turns(world)[0]["status"], turns(world)[0]["tokens_out"]) == ("interrupted", 4)


async def test_lm3_owner_cancels_the_job():
    world, usage = World(), Recorder()

    async def script(agent, role, prompt, runner):
        await asyncio.Event().wait()
    world.engines.script = script
    original = world.engines._build

    def build(*args):
        runner = original(*args)
        inner = runner.run

        async def run(prompt):
            yield {"type": "usage", "input": 7, "output": 1}
            async for event in inner(prompt):
                yield event
        runner.run = run
        return runner
    world.engines._build = build
    async with running(world, usage=usage) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        await until(lambda: world.engines.live)
        await room.control.cancel("team_1", task)
        assert (turns(world)[0]["status"], turns(world)[0]["tokens_in"], turns(world)[0]["tokens_out"]) == ("interrupted", 7, 1)
        assert usage.named("record")[0][0]["tokens_in"] == 7 and steps(world, task, "status") == ["cancelled"]


async def test_lm4_what_a_step_remembers_by():
    world, context = World(), Recorder()
    async with running(world, start=False, context=context) as room:
        task = job(world, room)
        await room.turns.run(ask(role="work", task=task, step=step(brief="viết phần giá")))
        long = dict(task, intent="Yêu cầu dài. " * 1000)
        await room.turns.run(ask(role="work", task=long, step=step(brief="viết phần giá")))
        await room.turns.run(ask(query="câu của chủ"))
        first, second, third = (words for _, words in context.named("recall"))
        for words in (first, second):
            assert "Việc A" in words and "viết phần giá" in words
        assert "Làm A" in first and "Yêu cầu dài." in second and third == "câu của chủ"
    world, context = World(), Recorder()
    Script(world)
    async with running(world, context=context) as room:  # through a whole job: named work repeats the request as its brief
        task = give(world, "Soạn thư mời", assignee="binh")
        room.jobs.wake()
        await ends(world, task)
        words = context.named("recall")[0][1]
        assert world.jobs.get(task)["title"] in words and words.count("Soạn thư mời") == 1 + ("Soạn thư mời" in world.jobs.get(task)["title"])


async def test_lm5_the_day_is_told_when_it_is_not_today():
    world = World()
    async with running(world, start=False, owner_tz=lambda: ZONE) as room:
        late = datetime.datetime(2026, 12, 24, 23, 0, tzinfo=ZONE).timestamp()
        room.kit.now = lambda: late
        assert room.kit.when(late + 3599) == "23:59" and room.kit.when(late + 3600) == "25/12 00:00"
        assert room.kit.when(late + 6 * 3600) == "25/12 05:00"  # still today in UTC: the owner's day decides
    world = World()
    Script(world, work=failing("hết lượt"))
    async with running(world, owner_tz=lambda: ZONE, accounts=Recorder(limit_of=lambda p, t: {"until": world.now() + 82800, "text": ""})) as room:
        task = give(world, assignee="binh")
        room.jobs.wake()
        due = datetime.datetime.fromtimestamp((await ends(world, task))["not_before"], ZONE)
        today = datetime.datetime.fromtimestamp(world.now(), ZONE).date()
        shown = due.strftime("%H:%M" if due.date() == today else "%d/%m %H:%M")
        assert f"lúc {shown} (" in said(world, "job_retry_wait")[0]["content"]


async def test_lm6_a_model_that_cannot_ask_the_owner():
    for usable, wanted in ((["A1", "B2", "C3", "D4"], "A1, B2, C3"), ([], "Chưa có model nào đã kết nối"), (None, "Chưa có model nào đã kết nối")):
        world = World()
        world.team["authority"] = "gated"
        async with running(world, gate=Recorder(can_gate=(False, "không có cổng"), usable=usable)) as room:
            task = give(world, assignee="binh")
            room.jobs.wake()
            got = await ends(world, task)
            why = got["block_reason"]
            assert got["block_kind"] == "failed" and why.startswith("Bước này chưa chạy.") and "Binh" in why and "không có cổng" in why
            assert wanted in why and "D4" not in why and not world.engines.calls
            assert turns(world)[0]["status"] == "refunded" and room.turns.usage_today("team_1")["today"] == 0


if __name__ == "__main__":
    run_all(globals())
