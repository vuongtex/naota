"""Reading the log, export, health, masking, cleaning."""
import asyncio
import csv
import io
import json
import time

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, lab
import webhook_journal as journal
from webhook_masking import Masker, mask_text, words_of
from webhook_store import Store, insert

ORDER = {"id": 15, "order_id": "DH1023", "customer": {"name": "Lan Anh", "phone": "0912345678", "total_spent": 5}, "items": [{"name": "Áo", "qty": 2}],
         "note": "gọi trước"}
RULES = {"mapping": {"code": "$.order_id", "phone": "$.customer.phone"}, "correlation": "$.order_id"}
DAY = 86400


@case("K24 K25 K26")
@lab
async def finding_events(folder):
    async with Lab(folder, now=1.8e9) as l:
        hook, token = await l.hook(rules=dict(RULES, filter={"path": "$.id", "op": "exists"}), brain="Shop")
        a = await l.run(hook, token, ORDER, key="don-15")
        l.ai_answer = ("", "bad")
        l.now += 10
        b = await l.run(hook, token, dict(ORDER, order_id="DH2"))
        l.now += 10
        c = await l.run(hook, token, {})
        other, t2 = await l.hook()
        l.ai_answer = ("x", "y")
        d = await l.run(other, t2)

        async def ids(**query):
            return [i["id"] for i in (await l.get("/webhooks/events", **query))["items"]]
        assert await ids() == [d["id"], c["id"], b["id"], a["id"]]
        for q in ("DH1023", "don-15", a["id"]):
            assert await ids(q=q) == [a["id"]], q
        assert not await ids(q="DH102")
        assert await ids(brain="Shop") == [c["id"], b["id"], a["id"]] and await ids(hook=other) == [d["id"]]
        assert await ids(status="failed,filtered") == [c["id"], b["id"]]
        assert await ids(status="needs_you") == [d["id"]] and await ids(status="ran") == [d["id"], b["id"], a["id"]]
        assert await ids(status="ran,filtered", hook=hook) == [c["id"], b["id"], a["id"]] and not await ids(status="nonsense")
        assert await ids(since=str(1.8e9 + 5), until=str(1.8e9 + 15)) == [b["id"]]
        item = (await l.get("/webhooks/events", q="don-15"))["items"][0]
        assert set(item) == set("id hook_id brain received_at status state tries idem_key biz_key source reasons result error finished_at deliveries".split())
        assert item["idem_key"] == "don-15" and item["deliveries"] == [{"action_id": "main", "state": "succeeded"}]
        assert [(await l.event(e["id"]))["state"] for e in (a, b, c, d)] == ["done", "failed", "ignored", "waiting"]
        # pages stay put while new events arrive
        first = await l.get("/webhooks/events", limit="2")
        await l.run(other, t2)
        second = await l.get("/webhooks/events", limit="2", before=first["next"])
        assert [i["id"] for i in first["items"] + second["items"]] == [d["id"], c["id"], b["id"], a["id"]] and second["next"] == ""
        assert len((await l.get("/webhooks/events", limit="abc"))["items"]) == 5
        await l.get("/webhooks/events", 400, before="x")
        assert (await l.get("/webhooks/events/ev_none", 404))["error"] == "not found"
        github, _ = await l.hook(verify={"provider": "github", "secret": "github-key"})
        from webhook_lab import sign
        await l.call(github, "", b"{}", x_hub_signature_256="sha256=" + sign("github-key", b"{}"), x_github_delivery="gd-1")
        assert len(await ids(q="gd-1")) == 1


@case("K25")
def every_state_has_a_word():
    s = journal.event_state
    assert [s(x, []) for x in ("received", "queued", "running", "filtered", "duplicate", "invalid", "waiting", "blocked", "unknown", "done", "silent",
                               "failed", "dead", "cancelled")] == ["processing"] * 3 + ["ignored"] * 2 + ["quarantined"] + ["waiting"] * 3 + ["done"] * 2 + [
        "failed"] * 2 + ["cancelled"]
    assert s("failed", ["completed", "failed"]) == "partial_failed" and s("unknown", ["accepted", "unknown"]) == "waiting"
    assert set(journal.DELIVERY_STATES.values()) == set("pending retry_wait running succeeded waiting_result waiting_approval blocked unknown dead cancelled".split())


@case("K26 K27 K32 K36 K39")
@lab
async def one_event_in_full(folder):
    async with Lab(folder) as l:
        actions = [{"id": "ai", "kind": "ai"}, {"id": "crm", "kind": "http", "url": "https://a.vn/x"}]
        hook, token = await l.hook(rules=RULES, actions=actions)
        l.ai_answer = ("Đã gọi Lan Anh số 0912 345 678, mail khach@a.vn, đơn 250000đ", "")
        l.replies = [httpx.Response(500, text='{"error":"no Lan Anh 0912345678"}')]
        e = await l.run(hook, token, ORDER, key="don-1")
        await l.call(hook, token, ORDER, 200, key="don-1")
        e = await l.event(e["id"])
        assert set(e) >= set("""payload masked timeline branches attempts receipts delivery_attempts notices older_generations fields trace headers id hook_id brain
            received_at status state tries idem_key biz_key source reasons result error finished_at deliveries""".split())
        assert set(e["branches"][0]) >= {"action_id", "kind", "status", "detail", "receipt", "delivery_id"}
        steps = [t["step"] for t in e["timeline"]]
        assert steps[0] == "received" and {"parsed", "dispatch", "attempt", "receipt", "duplicate_delivery", "notice"} <= set(steps)
        assert set(steps) <= set("received duplicate_delivery verified parsed filter ignored duplicate quarantined dispatch attempt receipt result notice".split())
        assert [t["at"] for t in e["timeline"]] == sorted(t["at"] for t in e["timeline"]) and all(set(t) == {"at", "step", "detail"} for t in e["timeline"])
        bad = next(t for t in e["timeline"] if t["step"] == "attempt" and "crm" in t["detail"])
        assert any(w in bad["detail"] for w in ("fail", "error", "unknown", "timeout"))
        text = json.dumps(e, ensure_ascii=False)
        for private in ("0912345678", "0912 345 678", "khach@a.vn", "gọi trước"):
            assert private not in text, private
        assert "Lan Anh" not in e["payload"] and "Đã gọi Lan Anh số •••••••678" in e["result"]
        assert "250000" in e["result"] and "DH1023" in e["payload"] and "678" not in e["payload"] and e["masked"] is True and "\n  " in e["payload"]
        assert e["fields"] == {"code": "D•••••", "phone": "0•••••••••"} and l.hub.ledger.owner not in text
        assert not any(a["action"] == "view_raw" for a in (await l.get("/webhooks/audit"))["items"])
        raw = await l.event(e["id"], raw=True)
        assert raw["masked"] is False and json.loads(raw["payload"]) == ORDER and "0912 345 678" in raw["result"]
        assert (await l.get("/webhooks/audit"))["items"][0]["action"] == "view_raw"
        out = await l.run(hook, token, {"order_id": "x" * 70000})
        assert len((await l.event(out["id"], raw=True))["payload"]) == 64000
        listed = json.dumps(await l.get("/webhooks/events"), ensure_ascii=False) + json.dumps(await l.get("/webhooks"), ensure_ascii=False)
        assert "345 678" not in listed and "khach@" not in listed
        l.ai_answer = ("một lỗi", "gọi 0912345678 hỏng")
        long = await l.run(hook, token, dict(ORDER, note="z" * 20000))
        assert "0912345678" not in json.dumps(await l.get("/webhooks/events", q=long["id"]))


@case("K6")
@lab
async def the_history_shows_real_runs(folder):
    async with Lab(folder, now=1.8e9) as l:
        hook, token = await l.hook(rules={"filter": {"path": "$.go", "op": "exists"}}, limits={"burst": 1000}, notify="none")
        l.ai_answer = ("r" * 500, "")
        await l.run(hook, token, {"go": 1})
        for _ in range(30):
            await l.call(hook, token, {})
        await l.hub.wait_idle(10)
        h = (await l.get("/webhooks"))["hooks"][0]
        assert len(h["history"]) == 1 and h["last_status"] == "done" and h["count"] == 1 and len(h["history"][0]["result"]) == 300
        assert set(h["history"][0]) >= {"run_id", "at", "status", "state", "result"} and "payload" not in json.dumps(h)
        for i in range(22):
            l.now += 1
            await l.run(hook, token, {"go": i})
        h = (await l.get("/webhooks"))["hooks"][0]
        assert len(h["history"]) == 20 and h["history"][0]["at"] == l.now


@case("K28 K29 K30 K32")
@lab
async def exporting(folder):
    async with Lab(folder) as l:
        hook, token = await l.hook(rules=RULES)
        l.ai_answer = ("  =HYPERLINK(1)", "")
        await l.run(hook, token, dict(ORDER, order_id="-DH1"), key="+84")
        for i in range(25):
            await l.call(hook, token, dict(ORDER, order_id=f"DH{i}"))
        await l.hub.wait_idle(20)
        r = await l.http.get("/webhooks/events/export", params={"hook": hook, "format": "csv", "body": "1"})
        day = time.strftime("%Y%m%d")
        assert f'filename="webhook-{hook}-{day}.csv"' in r.headers["content-disposition"]
        rows = list(csv.DictReader(io.StringIO(r.text)))
        assert list(rows[0]) == ("id hook_id received_at state status tries idem_key key_kind biz_key source correlation finished_at result error "
                                 "reasons branches fields trace payload").split()
        assert len(rows) == 26 and [float(x["received_at"]) for x in rows] == sorted(float(x["received_at"]) for x in rows)
        assert rows[0]["result"].startswith("'") and rows[0]["idem_key"].startswith("'+") and rows[0]["correlation"].startswith("'-")
        assert rows[0]["key_kind"] == "sender" and float(rows[0]["received_at"]) > 0 and "Lan Anh" not in r.text and "0912345678" not in r.text
        assert (await l.get("/webhooks/audit"))["items"][0]["action"] == "export_masked"
        r = await l.http.get("/webhooks/events/export", params={"raw": "1", "body": "1"})
        lines = [json.loads(x) for x in r.text.splitlines()]
        assert len(lines) == 26 and lines[1]["payload"]["customer"]["name"] == "Lan Anh" and "webhook-all-" in r.headers["content-disposition"]
        assert (await l.get("/webhooks/audit"))["items"][0]["action"] == "export_raw"
        r = await l.http.get("/webhooks/events/export", params={"until": "5"})
        assert r.status_code == 200 and r.text == "" and l.sql("SELECT COUNT(*) FROM audit WHERE action LIKE 'export%'")[0][0] == 2
        await l.get("/webhooks/events/export", 400, format="xml")
        for text in ("=1", "+1", "-1", "@x", " =1", "\t=1", "\n=1", "\ufeff=1"):
            assert journal._cell(text) == "'" + text
        assert journal._cell(-5) == -5 and journal._cell("a=1") == "a=1"


@case("K31")
@lab
async def the_audit_list(folder):
    async with Lab(folder, with_runner=False) as l:
        for _ in range(101):
            await l.http.get("/webhooks/events/export", params={"raw": "1"})
        assert len((await l.get("/webhooks/audit", limit="oops"))["items"]) == 100
        assert len((await l.get("/webhooks/audit", limit="0"))["items"]) == 1 and len((await l.get("/webhooks/audit", limit="9999"))["items"]) == 101


@case("K34")
@lab
async def health(folder):
    async with Lab(folder, now=1.8e9) as l:
        h = (await l.get("/webhooks/health"))["health"]
        assert set(h) == set("""window_s received ignored quarantined matched duplicate_deliveries duplicate_business backlog oldest_open_age_s processing_p50_s
            processing_p95_s retry_wait dead unknown blocked ai_calls errors_by_target sql_busy db_bytes wal_bytes used cap disk_free reserve level ack_p50_ms
            ack_p95_ms""".split())
        assert h["window_s"] == DAY and h["oldest_open_age_s"] is None and h["processing_p50_s"] is None and h["ack_p95_ms"] is None and h["received"] == 0
        hook, token = await l.hook(actions=[{"id": "crm", "kind": "http", "url": "https://a.vn"}], rules={
            "mapping": {"n": "$.n"}, "dedup": {"fields": ["n"]}, "schema": {"fields": {"ok": {"type": "number"}}}, "filter": {"path": "$.n", "op": "ne", "value": 0}})
        l.replies = [httpx.Response(401)]
        await l.run(hook, token, {"n": 1})
        for n in (2, 2, 0):
            await l.run(hook, token, {"n": n}, key="dup" if n == 0 else "")
        await l.call(hook, token, {}, 200, key="dup")
        await l.run(hook, token, {"n": 3, "ok": "no"})
        await l.post("/webhooks/pause", id=hook, paused=True)
        await l.call(hook, token, {"n": 9})
        l.now += 50
        h = (await l.get("/webhooks/health", hook=hook))["health"]
        assert (h["received"], h["duplicate_deliveries"], h["duplicate_business"], h["ignored"], h["quarantined"], h["matched"]) == (6, 1, 1, 1, 1, 2), h
        assert (h["backlog"], h["oldest_open_age_s"], h["blocked"], h["level"]) == (2, 50, 1, "ok") and h["ack_p50_ms"] > 0
        assert h["errors_by_target"] == [{"action_id": "crm", "kind": "http", "n": 1}] and h["processing_p50_s"] == 0
        assert (await l.get("/webhooks/health", hook="wh_no"))["health"]["received"] == 0


# ---- masking ----

def masked(doc):
    return Masker().document(doc)


@case("K35 K36 K38")
def the_example_from_the_page():
    out = masked({"id": 15, "customer": {"name": "Lan", "phone": "0912345678"}, "items": [{"name": "Áo", "qty": 2}], "note": "gọi trước"})
    assert out == {"id": 15, "customer": {"name": "L••", "phone": "0•••••••••"}, "items": [{"name": "Áo", "qty": 2}], "note": "g••••••••"}


@case("K35 K37 K40")
def harmless_cells_are_shown():
    doc = {"order_code": 912345678, "orderId": 9912345678, "status": "paid", "totalAmount": 250000, "shipping_fee": 30000, "bank_fee": 1100, "phi_ship": 30000,
           "tong_tien": 5, "created_at": "2026-01-02T03:04:05Z", "updatedAt": 1767323045, "product_id": "P1", "currency": "VND", "is_paid": True}
    assert masked(doc) == doc
    items = {"line_items": [{"title": "Áo đỏ", "sku": "A-1", "variant_name": "Size L", "price": 5, "quantity": 1, "variant": {"name": "Đỏ"}}]}
    assert masked(items) == items
    unknown = {"trạng_thái": "Đang giao", "ngay_tao": "2026-01-02", "số lượng": 2, "sản phẩm": [{"name": "Áo"}], "product": {"name": "Áo"}, "code": "DH1"}
    assert masked(unknown) == {"trạng_thái": "Đ••••••••", "ngay_tao": "2•••••••••", "số lượng": "•", "sản phẩm": [{"name": "Á•"}],
                               "product": {"name": "Á•"}, "code": "D••"}


@case("K36 K37 K38 K39")
def everything_else_is_hidden():
    secrets = {"họ tên": "Hoa", "fullName": "Hoa", "SĐT": "0912345678", "số_điện_thoại": "0912345678", "dienThoai": "0912345678", "Email": "hoa@a.vn",
               "địa chỉ": "1 Lê Lợi", "shipping_address": {"line": "1 Lê Lợi", "code": "70000"}, "cccd": "079123456789", "tax_code": "0312345678",
               "mã số thuế": "0312345678", "bank_account": "19012345", "số tài khoản": "19012345", "zalo_id": "123", "facebook_id": 123, "psid": 99,
               "staff": {"name": "Tú"}, "nhân viên": "Tú", "birthday": "1990-01-01", "ngày sinh": "01/01/1990", "age": 30, "tuổi": 30, "zip_code": 70000,
               "postal": "70000", "lat": 10.7, "lng": 106.6, "barcode": 893123, "mã vạch": "893", "ghi chú": "x", "order_link": "https://a.vn/o/1",
               "order_url": "https://a.vn/o/1", "account": "Hoa", "hotel": "Rex", "lạ": "gì đó", "strange": 5, "name": "Hoa", "created_at": "nhà Hoa ở Huế",
               "status": "khách bảo gọi chị Hoa", "customer_name": "Hoa", "customer_id": "KH1", "total": "ba trăm của Hoa",
               "fields": [{"name": "CCCD", "value": "079"}], "answers": [{"question": "Tên?", "answer": "Hoa"}],
               "items": [{"name": "Áo", "receiver": {"name": "Hoa", "code": "x9"}, "note": "Hoa"}]}
    out = json.dumps(masked(secrets), ensure_ascii=False)
    for word in ("Hoa", "0912345678", "hoa@a.vn", "Lê Lợi", "079", "0312345678", "19012345", "Tú", "1990", "70000", "10.7", "106.6", "893", "a.vn/o", "Rex",
                 "gì đó", "KH1", "x9", "Tên?", "70000", "ba trăm", ": 30", ": 5", ": 99"):
        assert word not in out, word
    assert '"h•••••••"' in out and "678" not in out and "@" not in out and "Áo" in out
    assert masked({"api_key": "abc", "token": {"a": 1}, "cvv": "123"}) == {"api_key": "••••", "token": "••••", "cvv": "1••"}
    person = masked({"customer": {"level": 3, "order_count": 4, "total": 5, "fee": 6, "code": "K", "tags": ["vip"], "deep": {"x": [{"y": "z"}]}}})["customer"]
    assert person == {"level": "•", "order_count": 4, "total": 5, "fee": 6, "code": "K•", "tags": ["v••"], "deep": {"x": [{"y": "z•"}]}}
    deep = {"x": "Hoa"}
    for _ in range(60):
        deep = {"items": [deep]}
    assert "Hoa" not in json.dumps(masked(deep))


@case("K39 K36")
def text_and_unreadable_bodies():
    assert masked({"_text": "Tên: Hoa"}) == {"_text": "T•••••••"}
    text = mask_text("Áo cho chị, gọi 0912.345.678 hoặc +84 912 345 678, mail a.b@x.vn, xem www.a.vn/1; giá 1.250.000đ, 25 cái, đơn DH1023")
    for word in ("345", "a.b@"):
        assert word not in text or word == "345" and "0912" not in text, text
    assert "1.250.000đ" in text and "DH1023" in text and "a***@x.vn" in text
    assert masked({"items": [{"name": "Áo cho hoa@a.vn 0912345678"}]})["items"][0]["name"] == "Áo cho h***@a.vn •••••••678"
    assert words_of("hotelNights") == ["hotel", "nights"] and words_of("memberId.x[no]") == ["member", "id", "x", "no"]


def _seconds(shape, text):
    def once():
        started = time.perf_counter()
        masked(shape(text))
        mask_text(text)
        return time.perf_counter() - started
    return min(once() for _ in range(3))


@case("K39 Q33 W87")
def hostile_text_is_masked_quickly():
    for piece in ("x", "x.", "a@", "a@a.", "0", "09 ", "1,", "A ", "Aa ", " ", "www.", "h://", "-", "(0", "ab12", "token", "api_key", "bearer ", "sk-", "1.", "\u0111"):
        for shape in (lambda t: {"items": [{"name": t}]}, lambda t: {"note": t}, lambda t: {"status": t}, lambda t: {"order_id": t},
                      lambda t: {"total": t}, lambda t: {t: 1}):
            # Eight times the text may take eight times as long; work that grows with the square would take 64 times.
            # A busy machine slows both, and only the best of a few looks counts.
            for _ in range(6):
                small, large = (_seconds(shape, piece * (size // len(piece))) for size in (12500, 100000))
                if large < 24 * max(small, 0.001):
                    break
            else:
                raise AssertionError((piece, small, large))


@case("K39")
@lab
async def form_bodies_and_broken_ones(folder):
    async with Lab(folder) as l:
        hook, token = await l.hook()
        form = await l.run(hook, token, "name=Hoa&phone=0912345678&total=5000", content_type="application/x-www-form-urlencoded")
        assert "Hoa" not in form["payload"] and "0912345678" not in form["payload"] and "5000" not in form["payload"]
        broken = await l.run(hook, token, '{"name":"Hoa"', content_type="application/json")
        assert "Hoa" not in json.dumps(broken) and broken["payload"]
        assert "Hoa" in (await l.event(broken["id"], raw=True))["payload"]
        plain = await l.run(hook, token, "Tên Hoa", content_type="text/plain")
        assert "Hoa" not in plain["payload"]


# ---- cleaning ----

@case("K41 K42 K43 N19 C34")
@lab
async def cleaning(folder):
    async with Lab(folder, now=1.8e9) as l:
        actions = [{"id": "crm", "kind": "http", "url": "https://a.vn", "approve": True}]
        done, td = await l.hook()
        keeps, tk = await l.hook(retention_days=100)
        waits, tw = await l.hook(actions=actions)
        a, b, w = await l.run(done, td, key="k1"), await l.run(keeps, tk), await l.run(waits, tw)
        l.replies = [httpx.Response(400)]
        broken, tb = await l.hook(actions=[dict(actions[0], approve=False)])
        f = await l.run(broken, tb)
        with l.hub.store.tx() as con:
            con.execute("INSERT INTO events(id,hook_id,status,finished_at,notified_at,received_at,body,body_sha) VALUES('ev_untold',?,'done',1,0,1,x'78','y')", (done,))
        l.now += 7 * DAY - 10
        journal.clean(l.hub.store, l.now)
        assert (await l.event(a["id"]))["payload"]
        l.now += 20
        journal.clean(l.hub.store, l.now)
        gone = await l.event(a["id"])
        assert gone["body_pruned"] and gone["payload"] == ""
        assert (await l.post("/webhooks/events/replay", 409, id=a["id"]))["error"] == "body_pruned"
        assert (await l.event(w["id"]))["payload"] and (await l.event(f["id"]))["payload"]
        assert (await l.call(done, td, key="k1", status=200))["duplicate"]
        with l.hub.store.tx() as con:
            con.execute("UPDATE events SET status='failed' WHERE id=?", (a["id"],))
        assert (await l.post("/webhooks/events/retry", 409, id=a["id"]))["error"] == "body_pruned"
        with l.hub.store.tx() as con:
            con.execute("UPDATE events SET status='done' WHERE id=?", (a["id"],))
        l.now += 23 * DAY
        journal.clean(l.hub.store, l.now)
        await l.get("/webhooks/events/" + a["id"], 404)
        for left in (b["id"], w["id"], f["id"], "ev_untold"):
            await l.event(left)
        l.now += 70 * DAY
        journal.clean(l.hub.store, l.now)
        await l.get("/webhooks/events/" + b["id"], 404)
        assert l.sql("SELECT 1 FROM audit WHERE action='create_hook'")
        l.now += 366 * DAY
        journal.clean(l.hub.store, l.now)
        assert not l.sql("SELECT 1 FROM audit WHERE action='create_hook'") and (await l.event(f["id"]))["payload"]


@case("K41 K42 K34 N12")
@lab
async def a_noisy_webhook_keeps_to_its_own_share(folder):
    async with Lab(folder, now=1.8e9) as l:
        noisy, tn = await l.hook(notify="none", limits={"per_day": 5})
        quiet, tq = await l.hook(notify="none")
        for _ in range(5):
            l.now += 1
            await l.run(noisy, tn)
        await l.run(quiet, tq)
        old, journal.MAX_ROWS_PER_HOOK = journal.MAX_ROWS_PER_HOOK, 3
        try:
            journal.clean(l.hub.store, l.now)
            assert l.sql("SELECT COUNT(*) FROM events")[0][0] == 6  # today's rows are still being counted
            l.now += DAY + 5
            journal.clean(l.hub.store, l.now)
        finally:
            journal.MAX_ROWS_PER_HOOK = old
        assert l.sql("SELECT COUNT(*) FROM events WHERE hook_id=?", (noisy,))[0][0] < 5 and l.sql("SELECT 1 FROM events WHERE hook_id=?", (quiet,))
        l.now -= DAY
        assert (await l.call(noisy, tn, status=429))["code"] == "day"  # the count of the day did not jump back


@case("L3-31 L3-28")
@lab
async def a_long_log_opens_fast(folder):
    store = Store(folder, time.time)
    store.open()
    with store.tx() as con:
        con.execute("INSERT INTO hooks(id,config) VALUES('wh_1','{}'),('wh_2','{}')")
        body = json.dumps(dict(ORDER, items=ORDER["items"] * 60)).encode()  # an order of a few KB
        con.executemany("INSERT INTO events(id,hook_id,received_at,status,body,size,body_sha,content_type,correlation,result,notified_at,finished_at) "
                        "VALUES(?,?,?,?,?,?,'x','application/json',?,'xong cho Lan Anh',1,1)",
                        ((f"ev_{i:016x}", f"wh_{1 + i % 2}", 1e9 + i, "filtered" if i % 5 else "done", body, len(body), f"DH{i}") for i in range(50000)))
        con.executemany("INSERT INTO deliveries(event_id,action_id,status) VALUES(?,'main','completed')", ((f"ev_{i:016x}",) for i in range(50000)))
    store.close()
    async with Lab(folder, with_runner=False) as l:
        await l.get("/webhooks/events", limit="1")
        for query in ({}, {"hook": "wh_1"}, {"status": "ran", "hook": "wh_2"}, {"status": "ran"}):
            best = 9
            for _ in range(3):
                started, before = time.perf_counter(), ""
                for _ in range(3):
                    page = await l.get("/webhooks/events", limit="100", before=before, **query)
                    before = page["next"]
                    assert len(page["items"]) == 100
                best = min(best, time.perf_counter() - started)
            assert best < 0.2, (query, best)
        started = time.perf_counter()
        assert len((await l.get("/webhooks/events", q="DH777"))["items"]) == 1
        assert time.perf_counter() - started < 0.2
        await asyncio.gather(l.get("/webhooks"), l.get("/webhooks/health"))


@case("K4")
@lab
async def a_broken_store_says_so(folder):
    async with Lab(folder, with_runner=False) as l:
        l.hub.attach(state_dir=lambda: __file__)
        for path in ("/webhooks", "/webhooks/events", "/webhooks/events/ev_1", "/webhooks/health", "/webhooks/audit", "/webhooks/events/export"):
            assert (await l.get(path, 503))["error"]
        assert (await l.post("/webhooks/pause", 503, id="x"))["error"]


@case("W109 K41")
def cleaning_steps_follow_the_time_they_take(folder):
    store = Store(str(folder), lambda: 1000.0)
    store.open()
    with store.tx() as con:
        for n in range(300):
            insert(con, "events", {"id": f"e{n}", "hook_id": "h", "status": "done"})
    for slow, limit in ((0, journal.STEP_MOST), (0.01, 6)):  # at 10 ms a row, 50 ms are five rows
        steps, left = [], [300]

        def act(con, ids):
            steps.append(len(ids))
            left[0] -= len(ids)
            time.sleep(slow * len(ids))
            con.execute(f"UPDATE events SET status='gone' WHERE id IN ({journal.marks(ids)})", ids)
        journal._rounds(store, "SELECT id FROM events WHERE status='done'", (), act)
        assert left == [0] and steps[0] == 1 and max(steps) <= limit and (slow or len(steps) < 40), steps
        with store.tx() as con:
            con.execute("UPDATE events SET status='done'")
    store.close()


if __name__ == "__main__":
    run()
