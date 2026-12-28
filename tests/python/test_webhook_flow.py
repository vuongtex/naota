"""When things break, what the owner decides, what the owner is told."""
import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime, timezone

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, crash, lab
import webhook_breaker as breaker
import webhook_queue as queue
import webhook_words as words
from webhook_config import AI_PER_HOUR_DEFAULT, retry_of
from webhook_hub import WebhookHub

HERE = os.path.dirname(os.path.abspath(__file__))
T0 = datetime(2026, 3, 2, 3, 0, tzinfo=timezone.utc).timestamp()


def http(action_id="crm", **more):
    return {"id": action_id, "kind": "http", "url": f"https://{action_id}.vn/x", **more}


def states(event):
    return {b["action_id"]: b["status"] for b in event["branches"]}


@case("C4 C27 C37 K32")
@lab
async def run_again_sends_only_what_failed(folder):
    async with Lab(folder, now=T0) as l:
        l.replies = [lambda r: httpx.Response(500 if r.headers["host"] == "sheet.vn" else 200)] * 2
        h, t = await l.hook(actions=[http(), http("sheet"), http("after", depends_on=["sheet"])], expire_after_h=1)
        e = await l.run(h, t)
        assert states(e) == {"crm": "completed", "sheet": "unknown", "after": "pending"} and e["state"] == "waiting"
        assert len(l.sent) == 1 and l.sent[0]["viec"]["status"] == "unknown"
        l.now += 30 * 3600  # past the retry deadline and the waiting limit: counted anew from now
        await l.post("/webhooks/events/retry", id=e["id"])
        await l.hub.wait_idle(10)
        e2 = await l.event(e["id"])
        assert states(e2) == {"crm": "completed", "sheet": "completed", "after": "completed"} and e2["status"] == "done"
        hosts = [r.headers["host"] for r in l.requests]
        assert hosts == ["crm.vn", "sheet.vn", "sheet.vn", "after.vn"] or hosts == ["sheet.vn", "crm.vn", "sheet.vn", "after.vn"]
        ids = {r.headers["idempotency-key"] for r in l.requests if r.headers["host"] == "sheet.vn"}
        assert len(ids) == 1
        assert (await l.post("/webhooks/events/retry", 409, id=e["id"]))["error"] == "not_retryable"
        assert (await l.post("/webhooks/events/retry", 404, id="ev_x"))["error"] == "not_found"
        assert [a["action"] for a in (await l.get("/webhooks/audit"))["items"]][0] == "retry"
        l.replies = [httpx.Response(400)]
        h, t = await l.hook(actions=[http("bad"), http("next", depends_on=["bad"])])
        e = await l.run(h, t)
        assert states(e) == {"bad": "failed", "next": "cancelled"}
        await l.post("/webhooks/events/retry", id=e["id"])
        await l.hub.wait_idle(10)
        assert states(await l.event(e["id"])) == {"bad": "completed", "next": "completed"}


@case("C28 C30 C29")
@lab
async def retries_follow_the_plan_then_stop(folder):
    async with Lab(folder, now=T0) as l:
        l.replies = [httpx.ConnectError("x")] * 9
        h, t = await l.hook(actions=[http()], retry={"delays_s": [10, 100], "jitter_ratio": 0.5, "max_attempts": 4, "deadline_h": 1})
        e = await l.run(h, t)
        waits = []
        while e["status"] == "queued":
            waits.append(e["branches"][0]["next_at"] - l.now)
            l.now = e["branches"][0]["next_at"]
            await l.hub.wait_idle(5)
            e = await l.event(e["id"])
        assert len(waits) == 3 and 10 <= waits[0] <= 15 and all(100 <= w <= 150 for w in waits[1:])
        assert e["status"] == "dead" and "4" in e["branches"][0]["detail"] and len(e["delivery_attempts"]) == 4
        assert retry_of({}) == {"max_attempts": 4, "deadline_h": 24, "delays_s": [60, 300, 1800], "jitter_ratio": 0.2}
        l.replies = [httpx.Response(500)] * 9
        h, t = await l.hook(actions=[http("s", retry_safety="idempotent")], retry={"max_attempts": 2, "delays_s": [1]})
        e = await l.run(h, t)
        l.now += 2
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "unknown"  # it may have been done, so the owner must look
        l.replies = [httpx.Response(429, headers={"retry-after": "7200"})]
        h, t = await l.hook(actions=[http("d")], retry={"deadline_h": 1})
        e = await l.run(h, t)
        assert e["branches"][0]["next_at"] == T0 + (l.now - T0) + 3600  # never past the deadline


@case("C31")
@lab
async def events_can_be_too_old(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(expire_after_h=2)
        await l.post("/webhooks/pause", id=h, paused=True)
        old = await l.call(h, t)
        l.now += 2 * 3600 + 1
        new = await l.call(h, t)
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(5)
        assert (await l.event(old["event_id"]))["status"] == "cancelled" and (await l.event(new["event_id"]))["status"] == "done"
        assert len(l.ai) == 1 and len(l.sent) == 1


@case("C28 C44 N8 L3-11")
@lab
async def the_app_dies_midway(folder):
    async def prepare(**action):
        async with Lab(folder, with_runner=False) as l:
            for old in (await l.get("/webhooks"))["hooks"]:
                await l.post("/webhooks/delete", id=old["id"])
            h, t = await l.hook(actions=[http(**action)])
            return h, t, (await l.call(h, t))["event_id"] if action.get("send", True) else ""

    async def reopen(event_id):
        async with Lab(folder) as l:
            await l.hub.wait_idle(10)
            return await l.event(event_id), l.requests, l.sent

    _, _, event = await prepare()
    crash(folder, "sent")
    e, requests, notices = await reopen(event)
    assert e["status"] == "unknown" and not requests and len(notices) == 1
    e, requests, notices = await reopen(event)
    assert not requests and not notices  # told once
    _, _, event = await prepare(retry_safety="idempotent")
    crash(folder, "sent")
    e, requests, _ = await reopen(event)
    assert e["status"] == "done" and len(requests) == 1 and requests[0].headers["idempotency-key"] == e["branches"][0]["delivery_id"]
    _, _, event = await prepare()
    crash(folder, "before")
    e, requests, _ = await reopen(event)
    assert e["status"] == "done" and len(requests) == 1
    _, token, _ = await prepare()
    crash(folder, "accepted", token)
    async with Lab(folder) as l:
        await l.hub.wait_idle(10)
        assert len(l.sql("SELECT 1 FROM events WHERE status='done' AND hook_id=(SELECT id FROM hooks)")) == 2


@case("C28")
@lab
async def an_event_that_always_kills_the_app_is_given_up(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook(actions=[http()])
        event = (await l.call(h, t))["event_id"]
    for _ in range(queue.MAX_CRASHES):
        crash(folder, "before")
    async with Lab(folder) as l:
        await l.hub.wait_idle(10)
        e = await l.event(event)
        assert e["status"] == "dead" and not l.requests and len(l.sent) == 1
        await l.post("/webhooks/events/retry", id=event)
        await l.hub.wait_idle(10)
        assert (await l.event(event))["status"] == "done"


@case("L3-11")
@lab
async def two_servers_share_a_store(folder):
    async with Lab(folder, now=T0) as a, Lab(folder, now=T0) as b:
        hooks = [await a.hook(notify="none") for _ in range(6)]
        for h, t in hooks:
            for _ in range(5):
                await a.call(h, t)
        await a.hub.wait_idle(20)
        await b.hub.wait_idle(20)
        assert len(a.ai) + len(b.ai) == 30 and not a.sql("SELECT 1 FROM events WHERE status<>'done'")
        assert a.hub.ledger.owner[:3] != b.hub.ledger.owner[:3]


@case("L3-11 C20")
@lab
async def a_late_answer_changes_nothing(folder):
    async with Lab(folder) as l:
        gate = asyncio.Event()

        async def slow():
            await gate.wait()
            return "late text", ""
        l.ai_answer = lambda text: slow()
        h, t = await l.hook()
        out = await l.call(h, t)
        await asyncio.sleep(0.3)
        with l.hub.store.tx() as con:  # as if another process had taken the event over and finished it
            con.execute("UPDATE events SET fence=fence+1, status='done', result='theirs'")
        gate.set()
        await asyncio.sleep(0.3)
        e = await l.event(out["event_id"])
        assert e["result"] == "theirs" and "late" in e["delivery_attempts"][0]["detail"] and "completed" in e["attempts"][0]["late_result"]


@case("C32")
@lab
async def one_at_a_time_in_order_and_room_for_quick_work(folder):
    async with Lab(folder) as l:
        gate, active, seen = asyncio.Event(), [0, 0], []

        async def ai(text):
            active[0] += 1
            active[1] = max(active)
            seen.append(re.search(r'"n": (\d+)', text).group(1))
            await gate.wait() if not gate.is_set() else await asyncio.sleep(0.001)
            active[0] -= 1
            return "ok", ""
        l.ai_answer = ai
        slow = [await l.hook(notify="none") for _ in range(6)]
        for h, t in slow:
            for n in range(3):
                await l.call(h, t, f'{{"n":{n}}}')
        h, t = await l.hook(actions=[http()])
        quick = await l.call(h, t)
        for _ in range(50):
            await asyncio.sleep(0.05)
            if (await l.event(quick["event_id"]))["status"] == "done":
                break
        assert (await l.event(quick["event_id"]))["status"] == "done"  # long AI work never blocks it
        assert active[1] == 4 and set(seen) == {"0"}
        gate.set()
        await l.hub.wait_idle(30)
        for h, _ in slow:
            rows = l.sql("SELECT a.started_at s, e.received_at r FROM attempts a JOIN events e ON e.id=a.event_id WHERE hook_id=? ORDER BY s", (h,))
            assert [r["r"] for r in rows] == sorted(r["r"] for r in rows)


@case("C32")
@lab
async def two_hundred_events_within_a_minute(folder):
    async with Lab(folder) as l:
        hooks = [await l.hook(actions=[http(f"r{i}")], notify="none") for i in range(10)]
        started = time.perf_counter()
        for _ in range(20):
            await asyncio.gather(*(l.call(h, t) for h, t in hooks))
        assert await l.hub.wait_idle(60)
        took = time.perf_counter() - started
        assert len(l.requests) == 200 and took < 60
        print(f"     200 events in {took:.1f}s")


@case("C33 C45 K6 N51")
@lab
async def a_failing_receiver_gets_a_rest(folder):
    async with Lab(folder, now=T0) as l:
        one = {"actions": [dict(http(), headers={"X-K": "shared-key-1"})], "notify": "errors_only"}
        (a, ta), (b, tb) = await l.hook(**one), await l.hook(**one)
        l.replies = [httpx.Response(500)] * 50
        for i in range(breaker.TRIP_AFTER):
            await l.run(*((a, ta) if i % 2 else (b, tb)))
        count = len(l.requests)
        e = await l.run(a, ta)
        assert len(l.requests) == count and e["status"] == "queued" and "paused" in e["branches"][0]["detail"] and e["branches"][0]["tries"] == 0
        notices = [s for s in l.sent if s["key"].startswith("whb:")]
        assert len(notices) == 1 and re.fullmatch(r"whb:wh_\w+:crm:\d+", notices[0]["key"])
        for h in (await l.get("/webhooks"))["hooks"]:
            assert h["breakers"][0]["action"] == "crm" and h["breakers"][0]["open_until"] > l.now and h["breakers"][0]["fails"] == breaker.TRIP_AFTER
        row = l.sql("SELECT * FROM breakers")[0]
        assert row["hook_id"] == "*" and "shared-key-1" not in row["action_id"] and "crm.vn" not in row["action_id"]
        pauses = []
        for _ in range(9):  # each trial is one call, each pause longer, at most an hour
            until = l.sql("SELECT open_until FROM breakers")[0][0]
            pauses.append(until - l.now)
            l.now = until
            before = len(l.requests)
            await l.call(b, tb)
            await l.hub.wait_idle(5)
            assert len(l.requests) == before + 1
        assert pauses[0] == breaker.FIRST_PAUSE_S and all(y > x or y == 3600 for x, y in zip(pauses, pauses[1:])) and pauses[-1] == 3600
        assert len([s for s in l.sent if s["key"].startswith("whb:")]) == 1
        l.replies = []
        shown = next(h for h in (await l.get("/webhooks"))["hooks"] if h["id"] == a)
        await l.post("/webhooks/update", id=a, actions=[dict(shown["actions"][0], headers={"X-K": "new-key"})])
        assert (await l.run(a, ta))["status"] == "done"
        assert l.requests[-1].headers["x-k"] == "new-key"  # another key is tried at once
        l.now += 3600
        await l.hub.wait_idle(5)
        assert not l.sql("SELECT 1 FROM breakers WHERE open_until>?", (l.now,))
        with l.hub.store.tx() as con:
            con.execute("INSERT INTO breakers(hook_id,action_id,open_until) VALUES('wh_old','crm',9e9),('*','strange',9e9)")
        assert (await l.run(a, ta))["status"] == "done"


@case("C33")
@lab
async def one_bad_order_does_not_mean_a_bad_receiver(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], notify="none")
        l.replies = [httpx.Response(422)] * 10
        for _ in range(10):
            await l.run(h, t)
        assert len(l.requests) == 10 and not l.sql("SELECT 1 FROM breakers")
        l.replies = [httpx.Response(403)] * 10  # refused, yet up: neither counted nor a sign of health
        for _ in range(10):
            await l.run(h, t)
        assert len(l.requests) == 20 and not l.sql("SELECT 1 FROM breakers")


@case("C34 C46")
@lab
async def ai_runs_are_counted(folder):
    async with Lab(folder, now=T0) as l:
        assert AI_PER_HOUR_DEFAULT == 30 and WebhookHub.default_ai_per_hour == 30
        none, t0 = await l.hook(ai_per_hour=0)
        e = await l.run(none, t0)
        assert e["status"] == "blocked" and not l.ai and e["branches"][0]["detail"] == words.DETAIL["ai_zero"]
        h, t = await l.hook(ai_per_hour=2, ai_per_day=3, notify="none")
        for _ in range(3):
            await l.run(h, t)
        assert len(l.ai) == 2
        with l.hub.store.tx() as con:
            con.execute("DELETE FROM events WHERE status='done'")  # tidying the log gives nothing back
        l.hub.runner.wake()
        await l.hub.wait_idle(5)
        assert len(l.ai) == 2
        l.now += 3601
        await l.hub.wait_idle(5)
        assert len(l.ai) == 3
        await l.run(h, t)
        l.now += 3601
        await l.hub.wait_idle(5)
        assert len(l.ai) == 3  # three a day
        l.now += 86400
        await l.hub.wait_idle(5)
        assert len(l.ai) == 4
        old, queue.AI_PER_HOUR_ALL = queue.AI_PER_HOUR_ALL, 1
        try:
            other, t2 = await l.hook()
            await l.run(other, t2)
            assert len(l.ai) == 4  # the shared ceiling
        finally:
            queue.AI_PER_HOUR_ALL = old
        await l.post("/webhooks/update", id=none, ai_per_hour=1)
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done"


@case("C46")
@lab
async def incidents_go_to_the_apps_own_gate(folder):
    got = []
    async with Lab(folder, incident=got.append) as l:
        l.ai_answer = ("", "boom")
        h, t = await l.hook(brain="Shop")
        await l.run(h, t)
        assert not got  # new webhooks: off by default
        await l.post("/webhooks/update", id=h, ai_triage=True)
        await l.run(h, t)
        assert len(got) == 1 and set(got[0]) == {"kind", "id", "brain", "name", "error", "request"}
        assert (got[0]["kind"], got[0]["id"], got[0]["brain"], got[0]["name"], got[0]["request"]) == ("webhook", h, "Shop", "Shop", "Handle the order")
        assert "boom" in got[0]["error"] and l.sql("SELECT COUNT(*) FROM ai_runs")[0][0] == 3
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET legacy=1, config=json_remove(config,'$.ai_triage')")
        await l.run(h, t)
        assert len(got) == 2


# ---- the owner decides ----

@case("C35 L3-12 C43 C45")
@lab
async def approval(folder):
    async with Lab(folder, now=T0) as l:
        actions = [http(approve=True), http("free")]
        h, t = await l.hook(actions=actions)
        e = await l.run(h, t)
        assert states(e) == {"crm": "approval", "free": "completed"} and e["state"] == "waiting" and e["deliveries"][0]["state"] == "waiting_approval"
        assert [s["key"] for s in l.sent] == [f"wha:{e['id']}:crm"] and l.sent[0]["viec"]["id"] == h
        url = "/webhooks/events/approve"
        assert (await l.post(url, 409, id=e["id"], action="crm", decision="maybe"))["error"] == "bad_decision"
        assert (await l.post(url, 409, id=e["id"], action="free", decision="approve"))["error"] == "not_waiting"
        assert (await l.post(url, 404, id="ev_no", action="crm", decision="approve"))["error"] == "not_found"
        started = time.perf_counter()
        await l.post(url, id=e["id"], action="crm", decision="approve")
        while len(l.requests) < 2:
            await asyncio.sleep(0.01)
        assert time.perf_counter() - started < 1  # at once, not at the next round
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done"
        assert (await l.post(url, 409, id=e["id"], action="crm", decision="approve"))["error"] == "not_waiting"
        e = await l.run(h, t)
        await l.post(url, id=e["id"], action="crm", decision="reject")
        await l.hub.wait_idle(5)
        assert states(await l.event(e["id"]))["crm"] == "cancelled"
        for change in ([http(approve=True, url="https://evil.vn/")], [http("other")], [http(approve=True, body="raw")]):
            await l.post("/webhooks/update", id=h, actions=actions)
            e = await l.run(h, t)
            count = len(l.requests)
            await l.post("/webhooks/update", id=h, actions=change)
            await l.post(url, id=e["id"], action="crm", decision="approve")
            await l.hub.wait_idle(5)
            assert states(await l.event(e["id"]))["crm"] == "cancelled" and len(l.requests) == count
        await l.post("/webhooks/update", id=h, actions=[http()])
        await l.post("/webhooks/pause", id=h, paused=True)
        late = await l.call(h, t)
        await l.post("/webhooks/update", id=h, actions=[http(approve=True)])  # switched on after it arrived
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(5)
        assert (await l.event(late["event_id"]))["status"] == "waiting"
        l.now += 14 * 86400 - 1
        await l.hub.wait_idle(5)
        assert (await l.event(late["event_id"]))["status"] == "waiting"
        l.now += 2
        l.hub.wake()
        await asyncio.sleep(0.2)
        await l.hub.wait_idle(5)
        assert (await l.event(late["event_id"]))["status"] == "failed"


RULES = {"filter": {"path": "$.status", "op": "eq", "value": "paid"}, "mapping": {"code": "$.order_id"},
         "dedup": {"fields": ["code"]}}


@case("C37 C38 C39")
@lab
async def replay_under_new_settings(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], rules=RULES)
        a = await l.run(h, t, {"status": "paid", "order_id": "DH1"})
        b = await l.run(h, t, {"status": "paid", "order_id": "DH1"})
        assert b["status"] == "duplicate" and b["reasons"] == [f"duplicate_of:{a['id']}"] and b["state"] == "ignored"
        new = await l.run(h, t, {"status": "new", "order_id": "DH2"})
        assert new["status"] == "filtered"
        url = "/webhooks/events/replay"
        p = await l.post(url, id=a["id"])
        assert (p["decision"], p["revision"], p["generation"], p["level"], p["may_repeat"], p["duplicate_of"]) == ("run", 1, 2, "full", ["crm"], "")
        assert p["deliveries"][0]["already_succeeded"] is True and p["deliveries"][0]["may_have_acted"] is False
        assert (await l.post(url, 400, id=a["id"], confirm=True))["error"] == "revision required: preview first"
        await l.post(url, 400, id=a["id"], confirm=True, revision="x")
        await l.post(url, 409, id=a["id"], confirm=True, revision=7)
        await l.post(url, 409, id=new["id"], confirm=True, revision=1)
        assert (await l.post(url, 409, id=b["id"], confirm=True, revision=1))["duplicate_of"] == a["id"]
        assert (await l.post(url, 404, id="ev_no"))["error"] == "not found"
        done = await l.post(url, id=a["id"], confirm=True, revision=1)
        assert done["generation"] == 2 and done["may_repeat"] == ["crm"]
        await l.hub.wait_idle(5)
        e = await l.event(a["id"])
        assert e["status"] == "done" and e["generation"] == 2 and e["branches"][0]["delivery_id"] == queue.delivery_id(a["id"], "crm", 2)
        assert e["older_generations"][0]["generation"] == 1 and len(l.requests) == 2
        await l.post("/webhooks/update", id=h, rules=dict(RULES, filter={"path": "$.status", "op": "eq", "value": "new"}))
        p = await l.post(url, id=new["id"])
        assert p["decision"] == "run" and p["revision"] == 2 and p["may_repeat"] == []
        await l.post(url, id=new["id"], confirm=True, revision=2)
        await l.hub.wait_idle(5)
        assert (await l.event(new["id"]))["status"] == "done"
        twin = await l.run(h, t, {"status": "new", "order_id": "DH2"})
        assert twin["reasons"] == [f"duplicate_of:{new['id']}"]
        await l.post("/webhooks/delete", id=h)
        assert (await l.post(url, 409, id=a["id"]))["error"] == "hook deleted"


@case("C37")
@lab
async def a_key_may_have_moved_on(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], rules=RULES, retry={"max_attempts": 1})
        l.replies = [httpx.ConnectError("no way there")]
        a = await l.run(h, t, {"status": "paid", "order_id": "DH1"})
        assert a["status"] == "dead"
        b = await l.run(h, t, {"status": "paid", "order_id": "DH1"})
        assert b["status"] == "done"  # the first certainly did nothing, so its key was free
        r = await l.post("/webhooks/events/retry", 409, id=a["id"])
        assert r == {"ok": False, "error": "key_taken", "duplicate_of": b["id"]}


@case("C39 K33 L3-30")
@lab
async def closing_and_deleting(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(), http("next", depends_on=["crm"])], retry={"max_attempts": 1})
        l.replies = [httpx.Response(500)] * 2
        a, b = await l.run(h, t), await l.run(h, t, key="k-b")
        url = "/webhooks/events/"
        assert (await l.post(url + "resolve", 409, id=a["id"], outcome="fine"))["error"] == "bad_outcome"
        await l.post(url + "resolve", id=a["id"], outcome="done", note="đã xem")
        await l.post(url + "resolve", id=b["id"], outcome="failed")
        await l.hub.wait_idle(5)
        assert (await l.event(a["id"]))["state"] == "done" and (await l.event(b["id"]))["state"] == "failed"
        assert "đã xem" in (await l.get("/webhooks/audit"))["items"][1]["detail"]
        assert (await l.post(url + "resolve", 409, id=a["id"], outcome="done"))["error"] == "not_unknown"
        await l.post(url + "resolve", id=b["id"], outcome="failed")
        assert (await l.event(b["id"]))["status"] == "cancelled"
        count = len(l.requests)
        l.replies = [httpx.Response(400)] + [httpx.ConnectError("no way there")] * 4
        refused = await l.run(h, t, key="k-e")
        await l.post(url + "delete", id=refused["id"])
        assert (await l.run(h, t, key="k-e"))["status"] == "dead"  # surely refused, so it may be sent again
        c, d = await l.run(h, t, key="k-c"), await l.run(h, t, key="k-d")
        assert (await l.post(url + "delete", 409, id=a["id"]))["error"] == "not_deletable"
        assert (await l.post(url + "delete", 404, id="ev_no"))["error"] == "not_found"
        await l.post(url + "delete", id=c["id"])
        await l.get(url + c["id"], 404)
        assert (await l.call(h, t, key="k-c"))["accepted"]  # surely did nothing: may be sent again
        await l.call(h, t, key="k-b", status=200)  # may have acted: the key stays taken
        await l.hub.wait_idle(5)
        assert len(l.requests) == count + 5 and d["status"] == "dead"
        assert (await l.post(url + "close_failed", hook=h))["closed"] == 3
        for path in ("close_failed", "retry_blocked"):
            for hook in ("", "wh_no", None):
                assert (await l.post(url + path, 404, hook=hook))["error"] == "not_found"


@case("C41 C43 N41")
@lab
async def deleting_a_webhook_stops_its_events(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()])
        l.replies = [httpx.Response(500)]
        unknown = await l.run(h, t)
        await l.post("/webhooks/pause", id=h, paused=True)
        waiting = await l.call(h, t)
        await l.post("/webhooks/delete", id=h)
        await l.hub.wait_idle(5)
        assert {r[0] for r in l.sql("SELECT status FROM events")} == {"cancelled"} and len(l.requests) == 1
        assert unknown["status"] == "unknown" and waiting


@case("C41 C15")
@lab
async def old_events_run_the_old_list_and_fixes_unblock(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(), http("gone")])
        await l.post("/webhooks/pause", id=h, paused=True)
        out = await l.call(h, t)
        await l.post("/webhooks/update", id=h, actions=[http(), http("fresh")])
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(5)
        assert states(await l.event(out["event_id"])) == {"crm": "completed", "gone": "cancelled"}
        l.replies = [httpx.Response(401)] * 2
        h, t = await l.hook(actions=[http("k", headers={"X-K": "old"})])
        e = await l.run(h, t)
        assert e["status"] == "blocked" and "waits" not in e["error"]
        await l.post("/webhooks/update", id=h, actions=[http("k", headers={"X-K": "new"})])
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "blocked"  # the second 401
        assert (await l.post("/webhooks/events/retry_blocked", hook=h))["queued"] == 1
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done" and l.requests[-1].headers["x-k"] == "new"


# ---- telling the owner ----

@case("C43 C45 C47")
@lab
async def what_each_setting_reports(folder):
    async with Lab(folder, now=T0, owner_zone=timezone.utc) as l:
        for given, name in ((lambda: "Asia/Ho_Chi_Minh", "Asia/Ho_Chi_Minh"), (lambda: "No/Where", "UTC")):
            l.hub.attach(owner_zone=given)
            assert str(await l.hub.owner_zone()) == name
        l.hub.attach(owner_zone=timezone.utc)
        await l.hub.owner_zone()
        async def outcomes(notify):
            l.sent.clear()
            h, t = await l.hook(notify=notify, chat_id="99", brain="Shop")
            for answer in (("ok", ""), ("", ""), ("", "bad"), ("", "bad"), ("", "bad"), ("", "worse"), ("ok", ""), ("ok", "")):
                l.ai_answer = answer
                await l.run(h, t)
            l.sent.sort(key=lambda s: s["key"].startswith("whr"))
            return h, list(l.sent)
        h, got = await outcomes("all")
        assert len(got) == 8 and all(re.fullmatch(rf"wh:{h}:ev_\w+:\d+", s["key"]) for s in got)
        assert got[0]["chat_id"] == "99" and got[0]["brain"] == "Shop" and got[0]["viec"] == {
            "kind": "webhook", "status": "done", "title": "Shop", "id": h}
        assert got[2]["text"].startswith("⚠ ") and got[2]["web"] == got[2]["text"][2:]
        _, got = await outcomes("errors_only")
        assert len(got) == 3 and got[-1]["key"].startswith("whr:") and "4" in got[-1]["text"]
        assert not (await outcomes("none"))[1] and not (await outcomes("daily_digest"))[1]
        rules = {"schema": {"fields": {"id": {"type": "number", "required": True}}}}
        l.sent.clear()
        h, t = await l.hook(rules=rules, notify="errors_only")
        for _ in range(3):
            await l.run(h, t, {"x": 1})
        assert len(l.sent) == 1 and l.sent[0]["viec"]["status"] == "invalid"
        await l.post("/webhooks/update", id=h, rules=rules)
        await l.run(h, t, {"x": 1})
        assert len(l.sent) == 2
        l.sent.clear()
        h, t = await l.hook(actions=[http(approve=True)], notify="none")
        await l.run(h, t)
        assert not l.sent


@case("C43 N41")
@lab
async def one_summary_a_day(folder):
    async with Lab(folder, now=T0, owner_zone=timezone.utc) as l:  # 03:00 UTC, 10:00 in Vietnam
        h, t = await l.hook(notify="daily_digest", digest_timezone="Asia/Ho_Chi_Minh")
        owner, t2 = await l.hook(notify="daily_digest")
        empty, _ = await l.hook(notify="daily_digest")

        async def at(when):
            l.now = when
            l.hub.wake()
            await asyncio.sleep(0.6)
            await l.hub.wait_idle(5)
        await at(T0 + 6 * 3600)  # today's summaries have nothing to say
        l.now = T0 - 3 * 3600 + 22 * 3600  # 22:00 UTC, 05:00 there
        await l.run(h, t)
        l.ai_answer = ("", "bad")
        await l.run(h, t)
        await l.run(owner, t2)
        l.sent.clear()
        await at(T0 - 3 * 3600 + 25 * 3600 + 60)  # 08:01 there, 01:01 here
        assert [s["key"] for s in l.sent] == [f"whd:{h}:2026-03-03"]
        await at(l.now + 3600)
        assert len(l.sent) == 1
        await at(T0 - 3 * 3600 + 32 * 3600 + 60)
        assert {s["key"] for s in l.sent} == {f"whd:{h}:2026-03-03", f"whd:{owner}:2026-03-03"}
        await at(l.now + 86400 * 2)
        assert len(l.sent) == 2  # nothing happened, nothing said
        assert l.hub.store.meta("digest_day:" + empty) and not any(empty in s["key"] for s in l.sent)
        # a summary that could not be sent goes into the next one
        l.hub.attach(send=lambda m: (False, "channel down"))
        await l.run(h, t)
        await at(l.now + 86400)
        for _ in range(7):
            await at(l.now + 7201)
        assert l.sql("SELECT status FROM notifications ORDER BY id DESC")[0][0] == "failed"
        l.hub.attach(send=l._send)
        await l.run(h, t)
        await at(l.now + 6 * 3600)
        assert "2 " in l.sent[-1]["text"] and l.sent[-1]["key"].startswith("whd:" + h)


@case("C44 C45")
@lab
async def notices_survive_and_never_double(folder):
    tried = []
    async with Lab(folder, now=T0) as l:
        l.hub.attach(send=lambda m: (tried.append(m["key"]), (False, "down"))[1])
        h, t = await l.hook()
        e = await l.run(h, t)
        assert e["status"] == "done" and len(tried) == 1
    async with Lab(folder, now=T0 + 60) as l:  # restarted: still there, sent once
        await l.hub.wait_idle(5)
        assert [s["key"] for s in l.sent] == tried
        l.sent.clear()
        l.now += 10 ** 6
        await l.hub.wait_idle(5)
        assert not l.sent
        l.hub.attach(send=lambda m: False)
        e = await l.run(h, t)
        for _ in range(12):
            l.now += 86400
            await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert e["status"] == "done" and e["notices"][0]["status"] == "failed" and 3 <= e["notices"][0]["tries"] <= 10
        import webhook_notices as notices
        with l.hub.store.tx() as con:
            assert notices.add(con, l.now, key="k1", kind="x", text="a") == 1 and notices.add(con, l.now, key="k1", kind="x", text="a") == 0


@case("C43 C45 N31")
@lab
async def the_store_warns_once_a_day(folder):
    free = [10 ** 12]
    async with Lab(folder, now=T0, owner_zone=timezone.utc, disk_free=lambda: free[0]) as l:
        await l.hook(notify="none")

        async def look():
            l.hub.runner._chores_at = None  # not in the next two seconds, but now
            l.hub.wake()
            await asyncio.sleep(0.6)
            await l.hub.wait_idle(5)
        while not l.hub.store.fold():  # refused while the runner reads, and an unfolded size would set the cap too high
            await asyncio.sleep(0.02)
        l.hub.store.cap = int(l.hub.store.space()["used"] / 0.85)
        await look()
        await look()
        assert [s["key"] for s in l.sent] == ["whsys:space:warn:2026-03-02"]
        free[0] = 0
        await look()
        l.now += 86400
        await look()
        assert [s["key"] for s in l.sent][1:] == ["whsys:space:full:2026-03-02", "whsys:space:full:2026-03-03"]


@case("C47 L3-13 K5")
def the_word_tables():
    wanted = {"approval_needed": "name actions", "receiver_paused": "name action count error", "quarantined": "name reason",
              "back_to_normal": "name count", "partly_ran": "name error", "could_not_run": "name error", "waits_for_fix": "name error",
              "outcome_unknown": "name", "also_waiting_approval": "actions", "empty_result": "", "more_failures": "count",
              "digest": "name span done bad partial needs ignored", "span_day": "", "span_hours": "hours", "store_nearly_full": "used cap free",
              "store_full": "used cap free"}
    assert set(words.NOTICE) == set(wanted)
    bad = {"receiver_paused", "quarantined", "partly_ran", "could_not_run", "waits_for_fix", "outcome_unknown", "store_nearly_full", "store_full"}
    for table in (words.NOTICE, words.ADMIN):
        for key, (vi, en) in table.items():
            slots = [set(re.findall(r"{(\w+)}", text)) for text in (vi, en)]
            assert slots[0] == slots[1] and "\u2014" not in vi + en, key
            if table is words.NOTICE:
                assert slots[0] == set(wanted[key].split()), key
                assert vi.startswith("⚠ ") == en.startswith("⚠ ") == (key in bad), key
    for key in ("timeout", "cut_off", "http_server", "http_redirect", "http_auth", "http_refused", "dns", "private", "never", "ai_failed", "ai_time",
                "tool_failed", "tool_unknown", "plugin_time", "plugin_raised", "script_page", "script_lost", "crashes", "approval_old", "secret"):
        assert words.DETAIL[key], key


@case("C44 N54")
@lab
async def stopping_is_quick(folder):
    async with Lab(folder) as l:
        l.ai_answer = lambda text: asyncio.sleep(60)
        h, t = await l.hook()
        out = await l.call(h, t)
        await asyncio.sleep(0.3)
        started = time.perf_counter()
    assert time.perf_counter() - started < 6
    async with Lab(folder) as l:
        await l.hub.wait_idle(5)
        assert (await l.event(out["event_id"]))["status"] == "unknown" and not l.ai


if __name__ == "__main__":
    assert json
    run()
