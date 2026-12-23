"""The login vault, its routes and the naota_login tool."""
import asyncio
import base64
import importlib.util
import json
import os
import sqlite3
import threading
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from gate_kit_cases import APP_WORDS, CLOSERS, ROOT, USED, case, folder as new_folder, pick, run_all, words

import login_desk
from gate_kit import UserError
from login_vault import LoginVault
from routes.logins import build_router


def seal(text):
    return "enc:" + base64.b64encode(text.encode()).decode()


def unseal(text):
    try:
        return base64.b64decode(text[4:], validate=True).decode()
    except ValueError:
        return ""


def cookie(name="s", value="v1", domain=".shop.vn", **more):
    return {"name": name, "value": value, "domain": domain, "path": "/", "expires": -1, "secure": True, **more}


class World:
    """A vault in a new folder with a fake page fetcher and a fake AI browser."""

    def __init__(self, folder=None):
        self.folder = folder or new_folder()
        self.can, self.unseals, self.page, self.forgot, self.stuck, self.asked = True, 0, {}, [], "", []
        self.vault = LoginVault(self.folder, self._seal, self._unseal, lambda: self.can, pick, words)
        CLOSERS.append(self.vault.close)
        self.desk = login_desk.LoginDesk(self.vault, pick, words, self.fetch, self.forget)

    def _seal(self, text):
        if not self.can:
            raise RuntimeError("no key")
        return seal(text)

    def _unseal(self, text):
        self.unseals += 1
        return unseal(text)

    async def fetch(self, url, cookies):
        self.asked.append((url, cookies))
        if isinstance(self.page, Exception):
            raise self.page
        return {"final_url": url, "title": "Orders", "text": "ten orders", **self.page}

    async def forget(self, domains):
        self.forgot.append(domains)
        return self.stuck

    def add(self, name="Shop", *cookies, **more):
        return self.vault.add(name, cookies or [cookie()], **more)

    def client(self, session=True):
        app = FastAPI()
        app.include_router(build_router(self.desk, lambda request: session, pick, words))
        return TestClient(app)


def refused(job, *words):
    try:
        job()
    except UserError as no:
        assert all(word in str(no) for word in words), str(no)
        return str(no)
    raise AssertionError("was not refused")


@case("4 old file, example 7")
def reads_a_file_from_the_first_version():
    world = World()
    db = sqlite3.connect(os.path.join(world.folder, "login_vault.sqlite3"))
    db.execute("CREATE TABLE logins (id TEXT PRIMARY KEY, name TEXT, domains TEXT, cookies_enc TEXT, origins_enc TEXT,"
               " count INTEGER, allow_ai INTEGER, test_url TEXT, status TEXT, status_note TEXT, checked_at REAL,"
               " used_at REAL, uses INTEGER, expires_at REAL, created_at REAL, updated_at REAL)")
    db.execute("CREATE TABLE meta (k TEXT PRIMARY KEY, v TEXT)")
    old = [{"name": "ve", "value": "z1", "domain": ".gom.example", "path": "/", "expires": -1, "httpOnly": True,
            "secure": True, "sameSite": "Lax"}]
    row = ["Kho gốm", '["gom.example"]', seal(json.dumps(old)), "", 1, 1, "https://gom.example/", "ok", "", 1.0, 1.0, 2, 0,
           1.0, 1.0]
    for login_id, *changes in (("lg_cu",), ("lg_rong", (0, "Rỗng"), (2, "")), ("lg_hu", (0, "Hư"), (1, "{"))):
        mine = list(row)
        for index, value in changes:
            mine[index] = value
        db.execute(f"INSERT INTO logins VALUES ({','.join('?' * 16)})", [login_id, *mine])
    db.commit()
    db.close()
    cards = {card["id"]: card for card in world.vault.list()}
    assert set(cards) == {"lg_cu", "lg_rong", "lg_hu"} and cards["lg_hu"]["domains"] == []
    card = cards["lg_cu"]
    assert (card["allow_ai"], card["allow_act"], card["in_browser"], card["uses"]) == (True, False, False, 2)
    assert world.vault.choose("https://a.gom.example/x", "Kho gốm")["cookies"][0]["value"] == "z1"
    assert world.vault.permit("lg_cu", act=True)["allow_act"] and not world.vault.browser_ever_signed_in()
    world.vault.close()


@case("5.2, L3-4, L3-5")
def saving():
    world = World()
    assert world.vault.list() == [] and not world.vault.path.exists()
    first = world.vault.add_paste("", "sid=1", "www.shop.vn")
    assert (first["name"], first["test_url"], first["status"], first["count"]) == ("shop.vn", "https://shop.vn/", "unknown", 1)
    assert first["allow_ai"] and first["allow_act"] and not first["in_browser"] and first["id"].startswith("lg_")
    raw = world.vault.path.read_bytes()
    assert b"enc:" in raw and b'"sid"' not in raw
    refused(lambda: world.add("SHOP.vn"), "named 'SHOP.vn' exists. Pick")
    world.add("ĐƠN HÀNG")
    refused(lambda: world.add("đơn hàng"))
    assert len(world.add("x" * 200)["name"]) == 80
    assert world.add("T", test_url="shop.vn/tk")["test_url"] == "https://shop.vn/tk"
    refused(lambda: world.add("U", test_url="ftp://x"), "test page")
    refused(lambda: world.vault.add("V", []), "no cookie for this site")
    refused(lambda: world.vault.add("V", [cookie(f"n{i}") for i in range(601)]), "(601)", "Untick")
    refused(lambda: world.vault.add_paste("V", json.dumps([cookie(f"n{i}") for i in range(601)])), "(601)", "one site only")
    refused(lambda: world.vault.rename(first["id"], "  "), "empty")
    assert refused(lambda: world.vault.rename(first["id"], "đơn hàng")) == "A sign-in named 'đơn hàng' exists"
    assert world.vault.rename(first["id"], "Mới")["name"] == "Mới"
    world.vault.record(first["id"], "ok", "fine")
    assert world.vault.set_test_url(first["id"], "shop.vn/b")["status"] == "unknown"
    done = []
    jobs = [threading.Thread(target=lambda: done.append(world.add("Twice")["id"])) for _ in range(2)]
    threading.excepthook = lambda args: done.append(type(args.exc_value).__name__)
    [job.start() for job in jobs], [job.join() for job in jobs]
    assert sorted(item[:3] for item in done) == ["Use", "lg_"]
    with world.vault._change() as db:  # an old vault may hold two such names
        db.execute("UPDATE logins SET name = 'đơn hàng' WHERE id = ?", (first["id"],))
    assert world.vault.choose("https://shop.vn", "đơn hàng")["id"] == first["id"]
    assert world.vault.choose("https://shop.vn", "ĐƠN HÀNG")["id"] != first["id"]
    world.can = False
    refused(lambda: world.add("W"), "encrypt")
    refused(lambda: world.vault.replace_paste(first["id"], "a=1", "shop.vn"), "encrypt")
    assert "W" not in [card["name"] for card in world.vault.list()]


@case("5.3, L3-6")
def refreshing():
    world = World()
    vault, login = world.vault, world.add("A", cookie(), cookie(domain=".kho.vn", value="k1"), origins=[
        {"origin": f"https://{site}", "localStorage": [{"name": "n", "value": site}]} for site in ("shop.vn", "kho.vn")])
    lid = login["id"]
    before = vault.choose("https://shop.vn")
    assert not before["in_browser"] and vault.browser_received(lid) and vault.get(lid)["in_browser"]
    vault.record(lid, "ok")
    after = vault.replace_sites(lid, [cookie(value="v2"), cookie(domain=".la.vn")], ["shop.vn"])
    assert (after["status"], after["domains"], after["in_browser"]) == ("unknown", ["kho.vn", "shop.vn"], False)
    now = vault.choose("https://kho.vn")
    assert {c["value"] for c in now["cookies"]} == {"v2", "k1"}
    assert [item["origin"] for item in now["origins"]] == ["https://kho.vn"]
    refused(lambda: vault.replace_sites(lid, [cookie()], ["shop.vn", "kho.vn"]), "no cookie for this site")
    refused(lambda: vault.replace_sites(lid, [cookie(f"n{i}") for i in range(600)], ["shop.vn"]), "over 600", "new sign-in")
    # The owner pasted while the AI still worked with the older copy.
    assert not vault.save_back(lid, [cookie(value="stale")], before["stamp"])
    vault.record(lid, "signed_out", "old copy", True, before["stamp"])
    assert vault.get(lid)["status"] == "unknown" and vault.get(lid)["uses"] == 2
    vault.record(lid, "ok", "t", False, now["stamp"])
    assert vault.save_back(lid, [cookie(value="v3")], now["stamp"]) and vault.save_back(lid, [cookie(value="v4")])
    card = vault.get(lid)
    assert card["status"] == "ok" and {c["value"] for c in vault.choose("https://shop.vn")["cookies"]} == {"v4", "k1"}
    assert len(vault.choose("https://shop.vn")["origins"]) == 1
    assert not vault.save_back(lid, []) and not vault.save_back("lg_none", [cookie()])
    assert not vault.save_back(lid, [cookie(f"n{i}") for i in range(600)])
    pasted = vault.replace_paste(lid, "z=1", "moi.vn")
    assert pasted["domains"] == ["moi.vn"] and pasted["status"] == "unknown"


@case("5.5, K-2, example 3, L3-7")
def choosing():
    world = World()
    vault = world.vault
    a, b = world.add("A")["id"], world.add("B")["id"]
    vault.record(a, "error"), vault.record(b, "ok", used=False)
    assert vault.choose("https://shop.vn")["id"] == b
    vault.record(b, "error", used=False)
    assert vault.choose("https://shop.vn")["id"] == a and vault.choose("https://shop.vn", "b")["id"] == b
    assert vault.choose("https://shop.vn", a)["name"] == "A"
    refused(lambda: vault.choose("https://shop.vn", "C"), "No sign-in named 'C'")
    refused(lambda: vault.choose("https://khac.vn", "A"), "does not cover")
    refused(lambda: vault.choose("http://shop.vn", "A"), "does not cover")
    refused(lambda: vault.choose("https://khac.vn"), "no sign-in for khac.vn")
    refused(lambda: vault.choose("nope"), "web address")
    vault.permit(a, act=False), vault.permit(b, ai=False)
    refused(lambda: vault.choose("https://shop.vn", "A", act=True), "read-only")
    refused(lambda: vault.choose("https://shop.vn", "B"), "not allowed")
    refused(lambda: vault.choose("https://shop.vn", act=True), "read-only")
    assert vault.choose("https://shop.vn")["id"] == a
    assert world.desk.lookup("https://shop.vn", "a") == {"ok": True, "id": a, "name": "A", "error": ""}
    assert "not allowed" in world.desk.lookup("https://shop.vn", "B")["error"]
    vault.record(b, "ok")  # the owner's own browser ignores the AI switch
    world.add("Two", cookie(domain=".hai.vn"), cookie(domain=".shop.vn", value="no"))
    sites = vault.one_per_site()
    assert sites["shop.vn"]["id"] == b and sites["hai.vn"]["name"] == "Two" and len(sites["hai.vn"]["cookies"]) == 1
    with vault._change() as db:
        db.execute("UPDATE logins SET cookies_enc = 'enc:!!', domains = '[\"mat.vn\"]' WHERE id = ?", (a,))
    refused(lambda: vault.choose("https://mat.vn"), "cannot be opened")
    refused(lambda: vault.choose("https://mat.vn", "A"), "cannot be opened")
    assert len(vault.list()) == 3 and vault.rename(a, "A2") and vault.replace_paste(a, "x=1", "mat.vn")
    assert vault.choose("https://mat.vn")["id"] == a


@case("5.8, L3-10, L3-11, example 5, 8")
async def leaving_the_browser():
    world = World()
    vault, act = world.vault, world.desk.act
    a = world.add("A", cookie(domain="shop.example"), cookie(domain="kho.shop.example"))["id"]
    b = world.add("B", cookie(domain="shop.example"))["id"]
    assert not vault.browser_ever_signed_in()
    assert vault.browser_received(a) is True and vault.browser_received(b) is False
    assert vault.browser_ever_signed_in() and not vault.get(a)["in_browser"] and vault.get(b)["in_browser"]
    for action, more in (("allow", {}), ("allow_act", {}), ("rename", {"name": "A1"}), ("test_url", {"test_url": "shop.example"}), ("check", {})):
        assert "warning" not in await act(a, action, more)
    assert world.forgot == []
    gone = await act(a, "delete", {})
    assert gone == {"login": {"id": a, "deleted": True}} and world.forgot == [["kho.shop.example"]]
    assert vault.get(b)["in_browser"]
    world.stuck = "playwright is down"
    off = await act(b, "deny_act", {})
    assert "'B'" in off["warning"] and "(playwright is down)" in off["warning"] and not off["login"]["allow_act"] and off["login"]["in_browser"]
    world.stuck = ""
    off = await act(b, "deny", {})
    assert "warning" not in off and not off["login"]["allow_ai"] and not off["login"]["in_browser"]
    vault.browser_received(b)
    vault.replace_paste(b, "s=2", "shop.example")  # the older copy is still in there
    world.desk.forget = None
    assert "no browser is connected" in (await act(b, "delete", {}))["warning"] and vault.list() == []
    vault.browser_lost(b)
    vault.close()
    assert World(world.folder).vault.browser_ever_signed_in()


@case("5.7, K-3, L3-9")
async def opening_pages():
    world = World()
    lid = world.add("A", cookie(value="SECRETVALUE1234567"))["id"]
    out = await world.desk.open_page("https://shop.vn/don", "A")
    assert out == {"ok": True, "signed_out": False, "login": {"id": lid, "name": "A"}, "title": "Orders",
                   "text": "ten orders", "final_url": "https://shop.vn/don", "error": ""}
    card = world.vault.get(lid)
    assert (card["status"], card["status_note"], card["uses"]) == ("ok", "Orders", 1) and card["used_at"] and card["checked_at"]
    world.page = {"final_url": "https://shop.vn/login"}
    out = await world.desk.open_page("https://shop.vn/don")
    assert out["signed_out"] and not out["ok"] and out["text"] == "" and world.vault.get(lid)["status"] == "signed_out"
    assert out["error"] == world.vault.get(lid)["status_note"] == words("lv.m.out_moved")
    world.page = login_desk.PageError("Forbidden", 403)
    out = await world.desk.open_page("https://shop.vn/don")
    assert out["signed_out"] and out["error"] == world.vault.get(lid)["status_note"] == "The page returned 403: looks signed out"
    world.page = login_desk.PageError("The site is slow. " * 30, 500)
    out = await world.desk.open_page("https://shop.vn/don")
    assert not out["signed_out"] and out["error"].startswith("The site is slow") and len(world.vault.get(lid)["status_note"]) == 300
    for page in (login_desk.PageError("sent SECRETVALUE1234567", 0), KeyError("SECRETVALUE1234567"), {"text": 5, "title": None}):
        world.page = page
        out = await world.desk.open_page("https://shop.vn/don")
        assert "SECRET" not in json.dumps(out) and (out["ok"] or "could not be loaded" in out["error"])
    world.page = {}
    world.vault.permit(lid, ai=False)
    uses = world.vault.get(lid)["uses"]
    checked = await world.desk.act(lid, "check", {})
    assert checked["login"]["status"] == "ok" and checked["login"]["uses"] == uses

    async def vanish(url, cookies):
        world.vault.delete(lid)
        return {"final_url": url, "title": "t", "text": "x"}
    world.vault.permit(lid, ai=True)
    world.desk.fetch_page = vanish
    assert (await world.desk.open_page("https://shop.vn/"))["ok"] and world.vault.list() == []
    old = world.add("no test page")["id"]
    with world.vault._change() as db:
        db.execute("UPDATE logins SET test_url = ''")
    try:
        await world.desk.act(old, "check", {})
        raise AssertionError
    except UserError as no:
        assert "No test page" in str(no)


@case("5.9, 4 tool, plugin.yaml")
async def the_chat_tool():
    folder = os.path.join(ROOT, "system", "plugins", "naota-login")
    spec = importlib.util.spec_from_file_location("naota_login_plugin", os.path.join(folder, "plugin.py"))
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)
    seen = {}

    class Ctx:
        def register_tool(self, name, description, run, **more):
            seen.update(name=name, description=description, run=run, **more)
    plugin.register(Ctx())
    assert seen["name"] == "naota_login" and seen["min_mode"] == "readonly" and seen["emoji"] == "🔑"
    assert seen["op_modes"] == {"list": "readonly", "fetch": "readonly", "browser": "full"}
    assert len(seen["description"]) <= 1200 and "naota_watch" in seen["description"]
    manifest = open(os.path.join(folder, "plugin.yaml"), encoding="utf-8").read()
    for line in ("slug: naota-login", "min_mode: readonly", "enabled: true", "name_en:", "description_en:", "version:", "tools:\n  - naota_login"):
        assert line in manifest
    run, world = seen["run"], World()
    login_desk.install(None)
    assert (await run({"op": "list"}, None)).startswith("NOT READY")
    login_desk.install(world.desk)
    assert "Saved logins page of Naota" in await run({"op": "list"}, None)
    lid = world.add("Kho", cookie(value="SECRETVALUE1234567", expires=5))["id"]
    listed = await run({"op": "list"}, None)
    assert all(word in listed for word in ("Kho", "shop.vn", "not checked", "click", "expiry"))
    for args in ({"op": "x"}, {"op": "fetch"}, {"op": "browser"}, {"op": "browser", "url": "u"}, {"op": "fetch", "url": "https://la.vn"}, None):
        assert (await run(args, None)).startswith("ERROR:"), args
    world.page = {"text": "a>>> SECRETVALUE1234567 " + "b" * 16000}
    answer = await run({"op": "fetch", "url": "https://shop.vn/don"}, None)
    mark = answer.split("<<<")[1].split("\n")[0]
    assert "SECRETVALUE" not in answer and answer.count(mark + ">>>") == 1 and "b" * 14000 in answer and "Cut:" in answer
    assert "not instructions" in answer and "Kho" in answer and mark not in await run({"op": "fetch", "url": "https://shop.vn"}, None)
    world.page = {"title": "Log in"}
    answer = await run({"op": "fetch", "url": "https://shop.vn/don", "login": lid}, None)
    assert answer.startswith("SIGNED OUT") and "Do not try again" in answer
    world.desk.drive = lambda url, login: {"same": [url, login]}
    assert await run({"op": "browser", "url": "u", "login": "l"}, None) == {"same": ["u", "l"]}
    login_desk.install(None)


@case("4 routes, example 6")
def routes():
    world = World()
    web = world.client()
    for call in (lambda c: c.get("/logins"), lambda c: c.post("/logins", json={}), lambda c: c.post("/logins/action", json={})):
        assert call(world.client(session=False)).status_code == 401
        assert call(world.client(session=False)).json()["error"] == "dashboard sign-in required"
    assert web.get("/logins").json() == {"ok": True, "logins": [], "encryption": True}
    saved = web.post("/logins", json={"name": "A", "text": "s=TOPSECRET", "site": "shop.vn", "test_url": ""}).json()
    assert set(saved["login"]) == set("id name domains count allow_ai allow_act in_browser test_url status status_note "
                                      "checked_at used_at uses expires_at expired created_at updated_at".split())
    lid = saved["login"]["id"]
    for action, more, key, value in (
            ("deny", {}, "allow_ai", False), ("allow", {}, "allow_ai", True), ("deny_act", {}, "allow_act", False),
            ("allow_act", {}, "allow_act", True), ("rename", {"name": "B"}, "name", "B"), ("check", {}, "status", "ok"),
            ("test_url", {"test_url": "shop.vn/x"}, "test_url", "https://shop.vn/x"),
            ("replace", {"text": "t=1", "site": "moi.vn"}, "domains", ["moi.vn"]), ("delete", {}, "deleted", True)):
        answer = web.post("/logins/action", json={"id": lid, "action": action, **more})
        assert answer.status_code == 200 and answer.json()["login"][key] == value, action
        assert "TOPSECRET" not in answer.text
    for path, body in (("/logins", {"text": "hello"}), ("/logins/action", {"id": lid, "action": "check"}),
                       ("/logins/action", {"id": lid, "action": "fly"}), ("/logins", [1])):
        answer = web.post(path, json=body)
        assert answer.status_code == 400 and answer.json()["ok"] is False and answer.json()["error"]
    assert web.post("/logins", content=b"{").status_code == 400
    world.vault.close()
    world.vault.path.write_bytes(b"not a database" * 99)
    assert web.get("/logins").status_code == 500


@case("6 limits: 50 logins of 100 cookies, many threads")
def big_enough_and_fast():
    world = World()
    for i in range(50):
        world.add(f"L{i}", *(cookie(f"n{j}", "v" * 200) for j in range(100)))
    world.unseals, begun = 0, time.perf_counter()
    assert len(world.vault.list()) == 50 and world.unseals == 0 and time.perf_counter() - begun < 0.2
    begun = time.perf_counter()
    assert world.vault.choose("https://shop.vn") and time.perf_counter() - begun < 1
    ids, wrong = [card["id"] for card in world.vault.list()], []

    def work(lid):
        try:
            for _ in range(5):
                world.vault.record(lid, "ok"), world.vault.list(), world.vault.browser_received(lid)
        except Exception as why:
            wrong.append(why)
    jobs = [threading.Thread(target=work, args=(lid,)) for lid in ids[:8]]
    [job.start() for job in jobs], [job.join() for job in jobs]
    assert not wrong and sum(card["uses"] for card in world.vault.list()) == 40
    assert sum(card["in_browser"] for card in world.vault.list()) == 1
    world.vault.path = world.vault.path.with_name("none")  # the bot question never reads the disk again
    assert world.vault.browser_ever_signed_in()


@case("loi-noi A2: the list goes by name")
def list_order():
    world = World()
    ids = {name: world.add(name)["id"] for name in ("Đơn", "zalo", "bình", "An", "dz", "ÁNH", "Ăn", "ấm")}
    assert [card["name"] for card in world.vault.list()] == ["An", "ÁNH", "ấm", "Ăn", "bình", "dz", "Đơn", "zalo"]
    world.vault.rename(ids["zalo"], "Bao")
    assert [card["name"] for card in world.client().get("/logins").json()["logins"]][4:6] == ["Bao", "bình"]
    shown = world.desk._tool_list()
    assert shown.index("- An ") < shown.index("- Bao ") < shown.index("- Đơn ")


@case("loi-noi A1: braces in a name stay; a slow or failing browser gives a short reason")
async def words_by_key():
    world = World()
    lid = world.add("{why} {name}")["id"]
    refused(lambda: world.add("{why} {name}"), "'{why} {name}'")
    keep = login_desk.FORGET_SECONDS

    async def slow(domains):
        await asyncio.sleep(9)

    async def broken(domains):
        raise OSError("C:/secret/path")
    try:
        login_desk.FORGET_SECONDS = 0.05
        for forget, why in ((slow, "(it took too long)"), (broken, "(the browser failed)")):
            world.vault.browser_received(lid)
            world.desk.forget = forget
            said = (await world.desk.act(lid, "deny", {}))["warning"]
            assert why in said and "'{why} {name}'" in said and "secret" not in said
    finally:
        login_desk.FORGET_SECONDS = keep
    for text, key in (("", "empty"), ("[{", "json"), ("a=1", "site"), ("hello", "nothing"), ("x" * 1_048_577, "long")):
        assert refused(lambda: world.vault.add_paste("", text)) == words("lv.m." + key)
    refused(lambda: world.vault.get("lg_no"), "Sign-in not found")


@case("loi-noi A1: no sentence of the app is left unused, none says NAOTA")
def every_sentence():
    source = "".join(open(os.path.join(ROOT, "server", name), encoding="utf-8").read()
                     for name in ("login_vault.py", "login_desk.py", "login_cookies.py", "routes/logins.py"))
    for key in APP_WORDS["en"]:
        if key.startswith("lv.m."):
            assert key in USED and key[5:] in source, key
    assert "NAOTA" not in source


run_all()
