"""The fifth round, first half: keys, private data, and orders that must be neither lost nor done twice."""
import asyncio
import contextlib
import json
import sqlite3
import threading

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, answers, crash, http, lab, raw_db, sign, states, until
import webhook_words as words
from webhook_config import DOTS
from webhook_masking import Masker

T0 = 1772420400.0
ONCE = {"max_attempts": 1}
RULES = {"filter": {"path": "$.status", "op": "eq", "value": "paid"}, "dedup": {"fields": ["order_id"]},
         "mapping": {"order_id": {"path": "$.order_id", "required": True}}}


def change(l, sql, *args):
    with l.hub.store.tx() as con:
        con.execute(sql, args)


def config_of(l, hook):
    return json.loads(l.sql("SELECT config FROM hooks WHERE id=?", (hook,))[0][0])


@case("W61")
@lab
async def a_webhook_uses_only_its_own_keys(folder):
    async with Lab(folder) as l:
        a, ta = await l.hook(actions=[http(headers={"X-Key": "key-of-a"})], verify={"provider": "github", "secret": "sign-of-a"})
        b, tb = await l.hook(actions=[http(headers={"X-Key": "key-of-b"})])
        theirs = config_of(l, a)
        # Settings nobody could have saved here: every reference of B points at A.
        change(l, "UPDATE hooks SET config=? WHERE id=?", json.dumps({**config_of(l, b), "actions": theirs["actions"]}), b)
        e = await l.run(b, tb)
        assert e["branches"][0]["detail"] == words.DETAIL["secret"] and e["status"] == "blocked" and not l.requests
        change(l, "UPDATE hooks SET config=? WHERE id=?", json.dumps({**config_of(l, b), "verify": theirs["verify"]}), b)
        body = b'{"id": 1}'
        r = await l.call(b, tb, body, 503, x_hub_signature_256="sha256=" + sign("sign-of-a", body))
        assert r["code"] == "secret_unavailable"
        # Dots cannot adopt the other key either, and removing the reference leaves A's key alone.
        assert (await l.post("/webhooks/update", 400, id=b, actions=[http(headers={"X-Key": DOTS})], verify={"provider": "none"}))["error"]
        await l.post("/webhooks/update", id=b, actions=[http()], verify={"provider": "none"})
        await l.post("/webhooks/delete", id=b)
        e = await l.run(a, ta, body, x_hub_signature_256="sha256=" + sign("sign-of-a", body))
        assert e["status"] == "done" and l.requests[-1].headers["x-key"] == "key-of-a"


@case("W62")
@lab
async def private_addresses_need_the_key_again(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(headers={"X-Key": "k-1"})])
        change_to = [http(headers={"X-Key": DOTS}, allow_private=True)]
        r = await l.post("/webhooks/update", 400, id=h, actions=change_to)
        assert r["field"] == "actions.crm" if "field" in r else "X-Key" in r["error"]
        await l.post("/webhooks/update", id=h, actions=[http(headers={"X-Key": "k-2"}, allow_private=True)])
        await l.post("/webhooks/update", id=h, actions=change_to)  # it was open already
        await l.post("/webhooks/update", id=h, actions=[http(headers={"X-Key": DOTS})])  # closing it needs nothing
        await l.run(h, t)
        assert l.requests[0].headers["x-key"] == "k-2"


@case("W63")
@lab
async def only_listed_tools_are_tried(folder):
    async with Lab(folder) as l:
        h, _ = await l.hook(target="tool", tool="add_row", tool_args={})
        tried = {"id": h, "payload": {"id": 1}, "run": True, "tool_args": {}}
        r = await l.post("/webhooks/tool_try", **tried, tool="wipe_all")
        assert (r["status"], r["result"]) == ("blocked", "") and "wipe_all" in r["detail"] and not l.calls
        assert (await l.post("/webhooks/tool_try", **tried, tool="add_row"))["status"] == "completed" and len(l.calls) == 1


@case("W64")
@lab
async def more_private_cells_are_hidden(folder):
    order = {"order_id": "0912345678", "id": 84912345678, "status": "paid", "total": 250000, "idNumber": "012345678901", "id_number": 12345678901,
             "id_no": "B1234567", "idNo": "C1234567", "ref": "0987654321", "status_text": "+84 987 654 322", "order": {"id": "0911111111"},
             "last_editor": {"id": "ed-55", "name": "Hoa"}, "items": [
                 {"ten": "Nguyễn Thị Mận", "qty": 2, "price": 5}, {"name": "Áo đỏ", "ten": "Áo xanh", "sku": "0922222222", "quantity": 1}]}
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(body="raw")])
        e = await l.run(h, t, order)
        seen = json.dumps(json.loads(e["payload"]), ensure_ascii=False)
        for secret in ("012345678901", "12345678901,", "B1234567", "C1234567", "0987654321", "987 654 322", "ed-55", "Mận", "Hoa", "Áo xanh"):
            assert secret not in seen, secret
        for number in ("0912345678", "0911111111", "0922222222"):  # an order code of this shape may be a phone
            assert number not in seen, number
        for shown in ("84912345678", "paid", "250000", "•••••••678", "•••••••222", "Áo đỏ"):
            assert shown in seen, shown
        assert json.loads(l.requests[0].content) == order  # what is sent stays whole
    for plain in ({"status": "paid", "total": 912345678, "created_at": "2026-12-27 09:00", "sku": "AO-1"}, {"order": {"number": 912345678}}):
        assert Masker().document(plain) == plain, plain


@case("W65")
@lab
async def too_large_is_said_before_reading(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook(limits={"body_kb": 64})
        read = []

        async def body():
            for _ in range(3):
                read.append(1)
                yield b"x" * 1000

        async def send(size, token=t):
            read.clear()
            return (await l.http.post("/hooks/" + h, content=body(), headers={"authorization": "Bearer " + token, "content-length": size})).status_code
        for size in ("65537", "9" * 5000, "000000000000000000065537"):
            assert await send(size) == 413 and not read, size
        assert await send("65537", "wrong") == 401 and not read  # a stranger learns nothing about the limit
        for size in ("3000", "0", "-1", "abc", "1e9", "\u00b2"[:0]):
            assert await send(size) == 202 and len(read) == 3, size


@case("W66")
@lab
async def signatures_in_capitals(folder):
    async with Lab(folder, with_runner=False) as l:
        body = b'{"id": 1}'
        h, t = await l.hook(verify={"provider": "github", "secret": "a-secret"})
        good = sign("a-secret", body)
        for text in ("sha256=" + good, "SHA256=" + good.upper(), "Sha256=" + good):
            await l.call(h, t, body, x_hub_signature_256=text)
        await l.call(h, t, body, 401, x_hub_signature_256="sha1=" + good)
        spec = {"provider": "hmac_sha256", "secret": "a-secret", "header": "X-Sign", "prefix": "sha256="}
        for encoding in ("hex", "base64"):
            h, t = await l.hook(verify={**spec, "encoding": encoding})
            good = sign("a-secret", body, encoding)
            await l.call(h, t, body, x_sign="SHA256=" + good)
            await l.call(h, t, body, 202 if encoding == "hex" else 401, x_sign="sha256=" + good.swapcase())


@case("W67")
@lab
async def missing_traces_mean_it_may_have_acted(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], retry=ONCE, rules=RULES)
        l.replies = [httpx.ConnectError("no way there")] * 2
        order = {"status": "paid", "order_id": "DH1"}
        a = await l.run(h, t, order, key="k-a")
        change(l, "DELETE FROM delivery_attempts")
        change(l, "INSERT INTO biz_keys(brain,scope,bkey,event_id,hook_id,expires_at) VALUES('x','y','z',?,?,9e9)", a["id"], h)
        await l.post("/webhooks/events/delete", id=a["id"])
        assert l.sql("SELECT event_id FROM biz_keys WHERE bkey='z'")[0][0] == a["id"]
        await l.call(h, t, order, key="k-a", status=200)
    async with Lab(folder, with_runner=False) as l:
        plain, t = await l.hook(actions=[http()])
        seen, gone, never = [(await l.call(plain, t))["event_id"] for _ in range(3)]
        change(l, "ALTER TABLE attempts ADD COLUMN dispatched_at REAL NOT NULL DEFAULT 0")  # the version before the last had it here
        for event, sent in ((seen, 5), (gone, 0), (never, 0)):
            change(l, "UPDATE events SET status='running', lease_until=1, tries=1, fence=1, dispatched_at=? WHERE id=?", sent, event)
            change(l, "INSERT INTO attempts(event_id,n,fence,started_at,dispatched_at) VALUES(?,1,1,1,?)", event, 5 if event == gone else 0)
    async with Lab(folder) as l:
        await l.hub.wait_idle(10)
        assert [(await l.event(e))["status"] for e in (seen, gone, never)] == ["unknown", "unknown", "done"]
        assert len(l.requests) == 1 and {s["viec"]["status"] for s in l.sent} >= {"unknown"}
        await l.post("/webhooks/events/retry", id=seen)  # the owner may still say: run it
        await l.hub.wait_idle(5)
        assert (await l.event(seen))["status"] == "done"


@case("W68")
@lab
async def a_refused_order_keeps_its_key(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()], rules=RULES, retry=ONCE)
        for i, code in enumerate((400, 404, 422)):
            order = {"status": "paid", "order_id": f"DH{i}"}
            l.replies = [httpx.Response(code)]
            first = await l.run(h, t, order)
            second = await l.run(h, t, order)
            assert first["status"] == "failed" and second["reasons"] == [f"duplicate_of:{first['id']}"]
            await l.post("/webhooks/events/retry", id=first["id"])
            await l.hub.wait_idle(5)
            assert (await l.event(first["id"]))["status"] == "done"
        l.replies = [httpx.ConnectError("no way there")]
        order["order_id"] = "DH9"
        assert (await l.run(h, t, order))["status"] == "dead" and (await l.run(h, t, order))["status"] == "done"
        said = {"status": "permanent_error", "detail": "no such customer"}
        l.hub.attach(plugin_handler=lambda *_: {"call": lambda *_: said})
        h, t = await l.hook(actions=[{"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}], rules=RULES, brain="other")
        assert (await l.run(h, t, order))["status"] == "failed" and (await l.run(h, t, order))["status"] == "duplicate"


@case("W69")
@lab
async def one_plugin_call_at_a_time(folder):
    calls, now, most, go = [], [0], [0], threading.Event()

    def save(envelope, context):
        calls.append(envelope["delivery_id"])
        now[0] += 1
        most[0] = max(most[0], now[0])
        go.wait(20)
        now[0] -= 1
        return {"status": "completed"}
    async with Lab(folder, now=T0, plugin_handler=lambda *_: {"call": save, "idempotent": True}) as l:
        l.hub.plugin_seconds = 0.1
        try:
            h, t = await l.hook(actions=[{"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}])
            e = await l.run(h, t)
            assert e["branches"][0]["state"] == "retry_wait" and len(calls) == 1
            l.now += 100
            await l.hub.wait_idle(5)
            e = await l.event(e["id"])
            assert len(calls) == 1 and e["branches"][0]["detail"] == words.DETAIL["plugin_busy"] and e["branches"][0]["tries"] == 1
        finally:
            go.set()
        await until(lambda: not l.hub.plugin_calls)
        l.now += 100
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done" and most[0] == 1 and len(set(calls)) == 1 and len(calls) == 2


@case("W70")
@lab
async def systeme_io_says_type_and_time_in_the_body(folder):
    async with Lab(folder) as l:
        h, _ = await l.hook(verify={"provider": "systeme_io", "secret": "systeme-key"}, actions=[http()], rules={
            "filter": {"path": "$._event.type", "op": "eq", "value": "customer.sale.completed"},
            "mapping": {"at": {"path": "$._event.occurred_at"}}})
        body = json.dumps({"type": "CUSTOMER_SALE_COMPLETED", "created_at": "2026-12-27T09:00:00+00:00", "data": {}}).encode()
        e = await l.run(h, "", body, x_webhook_signature=sign("systeme-key", body), x_webhook_message_id="m1")
        assert e["status"] == "done" and json.loads(l.sql("SELECT fields FROM events")[0][0]) == {"at": "2026-12-27T09:00:00+00:00"}
        body = b'{"data": {}}'
        e = await l.run(h, "", body, x_webhook_signature=sign("systeme-key", body), x_webhook_message_id="m2",
                        x_webhook_event="customer_sale_completed")
        assert e["status"] == "done"


@case("W71")
@lab
async def trouble_inside_before_sending_is_tried_again(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(actions=[http()])
        real, broken = l.hub.runner.deliverer._request, [1]

        def request(*args):
            if broken:
                broken.pop()
                raise KeyError("a slip of ours")
            return real(*args)
        l.hub.runner.deliverer._request = request
        e = await l.run(h, t)
        assert e["branches"][0]["state"] == "retry_wait" and "KeyError" in e["branches"][0]["detail"] and not l.requests and not l.sent
        l.now += 100
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done" and len(l.requests) == 1


@case("W72")
@lab
async def dying_in_the_last_send_is_unknown(folder):
    for tries, late, want in ((ONCE, False, "unknown"), ({"max_attempts": 3}, True, "unknown"), ({"max_attempts": 3}, False, "done")):
        async with Lab(folder, with_runner=False) as l:
            for old in (await l.get("/webhooks"))["hooks"]:
                await l.post("/webhooks/delete", id=old["id"])
            h, t = await l.hook(actions=[http(retry_safety="idempotent")], retry=tries)
            event = (await l.call(h, t))["event_id"]
        crash(folder, "sent")
        if late:
            for _ in range(50):  # Windows may hold the files of a process that just died for a moment
                with contextlib.closing(raw_db(folder)) as con, contextlib.suppress(sqlite3.Error):
                    con.execute("UPDATE deliveries SET deadline=1 WHERE event_id=?", (event,))
                    con.commit()
                    break
                await asyncio.sleep(0.1)
        async with Lab(folder) as l:
            await l.hub.wait_idle(10)
            assert (await l.event(event))["status"] == want and len(l.requests) == (want == "done"), (tries, late)


async def close(l, event, outcome="done", status=200):
    r = await l.post("/webhooks/events/resolve", status, id=event["id"], outcome=outcome, note="đã xem")
    await l.hub.wait_idle(5)
    return await l.event(event["id"]) if status == 200 else r


@case("W73")
@lab
async def what_follows_is_really_sent(folder):
    async with Lab(folder, now=T0) as l:
        chain = [http("first"), http("then", depends_on=["first"]), http("last", depends_on=["then"]), http("ask", approve=True)]
        for code, before in ((202, "waiting"), (500, "unknown"), (401, "blocked")):
            answers(l, first=code)
            h, t = await l.hook(actions=chain, expire_after_h=1)
            l.requests.clear()
            l.sent.clear()
            e = await l.run(h, t)
            assert e["status"] == before and states(e)["then"] == "pending" and len(l.requests) == 1, (code, states(e))
            assert any(s["viec"]["status"] == before and not s["key"].startswith("wha:") for s in l.sent), code
            l.now += 7200  # the owner took a while; that is not the fault of the work that waited
            e = await close(l, e)
            assert states(e) == {"first": "completed", "then": "completed", "last": "completed", "ask": "cancelled"}, (code, states(e))
            assert [r.headers["host"] for r in l.requests] == ["first.vn", "then.vn", "last.vn"] and e["status"] == "done"
            assert e["tries"] == 1
        # The next one is refused: the event says so, although the owner closed what was unclear.
        answers(l, first=202, then=400)
        h, t = await l.hook(actions=chain[:3])
        e = await close(l, await l.run(h, t))
        assert states(e) == {"first": "completed", "then": "failed", "last": "cancelled"} and e["status"] == "failed"
        answers(l, first=202)
        e = await close(l, await l.run(h, t), "failed")
        assert states(e) == {"first": "failed", "then": "cancelled", "last": "cancelled"} and e["status"] == "failed"
        # The webhook is gone by then: nothing can be sent, so nothing says it was.
        e = await l.run(h, t)
        change(l, "DELETE FROM hooks WHERE id=?", h)
        e = await close(l, e)
        assert states(e) == {"first": "completed", "then": "cancelled", "last": "cancelled"} and e["status"] == "done"


@case("W74")
@lab
async def the_main_ai_is_the_ai_of_the_list(folder):
    listed = [{"id": "bot", "kind": "ai"}]
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook()
        await l.post("/webhooks/pause", id=h, paused=True)
        e = (await l.call(h, t))["event_id"]
        await l.post("/webhooks/update", id=h, actions=listed)
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(5)
        assert (await l.event(e))["status"] == "done" and len(l.ai) == 1
        await l.post("/webhooks/pause", id=h, paused=True)
        e = (await l.call(h, t))["event_id"]
        await l.post("/webhooks/update", id=h, actions=[])
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(5)
        assert (await l.event(e))["status"] == "done" and len(l.ai) == 2
        h, t = await l.hook(target="tool", tool="add_row", tool_args={})
        await l.post("/webhooks/pause", id=h, paused=True)
        e = (await l.call(h, t))["event_id"]
        await l.post("/webhooks/update", id=h, actions=listed, target="task", text="Handle it")
        await l.post("/webhooks/pause", id=h, paused=False)
        await l.hub.wait_idle(5)
        assert (await l.event(e))["status"] == "cancelled" and len(l.ai) == 2 and not l.calls


@case("W104")
@lab
async def deleting_a_refused_order_frees_its_keys(folder):
    async with Lab(folder) as l:
        plugin = {"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}
        l.hub.attach(plugin_handler=lambda *_: {"call": lambda *_: {"status": "permanent_error", "detail": "no such customer"}})
        no = httpx.Response
        cases = [([http()], [no(400)], True), ([http()], [no(404)], True), ([http(), http("b")], [no(422), no(409)], True),
                 ([http(), http("b")], [no(200), no(400)], False), ([http()], [no(500)], False), ([plugin], [], False),
                 ([http(), plugin], [no(400)], False)]
        for i, (actions, replies, freed) in enumerate(cases):
            h, t = await l.hook(actions=actions, rules=RULES, retry=ONCE, brain=f"/b{i}")
            order = {"status": "paid", "order_id": "DH1"}
            l.replies = list(replies)
            first = await l.run(h, t, order, key="k1")
            await l.call(h, t, order, key="k1", status=200)  # while the event is there, both keys are taken
            assert (await l.run(h, t, order, key="k2"))["status"] == "duplicate", i
            if first["status"] == "unknown":  # run by hand, it is refused; the first try may still have worked
                l.replies = [no(400)]
                await l.post("/webhooks/events/retry", id=first["id"])
                await l.hub.wait_idle(5)
            await l.post("/webhooks/events/delete", id=first["id"])
            l.replies = []
            if freed:
                assert (await l.run(h, t, order, key="k1"))["status"] == "done", i
            else:
                await l.call(h, t, order, key="k1", status=200)
                assert (await l.run(h, t, order, key="k3"))["status"] == "duplicate", i


if __name__ == "__main__":
    run()
