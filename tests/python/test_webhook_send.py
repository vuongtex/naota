"""Doing the work: targets, actions, outgoing calls, plugins, tools, addresses."""
import asyncio
import json
import os
import threading
import time

import httpx

from webhook_testkit import case, raises, run
from webhook_lab import Lab, lab, raw_db
import webhook_net as net
import webhook_words as words
from webhook_actions import merge, normalize_actions, uses_ai
from webhook_queue import delivery_id
from webhook_rules import RuleError

URL = "https://a.vn/x"


def http(**more):
    return {"id": "crm", "kind": "http", "url": URL, **more}


async def sent(l, action, body=None, reply=None, **hook):
    """Run one event through one action; returns the delivery."""
    l.replies = [reply] if reply is not None else []
    h, t = await l.hook(actions=[action], **hook)
    event = await l.run(h, t, body)
    l.last = event
    return next(b for b in event["branches"] if b["action_id"] == action["id"])


@case("C1 C2 C3")
@lab
async def targets(folder):
    flows = []

    def flow(brain, name, text, level):
        flows.append((brain, name, text, level))
        return "flow done", "", False
    async with Lab(folder, run_workflow=flow) as l:
        h, t = await l.hook(target="workflow", workflow="send-mail", text="ghi chú", brain="Shop", level="auto")
        e = await l.run(h, t)
        assert e["branches"][0]["action_id"] == "main" and e["branches"][0]["kind"] == "ai" and e["result"] == "flow done"
        assert flows[0][:2] == ("Shop", "send-mail") and "ghi chú" in flows[0][2] and flows[0][3] == "auto"
        h, t = await l.hook(target="tool", tool="add_row", tool_args={"n": "{{payload.id}}"}, text="", level="suggest")
        e = await l.run(h, t, {"id": 7})
        b = e["branches"][0]
        assert (b["action_id"], b["kind"], b["status"]) == ("main", "tool", "completed")  # no approval needed
        assert l.calls == [("", "suggest", "add_row", {"n": 7})] or l.calls == [("", "suggest", "add_row", {"n": "7"})]
        assert l.sql("SELECT COUNT(*) FROM ai_runs")[0][0] == 1 and not l.ai
        low, t = await l.hook(actions=[http()], level="auto")
        e = await l.run(low, t)
        assert e["branches"][0]["status"] == "blocked" and not l.requests


@case("C4 C40")
@lab
async def actions_are_independent_unless_linked(folder):
    async with Lab(folder) as l:
        order = []

        def answer(request):
            order.append(request.url.path)
            return httpx.Response(400 if request.url.path == "/bad" else 202 if request.url.path == "/slow" else 200)
        l.replies = [answer] * 9
        h, t = await l.hook(actions=[
            http(id="bad", url="https://a.vn/bad"), http(id="ok", url="https://a.vn/ok"), http(id="after-bad", depends_on=["bad"]),
            http(id="slow", url="https://a.vn/slow"), http(id="after-slow", depends_on=["slow"]),
            http(id="after-slow2", url="https://a.vn/2", depends_on=[{"id": "slow", "on": "accepted"}]),
            http(id="after-ok", url="https://a.vn/3", depends_on=["ok"])])
        e = await l.run(h, t)
        got = {b["action_id"]: b["status"] for b in e["branches"]}
        assert got == {"bad": "failed", "ok": "completed", "after-bad": "cancelled", "slow": "accepted", "after-slow": "pending",
                       "after-slow2": "completed", "after-ok": "completed"}
        assert next(b["detail"] for b in e["branches"] if b["action_id"] == "after-bad") == words.DETAIL["needs"]
        assert order.index("/3") > order.index("/ok") and e["status"] == "waiting"


@case("C5")
@lab
async def silent(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        for text in ("[SILENT] ok", "ok\n[SILENT]"):
            l.ai_answer = (text, "")
            assert (await l.run(h, t))["status"] == "silent"
        assert not l.sent
        l.ai_answer = ("a [SILENT] b", "")
        assert (await l.run(h, t))["status"] == "done" and len(l.sent) == 1


@case("C5 C2")
def the_action_list_is_checked():
    ok = normalize_actions([http(headers={"X-K": "v"}, retry_safety="idempotent", body="raw")])[0]
    assert ok == {"id": "crm", "kind": "http", "url": URL, "body": "raw", "headers": {"X-K": "v"}, "timeout_s": 15.0,
                  "retry_safety": "idempotent", "retry": "safe", "allow_private": False, "delivery_ref": "header"}
    assert normalize_actions([ok]) == [ok]
    script = "https://script.google.com/macros/s/AKfycb_x-1/exec"
    for raw in ({"id": "s", "kind": "apps_script", "url": script}, {"id": "s", "type": "http_forward", "url": script},
                {"id": "s", "type": "http_forward", "url": "https://script.google.com/macros/u/3/s/AKfycb_x-1/exec", "redirect_profile": "google_apps_script"}):
        row = normalize_actions([raw])[0]
        assert row["kind"] == "apps_script" and row["timeout_s"] == 30.0
    short = normalize_actions([http(), http(id="b", type="http_forward", kind=None, body_mode="fields", retry="safe", depends_on=["crm"])])[1]
    assert (short["kind"], short["body"], short["retry_safety"], short["depends_on"]) == (
        "http", "fields", "idempotent", [{"id": "crm", "on": "succeeded"}])
    tool = normalize_actions([{"id": "t", "kind": "tool", "tool": "x", "args": {}}])[0]
    assert tool["approve"] is True and normalize_actions([dict(tool, approve=False)])[0]["approve"] is False
    assert len(normalize_actions([http(id=f"a{i}") for i in range(10)])) == 10
    normalize_actions([{"id": "t", "kind": "tool", "tool": "x", "args": {f"k{i}": "v" for i in range(30)}}])
    normalize_actions([http(id="a" * 32, timeout_s=60), http(id="0", timeout_s=1)])
    for bad in ([http(id=f"a{i}") for i in range(11)], [{"id": "a", "kind": "ai"}, {"id": "b", "kind": "ai"}], [http(), http()],
                [http(id="a b")], [http(id="")], [http(id="a" * 33)], [http(kind="ftp")], [http(timeout_s=0.5)], [http(timeout_s=61)],
                [http(body="all")], [http(redirect_profile="other")], [http(depends_on=["nobody"])], [http(depends_on=["crm"])],
                [http(id="a", depends_on=["b"]), http(id="b", depends_on=["a"])], [http(retry="often")], [http(what=1)], [http(approve="yes")],
                [{"id": "t", "kind": "tool", "tool": "naota_run_tool"}], [{"id": "t", "kind": "tool", "tool": "naota_search_tools"}],
                [{"id": "t", "kind": "tool", "tool": "x", "args": {f"k{i}": 1 for i in range(31)}}],
                [{"id": "t", "kind": "tool", "tool": "x", "args": {"k": "v" * 8001}}], [{"id": "p", "kind": "plugin", "plugin": "x"}], "crm", [1]):
        raises(RuleError, normalize_actions, bad)


@case("C6 C7")
def addresses_and_headers_are_checked():
    def good(**more):
        return normalize_actions([http(**more)])
    good(url="http://192.168.1.2:8080/x", allow_private=True)
    good(headers={"Content-Type": "text/plain", "User-Agent": "me", "X-K": "v" * 2000})
    good(headers={f"X-{i}": "v" for i in range(10)})
    for more in ({"url": "http://a.vn"}, {"url": "http://a.vn", "allow_private": "true"}, {"url": "http://a.vn", "allow_private": 1},
                 {"url": "https://u:p@a.vn"}, {"url": "ftp://a.vn"}, {"url": "https://"}, {"url": "https://a.vn/a b"}, {"url": "https://a.vn:99999"}):
        raises(RuleError, good, **more)
    for name in ("host", "Content-Length", "cookie", "transfer-encoding", "connection", "Idempotency-Key", "x-naota-delivery", "X-Naota-Event-Id", "a b"):
        raises(RuleError, good, headers={name: "v"})
    for value in ("a\nb", " a", "a ", "v" * 2001, "đ", "", 5, {"$secret": "x"}):
        error = raises(RuleError, good, headers={"X-K": value})
        assert "v" * 10 not in str(error)
    raises(RuleError, good, headers={f"X-{i}": "v" for i in range(11)})


@case("C9 K8")
@lab
async def a_new_address_needs_the_key_again(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(headers={"X-Key": "secret-abc"})])
        shown = (await l.get("/webhooks"))["hooks"][0]["actions"]
        assert shown[0]["headers"] == {"X-Key": "••••"}
        await l.post("/webhooks/update", id=h, actions=shown)
        await l.run(h, t)
        assert l.requests[0].headers["x-key"] == "secret-abc"
        await l.post("/webhooks/update", 400, id=h, actions=[dict(shown[0], url="https://evil.vn/x")])
        await l.post("/webhooks/update", 400, id=h, actions=[dict(shown[0], headers={"X-Other": "••••"})])
        await l.post("/webhooks/update", id=h, actions=[dict(shown[0], url="https://b.vn/x", headers={"X-Key": "fresh"})])
        await l.post("/webhooks/update", id=h, actions=[])
        assert l.hub.vault.change().__enter__  # still usable
        raises(Exception, l.hub.vault.get, h + "/a/crm/X-Key")


@case("C10 C12 C14")
@lab
async def what_is_sent(folder):
    async with Lab(folder) as l:
        rules = {"mapping": {"code": "$.order_id"}}
        b = await sent(l, http(headers={"User-Agent": "Mine", "X-Key": "k1"}, body="fields"), {"order_id": "DH1"}, rules=rules)
        r, event = l.requests[-1], l.last
        assert r.headers["idempotency-key"] == r.headers["x-naota-delivery"] == b["delivery_id"] == delivery_id(event["id"], "crm")
        assert r.headers["x-naota-event-id"] == event["id"] and "x-naota-test" not in r.headers
        assert r.headers.get_list("user-agent") == ["Mine"] and r.headers["host"] == "a.vn" and "authorization" not in r.headers
        data = json.loads(r.content)
        assert data == {"code": "DH1", "_naota": {"delivery_id": b["delivery_id"], "event_id": event["id"], "hook_id": event["hook_id"],
                                                  "action_id": "crm", "received_at": event["received_at"]}}
        await sent(l, http(body="event"), '{"order_id":10.50}', rules=rules)
        data = l.requests[-1]
        assert data.headers["user-agent"] == "Naota-Webhook/1" and b'"payload": {"order_id": "10.50"}' in data.content
        assert set(json.loads(data.content)) == {"fields", "payload", "_naota"}
        h, t = await l.hook(actions=[http(body="raw")])
        await l.call(h, t, b"a=1&b=\xff", content_type="application/x-www-form-urlencoded")
        await l.hub.wait_idle(10)
        assert l.requests[-1].content == b"a=1&b=\xff" and l.requests[-1].headers["content-type"] == "application/x-www-form-urlencoded"
        await l.post("/webhooks/test", id=h, payload={"a": 1}, confirm=True)
        await l.hub.wait_idle(10)
        assert l.requests[-1].headers["x-naota-test"] == "1"


@case("C11")
def delivery_ids_are_a_contract():
    e = "ev_00112233445566ff"
    assert delivery_id(e, "crm") == "dlv_b1e7914f38d93b48d2fe58ea" and delivery_id(e, "crm", 2) == "dlv_d77763555e62fc7cac4cf26d"
    assert delivery_id(e, "main") == "dlv_0361735d825566150f9be713" and delivery_id(e, "main", 11) == "dlv_d81f93e9c848c430240392e9"


@case("C15 L3-13")
@lab
async def reading_http_answers(folder):
    async with Lab(folder) as l:
        for code, safe, want in ((200, 0, "completed"), (204, 0, "completed"), (202, 0, "accepted"), (401, 1, "blocked"), (403, 0, "blocked"),
                                 (404, 1, "failed"), (302, 1, "unknown"), (500, 0, "unknown"), (500, 1, "retry"), (429, 0, "retry")):
            action = http(url=f"https://r{code}{safe}.vn/", retry_safety="idempotent" if safe else "manual_on_ambiguous")
            b = await sent(l, action, reply=httpx.Response(code, headers={"location": "https://b.vn"}))
            assert b["status"] == want, (code, b)
            assert str(code) in b["detail"] or code in (202, 429)
            assert b["detail"]
        count = len(l.requests)
        for broken, safe, want in ((httpx.ReadTimeout("x"), 0, "unknown"), (httpx.ReadError("x"), 0, "unknown"), (httpx.ReadTimeout("x"), 1, "retry"),
                                   (httpx.ConnectError("x"), 0, "retry"), (httpx.ConnectTimeout("x"), 0, "retry")):
            count += 1
            b = await sent(l, http(url=f"https://e{count}.vn/", retry_safety="at_least_once" if safe else "manual_on_ambiguous"), reply=broken)
            assert b["status"] == want, (broken, b)
        l.hub.attach(resolve=lambda host, port: [])
        assert (await sent(l, http(url="https://nowhere.vn/")))["status"] == "retry"


@case("C15")
def retry_after_in_both_forms():
    assert net.retry_after("120", 0) == 120 and net.retry_after("9999999", 0) == 86400 and net.retry_after("soon", 0) is None
    assert net.retry_after("Thu, 01 Jan 1970 00:05:00 GMT", 100) == 200 and net.retry_after("", 0) is None


@case("C15 L3-12")
@lab
async def busy_receivers_are_asked_again_when_they_say(folder):
    async with Lab(folder, now=1.8e9) as l:
        b = await sent(l, http(), reply=httpx.Response(429, headers={"retry-after": "120"}))
        assert b["next_at"] == l.now + 120 and l.last["status"] == "queued" and l.last["state"] == "processing" and not l.sent
        l.now += 119
        await l.hub.wait_idle(5)
        assert len(l.requests) == 1
        l.now += 1
        await l.hub.wait_idle(5)
        assert len(l.requests) == 2 and (await l.event(l.last["id"]))["status"] == "done" and len(l.sent) == 1
        assert l.requests[0].headers["idempotency-key"] == l.requests[1].headers["idempotency-key"]


SCRIPT = {"id": "sheet", "kind": "apps_script", "url": "https://script.google.com/macros/s/AKfycb_x-1/exec", "headers": {"X-Key": "mine"}}


@case("C13 C16")
@lab
async def apps_script(folder):
    async with Lab(folder) as l:
        def jump(where="https://script.googleusercontent.com/macros/echo?k=1"):
            return httpx.Response(302, headers={"location": where})

        async def go(first, receipt=None, **more):
            count = len(l.requests)
            h, t = await l.hook(actions=[dict(SCRIPT, **more)])
            l.replies = [first] + ([receipt] if receipt is not None else [])
            e = await l.run(h, t)
            return e["branches"][0], l.requests[count:]
        b, seen = await go(jump(), httpx.Response(200, json={"ok": True, "ref": "row 5"}), delivery_ref="query")
        assert b["status"] == "completed" and b["receipt"]["ok"] is True and [r.method for r in seen] == ["POST", "GET"]
        assert seen[0].url.params["naota_delivery"] == b["delivery_id"] and seen[0].url.params["naota_event"].startswith("ev_")
        assert "x-key" not in seen[1].headers and "idempotency-key" not in seen[1].headers and not seen[1].content
        for receipt, want in (({"ok": True, "duplicate": True}, "completed"), ({"accepted": True}, "accepted"), ({"ok": False, "error": "x"}, "failed"),
                              ({"ok": True, "delivery_id": "dlv_other"}, "unknown"), ("hello", "unknown")):
            answer = httpx.Response(200, json=receipt) if isinstance(receipt, dict) else httpx.Response(200, text=receipt)
            assert (await go(jump(), answer))[0]["status"] == want, receipt
        b, _ = await go(lambda r: jump(), lambda r: httpx.Response(200, json={"ok": True, "delivery_id": r.headers.get("x") or None}))
        assert b["status"] == "completed"
        b, seen = await go(jump("https://accounts.google.com/login"))
        assert b["status"] == "blocked" and len(seen) == 1
        for elsewhere in ("https://evil.vn/", "http://script.googleusercontent.com/x", "https://script.googleusercontent.com.evil.vn/"):
            b, seen = await go(jump(elsewhere))
            assert b["status"] == "unknown" and len(seen) == 1
        b, seen = await go(jump(), jump())
        assert b["status"] == "unknown" and len(seen) == 2  # one hop only
        assert (await go(jump(), httpx.ReadTimeout("x")))[0]["status"] == "unknown"
        assert (await go(httpx.Response(200, text="<html>Sign in</html>")))[0]["status"] == "failed"
        assert (await go(httpx.Response(200, json={"ok": True})))[0]["status"] == "completed"
        h, _ = await l.hook(actions=[SCRIPT])
        await l.post("/webhooks/test", id=h, confirm=True)
        await l.hub.wait_idle(10)
        assert [r for r in l.requests if r.method == "POST"][-1].url.params["naota_test"] == "1"


PLUG = {"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}


@case("C17 C18 C3")
@lab
async def plugins(folder):
    seen, handler = [], {}

    def find(brain, plugin, name):
        return dict(handler, call=lambda envelope, ctx: act(envelope, ctx)) if plugin == "crm" and name == "save" and handler is not None else None
    async with Lab(folder, plugin_handler=find) as l:
        def answer(value):
            def act_(envelope, ctx):
                seen.append((envelope, ctx))
                if isinstance(value, Exception):
                    raise value
                return value
            return act_
        for value, want in (({"status": "completed", "ref": "R1", "detail": "saved"}, "completed"), ({"status": "accepted"}, "accepted"),
                            ({"status": "retryable_error"}, "retry"), ({"status": "permanent_error"}, "failed"), ({"status": "unknown"}, "unknown"),
                            ({"status": "waiting_approval"}, "waiting"), (None, "unknown"), ({"status": "great"}, "unknown"), ("ok", "unknown"),
                            (ValueError("x"), "unknown")):
            act = answer(value)
            b = await sent(l, PLUG, {"a": 1.5}, brain="Shop")
            assert b["status"] == want, (value, b)
            if want == "completed":
                assert b["receipt"]["ref"] == "R1" and "saved" in b["detail"]
        env = seen[0][0]
        assert set(env) == {"delivery_id", "event_id", "hook_id", "action_id", "received_at", "attempt", "generation", "source", "brain", "revision",
                            "verified", "fields", "payload", "raw_sha256", "business_key", "level"}
        assert set(env["verified"]) == {"provider", "verified_at", "key_version"}
        assert (env["attempt"], env["generation"], env["source"], env["brain"], env["payload"], env["level"]) == (1, 1, "http", "Shop", {"a": 1.5}, "full")
        json.dumps(env)
        handler["idempotent"] = True
        act = answer(ValueError("x"))
        assert (await sent(l, PLUG))["status"] == "retry"
        count = len(seen)
        handler["schema"] = {"$.payload.a": {"type": "string", "required": True}}
        b = await sent(l, PLUG, {"a": 1})
        assert b["status"] == "failed" and "a" in b["detail"] and len(seen) == count
        handler.pop("schema")
        assert (await sent(l, dict(PLUG, handler="gone")))["status"] == "blocked"
        assert (await sent(l, PLUG, level="auto"))["status"] == "blocked"
        handler["min_mode"] = "safe"
        act = answer({"status": "completed"})
        assert (await sent(l, PLUG, level="auto"))["status"] == "completed"
        handler["uses_ai"] = True
        assert (await sent(l, PLUG))["status"] == "blocked"
        before = l.sql("SELECT COUNT(*) FROM ai_runs")[0][0]
        assert (await sent(l, dict(PLUG, allow_ai=True)))["status"] == "completed"
        assert l.sql("SELECT COUNT(*) FROM ai_runs")[0][0] == before + 1
        assert (await sent(l, dict(PLUG, allow_ai=True), ai_per_hour=0))["status"] == "blocked"
        handler.pop("uses_ai")

        def act(envelope, ctx):
            return {"status": "completed", "detail": ctx.call_tool("add_row", {"x": 1})}
        await sent(l, PLUG, level="full")
        assert l.calls[-1] == ("", "auto", "add_row", {"x": 1})  # the lower level of webhook and plugin


@case("C17 C18 C20 C32")
@lab
async def a_hanging_plugin_only_blocks_itself(folder):
    gate, started = threading.Event(), []

    def find(brain, plugin, name):
        def call(envelope, ctx):
            if plugin == "stuck":
                started.append(1)
                gate.wait(30)
            return {"status": "completed"}
        return {"call": call}
    async with Lab(folder, plugin_handler=find) as l:
        l.hub.plugin_seconds = 0.6
        stuck = [await l.hook(actions=[dict(PLUG, plugin="stuck")]) for _ in range(6)]
        for h, t in stuck:
            await l.call(h, t)
        await asyncio.sleep(0.2)
        b = await sent(l, PLUG)
        assert b["status"] == "completed"
        await l.hub.wait_idle(20)
        rows = [r[0] for r in l.sql("SELECT status FROM deliveries WHERE detail NOT LIKE 'done%' ORDER BY status")]
        assert rows.count("unknown") == 4 and rows.count("retry") == 2, rows  # called: unclear; never called: tried again
        assert len(started) == 4
        started_at = time.perf_counter()
    assert time.perf_counter() - started_at < 6
    gate.set()


@case("C19 C8")
@lab
async def tools(folder):
    async with Lab(folder) as l:
        action = {"id": "t", "kind": "tool", "tool": "send_note", "args": {"to": "{{payload.id}}"}, "approve": False}
        for text, want in (("sent", "completed"), ("ERROR: gọi tool lỗi: x", "unknown"), ("ERROR: vượt giới hạn tần suất", "retry"),
                           ("ERROR: MCP không khởi động được", "retry"), ("ERROR: tool bị chặn", "blocked"), ("ERROR: x không tồn tại", "blocked"),
                           ("ERROR: không có tool này", "blocked"), ("ERROR: no route entry", "blocked"), ("ERROR: sai số", "failed"),
                           ("note ERROR: x", "completed")):
            l.tool_answer = text
            b = await sent(l, action)
            assert b["status"] == want, (text, b)
        assert l.hub.tool_seconds > 120
        b = await sent(l, action, {"name": "no id"})
        assert b["status"] == "failed" and "id" in b["detail"]
        l.hub.tool_seconds = 0.2
        stopped = []

        async def slow(brain, level, name, args):
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                stopped.append(1)
                raise
        l.hub.attach(call_tool=slow)
        assert (await sent(l, action))["status"] == "unknown" and stopped == [1]


@case("L3-10 C20 C42")
@lab
async def ai_answers(folder):
    async with Lab(folder) as l:
        for answer, want in ((("half", "limit"), "unknown"), (("", "limit"), "failed"), (("fine", ""), "completed"), ((" ", "e"), "failed")):
            l.ai_answer = answer
            h, t = await l.hook()
            b = (await l.run(h, t))["branches"][0]
            assert b["status"] == want and (want != "unknown" or b["result"] == "half")
        l.hub.ai_seconds, stopped = 0.2, []

        async def slow():
            try:
                await asyncio.sleep(30)
            except asyncio.CancelledError:
                stopped.append(1)
                raise
        l.ai_answer = lambda text: slow()
        h, t = await l.hook()
        assert (await l.run(h, t))["branches"][0]["status"] == "unknown" and stopped == [1]
        l.hub.attach(run_workflow=lambda *a: ("Gửi cho ai?", "", True))
        h, t = await l.hook(target="workflow", workflow="ask", notify="errors_only")
        l.sent.clear()
        e = await l.run(h, t)
        assert (e["status"], e["state"], e["branches"][0]["status"]) == ("waiting", "waiting", "waiting")
        assert len(l.sent) == 1 and l.sent[0]["viec"]["status"] == "waiting" and not l.sent[0]["text"].startswith("⚠")


@case("L3-14 K44 C1")
@lab
async def missing_parts_block_with_a_reason(folder):
    async with Lab(folder, brain_ok=lambda brain: brain != "Gone", plugin_handler=lambda *a: {"call": lambda e, c: {"status": "completed"}}) as l:
        for action in ({"id": "a", "kind": "ai"}, {"id": "t", "kind": "tool", "tool": "add_row", "approve": False}, PLUG):
            assert (await sent(l, action, brain="Gone"))["status"] == "blocked"
        assert (await sent(l, http(), brain="Gone"))["status"] == "completed"  # needs no brain
        assert not l.ai and not l.calls
        l.hub.attach(run_ai=None, call_tool=None, plugin_handler=None)
        for action in ({"id": "a", "kind": "ai"}, {"id": "t", "kind": "tool", "tool": "add_row", "approve": False}, PLUG):
            b = await sent(l, action)
            assert b["status"] == "blocked" and b["detail"]


@case("C21 C22 C23")
@lab
async def private_networks_stay_closed(folder):
    async with Lab(folder) as l:
        for found in (["10.0.0.5"], ["93.184.216.34", "127.0.0.1"], ["::ffff:10.0.0.5"], ["100.64.0.1"], ["169.254.169.254"], ["224.0.0.1"]):
            l.hub.attach(resolve=lambda host, port, f=found: f)
            b = await sent(l, http())
            assert b["status"] == "failed" and not l.requests and b["detail"], (found, b)
        assert "allow_private" not in b["detail"]
        l.hub.attach(resolve=lambda host, port: ["10.0.0.5"])
        assert "private" in (await sent(l, http()))["detail"]
        assert (await sent(l, http(allow_private=True)))["status"] == "completed"
        assert l.requests[-1].url.host == "10.0.0.5" and l.requests[-1].headers["host"] == "a.vn"
        assert l.requests[-1].extensions["sni_hostname"] == "a.vn"
        l.hub.attach(resolve=lambda host, port: ["169.254.169.254"])
        assert (await sent(l, http(allow_private=True)))["status"] == "failed"


@case("C22 C23 C24")
def address_checks():
    for ip in ("10.1.1.1", "172.16.0.1", "192.168.1.1", "127.0.0.1", "169.254.1.1", "100.64.0.1", "224.0.0.1", "240.0.0.1", "0.0.0.0", "192.0.2.1",
               "::1", "fe80::1", "fc00::1", "ff02::1", "::ffff:10.0.0.1", "64:ff9b::c0a8:101", "2002:0a00:0001::", "::", "garbage", "fe80::1%eth0"):
        assert net.blocked_by_default(ip), ip
    for ip in ("8.8.8.8", "93.184.216.34", "2606:4700::1111", "::ffff:8.8.8.8", "172.32.0.1", "100.128.0.1", "64:ff9b::808:808"):
        assert not net.blocked_by_default(ip), ip
    for ip in ("169.254.169.254", "169.254.0.0", "fe80::1", "fd00:ec2::254", "100.100.100.200", "::ffff:169.254.169.254", "64:ff9b::a9fe:a9fe"):
        assert net.always_blocked(ip), ip
    for ip in ("10.0.0.1", "192.168.1.1", "64:ff9b::c0a8:101", "fd00:ec2::253", "100.100.100.201", "8.8.8.8"):
        assert not net.always_blocked(ip), ip
    assert net.blocked_by_default("2606:4700::1", unwrap=lambda ip: "10.0.0.1")  # the app's own reader decides


@case("C25")
@lab
async def the_network_switch(folder):
    async with Lab(folder) as l:
        os.environ["NAOTA_WH_NO_NETWORK"] = "1"
        try:
            assert (await sent(l, http()))["status"] == "blocked" and not l.requests
        finally:
            del os.environ["NAOTA_WH_NO_NETWORK"]


@case("C26 N51")
@lab
async def answers_are_short_and_never_echo_our_key(folder):
    async with Lab(folder) as l:
        b = await sent(l, http(headers={"Authorization": "Bearer abc-secret-key/1"}), reply=httpx.Response(
            400, text='{"got":"Bearer abc-secret-key\\/1 abc-secret-key%2F1 abc-secret-key/1"}' + "y" * 5000))
        raw = l.sql("SELECT receipt, detail FROM deliveries")[0]
        assert "abc-secret-key/1" not in raw[0] and "%2F1" not in raw[0] and len(json.loads(raw[0])["body"]) == 600

        def endless(request):
            async def flood():
                while True:
                    yield b"z" * 65536
            return httpx.Response(200, content=flood())
        assert (await sent(l, http(), reply=endless))["status"] == "completed"
        assert "abc-secret-key" not in b["detail"]


@case("C36 C35")
def stricter_side_wins():
    def cfg(**more):
        return {"actions": normalize_actions([http(**more)])}
    a, why = merge(cfg(retry_safety="idempotent", headers={"X": "old"}), cfg(headers={"X": "new"}), "crm")
    assert a["retry_safety"] == "manual_on_ambiguous" and a["headers"] == {"X": "new"} and not why
    a, _ = merge(cfg(), cfg(retry_safety="at_least_once"), "crm")
    assert a["retry_safety"] == "manual_on_ambiguous"
    a, _ = merge(cfg(), cfg(approve=True), "crm")
    assert a["approve"] is True
    assert merge(cfg(approve=True), cfg(url="https://b.vn"), "crm")[1] == "changed"
    assert merge(cfg(headers={"X": "k"}), cfg(url="https://b.vn", headers={"X": "k2"}), "crm")[1] == "changed"
    assert merge(cfg(), {"actions": normalize_actions([http(id="other")])}, "crm")[1] == "removed"
    assert uses_ai({"target": "task"}) and not uses_ai({"target": "tool", "tool": "x"}) and not uses_ai(cfg())


@case("C36")
@lab
async def the_lower_level_of_then_and_now(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(level="full")
        await l.post("/webhooks/pause", id=h, paused=True)
        await l.call(h, t)
        await l.post("/webhooks/update", id=h, level="suggest")
        await l.call(h, t)
        await l.post("/webhooks/update", id=h, level="full")
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(10)
        assert [a[2] for a in l.ai] == ["full", "suggest"]
        assert raw_db(folder)


@case("W109")
@lab
async def a_script_may_answer_with_a_whole_table(folder):
    async with Lab(folder) as l:
        url = "https://script.google.com/macros/s/" + "A" * 30 + "/exec"
        h, t = await l.hook(actions=[{"id": "s", "kind": "apps_script", "url": url}], retry={"max_attempts": 1})
        for size in (60 * 1024, 64 * 1024):
            text = json.dumps({"ok": True, "rows": ""})
            l.replies = [httpx.Response(200, text=text.replace('""', '"' + "x" * (size - len(text)) + '"'))]
            e = await l.run(h, t)
            assert e["status"] == "done" and e["branches"][0]["status"] == "completed", (size, e["error"])
            assert len(e["branches"][0]["receipt"]["rows"]) == 600


if __name__ == "__main__":
    run()
