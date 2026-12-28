"""Three tables of what customers already have: the words of a refused setting, what a rule decides, what a log hides."""
import json
import os

from webhook_testkit import case, run
from webhook_lab import HERE, Lab, lab
from webhook_json import parse_body
from webhook_masking import Masker


def VI(vi, en):
    return vi


def table(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as file:
        return json.load(file)


@case("W90")
@lab
async def refused_settings_keep_their_words(folder):
    tools = [{"name": "good", "params": []}, {"name": "naota_run_tool", "params": []}]
    async with Lab(folder, with_runner=False, pick=VI, list_tools=lambda brain, level: tools, workflow_exists=lambda brain, name: True) as l:
        wrong = []
        for number, row in enumerate(table("webhook_bad_settings.json")):
            data = {"name": "x", "brain": "/b", "target": "task", "text": "t", "level": "full"}
            data.update({"target": "tool", **row["input"]} if row["section"] == "tool" else {row["section"]: row["input"]})
            answer = await l.http.post("/webhooks", json=data)
            said = answer.json().get("error", "")
            if (answer.status_code, said) != (row["status"], row["error"] or ""):
                wrong.append(f"{number} {row['section']}: {answer.status_code} {said[:200]!r}, not {row['status']} {row['error'][:200]!r}")
            if answer.status_code == 200:
                await l.post("/webhooks/delete", id=answer.json()["hook"]["id"])
        assert not wrong, "\n".join(wrong)


@case("W90")
@lab
async def trying_uses_the_same_words(folder):
    async with Lab(folder, with_runner=False, pick=VI) as l:
        rows = table("webhook_bad_settings.json")
        for section in ("rules", "actions"):
            for row in [r for r in rows if r["section"] == section and r["status"] == 400][::7]:
                said = await l.post("/webhooks/simulate", 400, **{section: row["input"]})
                assert said["error"] == row["error"], (said, row)
        for row in [r for r in rows if r["section"] == "tool"]:
            assert (await l.post("/webhooks/tool_try", 400, **row["input"], payload="{}"))["error"] == row["error"]


@case("W100 W102 W103")
@lab
async def two_more_refusals(folder):
    tools = [{"name": "good", "params": []}]
    async with Lab(folder, with_runner=False, pick=VI, list_tools=lambda brain, level: tools) as l:
        long = [{"id": "t1", "kind": "tool", "tool": "good", "args": {f"a{n}": "x" * 1900 for n in range(5)}}]
        said = await l.post("/webhooks/simulate", 400, actions=long)
        assert said["error"].endswith("action t1: the arguments are longer than 8000 characters"), said
        for op in ("gt", "gte", "lt", "lte"):
            for more in ({"value": "5"}, {"value": "5", "as": "number"}, {"value": "5", "as": "string"}, {"value": "2026-01-31"}):
                rules = {"filter": {"path": "total", "op": op, **more}}
                said = await l.post("/webhooks/simulate", 400, rules=rules)
                assert said["error"].endswith(f"filter on total: `{op}` needs a number"), said


@case("W91")
@lab
async def rules_decide_as_before(folder):
    data = table("webhook_rule_cases.json")
    async with Lab(folder, with_runner=False) as l:
        wrong = []
        for number, (rules, which, want) in enumerate(data["cases"]):
            body, kind = data["bodies"][which]
            got = await l.post("/webhooks/simulate", rules=rules, payload=body, content_type=kind, actions=[{"id": "main", "kind": "ai"}])
            got["business_key"] = (got["business_key"] or {}).get("key")
            got = {k: got[k] for k in ("decision", "state", "reason", "reasons", "fields", "trace", "correlation", "would_run", "business_key")
                   if k == "fields" or got[k] not in ("", [], {}, None)}
            if got != want:
                wrong.append(f"{number} {rules} on body {which}:\n  {got}\n  {want}")
        assert not wrong, f"{len(wrong)} wrong\n" + "\n".join(wrong[:5])


def hidden_as(code, value):
    text = str(value)
    return {"k": text if isinstance(value, float) else value, "*": "••••", ".": "•" * len(text), "3": "•" * (len(text) - 3) + text[-3:],
            "b": text[:1] + "•" * min(max(len(text) - 1, 1), 12)}.get(code, code)


@case("W105")
def every_cell_is_hidden_as_before():
    data, wrong = table("webhook_mask_cases.json"), []
    for place, name, codes in data["leaves"]:
        for value, code in zip(data["values"], codes, strict=True):
            doc = {name: value}
            for part in reversed(place.split(".") if place else []):
                doc = {part[:-2]: [doc]} if part.endswith("[]") else {part: doc}
            seen = Masker().document(parse_body(json.dumps(doc).encode(), "application/json"))
            for part in place.split(".") if place else []:
                seen = seen[part[:-2]][0] if part.endswith("[]") else seen[part]
            want = hidden_as(code, value)
            if seen[name] != want or type(seen[name]) is not type(want):
                wrong.append((place, name, value, seen[name], want))
    assert not wrong, (len(wrong), wrong[:10])


@case("W105")
@lab
async def whole_bodies_are_hidden_as_before(folder):
    async with Lab(folder) as l:
        h, t = await l.hook()
        for body, kind, want in table("webhook_mask_cases.json")["whole"]:
            seen = (await l.run(h, t, body.encode(), content_type=kind))["payload"]
            assert seen == want, (body, seen, want)


@case("W105")
@lab
async def fields_arguments_and_exports_hide_the_same(folder):
    names = {"order_id": "$.o", "customerName": "$.items[0].name", "bill_to_phone": "$.o", "total": "$.n", "code": "$.o"}
    rules = {"mapping": names}
    body = {"o": "0901234567", "items": [{"name": "Lan Anh"}], "n": 10.5, "customer": {"phone": "0901234567"}}
    want = {"order_id": "•••••••567", "customerName": "L••••••", "bill_to_phone": "0•••••••••", "total": "10.5", "code": "0•••••••••"}
    args = {n: "{{fields.%s}}" % n for n in names}
    async with Lab(folder, list_tools=lambda brain, level: [{"name": "good", "params": []}]) as l:
        h, t = await l.hook(rules=rules, actions=[{"id": "t", "kind": "tool", "tool": "good", "args": args}])
        e = await l.run(h, t, body)
        assert e["fields"] == want, e["fields"]
        tried = await l.post("/webhooks/simulate", id=h, event=e["id"])
        assert tried["fields"] == want and tried["deliveries"][0]["args"] == want, tried
        assert {r["field"]: r["value"] for r in tried["trace"]["mapping"]} == want
        line = json.loads((await l.http.get("/webhooks/events/export", params={"body": "1"})).text.splitlines()[0])
        assert line["fields"] == want and line["payload"]["customer"] == {"phone": "0•••••••••"}, line


@case("W108")
def cells_are_judged_by_words_and_by_what_stands_above():
    def seen(doc):
        return Masker().document(doc)
    phone = "0901234567"
    # by pieces of the name, however it is joined
    for name in ("customerName", "bill_to_phone", "SenderInfo", "memberMobile", "SĐT", "Họ tên"):
        assert seen({name: "Lan Anh", "x": {name: {"id": "K7"}}}) == {name: "L••••••", "x": {name: {"id": "K•"}}}, name
    # money and counts stay under a person, not under an identity
    assert seen({"customer": {"total_spent": 5000, "level": 3, "deep": [{"qty": 2}]}, "card": {"total": 5000, "ok": True, "x": None}}) == {
        "customer": {"total_spent": 5000, "level": "•", "deep": [{"qty": 2}]}, "card": {"total": "•000", "ok": True, "x": None}}
    # goods: entries of a list and the blocks about them, nothing else
    assert seen({"products": [{"name": "Áo", "options": {"color": "đỏ"}, "extra": {"color": "đỏ"}, "list": [{"title": "a b"}], "buyer": {"title": "Lan"}}]}) == {
        "products": [{"name": "Áo", "options": {"color": "đỏ"}, "extra": {"color": "đ•"}, "list": [{"title": "a••"}], "buyer": {"title": "L••"}}]}
    # texts under names of time and of status have to look the part
    assert seen({"created_at": "Lan", "updated": "10:30", "date": phone, "status": "gọi Lan", "event_type": "order.paid", "status_at": "Lan Anh"}) == {
        "created_at": "L••", "updated": "10:30", "date": "•••••••567", "status": "g••••••", "event_type": "order.paid", "status_at": "Lan Anh"}
    assert seen({"id_personal": 123456, "taxId": 123456, "order_url": 123456, "id": "x lan@a.vn", "sku": "https://a.vn/o?t=1"}) == {
        "id_personal": "•••456", "taxId": "•••456", "order_url": "•••456", "id": "x l***@a.vn", "sku": "h••••••••••••"}
    long = "customer" + "x" * 300
    assert seen({long: {"id": "K7", "total": 5000}})[long] == {"id": "K•", "total": "•000"}
    # a value taken by its path is judged as in the whole body
    doc = {"items": [{"name": "Áo", "variant": {"size": "Lớn"}, "buyer": {"id": "K7"}}], "token": {"a": "b"}, "order": {"id": "A1", "name": "Lan"}}
    for path, want in (("$.items[0].name", "Áo"), ("items[*].name", ["Áo"]), ("items[0]", seen(doc)["items"][0]), ("items", seen(doc)["items"]),
                       ("items[0].variant.size", "Lớn"), ("items[0].buyer.id", "K•"), ("token.a", "••••"), ("order.id", "A1"), ("order.name", "L••")):
        value = {"$.items[0].name": "Áo", "items[*].name": ["Áo"], "items[0]": doc["items"][0], "items": doc["items"], "items[0].variant.size": "Lớn",
                 "items[0].buyer.id": "K7", "token.a": "b", "order.id": "A1", "order.name": "Lan"}[path]
        assert Masker().at_path(path, value) == want, path


@case("W106")
@lab
async def history_holds_what_was_not_turned_away(folder):
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"filter": {"path": "go", "op": "exists"}}, actions=[{"id": "main", "kind": "ai", "approve": True}])
        before = [{"run_id": f"r{n}", "at": n, "status": "ok", "result": f"lần {n} 0901234567"} for n in range(1, 30)]
        with l.hub.store.tx() as con:
            con.execute("UPDATE hooks SET config=json_set(config,'$.history',json(?)) WHERE id=?", (json.dumps(before), h))

        async def history():
            return next(x for x in (await l.get("/webhooks"))["hooks"] if x["id"] == h)["history"]
        old = await history()
        assert [r["at"] for r in old] == list(range(29, 9, -1)) and old[0]["result"] == "lần 29 •••••••567" and old[0]["status"] == "done"
        await l.run(h, t, {})
        waits = await l.run(h, t, {"go": 1})
        assert waits["status"] == "waiting" and [r["run_id"] for r in await history()] == [waits["id"]]
        for status in ("received", "queued", "cancelled"):
            with l.hub.store.tx() as con:
                con.execute("UPDATE events SET status=?, next_at=9e12 WHERE id=?", (status, waits["id"]))
            assert [r["status"] for r in await history()] == [status]


@case("W107")
@lab
async def the_story_names_the_unmet_conditions(folder):
    leaves = [{"path": "a", "op": "eq", "value": 1}, {"path": "b", "op": "eq", "value": 1}]
    async with Lab(folder) as l:
        h, t = await l.hook(rules={"filter": {"any": leaves}})

        async def story(body):
            e = await l.run(h, t, body)
            assert not [s for s in e["timeline"] if s["step"] == "duplicate_delivery"] and e["receipts"][0]["result"] == "accepted"
            return next(s["detail"] for s in e["timeline"] if s["step"] == "filter")
        assert await story({"a": 2}) == "a_mismatch, missing_field" and await story({}) == "missing_field"
        assert await story({"a": 1, "b": 1}) == "matched"


if __name__ == "__main__":
    run()
