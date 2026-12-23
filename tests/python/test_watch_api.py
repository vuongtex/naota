"""The addresses of the form and the chat tool naota_watch (watching section 6 and 8)."""
import importlib.util
import os

import watch_room as room
from fastapi import FastAPI
from fastapi.testclient import TestClient

import watch_desk
import watch_routes
from test_watch_desk import URL, Room
from web_address import PageError

FOLDER = os.path.join(room.ROOT, "system", "plugins", "naota-watch")
spec = importlib.util.spec_from_file_location("naota_watch_plugin", os.path.join(FOLDER, "plugin.py"))
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)


class Ctx:
    def __init__(self, vault_root="b1"):
        self.vault_root, self.tools = vault_root, {}

    def register_tool(self, name, description, handler, schema=None, min_mode="", emoji=""):
        self.tools[name] = (description, handler, schema, min_mode, emoji)


async def ask(brain="b1", **args):
    return await plugin.naota_watch(args, Ctx(brain))


def ready(**parts):
    r = Room(**parts)
    watch_desk.install(r.desk)
    return r


def test_addresses():
    r = ready(missing_channels=lambda: (False, "Telegram"))
    app = FastAPI()
    app.include_router(watch_routes.make_router(room.vi))
    with TestClient(app) as web:
        assert web.get("/watch").json() == {"ok": True, "watches": [], "channels_missing": "Telegram"}
        made = web.post("/watch", json={"url": URL, "summarize": True, "interval_min": None}).json()
        watch = made["watch"]
        assert made["ok"] and watch["brain"] == "/brains/brain" and watch["cond"] == "change"
        assert watch["summarize"] is True and watch["matched"] is False
        assert set(watch) == {"id", "brain", "title", "url", "cond", "value", "interval_min", "owner_chat", "summarize", "matched",
                              "status", "next_at", "last_at", "created_at", "last_alert_at", "last_hash", "timeless_hash", "alert_seq",
                              "failures", "fail_streak", "last_error", "checks", "last_alert", "login_id"}
        r.now += 1
        second = web.post("/watch", json={"url": URL, "brain": "b2"}).json()["watch"]
        assert [w["id"] for w in web.get("/watch").json()["watches"]] == [second["id"], watch["id"]], "newest first"
        assert [w["id"] for w in web.get("/watch?brain=b2").json()["watches"]] == [second["id"]]
        for path, body in (("/watch", {"url": URL}), ("/watch", {"url": URL, "cond": "la"}), ("/watch", []),
                           ("/watch/action", {"id": "w_0", "action": "pause"}), ("/watch/action", {"id": watch["id"], "action": "x"})):
            answer = web.post(path, json=body)
            assert answer.status_code == 400 and answer.json()["ok"] is False and answer.json()["error"], body
        assert web.post("/watch", content=b"{").status_code == 400
        act = {"id": watch["id"], "thua": 1}
        done = web.post("/watch/action", json={**act, "action": "check_now"}).json()["watch"]
        assert done["checks"] == 1 and done["result"] == "baseline"
        assert web.post("/watch/action", json={**act, "action": "pause"}).json()["watch"]["status"] == "paused"
        assert web.post("/watch/action", json={**act, "action": "delete"}).json() == {
            "ok": True, "watch": {"id": watch["id"], "deleted": True}}
        watch_desk.install(None)
        assert web.get("/watch").status_code == 400


async def test_tool_registration():
    ctx = Ctx()
    plugin.register(ctx)
    description, _, schema, mode, emoji = ctx.tools["naota_watch"]
    assert len(description) <= 1000 and mode == "safe" and emoji == "👁" and schema["required"] == ["op"]
    assert schema["properties"]["op"]["enum"] == ["check_now", "create", "delete", "list", "pause", "resume"]
    text = open(os.path.join(FOLDER, "plugin.yaml"), encoding="utf-8").read()
    for line in ("slug: naota-watch", "min_mode: safe", "enabled: true", "name:", "name_en:", "description:", "description_en:",
                 "version:", "naota_watch"):
        assert line in text


async def test_tool_create():
    r = ready(missing_channels=lambda: (False, "Telegram"), current_chat=lambda brain: "web:77",
              find_login=lambda url, ref: {"id": "tk_1", "name": ref})
    said = await ask(op="create", url=URL, login_id="Shop")
    [w] = await r.desk.list("b1")
    assert w["owner_chat"] == "web:77" and w["login_id"] == "tk_1" and not said.startswith("ERROR")
    for part in (w["id"], "web:77", "automatically", "30 seconds", "AI cost: none", "starting point", "Shop", "Telegram", "phone",
                 "Việc > AI làm > Lặp đều"):
        assert part in said, part
    r = ready()
    said = await ask(op="create", url=URL, condition="price_below", value="2 triệu", chat_id="", summarize=True)
    assert "Naota Core" in said and "one short AI remark" in said and "phone" not in said
    assert (await ask(op="create", url="https://nha/")).startswith("ERROR: trỏ vào mạng nội bộ")
    assert (await ask(op="create", url=URL, condition="price_below", value="?")).startswith("ERROR")


async def test_tool_list_and_other_brains():
    r = ready()
    for n in range(45):
        await r.add(url=f"https://u:mat@shop.example/{n}", title=f"Mục {n}")
    other = await r.add(brain="b2")
    said = await ask(op="list")
    assert said.count("\n- w_") == 40 and "5 more" in said and other not in said and "mat@" not in said and "every 60 min" in said
    unknown = await ask(op="pause", id="w_khongco")
    for op in ("pause", "resume", "delete", "check_now"):
        assert await ask(op=op, id=other) == unknown and unknown.startswith("ERROR:")
    assert r.row(other)["status"] == "active"


async def test_tool_check_now():
    r = ready()
    w = await r.add()
    assert "first time" in await ask(op="check_now", id=w)
    assert "nothing new" in await ask(op="check_now", id=w)
    r.pages[URL] = "khác hẳn"
    said = await ask(op="check_now", id=w)
    assert "has been alerted" in said and "khác hẳn" in said
    r.desk._busy[w] = False
    assert "right now" in await ask(op="check_now", id=w)
    r.desk._busy.clear()
    r.pages[URL] = PageError("sập rồi")
    assert "sập rồi" in await ask(op="check_now", id=w)
    r.desk.store.update(w, lambda _: {"login_id": "tk"})

    async def out(*_):
        return {"ok": False, "signed_out": True, "login": "S", "error": "hết hạn"}
    r.desk.open_with_login = out
    said = await ask(op="check_now", id=w)
    assert said.startswith("ERROR") and "PAUSED" in said and "hết hạn" in said
    assert "PAUSED" in await ask(op="list") and "hết hạn" in await ask(op="list")


async def test_tool_when_things_are_missing():
    ready()
    for op in ("create", "list"):
        assert (await ask(brain=None, op=op, url=URL)).startswith("ERROR")
    assert (await ask(op="nhay")).startswith("ERROR") and "id" in await ask(op="pause")
    watch_desk.install(None)
    said = await ask(op="list")
    assert said.startswith("ERROR") and "again" in said


if __name__ == "__main__":
    room.run(globals())
