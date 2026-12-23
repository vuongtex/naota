"""API tokens: how a script or another computer talks to the app without a browser.

Only the SHA-256 of a token is kept. The list lives in memory once it has been
read, so checking a token on every request never waits for the disk.
"""
import hashlib
import hmac
import re
import secrets
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import client_address
import state_files
from account_texts import Refused, say
from security_log import clean, is_number

SCOPES = ("full", "chat", "sync")
CHAT_PATHS = ("/chat", "/version", "/health", "/sessions")
NAME_CHARS, PREFIX_CHARS = 60, 12
WRONG_LIMIT, WRONG_WINDOW, WRONG_PAUSE = 10, 5 * 60, 15 * 60
TRACKED_ADDRESSES = 5000
SAVE_DELAY = 50  # last use may reach the disk one minute late, retries included
AUDIT_FULL_AT = 1024 * 1024


def _digest(raw):
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()


def _public(key):
    shown = {k: key.get(k) for k in ("id", "name", "scope", "prefix", "created_at", "last_used_at")}
    shown["scope"] = key.get("scope", "full")
    for field in ("created_at", "last_used_at"):
        shown[field] = shown[field] if is_number(shown[field]) else 0
    return shown


def opens(scope, path):
    """Whether a scope reaches a path (path None: is the scope valid at all)."""
    if scope == "full" or path is None:
        return scope in SCOPES
    if scope == "sync":
        return path == "/chat/external"
    if scope != "chat" or ".." in path.split("/"):
        return False
    return any(path == base or path.startswith(base + "/") for base in CHAT_PATHS)


def _same_address(address):
    """One spelling per address, so two doors cannot count it twice."""
    return str(client_address.parse(address) or address or "")


def raw_key(request):
    """The token a request carries, "" when it carries none."""
    found = re.fullmatch(r"\s*bearer\s+(\S+)\s*", request.headers.get("authorization") or "", re.I)
    return found.group(1) if found else ""


class ApiKeys:
    def __init__(self, state_dir, pick=lambda vi, en: vi, clock=time.time):
        self._file = Path(state_dir) / ".api_tokens.json"
        self._audit = Path(state_dir) / "auth_audit.jsonl"
        self._pick, self._clock = pick, clock
        self._keys = None  # None: not read yet
        self._wrong = {}  # address -> times of its wrong tries, newest last
        self._lock, self._disk = threading.RLock(), threading.Lock()
        self._later = state_files.DelayedSave(self._save, SAVE_DELAY)
        self._writer = None
        self._unwritten = deque()

    def _loaded(self):
        """The list in memory. OSError when the file is there but cannot be read."""
        with self._lock:
            if self._keys is None:
                stored = state_files.read_json(self._file)
                if not isinstance(stored, list) and self._file.exists():
                    # Damaged: no token works, but keep what is left of it.
                    state_files.patiently(lambda: self._file.replace(
                        self._file.with_name(f"{self._file.name}.damaged-{int(self._clock())}")))
                self._keys = [k for k in stored if isinstance(k, dict)] if isinstance(stored, list) else []
            return self._keys

    def _save(self):
        with self._disk:
            with self._lock:
                snapshot = [dict(k) for k in self._loaded()]
            state_files.write_json(self._file, snapshot)

    # ---- managing

    def create(self, name="", scope="full"):
        """A new token; "token" in the answer is the only time it is visible."""
        if scope not in SCOPES:
            raise Refused(400, "bad_scope")
        raw = "nts_" + secrets.token_urlsafe(32)
        key = {"id": "tok_" + secrets.token_hex(6),
               "name": clean(name, NAME_CHARS) or say(self._pick, "token_unnamed"),
               "scope": scope, "hash": _digest(raw), "prefix": raw[:PREFIX_CHARS],
               "created_at": self._clock(), "last_used_at": 0}
        with self._lock:
            self._loaded().append(key)
        try:
            self._save()
        except OSError:
            with self._lock:
                self._keys = [k for k in self._keys if k is not key]
            self._later.touch()  # another save may have carried it to the disk
            raise
        return {**_public(key), "token": raw}

    def list(self):
        with self._lock:
            return [_public(k) for k in self._loaded()]

    def revoke(self, key_id):
        """True when it existed. It stops working even if saving then fails."""
        with self._lock:
            keys = self._loaded()
            kept = [k for k in keys if k.get("id") != key_id]
            if len(kept) == len(keys):
                return False
            self._keys = kept
        try:
            self._save()
        except OSError:
            self._later.touch()
            raise
        return True

    def flush(self):
        """Write what is waiting; call it when the app stops."""
        self._later.flush()
        if self._writer:
            self._writer.submit(int).result()

    # ---- checking

    def check(self, raw, path=None):
        """The token's record when it opens this path, else None."""
        if not isinstance(raw, str) or not raw.startswith("nts_"):
            return None
        digest, match = _digest(raw).encode(), None
        with self._lock:
            for key in self._loaded():
                if hmac.compare_digest(str(key.get("hash") or "").encode("utf-8", "replace"), digest):
                    match = key
            if match is None or not opens(match.get("scope", "full"), path):
                return None
            match["last_used_at"] = self._clock()
            found = _public(match)
        self._later.touch()
        return found

    def check_request(self, request, path):
        """Same, for a web request, with the brake on guessing (H6).

        Call it once per request: every call with a bad token is a wrong try.
        """
        raw = raw_key(request)
        if not raw:
            return None
        ip = client_address.real_ip(request)
        if self.is_paused(ip):
            return None
        try:
            found = self.check(raw, path)
        except OSError:
            return None  # our own disk trouble is not the caller's mistake
        if found:
            request.state.api_token_id = str(found["id"] or "")
            return found
        self.note_wrong(ip, raw)
        return None

    # The next two also serve other doors with their own kind of key (the bot
    # API): wrong tries at any door count for all. Safe from any thread.

    def _resting(self, wrong, now):
        return len(wrong) >= WRONG_LIMIT and now - wrong[-1] < WRONG_PAUSE

    def is_paused(self, address):
        """Whether every key from this address is to be ignored for now."""
        with self._lock:
            return self._resting(self._wrong.get(_same_address(address), ()), self._clock())

    def note_wrong(self, address, given):
        """Count one wrong try and write its audit line; `given` is what was sent."""
        ip, now = _same_address(address), self._clock()
        with self._lock:
            before = self._wrong.pop(ip, [])
            wrong = [t for t in before if now - t < WRONG_WINDOW] + [now]
            fails = len(wrong)
            # A try during the pause makes it longer, it must never end it.
            self._wrong[ip] = (before + [now])[-WRONG_LIMIT:] if self._resting(before, now) else wrong
            if len(self._wrong) > TRACKED_ADDRESSES:
                # Forget the quietest half: a paused address is the last to go.
                order = sorted(self._wrong, key=lambda a: (
                    self._resting(self._wrong[a], now), self._wrong[a][-1]))
                for quiet in order[:TRACKED_ADDRESSES // 2]:
                    del self._wrong[quiet]
            if self._writer is None:
                self._writer = ThreadPoolExecutor(1, thread_name_prefix="auth-audit")
        entry = {"ts": now, "ip": ip, "prefix": clean(str(given or "")[:PREFIX_CHARS], PREFIX_CHARS), "fails": fails}
        if len(self._unwritten) >= TRACKED_ADDRESSES:
            return  # a flood faster than the disk: drop lines, not memory
        self._unwritten.append(entry)
        try:
            self._writer.submit(self._write_audit)  # we are on the event loop
        except RuntimeError:
            pass  # the app is stopping

    def _write_audit(self):
        try:
            state_files.append_line(self._audit, self._unwritten.popleft(), AUDIT_FULL_AT,
                                    self._audit.with_name("auth_audit.1.jsonl"))
        except OSError:
            pass
