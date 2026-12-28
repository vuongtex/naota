"""Keys, orders that must be neither lost nor done twice, room, older versions, and what customers' receivers already read."""
import asyncio
import contextlib
import hashlib
import json
import os
import re
import sqlite3
import threading
from datetime import timezone
from unittest.mock import patch

import httpx

from webhook_testkit import case, raises, run
from webhook_lab import answers, crash, http, lab, Lab, PLUG, raw_db, scene, sign, states, until
from webhook_actions import normalize_actions
from webhook_config import DOTS
from webhook_masking import mask_text, Masker
from webhook_rollback import rollback
from webhook_rules import RuleError
from webhook_store import Store
import webhook_journal as journal
import webhook_store
import webhook_words as words

T0 = 1772420400.0  # 03:00 in UTC
ONCE = {"max_attempts": 1}
RULES = {"filter": {"path": "$.status", "op": "eq", "value": "paid"}, "dedup": {"fields": ["order_id"]},
         "mapping": {"order_id": {"path": "$.order_id", "required": True}}}


def config_of(l, hook):
    return json.loads(l.sql("SELECT config FROM hooks WHERE id=?", (hook,))[0][0])


@scene("W61")
async def a_webhook_uses_only_its_own_keys(l):
    a, ta = await l.hook(actions=[http(headers={"X-Key": "key-of-a"})], verify={"provider": "github", "secret": "sign-of-a"})
    b, tb = await l.hook(actions=[http(headers={"X-Key": "key-of-b"})])
    theirs = config_of(l, a)
    # Settings nobody could have saved here: every reference of B points at A.
    l.change("UPDATE hooks SET config=? WHERE id=?", json.dumps({**config_of(l, b), "actions": theirs["actions"]}), b)
    e = await l.run(b, tb)
    assert e["branches"][0]["detail"] == words.DETAIL["secret"] and e["status"] == "blocked" and not l.requests
    l.change("UPDATE hooks SET config=? WHERE id=?", json.dumps({**config_of(l, b), "verify": theirs["verify"]}), b)
    body = b'{"id": 1}'
    r = await l.call(b, tb, body, 503, x_hub_signature_256="sha256=" + sign("sign-of-a", body))
    assert r["code"] == "secret_unavailable"
    # Dots cannot adopt the other key either, and removing the reference leaves A's key alone.
    assert (await l.post("/webhooks/update", 400, id=b, actions=[http(headers={"X-Key": DOTS})], verify={"provider": "none"}))["error"]
    await l.post("/webhooks/update", id=b, actions=[http()], verify={"provider": "none"})
    await l.post("/webhooks/delete", id=b)
    e = await l.run(a, ta, body, x_hub_signature_256="sha256=" + sign("sign-of-a", body))
    assert e["status"] == "done" and l.requests[-1].headers["x-key"] == "key-of-a"


@scene("W62")
async def private_addresses_need_the_key_again(l):
    h, t = await l.hook(actions=[http(headers={"X-Key": "k-1"})])
    change_to = [http(headers={"X-Key": DOTS}, allow_private=True)]
    r = await l.post("/webhooks/update", 400, id=h, actions=change_to)
    assert r["field"] == "actions.crm" if "field" in r else "X-Key" in r["error"]
    await l.post("/webhooks/update", id=h, actions=[http(headers={"X-Key": "k-2"}, allow_private=True)])
    await l.post("/webhooks/update", id=h, actions=change_to)  # it was open already
    await l.post("/webhooks/update", id=h, actions=[http(headers={"X-Key": DOTS})])  # closing it needs nothing
    await l.run(h, t)
    assert l.requests[0].headers["x-key"] == "k-2"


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


@scene("W65", with_runner=False)
async def too_large_is_said_before_reading(l):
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


@scene("W66", with_runner=False)
async def signatures_in_capitals(l):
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
        l.change("DELETE FROM delivery_attempts")
        l.change("INSERT INTO biz_keys(brain,scope,bkey,event_id,hook_id,expires_at) VALUES('x','y','z',?,?,9e9)", a["id"], h)
        await l.post("/webhooks/events/delete", id=a["id"])
        assert l.sql("SELECT event_id FROM biz_keys WHERE bkey='z'")[0][0] == a["id"]
        await l.call(h, t, order, key="k-a", status=200)
    async with Lab(folder, with_runner=False) as l:
        plain, t = await l.hook(actions=[http()])
        seen, gone, never = [(await l.call(plain, t))["event_id"] for _ in range(3)]
        l.change("ALTER TABLE attempts ADD COLUMN dispatched_at REAL NOT NULL DEFAULT 0")  # the version before the last had it here
        for event, sent in ((seen, 5), (gone, 0), (never, 0)):
            l.change("UPDATE events SET status='running', lease_until=1, tries=1, fence=1, dispatched_at=? WHERE id=?", sent, event)
            l.change("INSERT INTO attempts(event_id,n,fence,started_at,dispatched_at) VALUES(?,1,1,1,?)", event, 5 if event == gone else 0)
    async with Lab(folder) as l:
        assert [(await l.later(e))["status"] for e in (seen, gone, never)] == ["unknown", "unknown", "done"]
        assert len(l.requests) == 1 and {s["viec"]["status"] for s in l.sent} >= {"unknown"}
        await l.post("/webhooks/events/retry", id=seen)  # the owner may still say: run it
        assert (await l.later(seen))["status"] == "done"


@scene("W68 C37")
async def a_refused_order_keeps_its_key(l):
    h, t = await l.hook(actions=[http()], rules=RULES, retry=ONCE)
    for i, code in enumerate((400, 404, 422)):
        order = {"status": "paid", "order_id": f"DH{i}"}
        l.replies = [httpx.Response(code)]
        first, second = await l.run(h, t, order), await l.run(h, t, order)
        assert first["status"] == "failed" and second["reasons"] == [f"duplicate_of:{first['id']}"]
        assert (await l.retry(first))["status"] == "done"
    l.replies = [httpx.ConnectError("no way there")]
    order["order_id"] = "DH9"
    first, second = await l.run(h, t, order), await l.run(h, t, order)
    assert (first["status"], second["status"]) == ("dead", "done")  # the first certainly did nothing, so its key was free
    r = await l.post("/webhooks/events/retry", 409, id=first["id"])
    assert r == {"ok": False, "error": "key_taken", "duplicate_of": second["id"]}
    l.hub.attach(plugin_handler=lambda *_: {"call": lambda *_: {"status": "permanent_error", "detail": "no such customer"}})
    h, t = await l.hook(actions=[PLUG], rules=RULES, brain="other")
    assert (await l.run(h, t, order))["status"] == "failed" and (await l.run(h, t, order))["status"] == "duplicate"


@scene("W69", now=T0)
async def one_plugin_call_at_a_time(l):
    calls, now, most, go = [], [0], [0], threading.Event()

    def save(envelope, context):
        calls.append(envelope["delivery_id"])
        now[0] += 1
        most[0] = max(most[0], now[0])
        go.wait(20)
        now[0] -= 1
        return {"status": "completed"}
    l.hub.attach(plugin_handler=lambda *_: {"call": save, "idempotent": True})
    l.hub.plugin_seconds = 0.1
    try:
        h, t = await l.hook(actions=[PLUG])
        e = await l.run(h, t)
        assert e["branches"][0]["state"] == "retry_wait" and len(calls) == 1
        e = await l.later(e, 100)
        assert len(calls) == 1 and e["branches"][0]["detail"] == words.DETAIL["plugin_busy"] and e["branches"][0]["tries"] == 1
    finally:
        go.set()
    await until(lambda: not l.hub.plugin_calls)
    assert (await l.later(e, 100))["status"] == "done" and most[0] == 1 and len(set(calls)) == 1 and len(calls) == 2


@scene("W70")
async def systeme_io_says_type_and_time_in_the_body(l):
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


@scene("W71", now=T0)
async def trouble_inside_before_sending_is_tried_again(l):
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
    assert (await l.later(e, 100))["status"] == "done" and len(l.requests) == 1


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
            assert (await l.later(event))["status"] == want and len(l.requests) == (want == "done"), (tries, late)


async def close(l, event, outcome="done", status=200):
    r = await l.act("/webhooks/events/resolve", status, id=event["id"], outcome=outcome, note="đã xem")
    return await l.event(event["id"]) if status == 200 else r


@scene("W73", now=T0)
async def what_follows_is_really_sent(l):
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
    l.change("DELETE FROM hooks WHERE id=?", h)
    e = await close(l, e)
    assert states(e) == {"first": "completed", "then": "cancelled", "last": "cancelled"} and e["status"] == "done"


@scene("W74", now=T0)
async def the_main_ai_is_the_ai_of_the_list(l):
    listed = [{"id": "bot", "kind": "ai"}]
    h, t = await l.hook()
    for count, actions in ((1, listed), (2, [])):
        assert (await l.across(h, t, actions=actions))["status"] == "done" and len(l.ai) == count
    h, t = await l.hook(target="tool", tool="add_row", tool_args={})
    e = await l.across(h, t, actions=listed, target="task", text="Handle it")
    assert e["status"] == "cancelled" and len(l.ai) == 2 and not l.calls


@scene("W104")
async def deleting_a_refused_order_frees_its_keys(l):
    l.hub.attach(plugin_handler=lambda *_: {"call": lambda *_: {"status": "permanent_error", "detail": "no such customer"}})
    no = httpx.Response
    cases = [([http()], [no(400)], True), ([http()], [no(404)], True), ([http(), http("b")], [no(422), no(409)], True),
             ([http(), http("b")], [no(200), no(400)], False), ([http()], [no(500)], False), ([PLUG], [], False),
             ([http(), PLUG], [no(400)], False)]
    for i, (actions, replies, freed) in enumerate(cases):
        h, t = await l.hook(actions=actions, rules=RULES, retry=ONCE, brain=f"/b{i}")
        order = {"status": "paid", "order_id": "DH1"}
        l.replies = list(replies)
        first = await l.run(h, t, order, key="k1")
        await l.call(h, t, order, key="k1", status=200)  # while the event is there, both keys are taken
        assert (await l.run(h, t, order, key="k2"))["status"] == "duplicate", i
        if first["status"] == "unknown":  # run by hand, it is refused; the first try may still have worked
            l.replies = [no(400)]
            await l.act("/webhooks/events/retry", id=first["id"])
        await l.post("/webhooks/events/delete", id=first["id"])
        l.replies = []
        if freed:
            assert (await l.run(h, t, order, key="k1"))["status"] == "done", i
        else:
            await l.call(h, t, order, key="k1", status=200)
            assert (await l.run(h, t, order, key="k3"))["status"] == "duplicate", i


DAY = 86400
GO_RULES = {"filter": {"path": "$.go", "op": "eq", "value": True}, "dedup": {"fields": ["id"]}, "mapping": {"id": {"path": "$.id", "required": True}}}


@scene("W75", with_runner=False, now=T0, owner_zone=timezone.utc)
async def the_log_is_folded_before_saying_full(l):
    h, t = await l.hook(limits={"body_kb": 1024})
    store = l.hub.store
    first = (await l.call(h, t))["event_id"]
    l.change("UPDATE events SET status='done', finished_at=1, notified_at=1")
    store.fold()
    cap = store.space()["used"] + 1_500_000
    await l.call(h, t, b"x" * 1_000_000)  # once in the store, and once more in the log beside it
    store.cap = cap
    assert store.space()["used"] > cap
    await l.call(h, t)
    assert (await l.event(first))["status"] == "done"  # nothing had to be deleted for it
    store.fold()
    store.cap = int(store.space()["used"] / 0.75)
    l.change("UPDATE events SET body=zeroblob(900000) WHERE size>900000")
    l.change("UPDATE events SET body=zeroblob(1000000) WHERE size>900000")
    assert store.space()["level"] != "ok"
    assert (await l.health())["level"] == "ok"


@case("W77")
@lab
async def an_old_revision_never_replaces_the_key(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(headers={"X-Key": "key-new"})])
        old = json.loads(l.sql("SELECT config FROM hooks")[0][0])
        old["actions"][0]["headers"]["X-Key"] = "key-old"
        l.change("INSERT INTO hook_revisions(hook_id,revision,config,at,by) VALUES(?,0,?,1,'owner')", h, json.dumps(old))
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
            ids[name], tokens[name] = await l.hook(name=name, **({"rules": GO_RULES} if name == "rules" else {}), actions=[http()] if name == "gone" else [])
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
        await l.wait()
        assert l.sql("SELECT status FROM events WHERE id=?", (lost["id"],))[0][0] == "unknown"


@scene("W79")
async def only_real_work_waits_its_turn(l):
    go, started = asyncio.Event(), []

    async def slow(*_):
        started.append(1)
        await go.wait()
        return "done", ""
    l.hub.attach(run_ai=slow)
    h, t = await l.hook(rules=GO_RULES)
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
    assert (await l.later(first))["status"] == "done" and seen()[4] == "done" and len(started) == 2
    e = await l.event(sent[4])
    assert e["tries"] == 1 and l.sql("SELECT runs FROM hooks")[0][0] == 2
    assert (await l.event(sent[0]))["reasons"] == [f"duplicate_of:{first}"] and (await l.event(sent[5]))["reasons"] == [f"duplicate_of:{sent[4]}"]


@scene("W80", now=T0)
async def quarantined_events_are_cleaned_too(l):
    h, t = await l.hook(rules={"schema": {"id": {"type": "number", "required": True}}}, retention_days=5, notify="none")
    old = []
    for i in range(3):
        l.now += 1
        old.append((await l.run(h, t, {"x": i}))["id"])
    l.now += 4 * DAY
    journal.clean(l.hub.store, l.now)
    assert len(l.sql("SELECT 1 FROM events")) == 3
    fine = (await l.run(h, t))["id"]
    with patch.object(journal, "MAX_ROWS_PER_HOOK", 2):
        journal.clean(l.hub.store, l.now)  # too many of them, and older than a day
    assert {r[0] for r in l.sql("SELECT id FROM events")} == {*old[1:], fine}
    l.now += 2 * DAY
    journal.clean(l.hub.store, l.now)
    assert [r[0] for r in l.sql("SELECT id FROM events")] == [fine]


@scene("W82")
async def the_same_trouble_is_one_message(l):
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


@scene("W83", now=T0, owner_zone=timezone.utc)
async def a_day_counts_what_ended_in_it(l):
    async def at(when):
        l.now = when
        l.hub.wake()
        await asyncio.sleep(0.15)
        await l.wait()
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
    assert (await l.retry(e))["status"] == "done"
    await at(eight + 2 * DAY + 5)
    assert len(l.sent) == 1


@scene("W85")
async def lost_work_is_given_up_at_once(l):
    go = asyncio.Event()

    async def slow(*_):
        await go.wait()
        return "done", ""
    l.hub.attach(run_ai=slow)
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
    assert states(await l.later(event)) == {"bot": "completed", "bad": "failed", "good": "completed", "both": "cancelled", "next": "completed"}


FORM = "application/x-www-form-urlencoded"
NOTE = {"id": "n", "kind": "tool", "tool": "send_note", "approve": False}


@case("W88")
def the_door_goes_first_and_shares_one_write(folder):
    store = Store(str(folder), lambda: 1000.0)
    store.open()
    with store.tx() as con:
        webhook_store.insert(con, "hooks", {"id": "h", "config": json.dumps({"limits": {"burst": 1000}}), "enabled": 1, "revision": 1})
    order, got, began = [], [], threading.Event()

    def runner(n):
        with store.tx():
            order.append(f"runner{n}")

    def sender(n):
        body = {"not": "bytes"} if n == 3 else b"{}"  # one that cannot be stored at all
        try:
            done = store.admit("h", body=body, idem=f"h:{n}")
            # On disk by the time the sender hears of it: another connection sees it.
            got.append(store.one("SELECT id FROM events WHERE id=?", (done["event_id"],))["id"] == done["event_id"])
            order.append("door")
        except TypeError:
            got.append("refused")
    commits = []

    def hold():
        with store.tx():
            began.set()
            threading.Event().wait(0.4)
    first = threading.Thread(target=hold)
    first.start()
    began.wait(5)
    waiting = [threading.Thread(target=runner, args=(n,)) for n in range(3)]
    for t in waiting:
        t.start()
    threading.Event().wait(0.1)
    old = store.tx
    store.tx = lambda first=False: (commits.append(first), old(first))[1]
    senders = [threading.Thread(target=sender, args=(n,)) for n in range(6)]
    for t in senders:
        t.start()
    for t in [first, *waiting, *senders]:
        t.join(20)
    assert sorted(map(str, got)) == ["True"] * 5 + ["refused"], got
    assert store.one("SELECT COUNT(*) n FROM events")["n"] == 5
    assert commits.count(True) <= 3, commits  # six senders, far fewer writes
    assert order.index("door") < order.index("runner2"), order  # writers of the runner were there before
    store.close()


@scene("W88")
async def looking_for_work_writes_nothing(l):
    ledger, store, during, writes = l.hub.ledger, l.hub.store, threading.local(), []
    ready, tx = ledger.ready, store.tx

    def watched(*args, **kw):
        during.ready = True
        try:
            return ready(*args, **kw)
        finally:
            during.ready = False

    def counted(first=False):
        if getattr(during, "ready", False):
            writes.append(1)
        return tx(first)
    ledger.ready, store.tx = watched, counted
    h, t = await l.hook(actions=[http(), http("b")])
    assert (await l.run(h, t))["status"] == "done" and not writes


@scene("W89")
async def secret_codes_keep_their_form(l):
    h, token = await l.hook()
    assert re.fullmatch(r"[\w-]{32}", token, re.A) and not token.startswith("nwh_")
    fresh = (await l.post("/webhooks/rotate", id=h))["token"]
    assert re.fullmatch(r"[\w-]{32}", fresh, re.A) and fresh != token
    await l.call(h, token, status=401)
    assert (await l.run(h, fresh))["status"] == "done"
    old = "nwh_" + "aB3-" * 11  # handed out by the version before
    l.change("UPDATE hooks SET token_hash=?", hashlib.sha256(old.encode()).hexdigest())
    assert (await l.run(h, old))["status"] == "done"
    for code in (fresh, old):
        assert code not in mask_text(f"the receiver said: {code} is wrong") and code not in mask_text(f"token={code}")


@scene("W91")
async def a_preview_of_a_real_event_hides_the_key(l):
    rules = {"mapping": {"sdt": "$.customer.phone"}, "dedup": {"business_paths": ["customer.email"], "fields": ["sdt"]}}
    h, t = await l.hook(rules=rules)
    e = await l.run(h, t, {"customer": {"phone": "0912345678", "email": "lan@shop.vn"}})
    assert "0912345678" not in json.dumps(e["trace"]) and "lan@" not in json.dumps(e["trace"])
    assert set(e["trace"]["business_key"]) == {"policy", "hash", "ttl_s", "parts", "shared"}
    seen = json.dumps(await l.post("/webhooks/simulate", id=h, event=e["id"]), ensure_ascii=False)
    assert "0912345678" not in seen and "lan@shop.vn" not in seen
    pasted = await l.post("/webhooks/simulate", id=h, payload='{"customer":{"phone":"0912345679","email":"b@shop.vn"}}')
    assert pasted["trace"]["business_key"]["values"] == ["b@shop.vn", "0912345679"]


@scene("W93")
async def bodies_are_shown_for_reading(l):
    h, t = await l.hook()

    async def shown(body, **headers):
        e = await l.run(h, t, body, **headers)
        block = l.ai[-1][1].split(words.PROMPT["prompt_data"] + "\n")[1].split("\n\n")[0]
        return (await l.event(e["id"], raw=True))["payload"], block, e["payload"]
    raw, block, _ = await shown(b"a=1&b=%C3%A1&a=2", content_type=FORM)
    assert raw == "a: 1, 2\nb: á" and block == "<<<\na: 1, 2\nb: á\n>>>"
    _, _, hidden = await shown(b"status=new&phone=0912345678", content_type=FORM)
    assert hidden == '{\n  "status": "new",\n  "phone": "0•••••••••"\n}'
    for kind in ("", "application/json"):
        raw, block, _ = await shown(b'{"id":1.50,"a":["b"]}', content_type=kind)
        assert raw == '{\n  "id": 1.50,\n  "a": [\n    "b"\n  ]\n}' and '"id": 1.50' in block, (kind, raw)
    assert (await shown(b'{"id":', content_type=""))[0] == '{"id":'
    assert (await shown(b"", content_type=""))[1] == "<<<\n(không có dữ liệu)\n>>>"


@scene("W94")
async def bodies_sent_read_as_before(l):
    rules = {"mapping": {"ma": "$.id"}}
    h, t = await l.hook(actions=[http(body="event"), http("f", body="fields")], rules=rules)
    await l.run(h, t, '{"id":7,"gia":1.5,"ds":[2.50,3]}')
    sent = sorted(r.content.decode() for r in l.requests)
    assert sent[0].startswith('{"fields": {"ma": 7}, "payload": {"id": 7, "gia": "1.5", "ds": ["2.50", 3]}, "_naota": {"delivery_id": "dlv_'), sent
    assert sent[1].startswith('{"ma": 7, "_naota": {"delivery_id": "dlv_') and ', "event_id": "ev_' in sent[1]


@scene("W95")
async def whole_blocks_and_lists_reach_a_tool(l):
    args = {"all": "{{event}}", "to": "{{payload.order.list[*]}}", "ma": "{{payload.items[*].sku}}", "text": "x {{payload.order.list[*]}}"}
    h, t = await l.hook(actions=[{**NOTE, "args": args}])
    e = await l.run(h, t, {"order": {"list": [1, 2]}, "items": [{"sku": "A"}, {}, {"sku": "B"}]})
    got = l.calls[-1][3]
    assert got["all"] == {"id": e["id"], "hook_id": h, "received_at": e["received_at"]}
    assert got["to"] == [1, 2] and got["ma"] == ["A", "B"] and got["text"] in ("x [1, 2]", "x [1,2]"), got
    e = await l.run(h, t, {"order": {}, "items": []})
    assert e["status"] == "failed" or e["status"] == "dead"
    assert "{{payload.order.list[*]}}" in e["error"]


@case("W96")
def an_apps_script_address(_folder=None):
    base = "https://script.google.com/macros/"
    for good in ("s/AKfy_-1234/exec", "u/0/s/AKfycb1234/exec", "u/12/s/AKfycb1234/exec"):
        assert normalize_actions([{"id": "a", "kind": "apps_script", "url": base + good}])[0]["url"] == base + good
    for bad in ("s/AKfycb123/exec", "s/AKfycb1234/dev", "u/x/s/AKfycb1234/exec", "s/AKfycb1234/exec/more", "s/AKfycb.234/exec"):
        error = raises(RuleError, normalize_actions, [{"id": "a", "kind": "apps_script", "url": base + bad}])
        assert str(error) == "action a: " + words.CONFIG_ERROR["script_url"]


@scene("W97")
async def nothing_met_its_own_condition(l):
    when = {"path": "$.id", "op": "eq", "value": 1}
    h, t = await l.hook(actions=[http("a1", when=when)])
    for body, why in (({"id": 2}, "id_mismatch"), ({"x": 1}, "missing_field")):
        e = await l.run(h, t, body)
        assert (e["status"], e["state"], e["error"]) == ("cancelled", "cancelled", ""), e
        assert e["result"] == f"a1: cancelled (condition not met ({why}))", e["result"]
    assert not l.requests and not l.sent
    h, t = await l.hook(actions=[http("a1", when=when), http("a2")])
    assert (await l.run(h, t, {"id": 2}))["status"] == "done" and len(l.requests) == 1


def _signed(l, hook, doc, **headers):
    body = json.dumps(doc).encode()
    return l.run(hook, "", body, x_webhook_signature=sign("systeme-key", body), **headers)


@scene("W98")
async def the_event_block_in_rules(l):
    everything = {"mapping": {"b": "$._event"}}
    h, t = await l.hook(rules=everything)
    e = await l.run(h, t, {"a": 1, "_event": {"type": "fake"}})
    assert (await l.event(e["id"], raw=True))["fields"]["b"] == {"provider": "none", "type": "", "id": "", "occurred_at": ""}
    h, _ = await l.hook(rules=everything, verify={"provider": "systeme_io", "secret": "systeme-key"})

    async def block(doc, **headers):
        e = await _signed(l, h, doc, **headers)
        return (await l.event(e["id"], raw=True))["fields"]["b"]
    got = await block({"type": "contact.created", "created_at": "2026-01-02", "data": {"contact": {"email": "a@b.vn", "phone": "09", "fields": [
        {"slug": "surname", "value": "Trần"}, {"slug": "first_name", "value": None}, {"slug": "country", "value": "VN"}]}}},
        x_webhook_event="SALE_NEW", x_webhook_message_id="m1")
    assert got == {"provider": "systeme_io", "type": "sale.new", "id": "m1", "occurred_at": "2026-01-02", "signed_form": "raw",
                   "contact": {"email": "a@b.vn", "surname": "Trần", "phone": "09"}}, got
    got = await block({"event": "CONTACT_CREATED", "createdAt": "2026-02-03", "customer": {"fields": {"surname": "X"}, "last_name": "Y"}})
    assert (got["type"], got["occurred_at"], got["contact"]) == ("contact.created", "2026-02-03", {"email": "", "last_name": "Y"})
    got = await block({"type": "A_B", "event": "C", "contact": {"name": "no email here"}})
    assert got["type"] == "a.b" and "contact" not in got


@scene("W99")
async def the_trace_of_a_real_event(l):
    h, t = await l.hook()
    assert (await l.run(h, t, {"a": 1}))["trace"] == {}
    h, _ = await l.hook(verify={"provider": "systeme_io", "secret": "systeme-key"})
    e = await _signed(l, h, {"type": "SALE", "contact": {"email": "khach@a.vn"}}, x_webhook_message_id="m9")
    assert e["trace"] == {"event": {"provider": "systeme_io", "type": "sale", "id": "m9", "occurred_at": "", "signed_form": "raw"}}
    assert any(step["step"] == "verified" and step["detail"].startswith("systeme_io key") for step in e["timeline"])
    h, _ = await l.hook(verify={"provider": "github", "secret": "github-key"}, rules={"mapping": {"n": "$.n", "x": "$.x"}})
    body = b'{"action":"opened","n":1}'
    e = await l.run(h, "", body, x_hub_signature_256="sha256=" + sign("github-key", body), x_github_event="issues", x_github_delivery="d1")
    assert e["trace"] == {"event": {"provider": "github", "type": "issues.opened", "id": "d1", "occurred_at": ""}, "parse": "json", "mapping": [
        {"field": "n", "source": "ok", "type": "integer"}, {"field": "x", "source": "missing", "type": "null"}]}, e["trace"]


if __name__ == "__main__":
    run()
