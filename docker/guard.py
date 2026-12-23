# NAOTA container guard: brings NAOTA back when an update dies half way.
# Runs alone in its own container and talks only to the Docker socket.
# This is the only copy to edit. tools/sync_guard.py strips the comments and
# embeds the rest in the compose files, so: ASCII only, no dollar sign,
# no docstrings, and few bytes (python tools/sync_guard.py says how many).
import http.client
import json
import os
import signal
import socket
import time
from posixpath import normpath
from urllib.parse import quote, urlencode

SOCKET = "/var/run/docker.sock"
WAIT = 120  # promised to customers: trouble must last this long
POLL = 5
QUICK = 20  # a plain question
SLOW = 600  # create, start, remove; also the longest silence in a pull
PULL = 7200


class Pipe(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(SOCKET)


def send(method, path, body, limit):
    end = time.monotonic() + limit
    pipe = Pipe("docker", timeout=min(limit, SLOW))
    try:
        data = body and json.dumps(body)
        pipe.request(method, path, data, {"Content-Type": "application/json"})
        reply = pipe.getresponse()
        # A pull streams for long and only its end matters. Zero keeps all.
        keep = 9999 if limit == PULL else 0
        text = b""
        while piece := reply.read1(65536):
            text = (text + piece)[-keep:]
            if time.monotonic() > end:
                raise TimeoutError("timed out")
        return reply.status, text
    finally:
        pipe.close()


# Splits the networks into: mode, settings on the main one, on the others.
def networks(c):
    mode = c["HostConfig"].get("NetworkMode") or "default"
    if mode in ("none", "host") or mode.startswith("container:"):
        return mode, {}, {}
    nets = c["NetworkSettings"].get("Networks") or {}
    main = "bridge" if mode == "default" else mode
    ends = {}
    for name, net in nets.items():
        if mode not in nets and (net.get("NetworkID") or "").startswith(mode):
            main = name  # the mode may be a network id
        # Addresses in use are left out: nothing tells who chose them.
        keys = "IPAMConfig", "Links", "DriverOpts", "GwPriority"
        ends[name] = {k: net[k] for k in keys if net.get(k) is not None}
        alias = [a for a in net.get("Aliases") or [] if a not in (c["Id"], c["Id"][:12])]
        if alias and name != "bridge":  # refused on the default bridge
            ends[name]["Aliases"] = alias
    return mode, ends.pop(main, {}), ends


# Takes out what the container only had because its old image said so.
# Answers whether the owner chose the Entrypoint.
def peel(conf, old, ports):
    if normpath(conf.get("WorkingDir") or "") == normpath(old.get("WorkingDir") or ""):
        conf["WorkingDir"] = ""
    for key in "User", "StopSignal", "Shell", "ArgsEscaped":
        if conf.get(key) == old.get(key):
            conf.pop(key, None)
    for key in "Labels", "ExposedPorts", "Volumes", "Healthcheck":
        was, has = old.get(key) or {}, conf.get(key) or {}
        # A published port must stay exposed or Docker will not publish it.
        conf[key] = {k: v for k, v in has.items() if k in ports or k not in was or was[k] != v} or None
    conf["Env"] = [e for e in conf.get("Env") or [] if e not in (old.get("Env") or [])]
    # Docker takes the image Cmd only when the owner gave no Entrypoint.
    entry, cmd, was = conf.get("Entrypoint"), conf.get("Cmd"), old.get("Cmd")
    ours = (entry or None) != (old.get("Entrypoint") or None) or was and not cmd
    if not ours:
        conf["Entrypoint"] = None
    if cmd == was and (not ours or entry == []):
        conf["Cmd"] = None
    return ours


# The create request for a twin of the remembered container on image img.
def recipe(mem, img, keep_mac):
    c = json.loads(json.dumps(mem["container"]))
    cid, conf, host, old = c["Id"], c["Config"], c["HostConfig"], mem.get("image")
    mode, main, _ = networks(c)
    # Compose compares this label with the image to see if there is work to do.
    labels = conf.get("Labels") or {}
    if labels.get("com.docker.compose.image") == c["Image"]:
        labels["com.docker.compose.image"] = img["Id"]
    ours = old is None or peel(conf, old, host.get("PortBindings") or {})
    if ours and conf.get("Entrypoint") is None and (img.get("Config") or {}).get("Entrypoint"):
        conf["Entrypoint"] = [""]  # how Docker is told "none"

    # Volumes without a name are found again by the name Docker gave them.
    vols = {normpath(m["Destination"]): m for m in c["Mounts"] if m.get("Type") == "volume"}
    binds = [b for b in host.get("Binds") or [] if ":" in b]
    for b in binds:
        vols.pop(normpath(b.split(":")[1]), None)
    for m in host.get("Mounts") or []:
        vol = vols.pop(normpath(m["Target"]), None)
        if vol and m["Type"] == "volume":
            m["Source"] = vol["Name"]
    for path, m in vols.items():
        how = m.get("Mode") if m["RW"] else "ro"
        binds.append(":".join([m["Name"], path] + ([how] if how else [])))
    host["Binds"] = binds or host.get("Binds")
    # Links are shown as /db:/naota/db but wanted as /db:db.
    pairs = [x.partition(":") for x in host.get("Links") or []]
    host["Links"] = [a + ":" + b.split("/")[-1] for a, _, b in pairs] or None

    mac = conf.pop("MacAddress", None)
    if conf.get("Hostname") == cid[:12] or host.get("UTSMode") == "host":
        conf["Hostname"] = ""
    if mode.startswith("container:"):
        conf.update(Hostname="", Domainname="", ExposedPorts=None)
    elif mac and keep_mac:  # old Docker reads one place, new Docker the other
        conf["MacAddress"] = mac
        if mode not in ("none", "host"):
            main["MacAddress"] = mac
    conf["HostConfig"] = host
    if main:
        conf["NetworkingConfig"] = {"EndpointsConfig": {mode: main}}
    return conf


class Guard:
    def __init__(self, name, folder="/guard", send=send, clock=time.monotonic):
        self.name, self.send, self.clock = name, send, clock
        self.path = os.path.join(folder, name + ".json")
        self.mem = {}  # keys: container, image, owner_stopped, made
        self.env = set()  # never to be printed
        self.since = None  # when the present trouble began
        self.seen = clock()
        self.asked = self.noted = self.unsaved = None
        self.say("guarding the container named " + name)
        try:
            with open(self.path, encoding="utf-8") as f:
                mem = json.load(f)
            recipe(mem, {"Id": ""}, True)  # what cannot be used is no memory
            self.env.update(mem["container"]["Config"].get("Env") or [])
            self.mem = mem
        except FileNotFoundError:
            pass
        except Exception:
            self.say("cannot read the memory file, starting without it")

    def say(self, text):
        text = time.strftime("%Y-%m-%d %H:%M:%SZ ", time.gmtime()) + text
        try:
            print(text.encode("ascii", "replace").decode(), flush=True)
        except OSError:
            pass  # a broken log must not stop the guard

    # For what may repeat every round: said once until something else happens.
    def note(self, text):
        if text != self.noted:
            self.say(text)
        self.noted = text

    # Docker quotes the settings it dislikes, so secrets are masked here.
    def fail(self, what, code, out):
        text = str(out.get("message") or out.get("error"))
        hide = self.env | {v for e in self.env if len(v := e.partition("=")[2]) > 3}
        for word in sorted(hide - {""}, key=len, reverse=True):
            text = text.replace(word, "***")
        self.say("%s: %s %s" % (what, code or "no answer,", " ".join(text.split())[:200]))

    def save(self):
        tmp = self.path + ".new"
        try:
            flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
            with open(os.open(tmp, flags, 0o600), "w") as f:
                json.dump(self.mem, f)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            self.unsaved = False
        except OSError:
            if not self.unsaved:
                self.say("cannot write the memory file")
            self.unsaved = True

    # Answers (status, object). Status 0: no answer at all.
    def call(self, method, path, body=None, limit=SLOW):
        try:
            code, text = self.send(method, path, body, limit)
        except (OSError, http.client.HTTPException) as e:
            return 0, {"message": str(e)}
        # A pull answers with a stream; an error is its last line.
        for part in text, text.strip().split(b"\n")[-1]:
            try:
                out = json.loads(part)
                return code, out if isinstance(out, dict) else {}
            except ValueError:
                pass
        return code, {}

    # The container, None when there is none, False when Docker cannot say.
    def look(self):
        code, c = self.call("GET", "/containers/%s/json" % quote(self.name), None, QUICK)
        if code == 404:
            return None
        need = "Name", "Id", "Image", "State", "Config", "HostConfig", "NetworkSettings"
        if code != 200 or not all(c.get(k) for k in need):
            return False
        if c["Name"] != "/" + self.name:
            return None  # Docker matched the start of a stranger's id
        # Docker lists mounts in random order.
        c["Mounts"] = sorted(c.get("Mounts") or [], key=str)
        self.env.update(c["Config"].get("Env") or [])
        return c

    def image(self, ref):
        code, out = self.call("GET", "/images/%s/json" % quote(ref, "/:@"), None, QUICK)
        return code if code != 200 or out.get("Id") else 0, out

    def learn(self, c):
        was, img = self.mem.get("container"), self.mem.get("image")
        if not was or was["Id"] != c["Id"]:
            was = img = None
            self.say("watching container %s, image %s" % (c["Id"][:12], c["Config"]["Image"]))
        if img is None and self.asked != c["Id"]:
            code, out = self.image(c["Image"])
            if code == 200:
                img = out.get("Config") or {}
            if code in (200, 404):
                self.asked = c["Id"]
        same = was and all(was[k] == c[k] for k in ("Config", "HostConfig", "Mounts"))
        if not same or networks(was) != networks(c) or self.mem != {"container": was, "image": img}:
            self.mem = {"container": c, "image": img}
            self.save()

    # True: trouble. False: leave alone. None: cannot tell yet.
    def judge(self, c, status):
        mem = self.mem
        if not c:
            return bool(mem)
        if c["Id"] == mem.get("owner_stopped"):
            return False
        if status == "created" or status == "dead" and mem:
            return True
        if status not in ("exited", "dead"):
            return None if status == "removing" else False
        if not mem or mem["container"]["Id"] != c["Id"]:
            self.note("%s is %s and I never saw it run, leaving it alone" % (self.name, status))
            return False
        code, img = self.image(c["Config"]["Image"])
        if code == 200 and img["Id"] == c["Image"]:
            mem["owner_stopped"] = c["Id"]
            self.save()
            self.say(self.name + " was stopped by its owner, leaving it alone")
            return False
        return True if code in (200, 404) else None

    def step(self):
        c, now = self.look(), self.clock()
        gap, self.seen = now - self.seen, now
        if c is False:
            return self.note("Docker gives no usable answer, still asking")
        status = c["State"].get("Status") if c else "gone"
        if status == "running":
            self.since = self.noted = None
            return self.learn(c)
        bad = self.judge(c, status)
        if bad is False:
            self.since = None
        elif status == "removing":
            if self.since is not None:
                self.since += gap  # someone is at work: the wait stands still
        elif self.since is None:
            self.since = now
            self.say("%s is %s, stepping in after %d seconds" % (self.name, status, WAIT))
        elif bad and now - self.since >= WAIT:
            self.since = now
            done = self.rebuild(c) if status in ("gone", "dead") else self.start(c)
            self.since = None if done else self.clock()

    def start(self, c):
        cid = c["Id"]
        # Only for a container made here. NAOTA short of a network beats none.
        if cid == self.mem.get("made"):
            have = c["NetworkSettings"].get("Networks") or {}
            for net, end in networks(self.mem["container"])[2].items():
                if net not in have:
                    body = {"Container": cid, "EndpointConfig": end}
                    code, out = self.call("POST", "/networks/%s/connect" % quote(net, ""), body)
                    if code != 200:
                        self.fail("going on without the network " + net, code, out)
        code, out = self.call("POST", "/containers/%s/start" % cid)
        if code not in (204, 304):  # 304: it already runs
            return self.fail("could not start " + self.name, code, out)
        self.say("started %s (container %s)" % (self.name, cid[:12]))
        return True

    # Answers the image ref now points to, pulling it if it is gone.
    def fetch(self, ref, old_id):
        code, img = self.image(ref)
        if code == 404:
            # Made from an image id: a registry would hand out a stranger.
            bare = ref.removeprefix("sha256:")
            if bare != ref or old_id[7:].startswith(bare):
                return self.say("image %s is gone, a bare id has nowhere to be pulled from" % ref)
            repo, _, tag = ref.partition("@")
            head, colon, last = repo.rpartition(":")
            if colon and "/" not in last:  # else it is a registry port
                repo, tag = head, tag or last
            self.say("the image is gone, pulling " + ref)
            ask = urlencode({"fromImage": repo, "tag": tag or "latest"})
            out = self.call("POST", "/images/create?" + ask, None, PULL)
            code, img = self.image(ref)
            if code == 404:
                return self.fail("could not pull " + ref, *out)
        return img if code == 200 else self.fail("could not check the image " + ref, code, img)

    def rebuild(self, dead):
        ref = self.mem["container"]["Config"]["Image"]
        img = self.fetch(ref, self.mem["container"]["Image"])
        if not img:
            return
        c = self.look()  # a pull is long, things may have moved
        if c is False or c and (not dead or c["Id"] != dead["Id"] or c["State"]["Status"] != "dead"):
            return self.say(self.name + " may have changed, looking again")
        if c:  # not forced, and the volumes stay
            code, out = self.call("DELETE", "/containers/" + c["Id"])
            if code not in (204, 404):
                return self.fail("could not remove the dead " + self.name, code, out)
            self.say("removed the dead container " + c["Id"][:12])
        for keep_mac in True, False:
            body = recipe(self.mem, img, keep_mac)
            code, out = self.call("POST", "/containers/create?name=" + quote(self.name), body)
            if code in (0, 201) or "MacAddress" not in body:
                break
        if code == 409:
            return self.say("someone else just made %s, leaving it to them" % self.name)
        if code != 201 or not out.get("Id"):
            return self.fail("could not create " + self.name, code, out)
        if not keep_mac:
            self.say("Docker refused the old MAC address")
        self.say("created %s again from %s" % (self.name, ref))
        self.mem["made"] = out["Id"]
        self.save()
        return self.start({"Id": out["Id"], "NetworkSettings": {}})

    # One round. Answers how many seconds to sleep.
    def tick(self):
        try:
            self.step()
            if self.unsaved:
                self.save()
        except Exception as e:  # its text could hold a secret
            self.note("unexpected %s, going on" % type(e).__name__)
        left = 0 if self.since is None else self.since + WAIT - self.clock()
        return left if 0 < left < POLL else POLL


def main():
    # As process 1 we would otherwise ignore SIGTERM. Saving is atomic.
    signal.signal(signal.SIGTERM, lambda *_: os._exit(0))
    guard = Guard(os.environ.get("NAOTA_NAME") or "naota")
    while True:
        time.sleep(guard.tick())


if __name__ == "__main__":
    main()
