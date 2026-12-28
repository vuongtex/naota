"""The fifth round, second half: room, going back a version, judging ahead, messages."""
import asyncio
import json
import os
from datetime import timezone

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, answers, http, lab, states, until
import webhook_journal as journal
from webhook_rollback import rollback

T0 = 1772420400.0  # 03:00 in UTC
DAY = 86400
RULES = {"filter": {"path": "$.go", "op": "eq", "value": True}, "dedup": {"fields": ["id"]}, "mapping": {"id": {"path": "$.id", "required": True}}}


def change(l, sql, *args):
    with l.hub.store.tx() as con:
        con.execute(sql, args)


@case("W75")
@lab
async def the_log_is_folded_before_saying_full(folder):
    async with Lab(folder, with_runner=False, now=T0, owner_zone=timezone.utc) as l:
        h, t = await l.hook(limits={"body_kb": 1024})
        store = l.hub.store
        first = (await l.call(h, t))["event_id"]
        change(l, "UPDATE events SET status='done', finished_at=1, notified_at=1")
        store.fold()
        cap = store.space()["used"] + 1_500_000
        await l.call(h, t, b"x" * 1_000_000)  # once in the store, and once more in the log beside it
        store.cap = cap
        assert store.space()["used"] > cap
        await l.call(h, t)
        assert (await l.event(first))["status"] == "done"  # nothing had to be deleted for it
        store.fold()
        store.cap = int(store.space()["used"] / 0.75)
        change(l, "UPDATE events SET body=zeroblob(900000) WHERE size>900000")
        change(l, "UPDATE events SET body=zeroblob(1000000) WHERE size>900000")
        assert store.space()["level"] != "ok"
        assert (await l.get("/webhooks/health"))["health"]["level"] == "ok"


@case("W76")
@lab
async def quarantined_events_do_not_wait(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"schema": {"id": {"type": "number", "required": True}}}, limits={"backlog": 3}, notify="none")
        for _ in range(3):
            await l.run(h, t, {"x": 1})
        assert (await l.run(h, t))["status"] == "done" and len(l.sql("SELECT 1 FROM events WHERE status='invalid'")) == 3


@case("W77")
@lab
async def an_old_revision_never_replaces_the_key(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(headers={"X-Key": "key-new"})])
        old = json.loads(l.sql("SELECT config FROM hooks")[0][0])
        old["actions"][0]["headers"]["X-Key"] = "key-old"
        change(l, "INSERT INTO hook_revisions(hook_id,revision,config,at,by) VALUES(?,0,?,1,'owner')", h, json.dumps(old))
    async with Lab(folder) as l:
        await l.run(h, t)
        assert l.requests[0].headers["x-key"] == "key-new"
        assert "key-old" not in "".join(r[0] for r in l.sql("SELECT config FROM hook_revisions"))


@case("W78")
@lab
async def what_the_owner_did_in_the_old_version_stays(folder):
    names = ("runs", "off", "stopped_there", "started_there", "held", "held_then_started", "rules", "gone")
    async with Lab(folder) as l:
        ids, tokens = {}, {}
        for name in names:
            ids[name], tokens[name] = await l.hook(name=name, **({"rules": RULES} if name == "rules" else {}), actions=[http()] if name == "gone" else [])
        l.replies = [httpx.Response(500)]
        lost = await l.run(ids["gone"], tokens["gone"])
        assert lost["status"] == "unknown"
        for name in ("off", "started_there"):
            await l.post("/webhooks/update", id=ids[name], enabled=False)
        for name in ("held", "held_then_started"):
            await l.post("/webhooks/pause", id=ids[name], paused=True)
    rollback(folder)
    path = os.path.join(folder, "webhooks.json")
    with open(path, encoding="utf-8") as f:
        hooks = [h for h in json.load(f)["hooks"] if h["id"] != ids["gone"]]
    for hook in hooks:
        if hook["id"] in (ids["started_there"], ids["held_then_started"], ids["stopped_there"]):
            hook["enabled"] = not hook["enabled"]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"hooks": hooks}, f)
    async with Lab(folder) as l:
        now = {h["name"]: (h["enabled"], h["paused"]) for h in (await l.get("/webhooks"))["hooks"]}
        assert now == {"runs": (True, False), "off": (False, False), "stopped_there": (False, False), "started_there": (True, False),
                       "held": (True, True), "held_then_started": (True, False), "rules": (True, False)}
        assert (await l.http.post("/hooks/" + ids["gone"], headers={"authorization": "Bearer " + tokens["gone"]}, content="{}")).status_code == 401
        await l.hub.wait_idle(5)
        assert l.sql("SELECT status FROM events WHERE id=?", (lost["id"],))[0][0] == "unknown"


@case("W79")
@lab
async def only_real_work_waits_its_turn(folder):
    go, started = asyncio.Event(), []

    async def slow(*_):
        started.append(1)
        await go.wait()
        return "done", ""
    async with Lab(folder, run_ai=slow) as l:
        h, t = await l.hook(rules=RULES)
        first = (await l.call(h, t, {"go": True, "id": 1}))["event_id"]
        await until(lambda: started)
        sent = [(await l.call(h, t, body))["event_id"] for body in (
            {"go": True, "id": 1}, {"go": False, "id": 2}, {"go": True}, b"{broken", {"go": True, "id": 3}, {"go": True, "id": 3})]

        def seen():
            return [l.sql("SELECT status FROM events WHERE id=?", (e,))[0][0] for e in sent]
        try:
            await until(lambda: seen() == ["duplicate", "filtered", "invalid", "invalid", "queued", "duplicate"], 2.5)
        finally:
            go.set()
        assert len(started) == 1
        await l.hub.wait_idle(10)
        assert (await l.event(first))["status"] == "done" and seen()[4] == "done" and len(started) == 2
        e = await l.event(sent[4])
        assert e["tries"] == 1 and l.sql("SELECT runs FROM hooks")[0][0] == 2
        assert (await l.event(sent[0]))["reasons"] == [f"duplicate_of:{first}"] and (await l.event(sent[5]))["reasons"] == [f"duplicate_of:{sent[4]}"]


@case("W80")
@lab
async def quarantined_events_are_cleaned_too(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(rules={"schema": {"id": {"type": "number", "required": True}}}, retention_days=5, notify="none")
        old = []
        for i in range(3):
            l.now += 1
            old.append((await l.run(h, t, {"x": i}))["id"])
        l.now += 4 * DAY
        journal.clean(l.hub.store, l.now)
        assert len(l.sql("SELECT 1 FROM events")) == 3
        fine = (await l.run(h, t))["id"]
        real, journal.MAX_ROWS_PER_HOOK = journal.MAX_ROWS_PER_HOOK, 2
        try:
            journal.clean(l.hub.store, l.now)  # too many of them, and older than a day
        finally:
            journal.MAX_ROWS_PER_HOOK = real
        assert {r[0] for r in l.sql("SELECT id FROM events")} == {*old[1:], fine}
        l.now += 2 * DAY
        journal.clean(l.hub.store, l.now)
        assert [r[0] for r in l.sql("SELECT id FROM events")] == [fine]


@case("W81")
@lab
async def only_an_ai_that_failed_is_analysed(folder):
    got = []
    async with Lab(folder, incident=got.append) as l:
        actions = [{"id": "bot", "kind": "ai"}, http()]
        answers(l, crm=400)
        h, t = await l.hook(actions=actions, ai_triage=True)
        assert (await l.run(h, t))["status"] == "failed" and not got  # the AI did well
        l.ai_answer = ("", "boom")
        assert (await l.run(h, t))["status"] == "failed" and len(got) == 1
        h, t = await l.hook(actions=[http()], ai_triage=True)
        assert (await l.run(h, t))["status"] == "failed" and len(got) == 1


@case("W82")
@lab
async def the_same_trouble_is_one_message(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], notify="errors_only")
        for code, text in ((400, "Order DH-1001 is wrong"), (404, "no order 77"), (409, "taken"), (410, "gone"), (422, "Order DH-1002 is wrong")):
            l.replies = [httpx.Response(code, text=text)]
            assert (await l.run(h, t))["status"] == "failed"
        assert len(l.sent) == 1
        l.replies = [httpx.Response(401)]
        await l.run(h, t)
        assert len(l.sent) == 2  # another kind of trouble is another message
        l.sent.clear()
        h, t = await l.hook(notify="errors_only")
        for error in ("order DH1 not found", "Order DH2 not found", "the model is asleep"):
            l.ai_answer = ("", error)
            await l.run(h, t)
        assert len(l.sent) == 2


@case("W83")
@lab
async def a_day_counts_what_ended_in_it(folder):
    async with Lab(folder, now=T0, owner_zone=timezone.utc) as l:
        async def at(when):
            l.now = when
            l.hub.wake()
            await asyncio.sleep(0.15)
            await l.hub.wait_idle(5)
        h, t = await l.hook(notify="daily_digest", actions=[http()], retry={"max_attempts": 2, "delays_s": [320], "jitter_ratio": 0})
        eight = T0 + 5 * 3600
        await at(eight - 20)
        l.replies = [httpx.ConnectError("no way there")] * 2
        e = await l.run(h, t)
        assert e["branches"][0]["state"] == "retry_wait"
        await at(eight + 5)
        assert not l.sent  # still at work: this summary has nothing to say
        await at(eight + 305)
        assert (await l.event(e["id"]))["status"] == "dead"
        await at(eight + DAY + 5)
        assert len(l.sent) == 1 and "1" in l.sent[0]["text"]
        # Running it again and ending well does not bring it into another day.
        await l.post("/webhooks/events/retry", id=e["id"])
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done"
        await at(eight + 2 * DAY + 5)
        assert len(l.sent) == 1


@case("W84")
@lab
async def descriptions_in_one_line(folder):
    async with Lab(folder, list_tools=lambda *_: [{"name": "a", "description": "  Gửi\n\n   một\ttin  " + "x " * 200}]) as l:
        said = (await l.get("/webhooks/tools"))["tools"][0]["description"]
        assert said.startswith("Gửi một tin x x") and len(said) <= 200


@case("W85")
@lab
async def lost_work_is_given_up_at_once(folder):
    go = asyncio.Event()

    async def slow(*_):
        await go.wait()
        return "done", ""
    async with Lab(folder, run_ai=slow) as l:
        answers(l, bad=400)
        h, t = await l.hook(actions=[{"id": "bot", "kind": "ai"}, http("bad"), http("good"), http("both", depends_on=["bot", "bad"]),
                                     http("next", depends_on=["good"])])
        event = (await l.call(h, t))["event_id"]

        def seen(action):
            return [r[0] for r in l.sql("SELECT status FROM deliveries WHERE event_id=? AND action_id=?", (event, action))]
        try:
            await until(lambda: seen("both") == ["cancelled"] and seen("next") == ["completed"])
            assert seen("bot") == ["running"]
        finally:
            go.set()
        await l.hub.wait_idle(5)
        assert states(await l.event(event)) == {"bot": "completed", "bad": "failed", "good": "completed", "both": "cancelled", "next": "completed"}


@case("W86")
@lab
async def receipts_are_easy_to_read(folder):
    async with Lab(folder) as l:
        l.replies = [httpx.Response(200, text="ok")]
        h, t = await l.hook(actions=[http()])
        e = await l.run(h, t)
        assert [r["detail"] for r in e["timeline"] if r["step"] == "receipt"] == ['crm: {"status": 200, "body": "ok"}']


if __name__ == "__main__":
    run()
