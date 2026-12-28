"""What the owner reads in the log, and what running, closing and saving again does to it."""
import asyncio
import csv
import io
import json
import re

import httpx

from webhook_testkit import case, run
from webhook_lab import answers, http, lab, Lab, PLUG, scene, sign, states, steps
from webhook_masking import mask_scalar_text, mask_text, Masker, MAX_DOTS
from webhook_store import StoreError
import webhook_words as words

T0 = 1772420400.0
SCRIPT = "https://script.google.com/macros/s/AKfycbx_-1/exec"


@scene("W25 W26")
async def sentences_stay_readable(l):
    for said, shown in (("Đơn A1 gửi 0901234567", "Đơn A1 gửi •••••••567"), ("mail lan.anh@shop.vn nhé", "mail l***@shop.vn nhé"),
                        ("gọi +84 912 345 678", "gọi ••••••••678"), ("gọi (028) 3822 1234", "gọi ••••••••234"), ("token=abc123", "token=••••")):
        assert mask_text(said) == shown, said
    for said in ("address is on a private network (192.168.100.25)", "Lan Anh, 12 Lê Lợi, đơn DH1023", "tổng 840.000.000đ, ngày 05-12-2026 09:15"):
        assert mask_text(said) == said
    assert mask_scalar_text("Lan Anh") == "L••••••" and mask_scalar_text("a" * 50) == "a" + "•" * MAX_DOTS and MAX_DOTS == 12
    body = {"id": "A1", "customer": {"name": "Lan Anh", "phone": "0901234567"}}
    l.ai_answer = ("Đã gọi Lan Anh số 0901234567 về đơn A1", "")
    h, t = await l.hook()
    e = await l.run(h, t, body)
    shown = "Đã gọi Lan Anh số •••••••567 về đơn A1"
    listed = (await l.get("/webhooks/events", hook=h))["items"][0]
    assert e["result"] == e["branches"][0]["result"] == listed["result"] == shown and "Lan Anh" not in e["payload"]
    l.ai_answer = ("", "Lan Anh 0901234567 không nghe máy")
    e = await l.run(h, t, body)
    assert e["error"] == e["branches"][0]["detail"] == "Lan Anh •••••••567 không nghe máy"
    l.replies = [httpx.Response(200, text='{"name":"Lan Anh","phone":"0901234567"}')]
    h, t = await l.hook(actions=[http()])
    assert (await l.run(h, t, body))["branches"][0]["receipt"] == {"status": 200, "body": '{"name":"Lan Anh","phone":"•••••••567"}'}
    nested = {"row": 7, "ok": True, "said": {"name": "Lan Anh", "list": ["0901234567", None]}}  # kept by an older version
    assert Masker().receipt(nested) == {"row": 7, "ok": True, "said": {"name": "Lan Anh", "list": ["•••••••567", None]}}


@scene("W28 W86", now=T0)
async def the_story_of_an_event(l):
    answers(l, bad=400)
    rules = {"filter": {"all": [{"path": "$.go", "op": "eq", "value": True}, {"path": "$.n", "op": "gt", "value": 5}]},
             "mapping": {"id": {"path": "$.id", "required": True}}}
    h, t = await l.hook(actions=[http(), http("bad")], rules=rules)
    e = await l.run(h, t, '{"go":true,"n":9,"id":1}')
    s = steps(e)
    assert s["received"] == ["24 bytes, application/json, source http"] and s["parsed"] == ["json"] and s["filter"] == ["matched"]
    assert sorted(s["dispatch"]) == ["bad attempt 1", "crm attempt 1"]
    assert "crm: succeeded HTTP 200 (HTTP 200)" in s["attempt"] and any(a.startswith("bad: dead HTTP 400 (HTTP 400") for a in s["attempt"])
    assert 'crm: {"status": 200, "body": "ok"}' in s["receipt"] and s["result"] == ["partial_failed"] and s["notice"] == ["event: sent"]
    seen = await l.post("/webhooks/events/replay", id=e["id"])
    await l.act("/webhooks/events/replay", id=e["id"], confirm=True, revision=seen["revision"])
    assert "crm attempt 1 (generation 2)" in steps(await l.event(e["id"]))["dispatch"]
    for body, step, reason, met in (('{"go":false,"n":1,"id":1}', "ignored", "go_mismatch", "go_mismatch"),
                                    ('{"go":true,"n":9}', "quarantined", "mapping_error", "matched"), ("{", "quarantined", "invalid_json", None)):
        s = steps(await l.run(h, t, body))
        assert s[step] == [reason] and s.get("filter") == (met and [met]) and "dispatch" not in s and "attempt" not in s, body
    h, t = await l.hook(rules={"filter": {"not": {"path": "$.go", "op": "eq", "value": True}}})
    assert steps(await l.run(h, t, {"go": True}))["filter"] == ["excluded_by_not"]
    h, t = await l.hook(rules={"mapping": {"id": "$.id"}, "dedup": {"fields": ["id"]}})
    first = await l.run(h, t, {"id": 7})
    assert steps(await l.run(h, t, {"id": 7}))["duplicate"] == ["duplicate_of:" + first["id"]]
    h, t = await l.hook()
    l.ai_answer = ("", "engine broke")
    s = steps(await l.run(h, t))
    assert "parsed" not in s and "filter" not in s and s["attempt"] == ["main: dead (engine broke)"] and s["result"] == ["failed"]


@scene("W30 W36 W47")
async def the_owner_closes_an_event(l):
    for code, before, word, given_up in ((500, "unknown", "resolve", "failed"), (401, "blocked", "resolve", "failed"), (400, "failed", "settle", "cancelled")):
        answers(l, crm=code)
        h, t = await l.hook(actions=[http()])
        for outcome, want in (("done", ("done", "completed")), ("failed", (given_up, given_up))):
            was, note = await l.run(h, t), "ghi chú " + outcome
            e = await l.resolve(was, outcome, note)
            assert was["status"] == before and was["error"] and e["error"] == was["error"]
            assert (e["status"], e["branches"][0]["status"]) == want
            row = (await l.get("/webhooks/audit", hook=h))["items"][0]
            assert (row["action"], row["detail"], row["event_id"]) == (f"{word}:{outcome}", note, e["id"])
            if outcome == "done":
                assert e["result"] == note and e["branches"][0]["detail"] == "owner: " + note
                seen = await l.post("/webhooks/events/replay", id=e["id"])
                assert seen["deliveries"][0]["already_succeeded"] is True and seen["may_repeat"] == ["crm"]
    l.hub.attach(resolve=lambda host, port: (_ for _ in ()).throw(OSError("no such name")))
    h, t = await l.hook(actions=[http()], retry={"max_attempts": 1})
    e = await l.run(h, t)
    assert e["status"] == "dead"
    e = await l.resolve(e, "done")
    assert e["status"] == "done" and e["branches"][0]["status"] == "cancelled" and e["branches"][0]["detail"] == words.DETAIL["closed_bare"]


@scene("W31")
async def what_a_replay_may_repeat(l):
    answers(l, s5=500, s4=400)
    h, t = await l.hook(actions=[http("z"), http("s5"), http("s4"), http("a")])
    e = await l.run(h, t)
    seen = await l.post("/webhooks/events/replay", id=e["id"])
    assert seen["may_repeat"] == ["a", "s5", "z"]
    assert {d["action"]: (d["already_succeeded"], d["may_have_acted"]) for d in seen["deliveries"]} == {
        "z": (True, False), "a": (True, False), "s4": (False, False), "s5": (False, True)}


@scene("W33", now=T0)
async def health_counts_what_is_open(l):
    for name, code in (("done", 200), ("refused", 400), ("lost", 500), ("closed", 401), ("busy", 429)):
        answers(l, **{name: code})
        h, t = await l.hook(actions=[http(name)])
        await l.run(h, t)
        l.now += 10
    h, t = await l.hook(actions=[http("ap", approve=True)])
    await l.run(h, t)
    paused, tp = await l.hook()
    await l.post("/webhooks/pause", id=paused, paused=True)
    await l.call(paused, tp)
    got = await l.health()
    assert got["backlog"] == 5 and got["oldest_open_age_s"] == 30  # lost, closed, busy, ap, and the paused one
    assert [got[k] for k in ("dead", "unknown", "blocked", "retry_wait")] == [1, 1, 1, 1]
    assert got["errors_by_target"] == [{"action_id": n, "kind": "http", "n": 1} for n in ("closed", "lost", "refused")]
    # A second generation counts instead of the first one.
    lost = (await l.get("/webhooks/events", status="unknown"))["items"][0]
    answers(l)
    seen = await l.post("/webhooks/events/replay", id=lost["id"])
    await l.act("/webhooks/events/replay", id=lost["id"], confirm=True, revision=seen["revision"])
    assert (await l.health())["unknown"] == 0
    # written by the version before: it said "dead" and kept no receipt of the call
    l.change("INSERT INTO events(id,hook_id,received_at,status,finished_at) VALUES('ev_old',?,?,'dead',?)", paused, l.now - 3600, l.now)
    l.change("INSERT INTO deliveries(event_id,action_id,kind,status) VALUES('ev_old','old','http','dead')")
    l.change("INSERT INTO events(id,hook_id,received_at,status) VALUES('ev_older',?,?,'dead')", paused, l.now - 90000)
    l.change("INSERT INTO deliveries(event_id,action_id,kind,status) VALUES('ev_older','old','http','dead')")
    after = await l.health()
    assert after["dead"] == 2 and after["received"] == got["received"] + 1 and {"action_id": "old", "kind": "http", "n": 1} in after["errors_by_target"]


@scene("W35 W26")
async def an_export_can_be_read_by_a_program(l):
    h, t = await l.hook(actions=[http(), http("ap", approve=True)], brain="shop")
    await l.run(h, t, {"order": {"id": "A1"}, "customer": {"name": "Lan Anh"}})
    await l.run(h, t, "a=1", content_type="application/x-www-form-urlencoded")

    async def lines(**query):
        return [json.loads(x) for x in (await l.http.get("/webhooks/events/export", params=query)).text.splitlines()]
    first, form = await lines(body="1")
    assert first["brain"] == "shop" and first["payload"] == {"order": {"id": "A1"}, "customer": {"name": "L••••••"}} and isinstance(form["payload"], str)
    assert [set(b) for b in first["branches"]] == [{"action_id", "kind", "state", "status", "detail", "tries"}] * 2
    assert {b["action_id"]: (b["kind"], b["state"], b["status"], b["detail"], b["tries"]) for b in first["branches"]} == {
        "crm": ("http", "succeeded", "completed", "HTTP 200", 1), "ap": ("http", "waiting_approval", "approval", words.DETAIL["needs_approval"], 0)}
    assert (await lines(raw="1", body="1"))[0]["payload"]["customer"] == {"name": "Lan Anh"} and "payload" not in (await lines())[0]


@scene("W37 W38")
async def wrong_settings_are_explained(l):
    for key, text in words.CONFIG_ERROR.items():
        assert "\u2014" not in text and text.format(**{n: "x" for n in re.findall(r"{(\w+)}", text)}), key
    signed = {"provider": "hmac_sha256", "header": "X-Sig"}
    wrong = [
        (dict(actions=[http(url="http://crm.vn/x")]), "actions_invalid", "action crm: ", "url_https", {}),
        (dict(actions=[http(timeout_s=90)]), "actions_invalid", "action crm: ", "timeout_range", dict(low=1, high=60)),
        (dict(actions=[http(), http()]), "actions_invalid", "", "action_twice", dict(name="crm")),
        (dict(actions=[http(colour="red")]), "actions_invalid", "action crm: ", "key_unknown", dict(name="colour")),
        (dict(actions=[{"kind": "http"}]), "actions_invalid", "", "action_id", dict(name="None")),
        (dict(actions=[{"id": "gs", "kind": "apps_script", "url": SCRIPT[:-5]}]), "actions_invalid", "action gs: ", "script_url", {}),
        (dict(rules={"mapping": {"ma": {}}}), "rules_invalid", "mapping ma: ", "source_needed", {}),
        (dict(verify={**signed, "secret": "short"}), "verify_invalid", "", "verify_secret", dict(low=8, high=500)),
        (dict(verify=signed), "verify_invalid", "", "verify_secret", dict(low=8, high=500)),
        (dict(token_header="Cookie"), "token_header", "", "token_header", {}),
        *((dict(target="tool", tool=name), "tool_invalid", "action main: ", "tool_indirect", dict(name=name)) for name in ("naota_run_tool", "naota_search_tools")),
    ]
    for language in (0, 1):
        pick = (lambda vi, en: vi) if language == 0 else (lambda vi, en: en)
        l.hub.attach(pick=pick)
        for settings, sentence, lead, key, slots in wrong:
            out = await l.post("/webhooks", 400, **{"name": "Shop", "target": "task", "text": "x", **settings})
            assert out["error"] == words.ADMIN[sentence][language].format(error=lead + words.config_error(key, **slots)), (key, out)
    assert not (await l.get("/webhooks"))["hooks"]
    h, _ = await l.hook(target="tool", tool="add_row", tool_args={})
    for name in ("naota_run_tool", "naota_search_tools"):
        error = words.ADMIN["tool_invalid"][1].format(error="action main: " + words.config_error("tool_indirect", name=name))
        assert await l.post("/webhooks/update", 400, id=h, tool=name) == {"ok": False, "error": error}


@scene("W40", now=T0)
async def an_idempotent_plugin_is_called_again(l):
    seen = []

    def save(envelope, context):
        seen.append((envelope["delivery_id"], envelope["attempt"]))
        if len(seen) == 1:
            raise OSError("cut off")
        return {"status": "completed"}
    l.hub.attach(plugin_handler=lambda *_: {"call": save, "idempotent": True})
    h, t = await l.hook(actions=[PLUG])
    e = await l.run(h, t)
    assert e["branches"][0]["state"] == "retry_wait" and len(seen) == 1
    assert (await l.later(e, 100))["status"] == "done" and [a for _, a in seen] == [1, 2] and seen[0][0] == seen[1][0]
    seen.clear()
    l.hub.attach(plugin_handler=lambda *_: {"call": save})
    assert (await l.run(h, t))["branches"][0]["state"] == "unknown" and len(seen) == 1


T0 = 1772420400.0
RULES = {"filter": {"path": "$.go", "op": "eq", "value": True}, "mapping": {"id": {"path": "$.id", "required": True}}, "dedup": {"fields": ["id"]}}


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
        l.change("UPDATE hooks SET config=?", old)
        l.change("UPDATE hook_revisions SET config=?", old)
    async with Lab(folder, with_runner=False, now=T0 + 7200) as l:
        await send(l, hook, "oldest-secret", "d3")
        assert saved(l)["previous_secret"] == {"$secret": hook + "/verify_prev"} and l.hub.vault.get(hook + "/verify_prev") == "oldest-secret"
        assert not [1 for table in ("hooks", "hook_revisions") for r in l.sql(f"SELECT config FROM {table}") if "oldest" in r[0]]
        assert [r[0] for r in l.sql("SELECT key_version FROM events ORDER BY rowid")] == ["previous", "previous"]


@scene("W44")
async def messages_about_an_event_are_of_kind_event(l):
    h, t = await l.hook(rules=RULES)
    for body in ({"go": True, "id": 1}, "{"):
        e = await l.run(h, t, body)
        assert [n["kind"] for n in e["notices"]] == ["event"] and steps(e, "notice") == ["event: sent"]
    l.change("UPDATE notifications SET kind='quarantined' WHERE event_id=?", e["id"])  # the names earlier versions wrote
    e = await l.event(e["id"])
    assert e["notices"][0]["kind"] == "event" and steps(e, "notice") == ["event: sent"]


@scene("W45")
async def the_story_ends_with_the_state(l):
    h, t = await l.hook(actions=[http(approve=True)])
    e = await l.run(h, t)
    assert steps(e, "result") == ["waiting"] and steps(await l.approve(e), "result") == ["done"]
    h, t = await l.hook(rules=RULES)
    assert steps(await l.run(h, t, {"go": True, "id": 1}), "result") == ["done"]
    for body, step in (({"go": False, "id": 2}, "ignored"), ({"go": True, "id": 1}, "duplicate"), ("{", "quarantined")):
        e = await l.run(h, t, body)
        assert steps(e, "result") == [] and len(steps(e, step)) == 1
    await l.post("/webhooks/pause", id=h, paused=True)
    assert steps(await l.event((await l.call(h, t, {"go": True, "id": 9}))["event_id"]), "result") == []


@scene("W46")
async def a_tool_that_did_not_answer(l):
    async def slow(*_):
        await asyncio.sleep(5)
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


@scene("W48", now=T0)
async def running_again_counts_from_one(l):
    answers(l, crm=503)
    h, t = await l.hook(actions=[http(retry_safety="idempotent", approve=True)], retry={"max_attempts": 2})
    e = await l.run(h, t)
    await l.act("/webhooks/events/approve", id=e["id"], action="crm", decision="approve")
    e = await l.later(e, 1000)
    assert e["status"] == "unknown" and [a["n"] for a in e["attempts"]] == [1, 1, 2] and e["tries"] == 2
    await l.act("/webhooks/events/retry", id=e["id"])
    e = await l.later(e, 1000)
    assert [a["n"] for a in e["attempts"]] == [1, 1, 2, 1, 2] and e["tries"] == 2
    answers(l, crm=401)
    h, t = await l.hook(actions=[http()])
    e = await l.run(h, t)
    await l.act("/webhooks/events/retry_blocked", hook=h)
    e = await l.event(e["id"])
    assert [a["n"] for a in e["attempts"]] == [1, 1] and e["tries"] == 1


@scene("W17 W49")
async def an_optional_field_may_be_absent(l):
    fields = {"id": {"type": "number", "required": True}, "note": {"type": "string", "required": False}, "o.sku": {"type": "string", "required": False}}
    h, t = await l.hook(rules={"schema": {"fields": fields}})

    def rows(e):
        return {r["path"].removeprefix("$."): (r["pass"], r["why"]) for r in e["trace"]["schema"]}
    e = await l.run(h, t, {"id": 1})
    assert e["status"] == "done" and rows(e) == {"id": (True, "ok"), "note": (True, "absent"), "o.sku": (True, "absent")}
    e = await l.run(h, t, {"id": 1, "note": "a", "o": {"sku": "b"}})
    assert set(rows(e).values()) == {(True, "ok")}
    e = await l.run(h, t, {"note": 5})
    assert e["status"] == "invalid" and rows(e)["id"] == (False, "missing") and rows(e)["note"] == (False, "expected string, got integer")


@scene("W50")
async def the_list_sorts_actions_by_name(l):
    h, t = await l.hook(actions=[http("z"), http("b"), http("a")])
    e = await l.run(h, t)
    assert [d["action_id"] for d in (await l.get("/webhooks/events", hook=h))["items"][0]["deliveries"]] == ["a", "b", "z"]
    assert [b["action_id"] for b in e["branches"]] == ["z", "b", "a"]


@scene("W51", now=T0)
async def the_csv_is_for_reading(l):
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


@scene("W53")
async def done_closes_only_what_is_open(l):
    l.hub.attach(transport=httpx.MockTransport(lambda r: httpx.Response({"bad": 400, "lost": 500, "shut": 401, "later": 202}.get(
        r.headers["host"].split(".")[0], 200))))
    h, t = await l.hook(actions=[http(), http("bad"), http("lost"), http("shut"), http("later"), http("ap", approve=True),
                                 http("next", depends_on=["lost"]), http("never", depends_on=["bad"])])
    before = await l.run(h, t)
    assert states(before)["next"] == "pending" and before["status"] == "unknown"
    e = await l.resolve(before, "done", "đã xem")
    assert states(e) == {**dict.fromkeys(states(e), "completed"), "bad": "failed", "never": "cancelled", "ap": "cancelled", "shut": "completed"}
    assert (e["status"], e["state"]) == ("failed", "partial_failed") and e["tries"] == before["tries"]
    old = {b["action_id"]: b["detail"] for b in before["branches"]}
    new = {b["action_id"]: b["detail"] for b in e["branches"]}
    assert all(new[a] == old[a] for a in ("crm", "bad", "never")) and new["lost"] == words.detail("closed", note="đã xem")
    # Closing it once more, now as a failed event, finishes it.
    assert (await l.resolve(e, "done", "bỏ"))["status"] == "done"
    h, t = await l.hook(actions=[http(), http("lost"), http("ap", approve=True)])
    e = await l.resolve(await l.run(h, t), "done")
    assert (e["status"], set(states(e).values())) == ("done", {"completed", "cancelled"}) and states(e)["ap"] == "cancelled"


@scene("W54")
async def saving_runs_what_was_blocked(l):
    h, t = await l.hook(actions=[http()])
    for change in ({"name": "Shop"}, {"enabled": True}, {}):
        answers(l, crm=401)
        e = await l.run(h, t)
        assert e["status"] == "blocked"
        answers(l)
        await l.act("/webhooks/update", id=h, **change)
        assert (await l.event(e["id"]))["status"] == "done", change
    answers(l, crm=401)
    e = await l.run(h, t)
    await l.post("/webhooks/update", 400, id=h, name="Shop", level="root")  # not saved
    await l.post("/webhooks/update", id=h, enabled=False)  # switching off starts nothing
    assert len((await l.later(e))["attempts"]) == 1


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
        await l.wait()
        for pool in l.hub._pools.values():
            pool.shutdown()
        l.hub.wake()
        await asyncio.sleep(0.1)
        assert l.hub.closing
    assert said == []


@scene("W56")
async def a_skipped_action_is_not_a_failure(l):
    answers(l, lost=500, bad=400)
    skipped = http("skip", when={"path": "$.vip", "op": "eq", "value": True})
    h, t = await l.hook(actions=[http(), skipped, http("lost")])
    e = await l.resolve(await l.run(h, t, {"vip": False}), "done", "xong")
    assert (e["status"], e["state"], e["result"]) == ("done", "done", "xong")
    assert states(e) == {"crm": "completed", "skip": "cancelled", "lost": "completed"}
    h, t = await l.hook(actions=[skipped, http("bad"), http("lost")])
    e = await l.resolve(await l.run(h, t, {"vip": False}), "done")
    assert e["status"] == "failed" and states(e) == {"skip": "cancelled", "bad": "failed", "lost": "completed"}


@scene("W57")
async def a_plugin_is_told_who_signed(l):
    seen, body = [], b'{"n":1}'
    call = {"call": lambda envelope, context: seen.append(envelope["verified"]["provider"]) or {"status": "completed"}}
    l.hub.attach(plugin_handler=lambda *_: call)
    await l.run(*await l.hook(actions=[PLUG]))
    h, _ = await l.hook(actions=[PLUG], verify={"provider": "github", "secret": "first-secret"})
    await l.run(h, "", body, x_hub_signature_256="sha256=" + sign("first-secret", body), x_github_delivery="d1")
    assert seen == ["none", "github"]


@scene("W52 W58", now=T0)
async def what_came_in_is_counted_from_events(l):
    h, t = await l.hook(rules=RULES, limits={"burst": 4})
    for body in ({"go": True, "id": 1}, {"go": False, "id": 2}, {"go": True, "id": 1}):
        await l.run(h, t, body)
    l.change("UPDATE receipts SET result='accepted'")  # as the version before wrote it
    e = await l.run(h, t, "{", key="k1")
    assert (await l.call(h, t, status=429))["code"] == "burst"  # three old rows and a new one
    l.now += 11
    await l.call(h, t, "{", key="k1", status=200)
    l.change("UPDATE receipts SET result='accepted' WHERE result='received'")
    l.change("INSERT INTO events(id,hook_id,received_at,status) VALUES('ev_old',?,?,'done')", h, T0 - 86400)
    for hook, want in ((h, 4), ("", 4), ("wh_other", 0)):
        got = await l.health(hook=hook)
        assert got["received"] == want and got["duplicate_deliveries"] == (1 if want else 0)
    e = await l.event(e["id"])
    assert len(steps(e, "received")) == 1 and steps(e, "duplicate_delivery") == ["duplicate"]


@scene("W59", with_runner=False, now=T0)
async def the_time_an_event_took(l):
    h, _ = await l.hook()

    async def median():
        return (await l.health(hook=h))["processing_p50_s"]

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


@scene("W60")
async def a_preview_says_only_what_is_there(l):
    rules = {**RULES, "schema": {"fields": {"id": {"type": "number", "required": True}}}, "mapping": {**RULES["mapping"], "none": "$.none"},
             "filter": {"all": [RULES["filter"], {"path": "$.id", "op": "exists"}]}}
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
