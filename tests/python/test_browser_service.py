"""The owner's browser on the server, driven through its wire against a pretend Chrome."""
import asyncio
import json
import os
import struct
import subprocess
import sys
import time

from browser_kit import ROOT, Skip, case, run_all
from fake_chrome import FakeChrome, fake_program

import browser_engine
import browser_process
import browser_screen
import browser_service
from browser_config import SLOW_FILE_SECONDS, Config, resolve_address
from browser_identity import View
from browser_input import read_action
from browser_service import BrowserService, Needs


class Vault:
    class Error(Exception):
        pass

    def __init__(self, logins=None):
        self.logins = logins or {}  # id -> name, cookies, check_url
        self.calls, self.full, self.encrypts, self.slow = [], False, True, 0

    def site_of(self, host):
        return ".".join(host.lstrip(".").split(".")[-2:])

    def pick_for_load(self):
        chosen = {}
        for key, login in self.logins.items():
            for cookie in login["cookies"]:
                chosen.setdefault(self.site_of(cookie["domain"]), {"id": key, "name": login["name"], "cookies": login["cookies"]})
        return chosen

    def to_browser(self, cookies):
        if any(c["name"] == "ODD" for c in cookies):
            raise ValueError
        return [dict(c) for c in cookies]

    def from_browser(self, cookies):
        time.sleep(self.slow)
        return [dict(c) for c in cookies]

    def looks_signed_out(self, url, title):
        return "login" in url or "Sign in" in title

    def list(self):
        return [{"id": k, "name": v["name"], "domains": sorted({c["domain"] for c in v["cookies"]})} for k, v in self.logins.items()]

    def read(self, key):
        login = self.logins.get(key)
        return login and {"check_url": login.get("check_url", ""), "domains": sorted({c["domain"] for c in login["cookies"]})}

    def _put(self, key, cookies, sites):
        old = [c for c in self.logins[key]["cookies"] if self.site_of(c["domain"]) not in sites]
        self.logins[key]["cookies"] = old + cookies

    def create(self, name, cookies, check_url):
        key = f"new{len(self.logins)}"
        self.logins[key] = {"name": name, "cookies": cookies, "check_url": check_url}
        return {"id": key, "name": name}

    def replace(self, key, cookies, sites):
        self._put(key, cookies, sites)
        return {"id": key, "name": self.logins[key]["name"]}

    def save_back(self, key, cookies, sites):
        self.calls.append((key, sorted(c["value"] for c in cookies), sorted(sites)))
        if not self.full:
            self._put(key, cookies, sites)
        return not self.full

    def can_encrypt(self):
        return self.encrypts


def cookie(domain, value="1", name="sid"):
    return {"name": name, "value": value, "domain": domain, "path": "/"}


class Wire:
    """The page's end of the line."""

    def __init__(self, stuck=False):
        self.messages, self.pictures, self.code, self.stuck = [], [], None, stuck

    async def send_text(self, text):
        self.messages.append(json.loads(text))
        if self.stuck:
            await asyncio.Event().wait()

    async def send_bytes(self, data):
        self.pictures.append((*struct.unpack("!IIHH", data[:12]), data[12:].decode(errors="replace")))  # a real picture is not text

    async def close(self, code):
        self.code = code

    def last(self, kind="state"):
        return next((m for m in reversed(self.messages) if m["type"] == kind), {})

    def count(self, kind):
        return len([m for m in self.messages if m["type"] == kind])


DEBUG = []


async def until(what, limit=5.0):
    stop = time.monotonic() + limit
    while time.monotonic() < stop:
        value = what()
        if value:
            return value
        await asyncio.sleep(0.01)
    raise AssertionError(f"did not happen in time: {DEBUG and DEBUG[-1].state}")


class Bench:
    def __init__(self, folder, pages=None, config=None, vault=None, free=None, starting=None, minute=60.0, store=None):
        DEBUG.append(self)
        self.chromes, self.stored, self.folder, self.config = [], [], folder, config or Config()

        def keep(temp, name, brain):
            self.stored.append((name, brain, os.path.exists(temp)))
            return f"attachments/browser/{name}", name, 7

        exe = os.path.join(folder, "chrome.exe")
        open(exe, "w").close()
        os.chmod(exe, 0o755)
        self.vault = vault or Vault()
        self.free = free
        self.service = BrowserService(Needs(
            brain_dir=lambda b: f"/brains/{b}", state_dir=lambda: folder, own_port=lambda: 7777, downloaded=lambda: [exe],
            system_browser=lambda: None, languages=lambda: "vi-VN,vi;q=0.9,en;q=0.8", pick=lambda vi, en: en, store_file=store or keep,
            vault=lambda: self.vault, read_config=lambda: self.config, free_memory_mb=lambda: self.free,
            program=fake_program(self.chromes, lambda: FakeChrome(pages), starting)), minute=minute)

    @property
    def chrome(self):
        return self.chromes[-1]

    def connect(self, brain="brain", wake=True, wire=None):
        self.wire = wire or Wire()
        self.viewer = self.service.attach(self.wire, brain, wake)
        return self.wire

    async def on(self, limit=5.0):
        self.connect()
        await self.ready(limit)
        return self

    async def ready(self, limit=5.0):
        await until(lambda: self.state.get("power") == "on" and (self.tab() and self.live()), limit)

    def live(self):
        return self.service.strip.current.session

    def say(self, kind, **more):
        self.service.receive(self.viewer, json.dumps({"type": kind, **more}))

    @property
    def state(self):
        return self.wire.last()

    def tab(self, number=None):
        number = number or self.state["active"]
        return next((t for t in self.state["tabs"] if t["id"] == number), None)

    async def go(self, text, tab=None):
        tab = self.service.strip.get(tab or self.service.strip.active)
        self.say("go", n=1, tab=tab.id, text=text)
        await until(lambda: not tab.loading and tab.url)
        await until(lambda: not self.viewer._state_due and self.tab(tab.id)["url"] == tab.url)

    async def open(self, text=""):
        old = self.state["active"]
        self.say("open_tab", n=2, ref="r")
        await until(lambda: self.state["active"] != old and self.live())
        if text:
            await self.go(text)
        return self.state["active"]


# --- settings and addresses --------------------------------------------------

@case("H18 addresses: https for names, http for this machine and numbers, the rest is searched")
def _(folder):
    table = {
        "tiemgom.vn/admin": "https://tiemgom.vn/admin", " Shop.vn ": "https://Shop.vn/", "localhost:3000/x": "http://localhost:3000/x",
        "192.168.1.5": "http://192.168.1.5/", "[::1]:8/": "http://[::1]:8/", "http://a.vn": "http://a.vn/", "https:a.vn/b": "https://a.vn/b",
        "gốm": "https://s.vn/?q=g%E1%BB%91m", "site:shopee.vn gốm bát": "https://s.vn/?q=site%3Ashopee.vn+g%E1%BB%91m+b%C3%A1t", "1.500.000": "https://s.vn/?q=1.500.000",
        "x" * 4000: "https://s.vn/?q=" + "x" * 4000}
    for typed, opened in table.items():
        assert resolve_address(typed, "https://s.vn/?q=%s") == opened, typed


@case("H18 dangerous schemes are refused in every disguise, never searched")
def _(folder):
    for typed in ("file:///etc/passwd", "FILE:x", "JavaScript:alert(1)", " java\tscript:alert(1)", "java script:1", "\u200bdata:text/html,x", "data : x",
                  "chrome://settings", "chrome:version", "view-source:https://a.vn", "about:blank", "blob:x", "abc://x", "http://", "https://", "http:///x",
                  "https://user@", "https://a.vn:99999", "", "   ", None, 5, "x" * 4001):
        assert resolve_address(typed) is None, typed


@case("L3-1 contract: environment values, limits and nonsense")
def _(folder):
    assert Config.read({}) == Config(True, "", 10, 6, 200, "https://www.google.com/search?q=%s", True)
    for word in ("0", "off", "FALSE", "no"):
        assert not Config.read({"NAOTA_BROWSER": word}).enabled
    low = Config.read({f"NAOTA_BROWSER_{k}": "-5" for k in ("IDLE_MIN", "MAX_TABS", "MAX_DOWNLOAD_MB")})
    high = Config.read({f"NAOTA_BROWSER_{k}": "1e9" for k in ("IDLE_MIN", "MAX_TABS", "MAX_DOWNLOAD_MB")})
    assert (low.idle_min, low.max_tabs, low.max_download_mb) == (1, 1, 1) and (high.idle_min, high.max_tabs, high.max_download_mb) == (1440, 30, 10000)
    odd = Config.read({"NAOTA_BROWSER_IDLE_MIN": "ten", "NAOTA_BROWSER_MAX_TABS": "nan", "NAOTA_BROWSER_SEARCH": "ftp://x/%s", "NAOTA_BROWSER_DEPS": "0"})
    assert (odd.idle_min, odd.max_tabs, odd.search.startswith("https://www.google"), odd.has_libs) == (10, 6, True, False)
    assert Config.read({"NAOTA_BROWSER_SEARCH": "https://s.vn/?q=%s"}).search == "https://s.vn/?q=%s"


# --- on, off, keeping tabs ---------------------------------------------------

@case("H1 connecting starts it and says starting at once; wake=0 only watches")
async def _(folder):
    bench = Bench(folder)
    bench.connect(wake=False)
    await until(lambda: bench.state)
    assert bench.state["power"] == "off" and bench.state["why"] == "owner" and not bench.chromes
    bench.connect()
    await until(lambda: bench.wire.messages)
    assert bench.wire.messages[0]["power"] == "starting"
    await bench.ready()
    state = bench.state
    assert set(state) == {"type", "power", "active", "max_tabs", "idle_min", "tabs", "dialog"} and state["max_tabs"] == 6 and state["idle_min"] == 10
    assert set(bench.tab()) == {"id", "asleep", "back", "forward", "broken", "loading", "login", "ours", "ref", "site", "title", "url"}
    assert bench.tab()["ours"] and bench.tab()["url"] == "" and not bench.tab()["loading"] and bench.tab()["login"] is None
    assert browser_process.START_SECONDS == 30 and "--headless=new" in browser_process.FLAGS
    await bench.service.shutdown()


@case("H2 custom path, then downloaded in order, then the system's; not runnable is skipped")
def _(folder):
    paths = {}
    for name in ("custom", "light", "full", "system"):
        paths[name] = os.path.join(folder, name + ".exe")
        open(paths[name], "w").close()
        os.chmod(paths[name], 0o755)
    find = browser_process.find_browser
    assert find(Config(path=paths["custom"]), lambda: [paths["light"]], lambda: None) == ("custom", paths["custom"])
    assert find(Config(path=folder), lambda: ["/none", paths["light"], paths["full"]], lambda: None) == ("downloaded", paths["light"])
    assert find(Config(), lambda: [], lambda: paths["system"])[0] == "system"
    assert find(Config(), lambda: [], lambda: None) == ("missing", "")

    def never():
        raise AssertionError("must not look")
    assert find(Config(enabled=False), never, never) == ("missing", "")


@case("H2 H3 L3-1 why it cannot start: disabled, missing, no_libs, low_memory with the numbers")
async def _(folder):
    for config, free, missing, code in ((Config(enabled=False), None, False, "disabled"), (Config(), None, True, "missing"),
                                        (Config(has_libs=False), None, False, "no_libs"), (Config(), 299, False, "low_memory")):
        bench = Bench(folder, config=config, free=free)
        if missing:
            bench.service.needs.downloaded = lambda: []
        bench.connect()
        await until(lambda: bench.state.get("power") == "failed")
        assert bench.state["code"] == code and not bench.chromes, code
        assert bench.state["text"] == {
            "disabled": "The browser is turned off on this machine (environment variable NAOTA_BROWSER=0).",
            "missing": "This machine has no browser yet. Download Chromium on the Tools page.",
            "no_libs": "This Docker image was built without Chromium's libraries (WITH_BROWSER_DEPS=0), so the browser cannot run here.",
            "low_memory": "Only about 299 MB of RAM is free, not enough to start the browser (it needs 300 MB). Stop something that is running, then open the page again."}[code]
        assert (await bench.service.status())["reason"] == bench.state["text"]
        if code == "low_memory":
            bench.free = 300
            bench.say("power", on=True)
            await bench.ready()
            bench.free = 100
            bench.say("open_tab", n=9, ref="x")
            refused = await until(lambda: bench.wire.last("refused"))
            assert (refused["code"], refused["text"]) == ("low_memory", "Only about 100 MB of RAM is free; no new tab.")
            bench.chrome.appear("https://ad.vn/", opener="T1")  # a window the page opens hears the same
            assert (await until(lambda: bench.wire.last("notice")))["text"] == refused["text"]
            bench.say("power", on=False), bench.say("go", n=10, tab=1, text="a.vn")
            await until(lambda: bench.wire.last("refused")["n"] == 10)
            assert (bench.wire.last("refused")["code"], bench.wire.last("refused")["text"]) == ("not_running", "The browser is not running.")
            await bench.service.shutdown()


@case("H4 nobody watching: off after the set minutes, back when the page shows again")
async def _(folder):
    bench = await Bench(folder, minute=0.02).on()
    await bench.go("a.vn")
    bench.say("watching", on=False)
    await until(lambda: bench.state["power"] == "off")
    assert bench.state["why"] == "idle"
    bench.say("watching", on=True)
    await bench.ready()
    assert bench.tab()["url"] == "https://a.vn/"
    bench.service.detach(bench.viewer)
    await until(lambda: not bench.service.running)
    assert bench.service._power["why"] == "idle"
    bench.connect()
    await bench.ready()
    bench.say("power", on=False)
    await until(lambda: bench.state["power"] == "off" and bench.state["why"] == "owner")
    bench.say("watching", on=False), bench.say("watching", on=True)
    await asyncio.sleep(0.05)
    assert bench.state["power"] == "off"


@case("H5 H6 tabs come back asleep, in order; only the watched one loads; blank ones are not kept")
async def _(folder):
    bench = await Bench(folder, {"https://a.vn/": {"title": "A"}, "https://b.vn/": {"title": "B"}}).on()
    first = bench.state["active"]
    await bench.go("a.vn")
    second = await bench.open("b.vn")
    await until(lambda: bench.tab()["title"] == "B")
    await bench.open()
    bench.say("show_tab", tab=second)
    bench.say("power", on=False)
    await until(lambda: bench.state["power"] == "off")
    assert bench.state["why"] == "owner" and [(t["id"], t["title"], t["asleep"]) for t in bench.state["tabs"]] == [(first, "A", True), (second, "B", True)]
    bench.say("power", on=True)
    await bench.ready()
    await until(lambda: bench.tab()["title"] == "B" and not bench.tab()["loading"])
    assert bench.state["active"] == second and bench.tab(first)["asleep"] and bench.tab(first)["url"] == "https://a.vn/"
    assert [p["url"] for p, _s in bench.chrome.sent("Page.navigate")] == ["https://b.vn/"]
    bench.say("show_tab", tab=first)
    await until(lambda: not bench.tab(first)["asleep"] and not bench.tab(first)["loading"])
    assert bench.chrome.at("https://a.vn/")
    bench.chrome.die()
    await until(lambda: bench.state["power"] == "off")
    assert bench.state["why"] == "crashed" and len(bench.state["tabs"]) == 2 and all(t["asleep"] for t in bench.state["tabs"])


@case("L3-3 off and on in a row, two wires, on while stopping: the last wish wins, never two browsers")
async def _(folder):
    async def slowly():
        await asyncio.sleep(0.05)
    bench = Bench(folder, starting=slowly)
    bench.connect(), bench.connect()
    for wish in (False, True, False, True, False):
        bench.say("power", on=wish)
        await asyncio.sleep(0.01)
    await until(lambda: not bench.service._steering)
    assert bench.state["power"] == "off" and all(c.closed for c in bench.chromes)
    bench.say("power", on=True)
    await bench.ready()
    bench.say("power", on=False), await asyncio.sleep(0.01)
    bench.say("power", on=True)
    await until(lambda: bench.state["power"] == "starting")
    await bench.ready()
    assert sum(not c.closed for c in bench.chromes) == 1
    await bench.service.shutdown()


@case("L3-2 a failed start gives the reason with the browser's last words, cleans up, and can be tried again")
async def _(folder):
    fail = [True]

    class Silent(FakeChrome):
        def Browser_getVersion(self, p, t, m):
            if fail[0]:
                self.die()
                return None
            return super().Browser_getVersion(p, t, m)

    bench = Bench(folder)
    bench.service.needs.program = fake_program(bench.chromes, Silent)
    bench.connect()
    await until(lambda: bench.state.get("power") == "failed")
    assert bench.state["code"] == "start_failed" and bench.state["text"] == "The browser did not start (code 5). the last words"
    await until(lambda: os.listdir(os.path.join(folder, "browser-panel")) == [])
    fail[0] = False
    bench.say("power", on=True)
    await bench.ready()
    await bench.service.shutdown()
    assert os.listdir(os.path.join(folder, "browser-panel")) == [] and bench.wire.code == 1012


@case("H7 start-up sweeps old temp folders, by name only")
async def _(folder):
    for name in ("profile-abc", "downloads-1", "run-x", "keep-me", "profile-file.txt"):
        os.makedirs(os.path.join(folder, "browser-panel", name)) if "." not in name else open(os.path.join(folder, "browser-panel", name), "w").close()
    await Bench(folder).service.startup()
    assert sorted(os.listdir(os.path.join(folder, "browser-panel"))) == ["keep-me", "profile-file.txt"]


# --- one viewer, pictures ----------------------------------------------------

@case("H9 H10 a new wire takes over: taken, 1000; tabs and the waiting dialog are there")
async def _(folder):
    bench = await Bench(folder).on()
    await bench.go("a.vn")
    bench.chrome.ask(bench.chrome.at("https://a.vn/"), "prompt", "Code?", "TET")
    await until(lambda: bench.state["dialog"])
    old_viewer, old = bench.viewer, bench.wire
    new = bench.connect()
    await until(lambda: old.code)
    assert old.code == 1000 and old.messages[-1] == {"type": "taken"}
    await until(lambda: new.last())
    bench.service.detach(old_viewer)
    assert bench.service.viewer is bench.viewer and bench.state["tabs"] and bench.state["dialog"]["preset"] == "TET"
    assert set(bench.state["dialog"]) == {"id", "tab", "host", "kind", "text", "preset"} and bench.state["dialog"]["host"] == "a.vn"
    await bench.service.shutdown()


@case("H11 H13 contract: picture header; one in flight; only the watched tab; hidden sends nothing")
async def _(folder):
    bench = await Bench(folder).on()
    wire, chrome, tab = bench.wire, bench.chrome, bench.state["active"]
    await until(lambda: wire.pictures)
    number, shown, width, height, _data = wire.pictures[0]
    assert (number, shown, width, height) == (1, tab, 500, 400)
    page = chrome.targets[bench.service.strip.current.target]
    for i in range(5):
        chrome.picture(page, f"new {i}")
    await asyncio.sleep(0.05)
    assert len(wire.pictures) == 1
    bench.say("seen", number=1)
    await until(lambda: len(wire.pictures) == 2)
    assert wire.pictures[1][4] == "new 4" and wire.pictures[1][0] == 2
    await until(lambda: len(chrome.sent("Page.screencastFrameAck")) >= 5)
    other = await bench.open()
    bench.say("seen", number=2)
    chrome.picture(page, "stale")
    await until(lambda: wire.pictures[-1][1] == other)
    assert not any(p[4] == "stale" for p in wire.pictures)
    bench.say("watching", on=False)
    count = len(wire.pictures)
    chrome.picture(chrome.targets[bench.service.strip.current.target], "hidden")
    await asyncio.sleep(0.05)
    assert len(wire.pictures) == count
    bench.say("watching", on=True)
    await until(lambda: len(wire.pictures) > count)
    await bench.service.shutdown()


@case("H12 the last picture before rest arrives even when the browser dropped it; a lost seen does not stop pictures")
async def _(folder):
    bench = await Bench(folder).on()
    page = bench.chrome.targets[bench.service.strip.current.target]
    await until(lambda: bench.wire.pictures)
    bench.say("seen", number=1)
    bench.chrome.picture(page, "x"), bench.chrome.picture(page, "y")
    for _ in range(6):
        await asyncio.sleep(0.1)
        bench.say("seen", number=bench.wire.pictures[-1][0])
    assert bench.wire.pictures[-1][4].startswith("still")
    saved, browser_screen.LOST_SECONDS = browser_screen.LOST_SECONDS, 0.1
    try:
        count = len(bench.wire.pictures)
        bench.chrome.picture(page, "never seen")
        await until(lambda: len(bench.wire.pictures) > count)
        bench.chrome.picture(page, "after")
        await until(lambda: bench.wire.pictures[-1][4] == "after")
    finally:
        browser_screen.LOST_SECONDS = saved
    await bench.service.shutdown()


@case("H12 contract: slow wire lowers quality step by step to 40, a good one brings it back above 60")
async def _(folder):
    class Line:
        def __init__(self):
            self.sent = []

        def send(self, method, params=None, session=""):
            self.sent.append((method, params))

    screen = browser_screen.Screen(line := Line(), lambda picture: True)
    qualities = []
    for trip in [0.05] * 5 + [2.0] * 60 + [0.05] * 60:
        screen._adapt(trip)
        qualities.append(screen.quality)
    steps = [b - a for a, b in zip(qualities, qualities[1:])]
    assert qualities[0] >= 60 and min(qualities) == 40 and qualities[-1] >= 60 and set(steps) == {-10, 0, 10}
    assert sum(1 for s in steps if s) <= 6 and qualities[5:].index(40) < 19  # no swinging; 19 pictures of just over 0.5 s are within 10 s


@case("L3-4 a viewer that takes nothing is cut off and nothing piles up")
async def _(folder):
    saved, browser_service.SEND_SECONDS = browser_service.SEND_SECONDS, 0.3
    try:
        bench = Bench(folder)
        bench.connect(wire=Wire(stuck=True))
        await until(lambda: bench.service.running and bench.live())
        page = bench.chrome.targets[bench.service.strip.current.target]
        for i in range(300):
            bench.chrome.picture(page, "p" * 1000 + str(i))
        await asyncio.wait_for(bench.viewer.closed.wait(), 3)
        assert bench.viewer._picture is None and bench.wire.code == 1011
    finally:
        browser_service.SEND_SECONDS = saved
    await bench.service.shutdown()


@case("H14 H15 contract: page sizes, sharpness, and which change reloads")
async def _(folder):
    bench = await Bench(folder).on()
    await bench.go("a.vn")
    frame = {"w": 1000, "h": 700, "dpr": 3, "narrow": False, "mode": "desktop", "theme": "light"}

    assert View().page_size() == (1280, 720, 1)  # until the page tells its own

    def size():
        p = bench.chrome.sent("Emulation.setDeviceMetricsOverride")[-1][0]
        return p["width"], p["height"], p["deviceScaleFactor"], p["mobile"]
    for change, expect, reloads in (({}, (1000, 700, 1, False), 0), ({"theme": "dark", "w": 900}, (900, 700, 1, False), 0),
                                    ({"mode": "mobile"}, (412, 700, 2, True), 1), ({"mode": "mobile", "narrow": True, "w": 390, "dpr": 1.5}, (390, 700, 1, True), 1),
                                    ({"narrow": True, "w": 400, "h": 600}, (1280, 1920, 1, False), 2), ({"w": 9999, "h": 9999}, (3840, 2400, 1, False), 2),
                                    ({"w": "x"}, (3840, 2400, 1, False), 2), ({"w": 0}, (3840, 2400, 1, False), 2)):
        bench.say("view", **{**frame, **change})
        await asyncio.sleep(0.03)
        assert size() == expect and len(bench.chrome.sent("Page.reload")) == reloads, (change, size())
    media = [p["features"][0]["value"] for p, _s in bench.chrome.sent("Emulation.setEmulatedMedia")]
    assert "dark" in media
    await bench.service.shutdown()


@case("H16 H17 one identity everywhere: no Headless, versions agree, workers too, before they run")
async def _(folder):
    bench = await Bench(folder).on()
    bench.chrome.appear(kind="service_worker")
    await until(lambda: len(bench.chrome.sent("Runtime.runIfWaitingForDebugger")) == 2)
    for params, _session in bench.chrome.sent("Emulation.setUserAgentOverride"):
        brands = {b["brand"]: b["version"] for b in params["userAgentMetadata"]["brands"]}
        assert "Headless" not in json.dumps(params) and "Chrome/120" in params["userAgent"]
        assert brands["Google Chrome"] == brands["Chromium"] == "120" and brands["Not_A Brand"] == "8"
        assert params["userAgentMetadata"]["fullVersion"] == "120.0.6099.5" and params["acceptLanguage"] == "vi-VN,vi,en"
    order = [m for m, _p, s in bench.chrome.log if s == "S2"]
    assert order.index("Emulation.setUserAgentOverride") < order.index("Runtime.runIfWaitingForDebugger")
    bench.say("view", w=390, h=700, dpr=2, narrow=True, mode="mobile", theme="light")
    await asyncio.sleep(0.03)
    phone = bench.chrome.sent("Emulation.setUserAgentOverride")[-1][0]
    assert "Android" in phone["userAgent"] and "Mobile" in phone["userAgent"] and phone["userAgentMetadata"]["mobile"]
    assert "--lang=vi-VN" in bench.chrome.arguments and any(a.startswith("--proxy-server=socks5://127.0.0.1:") for a in bench.chrome.arguments)
    await bench.service.shutdown()


# --- addresses and tabs ------------------------------------------------------

@case("H19 H23 loading, stop on a slow site, failures with a code, a download is not a failure, back and forward")
async def _(folder):
    pages = {"https://slow.vn/": {"hang": True}, "https://bad.vn/": {"error": "net::ERR_NAME_NOT_RESOLVED"}, "https://file.vn/": {"download": "a.csv"}}
    bench = await Bench(folder, pages).on()
    tab = bench.state["active"]
    bench.say("go", n=1, tab=tab, text="file:x")
    assert (await until(lambda: bench.wire.last("refused")))["code"] == "bad_address" and bench.wire.last("refused")["n"] == 1
    assert bench.wire.last("refused")["text"] == "Only web addresses (http, https) can be opened."
    assert not any(t["loading"] for m in bench.wire.messages if m["type"] == "state" for t in m["tabs"])
    bench.say("go", n=2, tab=tab, text="slow.vn")
    await until(lambda: bench.tab()["loading"])
    bench.say("history", tab=tab, act="stop")
    await until(lambda: not bench.tab()["loading"])
    assert bench.tab()["url"] == ""
    bench.say("go", n=3, tab=tab, text="file.vn")
    await until(lambda: bench.chrome.sent("Page.navigate")[-1][0]["url"] == "https://file.vn/")
    await until(lambda: not bench.tab()["loading"])
    assert bench.tab()["url"] == "" and not bench.wire.count("notice")
    await bench.go("bad.vn")
    note = await until(lambda: bench.wire.last("notice"))
    assert note["code"] == "page_failed" and note["text"] == "The page did not open (net::ERR_NAME_NOT_RESOLVED)." and bench.tab()["url"] == "https://bad.vn/"
    await bench.go("a.vn"), await bench.go("b.vn")
    await until(lambda: bench.tab()["back"] and not bench.tab()["forward"])
    bench.say("history", tab=tab, act="back")
    await until(lambda: bench.tab()["url"] == "https://a.vn/" and bench.tab()["forward"])
    bench.say("history", tab=tab, act="forward")
    await until(lambda: bench.tab()["url"] == "https://b.vn/")
    await bench.service.shutdown()


TOLD = ("Page.frameNavigated", "Page.frameStartedLoading", "Page.frameStoppedLoading", "Target.targetInfoChanged")


@case("loi-noi 1 a page that is there is shown within half a second, whichever announcement never comes, by all three ways in")
async def _(folder):
    async def stands(bench, url, title):
        await until(lambda: any(t.url == url for t in bench.chrome.targets.values()))
        await until(lambda: (lambda t: t and (t["url"], t["site"], t["title"], t["loading"]) == (url, "gom.vn", title, False))(bench.tab()), 0.5)
    page = "https://gom.vn/me"
    for mute in (*((one,) for one in (*TOLD, "Page.navigate")), TOLD):
        bench = await Bench(folder, {page: {"title": "Me"}, "https://gom.vn/b": {"title": "B"}}, vault=two_counters()).on()
        bench.chrome.mute = mute
        bench.say("sign_in", url=page, login_id="q1", fresh=False)  # way one: signing in again
        await stands(bench, page, "Me")
        await until(lambda: bench.tab()["login"] and bench.tab()["login"]["id"] == "q1")
        first = bench.state["active"]
        bench.say("open_tab", n=1, ref="r")  # way two: typed the moment the tab is there
        await until(lambda: bench.state["active"] != first and bench.live())
        bench.say("go", n=2, tab=bench.service.strip.active, text="gom.vn/b")
        await stands(bench, "https://gom.vn/b", "B")
        if "Page.navigate" not in mute:  # a link inside the page asks for nothing
            bench.chrome.follow_link(bench.chrome.at("https://gom.vn/b"), page)
            await until(lambda: (bench.tab()["url"], bench.tab()["title"], bench.tab()["loading"]) == (page, "Me", False), 0.6)
        bench.say("power", on=False)
        await until(lambda: bench.state["power"] == "off")
        bench.service.needs.program = fake_program(bench.chromes, lambda: quiet(FakeChrome({page: {"title": "Me"}, "https://gom.vn/b": {"title": "B"}}), mute))
        bench.say("power", on=True)  # way three: resting tabs wake
        await bench.ready()
        await stands(bench, bench.tab()["url"], bench.tab()["title"])
        bench.say("show_tab", tab=first)
        await stands(bench, page, "Me")
        await bench.service.shutdown()


def quiet(chrome, mute):
    chrome.mute = mute
    return chrome


@case("loi-noi 1 asking by itself invents nothing: slow, failed, blank, file and closed tabs stay what they are")
async def _(folder):
    pages = {"https://slow.vn/": {"hang": True}, "https://bad.vn/": {"error": "net::ERR_NAME_NOT_RESOLVED"}, "https://file.vn/": {"download": "a.csv"}}
    bench = await Bench(folder, pages).on()
    chrome, first = bench.chrome, bench.state["active"]
    chrome.mute = ("Page.frameNavigated",)
    await bench.go("a.vn")
    bench.say("go", n=1, tab=first, text="slow.vn")
    await asyncio.sleep(browser_engine.LATE_SECONDS + 0.5)  # the old page is complete all the while
    assert bench.tab()["loading"] and bench.tab()["url"] == "https://a.vn/"
    bench.say("history", tab=first, act="stop")
    await until(lambda: not bench.tab()["loading"])
    bench.say("go", n=2, tab=first, text="file.vn")
    await until(lambda: chrome.sent("Page.navigate")[-1][0]["url"] == "https://file.vn/")
    await until(lambda: not bench.tab()["loading"], 0.5)
    assert bench.tab()["url"] == "https://a.vn/" and not bench.wire.count("notice")
    chrome.follow_link(chrome.at("https://a.vn/"), "https://gone.vn/", missed="https://gone.vn/")
    await until(lambda: bench.wire.count("notice") == 1 and bench.tab()["url"] == "https://gone.vn/", 0.5)
    bench.say("go", n=3, tab=first, text="bad.vn")
    await until(lambda: bench.wire.count("notice") == 2 and not bench.tab()["loading"])
    window = chrome.appear(opener="T1")  # a blank window written into takes its opener's address, but it went nowhere
    await until(lambda: bench.state["active"] != first)
    window.url, window.document = "https://a.vn/", "D-written"
    chrome.emit("Page.frameStoppedLoading", {"frameId": window.id}, window.session)
    await asyncio.sleep(2 * browser_engine.CHECK_SECONDS + 0.1)
    assert (bench.tab()["url"], bench.tab()["loading"], bench.tab()["ours"]) == ("", False, False)
    assert bench.tab(first)["url"] == "https://bad.vn/" and bench.wire.count("notice") == 2
    window.hung = True
    bench.say("go", n=4, tab=bench.state["active"], text="b.vn"), bench.say("close_tab", tab=bench.state["active"])
    await asyncio.sleep(2 * browser_engine.CHECK_SECONDS + 0.1)
    assert [t["id"] for t in bench.state["tabs"]] == [first] and len(chrome.targets) == 1
    await bench.service.shutdown()


@case("loi-noi 1 a page too busy to answer still gets its address, from the browser")
async def _(folder):
    bench = await Bench(folder).on()
    bench.chrome.mute = ("Page.frameNavigated",)
    bench.chrome.targets[bench.service.strip.current.target].hung = True
    bench.say("go", n=1, tab=bench.state["active"], text="a.vn")
    await until(lambda: bench.chrome.sent("Page.navigate"))
    await until(lambda: bench.tab()["url"] == "https://a.vn/", 0.5)
    await bench.service.shutdown()


@case("H20 tab limit, windows a page opens, one notice for many, two quick new tabs end on the last")
async def _(folder):
    bench = await Bench(folder, config=Config(max_tabs=4)).on()
    await bench.go("a.vn")
    bench.say("open_tab", n=1, ref="one"), bench.say("open_tab", n=2, ref="two")
    await until(lambda: bench.tab() and bench.tab()["ref"] == "two" and bench.live())
    await asyncio.sleep(0.1)
    assert bench.tab()["ref"] == "two" and [t["ref"] for t in bench.state["tabs"]] == ["", "one", "two"]
    opener = bench.chrome.at("https://a.vn/")
    bench.chrome.appear("https://ad.vn/", opener=opener.id)
    await until(lambda: bench.state["tabs"][1]["url"] == "https://ad.vn/")
    assert bench.state["active"] == bench.state["tabs"][1]["id"] and not bench.tab()["ours"]
    for _ in range(20):
        bench.chrome.appear("https://ad.vn/", opener=opener.id)
    await until(lambda: len(bench.chrome.targets) == 4)
    assert bench.wire.count("notice") == 1 and bench.wire.last("notice")["code"] == "popup_limit"
    bench.say("open_tab", n=7, ref="x")
    assert (await until(lambda: bench.wire.last("refused")))["code"] == "tab_limit" and bench.wire.last("refused")["n"] == 7
    assert bench.wire.last("refused")["text"] == bench.wire.last("notice")["text"] == "4 tabs are open, the most allowed. Close one, then try again."
    await bench.service.shutdown()


@case("L3-5 a blank window without an opener that appears while we make a tab is still the page's own")
async def _(folder):
    bench = await Bench(folder).on()
    bench.chrome.click = "stranger-while-creating"
    bench.say("open_tab", n=1, ref="mine")
    await until(lambda: len(bench.state["tabs"]) == 3)
    seen = {}
    for message in bench.wire.messages:
        for tab in message.get("tabs", ()):
            seen.setdefault(tab["id"], set()).add((tab["ours"], tab["ref"]))
    assert sorted(seen.values(), key=str) == sorted([{(True, "")}, {(True, "mine")}, {(False, "")}], key=str)
    await bench.service.shutdown()


@case("L3-8 the program's own start window is closed and never shown")
async def _(folder):
    bench = await Bench(folder).on()
    own = bench.chrome.appear("about:blank", context="DEFAULT")
    await until(lambda: own.id not in bench.chrome.targets)
    assert len(bench.state["tabs"]) == 1
    await bench.service.shutdown()


@case("H21 closing: the next tab slides in, the last one leaves a blank tab; ids are not reused")
async def _(folder):
    bench = await Bench(folder).on()
    one = bench.state["active"]
    two, three = await bench.open("b.vn"), await bench.open("c.vn")
    bench.say("show_tab", tab=two), bench.say("close_tab", tab=two)
    await until(lambda: bench.state["active"] == three)
    bench.say("close_tab", tab=three)
    await until(lambda: bench.state["active"] == one)
    bench.say("close_tab", tab=one)
    await until(lambda: bench.state["active"] not in (one, 0) and bench.live())
    assert len(bench.state["tabs"]) == 1 and bench.state["active"] > three and bench.tab()["ours"]
    bench.say("show_tab", tab=999), bench.say("close_tab", tab="x")
    await bench.service.shutdown()


@case("H22 a crashed tab says so; reload brings the same address back in the same place")
async def _(folder):
    bench = await Bench(folder).on()
    await bench.go("a.vn")
    one, _two = bench.state["active"], await bench.open("b.vn")
    bench.say("show_tab", tab=one)
    bench.chrome.emit("Target.targetCrashed", {"targetId": bench.chrome.at("https://a.vn/").id})
    await until(lambda: bench.tab(one)["broken"])
    bench.say("history", tab=one, act="reload")
    await until(lambda: not bench.tab(one)["broken"] and not bench.tab(one)["loading"])
    assert bench.state["tabs"][0]["id"] == one and bench.tab(one)["url"] == "https://a.vn/" and len(bench.chrome.targets) == 2
    await bench.service.shutdown()


@case("H24 a title changed late still arrives")
async def _(folder):
    bench = await Bench(folder).on()
    await bench.go("a.vn")
    for title in ("Đơn mới (3)", "ế" * 461):
        bench.chrome.at("https://a.vn/").title = title
        await until(lambda: bench.tab()["title"] == title[:460], 0.5)
    await bench.service.shutdown()


@case("L3-7 a tab closed while it is being made, or while asking, leaves nothing behind")
async def _(folder):
    bench = await Bench(folder).on()
    bench.say("open_tab", n=1, ref="x")
    bench.say("close_tab", tab=bench.service.strip.active)
    await until(lambda: len(bench.state["tabs"]) == 1 and len(bench.chrome.targets) == 1)
    await bench.go("a.vn")
    bench.chrome.ask(bench.chrome.at("https://a.vn/"), "confirm", "Sure?")
    await until(lambda: bench.state["dialog"])
    bench.say("close_tab", tab=bench.state["active"])
    await until(lambda: not bench.state["dialog"] and bench.tab()["url"] == "")
    await asyncio.sleep(0.05)
    assert len(bench.chrome.targets) == 1
    await bench.service.shutdown()


# --- hands, dialogs ----------------------------------------------------------

@case("H25 order is kept, nonsense is dropped, piled-up moves keep only the last")
async def _(folder):
    bench = await Bench(folder).on()
    bad = [{"x": "a", "y": 1}, {"x": -1, "y": 1}, {"x": 1e999, "y": 1}, {"x": True, "y": 1}, {}]
    for place in bad:
        bench.say("pointer", act="down", button="left", clicks=1, **place)
    bench.service.receive(bench.viewer, "not json"), bench.service.receive(bench.viewer, "[]"), bench.say("nonsense")
    bench.say("pointer", act="down", x=1, y=2, button="left", held=False, clicks=1, mods=0)
    for x in range(10):
        bench.say("pointer", act="move", x=x, y=9, button="left", held=True, clicks=1, mods=8)
    bench.say("pointer", act="up", x=9, y=9999, button="left", clicks=2, mods=0)
    bench.say("write", erase=0, text="tiếng việt 👨‍👩‍👧")
    mouse = await until(lambda: len(bench.chrome.sent("Input.insertText")) and [p for p, _s in bench.chrome.sent("Input.dispatchMouseEvent")])
    assert [(p["type"], p["x"], p["buttons"]) for p in mouse] == [("mousePressed", 1, 1), ("mouseMoved", 9, 1), ("mouseReleased", 9, 0)]
    assert mouse[1]["modifiers"] == 8 and mouse[2]["clickCount"] == 2 and mouse[2]["y"] == 720
    assert bench.chrome.targets[bench.service.strip.current.target].text == "tiếng việt 👨‍👩‍👧"
    await bench.service.shutdown()


@case("H25 H19 H30 a hung page: its dialog is answered, another tab and stop still work")
async def _(folder):
    bench = await Bench(folder).on()
    await bench.go("a.vn")
    one, page = bench.state["active"], bench.chrome.at("https://a.vn/")
    page.hung = True
    bench.say("pointer", act="down", x=1, y=1, button="left", clicks=1)
    bench.chrome.ask(page, "confirm", "Delete\nreally?")
    dialog = await until(lambda: bench.state["dialog"])
    assert (dialog["kind"], dialog["text"], dialog["tab"]) == ("confirm", "Delete\nreally?", one)
    for _ in range(3):
        bench.say("pointer", act="down", x=1, y=1, button="left", clicks=1)
    bench.say("answer", id=dialog["id"], ok=False, text="")
    await until(lambda: bench.chrome.sent("Page.handleJavaScriptDialog"), 0.5)
    assert bench.chrome.sent("Page.handleJavaScriptDialog")[0][0] == {"accept": False, "promptText": ""}
    await until(lambda: not bench.state["dialog"])
    await bench.open("b.vn")
    bench.chrome.ask(page, "beforeunload", "ignored")
    await until(lambda: bench.state["dialog"] and bench.state["dialog"]["kind"] == "leave" and bench.state["dialog"]["tab"] == one)
    bench.chrome.ask(bench.chrome.at("https://b.vn/"), "prompt", "x" * 2000, "TET")
    bench.say("answer", id=bench.state["dialog"]["id"], ok=True, text="")
    await until(lambda: bench.state["dialog"] and bench.state["dialog"]["text"] == "x" * 2000)
    await bench.service.shutdown()


@case("H26 H27 keys: Enter carries its character, Shift+Enter, edits, backspaces before text; touch and wheel")
async def _(folder):
    bench = await Bench(folder).on()
    bench.say("write", erase=0, text="abc"), bench.say("write", erase=2, text="xy")
    bench.say("key", act="down", key="Enter", code="Enter", vk=13, mods=8, edit=None), bench.say("key", act="down", key="T" * 26, code="", vk=0, mods=0, edit=None)
    bench.say("key", act="down", key="a", code="KeyA", vk=65, mods=4, edit="select_all")
    bench.say("key", act="down", key="ArrowLeft", code="ArrowLeft", vk=37, mods=0, edit=None)
    bench.say("touch", act="start", points=[{"x": i, "y": 1} for i in range(9)], mods=0)
    bench.say("touch", act="end", points=[], mods=0)
    bench.say("scroll", x=5, y=5, dx=0, dy=10, mods=0), bench.say("scroll", x=5, y=5, dx=1, dy=30, mods=0)
    await until(lambda: [p for p, _s in bench.chrome.sent("Input.dispatchMouseEvent")])
    keys = [p for p, _s in bench.chrome.sent("Input.dispatchKeyEvent") if p["type"] != "keyUp" and p["key"] != "Backspace"]
    assert bench.chrome.targets["T1"].text == "axy"
    assert (keys[0]["type"], keys[0]["text"], keys[0]["modifiers"], keys[0]["windowsVirtualKeyCode"]) == ("keyDown", "\r", 8, 13)
    assert keys[1]["commands"] == ["selectAll"] and "text" not in keys[1] and keys[2]["type"] == "rawKeyDown"
    assert read_action({"type": "key", "act": "down", "key": "TVAudioDescriptionMixDown", "code": "x" * 26})["code"] == "x" * 25
    touches = [p for p, _s in bench.chrome.sent("Input.dispatchTouchEvent")]
    assert [(p["type"], len(p["touchPoints"])) for p in touches] == [("touchStart", 5), ("touchEnd", 0)]
    wheel = bench.chrome.sent("Input.dispatchMouseEvent")[0][0]
    assert (wheel["deltaX"], wheel["deltaY"]) == (1, 40)
    bench.chrome.emit("Input.dragIntercepted", {"data": {"items": []}}, "S1")
    bench.say("pointer", act="move", x=3, y=3, button="left", held=True, clicks=1), bench.say("pointer", act="up", x=4, y=4, button="left", clicks=1)
    await until(lambda: [p["type"] for p, _s in bench.chrome.sent("Input.dispatchDragEvent")][-1:] == ["drop"])
    await bench.service.shutdown()


@case("contract: 20,000 characters and 200 backspaces go through; more is refused with a notice, not cut")
async def _(folder):
    bench = await Bench(folder).on()
    bench.say("write", erase=200, text="é" * 20_000)
    await until(lambda: bench.chrome.targets["T1"].text == "é" * 20_000)
    assert not bench.wire.count("notice")
    bench.say("write", erase=0, text="x" * 20_001), bench.say("write", erase=201, text="")
    await until(lambda: bench.wire.count("notice") == 2)
    assert "x" not in bench.chrome.targets["T1"].text
    await bench.service.shutdown()


@case("H28 H29 after a click the page tells whether one can type; copying and cutting")
async def _(folder):
    bench = await Bench(folder).on()
    bench.chrome.field = True
    bench.say("pointer", act="up", x=1, y=1, button="left", clicks=1)
    await until(lambda: bench.wire.last("field").get("editable"))
    bench.chrome.selected = {"text": "x" * 100_000}
    bench.say("copy", cut=False)
    await until(lambda: len(bench.wire.last("copied").get("text", "")) == 100_000)
    bench.say("copy", cut=True)
    await until(lambda: any(p.get("commands") == ["cut"] for p, _s in bench.chrome.sent("Input.dispatchKeyEvent")))
    bench.chrome.selected = {"text": ""}  # a password field answers like this
    bench.say("copy", cut=True)
    await until(lambda: bench.wire.last("copied")["text"] == "")
    assert sum(p.get("commands") == ["cut"] for p, _s in bench.chrome.sent("Input.dispatchKeyEvent")) == 1
    frame = bench.chrome.appear("https://pay.vn/", kind="iframe", parent="S1")
    bench.chrome.selected = {"T1": {"far": True}, frame.id: {"text": "inside", "here": True}}
    bench.say("copy", cut=False)
    await until(lambda: bench.wire.last("copied")["text"] == "inside")
    await bench.service.shutdown()


# --- logins ------------------------------------------------------------------

def two_counters():
    return Vault({"q1": {"name": "Counter 1", "cookies": [cookie("gom.vn", "g1")], "check_url": "https://gom.vn/me"},
                  "q2": {"name": "Counter 2", "cookies": [cookie("gom.vn", "g2"), cookie(".lua.vn", "l2")]}})


def refresh(chrome):
    for c in chrome.cookies:
        c["value"] += "+"


@case("H32 H34 each site gets one login's cookies; a bad cookie costs only itself; the tab names its login")
async def _(folder):
    vault = two_counters()
    vault.logins["q1"]["cookies"] += [cookie("gom.vn", name="BAD"), cookie("gom.vn", name="ODD"), cookie("gom.vn", "ok", "extra")]
    bench = await Bench(folder, vault=vault).on()
    assert sorted((c["domain"], c["value"]) for c in bench.chrome.cookies) == [(".lua.vn", "l2"), ("gom.vn", "g1"), ("gom.vn", "ok")]
    await bench.go("m.gom.vn")
    await until(lambda: bench.tab()["login"])
    assert bench.tab()["site"] == "gom.vn" and bench.tab()["login"] == {"id": "q1", "name": "Counter 1"}
    await bench.service.shutdown()


@case("H33 H8 saving back: fresh cookies go only to the login they came from, for sites opened and signed in")
async def _(folder):
    bench = await Bench(folder, vault=two_counters()).on()
    await bench.go("gom.vn")
    refresh(bench.chrome)
    await bench.service.shutdown()
    assert bench.vault.calls == [("q1", ["g1+"], ["gom.vn"])]
    assert [c["value"] for c in bench.vault.logins["q2"]["cookies"]] == ["g2", "l2"]


@case("H33 not saved back: signed out once, not opened, deleted meanwhile, another site of it signed out, empty jar")
async def _(folder):
    async def after(act, vault=None):
        bench = await Bench(folder, vault=vault or two_counters()).on()
        await act(bench)
        await bench.service.shutdown()
        return bench.vault.calls

    async def signed_out(bench):
        await bench.go("gom.vn"), await bench.go("gom.vn/login"), await bench.go("gom.vn/home")

    async def deleted(bench):
        await bench.go("gom.vn")
        del bench.vault.logins["q1"]

    async def emptied(bench):
        await bench.go("gom.vn")
        bench.chrome.cookies.clear()

    async def nothing(bench):
        pass

    async def half(bench):
        await bench.go("x.vn"), await bench.go("y.vn/login")

    pair = Vault({"p": {"name": "Pair", "cookies": [cookie("x.vn"), cookie("y.vn")]}})
    for act, vault in ((signed_out, None), (deleted, None), (emptied, None), (nothing, None), (half, pair)):
        assert await after(act, vault) == [], act.__name__


@case("H35 contract: preview and save, new and update, the current site always included")
async def _(folder):
    bench = await Bench(folder, vault=two_counters()).on()
    bench.chrome.cookies += [cookie("tk.lodat.net", "z"), cookie("a.vn", "z")]
    try:
        await bench.service.preview_login(None)
        raise AssertionError("a blank tab has no site")
    except browser_service.LoginProblem as problem:
        assert problem.code == "no_site"
    await bench.go("gom.vn/login")
    seen = await bench.service.preview_login(9999)
    assert seen["sites"] == [{"site": "gom.vn", "count": 1, "checked": True}] + [{"site": s, "count": 1, "checked": False} for s in ("a.vn", "lodat.net", "lua.vn")]
    assert [m["id"] for m in seen["matches"]] == ["q1", "q2"] and seen["matches"][1]["sites"] == ["gom.vn", "lua.vn"]
    assert seen["selected"] == "q1" and seen["encryption"] is True and set(seen) == {"site", "url", "title", "sites", "matches", "selected", "encryption"}
    refresh(bench.chrome)
    made = await bench.service.save_login(None, ["lodat.net"], "", "Tiệm gốm")
    kept = bench.vault.logins[made["id"]]
    assert kept["name"] == "Tiệm gốm" and kept["check_url"] == "https://gom.vn/" and sorted(c["value"] for c in kept["cookies"]) == ["g1+", "z+"]
    await until(lambda: bench.tab()["login"] == {"id": made["id"], "name": "Tiệm gốm"})
    await bench.service.save_login(None, [], "q2", "")
    assert sorted(c["value"] for c in bench.vault.logins["q2"]["cookies"]) == ["g1+", "l2"]
    await bench.go("gom.vn/shop")
    assert bench.vault.logins[(await bench.service.save_login(None, [], "", ""))["id"]]["check_url"] == "https://gom.vn/shop"
    for sites, key, code in (([], "gone", "login_gone"),):
        try:
            await bench.service.save_login(None, sites, key, "")
            raise AssertionError
        except browser_service.LoginProblem as problem:
            assert problem.code == code
    await bench.service.shutdown()


@case("L3-6 saving twice, or while closing, never puts an empty jar in the vault")
async def _(folder):
    bench = await Bench(folder, vault=two_counters()).on()
    await bench.go("gom.vn")
    bench.vault.slow = 0.05
    first, second = (asyncio.create_task(bench.service.save_login(None, [], "q1", "")) for _ in range(2))
    await asyncio.sleep(0.01)
    bench.say("power", on=False)
    await asyncio.gather(first, second, return_exceptions=True)
    await until(lambda: not bench.service._steering)
    assert [c["value"] for c in bench.vault.logins["q1"]["cookies"]] == ["g1"]
    bench.say("power", on=True)
    await bench.ready()
    await bench.go("gom.vn")
    bench.chrome.cookies.clear()
    try:
        await bench.service.save_login(None, [], "q1", "")
        raise AssertionError
    except browser_service.LoginProblem as problem:
        assert problem.code == "no_cookies" and bench.vault.logins["q1"]["cookies"]
    await bench.service.shutdown()


@case("H36 signing in again: fresh drops only that login's sites, opens the right page, preselects it")
async def _(folder):
    bench = await Bench(folder, vault=two_counters()).on()
    blank = bench.state["active"]
    bench.say("sign_in", url="", login_id="q1", fresh=True)
    await until(lambda: bench.tab()["url"] == "https://gom.vn/me")
    assert bench.state["active"] == blank and [c["domain"] for c in bench.chrome.cookies] == [".lua.vn"]
    bench.say("sign_in", url="https://lua.vn/in", login_id="q2", fresh=False)
    await until(lambda: bench.tab()["url"] == "https://lua.vn/in")
    assert len(bench.state["tabs"]) == 2 and (await bench.service.preview_login(blank))["selected"] == "q2"
    await bench.service.shutdown()
    assert all(key != "q1" for key, *_rest in bench.vault.calls)


@case("a vault that is not ready: the browser works, nothing is loaded or saved")
async def _(folder):
    bench = Bench(folder)
    bench.service.needs.vault = lambda: None
    await bench.on()
    await bench.go("gom.vn")
    assert bench.tab()["login"] is None
    await bench.service.shutdown()


# --- files -------------------------------------------------------------------

@case("H37 downloads: saved into the viewer's brain, cancelled, too big once, failed")
async def _(folder):
    bench = await Bench(folder, config=Config(max_download_mb=1)).on()
    bench.connect(brain="shop")
    chrome = bench.chrome

    def begin(guid, name):
        chrome.emit("Browser.downloadWillBegin", {"guid": guid, "frameId": "F", "url": "x", "suggestedFilename": name})
        open(os.path.join(chrome.downloads, guid), "w").close()

    def move(guid, state, total=0, got=0):
        chrome.emit("Browser.downloadProgress", {"guid": guid, "state": state, "totalBytes": total, "receivedBytes": got})
    begin("G1", "a.csv"), move("G1", "inProgress", 1048576, 5), move("G1", "completed", 1048576, 1048576)
    saved = await until(lambda: bench.wire.last("file"))
    assert saved == {"type": "file", "state": "saved", "name": "a.csv", "path": "attachments/browser/a.csv", "size": 7}
    assert bench.stored == [("a.csv", "/brains/shop", True)]
    begin("G2", "b"), move("G2", "canceled")
    await until(lambda: bench.wire.last("file")["state"] == "cancelled")
    begin("G3", "big"), move("G3", "inProgress", 1048577, 1), move("G3", "canceled")
    await until(lambda: bench.wire.last("file")["state"] == "too_big")
    begin("G4", "grows"), move("G4", "inProgress", 0, 1048577), move("G4", "inProgress", 0, 1048578)
    await until(lambda: bench.wire.last("file")["name"] == "grows")
    assert bench.wire.last("file")["limit_mb"] == 1 and bench.wire.count("file") == 4 and len(chrome.sent("Browser.cancelDownload")) == 2
    await until(lambda: "G3" not in os.listdir(chrome.downloads) and "G4" not in os.listdir(chrome.downloads))

    def refuse(*_a):
        raise OSError(28, "No space left on device", "/secret/path")
    bench.service.needs.store_file = refuse
    begin("G5", "c.csv"), move("G5", "completed")
    await until(lambda: bench.wire.last("file")["state"] == "failed")
    assert bench.wire.last("file")["text"] == "Could not save the download: No space left on device"
    await bench.service.shutdown()


# --- the gate, the real program, the addresses -------------------------------

@case("safety: the gate stops NAOTA, the control port and cloud metadata by where a name leads; the rest passes")
async def _(folder):
    import socket

    from browser_gate import Gate

    async def hello(reader, writer):
        writer.write(b"hello " + await reader.read(5))
        writer.close()
    servers = [await asyncio.start_server(hello, "127.0.0.1", 0) for _ in range(2)]
    naota, other = (s.sockets[0].getsockname()[1] for s in servers)
    gate = Gate(lambda: {naota})
    await gate.open()
    loop, real = asyncio.get_running_loop(), asyncio.get_running_loop().getaddrinfo

    async def lookup(host, port, **more):
        fake = {"nha-toi.example": "127.0.0.1", "mapped.example": "::ffff:127.0.0.1", "meta.example": "169.254.169.254", "far.example": "203.0.113.9"}.get(host)
        if fake:
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", (fake, port))]
        if host == "nowhere.example":
            raise socket.gaierror(11001, "no such host")
        return await real(host, port, **more)
    loop.getaddrinfo = lookup

    async def visit(host, port):
        reader, writer = await asyncio.open_connection("127.0.0.1", gate.port)
        writer.write(b"\x05\x01\x00" + b"\x05\x01\x00\x03" + bytes([len(host)]) + host.encode() + struct.pack("!H", port))
        await reader.readexactly(2)
        answer = (await reader.readexactly(10))[1]
        text = b""
        if not answer:
            writer.write(b"there")
            text = await reader.read()
        writer.close()
        return answer, text
    for host in ("127.0.0.1", "localhost", "NHA-TOI.example", "mapped.example", socket.gethostbyname(socket.gethostname()), "0.0.0.0"):
        assert (await visit(host, naota))[0] == 2, host
    for host in ("169.254.169.254", "metadata.google.internal", "metadata.google.internal.", "100.100.100.200", "fd00:ec2::254", "meta.example"):
        assert (await visit(host, 80))[0] == 2, host
    assert await visit("nha-toi.example", other) == (0, b"hello there")
    assert (await visit("nowhere.example", 80))[0] == 4 and gate.failures["nowhere.example"] == "ERR_NAME_NOT_RESOLVED"
    gate._closed_ports = lambda: {443}  # NAOTA itself on 443 must not close the web
    from browser_gate import is_this_machine, plain_ip
    assert not is_this_machine(plain_ip("203.0.113.9")) and is_this_machine(plain_ip("::1"))
    loop.getaddrinfo = real
    await gate.close()
    for server in servers:
        server.close()


@case("loi-noi F1 behind a proxy: a tunnel by name, sign-in, the same bans, unknown names passed on, a broken proxy is no way around")
async def _(folder):
    import base64
    import socket

    from browser_gate import Gate
    heads, asked, verdict = [], [], ["200 OK"]

    async def tunnel(reader, writer):
        heads.append((await reader.readuntil(b"\r\n\r\n")).decode())
        writer.write(f"HTTP/1.1 {verdict[0]}\r\nVia: x\r\n\r\nfirst ".encode())
        writer.write(b"hello " + await reader.read(5))
        writer.close()
    server = await asyncio.start_server(tunnel, "127.0.0.1", 0)
    at = server.sockets[0].getsockname()[1]
    way = [f"http://b%40n:m%3A1@127.0.0.1:{at}"]

    def proxy(address):
        asked.append(address)
        if isinstance(way[0], Exception):
            raise way[0]
        return way[0]
    gate = Gate(lambda: {7777}, proxy)
    await gate.open()
    loop, real = asyncio.get_running_loop(), asyncio.get_running_loop().getaddrinfo

    async def lookup(host, port, **more):
        if host == "nha-toi.example":
            return [(socket.AF_INET, socket.SOCK_STREAM, 0, "", ("127.0.0.1", port))]
        if host.endswith(".example"):
            raise socket.gaierror(11001, "no such host")
        return await real(host, port, **more)
    loop.getaddrinfo = lookup

    async def visit(host, port):
        reader, writer = await asyncio.open_connection("127.0.0.1", gate.port)
        writer.write(b"\x05\x01\x00\x05\x01\x00\x03" + bytes([len(host)]) + host.encode() + struct.pack("!H", port))
        await reader.readexactly(2)
        answer = (await reader.readexactly(10))[1]
        text = b""
        if not answer:
            writer.write(b"there")
            text = await reader.read()
        writer.close()
        return answer, text
    assert await visit("shop.example", 443) == (0, b"first hello there")
    secret = base64.b64encode(b"b@n:m:1").decode()
    assert heads == [f"CONNECT shop.example:443 HTTP/1.1\r\nHost: shop.example:443\r\nProxy-Authorization: Basic {secret}\r\n\r\n"]
    way[0] = f"http://127.0.0.1:{at}"
    assert (await visit("plain.example", 80))[0] == 0 and "Authorization" not in heads[-1] and heads[-1].startswith("CONNECT plain.example:80 ")
    assert asked == ["https://shop.example:443", "http://plain.example:80"]
    for host, port in (("nha-toi.example", 7777), ("127.0.0.1", 7777), ("169.254.169.254", 80), ("metadata.google.internal", 80)):
        assert (await visit(host, port))[0] == 2, host
    assert len(heads) == 2  # none of them reached the proxy
    verdict[0] = "407 Proxy Authentication Required"
    assert (await visit("shop.example", 443))[0] == 1 and gate.failures["shop.example"] == "ERR_TUNNEL_CONNECTION_FAILED"
    server.close()
    opened = []

    async def straight(reader, writer):
        opened.append(1)
        writer.close()
    site = await asyncio.start_server(straight, "127.0.0.1", 0)
    there = site.sockets[0].getsockname()[1]
    for broken in (way[0], "socks5://127.0.0.1:1", RuntimeError("no answer")):
        way[0] = broken
        assert (await visit("127.0.0.1", there))[0] == 1 and gate.failures["127.0.0.1"] == "ERR_PROXY_CONNECTION_FAILED"
    assert not opened
    way[0] = None
    assert (await visit("127.0.0.1", there))[0] == 0 and opened == [1]
    loop.getaddrinfo = real
    await gate.close()
    site.close()
    bench = Bench(folder)
    bench.service.needs.proxy = proxy
    await bench.on()
    assert bench.service.gate._proxy is proxy
    await bench.service.shutdown()


@case("loi-noi E a browser that never opens its line: told so after the wait, in both languages")
def _(folder):
    program = browser_process.BrowserProcess(folder, tie=None, untie=None, kill_tree=None)
    assert program.why(asyncio.TimeoutError()).reason == (
        "sau 30 giây trình duyệt vẫn chưa mở cổng DevTools, có thể trình diệt virus đang giữ nó",
        "no DevTools port after 30 s, an antivirus may be holding the browser")


def alive(pid):
    if os.name == "nt":
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def real_needs(bench, *flags):
    fake = os.path.join(ROOT, "tests", "python", "fake_chrome.py")
    needs = bench.service.needs
    needs.program = browser_process.BrowserProcess
    needs.command = lambda path: [sys.executable, fake, *flags]
    needs.kill_tree = lambda pid: subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True).returncode == 0
    ties = []
    needs.tie = lambda process: ties.append("tie") or "handle"
    needs.untie = ties.append
    return ties


@case("H7 the real start and end with a separate program: no process, no folder left, the tie released once")
async def _(folder):
    bench = Bench(folder)
    marks = os.path.join(folder, "pids")
    ties = real_needs(bench, "--with-child", marks, "--stubborn")
    saved, browser_process.CLOSE_SECONDS = browser_process.CLOSE_SECONDS, 0.5
    await bench.on()
    await bench.go("a.vn")
    pids = [int(p) for p in open(marks).read().split()]
    assert all(alive(p) for p in pids)
    await bench.service.shutdown()
    browser_process.CLOSE_SECONDS = saved
    await until(lambda: not any(alive(p) for p in pids))
    assert os.listdir(os.path.join(folder, "browser-panel")) == []
    assert os.name != "nt" or ties == ["tie", "handle"]
    assert browser_service.SAVE_BACK_SECONDS + SLOW_FILE_SECONDS + browser_process.CLOSE_SECONDS + browser_process.REAP_SECONDS + SLOW_FILE_SECONDS == 80  # systemd: 90


@case("L3-2 H5 a real program that dies at once is told with its own words; killed later it counts as a crash")
async def _(folder):
    bench = Bench(folder)
    real_needs(bench, "--broken")
    bench.connect()
    began = time.monotonic()
    await until(lambda: bench.state.get("power") == "failed", 15)
    assert bench.state["text"] == "The browser did not start (the browser exited while starting, code 127). error while loading shared libraries: libnss3.so"
    assert time.monotonic() - began < 15
    marks = os.path.join(folder, "pids")
    real_needs(bench, "--with-child", marks)
    bench.say("power", on=True)
    await bench.ready()
    await bench.go("a.vn")
    pid, child = (int(p) for p in open(marks).read().split())
    os.kill(pid, 9)
    await until(lambda: bench.state["power"] == "off")
    assert bench.state["why"] == "crashed" and bench.state["tabs"][0]["url"] == "https://a.vn/"
    await until(lambda: not bench.service._steering, 10)
    if alive(child):  # unlike a real browser's, the pretend child does not leave by itself
        os.kill(child, 9)


@case("H7 Linux and macOS: NAOTA killed outright takes the browser with it")
def _(folder):
    if os.name == "nt":
        raise Skip("needs a system with process groups")
    script = os.path.join(folder, "naota.py")
    marks = os.path.join(folder, "pids")
    with open(script, "w") as out:
        out.write(f"""import asyncio, os, sys, time
sys.path[:0] = [{os.path.join(ROOT, 'server')!r}]
from browser_process import BrowserProcess
async def main():
    os.mkdir({folder!r} + '/run')
    p = BrowserProcess({folder!r} + '/run', tie=None, untie=None, kill_tree=None)
    await p.start([sys.executable, {os.path.join(ROOT, 'tests/python/fake_chrome.py')!r}, '--stubborn', '--with-child', {marks!r}], [], time.monotonic() + 20)
    while not os.path.exists({marks!r}): await asyncio.sleep(.05)
    await asyncio.sleep(.3); os.kill(os.getpid(), 9)
asyncio.run(main())""")
    subprocess.run([sys.executable, script])
    pids = [int(p) for p in open(marks).read().split()]
    time.sleep(1)
    assert not any(alive(p) for p in pids)


@case("contract: addresses, 401 and 1008 without a session, 409 when it is not running, the wire end to end")
def _(folder):
    import warnings
    warnings.simplefilter("ignore")
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from starlette.websockets import WebSocketDisconnect

    from browser_routes import make_router
    bench, session = Bench(folder), [True]
    app = FastAPI()
    app.include_router(make_router(service=bench.service, is_session=lambda r: session[0], pick=lambda vi, en: en))
    with TestClient(app) as web:
        status = web.get("/browser/status").json()
        assert set(status) == {"ok", "enabled", "executable_kind", "running", "tabs", "max_tabs", "idle_min", "viewer", "mem_mb", "reason"}
        assert (status["executable_kind"], status["running"], status["viewer"], status["reason"]) == ("downloaded", False, False, "")
        assert web.post("/browser/close").json() == {"ok": True}
        for reply in (web.get("/browser/save-login/preview?tab="), web.post("/browser/save-login", json={"tab": 1, "sites": []})):
            assert reply.status_code == 409 and reply.json()["code"] == "not_running" and reply.json()["error"] == "The browser is not running."
        with web.websocket_connect("/ws/browser?brain=brain&wake=1") as line:
            while line.receive_json()["power"] != "on":
                pass
            line.send_json({"type": "write", "erase": 0, "text": "x" * 200_000})
            while line.receive().get("text", "").find("too_long") < 0:
                pass
            assert web.post("/browser/save-login", json=[]).status_code == 400
            blank = web.post("/browser/save-login", json={"sites": []})
            assert (blank.status_code, blank.json()["error"]) == (409, "Open a website first, then save the sign-in.")
            line.send_json({"type": "go", "n": 1, "tab": bench.service.strip.active, "text": "a.vn"})
            while not (bench.service.strip.current.url and not bench.service.strip.current.loading):
                time.sleep(0.02)
            empty = web.post("/browser/save-login", json={"sites": []})
            assert (empty.status_code, empty.json()["error"]) == (400, "The browser holds no cookie for this site yet. Sign in first, then save.")
            web.post("/browser/close")
        session[0] = False
        for call in (web.get("/browser/status"), web.post("/browser/close"), web.get("/browser/save-login/preview"), web.post("/browser/save-login", content="x")):
            assert call.status_code == 401 and call.json()["ok"] is False and call.json()["error"] == "dashboard sign-in required"
        with web.websocket_connect("/ws/browser") as line:
            try:
                line.receive_json()
                raise AssertionError("must be closed")
            except WebSocketDisconnect as closed:
                assert closed.code == 1008


@case("loi-noi 9 the pretend line takes a picture of any bytes, as a real browser sends")
async def _(folder):
    wire = Wire()
    await wire.send_bytes(struct.pack("!IIHH", 1, 2, 3, 4) + b"\xff\xd8\xff\x00")
    assert wire.pictures[0][:4] == (1, 2, 3, 4)


@case("real browser: picture, Vietnamese typing, no cookie on disk, NAOTA's port blocked, nothing left")
async def _(folder):
    path = os.environ.get("NAOTA_TEST_REAL_BROWSER")
    if not path:
        raise Skip("set NAOTA_TEST_REAL_BROWSER to a Chrome or Edge program to run it")
    hits = []

    async def site(reader, writer):
        head = await reader.readuntil(b"\r\n\r\n")
        body = (f"<title>Thử</title><input autofocus style='width:100%;height:100px'><script>document.cookie='k=TOPSECRETVALUE;path=/;max-age=9999';"
                f"fetch('http://127.0.0.1:{naota}/x',{{mode:'no-cors'}}).then(()=>document.title='OPEN',()=>document.title='SHUT')</script>").encode()
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
        await writer.drain()
        writer.close()

    async def secret(reader, writer):
        hits.append(1)
        writer.close()
    web, own = await asyncio.start_server(site, "127.0.0.1", 0), await asyncio.start_server(secret, "127.0.0.1", 0)
    naota = own.sockets[0].getsockname()[1]
    bench = Bench(folder)
    real_needs(bench)
    bench.service.needs.command = lambda _path: [path]
    bench.service.needs.own_port = lambda: naota
    await asyncio.wait_for(bench.on(35), 40)  # a real Chrome on a cold machine is slow to start
    await bench.go(f"127.0.0.1:{web.sockets[0].getsockname()[1]}")
    await until(lambda: bench.tab()["title"] == "SHUT", 15)
    await until(lambda: bench.wire.pictures, 10)
    bench.say("pointer", act="down", x=50, y=50, button="left", clicks=1), bench.say("pointer", act="up", x=50, y=50, button="left", clicks=1)
    await until(lambda: bench.wire.last("field").get("editable"))
    bench.say("write", erase=0, text="tiếng Việt 👍"), bench.say("key", act="down", key="a", code="KeyA", vk=65, mods=2, edit="select_all")
    bench.say("copy", cut=False)
    await until(lambda: bench.wire.last("copied").get("text") == "tiếng Việt 👍")
    for base, _dirs, files in os.walk(os.path.join(folder, "browser-panel")):
        for name in files:
            try:
                assert b"TOPSECRETVALUE" not in open(os.path.join(base, name), "rb").read(), name
            except OSError:
                pass
    pid = bench.service._program.pid
    await bench.service.shutdown()
    assert not hits and not alive(pid) and os.listdir(os.path.join(folder, "browser-panel")) == []


run_all()
