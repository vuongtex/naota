"""The fifth round, last part: the door under load, tokens, and what customers' receivers and rules already read."""
import hashlib
import json
import re
import threading

from webhook_testkit import case, raises, run
from webhook_lab import Lab, http, lab, sign
import webhook_store
import webhook_words as words
from webhook_actions import normalize_actions
from webhook_masking import mask_text
from webhook_rules import RuleError
from webhook_store import Store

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


@case("W88")
@lab
async def looking_for_work_writes_nothing(folder):
    async with Lab(folder) as l:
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


@case("W89")
@lab
async def secret_codes_keep_their_form(folder):
    async with Lab(folder) as l:
        h, token = await l.hook()
        assert re.fullmatch(r"[\w-]{32}", token, re.A) and not token.startswith("nwh_")
        fresh = (await l.post("/webhooks/rotate", id=h))["token"]
        assert re.fullmatch(r"[\w-]{32}", fresh, re.A) and fresh != token
        await l.call(h, token, status=401)
        assert (await l.run(h, fresh))["status"] == "done"
        old = "nwh_" + "aB3-" * 11  # handed out by the version before
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET token_hash=?", (hashlib.sha256(old.encode()).hexdigest(),))
        assert (await l.run(h, old))["status"] == "done"
        for code in (fresh, old):
            assert code not in mask_text(f"the receiver said: {code} is wrong") and code not in mask_text(f"token={code}")


@case("W91")
@lab
async def a_preview_of_a_real_event_hides_the_key(folder):
    rules = {"mapping": {"sdt": "$.customer.phone"}, "dedup": {"business_paths": ["customer.email"], "fields": ["sdt"]}}
    async with Lab(folder) as l:
        h, t = await l.hook(rules=rules)
        e = await l.run(h, t, {"customer": {"phone": "0912345678", "email": "lan@shop.vn"}})
        assert "0912345678" not in json.dumps(e["trace"]) and "lan@" not in json.dumps(e["trace"])
        assert set(e["trace"]["business_key"]) == {"policy", "hash", "ttl_s", "parts", "shared"}
        seen = json.dumps(await l.post("/webhooks/simulate", id=h, event=e["id"]), ensure_ascii=False)
        assert "0912345678" not in seen and "lan@shop.vn" not in seen
        pasted = await l.post("/webhooks/simulate", id=h, payload='{"customer":{"phone":"0912345679","email":"b@shop.vn"}}')
        assert pasted["trace"]["business_key"]["values"] == ["b@shop.vn", "0912345679"]


@case("W92")
@lab
async def no_ai_budget_blocks_at_once(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(ai_per_hour=0)
        e = await l.run(h, t)
        assert (e["status"], e["branches"][0]["detail"]) == ("blocked", "the AI budget of this webhook is 0: raise it to run AI actions")
        assert not l.ai and not l.sql("SELECT 1 FROM ai_runs")
        await l.post("/webhooks/update", id=h, ai_per_hour=5)
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done" and len(l.ai) == 1


@case("W93")
@lab
async def bodies_are_shown_for_reading(folder):
    async with Lab(folder) as l:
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


@case("W94")
@lab
async def bodies_sent_read_as_before(folder):
    async with Lab(folder) as l:
        rules = {"mapping": {"ma": "$.id"}}
        h, t = await l.hook(actions=[http(body="event"), http("f", body="fields")], rules=rules)
        await l.run(h, t, '{"id":7,"gia":1.5,"ds":[2.50,3]}')
        sent = sorted(r.content.decode() for r in l.requests)
        assert sent[0].startswith('{"fields": {"ma": 7}, "payload": {"id": 7, "gia": "1.5", "ds": ["2.50", 3]}, "_naota": {"delivery_id": "dlv_'), sent
        assert sent[1].startswith('{"ma": 7, "_naota": {"delivery_id": "dlv_') and ', "event_id": "ev_' in sent[1]


@case("W95")
@lab
async def whole_blocks_and_lists_reach_a_tool(folder):
    async with Lab(folder) as l:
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


@case("W97")
@lab
async def nothing_met_its_own_condition(folder):
    async with Lab(folder) as l:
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


@case("W98")
@lab
async def the_event_block_in_rules(folder):
    async with Lab(folder) as l:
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


@case("W99")
@lab
async def the_trace_of_a_real_event(folder):
    async with Lab(folder) as l:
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
