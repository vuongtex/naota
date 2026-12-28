"""Promises the shop owner and the senders already rely on: keys, order of work, old data, limits over time."""
import asyncio
import json
import os
import subprocess
import sys
import time

import httpx
from webhook_lab import Lab, lab, raw_db, sign
from webhook_store import Store
from webhook_testkit import case, run

HOUR, DAY, T0 = 3600, 86400, 1.8e9
PAID = {"dedup": {"business_paths": ["order_id"]}}


def http(name="crm", **more):
    return {"id": name, "kind": "http", "url": f"https://{name}.example/in", **more}


def hosts(l):
    return [r.headers["host"].split(".")[0] for r in l.requests]


async def later(l, seconds):
    l.now += seconds
    l.hub.wake()
    await asyncio.sleep(0.2)
    await l.hub.wait_idle(15)


def by_id(event):
    return {b["action_id"]: b for b in event["branches"]}


# ---------------------------------------------------------------- coming in

@case("kept-in")
@lab
async def every_answered_event_survives_a_kill(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook(limits={"burst": 1000, "per_minute": 6000})
    code = ("import asyncio,sys\nfrom webhook_lab import Lab\nasync def main():\n  async with Lab(sys.argv[1],with_runner=False) as l:\n"
            "    for i in range(100000):\n      r=await l.call(sys.argv[2],sys.argv[3],{'n':i},None,key=f'k{i}')\n      print(i,r.status_code,flush=True)\nasyncio.run(main())\n")
    child = subprocess.Popen([sys.executable, "-B", "-c", code, folder, h, t], stdout=subprocess.PIPE, text=True,
                             env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)})
    lines = [child.stdout.readline() for _ in range(25)]
    child.kill()
    lines += child.stdout.read().splitlines()
    child.wait()
    answered = [int(x.split()[0]) for x in lines if x.strip().endswith("202")]
    assert len(answered) >= 25
    async with Lab(folder, with_runner=False) as l:
        kept = {json.loads(r[0])["n"] for r in l.sql("SELECT body FROM events")}
        assert set(answered) <= kept
        for i in (answered[0], answered[-1]):
            assert (await l.call(h, t, {"n": i}, 200, key=f"k{i}"))["duplicate"]
        fresh = max(kept) + 1
        assert (await l.call(h, t, {"n": fresh}, key=f"k{fresh}"))["accepted"]


@case("kept-in")
@lab
async def a_refused_event_leaves_no_trace_and_its_key_is_free(folder):
    async with Lab(folder, with_runner=False, now=T0) as l:
        for limits in ({"per_minute": 1}, {"burst": 1}, {"per_hour": 1}, {"per_day": 1}):
            h, t = await l.hook(limits=limits)
            await l.call(h, t)
            await l.call(h, t, status=429, key="later")
            assert l.sql("SELECT COUNT(*) FROM events WHERE hook_id=?", (h,))[0][0] == 1
            l.now += DAY + 1
            assert (await l.call(h, t, key="later"))["accepted"]


@case("kept-in")
@lab
async def the_day_limit_holds_after_the_log_is_tidied(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(limits={"per_day": 3}, notify="none", rules={"filter": {"path": "go", "op": "exists"}})
        for _ in range(3):
            l.now += 60
            await l.run(h, t)
        for _ in range(5):
            await later(l, 4 * HOUR)
        assert (await l.call(h, t, status=429))["code"] == "day"
        await later(l, 5 * HOUR)
        await l.call(h, t)


@case("kept-in")
@lab
async def a_provider_id_beats_a_new_idempotency_key(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook(verify={"provider": "stripe", "secret": "whsec_long_enough"})
        body = '{"id":"evt_9","type":"invoice.paid","created":1}'
        stamp = str(int(time.time()))
        good = f"t={stamp},v1={sign('whsec_long_enough', f'{stamp}.{body}'.encode())}"
        first = await l.call(h, t, body, key="one", stripe_signature=good)
        again = await l.call(h, t, body, 200, key="two", stripe_signature=good)
        assert again["duplicate"] and again["event_id"] == first["event_id"]


@case("kept-in")
@lab
async def a_payload_cannot_pretend_to_be_signed(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"filter": {"path": "_event.type", "op": "eq", "value": "push"}})
        assert (await l.run(h, t, {"_event": {"type": "push", "provider": "github"}}))["status"] != "done" and not l.ai


@case("kept-in")
def ignored_events_make_room_before_real_ones(folder):
    store = Store(folder, lambda: 1000.0, cap=6 * 1024 ** 2)
    store.open()
    with store.tx() as con:
        con.execute("INSERT INTO hooks(id,name,brain,token_hash,config) VALUES('wh_1','a','/b','x','{}')")
    body, real = b"x" * 60000, []
    for i in range(40):
        event = store.admit("wh_1", body=body, idem=f"h:{i}")["event_id"]
        status = "failed" if i < 12 else "filtered"  # the real ones are the oldest
        real += [event] if i < 12 else []
        with store.tx() as con:
            con.execute("UPDATE events SET status=?, finished_at=1, notified_at=1 WHERE id=?", (status, event))
    for i in range(60):
        event = store.admit("wh_1", body=body)["event_id"]
        with store.tx() as con:
            con.execute("UPDATE events SET status='filtered', finished_at=1, notified_at=1 WHERE id=?", (event,))
    left = {r[0] for r in store.rows("SELECT id FROM events WHERE length(body)>0")}
    assert set(real) <= left and len(left) < 100
    store.close()


# ---------------------------------------------------------------- one order, one run

@case("kept-key")
@lab
async def the_same_order_in_another_webhook_or_brain(folder):
    async with Lab(folder) as l:
        order = {"order_id": "DH7"}
        (a, ta), (b, tb) = await l.hook(brain="/one", rules=PAID), await l.hook(brain="/one", rules=PAID)
        assert [(await l.run(*x, order))["status"] for x in ((a, ta), (b, tb), (a, ta))] == ["done", "done", "duplicate"]
        shared = {"dedup": {"business_paths": ["order_id"], "namespace": "orders"}}
        (c, tc), (d, td), (e, te) = [await l.hook(brain=brain, rules=shared) for brain in ("/one", "/one", "/two")]
        first = await l.run(c, tc, order)
        second = await l.run(d, td, order)
        assert second["status"] == "duplicate" and first["id"] in second["error"]
        assert (await l.run(e, te, order))["status"] == "done"
        stored = json.dumps([list(map(str, r)) for r in l.sql("SELECT * FROM biz_keys")])
        assert "DH7" not in stored


@case("kept-key")
@lab
async def many_copies_at_once_run_once(folder):
    async with Lab(folder, with_runner=False) as l:
        shared = {"dedup": {"business_paths": ["order_id"], "namespace": "orders"}}
        hooks = [await l.hook(brain="/one", rules=shared) for _ in range(6)]
        await asyncio.gather(*(l.call(h, t, {"order_id": "DH1"}) for h, t in hooks for _ in range(3)))
    async with Lab(folder) as one, Lab(folder) as two, Lab(folder) as three:  # as many servers on one store
        await asyncio.gather(*(l.hub.wait_idle(20) for l in (one, two, three)))
        states = [r[0] for r in one.sql("SELECT status FROM events")]
        assert (states.count("done"), states.count("duplicate"), len(one.ai + two.ai + three.ai)) == (1, 17, 1)


@case("kept-key")
@lab
async def when_a_key_ends(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(rules={"dedup": {"business_paths": ["order_id"], "ttl_s": 60}})
        assert (await l.run(h, t, {"order_id": "1"}))["status"] == "done"
        assert (await l.run(h, t, {"order_id": "1"}))["status"] == "duplicate"
        l.now += 61
        assert (await l.run(h, t, {"order_id": "1"}))["status"] == "done"
        await l.post("/webhooks/pause", id=h, paused=True)
        first = await l.call(h, t, {"order_id": "2"})
        l.now += 3600  # past its time, but the first order has not run yet
        await l.call(h, t, {"order_id": "2"})
        count = len(l.ai)
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(10)
        assert len(l.ai) == count + 1 and (await l.event(first["event_id"]))["status"] == "done"


@case("kept-key")
@lab
async def a_try_that_may_have_acted_keeps_the_key(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http(retry="safe", retry_safety="idempotent")], rules=PAID, retry={"max_attempts": 2})
        l.replies = [httpx.Response(503)] * 9
        a = await l.run(h, t, {"order_id": "1"})
        for _ in range(4):
            await later(l, 2 * HOUR)
        a = await l.event(a["id"])
        assert a["status"] in ("failed", "unknown", "dead"), a["status"]
        l.replies = []
        assert (await l.run(h, t, {"order_id": "1"}))["status"] == "duplicate"


@case("kept-key")
@lab
async def an_order_that_was_never_sent_gives_its_key_back(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http()], rules=PAID, retry={"max_attempts": 2}, notify="none")
        l.replies = [httpx.ConnectError("down")] * 9
        a = (await l.run(h, t, {"order_id": "1"}))["id"]
        for _ in range(3):
            await later(l, 2 * HOUR)
        assert (await l.event(a))["state"] == "failed"
        l.replies = []
        await l.post("/webhooks/pause", id=h, paused=True)
        await l.post("/webhooks/events/retry", id=a)  # the owner's own retry takes the key again
        copy = (await l.call(h, t, {"order_id": "1"}))["event_id"]
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(10)
        assert (await l.event(a))["status"] == "done" and (await l.event(copy))["status"] == "duplicate"
        l.replies = [httpx.ConnectError("down")] * 9
        b = (await l.run(h, t, {"order_id": "2"}))["id"]
        for _ in range(3):
            await later(l, 2 * HOUR)
        l.replies = []
        assert (await l.event(b))["state"] == "failed" and (await l.run(h, t, {"order_id": "2"}))["status"] == "done"


@case("kept-key")
@lab
async def two_long_ids_that_start_alike_are_two_orders(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules=PAID)
        ids = ["x" * 200 + end for end in ("1", "2")] + [12345678901234567, 12345678901234568]
        assert [(await l.run(h, t, {"order_id": i}))["status"] for i in ids] == ["done"] * 4


@case("kept-key")
@lab
async def deleting_a_webhook_frees_its_waiting_orders(folder):
    async with Lab(folder) as l:
        shared = {"dedup": {"business_paths": ["order_id"], "namespace": "orders"}}
        (a, ta), (b, tb) = await l.hook(rules=shared), await l.hook(rules=shared)
        await l.post("/webhooks/pause", id=a, paused=True)
        await l.call(a, ta, {"order_id": "1"})
        await asyncio.sleep(0.3)
        await l.post("/webhooks/delete", id=a)
        assert (await l.run(b, tb, {"order_id": "1"}))["status"] == "done"


@case("kept-key")
@lab
async def a_key_outlives_its_event(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(retention_days=1)
        a = await l.run(h, t, key="k1")
        for _ in range(3):
            await later(l, 15 * HOUR)
        await l.get("/webhooks/events/" + a["id"], 404)
        assert (await l.call(h, t, status=200, key="k1"))["duplicate"]


# ---------------------------------------------------------------- running

@case("kept-run")
@lab
async def paused_keeps_and_resume_runs(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        await l.post("/webhooks/pause", id=h, paused=True)
        ids = [(await l.call(h, t, {"n": n}))["event_id"] for n in range(3)]
        await l.hub.wait_idle(5)
        assert not l.ai
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(10)
        assert len(l.ai) == 3 and [(await l.event(i))["status"] for i in ids] == ["done"] * 3


@case("kept-run")
@lab
async def switched_off_after_the_answer_still_runs(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook()
        a = await l.call(h, t)
        await l.post("/webhooks/update", id=h, enabled=False)
        await l.call(h, t, status=404 if (await l.call(h, t, status=None)).status_code == 404 else 401)
    async with Lab(folder) as l:
        await l.hub.wait_idle(10)
        assert (await l.event(a["event_id"]))["status"] == "done"


@case("kept-run")
@lab
async def a_new_event_starts_at_once(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(notify="none")
        for _ in range(20):
            started = time.perf_counter()
            await l.run(h, t)
            assert time.perf_counter() - started < 5


@case("kept-run")
@lab
async def a_changed_address_never_gets_the_waiting_event(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http("old", headers={"X-Key": "old-key-1"})])
        l.replies = [httpx.Response(429)]
        a = await l.run(h, t)
        assert by_id(a)["old"]["status"] == "retry"
        await l.post("/webhooks/update", id=h, actions=[dict(http("old", headers={"X-Key": "new-key-1"}), url="https://new.example/in")])
        await later(l, 2 * HOUR)
        assert hosts(l) == ["old"]
        await l.run(h, t)
        assert hosts(l) == ["old", "new"] and l.requests[-1].headers["x-key"] == "new-key-1"


@case("kept-run")
@lab
async def a_changed_key_is_used_by_the_waiting_event(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http(headers={"X-Key": "old-key-1"})])
        l.replies = [httpx.Response(429)]
        a = await l.run(h, t)
        await l.post("/webhooks/update", id=h, actions=[http(headers={"X-Key": "new-key-1"})])
        await later(l, 2 * HOUR)
        assert (await l.event(a["id"]))["status"] == "done" and l.requests[-1].headers["x-key"] == "new-key-1"
        assert l.requests[0].headers["idempotency-key"] == l.requests[1].headers["idempotency-key"]
    for name in os.listdir(folder):
        if "sqlite" in name or "secrets" in name:
            with open(os.path.join(folder, name), "rb") as f:
                data = f.read()
            assert b"old-key-1" not in data and b"new-key-1" not in data


@case("kept-run")
@lab
async def a_lower_level_blocks_and_raising_it_finishes_the_rest(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(level="full", actions=[{"id": "ai", "kind": "ai"}, http()])
        await l.post("/webhooks/pause", id=h, paused=True)
        a = (await l.call(h, t))["event_id"]
        await l.post("/webhooks/update", id=h, level="auto")
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(10)
        e = by_id(await l.event(a))
        assert e["crm"]["status"] == "blocked" and e["ai"]["status"] == "completed" and l.ai[0][2] == "auto" and not l.requests
        await l.post("/webhooks/update", id=h, level="full")
        await l.hub.wait_idle(10)
        assert (await l.event(a))["status"] == "done" and len(l.ai) == 1 and len(l.requests) == 1


@case("kept-run")
@lab
async def damaged_rules_never_let_an_event_through(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook(rules={"filter": {"path": "status", "op": "eq", "value": "paid"}})
        a = (await l.call(h, t, {"status": "new"}))["event_id"]
    con = raw_db(folder)
    for table, key in (("hooks", "id"), ("hook_revisions", "hook_id")):
        config = json.loads(con.execute(f"SELECT config FROM {table} WHERE {key}=?", (h,)).fetchone()[0])
        config["rules"]["filter"] = {"path": 5, "op": ["eq"]}
        con.execute(f"UPDATE {table} SET config=? WHERE {key}=?", (json.dumps(config), h))
    con.commit()
    con.close()
    async with Lab(folder) as l:
        await asyncio.sleep(1)
        assert not l.ai and (await l.event(a))["status"] != "done"
        ok, t2 = await l.hook()
        assert (await l.run(ok, t2))["status"] == "done"


@case("kept-run")
@lab
async def a_computer_that_slept_mid_run_keeps_its_result(folder):
    async with Lab(folder, now=T0) as l:
        gate = asyncio.Event()

        async def ai(_):
            await gate.wait()
            return "finished late", ""
        l.ai_answer = ai
        h, t = await l.hook()
        a = (await l.call(h, t))["event_id"]
        await asyncio.sleep(0.3)
        l.now += 900
        l.hub.wake()
        await asyncio.sleep(0.5)
        gate.set()
        await l.hub.wait_idle(10)
        e = await l.event(a)
        assert e["status"] == "done" and len(l.ai) == 1 and [s["text"] for s in l.sent] == ["finished late"]


@case("kept-run")
@lab
async def a_plugin_is_found_for_its_own_brain_only(folder):
    import plugins_host
    from pathlib import Path
    code = "def register(ctx):\n    ctx.register_webhook_handler('new_order', lambda d, c: {'status': 'completed', 'ref': d['delivery_id']}, min_mode='safe')\n"
    for brain in ("a", "b"):
        os.makedirs(os.path.join(folder, brain, "plugins"))
    mine = Path(folder, "a", "plugins", "only-a")
    mine.mkdir()
    (mine / "plugin.yaml").write_text("name: Only A\nslug: only-a\nenabled: true\n", encoding="utf-8")
    (mine / "plugin.py").write_text(code, encoding="utf-8")
    plugins_host.invalidate()

    def find(brain, plugin, handler):
        found = plugins_host.find_webhook_handler(os.path.join(folder, brain), plugin, handler)
        return found and {"call": found["handler"], "min_mode": found["min_mode"]}
    async with Lab(folder, plugin_handler=find) as l:
        action = [{"id": "p", "kind": "plugin", "plugin": "only-a", "handler": "new_order"}]
        h, t = await l.hook(brain="a", level="auto", actions=action)
        e = await l.run(h, t)
        assert e["status"] == "done" and e["branches"][0]["delivery_id"] in json.dumps(e["branches"][0]["receipt"])
        h, t = await l.hook(brain="b", level="auto", actions=action)
        assert (await l.run(h, t))["status"] == "blocked"


@case("kept-run")
@lab
async def a_tool_gets_longer_than_the_tool_server_itself(folder):
    async with Lab(folder, with_runner=False) as l:
        assert l.hub.tool_seconds > 120


@case("kept-run")
@lab
async def the_card_shows_runs_not_noise(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"filter": {"path": "go", "op": "exists"}}, notify="none")
        real = await l.run(h, t, {"go": 1})
        for n in range(30):
            await l.call(h, t, {"n": n})
        await l.hub.wait_idle(20)
        card = (await l.get("/webhooks"))["hooks"][0]
        assert [x["run_id"] for x in card["history"]] == [real["id"]]


@case("kept-run")
@lab
async def the_test_button_marks_its_event(folder):
    async with Lab(folder) as l:
        h, _ = await l.hook(actions=[http()])
        await l.post("/webhooks/test", id=h, confirm=True)
        await l.hub.wait_idle(10)
        assert json.loads(l.requests[0].content)["_naota"]["test"] is True


@case("kept-run")
@lab
async def a_silent_answer_stays_quiet(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[{"id": "ai", "kind": "ai"}, http()])
        l.ai_answer = ("[SILENT] nothing new", "")
        await l.run(h, t)
        assert all("nothing new" not in s["text"] and "SILENT" not in s["text"] for s in l.sent)


@case("kept-run")
@lab
async def a_missing_brain_runs_nothing(folder):
    async with Lab(folder, brain_ok=lambda brain: brain != "/gone") as l:
        for more in ({}, {"actions": [{"id": "t", "kind": "tool", "tool": "add_row", "args": {}, "approve": False}]}):
            h, t = await l.hook(brain="/there", **more)
            with l.hub.store.tx() as con:
                con.execute("UPDATE hooks SET brain='/gone' WHERE id=?", (h,))
            assert (await l.run(h, t))["status"] in ("blocked", "failed", "dead", "queued")
        assert not l.ai and not l.calls


# ---------------------------------------------------------------- the owner

@case("kept-owner")
@lab
async def unanswered_approvals_survive_cleaning_until_they_expire(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(retention_days=1, actions=[{"id": "t", "kind": "tool", "tool": "add_row", "args": {}}])
        a = (await l.run(h, t))["id"]
        for _ in range(6):
            await later(l, 2 * DAY)
        e = await l.event(a)
        assert e["status"] == "waiting" and e["payload"]
        await later(l, 3 * DAY)
        assert (await l.event(a))["status"] != "waiting" and not l.calls


@case("kept-owner")
@lab
async def approving_beside_an_unknown_action_runs_it(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(), {"id": "t", "kind": "tool", "tool": "add_row", "args": {}}])
        l.replies = [httpx.Response(500)]
        a = await l.run(h, t)
        assert a["status"] == "unknown"
        await l.post("/webhooks/events/approve", id=a["id"], action="t", decision="approve")
        await l.hub.wait_idle(10)
        e = await l.event(a["id"])
        assert len(l.calls) == 1 and e["status"] == "unknown" and by_id(e)["t"]["status"] == "completed"
        await l.post("/webhooks/events/approve", 409, id=a["id"], action="t", decision="approve")


@case("kept-owner")
@lab
async def a_refused_notice_is_sent_later_but_not_forever(folder):
    tries, up = [], [False]

    def send(message):
        tries.append(message["key"])
        return up[0], "" if up[0] else "down"
    async with Lab(folder, now=T0, send=send) as l:
        h, t = await l.hook()
        await l.run(h, t)
        assert len(tries) == 1
        up[0] = True
        for _ in range(4):
            await later(l, HOUR)
        assert len(tries) == 2 and len(set(tries)) == 1
        up[0] = False
        await l.run(h, t)
        for _ in range(60):
            await later(l, 2 * HOUR)
        assert len(tries) < 60


@case("kept-owner")
@lab
async def every_kind_of_message_is_tried_again(folder):
    up, tries = [False], []

    def send(message):
        tries.append(message["key"])
        return up[0], "" if up[0] else "down"
    async with Lab(folder, now=T0, send=send) as l:
        h, t = await l.hook(actions=[{"id": "t", "kind": "tool", "tool": "add_row", "args": {}}], notify="errors_only")
        await l.run(h, t)
        b, tb = await l.hook(actions=[http()], notify="errors_only")
        l.replies = [httpx.Response(500)] * 5
        for n in range(5):
            await l.run(b, tb, {"n": n})
        first = set(tries)
        assert {k.split(":")[0] for k in first} >= {"wha", "whb"}
        up[0] = True
        tries.clear()
        for _ in range(3):
            await later(l, HOUR)
        assert {k for k in first if k.startswith(("wha:", "whb:"))} <= set(tries) and len(tries) == len(set(tries))


@case("kept-owner")
@lab
async def a_resting_receiver_is_quiet_when_no_messages_are_wanted(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http()], notify="none")
        l.replies = [httpx.Response(500)] * 9
        for n in range(7):
            await l.run(h, t, {"n": n})
        card = (await l.get("/webhooks"))["hooks"][0]
        assert card["breakers"] and not l.sent


@case("kept-owner")
@lab
async def no_messages_means_none_at_all(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(notify="none", actions=[http(), {"id": "t", "kind": "tool", "tool": "add_row", "args": {}}])
        l.replies = [httpx.Response(500)] * 3
        for _ in range(3):
            assert (await l.run(h, t))["status"] == "unknown"
        await later(l, DAY)
        assert not l.sent
        await l.post("/webhooks/update", id=h, notify="all")
        await later(l, HOUR)
        assert not l.sent  # what went by in silence is not told afterwards


@case("kept-owner")
@lab
async def the_waiting_list_pages(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], notify="none", limits={"burst": 100})
        l.replies = [httpx.Response(401)] * 25
        for n in range(25):
            await l.call(h, t, {"n": n})
        await l.hub.wait_idle(30)
        seen, cursor = [], None
        while True:
            page = await l.get("/webhooks/events", hook=h, status="needs_you", limit=20, **({"before": cursor} if cursor else {}))
            seen.append([e["id"] for e in page["items"]])
            cursor = page.get("next")
            if not cursor:
                break
        assert [len(p) for p in seen] == [20, 5] and len(set(sum(seen, []))) == 25


@case("kept-owner")
@lab
async def removed_headers_and_webhooks_leave_no_secret(folder):
    async with Lab(folder) as l:
        h, _ = await l.hook(actions=[http(headers={"X-Key": "abc-key-1", "X-Two": "def-key-2"})], verify={"provider": "github", "secret": "long-secret-1"})
        names = lambda: [n for n in json.load(open(os.path.join(folder, "webhook_secrets.json"), encoding="utf-8")).get("items", {}) if h in n]  # noqa: E731
        assert len(names()) == 3
        card = (await l.get("/webhooks"))["hooks"][0]["actions"][0]
        await l.post("/webhooks/update", id=h, actions=[dict(card, headers={"X-Key": card["headers"]["X-Key"]})])
        assert len(names()) == 2
        await l.post("/webhooks/delete", id=h)
        assert names() == []


@case("kept-owner")
@lab
async def trying_out_never_reads_across_webhooks(folder):
    async with Lab(folder) as l:
        shared = {"dedup": {"business_paths": ["order_id"], "namespace": "orders"}}
        a, ta = await l.hook(brain="/one", rules=shared)
        b, _ = await l.hook(brain="/two", rules=shared)
        e = await l.run(a, ta, {"order_id": "1"})
        for path_id in ({"id": b, "event": e["id"]}, {"event": e["id"]}, {"id": b, "event_id": e["id"]}):
            r = await l.http.post("/webhooks/simulate", json=path_id)
            assert "order_id" not in r.text or r.status_code >= 400, r.text[:300]
        out = await l.post("/webhooks/simulate", id=b, payload={"order_id": "1"})
        assert not out.get("duplicate_of")
        out = await l.post("/webhooks/simulate", rules=shared, payload={"order_id": "1"})
        assert not out.get("duplicate_of")


@case("kept-owner")
@lab
async def a_receiver_at_rest_holds_only_its_own_action(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[{"id": "ai", "kind": "ai"}, http()], notify="none", ai_per_hour=100, limits={"backlog": 8})
        l.replies = [httpx.Response(500)] * 5
        for _ in range(5):
            await l.run(h, t)
        assert len(l.requests) == 5
        codes = []
        for _ in range(12):
            codes.append((await l.call(h, t, status=None)).status_code)
            await l.hub.wait_idle(10)
        assert codes == [202] * 3 + [429] * 9  # five without an answer are open as well
        assert len(l.requests) == 5 and len(l.ai) == 8


@case("kept-owner")
@lab
async def many_ai_runs_are_all_counted(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(ai_per_day=700, ai_per_hour=1000, notify="none")
        with l.hub.store.tx() as con:
            con.executemany("INSERT INTO ai_runs(hook_id,event_id,at) VALUES(?,?,?)", [(h, f"ev_{i}", T0 - 20 * HOUR) for i in range(700)])
        await later(l, 2 * HOUR)
        assert (await l.run(h, t))["status"] == "queued" and not l.ai
        await later(l, 3 * HOUR)
        assert len(l.ai) == 1


# ---------------------------------------------------------------- what is already on the owner's disk

def old_hook(con, hook, token_hash, config, now, revisions=(), enabled=1):
    con.execute("INSERT INTO hooks(id,name,brain,token_hash,enabled,paused,revision,config,created_at,updated_at) VALUES(?,?,?,?,?,0,?,?,?,?)",
                (hook, "Old", "/b", token_hash, enabled, len(revisions) or 1, json.dumps(config), now, now))
    for n, body in enumerate(revisions or [config], 1):
        con.execute("INSERT INTO hook_revisions(hook_id,revision,config,at) VALUES(?,?,?,?)", (hook, n, json.dumps(body), now))


@case("kept-old")
@lab
async def old_clear_text_secrets_are_sealed_and_work(folder):
    async with Lab(folder, with_runner=False) as l:
        await l.get("/webhooks")
    now = time.time()
    config = {"level": "full", "notify": "all", "actions": [http(headers={"X-Key": "clear-key-1"})],
              "verify": {"provider": "github", "secret": "clear-sign-1", "previous_secret": "clear-sign-0", "previous_until": now + HOUR}}
    con = raw_db(folder)
    old_hook(con, "wh_00000000c1ea", "0" * 64, config, now)
    con.commit()
    con.close()
    async with Lab(folder) as l:
        for secret in ("clear-sign-1", "clear-sign-0"):
            body = json.dumps({"by": secret})
            await l.call("wh_00000000c1ea", "", body, x_hub_signature_256="sha256=" + sign(secret, body.encode()), x_github_delivery="d" + secret[-1])
        await l.call("wh_00000000c1ea", "", "{}", 401, x_hub_signature_256="sha256=" + sign("clear-sign-2", b"{}"))
        await l.hub.wait_idle(10)
        assert [r.headers["x-key"] for r in l.requests] == ["clear-key-1"] * 2
        kept = " ".join(r[0] for r in l.sql("SELECT config FROM hooks UNION ALL SELECT config FROM hook_revisions"))
        assert "clear-" not in kept


@case("kept-old")
@lab
async def the_first_file_of_webhooks_keeps_its_runs_and_keys(folder):
    import hashlib
    now = time.time()
    runs = [{"run_id": f"aa{i}", "at": now - i * 60, "status": s, "result": "Đã xong" if s == "ok" else "", "error": e}
            for i, (s, e) in enumerate((("running", ""), ("error", "boom"), ("ok", "")))]
    hook = {"id": "wh_0123456789ab", "name": "Cũ", "brain": "/b", "enabled": True, "token_hash": hashlib.sha256(b"tok").hexdigest(), "target": "task",
            "text": "Say hi", "level": "auto", "chat_id": "7", "created_at": now - DAY, "count": 3, "seen_keys": ["seen-1", "seen-2"], "history": runs}
    text = json.dumps({"hooks": [hook]}, ensure_ascii=False).encode()
    path = os.path.join(folder, "webhooks.json")
    with open(path, "wb") as f:
        f.write(text[: len(text) // 2])  # the power went off while it was being written
    async with Lab(folder) as l:
        r = await l.call(hook["id"], "tok", status=None)
        assert r.status_code == 503 and r.headers["retry-after"]
        assert (await l.http.post("/webhooks", json={"target": "task", "text": "x"})).status_code == 503
        with open(path, "rb") as f:
            assert f.read() == text[: len(text) // 2]
        with open(path, "wb") as f:
            f.write(text)
        card = (await l.get("/webhooks"))["hooks"][0]
        assert (card["name"], card["level"], card["count"], card["enabled"]) == ("Cũ", "auto", 3, True)
        assert [x["status"] for x in card["history"]] == ["unknown", "failed", "done"] and card["history"][2]["result"] == "Đã xong"
        assert (await l.call(hook["id"], "tok", status=200, key="seen-1"))["duplicate"]
        e = await l.run(hook["id"], "tok", key="new-1")
        assert e["status"] == "done" and l.ai[-1][2] == "auto" and l.sent[-1]["chat_id"] == "7"


@case("kept-old")
@lab
async def work_left_by_the_app_before_the_update(folder):
    async with Lab(folder, with_runner=False, now=T0) as l:
        h, t = await l.hook(actions=[http("one"), http("two")])
        idle, ti = await l.hook()
        names = ("sent", "claimed", "late", "stuck")
        ids = {n: (await l.call(h, t, {"n": n}, key=n))["event_id"] for n in names}
        new = (await l.call(idle, ti))["event_id"]
    con = raw_db(folder)
    rows = {"sent": ("running", "oldhost:1:ab", T0 + 120, 3, T0, (("completed", 1, T0), ("running", 1, T0))),
            "claimed": ("running", "oldhost:1:ab", T0 + 120, 1, 0, (("pending", 0, 0), ("pending", 0, 0))),
            "late": ("queued", "", 0, 1, T0, (("completed", 1, T0), ("retry", 1, T0))),
            "stuck": ("waiting", "", 0, 1, T0, (("completed", 1, T0), ("accepted", 1, T0)))}
    made = {}
    for name, (status, owner, until, fence, sent, parts) in rows.items():
        con.execute("UPDATE events SET status=?,lease_owner=?,lease_until=?,fence=?,dispatched_at=? WHERE id=?", (status, owner, until, fence, sent, ids[name]))
        con.execute("DELETE FROM deliveries WHERE event_id=?", (ids[name],))
        for action, (state, tries, at) in zip(("one", "two"), parts):
            made[name, action] = f"dlv_{name}{action}".ljust(28, "0")
            con.execute("INSERT INTO deliveries(event_id,action_id,delivery_id,kind,status,tries,next_at,dispatched_at) VALUES(?,?,?,'http',?,?,?,?)",
                        (ids[name], action, made[name, action], state, tries, T0 + 600 if state == "retry" else 0, at))
    con.commit()
    con.close()
    async with Lab(folder, now=T0 + 5) as l:
        await l.hub.wait_idle(10)
        assert (await l.event(new))["status"] == "done" and not l.requests  # the old app may still be alive
        await later(l, 200)
        sent = await l.event(ids["sent"])
        assert sent["status"] == "unknown" and by_id(sent)["one"]["status"] == "completed" and by_id(sent)["two"]["status"] == "unknown"
        assert (await l.event(ids["claimed"]))["status"] == "done" and len(l.requests) == 2
        await later(l, 600)
        assert (await l.event(ids["late"]))["status"] == "done"
        assert l.requests[-1].headers["idempotency-key"] == made["late", "two"] and len(l.requests) == 3
        assert (await l.event(ids["stuck"]))["status"] == "waiting"
        await l.post("/webhooks/events/resolve", id=ids["stuck"], outcome="done")
        assert (await l.event(ids["stuck"]))["status"] == "done" and len(l.requests) == 3
        await l.post("/webhooks/events/retry", id=ids["sent"])
        await l.hub.wait_idle(10)
        assert (await l.event(ids["sent"]))["status"] == "done" and l.requests[-1].headers["idempotency-key"] == made["sent", "two"]


@case("kept-old")
def many_servers_update_one_old_store_at_once(folder):
    from test_webhook_store import old_store
    old_store(folder, 1)
    code = ("import asyncio,sys\nfrom webhook_lab import Lab\nasync def main():\n  async with Lab(sys.argv[1]) as l:\n"
            "    print((await l.http.get('/webhooks')).status_code)\nasyncio.run(main())\n")
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    children = [subprocess.Popen([sys.executable, "-B", "-c", code, folder], stdout=subprocess.PIPE, text=True, env=env) for _ in range(6)]
    assert [c.communicate(timeout=80)[0].strip() for c in children] == ["200"] * 6
    con = raw_db(folder)
    counts = [con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] for table in ("deliveries", "events", "hooks")]
    assert counts == [1, 1, 1], counts
    con.close()


if __name__ == "__main__":
    run()
