"""Managing webhooks and trying them out."""
import json

from webhook_testkit import case, run
from webhook_lab import Lab, lab
from webhook_words import ADMIN

HOOK_KEYS = set("""id name brain target workflow text tool tool_args level chat_id enabled paused revision legacy created_at count last_at last_status url
token_header query_token history unknown blocked waiting failed open rules actions verify adapter_status notify limits ai_per_hour ai_per_day ai_triage
retention_days retry expire_after_h digest_timezone breakers""".split())
ORDER = {"id": 15, "customer": {"name": "Lan", "phone": "0912345678"}, "items": [{"name": "Áo", "qty": 2}], "note": "gọi trước", "order_id": "DH1"}


def is_error(out, key):
    """The answer is the sentence of this key, whatever its wording and slots."""
    parts = [p for p in __import__("re").split(r"{\w+}", ADMIN[key][1]) if p]
    return out["ok"] is False and all(p in out["error"] for p in parts)


@case("K1 K3 K30")
@lab
async def the_addresses(folder):
    async with Lab(folder, with_runner=False) as l:
        r = await l.http.request("HEAD", "/webhooks/events/export")
        assert r.status_code == 405 and "GET" in r.headers["allow"]
        for path in ("/webhooks", "/webhooks/events", "/webhooks/events/ev_1", "/webhooks/health", "/webhooks/audit", "/webhooks/tools"):
            r = await l.http.request("HEAD", path)
            assert r.status_code == 405 and "GET" in r.headers["allow"], path
        assert not (await l.get("/openapi.json")).get("paths")
        assert not l.sql("SELECT 1 FROM audit")


@case("K2 K12")
@lab
async def only_json_is_listened_to(folder):
    async with Lab(folder, with_runner=False) as l:
        hook, _ = await l.hook()
        for kind in ("text/plain", "application/x-www-form-urlencoded", "multipart/form-data", ""):
            r = await l.http.post("/webhooks/delete", content=json.dumps({"id": hook}), headers={"content-type": kind})
            assert r.status_code == 200 and r.json() == {"ok": False}
        for broken in (b"{", b"\xff", b"[1]", b"null", b"[" * 100000):
            r = await l.http.post("/webhooks/delete", content=broken, headers={"content-type": "application/json"})
            assert r.json() == {"ok": False}
        assert len((await l.get("/webhooks"))["hooks"]) == 1
        assert (await l.post("/webhooks/delete", id=hook)) == {"ok": True}


@case("K6 K7 K16 K15 K18 N12")
@lab
async def creating(folder):
    async with Lab(folder, with_runner=False) as l:
        out = await l.post("/webhooks", target="task", text="x" * 6000, name=" ")
        hook = out["hook"]
        assert set(out) == {"ok", "hook", "token"} and set(hook) == HOOK_KEYS and hook["name"] == "Webhook" and len(hook["text"]) == 5000
        assert hook["id"].startswith("wh_") and len(hook["id"]) == 15 and hook["url"] == "/hooks/" + hook["id"]
        assert hook["level"] == "full" and hook["notify"] == "all" and hook["ai_triage"] is False and hook["revision"] == 1
        assert hook["limits"] == {"per_minute": 300, "burst": 100, "per_hour": 0, "per_day": 0, "backlog": 10000, "backlog_mb": 256, "body_kb": 256}
        assert (hook["ai_per_hour"], hook["ai_per_day"], hook["retention_days"], hook["expire_after_h"]) == (30, 0, 30, 0)
        tool = await l.post("/webhooks", target="tool", tool="add_row", name="n" * 200)
        assert tool["hook"]["notify"] == "errors_only" and len(tool["hook"]["name"]) == 120
        edited = await l.post("/webhooks/update", id=hook["id"], name="n" * 300)
        assert len(edited["hook"]["name"]) == 200 and edited["hook"]["revision"] == 2
        assert [r[0] for r in l.sql("SELECT revision FROM hook_revisions WHERE hook_id=? ORDER BY 1", (hook["id"],))] == [1, 2]
        l.hub.attach(base_url=lambda request: str(request.base_url))
        assert (await l.get("/webhooks"))["hooks"][0]["url"].startswith("http")
        l.hub.attach(base_url=None)
        listed = await l.get("/webhooks")
        assert [h["id"] for h in listed["hooks"]] == [hook["id"], tool["hook"]["id"]] and "token" not in listed["hooks"][0]
        await l.post("/webhooks/update", id=hook["id"], brain="Shop")
        assert len((await l.get("/webhooks", brain="Shop"))["hooks"]) == 1
        for _ in range(98):
            await l.hook()
        assert is_error(await l.post("/webhooks", 400, target="task", text="x"), "hook_limit")


@case("K5 K15 K17 C30 C31 C34")
@lab
async def refusals(folder):
    async with Lab(folder, with_runner=False) as l:
        async def new(key, **data):
            out = await l.post("/webhooks", 400, **{"target": "task", "text": "t", **data})
            assert is_error(out, key), (key, out)
        await new("need_target", target="")
        await new("need_target", target="other")
        await new("need_text", text=" ")
        await new("need_workflow", target="workflow")
        await new("workflow_missing", target="workflow", workflow="gone")
        await new("need_tool", target="tool")
        await new("tool_invalid", target="tool", tool="add_row", tool_args={"a": "{{nope.x}}"})
        await new("tool_invalid", target="tool", tool="naota_run_tool")
        await new("tool_unavailable", target="tool", tool="missing")
        await new("tool_unavailable", actions=[{"id": "t", "kind": "tool", "tool": "missing"}])
        await new("bad_level", level="root")
        await new("rules_invalid", rules={"nonsense": 1})
        await new("actions_invalid", actions=[{"id": "a"}])
        await new("verify_invalid", verify={"provider": "zalo"})
        await new("verify_invalid", verify={"provider": "github", "secret": "short"})
        await new("verify_invalid", verify={"provider": "github"})
        await new("bad_notify", notify="sometimes")
        await new("bad_limits", limits=[1])
        await new("bad_limits", limits={"per_second": 1})
        await new("bad_ai_triage", ai_triage="yes")
        await new("bad_timezone", digest_timezone="Mars/Base")
        await new("bad_retry", retry=[1])
        for delays in ([], [0], [86401], [1] * 7, "60"):
            await new("bad_delays", retry={"delays_s": delays})
        for jitter in (-0.1, 0.51, "a"):
            await new("bad_jitter", retry={"jitter_ratio": jitter})
        ranges = {"per_minute": (1, 6000), "burst": (1, 1000), "per_hour": (0, 100000), "per_day": (0, 1000000), "backlog": (1, 100000),
                  "backlog_mb": (1, 1024), "body_kb": (1, 2048)}
        hook, _ = await l.hook()
        for name, (low, high) in ranges.items():
            for value in (low - 1, high + 1, "x", 1.5, True):
                out = await l.post("/webhooks/update", 400, id=hook, limits={name: value})
                assert is_error(out, "limit_range") and name in out["error"] and str(high) in out["error"]
            for value in (low, high):
                assert (await l.post("/webhooks/update", id=hook, limits={name: value}))["hook"]["limits"][name] == value
        for name, (low, high) in {"ai_per_hour": (0, 1000), "ai_per_day": (0, 20000), "retention_days": (1, 365), "expire_after_h": (0, 720)}.items():
            for value in (low - 1, high + 1):
                assert is_error(await l.post("/webhooks/update", 400, id=hook, **{name: value}), "value_range")
            for value in (low, high):
                assert (await l.post("/webhooks/update", id=hook, **{name: value}))["hook"][name] == value
        for name, (low, high) in {"max_attempts": (1, 10), "deadline_h": (1, 720)}.items():
            for value in (low - 1, high + 1):
                assert is_error(await l.post("/webhooks/update", 400, id=hook, retry={name: value}), "value_range")
            assert (await l.post("/webhooks/update", id=hook, retry={name: high}))["hook"]["retry"][name] == high
        await l.post("/webhooks/update", id=hook, retry={"delays_s": [1, 2, 3, 4, 5, 86400], "jitter_ratio": 0.5})
        l.hub.attach(list_tools=lambda *a: 1 / 0)
        assert is_error(await l.post("/webhooks", 503, target="tool", tool="add_row"), "tool_list_unreadable")
        l.hub.attach(pick=lambda vi, en: vi)
        assert (await l.post("/webhooks", 400, target=""))["error"] == ADMIN["need_target"][0]


@case("K8 K9 K10 K11 K32 L3-28")
@lab
async def editing(folder):
    async with Lab(folder, with_runner=False) as l:
        rules = {"filter": {"path": "$.a", "op": "exists"}, "mapping": {"code": "$.order_id"}, "dedup": {"fields": ["code"]}}
        actions = [{"id": "crm", "kind": "http", "url": "https://a.vn", "headers": {"X-K": "keep-me"}}, {"id": "t", "kind": "tool", "tool": "add_row"}]
        hook, token = await l.hook(rules=rules, actions=actions, verify={"provider": "github", "secret": "github-key"}, limits={"burst": 5})
        shown = (await l.get("/webhooks"))["hooks"][0]
        assert shown["verify"]["secret"] == "••••" and shown["verify"]["previous"] is False and shown["adapter_status"] == "spec"
        settable = {k: shown[k] for k in ("name brain target workflow text level chat_id tool tool_args token_header enabled rules actions verify notify limits "
                                          "ai_per_hour ai_per_day ai_triage retention_days retry expire_after_h digest_timezone").split()}
        same = (await l.post("/webhooks/update", id=hook, revision=1, **settable))["hook"]  # what the page got can be sent back
        assert {**same, "revision": 1} == shown and l.hub.vault.get(hook + "/a/crm/X-K") == "keep-me"
        r = await l.post("/webhooks/update", 409, id=hook, revision=1, name="late")
        assert is_error(r, "edited_elsewhere") and "2" in r["error"]
        await l.post("/webhooks/update", id=hook, name="no revision, no check")
        assert (await l.get("/webhooks"))["hooks"][0]["rules"] == shown["rules"]  # what is not sent stays
        for value, want in (("false", False), ("on", True), ("0", False), (1, True), ("off", False), (True, True)):
            assert (await l.post("/webhooks/update", id=hook, enabled=value))["hook"]["enabled"] is want
        await l.post("/webhooks/update", id=hook, verify={"provider": "github", "secret": "github-key2"})
        assert (await l.get("/webhooks"))["hooks"][0]["verify"]["previous"] is True
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET config='{\"target\":' WHERE id=?", (hook,))
        assert (await l.post("/webhooks/update", id=hook, enabled=False))["hook"]["enabled"] is False
        await l.post("/webhooks/update", 503, id=hook, name="x")
        assert (await l.post("/webhooks/pause", id=hook, paused=True))["hook"]["paused"] is True
        assert (await l.post("/webhooks/pause", 404, id="wh_no", paused=True))["error"] == "not found"
        for path in ("update", "rotate", "simulate", "test", "tool_try"):
            assert is_error(await l.post("/webhooks/" + path, 404, id="wh_no", enabled=False, confirm=True, tool="add_row"), "hook_not_found"), path
        plain, old = await l.hook()
        fresh = (await l.post("/webhooks/rotate", id=plain))["token"]
        await l.call(plain, old, status=401)
        await l.call(plain, fresh)
        audit = (await l.get("/webhooks/audit", hook=hook))["items"]
        assert {a["action"] for a in audit} >= {"create_hook", "update_hook", "enable", "pause"}
        assert set(audit[0]) == {"at", "action", "hook_id", "event_id", "detail"} and token not in json.dumps(audit)


@case("K12 K13 N36")
@lab
async def deleting_and_the_master_key(folder):
    import base64
    import os
    async with Lab(folder, with_runner=False) as l:
        a, _ = await l.hook(verify={"provider": "github", "secret": "github-key"})
        b, _ = await l.hook(verify={"provider": "github", "secret": "other-key"})
        assert (await l.post("/webhooks/secrets/rotate")) == {"ok": True, "rewrapped": 2}
        await l.post("/webhooks/delete", id=a)
        assert list(json.load(open(l.hub.vault.path))["items"]) == [b + "/verify"]
        assert (await l.post("/webhooks/delete", id=a)) == {"ok": False}
        os.environ["NAOTA_WH_MASTER_KEY"] = base64.b64encode(b"k" * 32).decode()
        try:
            r = await l.post("/webhooks/secrets/rotate", 409)
            assert r["ok"] is False and "NAOTA_WH_MASTER_KEY" in r["error"]
        finally:
            del os.environ["NAOTA_WH_MASTER_KEY"]


@case("K14 K44")
@lab
async def the_tool_list(folder):
    async with Lab(folder, with_runner=False) as l:
        tools = (await l.get("/webhooks/tools", brain="", level="full"))["tools"]
        assert [t["name"] for t in tools] == ["add_row", "send_note"] and len(tools[1]["description"]) == 200
        assert tools[1]["params"] == [{"name": "to", "type": "string", "required": True}, {"name": "text", "type": "string", "required": False}]
        await l.get("/webhooks/tools", 400, level="root")
        asked = []
        l.hub.attach(list_tools=lambda brain, level: asked.append((brain, level)) or [{"name": "x", "params": [{"name": str(i)} for i in range(25)]}])
        hook, _ = await l.hook(brain="Shop", level="auto")
        assert len((await l.get("/webhooks/tools", id=hook))["tools"][0]["params"]) == 20 and asked[-1] == ("Shop", "auto")
        l.hub.attach(list_tools=None)
        await l.get("/webhooks/tools", 503)


@case("K19 K20 K21")
@lab
async def simulating_changes_nothing(folder):
    async with Lab(folder) as l:
        rules = {"mapping": {"code": "$.order_id", "phone": "$.customer.phone"}, "dedup": {"fields": ["code"]}, "correlation": "$.order_id"}
        actions = [{"id": "ai", "kind": "ai"}, {"id": "crm", "kind": "http", "url": "https://a.vn/x?key=url-secret", "headers": {"X-K": "header-secret"},
                                              "depends_on": ["ai"], "when": {"path": "$.id", "op": "eq", "value": 1}},
                   {"id": "t", "kind": "tool", "tool": "send_note", "args": {"to": "{{fields.phone}}"}}]
        hook, token = await l.hook(rules=rules, actions=actions)
        event = await l.run(hook, token, ORDER)
        counts = lambda: [l.sql(f"SELECT COUNT(*) FROM {t}")[0][0] for t in ("events", "receipts", "biz_keys", "audit", "ai_runs", "deliveries")]  # noqa: E731
        before, calls = counts(), len(l.ai)
        out = await l.post("/webhooks/simulate", id=hook, payload=dict(ORDER, order_id="DH2"))
        assert set(out) == {"ok", "decision", "state", "reason", "reasons", "fields", "trace", "business_key", "correlation", "would_run", "deliveries", "prompt"}
        assert (out["decision"], out["would_run"], out["correlation"], out["fields"]["phone"]) == ("run", True, "DH2", "0912345678")
        assert set(out["business_key"]) == {"scope", "key"} and "Handle the order" in out["prompt"]
        rows = {d["action"]: d for d in out["deliveries"]}
        assert set(rows["crm"]) == {"action", "kind", "runs", "why_not", "depends_on", "needs_approval", "target"}
        assert rows["crm"]["depends_on"] == [{"id": "ai", "on": "succeeded"}] and not rows["crm"]["runs"] and rows["crm"]["why_not"]
        assert rows["t"]["needs_approval"] and rows["t"]["args"] == {"to": "0912345678"} and rows["t"]["target"] == "send_note"
        assert "secret" not in json.dumps(out)
        out = await l.post("/webhooks/simulate", id=hook, payload=ORDER)
        assert out["duplicate_of"] == event["id"] and not out["would_run"] and out["state"] == "ignored"
        out = await l.post("/webhooks/simulate", brain="Shop", rules={"filter": {"path": "$.a", "op": "exists"}}, payload="a=1",
                           content_type="application/x-www-form-urlencoded")
        assert out["decision"] == "run"
        out = await l.post("/webhooks/simulate", id=hook, rules={"filter": {"path": "$.a", "op": "exists"}}, payload={})
        assert (out["decision"], out["state"], out["would_run"]) == ("filtered", "ignored", False) and out["reason"] and "prompt" not in out
        assert counts() == before and len(l.ai) == calls and not l.requests
        out = await l.post("/webhooks/simulate", id=hook, event=event["id"])
        assert out["masked"] is True and out["prompt_hidden"] is True and "prompt" not in out
        text = json.dumps(out, ensure_ascii=False)
        assert "0912345678" not in text and "Lan" not in text and "DH1" in text
        out = await l.post("/webhooks/simulate", id=hook, event=event["id"], raw=True)
        assert out["masked"] is False and "0912345678" in json.dumps(out)
        assert (await l.get("/webhooks/audit"))["items"][0]["action"] == "simulate_raw"
        await l.post("/webhooks/simulate", 400, event=event["id"])
        await l.post("/webhooks/simulate", 400, id=hook, rules={"bad": 1})
        other, _ = await l.hook()
        await l.post("/webhooks/simulate", 404, id=other, event=event["id"])
        await l.post("/webhooks/simulate", 413, id=hook, payload="x" * (2048 * 1024 + 1))
        with l.hub.store.tx() as con:
            con.execute("UPDATE events SET body=x''")
        assert (await l.post("/webhooks/simulate", 409, id=hook, event=event["id"]))["error"] == "body_pruned"


@case("K22")
@lab
async def the_test_button(folder):
    async with Lab(folder) as l:
        hook, token = await l.hook(rules={"dedup": {"fields": ["n"]}, "mapping": {"n": "$.note"}})
        out = await l.post("/webhooks/test", id=hook)
        assert out["preview"] is True and "deliveries" in out and not l.sql("SELECT 1 FROM events")
        out = await l.post("/webhooks/test", id=hook, confirm=True)
        assert (out["accepted"], out["state"], out["event_id"]) == (True, "received", out["run_id"])
        await l.hub.wait_idle(5)
        event = await l.event(out["event_id"], raw=True)
        assert event["source"] == "test" and event["status"] == "done"
        assert json.loads(event["payload"]) == {"test": True, "note": "sample event sent from the Naota dashboard"}
        assert (await l.run(hook, token, {"note": "sample event sent from the Naota dashboard"}))["status"] == "done"  # tests take no real key


@case("K23 K32")
@lab
async def trying_a_tool(folder):
    async with Lab(folder) as l:
        hook, token = await l.hook(target="tool", tool="send_note", tool_args={"to": "{{payload.customer.phone}}"})
        assert (await l.post("/webhooks/tool_try", id=hook)) == {"ok": False, "error": "no_sample"}
        assert (await l.post("/webhooks/tool_try", id=hook, payload=ORDER)) == {"ok": True, "source": "pasted", "args": {"to": "0912345678"}}
        assert not l.calls
        await l.run(hook, token, ORDER)
        out = await l.post("/webhooks/tool_try", id=hook, tool_args={"to": "x{{payload.id}}"}, run=True)
        assert (out["source"], out["args"], out["status"], out["result"]) == ("last", {"to": "x15"}, "completed", '{"ok": true}') and "detail" in out
        await l.post("/webhooks/tool_try", id=hook)
        assert [a["action"] for a in (await l.get("/webhooks/audit"))["items"]][:2] == ["tool_try", "tool_try_run"]
        out = await l.post("/webhooks/tool_try", id=hook, tool_args={"to": "{{payload.nope}}"})
        assert out["ok"] is False and "nope" in out["error"]
        for text, want in (("ERROR: bị chặn", "blocked"), ("ERROR: vượt giới hạn tần suất", "retry"), ("ERROR: gọi tool lỗi", "unknown"), ("ERROR: x", "failed")):
            l.tool_answer = text
            assert (await l.post("/webhooks/tool_try", brain="Shop", level="auto", tool="add_row", payload={}, run=True))["status"] == want
        assert l.calls[-1][:3] == ("Shop", "auto", "add_row")


if __name__ == "__main__":
    run()
