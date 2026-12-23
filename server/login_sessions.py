"""One session per signed-in browser: how long it lives, where it is kept.

Memory answers every question; the two files only carry sessions across a
restart. They hold the SHA-256 of a token, never the token.
"""
import hashlib
import os
import re
import secrets
import threading
import time
from pathlib import Path

import client_address
import state_files
from security_log import clean, is_number

COOKIE = "naota_session"
DAY = 24 * 3600
REMEMBERED_IDLE = 30 * DAY
FORGOTTEN_IDLE, FORGOTTEN_MOST = 4 * 3600, DAY
RENEW_EVERY = 3600
SAVE_DELAY = 120
ID_CHARS, IP_CHARS, UA_CHARS = 16, 64, client_address.UA_CHARS


def _digest(token):
    return hashlib.sha256(str(token).encode("utf-8", "replace")).hexdigest()


def _as_key(stored):
    """Old installs wrote the token itself; everything becomes a digest."""
    return stored if re.fullmatch(r"[0-9a-f]{64}", stored) else _digest(stored)


class LoginSessions:
    def __init__(self, state_dir, read_settings=dict, changed_outside=lambda: False,
                 login_required=lambda: True, log=None, clock=time.time):
        self._file = Path(state_dir) / ".sessions.json"
        self._meta = Path(state_dir) / ".sessions_meta.json"
        self._settings, self._changed_outside = read_settings, changed_outside
        self._login_required, self._log, self._clock = login_required, log, clock
        self._lock, self._disk = threading.RLock(), threading.Lock()
        self._asking = threading.local()
        self._later = state_files.DelayedSave(self._save, SAVE_DELAY)
        self._all = {}
        self._loaded = False
        try:
            if state_files.patiently(self._load):
                self._save()
        except OSError:
            self._later.touch()

    # ---- the two files

    def _load(self):
        """Read both files; True when they hold old forms to be rewritten."""
        stored = state_files.read_json(self._file)
        extra = state_files.read_json(self._meta)
        now, rewrite = self._clock(), isinstance(stored, list)
        if rewrite:
            stored = {token: now for token in stored if isinstance(token, str) and token}
        extra = {_as_key(k): v for k, v in extra.items() if isinstance(v, dict)} \
            if isinstance(extra, dict) else {}
        with self._lock:
            for name, at in (stored.items() if isinstance(stored, dict) else ()):
                key = _as_key(name)
                rewrite = rewrite or key != name
                if not is_number(at):
                    continue
                more = extra.get(key, {})
                when = {f: more[f] if is_number(more.get(f)) else at for f in ("created", "last")}
                self._all.setdefault(key, {
                    "at": at, **when, "remember": more.get("remember") is not False,
                    "ip": clean(more.get("ip"), IP_CHARS), "last_ip": clean(more.get("last_ip"), IP_CHARS),
                    "ua": clean(more.get("ua"), UA_CHARS)})
            self._loaded = True
        return rewrite

    def _save(self):
        with self._disk:
            if not self._loaded:
                self._load()  # still unreadable raises: never replace what we have not seen
            with self._lock:
                self._all = {k: s for k, s in self._all.items() if self._fresh(s)}
                times = {k: s["at"] for k, s in self._all.items()}
                extra = {k: {f: v for f, v in s.items() if f != "at"} for k, s in self._all.items()}
            # Details first: a session on disk without them would count as remembered.
            state_files.write_json(self._meta, extra)
            state_files.write_json(self._file, times)

    def _save_or_later(self):
        try:
            self._save()
        except OSError:
            self._later.touch()

    def flush(self):
        """Write what is waiting; call it when the app stops."""
        self._later.flush()

    # ---- life of a session

    def _fresh(self, session):
        now, used = self._clock(), max(session["at"], session["last"])
        if session["remember"]:
            return now - used < REMEMBERED_IDLE
        return now - used < FORGOTTEN_IDLE and now - session["created"] < FORGOTTEN_MOST

    def _find(self, token):
        session = self._all.get(_digest(token)) if isinstance(token, str) and token else None
        return session if session and self._fresh(session) else None

    def open(self, ip="", ua="", remember=False):
        token, now = secrets.token_urlsafe(32), self._clock()
        ip = clean(ip, IP_CHARS)
        with self._lock:
            self._all[_digest(token)] = {
                "at": now, "created": now, "last": now, "remember": bool(remember),
                "ip": ip, "last_ip": ip, "ua": clean(ua, UA_CHARS)}
        self._save_or_later()
        return token

    def open_after_login(self, request, username, how, remember=False):
        """Sign-in succeeded: a new token, and one line in the security log."""
        ip, ua = client_address.real_ip(request), client_address.user_agent(request)
        token = self.open(ip, ua, remember)
        try:
            event = "login_new_network" if self._log.note_login_network(ip) else "login_ok"
            self._log.record(event, ip=ip, ua=ua, user=username, detail=how)
        except Exception:
            pass  # the owner is in; a log problem must not undo that
        return token

    def alive(self, token):
        """Called on every request and by WebSockets, from any thread."""
        with self._lock:
            if not self._find(token):
                return False
        if not getattr(self._asking, "now", False):
            self._asking.now = True  # the check may end sessions and come back here
            try:
                self._changed_outside()
            except Exception:
                return False
            finally:
                self._asking.now = False
        with self._lock:
            return self._find(token) is not None

    def touch(self, token, ip=""):
        with self._lock:
            session = self._find(token)
            if not session:
                return
            session["last"] = self._clock()
            session["last_ip"] = clean(ip, IP_CHARS) or session["last_ip"]
        self._later.touch()

    def renew(self, token):
        """Extend a remembered session; True when the cookie must be sent again."""
        with self._lock:
            session = self._find(token)
            if not session or not session["remember"] or self._clock() - session["at"] < RENEW_EVERY:
                return False
            session["at"] = self._clock()
        self._later.touch()
        return True

    def remembers(self, token):
        with self._lock:
            return bool((self._find(token) or {}).get("remember"))

    def _end(self, wanted):
        with self._lock:
            gone = [key for key in self._all if wanted(key)]
            shown = sum(self._fresh(self._all[key]) for key in gone)
            for key in gone:
                del self._all[key]
        if gone or not self._loaded:
            self._save_or_later()
        return shown

    def end(self, token):
        key = _digest(token) if token else ""
        return self._end(lambda k: k == key)

    def end_id(self, session_id):
        return self._end(lambda k: len(session_id) == ID_CHARS and k.startswith(session_id))

    def end_others(self, token):
        key = _digest(token) if token else ""
        self._loaded = True  # whatever an unreadable file holds must not come back
        return self._end(lambda k: k != key)

    def end_all(self):
        return self.end_others("")

    def after_password_change(self, token):
        """End every session; the current browser gets a new token, same choice."""
        with self._lock:
            old = self._find(token)
            old = dict(old) if old else None
        self.end_all()
        if old is None:
            return self.open()
        fresh = secrets.token_urlsafe(32)
        with self._lock:
            old["last"] = self._clock()
            if old["remember"]:
                old["at"] = old["last"]
            self._all[_digest(fresh)] = old
        self._save_or_later()
        return fresh

    # ---- lists

    def devices(self, token=""):
        """For the page: short ids only, this device first, then latest used."""
        mine = _digest(token) if token else ""
        with self._lock:
            rows = [{"id": key[:ID_CHARS], "current": key == mine,
                     **{f: s[f] for f in ("created", "last", "ip", "last_ip", "ua", "remember")}}
                    for key, s in self._all.items() if self._fresh(s)]
        return sorted(rows, key=lambda r: (not r["current"], -r["last"]))

    def live_keys(self):
        """Full digests of living sessions (push messages compare 24 of them)."""
        with self._lock:
            return {key for key, s in self._all.items() if self._fresh(s)}

    def count_others(self, token):
        return sum(not d["current"] for d in self.devices(token))

    # ---- requests and cookies

    def from_browser(self, request):
        """True for a signed-in browser, or on a machine that asks nobody to sign in."""
        return not self._login_required() or self.alive(request.cookies.get(COOKIE))

    def _https_all_the_way(self, request):
        """Only what we know, not what a proxy header claims (H6)."""
        if os.environ.get("NAOTA_SECURE_COOKIE", "").strip().lower() in ("1", "true", "yes", "on"):
            return True
        domain = (self._settings() or {}).get("domain")
        custom = domain.get("custom") if isinstance(domain, dict) else ""
        custom = re.sub(r"^https?://|[/:].*$", "", str(custom or "").strip().lower())
        host = (request.headers.get("host") or "").strip().lower()
        # A port of its own means the app was reached directly, over plain HTTP.
        return bool(custom) and host.removesuffix(":443").rstrip(".") == custom

    def set_cookie(self, response, request, token):
        """Remembered: 30 more days. Otherwise the browser drops it on closing."""
        response.set_cookie(COOKIE, token, path="/", httponly=True, samesite="lax",
                            max_age=REMEMBERED_IDLE if self.remembers(token) else None,
                            secure=self._https_all_the_way(request))

    def clear_cookie(self, response, request):
        response.delete_cookie(COOKIE, path="/", httponly=True, samesite="lax",
                               secure=self._https_all_the_way(request))
