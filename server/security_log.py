"""Who signed in, from where, and what changed on the owner's account.

`log` works before the app is wired (the settings store may report at boot);
the app calls log.attach(state_dir) as soon as it knows the folder. Nothing in
here imports the settings store.
"""
import json
import logging
import math
import os
import re
import threading
import time
import unicodedata
from collections import deque
from pathlib import Path

import client_address
import state_files
from account_texts import TEXTS, say

ALERT = frozenset(name[6:] for name in TEXTS if name.startswith("alert."))
WARN = frozenset(("login_fail", "login_2fa_fail", "login_locked", "agent_secret_blocked"))
LIMITS = {"event": 40, "ip": 64, "ua": client_address.UA_CHARS, "user": 80,
          "detail": 300, "source": 40}
FULL_AT = 1024 * 1024  # each of the two files; the older one always holds this much
KEEP_ALERTS = 50
KEEP_NETWORKS = 200

# First match wins: Edge, Opera and Zalo also claim Chrome and Safari, Chrome
# claims Safari, iPhone and iPad claim Mac OS, Android claims Linux. The page
# has the same table in dashboard/security-log.js; tests/ua_cases.json holds
# both to the same answers.
BROWSERS = (("Zalo", r"[Zz]alo"), ("Edge", r"Edg(e|A|iOS)?/"), ("Opera", r"OPR/|OPiOS/|OPT/|Opera[ /]"),
            ("Firefox", r"Firefox/|FxiOS/"), ("Chrome", r"Chrome/|CriOS/"), ("Safari", r"Safari/"),
            ("curl", r"curl/"), ("Python", r"[Pp]ython"))
SYSTEMS = (("iPad", r"iPad"), ("iPhone", r"iPhone"), ("Android", r"Android"),
           ("Windows", r"Windows"), ("macOS", r"Mac OS|Macintosh"), ("Linux", r"Linux"))


def clean(text, limit):
    """One line, no control or direction characters, cut to size."""
    text = str(text or "")[:limit * 2]
    text = "".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in text)
    return text.strip()[:limit]


def device_name(ua):
    ua = str(ua or "")
    found = [next((name for name, mark in table if re.search(mark, ua)), "")
             for table in (BROWSERS, SYSTEMS)]
    return " · ".join(filter(None, found)) or ua.strip()[:40]


def level_of(event):
    return "alert" if event in ALERT else "warn" if event in WARN else "info"


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def alert_text(event, pick, format_time):
    """The message sent to the owner: what, when and where, what to do."""
    kind = event.get("event", "")
    what = say(pick, f"alert.{kind}") if kind in ALERT else say(pick, "alert_other", event=kind)
    facts = (format_time(event.get("ts") or 0), event.get("ip"),
             device_name(event.get("ua")), event.get("detail"))
    return "\n".join((f"{say(pick, 'alert_mark')} {what}", " · ".join(filter(None, facts)),
                      say(pick, "alert_advice")))


class SecurityLog:
    def __init__(self, state_dir=None, clock=time.time):
        self._dir, self._clock = state_dir, clock
        self._lock = threading.RLock()
        self._alerts = deque(maxlen=KEEP_ALERTS)
        self._networks = None

    def attach(self, state_dir, clock=time.time):
        with self._lock:
            self._dir, self._clock, self._networks = state_dir, clock, None

    def _file(self, name):
        folder = self._dir or os.environ.get("NAOTA_STATE_DIR") or Path(__file__).resolve().parent
        return Path(folder) / name

    # ---- events

    def record(self, event, *, ip="", ua="", user="", detail="", source="", notify=None):
        """Write one event. Never raises: signing in must not depend on the log."""
        try:
            fields = dict(event=event, ip=ip, ua=ua, user=user, detail=detail, source=source)
            fields = {k: clean(v, LIMITS[k]) for k, v in fields.items()}
            entry = {"ts": self._clock(), "event": fields.pop("event"), "level": level_of(event)}
            entry.update((k, v) for k, v in fields.items() if v)
            if notify or (notify is None and entry["level"] == "alert"):
                self._alerts.append(entry)
            with self._lock:
                state_files.append_line(self._file("security_log.jsonl"), entry, FULL_AT,
                                        self._file("security_log.1.jsonl"))
        except Exception as problem:  # full disk, odd input: tell the server log only
            logging.getLogger("naota.security").warning(
                "security event not written: %s", type(problem).__name__)

    def record_request(self, request, event, **fields):
        try:
            fields.setdefault("ip", client_address.real_ip(request))
            fields.setdefault("ua", client_address.user_agent(request))
        except Exception:
            pass
        self.record(event, **fields)

    def _newest_first(self):
        files = []
        with self._lock:  # both at once, so a file changing name is not read twice
            for name in ("security_log.jsonl", "security_log.1.jsonl"):
                try:
                    files.append(self._file(name).read_bytes())
                except OSError:
                    pass
        for content in files:
            for line in reversed(content.split(b"\n")):
                try:
                    entry = json.loads(line)
                    if isinstance(entry["event"], str) and is_number(entry["ts"]):
                        entry.setdefault("level", level_of(entry["event"]))
                        yield entry
                except (ValueError, KeyError, TypeError, RecursionError):
                    continue

    def recent(self, limit=100, events=None):
        found = []
        for entry in self._newest_first():
            if len(found) >= limit:
                break
            if events is None or entry["event"] in events:
                found.append(entry)
        return found

    def count(self, events, since):
        return sum(e["event"] in events and e["ts"] >= since for e in self._newest_first())

    def take_alerts(self):
        """The alerts waiting to be sent; they are handed over once."""
        taken = []
        while self._alerts:
            taken.append(self._alerts.popleft())
        return taken

    # ---- networks the owner signs in from

    def _known(self):
        if self._networks is None:
            stored = state_files.read_json(self._file(".login_networks.json"))
            stored = stored if isinstance(stored, dict) else {}
            self._networks = {k: v for k, v in stored.items() if is_number(v)}
        return self._networks

    def _save_networks(self):
        try:
            state_files.write_json(self._file(".login_networks.json"), self._networks)
        except OSError:
            pass  # memory still knows; the next sign-in writes it again

    def note_login_network(self, ip):
        """Remember where a good sign-in came from; True when that is news."""
        address = client_address.parse(ip)
        if address is None or address.is_loopback:
            return False
        network = client_address.network_of(address)
        with self._lock:
            try:
                known = self._known()
            except OSError:
                return True  # cannot tell, so say it; leave the file alone
            news = bool(known) and network not in known
            known.pop("forgotten", None)
            known.pop(network, None)
            known[network] = self._clock()
            for oldest in sorted(known, key=known.get)[:-KEEP_NETWORKS]:
                del known[oldest]
            self._save_networks()
            return news

    def forget_networks(self):
        """After outside tampering, every network is a stranger, even the first."""
        with self._lock:
            self._networks = {"forgotten": self._clock()}
            self._save_networks()


log = SecurityLog()
