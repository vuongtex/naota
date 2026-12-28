"""What the owner reads in the log and on the settings page."""
import json
import re

import httpx

from webhook_testkit import case, run
from webhook_lab import Lab, lab
import webhook_words as words
from webhook_masking import MAX_DOTS, Masker, mask_scalar_text, mask_text

T0 = 1772420400.0
SCRIPT = "https://script.google.com/macros/s/AKfycbx_-1/exec"


def http(action_id="crm", **more):
    return {"id": action_id, "kind": "http", "url": f"https://{action_id}.vn/x", **more}


def answers(l, **codes):
    """Give each receiver (`crm` is crm.vn) its own HTTP status; the others say 200."""
    l.hub.attach(transport=httpx.MockTransport(lambda r: httpx.Response(codes.get(r.headers["host"].split(".")[0], 200), text="ok")))


def steps(event):
    out = {}
    for row in event["timeline"]:
        out.setdefault(row["step"], []).append(row["detail"])
    return out


async def resolve(l, event, outcome, note=""):
    await l.post("/webhooks/events/resolve", id=event["id"], outcome=outcome, note=note)
    return await l.event(event["id"])


@case("W25")
@lab
async def sentences_stay_readable(folder):
    for said, shown in (("Đơn A1 gửi 0901234567", "Đơn A1 gửi •••••••567"), ("mail lan.anh@shop.vn nhé", "mail l***@shop.vn nhé"),
                        ("gọi +84 912 345 678", "gọi ••••••••678"), ("gọi (028) 3822 1234", "gọi ••••••••234"), ("token=abc123", "token=••••")):
        assert mask_text(said) == shown, said
    for said in ("address is on a private network (192.168.100.25)", "Lan Anh, 12 Lê Lợi, đơn DH1023", "tổng 840.000.000đ, ngày 05-12-2026 09:15"):
        assert mask_text(said) == said
    async with Lab(folder) as l:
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


@case("W26")
@lab
async def short_order_codes_are_shown(folder):
    assert mask_scalar_text("Lan Anh") == "L••••••" and mask_scalar_text("a" * 50) == "a" + "•" * MAX_DOTS and MAX_DOTS == 12
    async with Lab(folder) as l:
        h, t = await l.hook()
        e = await l.run(h, t, {"order": {"id": "A1"}, "customer": {"name": "Lan Anh"}})
        assert json.loads(e["payload"]) == {"order": {"id": "A1"}, "customer": {"name": "L••••••"}}


@case("W27")
@lab
async def the_senders_key_is_listed(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        e = await l.run(h, t, key="don-A1-moi")
        assert e["idem_key"] == (await l.get("/webhooks/events", hook=h))["items"][0]["idem_key"] == "don-A1-moi"


@case("W28")
@lab
async def the_story_of_an_event(folder):
    async with Lab(folder, now=T0) as l:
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
        await l.post("/webhooks/events/replay", id=e["id"], confirm=True, revision=seen["revision"])
        await l.hub.wait_idle(5)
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


@case("W29")
@lab
async def nothing_pasted_means_the_last_event(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(target="tool", tool="send_note", tool_args={"to": "{{payload.who}}"})
        for nothing in ({}, {"payload": None}, {"payload": ""}, {"payload": " \n\t"}):
            assert await l.post("/webhooks/tool_try", id=h, **nothing) == {"ok": False, "error": "no_sample"}
        await l.run(h, t, {"who": "first"})
        await l.run(h, t, {"who": "last"})
        for nothing in ({}, {"payload": None}, {"payload": ""}, {"payload": " \n\t"}):
            out = await l.post("/webhooks/tool_try", id=h, **nothing)
            assert out["source"] == "last" and out["args"] == {"to": "last"}
        assert (await l.post("/webhooks/tool_try", id=h, payload='{"who":"me"}'))["source"] == "pasted"


@case("W30")
@lab
async def the_owner_says_it_is_done(folder):
    async with Lab(folder) as l:
        for code, before in ((500, "unknown"), (401, "blocked"), (400, "failed")):
            answers(l, crm=code)
            h, t = await l.hook(actions=[http()])
            e = await l.run(h, t)
            assert e["status"] == before
            why, e = e["error"], await resolve(l, e, "done", "đã nhập tay")
            assert (e["status"], e["result"], e["error"]) == ("done", "đã nhập tay", why) and why
            assert (e["branches"][0]["status"], e["branches"][0]["detail"]) == ("completed", "owner: đã nhập tay")
            seen = await l.post("/webhooks/events/replay", id=e["id"])
            assert seen["deliveries"][0]["already_succeeded"] is True and seen["may_repeat"] == ["crm"]
            e = await resolve(l, await l.run(h, t), "failed", "bỏ")
            want = ("cancelled", "cancelled") if before == "failed" else ("failed", "failed")
            assert (e["status"], e["branches"][0]["status"]) == want
        l.hub.attach(resolve=lambda host, port: (_ for _ in ()).throw(OSError("no such name")))
        h, t = await l.hook(actions=[http()], retry={"max_attempts": 1})
        e = await l.run(h, t)
        assert e["status"] == "dead"
        e = await resolve(l, e, "done")
        assert e["status"] == "done" and e["branches"][0]["status"] == "cancelled" and e["branches"][0]["detail"] == words.DETAIL["closed_bare"]


@case("W31")
@lab
async def what_a_replay_may_repeat(folder):
    async with Lab(folder) as l:
        answers(l, s5=500, s4=400)
        h, t = await l.hook(actions=[http("z"), http("s5"), http("s4"), http("a")])
        e = await l.run(h, t)
        seen = await l.post("/webhooks/events/replay", id=e["id"])
        assert seen["may_repeat"] == ["a", "s5", "z"]
        assert {d["action"]: (d["already_succeeded"], d["may_have_acted"]) for d in seen["deliveries"]} == {
            "z": (True, False), "a": (True, False), "s4": (False, False), "s5": (False, True)}


@case("W32")
@lab
async def a_plugin_target_names_its_handler(folder):
    async with Lab(folder) as l:
        out = await l.post("/webhooks/simulate", actions=[{"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}], payload="{}")
        assert out["deliveries"][0]["target"] == "crm/save"


@case("W33")
@lab
async def health_counts_what_is_open(folder):
    async with Lab(folder, now=T0) as l:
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
        got = (await l.get("/webhooks/health"))["health"]
        assert got["backlog"] == 5 and got["oldest_open_age_s"] == 30  # lost, closed, busy, ap, and the paused one
        assert [got[k] for k in ("dead", "unknown", "blocked", "retry_wait")] == [1, 1, 1, 1]
        assert got["errors_by_target"] == [{"action_id": n, "kind": "http", "n": 1} for n in ("closed", "lost", "refused")]
        # A second generation counts instead of the first one.
        lost = (await l.get("/webhooks/events", status="unknown"))["items"][0]
        answers(l)
        seen = await l.post("/webhooks/events/replay", id=lost["id"])
        await l.post("/webhooks/events/replay", id=lost["id"], confirm=True, revision=seen["revision"])
        await l.hub.wait_idle(5)
        assert (await l.get("/webhooks/health"))["health"]["unknown"] == 0
        with l.hub.store.tx() as con:  # written by the version before: it said "dead" and kept no receipt of the call
            con.execute("INSERT INTO events(id,hook_id,received_at,status,finished_at) VALUES('ev_old',?,?,'dead',?)", (paused, l.now - 3600, l.now))
            con.execute("INSERT INTO deliveries(event_id,action_id,kind,status) VALUES('ev_old','old','http','dead')")
            con.execute("INSERT INTO events(id,hook_id,received_at,status) VALUES('ev_older',?,?,'dead')", (paused, l.now - 90000))
            con.execute("INSERT INTO deliveries(event_id,action_id,kind,status) VALUES('ev_older','old','http','dead')")
        after = (await l.get("/webhooks/health"))["health"]
        assert after["dead"] == 2 and after["received"] == got["received"] + 1 and {"action_id": "old", "kind": "http", "n": 1} in after["errors_by_target"]


@case("W34")
@lab
async def failures_piling_up_are_shown(folder):
    async with Lab(folder, now=T0) as l:
        answers(l, crm=500)
        h, t = await l.hook(actions=[http()])

        async def shown():
            return (await l.get("/webhooks"))["hooks"][0]["breakers"]
        assert await shown() == []
        await l.run(h, t)
        await l.run(h, t)
        assert await shown() == [{"action": "crm", "open_until": 0, "fails": 2}]
        for _ in range(3):
            await l.run(h, t)
        row = (await shown())[0]
        assert row["fails"] == 5 and row["open_until"] > T0


@case("W35")
@lab
async def an_export_can_be_read_by_a_program(folder):
    async with Lab(folder) as l:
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


@case("W36")
@lab
async def closing_is_written_down(folder):
    async with Lab(folder) as l:
        for code, word in ((500, "resolve"), (400, "settle")):
            answers(l, crm=code)
            h, t = await l.hook(actions=[http()])
            for outcome in ("done", "failed"):
                e = await l.run(h, t)
                await resolve(l, e, outcome, "ghi chú " + outcome)
                row = (await l.get("/webhooks/audit", hook=h))["items"][0]
                assert (row["action"], row["detail"], row["event_id"]) == (f"{word}:{outcome}", "ghi chú " + outcome, e["id"])


@case("W37")
@lab
async def wrong_settings_are_explained(folder):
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
    ]
    async with Lab(folder) as l:
        for language in (0, 1):
            pick = (lambda vi, en: vi) if language == 0 else (lambda vi, en: en)
            l.hub.attach(pick=pick)
            for settings, sentence, lead, key, slots in wrong:
                out = await l.post("/webhooks", 400, name="Shop", target="task", text="x", **settings)
                assert out["error"] == words.ADMIN[sentence][language].format(error=lead + words.config_error(key, **slots)), (key, out)
        assert not (await l.get("/webhooks"))["hooks"]


@case("W38")
@lab
async def tools_that_call_tools_are_refused(folder):
    async with Lab(folder) as l:
        for name in ("naota_run_tool", "naota_search_tools"):
            want = {"ok": False, "error": words.ADMIN["tool_invalid"][1].format(error="action main: " + words.config_error("tool_indirect", name=name))}
            assert await l.post("/webhooks", 400, name="Shop", target="tool", tool=name, tool_args={}) == want
            h, _ = await l.hook(target="tool", tool="add_row", tool_args={})
            assert await l.post("/webhooks/update", 400, id=h, tool=name) == want


@case("W40")
@lab
async def an_idempotent_plugin_is_called_again(folder):
    seen = []

    def save(envelope, context):
        seen.append((envelope["delivery_id"], envelope["attempt"]))
        if len(seen) == 1:
            raise OSError("cut off")
        return {"status": "completed"}
    plug = {"id": "p", "kind": "plugin", "plugin": "crm", "handler": "save"}
    async with Lab(folder, now=T0, plugin_handler=lambda *_: {"call": save, "idempotent": True}) as l:
        h, t = await l.hook(actions=[plug])
        e = await l.run(h, t)
        assert e["branches"][0]["state"] == "retry_wait" and len(seen) == 1
        l.now += 100
        await l.hub.wait_idle(5)
        assert (await l.event(e["id"]))["status"] == "done" and [a for _, a in seen] == [1, 2] and seen[0][0] == seen[1][0]
        seen.clear()
        l.hub.attach(plugin_handler=lambda *_: {"call": save})
        assert (await l.run(h, t))["branches"][0]["state"] == "unknown" and len(seen) == 1


if __name__ == "__main__":
    run()
