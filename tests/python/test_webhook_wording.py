"""What the owner reads after a run, and what goes to the AI and to receivers."""
import asyncio
import json
import re
from datetime import datetime, timezone

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, lab
import webhook_words as words
from webhook_notices import REMIND_S
from webhook_journal import get_event, list_events
from webhook_queue import sum_up
from webhook_store import CLIP, LINE, MAX_ERROR, Store, insert
from webhook_template import build_prompt

T0 = datetime(2026, 3, 2, 3, 0, tzinfo=timezone.utc).timestamp()
NEEDS_ID = {"schema": {"id": {"type": "number", "required": True}}}


def http(action_id="crm", **more):
    return {"id": action_id, "kind": "http", "url": f"https://{action_id}.vn/x", **more}


def plugin(answer, **handler):
    return {"plugin_handler": lambda brain, name, which: {**handler, "call": lambda envelope, ctx: answer(envelope)}}


PLUG = {"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}


def states(event):
    return {b["action_id"]: b["state"] for b in event["branches"]}


async def until(l, when):
    l.now = when
    l.hub.wake()
    await asyncio.sleep(0.15)
    await l.hub.wait_idle(5)


def notice(key, **slots):
    return words.NOTICE[key][1].format(**slots)


@case("W1")
@lab
async def a_result_is_told_as_it_is(folder):
    async with Lab(folder) as l:
        l.ai_answer = ("Đã xong việc", "")
        h, t = await l.hook()
        await l.run(h, t)
        assert l.sent[0]["text"] == l.sent[0]["web"] == "Đã xong việc"


@case("W2")
@lab
async def every_card_carries_the_webhook(folder):
    async with Lab(folder, now=T0, owner_zone=timezone.utc) as l:
        made = [await l.hook(), await l.hook(actions=[http(approve=True)]), await l.hook(rules=NEEDS_ID), await l.hook(notify="daily_digest")]
        for h, t in made:
            await l.run(h, t, {"x": 1})
        await until(l, T0 + 86400 + 6 * 3600)
        bad, tb = await l.hook(notify="errors_only")
        l.ai_answer = ("", "engine broke")
        await l.run(bad, tb)
        l.ai_answer = ("ok", "")
        await l.run(bad, tb)
        assert {s["viec"]["id"] for s in l.sent} == {h for h, _ in made} | {bad}
        assert {k for (k,) in map(tuple, l.sql("SELECT DISTINCT kind FROM notifications"))} >= {"event", "approval", "digest", "recovered"}


async def trouble(l, h, t, *errors):
    """Run once per error ('' is a good run) and return what was said."""
    count = len(l.sent)
    for error in errors:
        l.ai_answer = ("", error) if error else ("fine", "")
        await l.run(h, t)
    return [s["text"] for s in l.sent[count:]]


@case("W3")
@lab
async def the_same_failure_is_repeated_after_hours(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(notify="errors_only")
        first = await trouble(l, h, t, "one", "two", "one", "two", "one")
        assert len(first) == 2 and "one" in first[0] and "two" in first[1]
        l.now += REMIND_S - 1
        assert not await trouble(l, h, t, "one")
        l.now += 1
        again = await trouble(l, h, t, "one", "one")
        assert len(again) == 1 and again[0].endswith(notice("more_failures", count=3))
        assert await trouble(l, h, t, "") == [notice("back_to_normal", name="Shop", count=8)]
        assert len(await trouble(l, h, t, "one")) == 1  # forgotten: said again at once
        assert await trouble(l, h, t, "", "") == [notice("back_to_normal", name="Shop", count=1)]
        for status, answer in (("failed", httpx.Response(400)), ("unknown", httpx.Response(500)), ("blocked", httpx.Response(401))):
            l.replies = [answer] * 3
            h, t = await l.hook(notify="errors_only", actions=[http(status)])
            count = len(l.sent)
            assert {(await l.run(h, t))["status"] for _ in range(3)} == {status} and len(l.sent) == count + 1
        h, t = await l.hook(notify="errors_only", actions=[http(approve=True)])
        count = len(l.sent)
        await l.run(h, t)
        await l.run(h, t)
        assert len(l.sent) == count + 2  # each one needs its own answer
        # what the version before remembered is understood, not thrown away
        h, t = await l.hook(notify="errors_only")
        with l.hub.store.tx() as con:
            con.execute("INSERT INTO meta(k,v) VALUES(?,?)", ("inc:" + h, json.dumps({"count": 4, "same": "failed:one", "missed": 3})))
        assert not await trouble(l, h, t, "one")
        assert await trouble(l, h, t, "") == [notice("back_to_normal", name="Shop", count=5)]


@case("W4")
@lab
async def quarantine_has_its_own_memory(folder):
    async with Lab(folder, now=T0) as l:
        for notify in ("all", "errors_only"):
            h, t = await l.hook(notify=notify, rules=NEEDS_ID)

            async def said(*bodies):
                count = len(l.sent)
                for body in bodies:
                    await l.run(h, t, body)
                return [s["text"] for s in l.sent[count:] if s["viec"]["status"] == "invalid"]
            bad, good = {"x": 1}, {"id": 1}
            assert len(await said(bad, bad, good, bad)) == 1
            l.now += REMIND_S
            again = await said(bad, bad)
            assert len(again) == 1 and again[0].endswith(notice("more_failures", count=2))


@case("W5")
@lab
async def the_summary_counts_trouble_and_waiting_apart(folder):
    async with Lab(folder, now=T0, owner_zone=timezone.utc) as l:
        await until(l, T0 + 6 * 3600)
        l.replies = [httpx.Response(500), httpx.Response(401), httpx.Response(400)]
        h, t = await l.hook(notify="daily_digest", actions=[http(approve=True)])
        assert (await l.run(h, t))["status"] == "waiting"
        # Changed before anything is blocked: saving new settings makes blocked events run again.
        await l.post("/webhooks/update", id=h, actions=[http()])
        for want in ("unknown", "blocked", "failed", "done"):
            assert (await l.run(h, t))["status"] == want
        await until(l, T0 + 30 * 3600)
        assert l.sent[-1]["text"] == notice("digest", name="Shop", span=words.NOTICE["span_day"][1], done=1, bad=3, partial=0, needs=1, ignored=0)


@case("W6")
@lab
async def no_notify_cell_means_all(folder):
    async with Lab(folder) as l:
        ai, ta = await l.hook()
        plain, tp = await l.hook(actions=[http()])
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET config=json_remove(config,'$.notify')")
        await l.run(ai, ta)
        await l.run(plain, tp)
        assert len(l.sent) == 2 and {h["notify"] for h in (await l.get("/webhooks"))["hooks"]} == {"all"}


@case("W7")
@lab
async def the_request_to_the_ai(folder):
    at = datetime(2026, 12, 27, 9, 0).replace(tzinfo=timezone.utc).timestamp()
    text = build_prompt("Báo tôi", hook_name="Đơn", received_at=at, zone=timezone.utc, event_id="ev_1", delivery_id="dlv_1", fields={"ma": "A1"}, doc={"a": 1}, kind="json")
    parts = text.split("\n\n")
    assert parts[0] == 'SỰ KIỆN WEBHOOK "Đơn" vừa tới lúc 2026-12-27 09:00. Mã sự kiện ev_1, mã giao dlv_1.'
    assert parts[1] == words.PROMPT["prompt_job"] + "\nBáo tôi" and words.PROMPT["prompt_intro"] not in text
    assert [p.split("\n")[0] for p in parts[2:]] == [words.PROMPT[k] for k in ("prompt_fields", "prompt_data", "prompt_unattended")]
    async with Lab(folder) as l:
        h, t = await l.hook()
        await l.run(h, t)
        assert l.ai[0][1].startswith('SỰ KIỆN WEBHOOK "Shop"') and words.PROMPT["prompt_intro"] not in l.ai[0][1]


def prompt_block(text, key):
    return text.split(words.PROMPT[key] + "\n<<<\n")[1].split("\n>>>")[0]


@case("W8")
@lab
async def fields_for_the_ai_are_lines(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"mapping": {"ma": "$.id", "tien": "$.total", "hang": "$.items", "thieu": "$.none"}})
        await l.run(h, t, '{"id":"A1","total":10.50,"items":[{"n":1}]}')
        assert prompt_block(l.ai[0][1], "prompt_fields") == 'ma: A1\ntien: 10.5\nhang: [{"n": 1}]\nthieu: '


@case("W9")
@lab
async def data_for_the_ai_is_spaced(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        await l.run(h, t, '{"a":1,"b":[1,2],"total":12345678901234567890.25}')
        data = l.ai[0][1].split(words.PROMPT["prompt_data"])[1].split("<<<\n")[1].split("\n>>>")[0]
        assert data == '{"a": 1, "b": [1, 2], "total": 12345678901234567890.25}'


@case("W10")
@lab
async def one_action_speaks_for_the_event(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        l.ai_answer = ("Đã gọi khách", "")
        e = await l.run(h, t)
        assert (e["result"], e["error"]) == ("Đã gọi khách", "")
        l.ai_answer = ("", "engine broke")
        e = await l.run(h, t)
        assert (e["result"], e["error"]) == ("", "engine broke")
        h, t = await l.hook(target="tool", tool="add_row", tool_args={})
        l.tool_answer = "Đã ghi dòng 7"
        assert (await l.run(h, t))["result"] == "Đã ghi dòng 7"
        l.tool_answer = "ERROR: sheet is gone"
        e = await l.run(h, t)
        assert e["error"] == e["branches"][0]["detail"] and "sheet is gone" in e["error"] and not e["error"].startswith("main")


@case("W11")
@lab
async def several_actions_get_a_line_each(folder):
    async with Lab(folder) as l:
        answers = {"s5.vn": httpx.Response(500, text="x" * 900), "s4.vn": httpx.Response(404)}
        l.hub.attach(transport=httpx.MockTransport(lambda r: answers.get(r.headers["host"], httpx.Response(200))))
        l.ai_answer = ("Khách đã được gọi", "")
        ai = {"id": "bot", "kind": "ai"}
        h, t = await l.hook(actions=[http(), http("s5"), http("s4"), http("ap", approve=True), ai])
        e = await l.run(h, t)
        errors, results = e["error"].split("\n"), e["result"].split("\n")
        assert errors[0].startswith("s5: unknown (HTTP 500: ") and errors[1].startswith("s4: dead (HTTP 404") and len(errors) == 2
        assert results[:2] == ["crm: succeeded (HTTP 200)", "ap: waiting_approval (waiting for your approval)"]
        assert results[2].startswith("bot: succeeded") and results[3:] == ["Khách đã được gọi"]
        l.ai_answer = ("[SILENT]", "")
        e = await l.run(h, t)
        assert "SILENT" not in e["result"] and "bot: " in e["result"]
        long = {"status": "failed", "action_id": "a", "kind": "http", "detail": "y" * 900, "result": "", "receipt": ""}
        from webhook_queue import sum_up
        assert len(sum_up([long, dict(long, action_id="b")])[1].split("\n")[0]) == len("a: dead ()") + CLIP


@case("W12")
@lab
async def partial_failed_only_when_it_is_over(folder):
    async with Lab(folder) as l:
        for code, status, state in ((400, "failed", "partial_failed"), (500, "unknown", "waiting"), (401, "blocked", "waiting")):
            l.hub.attach(transport=httpx.MockTransport(lambda r, code=code: httpx.Response(code if r.headers["host"] == "bad.vn" else 200)))
            h, t = await l.hook(actions=[http(), http("bad")])
            e = await l.run(h, t)
            assert (e["status"], e["state"]) == (status, state)
            row = next(i for i in (await l.get("/webhooks/events", hook=h))["items"])
            assert row["state"] == state
        h, t = await l.hook(actions=[http(), http("ap", approve=True)])
        assert (await l.run(h, t))["state"] == "waiting"


@case("W13")
@lab
async def a_workflow_that_asks_waits_for_the_owner(folder):
    from webhook_store import DELIVERY_STATES
    async with Lab(folder) as l:
        l.hub.attach(run_workflow=lambda *_: ("Gửi luôn chứ?", "", True))
        h, t = await l.hook(target="workflow", workflow="don-moi")
        e = await l.run(h, t)
        assert states(e) == {"main": "waiting_approval"} and (e["status"], e["result"]) == ("waiting", "Gửi luôn chứ?")
        l.replies = [httpx.Response(202)]
        h, t = await l.hook(actions=[http("w")])
        assert states(await l.run(h, t)) == {"w": "waiting_result"}
        assert DELIVERY_STATES["waiting"] == DELIVERY_STATES["approval"] == "waiting_approval" and DELIVERY_STATES["accepted"] == "waiting_result"
        l.hub.attach(plugin_handler=lambda *_: {"call": lambda e, c: {"status": "waiting_approval"}})
        h, t = await l.hook(actions=[PLUG])
        assert states(await l.run(h, t)) == {"p": "waiting_approval"}


@case("W14")
@lab
async def approval_says_what_it_waits_for(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(approve=True)])
        e = await l.run(h, t)
        assert e["branches"][0]["detail"] == words.DETAIL["needs_approval"] == "waiting for your approval"


@case("W15")
@lab
async def unreachable_addresses_are_failures(folder):
    def nowhere(host, port):
        raise OSError("no such name")
    async with Lab(folder, now=T0) as l:
        for ip in ("10.0.0.5", "169.254.169.254"):
            l.hub.attach(resolve=lambda host, port, ip=ip: [ip])
            h, t = await l.hook(actions=[http()])
            e = await l.run(h, t)
            assert e["branches"][0]["status"] == e["status"] == "failed" and e["error"] and not l.requests
            assert l.sent[-1]["text"].startswith(notice("could_not_run", name="Shop", error="")) and l.sent[-1]["viec"]["status"] == "failed"
        l.hub.attach(resolve=nowhere)
        h, t = await l.hook(actions=[http()], retry={"max_attempts": 2, "delays_s": [10]})
        e = await l.run(h, t)
        assert e["status"] == "queued"
        l.now += 60
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert e["branches"][0]["status"] == "failed" and e["status"] in ("failed", "dead")
        assert l.sent[-1]["text"].startswith(notice("could_not_run", name="Shop", error=""))


@case("W16")
@lab
async def events_that_never_ran_show_their_reason(folder):
    rules = {"filter": {"path": "$.go", "op": "eq", "value": True}, "mapping": {"id": "$.id"}, "dedup": {"fields": ["id"], "missing": "quarantine"}}
    async with Lab(folder) as l:
        h, t = await l.hook(rules=rules)
        first = await l.run(h, t, {"go": True, "id": 1})
        want = {"filtered": "type_mismatch", "duplicate": "duplicate_of:" + first["id"], "invalid": "invalid_json"}
        for body in ({"go": False, "id": 2}, {"go": True, "id": 1}, "{"):
            e = await l.run(h, t, body)
            assert e["error"] and e["error"] == ", ".join(e["reasons"]) and e["tries"] == 0 and e["attempts"] == []
            if e["status"] != "filtered":
                assert e["error"] == want[e["status"]]
            listed = (await l.get("/webhooks/events", q=e["id"]))["items"][0]
            assert listed["error"] == e["error"] and listed["tries"] == 0
            want.pop(e["status"])
        assert not want
        lines = (await l.http.get("/webhooks/events/export")).text.splitlines()
        assert [json.loads(x)["error"] for x in lines][2:] == ["duplicate_of:" + first["id"], "invalid_json"]


@case("W17")
@lab
async def the_missing_field_is_named(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"schema": {"id": {"type": "number", "required": True}, "name": {"type": "string"}}})
        e = await l.run(h, t, {"name": "x"})
        row = next(r for r in e["trace"]["schema"] if "id" in r["path"])
        assert e["status"] == "invalid" and row["pass"] is False and row["why"] == "missing"
        assert next(r for r in e["trace"]["schema"] if "name" in r["path"])["pass"] is True


@case("W18")
@lab
async def each_run_tells_how_it_ended(folder):
    async with Lab(folder, now=T0) as l:
        l.replies = [httpx.Response(503), httpx.Response(200)]
        h, t = await l.hook(actions=[http(retry_safety="idempotent")])
        e = await l.run(h, t)
        assert [a["outcome"] for a in e["attempts"]] == ["queued"] and "HTTP 503" in e["attempts"][0]["error"]
        l.now += 100
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert [(a["outcome"], bool(a["error"])) for a in e["attempts"]] == [("queued", True), ("done", False)]
        h, t = await l.hook(actions=[http(approve=True)])
        assert [(a["outcome"], a["error"]) for a in (await l.run(h, t))["attempts"]] == [("waiting", "")]
        l.ai_answer = ("", "engine broke")
        h, t = await l.hook()
        assert [(a["outcome"], a["error"]) for a in (await l.run(h, t))["attempts"]] == [("failed", "engine broke")]


@case("W19")
@lab
async def what_counts_as_a_try(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http(approve=True)])
        e = await l.run(h, t)
        before = e["tries"]
        await l.post("/webhooks/events/approve", id=e["id"], action="crm", decision="approve")
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert e["status"] == "done" and e["tries"] == before == 1 and e["branches"][0]["tries"] == 1
        l.replies = [httpx.Response(500)]
        h, t = await l.hook(actions=[http()])
        e = await l.run(h, t)
        await l.post("/webhooks/events/retry", id=e["id"])
        await l.hub.wait_idle(5)
        e = await l.event(e["id"])
        assert e["branches"][0]["tries"] == 1 and [a["n"] for a in e["delivery_attempts"]] == [1, 1] and e["tries"] == 1
        h, t = await l.hook(target="tool", tool="add_row", tool_args={"x": "{{payload.x}}"})
        e = await l.run(h, t, {"y": 1})
        assert e["status"] == "failed" and e["branches"][0]["tries"] == 0 and e["delivery_attempts"] == [] and not l.calls


@case("W20")
@lab
async def receipts_keep_their_shape(folder):
    async with Lab(folder, **plugin(lambda e: {"status": "completed", "ref": "R1"})) as l:
        l.replies = [httpx.Response(200, text="Lưu số 0901234567 " + "z" * 5000)]
        e = await l.run(*await l.hook(actions=[http()]))
        body = json.loads(l.sql("SELECT receipt FROM deliveries")[0][0])
        assert set(body) == {"status", "body"} and body["status"] == 200 and len(body["body"]) == 600
        assert e["branches"][0]["receipt"]["body"].startswith("Lưu số •••••••567 ")
        for answer in ("Đã ghi", "ERROR: no room"):
            l.tool_answer = answer
            e = await l.run(*await l.hook(target="tool", tool="add_row", tool_args={}))
            assert e["branches"][0]["receipt"] == {"result": answer}
        assert (await l.run(*await l.hook(actions=[PLUG])))["branches"][0]["receipt"] == {"ref": "R1", "result": "completed"}


@case("W21")
@lab
async def a_plugin_speaks_for_itself(folder):
    said = {"status": "completed", "detail": "Đã lưu đơn A1"}
    async with Lab(folder, **plugin(lambda e: said)) as l:
        h, t = await l.hook(actions=[PLUG])
        assert (await l.run(h, t))["branches"][0]["detail"] == "Đã lưu đơn A1"
        said = {"status": "permanent_error", "detail": "Hết {chỗ}"}
        assert (await l.run(h, t))["branches"][0]["detail"] == "Hết {chỗ}"
        said = {"status": "completed"}
        assert (await l.run(h, t))["branches"][0]["detail"] == words.DETAIL["plugin_done"]


@case("W22")
@lab
async def the_tool_is_named(folder):
    assert "{tool}" in words.DETAIL["tool_ok"]
    async with Lab(folder) as l:
        e = await l.run(*await l.hook(target="tool", tool="add_row", tool_args={}))
        assert e["branches"][0]["detail"] == words.DETAIL["tool_ok"].format(tool="add_row")


@case("W23")
@lab
async def no_body_means_fields(folder):
    async with Lab(folder) as l:
        script = {"id": "gs", "kind": "apps_script", "url": "https://script.google.com/macros/s/AKfycbx_-1/exec"}
        h, t = await l.hook(actions=[http(), script], rules={"mapping": {"ma": "$.id"}})
        assert [a["body"] for a in (await l.get("/webhooks"))["hooks"][0]["actions"]] == ["fields", "fields"]
        await l.run(h, t, {"id": "A1", "secret": 1})
        with l.hub.store.tx() as con:  # saved by the version before, without the cell
            for table in ("hooks", "hook_revisions"):
                con.execute(f"UPDATE {table} SET config=json_remove(config,'$.actions[0].body','$.actions[1].body')")
        await l.run(h, t, {"id": "A2", "secret": 1})
        bodies = [json.loads(r.content) for r in l.requests]
        assert len(bodies) == 4 and all(set(b) == {"ma", "_naota"} or b.get("fields") for b in bodies) and "secret" not in str(bodies)


@case("W24")
@lab
async def declared_fields_are_always_there(folder):
    rules = {"mapping": {"order_id": "$.id", "thieu": "$.none"}}
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], rules=rules)
        e = await l.run(h, t, {"id": "A1"})
        assert e["fields"] == {"order_id": "A1", "thieu": None}
        sent = json.loads(l.requests[0].content)
        assert sent["fields"] == {"order_id": "A1", "thieu": None} if "fields" in sent else sent["thieu"] is None
        rows = {m["field"]: m for m in e["trace"]["mapping"]}
        assert rows["thieu"]["source"] == "missing" and rows["order_id"]["source"] == "ok" and set(rows["order_id"]) == {"field", "source", "type"}
        tried = await l.post("/webhooks/simulate", id=h, payload='{"id":"A1"}')
        assert re.search(r'"thieu": ?null', json.dumps(tried))
        rows = {m["field"]: m for m in tried["trace"]["mapping"]}
        assert (rows["order_id"]["value"], rows["thieu"]["value"], rows["thieu"]["source"]) == ("A1", None, "missing")
        h, t = await l.hook(target="tool", tool="add_row", tool_args={"x": "{{fields.thieu}}"}, rules=rules)
        assert (await l.run(h, t, {"id": "A1"}))["status"] == "failed" and not l.calls
        h, t = await l.hook(rules={**rules, "filter": {"path": "$.none", "op": "exists"}})
        assert (await l.run(h, t, {"id": "A1"}))["status"] == "filtered"


@case("W109")
def an_error_has_room_for_ten_actions_and_a_long_message():
    longest = max(len(text) for text in words.DETAIL.values()) + len(words.DETAIL["gave_up"].format(detail="", tries=10))
    assert CLIP >= longest and MAX_ERROR >= 10 * (LINE + CLIP) + 600 and MAX_ERROR >= 2000
    rows = [{"action_id": "a" * 31 + str(n), "kind": "http", "status": "failed", "detail": "x" * 600, "result": "", "receipt": "{}", "tries": 1}
            for n in range(10)]
    error = sum_up(rows)[1]
    assert len(error) + 600 <= MAX_ERROR and [line.split(":")[0] for line in error.split("\n")] == [r["action_id"] for r in rows]


@case("W109")
def an_old_long_error_is_still_shown_whole(folder):
    store = Store(str(folder), lambda: 1000.0)
    store.open()
    with store.tx() as con:
        insert(con, "events", {"id": "ev_old", "hook_id": "h", "status": "failed", "error": "é" * 2000})
    assert get_event(store, "ev_old")["error"] == "é" * 2000 == list_events(store)["items"][0]["error"]
    store.close()


if __name__ == "__main__":
    run()
