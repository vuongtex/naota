"""The guard against a fake Docker. Every case runs twice: on docker/guard.py
and on its embedded copy (H24).    python tests/run.py container_guard
The start of a case's name lists the marks of the spec it covers."""
import ast, contextlib, json, os, re, signal, socket, subprocess  # noqa: E401
import sys, tempfile, threading, time, types  # noqa: E401
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(HERE), str(ROOT / "tools")]
import sync_guard  # noqa: E402
from _fake_docker import Docker, play  # noqa: E402

REF = "ghcr.io/vidu/naota:latest"
CODE = ""  # the copy under test
WORLDS, SKIPPED = [], set()


def load():
    exec(compile(CODE, "guard", "exec"), space := {"__name__": "guard"})
    return space


def shop(**over):
    """What a customer's compose file asks for."""
    return {
        "Image": REF, "Env": ["SHOP=may", "KEY=s3cret-key"], "ExposedPorts": {"7777/tcp": {}},
        "Labels": {"traefik.enable": "true", "com.docker.compose.project": "shop"},
        "HostConfig": {"NetworkMode": "shop_default", "Binds": ["kho-anh:/data"],
                       "PortBindings": {"7777/tcp": [{"HostIp": "", "HostPort": "7778"}]},
                       "RestartPolicy": {"Name": "unless-stopped"}},
        "NetworkingConfig": {"EndpointsConfig": {"shop_default": {"Aliases": ["naota"]}}}, **over}


class World:
    """One guard, one Docker, one clock, one memory folder. Unless the request
    is None, NAOTA runs and the guard has seen it."""

    def __init__(self, request=(), extra=(), age="mid", name="naota", image=None, prepare=None):
        WORLDS.append(self)
        self.now, self.name, self.lines, self.opened = 1000.0, name, [], []
        self.tmp = tempfile.TemporaryDirectory()
        self.docker, self.space = Docker(lambda: self.now, age), load()
        self.space["print"] = lambda text, flush: self.lines.append(text)
        self.space["open"] = self.open
        self.may_delete = False
        self.old = self.update(**(image or {"Env": ["PATH=/bin", "KIEU=nhe"]}))
        self.path = Path(self.tmp.name, name + ".json")
        if prepare: prepare(self, request)
        if request is not None: self.docker.run(name, request or shop(), extra)
        self.boot()

    def open(self, path, *a, **k):
        self.opened.append(path)
        return open(path, *a, **k)

    def boot(self):
        self.guard = self.space["Guard"](self.name, self.tmp.name, self.docker, lambda: self.now)
        self.go(6)

    def go(self, seconds, event=None):
        """Something happens to NAOTA, time passes; answers how NAOTA is."""
        if event == "gone":
            del self.docker.boxes[self.box()["Id"]]
        elif event:
            self.box()["State"]["Status"] = event
        end = self.now + seconds
        while self.now < end:
            nap = self.guard.tick()
            assert 0 < nap <= 5
            self.now += nap
        return self.box()["State"]["Status"] if self.box() else "gone"

    def update(self, ref=REF, **config): return self.docker.image(ref, **{"Cmd": ["serve"], **config})

    def breaks(self, word="", reply=(500, b"")):
        self.docker.broken = lambda method, path: word in method + path and reply

    def heals(self): self.docker.broken = lambda method, path: None

    def another(self, start=True, **over):
        """Somebody makes a new container under the name."""
        if self.box(): del self.docker.boxes[self.box()["Id"]]
        self.docker.run(self.name, shop(**over), start=start)

    def box(self): return self.docker.by_name(self.name)

    def nets(self): return set(self.box()["NetworkSettings"]["Networks"])

    def sent(self, word): return [r for r in self.docker.log if word in r[1] + r[2]]

    def memory(self): return json.loads(self.path.read_text())

    def said(self, word): return sum(word in line for line in self.lines)

    def audit(self):
        """H12 to H17, H21: what must hold in every scenario of this file."""
        touched = set()
        for _, method, path, body, _ in self.docker.log:
            url = urlsplit(path)
            parts = unquote(url.path).strip("/").split("/")
            if method == "GET":
                assert parts[-1] == "json" and (parts[0] == "images" or parts[:2] == ["containers", self.name]), path
            elif method == "DELETE":
                assert self.may_delete and parts[0] == "containers" and len(parts) == 2 and not url.query, path
                touched.add(parts[1])
            elif parts == ["containers", "create"]:
                assert parse_qs(url.query) == {"name": [self.name]}
            elif parts != ["images", "create"]:
                assert (parts[0], parts[2]) in (("containers", "start"), ("networks", "connect")), path
                touched.add(body["Container"] if parts[0] == "networks" else parts[1])
        assert not touched & {i for i, b in self.docker.boxes.items() if b["Name"] != "/" + self.name}
        assert {p for p in self.opened if isinstance(p, str)} <= {str(self.path), str(self.path) + ".new"}
        for line in self.lines:
            assert line.isascii() and re.match(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\dZ \S", line), line


def h1_h12_remembers_only_what_runs():
    w = World(None)
    w.another(start=False)
    w.go(20)
    assert not w.path.exists()
    w.go(6, "running")
    first = w.memory()
    assert first["container"]["Id"] == w.box()["Id"] and len(first) == 2
    assert first["image"]["Env"] == ["PATH=/bin", "KIEU=nhe"]
    assert "naota" in w.lines[0] and w.said("watching container") == 1
    w.another()
    w.go(6)
    assert w.memory()["container"]["Id"] == w.box()["Id"] and w.said("watching container") == 2


def h1_h12_n6_quiet_when_nothing_changes():
    w = World()
    w.box()["Mounts"].append({"Type": "bind", "Source": "/x", "Destination": "/x", "RW": True})
    w.go(6)
    mark = len(w.lines), len(w.opened)
    w.go(3600)
    assert (len(w.lines), len(w.opened)) == mark
    w.docker.connect("proxy", w.box(), {})
    w.box()["HostConfig"]["RestartPolicy"] = {"Name": "always"}
    w.go(6)
    kept = w.memory()["container"]
    assert "proxy" in kept["NetworkSettings"]["Networks"] and kept["HostConfig"]["RestartPolicy"]["Name"] == "always"


def h1_h20_disk_trouble():
    w = World()
    before = w.path.read_bytes()

    def half(obj, f):
        f.write("{half")
        raise OSError(28, "No space left")
    w.space["json"] = types.SimpleNamespace(dump=half, loads=json.loads, dumps=json.dumps)
    w.another(Env=["SHOP=hai"])
    w.go(60)
    assert w.path.read_bytes() == before and w.said("cannot write") == 1
    assert w.go(130, "gone") == "running"  # rebuilt from what is only in mind
    assert "SHOP=hai" in w.box()["Config"]["Env"]
    w.space["json"] = json
    w.go(6)
    assert w.memory()["container"]["Id"] == w.box()["Id"]


def h20_n3_secrets_stay_in():
    w = World(shop(Env=["KEY=s3cret-key", "PIN=77"]))
    if os.name != "posix": SKIPPED.add("N3 file mode: needs Linux")
    assert os.name != "posix" or w.path.stat().st_mode & 0o777 == 0o600
    w.breaks("containers/create", (400, b'{"message": "invalid variable PIN=77 or s3cret-key"}'))
    w.go(130, "gone")
    assert w.said("invalid variable *** or ***") == 1 and not w.said("s3cret") and not w.said("PIN")


def h2_gone_is_rebuilt_on_the_new_image():
    w = World(name="naota-shop")
    new, t = w.update(Env=["KIEU=day"]), w.now
    assert w.go(115, "gone") == "gone" and not w.sent("POST")
    assert w.go(20) == "running" and w.box()["Image"] == new
    assert 120 <= w.sent("POST")[0][0] - t <= 126
    assert set(w.box()["Config"]["Env"]) == {"KIEU=day", "SHOP=may", "KEY=s3cret-key"}
    w.go(600)
    assert len(w.sent("POST")) == 2 and w.memory()["container"]["Id"] == w.box()["Id"]


def h2_one_incident_one_wait():
    w = World()
    w.update()
    t = w.now
    w.go(60, "exited")
    w.go(5, "removing")
    w.go(48, "gone")
    assert not w.sent("POST")
    assert w.go(25) == "running" and 120 <= w.sent("POST")[0][0] - t <= 136


def h2_h16_half_done_update_starts_the_old_one():
    for untagged in (False, True):
        w = World()
        cid = w.box()["Id"]
        w.update()
        if untagged: del w.docker.tags[REF]
        assert w.go(115, "exited") == "exited"
        assert w.go(15) == "running" and w.box()["Id"] == cid
        assert [r[2] for r in w.sent("POST")] == ["/containers/%s/start" % cid]


def h2_h10_image_question_unanswered():
    w = World()
    w.breaks("/images/")
    assert w.go(400, "exited") == "exited" and not w.sent("POST") and "owner_stopped" not in w.memory()
    w.heals()
    w.go(10)
    assert w.memory()["owner_stopped"] == w.box()["Id"]


def h2_h5_created_is_started_even_unknown():
    w = World(None)
    assert w.go(3600) == "gone" and not w.sent("POST") and len(w.lines) == 1  # H5
    w.another(start=False)
    assert w.go(115) == "created"
    assert w.go(15) == "running" and len(w.sent("POST")) == 1


def h2_h15_stopped_and_never_seen_running():
    w = World(None)
    w.another()
    w.update()
    assert w.go(1000, "exited") == "exited" and w.said("never saw") == 1
    assert w.go(1000, "dead") == "dead" and not w.sent("POST")  # nothing to rebuild it from
    w = World()  # a stranger flashes by under the name
    w.another()
    w.update()
    assert w.go(1000, "exited") == "exited" and not w.sent("POST")


def h3_owner_stop_is_respected():
    w = World()
    w.go(30, "exited")
    assert w.memory()["owner_stopped"] == w.box()["Id"]
    w.update()
    for _ in range(2):
        w.go(5000)
        w.boot()
    assert w.go(5000, "dead") == "dead" and not w.sent("POST") and w.said("stopped by its owner") == 1
    w.go(10, "running")
    assert "owner_stopped" not in w.memory()
    assert w.go(130, "exited") == "running"  # guarded again
    w.docker.tags[REF] = w.box()["Image"]
    assert w.go(300, "exited") == "exited"
    assert w.go(130, "gone") == "running"  # gone altogether: promised to come back


def h4_passing_states():
    for status in ("paused", "restarting", "removing"):
        w = World()
        assert w.go(4000, status) == status and not w.sent("POST")
    w.go(6, "running")
    new = w.update()  # an ordinary update
    w.go(50, "exited")
    w.go(50, "gone")
    w.another()
    w.go(300)
    assert not w.sent("POST") and w.memory()["container"]["Image"] == new
    w.docker.tags[REF] = w.old
    for _ in range(4):  # trouble that ends starts the wait again
        w.go(100, "exited")
        w.go(10, "running")
    assert not w.sent("POST")
    w.go(60, "exited")
    w.breaks()
    w.go(20)
    w.heals()
    assert w.go(48) == "running"  # silence did not reset the wait


def h2_h15_h16_dead_is_replaced_and_volumes_live():
    w = World(shop(Volumes={"/so-sach": {}}))
    before, volumes = w.docker.show(w.box()), dict(w.docker.volumes)
    w.may_delete = True
    assert w.go(115, "dead") == "dead" and not w.sent("DELETE")
    assert w.go(15) == "running" and len(w.sent("DELETE")) == 1
    assert w.docker.volumes == volumes and mounts(before) == mounts(w.box())
    w.docker.tags.clear()
    kept = w.docker.images.pop(w.old)  # no image to be had: the dead one is kept
    assert w.go(500, "dead") == "dead" and len(w.sent("DELETE")) == 1
    w.docker.images[w.old], w.docker.tags[REF] = kept, w.old
    w.breaks("DELETE", (500, b'{"message":"device busy"}'))
    assert w.go(250) == "dead" and w.said("device busy") >= 1


def h7_h18_n2_pulls_exactly_the_remembered_image():
    digest, fresh = "sha256:" + "ab" * 32, "sha256:" + "7" * 64
    for ref, repo, tag in (
            ("kho.vidu.vn:5000/naota/app:on-dinh", "kho.vidu.vn:5000/naota/app", "on-dinh"),
            ("ghcr.io/vidu/naota:1.9", "ghcr.io/vidu/naota", "1.9"),
            ("kho.vidu.vn:5000/naota", "kho.vidu.vn:5000/naota", "latest"),
            ("abc123def456/naota:2", "abc123def456/naota", "2"), ("abc123def456", "abc123def456", "latest"),
            ("ghcr.io/vidu/naota@" + digest, "ghcr.io/vidu/naota", digest),
            ("kho:5000/naota:1@" + digest, "kho:5000/naota", digest)):
        w = World(shop(Image=ref), prepare=lambda w, req: w.update(ref))
        w.docker.tags.clear()
        w.docker.images.clear()
        assert w.go(250, "gone") == "gone" and w.said("manifest unknown") == 2  # two tries, two lines
        w.docker.registry[repo + "@:"[tag != digest] + tag] = {"Id": fresh, "Config": {"Cmd": ["x"]}}
        w.docker.on_pull = lambda: w.docker.tags.update({ref: fresh})
        assert w.go(125) == "running", ref
        pulls = w.sent("POST/images/")
        assert len(pulls) == 3 and pulls[-1][4] >= 3600
        assert all(parse_qs(urlsplit(p[2]).query) == {"fromImage": [repo], "tag": [tag]} for p in pulls)
        assert w.sent("containers/create")[-1][0] == pulls[-1][0]  # no second wait


def h19_bare_image_ids_are_never_pulled():
    def use(w, req): req["Image"] = w.old[cut]
    for cut in (slice(None), slice(7, None), slice(7, 19)):
        w = World(shop(), prepare=use)
        kept = w.docker.images.pop(w.old)
        w.docker.tags.clear()
        w.go(300, "gone")
        assert not w.sent("POST") and w.said("nowhere to be pulled from") == 2
        w.docker.images[w.old] = kept
        assert w.go(125) == "running" and not w.sent("POST/images/")


def h8_name_taken_at_the_last_moment():
    w = World()

    def watchtower(method, path):
        if "containers/create" in path and not w.box(): w.another(start=False)
    w.docker.broken = watchtower
    assert w.go(130, "gone") == "created" and w.said("leaving it to them") == 1 and len(w.sent("POST")) == 1


def h15_dead_no_more_after_a_long_pull():
    w = World()
    w.docker.tags.clear()
    w.docker.registry[REF] = w.docker.images.pop(w.old)
    w.docker.on_pull = lambda: w.box()["State"].update(Status="exited")
    assert w.go(130, "dead") == "exited" and not w.sent("DELETE") and len(w.sent("POST")) == 1


def h9_h17_missing_networks():
    w = World(shop(), {"proxy": {"Aliases": ["web"]}, "tools": {}}, prepare=lambda w, req: w.docker.net("tools"))
    del w.docker.nets["tools"]
    assert w.go(130, "gone") == "running" and w.nets() == {"shop_default", "proxy"}
    del w.docker.nets["shop_default"]
    assert w.go(400, "gone") == "created" and w.said("could not start") >= 2
    w.docker.net("shop_default")
    assert w.go(130) == "running" and w.said("without the network") == w.said("without the network tools") == 1


def h9_h17_interrupted_between_create_and_start():
    w = World(shop(), {"proxy": {"Aliases": ["web"]}})
    w.docker.broken = lambda m, p: ("connect" in p or "start" in p) and (500, b"")
    assert w.go(130, "gone") == "created"
    w.heals()
    w.boot()
    assert w.go(130) == "running" and "proxy" in w.nets()
    w.another(start=False)  # one made by somebody else gets no networks
    assert w.go(130) == "running" and "proxy" not in w.nets()


def h9_already_running_is_success():
    w = World()
    w.update()
    w.docker.broken = lambda m, p: "/start" in p and w.box()["State"].update(Status="running")
    assert w.go(130, "exited") == "running" and not w.said("could not") and w.said("started") == 1


def h10_nonsense_never_kills_it():
    odd = {"Name": "/naota", "Id": "x", "Image": "y", "State": [1], "Config": {"Env": 3},
           "HostConfig": {"a": 1}, "NetworkSettings": [2]}
    for reply in ((200, b""), (200, b"<html>"), (200, b"[]"), (200, b"{}"), (500, b"\xff"),
                  (200, b'{"Name":"/naota"}'), (200, b"[" * 99999), (200, json.dumps(odd).encode())):
        w = World()
        w.breaks("", reply)
        assert w.go(600) == "running" and not w.sent("POST") and len(w.lines) == 3, w.lines
        w.heals()
        assert w.go(130, "gone") == "running"


def h10_patience_and_retry_pace():
    w = World()

    def slow(method, path):
        if "containers/create" in path:
            w.now += 300
            return 500, b'{"message":"disk"}'
    w.docker.broken = slow
    w.go(1500, "gone")
    times = [r[0] for r in w.sent("POST")]
    assert len(times) >= 3 and all(b - a >= 420 for a, b in zip(times, times[1:]))
    assert w.said("disk") == len(times)
    assert all(r[4] <= 30 if r[1] == "GET" else r[4] >= 300 for r in w.docker.log)


def h10_bad_memory_files():
    good = World().memory()
    for text in ("", "{", "null", "[]", '{"container": null}', "\xff\xfe", "[" * 99999,
                 json.dumps({"container": {"Id": "x"}, "image": None}), json.dumps({**good, "image": 3})):
        w = World(None)
        w.path.write_text(text, encoding="latin-1")
        w.boot()
        w.go(300)
        assert w.said("cannot read the memory") == 1 and not w.sent("POST")


def h2_h3_memory_of_the_guard_before():  # section 3.3
    for stopped in (False, True):
        w = World()
        kept = {"container": w.docker.show(w.box()), "image": w.docker.images[w.old]["Config"]}
        if stopped: kept["owner_stopped"] = w.box()["Id"]
        w.go(0, "exited" if stopped else "gone")
        w.path.write_text(json.dumps(kept))
        w.update(Env=["KIEU=day"])
        w.boot()
        assert w.go(120) == ("exited" if stopped else "running")
        assert stopped or "KIEU=day" in w.box()["Config"]["Env"]


def mounts(box): return sorted((m["Destination"], m.get("Name") or m["Source"], m["RW"]) for m in box["Mounts"])


def same_but(before, after, old, new):
    """H6 as written: every difference must be explained, or it is a bug."""
    a, b = before["Config"], after["Config"]
    for key in set(a) | set(b):
        x, y, was, now = a.get(key), b.get(key), old.get(key), new.get(key)
        if x == y or not x and not y: continue
        if key == "Hostname":
            assert x == before["Id"][:12] and y == after["Id"][:12]
        elif key == "Env":
            assert set(x) - set(y) <= set(was or []) and set(y) - set(x) <= set(now or [])
        elif isinstance(x or y, dict):
            for k in set(x or {}) | set(y or {}):
                p, q = (x or {}).get(k), (y or {}).get(k)
                if p == q or k == "com.docker.compose.image" and (p, q) == (before["Image"], after["Image"]):
                    continue
                assert p in (None, (was or {}).get(k)) and q in (None, (now or {}).get(k)), (key, k)
        else:
            assert (x or None) == (was or None) and (y or None) == (now or None), (key, x, y)
    assert mounts(before) == mounts(after)
    names = {m.get("Name") for m in before["Mounts"]}
    a, b = before["HostConfig"], after["HostConfig"]
    for key in (set(a) | set(b)) - {"Binds", "Mounts"}:
        assert a.get(key) == b.get(key), key
    assert {x.split(":")[0] for x in set(b.get("Binds") or []) ^ set(a.get("Binds") or [])} <= names
    for m, n in zip(a.get("Mounts") or [], b.get("Mounts") or [], strict=True):
        assert m == n or {**m, "Source": n["Source"]} == n and not m.get("Source")
    a, b = before["NetworkSettings"]["Networks"], after["NetworkSettings"]["Networks"]
    assert set(a) == set(b)
    for net in a:
        for key in ("IPAMConfig", "Links", "DriverOpts"):
            assert a[net][key] == b[net][key], (net, key)
        assert set(a[net]["Aliases"] or []) - {before["Id"][:12]} == set(b[net]["Aliases"] or []) - {after["Id"][:12]}
        assert a[net]["MacAddress"] != b[net]["MacAddress"] or before["Config"].get("MacAddress")
    assert before["Id"][:12] not in json.dumps(after)


OLD = {"Entrypoint": ["/run.sh"], "User": "khach", "WorkingDir": "/app", "Cmd": ["serve"],
       "Env": ["PATH=/bin", "KIEU=nhe", "GONE=1"], "Labels": {"version": "3.1", "gone": "1"},
       "ExposedPorts": {"7777/tcp": {}, "9/udp": {}}, "Volumes": {"/cache": {}},
       "StopSignal": "SIGINT", "Healthcheck": {"Test": ["CMD", "old"], "Interval": 5}}
NEW = {"Cmd": ["serve2"], "Entrypoint": ["/new.sh"], "Env": ["PATH=/usr/bin", "KIEU=day"],
       "Labels": {"version": "3.2"}, "WorkingDir": "/srv", "ExposedPorts": {"8/tcp": {}},
       "Healthcheck": {"Test": ["CMD", "new"], "Interval": 9}}


def twin(request, extra=(), age="mid", image=OLD, forget=False, prepare=None):
    def ready(w, req):
        if prepare: prepare(w, req)
        if forget: w.breaks("/images/", (404, b"{}"))  # nobody knows what the old image held
    w = World(request, extra, age, image=image, prepare=ready)
    w.heals()
    before = w.docker.show(w.box())
    w.update(**NEW)
    assert w.go(130, "gone") == "running", w.lines
    after = w.docker.show(w.box())
    same_but(before, after, {} if forget else image, NEW)
    return w, after, after["Config"]


def h6_many_networks_and_nameless_volumes():
    req = shop(Hostname="quay-so-2", StopTimeout=30, Volumes={"/so-sach": {}, "/cache": {}},
               Labels={"ca": "sang", "traefik.enable": "true"}, Tty=True)
    req["HostConfig"].update(
        Binds=["kho-anh:/data/", "/etc/x:/x:ro", "doc:/doc:ro"], Links=["db:db"],
        Mounts=[{"Type": "volume", "Target": "/nameless", "ReadOnly": True},
                {"Type": "volume", "Source": "named", "Target": "/named"}])
    req["NetworkingConfig"]["EndpointsConfig"]["shop_default"].update(
        IPAMConfig={"IPv4Address": "172.20.0.99"}, DriverOpts={"a": "b"}, Links=["db:kho"])
    extra = {"proxy": {"Aliases": ["web"], "IPAMConfig": {"IPv4Address": "10.0.0.9"}}, "bridge": {}}
    for age in ("old", "mid", "new"):
        _, _, conf = twin(req, extra, age)
        assert conf["Labels"] == {"ca": "sang", "traefik.enable": "true", "version": "3.2"}
        assert conf["User"] == "" and conf["WorkingDir"] == "/srv" and conf["StopTimeout"] == 30
        assert set(conf["ExposedPorts"]) == {"7777/tcp", "8/tcp"} and conf["StopSignal"] == ""
        assert conf["Healthcheck"] == NEW["Healthcheck"] and conf["Hostname"] == "quay-so-2"
        assert "GONE=1" not in conf["Env"] and "KIEU=day" in conf["Env"]


def h6_nameless_volume_given_as_a_bare_bind():
    w = World()  # Docker takes a bind that is only a path, and names the volume itself
    w.box()["HostConfig"]["Binds"].append("/bare")
    w.box()["Mounts"].append({"Type": "volume", "Name": "f00d", "Destination": "/bare", "RW": True, "Mode": ""})
    w.go(6)
    before = mounts(w.box())
    assert w.go(130, "gone") == "running" and mounts(w.box()) == before


def h6_without_its_own_network():
    def lender(w, req): w.docker.run("cong", {"Image": REF, "Hostname": "cong"})

    def by_id(w, req):
        ident = w.docker.nets["shop_default"]
        req["HostConfig"]["NetworkMode"] = ident
        req["NetworkingConfig"] = {"EndpointsConfig": {ident: {"Aliases": ["naota"]}}}
    base = shop(NetworkingConfig=None, ExposedPorts=None)
    for mode in ("container:cong", "none", "host", "default", "bridge"):
        twin({**base, "HostConfig": {"NetworkMode": mode}}, prepare=lender)
    twin({**base, "HostConfig": {"UTSMode": "host"}})
    twin(shop(), {"proxy": {}}, prepare=by_id)


def h6_the_old_image_unknown():
    _, _, conf = twin(shop(User="toi"), forget=True)
    assert {"GONE=1", "KIEU=nhe"} < set(conf["Env"]) and conf["Cmd"] == ["serve"]
    assert conf["Labels"]["gone"] == "1" and conf["Entrypoint"] == ["/run.sh"]


def h6_commands_and_health():
    for given, entry, cmd in (
            ({}, ["/new.sh"], ["serve2"]), ({"Cmd": ["mine"]}, ["/new.sh"], ["mine"]),
            ({"Entrypoint": ["/mine"]}, ["/mine"], None), ({"Entrypoint": ["/run.sh"]}, ["/run.sh"], None),
            ({"Entrypoint": ["/mine"], "Cmd": ["serve"]}, ["/mine"], ["serve"]),
            ({"Entrypoint": [""], "Cmd": ["serve"]}, None, ["serve"]), ({"Entrypoint": []}, [], ["serve2"])):
        _, _, conf = twin(shop(**given))
        assert (conf["Entrypoint"], conf["Cmd"]) == (entry, cmd), given
    _, _, conf = twin(shop(Healthcheck={"Interval": 77}, WorkingDir="/"), image={**OLD, "WorkingDir": ""})
    assert conf["Healthcheck"] == {"Test": ["CMD", "new"], "Interval": 77} and conf["WorkingDir"] == "/"
    assert twin(shop(Healthcheck={"Test": ["NONE"]}))[2]["Healthcheck"]["Test"] == ["NONE"]


def h6_mac():
    mac = "02:11:22:33:44:55"
    for mode in ("shop_default", "bridge"):
        for age in ("old", "mid"):
            req = shop(MacAddress=mac, NetworkingConfig=None)
            req["HostConfig"]["NetworkMode"] = mode
            assert twin(req, {"proxy": {}}, age)[2]["MacAddress"] == mac
    req["NetworkingConfig"] = {"EndpointsConfig": {"bridge": {"MacAddress": mac}}}
    w, after, _ = twin(req, age="new")  # nobody can tell whose it was
    assert after["NetworkSettings"]["Networks"]["bridge"]["MacAddress"] != mac and not w.said("MAC")
    w = World(shop(MacAddress=mac))
    w.docker.age = "new"  # Docker itself was updated since
    w.go(130, "gone")
    assert w.box()["NetworkSettings"]["Networks"]["shop_default"]["MacAddress"] == mac
    w = World(shop(MacAddress=mac))
    w.docker.refuse_mac = True
    assert w.go(130, "gone") == "running" and w.said("refused the old MAC") == 1 and mac not in str(w.box())


def h11_compose_sees_nothing_to_do():
    label = "com.docker.compose.image"
    for matching in (True, False):
        _, after, conf = twin(shop(), prepare=lambda w, req: req["Labels"].update(
            {label: w.old if matching else "sha256:other"}))
        assert conf["Labels"][label] == (after["Image"] if matching else "sha256:other")


def h13_h14_h17_n1_neighbours_are_left_alone():
    w = World(name="c0")  # every fake container id starts with c0
    others = ["naota", "c0-guard", "watchtower", "xc0"]
    for name in others:
        w.docker.run(name, shop())
        w.docker.by_name(name)["State"]["Status"] = "dead"
    before = json.dumps([w.docker.by_name(n) for n in others])
    assert w.go(130, "gone") == "running" and w.docker.find("c0") is w.box()
    assert json.dumps([w.docker.by_name(n) for n in others]) == before


def h21_uses_nothing_but_docker():
    tree = list(ast.walk(ast.parse(CODE)))
    names = {a.name for n in tree if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module for n in tree if isinstance(n, ast.ImportFrom)}
    assert names == {"http.client", "json", "os", "signal", "socket", "time", "posixpath", "urllib.parse"}
    used = {n.attr for n in tree if isinstance(n, ast.Attribute)
            and isinstance(n.value, ast.Name) and n.value.id in ("os", "socket")}
    assert used == {"path", "open", "fsync", "replace", "environ", "_exit", "O_WRONLY", "O_CREAT", "O_TRUNC",
                    "socket", "AF_UNIX"}, used


@contextlib.contextmanager
def wire(space, answer):
    """A server on a real socket: unix where there is one, else loopback."""
    unix = hasattr(socket, "AF_UNIX")
    with tempfile.TemporaryDirectory() as tmp:
        server = socket.socket(socket.AF_UNIX if unix else socket.AF_INET)
        server.bind(tmp + "/s" if unix else ("127.0.0.1", 0))
        server.listen()
        where, asked = server.getsockname(), []
        space["SOCKET"] = where
        if not unix:
            SKIPPED.add("R5 unix socket: needs Linux, loopback TCP was used instead")
            space["Pipe"].connect = lambda pipe: setattr(
                pipe, "sock", socket.create_connection(where, pipe.timeout))

        def serve():
            with contextlib.suppress(OSError), server.accept()[0] as peer:
                time.sleep(0.05)  # let head and body both arrive
                asked.append(peer.recv(65536))
                answer(peer)
        threading.Thread(target=serve, daemon=True).start()
        yield asked
        server.close()


def h10_r5_real_sockets():
    space = load()
    chunked = b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n3\r\n{\"a\r\n5\r\n\":1}\n\r\n0\r\n\r\n"
    with wire(space, lambda peer: peer.sendall(chunked)) as asked:
        assert space["send"]("POST", "/x?y=1", {"b": 2}, 5) == (200, b'{"a":1}\n')
        assert asked[0].startswith(b"POST /x?y=1 HTTP/1.1\r\n") and asked[0].endswith(b'{"b": 2}')
    with wire(space, lambda peer: peer.sendall(b"HTTP/1.1 204 No Content\r\n\r\n")) as asked:
        assert space["send"]("POST", "/x", None, 5) == (204, b"") and b"Content-Length: 0" in asked[0]

    def trickle(peer):
        peer.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
        while True:
            peer.sendall(b"x")
            time.sleep(0.02)
    for answer in (lambda peer: time.sleep(2), trickle):  # silent, or never done
        with wire(space, answer):
            start = time.monotonic()
            with contextlib.suppress(TimeoutError):
                space["send"]("GET", "/x", None, 0.4)
                raise AssertionError("should have given up")
            assert time.monotonic() - start < 1.5


CHILD = """
import os, signal, sys, threading, time
space = {"__name__": "guard"}
exec(sys.stdin.read(), space)
def hang(*a):
    if os.name == "posix":
        threading.Timer(0.3, os.kill, (os.getpid(), signal.SIGTERM)).start()
        time.sleep(30)
    return 500, b""
space["Guard"].__init__.__defaults__ = (sys.argv[1], hang, time.monotonic)
if os.name != "posix":
    space["time"].sleep = lambda s: signal.raise_signal(signal.SIGTERM)
space["main"]()
"""


def h10_h12_sigterm_ends_it_at_once():
    if os.name != "posix":  # Windows cannot interrupt a blocked wait, so there it dies while sleeping
        SKIPPED.add("H10 SIGTERM while Docker does not answer: needs Linux")
    for given, name in (("", "naota"), ("bea", "bea")):
        with tempfile.TemporaryDirectory() as tmp:
            done = subprocess.run([sys.executable, "-u", "-c", CHILD, tmp], input=CODE, text=True,
                                  capture_output=True, timeout=15, env={**os.environ, "NAOTA_NAME": given})
        assert not done.returncode and "guarding the container named %s\n" % name in done.stdout, done.stderr


if __name__ == "__main__":
    failed, source = 0, (ROOT / "docker" / "guard.py").read_text(encoding="utf-8")
    for label, CODE in (("original", source), ("embedded", sync_guard.shrink(source) + "\n")):
        failed += play(globals(), label, lambda: [WORLDS.pop().audit() for _ in WORLDS[:]])
        WORLDS.clear()
    print(*("SKIPPED " + note for note in sorted(SKIPPED)), sep="\n")
    sys.exit(bool(failed))
