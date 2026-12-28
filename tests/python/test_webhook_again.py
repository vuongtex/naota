"""Later rounds after trying the group in the real app."""
import asyncio
import csv
import io
import json

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, lab, sign
import webhook_words as words
from webhook_masking import Masker
from webhook_store import StoreError

T0 = 1772420400.0
RULES = {"filter": {"path": "$.go", "op": "eq", "value": True}, "mapping": {"id": {"path": "$.id", "required": True}}, "dedup": {"fields": ["id"]}}


def http(action_id="crm", **more):
    return {"id": action_id, "kind": "http", "url": f"https://{action_id}.vn/x", **more}


def answers(l, **codes):
    """Give each receiver (`crm` is crm.vn) its own HTTP status; the others say 200."""
    l.hub.attach(transport=httpx.MockTransport(lambda r: httpx.Response(codes.get(r.headers["host"].split(".")[0], 200), text="ok")))


def steps(event, step):
    return [row["detail"] for row in event["timeline"] if row["step"] == step]


def states(event):
    return {b["action_id"]: b["status"] for b in event["branches"]}


def opening(key):
    """How a message to the owner starts, up to its first empty place."""
    return words.NOTICE[key][1].split("{error}")[0].format(name="Shop", count=1, action="crm").rstrip()


async def resolve(l, event, outcome, note=""):
    await l.post("/webhooks/events/resolve", id=event["id"], outcome=outcome, note=note)
    await l.hub.wait_idle(5)
    return await l.event(event["id"])


@case("W41")
@lab
async def an_order_with_the_customer_inside(folder):
    order = {"id": "A1", "total": 250000, "status": "shipping", "created_at": "2026-12-27 09:00", "name": "Lan Anh", "phone": "0901234567",
             "address": "12 Lê Lợi", "note": "gọi trước", "items": [{"name": "Áo", "qty": 2}], "customer": {"id": "K77", "name": "Lan"}}
    async with Lab(folder) as l:
        h, t = await l.hook()
        for key in ("order", "don_hang", "orderInfo"):
            seen = json.loads((await l.run(h, t, {key: order}))["payload"])[key]
            assert {k: seen[k] for k in ("id", "total", "status", "created_at", "items")} == {
                k: order[k] for k in ("id", "total", "status", "created_at", "items")}, key
            assert seen["name"] == "L••••••" and seen["phone"] == "0•••••••••"
            assert "Lê" not in seen["address"] and "trước" not in seen["note"] and seen["customer"]["id"] != "K77"
        assert json.loads((await l.run(h, t, {"orders": [order]}))["payload"])["orders"][0]["id"] == "A1"
    for key in ("customer", "buyer", "order_contact"):  # a person
        assert Masker().document({key: {"id": "A1", "name": "Lan Anh", "phone": "0901234567"}})[key]["id"] != "A1", key
    assert Masker().document({"customer": {"order": {"id": "A1", "name": "Lan"}}})["customer"]["order"]["name"] == "L••"


@case("W42")
@lab
async def the_key_before_the_last_change(folder):
    body = b'{"n":1}'

    async def send(l, hook, secret, delivery, status=202):
        return await l.call(hook, "", body, status, x_hub_signature_256="sha256=" + sign(secret, body), x_github_delivery=delivery)

    def saved(l):
        return json.loads(l.sql("SELECT config FROM hooks")[0][0])["verify"]
    async with Lab(folder, with_runner=False, now=T0) as l:
        hook, _ = await l.hook(verify={"provider": "github", "secret": "first-secret", "previous_secret": "mine-mine", "previous_until": T0 + 99})
        assert not {"previous", "previous_secret", "previous_until"} & set(saved(l))
        await l.post("/webhooks/update", id=hook, verify={"provider": "github", "secret": "second-secret", "overlap_h": 2})
        kept = saved(l)
        assert kept["previous_secret"] == {"$secret": hook + "/verify_prev"} and kept["previous_until"] == T0 + 7200 and "previous" not in kept
        await send(l, hook, "first-secret", "d1")
        # Nothing a caller says moves it.
        await l.post("/webhooks/update", id=hook, verify={"provider": "github", "overlap_h": 2, "previous_secret": {"$secret": "x"}, "previous_until": 5})
        assert saved(l) == kept and (await l.get("/webhooks"))["hooks"][0]["verify"]["previous"] is True
        l.now += 7200
        await send(l, hook, "first-secret", "d2", 401)
        await l.post("/webhooks/update", id=hook, verify={"provider": "github", "overlap_h": 2})
        assert "previous_secret" not in saved(l) and hook + "/verify_prev" not in l.hub.vault._items()
        # A very old config held both keys readable.
        old = json.dumps({"target": "task", "text": "x", "verify": {
            "provider": "github", "secret": "third-secret", "previous_secret": "oldest-secret", "previous_until": l.now + 60}})
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET config=?", (old,))
            con.execute("UPDATE hook_revisions SET config=?", (old,))
    async with Lab(folder, with_runner=False, now=T0 + 7200) as l:
        await send(l, hook, "oldest-secret", "d3")
        assert saved(l)["previous_secret"] == {"$secret": hook + "/verify_prev"} and l.hub.vault.get(hook + "/verify_prev") == "oldest-secret"
        assert not [1 for table in ("hooks", "hook_revisions") for r in l.sql(f"SELECT config FROM {table}") if "oldest" in r[0]]
        assert [r[0] for r in l.sql("SELECT key_version FROM events ORDER BY rowid")] == ["previous", "previous"]


@case("W43")
@lab
async def partly_ran_only_when_it_is_over(folder):
    async with Lab(folder) as l:
        for code, status, key in ((500, "unknown", "outcome_unknown"), (401, "blocked", "waits_for_fix"), (400, "failed", "partly_ran")):
            answers(l, bad=code)
            h, t = await l.hook(actions=[http(), http("bad")])
            assert (await l.run(h, t))["status"] == status and l.sent[-1]["text"].startswith(opening(key)), key
        h, t = await l.hook(actions=[http("bad")])
        await l.run(h, t)
        assert l.sent[-1]["text"].startswith(opening("could_not_run"))


@case("W44")
@lab
async def messages_about_an_event_are_of_kind_event(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules=RULES)
        for body in ({"go": True, "id": 1}, "{"):
            e = await l.run(h, t, body)
            assert [n["kind"] for n in e["notices"]] == ["event"] and steps(e, "notice") == ["event: sent"]
        with l.hub.store.tx() as con:  # the names earlier versions wrote
            con.execute("UPDATE notifications SET kind='quarantined' WHERE event_id=?", (e["id"],))
        e = await l.event(e["id"])
        assert e["notices"][0]["kind"] == "event" and steps(e, "notice") == ["event: sent"]


@case("W45")
@lab
async def the_story_ends_with_the_state(folder):
    async with Lab(folder) as l:
        for code in (500, 401):
            answers(l, crm=code)
            h, t = await l.hook(actions=[http()])
            assert steps(await l.run(h, t), "result") == ["waiting"]
        answers(l)
        h, t = await l.hook(actions=[http(approve=True)])
        e = await l.run(h, t)
        assert steps(e, "result") == ["waiting"]
        await l.post("/webhooks/events/approve", id=e["id"], action="crm", decision="approve")
        await l.hub.wait_idle(5)
        assert steps(await l.event(e["id"]), "result") == ["done"]
        h, t = await l.hook(rules=RULES)
        assert steps(await l.run(h, t, {"go": True, "id": 1}), "result") == ["done"]
        for body, step in (({"go": False, "id": 2}, "ignored"), ({"go": True, "id": 1}, "duplicate"), ("{", "quarantined")):
            e = await l.run(h, t, body)
            assert steps(e, "result") == [] and len(steps(e, step)) == 1
        await l.post("/webhooks/pause", id=h, paused=True)
        assert steps(await l.event((await l.call(h, t, {"go": True, "id": 9}))["event_id"]), "result") == []


@case("W46")
@lab
async def a_tool_that_did_not_answer(folder):
    async def slow(*_):
        await asyncio.sleep(5)
    async with Lab(folder) as l:
        def line(e, state):
            detail = e["branches"][0]["detail"]
            return e["result"] == "" and e["error"] == f"main: {state}" + (f" ({detail})" if detail else "")
        h, t = await l.hook(target="tool", tool="add_row", tool_args={"x": "{{payload.x}}"})
        assert line(await l.run(h, t, {"y": 1}), "dead")
        for said, state in (("ERROR: công cụ bị chặn", "blocked"), ("ERROR: gọi tool lỗi", "unknown")):
            l.tool_answer = said
            assert line(await l.run(h, t, {"x": 1}), state), said
        l.tool_answer = lambda args: 1 / 0
        assert line(await l.run(h, t, {"x": 1}), "unknown")
        l.hub.tool_seconds = 0.05
        l.hub.attach(call_tool=slow)
        assert line(await l.run(h, t, {"x": 1}), "unknown")
        l.hub.attach(brain_ok=lambda brain: False)
        assert line(await l.run(h, t, {"x": 1}), "blocked")
        l.hub.attach(brain_ok=None, call_tool=l._tool)
        l.tool_answer = "ERROR: hết chỗ"  # the tool itself speaks
        e = await l.run(h, t, {"x": 1})
        assert e["error"] == e["branches"][0]["detail"] and "hết chỗ" in e["error"]


@case("W46")
@lab
async def a_sentence_may_be_empty(folder):
    kept = dict(words.DETAIL)
    async with Lab(folder, now=T0) as l:
        try:
            words.DETAIL.update(dict.fromkeys(("http_ok", "tool_time", "needs_approval", "http_server", "closed_bare", "not_connected"), ""))
            answers(l, bad=500)
            h, t = await l.hook(actions=[http(), http("ap", approve=True), http("bad")])
            e = await l.run(h, t)
            assert e["result"] == "crm: succeeded\nap: waiting_approval" and e["error"] == "bad: unknown"
            assert "crm: succeeded HTTP 200" in steps(e, "attempt")
            h, t = await l.hook(actions=[http("bad", retry_safety="idempotent")], retry={"max_attempts": 1})
            e = await l.run(h, t)
            assert e["error"] == f"bad: unknown ({e['branches'][0]['detail']})"
            l.hub.attach(call_tool=None)
            h, t = await l.hook(target="tool", tool="add_row", tool_args={})
            e = await l.run(h, t)
            assert e["error"] == "main: blocked"
        finally:
            words.DETAIL.update(kept)
    for key in ("could_not_run", "receiver_paused"):
        for language in (0, 1):
            text = words.say(lambda vi, en: (vi, en)[language], words.NOTICE, key, name="Shop", error="", action="crm", count=5)
            assert "()" not in text and " \n" not in text and "  " not in text and text == text.strip()


@case("W47")
@lab
async def the_old_error_stays(folder):
    async with Lab(folder) as l:
        for code in (500, 401, 400):
            for outcome in ("done", "failed"):
                answers(l, crm=code)
                h, t = await l.hook(actions=[http()])
                before = await l.run(h, t)
                assert before["error"] and (await resolve(l, before, outcome, "xem rồi"))["error"] == before["error"]


@case("W48")
@lab
async def running_again_counts_from_one(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, crm=503)
        h, t = await l.hook(actions=[http(retry_safety="idempotent", approve=True)], retry={"max_attempts": 2})
        e = await l.run(h, t)
        await l.post("/webhooks/events/approve", id=e["id"], action="crm", decision="approve")
        await l.hub.wait_idle(5)
        l.now += 1000
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert e["status"] == "unknown" and [a["n"] for a in e["attempts"]] == [1, 1, 2] and e["tries"] == 2
        await l.post("/webhooks/events/retry", id=e["id"])
        await l.hub.wait_idle(5)
        l.now += 1000
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert [a["n"] for a in e["attempts"]] == [1, 1, 2, 1, 2] and e["tries"] == 2
        answers(l, crm=401)
        h, t = await l.hook(actions=[http()])
        e = await l.run(h, t)
        await l.post("/webhooks/events/retry_blocked", hook=h)
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert [a["n"] for a in e["attempts"]] == [1, 1] and e["tries"] == 1


@case("W49")
@lab
async def an_optional_field_may_be_absent(folder):
    fields = {"id": {"type": "number", "required": True}, "note": {"type": "string", "required": False}, "o.sku": {"type": "string", "required": False}}
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"schema": {"fields": fields}})

        def rows(e):
            return {r["path"].removeprefix("$."): (r["pass"], r["why"]) for r in e["trace"]["schema"]}
        e = await l.run(h, t, {"id": 1})
        assert e["status"] == "done" and rows(e) == {"id": (True, "ok"), "note": (True, "absent"), "o.sku": (True, "absent")}
        e = await l.run(h, t, {"id": 1, "note": "a", "o": {"sku": "b"}})
        assert set(rows(e).values()) == {(True, "ok")}
        e = await l.run(h, t, {"note": 5})
        assert e["status"] == "invalid" and rows(e)["id"] == (False, "missing") and rows(e)["note"] == (False, "expected string, got integer")


@case("W50")
@lab
async def the_list_sorts_actions_by_name(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http("z"), http("b"), http("a")])
        e = await l.run(h, t)
        assert [d["action_id"] for d in (await l.get("/webhooks/events", hook=h))["items"][0]["deliveries"]] == ["a", "b", "z"]
        assert [b["action_id"] for b in e["branches"]] == ["z", "b", "a"]


@case("W51")
@lab
async def the_csv_is_for_reading(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, s5=500)
        h, t = await l.hook(actions=[http(), http("s5")])
        await l.run(h, t)
        await l.post("/webhooks/pause", id=h, paused=True)
        l.now += 50
        await l.call(h, t)
        text = (await l.http.get("/webhooks/events/export", params={"format": "csv"})).text
        ran, new = csv.DictReader(io.StringIO(text))
        assert ran["branches"] == "crm=succeeded; s5=unknown" and float(ran["finished_at"]) == T0
        assert new["branches"] == new["finished_at"] == ""
        first = json.loads((await l.http.get("/webhooks/events/export")).text.splitlines()[0])
        assert [b["action_id"] for b in first["branches"]] == ["crm", "s5"] and first["finished_at"] == T0


@case("W52")
@lab
async def a_second_delivery_is_called_duplicate(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        e = await l.run(h, t, key="k1")
        await l.call(h, t, key="k1", status=200)
        assert steps(await l.event(e["id"]), "duplicate_delivery") == ["duplicate"]


@case("W53")
@lab
async def done_closes_only_what_is_open(folder):
    async with Lab(folder) as l:
        l.hub.attach(transport=httpx.MockTransport(lambda r: httpx.Response({"bad": 400, "lost": 500, "shut": 401, "later": 202}.get(
            r.headers["host"].split(".")[0], 200))))
        h, t = await l.hook(actions=[http(), http("bad"), http("lost"), http("shut"), http("later"), http("ap", approve=True),
                                     http("next", depends_on=["lost"]), http("never", depends_on=["bad"])])
        before = await l.run(h, t)
        assert states(before)["next"] == "pending" and before["status"] == "unknown"
        e = await resolve(l, before, "done", "đã xem")
        assert states(e) == {**dict.fromkeys(states(e), "completed"), "bad": "failed", "never": "cancelled", "ap": "cancelled", "shut": "completed"}
        assert (e["status"], e["state"]) == ("failed", "partial_failed") and e["tries"] == before["tries"]
        old = {b["action_id"]: b["detail"] for b in before["branches"]}
        new = {b["action_id"]: b["detail"] for b in e["branches"]}
        assert all(new[a] == old[a] for a in ("crm", "bad", "never")) and new["lost"] == words.detail("closed", note="đã xem")
        # Closing it once more, now as a failed event, finishes it.
        assert (await resolve(l, e, "done", "bỏ"))["status"] == "done"
        h, t = await l.hook(actions=[http(), http("lost"), http("ap", approve=True)])
        e = await resolve(l, await l.run(h, t), "done")
        assert (e["status"], set(states(e).values())) == ("done", {"completed", "cancelled"}) and states(e)["ap"] == "cancelled"


@case("W54")
@lab
async def saving_runs_what_was_blocked(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()])
        for change in ({"name": "Shop"}, {"enabled": True}, {}):
            answers(l, crm=401)
            e = await l.run(h, t)
            assert e["status"] == "blocked"
            answers(l)
            await l.post("/webhooks/update", id=h, **change)
            await l.hub.wait_idle(5)
            assert (await l.event(e["id"]))["status"] == "done", change
        answers(l, crm=401)
        e = await l.run(h, t)
        await l.post("/webhooks/update", 400, id=h, name="Shop", level="root")  # not saved
        await l.post("/webhooks/update", id=h, enabled=False)  # switching off starts nothing
        await l.hub.wait_idle(5)
        assert len((await l.event(e["id"]))["attempts"]) == 1


@case("W55")
@lab
async def closing_the_app_says_nothing(folder):
    said = []
    for wait in (0, 0.001, 0.01, 0.05):
        l = Lab(folder)
        l.hub.log = lambda *a: said.append(a[0] % a[1:])
        await l.hub.start()
        hooks = [await l.hook() for _ in range(6)]
        for h, t in hooks:
            await l.call(h, t)
        await asyncio.sleep(wait)
        l.hub.wake()
        await l.hub.stop()
        assert not [t for t in asyncio.all_tasks() if "Runner" in repr(t)]
        try:
            await l.hub.ready()
            raise AssertionError("a closed app must not open its store again")
        except StoreError:
            pass
        await l.http.aclose()
    # The threads may also go first, when the whole process ends.
    async with Lab(folder) as l:
        l.hub.log = lambda *a: said.append(a[0] % a[1:])
        await l.hub.wait_idle(5)
        for pool in l.hub._pools.values():
            pool.shutdown()
        l.hub.wake()
        await asyncio.sleep(0.1)
        assert l.hub.closing
    assert said == []


@case("W56")
@lab
async def a_skipped_action_is_not_a_failure(folder):
    async with Lab(folder) as l:
        answers(l, lost=500, bad=400)
        skipped = http("skip", when={"path": "$.vip", "op": "eq", "value": True})
        h, t = await l.hook(actions=[http(), skipped, http("lost")])
        e = await resolve(l, await l.run(h, t, {"vip": False}), "done", "xong")
        assert (e["status"], e["state"], e["result"]) == ("done", "done", "xong")
        assert states(e) == {"crm": "completed", "skip": "cancelled", "lost": "completed"}
        h, t = await l.hook(actions=[skipped, http("bad"), http("lost")])
        e = await resolve(l, await l.run(h, t, {"vip": False}), "done")
        assert e["status"] == "failed" and states(e) == {"skip": "cancelled", "bad": "failed", "lost": "completed"}


@case("W57")
@lab
async def a_plugin_is_told_who_signed(folder):
    seen, body = [], b'{"n":1}'
    call = {"call": lambda envelope, context: seen.append(envelope["verified"]["provider"]) or {"status": "completed"}}
    async with Lab(folder, plugin_handler=lambda *_: call) as l:
        plug = [{"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}]
        await l.run(*await l.hook(actions=plug))
        h, _ = await l.hook(actions=plug, verify={"provider": "github", "secret": "first-secret"})
        await l.run(h, "", body, x_hub_signature_256="sha256=" + sign("first-secret", body), x_github_delivery="d1")
        assert seen == ["none", "github"]


@case("W58")
@lab
async def what_came_in_is_counted_from_events(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(rules=RULES, limits={"burst": 4})
        for body in ({"go": True, "id": 1}, {"go": False, "id": 2}, {"go": True, "id": 1}):
            await l.run(h, t, body)
        with l.hub.store.tx() as con:  # as the version before wrote it
            con.execute("UPDATE receipts SET result='accepted'")
        e = await l.run(h, t, "{", key="k1")
        assert (await l.call(h, t, status=429))["code"] == "burst"  # three old rows and a new one
        l.now += 11
        await l.call(h, t, "{", key="k1", status=200)
        with l.hub.store.tx() as con:
            con.execute("UPDATE receipts SET result='accepted' WHERE result='received'")
            con.execute("INSERT INTO events(id,hook_id,received_at,status) VALUES('ev_old',?,?,'done')", (h, T0 - 86400))
        for hook, want in ((h, 4), ("", 4), ("wh_other", 0)):
            got = (await l.get("/webhooks/health", hook=hook))["health"]
            assert got["received"] == want and got["duplicate_deliveries"] == (1 if want else 0)
        e = await l.event(e["id"])
        assert len(steps(e, "received")) == 1 and steps(e, "duplicate_delivery") == ["duplicate"]


@case("W59")
@lab
async def the_time_an_event_took(folder):
    async with Lab(folder, with_runner=False, now=T0) as l:
        h, _ = await l.hook()

        async def median():
            return (await l.get("/webhooks/health", hook=h))["health"]["processing_p50_s"]

        def put(name, status, came, ended, ran=0):
            with l.hub.store.tx() as con:
                con.execute("DELETE FROM events")
                con.execute("INSERT INTO events(id,hook_id,received_at,status,finished_at) VALUES(?,?,?,?,?)", (name, h, came, status, ended))
                if ran:
                    con.execute("INSERT INTO attempts(event_id,n,fence,ended_at) VALUES(?,1,1,?)", (name, ran))
        for status in "done silent failed dead waiting unknown blocked cancelled".split():
            put("ev_" + status, status, T0 - 90000, T0 - 86399)
            assert await median() == 3601, status  # came earlier, ended within the day
            put("ev_" + status, status, T0 - 90000, T0 - 86400)
            assert await median() is None, status
        for status in ("waiting", "unknown", "blocked"):  # still open here: its last run counts
            put("ev_open_" + status, status, T0 - 100, 0, T0 - 60)
            assert await median() == 40, status
        for status in ("filtered", "invalid", "duplicate"):
            put("ev_" + status, status, T0 - 100, T0 - 60)
            assert await median() is None, status


@case("W60")
@lab
async def a_preview_says_only_what_is_there(folder):
    rules = {**RULES, "schema": {"fields": {"id": {"type": "number", "required": True}}}, "mapping": {**RULES["mapping"], "none": "$.none"},
             "filter": {"all": [RULES["filter"], {"path": "$.id", "op": "exists"}]}}
    async with Lab(folder) as l:
        tool = {"id": "t", "kind": "tool", "tool": "send_note", "args": {"to": "{{payload.id}}"}, "approve": False}
        h, t = await l.hook(actions=[http(), tool], rules=rules)

        async def preview(body):
            return await l.post("/webhooks/test", id=h, payload=body)
        out = await preview('{"go":true,"id":1}')
        rows = {d["action"]: d for d in out["deliveries"]}
        assert out["would_run"] and "args" not in rows["crm"] and rows["t"]["args"] == {"to": 1}
        first, second = out["trace"]["filter"]
        assert first["value"] is True and first["actual"] is True and "value" not in second and second["actual"] == 1
        assert set(out["trace"]["schema"][0]) == {"path", "pass", "why"}
        assert {m["field"]: (m["source"], m["type"]) for m in out["trace"]["mapping"]} == {"id": ("ok", "integer"), "none": ("missing", "null")}
        e = await l.run(h, t, {"go": True, "id": 1})
        assert {m["field"]: m["type"] for m in e["trace"]["mapping"]} == {"id": "integer", "none": "null"}
        for body, state in (('{"go":false,"id":2}', "ignored"), ('{"go":true}', "quarantined"), ('{"go":true,"id":1}', "ignored")):
            out = await preview(body)
            assert "deliveries" not in out and out["state"] == state and out["would_run"] is False, body


if __name__ == "__main__":
    run()
