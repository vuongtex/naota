"""The ledger and the event loop (loi-noi.md, round 4): never waited for on the loop, whole steps, what others do in between."""
import ast
import asyncio
import contextlib
import logging
import os
import subprocess
import sys
import time

from github_fakes import case, finish, fresh, make_hub, write
from github_common import HubError
from github_work_store import WorkStore
from github_routes import GitHubRoutes

W, SID = "ancoffee/web", "chataaaa1"
FILES = ("github_jobs", "github_follow", "github_ship", "github_review", "github_hub")
HELD_S, BEAT_S, LATE_S = 1.5, 0.02, 0.2          # imposed
BUG = '{"findings": [{"file": "gia.js", "line": 1, "problem": "giá âm", "scenario": "khi giảm"}]}'
troubles = []


class _Heard(logging.Handler):
    def emit(self, record):
        troubles.append(record.getMessage() + (repr(record.exc_info[1]) if record.exc_info else ""))


logging.getLogger("naota.github").addHandler(_Heard())
logging.getLogger("naota.github").propagate = False


def make_world():
    hub = make_hub()
    hub.app.cards = [{"provider": "claude", "label": "Claude Code", "model": "opus", "usable": True, "toolless": True}]
    hub.github.add_repo(W, {"gia.js": "1\n"})
    hub.desk.add("brain", SID, W)
    hub.desk.set_setting("brain", W, "checks", [])
    return hub


async def world():
    return await asyncio.to_thread(make_world)


def edit(hub, text):
    write(hub.desk.session_repos(SID, "brain")[0]["worktree"], "gia.js", text)


async def turn(hub, text="Đổi giá", body=None):
    if body:
        edit(hub, body)
    await hub.jobs.turn_saved(SID, "brain", text)
    await rest(hub)


async def rest(hub):
    await hub.jobs.settle()
    while hub.reviewer._running:
        await asyncio.sleep(0.01)
    await hub.jobs.settle()


async def follow(hub, seconds=21, times=1):
    for _ in range(times):
        hub.clock.now += seconds
        await hub.jobs.tick()
        await rest(hub)


def row(hub):
    return hub.store.row(SID, W)


async def ready(result="success"):
    """Pushed, CI has answered, nobody looked yet."""
    hub = await world()
    await turn(hub, body="2\n")
    hub.github.check(W, row(hub)["head_sha"], result, log="Error: sai" if result == "failure" else None)
    return hub


async def with_next():
    """Merged, the base is green, the owner lined up a job."""
    hub = await ready()
    hub.item = hub.jobs.queue_add(SID, "đổi màu")
    await follow(hub)
    hub.github.check(W, row(hub)["merged_sha"], "success")
    return hub


def merges(hub):
    return sum(c[1].endswith("/merge") for c in hub.github.calls)


def told(hub, word):
    return sum(word in t for t, _g in hub.app.told)


def after_step(hub, number, act, during=False):
    """act() comes in right after ledger step `number` of this hub, or while that step is under way."""
    real, count = hub.jobs.ledger, [0]

    async def ledger(func, *args, **kwargs):
        count[0] += 1
        mine = count[0] == number
        if mine and during:
            await act()
        out = await real(func, *args, **kwargs)
        if mine and not during:
            await act()
        return out
    hub.jobs.ledger = ledger
    return count


async def every_step(make, go, act, check, during=False):
    """The same story once for each ledger step in it, with `act` coming in at that step."""
    hub = await make()
    count = after_step(hub, 0, None)
    await go(hub)
    total, room = count[0], asyncio.Semaphore(4)
    await hub.stop()

    async def story(number):
        async with room:
            hub = await make()
            count = after_step(hub, number, lambda: act(hub), during)
            await go(hub)
            assert count[0] >= number
            await check(hub, number)
            await hub.stop()
    await asyncio.gather(*(story(n + 1) for n in range(total)))
    print(f"     ({total} places)")
    assert total > 2 and not [t for t in troubles if "Error(" in t and "HubError" not in t], troubles


# ---- 1. the loop stays free

HOLD = """import sqlite3, sys, time
db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("BEGIN IMMEDIATE")
print("held", flush=True)
time.sleep(float(sys.argv[2]))
db.execute("COMMIT")
"""


@contextlib.asynccontextmanager
async def held_ledger(hub, what):
    """Another process keeps the ledger. The loop has to tick on, and what happens inside must have waited for it."""
    hub.store.rows(SID)
    real, late, loop = hub.store._open, [], asyncio.get_running_loop()

    def guarded():
        with contextlib.suppress(RuntimeError):
            asyncio.get_running_loop()
            raise AssertionError("the ledger was opened on the event loop")
        return real()

    async def beat():
        while True:
            begun = loop.time()
            await asyncio.sleep(BEAT_S)
            late.append(loop.time() - begun - BEAT_S)
    holder = await asyncio.to_thread(subprocess.Popen, [sys.executable, "-c", HOLD, hub.store._path, str(HELD_S)],
                                     stdout=subprocess.PIPE)
    await asyncio.to_thread(holder.stdout.readline)
    hub.store._open, begun = guarded, time.monotonic()
    ticking = asyncio.create_task(beat())
    try:
        yield
    finally:
        spent = time.monotonic() - begun
        ticking.cancel()
        hub.store._open = real
        await asyncio.to_thread(holder.communicate)
    print(f"     ({what}: {spent:.1f} s, latest beat {max(late) * 1000:.0f} ms late)")
    assert spent > HELD_S / 2 and max(late) < LATE_S, what


@case
async def free_following():
    """Task 1: CI is followed, the merge done by itself, while another process holds the ledger"""
    hub = await world()
    await turn(hub, body="2\n")
    hub.github.check(W, row(hub)["head_sha"], None, status="in_progress")
    async with held_ledger(hub, "CI"):
        await follow(hub)
    assert row(hub)["ci"] == "running"
    hub.github.checks.clear()
    hub.github.check(W, row(hub)["head_sha"], "success")
    async with held_ledger(hub, "merge"):
        await follow(hub)
    assert row(hub)["integ"] == "merged"
    hub = await ready("failure")
    async with held_ledger(hub, "red CI"):
        await follow(hub)
    assert len(hub.app.turns) == 1


@case
async def free_pushing():
    """Task 1: a turn is checked, committed and pushed, also pushed again by hand"""
    hub = await world()
    edit(hub, "2\n")
    async with held_ledger(hub, "push"):
        await turn(hub)
    assert row(hub)["ci"] == "pending"
    hub.github.blocked_push = "500"
    await turn(hub, body="3\n")
    hub.github.blocked_push = ""
    async with held_ledger(hub, "push again"):
        assert (await hub.jobs.push_now(SID, W))["exec"] == "done"


@case
async def free_reviewing():
    """Task 1: a review starts by itself and by hand, its findings are fixed, dismissed or skipped"""
    hub = await ready()
    hub.desk.set_setting("brain", W, "review", {"on": True, "provider": ""})
    hub.app.answers = [BUG, BUG]
    async with held_ledger(hub, "review"):
        await follow(hub)
    assert len(row(hub)["gate"]["review_open"]) == 1
    async with held_ledger(hub, "fix"):
        await hub.reviewer.fix(SID, W)
    async with held_ledger(hub, "dismissed"):
        await turn(hub, hub.app.turns[0])
    assert "review_open" not in row(hub)["gate"]
    async with held_ledger(hub, "by hand"):
        await hub.reviewer.start(SID, W)
        await rest(hub)
    async with held_ledger(hub, "skip"):
        assert (await hub.reviewer.skip(SID, W))[0]["integ"] == "merged"


@case
async def free_list_of_jobs():
    """Task 1: the list of jobs for the page, the next job, the start and the end of the server"""
    hub = await with_next()
    async with held_ledger(hub, "next job"):
        await follow(hub, 21, 2)
    assert len(hub.app.turns) == 1
    async with held_ledger(hub, "list"):
        writing = asyncio.create_task(hub.jobs._run(hub.jobs.queue_add, SID, "nữa"))      # a write waits, so do the readers
        await asyncio.sleep(0.05)
        body = (await GitHubRoutes(hub).handle("GET", f"/github/session/{SID}", {"brain": "brain"}))[1]
        await writing
    assert body["work"][0]["integ"] == "merged"
    hub.store.save(SID, W, exec="running")
    async with held_ledger(hub, "start and stop"):
        hub.start()
        await asyncio.sleep(0.1)
        await hub.stop()


@case
def no_call_on_the_loop():
    """The app's own scan: no call of the store inside an async function of the five files, nor another name for the store"""
    for name in FILES:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server", name + ".py")
        with open(path, encoding="utf-8") as handle:
            tree = ast.parse(handle.read())
        for func in (n for n in ast.walk(tree) if isinstance(n, ast.AsyncFunctionDef)):
            for node in ast.walk(func):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                    owner = node.func.value
                    assert getattr(owner, "attr", getattr(owner, "id", "")) != "store", (name, func.name, node.lineno)
                if isinstance(node, ast.Assign):
                    assert not any(getattr(v, "attr", "") == "store" for v in ast.walk(node.value)
                                   if v is node.value or isinstance(node.value, ast.Tuple)), (name, func.name, node.lineno)


# ---- 2. what others do between two steps

@case
async def merge_switched_off():
    """Task 2: the owner turns merging off at any moment before the request: it is not merged, and says why"""
    async def off(hub):
        hub.before = merges(hub)
        hub.desk.set_setting("brain", W, "auto_merge", False)

    async def check(hub, number):
        assert merges(hub) == hub.before, number
        if not hub.before:
            await follow(hub, 21, 2)
            assert row(hub)["integ"] == "ready" and told(hub, "tự gộp đang tắt") == 1 and not merges(hub), number
    await every_step(ready, follow, off, check)


@case
async def chat_deleted_meanwhile():
    """Task 2: the chat is deleted at any moment of a merge, a red CI or a push: no row, no queue, nothing breaks"""
    async def gone(hub):
        hub.jobs.forget(SID)

    async def check(hub, number):
        assert not hub.store.rows(SID) and not hub.store.queue_waiting(SID) and len(hub.github.pulls) <= 1, number
    await every_step(ready, follow, gone, check)
    await every_step(lambda: ready("failure"), follow, gone, check)

    async def changed():
        hub = await world()
        edit(hub, "2\n")
        return hub
    await every_step(changed, turn, gone, check)


@case
async def fix_ordered_meanwhile():
    """Task 2: the owner orders the fix while the job is being looked at: it stays under way, one turn, nothing merged"""
    async def held():
        hub = await ready()
        hub.app.answers = [BUG]
        await hub.reviewer.start(SID, W)
        await rest(hub)
        assert hub.reviewer.open_findings(row(hub))
        return hub

    async def fix(hub):
        await hub.reviewer.fix(SID, W)

    async def check(hub, number):
        for _more in range(2):
            now = row(hub)
            assert (now["exec"], now["fix_rounds"]) == ("running", 1) and len(hub.app.turns) == 1 and not merges(hub), (number, now)
            await follow(hub)
    await every_step(held, follow, fix, check)

    async def skip(hub):
        hub.jobs.patch_review(SID, W, {"review_open": None})

    async def order(hub):
        with contextlib.suppress(HubError):
            await hub.reviewer.fix(SID, W)

    async def one_of_both(hub, number):
        started = row(hub)["fix_rounds"]
        assert len(hub.app.turns) == started and row(hub)["exec"] == ("running" if started else "done"), number
    await every_step(held, order, skip, one_of_both)


@case
async def next_job_dropped():
    """Task 2: dropping the next job at any moment: either it is dropped and never runs, or it runs once"""
    async def drop(hub):
        hub.dropped = hub.jobs.queue_cancel(SID, hub.item)

    async def check(hub, number):
        await follow(hub, 200, 2)
        assert len(hub.app.turns) == (0 if hub.dropped else 1) and not hub.jobs.queue_list(SID), (number, hub.dropped)
    await every_step(with_next, follow, drop, check)


@case
async def many_at_once():
    """Task 2: presses and rounds that overlap: one merge, one push, one review, one next job, one message each"""
    hub = await with_next()
    await asyncio.gather(*(hub.jobs.maybe_next(SID, True) for _ in range(4)), *(hub.jobs._visit(SID, W) for _ in range(3)))
    await rest(hub)
    assert len(hub.app.turns) == 1
    await asyncio.gather(*(hub.jobs.notify(SID, "x", True, "notify:x") for _ in range(5)))
    assert told(hub, "x") == 1
    hub = await world()
    hub.github.blocked_push = "500"
    await turn(hub, body="2\n")
    hub.github.blocked_push = ""
    hub.clock.now += 61
    out = await asyncio.gather(hub.jobs.push_now(SID, W), hub.jobs.push_now(SID, W), hub.jobs.tick(), hub.jobs.tick(),
                               return_exceptions=True)
    await rest(hub)
    assert all(o is None or isinstance(o, (dict, HubError)) for o in out), out
    assert len(hub.github.pulls) == 1 and told(hub, "Đã đẩy nhánh") == 1 and row(hub)["gate"]["job"]["pushes"] == 1
    hub.app.answers = [BUG]
    out = await asyncio.gather(*(hub.reviewer.start(SID, W) for _ in range(3)), return_exceptions=True)
    await rest(hub)
    assert sum(isinstance(o, dict) for o in out) == 1 and len(hub.app.asked) == 1 and row(hub)["gate"]["review_found"] == 1
    hub.jobs.patch_review(SID, W, {"review_open": None})
    hub.desk.set_setting("brain", W, "auto_merge", False)
    hub.github.check(W, row(hub)["head_sha"], "success")
    await follow(hub)
    out = await asyncio.gather(*(hub.jobs.merge_now(SID, W) for _ in range(3)), hub.jobs._visit(SID, W))
    await rest(hub)
    assert merges(hub) == 1 and told(hub, "Đã gộp") == 1 and len(hub.store.metrics(W)) == 1 and out[0]["integ"] == "merged"


# ---- 3. stopped half way

def stopping(during):
    async def act(hub):
        hub.ending = asyncio.create_task(hub.stop())
        if during:
            asyncio.get_running_loop().call_soon(lambda: None)     # the step begins, then the stop cancels the one waiting for it
        else:
            await asyncio.sleep(60)                                # cancelled here
    return act


async def looping(hub):
    """follow() as the runner's own loop, so that stop() ends it."""
    hub.jobs._use_loop()
    hub.jobs._main = asyncio.create_task(follow(hub))
    await asyncio.wait([hub.jobs._main])


async def opened_again(hub):
    await hub.ending
    again = make_hub(hub.github, hub.state, hub.app, hub.clock)
    again.reviewer.recover()
    await again.jobs.recover()
    await rest(again)
    return again


async def every_stop(make, go, check):
    for during in (False, True):
        await every_step(make, go, stopping(during), check, during)


@case
async def stopped_while_merging():
    """Task 3: stopped at any step from green CI to the clean new branch: one merge, one line of numbers, one message"""
    async def check(hub, number):
        again = await opened_again(hub)
        await follow(again, 21, 3)
        assert row(again)["integ"] == "merged" and merges(hub) == 1 and len(again.store.metrics(W)) == 1, (number, row(again))
        assert told(hub, "Đã gộp") <= 1 and not hub.app.turns, number
        await again.stop()
    await every_stop(ready, looping, check)


@case
async def stopped_while_pushing():
    """Task 3: stopped at any step of a push: said or finished, one pull request, nothing left as if it were under way"""
    async def changed():
        hub = await world()
        edit(hub, "2\n")
        return hub

    async def check(hub, number):
        again = await opened_again(hub)
        assert not row(again) or row(again)["exec"] != "running", number
        await turn(again, "tiếp")
        now = row(again)
        assert (now["exec"], now["pr_number"], len(hub.github.pulls)) == ("done", 1, 1) and "ship_failed" not in now["gate"], (number, now)
        assert hub.github.show(W, now["branch"], "gia.js") == "2" and told(hub, "Đã đẩy nhánh") <= 1, number
        await again.stop()
    await every_stop(changed, turn, check)


@case
async def stopped_before_the_fix():
    """Task 3: stopped at any step from red CI to the fix turn: one turn, or the owner is told; the round is counted once"""
    async def check(hub, number):
        again = await opened_again(hub)
        await follow(again, 21, 3)
        now = row(again)
        assert len(hub.app.turns) == 1 or now["exec"] == "stuck" and told(hub, "khởi động lại"), (number, now)
        assert len(hub.app.turns) <= 1 and now["fix_rounds"] <= 1 and told(hub, "CI đỏ") <= 1, number
        await again.stop()
    await every_stop(lambda: ready("failure"), looping, check)


@case
async def stopped_before_the_next_job():
    """Task 3: stopped at any step of starting the next job: it runs once, or the owner gets its words to send again"""
    async def check(hub, number):
        again = await opened_again(hub)
        await follow(again, 200, 3)
        assert len(hub.app.turns) + told(hub, "Nhắn lại câu này") == 1 and not again.jobs.queue_list(SID), (number, hub.app.told)
        await again.stop()
    await every_stop(with_next, looping, check)


@case
async def stopped_while_reviewing():
    """Task 3 and L3-2: stopped at any step of a review: no mark left, the commit is read again, findings counted once"""
    async def reviewed():
        hub = await ready()
        hub.desk.set_setting("brain", W, "review", {"on": True, "provider": ""})
        hub.app.answers = [BUG, BUG]
        return hub

    async def check(hub, number):
        again = await opened_again(hub)
        await follow(again, 21, 3)
        gate = row(again)["gate"]
        assert "review_running" not in gate and len(gate["review_open"]) == gate["review_found"] == 1 and not merges(hub), (number, gate)
        await again.stop()
    await every_stop(reviewed, looping, check)


@case
async def the_caller_leaves():
    """Task 3: the turn or the page that asked is stopped: the push goes on to its end, once"""
    for push in (lambda hub: hub.jobs.turn_saved(SID, "brain", "Đổi giá"), lambda hub: hub.jobs.push_now(SID, W)):
        hub = await world()
        hub.github.blocked_push = "500"
        await turn(hub, body="2\n")
        hub.github.blocked_push = ""
        asking = asyncio.create_task(push(hub))
        await asyncio.sleep(0.05)
        asking.cancel()
        await asyncio.gather(asking, return_exceptions=True)
        assert asking.cancelled()
        await rest(hub)
        assert row(hub)["exec"] == "done" and len(hub.github.pulls) == 1 and told(hub, "Đã đẩy nhánh") == 1


@case
def whole_or_not_at_all():
    """Task 3: a step that breaks in the middle leaves the ledger as it was, also for another process reading it"""
    path = os.path.join(fresh("db"), "w.db")
    store, other = WorkStore(path), WorkStore(path)
    store.begin("s", W, title="cũ")
    seen = store.row("s", W)
    try:
        with store.together():
            store.save("s", W, title="mới")
            store.claim("k")
            assert other.row("s", W)["title"] == "cũ" and other.step("k") is None
            raise KeyboardInterrupt
    except KeyboardInterrupt:
        pass
    assert store.row("s", W)["title"] == "cũ" and store.claim("k")
    other.save("s", W, exec="stuck")
    assert store.save_if(seen, title="mới") is None and store.row("s", W)["title"] == "cũ"
    assert store.save_if(store.row("s", W), title="mới")["title"] == "mới"
    store.close()
    other.close()


finish()
