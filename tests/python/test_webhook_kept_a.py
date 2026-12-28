"""What senders, owners and receivers already rely on: real samples, retries, duplicate keys, notices, masking."""
import asyncio
import json
import os
import threading

import httpx

import webhook_testkit
from webhook_testkit import case, run
from webhook_lab import Lab, lab, sign
import webhook_journal as journal
import webhook_signatures as signatures
from webhook_masking import Masker

SAMPLES = os.path.join(os.path.dirname(os.path.abspath(webhook_testkit.__file__)), "..", "fixtures", "webhooks")
T0 = 1772420400.0
DAY = 86400
PLUG = {"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}
ORDER_KEY = {"mapping": {"id": "$.id"}, "dedup": {"fields": ["id"]}}
NEEDS_ID = {"schema": {"fields": {"id": {"type": "number", "required": True}}}}


def sample(name):
    with open(os.path.join(SAMPLES, *name.split("/")), encoding="utf-8") as f:
        return json.load(f)


def http(action_id="crm", **more):
    return {"id": action_id, "kind": "http", "url": f"https://{action_id}.vn/x", **more}


def answers(l, **codes):
    """Give each receiver (`crm` is crm.vn) its own HTTP status, kept in a dict the case may change; the others say 200."""
    def reply(request):
        l.requests.append(request)
        return httpx.Response(codes.get(request.headers["host"].split(".")[0], 200), text="ok")
    l.hub.attach(transport=httpx.MockTransport(reply))
    return codes


def hosts(l):
    return [r.headers["host"].split(".")[0] for r in l.requests]


def states(event):
    return {b["action_id"]: b["status"] for b in event["branches"]}


async def go(l, seconds=0):
    if seconds:
        l.now += seconds
    l.hub.wake()
    await asyncio.sleep(0.15 if seconds else 0)
    await l.hub.wait_idle(10)


# ---- samples of real senders ----

@case("signed-samples")
def every_signed_sample_is_judged_right():
    rows = sample("signatures.json")["fixtures"]
    assert {r["provider"] for r in rows} == set(signatures.PROVIDERS) - {"none"}
    for r in rows:
        headers, body = {k.lower(): v for k, v in r["headers"].items()}, r["body"].encode()
        verify = {"provider": r["provider"], **r.get("config", {})}
        try:
            form = signatures.check(verify, [("current", r["secret"])], headers, body, r["now"] or T0)[1]
        except signatures.BadSignature:
            form = None
        assert (form is not None) is r["valid"], r["name"]
        if r.get("signed_form"):
            assert form == r["signed_form"], r["name"]


@case("signed-samples")
def signed_samples_keep_their_type_and_id():
    for r in sample("signatures.json")["fixtures"]:
        if r.get("event"):
            block = signatures.event_block(r["provider"], {k.lower(): v for k, v in r["headers"].items()}, r["body"].encode())
            assert block["id"] == r["event"]["id"], r["name"]
            assert r["provider"] == "systeme_io" or block["type"] == r["event"]["type"], r["name"]


@case("signed-samples")
@lab
async def signed_samples_come_through_the_door(folder):
    async with Lab(folder, with_runner=False, now=T0) as l:
        for r in sample("signatures.json")["fixtures"]:
            l.now = float(r["now"] or T0)
            h, _ = await l.hook(name=r["name"], verify={"provider": r["provider"], "secret": r["secret"], **r.get("config", {})})
            names = {k.replace("-", "_"): v for k, v in r["headers"].items()}
            out = await l.call(h, "", r["body"].encode(), 202 if r["valid"] else 401, **names)
            assert not r["valid"] or bytes(l.sql("SELECT body FROM events WHERE id=?", (out["event_id"],))[0][0]) == r["body"].encode()


NAME_HAS = {"op": "contains", "value": "SanPhamMau", "quantifier": "any", "case_sensitive": False}


@case("pos-sample")
@lab
async def the_pos_order_sample(folder):
    shot = sample("captured/poscake-order-create.json")
    order, body = shot["payload"], json.dumps(shot["payload"], ensure_ascii=False).encode()
    head = {k.replace("-", "_"): v for k, v in shot["headers"].items()}
    async with Lab(folder) as l:
        key = {"business_paths": ["shop_id", "id", "status"], "ttl_s": 604800, "missing": "quarantine"}
        real = {"filter": {"all": [{"path": "event_type", "op": "eq", "value": "create"}, {"path": "items[*].variation_info.name", **NAME_HAS}]},
                "dedup": key, "correlation": "id"}
        h, t = await l.hook(rules=real, text="Read the order")
        e = await l.run(h, t, body, **head)
        assert e["status"] == ("done" if shot["expect"] == "run" else "filtered") and len(l.ai) == 1
        kept = json.loads(l.sql("SELECT headers FROM events")[0][0])
        assert {k: kept.get(k) for k in shot["headers"]} == shot["headers"]
        again = await l.run(h, t, body, **head)
        assert again["reasons"] == ["duplicate_of:" + e["id"]] and len(l.ai) == 1
        shown = json.loads(e["payload"])
        assert (shown["id"], shown["shop_id"], shown["status"], shown["total_price"]) == (1206, 2000000007, 0, 285000)
        assert shown["items"][0]["variation_info"]["name"] == order["items"][0]["variation_info"]["name"]
        # field names a guide made up match nothing: the order is skipped and no AI is paid for
        guessed = {"filter": {"all": [{"path": "status", "op": "eq", "value": 1}, {"path": "items[*].name", **NAME_HAS}]}}
        h, t = await l.hook(rules=guessed)
        assert (await l.run(h, t, body, **head))["status"] == "filtered" and len(l.ai) == 1


@case("pos-sample")
@lab
async def a_long_order_reaches_the_ai_whole(folder):
    order = sample("captured/poscake-order-create.json")["payload"]
    order["items"] = order["items"] * 4
    async with Lab(folder) as l:
        one = {"dedup": {"business_paths": ["shop_id", "id", "status"], "missing": "accept"}, "correlation": "id"}
        h, t = await l.hook(rules=one)
        e = await l.run(h, t, json.dumps(order, ensure_ascii=False))
        text = l.ai[0][1]
        assert '"id": 1206' in text and '"total_price"' in text and text.count('"variation_info"') == 4 and e["biz_key"]
        other = await l.run(h, t, {"type": "contact.subscribed", "data": {"email": "a@example.com"}})  # one webhook for every source
        assert other["status"] == "done" and not other["biz_key"]
        await l.run(h, t, {"long": "x" * 70000})
        assert len(l.ai[2][1]) < 45000 and "70" in l.ai[2][1].split("x" * 100)[-1]


# ---- odd bodies and rules ----

@case("bodies")
@lab
async def one_bad_event_never_stops_the_others(folder):
    async with Lab(folder) as l:
        (a, ta), (b, tb) = await l.hook(rules=ORDER_KEY), await l.hook()
        bad, good = await l.call(a, ta, b'{"id":"\\ud83d"}'), await l.call(b, tb)
        await l.hub.wait_idle(10)
        assert (await l.event(bad["event_id"]))["status"] == "invalid" and (await l.event(good["event_id"]))["status"] == "done"
        with l.hub.store.tx() as con:  # rules no version can read
            for table, column in (("hooks", "id"), ("hook_revisions", "hook_id")):
                con.execute(f"UPDATE {table} SET config=json_set(config,'$.rules',json('{{\"filter\":{{\"all\":5}}}}')) WHERE {column}=?", (a,))
        bad, good = await l.call(a, ta), await l.call(b, tb)
        await l.hub.wait_idle(10)
        e = await l.event(bad["event_id"])
        assert e["status"] == "invalid" and e["error"] and (await l.event(good["event_id"]))["status"] == "done" and len(l.ai) == 2


@case("bodies")
@lab
async def raw_bytes_go_out_without_the_senders_secrets(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(body="raw")])
        await l.run(h, t, b"ten=L\xe0n&x=%00", content_type="application/x-www-form-urlencoded; charset=latin-1", cookie="sid=1")
        r = l.requests[0]
        assert r.content == b"ten=L\xe0n&x=%00" and r.headers["content-type"] == "application/x-www-form-urlencoded; charset=latin-1"
        assert "cookie" not in r.headers and t not in str(r.headers)


@case("door")
@lab
async def a_refused_event_leaves_nothing_behind(folder):
    async with Lab(folder, with_runner=False, now=T0, disk_free=lambda: free[0]) as l:
        free = [10 ** 12]
        h, t = await l.hook(limits={"burst": 1})
        await l.call(h, t)
        assert (await l.call(h, t, key="k1", status=429))["code"] == "burst"
        l.now += 11
        assert (await l.call(h, t, key="k1"))["accepted"]  # refused before, so not a duplicate
        l.now += 11
        free[0] = 0
        r = await l.call(h, t, key="k2", status=None)
        assert r.status_code == 503 and r.json()["code"] == "store_full" and int(r.headers["retry-after"]) > 0
        free[0] = 10 ** 12
        assert len(l.sql("SELECT 1 FROM events")) == 2 and (await l.call(h, t, key="k2"))["accepted"]
        l.now += 11
        with l.hub.store.tx() as con:  # the last write of an admission fails: none of it stays
            con.execute("CREATE TRIGGER stop BEFORE INSERT ON receipts BEGIN SELECT RAISE(ABORT,'no'); END")
        assert (await l.call(h, t, key="k3", status=None)).status_code == 503
        with l.hub.store.tx() as con:
            con.execute("DROP TRIGGER stop")
        assert len(l.sql("SELECT 1 FROM events")) == 3 and (await l.call(h, t, key="k3"))["accepted"]


@case("door")
@lab
async def odd_numbers_in_the_address_are_not_errors(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook()
        e = await l.call(h, t)
        for limit in ("inf", "1e400", "nan", "-5", ""):
            assert len((await l.get("/webhooks/events", limit=limit))["items"]) == 1, limit
            await l.get("/webhooks/audit", limit=limit)
        for raw in ("inf", "nan", "x"):
            await l.get("/webhooks/events/" + e["event_id"], raw=raw)


# ---- settings ----

@case("settings")
@lab
async def a_stored_key_is_never_sent_somewhere_new(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http(headers={"X-Key": "secret-abc"})])
        shown = (await l.get("/webhooks"))["hooks"][0]["actions"][0]
        ref = {"X-Key": {"$secret": h + "/a/crm/X-Key"}}
        for headers in (shown["headers"], ref):
            for url in ("https://evil.example/x", "https://crm.vn/other"):
                await l.post("/webhooks/update", 400, id=h, actions=[{**shown, "headers": headers, "url": url}])
        await l.run(h, t)
        assert hosts(l) == ["crm"] and l.requests[0].headers["x-key"] == "secret-abc"


@case("settings")
@lab
async def small_edits_of_a_webhook(folder):
    there = {"mail": True}
    async with Lab(folder, workflow_exists=lambda brain, name: there.get(name, False)) as l:
        h, t = await l.hook(target="workflow", workflow="mail")
        there.clear()
        assert (await l.post("/webhooks/update", id=h, enabled=False))["hook"]["enabled"] is False  # stops even with the workflow gone
        for value in (" a", "a ", "\ta"):
            await l.post("/webhooks", 400, target="task", text="x", actions=[http(headers={"X-K": value})])
        h, _ = await l.hook()
        text = "\u1ebf" * 4500
        assert (await l.post("/webhooks/update", id=h, text=text))["hook"]["text"] == text
        assert len((await l.post("/webhooks/update", id=h, text="y" * 7000))["hook"]["text"]) == 5000
        with l.hub.store.tx() as con:  # one webhook nobody can read does not touch the others
            con.execute("UPDATE hooks SET config='{broken' WHERE id=?", (h,))
        ok, t = await l.hook()
        assert (await l.run(ok, t))["status"] == "done"


@case("settings")
def a_vault_change_that_breaks_half_way_changes_nothing(folder):
    from webhook_vault import Vault
    vault = Vault(folder)
    with vault.change() as batch:
        batch.put("a", "one")
    try:
        with vault.change() as batch:
            batch.put("a", "two")
            batch.put("b", "three")
            raise OSError("disk")
    except OSError:
        pass
    assert vault.get("a") == "one" and list(vault._items()) == ["a"]


# ---- retries and the owner's hand ----

@case("owner")
@lab
async def a_failed_event_can_be_sent_again_after_weeks(folder):
    async with Lab(folder, now=T0) as l:
        codes = answers(l, crm=400)
        h, t = await l.hook(actions=[http(body="raw")])
        body = b'{"id": 7,  "ten":"\xc3\xa1"}'
        e = await l.run(h, t, body)
        for _ in range(4):
            l.now += 10 * DAY
            journal.clean(l.hub.store, l.now)
        codes.clear()
        await l.post("/webhooks/events/retry", id=e["id"])
        await go(l)
        assert (await l.event(e["id"]))["status"] == "done" and [r.content for r in l.requests] == [body, body]


@case("owner")
@lab
async def a_replay_uses_the_new_list(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http()])
        e = await l.run(h, t)
        await l.post("/webhooks/update", id=h, actions=[http(url="https://moved.vn/x"), http("more")])
        seen = await l.post("/webhooks/events/replay", id=e["id"])
        await l.post("/webhooks/events/replay", id=e["id"], confirm=True, revision=seen["revision"])
        await go(l)
        assert hosts(l)[0] == "crm" and sorted(hosts(l)[1:]) == ["more", "moved"]
        ids = [r.headers["idempotency-key"] for r in l.requests]
        assert len(set(ids)) == 3


@case("owner")
@lab
async def the_owners_retry_has_a_day(folder):
    async with Lab(folder, now=T0) as l:
        codes = answers(l, crm=400)
        h, t = await l.hook(actions=[http()], retry={"deadline_h": 720})
        e = await l.run(h, t)
        codes["crm"] = 429
        for _ in range(2):
            l.now += 40 * DAY
            await l.post("/webhooks/events/retry", id=e["id"])
            await go(l)
            e = await l.event(e["id"])
            assert e["branches"][0]["status"] == "retry" and e["branches"][0]["next_at"] > l.now
            for _ in range(5):
                await go(l, 4000)
            e = await l.event(e["id"])
            assert e["status"] in ("dead", "failed")


@case("owner")
@lab
async def a_busy_receiver_is_asked_four_times(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, crm=429)
        h, t = await l.hook(actions=[http()])
        e = await l.run(h, t)
        for _ in range(8):
            await go(l, 2200)
        e = await l.event(e["id"])
        assert len(l.requests) == 4 and e["branches"][0]["state"] == "dead"


@case("owner")
@lab
async def only_the_plugin_that_failed_runs_again(folder):
    seen = []

    def save(envelope, ctx):
        seen.append(envelope["delivery_id"])
        return {"status": "retryable_error"} if len(seen) == 1 else {"status": "completed", "ref": "job-41"}
    async with Lab(folder, now=T0, plugin_handler=lambda *_: {"call": save, "idempotent": True}) as l:
        h, t = await l.hook(actions=[http(), PLUG])
        e = await l.run(h, t)
        await go(l, 100)
        e = await l.event(e["id"])
        assert e["status"] == "done" and len(l.requests) == 1 and len(seen) == 2 and len(set(seen)) == 1
        assert any(s["step"] == "receipt" and "job-41" in s["detail"] for s in e["timeline"])


@case("owner")
@lab
async def a_plugin_removed_and_put_back(folder):
    home = {}
    async with Lab(folder, plugin_handler=lambda *_: home.get("it")) as l:
        h, t = await l.hook(actions=[PLUG])
        e = await l.run(h, t)
        assert e["status"] == "blocked"
        home["it"] = {"call": lambda envelope, ctx: {"status": "completed"}}
        await l.post("/webhooks/events/retry_blocked", hook=h)
        await go(l)
        assert (await l.event(e["id"]))["status"] == "done" and (await l.get("/webhooks/audit"))["items"][0]["action"] == "retry_blocked"


@case("owner")
@lab
async def permission_to_use_ai_can_be_taken_back(folder):
    ran = []
    find = lambda *_: {"call": lambda envelope, ctx: ran.append(1) or {"status": "completed"}, "uses_ai": True}  # noqa: E731
    async with Lab(folder, plugin_handler=find) as l:
        h, t = await l.hook(actions=[{**PLUG, "allow_ai": True}])
        await l.post("/webhooks/pause", id=h, paused=True)
        out = await l.call(h, t)
        await l.post("/webhooks/update", id=h, actions=[PLUG])
        await l.post("/webhooks/pause", id=h, paused=False)
        await go(l)
        assert (await l.event(out["event_id"]))["status"] == "blocked" and not ran


@case("owner")
@lab
async def deleting_leaves_a_mark_and_done_stays(folder):
    async with Lab(folder) as l:
        answers(l, bad=400)
        h, t = await l.hook(actions=[http("bad")])
        e = await l.run(h, t)
        await l.post("/webhooks/events/delete", id=e["id"])
        row = (await l.get("/webhooks/audit"))["items"][0]
        assert "delete" in row["action"] and row["event_id"] == e["id"]
        h, t = await l.hook(rules=NEEDS_ID)
        e = await l.run(h, t, {"x": 1})
        assert e["status"] == "invalid"
        await l.post("/webhooks/events/delete", id=e["id"])
        await l.get("/webhooks/events/" + e["id"], 404)


@case("owner")
@lab
async def closing_failed_events_makes_room(folder):
    async with Lab(folder) as l:
        answers(l, crm=400)
        h, t = await l.hook(actions=[http()], limits={"backlog_mb": 1, "body_kb": 1024}, notify="none")
        big = b'{"x":"' + b"y" * 400000 + b'"}'
        got = [await l.run(h, t, big) for _ in range(2)]
        r = await l.call(h, t, big, status=None)
        assert r.status_code in (202, 429)
        if r.status_code == 429:
            await l.post("/webhooks/events/resolve", id=got[0]["id"], outcome="failed")
        await l.hub.wait_idle(10)
        await l.post("/webhooks/events/close_failed", hook=h)
        await l.call(h, t, big)


# ---- order and waiting ----

@case("waiting")
@lab
async def a_chain_behind_an_approval_waits_quietly(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(actions=[http("a", approve=True), http("b", depends_on=["a"]), http("c", depends_on=["b"])])
        e = await l.run(h, t)
        await asyncio.sleep(1)
        e = await l.event(e["id"])
        assert e["status"] == "waiting" and len(e["attempts"]) <= 2 and not l.requests
        await l.post("/webhooks/events/approve", id=e["id"], action="a", decision="approve")
        await go(l)
        assert (await l.event(e["id"]))["status"] == "done" and hosts(l) == ["a", "b", "c"]


@case("waiting")
@lab
async def a_step_behind_a_resend_waits_quietly(folder):
    async with Lab(folder, now=T0) as l:
        codes = answers(l, a=429)
        h, t = await l.hook(actions=[http("a"), http("b", depends_on=["a"])])
        e = await l.run(h, t)
        await asyncio.sleep(0.6)
        e = await l.event(e["id"])
        assert e["status"] == "queued" and len(e["attempts"]) <= 2 and hosts(l) == ["a"]
        codes.clear()
        await go(l, 100)
        assert (await l.event(e["id"]))["status"] == "done" and hosts(l) == ["a", "a", "b"]


@case("waiting")
@lab
async def approval_is_asked_while_another_waits_to_resend(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, busy=429)
        h, t = await l.hook(actions=[http("busy"), http("ap", approve=True)])
        e = await l.run(h, t)
        assert e["status"] == "queued" and [s["key"] for s in l.sent] == [f"wha:{e['id']}:ap"]
        await l.post("/webhooks/events/approve", id=e["id"], action="ap", decision="approve")
        await l.hub.wait_idle(10)
        assert hosts(l) == ["busy", "ap"]  # at once, the clock did not move


@case("waiting")
@lab
async def behind_a_held_and_a_failed_one(folder):
    async with Lab(folder) as l:
        answers(l, bad=400)
        h, t = await l.hook(actions=[http("held", approve=True), http("bad"), http("last", depends_on=["held", "bad"])])
        e = await l.run(h, t)
        assert states(e)["held"] == "approval"
        await l.post("/webhooks/events/approve", id=e["id"], action="held", decision="approve")
        await go(l)
        assert states(await l.event(e["id"])) == {"held": "completed", "bad": "failed", "last": "cancelled"} and hosts(l) == ["bad", "held"]


@case("waiting")
@lab
async def one_broken_delivery_does_not_stop_its_sibling(folder):
    async with Lab(folder) as l:
        l.tool_answer = lambda args: 1 / 0
        h, t = await l.hook(actions=[{"id": "t", "kind": "tool", "tool": "add_row", "args": {}, "approve": False}, http()])
        assert states(await l.run(h, t)) == {"t": "unknown", "crm": "completed"}


@case("waiting")
@lab
async def a_webhook_deleted_midway_sends_no_more(folder):
    async with Lab(folder) as l:
        async def reply(request):
            l.requests.append(request)
            if len(l.requests) == 1:
                await l.post("/webhooks/delete", id=h)
            return httpx.Response(200)
        l.hub.attach(transport=httpx.MockTransport(reply))
        h, t = await l.hook(actions=[http("a"), http("b", depends_on=["a"])])
        await l.call(h, t)
        await l.hub.wait_idle(10)
        assert hosts(l) == ["a"]


@case("waiting")
@lab
async def ai_plugins_take_ai_places_only(folder):
    gate, ran = threading.Event(), []

    def find(brain, plugin, name):
        def call(envelope, ctx):
            ran.append(plugin)
            gate.wait(20)
            return {"status": "completed"}
        return {"call": call, "uses_ai": True}
    async with Lab(folder, plugin_handler=find) as l:
        for n in range(8):
            await l.call(*await l.hook(actions=[{**PLUG, "plugin": f"p{n}", "allow_ai": True}]))
        await asyncio.sleep(0.4)
        h, t = await l.hook(actions=[http()])
        out = await l.call(h, t)
        for _ in range(40):
            await asyncio.sleep(0.05)
            if l.requests:
                break
        busy = len(ran)
        gate.set()
        await l.hub.wait_idle(20)
        assert busy <= 4 and hosts(l) == ["crm"] and (await l.event(out["event_id"]))["status"] == "done"


# ---- keys ----

@case("keys")
@lab
async def the_order_key_belongs_to_one_webhook_and_ends(folder):
    async with Lab(folder, now=T0) as l:
        rules = {"dedup": {"business_paths": ["shop", "id", "status"], "ttl_s": 3600, "missing": "quarantine"}}
        (a, ta), (b, tb) = await l.hook(rules=rules), await l.hook(rules=rules)
        one = {"shop": 1, "id": 7, "status": 1}
        assert [(await l.run(h, t, doc))["status"] for h, t, doc in (
            (a, ta, one), (a, ta, one), (b, tb, one), (a, ta, {**one, "id": "7"}), (a, ta, {**one, "status": 2}), (a, ta, {"shop": 1}))] == [
            "done", "duplicate", "done", "done", "done", "invalid"]
        l.now += 3601
        assert (await l.run(a, ta, one))["status"] == "done"


@case("keys")
@lab
async def a_waiting_event_keeps_its_ended_key(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, crm=429)
        h, t = await l.hook(actions=[http()], rules={"dedup": {"business_paths": ["id"], "ttl_s": 60}}, retry={"delays_s": [600]})
        first = await l.run(h, t)
        l.now += 120
        journal.clean(l.hub.store, l.now)
        assert first["status"] == "queued" and (await l.run(h, t))["reasons"] == ["duplicate_of:" + first["id"]]


@case("keys")
@lab
async def deleting_what_may_have_acted_keeps_its_keys(folder):
    async with Lab(folder) as l:
        answers(l, bad=400)

        async def again(status, **more):
            h, t = await l.hook(rules=ORDER_KEY, **more)
            e = await l.run(h, t, key="k1")
            assert e["status"] == status
            await l.post("/webhooks/events/delete", id=e["id"])
            first = (await l.call(h, t, key="k1", status=None)).status_code
            await l.hub.wait_idle(10)
            return first, (await l.run(h, t, key="k2"))["status"]
        assert await again("failed", actions=[http(), http("bad")]) == (200, "duplicate") and hosts(l).count("crm") == 1
        l.ai_answer = ("", "engine broke")
        assert await again("failed") == (200, "duplicate") and len(l.ai) == 1
        assert (await again("failed", actions=[http("bad")]))[0] == 202  # refused for certain: the sender may try again


# ---- notices ----

@case("notices")
@lab
async def quarantined_orders_among_good_ones(folder):
    async with Lab(folder, now=T0) as l:
        for notify in ("errors_only", "all"):
            l.sent.clear()
            h, t = await l.hook(notify=notify, rules=NEEDS_ID, limits={"burst": 100})
            got = []
            for n in range(6):
                got.append(await l.run(h, t, {"x": n}))
                if notify == "errors_only":
                    await l.run(h, t, {"id": n})
            assert [s["viec"]["status"] for s in l.sent] == ["invalid"], notify
        l.now += 8 * DAY
        journal.clean(l.hub.store, l.now)
        assert all([(await l.event(e["id"]))["payload"] for e in got])


@case("notices")
@lab
async def two_quarantines_at_once_are_one_notice(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(notify="errors_only", rules=NEEDS_ID)
        await l.post("/webhooks/pause", id=h, paused=True)
        await asyncio.gather(*(l.call(h, t, {"x": n}) for n in range(8)))
        await l.post("/webhooks/pause", id=h, paused=False)
        await go(l)
        assert len(l.sent) == 1


@case("notices")
@lab
async def a_notice_that_could_not_be_stored_comes_later(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(notify="errors_only", rules=NEEDS_ID)
        with l.hub.store.tx() as con:
            con.execute("CREATE TRIGGER stop BEFORE INSERT ON notifications BEGIN SELECT RAISE(ABORT,'no'); END")
        await l.call(h, t, {"x": 1})
        await asyncio.sleep(0.5)
        assert not l.sent
        with l.hub.store.tx() as con:
            con.execute("DROP TRIGGER stop")
        for _ in range(5):
            await go(l, 120)
        assert [s["viec"]["status"] for s in l.sent] == ["invalid"]


@case("notices")
@lab
async def a_restart_does_not_repeat_the_summary(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(notify="daily_digest")
        await l.run(h, t)
        for _ in range(5):
            await go(l, 6 * 3600)
        said = len(l.sent)
        at = l.now + 60
    async with Lab(folder, now=at) as l:
        await asyncio.sleep(0.2)
        await go(l)
        assert said == 1 and not l.sent


@case("notices")
@lab
async def no_ai_means_no_ai(folder):
    got = []
    async with Lab(folder, now=T0, incident=got.append, plugin_handler=lambda *_: {"call": lambda e, c: {"status": "permanent_error"}}) as l:
        answers(l, bad=400)
        for notify in ("all", "daily_digest"):
            h, t = await l.hook(actions=[http(), http("bad"), PLUG], notify=notify, ai_per_hour=0)
            assert (await l.run(h, t))["status"] == "failed"
        for _ in range(5):
            await go(l, 6 * 3600)
        assert not l.ai and not l.sql("SELECT 1 FROM ai_runs") and not got and len(l.sent) == 2


# ---- the log ----

@case("cleaning")
@lab
async def cleaning_leaves_what_is_not_finished(folder):
    async with Lab(folder, now=T0) as l:
        codes = answers(l, lost=500, shut=401, crm=200)
        ids = {}
        for name in ("lost", "shut"):
            ids[name] = (await l.run(*await l.hook(actions=[http(name)], retention_days=1)))["id"]
        ids["held"] = (await l.run(*await l.hook(actions=[http(approve=True)], retention_days=1)))["id"]
        h, t = await l.hook(retention_days=1)
        await l.post("/webhooks/pause", id=h, paused=True)
        ids["paused"] = (await l.call(h, t))["event_id"]
        gone, t = await l.hook()
        await l.post("/webhooks/pause", id=gone, paused=True)
        dropped = (await l.call(gone, t))["event_id"]
        await l.post("/webhooks/delete", id=gone)
        await go(l)
        l.now += 10 * DAY
        journal.clean(l.hub.store, l.now)
        for name, event_id in ids.items():
            assert (await l.event(event_id))["payload"], name
        l.now += 400 * DAY
        journal.clean(l.hub.store, l.now)
        await l.get("/webhooks/events/" + dropped, 404)  # no customer data left of a deleted webhook
        assert codes


@case("cleaning")
@lab
async def skipped_events_do_not_push_out_quarantined_ones(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook(notify="none", rules={**NEEDS_ID, "filter": {"path": "id", "op": "eq", "value": 1}})
        bad = await l.run(h, t, {"x": 1})
        for n in range(2, 6):
            l.now += 1
            await l.run(h, t, {"id": n})
        old, journal.MAX_ROWS_PER_HOOK = journal.MAX_ROWS_PER_HOOK, 2
        try:
            l.now += 2 * DAY
            journal.clean(l.hub.store, l.now)
            await l.event(bad["id"])
        finally:
            journal.MAX_ROWS_PER_HOOK = old


@case("masking")
@lab
async def the_order_reference_is_masked_when_it_is_a_person(folder):
    async with Lab(folder) as l:
        for path, body, private in (("customer.name", {"customer": {"name": "Lan Hoa"}}, "Lan Hoa"), ("email", {"email": "lan.hoa@a.vn"}, "lan.hoa@a.vn")):
            h, t = await l.hook(rules={"correlation": path})
            e = await l.run(h, t, body)
            seen = json.dumps([e, await l.get("/webhooks/events", hook=h), await l.post("/webhooks/simulate", id=h, event=e["id"])], ensure_ascii=False)
            assert private not in seen
            for kind in ("csv", "jsonl"):
                assert private not in (await l.http.get("/webhooks/events/export", params={"hook": h, "format": kind, "body": "1"})).text


HIDDEN = {
    "tel1": "0912345678", "telno": "0912345678", "telefono": "0912345678", "ma_so_thue": "0312345678", "bank_account": "19012345", "account_number": "19012345",
    "nationalId": "079123456789", "identityNumber": "079123456789", "idCard": "079123456789", "so_cccd": "079123456789", "whatsapp": "84912345678",
    "so_giay_to": "B1234567", "so_dien_thoai": "0912345678", "dob": "1990-02-03", "ten_khach_hang": "Hoa Mai", "nguoi_nhan": "Hoa Mai", "recipient": "Hoa Mai",
    "buyer": {"full": "Hoa Mai", "tax_code": "0312345678", "postcode": "70000"}, "customer": {"full": "Hoa Mai", "dob": "1990-02-03"},
    "contact": {"number": "0912345678"}, "custom_fields": [{"name": "CCCD", "value": "079123456789"}, {"name": "STK", "value": "19012345"}],
    "phones": [{"value": "0912345678"}], "bank": {"account": "19012345", "owner": "Hoa Mai"}, "order_title": "for Hoa Mai", "created_by": "Hoa Mai",
    "card": {"exp_year": 2031}, "fb_id": "7788990011", "conversation_id": "7788990011_22", "status_reason": "Hoa Mai refused", "client_reference_id": "hoa-mai-1",
    "hosted_invoice_url": "https://pay.vn/i/abc", "order_status_url": "https://pay.vn/i/abc", "time_send": "call Hoa Mai at 9",
    "items": [{"name": "\u00c1o", "destination_location": {"name": "Hoa Mai"}, "customer": "Hoa Mai"}], "shipping_address": {"lat": 10.7765, "lng": 106.7009},
    "creator": {"id": "abafe6f1-1708-4eda"}, "editor_id": "abafe6f1-1708-4eda",
    "assigning_seller_id": "abafe6f1-1708-4eda",
}
SHOWN = {"id": 1206, "shop_id": 7, "status": 4, "inserted_at": "2026-12-05T08:41:12", "total_price": 285000, "shipping_fee": 25000,
         "bill_total": 5, "total_orders": 3, "shippingCost": 30000, "bank_fee": 1100, "order_number": 1001,
         "items": [{"name": "\u00c1o", "sku": "A-1", "quantity": 2, "price": 5}]}


@case("masking")
def private_cells_are_hidden_and_order_cells_are_not():
    out = json.dumps(Masker().document(HIDDEN), ensure_ascii=False)
    for word in ("0912345678", "0312345678", "19012345", "079123456789", "84912345678", "B1234567", "1990", "Hoa Mai", "70000", "2031", "7788990011",
                 "pay.vn/i", "10.7765", "106.7009", "abafe6f1", "4eda"):
        assert word not in out, word
    assert Masker().document(SHOWN) == SHOWN


# ---- tools ----

@case("tools")
@lab
async def what_a_tool_receives(folder):
    async with Lab(folder) as l:
        args = {"all": "{{payload}}", "q": "{{payload.q}}", "n": "{{payload.n}}", "deep": {"list": ["{{payload.o}}", "x {{payload.q}}"]}, "say": "{{payload.o}}!"}
        h, t = await l.hook(target="tool", tool="add_row", tool_args=args, level="suggest", ai_per_hour=0)
        doc = {"q": '"}] {{payload.n}}', "n": 7, "o": {"a": 1}}
        l.tool_answer = "row 5"
        e = await l.run(h, t, doc)
        assert l.calls == [("", "suggest", "add_row", {"all": doc, "q": doc["q"], "n": 7, "deep": {"list": [{"a": 1}, "x " + doc["q"]]}, "say": '{"a":1}!'})]
        assert e["result"] == "row 5" and not l.ai and not l.sql("SELECT 1 FROM ai_runs")
        shown = (await l.get("/webhooks"))["hooks"][0]
        assert (shown["target"], shown["tool"], shown["tool_args"]) == ("tool", "add_row", args)
        await l.post("/webhooks", 400, target="tool", tool="add_row", tool_args="{not json")
        await l.post("/webhooks/update", id=h, target="task", text="Do it")  # back to a written job: held by the AI budget the tool ignored
        e = await l.run(h, t, doc)
        assert e["status"] == "blocked" and not l.ai
        await l.post("/webhooks/update", id=h, ai_per_hour=5)
        await go(l)
        assert len(l.ai) == 1 and len(l.calls) == 1


@case("tools")
@lab
async def a_tool_must_exist_at_the_chosen_level(folder):
    def tools(brain, level):
        return [{"name": "read"}] + ([{"name": "write"}] if level != "suggest" else [])
    async with Lab(folder, list_tools=tools) as l:
        await l.post("/webhooks", 400, target="tool", tool="write", level="suggest")
        h, _ = await l.hook(target="tool", tool="write", level="auto")
        await l.post("/webhooks/update", 400, id=h, level="suggest")
        await l.hook(target="tool", tool="read", level="suggest")
        assert [t["name"] for t in (await l.get("/webhooks/tools", level="suggest"))["tools"]] == ["read"]


# ---- after a crash, and going back ----

@case("settings")
@lab
async def unreadable_settings_hold_one_webhook_only(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook()
        other, t2 = await l.hook()
        await l.post("/webhooks/pause", id=h, paused=True)
        e = await l.call(h, t)
        kept = l.sql("SELECT config FROM hooks WHERE id=?", (h,))[0][0]

        def write(text):
            with l.hub.store.tx() as con:
                con.execute("UPDATE hooks SET config=?, paused=0 WHERE id=?", (text, h))
        write("{broken")
        await go(l, 5)
        r = await l.call(h, t, status=None)
        assert r.status_code == 503 and int(r.headers["retry-after"]) > 0 and len(l.sql("SELECT 1 FROM events")) == 1 and not l.ai
        assert (await l.event(e["event_id"]))["status"] == "queued"  # accepted before, so it waits
        await l.hook()
        assert (await l.run(other, t2))["status"] == "done" and len((await l.get("/webhooks"))["hooks"]) == 3
        write(kept)
        for _ in range(3):
            await go(l, 400)
        assert (await l.event(e["event_id"]))["status"] == "done"


@case("cleaning")
@lab
async def a_failed_order_with_a_live_key_is_kept(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, bad=400)
        h, t = await l.hook(rules={"dedup": {"business_paths": ["id"], "ttl_s": 90 * DAY}}, actions=[http("bad")], retention_days=1)
        e = await l.run(h, t)
        l.now += 40 * DAY
        journal.clean(l.hub.store, l.now)
        await l.post("/webhooks/events/retry", id=e["id"])  # the key still turns copies away, so the owner needs this one


@case("settings")
@lab
async def a_webhook_put_back_under_its_id_works(folder):
    async with Lab(folder, now=T0) as l:
        h, t = await l.hook()
        names = [c[1] for c in l.sql("PRAGMA table_info(hooks)")]
        row = tuple(l.sql("SELECT * FROM hooks")[0])
        await l.post("/webhooks/delete", id=h)
        with l.hub.store.tx() as con:
            con.execute(f"INSERT INTO hooks({','.join(names)}) VALUES({','.join('?' * len(row))})", row)
        assert (await l.run(h, t))["status"] == "done" and len(l.ai) == 1


@case("crash")
@lab
async def a_lost_plugin_call_is_repeated_under_the_same_id(folder):
    jobs = {}

    def save(envelope, ctx):
        jobs.setdefault(envelope["delivery_id"], f"job-{len(jobs) + 1}")
        return {"status": "completed", "ref": jobs[envelope["delivery_id"]]}
    async with Lab(folder, now=T0, plugin_handler=lambda *_: {"call": save, "idempotent": True}) as l:
        h, t = await l.hook(actions=[{**PLUG, "retry_safety": "idempotent"}])
        e = await l.run(h, t)
        with l.hub.store.tx() as con:  # the job was taken, then the server died before writing the answer down
            con.execute("UPDATE deliveries SET status='running', receipt='{}'")
            con.execute("UPDATE events SET status='running', lease_owner='gone:1', lease_until=1")
        l.hub.ledger.recover()
        await go(l, 100)
        e = await l.event(e["id"])
        assert e["status"] == "done" and len(jobs) == 1 and e["branches"][0]["receipt"]["ref"] == "job-1"


@case("crash")
@lab
async def waiting_behind_stuck_calls_ends(folder):
    gate, calls = threading.Event(), []

    def call(envelope, ctx):
        calls.append(1)
        gate.wait(30)
        return {"status": "completed"}
    async with Lab(folder, now=T0, plugin_handler=lambda *_: {"call": call}) as l:
        l.hub.plugin_seconds = 0.3
        for _ in range(6):
            await l.call(*await l.hook(actions=[PLUG], retry={"deadline_h": 1}))
        await go(l)
        for _ in range(6):
            await go(l, 1300)
        found = [b["status"] for i in (await l.get("/webhooks/events"))["items"] for b in (await l.event(i["id"]))["branches"]]
        gate.set()
        assert sorted(found) == ["failed"] * 2 + ["unknown"] * 4 and len(calls) == 4  # never sent, so surely not done


@case("rollback")
@lab
async def what_the_older_version_may_run(folder):
    from webhook_rollback import rollback
    rules = {"filter": {"path": "$.status", "op": "eq", "value": 1}, **ORDER_KEY}
    ai = {"id": "ai", "kind": "ai"}
    async with Lab(folder) as l:
        for name, more in {"when": {"when": {"path": "$.a", "op": "exists"}}, "ask": {"approve": True}, "plain": {"approve": False}}.items():
            await l.hook(name=name, actions=[{**ai, **more}])
        h, t = await l.hook(name="rules", rules=rules, actions=[http()])
        await l.post("/webhooks/pause", id=h, paused=True)
        skip, order = await l.call(h, t, {"id": 1, "status": 4}), await l.call(h, t, {"id": 2, "status": 1})
    rollback(folder)
    with open(os.path.join(folder, "webhooks.json"), encoding="utf-8") as f:
        assert {x["name"]: x["enabled"] for x in json.load(f)["hooks"]} == {"when": False, "ask": False, "plain": True, "rules": False}
    async with Lab(folder) as l:
        await l.post("/webhooks/pause", id=h, paused=False)
        await go(l)
        assert not l.requests and not l.ai  # handed over during the rollback: only the owner may run them now
        for e in (skip, order):
            assert (await l.event(e["event_id"]))["status"] == "unknown"
            await l.post("/webhooks/events/retry", id=e["event_id"])
        await go(l)
        assert [(await l.event(e["event_id"]))["status"] for e in (skip, order)] == ["filtered", "done"] and len(l.requests) == 1
        assert (await l.run(h, t, {"id": 2, "status": 1}))["status"] == "duplicate"


@case("owner")
@lab
async def a_question_can_be_closed(folder):
    async with Lab(folder, run_workflow=lambda *_: ("Send it?", "", True)) as l:
        h, t = await l.hook(target="workflow", workflow="ask")
        e = await l.run(h, t)
        await l.post("/webhooks/events/resolve", id=e["id"], outcome="done")
        assert e["status"] == "waiting" and (await l.event(e["id"]))["status"] == "done"


@case("owner")
@lab
async def a_script_can_tell_tests_and_repeats(folder):
    async with Lab(folder) as l:
        l.replies = [httpx.Response(500)] + [httpx.Response(200, json={"ok": True, "duplicate": True})] * 2
        h, t = await l.hook(actions=[{"id": "gs", "kind": "apps_script", "url": "https://script.google.com/macros/s/AKfycbx_-1/exec", "delivery_ref": "query"}])
        e = await l.run(h, t)
        await l.post("/webhooks/events/retry", id=e["id"])
        await go(l)
        await l.post("/webhooks/test", id=h, confirm=True)
        await go(l)
        first, again, test = [r.url.params for r in l.requests]
        assert first["naota_delivery"] == again["naota_delivery"] != test["naota_delivery"] and (await l.event(e["id"]))["status"] == "done"
        assert "naota_test" not in first and test["naota_test"] == "1"


@case("door")
@lab
async def the_journal_file_of_the_store_counts(folder):
    async with Lab(folder, with_runner=False) as l:
        h, t = await l.hook(limits={"body_kb": 1024})
        for _ in range(4):
            await l.call(h, t, b"x" * 300000)
        got = (await l.get("/webhooks/health"))["health"]
        assert got["used"] >= got["db_bytes"] + got["wal_bytes"] and got["wal_bytes"] > 0


# ---- plugins that call tools ----

class Tools:
    """A stand-in for the app's tool hub: remembers the level of every listing."""

    def __init__(self, monkey):
        import types
        self.levels, self.more = [], {}

        async def discover(mode, vault_root=None, **_):
            self.levels.append(mode)
            return [], {"inner": {"call": self.inner}, **{n: {"call": make(mode)} for n, make in self.more.items()}}

        async def route(table, name, args):
            return await table[name]["call"](args) if name in table else f"ERROR: tool '{name}' is not listed"
        monkey["mcp_hub"] = types.SimpleNamespace(discover_all=discover)
        monkey["mcp_client"] = types.SimpleNamespace(call_route=route)

    async def inner(self, args):
        return f"sent {args.get('text')}"


def with_tools(fn):
    def outer(folder):
        import sys
        kept = {n: sys.modules.get(n) for n in ("mcp_hub", "mcp_client")}
        try:
            asyncio.run(asyncio.wait_for(fn(folder, Tools(sys.modules)), 60))
        finally:
            for name, module in kept.items():
                sys.modules.pop(name, None) if module is None else sys.modules.update({name: module})
    outer.__name__ = fn.__name__
    return outer


def plugin_context(folder):
    import pathlib
    import plugins_host
    return plugins_host, plugins_host.PluginContext("demo", "user", pathlib.Path(folder), "/b1")


@case("plugin-tools")
@with_tools
async def a_webhook_plugin_calls_tools_at_the_lower_level(folder, tools):
    import plugin_tool_calls
    import webhook_app
    _, ctx = plugin_context(folder)

    def in_thread(envelope, c):
        return {"status": "completed", "detail": c.call_tool_sync("inner", {"text": "a"})}

    async def on_loop(envelope, c):
        return {"status": "completed", "detail": await c.call_tool("inner", {"text": "a"})}
    hub_level = {"readonly": "suggest", "safe": "auto", "full": "full"}
    rank = ["suggest", "auto", "full"]
    found = {}
    part = webhook_app.WebhookPart(plugin_handler=lambda brain, plugin, name: found)
    async with Lab(folder, plugin_handler=part._plugin_handler) as l:
        for handler in (in_thread, on_loop):
            for declared in hub_level:
                for level in rank:
                    found = {"handler": handler, "ctx": ctx, "min_mode": declared, "schema": None, "ai": False, "idempotent": True}
                    tools.levels.clear()
                    h, t = await l.hook(actions=[PLUG], level=level)
                    b = (await l.run(h, t))["branches"][0]
                    if rank.index(level) < rank.index(hub_level[declared]):
                        assert b["status"] == "blocked" and not tools.levels
                    else:
                        assert (b["status"], b["detail"], tools.levels) == ("completed", "sent a", [hub_level[declared]])
    assert await ctx.call_tool("inner", {"text": "x"}) == "sent x" and tools.levels[-1] == "suggest"  # outside any call: reading only
    assert plugin_tool_calls._RUN.get() is None


@case("plugin-tools")
@with_tools
async def a_plugin_tool_calls_other_tools_within_its_promise(folder, tools):
    import plugin_tool_calls as nested
    host, ctx = plugin_context(folder)

    async def outer(args, c):
        return await c.call_tool(args.get("name", "inner"), {"text": "hi"})
    for name, mode in (("reads", "readonly"), ("writes", "safe"), ("loops", "full")):
        ctx.register_tool(name, name, outer, min_mode=mode)
    reads, writes, loops = ctx._tools

    async def use(tool, level, **args):
        tools.levels.clear()
        return await host._make_call(tool, ctx, level)(args)
    assert await use(reads, "full") == "sent hi" and tools.levels == ["suggest"]
    await use(writes, "full")
    assert tools.levels == ["auto"]
    await use(writes, "suggest")
    assert not tools.levels  # refused before anything inside runs
    assert await use(reads, "suggest") == "sent hi" and tools.levels == ["suggest"]
    assert await use(reads, "gated") == "sent hi" and tools.levels == ["suggest"]
    for name in ("not_there", "naota_run_tool"):
        assert (await use(reads, "full", name=name)).startswith("ERROR")
    tools.more["loops"] = lambda mode: host._make_call(loops, ctx, mode)
    out = await use(loops, "full", name="loops")
    assert out == "sent hi"
    loops_again = lambda mode: (lambda args: host._make_call(loops, ctx, mode)({"name": "loops"}))  # noqa: E731
    tools.more["loops"] = loops_again
    assert "nested" in await use(loops, "full", name="loops") and len(tools.levels) < 20
    for declared, want in (("full", "gated"), ("safe", "suggest"), ("readonly", "suggest")):  # a gated step keeps its gate
        token = nested.bind("gated", declared)
        tools.levels.clear()
        assert await nested.call("inner", {"text": "g"}, "/b1") == "sent g" and tools.levels == [want]
        if declared == "full":
            deeper = nested.bind("full", "full")
            await nested.call("inner", {}, "/b1")
            assert tools.levels[-1] == "gated"
            nested.reset(deeper)
        nested.reset(token)


@case("plugin-tools")
@with_tools
async def inside_a_model_turn_the_plugin_reads_the_plain_answer(folder, tools):
    import time

    import result_shaping
    import send_receipt
    import turn_context
    host, ctx = plugin_context(folder)
    readers, raw = [], '{"success": true, "messageId": "m-1"}'

    async def send(args):
        readers.append(result_shaping.who_reads())
        return raw
    tools.inner = send_receipt.wrap(send, "inner")

    async def outer(args, c):
        return await c.call_tool("inner", {})
    ctx.register_tool("writes", "w", outer, min_mode="safe")
    started = time.time()
    token = turn_context.bind(dict(turn_context.make("zalo_personal", "u1", "private", "c1"), bot_id="bot1"))
    try:
        with result_shaping.read_by(result_shaping.AI):
            out = await host._make_call(ctx._tools[0], ctx, "full")({})
            assert result_shaping.who_reads() == result_shaping.AI
    finally:
        turn_context.reset(token)
    assert out == raw and readers == [result_shaping.SOFTWARE] and send_receipt.take("bot1", "c1", started) == []


@case("login")
def the_real_app_keeps_strangers_out(folder):
    import subprocess
    import sys
    code = """
import asyncio, os, sys
import httpx, main, webhook_app
async def go():
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=main.app), base_url="http://127.0.0.1:8000") as c:
        for method, path, _ in webhook_app.ADDRESSES:
            r = await c.request(method, path.format(hook_id="wh_none", event_id="ev_none"), json={} if method == "POST" else None)
            print(r.status_code, path)
asyncio.run(go())
assert "/hooks/" in main._AUTH_PUBLIC_PREFIX and not any("/webhooks".startswith(p) for p in main._AUTH_PUBLIC_PREFIX)
assert "webhook" in main._WORKFLOW_UNATTENDED_SOURCES
sys.stdout.flush()
os._exit(0)
"""
    server = os.path.join(os.path.dirname(os.path.abspath(webhook_testkit.__file__)), "..", "..", "server")
    env = {**os.environ, "NAOTA_STATE_DIR": folder, "NAOTA_REQUIRE_LOGIN": "1", "NAOTA_NO_REAL_JUDGE_ENGINE": "1", "PYTHONPATH": server}
    done = subprocess.run([sys.executable, "-B", "-X", "utf8", "-c", code], env=env, capture_output=True, text=True, encoding="utf-8", timeout=180)
    lines = [line.split() for line in done.stdout.splitlines() if " /hooks/" in line or " /webhooks" in line]
    assert done.returncode == 0 and len(lines) > 20, done.stderr[-800:]
    assert all(code in ("401", "403") for code, _ in lines)



if __name__ == "__main__":
    run()
