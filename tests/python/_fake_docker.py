"""A Docker daemon in memory. It refuses what the real one refuses, mixes image
defaults into containers the way the real one does, and logs every request."""
import copy, hashlib, itertools, json, random, sys, traceback  # noqa: E401
from urllib.parse import parse_qs, unquote, urlsplit


def bad(why): return 400, {"message": why}


def play(space, label="", after=lambda: None):
    """Runs every case (h<number>_...) of a test file, answers the failures."""
    failed, cases = 0, [f for name, f in list(space.items()) if name[0] == "h" and name[1:2].isdigit()]
    for case in cases:
        try:
            case()
            after()
            print("ok  ", label, case.__name__)
        except Exception:
            failed += 1
            print("FAIL", label, case.__name__)
            traceback.print_exc(limit=-3, file=sys.stdout)
    print("%d cases, %d failed" % (len(cases), failed))
    return failed


class Docker:
    def __init__(self, clock, age="mid"):
        self.clock, self.age = clock, age  # age: old, mid, new
        self.ids = itertools.count(1)
        self.images, self.tags, self.registry = {}, {}, {}
        self.boxes, self.volumes, self.nets = {}, {}, {}
        for net in ("bridge", "host", "none", "shop_default", "proxy"):
            self.net(net)
        self.log = []  # (time, method, path, body, limit)
        self.broken = lambda method, path: None  # or a canned (status, bytes)
        self.refuse_mac = False
        self.on_pull = lambda: None

    def hex(self, kind): return (kind + hashlib.sha256(b"%d" % next(self.ids)).hexdigest())[:64]

    def net(self, name): self.nets[name] = self.hex("aaa")

    def image(self, tag, **config):
        ident = "sha256:" + self.hex("1fa")
        self.images[ident] = {"Id": ident, "Config": config}
        self.tags[tag] = ident
        return ident

    def find_image(self, ref):
        bare = ref.removeprefix("sha256:")
        return self.tags.get(ref) or next((i for i in self.images if i[7:].startswith(bare)), None)

    def by_name(self, name): return next((b for b in self.boxes.values() if b["Name"] == "/" + name), None)

    def find(self, key):
        exact = self.boxes.get(key) or self.by_name(key)
        return exact or next((b for i, b in self.boxes.items() if i.startswith(key)), None)

    def show(self, box):
        out = copy.deepcopy(box)
        random.shuffle(out["Mounts"])
        out["State"]["Health"] = {"Log": [random.random()]}
        if self.age == "new": out["Config"].pop("MacAddress", None)
        return out

    # What people and Watchtower do; the guard only comes through __call__.
    def run(self, name, request, extra=(), start=True):
        code, out = self.create(name, copy.deepcopy(request))
        assert code == 201, out
        box = self.boxes[out["Id"]]
        for net, end in dict(extra).items():
            assert self.connect(net, box, end)[0] == 200
        assert not start or self.start(box)[0] == 204

    def __call__(self, method, path, body, limit):
        body = json.loads(json.dumps(body))
        self.log.append((self.clock(), method, path, copy.deepcopy(body), limit))
        canned = self.broken(method, path)
        if canned: return canned
        code, out = self.route(method, path, body or {})
        return code, out if isinstance(out, bytes) else json.dumps(out).encode() + b"\n"

    def route(self, method, path, body):
        url = urlsplit(path)
        parts = unquote(url.path).strip("/").split("/")
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if (method, parts) == ("POST", ["containers", "create"]):
            return self.create(query["name"], body)
        if (method, parts) == ("POST", ["images", "create"]): return self.pull(query)
        if method == "GET" and parts[0] == "images":
            ident = self.find_image("/".join(parts[1:-1]))
            return (200, self.images[ident]) if ident else (404, {"message": "No such image"})
        if parts[0] == "networks" and parts[2] == "connect":
            return self.connect(parts[1], self.find(body["Container"]), body["EndpointConfig"])
        box = self.find(parts[1])
        if not box: return 404, {"message": "No such container: " + parts[1]}
        if method == "DELETE":
            if box["State"]["Status"] == "running": return 409, {"message": "container is running"}
            del self.boxes[box["Id"]]
            return 204, b""
        return (200, self.show(box)) if method == "GET" else self.start(box)

    def pull(self, query):
        ref, tag = query["fromImage"], query.get("tag", "")
        ref += ("@" if tag.startswith("sha256:") else ":") + tag
        self.on_pull()
        lines = [{"status": "Pulling from " + ref}] * 3
        if ref in self.registry:
            self.images[self.registry[ref]["Id"]] = self.registry[ref]
            self.tags[ref] = self.registry[ref]["Id"]
        else:  # the status is 200 all the same
            lines += [{"errorDetail": {}, "error": "manifest unknown"}]
        return 200, b"".join(json.dumps(x).encode() + b"\r\n" for x in lines)

    def create(self, name, conf):
        host = conf.pop("HostConfig", None) or {}
        ends = (conf.pop("NetworkingConfig", None) or {}).get("EndpointsConfig") or {}
        mode = host.get("NetworkMode") or "default"
        image = self.find_image(conf["Image"])
        if self.by_name(name): return 409, {"message": 'Conflict. The name "/%s" is in use' % name}
        if not image: return 404, {"message": "No such image: " + conf["Image"]}
        end, borrowed = ends.get(mode) or {}, mode.startswith("container:")
        a, b = conf.get("MacAddress"), end.get("MacAddress")
        mac = {"old": a, "mid": a or b, "new": b}[self.age]
        for wrong, why in (
                (len(ends) > 1 and self.age == "old", "cannot be connected to more than one network"),
                (set(ends) - {mode}, "settings for a network that is not the main one"),
                (mode in ("default", "bridge") and end.get("Aliases"), "alias is only for user networks"),
                (self.age == "mid" and a and b and a != b, "conflicting MAC addresses"),
                (mac and self.refuse_mac, "bad MAC address"),
                (borrowed and (conf.get("Hostname") or conf.get("ExposedPorts") or host.get("PortBindings") or a),
                 "conflicting options: container network"),
                (any("/" in x.partition(":")[2] for x in host.get("Links") or []), "bad link"),
                (host.get("UTSMode") == "host" and conf.get("Hostname"), "hostname and the UTS mode")):
            if wrong: return bad(why)
        cid = self.hex("c0")
        empty = dict.fromkeys(("Env", "Cmd", "Entrypoint", "Labels"))
        conf = {**empty, "Hostname": "", "User": "", "Tty": False, "WorkingDir": "", **conf, "MacAddress": mac}
        self.merge(conf, self.images[image]["Config"])
        if not conf["Entrypoint"] and not conf["Cmd"]: return bad("no command specified")
        mounts = self.mount(conf, host)
        if mounts is None: return bad("Duplicate mount point")
        lent = self.find(mode[10:])["Config"]["Hostname"] if borrowed else mode == "host" and "vps"
        conf["Hostname"] = conf["Hostname"] or lent or cid[:12]
        if host.get("Links"):
            host["Links"] = ["/%s:/%s/%s" % (a.strip("/"), name, b) for a, _, b in
                             (x.partition(":") for x in host["Links"])]
        box = {"Id": cid, "Created": self.clock(), "Name": "/" + name, "Image": image,
               "State": {"Status": "created"}, "Config": conf, "HostConfig": host,
               "Mounts": mounts, "NetworkSettings": {"SandboxID": "", "Networks": {}}}
        self.boxes[cid] = box
        if not borrowed:
            main = "bridge" if mode == "default" else mode
            self.attach(box, next((n for n, i in self.nets.items() if i == main), main), end)
        return 201, {"Id": cid, "Warnings": []}

    def merge(self, conf, image):
        for key in ("User", "WorkingDir", "StopSignal"):
            conf[key] = conf.get(key) or image.get(key) or ""
        for key in ("Labels", "ExposedPorts", "Volumes"):
            conf[key] = {**(image.get(key) or {}), **(conf.get(key) or {})}
        env = conf["Env"] or []
        have = {e.partition("=")[0] for e in env}
        conf["Env"] = env + [e for e in image.get("Env") or [] if e.partition("=")[0] not in have]
        if not conf["Entrypoint"]:
            conf["Cmd"] = conf["Cmd"] or image.get("Cmd")
            if conf["Entrypoint"] is None: conf["Entrypoint"] = image.get("Entrypoint")
        if conf["Entrypoint"] == [""]: conf["Entrypoint"] = None
        if image.get("Healthcheck") or conf.get("Healthcheck"):
            mine = {k: v for k, v in (conf.get("Healthcheck") or {}).items() if v}
            conf["Healthcheck"] = {**(image.get("Healthcheck") or {}), **mine}

    def mount(self, conf, host):
        wanted = []  # (path, name or source, writable, type)
        for bind in host.get("Binds") or []:
            src, path, how = (bind.split(":") + [""])[:3]
            wanted.append((path.rstrip("/"), src, how != "ro", "bind" if src[0] == "/" else "volume"))
        for m in host.get("Mounts") or []:
            wanted.append((m["Target"], m.get("Source"), not m.get("ReadOnly"), m["Type"]))
        taken = [w[0] for w in wanted]
        if len(set(taken)) < len(taken): return None
        wanted += [(p, None, True, "volume") for p in conf["Volumes"] if p not in taken]
        out = []
        for path, name, rw, kind in wanted:
            name = name or self.hex("f0")
            if kind == "volume": self.volumes.setdefault(name, "data of " + name)
            out.append({"Type": kind, "Name" if kind == "volume" else "Source": name,
                        "Destination": path, "RW": rw, "Mode": "" if rw else "ro"})
        return out

    def attach(self, box, net, end):
        alias, n = list(end.get("Aliases") or []), next(self.ids)
        if self.age == "old" and net not in ("bridge", "host", "none"): alias.append(box["Id"][:12])
        box["NetworkSettings"]["Networks"][net] = {
            **{k: end.get(k) for k in ("IPAMConfig", "Links", "DriverOpts")}, "Aliases": alias or None,
            "NetworkID": self.nets.get(net, ""), "IPAddress": "172.20.0.%d" % n,
            "MacAddress": end.get("MacAddress") or "02:42:ac:14:00:%02x" % n,
            "DNSNames": alias + [box["Id"][:12]]}

    def connect(self, net, box, end):
        if net not in self.nets: return 404, {"message": "network %s not found" % net}
        if net in box["NetworkSettings"]["Networks"]: return bad("already connected to " + net)
        if net == "bridge" and end.get("Aliases"): return bad("alias is only for user networks")
        self.attach(box, net, end)
        return 200, b""

    def start(self, box):
        if box["State"]["Status"] == "running": return 304, b""
        for net in box["NetworkSettings"]["Networks"]:
            if net not in self.nets: return 404, {"message": "network %s not found" % net}
        box["State"]["Status"] = "running"
        return 204, b""
