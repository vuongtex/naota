"""The remote tunnel, driving fake cloudflared and tailscale programs that really run."""
import base64
import contextlib
import copy
import io
import json
import logging
import os
import socket
import subprocess
import sys
import tarfile
import threading
import time

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from gate_kit_cases import APP_WORDS, ROOT, USED, case, folder, pick, run_all, until, words

import tunnel_text as text
from remote_tunnel import RemoteTunnel
from routes.remote_access import build_router
from tunnel_tools import WINDOWS, Clock, Tools, plain_reason

FAKE = os.path.join(ROOT, "tests", "python", "tunnel_fake_programs.py")
PACE = 7
QUICK = ["INF |  https://api.trycloudflare.com  |", "INF |  https://an-toan-lam.trycloudflare.com  |"]
JOINED = "2026-01-02T03:04:05Z INF Registered tunnel connection connIndex=0"
LOG = io.StringIO()
logging.basicConfig(stream=LOG, level=logging.DEBUG)


def make_token(**changes):
    body = {"a": "acc", "t": "6ff42ae2-765d-4adf-8112-31c55c1551ef", "s": "c2VjcmV0", **changes}
    return base64.b64encode(json.dumps(body).encode()).decode()


TOKEN = make_token()


def config_line(*rules):
    data = {"ingress": [*({"hostname": h, "service": s} for h, s in rules), {"service": "http_status:404"}], "warp": {}}
    return "2026-01-02T03:04:05Z INF Updated to new configuration config=" + json.dumps(json.dumps(data)) + " version=2"


def kill_tree(pid):
    return subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True).returncode == 0


class FairClock(Clock):
    """Lives `pace` times faster, but at real speed while a stand-in program is starting or dying:
    how long that takes is up to the machine, not to the code under test."""

    def __init__(self, pace):
        super().__init__(pace)
        self._lock, self._programs, self._ends = threading.RLock(), [], 0
        self._at, self._now, self._slow = time.monotonic(), 0.0, False

    def _rate(self):
        self._programs = [proc for proc in self._programs if proc.poll() is None]
        return min(1, self.pace) if self._programs or self._ends else self.pace

    def tick(self):
        with self._lock:
            rate, now = self._rate(), time.monotonic()
            slow = rate <= 1
            self._now += (now - self._at) * (min(1, rate) if self._slow else rate)
            self._at, self._slow = now, slow
            return self._now

    def real(self, seconds):
        with self._lock:
            return max(0.0, seconds / self._rate())

    def follow(self, proc):
        with self._lock:
            self.tick()
            self._programs.append(proc)
            self.tick()

    @contextlib.contextmanager
    def at_rest(self):
        with self._lock:
            self.tick()
            self._ends += 1
            self.tick()
        try:
            yield
        finally:
            with self._lock:
                self.tick()
                self._ends -= 1
                self.tick()


def read(*path):
    """A small file another program may not have written yet: "" until then."""
    try:
        with open(os.path.join(*path), encoding="utf-8") as source:
            return source.read()
    except OSError:
        return ""


class World:
    def __init__(self, have=("cloudflared", "tailscale"), home=None, pace=PACE, **settings):
        self.home, self.clock = home or folder(), FairClock(pace)
        self.state = os.path.join(self.home, "state")
        self.settings = {"theme": "light", "remote_tunnel": {"future": 1, **settings}}
        self.password, self.blind, self.have, self.fetched, self.env = True, False, have, [], {
            **os.environ, "TUNNEL_TOKEN": "eyJleaked-from-app", "NAOTA_PORT": "7788", "NAOTA_HOST": "0.0.0.0"}
        os.environ["ProgramFiles"] = os.environ["ProgramFiles(x86)"] = self.home  # hide real programs
        if home is None:
            self.rule("cloudflared", lines=[*QUICK, JOINED])
            self.rule("tailscale")
        self.fetch = self._fetch
        self.make()

    def make(self):
        tools = Tools(logging.getLogger("naota.tunnel"), self.kill, self._popen, self.clock)
        self.tunnel = RemoteTunnel(self.state, self._read, self._save, lambda: self.password, pick, words, self.kill,
                                   env=self.env, tools=tools, which=self._which, machine="AMD64",
                                   fetch=lambda *args: self.fetch(*args))
        return self.tunnel

    def kill(self, pid):
        """kill_tree, and the wait until Windows has really let go of it."""
        with self.clock.at_rest():
            born = self.tunnel.tools.birth(pid)
            done = kill_tree(pid)
            until(lambda: not born or self.tunnel.tools.birth(pid) != born, why="a killed program")
            return done

    def halt(self):
        """App exit, and the end of the keeper: the next one must not meet it."""
        self.tunnel.stop()
        if self.tunnel._thread:
            self.tunnel._thread.join(60)
            assert not self.tunnel._thread.is_alive()

    def bin(self):
        path = os.path.join(self.state, "bin")
        return os.listdir(path) if os.path.isdir(path) else []

    def rule(self, name, **rules):
        path = os.path.join(self.home, name + ".json")
        with open(path + ".new", "w", encoding="utf-8") as out:
            json.dump(rules, out)
        for _ in range(100):  # Windows refuses while a fake is reading it
            try:
                return os.replace(path + ".new", path)
            except PermissionError:
                time.sleep(0.01)

    def _which(self, name):
        path = os.path.join(self.home, "installed-" + name)
        open(path, "a").close()
        return path if name in self.have else None

    def _popen(self, argv, **more):
        if "broken" in open(argv[0], errors="replace").read(200):
            raise OSError("bad exe format")
        name = "tailscale" if "tailscale" in os.path.basename(argv[0]) else "cloudflared"
        proc = subprocess.Popen([sys.executable, FAKE, self.home, name, *argv[1:]], **more)
        rules = json.loads(read(self.home, name + ".json") or "{}")
        stands_still = rules.get("hang") if "status" in argv else "--bg" in argv and rules.get("serve") == "https"
        if "--version" in argv or (name == "tailscale" and not stands_still):
            self.clock.follow(proc)
        return proc

    def _fetch(self, url, target, stopped):
        self.fetched.append(url)
        with open(target, "wb") as out:
            if not url.endswith(".tgz"):
                out.write(b"program")
                return True
            with tarfile.open(fileobj=out, mode="w:gz") as pack:
                item = tarfile.TarInfo("cloudflared")
                item.size = 7
                pack.addfile(item, io.BytesIO(b"program"))
        return True

    def _read(self):
        if self.blind:
            raise ValueError("broken settings")
        return copy.deepcopy(self.settings)

    def _save(self, patch):
        self.settings = {**self.settings, **copy.deepcopy(patch)}

    def calls(self, name="cloudflared", word=""):
        notes = []
        for file in sorted(name for name in os.listdir(self.home) if name.endswith(".call")):
            with open(os.path.join(self.home, file), encoding="utf-8") as source:
                notes.append(json.load(source))
        return [note for note in notes if note["name"] == name and note["args"] != ["--version"] and (not word or word in note["args"])]

    def alive(self):
        """By number and birth: a number alone may belong to another program by now."""
        return [note["pid"] for note in self.calls() if note["birth"] and self.tunnel.tools.birth(note["pid"]) == note["birth"]]

    def wait(self, state, **facts):
        def there():
            now = self.tunnel.status()
            return now if now["state"] == state and all(now[k] == v for k, v in facts.items()) else None
        try:
            return until(there, why=state)
        except AssertionError as why:
            raise AssertionError(f"{why}: {self.tunnel.status()}") from None

    @property
    def served(self):
        return os.path.exists(os.path.join(self.home, "served"))

    def end(self):
        self.halt()
        assert not self.alive()


@case("loi-noi 2, 13")
def the_tests_own_eyes():
    world = World()
    assert world.bin() == [] and not os.path.exists(world.state)
    birth = world.tunnel.tools.birth(os.getpid())
    for born, seen in ((birth, [os.getpid()]), ("another time", []), ("", [])):  # our own number, handed out again
        with open(os.path.join(world.home, "1.call"), "w") as out:
            json.dump({"name": "cloudflared", "args": [], "pid": os.getpid(), "birth": born}, out)
        assert world.alive() == seen
    clock = FairClock(1000)
    begun = clock.tick()
    with clock.at_rest():
        time.sleep(0.05)
        assert clock.real(3) == 3
        assert clock.tick() - begun < 40
    time.sleep(0.05)
    assert clock.tick() - begun >= 40 and clock.real(3) == 0.003


@case("H6, example 1")
def token_text():
    for paste in (f"sudo cloudflared service install {TOKEN}", f"cloudflared.exe service install {TOKEN}\r\n",
                  f"docker run cloudflare/cloudflared:latest tunnel \\\n --no-autoupdate run \\\n --token {TOKEN}\n", TOKEN,
                  f"eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.x {TOKEN}"):
        assert text.read_token(paste) == (TOKEN, "6ff42ae2-765d-4adf-8112-31c55c1551ef")
    bare = base64.urlsafe_b64encode(json.dumps({"a": "??>>", "t": "id", "s": "~~~"}).encode()).decode().rstrip("=")
    assert text.read_token(bare) == (bare, "id")
    for bad in ("", "eyJabc", make_token(t=""), make_token(s=5), "eyJhbGciOiJIUzI1NiJ9"):
        assert text.read_token(bad) == ("", "")


@case("H7, H8, example 2, 3")
def addresses():
    def at(host, port="7788"):
        return text.app_address({"NAOTA_HOST": host, "NAOTA_PORT": port})
    assert at("0.0.0.0") == at("::") == at("") == "http://127.0.0.1:7788" and text.app_address({}) == "http://127.0.0.1:7777"
    assert at("::1") == "http://[::1]:7788" and at("192.168.1.5", "x") == "http://192.168.1.5:7777"
    for same in ("http://localhost:7788", "http://127.0.0.1:7788/", "http://[::1]:7788", "http://0.0.0.0:7788", "http://MAY:7788"):
        assert text.is_this_app(same, at(""), {"may"}), same
    for other in ("http://localhost:8080", "https://localhost:7788", "http://localhost", "ssh://localhost:7788", "http://la:7788", "http_status:404"):
        assert not text.is_this_app(other, at("")), other
    assert text.is_this_app("http://localhost", at("", "80"))
    assert text.read_ingress(config_line(("a.vn", "http://localhost:1"))) == [("a.vn", "http://localhost:1")]
    assert text.quick_link(QUICK[0]) == "" and not text.is_connected("Unregistered tunnel connection")


@case("H1, H2, H3, H13, H14, H17, L3-2, L3-5, L3-7, contract")
def quick_link_life():
    world = World(token=TOKEN)
    app = FastAPI()
    app.include_router(build_router(world.tunnel, lambda r: None if r.headers.get("x") else JSONResponse({"ok": False}, 403), words))
    web, me = TestClient(app), {"x": "1"}
    assert web.post("/remote-access/enable", data={"mode": "quick"}).status_code == 403
    world.password = False
    answer = web.post("/remote-access/enable", data={"mode": "quick"}, headers=me)
    assert answer.status_code == 409 and answer.json()["need_password"] and not world.calls()
    assert "enabled" not in world.settings["remote_tunnel"] and not world.tunnel.may_be_open()
    world.password = True
    assert web.post("/remote-access/enable", data={"mode": "x"}, headers=me).status_code == 400
    assert web.post("/remote-access/enable", data={"mode": "quick"}, headers=me).json()["enabled"]
    assert world.tunnel.may_be_open()
    now = world.wait("running", url="https://an-toan-lam.trycloudflare.com")
    assert web.get("/remote-access/status").json()["ok"] and abs(now["since"] - time.time()) < 10
    assert set(now) >= set("enabled mode state error url hostnames service_mismatch target has_token tunnel_id binary "
                           "can_download password_set since tailscale enable_url".split())
    assert now["target"] == "http://127.0.0.1:7788" and now["tunnel_id"] == "6ff42ae2" and TOKEN not in json.dumps(now)
    call = world.calls()[0]
    assert call["args"] == ["tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:7788"] and "TUNNEL_TOKEN" not in call["env"]
    assert until(lambda: read(world.state, "remote-tunnel.pid"), why="the number on disk").isdigit()
    for _ in range(5):
        world.tunnel.enable("quick")
    world.wait("running")
    until(lambda: len(world.alive()) == 1, why="one tunnel")
    off = web.post("/remote-access/disable").json()
    assert off["ok"] and off["state"] == "off" and not off["enabled"] and not world.alive()
    assert not world.tunnel.may_be_open() and world.settings["theme"] == "light" and world.settings["remote_tunnel"]["future"] == 1
    assert not os.path.exists(os.path.join(world.state, "remote-tunnel.pid"))
    world.end()


@case("H4, H6, H7, H16, L3-8")
def own_domain():
    world = World(token="enc-broken")
    assert world.tunnel.enable("token")[0] == 400 and world.tunnel.enable("token", "eyJabc")[0] == 400
    world.rule("cloudflared", lines=["using token " + TOKEN, JOINED], flood=3000)
    assert world.tunnel.enable("token", f"cloudflared service install {TOKEN}")[1]["has_token"]
    world.wait("running", url="", hostnames=[])
    call = world.calls()[0]
    assert call["args"] == ["tunnel", "--no-autoupdate", "run"] and call["env"] == {"TUNNEL_TOKEN": TOKEN}
    lines = [config_line(("naota.shop.vn", "http://localhost:8080"))]
    world.rule("cloudflared", later=lines)
    world.wait("running", url="https://naota.shop.vn", service_mismatch=["http://localhost:8080"])
    lines.append(config_line(("web.shop.vn", "http://localhost:80"), ("n.shop.vn", f"http://{socket.gethostname()}:7788")))
    world.rule("cloudflared", later=lines)
    world.wait("running", url="https://n.shop.vn", hostnames=["n.shop.vn", "web.shop.vn"])
    before = len(world.calls())
    assert world.tunnel.enable("token", "nothing here")[0] == 400 and world.settings["remote_tunnel"]["token"] == TOKEN
    assert world.tunnel.status()["state"] == "running" and len(world.calls()) == before
    world.rule("cloudflared", lines=["ERR Register tunnel error: UNAUTHORIZED: Invalid tunnel secret " + TOKEN])
    assert world.tunnel.enable("token")[0] == 200
    bad = world.wait("error")
    assert "rejected this token" in bad["error"] and not world.alive()
    world.end()
    assert TOKEN not in LOG.getvalue() and "eyJleaked" not in LOG.getvalue()


@case("H13, H16, example 4")
def keeps_trying():
    world = World()
    world.rule("cloudflared", lines=["2026-01-02T03:04:05Z ERR boom " + TOKEN], exit=1)
    begun = world.clock.tick()
    world.tunnel.enable("quick")
    until(lambda: len(world.calls()) >= 4, why="four starts")
    assert world.clock.tick() - begun >= 2 + 4 + 8
    said = world.wait("waiting")["error"]
    assert said == "cloudflared stopped (1). boom [token]" and TOKEN not in said and "2026" not in said
    world.rule("cloudflared", lines=["ERR Failed to request quick Tunnel: https://api.trycloudflare.com/tunnel"], exit=1)
    world.tunnel.enable("quick")
    assert "hand out a quick link" in world.wait("waiting", url="")["error"]
    world.rule("cloudflared", lines=[*QUICK, JOINED])
    assert world.wait("running")["error"] == ""
    world.end()


@case("H5, L3-6, L3-7")
def downloading():
    world = World(have=())
    good, world.fetch = world.fetch, lambda url, target, stopped: until(stopped, why="stop") and good(url, target, stopped)
    world.tunnel.enable("quick")
    world.wait("installing")
    assert world.tunnel.disable()[1]["state"] == "off"
    until(lambda: world.bin() == [], why="no leftovers")
    world.fetch = good
    world.rule("cloudflared", version=3)
    world.tunnel.enable("quick")
    assert world.wait("waiting")["error"] == "Could not download cloudflared: the file does not run on this machine"
    until(lambda: world.bin() == [], why="no leftovers")  # the next try may be busy already
    world.rule("cloudflared", lines=[*QUICK, JOINED])
    assert world.wait("running")["binary"] and len(world.bin()) == 1
    build = world.fetched[-1].rsplit("/", 1)[1]
    assert build == ("cloudflared-windows-amd64.exe" if WINDOWS else world.tunnel.cloudflared.builds()[0])
    shop = world.tunnel.cloudflared
    for system, machine, builds in (("win32", "ARM64", ["windows-arm64.exe", "windows-amd64.exe"]), ("win32", "x86", ["windows-386.exe"]),
                                    ("darwin", "arm64", ["darwin-arm64.tgz"]), ("linux", "armv7l", ["linux-arm"]), ("linux", "riscv64", []), ("sunos", "x86_64", [])):
        shop.tools.system, shop.machine = system, machine.lower()
        assert shop.builds() == ["cloudflared-" + build for build in builds]
    shop.tools.system, shop.machine = "darwin", "x86_64"
    shop.install(lambda: False)
    assert open(shop.path).read() == "program"
    shop.tools.system = sys.platform
    world.end()
    world = World(have=())
    world.tunnel.cloudflared.machine = "sparc"
    assert not world.tunnel.enable("quick")[1]["can_download"]
    assert "no cloudflared build for this machine (sparc)" in world.wait("error")["error"]
    world.end()


@case("H5, H16")
def a_copy_that_will_not_start():
    world = World(have=())
    os.makedirs(os.path.join(world.state, "bin"))
    with open(world.tunnel.cloudflared.path, "w") as out:
        out.write("broken")
    world.tunnel.enable("quick")
    world.wait("running")
    assert len(world.fetched) == 1
    world.end()


@case("H1, H3, L3-1, L3-3, section 10")
def closes_when_in_doubt():
    world = World(pace=1)  # real time: the 6 seconds are a promise about safety
    world.tunnel.enable("quick")
    for change, state, words in ((lambda: setattr(world, "password", False), "error", "Set a login password before"),
                                 (lambda: setattr(world, "blind", True), "error", "cannot be read"),
                                 (lambda: world.settings["remote_tunnel"].update(enabled=False), "off", "")):
        world.wait("running")
        begun = world.clock.tick()
        change()
        now = world.wait(state)
        assert words in now["error"]
        until(lambda: not world.tunnel.may_be_open() and not world.alive(), why="closed")
        assert world.clock.tick() - begun < 6
        world.password = True
        if world.blind:
            world.blind = False
            world.wait("running")  # allowed again: comes back by itself
        else:
            time.sleep(0.5)
            assert not world.alive()
            world.tunnel.enable("quick")
    world.end()
    world = World(enabled=True, mode="tailscale")
    world.password = False
    open(os.path.join(world.home, "served"), "w").close()  # left by a version without a mark
    world.tunnel.start()
    assert "Set a login password before" in world.wait("error")["error"]
    until(lambda: not world.served and not world.tunnel.may_be_open(), why="old link removed")
    assert not world.calls("tailscale", "--bg") and not world.calls()
    world.end()


@case("H11, H14, H15, L3-9, example 6")
def start_and_leftovers():
    world = World(enabled=True, mode="quick")
    disk, seen = threading.Event(), world._read
    world.tunnel._read = lambda: disk.wait(60) and seen()
    world.tunnel.start()  # returns although the disk does not answer yet
    assert not disk.is_set()
    disk.set()
    world.wait("running")
    until(lambda: read(world.state, "remote-tunnel.birth.json"), why="the notes on disk")
    files = {name: read(world.state, name) for name in ("remote-tunnel.pid", "remote-tunnel.birth.json")}
    world.end()
    fake = [sys.executable, FAKE, world.home, "cloudflared", "tunnel", "--no-autoupdate", "run"]
    more = {} if WINDOWS else {"start_new_session": True}
    ours, music = (subprocess.Popen(fake, stdout=subprocess.DEVNULL, **more) for _ in range(2))
    birth = until(lambda: world.tunnel.tools.birth(ours.pid))
    world.settings["remote_tunnel"]["enabled"] = False

    def leave(pid, note):
        for name, body in (("remote-tunnel.pid", pid), ("remote-tunnel.birth.json", note)):
            with open(os.path.join(world.state, name), "w") as out:
                out.write(str(body))
        world.make().start()
        assert world.tunnel.may_be_open() or not note
        until(lambda: not os.path.exists(os.path.join(world.state, "remote-tunnel.pid")), why="file dropped")
        until(lambda: not world.tunnel.may_be_open())
        world.halt()
    leave(music.pid, json.dumps({"pid": music.pid, "birth": "another time"}))
    leave("", ""), leave("abc", "{")
    assert music.poll() is None
    leave(ours.pid, json.dumps({"pid": ours.pid, "birth": birth}))
    assert ours.wait(60) is not None and music.poll() is None
    leave(music.pid, "")  # an older version wrote the number only: the command line decides
    assert music.wait(60) is not None and files["remote-tunnel.pid"].isdigit()
    world.make()
    os.makedirs(os.path.join(world.state, "remote-tunnel.pid"))  # cannot be written
    world.tunnel.enable("quick")
    world.wait("running")
    assert "process number was not saved" in LOG.getvalue()
    world.end()


@case("L3-7, L3-8")
def stubborn_with_children():
    world = World()
    world.rule("cloudflared", lines=[*QUICK, JOINED], stubborn=True, child=True)
    world.tunnel.enable("quick")
    world.wait("running")
    kid, birth = json.loads(until(lambda: read(world.home, "kid"), why="a child"))
    assert birth and world.tunnel.tools.birth(kid) == birth
    begun = world.clock.tick()
    assert world.tunnel.disable()[0] == 200 and world.clock.tick() - begun < 15
    until(lambda: not world.alive() and world.tunnel.tools.birth(kid) != birth, why="all gone")
    world.end()


@case("H9, H10, H11, H12, contract")
def tailscale_life():
    world = World(have=())
    assert world.tunnel.enable("tailscale")[1].get("need_tailscale")
    world = World()
    for rules in ({"backend": "NeedsLogin"}, {"backend": "Stopped"}, {"nodaemon": True}, {"hang": True}):
        world.rule("tailscale", **rules)
        code, body = world.tunnel.enable("tailscale")
        assert code == 409 and body["need_tailscale_login"] and "signed out or off" in body["error"]
    assert not world.tunnel.may_be_open()
    world.rule("tailscale", serve="https")
    assert world.tunnel.enable("tailscale")[0] == 200
    now = world.wait("waiting", enable_url="https://login.tailscale.com/f/serve?node=abc")
    assert now["tailscale"] == {"installed": True, "backend": "Running", "dns_name": "may.net.ts.net", "ip": "100.64.0.9"}
    begun = world.clock.tick()
    world.rule("tailscale", link=False)
    assert world.wait("running", enable_url="", error="")["url"] == "https://may.net.ts.net"
    assert world.clock.tick() - begun < 30
    assert world.calls("tailscale", "--bg")[0]["args"] == ["serve", "--bg", "--https=443", "http://127.0.0.1:7788"]
    world.rule("tailscale", backend="Stopped")
    begun = world.clock.tick()
    assert world.wait("waiting")["error"] == words("ra.m.ts_dropped") and world.clock.tick() - begun < 60
    world.wait("waiting", error=words("ra.m.ts_waiting"))
    world.have = ()
    world.wait("error", error=words("ra.m.ts_missing"))
    world.have = ("tailscale",)
    world.rule("tailscale", serve="fail")
    world.wait("waiting", error="Tailscale reported an error: access denied")
    world.rule("tailscale")
    world.wait("running", error="")
    world.halt()
    assert world.served and world.make().may_be_open()  # the link stays for the next start
    world.tunnel.start()
    world.wait("running")
    assert world.tunnel.disable()[1]["state"] == "off" and not world.served and not world.tunnel.may_be_open()
    world.end()
    world.make()
    world.tunnel.tools.system = "darwin"
    assert world.tunnel.tailscale.env()["TAILSCALE_BE_CLI"] == "1" and "TAILSCALE_BE_CLI" not in os.environ


@case("L3-4, H3, example 7")
def a_link_that_cannot_be_removed_yet():
    world = World()
    world.tunnel.enable("tailscale")
    world.wait("running")
    world.rule("tailscale", backend="Stopped")
    code, body = world.tunnel.disable()
    assert code == 200 and "could not be removed" in body["error"] and body["cleanup_pending"] and not body["enabled"]
    world.halt()
    assert world.make().may_be_open()
    world.tunnel.start()
    world.rule("tailscale", off="fail")
    until(lambda: world.calls("tailscale", "off"), why="a try")
    assert world.tunnel.may_be_open() and world.tunnel.status()["error"]
    world.rule("tailscale")
    world.wait("off", error="", cleanup_pending=False)
    assert not world.served and not world.tunnel.may_be_open()
    world.end()


@case("L3-6, H17, example 5")
def the_last_choice_wins():
    world = World()
    world.rule("tailscale", serve="https")
    world.tunnel.enable("tailscale")
    world.wait("waiting")
    world.rule("tailscale")
    world.tunnel.enable("quick")
    world.wait("running", mode="quick")
    until(lambda: not world.served and not world.tunnel.status()["cleanup_pending"], why="cleaned")
    time.sleep(1)
    assert world.tunnel.status()["url"].endswith("trycloudflare.com") and len(world.alive()) == 1
    jobs = [threading.Thread(target=job) for job in (lambda: world.tunnel.enable("tailscale"), world.tunnel.disable) * 3]
    [job.start() for job in jobs], [job.join() for job in jobs]
    assert world.tunnel.disable()[1]["state"] == "off" and not world.served and not world.alive()
    world.end()


@case("contract: status within 2 seconds while Tailscale hangs, from any thread")
def status_is_quick():
    world = World()
    world.wait("off")
    until(lambda: world.tunnel.status()["tailscale"]["backend"] == "Running")
    world.rule("tailscale", hang=True)
    world.clock.pace = 1
    app = FastAPI()
    app.include_router(build_router(world.tunnel, lambda r: None, words))
    web, took = TestClient(app), []
    for _ in range(3):  # the best of three: a busy machine may add a hiccup, the code may not
        begun = time.monotonic()
        answer = web.get("/remote-access/status").json()
        took.append(time.monotonic() - begun)
        assert answer["tailscale"]["backend"] == "Running"
    assert min(took) < 2, took
    world.tunnel.tailscale.begin().join()


@case("loi-noi A1: short reasons, no question mark, no path")
def reasons():
    class Answer:
        status_code = 503
    refused = OSError("x")
    refused.response = Answer()
    for why, said in ((refused, "HTTP 503"), (TimeoutError(), "timed out"), (ConnectionResetError(), "no connection"),
                      (PermissionError(13, "C:/x"), "permission denied"), (OSError(28, "C:/x"), "the disk is full"),
                      (OSError(8, "C:/x"), "the file does not run on this machine"), (ValueError("C:/x"), "unknown error")):
        assert plain_reason(why)[1] == said
    import httpx
    assert plain_reason(httpx.ReadTimeout("x"))[1] == "timed out" and plain_reason(httpx.ConnectError("x"))[1] == "no connection"
    world = World()
    world.rule("cloudflared", exit=7)
    world.tunnel.enable("quick")
    assert world.wait("waiting")["error"] == "cloudflared stopped (7)."
    world.end()
    world = World(enabled=True, mode="token", token="gone")
    world.tunnel.start()
    assert world.wait("error")["error"] == "No valid Cloudflare token saved."
    world.end()
    world = World(have=())
    os.makedirs(os.path.join(world.state, "bin"))
    with open(world.tunnel.cloudflared.path, "w") as out:
        out.write("broken")
    world.fetch = lambda url, target, stopped: until(stopped, why="stop")
    world.clock.pace = 0.5  # the sentence stands for 2 seconds only: long enough for a busy machine to see it
    world.tunnel.enable("quick")
    assert world.wait("error")["error"] == "Could not start cloudflared: unknown error"
    world.end()


@case("L3-2: closed but not written is said, not hidden behind Off")
def off_that_could_not_be_saved():
    world = World()
    world.tunnel.enable("quick")
    world.wait("running")

    def refuse(patch):
        raise OSError("read only")
    world.tunnel._save = refuse
    body = world.tunnel.disable()[1]
    assert body["state"] == "error" and "could not be saved" in body["error"] and not world.alive()
    world.end()


@case("loi-noi A1: no sentence of the app is left unused, none says NAOTA")
def every_sentence():
    left = {key for key in APP_WORDS["en"] if key.startswith("ra.m.")} - USED
    assert not left, left
    for name in ("remote_tunnel.py", "tunnel_tools.py", "routes/remote_access.py"):
        assert "NAOTA " not in open(os.path.join(ROOT, "server", name), encoding="utf-8").read()


run_all()
