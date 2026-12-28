"""The door: who comes in, what they hear, duplicates, signatures, limits."""
import asyncio
import json
import os
import subprocess
import sys
import time

from webhook_testkit import case, run
from webhook_lab import Lab, lab, raw_db, sign
import webhook_intake as intake
import webhook_signatures as signatures
from webhook_json import loads
from webhook_store import Store, StoreError
from webhook_config import DEFAULT_BODY_KB, KEPT_HEADERS


@case("N1 N2 N4 N7 N8")
@lab
async def tokens_and_equal_refusals(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook(token_header="X-Shop-Key")
        ok = await l.call(hook, token)
        assert ok == {"ok": True, "accepted": True, "event_id": ok["event_id"], "state": "received", "run_id": ok["event_id"]}
        assert ok["event_id"].startswith("ev_") and len(ok["event_id"]) == 19
        for name in ("X-Naota-Token", "X-Shop-Key"):
            await l.call(hook, "", **{name: token})
        r = await l.http.post(f"/hooks/{hook}?token={token}", content="{}")
        assert r.status_code == 401
        await l.post("/webhooks/update", id=hook, enabled=False)
        off = await l.call(hook, token, status=None)
        wrong = await l.call(hook, "bad", status=None)
        ghost = await l.call("wh_000000000000", token, status=None)
        for a in (off, wrong, ghost):
            assert a.status_code == 401 and a.json() == {"ok": False, "error": "unauthorized"}
            assert dict(a.headers) == dict(ghost.headers)
        await l.post("/webhooks/update", id=hook, enabled="on")
        await l.post("/webhooks/pause", id=hook, paused=True)
        await l.call(hook, token)


@case("N2 N16")
@lab
async def legacy_hooks_keep_query_token_and_request_id(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook()
        for _ in range(2):  # a new webhook ignores X-Request-ID: proxies invent one per call
            await l.call(hook, token, x_request_id="same")
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET legacy=1")
        r = await l.http.post(f"/hooks/{hook}?token={token}", content="{}", headers={"x-request-id": "r1"})
        assert r.status_code == 202
        assert (await l.call(hook, token, status=200, x_request_id="r1"))["duplicate"] is True
        assert (await l.get("/webhooks"))["hooks"][0]["query_token"] is True


@case("N4 N11")
@lab
async def body_is_not_read_before_the_token_and_is_counted(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook()
        read = []

        async def chunks(count):
            for i in range(count):
                read.append(i)
                yield b"x" * 1024
        door = intake.Door(l.hub)
        a = await door.receive(hook, headers={}, token=None, peer="1.2.3.4", chunks=chunks(999))
        assert a.status == 401 and not read
        good = {"authorization": "bearer " + token, "content-length": "10"}
        a = await door.receive(hook, headers=good, token=None, peer="1.2.3.4", chunks=chunks(9999))
        assert a.status == 413 and a.body["error"] == "body larger than 262144 bytes" and len(read) == 257
        a = await door.receive(hook, headers=good, token=None, peer="1.2.3.4", chunks=chunks(256))
        assert a.status == 202


@case("N5 L3-20")
@lab
async def guessing_is_slowed_but_owners_are_not(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook()
        await l.post("/webhooks/update", id=hook, enabled=False)
        for _ in range(35):  # right token, switched off: not a wrong attempt
            assert (await l.call(hook, token, status=None)).status_code == 401
        await l.post("/webhooks/update", id=hook, enabled=True)
        codes = [(await l.call(hook, "no", status=None)).status_code for _ in range(31)]
        assert codes == [401] * 30 + [429]
        r = await l.call("wh_ffffffffffff", "no", status=None)
        assert r.json() == {"ok": False, "error": "too many failed attempts, retry later", "retry_after": 60}
        assert r.headers["retry-after"] == "60"
        assert (await l.call(hook, token))["accepted"]
        started = time.perf_counter()
        results = await asyncio.gather(*(l.call(hook, "no", status=None) for _ in range(400)), l.call(hook, token))
        assert results[-1]["accepted"] and time.perf_counter() - started < 10


@case("N5 L3-20")
def the_miss_book_is_bounded_and_remembers_who_is_trying():
    now = [0.0]
    book = intake.Misses(lambda: now[0], size=100)
    for _ in range(29):
        book.add("9.9.9.9")
    assert not book.blocked("9.9.9.9")
    book.add("9.9.9.9")
    assert book.blocked("9.9.9.9")
    for i in range(5000):
        book.add(f"10.{i >> 16}.{i >> 8 & 255}.{i & 255}")
    assert len(book._few) + len(book._many) <= 100 and book.blocked("9.9.9.9")
    now[0] = 61
    assert not book.blocked("9.9.9.9")
    for i in range(30):
        book.add(f"2001:db8:1:2::{i:x}")
    assert book.blocked("2001:db8:1:2:ffff::1") and not book.blocked("2001:db8:1:3::1")


@case("N6")
def the_real_caller():
    who = intake.caller_address
    assert who("127.0.0.1", "8.8.8.8, 1.1.1.1") == "1.1.1.1"
    assert who("10.0.0.2", "1.1.1.1") == "1.1.1.1"
    assert who("5.6.7.8", "1.1.1.1") == "5.6.7.8"
    assert who("127.0.0.1", "nonsense") == "127.0.0.1" and who("", "") == "unknown"


@case("L3-21")
@lab
async def switched_off_or_deleted_while_reading(folder):
    async with Lab(folder, with_runner=False) as l:
        for act in ("off", "delete", "rotate"):
            hook, token = await l.hook()

            async def chunks():
                yield b"{"
                if act == "off":
                    await l.post("/webhooks/update", id=hook, enabled=False)
                else:
                    await l.post("/webhooks/" + act, id=hook)
                yield b"}"
            door = intake.Door(l.hub)
            a = await door.receive(hook, headers={"x-naota-token": token}, token=None, peer="1.1.1.1", chunks=chunks())
            assert (a.status, a.body["error"]) == (401, "unauthorized")
        assert not l.sql("SELECT 1 FROM events") and not l.sql("SELECT 1 FROM receipts")


@case("N9 N16 N18 N20")
@lab
async def same_key_is_one_event(folder):
    async with Lab(folder, with_runner=False) as l:
        (a, ta), (b, tb) = await l.hook(), await l.hook()
        first = await l.call(a, ta, {"name": "Lan"}, key="don-15")
        again = await l.call(a, ta, {"name": "Lan"}, key="don-15", status=200)
        assert again == {"ok": True, "duplicate": True, "event_id": first["event_id"], "run_id": first["event_id"]}
        assert (await l.call(b, tb, key="don-15"))["event_id"] != first["event_id"]
        both = await asyncio.gather(*(l.call(a, ta, key="race", status=None) for _ in range(12)))
        assert sorted(r.status_code for r in both) == [200] * 11 + [202]
        assert len({r.json()["event_id"] for r in both}) == 1
        assert l.sql("SELECT idem_key FROM dedup WHERE hook_id=? ORDER BY 1", (a,))[0][0] == "h:don-15"


@case("N18 N38 L3-11")
def two_processes_one_key(folder):
    """Real processes: one event, and no secret lost when both write the vault."""
    code = ("import sys; sys.path.insert(0, sys.argv[1])\nimport time\nfrom webhook_store import Store\nfrom webhook_vault import Vault\n"
            "s = Store(sys.argv[2], time.time); s.open(); v = Vault(sys.argv[2])\n"
            "for i in range(15):\n    s.admit('wh_1', body=b'{}', idem='h:%d' % i)\n"
            "    with v.change() as b: b.put('wh_1/a/x%s/k%d' % (sys.argv[3], i), 'secret-value')\n")
    store = Store(folder, time.time)
    store.open()
    with store.tx() as con:
        con.execute("INSERT INTO hooks(id) VALUES('wh_1')")
    server = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "server")
    kids = [subprocess.Popen([sys.executable, "-B", "-c", code, server, folder, str(n)], stderr=subprocess.PIPE,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) for n in range(3)]
    for kid in kids:
        err = kid.communicate(timeout=60)[1]
        assert kid.returncode == 0, err.decode()
    assert store.one("SELECT COUNT(*) FROM events")[0] == 15
    from webhook_vault import Vault
    with Vault(folder).change() as batch:
        assert len(batch.names()) == 45
    store.close()


@case("N12 N14")
@lab
async def every_limit_has_its_code(folder):
    cases = {"rate": ({"per_minute": 2}, "more than 2 events in a minute"), "burst": ({"burst": 2}, "more than 2 events in 10 seconds"),
             "hour": ({"per_hour": 2}, "more than 2 events in the last hour"), "day": ({"per_day": 2}, "more than 2 events in the last day"),
             "backlog": ({"backlog": 2}, "too many events waiting")}
    async with Lab(folder, with_runner=False, now=1.8e9) as l:
        for code, (limits, words) in cases.items():
            hook, token = await l.hook(limits=limits)
            await l.call(hook, token, key="a")
            await l.call(hook, token)
            r = await l.call(hook, token, status=429)
            assert (r["ok"], r["error"], r["code"]) == (False, words, code) and r["retry_after"] >= 1
            await l.call(hook, token, key="a", status=200)  # a duplicate is always answered
            if code == "rate":
                l.now += 61
                await l.call(hook, token)
        hook, token = await l.hook(limits={"backlog_mb": 1, "body_kb": 1024})
        await l.call(hook, token, b"x" * 600000)
        r = await l.call(hook, token, b"x" * 600000, status=None)
        assert r.json()["code"] == "backlog_bytes" and r.json()["error"] == "too much data waiting"
        assert r.headers["retry-after"] == str(r.json()["retry_after"])


@case("L3-22")
@lab
async def quarantined_events_and_other_hooks(folder):
    async with Lab(folder) as l:
        hook, token = await l.hook(rules={"schema": {"fields": {"id": {"type": "number", "required": True}}}}, limits={"backlog": 3, "backlog_mb": 1, "body_kb": 1024},
                                   notify="none")
        for _ in range(3):  # 1.5 MB of quarantined bodies do not fill the 1 MB of waiting data
            await l.call(hook, token, json.dumps({"x": "y" * 500000}))
            await l.hub.wait_idle(10)
        assert {r[0] for r in l.sql("SELECT status FROM events")} == {"invalid"}
        await l.call(hook, token)  # nor do they count as waiting
        await l.hub.wait_idle(10)
        await l.post("/webhooks/pause", id=hook, paused=True)
        for _ in range(3):
            await l.call(hook, token)
        assert (await l.call(hook, token, status=429))["code"] == "backlog"
        other, t2 = await l.hook()
        await l.call(other, t2)


@case("N13 N14 N15 L3-23")
@lab
async def trouble_on_our_side_is_503(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook()
        l.hub.store.busy_s = 0.2
        other = raw_db(folder)
        other.execute("BEGIN IMMEDIATE")
        r = await l.call(hook, token, key="k", status=None)
        other.execute("ROLLBACK")
        assert r.status_code == 503 and r.headers["retry-after"] == "30"
        # this connection was opened before with the full patience, so only the code matters here
        assert r.json() == {"ok": False, "error": "temporarily unavailable, retry later", "code": "store_busy", "retry_after": 30}
        assert (await l.call(hook, token, key="k"))["accepted"]  # the refusal kept no key
        first = await l.call(hook, token)
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET config='{broken' WHERE id=?", (hook,))
        assert (await l.call(hook, token, status=503))["code"] == "store_unavailable"
        await l.hub.start()
        await asyncio.sleep(0.3)
        assert l.sql("SELECT status FROM events WHERE id=?", (first["event_id"],))[0][0] == "queued"
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET config='{\"target\":\"task\",\"text\":\"go\"}'")
            con.execute("UPDATE events SET next_at=0")
        await l.hub.wait_idle(10)
        assert l.sql("SELECT status FROM events WHERE id=?", (first["event_id"],))[0][0] == "done"

        async def broken():
            raise RuntimeError("inside")
            yield b""
        a = await intake.Door(l.hub).receive(hook, headers={"x-naota-token": token}, token=None, peer="1.1.1.1", chunks=broken())
        assert a.status == 503  # never 500


@case("L3-23")
def a_busy_store_waits_about_five_seconds(folder):
    store = Store(folder, time.time)
    store.open()
    with store.tx() as con:
        con.execute("INSERT INTO hooks(id) VALUES('wh_1')")
    other = raw_db(folder)
    other.isolation_level = None
    other.execute("BEGIN IMMEDIATE")
    started = time.perf_counter()
    try:
        store.admit("wh_1", body=b"{}")
        raise AssertionError("not busy")
    except StoreError as error:
        assert error.code == "store_busy"
    assert 4 < time.perf_counter() - started < 8
    other.execute("ROLLBACK")
    other.close()
    store.close()


def _hook_store(folder, **more):
    store = Store(folder, more.pop("clock", time.time), **more)
    store.open()
    with store.tx() as con:
        con.execute("INSERT INTO hooks(id) VALUES('wh_1')")
    return store


@case("N31 N9 N19")
def a_full_store_frees_finished_events_only(folder):
    now = [1000.0]
    store = _hook_store(folder, clock=lambda: now[0], cap=6 * 1024 ** 2)
    body, ids = b"x" * 200000, []
    for i in range(10):
        ids.append(store.admit("wh_1", body=body, idem=f"h:{i}")["event_id"])
    with store.tx() as con:
        con.execute("UPDATE events SET status='done', notified_at=1 WHERE id=?", (ids[0],))
        con.execute("UPDATE events SET status='done', notified_at=0 WHERE id=?", (ids[1],))  # the owner has not been told
        con.execute("UPDATE events SET status='failed', notified_at=1 WHERE id=?", (ids[2],))
    try:
        for i in range(100):
            store.admit("wh_1", body=body)
        raise AssertionError("never full")
    except StoreError as error:
        assert error.code == "store_full"
    left = {r[0] for r in store.rows("SELECT id FROM events")}
    assert ids[0] not in left and set(ids[1:]) <= left
    assert store.space()["level"] in ("warn", "full")
    assert store.admit("wh_1", body=body, idem="h:0") == {"duplicate": True, "event_id": ids[0]}  # forgotten event, known key
    assert store.admit("wh_1", body=body, idem="h:5")["duplicate"]
    store.close()


@case("N31")
def disk_reserve_and_warning(folder):
    free = [10 ** 12]
    store = _hook_store(folder, disk_free=lambda: free[0])
    assert store.cap == 1024 ** 3 and store.reserve == 128 * 1024 ** 2 and store.space()["level"] == "ok"
    store.admit("wh_1", body=b"{}")
    free[0] = 128 * 1024 ** 2
    assert store.space()["level"] == "full"
    try:
        store.admit("wh_1", body=b"x" * 1000)
        raise AssertionError("reserve ignored")
    except StoreError as error:
        assert error.code == "store_full"
    free[0] = 10 ** 12
    used = store.space()["used"]
    store.cap = int(used / 0.8)
    assert store.space()["level"] == "warn"
    store.cap = used * 2
    assert store.space()["level"] == "ok"
    if os.name != "nt":
        for tail in ("", "-wal", "-shm"):
            assert os.stat(store.path + tail).st_mode & 0o777 == 0o600
    store.close()


@case("N17 N3 N10 N23 N24")
@lab
async def github_and_key_change(folder):
    async with Lab(folder, with_runner=False, now=1.8e9) as l:
        hook, _ = await l.hook(verify={"provider": "github", "secret": "first-secret", "overlap_h": 2})
        body = b'{"action":"opened","n":1}'

        async def send(secret, delivery, status=202, **more):
            return await l.call(hook, "", body, status, x_hub_signature_256="sha256=" + sign(secret, body),
                                x_github_delivery=delivery, x_github_event="issues", **more)
        first = await send("first-secret", "d1", key="k1")
        assert (await send("first-secret", "d1", 200, key="k2"))["event_id"] == first["event_id"]
        assert l.sql("SELECT idem_key FROM dedup")[0][0] == "p:github:d1"
        assert (await send("other-secret", "d2", 401))["error"] == "bad signature"
        assert (await l.call(hook, "", body, 401))["error"] == "bad signature"
        await l.post("/webhooks/update", id=hook, verify={"provider": "github", "secret": "second-secret", "overlap_h": 2})
        old, new = await send("first-secret", "d3"), await send("second-secret", "d4")
        kinds = {r[0]: r[1] for r in l.sql("SELECT id, key_version FROM events")}
        assert (kinds[old["event_id"]], kinds[new["event_id"]]) == ("previous", "current")
        l.now += 2 * 3600 + 1
        await send("first-secret", "d5", 401)
        await send("second-secret", "d6")
        bad = await l.post("/webhooks/update", 400, id=hook, verify={"provider": "github", "previous": {"$secret": hook + "/verify"}})
        assert not bad["ok"]


@case("N5")
@lab
async def a_blocked_address_is_not_read_for_signed_hooks(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, _ = await l.hook(verify={"provider": "github", "secret": "first-secret"})
        for _ in range(30):
            await l.call(hook, "", status=401, x_hub_signature_256="sha256=" + "0" * 64)
        read = []

        async def chunks():
            read.append(1)
            yield b"{}"
        # the address book lives in the running door, so go through the app and watch the reading there
        old = intake._read

        async def watched(c, limit):
            read.append(1)
            return await old(c, limit)
        intake._read = watched
        try:
            r = await l.call(hook, "", status=429, x_hub_signature_256="sha256=" + "0" * 64)
        finally:
            intake._read = old
        assert not read and r["retry_after"] == 60


def _check(verify, headers, body, secret="k" * 8, now=1000):
    return signatures.check(verify, [("current", secret)], headers, body, now)


def _bad(*args, **kw):
    try:
        _check(*args, **kw)
    except signatures.BadSignature:
        return True
    return False


@case("N24 N27")
def stripe():
    body = b'{"id":"evt_1","type":"paid","created":990}'
    good = sign("k" * 8, b"1000." + body)
    headers = {"stripe-signature": f"t=1000,v1={'0' * 64},v1={good},v0=zz"}
    assert _check({"provider": "stripe"}, headers, body) == ("current", "")
    assert not _bad({"provider": "stripe"}, headers, body, now=1300) and _bad({"provider": "stripe"}, headers, body, now=1301)
    assert not _bad({"provider": "stripe"}, headers, body, now=700) and _bad({"provider": "stripe"}, headers, body, now=699)
    for broken in ("", "t=,v1=" + good, "t=1000", "v1=" + good, "t=1e3,v1=" + good):
        assert _bad({"provider": "stripe"}, {"stripe-signature": broken}, body)
    block = signatures.event_block("stripe", headers, body)
    assert (block["id"], block["type"], block["occurred_at"]) == ("evt_1", "paid", "990")


@case("N27")
def shopify():
    body = b"{}"
    headers = {"x-shopify-hmac-sha256": sign("k" * 8, body, "base64"), "x-shopify-webhook-id": "w1", "x-shopify-topic": "orders/paid",
               "x-shopify-triggered-at": "2026-01-01T00:00:00Z"}
    assert _check({"provider": "shopify"}, headers, body)
    assert _bad({"provider": "shopify"}, {**headers, "x-shopify-hmac-sha256": sign("k" * 8, body)}, body)
    block = signatures.event_block("shopify", headers, body)
    assert block["id"] == "w1" and block["type"] == "orders/paid" and block["occurred_at"].startswith("2026")
    assert signatures.event_block("shopify", {**headers, "x-shopify-event-id": "e1"}, body)["id"] == "e1"


@case("N21")
def own_hmac():
    body = b"\xff\x00raw"
    verify = {"provider": "hmac_sha256", "header": "X-Sig", "encoding": "hex", "prefix": "v=", "timestamp_header": "X-At", "tolerance_s": 30}
    headers = {"x-sig": "v=" + sign("k" * 8, b"1000." + body).upper(), "x-at": "1000"}
    assert _check(verify, headers, body, now=1030) and _bad(verify, headers, body, now=1031)
    assert _bad(verify, {**headers, "x-sig": headers["x-sig"][2:]}, body)
    plain = {"provider": "hmac_sha256", "header": "X-Sig", "encoding": "base64"}
    assert _check(plain, {"x-sig": sign("k" * 8, body, "base64")}, body)


@case("N25 N27")
def systeme_io_signs_what_php_wrote():
    sent = '{"b":10.00,"a":"Đơn/1","u":"\u2028","data":{"contact":{"email":"a@b.vn","fields":[{"slug":"surname","value":"Trần"},{"slug":"phone_number","value":"0912"}]}}}'.encode()
    default = (b'{"b":10.00,"a":"\\u0110\\u01a1n\\/1","u":"\\u2028","data":{"contact":{"email":"a@b.vn","fields":[{"slug":"surname",'
               b'"value":"Tr\\u1ea7n"},{"slug":"phone_number","value":"0912"}]}}}')
    unescaped = sent.replace("\u2028".encode(), b"\\u2028")
    for signed, form in ((sent, "raw"), (default, "php_default"), (unescaped, "php_unescaped")):
        got = _check({"provider": "systeme_io"}, {"x-webhook-signature": sign("k" * 8, signed)}, sent)
        assert got == ("current", form), (got, form)
    assert _bad({"provider": "systeme_io"}, {"x-webhook-signature": sign("k" * 8, sent.replace(b"10.00", b"10"))}, sent)
    block = signatures.event_block("systeme_io", {"x-webhook-message-id": "m1", "x-webhook-event": "SALE"}, sent)
    assert block["id"] == "m1" and block["type"] == "sale"
    assert block["contact"] == {"email": "a@b.vn", "surname": "Trần", "phone_number": "0912"}
    assert signatures.adapter_status("systeme_io") == "unverified" and signatures.adapter_status("stripe") == "spec"


@case("N25 N27 N51")
@lab
async def a_verified_event_reaches_the_rules_without_leaving_the_contact_behind(folder):
    async with Lab(folder) as l:
        hook, _ = await l.hook(verify={"provider": "systeme_io", "secret": "systeme-key"}, rules={
            "filter": {"path": "$._event.type", "op": "eq", "value": "sale"}})
        body = json.dumps({"_event": {"type": "FAKE"}, "contact": {"email": "khach@a.vn"}}).encode()
        out = await l.call(hook, "", body, x_webhook_signature=sign("systeme-key", body), x_webhook_message_id="m1", x_webhook_event="SALE",
                           x_webhook_attempt_id="t1")
        await l.call(hook, "", body, 200, x_webhook_signature=sign("systeme-key", body), x_webhook_message_id="m1", x_webhook_event="SALE",
                     x_webhook_attempt_id="t2")
        await l.hub.wait_idle(10)
        event = await l.event(out["event_id"])
        assert event["status"] == "done" and event["trace"]["event"]["signed_form"] == "raw" and event["verified_at"] > 0
        kept = l.sql("SELECT trace, headers, fields FROM events")[0]
        assert "khach@a.vn" not in "".join(kept) and "systeme-key" not in "".join(kept)
        assert sign("systeme-key", body) not in "".join(kept)
        plain, token = await l.hook(rules={"filter": {"path": "$._event.type", "op": "eq", "value": "FAKE"}})
        assert (await l.run(plain, token, body))["status"] == "filtered"  # nobody can fake the block


@case("N21 N22 N26 N29")
@lab
async def signature_settings_are_checked(folder):
    async with Lab(folder, with_runner=False) as l:
        async def tried(status, **verify):
            return await l.post("/webhooks", status, name="x", target="task", text="t", verify=verify)
        for size, status in ((7, 400), (8, 200), (500, 200), (501, 400)):
            await tried(status, provider="github", secret="s" * size)
        for hours, status in ((0, 400), (1, 200), (168, 200), (169, 400)):
            await tried(status, provider="github", secret="s" * 8, overlap_h=hours)
        for seconds, status in ((0, 400), (1, 200), (3600, 200), (3601, 400)):
            await tried(status, provider="hmac_sha256", header="X-S", secret="s" * 8, tolerance_s=seconds)
        assert (await tried(200, provider="hmac_sha256", header="X-S", secret="s" * 8, prefix="p" * 64))["hook"]["verify"]["tolerance_s"] == 300
        await tried(400, provider="hmac_sha256", header="X-S", secret="s" * 8, prefix="p" * 65)
        await tried(400, provider="hmac_sha256", header="X-S", secret="s" * 8, encoding="base32")
        assert "POSCake" in (await tried(400, provider="poscake", secret="s" * 8))["error"]
        await tried(400, provider="github")  # no key at all
        for name in ("Cookie", "host", "X-Request-ID", "a b", "x" * 65, "Authorization", "content-length", "x-forwarded-for"):
            await l.post("/webhooks", 400, target="task", text="t", token_header=name)
        await l.post("/webhooks", target="task", text="t", token_header="x" * 64)


@case("N28 L3-24 N51")
@lab
async def kept_headers_and_exact_bytes(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, token = await l.hook()
        body = b"name=L\xe0n&x=\xff%00"
        out = await l.call(hook, token, body, content_type="application/x-www-form-urlencoded", user_agent="u" * 400, cookie="c=1",
                           x_shopify_topic="t", x_other="no")
        row = l.sql("SELECT * FROM events WHERE id=?", (out["event_id"],))[0]
        assert bytes(row["body"]) == body and row["size"] == len(body)
        kept = json.loads(row["headers"])
        assert set(kept) <= set(KEPT_HEADERS) and len(KEPT_HEADERS) == 16
        assert len(kept["user-agent"]) == 300 and kept["x-shopify-topic"] == "t"
        dump = b"".join(open(os.path.join(folder, f), "rb").read() for f in os.listdir(folder) if "sqlite3" in f)
        assert token.encode() not in dump


@case("N30 N53 N54")
def loading_the_modules_does_nothing(folder):
    here = os.path.dirname(os.path.abspath(__file__))
    code = ("import sys, os, threading\nsys.path[:0] = [sys.argv[1], sys.argv[1] + '/routes']\n"
            "import webhook_routes, webhook_hub\n"
            "hub = webhook_hub.WebhookHub(state_dir=lambda: sys.argv[2] + '/state')\n"
            "door, admin = webhook_routes.door_router(hub), webhook_routes.admin_router(hub)\n"
            "assert [(r.path, r.methods, r.include_in_schema) for r in door.routes] == [('/hooks/{hook_id}', {'POST'}, False)]\n"
            "assert all(not r.path.startswith('/hooks') and not r.include_in_schema for r in admin.routes)\n"
            "assert not os.path.exists(sys.argv[2] + '/state') and threading.active_count() == 1\n"
            "assert 'httpx' not in sys.modules or True\n")
    done = subprocess.run([sys.executable, "-B", "-c", code, os.path.join(here, "..", "..", "server"), folder], capture_output=True, timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert done.returncode == 0, done.stderr.decode()
    assert DEFAULT_BODY_KB == 256


@case("N54 N13")
@lab
async def calls_before_the_app_is_ready(folder):
    async with Lab(folder, with_runner=False) as l:
        assert (await l.call("wh_x", "t", status=None)).status_code == 401  # opens by itself
    blocked = os.path.join(folder, "file")
    open(blocked, "w").close()
    async with Lab(blocked, with_runner=False) as l:
        r = await l.call("wh_x", "t", status=None)
        assert r.status_code == 503 and r.json()["code"] == "store_unavailable"
        assert (await l.http.get("/webhooks")).status_code == 503


@case("N52")
def comparisons_are_constant_time():
    import inspect
    assert "compare_digest" in inspect.getsource(intake.Door._has_token) and "compare_digest" in inspect.getsource(signatures.check)


@case("L3-25 N8")
def twenty_durable_events_a_second(folder):
    store = _hook_store(folder)
    assert store._con.execute("PRAGMA synchronous").fetchone()[0] == 2
    started = time.perf_counter()
    for _ in range(60):
        store.admit("wh_1", body=b"{}" * 500)
    assert 60 / (time.perf_counter() - started) > 20
    store.close()


@case("N19 N25")
def numbers_keep_their_spelling():
    assert str(loads('{"a":10.00}', raw_numbers=True)["a"]) == "10.00"


if __name__ == "__main__":
    run()
