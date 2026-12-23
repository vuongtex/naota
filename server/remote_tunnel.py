"""The remote tunnel: one thread keeps at most one tunnel open, as the owner last asked.

The owner's wish is a numbered turn. Every wait in the keeper ends the moment a newer turn
exists, and whatever was open is closed on the way out, before the newer wish is served.
"""
import json
import logging
import math
import os
import re
import socket
import threading

import tunnel_text as text
from gate_kit import phrase, write_whole
from tunnel_tools import ASK_LIMIT, GRACE, POLL, Child, Cloudflared, NoBuild, Tailscale, Tools, plain_reason

log = logging.getLogger("naota.tunnel")
MODES = ("quick", "token", "tailscale")
TICK = 1             # seconds between looks at the password and the settings
MAX_DELAY = 120      # never longer between two attempts
STEADY = 60          # running this long makes the next retry quick again
CONNECT_LIMIT = 90   # not connected by then: start over
SERVE_LIMIT = 20     # tailscale serve standing still: stop it and ask again
SERVE_REST = 15
TS_BACK = 11         # seconds before asking a Tailscale that was not ready again
TS_WATCH = 15        # seconds between looks at Tailscale, and between cleanup attempts
DISABLE_WAIT = 14.5  # the Off button must be answered within 15 seconds
_GONE = re.compile(r"not exist|no serve config|nothing to", re.I)
_ENABLE = re.compile(r"https://login\.tailscale\.com/[^\s\"'<>]+")
_TS_LINK = re.compile(r"https://[a-z0-9.-]+\.ts\.net\b", re.I)
_OLD_COMMAND = re.compile(
    r"cloudflared(\.exe)?\"?\s+tunnel --no-autoupdate (run\s*$|--url http://)", re.I)

# Scenes the app has no sentence for yet; every other reason is a key `ra.m.<name>`.
SAY = {
    "settings": ("Không đọc được cài đặt nên đường hầm đang đóng cho an toàn.",
                 "The settings cannot be read, so the tunnel stays closed to be safe."),
    "unsaved": ("Đã đóng đường hầm, nhưng chưa ghi được cài đặt. Lần sau khởi động nó có thể tự bật lại.",
                "The tunnel is closed, but the settings could not be saved. It may come back at the next start."),
    "unwritten": ("Không ghi được cài đặt nên chưa bật gì. Hãy kiểm tra ổ đĩa rồi thử lại.",
                  "The settings could not be saved, so nothing was turned on. Check the disk and retry."),
    "slow": ("Mãi chưa nối được tới Cloudflare. Naota đang thử lại.",
             "Could not connect to Cloudflare in time. Naota is trying again."),
    "old": ("Đường hầm cũ từ lần chạy trước chưa tắt được. Naota đang thử lại.",
            "A tunnel left from the previous run could not be stopped yet. Naota is trying again."),
    "ts_silent": ("Tailscale không trả lời. Naota đang thử lại.", "Tailscale does not answer. Naota is trying again."),
    "ts_left": ("Chưa gỡ được link Tailscale, máy vẫn có thể mở được từ xa. Hãy bật Tailscale lên, Naota sẽ tự gỡ.",
                "The Tailscale link could not be removed yet, so remote access may still work. "
                "Start Tailscale and Naota will remove it."),
    "closing": ("Đường hầm chưa đóng xong. Naota vẫn đang đóng, hãy xem lại sau ít giây.",
                "The tunnel is not fully closed yet. Naota is still closing it; look again in a few seconds."),
    "unexpected": ("Có lỗi lạ khi mở đường hầm. Naota sẽ tự thử lại.",
                   "Something unexpected went wrong. Naota will try again.")}


def _because(name, **values):
    """A reason, put into words only when somebody asks, in the language of that person."""
    return name, values


def _mode(config):
    mode = (config or {}).get("mode")
    return mode if mode in MODES else "quick"


class _Changed(Exception):
    """The owner asked for something newer."""


class _Barred(Exception):
    """Not allowed to be open (any more). `watch`: reopen when it is allowed again."""

    def __init__(self, state, reason, watch):
        super().__init__(state)
        self.state, self.reason, self.watch = state, reason, watch


class _Trouble(Exception):
    """This attempt failed; .delay overrides the growing pause."""

    def __init__(self, reason, state="waiting", delay=None):
        super().__init__(state)
        self.reason, self.state, self.delay = reason, state, delay


class RemoteTunnel:
    """read_settings() -> dict; save_settings(patch) changes only the keys given;
    has_password() -> bool; kill_tree(pid) -> bool. The rest can be faked in tests."""

    def __init__(self, folder, read_settings, save_settings, has_password, pick, words, kill_tree,
                 env=os.environ, tools=None, **parts):
        self.folder, self._env = os.fspath(folder), env
        self._pick, self._words = pick, words
        self._read, self._save, self._has_password = read_settings, save_settings, has_password
        self.tools = tools or Tools(log, kill_tree)
        self.clock = self.tools.clock
        self.cloudflared = Cloudflared(self.tools, folder, **parts)
        self.tailscale = Tailscale(self.tools, **{k: v for k, v in parts.items() if k == "which"})
        self._pid_file = os.path.join(self.folder, "remote-tunnel.pid")
        self._birth_file = os.path.join(self.folder, "remote-tunnel.birth.json")
        self._mark_file = os.path.join(self.folder, "remote-tunnel.tailscale")
        self._cv = threading.Condition(threading.RLock())
        self._choice = threading.Lock()  # settings and wish change together; taken before _cv
        self._turn, self._plan, self._closed_turn = 0, "off", 0
        self._thread, self._exposed = None, False
        self._debt = os.path.exists(self._mark_file)      # a Tailscale link may be ours
        self._orphan = os.path.exists(self._pid_file)     # a cloudflared may still live
        self._blind, self._looked = 0, 0.0
        self._names = {socket.gethostname(), socket.gethostname() + ".local"}
        self._facts = self._blank("off")

    @staticmethod
    def _blank(state, error=None):
        return {"state": state, "error": error, "url": "", "hostnames": [], "service_mismatch": [],
                "since": 0, "enable_url": ""}

    def _say(self, error):
        name, values = error
        if name in SAY:
            return self._pick(*SAY[name])
        values = {key: self._pick(*value) if isinstance(value, tuple) else value for key, value in values.items()}
        return phrase(self._words, "ra.m." + name, **values).strip()

    # ---- questions, from any thread ------------------------------------------------------

    def may_be_open(self):
        """Instant answer for the login guard: true from before opening until really closed."""
        return self._exposed or self._debt or self._orphan

    def _config(self):
        """The remote_tunnel settings, or None when they cannot be trusted."""
        try:
            found = self._read().get("remote_tunnel", {})
        except Exception:
            return None
        return found if isinstance(found, dict) else None

    def _password(self):
        try:
            return bool(self._has_password())
        except Exception:
            return False

    def target(self):
        return text.app_address(self._env)

    def status(self, patience=0.0):
        """Everything the page shows. `patience`: seconds to wait for Tailscale's answer."""
        view, config = self.tailscale.look(patience), self._config() or {}
        with self._cv:
            facts = dict(self._facts)
            leftover = self._debt and not (self._exposed and self._plan == "tailscale")
        token, tunnel_id = text.read_token(config.get("token"))
        error = facts["error"]
        if leftover and not error:
            error = _because("ts_left")
            facts["state"] = "error" if facts["state"] == "off" else facts["state"]
        return {**facts, "error": self._say(error) if error else "",
                "enabled": config.get("enabled") is True, "mode": _mode(config),
                "target": self.target(), "has_token": bool(token), "tunnel_id": tunnel_id[:8],
                "binary": bool(self.cloudflared.find()), "can_download": bool(self.cloudflared.builds()),
                "password_set": self._password(), "tailscale": view, "cleanup_pending": leftover}

    # ---- the owner's buttons (blocking: call from a worker thread) ----------------------------

    def enable(self, mode, pasted=""):
        """(HTTP code, body). A refusal leaves a running tunnel alone."""
        def no(code, name, **flags):
            return code, {"ok": False, "error": self._say(_because(name)), **flags}
        if mode not in MODES:
            return no(400, "bad_mode")
        if not self._password():
            return no(409, "need_password", need_password=True)
        if mode == "tailscale":
            view = self.tailscale.look(ASK_LIMIT + GRACE)
            if not view["installed"]:
                return no(409, "need_ts", need_tailscale=True)
            if view["backend"] != "Running" or self.tailscale.hung:
                return no(409, "need_ts_login", need_tailscale_login=True)
        token = ""
        if mode == "token":
            token, _ = text.read_token(pasted)
            if str(pasted or "").strip() and not token:
                return no(400, "token_unread")
            if not token and not text.read_token((self._config() or {}).get("token"))[0]:
                return no(400, "token_missing")
        with self._choice:
            config = self._config()
            try:
                if config is None:
                    raise OSError("settings unreadable")
                self._save({"remote_tunnel": {**config, "enabled": True, "mode": mode,
                                              **({"token": token} if token else {})}})
            except Exception as why:
                log.error("tunnel settings were not saved: %s", type(why).__name__)
                return no(500, "unwritten")
            self._wish(mode)
        return 200, {"ok": True, **self.status()}

    def disable(self):
        """Close for real first; the keeper then writes "off" itself, even if we stop waiting."""
        with self._choice:
            turn = self._wish("off")
        with self._cv:
            end = self.clock.tick() + DISABLE_WAIT
            while self._turn == turn and self._closed_turn < turn and self.clock.tick() < end:
                self._cv.wait(self.clock.real(end - self.clock.tick()))
            closed = self._closed_turn >= turn or self._turn != turn
        body = {"ok": closed, **self.status()}
        if not closed:
            body["error"] = self._say(_because("closing"))
        return 200 if closed else 500, body

    def _wish(self, plan):
        with self._cv:
            if plan in MODES:
                self._exposed = True  # before anything opens
                self._facts = self._blank("starting")
            self._turn, self._plan = self._turn + 1, plan
            if self._thread is None and plan != "quit":
                threading.Thread(target=self._learn_names, name="own-addresses", daemon=True).start()
                self._thread = threading.Thread(target=self._keep, name="remote-tunnel", daemon=True)
                self._thread.start()
            self._cv.notify_all()
            return self._turn

    # ---- app start and stop --------------------------------------------------------------------

    def start(self):
        """At app start. Returns at once; the keeper reads the settings itself."""
        self._wish("boot")

    def stop(self):
        """At app exit: cloudflared goes, the Tailscale link stays for the next start."""
        self._wish("quit")
        if self._thread:
            self._thread.join(self.clock.real(2 * GRACE + 1))

    # ---- the keeper thread -----------------------------------------------------------------------

    def _keep(self):
        self.cloudflared.sweep()
        while True:
            with self._cv:
                turn, plan = self._turn, self._plan
            if plan == "quit":
                return
            try:
                if plan == "boot":
                    self._first_look(turn)
                elif plan == "off":
                    self._stay_closed(turn)
                else:
                    self._stay_open(turn, plan)
            except _Changed:
                continue
            except _Barred as why:
                self._quietly(self._bar, turn, why)
            except Exception:
                log.exception("the tunnel keeper hit a problem")
                self._show(turn, **self._blank("waiting", _because("unexpected")))
                self._quietly(self._hold, turn, MAX_DELAY)

    @staticmethod
    def _quietly(job, *args):
        try:
            job(*args)
        except _Changed:
            pass

    def _show(self, turn, **facts):
        with self._cv:
            if self._turn == turn:
                self._facts.update(facts)

    def _hold(self, turn, seconds, until=None, every=TICK, open_=False):
        """Wait up to `seconds`, or until something is true (then True). Raises when the
        owner changed their mind, or, for an open door, when it must close."""
        end = self.clock.tick() + seconds
        while True:
            with self._cv:
                if self._turn != turn:
                    raise _Changed
                if until and until():
                    return True
                left = end - self.clock.tick()
                if left <= 0:
                    return False
                self._cv.wait(self.clock.real(min(left, every)))
            if open_ and self.clock.tick() - self._looked >= TICK:
                self._guard()

    def _guard(self, opening=False):
        """Raise _Barred unless the settings and the password allow an open tunnel."""
        self._looked = self.clock.tick()
        config = self._config()
        if config is None:
            # Windows can refuse one read while the file is being replaced.
            self._blind += 1
            if opening or self._blind >= 2:
                raise _Barred("error", _because("settings"), True)
            return
        self._blind = 0
        if config.get("enabled") is not True:
            raise _Barred("off", None, True)
        if not self._password():
            raise _Barred("error", _because("password_gone"), False)

    def _first_look(self, turn):
        config = self._config()
        wanted = config is None or config.get("enabled") is True
        if wanted and _mode(config) == "tailscale":
            self._debt = True  # an earlier version left no mark of its own
        with self._cv:
            if self._turn != turn:
                return
            if wanted:
                self._plan, self._exposed = _mode(config), True
                self._facts = self._blank("starting")
            else:  # nothing to write: the settings already say so
                self._plan, self._closed_turn = "off", turn

    def _stay_closed(self, turn):
        while not self._reclaim():
            self._show(turn, **self._blank("error", _because("old")))
            self._hold(turn, GRACE)
        self._settle(turn)
        with self._choice:
            with self._cv:
                if self._turn != turn:
                    raise _Changed
                asked = self._closed_turn < turn
            error = None
            if asked:
                try:
                    self._save({"remote_tunnel": {**self._config(), "enabled": False}})
                except Exception as why:  # a TypeError here means the settings are unreadable
                    log.error("tunnel settings were not saved: %s", type(why).__name__)
                    error = _because("unsaved")
            with self._cv:
                self._exposed, self._facts = False, self._blank("error" if error else "off", error)
                self._closed_turn = turn
                self._cv.notify_all()
        self._rest(turn)

    def _rest(self, turn, until=None):
        """Nothing open: wait, still trying to remove what an earlier wish left behind."""
        while not self._hold(turn, TS_WATCH if self.may_be_open() else math.inf, until):
            self._reclaim()
            self._settle(turn)

    def _bar(self, turn, why):
        """Closed because it is not allowed; returns when it is allowed again."""
        self._show(turn, **self._blank(why.state, why.reason))
        self._settle(turn)
        with self._cv:
            if self._turn == turn:
                self._exposed = False

        def allowed():
            if not why.watch:
                return False
            try:
                self._guard(opening=True)
                return True
            except _Barred as still:
                self._facts.update(state=still.state, error=still.reason)
                return False
        self._rest(turn, allowed)
        with self._cv:
            if self._turn == turn:
                self._plan, self._exposed = _mode(self._config()), True

    def _stay_open(self, turn, mode):
        self._guard(opening=True)
        while not self._reclaim():
            self._show(turn, **self._blank("waiting", _because("old")))
            self._hold(turn, GRACE, open_=True)
        if mode != "tailscale":
            self._settle(turn, open_=True)
        fails = 0
        while True:
            if not self._facts["enable_url"]:  # else keep the link steady under the finger
                self._show(turn, state="starting")
            try:
                if mode == "tailscale":
                    self._run_tailscale(turn)
                else:
                    self._run_cloudflared(turn, mode)
            except _Trouble as why:
                since = self._facts["since"]
                if since and self.clock.time() - since >= self.clock.real(STEADY):
                    fails = 0
                link = self._facts["enable_url"] if why.reason[0] == "ts_https" else ""
                self._show(turn, **{**self._blank(why.state, why.reason), "enable_url": link})
                delay = why.delay or min(MAX_DELAY, 2 ** (fails + 1))
                fails += 1
                self._hold(turn, delay, open_=True)

    # ---- cloudflared -----------------------------------------------------------------------------

    def _program(self, turn):
        found = self.cloudflared.find()
        if found:
            return found
        self._show(turn, state="installing")
        left, result = threading.Event(), []

        def job():
            try:
                self.cloudflared.install(left.is_set)
                result.append(None)
            except Exception as why:
                result.append(why)
            self._wake()
        threading.Thread(target=job, name="cloudflared-download", daemon=True).start()
        try:
            while not self._hold(turn, math.inf, lambda: result, open_=True):
                pass
        finally:
            left.set()
        if isinstance(result[0], NoBuild):
            raise _Trouble(_because("no_build", machine=self.cloudflared.machine or self.tools.system), "error", MAX_DELAY)
        if result[0] is not None:
            log.warning("cloudflared download failed: %s", type(result[0]).__name__)
            raise _Trouble(_because("download", why=plain_reason(result[0])))
        self._show(turn, state="starting")
        return self.cloudflared.find()

    def _run_cloudflared(self, turn, mode):
        token = ""
        if mode == "token":
            token, _ = text.read_token((self._config() or {}).get("token"))
            if not token:
                raise _Trouble(_because("no_token"), "error", MAX_DELAY)
        exe = self._program(turn)
        # The app's own TUNNEL_* variables would steer cloudflared, or hand it a token.
        env = {key: value for key, value in self._env.items() if not key.upper().startswith("TUNNEL_")}
        argv = [exe, "tunnel", "--no-autoupdate"]
        if token:
            argv, env = argv + ["run"], {**env, "TUNNEL_TOKEN": token}
        else:
            argv += ["--url", self.target()]
        seen = {"turn": turn, "quick": not token, "connected": False, "reason": None}
        self._guard(opening=True)
        self._hold(turn, 0)
        try:
            child = Child(self.tools, argv, env, lambda _, line: self._hear(seen, line),
                          self._wake, text.make_mask(token))
        except OSError as why:
            log.warning("cloudflared would not start: %s", type(why).__name__)
            self.cloudflared.broken.add(exe)
            raise _Trouble(_because("launch", why=plain_reason(why)), "error") from None
        try:
            self._remember(child.pid)

            def over():
                return child.ended() or seen["reason"]
            if not self._hold(turn, CONNECT_LIMIT, lambda: over() or seen["connected"], open_=True):
                seen["reason"] = _because("slow")
            while not self._hold(turn, TS_WATCH if self._debt else math.inf, over, open_=True):
                self._settle(turn, open_=True)
        finally:
            if child.close():
                self._forget()
            else:
                log.error("cloudflared could not be stopped")
        lines = child.settle()
        reason = seen["reason"] or _because("stopped", code=child.proc.returncode, tail=text.last_words(lines))
        if reason[0] == "token_rejected":
            raise _Trouble(reason, "error", MAX_DELAY)
        raise _Trouble(reason)

    def _wake(self):
        with self._cv:
            self._cv.notify_all()

    def _hear(self, seen, line):
        """One line from cloudflared (already without secrets)."""
        with self._cv:
            if self._turn != seen["turn"]:
                return
            facts, rules = self._facts, text.read_ingress(line)
            if seen["quick"] and text.quick_link(line):
                facts["url"] = seen["url"] = text.quick_link(line)
            if text.quick_refused(line):
                seen["reason"] = _because("quick_refused")
            elif rules is not None:
                if not seen["quick"]:
                    self._routes(facts, rules)
            elif text.is_connected(line):
                seen["connected"] = True
            elif text.is_rejected(line, seen["connected"]):
                # A quick tunnel Cloudflare forgot needs a new link, not a new token.
                seen["reason"] = _because("slow" if seen["quick"] else "token_rejected")
            if seen["connected"] and facts["state"] != "running" and (seen.get("url") or not seen["quick"]):
                facts.update(state="running", error=None, since=self.clock.time())
            self._cv.notify_all()

    def _routes(self, facts, rules):
        target = self.target()
        ours = [host for host, service in rules if text.is_this_app(service, target, self._names)]
        facts["hostnames"] = list(dict.fromkeys(ours + [host for host, _ in rules]))
        facts["service_mismatch"] = list(dict.fromkeys(
            service for _, service in rules if not text.is_this_app(service, target, self._names)))
        facts["url"] = "https://" + facts["hostnames"][0] if rules else ""

    def _learn_names(self):
        """This machine's own addresses. Apart, because a broken DNS answers slowly."""
        try:
            found = {spot[4][0] for spot in socket.getaddrinfo(socket.gethostname(), None)}
            self._names = self._names | found
        except OSError:
            pass

    # ---- a cloudflared left by a killed run ----------------------------------------------------------

    def _remember(self, pid):
        self._orphan = True
        try:
            write_whole(self._pid_file, str(pid))
            write_whole(self._birth_file, json.dumps({"pid": pid, "birth": self.tools.birth(pid)}))
        except OSError as why:
            log.warning("the tunnel process number was not saved: %s", type(why).__name__)

    def _forget(self):
        self._orphan = False
        for path in (self._pid_file, self._birth_file):
            try:
                os.unlink(path)
            except OSError:
                pass

    @staticmethod
    def _slurp(path):
        try:
            with open(path, encoding="utf-8", errors="replace") as source:
                return source.read()
        except OSError:
            return ""

    def _reclaim(self):
        """Stop a cloudflared an earlier run left behind. False while it still lives."""
        if not self._orphan:
            return True
        number = self._slurp(self._pid_file).strip()
        pid = int(number) if re.fullmatch(r"[0-9]{1,10}", number) else 0
        if pid > 1 and self._is_ours(pid) and not self.tools.kill_stranger(pid):
            return False
        self._forget()
        return True

    def _is_ours(self, pid):
        """Only with proof: numbers are reused, and the owner may run cloudflared too."""
        born = self.tools.birth(pid)
        if not born:
            return False
        try:
            note = json.loads(self._slurp(self._birth_file))
        except ValueError:
            note = None
        if isinstance(note, dict) and note.get("pid") == pid and note.get("birth"):
            return note["birth"] == born
        return bool(_OLD_COMMAND.search(self.tools.command_of(pid)))  # older version: number only

    # ---- Tailscale -------------------------------------------------------------------------------------

    def _mark(self, owed):
        """Remember, across restarts, that a link on port 443 may be ours to remove."""
        self._debt = owed
        try:
            if owed:
                write_whole(self._mark_file, "443")
            elif os.path.exists(self._mark_file):
                os.unlink(self._mark_file)
        except OSError as why:
            log.warning("the Tailscale note was not saved: %s", type(why).__name__)

    def _command(self, turn, argv, limit, on_line=None, open_=False):
        """(exit code or None, last lines) of a Tailscale command that can be interrupted."""
        child = Child(self.tools, argv, self.tailscale.env(), on_line, self._wake)
        try:
            self._hold(turn, limit, child.ended, POLL, open_)
            code = child.proc.poll()
        finally:
            child.close()
        return code, child.settle()

    def _ask_tailscale(self, turn, open_=False):
        """(what it says or None when it is not ready, whether it hangs)."""
        job = self.tailscale.begin()
        self._hold(turn, ASK_LIMIT + 2 * GRACE, lambda: not job.is_alive(), POLL, open_)
        view, hung = self.tailscale.look(0), self.tailscale.hung
        ready = view["backend"] == "Running" and not hung and self.tailscale.find()
        return (view if ready else None), hung

    def _settle(self, turn, open_=False):
        """Remove our Tailscale link if we owe it. A failure is not raised: it is retried."""
        if not self._debt:
            return
        view, _ = self._ask_tailscale(turn, open_)
        if not view:
            return
        try:
            code, lines = self._command(
                turn, [self.tailscale.find(), "serve", "--https=443", "off"], 4, open_=open_)
        except OSError:
            return
        if code == 0 or (code is not None and _GONE.search("\n".join(lines))):
            self._mark(False)

    def _run_tailscale(self, turn):
        view, hung = self._ask_tailscale(turn, open_=True)
        if not view:
            if not self.tailscale.find():
                raise _Trouble(_because("ts_missing"), "error", TS_BACK)
            raise _Trouble(_because("ts_silent" if hung else "ts_waiting"), delay=TS_BACK)
        self._guard(opening=True)
        self._mark(True)
        links = []

        def hear(_, line):
            found = _ENABLE.search(line)
            if found:
                links.append(found.group())
                self._show(turn, state="waiting", error=_because("ts_https"), enable_url=found.group())
        try:
            code, lines = self._command(
                turn, [self.tailscale.find(), "serve", "--bg", "--https=443", self.target()],
                SERVE_LIMIT, hear, open_=True)
        except OSError as why:
            raise _Trouble(_because("ts_error", tail=plain_reason(why))) from None
        if code != 0:
            if links:
                raise _Trouble(_because("ts_https"), delay=1 if code is None else SERVE_REST)
            raise _Trouble(_because("ts_silent") if code is None else _because("ts_error", tail=text.last_words(lines)))
        link = _TS_LINK.search("\n".join(lines))
        self._show(turn, **{**self._blank("running"), "since": self.clock.time(),
                            "url": link.group().lower() if link else "https://" + view["dns_name"]})
        silent = 0
        while silent < 2:
            self._hold(turn, TS_WATCH, open_=True)
            view, hung = self._ask_tailscale(turn, open_=True)
            silent = silent + 1 if hung else 0
            if not view and not hung:
                raise _Trouble(_because("ts_dropped"), delay=TS_BACK)
        raise _Trouble(_because("ts_silent"), delay=TS_BACK)
